#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks for the Mac edition. Runs on Linux or a Mac:  python3 mac/test_mac.py
It loads the Mac copy of gobag.py exactly as the installer writes it, with sample output standing in for Apple's commands."""
import json, os, plistlib, re, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="gbcmac-")
os.environ["HOME"] = TMP                                       # never touch the real settings
os.environ["GOBAG_HOME_DIR"] = TMP + "/gobag"
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import build_mac                                               # noqa: E402
import gobag_mac as M                                          # noqa: E402
import macaudio                                                # noqa: E402

G = {"__name__": "gobag_under_test", "__file__": TMP + "/gobag/gobag.py"}
SRC = build_mac.mac_source(open(os.path.join(os.path.dirname(HERE), "gobag.py"), encoding="utf-8").read())
sys.argv = ["gobag.py"]
exec(compile(SRC, "gobag.py", "exec"), G)

DEVS = {"in": ["MacBook Pro Microphone", "USB PnP Sound Device"], "out": ["MacBook Pro Speakers", "USB PnP Sound Device"],
        "in_default": "USB PnP Sound Device", "out_default": "USB PnP Sound Device"}
PORTS = [("/dev/cu.usbmodem1101", 0x1546, "u-blox 7 - GPS/GNSS Receiver"), ("/dev/cu.usbserial-0001", 0x10C4, "CP2102N USB to UART Bridge"),
         ("/dev/cu.usbserial-110", 0x067B, "USB-Serial Controller")]


class Batt(unittest.TestCase):
    def test_states(self):
        f = lambda src, tail: M.parse_batt("Now drawing from '%s'\n -InternalBattery-0 (id=1)\t%s present: true\n" % (src, tail))
        self.assertEqual(f("Battery Power", "87%; discharging; 4:32 remaining"), dict(have=True, ac=False, pct=87, st="discharging", secs=16320))
        self.assertIsNone(f("Battery Power", "87%; discharging; (no estimate)")["secs"])
        self.assertEqual(f("AC Power", "50%; charging; 1:10 remaining")["st"], "charging")
        self.assertEqual(f("AC Power", "99%; finishing charge; 0:05 remaining")["st"], "charging")
        self.assertEqual(f("AC Power", "100%; charged; 0:00 remaining")["st"], "full")
        self.assertEqual(f("AC Power", "80%; AC attached; not charging")["st"], "idle")
        self.assertEqual(M.parse_batt("Now drawing from 'AC Power'\n"), dict(have=False, ac=True))

    def test_watts(self):
        self.assertAlmostEqual(M.parse_watts('      "InstantAmperage" = 18446744073709550116\n      "Voltage" = 11800\n'), 17.7, 1)
        self.assertAlmostEqual(M.parse_watts('      "Amperage" = -1000\n      "Voltage" = 12000\n'), 12.0, 3)
        self.assertIsNone(M.parse_watts("nothing"))


class Machine(unittest.TestCase):
    def test_memory(self):
        vm = "Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free: 100.\nPages inactive: 200.\nPages speculative: 50.\nPages purgeable: 50.\n\"Translation faults\": 9.\n"
        self.assertEqual(M.parse_mem(vm, 16384 * 4000), (64000, 6400))

    def test_clock(self):
        self.assertAlmostEqual(M.parse_sntp("+0.003915 +/- 0.014345 time.apple.com 17.253.4.125"), 0.003915)
        self.assertAlmostEqual(M.parse_sntp("-1.25 +/- 0.1 x"), -1.25)
        self.assertIsNone(M.parse_sntp("sntp: Exchange failed: Timeout"))

    def test_linux_files_say_missing(self):
        self.assertRaises(FileNotFoundError, G["open"], "/proc/stat")
        self.assertRaises(FileNotFoundError, G["open"], "/sys/class/x")
        self.assertIsNone(G["sysval"]("/sys/class/power_supply/BAT0/energy_now"))

    def test_translated_commands(self):
        self.assertEqual(G["quiet"](["systemctl", "is-active", "x11vnc", "xrdp"]).stdout.split(), ["inactive", "inactive"])
        self.assertIsNone(G["quiet"](["bluetoothctl", "show"]))
        r = G["quiet"](["ps", "-eo", "pid=,args="])
        self.assertRegex(r.stdout, r"(?m)^\s*%d .*python" % os.getpid())


