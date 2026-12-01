"""The guide a new user is taken through the first time the program is opened.

Without it, a first start showed a window in the look of an error that sent the user to edit config.ini. The guide
is one small card with five steps in a straight line: what the program is; filling in a key (which company, the
key, and for most companies which model); one translation of a selection; one conversion in an input box; where the
program is from now on. Every step can be skipped. It comes once: when it has been gone through or skipped it is
noted in the settings file, and a copy of the program that already has a usable key never shows it.

No company is named or recommended in what it says; the list of companies is the one the tray menu has.

Everything outside this process is stood in for; the windows are far off the screen. No key, no cost."""
import tempfile
from pathlib import Path
from _app import APP

import settings

tmp = Path(tempfile.mkdtemp())
settings.CONFIG_PATH = tmp / "config.ini"

# 1 ---- the settings: that the guide has been seen is kept in the settings file; and where each company gives out its keys
cfg = settings.load_config()  # a new file, as a first start writes it
assert cfg.guide_done is False and not cfg.api_key, (cfg.guide_done, bool(cfg.api_key))
before = settings.CONFIG_PATH.read_bytes().decode("utf-8")
settings.mark_guide_done()
after = settings.CONFIG_PATH.read_bytes().decode("utf-8")
assert settings.load_config().guide_done is True
assert after.startswith(before.rstrip("\r\n")) and after[len(before.rstrip("\r\n")):].split() == ["guide", "=", "done"], repr(after[len(before) - 40:])
settings.mark_guide_done()
assert settings.CONFIG_PATH.read_bytes().decode("utf-8") == after, "noted a second time, the file is as it was"
names = [cid for cid, _, _ in settings.COMPANIES]
assert set(settings.KEY_PAGES) <= set(names) and all(url.startswith("https://") for url in settings.KEY_PAGES.values()), settings.KEY_PAGES
assert settings.key_page("ollama") is None and settings.key_page("custom") is None  # (a local Ollama asks nobody for a key; a custom endpoint is the user's own)
assert all(settings.key_page(cid) for cid in names if cid not in ("ollama", "custom")), [cid for cid in names if not settings.key_page(cid)]
print("1 OK the settings file notes that the guide has been seen; every company but the two without one has a page for its keys")
print("ALL OK")
