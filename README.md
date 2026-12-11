# Go Bag Command

**A keyboard-driven, old-school DOS-style home screen for a ham radio go-bag laptop.**
By [Hamer Radio Labs](https://github.com/BubsGarage) / Bub's Garage. Free and open source (GPL-3.0-or-later).

Go Bag Command puts the tools you want in the field on one screen with tabs along the bottom:
aircraft and APRS maps, APRS and packet through Direwolf (or a Bluetooth radio such as the BTECH UV-Pro, experimental), Winlink, FT8, FT4, PSK31, PSK63, RTTY, WSPR (receive) and CW stations, an SDR receiver,
satellite passes and weather-satellite recording, NOAA weather alerts, a logbook with Field Day support,
"Can I Transmit Here?" (US license privileges), a repeater finder and trip planner that writes CHIRP files,
battery and solar calculators, backups and more. Every screen is driven from the keyboard.

## Screenshots

![The main menu](docs/screenshots/main-menu.png)

| | |
|---|---|
| ![Can I Transmit Here?](docs/screenshots/can-i-transmit-here.png) | ![Battery and solar planner](docs/screenshots/battery-solar-calc.png) |
| *Can I Transmit Here?: type a frequency, get a yes or no for your license class* | *Battery & Solar Calc: how long your go bag lasts* |
| ![Digital modes info](docs/screenshots/digital-modes-info.png) | |
| *Digital Modes Info: the usual FT8, FT4, PSK31 and WSPR spots on each band* | |

### Color themes

Pick one from SYSTEM > Change Colors (Y then 1): classic green, blue, purple, green-blue-purple, amber monitor, burnt orange glow, night-vision red, hunter orange and green, synthwave, Miami Vice, Tron, Game Boy, vaporwave and Commodore 64.

![Color themes](docs/screenshots/color-themes.png)

*Screenshots show the smooth HRL logos as drawn in the Kitty terminal (the default on PCs), with a placeholder call sign and location. The main set uses the "burnt orange glow" theme. In a plain terminal the logos fall back to a simpler blocky version.*

> **United States only (for now).** The band plan, license privileges, repeater data and weather alerts are for the USA.

## What you need

| You have | You get |
|---|---|
| Any Debian/Ubuntu-based Linux laptop (Ubuntu, Linux Mint, Linux Lite, Pop!_OS...) | Logbook, Can I Transmit Here?, repeater lists, trip planner, power calculators, digital modes info, Q codes, Field Day info, backups |
| An RTL-SDR receiver | SDR receiver, aircraft tracking, weather alerts, SDR packet monitor, satellite recordings |
| A USB GPS receiver | Live position, clock, satellite pass times (otherwise you type your home location) |
| A radio and a sound/PTT interface such as a Digirig | APRS, packet, Winlink over radio, FT8, FT4, PSK31, RTTY, CW, Fldigi |
| A radio with a Bluetooth TNC, such as the BTECH UV-Pro (experimental) | APRS and packet with no cable: see **Bluetooth radios** below (RADIO > Radio Connection) |
| A hardware KISS TNC on a serial or USB-serial port, such as a Kantronics KPC-3 or KPC-9612 (experimental) | APRS, packet, Winlink over radio with no sound card: RADIO > Radio Connection > Serial TNC, press **L**, then **H** for help |

Many features need the SDR and the GPS receiver. The rest of the program works without them.

## Install

1. Download `gobag-public-setup.sh` and `gobag-public-setup.sh.sha256` from the project's Releases page.
2. Check the download:  `sha256sum -c gobag-public-setup.sh.sha256`
3. See what it would do (changes nothing):  `bash gobag-public-setup.sh --dry-run`
4. Install:  `bash gobag-public-setup.sh`

The installer asks for your password once. It uses it only to install programs with apt, add you to the `dialout`, `plugdev` and
`audio` groups (USB radios, GPS, cables), and add three small `/etc/sudoers.d/` files so the app can switch the aircraft tracker,
the GPS service and Pat on and off. It says so before it starts. The download is large (1 GB or more, mostly the radio programs).
Options: `--minimal` (core only), `--yes` (no questions), `boot` (also start at login), `--uninstall`, `--purge`.

It installs: Python, tmux, Kitty, rtl-sdr, multimon-ng, gpsd, Direwolf, Fldigi, WSJT-X, Kiwix tools, CHIRP, Pat, the CW engine, and US map data (Natural Earth, about 30 MB)
and the FT8 encoder. It offers (default yes: press Enter to accept, or type n to skip): the aircraft tracker (readsb), SatDump, and the extra digital-mode programs JS8Call, FreeDV and QSSTV.

## First run

The Setup Wizard asks for your call sign, license class, home location, NOAA weather channel, and a username and password for the lock
screen. Then use **RADIO > Radio Connection** to connect your radio (for a sound card cable it writes the Direwolf files), and **NETWORK > Hotspot Name & Password** to make your Wi-Fi hotspot.
**FIELD OPS > Backup Setup** chooses where and when backups go. **SYSTEM > Instructions** explains every screen.

Nothing transmits by itself. APRS beaconing and the iGate are off until you turn them on. Forgot your password?
`python3 ~/gobag/gobag.py --reset-password`.

## Status: what has and hasn't been tested

Go Bag Command is a new project by one person, released as it stands. In the interest of being straight with you:

**Tested.** A clean install on a fresh Ubuntu 26.04 system (including running the installer a second time), and every screen opening without errors. The digital-mode engines (FT8/FT4 timing, PSK31/PSK63/RTTY, WSPR) were checked with recorded and simulated audio, and the repeater and place lookups with the real US Census data.

**Not tested, so treat as experimental.**
- Anything on the air. The author has not been able to transmit or receive with these features on a real radio: FT4, PSK31/PSK63/RTTY, WSPR receive, and the push-to-talk and audio handling with a Digirig or similar interface. They should work, but they have not been proven.
- Bluetooth radios. The Bluetooth radio support (below) was written from the published specs and tested only against a simulated radio. It has not been tried on a real UV-Pro or any other radio yet.
- Raspberry Pi. It has never been run on a Pi. As far as we can tell it should work.
- Linux systems other than Ubuntu 26.04.

If something doesn't work, that is useful to know. Please send the install log (`~/gobag/gobag-install.log`) or a description to the contact address below. Never rely on this program as your only means of emergency communication.

## Bluetooth radios (experimental)

APRS Mode and Packet Mode can use a radio's built-in Bluetooth TNC instead of a sound card and cable. Go Bag Command connects to the radio over Bluetooth and then offers the same local ports Direwolf does, so the APRS map, APRS Messages, the packet monitor and the Packet Terminal work as they always do. A Bluetooth TNC only passes raw packets, so Go Bag Command also does the packet-connection (AX.25 connected mode) work that Direwolf normally does.

1. On a BTECH UV-Pro: Menu > General Settings > KISS TNC > ON (recent firmware, 0.7.11 or newer; while it is on, BTECH's phone app can't connect).
2. In Go Bag Command open RADIO > Bluetooth Radio. Press **S** to scan, **P** to pair, **Enter** to choose the radio, **M** to switch the radio link to Bluetooth, **T** to test.
3. Start APRS Mode or Packet Mode from the menu as usual. Set the frequency on the radio itself.
4. For Winlink over the radio, start Pat from the menu: Go Bag Command points it at the radio for you.

It should also work with other Bluetooth serial KISS TNCs (Mobilinkd TNC3/TNC4, Kenwood TH-D74/D75 in KISS mode) and Bluetooth LE KISS TNCs (press **K**; needs the `python3-bleak` package). **None of these have been tried.** If you try it, please tell us what happened: contact@bubs-garage.com

## Raspberry Pi

Go Bag Command also installs on a Raspberry Pi. Use a **Pi 4 or Pi 5 with 4 GB or more** and **Raspberry Pi OS (64-bit)** with the desktop (choose it in Raspberry Pi Imager). The 32-bit system and older Pis are not supported; the installer says so and stops rather than half-installing.

Run the same installer. It detects the Pi and makes two small changes: Go Bag Command opens in the plain terminal (the smooth-logo terminal needs graphics support that a Pi may not have; a "Go Bag Command (smooth logos)" entry in the applications menu lets you try it), and it warns if memory is low.

This edition was written for the Pi but has not yet been tested on real Pi hardware. Some optional extras (SatDump, Meshy, Mesh Client) may have no package for the Pi and are skipped with a note. If something does not work, send the install log (`~/gobag/gobag-install.log`) to the contact address below.

## Equipment I used

This is the hardware I developed and tested with. Other GPS receivers and RTL-SDR-compatible dongles should work too, but these are the ones I know.

- GPS receiver: [Amazon link](https://www.amazon.com/dp/B073P3Y48Q)
- SDR: [Amazon link](https://www.amazon.com/dp/B00VZ1AWQA)

These are plain links, not affiliate links.

## Update and remove

**SYSTEM > Update Go Bag Command** checks for a new version and, if there is one, downloads it, checks its checksum and runs the
installer in its own window (your settings and logbook are kept). Go Bag Command also checks once a day at start-up and shows a note
when an update is out; **SYSTEM > Daily Update Check** turns that off. You can still update by hand: download the new installer and
run it again. To get an email for each release, click **Watch > Custom > Releases** on GitHub. `bash gobag-public-setup.sh --uninstall` removes the program and
keeps your logbook; `--purge` removes everything.

## Safety and legal

Go Bag Command does not replace 911, official warnings or a real emergency plan. Transmitting needs an amateur radio license and you
are responsible for following your license and local law; the privileges screen is a guide, not legal advice. Data from public
services can be out of date. The software comes with **no warranty** (see LICENSE).

## License

GNU General Public License, version 3 or (at your option) any later version. See `LICENSE`.
The **Hamer Radio Labs / HRL name, logos and badge** are the property of Bub's Garage and are **not** covered by that license.
Third-party programs and data services are listed in `THIRD-PARTY-NOTICES.md`.

## Contact

contact@bubs-garage.com   ·   github.com/BubsGarage
