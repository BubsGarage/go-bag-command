# Go Bag Command 5.71: release notes

A keyboard-driven home screen for a ham radio go-bag laptop, by Hamer Radio Labs, a Bub's Garage project. Free software, GPL-3.0-or-later, US only.

## Install
```
bash gobag-public-setup.sh
```
Check the file first with `sha256sum -c gobag-public-setup.sh.sha256`. On a Mac use `gobag-mac-setup.sh` (see [mac/README-MAC.md](mac/README-MAC.md)); on Windows download and open `GoBagCommand-Setup-<version>.exe` (see [win/README-WINDOWS.md](win/README-WINDOWS.md)). The installer explains every step and what it needs your password for. Run it again any time to update; `--uninstall` removes it.

## New in 5.79.1

- **New: Weather Balloons**, in AIR & MAPS. Shows weather balloons within 250 miles with distance, direction, height, speed and an estimated landing spot, as a list and on a map (press **M**).
- **From the internet:** live data from [SondeHub](https://sondehub.org) and its volunteer receivers (CC BY-SA 2.0).
- **Off grid:** press **S** and an RTL-SDR finds and decodes balloons directly, with no internet. It reads Vaisala RS41 and Graw DFM (the two kinds US weather stations launch), Meteomodem M10/M20, InterMet iMet-4 and iMet-54, LMS6 (400 MHz), Meisei iMS-100, MRZ, MTS01 and CF-06/GTH-3. It can't read RS92, iMet-1, C34/C50, Weathex, military or encrypted balloons, or anything on 1680 MHz.
- Receiving works on Linux, Mac and Windows. It needs the weather balloon decoder ([RS by rs1729](https://github.com/rs1729/RS), GPL-3.0), which the installer now offers.
- **Landing spots are estimates** and can be miles off.
- Tested with recorded and simulated balloon signals, not yet with a live balloon.

## New in 5.78.1

- **Fixed: on some computers a Bluetooth radio could never connect**, with an error ending in "attached to a different loop". It happened with some versions of the Bluetooth library (bleak 0.15 to 0.18).

## New in 5.78.0

- **Easier: Bluetooth radio setup is one key.** In BLUETOOTH > Bluetooth Radio Setup, put the radio in pairing mode and press **C**. It turns Bluetooth on if needed, finds the radio, pairs with it and connects.
- **New: F fixes the pairing.** For a radio that used to connect and now won't. This computer forgets the radio, finds it again, pairs it fresh and connects. (Linux and Windows; a Mac handles pairing itself.)
- **Fixed: "the radio didn't answer" when the radio wasn't the problem**, for example when Direwolf was already using the packet connection. The screen now names the real cause and offers to stop Direwolf for you.
- A connection that times out is tried again by itself.
- Nearby gadgets without a name are hidden from the list. Press V to see them.
- The new steps were tested against a simulated radio before release.

## New in 5.77.2

- **Fixed: FT4 reception.** WSJT-X's decoder puts a `+` in front of every FT4 message, and Go Bag Command kept it as part of the message, so FT4 CQs and replies to you were not recognized. FT8 was not affected.
- **New: a Mac edition** for macOS 13 or newer. See [mac/README-MAC.md](mac/README-MAC.md).
- **New: a Windows edition** for 64-bit Windows 10 (version 2004 or newer) and Windows 11. Download and open `GoBagCommand-Setup-5.77.2.exe`. Windows may say "Windows protected your PC" because it isn't signed: choose **More info > Run anyway**. Tested on Windows 10, but not yet with real radios, Bluetooth or an SDR. See [win/README-WINDOWS.md](win/README-WINDOWS.md).

## New in 5.77.1

- **Sentry Scanner is now grouped by category**, like the phone app. Each category has its own heading with a count. Your own devices (M) come first, then the safety categories (trackers, emergency vehicles, cameras, drones, fleet, hacking tools), then the rest A to Z, then Unknown. Press S to switch to strongest first, newest or by name.
- Every Wi-Fi network now lands in a category (Networks when nothing more specific matches). Only a Bluetooth device nothing recognizes is left under Unknown.

## New in 5.77.0

- **New: Sentry Scanner** (AIR & MAPS, last item). A receive-only scanner for the Wi-Fi networks and Bluetooth devices around you. It sorts them into categories (trackers, drones, cameras and plate readers, emergency vehicles, hacking tools, vehicles, smart home gear, ham radios and more) using 322 built-in rules, plus rules you add yourself.
- **Trackers and drones.** It recognizes AirTag, Google Find Hub and shared-format trackers that are away from their owner, reads common tire-pressure sensors, and decodes drone Remote ID over Bluetooth (ID, type, height, speed, heading, position and the pilot's position when sent). Trackers, drones and any categories you pick raise an alert with a beep and an alert log.
- **Baseline.** Learn what is normal at a place (Home, camp) and anything that was not there is marked NEW. Mark your own devices so they never alert. Save everything heard to a CSV file.
- It never connects to, or sends anything to, the devices it hears. It needs `python3-bleak` for Bluetooth and NetworkManager for Wi-Fi, which the installer already adds; it also adds `ieee-data` so Wi-Fi vendor names show. A normal Wi-Fi card sees access points only, not phones; see H on the screen for what it can and cannot do.
- Two new files are installed next to the program: `sentry_scanner.py` and `sentry_rules.json` (the uninstaller removes them).

## New in 5.76.0

- **Every line in the menu now has a short description.** Move to any item and a one-line note along the bottom says what it is for, the same way the Bluetooth items already did. A message such as "Wi-Fi on" still shows first for a few seconds, and an item that is not installed says so at the start of its note.
- **CW Station switches to the Bluetooth radio's audio by itself.** If BLUETOOTH > Bluetooth Radio Audio connects after CW Station is already open, CW Station moves over to the radio's audio within a second and says so, so the order you open them in no longer matters.
- On the public edition, the "radio is not set up yet" reminder moves up one line while an item note is showing, so you still see both.

## New in 5.75.2

- **Fixed: Bluetooth Radio Audio now connects to the BTECH UV-Pro.** Linux connects a paired radio as a headset by itself, and the radio then refuses its own audio channel to anyone else, which showed up as "Connection refused". The bridge now closes that headset link and tries again by itself. (Found on a real UV-Pro; thanks to the report.) If it is still refused, a phone app (PocketHF, PocketPacket, BTECH's) or another program is using the radio.

## New in 5.75.1

- **Fixed: Bluetooth Radio Audio crashed as soon as it started**, so it sat on "Starting the radio audio..." and never connected. That was a mistake in the new 5.75.0 code (not your radio or setup). It starts now, and if its background program ever stops right away the screen now says why instead of waiting. The bridge also creates its own status folder if it is missing.

## New in 5.75.0

- **CW Station over Bluetooth.** BLUETOOTH > Bluetooth Radio Audio carries the BTECH UV-Pro's own audio channel to CW Station: no cable and no VOX. Press **C**, set the radio's squelch to 0 (it only sends receive audio while the squelch is open), then open CW Station, which finds the radio's audio by itself. Sending audio keys the radio and the end of the tone unkeys it. It works the way PocketHF does, with the codec ported to Python and checked byte for byte against PocketHF's Java version (credit to HTCommander by Ylian Saint-Hilaire and benlink by Kyle Husmann, both Apache-2.0).
- It uses the radio's Bluetooth by itself, so APRS Mode, Packet Mode, Winlink and the programmer pause while it runs; starting any of them closes it. The screen shows the link, a receive level and a TRANSMIT line, and has a test tone (it transmits, so it asks first). A tone that gets stuck is cut off after 3 minutes.
- It makes two virtual sound devices while it runs and points only Go Bag Command at them, so your desktop sounds never go to the radio. It needs the `pulseaudio-utils` package, which the installer now adds.
- **New and not yet tried on a real radio.** It was tested against a simulated radio and sound system only. Please report what happens.
- The uninstaller now removes radio_ble.py and radio_audio.py, and the docs installed with the program no longer call Bluetooth experimental.

## New in 5.74.2

- **CW Station uses the newest CW engine.** The decoder and rig engine from Deric Knight's (KO6EJV) ZBM2 CW Tool moved from 3.5.9 to 3.8.1. Run the installer (or update from inside Go Bag Command) and it swaps the old engine files for the new ones; your CW settings and log are kept. You get better partner tracking in CHAT (a half-copied callsign no longer counts as a new station), the country from the callsign with no internet, and a log that takes the band and frequency from when the contact started and asks before logging twice.
- The new engine also has an RTL-SDR receiver mode and a no-cable microphone mode. They aren't in Go Bag Command's CW menu yet.
- The installer checks the new download against a fixed SHA-256 before using it, as before.

## New in 5.74.1

- **Bluetooth is no longer labeled experimental.** The shared Bluetooth connection works on the BTECH UV-Pro for the programmer, APRS, Packet and Winlink. The experimental notes are gone from the Bluetooth Radio Programmer, Bluetooth Radio Setup and the Bluetooth tab, and the README's Bluetooth section describes the new setup. Other Bluetooth radios may differ; the Baofeng Mini still connects directly for programming. Serial TNC and Mesh Client keep their experimental labels.

## New in 5.74.0

- **EXPERIMENTAL, REBUILT: one Bluetooth connection, shared by everything.** A small background program (the radio hub) holds the single Bluetooth LE link to your radio. The Bluetooth Radio Programmer, APRS Mode, Packet Mode, Packet Terminal, Winlink (Pat) and the APRS Map all use it, so you no longer disconnect one to use another. The BTECH UV-Pro carries both the programming commands and the KISS TNC on that one link; that has not been proven on a real radio yet, so please report what happens.
- **New BLUETOOTH menu section (key B).** Bluetooth Radio Setup is the place to start for every Bluetooth radio mode (scan, pair, choose, connect, disconnect, with a status box for radio commands and the KISS TNC). The Bluetooth Radio Programmer moved here from PLANNING.
- **APRS Mode, Packet Mode, Winlink and the APRS Map find the connected radio by themselves.** The menu lines say (Bluetooth) or (DigiRig). Bluetooth wins when it is connected, otherwise the DigiRig, sound card or serial TNC is used.
- **Radio Connection is now cable only** (sound card and serial TNC) and is renamed Radio Connection (Cable).
- The Baofeng UV-5R / UV-5G Mini cannot share its connection, so the programmer still connects to it directly.
- **Menu tidy-up:** CW Station and Digital Modes Info are in DIGITAL MODES, SDR Packet Monitor in SDR & MESH, Battery Monitor in FIELD OPS, Backup Now and Backup Setup in SYSTEM, CHIRP in RADIO. Some item numbers changed (Radio Connection is R then 7, Packet Terminal R then 4).

## New in 5.73.24

- **No more putting the radio in pairing mode for the Bluetooth Radio Programmer.** The cause was Linux's own Bluetooth reconnecting to your paired radio by itself and taking the radio's only connection, which blocks the programmer. Before every fresh connection the programmer now checks for that link and closes it (the same as `bluetoothctl disconnect <address>`), then connects. Nothing is unpaired or removed. The log (`~/.cache/gobag.log`) says when it did this.

## New in 5.73.23

- **No more Linux "authorize / trust this device" Bluetooth popup.** Go Bag Command marks your radio as trusted (the same as `bluetoothctl trust <address>`) when you choose it, after a good connection, and when the Packet / APRS bridge starts. It only sets the "trusted" flag: nothing is paired, removed or changed otherwise. A first-time pairing prompt can still appear once, because that is Linux asking you to confirm the pairing itself.

## New in 5.73.22

- **Same changes as 5.73.21, re-released under a fresh version number.** The Bluetooth Radio Programmer repairs a refused Bluetooth connection by itself (BleakDBusError, for example after a restart left an old half-open link to the radio) and shows the reason Bluetooth gave when it still can't connect.

## New in 5.73.21

- **The programmer repairs a refused Bluetooth connection by itself.** When Bluetooth refuses the connection (BleakDBusError, for example after a restart left an old half-open link to the radio), it disconnects the radio, switches the computer's Bluetooth off and on, looks for the radio again and connects. If Bluetooth still refuses, the screen shows the reason Bluetooth gave and what to try, instead of only the error's name.

## New in 5.73.20

- **Packet / APRS Mode and the Bluetooth Radio Programmer take turns with the radio** instead of blocking each other. Starting Packet or APRS Mode while the programmer is holding the radio asks the programmer to let go (a second or two). Using the programmer while Packet or APRS Mode is running asks you first ("Pause it while I program the radio"), pauses that mode, connects, and Packet / APRS resumes by itself about a minute after you stop programming. While paused it can't hear or send, so an APRS digipeater or iGate goes quiet. The Packet / APRS tab shows PAUSED while it waits, and resumes by itself if the programmer is closed.

## New in 5.73.19

- **One Esc hint, not two.** The Bluetooth Radio Programmer lists (backup saved, channels, push list, my repeaters) showed both "[Esc] back" and "[Esc] menu". Esc goes back one step there, so that is now the only Esc hint shown.

## New in 5.73.18

- **Backups cover every group.** Backup and restore > "Read the radio and save a backup now" now backs up every group when the radio has groups (the UV-Pro has 6), one backup file per group, named with your name plus the group (like `UV-PRO 2026-12-17 0937 G2 Repeaters`). It shows all the groups' channels in one scrolling list and puts the radio back on the group it was on.

## New in 5.73.17

- **Name your backups.** Backup and restore > "Read the radio and save a backup now" asks what to call the backup. The suggested name is the radio's name with the date and time (like `UV-PRO 2026-12-17 0937`); press Enter to keep it or type your own. The name becomes the file name, so it is easy to find in the restore list. Backups the program makes by itself (before a push or a restore) are still named automatically.

## New in 5.73.16

- **You can cancel the Bluetooth "please wait" screens.** Press Esc while it is connecting, looking for the radio, reading or writing. It stops at once, lets go of the radio and takes you back. If you cancel in the middle of writing channels, use Backup and restore to put the radio back.

## New in 5.73.15

- **Cleaner Bluetooth Radio Programmer menu.** Items are grouped under headings in the order you use them (radio, get repeaters, send, edit the radio, safety), numbered 1-8 so a number key jumps straight there, and the radio shows as a status line at the top. "Push list" and "Push the list to the radio" became one item, **Review and send to radio** (press P in it to send). **Groups** moved inside **Channels and groups**.
- **The radio stays connected between actions.** After the first connection, reads, pushes, group switches, backups and restores reuse the open link instead of reconnecting every time. It closes by itself after 10 minutes unused, when you pick Disconnect in item 1, or when you quit. If the radio turns off or goes out of range, the next action reconnects by itself. (The Baofeng Mini restarts after an upload, so it still connects fresh each time.)

## New in 5.73.14

- **Fixed for good: restoring a backup stopped one unused channel at a time** on junk left in the radio's unused slots (stray values like `rx 2.2938 -> 0.0000`). Restore now uses the radio's own rule: a channel whose receive frequency is not inside one of the radio's bands is not a real channel, so it is written as empty, and the radio saving such a slot as empty is accepted. Run the restore again: it continues where it stopped.

## New in 5.73.13

- **Fixed: restoring a backup could still stop at an unused channel holding a stray tiny frequency** (for example `CH 5: rx 0.0003 -> 0.0000`). Any receive frequency under 1 MHz is now treated as an empty channel (no radio uses one), and if the radio saves a channel as empty when the backup had only junk in it, that is accepted instead of stopping. Run the restore again: it continues where it stopped.

## New in 5.73.12

- **Fixed: restoring a backup could still stop at an unused channel that had leftover junk in it** (for example `CH 4: tx 4.7186 -> 0.0000`). The radio saves every empty channel as all zeros, so restore now writes every empty channel as all zeros, whatever was left in the backup. Run the restore again: it continues where it stopped.

## New in 5.73.11

- **Fixed: restoring a backup could stop at an unused channel** with `rx 1073.7418 -> 0.0000`. A never-used channel is stored in a backup as erased flash, but the radio saves a written one as plain empty, so the check after the write failed. Restore now writes empty channels as empty and skips channels that already match, which also makes it much faster. If a restore stopped part-way, run it again: it continues where it stopped.

## New in 5.73.10

- **Repeater Trip Planner: put the radio back when a trip is done.** When you mark a trip done (C), a menu offers to restore the radio to how it was before the trip, over Bluetooth (from the backup made just before the trip was written) or by opening the original file in CHIRP. "Not now" leaves the radio as it is.
- **Restoring over Bluetooth now switches a UV-Pro to the group the backup came from first**, since a backup holds one group.

## New in 5.73.9

- **Fixed: channels the radio has never used showed as garbled "locked" channels at 1073.7418 MHz.** They now show as (empty) and are used as free channels, so a push no longer skips them and leaves gaps.
- **Fixed: repeaters were written in the wrong order.** They are now written lowest channel first, in the same order as your list or trip (nearest mile first). Before, the write started after the last used channel and wrapped around.
- **Trip Planner: W (write to radio) now asks the group and the start channel** the same way the push list does.

## New in 5.73.8

- **Repeater Trip Planner: read a radio over Bluetooth.** The CHIRP file menu has a new choice, "Read it from the radio over Bluetooth (channels and groups)". It connects to your radio (UV-Pro, Baofeng Mini), reads the channels and, for radios with groups, every group, and builds the trip around what is already in the radio. A radio you haven't used before is backed up in full the first time (every group) under `~/gobag/radio-backups`, and a CHIRP CSV of what was read is saved under `~/gobag/radio-reads`. For a radio with groups you pick which group the trip is for. Experimental.

## New in 5.73.7

- **Bluetooth Radio Programmer: pick the starting channel from a list.** Pushing now shows the group's channels as a list, like the phone app. Move to the channel to start at and press Enter. Empty channels show as (empty), and the repeaters go into empty channels from the one you pick, so nothing already in the radio is overwritten. Press A to start after the last used channel. Picking a different group switches the radio to it first, so the list is that group's channels.

## New in 5.73.6

- **Bluetooth Radio Programmer: link to the Repeater Trip Planner.** The menu now opens the same Repeater Trip Planner that is under PLANNING. Plan a route there, then press W to write its repeaters to your radio over Bluetooth.

## New in 5.73.5

- **Bluetooth Radio Programmer: choose the starting channel when pushing.** After you pick the group, "Push the list to the radio" asks which channel number to start at, like the phone app. Only empty channels from that number up are used, so nothing already in the radio is overwritten. Leave it empty to start after your last used channel. If there isn't room for everything, it says how many didn't fit.

## New in 5.73.4

- **Bluetooth Radio Programmer: pick the group to work in.** "Channels in the radio" now asks which group you want (for radios with groups, like the UV-Pro), switches the radio to it, and shows that group's channels, like the phone app.
- **Clearer message when the radio can't be found.** After a second look it says so in plain words (Bluetooth on, phone app closed, radio awake) instead of retrying for a minute.

## New in 5.73.3

- **Bluetooth Radio Programmer: fixed "BleakDeviceNotFoundError: Device with address ... was not found".** Linux forgets a radio a few minutes after it was last seen, so writing after a pause failed. It now looks for the radio again (about 6 seconds) and reconnects by itself.

## New in 5.73.2

- **Update check: fixed "the server refused (error 403)".** GitHub limits how many anonymous checks one internet address can make per hour. When that happens, the check now reads the newest version from the normal releases page instead.

## New in 5.73.1

- **"Program Radio (Bluetooth)" is now called "Bluetooth Radio Programmer".**
- **Bluetooth Radio Programmer: Enter on a channel opens a menu.** In "Channels in the radio", press Enter on any line to use one of your saved repeaters, type one in by hand, edit it, rename it, or clear it.
- **"My own repeaters"** replaces "Add my own repeater": a saved list you can add to, edit, rename, reorder and remove, and put on the push list. The push list's [A] key offers your saved ones too.
- **Find repeaters asks where to look** each time you open it: a ZIP code, town or grid square, your position, or the place you used last.

## New in 5.73.0 (test version, experimental)

- **Program Radio now works like the PocketRepeater phone app.** Pick a place (your position, a town, ZIP or grid square) and a distance, tick repeaters with Space, name them, and push them to the radio. A push list keeps your ticks, and lets you rename, reorder and add your own. Channel groups (UV-Pro) can be picked, switched and renamed, and a channel editor lets you move, rename, empty and edit channels, then write the changes.
- A radio that hangs up right after connecting is retried automatically (up to 3 times), and errors say what failed.
- Repeaters come from HearHam (analog FM, ham bands). GMRS search is not in this version.
- **Hot pink color theme** (SYSTEM, Change Colors), matching the PocketRepeater app.

## New in 5.72.1

- **Installer: CHIRP is no longer reinstalled on every update.** If CHIRP is already installed it just says so. To update it on purpose, run `GBC_UPDATE_CHIRP=1 bash gobag-public-setup.sh`, or save a newer `.whl` from archive.chirpmyradio.com into Downloads.

## New in 5.72.0 (test version, experimental)

- **Program a Bluetooth radio from Go Bag Command.** PLANNING, then Program Radio (Bluetooth): find your radio, read it, save a backup, see its channels, write a channel, restore a backup. In the Repeater Trip Planner, open a trip and press `W` to write its new repeaters straight into the radio.
- Works with the BTECH UV-Pro family and the Baofeng UV-5G Mini / UV-5R Mini. The code is ported from the PocketRepeater Android app, where the UV-Pro and UV-5G Mini were tested. **The computer version has not touched a real radio yet.** It backs up the radio before every write.
- Needs the `python3-bleak` package (`sudo apt install python3-bleak`). The Baofeng Mini is uploaded in one go and then restarts by itself.

## New in 5.71.10

- **About screen:** reworded the closing line of the THANKS section.

## New in 5.71.9

- **About screen:** corrected a callsign typo in the THANKS section.

## New in 5.71.8

- **About screen: a THANKS section.** A thank-you to the family member who got the author into ham radio and test-piloted the program.

## New in 5.71.7

- **Raspberry Pi: no more "Execute / Open" question.** The installer now turns off the file manager's prompt that appeared every time you started Go Bag Command from the desktop icon (same as ticking "Don't ask options on launch of executable file"). Log out and back in once after updating.

## New in 5.71.6

Fixes from a code review.

- **APRS internet feed no longer stops for good on a timeout.** The error message handler itself crashed on a connection timeout, so the retry loop ended and the feed stayed on "connecting". It now shows why and keeps retrying, and it closes the socket on errors.
- **Backups are private to your account (mode 0600).** A backup holds your Winlink login and lock-screen password hashes. The restore help now says to treat it like a password. A non-numeric `backup_keep` setting no longer stops a backup.
- **The settings file is saved private (0600)** and in UTF-8, and a failed save is written to `~/.cache/gobag.log` instead of disappearing.
- **The WSJT-X contact listener only accepts contacts from this laptop** by default. If WSJT-X runs on another computer, set `"wsjtx_bind": "0.0.0.0"` in `~/.config/gobag/settings.json`.

## New in 5.71.5

- **APRS Mode and Packet Mode can be stopped from the menu.** Press Enter on one while it is running to get Go to its tab, Stop it, or Leave it running. The Bluetooth / serial bridge tab also says at the top how to stop it (Ctrl+C there).

## New in 5.71.4

- **Winlink Mail radio check works with any Pat config.** The check now connects through the AGW port that Packet Mode provides (`ax25+agwpe://`), whatever Pat's own config says. Before, a Pat config left on the Linux kernel AX.25 engine gave "No AX.25 ports configured" and never reached the radio.

## New in 5.71.3

- **Bluetooth radios now transmit.** A BTECH UV-PRO has more than one Bluetooth serial channel, and its packet (KISS) link is on channel 4, not channel 1, which is where earlier versions connected. Go Bag Command now uses channel 4 for a UV-PRO. Tested on one UV-PRO.
- **New [N] key on Radio Connection** finds the channels your radio accepts and moves to the next one, for a radio whose packet channel is different.
- The Bluetooth help now says to leave the radio's Digital Mode off.

## New in 5.71.2

- **APRS Mode and Packet Mode light up as soon as a radio link is chosen.** The menu used to decide once, at startup, whether they could run, so after choosing Bluetooth (or a serial TNC) in Radio Connection they stayed greyed out until the menu was restarted. It now re-checks every few seconds.

## New in 5.71.1

- **The update now installs Mesh Client.** The installer (and the in-app update, which runs it) offers Mesh Client with the default answer Yes, checks the download against GitHub's published checksum, and updates it on later runs. If the project has no AppImage for your computer, it says so and lists the ones it does have.

## New in 5.71
- **Mesh Client** (SDR & MESH): one desktop app for Meshtastic, MeshCore and Reticulum radios over Bluetooth, USB or Wi-Fi, from the volunteer project github.com/Colorado-Mesh/mesh-client. **Experimental: not fully tested with Go Bag Command.** The menu line stays grey until it is installed. Highlight it and a line along the bottom says what it covers.
- **The installer offers Mesh Client, with the default answer Yes**, and offers to update it when you run the installer again. It downloads the project's AppImage for your computer (about 160 MB), checks it against GitHub's published checksum, and keeps it under `~/gobag/apps/mesh-client`. It is skipped, with a note, on a computer type the project has no download for. The project has reported Bluetooth problems with its AppImage on older systems such as Ubuntu 22.x; USB and Wi-Fi connections are not affected. If the app dies right after starting (a blocked sandbox), the launcher tries once more with `--no-sandbox`.
- **Meshy only works with MeshCore radios, not Meshtastic.** Its menu line now says (MeshCore only), and older text that called it a Meshtastic app is corrected. Meshy stays for people who like it.

## In 5.70.9
- **The HRL badge no longer hangs over text-only tabs.** Tabs the menu opens just to print text (trip planner, backups and the like) now have their pictures cleared on arrival, like the Packet and APRS bridge tabs.

## In 5.70.8
- **Bluetooth pairing is checked before it says it worked.** Some radios accept a pairing and drop it a few seconds later, which left "Paired with..." on screen while the list said "not paired". Pairing now watches for 6 seconds. If the radio drops it, you are told so and what to try (radio in pairing mode, phone app closed). A "Paired with..." message also clears itself if the pairing is lost afterwards.
- **Bluetooth report.** On the Bluetooth radio page, press **B** to save `~/gobag-bluetooth-report.txt` (adapter, radio, service log, kernel messages). Send it along when a radio keeps dropping.

## In 5.70.7
- **Clearer Bluetooth errors.** When Linux answers "access denied" while connecting to a Bluetooth radio, the bridge used to say "this account isn't allowed to use Bluetooth". That answer usually means the radio and this computer lost their pairing. The bridge now checks the pairing and says so, and tells you to pair again with the radio in pairing mode (and to close the phone app, since the radio talks to one at a time).
- **The HRL badge no longer hangs over the Packet and APRS bridge tabs.**

## In 5.70.6
- **The menu restarts itself after an error.** If the menu stops with an error, its window now waits 10 seconds and starts it again (press Enter to do it at once). Before, it waited for a key forever, so reopening Go Bag Command could show a frozen screen with a stopped clock. This applies to a new Go Bag session: close all of Go Bag Command and open it again.

## In 5.70.5
- **A hidden copy of the menu can no longer draw the HRL badge over other screens.** Pictures are now drawn only by a screen that is really in front of an attached terminal (the active window and pane of an attached tab session). Before, a menu left running in a detached session still counted as "in front" and could put its badge, and its low-battery notice, on top of whatever you were looking at.

## In 5.70.4
- **Crash recorder.** If the menu ever dies hard ("core dumped"), it now writes where it happened to `~/.cache/gobag.log`. Please send that part of the log along with what you pressed.

## In 5.70.3
- **Boot picture fix.** A leftover HRL badge from the previous run could sit on top of the boot text, because pictures stay on the terminal after a program quits. Boot now wipes any old pictures first.
- **CPU temperature in Fahrenheit** at the top of the menu.

## In 5.70.2
- **Clear saved radio settings.** On RADIO > Radio Connection, pick the Serial TNC or Bluetooth radio row and press **C** to forget its saved settings (serial port, speed and radio port, with TX delay back to 300 ms; or the chosen Bluetooth radio). If that link was the selected one, nothing is selected afterwards. If it is running, press D first. The sound card row has nothing saved here to clear.

## In 5.70.1
- **Radio Connection is no longer red in the RADIO menu.** The [NOT SET UP] tag and red highlight are gone. APRS Mode and Packet Mode already explain what to do when you highlight them. The note along the bottom of the menu is unchanged.

## In 5.70
- **D on Radio Connection now unselects the radio link.** It stops everything that uses the radio (APRS Mode, Packet Mode, Packet Terminal, Direwolf, the TNC or Bluetooth link, a Bluetooth connection) and then leaves **no link selected**. Your port, speed and radio settings are kept. Press **U** on a row to select a link again. With nothing selected, APRS Mode and Packet Mode show as unavailable with a note saying why,. If nothing is running but a link is selected, D just unselects it.
- **Readable USB port names.** A long /dev/serial/by-id name now shows as, for example, "Silicon Labs CP2105 Dual USB to UART Bridge Controller" and wraps instead of running off the screen. The Radio Connection header line is shorter.

## In 5.69.9
- **Serial TNC page: leave KISS is now K.** X is the shared "close tab" key on every screen, so the old [X] leave KISS never reached the page. The footer, help and messages now say K. (The 5.69.8 note below that says X means K.)
- **Radio Connection says what it means.** The radio link you chose shows **[SELECTED]**, and **[CONNECTED]** only while Direwolf or the TNC / Bluetooth link is really running. Before, it said "[IN USE]" even when nothing was connected. Pressing D with nothing running now says which link is selected and to start Packet Mode.
- Checked every screen that shares the footer: the Serial TNC page was the only one that advertised Esc, Q, X or Tab for its own use.

## In 5.69.8
- **Disconnect from the radio.** On RADIO > Radio Connection press **D**. It shows what is holding the radio (APRS Mode, Packet Mode, Packet Terminal, Direwolf, the Bluetooth or serial TNC link, a Bluetooth connection), asks first, then stops them all and drops the Bluetooth connection. Your settings are kept, so starting Packet Mode again reconnects. A serial TNC stays in KISS mode until you press X on the Serial TNC page.

## In 5.69.7
- **No more cut-off messages on the Radio Connection pages.** Long status messages (for example after choosing a serial port) and long lines in the Settings and Status boxes now wrap instead of running off the edge. The key line at the bottom drops its last words on a narrow window instead of being clipped.

## In 5.69.6
- **What's New only shows what is new to you.** After an update the popup lists only the releases since the version you had, newest first, instead of one long list. Press ? in the main menu (or SYSTEM > What's New) for the full list.

## In 5.69.5
- **APRS Mode and Packet Mode name what they start.** The menu text follows your radio link: (Direwolf) for a sound card cable, (Bluetooth) or (Serial TNC) otherwise. The help text now says they start the link to your radio.
- **Aircraft Radar and APRS Map** lose the "(DOS)" tag. They are maps drawn in text characters, not DOS.
- **Fixed leftover letters on the Battery Monitor screen** (for example "Nothing heavy is running.ttery."). Boxes now clear a line before redrawing it.

## In 5.69.4
- **Packet Terminal words its "nothing to talk to" line for your radio link.** With a serial TNC or Bluetooth radio it no longer says "Direwolf isn't running". It tells you what is missing (finish the TNC setup, press U to use it, or start Packet Mode). Packet Terminal has worked with a serial TNC since 5.67: set the radio link to Serial TNC, then start Packet Mode (R then 3), which starts the TNC link in place of Direwolf.

## In 5.69.3
- **Add-ons look right.** An add-on's tab is now named after the add-on (ADD-HELLO-EXAMPLE instead of a cut-off ADD-HELLOEXA), and the HRL logo no longer hangs over an add-on's output.

## In 5.69.2
- **APRS Mode and Packet Mode explain themselves when greyed out.** Highlight one that shows n/a and a line at the bottom says why and what to do: set up the radio in RADIO > Radio Connection, finish the Bluetooth or serial TNC setup if that is your chosen link, or reinstall if Direwolf is missing. Pressing Enter shows the same text.

## In 5.69.1
- Fixes a doubled "[Esc] back" in the footer of the Radio Connection pages and a cut-off line of steps on the Serial TNC page. Everything below is from 5.69.

## In 5.69
- **Radio Setup is now part of RADIO > Radio Connection.** One place to choose how your radio connects. Pick **sound card cable** and it walks you through the sound card and PTT steps and writes the Direwolf files (press S on that page to run them again, I to see what is set up). **Bluetooth** and **serial TNC** skip those steps because they don't use Direwolf. SYSTEM > Radio Setup is gone, so the SYSTEM items after Setup Wizard moved up one number.
- **The red "not set up" note is smarter.** It now shows on Radio Connection (menu and bottom banner) only while your chosen radio link isn't ready. Bluetooth and serial TNC users no longer get told to run a Direwolf setup they don't need.
- **Hotspot.** NETWORK > Hotspot Name & Password sets the name and password (it is also offered the first time you turn the hotspot on).
- **Winlink first-time help** is now the **H** key in Winlink Mail.
- **Press ? in the main menu** to see What's New any time (SYSTEM > What's New still works).

## In 5.68
- **RADIO > Radio Connection.** The Bluetooth Radio screen is now one page of a new screen where you choose how this computer talks to your radio: **sound card cable** (Digirig and similar), **Bluetooth radio**, or **serial TNC** (moved here from the Bluetooth screen). Each has its own page and its own saved setting, so switching between them doesn't lose the others. Settings from 5.67 are converted automatically.
- **What's New pop-up.** After an update, Go Bag Command shows what changed once when it starts. SYSTEM > What's New shows it again.

## In 5.67
- **Serial TNC support (experimental).** Use a hardware KISS TNC on a serial or USB-serial port (Kantronics KPC-3 and KPC-9612, Mobilinkd, TNC-Pi, TH-D74's TNC and similar) instead of a sound card. RADIO > Bluetooth Radio, open Radio Connection > Serial TNC and press **L**: pick the port, speed and which radio port (1 or 2 on a two-port TNC like the KPC-9612). APRS Mode, Packet Mode, Packet Terminal and Winlink (Pat) then work through it like they do with Direwolf. **X** sends the standard leave-KISS command, **D** sets the TX delay. The TNC has to be switched into KISS mode first (on Kantronics: INTFACE KISS and a reset, see its manual); **H** explains. Tested with a simulated serial TNC only, not a real KPC-9612.

## In 5.66
- **Satellite Radio Tuning (Doppler).** In Satellite Station press **D**. Pick a satellite and it shows the exact frequency to listen on and to transmit on right now, with the Doppler shift removed, plus what to expect at the start, top and end of the next pass. Built-in list: the ISS voice repeater, SO-50, AO-123, SO-124 and the linear satellite RS-44 (frequencies from the AMSAT and ARISS tables, December 2026; satellites change, so check amsat.org/status). Add your own FM satellites in `~/gobag/sat-freqs.txt` (press E on the screen). Orbit data now includes CelesTrak's amateur satellite group and is saved for offline use. **Not checked on a real pass yet**: the numbers pass sanity checks (about +/-8 kHz at 70 cm at the ends of an ISS pass, zero at the top), but compare with gpredict or your radio the first time. Our orbit math is simplified, so after a few days of old orbit data it can be a few hundred Hz off; that is fine for FM but marginal for SSB/CW.
- **Add-ons.** Drop a single `.py` file in `~/gobag/plugins/` and it appears in a new ADD-ONS menu section, in its own tab. Two examples are installed (a template and a grid square finder). An add-on runs as you with full access to your files, so only use ones you trust. Public edition only.

## In 5.65.1
- **Your Wayland/X11 choice now survives updates.** If you switched the icons to X11 mode (so M can minimize), the installer used to put them back to normal on every update. It now notices and keeps X11 mode.

## In 5.65
- **Check Winlink mail over the internet or the radio.** In Winlink Mail press **C**. Pick the internet (Winlink telnet, no radio needed) or the radio (needs Packet Mode running; you type the gateway call sign, it is remembered). It sends your outbox, fetches new mail and shows Pat's progress live (Esc stops it). The internet check needs your Winlink password saved in Pat. Not tested against the real Winlink system or a real gateway, only with a stand-in program; Pat's connect command may differ between Pat versions.

## In 5.64.3
- **Clearer Bluetooth radio steps.** After pairing, the screen says to press Enter to choose the radio and M to use Bluetooth. If a radio is chosen but the link is still the sound card, the status box says so. Starting Pat with nothing on the radio port now warns "start Packet Mode first" instead of leaving Pat to fail with "connection refused".

## In 5.64.2
- **No default radio in the Trip Planner.** It used to start with a QYT KT-8900R already listed. Now nothing is listed until you add your radio (P, then Add a new radio); until then trips make a generic CHIRP file. If you had already set up a KT-8900R image, that stays. You can now delete your last radio too.

## In 5.64.1
- **Trip Planner asks for the right radio's file.** It always said "CHIRP .img for the KT-8900R" no matter which radio you picked. It now names the radio you chose and asks for a .csv (or .img for the KT-8900R).

## In 5.64
- **Everyday logging is clearer.** The logbook's bottom bar only talks about Field Day when you are in a Field Day log. In your Everyday Log (not tied to any event) it shows your call sign and grid, and F3 now has "Go to my Everyday Log" when you are in a Field Day or POTA log.
- **Contacts from Fldigi and JS8Call are logged automatically.** While Go Bag Command is running, it watches the log files those programs write (Fldigi's `~/.fldigi/logs`, JS8Call's `js8call_log.adi`) and adds new contacts to the active log, without duplicates. Contacts already in those files when you start are not imported. FT8 and FT4 (in the app and from WSJT-X) already logged automatically. Tested with simulated log files only, not with the real programs. Fldigi must have its own logging on and log the contact.

## In 5.63.4
- **The installer no longer re-downloads the map data every time.** It fetched about 30 MB of US map files on every install or update. It now checks first and skips the download when the files are already there. (SYSTEM > Update Online Data still refreshes them on request.)

## In 5.63.3
- **M now offers to fix itself on Wayland.** If you press M on a Wayland desktop and it can't minimize, it asks whether to switch your Go Bag Command icons (desktop, applications menu, start at login) to X11 mode, where M works. Say yes, close Go Bag Command and open it again from its icon. A `.bak` copy of each icon is kept so you can undo it. Tested on a real Wayland laptop with the X11 launcher; the one-key switch itself was tested with sample icons.

## In 5.63.2
- **Minimize message** now says to press Super+H (the launcher window has no minimize button).
- **Optional "Go Bag Command (M key can minimize)" launcher** in your applications menu. It runs the terminal through X11 so the M key can minimize on a Wayland desktop. Untested: text may look softer on very high resolution screens. The normal launcher is unchanged.
- **Update items have their own keys.** In SYSTEM, **U** = Update Go Bag Command and **C** = Daily Update Check (they showed empty `[]` before). Like Q and M, they work from anywhere in the menu. Pressing Y now shows the right "press 1-0" hint.

## In 5.63
- **Pat over the radio now sets itself up.** Pat's own radio method (the Linux kernel AX.25 stack) is being removed and made Pat say it "needs ax25 settings". When you start Pat, Go Bag Command now points it at the AGW port that Direwolf and the Bluetooth radio bridge both provide (localhost:8000). It leaves Pat alone if you already set up a kernel AX.25 port or a serial TNC, and keeps a backup of Pat's config (`config.json.gobag-backup`). Untested with Pat against a real radio.
- **Minimize (M)** now says why it failed. On a Wayland desktop programs can't minimize themselves, so it tells you to use Super+H or the window's minimize button.

## In 5.62.1
- **Installer internet check.** If the installer can't reach github.com it now tries twice, shows the real reason ("could not resolve host", "timed out"...), and asks whether to try the install anyway (default yes) instead of stopping. Before, a slow connection could stop it with a plain "No internet".

## In 5.62
- **Bluetooth radios (experimental).** RADIO > Bluetooth Radio lets APRS Mode and Packet Mode use a radio's Bluetooth KISS TNC, such as the BTECH UV-Pro, with no cable. Tested only against a simulated radio, not a real one yet. See the README.
- **Installer fix for Debian.** If `curl` or `sudo` is missing, the installer now says so (and installs curl) instead of wrongly reporting "No internet".
- **FT8 screen:** long contact-log lines wrap instead of being cut off, a 5-step tracker shows which stage of the contact you're in, and stations you've worked in the last 60 minutes show dim with a check mark in the decoded list.

## In 5.61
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
