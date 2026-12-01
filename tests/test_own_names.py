"""The files the program names as its own are there, in whichever copy of it runs.

The author's own copy has three of its files under Chinese names (守护.pyw, 启动截图翻译.bat, 安装依赖.bat); the repository
and the package that is downloaded have guard.pyw, start.bat and install.bat. The program's code is the same in both, so
wherever it names one of them it has to find the one that is there: "Start with Windows" made a shortcut to 守护.pyw in
a package that only has guard.pyw, and nothing started with Windows.

A real shortcut is made (by PowerShell, as the program makes it) in a temporary Startup folder and read back; nothing
outside this process is touched but that temporary folder.
usage: test_own_names.py [app dir]"""
import os, subprocess, tempfile
from pathlib import Path
from _app import APP
import i18n, settings

tmp = Path(tempfile.mkdtemp())
settings.CONFIG_PATH = tmp / "config.ini"
settings.HISTORY_PATH = tmp / "history.txt"
i18n.set_language("en")
APP = Path(APP)
PAIRS = (("guard.pyw", "守护.pyw"), ("start.bat", "启动截图翻译.bat"), ("install.bat", "安装依赖.bat"))  # (repository, author's copy)

# ---------- 1) "Start with Windows" starts a file that is there ----------
import autostart

startup = tmp / "Startup"
autostart.STARTUP_DIR = startup
autostart.LINK_PATH = startup / autostart.LINK_PATH.name
autostart.OLD_LINK_PATH = startup / autostart.OLD_LINK_PATH.name
autostart.enable()                                                                              # the real one: PowerShell makes the shortcut
assert autostart.LINK_PATH.exists()
said = tmp / "shortcut.txt"
read = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK);"
        "Set-Content -LiteralPath $env:SAID -Encoding UTF8 -Value @($s.TargetPath, $s.Arguments, $s.WorkingDirectory)")
subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", read],
               env=dict(os.environ, LNK=str(autostart.LINK_PATH), SAID=str(said)), check=True, timeout=30, creationflags=0x08000000,
               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
target, arguments, folder = said.read_text(encoding="utf-8-sig").splitlines()[:3]
script = Path(arguments.strip().strip('"'))
assert Path(target).exists() and Path(target).name.lower() == "pythonw.exe", target             # the interpreter is there
assert script.exists(), "the shortcut would start a file that is not in this copy of the program: " + script.name
assert os.path.samefile(script.parent, APP) and script.name in PAIRS[0], script                 # and it is this copy's watchdog
assert os.path.samefile(folder, APP), folder
autostart.disable()
assert not autostart.is_enabled()
print("1 OK what \"Start with Windows\" is made to start is there: %s, in this copy's folder" % script.name)

# ---------- 2) the file a message tells the user to double-click ----------
import fanyi

there = [name for name in PAIRS[2] if (APP / name).exists()]
assert fanyi.INSTALL_BAT in (there or ["install.bat"]), (fanyi.INSTALL_BAT, there)               # (the package has neither: it needs none)
print("2 OK the file named for setting up what is missing is the one this copy has: %s" % fanyi.INSTALL_BAT)

# ---------- 3) no line of the program names a file of the author's copy only ----------
alone = []
for source in sorted(APP.glob("*.py")) + sorted(APP.glob("*.pyw")):
    for number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), 1):
        for ours, authors in PAIRS:
            if authors in line and ours not in line:
                alone.append("%s:%d names %s without %s" % (source.name, number, authors, ours))
assert not alone, alone
print("3 OK wherever the code names a file by the name it has in the author's copy, the repository's name stands with it")
