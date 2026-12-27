#!/usr/bin/env python3
"""
radio_ble.py: program Bluetooth handhelds from Go Bag Command.

A Python port of PocketRepeater's radio code (Hamer Radio Labs, MIT). Two radio families, one interface:

  * Benshi-protocol radios (BTECH UV-Pro tested; UV-50PRO, GMRS-Pro, Vero VR-N76/N7500/N7600,
    Radioddity GA-5WB should work): one channel per request, read back to check.
  * Baofeng UV-5G Mini (tested) / UV-5R Mini: clone protocol over a serial-over-BLE service.
    The radio ignores single-block writes: changes are staged and sent as ONE full upload,
    after which the radio saves and restarts.

The Mini is wrapped by MiniRadio, which answers the same requests as a Benshi radio, so everything
above it (Session) is the same for both. Protocol credits: benlink (Apache-2.0), HTCommander
(Apache-2.0), CHIRP's baofeng_uv17Pro driver (GPLv3; described, not copied).

Needs:  pip install bleak      (only for the Bluetooth part; everything else is standard library)

Command line, for trying it on its own:
  python3 radio_ble.py scan
  python3 radio_ble.py read  AA:BB:CC:DD:EE:FF  [--backup FILE.json]
  python3 radio_ble.py put   AA:BB:CC:DD:EE:FF  CH  MHZ  OFFSET_MHZ  TONE  NAME   (e.g. put ... 32 146.73 -0.6 107.2 PALOMAR)
  python3 radio_ble.py restore AA:BB:CC:DD:EE:FF FILE.json
"""

from __future__ import annotations

import bisect
import datetime as _dt
import gc
import json
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

# =====================================================================================================
# bits: fields packed most-significant bit first, straight across byte boundaries (benlink's Bitfield)
# =====================================================================================================


class BitReader:
    def __init__(self, data: bytes, offset: int = 0, length: Optional[int] = None):
        self.data = bytes(data)
        self.bit = offset * 8
        self.end = (offset + (len(data) - offset if length is None else length)) * 8

    def remaining(self) -> int:
        return self.end - self.bit

    def read(self, n: int) -> int:
        if n > self.remaining():
            raise ValueError("out of data: need %d bits, have %d" % (n, self.remaining()))
        v = 0
        for _ in range(n):
            v = (v << 1) | ((self.data[self.bit >> 3] >> (7 - (self.bit & 7))) & 1)
            self.bit += 1
        return v

    def bool(self) -> bool:
        return self.read(1) == 1

    def bytes(self, n: int) -> bytes:
        return bytes(self.read(8) for _ in range(n))


class BitWriter:
    def __init__(self):
        self.out = bytearray()
        self.cur = 0
        self.n = 0

    def write(self, value: int, n: int) -> "BitWriter":
        for i in range(n - 1, -1, -1):
            self.cur = (self.cur << 1) | ((value >> i) & 1)
            self.n += 1
            if self.n == 8:
                self.out.append(self.cur & 0xFF)
                self.cur = self.n = 0
        return self

    def bool(self, b: bool) -> "BitWriter":
        return self.write(1 if b else 0, 1)

    def bytes(self, b: bytes) -> "BitWriter":
        for x in b:
            self.write(x, 8)
        return self

    def done(self) -> bytes:
        if self.n:
            raise ValueError("not byte aligned: %d bits left over" % self.n)
        return bytes(self.out)


def hexs(b: Optional[bytes]) -> str:
    return "" if b is None else " ".join("%02x" % x for x in b)


# =====================================================================================================
# Benshi protocol
#   group 16 (2 = basic) | reply 1 | command 15 | body
# =====================================================================================================

GROUP_BASIC = 2
CMD_GET_DEV_INFO = 4
CMD_EVENT_NOTIFICATION = 9
CMD_READ_RF_CH = 13
CMD_WRITE_RF_CH = 14
CMD_GET_HT_STATUS = 20
CMD_READ_FREQ_RANGE = 39
CMD_WRITE_REGION_NAME = 59
CMD_SET_REGION = 60          # the radio sends no reply
CMD_READ_REGION_NAME = 73
OK = 0
STATUS_NAMES = ["SUCCESS", "NOT_SUPPORTED", "NOT_AUTHENTICATED", "INSUFFICIENT_RESOURCES",
                "AUTHENTICATING", "INVALID_PARAMETER", "INCORRECT_STATE", "IN_PROGRESS"]

BENSHI_SERVICE = "00001100-d102-11e1-9b23-00025b00a5a5"
BENSHI_WRITE = "00001101-d102-11e1-9b23-00025b00a5a5"
BENSHI_INDICATE = "00001102-d102-11e1-9b23-00025b00a5a5"

RADIO_NAME = re.compile(r"(UV-?PRO|UV-?50|GMRS-?PRO|GMRS-?50|VR-?N7|GA-?5|DB50|AP-2|ZASTONE|BTECH|BENSHI|"
                        r"5R ?MINI|5G ?MINI|5RMINI|MINI-?5|UV-?5R|BAOFENG|WALKIE)", re.I)


def status_name(s: int) -> str:
    return STATUS_NAMES[s] if 0 <= s < len(STATUS_NAMES) else "STATUS_%d" % s


@dataclass
class Msg:
    group: int
    reply: bool
    command: int
    body: bytes

    def status(self) -> int:
        return self.body[0] if self.body else -1


def encode(command: int, body: bytes = b"") -> bytes:
    return BitWriter().write(GROUP_BASIC, 16).bool(False).write(command, 15).bytes(body).done()


def decode(b: bytes) -> Optional[Msg]:
    if b is None or len(b) < 4:
        return None
    r = BitReader(b)
    return Msg(r.read(16), r.bool(), r.read(15), bytes(b[4:]))


def get_dev_info() -> bytes:
    return encode(CMD_GET_DEV_INFO, bytes([3]))


def get_ht_status() -> bytes:
    return encode(CMD_GET_HT_STATUS)


def read_rf_ch(cid: int) -> bytes:
    return encode(CMD_READ_RF_CH, bytes([cid & 0xFF]))


def write_rf_ch(ch: "Channel") -> bytes:
    return encode(CMD_WRITE_RF_CH, ch.encode())


def read_freq_range() -> bytes:
    return encode(CMD_READ_FREQ_RANGE, bytes([0]))


def set_region(g: int) -> bytes:
    return encode(CMD_SET_REGION, bytes([g]))


def read_region_name(g: int) -> bytes:
    return encode(CMD_READ_REGION_NAME, bytes([g]))


def write_region_name(g: int, name: str) -> bytes:
    n = name.encode("utf-8")[:10]
    return encode(CMD_WRITE_REGION_NAME, bytes([g]) + n + bytes(10 - len(n)))


def region_name(body: bytes) -> str:
    if len(body) < 3:
        return ""
    end = 2
    while end < len(body) and body[end] != 0:
        end += 1
    return body[2:end].decode("utf-8", "replace").strip()


@dataclass
class Band:
    low_mhz: int
    high_mhz: int
    cap: int        # 0 = FM receive, 1 = AM receive, 2 = FM transmit + receive

    def has(self, hz: int) -> bool:
        return self.low_mhz * 1_000_000 <= hz <= self.high_mhz * 1_000_000

    def __str__(self):
        return "%d-%d %s" % (self.low_mhz, self.high_mhz, {2: "TX/RX", 1: "AM RX"}.get(self.cap, "RX"))

    __repr__ = __str__


