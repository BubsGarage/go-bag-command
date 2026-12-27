# Go Bag Command for Mac (beta)

The same Go Bag Command, on a MacBook. It is built from the same `gobag.py` as the Linux edition, with a Mac layer underneath.

**Beta: please read this first.** The installer has been run on one Intel MacBook (macOS 15). Until the notes here say otherwise,
treat everything that touches a radio, a sound card, a GPS or an SDR on a Mac as unproven. Never rely on it as your only means of emergency communication.

## What you need

- macOS 13 or newer, Intel or Apple Silicon. (kitty, the terminal with the smooth logos, needs macOS 14 or newer. On 13 it opens in Terminal.)
- About 6 GB of free space, the internet, and 30 minutes or more for the first install.

## Install

```
cd ~/Downloads
shasum -a 256 -c gobag-mac-setup.sh.sha256
bash gobag-mac-setup.sh --dry-run     # shows what it would do, changes nothing
bash gobag-mac-setup.sh
```

It uses **MacPorts**, not Homebrew, because Homebrew no longer supports Intel Macs. It asks for your password to install MacPorts, WSJT-X and Pat.
The WSJT-X and Pat projects don't sign their Mac packages, so the installer checks those downloads against GitHub's checksums instead.
The rest goes in `~/gobag`, and "Go Bag Command" goes in the Applications folder inside your home folder with a shortcut on the Desktop.

The first time you use sound or Bluetooth, macOS asks whether **kitty** may use the microphone and Bluetooth. Say yes: the "microphone" is your
radio's receive audio. If you said no by mistake, change it in System Settings > Privacy & Security.

## What's different from Linux

| Feature | On a Mac |
|---|---|
| Digirig, sound cards, serial TNC, CW keying | Supported. Serial ports are called `/dev/cu.usbserial-...` |
| Bluetooth radios (BTECH UV-Pro) for APRS, packet, Winlink and programming | Supported. There is no separate Pair step: macOS asks you to pair the first time it connects |
| Bluetooth Radio Audio (CW with no cable) | **Not available.** It uses a kind of Bluetooth connection Python can't open on a Mac |
| GPS | u-blox receivers are found by themselves. For any other: `~/gobag/gobag gps`, then `~/gobag/gobag gps /dev/cu.NAME` |
| Aircraft tracker | Supported (readsb, built by the installer) |
| Hotspot | macOS doesn't let programs switch it on. NETWORK > Hotspot opens the Internet Sharing page |
| Remote Access | Shows whether the Mac's Screen Sharing is on |
| SatDump, JS8Call, FreeDV, Mesh Client | The installer offers each one (press Enter for yes). On Intel, JS8Call stays at 3.0.3, the last version made for Intel Macs, and needs macOS 14 |
| Sentry Scanner | Supported. Wi-Fi names need Location permission: System Settings > Privacy & Security > Location Services, then switch on Python and kitty. Bluetooth devices show an ID made up by macOS instead of their address, only those that send a name count in a baseline, and macOS may hide some trackers |
| Meshy | Linux only. The official MeshCore app takes its place in the menu, and the installer offers it. If it has no version for your Mac's processor, the installer says so; https://app.meshcore.nz in Chrome does the same job |
| QSSTV | No Mac version, so it is not in the menu |
| Minimize (M) | Hides the window. Open Go Bag Command again to bring it back |
| Tabs | Shift+Left/Right, Option+1 to 9, or click |
| F keys | Hold **fn**, or turn on "Use F1, F2, etc. keys as standard function keys" in System Settings > Keyboard |

## If something doesn't work

Run `~/gobag/gobag doctor` and send what it prints, with `~/gobag-install.log`, to contact@bubs-garage.com.

- **No sound or Bluetooth after closing the window and opening it again:** press Q in the menu to quit completely, then open it again.
- **Forgot your password:** `~/gobag/gobag --reset-password`
- **Update:** SYSTEM > Update Go Bag Command, or run the newest installer again. **Remove:** `bash gobag-mac-setup.sh --uninstall`

## Building it

`python3 mac/build_mac.py` makes `gobag-mac-setup.sh` from `gobag.py`, `radio_ble.py`, `radio_audio.py` and the files in this folder. Run it after every
change to `gobag.py`. It stops with a message if something it needs to change in `gobag.py` has moved. `python3 mac/test_mac.py` runs the checks.

## License

GNU General Public License, version 3 or later, like the rest of Go Bag Command. The Hamer Radio Labs / HRL name, logos and badge are not covered by it.
