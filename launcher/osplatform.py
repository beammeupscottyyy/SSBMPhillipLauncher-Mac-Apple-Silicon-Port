"""The launcher's OS-specific actions, one interface for app.py and
bot_runner.py. Implemented by platform_win.py and platform_mac.py:

  close_leftover_dolphins()  close bot Dolphins a crash left running
  close_slippi_dolphins()    close every Slippi Dolphin
  kill_tree(pid)             kill a process and its children
  unthrottle(pid, throttling=True, priority=True)
                             keep the OS from slowing a background Dolphin
  minimize_windows(pid)      minimize / hide a process's windows
  restore_window(pid)        show a process's windows, in front
  hide_console(qprocess)     no console window for the bot
  init_app()                 per-app start-up (taskbar id, mutex)

(Not called platform.py: that would shadow the standard library's.)
"""
import sys

if sys.platform == 'win32':
    from platform_win import *  # noqa: F401,F403
elif sys.platform == 'darwin':
    from platform_mac import *  # noqa: F401,F403
else:
    from platform_mac import *  # noqa: F401,F403  (best effort elsewhere: POSIX tools)
