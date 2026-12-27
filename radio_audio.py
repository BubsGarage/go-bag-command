"""Radio audio over Bluetooth for the BTECH UV-Pro family (UV-Pro, UV-50Pro, GMRS-Pro, Radioddity GA-5WB, Vero VR-N76).

Part of Go Bag Command. The radio has its own audio channel next to the command and KISS ones: an RFCOMM link that carries
SBC audio both ways (32 kHz mono, 16 blocks, 8 subbands, loudness allocation, bitpool 18) in 0x7e-framed packets. Sending
audio keys the radio and an END frame unkeys it, so no VOX and no cable are needed.

The codec and framing are a Python port of PocketHF's Sbc.java (GPL-3.0, by the same author), which is a fixed-point port of
HTCommander's radio_audio_codec.cpp (Copyright 2026 Ylian Saint-Hilaire, Apache-2.0, github.com/Ylianst/HTCommander) with the
framing documented by benlink (Kyle Husmann, Apache-2.0). The output was checked byte for byte against the Java version.

Python standard library only. The two virtual sound devices need pactl, pacat and parec (the pulseaudio-utils package;
PipeWire provides them too).
"""
import array
import json
import os
import re
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import threading
import time

# ---- codec tables (from HTCommander's radio_audio_codec_tables.h) ----
ENC_WINDOW8 = [ [0, 185, 2228, -2228, -185, 0, 185, 2228, -2228, -185], [27, 480, 4039, -480, 30, 27, 480, 4039, -480, 30], [5, 263, 2719, -1743, -115, 5, 263, 2719, -1743, -115], [58, 502, 4764, 290, 69, 58, 502, 4764, 290, 69], [11, 343, 3197, -1280, -54, 11, 343, 3197, -1280, -54], [48, 532, 4612, 96, 65, 48, 532, 4612, 96, 65], [18, 418, 3644, -856, -6, 18, 418, 3644, -856, -6], [37, 521, 4367, -161, 53, 37, 521, 4367, -161, 53], ]
ENC_WINDOW8B = [ [66, 424, 4815, 424, 66, 66, 424, 4815, 424, 66], [30, -480, 4039, 480, 27, 30, -480, 4039, 480, 27], [69, 290, 4764, 502, 58, 69, 290, 4764, 502, 58], [-115, -1743, 2719, 263, 5, -115, -1743, 2719, 263, 5], [65, 96, 4612, 532, 48, 65, 96, 4612, 532, 48], [-54, -1280, 3197, 343, 11, -54, -1280, 3197, 343, 11], [53, -161, 4367, 521, 37, 53, -161, 4367, 521, 37], [-6, -856, 3644, 418, 18, -6, -856, 3644, 418, 18], ]
ENC_COSMATRIX8 = [ [5793, 6811, 7568, 8035, 4551, 3135, 1598, 8192], [-5793, -1598, 3135, 6811, -8035, -7568, -4551, 8192], [-5793, -8035, -3135, 4551, 1598, 7568, 6811, 8192], [5793, -4551, -7568, 1598, 6811, -3135, -8035, 8192], [5793, 4551, -7568, -1598, -6811, -3135, 8035, 8192], [-5793, 8035, -3135, -4551, -1598, 7568, -6811, 8192], [-5793, 1598, 3135, -6811, 8035, -7568, 4551, 8192], [5793, -6811, 7568, -8035, -4551, 3135, -1598, 8192], ]
DEC_WINDOW8 = [ [0, -132, -371, -848, -4456, -9631, 4456, -848, 371, -132, 0, -132, -371, -848, -4456, -9631, 4456, -848, 371, -132], [-10, -138, -526, -580, -5438, -9528, 3486, -1004, 229, -117, -10, -138, -526, -580, -5438, -9528, 3486, -1004, 229, -117], [-22, -131, -685, -192, -6395, -9224, 2561, -1063, 108, -97, -22, -131, -685, -192, -6395, -9224, 2561, -1063, 108, -97], [-36, -106, -835, 322, -7287, -8734, 1711, -1042, 12, -75, -36, -106, -835, 322, -7287, -8734, 1711, -1042, 12, -75], [-54, -59, -960, 959, -8078, -8078, 959, -960, -59, -54, -54, -59, -960, 959, -8078, -8078, 959, -960, -59, -54], [-75, 12, -1042, 1711, -8734, -7287, 322, -835, -106, -36, -75, 12, -1042, 1711, -8734, -7287, 322, -835, -106, -36], [-97, 108, -1063, 2561, -9224, -6395, -192, -685, -131, -22, -97, 108, -1063, 2561, -9224, -6395, -192, -685, -131, -22], [-117, 229, -1004, 3486, -9528, -5438, -580, -526, -138, -10, -117, 229, -1004, 3486, -9528, -5438, -580, -526, -138, -10], ]
CRC8 = [ 0x00, 0x1d, 0x3a, 0x27, 0x74, 0x69, 0x4e, 0x53, 0xe8, 0xf5, 0xd2, 0xcf, 0x9c, 0x81, 0xa6, 0xbb, 0xcd, 0xd0, 0xf7, 0xea, 0xb9, 0xa4, 0x83, 0x9e, 0x25, 0x38, 0x1f, 0x02, 0x51, 0x4c, 0x6b, 0x76, 0x87, 0x9a, 0xbd, 0xa0, 0xf3, 0xee, 0xc9, 0xd4, 0x6f, 0x72, 0x55, 0x48, 0x1b, 0x06, 0x21, 0x3c, 0x4a, 0x57, 0x70, 0x6d, 0x3e, 0x23, 0x04, 0x19, 0xa2, 0xbf, 0x98, 0x85, 0xd6, 0xcb, 0xec, 0xf1, 0x13, 0x0e, 0x29, 0x34, 0x67, 0x7a, 0x5d, 0x40, 0xfb, 0xe6, 0xc1, 0xdc, 0x8f, 0x92, 0xb5, 0xa8, 0xde, 0xc3, 0xe4, 0xf9, 0xaa, 0xb7, 0x90, 0x8d, 0x36, 0x2b, 0x0c, 0x11, 0x42, 0x5f, 0x78, 0x65, 0x94, 0x89, 0xae, 0xb3, 0xe0, 0xfd, 0xda, 0xc7, 0x7c, 0x61, 0x46, 0x5b, 0x08, 0x15, 0x32, 0x2f, 0x59, 0x44, 0x63, 0x7e, 0x2d, 0x30, 0x17, 0x0a, 0xb1, 0xac, 0x8b, 0x96, 0xc5, 0xd8, 0xff, 0xe2, 0x26, 0x3b, 0x1c, 0x01, 0x52, 0x4f, 0x68, 0x75, 0xce, 0xd3, 0xf4, 0xe9, 0xba, 0xa7, 0x80, 0x9d, 0xeb, 0xf6, 0xd1, 0xcc, 0x9f, 0x82, 0xa5, 0xb8, 0x03, 0x1e, 0x39, 0x24, 0x77, 0x6a, 0x4d, 0x50, 0xa1, 0xbc, 0x9b, 0x86, 0xd5, 0xc8, 0xef, 0xf2, 0x49, 0x54, 0x73, 0x6e, 0x3d, 0x20, 0x07, 0x1a, 0x6c, 0x71, 0x56, 0x4b, 0x18, 0x05, 0x22, 0x3f, 0x84, 0x99, 0xbe, 0xa3, 0xf0, 0xed, 0xca, 0xd7, 0x35, 0x28, 0x0f, 0x12, 0x41, 0x5c, 0x7b, 0x66, 0xdd, 0xc0, 0xe7, 0xfa, 0xa9, 0xb4, 0x93, 0x8e, 0xf8, 0xe5, 0xc2, 0xdf, 0x8c, 0x91, 0xb6, 0xab, 0x10, 0x0d, 0x2a, 0x37, 0x64, 0x79, 0x5e, 0x43, 0xb2, 0xaf, 0x88, 0x95, 0xc6, 0xdb, 0xfc, 0xe1, 0x5a, 0x47, 0x60, 0x7d, 0x2e, 0x33, 0x14, 0x09, 0x7f, 0x62, 0x45, 0x58, 0x0b, 0x16, 0x31, 0x2c, 0x97, 0x8a, 0xad, 0xb0, 0xe3, 0xfe, 0xd9, 0xc4 ]
RANGESCALE = [ 0x0FFFFFFF, 0x05555556, 0x02492492, 0x01111111, 0x00842108, 0x00410410, 0x00204081, 0x00101010, 0x00080402, 0x00040100, 0x00020040, 0x00010010, 0x00008004, 0x00004001, 0x00002000, 0x00001000 ]
COS16 = [ 8192, 8035, 7568, 6811, 5793, 4551, 3135, 1598 ]
LOUDNESS4 = [[-1, 0, 0, 0], [-2, 0, 0, 1], [-2, 0, 0, 1], [-2, 0, 0, 1]]
LOUDNESS8 = [[-2, 0, 0, 0, 0, 0, 0, 1], [-3, 0, 0, 0, 0, 0, 1, 2], [-4, 0, 0, 0, 0, 0, 1, 2], [-4, 0, 0, 0, 0, 0, 1, 2]]

