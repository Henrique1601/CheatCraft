# CheatCraft Native DirectX 11 Overlay

Native C++ DirectX 11 `IDXGISwapChain::Present` hook and Python shared-memory bridge for rendering the CheatCraft HUD (active cheats, real-time FPS, and customizable virtual crosshair) inside **Exclusive Fullscreen** DirectX 11 games where standard `WS_EX_TOPMOST` Tkinter windows cannot appear.

## Architecture

```
+-------------------------------+        Shared Memory (mmap)        +-----------------------------------+
| Python Trainer / Bridge       |  Local\CheatCraftOverlayState      | dx_overlay.dll (in-process)       |
|                               | ---------------------------------> |                                   |
| NativeOverlayBridge           |   OverlayStateIPC (2204 bytes)     | - IDXGISwapChain::Present hook    |
| - update_cheats(dict)         |   - magic/version/sequence         | - IDXGISwapChain::ResizeBuffers   |
| - set_crosshair(on, #hex)     |   - hud_visible, connected         | - GDI DIBSection -> D3D11 texture |
| - set_visible(bool)           |   - crosshair_enabled & color      | - Alpha-blended D3D11 quad        |
| - inject(pid) via LoadLibrary |   - up to 32 cheat entries         | - [INSERT] in-game toggle         |
+-------------------------------+                                    +-----------------------------------+
```

### Components
1. **`dx_overlay.cpp`**:
   - Creates a temporary dummy swapchain to locate the `IDXGISwapChain` vtable and patches slot `8` (`Present`) and slot `13` (`ResizeBuffers`) cleanly without external hooking dependencies.
   - Renders the HUD panel into a 32-bit GDI `DIBSection` only when IPC state or measured FPS changes, converts GDI's zero-alpha pixels into a translucent panel (`0xDC`) with opaque text (`0xFF`), and uploads it to a dynamic `ID3D11Texture2D`.
   - Draws the HUD quad and optional centered crosshair quad in `Present()` using compiled HLSL shaders (`vs_4_0` / `ps_4_0`) and alpha blending, then restores the game's render target views.
   - Releases and recreates the backbuffer `ID3D11RenderTargetView` across `ResizeBuffers()` calls to handle Alt+Tab and resolution changes safely.
2. **`overlay_bridge.py`**:
   - Exposes `NativeOverlayBridge` using `ctypes` and `mmap` with a `#pragma pack(1)`-matched `OverlayStateIPC` structure.
   - Supports `inject(pid)` via `OpenProcess`, `VirtualAllocEx`, `WriteProcessMemory`, and `CreateRemoteThread(LoadLibraryW)` with deterministic handle cleanup.
   - Degrades gracefully (`fallback_active = True`, `last_error` populated, no exceptions raised) when `dx_overlay.dll` is not yet built, the host is non-Windows, or injection is blocked.
3. **`build_overlay.bat`**:
   - Automatically detects MSVC `cl.exe` (including via `vswhere.exe` + `vcvars64.bat`) or MinGW-w64 `g++.exe` and builds `native_overlay/dx_overlay.dll`.

## Build Steps

### Option A: Automated Script (Recommended)
Run from the repository root or `native_overlay\`:
```bat
native_overlay\build_overlay.bat
```

### Option B: Manual MSVC (x64 Native Tools Command Prompt)
```bat
cl.exe /nologo /std:c++17 /O2 /EHsc /LD /DUNICODE /D_UNICODE ^
    native_overlay\dx_overlay.cpp /Fe:native_overlay\dx_overlay.dll ^
    /link d3d11.lib dxgi.lib d3dcompiler.lib gdi32.lib user32.lib
```

### Option C: Manual MinGW-w64
```bat
g++ -shared -O2 -std=c++17 -DUNICODE -D_UNICODE ^
    native_overlay\dx_overlay.cpp -o native_overlay\dx_overlay.dll ^
    -ld3d11 -ldxgi -ld3dcompiler -lgdi32 -luser32 -static-libgcc -static-libstdc++
```

## Python Usage

```python
from native_overlay.overlay_bridge import NativeOverlayBridge

with NativeOverlayBridge() as bridge:
    bridge.set_visible(True)
    bridge.set_crosshair(True, color="#00ffcc")
    bridge.update_cheats({
        "God Mode": True,
        "Infinite Stamina": False,
    })

    if bridge.is_available():
        if not bridge.inject(target_pid):
            print("Fallback active:", bridge.last_error)
```

## Notes & Troubleshooting
- **Architecture match**: Build `dx_overlay.dll` as 64-bit (`x64`) for 64-bit games or 32-bit (`x86`) for 32-bit games.
- **Privileges**: Injecting into elevated game processes requires running Python with matching administrator privileges.
- **In-game toggle**: Press `INSERT` while the game is focused to toggle the HUD panel visibility independently of the crosshair.
