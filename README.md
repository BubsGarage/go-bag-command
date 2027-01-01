# Go Bag Command

**A keyboard-driven, old-school DOS-style home screen for a ham radio go-bag laptop.**
By [Hamer Radio Labs](https://github.com/BubsGarage) / Bub's Garage. Free and open source (GPL-3.0-or-later).

Go Bag Command puts the tools you want in the field on one screen with tabs along the bottom:
aircraft and APRS maps, APRS and packet through Direwolf (or a Bluetooth radio such as the BTECH UV-Pro), Winlink, FT8, FT4, PSK31, PSK63, RTTY, WSPR (receive) and CW stations, an SDR receiver,
satellite passes and weather-satellite recording, weather balloon tracking (from the internet or off the air), NOAA weather alerts, a scanner for the Wi-Fi and Bluetooth devices around you (Sentry Scanner), a logbook with Field Day support,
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
| A Linux laptop (Ubuntu, Linux Mint, Linux Lite, Pop!_OS...), a Raspberry Pi 4/5, a Mac or a Windows PC | Logbook, Can I Transmit Here?, repeater lists, trip planner, power calculators, digital modes info, Q codes, Field Day info, backups |
| An RTL-SDR receiver | SDR receiver, aircraft tracking, weather balloons off the air, weather alerts, SDR packet monitor, satellite recordings |
| A USB GPS receiver | Live position, clock, satellite pass times (otherwise you type your home location) |
| A radio and a sound/PTT interface such as a Digirig | APRS, packet, Winlink over radio, FT8, FT4, PSK31, RTTY, CW, Fldigi |
| A radio with a Bluetooth TNC, such as the BTECH UV-Pro | APRS, packet, Winlink and radio programming with no cable: see **Bluetooth radios** below (BLUETOOTH > Bluetooth Radio Setup) |
| A hardware KISS TNC on a serial or USB-serial port, such as a Kantronics KPC-3 or KPC-9612 (experimental) | APRS, packet, Winlink over radio with no sound card: RADIO > Radio Connection > Serial TNC, press **L**, then **H** for help |

Many features need the SDR and the GPS receiver. The rest of the program works without them.

## Install

Go Bag Command runs on Linux, the Raspberry Pi, Mac and Windows. Download the file for your computer from the
[latest release](https://github.com/BubsGarage/go-bag-command/releases/latest) (under **Assets**), then follow the steps for it below.

| Your computer | Download | Steps |
|---|---|---|
| Linux (Ubuntu, Linux Mint, Linux Lite, Pop!_OS or another Debian/Ubuntu-based system) or a Raspberry Pi 4/5 | `gobag-public-setup.sh` and `gobag-public-setup.sh.sha256` | [Linux](#linux) |
| Mac with macOS 13 or newer (Intel or Apple Silicon) | `gobag-mac-setup.sh` and `gobag-mac-setup.sh.sha256` | [Mac](#mac) |
| PC with 64-bit Windows 10 (version 2004 or newer) or Windows 11 | `GoBagCommand-Setup-<version>.exe` | [Windows](#windows) |

The other files in a release are checksums, the PowerShell script inside the Windows .exe (`gobag-windows-setup.ps1`) and the source code. You don't need them to install.

### Linux

1. Download `gobag-public-setup.sh` and `gobag-public-setup.sh.sha256` from the [latest release](https://github.com/BubsGarage/go-bag-command/releases/latest).
2. Check the download:  `sha256sum -c gobag-public-setup.sh.sha256`
3. See what it would do (changes nothing):  `bash gobag-public-setup.sh --dry-run`
4. Install:  `bash gobag-public-setup.sh`

The installer asks for your password once. It uses it only to install programs with apt, add you to the `dialout`, `plugdev` and
`audio` groups (USB radios, GPS, cables), and add three small `/etc/sudoers.d/` files so the app can switch the aircraft tracker,
the GPS service and Pat on and off. It says so before it starts. The download is large (1 GB or more, mostly the radio programs).
Options: `--minimal` (core only), `--yes` (no questions), `boot` (also start at login), `--uninstall`, `--purge`.

It installs: Python, tmux, Kitty, rtl-sdr, multimon-ng, gpsd, Direwolf, Fldigi, WSJT-X, Kiwix tools, CHIRP, Pat, the CW engine, and US map data (Natural Earth, about 30 MB)
and the FT8 encoder. It offers (default yes: press Enter to accept, or type n to skip): the aircraft tracker (readsb), the weather balloon decoder (RS), SatDump, and the extra digital-mode programs JS8Call, FreeDV and QSSTV.

### Mac

1. Download `gobag-mac-setup.sh` and `gobag-mac-setup.sh.sha256` from the [latest release](https://github.com/BubsGarage/go-bag-command/releases/latest) into your Downloads folder.
2. Open Terminal (Applications > Utilities) and go there:  `cd ~/Downloads`
3. Check the download:  `shasum -a 256 -c gobag-mac-setup.sh.sha256`  (it should say OK)
4. See what it would do (changes nothing):  `bash gobag-mac-setup.sh --dry-run`
5. Install:  `bash gobag-mac-setup.sh`

It uses MacPorts and asks for your password to install MacPorts, WSJT-X and Pat. Allow about 6 GB and 30 minutes or more the first time.
Then open **Go Bag Command** from the Desktop or the Applications folder in your home folder. When macOS asks whether **kitty** may use the
microphone and Bluetooth, say yes: the "microphone" is your radio's receive audio.
[What works, what is different and how to build it](mac/README-MAC.md).

### Windows

1. Download `GoBagCommand-Setup-<version>.exe` from the [latest release](https://github.com/BubsGarage/go-bag-command/releases/latest).
2. Open it. If Windows says "Windows protected your PC", that's because the program isn't signed: choose **More info > Run anyway**.
   To check the download first, run `Get-FileHash` on it in PowerShell and compare the result with its `.sha256` file from the release.
3. Answer its questions, then open **Go Bag Command** from the Desktop.

Windows asks for permission once, for the radio programs (WSJT-X, Fldigi and others). If you use your radio's sound, turn on
Settings > Privacy > Microphone > "Allow desktop apps to access your microphone". An RTL-SDR needs a one-time driver change with Zadig.
[What works, what is different and how to build it](win/README-WINDOWS.md).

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
- Bluetooth radio audio for CW Station (new in 5.75, see Bluetooth radios below). It is built from the same audio channel PocketHF uses and was checked against a simulated radio, but not yet on a real radio. (APRS, Packet and the programmer over Bluetooth have been used on a real BTECH UV-Pro.)
- Raspberry Pi. It has never been run on a Pi. As far as we can tell it should work.
- Linux systems other than Ubuntu 26.04.

If something doesn't work, that is useful to know. Please send the install log (`~/gobag/gobag-install.log`) or a description to the contact address below. Never rely on this program as your only means of emergency communication.

## Bluetooth radios

Go Bag Command makes ONE Bluetooth connection to your radio and everything shares it: the Bluetooth Radio Programmer, APRS Mode, Packet Mode, Packet Terminal, Winlink (Pat) and the APRS Map. It offers the same local ports Direwolf does, so those programs need no changes, and they use whichever radio is connected (Bluetooth or a DigiRig / cable).

1. On a BTECH UV-Pro: Menu > General Settings > KISS TNC > ON (firmware 0.7.11 or newer). While a computer holds the connection, BTECH's phone app can't connect.
2. In Go Bag Command open BLUETOOTH > Bluetooth Radio Setup (start here). Close the phone app, put the radio in Bluetooth pairing mode and press **C**. It finds the radio, pairs with it and connects. Next time just press **C**; pairing mode is only needed once. The status box shows when radio commands and the KISS TNC are ready.
3. Use the Bluetooth Radio Programmer, APRS Mode, Packet Mode or Winlink from the menu as usual. Set the frequency on the radio itself.
4. Press **D** in Bluetooth Radio Setup to let go of the radio (for the phone app or another computer).

**Won't connect?** Put the radio in pairing mode and press **F** (Fix pairing; not on a Mac). The computer forgets the radio, pairs it fresh and connects. Pair from this screen, not from the computer's own Bluetooth settings: "Connected" there is a different link and doesn't mean Go Bag Command has the radio. If the screen says Direwolf or another program is using a port, only one radio link can run at a time; it offers to stop Direwolf for you.

Built and tested on the BTECH UV-Pro. The Baofeng UV-5R / UV-5G Mini can be programmed but can't share its connection. Other Bluetooth KISS radios may work for APRS and packet; if you try one, please tell us what happened.

### CW Station over Bluetooth

BLUETOOTH > Bluetooth Radio Audio carries the radio's own audio channel to CW Station, so a BTECH UV-Pro can copy and send Morse with no cable and no VOX. Press **C** there, set the radio's squelch to 0 (it sends its receive audio only while the squelch is open), then open CW Station: it finds the radio's audio by itself and the top line says Bluetooth audio. Sending audio keys the radio and the end of the tone unkeys it. This uses the radio's Bluetooth by itself, so APRS Mode, Packet Mode, Winlink and the programmer pause while it runs. It needs the `pulseaudio-utils` package (the installer adds it; PipeWire works with it). Press **D** when you are done.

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
