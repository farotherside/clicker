"""The test pattern shown while a channel can't play, made with ffmpeg at startup.

Colour bars (the standard SMPTE HD pattern) with a steady 1 kHz tone, as a TV
station shows when it's off the air. It says "nothing's wrong with the TV,
this channel just isn't on", and the tone tells someone in the next room too.

The tone is about half as loud as programmes: 10 dB below the level that
volume levelling brings them to. The clip is two seconds long and loops; two
seconds of 1 kHz is a whole number of cycles, so the loop is seamless.
"""

import logging
import subprocess
from typing import List

log = logging.getLogger(__name__)

SECONDS = 2
WIDTH, HEIGHT = 1280, 720
TONE_HZ = 1000
# Programmes are levelled to -20 LUFS (DEFAULT_AUDIO_FILTER). A steady 1 kHz
# tone in both channels measures about as many LUFS as its peak in dBFS.
TONE_LUFS = -30.0


def ffmpeg_command(ffmpeg: str, out_path: str, tone: bool = True) -> List[str]:
    amp = round(10 ** (TONE_LUFS / 20), 5) if tone else 0
    wave = "%s*sin(2*PI*%d*t)" % (amp, TONE_HZ)
    return [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "smptehdbars=s=%dx%d:r=10:d=%d" % (WIDTH, HEIGHT, SECONDS),
        "-f", "lavfi", "-i", "aevalsrc=%s|%s:s=48000:d=%d" % (wave, wave, SECONDS),
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "ultrafast", "-tune", "stillimage", "-g", "10",
        "-pix_fmt", "yuv420p",
        # PCM, so the loop has no gap or click.
        "-c:a", "pcm_s16le",
        out_path,
    ]


def make_test_pattern(out_path: str, ffmpeg: str = "ffmpeg", tone: bool = True) -> bool:
    """Write the test pattern clip (Matroska) to out_path. False if it couldn't be made."""
    try:
        r = subprocess.run(ffmpeg_command(ffmpeg, out_path, tone),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("Can't make the test pattern (%s); standing by on black instead", e)
        return False
    if r.returncode != 0:
        log.warning("Can't make the test pattern: %s", r.stderr.strip() or r.returncode)
        return False
    return True
