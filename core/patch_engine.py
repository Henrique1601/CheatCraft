import collections
import datetime
import re
import threading
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

from core.aob_library import AOBLibrary
from core.pattern_scanner import PatternScanner
from memory_engine import MemoryEngine


class EventLog:
    """Thread-safe in-memory ring buffer for diagnostic trainer events."""

    def __init__(self, max_entries: int = 200) -> None:
        self._lock = threading.Lock()
        self._entries: Deque[Dict[str, str]] = collections.deque(maxlen=max_entries)
        self.on_event: Optional[Callable[[Dict[str, str]], None]] = None

    def log(self, level: str, message: str) -> Dict[str, str]:
        entry = {
            "time": datetime.datetime.now().strftime("%H:%M:%S"),
            "level": str(level).upper(),
            "message": str(message),
        }
        with self._lock:
            self._entries.append(entry)
        if self.on_event:
            try:
                self.on_event(entry)
            except Exception:
                pass
        return entry

    def entries(self) -> List[Dict[str, str]]:
        with self._lock:
            return list(self._entries)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def format_all(self) -> str:
        items = self.entries()
        if not items:
            return "Nenhum evento registrado ainda."
        return "\n".join(
            f"[{e['time']}] [{e['level']}] {e['message']}" for e in items
        )

    def export_to_file(self, path: str) -> bool:
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.format_all() + "\n")
            return True
        except Exception:
            return False


def parse_hex_bytes(hex_str: str) -> bytes:
    """
    Parse space-separated hex bytes (e.g. '90 90 90 90 90' or '0xEB 0x12').
    Raises ValueError on empty or invalid tokens.
    """
    if not isinstance(hex_str, str) or not hex_str.strip():
        raise ValueError("Hex bytes string cannot be empty.")

    tokens = hex_str.strip().split()
    out = bytearray()
    for t in tokens:
        clean = t[2:] if t.lower().startswith("0x") else t
        if not re.fullmatch(r"[0-9a-fA-F]{1,2}", clean):
            raise ValueError(f"Invalid hex byte token: '{t}'")
        out.append(int(clean, 16))
    return bytes(out)


