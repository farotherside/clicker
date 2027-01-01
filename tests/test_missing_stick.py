import shutil
import tempfile
import unittest
from pathlib import Path
from queue import Queue

from clicker.channels import ChannelSet, Position
from clicker.config import Config
from clicker.player import STANDBY_RETRY_SECONDS, Player

from .test_player import Clock, FakeMpv
from .test_testpattern import PATTERN, pattern_loads


class KnownChannelsTests(unittest.TestCase):
    """A channels folder that goes away (USB stick out) keeps its channels."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.usb, self.sd, self.state = base / "usb", base / "sd", base / "state"
        for root, ch in ((self.usb, "Channel 2 - Westerns"), (self.usb, "3"), (self.sd, "14")):
            (root / ch).mkdir(parents=True)
            (root / ch / "a.mp4").write_bytes(b"")

    def tearDown(self):
        self.tmp.cleanup()

    def scan(self):
        return ChannelSet([self.usb, self.sd], self.state).scan()

    def test_channels_of_a_pulled_stick_stay_but_cannot_play(self):
        self.scan()
        shutil.rmtree(self.usb)
        chans = {c.number: c for c in self.scan()}
        self.assertEqual(sorted(chans), [2, 3, 14])
        self.assertTrue(chans[2].missing and not chans[2].playable)
        self.assertEqual(chans[2].label, "2  Westerns")
        self.assertTrue(chans[14].playable)

    def test_an_empty_mount_point_counts_as_gone(self):
        self.scan()
        shutil.rmtree(self.usb)
        self.usb.mkdir()
        self.assertEqual([c.number for c in self.scan()], [2, 3, 14])

    def test_remembered_across_restarts_and_back_when_plugged_in(self):
        self.scan()
        shutil.move(str(self.usb), str(self.usb) + "-out")
        self.assertEqual(len(ChannelSet([self.usb, self.sd], self.state).scan()), 3)
        shutil.move(str(self.usb) + "-out", str(self.usb))
        chans = {c.number: c for c in self.scan()}
        self.assertFalse(chans[2].missing)
        self.assertTrue(chans[2].playable)

    def test_a_deleted_channel_folder_is_forgotten(self):
        self.scan()
        shutil.rmtree(self.usb / "3")
        self.assertEqual([c.number for c in self.scan()], [2, 14])
        shutil.rmtree(self.usb)
        self.assertEqual([c.number for c in self.scan()], [2, 14])

    def test_place_is_kept_while_the_stick_is_out(self):
        (ch,) = [c for c in self.scan() if c.number == 3]
        ch.save_position(Position("a.mp4", 42.0))
        shutil.move(str(self.usb), str(self.usb) + "-out")
        self.scan()
        shutil.move(str(self.usb) + "-out", str(self.usb))
        (ch,) = [c for c in self.scan() if c.number == 3]
        self.assertEqual(ch.load_position(ch.files()).seconds, 42.0)

    def test_without_a_state_folder_nothing_is_remembered(self):
        ChannelSet([self.usb, self.sd]).scan()
        shutil.rmtree(self.usb)
        self.assertEqual([c.number for c in ChannelSet([self.usb, self.sd]).scan()], [14])


class MissingStickPlayerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.usb, self.sd, self.state = base / "usb", base / "sd", base / "state"
        for root, ch in ((self.sd, "1"), (self.usb, "2"), (self.usb, "3")):
            (root / ch).mkdir(parents=True)
            (root / ch / "a.mp4").write_bytes(b"")
        self.cfg = Config(channels_dir=str(self.usb))
        self.mpv = FakeMpv()
        self.clock = Clock()
        ChannelSet([self.usb, self.sd], self.state).scan()      # seen once
        shutil.move(str(self.usb), str(self.usb) + "-out")       # then pulled

    def tearDown(self):
        self.tmp.cleanup()

    def player(self):
        p = Player(self.cfg, ChannelSet([self.usb, self.sd], self.state), self.mpv, Queue(),
                   clock=self.clock, test_pattern_path=PATTERN)
        return p

    def press(self, p, action):
        p.handle_event({"event": "client-message", "args": ["clicker-key", action]})
        self.clock.t += self.cfg.settle_seconds + 0.01
        p.tick()

    def test_flipping_to_a_pulled_sticks_channel_shows_the_pattern(self):
        p = self.player()
        p.start()
        self.assertEqual(p.current.number, 1)
        self.assertFalse(p.standby)
        self.press(p, "channel_up")
        self.assertEqual(p.current.number, 2)
        self.assertTrue(p.standby)
        self.assertEqual(len(pattern_loads(self.mpv)), 1)
        self.assertIn("2\nPlease stand by", self.mpv.texts())
        self.press(p, "channel_up")
        self.assertEqual(p.current.number, 3)

    def test_plays_by_itself_once_the_stick_is_back(self):
        p = self.player()
        p.start()
        self.press(p, "channel_up")
        self.assertTrue(p.standby)
        shutil.move(str(self.usb) + "-out", str(self.usb))
        self.clock.t += STANDBY_RETRY_SECONDS + 0.1
        p.tick()
        self.assertFalse(p.standby)
        self.assertEqual(self.mpv.loads()[-1], ("2/a.mp4", 0.0))
