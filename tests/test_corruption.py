"""FFmpeg integration tests for verification before publishing remuxed clips."""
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


def make_video(path):
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=128x72:r=15",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
        "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", str(path),
    ], check=True, timeout=30)


def corrupt_aac(path):
    packets = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_packets",
        "-show_entries", "packet=pos,size", "-of", "json", str(path),
    ], timeout=30))["packets"]
    packet = packets[len(packets) // 2]
    pos, size = int(packet["pos"]), int(packet["size"])
    raw = bytearray(path.read_bytes())
    raw[pos:pos + size] = bytes([255]) * size
    path.write_bytes(raw)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "FFmpeg and ffprobe are required")
class ClipVerificationTests(unittest.TestCase):
    def test_corrupt_compatible_input_is_not_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "bad.mp4"
            make_video(source)
            corrupt_aac(source)
            original = hashlib.sha256(source.read_bytes()).digest()
            with self.assertRaisesRegex(ValueError, "undecodable media"):
                encoder.encode(source, 1, source.parent, run,
                               lambda _: None, lambda: None)
            self.assertEqual(list(source.parent.iterdir()), [source])
            self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), original)

    def test_valid_compatible_input_is_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "good.mp4"
            make_video(source)
            original = hashlib.sha256(source.read_bytes()).digest()
            path, size = encoder.encode(source, 1, source.parent, run,
                                        lambda _: None, lambda: None)
            self.assertLessEqual(size, 1_000_000)
            subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(path),
                            "-f", "null", "-"], check=True, timeout=30)
            self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), original)


if __name__ == "__main__":
    unittest.main()
