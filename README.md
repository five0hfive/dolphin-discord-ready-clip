# Make Discord-Ready Clip for Dolphin

Adds **Make Discord-Ready Clip** to the right-click menu for one local video. It saves a size-limited H.264 MP4 in Downloads, with AAC audio if the source has audio. The original stays unchanged. Additional tracks and subtitles are not copied.

## Requirements

- Dolphin with KDE Frameworks 5.85 or newer (including KDE Frameworks 6).
- System Python 3.8 or newer, PyGObject, and GTK 3.
- FFmpeg and ffprobe with libx264 and AAC encoding.
- Optional: `xdg-user-dirs` to locate your Downloads folder and `xdg-open` to open the output folder from the completion dialog.

## Install

1. Download and extract the release ZIP, or clone this repository.
2. Open a terminal in the folder containing `setup.py`. Run `/usr/bin/python3 setup.py install`.
3. Close and reopen Dolphin. Right-click a supported local video and choose **Make Discord-Ready Clip**. Look under **Actions** if your Dolphin groups service menus there.
4. Choose a maximum file size. The default is 20 MB; set it to the upload limit that applies to you.

## Uninstall

Run `/usr/bin/python3 setup.py uninstall` from the extracted folder. Existing clips are kept.
