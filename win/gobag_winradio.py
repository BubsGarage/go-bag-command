#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Go Bag Command for Windows: three small radio services that Linux gets from other programs.

    gobag_winradio.py eas                   weather-radio alerts (SAME) from 22050 Hz sound on standard input; prints what multimon-ng prints
    gobag_winradio.py adsb OUTFOLDER        aircraft from an RTL-SDR (through rtl_adsb), written as aircraft.json like readsb does
    gobag_winradio.py gpsd COMx             a GPS receiver's position on port 2947, the way gpsd serves it
"""
import json, math, os, re, socket, subprocess, sys, threading, time


# ---------------------------------------------------------------- weather radio alerts (EAS / SAME)
class Same:
    """SAME data: 520.83 baud, a 1 is 2083.3 Hz and a 0 is 1562.5 Hz, 8-bit characters with the low bit first, after 16 bytes of 0xAB."""
    BAUD, MARK, SPACE = 520.0 + 5.0 / 6, 2083.0 + 1.0 / 3, 1562.5

    def __init__(self, rate=22050, out=print):
        import numpy as np
        self.np, self.rate, self.out = np, rate, out
        self.n = int(round(rate / self.BAUD))                       # samples in one bit
        t = np.arange(self.n) / float(rate)
        self.ref = [np.cos(2 * np.pi * f * t) - 1j * np.sin(2 * np.pi * f * t) for f in (self.MARK, self.SPACE)]
        self.tail = np.zeros(self.n - 1)
        self.phase, self.prev = 0.0, 0.0
        self.step = self.BAUD / rate
        self.reg, self.sync, self.bits, self.text = 0, False, 0, ""

    def feed(self, raw):
        np = self.np
        x = np.concatenate([self.tail, np.frombuffer(raw, dtype="<i2").astype(float)])
        if len(x) < self.n:
            self.tail = x
            return
        self.tail = x[-(self.n - 1):]
        m, s = [np.hypot(np.convolve(x, r.real[::-1], "valid"), np.convolve(x, r.imag[::-1], "valid")) for r in self.ref]
        soft = (m - s) / (m + s + 1e-9)
        prev, ph, step = self.prev, self.phase, self.step
        for v in soft.tolist():                                    # a bit clock that follows the zero crossings
            if (v > 0) != (prev > 0):
                ph += 0.12 * (0.5 - ph) if ph < 1 else 0
            prev = v
            ph += step
            if ph >= 1.0:
                ph -= 1.0
                self.bit(v > 0)
        self.prev, self.phase = prev, ph

    def bit(self, b):
        self.reg = (self.reg >> 1) | (0x80000000 if b else 0)
        if not self.sync:
            if self.reg == 0xABABABAB:
                self.sync, self.bits, self.text = True, 0, ""
            return
        self.bits += 1
        if self.bits < 8:
            return
        self.bits, c = 0, self.reg >> 24
        if c == 0xAB and not self.text:
            return                                                 # still in the preamble
        ch = chr(c)
        if 32 <= c < 127 and len(self.text) < 268:
            self.text += ch
            if self.text == "NNNN" or (self.text.startswith("ZCZC") and re.search(r"\+\d{4}-\d{7}-[^-]{1,8}-$", self.text)):
                self.done()
            elif len(self.text) >= 4 and self.text[:4] not in ("ZCZC", "NNNN"):
                self.sync = False
        else:
            self.done()

    def done(self):
        self.sync = False
        if self.text == "NNNN" or (self.text.startswith("ZCZC") and len(self.text) > 20):
            self.out("EAS: " + self.text)


def eas_main():
    if sys.platform == "win32":
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
    d, odd = Same(out=lambda t: print(t, flush=True)), b""
    while True:
        b = sys.stdin.buffer.read1(8192)
        if not b:
            return 0
        b = odd + b
        cut = len(b) // 2 * 2
        b, odd = b[:cut], b[cut:]
        if b:
            d.feed(b)


# ---------------------------------------------------------------- aircraft (ADS-B, 1090 MHz)
CRC_POLY = 0xFFF409
CHARS = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ##### ###############0123456789######"


def crc(msg, bits):
    """What is left after dividing by the Mode S polynomial: 0 for an undamaged ADS-B message."""
    v = msg
    for i in range(bits - 24):
        if v & (1 << (bits - 1 - i)):
            v ^= (CRC_POLY | 1 << 24) << (bits - 25 - i)
    return v & 0xFFFFFF


def cpr_nl(lat):
    if abs(lat) >= 87:
        return 1 if abs(lat) > 87 else 2
    if lat == 0:
        return 59
    a = 1 - (1 - math.cos(math.pi / 30)) / math.cos(math.radians(abs(lat))) ** 2
    return int(math.floor(2 * math.pi / math.acos(a)))


def cpr_global(even, odd, newest_odd):
    """Position from one even and one odd message (17-bit numbers) -> (lat, lon) or None when they don't belong together."""
    (ya, xa), (yb, xb) = [(y / 131072.0, x / 131072.0) for y, x in (even, odd)]
    j = math.floor(59 * ya - 60 * yb + 0.5)
    lat0, lat1 = 6.0 * (j % 60 + ya), 360.0 / 59 * (j % 59 + yb)
    lat0, lat1 = [v - 360 if v >= 270 else v for v in (lat0, lat1)]
    if not (-90 <= lat0 <= 90 and -90 <= lat1 <= 90) or cpr_nl(lat0) != cpr_nl(lat1):
        return None
    lat = lat1 if newest_odd else lat0
    nl = cpr_nl(lat)
    ni = max(nl - (1 if newest_odd else 0), 1)
    m = math.floor(xa * (nl - 1) - xb * nl + 0.5)
    lon = 360.0 / ni * (m % ni + (xb if newest_odd else xa))
    return lat, lon - 360 if lon >= 180 else lon


