"""
Python ctypes + mmap bridge for the CheatCraft native DirectX 11 overlay DLL.

Provides ``NativeOverlayBridge`` to inject ``dx_overlay.dll`` into a target
DirectX 11 process and stream HUD state (active cheats, FPS, crosshair toggle
and color, visibility) over shared memory with graceful fallback when the DLL
is not compiled, the platform is not Windows, or injection is blocked.
"""

from __future__ import annotations

import ctypes
import mmap
import os
import sys
from pathlib import Path
from typing import Dict, Optional

IPC_MAGIC = 0x43434855  # "CCHU"
IPC_VERSION = 1
MAX_CHEATS = 32
MAX_NAME_LEN = 64
SHM_NAME_LOCAL = "Local\\CheatCraftOverlayState"
SHM_NAME_GLOBAL = "CheatCraftOverlayState"

# Win32 process/memory constants
PROCESS_CREATE_THREAD = 0x0002
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_WRITE = 0x0020
PROCESS_VM_READ = 0x0010
PROCESS_INJECT_ACCESS = (
    PROCESS_CREATE_THREAD
    | PROCESS_QUERY_INFORMATION
    | PROCESS_VM_OPERATION
    | PROCESS_VM_WRITE
    | PROCESS_VM_READ
)
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04
INFINITE = 0xFFFFFFFF
WAIT_OBJECT_0 = 0x00000000


class CheatEntryIPC(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("name", ctypes.c_char * MAX_NAME_LEN),
        ("active", ctypes.c_uint8),
        ("pad", ctypes.c_uint8 * 3),
    ]


class OverlayStateIPC(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("magic", ctypes.c_uint32),
        ("version", ctypes.c_uint32),
        ("sequence", ctypes.c_uint32),
        ("hud_visible", ctypes.c_uint8),
        ("crosshair_enabled", ctypes.c_uint8),
        ("connected", ctypes.c_uint8),
        ("reserved", ctypes.c_uint8),
        ("crosshair_color", ctypes.c_uint32),
        ("external_fps", ctypes.c_uint32),
        ("cheat_count", ctypes.c_uint32),
        ("cheats", CheatEntryIPC * MAX_CHEATS),
    ]


def parse_hex_color(color: str, default: int = 0x00FFCC) -> int:
    """Parse a '#RRGGBB' or 'RRGGBB' hex color string into a 24-bit int."""
    if not isinstance(color, str):
        return default
    cleaned = color.strip().lstrip("#")
    if len(cleaned) != 6:
        return default
    try:
        return int(cleaned, 16) & 0x00FFFFFF
    except ValueError:
        return default