class PatchEngine:
    """
    Reversible byte-patch engine for single-player offline games.
    Reuses AOBLibrary for signature IDs and PatternScanner for raw wildcard AoBs,
    verifies optional expected_bytes before patching, and restores original bytes on disable.
    """

    def __init__(
        self,
        memory_engine: MemoryEngine,
        event_log: Optional[EventLog] = None,
        aob_library: Optional[AOBLibrary] = None,
    ) -> None:
        self.mem = memory_engine
        self.event_log = event_log or EventLog()
        self.aob_library = aob_library
        self.active_patches: Dict[str, Dict[str, Any]] = {}

    def apply_patch(self, cheat_id: str, cheat: Dict[str, Any]) -> Tuple[bool, str]:
        desc = cheat.get("description", cheat_id)
        if not self.mem or not self.mem.is_connected or not self.mem.pm:
            msg = "Processo do jogo não conectado"
            self.event_log.log("WARN", f"Patch '{desc}' ignorado: {msg}")
            return False, msg

        if cheat_id in self.active_patches:
            return True, "Patch já aplicado"

        raw_patch = cheat.get("patch_bytes", "")
        try:
            new_bytes = parse_hex_bytes(raw_patch)
        except ValueError as e:
            msg = f"Bytes de patch inválidos: {e}"
            self.event_log.log("ERROR", f"Patch '{desc}': {msg}")
            return False, msg

        target_addr: Optional[int] = None
        patch_offset = int(cheat.get("patch_offset", 0))
        aob_id = cheat.get("aob_id")
        aob_pat = cheat.get("aob") or cheat.get("aob_pattern")

        if aob_id and self.aob_library and self.aob_library.get_signature(aob_id):
            base_hit = self.aob_library.scan_signature(self.mem, aob_id, resolve_rip=False)
            if base_hit is not None:
                target_addr = base_hit + patch_offset
        elif aob_pat:
            target_mod = cheat.get("module") or self.mem.process_name
            base_hit = None
            if target_mod:
                base_hit = PatternScanner.scan_module_aob(self.mem.pm, target_mod, aob_pat)
            if base_hit is None:
                hits = PatternScanner.scan_process_aob(
                    self.mem.pm, aob_pat, executable_only=True, max_results=1
                )
                base_hit = hits[0] if hits else None
            if base_hit is not None:
                target_addr = base_hit + patch_offset
        else:
            addr_spec = cheat.get("address", cheat.get("base_offset"))
            if addr_spec is not None:
                resolved = self.mem.resolve_pointer(addr_spec, cheat.get("offsets", []))
                if resolved and resolved > 0:
                    target_addr = resolved

        if target_addr is None or target_addr <= 0:
            msg = "Assinatura AoB ou endereço não encontrado"
            self.event_log.log("ERROR", f"Patch '{desc}': {msg}")
            return False, msg

        current = self.mem.read_bytes(target_addr, len(new_bytes))
        if current is None:
            msg = f"Falha ao ler bytes em 0x{target_addr:X}"
            self.event_log.log("ERROR", f"Patch '{desc}': {msg}")
            return False, msg

        expected_raw = cheat.get("expected_bytes")
        if expected_raw:
            try:
                expected = parse_hex_bytes(expected_raw)
            except ValueError as e:
                msg = f"expected_bytes inválido: {e}"
                self.event_log.log("ERROR", f"Patch '{desc}': {msg}")
                return False, msg
            if current != expected:
                msg = (
                    "Bytes atuais diferem do esperado — possível atualização do jogo; "
                    "patch abortado com segurança"
                )
                self.event_log.log("WARN", f"Patch '{desc}' em 0x{target_addr:X}: {msg}")
                return False, msg

        original = self.mem.patch_bytes(target_addr, new_bytes)
        if original is None:
            msg = f"Falha ao escrever patch em 0x{target_addr:X}"
            self.event_log.log("ERROR", f"Patch '{desc}': {msg}")
            return False, msg

        proc_name = (
            cheat.get("_process_name")
            or getattr(self.mem, "_connected_process_name", "")
            or self.mem.process_name
            or ""
        )
        self.active_patches[cheat_id] = {
            "address": target_addr,
            "original_bytes": original,
            "patch_bytes": new_bytes,
            "process_name": proc_name,
            "description": desc,
        }
        msg = f"Patch '{desc}' aplicado em 0x{target_addr:X} ({len(new_bytes)} bytes)"
        self.event_log.log("OK", msg)
        return True, msg

    def revert_patch(self, cheat_id: str) -> Tuple[bool, str]:
        record = self.active_patches.pop(cheat_id, None)
        if record is None:
            return False, "Patch não estava ativo"

        desc = record["description"]
        addr = record["address"]
        orig = record["original_bytes"]
        rec_proc = str(record.get("process_name", "")).lower()
        conn_proc = str(
            getattr(self.mem, "_connected_process_name", "") or getattr(self.mem, "process_name", "")
        ).lower()

        if self.mem and self.mem.is_connected and self.mem.pm:
            if not rec_proc or not conn_proc or rec_proc == conn_proc:
                restored = self.mem.patch_bytes(addr, orig)
                if restored is None:
                    msg = f"Falha ao restaurar bytes originais de '{desc}' em 0x{addr:X}"
                    self.event_log.log("WARN", msg)
                    return False, msg

        msg = f"Patch '{desc}' revertido em 0x{addr:X} ({len(orig)} bytes restaurados)"
        self.event_log.log("OK", msg)
        return True, msg

    def revert_all(self) -> int:
        count = 0
        for cid in list(self.active_patches.keys()):
            ok, _ = self.revert_patch(cid)
            if ok:
                count += 1
        return count
