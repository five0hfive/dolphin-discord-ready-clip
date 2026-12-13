Make Discord-Ready Clip for Dolphin
-----------------------------------
1. Extract this ZIP and open a terminal in the extracted folder.
2. Run: /usr/bin/python3 setup.py install
3. Close and reopen Dolphin. Right-click one local video and choose
   Make Discord-Ready Clip (check Actions if not in the main menu).
4. Set the maximum size for the Discord upload you want to make.
   The 20 MB default is a starting point, not a Discord limit guarantee.
5. The MP4 goes to your Downloads folder. The original stays untouched.
   The tool does not upload anything. It outputs H.264 video and AAC
   audio (if present), and does not copy additional tracks or subtitles.

Requires Dolphin with modern KDE service menu support (Frameworks
5.85+ or 6), system Python 3, PyGObject and GTK 3, plus FFmpeg and ffprobe
with libx264 and AAC encoding. xdg-user-dirs is optional. On Arch the
relevant packages are dolphin, python-gobject, gtk3, ffmpeg and
xdg-user-dirs. On other distributions package names can differ.

Install and uninstall are user-local and do not need sudo. No packages
are downloaded or installed by this ZIP. To remove the action, run
/usr/bin/python3 setup.py uninstall from the extracted folder.