class NativeOverlayBridge:
    """
    Manages shared-memory IPC and optional DLL injection for the DX11 overlay.

    If ``dx_overlay.dll`` is missing or injection fails (e.g. non-Windows host,
    insufficient privileges, or architecture mismatch), the bridge degrades
    gracefully: ``injected`` remains ``False``, ``fallback_active`` is ``True``,
    and state updates continue safely without raising exceptions.
    """

    def __init__(self, dll_path: Optional[str] = None) -> None:
        default_dll = Path(__file__).resolve().parent / "dx_overlay.dll"
        self.dll_path = Path(dll_path) if dll_path else default_dll

        self.injected: bool = False
        self.fallback_active: bool = False
        self.target_pid: Optional[int] = None
        self.last_error: Optional[str] = None

        # Mirror of core.hud_overlay.InGameHUDOverlay state
        self.visible: bool = False
        self.crosshair_enabled: bool = False
        self.crosshair_color: str = "#00ffcc"
        self.current_fps: int = 60
        self.connected: bool = False
        self._cheats: Dict[str, bool] = {}

        self._sequence: int = 0
        self._shm: Optional[mmap.mmap] = None
        self._init_shared_memory()

    def _init_shared_memory(self) -> None:
        """Create or open the shared-memory region for IPC."""
        size = ctypes.sizeof(OverlayStateIPC)
        if sys.platform != "win32":
            self.fallback_active = True
            self.last_error = "Shared-memory DX11 overlay is only supported on Windows."
            return

        for tag in (SHM_NAME_LOCAL, SHM_NAME_GLOBAL):
            try:
                self._shm = mmap.mmap(-1, size, tagname=tag, access=mmap.ACCESS_WRITE)
                self._flush_state()
                return
            except OSError as exc:
                self.last_error = str(exc)

        self.fallback_active = True

    def is_available(self) -> bool:
        """Return True if running on Windows and the compiled DLL exists."""
        return sys.platform == "win32" and self.dll_path.is_file()

    def inject(self, pid: int) -> bool:
        """
        Inject ``dx_overlay.dll`` into ``pid`` via LoadLibraryW + CreateRemoteThread.

        Returns True on success, False on graceful fallback (details in ``last_error``).
        """
        if sys.platform != "win32":
            self.fallback_active = True
            self.last_error = "DLL injection is only supported on Windows."
            return False

        if not isinstance(pid, int) or pid <= 0:
            self.fallback_active = True
            self.last_error = f"Invalid target PID: {pid}"
            return False

        if not self.dll_path.is_file():
            self.fallback_active = True
            self.last_error = f"Overlay DLL not found at {self.dll_path}. Run build_overlay.bat first."
            return False

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.VirtualAllocEx.restype = ctypes.c_void_p
        kernel32.VirtualAllocEx.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32
        ]
        kernel32.VirtualFreeEx.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32
        ]
        kernel32.WriteProcessMemory.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
        ]
        kernel32.GetModuleHandleW.restype = ctypes.c_void_p
        kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
        kernel32.GetProcAddress.restype = ctypes.c_void_p
        kernel32.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        kernel32.CreateRemoteThread.restype = ctypes.c_void_p
        kernel32.CreateRemoteThread.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)
        ]
        kernel32.WaitForSingleObject.restype = ctypes.c_uint32
        kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.GetExitCodeThread.restype = ctypes.c_bool
        kernel32.GetExitCodeThread.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

        dll_str = str(self.dll_path.resolve())
        dll_bytes = (dll_str + "\x00").encode("utf-16-le")

        h_process = None
        remote_mem = None
        h_thread = None

        try:
            h_process = kernel32.OpenProcess(PROCESS_INJECT_ACCESS, False, pid)
            if not h_process:
                err = ctypes.get_last_error()
                self.fallback_active = True
                self.last_error = f"OpenProcess failed for PID {pid} (WinError {err})."
                return False

            remote_mem = kernel32.VirtualAllocEx(
                h_process, None, len(dll_bytes), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE
            )
            if not remote_mem:
                err = ctypes.get_last_error()
                self.fallback_active = True
                self.last_error = f"VirtualAllocEx failed (WinError {err})."
                return False

            written = ctypes.c_size_t(0)
            if not kernel32.WriteProcessMemory(
                h_process, remote_mem, dll_bytes, len(dll_bytes), ctypes.byref(written)
            ):
                err = ctypes.get_last_error()
                self.fallback_active = True
                self.last_error = f"WriteProcessMemory failed (WinError {err})."
                return False

            h_kernel32 = kernel32.GetModuleHandleW("kernel32.dll")
            load_lib = kernel32.GetProcAddress(h_kernel32, b"LoadLibraryW")
            if not load_lib:
                self.fallback_active = True
                self.last_error = "Failed to resolve LoadLibraryW."
                return False

            h_thread = kernel32.CreateRemoteThread(
                h_process, None, 0, load_lib, remote_mem, 0, None
            )
            if not h_thread:
                err = ctypes.get_last_error()
                self.fallback_active = True
                self.last_error = f"CreateRemoteThread failed (WinError {err})."
                return False

            wait_res = kernel32.WaitForSingleObject(h_thread, 5000)
            if wait_res != WAIT_OBJECT_0:
                err = ctypes.get_last_error()
                self.fallback_active = True
                self.last_error = f"WaitForSingleObject failed/timed out (status={wait_res}, WinError {err})."
                return False

            exit_code = ctypes.c_uint32(0)
            if not kernel32.GetExitCodeThread(h_thread, ctypes.byref(exit_code)) or exit_code.value == 0:
                self.fallback_active = True
                self.last_error = "Remote LoadLibraryW returned NULL (DLL load failed or architecture mismatch)."
                return False

            self.injected = True
            self.fallback_active = False
            self.target_pid = pid
            self.connected = True
            self.last_error = None
            self._flush_state()
            return True
        except Exception as exc:
            self.fallback_active = True
            self.last_error = f"Unexpected injection error: {exc}"
            return False
        finally:
            if h_thread:
                kernel32.CloseHandle(h_thread)
            if remote_mem and h_process:
                kernel32.VirtualFreeEx(h_process, remote_mem, 0, MEM_RELEASE)
            if h_process:
                kernel32.CloseHandle(h_process)

    def _flush_state(self) -> None:
        """Serialize current HUD state into the shared-memory buffer."""
        if not self._shm:
            return

        self._sequence = (self._sequence + 1) & 0xFFFFFFFF
        state = OverlayStateIPC()
        state.magic = IPC_MAGIC
        state.version = IPC_VERSION
        state.sequence = self._sequence
        state.hud_visible = 1 if self.visible else 0
        state.crosshair_enabled = 1 if self.crosshair_enabled else 0
        state.connected = 1 if self.connected else 0
        state.reserved = 0
        state.crosshair_color = parse_hex_color(self.crosshair_color)
        state.external_fps = max(0, int(self.current_fps))

        items = list(self._cheats.items())[:MAX_CHEATS]
        state.cheat_count = len(items)
        for idx, (name, active) in enumerate(items):
            encoded = str(name).encode("utf-8", errors="replace")[: MAX_NAME_LEN - 1]
            state.cheats[idx].name = encoded
            state.cheats[idx].active = 1 if active else 0

        raw = ctypes.string_at(ctypes.byref(state), ctypes.sizeof(state))
        self._shm.seek(0)
        self._shm.write(raw)

    def update_cheats(self, cheats: Dict[str, bool]) -> None:
        """Update the active cheats dictionary displayed by the native HUD."""
        self._cheats = dict(cheats)
        self._flush_state()

    def update_fps(self, fps: int) -> None:
        """Update fallback external FPS value."""
        self.current_fps = max(0, int(fps))
        self._flush_state()

    def set_crosshair(self, enabled: bool, color: Optional[str] = None) -> None:
        """Set virtual crosshair visibility and optional '#RRGGBB' color."""
        self.crosshair_enabled = bool(enabled)
        if color is not None:
            self.crosshair_color = color
        self._flush_state()

    def toggle_crosshair(self) -> bool:
        """Toggle virtual crosshair state and return the new state."""
        self.crosshair_enabled = not self.crosshair_enabled
        self._flush_state()
        return self.crosshair_enabled

    def set_visible(self, visible: bool) -> None:
        """Show or hide the native HUD panel (crosshair remains independent)."""
        self.visible = bool(visible)
        self._flush_state()

    def toggle_visibility(self) -> bool:
        """Toggle native HUD panel visibility and return the new state."""
        self.visible = not self.visible
        self._flush_state()
        return self.visible

    def set_connected(self, connected: bool) -> None:
        """Update the connection status indicator."""
        self.connected = bool(connected)
        self._flush_state()

    def detach(self) -> None:
        """Mark disconnected and release the shared-memory handle."""
        self.connected = False
        self.injected = False
        self._flush_state()
        if self._shm is not None:
            try:
                self._shm.close()
            except Exception:
                pass
            self._shm = None

    def close(self) -> None:
        """Alias for ``detach()``."""
        self.detach()

    def __enter__(self) -> "NativeOverlayBridge":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.detach()
