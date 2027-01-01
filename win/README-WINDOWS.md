# Go Bag Command for Windows

The same Go Bag Command as on Linux, for 64-bit Windows 10 (version 2004 or newer) and Windows 11. It opens in its own copy of Windows Terminal,
with the tabs along the top.

This edition is new. The installer, screens, tabs and logos have been tested on Windows 10. Real radios, Bluetooth, SDR receivers and GPS have not been
tested on Windows yet. If something doesn't work, run the check-up below and send what it prints.

## Install

1. Download `GoBagCommand-Setup-<version>.exe` from the [latest release](https://github.com/BubsGarage/go-bag-command/releases/latest) and open it.
2. Windows may say "Windows protected your PC", because the program isn't signed. Check the download first (below), then choose **More info > Run anyway**.
3. Answer its questions, then open **Go Bag Command** from the Desktop.

The .exe only holds `gobag-windows-setup.ps1` and starts it. If you'd rather run that script yourself, download it instead, open PowerShell and run:

    powershell -ExecutionPolicy Bypass -File "$HOME\Downloads\gobag-windows-setup.ps1"

`-ExecutionPolicy Bypass` applies to this one run only: Windows otherwise refuses every downloaded script. Add `-DryRun` to see what it would do first.
Everything goes in `gobag` in your user folder. Windows asks for permission once, for the regular programs (WSJT-X, Fldigi and so on).

To check your download, run `Get-FileHash` on it in PowerShell: the result must match its `.sha256` file in the release.

## RTL-SDR driver (once)

Windows gives an RTL-SDR its TV driver. The SDR screens need WinUSB:

1. Plug in the RTL-SDR and open `gobag\apps\zadig\zadig.exe` in your user folder.
2. Options > List All Devices.
3. Pick **Bulk-In, Interface (Interface 0)** or **RTL2838UHIDIR**. Nothing else: replacing another device's driver stops that device.
4. Check that the box right of the green arrow says WinUSB, press **Replace Driver**, and wait.

## Radios

| What | On Windows |
|---|---|
| Digirig | Needs the Silicon Labs CP210x driver, which Windows Update usually installs. Its serial port is called COM5 or similar |
| BTECH UV-Pro and other Bluetooth radios | Close the phone app, put the radio in pairing mode, then BLUETOOTH > Bluetooth Radio Setup and press **C**. It finds, pairs and connects. **F** fixes a stale pairing |
| Sound | Settings > Privacy > Microphone: "Allow desktop apps to access your microphone" must be on, or the radio's sound is silent |

## GPS

u-blox receivers are found by themselves. For any other: `gobag\gobag gps`, then `gobag\gobag gps COM5`.

Windows sometimes turns a u-blox receiver into a "location sensor" without a COM port. To change it: Device Manager > Sensors > u-blox > Update driver >
Browse my computer > Let me pick > **USB Serial Device**.

## What's different from Linux

| Feature | On Windows |
|---|---|
| Tabs | Shift+Left/Right, Alt+1 to 9, or click. Don't drag tabs into another order, or the menu can open the wrong one |
| Weather balloons off the air | The decoders are included; the installer asks (default yes). Not yet tested on Windows with a real RTL-SDR |
| Aircraft tracker | Built in (uses rtl_adsb). It hears somewhat fewer aircraft than readsb on Linux |
| Weather Alerts | Built-in decoder for the alert tones |
| Hotspot, Remote Access | Open Windows' own Mobile hotspot and Remote Desktop pages |
| Auto Lock | Counts any keyboard or mouse use on the computer, not only in Go Bag Command |
| Clock check for FT8 | Compares with internet time. Offline it says "not synced" |
| Sentry Scanner | Supported. Newer versions of Windows show Wi-Fi networks only with Location turned on (Settings > Privacy) |
| Bluetooth Radio Audio (CW with no cable) | **Not available** |
| Meshy | The official MeshCore app takes its place |
| QSSTV | Not made for Windows, so it is not in the menu |

## If something doesn't work

In PowerShell: `~\gobag\gobag doctor`. Send what it prints, with `gobag-install.log` from your user folder, to contact@bubs-garage.com.

- **Forgot your password:** `~\gobag\gobag --reset-password`
- **Update:** SYSTEM > Update Go Bag Command, or run the newest installer again.
- **Remove:** `powershell -ExecutionPolicy Bypass -File gobag-windows-setup.ps1 -Uninstall` (keeps your logbook and settings; `-Purge` removes those too)

## Building it

`python3 win/build_win.py` makes `gobag-windows-setup.ps1`, and the .exe if NSIS is installed (`sudo apt install nsis`), from `gobag.py`, `radio_ble.py`, `radio_audio.py`, `mac/macaudio.py` and the files in this folder.
Run it after every change to `gobag.py`. It stops with a message if something it needs to change in `gobag.py` has moved. `python3 win/test_win.py` runs the checks.
