"""Windows implementations of the launcher's OS-specific actions (see
osplatform.py for the list). The code that was in app.py, moved unchanged;
the EcoQoS and window helpers are in unthrottle.py."""
import subprocess

import unthrottle as _unthrottle

CREATE_NO_WINDOW = 0x08000000


def close_leftover_dolphins():
    """Closes bot Dolphins left running (by a crash or a killed launcher):
    the bot's controller pipe names are shared, so a leftover one would take
    the new bot's inputs. Only Dolphins libmelee started (with a temporary
    libmelee_ profile) are touched, never the player's own."""
    ps = ("Get-CimInstance Win32_Process -Filter \"name='Slippi Dolphin.exe' or name='Slippi_Dolphin.exe'\" | "
          "Where-Object { $_.CommandLine -match 'libmelee_' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    try:
        subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, timeout=20,
                       creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        pass


def close_slippi_dolphins():
    """Closes every Slippi Dolphin (the player said yes)."""
    try:
        subprocess.run(['taskkill', '/F', '/IM', 'Slippi Dolphin.exe', '/IM', 'Slippi_Dolphin.exe'],
                       capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        pass


def kill_tree(pid: int):
    subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], capture_output=True,
                   creationflags=CREATE_NO_WINDOW)


def unthrottle(pid: int, throttling: bool = True, priority: bool = True) -> bool:
    return _unthrottle.unthrottle(pid, throttling=throttling, priority=priority)


def minimize_windows(pid: int):
    _unthrottle.minimize_windows(pid)


def restore_window(pid: int):
    """Restores and focuses the process's visible top-level windows."""
    import ctypes
    import ctypes.wintypes as wt
    user32 = ctypes.WinDLL('user32')

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
        return True

    user32.EnumWindows(cb, 0)


def hide_console(process):
    """No console window for the bot (a QProcess)."""
    if hasattr(process, 'setCreateProcessArgumentsModifier'):
        def no_window(a):
            a.flags |= CREATE_NO_WINDOW
        process.setCreateProcessArgumentsModifier(no_window)


def init_app():
    """Its own taskbar icon; the mutex tells the installer the app is open."""
    import ctypes
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('SSBMPhillipLauncher')
        init_app.mutex = ctypes.windll.kernel32.CreateMutexW(None, False, 'SSBMPhillipLauncher')
    except Exception:
        pass
