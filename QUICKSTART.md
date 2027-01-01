# Go Bag Command - quick start

1. **Install.** `bash gobag-public-setup.sh` (try `--dry-run` first). Enter your password when asked. Log out and in once at the end.
2. **Open it.** Double-click *Go Bag Command* on the desktop, or press the Windows key and type "Go Bag".
3. **Setup Wizard** (first run): call sign, license, home location, weather channel, username and password.
4. **Plug in** your SDR, GPS and radio interface.
5. **RADIO > Radio Connection > Sound card cable**: pick your sound card and PTT line. This writes the APRS and Packet Direwolf files. (Bluetooth radios and serial TNCs are on the same screen.)
   *Radio with Bluetooth (BTECH UV-Pro etc.)?* Use **BLUETOOTH > Bluetooth Radio Setup** instead: put the radio in pairing mode and press **C**. If it won't connect, press **F**.
   *Want CW over Bluetooth?* **BLUETOOTH > Bluetooth Radio Audio**, press **C**, set the radio's squelch to 0, then open CW Station.
6. **Try something:**
   - `PLANNING` then *Repeaters Near Me* - downloads the repeater list and shows the closest ones.
   - `DIGITAL MODES` then *FT8 / FT4 Station* - press `Z` for a self-test.
   - `AIR & MAPS` then *GPS Status* - shows your fix.
   - `LOGS & TOOLS` then *Logbook* - log a contact.
7. **FIELD OPS > Backup Setup**: pick a USB stick as the backup folder.

**Getting around:** press a section's letter then an item's number (D then 1 = FT8 / FT4 Station). Arrow keys and Enter work too.
Esc goes back. Tabs along the bottom: Shift+Left/Right, Alt+1..9, or click. Every screen shows its keys on the bottom line.

**Help:** SYSTEM > Instructions. **Contact:** contact@bubs-garage.com. **Forgot your password:** `python3 ~/gobag/gobag.py --reset-password`.
