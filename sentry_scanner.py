"""Sentry Scanner: a receive-only Wi-Fi and Bluetooth LE scanner for Go Bag Command.

It lists what this computer can already hear, sorts each device into a category with simple rules,
decodes a few broadcasts (Apple Find My, Google Find Hub, the shared tracker format, tire sensors,
drone Remote ID), remembers what is normal at a place (a baseline) and raises alerts.

Standard library only. Bluetooth scanning uses `bleak` when it is installed; Wi-Fi uses NetworkManager (nmcli).
Nothing here ever connects to, or sends anything to, the devices it hears.

Written by Hamer Radio Labs. The rules (sentry_rules.json) match on public identifiers and are best guesses.
"""
import asyncio
import csv
import json
import os
import re
import shutil
import struct
import subprocess
import threading
import time

HOME = os.path.expanduser("~")
CFG_DIR = HOME + "/.config/gobag"
CONFIG_PATH = CFG_DIR + "/sentry.json"
SESSION_DIR = CFG_DIR + "/sentry-sessions"

CATEGORIES = [
    "Trackers", "Beacons", "Store tech", "Wearables", "CCTV & ALPR", "Drones",
    "Hacking tools", "Emergency vehicles", "Vehicles", "Fleet", "Infrastructure", "Smart glasses", "Audio",
    "Cameras", "Thermostats", "Smart locks", "Health", "Smart home", "Power & solar", "Mobility",
    "Pets & kids", "Gaming & VR", "Networks", "Mesh & LoRa", "Ham & radio gear",
    "Tactical gear", "Phones & computers", "Other",
]
UNKNOWN = "Unknown"
SAFETY_FIRST = ["Trackers", "Emergency vehicles", "CCTV & ALPR", "Drones", "Fleet", "Hacking tools", "Tactical gear"]
CODES = {
    "Trackers": "TRK", "Beacons": "BCN", "Store tech": "STR", "Wearables": "WBL", "CCTV & ALPR": "CTV", "Drones": "UAS",
    "Hacking tools": "HAK", "Emergency vehicles": "EMV", "Vehicles": "VEH", "Fleet": "FLT", "Infrastructure": "INF",
    "Smart glasses": "GLS", "Audio": "AUD", "Cameras": "CAM", "Thermostats": "THR", "Smart locks": "LCK", "Health": "HLT",
    "Smart home": "HOM", "Power & solar": "PWR", "Mobility": "MOB", "Pets & kids": "PET", "Gaming & VR": "GAM",
    "Networks": "NET", "Mesh & LoRa": "MSH", "Ham & radio gear": "HAM", "Tactical gear": "TAC",
    "Phones & computers": "PHN", "Other": "OTH", UNKNOWN: "UNK",
}
DEFAULT_ALERT_CATS = ["Trackers", "Drones", "Emergency vehicles", "Hacking tools"]
TRACKER_AWAY_TAGS = ("findmy-airtag-away", "findmy-accessory-away", "findhub-away", "dult-away")


def display_order():
    rest = sorted((c for c in CATEGORIES if c not in SAFETY_FIRST), key=str.lower)
    return SAFETY_FIRST + rest


# ---------------------------------------------------------------- BLE company names (a short list of common ones)

COMPANIES = {
    0x0006: "Microsoft", 0x000F: "Broadcom", 0x001D: "Qualcomm", 0x0002: "Intel", 0x0003: "IBM", 0x004C: "Apple",
    0x0059: "Nordic Semiconductor", 0x0075: "Samsung", 0x0087: "Garmin", 0x00E0: "Google", 0x0157: "Huami (Amazfit)",
    0x0171: "Amazon", 0x01D7: "Qingdao Yeelink (Xiaomi)", 0x038F: "Xiaomi", 0x02E5: "Espressif", 0x0499: "Ruuvi",
    0x0969: "Woan Technology (SwitchBot)", 0x0100: "TPMS sensor", 0x00D2: "Dialog Semiconductor",
    0x0131: "Cypress", 0x0046: "MediaTek", 0x0030: "ST Microelectronics", 0x000D: "Texas Instruments",
    0x0077: "Nike", 0x0078: "Nike", 0x0182: "Logitech", 0x01DA: "Logitech", 0x0301: "Tile", 0x067C: "Tile",
    0x0A12: "Cambridge Silicon Radio", 0x00FF: "Sennheiser", 0x012D: "Sony",
    0x0310: "Sonos", 0x0194: "Fitbit", 0x01F2: "Fitbit", 0x0553: "Bose", 0x009E: "Bose", 0x0105: "Bluetooth SIG",
    0xEC88: "Govee", 0x0822: "Adafruit", 0x0A8B: "Meta",
}

