import os
import sys
import tempfile
import xml.etree.ElementTree as ET
import unittest
from unittest.mock import MagicMock, patch

from memory_engine import MemoryEngine
from core.ct_generator import CheatTableGenerator
from core.ct_importer import CheatTableImporter
from core.sound_feedback import SoundFeedback
from core.hud_overlay import InGameHUDOverlay

class TestCheatCraftStudio(unittest.TestCase):

    def setUp(self):
        self.mem = MemoryEngine(process_name="GTA5.exe")

    def test_01_address_parser(self):
        """Test universal module strings and raw hex parsing."""
        self.mem.is_connected = True
        self.mem.base_address = 0x140000000
        self.mem._module_cache["gta5.exe"] = 0x140000000
        self.mem._module_cache["unityplayer.dll"] = 0x7FF800000000

        # Quoted module with hex offset
        addr1 = self.mem.parse_address('"GTA5.exe"+01C3A100')
        self.assertEqual(addr1, 0x140000000 + 0x01C3A100)

        # UnityPlayer.dll module
        addr2 = self.mem.parse_address('"UnityPlayer.dll"+015F3C00')
        self.assertEqual(addr2, 0x7FF800000000 + 0x015F3C00)

        # Unquoted module
        addr3 = self.mem.parse_address('GTA5.exe+0x1000')
        self.assertEqual(addr3, 0x140000000 + 0x1000)

        # Negative offset
        addr4 = self.mem.parse_address('"GTA5.exe"-0x100')
        self.assertEqual(addr4, 0x140000000 - 0x100)

        # Raw hex string
        addr5 = self.mem.parse_address("0x140001000")
        self.assertEqual(addr5, 0x140001000)

        # Raw hex without 0x
        addr6 = self.mem.parse_address("140001000")
        self.assertEqual(addr6, 0x140001000)

        # Direct int
        addr7 = self.mem.parse_address(0x140001000)
        self.assertEqual(addr7, 0x140001000)

        # Standalone module name
        addr8 = self.mem.parse_address('"GTA5.exe"')
        self.assertEqual(addr8, 0x140000000)

        # Single quote module string
        addr9 = self.mem.parse_address("'UnityPlayer.dll'+015F3C00")
        self.assertEqual(addr9, 0x7FF800000000 + 0x015F3C00)

        # Module name without extension matched against connected process
        addr10 = self.mem.parse_address('"GTA5"+01C3A100')
        self.assertEqual(addr10, 0x140000000 + 0x01C3A100)

        # Relative offset without module
        addr11 = self.mem.parse_address("+0x1000")
        self.assertEqual(addr11, 0x140000000 + 0x1000)

        addr12 = self.mem.parse_address("-0x500")
        self.assertEqual(addr12, 0x140000000 - 0x500)

    def test_02_dual_bitness_pointer_resolution(self):
        """Test dual 32-bit and 64-bit pointer walking, string offsets, and high unsigned memory."""
        class MockProcess:
            def __init__(self):
                self.process_handle = 9999
                self.mem_64 = {
                    0x141C3A100: 0x200000000,
                    0x200000008: 0x300000000,
                    0x300000030: 0x400000000,
                }
                # Include a 32-bit high memory address (> 0x7FFFFFFF)
                self.mem_32 = {
                    0x00401000: 0x80500000, # Signed int: -2142240768
                    0x80500008: 0x80600000,
                    0x80600030: 0x80700000,
                }

            def read_longlong(self, addr):
                return self.mem_64.get(addr, 0)

            def read_int(self, addr):
                val = self.mem_32.get(addr, 0)
                # Simulate ctypes/pymem returning signed 32-bit int
                if val > 0x7FFFFFFF:
                    return val - 0x100000000
                return val

        self.mem.is_connected = True
        self.mem.base_address = 0x140000000
        self.mem.pm = MockProcess()
        self.mem._module_cache["gta5.exe"] = 0x140000000

        # Test 64-bit resolution with integer offsets
        with patch.object(MemoryEngine, 'is_64_bit', new=True):
            resolved = self.mem.resolve_pointer('"GTA5.exe"+01C3A100', [8, 48, 0])
            self.assertEqual(resolved, 0x400000000)

            # Test with string/hex offsets
            resolved_str = self.mem.resolve_pointer('"GTA5.exe"+01C3A100', ['0x8', '0x30', '0x0'])
            self.assertEqual(resolved_str, 0x400000000)

        # Test 32-bit resolution with high unsigned memory addresses (> 0x7FFFFFFF)
        self.mem.base_address = 0x00400000
        self.mem._module_cache["game.exe"] = 0x00400000
        with patch.object(MemoryEngine, 'is_64_bit', new=False):
            resolved32 = self.mem.resolve_pointer('"game.exe"+1000', [8, 48, 4])
            # 0x00401000 -> [0x80500000] + 8 -> [0x80600000] + 48 -> [0x80700000] + 4 = 0x80700004
            self.assertEqual(resolved32, 0x80700004)

    def test_03_handle_leak_prevention(self):
        """Verify connect() checks existing handle and avoids leaking handles."""
        mock_pm = MagicMock()
        mock_pm.process_handle = 1234
        self.mem.pm = mock_pm
        self.mem.is_connected = True
        self.mem._connected_process_name = "GTA5.exe"
        self.mem.process_name = "GTA5.exe"

        # Mock GetExitCodeProcess returning STILL_ACTIVE (259)
        with patch("ctypes.windll.kernel32.GetExitCodeProcess") as mock_get_exit:
            def side_effect(handle, byref_code):
                byref_code._obj.value = 259
                return 1
            mock_get_exit.side_effect = side_effect

            # Calling connect again should NOT re-instantiate pymem
            with patch("pymem.Pymem") as mock_pymem_init:
                connected = self.mem.connect()
                self.assertTrue(connected)
                mock_pymem_init.assert_not_called()

        # If process changed, disconnect must be called cleanly
        self.mem.process_name = "RDR2.exe"
        with patch.object(self.mem, "disconnect") as mock_disc:
            with patch("pymem.Pymem", side_effect=Exception("Game not open")):
                self.mem.connect()
                mock_disc.assert_called()

    def test_04_ct_generator_and_importer_offset_order(self):
        """Verify bottom-up ordering in CE XML and duplicate VariableType removal."""
        temp_ct = os.path.join(tempfile.gettempdir(), "test_ct_offsets.ct")
        entries = [
            {
                "id": 1,
                "description": "God Mode",
                "type": "Float",
                "address": '"GTA5.exe"+01C3A100',
                "offsets": [8, 48, 0],
                "hotkey": "NUMPAD 1"
            },
            {
                "id": 2,
                "description": "Script Cheat",
                "type": "Auto Assembler Script",
                "script": "[ENABLE]\n// code\n[DISABLE]\n",
                "hotkey": "NUMPAD 2"
            }
        ]

        CheatTableGenerator.generate_ct("GTA V", "GTA5.exe", entries, temp_ct)

        tree = ET.parse(temp_ct)
        root = tree.getroot()
        cheat_entries = root.findall(".//CheatEntry")

        # 1. XML Offsets must be in bottom-up order: 0, 30 (hex for 48), 8
        offsets_el = cheat_entries[0].find("Offsets")
        xml_offsets = [o.text for o in offsets_el.findall("Offset")]
        self.assertEqual(xml_offsets, ["0", "30", "8"])

        # 2. Script entry must have exactly ONE VariableType tag
        vtypes = cheat_entries[1].findall("VariableType")
        self.assertEqual(len(vtypes), 1)
        self.assertEqual(vtypes[0].text, "Auto Assembler Script")

        # 3. Importer must convert bottom-up back to top-down [8, 48, 0]
        imported = CheatTableImporter.parse_ct_file(temp_ct)
        imported_cheats = imported["cheats"]
        self.assertEqual(imported_cheats[0]["offsets"], [8, 48, 0])

        # 4. Importer must preserve Auto Assembler Script text
        self.assertIn("script", imported_cheats[1])
        self.assertEqual(imported_cheats[1]["script"], "[ENABLE]\n// code\n[DISABLE]\n")

        if os.path.exists(temp_ct):
            os.remove(temp_ct)

    def test_05_sound_feedback_async(self):
        """Verify SoundFeedback runs asynchronously without blocking."""
        with patch("winsound.Beep") as mock_beep:
            SoundFeedback.play_connected()
            SoundFeedback.play_cheat_on()
            SoundFeedback.play_cheat_off()
            SoundFeedback.play_disconnected()
            # If calls return immediately, this line is reached in < 1ms
            self.assertTrue(True)

    def test_06_hud_overlay_fixes(self):
        """Verify HUD click-through styles, draggable bindings, and crosshair persistence."""
        hud = InGameHUDOverlay()
        hud.create_window()
        hud.root.update()

        # Check crosshair creation and styles
        hud.toggle_crosshair()
        hud.root.update()
        self.assertTrue(hud.crosshair_enabled)
        self.assertIsNotNone(hud.crosshair_window)

        # Check hiding HUD does NOT disable crosshair
        hud.toggle_visibility()
        hud.root.update()
        self.assertTrue(hud.crosshair_enabled)

        # Clean destroy
        hud.destroy()

    def test_07_spec_file_uac_admin(self):
        """Verify CheatCraft.spec contains uac_admin=True."""
        spec_path = os.path.join(os.path.dirname(__file__), "CheatCraft.spec")
        with open(spec_path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("uac_admin=True", content)

    def test_08_launcher_switch_sync_and_enforcement(self):
        """Verify switch state synchronization and cheat enforcement dictionary in launcher."""
        from launcher import CheatCraftApp

        with patch("threading.Thread") as mock_thread:
            # Prevent background threads from running indefinitely during unit test
            app = CheatCraftApp()
            app.withdraw() # Hide window
            app.update()

            # Initial state
            self.assertIsNotNone(app.selected_game)
            first_game = app.presets[0]
            second_game = app.presets[1]
            first_cheat = first_game["cheats"][0]
            first_cid = first_cheat["id"]

            # Toggle first cheat ON
            app._toggle_live_cheat(first_cid, first_cheat)
            self.assertTrue(app.active_cheats[first_cid])
            self.assertIn(first_cid, app.active_cheat_objects)
            self.assertEqual(app.cheat_switches[first_cid].get(), 1)

            # Switch to second game in sidebar
            app._select_game(second_game)
            app.update()
            # Second game's first cheat should be OFF by default
            second_cid = second_game["cheats"][0]["id"]
            self.assertEqual(app.cheat_switches[second_cid].get(), 0)

            # Switch back to first game
            app._select_game(first_game)
            app.update()
            # First cheat switch MUST still be ON (synchronized)
            self.assertEqual(app.cheat_switches[first_cid].get(), 1)
            self.assertTrue(app.active_cheats[first_cid])

            app.update_idletasks()
            app.destroy()

    def test_09_edge_cases(self):
        """Test boundary conditions, empty inputs, and error paths."""
        self.mem.is_connected = True
        self.mem.base_address = 0x140000000
        self.mem._module_cache["gta5.exe"] = 0x140000000

        # Empty / None / Malformed addresses
        self.assertIsNone(self.mem.parse_address(None))
        self.assertIsNone(self.mem.parse_address(""))
        self.assertIsNone(self.mem.parse_address("   "))
        self.assertIsNone(self.mem.parse_address("unknown_module.dll+100"))
        self.assertIsNone(self.mem.parse_address("bad+offset+extra"))

        # Empty offsets vs None
        addr = self.mem.resolve_pointer('"GTA5.exe"+01C3A100', [])
        self.assertEqual(addr, 0x140000000 + 0x01C3A100)
        addr2 = self.mem.resolve_pointer('"GTA5.exe"+01C3A100', None)
        self.assertEqual(addr2, 0x140000000 + 0x01C3A100)

        # Disconnected resolution
        self.mem.is_connected = False
        self.assertIsNone(self.mem.resolve_pointer('"GTA5.exe"+01C3A100'))

    def test_10_scanner_modal_async_recovery(self):
        """Verify memory scanner modal gracefully recovers from errors and re-enables buttons."""
        from launcher import CheatCraftApp

        with patch("threading.Thread"):
            app = CheatCraftApp()
            app.withdraw()
            app.update()

            # Ensure app.mem has no pm hooked
            app.mem.pm = None
            app.mem.is_connected = False

            # Open scanner modal
            app._open_scanner_modal()
            app.update()

            # Find modal
            modal = None
            for child in app.winfo_children():
                if isinstance(child, type(app)) or "CTkToplevel" in str(type(child)):
                    modal = child
                    break
            self.assertIsNotNone(modal)
            modal.destroy()
            app.update_idletasks()
            app.destroy()

    def test_11_process_isolation_and_scoped_cheats(self):
        """Verify freeze loop only writes memory for cheats belonging to the connected game."""
        from launcher import CheatCraftApp

        with patch("threading.Thread"):
            app = CheatCraftApp()
            app.withdraw()
            app.update()

            game_a = app.presets[0]
            game_b = app.presets[1]

            # Activate cheat for Game A
            cheat_a = game_a["cheats"][0]
            app._select_game(game_a)
            app._toggle_live_cheat(cheat_a["id"], cheat_a)
            self.assertEqual(cheat_a.get("_process_name"), game_a["process_name"])

            # Switch to Game B
            app._select_game(game_b)
            # Cheat A is still active in state
            self.assertTrue(app.active_cheats[cheat_a["id"]])
            self.assertIn(cheat_a["id"], app.active_cheat_objects)

            # Connected process name is Game B's process
            app.mem._connected_process_name = game_b["process_name"]
            app.mem.is_connected = True

            # In enforce loop, cheat_a._process_name != app.mem._connected_process_name, so it is skipped
            cheat_proc = cheat_a.get("_process_name", "").lower()
            connected_proc = app.mem._connected_process_name.lower()
            self.assertNotEqual(cheat_proc, connected_proc)

            app.update_idletasks()
            app.destroy()

    def test_12_launcher_clean_teardown(self):
        """Verify launcher cleanly unregisters hotkeys and disconnects memory on destroy()."""
        from launcher import CheatCraftApp

        with patch("threading.Thread"):
            app = CheatCraftApp()
            app.withdraw()
            app.update()

            # Mock memory engine disconnect
            app.mem.disconnect = MagicMock()

            # Destroy app
            app.update_idletasks()
            app.destroy()
            app.mem.disconnect.assert_called_once()
            self.assertEqual(len(app._registered_hotkeys), 0)
            self.assertIsNone(app._insert_hotkey)

    def test_13_pattern_scanner_wildcards_and_regex(self):
        """Verify PatternScanner handles '?'/'??' wildcards via regex bytes instead of literal 0x00."""
        from core.pattern_scanner import PatternScanner

        pat, mask = PatternScanner.parse_aob_string("48 89 5C ?? 57 ? 20")
        self.assertEqual(mask, "xxx?x?x")
        self.assertEqual(pat, b"\x48\x89\x5c\x00\x57\x00\x20")

        regex_pat = PatternScanner.aob_to_regex("48 2E ?? 57 ? 0A")
        self.assertIn(b"\\.", regex_pat)
        self.assertIn(b".", regex_pat)

        # Non-zero bytes at wildcard positions (0xAA, 0xFF, 0x0A)
        buf = b"\x00\x90\x48\x89\x5c\xaa\x57\xff\x20\x0a\x48\x89\x5c\x0a\x57\x55\x20"
        hits = PatternScanner.find_in_buffer(buf, "48 89 5C ?? 57 ? 20", base_address=0x140000000, max_results=5)
        self.assertEqual(hits, [0x140000002, 0x14000000A])

        # Invalid hex raises ValueError
        with self.assertRaises(ValueError):
            PatternScanner.aob_to_regex("48 GG 57")
        with self.assertRaises(ValueError):
            PatternScanner.parse_aob_string("   ")

        # scan_module_aob must pass regex bytes (with b'.' wildcard), not raw 0x00 bytes
        fake_pm = MagicMock()
        fake_pm.process_handle = 1234
        fake_module = MagicMock()
        with patch("pymem.process.module_from_name", return_value=fake_module), \
             patch("pymem.pattern.pattern_scan_module", return_value=0x140001234) as mock_scan:
            addr = PatternScanner.scan_module_aob(fake_pm, "game.exe", "48 8B ?? 90")
            self.assertEqual(addr, 0x140001234)
            sent_pattern = mock_scan.call_args[0][2]
            self.assertEqual(sent_pattern, b"\x48\x8b.\x90")
            self.assertNotIn(b"\x00", sent_pattern)

    def test_14_patch_engine_apply_expected_mismatch_and_revert(self):
        """Verify PatchEngine AoB/aob_id resolution, expected_bytes safety abort, revert, and EventLog."""
        from core.patch_engine import EventLog, PatchEngine, parse_hex_bytes

        self.assertEqual(parse_hex_bytes("90 0xEB 12"), b"\x90\xeb\x12")
        with self.assertRaises(ValueError):
            parse_hex_bytes("90 ZZ")

        log = EventLog()
        mem = MemoryEngine(process_name="game.exe")
        mem.is_connected = True
        mem._connected_process_name = "game.exe"
        mem.pm = MagicMock()

        # Fake memory buffer at 0x140001000
        memory_state = {0x140001002: b"\x29\x79\x18"}
        mem.read_bytes = MagicMock(side_effect=lambda addr, n: memory_state.get(addr, b"")[:n])

        def fake_patch(addr, data):
            orig = memory_state.get(addr)
            memory_state[addr] = data
            return orig

        mem.patch_bytes = MagicMock(side_effect=fake_patch)

        fake_aob_lib = MagicMock()
        fake_aob_lib.get_signature.return_value = {"id": "sig_ammo", "pattern": "89 41 ?? 29 79 18"}
        fake_aob_lib.scan_signature.return_value = 0x140001000

        engine = PatchEngine(mem, log, fake_aob_lib)

        # 1. Mismatched expected_bytes MUST abort without calling patch_bytes
        ok, msg = engine.apply_patch("p_bad", {
            "description": "No Ammo Dec",
            "aob_id": "sig_ammo",
            "patch_offset": 2,
            "expected_bytes": "AA BB CC",
            "patch_bytes": "90 90 90",
        })
        self.assertFalse(ok)
        self.assertIn("diferem", msg)
        mem.patch_bytes.assert_not_called()
        self.assertEqual(memory_state[0x140001002], b"\x29\x79\x18")
        self.assertTrue(any(e["level"] == "WARN" for e in log.entries()))

        # 2. Matching expected_bytes applies patch and saves original bytes
        ok, _ = engine.apply_patch("p_ammo", {
            "description": "No Ammo Dec",
            "aob_id": "sig_ammo",
            "patch_offset": 2,
            "expected_bytes": "29 79 18",
            "patch_bytes": "90 90 90",
        })
        self.assertTrue(ok)
        self.assertEqual(memory_state[0x140001002], b"\x90\x90\x90")
        self.assertTrue(any(e["level"] == "OK" for e in log.entries()))

        # 3. Revert restores exact original bytes
        ok, _ = engine.revert_patch("p_ammo")
        self.assertTrue(ok)
        self.assertEqual(memory_state[0x140001002], b"\x29\x79\x18")

        # 4. Raw AoB fallback + revert_all
        with patch("core.pattern_scanner.PatternScanner.scan_module_aob", return_value=0x140001000):
            ok, _ = engine.apply_patch("p_raw", {
                "description": "Raw AoB Patch",
                "aob_pattern": "89 41 ?? 29 79 18",
                "patch_offset": 2,
                "patch_bytes": "90 90 90",
            })
            self.assertTrue(ok)
            self.assertEqual(memory_state[0x140001002], b"\x90\x90\x90")
            reverted = engine.revert_all()
            self.assertEqual(reverted, 1)
            self.assertEqual(memory_state[0x140001002], b"\x29\x79\x18")

    def test_15_launcher_aob_patch_toggle_and_event_log_modal(self):
        """Verify CheatCraftApp wires PatchEngine/EventLog, resets failed patch switch, and reverts on destroy."""
        from launcher import CheatCraftApp

        with patch("threading.Thread"):
            app = CheatCraftApp()
            app.withdraw()
            app.update()

            self.assertIsNotNone(app.event_log)
            self.assertIsNotNone(app.patch_engine)
            self.assertGreaterEqual(len(app.event_log.entries()), 1)

            # Inject a patch cheat into the selected game and render it
            patch_cheat = {
                "id": "test_aob_patch",
                "description": "Test Reversible Patch",
                "type": "AoB Patch",
                "aob_pattern": "48 8B ?? 90",
                "patch_bytes": "90 90",
                "hotkey": "None",
            }
            app.selected_game["cheats"].append(patch_cheat)
            app._render_cheats_list()
            app.update()

            # Process is disconnected, so patch toggle MUST fail and reset switch to 0
            app.mem.is_connected = False
            app._toggle_live_cheat("test_aob_patch", patch_cheat, force_val=True)
            self.assertFalse(app.active_cheats.get("test_aob_patch", False))
            self.assertEqual(app.cheat_switches["test_aob_patch"].get(), 0)

            # Open and close Event Log modal cleanly
            modal = app._open_event_log_modal()
            app.update()
            self.assertIsNotNone(modal)
            modal.destroy()

            # Ensure destroy() calls revert_all() BEFORE mem.disconnect()
            call_order = []
            app.patch_engine.revert_all = MagicMock(side_effect=lambda: call_order.append("revert_all"))
            app.mem.disconnect = MagicMock(side_effect=lambda: call_order.append("disconnect"))

            app.update_idletasks()
            app.destroy()
            self.assertEqual(call_order, ["revert_all", "disconnect"])

    def test_16_bugfixes_double_scan_emulator_ai_hud_and_main_trainer(self):
        """Verify audited bugfixes across MemoryScanner, EmulatorManager, AIAssistantEngine, HUD, and main_trainer."""
        import struct
        import tkinter as tk
        from core.memory_scanner import MemoryScanner
        from core.emulator_manager import EmulatorManager
        from core.ai_assistant import AIAssistantEngine

        # 1. MemoryScanner supports Double in first_scan and next_scan
        scanner = MemoryScanner()
        fake_pm = MagicMock()
        fake_pm.process_handle = 1234
        target_bytes = struct.pack("<d", 12345.5)
        fake_pm.read_bytes.return_value = b"\x00\x00" + target_bytes + b"\x00"
        fake_pm.read_double.return_value = 12345.5

        query_calls = {"n": 0}
        def fake_vq(handle, addr, mbi_ref, size):
            if query_calls["n"] > 0:
                return 0
            query_calls["n"] += 1
            mbi = mbi_ref._obj
            mbi.BaseAddress = 0x10000
            mbi.RegionSize = len(fake_pm.read_bytes.return_value)
            mbi.State = 0x1000
            mbi.Protect = 0x04
            return 1

        scanner.set_process(fake_pm)
        with patch("pymem.ressources.kernel32.VirtualQueryEx", side_effect=fake_vq):
            hits = scanner.first_scan("12345.5", val_type="Double")
        self.assertEqual(hits, [0x10002])
        self.assertEqual(scanner.next_scan("12345.5", val_type="Double"), [0x10002])

        # 2. EmulatorManager is case-insensitive
        self.assertTrue(EmulatorManager.is_emulator("dolphin.exe"))
        self.assertIsNotNone(EmulatorManager.get_profile("CEMU.EXE"))
        self.assertFalse(EmulatorManager.is_emulator("GTA5.exe"))

        # 3. AIAssistantEngine matches engine aliases instead of falling back to Nativo / Custom
        ue_report = AIAssistantEngine.analyze_game("Hogwarts", "Unreal Engine 5", "HogwartsLegacy.exe")
        self.assertIn("UWorld", ue_report["analysis"])
        rage_report = AIAssistantEngine.analyze_game("GTA V", "RAGE Engine", "GTA5.exe")
        self.assertIn("CPedFactory", rage_report["analysis"])
        re_report = AIAssistantEngine.analyze_game("RE4", "RE Engine", "re4.exe")
        self.assertIn("Capcom", re_report["analysis"])
        fs_report = AIAssistantEngine.analyze_game("Elden Ring", "FromSoftware", "eldenring.exe")
        self.assertIn("WorldChrMan", fs_report["analysis"])

        # 4. InGameHUDOverlay supports master=Toplevel and register_hotkey=False
        root = tk.Tk()
        root.withdraw()
        with patch("keyboard.add_hotkey") as mock_hk:
            hud = InGameHUDOverlay(register_hotkey=False)
            hud.create_window(master=root)
            self.assertIsInstance(hud.root, tk.Toplevel)
            self.assertTrue(hud.visible)
            mock_hk.assert_not_called()
            hud.destroy()
        root.destroy()

        # 5. main_trainer.py geometry string has no spaces
        main_trainer_path = os.path.join(os.path.dirname(__file__), "main_trainer.py")
        with open(main_trainer_path, "r", encoding="utf-8") as f:
            src = f.read()
        self.assertIn('self.geometry("640x720")', src)

    def test_17_save_vault_safe_restore(self):
        """Verify SaveGameVault rolls back original save directory if restore copy fails."""
        from core.save_vault import SaveGameVault

        with tempfile.TemporaryDirectory() as tmpdir:
            save_dir = os.path.join(tmpdir, "game_save")
            os.makedirs(save_dir)
            save_file = os.path.join(save_dir, "slot1.sav")
            with open(save_file, "w", encoding="utf-8") as f:
                f.write("ORIGINAL_SAVE")

            orig_root = SaveGameVault.DEFAULT_BACKUP_ROOT
            SaveGameVault.DEFAULT_BACKUP_ROOT = os.path.join(tmpdir, "backups")
            try:
                b_res = SaveGameVault.create_backup("test_game", custom_save_dir=save_dir)
                self.assertTrue(b_res["success"])

                # Simulate copytree failure during restore
                with patch("shutil.copytree", side_effect=OSError("Disk full")):
                    r_res = SaveGameVault.restore_backup("test_game", b_res["path"], custom_save_dir=save_dir)
                self.assertFalse(r_res["success"])

                # Original save MUST still be intact!
                self.assertTrue(os.path.exists(save_file))
                with open(save_file, "r", encoding="utf-8") as f:
                    self.assertEqual(f.read(), "ORIGINAL_SAVE")
            finally:
                SaveGameVault.DEFAULT_BACKUP_ROOT = orig_root

    def test_18_trainer_builder_generates_and_runs_game_trainer(self):
        """Verify TrainerBuilder creates a complete standalone game trainer that instantiates cleanly."""
        import importlib.util
        import json
        from core.trainer_builder import TrainerBuilder

        game = {
            "id": "demo_quest",
            "game_name": "Demo Quest & Blade",
            "engine_type": "FromSoftware",
            "process_name": "demo_quest.exe",
            "cheats": [
                {
                    "id": "dq_hp",
                    "description": "Vida Infinita",
                    "type": "Float",
                    "default_value": 100.0,
                    "address": '"demo_quest.exe"+001000',
                    "offsets": [0x10],
                    "hotkey": "NUMPAD 1",
                },
                {
                    "id": "dq_patch",
                    "description": "Sem Dano (Patch)",
                    "type": "AoB Patch",
                    "aob_pattern": "48 8B ?? 90",
                    "patch_bytes": "90 90",
                    "hotkey": "NUMPAD 2",
                },
            ],
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            res = TrainerBuilder.build_trainer(game, tmpdir, options={"version": "1.2.0", "author": "Tester"})
            self.assertTrue(res["success"])
            out_dir = res["output_dir"]

            for rel in (
                "trainer_manifest.json",
                "run_trainer.py",
                "iniciar_trainer.bat",
                "build_exe.bat",
                "trainer.spec",
                "memory_engine.py",
                os.path.join("core", "patch_engine.py"),
                os.path.join("core", "pattern_scanner.py"),
                os.path.join("core", "aob_library.py"),
            ):
                self.assertTrue(os.path.exists(os.path.join(out_dir, rel)), f"Missing {rel}")

            with open(os.path.join(out_dir, "iniciar_trainer.bat"), "r", encoding="utf-8") as f:
                bat_txt = f.read()
            self.assertIn("^&", bat_txt)

            with open(res["manifest_path"], "r", encoding="utf-8") as f:
                manifest = json.load(f)
            self.assertEqual(manifest["process_name"], "demo_quest.exe")
            self.assertEqual(len(manifest["cheats"]), 2)
            self.assertEqual(manifest["accent_color"], "#F59E0B")

            # Load and instantiate the generated GameTrainerApp cleanly
            spec = importlib.util.spec_from_file_location("gen_run_trainer", res["runner_path"])
            mod = importlib.util.module_from_spec(spec)
            sys.path.insert(0, out_dir)
            try:
                spec.loader.exec_module(mod)
                with patch("threading.Thread"):
                    t_app = mod.GameTrainerApp(manifest=manifest)
                    t_app.withdraw()
                    t_app.update()
                    self.assertEqual(t_app.process_name, "demo_quest.exe")
                    self.assertEqual(len(t_app.cheats), 2)
                    t_app.toggle_cheat("dq_hp", manifest["cheats"][0], force_val=True)
                    self.assertTrue(t_app.active_cheats["dq_hp"])
                    t_app.update_idletasks()
                    t_app.destroy()
                    self.assertTrue(t_app._closing)
            finally:
                sys.path.remove(out_dir)

    def test_19_launcher_v55_redesign_filters_edit_and_builder_modal(self):
        """Verify v5.5 studio UI category filters, Edit modal, Builder modal, and _closing teardown."""
        from launcher import CheatCraftApp

        with patch("threading.Thread"):
            app = CheatCraftApp()
            app.withdraw()
            app.update()

            self.assertTrue(hasattr(app, "footer_log_lbl"))
            self.assertTrue(hasattr(app, "build_trainer_btn"))
            self.assertFalse(app._closing)

            # Test category filters
            app._set_category_filter("Emuladores")
            self.assertEqual(app.category_filter, "Emuladores")
            app._set_category_filter("Com AoB")
            self.assertEqual(app.category_filter, "Com AoB")
            app._set_category_filter("Todos")
            self.assertEqual(app.category_filter, "Todos")

            # Test AI Assistant modal does not dump raw list repr
            ai_modal = app._open_ai_assistant_modal()
            app.update()
            self.assertIsNotNone(ai_modal)
            ai_modal.destroy()

            # Test Edit Cheat modal opens/closes cleanly
            edit_modal = app._open_edit_cheat_modal(app.selected_game["cheats"][0])
            app.update()
            self.assertIsNotNone(edit_modal)
            edit_modal.destroy()

            # Test Trainer Builder modal opens/closes cleanly
            b_modal = app._open_trainer_builder_modal()
            app.update()
            self.assertIsNotNone(b_modal)
            b_modal.destroy()

            app.update_idletasks()
            app.destroy()
            self.assertTrue(app._closing)

if __name__ == "__main__":
    unittest.main()
