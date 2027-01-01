#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks for the Windows edition. Run on Linux or Windows:  python3 win/test_win.py
On Linux it checks the parts that only calculate. On Windows (or in Wine) it also checks processes, tabs, files and sockets."""
import base64, ctypes, json, os, re, struct, subprocess, sys, tempfile, threading, time, unittest, wave

HERE = os.path.dirname(os.path.abspath(__file__))
WIN = sys.platform == "win32"
TMP = tempfile.mkdtemp(prefix="gbcwin-").replace("\\", "/")
os.environ.update(GOBAG_USER_HOME=TMP, GOBAG_HOME_DIR=TMP + "/gobag", GOBAG_WIN_TEST="1", GOBAG_WTLOG=TMP + "/wt.log")      # never the real settings
os.environ.pop("GOBAG_TAB", None)
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "mac")]
sys.dont_write_bytecode = True
REPO = os.path.dirname(HERE).replace("\\", "/")
import build_win                                                    # noqa: E402
SRC = build_win.win_source(open(REPO + "/gobag.py", encoding="utf-8").read())
os.makedirs(TMP + "/gobag/plugins")
for n, t in [("gobag.py", SRC)] + [(n, open(p, encoding="utf-8").read()) for n, p in
                                  [(x, HERE + "/" + x) for x in ("gobag_win.py", "gobag_winradio.py", "gobag_winpics.py", "winaudio.py")] + [("macaudio.py", REPO + "/mac/macaudio.py")] +
                                  [(x, REPO + "/" + x) for x in ("radio_ble.py", "radio_audio.py", "sentry_scanner.py", "sentry_rules.json")]]:
    open(TMP + "/gobag/" + n, "w", encoding="utf-8").write(t)
sys.path.insert(0, TMP + "/gobag")
import gobag_win as W                                               # noqa: E402
import gobag_winradio as R                                          # noqa: E402

G = {"__name__": "gobag_under_test", "__file__": TMP + "/gobag/gobag.py"}
sys.argv = ["gobag.py"]
exec(compile(SRC, "gobag.py", "exec"), G)
DEVS = {"in": ["Microphone (Realtek High Definition Audio)", "Microphone (2- USB PnP Sound Device)"],
        "out": ["Speakers (Realtek High Definition Audio)", "Speakers (2- USB PnP Sound Device)"],
        "in_default": "Microphone (Realtek High Definition Audio)", "out_default": "Speakers (2- USB PnP Sound Device)"}
PORTS = [("COM3", 0x10C4, "Silicon Labs CP210x USB to UART Bridge (COM3) Silicon Labs"), ("COM5", 0x1546, "USB Serial Device (COM5) Microsoft"),
         ("COM12", 0x067B, "Prolific USB-to-Serial Comm Port (COM12) Prolific")]
real = unittest.skipUnless(WIN, "needs Windows")


def wait(fn, secs=15):
    end = time.time() + secs
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.1)
    return False


class Numbers(unittest.TestCase):
    def batt(self, ac, chg, dis, full, left, rate, est=0xFFFFFFFF, have=1):
        return W.parse_batt(struct.pack("<4B3sBIIiI", ac, have, chg, dis, b"\0\0\0", 0, full, left, rate, est) + b"\0" * 8)

    def test_battery(self):
        self.assertEqual(self.batt(0, 0, 1, 50000, 25000, -10000, 9000), dict(have=True, ac=False, pct=50, st="discharging", secs=9000, watts=10.0))
        self.assertEqual(self.batt(0, 0, 1, 50000, 25000, -10000)["secs"], 9000)
        d = self.batt(1, 1, 0, 50000, 25000, 25000)
        self.assertEqual((d["st"], d["secs"]), ("charging", 3600))
        self.assertEqual(self.batt(1, 0, 0, 50000, 50000, 0)["st"], "full")
        self.assertEqual(self.batt(1, 0, 0, 0, 0, 0, have=0), dict(have=False, ac=True))

    def test_wifi_list(self):
        self.assertEqual((ctypes.sizeof(W.BssEntry), ctypes.sizeof(W.WlanInfo)), (360, 532))        # the sizes in Windows' own headers
        ie = bytes([48, 20, 1, 0, 0, 15, 172, 4, 1, 0, 0, 15, 172, 4, 1, 0, 0, 15, 172, 8, 0, 0])
        e = W.BssEntry(phy=0, rssi=-61, cap=0x11, freq=5180000, ie_off=360, ie_len=len(ie))
        e.ssid.n = 4
        e.ssid.s[:4] = b"Home"
        e.bssid[:] = [0, 27, 0x63, 1, 2, 3]
        d = struct.pack("<II", 8 + 360 + len(ie), 1) + bytes(e) + ie
        self.assertEqual(W.parse_bss(d), [{"bssid": "00:1B:63:01:02:03", "ssid": "Home", "chan": "36", "band": "5 GHz", "rssi": -61, "sec": "WPA3"}])
        self.assertEqual([W.channel(f) for f in (2412000, 2484000, 5955000)], [(1, "2.4 GHz"), (14, "2.4 GHz"), (1, "6 GHz")])
        self.assertEqual([W.security(b"", c) for c in (0, 0x10)], ["open", "WEP"])

    def test_adsb(self):
        a = R.Aircraft((52.3, 4.8))
        for i, h in enumerate(("8D4840D6202CC371C32CE0576098", "8D485020994409940838175B284F", "8D40621D58C386435CC412692AD6", "8D40621D58C382D690C8AC2863A7")):
            self.assertTrue(a.message(h, 100 + i))
        self.assertFalse(a.message("8D40621D58C382D690C8AC2863A8", 104))
        self.assertEqual(a.ac["4840d6"]["flight"], "KLM1023 ")
        self.assertEqual((a.ac["485020"]["gs"], a.ac["485020"]["track"]), (159.2, 182.9))
        p = a.ac["40621d"]
        self.assertEqual((round(p["lat"], 3), round(p["lon"], 3), p["alt_baro"]), (52.257, 3.919, 38000))
        self.assertEqual([x["hex"] for x in a.snapshot(110)["aircraft"]], ["40621d"])                 # heard only once: not shown

    def test_weather_alert_tones(self):
        import numpy as np
        msg = "ZCZC-WXR-TOR-006073-006059+0045-3611530-KSGX/NWS-"
        bits = [(c >> i) & 1 for c in b"\xab" * 16 + msg.encode() for i in range(8)]
        n = int(len(bits) * 22050 / R.Same.BAUD)
        f = np.array([R.Same.MARK if bits[min(len(bits) - 1, int(i * R.Same.BAUD / 22050))] else R.Same.SPACE for i in range(n)])
        rng = np.random.default_rng(1)
        s = np.concatenate([np.zeros(4000), np.sin(2 * np.pi * np.cumsum(f) / 22050), np.zeros(4000)])
        s = s + 0.5 * rng.standard_normal(len(s))
        raw = (s * 8000).clip(-32000, 32000).astype("<i2").tobytes()
        got = []
        d = R.Same(out=got.append)
        for i in range(0, len(raw), 3000):
            d.feed(raw[i:i + 3000])
        self.assertEqual(got, ["EAS: " + msg])
        self.assertEqual(G["ZC"].search(got[0]).group(2), "TOR")

    def test_services(self):
        """The aircraft tracker and GPS services, end to end: a stand-in receiver, the files and the port the screens read."""
        out = TMP + "/adsb"
        code = "import time\nfor i in range(3):\n    for m in ('8D40621D58C386435CC412692AD6', '8D40621D58C382D690C8AC2863A7'): print('*%s;' % m, flush=True)\n    time.sleep(0.6)"
        self.assertEqual(R.adsb_main(out, None, [sys.executable, "-c", code]), 0)
        a = json.load(open(out + "/aircraft.json"))["aircraft"]
        self.assertEqual((len(a), a[0]["hex"], a[0]["alt_baro"]), (1, "40621d", 38000))
        srv = R.GpsServer(0)
        srv.send({"class": "TPV", "mode": 3, "lat": 33.14, "lon": -117.17})
        c = __import__("socket").create_connection(("127.0.0.1", srv.port), timeout=3)
        c.sendall(b'?WATCH={"enable":true,"json":true}\n')
        f = c.makefile()
        self.assertEqual([json.loads(f.readline())["class"] for _ in range(2)], ["VERSION", "TPV"])
        srv.send({"class": "SKY", "satellites": []})
        self.assertEqual(json.loads(f.readline())["class"], "SKY")

    def test_gps_sentences(self):
        n = R.Nmea("COM5")
        cs = lambda s: "$%s*%02X" % (s, __import__("functools").reduce(lambda a, b: a ^ ord(b), s, 0))
        out = []
        for s in ("GPGSA,A,3,04,05,,09,12,,,24,,,,,2.5,1.3,2.1", "GPGSV,1,1,03,04,40,083,46,05,17,308,41,30,07,344,39", "GPRMC,123519,A,3308.400,N,11710.200,W,022.4,084.4,271226,,"):
            out += n.line(cs(s))
        self.assertEqual((out[0]["class"], out[0]["nSat"], out[0]["uSat"]), ("SKY", 3, 2))
        self.assertEqual((out[1]["class"], out[1]["mode"], out[1]["lat"], out[1]["lon"], out[1]["time"]), ("TPV", 3, 33.14, -117.17, "2026-12-27T12:35:19.000Z"))
        self.assertEqual(n.line("$GPRMC,123519,V,,,,,,,271226,,*00"), [])

    def test_backup_task(self):
        x = W.backup_xml(dict(backup_when="weekly", backup_time="03:15"), "C:/Users/me & co/gobag/python/pythonw.exe", "C:/Users/me & co/gobag/gobag.py")
        import xml.etree.ElementTree as E
        t = E.fromstring(x.split("\n", 1)[1])
        ns = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"
        self.assertIn("T03:15:00", t.find(".//%sStartBoundary" % ns).text)
        self.assertIsNotNone(t.find(".//%sSunday" % ns))
        self.assertEqual(t.find(".//%sCommand" % ns).text, "C:\\Users\\me & co\\gobag\\python\\pythonw.exe")
        self.assertIsNone(W.backup_xml(dict(backup_when="off"), "x", "y"))


class Radio(unittest.TestCase):
    def setUp(self):
        self.old = W.sound_devices, W._ports
        W.sound_devices, W._ports = (lambda: DEVS), (lambda: PORTS)

    def tearDown(self):
        W.sound_devices, W._ports = self.old

    def test_ports(self):
        self.assertEqual((W.gps_port(), G["ft8_port"](), G["serial_ports"]()), ("COM5", "COM3", ["COM3", "COM12"]))
        self.assertEqual(G["ser_dev_name"]("COM3"), "COM3 (Silicon Labs CP210x USB to UART Br)")
        self.assertEqual(G["tnc_serial_ports"](), (["COM3", "COM12"], []))

    def test_direwolf_config(self):
        self.assertEqual([c[0] for c in G["audio_cards"]() if c[2]], ["Microphone (2- USB PnP Sound Device)"])
        t = G["direwolf_conf"]("packet", "N0CALL", 7, "Microphone (2- USB PnP Sound Device)", ("RTS", "COM3"))
        self.assertIn('\nADEVICE "Microphone (2- USB PnP Sound De" "Speakers (2- USB PnP Sound Devi"\n', t)
        self.assertIn("\nPTT COM3 RTS\n", t)
        self.assertNotIn("plughw", t)

    def test_radio_never_becomes_the_speaker(self):
        self.assertEqual(G["pick_output"](None), "Speakers (Realtek High Definition Audio)")

    def test_ptt_and_tnc(self):
        class Port:
            def __init__(self):
                self.rts = self.dtr = None
                self.data, self.sent, self.in_waiting = b"\xc0\x00hi\xc0", b"", 4

            def read(self, n):
                d, self.data = self.data[:n], self.data[n:]
                return d

            def write(self, d):
                self.sent += d

            def close(self):
                self.sent += b"closed"
        port, old = Port(), W.serial_open
        W.serial_open = lambda *a: port
        try:
            p = G["Ptt"]("COM3", "RTS")
            p.open()
            seen = []
            for on in (True, False):
                p.set(on)
                seen.append((port.rts, port.dtr))
            p.close()
            self.assertEqual(seen, [(True, False), (False, False)])
            t = G["bt_transport"](dict(radio_link="serial", ser_addr="serial:COM12:9600:2"))
            t.open()
            self.assertEqual((t.dev, t.baud, t.kport, t.read(0.1), t.read(0.1)), ("COM12", 9600, 1, b"\xc0\x00hi\xc0", None))
        finally:
            W.serial_open = old


class Decodes(unittest.TestCase):
    def test_wsjtx_lines(self):
        t = "000000  41  0.7 1200 ~  CQ KO6GVH DM13                          \n000000 -12  0.8 1200 +  K1ABC KO6GVH -12                        a1\n<DecodeFinished>   0   1        0\n"
        self.assertEqual([(d["snr"], d["hz"], d["msg"]) for d in G["ft8_parse_lines"](t)], [(41, 1200, "CQ KO6GVH DM13"), (-12, 1200, "K1ABC KO6GVH -12")])


class Menu(unittest.TestCase):
    def test_items(self):
        names = [i["n"] for _, items in G["MENU"] for i in items]
        for n in W.OFF_MENU + ("Meshy", "Audio Mixer"):
            self.assertNotIn(n, names)
        for n in ("MeshCore", "Mesh Client", "Sound Settings", "CW Station", "Aircraft Tracker"):
            self.assertIn(n, names)

    def test_no_linux_advice_left(self):
        at = SRC.index("WHATS_LOG = [")                     # (the history of changes keeps its Linux wording)
        text = SRC[:at] + SRC[SRC.index("\n]\n", at):]
        left = [l.strip()[:120] for l in text.splitlines() for w in ("sudo apt", "pavucontrol`", "alsamixer", "dialout", "/dev/ttyUSB0", "bash gobag-public-setup") if w in l and "xdotool" not in l]
        self.assertEqual(left, [])

    def test_shortcuts(self):
        f = ["C:/x/WSJT-X/wsjtx.lnk", "C:/x/Fldigi 4.2.13/Fldigi.lnk", "C:/x/Fldigi 4.2.13/Flarq.lnk", "C:/x/FreeDV 3.0.0/FreeDV 3.0.0.lnk", "C:/x/Mesh-client.lnk"]
        find = lambda rx: G["find_desktop"](f, rx)
        self.assertEqual([find(r) for r in (r"wsjtx|wsjt-x", "fldigi", "freedv", r"mesh-?client", "js8call")], [f[0], f[1], f[3], f[4], None])


class Pictures(unittest.TestCase):
    """The logos in Windows Terminal, with a stand-in for the screen."""
    def setUp(self):
        import gobag_winpics as P
        self.out, self.P, self.old = [], P, P.console_write
        P.console_write = self.out.append

        class Screen:
            rows, at, redrawn = [" " * 200] * 60, (0, 0), 0

            def instr(s, y, x, n):
                return s.rows[y][x:x + n].encode()

            def getyx(s):
                return s.at

            def move(s, *a):
                s.at = a

            def clearok(s, on):
                pass

            def refresh(s):
                s.redrawn += 1
        self.screen = Screen()
        self.g = P.make(G, lambda: True)
        self.g.root = self.screen

    def tearDown(self):
        self.P.console_write = self.old

    def frame(self, *pics):
        self.g.pending = []
        for p in pics:
            self.g.queue(*p)
        self.g.flush()
        self.g.look()
        n, self.out[:] = "".join(self.out), []
        return n.count("\x1bP"), len(re.findall("H +", n))

    def test_when_it_draws(self):
        self.assertEqual(self.g.size("badge", 24, 6), (13, 6))
        a, b = ("badge", 2, 10, 12, 6), ("badge", 2, 11, 12, 6)
        self.assertEqual(self.frame(a), (1, 0))
        self.assertEqual(self.frame(a), (0, 0), "nothing changed")
        self.screen.rows = ["x" * 200] * 60                         # a pop-up covers it...
        self.g.look()
        self.screen.rows = [" " * 200] * 60                         # ...and closes
        self.assertEqual(self.frame(a), (1, 0), "put back after a pop-up")
        self.assertEqual(self.frame(b), (1, 6), "moved: the old place is blanked")
        self.g.theme = "amber"
        self.assertEqual(self.frame(b), (1, 6), "new colors")
        self.g.lost()
        self.assertEqual(self.frame(b), (1, 0), "put back after a full redraw")
        self.assertEqual(self.frame(), (0, 6), "taken away")
        self.frame(a)
        self.screen.rows = ["text" * 50] * 60
        self.assertEqual((self.frame(), self.screen.redrawn), ((0, 0), 1), "text has come in its place: never blanked")

    def test_the_picture_itself(self):
        s = self.g.picture("badge", 12, 6)
        self.assertTrue(s.startswith('\x1bP0;1;0q"1;1;120;120#') and s.endswith("\x1b\\"))
        self.assertEqual(s.count("-"), 19)                          # 20 bands of 6 dots, and none below the last row
        self.assertLessEqual(max(int(n) for n in re.findall(r"#(\d+)", s)), 255)

    def test_time_zone(self):
        self.assertEqual([W.zone_short(z) for z in ("Pacific Standard Time", "Pacific Daylight Time", "PST", "UTC", "US Mountain Standard Time")], ["PST", "PDT", "PST", "UTC", "MST"])


@real
class Windows(unittest.TestCase):
    def sleeper(self, *extra, **kw):
        return subprocess.Popen(W.python("-c", "import time; time.sleep(60)", *extra), stdin=subprocess.DEVNULL, **kw)

    def test_paths(self):
        self.assertNotIn("\\", G["HOME"] + G["__file__"] + sys.executable)
        self.assertEqual(os.path.expanduser("~/x"), TMP + "/x")

    def test_alive_and_kill(self):
        p = self.sleeper()
        self.assertTrue(G["_pid_alive"](p.pid))
        time.sleep(0.5)
        self.assertIsNone(p.poll())                         # asking must not stop it (on Windows, plain os.kill(pid, 0) can)
        os.killpg(p.pid, 15)
        p.wait(5)
        self.assertTrue(wait(lambda: not G["_pid_alive"](p.pid), 5))

    def test_pgrep_pkill(self):
        p = self.sleeper("gobag.py --ser-tnc aprs")
        try:
            r = subprocess.run(["pgrep", "-f", r"(direwolf.*aprs|gobag\.py --ser-tnc aprs)"], capture_output=True, text=True)
            self.assertIn(str(p.pid), r.stdout.split())
            self.assertEqual(G["quiet"](["pgrep", "-x", "nothing-like-this"]).returncode, 1)
            G["quiet"](["pkill", "-u", "1000", "-f", r"gobag\.py --ser-tnc"])
            p.wait(5)
        finally:
            p.poll() is None and p.kill()
        self.assertIsNone(G["quiet"](["bash", "-c", "exit 0"]))

    def test_helpers_end_with_us(self):
        code = ("import sys; sys.path.insert(0, %r); import gobag_win as W, subprocess, os\n"
                "a = subprocess.Popen(W.python('-c', 'import time; time.sleep(60)'), stdin=-3, stdout=-3, stderr=-3, start_new_session=True, preexec_fn=print)\n"
                "b = subprocess.Popen(W.python('-c', 'import time; time.sleep(60)'), stdin=-3, stdout=-3, stderr=-3, start_new_session=True)\n"
                "print(a.pid, b.pid, flush=True); os._exit(1)" % (TMP + "/gobag"))
        a, b = [int(x) for x in subprocess.run(W.python("-c", code), capture_output=True, text=True).stdout.split()]
        ps = W.ps_module()
        self.assertTrue(wait(lambda: not ps.pid_exists(a), 5), "the SDR helper must stop when we do")
        self.assertTrue(ps.pid_exists(b), "the hub must keep running")
        ps.Process(b).kill()

    def test_settings_lock_and_replace(self):
        f = open(TMP + "/lock", "a")
        W.fcntl.flock(f, W.fcntl.LOCK_EX)
        code = "import sys; sys.path.insert(0, %r); import gobag_win as W; f = open(%r, 'a')\ntry: W.fcntl.flock(f, 6); print('got it')\nexcept BlockingIOError: print('busy')" % (TMP + "/gobag", TMP + "/lock")
        say = lambda: subprocess.run(W.python("-c", code), capture_output=True, text=True).stdout.strip()
        self.assertEqual(say(), "busy")
        W.fcntl.flock(f, W.fcntl.LOCK_UN)
        self.assertEqual(say(), "got it")
        open(TMP + "/a", "w").write("new")
        open(TMP + "/b", "w").write("old")
        reader = open(TMP + "/b")
        threading.Timer(0.3, reader.close).start()
        os.replace(TMP + "/a", TMP + "/b")
        self.assertEqual(open(TMP + "/b").read(), "new")
        G["save_settings"](theme="amber")
        self.assertEqual(G["settings"]()["theme"], "amber")

    def test_hub_socket(self):
        so, path = G["socket"], TMP + "/hub.sock"
        srv = so.socket(so.AF_UNIX, so.SOCK_STREAM)
        srv.bind(path)
        srv.listen(4)
        srv.settimeout(3)
        port = int(open(path).read().split()[0])
        c = so.socket(so.AF_UNIX, so.SOCK_STREAM)
        c.connect(path)
        s, _ = srv.accept()
        c.sendall(b"hello\n")
        self.assertEqual(s.makefile("rwb").readline(), b"hello\n")
        bad = so.create_connection(("127.0.0.1", port))     # a program that doesn't know the key
        bad.sendall(b"x" * 40)
        self.assertRaises(so.timeout, srv.accept)
        x = so.socket()
        x.setsockopt(so.SOL_SOCKET, so.SO_REUSEADDR, 1)
        self.assertRaises(OSError, x.bind, ("127.0.0.1", port))      # a port in use must say so

    def test_tabs(self):
        fake = os.environ.get("GOBAG_FAKE_WT")
        if not fake:
            self.skipTest("set GOBAG_FAKE_WT to a stand-in for Windows Terminal")
        os.environ.update(GOBAG_WT=fake, GOBAG_TAB="MENU")
        try:
            W.tab_note("MENU", os.getpid())
            self.assertTrue(G["tabs_on"]())
            open(TMP + "/slow.py", "w").write("import time, sys, os\nopen(%r, 'w').write(' '.join(sys.argv[1:]) + os.environ.get('GOBAG_HOME', '-'))\ntime.sleep(60)\n" % (TMP + "/ran"))
            self.assertEqual(G["open_tab"]("RADAR", "'%s' '%s' --screen radar" % (sys.executable, TMP + "/slow.py"), own=True), "opened")
            self.assertEqual(G["open_tab"]("RADAR", "x", own=True), "switched")                     # already on its way
            self.assertTrue(wait(lambda: os.path.exists(TMP + "/ran") and open(TMP + "/ran").read() == "--screen radar-"))
            self.assertEqual(G["open_tab"]("HELLO", "cd '%s' && GOBAG_HOME='%s' '%s' slow.py b" % (TMP, "C:/a b", sys.executable), background=True), "opened")
            self.assertTrue(wait(lambda: open(TMP + "/ran").read() == "bC:/a b"))
            self.assertEqual(G["tab_list"](), {"MENU": "0", "RADAR": "1", "HELLO": "2"})
            log = open(TMP + "/wt.log").read()
            self.assertIn("-w gobag focus-tab -t 1", log)
            self.assertRegex(log, r"--title HELLO .* ; focus-tab -t 0")
            G["tmux"]("kill-window", "-t", ":1")
            self.assertTrue(wait(lambda: G["tab_list"]() == {"MENU": "0", "HELLO": "1"}, 6), G["tab_list"]())
            rx = r"slow\.py --screen radar"
            self.assertTrue(wait(lambda: G["quiet"](["pgrep", "-f", rx]).returncode == 1, 6), "the program in a closed tab must stop")
            G["tmux"]("kill-window", "-t", ":1")
        finally:
            os.environ.pop("GOBAG_WT")
            os.environ.pop("GOBAG_TAB")

    def test_backup(self):
        os.makedirs(TMP + "/gobag/python/Lib", exist_ok=True)
        open(TMP + "/gobag/python/Lib/big.py", "w").write("x")
        open(TMP + "/gobag/plugins/mine.py", "w").write("x")
        import tarfile
        self.assertIn("Backup saved", G["do_backup"]())
        t = tarfile.open(G["settings"]()["last_backup"]["path"]).getnames()
        self.assertIn("gobag/plugins/mine.py", t)
        self.assertFalse([n for n in t if "python" in n or "\\" in n])

    def test_weather_pipe(self):
        """The alert decoder as gobag.py starts it, in place of multimon-ng."""
        p = subprocess.Popen(["multimon-ng", "-t", "raw", "-a", "EAS", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        out, _ = p.communicate(bytes(44100) + b"\x1a\r\n\0" * 100, timeout=30)          # (0x1a would end a text file on Windows)
        self.assertEqual((p.returncode, out), (0, b""))

    def test_ft8_encoder(self):
        exe = HERE + "/bin/gen_ft8.exe"
        r = subprocess.run([exe, "CQ K1ABC FN42", TMP + "/t.wav", "1500"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        with wave.open(TMP + "/t.wav") as w:
            self.assertEqual((w.getframerate(), w.getnframes()), (12000, 180000))
        self.assertAlmostEqual(G["wav_trim"](TMP + "/t.wav", TMP + "/u.wav"), 12.64, 1)

    def test_short_path(self):
        self.assertEqual(W.short_path("C:/no-space"), "C:/no-space")


class BluetoothSetup(unittest.TestCase):
    def test_reasons(self):
        self.assertIn("isn't showing up", G["bt_plain"]("BleakDeviceNotFoundError: Device x was not found."))
        self.assertIn("never finished", G["bt_plain"]("TimeoutError"))
        self.assertIn("refused", G["bt_plain"]("BleakDBusError: [org.bluez.Error.Failed] le-connection-abort-by-local"))
        self.assertEqual(G["bt_plain"](""), "")

    def test_port_in_use_is_named(self):
        import socket as so
        s = so.socket()
        s.bind(("127.0.0.1", G["bt_ports"]()[0]))
        s.listen(1)
        try:
            ok, why = G["hub_start"](wait=3)
        finally:
            s.close()
        self.assertFalse(ok)
        self.assertIn("already using port", why)

    def test_who_pairs(self):
        self.assertTrue(G["bt_wants_pairing"]("UV-PRO") and G["bt_wants_pairing"]("UV-50PRO"))
        self.assertFalse(G["bt_wants_pairing"]("UV-5G MINI") or G["bt_wants_pairing"]("walkie-talkie"))

    def test_windows_layer(self):
        self.assertTrue(G["BT_CAN_FORGET"])
        self.assertEqual(G["bt_ready"](), "")


class WeatherBalloons(unittest.TestCase):
    def test_reports(self):
        b = G["Balloons"]()
        b.b.clear()
        now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
        self.assertEqual(b.add(dict(serial="X1", type="RS41", lat=33.0, lon=-117.0, alt=9000, vel_v=-9, datetime=now), "NET"), "X1")
        for bad in (None, {}, dict(serial="X2"), dict(serial="X2", lat="nan", lon=1, alt=1), dict(serial="X2", lat=0, lon=0, alt=5), dict(serial="X2", lat=95, lon=0, alt=5)):
            self.assertIsNone(b.add(bad, "NET"))
        self.assertEqual(b.add(dict(id="S1", type="DFM", lat=33.1, lon=-117.0, alt=9000), "SDR"), "S1")
        b.add(dict(id="S1", type="DFM", lat=53.1, lon=-17.0, alt=9000), "SDR")          # one garbled frame must not move it
        self.assertEqual(b.b["S1"]["lat"], 33.1)
        self.assertEqual([x["serial"] for x in b.near(33.0, -117.0, 400)], ["X1", "S1"])

    def test_finds_signals(self):
        rows = ["d, t, 400050000, 406000000, 3000, 9, " + ", ".join("-25" if 400 <= i <= 402 else "-40" for i in range(1900))]
        got = G["sonde_peaks"](rows)
        self.assertEqual(len(got), 1)
        self.assertAlmostEqual(got[0], 401.253, places=2)

    def test_landing(self):
        up = [(i * 10.0, 33.0, -117.0 + i * 0.001, 1000.0 + i * 50) for i in range(400)]
        self.assertIsNone(G["sonde_guess"](up[:100], 6000, True))                          # too low to say
        la, lo, t = G["sonde_guess"](up, up[-1][3], False)
        self.assertTrue(abs(la - 33.0) < 0.01 and up[-1][2] < lo < up[-1][2] + 1 and 600 < t < 4000)

    def test_decoders(self):
        import zipfile
        names = {n + ".exe" for _, n, _ in G["SONDE_TYPES"].values()} | {"dft_detect.exe"}
        self.assertEqual(names, set(os.listdir(os.path.join(HERE, "bin", "sonde"))))
        self.assertIsNone(zipfile.ZipFile(os.path.join(HERE, "bin", "sonde-src.zip")).testzip())


if __name__ == "__main__":
    unittest.main(verbosity=1, warnings="ignore")