# ---------------------------------------------------------------- rules

K_NAME_EXACT, K_NAME_PREFIX, K_NAME_CONTAINS, K_NAME_WORD, K_VENDOR, K_ADDR, K_COMPANY, K_SERVICE, K_TAG = range(9)
KIND_PREFIX = [("Name is exactly", "name="), ("Name starts with", "name^"), ("Name contains", "name*"),
               ("Name has the word", "word:"), ("Vendor contains", "vendor:"), ("Address starts with", "addr:"),
               ("BLE company ID", "company:"), ("BLE service UUID", "service:")]


def norm_uuid(s):
    t = s.strip().lower().replace("0x", "")
    if re.fullmatch(r"[0-9a-f]{4}", t):
        return "0000" + t + "-0000-1000-8000-00805f9b34fb"
    if re.fullmatch(r"[0-9a-f]{8}", t):
        return t + "-0000-1000-8000-00805f9b34fb"
    if re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", t):
        return t
    return None


def parse_cond(s):
    """(kind, text, company, first_byte, raw) or None when the condition can't be understood."""
    if not isinstance(s, str):
        return None
    low = s.lower()
    try:
        for pre, kind in (("name=", K_NAME_EXACT), ("name^", K_NAME_PREFIX), ("name*", K_NAME_CONTAINS),
                          ("word:", K_NAME_WORD), ("vendor:", K_VENDOR), ("tag:", K_TAG)):
            if low.startswith(pre):
                t = s[len(pre):].strip().lower()
                return (kind, t, 0, -1, s) if t else None
        if low.startswith("addr:"):
            h = s[5:].strip().lower().replace(":", "").replace("-", "").replace(" ", "")
            return (K_ADDR, h, 0, -1, s) if len(h) >= 2 and re.fullmatch(r"[0-9a-f]+", h) else None
        if low.startswith("company:"):
            p = s[8:].strip().split(":")
            cid = int(p[0].strip().lower().replace("0x", ""), 16)
            fb = int(p[1].strip(), 16) if len(p) > 1 else -1
            return (K_COMPANY, "", cid, fb, s)
        if low.startswith("service:"):
            u = norm_uuid(s[8:])
            return (K_SERVICE, u, 0, -1, s) if u else None
    except ValueError:
        return None
    return None


class Rule:
    __slots__ = ("name", "cat", "radio", "fallback", "custom", "on", "conds", "raw")

    def __init__(self, o, custom=False):
        self.name = str(o["name"])
        self.cat = o.get("cat", "Other")
        self.radio = o.get("radio", "any")
        self.fallback = bool(o.get("fallback", False))
        self.on = bool(o.get("on", True))
        self.custom = custom
        self.conds, self.raw = [], []
        for s in o.get("match", []):
            c = parse_cond(s)
            if c:
                self.conds.append(c)
                self.raw.append(s)


def _word(hay, w):
    start = 0
    while True:
        i = hay.find(w, start)
        if i < 0:
            return False
        end = i + len(w)
        if (i == 0 or not hay[i - 1].isalnum()) and (end >= len(hay) or not hay[end].isalnum()):
            return True
        start = i + 1


