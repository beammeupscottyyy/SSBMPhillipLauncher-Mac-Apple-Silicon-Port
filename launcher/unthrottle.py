"""Keeps Windows from slowing down a background process.

Windows 11 power-throttles processes whose windows are covered or minimized
("EcoQoS"): a covered Dolphin drops to about 47 fps. The bot's Dolphin plays
in the background while you play on the Wii, so this turns throttling off for
it (and the Wii, which waits for the bot's inputs, never feels it).
"""
import ctypes
import ctypes.wintypes as wt

PROCESS_SET_INFORMATION = 0x0200
PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1
PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION = 0x4
ProcessPowerThrottling = 4
ABOVE_NORMAL_PRIORITY_CLASS = 0x8000


class PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
    _fields_ = [('Version', wt.ULONG), ('ControlMask', wt.ULONG), ('StateMask', wt.ULONG)]


def unthrottle(pid: int, throttling: bool = True, priority: bool = True) -> bool:
    """throttling: turn off power throttling; priority: Above Normal priority.
    Both are options in the fork, to test whether they change how the bot plays."""
    if not (throttling or priority):
        return False
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    handle = k32.OpenProcess(PROCESS_SET_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        ok = True
        if throttling:
            state = PROCESS_POWER_THROTTLING_STATE(
                1, PROCESS_POWER_THROTTLING_EXECUTION_SPEED | PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION, 0)
            ok = bool(k32.SetProcessInformation(handle, ProcessPowerThrottling, ctypes.byref(state),
                                                ctypes.sizeof(state)))
        if priority:
            k32.SetPriorityClass(handle, ABOVE_NORMAL_PRIORITY_CLASS)
        return ok
    finally:
        k32.CloseHandle(handle)


def minimize_windows(pid: int):
    """Minimizes the process's visible top-level windows."""
    user32 = ctypes.WinDLL('user32')

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
        return True

    user32.EnumWindows(cb, 0)
