# Third-party software and data

Go Bag Command is free software (GPL-3.0-or-later). It installs and works with the programs below. They belong to their authors and are
not part of, or endorsed by, Go Bag Command, Hamer Radio Labs or Bub's Garage. Licenses are listed to the best of our knowledge at the
time of writing: **check each project's own license**, which is the one that counts.

## Programs the installer installs or offers

| Program | Used for | License |
|---|---|---|
| Direwolf | APRS and packet modem | GPL-2.0-or-later |
| Pat | Winlink email | MIT |
| WSJT-X (jt9 decoder) | FT8 and FT4 decoding | GPL-3.0 |
| Fldigi | Other keyboard modes (optional full-featured program) | GPL-3.0-or-later |
| WSJT-X (wsprd decoder) | WSPR decoding; the full program for JT65, JT9, MSK144 | GPL-3.0-or-later |
| JS8Call (optional) | Weak-signal keyboard messaging | GPL-3.0-or-later |
| FreeDV (optional) | HF digital voice | LGPL-2.1 |
| QSSTV (optional) | Slow-scan TV | GPL-3.0-or-later |
| SatDump (optional) | Weather-satellite decoding | GPL-3.0 |
| CHIRP | Programming radios | GPL-3.0 |
| rtl-sdr (osmocom) | RTL-SDR drivers and tools | GPL-2.0-or-later |
| multimon-ng | NOAA SAME weather-alert decoding | GPL-2.0 |
| gpsd | GPS service | BSD-2-Clause |
| Kiwix tools | Offline library server | GPL-3.0 |
| tmux | Tabs | ISC |
| Kitty | Terminal that draws the smooth logos | GPL-3.0 |
| readsb (optional) | Aircraft tracking | GPL-3.0 |
| RS by rs1729 (github.com/rs1729/RS), optional | Weather balloon (radiosonde) detector and decoders | GPL-3.0 |
| ZBM2 CW Tool by Deric Knight (KO6EJV) | CW decoder and rig engine | MIT |
| bleak | Bluetooth LE for radio programming and BLE TNCs | MIT |
| benlink, HTCommander (protocol work) | Benshi radio protocol used by radio_ble.py; the radio audio codec and framing used by radio_audio.py (ported from PocketHF's port of HTCommander's radio_audio_codec.cpp, Copyright 2026 Ylian Saint-Hilaire) | Apache-2.0 |
| CHIRP baofeng_uv17Pro driver (documents the Baofeng Mini protocol; reimplemented, not copied) | Baofeng UV-5G / UV-5R Mini programming | GPL-3.0 |
| ft8_lib by Karlis Goba | FT8 encoder | MIT |
| NumPy, onnxruntime, sounddevice, pyserial | CW Station Python parts | BSD / MIT |
| Python, PortAudio, ALSA, PulseAudio utilities, NetworkManager | System parts | various open-source licenses |

## Data services (used only when you use the feature that needs them)

| Service | Used for | Note |
|---|---|---|
| HearHam.com | Repeater list for Repeaters Near Me and the trip planner | Data belongs to its owners. Follow their terms. |
| RepeaterBook.com | Files you export yourself and import | Their data and terms apply to your files. |
| CelesTrak | Satellite orbit data | Requests are rate-limited to follow their rules. |
| NOAA / National Weather Service, SWPC | Alerts, forecasts, band conditions | U.S. government public data. |
| SondeHub (sondehub.org) | Weather balloon positions and landing predictions, from its volunteer receivers | Creative Commons BY-SA 2.0: credit SondeHub and share changes to the data under the same licence. |
| Natural Earth | Coastlines, borders, cities, airports for the maps | Public domain. |
| U.S. Census Bureau | County names for weather-alert codes | Public service. |
| U.S. Census Bureau gazetteer | City, town and county middle points for repeater lists with no coordinates | Public domain. |
| OpenStreetMap Nominatim | Looking up a place name | Follows the Nominatim usage policy (identified, rate-limited). |
| U.S. Census Bureau geocoder | Looking up street addresses | Public service. |
| APRS-IS | APRS over the internet | Public network. |

## Names and artwork

The **Hamer Radio Labs / HRL** name, logos and badge are the property of Bub's Garage and are not licensed under the GPL.
Other product names belong to their owners.

The PSK31, PSK63 and RTTY modem in Go Bag Command (PSK31 / RTTY Station) is our own code, written from the published PSK31 varicode table and the Baudot (ITA2) code. It does not use code from Fldigi.