# ---- SBC codec ----
RATE = 32000
SAMPLES_PER_FRAME = 128          # 16 blocks x 8 subbands = 4 ms
FRAME_BYTES = 44
FRAMES_PER_PACKET = 6
END = bytes([0x7e, 0x01, 0x00, 0x01, 0, 0, 0, 0, 0, 0, 0x7e])   # tells the radio to stop transmitting


def _sat(v):
    return -32768 if v < -32768 else 32767 if v > 32767 else v


def _wrap(v):
    return ((v + 32768) & 0xFFFF) - 32768


def _crc(p, o, subbands=8, channels=1):
    n = channels * subbands * 4
    c = CRC8[CRC8[0x0f ^ p[o + 1]] ^ p[o + 2]]
    for i in range(4, 4 + n // 8):
        c = CRC8[c ^ p[o + i]]
    if n % 8:
        c = ((c << 4) & 0xFF) ^ CRC8[(c >> 4) ^ (p[o + 4 + n // 8] >> 4)]
    return c & 0xFF


class _Frame:
    __slots__ = ("frequency", "mode", "allocation", "blocks", "subbands", "bitpool")

    def __init__(self):
        self.frequency, self.mode, self.allocation, self.blocks, self.subbands, self.bitpool = 1, 0, 0, 16, 8, 18

    def channels(self):
        return 1 if self.mode == 0 else 2

    def size(self):
        return 4 + (4 * self.subbands * self.channels() + self.blocks * self.bitpool * (2 if self.mode == 1 else 1)
                    + (self.subbands if self.mode == 3 else 0) + 7) // 8

    def valid(self):
        max_bits = 16 * self.subbands * self.blocks * self.channels() - 32 - 4 * self.subbands * self.channels() \
            - (self.subbands if self.mode == 3 else 0)
        return self.bitpool <= min(max_bits // (self.blocks * (2 if self.mode == 1 else 1)),
                                   (32 if self.mode >= 2 else 16) * self.subbands)


def _header(p, o, size):
    if size < 4:
        return None
    f = _Frame()
    b0, b1 = p[o], p[o + 1]
    if b0 == 0xad:                       # mSBC
        f.frequency, f.blocks, f.bitpool = 0, 15, 26
    elif b0 == 0x9c:
        f.frequency = b1 >> 6
        f.blocks = (1 + ((b1 >> 4) & 3)) * 4
        f.mode = (b1 >> 2) & 3
        f.allocation = (b1 >> 1) & 1
        f.subbands = (1 + (b1 & 1)) * 4
        f.bitpool = p[o + 2]
    else:
        return None
    if not f.valid() or size < f.size():
        return None
    if _crc(p, o, f.subbands, f.channels()) != p[o + 3]:
        return None
    return f


def _allocate(f, scf, bits):
    """Bit allocation for one channel (mono); scf and bits are lists of 8."""
    offsets = (LOUDNESS4 if f.subbands == 4 else LOUDNESS8)[f.frequency]
    needs = [0] * 8
    max_need = 0
    for sb in range(f.subbands):
        n = scf[sb]
        if f.allocation == 0:
            n = n - offsets[sb] if n != 0 else -5
            if n > 0:
                n //= 2
        needs[sb] = n
        if n > max_need:
            max_need = n
    count = 0
    slice_ = max_need + 1
    bc = 0
    while bc < f.bitpool:
        bs = slice_
        slice_ -= 1
        count = bc
        for sb in range(f.subbands):
            n = needs[sb]
            bc += (1 if bs <= n < bs + 15 else 0) + (1 if n == bs else 0)
    for sb in range(f.subbands):
        n = needs[sb] - slice_
        bits[sb] = 0 if n < 2 else min(n, 16)
    for sb in range(f.subbands):
        if count >= f.bitpool:
            break
        b = bits[sb]
        n = 1 if 0 < b < 16 else (2 if needs[sb] == slice_ + 1 and f.bitpool > count + 1 else 0)
        bits[sb] += n
        count += n
    for sb in range(f.subbands):
        if count >= f.bitpool:
            break
        if bits[sb] < 16:
            bits[sb] += 1
            count += 1


_ORDER = (7, 3, 6, 0, 5, 1, 4, 2)


class Encoder:
    """32 kHz mono PCM (ints, -32768..32767) -> framed SBC packets for the radio."""

    def __init__(self):
        self.index = 0
        self.x = [[[0] * 5 for _ in range(8)] for _ in range(2)]
        self.sy = [0, 0, 0, 0]
        self.pending = []

    def _analyze8(self, pcm, off, out, oo):
        idx, odd = self.index // 2, self.index & 1
        in_idx = 5 - idx if idx else 0
        x = self.x[odd]
        temp = [0] * 8
        for i in range(8):
            xi = x[i]
            xi[in_idx] = pcm[off + _ORDER[i]]
            w = ENC_WINDOW8[i]
            temp[i] = xi[0] * w[idx] + xi[1] * w[idx + 1] + xi[2] * w[idx + 2] + xi[3] * w[idx + 3] + xi[4] * w[idx + 4]
        sy = self.sy
        y = [temp[0] + sy[0], temp[2] + temp[3], temp[4] + temp[5], temp[6] + temp[7], sy[1], sy[2], sy[3], temp[1]]
        sy[0] = sy[1] = sy[2] = sy[3] = 0
        w0 = ENC_WINDOW8B[0]
        x0 = x[0]
        for j in range(5):
            sy[0] += x0[j] * w0[idx + j]
            for i in (1, 2, 3):
                sy[i] += x[2 * i][j] * ENC_WINDOW8B[2 * i][idx + j] - x[2 * i + 1][j] * ENC_WINDOW8B[2 * i + 1][idx + j]
        y16 = [_sat((v + 16384) >> 15) for v in y]
        for i in range(8):
            row = ENC_COSMATRIX8[i]
            s = (y16[0] * row[0] + y16[1] * row[1] + y16[2] * row[2] + y16[3] * row[3]
                 + y16[4] * row[4] + y16[5] * row[5] + y16[6] * row[6] + y16[7] * row[7])
            out[oo + i] = _sat((s + 4096) >> 13)
        self.index = self.index + 1 if self.index < 9 else 0

    def encode_frame(self, pcm, off=0, allocation=0):
        f = _Frame()
        f.allocation = allocation
        samples = [0] * 128
        for block in range(16):
            self._analyze8(pcm, off + block * 8, samples, block * 8)
        scf = [0] * 8
        bits = [0] * 8
        for sb in range(8):
            maximum = 0
            for block in range(16):
                v = samples[block * 8 + sb]
                maximum |= ~v if v < 0 else v
            factor = 0
            v = maximum
            while v > 1:
                v >>= 1
                factor += 1
            scf[sb] = factor
        _allocate(f, scf, bits)
        out = bytearray(FRAME_BYTES)
        out[0] = 0x9c
        out[1] = 0x71 | (allocation << 1)
        out[2] = 18
        pos, count, buf = 4, 0, 0
        for sb in range(8):
            buf = ((buf << 4) | (scf[sb] & 0xF)) & 0xFFFFFFFFFFFF
            count += 4
            while count >= 8:
                count -= 8
                out[pos] = (buf >> count) & 0xFF
                pos += 1
        for block in range(16):
            base = block * 8
            for sb in range(8):
                n = bits[sb]
                if n == 0:
                    continue
                rng = (1 << n) - 1
                q = (((samples[base + sb] * rng) >> (scf[sb] + 1)) + rng) >> 1
                buf = ((buf << n) | (q & ((1 << n) - 1))) & 0xFFFFFFFFFFFF
                count += n
                while count >= 8:
                    count -= 8
                    out[pos] = (buf >> count) & 0xFF
                    pos += 1
        if count:
            out[pos] = (buf << (8 - count)) & 0xFF
        out[3] = _crc(out, 0)
        return bytes(out)

    def packets(self, pcm):
        """PCM (any length; a partial frame waits for the next call) -> radio packet bytes
        ("7e 00 [up to 6 escaped frames] 7e"), and the number of samples they carry."""
        out = bytearray()
        frames = 0
        in_packet = 0
        pend = self.pending
        pend.extend(pcm)
        pos = 0
        while len(pend) - pos >= SAMPLES_PER_FRAME:
            if in_packet == 0:
                out += b"\x7e\x00"
            for v in self.encode_frame(pend, pos):
                if v == 0x7d or v == 0x7e:
                    out.append(0x7d)
                    out.append(v ^ 0x20)
                else:
                    out.append(v)
            pos += SAMPLES_PER_FRAME
            frames += 1
            in_packet += 1
            if in_packet == FRAMES_PER_PACKET:
                out.append(0x7e)
                in_packet = 0
        del pend[:pos]
        if in_packet:
            out.append(0x7e)
        return bytes(out), frames * SAMPLES_PER_FRAME


class Decoder:
    """The radio's byte stream -> 32 kHz mono PCM. feed() returns a list of (samples, rate)."""

    def __init__(self):
        self.index = 0
        self.v = [[0] * 80, [0] * 80]
        self.packet = bytearray()
        self.started = False
        self.escaped = False
        self.bad_frames = 0
        self.good_frames = 0
        self.last_command = -1       # 0 = receive audio, 1 = end, 2 = ack, 9 = our own TX echo

    def _synthesize8(self, inp, io, scale, out, oo):
        index = self.index
        idx = 10 - index if index else 0
        odd = idx & 1
        o, p = self.v[odd], self.v[1 - odd]
        shr = 12 + scale
        rnd = 1 << (shr - 1)
        c = COS16
        s07 = (inp[io] + inp[io + 7]) >> 1
        d07 = (inp[io] - inp[io + 7]) >> 1
        s16 = (inp[io + 1] + inp[io + 6]) >> 1
        d16 = (inp[io + 1] - inp[io + 6]) >> 1
        s25 = (inp[io + 2] + inp[io + 5]) >> 1
        d25 = (inp[io + 2] - inp[io + 5]) >> 1
        s34 = (inp[io + 3] + inp[io + 4]) >> 1
        d34 = (inp[io + 3] - inp[io + 4]) >> 1
        a0 = ((s07 + s34) - (s25 + s16)) * c[4]
        b3 = (-(s07 + s34) - (s25 + s16)) * 8192
        a2 = (s07 - s34) * c[6] + (s25 - s16) * c[2]
        b1 = (s34 - s07) * c[2] + (s25 - s16) * c[6]
        a1 = d07 * c[5] - d16 * c[1] + d25 * c[7] + d34 * c[3]
        b2 = -d07 * c[1] - d16 * c[3] - d25 * c[5] - d34 * c[7]
        a3 = d07 * c[7] - d16 * c[5] + d25 * c[3] - d34 * c[1]
        b0 = -d07 * c[3] + d16 * c[7] + d25 * c[1] + d34 * c[5]
        a = [(a0 + rnd) >> shr, (a1 + rnd) >> shr, (a2 + rnd) >> shr, (a3 + rnd) >> shr]
        b = [(b0 + rnd) >> shr, (b1 + rnd) >> shr, (b2 + rnd) >> shr, (b3 + rnd) >> shr]
        o[idx] = _sat(a[0])
        p[idx] = _sat(-a[0])
        for i in (1, 2, 3):
            o[i * 10 + idx] = _sat(a[i])
            o[(8 - i) * 10 + idx] = _sat(-a[i])
        o[40 + idx] = 0
        for i in (1, 2, 3, 4):
            p[i * 10 + idx] = _sat(b[i - 1])
            p[(8 - i) * 10 + idx] = _sat(b[i - 1])
        for i in range(8):
            w = DEC_WINDOW8[i]
            base = i * 10
            s = 0
            for j in range(10):
                s += o[base + j] * w[index + j]
            out[oo + i] = _sat((s + 4096) >> 13)
        self.index = index + 1 if index < 9 else 0

    def _decode_frame(self, f, data, o, out, oo):
        pos, count, buf = o + 4, 0, 0
        scf = [0] * 8
        bits = [0] * 8
        for sb in range(f.subbands):
            while count < 4:
                buf = ((buf << 8) | data[pos]) & 0xFFFFFFFFFFFF
                pos += 1
                count += 8
            count -= 4
            scf[sb] = (buf >> count) & 0xF
        _allocate(f, scf, bits)
        maximum = max(scf[:f.subbands])
        scale = 14 - maximum
        samples = [0] * (f.blocks * f.subbands)
        for block in range(f.blocks):
            for sb in range(f.subbands):
                n = bits[sb]
                if n == 0:
                    continue
                while count < n:
                    buf = ((buf << 8) | data[pos]) & 0xFFFFFFFFFFFF
                    pos += 1
                    count += 8
                count -= n
                q = (buf >> count) & ((1 << n) - 1)
                value = (q * 2 + 1) * RANGESCALE[n - 1]
                samples[block * f.subbands + sb] = _wrap((value - (1 << 28)) >> (28 - (scf[sb] + 1 + scale)))
        for block in range(f.blocks):
            self._synthesize8(samples, block * 8, scale, out, oo + block * 8)
        return f.blocks * f.subbands

    def feed(self, data):
        res = []
        pk = self.packet
        for b in data:
            if b == 0x7e:
                if self.started and pk and not self.escaped:
                    self._packet(res)
                self.escaped = False
                self.started = True
                del pk[:]
                continue
            if not self.started:
                continue
            if not self.escaped and b == 0x7d:
                self.escaped = True
                continue
            pk.append(b ^ 0x20 if self.escaped else b)
            self.escaped = False
            if len(pk) >= 65536:             # runaway: drop and resync
                self.started = False
                del pk[:]
        return res

    def _packet(self, res):
        pk = self.packet
        size = len(pk)
        self.last_command = pk[0]
        if self.last_command not in (0, 3):
            return                            # 0/3 = receive audio
        pos = 1
        pcm = []
        rate = RATE
        while pos < size:
            f = _header(pk, pos, size - pos)
            if f is None or f.mode != 0 or f.subbands != 8:
                self.bad_frames += 1
                break
            buf = [0] * (f.blocks * f.subbands)
            n = self._decode_frame(f, pk, pos, buf, 0)
            pcm.extend(buf[:n])
            rate = (16000, 32000, 44100, 48000)[f.frequency]
            self.good_frames += 1
            pos += f.size()
        if pcm:
            res.append((pcm, rate))


# ======================================================================================
# Finding the radio's audio channel (a Bluetooth SDP lookup, done with the standard library)
# ======================================================================================
AUDIO_UUID = "39144315-32fa-40db-85ed-fbfeba2d86e6"       # the radio's own audio service ("BS AOC")
RX_SINK = "gbc_uvpro_rx"                                  # the radio's receive audio comes out of this virtual device's monitor
TX_SINK = "gbc_uvpro_tx"                                  # whatever is played into this virtual device is sent to the radio


def have_bluetooth_sockets():
    return hasattr(socket, "AF_BLUETOOTH") and hasattr(socket, "BTPROTO_RFCOMM") and hasattr(socket, "BTPROTO_L2CAP")


def _el(typ, size_idx, payload):
    return bytes([(typ << 3) | size_idx]) + payload


def _seq(content):
    if len(content) < 256:
        return bytes([0x35, len(content)]) + content
    return bytes([0x36]) + struct.pack(">H", len(content)) + content


def sdp_request(uuid_str, tid, cont=b""):
    """A ServiceSearchAttributeRequest for one 128-bit UUID, asking for its ProtocolDescriptorList (attribute 4)."""
    u = bytes.fromhex(uuid_str.replace("-", ""))
    body = _seq(_el(3, 4, u)) + struct.pack(">H", 0x0FFF) + _seq(_el(1, 1, struct.pack(">H", 4))) + bytes([len(cont)]) + cont
    return bytes([0x06]) + struct.pack(">HH", tid, len(body)) + body


def _parse_el(b, o):
    """One SDP data element at b[o:] -> (value, next offset). Sequences come back as lists, numbers as ints, the rest as bytes."""
    h = b[o]
    typ, sz = h >> 3, h & 7
    o += 1
    if typ == 0:
        return None, o
    if sz < 5:
        n = (1, 2, 4, 8, 16)[sz]
    elif sz == 5:
        n = b[o]
        o += 1
    elif sz == 6:
        n = struct.unpack(">H", b[o:o + 2])[0]
        o += 2
    else:
        n = struct.unpack(">I", b[o:o + 4])[0]
        o += 4
    raw = b[o:o + n]
    if len(raw) < n:
        raise ValueError("short SDP data")
    if typ in (6, 7):
        out, p = [], 0
        while p < n:
            v, p = _parse_el(raw, p)
            out.append(v)
        return out, o + n
    if typ in (1, 2, 5):
        return int.from_bytes(raw, "big", signed=(typ == 2)), o + n
    if typ == 3:
        return ("uuid", raw.hex()), o + n
    return raw, o + n


def sdp_find_channel(pdu_data):
    """The RFCOMM channel in a ServiceSearchAttributeResponse's attribute lists, or 0."""
    v, _ = _parse_el(pdu_data, 0)

    def uu(x):                                          # a UUID as an int whatever its length
        return int(x[1], 16) if isinstance(x, tuple) and x and x[0] == "uuid" else None

    def walk(x):
        if isinstance(x, list):
            if len(x) >= 2 and uu(x[0]) in (0x0003,) and isinstance(x[1], int):
                return x[1]
            for y in x:
                r = walk(y)
                if r:
                    return r
        return 0
    return walk(v)


def sdp_lookup(addr, uuid_str=AUDIO_UUID, timeout=8.0):
    """Asks the radio which RFCOMM channel carries its audio. -> channel number (1..30), or 0 if it didn't say."""
    s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_SEQPACKET, socket.BTPROTO_L2CAP)
    s.settimeout(timeout)
    try:
        s.connect((addr, 1))                            # PSM 1 = SDP
        cont, data, tid = b"", b"", 1
        for _ in range(12):
            s.send(sdp_request(uuid_str, tid, cont))
            r = s.recv(4096)
            if len(r) < 9 or r[0] != 0x07:
                return 0
            n = struct.unpack(">H", r[5:7])[0]               # bytes of attribute data in this reply
            data += r[7:7 + n]
            cl = r[7 + n] if len(r) > 7 + n else 0           # continuation state: more to fetch if non-empty
            cont = r[8 + n:8 + n + cl]
            tid += 1
            if not cl:
                break
        return sdp_find_channel(data)
    finally:
        try:
            s.close()
        except OSError:
            pass


def sdptool_channel(addr, uuid_str=AUDIO_UUID):
    """Fallback: the old sdptool program, if it is installed. -> channel or 0."""
    exe = shutil.which("sdptool")
    if not exe:
        return 0
    try:
        out = subprocess.run([exe, "browse", addr], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return 0
    for rec in re.split(r"\n\s*\n", out):
        if uuid_str.lower() in rec.lower():
            m = re.search(r"Channel:\s*(\d+)", rec)
            if m:
                return int(m.group(1))
    return 0


def find_channel(addr, override=0):
    """-> (channel, how). Tries the number you set, then asking the radio, then sdptool."""
    if override:
        return int(override), "set by you"
    ch = 0
    try:
        ch = sdp_lookup(addr)
    except (OSError, ValueError, struct.error, IndexError):
        ch = 0
    if ch:
        return ch, "asked the radio"
    ch = sdptool_channel(addr)
    return (ch, "sdptool") if ch else (0, "")


def open_rfcomm(addr, channel, timeout=12.0):
    """The radio wants a plain connection (PocketHF asks for an insecure socket first); if that is refused, ask the usual way."""
    last = None
    for low in (True, False):
        s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        if low:
            try:
                s.setsockopt(274, 4, struct.pack("BB", 1, 0))    # SOL_BLUETOOTH / BT_SECURITY = low
            except OSError:
                pass
        s.settimeout(timeout)
        try:
            s.connect((addr, channel))
        except OSError as ex:
            last = ex
            s.close()
            time.sleep(0.25)
            continue
        s.settimeout(1.0)
        return s
    raise last


# ======================================================================================
# Virtual sound devices (PulseAudio / PipeWire) and the bridge
# ======================================================================================
def _run(cmd, timeout=8):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
    except (OSError, subprocess.SubprocessError) as ex:
        return 1, "", str(ex)


def audio_tools_missing():
    return [t for t in ("pactl", "pacat", "parec") if not shutil.which(t)]


def pulse_sinks():
    rc, out, _ = _run(["pactl", "list", "short", "sinks"])
    return [l.split("\t")[1] for l in out.splitlines() if "\t" in l] if rc == 0 else []


def release_classic(addr, log=lambda m: None):
    """Linux connects a paired radio as a headset by itself, and the radio then refuses its own audio channel to anyone else.
    If that link is up, closes it. -> True if one was closed."""
    bt = shutil.which("bluetoothctl")
    if not bt or not re.fullmatch(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", addr or ""):
        return False

    def connected():
        rc, out, _ = _run([bt, "info", addr], 6)
        return "Connected: yes" in out
    if not connected():
        return False
    rc, out, err = _run([bt, "disconnect", addr], 10)
    log("audio: closed the computer's own Bluetooth link to the radio (%s)" % (out or err).replace("\n", " | ")[-100:])
    for _ in range(8):                                   # up to 4 seconds for it to let go
        if not connected():
            break
        time.sleep(0.5)
    time.sleep(0.8)                                      # let the radio settle
    return True


class Bridge:
    """Carries sound both ways between the radio's audio channel and two virtual sound devices.
    The radio's receive audio is played into the sink RX_SINK (read it from RX_SINK.monitor);
    whatever is played into TX_SINK is encoded and sent to the radio, which transmits while it arrives."""

    def __init__(self, addr, status_path, log=lambda m: None, channel=0, hang_ms=800, lead_ms=120, thresh=40, max_tx_s=180, connect=None):
        self.addr = (addr or "").upper()
        self.status_path = status_path
        self.log = log
        self.override = int(channel or 0)
        self.hang_ms, self.lead_ms, self.thresh, self.max_tx_s = int(hang_ms), int(lead_ms), int(thresh), int(max_tx_s)
        self.connect_fn = connect                           # tests give their own connection
        self.stop_ev = threading.Event()
        self.lock = threading.Lock()
        self.sock = None
        self.state, self.detail = "starting", ""
        self.channel, self.how = 0, ""
        self.modules = []
        self.pacat = self.parec = None
        self.rxbuf = bytearray()
        self.dec = Decoder()
        self.enc = Encoder()
        self.keyed = False
        self.key_t0 = 0.0
        self.locked_out = False
        self.last_rx = 0.0
        self.rx_peak = 0
        self.tx_peak = 0
        self.tx_count = 0
        self.tx_secs = 0.0
        self.rx_secs = 0.0
        self.t0 = time.time()

    # ---------------------------------------------------------------- status
    def set_state(self, state, detail=""):
        if (state, detail) != (self.state, self.detail):
            self.log("audio: %s %s" % (state, detail))
        self.state, self.detail = state, detail
        self.write_status()

    def write_status(self):
        d = {"audio": True, "pid": os.getpid(), "t": time.time(), "state": self.state, "detail": self.detail, "addr": self.addr,
             "channel": self.channel, "how": self.how, "keyed": self.keyed, "hearing": time.time() - self.last_rx < 3,
             "rx_peak": self.rx_peak, "tx_peak": self.tx_peak, "frames": self.dec.good_frames, "bad": self.dec.bad_frames,
             "tx_count": self.tx_count, "tx_secs": round(self.tx_secs, 1), "rx_secs": round(self.rx_secs, 1), "up": int(time.time() - self.t0),
             "rx_dev": RX_SINK + ".monitor", "tx_dev": TX_SINK}
        self.rx_peak = self.tx_peak = 0
        try:
            os.makedirs(os.path.dirname(self.status_path) or ".", exist_ok=True)
            tmp = self.status_path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(d, f)
            os.replace(tmp, self.status_path)
        except OSError:
            pass

    # ---------------------------------------------------------------- sound devices
    def setup_pulse(self):
        miss = audio_tools_missing()
        if miss:
            return "needs " + ", ".join(miss) + "  (sudo apt install pulseaudio-utils)"
        have = pulse_sinks()
        for name, desc in ((RX_SINK, "GBC_UV-Pro_radio_receive"), (TX_SINK, "GBC_UV-Pro_radio_transmit")):
            if name in have:
                continue
            rc, out, err = _run(["pactl", "load-module", "module-null-sink", "sink_name=" + name, "rate=32000", "channels=1",
                                 "sink_properties=device.description=" + desc])
            if rc != 0:
                return "couldn't make the virtual sound device %s (%s)" % (name, (err or out)[:80])
            self.modules.append(out.strip())
        try:
            self.pacat = subprocess.Popen(["pacat", "--playback", "-d", RX_SINK, "--format=s16le", "--rate=32000", "--channels=1", "--latency-msec=60",
                                           "--client-name=GoBagRadioAudio", "--stream-name=receive"], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.parec = subprocess.Popen(["parec", "-d", TX_SINK + ".monitor", "--format=s16le", "--rate=32000", "--channels=1", "--latency-msec=20",
                                           "--client-name=GoBagRadioAudio", "--stream-name=transmit"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as ex:
            return "couldn't start the sound helpers (%s)" % ex
        return ""

    def teardown_pulse(self):
        for p in (self.pacat, self.parec):
            if p is not None:
                try:
                    p.kill()
                except OSError:
                    pass
        for m in self.modules:
            _run(["pactl", "unload-module", m])
        self.modules = []

    # ---------------------------------------------------------------- the radio link
    def send(self, data):
        s = self.sock
        if s is None:
            return False
        try:
            with self.lock:
                s.sendall(data)
            return True
        except OSError as ex:
            self.log("audio: send failed: %s" % ex)
            self.drop()
            return False

    def drop(self):
        s, self.sock = self.sock, None
        if s is not None:
            try:
                s.close()
            except OSError:
                pass

    def connect(self):
        if self.connect_fn:
            return self.connect_fn()
        if not have_bluetooth_sockets():
            raise OSError("this Python can't make Bluetooth connections")
        ch, how = find_channel(self.addr, self.override)
        if not ch:
            raise OSError("the radio didn't say which channel carries its audio (is it on, in range and not busy with a phone app?)")
        self.channel, self.how = ch, how
        try:
            return open_rfcomm(self.addr, ch)
        except OSError as first:
            if release_classic(self.addr, self.log):     # the computer's own headset link was holding the radio's audio: let go of it and try again
                return open_rfcomm(self.addr, ch)
            raise OSError("%s (the radio refused its audio channel %d: is a phone or another program using the radio?)" % (first, ch))

    # ---------------------------------------------------------------- receive: radio -> virtual device
    def rx_loop(self):
        s = self.sock
        while not self.stop_ev.is_set() and self.sock is s and s is not None:
            try:
                data = s.recv(2048)
            except socket.timeout:
                continue
            except OSError as ex:
                self.log("audio: read failed: %s" % ex)
                break
            if not data:
                self.log("audio: the radio closed the audio link")
                break
            for pcm, rate in self.dec.feed(data):
                if rate != RATE:
                    continue
                self.last_rx = time.time()
                self.rx_secs += len(pcm) / float(RATE)
                a = array.array("h", pcm)
                pk = max(max(a), -min(a))
                if pk > self.rx_peak:
                    self.rx_peak = pk
                with self.lock:
                    self.rxbuf += a.tobytes()
                    if len(self.rxbuf) > 2 * RATE * 2 // 2:      # more than ~1 s behind: drop the oldest
                        del self.rxbuf[:len(self.rxbuf) - RATE * 2 // 2]
        self.drop()

    def play_loop(self):
        """Every 20 ms: give the receive device what has arrived, or silence. (The radio sends nothing while its squelch is closed.)"""
        n = RATE // 50 * 2
        nxt = time.monotonic()
        while not self.stop_ev.is_set():
            nxt += 0.02
            with self.lock:
                chunk = bytes(self.rxbuf[:n])
                del self.rxbuf[:n]
            if len(chunk) < n:
                chunk += bytes(n - len(chunk))
            try:
                self.pacat.stdin.write(chunk)
                self.pacat.stdin.flush()
            except (OSError, ValueError, AttributeError):
                self.log("audio: the receive sound helper stopped")
                self.set_state("error", "the receive sound device stopped")
                self.stop_ev.set()
                return
            d = nxt - time.monotonic()
            if d > 0:
                time.sleep(d)
            else:
                nxt = time.monotonic()

    # ---------------------------------------------------------------- transmit: virtual device -> radio
    def unkey(self):
        if self.keyed:
            time.sleep(self.lead_ms / 1000.0)                    # let the radio play out what it holds
            self.send(END)
            time.sleep(0.06)
            self.send(END)
            self.keyed = False
            self.tx_secs += time.time() - self.key_t0
            self.log("audio: transmit ended after %.1f s" % (time.time() - self.key_t0))

    def tx_loop(self):
        n = RATE // 50 * 2
        quiet_ms = 0
        while not self.stop_ev.is_set():
            try:
                raw = b""
                fd = self.parec.stdout.fileno()
                while len(raw) < n:
                    r, _, _ = select.select([fd], [], [], 0.1)
                    if not r:                                     # the sound system paused the idle device and sends nothing: that is silence
                        raw += bytes(n - len(raw))
                        break
                    part = os.read(fd, n - len(raw))
                    if not part:
                        raise OSError("the transmit sound helper stopped")
                    raw += part
            except (OSError, ValueError, AttributeError) as ex:
                self.log("audio: %s" % ex)
                self.set_state("error", "the transmit sound device stopped")
                self.stop_ev.set()
                return
            a = array.array("h")
            a.frombytes(raw)
            pk = max(max(a), -min(a))
            if pk > self.tx_peak:
                self.tx_peak = pk
            loud = pk > self.thresh
            quiet_ms = 0 if loud else quiet_ms + 20
            if self.locked_out:
                if quiet_ms >= 2000:
                    self.locked_out = False
                continue
            if self.sock is None:
                if self.keyed:
                    self.keyed = False
                continue
            if not self.keyed:
                if not loud:
                    continue
                self.keyed = True
                self.key_t0 = time.time()
                self.tx_count += 1
                self.log("audio: transmit started")
                pre = max(0, self.lead_ms * RATE // 1000 // SAMPLES_PER_FRAME * SAMPLES_PER_FRAME)
                if pre:
                    self.send(self.enc.packets([0] * pre)[0])
            if self.keyed:
                if not self.send(self.enc.packets(a.tolist())[0]):
                    self.keyed = False
                    continue
                if time.time() - self.key_t0 > self.max_tx_s:
                    self.log("audio: transmit stopped after %d s (safety limit)" % self.max_tx_s)
                    self.unkey()
                    self.locked_out = True
                    continue
                if quiet_ms >= self.hang_ms:
                    self.unkey()

    # ---------------------------------------------------------------- run
    def run(self):
        self.set_state("starting", "making the virtual sound devices")
        err = self.setup_pulse()
        if err:
            self.set_state("error", err)
            self.teardown_pulse()
            return 1
        for fn in (self.play_loop, self.tx_loop):
            threading.Thread(target=fn, daemon=True).start()
        wait = 2.0
        try:
            while not self.stop_ev.is_set():
                self.set_state("connecting", "to the radio's audio channel")
                try:
                    self.sock = self.connect()
                except (OSError, ValueError) as ex:
                    self.set_state("connecting", str(ex)[:120])
                    if self.stop_ev.wait(wait):
                        break
                    wait = min(wait * 1.5, 12.0)
                    continue
                wait = 2.0
                self.dec = Decoder()
                self.set_state("connected", "")
                rx = threading.Thread(target=self.rx_loop, daemon=True)
                rx.start()
                while rx.is_alive() and not self.stop_ev.is_set():
                    self.write_status()
                    rx.join(1.0)
                if self.keyed:
                    self.keyed = False
                self.drop()
                if not self.stop_ev.is_set():
                    self.set_state("connecting", "the link dropped; trying again")
                    self.stop_ev.wait(2.0)
        finally:
            if self.keyed:
                self.send(END)
                self.send(END)
            self.drop()
            self.teardown_pulse()
            self.set_state("stopped", "")
        return 0

    def stop(self):
        self.stop_ev.set()


def bridge_main(addr, status_path, log, **kw):
    """Runs the bridge until SIGTERM / SIGINT. Used by `gobag.py --bt-audio`."""
    b = Bridge(addr, status_path, log, **kw)

    def bye(*_a):
        b.stop()
    signal.signal(signal.SIGTERM, bye)
    signal.signal(signal.SIGINT, bye)
    return b.run()
