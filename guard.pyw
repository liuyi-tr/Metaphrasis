"""Watchdog: starts fanyi.py and, if it exits other than via the tray's Quit (e.g. killed by Task Manager or a cleaner), restarts it after 3 s.

start.bat, the startup entry and the desktop shortcut point here. No admin rights, no scheduled task.

When the program cannot start at all, the watchdog says so in a window and stops: there is no console, and a double
click that did nothing left the user with nothing to go by. Its messages are in Chinese and in English, both at
once: it runs before the program does, and knows nothing of the language the program is set to.
"""
import ctypes
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _pythonw():
    """Interpreter for the app: the local .venv, else the bundled python, else whatever runs this watchdog."""
    for cand in (HERE / ".venv" / "Scripts" / "pythonw.exe", HERE / "python" / "pythonw.exe"):
        if cand.exists():
            return cand
    return Path(sys.executable).with_name("pythonw.exe")


PY = _pythonw()
NO_WINDOW = 0x08000000
AT_ONCE = 10  # seconds: a program that ends in an error sooner than this after it was started did not start at all

CANNOT_START = (
    "Metaphrasis 启动不了：程序一启动就出错退出了。\n\n"
    "常见的原因和办法：\n"
    "1. 这个文件夹不让程序写文件（比如放在 C:\\Program Files 里）。把解压出来的整个文件夹移到桌面或“文档”，再双击 start.bat。\n"
    "2. 程序的文件不全（可能被安全软件删掉了）。重新下载、重新解压，并在安全软件里信任这个文件夹。\n\n"
    "Metaphrasis could not start: it ended in an error as soon as it was started.\n\n"
    "The usual reasons, and what to do:\n"
    "1. The program may not write files in this folder (in C:\\Program Files, for one). Move the whole unzipped folder "
    "to the desktop or to Documents, then double-click start.bat.\n"
    "2. Files of the program are missing (a security program may have removed them). Download and unzip it again, and "
    "have the security program trust this folder."
)
GAVE_UP = (
    "Metaphrasis 在一小时里意外退出了 20 多次，不再自动重新启动。\n"
    "原因记在程序文件夹里的 运行日志.txt。想再用，请双击 start.bat。\n\n"
    "Metaphrasis ended unexpectedly more than 20 times within an hour and is no longer started again.\n"
    "The reasons are in 运行日志.txt in the program's folder. To use it again, double-click start.bat."
)


def tell(text):
    """A window with a message, above the other windows."""
    try:
        ctypes.windll.user32.MessageBoxW(None, text, "Metaphrasis", 0x30 | 0x40000)  # MB_ICONWARNING | MB_TOPMOST
    except Exception:
        pass


def _why():
    """The last line of what the program says when it cannot start, for whoever helps the user; "" when there is
    none to be had. The program's files are loaded once more and its log file opened, with what is said caught: the
    two steps that end in an error before the program can show a window of its own. The program is not started."""
    try:
        done = subprocess.run([str(PY), "-c", "import fanyi; fanyi.setup_logging()"], cwd=str(HERE), capture_output=True,
                              timeout=60, creationflags=NO_WINDOW)
        lines = [line.strip() for line in done.stderr.decode("utf-8", "replace").splitlines() if line.strip()]
        return lines[-1][:300] if done.returncode and lines else ""
    except Exception:
        return ""


def main():
    first = True
    at_once = 0    # starts in a row that ended in an error at once
    restarts = []  # restart timestamps within the last hour, to avoid endless restart loops
    while True:
        args = [str(PY), str(HERE / "fanyi.py")] + ([] if first else ["--if-not-running"])
        began = time.time()
        try:
            p = subprocess.Popen(args, cwd=str(HERE), creationflags=NO_WINDOW)
            rc = p.wait()
        except OSError as e:  # the interpreter itself is gone, or may not be run
            tell(CANNOT_START + "\n\n(%s)" % e)
            return
        if rc == 0:  # normal exit: tray Quit, already running, or a config error at startup (shown in a dialog)
            return
        now = time.time()
        at_once = at_once + 1 if now - began < AT_ONCE else 0
        if at_once >= 2:  # twice in a row (once may be a file a scanner was still holding): it cannot start. Say so, and stop
            why = _why()
            tell(CANNOT_START + ("\n\n(%s)" % why if why else ""))
            return
        restarts = [t for t in restarts if now - t < 3600] + [now]
        if len(restarts) > 20:  # crashed 20 times within an hour: give up
            tell(GAVE_UP)
            return
        first = False
        time.sleep(3)


if __name__ == "__main__":
    main()