def parse_freq_range(body: bytes) -> List[Band]:
    """Status, then big-endian (low, high) pairs: low 14 bits MHz, low edge's top 2 bits = capability."""
    out = []
    i = 1
    while i + 3 < len(body):
        lo = body[i] << 8 | body[i + 1]
        hi = body[i + 2] << 8 | body[i + 3]
        i += 4
        lom, him = lo & 0x3FFF, hi & 0x3FFF
        if lom == 0 or him == 0:
            break
        if lom == him:
            continue
        out.append(Band(lom, him, (lo >> 14) & 3))
    return out


@dataclass
class DevInfo:
    vendor_id: int = 0
    product_id: int = 0
    hw_ver: int = 0
    soft_ver: int = 0
    support_radio: bool = False
    support_medium_power: bool = False
    region_count: int = 0
    support_noaa: bool = False
    gmrs: bool = False
    support_vfo: bool = False
    support_dmr: bool = False
    channel_count: int = 0
    freq_range_count: int = 0

    @staticmethod
    def decode(body: bytes) -> "DevInfo":
        r = BitReader(body, 1, len(body) - 1)
        d = DevInfo()
        d.vendor_id, d.product_id, d.hw_ver, d.soft_ver = r.read(8), r.read(16), r.read(8), r.read(16)
        d.support_radio, d.support_medium_power = r.bool(), r.bool()
        r.read(4)
        d.region_count = r.read(6)
        d.support_noaa, d.gmrs, d.support_vfo, d.support_dmr = r.bool(), r.bool(), r.bool(), r.bool()
        d.channel_count = r.read(8)
        if r.remaining() >= 4:
            d.freq_range_count = r.read(4)
        return d

    def soft_version(self) -> str:
        return "%d.%d" % (self.soft_ver >> 8, self.soft_ver & 0xFF)


@dataclass
class HtStatus:
    power_on: bool = False
    current_channel: int = 0
    current_region: int = -1     # 0-based channel group, -1 if the radio doesn't say

    @staticmethod
    def decode(body: bytes) -> "HtStatus":
        r = BitReader(body, 1, len(body) - 1)
        s = HtStatus()
        s.power_on = r.bool()
        r.read(3)
        r.read(2)
        r.read(2)
        lower = r.read(4)
        r.read(4)
        s.current_channel = lower
        if r.remaining() >= 16:
            r.read(4)
            s.current_region = r.read(6)
            s.current_channel = lower | (r.read(4) << 4)
        return s


# =====================================================================================================
# a channel, in the Benshi record format (the common model for both radio families)
#   id 8 | tx_mod 2 | tx_hz 30 | rx_mod 2 | rx_hz 30 | tx_sub 16 | rx_sub 16 | 12 flag bits | pad 4 | name 10
#   sub-audio: 0 none, < 6700 DCS code (23 = D023), else CTCSS x 100 (10720 = 107.2 Hz)
# =====================================================================================================

CH_LEN = 25
CH_LEN_DMR = 27
FLAGS = ["scan", "max_power", "talk_around", "wide", "pre_de_emph_bypass", "sign", "med_power",
         "tx_disable", "fixed_freq", "fixed_bandwidth", "fixed_tx_power", "mute"]


@dataclass
class Channel:
    id: int = 0
    tx_mod: int = 0
    tx_hz: int = 0
    rx_mod: int = 0
    rx_hz: int = 0
    tx_sub: int = 0
    rx_sub: int = 0
    scan: bool = False
    max_power: bool = False
    talk_around: bool = False
    wide: bool = False
    pre_de_emph_bypass: bool = False
    sign: bool = False
    med_power: bool = False
    tx_disable: bool = False
    fixed_freq: bool = False         # locked by the radio (e.g. a GMRS radio's built-in channels): never write
    fixed_bandwidth: bool = False
    fixed_tx_power: bool = False
    mute: bool = False
    pad: int = 0
    name_bytes: bytes = bytes(10)
    dmr: bool = False
    tx_color: int = 0
    rx_color: int = 0
    slot: int = 0
    pad2: int = 0
    raw: Optional[bytes] = None      # exact bytes as read, for backups

    @staticmethod
    def decode(b: bytes, offset: int = 0, length: Optional[int] = None) -> "Channel":
        length = len(b) - offset if length is None else length
        r = BitReader(b, offset, length)
        c = Channel()
        c.id, c.tx_mod, c.tx_hz, c.rx_mod, c.rx_hz = r.read(8), r.read(2), r.read(30), r.read(2), r.read(30)
        c.tx_sub, c.rx_sub = r.read(16), r.read(16)
        for f in FLAGS:
            setattr(c, f, r.bool())
        c.pad = r.read(4)
        c.name_bytes = r.bytes(10)
        if length >= CH_LEN_DMR:
            c.dmr = True
            c.tx_color, c.rx_color, c.slot, c.pad2 = r.read(4), r.read(4), r.read(1), r.read(7)
        c.raw = bytes(b[offset:offset + length])
        return c

    def encode(self) -> bytes:
        w = BitWriter().write(self.id, 8).write(self.tx_mod, 2).write(self.tx_hz, 30).write(self.rx_mod, 2) \
            .write(self.rx_hz, 30).write(self.tx_sub, 16).write(self.rx_sub, 16)
        for f in FLAGS:
            w.bool(getattr(self, f))
        w.write(self.pad, 4).bytes(self.name_bytes)
        if self.dmr:
            w.write(self.tx_color, 4).write(self.rx_color, 4).write(self.slot, 1).write(self.pad2, 7)
        return w.done()

    def copy(self) -> "Channel":
        b = self.raw if self.raw is not None else self.encode()
        return Channel.decode(b)

    # ------------------------------------------------------------------ editing

    def program(self, rx_hz: int, tx_hz: int, tx_sub: int = 0, rx_sub: int = 0, name: str = "",
                power: str = "H", rx_only: bool = False, wide: bool = True, scan: bool = True):
        """Turns this slot into an FM channel. Keeps id, padding and DMR fields. power: H, M or L."""
        self.rx_mod = self.tx_mod = 0
        self.rx_hz, self.tx_hz = int(rx_hz), int(tx_hz)
        self.tx_sub, self.rx_sub = int(tx_sub), int(rx_sub)
        self.wide, self.scan = wide, scan
        self.max_power, self.med_power = power == "H", power == "M"
        self.talk_around = self.mute = False
        self.sign = True          # every channel the UV-Pro saves has this bit set; set it so writes match byte for byte
        self.tx_disable = rx_only
        self.fixed_freq = self.fixed_bandwidth = self.fixed_tx_power = False
        self.set_name(name)

    def clear(self):
        """What the radio stores for an unused slot."""
        keep_id = self.id
        for f in ("tx_mod", "tx_hz", "rx_mod", "rx_hz", "tx_sub", "rx_sub"):
            setattr(self, f, 0)
        for f in FLAGS:
            setattr(self, f, False)
        self.name_bytes = bytes(10)
        self.id = keep_id

    # ------------------------------------------------------------------ reading

    def name(self) -> str:
        n = self.name_bytes.split(b"\0", 1)[0]
        return n.decode("utf-8", "replace").strip()

    def set_name(self, s: str):
        b = (s or "").strip().encode("utf-8")[:10]
        self.name_bytes = b + bytes(10 - len(b))

    @property
    def blank(self) -> bool:
        """Never programmed: the radio's erased flash reads as all ones (rx 1073.7418 MHz, flags all set, garbage name)."""
        return self.rx_hz == 0x3FFFFFFF

    def is_empty(self) -> bool:
        """Unused: no receive frequency, erased flash, or a stray value under 1 MHz (no radio can tune that; it is junk left in an unused slot)."""
        return self.rx_hz < 1_000_000 or self.blank

    def power(self) -> str:
        return "H" if self.max_power else "M" if self.med_power else "L"

    def offset(self) -> str:
        if self.tx_disable:
            return "RX only"
        d = self.tx_hz - self.rx_hz
        return "simplex" if d == 0 else "%+.3f" % (d / 1e6)

    def same_settings(self, o: Optional["Channel"]) -> bool:
        """Same settings a person would notice; spare bits the radio fills in itself are ignored."""
        return o is not None and all(getattr(self, f) == getattr(o, f) for f in (
            "id", "rx_hz", "tx_hz", "rx_mod", "tx_mod", "tx_sub", "rx_sub", "wide", "max_power", "med_power",
            "tx_disable", "scan", "talk_around", "mute")) and self.name() == o.name()

    def differences(self, o: "Channel") -> str:
        out = []
        if self.rx_hz != o.rx_hz: out.append("rx %s -> %s" % (mhz(self.rx_hz), mhz(o.rx_hz)))
        if self.tx_hz != o.tx_hz: out.append("tx %s -> %s" % (mhz(self.tx_hz), mhz(o.tx_hz)))
        if (self.rx_mod, self.tx_mod) != (o.rx_mod, o.tx_mod): out.append("mode")
        if self.tx_sub != o.tx_sub: out.append("tx tone %s -> %s" % (sub_audio(self.tx_sub), sub_audio(o.tx_sub)))
        if self.rx_sub != o.rx_sub: out.append("rx tone %s -> %s" % (sub_audio(self.rx_sub), sub_audio(o.rx_sub)))
        if self.wide != o.wide: out.append("bandwidth")
        if self.power() != o.power(): out.append("power %s -> %s" % (self.power(), o.power()))
        if self.tx_disable != o.tx_disable: out.append("tx on/off")
        if self.scan != o.scan: out.append("scan")
        if self.talk_around != o.talk_around: out.append("talkaround")
        if self.mute != o.mute: out.append("mute")
        if self.name() != o.name(): out.append("name %s -> %s" % (self.name(), o.name()))
        return ", ".join(out) or "only spare bits"

    def to_json(self) -> dict:
        """PocketRepeater's backup format, so backups move between the app and Go Bag Command."""
        mods = ["FM", "AM", "DMR", "?"]
        return {"channel": self.id + 1, "id": self.id, "name": self.name(), "rx_mhz": mhz(self.rx_hz),
                "tx_mhz": mhz(self.tx_hz), "rx_mod": mods[self.rx_mod & 3], "tx_mod": mods[self.tx_mod & 3],
                "tx_tone": sub_audio(self.tx_sub), "rx_tone": sub_audio(self.rx_sub),
                "bandwidth": "wide" if self.wide else "narrow", "power": self.power(), "scan": self.scan,
                "talk_around": self.talk_around, "tx_disable": self.tx_disable, "mute": self.mute,
                "raw": (self.raw if self.raw is not None else self.encode()).hex()}


