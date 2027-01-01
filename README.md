<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/logo-dark.svg">
    <img src="docs/media/logo.svg" width="300"
         alt="clicker logo: an old wooden television with rabbit-ear antennas showing colour bars, and a small remote sending a signal to it">
  </picture>
</p>

<h3 align="center">A simple TV for someone living with dementia</h3>

<p align="center">
  Numbered channels that remember where they left off, a remote with big buttons,<br>
  and nothing else to learn. It runs on a Raspberry Pi behind the TV.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2563EB" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/Raspberry%20Pi-5-C51A4A" alt="Runs on a Raspberry Pi 5">
  <img src="https://img.shields.io/badge/Python-3.9%2B-34D399" alt="Python 3.9 or newer">
  <img src="https://img.shields.io/badge/dependencies-none-FBBF24" alt="No Python dependencies">
</p>

<p align="center">
  <a href="#what-its-like-to-use">What it's like</a> ·
  <a href="#what-you-need">What you need</a> ·
  <a href="#getting-started">Getting started</a> ·
  <a href="#organising-your-shows">Organising shows</a> ·
  <a href="docs/guide.md">Full guide</a>
</p>

<br>

<p align="center">
  <a href="docs/media/clicker-in-action.mp4?raw=true">
    <img src="docs/media/clicker-in-action.webp" width="640"
         alt="A TV on a sideboard between family photos. Each press of the remote shows a flash of static, then the next channel, with its number and name in the corner: Shrinking, The Pitt, Hudson and Rex, Camp Snoopy, All Creatures Great and Small, ALF, M*A*S*H, the Muppets and more">
  </a>
</p>

## What it's like to use

<table>
  <tr>
    <td width="40%">
      <img src="docs/media/remote.jpg"
           alt="A slim black remote with only six buttons: a red power button, channel up and down, volume up and down, and mute">
    </td>
    <td>
      <b>Press Channel Up or Down.</b> There's a short burst of static, and the
      next channel is on. Something good is always playing.
      <br><br>
      <b>Every channel remembers where it was.</b> Flip away and back, and the
      show picks up right where it left off.
      <br><br>
      <b>Nothing new to learn.</b> The TV's own power, volume and mute work as
      they always have, on one simple remote.
    </td>
  </tr>
  <tr>
    <td>
      <b>It looks after itself.</b> It pauses when the TV is switched off and
      carries on when it's switched back on. Every show plays at the same
      comfortable volume. If something goes wrong, it restarts on its own,
      and it never shows an error message. A channel with nothing to play,
      say while the USB stick is out, shows colour bars and a soft tone,
      like an old TV station off the air, until it's back.
      <br><br>
      <b>Nothing on screen says what it's for.</b> There are no menus, apps or
      sign-ins. It only ever shows a channel number and name.
    </td>
    <td width="40%">
      <img src="docs/media/by-the-tv.jpg"
           alt="The remote lying on a woven runner in front of an LG TV, with the Raspberry Pi in its clear case tucked underneath">
    </td>
  </tr>
</table>

## What you need

<table>
  <tr>
    <td width="50%">
      <img src="docs/media/pi-and-receiver.jpg"
           alt="A Raspberry Pi 5 in a clear case with a fan, and a small IR receiver connected to its pins with three jumper wires">
    </td>
    <td width="50%">
      <img src="docs/media/parts.jpg"
           alt="A bundle of jumper wires and a bag of small three-pin IR receivers">
    </td>
  </tr>
</table>

- A **Raspberry Pi 5** (2 GB is plenty), with its official power supply and a
  cooler.
- A **microSD card** for the system, and a **USB stick** for the shows (or put
  them on the card).
- A TV with an **HDMI** input.
- An **IR receiver** (a 3-pin part costing a few dollars) and three **jumper
  wires** to connect it to the Pi.
- A **programmable remote**, like the six-button one above.
- Your shows, as video files.

The [full guide](docs/guide.md#hardware) has the exact parts and wiring.

## Getting started

1. **Install Raspberry Pi OS Lite (64-bit)** on the microSD card with
   Raspberry Pi Imager, and turn on SSH.
2. **Wire up the IR receiver and plug the Pi into the TV.** See
   [IR receiver wiring](docs/guide.md#ir-receiver-wiring).
3. **Install clicker from your computer.** Download this repository, then run:

   ```bash
   tools/deploy.sh pi@clicker.local --reboot
   ```

   The Pi restarts as a clicker box. From then on, it goes straight to the
   channels whenever it's turned on.
4. **Add your shows.** Put them on a USB stick (see
   [Organising your shows](#organising-your-shows)) and plug it in. Then
   choose it in the [settings menu](#the-settings-menu).
5. **Set up the remote.** See [The remote](docs/guide.md#the-remote).

## Organising your shows

Make a folder for each channel, named with its number. You can add a name
after a dash. Put videos straight in, or arrange series into show and season
folders:

```
Channel 1 - Films/
    The Sound of Music.mp4
    Singin' in the Rain.mkv
Channel 2 - Comedy/
    M.A.S.H/
        Season 1/
            S01E01 - Pilot.mkv
            S01E02 - To Market, to Market.mkv
```

Episodes play in order and start again from the top when they run out. A show
can carry on across two USB sticks: give it the same channel number on both.

## The settings menu

Plug a USB keyboard into the Pi and press **C**. From the menu you can:
- choose which folders or USB sticks the channels come from;
- look for new shows;
- start a channel over from its first episode;
- turn volume levelling on or off;
- see the box's network address.

The remote can't open the menu, so it can't be changed by accident.

## Trying it on a computer

You can try clicker on a Mac first. It needs Python 3.9 or newer,
[mpv](https://mpv.io) and ffmpeg (`brew install mpv ffmpeg`).

```bash
tools/make-test-channels.sh        # make some test channels
python3 -m clicker --windowed      # ↑ and ↓ change the channel
```

## More

The **[full guide](docs/guide.md)** covers everything else:
- how channels and saved places work;
- every setting;
- the setup script;
- following the TV's power;
- a news channel that keeps itself up to date;
- live channels, from a broadcaster's free stream;
- the test pattern, for channels that can't play;
- troubleshooting;
- how it works inside.

## License

[MIT](LICENSE).
