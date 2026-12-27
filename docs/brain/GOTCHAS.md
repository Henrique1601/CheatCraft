# Known Gotchas & Pitfalls

1. **`pymem.pattern.pattern_scan_module` expects regex bytes, not raw masked bytes.**
   - Passing `0x00` placeholders for `??` wildcards causes literal `0x00` matching and breaks every wildcard signature.
   - Fix: Always convert via `PatternScanner.aob_to_regex()` (`b"."` for wildcards, `re.escape(bytes([b]))` for literals). Fixing `PatternScanner.scan_module_aob` fixes both `PatternScanner` and `AOBLibrary.scan_aob`.
2. **Cheat Engine `.CT` XML pointer `<Offsets>` order is bottom-up.**
   - `ct_importer.py` reverses offsets to top-down on import; `ct_generator.py` reverses back to bottom-up on export.
3. **WindowsApps `python.exe` alias restrictions.**
   - The `WindowsApps` Python alias can fail with permission denied in sandboxed shells. Prefer `.venv\Scripts\python.exe` or `C:\Python314\python.exe`.
4. **Git `dubious ownership` across Windows user SIDs.**
   - Resolved once per machine with `git config --global --add safe.directory C:/Users/henri/Programacao/Projetos/CheatCraft`.
5. **Do not freeze `AoB Patch` / `Byte Patch` cheats at 20 Hz.**
   - Patch cheats are applied once when toggled on and reverted cleanly when toggled off (or on app teardown).
6. **`VirtualProtectEx` in mocked unit tests.**
   - Guard `VirtualProtectEx` calls cleanly when `pm.process_handle` is a mock or fake handle so unit tests never crash on Win32 ctypes calls.
7. **Batch launchers (`.bat`) `&` escaping & working directory.**
   - Always escape `&` as `^&` in `title`/`echo` lines (otherwise `cmd.exe` executes the right-hand text as a command), start with `setlocal` + `cd /d "%~dp0"`, and prefer `.venv\Scripts\python.exe` over bare `python`.
