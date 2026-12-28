"""FFmpeg integration tests for selected stream timing and variable frame rates."""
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
    r = subprocess.run(argv, capture_output=True, timeout=timeout)
    return r.returncode, (r.stderr if r.returncode else r.stdout).decode(errors="replace")


def make_video(path, video_duration, audio_duration, video_offset=0, extra_audio=None):
    command = [
        "ffmpeg", "-v", "error", "-itsoffset", str(video_offset),
        "-f", "lavfi", "-i", f"testsrc2=s=128x72:r=15:d={video_duration}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:d={audio_duration}",
    ]
    if extra_audio is not None:
        command += [
            "-f", "lavfi", "-i", f"sine=frequency=880:d={extra_audio}",
            "-map", "0:v", "-map", "1:a", "-map", "2:a",
        ]
    subprocess.run(command + ["-c:v", "mpeg4", "-c:a", "aac", str(path)],
                   timeout=30, check=True)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "FFmpeg and ffprobe are required")
class DurationTests(unittest.TestCase):
    def assert_playable_span(self, source, expected):
        original = hashlib.sha256(source.read_bytes()).digest()
        path, size = encoder.encode(source, 1, source.parent, run,
                                    lambda _: None, lambda: None)
        v, a, seconds = encoder.media_info(path, run)
        self.assertAlmostEqual(seconds, expected, delta=0.15)
        self.assertLessEqual(size, 1_000_000)
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(path),
                        "-f", "null", "-"], timeout=30, check=True)
        self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), original)
        return path

    def test_selected_streams_have_different_durations(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "longer-audio.mkv"
            make_video(source, 1, 5)
            self.assert_playable_span(source, 5)

    def test_delayed_video_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "delayed-video.mkv"
            make_video(source, 2, 4, video_offset=3)
            output = self.assert_playable_span(source, 5)
            v, a, _ = encoder.media_info(output, run)
            self.assertAlmostEqual(float(v["start_time"]) - float(a["start_time"]),
                                   3, delta=0.15)

    def test_unselected_longer_audio_track(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "multiple.mkv"
            make_video(source, 1, 1, extra_audio=5)
            path = self.assert_playable_span(source, 1)
            streams = json.loads(subprocess.check_output([
                "ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
                "-of", "json", str(path),
            ], timeout=30))["streams"]
            self.assertEqual(sum(s["codec_type"] == "audio" for s in streams), 1)

    def test_variable_frame_rate(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "vfr.mp4"
            subprocess.run([
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                "testsrc2=s=128x72:r=30:d=3",
                "-vf", r"select=not(mod(n\,10))+eq(mod(n\,10)\,1)",
                "-fps_mode", "vfr", "-c:v", "mpeg4", str(source),
            ], check=True, timeout=30)
            source_span = encoder.media_info(source, run)[2]
            self.assert_playable_span(source, source_span)


if __name__ == "__main__":
    unittest.main()