class RuleSet:
    def __init__(self):
        self.builtin, self.custom = [], []
        self.version = 1

    def load_builtin(self, path):
        try:
            for o in json.load(open(path, encoding="utf-8")).get("rules", []):
                try:
                    r = Rule(o)
                    if r.conds:
                        self.builtin.append(r)
                except (KeyError, TypeError):
                    pass
        except (OSError, ValueError):
            pass
        self.version += 1

    def set_custom(self, lst):
        self.custom = []
        for o in lst or []:
            try:
                r = Rule(o, True)
                if r.conds:
                    self.custom.append(r)
            except (KeyError, TypeError):
                pass
        self.version += 1

    @staticmethod
    def _match(r, d, name, vendor, addr):
        if not r.on:
            return False
        if r.radio == "wifi" and d.kind != "wifi":
            return False
        if r.radio == "ble" and d.kind != "ble":
            return False
        for kind, text, company, fb, _raw in r.conds:
            if kind == K_NAME_EXACT and name == text:
                return True
            if kind == K_NAME_PREFIX and name.startswith(text):
                return True
            if kind == K_NAME_CONTAINS and text in name:
                return True
            if kind == K_NAME_WORD and name and _word(name, text):
                return True
            if kind == K_VENDOR and text in vendor:
                return True
            if kind == K_ADDR and not d.random_mac and addr.startswith(text):
                return True
            if kind == K_COMPANY and d.company == company and (fb < 0 or d.company_type == fb):
                return True
            if kind == K_SERVICE and text in d.services:
                return True
            if kind == K_TAG and text in d.tags:
                return True
        return False

    def classify(self, d):
        key = "%s|%s|%s|%s|%s|%s|%s|%s" % (self.version, d.name, d.vendor, d.company, d.company_type,
                                          len(d.services), d.random_mac, sorted(d.tags))
        if key == d._classkey:
            return
        d._classkey = key
        name = (d.name or "").lower()
        vendor = (d.vendor or "").lower()
        addr = d.addr.lower().replace(":", "")
        sigs, cats = [], set()
        for pool in (self.custom, self.builtin):
            for r in pool:
                if not r.fallback and self._match(r, d, name, vendor, addr):
                    sigs.append(r.name)
                    cats.add(r.cat)
        if not sigs:
            for pool in (self.custom, self.builtin):
                for r in pool:
                    if r.fallback and self._match(r, d, name, vendor, addr):
                        sigs.append(r.name)
                        cats.add(r.cat)
        if not sigs and d.kind == "wifi":
            sigs, cats = ["Wi-Fi network"], {"Networks"}          # every Wi-Fi network belongs somewhere
        d.sigs = sigs
        d.cats = sorted(cats)


def make_rule(name, cat, radio, kind_index, value):
    """A custom rule from editor fields, or None when the value doesn't make sense."""
    raw = KIND_PREFIX[kind_index][1] + value.strip()
    if not name.strip() or parse_cond(raw) is None:
        return None
    return {"name": name.strip(), "cat": cat, "radio": radio, "match": [raw], "on": True}


# ---------------------------------------------------------------- devices

class Device:
    def __init__(self, kind, addr, now):
        self.kind = kind                    # "wifi" or "ble"
        self.addr = addr
        self.key = ("W:" if kind == "wifi" else "B:") + addr
        self.name = ""
        self.vendor = ""
        self.detail = ""
        self.random_mac = False
        self.rssi = -127
        self.best = -127
        self.first = self.last = now
        self.count = 0
        self.company = -1
        self.company_type = -1
        self.services = set()
        self.tags = set()
        self.readings = {}
        self.rid = None
        self.sigs, self.cats = [], []
        self.mine = False
        self.new = False
        self._classkey = ""
        self.alerted = {}

    def label(self):
        if self.name:
            return self.name
        if self.rid and self.rid.get("uas_id"):
            return self.rid["uas_id"]
        return "(hidden network)" if self.kind == "wifi" else "(no name)"

    def category(self):
        return self.cats[0] if self.cats else UNKNOWN

    def heard(self, rssi, now):
        self.rssi = rssi
        self.best = max(self.best, rssi)
        self.last = now
        self.count += 1


# ---------------------------------------------------------------- decoders (from the published layouts)

def decode_apple(d, data):
    """Apple Find My broadcasts: type 0x12, a length, then a status byte. Best guess; check against your own AirTag."""
    if not data or len(data) < 3 or data[0] != 0x12:
        return
    length, status = data[1], data[2]
    kind = {1: "airtag", 2: "accessory", 3: "airpods"}.get((status >> 4) & 3, "apple")
    where = "away" if length >= 0x19 else "near"
    d.tags = {t for t in d.tags if not t.startswith("findmy-")}
    d.tags |= {"findmy-%s-%s" % (kind, where), "findmy-" + kind, "findmy-" + where}


