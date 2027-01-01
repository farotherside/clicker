import os
import shutil
import subprocess
import tempfile
import unittest
from queue import Queue

from clicker.channels import ChannelSet
from clicker.config import Config, load_config
from clicker.player import Player
from clicker.testpattern import SECONDS, TONE_LUFS, ffmpeg_command, make_test_pattern

from .test_player import STREAM, Clock, FakeMpv, LiveChannelTests, PlayerTests

PATTERN = "/tmp/testpattern.mkv"
OPTIONS = "start=0,af=,loop-file=inf"


def pattern_loads(mpv):
    return [c for c in mpv.commands if c[0] == "loadfile" and c[1] == PATTERN]


class StandbyPatternTests(PlayerTests):
    """Every PlayerTests case, with the test pattern on."""

    def make_player(self):
        p = super().make_player()
        p.test_pattern_path = PATTERN
        return p

    def test_empty_channel_shows_the_pattern_looping_without_levelling(self):
        (self.root / "3").mkdir()
        self.p.start()
        self.play_started(5.0)
        self.press("channel_up")
        self.press("channel_up")
        self.settle()
        self.assertTrue(self.p.standby)
        self.assertEqual(pattern_loads(self.mpv), [("loadfile", PATTERN, "replace", -1, OPTIONS)])
        self.assertIn("3\nPlease stand by", self.mpv.texts())

    def test_broken_files_show_the_pattern(self):
        self.p.start()
        for _ in range(2):
            entry = self.mpv.next_entry
            self.mpv.next_entry += 1
            self.p.handle_event({"event": "start-file", "playlist_entry_id": entry})
            self.p.handle_event({"event": "end-file", "reason": "error", "playlist_entry_id": entry})
        self.assertEqual(len(pattern_loads(self.mpv)), 1)

    def test_pattern_ending_is_not_mistaken_for_the_channel(self):
        (self.root / "3").mkdir()
        self.p.start()
        self.play_started(5.0)
        self.press("channel_up")
        self.press("channel_up")
        self.settle()
        self.p.handle_event({"event": "start-file", "playlist_entry_id": 99})
        self.p.handle_event({"event": "end-file", "reason": "eof", "playlist_entry_id": 99})
        self.assertTrue(self.p.standby)
        self.assertEqual(len(pattern_loads(self.mpv)), 1)

    def test_no_channels_at_all_shows_the_pattern(self):
        for d in list(self.root.iterdir()):
            shutil.rmtree(d)
        self.p.start()
        self.assertEqual(len(pattern_loads(self.mpv)), 1)
        self.assertIn("Please stand by", self.mpv.texts())

    def test_without_a_pattern_stands_by_on_black(self):
        self.p.test_pattern_path = None
        (self.root / "3").mkdir()
        self.p.start()
        self.play_started(5.0)
        self.press("channel_up")
        self.press("channel_up")
        self.settle()
        self.assertEqual(pattern_loads(self.mpv), [])
        self.assertEqual(self.mpv.commands[-2][:2], ("loadfile", "av://lavfi:color=c=black:s=640x360:r=1"))


class LivePatternTests(LiveChannelTests):
    def test_a_dropped_stream_shows_the_pattern_until_it_is_back(self):
        self.p.test_pattern_path = PATTERN
        self.p.start()
        e = self.started()
        self.p.handle_event({"event": "end-file", "reason": "eof", "playlist_entry_id": e})
        self.assertEqual(len(pattern_loads(self.mpv)), 1)
        self.clock.t += 5.1
        self.p.tick()
        self.assertEqual(self.mpv.commands[-2][:2], ("loadfile", STREAM))


class CommandTests(unittest.TestCase):
    def test_bars_and_a_tone_ten_db_below_programmes(self):
        cmd = " ".join(ffmpeg_command("ffmpeg", "out.mkv"))
        self.assertIn("smptehdbars=s=1280x720", cmd)
        self.assertEqual(TONE_LUFS, -30.0)
        self.assertIn("0.03162*sin(2*PI*1000*t)", cmd)
        self.assertIn("pcm_s16le", cmd)

    def test_tone_can_be_turned_off(self):
        self.assertIn("aevalsrc=0*sin", " ".join(ffmpeg_command("ffmpeg", "o.mkv", tone=False)))

    def test_config_defaults_and_settings(self):
        self.assertTrue(Config().test_pattern and Config().test_pattern_tone)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            f.write('{"test_pattern": true, "test_pattern_tone": false}')
        try:
            cfg = load_config(f.name)
        finally:
            os.unlink(f.name)
        self.assertEqual((cfg.test_pattern, cfg.test_pattern_tone), (True, False))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class MakePatternTests(unittest.TestCase):
    def test_makes_a_two_second_clip_at_the_right_loudness(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "testpattern.mkv")
            self.assertTrue(make_test_pattern(out))
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries",
                 "stream=codec_type,width,height:format=duration", "-of", "default=nw=1", out],
                capture_output=True, text=True).stdout
            self.assertIn("width=1280", probe)
            self.assertIn("codec_type=audio", probe)
            self.assertAlmostEqual(float(probe.split("duration=")[1].split()[0]), SECONDS, delta=0.05)
            r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", out, "-af", "ebur128",
                                "-f", "null", "-"], capture_output=True, text=True)
            summary = r.stderr.split("Summary:")[1]
            lufs = float(summary.split("I:")[1].split()[0])
            self.assertAlmostEqual(lufs, TONE_LUFS, delta=1.0)

    def test_missing_ffmpeg_is_not_fatal(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertLogs("clicker.testpattern", "WARNING"):
                self.assertFalse(make_test_pattern(os.path.join(d, "t.mkv"), ffmpeg="/nonexistent"))


if __name__ == "__main__":
    unittest.main()
