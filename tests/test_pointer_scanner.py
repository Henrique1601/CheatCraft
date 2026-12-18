import json
import os
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from core.pointer_scanner import PointerScanner, MEM_COMMIT, PAGE_READWRITE
from memory_engine import MemoryEngine


class TestPointerScannerAndPresets(unittest.TestCase):
    def test_read_current_value_types(self):
        mem = MagicMock(spec=MemoryEngine)
        mem.is_connected = True
        mem.read_int.return_value = 16000
        mem.read_float.return_value = 255.1256
        mem.read_double.return_value = 9999.5

        self.assertEqual(PointerScanner.read_current_value(mem, 0x1000, "4 Bytes"), 16000)
        self.assertEqual(PointerScanner.read_current_value(mem, 0x1000, "Float"), 255.126)
        self.assertEqual(PointerScanner.read_current_value(mem, 0x1000, "Double"), 9999.5)

    def test_find_pointer_chains_64bit(self):
        mem = MagicMock(spec=MemoryEngine)
        mem.is_connected = True
        mem.is_64_bit = True
        mem.pm = MagicMock()
        mem.pm.process_handle = 1234

        mod_base = 0x140000000
        target_addr = 0x20001050
        pointed_struct = 0x20001000  # offset = 0x50

        # Buffer at mod_base + 0x100 containing pointed_struct at index 8
        buf = b"\x00" * 8 + struct.pack("<Q", pointed_struct) + b"\x00" * 16
        mem.pm.read_bytes.return_value = buf

        fake_mod = SimpleNamespace(name="Palworld-Win64-Shipping.exe", lpBaseOfDll=mod_base, SizeOfImage=0x1000)

        def fake_vq(handle, addr, mbi_ref, size):
            if addr.value != mod_base:
                return 0
            mbi = mbi_ref._obj
            mbi.BaseAddress = mod_base
            mbi.RegionSize = len(buf)
            mbi.State = MEM_COMMIT
            mbi.Protect = PAGE_READWRITE
            return 1

        with patch("pymem.process.enum_process_module", return_value=[fake_mod]), \
             patch("pymem.ressources.kernel32.VirtualQueryEx", side_effect=fake_vq):
            chains = PointerScanner.find_pointer_chains(mem, target_addr, max_offset=0x200)

        self.assertEqual(len(chains), 1)
        self.assertEqual(chains[0]["address"], '"Palworld-Win64-Shipping.exe"+8')
        self.assertEqual(chains[0]["offsets"], [0x50])
        self.assertEqual(chains[0]["resolved"], target_addr)

    def test_find_pointer_chains_32bit_goldsrc(self):
        mem = MagicMock(spec=MemoryEngine)
        mem.is_connected = True
        mem.is_64_bit = False
        mem.pm = MagicMock()
        mem.pm.process_handle = 5678

        mod_base = 0x10000000
        target_addr = 0x050001C4
        pointed_struct = 0x05000000  # offset = 0x1C4

        buf = b"\x00" * 12 + struct.pack("<I", pointed_struct) + b"\x00" * 8
        mem.pm.read_bytes.return_value = buf

        fake_mod = SimpleNamespace(name="mp.dll", lpBaseOfDll=mod_base, SizeOfImage=0x1000)

        def fake_vq(handle, addr, mbi_ref, size):
            if addr.value != mod_base:
                return 0
            mbi = mbi_ref._obj
            mbi.BaseAddress = mod_base
            mbi.RegionSize = len(buf)
            mbi.State = MEM_COMMIT
            mbi.Protect = PAGE_READWRITE
            return 1

        with patch("pymem.process.enum_process_module", return_value=[fake_mod]), \
             patch("pymem.ressources.kernel32.VirtualQueryEx", side_effect=fake_vq):
            chains = PointerScanner.find_pointer_chains(mem, target_addr, max_offset=0x400)

        self.assertEqual(len(chains), 1)
        self.assertEqual(chains[0]["address"], '"mp.dll"+C')
        self.assertEqual(chains[0]["offsets"], [0x1C4])

    def test_palworld_and_cs16_presets_and_aob_exist(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "templates", "presets.json"), "r", encoding="utf-8") as f:
            presets = json.load(f)["presets"]
        by_id = {p["id"]: p for p in presets}

        self.assertIn("palworld", by_id)
        pal_ids = {c["id"] for c in by_id["palworld"]["cheats"]}
        self.assertTrue({"pal_hp", "pal_spheres", "pal_gold", "pal_party_hp"}.issubset(pal_ids))

        self.assertIn("cs16", by_id)
        self.assertEqual(by_id["cs16"]["process_name"], "hl.exe")
        cs_ids = {c["id"] for c in by_id["cs16"]["cheats"]}
        self.assertTrue({"cs16_hp", "cs16_armor", "cs16_money", "cs16_ammo"}.issubset(cs_ids))

        with open(os.path.join(root, "templates", "aob_signatures.json"), "r", encoding="utf-8") as f:
            aob = json.load(f)["titles"]
        self.assertIn("palworld", aob)
        self.assertIn("cs16", aob)


if __name__ == "__main__":
    unittest.main()
