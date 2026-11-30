"""Run every check suite (run_all.py) out of sight: on a desktop of its own that is never shown.

    python tests\\run_quiet.py            checks the program in the folder above this one
    python tests\\run_quiet.py <folder>   checks a copy of the program somewhere else

Several suites open windows for a moment. Run the plain way, some of those windows come to the front for an instant
and take the keyboard from whoever is typing at the computer just then (and a suite whose menu is open at that moment
fails, because the user's own click or key closes it). On a desktop of their own the windows are not on the user's
screen at all: nothing comes to the front, and the keyboard and the mouse stay where they are. This is the way to run
the checks while the computer is in use. What is printed, and the exit code, are run_all.py's."""
import ctypes
import os
import subprocess
import sys
import tempfile
from ctypes import wintypes
from pathlib import Path

u, k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)


class STARTUPINFO(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
                ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD), ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
                ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD), ("lpReserved2", ctypes.c_void_p),
                ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE), ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]


class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", ctypes.c_void_p), ("bInheritHandle", wintypes.BOOL)]


u.CreateDesktopW.restype = wintypes.HANDLE
u.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
u.CloseDesktop.argtypes = [wintypes.HANDLE]
k.CreateFileW.restype = wintypes.HANDLE
k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
k.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p,
                             wintypes.LPCWSTR, ctypes.POINTER(STARTUPINFO), ctypes.POINTER(PROCESS_INFORMATION)]
k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
k.CloseHandle.argtypes = [wintypes.HANDLE]

HERE = Path(__file__).resolve().parent
name = "checks_out_of_sight_%d" % os.getpid()
command = [sys.executable, str(HERE / "run_all.py"), *sys.argv[1:]]
written = Path(tempfile.gettempdir()) / (name + ".txt")
desk = u.CreateDesktopW(name, None, None, 0, 0x10000000, None)   # (all rights to it; it is gone when the last window on it is)
if not desk:
    sys.exit("no desktop could be made for the checks: error %d" % ctypes.get_last_error())
inherit = SECURITY_ATTRIBUTES(ctypes.sizeof(SECURITY_ATTRIBUTES), None, True)
out = k.CreateFileW(str(written), 0x40000000, 0x3, ctypes.byref(inherit), 2, 0x80, None)     # what the checks print goes here
nothing = k.CreateFileW("NUL", 0x80000000, 0x3, ctypes.byref(inherit), 3, 0x80, None)
si, pi, code = STARTUPINFO(), PROCESS_INFORMATION(), wintypes.DWORD(1)
si.cb, si.lpDesktop, si.dwFlags = ctypes.sizeof(STARTUPINFO), "WinSta0\\" + name, 0x100          # the desktop; the three handles below
si.hStdInput, si.hStdOutput, si.hStdError = nothing, out, out
env = dict(os.environ, PYTHONIOENCODING="utf-8")
block = ctypes.create_unicode_buffer("".join("%s=%s\0" % pair for pair in sorted(env.items(), key=lambda pair: pair[0].upper())) + "\0")
try:
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
    # (no console window of its own; the environment as text of two-byte characters)
    if not k.CreateProcessW(None, line, None, None, True, 0x08000000 | 0x00000400, block, None, ctypes.byref(si), ctypes.byref(pi)):
        sys.exit("the checks could not be started: error %d" % ctypes.get_last_error())
    k.WaitForSingleObject(pi.hProcess, 0xFFFFFFFF)
    k.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
    k.CloseHandle(pi.hThread)
    k.CloseHandle(pi.hProcess)
finally:
    k.CloseHandle(out)
    k.CloseHandle(nothing)
    u.CloseDesktop(desk)
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(written.read_text(encoding="utf-8", errors="replace"), end="")
finally:
    try:
        written.unlink()
    except OSError:
        pass
sys.exit(code.value)
