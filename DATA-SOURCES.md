# Where Go Bag Command gets its data

Go Bag Command contacts public services only when you use a feature that needs them. It sends no account details and collects nothing about you.
Each request identifies the program ("GoBagCommand/<version>" with contact@bubs-garage.com), as most of these services ask.
This page is a plain-language summary, not legal advice. Each service's own terms apply and can change.

| Service | Used for | What we do to follow its rules |
|---|---|---|
| **HearHam** (hearham.com) | The repeater list (Repeaters Near Me, Trip Planner) | HearHam advertises its repeater list and JSON API as free to use in other applications. The list is downloaded once, saved on your laptop, and refreshed at most once a day. |
| **RepeaterBook** (repeaterbook.com) | Your own exported repeater files | The program never downloads from RepeaterBook. You export a file yourself and import it. The screens say "Data courtesy of RepeaterBook.com". Their terms limit that data to your personal, non-commercial use. |
| **CelesTrak** (celestrak.org) | Satellite orbits | Not asked for the same group more than once an hour; stops and waits on any error. Uses CelesTrak's newer JSON format (the old TLE text format is being retired), and falls back to the old one only if the new one can't be read. |
| **National Weather Service** (api.weather.gov) | Alerts, forecasts, observations | Free, no key; every request carries a User-Agent with a contact address. |
| **NOAA Space Weather Prediction Center** | Band conditions | US government public data. |
| **SondeHub** (api.v2.sondehub.org) | Weather Balloons: positions and landing predictions | Used only while the Weather Balloons tab is open with the internet side on. Asks for the list of balloons once (at most every 10 minutes if you press R), then follows the live feed, as SondeHub asks, and only for balloons near you. Each connection has its own ID and uses compression. Your position is rounded to 0.1 degree (about 6 miles). Waits longer after every error. Data: SondeHub and its contributors, [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/); shown with credit. Go Bag Command sends nothing to SondeHub from your SDR. |
| **OpenStreetMap Nominatim** | Turning a town or address into a position (setup wizard, trip planner) | At most one request per second, identified requests, only when you type a place. Map data © OpenStreetMap contributors, ODbL. |
| **OSRM** (router.project-osrm.org) | Driving routes for the Trip Planner | One request per trip you plan. Routes use OpenStreetMap data (© OpenStreetMap contributors, ODbL); routing by OSRM. This public server is shared, best-effort and can change its rules. |
| **US Census Bureau geocoder** | Street addresses | Public service, used only when you type an address. |
| **APRS-IS** (rotate.aprs2.net) | The internet side of the APRS map | Receive-only login (no transmit, passcode -1). |
| **GitHub** (api.github.com, github.com) | Checking for and downloading new versions of Go Bag Command | Reads the public release list at most once a day at start-up (SYSTEM > Daily Update Check turns it off), and downloads only when you say yes. Sends nothing about you. |
| **Natural Earth** (naturalearthdata.com, via github.com/nvkelso/natural-earth-vector) | Coastlines, state and country borders, cities and airports for the maps | Public-domain map data, downloaded once by the installer (about 30 MB) and kept at `~/gobag/mapdata.json`. Refreshed by FIELD OPS > Update Online Data when older than six months. |
| **US Census Bureau county list** | Names for the county codes in weather alerts | One small file, downloaded with the map data. |
| **US Census Bureau gazetteer** | The middle point of every US city, town and county, to place repeaters whose list has no coordinates | Two files, about 4 MB, downloaded once with the map data. Public domain. |
| **Built-in map outlines (fallback)** | Coast and border lines on the maps | Southern California outlines drawn for this project, used only until the map data above has been downloaded. |

## Known follow-ups
- The public OSRM and Nominatim servers are meant for light use. If many people use the Trip Planner, a self-hosted or alternative server will be needed. You can point the program at your own with the environment variables `GOBAG_OSRM` and `GOBAG_GEOCODE`.
