import os
import re
import time
import ctypes
import logging
from typing import Optional, List, Union, Dict
import pymem
import pymem.process
import pymem.pattern

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s - %(message)s")

class MemoryEngine:
    """
    Robust memory reading, writing, pointer resolution and pattern scanning engine.
    Supports 32-bit and 64-bit processes, universal address and module string parsing,
    leak-free process connection caching, and pointer chain walking.
    """
    def __init__(self, process_name: str = "spiderman.exe"):
        self.process_name = process_name
        self.pm: Optional[pymem.Pymem] = None
        self.base_address: int = 0
        self.is_connected: bool = False
        self._connected_process_name: str = ""
        self._module_cache: Dict[str, int] = {}

    @property
    def is_64_bit(self) -> bool:
        """Determines if the hooked process is 64-bit (x64) or 32-bit (x86/WoW64)."""
        if not self.is_connected or not self.pm or not self.pm.process_handle:
            return True
        try:
            return pymem.process.is_64_bit(self.pm.process_handle)
        except Exception:
            return True

    def connect(self) -> bool:
        """
        Attempt to hook into target process and retrieve base module.
        Validates existing process handle before re-hooking to prevent Win32 handle leaks.
        """
        if not self.process_name:
            self.disconnect()
            return False

        # If already connected to the same process, verify the handle is still valid
        if self.is_connected and self.pm and self.pm.process_handle:
            if getattr(self, "_connected_process_name", "").lower() == self.process_name.lower():
                exit_code = ctypes.c_ulong()
                # STILL_ACTIVE = 259
                if ctypes.windll.kernel32.GetExitCodeProcess(self.pm.process_handle, ctypes.byref(exit_code)):
                    if exit_code.value == 259:
                        return True

        # Process changed, died, or not yet connected - cleanly disconnect old handles first
        self.disconnect()

        try:
            self.pm = pymem.Pymem(self.process_name)
            module = pymem.process.module_from_name(self.pm.process_handle, self.process_name)
            if not module and not self.process_name.lower().endswith(".exe"):
                module = pymem.process.module_from_name(self.pm.process_handle, self.process_name + ".exe")
            if module:
                self.base_address = module.lpBaseOfDll
            else:
                try:
                    self.base_address = self.pm.base_address
                except Exception:
                    self.base_address = 0

            if self.base_address > 0:
                self.is_connected = True
                self._connected_process_name = self.process_name
                self._module_cache[self.process_name.lower()] = self.base_address
                logging.info(f"Connected to {self.process_name} (PID: {self.pm.process_id}, Base: 0x{self.base_address:X})")
                return True
            else:
                self.disconnect()
        except Exception:
            self.disconnect()
        return False

    def disconnect(self):
        """Detach cleanly from the process and close open handles."""
        self.is_connected = False
        if self.pm:
            try:
                self.pm.close_process()
            except Exception:
                pass
            self.pm = None
        self.base_address = 0
        self._connected_process_name = ""
        self._module_cache.clear()

    def get_module_base(self, module_name: str) -> Optional[int]:
        """
        Retrieves the base address of a loaded module (e.g. 'GTA5.exe', 'UnityPlayer.dll').
        Uses internal caching to avoid redundant module enumeration calls.
        Supports case-insensitivity and automatic extension matching.
        """
        if not self.is_connected:
            return None

        clean_name = module_name.strip('"\'').lower()
        if clean_name in self._module_cache:
            return self._module_cache[clean_name]

        proc_lower = self.process_name.lower()
        # Fallback: if matches current process name (with or without .exe) and base_address is known
        if self.base_address > 0:
            if clean_name == proc_lower or (not clean_name.endswith(('.exe', '.dll')) and clean_name + ".exe" == proc_lower):
                self._module_cache[clean_name] = self.base_address
                return self.base_address

        if self.pm and self.pm.process_handle:
            try:
                mod = pymem.process.module_from_name(self.pm.process_handle, clean_name)
                if not mod and not clean_name.endswith(('.exe', '.dll')):
                    mod = pymem.process.module_from_name(self.pm.process_handle, clean_name + ".exe")
                    if not mod:
                        mod = pymem.process.module_from_name(self.pm.process_handle, clean_name + ".dll")
                if mod:
                    self._module_cache[clean_name] = mod.lpBaseOfDll
                    return mod.lpBaseOfDll
            except Exception:
                pass

        return None

    def parse_address(self, address: Union[str, int]) -> Optional[int]:
        """
        Universal address parser for:
        - Module strings with offset: '"GTA5.exe"+01C3A100', '\'UnityPlayer.dll\'+015F3C00', 'game.exe+0x1000'
        - Relative offsets without module: '+01C3A100', '+0x1000'
        - Raw hex strings: '0x140001000', '140001000'
        - Integers: 0x140001000
        """
        if isinstance(address, int):
            return address
        if not isinstance(address, str):
            return None

        addr_str = address.strip()
        if not addr_str:
            return None

        # Pattern: "module.ext"+offset or 'module.ext'+offset or module.ext+offset (with + or -)
        m = re.match(r'^(?:"([^"]+)"|\'([^\']+)\'|([a-zA-Z0-9_\.\-]+))\s*([+-])\s*(0x[0-9a-fA-F]+|[0-9a-fA-F]+)$', addr_str)
        if m:
            mod_name = m.group(1) or m.group(2) or m.group(3)
            sign = m.group(4)
            raw_off = m.group(5)
            try:
                offset = int(raw_off, 16)
            except ValueError:
                try:
                    offset = int(raw_off, 0)
                except ValueError:
                    return None

            base = self.get_module_base(mod_name)
            if base is None:
                return None
            return (base + offset) if sign == '+' else (base - offset)

        # Standalone relative offset without module: "+01C3A100", "+0x1000", "-0x50"
        m_rel = re.match(r'^([+-])\s*(0x[0-9a-fA-F]+|[0-9a-fA-F]+)$', addr_str)
        if m_rel:
            sign = m_rel.group(1)
            raw_off = m_rel.group(2)
            try:
                offset = int(raw_off, 16)
            except ValueError:
                try:
                    offset = int(raw_off, 0)
                except ValueError:
                    return None
            if self.base_address > 0:
                return (self.base_address + offset) if sign == '+' else (self.base_address - offset)

        # Standalone module name: "GTA5.exe" or UnityPlayer.dll
        clean_name = addr_str.strip('"\'')
        if clean_name.lower().endswith(('.exe', '.dll')):
            return self.get_module_base(clean_name)

        # Direct hex / decimal address string
        try:
            if addr_str.lower().startswith("0x"):
                return int(addr_str, 16)
            return int(addr_str, 16)
        except ValueError:
            try:
                return int(addr_str, 10)
            except ValueError:
                return None

    def resolve_pointer(self, base: Union[str, int], offsets: Optional[List[Union[int, str]]] = None) -> Optional[int]:
        """
        Resolves multi-level 64-bit or 32-bit pointer chains.
        Supports module address strings ('"GTA5.exe"+01C3A100'), raw base offsets,
        and handles both integer and string representations of offsets.
        Example: [[base_address + base_offset] + off1] + off2 ...
        """
        if not self.is_connected:
            return None

        if isinstance(base, str):
            current_addr = self.parse_address(base)
            if current_addr is None:
                return None
        elif isinstance(base, int):
            if base == 0:
                current_addr = self.base_address
            elif self.base_address > 0 and base < self.base_address and base < 0x10000000:
                # Relative base offset
                current_addr = self.base_address + base
            else:
                # Absolute integer address
                current_addr = base
        else:
            return None

        if not offsets:
            return current_addr

        # Sanitize and convert offsets to integers
        parsed_offsets: List[int] = []
        for off in offsets:
            if isinstance(off, int):
                parsed_offsets.append(off)
            elif isinstance(off, str):
                off_clean = off.strip()
                try:
                    parsed_offsets.append(int(off_clean, 16) if "0x" in off_clean.lower() else int(off_clean))
                except ValueError:
                    try:
                        parsed_offsets.append(int(off_clean, 16))
                    except ValueError:
                        return None
            else:
                return None

        if not parsed_offsets:
            return current_addr

        if not self.pm:
            return None

        try:
            # Walk through pointer chain
            for offset in parsed_offsets[:-1]:
                if self.is_64_bit:
                    current_addr = self.pm.read_longlong(current_addr)
                else:
                    raw_val = self.pm.read_int(current_addr)
                    current_addr = (raw_val & 0xFFFFFFFF) if raw_val is not None else None

                if not current_addr or current_addr <= 0:
                    return None
                current_addr += offset

            if self.is_64_bit:
                final_addr = self.pm.read_longlong(current_addr)
            else:
                raw_val = self.pm.read_int(current_addr)
                final_addr = (raw_val & 0xFFFFFFFF) if raw_val is not None else None

            if not final_addr or final_addr <= 0:
                return None
            return final_addr + parsed_offsets[-1]
        except Exception:
            # Memory read violation or unallocated address
            return None

    def read_float(self, address: int) -> Optional[float]:
        if not self.is_connected or not self.pm:
            return None
        try:
            return self.pm.read_float(address)
        except Exception:
            return None

    def write_float(self, address: int, value: float) -> bool:
        if not self.is_connected or not self.pm:
            return False
        try:
            self.pm.write_float(address, float(value))
            return True
        except Exception:
            return False

    def read_double(self, address: int) -> Optional[float]:
        if not self.is_connected or not self.pm:
            return None
        try:
            return self.pm.read_double(address)
        except Exception:
            return None

    def write_double(self, address: int, value: float) -> bool:
        if not self.is_connected or not self.pm:
            return False
        try:
            self.pm.write_double(address, float(value))
            return True
        except Exception:
            return False

    def read_int(self, address: int) -> Optional[int]:
        if not self.is_connected or not self.pm:
            return None
        try:
            return self.pm.read_int(address)
        except Exception:
            return None

    def write_int(self, address: int, value: int) -> bool:
        if not self.is_connected or not self.pm:
            return False
        try:
            self.pm.write_int(address, int(value))
            return True
        except Exception:
            return False

    def read_bytes(self, address: int, length: int) -> Optional[bytes]:
        """Read raw bytes from target process memory."""
        if not self.is_connected or not self.pm or length <= 0:
            return None
        try:
            return self.pm.read_bytes(address, int(length))
        except Exception:
            return None

    def write_bytes(self, address: int, data: bytes) -> bool:
        """Write raw bytes (useful for NOPing instructions like 0x90)."""
        if not self.is_connected or not self.pm:
            return False
        try:
            self.pm.write_bytes(address, data, len(data))
            return True
        except Exception:
            return False

    def patch_bytes(self, address: int, new_bytes: bytes) -> Optional[bytes]:
        """
        Safely patch bytes at address (temporarily enabling PAGE_EXECUTE_READWRITE
        via VirtualProtectEx when available) and return original bytes for rollback.
        """
        if not self.is_connected or not self.pm or not new_bytes:
            return None

        length = len(new_bytes)
        original = self.read_bytes(address, length)
        if original is None:
            return None

        PAGE_EXECUTE_READWRITE = 0x40
        old_protect = ctypes.c_ulong(0)
        protect_changed = False
        handle = getattr(self.pm, "process_handle", None)

        try:
            if isinstance(handle, int) and handle > 0:
                try:
                    protect_changed = bool(
                        ctypes.windll.kernel32.VirtualProtectEx(
                            ctypes.c_void_p(handle),
                            ctypes.c_void_p(address),
                            ctypes.c_size_t(length),
                            PAGE_EXECUTE_READWRITE,
                            ctypes.byref(old_protect),
                        )
                    )
                except Exception:
                    protect_changed = False

            self.pm.write_bytes(address, new_bytes, length)
            return original
        except Exception:
            return None
        finally:
            if protect_changed and isinstance(handle, int) and handle > 0:
                try:
                    tmp = ctypes.c_ulong(0)
                    ctypes.windll.kernel32.VirtualProtectEx(
                        ctypes.c_void_p(handle),
                        ctypes.c_void_p(address),
                        ctypes.c_size_t(length),
                        old_protect.value,
                        ctypes.byref(tmp),
                    )
                except Exception:
                    pass

    def aob_scan(self, pattern: Union[str, bytes], module_name: Optional[str] = None) -> Optional[int]:
        """Array of Bytes (AOB) signature scanning (supports wildcard string or regex bytes)."""
        if not self.is_connected or not self.pm:
            return None
        target_mod = module_name or self.process_name
        if isinstance(pattern, str):
            from core.pattern_scanner import PatternScanner
            return PatternScanner.scan_module_aob(self.pm, target_mod, pattern)
        try:
            module = pymem.process.module_from_name(self.pm.process_handle, target_mod)
            return pymem.pattern.pattern_scan_module(self.pm.process_handle, module, pattern)
        except Exception:
            return None
