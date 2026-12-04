# Go Bag Command 5.61: release notes

A keyboard-driven home screen for a ham radio go-bag laptop, by Hamer Radio Labs, a Bub's Garage project. Free software, GPL-3.0-or-later, US only.

## Install
```
bash gobag-public-setup.sh
```
Check the file first with `sha256sum -c gobag-public-setup.sh.sha256`. The installer explains every step and what it needs your password for. Run it again any time to update; `--uninstall` removes it.

## New in 5.61
- **Update check.** SYSTEM > Update Go Bag Command checks GitHub for a newer version and, if you press Y, downloads it, checks its checksum and runs the installer in its own window. Your settings and logbook are kept.
- Once a day at start-up, a note tells you when a new version is out. SYSTEM > Daily Update Check turns that off. It only reads GitHub's public release list.
- From now on you won't need to download the installer by hand to update.

## What's in it
Logbook, Can I Transmit Here?, repeater finder (US-wide), maps, trip planner, power calculators, APRS and packet, Winlink (Pat), CW station, FT8 and FT4 station, PSK31/PSK63/RTTY station, WSPR receiver, launchers for Fldigi, WSJT-X, JS8Call, FreeDV and QSSTV, SDR tools, satellite passes, emergency screens, and built-in instructions.

## Honest status
Tested: a clean install on Ubuntu 26.04, a second run, and every screen opening. The digital-mode engines were tested with simulated audio.

Not tested: on-air use of FT4, PSK31/PSK63/RTTY and WSPR, push-to-talk with real interfaces, Raspberry Pi (never run on one; it should work), and Linux other than Ubuntu 26.04. They should work as far as we can tell, but they are unproven. Bug reports with the install log are welcome: contact@bubs-garage.com

## Known quirks
- The installer is large (1 GB or more of radio programs). The optional Meshy install downloads a lot from Flathub and is retried automatically if the connection drops.
- On a Raspberry Pi it opens in the plain terminal by default.