def cpr_local(y, x, odd, rlat, rlon):
    """Position from one message, when the aircraft was near (rlat, rlon) a moment ago."""
    y, x = y / 131072.0, x / 131072.0
    dlat = 360.0 / (59 if odd else 60)
    lat = dlat * (math.floor(rlat / dlat) + math.floor(0.5 + (rlat % dlat) / dlat - y) + y)
    dlon = 360.0 / max(cpr_nl(lat) - (1 if odd else 0), 1)
    return lat, dlon * (math.floor(rlon / dlon) + math.floor(0.5 + (rlon % dlon) / dlon - x) + x)


def ac12(v):
    """12-bit altitude field -> feet, or None (0 = not given; the old 100-foot code is rare and left out)."""
    if not v or not v & 0x10:
        return None
    return ((v & 0xFE0) >> 1 | (v & 0xF)) * 25 - 1000


class Aircraft:
    def __init__(self, home=None):
        self.ac, self.count, self.home = {}, 0, home

    def message(self, hexmsg, now=None):
        """One message as hex. -> True if it was a good ADS-B message."""
        now = now or time.time()
        if len(hexmsg) != 28:
            return False
        v = int(hexmsg, 16)
        df = v >> 107
        if df not in (17, 18) or crc(v, 112):
            return False
        icao, me = "%06x" % (v >> 80 & 0xFFFFFF), v >> 24 & (1 << 56) - 1
        a = self.ac.setdefault(icao, dict(hex=icao, messages=0, _cpr={}))
        a["messages"] += 1
        a["_t"] = now
        self.count += 1
        tc, sub = me >> 51, me >> 48 & 7
        if 1 <= tc <= 4:
            a["flight"] = "".join(CHARS[me >> s & 63] for s in range(42, -1, -6)).replace("#", "").ljust(8)[:8]
        elif tc in range(9, 19) or tc in range(20, 23):
            alt = me >> 36 & 0xFFF
            if tc < 19:
                f = ac12(alt)
                if f is not None:
                    a["alt_baro"] = f
            self.position(a, me >> 34 & 1, me >> 17 & 0x1FFFF, me & 0x1FFFF, now)
        elif 5 <= tc <= 8:
            a["alt_baro"] = "ground"
        elif tc == 19 and sub in (1, 2):
            ew, ns = me >> 32 & 0x3FF, me >> 21 & 0x3FF
            if ew and ns:
                k = 4 if sub == 2 else 1
                vx = (ew - 1) * k * (-1 if me >> 42 & 1 else 1)
                vy = (ns - 1) * k * (-1 if me >> 31 & 1 else 1)
                a["gs"], a["track"] = round(math.hypot(vx, vy), 1), round(math.degrees(math.atan2(vx, vy)) % 360, 1)
            vr = me >> 10 & 0x1FF
            if vr:
                a["baro_rate" if me >> 20 & 1 else "geom_rate"] = (vr - 1) * 64 * (-1 if me >> 19 & 1 else 1)
        elif tc == 28 and sub == 1:
            i = me >> 32 & 0x1FFF                                  # squawk bits: C1 A1 C2 A2 C4 A4 x B1 D1 B2 D2 B4 D4
            g = lambda *p: sum((i >> b & 1) << n for n, b in enumerate(p))
            a["squawk"] = "%d%d%d%d" % (g(11, 9, 7), g(5, 3, 1), g(12, 10, 8), g(4, 2, 0))
            e = me >> 45 & 7
            a["emergency"] = ("none", "general", "lifeguard", "minfuel", "nordo", "unlawful", "downed", "reserved")[e]
        return True

    def position(self, a, odd, y, x, now):
        a["_cpr"][odd] = (y, x, now)
        e, o = a["_cpr"].get(0), a["_cpr"].get(1)
        pos = None
        if a.get("lat") is not None and now - a.get("_pt", 0) < 60:
            pos = cpr_local(y, x, odd, a["lat"], a["lon"])
            if abs(pos[0] - a["lat"]) > 1 or abs(pos[1] - a["lon"]) > 1.5:
                pos = None
        if pos is None and e and o and abs(e[2] - o[2]) < 10:
            pos = cpr_global(e[:2], o[:2], odd)
            if pos and self.home and (abs(pos[0] - self.home[0]) > 8 or abs((pos[1] - self.home[1] + 180) % 360 - 180) > 12):
                pos = None                                         # farther than anyone can hear: a mix-up
        if pos:
            a["lat"], a["lon"], a["_pt"] = round(pos[0], 6), round(pos[1], 6), now

    def snapshot(self, now=None):
        now = now or time.time()
        for k in [k for k, a in self.ac.items() if now - a["_t"] > 300]:
            del self.ac[k]
        out = []
        for a in list(self.ac.values()):
            if now - a["_t"] > 60 or a["messages"] < 2:
                continue
            d = {k: v for k, v in a.items() if not k.startswith("_")}
            d["seen"] = round(now - a["_t"], 1)
            if "_pt" in a:
                d["seen_pos"] = round(now - a["_pt"], 1)
            out.append(d)
        return dict(now=now, messages=self.count, aircraft=out)


