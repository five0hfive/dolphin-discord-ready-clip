"""FFmpeg integration tests for Discord clip re-encoding."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import encoder


def run(argv, timeout=30):
    result = subprocess.run(argv, capture_output=True, timeout=timeout)
    return result.returncode, (result.stderr if result.returncode else result.stdout).decode(errors="replace")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "FFmpeg and ffprobe are required")
class ScaleTests(unittest.TestCase):
    def test_even_dimensions_and_playback(self):
        cases = [
            ((1, 72), (2, 72)),
            ((72, 1), (72, 2)),
            ((1, 2000), (2, 720)),
            ((2000, 1), (1280, 2)),
            ((2, 2000), (2, 720)),
            ((2000, 2), (1280, 2)),
            ((854, 480), (854, 480)),
            ((481, 853), (406, 720)),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for (width, height), expected in cases:
                with self.subTest(width=width, height=height):
                    source = root / f"{width}x{height}.avi"
                    subprocess.run([
                        "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        f"testsrc=s={width}x{height}:r=10", "-t", "1",
                        "-c:v", "png", "-threads", "1", str(source),
                    ], check=True, timeout=30)
                    original = hashlib.sha256(source.read_bytes()).digest()
                    output, size = encoder.encode(source, 1, root, run,
                                                  lambda _: None, lambda: None)
                    info = json.loads(subprocess.check_output([
                        "ffprobe", "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=codec_name,pix_fmt,width,height",
                        "-of", "json", str(output),
                    ], timeout=30))["streams"][0]
                    self.assertEqual((info["width"], info["height"]), expected)
                    self.assertEqual((info["codec_name"], info["pix_fmt"]), ("h264", "yuv420p"))
                    self.assertLessEqual(size, 1_000_000)
                    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(output),
                                    "-f", "null", "-"], check=True, timeout=30)
                    self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), original)


if __name__ == "__main__":
    unittest.main()