def decode_eddystone(d, b):
    """Google Find Hub tags share Eddystone's UUID: frame 0x40, or 0x41 once away from the owner."""
    if b and b[0] in (0x40, 0x41):
        d.tags = {t for t in d.tags if not t.startswith("findhub-")}
        d.tags |= {"findhub-away" if b[0] == 0x41 else "findhub-near", "findhub"}


def decode_dult(d, b):
    """The shared tracker format: [network id][near-owner bit in the lowest bit of byte 1]."""
    if b and len(b) >= 2:
        d.tags = {t for t in d.tags if not t.startswith("dult-")}
        d.tags |= {"dult-near" if b[1] & 1 else "dult-away", "dult-net%d" % b[0]}


def decode_tpms(d, b):
    """Common aftermarket tire sensors: wheel byte, EA CA, address bytes, pressure (Pa) and temperature (0.01 C), battery."""
    if len(b) < 15 or b[1] != 0xEA or b[2] != 0xCA:
        return
    wheel = b[0] - 0x80
    out = {}
    if 0 <= wheel < 4:
        out["WHEEL"] = ["front left", "front right", "rear left", "rear right"][wheel]
    pa, cs = struct.unpack_from("<II", b, 6)
    kpa = pa / 1000.0
    out["PRESSURE"] = "%.1f psi (%.0f kPa)" % (kpa * 0.145038, kpa)
    c = struct.unpack_from("<i", b, 10)[0] / 100.0
    out["TEMP"] = "%.0f F (%.1f C)" % (c * 9 / 5 + 32, c)
    out["BATTERY"] = "%d%%" % b[14]
    d.readings.update(out)
    d.tags.add("tpms")


RID_STATUS = ["undeclared", "on the ground", "airborne", "EMERGENCY", "Remote ID failure"]
RID_TYPES = ["unknown", "airplane", "multirotor / helicopter", "gyroplane", "VTOL hybrid", "ornithopter", "glider", "kite",
             "free balloon", "tethered balloon", "airship", "parachute", "rocket", "tethered aircraft", "ground obstacle", "other"]


def _ascii(b, o, n):
    s = ""
    for c in b[o:o + n]:
        if c == 0:
            break
        if 0x20 <= c < 0x7F:
            s += chr(c)
    return s.strip()


def _alt(b, o):
    v = b[o] | (b[o + 1] << 8)
    return None if v == 0 else v * 0.5 - 1000


def _rid_single(d, b, o, now):
    if len(b) - o < 25:
        return False
    t = (b[o] & 0xF0) >> 4
    r = d.rid or {"uas_id": "", "ua_type": -1, "status": -1, "lat": None, "lon": None, "height": None, "alt_geo": None,
                  "speed": None, "dir": None, "op_lat": None, "op_lon": None, "self_id": "", "operator_id": "", "emerg_at": 0}
    if t == 0:                                          # Basic ID
        r["ua_type"] = b[o + 1] & 0x0F
        i = _ascii(b, o + 2, 20)
        if i:
            r["uas_id"] = i
    elif t == 1:                                        # Location / vector
        flags = b[o + 1]
        r["status"] = (flags & 0xF0) >> 4
        west, big = bool(flags & 2), bool(flags & 1)
        dr = b[o + 2]
        if dr <= 179:
            r["dir"] = dr + (180 if west else 0)
        sp = b[o + 3]
        r["speed"] = None if sp == 255 else (sp * 0.75 + 255 * 0.25 if big else sp * 0.25)
        la, lo = struct.unpack_from("<ii", b, o + 5)
        if la or lo:
            r["lat"], r["lon"] = la * 1e-7, lo * 1e-7
        r["alt_geo"] = _alt(b, o + 15)
        r["height"] = _alt(b, o + 17)
        if r["status"] == 3 and not r["emerg_at"]:
            r["emerg_at"] = now
    elif t == 3:                                        # Self-ID (free text)
        r["self_id"] = _ascii(b, o + 2, 23)
    elif t == 4:                                        # System: where the pilot is
        la, lo = struct.unpack_from("<ii", b, o + 2)
        if la or lo:
            r["op_lat"], r["op_lon"] = la * 1e-7, lo * 1e-7
    elif t == 5:                                        # Operator ID
        r["operator_id"] = _ascii(b, o + 2, 20)
    elif t != 2:
        return False
    d.rid = r
    d.tags.add("remoteid")
    return True


