"""Keep a news channel fresh: python3 -m clicker.news --config FILE

Run every hour or so (the Pi does it with a systemd timer). Each run asks
every source in the config's "news" section for its newest full newscast,
downloads any it doesn't have yet with yt-dlp, and swaps it into the news
channel's folder:

    "news": {
      "channel_dir": "/srv/clicker/news/Channel 1 - News",
      "sources": [
        {"name": "Local News at Six", "type": "9c9media",
         "destination": "ctvnews_web", "media": 12345,
         "match": "SIX", "min_minutes": 15, "max_age_hours": 30},
        {"name": "CTV National News", "type": "youtube",
         "url": "https://www.youtube.com/playlist?list=...",
         "match": "CTV National News for", "exclude": "at 5:30",
         "min_minutes": 15}
      ]
    }

Files are named "<date> <source number> <name> [<id>].mp4", so the channel
plays the newscasts in order, oldest first, and a viewer coming back to the
channel after a new one arrives starts at the new one. A source keeps one
newscast; the old one is deleted only once the new one is fully downloaded,
so the channel is never empty. A source with max_age_hours drops its
newscast once it's that old, unless it's the last file in the channel.

Sources:
  youtube   A playlist or channel page, newest first. "match" and "exclude"
            are regular expressions tried on the video titles.
  9c9media  Bell Media's video catalogue, behind ctvnews.ca. "media" is a
            station's catalogue number (see the guide for how to find it),
            and "match" is tried on the clips' internal names.
"""

import argparse
import datetime as dt
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .channels import VIDEO_EXTENSIONS, read_json, write_json_atomic
from .config import load_config

log = logging.getLogger("clicker.news")

USER_AGENT = "clicker-news (+https://github.com/farotherside/clicker)"
# H.264 at up to 720p plays smoothly on a Pi, with AAC sound where there's a
# choice; fall back to whatever there is.
DEFAULT_FORMAT = ("bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]"
                  "/bv*[height<=720][vcodec^=avc1]+ba/b[height<=720][vcodec^=avc1]"
                  "/bv*[height<=720]+ba/b[height<=720]/bv*+ba/b")
NINEC_API = "https://capi.9c9media.com/destinations/%s/platforms/desktop/medias/%s/contents"
# "<date> <source number> <name> [<id>].<ext>"
FILE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d+) .*\[([^\]/]+)\]\.(\w+)$")
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
TITLE_DATE_RE = re.compile(r"\b([A-Za-z]{3,9})\.?\s*(\d{1,2}),?\s+(\d{4})\b")


class SourceError(Exception):
    pass


@dataclass
class Episode:
    id: str
    title: str
    date: dt.date            # the day it aired, as near as can be told
    url: str                 # what to give yt-dlp
    posted: Optional[dt.datetime] = None


@dataclass
class Held:
    """A newscast already in the channel folder."""
    path: Path
    date: dt.date
    slot: int
    id: str


def title_date(title: str) -> Optional[dt.date]:
    """'CTV National News for Friday, Dec. 25, 2026' -> 2026-12-25."""
    for m in TITLE_DATE_RE.finditer(title):
        month = MONTHS.get(m.group(1)[:3].lower())
        if month:
            try:
                return dt.date(int(m.group(3)), month, int(m.group(2)))
            except ValueError:
                pass
    return None


def safe_name(text: str) -> str:
    return re.sub(r"[^\w .,'&()-]+", "", text).strip() or "News"