def write_json(path, d):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    for _ in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:                                    # the radar screen is reading it right now
            time.sleep(0.02)


def adsb_main(out, home=None, cmd=("rtl_adsb",)):
    os.makedirs(out, exist_ok=True)
    p = subprocess.Popen(list(cmd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=sys.stderr)
    air = Aircraft(home)
    rec = dict(version="gobag", refresh=1000)
    if home:
        rec.update(lat=home[0], lon=home[1])
    write_json(out + "/receiver.json", rec)

    def writer():
        while p.poll() is None:
            write_json(out + "/aircraft.json", air.snapshot())
            time.sleep(1)
    threading.Thread(target=writer, daemon=True).start()
    for line in p.stdout:
        m = re.search(rb"\*([0-9A-Fa-f]+);", line)
        if m:
            air.message(m.group(1).decode())
    write_json(out + "/aircraft.json", air.snapshot())
    return p.wait()


# ---------------------------------------------------------------- GPS
class Nmea:
    """Turns a GPS receiver's text sentences into the two kinds of report gpsd gives: TPV (position) and SKY (satellites)."""

    def __init__(self, device=""):
        self.dev, self.tpv, self.view, self.used, self.dop, self.good = device, {}, {}, {}, {}, 0
        self.parts = {}

    @staticmethod
    def degs(v, h):
        if not v or not h:
            return None
        d = int(float(v) / 100)
        d += (float(v) - d * 100) / 60
        return round(-d if h in "SW" else d, 8)

    def line(self, s):
        """One sentence -> list of reports to send out."""
        m = re.match(r"\$(\w{2})(\w{3}),([^*]*)\*([0-9A-Fa-f]{2})", s.strip())
        if not m:
            return []
        c = 0
        for ch in s.strip()[1:s.strip().index("*")]:
            c ^= ord(ch)
        if c != int(m.group(4), 16):
            return []
        self.good += 1
        talker, kind, f = m.group(1), m.group(2), m.group(3).split(",")
        num = lambda i, k=1.0: float(f[i]) * k if len(f) > i and f[i] else None
        try:
            if kind == "RMC":
                ok = len(f) > 8 and f[1] == "A"
                self.tpv.update(speed=num(6, 0.514444), track=num(7))
                if ok:
                    self.tpv.update(lat=self.degs(f[2], f[3]), lon=self.degs(f[4], f[5]),
                                    time="20%s-%s-%sT%s:%s:%s.000Z" % (f[8][4:6], f[8][2:4], f[8][:2], f[0][:2], f[0][2:4], f[0][4:6]))
                return [self.report(ok)]
            if kind == "GGA" and len(f) > 8:
                self.tpv.update(altMSL=num(8), alt=num(8))
                if f[7]:
                    self.dop["hdop"] = float(f[7])
            elif kind == "GSA" and len(f) > 16:
                self.tpv["_mode"] = int(f[1] or 1)
                sys_ = f[17] if len(f) > 17 else talker
                self.used[sys_] = {int(x) for x in f[2:14] if x}
                self.dop.update({k: float(f[i]) for k, i in (("pdop", 14), ("hdop", 15), ("vdop", 16)) if f[i]})
            elif kind == "GSV" and len(f) > 2:
                n, i = int(f[0]), int(f[1])
                cur = self.parts.setdefault(talker, []) if i > 1 else self.parts.__setitem__(talker, []) or self.parts[talker]
                for k in range(3, len(f) - 3, 4):
                    if f[k]:
                        cur.append(dict(PRN=int(f[k]), el=float(f[k + 1] or 0), az=float(f[k + 2] or 0), ss=float(f[k + 3] or 0)))
                if i == n:
                    self.view[talker] = cur
                    return [self.sky()]
        except (ValueError, IndexError):
            pass
        return []

    def report(self, ok):
        d = {"class": "TPV", "device": self.dev, "mode": max(2, self.tpv.get("_mode", 2)) if ok else 1}
        for k in ("time", "lat", "lon", "alt", "altMSL", "speed", "track"):
            if ok and self.tpv.get(k) is not None:
                d[k] = self.tpv[k]
        if ok and self.dop.get("hdop"):
            d["epx"] = d["epy"] = round(self.dop["hdop"] * 5, 1)
            d["eph"] = round(self.dop["hdop"] * 7, 1)
        return d

    def sky(self):
        used = set().union(*self.used.values()) if self.used else set()
        sats = [dict(s, used=s["PRN"] in used) for v in self.view.values() for s in v]
        return dict({"class": "SKY", "device": self.dev, "satellites": sats, "nSat": len(sats), "uSat": sum(s["used"] for s in sats)}, **self.dop)


def gps_find_baud(ser, bauds=(9600, 4800, 38400, 115200, 57600, 19200), wait=2.5):
    """Listen at each usual speed until real GPS sentences arrive."""
    for b in bauds:
        ser.baudrate = b
        ser.reset_input_buffer()
        n, end, buf = Nmea(), time.time() + wait, b""
        while time.time() < end:
            buf += ser.read(256)
            while b"\n" in buf:
                ln, buf = buf.split(b"\n", 1)
                n.line(ln.decode("ascii", "replace"))
            if n.good >= 2:
                return b
    return None


class GpsServer:
    def __init__(self, port=2947):
        self.clients, self.last, self.lock = [], {}, threading.Lock()
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", port))
        self.srv.listen(8)
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            c, _ = self.srv.accept()
            threading.Thread(target=self.client, args=(c,), daemon=True).start()

    def client(self, c):
        try:
            c.sendall(b'{"class":"VERSION","release":"gobag","proto_major":3,"proto_minor":14}\r\n')
            while True:
                d = c.recv(1024)
                if not d:
                    break
                if b"WATCH" in d:
                    with self.lock:
                        for r in self.last.values():
                            c.sendall((json.dumps(r) + "\r\n").encode())
                        if c not in self.clients:
                            self.clients.append(c)
        except OSError:
            pass
        with self.lock:
            if c in self.clients:
                self.clients.remove(c)

    def send(self, r):
        line = (json.dumps(r) + "\r\n").encode()
        with self.lock:
            self.last[r["class"]] = r
            for c in list(self.clients):
                try:
                    c.sendall(line)
                except OSError:
                    self.clients.remove(c)


def gpsd_main(port):
    import serial
    srv = GpsServer()                                              # (stops here if one is already running)
    while True:
        try:
            with serial.Serial(port, 9600, timeout=0.3) as ser:
                b = gps_find_baud(ser)
                if not b:
                    print("no GPS sentences heard on", port, flush=True)
                    time.sleep(5)
                    continue
                print("GPS on %s at %d baud" % (port, b), flush=True)
                n, buf = Nmea(port), b""
                srv.send({"class": "DEVICES", "devices": [{"path": port, "driver": "NMEA0183", "bps": b}]})
                quiet_since = time.time()
                while time.time() - quiet_since < 10:
                    d = ser.read(ser.in_waiting or 1)
                    if d:
                        quiet_since = time.time()
                    buf += d
                    while b"\n" in buf:
                        ln, buf = buf.split(b"\n", 1)
                        for r in n.line(ln.decode("ascii", "replace")):
                            srv.send(r)
        except (OSError, serial.SerialException) as ex:
            print("GPS: %s" % ex, flush=True)
            time.sleep(5)


def main():
    a = sys.argv[1:]
    if a[:1] == ["eas"]:
        return eas_main()
    if a[:1] == ["adsb"] and len(a) > 1:
        return adsb_main(a[1], (float(a[2]), float(a[3])) if len(a) > 3 else None)
    if a[:1] == ["gpsd"] and len(a) > 1:
        return gpsd_main(a[1])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