def decode_remote_id(d, sd, now=None):
    """Bluetooth service data on UUID 0xFFFA = [0x0D][counter][one message or a message pack]."""
    now = now or time.time()
    if not sd or len(sd) < 4 or sd[0] != 0x0D:
        return False
    off = 2
    if (sd[off] & 0xF0) >> 4 == 0xF:                    # message pack: size, count, then messages
        if len(sd) - off < 3 or sd[off + 1] != 25:
            return False
        any_ = False
        for i in range(sd[off + 2]):
            at = off + 3 + i * 25
            if at + 25 > len(sd):
                break
            any_ |= _rid_single(d, sd, at, now)
        return any_
    return _rid_single(d, sd, off, now)


def rid_summary(r):
    s = "DRONE EMERGENCY" if r.get("status") == 3 else "DRONE"
    if r.get("height") is not None:
        s += " - %d ft up" % round(r["height"] * 3.28084)
    elif r.get("status") == 1:
        s += " - on the ground"
    if r.get("speed") and r["speed"] >= 0.5:
        s += " - %d mph" % round(r["speed"] * 2.23694)
    if r.get("lat") is None:
        s += " - no position yet"
    return s


# ---------------------------------------------------------------- Wi-Fi vendor names (IEEE list, if this computer has it)

_OUI = {}
_OUI_TRIED = [False]


def oui_vendor(addr):
    if not _OUI_TRIED[0]:
        _OUI_TRIED[0] = True
        for p in ("/usr/share/ieee-data/oui.txt", "/var/lib/ieee-data/oui.txt", "/usr/share/misc/oui.txt"):
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    for line in f:
                        m = re.match(r"^([0-9A-Fa-f]{2}-[0-9A-Fa-f]{2}-[0-9A-Fa-f]{2})\s+\(hex\)\s+(.+?)\s*$", line)
                        if m:
                            _OUI[m.group(1).replace("-", "").upper()] = m.group(2)
                break
            except OSError:
                continue
    return _OUI.get(addr.replace(":", "").upper()[:6], "")


def is_random_mac(addr):
    try:
        return bool(int(addr[:2], 16) & 2)            # locally administered = private / randomized
    except ValueError:
        return False


# ---------------------------------------------------------------- nmcli

def split_nmcli(line):
    parts = re.split(r"(?<!\\):", line)
    return [p.replace("\\:", ":").replace("\\\\", "\\") for p in parts]


def parse_wifi_list(text):
    """Rows of `nmcli -t -f BSSID,SSID,CHAN,FREQ,SIGNAL,SECURITY dev wifi list`."""
    out = []
    for line in text.splitlines():
        p = split_nmcli(line)
        if len(p) < 6 or not re.fullmatch(r"[0-9A-Fa-f:]{17}", p[0]):
            continue
        try:
            sig = int(p[4])
        except ValueError:
            continue
        try:
            mhz = int(re.sub(r"\D", "", p[3]) or 0)
        except ValueError:
            mhz = 0
        band = "6 GHz" if mhz >= 5925 else "5 GHz" if mhz >= 4900 else "2.4 GHz" if mhz else ""
        out.append({"bssid": p[0].upper(), "ssid": p[1], "chan": p[2], "band": band,
                    "rssi": int(sig / 2 - 100), "sec": p[5] or "open"})
    return out


# ---------------------------------------------------------------- the scanner