class Runner:
    """Runs yt-dlp and fetches JSON. Replaced by a fake in the tests."""

    def __init__(self, ytdlp: str = "yt-dlp"):
        self.ytdlp = ytdlp

    def ytdlp_json(self, args: List[str]) -> dict:
        try:
            out = subprocess.run([self.ytdlp, "--no-warnings", "-J"] + args,
                                 capture_output=True, text=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise SourceError("yt-dlp: %s" % e)
        if out.returncode != 0:
            raise SourceError("yt-dlp: %s" % (out.stderr.strip().splitlines() or ["failed"])[-1])
        try:
            return json.loads(out.stdout)
        except ValueError as e:
            raise SourceError("yt-dlp gave bad JSON: %s" % e)

    def get_json(self, url: str) -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except (OSError, ValueError) as e:
            raise SourceError("%s: %s" % (url.split("?")[0], e))

    def download(self, url: str, dest: Path, fmt: str) -> None:
        """Download url to exactly dest (an .mp4)."""
        args = [self.ytdlp, "--no-warnings", "--no-progress", "--quiet",
                # One piece at a time: Bell's servers drop parallel requests.
                "--no-playlist", "-f", fmt, "--merge-output-format", "mp4",
                "--remux-video", "mp4", "-o", str(dest), url]
        try:
            out = subprocess.run(args, capture_output=True, text=True, timeout=3 * 3600)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise SourceError("download: %s" % e)
        if out.returncode != 0 or not dest.is_file():
            raise SourceError("download failed: %s"
                              % (out.stderr.strip().splitlines() or ["no file"])[-1])


class Source:
    def __init__(self, slot: int, spec: dict):
        self.slot = slot
        self.spec = spec
        self.name = safe_name(str(spec.get("name") or "News"))
        self.type = spec.get("type")
        if self.type not in ("youtube", "9c9media"):
            raise ValueError("news source %d: type must be youtube or 9c9media" % slot)
        self.match = re.compile(spec.get("match") or ".", re.IGNORECASE)
        self.exclude = re.compile(spec["exclude"], re.IGNORECASE) if spec.get("exclude") else None
        self.min_seconds = float(spec.get("min_minutes", 10)) * 60
        self.max_age_hours = spec.get("max_age_hours")
        self.look_at = int(spec.get("look_at", 200 if self.type == "9c9media" else 15))
        self.format = spec.get("format") or DEFAULT_FORMAT
        if self.type == "youtube" and not spec.get("url"):
            raise ValueError("news source %d: needs a url" % slot)
        if self.type == "9c9media" and not (spec.get("destination") and spec.get("media")):
            raise ValueError("news source %d: needs a destination and a media number" % slot)

    def wanted(self, title: str, seconds) -> bool:
        if not isinstance(seconds, (int, float)) or seconds < self.min_seconds:
            return False
        if not self.match.search(title):
            return False
        return not (self.exclude and self.exclude.search(title))

    def latest(self, runner: Runner, now: dt.datetime) -> Optional[Episode]:
        """The newest full newscast this source has, or None."""
        if self.type == "youtube":
            return self._latest_youtube(runner, now)
        return self._latest_9c9media(runner)

    def _latest_youtube(self, runner: Runner, now: dt.datetime) -> Optional[Episode]:
        info = runner.ytdlp_json(["--flat-playlist", "--playlist-end", str(self.look_at),
                                  self.spec["url"]])
        for e in info.get("entries") or []:
            title = e.get("title") or ""
            if e.get("id") and self.wanted(title, e.get("duration")):
                url = e.get("url") or "https://www.youtube.com/watch?v=%s" % e["id"]
                return Episode(str(e["id"]), title, title_date(title) or now.date(), url)
        return None

    def _latest_9c9media(self, runner: Runner) -> Optional[Episode]:
        dest, media = self.spec["destination"], self.spec["media"]
        query = urllib.parse.urlencode({"$sort": "BroadcastDate", "$order": "desc",
                                        "$top": self.look_at, "$include": "[ContentPackages]"})
        data = runner.get_json(NINEC_API % (dest, media) + "?" + query)
        best = None
        for item in data.get("Items") or []:
            name = item.get("Name") or ""
            packages = item.get("ContentPackages") or [{}]
            pkg = packages[0]
            if not item.get("Id") or not self.wanted(name, pkg.get("Duration")):
                continue
            try:
                posted = dt.datetime.fromisoformat(
                    str(pkg.get("ScheduleStartDateTime")).replace("Z", "+00:00")).astimezone()
            except ValueError:
                continue
            ep = Episode(str(item["Id"]), name, posted.date(),
                         "9c9media:%s:%s" % (dest, item["Id"]), posted)
            if best is None or ep.posted > best.posted:
                best = ep
        return best

    def too_old(self, date: dt.date, posted: Optional[dt.datetime], now: dt.datetime) -> bool:
        if self.max_age_hours is None:
            return False
        if posted is None:
            # Only the day is known: count from the end of it.
            posted = dt.datetime.combine(date, dt.time(23, 59)).astimezone()
        return now - posted > dt.timedelta(hours=float(self.max_age_hours))


def held_files(folder: Path) -> List[Held]:
    out = []
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return out
    for e in entries:
        m = FILE_RE.match(e.name)
        if m and os.path.splitext(e.name)[1].lower() in VIDEO_EXTENSIONS:
            try:
                date = dt.date.fromisoformat(m.group(1))
            except ValueError:
                continue
            out.append(Held(Path(e.path), date, int(m.group(2)), m.group(3)))
    return sorted(out, key=lambda h: (h.date, h.slot))


def remove(path: Path, why: str) -> None:
    try:
        path.unlink()
        log.info("Removed %s (%s)", path.name, why)
    except OSError as e:
        log.warning("Could not remove %s: %s", path, e)


def update(news: dict, runner: Runner, now: Optional[dt.datetime] = None) -> List[str]:
    """One pass over every source. Returns the errors (empty if all went well)."""
    now = now or dt.datetime.now().astimezone()
    folder = Path(news["channel_dir"]).expanduser()
    incoming = folder.parent / ".incoming"
    sources = [Source(i, s) for i, s in enumerate(news.get("sources") or [], 1)]
    folder.mkdir(parents=True, exist_ok=True)
    # Anything left in incoming is from a download that was cut short.
    shutil.rmtree(incoming, ignore_errors=True)
    incoming.mkdir(parents=True, exist_ok=True)
    errors = []

    for src in sources:
        try:
            ep = src.latest(runner, now)
        except SourceError as e:
            errors.append("%s: %s" % (src.name, e))
            log.warning("%s: %s", src.name, e)
            continue
        mine = [h for h in held_files(folder) if h.slot == src.slot]
        if ep is None:
            log.info("%s: no newscast found", src.name)
            continue
        if src.too_old(ep.date, ep.posted, now):
            log.info("%s: newest is %s, too old", src.name, ep.date)
            continue
        if any(h.id == ep.id for h in mine):
            log.info("%s: already have %s", src.name, ep.title)
            continue
        if any(h.date > ep.date for h in mine):
            log.info("%s: have a newer one than %s", src.name, ep.title)
            continue
        name = "%s %d %s [%s].mp4" % (ep.date.isoformat(), src.slot, src.name, ep.id)
        log.info("%s: downloading %s", src.name, ep.title)
        try:
            runner.download(ep.url, incoming / name, src.format)
        except SourceError as e:
            errors.append("%s: %s" % (src.name, e))
            log.warning("%s: %s", src.name, e)
            continue
        os.replace(incoming / name, folder / name)
        log.info("%s: added %s", src.name, name)
        for h in mine:
            remove(h.path, "replaced")

    # Drop newscasts that are too old, or whose source is gone, but never
    # the last one: old news beats a channel that won't play.
    by_slot = {s.slot: s for s in sources}
    for h in held_files(folder):
        src = by_slot.get(h.slot)
        why = "no such source" if src is None else (
            "too old" if src.too_old(h.date, None, now) else None)
        if why and len(held_files(folder)) > 1:
            remove(h.path, why)
    shutil.rmtree(incoming, ignore_errors=True)
    return errors


def record_result(state_path: Path, errors: List[str], news: dict,
                  notify: Callable[[str, str], None]) -> None:
    """Count failed runs in a row, and send one notification when there have
    been notify_after of them (if a notify_url is set)."""
    state = read_json(state_path) or {}
    if errors:
        state["failures"] = int(state.get("failures", 0)) + 1
        state["last_error"] = errors[-1]
    else:
        state.update(failures=0, last_error=None, notified=False)
        state["last_success"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    after = int(news.get("notify_after", 6))
    url = news.get("notify_url")
    if url and state["failures"] >= after and not state.get("notified"):
        msg = ("The news channel has failed %d times in a row. Last error: %s"
               % (state["failures"], state["last_error"]))
        try:
            notify(url, msg)
            state["notified"] = True
        except OSError as e:
            log.warning("Could not send notification: %s", e)
    write_json_atomic(state_path, state)


def post_notification(url: str, message: str) -> None:
    """A plain-text POST, as ntfy.sh and many webhooks take."""
    req = urllib.request.Request(url, data=message.encode(), method="POST",
                                 headers={"User-Agent": USER_AGENT, "Title": "clicker"})
    with urllib.request.urlopen(req, timeout=30):
        pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="clicker.news", description="Fetch the latest newscasts.")
    ap.add_argument("--config", required=True, help="the clicker JSON config file")
    ap.add_argument("--yt-dlp", default="yt-dlp", dest="ytdlp")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s")
    try:
        cfg = load_config(args.config)
        news = cfg.news
        if not news.get("channel_dir") or not news.get("sources"):
            log.info("No news channel set up (\"news\" in %s)", args.config)
            return 0
        for i, spec in enumerate(news["sources"], 1):
            Source(i, spec)          # check every source before fetching any
    except (OSError, ValueError, TypeError, re.error) as e:
        log.error("Bad config: %s", e)
        return 2
    errors = update(news, Runner(args.ytdlp))
    if cfg.state_path is not None:
        record_result(cfg.state_path / "news.json", errors, news, post_notification)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
