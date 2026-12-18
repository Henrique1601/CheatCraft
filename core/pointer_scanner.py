import ctypes
import struct
from typing import Any, Dict, List, Optional
import pymem
import pymem.process
import pymem.ressources.kernel32
import pymem.ressources.structure

from memory_engine import MemoryEngine

PAGE_READWRITE = 0x04
PAGE_WRITECOPY = 0x08
PAGE_EXECUTE_READWRITE = 0x40
PAGE_EXECUTE_WRITECOPY = 0x80
MEM_COMMIT = 0x1000
WRITABLE_FLAGS = PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY


class PointerScanner:
    """
    Universal pointer scanner and live value reader for CheatCraft Studio.
    Discovers static module-relative pointer chains pointing to a dynamically
    allocated address (e.g., found via MemoryScanner) so cheats survive restarts.
    """

    @staticmethod
    def read_current_value(mem: MemoryEngine, address: int, val_type: str = "4 Bytes") -> Optional[Any]:
        """Read the current value at `address` according to `val_type`."""
        if not mem or not mem.is_connected:
            return None
        if val_type == "Float":
            val = mem.read_float(address)
            return round(val, 3) if val is not None else None
        if val_type == "Double":
            return mem.read_double(address)
        return mem.read_int(address)

    @classmethod
    def find_pointer_chains(
        cls,
        mem: MemoryEngine,
        target_address: int,
        max_offset: int = 0x400,
        max_results: int = 25,
        modules: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Scan loaded module data regions for 1-level static pointers referencing
        [target_address - max_offset, target_address].
        Supports both 32-bit and 64-bit target processes.
        """
        if not mem or not mem.is_connected or not mem.pm or not mem.pm.process_handle:
            return []

        ptr_size = 8 if mem.is_64_bit else 4
        unpack_fmt = "<Q" if mem.is_64_bit else "<I"
        results: List[Dict[str, Any]] = []

        try:
            loaded_modules = list(pymem.process.enum_process_module(mem.pm.process_handle))
        except Exception:
            loaded_modules = []

        if modules:
            wanted = {m.lower() for m in modules}
            loaded_modules = [m for m in loaded_modules if m.name.lower() in wanted]

        for mod in loaded_modules:
            if len(results) >= max_results:
                break
            mod_base = mod.lpBaseOfDll
            mod_size = mod.SizeOfImage
            if not mod_base or not mod_size:
                continue

            results.extend(
                cls._scan_range_for_pointers(
                    mem=mem,
                    mod_name=mod.name,
                    mod_base=mod_base,
                    start_addr=mod_base,
                    end_addr=mod_base + mod_size,
                    target_address=target_address,
                    max_offset=max_offset,
                    ptr_size=ptr_size,
                    unpack_fmt=unpack_fmt,
                    limit=max_results - len(results),
                )
            )

        return results

    @staticmethod
    def _scan_range_for_pointers(
        mem: MemoryEngine,
        mod_name: str,
        mod_base: int,
        start_addr: int,
        end_addr: int,
        target_address: int,
        max_offset: int,
        ptr_size: int,
        unpack_fmt: str,
        limit: int,
    ) -> List[Dict[str, Any]]:
        found: List[Dict[str, Any]] = []
        current = start_addr
        low_bound = max(0, target_address - max_offset)

        while current < end_addr and len(found) < limit:
            mbi = pymem.ressources.structure.MEMORY_BASIC_INFORMATION()
            ok = pymem.ressources.kernel32.VirtualQueryEx(
                mem.pm.process_handle,
                ctypes.c_void_p(current),
                ctypes.byref(mbi),
                ctypes.sizeof(mbi),
            )
            if not ok or mbi.RegionSize <= 0:
                break

            region_end = min(end_addr, mbi.BaseAddress + mbi.RegionSize)
            if mbi.State == MEM_COMMIT and (mbi.Protect & WRITABLE_FLAGS):
                read_size = region_end - max(current, mbi.BaseAddress)
                if read_size >= ptr_size:
                    try:
                        buf = mem.pm.read_bytes(max(current, mbi.BaseAddress), read_size)
                        base_ptr_addr = max(current, mbi.BaseAddress)
                        for off in range(0, len(buf) - ptr_size + 1, ptr_size):
                            (ptr_val,) = struct.unpack_from(unpack_fmt, buf, off)
                            if low_bound <= ptr_val <= target_address:
                                rva = (base_ptr_addr + off) - mod_base
                                final_offset = target_address - ptr_val
                                found.append({
                                    "address": f'"{mod_name}"+{rva:X}',
                                    "offsets": [final_offset],
                                    "module": mod_name,
                                    "rva": rva,
                                    "resolved": target_address,
                                })
                                if len(found) >= limit:
                                    break
                    except Exception:
                        pass

            next_addr = mbi.BaseAddress + mbi.RegionSize
            if next_addr <= current:
                break
            current = next_addr

        return found