def mhz(hz: int) -> str:
    return "%.4f" % (hz / 1e6)


def sub_audio(v: int) -> str:
    if v == 0:
        return ""
    return "D%03d" % v if v < 6700 else "%.1f" % (v / 100)


def tone_to_sub(tone) -> int:
    """107.2 or '107.2' -> 10720; 'D023' or 'DCS 023' -> 23; None / '' / 0 -> 0."""
    if tone in (None, "", 0):
        return 0
    if isinstance(tone, (int, float)):
        return int(round(float(tone) * 100))
    m = re.search(r"(?i)(?:^|[^a-z])(?:dcs|dpl|d)\s*(\d{3})", " " + str(tone))
    if m:
        return int(m.group(1))
    return int(round(float(tone) * 100))


# =====================================================================================================
# Baofeng UV-5R Mini / UV-5G Mini: clone protocol
#   unlock: "PROGRAMGMRS5RMIU" (5G Mini fw 0.05) or "PROGRAMCOLORPROU" -> 06, then three handshakes
#   read:   'R' addrHi addrLo 40        -> 4 header bytes + 64 data bytes
#   write:  'W' addrHi addrLo 80 data   -> 06
#   data XORed with "CO 7", except bytes 00, FF, the key byte or its inverse
#   channel n (1-999): 32 bytes at (n-1)*32
# =====================================================================================================

IDENT_GMRS = b"PROGRAMGMRS5RMIU"
IDENT_COLOR = b"PROGRAMCOLORPROU"
ACK = 0x06
MAGICS = [bytes([0x46]), bytes([0x4D]),
          bytes([0x53, 0x45, 0x4E, 0x44, 0x21, 0x05, 0x0D, 0x01, 0x01, 0x01, 0x04, 0x11, 0x08, 0x05,
                 0x0D, 0x0D, 0x01, 0x11, 0x0F, 0x09, 0x12, 0x09, 0x10, 0x04, 0x00])]
MAGIC_REPLY = [16, 15, 1]
REC = 32
READ_BLOCK = 0x40
WRITE_BLOCK = 0x80
GMRS_FIXED = 30
KEY = b"CO 7"
REGIONS = [(0x0000, 0x8040), (0x9000, 0x0040), (0xA000, 0x01C0)]   # channels, then two settings areas
DCS = [23, 25, 26, 31, 32, 36, 43, 47, 51, 53, 54, 65, 71, 72, 73, 74, 114, 115, 116, 122, 125, 131, 132,
       134, 143, 145, 152, 155, 156, 162, 165, 172, 174, 205, 212, 223, 225, 226, 243, 244, 245, 246, 251,
       252, 255, 261, 263, 265, 266, 271, 274, 306, 311, 315, 325, 331, 332, 343, 346, 351, 356, 364, 365,
       371, 411, 412, 413, 423, 431, 432, 445, 446, 452, 454, 455, 462, 464, 465, 466, 503, 506, 516, 523,
       526, 532, 546, 565, 606, 612, 624, 627, 631, 632, 645, 654, 662, 664, 703, 712, 723, 731, 732, 734,
       743, 754]


def crypt(data: bytes) -> bytes:
    """The radio's scrambling; running it twice gives the original back."""
    out = bytearray(data)
    for i, b in enumerate(out):
        k = KEY[i % 4]
        if k != 0x20 and b not in (0, 0xFF, k, k ^ 0xFF):
            out[i] = b ^ k
    return bytes(out)


def read_frame(addr: int) -> bytes:
    return bytes([ord("R"), addr >> 8 & 0xFF, addr & 0xFF, READ_BLOCK])


def write_frame(addr: int, plain: bytes) -> bytes:
    return bytes([ord("W"), addr >> 8 & 0xFF, addr & 0xFF, len(plain)]) + crypt(plain)


def rec_empty(r: bytes) -> bool:
    return r[0] == 0xFF


EMPTY_REC = b"\xff" * REC
FRESH_REC = bytes(16) + b"\xff" * 16          # a new channel: settings zeroed, spare bytes and name FF


def get_freq(r: bytes, off: int) -> int:
    """Little-endian BCD, 10 Hz steps."""
    v = 0
    for i in range(3, -1, -1):
        b = r[off + i]
        v = v * 100 + (b >> 4) * 10 + (b & 0x0F)
    return v * 10


