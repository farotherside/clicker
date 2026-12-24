<p align="center">
  <img src="docs/logo.png" width="320"
       alt="clicker logo: an old-fashioned television showing colour bars, with a simple three-button remote in front of it">
</p>

**clicker turns a Raspberry Pi into a simple TV for someone living with
dementia.**

There are no menus, apps or sign-ins. There are just numbered channels, and a
remote with Channel Up and Channel Down. Each channel plays your choice of
shows, and **remembers where it was**. Flip away and back, and the show picks
up right where it left off.

## What it's like to use

- **Press Channel Up or Down.** There's a short burst of static, and the next
  channel is on. Something good is always playing.
- **Nothing new to learn.** The TV's own power, volume and mute buttons work as
  they always have.
- **It looks after itself.** It pauses when the TV is switched off and carries
  on when it's switched back on. Every show plays at the same comfortable
  volume. If something goes wrong, it restarts on its own, and never shows an
  error message.
- **Nothing on screen says what it's for.** It only ever shows a channel
  number and name.

## What you need

- A **Raspberry Pi 5** (2 GB is plenty), with its official power supply and a
  cooler.
- A **microSD card** for the system, and a **USB stick** for the shows (or put
  them on the card).
- A TV with an **HDMI** input.
- An **IR receiver** (a 3-pin part costing a few dollars) wired to the Pi, and
  a **programmable remote**.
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
   choose it in the settings menu.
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
- troubleshooting;
- how it works inside.

## License

[MIT](LICENSE).