class Sound(unittest.TestCase):
    def setUp(self):
        self.old = M.sound_devices
        M.sound_devices = lambda: DEVS

    def tearDown(self):
        M.sound_devices = self.old

    def test_digirig_names(self):
        for n in ("USB PnP Sound Device", "USB Audio Device", "USB Audio Device:3", "C-Media USB Headphone Set", "USB Audio CODEC", "All-In-One-Cable", "SignaLink USB"):
            self.assertTrue(G["is_digirig"](n), n)
        for n in ("MacBook Pro Speakers", "MacBook Pro Microphone", "BlackHole 2ch", "Studio Display Speakers", "", None):
            self.assertFalse(G["is_digirig"](n), n)

    def test_radio_never_becomes_the_speaker(self):
        self.assertEqual(G["pick_output"](None), "MacBook Pro Speakers")

    def test_direwolf_config(self):
        self.assertEqual([c[0] for c in G["audio_cards"]() if c[2]], ["USB PnP Sound Device"])
        t = G["direwolf_conf"]("packet", "N0CALL", 7, "USB PnP Sound Device", ("RTS", "/dev/cu.usbserial-0001"))
        self.assertIn('\nADEVICE "USB PnP Sound Device" "USB PnP Sound Device"\n', t)
        self.assertIn("\nPTT /dev/cu.usbserial-0001 RTS\n", t)
        self.assertNotIn("plughw", t)

    def test_twins_get_numbers(self):
        class SD:
            class default:
                device = (2, 0)

            @staticmethod
            def query_devices():
                d = lambda n, i, o: dict(name=n, max_input_channels=i, max_output_channels=o)
                return [d("Speakers", 0, 2), d("USB Audio Device", 1, 2), d("Mic", 1, 0), d("USB Audio Device", 1, 2)]
        ins, outs, di, do = macaudio.device_list(SD)
        self.assertEqual([n for _, n in ins], ["USB Audio Device:1", "Mic", "USB Audio Device:3"])
        self.assertEqual((di, do), ("Mic", "Speakers"))
        self.assertEqual(macaudio.find(SD, "USB Audio Device:3", True), 3)
        self.assertEqual(macaudio.find(SD, "USB Audio Device:9", False), 1)       # renumbered after a replug: still finds one
        self.assertIsNone(macaudio.find(SD, "", True))
        self.assertRaises(LookupError, macaudio.find, SD, "Gone", True)


class Serial(unittest.TestCase):
    def setUp(self):
        self.old = M._ports
        M._ports = lambda: PORTS

    def tearDown(self):
        M._ports = self.old

    def test_gps_and_radio_ports(self):
        self.assertEqual(M.gps_port(), "/dev/cu.usbmodem1101")
        self.assertEqual(G["serial_ports"](), ["/dev/cu.usbserial-0001", "/dev/cu.usbserial-110"])
        self.assertEqual(G["ft8_port"](""), "/dev/cu.usbserial-0001")
        self.assertEqual(G["tnc_serial_ports"](), (["/dev/cu.usbserial-0001", "/dev/cu.usbserial-110"], []))

    def test_chosen_gps(self):
        self.assertEqual(M.pick_gps(PORTS, "/dev/cu.usbserial-110"), "/dev/cu.usbserial-110")
        self.assertEqual(M.pick_gps(PORTS, "/dev/cu.unplugged"), "/dev/cu.usbmodem1101")
        self.assertIsNone(M.pick_gps(PORTS[1:]))


class Backups(unittest.TestCase):
    def test_schedule(self):
        p = M.backup_plist({"backup_when": "weekly", "backup_time": "03:15"}, "/x/python3", "/x/gobag.py")
        self.assertEqual(p["StartCalendarInterval"], {"Hour": 3, "Minute": 15, "Weekday": 0})
        self.assertEqual(plistlib.loads(plistlib.dumps(p)), p)
        self.assertNotIn("Weekday", M.backup_plist({}, "a", "b")["StartCalendarInterval"])
        for st in ({"backup_when": "off"}, {"backup_when": "start"}, {"autobackup": False}):
            self.assertIsNone(M.backup_plist(st, "a", "b"))


    def test_leaves_out_what_the_installer_can_rebuild(self):
        import tarfile
        for f in ("venv/lib/big.py", "cwtool-venv/x.py", "macbin/parec", "notes.txt", "log.db", "binoculars.txt"):
            os.makedirs(os.path.dirname(TMP + "/gobag/" + f), exist_ok=True)
            with open(TMP + "/gobag/" + f, "w") as h:
                h.write("x")
        os.environ["USER"] = "nobody"
        G["do_backup"]()
        with tarfile.open(G["settings"]()["last_backup"]["path"]) as t:
            names = t.getnames()
        self.assertEqual(sorted(n for n in names if n.startswith("gobag/")), ["gobag/binoculars.txt", "gobag/log.db", "gobag/notes.txt"])


