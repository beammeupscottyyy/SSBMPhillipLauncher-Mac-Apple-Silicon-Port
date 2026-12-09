"""macOS implementations of the launcher's OS-specific actions (see
osplatform.py for the list). Everything here fails quietly: a missing
permission or program must never stop the bot."""
import subprocess

# Only Dolphins libmelee started have this temporary profile in their command line.
_BOT_DOLPHIN = r'Slippi[ _]Dolphin.*libmelee_'
_ANY_DOLPHIN = r'Slippi[ _]Dolphin\.app/Contents/MacOS'


def _run(cmd, timeout=20):
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None


def close_leftover_dolphins():
    """Closes bot Dolphins left running (crash, killed launcher), never the player's own."""
    _run(['pkill', '-9', '-f', _BOT_DOLPHIN])


def close_slippi_dolphins():
    """Closes every Slippi Dolphin (the player said yes)."""
    _run(['pkill', '-9', '-f', _ANY_DOLPHIN])


def kill_tree(pid: int):
    """Kills a process and its children."""
    try:
        import psutil
        proc = psutil.Process(pid)
        for child in proc.children(recursive=True):
            try:
                child.kill()
            except psutil.Error:
                pass
        proc.kill()
    except Exception:
        pass


def unthrottle(pid: int, throttling: bool = True, priority: bool = True) -> bool:
    """Keeps macOS from slowing a background Dolphin (App Nap, background QoS):
    takes it out of the background priority class and holds an idle-sleep
    assertion while it runs."""
    r = _run(['taskpolicy', '-B', '-p', str(pid)]) if priority else None
    try:
        if not throttling:
            return bool(r and r.returncode == 0)
        subprocess.Popen(['caffeinate', '-i', '-w', str(pid)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
    return bool(r and r.returncode == 0)


def _set_visible(pid: int, visible: bool):
    # Needs Automation permission for System Events (macOS asks once); ignored if refused.
    script = ('tell application "System Events" to set visible of '
              f'(first process whose unix id is {int(pid)}) to {"true" if visible else "false"}')
    _run(['osascript', '-e', script], timeout=10)


def minimize_windows(pid: int):
    """Hides the process's windows."""
    _set_visible(pid, False)


def restore_window(pid: int):
    """Shows the process's windows and brings them to the front."""
    _set_visible(pid, True)
    _run(['osascript', '-e', 'tell application "System Events" to set frontmost of '
          f'(first process whose unix id is {int(pid)}) to true'], timeout=10)


def hide_console(process):
    """(Windows only: no console window for the bot.)"""


def init_app():
    """(Windows only: taskbar icon and installer mutex.)"""
