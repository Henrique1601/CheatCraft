import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from core.aob_library import AOBLibrary, DEFAULT_SIGNATURES_PATH
from memory_engine import MemoryEngine


class TestAOBLibrary(unittest.TestCase):
    def setUp(self):
        self.lib = AOBLibrary()

    def test_load_default_signatures_and_required_engines(self):
        self.assertTrue(os.path.exists(DEFAULT_SIGNATURES_PATH))
        engines = self.lib.list_engines()
        expected_engines = [
            "Unity/Mono",
            "Unreal Engine 4/5",
            "RE Engine",
            "FromSoftware",
            "RAGE",
            "Creation Engine",
        ]
        for eng in expected_engines:
            self.assertIn(eng, engines, f"Missing required engine: {eng}")

        titles = self.lib.list_titles()
        self.assertGreaterEqual(len(titles), 6)
        self.assertIn("elden_ring", titles)
        self.assertIn("gta5", titles)

        # Every signature in the library must have a valid AOB pattern with wildcards or hex bytes
        all_sigs = self.lib.find_signatures()
        self.assertGreater(len(all_sigs), 15)
        for sig in all_sigs:
            pattern_bytes, mask = self.lib.parse_aob(sig["pattern"])
            self.assertEqual(len(pattern_bytes), len(mask))
            self.assertGreater(len(pattern_bytes), 0)

    def test_signature_lookup_and_filtering(self):
        sig = self.lib.get_signature("ue_gworld_x64")
        self.assertIsNotNone(sig)
        self.assertEqual(sig["engine"], "Unreal Engine 4/5")
        self.assertTrue(sig["rip_relative"])

        self.assertIsNone(self.lib.get_signature("nonexistent_sig_id"))

        fromsoft_sigs = self.lib.find_signatures(engine="FromSoftware")
        self.assertGreaterEqual(len(fromsoft_sigs), 3)
        for s in fromsoft_sigs:
            self.assertEqual(s["engine"], "FromSoftware")

        gta_sigs = self.lib.find_signatures(process_name="GTA5.exe")
        self.assertGreaterEqual(len(gta_sigs), 2)

        ammo_sigs = self.lib.find_signatures(query="ammo")
        self.assertGreaterEqual(len(ammo_sigs), 2)

        unity_mod_sigs = self.lib.find_signatures(module="GameAssembly.dll")
        self.assertGreaterEqual(len(unity_mod_sigs), 2)

    def test_add_signature_and_validation(self):
        added = self.lib.add_signature(
            {
                "id": "custom_test_sig",
                "name": "Custom Test Signature",
                "module": "test.exe",
                "pattern": "48 89 5C 24 ?? 57",
            },
            engine="Unity/Mono",
        )
        self.assertEqual(added["id"], "custom_test_sig")
        self.assertIsNotNone(self.lib.get_signature("custom_test_sig"))

        with self.assertRaises(ValueError):
            self.lib.add_signature({"id": "bad_sig", "pattern": "48 ZZ 5C"})

    def test_wildcard_parsing_and_byte_buffer_scanning(self):
        pattern_bytes, mask = self.lib.parse_aob("48 8B 05 ?? ?? ?? ?? 48 85 C0")
        self.assertEqual(mask, "xxx????xxx")
        self.assertEqual(len(pattern_bytes), 10)
        self.assertEqual(pattern_bytes[:3], b"\x48\x8b\x05")
        self.assertEqual(pattern_bytes[7:], b"\x48\x85\xc0")

        pymem_pat = self.lib.to_pymem_pattern("48 2E ?? 90")
        self.assertIn(b".", pymem_pat)

        buffer = (
            b"\x90\x90"
            b"\x48\x8b\x05\x11\x22\x33\x44\x48\x85\xc0"
            b"\xcc\xcc"
            b"\x48\x8b\x05\xaa\xbb\xcc\xdd\x48\x85\xc0"
        )
        self.assertTrue(self.lib.match_bytes(buffer, "48 8B 05 ?? ?? ?? ?? 48 85 C0", offset=2))
        self.assertFalse(self.lib.match_bytes(buffer, "48 8B 05 ?? ?? ?? ?? 48 85 C0", offset=0))

        hits = self.lib.scan_bytes(buffer, "48 8B 05 ?? ?? ?? ?? 48 85 C0", base_address=0x140000000)
        self.assertEqual(hits, [0x140000002, 0x14000000E])

        first_hit = self.lib.scan_bytes_first(buffer, "48 8B 05 ?? ?? ?? ?? 48 85 C0", base_address=0x140000000)
        self.assertEqual(first_hit, 0x140000002)

        self.assertIsNone(self.lib.scan_bytes_first(buffer, "FF EE DD CC"))

        with self.assertRaises(ValueError):
            self.lib.parse_aob("")

    @patch("core.aob_library.PatternScanner.scan_module_aob")
    def test_scan_aob_and_offset_caching(self, mock_scan_module):
        mock_scan_module.return_value = 0x7FF600123450

        mem = MemoryEngine(process_name="eldenring.exe")
        mem.is_connected = True
        mem.pm = MagicMock()
        mem.base_address = 0x7FF600000000
        mem._module_cache["eldenring.exe"] = 0x7FF600000000

        # First scan hits PatternScanner
        addr1 = self.lib.scan_signature(mem, "er_world_chr_man", use_cache=True)
        self.assertEqual(addr1, 0x7FF600123450)
        self.assertEqual(mock_scan_module.call_count, 1)

        # Verify RVA was recorded in cache
        cache_entry = self.lib.get_cache_entry("er_world_chr_man", process_name="eldenring.exe", module_name="eldenring.exe")
        self.assertIsNotNone(cache_entry)
        self.assertEqual(cache_entry["rva"], 0x123450)

        # Second scan uses cache and does NOT call PatternScanner again
        addr2 = self.lib.scan_signature(mem, "er_world_chr_man", use_cache=True)
        self.assertEqual(addr2, 0x7FF600123450)
        self.assertEqual(mock_scan_module.call_count, 1)

        # Invalidate cache forces a fresh scan
        removed = self.lib.invalidate_cache(key="er_world_chr_man")
        self.assertEqual(removed, 1)
        addr3 = self.lib.scan_signature(mem, "er_world_chr_man", use_cache=True)
        self.assertEqual(addr3, 0x7FF600123450)
        self.assertEqual(mock_scan_module.call_count, 2)

    @patch("core.aob_library.PatternScanner.scan_module_aob")
    def test_rip_relative_resolution_and_disconnected_engine(self, mock_scan_module):
        mock_scan_module.return_value = 0x140001000
        mem = MemoryEngine(process_name="GTA5.exe")
        mem.is_connected = True
        mem.pm = MagicMock()
        mem.base_address = 0x140000000
        mem._module_cache["gta5.exe"] = 0x140000000
        mem.pm.read_int.return_value = 0x01C390F9  # disp = 0x01C390F9

        # match at 0x140001000, inst_len = 7, target = 0x140001000 + 7 + 0x01C390F9 = 0x141C3A100
        target = self.lib.scan_signature(mem, "gta5_world_ptr", use_cache=False, resolve_rip=True)
        self.assertEqual(target, 0x141C3A100)

        disconnected = MemoryEngine(process_name="GTA5.exe")
        self.assertIsNone(self.lib.scan_aob(disconnected, "48 8B 05 ?? ?? ?? ??"))

    def test_cache_persistence_roundtrip(self):
        self.lib.set_cached_offset(
            "gta5_world_ptr",
            address=0x140500100,
            process_name="GTA5.exe",
            module_name="GTA5.exe",
            module_base=0x140000000,
            pattern="48 8B 05 ?? ?? ?? ??",
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = os.path.join(tmpdir, "aob_cache.json")
            self.lib.save_cache(cache_file)
            self.assertTrue(os.path.exists(cache_file))

            reloaded = AOBLibrary(cache_path=cache_file)
            cached_addr = reloaded.get_cached_offset(
                "gta5_world_ptr",
                process_name="GTA5.exe",
                module_name="GTA5.exe",
            )
            self.assertEqual(cached_addr, 0x140500100)

    def test_auto_assembler_script_generation(self):
        hook_script = self.lib.generate_script_for_signature(
            "er_runes_add",
            mode="hook",
            hook_code="  add esi, #1000",
            original_code="  add [rbx+0000006C], esi",
            original_bytes="01 B3 6C 00 00 00",
        )
        self.assertIn("[ENABLE]", hook_script)
        self.assertIn("[DISABLE]", hook_script)
        self.assertIn('aobscanmodule(INJECT_ELDEN_RING_RUNES_GAIN_LOSS, "eldenring.exe", 01 B3 ?? ?? ?? ?? 48 8B 5C 24 ?? 48 83 C4 20)', hook_script)
        self.assertIn("alloc(newmem, 2048, \"eldenring.exe\")", hook_script)
        self.assertIn("registersymbol(INJECT_ELDEN_RING_RUNES_GAIN_LOSS)", hook_script)
        self.assertIn("db 01 B3 6C 00 00 00", hook_script)
        self.assertIn("unregistersymbol(INJECT_ELDEN_RING_RUNES_GAIN_LOSS)", hook_script)
        self.assertIn("dealloc(newmem)", hook_script)

        nop_script = self.lib.generate_script_for_signature(
            "re4_ammo_dec",
            mode="nop",
            original_bytes="29 79 18",
        )
        self.assertIn("db 90 90 90 90 90", nop_script)
        self.assertIn("db 29 79 18", nop_script)

        with self.assertRaises(KeyError):
            self.lib.generate_script_for_signature("does_not_exist")

        with self.assertRaises(ValueError):
            self.lib.generate_aob_injection_script(
                name="Bad",
                module_name="game.exe",
                aob_pattern="90 90",
                mode="invalid_mode",
            )


if __name__ == "__main__":
    unittest.main()