class Program(unittest.TestCase):
    def test_menu(self):
        names = [i["n"] for _, items in G["MENU"] for i in items]
        for gone in M.OFF_MENU:
            self.assertNotIn(gone, names)
        for there in ("APRS Mode (Direwolf)", "Bluetooth Radio Setup", "FT8 / FT4 Station", "CW Station", "SatDump", "JS8Call (keyboard chat)", "Mesh Client", "MeshCore", "Sentry Scanner", "Audio MIDI Setup", "CHIRP (Program Radios)", "Remote Access"):
            self.assertIn(there, names)
        self.assertNotIn("Meshy", names)
        radio = next(items for t, items in G["MENU"] if t == "RADIO")
        self.assertEqual(radio[6]["n"], "Radio Connection (Cable)")               # the help says "R then 7"
        for _, items in G["MENU"]:
            keys = [i["hot"] for i in items if i["hot"]]
            self.assertEqual(len(keys), len(set(keys)))

    def test_no_linux_advice_left(self):
        left = []
        skip = SRC[SRC.index("WHATS_LOG = ["):SRC.index("def ", SRC.index("WHATS_LOG = ["))]
        for line in SRC.replace(skip, "").splitlines():
            for s in re.findall(r'"((?:[^"\\]|\\.)*)"', line.split("  # ")[0]):
                if re.search(r"apt install|usermod|alsamixer|pavucontrol|dialout|pulseaudio-utils|/dev/ttyUSB0|Debian|python3 ~/gobag", s):
                    left.append(s[:120])
        # these belong to screens and functions the Mac edition replaces or doesn't show
        left = [s for s in left if "xdotool" not in s and "espeak" not in s and "the installer adds it; PipeWire" not in s
                and s not in ("pavucontrol", "pavucontrol|volume control")]                       # fix_menu() swaps these
        self.assertEqual(left, [])

    def test_bluetooth_ids(self):
        G["save_settings"](bt_addr="E621E1F8-C36C-495A-93FC-0C247A3E6E5F", bt_name="UV-PRO")
        self.assertIn("--bt-tnc aprs", G["hub_cmd"]("aprs"))
        self.assertFalse(G["cw_bt_hint"]())
        G["bt_trust"]("x")

    def test_every_menu_line_has_a_note(self):
        missing = [i["n"] for _, items in G["MENU"] for i in items if not G["MENU_NOTES"].get(i["n"]) and i.get("k") != "plugin"]
        self.assertEqual(missing, [])

    def test_sentry_with_mac_ids(self):
        sys.path.insert(0, os.path.dirname(HERE))
        import sentry_scanner as SM
        M.fix_sentry(SM)
        M.fix_sentry(SM)                                                     # twice does no harm
        s = SM.Sentry(rules_path=os.path.join(os.path.dirname(HERE), "sentry_rules.json"), config_path=TMP + "/sentry.json")
        a, b = "00000000-0000-0000-0000-00000000000A", "F0000000-0000-0000-0000-00000000000B"
        s.on_ble(a, "", -50, {}, {}, [])
        s.on_ble(b, "UV-PRO", -50, {}, {}, [])
        s.on_ble(b, "", -51, {}, {}, [])
        self.assertTrue(s.devs["B:" + a].random_mac)
        self.assertFalse(s.devs["B:" + b].random_mac)
        rows, note = M.read_wifi_scan('noise\n{"nets": [{"bssid": "0:1b:2:aa:bb:cc", "ssid": "Camp", "rssi": -61, "chan": 36, "band": 2, "sec": "WPA2"}]}\n')
        self.assertEqual((rows[0]["bssid"], rows[0]["band"], note), ("00:1B:02:AA:BB:CC", "5 GHz", ""))
        with open(TMP + "/oui.txt", "w") as f:
            f.write("00-1B-02   (hex)\t\tAcme Radio Co\n001B02     (base 16)\t\tAcme Radio Co\n")
        M.load_vendors(SM, TMP + "/oui.txt")
        s.on_wifi(rows)
        d = s.devs["W:00:1B:02:AA:BB:CC"]
        self.assertEqual((d.name, d.vendor, d.cats), ("Camp", "Acme Radio Co", ["Networks"]))
        self.assertIn("names hidden", M.read_wifi_scan('{"nets": [{"bssid": null, "rssi": -50}]}')[1])
        self.assertIn("didn't work", M.read_wifi_scan("")[1])

    def test_updates_need_a_mac_file(self):
        rel = dict(version="99.0", tag="v99", notes="", page="", assets={"gobag-public-setup.sh": "u"})
        G["latest_release"] = lambda: rel
        self.assertIsNone(G["check_for_update"]())
        rel["assets"]["gobag-mac-setup.sh"] = "u"
        self.assertEqual(G["check_for_update"]()["version"], "99.0")

    def test_linux_edition_untouched(self):
        t = open(os.path.join(os.path.dirname(HERE), "gobag.py"), encoding="utf-8").read()
        self.assertNotIn("gobag_mac", t)


if __name__ == "__main__":
    unittest.main(warnings="ignore")
