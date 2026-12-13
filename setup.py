#!/usr/bin/env python3
"""Install/uninstall the user-local Dolphin service menu."""
import argparse
import os
from pathlib import Path
import sys
import tempfile

mode=argparse.ArgumentParser(description=__doc__)
mode.add_argument("action", choices=["install", "uninstall"])
action=mode.parse_args().action
data=Path(os.environ.get("XDG_DATA_HOME", ""))
if not data.is_absolute():
    data=Path.home()/".local/share"
app=data/"dolphin-discord-ready-clip"
menu=data/"kio/servicemenus/discord-ready-clip.desktop"
src=Path(__file__).resolve().parent

def esc(p):
    s=str(p)
    if any(ord(c) < 32 for c in s):
        raise ValueError("Install paths cannot contain control characters.")
    s=s.replace('%','%%').replace('\\','\\\\')
    for ch in ('"', '`', '$'):
        s=s.replace(ch,'\\'+ch)
    return '"'+s.replace('\\','\\\\')+'"'

def write_file(path, data, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".action-install-")
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(data)
            os.fchmod(file.fileno(), mode)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)

if action=="install":
    command = esc(sys.executable) + " " + esc(app/"clip.py") + " %f\n"
    scripts = {name: (src/name).read_bytes() for name in ("clip.py","encoder.py")}
    for name, data in scripts.items():
        write_file(app/name, data, 0o644)
    write_file(menu, ("""[Desktop Entry]
Type=Service
ServiceTypes=KonqPopupMenu/Plugin
MimeType=video/*;
Actions=makeDiscordClip;
X-KDE-Protocol=file
X-KDE-RequiredNumberOfUrls=1
X-KDE-Priority=TopLevel

[Desktop Action makeDiscordClip]
Name=Make Discord-Ready Clip
Icon=video-x-generic
Exec=""" + command).encode("utf-8"), 0o755)
    print("Installed. Reopen Dolphin, then right-click a local video.")
else:
    menu.unlink(missing_ok=True)
    for name in ("clip.py","encoder.py"):
        (app/name).unlink(missing_ok=True)
    cache=app/"__pycache__"
    if cache.is_dir():
        for pattern in ("clip.*.pyc","encoder.*.pyc"):
            for p in cache.glob(pattern): p.unlink()
        try: cache.rmdir()
        except OSError: pass
    if app.is_dir():
        try: app.rmdir()
        except OSError: pass
    print("Uninstalled. Existing video copies were not changed.")