def put_freq(r: bytearray, off: int, hz: int):
    v = hz // 10
    for i in range(4):
        two = v % 100
        v //= 100
        r[off + i] = (two // 10) << 4 | two % 10


def tx_inhibited(r: bytes) -> bool:
    return r[4:8] in (b"\xff\xff\xff\xff", b"\0\0\0\0")


def get_tone(r: bytes, off: int) -> int:
    return r[off] | r[off + 1] << 8


def put_tone(r: bytearray, off: int, w: int):
    r[off], r[off + 1] = w & 0xFF, w >> 8 & 0xFF


def tone_inverted(w: int) -> bool:
    return w not in (0, 0xFFFF) and 0x69 < w < 0x258


def mini_tone_to_sub(w: int) -> int:
    if w in (0, 0xFFFF):
        return 0
    if w >= 0x258:
        return w * 10
    idx = w - 0x6A if w > 0x69 else w - 1
    return DCS[idx] if 0 <= idx < len(DCS) else 0


def sub_to_mini_tone(sub: int, old: int) -> int:
    if sub == 0:
        return 0xFFFF if old == 0xFFFF else 0
    if sub >= 6700:
        return sub // 10
    i = bisect.bisect_left(DCS, sub)
    if i >= len(DCS) or DCS[i] != sub:
        return 0
    inv = tone_inverted(old) and mini_tone_to_sub(old) == sub
    return i + 0x6A if inv else i + 1


def rec_name(r: bytes) -> str:
    n = 0
    while n < 12 and r[20 + n] not in (0, 0xFF):
        n += 1
    return r[20:20 + n].decode("ascii", "replace").strip()


def rec_to_channel(cid: int, r: bytes, locked: bool) -> Channel:
    c = Channel(id=cid)
    if rec_empty(r):
        c.fixed_freq = locked
        c.raw = c.encode()
        return c
    c.rx_hz = get_freq(r, 0)
    c.tx_disable = tx_inhibited(r)
    c.tx_hz = c.rx_hz if c.tx_disable else get_freq(r, 4)
    c.rx_sub = mini_tone_to_sub(get_tone(r, 8))
    c.tx_sub = mini_tone_to_sub(get_tone(r, 10))
    c.max_power = (r[14] & 0x03) == 0
    c.wide = (r[15] & 0x40) == 0          # the bit CHIRP calls "wide" is set for narrow
    c.scan = (r[15] & 0x04) != 0
    c.rx_mod = c.tx_mod = 1 if 108_000_000 <= c.rx_hz < 136_000_000 else 0
    c.sign = True
    c.fixed_freq = locked
    c.set_name(rec_name(r))
    c.raw = c.encode()
    return c


def channel_to_rec(c: Channel, base: Optional[bytes]) -> bytes:
    """Builds on base (the slot's record) so busy lockout, PTT ID, DTMF and 12-character names are kept."""
    if c.is_empty():
        return EMPTY_REC
    had = base is not None and not rec_empty(base)
    r = bytearray(base if had else FRESH_REC)
    put_freq(r, 0, c.rx_hz)
    if c.tx_disable:
        if not (had and tx_inhibited(base)):
            r[4:8] = b"\xff" * 4
    else:
        put_freq(r, 4, c.tx_hz)
    put_tone(r, 8, sub_to_mini_tone(c.rx_sub, get_tone(r, 8)))
    put_tone(r, 10, sub_to_mini_tone(c.tx_sub, get_tone(r, 10)))
    low = r[14] & 0x03
    low = 0 if c.max_power else (1 if low == 0 else low)
    r[14] = (r[14] & 0xFC) | low
    r[15] = (r[15] & ~0x44 & 0xFF) | (0 if c.wide else 0x40) | (0x04 if c.scan else 0)
    old = rec_name(base) if had else ""
    nm = c.name()
    if not (had and (old == nm or (len(old) > 10 and len(nm) == 10 and old.startswith(nm)))):
        nb = nm.encode("ascii", "replace")[:12]
        r[20:32] = nb + b"\xff" * (12 - len(nb))
    return bytes(r)


def mini_bands(gmrs: bool) -> List[Band]:
    if gmrs:
        return [Band(108, 135, 1), Band(136, 174, 0), Band(350, 390, 0), Band(400, 461, 0),
                Band(462, 468, 2), Band(469, 520, 0)]
    return [Band(108, 135, 1), Band(136, 174, 2), Band(350, 390, 0), Band(400, 480, 2), Band(481, 520, 0)]


def bands_body(bands: List[Band]) -> bytes:
    out = bytearray([0])
    for b in bands:
        lo = b.cap << 14 | b.low_mhz
        out += bytes([lo >> 8, lo & 0xFF, b.high_mhz >> 8, b.high_mhz & 0xFF])
    return bytes(out + bytes(4))


def dev_info_body(channels: int, gmrs: bool) -> bytes:
    w = BitWriter().write(0, 8).write(0, 8).write(0x5A00, 16).write(0, 8).write(0, 16)
    w.bool(True).bool(False).write(0, 4).write(0, 6)
    w.bool(True).bool(gmrs).bool(True).bool(False).write(channels, 8).write(0, 4).write(0, 4)
    return w.done()


class Port:
    """A byte stream to a Mini. The BLE link provides one; the tests provide a fake radio."""

    def write(self, b: bytes): ...

    def read(self, n: int, timeout: float) -> Optional[bytes]: ...

    def clear_input(self): ...

    def log(self, s: str): ...


class MiniRadio:
    """Makes a Mini answer the Benshi requests the rest of the code uses."""
    APP_CHANNELS = 255           # one-byte channel ids; channels past 255 are left untouched

    def __init__(self, port: Port, ble_name: str = ""):
        self.port = port
        self.ble_name = ble_name or ""
        self.unlocked = False
        self.gmrs = False
        self.model = "UV-5R Mini"
        self.blocks: Dict[int, bytes] = {}       # plain 0x40 blocks by address
        self.as_read: Dict[int, bytes] = {}      # each channel's record when first read
        self.rx_only_tx: Dict[int, int] = {}     # tx the caller asked for on a receive-only channel
        self.staged: Dict[int, bytes] = {}       # records waiting for the upload
        self.encoder_errors = 0
        self.note = ""

    # ---------------------------------------------------------------- clone protocol

    def unlock(self) -> bool:
        for ident in (IDENT_GMRS, IDENT_COLOR):
            self.port.clear_input()
            self.port.write(ident)
            a = self.port.read(1, 1.5)
            if not a or a[0] != ACK:
                self.port.log("mini: no answer to " + ident.decode())
                continue
            for i, m in enumerate(MAGICS):
                self.port.write(m)
                r = self.port.read(MAGIC_REPLY[i], 1.5)
                self.port.log("mini: handshake %d -> %s" % (i + 1, hexs(r) if r else "nothing"))
            n = self.ble_name.upper()
            self.gmrs = ident == IDENT_GMRS or "5G" in n or "GMRS" in n
            self.model = "UV-5G Mini" if self.gmrs else "UV-5R Mini"
            self.unlocked = True
            self.port.log("mini: programming mode on (%s)" % self.model)
            return True
        self.unlocked = False
        return False

    def _read_block(self, addr: int) -> Optional[bytes]:
        """The radio drops out of programming mode after a few seconds idle: unlock again once."""
        for attempt in range(2):
            if not self.unlocked and not self.unlock():
                return None
            self.port.clear_input()
            self.port.write(read_frame(addr))
            r = self.port.read(4 + READ_BLOCK, 3.0)
            if r:
                return crypt(r[4:])
            self.port.log("mini: no block at %04X%s" % (addr, ", unlocking again" if attempt == 0 else ""))
            self.unlocked = False
        return None

    def _record(self, cid: int, fresh: bool) -> Optional[bytes]:
        if not fresh and cid in self.staged:
            return self.staged[cid]
        addr = cid * REC
        blk = addr - addr % READ_BLOCK
        b = None if fresh else self.blocks.get(blk)
        if b is None:
            b = self._read_block(blk)
            if b is None:
                return None
            self.blocks[blk] = b
        return b[addr - blk:addr - blk + REC]

    def locked(self, cid: int) -> bool:
        return self.gmrs and cid < GMRS_FIXED

    def read_channel(self, cid: int, fresh: bool = False) -> Optional[Channel]:
        r = self._record(cid, fresh)
        if r is None:
            return None
        if cid not in self.as_read:
            self.as_read[cid] = r
            c = rec_to_channel(cid, r, self.locked(cid))
            if not rec_empty(r) and channel_to_rec(c, r) != r:
                self.encoder_errors += 1
                self.port.log("mini: ENCODER MISMATCH ch %d\n  radio %s\n  ours  %s"
                              % (cid + 1, hexs(r), hexs(channel_to_rec(c, r))))
        c = rec_to_channel(cid, r, self.locked(cid))
        if c.tx_disable and cid in self.rx_only_tx:
            c.tx_hz = self.rx_only_tx[cid]
            c.raw = c.encode()
        return c

    def _same_as(self, c: Channel, rec: bytes) -> bool:
        have = rec_to_channel(c.id, rec, False)
        if have.tx_disable and c.id in self.rx_only_tx:
            have.tx_hz = self.rx_only_tx[c.id]
        if c.is_empty():
            return have.is_empty()
        probe = c.copy()
        probe.fixed_freq = False
        return not have.is_empty() and have.same_settings(probe)

    def _original(self, c: Channel, slot: bytes) -> bytes:
        """A channel being moved brings its own record (and its extra settings) along."""
        for r in self.as_read.values():
            if not rec_empty(r) and rec_to_channel(c.id, r, False).same_settings(c):
                return r
        return slot

    def write_channel(self, c: Channel) -> bool:
        """Stages a channel for the next commit(). Nothing reaches the radio until then."""
        if self.locked(c.id):
            self.port.log("mini: ch %d is a fixed GMRS channel; not written" % (c.id + 1))
            return False
        self.staged.pop(c.id, None)
        on_radio = self._record(c.id, False)
        if on_radio is None:
            return False
        if self._same_as(c, on_radio):
            if c.tx_disable and not c.is_empty():
                self.rx_only_tx[c.id] = c.tx_hz
            return True
        self.staged[c.id] = channel_to_rec(c, self._original(c, on_radio))
        if c.tx_disable and not c.is_empty():
            self.rx_only_tx[c.id] = c.tx_hz
        else:
            self.rx_only_tx.pop(c.id, None)
        return True

    def has_staged(self) -> bool:
        return bool(self.staged)

    def discard(self):
        self.staged.clear()
        self.blocks.clear()

    def commit(self, progress: Callable[[str], None] = lambda s: None) -> Optional[str]:
        """Uploads the whole memory with the staged channels in it. None = done (see .note), else the problem."""
        self.note = ""
        if not self.staged:
            return None
        total = sum(size // READ_BLOCK for _, size in REGIONS)
        done = 0
        for start, size in REGIONS:
            for a in range(start, start + size, READ_BLOCK):
                done += 1
                if a in self.blocks:
                    continue
                if done % 16 == 0:
                    progress("Reading the radio's memory %d%%..." % (100 * done // total))
                b = self._read_block(a)
                if b is None:
                    return "couldn't read the radio's memory at %04X" % a
                self.blocks[a] = b
        image = {}
        for start, size in REGIONS:
            image[start] = bytearray(b"".join(self.blocks[start + o] for o in range(0, size, READ_BLOCK)))
        for cid, rec in self.staged.items():
            image[0][cid * REC:cid * REC + REC] = rec
        err = None
        for attempt in range(2):
            if attempt and not self.unlock():
                return "the radio didn't answer the unlock"
            err = self._upload(image, progress)
            if err is None:
                break
            self.port.log("mini: %s%s" % (err, "; starting the upload again" if attempt == 0 else ""))
            self.unlocked = False
        if err:
            return err
        self.port.log("mini: upload done, %d channels changed" % len(self.staged))
        self.unlocked = False
        self.blocks.clear()
        want = dict(sorted(self.staged.items()))
        self.staged.clear()
        time.sleep(1.5)
        progress("Checking the channels...")
        if not self.unlock():
            self.note = "Saved. The radio restarts after an upload: reconnect and read it to see the new channels."
            self.port.log("mini: radio restarting after the upload (normal)")
            return None
        bad = []
        for cid, rec in want.items():
            got = self._record(cid, True)
            if got is None:
                self.note = "Saved. The radio restarts after an upload: reconnect and read it to see the new channels."
                return None
            if got != rec:
                bad.append(str(cid + 1))
                self.port.log("mini: ch %d after upload\n  want %s\n  got  %s" % (cid + 1, hexs(rec), hexs(got)))
            else:
                self.as_read[cid] = got
        return "the radio didn't keep CH " + ", ".join(bad) if bad else None

    def _upload(self, image, progress) -> Optional[str]:
        total = sum((size + WRITE_BLOCK - 1) // WRITE_BLOCK for _, size in REGIONS)
        n = 0
        if not self.unlocked and not self.unlock():
            return "the radio didn't answer the unlock"
        for start, size in REGIONS:
            img = image[start]
            for off in range(0, size, WRITE_BLOCK):
                data = bytes(img[off:off + WRITE_BLOCK])
                data += b"\xff" * (WRITE_BLOCK - len(data))
                self.port.clear_input()
                self.port.write(write_frame(start + off, data))
                a = self.port.read(1, 3.0)
                if not a or a[0] != ACK:
                    return "no ack uploading %04X (%d of %d)" % (start + off, n + 1, total)
                n += 1
                if n % 8 == 0:
                    progress("Uploading to the radio %d%%..." % (100 * n // total))
        return None

    # ---------------------------------------------------------------- Benshi requests

    def handle(self, req: Msg) -> Optional[Msg]:
        def reply(body):
            return Msg(req.group, True, req.command, bytes(body))
        b = req.body
        if req.command == CMD_GET_DEV_INFO:
            if not self.unlocked and not self.unlock():
                return None
            return reply(dev_info_body(self.APP_CHANNELS, self.gmrs))
        if req.command == CMD_READ_FREQ_RANGE:
            return reply(bands_body(mini_bands(self.gmrs)))
        if req.command == CMD_READ_RF_CH:
            cid = b[0] if b else 0
            if cid >= self.APP_CHANNELS:
                return reply([5])
            c = self.read_channel(cid)
            return None if c is None else reply(bytes([0]) + c.encode())
        if req.command == CMD_WRITE_RF_CH:
            c = Channel.decode(b)
            if c.id >= self.APP_CHANNELS:
                return reply([5])
            return reply([0 if self.write_channel(c) else 6])
        if req.command == CMD_SET_REGION:
            return None
        return reply([1])          # NOT_SUPPORTED: status, channel groups


# =====================================================================================================
# a session: what Go Bag Command calls. Works the same for both radio families.
# =====================================================================================================


class Transport:
    """Sends one Benshi request and returns the reply (BleLink for real radios, fakes in the tests)."""

    def request(self, msg: bytes, timeout: float = 3.0) -> Optional[Msg]: ...

    def send(self, msg: bytes) -> bool: ...


class MiniTransport(Transport):
    def __init__(self, mini: MiniRadio):
        self.mini = mini

    def request(self, msg, timeout=3.0):
        return self.mini.handle(decode(msg))

    def send(self, msg):
        self.mini.handle(decode(msg))
        return True


@dataclass
class ReadResult:
    info: DevInfo
    channels: List[Channel]
    encoder_ok: int
    bands: List[Band] = field(default_factory=list)
    group: int = -1                      # 0-based current group, -1 unknown / none
    group_names: List[str] = field(default_factory=list)

    def encoder_good(self) -> bool:
        return self.encoder_ok == len(self.channels) and len(self.channels) > 0


class RadioError(Exception):
    pass


class Session:
    """Read, write (with checks), back up and restore. Blocking: run it off the UI thread."""

    def __init__(self, transport: Transport, name: str = "", mini: Optional[MiniRadio] = None,
                 log: Callable[[str], None] = print):
        self.t = transport
        self.name = name
        self.mini = mini
        self.log = log
        self.last: Optional[ReadResult] = None

    @property
    def model(self) -> str:
        return self.mini.model if self.mini else (self.name or "radio")

    # ---------------------------------------------------------------- reading

    def read_all(self, progress: Callable[[str], None] = lambda s: None) -> ReadResult:
        m = self.t.request(get_dev_info(), 3.0)
        if m is None or m.status() != OK:
            raise RadioError("the radio didn't answer the info request")
        info = DevInfo.decode(m.body)
        m = self.t.request(get_ht_status(), 3.0)
        group = HtStatus.decode(m.body).current_region if m is not None and m.status() == OK else -1
        m = self.t.request(read_freq_range(), 2.0)
        bands = parse_freq_range(m.body) if m is not None and m.status() == OK else []
        got, ok = [], 0
        for i in range(info.channel_count):
            progress("Reading channel %d of %d..." % (i + 1, info.channel_count))
            m = self.t.request(read_rf_ch(i), 3.0)
            if m is None:
                raise RadioError("the radio stopped answering at channel %d" % (i + 1))
            if m.status() != OK:
                self.log("channel %d: %s" % (i + 1, status_name(m.status())))
                continue
            ch = Channel.decode(m.body, 1)
            if ch.encode() == ch.raw:
                ok += 1
            else:
                self.log("ENCODER MISMATCH ch %d\n  radio %s\n  ours  %s" % (i + 1, hexs(ch.raw), hexs(ch.encode())))
            got.append(ch)
        if self.mini:
            ok = max(0, ok - self.mini.encoder_errors)
        names = []
        for g in range(info.region_count):
            m = self.t.request(read_region_name(g), 2.0)
            names.append(region_name(m.body) if m is not None and m.status() == OK else "")
        self.last = ReadResult(info, got, ok, bands, group, names)
        self.log("read %d channels, encoder %d/%d" % (len(got), ok, len(got)))
        return self.last

    # ---------------------------------------------------------------- what fits

    def can_transmit(self, hz: int) -> bool:
        b = self.last.bands if self.last else []
        return not b or any(x.cap == 2 and x.has(hz) for x in b)

    def can_receive(self, hz: int) -> bool:
        b = self.last.bands if self.last else []
        return not b or any(x.has(hz) for x in b)

    def free_slots(self, start: int = 0) -> List[int]:
        """Empty, unlocked channel ids from start on."""
        if not self.last:
            return []
        return [c.id for c in self.last.channels if c.id >= start and c.is_empty() and not c.fixed_freq]

    def power(self, want: str = "H") -> str:
        """Medium power falls back to high on radios without it."""
        if want == "M" and self.last and not self.last.info.support_medium_power:
            return "H"
        return want

    # ---------------------------------------------------------------- writing

    def _write_verify(self, raw: bytes) -> Optional[str]:
        cid = raw[0]
        m = self.t.request(encode(CMD_WRITE_RF_CH, raw), 4.0)
        if m is None or m.status() != OK:
            return "write CH %d failed: %s" % (cid + 1, "no reply" if m is None else status_name(m.status()))
        m = self.t.request(read_rf_ch(cid), 3.0)
        if m is None or m.status() != OK:
            return "read-back CH %d failed" % (cid + 1)
        back = Channel.decode(m.body, 1)
        if back.raw != raw:
            sent = Channel.decode(raw)
            if back.is_empty() and (sent.is_empty() or not self.can_receive(sent.rx_hz)):
                pass                              # the radio stores every unused slot as all zeros, whatever junk we sent into it
            elif not sent.same_settings(back):    # the UV-Pro fills in spare bits itself; only real settings count
                return "CH %d: %s" % (cid + 1, sent.differences(back))
        if self.last:
            self.last.channels = [back if c.id == cid else c for c in self.last.channels]
        return None

    def write_channels(self, channels: List[Channel], progress: Callable[[str], None] = lambda s: None) -> str:
        """
        Writes channels (each with its .id set) and checks every one. Reads and checks the radio first.
        Returns a message for the user; raises RadioError if it stopped. Locked channels are skipped.
        Mini radios: one full upload at the end, then the radio restarts (see the returned message).
        """
        if self.last is None:
            self.read_all(progress)
        if not self.last.encoder_good():
            raise RadioError("encoder check failed on this read (%d/%d): nothing written"
                             % (self.last.encoder_ok, len(self.last.channels)))
        locked = {c.id for c in self.last.channels if c.fixed_freq and not c.blank}      # a never-used slot reads as all ones, flags included: it is free, not locked
        todo = [c for c in channels if c.id not in locked]
        for n, c in enumerate(todo, 1):
            progress("Writing CH %d %s (%d/%d)..." % (c.id + 1, c.name(), n, len(todo)))
            err = self._write_verify(c.encode())
            if err:
                self.log("VERIFY: " + err)
                raise RadioError("stopped at CH %d (%s); the ones before it were written" % (c.id + 1, err))
        if self.mini and self.mini.has_staged():
            err = self.mini.commit(progress)
            if err:
                self.mini.discard()
                raise RadioError("upload to the radio didn't finish (%s); nothing was changed" % err)
            if self.mini.note:
                return self.mini.note
        skipped = len(channels) - len(todo)
        return "Wrote %d channels%s" % (len(todo), " (%d locked ones skipped)" % skipped if skipped else "")

    def switch_group(self, g: int, wait: float = 6.0) -> bool:
        """Benshi radios with channel groups: switch to group g (0-based) and wait until the radio says so."""
        if not self.t.send(set_region(g)):
            return False
        end = time.time() + wait
        while time.time() < end:
            time.sleep(0.4)
            m = self.t.request(get_ht_status(), 2.0)
            if m is not None and m.status() == OK and HtStatus.decode(m.body).current_region == g:
                self.last = None
                return True
        return False

    def rename_group(self, g: int, name: str) -> bool:
        m = self.t.request(write_region_name(g, name), 3.0)
        return m is not None and m.status() == OK

    # ---------------------------------------------------------------- backups (PocketRepeater's format)

    def backup_json(self, app: str = "Go Bag Command", version: str = "") -> str:
        if not self.last:
            raise RadioError("read the radio first")
        i = self.last.info
        radio = {"name": self.model, "vendor_id": i.vendor_id, "product_id": i.product_id, "hw_ver": i.hw_ver,
                 "firmware": i.soft_version(), "channel_count": i.channel_count, "group_count": i.region_count}
        if self.last.group >= 0:
            radio["current_group"] = self.last.group + 1
        return json.dumps({"app": app, "app_version": version, "format": 1,
                           "created": _dt.datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S%z"),
                           "radio": radio, "channels": [c.to_json() for c in self.last.channels]}, indent=2)

    def restore(self, backup_text: str, progress: Callable[[str], None] = lambda s: None) -> str:
        """Puts back every channel from a backup (this app's or PocketRepeater's)."""
        data = json.loads(backup_text)
        chans = [Channel.decode(bytes.fromhex(c["raw"])) for c in data["channels"]]
        cur = {c.id: c for c in self.read_all(progress).channels}
        todo = []
        for c in chans:
            if c.is_empty() or not self.can_receive(c.rx_hz):
                c.clear()                 # an unused slot can hold junk (erased flash, stray frequencies) in a backup; a frequency outside the radio's bands is not a channel.
                                          # The radio stores every empty channel as all zeros.
            o = cur.get(c.id)
            if o is not None and ((o.is_empty() and c.is_empty()) or c.same_settings(o)):
                continue                  # already the way the backup has it
            todo.append(c)
        if not todo:
            return "Nothing to restore: the radio already matches this backup"
        return self.write_channels(todo, progress)


def repeater_channel(cid: int, out_mhz: float, offset_mhz: float, tone=None, name: str = "",
                     power: str = "H", rx_only: bool = False, tsql: bool = False) -> Channel:
    """A channel for a repeater: output (radio receive), offset, tone (107.2 / 'D023' / None)."""
    rx = int(round(out_mhz * 1e6))
    tx = int(round((out_mhz + offset_mhz) * 1e6))
    sub = tone_to_sub(tone)
    c = Channel(id=cid)
    c.program(rx, tx, sub, sub if tsql else 0, name, power, rx_only)
    return c


# =====================================================================================================
# Go Bag Command glue: its planner's radio dict and plan entries <-> channels
# =====================================================================================================


def gbc_radio(res: ReadResult, model: str = "") -> dict:
    """
    A live read as Go Bag Command's planner wants the radio: dict(channels=[dict(n, name, rx, tx, rt, tt)], free=[n],
    model). MHz and Hz; tt 0 = no tone, DCS shown as 1 (the planner only checks "a DCS tone is set").
    Locked channels (the 5G Mini's GMRS 1-30) are listed as used, never free.
    """
    chans, free = [], []
    for c in res.channels:
        n = c.id + 1
        if c.is_empty():
            if not c.fixed_freq or c.blank:
                free.append(n)
            continue

        def hz(v):
            return 0 if v == 0 else (v / 100.0 if v >= 6700 else 1)
        chans.append(dict(n=n, name=c.name(), rx=c.rx_hz / 1e6, tx=(c.rx_hz if c.tx_disable else c.tx_hz) / 1e6,
                          rt=hz(c.rx_sub), tt=hz(c.tx_sub), locked=c.fixed_freq, rx_only=c.tx_disable))
    return dict(channels=chans, free=free, model=model, live=True)


def gbc_new_slots(radio: dict) -> List[int]:
    """Same rule as Go Bag Command's new_slots(): after the last used memory first, then the gaps higher up (1-based)."""
    last = max([c["n"] for c in radio["channels"]] or [0])
    return [s for s in radio["free"] if s > last] + [s for s in radio["free"] if s < last]


def gbc_entry_channel(cid: int, e: dict, power: str = "H", rx_only: bool = False) -> Channel:
    """A planner entry (out/inp MHz, name, CHIRP-style tone dict) -> a channel for slot cid (0-based)."""
    t = e.get("tone") or {"mode": ""}
    tx_sub = rx_sub = 0
    if t["mode"] == "Tone":
        tx_sub = int(round(t["r"] * 100))
    elif t["mode"] == "TSQL":
        tx_sub = rx_sub = int(round(t["c"] * 100))
    elif t["mode"] == "DTCS":
        tx_sub = rx_sub = int(t["dcs"])       # inverted DCS ("RR") isn't in the radio model: written as normal
    c = Channel(id=cid)
    c.program(int(round(e["out"] * 1e6)), int(round(e["inp"] * 1e6)), tx_sub, rx_sub, e.get("name", ""), power, rx_only)
    return c


def gbc_push_plan(session: "Session", entries: List[dict], power: str = "H",
                  progress: Callable[[str], None] = lambda s: None) -> str:
    """
    Writes a trip plan's new repeaters (not in_radio, keep) into the radio's free slots, in driving order.
    Reads the radio first. Ones the radio can't transmit on go in receive-only; ones it can't tune at all are skipped.
    """
    res = session.read_all(progress)
    slots = gbc_new_slots(gbc_radio(res))
    todo, skipped = [], 0
    for e in entries:
        if e.get("in_radio") or not e.get("keep", True):
            continue
        rx, tx = int(round(e["out"] * 1e6)), int(round(e["inp"] * 1e6))
        if not session.can_receive(rx):
            skipped += 1
            continue
        if len(todo) >= len(slots):
            break
        todo.append(gbc_entry_channel(slots[len(todo)] - 1, e, session.power(power), not session.can_transmit(tx)))
    if not todo:
        return "Nothing to write" + (" (%d the radio can't tune)" % skipped if skipped else "")
    msg = session.write_channels(todo, progress)
    return msg + (" · %d the radio can't tune were left out" % skipped if skipped else "")


# =====================================================================================================
# Bluetooth (bleak). Runs one asyncio loop on a thread so the rest stays plain blocking code.
# =====================================================================================================

SERIAL_PAIRS = [   # (notify, write): the serial-over-BLE services ble-serial knows; the Minis use FFE1
    ("0000ffe1-0000-1000-8000-00805f9b34fb", "0000ffe1-0000-1000-8000-00805f9b34fb"),
    ("0000ffe1-0000-1000-8000-00805f9b34fb", "0000ffe2-0000-1000-8000-00805f9b34fb"),
    ("0000fff1-0000-1000-8000-00805f9b34fb", "0000fff2-0000-1000-8000-00805f9b34fb"),
    ("6e400003-b5a3-f393-e0a9-e50e24dcca9e", "6e400002-b5a3-f393-e0a9-e50e24dcca9e"),
    ("0000ff01-0000-1000-8000-00805f9b34fb", "0000ff02-0000-1000-8000-00805f9b34fb"),
]


_loop = None                      # the one asyncio loop all Bluetooth work in this program runs on
_loop_thread: Optional[threading.Thread] = None
_loop_lock = threading.Lock()


def ble_loop():
    """
    The shared asyncio loop, started on first use and kept until the program ends.
    bleak opens one D-Bus connection per loop and never closes it, so a new loop for every scan or link
    leaks connections until Bluetooth stops working for every program this user runs.
    """
    global _loop, _loop_thread
    import asyncio
    with _loop_lock:
        if _loop is None or _loop_thread is None or not _loop_thread.is_alive():
            _loop = asyncio.new_event_loop()
            _loop_thread = threading.Thread(target=_loop.run_forever, name="ble-loop", daemon=True)
            _loop_thread.start()
        return _loop


def ble_run(coro, timeout: Optional[float] = None):
    """Runs a coroutine on the shared loop and waits for it. If the wait ends early the coroutine is cancelled, not left running."""
    import asyncio
    fut = asyncio.run_coroutine_threadsafe(coro, ble_loop())
    try:
        return fut.result(timeout)
    except BaseException:
        fut.cancel()              # does nothing when the coroutine itself raised
        raise


def scan(seconds: float = 6.0) -> List[tuple]:
    """[(name, address, looks_like_a_radio)], named devices only, radios first."""
    from bleak import BleakScanner

    async def go():
        return await BleakScanner.discover(timeout=seconds)
    devs = ble_run(go())
    out = [(d.name, d.address, bool(RADIO_NAME.search(d.name))) for d in devs if d.name]
    return sorted(out, key=lambda x: (not x[2], x[0]))


class NoRadioService(RadioError):
    """Connected, but the device offers nothing this program can use."""


class BleLink(Transport, Port):
    """
    One radio over BLE. connect() works out which kind it is:
      Benshi service present -> requests go straight to the radio (BENSHI_WRITE, replies on BENSHI_INDICATE)
      otherwise a serial-over-BLE pair -> it's a Mini; requests go through MiniRadio
    """

    def __init__(self, log: Callable[[str], None] = print):
        self.log_fn = log
        self.client = None
        self.name = ""
        self.mini: Optional[MiniRadio] = None
        self.write_uuid = None
        self.write_response = True
        self.chunk = 20
        self.replies: List[Msg] = []
        self.cond = threading.Condition()
        self.stream = bytearray()

    def log(self, s: str):
        self.log_fn(s)

    def _run(self, coro, timeout=30.0):
        return ble_run(coro, timeout)

    # ---------------------------------------------------------------- connect

    def connect(self, address: str, name: str = "", accept: tuple = ()) -> Optional[Session]:
        """
        accept: service UUIDs the caller can use by itself (a KISS TNC). A device with one of those and no Benshi service
        stays connected and returns None: it has no radio commands, so there is no Session.
        """
        from bleak import BleakClient
        self.name = name

        async def go():
            self.client = BleakClient(address, disconnected_callback=lambda c: self._dropped())
            await self.client.connect(timeout=20.0)
            svcs = self.client.services
            for s in svcs:
                self.log("service %s  %s" % (s.uuid, "  ".join("%s[%s]" % (c.uuid[4:8], ",".join(c.properties))
                                                                for c in s.characteristics)))
            if svcs.get_service(BENSHI_SERVICE):
                self.write_uuid = BENSHI_WRITE
                ch = svcs.get_characteristic(BENSHI_WRITE)
                self.write_response = "write" in ch.properties
                await self.client.start_notify(BENSHI_INDICATE, self._on_benshi)
                return "benshi"
            if any(svcs.get_service(u) for u in accept):
                return "other"
            for nu, wu in SERIAL_PAIRS:
                n, w = svcs.get_characteristic(nu), svcs.get_characteristic(wu)
                if n and w and {"notify", "indicate"} & set(n.properties) and \
                        {"write", "write-without-response"} & set(w.properties):
                    self.write_uuid = wu
                    self.write_response = "write" in w.properties
                    await self.client.start_notify(nu, self._on_serial)
                    self.log("serial link: notify %s, write %s" % (nu, wu))
                    return "serial"
            return None

        kind = self._run(go(), 40.0)
        if kind is None:
            self.close()
            raise NoRadioService("this device isn't a radio this knows (no radio, KISS or serial service)")
        if kind == "other":
            return None
        self.chunk = max(20, (getattr(self.client, "mtu_size", 23) or 23) - 3)
        if kind == "serial":
            self.mini = MiniRadio(self, name)
            if not self.mini.unlock():
                self.close()
                raise RadioError("the radio didn't answer: on the radio turn on MENU > Wireless CPS, then try again")
            return Session(MiniTransport(self.mini), name, self.mini, self.log_fn)
        return Session(self, name, None, self.log_fn)

    def close(self):
        if self.client is not None:
            try:
                self._run(self.client.disconnect(), 10.0)
            except Exception:
                pass
            self.client = None
            gc.collect()          # bleak's closed D-Bus socket sits in a reference cycle: free its file descriptor now, not some time later

    def _dropped(self):
        with self.cond:
            self.cond.notify_all()
        self.log("disconnected")

    def connected(self) -> bool:
        return self.client is not None and self.client.is_connected

    # ---------------------------------------------------------------- Benshi transport

    def _on_benshi(self, _ch, data: bytearray):
        m = decode(bytes(data))
        if m is None:
            return
        with self.cond:
            self.replies.append(m)
            self.cond.notify_all()

    def _write(self, data: bytes):
        self._run(self.client.write_gatt_char(self.write_uuid, data, response=self.write_response), 10.0)

    def request(self, msg: bytes, timeout: float = 3.0) -> Optional[Msg]:
        cmd = decode(msg).command
        for _ in range(2):
            with self.cond:
                self.replies.clear()
            self._write(msg)
            end = time.time() + timeout
            with self.cond:
                while time.time() < end and self.connected():
                    for r in self.replies:
                        if r.reply and r.command == cmd:
                            return r
                    self.cond.wait(max(0.0, end - time.time()))
        return None

    def send(self, msg: bytes) -> bool:
        self._write(msg)
        return True

    # ---------------------------------------------------------------- serial port (for MiniRadio)

    def _on_serial(self, _ch, data: bytearray):
        with self.cond:
            self.stream += data
            self.cond.notify_all()

    def write(self, b: bytes):
        for off in range(0, len(b), self.chunk):
            self._write(bytes(b[off:off + self.chunk]))

    def read(self, n: int, timeout: float) -> Optional[bytes]:
        end = time.time() + timeout
        with self.cond:
            while len(self.stream) < n:
                left = end - time.time()
                if left <= 0 or not self.connected():
                    return None
                self.cond.wait(left)
            out = bytes(self.stream[:n])
            del self.stream[:n]
            return out

    def clear_input(self):
        with self.cond:
            self.stream.clear()


# =====================================================================================================
# command line
# =====================================================================================================


def _show(res: ReadResult):
    for c in res.channels:
        if c.is_empty() and not c.fixed_freq:
            continue
        print("%3d %-10s %s %-8s %-6s %s%s" % (c.id + 1, c.name(), mhz(c.rx_hz), c.offset(),
                                               sub_audio(c.tx_sub), c.power(), "  (locked)" if c.fixed_freq else ""))
    print("encoder %d/%d" % (res.encoder_ok, len(res.channels)))


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Program Bluetooth handhelds (Benshi radios, Baofeng UV-5R/5G Mini)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan")
    r = sub.add_parser("read")
    r.add_argument("address")
    r.add_argument("--backup")
    w = sub.add_parser("put", help="write one repeater into a channel")
    w.add_argument("address")
    w.add_argument("channel", type=int)
    w.add_argument("mhz", type=float)
    w.add_argument("offset", type=float)
    w.add_argument("tone")
    w.add_argument("name")
    w.add_argument("--power", default="H")
    s = sub.add_parser("restore")
    s.add_argument("address")
    s.add_argument("file")
    a = p.parse_args(argv)
    if a.cmd == "scan":
        for name, addr, radio in scan():
            print("%s %-17s %s" % ("*" if radio else " ", addr, name))
        return
    link = BleLink()
    sess = link.connect(a.address)
    try:
        res = sess.read_all(lambda m: print("\r" + m, end="", flush=True))
        print()
        if a.cmd == "read":
            _show(res)
            if a.backup:
                with open(a.backup, "w") as f:
                    f.write(sess.backup_json())
                print("backup saved to", a.backup)
        elif a.cmd == "put":
            tone = None if a.tone.lower() in ("0", "none", "-") else a.tone
            ch = repeater_channel(a.channel - 1, a.mhz, a.offset, tone, a.name, sess.power(a.power),
                                  rx_only=not sess.can_transmit(int((a.mhz + a.offset) * 1e6)))
            print(sess.write_channels([ch], lambda m: print("\r" + m, end="", flush=True)))
        elif a.cmd == "restore":
            with open(a.file) as f:
                print(sess.restore(f.read(), lambda m: print("\r" + m, end="", flush=True)))
    finally:
        link.close()


if __name__ == "__main__":
    main()
