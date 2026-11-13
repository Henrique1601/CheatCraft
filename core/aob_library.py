import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from core.pattern_scanner import PatternScanner
from memory_engine import MemoryEngine


DEFAULT_SIGNATURES_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "templates",
    "aob_signatures.json",
)


class AOBLibrary:
    """
    Manages a structured library of AOB (Array of Bytes) signatures across game engines
    and titles, supporting wildcard scanning via PatternScanner/MemoryEngine,
    ASLR-aware offset caching, and Cheat Engine Auto-Assembler AOB injection scripts.
    """

    def __init__(
        self,
        signatures_path: Optional[str] = None,
        cache_path: Optional[str] = None,
    ) -> None:
        self.signatures_path: str = signatures_path or DEFAULT_SIGNATURES_PATH
        self.cache_path: Optional[str] = cache_path
        self.version: str = "1.0"
        self.engines: Dict[str, Dict[str, Any]] = {}
        self.titles: Dict[str, Dict[str, Any]] = {}
        self._signatures_by_id: Dict[str, Dict[str, Any]] = {}
        self._offset_cache: Dict[str, Dict[str, Any]] = {}

        if self.signatures_path and os.path.exists(self.signatures_path):
            self.load_signatures(self.signatures_path)

        if self.cache_path and os.path.exists(self.cache_path):
            self.load_cache(self.cache_path)

    # ------------------------------------------------------------------
    # Signature Loading & Lookup
    # ------------------------------------------------------------------

    def load_signatures(self, path: Optional[str] = None) -> None:
        """Load AOB signatures from a JSON library file."""
        target_path = path or self.signatures_path
        with open(target_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.signatures_path = target_path
        self.version = str(data.get("version", "1.0"))
        self.engines = data.get("engines", {})
        self.titles = data.get("titles", {})
        self._signatures_by_id.clear()

        for engine_name, engine_block in self.engines.items():
            for sig in engine_block.get("signatures", []):
                entry = dict(sig)
                entry.setdefault("engine", engine_name)
                entry.setdefault("scope", "engine")
                self._signatures_by_id[entry["id"]] = entry

        for title_key, title_block in self.titles.items():
            engine_name = title_block.get("engine", "")
            game_name = title_block.get("game_name", title_key)
            process_name = title_block.get("process_name", "")
            for sig in title_block.get("signatures", []):
                entry = dict(sig)
                entry.setdefault("engine", engine_name)
                entry.setdefault("title", title_key)
                entry.setdefault("game_name", game_name)
                entry.setdefault("process_name", process_name)
                entry.setdefault("scope", "title")
                self._signatures_by_id[entry["id"]] = entry

    def list_engines(self) -> List[str]:
        """Return all registered engine names."""
        return list(self.engines.keys())

    def list_titles(self) -> List[str]:
        """Return all registered title keys."""
        return list(self.titles.keys())

    def get_signature(self, sig_id: str) -> Optional[Dict[str, Any]]:
        """Look up a single signature by its unique ID."""
        entry = self._signatures_by_id.get(sig_id)
        return dict(entry) if entry is not None else None

    def add_signature(
        self,
        sig_data: Dict[str, Any],
        engine: Optional[str] = None,
        title: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Register or update a signature in memory."""
        if "id" not in sig_data or "pattern" not in sig_data:
            raise ValueError("Signature data must include 'id' and 'pattern'.")

        # Validate pattern syntax early
        self.parse_aob(sig_data["pattern"])

        entry = dict(sig_data)
        if engine:
            entry["engine"] = engine
        if title:
            entry["title"] = title
            entry.setdefault("scope", "title")
        else:
            entry.setdefault("scope", "engine")

        self._signatures_by_id[entry["id"]] = entry
        return dict(entry)

    def find_signatures(
        self,
        engine: Optional[str] = None,
        title: Optional[str] = None,
        process_name: Optional[str] = None,
        module: Optional[str] = None,
        query: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Filter signatures by engine, title, process_name, module, or free-text query."""
        results: List[Dict[str, Any]] = []
        eng_l = engine.lower() if engine else None
        title_l = title.lower() if title else None
        proc_l = process_name.lower() if process_name else None
        mod_l = module.lower() if module else None
        q_l = query.lower() if query else None

        for entry in self._signatures_by_id.values():
            if eng_l and eng_l not in entry.get("engine", "").lower():
                continue
            if title_l:
                t_key = entry.get("title", "").lower()
                g_name = entry.get("game_name", "").lower()
                if title_l != t_key and title_l not in g_name:
                    continue
            if proc_l and entry.get("process_name", "").lower() != proc_l:
                continue
            if mod_l and entry.get("module", "").lower() != mod_l:
                continue
            if q_l:
                haystack = " ".join(
                    str(entry.get(k, ""))
                    for k in ("id", "name", "description", "engine", "game_name", "module")
                ).lower()
                if q_l not in haystack:
                    continue
            results.append(dict(entry))

        return results

    # ------------------------------------------------------------------
    # Wildcard Parsing & Byte-Buffer / Process Scanning
    # ------------------------------------------------------------------

    @staticmethod
    def parse_aob(aob_str: str) -> Tuple[bytes, str]:
        """
        Parse a Cheat-Engine-style AOB string with wildcards ('??' or '?')
        into (pattern_bytes, mask) using PatternScanner.
        """
        if not isinstance(aob_str, str) or not aob_str.strip():
            raise ValueError("AOB pattern string cannot be empty.")

        tokens = aob_str.strip().split()
        for t in tokens:
            if t not in ("?", "??"):
                if not re.fullmatch(r"[0-9a-fA-F]{1,2}", t):
                    raise ValueError(f"Invalid AOB byte token: '{t}'")

        return PatternScanner.parse_aob_string(aob_str)

    @classmethod
    def to_pymem_pattern(cls, aob_str: str) -> bytes:
        """Convert an AOB string into a regex-escaped bytes pattern for pymem."""
        pattern_bytes, mask = cls.parse_aob(aob_str)
        parts: List[bytes] = []
        for byte_val, mask_char in zip(pattern_bytes, mask):
            if mask_char == "?":
                parts.append(b".")
            else:
                parts.append(re.escape(bytes([byte_val])))
        return b"".join(parts)

    @classmethod
    def match_bytes(cls, data: bytes, aob_str: str, offset: int = 0) -> bool:
        """Return True if data[offset:] starts with a match for aob_str."""
        pattern_bytes, mask = cls.parse_aob(aob_str)
        sig_len = len(pattern_bytes)
        if offset < 0 or offset + sig_len > len(data):
            return False

        for i in range(sig_len):
            if mask[i] == "x" and data[offset + i] != pattern_bytes[i]:
                return False
        return True

    @classmethod
    def scan_bytes(
        cls,
        data: bytes,
        aob_str: str,
        base_address: int = 0,
        limit: Optional[int] = None,
    ) -> List[int]:
        """Scan an in-memory bytes buffer for all wildcard-aware matches."""
        pattern_bytes, mask = cls.parse_aob(aob_str)
        sig_len = len(pattern_bytes)
        if sig_len == 0 or sig_len > len(data):
            return []

        matches: List[int] = []
        end = len(data) - sig_len + 1
        for idx in range(end):
            matched = True
            for j in range(sig_len):
                if mask[j] == "x" and data[idx + j] != pattern_bytes[j]:
                    matched = False
                    break
            if matched:
                matches.append(base_address + idx)
                if limit is not None and len(matches) >= limit:
                    break
        return matches

    @classmethod
    def scan_bytes_first(
        cls,
        data: bytes,
        aob_str: str,
        base_address: int = 0,
    ) -> Optional[int]:
        """Scan an in-memory bytes buffer and return the first matching address."""
        hits = cls.scan_bytes(data, aob_str, base_address=base_address, limit=1)
        return hits[0] if hits else None

    @staticmethod
    def resolve_rip_relative(
        memory_engine: MemoryEngine,
        match_address: int,
        rip_offset: int,
        instruction_length: int,
    ) -> Optional[int]:
        """Resolve an x64 RIP-relative displacement into an absolute target address."""
        if not memory_engine or not memory_engine.is_connected:
            return None
        disp = memory_engine.read_int(match_address + rip_offset)
        if disp is None:
            return None
        # Ensure signed 32-bit interpretation
        if disp >= 0x80000000:
            disp -= 0x100000000
        return match_address + instruction_length + disp

    def scan_aob(
        self,
        memory_engine: MemoryEngine,
        aob_str: str,
        module_name: Optional[str] = None,
        use_cache: bool = True,
        cache_key: Optional[str] = None,
    ) -> Optional[int]:
        """
        Scan a connected process via PatternScanner / MemoryEngine for an AOB pattern,
        using and updating the offset cache.
        """
        self.parse_aob(aob_str)

        proc_name = getattr(memory_engine, "process_name", "") or ""
        target_module = proc_name if (module_name is None or module_name == "main") else module_name
        effective_key = cache_key or aob_str.strip()

        if use_cache:
            cached = self.get_cached_offset(
                effective_key,
                process_name=proc_name,
                module_name=target_module,
            )
            if cached is not None:
                return cached

        if not memory_engine or not memory_engine.is_connected or not memory_engine.pm:
            return None

        address: Optional[int] = None
        if target_module:
            address = PatternScanner.scan_module_aob(memory_engine.pm, target_module, aob_str)
        if address is None and not module_name:
            address = memory_engine.aob_scan(self.to_pymem_pattern(aob_str))

        if address is not None and use_cache:
            mod_base = memory_engine.get_module_base(target_module) if target_module else None
            self.set_cached_offset(
                effective_key,
                address=address,
                process_name=proc_name,
                module_name=target_module,
                module_base=mod_base,
                pattern=aob_str,
            )

        return address

    def scan_signature(
        self,
        memory_engine: MemoryEngine,
        sig_id: str,
        use_cache: bool = True,
        resolve_rip: bool = False,
    ) -> Optional[int]:
        """Scan for a registered signature ID in the connected process."""
        sig = self.get_signature(sig_id)
        if sig is None:
            raise KeyError(f"Unknown signature ID: '{sig_id}'")

        mod = sig.get("module")
        if mod == "main":
            mod = sig.get("process_name") or getattr(memory_engine, "process_name", None)

        match_addr = self.scan_aob(
            memory_engine=memory_engine,
            aob_str=sig["pattern"],
            module_name=mod,
            use_cache=use_cache,
            cache_key=sig_id,
        )
        if match_addr is None:
            return None

        if resolve_rip and sig.get("rip_relative"):
            rip_offset = int(sig.get("rip_offset", 3))
            inst_len = int(sig.get("instruction_length", 7))
            return self.resolve_rip_relative(memory_engine, match_addr, rip_offset, inst_len)

        return match_addr

    # ------------------------------------------------------------------
    # Offset Caching
    # ------------------------------------------------------------------

    @staticmethod
    def _make_cache_key(
        key: str,
        process_name: Optional[str] = None,
        module_name: Optional[str] = None,
    ) -> str:
        proc = (process_name or "").strip().lower()
        mod = (module_name or "").strip().lower()
        return f"{proc}::{mod}::{key.strip()}"

    def get_cached_offset(
        self,
        key: str,
        process_name: Optional[str] = None,
        module_name: Optional[str] = None,
    ) -> Optional[int]:
        """Return cached address if present, otherwise None."""
        entry = self.get_cache_entry(key, process_name=process_name, module_name=module_name)
        return entry["address"] if entry is not None else None

    def get_cache_entry(
        self,
        key: str,
        process_name: Optional[str] = None,
        module_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Return full cached entry metadata (address, rva, module, process, pattern)."""
        full_key = self._make_cache_key(key, process_name, module_name)
        entry = self._offset_cache.get(full_key)
        return dict(entry) if entry is not None else None

    def set_cached_offset(
        self,
        key: str,
        address: int,
        process_name: str = "",
        module_name: str = "",
        module_base: Optional[int] = None,
        pattern: str = "",
    ) -> None:
        """Store a resolved address (and optional ASLR-relative RVA) in the offset cache."""
        full_key = self._make_cache_key(key, process_name, module_name)
        rva = (address - module_base) if (module_base is not None and address >= module_base) else None
        self._offset_cache[full_key] = {
            "key": key,
            "address": int(address),
            "rva": rva,
            "process": process_name,
            "module": module_name,
            "pattern": pattern,
        }

    def invalidate_cache(
        self,
        key: Optional[str] = None,
        process_name: Optional[str] = None,
    ) -> int:
        """Invalidate matching cache entries and return the number of entries removed."""
        if key is None and process_name is None:
            count = len(self._offset_cache)
            self._offset_cache.clear()
            return count

        proc_l = process_name.lower() if process_name else None
        to_delete = []
        for full_key, entry in self._offset_cache.items():
            if key is not None and entry.get("key") != key:
                continue
            if proc_l is not None and entry.get("process", "").lower() != proc_l:
                continue
            to_delete.append(full_key)

        for k in to_delete:
            del self._offset_cache[k]
        return len(to_delete)

    def clear_cache(self) -> None:
        """Clear all cached offsets."""
        self._offset_cache.clear()

    def save_cache(self, path: Optional[str] = None) -> str:
        """Persist the offset cache to a JSON file."""
        target = path or self.cache_path
        if not target:
            raise ValueError("No cache_path specified for saving offset cache.")
        parent = os.path.dirname(os.path.abspath(target))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            json.dump(self._offset_cache, f, indent=2)
        return target

    def load_cache(self, path: Optional[str] = None) -> int:
        """Load cached offsets from a JSON file and return entry count."""
        target = path or self.cache_path
        if not target or not os.path.exists(target):
            return 0
        with open(target, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            self._offset_cache = data
        return len(self._offset_cache)

    # ------------------------------------------------------------------
    # Auto-Assembler AOB Injection Script Generation
    # ------------------------------------------------------------------

    @staticmethod
    def _sanitize_symbol(name: str) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9_]", "_", name.strip()).upper()
        cleaned = re.sub(r"_+", "_", cleaned).strip("_")
        return f"INJECT_{cleaned}" if cleaned else "INJECT_AOB"

    def generate_aob_injection_script(
        self,
        name: str,
        module_name: str,
        aob_pattern: str,
        hook_code: Optional[str] = None,
        original_code: Optional[str] = None,
        original_bytes: Optional[str] = None,
        mode: str = "hook",
        nop_count: int = 5,
        alloc_size: int = 2048,
        symbol_name: Optional[str] = None,
    ) -> str:
        """
        Generate a Cheat Engine Auto-Assembler [ENABLE]/[DISABLE] script
        using `aobscanmodule` for either a code-cave hook or a NOP patch.
        """
        if mode not in ("hook", "nop"):
            raise ValueError(f"Unsupported injection mode '{mode}'. Use 'hook' or 'nop'.")

        self.parse_aob(aob_pattern)
        sym = symbol_name or self._sanitize_symbol(name)
        mod_quoted = f'"{module_name}"' if not module_name.startswith('"') else module_name
        normalized_pattern = " ".join(aob_pattern.strip().split())

        if mode == "nop":
            nops = " ".join(["90"] * max(1, int(nop_count)))
            restore_line = (
                f"  db {original_bytes.strip()}"
                if original_bytes
                else f"  // Restore original {nop_count} bytes at {sym}"
            )
            return (
                f"[ENABLE]\n"
                f"// {name} - AOB NOP Patch\n"
                f"aobscanmodule({sym}, {mod_quoted}, {normalized_pattern})\n"
                f"registersymbol({sym})\n\n"
                f"{sym}:\n"
                f"  db {nops}\n\n"
                f"[DISABLE]\n"
                f"{sym}:\n"
                f"{restore_line}\n"
                f"unregistersymbol({sym})\n"
            )

        hook_block = hook_code.rstrip() if hook_code else "  // Custom injected payload"
        orig_block = original_code.rstrip() if original_code else "  // Original instruction(s)"
        restore_line = (
            f"  db {original_bytes.strip()}"
            if original_bytes
            else f"  // Restore original bytes at {sym}"
        )

        return (
            f"[ENABLE]\n"
            f"// {name} - AOB Code Injection\n"
            f"aobscanmodule({sym}, {mod_quoted}, {normalized_pattern})\n"
            f"alloc(newmem, {alloc_size}, {mod_quoted})\n"
            f"label(code)\n"
            f"label(return)\n\n"
            f"newmem:\n"
            f"{hook_block}\n\n"
            f"code:\n"
            f"{orig_block}\n"
            f"  jmp return\n\n"
            f"{sym}:\n"
            f"  jmp newmem\n"
            f"return:\n"
            f"registersymbol({sym})\n\n"
            f"[DISABLE]\n"
            f"{sym}:\n"
            f"{restore_line}\n"
            f"unregistersymbol({sym})\n"
            f"dealloc(newmem)\n"
        )

    def generate_script_for_signature(
        self,
        sig_id: str,
        process_name: Optional[str] = None,
        mode: str = "hook",
        hook_code: Optional[str] = None,
        original_code: Optional[str] = None,
        original_bytes: Optional[str] = None,
    ) -> str:
        """Generate an Auto-Assembler AOB injection script from a library signature ID."""
        sig = self.get_signature(sig_id)
        if sig is None:
            raise KeyError(f"Unknown signature ID: '{sig_id}'")

        mod = sig.get("module") or "main"
        if mod == "main":
            mod = process_name or sig.get("process_name") or "game.exe"

        return self.generate_aob_injection_script(
            name=sig.get("name", sig_id),
            module_name=mod,
            aob_pattern=sig["pattern"],
            hook_code=hook_code,
            original_code=original_code,
            original_bytes=original_bytes,
            mode=mode,
            nop_count=int(sig.get("hook_size", 5)),
        )
