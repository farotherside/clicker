import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from clicker import news
from clicker.channels import ChannelSet
from clicker.config import load_config
from clicker.news import Source, SourceError, held_files, record_result, title_date, update

TZ = dt.timezone(dt.timedelta(hours=-4))
NOW = dt.datetime(2026, 12, 26, 9, 0, tzinfo=TZ)

YOUTUBE = {"name": "National News", "type": "youtube", "url": "https://example.com/list",
           "match": "National News for", "exclude": "at 5:30", "min_minutes": 15}
LOCAL = {"name": "Local at Six", "type": "9c9media", "destination": "dest", "media": 1,
         "match": "SIX", "min_minutes": 15, "max_age_hours": 30}


def yt_entry(vid, title, minutes):
    return {"id": vid, "title": title, "duration": minutes * 60,
            "url": "https://www.youtube.com/watch?v=" + vid}


def bell_item(cid, name, minutes, posted):
    return {"Id": cid, "Name": name,
            "ContentPackages": [{"Duration": minutes * 60, "ScheduleStartDateTime": posted}]}


class FakeRunner:
    def __init__(self, entries=(), items=(), fail_list=False, fail_download=False):
        self.entries = list(entries)
        self.items = list(items)
        self.fail_list = fail_list
        self.fail_download = fail_download
        self.downloads = []

    def ytdlp_json(self, args):
        if self.fail_list:
            raise SourceError("HTTP Error 403")
        return {"entries": self.entries}

    def get_json(self, url):
        if self.fail_list:
            raise SourceError("timed out")
        return {"Items": self.items}

    def download(self, url, dest, fmt):
        self.downloads.append(url)
        if self.fail_download:
            raise SourceError("download failed")
        dest.write_bytes(b"video")


class NewsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.folder = self.root / "news" / "Channel 1 - News"
        self.cfg = {"channel_dir": str(self.folder), "sources": [dict(LOCAL), dict(YOUTUBE)]}

    def tearDown(self):
        self.tmp.cleanup()

    def names(self):
        return sorted(p.name for p in self.folder.iterdir())

    def test_title_dates(self):
        self.assertEqual(title_date("Ceasefire expires | CTV National News for Friday, Dec. 25, 2026"),
                         dt.date(2026, 12, 25))
        self.assertEqual(title_date("GDP | CTV National News for Dec.23, 2026"), dt.date(2026, 12, 23))
        self.assertEqual(title_date("News for June 4 2026"), dt.date(2026, 6, 4))
        self.assertIsNone(title_date("No date here"))

    def test_youtube_picks_newest_full_episode(self):
        runner = FakeRunner(entries=[
            yt_entry("a", "Clip | National News for Dec. 25, 2026", 3),          # too short
            yt_entry("b", "Weather | National News at 5:30 for Dec. 25, 2026", 23),  # excluded
            yt_entry("c", "Ceasefire | National News for Friday, Dec. 25, 2026", 23),
            yt_entry("d", "Cash | National News for Dec. 24, 2026", 23),
        ])
        ep = Source(2, YOUTUBE).latest(runner, NOW)
        self.assertEqual((ep.id, ep.date), ("c", dt.date(2026, 12, 25)))

    def test_bell_picks_newest_full_show_by_posting_time(self):
        runner = FakeRunner(items=[
            bell_item(5, "X12242026_WEATHER", 4, "2026-12-24T23:29:34Z"),
            bell_item(4, "X12182026_SIXFULLSHOW", 45, "2026-12-18T23:10:00Z"),
            bell_item(3, "X12242026_SIXFULLSHOW", 24, "2026-12-24T20:35:19Z"),
            bell_item(2, "X12242026_FIVEFULLSHOW", 30, "2026-12-24T21:30:00Z"),
        ])
        ep = Source(1, LOCAL).latest(runner, NOW)
        self.assertEqual((ep.id, ep.url, ep.date), ("3", "9c9media:dest:3", dt.date(2026, 12, 24)))

    def test_first_run_downloads_both_in_play_order(self):
        runner = FakeRunner(
            entries=[yt_entry("yt1", "National News for Dec. 25, 2026", 23)],
            items=[bell_item(7, "X_SIXFULLSHOW", 45, "2026-12-25T23:00:00Z")])
        self.assertEqual(update(self.cfg, runner, NOW), [])
        self.assertEqual(self.names(), ["2026-12-25 1 Local at Six [7].mp4",
                                        "2026-12-25 2 National News [yt1].mp4"])
        self.assertFalse((self.folder.parent / ".incoming").exists())
        # A second run finds nothing new.
        update(self.cfg, runner, NOW)
        self.assertEqual(len(runner.downloads), 2)

    def test_new_episode_replaces_old_only_after_download(self):
        self.cfg["sources"] = [dict(YOUTUBE)]
        self.cfg["sources"][0]["name"] = "National News"
        update(self.cfg, FakeRunner(entries=[yt_entry("old", "National News for Dec. 24, 2026", 23)]), NOW)
        update(self.cfg, FakeRunner(entries=[yt_entry("new", "National News for Dec. 25, 2026", 23)],
                                    fail_download=True), NOW)
        self.assertEqual(self.names(), ["2026-12-24 1 National News [old].mp4"])
        update(self.cfg, FakeRunner(entries=[yt_entry("new", "National News for Dec. 25, 2026", 23)]), NOW)
        self.assertEqual(self.names(), ["2026-12-25 1 National News [new].mp4"])

    def test_never_goes_back_to_an_older_episode(self):
        self.cfg["sources"] = [dict(YOUTUBE)]
        update(self.cfg, FakeRunner(entries=[yt_entry("new", "National News for Dec. 25, 2026", 23)]), NOW)
        update(self.cfg, FakeRunner(entries=[yt_entry("old", "National News for Dec. 24, 2026", 23)]), NOW)
        self.assertEqual(self.names(), ["2026-12-25 1 National News [new].mp4"])

    def test_stale_local_news_is_skipped_and_dropped(self):
        runner = FakeRunner(
            entries=[yt_entry("yt1", "National News for Dec. 25, 2026", 23)],
            items=[bell_item(7, "X_SIXFULLSHOW", 45, "2026-12-18T23:00:00Z")])
        update(self.cfg, runner, NOW)
        self.assertEqual(self.names(), ["2026-12-25 2 National News [yt1].mp4"])
        # One already held goes once it's too old...
        old = self.folder / "2026-12-23 1 Local at Six [6].mp4"
        old.write_bytes(b"x")
        update(self.cfg, runner, NOW)
        self.assertFalse(old.exists())

    def test_last_file_is_kept_even_if_stale(self):
        self.cfg["sources"] = [dict(LOCAL)]
        self.folder.mkdir(parents=True)
        old = self.folder / "2026-12-18 1 Local at Six [6].mp4"
        old.write_bytes(b"x")
        update(self.cfg, FakeRunner(items=[]), NOW)
        self.assertTrue(old.exists())

    def test_errors_are_reported_and_other_sources_still_run(self):
        runner = FakeRunner(entries=[yt_entry("yt1", "National News for Dec. 25, 2026", 23)])
        runner.get_json = lambda url: (_ for _ in ()).throw(SourceError("timed out"))
        errors = update(self.cfg, runner, NOW)
        self.assertEqual(errors, ["Local at Six: timed out"])
        self.assertEqual(self.names(), ["2026-12-25 2 National News [yt1].mp4"])

    def test_leftover_partial_downloads_are_cleared(self):
        incoming = self.folder.parent / ".incoming"
        incoming.mkdir(parents=True)
        (incoming / "half.mp4.part").write_bytes(b"x")
        update(self.cfg, FakeRunner(), NOW)
        self.assertFalse(incoming.exists())

    def test_notification_after_repeated_failures_once(self):
        state = self.root / "news.json"
        sent = []
        cfg = {"notify_url": "https://ntfy.example/x", "notify_after": 3}
        for _ in range(5):
            record_result(state, ["Local: timed out"], cfg, lambda u, m: sent.append(m))
        self.assertEqual(len(sent), 1)
        self.assertIn("3 times", sent[0])
        record_result(state, [], cfg, lambda u, m: sent.append(m))
        self.assertEqual(json.loads(state.read_text())["failures"], 0)
        for _ in range(3):
            record_result(state, ["x"], cfg, lambda u, m: sent.append(m))
        self.assertEqual(len(sent), 2)

    def test_player_moves_on_to_the_new_newscast(self):
        """A viewer who was part-way through yesterday's newscast starts the
        new one when they come back to the channel."""
        self.cfg["sources"] = [dict(LOCAL), dict(YOUTUBE)]
        update(self.cfg, FakeRunner(
            entries=[yt_entry("y24", "National News for Dec. 24, 2026", 23)],
            items=[bell_item(7, "X_SIXFULLSHOW", 45, "2026-12-24T23:00:00Z")]),
            NOW - dt.timedelta(days=1))
        chans = ChannelSet([self.folder.parent], self.root / "state")
        ch = chans.scan()[0]
        files = ch.files()
        ch.save_position(news_position(files[1], 600))
        update(self.cfg, FakeRunner(
            entries=[yt_entry("y25", "National News for Dec. 25, 2026", 23)],
            items=[bell_item(8, "X_SIXFULLSHOW", 45, "2026-12-25T23:00:00Z")]), NOW)
        ch = chans.scan()[0]
        files = ch.files()
        self.assertEqual(files, ["2026-12-25 1 Local at Six [8].mp4",
                                 "2026-12-25 2 National News [y25].mp4"])
        pos = ch.load_position(files)
        self.assertEqual((pos.file, pos.seconds), (files[0], 0.0))
        self.assertEqual((ch.number, ch.name), (1, "News"))

    def test_bad_sources_are_rejected(self):
        with self.assertRaises(ValueError):
            Source(1, {"type": "rss"})
        with self.assertRaises(ValueError):
            Source(1, {"type": "youtube"})
        with self.assertRaises(ValueError):
            Source(1, {"type": "9c9media", "destination": "x"})

    def test_config_accepts_news(self):
        path = self.root / "config.json"
        path.write_text(json.dumps({"news": self.cfg}))
        self.assertEqual(load_config(str(path)).news["channel_dir"], str(self.folder))
        path.write_text(json.dumps({"news": []}))
        with self.assertRaises(ValueError):
            load_config(str(path))

    def test_main_without_news_does_nothing(self):
        path = self.root / "config.json"
        path.write_text("{}")
        self.assertEqual(news.main(["--config", str(path)]), 0)


def news_position(file, seconds):
    from clicker.channels import Position
    return Position(file, seconds)


if __name__ == "__main__":
    unittest.main()
