# CheatCraft Studio v5.0 — Project Brain Index

> Universal single-player offline game trainer, AoB signature hub, Cheat Engine (`.CT`) studio, and optional DX11 overlay.

## Stack
- **UI & Runtime:** Python 3.10+, `customtkinter>=5.2.0`, `darkdetect>=0.8.0`
- **Memory & Hotkeys:** `pymem>=1.14.0`, `keyboard>=0.13.5`, Win32 `ctypes` (`VirtualQueryEx`, `VirtualProtectEx`, `ReadProcessMemory`, `WriteProcessMemory`)
- **Packaging:** PyInstaller (`CheatCraft.spec`, `build_exe.bat`) with custom icon (`assets/cheatcraft.ico`, `assets/cheatcraft.png`)
- **Optional Native Overlay:** C++ DX11 Present-hook (`native_overlay/`)

## File Map
- `launcher.py` — Main desktop GUI (`CheatCraftApp` v5.0), catalog, hotkeys, process monitor, auto-detect, modals
- `memory_engine.py` — Process attach/cache, dual x86/x64 pointer resolution, byte read/write/patch, AoB wrapper
- `cheat_manager.py` — Standalone background freeze/set cheat loop
- `core/pattern_scanner.py` — Wildcard AoB parsing, regex conversion (`aob_to_regex`), module & `VirtualQueryEx` process scanning
- `core/aob_library.py` — Structured AoB signature catalog (`templates/aob_signatures.json`), offset cache, Auto-Assembler script generator
- `core/patch_engine.py` — `EventLog` ring buffer + `PatchEngine` (reversible byte patches with `expected_bytes` safety checks)
- `core/trainer_builder.py` — Standalone per-game trainer generator (manifest, embedded AoBs, portable runtime, `run_trainer.py`, `.bat`, `.spec`)
- `core/pointer_scanner.py` — Pointer chain scanner helper
- `core/memory_scanner.py` — Live First Scan / Next Scan memory value scanner
- `core/ct_importer.py` / `core/ct_generator.py` — Cheat Engine `.CT` XML importer/exporter
- `core/hud_overlay.py` / `native_overlay/` — Transparent Tkinter HUD overlay & native DX11 overlay
- `templates/presets.json` — Built-in single-player AAA/indie game manifests
- `templates/aob_signatures.json` — Reusable AoB signatures by engine and game
- `test_suite.py` & `tests/` — Unit tests (`test_aob_library.py`, `test_pointer_scanner.py`, `test_suite.py`)

## Commands
- Run launcher: `.venv\Scripts\python.exe launcher.py`
- Run tests: `.venv\Scripts\python.exe -m unittest test_suite.py -v` and `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- Build EXE: `build_exe.bat`

## Links
- [[DECISIONS]]
- [[GOTCHAS]]
