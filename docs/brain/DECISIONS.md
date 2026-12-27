# Architectural Decisions

## ADR-001: Universal External Single-Player Engine (AoB Regex + Reversible Patches + EventLog)
- **Context:** Static PE inspection of mature external trainers confirmed they stay resilient across game patches by separating a generic user-mode engine from declarative game definitions, using wildcard AoB scanning, reversible byte patches, and diagnostic event logging.
- **Decision:**
  - **Reuse `AOBLibrary` (`core/aob_library.py`)** as the single source of truth for named signatures and ASLR-aware offset caching; fix wildcard scanning in `core/pattern_scanner.py` instead of duplicating it.
  - **Wildcard AoB regex conversion:** Convert `?`/`??` tokens to `b"."` and escape literal bytes with `re.escape` so `pymem.pattern.pattern_scan_module` and `VirtualQueryEx` buffer scans match real wildcards instead of `0x00`.
  - **Reversible `PatchEngine` (`core/patch_engine.py`):** Support one-shot `AoB Patch` / `Byte Patch` cheats with optional `expected_bytes` verification before writing, store `original_bytes`, restore on disable and during `CheatCraftApp.destroy()`, and temporarily adjust page protection via `VirtualProtectEx`.
  - **Structured `EventLog`:** Keep a thread-safe in-memory ring buffer accessible via UI modal (refresh/clear/export `.log`) to diagnose attach events, AoB hits/misses, and patch safety aborts.
- **Scope Boundary:** Strictly offline single-player games using user-mode Win32 APIs. No anti-cheat bypasses, DRM circumvention, kernel drivers, or stealth injection.

## ADR-002: Standalone Per-Game Trainer Generator (`TrainerBuilder`)
- **Context:** Users want to build dedicated, game-specific trainers (matching the UX of single-game native trainers) rather than opening the full studio every time.
- **Decision:** Generate self-contained folders under `exports/trainers/<slug>_trainer/` (gitignored) containing `trainer_manifest.json`, game-filtered `aob_signatures`, a portable copy of the runtime (`memory_engine.py`, `core/*`, `assets/cheatcraft.ico`), `run_trainer.py`, escaped `.bat` launcher, and ready-to-compile PyInstaller `trainer.spec` + `build_exe.bat`.
- **Consequence:** Generated trainers run independently anywhere, use the game's suggested engine accent color, share the same `PatchEngine` + `EventLog` safety guarantees, and never duplicate studio UI bloat.