class Sentry:
    MAX_DEVICES = 4000

    def __init__(self, rules_path=None, config_path=CONFIG_PATH):
        self.config_path = config_path
        self.lock = threading.RLock()
        self.devs = {}
        self.rules = RuleSet()
        self.rules.load_builtin(rules_path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "sentry_rules.json"))
        self.stop_ev = threading.Event()
        self.paused = False
        self.threads = []
        self.ble_note = "not started"
        self.wifi_note = "not started"
        self.ble_heard = 0
        self.wifi_scans = 0
        self.alerts = []                   # newest last: {"t","level","text","key"}
        self.new_alerts = 0                # since the screen last looked
        self.started = time.time()
        self.cfg = {"baselines": {}, "active": None, "mine": [], "rules": [], "alert_cats": list(DEFAULT_ALERT_CATS),
                    "beep": True, "wifi_every": 12}
        self.learning = None
        self._ls_name = None
        self._ls = set()
        self.load_config()

    # ---- settings
    def load_config(self):
        try:
            d = json.load(open(self.config_path))
            if isinstance(d, dict):
                self.cfg.update(d)
        except (OSError, ValueError):
            pass
        self.rules.set_custom(self.cfg.get("rules"))

    def save_config(self):
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            tmp = self.config_path + ".tmp"
            json.dump(self.cfg, open(tmp, "w"), indent=1)
            os.replace(tmp, self.config_path)
        except OSError:
            pass

    # ---- devices
    def upsert(self, kind, addr, now=None):
        now = now or time.time()
        key = ("W:" if kind == "wifi" else "B:") + addr
        with self.lock:
            d = self.devs.get(key)
            if d is None:
                if len(self.devs) >= self.MAX_DEVICES:
                    self._prune(now, force=True)
                d = self.devs[key] = Device(kind, addr, now)
                d.mine = key in set(self.cfg.get("mine", []))
            return d

    def _prune(self, now, force=False):
        gone = [k for k, d in self.devs.items() if d.random_mac and not d.mine and now - d.last > (300 if force else 1200)]
        for k in gone:
            del self.devs[k]
        if force and len(self.devs) >= self.MAX_DEVICES:
            for k, d in sorted(self.devs.items(), key=lambda kv: kv[1].last)[:200]:
                if not d.mine:
                    del self.devs[k]

    def on_wifi(self, rows, now=None):
        now = now or time.time()
        with self.lock:
            for r in rows:
                d = self.upsert("wifi", r["bssid"], now)
                d.name = r["ssid"]
                d.random_mac = is_random_mac(r["bssid"])
                d.vendor = oui_vendor(r["bssid"]) or d.vendor
                d.detail = "%s ch %s %s" % (r["band"], r["chan"], r["sec"])
                d.heard(r["rssi"], now)
                self._after(d, now)
            self.wifi_scans += 1

    def on_ble(self, addr, name, rssi, mfr, svc_data, svc_uuids, random_addr=None, now=None):
        """One advertisement: mfr = {company id: bytes}, svc_data = {uuid: bytes}, svc_uuids = [uuid]."""
        now = now or time.time()
        with self.lock:
            self.ble_heard += 1
            d = self.upsert("ble", addr.upper(), now)
            d.heard(rssi, now)
            if random_addr is None:
                random_addr = bool(re.match(r"[0-9A-Fa-f]{2}", addr)) and (int(addr[:2], 16) & 0xC0) in (0x40, 0xC0)   # best guess when the system doesn't say
            d.random_mac = bool(random_addr)
            if name and name.strip():
                d.name = name.strip()
            if mfr:
                cid = next(iter(mfr))
                data = bytes(mfr[cid] or b"")
                d.company, d.company_type = cid, (data[0] if data else -1)
                if cid == 0x004C:
                    decode_apple(d, data)
                if cid == 0x0100:
                    decode_tpms(d, data)
                for c2, dat2 in mfr.items():
                    if c2 == 0x0100 and c2 != cid:
                        decode_tpms(d, bytes(dat2 or b""))
                d.vendor = COMPANIES.get(cid, d.vendor)
            for u in svc_uuids or []:
                d.services.add(str(u).lower())
            for u, b in (svc_data or {}).items():
                u = str(u).lower()
                d.services.add(u)
                b = bytes(b or b"")
                if u.startswith("0000feaa"):
                    decode_eddystone(d, b)
                elif u.startswith("0000fcb2"):
                    decode_dult(d, b)
                elif u.startswith("0000fffa"):
                    decode_remote_id(d, b, now)
            self._after(d, now)

    def _after(self, d, now):
        self.rules.classify(d)
        if self.learning and not d.random_mac:
            self._learn_set().add(d.key)
        self._evaluate(d, now)

    # ---- baseline
    def _learn_set(self):
        if self._ls_name != self.learning:
            self._ls_name = self.learning
            self._ls = set(self.cfg["baselines"].get(self.learning, {}).get("keys", []))
        return self._ls

    def start_learning(self, name):
        with self.lock:
            self.cfg["baselines"].setdefault(name, {"keys": [], "at": time.time()})
            self.learning = name
            self._ls_name = None
            for d in list(self.devs.values()):
                if not d.random_mac:
                    self._learn_set().add(d.key)

    def stop_learning(self):
        with self.lock:
            if self.learning:
                b = self.cfg["baselines"].get(self.learning)
                if b is not None:
                    b["keys"] = sorted(self._learn_set())
                    b["at"] = time.time()
                if not self.cfg.get("active"):
                    self.cfg["active"] = self.learning
            self.learning = None
            self._ls_name = None
            self.save_config()

    def set_active(self, name):
        with self.lock:
            self.cfg["active"] = name if name in self.cfg["baselines"] else None
            self.save_config()

    def delete_baseline(self, name):
        with self.lock:
            self.cfg["baselines"].pop(name, None)
            if self.cfg.get("active") == name:
                self.cfg["active"] = None
            if self.learning == name:
                self.learning = None
            self.save_config()

    def new_keys(self):
        """Keys of devices that are not in the active baseline (fixed addresses only)."""
        with self.lock:
            b = self.cfg["baselines"].get(self.cfg.get("active") or "")
            if not b:
                return set()
            known = set(b["keys"])
            return {k for k, d in self.devs.items() if not d.random_mac and k not in known}

    # ---- mine
    def toggle_mine(self, key):
        with self.lock:
            d = self.devs.get(key)
            mine = set(self.cfg.get("mine", []))
            if key in mine:
                mine.discard(key)
            else:
                mine.add(key)
            self.cfg["mine"] = sorted(mine)
            if d:
                d.mine = key in mine
            self.save_config()
            return key in mine

    # ---- alerts
    def alert(self, d, kind, level, text, cooldown, now):
        last = d.alerted.get(kind, 0)
        if now - last < cooldown:
            return
        d.alerted[kind] = now
        self.alerts.append({"t": now, "level": level, "text": text, "key": d.key})
        del self.alerts[:-300]
        self.new_alerts += 1

    def _evaluate(self, d, now):
        if d.mine:
            return                                      # your own devices never alert
        acats = set(self.cfg.get("alert_cats") or [])
        who = "%s%s" % (d.label(), (" (" + d.vendor + ")") if d.vendor else "")
        if "Trackers" in acats and any(t in d.tags for t in TRACKER_AWAY_TAGS):
            self.alert(d, "tracker", 2, "TRACKER away from its owner: %s, %d dBm" % (who, d.rssi), 1800, now)
        if "Drones" in acats and d.rid:
            lvl = 3 if d.rid.get("status") == 3 else 2
            self.alert(d, "drone", lvl, "%s: %s" % (rid_summary(d.rid), d.rid.get("uas_id") or d.addr), 300, now)
        for c in d.cats:
            if c in acats and c not in ("Trackers", "Drones"):
                self.alert(d, "cat:" + c, 1, "%s: %s, %d dBm" % (c, who, d.rssi), 3600, now)

    # ---- views
    def snapshot(self, cat=None, radio=None, text="", sort="signal", only_new=False, now=None):
        now = now or time.time()
        new = self.new_keys()
        with self.lock:
            out = []
            t = text.lower()
            for d in self.devs.values():
                d.new = d.key in new
                if cat and (bool(d.cats) if cat == UNKNOWN else cat not in d.cats):
                    continue
                if radio and d.kind != radio:
                    continue
                if only_new and not d.new:
                    continue
                if t and t not in (d.label() + " " + d.vendor + " " + d.addr + " " + " ".join(d.sigs) + " " + " ".join(d.cats)).lower():
                    continue
                out.append(d)
            order = {c: i for i, c in enumerate(display_order() + [UNKNOWN])}
            if sort == "newest":
                out.sort(key=lambda d: -d.first)
            elif sort == "name":
                out.sort(key=lambda d: (d.label().lower(), -d.rssi))
            elif sort == "category":
                out.sort(key=lambda d: (-1 if d.mine else order.get(d.category(), 99), -d.rssi))
            else:
                out.sort(key=lambda d: (now - d.last > 60, -d.rssi))
            return out

    def counts(self):
        with self.lock:
            b = sum(1 for d in self.devs.values() if d.kind == "ble")
            return b, len(self.devs) - b

    def category_counts(self):
        c = {}
        with self.lock:
            for d in self.devs.values():
                for k in (d.cats or [UNKNOWN]):
                    c[k] = c.get(k, 0) + 1
        return c

    # ---- sessions
    def export_csv(self, name=None, now=None):
        now = now or time.time()
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", name or time.strftime("sentry-%Y%m%d-%H%M%S", time.localtime(now)))
        os.makedirs(SESSION_DIR, exist_ok=True)
        path = os.path.join(SESSION_DIR, name + ".csv")
        with self.lock, open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["radio", "address", "name", "vendor", "category", "matched", "rssi", "best_rssi", "first_seen", "last_seen",
                        "times_heard", "random_address", "mine", "detail", "tags"])
            for d in sorted(self.devs.values(), key=lambda d: -d.best):
                w.writerow(["Bluetooth" if d.kind == "ble" else "Wi-Fi", d.addr, d.name, d.vendor, "; ".join(d.cats) or UNKNOWN,
                            "; ".join(d.sigs), d.rssi, d.best, time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(d.first)),
                            time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(d.last)), d.count, int(d.random_mac), int(d.mine),
                            d.detail, " ".join(sorted(d.tags))])
        return path

    # ---- threads
    def start(self):
        self.stop_ev.clear()
        for fn in (self._wifi_main, self._ble_main):
            t = threading.Thread(target=fn, daemon=True)
            t.start()
            self.threads.append(t)

    def stop(self):
        self.stop_ev.set()
        if self.learning:
            self.stop_learning()
        self.save_config()

    def set_paused(self, on):
        self.paused = bool(on)

    def _wifi_main(self):
        nm = shutil.which("nmcli")
        if not nm:
            self.wifi_note = "Wi-Fi scanning needs NetworkManager (nmcli), which wasn't found"
            return
        n = 0
        while not self.stop_ev.is_set():
            if self.paused:
                self.wifi_note = "paused"
                self.stop_ev.wait(1)
                continue
            try:
                r = subprocess.run([nm, "-t", "-f", "BSSID,SSID,CHAN,FREQ,SIGNAL,SECURITY", "dev", "wifi", "list",
                                    "--rescan", "yes" if n % 2 == 0 else "no"], capture_output=True, text=True, timeout=30)
                n += 1
                rows = parse_wifi_list(r.stdout)
                if rows:
                    self.on_wifi(rows)
                    self.wifi_note = ""
                elif r.returncode != 0:
                    self.wifi_note = (r.stderr.strip().splitlines() or ["Wi-Fi scan failed"])[0][:80]
                else:
                    self.wifi_note = "no Wi-Fi networks heard (is Wi-Fi turned on?)"
            except (OSError, subprocess.SubprocessError) as ex:
                self.wifi_note = "Wi-Fi scan failed: %s" % str(ex)[:60]
            self.stop_ev.wait(max(5, int(self.cfg.get("wifi_every", 12))))

    def _ble_main(self):
        try:
            from bleak import BleakScanner
        except Exception:
            self.ble_note = "Bluetooth scanning needs the bleak package (the Go Bag installer adds it)"
            return

        def cb(dev, adv):
            props = {}
            try:
                props = (dev.details or {}).get("props", {}) if isinstance(dev.details, dict) else {}
            except Exception:
                props = {}
            at = props.get("AddressType")
            rnd = None if at is None else (at != "public")
            try:
                self.on_ble(dev.address, adv.local_name or dev.name or "", adv.rssi, dict(adv.manufacturer_data or {}),
                            dict(adv.service_data or {}), list(adv.service_uuids or []), rnd)
            except Exception:
                pass

        async def run():
            while not self.stop_ev.is_set():
                if self.paused:
                    self.ble_note = "paused"
                    await asyncio.sleep(0.5)
                    continue
                try:
                    async with BleakScanner(cb):
                        self.ble_note = ""
                        t0 = time.time()
                        while not self.stop_ev.is_set() and not self.paused and time.time() - t0 < 240:
                            await asyncio.sleep(0.5)
                except Exception as ex:
                    self.ble_note = "Bluetooth scan failed: %s" % (str(ex)[:70] or ex.__class__.__name__)
                    await asyncio.sleep(6)

        try:
            asyncio.run(run())
        except Exception as ex:
            self.ble_note = "Bluetooth scan stopped: %s" % str(ex)[:70]
