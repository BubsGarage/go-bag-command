#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Go Bag Command, Copyright (C) Bub's Garage. Free software: you can redistribute it and/or modify it under the terms of the
# GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option)
# any later version. It is distributed WITHOUT ANY WARRANTY. See the LICENSE file. The HRL / Hamer Radio Labs names and logos are not covered.
"""Go Bag Command - keyboard-driven DOS-style home screen (by Bub's Garage)."""
import calendar, collections, curses, textwrap, glob, json, math, os, re, shlex, shutil, signal, socket, subprocess, sys, tarfile, threading, time, traceback
import hashlib, urllib.parse, urllib.request

os.environ.setdefault("ESCDELAY", "25")
HOME = os.path.expanduser("~")
CFG = HOME + "/.config/gobag"
SET = CFG + "/settings.json"
GB = HOME + "/gobag"
LOG = HOME + "/.cache/gobag.log"
NOTES = GB + "/notes.txt"
REPS = GB + "/repeaters.txt"
SATS = GB + "/sats.txt"
TLE = GB + "/tle.txt"
ALERTLOG = GB + "/alerts.log"
DEFAULT_SATS = ["METEOR-M2 3", "METEOR-M2 4", "ISS (ZARYA)"]
# ---- who this copy belongs to (the public build replaces these; the user's own call sign, name and home are set at first run) ----
DEFAULT_CALL = "N0CALL"                  # call sign used until one is entered
DEFAULT_USER = ""                  # login name shown on the lock screen until one is saved
CONTACT_EMAIL = "contact@bubs-garage.com"
OWNER_NAME = ""            # default contact name on a Field Day entry
HOME_DEFAULT = (39.8283, -98.5795)    # map centre / home position until the user sets theirs
DEFAULTS = {"theme": "green", "crt": False, "wx_freq": 162.550, "home": list(HOME_DEFAULT),
            "lastfix": None, "saver": True, "aprs_src": "internet", "last_backup": None, "autobackup": True, "min_el": 10}


def settings():
    d = dict(DEFAULTS)
    try:
        d.update(json.load(open(SET)))
    except (OSError, ValueError):
        pass
    return d


def save_settings(**kw):
    lk = None
    try:                                    # one writer at a time, so two tabs saving different keys can't undo each other
        os.makedirs(CFG, exist_ok=True)
        lk = open(SET + ".lock", "w")
        fcntl.flock(lk, fcntl.LOCK_EX)
    except (OSError, NameError):
        lk = None
    try:
        d = settings()
        d.update(kw)
        try:                                # write a temp file, then swap it in, so nobody ever reads half a file
            tmp = "%s.%d.%d.tmp" % (SET, os.getpid(), threading.get_ident())
            with open(tmp, "w") as fh:
                json.dump(d, fh)
            os.replace(tmp, SET)
        except OSError:
            pass
        return d
    finally:
        if lk:
            lk.close()


# ---------- big block letters ----------
FONT = {
    "G": [" ████", "█    ", "█  ██", "█   █", " ████"],
    "O": [" ███ ", "█   █", "█   █", "█   █", " ███ "],
    "B": ["████ ", "█   █", "████ ", "█   █", "████ "],
    "A": [" ███ ", "█   █", "█████", "█   █", "█   █"],
    "C": [" ████", "█    ", "█    ", "█    ", " ████"],
    "M": ["█   █", "██ ██", "█ █ █", "█   █", "█   █"],
    "N": ["█   █", "██  █", "█ █ █", "█  ██", "█   █"],
    "D": ["████ ", "█   █", "█   █", "█   █", "████ "],
    " ": ["   ", "   ", "   ", "   ", "   "],
}


def banner(text):
    return [" ".join(FONT[ch][r] for ch in text) for r in range(5)]


# ---------- Hamer Radio Labs (HRL) logos - drawn with the colours of whatever theme is selected ----------
FONT4 = {   # the slimmer 4-wide letters used for the GO BAG COMMAND banner on the menu (the M is 5 wide with a clear V, so MM in COMMAND stays two letters)
    "G": [" ███", "█   ", "█ ██", "█  █", " ███"], "O": [" ██ ", "█  █", "█  █", "█  █", " ██ "],
    "B": ["███ ", "█  █", "███ ", "█  █", "███ "], "A": [" ██ ", "█  █", "████", "█  █", "█  █"],
    "C": [" ███", "█   ", "█   ", "█   ", " ███"], "M": ["█   █", "██ ██", "█ █ █", "█   █", "█   █"],
    "N": ["█  █", "██ █", "████", "█ ██", "█  █"], "D": ["███ ", "█  █", "█  █", "█  █", "███ "],
    " ": ["  ", "  ", "  ", "  ", "  "],
}
F5X = {"H": ["█   █", "█   █", "█████", "█   █", "█   █"], "A": FONT["A"], "M": FONT["M"]}
F3 = {"H": ["█ █", "███", "█ █"], "A": [" █ ", "███", "█ █"], "R": ["██▄", "██▀", "█ █"], "D": ["██ ", "█ █", "██ "],
      "I": ["███", " █ ", "███"], "O": ["███", "█ █", "███"], "L": ["█  ", "█  ", "███"], "B": ["██ ", "███", "██ "],
      "S": ["▄██", "▀▄ ", "██▀"], "e": ["▄▄▄", "█▄▄", "▀▀▀"], "r": ["▄▄ ", "█▀ ", "█  "]}


def banner4(text):
    return [" ".join(FONT4[ch][r] for ch in text) for r in range(5)]


def hrl_logo(wide=False):
    """The stacked HAMer / RADIO / LABS logo. Returns [(width, [(x, text, colour pair), ...]), ...].
    Colour pairs come from the theme: 9 = bright, 4/3/2 = the three stripes, 11 = accent."""
    k = 2 if wide else 1
    sc = lambda t: "".join(ch * k for ch in t)
    lean5, lean3 = [2, 1, 1, 0, 0], [1, 0, 0]
    ham = [" ".join(F5X[c][r] for c in "HAM") for r in range(5)]
    er = [F3["e"][r] + " " + F3["r"][r] for r in range(3)]
    stripes = [9, 9, 4, 3, 2]
    aw = 29 * k
    rows = []
    for i in range(5):
        segs = [(lean5[i] * k, sc(ham[i]), stripes[i])]
        if i >= 2:
            segs.append(((lean5[i] + 18) * k, sc(er[i - 2]), 11))
        rows.append((aw, segs))
    for i in range(3):
        rows.append((aw, [((6 + lean3[i]) * k, sc(" ".join(F3[c][i] for c in "RADIO")), 3)]))
    for i in range(3):
        rows.append((aw, [((12 + lean3[i]) * k, sc(" ".join(F3[c][i] for c in "LABS")), 2)]))
    rows.append((aw, []))
    t = "FROM BUB'S GARAGE"
    rows.append((aw, [((aw - len(t)) // 2, t, 11)]))
    return rows


def hrl_badge():
    """The small square HRL badge (15 x 6)."""
    inner = " " + " ".join(F3[c][0] for c in "HRL") + " "
    rows = [(15, [(0, "╭" + "─" * 13 + "╮", 9)])]
    for r in range(3):
        rows.append((15, [(0, "│", 9), (1, " " + " ".join(F3[c][r] for c in "HRL") + " ", 9), (14, "│", 9)]))
    rows.append((15, [(0, "│", 9), (1, " ", 9), (2, "▄▄▄▄", 4), (6, "▄▄▄", 3), (9, "▄▄▄▄", 2), (14, "│", 9)]))
    rows.append((15, [(0, "╰" + "─" * 13 + "╯", 9)]))
    return rows


# ---------- the real Hamer Radio Labs artwork, turned into terminal "pixels" (half-blocks) in the theme's colours ----------
ART = {
    "logo100": [
        "...wwwwww......wwwww........wwwwwww.......wwwwwwww.....wwwwwww......................................",
        "...wwwwww.....wwwwww.......wwwwwwww.......wwwwwwww....wwwwwwww......................................",
        "...wwwww......wwwwww.......wwwwwwww.......wwwwwwww....wwwwwwww......................................",
        "...wwwww......wwwww.......wwwwwwwww......wwwwwwwww...wwwwwwww.......................................",
        "...wwwww......wwwww.......wwwwwwwww......wwwwwwwww...wwwwwwww.......................................",
        "..wwwwww......wwwww......wwwwwwwwww......wwwwwwwww..wwwwwwwww.......................................",
        "..wwwwwwwwwwwwwwwww.....wwwww.wwwwww.....wwwwwwwww..wwwwwwwww.......................................",
        "..wwwwwwwwwwwwwwwww.....wwwww.wwwwww.....wwwwwwwww.wwwwwwwwww..wwwwwwww..wwwwww.....................",
        "..wwwwwwwwwwwwwwww.....wwwww...wwwww....wwwww.wwww.wwwwwwwww...wwwwwwww.wwwwwwwww...................",
        ".rrrrrrrrrrrrrrrrr.....rrrrr...rrrrr....rrrrr.rrrrrrrr.rrrrr..wwwwwwww..wwwwwwwww...................",
        ".rrrrrr.....rrrrrr....rrrrr....rrrrr....rrrrr.rrrrrrrr.rrrrr..www.......www...www...................",
        ".ooooo.......oooo.....oooooooooooooo....oooo..ooooooo..oooo...wwwwwww...wwwwwwww....................",
        ".ooooo......oooooo...ooooooooooooooo...oooooo.ooooooo.oooooo..rrrrrrr...rrrrrrw.....................",
        "..............................................................rrr.......rr.rrr......................",
        "yyyyyy......yyyyy...yyyyy......yyyyyy..yyyyy..yyyyyy..yyyyy...ooo......ooo..ooo.....................",
        "yyyyyy.....yyyyyy..yyyyyy......yyyyyy..yyyyy..yyyyy..yyyyyy..yyyyyyyy..yyy..yyy.....................",
        "yyyyy......yyyyyy..yyyyy.......yyyyyy..yyyyy..yyyyy..yyyyyy..yyyyyyyy..yyy..yyy.....................",
        "....................................................................................................",
        "....................................................................................................",
        ".............................ooooooooooo.......oooooo......ooooooooo......oooo......oooooooo........",
        "............................oooooooooooo......ooooooo......ooooooooooo....oooo....ooooooooooo.......",
        "............................ooooooooooooo.....ooooooo.....oooooooooooo....oooo...ooooooooooooo......",
        "............................oooo....ooooo....oooooooo.....ooooo..oooooo..ooooo...ooooo...ooooo......",
        "............................oooo....ooooo....oooooooo.....oooo....ooooo..ooooo..ooooo.....oooo......",
        "............................oooooooooooo....oooo.oooo.....oooo....ooooo..oooo...oooo......oooo......",
        "...........................oooooooooooo.....oooo.ooooo...ooooo....oooo...oooo...oooo.....ooooo......",
        "...........................ooooooooooo.....oooo..ooooo...ooooo....oooo...oooo..ooooo.....ooooo......",
        "...........................ooooo.ooooo....oooooooooooo...oooo....ooooo..ooooo..ooooo.....oooo.......",
        "...........................oooo..ooooo....oooooooooooo...oooo...ooooo...ooooo..ooooo....ooooo.......",
        "...........................oooo..ooooo...ooooooooooooo...oooooooooooo...oooo....oooooooooooo........",
        "..........................ooooo...ooooo..oooo.....oooo..oooooooooooo....oooo....ooooooooooo.........",
        "..........................ooooo...ooooo.ooooo.....ooooo.oooooooooo.....ooooo.....ooooooooo..........",
        "....................................................................................................",
        "....................................................................................................",
        "......................................................yyyy..........yyyyy.....yyyyyyyyyy....yyyyyyy.",
        "......................................................yyyy.........yyyyyy.....yyyyyyyyyy...yyyyyyyyy",
        "......................................................yyyy.........yyyyyy.....yyyy..yyyy..yyyy..yyyy",
        "......................................................yyy.........yyyyyyy....yyyy...yyyy..yyyy......",
        ".....................................................yyyy.........yyy.yyy....yyyyyyyyyy...yyyyyyyy..",
        ".....................................................yyyy........yyyy.yyyy...yyyyyyyyy....yyyyyyyyy.",
        ".....................................................yyyy........yyy..yyyy...yyyyyyyyyy.....yyyyyyy.",
        ".....................................................yyyy.......yyyyyyyyyy..yyyy....yyy..yyy...yyyy.",
        ".....................................................yyyyyyyyy.yyyyyyyyyyy..yyyyy.yyyyy..yyyy..yyyy.",
        "....................................................yyyyyyyyyy.yyyyyyyyyyy..yyyyyyyyyyy..yyyyyyyyy..",
        "....................................................yyyyyyyyyyyyyy....yyyy..yyyyyyyyyy....yyyyyyy...",
        "....................................................................................................",
        "....................................................................................................",
        "....................................................................................................",
    ],
    "logo76": [
        "...wwww....wwww......wwwww......wwwwww...wwwwww.............................",
        "..wwwww....wwww......wwwww......wwwwww...wwwwww.............................",
        "..wwww.....wwww.....wwwwwww....wwwwwww..wwwwwww.............................",
        "..wwww....wwwww....wwwwwwww....wwwwwww..wwwwwww.............................",
        "..wwwwwwwwwwww.....wwwwwwww....wwwwwww.wwwwwww..............................",
        ".wwwwwwwwwwwww....wwww.wwww....wwwwwww.wwwwwww..wwwww...www.................",
        ".wwwwwwwwwwwww....wwww.wwww....wwwwwwwwwwwwwww..wwwwww.wwwwww...............",
        ".rrrrrrrrrrrrr...rrrr..rrrr...rrrr.rrrrrr.rrrr.www.....ww..ww...............",
        ".oooo.....ooo....oooooooooo...oooo.ooooo..ooo..wwwwww..wwwwww...............",
        ".oooo....oooo...oooooooooooo..oooo.ooooo.oooo..rrrrrr.rrrrrr................",
        ".yyy.....yyyy..yyyy....yyyyy..yyy..yyyy..yyyy..oo.....oo..oo................",
        "yyyy.....yyyy..yyyy.....yyyy..yyy..yyyy..yyyy..yyyyyy.yy..yy................",
        "yyyy.....yyy...yyy......yyyy..yyy...yy...yyy...yyyyy..yy..yy................",
        "............................................................................",
        "......................oooooooo......oooo.....ooooooo....oooo....oooooo......",
        "......................ooooooooo....ooooo....ooooooooo...ooo...ooooooooo.....",
        ".....................oooo..oooo....ooooo....oooooooooo..ooo..ooooo.oooo.....",
        ".....................oooo..oooo...oooooo....ooo...oooo..ooo..ooo....oooo....",
        ".....................ooooooooo...oooooooo...ooo...oooo.oooo..ooo....oooo....",
        ".....................oooooooo....ooo..ooo...ooo...ooo..oooo.oooo....ooo.....",
        "....................ooooooooo...ooooooooo..oooo...ooo..ooo..oooo....ooo.....",
        "....................oooo.oooo...ooooooooo..oooo.ooooo..ooo..oooo...oooo.....",
        "....................ooo...ooo..oooooooooo..ooooooooo...ooo...ooooooooo......",
        "....................ooo...oooo.ooo....ooo..ooooooo....oooo....oooooo........",
        "............................................................................",
        "..........................................yy........yyy.....yyyyyy.....yyyy.",
        ".........................................yyy.......yyyy....yyyyyyyy..yyyyyyy",
        ".........................................yyy.......yyyyy...yyy..yyy.yyy..yyy",
        ".........................................yyy......yyyyyy...yyy..yyy.yyyyy...",
        "........................................yyy.......yy.yyy..yyyyyyyy..yyyyyyy.",
        "........................................yyy......yyy.yyy..yyyyyyyy....yyyyyy",
        "........................................yyy.....yyyyyyyy..yyy..yyy.yyy..yyy.",
        "........................................yyyyyyy.yyyyyyyy..yyyyyyyy.yyyyyyyy.",
        "........................................yyyyyyyyyy....yyy.yyyyyyy...yyyyyy..",
        "............................................................................",
        "............................................................................",
    ],
    "logo56": [
        "..www...www....wwww....wwwww..wwwww.....................",
        "..www...www....wwwww...wwwww..wwwww.....................",
        ".wwww...www...wwwwww...wwwww..wwww......................",
        ".wwwwwwwwww...wwwwww...wwwww.wwwww......................",
        ".wwwwwwwww...www.www...wwwww.wwwww.wwwww.wwww...........",
        ".rrrrrrrrr...rrr.rrr..rrrrrrrrrrrr.wwww.wwwww...........",
        ".oor...ooo..oooooooo..ooo.ooor.oo..wwww.wwwww...........",
        ".oo....ooo..oooooooo..ooo.ooo.ooo..rrrr.rrrr............",
        "yyy....yyy.yyy...yyyy.yyy.yyy.yyy..o....o..o............",
        "yyy...yyy..yyy....yyy.yy..yy..yyy.yyyyy.y..y............",
        "........................................................",
        "................oooooo....oooo...oooooo..ooo...ooooo....",
        "................ooooooo...oooo...oooooo..ooo..ooooooo...",
        "................oo..ooo..ooooo..ooo..ooo.ooo.ooo..ooo...",
        "...............ooooooo...oo.oo..ooo..ooo.oo..oo...ooo...",
        "...............oooooo...ooo.oo..ooo..oo..oo.ooo...ooo...",
        "...............ooo.oo..ooooooo..oo..ooo.ooo.ooo..ooo....",
        "...............oo..ooo.ooooooo..oooooo..ooo..oooooo.....",
        "...............oo..ooo.oo...oo..ooooo...oo....oooo......",
        "........................................................",
        "..............................yy......yyy...yyyyy..yyyyy",
        "..............................yy.....yyyy..yyy.yy.yyy.yy",
        "..............................yy.....yyyy..yyyyyy.yyyyy.",
        "..............................yy....yy.yy..yyyyyy..yyyyy",
        ".............................yyy....yyyyy..yy..yy.yy.yyy",
        ".............................yyyyyyyyyyyyy.yyyyyy.yyyyy.",
        "...................................................yy...",
        "........................................................",
    ],
}


def _badge16():
    """The HRL badge: white frame, HRL, three stripes - hand-pixeled so the letters stay clean at 16 px."""
    g = [["."] * 16 for _ in range(16)]
    for i in range(16):
        g[0][i] = g[15][i] = g[i][0] = g[i][15] = "w"
    f = {"H": ("101", "101", "111", "101", "101"), "R": ("110", "101", "110", "101", "101"), "L": ("100", "100", "100", "100", "111")}
    for k, ch in enumerate("HRL"):
        for ry in range(5):
            for rx in range(3):
                if f[ch][ry][rx] == "1":
                    g[3 + ry][2 + k * 4 + rx] = "w"
    for yy, c in ((9, "r"), (11, "o"), (13, "y")):
        for xx in range(3, 13):
            g[yy][xx] = c
    return ["".join(r) for r in g]


ART["badge16"] = _badge16()
ART_ROLE = {"w": 9, "r": 4, "o": 3, "y": 1}          # white lettering, red / orange / yellow stripes -> theme colour pairs
_ART_PAIRS = {}


def art_attr(fg, bg):
    k = (fg, bg)
    if k not in _ART_PAIRS:
        n = 200 + len(_ART_PAIRS)
        if n >= curses.COLOR_PAIRS:
            return None
        curses.init_pair(n, fg, bg)
        _ART_PAIRS[k] = n
    return curses.color_pair(_ART_PAIRS[k])


def art_size(name):
    return len(ART[name][0]), len(ART[name]) // 2


def art_pick(max_w, max_rows, names=("logo100", "logo76", "logo56")):
    """Biggest piece of artwork that fits, or None."""
    for n in names:
        w, r = art_size(n)
        if w <= max_w and r <= max_rows:
            return n
    return None


def draw_img(put, name, y, x):
    """Paint ART[name] with the current theme: every colour role becomes the matching theme colour."""
    px = ART[name]
    try:
        bg = curses.pair_content(1)[1]
        col = {k: curses.pair_content(p)[0] for k, p in ART_ROLE.items()}
    except curses.error:
        return False
    for ry in range(len(px) // 2):
        top, bot = px[2 * ry], px[2 * ry + 1]
        runs = []                                        # [x, text, attr]
        for cx in range(len(top)):
            t, b = top[cx], bot[cx]
            if t == "." and b == ".":
                runs.append((" ", art_attr(bg, bg)))
                continue
            if t == b:
                ch, a = "█", art_attr(col[t], bg)
            elif b == ".":
                ch, a = "▀", art_attr(col[t], bg)
            elif t == ".":
                ch, a = "▄", art_attr(col[b], bg)
            else:
                ch, a = "▀", art_attr(col[t], col[b])
            runs.append((ch, a))
        cx = 0
        while cx < len(runs):
            if runs[cx] is None:
                cx += 1
                continue
            a = runs[cx][1]
            j, txt = cx, ""
            while j < len(runs) and runs[j] is not None and runs[j][1] == a:
                txt += runs[j][0]
                j += 1
            put(y + ry, x + cx, txt, a if a is not None else curses.A_NORMAL)
            cx = j
    return True



import atexit, base64, fcntl, struct, termios, zlib
# ---------- smooth, true-image logos (Kitty terminal). Anywhere else the pixel-art versions above are used. ----------
GFX_B64 = {
    "logo": "iVBORw0KGgoAAAANSUhEUgAABLAAAAKJCAMAAACcWiCiAAAA8FBMVEX////////////////////////////////////////////////////////////////oRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRi9vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb2ssbRaAAAAUHRSTlMAESIzRFVmd4iZqrvM3e7/ABEiM0RVZneImaq7zN3u/wARIjNEVWZ3iJmqu8zd7v8AESIzRFVmd4iZqrvM3e7/ABEiM0RVZneImaq7zN3u/z/MVPgAAErlSURBVHja7V1pc9u4EoTv267sJpvdTTavdB+U5NJ9y+X7dv7/v3m27MSyREkkMIOD7P7wal9siyBFNGZ6Bg0hAmPtQA17K4ICW4rD2BbM2DggA+tYdw64oPRNr+zzDGpTAPHC1pEa9miGsas4DO4Xd2X/iAx7nOM8OOLC4arB12we1jGDYwZVptiyY56tWc7rk9hf4Rvn2qGVhMXFo4crmMExw74VS9ya5S/u6qEtocqyzPWIDwrD3mQa0j4mcMygPBNpJt+mxVnWWBkinWaM4eA2I2Gt2Zeo7mAGxwzrdixxqoTArLmv0U6zDb6R7llJWFwB1hE0d2juRpa4PXspgIEGttgGunLISFjrxnQHY9IlAM2dZZ6tsj4kamFo15VQkGhVYBPWoLnHDcrigh2a+4HdD0mf4rZpJWGxBVh7mMExgyXVuU1rQxaWHqKDFTeKA0SC0TrbiLYxg2OGDTs0911rRSFB3NLA3Newz0lYW9YVAjYwg2OGbTuWuH2bX9zdI2f6s1k1d9kvmy/AOoTmHjfsWVFWVo1hODsxWebbpkNjVSasXbYBHWACQ3M3UVZet7nfed8h7WWLlbB2bCtc7mIGC7SNGlCPtyzud950qbq1y0pYu7bVAbYwg2OGTVg1GNlUsm+/pQTVt716aGMnK+AmLNkRc2Dvi7ttn1PLAnI4so+wGAOsw1XMYAGrBgNto4e2tjWxxQdrzlk1SMaFnAEWrBpip7nbUZ3bsPfF3XWqgWjbPsLaPoLmDkTMqmHbWs193S25eI+XsCQiWdbGMFg1CFg1mFji7LVq2D9yyceJ0R5ZlrBY+yzQNipg1eCiVcOacK6tac85q4YXwlq1ikJh1RA7RMSqYcW9jS4HDmruEpLlpnVFS8BhrEbDqmHPQesDlor8jm2ExZujwh5ZwKrBBFPYao/MmmGtu2bVIJN784Z80NwFrBpMLHG2WjXsOTbbeK0aZFiWl0HRNipg1WBg0tlqj7xho/OBMGbVIEFYG7bVLAEBq4aoWjUw9wjsOmaPLBPL7rn2BAEBe2ThSDOYXqcWDprdsYywmCM+2CMLWDW4aNWw5dQmQsYmInbNPaQGsGdVuAcIWDVYYYmy7t5pDizK2yq75h5ubVhz7QECItpWDRtRagbTLmBvuNY2Gpawdpnb7jGBY4ZVWDUYS2c4MtktfsLatijAQtuogFWDiSXOSqsGDdHKjlv2yKHHvOMa4QMCVg3ONIPptT1g2VB0YBVhsStqsEcWsGowYdVwYKFVwzb/3D/aX3HKHjnsGsX9CGHVIGDVAKsGbfU2+u3Pm0c2RYXsMSrskaG5G5lwNlo1aFCD6ENDLVGhPRUAaO4CVg0mlridOO7J4+hr2LOJsPhFQFg1QHOHVYOujnEGql3RkcYe2JOfwh4ZmruLVg2Haw7uIebYA7l2ZBNhsQdYsGqA5u6kVQP9i6ujpYFBNtZCs0FLcxvuNYUAItpWDQdRtWrY1sRXxFyrpVAQtNCy71g+DQhYNejR3Mn7ndcOdREWrQyzbxFhrR+5txMTELBHdqYZTOgttjGMXUvrWFDFUMMzhFWDgD2yi1YNq+5tImSpzK9bFBSuu7dNALAdlhip22bVsLKvkbB23LJqCBwU7rlWYQWguTtq1bClka9IK1279jS76miwgFWDQNuoiSVu165+59VDnYR14JZVQ1DC2nVM/gME7JEdtWrY0clXlAKcrtrmph1DgVWDgD0y7JH1dIuz0O2GPXWCHed6bgEBqwY982zP2ZYG4mYiXd2uW3Zk1bBqELBHhlXDhma+IpSOdVHtth3UCasGaO5Glrg9m/qdtW0ipA8UVg5tISw9I4FVg4BVgwmrBqs09y3dfEUnxaxZQ7FbNu3BBqKClYjYI9sg6x3K1y8OhWOOOEu7WfREqbBqiBtUS89ES9ymTf3Ou9LB5qHxvoYdW3pdtxy0PgQE7JFdOrdHrQxxsKIQVay75ZG6lLA0yYCwahCwaoi7PfK+dIClsP9w0zHNfdlKpSc1PYTmLmDVYKJt9NAeq4ZNhT2Ve6Zzm/UjS3YT7Tu3pQmIheZuiT2yBU9kUymz3XWtvrl4z/uGe5vGAVg1uGiPvK2SIslL3vtOWTUsrbbsu9ZvCwjYI7to1SCdnG6oKYI01VaNJl4LB7zuoFMrIGDVIJyzR95VipC2DOfWOk1xVs3vDzqEPbKAVYMBzX3Nmhd3Xe1BbBp+knLDPzgkJqwwwzjYhVUDoO3w0qhZNeyrTZ0Nw3KMXEq6vkkcEobhoPV12CMD2qwaImaPvKkYH60bvge5VGx1kzYNXwvF9HuwagCEW9W5PUs0d+mAc189t90z15KxukGbw4YJsDZWYNUAOLYjRrk9e810CWJDXfSmaBBZk6z3rZMSVpiHcKAi+8GqIXYS1n40rBqIXtw1ZfFXgXop5MANya7bddKwdifUh+yhbRQQbhmpW9IMJj93Nij6M9ZNaYEHcky9RRJgqUTXsEcWsGowwRSWNINtEFTX940KcfuSw5fyGNoiYM1NpcUKmruAVUM4zX1llQJ2NIPJb6tcJykfbJvSAnflpLdt9UE85/J70NwBbdW5Qxpw9lwL/orpHk0VY9dUk8qOHNPtqD/GLaXW/ANo7rBqcBEHhh1u1mli1n1TWuC2nPS2o/xOPTPO5hHaRgFbTws9MuMuziyk7RE1tqkHDDvSvSkHZI99M9yF92CPDNh7+t6RvR4jazTVvU2Tksy+tAS4T0VYYRplnmvMSpu1YY8sYNXgItaNynl7ZGvAhqGkdl3u7vdU18AtNX6HVYOAVYOLIGkG2yCiy3WDkeKG/B3sUmlu4QIspZ0WsEeOG3SaJx3ZfQapfPlhj04W3DFU5lyTi7X9Nr5vhJOglPZkQXMXsGpwETtGG9LW6BaBPTMbQ19Sq22iIsFeuMtuwB4ZEPYdEsyLTZOx5i7hPu4DM1HiC/Fs0RDWesga3y7skQEbDyxgxZrJJ7FGaPasqCKvKqTUmzTaYcgASykjhOYeO0SkbXTFYG68S1rIWDeiue/J/u2qSmvIjmpbDeyRobk7iT2T1dI10t1Om0Z0uF0ywtoNGR/tWOEyCwi0jWrEtkEtb5c2z9420km2LRtjrimsgDvKO8Ng1SBgj+wiNsy1NByu0Tbj7ho7sXqNgrB2Qj65NStcZgFo7m5p7tukWcm2KVlmTYXxpQyx1uUDrF1lcyNYNUBzj6fmLi/l+dapNk317G+qML7UQ9iQp+o15Y0WsEcWsGo4iqNVwy6t7LthKlrcUXETk8onN9UCrDU+6XJtnxd++tkqySfv7e3ubG+urSJ+jGrb6Jaxlgb/RqB1U3rcvkqISkBYW2GJeZNPutw0sN2etIZ1uL+7iT4zWnvko0hYNSicG7RDH7huGchs96XpbktW898lsLtdNWhD4rtUkc+nw71NxFmE9sh2QLXfeZP6ymuHZnqL1tXEoH3VrCx0gKXWBrhYutw3sN2eYz4dbIGyyA4vPYqCVYPCrNlmaMfdM9CkIh/u7EgGWHsEKdSuyXd7R5/dOCgrYpr7jikLw3mhndKLu7+iv3awLf3nO5KR6jpB2rZl0oZkU+d82scmb1g1ELxl2xzpiEJfw4HaE9xRjHL2Q4eRB3zS5ZaB1r9Nyy3ABeyRj9xvG91j0M72jdyO6pk/22oJ7EboCypGQSsGW6J9l5Udyx3fBOyR3bdH3uBoA9oz0tewoVhu21IjrPAB1hajdHlgYLv9/hEYS8CqgbXfWUFuWkCUO0Z2cm8r3smmEmush+fkPb4ZzP1ub+vX+cFY67BqUFnkt5j623a1J7f78hHavszV99XcBoNIl9w2JJsG5tM2rBpir7krLMSLMtEtExGj/AK/Jz/hfvdCSQRYm4ztwtsGdNMtJ86yE7BqcFhz3+Gp22ya2Mq9pppsrKkMdjd8VLbDKF0yv9sHRubT/gqsGtzHgZmWhoW0ss6344SDJbfkn8avSula+ABrZZ9PulwxobkfOGBU6XTbKDT3PabGmDUTkf+Oal1yVYGwdsIHWGuMk3fNwHb71SM3zgsWsEc+ctSqYYMrb1s1IcrtqSbVUoLeaug/3aRpszRq1bBhaD5twqrhKL5WDSp5wyZjw8i2Zs3917ot9TzWwr5LMqpXaOkyElYNsCyEVQPVG7ZEGFeTUPY0N6kcCFXCkgmwFGWmxd/AXhQ195i72CeefkYBD9IP4EzhASwJzVce9N/StfT17n59hMyoL17+8Cb47z/+IpoLte/93qRVw64BnT/2OeGf/4sE/pV+AP/KX/S/T0s++5vKLf34Q+/t/K0y6i/Pf/fpv+C///XXxb6qfe9fbdPc11xwJnEZf0WDsP6Svf/PnBdVIqz//SlzP9/V70aWsEJwz38Jmkf0v8/CMnvkTeubeBzHP9EgrM+y9y8/wf/3/RNj9PZGAmHxxw/1R/ivHNtJBVgK410ehe4a0E01WZ/E1+X9eyT4Si59UgwwvzCvBl+1Bow//lQZ9ddQj/LHb6r/ova9fxdxsEfG9px3fPoRCcL6ZuD2vy//eDWB5h+JG/qbQJD7W04A+y4hlymMd7l0uWrCHvnQkUPOXcXnSPCV1NxWnS9fuAXC7xI39I3gal+lCOuLTIClGuB/jY09MsqEJEUaxzX3P3kDLMWE5z+JiPE/gmDlL6kVQyrAUpSwFtclbLVH3tr0x9bOAbySeWVha/Cn/rv/wh6/Sghzf1IEKzI0+9+/UvelKGH9+KSouR/uyWN3Re6aiyp8GwfY/7x4RY6G5r60IYqeT75raHILX/r8QnGxL8zf1t+CSsL6pmpDsiv0240vvObqPghrYRX8f3HW3L9z9xz8oTvR/ZsinGPWNScDx2+M0mUQG5JNA3bjWxT7T+OaEn6JBmH9rV2/+6ajBvu3Rs19Ikj9U1uBRLVG/ZeqCce6AbvxdQoD4LiK7n9Hg7C+CL09lkGzNQUNXGq/kQIBfNMVdk8GWJ85pcttPldXFbZZtk0/WGNEXNsavkWDsP7Q3eP/TUtb7neNotzfgqx0FzyN+8opXe4ZsGnZVT2WLGi7a0ztGhQjAGs0d+27vj9rWRB+fNLXt/9F11vxJ12N+ptqpLJjwG58h8IyNq6eo3G2avimQ+T/V2+3xj8kQSorYf1LuF7+rWrVsGHAbnyTwp9tX0Bzl4sBSKA6iq+6b/2zpq3lX7SVPT9kV981BVh/ckqXmwYSqw2Ka+7AXobNquGfT39Q4D/9Vg1Ki/s3XUWNryY0d1Zl819Ca6PFjbU7BjR3Ep1/D5o7m1XDF5JRqIq8MlYNX/Vkan9p3SL5mehK/2rakvAvp3S5b6BtlELnD9KIFVcJS7UN5sefwobE9LtmjvwWPHb8qrUh9itRR9O/mjp8vzNKl0E0d+p2cZJrbuAQCjarBskdMdQbsP/RnAv/+C+oOPef4orw/VPIrZE/SCKff/73Q0eApRZZ/1C3aiDX3CmuuY8+dzam+CasSEz/im6D/x+6AuZPWlxov5F+C59VG8apbTs3Ca65wXtElOMR1lc1fKYZxl+KwwgvYX356ghCRVif5K/zF+l7EfCb+pPz4ewa6A0g0PkDbSXcFQAARAkrQTT3lfBg1vlX9uCPDADxQ6Ba28FhWOyrXnObgK/28fUCQLQQRAoiOjpVkOn8Ae37NvH1AkC0sH2k7ehUEUbnX5BTru0oHNYDAIDD2DNwulYQe+S1VV+sbWzt4YQvAIgpVg6OtB2dGkbnP5qjjeGU+gBIZNWQoRlGSnEY6ZDXyzqFZPAbS9NdheNOMsSvX0ootnBSHZ0qNB2DGPMeLCEyx2oo0QyjqDiMfEi+OnYKueB3VpK/yhRhJTjuJDvNr8Sfp0Nz3zFwTSjuv5DXyxQM82yMcBFWouIWYRUC31myQrf0lOlvZOYaOcUPTKpatFCzxbYOvopvQiiEx7nEBZ9niqOoJENdruAWXx17wTNC+YsUqReRIG+LYmRdTghVm2Gao1O5df6POelKfPkqobqMpkiGkdaamKYc46vjcuBbyxGSiUd/HwliUiyqH+QQGgv31TDp/BCwqObu4iVOW2JaEDqjSu0IHkAWCbNqjz/ASnKKe+s8fLFnQOeHbx+V+ly0Q3PP6qwzGEDgOLZMSIpF/gArwyldbvLwxbZhzT3WfKWs5uSEFYlpGM09UXKPsDL8mrvHr/RlqSPrSsKA5r5h4JrgKyphNWNFYloJk5jm3OOrwOtChjKrzrMHWKpZZ0kY0NxXDVwTfKW+IstU57iSNE/jLRtBkV8LzLIze448sl4oXa4eGdDcmdtGD+K+IyetrXxlTTNYwUG+ClwFLVLKZMTdtT5hcMrBttFdAzr/b71/NeZ8pbyIFu1oBstEuKUhTM6rELH45GtZ9rSWVXO31aqBSe6PB4pWtI3qbAbz3CSsJDcbe9zVVD/OLXDS+G7ENPd9GDSo775IC8eawTLHbiLN3aSSp9cLlqftJcZE+VOZZ+k446xhLbju9SnoSqTs0Nyz2jT3RNlRwspy63MZ5uzZ71VR/TYWSpd/8Bz5893ANV8OsfsDbGWPVYO+ZrC8o3wVsKzgke4iJq2n5hlKPhkDh7j9Y+Ca//3zJ7jKwI4Y881gTrY0BK9uKJhQlJmflm8snuWULv/mIY+/tF/z+1+fwFR2WTVUHNhp50JfQ4qWEClNeAoMkfVi6fIbD2F9XnzoNjl+fAZN0b2Rjlk1pJ3lq2B9DTnirLrMXOUsMUqXn/5j4asfn3RfE9mgdVYN2prBSu4SVqC1oUhchSzzBliqkfVCXe/PqGjuf4OnDFTnWBO1XDR9kcPrdCXiAI6M4CspjoB3YavHXwG44OtfofFZu+b+HTxFVp0j0twreprB3FXcA5YJk9RZtcdbMshz2iP/E6D4Rj2f/mEJ6pATUpywEvYwF8Zze7IBE9NkLusucmnWB5lmeT+WvChpzvOavi9ngn+p5xOPzv8VRAUAEccfP/QzQRDN/dvXCfyDnBAAgIByEnXDwOcA1/zy4S9+ICcEAOA52vm8HJ+MX/PPz58NjBMAAAAAAAAAAAAAXENVEXaMoqrlIhaA8R5ZH5uJ1y9J1w0TGEmJ/o6UQtNJ7NAeqqFDM4ye4jCaAa5RH7qP/jK+Gsh/dJXxsTXmjLep+Ll1oWZDQuTlJkLtMEvKbb5IgK2e0T9RQ4tkFLWR4jBqGm7VBoyW3GhD/qPncWGdYNiDeePtKj6OqqINiSf0242XJHdfZMFWzyvyUPFVbJAMo6E4imGAazRPooD64ptsyX9ym2sxecbcAHig9rl9VRuSgtBvN16Q3K5ZBF2pL58jGg2rrTiMngZqtgNLFogu/ScTPLgBV2TdUbUhyRDPpyTj2Y8V5ITqYceASMJSHEabnxMtwZI7HdAnmwSE1eSKrJuqvhxJA3bjKVnHigz4SnROGJe44BiwJ6aqa/mgSwF1Ga27OIwcMSw9A7YAS3UVGdUVbUjKCf124z7XDHgOB3JC9ZexKWzQ3EfLNfeuBlVfh47W59ICu3yE1eKKrIeq1t/kFCCp8xd1WmU6rbmPeDVgaxLTOmtgo624sGyOtjlYRTUsHM7XOYeM0mUQzb1c9GRR9PJ0On9W5wGgLqPB9y7q1Ny73C0No5odNY5lI+lxZNU9tgCrPmIU9Ni9+wt0On9Kq1emw2idcCYowppmsKYdAZao8ZYJqwOOcm+XbVFrckqXOV66qvgxj6zOnyhJH8MWL3Tt0NyHzImpaqGLKsBST8EXq4Y1lqWnwxYGdTi/Fu9Y/4kgRdnmhALqhJZU53QkSksT044lARZFi0CHJ5DscCXsi76cPqd0mSvkC3zIF/z89bPLrpkv+Perp4IMNl+Iu4iloTpnQ2JqyW2SVNwWCs0dlsCtxRVgqdJ3VwACbaP620a5A6CeHYkvzX7GAc+n15nekkUBVt2KfayAO9CwI0bHLG7ylkIJAyxl7lyojitELEOu59dhjKzrmMExg4YdMTqU6BpvGtaxqMqxcJrWebLqOtde0y6ndFmtsfqS1apS16zNHXNNp/2cgFWDsLYZrGXH/m6yHY1NnVYNqoTVYYys+0b3ug9klsbRXPki4Hgpo30HNfc4WDUox28dmxrfFnJLl2fpqTFl01VOq4Y6M1/5vXVBijttxWynLaC5m24b5W0G69gUYFGYcnV1WjUoFlk7nJF106j7WUvuhhqKS1lfwKrBdFmZdQN2/cQKnY5uM+H8V7Y24in3ymdXixOYNqd02TnR76TYUVn+6lp34QvYI1tqj9y3KsCiyFSGDGTY4yGsLmfJZ7F0ye2H7fde9JVWhiF6Obg197oVQceANTNo29Wqu4hC21x3OeDpBxkwSpcEe6BCx7lB5lNXWRnpwx6Z00jdtFXDwA47CtKJVKePWOoskXiXlbvbzKl36Hurq8VHzRPUCZ2wauBsBlPuIiAvygz5+hqGXK2xfRYaZNXcWyf6NfeW2iMJSuAtWDUYrfdzNoMpJ2DDqm3bzec/d4Wb7bMsKT3Wks9iku2eWKm5L3yf+lq3lwjYI9t3bk/XugCLQgzukct1XZaVrc4aWQ+414XQzNNXXBnaRspAAlYNwpYN2PUT6wIsgs2E8976Dlu5t8MRYLFaNdRO9LeNBpEnSfrSmgL2yAY1d8Zze/on9tkBdHhWd07NXVIJrPNG1i2jmnuHuG00DIV3YdXgslVDi6+lgSHAIjkesUZt1VBlqM70mSPrhtFDKJtS11ySlPSQEzpg1cDWDKa+/bVlYWl27lyt85V7mxwb4zucDb09Zr7yY54ASt+AZpt+THPCqFs1KK+yHAEWyR63FjETdhjG3GeOrAdGrRqGcjp/j8aMoAvNPYL2yOo95S0blcO5BNPlK/c2GJazyGnuSlYN4WqbwyraRo3ZI7PZF/esDLBIbE/6xIX8Gv2Y+9zEbdaqoS13zQZRZ2QjloQ1UANRi1JXcRjzvrvaQBU8SkGtrzywgV90Ue1Jf9zS6kmV7mt5J6yB2oOocb7bS1GXuma/uvShBAPM7AEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABAIxLJVDqdzmQy2Wwul8tmn/8rnU4mE3gyAABYw1OpdDZXKJbK5crxLCqVcqlULOSzKTAXAABmQ6pswSsfB0Ol5BWy6SQeW6SQLfKjUMjnspm0kRUvpzBu0nc9RfYwXx9nJq0lhEiHH2GeKa7KFUuV4/AoFbIgreigdKwPlVIhl9H78qRUxpulHEme5YEW89lMipO3CuFH5TF8jdliWek55TPID6MRZFeONeP55Unre3k8laHmrRnJ8oUgzURbJcOPTYhktlAmeEjlQhrT3X2kj01A28uTURpmkXJlKHMvBGUvR09aMsPOUF4/U6RbUsv5FGa848gdG0IpqyHMUmSJki25aQi9hjj1kVnQyJL+RLpATfNeBnPeaRSPjaGST1hOx2XCAWa1PVbS6FVi2GUqis+XeVZKzHpo7pKEwPzuJFWziZRR8dqG1KdgKpFOF5197QDGKX1sFl7K6vAx7erKUCmkjA07R6FceayPpwT93VFkDBPWcSUnLC4oZB2uxnppQzGq8nUTWX52L6A1y0nkj42jmLA33S04XY0tZUwsaBXF7zORK2tZKZEXugjPPGEdl5gWOwKZ23O8Gqvcq5/TXlrNlLW9d+hxcA6JsgWEdVxO2XpvZeF4NVY14y5qjkpTOlfQClocXEPq2ApU0pZmu5Wk89VYT+kWylp1v2RB88PJgQKguUsRQ8q+lgbSMqHBaqxKHJHU2gqSq0RIQAWEHTtbmbLCpJ0dsZkorAx5ncOWbrZNGtFTS2AsgbbRY/M7/NN25Qxmq7FeQt+wZb/ITMXMswFjOYRkxRrCopYTiKi4GI1qrCxjebrCuYS5WB+MJWDVcGx2Gwzdzr1SRKqxcoylzaohXXIx/gR0I2sTYXk2unxVRESqsVJxREpTXTVnNtL3qqACAasGkzZKZAkGUV9Dxs31IKtHczde+imACtxA2SrConOfStGt2OnIVGPzllo1JCzYbYFtOtDcTYZYnm2vshXV2KyVVg3JUuQEVEBEu22UOsTKWNHDZN0OqNCzUodVQ8qOR4NSoYA9sql1jpQeihGqxoadlWl+zS9jS5CfBx1Aczf01uSsi/qybva68Vs1ZCLaVQPEQHOnCsxplblKIkI7oELGP+xWDZlIlnwAEWmrBuplrmDfkEpu9rpxWzVY1beMSqFA26iJ/Tkp+0qXFlVjM8zNIWHoPW1XkboM3V3AHll/t7tnH4dm3Ex8mO2RU5Y11SDEErBH1r/KZSzsgrapGpu2xarBOr5CiGU5EhX7CEvZyI++48mLVjXWs8SqIVG27+1DiAXNXbdilLdx3bVqbqY5KSXrcniPQiE0d92KEYe8nXT9sNpjuU7YFGdJNW/jy4deLAF7ZL2to0Wzqo8LO6AC6+JZxkOGMlbyFdrdBeyRte6ESVupbOTdzLoZNfdUxU7CguwuYNWgU+IuWbnsem6uCR5bQp+g+p4qlXK5VK7YZiYECEvskb2leH59zBFW1sreMNuqsQFzQplhZ7Ql7mUvl0knk4kxkslUJl8sVZATClg1hK2iJJKZosKbU7LPxKUUtWpsxrBVg+q6UvGyKT/SVXvzUCcUkbNqCNpDmSoaeWPydh6ZKDE/K8UZvESvFZ05LptVg6IWUcou+D6SubLhkjAg7LFqyPL3dpes8EUmLXbT+QwnUpmcV9GU4xa51DGlhLC4TGVKZMvoHY0imHe25vQLRkULdrNo8BlOpPNlHSIWlz2ySkeDl+Y+4hDHUYjo2COHsoYq6G5ryFjazMrgM5zIeOwMnGQKRRWERi/NX3yBiCWiY9XgaaiNSa9wCb62soLuamwA8TrtMTMwl+Ze0FHBy5j1awSEFVYNeQ0SeN5CRwS1vgYu8TrPy8BMC5p0a285rSfcxu4cO8F/CHlKa/oVKqAL2WlYFlZWY+XPb/B4FrQCYxzsJTW15EF1j45VQ0pDV1RGRykundN4+nOZjbUzjNb5TFYNWW1ZeQGtoyLmVg1lDTtSZP2wUuEyrqy+MmGK8Wy/LJ9Qw7OgySruBX37C4rgBhERq4aihjYD2d2nXrgoLqMvTWCtxhbZ2iMzLN9dTmPVI2fMrxEQVlg15DQQVkkDK3ihpd+8rdXYZJmrr4Fl2JIBllyVVvJi6GuIjD1yWkNKqOPdTIfO04rWVmOzXLsJSxzDzmk9rDIHhxkRZ6uGsNKz1AqX4X81vfDNnAqrbpX3bD/JMCJrpIgsJytJb+WU27NYwW5CER+rBtX3Re5tCXeldPipo9BNyF2NzfM0j6Q5hLG85o1RHhqxRIytGooazKk8/gKCJ9NrkLK2GsvU7cYxbLkAK6fbHg2EZaOEVeLvqCvqejvTEgt2SddZPgULj5MPIDdxFJGzujVwOfsOEJaFSPKH5lLraYo98vek2DRnbzW2wEJYHMMu6aYPOYEPhCWiYdWQ5K/RSFVosjKvY0HXluwKd+Ehy9EowOAwIbeLMK/fTB+27iJ+Vg2SAVaBfRktyj0Az95qbJqDsDiGXdTfY5AHYYnYWjUUNLwrKfaXMiUX/8m2AmmoxkoJNXn9w5ZqMsgaOBAShBUNq4Ys/6visbc0FCUTKem+Bv5qrFSze16/w0TOQBNnGhqWgFUDX30mw84IKVlCTVm7A0pKWc5p9/tnGSYIC5o7yWKXkirPlNlfyaL0q5yxtxrLwAQM9sgZE7tkUiAsEVerBo+dr6QEi5JkL3ZKT7VKww4oqW6BrPYFzTNhTZXCQV8irlYNYQy1K9rctLOyMktYCbiorUxVEua3bNIXkZMVE7FOCnsJY2vVEDgnkj5kKcd9I5OvYthp7tlajZUjrJRuh4msEWeqNNwaREytGoIGygnpk3dlXpS8PBWUdbzG/NVYydglqduqoajRLVtNOIMfloiCPXKQrzGRzBTkD53LcEf8H2P9kg5lI6UhD2IwxUjRU2DFyIFbGTiOxlVzr3hLUSpVNB+l5SnkWp6OdsKMhkBThl2WXCRL/okZM+bqWXi6x1Vz54bM4RMZlaiiqKPnuqCBuNP0aQ+9VYOZjFBquwXOqrcOyYp9hJVnt8jJq03KvH3VWCHdQV7UPOxExUy1zjPQrAoIC9pGuSGjaaudLZjTkLLyH1YraS9T0GzVYEr8LpsJ7ABh2h6ZG2n2ODGvKG+U7KrGckYR9MMumknNzDR/AcK8PTIzsuz60EzJKaMhQ8nq2J5EH0XQWzUYinTSx0ZqkwAxyrbxVYG/YyCv/DKnrDysliOKILdqSFXM7JDJajxTDLDKHpkVUu+Ip7hupjSs+BoOq+WIIsi7XbOGJKw82rCguTN0NCT5byKnHpmErx4lNRxWKyVIljQPu2CoHapkYsM1IMzbI7Miw19/8ylChp6WBSutGhj07IwNIRtFd0HCgMcpIGywR+ZETkOhM0fQclCy8bBaDjLIUedRUhJW2ozmjiKhiII9sm18FTI88u3yCpsvhG8VK2ooPyTpm0jIrRqyhop1pq4LCNP2yMc2dbgTnSrosWdrGqwapATJJXdC3u1aMKS5m7ouIAxbNVgWX4WN9f1joyJ3kpLUkZDkya2o6R0mSoZ29Jm6LiAMWzUc29QwGv5NzNI8h6yFVg1SgmRRr1VD8tiM9i2luWMnoYBVw9zUJKMlRiwTxSZhs9e8hiYgKUEyq3fYGUPadxqHEgpYNRCinNJTNcgSFcOK/MFP3oJjYciHnTPkU2zquoAwbY/MAi+hp49s3juYYdZjtVg1ZMknJb3ff9FQv3kR7n0CVg1k6WBOV4iYoWLukBVvHfbIDD3kKXLzRUP95okS2kYFrBqIUErpuoES3cxMsVs1JITxMwlz1HtBpTSIjKEts2gbFbBq8AuvEtpS2gzdC52BVYPEsNOaDLOtOGoaoEbKAs29mNIX6JcIJ3vOOntkhnP3yB0msoaIIw8JS8CqgSIbzOhse80QiuIF66wa6Ccl/bBNebzAz13AqsE0XYWuYZUoRVkvEvbIWc0OE0UzmjvskQWsGtRbGTKa2/QzlI8iVKKiw6ohQT8p6YdtqFiHU+qhuatK7YW07o3bHu3SHyYC0mHVwHAkoUc9bKle/BSOJAQMWzWUcgbOmUvTlvHSvCtDTsekzJPTS5Y8NaM4krCEfTkCVg3HWs+ZUK4YeMTTPWuZ5l4iD15kisgp8iWS4CAImRtBRihg1UDpMxRaJk8TyzV51mpsaO+4FLm1DMOw02ZelhwyQmjuSkjpfwk96mizaJdVA31GyDBsmZjeM5MR4sxn65CoOGbVp5RlpamjiZJdVg0MMg39sHNG+jdTqBEKWDUYzgkLxOt0mvOV1mCPnKbPCOmtGgw1nKNGKGDVoNjUkNK9aKboV+GUTVYNDB2ZDN2uRRPUIdVLgRqhgFUDYU7oUS/TScZ3WoNVQ5Lh8KwsecxmhrCyyAgF7JEV4eltaQjQy1PhI10NmnueIS9ncJigN51nssLCkc8iEvbIXtGbQrGi70R6hXNP08uQKfMt/R57BMpyxEKJ/iM9A1XCjCFHG8C85u7XZVPQekSOHZu2w82kBH/baJ7hlFCOYZcMEJaJawLCCqsGj86ixnP/6Iwy48qQ5Pc1KxgYdkl/p3sWx+WI2LaNFujYQ+UUcDuMnQOzCr9Vg8fRvMsx7JL96gFOfLYUZDtbJfvls+4f9ZNm49cifxDhmRh2SXu4kz/G6RMitlYNKcJ2rqL7h79m2Mab48+QM7oWNOWvLqvbkKSCngYRCXtk/+YUSZMa6bciawtfBaQVdqsGj0WAS3J0u3qavT2kWhrQ0xAVzb1IpxLI7y5NlK0hrKIVmnueh2wzHN2WUuqjQhOnXAk7CXYQkWgbzZNq4EWXWxpCaLM53hJqlim+Zel2Lepc2mQr2DgtJypWDRnSHE1u4UxV7CGsYHfgsSZBGa5slmXYchFPQespdhUEWCIiVg1JwlN1Zas/RXv4Klg/dILVqiFdYaJamWFnmMJjSblTsuEGCpaIiD1ymbhsV3C5pSEw5bJaNWQqXD0lPMOWrChLcUiyfIwSoYizPXKRWFaSyQlLVhFWVmc1ltAgqGTKYSJzrG3nqSRf4fjU6GjuOeoDpNMOtzQEXvn5rBoSBcYGsgKLWC17TlNRG1/BV0ZExqohTe21HDrST1TsIqyiSXvkTIlz13aJZdjSu0DDNo+mysfHx2hyj7dVQ5L6NIuycOWYH/kbYPAZfp36RVbpLckzbOkmukq4aDxbMXieEyCssEcu0WspaVcOfpUXaNMsjYvJfIX3VMg0U7+lp8NUO1Hk3h4KCPvtkQv0tbu8K8eSydfFGHyGRUqFroKpNFmm4ES+7Td4jJUpmz3hFxD2WjWoRfolDX3Lx2a3P5OL16mcp2HLdpFpsqfZt26mPO5OYMCA5k4cTRQ1HKhq0SbCECFiiXBlSKSyeU/PBsgyE58oeS96y1+XVFGDXxAgnLVqUGw3yLlxKpl8VCGjuecz08jmcvl8oVTR5jrI5zCh1kiXXzz6TJH32wSE2/bIygtniF2+yYqFhOW51ZkfuGyfYesQVyz0VorpOddJpPNlHVtDAeGGPXKeZeFMOtvSEOwdz7nGsNyuzuqtv2Uvl05+eO6JZDrvlXX5MQJuaO4ZFjrJubmJMDDhFh0jWGbNXX6n/FSgVSp5xUIhXygUi16prG3bAiCcsUdOsvCJ525LQyDhxq5CQdBmJk6HiaKdXyRO9hIRs2pIsGyaCbqtNWvpa57VEU9oFrB4HSYs/SbLcMES8bBqUIyAss62NATJIzJu1TR5rRrs3A+Ko55FnOyRldVlzzVf5FA8btW4g7fp5jkzqoKDkTIgImPVoLjPL1BOaGVLQxAS8NxMejxOyTrtYj8dIKJhj6yetGUcFmqX8a1NmWyIpIfLYcLa9B6Cu4iRVYNipF90tqVhudacclOkSfEejWWd7O6hY1TEyKpB8TUM0CFdspiwMm5MzVB+UjJWDQlnfa7BV9aDZWertM6UcbWlYfmDKThkK8Fuj2xr7bQEvoqh5q6wbhZcbWlYPvqSk3xF6vdvfS0CfCUiaNUQZGdrnmm7SN5mvlqo19pS3KxkbFjQ7BQl0TAaU81d4S1MO3PUc0i6TTuoX0n6/SccPQ63BL4S8bNqUGxhLlCP9nlbrBTKxH0Ndohv5ZQdCxrFIVzUKCIfjKbmnuVUJhbmhBmNXTVF4viw6GYNrKih8dKO4BP9oiKiVg0pVkvQBZ+eKGk0ui0Qb+ooOxlDcFo12KVM4pBnEU+rBtU2yTwpCXo6fVgXDd4GzV1iTsqIhiktwoTRUgQg3LFq8Hj3XJQMFqyUQ8Sixe1GZZlnkeHX3G2g8zJOnIi35q6i2aS0kysdw5TstUcuJGzw+58rYxllLA/lQUeQ4AtastSJS+pYS3aipATPjy4Ma+6VrG0LmkWMBfkqypp7UFtQ6Si/RNjSoLkcsYAhzWruxaS+BU1SDTLGWCXY9Ym4t40Kla0oc6wEMnoDLElD44yNVg2ljHVFZHsYq4DuKxFpq4Yie606RyXiqwRYkq2vOfvaRis5+SkpU0SWT8INMFYZ1UERcXtk/rO4PCrROqX79LP53YfmOo0KSbv8/hfFc7r3h1fyCK8ErBpUd+f4qWQyIy1qJ/P5JTJTjUZe2toFze+VKTih7AHCHXvkSpJ/U2uW5LNUzz6R4piyVafDFBXbixJaO980p84lZINx0Nw95tZL/9Aofaw9wJLk24Q1mnulkLJ7QfO/pKZyajmLbFDEoW20wN0Y4NvNVDJwuFyB0B5Hv+ZeziftLiLPjeryFdAVYGRnq/RimSWY78qb7/OEZ9pptkeuFDMJ24vICxa6IugKMLGztUCUE8oQayVpYF/48bw+b53lr4qXJRKTZdwxSA4hTXM+rxLoSsAemXbD79RV8kbcjTJ0B5Xp29tb8fJ0jdtJ3a0kE6tFiUvYwzZnd8G9s1V+nmZUP0Y9wJLsIysZdKgrFzJJwwtamSx6STMkhh6CK1g1CI6DYgqq5bqCGW/DOTOW36qhUvZyqYRjC9qy9S5PWjEs5bFpMH5WDRk9TpKT0z59bCTAko0Pk7qtGirlYi6dSjhXRA7yhmZLNMl0pZQDW4kYto0eJzWZdaeVlF9JixOSZs+0rsMUK89RVSGfTbO1a+uxR14W52aLqpxVLmbR0i4iYY9cYd7ZKjtTKxMrddbY+XJlqr4GosPJKs8UVS6XSiWvWMhleYIqA/bIy9+idL4kL+tlU9CtopISSkDDJaYulNAwTNLBkz4GnjvjewBcQ0lmcsVw6WGlVMxlkiArAADMIJnKFrxSubIsU36hqhSyQAAALEgMkql0JpcvFIrFoueVXuB5XrFYyOdz2Uw6hagKAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAiDyqtXq93hjj+T9qVTwRAABsQ63ebHd6/cFodPIBo+Gg3+20GjU8IgAALKCqRqvbH07x1AyeiavbqiPeAtx5sQfDQUAMGwbH2Qo8TLrh1geM6Pe67QZPblZrdgfLqGoSw34bpAW4gWaIF9tgAlELMwHf0FYmyRN2kHPFC1nJDGTQbYKzAPvRCfFOGxxmV2IOdk1cVIYrOnUqtmr1VciTbBwAwIUQb3jP3CjrMhOwr3rVwYkudAmootrqj1TH0W9iRgA2ozrSmGJpodWJiMFAGiqNnmK+Xe8OacI9UBZgMcKELg0nhLaJEljNxFVlMWopLDvNPt1A+g1MC8BWhNCVR8ZE2apk8KA489onetGXJdgWce7ahfwOWIquC5q7LHO01C7b00xYJyMpJatJL7UNEWQBwnXNvSscamkYo6N23eGJdsYKTxSNPstIupgagHBbc2+ZGqR0pKNW1qydGEBIxqqxdV70kRYC9qER4hWuOzBGyiS2aYKwwhUKWoxB4BD7DAHr0HZAc5eXaNSG3DFBWCeD4GOu9VlHAsYCrENPYxum0L8/pq6990sdgYW3JnebGBgLsE3CGmhTsHW3NIzR1CTvkaJuTQA4hI4FWIUw9bem9XsdaXvz64b4KmCpoGfPUABAWKdnj+putTQoF+dbpggrSKWwqqlHDPt0AOGmVYOh9EBtYvbtt2qQGnVVl76GpBAQsGrQ0dKgPN8GxghrqYpVHdhXAgAAYZOg3XaspUF1+3NtZI6wOtbwlfIGcgAQ8bFqaGmquNHHdmq9WBbtcWxjmgDCPXtkIyutemdByxmrhuAPW+/IoGIBAvbIQpPu3XHHqiFoca5p9+5GALBBITKxe78+MthINDRJWB2LtDXI7oCAVYPQszdm4KLmvpBne5YJagAgYNVAlftIKzBNk3y1oBOrabl/BACIeNojV4caN+ZZYtWwNKqpDu0S1ADASk27744vMo1k3LeTsEzwaAszBRCOae4dxzYRqs626tBKwpJ6KKNBr9tutZrNVrsT7gh7uCUDwk2rhpaDLQ0qs61+YqWGFTrAGvXajdqHdL7W6I5g2QCISLeN6tfc69o2Eiu32A8HizAc0lUJwwZYg1aNwAgehAUI16wahIMtDSojJ2yprTZ6VL1PHaqTWVujE/utZgFASHb09FxsaVApytOeftYYkihv4YS1hceyNkYgLEDAqsGqlgb5MiF1S23Ynv2GOot3yWqwSAkBG1CzuBWHcH9v04qW2hZFWNijzOOGqBICAlYNNrU0yAeH5KefhbOw6qs/lTrdLYKwAAHNXZdTQteOltqWuubeIhXK63DEAgTskYV5X2SCvbv0LbUNdQmrRxpXBpcJsTUHEG5p7i0bO/BHfLsgGU4/qyvv2A5ViGjR+ecYOi4JAByxRw6W+nSDxiw1K04/qyl3ajaIlbuBvfveAUDJqqFmX+g3qtX42JZB3msoh0cdYuVuCD8sQETSqmFgYTGgGzhmabGK/n1tVj592n7ZGtqwAAF7ZKGnpeF5QgYVmjpWtNR2VR93yF7apTRTHwQENHdAwKpBMbrpBp/BPSvkvYFqC1XY3eA9SE+AgD2yHeMaZzwDroSWoaW2rpxkht5dOYTxHhAdtC09mW4QPM3rc1W5GE4/6yj3SUjsVhq0YccOiNhZNfStq12+xjU9rgCRvqU2hAA1qBJ2/496TWSGQBQwtNIeOaBLQieUjt0031LbURfFBidyGPXbDZAWIOKjuTdta2l4E446THvh6OW9BkHIJktY46S+16qDtAARD3vkmm3d951wqk7X9OlntSGBiK/qEDbstZs1sBYgYNUg9O7H/sUSLSYNjtqqoUaRYtJYGg77nQaEeEDAqkFj2NcOGSWGrXISt9Q2hxSfR+fBOhp0W9jPDDiFMBbAbctaGn7zT4Mnp62SynuhTqAYVHUdlDgEaQECVg1CQ2tYO/RNNNg092Z9ERrNzoBsAyD5ya7PkVYT6SEgombVULWrcPme4AUOhVqm/ORPCM/LGHBc8bnnAYEWIGDVwDemdvjcrWPMnzkUeTS1HNQ4+wV3wFmAiIzm3rUrS51U0IcsZcKhIb5qkK0xodHHHh5ARERzb9nFoS2JLGnAdfoZpQpeJz0oLPwengamBSAiYNXQsKql4UOLQtDkbVgzceZ0ODOYGmWdRC41bKGtFBCwaiDdv9eSypLqPC21dPFNW+th2DCkAQSsGnRQ6Ef67HDshuzr56t+nbhQwjwSABC22iN3rNqL3ZILFNs8Vg1EcU3bwGmN82M95IWAgFUDTfQwkNShuzwttTR0VWVYZlSCLBQMAQF7ZBKWaErq432WllrdQnfTknolAIh4a+59ufaEBoPhRFdjcBW2Y7NvRQcrAIh4WzW0JNPTOsNJsANNbDXqNFgjYyWAsQDhpj1y26KWhoG8FheYHMLIe2rhVYPXxYxxVyMAaEV9ZNeb25Fd94M37LesC2JeNh6H79TUtc9xBB0LEA7aI49q9tQsBwqhYsdOq4ZhN+TzrerKWIeoFQLCPXvkgUVdrA0Fwalnq1XDKCRl1XWlrH3ME0DAqkE+Ceur3MnAXquGUctOxsI2HUDAHlk+SmqoxENBXQi1ae7yrZp1TZw6QlIICFg1CMmWhr5a01TdZquGcBXDmiYdq42pAgjYI0uGew01iTxgZ1HbTvO+qWemp4F0iF2FgHDLHrlvzWD6itzbttaqQaKNoNpGMxYgYNWg36pB8eCbJnX1wJA9cuhwpq6DWbuYK4CAPbJMRNNTleP6Vlo1KOyBavFz6wA5ISBg1SATIdVVCSbY5GuZI6zQ+/eqLXbxHXVCQDhl1WDJJsK54UfwLoRg5YOuQcIK36NbbQ5GELEAAXtkTZp7WzXSC9E2VbdZc5emh3p7gN5RINISlj2ae2C66RH4GTeJ5T3zKtYvzuqwcVYH0wUwjZo9tkgEh94MSCdfGM29112CXm+gSzKqt/sjlAkBAasGYUNLQ4+iRaNHK++NggRsjb62DKzW7A1AWICIs1XD0JJ+sDqFINc30lLb0pATvq8Arf4QhAUI2CMLkzuEeiQUE6Qzk0Hea59o9fKpNtqEpAXCAkyjaos9cuCBLExMO5QKEcvpZ0PtKXi13urS9DtAdAdMo25LG05gqulVF6BNeTcNjr1/LTN9utVGRz3Ugl8DIByyaqhZcZbraLgApNuMWE4/q5kz0K/WFfND9GEBwh2rhoEl7avaBJn+CUNLbZgcnKGN5EXUkk4PcRIFINyxauhasqHxRJNJOZO8NzAe0dRavRE8RwEXUbPDqkHb4S9hAkYmeU+FsOrtgGgsddAawMEPELBqYFfSTrR5lPO01CqlhF3CaLg5wME5gIiwVUPVit4KOtSNnH6mdGptn1T96qCrARCwahD2nrgealLztNQ2FSg1OLHXOQJbuMsApjG0YX015OvZNnL6WUeBsGrUKWqo2uwIEhYg3NHcmzbsDtLY18Ak7w0UlLEGNWE1dG5tBAChz6qBzx/XzNl/S4UnntPP6ioDbFHrjaHOiUWfOyBg1WCkpSHIHfGcftZVCWk61BFWKMJC2ygg3NHcexYUKrX2NbC01NaVqnI9anKpn1iy0QEAHLFqqI3sNE3nOf0sVDTZkhf7GA62RkYICIfskevmNzOe6DxTgUVzD3ezdXnC6tLzJzJCQDhk1dBqEKBm01Glixs12gyae1dxJ8yAuMu3iYwQENG0auBKwvq2HktD31Jb6yu2XVAfcFQbIiMERDTtkWnqclVbWhqWBg3k8l419FnyLaUdTC1aAoVTA2Becx+ZdnQxs4kwSCoXRt5r15ag3miHN3SZpYhwT6uzJCtsDrGPEBBRtUfmEY3aJ0ZRp5F3RstAFf+F61gbtesLLLEGsMICoqu585TlaiOzhNW0bT/2kpwubIvtaNBp1GYCrZqE6SjOywGES22jNKgZ90UOLD71TfOVX74qM6jRsN/tdDpvxn7dXl/qAB30NADCJXtklr0wDdOk0LXMoWvZ2Hr2PSgAEBZaNbC0EQxMk0LfNsebJTGNqTwV3siAcMsemSMDaxknhfkT0fjYejaNCsd7AcIpe2QOjdt81rXAMqdreGD+VbmGlT48ABBJzX1qEpqvwy3Qkk1nqx07GueguAPCRXtkhoXadEvDwlzH9ODm5ao9JIRAXFEfGS019Szgq7n92w1LibRt245LABAW2iPTz8KGDXw1dzK2LK1e1lEhBATskU/0WzUMrCCsgbAo9XrniJqwR1uDgAWIWFo1fGjdDhHCDJrhMCAIH8wWMBsW7aZqYqIAIpZWDQPJizc4Tb7qFmrubYvOyIbgDsTVqqHLfiKNBGE1rDp4LIDI3bLprFkAEJG1amjKkWWDtR+2bddBPgGKcgPwFSBgj6xVve1zFtVb6rt6DWru/ao9kTHyQUDE16qhKpVxhS9SNdUbCIb28pW+6u6ogUkCwB45nHDcY97TPbTLqqFXtWZL1QD9DICIsVVDR0ohqjNXE3w3GbesPHfsnfD7tlAnAIjIWzWE6RmQ2RYSriehYZFVQ1DNqMqezo8gXwEC9sih6aDOnuw2rbFHHgbXjKrM314PR04AlklYujX3QVUiY+vxu1C0bTFx6VZtCZCHCK8A21A7MdVe1Kfw1xNk9c+eHZr7IGxJrsG14ozaUK8AEXurhrbEhbsaNkkObNDchzIk0eYIBEddZIOAgFXDL3E7TEuD7OGdPcXTtLQ7sXbkYppal34koCtAwKrhnRc6Gs6WCkXGo7rhllqVmKbeHZHGeaArwFLN3ZA9cpiWA+nT0dtqXi5arRoGiiRR61B9k/0WtCtAwKrhQ7TU03F4Z0ut+amhMbgi2P1SbRKEWYMO+toBaO7TtNA40RBghWScjpmW2lG/06QKaarN3lBpJGArQKBtdKYDNFQi2hF6CKuvWd4bjQb9bqtBLBdV6+2+DGkNey0IV4D9KWFDM6qvkUDYv5CbvKFGNhNdsD6Her3GRhDVerPTHwbND0fD5xivDt0KAACTa1Gz3ek989ZoEVV12+AqAACsQbVWbzRb7U6n031Gr/fyv51Ou9VsgKkAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAYBKndw8Pt3gMABCjSX96fn566ujgH3/+fPC7pzOJW3p5EGentnwpZ9aMBQAocHs/heuJH569//PdzdXZ3A+5uHl4+vnz59Pj/c25388vXz7has7Fl02omw+DmP38i6lBPwdM0596MfERt9cXM1d8+Pnzzv+enh5vL0PM+LPr+5cH8fPp4fZi0e9dvYzkdMntvgx1wWe83OXN4rE8Pr2O5dKPzGa+eQSZgBPBxUdMztzzDz95uvdlI3F+/+HvfX7p+uUHjzMT9HL8B2dLRni/ZBBXz/96/2EqPk1/6tXHW3y8nr3E7fR0fv/1h/OAz/L87mniKg+X8yOf8e9dBbjdmaG+E+rih3d+OzmWx9lrnc5884+YDYD1eFhIWE9TP/SbPjdTv/M0+0tX/n/8EIiw7qZHeDVNe08f46OXqfh0NsuME5gK6+6mCWtqNl8GepTX01eZG7K8juc+0O3ez3k+tz/nk97zWKa/uZl4DoQFuBph3d9O4GoqwnoapwsPj09zpu7tW+Bze3Nz95oP/bzxJ6zpEOs1RggUYb2O8O7h9fMvZmb/3XT8MktYj6+3d//owyW302Mes8bD1cXF5TjgeToL8CTfYrLnvPXm9u1B3C3m4LN5t/s4fuaPjwt47TVIm/PDX4vI5FimU+8xYd1NfvPXmA2AE4Q1N+U5n1h3z8aL9tOp39R4un6be+c3vsnOlW98dh+csH5R1On4cg8yhPX7Vy4eZ0jvZmps5xO0e7UwVprmiNu3Z3l240/drz98mh+vjm/38rf2NvfXfmW55/N/ePd7LE8+9zAmrDNMACBqhHX6ISK69omSHibe+/OXD3w6951dH0OstwArEGFdfsy7LiQI6/4jX9wuIqzbyd+/CRRije/maWJgF08L+eQlWHxYfrv3vuLf2w8e5lDiOJN/upxO7S9AWECcCGs8de9n3/qPE2pMB/f+4cC1n7ocjrDGA75SIqzxfXwgi4vb2/PpS/6+xtnsZPfJ0F7I4/F8hsJu58aM93Me/MfbHVPNhX+Q9nD+05/07mfWjPHH3IGwgFgR1sUMO135TGaff3v5p6epP375sKen8IR1Nx1WhCesyyUK85h9LifbSh+WEdalz4O490uh357qwzhUvF1+uw/+yvr1+Ck8+LLZhY/YeDezNICwgKgT1vnMDPRNSu5mVvMXwrq9/xhivfzfmwc5wrpSJ6wHsaR0ehPqMd77SOznN9fXN6f+atfN9LOdd7v3/iLWw/hr8ye9Wx8xfjwWEBYQ7wjr3FemufQJxJ5+3lzMCGJPZ4/hCetBWcMaz/M7saST4uk8xFMc1+wuwz3ye/8/8SGsqzlB2jhbffLtV7haPmQQFhBxwrqeXrqvfUOV8VS4mCas2zHVXH+MHMIT1iwbhias8fgulyZ4j5fBn+LlnOxPzJHnH+bT5sfbPfXXsG7eHqUf6V0E68MAYQERJ6zxKz5TTbv1n3PXs4Q1yTUXrzP8MWxbw9VsKBO6reF+WYD1qyDwcBU0yrqe3xLlm7Fdv+nmPsQyWxSdTRx/k82Vz61cLUt4Jz4D+wwBBwnr+vI3zub2Yb11Rp4tZKb3jOp2lrAmQ6zXvzx9DNc4+tr1eSVUGkcffPu+Z/wbfu2vuToLSkK3wbPH19Hd+aZuHwhrXN278Q3o7sUc0rtZzsfvy8/7N395jskAOLeX8HqWsM5OX3B26dPE6C+wjKeMH2G9h1hvAVZgwprY+HN7JqQIK9guv9m9LU93AWbyx9Ll6aIdxe/p6ZVvWDZ+pqfjh/7ahuujzL9T3d3skvHx6Y93gvuNZWZrzh0mAxABwlq0O+7BXwyaUWfeCOu9Rv8rNJMgrPtLVcJ6erwJEDad3fx+NLenQQjrnbnPJslx/q+e+jZ13E/v8DtfEKT5FTxvP5Ln05zNgiAswFXCenx4fMXD1K7+KcKa2fM/J8K6nRNh/Q6xfhcMw6WEb/nc1K64cCnh637Ep4sAj+b08u5tUj8E2aB97UtY9z4dn7/k+Tu/jHqKsO7O/Dvl7yb46HxRhPU0hzxPP3zzz/9xg8kAuEFYF6e/IWYJ6+kF/oHG3XwN68aPsH5FVr+1r9Ci++XDTCwQVnQ/uw3etHB68SpmPZyG0bBO31Qhv4aoyejTtx9s3G76+PQ03m3+eL6sbno7I3JNaVgXr2O58Y2wzk/nffUA4GiV8OwFd76lp1v/TGKmO/s3YY1Dq4l+ruBtDadzu4zktuYEremJ84e5G5CXdXb51Q4n28hm+z9+Ra0vj/xy3pags0lhy3/3wb1vVPaItgYgJm4N577eMle+mvBsO+lvwnqdju+BmUTj6ExYculn4Pd0uuBXThfetP82wdOlfViPvgHovc+z+a2CP/kUF99v935Of8LNb9OfF8zQmn8f1i0IC4hTH5ZviOW/L/jKt9P99n02vf9cgrBmKvkX0yM7X0ZY81LZ35d4xulUV+h5+E73MSXcL3Y7nOW599u98A+xTmc8F3/eLu90fwBhAXEiLP8Qy68HczyhboU/Yf3SlK+FLGHNyMzn0xHFpa9l1v3Mbr75itSzaHezjJaXP4jLn/7uFlO4nHu7977J3cXsR3ykZ7+15eInCAuIVae7b4Jy6dPIeTO7wXCCsC4+hBUyEdY0P83stJnt4pwmrPvFEdaU/YxPJc5/M8+lT8fI/QxvPF6/w4fnJm7XP8QaS/kTnzETUF3MM0sEYQHxIawL3xDrYaZH4NKnp2eCsF6nzpWQJqwXJftpkVQ0NuS6WkRYPr8xyz7nH0Wh0wCj/Jg33vq0NUzXT89n9abJ233wCbFmBLhZaf925ku5/gnCAmK2l9A3xHo1t7yamhrTmu8kYX0oa4UnrItZK7qPTnmnPiadU5uf75dsDx7P5fdOhvsgXZVn0+1dNz59WLOx2qzd1eTt+hUKZxLeWdIbj//pcuZ4DBAWECPCuphbKHyellfj3zq7evjpl8ZMEpa4vrm5EHKEdXZ+42dkPo5l7sfHDZ5ePvoMc4KwnvcYPSx1aR9P8LfzxM7vgziO/noQb8cRvj6IGQ1qdl/yrN/FB372CbHufDdIXfvIXHdvYxlvqnqpSIKwgDi5NfiX2a9/7Xe5u387WefJh9We/BkiKGE9vbZjzzm84a1u9vjw62yfGz/3l7ePeArSCfraLvpyEtDrmTM3wU/5erz/9SDuzqbpZpZazmb49wNhzYZYZ7OCmo/Jz9XT2xP5NZb7M98I62Fi1+MDDlIFhBPnEs4nrKfJqX3pf87X5VTly+fcUSXCmjmXcFYuP/24n+XG/xzA+ecSzndrWHLA4Me45uODuB+Ty71Y0JEx5qenjzd09/wPlxNfz9N0kPY0HXP5cNjrWSCT93v65Lc15+MXh9kAuLE1Z1GENSE3z+mgPL2eePcfrgI3gs/b/rv4KORbX3p9H8KTj//61dT+6eV+nOLq/Z4CO/m9naf1+zjZsykW8Ouwv5pW9D9KdlfTi4Rfk9W9D6eevu/d/vn0bNQ87qb1OdgQB6kCTuHquTA+lzJOn384MTvOX6rop77bhG/unrfRPtzd+HPfyx9ezLv6svrb5XsF/+ry4nTuTuXnrdHPI7g+n3P9988IJtycXj0fPvH4cH8bwnj0Wbt6GcXj4/34mZ4+397l1J2c+zziD4/g8sMXMv7x5YJf/3V7lz43cDMxlpdHfTXz7D/gCrOBHv8HUB8eVrnCh5AAAAAASUVORK5CYII=",
    "badge": "iVBORw0KGgoAAAANSUhEUgAAAggAAAIICAMAAAA8IuZRAAAA8FBMVEX////////////////////////////////////////////////////////////////oRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzoRSzyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCjyjCj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRj1xRi9vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb29vb2ssbRaAAAAUHRSTlMAESIzRFVmd4iZqrvM3e7/ABEiM0RVZneImaq7zN3u/wARIjNEVWZ3iJmqu8zd7v8AESIzRFVmd4iZqrvM3e7/ABEiM0RVZneImaq7zN3u/z/MVPgAAA04SURBVHja7Z1rsts2EkZF8AkSIMsLiKe8gHjKC4hn/7saj5OaOCIl4QpAA02e81PXoiXqiGjiA1q32wPMMM1+XTc4Cevq5mlobx+h6SaHAufUwduuCdSgtZ4Tdmb8ZAI0MJYzdf7rgn2pwsiQcA0VxuejguMUXQX3pG4cOD1XuigMjzyYODnXYjr2gCrxcsxHHsycF0zAg6tiGRfgyATuFy7LP+4dWqaRrnsX+ct8QsM80oVxf4dQ47PwEs7B48/4/7PN5vgfedu3poGTYNrhQay8mmd3DK5vbnAymt49uXM4vCCMnLVzMj6+JBxEDL7jjJ2Vzj8IHZr9H5zhfJ0Xsx8e/E9D9g9THZy7Uth/9bujUnFtOVfnZj9/+L9y0T+dc4RLVIw/xob2cLyAiw0O7T5u6jlP56ffDwMTF4Qr4nc3kPOrlQpwRuxuqZKnVLwi9xWBu60Hd5Rweu5nj9adCEwiXGMqYSfC/QPMKl6CXdKICBedSUAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEREAEREAEREAEREAEREAEREAERABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEQAREQAREyCbCZAMwoa895GC2iXp2ANM0jkP3zmlqQw4/nlGEdguhSXm0h6+/25Kyunn8qA1TyIHnM4owhLzzJenR5qhnfxBv+4+crjnkmMMZRQj6CkyhR7NRR7NbFtbJBJ8OH3LA9owiLCHvvA89mos6mtu2wirEDW2aRdj9Z4cYkaOZdcvGGnY575MOlJpECKrPvMzRui0ncyM+UGoSYUxaJccdbcwqwuY76YFSkwhB9dmYtOYeo54dQ59maGvPKEJQfdbdUtbcXdSzo+hS1Ir+dkIRguqzNbRWNFE1t8nuwbZ2OadBNIsQVJ+50KP1UUfrNwETGsGBUpMIQfWZTTo5ZaOeHX3vkHEaRLMIs3ytOERV7FkLxrSTKqpE8ClrxSZqfrZZRUTwjdRAqUkEk3RGNW5+tt1kGKQGSk0i9Em/AnFB5iAkgpMaKDWJMMnXitLR40dGuqQDpSoRlqTp+1Jn9BgstqkpehQVIe2MalzNLVQrRk9kLLcTipA2fa85egxycaqrVhQUoaZlaqOcCL3IQKlJBCu/TK1c9PjyS11X9CgqgpNfplYwenx1jWtj56PUipB2RjUuyDRyHjyqFofKakU5EQosUysaPb54S7amZWqiIhRYphYXPfrlAW5NkEXXFT1KiqAuenxcsTft6CNFqCx6lBTB17NMrYnfWNIE33ccFypdVcvUJEVIO6Nq8kePr17LHHVFGKtapiYpQi+/TG3JOrXV+JglCZVFj4IiqIsepyRzm4+u75VFj4IiFIgeh7wbSwKDq0VD9CgnQuPlo8c289TW8v4Uc1/XMjVBEdJGj23+6NEnuoU9Huhrix7lRFAXPc6pROhr75AhK4LV1iFjTFSoHE8j+MqiRzkRnLYOGV2iQmWpvkOGqAhVdcjY0uzA7N4vEaqLHsVEUBc9ukTj0/H1faotehQTQV2HDJtmRcQDuZfaokcxEWzSKlmgQ8aQ6IIw6YgexUQIqs/sEIhAh4w2TYWwKYkepUSQXBqWpEPGyzcd2JNtvumIHqVE6OVFyLuxpPUxG95sddGjlAijvAg2Z0+7fo2y0VUXPUqJMMuLkDF6bIPfTh+xArs5owheXoQ2zw7Mph2W2C0NXX3Ro5AI7VZPrRj2Wvwxzn9kAfOj2cmxvuhRSIQCtWLxDhlPCo0Ko0chESZ5Ecp3yHi8X63C6FFIhEVehPIdMtZWSYcMORHkulLU1CGj19IhQ06EArVi+Q4ZVkdzflERBnkRinfIWJQ05xcVwcqLULpDhmuUNOcXFcHJi1C4Q8YTDyprzi8pQoFasWRz/hceVNacX1KEblMWPWb1oM7oUUQEddFj3t/1cnXWigIiqIses7XhrnaZmowI6qLHqGGhFf0VG00iGHXRY8yY1Mj+io0mES4UPS6tdCspTSJcJnp0vXwrKU0iXCR6dEOBVlKaRCgRPYrXiuvcFWklpUmEK0SPkynUSkqTCFeIHvtSraQ0iXCF6HEp1EpKlQjuArVi+Cmqrjm/mAg1LVMzpaaV6+6QISNC2Mbf1rTmNa0ZKo0e5zKtpDSJoK45/+p+3dCyJh4bao0e84tQoDn/GPnsv99vEzwt2pdoJaVKhIqa87+zsaSLXrNcf4cMERG0N+cPrXUDC/2x0mVq+UVQ35x/jv4JaA3L1PKLUKA5f9oOGUPSscHVGj1mF2HW1px/eHPuweuOHnOLoK85f/vubGSnOnrMLUKJ5vxN2o0lNnYxjIZlatlFKNCcf0m8saSP3UpRfYcMCREmbc35p/fDkjbRNEh7RhEWbc35+/eX2k3CA6UmEapqzv/us8dkY0Nfb/SYWYQCzfl98o0l3ZZqbAj7RWr7NmO1IgxnaM4f+kOfr2cEl1JL9IqLYPVFjxEL3JbSa3SGakVw2qLHLmr5rSm8nrurVYSwnsNGJHqMeLZJ9I0cSu34LC5CJx89ZvkhJ5dmbLCluoMUF2HUFj3auN2bLy5urlhDv9IipF2mViB6/Oii10FxrZhThKTL1OKCzKjgMvgjnIu2kmprFcHIR49Jl6l9fALg6ZsZS/UALy5Cry16XKI/w75gK6ml2inmtNHjVCJ6/OgMgC3YSmqqVoRFfplan2ljiY8fG0yxHZ+lRUjbczgueoyNQW38p9GX2vFZXIS0G38FokefYFLQFmsl5auNodVFj3OCFoGPxa47eswpgpVfpjZmm9pyscFP9umksVoRnPwytS7b1NYUW7tXHj1mFCHtMrW4IDN+aquLHaorjx4zilBgmZrLt7Ek/MreqoweM4qgrkOGTbPMbFIZPWYUoUCHjCHj1NYY99WsPXrMKEJFHTJS7MAML/ZajdFjPhG0d8h4PyoYS0SPCbbFZBJBfYeMt6s9pzF6zCdCgQ4ZU9aprSFq0r/26DGfCIu2Dhl9sh+iGRVGj9lE0NchwyTrJbwojB6ziVCiQ0bmqa0p4lOpPnrMJkK/BhA8nTREHW1I81q6NZT9GDWveZnr3Q3dBCB0tCbRa2mCiXjqe9x0/Eg4aAARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQAREAEREAEREAEREAEREAEREAEREAEQARABEAEQARABiovwCbKiRYRPv32GjPz2SYsIn/8FGfmMCIAIgAiACIAIgAiACIAIgAiACIAIgAiACIAIgAiACIAIgAiACIiACIiACIiACCxnZzk7G1zY4AJseQNEAEQARABEAEQARABEAERABERABERABERABERABETILcIXyIoWEb78/hUy8vsXLSJ8/Tdk5CsiACIAIgAiACIAIgAiACIAIgAiACIAIgAiACIAIgAiACIAIgAiIAIiIAIiIAIisJyd5exscGGDC7DlDRABEAEQARABEAEQARABEAEREAEREAEREAEREAERECG3CN8gK1pE+PbHd8jIH9+0iPD9P5CR74gAiACIAIgAiACIAIgAiACIAIgAiACIAIgAiACIAIgAiACIAIiACIiACIiACIjAcnaWs7PBhQ0uwJY3QARABEAEQARABEAEQARABERABERABERABERABERABERABEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAEQARABEAERABERABERABERABERABERABERABEAEQARABEAEQARABEAEQARABIgV4f6BlpN0Bdr7C8BOhI6TdAW6nQju7pGBk3QFhruP3d2Wu0dmTtIVmHcfu6VapFbcNru7RjA2XHFk+PGp35ePm+eScP4Lgt/2N4u7x0ZO1NkZd9/+Hw/eFwnbylTC2ScR7iuEHyXC7dZvDA5XHxi2/qiA/HFTiQln9sDtPvA/bxWnbX9NYHQ477iwvx5s08+/mP0ftpWbyLPeOK4HH7f582/24E+b6zlp56N3R5+1/euv5kiSH+OD7VvTwEkwbW/94Qe9moe3lb/8IzgJjz/j8VkdCZfBPZ1hgKvwz/nDgRNyVe5uCibOyDWZbi9WKsAlOFiHhAl4gAl48CuWM3Px+uDpPDSc9b7xSYjQLpyfq7A8T5hHLgrXuBy8XJBoLCqcX4PJBESVZvKcqjPjgzT4SWcd14VzXgu87T62ENEM0+xXdDiPAqubp+FhhfhfjFVxb6DPRqoAAAAASUVORK5CYII=",
}
GFX_RATIO = {"logo": 1200 / 649.0, "badge": 1.0, "pic": 1.0}      # width / height of each picture
GFX_ID = {"logo": 71, "badge": 72, "pic": 73}


def xterm_rgb(n):
    if n < 16:
        return [(0, 0, 0), (205, 0, 0), (0, 205, 0), (205, 205, 0), (0, 0, 238), (205, 0, 205), (0, 205, 205), (229, 229, 229),
                (127, 127, 127), (255, 0, 0), (0, 255, 0), (255, 255, 0), (92, 92, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255)][n]
    if n < 232:
        n -= 16
        f = lambda v: 0 if v == 0 else 55 + 40 * v
        return (f(n // 36), f((n // 6) % 6), f(n % 6))
    v = 8 + 10 * (n - 232)
    return (v, v, v)


def tint_png(data, colors):
    """The pictures are paletted PNGs (colour role x transparency). Swapping the palette recolours them to the theme."""
    out, pos = [data[:8]], 8
    while pos < len(data):
        ln, = struct.unpack(">I", data[pos:pos + 4])
        typ, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + ln]
        if typ == b"PLTE":
            body = b"".join(bytes(colors["wroyg"[i // 16]]) for i in range(len(body) // 3))
            out.append(struct.pack(">I", len(body)) + typ + body + struct.pack(">I", zlib.crc32(typ + body) & 0xffffffff))
        else:
            out.append(data[pos:pos + 12 + ln])
        pos += 12 + ln
    return b"".join(out)


GFX_MARK = HOME + "/.cache/gobag/gfx-cleared"      # touched by the tmux hooks whenever they wipe the pictures


SIREN_WAV = HOME + "/.cache/gobag/siren.wav"           # siren only (used when no speech engine is installed)
ZOMBIE_WAV = HOME + "/.cache/gobag/zombie-alert.wav"   # siren, then the voice, then siren
ZOMBIE_REPEATS = 3                                      # how many times the voice says it


def siren_samples(seconds, rate):
    """A wailing tone (rising and falling, about 3 swoops in 5 seconds) as 16-bit samples."""
    n = int(seconds * rate)
    out = array.array("h")
    ph = 0.0
    for i in range(n):
        t = i / float(rate)
        f = 750.0 + 450.0 * math.sin(2 * math.pi * t / 1.7 - math.pi / 2)        # sweeps 300..1200 Hz
        ph += 2 * math.pi * f / rate
        env = min(1.0, t / 0.05, (seconds - t) / 0.15)                            # short fade in/out, no clicks
        v = math.sin(ph) + 0.35 * math.sin(2 * ph)                                  # a little harmonic so it cuts through
        out.append(int(max(-1.0, min(1.0, 0.62 * v * env)) * 30000))
    return out


def _write_wav(path, rate, samples):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with wave.open(tmp, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(samples.tobytes())
    os.replace(tmp, path)


def siren_make(path, seconds=5.0, rate=22050):
    _write_wav(path, rate, siren_samples(seconds, rate))


def tts_cmd():
    return next((c for c in ("espeak-ng", "espeak") if shutil.which(c)), None)


def zombie_make(path, text="Zombie alert!", repeats=ZOMBIE_REPEATS):
    """siren 5 s, the computer voice 'text' x repeats, siren 5 s - built once with espeak-ng and kept. False if no voice."""
    cmd = tts_cmd()
    if not cmd:
        return False
    tmpv = path + ".voice.wav"
    try:
        subprocess.run([cmd, "-v", "en-us", "-s", "125", "-p", "20", "-a", "190", "--stdout", text],
                       stdout=open(tmpv, "wb"), stderr=subprocess.DEVNULL, timeout=20, check=True)
        with wave.open(tmpv, "rb") as wf:
            rate, ch, sw = wf.getframerate(), wf.getnchannels(), wf.getsampwidth()
            raw = wf.readframes(wf.getnframes())
        if ch != 1 or sw != 2 or not raw:
            return False
        voice = array.array("h")
        voice.frombytes(raw)
    except (OSError, subprocess.SubprocessError, wave.Error, EOFError):
        return False
    finally:
        try:
            os.remove(tmpv)
        except OSError:
            pass
    gap = lambda sec: array.array("h", [0] * int(sec * rate))
    total = siren_samples(5.0, rate) + gap(0.5)
    for _ in range(repeats):
        total += voice + gap(0.7)
    total += siren_samples(5.0, rate)
    _write_wav(path, rate, total)
    return True


def siren_play(voice=False):
    """Start a sound on the default speakers: the 5 second siren (Emergency Mode), or with voice=True the JOKE ALARM:
    siren, the voice saying ZOMBIE ALERT 3 times, siren. (Siren alone if there is no speech engine.)
    Returns the player process, or None if nothing could play it."""
    try:
        path = SIREN_WAV
        if voice and tts_cmd():
            if not os.path.exists(ZOMBIE_WAV):
                zombie_make(ZOMBIE_WAV)
            if os.path.exists(ZOMBIE_WAV):
                path = ZOMBIE_WAV
        if path == SIREN_WAV and not os.path.exists(SIREN_WAV):
            siren_make(SIREN_WAV)
        for cmd in (["paplay", path], ["aplay", "-q", path], ["pw-play", path]):
            if shutil.which(cmd[0]):
                return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, ValueError):
        pass
    return None


class Gfx:
    def __init__(self):
        self.force, self.force_t, self.mark_t = True, 0.0, 0.0     # force = re-place every picture on the next frame
        self.theme, self.decided, self.ok = "green", False, False
        self.fd, self.cell, self.pane = None, None, (0, 0)
        self.sent, self.pending, self.placed = {}, [], {}
        self.focus_t, self.focus = 0, True
        self.tmux = bool(os.environ.get("TMUX"))
        self.lock = threading.RLock()
        self.away, self.last_want, self.wmark = True, {}, 0.0       # away = another tab had the screen (or we just started)

    def on(self):
        if not self.decided:
            self.decided = True
            try:
                if (settings().get("logo_style") or "auto") != "pixel":
                    self._open()
            except Exception:
                self.ok = False
        return self.ok

    def _open(self):
        tty = os.environ.get("GOBAG_GFX_TTY")            # (testing hook: send the pictures to this terminal device)
        if tty:
            pass
        elif self.tmux:
            r = quiet(["tmux", "display-message", "-p", "#{client_tty}\t#{client_termname}\t#{pane_top}\t#{pane_left}"], 3)
            f = (r.stdout.strip().split("\t") if r and r.returncode == 0 else [])
            if len(f) == 4 and "kitty" in f[1]:
                tty, self.pane = f[0], (int(f[2]), int(f[3]))
        if not tty and not self.tmux and ("kitty" in os.environ.get("TERM", "") or os.environ.get("KITTY_WINDOW_ID")):
            tty = "/dev/tty"
        if not tty:
            return
        self.fd = os.open(tty, os.O_WRONLY | os.O_NOCTTY)
        ws = struct.unpack("HHHH", fcntl.ioctl(self.fd, termios.TIOCGWINSZ, b"\0" * 8))
        if not (ws[0] and ws[1] and ws[2] and ws[3]):
            os.close(self.fd)
            self.fd = None
            return
        self.cell = (ws[2] / float(ws[1]), ws[3] / float(ws[0]))          # pixels per character cell (wide, tall)
        self.ok = True
        atexit.register(self.clear)
        if self.tmux:                                        # notice a tab switch within a few hundredths of a second
            threading.Thread(target=self._watch, daemon=True).start()

    def _drop_others(self, want):
        """Take down pictures another tab left behind (the pictures are shared by every tab on this terminal)."""
        for name, i in GFX_ID.items():
            if name not in want:
                self._w(b"\x1b_Ga=d,d=i,i=%d,p=1,q=2\x1b\\" % i)

    def _put(self, name, geom):
        y, x, c, r = geom
        self._w(b"\x1b7\x1b[%d;%dH\x1b_Ga=p,i=%d,p=1,c=%d,r=%d,z=-1,C=1,q=2\x1b\\\x1b8" % (
            y + self.pane[0] + 1, x + self.pane[1] + 1, GFX_ID[name], c, r))
        self.placed[name] = geom

    def _watch(self):
        """The tmux hooks touch GFX_MARK on every tab change. When ours just became the visible tab, put our pictures
        back right away (in place, no wipe first), instead of waiting for the next screen update."""
        while True:
            time.sleep(0.04)
            try:
                mt = os.stat(GFX_MARK).st_mtime
            except OSError:
                continue
            if mt == self.wmark:
                continue
            self.wmark = mt
            try:
                with self.lock:
                    self.mark_t = mt
                    self.focus_t = 0
                    if not self._focused():
                        self.away, self.placed = True, {}
                        continue
                    want = dict(self.last_want)
                    self._drop_others(want)
                    for name, geom in want.items():
                        if name in self.sent:
                            self._put(name, geom)
                    self.away = False
            except Exception:
                pass

    def _w(self, data):
        try:
            os.write(self.fd, data)
        except OSError:
            pass

    def size(self, name, max_cols, max_rows):
        """(columns, rows) for the picture, as big as fits and the right shape, or None."""
        if not self.on():
            return None
        cw, ch = self.cell
        cols = int(max_cols)
        while cols >= 6:
            rows = int(round(cols * cw / GFX_RATIO[name] / ch))
            if rows <= max_rows:
                return cols, max(1, rows)
            cols -= 1
        return None

    def queue(self, name, y, x, cols, rows):
        self.pending.append((name, int(y), int(x), int(cols), int(rows)))

    def _focused(self):
        if not self.tmux:
            return True
        if time.time() - self.focus_t > 0.4:
            self.focus_t = time.time()
            r = quiet(["tmux", "display-message", "-p", "-t", os.environ.get("TMUX_PANE", ""), "#{window_active}"], 2)
            self.focus = bool(r and r.stdout.strip() == "1")
        return self.focus

    def _send(self, name):
        if name == "pic":                # a picture file (satellite gallery): Kitty reads it from disk itself
            key = (name, getattr(self, "pic_path", ""))
            if self.sent.get(name) == key:
                return False
            i = GFX_ID[name]
            self._w(b"\x1b_Ga=d,d=I,i=%d,q=2\x1b\\" % i)
            self._w(b"\x1b_Ga=t,f=100,t=f,i=%d,q=2;%s\x1b\\" % (i, base64.b64encode(key[1].encode())))
            self.sent[name] = key
            return True
        key = (name, self.theme)
        if self.sent.get(name) == key:
            return False                 # already uploaded, nothing sent
        th = THEMES.get(self.theme, THEMES["green"])
        cols = {"w": xterm_rgb(th["hot"]), "y": xterm_rgb(th["logo"][1]), "o": xterm_rgb(th["logo"][2]),
                "r": xterm_rgb(th["logo"][4]), "g": xterm_rgb(th["sub"])}
        b64 = base64.b64encode(tint_png(base64.b64decode(GFX_B64[name]), cols)).decode()
        i = GFX_ID[name]
        self._w(b"\x1b_Ga=d,d=I,i=%d,q=2\x1b\\" % i)
        for n in range(0, len(b64), 4096):
            chunk = b64[n:n + 4096].encode()
            more = 1 if n + 4096 < len(b64) else 0
            head = b"a=t,f=100,t=d,i=%d,q=2,m=%d" % (i, more) if n == 0 else b"m=%d,q=2" % more
            self._w(b"\x1b_G" + head + b";" + chunk + b"\x1b\\")
        self.sent[name] = key
        return True                      # we really uploaded the picture

    def flush(self):
        """Put this frame's pictures on screen (and take away ones that are no longer wanted)."""
        if not self.ok:
            return
        with self.lock:
            self._flush()

    def _flush(self):
        if not self._focused():
            self.away, self.placed = True, {}      # another tab has the screen: leave the pictures alone (it owns them now)
            return
        want = {}
        for name, y, x, c, r in self.pending:
            want[name] = (y, x, c, r)
        self.last_want = dict(want)
        now = time.time()
        force = self.force or now - self.force_t > 15          # full repaint, or the 15 second safety net
        if self.away:                                          # we just got the screen back: clear what the other tab left
            self.away, force = False, True
            self._drop_others(want)
        for name in list(self.placed):
            if name not in want:
                self._w(b"\x1b_Ga=d,d=i,i=%d,p=1,q=2\x1b\\" % GFX_ID[name])
                del self.placed[name]
        try:                                                   # tmux just changed tabs (or opened/closed one)
            mt = os.stat(GFX_MARK).st_mtime
            if mt != self.mark_t:
                self.mark_t, force = mt, True
        except OSError:
            pass
        for name, geom in want.items():
            up = self._send(name)
            if not up and not force and self.placed.get(name) == geom:
                continue                                       # nothing changed: don't make Kitty repaint it
            self._put(name, geom)
        if force:
            self.force, self.force_t = False, now

    def clear(self):
        if self.ok and self.fd is not None:
            with self.lock:
                for name in list(self.placed):               # only our own pictures: other tabs may still be showing theirs
                    self._w(b"\x1b_Ga=d,d=i,i=%d,p=1,q=2\x1b\\" % GFX_ID[name])
                self.placed = {}


GFX = Gfx()



def draw_art(put, rows, y, x, width=None, bold=curses.A_BOLD):
    """Draw hrl_logo / hrl_badge rows. With width given, each row is centred in it, otherwise left-aligned at x."""
    for i, (rw, segs) in enumerate(rows):
        bx = x + ((width - rw) // 2 if width else 0)
        for sx, text, pair in segs:
            put(y + i, bx + sx, text, curses.color_pair(pair) | bold)



# ---------- themes (xterm-256 colour numbers) ----------
THEMES = {
    "green":  dict(logo=[118, 82, 46, 40, 34], sec=[40, 40, 40], hot=118, dim=28, sub=82, frame=34, stn=226, stn_old=136),
    "blue":   dict(logo=[51, 45, 39, 33, 27], sec=[39, 39, 39], hot=51, dim=24, sub=45, frame=33, stn=226, stn_old=136),
    "purple": dict(logo=[213, 177, 171, 135, 99], sec=[171, 171, 171], hot=213, dim=97, sub=177, frame=135, stn=226, stn_old=136),
    "mix":    dict(logo=[46, 51, 39, 135, 213], sec=[46, 39, 171], hot=231, dim=24, sub=51, frame=135, stn=226, stn_old=136),
    "amber":  dict(logo=[226, 220, 214, 208, 202], sec=[214, 214, 214], hot=226, dim=94, sub=220, frame=208, stn=51, stn_old=30),
    "red":    dict(logo=[210, 203, 196, 160, 124], sec=[196, 196, 196], hot=210, dim=88, sub=203, frame=124, stn=226, stn_old=136,
                   alert=231),   # warnings can't be red on a red screen, so they show in bright white here
    "dark orange": dict(logo=[208, 172, 166, 130, 94], sec=[166, 166, 166], hot=214, dim=94, sub=172, frame=130, stn=51, stn_old=30),
    "orange & green": dict(logo=[214, 208, 172, 112, 46], sec=[208, 46, 214], hot=231, dim=130, sub=150, frame=208,
                           stn=51, stn_old=30),
    # ---- retro ----
    "synthwave": dict(logo=[226, 214, 205, 165, 93], sec=[205, 51, 165], hot=51, dim=60, sub=183, frame=93, stn=226, stn_old=136),
    "miami vice": dict(logo=[87, 51, 44, 212, 206], sec=[44, 212, 87], hot=231, dim=30, sub=159, frame=206, stn=226, stn_old=136),
    "tron": dict(logo=[195, 159, 123, 87, 51], sec=[51, 214, 45], hot=231, dim=24, sub=123, frame=39, stn=214, stn_old=130),
    "game boy": dict(logo=[191, 148, 142, 106, 64], sec=[148, 106, 142], hot=191, dim=58, sub=150, frame=64, stn=231, stn_old=246),
    "vaporwave": dict(logo=[219, 213, 183, 147, 123], sec=[219, 123, 183], hot=231, dim=96, sub=189, frame=141, stn=122, stn_old=30),
    "commodore 64": dict(logo=[153, 117, 111, 105, 99], sec=[111, 147, 105], hot=231, dim=61, sub=153, frame=63, stn=226, stn_old=136),
}   # stn = APRS station color on the map (picked to stand out from that theme's map colors), stn_old = quiet 30+ min
ORDER = ["green", "blue", "purple", "mix", "amber", "dark orange", "red", "orange & green",
         "synthwave", "miami vice", "tron", "game boy", "vaporwave", "commodore 64"]
THEME_NOTES = {"synthwave": "80s neon sunset", "miami vice": "80s teal & pink", "tron": "1982 light-cycle glow",
               "game boy": "1989 handheld greens", "vaporwave": "90s pastel dream", "commodore 64": "1982 home computer",
               "mix": "green, blue & purple", "orange & green": "hunter orange & green", "amber": "old amber monitor", "dark orange": "burnt orange glow",
               "green": "classic green screen", "red": "night-vision red", "blue": "cool blue terminal",
               "purple": "deep purple"}
VERSION = "5.61"
# PUBLIC build switch. The personal build keeps this False; build_public.py flips it to True for the
# distribution installer, which leaves out the joke alarm, the packet node weather posting and the family plan.
PUBLIC = True
ALT_BANDS = [(1, "GROUND", 245), (10000, "UNDER 10,000 FT", 208), (20000, "10-20K", 226), (30000, "20-30K", 46),
             (40000, "30-40K", 51), (10 ** 6, "40K+", 171)]          # (below this altitude, legend text, color)
BASIC = {}
for _codes, _b in (((118, 82, 46, 40, 34, 28, 22, 112, 150, 106, 64, 58), 2),
                   ((87, 44, 159, 195, 123, 122, 153, 117), 6), ((111, 105, 99, 147, 63, 61, 60), 4),
                   ((205, 165, 93, 212, 206, 219, 213, 183, 141, 96), 5), ((191, 148, 142), 3), ((246, 189), 7), ((51, 45, 39, 30), 6), ((33, 27, 24), 4),
                   ((213, 177, 171, 135, 99, 97), 5), ((226, 220, 214, 208, 202, 94, 136, 172, 130, 166), 3), ((231, 245), 7), ((196, 210, 203, 160, 124, 88), 1)):
    for _c in _codes:
        BASIC[_c] = _b


def apply_theme(name):
    th = THEMES[name]
    GFX.theme = name
    big = curses.COLORS >= 256
    col = (lambda n: n) if big else (lambda n: BASIC.get(n, 2))
    bk = curses.COLOR_BLACK
    for i, c in enumerate(th["logo"]):
        curses.init_pair(1 + i, col(c), bk)
    for i, c in enumerate(th["sec"]):
        curses.init_pair(6 + i, col(c), bk)
        curses.init_pair(13 + i, bk, col(c))
    curses.init_pair(9, col(th["hot"]), bk)
    curses.init_pair(10, col(th["dim"]), bk)
    curses.init_pair(11, col(th["sub"]), bk)
    curses.init_pair(12, col(th["frame"]), bk)
    alert = th.get("alert", 196)
    curses.init_pair(17, col(alert), bk)     # warnings: red on black (white in the red theme)
    curses.init_pair(18, bk, col(alert))     # black on red
    for i, (_, _, c) in enumerate(ALT_BANDS):  # aircraft altitude colors - the same in every theme
        curses.init_pair(19 + i, col(c), bk)
    curses.init_pair(25, col(th["stn"]), bk)      # APRS stations
    curses.init_pair(26, col(th["stn_old"]), bk)  # APRS stations not heard for 30+ min


def theme_swatches():
    """Color pairs 40+ show a little sample of every theme in the color picker."""
    big = curses.COLORS >= 256
    col = (lambda n: n) if big else (lambda n: BASIC.get(n, 2))
    if curses.COLOR_PAIRS < 40 + 3 * len(ORDER):
        return False
    for j, nm in enumerate(ORDER):
        th = THEMES[nm]
        for k, c in enumerate((th["logo"][0], th["sec"][1], th["frame"])):
            curses.init_pair(40 + j * 3 + k, col(c), curses.COLOR_BLACK)
    return True


# ---------- finding apps ----------
def desktop_files():
    pats = [HOME + "/Desktop/*.desktop", HOME + "/Desktop/*/*.desktop", HOME + "/Folders/*/*.desktop",
            HOME + "/.local/share/applications/*.desktop", "/usr/share/applications/*.desktop"]
    out = []
    for p in pats:
        out += sorted(glob.glob(p))
    return out


def dname(path):
    try:
        for line in open(path, errors="ignore"):
            if line.startswith("Name="):
                return line[5:].strip()
    except OSError:
        pass
    return ""


def find_desktop(files, rx):
    for f in files:
        if re.search(rx, (dname(f) + " " + os.path.basename(f)).lower()):
            return f
    return None


def browser():
    return shutil.which("brave-browser") or shutil.which("brave") or shutil.which("chromium") or shutil.which("xdg-open")


FLAT = [HOME + "/.local/share/flatpak/app/page.codeberg.sesivany.Meshy", "/var/lib/flatpak/app/page.codeberg.sesivany.Meshy"]
TAKH = "/usr/local/bin/tak-service"
SHELL = os.environ.get("SHELL", "/bin/bash")


def sp(a, hot, n, tg=None):
    return dict(n=n, k="special", a=a, hot=hot, tg=tg)


# kind: desk (GUI app found by its desktop icon) / tab (terminal program, opens in a tab) / screen (our own
# screen, opens in a tab) / url / sh / bg / special.   tg = line shows an [ON]/[OFF] tag.
# Shortcuts: every section has a letter (SEC_KEYS) and its items are numbered 1-9, 0 in order, so "R1" is the
# first RADIO item. The numbers are given out below, so a new item just becomes the next number in its section.
MENU = [
    ("AIR & MAPS", [
        sp("adsb", "", "Aircraft Tracker", "adsb"),
        dict(n="Aircraft Radar (DOS)", k="screen", a="radar", tab="RADAR", run=r"gobag\.py --screen radar"),
        dict(n="Aircraft Map (Web)", k="sh", p=HOME + "/adsb-on.sh"),
        dict(n="APRS Map (DOS)", k="screen", a="aprsmap", tab="APRS-MAP", run=r"gobag\.py --screen aprsmap"),
        dict(n="Contact Map", k="screen", a="map", tab="MAP", run=r"gobag\.py --screen map"),
        dict(n="Offline Map", k="sh", p=HOME + "/offline-maps/launch.sh"),
        dict(n="GPS Status", k="screen", a="gps", tab="GPS", run=r"gobag\.py --screen gps"),
    ]),
    ("RADIO", [
        dict(n="APRS Mode (Direwolf)", k="tab", tab="APRS", prog="aprs", run=r"direwolf.*aprs", m=r"aprs mode|aprs-mode", digi=True),
        sp("aprsmsg", "", "APRS Messages"),
        dict(n="Packet Mode (Direwolf)", k="tab", tab="PACKET", prog="packet", run=r"direwolf.*packet", m=r"packet mode|packet-mode", digi=True),
        dict(n="SDR Packet Monitor", k="screen", a="packets", tab="PACKETS", run=r"gobag\.py --screen packets"),
        dict(n="Packet Terminal", k="screen", a="pterm", tab="PTERM", run=r"gobag\.py --screen pterm"),
        dict(n="Pat Winlink", k="tab", tab="PAT", prog="pat", tg="pat"),
        dict(n="Winlink Mail", k="screen", a="winlink", tab="WINLINK", run=r"gobag\.py --screen winlink"),
        dict(n="CW Station", k="screen", a="cw", tab="CW", run=r"gobag\.py --screen cw", digi=True),
    ]),
    ("DIGITAL MODES", [
        dict(n="FT8 / FT4 Station", k="screen", a="ft8", tab="FT8", run=r"gobag\.py --screen ft8", digi=True),
        dict(n="PSK31 / RTTY Station", k="screen", a="kb", tab="PSK-RTTY", run=r"gobag\.py --screen kb", digi=True),
        dict(n="WSPR Receiver", k="screen", a="wspr", tab="WSPR", run=r"gobag\.py --screen wspr", digi=True),
        dict(n="Fldigi (full-featured)", run=r"fldigi", k="desk", m=r"fldigi", digi=True),
        dict(n="WSJT-X (JT65, JT9, MSK144)", run=r"wsjtx", k="desk", m=r"wsjtx|wsjt-x", digi=True),
        dict(n="JS8Call (keyboard chat)", run=r"js8call", k="desk", m=r"js8call", digi=True),
        dict(n="FreeDV (HF digital voice)", run=r"freedv", k="desk", m=r"freedv", digi=True),
        dict(n="QSSTV (slow-scan TV)", run=r"qsstv", k="desk", m=r"qsstv", digi=True),
    ]),
    ("SDR & MESH", [
        dict(n="SDR Receiver", k="screen", a="scan", tab="SCANNER", run=r"gobag\.py --screen scan"),
        dict(n="Satellite Station", k="screen", a="satstn", tab="SATS", run=r"gobag\.py --screen satstn"),
        dict(n="Gqrx SDR Radio", run=r"gqrx", k="desk", m=r"gqrx|sdr\+\+|sdrpp"),
        dict(n="SatDump", run=r"satdump", k="desk", m=r"satdump"),
        dict(n="Meshy", run=r"[Mm]eshy|sesivany", k="bg", c=["/usr/bin/flatpak", "run", "page.codeberg.sesivany.Meshy"], have=FLAT),
    ]),
    ("FIELD OPS", [
        sp("emergency", "", "Emergency Mode"),
        sp("fieldday", "", "Field Day Info"),
        sp("wx", "", "Weather Alerts", "wx"),
        sp("update", "", "Update Online Data"),
        sp("backup", "", "Backup Now"),
        dict(n="Backup Setup", k="screen", a="backupcfg", tab="BACKUP", run=r"gobag\.py --screen backupcfg"),
    ]),
    ("PLANNING", [
        dict(n="Can I Transmit Here?", k="screen", a="bands", tab="BANDS", run=r"gobag\.py --screen bands"),
        dict(n="Battery & Solar Calc", k="screen", a="power", tab="POWER", run=r"gobag\.py --screen power"),
        dict(n="Repeaters Near Me", k="screen", a="rptr", tab="RPTR", run=r"gobag\.py --screen rptr"),
        dict(n="Repeater Trip Planner", k="screen", a="trip", tab="TRIP", run=r"gobag\.py --screen trip"),
        dict(n="Battery Monitor", k="screen", a="battery", tab="BATTERY", run=r"gobag\.py --screen battery"),
    ]),
    ("NETWORK", [
        sp("wifi", "", "Wi-Fi", "wifi"),
        sp("hotspot", "", "Hotspot", "hotspot"),
        dict(n="Offline Library", k="special", a="library", tg="library", run=r"(^|/)kiwix-serve( |$)"),
        dict(n="Remote Access", k="screen", a="remote", tab="REMOTE", run=r"gobag\.py --screen remote"),
    ]),
    ("TAK", [
        sp("tak", "", "TAK Server", "tak"),
        dict(n="TAK Web Page", k="url", u="http://localhost:8080"),
    ]),
    ("LOGS & TOOLS", [
        dict(n="Logbook", k="screen", a="log", tab="LOG", run=r"gobag\.py --screen log"),
        dict(n="Digital Modes Info", k="screen", a="cheat", tab="CHEAT", run=r"gobag\.py --screen cheat"),
        dict(n="Q Codes & Ham Lingo", k="screen", a="lingo", tab="LINGO", run=r"gobag\.py --screen lingo"),
        dict(n="Audio Mixer", run=r"pavucontrol", k="desk", m=r"pavucontrol|volume control"),
        dict(n="Control Panel", k="url", u="http://localhost:8600"),
        sp("shell", "", "Terminal"),
        dict(n="CHIRP (Program Radios)", k="bg", c=[HOME + "/.local/bin/chirp"], run=r"venvs/chirp|/bin/chirp( |$)", have=[HOME + "/.local/bin/chirp"]),
        sp("browser", "", "Web Browser"),
    ]),
    ("SYSTEM", [
        sp("theme", "", "Change Colors"),
        sp("crt", "", "CRT Scan Lines", "crt"),
        sp("saver", "", "Auto Lock (5 min idle)", "saver"),
        sp("saversnow", "", "Lock Now"),
        sp("setup", "", "Setup Wizard"),
        dict(n="Radio Setup", k="screen", a="radiosetup", tab="RADIO-SETUP", run=r"gobag\.py --screen radiosetup"),
        dict(n="Instructions", k="screen", a="howto", tab="HOWTO", run=r"gobag\.py --screen howto"),
        dict(n="About & Contact", k="screen", a="about", tab="ABOUT", run=r"gobag\.py --screen about"),
        sp("reboot", "", "Restart Laptop"),
        sp("poweroff", "", "Shut Down"),
        sp("exit", "", "Exit to Desktop"),
        sp("minimize", "", "Minimize to Desktop"),
        sp("progupdate", "", "Update Go Bag Command"),
        sp("updcheck", "", "Daily Update Check", "updcheck"),
    ]),
]
SEC_KEYS = {"AIR & MAPS": "a", "RADIO": "r", "SDR & MESH": "s", "FIELD OPS": "f", "PLANNING": "p",
            "NETWORK": "n", "TAK": "t", "DIGITAL MODES": "d", "LOGS & TOOLS": "l", "SYSTEM": "y"}
PUBLIC_OFF = {"jokealarm", "wxpost", "family"}            # menu actions that do not exist in the public build
PERSONAL_OFF = {"setup", "backupcfg", "radiosetup", "progupdate", "updcheck"}
PUBLIC_OFF_NAMES = {"Control Panel", "Aircraft Map (Web)", "Offline Map", "TAK Server", "TAK Web Page", "Gqrx SDR Radio"}   # need extra software this edition doesn't set up yet                                          # and the setup wizard is only in the public build
for _title, _items in MENU:
    _items[:] = [_it for _it in _items if _it.get("a") not in (PUBLIC_OFF if PUBLIC else PERSONAL_OFF)
                 and not (PUBLIC and _it.get("n") in PUBLIC_OFF_NAMES)]
MENU[:] = [(_t, _i) for _t, _i in MENU if _i]                                       # a section with nothing left disappears
for _title, _items in MENU:
    for _i, _it in enumerate(_items):
        _it["hot"] = {"exit": "Q", "minimize": "M"}.get(_it.get("a"), "1234567890"[_i] if _i < 10 else "")   # Q and M work from anywhere in the menu
        _it["sk"] = SEC_KEYS[_title]
TERMINALS = ("xfce4-terminal", "x-terminal-emulator", "gnome-terminal", "lxterminal", "xterm", "mate-terminal",
             "konsole", "terminator", "tilix", "qterminal")


def parse_exec(ex, term=False, depth=0):
    """Pull the real command out of a launcher line (handles terminals, sh -c wrappers and small scripts)."""
    ex = re.sub(r"\s%[a-zA-Z]", "", ex).strip()
    try:
        parts = shlex.split(ex)
    except ValueError:
        return None
    if not parts:
        return None
    if term:
        return ex
    base = os.path.basename(parts[0])
    if base in TERMINALS:
        wd = ""
        for i, p in enumerate(parts[1:], 1):
            if p.startswith("--working-directory="):
                wd = p.split("=", 1)[1]
            cmd = None
            if p in ("-e", "--command"):
                rest = parts[i + 1:]
                cmd = rest[0] if len(rest) == 1 else " ".join(shlex.quote(r) for r in rest) if rest else None
            elif p in ("-x", "--execute", "--"):
                rest = parts[i + 1:]
                cmd = " ".join(shlex.quote(r) for r in rest) if rest else None
            else:
                for pre in ("--command=", "-e="):
                    if p.startswith(pre):
                        cmd = p[len(pre):]
            if cmd:
                return ("cd %s && %s" % (shlex.quote(os.path.expanduser(wd)), cmd)) if wd else cmd
        return None
    if depth >= 2:
        return None
    if base in ("sh", "bash", "dash") and len(parts) >= 3 and parts[1] == "-c":
        lines = re.split(r"\s*(?:&&|;)\s*", parts[2])
    elif os.path.isfile(os.path.expanduser(parts[0])) and os.path.getsize(os.path.expanduser(parts[0])) < 20000:
        try:
            lines = [l.strip() for l in open(os.path.expanduser(parts[0]), errors="ignore") if l.strip() and not l.startswith("#")]
        except OSError:
            return None
    else:
        return None
    cd = ""
    for l in lines:
        if l.startswith("cd "):
            cd = l
            continue
        r = parse_exec(l, False, depth + 1)
        if r:
            return ("%s && %s" % (cd, r)) if cd else r
    return None


def terminal_cmd(path):
    """If a desktop launcher runs a program inside a terminal, return that program's command line."""
    ex, term, wd = "", False, ""
    try:
        for line in open(path, errors="ignore"):
            if line.startswith("Exec=") and not ex:
                ex = line[5:].strip()
            elif line.startswith("Path=") and not wd:
                wd = line[5:].strip()
            if line.strip().lower() == "terminal=true":
                term = True
    except OSError:
        return None
    cmd = parse_exec(ex, term)
    if cmd and wd and not cmd.startswith("cd "):
        cmd = "cd %s && %s" % (shlex.quote(os.path.expanduser(wd)), cmd)
    return cmd


def prog_cmd(prog, files, rx=None):
    """Work out the command line for a terminal program."""
    desk = find_desktop(files, rx) if rx else None
    tc = terminal_cmd(desk) if desk else None
    if prog in ("aprs", "packet"):
        if tc and "direwolf" in tc:
            return tc
        conf = HOME + "/direwolf-%s.conf" % prog
        if os.path.exists(conf) and shutil.which("direwolf"):
            return "direwolf -c %s" % shlex.quote(conf)
        return None
    if prog == "paracon":
        if tc and "paracon" in tc.lower():
            return tc
        if shutil.which("paracon"):
            return "paracon"
        for pat in ("~/paracon*.pyz", "~/paracon/*.pyz", "~/*/paracon*.pyz", "~/*/*/paracon*.pyz", "~/Downloads/paracon*.pyz",
                    "~/.local/bin/paracon*", "~/Folders/*/paracon*", "~/Desktop/*/paracon*.pyz"):
            hits = sorted(glob.glob(os.path.expanduser(pat)))
            if hits:
                f = hits[-1]
                return "cd %s && python3 %s" % (shlex.quote(os.path.dirname(f)), shlex.quote(os.path.basename(f)))
        return None
    if prog == "pat":
        if shutil.which("pat"):
            return "pat http"
        return None
    return None


def build_entries(files):
    flat = []
    for si, (title, items) in enumerate(MENU):
        flat.append(dict(t="h", n=title, s=si, sk=SEC_KEYS.get(title, "")))
        for it in items:
            it = dict(it, t="i", s=si)
            k = it["k"]
            if k == "desk":
                it["path"] = find_desktop(files, it["m"])
                it["ok_"] = bool(it["path"])
            elif k == "tab":
                it["cmd"] = prog_cmd(it["prog"], files, it.get("m"))
                it["desk"] = find_desktop(files, it["m"]) if it.get("m") else None
                it["ok_"] = bool(it["cmd"] or it["desk"])
            elif k == "url":
                it["ok_"] = bool(browser())
            elif k == "sh":
                it["ok_"] = os.path.exists(it["p"])
            elif k == "bg":
                it["ok_"] = any(os.path.exists(p) for p in it["have"])
            else:
                it["ok_"] = True
                if it.get("a") == "tak":
                    it["ok_"] = os.path.exists(TAKH)
                elif it.get("a") == "adsb":
                    it["ok_"] = bool(shutil.which("systemctl"))
                elif it.get("a") == "patweb":
                    it["ok_"] = bool(shutil.which("pat")) or port_open(pat_port())
                elif it.get("a") == "wifi":
                    it["ok_"] = bool(NMCLI)
                elif it.get("a") == "hotspot":
                    it["ok_"] = bool(NMCLI) or os.path.exists(HOTSPOT_ON)
                elif it.get("a") == "library":
                    it["ok_"] = kiwix_ok()
            flat.append(it)
    return flat


def quiet(cmd, timeout=60):
    """Run a command with ALL output captured, so nothing can scribble on the screen."""
    try:
        return subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout)
    except Exception:
        return None


def port_open(port, host="127.0.0.1"):
    s = socket.socket()
    s.settimeout(0.3)
    try:
        return s.connect_ex((host, port)) == 0
    finally:
        s.close()


def pat_port():
    try:
        addr = json.load(open(HOME + "/.config/pat/config.json")).get("http_addr") or ""
        m = re.search(r":(\d+)\s*$", addr)
        if m:
            return int(m.group(1))
    except (OSError, ValueError, AttributeError):
        pass
    return 8085


# ---------- tabs (tmux) ----------
def tabs_on():
    return bool(os.environ.get("TMUX")) and bool(shutil.which("tmux"))


def tmux(*args):
    return quiet(["tmux"] + list(args), timeout=5)


def tab_list():
    r = tmux("list-windows", "-F", "#{window_index}\t#{window_name}")
    out = {}
    if r and r.returncode == 0:
        for l in r.stdout.splitlines():
            i, _, n = l.partition("\t")
            out[n] = i
    return out


def open_tab(name, cmd, own=False, background=False):
    """Open (or switch to) a tab. own=True for our own screens (no 'press Enter' at the end)."""
    wins = tab_list()
    if name in wins:
        if not background:
            tmux("select-window", "-t", ":" + wins[name])
        return "switched"
    if not own:
        cmd = "%s; echo; echo '[ %s has stopped. Press Enter to close this tab ]'; read x" % (cmd, name)
    r = tmux(*(["new-window"] + (["-d"] if background else []) + ["-n", name, cmd]))
    return "opened" if r and r.returncode == 0 else "failed"


def go_menu():
    tmux("select-window", "-t", ":1")


def open_term_window(name, cmd):
    """No tabs available: open the program in its own terminal window instead."""
    wrapped = "%s; echo; read -p 'Press Enter to close this window ' x" % cmd
    t = shutil.which("xfce4-terminal")
    if t:
        spawn([t, "--title=" + name, "-x", "bash", "-c", wrapped])
        return True
    t = shutil.which("x-terminal-emulator") or shutil.which("xterm")
    if t:
        spawn([t, "-e", "bash", "-c", wrapped])
        return True
    return False


def tmux_theme(name):
    th = THEMES[name]
    c, hot, sub, fr = th["sec"][0], th["hot"], th["sub"], th["frame"]
    for k, v in (("status-style", "bg=colour0,fg=colour%d" % c),
                 ("window-status-style", "bg=colour0,fg=colour%d" % c),
                 ("window-status-current-style", "bg=colour%d,fg=colour0,bold" % hot),
                 ("window-status-format", " #I #W "),
                 ("window-status-current-format", " #I #W "),
                 ("window-status-separator", "#[fg=colour%d]│" % fr),
                 ("status-left", "#[bg=colour%d,fg=colour0,bold] GO BAG #[default] " % fr),
                 ("status-left-length", "12"),
                 ("status-right", "#[fg=colour%d]Shift+← → or click = switch tabs  #[fg=colour%d,bold]%%H:%%M " % (sub, hot)),
                 ("status-right-length", "60"),
                 ("message-style", "bg=colour%d,fg=colour0" % c)):
        tmux("set", "-g", k, v)


def spawn(cmd):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        lg = open(LOG, "a")
    except OSError:
        lg = subprocess.DEVNULL
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=lg, stderr=lg, start_new_session=True)


def read_lines(path, limit=200):
    try:
        return [l.rstrip("\n") for l in open(path, errors="ignore")][:limit]
    except OSError:
        return []


def ago(sec):
    sec = int(sec)
    if sec < 90:
        return "just now"
    if sec < 5400:
        return "%dm ago" % (sec // 60)
    if sec < 172800:
        return "%dh ago" % (sec // 3600)
    return "%dd ago" % (sec // 86400)


def hm(sec):
    sec = max(0, int(sec))
    return "%dh%02dm" % (sec // 3600, (sec % 3600) // 60)


# ---------- grid square, sun ----------
def grid(lat, lon):
    lon += 180
    lat += 90
    a, b = int(lon // 20), int(lat // 10)
    lon, lat = lon % 20, lat % 10
    c, d = int(lon // 2), int(lat // 1)
    lon, lat = lon % 2, lat % 1
    return chr(65 + a) + chr(65 + b) + str(c) + str(d) + chr(97 + int(lon * 12)) + chr(97 + int(lat * 24))


def sun_day(lat, lon, d):
    """Sunrise/sunset (epoch seconds) for local date d (a datetime.date)."""
    jd = d.toordinal() + 1721424.5 + 0.5
    T = (jd - 2451545.0) / 36525.0
    r = math.radians
    L0 = (280.46646 + T * (36000.76983 + T * 0.0003032)) % 360
    M = 357.52911 + T * (35999.05029 - 0.0001537 * T)
    e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
    C = (math.sin(r(M)) * (1.914602 - T * (0.004817 + 0.000014 * T)) + math.sin(r(2 * M)) * (0.019993 - 0.000101 * T)
         + math.sin(r(3 * M)) * 0.000289)
    om = 125.04 - 1934.136 * T
    lam = L0 + C - 0.00569 - 0.00478 * math.sin(r(om))
    eps = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60 + 0.00256 * math.cos(r(om))
    decl = math.asin(math.sin(r(eps)) * math.sin(r(lam)))
    y = math.tan(r(eps) / 2) ** 2
    eq = 4 * math.degrees(y * math.sin(2 * r(L0)) - 2 * e * math.sin(r(M)) + 4 * e * y * math.sin(r(M)) * math.cos(2 * r(L0))
                          - 0.5 * y * y * math.sin(4 * r(L0)) - 1.25 * e * e * math.sin(2 * r(M)))
    cosh = math.cos(r(90.833)) / (math.cos(r(lat)) * math.cos(decl)) - math.tan(r(lat)) * math.tan(decl)
    if cosh > 1 or cosh < -1:
        return None, None
    ha = math.degrees(math.acos(cosh))
    noon = 720 - 4 * lon - eq
    base = calendar.timegm((d.year, d.month, d.day, 0, 0, 0))
    return base + (noon - 4 * ha) * 60, base + (noon + 4 * ha) * 60


def sun_info(lat, lon, now=None):
    """(sunrise 'HH:MM', sunset 'HH:MM', 'dark in 2h10m' style countdown) or None."""
    import datetime
    now = now or time.time()
    today = datetime.date.fromtimestamp(now)
    rise, sset = sun_day(lat, lon, today)
    if rise is None:
        return None
    fmt = lambda t: time.strftime("%H:%M", time.localtime(t))
    if now < rise:
        nxt = "sunrise in " + hm(rise - now)
    elif now < sset:
        nxt = "dark in " + hm(sset - now)
    else:
        r2, _ = sun_day(lat, lon, today + datetime.timedelta(days=1))
        nxt = "sunrise in " + hm((r2 or rise + 86400) - now)
    return fmt(rise), fmt(sset), nxt


def sun_text(lat, lon, now=None):
    import datetime
    now = now or time.time()
    today = datetime.date.fromtimestamp(now)
    rise, sset = sun_day(lat, lon, today)
    if rise is None:
        return "SUN polar day/night"
    fmt = lambda t: time.strftime("%H:%M", time.localtime(t))
    if now < rise:
        nxt = "sunrise in " + hm(rise - now)
    elif now < sset:
        nxt = "dark in " + hm(sset - now)
    else:
        r2, _ = sun_day(lat, lon, today + datetime.timedelta(days=1))
        nxt = "sunrise in " + hm((r2 or rise + 86400) - now)
    return "SUN ↑%s ↓%s  %s" % (fmt(rise), fmt(sset), nxt)


# ---------- battery ----------
def sysval(path):
    try:
        return float(open(path).read().strip())
    except (OSError, ValueError):
        return None


def read_power():
    bats = sorted(glob.glob("/sys/class/power_supply/BAT*"))
    ac = False
    for p in glob.glob("/sys/class/power_supply/*"):
        if os.path.exists(p + "/online") and not os.path.basename(p).startswith("BAT") and sysval(p + "/online") == 1:
            ac = True
    if not bats:
        return dict(have=False, ac=ac)
    now = full = rate = 0.0
    status = set()
    for b in bats:
        try:
            status.add(open(b + "/status").read().strip().lower())
        except OSError:
            pass
        en, ef, pw = sysval(b + "/energy_now"), sysval(b + "/energy_full"), sysval(b + "/power_now")
        if en is None:
            en, ef, pw = sysval(b + "/charge_now"), sysval(b + "/charge_full"), sysval(b + "/current_now")
        if en is None or ef is None:
            continue
        now, full, rate = now + en, full + ef, rate + (pw or 0)
    if full <= 0:
        return dict(have=False, ac=ac)
    pct = int(round(100 * now / full))
    st = "discharging" if "discharging" in status else ("charging" if "charging" in status else ("full" if "full" in status else "idle"))
    secs = None
    if st == "discharging" and rate > 0:
        secs = now / rate * 3600
    elif st == "charging" and rate > 0:
        secs = (full - now) / rate * 3600
    return dict(have=True, ac=ac, pct=pct, st=st, secs=secs)


def power_text(p):
    if not p or not p.get("have"):
        return ("POWER on AC" if p and p.get("ac") else "POWER no battery found"), 0
    bar = "▓" * (p["pct"] // 20) + "░" * (5 - p["pct"] // 20)
    t = "BATT %s %d%% " % (bar, p["pct"])
    if p["st"] == "discharging":
        t += "%s left" % hm(p["secs"]) if p["secs"] else "on battery"
        return t, (2 if p["pct"] < 20 else 0)
    if p["st"] == "charging":
        return t + "charging" + (" (%s)" % hm(p["secs"]) if p["secs"] else ""), 1
    return t + "on AC", 1


# ---------- satellites (simple orbit math from TLEs; good for "when's the next pass") ----------
MU, RE, J2 = 398600.4418, 6378.137, 1.08262668e-3


class Sat:
    def __init__(self, name, l1, l2):
        self.name = name
        yy = int(l1[18:20])
        yr = 2000 + yy if yy < 57 else 1900 + yy
        self.epoch = calendar.timegm((yr, 1, 1, 0, 0, 0)) + (float(l1[20:32]) - 1) * 86400
        self.ndot = float(l1[33:43])
        self.inc = math.radians(float(l2[8:16]))
        self.raan = math.radians(float(l2[17:25]))
        self.ecc = float("0." + l2[26:33].strip())
        self.argp = math.radians(float(l2[34:42]))
        self.m0 = math.radians(float(l2[43:51]))
        n = float(l2[52:63]) * 2 * math.pi / 86400
        self.a = (MU / n ** 2) ** (1 / 3)
        p = self.a * (1 - self.ecc ** 2)
        k = 1.5 * J2 * (RE / p) ** 2
        ci = math.cos(self.inc)
        self.raan_dot = -k * n * ci
        self.argp_dot = 0.5 * k * n * (5 * ci * ci - 1)
        self.m_dot = n * (1 + 0.5 * k * math.sqrt(1 - self.ecc ** 2) * (3 * ci * ci - 1))

    def ecef(self, t):
        dt = t - self.epoch
        days = dt / 86400.0
        M = (self.m0 + self.m_dot * dt + 2 * math.pi * self.ndot * days * days) % (2 * math.pi)
        e = self.ecc
        E = M
        for _ in range(8):
            E = E - (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
        xo, yo = self.a * (math.cos(E) - e), self.a * math.sqrt(1 - e * e) * math.sin(E)
        w, om, i = self.argp + self.argp_dot * dt, self.raan + self.raan_dot * dt, self.inc
        xp, yp = xo * math.cos(w) - yo * math.sin(w), xo * math.sin(w) + yo * math.cos(w)
        X = xp * math.cos(om) - yp * math.cos(i) * math.sin(om)
        Y = xp * math.sin(om) + yp * math.cos(i) * math.cos(om)
        Z = yp * math.sin(i)
        th = math.radians((280.46061837 + 360.98564736629 * (t / 86400.0 + 2440587.5 - 2451545.0)) % 360)
        return X * math.cos(th) + Y * math.sin(th), -X * math.sin(th) + Y * math.cos(th), Z

    def elevation(self, t, obs, up):
        x, y, z = self.ecef(t)
        rx, ry, rz = x - obs[0], y - obs[1], z - obs[2]
        d = math.sqrt(rx * rx + ry * ry + rz * rz)
        return math.degrees(math.asin((rx * up[0] + ry * up[1] + rz * up[2]) / d))


def observer(lat, lon, alt_km=0.1):
    f = 1 / 298.257223563
    e2 = f * (2 - f)
    la, lo = math.radians(lat), math.radians(lon)
    N = RE / math.sqrt(1 - e2 * math.sin(la) ** 2)
    obs = ((N + alt_km) * math.cos(la) * math.cos(lo), (N + alt_km) * math.cos(la) * math.sin(lo),
           (N * (1 - e2) + alt_km) * math.sin(la))
    return obs, (math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la))


def load_sats():
    want = [l.strip().upper() for l in read_lines(SATS) if l.strip() and not l.startswith("#")] or DEFAULT_SATS
    lines = [l.rstrip() for l in read_lines(TLE, 5000) if l.strip()]
    found = {}
    for i in range(len(lines) - 2):
        if lines[i + 1].startswith("1 ") and lines[i + 2].startswith("2 "):
            nm = lines[i].strip().upper()
            if nm in want:
                try:
                    found[nm] = Sat(nm, lines[i + 1], lines[i + 2])
                except (ValueError, IndexError):
                    pass
    return [found[w] for w in want if w in found]


def find_passes(sats, lat, lon, now, hours=24, min_el=10, step=20):
    obs, up = observer(lat, lon)
    out = []
    end = now + hours * 3600
    for s in sats:
        t, inp, aos, mx, tmx = now, False, now, -90, now
        while t < end:
            e = s.elevation(t, obs, up)
            if e > 0:
                if not inp:
                    inp, aos, mx, tmx = True, t, e, t
                elif e > mx:
                    mx, tmx = e, t
            elif inp:
                inp = False
                if mx >= min_el:
                    out.append(dict(sat=s.name, aos=aos, tmax=tmx, los=t, el=mx))
            t += step
        if inp and mx >= min_el:
            out.append(dict(sat=s.name, aos=aos, tmax=tmx, los=end, el=mx))
    return sorted(out, key=lambda p: p["aos"])


def short(n):
    return n.split(" (")[0]


TLE_GROUPS = ["weather", "stations"]
TLE_STATE = GB + "/tle-state.json"      # when each group was last downloaded / tried (shared by every tab)
TLE_URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP=%s&FORMAT=json"      # the newer format (CelesTrak is retiring plain TLE text)
TLE_URL_OLD = "https://celestrak.org/NORAD/elements/gp.php?GROUP=%s&FORMAT=tle"    # used only if the newer format can't be read


def net_reason(ex):
    """Turn a download error into plain words."""
    import urllib.error
    if isinstance(ex, urllib.error.HTTPError):
        return "the server refused (error %d)" % ex.code
    r = getattr(ex, "reason", ex)
    t = str(r)
    if isinstance(r, socket.gaierror) or "name resolution" in t or "not known" in t or "No address" in t:
        return "no internet (can't look up the server's name)"
    if isinstance(r, (socket.timeout, TimeoutError)) or "timed out" in t:
        return "the server didn't answer (timed out)"
    if "Network is unreachable" in t or "No route" in t:
        return "no internet (network unreachable)"
    if "CERTIFICATE" in t.upper():
        return "a security certificate problem (is the clock right?)"
    return t[:60] or ex.__class__.__name__


# ---------- program updates (public edition): new releases on GitHub ----------
UPD_REPO = "BubsGarage/go-bag-command"
UPD_DIR = os.path.expanduser("~/.cache/gobag/update")
UPD_EVERY = 24 * 3600                                   # the automatic check runs at most once a day


def version_tuple(v):
    """'v5.61' -> (5, 61). Anything after the numbers (like '-beta') is ignored."""
    m = re.match(r"\D*([\d.]+)", v or "")
    return tuple(int(x) for x in m.group(1).split(".") if x) if m else ()


def newer_version(a, b):
    """True if version a is newer than version b. 5.61 > 5.60, 5.60 == 5.60.0."""
    x, y = list(version_tuple(a)), list(version_tuple(b))
    n = max(len(x), len(y))
    return x + [0] * (n - len(x)) > y + [0] * (n - len(y))


def latest_release():
    """Ask GitHub for the newest published release (drafts and pre-releases are left out).
    Returns dict(version, tag, notes, page, assets={name: url}). Only reads; sends nothing about you."""
    req = urllib.request.Request("https://api.github.com/repos/%s/releases/latest" % UPD_REPO,
                                 headers={"User-Agent": "GoBagCommand/%s (%s)" % (VERSION, CONTACT_EMAIL),
                                          "Accept": "application/vnd.github+json"})
    d = json.loads(urllib.request.urlopen(req, timeout=12).read(1 << 20))
    tag = d.get("tag_name") or ""
    if not version_tuple(tag):
        raise ValueError("the newest release has no version number")
    return dict(version=".".join(str(n) for n in version_tuple(tag)), tag=tag, notes=(d.get("body") or "").strip(),
                page=d.get("html_url") or "https://github.com/%s/releases/latest" % UPD_REPO,
                assets={a.get("name", ""): a.get("browser_download_url", "") for a in d.get("assets") or []})


def check_for_update():
    """Returns the newest release if it's newer than this one, else None. Remembers what it found."""
    r = latest_release()
    save_settings(upd_last=time.time(), upd_ver=r["version"])
    return r if newer_version(r["version"], VERSION) else None


def download_update(r):
    """Download the release's installer and its .sha256 file, check they match, return the installer's path."""
    name = "gobag-public-setup.sh"
    raw = "https://raw.githubusercontent.com/%s/%s/" % (UPD_REPO, urllib.parse.quote(r["tag"]))
    os.makedirs(UPD_DIR, exist_ok=True)
    got = {}
    for f in (name, name + ".sha256"):
        url = r["assets"].get(f) or raw + f              # attached to the release, or else the file in the repo at that tag
        req = urllib.request.Request(url, headers={"User-Agent": "GoBagCommand/%s (%s)" % (VERSION, CONTACT_EMAIL)})
        got[f] = urllib.request.urlopen(req, timeout=60).read(64 << 20)
    want = got[name + ".sha256"].decode("ascii", "ignore").split()
    have = hashlib.sha256(got[name]).hexdigest()
    if not want or want[0].lower() != have:
        raise ValueError("the download doesn't match its checksum - try again later")
    if not got[name].startswith(b"#!") or b"Go Bag Command" not in got[name][:2000]:
        raise ValueError("that doesn't look like the Go Bag Command installer")
    path = os.path.join(UPD_DIR, name)
    with open(path, "wb") as fh:
        fh.write(got[name])
    os.chmod(path, 0o755)
    return path


def _tle_checksum(line):
    return sum(int(c) if c.isdigit() else (1 if c == "-" else 0) for c in line[:68]) % 10


def omm_to_tle(d):
    """One CelesTrak JSON record (OMM) -> (name, line1, line2) in the fixed-column layout the rest of the program reads.
    The catalog number is not used by the pass maths, so a 6-digit number is simply cut to its last 5 digits."""
    ep = d["EPOCH"].split("+")[0].rstrip("Z")
    t = time.strptime(ep.split(".")[0], "%Y-%m-%dT%H:%M:%S")
    frac = float("0." + ep.split(".")[1]) if "." in ep else 0.0
    day = t.tm_yday + (t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec + frac) / 86400.0
    cat = int(d.get("NORAD_CAT_ID") or 0) % 100000
    ndot = float(d.get("MEAN_MOTION_DOT") or 0)
    nd = ("%.8f" % abs(ndot)).lstrip("0")                                 # ".00001234"
    ndds = "%s%s" % ("-" if ndot < 0 else " ", nd)
    bs = float(d.get("BSTAR") or 0)
    if bs == 0:
        bstar = " 00000-0"
    else:
        ex = int(math.floor(math.log10(abs(bs)))) + 1
        man = int(round(abs(bs) / 10 ** ex * 100000))
        if man >= 100000:
            man, ex = man // 10, ex + 1
        bstar = "%s%05d%+d" % ("-" if bs < 0 else " ", man, ex)
    l1 = "1 %05dU %-8s %02d%012.8f %s  00000-0 %s 0 %4d" % (cat, "00000A", t.tm_year % 100, day, ndds, bstar, int(d.get("ELEMENT_SET_NO") or 999) % 10000)
    l1 = l1[:68].ljust(68)
    l2 = "2 %05d %8.4f %8.4f %07d %8.4f %8.4f %11.8f%5d" % (
        cat, float(d["INCLINATION"]), float(d["RA_OF_ASC_NODE"]), int(round(float(d["ECCENTRICITY"]) * 1e7)),
        float(d["ARG_OF_PERICENTER"]), float(d["MEAN_ANOMALY"]), float(d["MEAN_MOTION"]), int(d.get("REV_AT_EPOCH") or 0) % 100000)
    l2 = l2[:68].ljust(68)
    return d["OBJECT_NAME"].strip(), l1 + str(_tle_checksum(l1)), l2 + str(_tle_checksum(l2))


def parse_orbits(text):
    """Orbit data from CelesTrak as JSON (new) or plain TLE text (old) -> {name: (name, line1, line2)}."""
    t = text.lstrip()
    if t.startswith("["):
        out = {}
        for d in json.loads(t):
            try:
                nm, a, b = omm_to_tle(d)
                out[nm] = (nm, a, b)
            except (KeyError, ValueError, TypeError, IndexError):
                continue
        return out
    return tle_entries(text)


def tle_entries(text):
    out, lines = {}, [l.rstrip() for l in text.replace("\r", "").splitlines() if l.strip()]
    for i in range(len(lines) - 2):
        if lines[i + 1].startswith("1 ") and lines[i + 2].startswith("2 ") and not lines[i].startswith(("1 ", "2 ")):
            out[lines[i].strip()] = (lines[i].strip(), lines[i + 1], lines[i + 2])
    return out


def fetch_tle(force=False):
    """Download satellite orbits from CelesTrak, following its rules: each group changes once every 2 hours,
    so never ask for it again sooner, and stop at the first refusal. New orbits are merged into ~/gobag/tle.txt,
    so a failed download never throws away the data you already have.
    Returns dict(n=satellites on hand, got=groups downloaded, current=groups already up to date, err=reason)."""
    import urllib.error
    st = read_json(TLE_STATE) or {}
    now = time.time()
    have = tle_entries("\n".join(read_lines(TLE, 100000)))
    got, current, err = 0, 0, ""
    if not force and any(now - i.get("try", 0) < 3600 and i.get("ok", 0) < i.get("try", 0) for i in st.values()):
        return dict(n=len(have), got=0, current=0, err="", waited=True)    # a try failed within the hour - wait
    for g in TLE_GROUPS:
        info = st.setdefault(g, {})
        if have and now - info.get("ok", 0) < 7200:
            current += 1                                  # already have this cycle's data
            continue
        if not force and now - info.get("try", 0) < 3600:
            continue                                      # tried within the hour - don't pester CelesTrak
        info["try"] = now
        try:
            req = urllib.request.Request(TLE_URL % g, headers={"User-Agent": "GoBagCommand/%s (%s)" % (VERSION, CONTACT_EMAIL)})
            raw = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "ignore")
            try:
                new = parse_orbits(raw)
            except ValueError:                            # the newer format couldn't be read: fall back to the old one, once
                req = urllib.request.Request(TLE_URL_OLD % g, headers={"User-Agent": "GoBagCommand/%s (%s)" % (VERSION, CONTACT_EMAIL)})
                new = parse_orbits(urllib.request.urlopen(req, timeout=15).read().decode("ascii", "ignore"))
            if not new:
                err = "CelesTrak sent no orbit data"
                break
            have.update(new)
            info["ok"] = now
            got += 1
        except urllib.error.HTTPError as ex:
            try:
                body = ex.read(400).decode("utf-8", "ignore")
            except Exception:
                body = ""
            if "has not updated" in body:                 # "GP data has not updated since your last successful download"
                if have:
                    info["ok"] = now
                    current += 1
                    continue
                err = "CelesTrak says this connection already downloaded it - try again in 2 hours"
            else:
                err = ("CelesTrak is having trouble (error %d) - try again later" if ex.code >= 500 else
                       "CelesTrak refused the download (error %d) - try again later") % ex.code
            break
        except Exception as ex:
            err = "couldn't reach CelesTrak: " + net_reason(ex)
            break
    os.makedirs(GB, exist_ok=True)
    if got:
        tmp = TLE + ".new"
        open(tmp, "w").write("\n".join("\n".join(e) for e in have.values()) + "\n")
        os.replace(tmp, TLE)
    try:
        json.dump(st, open(TLE_STATE, "w"))
    except OSError:
        pass
    return dict(n=len(have), got=got, current=current, err=err)


# ---------- NOAA weather radio alert listener (needs rtl_fm + multimon-ng) ----------
EVENTS = {"TOR": "TORNADO WARNING", "SVR": "SEVERE THUNDERSTORM WARNING", "FFW": "FLASH FLOOD WARNING",
          "FFA": "Flash Flood Watch", "FLW": "Flood Warning", "FLA": "Flood Watch", "SVA": "Severe Thunderstorm Watch",
          "TOA": "Tornado Watch", "SMW": "SPECIAL MARINE WARNING", "EWW": "EXTREME WIND WARNING", "HWW": "HIGH WIND WARNING",
          "HWA": "High Wind Watch", "WSW": "Winter Storm Warning", "BZW": "BLIZZARD WARNING", "FRW": "FIRE WARNING",
          "RFW": "RED FLAG WARNING", "CFW": "Coastal Flood Warning", "TSW": "TSUNAMI WARNING", "TSA": "Tsunami Watch",
          "EAN": "EMERGENCY ACTION NOTIFICATION", "CEM": "CIVIL EMERGENCY", "EVI": "EVACUATION IMMEDIATE",
          "LAE": "Local Area Emergency", "SPW": "SHELTER IN PLACE", "NUW": "NUCLEAR POWER PLANT WARNING",
          "RHW": "RADIOLOGICAL HAZARD WARNING", "HMW": "HAZARDOUS MATERIALS WARNING", "CDW": "CIVIL DANGER WARNING",
          "LEW": "LAW ENFORCEMENT WARNING", "DSW": "DUST STORM WARNING", "SVS": "Severe Weather Statement",
          "SPS": "Special Weather Statement", "RWT": "weekly test", "RMT": "monthly test", "NPT": "national test",
          "DMO": "practice/demo", "AVW": "AVALANCHE WARNING", "VOW": "VOLCANO WARNING"}
ZC = re.compile(r"ZCZC-(\w{3})-(\w{3})-([\d-]+)\+(\d{4})-(\d{7})-([^-]*)")


WX_ALERT_FREQ = 162.550                    # NOAA Weather Radio channel for alerts (WX4)
WX_ALERT_RATE = 12000                     # narrow band: 12.5 kHz channel (multimon-ng gets it resampled to 22050)


def wx_alert_freq():
    f = settings().get("wx_freq")
    if f is None or (not PUBLIC and f in (162.4, 162.400)):       # the old default -> the usual channel
        save_settings(wx_freq=WX_ALERT_FREQ)
        f = WX_ALERT_FREQ
    return float(f)


def resample_relay(src, dst, rin=WX_ALERT_RATE, rout=22050):
    """Pass 16-bit sound from src to dst, converting the sample rate (straight-line in-between samples)."""
    import array
    step, pos, prev, odd = rin / float(rout), 0.0, 0, b""
    try:
        while True:
            data = src.read(4800)
            if not data:
                break
            data = odd + data
            cut = len(data) // 2 * 2
            data, odd = data[:cut], data[cut:]
            a = array.array("h")
            a.frombytes(data)
            buf = [prev] + a.tolist()
            n = len(buf) - 1
            out = array.array("h")
            while pos < n:
                i = int(pos)
                out.append(int(buf[i] + (buf[i + 1] - buf[i]) * (pos - i)))
                pos += step
            pos -= n
            prev = buf[-1]
            dst.write(out.tobytes())
            dst.flush()
    except (OSError, ValueError):
        pass
    finally:
        try:
            dst.close()
        except OSError:
            pass


def eas_pipeline(freq, **kw):
    """rtl_fm (narrow band FM) -> resampler -> multimon-ng EAS decoder. Returns (rtl_fm, multimon-ng); read lines from the 2nd."""
    rtl = subprocess.Popen(["rtl_fm", "-f", "%d" % round(freq * 1e6), "-M", "fm", "-s", str(WX_ALERT_RATE), "-E", "dc", "-"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=kw.pop("rtl_err", subprocess.DEVNULL), **kw)
    mm = subprocess.Popen(["multimon-ng", "-t", "raw", "-a", "EAS", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, **kw)
    threading.Thread(target=resample_relay, args=(rtl.stdout, mm.stdin), daemon=True).start()
    return rtl, mm


class WX:
    def __init__(self):
        self.on, self.procs, self.alerts, self.err, self.freq = False, [], [], "", WX_ALERT_FREQ

    def start(self, freq):
        if not (shutil.which("rtl_fm") and shutil.which("multimon-ng")):
            return False, "Need rtl_fm and multimon-ng:  sudo apt install multimon-ng rtl-sdr"
        self.freq = freq
        p1, p2 = eas_pipeline(freq)
        self.procs, self.on = [p1, p2], True
        threading.Thread(target=self.reader, args=(p2,), daemon=True).start()
        return True, "Listening for weather alerts on %.4f MHz (narrow band)" % freq

    def stop(self):
        self.on = False
        for p in self.procs:
            try:
                p.terminate()
            except OSError:
                pass
        self.procs = []

    def reader(self, p2):
        for line in p2.stdout:
            line = line.decode("latin-1", "replace") if isinstance(line, bytes) else line
            m = ZC.search(line)
            if not m:
                continue
            org, ev, _, dur, _, stn = m.groups()
            a = dict(t=time.time(), code=ev, name=EVENTS.get(ev, ev), stn=stn.strip(), org=org)
            if self.alerts and self.alerts[-1]["code"] == ev and a["t"] - self.alerts[-1]["t"] < 120:
                continue   # the radio repeats each alert 3 times
            self.alerts.append(a)
            same_note(line, self.freq, "Weather Alerts monitor")
            try:
                os.makedirs(GB, exist_ok=True)
                open(ALERTLOG, "a").write("%s  %s  %s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), ev, a["name"], a["stn"]))
            except OSError:
                pass
        if self.on:
            self.on, self.err = False, "Weather listener stopped (SDR busy or unplugged?)"

    def active(self, secs=900):
        for a in reversed(self.alerts):
            if a["code"] in ("RWT", "RMT", "DMO", "NPT"):
                continue
            if time.time() - a["t"] < secs:
                return a
        return None


# ---------- backup ----------
BACKUP_PATHS = ["~/direwolf-aprs.conf", "~/direwolf-packet.conf", "~/adsb*.sh", "~/adsb.Caddyfile", "~/hotspot-*.sh",
                "~/offline-maps", "~/gobag", "~/.config/gobag", "~/.config/pat", "~/.wl2k", "~/.config/WSJT-X.ini",
                "~/.local/share/WSJT-X", "~/.fldigi", "~/.config/autostart", "~/Desktop/*.desktop", "~/Folders",
                "~/.local/share/icons/folder-icons", "~/zim/launch-library.sh", "~/linbpq*", "~/bpq*", "~/*.sh"]
SKIP_EXT = (".pmtiles", ".zim", ".iso", ".img", ".log", ".pyc")


BACKUP_WHEN = [("daily", "Every day"), ("weekly", "Every week (Sunday)"), ("start", "When Go Bag Command starts (once a day at most)"),
               ("off", "Only when I press Back Up Now")]


def backup_due(st):
    """Should a catch-up backup run now (used when the program starts)?"""
    when = st.get("backup_when", "daily")
    if not st.get("autobackup", True) or when == "off":
        return False
    lb = st.get("last_backup")
    return not lb or time.time() - lb["t"] > (7 * 86400 if when == "weekly" else 86400)


def backup_apply_schedule():
    """Write (or remove) this user's crontab line to match the Backup Setup screen. Safe to run any time."""
    st = settings()
    when = st.get("backup_when", "daily")
    try:
        h, m = [int(x) for x in str(st.get("backup_time", "02:30")).split(":")]
    except ValueError:
        h, m = 2, 30
    try:
        cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=10).stdout
        keep = [l for l in cur.splitlines() if "gobag.py --backup" not in l]
        if st.get("autobackup", True) and when in ("daily", "weekly"):
            keep.append("%d %d * * %s %s %s --backup >/dev/null 2>&1" % (
                m, h, "*" if when == "daily" else "0", shlex.quote(sys.executable), shlex.quote(os.path.abspath(__file__))))
        subprocess.run(["crontab", "-"], input="\n".join(keep) + "\n", text=True, capture_output=True, timeout=10)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def backup_target():
    chosen = (settings().get("backup_dir") or "").strip()
    if chosen:
        d = os.path.expanduser(chosen)
        try:
            os.makedirs(d, exist_ok=True)
            if os.access(d, os.W_OK):
                return d, "your folder (%s)" % chosen
        except OSError:
            pass                                       # e.g. the USB stick is not plugged in: fall through to the automatic place
    user = os.environ.get("USER", "")
    for base in ("/media/" + user, "/run/media/" + user):
        for d in sorted(glob.glob(base + "/*")):
            if os.path.isdir(d) and os.access(d, os.W_OK):
                return d + "/GoBagBackups", "USB stick"
    return HOME + "/Backups", "this laptop (Backups folder)"


def do_backup():
    dest, where = backup_target()
    os.makedirs(dest, exist_ok=True)
    out = "%s/gobag-backup-%s.tar.gz" % (dest, time.strftime("%Y%m%d-%H%M"))

    def flt(ti):
        n = ti.name
        if n.endswith(SKIP_EXT) or "__pycache__" in n or "/.cache/" in n or "node_modules" in n or ti.size > 50_000_000:
            return None
        return ti

    with tarfile.open(out, "w:gz") as tf:
        seen = set()
        for pat in BACKUP_PATHS:
            for p in glob.glob(os.path.expanduser(pat)):
                if p in seen or not os.path.exists(p):
                    continue
                seen.add(p)
                try:
                    tf.add(p, arcname=os.path.relpath(p, HOME), filter=flt)
                except OSError:
                    pass
    old = sorted(glob.glob(dest + "/gobag-backup-*.tar.gz"))[:-max(1, int(settings().get("backup_keep", 14)))]
    for f in old:
        try:
            os.remove(f)
        except OSError:
            pass
    mb = os.path.getsize(out) / 1e6
    rec = dict(t=time.time(), where=where, path=out, mb=round(mb, 1))
    save_settings(last_backup=rec)
    return "Backup saved to %s - %.1f MB" % (where, mb)


# =====================================================================
#  APRS parsing + feeds, radar helpers, dashboard helpers
# =====================================================================
ADSB_DIR = os.environ.get("GOBAG_ADSB_DIR", "/run/readsb")
COVFILE = CFG + "/adsb_cov.json"
SOLAR = GB + "/solar.json"


def b91(s):
    return sum((ord(c) - 33) * 91 ** (len(s) - 1 - i) for i, c in enumerate(s))


POS_RE = re.compile(r"^(\d{2})([\d ]{2}\.[\d ]{2})([NS])(.)(\d{3})([\d ]{2}\.[\d ]{2})([EW])(.)(.*)$", re.S)


def pos_body(b):
    if not b:
        return None
    m = POS_RE.match(b)
    if m:
        la = int(m.group(1)) + float(m.group(2).replace(" ", "0")) / 60
        lo = int(m.group(5)) + float(m.group(6).replace(" ", "0")) / 60
        return dict(lat=-la if m.group(3) == "S" else la, lon=-lo if m.group(7) == "W" else lo,
                    sym=m.group(4) + m.group(8), comment=m.group(9)[:60])
    if len(b) >= 13 and not b[0].isdigit():
        try:
            return dict(lat=90 - b91(b[1:5]) / 380926.0, lon=-180 + b91(b[5:9]) / 190463.0, sym=b[0] + b[9], comment=b[13:][:60])
        except Exception:
            return None
    return None


def mic_e(info, dest):
    d = dest.split("-")[0]
    if len(d) < 6 or len(info) < 9:
        return None

    def dig(c):
        if "0" <= c <= "9":
            return ord(c) - 48
        if "A" <= c <= "J":
            return ord(c) - 65
        if "P" <= c <= "Y":
            return ord(c) - 80
        return 0
    try:
        digs = [dig(c) for c in d[:6]]
        lat = digs[0] * 10 + digs[1] + (digs[2] * 10 + digs[3] + digs[4] / 10 + digs[5] / 100) / 60
        if d[3] < "P":
            lat = -lat
        off = 100 if d[4] >= "P" else 0
        deg = ord(info[1]) - 28 + off
        if 180 <= deg <= 189:
            deg -= 80
        elif 190 <= deg <= 199:
            deg -= 190
        mn = ord(info[2]) - 28
        if mn >= 60:
            mn -= 60
        hu = ord(info[3]) - 28
        lon = deg + (mn + hu / 100.0) / 60
        if d[5] >= "P":
            lon = -lon
        sp = (ord(info[4]) - 28) * 10 + (ord(info[5]) - 28) // 10
        if sp >= 800:
            sp -= 800
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        return dict(lat=lat, lon=lon, sym=info[8:10] if len(info) > 9 else "", comment=info[9:][:50], speed=sp)
    except Exception:
        return None


def aprs_position(info, dest=""):
    if not info:
        return None
    t = info[0]
    name = None
    if t in "!=":
        r = pos_body(info[1:])
    elif t in "/@":
        r = pos_body(info[8:])
    elif t in "`'":
        r = mic_e(info, dest)
    elif t == ";" and len(info) > 19:
        if info[10] == "_":
            return None
        name = info[1:10].strip()
        r = pos_body(info[18:])
    else:
        return None
    if r and name:
        r["name"] = name
    if r and not (-90 <= r["lat"] <= 90 and -180 <= r["lon"] <= 180):
        return None
    return r


def kiss_frames(buf):
    frames = []
    while True:
        i = buf.find(b"\xc0")
        if i < 0:
            return frames, b""
        j = buf.find(b"\xc0", i + 1)
        if j < 0:
            return frames, buf[i:]
        raw = buf[i + 1:j]
        buf = buf[j:]
        if raw:
            frames.append(raw)


def ax25_decode(raw):
    raw = raw.replace(b"\xdb\xdc", b"\xc0").replace(b"\xdb\xdd", b"\xdb")
    if not raw or raw[0] & 0x0F != 0 or len(raw) < 17:
        return None
    ax, addrs, i = raw[1:], [], 0
    while i + 7 <= len(ax) and len(addrs) < 10:
        c = ax[i:i + 7]
        call = bytes(x >> 1 for x in c[:6]).decode("ascii", "ignore").strip()
        ssid = (c[6] >> 1) & 15
        addrs.append(call + ("-%d" % ssid if ssid else ""))
        i += 7
        if c[6] & 1:
            break
    if len(addrs) < 2 or i + 2 > len(ax):
        return None
    return addrs[1], addrs[0], ax[i + 2:].decode("latin-1")


def hav(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1, math.sqrt(a)))


def bearing(lat1, lon1, lat2, lon2):
    p1, p2, dl = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


class AprsFeed:
    """Collects APRS stations from the internet (APRS-IS) or from Direwolf over KISS."""

    def __init__(self):
        self.stations, self.mode, self.status, self.lock = {}, "internet", "idle", threading.Lock()
        self._stop, self.rx = threading.Event(), 0
        self.center = (HOME_DEFAULT[0], HOME_DEFAULT[1])
        self.call = DEFAULT_CALL

    def start(self, mode, lat, lon):
        self.stop()
        self.mode, self.center, self._stop, self.status = mode, (lat, lon), threading.Event(), "starting..."
        try:
            self.call = aprs_mycall()
        except Exception:
            self.call = DEFAULT_CALL
        threading.Thread(target=self._run_is if mode == "internet" else self._run_rf, args=(self._stop,), daemon=True).start()

    def stop(self):
        self._stop.set()

    def clear(self):
        with self.lock:
            self.stations.clear()

    def add(self, src, dest, info, via):
        if (via == "IS") != (self.mode == "internet"):
            return
        if via == "IS":
            wx_note(src, dest, info, "APRS-IS (internet)")      # weather stations for the weekly export
        r = aprs_position(info, dest)
        if not r:
            return
        key = r.get("name") or src
        r.update(call=key, src=via, t=time.time())
        with self.lock:
            self.stations[key] = r
            self.rx += 1
            if len(self.stations) > 800:
                for k in sorted(self.stations, key=lambda k: self.stations[k]["t"])[:100]:
                    del self.stations[k]

    def _run_is(self, stop):
        hp = os.environ.get("GOBAG_APRSIS", "rotate.aprs2.net:14580").split(":")
        while not stop.is_set():
            try:
                self.status = "connecting to %s..." % hp[0]
                s = socket.create_connection((hp[0], int(hp[1])), timeout=10)
                s.settimeout(3)
                lat, lon = self.center
                login = (self.call or "N0CALL").split("-")[0].upper()
                if not re.match(r"^[A-Z0-9]{3,9}$", login):
                    login = "N0CALL"
                s.sendall(("user %s pass -1 vers GoBagCommand %s filter r/%.4f/%.4f/500\r\n" % (login, VERSION, lat, lon)).encode())
                self.status = "connected to " + hp[0] + ", waiting for stations"
                buf = b""
                while not stop.is_set():
                    try:
                        chunk = s.recv(4096)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        line = line.decode("latin-1").strip()
                        if line.startswith("#"):
                            if "logresp" in line.lower() or "invalid" in line.lower() or "reject" in line.lower() or "denied" in line.lower():
                                self.status = ("connected, receive only" if "unverified" in line.lower() and "invalid" not in line.lower() else line.lstrip("# ")[:70])
                            continue
                        m = re.match(r"^([^>]+)>([^,:]+)[^:]*:(.*)$", line)
                        if m:
                            self.add(m.group(1), m.group(2), m.group(3), "IS")
                            if "waiting" in self.status or "receive only" in self.status:
                                self.status = "connected to " + hp[0]
                s.close()
                self.status = "the server hung up - reconnecting"
            except OSError as ex:
                self.status = "can't reach the APRS internet servers (%s) - retrying" % (ex.strerror or ex)[:40]
            except Exception as ex:
                self.status = "APRS internet error: %s - retrying" % str(ex)[:50]
            stop.wait(8)

    def kiss_port(self):
        try:
            m = re.search(r"^\s*KISSPORT\s+(\d+)", open(HOME + "/direwolf-aprs.conf").read(), re.M)
            return int(m.group(1)) if m else 8001
        except OSError:
            return 8001

    def _run_rf(self, stop):
        port = self.kiss_port()
        while not stop.is_set():
            try:
                s = socket.create_connection(("127.0.0.1", port), timeout=3)
                s.settimeout(3)
                self.status = "connected to Direwolf (KISS port %d)" % port
                buf = b""
                while not stop.is_set():
                    try:
                        chunk = s.recv(4096)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buf += chunk
                    frames, buf = kiss_frames(buf)
                    for f in frames:
                        d = ax25_decode(f)
                        if d:
                            self.add(d[0], d[1], d[2], "RF")
                s.close()
            except OSError:
                run = subprocess.run(["pgrep", "-f", "direwolf"], capture_output=True).returncode == 0
                self.status = ("Direwolf is running but KISS port %d is closed - add 'KISSPORT %d' to direwolf-aprs.conf" % (port, port)
                               if run else "Direwolf is not running - start APRS Mode first")
            stop.wait(5)


# ---------- map detail (approximate - for context, not navigation) ----------
COAST_W = [(37.50, -122.50), (37.00, -122.20), (36.60, -121.90), (36.00, -121.50), (35.66, -121.28), (35.37, -120.86),
           (35.17, -120.75), (34.90, -120.64), (34.58, -120.65), (34.45, -120.47), (34.40, -119.70), (34.27, -119.29),
           (34.09, -119.06), (34.03, -118.78), (34.01, -118.50), (33.90, -118.42), (33.80, -118.39), (33.74, -118.42),
           (33.71, -118.29), (33.75, -118.19), (33.70, -118.06), (33.65, -118.00), (33.60, -117.90), (33.46, -117.70),
           (33.41, -117.62), (33.19, -117.39), (33.04, -117.30), (32.85, -117.27), (32.75, -117.25), (32.67, -117.24),
           (32.53, -117.12), (32.35, -117.06), (32.05, -116.88), (31.85, -116.62), (31.72, -116.73), (31.55, -116.65),
           (31.28, -116.40), (30.48, -115.95), (30.06, -115.73), (29.42, -115.18), (28.95, -114.75), (28.40, -114.30),
           (28.00, -114.10)]
OCEAN = COAST_W + [(27.5, -114.0), (27.5, -127.5), (38.0, -127.5), (38.0, -122.6)]
GULF = [(31.75, -114.75), (31.30, -114.85), (31.02, -114.84), (30.35, -114.64), (29.80, -114.40), (28.95, -113.55),
        (28.00, -112.75), (28.00, -111.10), (28.82, -111.94), (29.50, -112.40), (30.30, -112.85), (30.85, -113.10),
        (31.31, -113.54), (31.60, -114.10), (31.80, -114.55)]
SALTON = [(33.53, -116.08), (33.48, -115.98), (33.40, -115.90), (33.30, -115.80), (33.20, -115.66), (33.12, -115.58),
          (33.10, -115.64), (33.17, -115.78), (33.25, -115.90), (33.33, -116.00), (33.42, -116.06), (33.50, -116.10)]
ISLANDS = [
    [(33.48, -118.60), (33.47, -118.53), (33.43, -118.48), (33.39, -118.42), (33.35, -118.33), (33.31, -118.30),
     (33.30, -118.33), (33.33, -118.40), (33.38, -118.48), (33.42, -118.55), (33.45, -118.60)],          # Catalina
    [(33.04, -118.60), (32.98, -118.55), (32.90, -118.47), (32.82, -118.37), (32.80, -118.36), (32.83, -118.43),
     (32.92, -118.53), (33.00, -118.60)],                                                                # San Clemente Is.
    [(34.06, -119.92), (34.07, -119.75), (34.05, -119.55), (33.97, -119.55), (33.96, -119.70), (33.97, -119.90)],  # Santa Cruz
    [(34.03, -120.24), (34.01, -120.05), (33.92, -120.05), (33.90, -120.15), (33.95, -120.24)],         # Santa Rosa
    [(34.07, -120.45), (34.05, -120.33), (34.02, -120.35), (34.03, -120.43)],                            # San Miguel
    [(33.28, -119.57), (33.25, -119.43), (33.22, -119.45), (33.24, -119.55)],                            # San Nicolas
]
MEX_BORDER = [(32.534, -117.123), (32.58, -116.63), (32.67, -115.50), (32.72, -114.72), (32.49, -114.81), (31.33, -111.07)]
STATE_LINE = [(32.72, -114.72), (33.03, -114.52), (33.41, -114.72), (33.60, -114.53), (34.12, -114.41), (34.30, -114.14),
              (34.87, -114.63), (35.00, -114.63), (36.00, -115.97), (37.00, -117.31)]
ROADS = {
    "I-5": [(32.54, -117.03), (32.72, -117.16), (32.88, -117.22), (32.96, -117.24), (33.05, -117.29), (33.15, -117.33),
            (33.20, -117.37), (33.38, -117.58), (33.43, -117.62), (33.60, -117.67), (33.68, -117.79), (33.76, -117.88),
            (33.83, -117.93), (34.05, -118.22), (34.19, -118.33), (34.40, -118.56), (34.80, -118.87)],
    "I-15": [(32.77, -117.12), (32.91, -117.11), (33.12, -117.09), (33.49, -117.15), (33.67, -117.33), (33.88, -117.56),
             (34.07, -117.53), (34.30, -117.45), (34.54, -117.30), (34.89, -117.02), (35.26, -116.08), (35.61, -115.39),
             (36.17, -115.17)],
    "I-8": [(32.76, -117.22), (32.77, -117.12), (32.80, -116.96), (32.83, -116.77), (32.83, -116.53), (32.63, -116.19),
            (32.74, -115.99), (32.78, -115.56), (32.70, -114.63)],
    "I-10": [(34.02, -118.49), (34.04, -118.23), (34.07, -117.93), (34.06, -117.60), (34.07, -117.28), (33.92, -116.88),
             (33.88, -116.60), (33.72, -116.22), (33.66, -115.72), (33.61, -114.60)],
    "SR-78": [(33.18, -117.35), (33.19, -117.24), (33.14, -117.17), (33.12, -117.08), (33.04, -116.87), (33.08, -116.60),
              (32.98, -115.53)],
}
CITIES = [  # (name, lat, lon, tier)  tier 1 = shown at every zoom, 3 = only when zoomed in
    ("San Diego", 32.716, -117.161, 1), ("Los Angeles", 34.052, -118.244, 1), ("Tijuana", 32.515, -117.038, 1),
    ("Riverside", 33.981, -117.376, 1), ("Palm Springs", 33.830, -116.545, 1), ("El Centro", 32.792, -115.563, 1),
    ("Yuma", 32.693, -114.628, 1), ("Ensenada", 31.867, -116.596, 1), ("Mexicali", 32.625, -115.452, 1),
    ("Las Vegas", 36.170, -115.140, 1), ("Santa Barbara", 34.421, -119.698, 1), ("Bakersfield", 35.373, -119.019, 1),
    ("Barstow", 34.896, -117.017, 1), ("Blythe", 33.610, -114.596, 1),
    ("Oceanside", 33.196, -117.380, 2), ("Escondido", 33.119, -117.086, 2), ("Temecula", 33.494, -117.148, 2),
    ("San Bernardino", 34.108, -117.290, 2), ("Long Beach", 33.770, -118.194, 2), ("Santa Ana", 33.746, -117.868, 2),
    ("Ontario", 34.063, -117.651, 2), ("Hemet", 33.748, -116.972, 2), ("Indio", 33.721, -116.216, 2),
    ("Victorville", 34.536, -117.293, 2), ("Lancaster", 34.687, -118.154, 2), ("Oxnard", 34.198, -119.177, 2),
    ("Avalon", 33.343, -118.328, 2), ("El Cajon", 32.795, -116.963, 2), ("Chula Vista", 32.640, -117.084, 2),
    ("Ramona", 33.042, -116.868, 2), ("Julian", 33.079, -116.602, 2), ("Borrego Springs", 33.256, -116.375, 2),
    ("Lake Havasu", 34.484, -114.323, 2), ("San Felipe", 31.025, -114.841, 2),
    ("San Marcos", 33.143, -117.166, 3), ("Carlsbad", 33.158, -117.351, 3), ("Vista", 33.200, -117.243, 3),
    ("Fallbrook", 33.376, -117.251, 3), ("Poway", 32.963, -117.036, 3), ("Encinitas", 33.037, -117.292, 3),
    ("Valley Center", 33.218, -117.034, 3), ("Murrieta", 33.554, -117.214, 3)]
AIRPORTS = [("KSAN", 32.734, -117.190), ("KCRQ", 33.128, -117.280), ("KNKX", 32.868, -117.143), ("KMYF", 32.816, -117.140),
            ("KSEE", 32.826, -116.972), ("KNZY", 32.699, -117.215), ("KSDM", 32.572, -116.980), ("KRNM", 33.039, -116.915),
            ("KOKB", 33.219, -117.350), ("KNFG", 33.301, -117.355), ("KF70", 33.574, -117.129), ("KSNA", 33.676, -117.868),
            ("KLGB", 33.818, -118.152), ("KLAX", 33.942, -118.409), ("KONT", 34.056, -117.601), ("KPSP", 33.830, -116.507),
            ("KTRM", 33.627, -116.160), ("KIPL", 32.834, -115.579), ("KNJK", 32.829, -115.672), ("KRAL", 33.952, -117.445),
            ("KRIV", 33.881, -117.259), ("MMTJ", 32.541, -116.970), ("KNUC", 33.023, -118.589), ("KAVX", 33.405, -118.416),
            ("KBUR", 34.201, -118.359), ("KVNY", 34.210, -118.490), ("KNTD", 34.120, -119.121), ("KYUM", 32.657, -114.606),
            ("KBLH", 33.619, -114.717)]


MAJOR_AIRPORTS = {"KSAN", "KLAX", "KONT", "KPSP", "KSNA", "KLGB", "KBUR", "MMTJ", "KYUM", "KIPL"}
REGIONS = [("MEXICO", 31.70, -115.90), ("ARIZONA", 33.30, -113.60), ("NEVADA", 35.90, -115.50)]


# ---------- US-wide map data: downloaded once (Natural Earth, public domain) so the maps work anywhere, not just Southern California ----------
STATE_INFO = [('AL', 'Alabama', 32.8, -86.83), ('AK', 'Alaska', 64.07, -152.28), ('AZ', 'Arizona', 34.27, -111.66), ('AR', 'Arkansas', 34.89, -92.44), ('CA', 'California', 37.18, -119.47), ('CO', 'Colorado', 38.99, -105.55), ('CT', 'Connecticut', 41.62, -72.73), ('DE', 'Delaware', 38.99, -75.51), ('DC', 'District of Columbia', 38.9, -77.03), ('FL', 'Florida', 28.63, -82.45), ('GA', 'Georgia', 32.64, -83.44), ('HI', 'Hawaii', 20.29, -156.37), ('ID', 'Idaho', 44.35, -114.61), ('IL', 'Illinois', 40.04, -89.2), ('IN', 'Indiana', 39.89, -86.28), ('IA', 'Iowa', 42.08, -93.5), ('KS', 'Kansas', 38.49, -98.38), ('KY', 'Kentucky', 37.53, -85.3), ('LA', 'Louisiana', 31.07, -92.0), ('ME', 'Maine', 45.37, -69.24), ('MD', 'Maryland', 39.05, -76.79), ('MA', 'Massachusetts', 42.26, -71.81), ('MI', 'Michigan', 44.35, -85.41), ('MN', 'Minnesota', 46.28, -94.31), ('MS', 'Mississippi', 32.74, -89.67), ('MO', 'Missouri', 38.35, -92.46), ('MT', 'Montana', 47.05, -109.64), ('NE', 'Nebraska', 41.54, -99.8), ('NV', 'Nevada', 39.33, -116.63), ('NH', 'New Hampshire', 43.68, -71.58), ('NJ', 'New Jersey', 40.19, -74.67), ('NM', 'New Mexico', 34.41, -106.11), ('NY', 'New York', 42.95, -75.53), ('NC', 'North Carolina', 35.56, -79.39), ('ND', 'North Dakota', 47.45, -100.47), ('OH', 'Ohio', 40.29, -82.79), ('OK', 'Oklahoma', 35.59, -97.49), ('OR', 'Oregon', 43.93, -120.56), ('PA', 'Pennsylvania', 40.88, -77.8), ('RI', 'Rhode Island', 41.68, -71.51), ('SC', 'South Carolina', 33.91, -80.9), ('SD', 'South Dakota', 44.44, -100.23), ('TN', 'Tennessee', 35.86, -86.35), ('TX', 'Texas', 31.48, -99.33), ('UT', 'Utah', 39.31, -111.67), ('VT', 'Vermont', 44.07, -72.67), ('VA', 'Virginia', 37.52, -78.85), ('WA', 'Washington', 47.38, -120.45), ('WV', 'West Virginia', 38.64, -80.62), ('WI', 'Wisconsin', 44.62, -89.99), ('WY', 'Wyoming', 42.99, -107.55)]
MAPDATA_FILE = GB + "/mapdata.json"
NE_BASE = os.environ.get("GOBAG_NE_BASE", "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/")
NE_FILES = {"coast": "ne_10m_coastline.geojson", "states": "ne_10m_admin_1_states_provinces_lines.geojson",
            "borders": "ne_10m_admin_0_boundary_lines_land.geojson", "places": "ne_10m_populated_places_simple.geojson",
            "airports": "ne_10m_airports.geojson"}
COUNTY_URL = os.environ.get("GOBAG_COUNTY_URL", "https://www2.census.gov/geo/docs/reference/codes2020/national_county2020.txt")
NA_BOX = (5.0, 75.0, -170.0, -50.0)                 # south, north, west, east: the United States, Canada and Mexico
_MD = {"mt": None, "d": None}


def state_ll(text):
    """A state's middle (for repeater files with no coordinates): 'CA', 'California' -> (lat, lon) or None."""
    t = (text or "").strip().lower()
    for ab, nm, la, lo in STATE_INFO:
        if t == ab.lower() or t == nm.lower():
            return (la, lo)
    return None


def _ne_get(name, timeout=120):
    req = urllib.request.Request(NE_BASE + name, headers={"User-Agent": "GoBagCommand/%s (%s)" % (VERSION, CONTACT_EMAIL)})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _ne_lines(j, box=NA_BOX):
    """GeoJSON lines -> [[(lat, lon), ...]] inside the box, thinned to about one point per km and rounded."""
    out = []
    for f in j.get("features", []):
        g = f.get("geometry") or {}
        parts = g.get("coordinates") if g.get("type") == "MultiLineString" else [g.get("coordinates")] if g.get("type") == "LineString" else []
        for part in parts or []:
            run, last = [], None
            for pt in part:
                lo, la = pt[0], pt[1]
                if box[0] <= la <= box[1] and box[2] <= lo <= box[3]:
                    if last is None or abs(la - last[0]) + abs(lo - last[1]) >= 0.01:
                        run.append((round(la, 3), round(lo, 3)))
                        last = (la, lo)
                else:
                    if len(run) > 1:
                        out.append(run)
                    run, last = [], None
            if len(run) > 1:
                out.append(run)
    return out


def build_mapdata(say=print):
    """Download the map files and keep a small version at ~/gobag/mapdata.json. Safe to run again; a failed part is just left out."""
    d, notes = {}, []
    for key in ("coast", "states", "borders"):
        try:
            d[key] = _ne_lines(_ne_get(NE_FILES[key]))
        except Exception as ex:
            notes.append("%s lines: %s" % (key, net_reason(ex) if isinstance(ex, OSError) else str(ex)[:40]))
    try:
        cities = []
        for f in _ne_get(NE_FILES["places"]).get("features", []):
            p, g = f.get("properties") or {}, f.get("geometry") or {}
            a3, pop = p.get("adm0_a3"), p.get("pop_max") or 0
            if a3 not in ("USA", "CAN", "MEX") or g.get("type") != "Point" or pop < (20000 if a3 == "USA" else 150000):
                continue
            nm = (p.get("nameascii") or p.get("name") or "").strip()
            lo, la = g["coordinates"][0], g["coordinates"][1]
            if nm and NA_BOX[0] <= la <= NA_BOX[1] and NA_BOX[2] <= lo <= NA_BOX[3]:
                cities.append((nm[:22], round(la, 3), round(lo, 3), 1 if pop >= 1000000 else 2 if pop >= 250000 else 3, int(pop)))
        cities.sort(key=lambda c: (c[3], -c[4]))
        d["cities"] = [c[:4] for c in cities]
    except Exception as ex:
        notes.append("places: " + (net_reason(ex) if isinstance(ex, OSError) else str(ex)[:40]))
    try:
        ap = []
        for f in _ne_get(NE_FILES["airports"]).get("features", []):
            p, g = f.get("properties") or {}, f.get("geometry") or {}
            code = (p.get("gps_code") or "").strip()
            if len(code) < 3 and (p.get("iata_code") or "").strip():
                code = "K" + p["iata_code"].strip() if len(p["iata_code"].strip()) == 3 else ""
            lo, la = (g.get("coordinates") or [None, None])[:2]
            if code and la is not None and NA_BOX[0] <= la <= NA_BOX[1] and NA_BOX[2] <= lo <= NA_BOX[3] and p.get("type") in ("major", "mid", "major and military", "mid and military"):
                ap.append((code, round(la, 3), round(lo, 3), 1 if str(p.get("type")).startswith("major") else 0))
        d["airports"] = ap
    except Exception as ex:
        notes.append("airports: " + (net_reason(ex) if isinstance(ex, OSError) else str(ex)[:40]))
    try:
        req = urllib.request.Request(COUNTY_URL, headers={"User-Agent": "GoBagCommand/%s (%s)" % (VERSION, CONTACT_EMAIL)})
        txt = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
        cn = {}
        for ln in txt.splitlines()[1:]:
            c = ln.split("|")
            if len(c) >= 5 and c[1].isdigit() and c[2].isdigit():
                cn[c[1] + c[2]] = "%s, %s" % (c[4], c[0])
        d["counties"] = cn
    except Exception as ex:
        notes.append("counties: " + (net_reason(ex) if isinstance(ex, OSError) else str(ex)[:40]))
    try:
        gz = build_gazetteer()
    except Exception as ex:
        gz = ""
        notes.append("city/county list: " + (net_reason(ex) if isinstance(ex, OSError) else str(ex)[:40]))
    got = [k for k in ("coast", "states", "borders", "cities", "airports", "counties") if d.get(k)]
    if gz:
        got.append("gazetteer (%s)" % gz)
    if not got:
        return "Map data: couldn't download (%s)" % ("; ".join(notes) or "no answer")
    old = {}
    try:
        old = json.load(open(MAPDATA_FILE))
    except (OSError, ValueError):
        pass
    old.update(d)                                          # a part that failed this time keeps its older copy
    os.makedirs(GB, exist_ok=True)
    _atomic_write(MAPDATA_FILE, json.dumps(old, separators=(",", ":")))
    return "Map data: %s ready (%d cities)%s" % (", ".join(got), len(old.get("cities", [])), ("  [not available: " + "; ".join(notes) + "]") if notes else "")


GAZ_FILE = GB + "/gazetteer.json"
GAZ_BASE = os.environ.get("GOBAG_GAZ_BASE", "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2020_Gazetteer/")
_GAZ = []


def _gaz_zip(name):
    """One Census gazetteer file (a zip holding one tab-separated text file) -> list of dict rows."""
    import io, zipfile
    req = urllib.request.Request(GAZ_BASE + name, headers={"User-Agent": "GoBagCommand/%s (%s)" % (VERSION, CONTACT_EMAIL)})
    raw = urllib.request.urlopen(req, timeout=90).read()
    z = zipfile.ZipFile(io.BytesIO(raw))
    txt = z.read(z.namelist()[0]).decode("utf-8", "replace").splitlines()
    head = [h.strip() for h in txt[0].split("\t")]
    return [dict(zip(head, [c.strip() for c in ln.split("\t")])) for ln in txt[1:] if ln.strip()]


def _gaz_name(n, kind):
    n = n.lower().replace("\u2019", "'").replace(".", "")
    pats = (r"\s+\(balance\)$", r"\s+(city|town|village|borough|cdp|municipality|plantation|comunidad|zona urbana)$") if kind == "p" else \
           (r"\s+(county|parish|borough|census area|municipality|city and borough)$",)
    for _ in range(2):
        for p in pats:
            n = re.sub(p, "", n)
    return n.strip()


def build_gazetteer():
    """Every US city/town and county with its middle point (Census gazetteer), so a repeater list with no coordinates still gets a place."""
    out = {"p": {}, "c": {}}
    for key, fn in (("p", "2020_Gaz_place_national.zip"), ("c", "2020_Gaz_counties_national.zip")):
        for r in _gaz_zip(fn):
            try:
                la, lo = round(float(r["INTPTLAT"]), 3), round(float(r["INTPTLONG"]), 3)
            except (KeyError, ValueError):
                continue
            out[key].setdefault(r.get("USPS", ""), {}).setdefault(_gaz_name(r.get("NAME", ""), key), [la, lo])
    if not out["p"] and not out["c"]:
        raise ValueError("empty")
    os.makedirs(GB, exist_ok=True)
    _atomic_write(GAZ_FILE, json.dumps(out, separators=(",", ":")))
    _GAZ[:] = []
    return "%d places, %d counties" % (sum(len(v) for v in out["p"].values()), sum(len(v) for v in out["c"].values()))


def gaz():
    if not _GAZ:
        d = read_json(GAZ_FILE)
        _GAZ.append(d if isinstance(d, dict) else {})
    return _GAZ[0]


def state_code(text):
    t = (text or "").strip().lower().replace(".", "")
    for ab, nm, la, lo in STATE_INFO:
        if t == ab.lower() or t == nm.lower():
            return ab
    return ""


def gaz_place_ll(name, st):
    """A city or town in a state -> (lat, lon) or None."""
    sc, g = state_code(st), gaz().get("p", {})
    t = _gaz_name(name or "", "p")
    if not sc or not t:
        return None
    d = g.get(sc, {})
    if t in d:
        return tuple(d[t])
    t2 = re.sub(r"^(mt|mount)\.? ", "mount ", t) if re.match(r"^(mt|mount)\.? ", t) else re.sub(r"^saint ", "st ", t)
    for k in (t2, re.sub(r"^st\.? ", "saint ", t), re.sub(r"^mount ", "mt ", t)):
        if k in d:
            return tuple(d[k])
    return None


def gaz_county_ll(name, st):
    sc = state_code(st)
    t = _gaz_name((name or "").strip() + " county" if name and "county" not in name.lower() and "parish" not in name.lower() else (name or ""), "c")
    d = gaz().get("c", {}).get(sc, {})
    return tuple(d[t]) if t in d else None


def mapdata():
    """The downloaded map data, or None if it hasn't been downloaded yet. Long lines are cut into short pieces so only the ones in view are drawn."""
    try:
        mt = os.path.getmtime(MAPDATA_FILE)
    except OSError:
        return None
    if _MD["mt"] != mt:
        try:
            j = json.load(open(MAPDATA_FILE))
        except (OSError, ValueError):
            return None
        lines = {}
        for k in ("coast", "states", "borders"):
            pieces = []
            for pl in j.get(k, []):
                for i in range(0, max(1, len(pl) - 1), 150):
                    pc = pl[i:i + 151]
                    if len(pc) > 1:
                        pieces.append((min(p[0] for p in pc), max(p[0] for p in pc), min(p[1] for p in pc), max(p[1] for p in pc), pc))
            lines[k] = pieces
        _MD.update(mt=mt, d=dict(lines=lines, cities=[tuple(c) for c in j.get("cities", [])], airports=[tuple(a) for a in j.get("airports", [])],
                                 counties=j.get("counties") or {}))
    return _MD["d"]


def map_cities():
    md = mapdata()
    base = list(CITIES)
    if md:
        seen = [(c[1], c[2]) for c in base]
        base += [c for c in md["cities"] if not any(abs(c[1] - a) < 0.15 and abs(c[2] - b) < 0.15 for a, b in seen)]
    return base


def map_airports():
    """(list of (code, lat, lon), set of the major codes) - your area's built-in list plus the downloaded US airports."""
    md = mapdata()
    lst, major = list(AIRPORTS), set(MAJOR_AIRPORTS)
    if md:
        have = {a[0] for a in lst}
        for code, la, lo, mj in md["airports"]:
            if code not in have:
                lst.append((code, la, lo))
            if mj:
                major.add(code)
    return lst, major


def same_county_name(code5):
    md = mapdata()
    return (md["counties"].get(code5) if md else None) or SAME_COUNTIES.get(code5) or "county code %s" % code5


def seg_points(poly, step_km=1.5, closed=False):
    pts = list(poly) + ([poly[0]] if closed else [])
    out = []
    for (a, b), (c, d) in zip(pts, pts[1:]):
        n = max(1, int(hav(a, b, c, d) / step_km))
        for k in range(n):
            out.append((a + (c - a) * k / n, b + (d - b) * k / n))
    return out


def poly_box(p):
    return (min(a for a, _ in p), max(a for a, _ in p), min(b for _, b in p), max(b for _, b in p))


def in_poly(lat, lon, poly, box):
    if not (box[0] <= lat <= box[1] and box[2] <= lon <= box[3]):
        return False
    inside, j = False, len(poly) - 1
    for i in range(len(poly)):
        yi, xi = poly[i]
        yj, xj = poly[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


WATER = [(p, poly_box(p)) for p in (OCEAN, GULF, SALTON)]
LANDS = [(p, poly_box(p)) for p in ISLANDS]
def is_water(lat, lon):
    return any(in_poly(lat, lon, p, b) for p, b in WATER) and not any(in_poly(lat, lon, p, b) for p, b in LANDS)


SYM_NAMES = {">": "car", "-": "home", "_": "weather", "#": "digi", "&": "gateway", "k": "truck", "u": "truck",
             "v": "van", "j": "jeep", "<": "motorbike", "b": "bike", "[": "person", "s": "boat", "Y": "sailboat",
             "'": "plane", "^": "aircraft", "O": "balloon", "R": "RV", "f": "firetrk", "a": "ambulance", "U": "bus",
             "y": "home", "r": "antenna", "X": "helicptr", "=": "train", "n": "node"}
MOBILE = set(">kuvj<b[sY'^ORfaUX=")


def station_kind(sym):
    code = sym[1] if sym and len(sym) > 1 else ""
    name = SYM_NAMES.get(code, "")
    cat = "relay" if code in "#&rn" and code else "mobile" if code in MOBILE and code else "fixed"
    return name, cat


ARROWS = "↑↗→↘↓↙←↖"


def read_json(path):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return None


# ---------- solar / band conditions ----------
def newest(data, *keys):
    """Newest numeric value for any of the keys. Works with NOAA's old layout (array of arrays with a
    header row) and the new one from 2026 (array of objects), or a single object."""
    rows = data if isinstance(data, list) else [data]
    if rows and isinstance(rows[0], list):
        head = [str(h).lower() for h in rows[0]]
        rows = [dict(zip(head, r)) for r in rows[1:] if isinstance(r, list)]
    for r in reversed(rows):
        if not isinstance(r, dict):
            continue
        low = {str(k).lower(): v for k, v in r.items()}
        for k in keys:
            v = low.get(k.lower())
            try:
                if v not in (None, ""):
                    return float(v)
            except (TypeError, ValueError):
                pass
    return None


SOLAR_SOURCES = {
    "sfi": [("products/summary/10cm-flux.json", ("flux",)), ("json/f107_cm_flux.json", ("flux",)),
            ("products/10cm-flux-30-day.json", ("flux",))],
    "kp": [("products/noaa-planetary-k-index.json", ("kp",)), ("json/planetary_k_index_1m.json", ("kp_index", "estimated_kp"))],
    "ssn": [("json/solar-cycle/observed-solar-cycle-indices.json", ("ssn",))],
}


def fetch_solar():
    base = "https://services.swpc.noaa.gov/"
    get = lambda p: json.loads(urllib.request.urlopen(urllib.request.Request(base + p, headers={"User-Agent": "GoBagCommand/%s (%s)" % (VERSION, CONTACT_EMAIL)}), timeout=12).read())
    out, last = {}, None
    for name, sources in SOLAR_SOURCES.items():
        for path, keys in sources:
            try:
                v = newest(get(path), *keys)
            except Exception as ex:
                v, last = None, ex
            if v is not None:
                out[name] = v
                break
    if not out:
        raise last or ValueError("no data")
    old = read_json(SOLAR) or {}
    old.update(out)
    if "sfi" in out:
        old["t"] = time.time()
    old["tried"] = time.time()
    os.makedirs(GB, exist_ok=True)
    json.dump(old, open(SOLAR, "w"))
    return old


def band_estimates(sfi, kp):
    """Very rough day/night ratings from the solar flux and Kp. Not a forecast."""
    muf_day = 16 + (sfi - 70) * 0.17
    if kp is not None and kp >= 5:
        muf_day *= 0.75
    muf_night = muf_day * 0.45
    rows = []
    for name, f in (("80-40m", 5.0), ("30-20m", 12.0), ("17-15m", 20.0), ("12-10m", 27.0)):
        def rate(muf, day, f=f):
            if f < 8:
                r = "Fair" if day else "Good"
            elif f <= 0.7 * muf:
                r = "Good"
            elif f <= muf:
                r = "Fair"
            else:
                r = "Poor"
            if kp is not None and kp >= 5 and r == "Good":
                r = "Fair"
            return r
        rows.append((name, rate(muf_day, True), rate(muf_night, False)))
    return rows


def bar(frac, n=10):
    k = max(0, min(n, int(round(frac * n))))
    return "█" * k + "░" * (n - k)


BIG = {
    "0": ["█████", "█   █", "█   █", "█   █", "█████"], "1": ["  █  ", " ██  ", "  █  ", "  █  ", " ███ "],
    "2": ["█████", "    █", "█████", "█    ", "█████"], "3": ["█████", "    █", " ████", "    █", "█████"],
    "4": ["█   █", "█   █", "█████", "    █", "    █"], "5": ["█████", "█    ", "█████", "    █", "█████"],
    "6": ["█████", "█    ", "█████", "█   █", "█████"], "7": ["█████", "    █", "   █ ", "  █  ", "  █  "],
    "8": ["█████", "█   █", "█████", "█   █", "█████"], "9": ["█████", "█   █", "█████", "    █", "█████"],
    ":": ["   ", " █ ", "   ", " █ ", "   "],
}


def big_text(s):
    return [" ".join(BIG[c][r] for c in s) for r in range(5)]


WORLD = [("UTC", "UTC"), ("Eastern", "America/New_York"), ("Central", "America/Chicago"), ("Mountain", "America/Denver"),
         ("Pacific", "America/Los_Angeles"), ("Hawaii", "Pacific/Honolulu"), ("London", "Europe/London"),
         ("Berlin", "Europe/Berlin"), ("Tokyo", "Asia/Tokyo"), ("Sydney", "Australia/Sydney")]


def world_clocks():
    import datetime
    out = []
    try:
        from zoneinfo import ZoneInfo
        now = datetime.datetime.now(datetime.timezone.utc)
        for n, z in WORLD:
            t = now.astimezone(ZoneInfo(z))
            out.append("%-9s %s  %s" % (n, t.strftime("%H:%M"), t.strftime("%a")))
    except Exception:
        out = ["UTC       " + time.strftime("%H:%M", time.gmtime())]
    return out


# =====================================================================
#  Field Day / log info
# =====================================================================
FD_CLASSES = [   # ARRL Field Day (rules revised March 2026):  (class, short name, guide text, power limit)
    ("A", "group of 3 or more, portable", "Club or group of 3+ people, set up for Field Day", "500 W"),
    ("B", "1 or 2 people, portable", "1 or 2 people (helpers count), set up for Field Day", "500 W"),
    ("C", "mobile", "Mobile: vehicle station that can operate while moving", "500 W"),
    ("D", "home, grid power", "Home station on commercial (grid) power", "100 W"),
    ("E", "home, emergency power", "Home station on emergency power (battery/solar/gen)", "100 W"),
    ("F", "Emergency Operations Center", "Station at an activated Emergency Ops Center (EOC)", "100 W"),
]
WFD_CLASSES = [  # Winter Field Day
    ("H", "home", "Home: from inside your own home", ""),
    ("I", "indoor", "Indoor: away from home, inside a building (club, EOC)", ""),
    ("O", "outdoor", "Outdoor: tent, canopy, pavilion or picnic table", ""),
    ("M", "mobile", "Mobile: RV, car or van (doesn't have to move)", ""),
]
SECTIONS = sorted([
    ("DE", "Delaware"), ("EPA", "Eastern Pennsylvania"), ("MDC", "Maryland-DC"), ("NNY", "Northern New York"),
    ("SNJ", "Southern New Jersey"), ("WNY", "Western New York"), ("WPA", "Western Pennsylvania"), ("IL", "Illinois"),
    ("IN", "Indiana"), ("WI", "Wisconsin"), ("MN", "Minnesota"), ("ND", "North Dakota"), ("SD", "South Dakota"),
    ("AR", "Arkansas"), ("LA", "Louisiana"), ("MS", "Mississippi"), ("TN", "Tennessee"), ("KY", "Kentucky"),
    ("MI", "Michigan"), ("OH", "Ohio"), ("ENY", "Eastern New York"), ("NLI", "NYC - Long Island"),
    ("NNJ", "Northern New Jersey"), ("IA", "Iowa"), ("KS", "Kansas"), ("MO", "Missouri"), ("NE", "Nebraska"),
    ("CT", "Connecticut"), ("EMA", "Eastern Massachusetts"), ("ME", "Maine"), ("NH", "New Hampshire"),
    ("RI", "Rhode Island"), ("VT", "Vermont"), ("WMA", "Western Massachusetts"), ("AK", "Alaska"),
    ("EWA", "Eastern Washington"), ("ID", "Idaho"), ("MT", "Montana"), ("OR", "Oregon"), ("WWA", "Western Washington"),
    ("EB", "East Bay"), ("NV", "Nevada"), ("PAC", "Pacific"), ("SCV", "Santa Clara Valley"), ("SF", "San Francisco"),
    ("SJV", "San Joaquin Valley"), ("SV", "Sacramento Valley"), ("NC", "North Carolina"), ("SC", "South Carolina"),
    ("VA", "Virginia"), ("WV", "West Virginia"), ("CO", "Colorado"), ("NM", "New Mexico"), ("UT", "Utah"),
    ("WY", "Wyoming"), ("AL", "Alabama"), ("GA", "Georgia"), ("NFL", "Northern Florida"), ("PR", "Puerto Rico"),
    ("SFL", "Southern Florida"), ("VI", "Virgin Islands"), ("WCF", "West Central Florida"), ("AZ", "Arizona"),
    ("LAX", "Los Angeles"), ("ORG", "Orange"), ("SB", "Santa Barbara"), ("SDG", "San Diego"), ("NTX", "North Texas"),
    ("OK", "Oklahoma"), ("STX", "South Texas"), ("WTX", "West Texas"),
    ("AB", "Alberta"), ("BC", "British Columbia"), ("GH", "Golden Horseshoe"), ("MB", "Manitoba"),
    ("NB", "New Brunswick"), ("NL", "Newfoundland and Labrador"), ("NS", "Nova Scotia"), ("ONE", "Ontario East"),
    ("ONN", "Ontario North"), ("ONS", "Ontario South"), ("PE", "Prince Edward Island"), ("QC", "Quebec"),
    ("SK", "Saskatchewan"), ("TER", "Territories"), ("DX", "outside the US and Canada")])
SEC_NAME = dict(SECTIONS)
PHONETIC = {"A": "Alpha", "B": "Bravo", "C": "Charlie", "D": "Delta", "E": "Echo", "F": "Foxtrot", "H": "Hotel",
            "I": "India", "M": "Mike", "O": "Oscar"}
NUMWORDS = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
            "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen", "Twenty"]
FD_DEFAULT = {"event": "arrl", "call": DEFAULT_CALL, "tx": 1, "cls": "B", "batt": False, "wcls": "O", "sec": "SDG", "sec_auto": True}

# Approximate ARRL section areas (county lines simplified) so the section can be picked from where you are.
# Southern California is split by county: SDG = San Diego + Imperial, ORG = Orange + Riverside + San Bernardino + Inyo,
# LAX = Los Angeles (with Catalina and San Clemente Island), SB = Santa Barbara + Ventura + San Luis Obispo.
SECTION_AREAS = [
    ("SDG", [(32.53, -117.35), (33.36, -117.75), (33.387, -117.596), (33.507, -117.509), (33.47, -117.37), (33.43, -117.10),
             (33.43, -114.55), (33.20, -114.50), (33.03, -114.52), (32.72, -114.72), (32.67, -115.50), (32.58, -116.63), (32.534, -117.124)]),
    ("LAX", [(33.745, -118.11), (33.55, -118.25), (33.70, -118.55), (34.0, -118.95), (34.045, -118.94), (34.16, -118.79),
             (34.27, -118.63), (34.42, -118.63), (34.82, -118.88), (34.82, -117.65), (33.95, -117.78)]),
    ("LAX", ISLANDS[0]), ("LAX", ISLANDS[1]),
    ("ORG", [(33.36, -117.75), (33.387, -117.596), (33.507, -117.509), (33.47, -117.37), (33.43, -117.10), (33.43, -114.55),
             (33.60, -114.53), (34.12, -114.41), (34.30, -114.14), (34.87, -114.63), (35.0, -114.63), (37.46, -117.93),
             (37.46, -118.78), (36.0, -118.30), (35.79, -118.0), (35.79, -117.65), (34.82, -117.65), (33.95, -117.78),
             (33.745, -118.11), (33.55, -118.25)]),
    ("SB", [(34.045, -118.94), (34.0, -118.95), (33.0, -119.0), (33.0, -122.0), (35.79, -122.0), (35.79, -120.21),
            (35.10, -119.47), (34.88, -119.45), (34.82, -118.88), (34.42, -118.63), (34.27, -118.63), (34.16, -118.79)]),
    ("AZ", [(31.33, -111.07), (31.33, -109.05), (37.0, -109.05), (37.0, -114.05), (36.1, -114.05), (35.0, -114.63),
            (34.87, -114.63), (34.30, -114.14), (34.12, -114.41), (33.60, -114.53), (33.43, -114.55), (33.03, -114.52),
            (32.72, -114.72), (32.49, -114.81)]),
    ("NV", [(42.0, -120.0), (42.0, -114.04), (36.1, -114.05), (35.0, -114.63), (39.0, -120.0)]),
    ("DX", [(32.534, -117.5), (32.534, -117.124), (32.58, -116.63), (32.67, -115.50), (32.72, -114.72), (32.49, -114.81),
            (31.33, -111.07), (27.5, -111.0), (27.5, -117.5)]),                     # Mexico sends "DX"
]
SECTION_BOXES = [(c, p, poly_box(p)) for c, p in SECTION_AREAS]


def section_at(lat, lon):
    for code, poly, box in SECTION_BOXES:
        if in_poly(lat, lon, poly, box):
            return code
    return None


def section_here():
    st = settings()
    loc, src = st.get("lastfix"), "GPS"
    if not loc:
        loc, src = st.get("home"), "home"
    if not loc:
        return None, ""
    return section_at(loc[0], loc[1]), src


def fd_settings():
    d = dict(FD_DEFAULT)
    d.update(settings().get("fd") or {})
    d["sec_src"] = "set by hand"
    if d.get("sec_auto", True):
        code, src = section_here()
        if code:
            d["sec"], d["sec_src"] = code, "from your %s location" % src
        else:
            d["sec_src"] = "can't tell here - set it by hand"
    return d


def fd_class(fd):
    return fd["wcls"] if fd["event"] == "wfd" else fd["cls"]


def fd_exchange(fd):
    return "%d%s %s" % (fd["tx"], fd_class(fd), fd["sec"])


def fd_spoken(fd):
    n = NUMWORDS[fd["tx"]] if fd["tx"] < len(NUMWORDS) else str(fd["tx"])
    return "%s %s, %s" % (n, PHONETIC.get(fd_class(fd), fd_class(fd)), SEC_NAME.get(fd["sec"], fd["sec"]))


def fd_event_name(fd):
    return "WINTER FIELD DAY" if fd["event"] == "wfd" else "FIELD DAY"


BIGFONT = dict(BIG)
BIGFONT.update({
    "A": ["█████", "█   █", "█████", "█   █", "█   █"], "B": ["████ ", "█   █", "████ ", "█   █", "████ "],
    "C": ["█████", "█    ", "█    ", "█    ", "█████"], "D": ["████ ", "█   █", "█   █", "█   █", "████ "],
    "E": ["█████", "█    ", "████ ", "█    ", "█████"], "F": ["█████", "█    ", "████ ", "█    ", "█    "],
    "G": ["█████", "█    ", "█  ██", "█   █", "█████"], "H": ["█   █", "█   █", "█████", "█   █", "█   █"],
    "I": ["█████", "  █  ", "  █  ", "  █  ", "█████"], "J": ["█████", "   █ ", "   █ ", "█  █ ", "████ "],
    "K": ["█   █", "█  █ ", "███  ", "█  █ ", "█   █"], "L": ["█    ", "█    ", "█    ", "█    ", "█████"],
    "M": ["█   █", "██ ██", "█ █ █", "█   █", "█   █"], "N": ["█   █", "██  █", "█ █ █", "█  ██", "█   █"],
    "O": ["█████", "█   █", "█   █", "█   █", "█████"], "P": ["█████", "█   █", "█████", "█    ", "█    "],
    "Q": ["█████", "█   █", "█   █", "█ ██ ", "███ █"], "R": ["█████", "█   █", "████ ", "█  █ ", "█   █"],
    "S": ["█████", "█    ", "█████", "    █", "█████"], "T": ["█████", "  █  ", "  █  ", "  █  ", "  █  "],
    "U": ["█   █", "█   █", "█   █", "█   █", "█████"], "V": ["█   █", "█   █", "█   █", " █ █ ", "  █  "],
    "W": ["█   █", "█   █", "█ █ █", "██ ██", "█   █"], "X": ["█   █", " █ █ ", "  █  ", " █ █ ", "█   █"],
    "Y": ["█   █", " █ █ ", "  █  ", "  █  ", "  █  "], "Z": ["█████", "   █ ", "  █  ", " █   ", "█████"],
    " ": ["   ", "   ", "   ", "   ", "   "], "-": ["     ", "     ", "█████", "     ", "     "],
})


def big_word(s):
    s = "".join(ch for ch in s.upper() if ch in BIGFONT)
    return [" ".join(BIGFONT[ch][r] for ch in s) for r in range(5)]


# =====================================================================
#  Logbook: storage, scoring, dupes, exports, WSJT-X import
# =====================================================================
import sqlite3
import struct

DBFILE = GB + "/logbook.db"
EXPORTS = GB + "/exports"
# (band, low MHz, high MHz, Cabrillo frequency/band field)
BAND_LIST = [("160m", 1.8, 2.0, "1800"), ("80m", 3.5, 4.0, "3500"), ("60m", 5.3, 5.41, "5330"), ("40m", 7.0, 7.3, "7000"),
             ("30m", 10.1, 10.15, "10100"), ("20m", 14.0, 14.35, "14000"), ("17m", 18.068, 18.168, "18068"),
             ("15m", 21.0, 21.45, "21000"), ("12m", 24.89, 24.99, "24890"), ("10m", 28.0, 29.7, "28000"),
             ("6m", 50.0, 54.0, "50"), ("2m", 144.0, 148.0, "144"), ("1.25m", 222.0, 225.0, "222"), ("70cm", 420.0, 450.0, "432"),
             ("33cm", 902.0, 928.0, "902"), ("23cm", 1240.0, 1300.0, "1.2G")]
BAND_NAMES = [b[0] for b in BAND_LIST]
NOT_IN_FD = {"60m", "30m", "17m", "12m"}            # no WARC / 60 m contacts in ARRL FD or Winter FD
MODES = ["SSB", "CW", "FT8", "FT4", "FM", "AM", "RTTY", "PSK31", "JS8", "OLIVIA", "PACKET"]
ADIF_MODE = {"FT4": ("MFSK", "FT4"), "JS8": ("MFSK", "JS8"), "PSK31": ("PSK", "PSK31"), "PACKET": ("PKT", "")}
KIND_NAMES = {"fd": "ARRL Field Day", "wfd": "Winter Field Day", "general": "Everyday log", "pota": "POTA activation"}

FD_BONUSES = [  # (key, text, points each, max, classes allowed, kind)  kind: check = yes/no, count = how many
    ("emerg", "100% emergency power (per transmitter)", 100, 2000, "ABCEF", "auto"),
    ("media", "Media publicity", 100, 100, "ABCDEF", "check"),
    ("public", "Public location", 100, 100, "ABF", "check"),
    ("info", "Public information table", 100, 100, "ABF", "check"),
    ("smmsg", "Message to Section Manager / SEC", 100, 100, "ABCDEF", "check"),
    ("msgs", "Formal messages handled (10 each)", 10, 100, "ABCDEF", "count"),
    ("sat", "Satellite QSO", 100, 100, "ABF", "check"),
    ("alt", "Alternate power (5+ QSOs off mains/generator)", 100, 100, "ABEF", "check"),
    ("w1aw", "W1AW Field Day bulletin copied", 100, 100, "ABCDEF", "check"),
    ("edu", "Educational activity", 100, 100, "ADEF", "check"),
    ("official", "Elected official visited", 100, 100, "ABCDEF", "check"),
    ("agency", "Served agency representative visited", 100, 100, "ABCDEF", "check"),
    ("web", "Entry submitted on the ARRL web form", 50, 50, "ABCDEF", "check"),
    ("youth", "Youth participants, 18 or under (20 each)", 20, 100, "ABCDEF", "count"),
    ("social", "Social media promotion (clubs/groups)", 100, 100, "ABCDEF", "check"),
    ("safety", "Safety Officer (Class A)", 100, 100, "A", "check"),
    ("site", "Site responsibilities", 50, 50, "BCDEF", "check"),
]
WFD_OBJECTIVES = [  # (key, text, multiplier)
    ("altpower", "100% alternative power", 1), ("away", "Operate away from home", 3),
    ("antennas", "Deploy multiple antennas", 1), ("satfm", "FM satellite contact", 2),
    ("satssb", "SSB or CW satellite contact", 3), ("winlink", "Winlink email", 1),
    ("bulletin", "Copy the Special Bulletin", 1), ("sixbands", "Six different bands", 6),
    ("modes", "Multiple modes", 2), ("qrp", "QRP operation", 4), ("sixhours", "Six continuous hours", 2),
]
FD_POWER = [(5, "5 W or less on battery/solar (QRP, no mains or generator)"), (2, "100 W or less"), (1, "over 100 W")]


def mode_cat(mode):
    m = (mode or "").upper()
    if m == "CW":
        return "CW"
    if m in ("SSB", "FM", "AM", "USB", "LSB", "PH", "PHONE", "DV"):
        return "PH"
    return "DG"


def band_for_mhz(mhz):
    for b, lo, hi, _ in BAND_LIST:
        if lo <= mhz <= hi:
            return b
    return None


def event_year(kind, t=None):
    tm = time.gmtime(t or time.time())
    if kind == "fd":
        return tm.tm_year + (1 if tm.tm_mon > 6 else 0)
    if kind == "wfd":
        return tm.tm_year + (1 if tm.tm_mon > 1 else 0)
    return tm.tm_year


class Logbook:
    def __init__(self):
        os.makedirs(GB, exist_ok=True)
        self.db = sqlite3.connect(DBFILE, timeout=10, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock, self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY, name TEXT, kind TEXT, created REAL, settings TEXT)")
            self.db.execute("""CREATE TABLE IF NOT EXISTS qso (id INTEGER PRIMARY KEY, log_id INTEGER, ts REAL, call TEXT, band TEXT,
                mode TEXT, freq REAL, rst_s TEXT, rst_r TEXT, cls TEXT, sec TEXT, name TEXT, grid TEXT, park TEXT, note TEXT,
                my_call TEXT, my_exch TEXT, my_grid TEXT, my_park TEXT, source TEXT)""")
            self.db.execute("CREATE INDEX IF NOT EXISTS qso_log ON qso(log_id, call)")
            if not self.db.execute("SELECT 1 FROM logs").fetchone():
                self.db.execute("INSERT INTO logs (name, kind, created, settings) VALUES (?,?,?,?)", ("Everyday Log", "general", time.time(), "{}"))

    # ----- logs
    def logs(self):
        with self.lock:
            rows = self.db.execute("SELECT l.*, (SELECT COUNT(*) FROM qso q WHERE q.log_id=l.id) AS n FROM logs l ORDER BY created").fetchall()
        return [dict(r, settings=json.loads(r["settings"] or "{}")) for r in rows]

    def get_log(self, lid):
        for l in self.logs():
            if l["id"] == lid:
                return l
        return None

    def active(self):
        lid = settings().get("log_active")
        l = self.get_log(lid) if lid else None
        return l or self.logs()[0]

    def set_active(self, lid):
        save_settings(log_active=lid)

    def new_log(self, name, kind, sett=None):
        with self.lock, self.db:
            cur = self.db.execute("INSERT INTO logs (name, kind, created, settings) VALUES (?,?,?,?)", (name, kind, time.time(), json.dumps(sett or {})))
        return cur.lastrowid

    def update_log(self, lid, name=None, sett=None):
        with self.lock, self.db:
            if name is not None:
                self.db.execute("UPDATE logs SET name=? WHERE id=?", (name, lid))
            if sett is not None:
                self.db.execute("UPDATE logs SET settings=? WHERE id=?", (json.dumps(sett), lid))

    # ----- contacts
    COLS = ["ts", "call", "band", "mode", "freq", "rst_s", "rst_r", "cls", "sec", "name", "grid", "park", "note",
            "my_call", "my_exch", "my_grid", "my_park", "source"]

    def add(self, lid, **q):
        q.setdefault("ts", time.time())
        cols = [c for c in self.COLS if c in q]
        with self.lock, self.db:
            cur = self.db.execute("INSERT INTO qso (log_id, %s) VALUES (?%s)" % (",".join(cols), ",?" * len(cols)), [lid] + [q[c] for c in cols])
        return cur.lastrowid

    def update(self, qid, **q):
        cols = [c for c in self.COLS if c in q]
        if cols:
            with self.lock, self.db:
                self.db.execute("UPDATE qso SET %s WHERE id=?" % ",".join("%s=?" % c for c in cols), [q[c] for c in cols] + [qid])

    def delete(self, qid):
        with self.lock, self.db:
            self.db.execute("DELETE FROM qso WHERE id=?", (qid,))

    def qsos(self, lid):
        """All contacts in time order, each marked with points and whether it is a dupe."""
        with self.lock:
            rows = [dict(r) for r in self.db.execute("SELECT * FROM qso WHERE log_id=? ORDER BY ts, id", (lid,)).fetchall()]
        return rows

    def count(self, lid):
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM qso WHERE log_id=?", (lid,)).fetchone()[0]


def score_log(log, rows):
    """Mark dupes and points; return summary dict."""
    kind = log["kind"]
    contest = kind in ("fd", "wfd")
    seen, table, secs, bands, cats = set(), {}, set(), set(), set()
    pts = 0
    for q in rows:
        cat = mode_cat(q["mode"])
        key = (q["call"], q["band"], cat)
        q["cat"] = cat
        q["dupe"] = contest and key in seen
        q["pts"] = 0 if (q["dupe"] or not contest) else (1 if cat == "PH" else 2)
        seen.add(key)
        if not q["dupe"]:
            table[(q["band"], cat)] = table.get((q["band"], cat), 0) + 1
            if q.get("sec"):
                secs.add(q["sec"])
            bands.add(q["band"])
            cats.add(cat)
        pts += q["pts"]
    s = log["settings"]
    now = time.time()
    res = dict(n=len(rows), good=sum(1 for q in rows if not q["dupe"]), dupes=sum(1 for q in rows if q["dupe"]), qpts=pts,
               table=table, secs=secs, bands=bands, cats=cats,
               rate10=sum(1 for q in rows if now - q["ts"] <= 600) * 6, rate60=sum(1 for q in rows if now - q["ts"] <= 3600))
    if kind == "fd":
        fd = fd_settings()
        mult = s.get("power", 2)
        bonus = 0
        for key, _, each, mx, classes, typ in FD_BONUSES:
            if fd["cls"] not in classes:
                continue
            if typ == "auto":
                bonus += min(mx, each * fd["tx"]) if s.get("bonus", {}).get(key) else 0
            elif typ == "count":
                bonus += min(mx if not (key == "youth" and fd["cls"] == "B") else 40, each * int(s.get("bonus", {}).get(key) or 0))
            elif s.get("bonus", {}).get(key):
                bonus += each
        res.update(mult=mult, bonus=bonus, total=pts * mult + bonus)
    elif kind == "wfd":
        om = sum(m for k, _, m in WFD_OBJECTIVES if s.get("obj", {}).get(k))
        res.update(om=om, total=pts * om)
    return res


# ----- exports
def _qso_time(q):
    return time.strftime("%Y-%m-%d", time.gmtime(q["ts"])), time.strftime("%H%M", time.gmtime(q["ts"]))


def cab_freq(q):
    for b, lo, hi, cab in BAND_LIST:
        if b == q["band"]:
            if q.get("freq") and lo < 30:                       # HF: real frequency in kHz when we know it
                return str(int(round(q["freq"])))
            return cab
    return "0"


def export_cabrillo(log, rows, res):
    fd = fd_settings()
    kind = log["kind"]
    mycall = fd["call"]
    myexch = "%d%s" % (fd["tx"], fd["wcls"] if kind == "wfd" else fd["cls"])
    if rows and rows[-1].get("my_exch") and len(rows[-1]["my_exch"].split()) == 2:
        fd["sec"] = rows[-1]["my_exch"].split()[1]                 # the section you were actually sending
    power = {5: "QRP", 2: "LOW", 1: "HIGH"}.get(log["settings"].get("power", 2), "LOW") if kind == "fd" else log["settings"].get("wfd_power", "LOW")
    L = ["START-OF-LOG: 3.0", "CREATED-BY: Go Bag Command (Bub's Garage)",
         "CONTEST: %s" % ("ARRL-FD" if kind == "fd" else "WFD"), "CALLSIGN: %s" % mycall, "LOCATION: %s" % fd["sec"]]
    if kind == "fd":
        L.append("ARRL-SECTION: %s" % fd["sec"])
    L += ["CATEGORY-OPERATOR: %s" % ("MULTI-OP" if (kind == "fd" and fd["cls"] in "AF") else "SINGLE-OP"),
          "CATEGORY-POWER: %s" % power, "CATEGORY-MODE: MIXED", "CLAIMED-SCORE: %d" % res.get("total", 0),
          "OPERATORS: %s" % mycall, "NAME: %s" % (fd.get("name") or ""), "ADDRESS: ", "SOAPBOX: "]
    if kind == "wfd":
        if fd.get("club"):
            L.insert(5, "CLUB: %s" % fd["club"])
        L.append("X-EXCHANGE: %s" % myexch)
    if fd.get("email"):
        L.append("EMAIL: %s" % fd["email"])
    for q in rows:
        d, t = _qso_time(q)
        mo = mode_cat(q["mode"])
        mine = (q.get("my_exch") or "%s %s" % (myexch, fd["sec"])).split() + [fd["sec"]]
        L.append("QSO: %5s %-2s %s %s %-13s %-3s %-5s %-13s %-3s %s" % (
            cab_freq(q), mo, d, t, q.get("my_call") or mycall, mine[0], mine[1], q["call"], q.get("cls") or "", q.get("sec") or ""))
    L.append("END-OF-LOG:")
    folder = os.path.join(EXPORTS, re.sub(r"[^A-Za-z0-9_-]+", "_", log["name"]))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "%s.log" % re.sub(r"[^A-Za-z0-9]", "_", mycall))
    with open(path, "w", newline="") as f:
        f.write("\r\n".join(L) + "\r\n")
    return path


def adif_field(k, v):
    v = "" if v is None else str(v)
    return "<%s:%d>%s " % (k, len(v.encode("utf-8")), v) if v != "" else ""


def export_adif(log, rows):
    fd = fd_settings()
    out = ["Go Bag Command log export  %s\n" % log["name"], adif_field("ADIF_VER", "3.1.4"), adif_field("PROGRAMID", "GoBagCommand"), "<EOH>\n"]
    my_park = log["settings"].get("my_park", "")
    for q in rows:
        mode, sub = ADIF_MODE.get(q["mode"], (q["mode"], ""))
        rec = [adif_field("CALL", q["call"]), adif_field("QSO_DATE", time.strftime("%Y%m%d", time.gmtime(q["ts"]))),
               adif_field("TIME_ON", time.strftime("%H%M%S", time.gmtime(q["ts"]))), adif_field("BAND", q["band"]),
               adif_field("MODE", mode), adif_field("SUBMODE", sub),
               adif_field("FREQ", ("%.4f" % (q["freq"] / 1000.0)) if q.get("freq") else ""),
               adif_field("RST_SENT", q.get("rst_s")), adif_field("RST_RCVD", q.get("rst_r")), adif_field("NAME", q.get("name")),
               adif_field("GRIDSQUARE", q.get("grid")), adif_field("COMMENT", q.get("note")),
               adif_field("STATION_CALLSIGN", q.get("my_call") or fd["call"]), adif_field("MY_GRIDSQUARE", q.get("my_grid"))]
        if log["kind"] in ("fd", "wfd"):
            rec += [adif_field("CONTEST_ID", "ARRL-FD" if log["kind"] == "fd" else "WFD"), adif_field("CLASS", q.get("cls")),
                    adif_field("ARRL_SECT", q.get("sec")), adif_field("SRX_STRING", ("%s %s" % (q.get("cls") or "", q.get("sec") or "")).strip()),
                    adif_field("STX_STRING", q.get("my_exch"))]
        if q.get("park"):
            rec += [adif_field("SIG", "POTA"), adif_field("SIG_INFO", q["park"]), adif_field("POTA_REF", q["park"])]
        mp = q.get("my_park") or my_park
        if mp:
            rec += [adif_field("MY_SIG", "POTA"), adif_field("MY_SIG_INFO", mp), adif_field("MY_POTA_REF", mp)]
        out.append("".join(rec) + "<EOR>\n")
    folder = os.path.join(EXPORTS, re.sub(r"[^A-Za-z0-9_-]+", "_", log["name"]))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "%s.adi" % re.sub(r"[^A-Za-z0-9_-]+", "_", log["name"]))
    open(path, "w").write("".join(out))
    return path


def summary_text(log, res):
    fd = fd_settings()
    kind = log["kind"]
    L = ["%s  -  %s" % (log["name"], KIND_NAMES.get(kind, kind)), "Call %s   Exchange %s" % (fd["call"], fd_exchange(fd)), ""]
    bands = [b for b in BAND_NAMES if any((b, c) in res["table"] for c in ("CW", "PH", "DG"))]
    L.append("%-7s %6s %6s %6s %7s" % ("BAND", "CW", "PHONE", "DIGI", "TOTAL"))
    for b in bands:
        cw, ph, dg = (res["table"].get((b, c), 0) for c in ("CW", "PH", "DG"))
        L.append("%-7s %6d %6d %6d %7d" % (b, cw, ph, dg, cw + ph + dg))
    tot = [sum(res["table"].get((b, c), 0) for b in bands) for c in ("CW", "PH", "DG")]
    L.append("%-7s %6d %6d %6d %7d" % ("TOTAL", tot[0], tot[1], tot[2], sum(tot)))
    L += ["", "Contacts: %d   (plus %d dupes, not counted)" % (res["good"], res["dupes"])]
    if kind == "fd":
        L += ["QSO points: %d  x power multiplier %d  = %d" % (res["qpts"], res["mult"], res["qpts"] * res["mult"]),
              "Bonus points: %d" % res["bonus"], "CLAIMED SCORE: %d" % res["total"], "",
              "Bonus points claimed:"]
        s = log["settings"].get("bonus", {})
        for key, text, each, mx, classes, typ in FD_BONUSES:
            v = s.get(key)
            if v and fd["cls"] in classes:
                L.append("  - %s%s" % (text, (": %s" % v) if typ == "count" else ""))
        L += ["", "Sections worked (%d): %s" % (len(res["secs"]), " ".join(sorted(res["secs"])))]
    elif kind == "wfd":
        L += ["QSO points: %d  x objectives %d  = %d" % (res["qpts"], res["om"], res["total"]), "", "Objectives claimed:"]
        s = log["settings"].get("obj", {})
        L += ["  - %s (x%d)" % (t, m) for k, t, m in WFD_OBJECTIVES if s.get(k)]
    return "\n".join(L)


def export_summary(log, res):
    folder = os.path.join(EXPORTS, re.sub(r"[^A-Za-z0-9_-]+", "_", log["name"]))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "summary.txt")
    open(path, "w").write(summary_text(log, res) + "\n")
    return path


# ----- WSJT-X: contacts logged in WSJT-X arrive here automatically (UDP port 2237, "Logged ADIF" message)
def adif_records(text):
    recs, cur, i = [], {}, 0
    tag = re.compile(r"<([A-Za-z0-9_]+)(?::(\d+))?(?::[A-Za-z])?>")
    while True:
        m = tag.search(text, i)
        if not m:
            break
        name = m.group(1).upper()
        if name == "EOR":
            if cur:
                recs.append(cur)
            cur, i = {}, m.end()
            continue
        if name == "EOH":
            cur, i = {}, m.end()
            continue
        n = int(m.group(2) or 0)
        cur[name] = text[m.end(): m.end() + n]
        i = m.end() + n
    return recs


def adif_to_qso(r):
    call = r.get("CALL", "").upper().strip()
    if not call:
        return None
    d, t = r.get("QSO_DATE", ""), (r.get("TIME_ON", "") + "000000")[:6]
    try:
        ts = calendar.timegm(time.strptime(d + t, "%Y%m%d%H%M%S"))
    except ValueError:
        ts = time.time()
    try:
        freq = float(r.get("FREQ", "") or 0) * 1000
    except ValueError:
        freq = 0
    band = (r.get("BAND", "") or "").lower() or (band_for_mhz(freq / 1000) if freq else "")
    mode = (r.get("SUBMODE") or r.get("MODE") or "").upper()
    cls, sec = r.get("CLASS", "").upper(), r.get("ARRL_SECT", "").upper()
    srx = r.get("SRX_STRING", "").upper().split()
    if not cls and len(srx) >= 2:
        cls, sec = srx[0], srx[1]
    return dict(ts=ts, call=call, band=band, mode=mode, freq=freq or None, rst_s=r.get("RST_SENT", ""), rst_r=r.get("RST_RCVD", ""),
                cls=cls, sec=sec, name=r.get("NAME", ""), grid=r.get("GRIDSQUARE", ""), note=r.get("COMMENT", ""),
                my_call=r.get("STATION_CALLSIGN", "") or r.get("OPERATOR", ""), my_grid=r.get("MY_GRIDSQUARE", ""), source="wsjtx")


def wsjtx_adif(data):
    """Return the ADIF text from a WSJT-X 'Logged ADIF' (type 12) message, else None."""
    if len(data) < 12:
        return None
    magic, _schema, mtype = struct.unpack(">III", data[:12])
    if magic != 0xADBCCBDA or mtype != 12:
        return None
    pos = 12

    def qstr():
        nonlocal pos
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        pos += 4
        if n == 0xFFFFFFFF:
            return ""
        s = data[pos:pos + n].decode("utf-8", "replace")
        pos += n
        return s
    try:
        qstr()                      # id
        return qstr()               # ADIF text
    except struct.error:
        return None


class WsjtxListener(threading.Thread):
    def __init__(self, book, notify, port=2237):
        super().__init__(daemon=True)
        self.book, self.notify, self.port, self.status = book, notify, port, "starting"

    def run(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", self.port))
        except OSError:
            self.status = "port %d is in use by another program" % self.port
            return
        self.status = "listening"
        while True:
            try:
                data, _ = s.recvfrom(65535)
            except OSError:
                time.sleep(1)
                continue
            adif = wsjtx_adif(data)
            if not adif:
                continue
            for rec in adif_records(adif):
                q = adif_to_qso(rec)
                if not q:
                    continue
                log = self.book.active()
                fd = fd_settings()
                q.setdefault("my_exch", fd_exchange(fd) if log["kind"] in ("fd", "wfd") else "")
                if log["kind"] == "pota":
                    q["my_park"] = log["settings"].get("my_park", "")
                self.book.add(log["id"], **q)
                self.notify("FT8: logged %s on %s into %s" % (q["call"], q["band"] or "?", log["name"]))


# ---------- Wi-Fi, hotspot and the offline library (Kiwix) ----------
# Uses the same scripts the desktop icons and the Control Panel use, so everything stays in step.
NMCLI = shutil.which("nmcli")
HOTSPOT_ON, HOTSPOT_OFF = HOME + "/hotspot-on.sh", HOME + "/hotspot-off.sh"
KIWIX_LAUNCH = HOME + "/zim/launch-library.sh"
ZIM_DIR = HOME + "/zim"
_nm_info = {}


def nm_split(line):
    """Split one line of `nmcli -t` output (colons inside names come escaped as \\:)."""
    parts, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur, esc = cur + ch, False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    return parts + [cur]


def nm_conn_info(name):
    """(mode, ssid) of a saved Wi-Fi connection - mode is "ap" for a hotspot."""
    if name not in _nm_info and NMCLI:
        r = quiet([NMCLI, "-t", "-f", "802-11-wireless.mode,802-11-wireless.ssid", "connection", "show", name], timeout=4)
        if r and r.returncode == 0:
            d = {}
            for l in r.stdout.splitlines():
                k, _, v = l.partition(":")
                d[k.strip()] = v.replace("\\:", ":").strip()
            _nm_info[name] = (d.get("802-11-wireless.mode", ""), d.get("802-11-wireless.ssid", "") or name)
    return _nm_info.get(name, ("", name))


def nm_run(args, timeout=30):
    """Run nmcli; if it's refused, try once more through sudo (only works if a sudo rule allows it)."""
    r = quiet([NMCLI] + args, timeout=timeout)
    if r and r.returncode == 0:
        return True, ""
    err = ((r.stderr or r.stdout).strip() if r else "nmcli did not answer")
    if r and re.search(r"not authori[sz]ed|permission|insufficient privileges", err, re.I):
        r2 = quiet(["sudo", "-n", NMCLI] + args, timeout=timeout)
        if r2 and r2.returncode == 0:
            return True, ""
    return False, re.sub(r"^Error:\s*", "", err.splitlines()[-1] if err else "error")


def hotspot_conn():
    """Name of the hotspot saved in NetworkManager (the one ~/hotspot-on.sh uses, if it names one)."""
    if not NMCLI:
        return None
    r = quiet([NMCLI, "-t", "-f", "NAME,TYPE", "connection", "show"], timeout=5)
    names = []
    for l in (r.stdout.splitlines() if r else []):
        p = nm_split(l)
        if len(p) >= 2 and p[1] == "802-11-wireless":
            names.append(p[0])
    aps = [n for n in names if nm_conn_info(n)[0] == "ap"]
    if not aps:
        return None
    txt = "\n".join(read_lines(HOTSPOT_ON))
    return next((n for n in aps if n in txt), None) or next((n for n in aps if re.search(r"hotspot|offgrid|gobag", n, re.I)), aps[0])


def kiwix_bin():
    for p in [shutil.which("kiwix-serve")] + sorted(glob.glob(HOME + "/kiwix-tools*/kiwix-serve")) + \
             sorted(glob.glob(HOME + "/*/kiwix-tools*/kiwix-serve")) + sorted(glob.glob("/opt/kiwix*/kiwix-serve")):
        if p and os.access(p, os.X_OK):
            return p
    return None


def port_in(text):
    m = re.search(r"(?:--port[= ]|(?<![\w-])-p\s*)(\d{2,5})", text or "")
    return int(m.group(1)) if m else None


def kiwix_port(args=None):
    return port_in(args) or port_in("\n".join(read_lines(KIWIX_LAUNCH))) or 8081


def kiwix_ok():
    return os.path.exists(KIWIX_LAUNCH) or bool(kiwix_bin())


def kiwix_start():
    """Start the library server. Returns (started, script_opens_browser)."""
    if os.path.exists(KIWIX_LAUNCH):
        spawn(["bash", KIWIX_LAUNCH])
        txt = "\n".join(read_lines(KIWIX_LAUNCH))
        return True, bool(re.search(r"brave|chrom|firefox|xdg-open|x-www-browser|sensible-browser", txt))
    b = kiwix_bin()
    lib = ZIM_DIR + "/library.xml"
    zims = sorted(glob.glob(ZIM_DIR + "/*.zim"))
    if not b or not (zims or os.path.exists(lib)):
        return False, False
    spawn([b, "--port=%d" % kiwix_port()] + (["--library", lib] if os.path.exists(lib) else zims))
    return True, False


def wifi_clients(dev):
    if shutil.which("iw"):
        r = quiet(["iw", "dev", dev, "station", "dump"], timeout=3)
        if r and r.returncode == 0:
            return sum(1 for l in r.stdout.splitlines() if l.startswith("Station "))
    r = quiet(["ip", "neigh", "show", "dev", dev], timeout=3)
    return sum(1 for l in (r.stdout.splitlines() if r else []) if "lladdr" in l and "FAILED" not in l)


def dev_ip(dev):
    r = quiet(["ip", "-4", "-o", "addr", "show", "dev", dev], timeout=3)
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", r.stdout if r else "")
    return m.group(1) if m else ""


def read_net(prev=None):
    """Wi-Fi radio, what it's connected to, and whether it's running as the hotspot."""
    if not NMCLI:
        return None
    n = dict(radio=None, dev="", state="", conn="", ap=False, ssid="", ip="", clients=0,
             signal=(prev or {}).get("signal"), sig_t=(prev or {}).get("sig_t", 0))
    r = quiet([NMCLI, "radio", "wifi"], timeout=3)
    if r and r.returncode == 0:
        n["radio"] = r.stdout.strip() == "enabled"
    r = quiet([NMCLI, "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"], timeout=3)
    devs = []
    for l in (r.stdout.splitlines() if r else []):
        p = nm_split(l)
        if len(p) >= 4 and p[1] == "wifi":
            up = p[2].startswith("connected") and p[3] not in ("", "--")
            devs.append((up and nm_conn_info(p[3])[0] == "ap", up, p))
    if devs:
        devs.sort(key=lambda d: (not d[0], not d[1]))     # the hotspot first, then a connected one
        ap, up, p = devs[0]
        n.update(dev=p[0], state=p[2], ap=ap)
        if up:
            n["conn"] = p[3]
            n["ssid"] = nm_conn_info(p[3])[1]
            n["ip"] = dev_ip(p[0])
            if ap:
                n["clients"] = wifi_clients(p[0])
            elif time.time() - n["sig_t"] > 20:
                n["sig_t"] = time.time()
                r = quiet([NMCLI, "-t", "-f", "IN-USE,SIGNAL", "device", "wifi", "list", "ifname", p[0], "--rescan", "no"], timeout=4)
                n["signal"] = next((int(nm_split(l)[1]) for l in (r.stdout.splitlines() if r else [])
                                    if l.startswith("*") and nm_split(l)[1].isdigit()), None)
    return n


SCREEN_PROC = "--screen" in sys.argv               # a map / GPS / log tab (not the menu)


# ---------- background watcher ----------
# Match real program names only (not words that happen to appear in another program's settings,
# like tar1090's "/run/readsb" folder or a "systemctl is-active readsb" status check).
SDR_PROGS = re.compile(r"^(readsb|dump1090(-fa|-mutability)?|gqrx|satdump(-ui)?|sdrpp|rtl_(fm|tcp|sdr|test|433|power|adsb))$")
DIGI_PROGS = re.compile(r"^(direwolf|wsjtx|fldigi|paracon)(\.pyz?)?$")


class Watcher(threading.Thread):
    """Background checks: gpsd fix, running programs, battery, satellite passes, TLE refresh."""

    def __init__(self, entries):
        super().__init__(daemon=True)
        self.entries = entries
        self.gps = None
        self.running = set()
        self.sdr, self.digi = [], []
        self.power = None
        self.passes, self.sat_msg, self.tle_age = [], "", None
        self.loc = (None, None, "none")          # lat, lon, source
        self.tle_note = ""
        self.last_tle_try = 0
        self.adsb, self.tak, self.cpu, self.temp, self.audio = False, False, 0, None, False
        self.pat, self.pat_proc = False, False
        self.net, self.kiwix, self.kiwix_args = None, False, None
        self.rdp_n = 0
        self._cpu_prev = None
        self.solar = read_json(SOLAR) or {}
        self.last_solar_try = 0

    def read_states(self):
        r = quiet(["systemctl", "is-active", "readsb", "opentakserver"], timeout=3)
        if r:
            st = (r.stdout.split() + ["", ""])[:2]
            self.adsb, self.tak = st[0] == "active" or "readsb" in self.sdr, st[1] == "active"
        self.pat = getattr(self, "pat_proc", False) or port_open(pat_port())
        self.rdp_n = remote_count()
        self.kiwix = bool(self.kiwix_args) or port_open(kiwix_port(self.kiwix_args))
        try:
            v = [int(x) for x in open("/proc/stat").readline().split()[1:8]]
            tot, idle = sum(v), v[3] + v[4]
            if self._cpu_prev:
                dt, di = tot - self._cpu_prev[0], idle - self._cpu_prev[1]
                self.cpu = int(100 * (1 - di / dt)) if dt > 0 else 0
            self._cpu_prev = (tot, idle)
        except Exception:
            pass
        t = [x for x in (sysval(p) for p in glob.glob("/sys/class/thermal/thermal_zone*/temp")) if x]
        self.temp = int(max(t) / 1000) if t else None
        try:
            self.audio = "USB" in open("/proc/asound/cards").read()
        except OSError:
            pass

    def read_gps(self):
        try:
            s = socket.create_connection(("127.0.0.1", 2947), timeout=1.5)
        except OSError:
            return dict(state="offline")
        info = dict(state="ok", mode=0, lat=None, lon=None, used=0, seen=0)
        try:
            s.settimeout(1.0)
            s.sendall(b'?WATCH={"enable":true,"json":true}\n')
            buf, t0, got = b"", time.time(), set()
            while time.time() - t0 < 3 and got != {"TPV", "SKY"}:
                try:
                    chunk = s.recv(4096)
                except socket.timeout:
                    continue
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    try:
                        m = json.loads(line)
                    except ValueError:
                        continue
                    if m.get("class") == "TPV":
                        info["mode"] = m.get("mode", 0)
                        info["lat"], info["lon"] = m.get("lat"), m.get("lon")
                        got.add("TPV")
                    elif m.get("class") == "SKY" and "satellites" in m:
                        sats = m["satellites"]
                        info["seen"], info["used"] = len(sats), sum(1 for x in sats if x.get("used"))
                        got.add("SKY")
        except OSError:
            pass
        finally:
            s.close()
        return info

    def read_procs(self):
        r = quiet(["ps", "-eo", "pid=,args="], timeout=3)
        if not r:
            return
        me, out = os.getpid(), []
        for l in r.stdout.splitlines():
            pid, _, args = l.strip().partition(" ")
            args = args.strip()
            if not pid.isdigit() or int(pid) == me or args.startswith("ps "):
                continue
            if re.match(r"^(\S*/)?(ba|da)?sh -c ", args):      # skip shell wrappers (tab launchers)
                continue
            out.append(args)
        run = set()
        for i, e in enumerate(self.entries):
            if e.get("run") and any(re.search(e["run"], l, re.I) for l in out):
                run.add(i)
        self.running = run
        sdr, digi = set(), set()
        for l in out:
            toks = [os.path.basename(t) for t in l.split()[:2]]
            if toks and SDR_PROGS.match(toks[0]):
                sdr.add(toks[0])
            for t in toks:
                m = DIGI_PROGS.match(t)
                if m:
                    digi.add(m.group(1))
        self.sdr, self.digi = sorted(sdr), sorted(digi)
        self.pat_proc = any(os.path.basename((l.split() or [""])[0]) == "pat" for l in out)
        self.kiwix_args = next((l for l in out if os.path.basename((l.split() or [""])[0]) == "kiwix-serve"), None)

    def pick_location(self):
        st = settings()
        g = self.gps
        if g and g.get("state") == "ok" and g.get("mode", 0) >= 2 and g.get("lat") is not None:
            last = st.get("lastfix")
            if not last or abs(last[0] - g["lat"]) > 0.02 or abs(last[1] - g["lon"]) > 0.02:
                save_settings(lastfix=[g["lat"], g["lon"]])
            self.loc = (g["lat"], g["lon"], "GPS")
        elif st.get("lastfix"):
            self.loc = (st["lastfix"][0], st["lastfix"][1], "last fix")
        else:
            self.loc = (st["home"][0], st["home"][1], "home")

    def update_passes(self):
        lat, lon, _ = self.loc
        if lat is None:
            return
        sats = load_sats()
        if not sats:
            self.passes, self.sat_msg, self.tle_age = [], "no satellite data - press U to update", None
            return
        self.tle_age = time.time() - min(s.epoch for s in sats)
        self.passes = find_passes(sats, lat, lon, time.time(), 24, settings().get("min_el", 10))
        self.sat_msg = ""

    def update_tle(self, force=False):
        """Returns True when the orbit data is fresh, False when it couldn't be updated, None when not needed yet."""
        if not force:
            st = read_json(TLE_STATE) or {}
            oks = [st.get(g, {}).get("ok", 0) for g in TLE_GROUPS]
            tries = [st.get(g, {}).get("try", 0) for g in TLE_GROUPS]
            if (os.path.exists(TLE) and time.time() - min(oks) < 43200) or time.time() - max(tries) < 21600:
                return None
        try:
            r = fetch_tle(force)
        except Exception as ex:
            self.tle_note = "Could not update satellite data: %s" % str(ex)[:60]
            return False
        if r["got"] and not r["err"]:
            self.tle_note = "Satellite data updated (%d satellites)" % r["n"]
        elif r["got"]:
            self.tle_note = "Satellite data partly updated - %s" % r["err"]
        elif not r["err"] and r["current"]:
            self.tle_note = "Satellite data is already up to date (CelesTrak only changes it every 2 hours)"
        elif not r["err"]:
            self.tle_note = "Satellite data was checked less than an hour ago - nothing new to get yet"
        else:
            self.tle_note = "Could not update satellite data - " + r["err"]
        self.update_passes()
        return bool(r["got"] or r["current"]) and not (r["err"] and not r["got"])

    def run(self):
        n = 0
        while True:
            self.read_procs()
            self.read_states()
            self.power = read_power()
            pwr_log_sample(self.power)
            stale = time.time() - self.solar.get("t", 0) > 10800 or not self.solar.get("sfi")
            if SCREEN_PROC:                               # map/log tabs just read what the menu downloaded
                if n % 30 == 0:
                    self.solar = read_json(SOLAR) or self.solar
            elif stale and time.time() - self.last_solar_try > 3600:
                self.last_solar_try = time.time()
                try:
                    self.solar = fetch_solar()
                except Exception:
                    pass
            if n % 2 == 0:
                try:
                    self.net = read_net(self.net)
                except Exception:
                    pass
                self.gps = self.read_gps()
                self.pick_location()
            if n % 30 == 0:
                if not SCREEN_PROC:                       # only the menu downloads orbit data, not every tab
                    try:
                        self.update_tle()
                    except Exception:
                        pass
                self.update_passes()
            n += 1
            time.sleep(2)


def gps_text(g, loc=None):
    if g is None:
        return "GPS checking...", 0
    if g["state"] == "offline":
        return "GPS gpsd not running", 2
    if g["mode"] >= 2 and g["lat"] is not None:
        return "GPS %dD FIX  %s  %d sats" % (g["mode"], grid(g["lat"], g["lon"]), g["used"]), 1
    return "GPS NO FIX (%d of %d sats)" % (g["used"], g["seen"]), 2


# =====================================================================
#  Big screens: APRS map, aircraft radar, GPS status  (mixed into App)
# =====================================================================
GNSS = {0: "G", 1: "S", 2: "E", 3: "C", 4: "I", 5: "J", 6: "R"}


def sat_id(s):
    prn = s.get("PRN", 0)
    g = s.get("gnssid")
    if g is None:
        g = 0 if prn <= 32 else 1 if prn <= 64 or 120 <= prn <= 158 else 6 if prn <= 96 else 3 if 201 <= prn <= 263 else 2
    num = s.get("svid", prn)
    return "%s%02d" % (GNSS.get(g, "?"), num if num < 100 else prn)


def dm(v, pos, neg, w):
    a = abs(v)
    d = int(a)
    return "%.5f° %s  (%*d° %06.3f')" % (a, pos if v >= 0 else neg, w, d, (a - d) * 60)


class GpsStream(threading.Thread):
    """Keeps a live connection to gpsd for the GPS screen."""

    def __init__(self):
        super().__init__(daemon=True)
        self.tpv, self.sky, self.sats, self.devices = {}, {}, [], []
        self.status, self.t, self.alive = "connecting to gpsd...", 0, True

    def run(self):
        while self.alive:
            try:
                s = socket.create_connection(("127.0.0.1", 2947), timeout=3)
                s.settimeout(2)
                s.sendall(b'?WATCH={"enable":true,"json":true}\n')
                self.status = "connected to gpsd"
                buf = b""
                while self.alive:
                    try:
                        chunk = s.recv(8192)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        try:
                            m = json.loads(line)
                        except ValueError:
                            continue
                        c = m.get("class")
                        if c == "TPV":
                            self.tpv, self.t = m, time.time()
                        elif c == "SKY":
                            self.sky = m
                            if m.get("satellites"):
                                self.sats = m["satellites"]
                        elif c == "DEVICES":
                            self.devices = [d.get("path", "") for d in m.get("devices", []) if d.get("path")]
                        elif c == "DEVICE" and m.get("path") and m["path"] not in self.devices:
                            self.devices.append(m["path"])
                s.close()
                self.status = "lost gpsd - reconnecting"
            except OSError:
                self.status = "gpsd is not running - press R to restart the GPS"
            time.sleep(3)


class Screens:
    def box(self, y, x, w, title, lines, attr=None, height=None):
        """Rounded box. lines = [(text, level)], level 0 normal, 1 bright, 2 warning, 3 dim."""
        attr = attr or self.cp(6) | curses.A_BOLD
        n = height if height is not None else len(lines)
        self.box_top(w, title, attr, y, x)
        for i in range(n):
            self.put(y + 1 + i, x, "│", attr)
            self.put(y + 1 + i, x + w - 1, "│", attr)
            if i < len(lines):
                t, lv = lines[i]
                self.put(y + 1 + i, x + 2, t[: w - 4], self.lvl(lv))
        self.put(y + 1 + n, x, "╰" + "─" * (w - 2) + "╯", attr)
        return n + 2

    def lvl(self, lv):
        return {1: self.cp(9) | curses.A_BOLD, 2: self.cp(17) | curses.A_BOLD, 3: self.cp(10)}.get(lv, self.cp(11))

    def screen_footer(self, keys):
        h, w = self.scr.getmaxyx()
        tail = "   [Esc] menu   [X] close tab" if self.tabscreen else "   [Esc] back"
        f = keys + tail
        self.put(h - 2, max(1, (w - len(f)) // 2), f[: w - 2], self.cp(10) | curses.A_BOLD)

    def screen_nav(self, ch):
        """Shared keys for full screens. Returns True when the screen should close."""
        if ch in (27, ord("q"), ord("Q")):
            if self.tabscreen:
                go_menu()
                return False
            return True
        if ch in (ord("x"), ord("X")):
            return True
        if ch == 9 and self.tabscreen:
            tmux("next-window")
        if ch == curses.KEY_RESIZE:
            self.repaint = True
        return False

    # ---------- radar (APRS map + aircraft) ----------
    def radar_screen(self, kind):
        scr = self.scr
        aprs = kind == "aprs"
        unit, kmper = ("mi", 1.609344) if aprs else ("nm", 1.852)
        ranges = [5, 10, 25, 50, 100, 200, 300] if aprs else [10, 25, 50, 100, 150, 250]
        ri = ranges.index(50)
        labels, trails_on, detail = True, True, 1
        st0 = settings()
        show_cov = st0.get("show_cov", True)
        styles = ["big", "small", "arrows"]
        style = st0.get("plane_style") or ("big" if st0.get("plane_icons", True) else "arrows")
        style = style if style in styles else "big"
        trailmap, seen, wcache, tattr = {}, {}, {}, {}
        cov, cov_t = [0.0] * 36, 0
        if not aprs:
            try:
                saved = json.load(open(COVFILE))
                if isinstance(saved, list) and len(saved) == 36:
                    cov = [float(x) for x in saved]
            except (OSError, ValueError):
                pass
        if aprs:
            src = settings().get("aprs_src", "internet")
            lat, lon, _ = self.watch.loc
            if lat is None:                                  # no position yet in this window: use the home you set
                lat, lon = settings()["home"][0], settings()["home"][1]
            self.aprs.start(src, lat, lon)
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            lw = 42 if w >= 120 else 0
            x0, y0 = 2, 4
            rw, rh = w - 4 - (lw + 1 if lw else 0), h - 8
            if rw < 20 or rh < 6:
                self.put(2, 3, "Window too small - make it bigger", self.cp(17))
                scr.refresh()
                if self.screen_nav(scr.getch()):
                    break
                continue
            # ----- data
            clat, clon, _ = self.watch.loc
            pts, rows = [], []
            now = time.time()
            if aprs:
                if clat is None:
                    clat, clon = settings()["home"][0], settings()["home"][1]
                if self.aprs.mode == "internet" and hav(clat, clon, self.aprs.center[0], self.aprs.center[1]) > 150:
                    self.aprs.clear()                        # you moved (or the position just arrived): ask the internet about here
                    self.aprs.start("internet", clat, clon)
                with self.aprs.lock:
                    sts = [dict(s) for s in self.aprs.stations.values()]
                mybase = (self.aprs.call or "").split("-")[0].upper() or DEFAULT_CALL
                for s in sts:
                    s["d"], s["b"] = hav(clat, clon, s["lat"], s["lon"]), bearing(clat, clon, s["lat"], s["lon"])
                sts.sort(key=lambda s: s["d"])
                for s in sts:
                    age = now - s["t"]
                    rf = s["src"] == "RF"
                    tname, cat = station_kind(s.get("sym", ""))
                    at = self.cp(26) if age > 1800 else self.cp(25) | curses.A_BOLD   # stations get their own color
                    if s["call"].split("-")[0].upper() == mybase and age <= 1800:
                        at = self.cp(9) | curses.A_BOLD                              # your own stations stand out
                    glyph = {"relay": "▲△", "mobile": "●○", "fixed": "◆◇"}[cat][0 if rf else 1]
                    pts.append(dict(lat=s["lat"], lon=s["lon"], glyph=glyph, label=s["call"], attr=at))
                    rows.append(("%-9s %-7s %4.0f%s %3d° %4s %s" % (s["call"][:9], tname[:7], s["d"] / kmper, unit, s["b"],
                                                                  ago(age).replace(" ago", "").replace("just now", "now"), s["src"]), at))
                title = " APRS MAP "
                mode = self.aprs.mode
                status = "SOURCE: %s   stations: %d   %s" % ("INTERNET (APRS-IS)" if mode == "internet" else "RADIO (Direwolf)", len(sts), self.aprs.status)
                listhead = "%-9s %-7s %6s %4s %4s %s" % ("STATION", "TYPE", "DIST", "BRG", "AGE", "VIA")
            else:
                rec = read_json(ADSB_DIR + "/receiver.json") or {}
                if rec.get("lat") is not None:
                    clat, clon = rec["lat"], rec["lon"]
                elif clat is None:
                    clat, clon = HOME_DEFAULT[0], HOME_DEFAULT[1]
                data = read_json(ADSB_DIR + "/aircraft.json") if self.watch.adsb else None
                ac = [a for a in (data or {}).get("aircraft", []) if a.get("lat") is not None and a.get("seen_pos", 99) < 60]
                for a in ac:
                    d, b = hav(clat, clon, a["lat"], a["lon"]), bearing(clat, clon, a["lat"], a["lon"])
                    a["d"], a["b"] = d, b
                    alt = a.get("alt_baro")
                    a["alt"] = 0 if alt in (None, "ground") else alt
                    bi = int(b // 10) % 36
                    if cov[bi] < d < 600:
                        cov[bi] = d
                    key = a.get("hex", "?")
                    seen[key] = now
                    tr = trailmap.setdefault(key, [])
                    if not tr or abs(tr[-1][0] - a["lat"]) + abs(tr[-1][1] - a["lon"]) > 0.002:
                        tr.append((a["lat"], a["lon"]))
                        del tr[:-30]
                for k in [k for k, t in seen.items() if now - t > 60]:
                    seen.pop(k, None)
                    trailmap.pop(k, None)
                if now - cov_t > 30:
                    cov_t = now
                    try:
                        os.makedirs(CFG, exist_ok=True)
                        json.dump(cov, open(COVFILE, "w"))
                    except OSError:
                        pass
                ac.sort(key=lambda a: a["d"])
                for a in ac:
                    bk = next(i for i, (lim, _, _) in enumerate(ALT_BANDS) if a["alt"] < lim or i == len(ALT_BANDS) - 1)
                    emerg = str(a.get("squawk", "")) in ("7500", "7600", "7700") or a.get("emergency", "none") not in ("none", None)
                    at = self.cp(17) | curses.A_BOLD if emerg else self.cp(19 + bk) | (curses.A_BOLD if bk else 0)
                    trk = a.get("track")
                    arrow = ARROWS[int(((trk + 22.5) % 360) // 45)] if trk is not None else " "
                    glyph = "✈" if style != "arrows" else (arrow if trk is not None else "*")
                    nm = (a.get("flight") or a.get("hex") or "?").strip()
                    fl = "GND" if a["alt"] <= 0 else "FL%03d" % (a["alt"] // 100)
                    vr = a.get("baro_rate") or a.get("geom_rate") or 0
                    trend = "↑" if vr > 256 else "↓" if vr < -256 else " "
                    lab = "%s %s%s" % (nm, fl, trend.strip()) + (" SQK%s" % a.get("squawk") if emerg else "")
                    pts.append(dict(lat=a["lat"], lon=a["lon"], glyph=glyph, label=lab, attr=at, badge=style == "big"))
                    tattr[a.get("hex", "?")] = at & ~curses.A_BOLD
                    rows.append(("%-8s %5s%s %3d %5.1f %3d°  %s%s" % (nm[:8], fl, trend, int(a.get("gs") or 0), a["d"] / kmper, a["b"], arrow,
                                                                     "  !" + str(a.get("squawk")) if emerg else ""), at))
                title = " AIRCRAFT RADAR "
                status = "TRACKER: %s   aircraft: %d   farthest heard: %.0f nm" % ("ON" if self.watch.adsb else "OFF", len(ac), max(cov) / kmper)
                listhead = "%-8s %6s %3s %5s %4s %s" % ("FLIGHT", "ALT", "KT", "NM", "BRG", "HDG")
            # ----- geometry
            cx, cy = x0 + rw // 2, y0 + rh // 2
            rng_km = ranges[ri] * kmper
            kmrow = rng_km / (rh / 2.0)
            kmcol = kmrow / 2.0
            cos0 = math.cos(math.radians(clat))
            buf = {}
            dim = self.cp(10)

            def cell(lat, lon):
                dx, dy = (lon - clon) * 111.32 * cos0, (lat - clat) * 110.57
                return cy - int(round(dy / kmrow)), cx + int(round(dx / kmcol))

            def inside(r, c):
                return y0 <= r < y0 + rh and x0 <= c < x0 + rw

            def setc(r, c, ch, at):
                if inside(r, c):
                    buf[(r, c)] = (ch, at)

            def flush(run, at, ch):
                """Draw a one-character-thick line: ─ for flat steps, │ for steep ones, ╱ ╲ only where it turns a corner."""
                for i, (r, c) in enumerate(run):
                    g = ch
                    if not g:
                        if i + 1 < len(run):
                            dr, dc = run[i + 1][0] - r, run[i + 1][1] - c
                        elif i:
                            dr, dc = r - run[i - 1][0], c - run[i - 1][1]
                        else:
                            dr, dc = 0, 1
                        g = "─" if dr == 0 else "│" if dc == 0 else ("╱" if (dc > 0) == (dr < 0) else "╲")
                    setc(r, c, g, at)

            def path(cells, at, ch=None, closed=False):
                seq = list(cells) + (cells[:1] if closed and cells else [])
                run = []
                for (r1, c1), (r2, c2) in zip(seq, seq[1:]):
                    n = max(abs(r2 - r1), abs(c2 - c1))
                    off = max(r1, r2) < y0 or min(r1, r2) >= y0 + rh or max(c1, c2) < x0 or min(c1, c2) >= x0 + rw
                    if off or n > 4000:
                        flush(run, at, ch)
                        run = []
                        continue
                    for k in range(n + 1):
                        p = (r1 + int(round((r2 - r1) * k / float(n))), c1 + int(round((c2 - c1) * k / float(n)))) if n else (r1, c1)
                        if not run or run[-1] != p:
                            run.append(p)
                flush(run, at, ch)

            def geo(poly, at, ch=None, closed=False):
                path([cell(la, lo) for la, lo in poly], at, ch, closed)
            if detail >= 1:                                  # light water texture
                key = (round(clat, 3), round(clon, 3), ri, rw, rh)
                if key not in wcache:
                    wcache.clear()
                    wc = []
                    for r in range(y0 + 1, y0 + rh, 2):
                        la = clat + (cy - r) * kmrow / 110.57
                        for c in range(x0 + 2 + (r * 3) % 8, x0 + rw - 1, 8):
                            if is_water(la, clon + (c - cx) * kmcol / (111.32 * cos0)):
                                wc.append((r, c))
                    wcache[key] = wc
                for r, c in wcache[key]:
                    buf[(r, c)] = ("~", dim)
            for frac in (1 / 3.0, 2 / 3.0, 1.0):
                rr = rng_km * frac
                for deg in range(0, 360, 2):
                    a = math.radians(deg)
                    setc(cy - int(round(rr * math.cos(a) / kmrow)), cx + int(round(rr * math.sin(a) / kmcol)), "·", dim)
            if detail >= 2:
                for pl in ROADS.values():
                    geo(pl, dim)
            md = mapdata()
            if detail >= 1 and md:
                dla = kmrow * rh / 2.0 / 110.57 * 1.15
                dlo = kmcol * rw / 2.0 / (111.32 * max(0.2, cos0)) * 1.15
                for key, at_ in (("states", self.cp(17)), ("borders", self.cp(17) | curses.A_BOLD), ("coast", self.cp(11))):
                    for b0, b1, b2, b3, pc in md["lines"][key]:
                        if b1 >= clat - dla and b0 <= clat + dla and b3 >= clon - dlo and b2 <= clon + dlo:
                            geo(pc, at_)
            elif detail >= 1:
                geo(STATE_LINE, self.cp(17))
                geo(MEX_BORDER, self.cp(17) | curses.A_BOLD)
                geo(COAST_W, self.cp(11))
                for pl in (GULF, SALTON) + tuple(ISLANDS):
                    geo(pl, self.cp(11), closed=True)
            if not aprs:
                ring = [(cy - int(round(cov[b] * math.cos(math.radians(b * 10 + 5)) / kmrow)),
                         cx + int(round(cov[b] * math.sin(math.radians(b * 10 + 5)) / kmcol))) for b in range(36) if cov[b] > 0]
                if show_cov and len(ring) >= 3:
                    path(ring, self.cp(6), ch="∙", closed=True)
                if trails_on:
                    for hx, tr in trailmap.items():
                        path([cell(la, lo) for la, lo in tr], tattr.get(hx, self.cp(11)), ch="·")
            for frac in (1 / 3.0, 2 / 3.0, 1.0):
                lab = " %d%s " % (round(ranges[ri] * frac), unit)
                c0 = cx + int(round(rng_km * frac / kmcol))
                for i, ch in enumerate(lab):
                    setc(cy, c0 + i, ch, dim | curses.A_BOLD)
            for t_, (r_, c_) in (("N", (y0, cx)), ("S", (y0 + rh - 1, cx)), ("W", (cy, x0)), ("E", (cy, x0 + rw - 1))):
                setc(r_, c_, t_, self.cp(9) | curses.A_BOLD)
            # ----- labels: stations/aircraft first, then map names only where there's room
            occ, place = {(cy, cx)}, []

            def free(r, a, b):
                return y0 <= r < y0 + rh and a >= x0 and b < x0 + rw and all((r, c) not in occ for c in range(a, b + 1))

            def reserve(r, a, b):
                occ.update((r, c) for c in range(a, b + 1))

            def write(r, c, text, at):
                for i, ch in enumerate(text):
                    setc(r, c + i, ch, at)
            for frac in (1 / 3.0, 2 / 3.0, 1.0):
                c0 = cx + int(round(rng_km * frac / kmcol))
                reserve(cy, c0, c0 + len(" %d%s " % (round(ranges[ri] * frac), unit)))
            occ.update([(y0, cx), (y0 + rh - 1, cx), (cy, x0), (cy, x0 + rw - 1)])
            taken = set()
            for p in pts:
                r, c = cell(p["lat"], p["lon"])
                if not inside(r, c):
                    continue
                wd = 1 if p.get("badge") else 0                 # the big icon is 3 cells wide: ▐✈▌
                lab = p["label"] if labels else ""
                if (r, c) in taken or (aprs and (r, c) in occ and (r, c) != (cy, cx)):
                    # several stations at the same spot (your car, home and iGate all at 0 mi): fan them out around it
                    # so none is hidden underneath another. They sit within a few cells of the true position.
                    best = None
                    for rad in range(1, 5):
                        for dr in range(-rad, rad + 1):
                            for dc in range(-2 * rad, 2 * rad + 1):
                                if max(abs(dr), abs(dc) // 2) != rad:
                                    continue
                                rr, cc = r + dr, c + dc
                                if not inside(rr, cc) or (rr, cc) in taken or (rr, cc) in occ or (rr, cc) == (cy, cx):
                                    continue
                                if bool(lab) and free(rr, cc + 1 + wd, cc + 2 + wd + len(lab)):
                                    best = (rr, cc)
                                    break
                                if best is None:
                                    best = (rr, cc)
                            if best and bool(lab) and free(best[0], best[1] + 1 + wd, best[1] + 2 + wd + len(lab)):
                                break
                        if best and bool(lab) and free(best[0], best[1] + 1 + wd, best[1] + 2 + wd + len(lab)):
                            break
                    if best:
                        r, c = best
                taken.add((r, c))
                fits = bool(lab) and free(r, c + 1 + wd, c + 2 + wd + len(lab))
                place.append((r, c, p, lab if fits else ""))
                reserve(r, c - wd, c + wd)
                if fits:
                    reserve(r, c + 1 + wd, c + 2 + wd + len(lab))
            if detail >= 1 and labels:
                if detail >= 2:
                    tier_max = 3 if rng_km <= 120 else 2
                else:
                    tier_max = 3 if rng_km <= 50 else 2 if rng_km <= 120 else 1
                spots = [(n, la, lo, "▪", dim | curses.A_BOLD) for n, la, lo, t in map_cities() if t <= tier_max]
                if not aprs:
                    aps, majors = map_airports()
                    spots += [(n, la, lo, "╬", dim) for n, la, lo in aps
                              if (n in majors and rng_km <= (300 if detail >= 2 else 200)) or (detail >= 2 and rng_km <= 100)]
                for n, la, lo, g, at in spots:
                    r, c = cell(la, lo)
                    if not inside(r, c) or not free(r, c - 1, c + 2 + len(n)):
                        continue
                    setc(r, c, g, at)
                    write(r, c + 1, " " + n + " ", at)
                    reserve(r, c - 1, c + 2 + len(n))
                for n, la, lo in ([(nm.upper(), a, b) for _, nm, a, b in STATE_INFO] if md and rng_km >= 150 else REGIONS):
                    r, c = cell(la, lo)
                    c -= len(n) // 2
                    if free(r, c - 1, c + len(n)):
                        write(r, c, n, dim)
                        reserve(r, c - 1, c + len(n))
                pac = "PACIFIC OCEAN"
                for r in (cy + rh // 3, cy + rh // 6, cy - rh // 6, y0 + rh - 3):
                    c = x0 + 3
                    la = clat + (cy - r) * kmrow / 110.57
                    ends = [clon + (cc - cx) * kmcol / (111.32 * cos0) for cc in (c, c + len(pac))]
                    if all(is_water(la, lo) for lo in ends) and free(r, c - 1, c + len(pac)):
                        write(r, c, pac, dim | curses.A_BOLD)
                        reserve(r, c - 1, c + len(pac))
                        break
                if detail >= 2:
                    for n, pl in ROADS.items():
                        vis = [rc for rc in (cell(la, lo) for la, lo in pl) if inside(*rc)]
                        if len(vis) >= 2:
                            r, c = vis[len(vis) // 2]
                            if free(r, c, c + len(n) + 1):
                                write(r, c, " " + n + " ", dim | curses.A_BOLD)
                                reserve(r, c, c + len(n) + 1)
            setc(cy, cx, "+", self.cp(9) | curses.A_BOLD)
            for r, c, p, lab in place:
                wd = 1 if p.get("badge") else 0
                if wd:                                             # bigger icon: a solid colored tile with the plane in it
                    setc(r, c - 1, "▐", p["attr"])
                    setc(r, c, p["glyph"], p["attr"] | curses.A_REVERSE)
                    setc(r, c + 1, "▌", p["attr"])
                else:
                    setc(r, c, p["glyph"], p["attr"])
                if lab:
                    write(r, c + 1 + wd, " " + lab + " ", p["attr"])
            # ----- paint
            tw = " " + title.strip() + " "
            self.put(1, (w - len(tw)) // 2, tw, self.cp(13) | curses.A_BOLD)
            self.put(2, 3, status[: w - 6], self.cp(9) | curses.A_BOLD)
            fa = self.cp(12) | curses.A_BOLD
            self.box_top(rw + 2, "RANGE %d %s" % (ranges[ri], unit), fa, 3, 1)
            for rr_ in range(rh):
                self.put(y0 + rr_, 1, "│", fa)
                self.put(y0 + rr_, x0 + rw, "│", fa)
            self.put(y0 + rh, 1, "╰" + "─" * rw + "╯", fa)
            for (r, c), (ch, at) in buf.items():
                self.put(r, c, ch, at)
            if not aprs and not self.watch.adsb:
                m = " Tracker is OFF - press O to turn it on "
                self.put(cy + 2, cx - len(m) // 2, m, self.cp(17) | curses.A_BOLD)
            elif not pts:
                m = " waiting for %s... " % ("stations" if aprs else "aircraft")
                self.put(cy + 2, cx - len(m) // 2, m, self.cp(10) | curses.A_BOLD)
            if lw:
                lx = w - lw - 1
                self.box_top(lw, "STATIONS" if aprs else "AIRCRAFT", fa, 3, lx)
                for i in range(rh):
                    self.put(4 + i, lx, "│", fa)
                    self.put(4 + i, lx + lw - 1, "│", fa)
                self.put(4, lx + 2, listhead[: lw - 4], self.cp(9) | curses.A_BOLD)
                for i in range(min(len(rows), rh - 1)):
                    self.put(5 + i, lx + 2, rows[i][0][: lw - 4], rows[i][1])
                if len(rows) > rh - 1:
                    self.put(4 + rh - 1, lx + 2, ("+ %d more" % (len(rows) - rh + 2)).ljust(lw - 4), self.cp(10))
                self.put(y0 + rh, lx, "╰" + "─" * (lw - 2) + "╯", fa)
            dname_ = ["rings only", "simple", "full"][detail]
            if aprs:
                self.screen_footer("[S] internet/radio   [+/-] zoom   [M] map detail (%s)   [L] labels   [C] clear" % dname_)
                note = None
                st_ = self.cp(25) | curses.A_BOLD
                segs = [(("Radio mode listens to Direwolf (start APRS Mode first)." if self.aprs.mode == "radio" else
                          "Internet mode is receive-only and needs an internet connection.") + "   ", self.cp(10)),
                        ("● moving  ◆ fixed  ▲ digi/igate", st_), ("   hollow = heard on internet", self.cp(10)),
                        ("   ◇ faded = quiet 30+ min", self.cp(26))]
                while len(segs) > 2 and sum(len(t) for t, _ in segs) > w - 4:   # drop the extras on a narrow screen
                    segs.pop()
                total = sum(len(t) for t, _ in segs)
                xx = max(2, (w - total) // 2)
                for t_, a_ in segs:
                    self.put(h - 3, xx, t_[: max(0, w - 2 - xx)], a_)
                    xx += len(t_)
            else:
                self.screen_footer("[O] tracker on/off  [+/-] zoom  [M] detail (%s)  [L] labels  [R] trails  [C] coverage %s  [I] icons (%s)"
                                   % (dname_, "ON" if show_cov else "OFF", style))
                note = None
                # altitude color legend:  ALTITUDE ▐✈▌ GROUND ▐✈▌ UNDER 10,000 FT ...
                segs = [("ALTITUDE  ", self.cp(9) | curses.A_BOLD)]
                for i, (_, txt, _) in enumerate(ALT_BANDS):
                    a_ = self.cp(19 + i) | (curses.A_BOLD if i else 0)
                    segs += [("▐", a_), ("✈", a_ | curses.A_REVERSE), ("▌", a_), (" " + txt + "   ", a_)]
                er = self.cp(17) | curses.A_BOLD
                segs += [("▐", er), ("✈", er | curses.A_REVERSE), ("▌", er), (" EMERGENCY", er)]
                extra = "     ↑↓ climbing / descending" + ("   ∙∙ coverage" if show_cov else "") + "   ╬ airport   ▪ city"
                total = sum(len(t) for t, _ in segs)
                if total + len(extra) <= w - 4:
                    segs.append((extra, self.cp(10)))
                    total += len(extra)
                xx = max(2, (w - total) // 2)
                for t_, a_ in segs:
                    self.put(h - 3, xx, t_[: max(0, w - 2 - xx)], a_)
                    xx += len(t_)
            if note:
                self.put(h - 3, max(2, (w - len(note)) // 2), note[: w - 4], self.cp(10))
            scr.refresh()
            ch = scr.getch()
            if self.screen_nav(ch):
                break
            if ch in (ord("+"), ord("=")):
                ri = max(0, ri - 1)
            elif ch in (ord("-"), ord("_")):
                ri = min(len(ranges) - 1, ri + 1)
            elif ch in (ord("l"), ord("L")):
                labels = not labels
            elif ch in (ord("m"), ord("M")):
                detail = (detail + 2) % 3
            elif aprs and ch in (ord("s"), ord("S")):
                nm = "radio" if self.aprs.mode == "internet" else "internet"
                save_settings(aprs_src=nm)
                self.aprs.clear()
                la, lo, _ = self.watch.loc
                self.aprs.start(nm, la if la is not None else HOME_DEFAULT[0], lo if lo is not None else HOME_DEFAULT[1])
            elif aprs and ch in (ord("c"), ord("C")):
                self.aprs.clear()
            elif not aprs and ch in (ord("o"), ord("O")):
                self.toggle_adsb()
            elif not aprs and ch in (ord("r"), ord("R")):
                trails_on = not trails_on
            elif not aprs and ch in (ord("c"), ord("C")):
                show_cov = not show_cov
                save_settings(show_cov=show_cov)
            elif not aprs and ch in (ord("i"), ord("I")):
                style = styles[(styles.index(style) + 1) % len(styles)]
                save_settings(plane_style=style)
        if aprs:
            self.aprs.stop()

    # ---------- GPS status ----------
    def gps_screen(self):
        scr = self.scr
        g = GpsStream()
        g.start()
        try:
            while True:
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                tw = " GPS STATUS "
                self.put(1, (w - len(tw)) // 2, tw, self.cp(13) | curses.A_BOLD)
                st = ("receiving from gpsd" if g.t and time.time() - g.t < 10 else g.status) + ("   device: " + ", ".join(g.devices) if g.devices else "")
                self.put(2, 3, st[: w - 6], self.cp(9) | curses.A_BOLD)
                t, sky, sats = g.tpv, g.sky, [s for s in g.sats if s.get("PRN") is not None]
                live = g.t and time.time() - g.t < 10
                mode = t.get("mode", 0) if live else 0
                lat, lon = t.get("lat"), t.get("lon")
                used = sky.get("uSat", sum(1 for s in sats if s.get("used")))
                seen = sky.get("nSat", len(sats))
                L = []
                if not live:
                    L.append(("FIX        no data from gpsd yet", 2))
                elif mode >= 2:
                    L.append(("FIX        %dD FIX" % mode, 1))
                else:
                    L.append(("FIX        NO FIX (searching)", 2))
                tm = t.get("time", "")
                L.append(("TIME UTC   " + (tm[:19].replace("T", " ") + "Z" if tm else "-"), 0))
                if lat is not None and mode >= 2:
                    L.append(("LATITUDE   " + dm(lat, "N", "S", 2), 0))
                    L.append(("LONGITUDE  " + dm(lon, "E", "W", 3), 0))
                    L.append(("GRID       " + grid(lat, lon), 1))
                else:
                    L += [("LATITUDE   -", 3), ("LONGITUDE  -", 3), ("GRID       -", 3)]
                alt = t.get("altMSL", t.get("alt", t.get("altHAE")))
                L.append(("ALTITUDE   " + ("%d ft  (%d m)" % (alt * 3.28084, alt) if alt is not None and mode >= 3 else "-"), 0 if alt is not None and mode >= 3 else 3))
                spd = t.get("speed")
                L.append(("SPEED      " + ("%.1f mph  (%.1f kn)" % (spd * 2.23694, spd * 1.94384) if spd is not None else "-"), 0))
                trk = t.get("track")
                L.append(("HEADING    " + ("%d° %s" % (trk, compass(trk)) if trk is not None and (spd or 0) > 0.5 else "- (not moving)"), 0))
                eph, epv = t.get("eph") or t.get("epx"), t.get("epv")
                L.append(("ACCURACY   " + ("±%d m" % eph if eph else "-") + ("   ±%d m vertical" % epv if epv else ""), 0))
                L.append(("SATELLITES %d used of %d in view" % (used, seen), 1 if used >= 4 else 2 if seen else 3))
                hd, pd = sky.get("hdop"), sky.get("pdop")
                L.append(("DOP        " + ("HDOP %.1f" % hd if hd else "-") + ("   PDOP %.1f" % pd if pd else ""), 0))
                L.append(("UPDATED    " + (ago(time.time() - g.t) if g.t else "never"), 0))
                y = 4
                avail_h = h - y - 4
                three = w >= 130
                pw = 50 if w >= 110 else w - 4
                tw_ = 44
                sw = w - 4 - pw - tw_ - 2 if three else 0
                self.box(y, 2, pw, "POSITION", L, height=max(len(L), avail_h - 2) if three or w >= 110 else len(L))
                # satellites table
                ss = sorted(sats, key=lambda s: (not s.get("used"), -(s.get("ss") or 0)))
                rows = []
                for s in ss:
                    snr = s.get("ss") or 0
                    rows.append(("%-4s %3s %5s %3d %s %s" % (sat_id(s), "%d°" % s["el"] if s.get("el") is not None else "-",
                                                         "%d°" % s["az"] if s.get("az") is not None else "-", snr,
                                                         bar(min(1.0, snr / 50.0), 10), "◆" if s.get("used") else " "),
                                 1 if s.get("used") else 0 if snr else 3))
                head = [("%-4s %3s %5s %3s %-10s %s" % ("SAT", "EL", "AZ", "SNR", "SIGNAL", "USE"), 1)]
                if w >= 110:
                    tx = 2 + pw + 1 + (sw + 1 if three else 0)
                    twid = w - 2 - tx
                    hgt = max(len(L), avail_h - 2)
                    self.box(y, tx, twid, "SATELLITES", head + rows[: hgt - 1] if rows else head + [("no satellites reported yet", 3)], height=hgt)
                else:
                    ty = y + len(L) + 2
                    self.box(ty, 2, pw, "SATELLITES", head + rows[: max(1, h - ty - 6)] or head, height=None)
                if three and sw >= 24:
                    # sky view (polar plot)
                    sx = 2 + pw + 1
                    hgt = max(len(L), avail_h - 2)
                    self.box(y, sx, sw, "SKY VIEW", [], height=hgt)
                    R = max(3, min((hgt - 3) // 2, (sw - 8) // 4))
                    ccx, ccy = sx + sw // 2, y + 1 + hgt // 2
                    for el in (0, 30, 60):
                        rr = (90 - el) / 90.0 * R
                        for deg in range(0, 360, 4):
                            a = math.radians(deg)
                            self.put(ccy - int(round(rr * math.cos(a))), ccx + int(round(rr * math.sin(a) * 2)), "·", self.cp(10))
                    for t_, dy_, dx_ in (("N", -R - 1, 0), ("S", R + 1, 0), ("W", 0, -2 * R - 2), ("E", 0, 2 * R + 2)):
                        self.put(ccy + dy_, ccx + dx_, t_, self.cp(9) | curses.A_BOLD)
                    self.put(ccy, ccx, "+", self.cp(10))
                    for s in sorted(sats, key=lambda s: bool(s.get("used"))):
                        if s.get("el") is None or s.get("az") is None or s["el"] < 0:
                            continue
                        rr = (90 - s["el"]) / 90.0 * R
                        a = math.radians(s["az"])
                        lab = sat_id(s)
                        self.put(ccy - int(round(rr * math.cos(a))), ccx + int(round(rr * math.sin(a) * 2)) - 1, lab,
                                 self.cp(9) | curses.A_BOLD if s.get("used") else self.cp(11) if s.get("ss") else self.cp(10))
                    self.put(y + hgt, sx + 2, "bright = used for the fix"[: sw - 4], self.cp(10))
                msg = self.msg if self.msg and time.time() - self.msg_t < 8 else ""
                if msg:
                    self.put(h - 3, max(2, (w - len(msg)) // 2), msg, self.cp(9) | curses.A_BOLD)
                self.screen_footer("[R] restart GPS")
                scr.refresh()
                ch = scr.getch()
                if self.screen_nav(ch):
                    break
                if ch in (ord("r"), ord("R")):
                    self.say("Restarting the GPS...")

                    def job():
                        r = quiet(["sudo", "-n", "/usr/bin/systemctl", "restart", "gpsd.socket", "gpsd"], timeout=30)
                        return ("GPS restarted - give it 30 to 60 seconds for a fix" if r and r.returncode == 0
                                else "GPS restart failed (the Restart GPS setup may be missing)")
                    self.in_thread(job)
        finally:
            g.alive = False


# =====================================================================
#  Logger screen  (mixed into App)
# =====================================================================
F_CONTEST = [("call", "CALL", 12), ("cls", "CLASS", 4), ("sec", "SECTION", 4)]
F_GENERAL = [("call", "CALL", 12), ("rst_s", "SENT", 4), ("rst_r", "RCVD", 4), ("name", "NAME", 12), ("grid", "GRID", 6),
             ("park", "THEIR PARK", 10), ("note", "NOTE", 22)]
FREE_TEXT = ("name", "note")
ALLOWED = {"call": "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/.", "cls": "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
           "sec": "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "rst_s": "0123456789+-", "rst_r": "0123456789+-",
           "grid": "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", "park": "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-,"}


def default_rst(mode):
    c = mode_cat(mode)
    return "599" if c == "CW" else "59" if c == "PH" else ""


class LogScreens:
    # ----- small reusable pop-ups
    def _menu(self, title, options, sel=0, note=""):
        scr = self.scr
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            bw = min(w - 4, max(len(title) + 8, max(len(o) for o in options) + 8, len(note) + 6))
            x, y = (w - bw) // 2, max(2, (h - len(options) - 6) // 2)
            self.box(y, x, bw, title, [], self.cp(12) | curses.A_BOLD, height=len(options) + (2 if note else 0))
            for i, o in enumerate(options):
                self.put(y + 1 + i, x + 1, (" ► " if i == sel else "   ") + o.ljust(bw - 5), self.cp(13) | curses.A_BOLD if i == sel else self.cp(11))
            if note:
                self.put(y + len(options) + 2, x + 2, note[: bw - 4], self.cp(10))
            f = "↑↓ choose   Enter = OK   Esc = cancel"
            self.put(h - 2, (w - len(f)) // 2, f, self.cp(10) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            if ch == curses.KEY_UP:
                sel = (sel - 1) % len(options)
            elif ch == curses.KEY_DOWN:
                sel = (sel + 1) % len(options)
            elif ch in (10, 13, curses.KEY_ENTER):
                self.repaint = True
                return sel
            elif ch == 27:
                self.repaint = True
                return None
            elif 48 < ch < 58 and ch - 49 < len(options):
                self.repaint = True
                return ch - 49

    def _prompt(self, title, initial="", maxlen=30, allowed=None, upper=True, secret=False):
        scr = self.scr
        buf = initial
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            bw = min(w - 4, max(len(title) + 8, maxlen + 10))
            x, y = (w - bw) // 2, h // 2 - 2
            self.box(y, x, bw, title, [("", 0)], self.cp(12) | curses.A_BOLD)
            self.put(y + 1, x + 2, (("*" * len(buf) if secret else buf) + "_").ljust(maxlen + 1), self.cp(13) | curses.A_BOLD)
            f = "Type, then Enter = OK   Esc = cancel"
            self.put(h - 2, (w - len(f)) // 2, f, self.cp(10) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            if ch in (10, 13, curses.KEY_ENTER):
                self.repaint = True
                return buf.strip()
            if ch == 27:
                self.repaint = True
                return None
            if ch in (curses.KEY_BACKSPACE, 127, 8):
                buf = buf[:-1]
            elif 31 < ch < 127 and len(buf) < maxlen:
                c = chr(ch).upper() if upper else chr(ch)
                if allowed is None or c in allowed:
                    buf += c

    def _view_text(self, title, text, footer="[Esc] back"):
        scr = self.scr
        lines, top = text.split("\n"), 0
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " %s " % title
            self.put(1, (w - len(t)) // 2, t, self.cp(13) | curses.A_BOLD)
            for i, l in enumerate(lines[top: top + h - 6]):
                self.put(3 + i, 4, l[: w - 8], self.cp(11))
            self.put(h - 2, (w - len(footer)) // 2, footer, self.cp(10) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            if ch in (27, ord("q"), ord("Q"), 10, 13):
                self.repaint = True
                return
            if ch == curses.KEY_DOWN:
                top = min(max(0, len(lines) - 5), top + 1)
            elif ch == curses.KEY_UP:
                top = max(0, top - 1)

    # ----- bonus points (ARRL FD) / objectives (Winter FD)
    def _bonus_screen(self, book, log):
        scr = self.scr
        sel = 0
        while True:
            log = book.get_log(log["id"])
            s = log["settings"]
            fd = fd_settings()
            res = score_log(log, book.qsos(log["id"]))
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            if log["kind"] == "fd":
                t = " BONUS POINTS & POWER - %s " % log["name"]
                items = [("power", None)] + [(b[0], b) for b in FD_BONUSES]
                bon = s.get("bonus", {})
                lines = []
                for key, b in items:
                    if key == "power":
                        p = s.get("power", 2)
                        lines.append(("POWER MULTIPLIER  ◄ x%d ►  %s" % (p, dict(FD_POWER)[p]), True))
                        continue
                    _, text, each, mx, classes, typ = b
                    ok = fd["cls"] in classes
                    v = bon.get(key)
                    if typ == "count":
                        mark = "◄ %d ►" % int(v or 0)
                    else:
                        mark = "[x]" if v else "[ ]"
                    extra = ("  = 100 x %d transmitter%s" % (fd["tx"], "s" if fd["tx"] > 1 else "")) if key == "emerg" else ""
                    lines.append(("%-6s %-48s %s%s" % (mark, text, ("%d pts" % each) if typ != "count" else "max %d" % mx, extra)
                                  if ok else "  --   %-48s not for Class %s" % (text, fd["cls"]), ok))
                summ = "QSO points %d x %d  +  bonus %d  =  SCORE %d" % (res["qpts"], res["mult"], res["bonus"], res["total"])
                tip = "Space / Enter = tick or untick   ←→ = change a number or the power   These follow the 2026 ARRL rules - check them each year."
            else:
                t = " WINTER FIELD DAY OBJECTIVES - %s " % log["name"]
                items = [(o[0], o) for o in WFD_OBJECTIVES]
                obj = s.get("obj", {})
                lines = [("%s %-34s x%d" % ("[x]" if obj.get(k) else "[ ]", text, m), True) for k, text, m in WFD_OBJECTIVES]
                summ = "QSO points %d x objectives %d  =  SCORE %d      (you've worked %d bands, %d modes)" % (
                    res["qpts"], res["om"], res["total"], len(res["bands"]), len(res["cats"]))
                tip = "Space / Enter = tick or untick.  From the 2025 Winter Field Day rules - check them each year."
            self.put(1, (w - len(t)) // 2, t, self.cp(13) | curses.A_BOLD)
            for i, (txt, ok) in enumerate(lines):
                a = self.cp(13) | curses.A_BOLD if i == sel else (self.cp(11) if ok else self.cp(10))
                self.put(3 + i, 4, (" " + txt)[: w - 8].ljust(min(w - 8, 100)), a)
            self.put(4 + len(lines), 4, summ, self.cp(9) | curses.A_BOLD)
            self.put(h - 3, max(2, (w - len(tip)) // 2), tip[: w - 4], self.cp(10))
            self.put(h - 2, (w - 10) // 2, "[Esc] back", self.cp(10) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            if ch in (27, ord("q"), ord("Q")):
                self.repaint = True
                return
            if ch == curses.KEY_UP:
                sel = (sel - 1) % len(lines)
            elif ch == curses.KEY_DOWN:
                sel = (sel + 1) % len(lines)
            elif ch in (ord(" "), 10, 13, curses.KEY_ENTER, curses.KEY_LEFT, curses.KEY_RIGHT):
                key, b = items[sel]
                d = -1 if ch == curses.KEY_LEFT else 1
                if log["kind"] == "fd":
                    if key == "power":
                        order = [5, 2, 1]
                        s["power"] = order[(order.index(s.get("power", 2)) + d) % 3]
                    elif fd["cls"] in b[4]:
                        bon = s.setdefault("bonus", {})
                        if b[5] == "count":
                            bon[key] = max(0, int(bon.get(key) or 0) + (d if ch in (curses.KEY_LEFT, curses.KEY_RIGHT) else 1))
                        else:
                            bon[key] = not bon.get(key)
                else:
                    obj = s.setdefault("obj", {})
                    obj[key] = not obj.get(key)
                book.update_log(log["id"], sett=s)

    # ----- edit / delete contacts
    def _edit_qso(self, book, q, log):
        scr = self.scr
        contest = log["kind"] in ("fd", "wfd")
        flds = [("time", "TIME (UTC)", time.strftime("%Y-%m-%d %H:%M", time.gmtime(q["ts"]))), ("band", "BAND", q["band"] or ""),
                ("mode", "MODE", q["mode"] or ""), ("call", "CALL", q["call"])]
        if contest:
            flds += [("cls", "CLASS", q.get("cls") or ""), ("sec", "SECTION", q.get("sec") or "")]
        else:
            flds += [("rst_s", "SENT", q.get("rst_s") or ""), ("rst_r", "RCVD", q.get("rst_r") or ""), ("name", "NAME", q.get("name") or ""),
                     ("grid", "GRID", q.get("grid") or ""), ("park", "THEIR PARK", q.get("park") or ""), ("note", "NOTE", q.get("note") or "")]
        vals = {k: v for k, _, v in flds}
        sel, err = 0, ""
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " EDIT CONTACT #%d " % q["id"]
            self.put(1, (w - len(t)) // 2, t, self.cp(13) | curses.A_BOLD)
            for i, (k, lab, _) in enumerate(flds):
                a = self.cp(13) | curses.A_BOLD if i == sel else self.cp(11)
                self.put(3 + i, 6, "%-12s %s" % (lab, vals[k] + ("_" if i == sel else "")), a)
            self.put(4 + len(flds), 6, "Bands: " + " ".join(BAND_NAMES), self.cp(10))
            self.put(5 + len(flds), 6, "Modes: " + " ".join(MODES), self.cp(10))
            if err:
                self.put(7 + len(flds), 6, err, self.cp(17) | curses.A_BOLD)
            f = "↑↓ / Tab pick a line   type to change it   Enter = save   Esc = cancel"
            self.put(h - 2, (w - len(f)) // 2, f, self.cp(10) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            k = flds[sel][0]
            if ch == 27:
                self.repaint = True
                return
            if ch in (curses.KEY_UP, curses.KEY_BTAB):
                sel = (sel - 1) % len(flds)
            elif ch in (curses.KEY_DOWN, 9):
                sel = (sel + 1) % len(flds)
            elif ch in (curses.KEY_BACKSPACE, 127, 8):
                vals[k] = vals[k][:-1]
            elif ch in (10, 13, curses.KEY_ENTER):
                try:
                    ts = calendar.timegm(time.strptime(vals["time"].strip(), "%Y-%m-%d %H:%M"))
                except ValueError:
                    err = "Time must look like 2026-06-27 18:05"
                    continue
                band = vals["band"].strip().lower()
                if band not in BAND_NAMES:
                    err = "Band must be one of the list below"
                    continue
                upd = {kk: vals[kk].strip() for kk, _, _ in flds if kk not in ("time",)}
                upd.update(ts=ts, band=band, mode=vals["mode"].strip().upper(), call=vals["call"].strip().upper())
                book.update(q["id"], **upd)
                self.say("Saved contact #%d" % q["id"])
                self.repaint = True
                return
            elif 31 < ch < 127:
                c = chr(ch)
                vals[k] += c if k in FREE_TEXT or k in ("time", "band") else c.upper()

    def _edit_list(self, book, log):
        scr = self.scr
        sel = 0
        while True:
            rows = book.qsos(log["id"])
            score_log(log, rows)
            rows = list(reversed(rows))
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " EDIT CONTACTS - %s (%d) " % (log["name"], len(rows))
            self.put(1, (w - len(t)) // 2, t, self.cp(13) | curses.A_BOLD)
            if not rows:
                self.put(4, 6, "No contacts in this log yet.", self.cp(10))
            sel = max(0, min(sel, len(rows) - 1))
            view = h - 6
            top = max(0, sel - view + 1)
            for i, q in enumerate(rows[top: top + view]):
                n = len(rows) - (top + i)
                line = "%4d  %s  %-5s %-6s %-11s %-12s %s" % (
                    n, time.strftime("%m-%d %H:%M", time.gmtime(q["ts"])), q["band"], q["mode"], q["call"],
                    ("%s %s" % (q.get("cls") or "", q.get("sec") or "")) if log["kind"] in ("fd", "wfd") else
                    ("%s/%s" % (q.get("rst_s") or "-", q.get("rst_r") or "-")),
                    ("DUPE" if q.get("dupe") else "") + ("  (from WSJT-X)" if q.get("source") == "wsjtx" else ""))
                a = self.cp(13) | curses.A_BOLD if top + i == sel else (self.cp(10) if q.get("dupe") else self.cp(11))
                self.put(3 + i, 4, line[: w - 8].ljust(min(w - 8, 90)), a)
            if self.confirm:
                self.put(h - 3, 4, self.confirm[0], self.cp(17) | curses.A_BOLD | curses.A_REVERSE)
            f = "↑↓ PgUp PgDn choose   Enter = edit   D = delete   [Esc] back"
            self.put(h - 2, (w - len(f)) // 2, f, self.cp(10) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if self.confirm:
                fn, self.confirm = self.confirm[1], None
                if ch in (ord("y"), ord("Y")):
                    fn()
                continue
            if ch in (27, ord("q"), ord("Q")):
                self.repaint = True
                return
            if ch == curses.KEY_UP:
                sel -= 1
            elif ch == curses.KEY_DOWN:
                sel += 1
            elif ch == curses.KEY_PPAGE:
                sel -= view
            elif ch == curses.KEY_NPAGE:
                sel += view
            elif rows and ch in (10, 13, curses.KEY_ENTER):
                self._edit_qso(book, rows[sel], log)
            elif rows and ch in (ord("d"), ord("D"), curses.KEY_DC):
                q = rows[sel]
                self.confirm = ("Delete %s (%s %s)?  Y = yes, any other key = no " % (q["call"], q["band"], q["mode"]),
                                lambda qid=q["id"]: book.delete(qid))

    # ----- log menu (F3)
    def _log_menu(self, book, log):
        kind = log["kind"]
        contest = kind in ("fd", "wfd")
        acts = [("switch", "Switch to another log"), ("new", "Start a new log")]
        if kind == "fd":
            acts.append(("bonus", "Bonus points and power multiplier"))
        if kind == "wfd":
            acts.append(("bonus", "Objectives (score multipliers)"))
        if kind == "pota":
            acts.append(("park", "My park (POTA reference)"))
        acts.insert(2, ("desk", "Export to the Desktop (everything for submitting)"))
        if contest:
            acts += [("cab", "Export Cabrillo log (for contest submission)"), ("sum", "Score summary (band/mode totals for the entry form)")]
        acts += [("map", "Contact map (where your contacts are, with the gray line)"),
                 ("adif", "Export ADIF (LoTW, QRZ, POTA, other loggers)"), ("station", "Station / Field Day settings"), ("rename", "Rename this log"),
                 ("close", "Close the logbook")]
        i = self._menu("LOG: " + log["name"], [t for _, t in acts])
        if i is None:
            return
        a = acts[i][0]
        if a == "close":
            return "close"
        if a == "map":
            self.contact_map(book, embedded=True)
            return
        if a == "switch":
            logs = book.logs()
            j = self._menu("SWITCH LOG", ["%s   (%s, %d contacts)" % (l["name"], KIND_NAMES.get(l["kind"], l["kind"]), l["n"]) for l in logs],
                           sel=[l["id"] for l in logs].index(log["id"]))
            if j is not None:
                book.set_active(logs[j]["id"])
                self.say("Now logging into: " + logs[j]["name"])
        elif a == "new":
            kinds = [("fd", "ARRL Field Day %d" % event_year("fd")), ("wfd", "Winter Field Day %d" % event_year("wfd")),
                     ("general", "Everyday log"), ("pota", "POTA activation")]
            j = self._menu("NEW LOG", [t for _, t in kinds])
            if j is None:
                return
            k, name = kinds[j]
            sett = {}
            if k == "fd":
                name = "Field Day %d" % event_year("fd")
                sett = {"power": 2, "bonus": {}}
            elif k == "wfd":
                sett = {"obj": {}}
            elif k == "pota":
                park = self._prompt("YOUR PARK (e.g. K-1234)", "", 12, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-,")
                if not park:
                    return
                sett = {"my_park": park}
                name = "POTA %s %s" % (park, time.strftime("%Y-%m-%d", time.gmtime()))
            elif k == "general":
                name = self._prompt("NAME FOR THE NEW LOG", "Everyday Log %d" % (len(book.logs()) + 1), 30, upper=False) or ""
                if not name:
                    return
            same = [l for l in book.logs() if l["name"] == name]
            if same:
                book.set_active(same[0]["id"])
                self.say("That log already exists - now logging into: " + name)
            else:
                book.set_active(book.new_log(name, k, sett))
                self.say("Started a new log: " + name)
        elif a == "bonus":
            self._bonus_screen(book, log)
        elif a == "park":
            park = self._prompt("YOUR PARK (e.g. K-1234)", log["settings"].get("my_park", ""), 12, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-,")
            if park:
                s = log["settings"]
                s["my_park"] = park
                book.update_log(log["id"], sett=s)
        elif a == "desk":
            self._export_desktop(book, log)
        elif a in ("cab", "adif", "sum"):
            rows = book.qsos(log["id"])
            res = score_log(log, rows)
            try:
                if a == "cab":
                    p = export_cabrillo(log, rows, res)
                    self._view_text("CABRILLO SAVED", "Saved to:\n  %s\n\nUpload this file with your entry (ARRL Field Day web form,\nor Winter Field Day log submission).\n\n%s"
                                    % (p, "\n".join(open(p).read().splitlines()[:30])))
                elif a == "adif":
                    p = export_adif(log, rows)
                    self._view_text("ADIF SAVED", "Saved to:\n  %s\n\n%d contacts.  Upload it to LoTW (through TQSL), QRZ, or the POTA site." % (p, len(rows)))
                else:
                    p = export_summary(log, res)
                    self._view_text("SCORE SUMMARY", summary_text(log, res) + "\n\nSaved to %s" % p)
            except OSError as ex:
                self.say("Could not save: %s" % ex)
        elif a == "station":
            self.fieldday_screen()
        elif a == "rename":
            name = self._prompt("NEW NAME FOR THIS LOG", log["name"], 30, upper=False)
            if name:
                book.update_log(log["id"], name=name)

    def _export_desktop(self, book, log):
        rows = book.qsos(log["id"])
        if not rows:
            self.say("This log has no contacts yet")
            return
        fd = fd_settings()
        s = log["settings"]
        if log["kind"] in ("fd", "wfd"):
            for key, label, dflt in (("name", "YOUR NAME (contact person on the entry)", OWNER_NAME),
                                     ("email", "YOUR EMAIL (for the entry)", CONTACT_EMAIL)):
                if not fd.get(key):
                    v = self._prompt(label, dflt, 40, upper=False)
                    if v is None:
                        return
                    fd[key] = v
                    save_settings(fd=fd)
            if log["kind"] == "wfd" and not s.get("wfd_power"):
                i = self._menu("POWER FOR THIS WFD ENTRY", ["LOW - up to 100 watts", "QRP - 5 W digital/CW, 10 W phone"],
                               note="Winter Field Day power category")
                if i is None:
                    return
                s["wfd_power"] = "QRP" if i == 1 else "LOW"
                book.update_log(log["id"], sett=s)
                log = book.get_log(log["id"]) or log
        res = score_log(log, rows)
        try:
            folder, made = export_to_desktop(log, rows, res)
        except OSError as ex:
            self.say("Could not save: %s" % ex)
            return
        self._view_text("EXPORTED TO THE DESKTOP", "Saved in this folder:\n  %s\n\n%s\n\n%d contacts.  No internet needed to make these.\n"
                        "Open HOW TO SUBMIT.txt for the next steps when you're online."
                        % (folder, "\n".join("  - " + m for m in made), len(rows)))

    # ----- the logger itself
    def log_screen(self):
        scr = self.scr
        book = Logbook()
        st = settings()
        band = st.get("log_band", "20m")
        mode = st.get("log_mode", "SSB")
        freq = None
        vals, focus, force, hint_until, prefilled = {}, 0, None, 0, set()
        log, rows, res, last = None, [], None, 0
        while True:
            now = time.time()
            if now - last > 1.0 or log is None:
                log = book.active()
                rows = book.qsos(log["id"])
                res = score_log(log, rows)
                last = now
            kind = log["kind"]
            contest = kind in ("fd", "wfd")
            bands = [b for b in BAND_NAMES if not (contest and b in NOT_IN_FD)]
            if band not in bands:
                band = "20m"
            fields = F_CONTEST if contest else F_GENERAL
            focus = min(focus, len(fields) - 1)
            fd = fd_settings()
            call = vals.get("call", "")
            # ----- live hint
            hint, hl = "", 0
            if re.fullmatch(r"\d+(\.\d+)?", call or "x"):
                hint, hl = "Enter = set the frequency to %s" % call, 1
            elif len(call) >= 3:
                prev = [q for q in rows if q["call"] == call]
                cat = mode_cat(mode)
                if contest:
                    d = [q for q in prev if q["band"] == band and q["cat"] == cat]
                    if d:
                        hint, hl = "DUPE - already worked %s on %s %s at %sZ (scores 0)" % (call, band, cat, time.strftime("%H:%M", time.gmtime(d[0]["ts"]))), 2
                    elif prev:
                        hint, hl = "Worked before on %s - new band/mode, it counts!" % ", ".join(sorted({"%s %s" % (q["band"], q["cat"]) for q in prev})), 1
                    else:
                        hint, hl = "New station", 1
                    sec = vals.get("sec", "")
                    if sec:
                        if sec not in SEC_NAME:
                            hint, hl = hint + "   ·   %s isn't a known section" % sec, 2
                        elif sec not in res["secs"]:
                            hint += "   ·   NEW SECTION: %s (%s)!" % (sec, SEC_NAME[sec])
                elif prev:
                    p = prev[-1]
                    hint, hl = "Worked %d time%s before - last on %s %s, %s" % (len(prev), "s" if len(prev) > 1 else "", p["band"], p["mode"],
                                                                           time.strftime("%Y-%m-%d", time.gmtime(p["ts"]))), 1
            if self.msg and now - self.msg_t < 5 and now < hint_until:
                hint, hl = self.msg, 1
            # ----- draw
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " LOGBOOK "
            self.put(1, (w - len(t)) // 2, t, self.cp(13) | curses.A_BOLD)
            if contest:
                top = "%s   ·   %s   ·   %d contacts   ·   score %d" % (log["name"], fd_exchange(fd), res["good"], res.get("total", 0))
            else:
                top = "%s   ·   %d contact%s%s" % (log["name"], res["n"], "" if res["n"] == 1 else "s", ("   ·   my park " + log["settings"].get("my_park", "")) if kind == "pota" else "")
            self.put(2, 3, top[: w - 30], self.cp(9) | curses.A_BOLD)
            utc = "UTC " + time.strftime("%H:%M:%S", time.gmtime())
            self.put(2, w - len(utc) - 3, utc, self.cp(11) | curses.A_BOLD)
            # entry box
            fa = self.cp(12) | curses.A_BOLD
            fq = (" · %.3f MHz" % (freq / 1000.0)) if freq else ""
            et = "NEW CONTACT  ─  %s  ·  %s (%s)%s" % (band, mode, {"CW": "CW", "PH": "phone", "DG": "digital"}[mode_cat(mode)], fq)
            ew = w - 4
            self.box(3, 2, ew, et, [("", 0), ("", 0)], fa)
            x = 4
            for i, (k, lab, wd) in enumerate(fields):
                v = vals.get(k, "")
                shown = v + ("_" if i == focus else "")
                if not v and k in ("rst_s", "rst_r") and i != focus:
                    shown = default_rst(mode)
                if x + len(lab) + wd + 4 > w - 4:
                    break
                self.put(4, x, lab, self.cp(10) | curses.A_BOLD)
                x += len(lab) + 1
                self.put(4, x, " " + shown[-wd:].ljust(wd) + " ", self.cp(13) | curses.A_BOLD if i == focus else self.cp(9) | curses.A_BOLD | curses.A_UNDERLINE)
                x += wd + 4
            self.put(5, 4, ("► " + hint)[: ew - 4] if hint else "", self.cp(17) | curses.A_BOLD if hl == 2 else self.cp(9) | curses.A_BOLD if hl == 1 else self.cp(10))
            # right column: score, bands, sections
            rw = 46 if w >= 120 else 0
            lw = w - 4 - (rw + 1 if rw else 0)
            y0 = 7
            avail = h - y0 - 3
            if rw:
                rx = w - 2 - rw
                if kind == "fd":
                    sl = [("CONTACTS    %d%s" % (res["good"], ("   (+%d dupes)" % res["dupes"]) if res["dupes"] else ""), 0),
                          ("QSO POINTS  %d" % res["qpts"], 0), ("POWER       x%d" % res["mult"], 0), ("BONUS       +%d   (F3 to claim)" % res["bonus"], 0),
                          ("SCORE       %d" % res["total"], 1), ("RATE        %d/hr now · %d last hour" % (res["rate10"], res["rate60"]), 0)]
                elif kind == "wfd":
                    sl = [("CONTACTS    %d%s" % (res["good"], ("   (+%d dupes)" % res["dupes"]) if res["dupes"] else ""), 0),
                          ("QSO POINTS  %d" % res["qpts"], 0), ("OBJECTIVES  x%d   (F3 to claim)" % res["om"], 0),
                          ("SCORE       %d" % res["total"], 1), ("RATE        %d/hr now · %d last hour" % (res["rate10"], res["rate60"]), 0)]
                else:
                    today = time.strftime("%Y%m%d", time.gmtime())
                    sl = [("CONTACTS    %d" % res["n"], 1),
                          ("TODAY (UTC) %d" % sum(1 for q in rows if time.strftime("%Y%m%d", time.gmtime(q["ts"])) == today), 0),
                          ("FROM WSJT-X %d" % sum(1 for q in rows if q.get("source") == "wsjtx"), 0),
                          ("RATE        %d/hr now · %d last hour" % (res["rate10"], res["rate60"]), 0)]
                yy = y0 + self.box(y0, rx, rw, "SCORE" if contest else "TOTALS", sl, fa)
                used = [b for b in bands if any((b, c) in res["table"] for c in ("CW", "PH", "DG")) or b == band]
                bl = [("%-7s %5s %5s %5s" % ("BAND", "CW", "PHONE", "DIGI"), 1)]
                for b in used:
                    bl.append(("%-7s %5d %5d %5d%s" % (b, res["table"].get((b, "CW"), 0), res["table"].get((b, "PH"), 0),
                                                      res["table"].get((b, "DG"), 0), "   ◄" if b == band else ""), 1 if b == band else 0))
                room = h - 3 - yy - 2
                if room >= 3:
                    yy += self.box(yy, rx, rw, "BANDS & MODES", bl[: room], fa)
                room = h - 3 - yy - 2
                if contest and room >= 3:
                    codes = [c for c, _ in SECTIONS]
                    per = (rw - 4) // 4
                    self.box(yy, rx, rw, "SECTIONS %d/%d" % (len(res["secs"]), len(codes)), [], fa, height=room)
                    for i, c in enumerate(codes):
                        r_, c_ = divmod(i, per)
                        if r_ >= room:
                            break
                        self.put(yy + 1 + r_, rx + 2 + c_ * 4, c, self.cp(9) | curses.A_BOLD if c in res["secs"] else self.cp(10))
            # recent contacts
            recent = list(reversed(rows))[: max(0, avail - 3)]
            if contest:
                head = "%5s %-6s %-6s %-3s %-11s %-5s %-5s %s" % ("#", "UTC", "BAND", "MD", "CALL", "CLASS", "SECT", "PTS")
            else:
                head = "%5s %-11s %-6s %-6s %-11s %-9s %-12s %-7s %-9s %s" % ("#", "UTC", "BAND", "MODE", "CALL", "RST S/R", "NAME", "GRID", "PARK", "NOTE")
            ll = [(head, 1)]
            for i, q in enumerate(recent):
                n = len(rows) - i
                src = " FT8*" if q.get("source") == "wsjtx" else ""
                if contest:
                    ll.append(("%5d %-6s %-6s %-3s %-11s %-5s %-5s %s%s" % (n, time.strftime("%H:%M", time.gmtime(q["ts"])), q["band"], q["cat"], q["call"],
                                                                       q.get("cls") or "", q.get("sec") or "", "DUPE" if q["dupe"] else q["pts"], src),
                               3 if q["dupe"] else 0))
                else:
                    ll.append(("%5d %-11s %-6s %-6s %-11s %-9s %-12s %-7s %-9s %s" % (
                        n, time.strftime("%m-%d %H:%M", time.gmtime(q["ts"])), q["band"], q["mode"], q["call"],
                        "%s/%s" % (q.get("rst_s") or "-", q.get("rst_r") or "-"), (q.get("name") or "")[:12], (q.get("grid") or "")[:7],
                        (q.get("park") or "")[:9], (q.get("note") or "") + src), 0))
            if not recent:
                ll.append(("No contacts yet. Type a call sign above and press Enter.", 3))
            self.box(y0, 2, lw, "CONTACTS (newest first)", ll, fa, height=max(1, avail - 2))
            # station line: call, section (from where you are), Field Day exchange
            hot, dim = self.cp(9) | curses.A_BOLD, self.cp(10) | curses.A_BOLD
            segs = [("◆ ", hot), (fd["call"], hot), ("     SECTION ", dim), (fd["sec"], hot),
                    ("  %s (%s)" % (SEC_NAME.get(fd["sec"], "?"), fd["sec_src"]), dim),
                    ("     %s " % fd_event_name(fd), dim), (fd_exchange(fd), hot), ("     F5 change", self.cp(10))]
            tot = sum(len(t_) for t_, _ in segs)
            if tot > w - 4:
                segs[4] = ("  %s" % SEC_NAME.get(fd["sec"], "?"), dim)
                tot = sum(len(t_) for t_, _ in segs)
            sx = max(2, (w - tot) // 2)
            for t_, a_ in segs:
                self.put(h - 3, sx, t_[: max(0, w - 2 - sx)], a_)
                sx += len(t_)
            keys = "Tab next box  Enter LOG IT  ↑↓ band  ←→ mode  type a frequency to set it  F3 log menu  F4 edit  F5 Field Day  F9 close  Esc clear"
            self.put(h - 2, max(1, (w - len(keys)) // 2), keys[: w - 2], self.cp(10) | curses.A_BOLD)
            scr.refresh()
            # ----- keys
            ch = scr.getch()
            if ch == -1:
                continue
            k = fields[focus][0]
            if ch == curses.KEY_RESIZE:
                self.repaint = True
            elif ch == 27:
                if any(vals.values()):
                    vals, focus, force, prefilled = {}, 0, None, set()
                elif self.tabscreen:
                    go_menu()
                else:
                    self.repaint = True
                    return
            elif ch in (9, ord(" ")) and not (ch == ord(" ") and k in FREE_TEXT):
                if k == "call" and contest and vals.get("call") and not vals.get("cls") and not vals.get("sec"):
                    prev = [q for q in rows if q["call"] == vals["call"] and q.get("cls")]
                    if prev:
                        vals["cls"], vals["sec"] = prev[-1]["cls"], prev[-1]["sec"]
                        prefilled = {"cls", "sec"}               # typing in these boxes replaces the filled-in text
                prefilled.discard(k)
                focus = (focus + 1) % len(fields)
            elif ch == curses.KEY_BTAB:
                focus = (focus - 1) % len(fields)
            elif ch in (curses.KEY_UP, curses.KEY_PPAGE, curses.KEY_DOWN, curses.KEY_NPAGE):
                d = 1 if ch in (curses.KEY_UP, curses.KEY_PPAGE) else -1
                band = bands[max(0, min(len(bands) - 1, bands.index(band) + d))]
                freq = None
                save_settings(log_band=band)
            elif ch in (curses.KEY_LEFT, curses.KEY_RIGHT, curses.KEY_F2):
                d = -1 if ch == curses.KEY_LEFT else 1
                mode = MODES[(MODES.index(mode) + d) % len(MODES)] if mode in MODES else MODES[0]
                save_settings(log_mode=mode)
            elif ch == curses.KEY_F3:
                if self._log_menu(book, log) == "close":
                    self.repaint = True
                    return
                last = 0
            elif ch == curses.KEY_F5:
                self.fieldday_screen()
                last = 0
            elif ch == curses.KEY_F9:
                self.repaint = True
                return
            elif ch == curses.KEY_F4:
                self._edit_list(book, log)
                last = 0
            elif ch in (curses.KEY_BACKSPACE, 127, 8):
                prefilled.discard(k)
                vals[k] = vals.get(k, "")[:-1]
                force, hint_until = None, 0
            elif ch in (10, 13, curses.KEY_ENTER):
                call = vals.get("call", "").strip()
                if re.fullmatch(r"\d+(\.\d+)?", call):
                    v = float(call)
                    khz = v * 1000 if v < 1300 and "." in call or v < 1000 else v
                    b = band_for_mhz(khz / 1000.0)
                    if b and b in bands:
                        band, freq = b, khz
                        save_settings(log_band=band)
                        self.say("Frequency %.3f MHz (%s)" % (khz / 1000.0, b))
                    else:
                        self.say("%s isn't in a band you can use in this log" % call)
                    hint_until = time.time() + 3
                    vals["call"] = ""
                    continue
                if len(call) < 3 or not re.search(r"\d", call):
                    self.say("Type the other station's call sign first")
                    hint_until = time.time() + 3
                    focus = 0
                    continue
                q = dict(call=call, band=band, mode=mode, freq=freq, source="manual", my_call=fd["call"])
                lat, lon, _ = self.watch.loc
                if lat is not None:
                    q["my_grid"] = grid(lat, lon)
                problem = ""
                if contest:
                    cls, sec = vals.get("cls", "").strip(), vals.get("sec", "").strip()
                    q.update(cls=cls, sec=sec, my_exch=fd_exchange(fd))
                    pat = r"\d{1,2}[A-F]" if kind == "fd" else r"\d{1,2}[HIOM]"
                    if not cls or not sec:
                        self.say("Fill in the class and section too")
                        hint_until = time.time() + 3
                        focus = 1 if not cls else 2
                        continue
                    if not re.fullmatch(pat, cls):
                        problem = "%s doesn't look like a %s class (like %s)" % (cls, "Field Day" if kind == "fd" else "Winter FD", "1B" if kind == "fd" else "1O")
                    elif sec not in SEC_NAME:
                        problem = "%s isn't a known section" % sec
                    elif any(r["call"] == call and r["band"] == band and r["cat"] == mode_cat(mode) for r in rows):
                        problem = "DUPE on %s %s" % (band, mode_cat(mode))
                else:
                    for kk in ("rst_s", "rst_r", "name", "grid", "park", "note"):
                        if vals.get(kk):
                            q[kk] = vals[kk].strip()
                    q.setdefault("rst_s", default_rst(mode))
                    q.setdefault("rst_r", default_rst(mode))
                    if q.get("grid"):
                        q["grid"] = q["grid"][:4].upper() + q["grid"][4:].lower()
                    if kind == "pota":
                        q["my_park"] = log["settings"].get("my_park", "")
                sig = (call, vals.get("cls"), vals.get("sec"), band, mode)
                if problem and force != sig:
                    force = sig
                    self.say(problem + " - press Enter again to log it anyway")
                    hint_until = time.time() + 5
                    continue
                n = book.add(log["id"], **q)
                self.say("Logged %s on %s %s  (#%d)" % (call, band, mode, len(rows) + 1))
                hint_until = time.time() + 4
                vals, focus, force, last, prefilled = {}, 0, None, 0, set()
            elif 31 < ch < 127:
                c = chr(ch)
                if k not in FREE_TEXT:
                    c = c.upper()
                    if c not in ALLOWED.get(k, c):
                        continue
                lim = {"call": 12, "cls": 3, "sec": 3, "rst_s": 4, "rst_r": 4, "grid": 6, "park": 20, "name": 20, "note": 60}.get(k, 20)
                if k in prefilled:
                    vals[k] = ""
                    prefilled.discard(k)
                if len(vals.get(k, "")) < lim:
                    vals[k] = vals.get(k, "") + c
                    force, hint_until = None, 0


# ---------- digital modes cheat sheet (built in) ----------
# Blocks: ("p", text)  ("sub", text)  ("ul", [items])  ("ol", [items])  ("table", [header], [[row], ...])
# Text between `backticks` shows highlighted, like commands you type.
CHEAT = [
    ("DOING IT IN GO BAG COMMAND", [
        ("p", "Each mode has its own screen, so you do not need to open WSJT-X or Fldigi separately."),
        ("table", ["MODE", "GO BAG SCREEN", "HOW TO OPEN"],
         [["FT8", "FT8 / FT4 Station", "D then 1"],
          ["CW (Morse)", "CW Station", "R then 8"],
          ["PSK31, PSK63 and RTTY", "PSK31 / RTTY Station", "D then 2"],
          ["WSPR (listen for beacons)", "WSPR Receiver", "D then 3"],
          ["Other keyboard modes (Olivia, MFSK, THOR...)", "Fldigi (full-featured)", "D then 4"],
          ["JT65, JT9, MSK144, and sending WSPR", "WSJT-X (its own program)", "D then 5"],
          ["JS8Call", "JS8Call (its own program)", "D then 6"]]),
        ("ol", ["Do the radio and cable setup below, then open the screen.",
                "FT8: press B to pick the band and set the radio's dial to match (the band list above has every dial frequency). Press T to arm and C to call CQ. "
                "Pick a station with the arrows and press Enter to answer.",
                "CW: press F9 and pick the audio device, then listen. Ctrl+P is a practice simulator. F10 arms transmit.",
                "Your callsign and license class are used automatically, and the band privileges check follows your class."]),
        ("p", "The full instructions, with every key, are under SYSTEM > Instructions."),
    ]),
    ("RADIO AND CABLE SETUP", [
        ("p", "The AnyTone has no computer control, so you set its dial by hand and WSJT-X or Fldigi only keys it."),
        ("ul", ["Close Direwolf (Packet Mode and APRS Mode) first. It holds the Digirig's sound card and serial port.",
                "Plug the Digirig cable into the radio's mic jack, and the audio plug into the external speaker jack for receive audio.",
                "Connect an antenna that suits the band (or a dummy load) before any transmit.",
                "Set the radio to USB, with power at 10 W to start.",
                "Turn off the speech processor, echo, roger beep, and noise blanker. Set the mic type to DY if the radio has the option.",
                "Open the squelch fully so the speaker jack is not muted."]),
    ]),
    ("AUDIO LEVELS", [
        ("p", "Set receive level with the radio's volume knob and transmit level with the Digirig's output volume. "
              "The transmit level matters most."),
        ("table", ["SETTING", "TARGET"],
         [["WSJT-X receive meter", "About 30 dB (20–50 dB is fine)"],
          ["Fldigi receive bar", "-30 to -20 dB, never near the right end"],
          ["pavucontrol capture slider", "100% (leave it)"],
          ["Transmit power", "10 W to start, 25 W at most for FT8 and FT4"],
          ["Radio ALC while transmitting", "Barely moving or at zero"]]),
        ("sub", "To set the transmit level:"),
        ("ol", ["Connect the antenna and set the radio's power to the target.",
                "Press Tune in WSJT-X, or TUNE in Fldigi.",
                "In `alsamixer`, press F6 to pick the Digirig, then F3 for playback. Start the output near 25–30% "
                "and raise it until the radio reaches the target power.",
                "If the ALC moves or the power goes above the target, lower the drive. An overdriven signal is wide and splattery.",
                "Press Tune again to stop."]),
    ]),
    ("SOFTWARE SETTINGS", [
        ("p", "Both programs use the Digirig for audio and the serial port `/dev/ttyUSB0` with RTS to key the radio. "
              "Run only one program at a time."),
        ("sub", "WSJT-X  (File > Settings)"),
        ("ul", ["General: your call sign and your 6-character grid square.",
                "Radio: Rig None, PTT Method RTS, Port `/dev/ttyUSB0`, Mode None, Split None.",
                "Audio: Input is the Digirig's `alsa_input.usb-C-Media...mono-fallback`, not a `.monitor` source. "
                "Output is the Digirig's `alsa_output.usb-C-Media...analog-stereo`, not the laptop's built-in sound.",
                "Pick your band so the screen shows that band's dial frequency (see the band list above), matching the radio's dial."]),
        ("sub", "Fldigi"),
        ("ul", ["Configure > Rig Control: leave flrig, RigCAT, Hamlib, and C-Media PTT off. "
                "Use the serial PTT page with `/dev/ttyUSB0` and RTS only.",
                "Audio: use PulseAudio, then run `pavucontrol` and set both Fldigi streams to the Digirig "
                "(Recording: USB Audio Device Mono; Playback: USB Audio Device Analog Stereo).",
                "Type the dial plus 1500 Hz into the Freq box (on 10m PSK31 that is 28121.500) so logs are accurate. Fldigi cannot tune the radio."]),
    ]),
    ("QUICK FIXES", [
        ("table", ["PROBLEM", "WHAT TO CHECK"],
         [["Receive meter reads 0 dB", "Input device is the Digirig's `alsa_input` entry, not a `.monitor`. Radio volume "
                                       "is up and squelch is open. Audio plug is in the speaker jack."],
          ["Receive level too high (60 dB or more)", "Turn down the radio's volume."],
          ["Radio does not key", "Direwolf is closed, the port is `/dev/ttyUSB0`, and PTT is RTS. "
                                 "Press Test PTT in WSJT-X Settings > Radio."],
          ["Tones come from the laptop speakers", "The output stream is on Built-in Audio. Change it to the USB Audio "
                                                  "Device in `pavucontrol`."],
          ["Radio changes channels instead of keying", "The PTT pin is shared with the mic's up/down buttons. "
                                                       "Check the cable wiring or adapter."],
          ["WSJT-X shows the Runaway Tx watchdog", "It halted an unanswered CQ. Press Halt Tx or click in the window, "
                                                   "then Enable Tx to continue."],
          ["No decodes", "The band is probably closed. Try another band for the time of day (see WHEN TO TRY EACH BAND) and check pskreporter.info."],
          ["Time looks wrong", "Run `chronyc tracking`. The offset should be well under half a second."]]),
    ]),
]


# ---------- digital modes by band (dial frequencies are USB unless noted) ----------
# key, label, range, best time, note, [(mode, dial MHz, note)]
CHEAT_BANDS = [
    ("160m", "160 m", "1.800–2.000 MHz", "night and winter",
     "Needs a big antenna and a quiet noise floor. Summer static is heavy.",
     [("FT8", "1.840", "main FT8 calling spot"), ("JS8Call", "1.842", ""), ("PSK31", "1.838", ""), ("WSPR", "1.8366", "beacon, receive only is fine"),
      ("JT65 / JT9", "1.838 / 1.839", "older weak-signal modes, little use now")]),
    ("80m", "80 m", "3.500–4.000 MHz", "night",
     "Good regional range after dark; noisy in summer. Use LSB for voice and SSTV (the digital modes below are still USB).",
     [("FT8", "3.573", ""), ("FT4", "3.575", ""), ("JS8Call", "3.578", ""), ("PSK31", "3.580", ""), ("RTTY", "3.580–3.600", "about 3.590 is busy in contests"),
      ("WSPR", "3.5686", ""), ("JT65 / JT9", "3.570 / 3.572", "older modes"), ("SSTV", "3.845", "LSB, pictures")]),
    ("60m", "60 m", "5.332–5.405 MHz (channels)", "evening to night",
     "US 60 m is five fixed channels, not a band. FT8 and FT4 at 5.357 USB sit in the 5351.5–5366.5 kHz segment, which has a 9.15 W ERP limit, so run only a few watts. "
     "Check the rules for your class before you transmit.",
     [("FT8", "5.357", "keep power low (see note)"), ("FT4", "5.357", "same channel as FT8, take turns"), ("JT65", "5.357", "older mode")]),
    ("40m", "40 m", "7.000–7.300 MHz", "night, and some daytime short range",
     "The workhorse for regional work all day and DX after dark. Crowded: FT8 at 7.074 is busy, and international broadcast stations fill the top end at night.",
     [("FT8", "7.074", ""), ("FT4", "7.0475", ""), ("JS8Call", "7.078", ""), ("PSK31", "7.070", "7.040 is used in some regions"),
      ("RTTY", "7.080–7.125", "US RTTY area"), ("WSPR", "7.0386", ""), ("JT65 / JT9", "7.076 / 7.078", "older modes"), ("SSTV", "7.171", "LSB, pictures")]),
    ("30m", "30 m", "10.100–10.150 MHz", "daytime and night",
     "A WARC band: CW and data only, no voice and no contests, and a 200 W limit in the US. A quiet, friendly band for digital modes.",
     [("FT8", "10.136", ""), ("FT4", "10.140", ""), ("JS8Call", "10.130", ""), ("PSK31", "10.141", ""), ("RTTY", "10.140–10.150", ""), ("WSPR", "10.1387", "very active")]),
    ("20m", "20 m", "14.000–14.350 MHz", "daytime into evening",
     "The best all-round DX band. It is open most of the day around the world, so it is crowded, and FT8 at 14.074 is always busy.",
     [("FT8", "14.074", ""), ("FT4", "14.080", ""), ("JS8Call", "14.078", ""), ("PSK31", "14.070", ""), ("RTTY", "14.080–14.100", ""), ("WSPR", "14.0956", ""),
      ("JT65 / JT9", "14.076 / 14.078", "older modes"), ("SSTV", "14.230", "pictures, calling spot"), ("FreeDV", "14.236", "digital voice")]),
    ("17m", "17 m", "18.068–18.168 MHz", "daytime",
     "A WARC band: no contests, so it stays calm. Good DX when 20 m is crowded.",
     [("FT8", "18.100", ""), ("FT4", "18.104", ""), ("JS8Call", "18.104", ""), ("PSK31", "18.103", ""), ("RTTY", "18.105–18.110", ""), ("WSPR", "18.1046", "")]),
    ("15m", "15 m", "21.000–21.450 MHz", "daytime",
     "Opens for DX in the daytime when solar activity is up, and goes quiet at night.",
     [("FT8", "21.074", ""), ("FT4", "21.140", ""), ("JS8Call", "21.078", ""), ("PSK31", "21.070", ""), ("RTTY", "21.080–21.100", ""), ("WSPR", "21.0946", ""),
      ("JT65 / JT9", "21.076 / 21.078", "older modes"), ("SSTV", "21.340", "pictures")]),
    ("12m", "12 m", "24.890–24.990 MHz", "daytime",
     "A WARC band: no contests. It opens only when solar activity is good, then it can be empty and clear.",
     [("FT8", "24.915", ""), ("FT4", "24.919", ""), ("JS8Call", "24.922", ""), ("PSK31", "24.920", ""), ("RTTY", "24.925", ""), ("WSPR", "24.9246", "")]),
    ("10m", "10 m", "28.000–29.700 MHz", "about 10 am to 2 pm",
     "Only open when solar activity is up, and then it can reach far on little power. Technicians have data privileges from 28.000 to 28.300 MHz. "
     "Technicians also have SSB voice from 28.300 to 28.500 MHz; the SSTV spot is above that and needs General or higher. Check pskreporter.info for 10m activity first.",
     [("FT8", "28.074", "the main digital spot"), ("FT4", "28.180", ""), ("JS8Call", "28.078", ""), ("PSK31", "28.120", "28.070 also used"), ("RTTY", "28.080–28.100", ""),
      ("WSPR", "28.1246", ""), ("JT65 / JT9", "28.076 / 28.078", "older modes"), ("FreeDV", "28.330", "digital voice (in the Technician SSB segment)"), ("SSTV", "28.680", "pictures, General and up")]),
    ("6m", "6 m", "50.0–54.0 MHz", "summer days (sporadic E); openings are brief",
     "The magic band: quiet most of the time, then suddenly open for hundreds or thousands of miles. Watch pskreporter.info or a cluster. 50.323 is used by DXpeditions.",
     [("FT8", "50.313", "also 50.323 for DXpeditions"), ("FT4", "50.318", ""), ("JS8Call", "50.318", ""), ("MSK144", "50.260", "meteor scatter"),
      ("PSK31", "50.305", ""), ("WSPR", "50.293", ""), ("JT65", "50.310", "older mode")]),
    ("2m", "2 m", "144.000–148.000 MHz", "any time (line of sight)",
     "Mostly local. Weak-signal modes reach a few hundred miles on a good day. The everyday digital use is FM packet and APRS, and the repeaters carry digital voice.",
     [("APRS", "144.390", "FM, 1200 baud (North America)"), ("Packet (1200 baud)", "145.010–145.090", "local nodes and BBS, such as 145.050"),
      ("FT8", "144.174", ""), ("FT4", "144.170", ""), ("MSK144", "144.150", "meteor scatter"), ("PSK31", "144.138", ""), ("WSPR", "144.489", ""),
      ("DMR / D-STAR / Fusion", "repeater frequencies", "see Repeaters Near Me; your radio does the digital part")]),
    ("1.25m", "1.25 m (220)", "222.000–225.000 MHz", "any time (line of sight)",
     "There is no standard FT8 frequency here. Use it for FM repeaters, plus digital voice (DMR, D-STAR, Fusion) where a repeater offers it.",
     [("Digital voice", "repeater frequencies", "see Repeaters Near Me"), ("Packet / APRS", "local", "ask your local club; use the frequency they publish")]),
    ("70cm", "70 cm", "420.000–450.000 MHz", "any time (line of sight)",
     "Local range, but it works well in cities and indoors. Digital voice (DMR, D-STAR, Fusion) is common on the repeaters.",
     [("FT8", "432.174", "weak signal, uncommon"), ("PSK31", "432.088", ""), ("WSPR", "432.300", ""), ("DMR / D-STAR / Fusion", "repeater frequencies", "see Repeaters Near Me"),
      ("Packet (9600 baud)", "local", "use the frequency your local node publishes")]),
]
CHEAT_ALL = [("FT8", 0), ("FT4", 1), ("PSK31", 3), ("WSPR", 5), ("JS8Call", 2)]

CHEAT_MODES = [
    ["FT8", "Weak-signal contacts; automatic 15-second turns", "50 Hz", "WSJT-X, or FT8 / FT4 Station here"],
    ["FT4", "Faster FT8 for contests; 7.5-second turns", "80 Hz", "WSJT-X, or FT8 / FT4 Station here (press M)"],
    ["JS8Call", "FT8-style keyboard messages and relays; 15-second turns", "50 Hz", "JS8Call"],
    ["PSK31", "Keyboard chat that can be read at very low power", "31 Hz", "Fldigi"],
    ["RTTY", "Old-school teletype; contests", "250 Hz", "Fldigi"],
    ["CW (Morse)", "Morse code; the narrowest and most robust", "100-150 Hz", "CW Station here"],
    ["WSPR", "Beacon only: shows how far 5 W reaches; 2-minute turns", "6 Hz", "WSJT-X"],
    ["MSK144", "Meteor scatter on 6 m and 2 m; very short bursts", "2.4 kHz", "WSJT-X"],
    ["SSTV", "Send pictures by voice-bandwidth tones", "2.5 kHz", "QSSTV"],
    ["Olivia / MFSK / Thor", "Keyboard chat that survives poor, noisy paths", "250-2000 Hz", "Fldigi"],
    ["VARA HF / ARDOP", "Winlink email through HF gateways", "500 Hz-2.3 kHz", "Pat Winlink; the gateway sets the frequency"],
    ["Packet / APRS", "1200 baud on 2 m (9600 on 70 cm): messages, mail, positions", "12-15 kHz", "Direwolf here"],
    ["FreeDV", "Digital voice on HF", "1.25 kHz", "FreeDV"],
    ["DMR / D-STAR / Fusion", "Digital voice on VHF/UHF repeaters", "12.5 kHz", "built into your radio"],
]
CHEAT_WHEN = [["160 m", "night, winter"], ["80 m", "night"], ["60 m", "evening to night"], ["40 m", "night; day for short range"],
               ["30 m", "day and night"], ["20 m", "daytime into evening"], ["17 m", "daytime"], ["15 m", "daytime"], ["12 m", "daytime, when solar activity is high"],
               ["10 m", "about 10 am to 2 pm, when solar activity is high"], ["6 m", "summer days; brief openings"], ["2 m / 70 cm", "any time; local"]]


def cheat_band_blocks(key):
    """The blocks for one band, or for the all-bands summary (key == "all")."""
    if key == "all":
        rows = []
        for b in CHEAT_BANDS:
            d = {m: f for m, f, _ in b[5]}
            rows.append([b[1]] + [d.get(m, "-") for m, _ in CHEAT_ALL])
        return [("sub", "Dial frequencies (MHz, USB) for the five most common modes. A dash means there is no standard spot."),
                ("table", ["BAND"] + [m for m, _ in CHEAT_ALL], rows),
                ("p", "Pick one band with B to see everything for it: more modes, when it is open, and tips. "
                      "Check PLANNING > Can I Transmit Here? (P then 2) before you transmit; your license class decides where you can go.")]
    for b in CHEAT_BANDS:
        if b[0] == key:
            kind = "p"
            rows = [[m, f, n] for m, f, n in b[5]]
            blocks = [("p", "%s.   Best time: %s." % (b[2], b[3])), ("p", b[4]),
                      ("table", ["MODE", "DIAL (MHz)", "NOTES"], rows)]
            if key in ("2m", "1.25m", "70cm"):
                blocks.append(("p", "FM voice and packet use the radio's normal FM mode, not USB. The weak-signal modes use USB."))
            else:
                blocks.append(("p", "All dial frequencies are USB (except where noted). Keep FT8 and FT4 at 25 W or less, because they transmit almost continuously. "
                                    "Check PLANNING > Can I Transmit Here? (P then 2) for your license class."))
            return blocks
    return []


def cheat_sections(key, width):
    out = []
    if key == "all":
        out.append(("ALL BANDS AT A GLANCE", cheat_section(cheat_band_blocks("all"), width)))
        out.append(("WHEN TO TRY EACH BAND", cheat_section([("table", ["BAND", "BEST TIME"], CHEAT_WHEN)], width)))
        out.append(("THE MODES", cheat_section([("table", ["MODE", "WHAT IT IS", "WIDTH", "SOFTWARE"], CHEAT_MODES)], width)))
    else:
        lab = next((b for b in CHEAT_BANDS if b[0] == key), None)
        out.append(((lab[1] + " BAND · " + lab[2]) if lab else key, cheat_section(cheat_band_blocks(key), width)))
    return out + [(t, cheat_section(b, width)) for t, b in CHEAT]


HOWTO = [
    ("GETTING AROUND", [
        ("ul", ["Press a section's letter, then an item's number. D then 1 opens FT8 / FT4 Station. The letters are shown beside each section heading.",
                "Or use the arrow keys and Enter. Q leaves the menu, M minimizes to the desktop, W opens the web browser.",
                "Each app opens in its own tab along the bottom. Tab, Shift+← → or a click switches tabs. The 1 MENU tab always comes back to this menu.",
                "Inside an app: Esc goes back to the menu and X closes the tab. The typing screens (CW Station, Packet Terminal) keep X for typing, "
                "so close those with Ctrl+X (CW Station) or F9 (Packet Terminal).",
                "The key list for each screen is on the bottom line. If you are ever lost, press Esc."]),
    ]),
    *([
    ("WHAT YOU NEED", [
        ("p", "Go Bag Command runs on any Debian or Ubuntu based Linux laptop. Many screens only work when the matching hardware is plugged in; "
              "the rest work on any laptop."),
        ("table", ["HARDWARE", "WHAT IT UNLOCKS"],
         [["Nothing extra", "Logbook, Can I Transmit Here?, repeater lists, trip planner, power calculator, digital modes info, Q codes, instructions, Field Day info, backups"],
          ["RTL-SDR receiver", "SDR Receiver, aircraft tracker and radar, weather alerts, SDR packet monitor, satellite recordings, SatDump" + ("" if PUBLIC else ", Gqrx")],
          ["GPS receiver (USB)", "Your live position on the maps, the clock, satellite pass times, grid square. Without one you type your home location."],
          ["Radio + interface (Digirig or similar)", "APRS, packet, Winlink over radio, FT8, CW, Fldigi. One program at a time can use the interface."],
          ["Programming cable", "Loading repeaters into your radio with CHIRP"],
          ["Internet (sometimes)", "Repeater lists, geocoding, APRS-IS, satellite orbits, updates. Most screens remember what they last downloaded."]]),
    ]),
    ("FIRST TIME SETUP", [
        ("ol", ["The first time it starts, the Setup Wizard asks for your call sign, license class, name, home location, the NOAA weather channel and a username and password. "
                "Run it again any time: SYSTEM then Setup Wizard.",
                "SYSTEM then Radio Setup: pick your radio interface (sound card and PTT line) and it writes the Direwolf files for APRS and Packet. "
                "The same screen makes your Wi-Fi hotspot, where you choose the name and password.",
                "FIELD OPS then Backup Setup: choose where backups go (a USB stick is best) and how often.",
                "PLANNING then Repeaters Near Me: it downloads the repeater list once and keeps a copy for when you are offline.",
                "Plug in your SDR, GPS and radio interface, then open the screen you want from the menu."]),
        ("p", "Nothing transmits by itself. APRS beacons and the iGate stay off until you add them to `~/direwolf-aprs.conf`. You are responsible for operating "
              "within your license."),
    ]),
    ] if PUBLIC else []),
    ("WHAT'S WHERE", [
        ("table", ["SECTION", "WHAT IT HAS"],
         [["AIR & MAPS", "Aircraft radar and maps, APRS map, Contact Map, GPS status"],
          ["RADIO", "APRS, packet, Winlink, CW station, SDR packet monitor, Packet Terminal"],
          ["DIGITAL MODES", "FT8 / FT4 Station, PSK31 / RTTY Station, WSPR Receiver, Fldigi, WSJT-X, JS8Call, FreeDV, QSSTV"],
          ["SDR & MESH", "SDR Receiver, Satellite Station, " + ("" if PUBLIC else "Gqrx, ") + "SatDump, Meshy"],
          ["FIELD OPS", "Field Day and emergency-operations tools"],
          ["PLANNING", ("" if PUBLIC else "Family plan, ") + "Can I Transmit Here?, power calculator, repeaters and trip planner"],
          ["NETWORK", "Wi-Fi, hotspot, offline library, remote access"],
          *([] if PUBLIC else [["TAK", "TAK server and its web page"]]),
          ["LOGS & TOOLS", "Logbook, digital modes info, Q codes and lingo, audio mixer, terminal, CHIRP, browser"],
          ["SYSTEM", "Colors, lock screen, About, instructions, restart and shut down"]]),
        ("p", "Every app screen we built wears an HRL title and a header band with the app's name, a one-line description, "
              "the time, your call and grid, and one live fact for that app."),
    ]),
    *([
    ("EVERY MENU ITEM", [
        ("p", "Each screen lists its own keys on the bottom line. This is what each item is for."),
        ("sub", "AIR & MAPS"),
        ("table", ["ITEM", "WHAT IT DOES"],
         [["Aircraft Tracker", "Switches the aircraft tracker (readsb) on or off. Needs an RTL-SDR, a 1090 MHz antenna and readsb (the installer offers it)."],
          ["Aircraft Radar (DOS)", "A radar-style map of the aircraft the tracker hears. `O` tracker on/off, `+` `-` zoom, `M` map detail, `L` labels, `R` trails, `C` coverage, `I` icons."],
          ["APRS Map (DOS)", "Stations heard on APRS. `S` switches between the internet (APRS-IS) and your own radio (start APRS Mode first). `+` `-` zoom, `M` detail, `L` labels, `C` clear."],
          ["Contact Map", "Your logged contacts on a map. `V` changes the view, `L` this log or all logs, `P` shows repeaters (then `<` `>` to flip through them)."],
          ["GPS Status", "Position, satellites and fix quality from your GPS. `R` restarts the GPS service. Needs a GPS receiver."]]),
        ("sub", "RADIO"),
        ("table", ["ITEM", "WHAT IT DOES"],
         [["APRS Mode (Direwolf)", "Starts Direwolf as an APRS station. Run SYSTEM > Radio Setup first. It only listens until you add a beacon."],
          ["APRS Messages", "Read, send and reply to APRS text messages and bulletins."],
          ["Packet Mode (Direwolf)", "Starts Direwolf for 1200 baud packet. Needed by Packet Terminal and packet Winlink."],
          ["SDR Packet Monitor", "Decodes packet and APRS with an RTL-SDR, no radio interface needed. `S` source, `F` frequency, `P` pause, `C` clear."],
          ["Packet Terminal", "A keyboard terminal for connecting to packet nodes and BBSs. Type `/help` inside. `F9` closes it."],
          ["Pat Winlink", "Starts Pat, the Winlink email program, in a tab."],
          ["Winlink Mail", "Read and write Winlink messages. `<` `>` folders, `Enter` read, `N` new, `R` reply, `F` ICS-213 form, `W` connect."],
          ["CW Station", "Decode and send Morse code. See CW STATION below."]]),
        ("sub", "DIGITAL MODES"),
        ("table", ["ITEM", "WHAT IT DOES"],
          [["FT8 / FT4 Station", "Receive and make FT8 and FT4 contacts. Press M to switch between them. See FIRST TIME ON THE AIR WITH FT8 below."],
          ["PSK31 / RTTY Station", "Our own screen for PSK31, PSK63 and RTTY, with a picture of the band. See PSK31 / RTTY STATION below."],
          ["WSPR Receiver", "Listens for WSPR beacons (weak signals sent every 2 minutes) and lists who you hear and how far away. Receive only. See WSPR RECEIVER below."],
          ["Fldigi (full-featured)", "Opens Fldigi for everything else it does (Olivia, MFSK, THOR and more). Its window is small on a very sharp screen."],
          ["WSJT-X", "Opens WSJT-X for JT65, JT9, MSK144 and for sending WSPR (FT8, FT4 and listening to WSPR have our own screens)."],
          ["JS8Call (keyboard chat)", "Opens JS8Call, keyboard-to-keyboard messaging that works with weak signals. Optional: the installer asks."],
          ["FreeDV (HF digital voice)", "Opens FreeDV, digital voice on HF. Optional: the installer asks."],
          ["QSSTV", "Opens QSSTV to send and receive slow-scan TV pictures. Optional: the installer asks."],
          ["Greyed out?", "That program isn't installed. Run the installer again and answer yes to the digital-mode programs, or use `Digital Modes Info` under LOGS & TOOLS to see what each mode is for."]]),
        ("sub", "SDR & MESH"),
        ("table", ["ITEM", "WHAT IT DOES"],
         [["SDR Receiver", "Scan, tune and listen with the RTL-SDR: `<` `>` tune, `B` band, `W` width, `Q` squelch, `A` sound output."],
          ["Satellite Station", "Pass predictions and weather-satellite recording. See SATELLITE STATION below."],
          *([] if PUBLIC else [["Gqrx SDR Radio", "Opens Gqrx, a general SDR receiver."]]),
          ["SatDump", "Opens SatDump, which decodes weather-satellite recordings. Optional: the installer asks."],
          ["Meshy", "A mesh-radio app. Optional and installed separately; the line stays grey until it is."]]),
        ("p", "Only one program can use the SDR at a time. If a screen says the SDR is busy, close the other one (the menu shows what is using it)."),
        ("sub", "FIELD OPS"),
        ("table", ["ITEM", "WHAT IT DOES"],
         [["Emergency Mode", "One red screen with your position, power, what is running and your frequency list (edit `~/gobag/repeaters.txt`). `G` starts the emergency set "
                             "of programs (APRS Mode, weather alerts, and the TAK server if you have one), `W` weather alerts, `S` the siren (it sounds when the screen opens)."],
          ["Field Day Info", "ARRL Field Day and Winter Field Day: classes, power limits, your section and the exchange to send."],
          ["Weather Alerts", "Turns NOAA Weather Radio alert listening on or off. Needs an RTL-SDR. Your channel is set in the Setup Wizard."],
          ["Update Online Data", "Downloads satellite orbits and band conditions right now."],
          ["Backup Now", "Makes a backup file of your settings and logbook immediately."],
          ["Backup Setup", "Choose the backup folder, how often, and how many to keep. `B` backs up now, `R` explains how to restore."]]),
        ("sub", "PLANNING"),
        ("table", ["ITEM", "WHAT IT DOES"],
         [["Can I Transmit Here?", "Type a frequency in MHz to see whether your license allows it, with mode and power limits. `L` changes the license class."],
          ["Battery & Solar Calc", "How long a battery lasts, and how much solar you need. `V` works out the charge from a voltage reading."],
          ["Repeaters Near Me", "Repeaters closest to you, from the internet or your saved copy. `W` refreshes, `H` explains offline data, `L` listens with the SDR."],
          ["Repeater Trip Planner", "Picks repeaters along a route and writes a CHIRP file. `N` new trip, `F` where the files are saved, `P` radio profiles."],
          ["Battery Monitor", "The laptop's battery and what is using power. `S` stops heavy jobs (it asks first)."]]),
        ("sub", "NETWORK"),
        ("table", ["ITEM", "WHAT IT DOES"],
         [["Wi-Fi", "Turns the Wi-Fi radio on or off."],
          ["Hotspot", "Starts or stops your hotspot (make it first in SYSTEM > Radio Setup). While it is on, this laptop is not on your other Wi-Fi."],
          ["Offline Library", "Starts the Kiwix library server (articles, maps and manuals you downloaded). Needs kiwix-tools and a `.zim` file."],
          ["Remote Access", "Shows whether remote desktop is ready. Optional: it needs xrdp and x11vnc, which are not installed by default."]]),
        ("sub", "LOGS & TOOLS"),
        ("table", ["ITEM", "WHAT IT DOES"],
         [["Logbook", "Your contact log, with Field Day and contest support. `Tab` next box, `Enter` logs the contact, `F3` log menu, `F4` edit."],
          ["Digital Modes Info", "Every digital mode on every band. `B` picks a band."],
          ["Q Codes & Ham Lingo", "Q codes, CW shorthand and common ham words."],
          ["Audio Mixer", "Opens the sound volume panel (PulseAudio)."],
          ["Terminal", "A plain command-line window."],
          ["CHIRP (Program Radios)", "Opens CHIRP to load channels into your radio."],
          ["Web Browser", "Opens your web browser."]]),
        ("sub", "SYSTEM"),
        ("table", ["ITEM", "WHAT IT DOES"],
         [["Change Colors", "Cycles through the color themes. The HRL logos follow the theme."],
          ["CRT Scan Lines", "Adds old-monitor scan lines. Off by default."],
          ["Auto Lock (5 min idle)", "Locks after 5 minutes without a key. Needs a login (Setup Wizard)."],
          ["Lock Now", "Locks the screen right away."],
          ["Setup Wizard", "Your call sign, license, location, weather channel and login."],
          ["Radio Setup", "Radio interface (Direwolf files), hotspot, Winlink first-time help."],
          ["Instructions", "This guide."],
          ["About & Contact", "Version, contact, licence and credits."],
          ["Restart Laptop / Shut Down", "Asks first, then does it."],
          ["Exit to Desktop / Minimize", "Leaves Go Bag Command (the icon on your desktop brings it back)."],
          ["Update Go Bag Command", "Checks GitHub for a newer version. If there is one, Y downloads it, checks its checksum and runs the installer in its own window. Settings and logbook are kept."],
          ["Daily Update Check", "On: once a day at start-up, a note tells you when a new version is out. It only reads GitHub's public release list."]]),
    ]),
    ] if PUBLIC else []),
    ("FIRST TIME ON THE AIR WITH FT8", [
        ("ol", ["Close Direwolf (APRS Mode and Packet Mode) first. It holds the Digirig's sound card.",
                "Set the radio to USB, 10 W, speech processor off, squelch open. The Digital Modes Info page has the cable and audio setup.",
                "Press D then 1 to open FT8 / FT4 Station. Press Z for the self-test. The clock should be well under half a second off, and the loopback line should say PASS.",
                "Press B and pick the band, then set the radio's dial to the same frequency yourself. On 10m that is 28.074 MHz. Go Bag Command cannot tune the radio.",
                "Watch DECODED fill in every 15 seconds. The LEVEL line should read between about -35 and -3 dBFS (green). Adjust the radio's volume if not.",
                "To answer a CQ, press the up or down arrows to pick the line and press Enter. To call CQ yourself, press C.",
                "Transmitting needs T first, to arm it. Keep power at 25 W or less. H halts at any time.",
                "Finished contacts are logged into your Logbook automatically. WORKED counts them.",
                "Esc goes back to the menu. Come back later: your settings are saved."]),
        ("table", ["KEY", "WHAT IT DOES"],
         [["↑ ↓", "Pick a message in the DECODED list"],
          ["Enter", "Call the station you picked"],
          ["C", "Start or stop calling CQ"],
          ["H", "Halt: stop transmitting now"],
          ["T", "Arm or disarm transmit"],
          ["M", "Switch between FT8 (15 s turns) and FT4 (7.5 s turns). The dial moves to that mode's frequency on your band"],
          ["B", "Choose the band and dial frequency"],
          ["F", "Change your transmit tone (pitch)"],
          ["P", "CQ in the even or odd period"],
          ["A", "Choose the sound input and output"],
          ["L", "Clear the decoded list (your log is kept)"],
          ["Z", "Self-test"]]),
    ]),
    ("PSK31 / RTTY STATION", [
        ("p", "Press D then 2. It listens to the radio's sound, shows the band as a picture, decodes PSK31, PSK63 and RTTY as it comes in, and sends what you type. "
              "The modem is built into Go Bag Command, so no other program is needed."),
        ("ul", ["Set the radio's dial yourself (the screen shows the frequency), in USB or USB-D mode. The same sound and keying set-up as the FT8 screen is used.",
                "Look at the picture of the band: each peak is a signal. The yellow arrow is where the program is listening. Left and Right move it 10 Hz, Up and Down 1 Hz. "
                "F7 snaps it onto the strongest signal nearby.",
                "Text appears as it is decoded. A PSK31 signal that is tuned within about 8 Hz is followed automatically.",
                "Squelch (F11) hides noise. If nothing shows on a good signal, try F11 until it says off.",
                "F8 switches between BPSK31, BPSK63 and RTTY. F2 to F6 fill the NEXT line with CQ, answer, report, 73 or your call. Press Enter to send it, or type your own.",
                "Ctrl+P is practice: what you send is decoded by the program itself and nothing goes on the air. F1 runs a self-test with simulated noise.",
                "Transmit stays off until you arm it with F10. Esc stops a message that is going out. Ctrl+L logs the contact.",
                "Keep the sound level into the radio low. PSK31 is a clean signal only if the radio is not driven hard: watch for no ALC and keep power to a few watts."]),
    ]),
    ("WSPR RECEIVER", [
        ("p", "Press D then 3. WSPR stations send a tiny beacon every 2 minutes (call sign, grid square and power) on fixed frequencies. This screen listens, "
              "decodes them with WSJT-X's own decoder, and shows who you heard and how far away they are. It never transmits."),
        ("ul", ["Set the radio's dial to the frequency shown (USB mode). Press B to pick another band. 20 m is good by day, 40 m and 80 m at night.",
                "The clock must be right to about a second, or nothing decodes. The screen warns you if it is not synced.",
                "Results appear about 2 minutes after each period starts. The farthest station is in yellow.",
                "Everything you hear is saved in ~/gobag/wspr-spots.jsonl. A short antenna and a quiet receiver is all you need to see something.",
                "Z runs a self-test of the decoder and sound input. Press A to choose the sound input.",
                "It decodes with wsprd, which comes with the WSJT-X package the installer already adds."]),
    ]),
    ("CW STATION", [
        ("p", "Press R then 8. It decodes Morse off the radio's audio, shows what the shorthand means in plain English, "
              "and sends your replies. The decoder and rig engine come from the ZBM2 CW Tool by Deric Knight (KO6EJV), MIT license."),
        ("ul", ["Ctrl+P turns on a practice simulator, so you can try everything with nothing on the air.",
                "F9 is setup: pick the audio devices, radio control, keying method, pitch and speed.",
                "F2 to F8 fill the NEXT line with a ready phrase (CQ, answer, report, 73, again?, slower, my call). Press Enter to send it, or type your own.",
                "Transmit stays off until you arm it with F10. Esc stops a message that is going out.",
                "With a Digirig: in F9, set both audio devices to the USB Audio Device (not the laptop's own sound) and Keying to "
                "tone through the audio plus PTT on RTS. Without the right audio output, the radio keys but sends no tone.",
                "Left and Right arrows nudge the pitch. Esc goes to the menu, and Ctrl+X closes the tab."]),
    ]),
    ("SATELLITE STATION", [
        ("p", "Press S then 2 (SDR & MESH). It lists the next passes of the satellites you track and draws a sky view of the pass you pick. "
              "Press U the first time to download fresh orbit data (needs internet)."),
        ("ul", ["A arms a Meteor pass. A minute before it starts, the screen records and decodes it with SatDump and the RTL-SDR. "
                "Leave this tab open and the laptop awake. The antenna should be outside with a clear sky.",
                "Pass over 40° is best. Low passes are short and often give nothing.",
                "G opens the gallery of what you caught. Enter shows a picture, the arrows move between pictures.",
                "R sets the gain and frequency, and can record good passes automatically.",
                "S picks which satellites to track. M sets the lowest pass height to list.",
                "The ISS can be listened to with your radio on FM. It can't be recorded here."]),
    ]),
    ("PACKET, WINLINK AND APRS", [
        ("ul", ["Packet Terminal (R then 5) is a keyboard terminal for talking to other packet stations through Direwolf. "
                "Start Packet Mode first. Type /help inside it.",
                "APRS Mode starts the Direwolf APRS station. APRS Messages reads and sends text messages and bulletins.",
                "Pat Winlink and Winlink Mail send and receive Winlink email.",
                "Only one program can use the Digirig at a time: close one before starting another."]),
    ]),
    ("UPDATING, BACKING UP AND REMOVING", [
        ("ul", ["Update: run the installer again (`bash gobag-public-setup.sh`). It keeps your settings and logbook. Add `--dry-run` first to see what it would do." if PUBLIC else
                "Update: run the installer again. It keeps your settings and logbook.",
                "Backups hold your settings, logbook, Winlink and packet setup. Big map and library files are left out. SYSTEM > Backup Setup has `R` for how to restore." if PUBLIC else
                "Backups hold your settings, logbook, Winlink and packet setup. FIELD OPS then Backup Now makes one.",
                "Remove it: `bash gobag-public-setup.sh --uninstall` keeps your logbook and settings. `--purge` removes those too." if PUBLIC else
                "Everything lives in `~/gobag` and `~/.config/gobag`."]),
    ]),
    ("LICENCE, SAFETY AND CREDITS", [
        ("ul", ["Go Bag Command is free software under the GNU General Public License version 3 or later. It comes with no warranty. The full text is in `~/gobag/docs/LICENSE`." if PUBLIC else
                "Go Bag Command is by Hamer Radio Labs, a Bub's Garage project.",
                "It does not replace 911, official warnings or a proper emergency plan. Do not depend on it alone for safety.",
                "Transmitting needs an amateur license, and you are responsible for following your license rules and local law. Can I Transmit Here? is a guide, not legal advice.",
                "Repeater, weather, satellite and map data come from public services and can be out of date. Check on the air when it matters.",
                "Credits and the licences of the programs it works with are in About & Contact and in `~/gobag/docs/THIRD-PARTY-NOTICES.md`." if PUBLIC else
                "Credits for the programs it works with are in About & Contact."]),
    ]),
    ("WHEN SOMETHING DOES NOT WORK", [
        ("ul", ["Forgot your password: open a terminal and run `python3 ~/gobag/gobag.py --reset-password`." if PUBLIC else
                "Locked out: the password is set in the program file.",
                "Direwolf will not start, or APRS Mode says the port is closed: run SYSTEM > Radio Setup again and check the sound card and PTT line." if PUBLIC else
                "Direwolf will not start: check the configuration files in your home folder.",
                "A screen is greyed out in the menu: the program it needs is not installed. Run the installer again and read its report; the log is `~/gobag-install.log`." if PUBLIC else
                "A screen is greyed out in the menu: the program it needs is not installed.",
                "Nothing decodes or no sound: close Direwolf, then check the input line in the FT8 screen (A).",
                "Screen looks odd or a logo is missing: switch to another tab and back. SYSTEM > Change Colors tries a new look.",
                "Still stuck: About & Contact has the email address and the error log to send me."]),
    ]),
]


LINGO = [
    ("Q CODES  ·  the ones you will actually hear", [
        ("p", "Q codes started as shorthand for Morse code. Said with a question mark they ask something; without it they state or answer. "
              "They are used on voice too. The common ones:"),
        ("table", ["CODE", "MEANING"],
         [["QRA", "Station name or call sign"],
          ["QRB", "Distance between stations"],
          ["QRG", "Exact frequency"],
          ["QRH", "Frequency is drifting"],
          ["QRI", "Tone quality of a signal"],
          ["QRK", "Readability of a signal"],
          ["QRL", "Frequency is busy. QRL? asks if it is in use"],
          ["QRM", "Man-made interference from other stations or devices"],
          ["QRN", "Static or natural noise"],
          ["QRO", "Increase power, or high power"],
          ["QRP", "Reduce power, or low-power operation (5 W or less)"],
          ["QRQ", "Send faster"],
          ["QRS", "Send slower"],
          ["QRT", "Stop sending, or closing down for now"],
          ["QRU", "Nothing more for you"],
          ["QRV", "Ready"],
          ["QRX", "Stand by. I will call you again (at a stated time)"],
          ["QRZ", "Who is calling me?"],
          ["QSA", "Signal strength, 1 to 5"],
          ["QSB", "Signal is fading"],
          ["QSD", "Your keying is faulty"],
          ["QSK", "Full break-in: I can hear between my own dits and dahs"],
          ["QSL", "Message received. Also a QSL card confirming a contact"],
          ["QSM", "Repeat your last message"],
          ["QSO", "A contact between two stations"],
          ["QSP", "Relay a message"],
          ["QSY", "Change frequency"],
          ["QSZ", "Send each word twice"],
          ["QTC", "I have messages for you (or how many)"],
          ["QTH", "My location"],
          ["QTR", "The correct time"]]),
    ]),
    ("CW SHORTHAND AND PROSIGNS", [
        ("table", ["SENT AS", "MEANING"],
         [["CQ", "General call: anyone who hears this, please answer"],
          ["CQ DX", "Calling for long-distance contacts only"],
          ["DE", "From (CQ CQ DE your call)"],
          ["K", "Go ahead, anyone may reply"],
          ["KN", "Go ahead, only the station I am working"],
          ["AR", "End of my transmission or message"],
          ["SK", "End of the contact (signing off)"],
          ["BK", "Break: back to you, quick exchange"],
          ["BT", "Pause, new thought (a dash-dot-dot-dot-dash)"],
          ["AS", "Wait, stand by"],
          ["R", "Roger, received OK"],
          ["TU", "Thank you"],
          ["TNX", "Thanks"],
          ["73", "Best regards (always plural: never '73s')"],
          ["88", "Love and kisses (to a friend or spouse)"],
          ["GM / GA / GE", "Good morning / afternoon / evening"],
          ["GL", "Good luck"],
          ["CUL / CUAGN", "See you later / see you again"],
          ["ES", "And"],
          ["FB", "Fine business: great, excellent"],
          ["HI HI", "Laughter (it sounds like a chuckle in Morse)"],
          ["HR", "Here"],
          ["UR", "Your, or you are"],
          ["PSE", "Please"],
          ["AGN", "Again. Used to ask for a repeat"],
          ["NR", "Number"],
          ["RST", "Signal report: readability, strength, tone (599 is the best)"],
          ["OP / OM / YL / XYL", "Operator / old man / young lady / wife (friendly terms)"],
          ["WX", "Weather"],
          ["ANT / RIG", "Antenna / radio"],
          ["PWR", "Power"],
          ["TEMP / HW", "Temperature / how copy?"]]),
    ]),
    ("COMMON HAM TALK", [
        ("table", ["TERM", "MEANING"],
         [["Ham", "An amateur radio operator"],
          ["73 / 88", "Best regards / love and kisses"],
          ["DX", "A long-distance contact, usually another country"],
          ["DXpedition", "A trip to a rare place so other hams can contact it"],
          ["QSO", "A contact"],
          ["QSL card", "A card or confirmation of a contact"],
          ["Ticket", "Your license"],
          ["Rig", "Your radio"],
          ["Shack", "Where the radio equipment lives"],
          ["Barefoot", "Operating without an amplifier"],
          ["Machine", "A repeater"],
          ["Elmer", "A friendly ham who mentors a newcomer"],
          ["Eyeball QSO", "Meeting another ham face to face"],
          ["Net", "A scheduled on-air meeting. NCS is Net Control Station"],
          ["Check in", "To announce yourself to a net"],
          ["Copy", "To understand, or to be able to hear. 'Solid copy' means clear"],
          ["Pile-up", "Many stations calling one rare station at once"],
          ["Split", "Transmitting on a different frequency than you listen on"],
          ["Skip", "Signals bouncing off the ionosphere to far away"],
          ["Ragchew", "A long relaxed conversation"],
          ["Lid", "A careless or poor operator"],
          ["Boat anchor", "A big, heavy, old radio"],
          ["Wallpaper", "QSL cards and certificates on the wall"],
          ["SWL", "Shortwave listener who does not transmit"],
          ["Zulu / UTC", "Universal time used for logs and nets"]]),
    ]),
    ("RADIO AND EQUIPMENT", [
        ("table", ["TERM", "MEANING"],
         [["HF / VHF / UHF", "High, very high and ultra high frequency bands (3-30 / 30-300 / 300-3000 MHz)"],
          ["HT", "Handheld transceiver"],
          ["VFO", "The tuning knob or dial for choosing a frequency"],
          ["PTT", "Push to talk"],
          ["VOX", "Voice-operated transmit, keys the radio when it hears audio"],
          ["SQL", "Squelch: mutes the speaker until a signal arrives"],
          ["CTCSS / PL", "A sub-audible tone a repeater needs to hear before it will work"],
          ["DCS", "A digital version of the repeater access tone"],
          ["Offset", "The gap between a repeater's transmit and receive frequencies"],
          ["Simplex", "Talking radio to radio without a repeater"],
          ["AGC", "Automatic gain control, steadies the audio level"],
          ["ATT", "Attenuator: weakens a strong signal to prevent overload"],
          ["NB / NR / NF", "Noise blanker / noise reduction / notch filter"],
          ["CAT", "Computer control of a radio"],
          ["SDR", "Software-defined radio"],
          ["ALC", "Automatic level control, shows when you are overdriving the transmitter"],
          ["SWR", "Standing wave ratio: how well the antenna matches. Lower is better, 1.5:1 or less is great"],
          ["Coax", "The cable between radio and antenna"],
          ["PL-259 / SO-239", "UHF connector plug / socket (the common HF ones)"],
          ["BNC / SMA / N", "Other connector types, on handhelds and test gear"],
          ["Balun / Unun", "Matching transformers, balanced to unbalanced for antennas"],
          ["Dipole", "A simple two-armed antenna, the standard for HF"],
          ["Rubber duck", "The short flexible antenna on a handheld"],
          ["PEP", "Peak envelope power: the transmit power measure for SSB"],
          ["ERP / EIRP", "Effective radiated power / effective isotropic radiated power"]]),
    ]),
    ("MODES AND SYSTEMS", [
        ("table", ["TERM", "MEANING"],
         [["CW", "Morse code"],
          ["SSB / USB / LSB", "Single sideband voice, upper / lower"],
          ["AM / FM", "Amplitude / frequency modulation voice"],
          ["RTTY", "Radio teletype"],
          ["PSK31", "A keyboard-to-keyboard digital mode"],
          ["FT8 / FT4", "Weak-signal digital modes, 15 s / 7.5 s turns"],
          ["WSPR", "Low-power beacons that show where your signal is heard"],
          ["JS8Call", "A keyboard messaging mode built on FT8"],
          ["APRS", "Automatic Packet Reporting System: positions and short messages"],
          ["Packet", "Digital messages between stations, often through a node or BBS"],
          ["BBS", "Bulletin board system on a packet node"],
          ["Winlink", "Email over radio without the internet"],
          ["EchoLink / IRLP", "Linking stations and repeaters over the internet"],
          ["D-STAR / DMR / C4FM", "Digital voice systems"],
          ["Mesh", "A network of radios that relay each other"]]),
    ]),
    ("PROPAGATION", [
        ("table", ["TERM", "MEANING"],
         [["Ionosphere", "The charged upper atmosphere that bounces HF signals back down"],
          ["Band open / closed", "Whether signals are traveling well right now"],
          ["MUF", "Maximum usable frequency: the highest that will work on a path"],
          ["SFI", "Solar flux index: higher numbers mean better high bands like 10 m"],
          ["A / K index", "How disturbed the Earth's magnetic field is. Low is calm and good"],
          ["Sporadic E", "Short, surprising openings on higher bands, mostly in summer"],
          ["Grayline", "The sunrise and sunset edge, which often gives great long-distance paths"],
          ["NVIS", "High-angle signals for short-range regional contacts"],
          ["Fading / QSB", "Signal strength rising and falling"],
          ["Groundwave", "Signals following the earth, for local range"]]),
    ]),
    ("GROUPS AND PROGRAMS", [
        ("table", ["TERM", "MEANING"],
         [["FCC", "The US regulator that licenses hams"],
          ["ARRL", "American Radio Relay League, the national ham organization"],
          ["ARES / RACES", "Volunteer emergency communications groups"],
          ["EMCOMM", "Emergency communications"],
          ["SKYWARN", "Weather spotters who report storms"],
          ["VE / VEC", "Volunteer examiner / coordinator that gives license exams"],
          ["SOTA", "Summits on the Air: operating from mountain tops"],
          ["POTA", "Parks on the Air: operating from parks"],
          ["Field Day", "The yearly emergency-practice contest in June"],
          ["DXCC / WAS / WAC", "Awards for working 100 countries, all states, all continents"]]),
        ("p", "Not every term here is used by every operator. When unsure, ask. Hams are usually glad to explain."),
    ]),
]


def rich_words(text):
    """Split text into words; each word is a list of (piece, kind) so `code` can sit inside or next to a word."""
    words, cur = [], []
    for i, part in enumerate(text.split("`")):
        kind = "code" if i % 2 else "body"
        for tok in re.split(r"(\s+)", part):
            if not tok:
                continue
            if tok.isspace():
                if cur:
                    words.append(cur)
                    cur = []
            else:
                cur.append((tok, kind))
    if cur:
        words.append(cur)
    return words


def wrap_rich(text, width, first="", rest=""):
    """Word-wrap text with `code` spans. Returns lines as lists of (piece, kind)."""
    width = max(8, width)
    lines = []
    line, used = ([(first, "body")] if first else []), len(first)
    start = used

    def newline():
        lines.append(line)
        return ([(rest, "body")] if rest else []), len(rest)
    for wd in rich_words(text):
        n = sum(len(p) for p, _ in wd)
        if used > start and used + 1 + n > width:
            line, used = newline()
            start = used
        if used > start:
            line.append((" ", "body"))
            used += 1
        for p, k in wd:
            while used + len(p) > width and n > width - start:      # only a word longer than a whole line is split
                cut = width - used
                if cut > 0:
                    line.append((p[:cut], k))
                    p = p[cut:]
                line, used = newline()
                start = used
            line.append((p, k))
            used += len(p)
    lines.append(line)
    return lines


def cheat_table(head, rows, width):
    """Lay a table out to fit width: header, a rule, then rows with wrapped cells."""
    gap = 2
    nat = [max(len(head[c]), max(len(r[c].replace("`", "")) for r in rows)) for c in range(len(head))]
    cw = nat[:]
    while sum(cw) + gap * (len(cw) - 1) > width and max(cw) > 8:
        i = cw.index(max(cw))
        cw[i] -= 1
    out = []

    def emit(cells, kind):
        wrapped = [[[(p, kind if kind != "body" else k) for p, k in ln] for ln in wrap_rich(t, cw[c])] for c, t in enumerate(cells)]
        for li in range(max(len(x) for x in wrapped)):
            line = []
            for c, x in enumerate(wrapped):
                seg = x[li] if li < len(x) else []
                ln = sum(len(p) for p, _ in seg)
                line += seg + ([(" " * (cw[c] - ln + (gap if c < len(cw) - 1 else 0)), "body")] if c < len(cw) - 1 else [])
            out.append(line)
    emit(head, "th")
    out.append([("  ".join("─" * x for x in cw), "rule")])
    for r in rows:
        emit(r, "body")
        if any(len(t.replace("`", "")) > cw[c] for c, t in enumerate(r)) and r is not rows[-1]:
            out.append([])                               # breathing room after a row that wrapped
    return out


def cheat_section(blocks, width):
    out = []
    for b in blocks:
        kind = b[0]
        if out and kind in ("p", "sub", "table"):
            out.append([])
        if kind == "p":
            out += wrap_rich(b[1], width)
        elif kind == "sub":
            out.append([(b[1], "sub")])
        elif kind == "ul":
            for it in b[1]:
                out += wrap_rich(it, width, "• ", "  ")
        elif kind == "ol":
            for n, it in enumerate(b[1], 1):
                out += wrap_rich(it, width, "%d. " % n, "   ")
        elif kind == "table":
            out += cheat_table(b[1], b[2], width)
    return out


FAMILY = GB + "/family-plan.txt"
FREQ_RE = re.compile(r"(?<![\d.])(\d{2,4}\.\d{2,4})(?![\d.])")


def plan_sections(text, width):
    """Turn the plain-text plan into boxed sections. A line with no indent and no bullet starts a section;
    "* " lines are bullets, and every 4 spaces of indent is one level deeper."""
    rows = text.replace("\t", "    ").split("\n")
    title = ""
    while rows and not rows[0].strip():
        rows.pop(0)
    if rows and not rows[0].lstrip().startswith(("* ", "- ")) and not rows[0].startswith(" "):
        title = rows.pop(0).strip()
    secs, items, blank = [], None, True
    for raw in rows:
        if not raw.strip():
            blank = True
            continue
        ind = len(raw) - len(raw.lstrip(" "))
        st = raw.strip()
        bullet = st.startswith(("* ", "- ")) or st in ("*", "-")
        after_blank, blank = blank, False
        if ind == 0 and not bullet and (items is None or (after_blank and items)):   # a heading
            items = []
            secs.append((st.upper(), items))
            continue
        if items is None:
            items = []
            secs.append(("NOTES", items))
        items.append((ind // 4 if bullet else ind // 4, st[2:].strip() if bullet else st, bullet))
    out = []
    for name, its in secs:
        lines = []
        for i, (lv, t, bullet) in enumerate(its):
            parent = i + 1 < len(its) and its[i + 1][0] > lv and its[i + 1][2]
            kind = ("warn" if "!!!" in t else "hot" if "codename" in t.lower() else "sub" if parent else
                    "dim" if t.upper() in ("TBD", "TBA", "?") else "body")
            t = FREQ_RE.sub(lambda m: "`%s`" % m.group(1), t.replace("`", "'"))
            if bullet:
                pre = "  " * lv
                wl = wrap_rich(t, width, pre + "•◦▪"[min(lv, 2)] + " ", pre + "  ")
            else:
                wl = wrap_rich(t, width, "  " * lv, "  " * lv)
            lines += [[(p, kind if k == "body" else k) for p, k in ln] for ln in wl]
        out.append((name, lines or [[("(nothing here yet)", "dim")]]))
    return title, out


class DocScreens:
    def doc_view(self, title, build, keys="", on_key=None):
        """A page of boxed sections (two columns on a wide screen) that scrolls.
        build(width) -> [(section title, [line, ...])], a line being [(text, kind), ...].
        on_key(ch) returns "close" to leave, anything true when it used the key."""
        scr = self.scr
        off = 0
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " %s " % title() if callable(title) else " %s " % title
            self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
            ncol = 2 if w >= 150 else 1
            gapc = 3
            colw = (w - 6 - gapc * (ncol - 1)) // ncol if ncol == 2 else min(110, w - 6)
            x0 = 3 if ncol == 2 else max(3, (w - colw) // 2)
            boxes = [(si, st, ln) for si, (st, ln) in enumerate(build(colw - 4))]
            if ncol == 2 and len(boxes) > 1:               # split the sections between the columns as evenly as possible
                hts = [len(b[2]) + 3 for b in boxes]
                k = min(range(1, len(boxes)), key=lambda k: max(sum(hts[:k]), sum(hts[k:])))
                cols = [boxes[:k], boxes[k:]]
            else:
                cols = [boxes]
                if ncol == 2:
                    colw, x0 = min(110, w - 6), max(3, (w - min(110, w - 6)) // 2)
            rows_ = []
            for col in cols:
                r = []
                for si, st, lines in col:
                    r.append(("top", st, si))
                    r += [("line", ln, si) for ln in lines]
                    r += [("bot", None, si), ("gap", None, si)]
                rows_.append(r)
            y0, view = 3, h - 6
            longest = max(len(r) for r in rows_)
            off = max(0, min(off, longest - view))
            att = {"body": self.cp(11), "code": self.cp(9) | curses.A_BOLD, "th": self.cp(9) | curses.A_BOLD,
                   "rule": self.cp(10), "sub": self.cp(9) | curses.A_BOLD, "hot": self.cp(25) | curses.A_BOLD,
                   "warn": self.cp(17) | curses.A_BOLD, "dim": self.cp(10)}
            for ci, r in enumerate(rows_):
                x = x0 + ci * (colw + gapc)
                for i, (kind, pay, si) in enumerate(r[off: off + view]):
                    yy = y0 + i
                    ba = self.cp(6 + si % 3) | curses.A_BOLD
                    if kind == "top":
                        self.box_top(colw, pay, ba, yy, x)
                    elif kind == "bot":
                        self.put(yy, x, "╰" + "─" * (colw - 2) + "╯", ba)
                    elif kind == "line":
                        self.put(yy, x, "│", ba)
                        self.put(yy, x + colw - 1, "│", ba)
                        xx = x + 2
                        for p, k in pay:
                            self.put(yy, xx, p[: max(0, x + colw - 2 - xx)], att.get(k, self.cp(11)))
                            xx += len(p)
            scroll = ""
            if longest > view:
                scroll = "[↑↓ PgUp PgDn] scroll   "
                more = (" ▲ more above " if off else "") + (" ▼ more below " if off + view < longest else "")
                pct = "%d%%" % (100 * min(off + view, longest) // longest)
                self.put(h - 3, max(2, (w - len(more) - len(pct) - 3) // 2), more + "  " + pct, self.cp(10) | curses.A_BOLD)
            elif self.msg and time.time() - self.msg_t < 6:
                self.put(h - 3, max(2, (w - len(self.msg)) // 2), self.msg[: w - 4], self.cp(9) | curses.A_BOLD)
            self.screen_footer((scroll + keys).strip())
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if on_key:
                r = on_key(ch)
                if r == "close":
                    break
                if r == "top":
                    off = 0
                    continue
                if r:
                    continue
            if self.screen_nav(ch):
                break
            if ch == curses.KEY_DOWN:
                off += 1
            elif ch == curses.KEY_UP:
                off -= 1
            elif ch in (curses.KEY_NPAGE, ord(" ")):
                off += max(1, view - 2)
            elif ch == curses.KEY_PPAGE:
                off -= max(1, view - 2)
            elif ch == curses.KEY_HOME:
                off = 0
            elif ch == curses.KEY_END:
                off = 10 ** 6
            off = max(0, off)

    def lingo_screen(self):
        self.doc_view("Q CODES AND HAM LINGO",
                      lambda wd: [(t, cheat_section(b, wd)) for t, b in LINGO])

    def howto_screen(self):
        self.doc_view("HOW TO USE GO BAG COMMAND",
                      lambda wd: [(t, cheat_section(b, wd)) for t, b in HOWTO])

    def cheat_screen(self):
        keys = ["all"] + [b[0] for b in CHEAT_BANDS]
        names = ["ALL BANDS"] + [b[1] for b in CHEAT_BANDS]
        want = settings().get("cheat_band", "10m")
        st = {"i": keys.index(want) if want in keys else keys.index("10m")}

        def band_rows():
            rows = [("ALL BANDS", "every band side by side, plus the modes")]
            for b in CHEAT_BANDS:
                rows.append((b[1], "%s · FT8 %s" % (b[2], next((f for m, f, _ in b[5] if m == "FT8"), "-"))))
            return rows
        first = self.pick_popup("WHICH BAND?", band_rows(), st["i"], note="Pick a band to see its digital modes.", footer="[↑↓] pick  [Enter] show it  [Esc] back")
        self.repaint = True
        if first is None:
            return
        st["i"] = first
        save_settings(cheat_band=keys[first])

        def title():
            return "DIGITAL MODES INFO · " + names[st["i"]]

        def on_key(ch):
            if ch in (ord("b"), ord("B")):
                rows = band_rows()
                pick = self.pick_popup("PICK A BAND", rows, st["i"], note="", footer="[↑↓] pick  [Enter] show it")
                self.repaint = True
                if pick is not None:
                    st["i"] = pick
                    save_settings(cheat_band=keys[pick])
                    return "top"
                return True
            if ch in (curses.KEY_RIGHT, ord("]")):
                st["i"] = (st["i"] + 1) % len(keys)
            elif ch in (curses.KEY_LEFT, ord("[")):
                st["i"] = (st["i"] - 1) % len(keys)
            else:
                return False
            save_settings(cheat_band=keys[st["i"]])
            return "top"
        self.doc_view(title, lambda wd: cheat_sections(keys[st["i"]], wd),
                      keys="[B] pick a band  [←→] next / previous band", on_key=on_key)

    # ----- About & contact page
    def about_screen(self):
        import platform

        def build(wd):
            P = lambda t, k="body": wrap_rich(t, wd) if k == "body" else [[("".join(p for p, _ in ln), k)] for ln in wrap_rich(t, wd)]
            yr = time.strftime("%Y")
            return [
                ("GO BAG COMMAND", P("Version %s  ·  by Hamer Radio Labs, a Bub's Garage project" % VERSION, "sub") + [[]] +
                 P("A keyboard-driven field station hub for an off-grid ham radio go-bag laptop: aircraft and APRS maps, "
                   "Direwolf, Winlink, WSJT-X, a built-in logbook, satellites, weather alerts, " + ("" if PUBLIC else "the TAK server, ") + "the hotspot and "
                   "the offline library, all from one screen and one set of tabs.")),
                ("CONTACT", P("Email:      `contact@bubs-garage.com`") + P("GitHub:     github.com/BubsGarage")),
                ("FEATURE REQUESTS & BUG REPORTS",
                 P("Have an idea for something Go Bag Command should do, or found something that doesn't work right? "
                   "Email `contact@bubs-garage.com` and tell me about it.") + [[]] +
                 P("For a problem, it helps to include:", "sub") +
                 wrap_rich("what you pressed and what happened", wd, "• ", "  ") +
                 wrap_rich("a photo of the screen", wd, "• ", "  ") +
                 wrap_rich("the version number (under THIS LAPTOP) and the file `~/.cache/gobag.log`", wd, "• ", "  ")),
                ("COPYRIGHT", P("© %s Bub's Garage." % yr + (" Free software under the GNU General Public License, version 3 or later." if PUBLIC else " All rights reserved."), "sub") + [[]] +
                 (P("You may use, study, share and change Go Bag Command under the terms of that licence. It comes with NO WARRANTY. "
                    "The full text is in `~/gobag/docs/LICENSE` and at gnu.org/licenses/gpl-3.0. The HRL and Hamer Radio Labs names, logos and badge belong to "
                    "Bub's Garage and are not covered by that licence: you may not use them to suggest your version is ours. Questions: `contact@bubs-garage.com`.") if PUBLIC else
                  P("HRL and Hamer Radio Labs (HAMer Radio Labs), including the HRL name, logos and badge, are the property of "
                    "Bub's Garage and are copyright © %s Bub's Garage. Go Bag Command and the HRL screens may not be copied, "
                    "resold or passed off as someone else's work without written permission. Questions: `contact@bubs-garage.com`." % yr)) + [[]] +
                 P("Go Bag Command works alongside these free programs and services, which belong to their own authors and are "
                   "not part of or affiliated with Bub's Garage: Direwolf, Pat (Winlink), WSJT-X, Fldigi, ZBM2 CW Tool by Deric Knight KO6EJV (MIT license; powers the CW Station), readsb / tar1090, " +
                   ("Kiwix, gpsd, rtl-sdr, multimon-ng, SatDump, tmux." if PUBLIC else "OpenTAKServer, Kiwix, gpsd, rtl-sdr, multimon-ng, SatDump, Gqrx, tmux.")) + [[]] +
                 P("Data from CelesTrak (satellite orbits), NOAA Space Weather Prediction Center (band conditions), "
                   "NOAA Weather Radio, the National Weather Service, APRS-IS, HearHam (repeater list), RepeaterBook.com (data courtesy of "
                   "RepeaterBook.com, when you import your own export), and the US Census geocoder. Place search and driving routes use "
                   "map data © OpenStreetMap contributors (ODbL) through Nominatim and OSRM. Details: `~/gobag/docs/DATA-SOURCES.md`.", "dim")),
                ("GOOD TO KNOW", wrap_rich("Not a replacement for 911 or official emergency services.", wd, "• ", "  ") +
                 wrap_rich("You're responsible for what you transmit. The band privileges page follows FCC Part 97 as of "
                           "February 2026 - double-check the current rules.", wd, "• ", "  ") +
                 wrap_rich("Satellite passes, band conditions and power estimates are approximate.", wd, "• ", "  ")),
                ("THIS LAPTOP", P("Go Bag Command %s  ·  %s  ·  Python %s" % (VERSION, socket.gethostname(), platform.python_version())) +
                 P("Program:  `~/gobag/gobag.py`") + P("Settings: `~/.config/gobag/settings.json`") +
                 P("Error log: `~/.cache/gobag.log`")),
            ]
        self.doc_view("ABOUT GO BAG COMMAND", build)

    # ----- Family Emergency Plan: a page you can read and edit right here
    def family_screen(self):
        st = {"text": "\n".join(read_lines(FAMILY, 5000))}

        def build(wd):
            if not st["text"].strip():
                return [("FAMILY EMERGENCY PLAN", [[("No plan written yet. Press E to start one.", "dim")]])]
            return plan_sections(st["text"], wd)[1]

        def key(ch):
            if ch in (ord("e"), ord("E"), 10, 13):
                new = self.text_editor("EDITING THE FAMILY EMERGENCY PLAN", st["text"], FAMILY)
                if new is not None:
                    st["text"] = new
                return True
            return None
        self.doc_view(lambda: (plan_sections(st["text"], 80)[0] or "Family Emergency Plan").upper(), build,
                      "[E] edit the plan", key)

    def text_editor(self, title, text, path=None, quick=False):
        """A small full-screen text editor. Saves to path (if given) and returns the new text, or None if nothing changed."""
        scr = self.scr
        L = text.replace("\t", "    ").split("\n") or [""]
        cy = cx = top = left = 0
        dirty, saved_any, asking, note = False, False, False, ""
        curses.raw()                                      # so Ctrl+S reaches us instead of freezing the terminal
        try:
            curses.curs_set(1)
        except curses.error:
            pass

        def save():
            body = "\n".join(l.rstrip() for l in L).rstrip("\n") + "\n"
            if path:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                tmp = path + ".new"
                with open(tmp, "w") as f:
                    f.write(body)
                os.replace(tmp, path)
            return body
        try:
            while True:
                h, w = scr.getmaxyx()
                view, tw = h - 6, w - 6
                cy = max(0, min(cy, len(L) - 1))
                cx = max(0, min(cx, len(L[cy])))
                top = min(max(top, cy - view + 1), cy) if view > 0 else 0
                left = min(max(left, cx - tw + 1), cx) if tw > 0 else 0
                self.begin_frame()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                t = " %s%s " % (title, "  ● not saved" if dirty else "")
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                for i in range(view):
                    if top + i < len(L):
                        self.put(3 + i, 3, L[top + i][left: left + tw], self.cp(11))
                if asking:
                    f = " Save your changes?   Y = save   N = throw them away   any other key = keep editing "
                    self.put(h - 3, max(1, (w - len(f)) // 2), f, self.cp(9) | curses.A_BOLD | curses.A_REVERSE)
                elif note:
                    self.put(h - 3, max(1, (w - len(note)) // 2), note, self.cp(9) | curses.A_BOLD)
                f = "F2 or Ctrl+S save   Esc done   Tab indents   start a line with * for a bullet   line %d/%d" % (cy + 1, len(L))
                self.put(h - 2, max(1, (w - len(f)) // 2), f[: w - 2], self.cp(10) | curses.A_BOLD)
                try:
                    scr.move(3 + cy - top, 3 + cx - left)
                except curses.error:
                    pass
                scr.refresh()
                try:
                    k = scr.get_wch()
                except curses.error:
                    continue
                note = ""
                if asking:
                    asking = False
                    if k in ("y", "Y"):
                        text = save()
                        return text
                    if k in ("n", "N"):
                        return text if saved_any else None
                    continue
                if k in ("\x13", curses.KEY_F2):                       # Ctrl+S / F2
                    text = save()
                    dirty, saved_any = False, True
                    note = "Saved" + (" to " + path.replace(HOME, "~") if path else "")
                elif k == "\x1b":
                    if quick:                                           # writing a message: Esc means "done"
                        return "\n".join(L).rstrip() + "\n"
                    if dirty:
                        asking = True
                    else:
                        return text if saved_any else None
                elif k == "\x03":                                       # Ctrl+C does nothing here
                    continue
                elif k in ("\n", "\r", curses.KEY_ENTER):
                    rest = L[cy][cx:]
                    ind = len(L[cy]) - len(L[cy].lstrip(" "))
                    keep = " " * ind + ("* " if L[cy].lstrip().startswith("* ") and rest.strip() == "" and L[cy].strip() != "*" else "")
                    L[cy] = L[cy][:cx]
                    L.insert(cy + 1, keep + rest.lstrip(" ") if keep else rest)
                    cy, cx, dirty = cy + 1, len(keep), True
                elif k in ("\x7f", "\x08", curses.KEY_BACKSPACE):
                    if cx:
                        L[cy] = L[cy][:cx - 1] + L[cy][cx:]
                        cx -= 1
                    elif cy:
                        cx = len(L[cy - 1])
                        L[cy - 1] += L.pop(cy)
                        cy -= 1
                    dirty = True
                elif k == curses.KEY_DC:
                    if cx < len(L[cy]):
                        L[cy] = L[cy][:cx] + L[cy][cx + 1:]
                    elif cy + 1 < len(L):
                        L[cy] += L.pop(cy + 1)
                    dirty = True
                elif k == "\t":
                    L[cy] = L[cy][:cx] + "    " + L[cy][cx:]
                    cx, dirty = cx + 4, True
                elif k == curses.KEY_BTAB:
                    if L[cy].startswith("    "):
                        L[cy], cx, dirty = L[cy][4:], max(0, cx - 4), True
                elif k == curses.KEY_UP:
                    cy -= 1
                elif k == curses.KEY_DOWN:
                    cy += 1
                elif k == curses.KEY_LEFT:
                    if cx:
                        cx -= 1
                    elif cy:
                        cy, cx = cy - 1, 10 ** 6
                elif k == curses.KEY_RIGHT:
                    if cx < len(L[cy]):
                        cx += 1
                    elif cy + 1 < len(L):
                        cy, cx = cy + 1, 0
                elif k == curses.KEY_HOME:
                    cx = 0
                elif k == curses.KEY_END:
                    cx = len(L[cy])
                elif k == curses.KEY_PPAGE:
                    cy -= max(1, view - 1)
                elif k == curses.KEY_NPAGE:
                    cy += max(1, view - 1)
                elif k == curses.KEY_RESIZE:
                    self.repaint = True
                elif isinstance(k, str) and k.isprintable():
                    L[cy] = L[cy][:cx] + k + L[cy][cx:]
                    cx, dirty = cx + 1, True
                cy = max(0, min(cy, len(L) - 1))
                cx = min(cx, len(L[cy]))
        finally:
            curses.noraw()
            curses.cbreak()
            try:
                curses.curs_set(0)
            except curses.error:
                pass
            self.repaint = True


# ---------- APRS text messages + "beacon my position now" (over the radio, through Direwolf) ----------
MSGFILE = GB + "/aprs-messages.json"
APRS_TOCALL = "APZGBC"                     # APZ = experimental software, GBC = Go Bag Command


def aprs_mycall():
    try:
        m = re.search(r"^\s*MYCALL\s+(\S+)", open(HOME + "/direwolf-aprs.conf").read(), re.M)
        if m:
            return m.group(1).upper()
    except OSError:
        pass
    return (fd_settings().get("call") or DEFAULT_CALL).upper()


def ax25_addr(call, last=False, cmd=False):
    base, _, ssid = call.upper().partition("-")
    try:
        n = int(ssid or 0) & 15
    except ValueError:
        n = 0
    return bytes(ord(c) << 1 for c in base.ljust(6)[:6]) + bytes([(0xE0 if cmd else 0x60) | (n << 1) | (1 if last else 0)])


def kiss_ui(src, dst, path, info):
    """One APRS packet as a KISS frame, ready for Direwolf to transmit."""
    data = ax25_addr(dst, cmd=True) + ax25_addr(src, last=not path)
    for i, p in enumerate(path):
        data += ax25_addr(p, last=i == len(path) - 1)
    data += b"\x03\xf0" + info.encode("latin-1", "replace")
    data = data.replace(b"\xdb", b"\xdb\xdd").replace(b"\xc0", b"\xdb\xdc")
    return b"\xc0\x00" + data + b"\xc0"


def aprs_pos_text(lat, lon, sym="/l", comment="Go Bag Command"):
    la, lo = abs(lat), abs(lon)
    return "=%02d%05.2f%s%s%03d%05.2f%s%s%s" % (int(la), (la - int(la)) * 60, "N" if lat >= 0 else "S", sym[0],
                                               int(lo), (lo - int(lo)) * 60, "E" if lon >= 0 else "W", sym[1], comment)


class AprsMessenger:
    """Keeps a KISS connection to Direwolf: receives messages for you (and answers with an ack), sends yours
    (retrying until the other station acks), and sends position beacons."""

    def __init__(self):
        self.call = aprs_mycall()
        self.lock = threading.Lock()
        self.sock, self.status, self.connected = None, "starting...", False
        self.port = AprsFeed().kiss_port()
        d = read_json(MSGFILE) or {}
        self.msgs, self.next_id, self.unread = d.get("msgs", []), d.get("next_id", 1), d.get("unread", 0)
        self.heard = []                               # other people's messages heard on frequency (not saved)
        self.last_beacon = d.get("last_beacon", 0)
        self._stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()
        threading.Thread(target=self._retry, daemon=True).start()

    def save(self):
        with self.lock:
            data = {"msgs": self.msgs[-300:], "next_id": self.next_id, "unread": self.unread, "last_beacon": self.last_beacon}
        try:
            tmp = MSGFILE + ".new"
            json.dump(data, open(tmp, "w"))
            os.replace(tmp, MSGFILE)
        except OSError:
            pass

    def stop(self):
        self._stop.set()
        try:
            self.sock and self.sock.close()
        except OSError:
            pass

    def _send(self, info, path=None):
        s = self.sock
        if not s:
            return False
        p = [x for x in (path if path is not None else settings().get("aprs_path", "WIDE1-1,WIDE2-1")).split(",") if x]
        try:
            s.sendall(kiss_ui(self.call, APRS_TOCALL, p, info))
            return True
        except OSError:
            return False

    def _run(self):
        while not self._stop.is_set():
            aprs_on = subprocess.run(["pgrep", "-f", r"direwolf.*aprs"], capture_output=True).returncode == 0
            if not aprs_on:                              # never talk to the PACKET Direwolf - wrong frequency for APRS
                self.status = ("Packet Mode is running - APRS messages need APRS Mode (press S)"
                               if subprocess.run(["pgrep", "-x", "direwolf"], capture_output=True).returncode == 0
                               else "APRS Mode is off - press S to start it")
                self._stop.wait(4)
                continue
            try:
                s = socket.create_connection(("127.0.0.1", self.port), timeout=3)
                s.settimeout(2)
                self.sock, self.connected = s, True
                self.status = "connected to Direwolf (KISS port %d)" % self.port
                buf = b""
                while not self._stop.is_set():
                    try:
                        chunk = s.recv(4096)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buf += chunk
                    frames, buf = kiss_frames(buf)
                    for f in frames:
                        d = ax25_decode(f)
                        if d:
                            self.got(*d)
                s.close()
            except OSError:
                pass
            self.sock, self.connected = None, False
            self.status = "APRS Mode is starting, or its KISS port %d is closed" % self.port
            self._stop.wait(4)

    def got(self, src, dest, info):
        wx_note(src, dest, info, "radio (APRS Mode)")     # log weather stations for the weekly export
        if not info.startswith(":") or len(info) < 11 or info[10] != ":":
            return
        to, body = info[1:10].strip().upper(), info[11:]
        if src.upper() == self.call:
            return                                      # our own packet coming back from a digipeater
        m = re.match(r"^(ack|rej)([A-Za-z0-9]{1,5})\}?.*$", body)
        if m and to == self.call:
            with self.lock:
                for x in self.msgs:
                    if x["dir"] == "out" and x["to"] == src.upper() and x.get("id") == m.group(2) and x["status"] in ("sending", "no ack"):
                        x["status"] = "acked" if m.group(1) == "ack" else "rejected"
            self.save()
            return
        text, mid = body, None
        if "{" in body:
            text, _, rest = body.rpartition("{")
            mid = rest.split("}")[0][:5] or None
        if to != self.call:
            if not to.startswith("BLN") and len(self.heard) < 400:
                self.heard.append(dict(t=time.time(), frm=src.upper(), to=to, text=text.strip()))
            return
        if mid:
            self._send(":%-9s:ack%s" % (src.upper(), mid))
        with self.lock:
            dup = any(x["dir"] == "in" and x["frm"] == src.upper() and x.get("id") == mid and mid and time.time() - x["t"] < 1800
                      for x in self.msgs)
            if not dup:
                self.msgs.append(dict(t=time.time(), dir="in", frm=src.upper(), to=to, text=text.strip(), id=mid, status="new"))
                self.unread += 1
        if not dup:
            self.save()

    def send_msg(self, to, text):
        to, text = to.upper().strip(), text.strip()[:67].replace("{", "(").replace("|", "/").replace("~", "-")
        with self.lock:
            mid = str(self.next_id)
            self.next_id = self.next_id % 99999 + 1
            m = dict(t=time.time(), dir="out", frm=self.call, to=to, text=text, id=mid, status="sending", tries=0, next=0)
            self.msgs.append(m)
        self.save()
        self._try(m)
        return m

    def _try(self, m):
        if self._send(":%-9s:%s{%s" % (m["to"], m["text"], m["id"])):
            m["tries"] += 1
        m["next"] = time.time() + 30 * min(4, 2 ** max(0, m["tries"] - 1))

    def _retry(self):
        while not self._stop.wait(2):
            changed = False
            with self.lock:
                todo = [m for m in self.msgs if m["dir"] == "out" and m["status"] == "sending" and time.time() >= m.get("next", 0)]
            for m in todo:
                if m.get("tries", 0) >= 5:
                    m["status"] = "no ack"
                else:
                    self._try(m)
                changed = True
            if changed:
                self.save()

    def beacon(self, lat, lon):
        ok = self._send(aprs_pos_text(lat, lon, settings().get("aprs_symbol", "/l"), settings().get("aprs_comment", "Go Bag Command")))
        if ok:
            self.last_beacon = time.time()
            self.save()
        return ok


def aprs_unread():
    d = read_json(MSGFILE) or {}
    return d.get("unread", 0)


class AprsMsgScreens:
    def aprsmsg_screen(self):
        scr = self.scr
        if not getattr(self, "am", None):
            self.am = AprsMessenger()
        am = self.am
        sel, show_heard = None, False
        if True:
            while True:
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                t = " APRS MESSAGES · %s " % am.call
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                ok = am.connected
                self.put(2, 3, ("● " if ok else "○ ") + am.status, (self.cp(9) | curses.A_BOLD) if ok else self.cp(17) | curses.A_BOLD)
                lb = "last beacon " + (ago(time.time() - am.last_beacon) if am.last_beacon else "never")
                self.put(2, w - len(lb) - 4, lb, self.cp(10))
                if am.unread:
                    with am.lock:
                        am.unread = 0
                        for x in am.msgs:
                            if x["status"] == "new":
                                x["status"] = "read"
                    am.save()
                with am.lock:
                    rows = list(am.heard if show_heard else am.msgs)
                bw, top = w - 4, 3
                view = h - 9
                self.box_top(bw, "HEARD ON FREQUENCY (other people's messages)" if show_heard else "CONVERSATIONS", self.cp(6) | curses.A_BOLD, top, 2)
                for i in range(view):
                    self.put(top + 1 + i, 2, "│", self.cp(6) | curses.A_BOLD)
                    self.put(top + 1 + i, 2 + bw - 1, "│", self.cp(6) | curses.A_BOLD)
                self.put(top + view + 1, 2, "╰" + "─" * (bw - 2) + "╯", self.cp(6) | curses.A_BOLD)
                if sel is None or sel >= len(rows):
                    sel = len(rows) - 1
                first = max(0, min(sel - view + 1, len(rows) - view)) if rows else 0
                if not rows:
                    m = ("Nothing heard yet." if show_heard else
                         "No messages yet.  Press N to send one - for example to your phone's APRS call.")
                    self.put(top + 2, 5, m, self.cp(10))
                for i, x in enumerate(rows[first: first + view]):
                    k = first + i
                    when = time.strftime("%a %H:%M", time.localtime(x["t"]))
                    if show_heard:
                        line, at = "%s  %-9s → %-9s  %s" % (when, x["frm"], x["to"], x["text"]), self.cp(11)
                    elif x["dir"] == "in":
                        line, at = "%s  %-9s → you      %s" % (when, x["frm"], x["text"]), self.cp(25) | curses.A_BOLD
                    else:
                        st = {"sending": "sending (try %d)" % x.get("tries", 0), "acked": "✓ received", "no ack": "no answer",
                              "rejected": "rejected"}.get(x["status"], x["status"])
                        line = "%s  you → %-9s  %s" % (when, x["to"], x["text"])
                        line = line.ljust(bw - 22)[: bw - 22] + st.rjust(18)
                        at = self.cp(11) if x["status"] == "acked" else self.cp(17) | curses.A_BOLD if x["status"] in ("no ack", "rejected") else self.cp(10) | curses.A_BOLD
                    if k == sel:
                        at = self.cp(13) | curses.A_BOLD
                    self.put(top + 1 + i, 4, line[: bw - 4].ljust(bw - 4), at)
                if self.msg and time.time() - self.msg_t < 6:
                    self.put(h - 3, max(2, (w - len(self.msg)) // 2), self.msg[: w - 4], self.cp(9) | curses.A_BOLD)
                f = "[N] new message  [R] reply  [B] beacon my position  [H] %s  [S] start APRS Mode  [Esc] menu" % (
                    "my messages" if show_heard else "heard on freq")
                self.put(h - 2, max(1, (w - len(f)) // 2), f[: w - 2], self.cp(10) | curses.A_BOLD)
                scr.refresh()
                ch = scr.getch()
                if ch == -1:
                    continue
                if ch in (27, ord("q"), ord("Q"), ord("x"), ord("X")):
                    self.repaint = True
                    break
                if ch == curses.KEY_UP and sel:
                    sel -= 1
                elif ch == curses.KEY_DOWN and rows and sel < len(rows) - 1:
                    sel += 1
                elif ch in (ord("h"), ord("H")):
                    show_heard, sel = not show_heard, None
                elif ch in (ord("n"), ord("N"), ord("r"), ord("R")):
                    to = None
                    if ch in (ord("r"), ord("R")) and rows and sel is not None:
                        x = rows[sel]
                        to = x["frm"] if (show_heard or x["dir"] == "in") else x["to"]
                    if not to:
                        to = self._prompt("SEND TO (callsign-SSID)", "", 9, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-")
                    if to:
                        txt = self._prompt("MESSAGE TO %s (67 letters max)" % to, "", 67, None, upper=False)
                        if txt:
                            if not am.connected:
                                self.say("Saved, but Direwolf isn't connected - it will NOT go out. Start APRS Mode first.")
                            am.send_msg(to, txt)
                            sel = None
                            if am.connected:
                                self.say("Sending to %s - it retries until %s answers" % (to, to))
                elif ch in (ord("b"), ord("B")):
                    lat, lon, src = self.watch.loc
                    if lat is None:
                        self.say("No position yet - wait for a GPS fix")
                    elif am.beacon(lat, lon):
                        self.say("Beacon sent: %.4f, %.4f (from %s)" % (lat, lon, src))
                    else:
                        self.say("Could not send - Direwolf isn't connected (press S to start APRS Mode)")
                elif ch in (ord("s"), ord("S")):
                    i, e = self.entry(name="APRS Mode (Direwolf)")
                    if i is None:
                        self.say("APRS Mode isn't set up on this laptop")
                    else:
                        self.say(self.open_prog(i, background=True))


# ---------- Winlink mail (reads and writes Pat's own mailbox files) + ICS-213 form ----------
WL_SEEN = GB + "/winlink-seen.json"
FORMS = GB + "/forms"
WL_BOXES = [("in", "INBOX"), ("out", "OUTBOX (waiting to send)"), ("sent", "SENT"), ("archive", "ARCHIVE")]


def pat_config():
    for p in (HOME + "/.config/pat/config.json", HOME + "/.wl2k/config.json"):
        d = read_json(p)
        if d:
            return d
    return {}


def pat_mycall():
    return (pat_config().get("mycall") or fd_settings().get("call") or DEFAULT_CALL).upper()


def pat_mailbox():
    """Pat's mailbox folder for your callsign (it has in/ out/ sent/ archive/ inside)."""
    call = pat_mycall()
    roots = [HOME + "/.local/share/pat/mailbox", HOME + "/.wl2k/mailbox"]
    for r in roots:
        if os.path.isdir(os.path.join(r, call)):
            return os.path.join(r, call)
    found = [d for r in roots for d in glob.glob(r + "/*") if os.path.isdir(d + "/in") or os.path.isdir(d + "/out")]
    if found:
        return max(found, key=os.path.getmtime)
    return os.path.join(roots[0], call)


def b2f_read(path):
    """Read one Winlink message file (.b2f): headers, then the body."""
    data = open(path, "rb").read()
    sep, n = data.find(b"\r\n\r\n"), 4
    if sep < 0:
        sep, n = data.find(b"\n\n"), 2
    head = data[:sep if sep >= 0 else len(data)].decode("latin-1", "replace")
    rest = data[sep + n:] if sep >= 0 else b""
    hd = {}
    for line in head.splitlines():
        k, _, v = line.partition(":")
        hd.setdefault(k.strip().lower(), []).append(v.strip())
    try:
        blen = int((hd.get("body") or ["0"])[0])
    except ValueError:
        blen = len(rest)
    raw = rest[:blen]
    cs = re.search(r"charset=([\w-]+)", (hd.get("content-type") or [""])[0], re.I)
    try:
        body = raw.decode(cs.group(1) if cs else "utf-8")
    except (LookupError, UnicodeDecodeError):
        body = raw.decode("latin-1", "replace")
    strip = lambda a: re.sub(r"^SMTP:", "", a, flags=re.I)
    one = lambda k: (hd.get(k) or [""])[0]
    return dict(mid=one("mid") or os.path.basename(path)[:-4], date=one("date"), frm=strip(one("from")),
                to=[strip(x) for x in hd.get("to", [])], cc=[strip(x) for x in hd.get("cc", [])], subject=one("subject"),
                body=body.replace("\r\n", "\n").replace("\r", "\n"), files=[f.split(" ", 1)[-1] for f in hd.get("file", [])],
                path=path, t=os.path.getmtime(path))


def wl_list(box):
    out = []
    for p in glob.glob(os.path.join(pat_mailbox(), box, "*.b2f")):
        try:
            out.append(b2f_read(p))
        except (OSError, ValueError):
            pass
    return sorted(out, key=lambda m: (m["date"], m["t"]), reverse=True)


def wl_seen():
    return set((read_json(WL_SEEN) or {}).get("seen", []))


def wl_mark_seen(mids):
    s = wl_seen() | set(mids)
    try:
        json.dump({"seen": sorted(s)[-2000:]}, open(WL_SEEN, "w"))
    except OSError:
        pass


def wl_unread():
    seen = wl_seen()
    return sum(1 for p in glob.glob(os.path.join(pat_mailbox(), "in", "*.b2f")) if os.path.basename(p)[:-4] not in seen)


def wl_queue(to, subject, body, cc=()):
    """Put a message in Pat's outbox. Pat sends it the next time you connect."""
    import random
    mycall = pat_mycall()
    mid = "".join(random.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(12))
    addr = lambda a: ("SMTP:" + a) if "@" in a else a.upper()
    b = body.replace("\r\n", "\n").replace("\n", "\r\n").encode("latin-1", "replace")
    head = [("Mid", mid), ("Body", str(len(b))), ("Content-Transfer-Encoding", "8bit"),
            ("Content-Type", "text/plain; charset=ISO-8859-1"), ("Date", time.strftime("%Y/%m/%d %H:%M", time.gmtime())),
            ("From", mycall)] + [("To", addr(a)) for a in to] + [("Cc", addr(a)) for a in cc] + \
           [("Mbo", mycall), ("Subject", subject.encode("latin-1", "replace").decode("latin-1")), ("Type", "Private")]
    d = os.path.join(pat_mailbox(), "out")
    os.makedirs(d, exist_ok=True)
    data = "".join("%s: %s\r\n" % kv for kv in head).encode("latin-1", "replace") + b"\r\n" + b + b"\r\n"
    tmp = os.path.join(d, "." + mid + ".tmp")
    open(tmp, "wb").write(data)
    os.replace(tmp, os.path.join(d, mid + ".b2f"))
    return mid


def ics213_text(f):
    rows = ["GENERAL MESSAGE (ICS 213)", "",
            "1. Incident Name (Optional): %s" % f["incident"],
            "2. To (Name and Position): %s" % f["to"],
            "3. From (Name and Position): %s" % f["frm"],
            "4. Subject: %s" % f["subject"],
            "5. Date: %s        6. Time: %s" % (f["date"], f["time"]),
            "", "7. Message:", f["message"].rstrip(), "",
            "8. Approved by: %s" % f["approved"],
            "", "ICS 213, Page 1"]
    return "\n".join(rows) + "\n"


class WinlinkScreens:
    def winlink_screen(self):
        scr = self.scr
        bi, sel = 0, 0
        cache, cache_t = [], 0
        while True:
            if time.time() - cache_t > 5:
                cache, cache_t = wl_list(WL_BOXES[bi][0]), time.time()
                seen = wl_seen()
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " WINLINK MAIL · %s " % pat_mycall()
            self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
            xx = 3
            for i, (k, nm) in enumerate(WL_BOXES):
                n = len(glob.glob(os.path.join(pat_mailbox(), k, "*.b2f")))
                lab = " %s %d " % (nm.split(" ")[0], n)
                self.put(2, xx, lab, (self.cp(13) | curses.A_BOLD) if i == bi else self.cp(10) | curses.A_BOLD)
                xx += len(lab) + 2
            pat_on = self.watch.pat
            ps = "Pat is ON" if pat_on else "Pat is off"
            self.put(2, w - len(ps) - 4, ps, (self.cp(9) | curses.A_BOLD) if pat_on else self.cp(10))
            bw, view = w - 4, h - 9
            self.box_top(bw, WL_BOXES[bi][1], self.cp(6) | curses.A_BOLD, 3, 2)
            for i in range(view):
                self.put(4 + i, 2, "│", self.cp(6) | curses.A_BOLD)
                self.put(4 + i, 1 + bw, "│", self.cp(6) | curses.A_BOLD)
            self.put(4 + view, 2, "╰" + "─" * (bw - 2) + "╯", self.cp(6) | curses.A_BOLD)
            sel = max(0, min(sel, len(cache) - 1))
            first = max(0, sel - view + 1)
            if not cache:
                self.put(5, 5, {"in": "No mail yet. Press W to open Pat and Connect to check for mail.",
                                "out": "Nothing waiting to send. Press N to write a message or F for an ICS-213 form."}.get(
                    WL_BOXES[bi][0], "Nothing here."), self.cp(10))
            for i, m in enumerate(cache[first: first + view]):
                k = first + i
                new = WL_BOXES[bi][0] == "in" and m["mid"] not in seen
                who = m["frm"] if WL_BOXES[bi][0] == "in" else ", ".join(m["to"])
                line = "%s %-16s  %-28s  %s%s" % ("●" if new else " ", m["date"][5:] or "-", who[:28], m["subject"],
                                                  "  [%d file]" % len(m["files"]) if m["files"] else "")
                at = (self.cp(13) | curses.A_BOLD) if k == sel else (self.cp(25) | curses.A_BOLD) if new else self.cp(11)
                self.put(4 + i, 4, line[: bw - 4].ljust(bw - 4), at)
            if self.msg and time.time() - self.msg_t < 6:
                self.put(h - 3, max(2, (w - len(self.msg)) // 2), self.msg[: w - 4], self.cp(9) | curses.A_BOLD)
            self.screen_footer("[←→] folder  [Enter] read  [N] new  [R] reply  [F] ICS-213 form  [W] Pat / connect")
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if self.screen_nav(ch):
                break
            if ch == curses.KEY_RIGHT:
                bi, sel, cache_t = (bi + 1) % len(WL_BOXES), 0, 0
            elif ch == curses.KEY_LEFT:
                bi, sel, cache_t = (bi - 1) % len(WL_BOXES), 0, 0
            elif ch == curses.KEY_UP:
                sel -= 1
            elif ch == curses.KEY_DOWN:
                sel += 1
            elif ch in (10, 13, curses.KEY_ENTER) and cache:
                m = cache[sel]
                wl_mark_seen([m["mid"]])
                cache_t = 0
                if self.wl_read(m) == "reply":
                    self.wl_compose(m["frm"], "Re: " + re.sub(r"^(re:\s*)+", "", m["subject"], flags=re.I))
            elif ch in (ord("r"), ord("R")) and cache:
                m = cache[sel]
                self.wl_compose(m["frm"] if WL_BOXES[bi][0] == "in" else ", ".join(m["to"]),
                                "Re: " + re.sub(r"^(re:\s*)+", "", m["subject"], flags=re.I))
                cache_t = 0
            elif ch in (ord("n"), ord("N")):
                self.wl_compose()
                cache_t = 0
            elif ch in (ord("f"), ord("F")):
                self.ics213_screen()
                cache_t = 0
            elif ch in (ord("w"), ord("W")):
                self.pat_web()

    def wl_read(self, m):
        lines = ["From:     " + m["frm"], "To:       " + ", ".join(m["to"])] + \
                (["Cc:       " + ", ".join(m["cc"])] if m["cc"] else []) + \
                ["Date:     " + m["date"] + " UTC", "Subject:  " + m["subject"]] + \
                (["Files:    " + ", ".join(m["files"]) + "   (open Pat's web page to save attachments)"] if m["files"] else []) + \
                ["─" * 60, ""]
        for para in m["body"].split("\n"):
            lines += [ "".join(p for p, _ in ln) for ln in wrap_rich(para.replace("`", "'"), 100)] if para.strip() else [""]
        scr, top = self.scr, 0
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " %s " % (m["subject"] or "(no subject)")[: w - 6]
            self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
            view = h - 6
            for i, l in enumerate(lines[top: top + view]):
                hdr = top + i < 6 and ":" in l[:10]
                self.put(3 + i, 4, l[: w - 8], (self.cp(9) | curses.A_BOLD) if hdr else self.cp(11))
            f = "[↑↓ PgUp PgDn] scroll   [R] reply   [Esc] back"
            self.put(h - 2, (w - len(f)) // 2, f, self.cp(10) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            if ch in (27, ord("q"), ord("Q")):
                self.repaint = True
                return None
            if ch in (ord("r"), ord("R")):
                return "reply"
            if ch == curses.KEY_DOWN:
                top = min(max(0, len(lines) - view), top + 1)
            elif ch == curses.KEY_UP:
                top = max(0, top - 1)
            elif ch in (curses.KEY_NPAGE, ord(" ")):
                top = min(max(0, len(lines) - view), top + view - 2)
            elif ch == curses.KEY_PPAGE:
                top = max(0, top - view + 2)

    def wl_compose(self, to="", subject="", body=""):
        to = self._prompt("TO  (callsigns or email addresses, separated by commas)", to, 120, None, upper=False)
        if not to:
            return
        subject = self._prompt("SUBJECT", subject, 80, None, upper=False)
        if subject is None:
            return
        body = self.text_editor("WRITE YOUR MESSAGE  (Esc when you're done)", body, None, quick=True)
        if body is None or not body.strip():
            self.say("Not sent - the message was empty")
            return
        addrs = [a.strip() for a in to.replace(";", ",").split(",") if a.strip()]
        try:
            wl_queue(addrs, subject, body)
            self.say("In your Winlink outbox. Press W, then Connect in Pat, to send it.")
        except OSError as ex:
            self.say("Could not save it: %s" % ex)

    def ics213_screen(self):
        scr = self.scr
        now = time.localtime()
        f = dict(incident="", to="", frm="%s" % fd_settings().get("call", DEFAULT_CALL), subject="",
                 date=time.strftime("%Y-%m-%d", now), time=time.strftime("%H:%M", now), message="", approved="")
        fields = [("incident", "1. Incident name (optional)"), ("to", "2. To (name and position)"),
                  ("frm", "3. From (name and position)"), ("subject", "4. Subject"), ("date", "5. Date"), ("time", "6. Time"),
                  ("message", "7. Message"), ("approved", "8. Approved by (name, position)")]
        sel = 1
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " ICS-213  GENERAL MESSAGE "
            self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
            bw = min(w - 6, 110)
            x = (w - bw) // 2
            y = 3
            for i, (k, lab) in enumerate(fields):
                val = f[k]
                if k == "message":
                    mlines = (val.rstrip().split("\n") if val.strip() else ["(press Enter to write the message)"])[:max(3, h - 22)]
                    self.put(y, x, ("► " if i == sel else "  ") + lab, (self.cp(13) | curses.A_BOLD) if i == sel else self.cp(9) | curses.A_BOLD)
                    for j, ml in enumerate(mlines):
                        self.put(y + 1 + j, x + 4, ml[: bw - 6], self.cp(11) if val.strip() else self.cp(10))
                    y += len(mlines) + 2
                else:
                    self.put(y, x, ("► " if i == sel else "  ") + lab.ljust(34), (self.cp(13) | curses.A_BOLD) if i == sel else self.cp(9) | curses.A_BOLD)
                    self.put(y, x + 37, (val or "-")[: bw - 38], self.cp(11) if val else self.cp(10))
                    y += 2 if k in ("frm", "time") else 1
            if self.msg and time.time() - self.msg_t < 8:
                self.put(h - 3, max(2, (w - len(self.msg)) // 2), self.msg[: w - 4], self.cp(9) | curses.A_BOLD)
            f_ = "[↑↓] field  [Enter] fill in  [S] save a copy  [Q] queue to send by Winlink  [P] preview  [Esc] back"
            self.put(h - 2, max(1, (w - len(f_)) // 2), f_[: w - 2], self.cp(10) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if ch == 27:
                self.repaint = True
                return
            if ch == curses.KEY_UP:
                sel = (sel - 1) % len(fields)
            elif ch == curses.KEY_DOWN:
                sel = (sel + 1) % len(fields)
            elif ch in (10, 13, curses.KEY_ENTER):
                k, lab = fields[sel]
                if k == "message":
                    v = self.text_editor("ICS-213 MESSAGE  (Esc when you're done)", f[k], None, quick=True)
                else:
                    v = self._prompt(lab.upper(), f[k], 80, None, upper=False)
                if v is not None:
                    f[k] = v
                sel = min(sel + 1, len(fields) - 1)
            elif ch in (ord("p"), ord("P")):
                self._view_text("ICS-213 PREVIEW", ics213_text(f))
            elif ch in (ord("s"), ord("S"), ord("q"), ord("Q")):
                if not f["subject"] or not f["message"].strip():
                    self.say("Fill in at least the subject and the message first")
                    continue
                os.makedirs(FORMS, exist_ok=True)
                fn = os.path.join(FORMS, "ICS213-%s.txt" % time.strftime("%Y%m%d-%H%M"))
                open(fn, "w").write(ics213_text(f))
                if ch in (ord("s"), ord("S")):
                    self.say("Saved to " + fn.replace(HOME, "~"))
                    continue
                to = self._prompt("SEND TO  (Winlink callsigns or email addresses, separated by commas)", "", 120, None, upper=False)
                if to:
                    wl_queue([a.strip() for a in to.replace(";", ",").split(",") if a.strip()], "ICS-213: " + f["subject"], ics213_text(f))
                    self.say("Queued in your Winlink outbox (copy saved in ~/gobag/forms). Connect in Pat to send it.")


# ---------- "Can I transmit here?" - US amateur bands and General-class privileges (FCC Part 97, 60 m as of Feb 13 2026) ----------
HAM_BANDS = [("2200m", 0.1357, 0.1378), ("630m", 0.472, 0.479), ("160m", 1.8, 2.0), ("80m", 3.5, 4.0), ("60m", 5.3305, 5.4065),
             ("40m", 7.0, 7.3), ("30m", 10.1, 10.15), ("20m", 14.0, 14.35), ("17m", 18.068, 18.168), ("15m", 21.0, 21.45),
             ("12m", 24.89, 24.99), ("10m", 28.0, 29.7), ("6m", 50.0, 54.0), ("2m", 144.0, 148.0), ("1.25m", 219.0, 225.0),
             ("70cm", 420.0, 450.0), ("33cm", 902.0, 928.0), ("23cm", 1240.0, 1300.0)]
CWDATA, ALLPH, ALL = "CW, RTTY and data (FT8, PSK31...)", "CW, phone (SSB) and image", "every mode: CW, phone, FM, data, image"
P1500 = "1500 W PEP"
GEN_SEGS = [  # (lo, hi, modes, power, note)
    (0.1357, 0.1378, "CW and data", "1 W EIRP", "Register with UTC (utc.org) at least 30 days before you transmit."),
    (0.472, 0.479, "CW and data", "5 W EIRP", "Register with UTC (utc.org) at least 30 days before you transmit."),
    (1.8, 2.0, "every mode: CW, phone, data, image", P1500, ""),
    (3.525, 3.6, CWDATA, P1500, ""), (3.8, 4.0, ALLPH, P1500, "Phone here is LSB by custom."),
    (5.3305, 5.3335, "USB phone, CW and data (2.8 kHz wide max)", "100 W ERP", "60 m channel 5332 kHz (USB dial 5330.5)."),
    (5.3465, 5.3495, "USB phone, CW and data (2.8 kHz wide max)", "100 W ERP", "60 m channel 5348 kHz (USB dial 5346.5)."),
    (5.3515, 5.3665, "USB phone, CW and data (2.8 kHz wide max)", "9.15 W ERP",
     "New 60 m band (Feb 2026). Keep data transmissions short - you share it with other services."),
    (5.3715, 5.3745, "USB phone, CW and data (2.8 kHz wide max)", "100 W ERP", "60 m channel 5373 kHz (USB dial 5371.5)."),
    (5.4035, 5.4065, "USB phone, CW and data (2.8 kHz wide max)", "100 W ERP", "60 m channel 5405 kHz (USB dial 5403.5)."),
    (7.025, 7.125, CWDATA, P1500, ""), (7.175, 7.3, ALLPH, P1500, "Phone here is LSB by custom."),
    (10.1, 10.15, CWDATA + " - no phone", "200 W PEP", "30 m is CW and data only, 200 W max."),
    (14.025, 14.15, CWDATA, P1500, ""), (14.225, 14.35, ALLPH, P1500, ""),
    (18.068, 18.11, CWDATA, P1500, ""), (18.11, 18.168, ALLPH, P1500, ""),
    (21.025, 21.2, CWDATA, P1500, ""), (21.275, 21.45, ALLPH, P1500, ""),
    (24.89, 24.93, CWDATA, P1500, ""), (24.93, 24.99, ALLPH, P1500, ""),
    (28.0, 28.3, CWDATA, P1500, ""), (28.3, 29.7, ALLPH + ", FM above 29.5", P1500, ""),
    (50.0, 50.1, "CW only", P1500, ""), (50.1, 54.0, ALL, P1500, ""),
    (144.0, 144.1, "CW only", P1500, ""), (144.1, 148.0, ALL, P1500, ""),
    (219.0, 220.0, "data only (point-to-point message forwarding)", "50 W PEP", "Needs advance notice to the ARRL - rarely used."),
    (222.0, 225.0, ALL, P1500, ""), (420.0, 450.0, ALL, P1500, "Keep power low near military radar in some areas."),
    (902.0, 928.0, ALL, P1500, ""), (1240.0, 1300.0, ALL, P1500, ""),
]
TECH_SEGS = [(3.525, 3.6), (7.025, 7.125), (21.025, 21.2), (28.0, 28.5), (50.0, 2000.0)]
LICENSES = [("technician", "Technician"), ("general", "General"), ("advanced", "Advanced (no longer issued)"), ("extra", "Amateur Extra")]
LIC_NAME = dict(LICENSES)
_LSB = "Phone here is LSB by custom."
_HF_FULL = ((3.5, 4.0), (7.0, 7.3), (14.0, 14.35), (21.0, 21.45))      # the HF bands where the license classes differ
TECH_HF = [(3.525, 3.6, "CW only", "200 W PEP", ""), (7.025, 7.125, "CW only", "200 W PEP", ""),
           (21.025, 21.2, "CW only", "200 W PEP", ""),
           (28.0, 28.3, "CW, RTTY and data (FT8, PSK31...)", "200 W PEP", ""),
           (28.3, 28.5, "CW and phone (SSB)", "200 W PEP", "")]
ADV_HF = [(3.525, 3.6, CWDATA, P1500, ""), (3.7, 4.0, ALLPH, P1500, _LSB),
          (7.025, 7.125, CWDATA, P1500, ""), (7.125, 7.3, ALLPH, P1500, _LSB),
          (14.025, 14.15, CWDATA, P1500, ""), (14.175, 14.35, ALLPH, P1500, ""),
          (21.025, 21.2, CWDATA, P1500, ""), (21.225, 21.45, ALLPH, P1500, "")]
EXTRA_HF = [(3.5, 3.6, CWDATA, P1500, ""), (3.6, 4.0, ALLPH, P1500, _LSB),
            (7.0, 7.125, CWDATA, P1500, ""), (7.125, 7.3, ALLPH, P1500, _LSB),
            (14.0, 14.15, CWDATA, P1500, ""), (14.15, 14.35, ALLPH, P1500, ""),
            (21.0, 21.2, CWDATA, P1500, ""), (21.2, 21.45, ALLPH, P1500, "")]


def license_class():
    c = (settings().get("license") or "general").lower()
    return c if c in LIC_NAME else "general"


def lic_segs(lic=None):
    """The segments a license class may use: (lo, hi, modes, power, note)."""
    lic = lic or license_class()
    if lic == "general":
        return GEN_SEGS
    common = [s for s in GEN_SEGS if not any(a <= s[0] < b for a, b in _HF_FULL)]
    if lic == "technician":                                   # 80/40/15/10 m CW + 10 m phone, and everything from 6 m up
        return sorted(TECH_HF + [s for s in GEN_SEGS if s[0] >= 50.0], key=lambda s: s[0])
    return sorted(common + (ADV_HF if lic == "advanced" else EXTRA_HF), key=lambda s: s[0])
NOT_HAM = [(26.965, 27.405, "CB radio"), (118.0, 137.0, "aircraft band"), (151.82, 154.6, "MURS"), (156.0, 162.025, "marine VHF"),
           (162.4, 162.55, "NOAA Weather Radio"), (462.5, 467.75, "FRS / GMRS"), (1575.0, 1576.0, "GPS"), (88.0, 108.0, "FM broadcast"),
           (0.53, 1.71, "AM broadcast")]
SPOTS = [(f, "FT8") for f in (1.840, 3.573, 5.357, 7.074, 10.136, 14.074, 18.100, 21.074, 24.915, 28.074, 50.313, 144.174)] + \
        [(f, "FT4") for f in (3.575, 7.0475, 10.140, 14.080, 18.104, 21.140, 24.919, 28.180, 50.318)] + \
        [(f, "JS8Call") for f in (3.578, 7.078, 10.130, 14.078, 21.078, 28.078)] + \
        [(f, "PSK31") for f in (3.580, 7.070, 10.142, 14.070, 21.070, 28.120)] + \
        [(f, "WSPR (USB dial)") for f in (3.5686, 7.0386, 10.1387, 14.0956, 18.1046, 21.0946, 24.9246, 28.1246)] + \
        [(7.030, "QRP CW"), (14.060, "QRP CW"), (14.300, "maritime / emergency nets"), (14.230, "SSTV"), (28.400, "10 m SSB calling"),
         (50.125, "6 m SSB calling"), (52.525, "6 m FM simplex calling"), (144.200, "2 m SSB calling"), (144.390, "APRS"),
         (145.800, "ISS voice downlink"), (145.825, "ISS APRS digipeater"), (146.520, "2 m FM simplex calling"),
         (223.500, "1.25 m FM simplex calling"), (432.100, "70 cm SSB calling"), (446.000, "70 cm FM simplex calling")]


def family_freqs():
    """Frequencies written in the family plan, labeled with their line (like '146.535 - primary')."""
    out = []
    for l in read_lines(FAMILY, 2000):
        for m in FREQ_RE.finditer(l):
            try:
                rest = (l[:m.start()] + l[m.end():]).strip(" *-–:").strip()
                out.append((float(m.group(1)), ("family " + rest if rest else "family plan")[:40]))
            except ValueError:
                pass
    return out


def privileges(f, lic=None):
    """(verdict, lines, nearby) for frequency f in MHz. verdict: "yes" or "no". Uses your license class."""
    lic = lic or license_class()
    band = next((b for b in HAM_BANDS if b[1] <= f <= b[2]), None)
    try:
        rl = repeater_labels()
    except Exception:
        rl = []
    near = [(abs(sf - f), sf, lab) for sf, lab in SPOTS + family_freqs() + rl
            if abs(sf - f) <= (0.012 if f < 30 else 0.03)]
    nl = ["%.4f  %s" % (sf, lab) for _, sf, lab in sorted(near)[:4]]
    if not band:
        other = next((n for lo, hi, n in NOT_HAM if lo <= f <= hi), None)
        return "no", ["%.4f MHz is not in a ham band%s." % (f, " - it's the " + other if other else ""),
                      "You can listen there, but not transmit as a ham."], nl
    seg = next((s for s in lic_segs(lic) if s[0] <= f <= s[1]), None)
    if not seg:
        need = next((n for c, n in LICENSES if c != "advanced" and any(s[0] <= f <= s[1] for s in lic_segs(c))), None)
        if band[0] == "60m":
            why = "Between the 60 m channels - only the four channels and 5351.5-5366.5 kHz are allowed."
        elif need:
            nm = need.split(" (")[0]
            why = "This part of %s needs %s %s class license%s." % (band[0], "an" if nm[0] in "AEIOU" else "a", nm, "" if nm.startswith("Amateur") else " or higher")
        else:
            why = "Nobody may transmit here - it's a gap in the %s band plan." % band[0]
        return "no", ["%s band, but NOT in your %s privileges." % (band[0], LIC_NAME[lic].split(" (")[0]), why], nl
    lines = ["%s band - you CAN transmit here." % band[0], "Modes:  " + seg[2], "Power:  " + seg[3] + " max"]
    if seg[4]:
        lines.append("Note:   " + seg[4])
    if lic == "general" and not any(lo <= f <= hi for lo, hi in TECH_SEGS) and not settings().get("general_in_uls"):
        lines.append("Sign %s/AG here until your General upgrade shows in the FCC database (press A once it does)." % (fd_settings().get("call") or DEFAULT_CALL).upper())
    return "yes", lines, nl


def privilege_chart(lic=None):
    rows = []
    allsegs = lic_segs(lic)
    for b, lo, hi in HAM_BANDS:
        segs = [s for s in allsegs if lo <= s[0] <= hi]
        if not segs:
            rows.append((b, "- no privileges on this band for your class"))
            continue
        if b == "60m":
            rows.append((b, "4 channels 5332/5348/5373/5405 kHz at 100 W ERP, plus 5351.5-5366.5 kHz at 9.15 W ERP"))
            continue
        parts = []
        for s in segs:
            m = "CW/data" if s[2].startswith("CW, RTTY") or s[2].startswith("CW and data") else "CW only" if s[2] == "CW only" \
                else "data only" if s[2].startswith("data only") else "all modes" if s[2].startswith("every") else "phone"
            parts.append("%s-%s %s%s" % (("%.4f" % s[0]).rstrip("0").rstrip("."), ("%.4f" % s[1]).rstrip("0").rstrip("."), m,
                                         "" if s[3] == P1500 else " (" + s[3] + ")"))
        rows.append((b, "  ·  ".join(parts)))
    return rows


# ---------- battery & solar planner ----------
BATT_TYPES = [("LiFePO4", 12.8, 0.9), ("AGM", 12.0, 0.5), ("Lead-acid (flooded)", 12.0, 0.5), ("Li-ion pack", 14.4, 0.8)]
PLAN_FIELDS = [  # key, label, default, step, lo, hi, format, unit
    ("batt", "Battery type", 0, 1, 0, len(BATT_TYPES) - 1, None, ""),
    ("ah", "Battery size", 100, 5, 5, 2000, "%.0f", "Ah"),
    ("rx_a", "Radio on receive", 1.0, 0.1, 0, 30, "%.1f", "A"),
    ("tx_a", "Radio on transmit", 6.0, 0.5, 0, 60, "%.1f", "A"),
    ("duty", "Time spent transmitting", 20, 5, 0, 100, "%.0f", "%"),
    ("laptop", "Laptop", 15, 1, 0, 200, "%.0f", "W"),
    ("other", "Other gear (SDR, GPS, lights)", 5, 1, 0, 500, "%.0f", "W"),
    ("hours", "Hours operating per day", 24, 1, 1, 24, "%.0f", "h"),
    ("solar", "Solar panel", 100, 10, 0, 3000, "%.0f", "W"),
    ("sun", "Full-sun hours per day", 4.0, 0.5, 0, 12, "%.1f", "h"),
    ("eff", "Solar efficiency after losses", 75, 5, 20, 100, "%.0f", "%"),
]


# ----- charge from voltage: resting voltage -> state of charge (volts for ONE 12 V battery, or ONE cell for Li-ion) -----
SOC_TYPES = [  # key, name, short note
    ("lifepo4", "LiFePO4 (12.8 V, 4 cells)", "Very flat between 20% and 90%, so the voltage is only a rough guide."),
    ("agm", "AGM (sealed lead-acid)", "Rest 30 minutes or more with no load and no charger for a fair reading."),
    ("gel", "Gel (sealed lead-acid)", "Treated like AGM here."),
    ("flooded", "Flooded lead-acid (car / deep cycle)", "Rest 30 minutes or more with no load and no charger for a fair reading."),
    ("liion", "Li-ion / LiPo (3.6-3.7 V per cell)", "You give the number of cells in series (3S, 4S, 6S ...)."),
]
SOC_TABLES = {
    "lifepo4": [(10.0, 0), (12.0, 9), (12.5, 14), (12.8, 17), (12.9, 20), (13.0, 30), (13.1, 40), (13.2, 70), (13.3, 90), (13.4, 99), (13.6, 100)],
    "agm": [(10.5, 0), (11.5, 10), (11.65, 20), (11.8, 30), (11.95, 40), (12.08, 50), (12.2, 60), (12.36, 70), (12.5, 80), (12.64, 90), (12.8, 100)],
    "flooded": [(10.5, 0), (11.51, 10), (11.66, 20), (11.81, 30), (11.96, 40), (12.1, 50), (12.24, 60), (12.37, 70), (12.5, 80), (12.62, 90), (12.73, 100)],
    "liion": [(3.27, 0), (3.61, 5), (3.69, 10), (3.71, 15), (3.73, 20), (3.75, 25), (3.77, 30), (3.79, 35), (3.80, 40), (3.82, 45), (3.84, 50),
              (3.85, 55), (3.87, 60), (3.91, 65), (3.95, 70), (3.98, 75), (4.02, 80), (4.08, 85), (4.11, 90), (4.15, 95), (4.20, 100)],
}
SOC_TABLES["gel"] = SOC_TABLES["agm"]
SOC_NOMINAL = {"lifepo4": 12.8, "agm": 12.0, "gel": 12.0, "flooded": 12.0, "liion": 3.6}
SOC_FLOOR = {"lifepo4": 0.10, "agm": 0.50, "gel": 0.50, "flooded": 0.50, "liion": 0.20}   # the lowest charge you should run down to


def soc_from_volts(kind, v):
    """Per-battery (or per-cell) resting volts -> % charge, by straight lines between the table points."""
    t = SOC_TABLES[kind]
    if v <= t[0][0]:
        return 0.0
    if v >= t[-1][0]:
        return 100.0
    for (v0, p0), (v1, p1) in zip(t, t[1:]):
        if v0 <= v <= v1:
            return p0 + (p1 - p0) * (v - v0) / (v1 - v0)
    return 0.0


def soc_report(kind, volts, series, state, ah, load_w):
    """Plain-English lines for a voltage reading. state: 0 resting, 1 under load, 2 charging."""
    per = volts / max(1, series)
    pct = soc_from_volts(kind, per)
    name = next(n for k, n, _ in SOC_TYPES if k == kind)
    unit = "cell" if kind == "liion" else "battery"
    L = ["%s" % name, "Reading: %.2f V  =  %.2f V per %s (%d in series)" % (volts, per, unit, series), ""]
    if state == 0:
        L.append("STATE OF CHARGE:  about %d%%" % round(pct))
    elif state == 1:
        L.append("STATE OF CHARGE:  at least %d%%  (the real number is higher; voltage sags under load)" % round(pct))
    else:
        L.append("STATE OF CHARGE:  at most %d%%  (the real number is lower; voltage reads high while charging)" % round(pct))
    L.append("   %s  %d%%" % (bar(pct / 100.0, 30), round(pct)))
    floor = SOC_FLOOR[kind] * 100
    if pct <= floor:
        L.append("   That is at or below the lowest charge to run to (%d%%). Recharge soon." % floor)
    elif pct <= floor + 15:
        L.append("   Getting low. About %d%% is as far as it should be run down." % floor)
    if kind != "liion" and per < SOC_TABLES[kind][0][0] + 0.01:
        L.append("   Below 10 V per battery it may be damaged or the reading may be wrong. Check it with a good meter.")
    if per > SOC_TABLES[kind][-1][0] + (0.9 if kind != "liion" else 0.12):
        L.append("   This voltage is higher than a full battery rests at: it is being charged, or the type is wrong.")
    nom = SOC_NOMINAL[kind] * series
    usable = max(0.0, pct / 100.0 - SOC_FLOOR[kind])
    wh = ah * nom * usable
    L += ["", "Planner battery size: %.0f Ah   (%.1f V nominal)" % (ah, nom),
          "Energy above the safe floor: about %.0f Wh" % wh]
    if load_w > 0 and state != 2:
        hrs = wh / load_w
        L.append("At your planned load (%.0f W): about %s" % (load_w, ("%dh %02dm" % (int(hrs), int(hrs * 60) % 60)) if hrs < 72 else "%.1f days" % (hrs / 24)))
    L += ["", "How to read this", "  - Best reading: battery rested 30 minutes or more with the radio, laptop and charger off.",
          "  - Under load the voltage drops, and while charging it climbs, so those readings are only a range.",
          "  - LiFePO4 is nearly flat from 20% to 90%. For a true number, use a shunt battery monitor.",
          "  - Cold batteries read a little low. These tables are for roughly room temperature."]
    return L


def laptop_watts():
    """What the laptop draws right now, from its battery sensor (only meaningful when it's on battery)."""
    for b in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        st = (read_lines(b + "/status") or [""])[0].strip()
        pw = sysval(b + "/power_now")
        if pw is None:
            cur, vol = sysval(b + "/current_now"), sysval(b + "/voltage_now")
            pw = cur * vol / 1e6 if cur is not None and vol is not None else None
        if pw:
            return pw / 1e6, st
    return None, ""


def power_math(p):
    name, volts, usable = BATT_TYPES[int(p["batt"])]
    radio_w = 13.0 * (p["rx_a"] * (1 - p["duty"] / 100.0) + p["tx_a"] * p["duty"] / 100.0)
    load_w = radio_w + p["laptop"] + p["other"]
    store_wh = p["ah"] * volts * usable
    day_use = load_w * p["hours"]
    sun_wh = p["solar"] * p["sun"] * p["eff"] / 100.0
    return dict(name=name, volts=volts, usable=usable, radio_w=radio_w, load_w=load_w, amps=load_w / volts, store_wh=store_wh,
                runtime=store_wh / load_w if load_w else 0, day_use=day_use, sun_wh=sun_wh, net=sun_wh - day_use,
                fd_need=load_w * 24, fd_have=store_wh + sun_wh)


class ToolScreens:
    def privileges_screen(self):
        scr = self.scr
        buf = ""
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            lic = license_class()
            t = " CAN I TRANSMIT HERE?  ·  %s class " % LIC_NAME[lic].split(" (")[0]
            self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
            bw = min(w - 6, 120)
            x = (w - bw) // 2
            self.put(3, x, "Type a frequency (MHz or kHz):  ", self.cp(9) | curses.A_BOLD)
            self.put(3, x + 33, (buf + "_").ljust(12), self.cp(13) | curses.A_BOLD)
            f = None
            try:
                f = float(buf) if buf.strip(".") else None
                if f is not None and "." not in buf and f > 1000 and f < 500000:
                    f /= 1000.0                           # 14074 -> 14.074 MHz
            except ValueError:
                f = None
            y = 5
            if f:
                verdict, lines, near = privileges(f)
                col = {"yes": self.cp(9) | curses.A_BOLD, "no": self.cp(17) | curses.A_BOLD}[verdict]
                head = ("✔ YES" if verdict == "yes" else "✘ NO") + "  -  %.4f MHz" % f
                self.box(y, x, bw, head, [(l, 0) for l in lines] + ([("", 0), ("Nearby: " + "   ".join(near), 3)] if near else []),
                         col)
                y += len(lines) + (2 if near else 0) + 3
            else:
                self.put(y, x, "Examples: 14.074   7.200   28400   146.52   5.357", self.cp(10))
                y += 2
            rows = privilege_chart(lic)
            self.box_top(bw, "YOUR %s PRIVILEGES (US)" % LIC_NAME[lic].split(" (")[0].upper(), self.cp(6) | curses.A_BOLD, y, x)
            room = max(0, h - y - 5)
            for i, (b, txt) in enumerate(rows[:room]):
                hit = f is not None and any(lo <= f <= hi for bb, lo, hi in HAM_BANDS if bb == b)
                self.put(y + 1 + i, x, "│", self.cp(6) | curses.A_BOLD)
                self.put(y + 1 + i, x + bw - 1, "│", self.cp(6) | curses.A_BOLD)
                self.put(y + 1 + i, x + 2, ("%-6s " % b), (self.cp(13) | curses.A_BOLD) if hit else self.cp(9) | curses.A_BOLD)
                self.put(y + 1 + i, x + 9, txt[: bw - 11], self.cp(11))
            self.put(y + 1 + min(room, len(rows)), x, "╰" + "─" * (bw - 2) + "╯", self.cp(6) | curses.A_BOLD)
            ag = ("  [A] upgrade shows in ULS: " + ("YES" if settings().get("general_in_uls") else "not yet (sign /AG)")) if lic == "general" else ""
            self.screen_footer("type digits  [Backspace] fix  [L] license class%s" % ag)
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if ch in (27, ord("x"), ord("X")):
                if self.screen_nav(ch):
                    break
                continue
            if ch in (curses.KEY_BACKSPACE, 127, 8):
                buf = buf[:-1]
            elif 31 < ch < 127 and chr(ch) in "0123456789.":
                if len(buf) < 11:
                    buf += chr(ch)
            elif ch in (ord("a"), ord("A")) and lic == "general":
                save_settings(general_in_uls=not settings().get("general_in_uls"))
            elif ch in (ord("l"), ord("L")):
                i = self._menu("YOUR LICENSE CLASS", [n for _, n in LICENSES], sel=[c for c, _ in LICENSES].index(lic),
                               note="Changes what this page and the repeater trip planner treat as allowed.")
                self.repaint = True
                if i is not None:
                    save_settings(license=LICENSES[i][0])
            elif ch in (ord("c"), ord("C")):
                buf = ""

    def charge_check(self, p, load_w):
        """Ask the battery type and voltage, then say how charged it is."""
        last = settings().get("soc_last") or {}
        kinds = [k for k, _, _ in SOC_TYPES]
        sel0 = kinds.index(last.get("kind")) if last.get("kind") in kinds else {0: 0, 1: 1, 2: 3, 3: 4}.get(int(p["batt"]), 0)
        pick = self._menu("WHAT KIND OF BATTERY?", ["%s" % n for _, n, _ in SOC_TYPES], sel0, SOC_TYPES[sel0][2])
        if pick is None:
            return
        kind = kinds[pick]
        ser = str(last["series"]) if last.get("kind") == kind else ("4" if kind == "liion" else "1")
        if kind == "liion":
            v_default, lab = "14.8", "Cells in series (3S = 3, 4S = 4)"
        else:
            v_default, lab = "12.6", "How many 12 V batteries in series (12 V system = 1, 24 V = 2)"
        v = self._prompt("VOLTAGE ON THE BATTERY (volts)", "%.2f" % last["volts"] if last.get("kind") == kind and last.get("volts") else v_default, 7, "0123456789.", False)
        try:
            volts = float(v)
        except (TypeError, ValueError):
            return
        n = self._prompt(lab.upper(), ser, 2, "0123456789", False)
        try:
            series = max(1, min(30, int(n)))
        except (TypeError, ValueError):
            series = 1
        st = self._menu("WHEN DID YOU MEASURE IT?", ["Resting (nothing running, not charging, 30 minutes or more)",
                                                     "While something was running on it (under load)",
                                                     "While it was charging (solar or charger on)"], 0)
        if st is None:
            return
        save_settings(soc_last=dict(kind=kind, volts=volts, series=series))
        lines = soc_report(kind, volts, series, st, float(p["ah"]), load_w)
        self._view_text("BATTERY CHARGE FROM VOLTAGE", "\n".join(lines))

    def power_screen(self):
        scr = self.scr
        p = {k: d for k, _, d, *_ in PLAN_FIELDS}
        p.update(settings().get("power_plan") or {})
        sel = 0
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " BATTERY & SOLAR PLANNER "
            self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
            r = power_math(p)
            two = w >= 120
            lw = min(66, w - 6) if two else min(w - 6, 90)
            lx = 3 if two else (w - lw) // 2
            y = 3
            self.box_top(lw, "YOUR SETUP", self.cp(6) | curses.A_BOLD, y, lx)
            for i, (k, lab, d, step, lo, hi, fmt, unit) in enumerate(PLAN_FIELDS):
                val = BATT_TYPES[int(p[k])][0] if k == "batt" else (fmt % p[k]) + " " + unit
                if k == "batt":
                    val += " · %.1f V · %d%% usable" % (r["volts"], r["usable"] * 100)
                at = (self.cp(13) | curses.A_BOLD) if i == sel else self.cp(11)
                self.put(y + 1 + i, lx, "│", self.cp(6) | curses.A_BOLD)
                self.put(y + 1 + i, lx + lw - 1, "│", self.cp(6) | curses.A_BOLD)
                lab_w = max(8, lw - 36)
                self.put(y + 1 + i, lx + 2, (("► " if i == sel else "  ") + lab[:lab_w].ljust(lab_w) + val.rjust(30))[: lw - 4], at)
            yb = y + 1 + len(PLAN_FIELDS)
            lwatt, lst = laptop_watts()
            extra = [("", 0), ("Laptop right now: %.1f W (%s)%s" % (lwatt, lst.lower() or "?", "  - press L to use it" if lst == "Discharging" else "")
                      if lwatt else "Laptop right now: unknown", 3),
                     ("FT8 calling CQ is about 50% transmit; SSB about 10-20%.", 3)]
            for j, (l, lv) in enumerate(extra):
                self.put(yb + j, lx, "│", self.cp(6) | curses.A_BOLD)
                self.put(yb + j, lx + lw - 1, "│", self.cp(6) | curses.A_BOLD)
                self.put(yb + j, lx + 2, l[: lw - 4], self.lvl(lv))
            self.put(yb + len(extra), lx, "╰" + "─" * (lw - 2) + "╯", self.cp(6) | curses.A_BOLD)
            rx, ry = (lx + lw + 3, 3) if two else (lx, yb + len(extra) + 2)
            rw = min(w - rx - 3, 70) if two else lw
            hrs = lambda x: "%dh %02dm" % (int(x), int(x * 60) % 60) if x < 72 else "%.1f days" % (x / 24)
            res = [("Everything together draws %.0f W  (%.1f A from the battery)" % (r["load_w"], r["amps"]), 0),
                   ("   radio %.0f W · laptop %.0f W · other %.0f W" % (r["radio_w"], p["laptop"], p["other"]), 3),
                   ("Usable energy in the battery: %.0f Wh" % r["store_wh"], 0),
                   ("", 0),
                   ("WITHOUT SOLAR:  runs about %s" % hrs(r["runtime"]), 1),
                   ("", 0),
                   ("Solar makes about %.0f Wh a day; you use %.0f Wh a day" % (r["sun_wh"], r["day_use"]), 0)]
            if p["solar"] <= 0:
                res.append(("WITH SOLAR:  no panel entered", 3))
            elif r["net"] >= 0:
                res.append(("WITH SOLAR:  keeps up - runs indefinitely in good sun", 1))
                cloudy = r["sun_wh"] * 0.25 - r["day_use"]
                res.append(("   On a cloudy day it would last about %s" % hrs(r["store_wh"] / (-cloudy / 24.0))
                            if cloudy < 0 else "   Even a cloudy day would keep up", 3))
            else:
                res.append(("WITH SOLAR:  about %s" % hrs(24.0 * r["store_wh"] / -r["net"]), 1))
            ok = r["fd_have"] >= r["fd_need"]
            left = max(0.0, min(1.0, (r["fd_have"] - r["fd_need"]) / r["store_wh"])) if r["store_wh"] else 0
            res += [("", 0), ("FIELD DAY (24 hours):  %s" % ("YOU'LL MAKE IT" if ok else "NOT ENOUGH"), 1 if ok else 2),
                    ("   need %.0f Wh, have %.0f Wh (battery + one day of sun)" % (r["fd_need"], r["fd_have"]), 0),
                    ("   battery at the end: %s %d%%" % (bar(left, 12), left * 100), 0 if ok else 2)]
            if not ok:
                short = r["fd_need"] - r["fd_have"]
                res.append(("   short %.0f Wh - about %.0f Ah more battery or %.0f W more solar" %
                            (short, short / (r["volts"] * r["usable"]), short / max(0.1, p["sun"] * p["eff"] / 100.0)), 3))
            self.box(ry, rx, rw, "RESULTS", res, self.cp(7) | curses.A_BOLD)
            self.screen_footer("[↑↓] choose  [←→] change  [Enter] type a number  [V] charge from voltage  [L] laptop's live draw")
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if self.screen_nav(ch):
                break
            k, lab, d, step, lo, hi, fmt, unit = PLAN_FIELDS[sel]
            if ch == curses.KEY_UP:
                sel = (sel - 1) % len(PLAN_FIELDS)
            elif ch == curses.KEY_DOWN:
                sel = (sel + 1) % len(PLAN_FIELDS)
            elif ch in (curses.KEY_LEFT, curses.KEY_RIGHT):
                v = p[k] + (step if ch == curses.KEY_RIGHT else -step)
                if k == "batt":
                    v = v % len(BATT_TYPES)
                p[k] = round(max(lo, min(hi, v)), 2)
            elif ch in (10, 13, curses.KEY_ENTER) and k != "batt":
                v = self._prompt("%s (%s)" % (lab.upper(), unit), fmt % p[k], 8, "0123456789.")
                try:
                    p[k] = max(lo, min(hi, float(v)))
                except (TypeError, ValueError):
                    pass
            elif ch in (ord("l"), ord("L")) and lwatt:
                p["laptop"] = round(lwatt)
            elif ch in (ord("v"), ord("V")):
                self.charge_check(p, r["load_w"])
            save_settings(power_plan=p)


# ---------- SDR band scanner (rtl_power sweeps, shown as a spectrum + waterfall) ----------
SCAN_PRESETS = [("2 m ham", 144.0, 148.0, 10.0), ("70 cm ham (440-450)", 440.0, 450.0, 12.5), ("1.25 m ham", 222.0, 225.0, 10.0),
                ("NOAA weather radio", 162.35, 162.6, 2.5), ("FRS / GMRS", 462.5, 467.8, 12.5), ("MURS", 151.8, 154.6, 10.0),
                ("Marine VHF", 156.0, 162.1, 12.5), ("Aircraft band", 118.0, 137.0, 25.0)]
# HF bands (added to the end so saved band choices keep working). The NESDR Mini 2+ tunes down to about 24 MHz on its
# own, so 10 m, 12 m, CB and 6 m work as-is; the lower bands need an HF adapter (press H in the scanner).
SCAN_PRESETS += [("10 m ham (HF)", 28.0, 29.7, 1.0), ("12 m ham (HF)", 24.89, 24.99, 0.5), ("CB radio (HF)", 26.96, 27.41, 5.0),
                 ("6 m ham", 50.0, 54.0, 5.0), ("15 m ham (HF)", 21.0, 21.45, 1.0), ("17 m ham (HF)", 18.068, 18.168, 0.5),
                 ("20 m ham (HF)", 14.0, 14.35, 1.0), ("30 m ham (HF)", 10.1, 10.15, 0.5), ("40 m ham (HF)", 7.0, 7.3, 1.0),
                 ("60 m ham (HF)", 5.33, 5.41, 0.5), ("80 m ham (HF)", 3.5, 4.0, 1.0), ("160 m ham (HF)", 1.8, 2.0, 1.0),
                 ("Shortwave broadcast 31 m", 9.4, 9.9, 5.0)]
SCAN_PRESETS += [("AM broadcast (HF adapter)", 0.53, 1.71, 10.0 / 1000), ("FM broadcast", 88.0, 108.0, 200.0 / 1000)]
HF_NATIVE_MIN = 24.0                                     # lowest MHz the SDR's own tuner reaches
HF_ADAPTERS = [("none", "no HF adapter (10 m, 12 m, CB, 6 m only)"),
               ("upconv", "upconverter like the Ham It Up (+125 MHz)"),
               ("v4", "RTL-SDR Blog V4 (HF built in)")]
HF_LABELS = [(2.5, "WWV time"), (5.0, "WWV time"), (10.0, "WWV time"), (15.0, "WWV time"), (20.0, "WWV time"),
             (29.6, "10 m FM simplex calling"), (27.065, "CB ch 9 emergency"), (27.185, "CB ch 19 truckers"),
             (27.025, "CB ch 6"), (5.3305, "60 m ch 1"), (5.3465, "60 m ch 2"), (5.3570, "60 m ch 3"), (5.3715, "60 m ch 4"),
             (5.4035, "60 m ch 5"), (7.2, "40 m SSB"), (3.9, "80 m SSB")]


def hf_adapter():
    a = settings().get("hf_adapter", "none")
    return a if a in [k for k, _ in HF_ADAPTERS] else "none"


def hf_offset(mhz):
    """MHz to add when tuning the SDR (an upconverter shifts HF up by 125 MHz)."""
    return 125.0 if hf_adapter() == "upconv" and mhz < 60.0 else 0.0


def hf_blocked(mhz):
    """A reason the SDR can't reach this frequency, or ''."""
    if mhz < HF_NATIVE_MIN and hf_adapter() == "none":
        return ("%.3f MHz needs an HF adapter - your SDR only tunes down to about 24 MHz. 10 m, 12 m, CB and 6 m work "
                "without one. Have an upconverter or RTL-SDR Blog V4? Press H." % mhz)
    return ""


SCAN_CSV = HOME + "/.cache/gobag-scan.csv"
WF_CHARS = " .:-=+*#%@"
NOAA_CH = [(162.400, "NOAA WX2"), (162.425, "NOAA WX4"), (162.450, "NOAA WX5"), (162.475, "NOAA WX3"), (162.500, "NOAA WX6"),
           (162.525, "NOAA WX7"), (162.550, "NOAA WX1")]


def scan_labels():
    labs = SPOTS + HF_LABELS + NOAA_CH + family_freqs() + [(462.5625 + 0.025 * i, "FRS/GMRS %d" % (i + 1)) for i in range(7)]
    try:
        labs += repeater_labels()                         # from your RepeaterBook export
    except Exception:
        pass
    for l in read_lines(GB + "/repeaters.txt"):          # your own list, e.g. "147.060 +0.6 PL100  Local repeater"
        m = re.match(r"^\s*(\d{2,4}\.\d+)\s+(.*)$", l)
        if m and not l.lstrip().startswith("#"):
            try:
                labs.append((float(m.group(1)), m.group(2).strip()[:30]))
            except ValueError:
                pass
    return labs


def _die_with_parent():
    """Child-process setup: if Go Bag Command goes away for any reason, rtl_power stops too (so the SDR is freed)."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGTERM)    # PR_SET_PDEATHSIG
    except Exception:
        pass


class Scanner:
    def __init__(self):
        self.proc, self.rows, self.lock = None, [], threading.Lock()
        self.activity, self.err, self.preset, self.sweeps = {}, "", None, 0
        self.labels = scan_labels()
        self._stop = threading.Event()

    def start(self, preset, gain):
        self.stop()
        name, lo, hi, step = preset
        self.preset, self.err, self.sweeps = preset, "", 0
        off = hf_offset(lo)
        self.offset = off * 1e6                           # rtl_power reports the shifted frequencies; take it back off
        with self.lock:
            self.rows, self.activity = [], {}
        os.makedirs(os.path.dirname(SCAN_CSV), exist_ok=True)
        quiet(["pkill", "-u", str(os.getuid()), "-f", "rtl_power .*gobag-scan"])      # a leftover scan holding the SDR
        time.sleep(0.3)
        open(SCAN_CSV, "w").close()
        self._errf = open(SCAN_CSV + ".err", "w")
        try:
            self.proc = subprocess.Popen(["rtl_power", "-f", "%dk:%dk:%gk" % ((lo + off) * 1000, (hi + off) * 1000, step), "-i", "1", "-g", "%g" % gain,
                                          SCAN_CSV], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self._errf,
                                         start_new_session=True, preexec_fn=_die_with_parent)
        except OSError as ex:
            self.err = "Could not start rtl_power: %s" % ex
            return
        self._stop = threading.Event()
        threading.Thread(target=self._follow, args=(self._stop, self.proc), daemon=True).start()

    def stop(self):
        self._stop.set()
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGTERM)
                p.wait(timeout=3)
            except Exception:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except Exception:
                    pass

    def running(self):
        return bool(self.proc and self.proc.poll() is None)

    def _follow(self, stop, proc):
        cur_key, cur = None, {}
        f = open(SCAN_CSV)
        part = ""
        while not stop.is_set():
            chunk = f.readline()
            if not chunk:
                if proc.poll() is not None:
                    tail = [l.strip() for l in read_lines(SCAN_CSV + ".err", 400) if l.strip()]
                    bad = [l for l in tail if re.search(r"no supported|failed|error|usb_claim|not found", l, re.I)]
                    self.err = "rtl_power stopped: " + ((bad or tail or ["no reason given"])[-1])[:90]
                    return
                stop.wait(0.2)
                continue
            part += chunk
            if not part.endswith("\n"):
                continue
            line, part = part.strip(), ""
            p = [x.strip() for x in line.split(",")]
            if len(p) < 7:
                continue
            try:
                key, lo, step = p[0] + p[1], float(p[2]) - getattr(self, "offset", 0.0), float(p[4])
                vals = [float(x) for x in p[6:]]
            except ValueError:
                continue
            if cur_key is not None and key != cur_key and cur:
                self._sweep(cur, stop)
                cur = {}
            cur_key = key
            for j, v in enumerate(vals):
                if v == v:                                # skip NaN
                    cur[lo + j * step] = v
        f.close()

    def _sweep(self, bins, stop):
        fs = sorted(bins)
        vals = [bins[x] for x in fs]
        floor = sorted(vals)[len(vals) // 2]
        now = time.time()
        with self.lock:
            if stop.is_set():                            # a sweep from before a band change - throw it away
                return
            self.rows.insert(0, (fs, vals, floor, now))
            del self.rows[200:]
            self.sweeps += 1
            # remember busy frequencies: each run of bins 8 dB+ over the noise is one signal, at its power-weighted middle
            step = (fs[1] - fs[0]) if len(fs) > 1 else 10e3
            i = 0
            while i < len(vals):
                if vals[i] - floor < 8:
                    i += 1
                    continue
                j = i
                while j + 1 < len(vals) and vals[j + 1] - floor >= 8 and fs[j + 1] - fs[j] <= step * 1.5:
                    j += 1
                wts = [10 ** ((vals[k] - floor) / 10.0) for k in range(i, j + 1)]
                mhz = sum(fs[k] * wt for k, wt in zip(range(i, j + 1), wts)) / sum(wts) / 1e6
                lv = max(vals[i:j + 1]) - floor
                tol = max(0.0125 if mhz > 60 else 0.002, step * 1.5 / 1e6)   # HF signals sit close together
                snap = min(((abs(lf - mhz), lf) for lf, _ in self.labels), default=(1, 0))
                mhz = snap[1] if snap[0] <= tol else (round(mhz * 200) / 200.0 if mhz > 60 else round(mhz * 1000) / 1000.0)
                k = next((x for x in self.activity if abs(x - mhz) <= tol), mhz)
                a = self.activity.setdefault(k, dict(n=0, peak=0, last=0))
                a["n"] += 1
                a["peak"] = max(a["peak"], lv)
                a["last"] = now
                i = j + 1


_COLS = {}


def sweep_cols(row, lo, hi, gw):
    """Squeeze one sweep into gw screen columns (strongest signal in each), as dB above the noise. Cached."""
    key = (row[3], lo, hi, gw)
    if key not in _COLS:
        import bisect
        fs, vals, floor, _ = row
        out = []
        for c in range(gw):
            a = bisect.bisect_left(fs, (lo + (hi - lo) * c / gw) * 1e6)
            b = bisect.bisect_left(fs, (lo + (hi - lo) * (c + 1) / gw) * 1e6)
            out.append(max(vals[a:b]) - floor if b > a else (vals[min(a, len(vals) - 1)] - floor if vals else 0))
        if len(_COLS) > 600:
            _COLS.clear()
        _COLS[key] = out
    return _COLS[key]


SQUELCH = [0, 50, 100, 200, 400]
SQUELCH_INFO = {0: ("OFF", "always open: you hear static between transmissions"),
                50: ("LIGHT", "opens on weak signals, a little static may leak through"),
                100: ("MEDIUM", "a good place to start"),
                200: ("TIGHT", "only clear signals open it"),
                400: ("VERY TIGHT", "only strong signals open it")}


def sdr_users(skip=()):
    """Programs using the SDR right now (a fresh look, leaving out our own processes)."""
    r = quiet(["ps", "-eo", "pid=,args="], timeout=3)
    out = []
    for l in (r.stdout.splitlines() if r else []):
        pid, _, args = l.strip().partition(" ")
        toks = args.split()
        if not toks or not pid.isdigit() or int(pid) in skip or int(pid) == os.getpid():
            continue
        name = os.path.basename(toks[0])
        if SDR_PROGS.match(name) and name not in out:
            out.append(name)
    return out


def is_digirig(name):
    return bool(re.search(r"c-media|cm108|cm119|usb_audio_device", name or "", re.I))


def sink_label(name):
    n = (name or "").lower()
    if is_digirig(name):
        return "Digirig (into the radio!)"
    if "hdmi" in n:
        return "HDMI"
    if "bluez" in n:
        return "Bluetooth"
    if "usb" in n:
        return "USB audio"
    if "pci" in n or "analog" in n or "speaker" in n:
        return "laptop speakers"
    return (name or "default")[:24]


def audio_outputs():
    """Sound outputs (PulseAudio / PipeWire) -> ([names], default name)."""
    if not shutil.which("pactl"):
        return [], None
    r = quiet(["pactl", "list", "short", "sinks"], timeout=3)
    names = [l.split("\t")[1] for l in (r.stdout.splitlines() if r else []) if l.count("\t") >= 1]
    d = quiet(["pactl", "get-default-sink"], timeout=3)
    default = d.stdout.strip() if d and d.returncode == 0 else ""
    if not default:
        i = quiet(["pactl", "info"], timeout=3)
        m = re.search(r"Default Sink:\s*(\S+)", i.stdout if i else "")
        default = m.group(1) if m else ""
    return names, default or None


def pick_output(saved=None):
    """Your chosen output if it's still there; otherwise the default - unless that's the Digirig, which would send
    the sound into the radio's mic jack instead of the speakers."""
    names, default = audio_outputs()
    if saved in names:
        return saved
    if default and not is_digirig(default):
        return default
    return next((n for n in names if not is_digirig(n)), default)


def output_state(name):
    """(muted, volume %) of an output."""
    if not name or not shutil.which("pactl"):
        return False, None
    m = quiet(["pactl", "get-sink-mute", name], timeout=2)
    v = quiet(["pactl", "get-sink-volume", name], timeout=2)
    pm = re.search(r"(\d+)%", v.stdout if v else "")
    return bool(m and "yes" in m.stdout.lower()), (int(pm.group(1)) if pm else None)


# How wide a slice of the band to listen to. rtl_fm's sample rate is the channel width.
# (key, label, rtl_fm sample rate = sound rate)
LISTEN_WIDTHS = [("narrow", "NARROW 12.5k", 12000), ("normal", "NORMAL 25k", 24000), ("wide", "WIDE 50k", 48000),
                 ("wbfm", "BROADCAST FM", 32000)]


def width_info(key):
    return next((w for w in LISTEN_WIDTHS if w[0] == key), LISTEN_WIDTHS[1])


# The width each kind of signal needs (AUTO). rtl_fm's rate is the filter width, and it should cover the signal's
# deviation + audio (Carson's rule) without taking in the next channel. First match wins.
# (low MHz, high MHz, width key, what it is, why)
LISTEN_AUTO = [
    (0.53, 1.71, "narrow", "AM broadcast", "AM, 10 kHz channels"),
    (88.0, 108.0, "wbfm", "FM broadcast", "wide FM, 200 kHz channels"),
    (118.0, 137.0, "narrow", "Aircraft", "AM, 25 kHz channels, voice only needs about 6 kHz"),
    (151.80, 151.96, "narrow", "MURS 1-3", "narrow FM, 11.25 kHz"),
    (154.55, 154.62, "normal", "MURS 4-5", "FM up to 20 kHz"),
    (156.0, 162.03, "normal", "Marine VHF", "FM, plus or minus 5 kHz, 25 kHz channels"),
    (162.39, 162.56, "normal", "NOAA Weather Radio", "FM, plus or minus 4 kHz; 25 kHz apart"),
    (144.0, 148.0, "normal", "2 m ham", "FM, plus or minus 5 kHz (some narrow)"),
    (219.0, 225.0, "normal", "1.25 m ham", "FM, plus or minus 5 kHz"),
    (420.0, 450.0, "normal", "70 cm ham", "FM, plus or minus 5 kHz (some narrow)"),
    (462.54, 462.74, "normal", "FRS / GMRS 1-7, 15-22", "FRS is 12.5 kHz, GMRS up to 20 kHz"),
    (467.55, 467.73, "narrow", "FRS / GMRS 8-14", "12.5 kHz narrow FM"),   # 467.xx50/xx75 GMRS repeater inputs are 20 kHz: see below
    (26.9, 27.5, "narrow", "CB radio", "AM, 10 kHz channels"),
    (29.5, 29.7, "normal", "10 m FM", "FM, plus or minus 5 kHz, 20 kHz channels"),
    (50.5, 54.0, "normal", "6 m FM", "FM, plus or minus 5 kHz, 20 kHz channels"),
    (0.0, 54.0, "narrow", "HF / 6 m", "SSB, AM and CW are all narrow (about 3 kHz for voice)"),
]


def band_summary(lo, hi, step):
    """What the listener will use across a band, worked out from the same rules the listener uses: (modes, widths)."""
    n = 400
    seen = []
    for i in range(n + 1):
        f = lo + (hi - lo) * i / n
        m = listen_mode(f)
        w = listen_auto(f)[0]
        if m in ("usb", "lsb", "am") and w in ("normal", "wide", "wbfm"):
            w = "narrow"
        if (m, w) not in seen:
            seen.append((m, w))
    modes = []
    for m, _ in seen:
        t = {"fm": "FM", "am": "AM", "usb": "USB", "lsb": "LSB"}[m]
        if t not in modes:
            modes.append(t)
    wids = []
    for m, w in seen:
        t = width_info(w)[1].split()[0] if w != "wbfm" else "BROADCAST FM"
        t += (" 6k" if m in ("usb", "lsb") else {"narrow": " 12k", "normal": " 24k", "wide": " 48k"}.get(w, ""))
        if t not in wids:
            wids.append(t)
    return " / ".join(modes), " / ".join(wids)


def listen_auto(mhz):
    """(width key, name, reason) the signal on this frequency normally needs."""
    if 467.54 <= mhz <= 467.73 and abs(((mhz - 467.5625) / 0.025) - round((mhz - 467.5625) / 0.025)) > 0.1:
        return "normal", "GMRS repeater input", "GMRS repeater inputs are 20 kHz wide"   # 467.550, .575 ... (not channels 8-14)
    for lo, hi, key, nm, why in LISTEN_AUTO:
        if lo <= mhz <= hi:
            return key, nm, why
    return "normal", "", "most two-way radio"


class Listener:
    """Plays one frequency: rtl_fm (FM or AM) -> this program (to measure the audio level) -> the speakers."""

    def __init__(self):
        self.rtl = self.play = None
        self.freq, self.mode, self.err, self.sink, self.width = None, "fm", "", None, "normal"
        self.level, self.level_t, self.bytes, self.t0, self.player_dead = 0.0, 0, 0, 0, False
        self.auto = True

    def start(self, mhz, mode, gain, squelch, sink=None, width=None):
        self.stop()
        width = width or settings().get("listen_width", "auto")
        self.auto = width == "auto"                       # AUTO: pick the width for this band
        if self.auto:
            width = listen_auto(mhz)[0]
            if mode in ("usb", "lsb", "am") and width in ("normal", "wide", "wbfm"):
                width = "narrow"                          # AM and sideband never need an FM-sized slice
        if width == "wbfm" and mode != "fm":
            width = "wide"                                # broadcast FM only makes sense in FM
        self.freq, self.mode, self.err, self.sink, self.width = mhz, mode, "", sink, width
        rate = width_info(width)[2]
        if mode in ("usb", "lsb"):                        # sideband voice is only ~3 kHz wide
            width = "normal" if width == "wbfm" else width
            self.width = width
            rate = {"narrow": 6000, "normal": 12000, "wide": 24000}[width]
        self.level, self.level_t, self.bytes, self.player_dead = 0.0, 0, 0, False
        if not shutil.which("rtl_fm"):
            self.err = "rtl_fm isn't installed (it comes with rtl-sdr)"
            return False
        env = dict(os.environ)
        if sink and shutil.which("paplay"):
            player = ["paplay", "--raw", "--rate=%d" % rate, "--channels=1", "--format=s16le", "--device=" + sink]
        elif shutil.which("aplay"):
            player = ["aplay", "-q", "-r", str(rate), "-f", "S16_LE", "-t", "raw", "-c", "1", "-"]
            if sink:
                env["PULSE_SINK"] = sink                  # the ALSA-to-Pulse bridge follows this
        elif shutil.which("paplay"):
            player = ["paplay", "--raw", "--rate=%d" % rate, "--channels=1", "--format=s16le"]
        else:
            self.err = "No sound player found (aplay or paplay)"
            return False
        errp = SCAN_CSV + ".listen.err"
        if width == "wbfm":                               # wbfm = 170 kHz wide, de-emphasis on, 32 kHz sound
            demod = ["-M", "wbfm", "-r", str(rate)]
        else:
            demod = ["-M", mode, "-s", str(rate)]
        why = hf_blocked(mhz)
        if why:
            self.err = why
            return False
        cmd = ["rtl_fm", "-f", "%d" % round((mhz + hf_offset(mhz)) * 1e6)] + demod      # in Hz, so 100 Hz fine tuning counts + ["-g", "%g" % gain, "-l", str(squelch), "-"]
        for attempt in range(4):                          # right after a scan the SDR can take a moment to let go
            with open(errp, "w") as ef:
                try:
                    self.rtl = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=ef,
                                                start_new_session=True, preexec_fn=_die_with_parent)
                except OSError as ex:
                    self.err = "Could not start rtl_fm: %s" % ex
                    return False
            end = time.time() + 2.5
            while time.time() < end and self.rtl.poll() is None:
                if re.search(r"Output at|Sampling at|Tuned to", "\n".join(read_lines(errp, 50))):
                    break
                time.sleep(0.1)
            if self.rtl.poll() is None:
                break
            txt = "\n".join(read_lines(errp, 200))
            if re.search(r"usb_claim_interface|resource busy|Failed to open", txt, re.I) and attempt < 3:
                time.sleep(1.0)
                continue
            self.err = "rtl_fm stopped: " + (([l for l in txt.splitlines() if l.strip()] or ["no reason given"])[-1])[:80]
            self.rtl = None
            return False
        try:
            self.play = subprocess.Popen(player, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=open(errp + ".play", "w"),
                                         bufsize=0, env=env, start_new_session=True, preexec_fn=_die_with_parent)
        except OSError as ex:
            self.err = "Could not start the sound player: %s" % ex
            self.stop()
            return False
        self.t0 = time.time()
        threading.Thread(target=self._relay, args=(self.rtl, self.play), daemon=True).start()
        return True

    def _relay(self, rtl, play):
        import array
        fd = rtl.stdout.fileno()
        while True:
            try:
                d = os.read(fd, 4410)
            except OSError:
                break
            if not d:
                break
            self.bytes += len(d)
            a = array.array("h")
            a.frombytes(d[: len(d) & ~1])
            if a:
                smp = a[::6]
                rms = (sum(x * x for x in smp) / float(len(smp))) ** 0.5
                self.level = max(rms, self.level * 0.85)
                self.level_t = time.time()
            try:
                play.stdin.write(d)
            except (BrokenPipeError, OSError, ValueError):
                if play is self.play:
                    self.player_dead = True
                break

    def meter(self):
        """Audio level 0..1 (log scale), dropping to 0 when nothing is coming in (squelch closed)."""
        if time.time() - self.level_t > 0.6 or self.level < 1:
            return 0.0
        return max(0.0, min(1.0, (20 * math.log10(self.level / 32767.0) + 60) / 60.0))

    def running(self):
        return bool(self.rtl and self.rtl.poll() is None)

    def problem(self):
        if self.player_dead and not self.err:
            tail = [l.strip() for l in read_lines(SCAN_CSV + ".listen.err.play", 50) if l.strip()]
            self.err = "The sound player stopped" + (": " + tail[-1][:70] if tail else "")
        if self.rtl and self.rtl.poll() is not None and not self.err:
            tail = [l.strip() for l in read_lines(SCAN_CSV + ".listen.err", 200) if l.strip()]
            bad = [l for l in tail if re.search(r"no supported|failed|error|usb_claim|not found", l, re.I)]
            self.err = "rtl_fm stopped: " + ((bad or tail or ["no reason given"])[-1])[:80]
        return self.err

    def stop(self):
        for p in (self.rtl, self.play):
            if p and p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGTERM)
                    p.wait(timeout=2)
                except Exception:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except Exception:
                        pass
        self.rtl = self.play = None


def listen_mode(mhz):
    """The usual way stations talk on this frequency."""
    if 108.0 < mhz <= 137.0 or 26.96 <= mhz <= 27.41 or any(abs(mhz - f) < 0.003 for f in (2.5, 5.0, 10.0, 15.0, 20.0)) \
            or 9.4 <= mhz <= 9.9 or mhz < 1.8:
        return "am"                                       # aircraft, CB, WWV time signals, shortwave broadcast
    if 144.0 <= mhz < 144.275 or 222.0 <= mhz < 222.15:
        return "usb"                                      # 2 m and 1.25 m weak-signal (SSB / CW) segments
    if 5.33 <= mhz <= 5.41:
        return "usb"                                      # 60 m channels are USB
    if mhz < 10.0:
        return "lsb"                                      # ham voice below 10 MHz is lower sideband
    if mhz < 29.5 or 50.0 <= mhz < 50.5:
        return "usb"                                      # 20 m-10 m and the bottom of 6 m: upper sideband
    return "fm"


class ScanScreens:
    def pick_popup(self, title, rows, cur, note="", footer="[↑↓] pick  [Enter] choose"):
        """A small centred list. rows = [(label, detail)]. Returns the chosen row number, or None (Esc)."""
        scr = self.scr
        sel = cur if 0 <= cur < len(rows) else 0
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            bw = min(w - 4, 78)
            bh = len(rows) + 2
            x0, y0 = max(1, (w - bw) // 2), 3
            self.box_top(bw, title, self.cp(6) | curses.A_BOLD, y0, x0)
            for i in range(bh - 1):
                self.put(y0 + 1 + i, x0, "│", self.cp(6) | curses.A_BOLD)
                self.put(y0 + 1 + i, x0 + bw - 1, "│", self.cp(6) | curses.A_BOLD)
            self.put(y0 + bh, x0, "╰" + "─" * (bw - 2) + "╯", self.cp(6) | curses.A_BOLD)
            for i, (lab, det) in enumerate(rows):
                line = "%s%-12s %s" % ("► " if i == sel else ("● " if i == cur else "  "), lab, det)
                self.put(y0 + 1 + i, x0 + 2, line[: bw - 4],
                         (self.cp(9) | curses.A_BOLD | curses.A_REVERSE) if i == sel else (self.cp(11) | curses.A_BOLD if i == cur else self.cp(11)))
            if note:
                self.put(y0 + bh + 1, x0 + 2, note[: bw - 4], self.cp(10))
            f_ = footer + "  [Esc] cancel"
            self.put(h - 2, max(1, (w - len(f_)) // 2), f_[: w - 2], self.cp(10) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if ch in (27, ord("q"), ord("Q")):
                return None
            if ch in (10, 13, curses.KEY_ENTER):
                return sel
            if ch == curses.KEY_UP:
                sel = (sel - 1) % len(rows)
            elif ch == curses.KEY_DOWN:
                sel = (sel + 1) % len(rows)

    def scan_band_picker(self, cur):
        """A list of every band with the mode and width it listens with. Returns the chosen band number, or None."""
        scr = self.scr
        sel = cur
        top = 0
        rows = [(nm, lo, hi) + band_summary(lo, hi, st) for nm, lo, hi, st in SCAN_PRESETS]
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            bw = min(w - 4, 100)
            bh = max(5, min(h - 7, len(rows) + 3))
            vis = bh - 3
            if sel < top:
                top = sel
            if sel >= top + vis:
                top = sel - vis + 1
            x0 = max(1, (w - bw) // 2)
            y0 = 2
            self.box_top(bw, "PICK A BAND", self.cp(6) | curses.A_BOLD, y0, x0)
            for i in range(bh - 1):
                self.put(y0 + 1 + i, x0, "│", self.cp(6) | curses.A_BOLD)
                self.put(y0 + 1 + i, x0 + bw - 1, "│", self.cp(6) | curses.A_BOLD)
            self.put(y0 + bh, x0, "╰" + "─" * (bw - 2) + "╯", self.cp(6) | curses.A_BOLD)
            self.put(y0 + 1, x0 + 2, ("  %-27s %-17s %-19s %s" % ("BAND", "RANGE (MHz)", "MODE", "WIDTH"))[: bw - 4], self.cp(9) | curses.A_BOLD)
            for k in range(vis):
                i = top + k
                if i >= len(rows):
                    break
                nm, lo, hi, md, wd = rows[i]
                rng = "%g-%g" % (lo, hi)
                line = "%s%-27s %-17s %-19s %s" % ("► " if i == sel else ("● " if i == cur else "  "), nm[:27], rng, md[:19], wd)
                self.put(y0 + 2 + k, x0 + 2, line[: bw - 4], (self.cp(9) | curses.A_BOLD | curses.A_REVERSE) if i == sel else (self.cp(11) | curses.A_BOLD if i == cur else self.cp(11)))
            note = "Picking a band sets its mode and width automatically.  ● = current band"
            if len(rows) > vis:
                note = "%d-%d of %d   " % (top + 1, min(len(rows), top + vis), len(rows)) + note
            self.put(y0 + bh + 1, x0 + 2, note[: bw - 4], self.cp(10))
            f_ = "[↑↓ PgUp PgDn] pick  [Enter] go to this band  [Esc/B] cancel"
            self.put(h - 2, max(1, (w - len(f_)) // 2), f_[: w - 2], self.cp(10) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if ch in (27, ord("b"), ord("B"), ord("q"), ord("Q")):
                return None
            if ch in (10, 13, curses.KEY_ENTER):
                return sel
            if ch == curses.KEY_UP:
                sel = (sel - 1) % len(rows)
            elif ch == curses.KEY_DOWN:
                sel = (sel + 1) % len(rows)
            elif ch == curses.KEY_PPAGE:
                sel = max(0, sel - vis)
            elif ch == curses.KEY_NPAGE:
                sel = min(len(rows) - 1, sel + vis)
            elif ch == curses.KEY_HOME:
                sel = 0
            elif ch == curses.KEY_END:
                sel = len(rows) - 1

    def scan_screen(self):
        scr = self.scr
        sc, ls = Scanner(), Listener()
        pi = settings().get("scan_preset", 0) % len(SCAN_PRESETS)
        gain = settings().get("scan_gain", 40.0)
        sq = settings().get("listen_squelch", 0)
        labels = scan_labels()
        paused, note = True, ""
        tune = None                                   # the frequency under the tuning cursor
        out = {"sink": pick_output(settings().get("listen_sink")), "t": 0, "state": (False, None)}
        lsel = -1                                     # highlighted row in the busy list
        geo = {}                                      # where things are on screen, for mouse clicks
        try:
            curses.mousemask(curses.ALL_MOUSE_EVENTS)
            curses.mouseinterval(0)
        except curses.error:
            pass

        def busy():
            return sdr_users({p.pid for p in (sc.proc, ls.rtl, ls.play) if p})

        def go():
            if not shutil.which("rtl_power"):
                return "rtl_power isn't installed (it comes with rtl-sdr: sudo apt install rtl-sdr)"
            b = busy()
            if b:
                return "The SDR is busy (%s)%s" % (", ".join(b), " - press O to turn the aircraft tracker off" if "readsb" in b else "")
            why = hf_blocked(SCAN_PRESETS[pi][1])
            if why:
                return why
            sc.start(SCAN_PRESETS[pi], gain)
            return ""

        def label_of(f_):
            return next((lb for lf, lb in labels if abs(lf - f_) <= 0.003), "")

        def listen(f_, exact=False, mode=None):
            nonlocal paused
            name, lo, hi, step = SCAN_PRESETS[pi]
            if not exact and not any(abs(lf - f_) < 1e-6 for lf, _ in labels):
                f_ = round(f_ * 1000 / step) * step / 1000.0
            ls.stop()
            b = busy()
            if b:
                return "The SDR is busy (%s) - turn that off first" % ", ".join(b)
            if sc.running():
                sc.stop()
                time.sleep(0.4)
            paused = True
            ok = ls.start(f_, mode or listen_mode(f_), gain, sq, out["sink"])
            return "" if ok else ls.err

        def stop_listening():
            nonlocal paused
            ls.stop()
            time.sleep(0.3)
            r = go()
            paused = bool(r)
            return r or "Back to scanning"

        def nearest_busy(f_, tol):
            with sc.lock:
                cand = [(abs(k - f_), k) for k in sc.activity]
            cand = [c for c in cand if c[0] <= tol]
            return min(cand)[1] if cand else None

        time.sleep(0.1)
        note = go()
        paused = bool(note)
        try:
            while True:
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                name, lo, hi, step = SCAN_PRESETS[pi]
                if tune is None or not (lo <= tune <= hi):
                    tune = round((lo + hi) / 2 * 1000 / step) * step / 1000.0
                t = " SDR RECEIVER · %s  %.3f-%.3f MHz " % (name, lo, hi)
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                listening = ls.running()
                if ls.rtl and (not listening or ls.player_dead) and ls.problem():
                    problem = ls.err
                    ls.stop()
                    listening = False
                    note = problem
                if listening:
                    wl = width_info(ls.width)[1] if ls.mode not in ("usb", "lsb") else width_info(ls.width)[1].split()[0]
                    if getattr(ls, "auto", False):
                        wl += " (auto)"
                    st = "♪ LISTENING  %.4f MHz  %s %s  %s · squelch %s" % (ls.freq, "" if ls.width == "wbfm" else ls.mode.upper(), wl,
                                                                          label_of(ls.freq), "off" if not sq else sq)
                else:
                    st = ("● scanning - %d sweeps · gain %g dB" % (sc.sweeps, gain) if sc.running()
                          else "paused" if paused else "starting...")
                    if sc.err:
                        st, paused = sc.err, True
                self.put(2, 3, st, (self.cp(25) | curses.A_BOLD | curses.A_REVERSE) if listening else
                         (self.cp(9) | curses.A_BOLD) if sc.running() else self.cp(17) | curses.A_BOLD)
                tl = "TUNE %.4f %s" % (tune, label_of(tune))
                self.put(2, max(3 + len(st) + 4, w - len(tl) - 4), tl, self.cp(9) | curses.A_BOLD)
                rw = 44 if w >= 130 else 0                   # busy list on the right
                gw = w - 6 - (rw + 2 if rw else 0)
                gx, gy, gh = 3, 4, 8
                with sc.lock:
                    rows = list(sc.rows)
                    act = dict(sc.activity)
                cols = sweep_cols(rows[0], lo, hi, gw) if rows else []
                tc = int((tune - lo) / (hi - lo) * gw)
                tc = max(0, min(gw - 1, tc))
                # spectrum: 8 rows of bars, 0-40 dB above the noise
                for r_ in range(gh):
                    line = []
                    for c in range(gw):
                        lv = max(0.0, cols[c] if c < len(cols) else 0) / 40.0 * gh * 8
                        fill = lv - (gh - 1 - r_) * 8
                        line.append("█" if fill >= 8 else " ▁▂▃▄▅▆▇"[int(fill)] if fill > 0 else " ")
                    lvl_att = self.cp(17) if r_ < 2 else self.cp(9) if r_ < 5 else self.cp(11)
                    self.put(gy + r_, gx, "".join(line), lvl_att | curses.A_BOLD)
                    if line[tc] == " ":
                        self.put(gy + r_, gx + tc, "┊", self.cp(25))
                self.put(gy - 1, gx + tc, "▼", self.cp(25) | curses.A_BOLD)
                self.put(gy + gh, gx, "─" * gw, self.cp(10))
                ticks = 5
                for k in range(ticks + 1):
                    fx = gx + int((gw - 1) * k / ticks)
                    lab = "%.3f" % (lo + (hi - lo) * k / ticks)
                    self.put(gy + gh + 1, min(max(gx, fx - len(lab) // 2), gx + gw - len(lab)), lab, self.cp(9) | curses.A_BOLD)
                    self.put(gy + gh, fx, "┼", self.cp(10))
                # waterfall: newest sweep on top
                wy = gy + gh + 3
                wh = h - wy - 4
                if listening:
                    if time.time() - out["t"] > 3:
                        out["t"] = time.time()
                        out["state"] = output_state(out["sink"])
                    muted, vol = out["state"]
                    mv = ls.meter()
                    bar_ = "█" * int(mv * 30) + "·" * (30 - int(mv * 30))
                    self.put(wy - 1, gx, "AUDIO ", self.cp(9) | curses.A_BOLD)
                    self.put(wy - 1, gx + 6, bar_, (self.cp(25) | curses.A_BOLD) if mv > 0 else self.cp(10))
                    dest = "  sound → %s%s" % (sink_label(out["sink"]) if out["sink"] else "default output",
                                               " (MUTED)" if muted else " %d%%" % vol if vol is not None else "")
                    self.put(wy - 1, gx + 37, dest + "   [A] change", (self.cp(17) | curses.A_BOLD) if muted or (vol == 0) or
                             is_digirig(out["sink"]) else self.cp(11))
                    warn = ""
                    if muted or vol == 0:
                        warn = "Your sound is muted - turn the laptop volume up"
                    elif is_digirig(out["sink"]):
                        warn = "Sound is going to the Digirig (into the radio), not the speakers - press A to change it"
                    elif ls.bytes == 0 and not sq and time.time() - ls.t0 > 3:
                        warn = "No audio is coming from the SDR - is something else using it?"
                    msg_lines = ["The waterfall pauses while you listen -", "one SDR can scan or listen, not both at once.",
                                 "Press Enter to go back to scanning."]
                    for i, ml in enumerate(msg_lines):
                        self.put(wy + 2 + i, gx + max(0, (gw - len(ml)) // 2), ml, self.cp(10) | curses.A_BOLD)
                    if warn:
                        self.put(wy + 6, gx + max(0, (gw - len(warn)) // 2), warn, self.cp(17) | curses.A_BOLD)
                    rows = []
                else:
                    self.put(wy - 1, gx, "WATERFALL (newest on top)  " + "  ".join("%s=%s" % (WF_CHARS[i], lab) for i, lab in
                                                                                ((2, "weak"), (5, "medium"), (8, "strong"))), self.cp(10))
                for r_, row in enumerate(rows[:max(0, wh)]):
                    for c, lv in enumerate(sweep_cols(row, lo, hi, gw)):
                        k = max(0, min(len(WF_CHARS) - 1, int(lv / 4)))
                        if k:
                            at = self.cp(17) if k >= 7 else self.cp(9) if k >= 4 else self.cp(11)
                            self.put(wy + r_, gx + c, WF_CHARS[k], at | (curses.A_BOLD if k >= 4 else 0))
                geo.update(gx=gx, gw=gw, top=gy, bottom=wy + max(0, wh), lo=lo, hi=hi, list_rows=[], rx=None)
                items = []
                if rw:
                    rx = w - rw - 3
                    items = sorted(act.items(), key=lambda kv: (-kv[1]["n"], -kv[1]["peak"]))[:max(0, h - 9)]
                    since = lambda x: "now" if x < 60 else "%dm" % (x // 60) if x < 3600 else "%dh" % (x // 3600)
                    L = []
                    for i, (f_, a) in enumerate(items):
                        on = listening and abs(f_ - ls.freq) < 0.003
                        L.append(("%s%-8s %-13s %3dx %2.0fdB %3s" % ("♪" if on else " ", "%.3f" % f_, label_of(f_)[:13], a["n"], a["peak"],
                                                                 since(time.time() - a["last"])),
                                  1 if (i == lsel or on) else 0 if time.time() - a["last"] < 5 else 3))
                    self.box(gy, rx, rw, "BUSY - click one to listen", L or [("nothing heard above the noise yet", 3)],
                             self.cp(7) | curses.A_BOLD, height=max(1, h - gy - 5))
                    if 0 <= lsel < len(items):
                        self.put(gy + 1 + lsel, rx + 1, ("►" + L[lsel][0][1:])[: rw - 2], self.cp(13) | curses.A_BOLD)
                    geo.update(rx=rx, rw=rw, list_rows=[(gy + 1 + i, f_) for i, (f_, _) in enumerate(items)])
                msg = note or (self.msg if self.msg and time.time() - self.msg_t < 6 else "")
                if msg:
                    self.put(h - 3, max(2, (w - len(msg)) // 2), msg[: w - 4], self.cp(9) | curses.A_BOLD)
                if listening:
                    self.screen_footer("[Enter] back to scanning  [←→] tune  [,.] fine tune  [↑↓] busy list  [M] mode  [W] width  [Q] squelch  [A] sound")
                else:
                    self.screen_footer("[Enter] listen  [←→] tune  [↑↓] busy list  [B] band  [W] width  [Q] squelch  [+/-] gain  [H] HF adapter  [P] %s" %
                                       ("resume" if not sc.running() else "pause"))
                scr.refresh()
                ch = scr.getch()
                if ch == -1:
                    continue
                note = ""
                if ch in (ord("x"), ord("X")) or (ch == 27 and not self.tabscreen):
                    break
                if ch not in (ord("q"), ord("Q")) and ch != curses.KEY_MOUSE and self.screen_nav(ch):      # Q is squelch here
                    break
                if ch == curses.KEY_MOUSE:
                    try:
                        _, mx, my, _, bs = curses.getmouse()
                        my -= getattr(scr, "hh", 0)           # below an HRL header band
                    except curses.error:
                        continue
                    if not bs & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED | curses.BUTTON1_DOUBLE_CLICKED):
                        continue
                    hit = None
                    if geo.get("rx") is not None and geo["rx"] <= mx < geo["rx"] + geo["rw"]:
                        hit = next((f_ for yy, f_ in geo["list_rows"] if yy == my), None)
                        if hit is not None:
                            lsel = [f_ for _, f_ in geo["list_rows"]].index(hit)
                    elif geo["gx"] <= mx < geo["gx"] + geo["gw"] and geo["top"] - 1 <= my < geo["bottom"]:
                        f_ = geo["lo"] + (mx - geo["gx"] + 0.5) * (geo["hi"] - geo["lo"]) / geo["gw"]
                        col = (geo["hi"] - geo["lo"]) / geo["gw"]
                        hit = nearest_busy(f_, max(col * 1.5, 0.006)) or f_
                    if hit is not None:
                        tune = hit
                        note = listen(tune) or ""
                    continue
                if ch in (curses.KEY_LEFT, curses.KEY_RIGHT):
                    tune = round((tune + (step if ch == curses.KEY_RIGHT else -step) / 1000.0) * 1000 / step) * step / 1000.0
                    tune = max(lo, min(hi, tune))
                    if listening:
                        note = listen(tune, mode=ls.mode) or ""
                elif ch in (ord(","), ord("."), ord("<"), ord(">")):     # fine tune 100 Hz (for sideband voice)
                    base = ls.freq if listening else tune
                    tune = round((base + (0.0001 if ch in (ord("."), ord(">")) else -0.0001)) * 10000) / 10000.0
                    tune = max(lo, min(hi, tune))
                    if listening:
                        note = listen(tune, exact=True, mode=ls.mode) or ""
                elif ch in (curses.KEY_UP, curses.KEY_DOWN):
                    if items:
                        lsel = max(0, min(len(items) - 1, lsel + (1 if ch == curses.KEY_DOWN else -1)))
                        tune = items[lsel][0]
                        if listening:
                            note = listen(tune) or ""
                elif ch in (10, 13, curses.KEY_ENTER, ord("l"), ord("L")):
                    note = stop_listening() if listening else (listen(tune, exact=True) or "")
                elif ch in (ord("s"), ord("S")) and listening:
                    note = stop_listening()
                elif ch in (ord("q"), ord("Q")):
                    pk = self.pick_popup("SQUELCH", [SQUELCH_INFO[v] for v in SQUELCH],
                                         SQUELCH.index(sq) if sq in SQUELCH else 0,
                                         "Squelch mutes the static between transmissions. Raise it until the hiss just stops; too high cuts off weak stations.",
                                         "[↑↓] pick  [Enter] set squelch")
                    if pk is not None and SQUELCH[pk] != sq:
                        sq = SQUELCH[pk]
                        save_settings(listen_squelch=sq)
                        note = "Squelch %s" % SQUELCH_INFO[sq][0]
                        if listening:
                            note = listen(ls.freq) or note
                elif ch in (ord("w"), ord("W")):
                    keys = ["auto"] + [k for k, _, _ in LISTEN_WIDTHS]
                    cur = settings().get("listen_width", "auto")
                    nw = keys[(keys.index(cur) + 1) % len(keys)] if cur in keys else "auto"
                    save_settings(listen_width=nw)
                    if nw == "auto":
                        fk, fn, fw = listen_auto(ls.freq if listening else tune)
                        note = "Width: AUTO - picks the right one per band (here %s%s)" % (width_info(fk)[1], (" for " + fn) if fn else "")
                    else:
                        note = "Width: %s%s" % (width_info(nw)[1], {"narrow": " - for crowded ham / GMRS channels",
                                                                   "normal": " - most two-way radio and NOAA weather",
                                                                   "wide": " - signal sounds off-tune or chopped",
                                                                   "wbfm": " - regular FM music stations (88-108)"}[nw])
                    if listening:
                        ls.start(ls.freq, ls.mode, gain, sq, out["sink"], None if nw == "auto" else nw)
                        if ls.err:
                            note = ls.err
                elif ch in (ord("m"), ord("M")) and listening:
                    modes = ["fm", "am", "usb", "lsb"]
                    nm = modes[(modes.index(ls.mode) + 1) % 4] if ls.mode in modes else "fm"
                    if not ls.start(ls.freq, nm, gain, sq, out["sink"]):
                        note = ls.err
                    else:
                        note = "Mode: %s" % {"fm": "FM", "am": "AM", "usb": "USB (upper sideband - HF voice 10 MHz and up)",
                                             "lsb": "LSB (lower sideband - HF voice below 10 MHz)"}[nm]
                elif ch in (ord("h"), ord("H")):
                    keys = [k for k, _ in HF_ADAPTERS]
                    na = keys[(keys.index(hf_adapter()) + 1) % len(keys)]
                    save_settings(hf_adapter=na)
                    note = "HF adapter: " + dict(HF_ADAPTERS)[na]
                    if listening:
                        note = listen(ls.freq, exact=True, mode=ls.mode) or note
                    else:
                        sc.stop()
                        time.sleep(0.5)
                        note = go() or note
                        paused = not sc.running()
                elif ch in (ord("a"), ord("A")):
                    names, _ = audio_outputs()
                    if not names:
                        note = "Can't list sound outputs here (pactl is missing) - using the default output"
                    else:
                        cur = names.index(out["sink"]) if out["sink"] in names else -1
                        out["sink"] = names[(cur + 1) % len(names)]
                        out["state"], out["t"] = output_state(out["sink"]), time.time()
                        save_settings(listen_sink=out["sink"])
                        note = "Sound now goes to: " + sink_label(out["sink"])
                        if listening:
                            note = listen(ls.freq) or note
                elif ch in (curses.KEY_NPAGE, curses.KEY_PPAGE, ord("b"), ord("B")):
                    npi = pi
                    if ch in (ord("b"), ord("B")):
                        was = listening
                        npi = self.scan_band_picker(pi)
                        if npi is None or (npi == pi and not was):
                            continue
                    else:
                        npi = (pi + (-1 if ch == curses.KEY_PPAGE else 1)) % len(SCAN_PRESETS)
                    if listening:
                        ls.stop()
                    pi = npi
                    save_settings(scan_preset=pi, listen_width="auto")      # each band starts with its own mode and width
                    tune, lsel = None, -1
                    sc.stop()
                    time.sleep(0.5)
                    note = go()
                    paused = bool(note)
                    if paused and not note:
                        with sc.lock:
                            sc.rows, sc.activity = [], {}
                elif ch in (ord("+"), ord("="), ord("-")):
                    gain = max(0.0, min(49.6, gain + (4 if ch != ord("-") else -4)))
                    save_settings(scan_gain=gain)
                    if listening:
                        note = listen(ls.freq) or ""
                    elif sc.running():
                        sc.stop()
                        time.sleep(0.5)
                        note = go()
                elif ch in (ord("p"), ord("P")):
                    if listening:
                        ls.stop()
                    if sc.running():
                        sc.stop()
                        paused = True
                        note = "Paused - the SDR is free for other programs"
                    else:
                        note = go()
                        paused = bool(note)
                elif ch in (ord("o"), ord("O")):
                    if self.watch.adsb or "readsb" in self.watch.sdr:
                        self.toggle_adsb()
                        note = "Turning the aircraft tracker off - press P in a few seconds to start scanning"
        finally:
            ls.stop()
            sc.stop()
            try:
                curses.mousemask(0)
            except curses.error:
                pass


# ---------- world map (simplified coastlines, good to a degree or two - for a big-picture contact map) ----------
# Each shape is (lat, lon) points going around the coast. Longitudes past 180 continue east across the date line.
WORLD_LAND = {
    "North America": [
        (65.6, -168.1), (68.9, -166.2), (70.6, -160.0), (71.3, -156.8), (70.4, -148.0), (69.6, -141.0), (69.4, -132.9),
        (70.0, -128.0), (69.5, -120.0), (68.0, -114.0), (68.6, -105.0), (67.8, -98.0), (68.3, -94.0), (66.5, -87.0),
        (64.0, -88.5), (61.0, -94.3), (58.8, -94.2), (57.0, -92.5), (55.3, -85.0), (52.0, -80.5), (54.7, -79.7),
        (58.5, -78.0), (62.4, -77.5), (61.0, -71.5), (58.8, -69.0), (60.3, -64.5), (56.5, -61.5), (53.5, -56.0),
        (52.0, -55.7), (50.2, -59.5), (50.2, -66.5), (49.1, -64.4), (47.0, -65.0), (46.0, -64.0), (45.0, -61.0),
        (43.5, -65.7), (44.6, -67.0), (43.6, -70.2), (42.0, -70.0), (41.2, -72.0), (40.5, -74.0), (39.0, -74.8),
        (36.9, -76.0), (35.2, -75.5), (33.8, -78.0), (32.0, -80.9), (30.0, -81.3), (27.0, -80.1), (25.2, -80.4),
        (26.0, -81.8), (28.0, -82.8), (29.9, -84.5), (30.4, -86.5), (30.3, -89.0), (29.0, -89.4), (29.6, -92.0),
        (29.5, -94.8), (27.8, -97.4), (25.9, -97.2), (22.3, -97.8), (19.2, -96.1), (18.4, -94.5), (18.6, -91.8),
        (19.8, -90.6), (21.3, -90.0), (21.5, -87.0), (18.5, -87.8), (16.0, -88.6), (15.8, -86.0), (15.0, -83.2),
        (11.0, -83.7), (9.4, -79.9), (8.6, -77.4), (7.9, -77.6), (8.0, -78.5), (7.4, -80.4), (8.3, -82.9), (9.6, -84.6),
        (10.5, -85.8), (12.0, -86.9), (13.2, -88.0), (13.5, -89.5), (14.0, -91.5), (15.7, -94.0), (15.8, -96.5),
        (16.8, -99.9), (18.0, -102.5), (19.1, -104.3), (20.6, -105.3), (21.5, -105.2), (23.2, -106.4), (25.5, -108.9),
        (27.9, -110.9), (29.5, -112.4), (31.3, -113.5), (31.8, -114.8), (30.0, -114.6), (28.0, -112.9), (26.0, -111.3),
        (24.2, -110.3), (22.9, -109.9), (24.5, -112.0), (26.5, -113.5), (27.9, -114.9), (29.9, -115.8), (31.9, -116.7),
        (32.5, -117.1), (34.0, -118.5), (34.5, -120.5), (36.6, -121.9), (37.8, -122.5), (40.4, -124.4), (43.0, -124.5),
        (46.3, -124.0), (48.4, -124.7), (50.0, -127.5), (52.0, -128.5), (54.5, -130.5), (56.0, -133.5), (58.3, -136.5),
        (59.5, -139.8), (60.0, -145.0), (59.0, -151.8), (57.5, -154.5), (56.0, -158.5), (54.8, -163.5), (57.0, -158.0),
        (58.7, -157.0), (58.9, -161.9), (60.4, -165.4), (62.0, -165.0), (63.5, -162.0), (64.5, -165.0)],
    "Greenland": [(83.5, -35.0), (82.0, -21.0), (77.0, -18.5), (73.0, -21.5), (70.0, -22.5), (68.5, -29.0), (65.6, -37.5),
                  (61.0, -43.0), (60.0, -44.5), (61.0, -48.5), (64.0, -51.5), (68.0, -53.5), (70.0, -54.5), (72.5, -55.5),
                  (75.5, -58.5), (77.5, -70.0), (78.5, -72.5), (80.5, -67.0), (82.2, -56.0), (83.0, -45.0)],
    "Baffin Island": [(73.7, -80.5), (73.0, -72.0), (70.5, -67.5), (67.3, -63.5), (64.0, -64.7), (62.3, -66.5), (62.8, -70.5),
                      (64.5, -73.5), (66.0, -73.5), (68.5, -77.5), (70.0, -78.5), (71.4, -85.5), (73.2, -88.5), (73.8, -85.5)],
    "Victoria Island": [(73.5, -114.0), (71.0, -118.0), (69.0, -114.0), (68.5, -106.0), (69.5, -101.0), (72.0, -102.0), (73.5, -108.0)],
    "Ellesmere Island": [(83.0, -75.0), (82.0, -62.0), (79.0, -75.0), (76.5, -80.0), (76.5, -89.0), (79.0, -91.0), (81.0, -92.0), (82.5, -85.0)],
    "South America": [
        (12.4, -71.7), (11.0, -74.8), (9.4, -75.9), (8.6, -77.3), (7.0, -77.8), (4.0, -77.3), (1.3, -78.9), (-1.0, -80.4),
        (-2.5, -80.3), (-4.6, -81.3), (-6.0, -81.1), (-9.0, -78.6), (-12.0, -77.1), (-15.5, -75.2), (-18.4, -70.3),
        (-23.6, -70.4), (-30.0, -71.4), (-33.0, -71.6), (-37.0, -73.2), (-41.5, -73.8), (-46.5, -75.5), (-50.0, -75.3),
        (-53.0, -74.0), (-55.0, -68.5), (-55.9, -67.3), (-54.7, -65.0), (-52.3, -68.4), (-50.0, -68.5), (-48.0, -65.9),
        (-46.0, -67.5), (-42.5, -63.6), (-41.0, -65.0), (-39.0, -62.0), (-38.5, -58.5), (-36.3, -56.8), (-34.9, -56.2),
        (-34.0, -53.5), (-32.0, -52.1), (-30.0, -50.3), (-28.5, -48.8), (-25.5, -48.4), (-23.0, -43.2), (-22.0, -41.0),
        (-20.0, -40.1), (-17.5, -39.2), (-13.0, -38.5), (-10.0, -36.0), (-8.0, -34.9), (-5.2, -35.5), (-3.0, -39.5),
        (-2.5, -44.0), (-0.8, -48.5), (0.0, -50.0), (2.0, -50.5), (4.5, -51.7), (5.8, -55.2), (6.8, -58.2), (8.5, -60.5),
        (10.6, -62.0), (10.5, -64.5), (10.6, -66.9), (11.5, -69.7), (11.0, -71.5)],
    "Africa": [
        (35.8, -5.9), (35.2, -2.0), (36.8, 3.0), (37.2, 10.2), (35.5, 11.0), (33.5, 11.0), (32.9, 13.2), (30.3, 19.5),
        (32.1, 20.1), (32.8, 22.5), (31.5, 25.1), (31.2, 29.9), (31.3, 32.3), (29.9, 32.5), (27.0, 33.9), (24.0, 35.5),
        (22.0, 36.9), (18.0, 38.5), (15.6, 39.5), (12.6, 43.3), (11.5, 43.5), (11.8, 51.2), (8.0, 49.8), (4.0, 48.0),
        (2.0, 45.3), (-1.7, 41.6), (-4.0, 39.7), (-6.8, 39.3), (-10.5, 40.4), (-15.0, 40.7), (-20.0, 35.0), (-25.9, 32.6),
        (-29.8, 31.0), (-33.9, 25.6), (-34.8, 20.0), (-33.9, 18.4), (-29.0, 16.5), (-22.9, 14.5), (-17.0, 11.8),
        (-12.0, 13.7), (-8.8, 13.2), (-6.0, 12.2), (-1.0, 9.0), (0.4, 9.4), (4.0, 8.5), (4.3, 6.0), (6.4, 3.4),
        (5.5, -0.2), (4.8, -2.0), (5.2, -4.0), (4.4, -7.5), (6.3, -10.8), (8.5, -13.2), (10.5, -15.0), (14.7, -17.4),
        (16.0, -16.5), (20.8, -17.1), (24.0, -15.9), (27.9, -13.0), (30.4, -9.6), (33.6, -7.6)],
    "Madagascar": [(-12.0, 49.3), (-15.5, 50.5), (-20.0, 48.8), (-25.6, 45.2), (-25.0, 44.0), (-22.0, 43.3), (-16.0, 44.5), (-13.5, 48.0)],
    "Eurasia": [
        (37.0, -8.9), (38.7, -9.5), (41.1, -8.7), (43.0, -9.3), (43.5, -5.0), (43.4, -1.8), (46.0, -1.2), (47.3, -2.5),
        (48.6, -4.7), (48.8, -1.5), (49.6, 0.1), (51.0, 2.3), (52.0, 4.2), (53.4, 6.0), (53.8, 8.5), (54.9, 8.6),
        (57.0, 8.5), (57.7, 10.6), (56.0, 10.8), (54.5, 10.5), (54.2, 12.0), (54.6, 16.5), (54.4, 18.7), (55.7, 21.1),
        (57.0, 24.0), (59.4, 24.7), (59.9, 30.3), (60.2, 25.0), (60.4, 22.2), (63.1, 21.6), (65.0, 25.4), (65.6, 22.1),
        (63.8, 20.3), (62.4, 17.3), (60.7, 17.2), (59.3, 18.1), (56.7, 16.4), (55.6, 13.0), (57.7, 11.9), (59.0, 10.5),
        (58.0, 7.5), (59.0, 5.6), (60.4, 5.3), (62.5, 6.2), (63.7, 9.0), (66.0, 12.5), (68.0, 14.5), (69.6, 18.9),
        (71.1, 25.8), (70.0, 30.0), (69.0, 33.0), (68.0, 39.0), (66.2, 41.0), (66.5, 44.0), (68.0, 44.0), (68.5, 53.0),
        (68.5, 58.0), (69.0, 61.0), (70.0, 67.0), (72.8, 69.5), (71.0, 73.5), (72.5, 80.0), (73.5, 81.0), (76.0, 98.0),
        (77.5, 104.0), (75.0, 112.0), (73.5, 113.5), (72.0, 127.0), (72.5, 130.0), (71.0, 140.0), (71.5, 150.0),
        (69.6, 161.0), (70.0, 170.0), (68.5, 180.0), (66.1, 190.3), (64.5, 187.0), (64.3, 182.0), (62.0, 180.0),
        (60.0, 170.0), (60.0, 163.5), (56.0, 162.5), (52.0, 158.5), (51.0, 156.6), (54.0, 155.8), (57.5, 156.8),
        (59.5, 155.0), (59.4, 143.2), (54.0, 137.5), (53.0, 141.0), (52.0, 141.3), (48.0, 139.5), (43.1, 131.9),
        (40.0, 128.5), (38.6, 128.3), (35.1, 129.0), (34.8, 126.4), (37.5, 126.6), (39.0, 125.3), (40.0, 124.0),
        (39.0, 121.5), (40.5, 121.5), (39.0, 118.0), (37.5, 119.0), (37.4, 122.6), (35.0, 119.5), (32.0, 121.0),
        (31.2, 121.9), (28.0, 121.0), (25.0, 119.5), (22.5, 114.2), (21.5, 110.5), (20.3, 110.0), (21.6, 108.0),
        (20.0, 106.0), (16.0, 108.2), (12.0, 109.2), (10.5, 107.0), (8.6, 104.7), (10.5, 104.0), (12.5, 102.2),
        (13.4, 100.5), (10.0, 99.2), (6.9, 100.5), (6.0, 102.2), (3.8, 103.4), (1.3, 104.2), (2.5, 101.8), (4.0, 100.6),
        (6.3, 100.0), (8.0, 98.3), (10.0, 98.5), (12.5, 98.6), (16.5, 97.6), (16.8, 96.2), (15.9, 94.3), (18.0, 94.5),
        (20.0, 93.0), (22.0, 91.8), (22.0, 89.0), (21.6, 87.5), (20.0, 86.5), (17.7, 83.3), (15.8, 80.9), (13.1, 80.3),
        (10.3, 79.9), (8.1, 77.5), (10.0, 76.2), (12.9, 74.8), (15.5, 73.8), (19.0, 72.8), (21.0, 72.6), (22.5, 70.0),
        (23.5, 68.3), (24.8, 67.0), (25.3, 62.0), (25.4, 57.0), (27.0, 56.3), (26.6, 54.0), (28.9, 50.8), (30.0, 48.8),
        (29.4, 48.0), (27.0, 49.7), (25.5, 51.6), (24.4, 54.5), (26.3, 56.4), (24.0, 57.0), (22.6, 59.8), (20.0, 57.8),
        (17.0, 54.1), (15.5, 52.2), (14.5, 49.0), (13.0, 45.0), (12.7, 43.4), (15.0, 42.8), (17.0, 42.6), (21.5, 39.2),
        (24.1, 38.0), (27.0, 35.5), (29.5, 35.0), (27.7, 34.2), (29.9, 32.6), (31.3, 32.3), (31.6, 34.5), (33.9, 35.5),
        (35.5, 35.8), (36.6, 36.2), (36.7, 34.6), (36.2, 32.5), (36.9, 30.7), (36.6, 28.0), (38.4, 26.9), (40.1, 26.2),
        (41.0, 28.9), (41.2, 31.4), (42.0, 35.2), (41.0, 39.7), (41.6, 41.6), (43.0, 41.0), (44.6, 37.8), (45.3, 36.6),
        (44.4, 34.0), (45.3, 32.5), (46.5, 30.7), (45.2, 29.7), (43.2, 28.0), (41.2, 29.1), (40.8, 26.0), (40.6, 22.9),
        (39.5, 23.0), (38.0, 24.0), (36.5, 23.0), (37.0, 21.6), (38.3, 21.3), (39.6, 20.0), (40.5, 19.4), (42.0, 19.1),
        (43.5, 16.4), (45.3, 13.6), (45.6, 13.8), (45.4, 12.3), (44.0, 12.6), (42.0, 15.0), (41.9, 16.1), (40.6, 18.0),
        (40.0, 18.5), (40.4, 17.0), (39.0, 17.1), (38.0, 16.1), (38.2, 15.6), (39.5, 15.8), (40.6, 14.4), (41.9, 12.2),
        (43.0, 10.5), (44.4, 8.9), (43.7, 7.3), (43.3, 5.4), (43.5, 3.5), (42.4, 3.2), (41.4, 2.2), (40.0, 0.2),
        (38.7, 0.2), (37.6, -0.9), (36.7, -4.4), (36.0, -5.6), (36.5, -6.3), (37.2, -7.4)],
    "Great Britain": [(58.6, -3.0), (57.5, -1.8), (56.0, -2.5), (55.0, -1.4), (53.5, 0.1), (52.6, 1.7), (51.4, 1.4), (50.8, 0.3),
                      (50.6, -2.5), (50.1, -5.7), (51.6, -5.0), (52.5, -4.1), (53.3, -4.6), (54.5, -3.6), (55.0, -5.0),
                      (56.0, -5.6), (57.5, -6.0), (58.6, -5.0)],
    "Ireland": [(55.3, -7.3), (54.5, -5.5), (53.3, -6.1), (52.2, -6.4), (51.5, -9.8), (52.2, -10.4), (53.5, -10.1), (54.3, -8.6), (55.2, -8.3)],
    "Iceland": [(66.5, -23.0), (66.2, -15.5), (65.0, -13.6), (64.0, -15.5), (63.4, -18.5), (63.8, -22.7), (64.8, -24.0), (65.6, -24.5)],
    "Japan": [(41.5, 141.5), (39.5, 142.0), (38.3, 141.5), (36.0, 140.6), (34.9, 139.8), (34.6, 138.2), (33.5, 135.8), (33.3, 134.2),
              (32.8, 132.6), (31.0, 130.7), (32.7, 128.7), (33.9, 130.9), (35.5, 132.6), (35.6, 135.4), (37.0, 136.8),
              (37.9, 139.0), (39.7, 140.0), (41.2, 140.3)],
    "Hokkaido": [(45.4, 141.9), (44.0, 145.3), (43.3, 145.8), (42.0, 143.3), (41.5, 140.0), (43.0, 140.3)],
    "Sakhalin": [(54.3, 142.7), (51.0, 143.5), (46.0, 142.5), (46.5, 141.8), (51.0, 142.0), (54.0, 142.2)],
    "Taiwan": [(25.3, 121.5), (22.0, 120.8), (23.0, 120.1), (24.8, 120.9)],
    "Luzon": [(18.6, 120.6), (18.4, 122.2), (16.0, 121.6), (14.0, 124.0), (13.0, 123.8), (13.8, 120.6), (16.0, 119.8)],
    "Mindanao": [(9.8, 125.5), (7.0, 126.5), (6.0, 125.0), (7.0, 122.0), (8.5, 123.0)],
    "Sumatra": [(5.6, 95.3), (1.0, 103.8), (-3.0, 106.0), (-5.9, 105.8), (-4.0, 102.5), (-1.0, 100.3), (2.5, 97.0), (4.5, 96.0)],
    "Java": [(-6.0, 106.0), (-6.9, 112.6), (-7.7, 114.5), (-8.7, 114.5), (-8.0, 110.0), (-7.5, 106.5), (-6.8, 105.3)],
    "Borneo": [(7.0, 117.0), (5.5, 119.0), (1.0, 118.8), (-2.0, 116.5), (-4.0, 114.5), (-3.0, 111.0), (-3.0, 110.0), (1.0, 109.0),
               (2.0, 111.0), (4.5, 114.0), (6.5, 116.0)],
    "Sulawesi": [(1.4, 125.0), (0.6, 120.5), (-1.0, 119.5), (-5.6, 119.5), (-4.5, 121.5), (-2.5, 121.5)],
    "New Guinea": [(-0.8, 131.0), (-1.5, 137.0), (-2.5, 141.0), (-5.0, 145.7), (-6.5, 147.8), (-10.6, 150.5), (-8.5, 146.0),
                   (-9.0, 143.0), (-8.1, 138.9), (-4.0, 135.0), (-3.5, 132.0)],
    "Sri Lanka": [(9.8, 80.2), (6.0, 80.5), (6.2, 81.8), (8.5, 81.3)],
    "Australia": [(-10.7, 142.5), (-16.0, 145.4), (-19.3, 146.8), (-23.4, 150.5), (-28.2, 153.5), (-33.9, 151.2), (-37.5, 150.0),
                  (-37.8, 147.8), (-38.5, 145.0), (-38.3, 141.5), (-35.6, 138.0), (-34.9, 135.5), (-32.0, 133.0), (-31.6, 129.0),
                  (-33.9, 123.0), (-35.0, 118.0), (-34.3, 115.1), (-31.9, 115.8), (-27.0, 113.5), (-22.0, 113.8), (-20.3, 118.6),
                  (-17.9, 122.2), (-15.0, 125.0), (-14.5, 129.5), (-12.4, 130.8), (-11.2, 132.5), (-12.3, 136.8), (-14.7, 135.5),
                  (-17.5, 140.8), (-14.0, 141.6), (-12.0, 142.0)],
    "Tasmania": [(-40.8, 144.7), (-41.0, 148.3), (-43.6, 146.8), (-42.0, 145.2)],
    "New Zealand North": [(-34.4, 172.7), (-37.5, 175.9), (-37.7, 178.5), (-39.6, 177.0), (-41.6, 175.2), (-39.1, 173.9), (-37.0, 174.5)],
    "New Zealand South": [(-40.5, 173.0), (-41.8, 174.3), (-44.0, 173.0), (-46.6, 169.0), (-46.1, 166.5), (-43.5, 169.5), (-41.5, 172.0)],
    "Cuba": [(23.1, -82.4), (23.2, -80.0), (22.0, -77.0), (20.2, -74.1), (19.9, -77.7), (21.6, -81.0), (21.9, -84.9)],
    "Hispaniola": [(19.9, -72.8), (19.7, -69.0), (18.4, -68.4), (18.0, -71.5), (18.4, -74.4)],
}
WORLD_WATER = {"Caspian Sea": [(47.0, 51.5), (45.0, 47.5), (41.0, 49.0), (37.0, 50.0), (37.5, 54.0), (41.0, 53.0), (44.5, 51.0), (46.5, 53.0)],
               "Great Lakes": [(46.7, -92.1), (48.8, -88.5), (46.5, -84.5), (46.0, -81.0), (44.5, -80.0), (43.6, -79.5), (44.2, -76.3),
                               (43.3, -78.0), (42.9, -78.9), (41.5, -81.7), (41.7, -83.5), (43.0, -82.4), (45.5, -83.8), (45.8, -84.7),
                               (43.0, -86.2), (41.7, -87.0), (42.0, -87.6), (44.5, -87.5), (46.5, -87.4), (46.7, -90.5)]}
WORLD_DOTS = [(19.6, -155.5, "Hawaii"), (21.4, -158.0, "Oahu"), (18.2, -66.5, "Puerto Rico"), (18.1, -77.3, "Jamaica"),
              (25.0, -77.4, "Bahamas"), (28.3, -16.5, "Canary Is."), (38.7, -27.2, "Azores"), (32.7, -16.9, "Madeira"),
              (35.9, 14.4, "Malta"), (35.2, 33.4, "Cyprus"), (35.2, 24.9, "Crete"), (40.1, 9.0, "Sardinia"), (42.1, 9.0, "Corsica"),
              (37.6, 14.1, "Sicily"), (-20.3, 57.5, "Mauritius"), (-21.1, 55.5, "Reunion"), (-17.7, 178.1, "Fiji"),
              (-13.8, -172.0, "Samoa"), (-17.6, -149.4, "Tahiti"), (13.4, 144.8, "Guam"), (-51.7, -59.5, "Falklands"),
              (1.3, 103.8, "Singapore"), (-8.4, 115.2, "Bali"), (-9.5, 160.0, "Solomon Is."),
              (-21.2, -175.2, "Tonga"), (7.1, 171.4, "Marshall Is."), (14.6, 121.0, "Manila"), (10.3, 123.9, "Cebu"),
              (12.5, -70.0, "Aruba"), (10.5, -61.3, "Trinidad"), (16.3, -61.5, "Guadeloupe"), (14.6, -61.0, "Martinique"),
              (13.1, -59.6, "Barbados"), (17.1, -61.8, "Antigua"), (32.3, -64.8, "Bermuda"), (46.9, -56.3, "St Pierre"),
              (49.0, -55.5, "Newfoundland"), (48.5, -56.5, ""), (47.5, -53.0, ""), (47.0, -60.6, "Cape Breton")]
NEWFOUNDLAND = [(51.6, -55.4), (49.7, -54.0), (47.6, -52.7), (46.6, -53.4), (47.6, -59.3), (49.0, -58.2), (50.6, -57.4)]
WORLD_LAND["Newfoundland"] = NEWFOUNDLAND
_LAND_BOX = {k: poly_box(v) for k, v in WORLD_LAND.items()}
_WATER_BOX = {k: poly_box(v) for k, v in WORLD_WATER.items()}


def is_land(lat, lon):
    for k, p in WORLD_WATER.items():
        if in_poly(lat, lon, p, _WATER_BOX[k]):
            return False
    for k, p in WORLD_LAND.items():
        b = _LAND_BOX[k]
        for lo in (lon, lon + 360):
            if in_poly(lat, lo, p, b):
                return True
    return False


def sun_point(t=None):
    """Where the sun is straight overhead right now (lat, lon)."""
    t = time.time() if t is None else t
    d = t / 86400.0 + 2440587.5 - 2451545.0
    g = math.radians((357.529 + 0.98560028 * d) % 360)
    q = (280.459 + 0.98564736 * d) % 360
    lam = math.radians(q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    eps = math.radians(23.439 - 0.00000036 * d)
    dec = math.degrees(math.asin(math.sin(eps) * math.sin(lam)))
    ra = math.degrees(math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))) % 360
    gmst = (280.46061837 + 360.98564736629 * d) % 360
    lon = (ra - gmst + 540) % 360 - 180
    return dec, lon


def sun_elev(lat, lon, sp):
    """Height of the sun in degrees at (lat, lon), given the sun point."""
    p1, p2 = math.radians(lat), math.radians(sp[0])
    c = math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(math.radians(lon - sp[1]))
    return 90 - math.degrees(math.acos(max(-1, min(1, c))))


def grid_ll(g):
    """Middle of a Maidenhead grid square (4 or 6 characters) -> (lat, lon)."""
    g = (g or "").strip().upper()
    if not re.match(r"^[A-R]{2}\d{2}([A-X]{2})?", g):
        return None
    lon = (ord(g[0]) - 65) * 20 - 180 + int(g[2]) * 2
    lat = (ord(g[1]) - 65) * 10 - 90 + int(g[3])
    if len(g) >= 6 and re.match(r"[A-X]{2}", g[4:6]):
        return lat + (ord(g[5]) - 65) * (1 / 24.0) + 1 / 48.0, lon + (ord(g[4]) - 65) * (2 / 24.0) + 1 / 24.0
    return lat + 0.5, lon + 1.0


# rough middle of each ARRL / RAC section, for Field Day contacts that only give a section
SEC_LL = {
    "CT": (41.6, -72.7), "EMA": (42.3, -71.3), "ME": (45.3, -69.2), "NH": (43.7, -71.6), "RI": (41.7, -71.5), "VT": (44.0, -72.7),
    "WMA": (42.3, -72.6), "ENY": (42.6, -74.0), "NLI": (40.8, -73.3), "NNJ": (40.9, -74.4), "NNY": (44.2, -75.0),
    "SNJ": (39.7, -74.8), "WNY": (42.8, -77.8), "DE": (39.0, -75.5), "EPA": (40.6, -75.9), "MDC": (39.0, -76.8),
    "WPA": (40.8, -79.4), "AL": (32.8, -86.8), "GA": (32.7, -83.4), "KY": (37.5, -85.3), "NC": (35.5, -79.4),
    "NFL": (29.7, -82.5), "PR": (18.2, -66.5), "SC": (33.9, -80.9), "SFL": (26.4, -80.6), "WCF": (28.0, -82.2),
    "TN": (35.8, -86.4), "VA": (37.5, -78.8), "VI": (18.3, -64.9), "AR": (34.9, -92.4), "LA": (31.0, -92.0),
    "MS": (32.7, -89.7), "NM": (34.4, -106.1), "NTX": (32.9, -97.3), "OK": (35.6, -97.5), "STX": (29.5, -98.3),
    "WTX": (31.8, -102.4), "EB": (37.8, -122.0), "LAX": (34.2, -118.3), "ORG": (33.8, -117.3), "PAC": (21.3, -157.8),
    "SB": (34.6, -119.9), "SCV": (37.2, -121.8), "SDG": (33.0, -116.8), "SF": (38.3, -122.6), "SJV": (36.5, -119.5),
    "SV": (39.3, -121.3), "AK": (61.2, -149.9), "AZ": (34.2, -111.7), "EWA": (47.4, -118.5), "ID": (44.2, -114.6),
    "MT": (47.0, -109.6), "NV": (38.5, -117.0), "OR": (44.0, -120.5), "UT": (39.3, -111.7), "WWA": (47.6, -122.3),
    "WY": (43.0, -107.5), "MI": (44.3, -85.4), "OH": (40.3, -82.8), "WV": (38.6, -80.6), "IL": (40.0, -89.2),
    "IN": (39.9, -86.3), "WI": (44.6, -89.9), "CO": (39.0, -105.5), "IA": (42.0, -93.5), "KS": (38.5, -98.4),
    "MN": (46.3, -94.3), "MO": (38.4, -92.5), "NE": (41.5, -99.8), "ND": (47.5, -100.5), "SD": (44.4, -100.2),
    "AB": (54.0, -114.5), "BC": (52.0, -123.5), "GH": (43.6, -79.9), "MB": (53.8, -98.3), "NB": (46.6, -66.1),
    "NL": (48.5, -56.0), "NS": (45.0, -63.0), "ONE": (45.3, -75.8), "ONN": (48.4, -86.0), "ONS": (43.3, -80.8),
    "PE": (46.3, -63.2), "QC": (47.0, -71.5), "SK": (52.0, -106.0), "TER": (62.5, -114.4), "NT": (62.5, -114.4),
}
MAP_VIEWS = [("WORLD", -58.0, 80.0, -180.0, 180.0), ("NORTH AMERICA", 14.0, 72.0, -170.0, -50.0), ("USA", 24.0, 50.0, -126.0, -66.0),
             ("EUROPE", 34.0, 71.0, -12.0, 45.0), ("NEAR ME", 0.0, 0.0, 0.0, 0.0)]


class MapScreens:
    def contact_map(self, book=None, embedded=False):
        scr = self.scr
        book = book or getattr(self, "book", None) or Logbook()
        vi, scope = 0, "all"
        land_cache = {}
        rpt_on, rpt_sel, rpt_view = False, 0, []
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            name, la0, la1, lo0, lo1 = MAP_VIEWS[vi]
            if name == "NEAR ME":                              # about 280 miles wide around you, for the repeater pins
                pl_ = self.watch.loc
                cla, clo = (pl_[0], pl_[1]) if pl_[0] is not None else settings()["home"]
                la0, la1, lo0, lo1 = cla - 2.0, cla + 2.0, clo - 3.2, clo + 3.2
            act = book.active()
            rows = book.qsos(act["id"]) if scope == "log" else [q for l in book.logs() for q in book.qsos(l["id"])]
            t = " CONTACT MAP · %s · %s " % (name, act["name"] if scope == "log" else "all logs")
            self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
            side = 34 if w >= 120 else 0
            mw, mh = w - 4 - (side + 1 if side else 0), h - 6
            mx, my = 2, 3
            key = (vi, mw, mh, round(la0, 1), round(lo0, 1))
            if key not in land_cache:
                land_cache.clear()
                land_cache[key] = [[is_land(la1 - (la1 - la0) * (r + 0.5) / mh, lo0 + (lo1 - lo0) * (c + 0.5) / mw)
                                    for c in range(mw)] for r in range(mh)]
            land = land_cache[key]
            sp = sun_point()
            cell = lambda la, lo: (int((la1 - la) / (la1 - la0) * mh), int((lo - lo0) / (lo1 - lo0) * mw))
            for r in range(mh):
                lat = la1 - (la1 - la0) * (r + 0.5) / mh
                line = []
                for c in range(mw):
                    lon = lo0 + (lo1 - lo0) * (c + 0.5) / mw
                    el = sun_elev(lat, lon, sp)
                    if land[r][c]:
                        ch_, at = "·", (self.cp(11) | curses.A_BOLD if el > 0 else self.cp(10))
                        if -6 < el <= 0:
                            ch_, at = "∙", self.cp(9) | curses.A_BOLD
                    elif -6 < el <= 0:
                        ch_, at = "∙", self.cp(10)
                    else:
                        ch_, at = " ", 0
                    line.append((ch_, at))
                for c, (ch_, at) in enumerate(line):
                    if ch_ != " ":
                        self.put(my + r, mx + c, ch_, at)
            for la, lo, nm in WORLD_DOTS:
                r, c = cell(la, lo)
                if 0 <= r < mh and 0 <= c < mw:
                    self.put(my + r, mx + c, "·", self.cp(10))
            # the sun, and you
            r, c = cell(sp[0], sp[1])
            if 0 <= r < mh and 0 <= c < mw:
                self.put(my + r, mx + c, "☼", self.cp(9) | curses.A_BOLD)
            mylat, mylon, _ = self.watch.loc
            if mylat is None:
                mylat, mylon = settings()["home"]
            # contacts
            placed, miss, per_cell, far = 0, 0, {}, None
            bands = collections.Counter()
            for q in rows:
                ll = grid_ll(q.get("grid")) or SEC_LL.get((q.get("sec") or "").upper())
                if not ll:
                    miss += 1
                    continue
                placed += 1
                bands[q.get("band") or "?"] += 1
                d = hav(mylat, mylon, ll[0], ll[1])
                if far is None or d > far[0]:
                    far = (d, q["call"], q.get("band") or "")
                r, c = cell(*ll)
                if 0 <= r < mh and 0 <= c < mw:
                    per_cell[(r, c)] = per_cell.get((r, c), 0) + 1
            for (r, c), n in per_cell.items():
                self.put(my + r, mx + c, "●" if n == 1 else ("%d" % n if n < 10 else "+"), self.cp(25) | curses.A_BOLD)
            if rpt_on:
                rpt_view = []
                for rp in load_repeaters():
                    if rp["lat"] is not None and la0 <= rp["lat"] <= la1 and lo0 <= rp["lon"] <= lo1 and rpt_band(rp["out"]) in ("2m", "70cm", "1.25m"):
                        rpt_view.append((hav(mylat, mylon, rp["lat"], rp["lon"]), rp))
                rpt_view.sort(key=lambda x: x[0])
                rpt_sel = min(rpt_sel, max(0, len(rpt_view) - 1))
                for i, (_, rp) in enumerate(rpt_view):
                    r, c = cell(rp["lat"], rp["lon"])
                    if 0 <= r < mh and 0 <= c < mw:
                        self.put(my + r, mx + c, "R" if i != rpt_sel else "◆", self.cp(9) | curses.A_BOLD if i != rpt_sel else self.cp(13) | curses.A_BOLD)
            r, c = cell(mylat, mylon)
            if 0 <= r < mh and 0 <= c < mw:
                self.put(my + r, mx + c, "◉", self.cp(17) | curses.A_BOLD)
            if side:
                sx = w - side - 2
                el = sun_elev(mylat, mylon, sp)
                L = [("● contact   ◉ you   ☼ sun", 0), ("bright land = daytime", 3), ("∙∙ = gray line (sunrise/sunset)", 1), ("", 0),
                     ("CONTACTS ON MAP  %d" % placed, 1)]
                if miss:
                    L.append(("no location for %d" % miss, 3))
                if far:
                    L += [("", 0), ("FARTHEST", 1), ("%s  %s mi  %s" % (far[1], "{:,}".format(int(far[0] / 1.609)), far[2]), 0)]
                if bands:
                    L += [("", 0), ("BY BAND", 1)] + [("%-6s %d" % (b, n), 0) for b, n in bands.most_common(8)]
                if rpt_on:
                    L += [("", 0), ("REPEATERS IN VIEW  %d" % len(rpt_view), 1)]
                    if rpt_view:
                        d_, rp = rpt_view[rpt_sel]
                        L += [("%s %s" % (rp["call"], rp["city"][:18]), 0), ("%.4f MHz  %s" % (rp["out"], ("%+.1f" % rp["off"]) if abs(rp["off"]) > 0.0001 else "simplex"), 0),
                              ("tone: %s" % (tone_text(rp, True) or "none"), 0), ("%d mi away" % (d_ / 1.609), 3),
                              ("[<] [>] next / previous", 3)]
                L += [("", 0), ("SUN AT YOUR SPOT  %+.0f°" % el, 1),
                      ("daytime" if el > 0 else "gray line now - good for DX!" if el > -6 else "night", 2 if -6 < el <= 0 else 0)]
                self.box(my - 1, sx, side, "KEY", L, self.cp(7) | curses.A_BOLD, height=min(len(L), h - 6))
            f = "[V] view: %s   [L] %s   [P] repeaters %s" % (" / ".join(v[0].lower() for v in MAP_VIEWS), "this log only" if scope == "all" else "all logs", "ON" if rpt_on else "off")
            self.screen_footer(f)
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if embedded and ch in (27, ord("q"), ord("Q")):
                self.repaint = True
                return
            if not embedded and self.screen_nav(ch):
                return
            if ch in (ord("v"), ord("V")):
                vi = (vi + 1) % len(MAP_VIEWS)
            elif ch in (ord("l"), ord("L")):
                scope = "log" if scope == "all" else "all"
            elif ch in (ord("p"), ord("P")):
                rpt_on, rpt_sel = not rpt_on, 0
                if rpt_on and MAP_VIEWS[vi][0] in ("WORLD", "NORTH AMERICA", "EUROPE"):
                    vi = len(MAP_VIEWS) - 1                    # pins are only useful close up
            elif rpt_on and ch in (ord("."), ord(">"), curses.KEY_RIGHT, ord("n"), ord("N")):
                rpt_sel = (rpt_sel + 1) % max(1, len(rpt_view))
            elif rpt_on and ch in (ord(","), ord("<"), curses.KEY_LEFT, ord("b"), ord("B")):
                rpt_sel = (rpt_sel - 1) % max(1, len(rpt_view))


# ---------- packet monitor: decode AX.25 packet radio (145.050 and friends) ----------
PM_LOG = GB + "/packet-monitor.log"
PM_DWCONF = HOME + "/.cache/gobag-sdr-direwolf.conf"
PM_KISS_SDR = 8021
U_KINDS = {0x2F: "SABM", 0x6F: "SABME", 0x43: "DISC", 0x0F: "DM", 0x63: "UA", 0x87: "FRMR", 0x03: "UI", 0xAF: "XID", 0xE3: "TEST"}
KIND_HELP = {"SABM": "connect request", "SABME": "connect request", "UA": "OK / acknowledged", "DISC": "disconnect",
             "DM": "not connected / busy", "I": "data", "RR": "ready for more", "RNR": "busy, wait", "REJ": "resend please",
             "SREJ": "resend one", "UI": "broadcast", "FRMR": "frame rejected", "XID": "settings", "TEST": "test"}
PIDS = {0xF0: "", 0xCF: "NET/ROM", 0xCC: "IP", 0xCD: "ARP", 0x08: "segment"}


def ax25_full(f):
    """Decode any AX.25 frame (not just UI): addresses, frame type, sequence numbers and the text."""
    addrs, i = [], 0
    while i + 7 <= len(f):
        a = f[i:i + 7]
        call = "".join(chr(c >> 1) for c in a[:6]).strip()
        ssid = (a[6] >> 1) & 15
        addrs.append((call + ("-%d" % ssid if ssid else ""), a[6]))
        i += 7
        if a[6] & 1:
            break
    if len(addrs) < 2 or i >= len(f) or not all(re.match(r"^[A-Z0-9]{1,6}(-\d{1,2})?$", c) for c, _ in addrs):
        return None
    d = dict(dst=addrs[0][0], src=addrs[1][0], path=[c + ("*" if b & 0x80 else "") for c, b in addrs[2:]],
             cmd=bool(addrs[0][1] & 0x80) and not addrs[1][1] & 0x80, ns=None, nr=None, pid=None, info=b"")
    ctl = f[i]
    i += 1
    d["pf"] = (ctl >> 4) & 1
    if not ctl & 1:
        d.update(kind="I", ns=(ctl >> 1) & 7, nr=(ctl >> 5) & 7, pid=f[i] if i < len(f) else None, info=f[i + 1:])
    elif ctl & 3 == 1:
        d.update(kind=("RR", "RNR", "REJ", "SREJ")[(ctl >> 2) & 3], nr=(ctl >> 5) & 7)
    else:
        d["kind"] = U_KINDS.get(ctl & ~0x10, "U?%02X" % ctl)
        if d["kind"] in ("UI", "TEST", "XID"):
            d.update(pid=f[i] if i < len(f) and d["kind"] == "UI" else None, info=f[i + 1:] if d["kind"] == "UI" else f[i:])
    return d


def netrom_nodes(info):
    """A NET/ROM NODES broadcast: who this node can reach. -> (node alias, [(call, alias, quality), ...])"""
    if not info or info[0] != 0xFF:
        return None
    alias = info[1:7].decode("latin-1", "replace").strip()
    out, i = [], 7
    while i + 21 <= len(info):
        e = info[i:i + 21]
        call = "".join(chr(c >> 1) for c in e[:6]).strip()
        ssid = (e[6] >> 1) & 15
        out.append((call + ("-%d" % ssid if ssid else ""), e[7:13].decode("latin-1", "replace").strip(), e[20]))
        i += 21
    return alias, out


def frame_text(d):
    """One line describing a frame, like a TNC monitor."""
    via = (" via " + ",".join(d["path"])) if d["path"] else ""
    tag = d["kind"]
    if d["kind"] == "I":
        tag += " N(S)%d N(R)%d" % (d["ns"], d["nr"])
    elif d["nr"] is not None:
        tag += " N(R)%d" % d["nr"]
    if d["pf"]:
        tag += " " + ("P" if d["cmd"] else "F")
    extra = ""
    if d["pid"] == 0xCF and d["dst"] == "NODES" and d["kind"] == "UI":
        nn = netrom_nodes(d["info"])
        if nn:
            extra = "NODES from %s: %s" % (nn[0], ", ".join("%s:%s" % (a or c, c) for c, a, q in nn[1][:8]) or "(no routes)")
    if not extra:
        txt = d["info"].decode("latin-1", "replace")
        txt = txt.replace("\r\n", "↵").replace("\r", "↵").replace("\n", "↵")
        extra = "".join(ch if ch.isprintable() or ch == "↵" else "·" for ch in txt)
        if PIDS.get(d["pid"]):
            extra = "[%s] %s" % (PIDS[d["pid"]], extra)
    return "%s>%s%s  %s%s" % (d["src"], d["dst"], via, tag, ("  " + extra) if extra else "")


class PacketFeed:
    """Frames from Direwolf over KISS - either Packet Mode's Direwolf (your radio) or our own SDR + Direwolf."""

    def __init__(self):
        self.frames, self.heard, self.lock = [], {}, threading.Lock()
        self.status, self.connected, self.source, self.freq = "starting...", False, None, 145.05
        self.procs, self._stop = [], threading.Event()
        self.total = 0

    def radio_port(self):
        """KISS port of whichever Direwolf is running (Packet Mode preferred)."""
        for conf, label in ((HOME + "/direwolf-packet.conf", "Packet Mode"), (HOME + "/direwolf-aprs.conf", "APRS Mode")):
            if subprocess.run(["pgrep", "-f", "direwolf.*" + os.path.basename(conf).split("-")[1].split(".")[0]],
                              capture_output=True).returncode == 0:
                try:
                    m = re.search(r"^\s*KISSPORT\s+(\d+)", open(conf).read(), re.M)
                    return (int(m.group(1)) if m else 8001), label
                except OSError:
                    return 8001, label
        return None, None

    def start(self, source, freq, gain=40.0):
        self.stop()
        self.source, self.freq, self._stop = source, freq, threading.Event()
        if source == "sdr":
            for tool in ("rtl_fm", "direwolf"):
                if not shutil.which(tool):
                    self.status = "%s isn't installed" % tool
                    return
            os.makedirs(os.path.dirname(PM_DWCONF), exist_ok=True)
            open(PM_DWCONF, "w").write("# made by Go Bag Command - receive only, nothing is transmitted\n"
                                       "ADEVICE null null\nACHANNELS 1\nCHANNEL 0\nMYCALL %s\nMODEM 1200\n"
                                       "AGWPORT %d\nKISSPORT %d\n" % (fd_settings().get("call", "N0CALL"), PM_KISS_SDR - 1, PM_KISS_SDR))
            self._errf = open(PM_DWCONF + ".log", "w")
            try:
                rtl = subprocess.Popen(["rtl_fm", "-f", "%dk" % round(freq * 1000), "-M", "fm", "-s", "22050", "-g", "%g" % gain,
                                        "-l", "0", "-"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=self._errf,
                                       start_new_session=True, preexec_fn=_die_with_parent)
                dw = subprocess.Popen(["direwolf", "-c", PM_DWCONF, "-r", "22050", "-D", "1", "-t", "0", "-"], stdin=rtl.stdout,
                                      stdout=self._errf, stderr=self._errf, start_new_session=True, preexec_fn=_die_with_parent)
                rtl.stdout.close()
                self.procs = [rtl, dw]
            except OSError as ex:
                self.status = "Could not start: %s" % ex
                return
            port = PM_KISS_SDR
        else:
            port = None
        threading.Thread(target=self._run, args=(self._stop, port), daemon=True).start()

    def stop(self):
        self._stop.set()
        for p in self.procs:
            if p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGTERM)
                    p.wait(timeout=2)
                except Exception:
                    pass
        self.procs, self.connected = [], False

    def _run(self, stop, port):
        while not stop.is_set():
            label = "SDR on %.3f MHz" % self.freq
            if port is None:
                p, lab = self.radio_port()
                if not p:
                    self.status = "Packet Mode isn't running - start it from the menu ([8]), or press S to use the SDR"
                    stop.wait(3)
                    continue
                use, label = p, "%s (your radio through the Digirig)" % lab
            else:
                use = port
                if any(pr.poll() is not None for pr in self.procs):
                    tail = [l.strip() for l in read_lines(PM_DWCONF + ".log", 300) if l.strip()]
                    bad = [l for l in tail if re.search(r"no supported|usb_claim|failed|error|could not", l, re.I)]
                    self.status = "SDR decoder stopped: " + ((bad or tail or ["no reason given"])[-1])[:80]
                    return
            try:
                s = socket.create_connection(("127.0.0.1", use), timeout=3)
                s.settimeout(1)
                self.connected, self.status = True, "listening: " + label
                buf = b""
                while not stop.is_set():
                    try:
                        chunk = s.recv(4096)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buf += chunk
                    frames, buf = kiss_frames(buf)
                    for f in frames:
                        self._got(f)
                s.close()
            except OSError:
                self.status = "waiting for the decoder (%s)..." % label
            self.connected = False
            stop.wait(1.5)

    def _got(self, raw):
        raw = raw.replace(b"\xdb\xdc", b"\xc0").replace(b"\xdb\xdd", b"\xdb")     # undo KISS escaping
        if not raw or raw[0] & 0x0F:                    # only data frames (not KISS settings)
            return
        d = ax25_full(raw[1:])
        if not d:
            return
        d["t"] = time.time()
        d["line"] = frame_text(d)
        with self.lock:
            self.frames.append(d)
            del self.frames[:-2000]
            self.total += 1
            for c in (d["src"],):
                h_ = self.heard.setdefault(c, dict(n=0, last=0, to=collections.Counter(), kinds=collections.Counter()))
                h_["n"] += 1
                h_["last"] = d["t"]
                h_["to"][d["dst"]] += 1
                h_["kinds"][d["kind"]] += 1
        try:
            with open(PM_LOG, "a") as lf:
                lf.write("%s  %-7s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), "%.3f" % self.freq if self.source == "sdr" else "radio",
                                              d["line"]))
        except OSError:
            pass


class PacketScreens:
    def packet_screen(self):
        scr = self.scr
        pf = PacketFeed()
        src = settings().get("pm_source", "sdr")
        freq = settings().get("pm_freq", 145.05)
        me = (fd_settings().get("call") or DEFAULT_CALL).upper()
        frozen, top_sel = None, None

        def begin():
            if src == "sdr":
                b = sdr_users({p.pid for p in pf.procs})
                if b:
                    pf.status = "The SDR is busy (%s) - turn that off, or press S to use your radio instead" % ", ".join(b)
                    return
            pf.start(src, freq)
        begin()
        try:
            while True:
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                t = " SDR PACKET MONITOR · %s " % ("%.3f MHz (SDR)" % freq if src == "sdr" else "your radio")
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                self.put(2, 3, ("● " if pf.connected else "○ ") + pf.status[: w - 30],
                         (self.cp(9) | curses.A_BOLD) if pf.connected else self.cp(17) | curses.A_BOLD)
                cnt = "%d frames" % pf.total
                self.put(2, w - len(cnt) - 4, cnt, self.cp(10))
                rw = 34 if w >= 130 else 0
                lw = w - 4 - (rw + 1 if rw else 0)
                view = h - 9
                with pf.lock:
                    frames = list(pf.frames) if frozen is None else frozen
                    heard = sorted(pf.heard.items(), key=lambda kv: -kv[1]["last"])
                self.box_top(lw, "FRAMES%s" % ("  (paused - P to resume)" if frozen is not None else ""), self.cp(6) | curses.A_BOLD, 3, 2)
                for i in range(view):
                    self.put(4 + i, 2, "│", self.cp(6) | curses.A_BOLD)
                    self.put(4 + i, 1 + lw, "│", self.cp(6) | curses.A_BOLD)
                self.put(4 + view, 2, "╰" + "─" * (lw - 2) + "╯", self.cp(6) | curses.A_BOLD)
                sel = top_sel if top_sel is not None else len(frames) - 1
                first = max(0, min(sel - view + 1, len(frames) - view)) if frames else 0
                if not frames:
                    self.put(5, 5, "Nothing decoded yet. Packets show up here as they're heard.", self.cp(10))
                for i, d in enumerate(frames[first: first + view]):
                    k = first + i
                    mine = d["src"].split("-")[0] == me or d["dst"].split("-")[0] == me
                    at = (self.cp(25) | curses.A_BOLD) if mine else self.cp(9) | curses.A_BOLD if d["kind"] in ("SABM", "DISC", "UA", "DM") \
                        else self.cp(11)
                    if k == sel and top_sel is not None:
                        at = self.cp(13) | curses.A_BOLD
                    line = time.strftime("%H:%M:%S ", time.localtime(d["t"])) + d["line"]
                    self.put(4 + i, 4, line[: lw - 4].ljust(lw - 4), at)
                if rw:
                    rx = w - rw - 2
                    L = [("%-10s %4d  %s" % (c, v["n"], ago(time.time() - v["last"]).replace(" ago", "")), 1 if time.time() - v["last"] < 30 else 0)
                         for c, v in heard[: max(0, h - 12)]]
                    self.box(3, rx, rw, "STATIONS HEARD", L or [("none yet", 3)], self.cp(7) | curses.A_BOLD, height=max(1, h - 8))
                if self.msg and time.time() - self.msg_t < 6:
                    self.put(h - 3, max(2, (w - len(self.msg)) // 2), self.msg[: w - 4], self.cp(9) | curses.A_BOLD)
                self.screen_footer("[S] %s  [F] frequency  [↑↓] pick  [Enter] details  [P] pause  [C] clear" %
                                   ("use my radio" if src == "sdr" else "use the SDR"))
                scr.refresh()
                ch = scr.getch()
                if ch == -1:
                    continue
                if ch in (ord("x"), ord("X")) or (ch == 27 and not self.tabscreen):
                    break
                if self.screen_nav(ch):
                    break
                if ch == curses.KEY_UP and frames:
                    top_sel = max(0, (sel if top_sel is not None else len(frames) - 1) - 1)
                elif ch == curses.KEY_DOWN and top_sel is not None:
                    top_sel = None if top_sel + 1 >= len(frames) - 1 else top_sel + 1
                elif ch in (10, 13, curses.KEY_ENTER) and frames:
                    d = frames[sel]
                    txt = d["info"].decode("latin-1", "replace").replace("\r\n", "\n").replace("\r", "\n")
                    hexd = " ".join("%02X" % b for b in d["info"][:96])
                    kinds = "%s - %s" % (d["kind"], KIND_HELP.get(d["kind"], ""))
                    self._view_text("FRAME %s>%s" % (d["src"], d["dst"]),
                                    "Time:   %s\nFrom:   %s\nTo:     %s\nVia:    %s\nType:   %s\n%s%s\n\n%s\n\n%s" % (
                                        time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(d["t"])), d["src"], d["dst"],
                                        ", ".join(d["path"]) or "direct", kinds,
                                        "Seq:    N(S)=%s  N(R)=%s\n" % (d["ns"], d["nr"]) if d["kind"] == "I" else "",
                                        "PID:    %02X %s" % (d["pid"], PIDS.get(d["pid"], "")) if d["pid"] is not None else "",
                                        txt or "(no text)", ("Bytes:  " + hexd) if d["info"] else ""))
                elif ch in (ord("p"), ord("P")):
                    frozen = None if frozen is not None else frames
                elif ch in (ord("c"), ord("C")):
                    with pf.lock:
                        pf.frames, pf.heard, pf.total = [], {}, 0
                    frozen, top_sel = None, None
                elif ch in (ord("s"), ord("S")):
                    src = "radio" if src == "sdr" else "sdr"
                    save_settings(pm_source=src)
                    pf.stop()
                    time.sleep(0.4)
                    begin()
                elif ch in (ord("f"), ord("F")):
                    v = self._prompt("FREQUENCY TO DECODE (MHz) - your node is on 145.050", "%.3f" % freq, 8, "0123456789.")
                    try:
                        if v and 24 <= float(v) <= 1700:
                            freq = float(v)
                            save_settings(pm_freq=freq)
                            src = "sdr"
                            pf.stop()
                            time.sleep(0.4)
                            begin()
                    except ValueError:
                        pass
        finally:
            pf.stop()


# ---------- Repeaters near me (from a RepeaterBook export you download yourself) ----------
RPT_CSV = GB + "/repeaters.csv"           # our copy of your latest export
RPT_META = GB + "/repeaters-source.json"
_RPT_CACHE = {"mt": None, "rows": []}


def _hdr(row, *names):
    """First matching column (case/space-insensitive) that has a value."""
    for n in names:
        v = row.get(n)
        if v not in (None, ""):
            return str(v).strip()
    return ""


def _num(s):
    try:
        return float(re.sub(r"[^\d.\-]", "", s)) if s and re.search(r"\d", s) else None
    except ValueError:
        return None


def looks_like_repeaters(path):
    try:
        head = open(path, encoding="utf-8-sig", errors="replace").readline().lower()
    except OSError:
        return False
    return "freq" in head and any(k in head for k in ("duplex", "offset", "input", "uplink", "tone", "call"))


def find_export():
    """The newest repeater CSV in Downloads (or the desktop), if it's newer than what we already imported."""
    cands = []
    for pat in (HOME + "/Downloads/*.csv", HOME + "/Desktop/*.csv"):
        cands += [p for p in glob.glob(pat) if looks_like_repeaters(p) and not p.endswith("-chirp.csv")]    # not our own trip files
    if not cands:
        return None
    newest = max(cands, key=os.path.getmtime)
    meta = read_json(RPT_META) or {}
    if meta.get("from") == newest and meta.get("mtime") == os.path.getmtime(newest) and os.path.exists(RPT_CSV):
        return None
    return newest


def import_export(path):
    import shutil as _sh
    os.makedirs(GB, exist_ok=True)
    _sh.copyfile(path, RPT_CSV)
    json.dump({"from": path, "mtime": os.path.getmtime(path), "t": time.time()}, open(RPT_META, "w"))
    _RPT_CACHE["mt"] = None
    n = len(load_repeaters())
    try:
        write_repeater_geojson()
    except (OSError, NameError):
        pass
    return n


def tone_word(v):
    """'100.0' -> 'PL 100.0', 'D023N' / '023' -> 'DCS 023N'."""
    v = v.strip()
    if re.match(r"(?i)^d(cs)?\s*\d", v) or re.match(r"^0\d{2}[NIni]?$", v):
        return "DCS " + re.sub(r"(?i)^d(cs)?\s*", "", v).upper()
    n = _num(v)
    return "PL %.1f" % n if n else v


def tone_text(r, short=False):
    """Security tones in plain words (short=True squeezes split tones for the list)."""
    t = r.get("tone_txt") or "none"
    if short:
        m = re.match(r"^(PL|DCS) ([\d.]+\w?) \(send\), (?:PL|DCS) ([\d.]+\w?) \(receive\)$", t)
        if m:
            return "%s %s send/%s rcv" % m.groups()
    return t


def parse_row(raw):
    row = {re.sub(r"[\s_./-]+", "", (k or "")).lower(): v for k, v in raw.items()}
    g = lambda *n: _hdr(row, *[re.sub(r"[\s_./-]+", "", x).lower() for x in n])
    out_f = _num(g("Frequency", "Output Freq", "Output Frequency", "Output", "Downlink", "Freq", "RX Freq"))
    if not out_f or out_f < 20:
        return None
    if out_f > 10000:                                     # someone exported in kHz or Hz
        out_f = out_f / 1000.0 if out_f < 1e7 else out_f / 1e6
    in_f = _num(g("Input Freq", "Input Frequency", "Input", "Uplink", "TX Freq"))
    duplex = g("Duplex").lower()
    off = _num(g("Offset"))
    if in_f is None and off is not None:
        if duplex in ("+", "-"):
            in_f = out_f + (off if duplex == "+" else -off)
        elif duplex == "split":
            in_f = off
        elif duplex in ("", "off") and abs(off) < 50 and off != 0 and not duplex:
            in_f = out_f + off                           # "Offset" given as +0.6 / -5
    if in_f is None or duplex == "off":
        in_f = out_f
    # ---- tones (CHIRP style first, then RepeaterBook / generic column names) ----
    tmode = g("Tone").strip()
    rtone, ctone = _num(g("rToneFreq")), _num(g("cToneFreq"))
    dcs, pol = g("DtcsCode"), g("DtcsPolarity")
    up = g("Uplink Tone", "PL", "CTCSS", "Access Tone", "TX Tone", "Tone Up", "PL Tone", "Encode")
    down = g("Downlink Tone", "TSQ", "RX Tone", "Tone Down", "Decode")
    up = "" if up.upper() in ("CSQ", "NONE", "OFF") else up       # CSQ = carrier squelch, no tone
    down = "" if down.upper() in ("CSQ", "NONE", "OFF") else down
    txt = ""
    if tmode in ("Tone", "TSQL", "DTCS", "Cross") or rtone or dcs:
        if tmode == "Tone":
            txt = "PL %.1f (send)" % rtone if rtone else ""
        elif tmode == "TSQL":
            txt = "PL %.1f (send + receive)" % (ctone or rtone or 0)
        elif tmode == "DTCS":
            txt = "DCS %03d%s" % (int(_num(dcs) or 0), " " + pol[:1] if pol else "")
        elif tmode == "Cross":
            txt = "cross %s: send %s, receive %s" % (g("CrossMode") or "", rtone or dcs, ctone or g("RxDtcsCode"))
    elif tmode and _num(tmode) and not up:
        up = tmode
    if not txt and (up or down):
        fmt = tone_word
        if up and down and up == down:
            txt = fmt(up) + " (send + receive)"
        else:
            txt = ", ".join(x for x in ((fmt(up) + " (send)") if up else "", (fmt(down) + " (receive)") if down else "") if x)
    # ---- digital details if the export has them ----
    dig = []
    for key, lab in (("dmrcolorcode", "CC"), ("colorcode", "CC"), ("dmrcc", "CC"), ("timeslot", "TS"), ("dmrtimeslot", "TS"), ("nac", "NAC"),
                     ("p25nac", "NAC"), ("dgid", "DG-ID"), ("ysfdgid", "DG-ID"), ("ran", "RAN"), ("dstarmodule", "module"),
                     ("talkgroups", "TG")):
        v = row.get(key)
        if v not in (None, "") and str(v).strip() not in ("", "0") and not any(d.startswith(lab + " ") for d in dig):
            dig.append("%s %s" % (lab, str(v).strip()))
    mode = g("Mode", "Modes", "Emission")
    for flag, nm in (("dmr", "DMR"), ("dstar", "D-STAR"), ("ysf", "Fusion"), ("p25", "P25"), ("nxdn", "NXDN")):
        if str(row.get(flag, "")).strip().lower() in ("yes", "true", "1", "y"):
            mode = (mode + " " + nm).strip()
    if mode.upper() in ("DV",):
        mode = "D-STAR"
    mode = " ".join(mode.split()) or ("FM" if not dig else "")
    call = g("Call", "Callsign", "Call Sign", "Name")
    loc = g("Location")
    city = g("Nearest City", "City", "Location Name", "Landmark") or (loc if loc and not loc.isdigit() else "")
    county = g("County")
    acc = g("Digital Access")
    if acc:
        m_ = mode.upper()
        dig.insert(0, ("color code " if "DMR" in m_ else "NAC " if "P-25" in m_ or "P25" in m_ else
                       "DG-ID " if "FUSION" in m_ else "node " if "ALLSTAR" in m_ else "access ") + acc)
    comment = g("Comment", "Notes", "Note", "Remarks")
    if not city and comment:                              # RepeaterBook's CHIRP export puts the place in the comment
        city = comment.split(",")[0].strip()[:30]
    lat, lon = _num(g("Lat", "Latitude")), _num(g("Long", "Lon", "Lng", "Longitude"))
    approx = False
    if lat is None or lon is None or (lat == 0 and lon == 0):
        lat = lon = None
        st_ = g("State", "ST", "State/Province")
        ll = (place_ll(city, st_) or place_ll(comment, st_) or gaz_county_ll(county, st_) or
              (RPT_COUNTIES.get(county.lower()) if not st_ or state_code(st_) == "CA" else None) or state_ll(st_))
        if ll:
            lat, lon, approx = ll[0], ll[1], True
    status = " · ".join(x for x in (g("Use"), g("Operational Status", "Op Status", "Status")) if x)
    return dict(out=out_f, inp=in_f, off=round(in_f - out_f, 4), tone_txt=txt, mode=mode, call=call.upper() if call else "",
                city=city, comment=comment, lat=lat, lon=lon, approx=approx, status=status, digital=", ".join(dig),
                raw={k: v for k, v in raw.items() if v not in (None, "")})


def load_repeaters():
    import csv
    try:
        mt = os.path.getmtime(RPT_CSV)
    except OSError:
        return []
    if _RPT_CACHE["mt"] == mt:
        return _RPT_CACHE["rows"]
    rows = []
    try:
        with open(RPT_CSV, encoding="utf-8-sig", errors="replace", newline="") as f:
            for raw in csv.DictReader(f):
                r = parse_row(raw)
                if r:
                    rows.append(r)
    except (OSError, csv.Error):
        rows = []
    seen, uniq = set(), []                               # the same machine listed twice
    for r in rows:
        k = (round(r["out"], 4), r["call"], round(r["inp"], 4), r["city"], r["tone_txt"], r["mode"])   # same call on several peaks is NOT a duplicate
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    _RPT_CACHE.update(mt=mt, rows=uniq)
    return uniq


def repeater_labels():
    """(MHz, label) for every repeater output and input - used by the scanner, packet monitor and band lookup."""
    out = []
    for r in load_repeaters():
        nm = (r["call"] or "repeater") + (" " + r["city"] if r["city"] else "")
        out.append((r["out"], nm[:30]))
        if abs(r["off"]) > 0.0001:
            out.append((r["inp"], (nm + " input")[:30]))
    return out



# Southern California repeater sites (mountaintops and towns) with exact spots. Everywhere else in the US uses the Census city and
# county list (downloaded with the map data). Good to a few miles - shown with "~".
RPT_PLACES = {
    "santiago peak": (33.711, -117.534), "sunset ridge": (34.208, -117.690), "otay mtn": (32.597, -116.840),
    "palomar mtn": (33.355, -116.850), "wrightwood": (34.360, -117.633), "rancho palos verdes": (33.744, -118.387),
    "mt wilson": (34.225, -118.065), "johnstone peak": (34.166, -117.755), "mt lukens": (34.268, -118.239),
    "san miguel mtn": (32.695, -116.940), "heaps peak": (34.235, -117.150), "crestline": (34.242, -117.286),
    "mt disappointment": (34.247, -118.106), "running springs": (34.208, -117.109), "big bear city": (34.261, -116.845),
    "mt harvard": (34.212, -118.077), "mt laguna": (32.870, -116.420), "pine cove": (33.755, -116.750),
    "silverado": (33.746, -117.636), "silvarado": (33.746, -117.636), "snow peak": (34.180, -117.040),
    "keller peak": (34.200, -117.060), "onyx peak": (34.190, -116.730), "toro peak": (33.523, -116.425),
    "santa rosa mtn": (33.538, -116.460), "santa anita ridge": (34.200, -118.030), "whittier hills": (33.980, -118.030),
    "baldwin hills": (34.005, -118.370), "hollywood hills": (34.120, -118.330), "cuyamaca peak": (32.947, -116.606),
    "blue ridge": (34.360, -117.680), "oak glen": (34.050, -116.950), "cactus city": (33.670, -115.990),
    "engineer springs": (32.720, -116.840), "woodson": (33.009, -116.970), "mt woodson": (33.009, -116.970),
    "el hongo": (32.470, -116.290), "lyons peak": (32.700, -116.760), "pleasants peak": (33.795, -117.605),
    "nebo hill": (32.770, -117.000), "woodson mtn": (33.009, -116.970), "mt san miguel": (32.695, -116.940),
    "sierra peak": (33.846, -117.655), "mt lee": (34.135, -118.318), "oat mtn": (34.330, -118.600), "gilman hot springs": (33.830, -116.990), "lytle creek": (34.250, -117.500),
    "mesa de pino": (32.300, -116.200), "san marcos peak": (33.130, -117.190), "bear rock": (33.150, -117.200),
    "red mtn": (33.400, -117.200), "mt palomar": (33.355, -116.850), "black mtn": (32.983, -117.117),
    "mt soledad": (32.840, -117.250), "monument peak": (32.890, -116.420), "laguna mtn": (32.870, -116.420),
    "san diego": (32.716, -117.161), "el cajon": (32.795, -116.962), "corona": (33.875, -117.566), "irvine": (33.684, -117.826),
    "palm springs": (33.830, -116.545), "poway": (32.963, -117.036), "redlands": (34.055, -117.183), "san marcos": (33.143, -117.166),
    "laguna beach": (33.542, -117.783), "riverside": (33.981, -117.376), "fullerton": (33.870, -117.925), "vista": (33.200, -117.243),
    "fallbrook": (33.376, -117.251), "chula vista": (32.640, -117.084), "la mesa": (32.768, -117.023), "temecula": (33.494, -117.148),
    "moreno valley": (33.937, -117.230), "pasadena": (34.148, -118.144), "glendale": (34.143, -118.255), "alpine": (32.835, -116.766),
    "lake elsinore": (33.668, -117.327), "hemet": (33.748, -116.972), "diamond bar": (34.029, -117.810), "upland": (34.098, -117.648),
    "catalina island": (33.390, -118.420), "burbank": (34.181, -118.309), "arcadia": (34.140, -118.035), "carlsbad": (33.158, -117.351),
    "oceanside": (33.196, -117.380), "tijuana": (32.515, -117.038), "newport beach": (33.619, -117.929), "orange": (33.788, -117.853),
    "fountain valley": (33.709, -117.954), "loma linda": (34.048, -117.261), "seal beach": (33.741, -118.105),
    "long beach": (33.770, -118.194), "pomona": (34.055, -117.750), "signal hill": (33.805, -118.168), "big bear lake": (34.244, -116.911),
    "downey": (33.940, -118.133), "el segundo": (33.919, -118.416), "victorville": (34.536, -117.291), "la canada": (34.207, -118.200),
    "hollywood": (34.098, -118.327), "escondido": (33.119, -117.086), "la jolla": (32.847, -117.274), "ramona": (33.042, -116.868),
    "mission hills": (32.750, -117.180), "coronado": (32.686, -117.183), "murrieta": (33.554, -117.214), "san clemente": (33.427, -117.612),
    "laguna woods": (33.610, -117.725), "pine valley": (32.820, -116.530), "san jacinto": (33.784, -116.959), "banning": (33.926, -116.876),
    "tustin": (33.746, -117.826), "costa mesa": (33.641, -117.919), "chino hills": (33.994, -117.759), "palm desert": (33.722, -116.374),
    "anaheim": (33.836, -117.914), "indio": (33.720, -116.216), "west covina": (34.069, -117.939), "san pedro": (33.736, -118.292),
    "cedarpines park": (34.250, -117.320), "yucca valley": (34.114, -116.432), "rosemead": (34.080, -118.073),
    "redondo beach": (33.849, -118.388), "inglewood": (33.962, -118.353), "hesperia": (34.426, -117.300), "sylmar": (34.308, -118.449),
    "lucerne valley": (34.444, -116.968), "phelan": (34.426, -117.572), "twentynine palms": (34.136, -116.054),
    "santa monica": (34.019, -118.491), "del mar": (32.959, -117.265), "valley center": (33.218, -117.034), "rainbow": (33.410, -117.148),
    "santee": (32.838, -116.974), "pauma valley": (33.303, -116.980), "lemon grove": (32.743, -117.031),
    "spring valley": (32.745, -116.998), "dana point": (33.467, -117.698), "canyon lake": (33.685, -117.273),
    "winchester": (33.707, -117.084), "trabuco canyon": (33.660, -117.590), "laguna": (33.600, -117.700), "idyllwild": (33.740, -116.719),
    "campo": (32.606, -116.469), "mission viejo": (33.600, -117.672), "huntington beach": (33.660, -117.999),
    "anaheim hills": (33.850, -117.750), "calimesa": (34.004, -117.062), "cathedral city": (33.780, -116.466),
    "yorba linda": (33.889, -117.813), "placentia": (33.872, -117.870), "avalon": (33.343, -118.328), "fontana": (34.092, -117.435),
    "chino": (34.012, -117.689), "buena park": (33.868, -117.998), "brea": (33.917, -117.900), "rialto": (34.106, -117.370),
    "cypress": (33.817, -118.037), "calexico": (32.679, -115.499), "thousand palms": (33.820, -116.390), "la mirada": (33.917, -118.012),
    "rancho cucamonga": (34.106, -117.593), "alta loma": (34.125, -117.590), "bellflower": (33.882, -118.117),
    "hacienda heights": (33.993, -117.969), "san bernardino": (34.108, -117.290), "lake arrowhead": (34.248, -117.189),
    "la puente": (34.020, -117.950), "harbor city": (33.790, -118.298), "brawley": (32.979, -115.530), "glendora": (34.136, -117.865),
    "lomita": (33.792, -118.315), "los angeles": (34.052, -118.244), "torrance": (33.836, -118.341), "gardena": (33.888, -118.309),
    "monterey park": (34.063, -118.123), "monrovia": (34.148, -117.999), "san gabriel": (34.096, -118.106), "altadena": (34.190, -118.131),
    "landers": (34.270, -116.400), "johnson valley": (34.430, -116.620), "ensenada": (31.867, -116.596), "culver city": (34.021, -118.396),
    "west hollywood": (34.090, -118.362), "brentwood": (34.052, -118.473), "westwood": (34.063, -118.445),
    "west los angeles": (34.045, -118.445), "pacific palisades": (34.048, -118.526), "la crescenta": (34.225, -118.240),
}
RPT_COUNTIES = {"los angeles": (34.05, -118.25), "san diego": (32.90, -116.90), "orange": (33.70, -117.80),
                "san bernardino": (34.20, -117.20), "riverside": (33.80, -116.80), "imperial": (32.85, -115.50)}


def place_ll(text, st=""):
    """Find a place inside a location like 'San Marcos - San Marcos Peak'. Looks in the Southern California site list (if the state is
    California or unknown), then the Census city list for the state, then the map's big-city list."""
    t = re.sub(r"\.|,\s*[a-z]{2}\b|\bmountain\b", lambda m: "mtn" if m.group(0).lower() == "mountain" else "", (text or "").lower()).strip()
    t = re.sub(r"\bmt\.? ", "mt ", t)
    parts = [p.strip() for p in re.split(r"\s+-\s+|/|\(|\)", t) if p.strip()]
    here = not st or state_code(st) == "CA"
    for p in parts[::-1] + [t]:                              # the site after " - " is the more exact spot
        if here and p in RPT_PLACES:
            return RPT_PLACES[p]
    best = max((k for k in RPT_PLACES if k in t), key=len, default=None) if here else None
    if best:
        return RPT_PLACES[best]
    if st:
        for p in parts[::-1] + [t]:
            ll = gaz_place_ll(p, st)
            if ll:
                return ll
    c = max((c for c in CITIES if c[0].lower() in t), key=lambda c: len(c[0]), default=None)
    return (c[1], c[2]) if c else None


MODE_SHORT = [("AllStar", "ASL"), ("EchoLink", "EL"), ("WIRES-X", "WX"), ("Fusion", "YSF"), ("P-25", "P25"), ("DSTAR", "D-STAR")]


def mode_short(m):
    for a, b in MODE_SHORT:
        m = m.replace(a, b)
    return " ".join(m.split())


RPT_BANDS = [("ALL", 0, 99999), ("2m", 144, 148), ("1.25m", 219, 225), ("70cm", 420, 450), ("6m", 50, 54), ("10m", 28, 30)]


RPT_WEB_FRESH = 86400          # the saved web list counts as fresh for a day; after that we ask the internet again


def rptr_web_rows():
    j = read_json(HH_CACHE) or {}
    return [r for r in (hh_row(x) for x in j.get("rows", [])) if r]


class RptWeb:
    """Asks the internet for the repeater list in the background, so the screen never freezes.
    state: idle / loading / live (just downloaded) / saved (a copy under a day old) / stale (internet down, older copy) / none"""

    def __init__(self):
        self.rows, self.state, self.err, self.t = [], "idle", "", 0
        info = hh_cache_info()
        if info:
            try:
                self.rows, self.t, self.state = rptr_web_rows(), info[1], "saved"
            except Exception:
                self.rows = []

    def start(self, force=False):
        if self.state == "loading":
            return False
        info = hh_cache_info()
        if not force and info and self.rows and time.time() - info[1] < RPT_WEB_FRESH:
            return False                                   # checked within the last day
        self.state, self.err = "loading", ""

        def run():
            try:
                hh_fetch()
                rows = rptr_web_rows()
                self.rows, self.t = rows, time.time()
                self.state = "live"
            except Exception as ex:
                self.err = str(ex)[:90]
                self.state = "stale" if self.rows else "none"
        threading.Thread(target=run, daemon=True).start()
        return True


def rptr_merge(web_rows, offline_rows):
    """The web list is the main list. Your offline RepeaterBook file fills in bands the web list does not have
    (6 m, 10 m), and takes over completely when there is no web list at all."""
    if web_rows:
        return web_rows + [r for r in offline_rows if rpt_band(r["out"]) not in ("2m", "70cm", "1.25m")]
    return offline_rows


RPT_OFFLINE_HELP = """HOW TO GET REPEATER DATA FOR USE WITHOUT INTERNET

This screen looks on the internet first. If the internet is down it uses a copy saved on
this laptop, and after that your own RepeaterBook file. Do one of these BEFORE you leave.

EASIEST: LET THE APP SAVE IT (2 m, 220 and 70 cm, all of North America)
  1. Connect the laptop to Wi-Fi or your phone's hotspot.
  2. Open Repeaters Near Me (PLANNING, then 4). It downloads the list by itself, and keeps a
     copy at %(cache)s.
  3. Wait until the line at the bottom says "downloaded" with today's date.
     Press W any time to download again. The copy is refreshed once a day when you're online.
  4. That's it. With no internet the screen says "Using the saved web list from <date>" and works the same.
  The same saved list feeds the Repeater Trip Planner.

MORE DETAIL: A REPEATERBOOK FILE (adds 6 m and 10 m, counties, digital modes)
  1. On another device, or this laptop, go to repeaterbook.com and search your area
     (pick the state and county, or "Proximity"). You may need a free account to export.
  2. Choose the bands you want, then use the CSV export. The CHIRP format works too.
  3. Save the file in your Downloads folder.
  4. Open Repeaters Near Me. It imports the newest file by itself, or press I.
  The copy stays on this laptop at %(csv)s. Export again whenever you want it updated.

ANOTHER WAY: FROM CHIRP
  1. In CHIRP choose File > Import from data source (or Radio > Import from data source) and pick RepeaterBook.
  2. Choose your area and import it, then File > Save As and pick the CSV type.
  3. Put that file in Downloads and press I here.

TIPS
  - Heading to another state? The web list already covers all of North America. A
    RepeaterBook file only covers what you searched for.
  - The distance uses your GPS position, or the home position when there's no fix.
  - A "~" before a distance means the spot is the town, not the exact tower.
  - Repeater data changes. Check it on the air or with the owner's page when it matters.
"""

class RepeaterScreens:
    def repeater_screen(self):
        scr = self.scr
        bi, sort_by, sel = 0, "dist", 0
        ls = Listener()
        sink = pick_output(settings().get("listen_sink"))
        note = ""
        newer = find_export()
        if newer:
            try:
                n = import_export(newer)
                note = "Imported %d repeaters from %s" % (n, os.path.basename(newer))
            except OSError as ex:
                note = "Could not import %s: %s" % (os.path.basename(newer), ex)
        web = RptWeb()
        web.start()
        prev_ws = web.state
        merged = (None, [])
        try:
            while True:
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                t = " REPEATERS NEAR ME "
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                lat, lon, src = self.watch.loc
                if lat is None:
                    lat, lon = settings()["home"]
                    src = "home"
                offr = load_repeaters()
                mk = (id(web.rows), id(offr))
                if merged[0] != mk:
                    merged = (mk, rptr_merge(web.rows, offr))
                allr = merged[1]
                if web.state != prev_ws:
                    if prev_ws == "loading":
                        note = {"live": "Downloaded the latest list from the internet (%d repeaters)" % len(web.rows),
                                "stale": "Couldn't reach the internet, so this is the saved copy from %s" % time.strftime("%b %d", time.localtime(web.t)),
                                "none": "Couldn't reach the internet%s" % (", so this is your offline file" if offr else " and there is no saved copy - press H for how to get one")
                                }.get(web.state, "")
                    prev_ws = web.state
                bn, blo, bhi = RPT_BANDS[bi]
                rows = [r for r in allr if blo <= r["out"] <= bhi]
                for r in rows:
                    if r["lat"] is not None:
                        r["dist"] = hav(lat, lon, r["lat"], r["lon"]) / 1.609
                        r["brg"] = bearing(lat, lon, r["lat"], r["lon"])
                    else:
                        r["dist"], r["brg"] = None, None
                rows.sort(key=(lambda r: (r["dist"] is None, r["dist"] or 0, r["out"])) if sort_by == "dist" else (lambda r: r["out"]))
                meta = read_json(RPT_META) or {}
                srctag = ("checking internet..." if web.state == "loading" and not web.rows else
                          "web list" if web.rows and web.state in ("live", "saved") else
                          "saved web list" if web.rows else "offline file" if offr else "no data")
                info = "%d repeaters · %s · sorted by %s · from your %s position · %s" % (
                    len(rows), bn if bn != "ALL" else "all bands", "distance" if sort_by == "dist" else "frequency", src, srctag)
                self.put(2, 3, info[: w - 6], self.cp(9) | curses.A_BOLD)
                if ls.running():
                    lt = "♪ LISTENING %.4f  → %s   [Enter] stop" % (ls.freq, sink_label(sink))
                    self.put(2, w - len(lt) - 4, lt, self.cp(25) | curses.A_BOLD | curses.A_REVERSE)
                view = h - 9
                hdr = "  %-11s %-9s %-9s %-26s %-12s %-8s %s" % ("DISTANCE", "OUTPUT", "OFFSET", "TONE", "MODE", "CALL", "LOCATION")
                self.put(3, 2, hdr[: w - 4], self.cp(13) | curses.A_BOLD)
                if not allr:
                    if web.state == "loading":
                        lines = ["Checking the internet for repeaters...", "",
                                 "It downloads one list for all of North America (a few MB), then keeps a copy on this laptop",
                                 "so it works with no internet later."]
                    else:
                        lines = ["No repeater list yet, and the internet isn't answering.", "",
                                 "Connect to the internet and press W - it downloads the list and saves a copy for offline use.",
                                 "Or put a RepeaterBook CSV in your Downloads folder and press I.", "",
                                 "Press H for step-by-step instructions."]
                    for i, l in enumerate(lines):
                        self.put(6 + i, 6, l, self.cp(11) if i else self.cp(9) | curses.A_BOLD)
                sel = max(0, min(sel, len(rows) - 1))
                first = max(0, sel - view + 1)
                for i, r in enumerate(rows[first: first + view]):
                    k = first + i
                    d = ("%s%5.1f mi %-2s" % ("~" if r["approx"] else " ", r["dist"], compass(r["brg"]))) if r["dist"] is not None else "   ?"
                    off = "simplex" if abs(r["off"]) < 0.0001 else ("%+.3f" % r["off"]) if abs(r["off"]) < 10 else "in %.3f" % r["inp"]
                    line = "  %-11s %-9s %-9s %-26s %-12s %-8s %s" % (d, "%.4f" % r["out"], off, tone_text(r, True)[:26], mode_short(r["mode"])[:12],
                                                                    r["call"][:8], r["city"])
                    down = re.search(r"off|down|out of service|test", r["status"] or "", re.I)
                    at = (self.cp(13) | curses.A_BOLD) if k == sel else self.cp(10) if down else \
                        (self.cp(25) | curses.A_BOLD) if ls.running() and abs(ls.freq - r["out"]) < 0.0001 else self.cp(11)
                    self.put(4 + i, 2, line[: w - 4].ljust(w - 4), at)
                if web.state == "loading":
                    src_line = "Checking the internet for the latest list..." + (" (showing the saved copy meanwhile)" if web.rows else "")
                elif web.rows and web.state == "live":
                    src_line = "Source: the internet (HearHam.com), downloaded just now and saved for offline use"
                elif web.rows and web.state == "saved":
                    src_line = "Source: web list (HearHam.com), downloaded %s. Fresh enough, so no new download." % ago(time.time() - web.t)
                elif web.rows:
                    src_line = "No internet. Using the saved web list from %s (HearHam.com)" % time.strftime("%b %d", time.localtime(web.t))
                elif offr:
                    src_line = "No web list yet. Using your offline RepeaterBook file%s. Press W online to save the web list." % (
                        (", imported %s" % ago(time.time() - meta["t"])) if meta.get("t") else "")
                else:
                    src_line = "No repeater data. Press W (online) or H for help."
                if offr and (web.rows is None or not web.rows or any(rpt_band(r["out"]) not in ("2m", "70cm", "1.25m") for r in offr)):
                    src_line += "  ·  RepeaterBook.com"
                src_line += "  ·  ~ = the town, not the exact site"
                self.put(h - 4, max(2, (w - len(src_line)) // 2), src_line[: w - 4], self.cp(10))
                msg = note or (self.msg if self.msg and time.time() - self.msg_t < 6 else "")
                if ls.rtl and not ls.running() and ls.problem():
                    msg = ls.err
                    ls.stop()
                if msg:
                    self.put(h - 3, max(2, (w - len(msg)) // 2), msg[: w - 4], self.cp(9) | curses.A_BOLD)
                self.screen_footer("[↑↓] pick  [Enter] details  [L] listen  [B] band  [S] sort  [W] web  [I] import  [H] offline help  [A] sound")
                scr.refresh()
                ch = scr.getch()
                if ch == -1:
                    continue
                note = ""
                if ch in (ord("x"), ord("X")) or (ch == 27 and not self.tabscreen):
                    break
                if self.screen_nav(ch):
                    break
                if ch == curses.KEY_UP:
                    sel -= 1
                elif ch == curses.KEY_DOWN:
                    sel += 1
                elif ch == curses.KEY_PPAGE:
                    sel -= view
                elif ch == curses.KEY_NPAGE:
                    sel += view
                elif ch in (ord("b"), ord("B")):
                    bi, sel = (bi + 1) % len(RPT_BANDS), 0
                elif ch in (ord("s"), ord("S")):
                    sort_by, sel = ("freq" if sort_by == "dist" else "dist"), 0
                elif ch in (ord("i"), ord("I")):
                    newer = find_export()
                    cands = sorted([p for pat in (HOME + "/Downloads/*.csv", HOME + "/Desktop/*.csv") for p in glob.glob(pat)
                                    if looks_like_repeaters(p)], key=os.path.getmtime, reverse=True)
                    if not cands:
                        note = "No repeater CSV found in Downloads"
                    else:
                        try:
                            n = import_export(newer or cands[0])
                            note = "Imported %d repeaters from %s" % (n, os.path.basename(newer or cands[0]))
                        except OSError as ex:
                            note = "Could not import: %s" % ex
                elif ch in (ord("w"), ord("W")):
                    note = "Checking the internet..." if web.start(force=True) else "Already checking the internet..."
                elif ch in (ord("h"), ord("H")):
                    self._view_text("OFFLINE REPEATER DATA", RPT_OFFLINE_HELP % dict(cache=HH_CACHE.replace(HOME, "~"), csv=RPT_CSV.replace(HOME, "~")))
                elif ch in (ord("a"), ord("A")):
                    names, _ = audio_outputs()
                    if names:
                        cur = names.index(sink) if sink in names else -1
                        sink = names[(cur + 1) % len(names)]
                        save_settings(listen_sink=sink)
                        note = "Sound now goes to: " + sink_label(sink)
                        if ls.running():
                            ls.start(ls.freq, "fm", settings().get("scan_gain", 40.0), settings().get("listen_squelch", 0), sink)
                elif ch in (ord("l"), ord("L")) and rows:
                    r = rows[sel]
                    if ls.running() and abs(ls.freq - r["out"]) < 0.0001:
                        ls.stop()
                        note = "Stopped listening"
                    else:
                        ls.stop()
                        busy = sdr_users()
                        if busy:
                            note = "The SDR is busy (%s) - stop that first" % ", ".join(busy)
                        elif ls.start(r["out"], listen_mode(r["out"]), settings().get("scan_gain", 40.0),
                                      settings().get("listen_squelch", 0), sink):
                            note = "Listening to %s %.4f%s" % (r["call"], r["out"],
                                                              " - it's digital only, so you'll hear data noise, not voice" if re.search(r"DMR|DSTAR|D-STAR|Fusion|P-?25|NXDN", r["mode"], re.I) and not re.search(r"\bFM\b", r["mode"]) else "")
                        else:
                            note = ls.err
                elif ch in (10, 13, curses.KEY_ENTER) and rows:
                    if ls.running():
                        ls.stop()
                        note = "Stopped listening"
                        continue
                    r = rows[sel]
                    lines = ["Output (you listen):  %.4f MHz" % r["out"],
                             "Input (you transmit): %.4f MHz   (%s)" % (r["inp"], "simplex" if abs(r["off"]) < 0.0001 else "offset %+.3f MHz" % r["off"]),
                             "Tone:                 %s" % tone_text(r),
                             "Mode:                 %s%s" % (r["mode"] or "FM", ("   " + r["digital"]) if r["digital"] else ""),
                             "Call sign:            %s" % (r["call"] or "-"),
                             "Location:             %s" % (r["city"] or "-"),
                             "Distance:             %s" % (("%s%.1f miles %s" % ("about " if r["approx"] else "", r["dist"], compass(r["brg"])))
                                                           if r["dist"] is not None else "unknown"),
                             "Status:               %s" % (r["status"] or "-")]
                    v, why, _ = privileges(r["inp"])
                    lines.append("Your license:         %s" % ("OK to transmit on the input" if v == "yes" else why[0]))
                    if r["comment"]:
                        lines += ["", "Notes: " + r["comment"]]
                    lines += ["", "Everything in the export:"] + ["  %s: %s" % (k, v) for k, v in r["raw"].items()]
                    lines += ["", "Data courtesy of RepeaterBook.com.  Press L on the list to listen."]
                    self._view_text("%s  %.4f" % (r["call"] or "REPEATER", r["out"]), "\n".join(lines))
        finally:
            ls.stop()


# ---------- lock screen / login (an old-terminal style login) ----------
# Passwords are kept as salted SHA-256 hashes, never as plain text. None = no password.
LOCK_SALT = "gobag-lock-v1:"
LOCK_ACCOUNTS = {
}
LOCK_IDLE = 300                                     # auto lock after 5 idle minutes


def lock_hash(pw):
    import hashlib
    return hashlib.sha256((LOCK_SALT + pw).encode()).hexdigest()



def lock_has_accounts():
    return bool(LOCK_ACCOUNTS) or bool(settings().get("lock_accounts"))


def lock_hash_new(pw):
    """New passwords: PBKDF2-SHA256 with a random salt per account."""
    import hashlib, secrets
    salt = secrets.token_hex(16)
    return "pbkdf2$200000$%s$%s" % (salt, hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200000).hex())


def lock_check(want, pw):
    import hashlib, hmac
    if want.startswith("pbkdf2$"):
        try:
            _, n, salt, h = want.split("$")
            got = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(n)).hex()
        except ValueError:
            return False
        return hmac.compare_digest(got, h)
    return hmac.compare_digest(lock_hash(pw), want)


def lock_ok(user, pw):
    accts = dict(LOCK_ACCOUNTS)
    accts.update({k.lower(): v for k, v in (settings().get("lock_accounts") or {}).items()})
    u = (user or "").strip().lower()
    if u not in accts:
        lock_hash(pw)                                # same work either way
        return False
    want = accts[u]
    return (pw == "") if want is None else lock_check(want, pw)


def lock_setup_tmux():
    """Tell the tab system how to lock: every tab, after LOCK_IDLE seconds idle (if auto lock is on)."""
    if not tabs_on():
        return
    cmd = "%s %s --lock" % (shlex.quote(sys.executable), shlex.quote(os.path.abspath(__file__)))
    tmux("set", "-g", "lock-command", cmd)
    tmux("set", "-g", "lock-after-time", str(LOCK_IDLE if settings().get("saver", True) and lock_has_accounts() else 0))


def login_screen(scr, boot=False):
    """A login window in the middle of the screen. Blocks until someone logs in. Ctrl+C / Ctrl+Z do nothing here."""
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    curses.raw()
    curses.noecho()
    scr.keypad(True)
    scr.timeout(500)
    if curses.has_colors():
        curses.start_color()
        try:
            apply_theme(settings().get("theme") if settings().get("theme") in THEMES else "green")
        except curses.error:
            pass
    cp = (lambda n: curses.color_pair(n)) if curses.has_colors() else (lambda n: 0)
    B = curses.A_BOLD
    host = socket.gethostname()
    saved = (settings().get("lock_user") or DEFAULT_USER).strip()       # remembered username
    field, user, pw, fails, wait_until = "pw", saved, "", 0, 0
    status, status_bad = ("Session locked - log in to continue" if not boot else "Please log in"), False

    def put(y, x, t, a=0):
        try:
            scr.addstr(y, x, t, a)
        except curses.error:
            pass

    while True:
        scr.erase()
        h, w = scr.getmaxyx()
        logo, gbc, iname = [], [], None
        for nm in ("logo100", "logo76", "logo56"):               # the real artwork, as big as the screen allows
            aw, ar = art_size(nm)
            for banner_on in (True, False):
                if iname is None and aw + 8 <= w - 2 and ar + 2 + (7 if banner_on else 1) + 15 <= h - 1:
                    iname = nm
                    gbc = banner4("GO BAG COMMAND") if banner_on else []
        gimg = None
        for banner_on in (True, False):                          # smooth picture when the terminal can show it: logo and DOS banner about the same width
            fit = GFX.size("logo", min(w - 14, 52 if banner_on else 100), h - 1 - 2 - (7 if banner_on else 1) - 15)
            if gimg is None and fit:
                gimg, gbc = fit, (banner4("GO BAG COMMAND") if banner_on else [])
        if gimg:
            iname = "gfx"
        if iname is None:
            if h >= 31 and w >= 40:
                logo = hrl_logo(False)
            elif h >= 24 and w >= 34:
                logo = hrl_badge()
        iw, ih = (gimg if iname == "gfx" else art_size(iname)) if iname else (0, 0)
        lw = max([r[0] for r in logo] + [len(r) for r in gbc] + [14, iw])
        bw = max(56, lw + 8)
        bw = min(bw, w - 2)
        rows = (ih + 2 if iname else len(logo)) + (len(gbc) + 1 if gbc else 0) + (15 if (len(logo) < 13 and not iname) else 14)
        x0, y0 = max(0, (w - bw) // 2), max(0, (h - rows) // 2)
        fa = cp(12) | B
        put(y0, x0, "╔" + "═" * (bw - 2) + "╗", fa)
        for r in range(1, rows - 1):
            put(y0 + r, x0, "║" + " " * (bw - 2) + "║", fa)
        put(y0 + rows - 1, x0, "╚" + "═" * (bw - 2) + "╝", fa)
        y = y0 + 2
        if iname == "gfx":
            GFX.queue("logo", y, x0 + (bw - iw) // 2, iw, ih)
            y += ih + 1
        elif iname:
            draw_img(put, iname, y, x0 + (bw - iw) // 2)
            t = "FROM BUB'S GARAGE"
            put(y + ih + 1, x0 + (bw - len(t)) // 2, t, cp(11) | B)
            y += ih + 2
        elif logo:
            draw_art(put, logo, y, x0 + 1, bw - 2)
            y += len(logo)
        if gbc:
            y += 1
            for i, r in enumerate(gbc):
                put(y + i, x0 + (bw - len(r)) // 2, r, cp(1 + i % 5) | B)
            y += len(gbc)
        else:
            t = "G O   B A G   C O M M A N D"
            put(y, x0 + (bw - len(t)) // 2, t, cp(1) | B)
            y += 1
        if iname == "gfx":
            pass
        elif len(logo) < 13 and not iname:
            sub = "═══ by Hamer Radio Labs ═══"
            put(y, x0 + (bw - len(sub)) // 2, sub, cp(11))
            y += 2
        else:
            y += 1
        put(y, x0 + 1, "─" * (bw - 2), cp(10))
        title = " SYSTEM LOCKED " if not boot else " LOGIN "
        put(y, x0 + (bw - len(title)) // 2, title, cp(9) | B)
        y += 2
        fw = min(28, bw - 22)
        fx = x0 + (bw - (12 + fw + 2)) // 2
        blink = int(time.time() * 2) % 2 == 0
        waiting = time.time() < wait_until
        for lab, key, val in (("Username", "user", user), ("Password", "pw", "*" * len(pw))):
            act = field == key and not waiting
            put(y, fx, ("► " if act else "  ") + lab + ":", (cp(9) | B) if act else cp(11))
            box = (" " + val + ("_" if act and blink else " ")).ljust(fw)[-fw:] if len(val) + 2 > fw else (" " + val + ("_" if act and blink else " ")).ljust(fw)
            put(y, fx + 12, "[" + box + "]", (cp(13) | B) if act else cp(10))
            y += 2
        if waiting:
            status, status_bad = "Too many tries - wait %d seconds" % (wait_until - time.time() + 1) if fails % 5 == 0 else "Login incorrect", True
        sy = y
        put(y, x0 + (bw - len(status)) // 2, status, (cp(17) | B) if status_bad else cp(11))
        y += 2
        hint = "Enter log in   Tab change user"
        put(y, x0 + (bw - len(hint)) // 2, hint, cp(10))
        foot = "%s   ·   %s" % (host, time.strftime("%a %b %d  %H:%M:%S"))
        put(min(h - 1, y0 + rows + 1), max(0, (w - len(foot)) // 2), foot, cp(10))
        scr.refresh()
        GFX.flush()
        try:
            k = scr.get_wch()
        except curses.error:
            continue
        if waiting:
            continue
        if status_bad and not waiting and k not in ("\n", "\r", curses.KEY_ENTER):
            status, status_bad = "Please log in", False
        if k in ("\t", curses.KEY_DOWN, curses.KEY_UP, curses.KEY_BTAB):
            field = "pw" if field == "user" else "user"
        elif k in ("\n", "\r", curses.KEY_ENTER):
            if field == "user":
                if user.strip():
                    field = "pw"
                continue
            if lock_ok(user, pw):
                last = settings().get("last_login") or {}
                ch = dict(last_login={"when": time.strftime("%a %b %d %H:%M"), "user": user.strip()})
                if user.strip().lower() != "admin":          # remember the main account, never the no-password one
                    ch["lock_user"] = user.strip().upper()
                save_settings(**ch)
                status, status_bad = "Welcome, %s%s" % (user.strip().upper() if user.strip().lower() != "admin" else "admin",
                                                       ("  ·  last login %s" % last["when"]) if last.get("when") else ""), False
                put(sy, x0 + 1, " " * (bw - 2), 0)
                put(sy, x0 + (bw - len(status)) // 2, status, cp(9) | B)
                put(sy + 2, x0 + 1, " " * (bw - 2), 0)
                scr.refresh()
                time.sleep(0.9)
                return user.strip()
            fails += 1
            pw, field = "", "pw"
            status, status_bad = "Login incorrect", True
            wait_until = time.time() + (30 if fails % 5 == 0 else 2)
        elif k in ("\x7f", "\x08", curses.KEY_BACKSPACE):
            if field == "user":
                user = user[:-1]
            else:
                pw = pw[:-1]
        elif k == "\x15":                            # Ctrl+U clears the field
            if field == "user":
                user = ""
            else:
                pw = ""
        elif k == "\x1b":
            user, pw, field = saved, "", "pw"
        elif isinstance(k, str) and k.isprintable() and len(k) == 1:
            if field == "user" and len(user) < 32:
                user += k
            elif field == "pw" and len(pw) < 64:
                pw += k


def run_lock(boot=False):
    """--lock: the tab system runs this to lock every tab; the start script runs it (with --boot) before the menu."""
    if boot and not settings().get("login_at_start", True):
        return 0
    if not lock_has_accounts():                      # nobody has made a login yet (first run): nothing to lock
        return 0
    for s in (signal.SIGINT, signal.SIGTSTP, signal.SIGQUIT):
        try:
            signal.signal(s, signal.SIG_IGN)
        except (OSError, ValueError):
            pass
    try:
        curses.wrapper(lambda scr: login_screen(scr, boot))
    except Exception:
        try:
            open(LOG, "a").write(time.strftime("%Y-%m-%d %H:%M:%S ") + traceback.format_exc())
        except OSError:
            pass
    return 0


































# ---------- weekly weather export for the packet node BBS (receive-only, no internet) ----------
# Sources: APRS weather stations (heard by radio or SDR, never transmitted to), NOAA Weather Radio SAME alerts (SDR),
# forecasts already in Pat's Winlink inbox, and sun/moon times worked out on the laptop.
WXLOG = GB + "/aprs-wx.jsonl"                 # every APRS weather report heard (by the menu or by an export)
SAMELOG = GB + "/same-alerts.jsonl"           # every NOAA SAME header heard (Weather Alerts or an export)
WX_LOCK = HOME + "/.cache/gobag-wxexport.lock"
WX_DEFAULTS = dict(wx_aprs_km=60, wx_export_dir="the packet node/weather", wx_aprs_min=10, wx_noaa_min=3, wx_days=7)
SAME_COUNTIES = {"06073": "San Diego County", "06065": "Riverside County", "06059": "Orange County", "06025": "Imperial County",
                 "06071": "San Bernardino County", "06037": "Los Angeles County", "06111": "Ventura County",
                 "06083": "Santa Barbara County", "06029": "Kern County", "06027": "Inyo County"}
_WXF = {"c": 3, "s": 3, "g": 3, "t": 3, "r": 3, "p": 3, "P": 3, "h": 2, "b": 5, "L": 3, "l": 3, "#": 3}


def wxs(k):
    return settings().get(k, WX_DEFAULTS[k])


def _wxnum(v):
    v = v.strip()
    if not v or set(v) <= set(". "):
        return None
    try:
        return int(v)
    except ValueError:
        return None


def aprs_wx_fields(tail):
    """Read the weather letters (g005t072r000p012P004h55b10142...) from the start of tail."""
    out, i = {}, 0
    while i < len(tail):
        k = tail[i]
        n = _WXF.get(k)
        if not n or k in out:
            break
        v = tail[i + 1:i + 1 + n]
        if len(v) < n or not re.match(r"^(-?\d+|[. ]+)$", v):
            if k == "t" and re.match(r"^-\d$", tail[i + 1:i + 3]):        # t-5 written short
                v, n = tail[i + 1:i + 3], 2
            else:
                break
        out[k] = _wxnum(v)
        i += 1 + n
    return out


def aprs_wx(info, dest=""):
    """Weather from one APRS packet -> dict(lat, lon, wx={...}) or None. Never sends anything."""
    if not info:
        return None
    if info[0] == "_" and len(info) > 9:                  # positionless weather report (_MMDDHHMM...)
        f = aprs_wx_fields(info[9:])
        return dict(lat=None, lon=None, wx=f) if f else None
    pos = aprs_position(info, dest)
    if not pos or pos.get("sym", "  ")[1:] != "_":
        return None
    t = info[0]
    body = info[1:] if t in "!=" else info[8:] if t in "/@" else ""
    f = {}
    if body and not body[0].isdigit() and len(body) >= 13:   # compressed position: wind is in the c/s bytes
        c, s = body[10], body[11]
        if c != " " and 0 <= ord(c) - 33 <= 89:
            f["c"] = (ord(c) - 33) * 4
            f["s"] = round((1.08 ** (ord(s) - 33) - 1) * 1.15078)
        f.update(aprs_wx_fields(body[13:]))
    else:
        com = pos.get("comment", "")
        m = re.match(r"^(\d{3}|\.{3}| {3})/(\d{3}|\.{3}| {3})", com)
        if m:
            f["c"], f["s"] = _wxnum(m.group(1)), _wxnum(m.group(2))
            com = com[7:]
        f.update(aprs_wx_fields(com))
    return dict(lat=pos["lat"], lon=pos["lon"], wx=f) if f else None


def wx_note(src, dest, info, how="radio"):
    """Log an APRS weather report if this packet carries one."""
    try:
        r = aprs_wx(info, dest)
    except Exception:
        return
    if not r:
        return
    try:
        os.makedirs(GB, exist_ok=True)
        with open(WXLOG, "a") as fh:
            fh.write(json.dumps(dict(t=round(time.time()), call=src, lat=r["lat"], lon=r["lon"], wx=r["wx"], how=how)) + "\n")
    except OSError:
        pass


def same_note(line, freq, how="alert monitor"):
    m = ZC.search(line)
    if not m:
        return None
    org, ev, locs, dur, iss, stn = m.groups()
    a = dict(t=round(time.time()), org=org, code=ev, locs=[l for l in locs.split("-") if l], purge=dur, issued=iss,
             stn=stn.strip(), freq=freq, how=how)
    try:
        os.makedirs(GB, exist_ok=True)
        with open(SAMELOG, "a") as fh:
            fh.write(json.dumps(a) + "\n")
    except OSError:
        pass
    return a


def jsonl(path, since):
    out = []
    for l in read_lines(path, 200000):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        if d.get("t", 0) >= since:
            out.append(d)
    return out


def prune_jsonl(path, keep_days=30):
    cut = time.time() - keep_days * 86400
    rows = [l for l in read_lines(path, 500000) if l.strip() and (json.loads(l).get("t", 0) if l.strip().startswith("{") else 0) >= cut]
    try:
        with open(path + ".tmp", "w") as fh:
            fh.write("".join(r if r.endswith("\n") else r + "\n" for r in rows))
        os.replace(path + ".tmp", path)
    except OSError:
        pass


def iso(t):
    import datetime
    return datetime.datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")


def my_position():
    st = settings()
    if st.get("lastfix"):
        return st["lastfix"][0], st["lastfix"][1], "GPS (last fix)"
    if st.get("home"):
        return st["home"][0], st["home"][1], "home location setting"
    return None, None, "unknown"


def miles(a, b, c, d):
    r = math.radians
    h = math.sin(r(c - a) / 2) ** 2 + math.cos(r(a)) * math.cos(r(c)) * math.sin(r(d - b) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(min(1, h)))


def same_times(a):
    """SAME issue time JJJHHMM (UTC day-of-year) + purge HHMM -> (start, end) epoch seconds."""
    try:
        iss, pur = a["issued"], a["purge"]
        y0 = time.gmtime(a["t"]).tm_year
        start = min((calendar.timegm((y, 1, 1, int(iss[3:5]), int(iss[5:7]), 0)) + (int(iss[:3]) - 1) * 86400
                     for y in (y0 - 1, y0, y0 + 1)), key=lambda s_: abs(s_ - a["t"]))      # the year nearest to when it was heard
        return start, start + int(pur[:2]) * 3600 + int(pur[2:]) * 60
    except (KeyError, ValueError, TypeError):
        return None, None


def same_area(locs):
    names = []
    for l in locs:
        if len(l) == 6 and l.isdigit():
            if l[1:] == "00000":
                names.append("all of the US")
            elif l[3:] == "000":
                names.append("state %s (all counties)" % l[1:3])
            else:
                names.append(same_county_name(l[1:]) + ("" if l[0] == "0" else " (part)"))
    return ", ".join(dict.fromkeys(names)) or None


# ----- NWS-style forecast text (Zone Forecast: ".TONIGHT...Clear. Lows 45 to 50.") -> forecast rows
_DAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]


def parse_forecast(text, issued_t, source):
    import datetime
    rows, base = {}, datetime.date.fromtimestamp(issued_t)
    for m in re.finditer(r"^\s*\.([A-Z][A-Z ]+?)\.\.\.(.+?)(?=^\s*\.[A-Z][A-Z ]+?\.\.\.|^\s*\$\$|\Z)", text, re.M | re.S):
        name, body = m.group(1).strip().upper(), " ".join(m.group(2).split())
        night = "NIGHT" in name or name in ("TONIGHT", "OVERNIGHT", "THIS EVENING")
        if name.startswith(("TODAY", "THIS AFTERNOON", "REST OF TODAY")) or name in ("TONIGHT", "OVERNIGHT", "THIS EVENING"):
            d = base
        else:
            day = next((dn for dn in _DAYS if name.startswith(dn)), None)
            if not day:
                continue
            ahead = (_DAYS.index(day) - base.weekday()) % 7 or 7
            d = base + datetime.timedelta(days=ahead)
            if "NIGHT" in name and name.startswith(day):
                pass
        r = rows.setdefault(d.isoformat(), dict(date=d.isoformat(), hi_f=None, lo_f=None, conditions=None, rain_pct=None,
                                                wind=None, source=source))
        nums = lambda pat: [int(x) for x in re.findall(r"-?\d+", pat)]
        hi = re.search(r"\bhighs? (?:around |near |in the (?:lower |mid |upper )?)?(-?\d+)(?:s)?(?: to (-?\d+))?", body, re.I)
        lo = re.search(r"\blows? (?:around |near |in the (?:lower |mid |upper )?)?(-?\d+)(?:s)?(?: to (-?\d+))?", body, re.I)
        if hi and r["hi_f"] is None:
            v = nums(hi.group(0))
            r["hi_f"] = round(sum(v) / len(v)) + (5 if re.search(r"in the [a-z ]*\d+s", hi.group(0)) else 0)
        if lo and r["lo_f"] is None:
            v = nums(lo.group(0))
            r["lo_f"] = round(sum(v) / len(v)) + (5 if re.search(r"in the [a-z ]*\d+s", lo.group(0)) else 0)
        pc = re.search(r"chance of (?:rain|showers|precipitation|thunderstorms)[a-z ]* (\d+) percent", body, re.I)
        if pc:
            r["rain_pct"] = max(r["rain_pct"] or 0, int(pc.group(1)))
        wd = re.search(r"([A-Za-z ]*winds? [^.]+)\.", body)
        if wd and not (night and r["wind"]):
            r["wind"] = r["wind"] or wd.group(1).strip()
        first = body.split(".")[0].strip()
        if first and not night and not r["conditions"]:
            r["conditions"] = first
        elif first and r["conditions"] is None:
            r["conditions"] = "Night: " + first
    return [rows[k] for k in sorted(rows)]


def winlink_forecasts(since):
    """Weather messages already in Pat's inbox (we never connect or transmit to get them)."""
    pat = re.compile(r"forecast|weather|\bwx\b|\bnws\b|zone|outlook|warning|watch|advisory", re.I)
    out = []
    for box in ("in", "archive"):
        try:
            msgs = wl_list(box)
        except Exception:
            msgs = []
        for m in msgs:
            if m["t"] >= since and (pat.search(m["subject"] or "") or re.search(r"^\s*\.[A-Z ]+\.\.\.", m["body"], re.M)):
                out.append(m)
    return sorted(out, key=lambda m: m["t"], reverse=True)


def moon_phase(t):
    days = (t - 947182440) / 86400.0                       # a new moon: 2000-01-06 18:14 UTC
    age = days % 29.530588853
    names = ["New moon", "Waxing crescent", "First quarter", "Waxing gibbous", "Full moon", "Waning gibbous",
             "Last quarter", "Waning crescent"]
    return names[int((age / 29.530588853) * 8 + 0.5) % 8], round(age, 1)


# ----- listening (receive only) -----
def _readsb(action):
    r = quiet(["sudo", "-n", "/usr/bin/systemctl", action, "readsb"], timeout=20)
    return bool(r and r.returncode == 0)


def listen_aprs(minutes, say):
    """APRS weather on 144.390 for a few minutes: APRS Mode's Direwolf (your radio) if it's running, else the SDR."""
    heard = []
    port = None
    if subprocess.run(["pgrep", "-f", "direwolf.*aprs"], capture_output=True).returncode == 0:
        try:
            m = re.search(r"^\s*KISSPORT\s+(\d+)", open(HOME + "/direwolf-aprs.conf").read(), re.M)
            port = int(m.group(1)) if m else 8001
        except OSError:
            port = 8001
        how = "radio (APRS Mode, receive only)"
    else:
        how = "RTL-SDR on 144.390 (receive only)"
    feed = None
    if port is None:
        feed = PacketFeed()
        feed.start("sdr", 144.390, 40.0)
        port = PM_KISS_SDR
        if feed.status.startswith(("Could not", "rtl_fm isn't", "direwolf isn't")):
            return [], how, feed.status
    say("  APRS: listening for %d min via %s" % (minutes, how))
    end, err, buf = time.time() + minutes * 60, "", b""
    s = None
    while time.time() < end:
        if feed and any(p.poll() is not None for p in feed.procs):
            tail = [l.strip() for l in read_lines(PM_DWCONF + ".log", 200) if l.strip()]
            err = "SDR stopped: " + ((tail or ["no reason given"])[-1])[:80]
            break
        if s is None:
            try:
                s = socket.create_connection(("127.0.0.1", port), timeout=3)
                s.settimeout(1)
            except OSError:
                time.sleep(1.5)
                continue
        try:
            chunk = s.recv(4096)
        except socket.timeout:
            continue
        except OSError:
            s = None
            continue
        if not chunk:
            s = None
            continue
        buf += chunk
        frames, buf = kiss_frames(buf)
        for f in frames:
            d = ax25_decode(f)
            if d:
                r = aprs_wx(d[2], d[1])
                if r:
                    heard.append(d[0])
                    wx_note(d[0], d[1], d[2], how)
    if s:
        s.close()
    if feed:
        feed.stop()
    return heard, how, err


def listen_same(freq, minutes, say):
    if not (shutil.which("rtl_fm") and shutil.which("multimon-ng")):
        return [], "rtl_fm or multimon-ng isn't installed"
    say("  NOAA: listening for alerts on %.4f MHz narrow band for %d min" % (freq, minutes))
    p1, p2 = eas_pipeline(freq, rtl_err=subprocess.PIPE, start_new_session=True, preexec_fn=_die_with_parent)
    got, last = [], {}
    q = []
    threading.Thread(target=lambda: [q.append(l.decode("latin-1", "replace")) for l in p2.stdout], daemon=True).start()
    end = time.time() + minutes * 60
    while time.time() < end and p1.poll() is None:
        time.sleep(0.5)
        while q:
            l = q.pop(0)
            m = ZC.search(l)
            if m and time.time() - last.get(m.group(0), 0) > 120:      # each alert is sent 3 times
                last[m.group(0)] = time.time()
                got.append(same_note(l, freq, "weather export"))
    err = ""
    if p1.poll() is not None:
        err = "SDR stopped: " + ((p1.stderr.read().decode("latin-1", "replace").strip().splitlines() or ["no reason given"])[-1])[:80]
    for p in (p2, p1):
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except OSError:
            pass
    return got, err


# ----- internet sources (receive only): NWS api.weather.gov and the APRS-IS network -----
NWS_BASE = os.environ.get("GOBAG_NWS_BASE", "https://api.weather.gov")
NWS_UA = {"User-Agent": "GoBagCommand/%s (contact@bubs-garage.com)" % VERSION, "Accept": "application/geo+json"}


def local_iso(ts):
    import datetime
    try:
        return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().isoformat(timespec="seconds")
    except (ValueError, AttributeError):
        return ts


def nws_get(path):
    url = path if path.startswith("http") else NWS_BASE + path
    if os.environ.get("GOBAG_NWS_BASE") and url.startswith("https://api.weather.gov"):
        url = NWS_BASE + url[len("https://api.weather.gov"):]          # test bench
    req = urllib.request.Request(url, headers=NWS_UA)
    return json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))


def nws_point(lat, lon):
    """NWS grid info for a spot (cached - it never changes for a location)."""
    cache = HOME + "/.cache/gobag-nws-point.json"
    key = "%.3f,%.3f" % (lat, lon)
    c = read_json(cache) or {}
    if c.get("key") == key and c.get("props") and time.time() - c.get("t", 0) < 30 * 86400:     # NWS says re-check now and then
        return c["props"]
    props = nws_get("/points/%.4f,%.4f" % (lat, lon))["properties"]
    try:
        json.dump(dict(key=key, props=props, t=time.time()), open(cache, "w"))
    except OSError:
        pass
    return props


def _qv(q, to):
    """NWS quantity {value, unitCode} -> number in the unit we want (F, mph, in, mb) or None."""
    if not isinstance(q, dict) or q.get("value") is None:
        return None
    v, u = float(q["value"]), (q.get("unitCode") or "").split(":")[-1]
    if to == "F":
        return round(v * 9 / 5 + 32) if u == "degC" else round(v)
    if to == "mph":
        return round(v * 0.621371) if u == "km_h-1" else round(v * 2.23694) if u == "m_s-1" else round(v * 1.15078) if u == "kt" else round(v)
    if to == "in":
        return round(v / 25.4, 2) if u == "mm" else round(v * 39.3701, 2) if u == "m" else round(v, 2)
    if to == "mb":
        return round(v / 100.0, 1) if u == "Pa" else round(v, 1)
    return v


def nws_forecast(props):
    fc = nws_get(props["forecast"])["properties"]
    src = "NWS forecast, api.weather.gov (%s grid %s,%s, updated %s)" % (props.get("gridId"), props.get("gridX"), props.get("gridY"),
                                                                       (fc.get("updateTime") or fc.get("generatedAt") or "?")[:16])
    rows, details = {}, []
    for p in fc.get("periods", []):
        d = (p.get("startTime") or "")[:10]
        if not d:
            continue
        r = rows.setdefault(d, dict(date=d, hi_f=None, lo_f=None, conditions=None, rain_pct=None, wind=None, source=src))
        t = p.get("temperature")
        if isinstance(t, (int, float)) and (p.get("temperatureUnit") or "F") == "C":
            t = round(t * 9 / 5 + 32)
        wind = " ".join(x for x in (p.get("windDirection"), p.get("windSpeed")) if x) or None
        if p.get("isDaytime"):
            r["hi_f"], r["conditions"], r["wind"] = t, p.get("shortForecast"), wind
        else:
            r["lo_f"] = t
            if r["conditions"] is None:
                r["conditions"] = "Night: %s" % p.get("shortForecast")
            r["wind"] = r["wind"] or wind
        pop = (p.get("probabilityOfPrecipitation") or {}).get("value")
        if pop is not None:
            r["rain_pct"] = max(r["rain_pct"] or 0, int(pop))
        if len(details) < 8:
            details.append("%s: %s" % (p.get("name"), p.get("detailedForecast")))
    return [rows[k] for k in sorted(rows)][:7], "\n".join(details), src


def nws_alerts(lat, lon):
    out = []
    for f in nws_get("/alerts/active?point=%.4f,%.4f" % (lat, lon)).get("features", []):
        p = f.get("properties", {})
        out.append(dict(event=p.get("event"), area=p.get("areaDesc"), starts=local_iso(p.get("onset") or p.get("effective")),
                        ends=local_iso(p.get("ends") or p.get("expires")),
                        summary=(p.get("headline") or (p.get("description") or "")[:300]) or None,
                        source="NWS alerts, api.weather.gov (%s)" % (p.get("senderName") or "National Weather Service")))
    return out


def nws_stations(props, lat, lon, n=3):
    out = []
    feats = nws_get(props["observationStations"]).get("features", [])[:n]
    for f in feats:
        sp = f.get("properties", {})
        sid = sp.get("stationIdentifier")
        try:
            o = nws_get("/stations/%s/observations/latest" % sid)["properties"]
        except Exception:
            continue
        c = (f.get("geometry") or {}).get("coordinates") or [None, None]
        if not o.get("timestamp"):
            continue
        out.append(dict(call=sid, miles_away=round(miles(lat, lon, c[1], c[0]), 1) if c[0] is not None else None,
                        time=local_iso(o["timestamp"]), temp_f=_qv(o.get("temperature"), "F"), wind_mph=_qv(o.get("windSpeed"), "mph"),
                        gust_mph=_qv(o.get("windGust"), "mph"),
                        rain_in=_qv(o.get("precipitationLast6Hours"), "in") if _qv(o.get("precipitationLast6Hours"), "in") is not None
                        else _qv(o.get("precipitationLastHour"), "in"),
                        pressure_mb=_qv(o.get("barometricPressure"), "mb") or _qv(o.get("seaLevelPressure"), "mb"),
                        source="NWS official station %s %s, api.weather.gov" % (sid, sp.get("name") or "")))
    return out


def aprsis_listen(minutes, lat, lon, km, say):
    """APRS weather stations near you from the APRS-IS internet network. Logged in receive-only (passcode -1)."""
    hp = os.environ.get("GOBAG_APRSIS", "rotate.aprs2.net:14580").split(":")
    heard, err = [], ""
    say("  APRS-IS: listening for %d min to stations within %d km (internet, receive only)" % (minutes, km))
    end = time.time() + minutes * 60
    try:
        s = socket.create_connection((hp[0], int(hp[1])), timeout=10)
        s.settimeout(3)
        s.sendall(("user %s pass -1 vers GoBagCommand %s filter r/%.4f/%.4f/%d\r\n" %
                   (aprs_mycall().split("-")[0] or "N0CALL", VERSION, lat, lon, km)).encode())
        buf = b""
        while time.time() < end:
            try:
                chunk = s.recv(4096)
            except socket.timeout:
                continue
            if not chunk:
                err = "the server closed the connection"
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.decode("latin-1").strip()
                m = re.match(r"^([^>]+)>([^,:]+)[^:]*:(.*)$", line)
                if m and not line.startswith("#") and aprs_wx(m.group(3), m.group(2)):
                    heard.append(m.group(1))
                    wx_note(m.group(1), m.group(2), m.group(3), "APRS-IS (internet)")
        s.close()
    except OSError as ex:
        err = "couldn't reach APRS-IS (%s)" % ex
    return heard, err


# ----- build the bulletin -----
def build_weather(listen=True, say=print):
    now = time.time()
    days = wxs("wx_days")
    aprs_min, noaa_min, alert_f = wxs("wx_aprs_min"), wxs("wx_noaa_min"), wx_alert_freq()
    since = now - days * 86400
    notes, live = [], {}
    mylat, mylon, possrc = my_position()
    use_net = settings().get("wx_internet", True) and mylat is not None

    # 0) internet: NWS forecast, alerts and official stations (quick), and APRS-IS listening alongside the SDR
    net = dict(forecast=[], details="", alerts=[], obs=[], src="")
    if use_net:
        say("  NWS: getting the forecast, alerts and nearby stations from api.weather.gov...")
        try:
            pt = nws_point(mylat, mylon)
            for name, fn in (("forecast", lambda: nws_forecast(pt)), ("alerts", lambda: nws_alerts(mylat, mylon)),
                             ("obs", lambda: nws_stations(pt, mylat, mylon))):
                try:
                    v = fn()
                    if name == "forecast":
                        net["forecast"], net["details"], net["src"] = v
                    else:
                        net[name] = v
                except Exception as ex:
                    notes.append("NWS %s didn't come through (%s)." % ({"obs": "station observations"}.get(name, name), str(ex)[:60]))
            notes.append("Internet: NWS forecast %d day%s, %d active alert%s, %d official station%s." % (
                len(net["forecast"]), "" if len(net["forecast"]) == 1 else "s", len(net["alerts"]),
                "" if len(net["alerts"]) == 1 else "s", len(net["obs"]), "" if len(net["obs"]) == 1 else "s"))
        except Exception as ex:
            notes.append("No internet weather this time - couldn't reach api.weather.gov (%s)." % str(ex)[:60])
    isres = {}
    is_thread = None
    if use_net and listen:
        is_thread = threading.Thread(target=lambda: isres.update(r=aprsis_listen(aprs_min, mylat, mylon, wxs("wx_aprs_km"), say)),
                                     daemon=True)
        is_thread.start()

    # 1) listen (receive only), with the SDR borrowed from the aircraft tracker if needed
    if listen:
        others = [p for p in sdr_users() if p != "readsb"]
        stopped = False
        try:
            if others:
                notes.append("Didn't listen live: the SDR was busy with %s." % ", ".join(others))
            else:
                if "readsb" in sdr_users():
                    say("  Pausing the aircraft tracker (readsb) to borrow the SDR...")
                    stopped = _readsb("stop")
                    time.sleep(2)
                    if not stopped or "readsb" in sdr_users():
                        notes.append("Couldn't pause the aircraft tracker to borrow the SDR, so only APRS by radio was "
                                     "possible (re-run the installer to allow it).")
                sdr_free = not sdr_users()
                aprs_by_radio = subprocess.run(["pgrep", "-f", "direwolf.*aprs"], capture_output=True).returncode == 0
                res = {}
                if aprs_by_radio and sdr_free:            # radio does APRS while the SDR does NOAA, at the same time
                    th = threading.Thread(target=lambda: res.update(aprs=listen_aprs(aprs_min, say)))
                    th.start()
                    res["same"] = listen_same(alert_f, noaa_min, say)
                    th.join()
                else:
                    net_ok = bool(net["forecast"] or net["alerts"] or net["obs"])
                    if net_ok and not aprs_by_radio:
                        say("  APRS: internet is working, so skipping the 144.390 radio listen (APRS-IS covers it)")
                        notes.append("Skipped the 144.390 SDR listen because the internet was working; APRS stations came from APRS-IS.")
                    elif aprs_by_radio or sdr_free:
                        res["aprs"] = listen_aprs(aprs_min, say)
                    if sdr_free:
                        res["same"] = listen_same(alert_f, noaa_min, say)
                live = res
        finally:
            if stopped:
                say("  Turning the aircraft tracker back on...")
                if not _readsb("start"):
                    notes.append("Couldn't restart the aircraft tracker (readsb) - turn it back on from the menu.")
        if "aprs" in live:
            h, how, err = live["aprs"]
            notes.append("Listened to APRS 144.390 for %d min via %s: %d weather report%s from %d station%s%s." % (
                wxs("wx_aprs_min"), how, len(h), "" if len(h) == 1 else "s", len(set(h)), "" if len(set(h)) == 1 else "s",
                (" (" + err + ")") if err else ""))
        if "same" in live:
            g, err = live["same"]
            notes.append("Listened to NOAA Weather Radio %.4f MHz (narrow band) for %d min: %d alert header%s%s. SAME tones only play "
                         "when an alert goes out, so a short listen usually hears nothing; leave Weather Alerts (F then 5) "
                         "on during the week to catch them." % (wx_alert_freq(), wxs("wx_noaa_min"), len(g),
                                                                 "" if len(g) == 1 else "s", (" - " + err) if err else ""))
    else:
        notes.append("Quick run: no live listening, only what was logged during the last %d days." % days)
    if is_thread:
        is_thread.join(aprs_min * 60 + 30)
        h, err = isres.get("r", ([], "didn't finish"))
        notes.append("Listened to APRS-IS (internet) for %d min: %d weather report%s from %d station%s%s." % (
            aprs_min, len(h), "" if len(h) == 1 else "s", len(set(h)), "" if len(set(h)) == 1 else "s", (" - " + err) if err else ""))

    # 2) APRS weather observations (newest report per station; position from any packet of theirs)
    rows = jsonl(WXLOG, now - 30 * 86400)
    pos = {}
    for r in rows:
        if r.get("lat") is not None:
            pos[r["call"]] = (r["lat"], r["lon"])
    latest, week = {}, {}
    for r in rows:
        if r["t"] < since:
            continue
        latest[r["call"]] = r
        week.setdefault(r["call"], []).append(r)
    obs = []
    for call, r in latest.items():
        w = {}
        for x in week[call]:                              # newest value of each reading, from the last 3 hours of reports
            if x["t"] >= r["t"] - 3 * 3600:
                w.update({k: v for k, v in x["wx"].items() if v is not None})
        p = pos.get(call)
        rain = w.get("p") if w.get("p") is not None else w.get("P")
        obs.append(dict(call=call, miles_away=round(miles(mylat, mylon, p[0], p[1]), 1) if (p and mylat is not None) else None,
                        time=iso(r["t"]), temp_f=w.get("t"), wind_mph=w.get("s"), gust_mph=w.get("g"),
                        rain_in=round(rain / 100.0, 2) if rain is not None else None,
                        pressure_mb=round(w["b"] / 10.0, 1) if w.get("b") is not None else None,
                        source=("APRS-IS internet network (receive only)" if "internet" in r.get("how", "")
                                else "APRS 144.390 MHz, heard by %s" % r.get("how", "radio"))))
    obs += net["obs"]
    obs.sort(key=lambda o: (o["miles_away"] is None, o["miles_away"] or 0, o["call"]))
    raw = []
    if week:
        lines = []
        for call in sorted(week, key=lambda c: next((o["miles_away"] or 9999 for o in obs if o["call"] == c), 9999)):
            ts = [x["wx"].get("t") for x in week[call] if x["wx"].get("t") is not None]
            gs = [x["wx"].get(k) for x in week[call] for k in ("g", "s") if x["wx"].get(k) is not None]
            lines.append("%-9s %3d reports  temp %s  max wind/gust %s" % (
                call, len(week[call]), (("%d-%dF" % (min(ts), max(ts))) if min(ts) != max(ts) else "%dF" % ts[0]) if ts else "n/a", ("%d mph" % max(gs)) if gs else "n/a"))
        raw.append(dict(title="APRS weather stations, last %d days (low-high)" % days, text="\n".join(lines),
                        source="APRS 144.390 MHz, logged by Go Bag Command"))
    elif not rows:
        notes.append("No APRS weather reports logged yet. They're logged whenever APRS Mode is running with the menu open, "
                     "and during each export's listen.")

    # 3) NOAA SAME alerts from the last week (Weather Alerts log + this run)
    alerts, tests, seen = [], [], set()
    for a in jsonl(SAMELOG, since):
        key = (a["code"], a["issued"], tuple(a["locs"]), a["stn"])
        if key in seen:                                   # the same alert heard again (another listen, or a re-broadcast)
            continue
        seen.add(key)
        st, en = same_times(a)
        if a["code"] in ("RWT", "RMT", "NPT", "DMO"):
            tests.append(a)
            continue
        nm = EVENTS.get(a["code"], "SAME event " + a["code"])
        alerts.append(dict(event=nm.title() if nm.isupper() else nm[0].upper() + nm[1:],
                           area=same_area(a["locs"]), starts=iso(st) if st else None, ends=iso(en) if en else None,
                           summary="%s code %s from %s, heard %s" % ({"WXR": "National Weather Service", "EAS": "Emergency Alert System",
                                                                     "CIV": "civil authorities", "PEP": "national (PEP)"}.get(a["org"], a["org"]),
                                                                    a["code"], a["stn"] or "?", iso(a["t"])),
                           source="NOAA Weather Radio %.4f MHz SAME header (RTL-SDR, %s)" % (a.get("freq") or 0, a.get("how", "receive"))))
    if tests:
        notes.append("Weather radio tests heard this week: %s - so the receiver was working." %
                     ", ".join("%s %s" % (EVENTS.get(a["code"], a["code"]), time.strftime("%a %H:%M", time.localtime(a["t"]))) for a in tests[-3:]))
    if not jsonl(SAMELOG, since) and not live.get("same"):
        notes.append("No NOAA alert headers logged this week (Weather Alerts wasn't on, or nothing went out).")

    alerts += net["alerts"]

    # 4) forecast: NWS from the internet when we have it; otherwise one already received by Winlink (no connection is made)
    forecast = list(net["forecast"])
    if net["details"]:
        raw.append(dict(title="NWS forecast details", text=net["details"], source=net["src"]))
    try:
        msgs = winlink_forecasts(since)
    except Exception as ex:
        msgs = []
        notes.append("Couldn't read Pat's mailbox: %s" % ex)
    for m in msgs[:3]:
        src = "Winlink message in Pat inbox from %s, \"%s\" (%s)" % (m["frm"] or "?", (m["subject"] or "")[:60], m["date"] or iso(m["t"]))
        if not forecast:
            try:
                issued = calendar.timegm(time.strptime(m["date"][:16], "%Y/%m/%d %H:%M"))
            except (ValueError, TypeError):
                issued = m["t"]
            forecast = parse_forecast(m["body"], issued, src)
        raw.append(dict(title=(m["subject"] or "Winlink weather message")[:80], text=m["body"].strip()[:6000], source=src))
    if not msgs and not forecast:
        notes.append("No forecast in Pat's Winlink inbox from the last %d days. Nothing is requested automatically (that "
                     "would transmit) - request one through Winlink yourself and the next export will use it." % days)

    # 5) worked out on the laptop: sunrise / sunset / moon for the coming week
    if mylat is not None:
        import datetime
        lines = []
        for i in range(7):
            d = datetime.date.fromtimestamp(now) + datetime.timedelta(days=i)
            r_, s_ = sun_day(mylat, mylon, d)
            if r_:
                lines.append("%s  sunrise %s  sunset %s  daylight %dh%02dm" % (
                    d.strftime("%a %b %d"), time.strftime("%H:%M", time.localtime(r_)), time.strftime("%H:%M", time.localtime(s_)),
                    (s_ - r_) // 3600, ((s_ - r_) % 3600) // 60))
        mp, age = moon_phase(now)
        lines.append("Moon: %s (%.1f days old)" % (mp, age))
        raw.append(dict(title="Sun and moon, next 7 days", text="\n".join(lines),
                        source="computed on the Go Bag laptop for %.3f, %.3f (%s)" % (mylat, mylon, possrc)))

    notes.append("Nothing was transmitted. APRS rain_in is the station's last-24-hour rain (or since midnight when that's all "
                 "it sends); NWS station rain_in is the last 6 hours when reported. Distances are from %s." % possrc)
    return {"generated": iso(now), "station": "Go Bag Command", "forecast": forecast, "alerts": alerts,
            "observations": obs, "raw_text": raw, "notes": " ".join(notes) or None}


def weather_text(d):
    """latest.txt - plain ASCII, 72 columns, ready to paste into a BBS bulletin."""
    import textwrap
    W = 72
    a = lambda s: (s or "").encode("ascii", "replace").decode().replace("?", "?")
    out = ["WEEKLY WEATHER - %s" % d["station"], "Generated %s" % d["generated"], "=" * W, ""]

    def para(t, ind=""):
        out.extend(textwrap.wrap(a(t), W, initial_indent=ind, subsequent_indent=ind) or [""])
    out.append("ALERTS")
    if d["alerts"]:
        for x in d["alerts"]:
            para("* %s - %s" % (x["event"], x["area"] or "area unknown"))
            para("from %s until %s" % (x["starts"] or "?", x["ends"] or "?"), "  ")
    else:
        out.append("  None heard on NOAA Weather Radio this week.")
    out += ["", "FORECAST"]
    if d["forecast"]:
        for x in d["forecast"]:
            hl = "Hi %s  Lo %s" % (x["hi_f"] if x["hi_f"] is not None else "--", x["lo_f"] if x["lo_f"] is not None else "--")
            rp = ("  Rain %s%%" % x["rain_pct"]) if x["rain_pct"] is not None else ""
            para("%s  %s%s  %s" % (x["date"], hl, rp, x["conditions"] or ""))
            if x["wind"]:
                para(x["wind"], "            ")
        para("Source: " + d["forecast"][0]["source"], "  ")
    else:
        out.append("  No forecast received this week.")
    out += ["", "WEATHER STATIONS - APRS AND NWS (latest report)",
            "%-9s %6s %-11s %5s %5s %5s %7s" % ("CALL", "MILES", "HEARD", "TEMP", "WIND", "GUST", "MB"),
            "-" * 55]
    if d["observations"]:
        for o in d["observations"][:20]:
            f = lambda v, fmt: (fmt % v) if v is not None else "--"
            out.append("%-9s %6s %-11s %5s %5s %5s %7s" % (o["call"], f(o["miles_away"], "%.1f"), o["time"][5:16].replace("T", " "),
                                                          f(o["temp_f"], "%dF"), f(o["wind_mph"], "%d"), f(o["gust_mph"], "%d"),
                                                          f(o["pressure_mb"], "%.1f")))
    else:
        out.append("  None heard this week.")
    for r in d["raw_text"]:
        out += ["", r["title"].upper()[:W]]
        for ln in r["text"].splitlines():
            out.extend(textwrap.wrap(a(ln), W) or [""])
        para("(Source: %s)" % r["source"])
    out += ["", "NOTES"]
    para(d["notes"] or "")
    out += ["", "73 - Go Bag Command by Bub's Garage"]
    return "\n".join(out) + "\n"










# ---------- 5.11: repeaters on the Offline Map, and the Trip Planner (route -> repeaters -> CHIRP file) ----------
import base64 as _b64
import urllib.parse as _urlparse

OFFMAP = HOME + "/offline-maps"
TRIPS = GB + "/trips"
RADIO_DIR = GB + "/radio"
RADIO_DEFAULT = RADIO_DIR + "/KT8900R-default.img"
TRIP_DEFAULTS = dict(trip_reach=20, trip_max_new=40, trip_img="", trip_bands=["2m", "70cm", "1.25m"], trip_source="internet")
BAND_SCALE = {"2m": 1.0, "70cm": 0.8, "1.25m": 0.85}      # 70 cm and 220 reach a little less far than 2 m
BAND_LABEL = {"2m": "2 m", "70cm": "70 cm", "1.25m": "220"}


def trip_bands():
    b = [x for x in (settings().get("trip_bands") or TRIP_DEFAULTS["trip_bands"]) if x in BAND_SCALE]
    return b or ["2m", "70cm", "1.25m"]


def tps(k):
    return settings().get(k, TRIP_DEFAULTS[k])


def rpt_band(mhz):
    for n, lo, hi in (("2m", 144, 148), ("1.25m", 219, 225), ("70cm", 420, 450), ("6m", 50, 54), ("10m", 28, 30)):
        if lo <= mhz <= hi:
            return n
    return "other"


def _atomic_write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


# ----- the repeater layer for the browser map -----
def repeaters_geojson_obj():
    feats = []
    for r in load_repeaters():
        if r.get("lat") is None or r.get("lon") is None:
            continue
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(r["lon"], 5), round(r["lat"], 5)]},
                      "properties": {"call": r["call"], "out": r["out"], "inp": r["inp"], "off": r["off"], "tone": tone_text(r),
                                     "mode": r["mode"], "city": r["city"], "status": r["status"], "digital": r["digital"],
                                     "comment": (r["comment"] or "")[:200], "band": rpt_band(r["out"]), "approx": bool(r["approx"])}})
    home = settings().get("home")
    return {"type": "FeatureCollection", "home": list(home) if home else None, "features": feats}


def write_repeater_geojson():
    """Refresh ~/offline-maps/repeaters.geojson from the loaded repeater list. -> number of repeaters with a location"""
    if not os.path.isdir(OFFMAP):
        return 0
    obj = repeaters_geojson_obj()
    _atomic_write(OFFMAP + "/repeaters.geojson", json.dumps(obj, separators=(",", ":")))
    return len(obj["features"])


REPEATERS_JS = r'''/* Repeater layer for the Offline Map. Written by Go Bag Command (safe to delete; re-running the installer puts it back). */
(function () {
  if (typeof map === "undefined" || typeof maplibregl === "undefined") return;
  var COLORS = { "2m": "#e8590c", "70cm": "#7b2cbf", "1.25m": "#2b8a3e", "other": "#555555" };
  var NAMES = { "2m": "2 m", "70cm": "70 cm", "1.25m": "220", "other": "other" };
  var on = { "2m": true, "70cm": true, "1.25m": true, "other": false };
  var showTrip = true, home = null, tripData = null;
  var EMPTY = { type: "FeatureCollection", features: [] };

  function miles(a, b, c, d) {
    var r = Math.PI / 180, h = Math.pow(Math.sin((c - a) * r / 2), 2) + Math.cos(a * r) * Math.cos(c * r) * Math.pow(Math.sin((d - b) * r / 2), 2);
    return 3958.8 * 2 * Math.asin(Math.sqrt(Math.min(1, h)));
  }
  function bearing(a, b, c, d) {
    var r = Math.PI / 180, y = Math.sin((d - b) * r) * Math.cos(c * r);
    var x = Math.cos(a * r) * Math.sin(c * r) - Math.sin(a * r) * Math.cos(c * r) * Math.cos((d - b) * r);
    return (Math.atan2(y, x) / r + 360) % 360;
  }
  function compass(deg) { return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(deg / 45) % 8]; }
  function mhz(x) { return x.toFixed(4).replace(/0$/, ""); }
  function me() {
    try { var p = marker.getLngLat(); if (p && (p.lng || p.lat)) return [p.lat, p.lng]; } catch (e) {}
    return home;
  }
  function line(box, label, text) {
    if (text === undefined || text === null || text === "") return;
    var d = document.createElement("div");
    var b = document.createElement("b"); b.textContent = label + ": ";
    d.appendChild(b); d.appendChild(document.createTextNode(text)); box.appendChild(d);
  }
  function popup(f) {
    var p = f.properties, c = f.geometry.coordinates;
    var box = document.createElement("div");
    box.style.cssText = "font:13px/1.4 sans-serif;min-width:210px;max-width:270px";
    var h = document.createElement("div");
    h.style.cssText = "font-weight:700;font-size:15px;margin-bottom:3px";
    h.textContent = (p.call || "Repeater") + (p.city ? "  " + p.city : "");
    box.appendChild(h);
    var off = Number(p.off), offTxt = Math.abs(off) < 0.0001 ? "simplex" : ((off > 0 ? "+" : "-") + Math.abs(off).toFixed(3) + " MHz (listen " + mhz(Number(p.out)) + ", transmit " + mhz(Number(p.inp)) + ")");
    line(box, "Frequency", mhz(Number(p.out)) + " MHz  " + (NAMES[p.band] || p.band));
    line(box, "Offset", offTxt);
    line(box, "Tone", p.tone || "none");
    line(box, "Mode", p.mode);
    line(box, "Status", p.status);
    line(box, "Digital", p.digital);
    line(box, "Notes", p.comment);
    var m = me();
    if (m) line(box, "From you", miles(m[0], m[1], c[1], c[0]).toFixed(1) + " mi " + compass(bearing(m[0], m[1], c[1], c[0])));
    if (p.approx === true || p.approx === "true") line(box, "Location", "approximate (from the town name)");
    new maplibregl.Popup({ maxWidth: "290px" }).setLngLat(c).setDOMContent(box).addTo(map);
  }

  var panel = document.createElement("div");
  panel.style.cssText = "position:absolute;left:8px;top:8px;z-index:3;background:rgba(255,255,255,.94);padding:6px 10px;font:13px sans-serif;border-radius:4px;box-shadow:0 1px 4px rgba(0,0,0,.4)";
  var title = document.createElement("div"); title.style.fontWeight = "700"; title.textContent = "Repeaters"; panel.appendChild(title);
  var count = document.createElement("div"); count.style.cssText = "font-size:11px;color:#555;margin-bottom:3px"; count.textContent = "loading..."; panel.appendChild(count);
  function check(label, color, get, set) {
    var l = document.createElement("label"); l.style.cssText = "display:block;cursor:pointer";
    var i = document.createElement("input"); i.type = "checkbox"; i.checked = get(); i.style.marginRight = "5px";
    i.onchange = function () { set(i.checked); };
    var s = document.createElement("span"); s.style.cssText = "display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;background:" + color;
    l.appendChild(i); l.appendChild(s); l.appendChild(document.createTextNode(label)); panel.appendChild(l);
  }
  function applyFilter() {
    var list = Object.keys(on).filter(function (k) { return on[k]; });
    var f = ["match", ["get", "band"], list.length ? list : ["__none__"], true, false];
    ["gb-rpt-halo", "gb-rpt"].forEach(function (id) { if (map.getLayer(id)) map.setFilter(id, f); });
  }
  function applyTrip() {
    ["gb-trip-case", "gb-trip-line", "gb-trip-stop"].forEach(function (id) {
      if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", showTrip ? "visible" : "none");
    });
  }
  check("2 m", COLORS["2m"], function () { return on["2m"]; }, function (v) { on["2m"] = v; applyFilter(); });
  check("70 cm", COLORS["70cm"], function () { return on["70cm"]; }, function (v) { on["70cm"] = v; applyFilter(); });
  check("220", COLORS["1.25m"], function () { return on["1.25m"]; }, function (v) { on["1.25m"] = v; applyFilter(); });
  check("other bands", COLORS["other"], function () { return on["other"]; }, function (v) { on["other"] = v; applyFilter(); });
  var tripRow = document.createElement("div"); tripRow.style.cssText = "margin-top:4px;border-top:1px solid #ccc;padding-top:4px;display:none";
  var tl = document.createElement("label"); tl.style.cursor = "pointer";
  var ti = document.createElement("input"); ti.type = "checkbox"; ti.checked = true; ti.style.marginRight = "5px";
  ti.onchange = function () { showTrip = ti.checked; applyTrip(); };
  tl.appendChild(ti); tl.appendChild(document.createTextNode("Planned trip"));
  var zoom = document.createElement("a"); zoom.href = "#"; zoom.textContent = "  zoom to it"; zoom.style.fontSize = "12px";
  zoom.onclick = function (e) { e.preventDefault(); fitTrip(); };
  tripRow.appendChild(tl); tripRow.appendChild(zoom); panel.appendChild(tripRow);
  var again = document.createElement("a"); again.href = "#"; again.textContent = "reload files"; again.style.cssText = "display:block;font-size:11px;margin-top:4px";
  again.onclick = function (e) { e.preventDefault(); reload(); };
  panel.appendChild(again);
  document.body.appendChild(panel);

  function fitTrip() {
    if (!tripData) return;
    var b = new maplibregl.LngLatBounds();
    tripData.features.forEach(function (f) {
      if (f.geometry.type === "LineString") f.geometry.coordinates.forEach(function (c) { b.extend(c); });
    });
    if (!b.isEmpty()) map.fitBounds(b, { padding: 50, duration: 600 });
  }
  function getJSON(u) {
    return fetch(u + "?t=" + Date.now(), { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
  }
  function reload() {
    getJSON("repeaters.geojson").then(function (d) {
      home = d.home || null;
      map.getSource("gb-rpt").setData(d);
      count.textContent = d.features.length + " with a location";
    }).catch(function () { count.textContent = "none yet - open Repeaters in Go Bag Command"; });
    getJSON("trip.geojson").then(function (d) {
      tripData = d; map.getSource("gb-trip").setData(d); tripRow.style.display = "block";
    }).catch(function () { tripData = null; map.getSource("gb-trip").setData(EMPTY); tripRow.style.display = "none"; });
  }
  function init() {
    map.addSource("gb-rpt", { type: "geojson", data: EMPTY });
    map.addSource("gb-trip", { type: "geojson", data: EMPTY });
    map.addLayer({ id: "gb-trip-case", type: "line", source: "gb-trip", filter: ["==", ["geometry-type"], "LineString"],
      layout: { "line-join": "round", "line-cap": "round" }, paint: { "line-color": "#ffffff", "line-width": 8 } });
    map.addLayer({ id: "gb-trip-line", type: "line", source: "gb-trip", filter: ["==", ["geometry-type"], "LineString"],
      layout: { "line-join": "round", "line-cap": "round" }, paint: { "line-color": "#0b7285", "line-width": 4.5, "line-opacity": 0.85 } });
    map.addLayer({ id: "gb-trip-stop", type: "circle", source: "gb-trip", filter: ["==", ["geometry-type"], "Point"],
      paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 7, 8, 13, 14], "circle-color": "rgba(255,255,255,0)",
               "circle-stroke-width": 3, "circle-stroke-color": ["case", ["==", ["get", "new"], true], "#f08c00", "#2f9e44"] } });
    map.addLayer({ id: "gb-rpt-halo", type: "circle", source: "gb-rpt",
      paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 7, 5.5, 13, 10], "circle-color": "#ffffff" } });
    map.addLayer({ id: "gb-rpt", type: "circle", source: "gb-rpt",
      paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 7, 3.5, 13, 7.5],
               "circle-color": ["match", ["get", "band"], "2m", COLORS["2m"], "70cm", COLORS["70cm"], "1.25m", COLORS["1.25m"], COLORS["other"]] } });
    applyFilter();
    map.on("click", "gb-rpt", function (e) { if (e.features && e.features.length) popup(e.features[0]); });
    map.on("mouseenter", "gb-rpt", function () { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", "gb-rpt", function () { map.getCanvas().style.cursor = ""; });
    reload();
    setInterval(reload, 60000);
  }
  if (map.isStyleLoaded()) init(); else map.once("load", init);
})();
'''


def setup_offline_map():
    """Put the repeater layer into the Offline Map page (backing up index.html first). -> a plain-English line"""
    if not os.path.isdir(OFFMAP):
        return "no ~/offline-maps folder here, so the repeater map layer was skipped"
    _atomic_write(OFFMAP + "/repeaters.js", REPEATERS_JS)
    n = write_repeater_geojson()
    idx = OFFMAP + "/index.html"
    try:
        s = open(idx, encoding="utf-8").read()
    except OSError:
        return "repeaters.js is in ~/offline-maps but there's no index.html to hook it into"
    msg = "repeater layer added to the Offline Map (%d repeaters with a location)" % n
    if "repeaters.js" not in s:
        if "</body>" not in s or "const map" not in s:
            return "your Offline Map page looks different than expected, so I left it alone (repeaters.js is ready in ~/offline-maps)"
        if not os.path.exists(idx + ".gobag-backup"):
            shutil.copyfile(idx, idx + ".gobag-backup")
        i = s.rfind("</body>")
        _atomic_write(idx, s[:i] + '  <script src="repeaters.js"></script>\n' + s[i:])
    return msg


# ----- the QYT KT-8900R radio image (CHIRP .img) -----
def _bcd_le(b):
    s = "".join("%02x" % x for x in reversed(b))
    return int(s) / 100000.0 if s.isdigit() else None


def kt_read(path):
    """Read a CHIRP image for the QYT KT-8900R. -> dict(channels=[...], free=[...], model=...). Raises ValueError with a plain reason."""
    try:
        d = open(path, "rb").read()
    except OSError as ex:
        raise ValueError("can't open %s (%s)" % (path, ex.strerror or ex))
    tag = b"chirp\xeeimg"
    i = d.find(tag)
    meta = {}
    if i >= 0:
        try:
            tail = re.sub(rb"[^A-Za-z0-9+/=]", b"", d[i + len(tag):])
            meta = json.loads(_b64.b64decode(tail + b"=" * (-len(tail) % 4)).decode("utf-8", "replace"))
        except (ValueError, TypeError):
            meta = {}
    model = "%s %s" % (meta.get("vendor", ""), meta.get("model", ""))
    if i < 0 or "8900" not in model:
        raise ValueError("that isn't a CHIRP image for the QYT KT-8900R (%s)" % (model.strip() or "no radio model found in it"))
    if len(d) < 0x1000 + 200 * 16:
        raise ValueError("that image is too short to be a KT-8900R")
    chans, free = [], []
    for n in range(200):
        r = d[n * 16:n * 16 + 16]
        rx, tx = _bcd_le(r[0:4]), _bcd_le(r[4:8])
        if rx is None or tx is None or rx < 1:
            free.append(n + 1)
            continue
        nm = bytes(c for c in d[0x1000 + n * 16:0x1000 + n * 16 + 6] if c not in (0xFF, 0x00)).decode("latin-1")
        chans.append(dict(n=n + 1, name=nm, rx=rx, tx=tx, rt=int.from_bytes(r[8:10], "little") / 10.0, tt=int.from_bytes(r[10:12], "little") / 10.0))
    return dict(channels=chans, free=free, model=model.strip())


def kt_find_image():
    p = tps("trip_img")
    if p and os.path.exists(p):
        return p
    cands = []
    for pat in (HOME + "/Downloads/*.img", HOME + "/Documents/*.img", HOME + "/Desktop/*.img", RADIO_DIR + "/*.img"):
        cands += [c for c in glob.glob(pat) if "8900" in os.path.basename(c).lower() and os.path.basename(c) != "KT8900R-default.img"]
    return max(cands, key=os.path.getmtime) if cands else ""


RADIO_SAFE = HOME + "/.local/share/gobag/radio-backup"          # a hidden second copy of the default, in case the first one is deleted


def kt_default_info():
    if not os.path.exists(RADIO_DEFAULT) and os.path.exists(RADIO_SAFE + "/KT8900R-default.img"):
        try:                                               # the main copy was deleted: put it back from the hidden one
            os.makedirs(RADIO_DIR, exist_ok=True)
            shutil.copyfile(RADIO_SAFE + "/KT8900R-default.img", RADIO_DEFAULT)
            os.chmod(RADIO_DEFAULT, 0o444)
        except OSError:
            pass
    try:
        st = os.stat(RADIO_DEFAULT)
    except OSError:
        return None
    try:                                                   # older installs: make it read-only and add the hidden backup
        if st.st_mode & 0o222:
            os.chmod(RADIO_DEFAULT, 0o444)
        if not os.path.exists(RADIO_SAFE + "/KT8900R-default.img"):
            os.makedirs(RADIO_SAFE, exist_ok=True)
            shutil.copyfile(RADIO_DEFAULT, RADIO_SAFE + "/KT8900R-default.img")
            os.chmod(RADIO_SAFE + "/KT8900R-default.img", 0o444)
    except OSError:
        pass
    m = read_json(RADIO_DIR + "/default.json") or {}
    return dict(path=RADIO_DEFAULT, when=time.strftime("%Y-%m-%d", time.localtime(st.st_mtime)), src=m.get("from", ""))


def kt_set_default(path):
    """Keep an untouched copy of the radio's normal setup. Trip files never change it. -> (ok, why)"""
    try:
        radio = kt_read(path)
        os.makedirs(RADIO_DIR, exist_ok=True)
        shutil.copyfile(path, RADIO_DEFAULT + ".tmp")
        os.replace(RADIO_DEFAULT + ".tmp", RADIO_DEFAULT)
        os.chmod(RADIO_DEFAULT, 0o444)                     # read-only, so CHIRP can't save over it by accident
        os.makedirs(RADIO_SAFE, exist_ok=True)
        shutil.copyfile(RADIO_DEFAULT, RADIO_SAFE + "/KT8900R-default.img.tmp")
        os.replace(RADIO_SAFE + "/KT8900R-default.img.tmp", RADIO_SAFE + "/KT8900R-default.img")
        os.chmod(RADIO_SAFE + "/KT8900R-default.img", 0o444)
        _atomic_write(RADIO_DIR + "/default.json", json.dumps(dict(**{"from": os.path.basename(path)}, t=time.time(), used=len(radio["channels"]))))
    except (ValueError, OSError) as ex:
        return False, str(ex)
    return True, ""


# ----- radio profiles: any radio CHIRP supports -----
PROFILE_DEFAULTS = dict(name="", kind="fresh", file="", bands=["2m", "70cm"], slots=128, name_len=6, power="25W")
KIND_WORDS = {"img": "CHIRP image", "csv": "adds to your CHIRP file", "fresh": "fresh CHIRP file"}


def trip_profiles():
    ps = settings().get("trip_profiles")
    out = []
    for p in ps if isinstance(ps, list) else []:
        if isinstance(p, dict) and p.get("name"):
            q = dict(PROFILE_DEFAULTS, **p)
            q["bands"] = [b for b in q["bands"] if b in BAND_SCALE] or ["2m"]
            q["kind"] = q["kind"] if q["kind"] in KIND_WORDS else "fresh"
            out.append(q)
    if not out:                                            # the radio this was first built for
        out = [dict(PROFILE_DEFAULTS, name="QYT KT-8900R", kind="img", file=tps("trip_img"), bands=["2m", "70cm", "1.25m"], slots=200, name_len=6)]
    return out


def trip_profile():
    nm = settings().get("trip_profile")
    ps = trip_profiles()
    return next((p for p in ps if p["name"] == nm), ps[0])


def trip_prof(trip):
    return next((p for p in trip_profiles() if p["name"] == trip.get("profile")), trip_profile())


def trip_bands_for(prof):
    b = [x for x in trip_bands() if x in prof["bands"]]
    return b or list(prof["bands"])


def profiles_save(ps, active=None):
    kw = dict(trip_profiles=ps)
    if active:
        kw["trip_profile"] = active
    save_settings(**kw)


def chirp_csv_ok(path):
    try:
        head = open(path, encoding="utf-8-sig", errors="replace").readline().lower()
    except OSError:
        return False
    return "location" in head and "frequency" in head


def chirp_files_near(limit=8):
    """CHIRP files the person probably means: newest CSVs (and KT-8900R images) in Downloads, Documents and the desktop."""
    out = []
    for pat in (HOME + "/Downloads/*.csv", HOME + "/Downloads/*.img", HOME + "/Documents/*.csv", HOME + "/Documents/*.img",
                HOME + "/Desktop/*.csv", HOME + "/Desktop/*.img"):
        for f in glob.glob(pat):
            if os.path.basename(f) == "KT8900R-default.img" or (f.endswith(".csv") and not chirp_csv_ok(f)):
                continue
            out.append(f)
    out = sorted(set(out), key=os.path.getmtime, reverse=True)
    return out[:limit]


def csv_radio(path, prof=None):
    """Read a CHIRP CSV for any radio. -> dict(channels, free, model, raw=dict(cols, rows), power). Raises ValueError in plain words."""
    import csv
    try:
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
            rd = csv.DictReader(f)
            cols = [c for c in (rd.fieldnames or []) if c]
            rows = [dict(r) for r in rd]
    except (OSError, csv.Error) as ex:
        raise ValueError("can't open %s (%s)" % (path, getattr(ex, "strerror", None) or ex))
    low = {c.strip().lower(): c for c in cols}
    if "frequency" not in low or "location" not in low:
        raise ValueError("that isn't a CHIRP CSV (it needs Location and Frequency columns). In CHIRP use File > Save As and pick the .csv type")

    def g(r, k):
        c = low.get(k)
        return (r.get(c) or "").strip() if c else ""

    def num(x, d=0.0):
        try:
            return float(x)
        except ValueError:
            return d
    keep, chans, used, powers = [], [], set(), collections.Counter()
    for r in rows:
        try:
            n = int(float(g(r, "location")))
            rx = float(g(r, "frequency"))
        except ValueError:
            continue
        if rx < 1:
            continue
        dup, off = g(r, "duplex"), num(g(r, "offset"))
        tx = rx + off if dup == "+" else rx - off if dup == "-" else off if dup == "split" else rx
        tmode = g(r, "tone")
        tt = num(g(r, "rtonefreq"), 88.5) if tmode in ("Tone", "TSQL") else (1.0 if tmode == "DTCS" else 0.0)
        chans.append(dict(n=n, name=g(r, "name"), rx=rx, tx=tx, rt=num(g(r, "rtonefreq"), 88.5), tt=tt))
        used.add(n)
        keep.append(r)
        if g(r, "power"):
            powers[g(r, "power")] += 1
    base = 0 if 0 in used else 1                       # some radios number their memories from 0 in the CSV, others from 1
    top = max(int((prof or {}).get("slots") or 128), max(used or [0]) + 1 - base)
    return dict(channels=chans, free=[n for n in range(base, base + top) if n not in used], model="CHIRP CSV", raw=dict(cols=cols, rows=keep),
                power=powers.most_common(1)[0][0] if powers else "", cap=top)


def fresh_radio(prof):
    return dict(channels=[], free=list(range(1, int(prof["slots"]) + 1)), model=prof["name"], fresh=True)


def profile_radio(prof):
    """-> (radio or None, why, file path)  The radio's current memories, from its CHIRP file, or empty for a fresh file."""
    if prof["kind"] == "fresh":
        return fresh_radio(prof), "", ""
    f = prof.get("file") or (kt_find_image() if prof["kind"] == "img" else "")
    if not f:
        return None, "no file chosen", ""
    f = os.path.expanduser(f)
    try:
        return (kt_read(f) if prof["kind"] == "img" else csv_radio(f, prof)), "", f
    except ValueError as ex:
        return None, str(ex), f


def radio_lines(prof, radio, why, f, dflt):
    L = [("Radio: %s    %s, %d memories, names up to %d letters" % (
        prof["name"], " + ".join(BAND_LABEL[b] for b in prof["bands"]), prof["slots"], prof["name_len"]), 0)]
    if prof["kind"] == "fresh":
        L.append(("Radio file: none - makes a fresh CHIRP file with memories starting at 1    (I = add to a CHIRP file you have)", 3))
    elif f and radio:
        cap = radio.get("cap") or (len(radio["channels"]) + len(radio["free"]))
        L.append(("Radio file: %s  (%d of %d memories used, %d free)    (I changes it)" % (
            os.path.basename(f), len(radio["channels"]), cap, len(radio["free"])), 0))
    elif f:
        L.append(("Radio file: %s - %s" % (os.path.basename(f), why), 2))
    else:
        L.append(("Radio file: not chosen - press I" + (" and pick the CHIRP .img for the KT-8900R" if prof["kind"] == "img" else ""), 2))
    if prof["kind"] == "img":
        L.append(("Default image: %s" % ("saved %s - press R after the trip to put the radio back" % dflt["when"] if dflt else
                                         "not saved yet (it's saved from your radio image the first time you plan a trip)"), 0 if dflt else 3))
    return L


# ----- places and routes (internet, at planning time only) -----
_NOM_LAST = [0.0]
def _http_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "GoBagCommand/%s (contact@bubs-garage.com)" % VERSION})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def geocode(q):
    """A place name, address, 'lat,lon' or grid square -> (lat, lon, short name). Raises RuntimeError in plain words."""
    q = (q or "").strip()
    m = re.match(r"^(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)$", q)
    if m and abs(float(m.group(1))) <= 90 and abs(float(m.group(2))) <= 180:
        return float(m.group(1)), float(m.group(2)), q
    if re.match(r"^[A-Ra-r]{2}\d{2}([A-Xa-x]{2})?$", q):
        ll = grid_ll(q)
        if ll:
            return ll[0], ll[1], q.upper()
    base = os.environ.get("GOBAG_GEOCODE", "https://nominatim.openstreetmap.org")
    street = city = state = zipc = ""
    m = re.match(r"^(\d+\s+.*?\b(?:dr|drive|st|street|ave|avenue|rd|road|blvd|boulevard|ln|lane|way|ct|court|pl|place|cir|circle|hwy|highway|pkwy|parkway|trl|trail|ter|terrace)\b\.?)"
                 r"[,\s]+(.+?)[,\s]+([A-Za-z]{2})(?:[,\s]+(\d{5})(?:-\d{4})?)?$", q, re.I)
    if m:
        street, city, state, zipc = m.group(1), m.group(2), m.group(3).upper(), m.group(4) or ""
    else:
        m = re.match(r"^(.+?)[,\s]+([A-Za-z]{2})(?:[,\s]+(\d{5})(?:-\d{4})?)?$", q)      # a town and state
        if m and not re.search(r"\d", m.group(1)):
            city, state, zipc = m.group(1), m.group(2).upper(), m.group(3) or ""

    def nom(**kw):
        wait = 1.2 - (time.time() - _NOM_LAST[0])          # OpenStreetMap's Nominatim allows at most one request per second
        if wait > 0:
            time.sleep(wait)
        _NOM_LAST[0] = time.time()
        j = _http_json("%s/search?%s" % (base, _urlparse.urlencode(dict(kw, format="jsonv2", limit=1))), 20)
        return (float(j[0]["lat"]), float(j[0]["lon"]), ", ".join(x.strip() for x in str(j[0].get("display_name", q)).split(",")[:2])) if j else None

    def census(addr):
        u = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?" + _urlparse.urlencode(
            dict(address=addr, benchmark="Public_AR_Current", format="json"))
        j = _http_json(u, 20)
        hit = ((j.get("result") or {}).get("addressMatches") or [None])[0]
        return (float(hit["coordinates"]["y"]), float(hit["coordinates"]["x"]), hit.get("matchedAddress", addr)) if hit else None
    tries = [lambda: nom(q=q)]                                              # exactly what was typed
    if street:
        tries += [lambda: nom(street=street, city=city, state=state, postalcode=zipc, country="US"),
                  lambda: census("%s, %s, %s %s" % (street, city, state, zipc)),
                  lambda: nom(q="%s, %s, %s" % (street, city, state))]
    elif re.search(r"\d", q):
        tries.append(lambda: census(q))
    err = ""
    for t in tries:
        try:
            r = t()
        except (OSError, ValueError, KeyError, TypeError) as ex:
            err = str(ex)[:50]
            continue
        if r:
            return r
    if city and state:                                                      # the exact house isn't on the map: use the town
        try:
            r = nom(city=city, state=state, country="US") or nom(q="%s, %s" % (city, state))
            if r:
                return r[0], r[1], ("%s, %s (the town; that exact address wasn't found)" % (city.title(), state)) if street else r[2]
        except (OSError, ValueError, KeyError, TypeError) as ex:
            err = str(ex)[:50]
    if err:
        raise RuntimeError("couldn't look up %r - no internet? (%s)" % (q, err))
    raise RuntimeError("couldn't find %r. Try the street, town and state with commas, a town and state, or type lat,lon" % q)


def osrm_routes(pts, alternatives=True):
    """Driving routes through the points [(lat, lon), ...]. Several choices when it's a plain A -> B trip."""
    base = os.environ.get("GOBAG_OSRM", "https://router.project-osrm.org")
    co = ";".join("%.5f,%.5f" % (lo, la) for la, lo in pts)
    url = "%s/route/v1/driving/%s?overview=full&geometries=geojson&steps=true&alternatives=%s" % (
        base, co, "3" if alternatives and len(pts) == 2 else "false")
    try:
        j = _http_json(url, 45)
    except (OSError, ValueError) as ex:
        raise RuntimeError("couldn't get driving directions (%s)" % str(ex)[:60])
    if j.get("code") != "Ok" or not j.get("routes"):
        raise RuntimeError("no driving route found (%s)" % (j.get("message") or j.get("code") or "unknown"))
    out = []
    for r in j["routes"]:
        roads = collections.Counter()
        for leg in r.get("legs", []):
            for st in leg.get("steps", []):
                nm = (st.get("ref") or st.get("name") or "").split(";")[0].strip()
                if nm:
                    roads[nm] += st.get("distance", 0)
        out.append(dict(miles=r["distance"] / 1609.344, minutes=r["duration"] / 60.0,
                        coords=[(c[1], c[0]) for c in r["geometry"]["coordinates"]], via=[n for n, _ in roads.most_common(3)],
                        straight=False))
    return out


def straight_route(pts):
    coords = []
    for (a, b), (c, d) in zip(pts, pts[1:]):
        n = max(1, int(miles(a, b, c, d) / 3))
        coords += [(a + (c - a) * k / n, b + (d - b) * k / n) for k in range(n)]
    coords.append(pts[-1])
    mi = sum(miles(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1]) for i in range(len(coords) - 1))
    return dict(miles=mi, minutes=mi / 55.0 * 60, coords=coords, via=["straight lines between your points"], straight=True)


def thin(coords, km=1.0):
    out = [coords[0]]
    for c in coords[1:-1]:
        if hav(out[-1][0], out[-1][1], c[0], c[1]) >= km:
            out.append(c)
    if len(coords) > 1:
        out.append(coords[-1])
    return out


def route_samples(coords, step=2.0):
    """Points every `step` miles along the route -> ([(mile, lat, lon)], total miles)"""
    cum = [0.0]
    for i in range(1, len(coords)):
        cum.append(cum[-1] + miles(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1]))
    total = cum[-1]
    out, s, j = [], 0.0, 0
    while True:
        while j < len(cum) - 2 and cum[j + 1] < s:
            j += 1
        seg = (cum[j + 1] - cum[j]) if len(cum) > 1 else 0
        t = ((s - cum[j]) / seg) if seg > 0 else 0.0
        t = min(1.0, max(0.0, t))
        a, b = coords[j], coords[min(j + 1, len(coords) - 1)]
        out.append((s, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        if s >= total:
            break
        s = min(total, s + step)
    return out, total


# ----- the repeater list from the internet (HearHam.com's free open repeater data; no account or token) -----
HH_URL = "https://hearham.com/api/repeaters/v1"
HH_CACHE = GB + "/hearham.json"
HH_MAX_AGE_DAYS = 7


def _hh_tone(v):
    v = str(v if v is not None else "0").strip()
    if v in ("", "0", "0.0"):
        return ""
    if v.upper().startswith("DCS"):
        d = re.sub(r"\D", "", v)
        return ("DCS %03d" % int(d)) if d else ""
    n = _num(v)
    return ("PL %.1f" % n) if n else ""


def hh_row(j):
    """One HearHam record (compact form) -> a repeater in the same shape as our RepeaterBook rows, or None."""
    try:
        out = float(j["f"]) / 1e6
        off = float(j.get("o") or 0) / 1e6
        la, lo = float(j["la"]), float(j["lo"])
    except (KeyError, TypeError, ValueError):
        return None
    if rpt_band(out) not in ("2m", "70cm", "1.25m") or (la == 0 and lo == 0):
        return None
    enc, dec = _hh_tone(j.get("t1")), _hh_tone(j.get("t2"))
    if enc and (not dec or dec == enc):
        txt = enc + (" (send + receive)" if dec else " (send)")
    elif enc and dec:
        txt = "%s (send), %s (receive)" % (enc, dec)
    elif dec:
        txt = dec + " (receive)"
    else:
        txt = ""
    st = []
    if not j.get("op", 1):
        st.append("Off-air")
    if j.get("rs"):
        st.append("Restricted: %s" % j["rs"])
    return dict(out=round(out, 5), inp=round(out + off, 5), off=round(off, 4), tone_txt=txt, mode=(j.get("m") or "FM"),
                call=(j.get("c") or "").upper(), city=(j.get("ci") or "")[:30], comment=(j.get("d") or "")[:200], lat=la, lon=lo,
                approx=True, status=" · ".join(st), digital="", raw={})


def hh_fetch():
    """Download the whole open list once (a few MB) and keep a compact copy on this laptop. -> number of repeaters kept"""
    url = os.environ.get("GOBAG_HEARHAM", HH_URL)
    try:
        data = _http_json(url, 180)
    except (OSError, ValueError) as ex:
        raise RuntimeError("couldn't reach hearham.com - no internet, or the site is down")
    if not isinstance(data, list):
        raise RuntimeError("the repeater site answered with something unexpected")
    keep = []
    for j in data:
        try:
            f = float(j["frequency"]) / 1e6
            la, lo = float(j["latitude"]), float(j["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
        if rpt_band(f) in ("2m", "70cm", "1.25m") and 10 < la < 75 and -170 < lo < -50:      # North America only
            keep.append({"f": j["frequency"], "o": j.get("offset") or 0, "t1": j.get("encode"), "t2": j.get("decode"), "la": la, "lo": lo,
                         "c": j.get("callsign") or "", "ci": j.get("city") or "", "m": j.get("mode") or "FM", "op": 1 if j.get("operational", 1) else 0,
                         "rs": (j.get("restriction") or "")[:40], "d": (j.get("description") or "")[:120]})
    os.makedirs(GB, exist_ok=True)
    _atomic_write(HH_CACHE, json.dumps({"t": time.time(), "total": len(data), "rows": keep}, separators=(",", ":")))
    return len(keep)


def hh_cache_info():
    j = read_json(HH_CACHE)
    return (len(j.get("rows", [])), j.get("t", 0)) if isinstance(j, dict) else None


def hh_load(force=False):
    """-> (rows, note). Uses the copy on this laptop unless it's older than a week (or force); falls back to an old copy if the net is down."""
    info = hh_cache_info()
    note = ""
    if force or not info or time.time() - info[1] > HH_MAX_AGE_DAYS * 86400:
        try:
            hh_fetch()
        except RuntimeError as ex:
            if not info:
                raise
            note = "%s; used the copy from %s" % (ex, time.strftime("%b %d", time.localtime(info[1])))
    j = read_json(HH_CACHE) or {}
    rows = [r for r in (hh_row(x) for x in j.get("rows", [])) if r]
    return rows, note


def trip_repeaters():
    """The repeater list for planning, by the chosen source. -> (rows, plain-English line saying where it came from)"""
    src = tps("trip_source")
    files = load_repeaters()
    if src == "files":
        return files, "your RepeaterBook files (%d repeaters)" % len(files)
    try:
        hh, note = hh_load()
    except RuntimeError as ex:
        return files, "%s, so I used your RepeaterBook files (%d repeaters)" % (str(ex)[:1].upper() + str(ex)[1:], len(files))
    info = hh_cache_info()
    when = time.strftime("%b %d", time.localtime(info[1])) if info else "?"
    if src == "both":
        seen = {(round(r["out"], 3), round(r["inp"], 3), round(r["lat"] or 0, 1), round(r["lon"] or 0, 1)) for r in files}
        add = [r for r in hh if (round(r["out"], 3), round(r["inp"], 3), round(r["lat"], 1), round(r["lon"], 1)) not in seen]
        return files + add, "your files (%d) plus the internet list (%d more, from %s; data from HearHam.com)" % (len(files), len(add), when)
    return hh, "internet list from HearHam.com (%d repeaters, downloaded %s)%s" % (len(hh), when, (" - " + note) if note else "")


def hh_test(force=True):
    """Download now and describe what came back, so problems are easy to spot. -> list of lines"""
    L = []
    try:
        rows, note = hh_load(force=force)
    except RuntimeError as ex:
        return ["Couldn't get it: %s" % ex, "", "Check the internet connection. Your RepeaterBook files still work (press S to change the source)."]
    info = hh_cache_info()
    L.append("Downloaded %d North American repeaters on 2 m, 70 cm and 220 (saved on this laptop)." % len(rows))
    for b in ("2m", "70cm", "1.25m"):
        L.append("  %-5s %5d" % (BAND_LABEL[b], sum(1 for r in rows if rpt_band(r["out"]) == b)))
    withtone = sum(1 for r in rows if r["tone_txt"])
    L.append("  %d have a tone listed, %d are marked off the air" % (withtone, sum(1 for r in rows if "off-air" in r["status"].lower())))
    la, lo, _ = my_position()
    if la is not None:
        near = sorted(rows, key=lambda r: hav(la, lo, r["lat"], r["lon"]))
        n100 = sum(1 for r in rows if miles(la, lo, r["lat"], r["lon"]) <= 100)
        L.append("  %d are within 100 miles of you" % n100)
        L += ["", "Closest to you:"]
        for r in near[:4]:
            L.append("  %-8s %-14s %9.4f %+5.1f  %s  %.0f mi" % (r["call"], r["city"][:14], r["out"], r["off"], r["tone_txt"] or "no tone",
                                                                miles(la, lo, r["lat"], r["lon"])))
    L += ["", "Locations are approximate (about the town). Data from HearHam.com."]
    return L


# ----- picking repeaters -----
def rpt_usable(r):
    st = (r.get("status") or "").lower()
    return not re.search(r"closed|private|off.?air|offline|inactive", st)


def chirp_tone(txt):
    """Our tone text -> what CHIRP wants, or None when this radio can't do it (split / cross tones)."""
    t = (txt or "").strip()
    base = dict(mode="", r=88.5, c=88.5, dcs=23, pol="NN")
    if not t or t.lower() in ("none", "off"):
        return base
    m = re.match(r"^PL ([\d.]+) \(send\)$", t)
    if m:
        return dict(base, mode="Tone", r=float(m.group(1)))
    m = re.match(r"^PL ([\d.]+) \(send \+ receive\)$", t)
    if m:
        return dict(base, mode="TSQL", r=float(m.group(1)), c=float(m.group(1)))
    m = re.match(r"^DCS (\d{1,3})\s?([NIni])?(?: \(send(?: \+ receive)?\))?$", t)
    if m:
        return dict(base, mode="DTCS", dcs=int(m.group(1)), pol="RR" if (m.group(2) or "N").upper() == "I" else "NN")
    return None


BAND_SUFFIX = {"2m": "2M", "1.25m": "22", "70cm": "70"}        # the way the radio's own names end: FLBK2M, FLBK22, FLBK70
NAME_SKIP = {"MT", "MTN", "MOUNT", "MOUNTAIN", "PEAK", "HILL", "HILLS", "RPTR", "REPEATER", "THE", "OF", "LAKE", "CITY"}
# Place codes copied from the radio's own memories. Add or change them in ~/gobag/abbrev.txt, one per line: Fallbrook = FLBK
PLACE_CODES = {"fallbrook": "FLBK", "palomar": "PLMR", "elsinore": "ELNR", "escondido": "ESCO", "vista": "VSTA", "oceanside": "OSDE",
               "carlsbad": "CARA", "san clemente": "SNCL", "black mountain": "BLKM", "canyon lake": "CYNL", "rainbow": "RAIN"}


def place_codes():
    codes = dict(PLACE_CODES)
    for l in read_lines(GB + "/abbrev.txt"):
        k, _, v = l.partition("=")
        if v.strip() and not l.lstrip().startswith("#"):
            codes[k.strip().lower()] = re.sub(r"[^A-Z0-9 ]", "", v.strip().upper())
    return codes


def place_code(text, n):
    """A place name -> n letters: a known code, else the first letter plus the consonants (Fallbrook -> FLBK, Palomar -> PLMR, Vista -> VSTA)."""
    low = re.sub(r"[^a-z ]", " ", (text or "").lower())
    low = " ".join(low.split())
    hit = max((k for k in place_codes() if k in low), key=len, default=None)
    if hit and n <= len(place_codes()[hit]):
        return place_codes()[hit][:n]
    words = [w for w in re.findall(r"[A-Z0-9]+", (text or "").upper()) if w not in NAME_SKIP] or re.findall(r"[A-Z0-9]+", (text or "").upper())
    t = "".join(words)
    if len(t) <= n:
        return t or "RPT"
    cons = [i for i in range(1, len(t)) if t[i] not in "AEIOU"]
    idx = [0] + cons
    if len(idx) > n:
        idx = [0] + cons[: n - 2] + [cons[-1]]
    elif len(idx) < n:
        vow = [i for i in range(len(t) - 1, 0, -1) if t[i] in "AEIOU"]
        idx = sorted(set(idx + vow[: n - len(idx)]))
    return "".join(t[i] for i in idx)[:n]


def short_name(entry, taken, nl=6):
    """A radio name that matches your others: a 4-letter place code, then 2M, 22 or 70 for the band (FLBK2M, ELNR22, ESCO70).
    Never repeats a name that's already in the radio."""
    suf = BAND_SUFFIX.get(entry.get("band") or rpt_band(entry["out"]), "")
    n = max(2, nl - len(suf))
    src = entry.get("city") or entry.get("call") or ("%.0f" % entry["out"])
    base = place_code(src, n)
    for k in [""] + list("BCDEFGHJKLMNPQRSTUVWXYZ"):
        nm = base[: max(1, n - len(k))] + k + suf
        if nm not in taken:
            break
    taken.add(nm)
    return nm


def _tone_match(tone, tt):
    """Does the radio memory's transmit tone `tt` (Hz, 0 = none) match this repeater's tone?"""
    if tone["mode"] in ("Tone", "TSQL"):
        return abs(tt - tone["r"]) < 0.06
    if tone["mode"] == "":
        return tt == 0
    return 0 < tt < 100                                    # DCS memories are stored as a small code number


def radio_match(radio, out, inp, tone):
    """The radio memory that already does the same job as this repeater (same frequencies and tone), or None."""
    for c in (radio["channels"] if radio else []):
        if abs(c["rx"] - out) < 0.0005 and abs(c["tx"] - inp) < 0.0005 and _tone_match(tone, c["tt"]):
            return c
    return None


def plan_trip(coords, reps, radio, reach=20, max_new=40, step=2.0, target=2, bands=("2m", "70cm"), name_len=6):
    """Which repeaters could you most likely use along this route? Covers every stretch of road (twice where possible),
    counts what's already in the radio, and adds the fewest new ones. Coverage is an estimate: straight-line distance
    from the road, not terrain."""
    samples, total = route_samples(coords, step)
    taken = set(c["name"] for c in radio["channels"]) if radio else set()
    free = len(radio["free"]) if radio else 200
    cands, skipped = [], collections.Counter()
    lats = [s[1] for s in samples]
    for r in reps:
        b = rpt_band(r["out"])
        if b not in bands:
            continue
        if r.get("lat") is None:
            skipped["no location in your export"] += 1
            continue
        reachb = reach * BAND_SCALE[b]
        cover = {}
        for k, (mi, la, lo) in enumerate(samples):
            if abs(la - r["lat"]) <= reachb / 69.0:
                d = miles(la, lo, r["lat"], r["lon"])
                if d <= reachb:
                    cover[k] = d
        if not cover:
            continue
        if not rpt_usable(r):
            skipped["closed, private or off the air"] += 1
            continue
        m = (r.get("mode") or "").upper()
        if m and "FM" not in m:
            skipped["digital only (this radio is analog FM)"] += 1
            continue
        tone = chirp_tone(r.get("tone_txt"))
        if tone is None:
            skipped["split/cross tones the radio can't set"] += 1
            continue
        hit = radio_match(radio, r["out"], r["inp"], tone)
        inr = hit is not None
        k0 = min(cover, key=cover.get)
        cands.append(dict(call=r["call"], city=r["city"], out=r["out"], inp=r["inp"], off=r["off"], tone_txt=r.get("tone_txt") or "",
                          tone=tone, status=r.get("status") or "", lat=r["lat"], lon=r["lon"], band=b,
                          comment=(r.get("comment") or "")[:120], dmin=cover[k0], at=samples[k0][0], in_radio=inr, keep=True,
                          name=hit["name"] if hit else "", reach=reachb, _cover=cover, also=[]))
    merged = {}                                            # same frequencies + tone = the same radio memory, however many repeaters share it
    for c in cands:
        key = (round(c["out"], 4), round(c["inp"], 4), c["tone"]["mode"], c["tone"]["r"], c["tone"]["dcs"])
        m = merged.get(key)
        if m is None:
            merged[key] = c
            continue
        for k, d in c["_cover"].items():
            if k not in m["_cover"] or d < m["_cover"][k]:
                m["_cover"][k] = d
        if c["dmin"] < m["dmin"]:
            m["dmin"], m["at"] = c["dmin"], c["at"]
            m["also"].append(m["call"])
            for f in ("call", "city", "status", "lat", "lon", "comment"):
                m[f] = c[f]
        else:
            m["also"].append(c["call"])
    cands = list(merged.values())
    cnt = {b: [0] * len(samples) for b in bands}
    for c in cands:
        if c["in_radio"]:
            for k in c["_cover"]:
                cnt[c["band"]][k] += 1
    chosen, cap = [], min(max_new, free)
    pool = [c for c in cands if not c["in_radio"]]
    while pool and len(chosen) < cap:
        best, bg = None, 0.0
        for c in pool:
            ct = cnt[c["band"]]
            g = sum((2.0 if ct[k] == 0 else 1.0) * (1.0 - 0.5 * d / c["reach"]) for k, d in c["_cover"].items() if ct[k] < target)
            if g > bg + 1e-9 or (best is not None and abs(g - bg) <= 1e-9 and g > 0 and c["dmin"] < best["dmin"]):
                best, bg = c, g
        if best is None or bg < 0.5:
            break
        chosen.append(best)
        pool.remove(best)
        for k in best["_cover"]:
            cnt[best["band"]][k] += 1
    entries = [c for c in cands if c["in_radio"]] + chosen
    entries.sort(key=lambda c: (c["at"], c["out"]))      # in driving order: closest to the start first, closest to the destination last
    for c in entries:
        if not c["in_radio"]:
            c["name"] = short_name(c, taken, name_len)
    gaps = []
    for b in bands:
        anyc = {k for c in cands if c["band"] == b for k in c["_cover"]}
        for kind, test in (("none", lambda k: k not in anyc), ("more", lambda k: cnt[b][k] == 0 and k in anyc)):
            run = None
            for k in range(len(samples) + 1):
                hit = k < len(samples) and test(k)
                if hit and run is None:
                    run = k
                if not hit and run is not None:
                    gaps.append(dict(band=b, kind=kind, a=samples[run][0], b=samples[k - 1][0]))
                    run = None
    for c in entries:
        c.pop("_cover", None)
        c["also"] = c["also"][:4]
    return dict(entries=entries, gaps=gaps, skipped=dict(skipped), total=total, free=free, radio_used=len(radio["channels"]) if radio else 0,
                reach=reach, max_new=max_new, bands=list(bands))


def trip_slug(name):
    return (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:28] or "trip") + "-" + time.strftime("%Y%m%d")


CHIRP_COLS = ["Location", "Name", "Frequency", "Duplex", "Offset", "Tone", "rToneFreq", "cToneFreq", "DtcsCode", "DtcsPolarity",
              "RxDtcsCode", "CrossMode", "Mode", "TStep", "Skip", "Power", "Comment", "URCALL", "RPT1CALL", "RPT2CALL", "DVCODE"]


def chirp_row(e, loc, power="25W"):
    off = e["inp"] - e["out"]
    if abs(off) < 0.0001:
        duplex, offs = "", 0.0
    elif abs(off) <= 12:
        duplex, offs = ("+" if off > 0 else "-"), abs(off)
    else:
        duplex, offs = "split", e["inp"]
    t = e["tone"]
    step = "5.00" if abs((e["out"] * 1000) % 5) < 0.01 or abs((e["out"] * 1000) % 5 - 5) < 0.01 else "12.50"
    note = " ".join(x for x in (e["call"], e["city"], e.get("status", "")) if x)[:40]
    return [loc, e["name"], "%.6f" % e["out"], duplex, "%.6f" % offs, t["mode"], "%.1f" % t["r"], "%.1f" % t["c"], "%03d" % t["dcs"],
            t["pol"], "%03d" % t["dcs"], "Tone->Tone", "FM", step, "", power or "25W", note, "", "", "", ""]      # CHIRP refuses a blank power; a plain watts value like 25W maps to the radio's nearest level


def new_slots(radio):
    """Memory numbers for new repeaters: right after the last one you use, so they're always at the bottom of the list.
    Only if that runs out does it fill empty spots higher up."""
    if not radio:
        return list(range(1, 201))
    last = max([c["n"] for c in radio["channels"]] or [0])
    return [s for s in radio["free"] if s > last] + [s for s in radio["free"] if s < last]


def write_chirp_csv(path, entries, radio, prof=None):
    """A CHIRP CSV of the new repeaters. When the radio's own CSV was given, the new file is that file plus the new
    repeaters (the original is never touched); otherwise it holds just the new ones."""
    import csv
    new = [e for e in entries if not e["in_radio"] and e.get("keep", True)]
    slots = new_slots(radio)
    raw = (radio or {}).get("raw")
    cols = raw["cols"] if raw else CHIRP_COLS
    power = (radio or {}).get("power") or (prof or {}).get("power") or "25W"
    rows = [[r.get(c, "") for c in cols] for r in raw["rows"]] if raw else []
    for e, loc in zip(new, slots):
        d = dict(zip(CHIRP_COLS, chirp_row(e, loc, power)))
        rows.append([d.get(c, "") for c in cols])
    if raw:
        def key(r):
            try:
                return (0, int(float(r[cols.index("Location")])))
            except (ValueError, IndexError):
                return (1, 0)
        rows.sort(key=key)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    return min(len(new), len(slots))


def trip_geojson(trip):
    feats = [{"type": "Feature", "properties": {"kind": "route", "name": trip["name"]},
              "geometry": {"type": "LineString", "coordinates": [[round(lo, 5), round(la, 5)] for la, lo in trip["coords"]]}}]
    for e in trip["entries"]:
        if e["in_radio"] or e.get("keep", True):
            feats.append({"type": "Feature", "properties": {"kind": "stop", "call": e["call"], "name": e["name"], "band": e["band"],
                                                            "new": not e["in_radio"]},
                          "geometry": {"type": "Point", "coordinates": [round(e["lon"], 5), round(e["lat"], 5)]}})
    return {"type": "FeatureCollection", "features": feats}




def trip_out_dir():
    """Where the user's CHIRP files go (they pick it with F on the Trip Planner screen)."""
    d = (settings().get("trip_save_dir") or "").strip()
    return os.path.expanduser(d) if d else HOME + ("/Documents/CHIRP-trips" if PUBLIC else "/Downloads/CHIRP-trips")


def trip_export(trip, radio):
    """Write the CHIRP file (and a copy for Downloads and the browser map). -> list of plain-English lines"""
    os.makedirs(TRIPS, exist_ok=True)
    slug = trip["slug"]
    csvname = slug + "-chirp.csv"
    prof = trip_prof(trip)
    n = write_chirp_csv(TRIPS + "/" + csvname, trip["entries"], radio, prof)
    new = [e for e in trip["entries"] if not e["in_radio"] and e.get("keep", True)]
    trip["exported"] = time.time()
    _atomic_write(TRIPS + "/" + slug + ".json", json.dumps({k: v for k, v in trip.items()}, indent=1))
    if radio and radio.get("raw"):
        out = ["CHIRP file: your %d memories plus %d new repeater%s (your original file is untouched):" % (len(radio["channels"]), n, "" if n == 1 else "s")]
    else:
        out = ["CHIRP file with %d new repeater%s:" % (n, "" if n == 1 else "s")]
    dl = trip_out_dir()
    shown = TRIPS
    try:
        os.makedirs(dl, exist_ok=True)
        shutil.copyfile(TRIPS + "/" + csvname, dl + "/" + csvname)
        shown = dl
    except OSError as ex:
        out.append("(couldn't save in %s: %s)" % (dl.replace(HOME, "~"), ex.strerror or ex))
    out.append("  " + (shown + "/" + csvname).replace(HOME, "~"))
    sl = new_slots(radio)[:n]
    if sl:
        out.append("they go in memories %d to %d%s" % (min(sl), max(sl), " (right after your last one)" if sl == list(range(min(sl), max(sl) + 1)) and radio else ""))
    if len(new) > n:
        out.append("(only %d fit in the radio's free memories; %d were left out)" % (n, len(new) - n))
    if os.path.isdir(OFFMAP):
        try:
            _atomic_write(OFFMAP + "/trip.geojson", json.dumps(trip_geojson(trip), separators=(",", ":")))
            write_repeater_geojson()
            out.append("trip drawn on the Offline Map (reload the map page)")
        except OSError as ex:
            out.append("couldn't update the Offline Map (%s)" % ex.strerror)
    return out


def trip_list():
    out = []
    for p in sorted(glob.glob(TRIPS + "/*.json"), key=os.path.getmtime, reverse=True):
        j = read_json(p)
        if isinstance(j, dict) and j.get("entries") is not None and j.get("slug"):
            out.append(j)
    return out


def trip_build(dest_name, start_name, route, reach, max_new, radio, img, via_names, prof=None):
    prof = prof or trip_profile()
    reps, src_note = trip_repeaters()
    coords = thin(route["coords"], 1.0)
    p = plan_trip(coords, reps, radio, reach=reach, max_new=max_new, bands=trip_bands_for(prof), name_len=int(prof["name_len"]))
    p.update(profile=prof["name"], name=dest_name, slug=trip_slug(dest_name), start=start_name, via=via_names, route_miles=route["miles"],
             minutes=route["minutes"], roads=route["via"], straight=route["straight"], coords=coords, img=img,
             created=time.time(), repeaters_loaded=len(reps), source=src_note)
    return p


def trip_delete(t):
    """Remove a saved trip and its files here (a copy you already moved elsewhere stays there). -> plain-English line"""
    slug = t.get("slug") or ""
    if not slug:
        return "Couldn't tell which files belong to that trip"
    for p in (TRIPS + "/" + slug + ".json", TRIPS + "/" + slug + "-chirp.csv", trip_out_dir() + "/" + slug + "-chirp.csv"):
        try:
            os.remove(p)
        except OSError:
            pass
    try:                                                   # the route drawn on the offline map, if it's this trip's
        gj = read_json(OFFMAP + "/trip.geojson") or {}
        if any((f.get("properties") or {}).get("name") == t.get("name") and (f.get("properties") or {}).get("kind") == "route"
               for f in gj.get("features", [])):
            os.remove(OFFMAP + "/trip.geojson")
    except OSError:
        pass
    return "Deleted %s" % t.get("name", "the trip")


def trip_summary(t):
    new = [e for e in t["entries"] if not e["in_radio"]]
    have = [e for e in t["entries"] if e["in_radio"]]
    L = ["%s: %.0f miles, about %s, via %s" % (t["name"], t["route_miles"], "%dh %02dm" % divmod(int(t["minutes"]), 60),
                                              ", ".join(t["roads"]) or "?"),
         "%d repeater%s already in your radio cover part of the trip; %d new to add (radio has %d free memories)" % (
             len(have), "" if len(have) == 1 else "s", len(new), t["free"])]
    for g in t["gaps"]:
        L.append("%s %s: miles %.0f-%.0f%s" % (BAND_LABEL[g["band"]], "no repeater in your list" if g["kind"] == "none" else "more are in range, "
                                              "raise the limit to add them", g["a"], g["b"], ""))
    for k, v in t["skipped"].items():
        L.append("left out %d: %s" % (v, k))
    if t.get("source"):
        L.append("repeater list: " + t["source"])
    if t["straight"]:
        L.append("route is straight lines (no road routing), so distances along the road are approximate")
    return L


def trip_row(e, w):
    off = e["inp"] - e["out"]
    offs = "simp" if abs(off) < 0.0001 else "%+.1f" % off
    tone = {"": "-", "Tone": "%.1f" % e["tone"]["r"], "TSQL": "%.1f" % e["tone"]["r"], "DTCS": "D%03d" % e["tone"]["dcs"]}[e["tone"]["mode"]]
    state = "in radio" if e["in_radio"] else ("ADD" if e.get("keep", True) else "skip")
    row = "%4.0f %-5s %-6s %-8s %9.4f %5s %-6s %4.1f %s" % (e["at"], BAND_LABEL[e["band"]].replace(" ", ""), e["name"][:6], e["call"][:8], e["out"], offs, tone, e["dmin"], state)
    return row[:w]


class TripScreens:
    def _say_box(self, lines, attr=None):
        scr = self.scr
        h, w = scr.getmaxyx()
        self.begin_frame()
        self.frame(h, w, self.cp(12) | curses.A_BOLD)
        t = " REPEATER TRIP PLANNER "
        self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
        for i, l in enumerate(lines):
            self.put(4 + i, 4, l[: w - 8], attr or self.cp(11))
        scr.refresh()

    def _ask(self, title, initial="", maxlen=70):
        return self._prompt(title, initial, maxlen, None, False)

    def trip_screen(self):
        scr = self.scr
        scr.timeout(1000)
        note = ""
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " REPEATER TRIP PLANNER "
            self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
            prof = trip_profile()
            radio, why, img = profile_radio(prof)
            dflt = kt_default_info() if prof["kind"] == "img" else None
            hi = hh_cache_info()
            files_n = len(load_repeaters())
            src = tps("trip_source")
            L = radio_lines(prof, radio, why, img, dflt) + [
                 ("Repeaters from: %s    Up to %d new per trip" % (
                     {"internet": "the internet (HearHam)", "files": "your RepeaterBook files", "both": "the internet and your files"}[src] +
                     ("  [list: %s]" % (("%d, downloaded %s" % (hi[0], time.strftime("%b %d", time.localtime(hi[1])))) if hi else "not downloaded yet")
                      if src != "files" else ""), tps("trip_max_new")), 0),
                 ("Your RepeaterBook files: %d repeaters    (T tests the internet list)" % files_n, 3),
                 ("Bands to pull from: %s    Reach: %s    (B changes bands)" % (
                     ", ".join(BAND_LABEL[b] for b in trip_bands_for(prof)),
                     ", ".join("%d mi on %s" % (tps("trip_reach") * BAND_SCALE[b], BAND_LABEL[b]) for b in trip_bands_for(prof))), 0)]
            L = L + [("CHIRP files are saved in: %s    (F changes the folder)" % trip_out_dir().replace(HOME, "~"), 0)]
            desc = __import__("textwrap").wrap("WHAT THIS IS: it plans a drive for your radio. Give it a start and a destination and it finds the repeaters along the way, "
                             "leaves out the ones already programmed in your radio, and writes a CHIRP file you load into the radio before you leave. "
                             "Each plan is saved below so you can come back to it.", min(w - 8, 106))
            for di, dl in enumerate(desc):
                self.put(3 + di, 4, dl, self.cp(11))
            dy = len(desc) + 1
            self.box(3 + dy, 3, min(w - 6, 110), "YOUR SETUP", L, self.cp(7) | curses.A_BOLD)
            saved = sorted(trip_list(), key=lambda t: bool(t.get("done")))[:9]          # trips still to do first, finished ones after
            y = 3 + dy + len(L) + 3
            self.put(y, 4, "SAVED TRIPS", self.cp(9) | curses.A_BOLD)
            for i, tr in enumerate(saved):
                nn = len([e for e in tr["entries"] if not e["in_radio"]])
                self.put(y + 1 + i, 4, ("[%d] %-30s %4.0f mi  %2d new  %s%s" % (i + 1, tr["name"][:30], tr["route_miles"], nn,
                                                                              time.strftime("%b %d", time.localtime(tr["created"])),
                                                                              "   ✓ DONE" if tr.get("done") else ""))[: w - 8],
                         self.cp(10) if tr.get("done") else self.cp(11))
            if not saved:
                self.put(y + 1, 4, "none yet - press N to plan one", self.cp(10))
            if note:
                self.put(h - 4, 4, note[: w - 8], self.cp(17) | curses.A_BOLD)
            self.screen_footer("[N] new trip  [1-9] open  [C] mark done  [K] delete  [F] CHIRP folder  [P] radios  [I] radio file  [B] bands  [T] test list  [S] settings" +
                               ("  [D] set default  [R] restore default" if prof["kind"] == "img" else ""))
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            note = ""
            if self.screen_nav(ch):
                return
            k = chr(ch).lower() if 0 < ch < 256 else ""
            if k == "n":
                note = self._trip_new(radio, img) or ""
            elif k.isdigit() and 1 <= int(k) <= len(saved):
                self._trip_results(saved[int(k) - 1], radio)
            elif k in ("c", "k"):
                if not saved:
                    note = "No saved trips yet."
                else:
                    a = self._ask("Which trip? Type its number (1-%d)" % len(saved), "", 2)
                    if a and a.isdigit() and 1 <= int(a) <= len(saved):
                        tr = saved[int(a) - 1]
                        if k == "c":
                            tr["done"] = 0 if tr.get("done") else time.time()
                            _atomic_write(TRIPS + "/" + tr["slug"] + ".json", json.dumps(tr, indent=1))
                            note = "%s marked %s" % (tr["name"], "done" if tr["done"] else "not done")
                        else:
                            ok = self._ask("Delete %s? Type YES" % tr["name"], "", 5)
                            note = trip_delete(tr) if ok and ok.upper() == "YES" else "Not deleted"
            elif k == "f":
                a = self._ask("Folder for your CHIRP files", trip_out_dir().replace(HOME, "~"), 100)
                if a:
                    d = os.path.expanduser(a.strip())
                    try:
                        os.makedirs(d, exist_ok=True)
                        if not os.access(d, os.W_OK):
                            raise OSError(13, "not writable")
                        save_settings(trip_save_dir=a.strip())
                        note = "CHIRP files will be saved in %s" % a.strip()
                    except OSError as ex:
                        note = "Couldn't use that folder: %s" % (ex.strerror or ex)
            elif k == "p":
                note = self._trip_profiles() or ""
            elif k == "i":
                note = self._trip_pickfile(prof) or ""
            elif k in ("d", "r") and prof["kind"] != "img":
                note = "Default images are only for CHIRP .img radios (the KT-8900R). Your original CSV is never changed, so there's nothing to restore."
            elif k == "d":
                if not radio:
                    note = "Pick your radio image first (I)."
                else:
                    a = self._ask("Make this image your default? Type YES", "", 5)
                    if a and a.upper() == "YES":
                        ok, why2 = kt_set_default(img)
                        note = "Saved as your default radio setup." if ok else "Couldn't: " + why2
            elif k == "r":
                self._trip_restore()
            elif k == "b":
                self._trip_bands_pick()
            elif k == "t":
                self._say_box(["Downloading the repeater list (a few MB, one time a week)..."])
                self._view_text("INTERNET REPEATER LIST", "\n".join(hh_test()))
            elif k == "s":
                a = self._ask("Repeater source: INTERNET, FILES or BOTH", tps("trip_source").upper(), 8)
                if a and a.lower() in ("internet", "files", "both"):
                    save_settings(trip_source=a.lower())
                a = self._ask("Reach in miles on 2 m (70 cm uses 80%, 220 uses 85%)", str(tps("trip_reach")), 3)
                if a and a.isdigit() and 3 <= int(a) <= 80:
                    save_settings(trip_reach=int(a))
                a = self._ask("Most new repeaters to add per trip", str(tps("trip_max_new")), 3)
                if a and a.isdigit() and 1 <= int(a) <= 190:
                    save_settings(trip_max_new=int(a))

    def _trip_bands_pick(self):
        scr = self.scr
        scr.timeout(-1)
        try:
            on = set(trip_bands())
            order = ["2m", "70cm", "1.25m"]
            while True:
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                t = " WHICH BANDS TO PULL REPEATERS FROM? "
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                for i, b in enumerate(order):
                    self.put(4 + i * 2, 6, "[%d]  %-6s %s" % (i + 1, BAND_LABEL[b], "ON " if b in on else "off"),
                             self.cp(9) | curses.A_BOLD if b in on else self.cp(10))
                self.put(11, 6, "Press 1, 2 or 3 to turn a band on or off. Enter saves.", self.cp(11))
                scr.refresh()
                ch = scr.getch()
                if ch in (10, 13):
                    if on:
                        save_settings(trip_bands=[b for b in order if b in on])
                        return
                elif ch == 27:
                    return
                elif ord("1") <= ch <= ord("3"):
                    b = order[ch - ord("1")]
                    on.symmetric_difference_update({b})
        finally:
            scr.timeout(1000)

    # ----- radio profiles
    def _trip_profiles(self):
        """Pick, add, edit or delete a radio. -> a short note for the main screen"""
        while True:
            ps = trip_profiles()
            cur = trip_profile()
            opts = ["%s%s   (%s)" % ("● " if p["name"] == cur["name"] else "  ", p["name"], KIND_WORDS[p["kind"]]) for p in ps] + ["+  Add a new radio"]
            pick = self._menu("YOUR RADIOS", opts, next((i for i, p in enumerate(ps) if p["name"] == cur["name"]), 0),
                              "Each radio remembers its bands, memory count and CHIRP file.")
            if pick is None:
                return ""
            if pick == len(ps):
                r = self._profile_new()
                if r:
                    return r
                continue
            p = ps[pick]
            act = self._menu(p["name"].upper(), ["Use this radio", "Edit this radio", "Delete this radio"], 0)
            if act == 0:
                save_settings(trip_profile=p["name"])
                return "Using %s" % p["name"]
            if act == 1:
                self._profile_edit(p)
            elif act == 2:
                if len(ps) == 1:
                    self._view_text("DELETE", "That's your only radio. Add another one first, then delete this one.")
                    continue
                a = self._ask("Delete %s? Type YES" % p["name"], "", 5)
                if a and a.upper() == "YES":
                    rest = [q for q in ps if q["name"] != p["name"]]
                    profiles_save(rest, rest[0]["name"] if cur["name"] == p["name"] else cur["name"])

    def _profile_bands(self, cur=None):
        opts = [("2 m + 70 cm  (most dual-band radios)", ["2m", "70cm"]), ("2 m only", ["2m"]), ("70 cm only", ["70cm"]),
                ("2 m + 70 cm + 220", ["2m", "70cm", "1.25m"]), ("2 m + 220", ["2m", "1.25m"])]
        i = next((k for k, o in enumerate(opts) if cur and o[1] == cur), 0)
        pick = self._menu("WHICH BANDS DOES THIS RADIO HAVE?", [o[0] for o in opts], i, "Only these bands get repeaters.")
        return opts[pick][1] if pick is not None else None

    def _ask_int(self, title, cur, lo, hi):
        a = self._ask(title, str(cur), 4)
        try:
            return max(lo, min(hi, int(a)))
        except (TypeError, ValueError):
            return None

    def _profile_new(self):
        name = self._ask("Radio name (for example Baofeng UV-5R)", "", 30)
        if not name:
            return ""
        have = {p["name"].lower() for p in trip_profiles()}
        base, k = name, 2
        while name.lower() in have:
            name, k = "%s %d" % (base, k), k + 1
        bands = self._profile_bands()
        if not bands:
            return ""
        slots = self._ask_int("How many memory channels does it have? (UV-5R 128, KT-8900R 200, many mobiles 500+)", 128, 10, 2000)
        if not slots:
            return ""
        nl = self._ask_int("Longest channel name it can show, in letters (6 is safe for most; many show 7 or 8)", 6, 3, 16)
        if not nl:
            return ""
        p = dict(PROFILE_DEFAULTS, name=name, bands=bands, slots=slots, name_len=nl)
        note = self._trip_pickfile(p, save=False)
        profiles_save(trip_profiles() + [p], name)
        return "Added %s.  %s" % (name, note or "")

    def _profile_edit(self, p):
        while True:
            opts = ["Name:  %s" % p["name"], "Bands:  %s" % " + ".join(BAND_LABEL[b] for b in p["bands"]), "Memory channels:  %d" % p["slots"],
                    "Longest channel name:  %d letters" % p["name_len"], "Power text in the CSV:  %s" % p["power"],
                    "CHIRP file:  %s" % (os.path.basename(p["file"]) if p["file"] and p["kind"] != "fresh" else "none (fresh file)"), "Done"]
            pick = self._menu("EDIT %s" % p["name"].upper(), opts, 0,
                              "Power text: CHIRP picks the radio's nearest level. 25W is fine for a mobile, 5W for a handheld.")
            if pick is None or pick == 6:
                return
            old = p["name"]
            if pick == 0:
                v = self._ask("Radio name", p["name"], 30)
                if v and (v == old or v.lower() not in {q["name"].lower() for q in trip_profiles()}):
                    p["name"] = v
            elif pick == 1:
                v = self._profile_bands(p["bands"])
                if v:
                    p["bands"] = v
            elif pick == 2:
                v = self._ask_int("Memory channels", p["slots"], 10, 2000)
                if v:
                    p["slots"] = v
            elif pick == 3:
                v = self._ask_int("Longest channel name (letters)", p["name_len"], 3, 16)
                if v:
                    p["name_len"] = v
            elif pick == 4:
                v = self._ask("Power text (for example 25W, 5W, High)", p["power"], 8)
                if v:
                    p["power"] = v
            elif pick == 5:
                self._trip_pickfile(p, save=False)
            ps = [dict(p) if q["name"] == old else q for q in trip_profiles()]
            if not any(q["name"] == p["name"] for q in ps):
                ps.append(dict(p))
            cur = settings().get("trip_profile")
            profiles_save(ps, p["name"] if cur == old else cur)

    def _trip_pickfile(self, prof, save=True):
        """Choose what this radio's trip file is built on: a CHIRP file you already have (new repeaters are added to a copy), or a fresh one."""
        pick = self._menu("CHIRP FILE FOR %s" % prof["name"].upper(),
                          ["Add to a CHIRP file I already have", "Make a fresh CHIRP file (nothing in it yet)"],
                          0 if prof["kind"] != "fresh" else 1,
                          "Your original file is never changed. The new repeaters go into a copy.")
        note = ""
        if pick is None:
            return ""
        if pick == 1:
            prof.update(kind="fresh", file="")
            note = "Fresh file: memories will start at 1."
        else:
            near = chirp_files_near()
            names = [os.path.basename(f) + "   (" + time.strftime("%b %d", time.localtime(os.path.getmtime(f))) + ")" for f in near] + ["Type the file name myself"]
            k = self._menu("PICK THE CHIRP FILE", names, 0, "Looked in Downloads, Documents and the desktop. In CHIRP: File > Save As, type .csv.") if near else len(near)
            if k is None:
                return ""
            if k >= len(near):
                f = self._ask("Where is the CHIRP file? (.csv, or .img for the KT-8900R)", HOME + "/Downloads/", 120)
                if not f:
                    return ""
                f = os.path.expanduser(f)
            else:
                f = near[k]
            kind = "img" if f.lower().endswith(".img") else "csv"
            try:
                rd = kt_read(f) if kind == "img" else csv_radio(f, prof)
            except ValueError as ex:
                self._view_text("CAN'T USE THAT FILE", "%s\n\n%s" % (ex, "Other radios: in CHIRP use File > Save As and choose the CSV type, then pick that file here."
                                                                      if kind == "img" else "In CHIRP use File > Save As and choose the CSV type."))
                return "Can't use that file."
            prof.update(kind=kind, file=f)
            if kind == "img":
                save_settings(trip_img=f)
                if not kt_default_info():
                    kt_set_default(f)
            else:
                prof["slots"] = max(prof["slots"], rd.get("cap") or 0)
                if rd.get("power"):
                    prof["power"] = rd["power"]
            note = "Using %s (%d memories in use, %d free)." % (os.path.basename(f), len(rd["channels"]), len(rd["free"]))
        if save:
            ps = trip_profiles()
            profiles_save([dict(prof) if q["name"] == prof["name"] else q for q in ps])
        return note

    def _trip_new(self, radio, img):
        dest = self._ask("Where are you going? (town, address or lat,lon)", "", 70)
        if not dest:
            return ""
        start = self._ask("Starting from? (Enter = where you are now)", "", 70)
        if start is None:
            return ""
        via = self._ask("Any stops you must pass through? (optional, separate with ;)", "", 100)
        if via is None:
            return ""
        vias = [v.strip() for v in via.split(";") if v.strip()]
        pts, names = [], []
        try:
            if start.strip():
                self._say_box(["Looking up %s..." % start])
                la, lo, nm = geocode(start)
            else:
                la, lo, _ = my_position()
                if la is None:
                    return "I don't know where you are - type a starting place."
                nm = "here"
            pts.append((la, lo))
            names.append(nm)
            for v in vias + [dest]:
                self._say_box(["Looking up %s..." % v])
                la, lo, nm = geocode(v)
                pts.append((la, lo))
                names.append(nm)
        except RuntimeError as ex:
            return str(ex)[:100]
        while True:
            self._say_box(["Getting driving routes (this needs the internet)..."])
            try:
                routes = osrm_routes(pts)
            except RuntimeError as ex:
                a = self._ask("%s. Use straight lines instead? Type YES" % str(ex)[:60], "", 5)
                if a and a.upper() == "YES":
                    routes = [straight_route(pts)]
                else:
                    return str(ex)[:100]
            pick = self._trip_pick(routes, names)
            if isinstance(pick, tuple):                       # add another stop and ask again
                try:
                    la, lo, nm = geocode(pick[1])
                except RuntimeError as ex:
                    return str(ex)[:100]
                pts.insert(-1, (la, lo))
                names.insert(-1, nm)
                continue
            if pick is None:
                return ""
            break
        self._say_box(["Finding repeaters along the way..."])
        prof = trip_profile()
        if not radio:
            a = self._ask("Can't read this radio's file, so I can't tell what's already in it. Continue as if it were empty? Type YES", "", 5)
            if not a or a.upper() != "YES":
                return "Pick this radio's CHIRP file first (I)."
            radio = fresh_radio(prof)
        elif prof["kind"] == "img" and img and not kt_default_info():
            kt_set_default(img)
        trip = trip_build(dest.strip().title() if dest.islower() else dest.strip(), names[0], routes[pick], tps("trip_reach"),
                          tps("trip_max_new"), radio, img, names[1:-1], prof)
        os.makedirs(TRIPS, exist_ok=True)
        _atomic_write(TRIPS + "/" + trip["slug"] + ".json", json.dumps(trip, indent=1))
        self._trip_results(trip, radio)
        return ""

    def _trip_pick(self, routes, names):
        scr = self.scr
        scr.timeout(-1)
        try:
            while True:
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                t = " WHICH ROUTE WILL YOU TAKE? "
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                self.put(3, 4, ("%s  →  %s" % (names[0], names[-1]))[: w - 8], self.cp(9) | curses.A_BOLD)
                y = 5
                for i, r in enumerate(routes[:3]):
                    self.put(y, 4, "[%d]  %.0f miles   %dh %02dm" % (i + 1, r["miles"], r["minutes"] // 60, r["minutes"] % 60), self.cp(17) | curses.A_BOLD)
                    self.put(y + 1, 9, ("via " + ", ".join(r["via"]))[: w - 14], self.cp(11))
                    y += 3
                if len(names) > 2:
                    self.put(y, 4, "Passing through: " + ", ".join(names[1:-1])[: w - 26], self.cp(10))
                    y += 1
                self.put(y + 1, 4, "Not the way you'll go? Press V to add a town or road stop you'll pass through, and it re-routes.", self.cp(10))
                self.put(h - 2, 4, "[1-%d] choose   [V] add a stop on the way   [Esc] cancel" % len(routes[:3]), self.cp(10) | curses.A_BOLD)
                scr.refresh()
                ch = scr.getch()
                if ch == 27:
                    return None
                if ch in (ord("v"), ord("V")):
                    scr.timeout(1000)
                    v = self._ask("Add a stop (town, or a place on the road you'll use)", "", 70)
                    scr.timeout(-1)
                    if v:
                        return ("via", v)
                if ord("1") <= ch <= ord("0") + len(routes[:3]):
                    return ch - ord("1")
        finally:
            scr.timeout(1000)

    def _trip_results(self, trip, radio):
        scr = self.scr
        if radio is None:
            radio = profile_radio(trip_prof(trip))[0]
        top, sel, note = 0, 0, ""
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " TRIP: %s " % trip["name"].upper()
            self.put(1, max(1, (w - len(t)) // 2), t[: w - 2], self.cp(13) | curses.A_BOLD)
            S = trip_summary(trip)
            for i, l in enumerate(S[:4]):
                self.put(3 + i, 3, l[: w - 6], self.cp(9) | curses.A_BOLD if i == 0 else self.cp(11))
            hdr = "%4s %-5s %-6s %-8s %9s %5s %-6s %4s %s" % ("mile", "band", "name", "call", "MHz", "offs", "tone", "away", "status")
            y0 = 3 + min(4, len(S)) + 1
            self.put(y0, 3, hdr[: w - 6], self.cp(10) | curses.A_BOLD)
            rows = trip["entries"]
            vis = max(3, h - y0 - 5)
            sel = max(0, min(sel, len(rows) - 1))
            if sel < top:
                top = sel
            if sel >= top + vis:
                top = sel - vis + 1
            for i, e in enumerate(rows[top: top + vis]):
                at = self.cp(13) | curses.A_BOLD if top + i == sel else (self.cp(11) if e["in_radio"] else self.cp(9) | curses.A_BOLD)
                if not e["in_radio"] and not e.get("keep", True) and top + i != sel:
                    at = self.cp(10)
                self.put(y0 + 1 + i, 3, trip_row(e, w - 6).ljust(w - 6), at)
            if not rows:
                self.put(y0 + 1, 3, "No repeaters from your loaded list are near this route. Import more RepeaterBook data for the states you'll cross.", self.cp(17))
            if note:
                self.put(h - 4, 3, note[: w - 6], self.cp(17) | curses.A_BOLD)
            self.screen_footer("[↑↓] move  [Space] add/skip  [Enter] details  [E] save CHIRP file  [G] gaps/notes")
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            note = ""
            if self.screen_nav(ch):
                return
            if ch == curses.KEY_DOWN:
                sel += 1
            elif ch == curses.KEY_UP:
                sel -= 1
            elif ch == curses.KEY_NPAGE:
                sel += vis
            elif ch == curses.KEY_PPAGE:
                sel -= vis
            elif ch == ord(" ") and rows and not rows[sel]["in_radio"]:
                rows[sel]["keep"] = not rows[sel].get("keep", True)
                sel += 1
            elif ch in (10, 13) and rows:
                e = rows[sel]
                self._view_text("%s %s" % (e["call"], e["city"]), "\n".join(
                    ["%.4f MHz   %s   offset %+.1f MHz (transmit %.4f)" % (e["out"], e["band"], e["inp"] - e["out"], e["inp"]),
                     "Tone: %s" % (e["tone_txt"] or "none"), "Status: %s" % (e["status"] or "not listed"),
                     "Closest to your route: %.1f miles away, around mile %.0f of the trip" % (e["dmin"], e["at"]),
                     "Radio name: %s   (%s)" % (e["name"], "already in your radio" if e["in_radio"] else "new"),
                     ("Same frequencies and tone: %s" % ", ".join(e["also"])) if e.get("also") else "", "", e["comment"]]))
            elif ch in (ord("g"), ord("G")):
                self._view_text("NOTES FOR THIS TRIP", "\n".join(trip_summary(trip) + ["", "Coverage is an estimate: straight-line distance from the road. "
                                                                                    "Hills and mountains will cut it short, so treat these as likely, not certain."]))
            elif ch in (ord("e"), ord("E")):
                self._say_box(["Saving the CHIRP file..."])
                lines = trip_export(trip, radio)
                pf = trip_prof(trip)
                lines += ["", "In CHIRP: open this radio's memories (Download From Radio, or open your saved image),",
                          "then File > Import from file and pick the CSV above. Choose the rows to bring in, then Radio > Upload To Radio."]
                if radio and radio.get("raw"):
                    lines.append("The CSV already holds everything in your file, so you can bring all the rows in. Your original file was not changed.")
                if pf["kind"] == "img":
                    lines.append("After the trip: press R on the main Trip Planner screen to put the radio back to your default.")
                else:
                    lines.append("To go back after the trip, upload your original radio file again (the one you started from).")
                self._view_text("CHIRP FILE SAVED", "\n".join(lines))

    def _trip_restore(self):
        d = kt_default_info()
        if not d:
            self._view_text("RESTORE DEFAULT", "No default image saved yet.\n\nIt's saved from your radio image the first time you plan a trip,\nor press D on the Trip Planner screen to save one now.")
            return
        keep = d["path"].replace(HOME, "~")
        tmp = HOME + "/Desktop/KT8900R-restore-copy.img"
        try:                                               # a throwaway copy that's easy to pick in CHIRP; the safe one is never touched
            os.makedirs(HOME + "/Desktop", exist_ok=True)
            shutil.copyfile(d["path"], tmp)
            os.chmod(tmp, 0o644)
            where = "A copy is on your Desktop: KT8900R-restore-copy.img   (delete it after, it's only for this restore)"
        except OSError as ex:
            tmp = ""
            where = "Couldn't put a copy on the Desktop (%s)." % (ex.strerror or ex)
        self._view_text("PUT THE RADIO BACK TO DEFAULT", "\n".join([
            "Your default radio setup (saved %s) was never changed by any trip." % d["when"], "",
            where,
            "The safe original stays here, read-only, with a hidden backup: " + keep, "",
            "1. Connect the radio's programming cable.",
            "2. Open CHIRP and choose File > Open, then pick the file on your Desktop%s." % (
                " (KT8900R-restore-copy.img)" if tmp else " or type the path " + keep),
            "3. Choose Radio > Upload To Radio (QYT KT8900R) and follow the prompts.", "",
            "That puts every memory back exactly as it was, and the trip repeaters are gone.",
            ] + [
            "If you add a channel to the radio for good, press D on the Trip Planner screen to make that the new default."]))


def trip_cli(argv):
    """gobag.py --trip-plan "Place" [--from X] [--via "a;b"] [--route N] [--img file] [--reach N] [--max-new N]"""
    def opt(name, default=None):
        return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default
    if "--hearham-test" in argv:
        print("\n".join(hh_test()))
        return 0
    dest = opt("--trip-plan")
    if not dest:
        print("Usage: gobag.py --trip-plan \"Barstow, CA\" [--from \"Denver, CO\"] [--via \"Temecula\"] [--route 1] [--img radio.img]")
        return 2
    prof = dict(trip_profile())
    if opt("--radio"):
        prof = next((p for p in trip_profiles() if p["name"].lower() == opt("--radio").lower()), prof)
    if opt("--img"):
        prof.update(kind="img", file=os.path.expanduser(opt("--img")))
    if opt("--csv"):
        prof.update(kind="csv", file=os.path.expanduser(opt("--csv")))
    radio, why, img = profile_radio(prof)
    if radio is None:
        print("Radio file problem: %s" % why)
        return 1
    if prof["kind"] == "img" and img and not kt_default_info():
        kt_set_default(img)
    reach = int(opt("--reach", tps("trip_reach")))
    mx = int(opt("--max-new", tps("trip_max_new")))
    if opt("--source") in ("internet", "files", "both"):
        save_settings(trip_source=opt("--source"))
    if opt("--bands"):
        bm = {"2m": "2m", "2": "2m", "70cm": "70cm", "70": "70cm", "220": "1.25m", "1.25m": "1.25m"}
        chosen = [bm[x.strip().lower()] for x in opt("--bands").split(",") if x.strip().lower() in bm]
        if chosen:
            save_settings(trip_bands=chosen)
    try:
        if opt("--from"):
            la, lo, n0 = geocode(opt("--from"))
        else:
            la, lo, _ = my_position()
            n0 = "here"
        pts, names = [(la, lo)], [n0]
        for v in [x.strip() for x in (opt("--via") or "").split(";") if x.strip()] + [dest]:
            a, b, nm = geocode(v)
            pts.append((a, b))
            names.append(nm)
        try:
            routes = osrm_routes(pts)
        except RuntimeError as ex:
            print("Note: %s - using straight lines" % ex)
            routes = [straight_route(pts)]
    except RuntimeError as ex:
        print(ex)
        return 1
    for i, r in enumerate(routes):
        print("Route %d: %.0f mi, %dh%02dm via %s" % (i + 1, r["miles"], r["minutes"] // 60, r["minutes"] % 60, ", ".join(r["via"])))
    ri = int(opt("--route", 1)) - 1
    trip = trip_build(dest, names[0], routes[min(max(ri, 0), len(routes) - 1)], reach, mx, radio, img or "", names[1:-1], prof)
    print("\n".join(trip_summary(trip)))
    for e in trip["entries"]:
        print(trip_row(e, 100))
    if "--no-export" not in argv:
        print("\n".join(trip_export(trip, radio)))
    return 0




# ---------- minimize to the desktop / open the default web browser ----------
def _xdo(*args):
    try:
        return subprocess.run(["xdotool"] + list(args), capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None


def gobag_window():
    """The window id of the terminal Go Bag Command is running in (None if it can't be found)."""
    if not shutil.which("xdotool"):
        return None
    act = _xdo("getactivewindow")
    wid = act.stdout.strip() if act and act.returncode == 0 else ""
    if wid:
        nm = _xdo("getwindowname", wid)
        cl = _xdo("getwindowclassname", wid)
        txt = ((nm.stdout if nm else "") + " " + (cl.stdout if cl else "")).lower()
        if "go bag" in txt or "terminal" in txt:
            return wid
    r = _xdo("search", "--name", "Go Bag Command")
    ids = [x for x in (r.stdout.split() if r and r.returncode == 0 else []) if x.isdigit()]
    return ids[-1] if ids else None


def minimize_window():
    """Minimizes Go Bag Command so the desktop shows. Open the desktop icon again (or click its button on the
    taskbar) to bring it back - everything keeps running."""
    if not shutil.which("xdotool"):
        return "Minimize needs a small helper: run the Go Bag installer again (or: sudo apt install xdotool)"
    wid = gobag_window()
    if not wid:
        return "Couldn't find the Go Bag Command window"
    r = _xdo("windowminimize", wid)
    return "Minimized - open the Go Bag Command icon to bring it back" if r and r.returncode == 0 else "Couldn't minimize the window"


def open_default_browser():
    """Opens whatever web browser is set as the default (Settings > Preferred Applications)."""
    try:
        d = subprocess.run(["xdg-settings", "get", "default-web-browser"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        d = ""
    if d and shutil.which("gtk-launch"):
        try:
            if subprocess.run(["gtk-launch", d], stdin=subprocess.DEVNULL, capture_output=True, timeout=10).returncode == 0:
                return "Opening your web browser..."
        except (OSError, subprocess.SubprocessError):
            pass
    for b in ("x-www-browser", "sensible-browser", "brave-browser", "firefox", "chromium"):
        p = shutil.which(b)
        if p:
            spawn([p])
            return "Opening your web browser..."
    if shutil.which("xdg-open"):
        spawn(["xdg-open", "https://www.google.com"])
        return "Opening your web browser..."
    return "No web browser was found on this laptop"


# ---------- 5.13: Battery Monitor, home-screen weather, Remote Access, and Field Day export to the Desktop ----------
PWR_LOG = HOME + "/.cache/gobag-power.jsonl"
WXNOW = HOME + "/.cache/gobag-wxnow.json"


def pwr_log_sample(p):
    """The menu writes one battery sample a minute so the Battery Monitor can draw the last hours."""
    if SCREEN_PROC or not p or not p.get("have"):
        return
    now = time.time()
    if now - pwr_log_sample.last < 60:
        return
    pwr_log_sample.last = now
    w, _ = laptop_watts()
    try:
        os.makedirs(os.path.dirname(PWR_LOG), exist_ok=True)
        with open(PWR_LOG, "a") as f:
            f.write(json.dumps([int(now), p["pct"], (p["st"] or "?")[0], round(w, 1) if w else None]) + "\n")
        pwr_log_sample.n += 1
        if pwr_log_sample.n % 120 == 0:
            keep = [l for l in pwr_lines() if int(json.loads(l)[0]) > now - 8 * 3600]
            open(PWR_LOG, "w").write("\n".join(keep) + ("\n" if keep else ""))
    except (OSError, ValueError):
        pass


pwr_log_sample.last, pwr_log_sample.n = 0, 0


def pwr_lines():
    try:
        return [l for l in open(PWR_LOG).read().splitlines() if l.strip()]
    except OSError:
        return []


def pwr_history(hours=6):
    out, since = [], time.time() - hours * 3600
    for l in pwr_lines():
        try:
            t, pct, st, w = json.loads(l)
        except ValueError:
            continue
        if t >= since:
            out.append((t, pct, st, w))
    return out


def pwr_trend(hist, now=None):
    """(percent per hour, minutes of data) from the last 30 minutes on battery; rate None when there isn't enough to say."""
    now = now or time.time()
    h = [x for x in hist if x[0] >= now - 1800]
    run = []
    for x in reversed(h):                       # the current stretch of discharging only
        if x[2] != "d":
            break
        run.append(x)
    run.reverse()
    if len(run) < 2:
        return None, 0
    span = run[-1][0] - run[0][0]
    drop = run[0][1] - run[-1][1]
    if span < 600 or drop <= 0:
        return None, span / 60.0
    return drop / (span / 3600.0), span / 60.0


def spark(vals, lo=None, hi=None):
    blocks = "▁▂▃▄▅▆▇█"
    vv = [v for v in vals if v is not None]
    if vv and lo is None:
        lo = max(0, min(vv) - 5)
        hi = min(100, max(lo + 20, max(vv) + 5))
    lo, hi = (0, 100) if lo is None else (lo, hi)
    return "".join(" " if v is None else blocks[max(0, min(7, int((v - lo) / float(hi - lo) * 7.999)))] for v in vals)


def wifi_signal():
    """(interface, link quality 0-100, dBm) from the kernel, or None."""
    try:
        for l in open("/proc/net/wireless").read().splitlines()[2:]:
            f = l.replace(":", " ").split()
            if len(f) >= 4:
                q, dbm = float(f[2].rstrip(".")), float(f[3].rstrip("."))
                if dbm > 0:
                    dbm -= 256
                return f[0], int(min(100, round(q * 100 / 70.0))), int(dbm)
    except (OSError, ValueError, IndexError):
        pass
    return None


def wifi_word(dbm):
    if dbm >= -55:
        return "excellent", 1
    if dbm >= -65:
        return "good", 1
    if dbm >= -72:
        return "weak - remote screen may lag", 2
    return "very weak - expect lag and dropouts", 2


def remote_status():
    d = dict(vnc="unknown", rdp="unknown", vnc_open=None, rdp_listen=False, clients=[])
    for key, svc in (("vnc", "x11vnc"), ("rdp", "xrdp")):
        r = quiet(["systemctl", "is-active", svc], timeout=3)
        d[key] = (r.stdout.strip() or "unknown") if r else "unknown"
    r = quiet(["ss", "-Htln"], timeout=3)
    for l in (r.stdout.splitlines() if r else []):
        f = l.split()
        if len(f) >= 4:
            if f[3].endswith(":3389"):
                d["rdp_listen"] = True
            if f[3].endswith(":5900"):
                local = f[3].startswith("127.0.0.1") or f[3].startswith("[::1]")
                d["vnc_open"] = (d["vnc_open"] or False) if local else True
                if d["vnc_open"] is None:
                    d["vnc_open"] = False
    r = quiet(["ss", "-Htn", "state", "established", "( sport = :3389 )"], timeout=3)
    for l in (r.stdout.splitlines() if r else []):
        f = l.split()
        if len(f) >= 4:
            d["clients"].append(f[-1].rsplit(":", 1)[0].strip("[]").replace("::ffff:", ""))
    return d


def remote_count():
    r = quiet(["ss", "-Htn", "state", "established", "( sport = :3389 )"], timeout=3)
    return len([l for l in (r.stdout.splitlines() if r else []) if l.strip()])


class WxNow:
    """Keeps the home-screen weather panel fresh: NWS alerts + latest observation + next forecast period, every 15 minutes
    while online. When offline it keeps showing the last good answer, with its age."""

    def __init__(self):
        self.d = read_json(WXNOW) or {}
        self.started = False

    def start(self, watch):
        if self.started:
            return
        self.started = True
        threading.Thread(target=self._run, args=(watch,), daemon=True).start()

    def _run(self, watch):
        while True:
            try:
                lat, lon, _ = watch.loc
                if lat is None:
                    lat, lon, _ = my_position()
                moved = self.d.get("lat") is not None and lat is not None and (abs(self.d["lat"] - lat) > 0.1 or abs(self.d["lon"] - lon) > 0.1)
                due = time.time() - self.d.get("t", 0) > 900 and time.time() - self.d.get("try", 0) > 300
                if lat is not None and (due or (moved and time.time() - self.d.get("try", 0) > 60)):
                    self.fetch(lat, lon)
            except Exception:
                pass
            time.sleep(30)

    def fetch(self, lat, lon):
        self.d["try"] = time.time()
        try:
            props = nws_point(lat, lon)
            d = dict(t=time.time(), lat=lat, lon=lon, alerts=[], obs=None, fc=None)
            try:
                d["alerts"] = [a["event"] for a in nws_alerts(lat, lon) if a.get("event")]
                st = nws_stations(props, lat, lon, 1)
                d["obs"] = st[0] if st else None
                per = nws_get(props["forecast"])["properties"].get("periods", [])
                if per:
                    p = per[0]
                    d["fc"] = "%s: %s, %s°" % (p.get("name"), p.get("shortForecast"), p.get("temperature"))
            except Exception:
                if not d["alerts"] and not d["obs"] and not d["fc"]:
                    raise
            self.d = d
            os.makedirs(os.path.dirname(WXNOW), exist_ok=True)
            json.dump(d, open(WXNOW, "w"))
        except Exception:
            pass


# ----- Field Day / Winter Field Day export, to a folder on the Desktop (works with no internet)
def desktop_dir():
    d = HOME + "/Desktop"
    return d if os.path.isdir(d) else HOME


def fd_howto(log, fd, rows, res):
    kind = log["kind"]
    miss = [q for q in rows if not (q.get("cls") and q.get("sec"))]
    L = ["HOW TO SUBMIT - %s" % log["name"], "Made by Go Bag Command (Bub's Garage) on %s" % time.strftime("%Y-%m-%d %H:%M"), ""]
    L += ["CHECK FIRST", "  Contacts in this log: %d   (duplicates: %d)" % (len(rows), res.get("dupes", 0))]
    if miss:
        L.append("  !! %d contact%s missing the class or section - the checkers reject those lines. Fix them in the Logbook, then export again." % (len(miss), "" if len(miss) == 1 else "s"))
    else:
        L.append("  Every contact has a class and section.")
    L.append("  Your exchange: %s    Call: %s" % (fd_exchange(fd), fd["call"]))
    L.append("")
    if kind == "fd":
        L += ["FILES IN THIS FOLDER",
              "  %s.log      Cabrillo log (the standard contest format)" % fd["call"],
              "  %s.adi      the same contacts as ADIF, for your own records / other loggers" % re.sub(r"[^A-Za-z0-9_-]+", "_", log["name"]),
              "  summary.txt      totals by band and mode, bonus points, score - copy these into the entry form",
              "", "ARRL FIELD DAY - SUBMIT ONLINE (needs internet, any computer or phone)",
              "  1. Open the ARRL Field Day Web Applet:  https://field-day.arrl.org/fdentry.php",
              "  2. Enter your call, class, section, power, operators and the bonus points from summary.txt.",
              "  3. Enter your QSO totals by band and mode from summary.txt.",
              "  4. ARRL's entry page asks for a Cabrillo log (or a list of stations worked by band/mode): upload the .log file.",
              "  5. Submitting through the web applet earns the extra 50 bonus points (the Web Submission bonus in the Logbook).",
              "  Dates and deadlines change every year - check the current ARRL Field Day rules."]
    else:
        L += ["FILES IN THIS FOLDER",
              "  %s.log      Cabrillo log (header has the lines the WFD checker wants)" % fd["call"],
              "  %s.adi      ADIF version - the WFD site accepts this too (it has the required CLASS and ARRL_SECT fields)" % re.sub(r"[^A-Za-z0-9_-]+", "_", log["name"]),
              "  summary.txt      contacts by mode, objectives and score",
              "", "WINTER FIELD DAY - SUBMIT ONLINE (needs internet)",
              "  1. Open the Winter Field Day report page:  https://winterfieldday.org/submit_report.php",
              "  2. Fill in: call used, number of transmitters, category, location (ARRL section), club (optional), operators,",
              "     power source, max power used, and your objective multipliers (listed in summary.txt).",
              "  3. Upload ONE log file: the .log (Cabrillo) or the .adi. The page takes .log .txt .cbr .adi",
              "  4. If you find a mistake, fix it and submit again - the new file replaces the old one.",
              "  Last year the deadline was 11:59 UTC on March 1 - check this year's date.",
              "  Problems with a log: helpdesk@winterfieldday.com"]
    return "\n".join(L) + "\n"


def export_to_desktop(log, rows, res):
    """Writes everything needed to submit this log into one folder on the Desktop. Returns (folder, [file names])."""
    kind = log["kind"]
    contest = kind in ("fd", "wfd")
    name = re.sub(r"[^A-Za-z0-9 _-]+", "", log["name"]).strip() or "Log"
    folder = os.path.join(desktop_dir(), name + " - Export")
    os.makedirs(folder, exist_ok=True)
    made = []

    def put(src, dst):
        shutil.copyfile(src, os.path.join(folder, dst))
        made.append(dst)
    fd = fd_settings()
    adi = export_adif(log, rows)
    put(adi, os.path.basename(adi))
    if contest:
        cab = export_cabrillo(log, rows, res)
        put(cab, os.path.basename(cab))
        put(export_summary(log, res), "summary.txt")
        open(os.path.join(folder, "HOW TO SUBMIT.txt"), "w").write(fd_howto(log, fd, rows, res))
        made.append("HOW TO SUBMIT.txt")
    return folder, made


class PowerRemoteScreens:
    # ---------- battery ----------
    def heavy_jobs(self):
        """What's running that eats battery and that Go Bag Command can stop cleanly: [(name, stop function)]."""
        w, jobs = self.watch, []
        if w.adsb:
            def adsb():
                w.adsb = False
                quiet(["sudo", "-n", "/usr/bin/systemctl", "disable", "--now", "readsb"])
                quiet(["pkill", "-f", "adsb.Caddyfile"])
            jobs.append(("Aircraft Tracker", adsb))
        if w.tak:
            def tak():
                quiet(["sudo", "-n", TAKH, "stop"], timeout=120)
                w.tak = False
            jobs.append(("TAK Server", tak))
        if self.wx.on:
            jobs.append(("Weather Alert listening", self.wx.stop))
        if (w.net or {}).get("ap"):
            jobs.append(("Hotspot", self.hotspot_off))
        tabs = tab_list() if self.tabs else {}
        if "SCANNER" in tabs:
            jobs.append(("Band Scanner", lambda: tmux("kill-window", "-t", ":" + tab_list().get("SCANNER", "0"))))
        return jobs

    def stop_heavy(self, jobs=None):
        jobs = self.heavy_jobs() if jobs is None else jobs
        if not jobs:
            self.say("Nothing heavy is running")
            return
        names = ", ".join(n for n, _ in jobs)
        self.say("Stopping: %s..." % names)

        def go():
            for _, fn in jobs:
                try:
                    fn()
                except Exception:
                    pass
            self.say("Stopped: %s" % names)
        threading.Thread(target=go, daemon=True).start()

    def battery_watch(self):
        """Menu-only, called every pass of the main loop: warns at 30 / 20 / 10 percent on battery, and at 20 and 10
        offers to stop heavy jobs (S = stop, any other key = keep going - it never stops anything by itself)."""
        p = self.watch.power
        bw = self.bat_warn
        if not p or not p.get("have") or p["st"] != "discharging":
            bw.clear()
            return
        pct = p["pct"]
        if pct > 35:
            bw.clear()
            return
        now = time.time()
        for lim in (30, 20, 10):
            if pct <= lim and lim not in bw:
                bw[lim] = now
                msg = "BATTERY %d%% - %s" % (pct, "plug in soon" if lim == 30 else "plug in or shut down")
                self.say(msg)
                if self.tabs:
                    tmux("display-message", "-d", "8000", msg + "   (Alt+1 = menu)")
                if lim <= 20:
                    jobs = self.heavy_jobs()
                    if jobs and not self.confirm and now >= bw.get("snooze", 0):
                        bw["snooze"] = now + 900
                        self.confirm = ("Battery %d%%.  S = stop heavy jobs (%s)" % (pct, ", ".join(n for n, _ in jobs)),
                                        {"s": lambda: self.stop_heavy()})

    def battery_screen(self):
        scr = self.scr
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " BATTERY MONITOR "
            self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
            p = self.watch.power
            lw = min(w - 6, 84)
            x = (w - lw) // 2
            y = 3
            if not p or not p.get("have"):
                self.box(y, x, lw, "BATTERY", [("This laptop reports no battery" + (" (running on AC)." if p and p.get("ac") else "."), 3)])
            else:
                pct, st = p["pct"], p["st"]
                disch = st == "discharging"
                lv = 2 if (disch and pct < 20) else 1 if st in ("charging", "full", "idle") else 0
                hist = pwr_history(6)
                rate, mins = pwr_trend(hist)
                watts, _ = laptop_watts()
                big = big_word(str(pct))
                self.box(y, x, lw, "CHARGE", [("", 0)] * 7)
                for i, r in enumerate(big):
                    self.put(y + 1 + i, x + 3, r, self.lvl(lv))
                self.put(y + 3, x + 3 + len(big[0]), " %", self.lvl(lv))
                ix = x + 3 + len(big[0]) + 8
                state = {"discharging": "ON BATTERY", "charging": "CHARGING", "full": "FULL (on AC)", "idle": "ON AC"}.get(st, st.upper())
                info = [(state, 2 if lv == 2 else 1), ("Drawing %.1f W" % watts if watts and disch else ("Plugged in" if p.get("ac") else ""), 0)]
                if disch and p["secs"]:
                    info.append(("%s left at this draw" % hm(p["secs"]), 2 if p["secs"] < 3600 else 0))
                if disch and rate:
                    info.append(("%s left at the %.0f-minute trend (-%.0f%%/h)" % (hm(pct / rate * 3600), mins, rate), 0))
                elif disch:
                    info.append(("trend: still collecting (needs 10 min on battery)", 3))
                if st == "charging" and p["secs"]:
                    info.append(("full in %s" % hm(p["secs"]), 1))
                for i, (l, lvx) in enumerate(info[:5]):
                    self.put(y + 1 + i, ix, l[: x + lw - ix - 2], self.lvl(lvx))
                y += 9
                bw = lw - 8
                self.box(y, x, lw, "LEVEL", [("", 0), ("", 0)])
                self.put(y + 1, x + 2, bar(pct / 100.0, bw), self.lvl(lv))
                self.put(y + 1, x + 3 + bw, "%3d%%" % pct, self.lvl(lv))
                mk = [" "] * bw
                for lim in (10, 20, 30):
                    mk[min(bw - 1, int(lim / 100.0 * bw))] = "|"
                self.put(y + 2, x + 2, "".join(mk), self.cp(10))
                self.put(y + 2, x + 2 + min(bw - 4, int(0.10 * bw)) + 1, "10", self.cp(10))
                self.put(y + 2, x + 2 + min(bw - 4, int(0.20 * bw)) + 1, "20", self.cp(10))
                self.put(y + 2, x + 2 + min(bw - 4, int(0.30 * bw)) + 1, "30", self.cp(10))
                y += 4
                # history: last 6 hours, one column per few minutes
                cols = lw - 6
                now = time.time()
                vals = []
                for c in range(cols):
                    a, b = now - 6 * 3600 + c * 6 * 3600 / cols, now - 6 * 3600 + (c + 1) * 6 * 3600 / cols
                    xs = [s[1] for s in hist if a <= s[0] < b]
                    vals.append(sum(xs) / len(xs) if xs else None)
                self.box(y, x, lw, "LAST 6 HOURS", [("", 0), ("6h ago" + " " * max(1, cols - 12) + "now", 3)])
                self.put(y + 1, x + 2, spark(vals), self.lvl(lv))
                d1 = [s for s in hist if s[0] >= now - 3600]
                note = ("Used %d%% in the last hour" % max(0, d1[0][1] - d1[-1][1])) if len(d1) >= 2 and d1[0][1] > d1[-1][1] else \
                    ("Gained %d%% in the last hour" % (d1[-1][1] - d1[0][1])) if len(d1) >= 2 and d1[-1][1] > d1[0][1] else \
                    ("collecting history..." if len(hist) < 3 else "")
                self.put(y + 2, x + 2 + max(0, (cols - len(note)) // 2), note, self.cp(10))
                y += 4
            jobs = self.heavy_jobs()
            lines = [("%s" % n, 0) for n, _ in jobs] or [("Nothing heavy is running.", 3)]
            other = [s for s in self.watch.sdr if s != "readsb"]
            if other:
                lines.append(("Also using the SDR (close it yourself): %s" % ", ".join(other), 3))
            lines.append(("It asks before it stops anything.  S = stop the jobs listed above.", 3))
            self.box(y, x, lw, "HEAVY JOBS RUNNING", lines[: max(2, h - y - 5)])
            self.screen_footer("[S] stop heavy jobs (asks first)")
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if self.screen_nav(ch):
                break
            if ch in (ord("s"), ord("S")):
                jobs = self.heavy_jobs()
                if not jobs:
                    self.say("Nothing heavy is running")
                    continue
                i = self._menu("STOP HEAVY JOBS?", ["Stop: " + ", ".join(n for n, _ in jobs), "Keep everything running"], sel=1,
                               note="Nothing is stopped unless you pick the first line")
                self.repaint = True
                if i == 0:
                    self.stop_heavy(jobs)

    # ---------- home-screen weather ----------
    def p_weather(self, nlines=6):
        d = self.wxnow.d
        al = self.wxnow_alerts()
        if not d.get("t"):
            return "WEATHER", [("No weather yet.", 3), ("It downloads on its own", 3), ("when you're online.", 3)]
        age = time.time() - d["t"]
        title = "WEATHER · %s" % (ago(age) if age > 90 else "now")
        L = []
        for a in al[:2]:
            L.append(("!! " + a, 2))
        if len(al) > 2:
            L.append(("   + %d more alerts" % (len(al) - 2), 2))
        if not al:
            L.append(("No active NWS alerts", 1))
        o = d.get("obs")
        if o:
            t = ("%s°F" % o["temp_f"]) if o.get("temp_f") is not None else "-"
            wind = ("wind %s mph" % o["wind_mph"]) if o.get("wind_mph") is not None else ""
            if o.get("gust_mph"):
                wind += " g%s" % o["gust_mph"]
            L.append(("%s %smi  %s  %s" % (o["call"], "%.0f" % o["miles_away"] if o.get("miles_away") is not None else "?", t, wind), 0))
            if o.get("pressure_mb"):
                L.append(("pressure %.0f mb" % o["pressure_mb"], 3))
        if d.get("fc"):
            L.append((d["fc"], 0))
        if age > 3 * 3600:
            L.append(("(old data - needs internet)", 2))
        return title, L[:nlines]

    def wxnow_alerts(self):
        out = list(self.wxnow.d.get("alerts") or [])
        a = self.wx.active()
        if a and a["name"] not in out:
            out.insert(0, a["name"])
        return out

    # ---------- remote access ----------
    def remote_screen(self):
        scr = self.scr
        st, last = None, 0
        while True:
            if st is None or time.time() - last > 3:
                st, last = remote_status(), time.time()
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " REMOTE ACCESS "
            self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
            lw = min(w - 6, 92)
            x = (w - lw) // 2
            y = 3
            ready = st["vnc"] == "active" and st["rdp"] == "active" and st["rdp_listen"] and st["vnc_open"] is False
            ip = self.get_ip()
            head = [("READY - connect with Remmina (RDP) to %s" % ip, 1) if ready else ("NOT READY - see the lines below", 2),
                    ("Pick \"Real Desktop\" at the xrdp login and enter the VNC password.", 3)]
            y += self.box(y, x, lw, "STATUS", head)
            bl = [(c, 0) for c in []]
            lines = [("RDP (xrdp)        %s" % ("running, listening on 3389" if st["rdp"] == "active" and st["rdp_listen"] else st["rdp"].upper()),
                      1 if st["rdp"] == "active" and st["rdp_listen"] else 2),
                     ("Screen sharing    %s" % ("running (x11vnc)" if st["vnc"] == "active" else st["vnc"].upper()), 1 if st["vnc"] == "active" else 2)]
            if st["vnc_open"] is True:
                lines.append(("!! VNC port 5900 is open to the whole network - it should be localhost only", 2))
            elif st["vnc_open"] is False:
                lines.append(("VNC port 5900     local only (safe - reached through RDP)", 1))
            else:
                lines.append(("VNC port 5900     not listening", 2))
            n = len(st["clients"])
            lines.append(("Connected now     %s" % (("%d - %s" % (n, ", ".join(sorted(set(st["clients"]))))) if n else "nobody"), 1 if n else 3))
            bl_dir = glob.glob("/sys/class/backlight/*/brightness")
            if bl_dir:
                v = sysval(bl_dir[0])
                lines.append(("Laptop screen     %s" % ("dark (a remote session is dimming it)" if v == 0 else "on"), 3 if v else 0))
            y += self.box(y, x, lw, "SERVICES", lines)
            ws = wifi_signal()
            wl = []
            if ws:
                word, lvl_ = wifi_word(ws[2])
                wl.append(("Wi-Fi signal   %d dBm  (%d%% link) - %s" % (ws[2], ws[1], word), lvl_))
            else:
                wl.append(("Wi-Fi signal   not on Wi-Fi (or can't read it)", 3))
            wl.append(("Connect to this IP:  %s" % ip, 0))
            y += self.box(y, x, lw, "NETWORK", wl)
            tips = []
            if ws and ws[2] < -65:
                tips.append("Weak Wi-Fi is the biggest cause of lag: move closer to the router, or plug in Ethernet.")
            r = quiet(["xfconf-query", "-c", "xfwm4", "-p", "/general/use_compositing"], timeout=3)
            if r and r.stdout.strip() == "true":
                tips.append("Window compositing is ON - turning it off makes remote screens much faster:")
                tips.append("   Settings > Window Manager Tweaks > Compositor > untick \"Enable display compositing\"")
            try:
                gov = open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor").read().strip()
                if gov == "powersave" and not (self.watch.power or {}).get("st") == "discharging":
                    tips.append("The CPU is in power-saving mode, which can feel sluggish remotely.")
            except OSError:
                pass
            if not ready:
                tips.append("If it won't connect, on this laptop run:  sudo systemctl restart x11vnc xrdp")
            if not tips:
                tips.append("Nothing to fix - if it still lags, close busy Brave tabs on this laptop.")
            self.box(y, x, lw, "TIPS", [(t_, 0 if t_.startswith("   ") or "ON" not in t_ else 2) for t_ in tips][: max(2, h - y - 5)])
            self.screen_footer("")
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if self.screen_nav(ch):
                break


HEADER_ZONES = ["UTC", "Eastern", "Central", "Mountain", "Hawaii", "London"]


def nice(name):
    return re.sub(r"\s*\(.*?\)", "", name).strip()


# ---------- HRL FT8: a DOS-style FT8 station (decode with jt9, transmit with ft8_lib, key the radio through the Digirig) ----------
import array, fcntl, struct, tempfile, termios, wave
FT8_RATE = 12000
SLOT = 15.0                    # one FT8 period, seconds (the bench tests shorten this)
DEC_AT_FT4 = 5.6               # FT4: the signal ends about 5.0 s into its 7.5 s period
DEC_AT = 13.8                  # decode this long after the period starts (the signal ends at about 13.1 s)
TX_OFF = 0.5                   # audio starts this long after the period starts, like WSJT-X
FT8_BIN = HOME + "/gobag/bin"
FT8_DEFAULT = {"mode": "FT8", "dial": 28.074, "tx_hz": 1500, "depth": 2, "cq_par": 0, "src": "", "sink": "", "port": "", "line": "RTS"}
GRID_RE = re.compile(r"^[A-R]{2}[0-9]{2}$")
REP_RE = re.compile(r"^[+-]\d{2}$")
RREP_RE = re.compile(r"^R[+-]\d{2}$")


def ft8_tool(name):
    p = shutil.which(name)
    if p:
        return p
    p = FT8_BIN + "/" + name
    return p if os.access(p, os.X_OK) else None


def ft8_cfg():
    c = dict(FT8_DEFAULT)
    c.update(settings().get("ft8") or {})
    return c


def ft8_freqs(mode="FT8"):
    return sorted({f for f, m in SPOTS if m == mode})


def ft8_rep(snr):
    return "%+03d" % max(-30, min(30, int(round(snr))))


def ft8_time_sync():
    """(offset in seconds or None, text). FT8 needs the clock right to within about a second."""
    if shutil.which("chronyc"):
        r = quiet(["chronyc", "tracking"], 3)
        m = re.search(r"System time\s*:\s*([\d.]+) seconds (fast|slow)", r.stdout) if r and r.returncode == 0 else None
        if m:
            off = float(m.group(1)) * (1 if m.group(2) == "fast" else -1)
            return off, "%+.3f s" % off
    r = quiet(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], 3)
    if r and r.stdout.strip() == "yes":
        return 0.0, "synced"
    return None, "not synced"


def ft8_parse(msg, me):
    """Split a decoded FT8 message: kind is cq / tome (addressed to you) / other."""
    t = msg.upper().replace("<", "").replace(">", "").split()
    d = dict(kind="other", frm="", to="", fld="", grid="")
    if len(t) >= 2 and t[0] == "CQ":
        d.update(kind="cq", frm=t[2] if len(t) >= 4 else t[1], grid=t[-1] if len(t) >= 3 and GRID_RE.match(t[-1]) else "")
    elif len(t) >= 2 and t[0] == me:
        d.update(kind="tome", to=me, frm=t[1], fld=t[2] if len(t) >= 3 else "")
        if GRID_RE.match(d["fld"]):
            d["grid"] = d["fld"]
    elif t:
        d.update(to=t[0], frm=t[1] if len(t) > 1 else "")
    return d


DEC_RE = re.compile(r"^\s*(\d{4,6})\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+(\d+)\s+(?:[~@:]\s+)?(.+?)\s*$")


def ft8_parse_lines(text):
    out = []
    for l in text.splitlines():
        if "DecodeFinished" in l or not l.strip():
            continue
        m = DEC_RE.match(l)
        if m:
            msg = re.sub(r"(\s+[a-z]\d?|\s+\?)$", "", m.group(5).strip())      # jt9 adds a tag like "a1" on some lines
            if msg and msg.upper() not in ("~",):
                out.append(dict(snr=int(float(m.group(2))), dt=float(m.group(3)), hz=int(m.group(4)), msg=msg.upper().lstrip("~ ").strip()))
    return out


def ft8_sources():
    if not shutil.which("pactl"):
        return []
    r = quiet(["pactl", "list", "short", "sources"], 3)
    return [l.split("\t")[1] for l in (r.stdout.splitlines() if r else []) if l.count("\t") >= 1 and not l.split("\t")[1].endswith(".monitor")]


def ft8_pick(names, saved, default=None):
    if saved in names:
        return saved
    d = next((n for n in names if is_digirig(n)), None)
    return d or (default if default in names else (names[0] if names else None))


def ft8_port(saved=""):
    if saved and os.path.exists(saved):
        return saved
    for p in sorted(glob.glob("/dev/serial/by-id/*")):
        if re.search(r"cp210|silicon", p, re.I):
            return p
    return "/dev/ttyUSB0" if os.path.exists("/dev/ttyUSB0") else None


class Ptt:
    """Keys the radio with the RTS (or DTR) line of the Digirig's serial port."""
    def __init__(self, port, line="RTS"):
        self.port, self.line, self.fd = port, line, None

    def open(self):
        self.fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        self.set(False)

    def set(self, on):
        if self.fd is None:
            return
        for bit, mine in ((termios.TIOCM_RTS, self.line == "RTS"), (termios.TIOCM_DTR, self.line == "DTR")):
            fcntl.ioctl(self.fd, termios.TIOCMBIS if (on and mine) else termios.TIOCMBIC, struct.pack("I", bit))

    def close(self):
        try:
            self.set(False)
            os.close(self.fd)
        except Exception:
            pass
        self.fd = None


def wav_trim(src, dst):
    """Cut the silence ft8_lib puts before and after the signal, so it can start exactly when we say."""
    with wave.open(src, "rb") as w:
        rate, n = w.getframerate(), w.getnframes()
        a = array.array("h")
        a.frombytes(w.readframes(n))
    first = next((i for i, v in enumerate(a) if abs(v) > 150), 0)
    last = next((i for i in range(len(a) - 1, -1, -1) if abs(a[i]) > 150), len(a) - 1)
    with wave.open(dst, "wb") as o:
        o.setnchannels(1)
        o.setsampwidth(2)
        o.setframerate(rate)
        o.writeframes(a[first:last + 1].tobytes())
    return (last - first + 1) / float(rate)


class Ft8Engine:
    @property
    def mode(self):
        return "FT4" if self.cfg.get("mode") == "FT4" else "FT8"

    @property
    def slot(self):                      # one period: 15 s for FT8, 7.5 s for FT4 (SLOT may be shortened by bench tests)
        return SLOT if self.mode == "FT8" else SLOT / 2

    @property
    def dec_at(self):                    # decode when the signal is finished (FT8 ends near 13.1 s, FT4 near 5.0 s)
        return DEC_AT if self.mode == "FT8" else DEC_AT_FT4 * SLOT / 15

    def __init__(self, book, cfg):
        self.book, self.cfg = book, cfg
        self.me = pat_mycall().split("-")[0]
        h = settings().get("home")
        self.mygrid = grid(h[0], h[1])[:4].upper() if h and len(h) == 2 else ""
        self.alive = True
        self.lock = threading.Lock()
        self.buf, self.total = b"", 0
        self.decodes, self.nid, self.events = [], 0, collections.deque(maxlen=30)
        self.tmp = tempfile.mkdtemp(prefix="hrlft8-")
        self.src = ft8_pick(ft8_sources(), cfg.get("src"), (quiet(["pactl", "get-default-source"], 3) or type("x", (), {"stdout": ""})).stdout.strip())
        names, dflt = audio_outputs()
        self.sink = cfg.get("sink") if cfg.get("sink") in names else next((n for n in names if is_digirig(n)), dflt)
        self.decoder = "jt9" if ft8_tool("jt9") else ("decode_ft8" if ft8_tool("decode_ft8") else None)
        self.proc = None
        self.armed, self.ptt, self.on_air = False, None, False
        self.q, self.tx_next, self.cq_on, self.cq_count, self.tx_proc = None, None, False, 0, None
        self.worked, self.heard, self.last_peak, self.decoding = [], 0, 0, False
        self.dec_ms = 0

    # ----- events
    def ev(self, text):
        self.events.append((time.time(), text))

    # ----- audio in
    def start(self):
        if not shutil.which("parec"):
            self.ev("parec is missing - install pulseaudio-utils")
        elif not self.src:
            self.ev("No sound input found - plug in the Digirig")
        else:
            self.proc = subprocess.Popen(["parec", "--device=" + self.src, "--format=s16le", "--rate=%d" % FT8_RATE, "--channels=1",
                                          "--latency-msec=50"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            threading.Thread(target=self._reader, daemon=True).start()
        if not self.decoder:
            self.ev("No decoder - run the Go Bag installer again (it installs jt9 and ft8_lib)")
        threading.Thread(target=self._rx_loop, daemon=True).start()
        threading.Thread(target=self._tx_loop, daemon=True).start()

    def _reader(self):
        fd = self.proc.stdout.fileno()
        while self.alive:
            try:
                d = os.read(fd, 2400)
            except OSError:
                break
            if not d:
                break
            with self.lock:
                self.buf = (self.buf + d)[-FT8_RATE * 2 * 45:]
                self.total += len(d) // 2
        if self.alive:
            self.ev("Sound input stopped")

    def level(self):
        """Peak of the last half second as dBFS (None with no sound)."""
        with self.lock:
            chunk = self.buf[-FT8_RATE:]
        if len(chunk) < 200:
            return None
        a = array.array("h")
        a.frombytes(chunk[: len(chunk) // 2 * 2])
        pk = max(max(a), -min(a))
        return 20 * math.log10(max(pk, 1) / 32768.0)

    def _slice(self, S):
        n = int(min(time.time() - S, self.slot) * FT8_RATE)
        with self.lock:
            base = self.total - len(self.buf) // 2
            start = self.total - n
            off = (start - base) * 2
            data = self.buf[max(0, off):max(0, off) + n * 2]
            if off < 0:
                data = b"\0" * (-off) + data
        full = int(self.slot * FT8_RATE) * 2
        return (data + b"\0" * full)[:full]

    # ----- decode
    def _write_wav(self, path, data):
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(FT8_RATE)
            w.writeframes(data)

    def run_decoder(self, path):
        if self.decoder == "jt9":
            r = quiet([ft8_tool("jt9"), "-8" if self.mode == "FT8" else "-5", "-d", str(self.cfg.get("depth", 2)), "-a", self.tmp, "-t", self.tmp, path], 30)
        elif self.decoder:
            r = quiet([ft8_tool("decode_ft8")] + (["-ft4"] if self.mode == "FT4" else []) + [path], 30)
        else:
            return []
        return ft8_parse_lines(r.stdout if r else "")

    def _rx_loop(self):
        last = None
        while self.alive:
            now = time.time()
            S = now - now % self.slot
            if now >= S + self.dec_at and S != last:
                last = S
                self.decoding = True
                t0 = time.time()
                try:
                    p = os.path.join(self.tmp, time.strftime("%y%m%d_%H%M%S", time.gmtime(S)) + ".wav")
                    self._write_wav(p, self._slice(S))
                    got = self.run_decoder(p)
                    try:
                        os.remove(p)
                    except OSError:
                        pass
                except Exception as ex:
                    got = []
                    self.ev("Decode problem: %s" % str(ex)[:50])
                self.dec_ms = int((time.time() - t0) * 1000)
                self.decoding = False
                self.heard = len(got)
                rows = []
                for g in got:
                    self.nid += 1
                    d = dict(id=self.nid, S=S, par=int(S // self.slot) % 2, tx=False, **g)
                    d.update(ft8_parse(d["msg"], self.me))
                    rows.append(d)
                self.decodes = (self.decodes + rows)[-400:]
                try:
                    self.autoseq(S, rows)
                except Exception as ex:
                    self.ev("Auto-sequence problem: %s" % str(ex)[:50])
            else:
                time.sleep(0.05)

    # ----- the QSO machine
    def call_station(self, d):
        """Answer a CQ (or someone who called you). Returns text to show."""
        if d["kind"] == "other":
            return "That is two other stations talking - pick a CQ"
        if self.q:
            return "Already in a contact with %s - press H to halt first" % self.q["call"]
        if not self.armed:
            return "TX is disarmed - press T to arm it first"
        self.cq_on = False
        self.q = dict(call=d["frm"], grid=d["grid"], txp=1 - d["par"], stage="start", tries=0, rst_s="", rst_r="", t0=time.time(),
                      logged=False, msg="", final=False, snr=d["snr"])
        if d["kind"] == "tome":
            self._advance(d["fld"], d["snr"])
        else:
            self._say_next("%s %s %s" % (d["frm"], self.me, self.mygrid))
        self._send(self.q["msg"], self.q["txp"])
        return "Calling %s" % d["frm"]

    def _say_next(self, msg, final=False):
        self.q["msg"], self.q["final"] = msg, final

    def _advance(self, fld, snr):
        q = self.q
        rep = ft8_rep(snr)
        if RREP_RE.match(fld):
            q["rst_r"] = fld[1:]
            q["rst_s"] = q["rst_s"] or rep
            self._log(q)
            self._say_next("%s %s RR73" % (q["call"], self.me))
            q["stage"] = "rr73"
        elif REP_RE.match(fld):
            q["rst_r"] = fld
            q["rst_s"] = rep
            self._say_next("%s %s R%s" % (q["call"], self.me, rep))
            q["stage"] = "r"
        elif fld in ("RRR", "RR73"):
            self._log(q)
            self._say_next("%s %s 73" % (q["call"], self.me), final=True)
            q["stage"] = "73"
        elif fld == "73":
            self._log(q)
            self.q, self.tx_next = None, None
            self.ev("Contact with %s complete" % q["call"])
            return False
        else:                                   # a grid square, or nothing: answer with a report
            if GRID_RE.match(fld):
                q["grid"] = fld
            q["rst_s"] = rep
            self._say_next("%s %s %s" % (q["call"], self.me, rep))
            q["stage"] = "rep"
        q["tries"] = 0
        return True

    def autoseq(self, S, rows):
        par = int(S // self.slot) % 2
        if self.q:
            q = self.q
            if par == 1 - q["txp"]:                           # the other station's period
                mine = [d for d in rows if d["kind"] == "tome" and d["frm"] == q["call"]]
                if mine:
                    d = mine[-1]
                    q["snr"] = d["snr"]
                    if self._advance(d["fld"], d["snr"]):
                        self._send(q["msg"], q["txp"])
                elif self.tx_next is None:
                    q["tries"] += 1
                    limit = 2 if q["stage"] in ("rr73", "73") else 4
                    if q["tries"] > limit:
                        self.ev("No answer from %s - gave up" % q["call"])
                        self.q = None
                    else:
                        self._send(q["msg"], q["txp"])
            return
        if not self.cq_on or not self.armed:
            return
        callers = [d for d in rows if d["kind"] == "tome"]
        if callers and par == 1 - self.cfg.get("cq_par", 0):
            d = callers[0]
            self.q = dict(call=d["frm"], grid=d["grid"], txp=self.cfg.get("cq_par", 0), stage="start", tries=0, rst_s="", rst_r="",
                          t0=time.time(), logged=False, msg="", final=False, snr=d["snr"])
            self.cq_on = False
            self.ev("%s answered your CQ" % d["frm"])
            if self._advance(d["fld"], d["snr"]):
                self._send(self.q["msg"], self.q["txp"])
        elif par == 1 - self.cfg.get("cq_par", 0) and self.tx_next is None:
            if self.cq_count >= 10:
                self.cq_on = False
                self.ev("CQ stopped - nobody answered 10 times")
            else:
                self.cq_count += 1
                self._send("CQ %s %s" % (self.me, self.mygrid), self.cfg.get("cq_par", 0))

    def start_cq(self):
        if not self.armed:
            return "TX is disarmed - press T to arm it first"
        self.q, self.cq_on, self.cq_count = None, True, 0
        return "Calling CQ in the %s period - it sends on the next one" % ("even" if self.cfg.get("cq_par", 0) == 0 else "odd")

    def halt(self):
        self.cq_on, self.q, self.tx_next = False, None, None
        p = self.tx_proc
        if p and p.poll() is None:
            p.kill()
        self.ev("Halted")

    def _log(self, q):
        if q.get("logged"):
            return
        q["logged"] = True
        try:
            lg = self.book.active()
            row = dict(ts=q["t0"], call=q["call"], band=band_for_mhz(self.cfg["dial"]) or "", mode=self.mode, freq=self.cfg["dial"] * 1000.0,
                       rst_s=q["rst_s"], rst_r=q["rst_r"], grid=q["grid"], my_call=self.me, my_grid=self.mygrid, source="ft8")
            if lg["kind"] in ("fd", "wfd"):
                row["my_exch"] = fd_exchange(fd_settings())
            self.book.add(lg["id"], **row)
            self.worked.append(q["call"])
            self.ev("LOGGED %s into %s" % (q["call"], lg["name"]))
        except Exception as ex:
            self.ev("Could not log: %s" % str(ex)[:50])

    # ----- transmit
    def _send(self, msg, parity):
        try:
            tool = ft8_tool("gen_ft8")
            if not tool:
                raise RuntimeError("gen_ft8 is missing - run the installer again")
            raw, trim = os.path.join(self.tmp, "tx_raw.wav"), os.path.join(self.tmp, "tx.wav")
            hz = str(self.cfg.get("tx_hz", 1500))
            tries = [[tool, msg, raw, hz]] if self.mode == "FT8" else [[tool, msg, raw, "-ft4", hz], [tool, msg, raw, hz, "-ft4"], [tool, "-ft4", msg, raw, hz]]
            secs, err = None, "gen_ft8 failed"
            for cmd in tries:
                if os.path.exists(raw):
                    os.remove(raw)
                r = quiet(cmd, 20)
                if r and r.returncode == 0 and os.path.exists(raw):
                    secs = wav_trim(raw, trim)
                    if self.mode == "FT8" or 3.5 < secs < 5.6:      # an FT4 message is about 4.5 s; 12 s means the tool ignored FT4
                        break
                    secs = None
                    err = "this gen_ft8 has no FT4 - run the installer again"
                else:
                    err = "gen_ft8 failed: %s" % ((r.stderr or r.stdout) if r else "no run")[:50]
            if secs is None:
                raise RuntimeError(err)
        except Exception as ex:
            self.ev("Cannot build the message: %s" % str(ex)[:60])
            self.tx_next = None
            return
        self.tx_next = dict(msg=msg, parity=parity, path=trim)

    def _next_slot(self, parity):
        now = time.time()
        S = now - now % self.slot
        if int(S // self.slot) % 2 == parity and now < S + 1.4 * SLOT / 15:
            return S
        S += self.slot
        if int(S // self.slot) % 2 != parity:
            S += self.slot
        return S

    def set_ptt(self, on):
        if self.ptt:
            self.ptt.set(on)

    def _tx_loop(self):
        while self.alive:
            job = self.tx_next
            if not job or not self.armed or not self.ptt:
                time.sleep(0.05)
                continue
            S = self._next_slot(job["parity"])
            t_ptt = S + TX_OFF - 0.25 * SLOT / 15
            while time.time() < t_ptt and self.alive:
                if self.tx_next is not job or not self.armed:
                    break
                time.sleep(0.02)
            if self.tx_next is not job or not self.armed or not self.alive:
                continue
            self.tx_next = None
            try:
                self.set_ptt(True)
                self.on_air = job["msg"]
                while time.time() < S + TX_OFF:
                    time.sleep(0.005)
                self.tx_proc = subprocess.Popen(["paplay", "--device=" + (self.sink or ""), job["path"]],
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                t_end = time.time() + (14.5 if self.mode == "FT8" else 6.5) * SLOT / 15
                while self.tx_proc.poll() is None and time.time() < t_end:
                    time.sleep(0.02)
                if self.tx_proc.poll() is None:
                    self.tx_proc.kill()
            except Exception as ex:
                self.ev("TX problem: %s" % str(ex)[:50])
            finally:
                self.set_ptt(False)
                self.on_air = False
            self.nid += 1
            self.decodes = (self.decodes + [dict(id=self.nid, S=S, par=job["parity"], tx=True, snr=None, dt=None, hz=self.cfg.get("tx_hz", 1500),
                                                 msg=job["msg"], kind="tx", frm=self.me, to="", fld="", grid="")])[-400:]
            if self.q and self.q.get("final") and job["msg"] == self.q["msg"]:
                self.ev("Contact with %s complete" % self.q["call"])
                self.q = None

    def arm(self):
        """Open the serial port. Returns '' when ready, otherwise the reason it can't."""
        if not ft8_tool("gen_ft8"):
            return "gen_ft8 is missing - run the Go Bag installer again"
        if not shutil.which("paplay"):
            return "paplay is missing - install pulseaudio-utils"
        if not self.sink:
            return "No sound output found - plug in the Digirig"
        port = ft8_port(self.cfg.get("port", ""))
        if not port:
            return "No serial port for the Digirig (/dev/ttyUSB0) - is it plugged in?"
        off, _ = ft8_time_sync()
        if off is None or abs(off) > 0.5:
            return "The clock is not synced (FT8 stations would not hear you). Connect to the internet or GPS time first"
        try:
            self.ptt = Ptt(port, self.cfg.get("line", "RTS"))
            self.ptt.open()
        except OSError as ex:
            self.ptt = None
            return "Cannot open %s: %s (is Packet or APRS Mode using it? Is your user in the dialout group?)" % (port, ex.strerror or ex)
        self.armed = True
        return ""

    def disarm(self):
        self.armed = False
        self.halt()
        if self.ptt:
            self.ptt.close()
            self.ptt = None

    def stop(self):
        self.alive = False
        try:
            self.disarm()
        except Exception:
            pass
        if self.proc:
            try:
                self.proc.kill()
            except Exception:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ----- self-test (no radio involved)
    def selftest(self):
        out = []
        out.append(("Clock", "%s" % ft8_time_sync()[1]))
        out.append(("Decoder", self.decoder or "MISSING (jt9 / decode_ft8)"))
        g = ft8_tool("gen_ft8")
        out.append(("Encoder (gen_ft8)", g or "MISSING"))
        out.append(("Sound input", self.src or "none found"))
        out.append(("Sound output", self.sink or "none found"))
        lv = self.level()
        out.append(("Input level", "no sound yet" if lv is None else "%.0f dBFS" % lv))
        out.append(("Serial port", ft8_port(self.cfg.get("port", "")) or "not found"))
        if g and self.decoder:
            p = os.path.join(self.tmp, time.strftime("%y%m%d_%H%M%S", time.gmtime()) + ".wav")
            msg = ("CQ %s %s" % (self.me, self.mygrid)).strip()
            tries = [[g, msg, p, "1500"]] if self.mode == "FT8" else [[g, msg, p, "-ft4", "1500"], [g, msg, p, "1500", "-ft4"], [g, "-ft4", msg, p, "1500"]]
            got = []
            for cmd in tries:
                r = quiet(cmd, 20)
                if r and r.returncode == 0 and os.path.exists(p):
                    got = self.run_decoder(p)
                    if any(msg in d["msg"] for d in got):
                        break
            ok = any(msg in d["msg"] for d in got)
            out.append(("Loopback %s (encode then decode)" % self.mode, ("PASS - decoded \"%s\"" % msg) if ok else
                        "FAIL - %s" % ("nothing decoded from the encoder's own file" if not got else "decoded %d messages but not ours" % len(got))))
        return out


class Ft8Screens:
    def ft8_screen(self):
        scr = self.scr
        cfg = ft8_cfg()
        eng = Ft8Engine(getattr(self, "book", None) or Logbook(), cfg)
        eng.start()
        sel, note, note_t, stats = None, "", 0, None
        scr.timeout(150)

        def tell(t):
            nonlocal note, note_t
            note, note_t = t, time.time()

        def save():
            save_settings(ft8=cfg)
        try:
            while True:
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                t = " HRL %s " % eng.mode
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                lw = min(w - 4, 150)
                x = (w - lw) // 2
                now = time.time()
                S = now - now % eng.slot
                into = now - S
                par = int(S // eng.slot) % 2
                if stats is None or now - stats[2] > 5:
                    stats = ft8_time_sync() + (now,)
                off, offs = stats[0], stats[1]
                lv = eng.level()
                # status box
                bar = bar_w = 24
                fill = int(bar_w * into / eng.slot)
                txing = eng.on_air
                state = ("ON AIR: %s" % txing, 2) if txing else (("TX ARMED", 1) if eng.armed else ("TX DISARMED (safe)", 3))
                lines = [
                    ("UTC %s   PERIOD %s %s   [%s%s] %4.1fs" % (time.strftime("%H:%M:%S", time.gmtime(now)), time.strftime("%H:%M:%S", time.gmtime(S)),
                                                             "EVEN" if par == 0 else "ODD ", "█" * fill, "░" * (bar_w - fill), eng.slot - into), 0),
                    ("DIAL %.3f MHz USB-D (set the radio's dial yourself)   TX TONE %d Hz   DECODER %s%s" % (
                        cfg["dial"], cfg["tx_hz"], eng.decoder or "NONE", "  decoding..." if eng.decoding else ""), 0),
                    ("INPUT %s   LEVEL %s   CLOCK %s" % (("Digirig" if is_digirig(eng.src) else eng.src[:24]) if eng.src else "none",
                      ("no sound" if lv is None else "%4.0f dBFS %s" % (lv, "TOO LOW" if lv < -45 else "low" if lv < -35 else "TOO LOUD" if lv > -3 else "good")),
                      offs), 1 if lv is not None and -35 <= lv <= -3 else 3),
                    (state[0] + ("   CQ #%d" % eng.cq_count if eng.cq_on else ""), state[1]),
                ]
                if off is None or abs(off) > 0.5:
                    lines[2] = (lines[2][0] + "  <- fix the clock before transmitting", 2)
                self.box(3, x, lw, "STATION", lines)
                top = 3 + len(lines) + 2
                rw = 38 if lw >= 110 else 0
                dw = lw - rw - (1 if rw else 0)
                H = max(3, h - top - 4)
                # decode list
                rows = []
                lastS = None
                for d in eng.decodes[-300:]:
                    if d["S"] != lastS:
                        lastS = d["S"]
                        rows.append(("hdr", "── %s UTC  %s " % (time.strftime("%H:%M:%S", time.gmtime(d["S"])), "even" if d["par"] == 0 else "odd") + "─" * 60))
                    rows.append(("msg", d))
                ids = [i for i, r in enumerate(rows) if r[0] == "msg"]
                selrow = next((i for i in ids if rows[i][1]["id"] == sel), None) if sel else None
                if sel and selrow is None:
                    sel = None
                start = max(0, len(rows) - H) if selrow is None else max(0, min(selrow - H // 2, len(rows) - H))
                self.box(top, x, dw, "DECODED  (newest at the bottom)", [("", 0)] * H)
                for i, (kind, d) in enumerate(rows[start:start + H]):
                    yy = top + 1 + i
                    if kind == "hdr":
                        self.put(yy, x + 2, d[: dw - 4], self.cp(10))
                        continue
                    isel = d["id"] == sel
                    if d.get("tx"):
                        txt = "      TX         %4d  %s" % (d["hz"], d["msg"])
                        at = self.cp(11) | curses.A_BOLD
                    else:
                        txt = "%+4d  %+4.1f  %4d  %s" % (d["snr"], d["dt"], d["hz"], d["msg"])
                        at = (self.cp(17) | curses.A_BOLD) if d["kind"] == "tome" else (self.cp(9) | curses.A_BOLD) if d["kind"] == "cq" else self.lvl(0)
                    if isel:
                        at = self.cp(13) | curses.A_BOLD
                    self.put(yy, x + 2, ("► " if isel else "  ") + txt.ljust(dw - 6)[: dw - 6], at)
                # QSO panel
                if rw:
                    q = eng.q
                    ql = []
                    if q:
                        ql += [("STATION  %s" % q["call"], 1), ("GRID     %s" % (q["grid"] or "-"), 0),
                               ("STAGE    %s" % {"start": "calling", "rep": "report sent", "r": "R-report sent", "rr73": "RR73 sent", "73": "73 sent"}.get(q["stage"], q["stage"]), 0),
                               ("SENT %s   GOT %s" % (q["rst_s"] or "-", q["rst_r"] or "-"), 0), ("TRY %d" % q["tries"], 3)]
                    elif eng.cq_on:
                        ql += [("Calling CQ, waiting for", 1), ("someone to answer...", 1)]
                    else:
                        ql += [("No contact in progress.", 3), ("Pick a CQ and press Enter,", 3), ("or press C to call CQ.", 3)]
                    nx = eng.tx_next
                    ql.append(("", 0))
                    if nx:
                        wait = max(0, eng._next_slot(nx["parity"]) - now)
                        ql += [("NEXT TX  in %.0fs" % wait, 2), (nx["msg"], 1)]
                    else:
                        ql += [("NEXT TX  none", 3)]
                    ql.append(("", 0))
                    ql.append(("WORKED %d%s" % (len(eng.worked), ": " + " ".join(eng.worked[-3:]) if eng.worked else ""), 1 if eng.worked else 3))
                    ql.append(("", 0))
                    for ts, e in list(eng.events)[-5:]:
                        ql.append((time.strftime("%H:%M:%S ", time.gmtime(ts)) + e, 2 if "LOGGED" not in e else 1))
                    self.box(top, x + dw + 1, rw, "CONTACT", (ql + [("", 0)] * H)[:H])
                if note and time.time() - note_t < 6:
                    self.put(h - 3, max(1, (w - len(note)) // 2), note[: w - 2], self.cp(17) | curses.A_BOLD)
                self.screen_footer("[↑↓] pick  [Enter] call  [C] CQ  [H] halt  [T] arm TX  [B] band  [F] tone  [M] FT8/FT4  [P] even/odd  [A] audio  [L] clear  [Z] test")
                scr.refresh()
                ch = scr.getch()
                if ch == -1:
                    continue
                if ch in (27, ord("q"), ord("Q"), ord("x"), ord("X"), 9, curses.KEY_RESIZE):
                    if self.screen_nav(ch):
                        break
                    continue
                msgs = [r[1] for r in rows if r[0] == "msg"]
                if ch in (curses.KEY_UP, curses.KEY_DOWN) and msgs:
                    cur = next((i for i, m in enumerate(msgs) if m["id"] == sel), None)
                    if ch == curses.KEY_UP:
                        sel = msgs[(len(msgs) - 1 if cur is None else max(0, cur - 1))]["id"]
                    elif cur is not None:
                        sel = msgs[cur + 1]["id"] if cur + 1 < len(msgs) else None
                elif ch in (curses.KEY_END, ord(" ")):
                    sel = None
                elif ch in (10, 13, curses.KEY_ENTER):
                    d = next((m for m in msgs if m["id"] == sel), None)
                    if d is None:
                        tell("Pick a line with the arrow keys first")
                    elif d.get("tx"):
                        tell("That is your own transmission")
                    else:
                        tell(eng.call_station(d))
                elif ch in (ord("c"), ord("C")):
                    tell(eng.cq_on and (eng.halt() or "CQ stopped") or eng.start_cq())
                elif ch in (ord("h"), ord("H")):
                    eng.halt()
                    tell("Halted - transmit stopped")
                elif ch in (ord("t"), ord("T")):
                    if eng.armed:
                        eng.disarm()
                        tell("TX disarmed")
                    else:
                        i = self._menu("ARM TRANSMIT?", ["Arm it - allow this program to key the radio", "Stay disarmed"], sel=1,
                                       note="Keep power at 25 W or less. You are responsible for what goes out.")
                        self.repaint = True
                        if i == 0:
                            r = eng.arm()
                            tell(r or "TX armed - it only sends when you call or press C")
                elif ch in (ord("b"), ord("B")):
                    fr = ft8_freqs(eng.mode)
                    i = self._menu("%s DIAL FREQUENCY" % eng.mode, ["%.3f MHz  (%s)" % (f, band_for_mhz(f) or "") for f in fr], sel=fr.index(cfg["dial"]) if cfg["dial"] in fr else 0,
                                   note="Set the same frequency on the radio (USB or USB-D)")
                    self.repaint = True
                    if i is not None:
                        cfg["dial"] = fr[i]
                        save()
                elif ch in (ord("f"), ord("F")):
                    v = self._prompt("TX TONE (200-2800 Hz)", str(cfg["tx_hz"]), 4, allowed="0123456789")
                    self.repaint = True
                    if v and v.isdigit() and 200 <= int(v) <= 2800:
                        cfg["tx_hz"] = int(v)
                        save()
                elif ch in (ord("m"), ord("M")):
                    eng.halt()
                    old_dial = cfg["dial"]
                    cfg["mode"] = "FT4" if eng.mode == "FT8" else "FT8"
                    band = band_for_mhz(old_dial)
                    fr = ft8_freqs(cfg["mode"])
                    cfg["dial"] = next((f for f in fr if band_for_mhz(f) == band), cfg["dial"] if cfg["dial"] in fr else fr[0])
                    eng.decodes, sel = [], None
                    save()
                    tell("%s mode: set the radio to %.3f MHz USB-D (%s)" % (cfg["mode"], cfg["dial"], "7.5 s periods" if cfg["mode"] == "FT4" else "15 s periods"))
                elif ch in (ord("p"), ord("P")):
                    cfg["cq_par"] = 1 - cfg["cq_par"]
                    save()
                    tell("CQ will go in the %s period" % (("even (:00 :30)" if cfg["cq_par"] == 0 else "odd (:15 :45)") if eng.mode == "FT8" else ("even" if cfg["cq_par"] == 0 else "odd")))
                elif ch in (ord("a"), ord("A")):
                    srcs = ft8_sources()
                    i = self._menu("SOUND INPUT (from the radio)", [sink_label(n) + "  " + n[:50] for n in srcs] or ["(none found)"])
                    self.repaint = True
                    if i is not None and srcs:
                        cfg["src"] = srcs[i]
                        save()
                        tell("Saved - leave and come back to use it")
                    outs = audio_outputs()[0]
                    j = self._menu("SOUND OUTPUT (to the radio)", [sink_label(n) + "  " + n[:50] for n in outs] or ["(none found)"])
                    self.repaint = True
                    if j is not None and outs:
                        cfg["sink"] = outs[j]
                        save()
                        tell("Saved - leave and come back to use it")
                elif ch in (ord("l"), ord("L")):
                    n_ = len(eng.decodes)
                    eng.decodes, sel = [], None                # only the on-screen list: contacts already logged are kept
                    tell("Cleared %d line%s from the list" % (n_, "" if n_ == 1 else "s") if n_ else "The list is already empty")
                elif ch in (ord("z"), ord("Z")):
                    tell("Testing...")
                    res = eng.selftest()
                    self._view_text("%s SELF-TEST" % eng.mode, "\n".join("%-30s %s" % (a, b) for a, b in res) +
                                    "\n\nThe loopback test does not touch the radio. It encodes a message and decodes it again.")
                    self.repaint = True
        finally:
            scr.timeout(500)
            eng.stop()
            self.repaint = True




# =====================================================================
#  Keyboard-mode modem: PSK31 / PSK63 / RTTY, written for Go Bag Command (no outside program)
# =====================================================================
KB_RATE = 8000                   # sample rate for the keyboard modes
_TBL_N = 4096
_COS = [math.cos(2 * math.pi * i / _TBL_N) for i in range(_TBL_N)]
_SIN = [math.sin(2 * math.pi * i / _TBL_N) for i in range(_TBL_N)]

# PSK31 "varicode": common letters get short codes. Every code starts and ends with 1 and has no "00" inside,
# so two zeros in a row mark the gap between characters.
_VARI_SRC = {
    8: "1011111111", 10: "11101", 13: "11111", 32: "1",
    33: "111111111", 34: "101011111", 35: "111110101", 36: "111011011", 37: "1011010101", 38: "1010111011",
    39: "101111111", 40: "11111011", 41: "11110111", 42: "101101111", 43: "111011111", 44: "1110101",
    45: "110101", 46: "1010111", 47: "110101111", 48: "10110111", 49: "10111101", 50: "11101101",
    51: "11111111", 52: "101110111", 53: "101011011", 54: "101101011", 55: "110101101", 56: "110101011",
    57: "110110111", 58: "11110101", 59: "110111101", 60: "111101101", 61: "1010101", 62: "111010111",
    63: "1010101111", 64: "1010111101", 65: "1111101", 66: "11101011", 67: "10101101", 68: "10110101",
    69: "1110111", 70: "11011011", 71: "11111101", 72: "101010101", 73: "1111111", 74: "111111101",
    75: "101111101", 76: "11010111", 77: "10111011", 78: "11011101", 79: "10101111", 80: "11010101",
    81: "111011101", 82: "10101011", 83: "1101111", 84: "1101101", 85: "101010111", 86: "110110101",
    87: "101011101", 88: "101110101", 89: "101111011", 90: "1010101101", 91: "111110111", 92: "111101111",
    93: "111111011", 94: "1010111111", 95: "101101101", 96: "1011011111",
    97: "1011", 98: "1011111", 99: "101111", 100: "101101", 101: "11", 102: "111101", 103: "1011011",
    104: "101011", 105: "1101", 106: "111101011", 107: "10111111", 108: "11011", 109: "111011", 110: "1111",
    111: "111", 112: "111111", 113: "110111111", 114: "10101", 115: "10111", 116: "101", 117: "110111",
    118: "1111011", 119: "1101011", 120: "11011111", 121: "1011101", 122: "111010101",
    123: "1010110111", 124: "110111011", 125: "1010110101", 126: "1011010111",
}
VARI = {chr(k): v for k, v in _VARI_SRC.items()}
VARI_INV = {v: k for k, v in VARI.items()}

# RTTY: 5-bit Baudot (ITA2, US letters/figures)
_LTRS = "\0E\nA SIU\rDRJNFCKTZLWHYPQOBG\x1bMXV\x1f"
_FIGS = "\x003\n- '87\r$4\a,!:(5\")2#6019?&\x1b./;\x1f"
BAUDOT_L = {c: i for i, c in enumerate(_LTRS) if c not in "\0\x1b\x1f"}
BAUDOT_F = {c: i for i, c in enumerate(_FIGS) if c not in "\0\x1b\x1f\a"}
BAUDOT_L["\0"] = 0
KB_MODES = {                     # name: (kind, baud)
    "BPSK31": ("psk", 31.25),
    "BPSK63": ("psk", 62.5),
    "RTTY45": ("rtty", 45.45),
}
KB_MODE_LIST = ["BPSK31", "BPSK63", "RTTY45"]


# ---------------------------------------------------------------- PSK transmit
def psk_encode(text, freq, mode="BPSK31", level=0.7, lead=1.0, tail=0.25):
    """Audio (floats) for `text`. Zero bits flip the carrier's phase, one bits leave it alone; the flip is smoothed
    with a raised cosine so the signal stays narrow (about 31 Hz for BPSK31)."""
    baud = KB_MODES[mode][1]
    n = int(round(KB_RATE / baud))
    bits = [0] * max(4, int(lead * baud))                        # idle: steady reversals, so the receiver can lock on
    for ch in text:
        code = VARI.get(ch)
        if code:
            bits += [int(b) for b in code] + [0, 0]
    bits += [0] * 4 + [1] * max(2, int(tail * baud))             # a little idle, then plain carrier, then fade out
    ramp = [(1 + math.cos(math.pi * i / n)) / 2 for i in range(n)]
    out, a_prev, ph = [], 0.0, 0.0                               # starts from silence (a_prev = 0)
    a = 1.0
    step = freq / float(KB_RATE)
    for b in bits + [None]:
        if b is None:
            a_new = 0.0
        else:
            if b == 0:
                a = -a
            a_new = a
        for i in range(n):
            c = ramp[i]
            out.append(level * (a_prev * c + a_new * (1 - c)) * math.sin(2 * math.pi * ph))
            ph = (ph + step) % 1.0
        a_prev = a_new
    return out


# ---------------------------------------------------------------- PSK receive
class PskRx:
    """Mixes the carrier down, adds up the energy over one symbol at 16 different timings, picks the timing with the
    most energy, and reads each symbol as 'same phase as last time' (1) or 'flipped' (0)."""
    SUB = 16                                                      # timing slots per symbol

    def __init__(self, mode="BPSK31", freq=1000.0):
        self.mode = mode
        self.baud = KB_MODES[mode][1]
        self.n = int(round(KB_RATE / self.baud))
        self.sub = self.n // self.SUB                             # samples per timing slot
        self.freq = float(freq)
        self.ph = 0.0
        self.pend = []
        self.hist_i, self.hist_q = [0.0] * self.SUB, [0.0] * self.SUB
        self.k = 0
        self.E = [0.0] * self.SUB
        self.best = 0
        self.last_dec = -99
        self.prev = None
        self.acc = ""
        self.out = []
        self.open = True                                          # squelch (set by the screen)
        self.off = 0.0                                            # automatic frequency correction, Hz

    def set_freq(self, f):
        self.freq = float(f)
        self.off = 0.0

    def feed(self, xs):
        """xs: floats in -1..1. Returns the text decoded from them."""
        self.pend.extend(xs)
        text = []
        sub = self.sub
        step = (self.freq + self.off) / float(KB_RATE) * _TBL_N
        pos = 0
        tot = len(self.pend)
        S = self.SUB
        while tot - pos >= sub:
            p = self.ph
            ii = qq = 0.0
            for x in self.pend[pos:pos + sub]:
                ix = int(p) & (_TBL_N - 1)
                ii += x * _COS[ix]
                qq -= x * _SIN[ix]
                p += step
            self.ph = p % _TBL_N
            pos += sub
            slot = self.k % S
            self.hist_i[slot], self.hist_q[slot] = ii, qq
            self.k += 1
            zi, zq = sum(self.hist_i), sum(self.hist_q)           # the last S slots = one symbol
            e = zi * zi + zq * zq
            al = 0.25 if self.k < self.SUB * 48 else 0.03          # lock on quickly, then settle
            self.E[slot] = (1 - al) * self.E[slot] + al * e
            if slot != self.best and self.E[slot] > 1.08 * self.E[self.best]:
                self.best = slot
            if slot == self.best and self.k - self.last_dec >= S // 2:      # never decide twice within half a symbol
                self.last_dec = self.k
                if self.prev is not None:
                    dot = zi * self.prev[0] + zq * self.prev[1]
                    cross = zq * self.prev[0] - zi * self.prev[1]
                    if dot < 0:                                       # a flip: the leftover angle is measured from 180 degrees
                        ang = math.atan2(-cross, -dot)
                    else:
                        ang = math.atan2(cross, dot)
                    if self.E[self.best] > 0:
                        self.off = max(-25.0, min(25.0, self.off + 0.08 * ang / (2 * math.pi) * self.baud))
                        step = (self.freq + self.off) / float(KB_RATE) * _TBL_N
                    ch = self._bit(1 if dot > 0 else 0)
                    if ch and self.open:
                        text.append(ch)
                self.prev = (zi, zq)
        del self.pend[:pos]
        return "".join(text)

    def _bit(self, b):
        if b and not self.acc.strip("0"):
            self.acc = ""                                         # a lone 0 before a 1 belongs to the gap, not the next code
        self.acc += "1" if b else "0"
        if self.acc.endswith("00"):
            code, self.acc = self.acc[:-2], ""
            if code:
                c = VARI_INV.get(code)
                if c is not None and (c >= " " or c in "\n\r\b"):
                    return c
        elif len(self.acc) > 12:
            self.acc = ""
        return ""


# ---------------------------------------------------------------- RTTY transmit
def rtty_encode(text, mark=2125.0, shift=170.0, level=0.7, reverse=False, lead=0.4, tail=0.25):
    """Audio for `text` as 45.45 baud FSK: 1 start bit, 5 data bits (lowest first), 1.5 stop bits."""
    baud = 45.45
    bit = int(round(KB_RATE / baud))                              # 176 samples
    f_mark, f_space = (mark + shift, mark) if reverse else (mark, mark + shift)
    seq = [(1, bit)] * max(4, int(lead * baud))
    shiftmode = None
    for ch in text.upper().replace("\r\n", "\n"):
        if ch == "\n":
            codes = [(None, 8), (None, 2)]
        else:
            if ch in BAUDOT_L:
                codes = [("L", BAUDOT_L[ch])]
            elif ch in BAUDOT_F:
                codes = [("F", BAUDOT_F[ch])]
            else:
                continue
        for sh, code in codes:
            if sh and sh != shiftmode and ch != " ":
                for _ in range(2):
                    seq += _rtty_char(31 if sh == "L" else 27, bit)
                shiftmode = sh
            seq += _rtty_char(code, bit)
            if ch == "\n":
                shiftmode = shiftmode                              # a line feed does not change shift
    seq += [(1, bit)] * max(2, int(tail * baud))
    out, ph = [], 0.0
    for b, n in seq:
        f = f_mark if b else f_space
        step = f / float(KB_RATE)
        for _ in range(n):
            out.append(level * math.sin(2 * math.pi * ph))
            ph = (ph + step) % 1.0
    return out


def _rtty_char(code, bit):
    seq = [(0, bit)]
    for i in range(5):
        seq.append(((code >> i) & 1, bit))
    seq.append((1, int(bit * 1.5)))
    return seq


# ---------------------------------------------------------------- RTTY receive
class RttyRx:
    CH = 8                                                         # samples per chunk (1 ms)
    BIT = 22                                                       # chunks per bit (176 samples / 8)

    def __init__(self, mark=2125.0, shift=170.0, reverse=False):
        self.mark, self.shift, self.reverse = float(mark), float(shift), reverse
        self.pend = []
        self.pm = self.ps = 0.0
        self.win_m, self.win_s = [], []                            # last BIT chunks of (I, Q)
        self.sm = [0.0, 0.0]
        self.sp = [0.0, 0.0]
        self.k = 0
        self.d = {}                                                # decision per chunk index
        self.state = "mark"                                        # mark = idle, wait for a start bit
        self.edge = 0
        self.shiftmode = "L"
        self.bits = []
        self.nxt = 0
        self.open = True

    @property
    def freq(self):
        return self.mark

    def set_freq(self, f):
        self.mark = float(f)

    def _tones(self):
        a, b = self.mark, self.mark + self.shift
        return (b, a) if self.reverse else (a, b)                  # (mark tone, space tone)

    def feed(self, xs):
        self.pend.extend(xs)
        text = []
        ch = self.CH
        fm, fs = self._tones()
        stm, sts = fm / float(KB_RATE) * _TBL_N, fs / float(KB_RATE) * _TBL_N
        pos, tot = 0, len(self.pend)
        while tot - pos >= ch:
            pm, ps = self.pm, self.ps
            mi = mq = si = sq = 0.0
            for x in self.pend[pos:pos + ch]:
                a, b = int(pm) & (_TBL_N - 1), int(ps) & (_TBL_N - 1)
                mi += x * _COS[a]
                mq -= x * _SIN[a]
                si += x * _COS[b]
                sq -= x * _SIN[b]
                pm += stm
                ps += sts
            self.pm, self.ps = pm % _TBL_N, ps % _TBL_N
            pos += ch
            self.win_m.append((mi, mq))
            self.win_s.append((si, sq))
            self.sm[0] += mi
            self.sm[1] += mq
            self.sp[0] += si
            self.sp[1] += sq
            if len(self.win_m) > self.BIT:
                a, b = self.win_m.pop(0), self.win_s.pop(0)
                self.sm[0] -= a[0]
                self.sm[1] -= a[1]
                self.sp[0] -= b[0]
                self.sp[1] -= b[1]
            d = (self.sm[0] ** 2 + self.sm[1] ** 2) - (self.sp[0] ** 2 + self.sp[1] ** 2)
            self.d[self.k] = d
            self.k += 1
            if len(self.win_m) == self.BIT:
                c = self._step()
                if c and self.open:
                    text.append(c)
            if len(self.d) > 400:
                for key in [k for k in self.d if k < self.k - 300]:
                    del self.d[key]
        del self.pend[:pos]
        return "".join(text)

    def _step(self):
        k = self.k - 1
        d = self.d[k]
        if self.state == "mark":
            if d > 0:
                self.state = "idle"
        elif self.state == "idle":
            if d < 0:
                self.edge = k
                self.state = "start"
        elif self.state == "start":
            if k >= self.edge + self.BIT // 2:
                if d < 0:                                          # still space half a bit later: a real start bit
                    self.bits = []
                    self.state = "data"
                else:
                    self.state = "idle"
        elif self.state == "data":
            t = self.edge + int(self.BIT * (1.5 + len(self.bits)))
            if k >= t:
                self.bits.append(1 if self.d.get(t, d) > 0 else 0)
                if len(self.bits) == 5:
                    self.state = "stop"
        elif self.state == "stop":
            if k >= self.edge + int(self.BIT * 6.5):
                self.state = "mark"
                code = sum(b << i for i, b in enumerate(self.bits))
                return self._char(code)
        return ""

    def _char(self, code):
        if code == 31:
            self.shiftmode = "L"
            return ""
        if code == 27:
            self.shiftmode = "F"
            return ""
        c = (_LTRS if self.shiftmode == "L" else _FIGS)[code]
        return c if (c >= " " or c in "\n\r") else ""


def kb_rx(mode, freq, reverse=False):
    if KB_MODES[mode][0] == "psk":
        return PskRx(mode, freq)
    return RttyRx(freq, 170.0, reverse)


def kb_tx(mode, text, freq, reverse=False):
    if KB_MODES[mode][0] == "psk":
        return psk_encode(text, freq, mode)
    return rtty_encode(text, freq, 170.0, reverse=reverse)


# =====================================================================
#  HRL PSK31 / PSK63 / RTTY Station: our own keyboard-mode modem (no Fldigi needed)
# =====================================================================
KB_DEFAULT = {"mode": "BPSK31", "freq": 1500, "band": "20m", "sq": 6, "reverse": False}
KB_DIALS = {"PSK": [("160m", 1.838), ("80m", 3.580), ("40m", 7.070), ("30m", 10.142), ("20m", 14.070), ("17m", 18.100),
                    ("15m", 21.070), ("12m", 24.920), ("10m", 28.120)],
            "RTTY": [("80m", 3.590), ("40m", 7.080), ("30m", 10.140), ("20m", 14.080), ("17m", 18.100), ("15m", 21.080),
                     ("12m", 24.920), ("10m", 28.080)]}
KB_SQ = [0, 3, 6, 10]
KB_LO, KB_HI, KB_STEP, KB_WIN = 200, 3200, 25, 512
KB_CALL = re.compile(r"\bDE\s+([A-Z0-9]{1,3}[0-9][A-Z]{1,4})\b")


def kb_cfg():
    c = dict(KB_DEFAULT)
    c.update(settings().get("kb") or {})
    if c["mode"] not in KB_MODES:
        c["mode"] = "BPSK31"
    return c


def kb_dials(mode):
    return KB_DIALS["RTTY" if KB_MODES[mode][0] == "rtty" else "PSK"]


def kb_dial(cfg):
    d = dict(kb_dials(cfg["mode"]))
    return d.get(cfg["band"]) or list(d.values())[0]


class KbEngine:
    """Listens to the radio's sound, decodes PSK31/PSK63/RTTY as it comes in, and makes the audio for what you type."""
    _TABLES = []

    def __init__(self, cfg, f8):
        self.cfg, self.f8 = cfg, f8
        self.me = pat_mycall().split("-")[0]
        self.alive = True
        self.lock = threading.Lock()
        self.ring = []
        self.rxq, self.events = collections.deque(), collections.deque(maxlen=20)
        self.rx = None
        self.new_rx()
        d = (quiet(["pactl", "get-default-source"], 3) or type("x", (), {"stdout": ""})).stdout.strip()
        self.src = ft8_pick(ft8_sources(), f8.get("src"), d)
        names, dflt = audio_outputs()
        self.sink = f8.get("sink") if f8.get("sink") in names else next((n for n in names if is_digirig(n)), dflt)
        self.proc, self.armed, self.ptt, self.on_air = None, False, None, False
        self.practice, self.abort, self.tx_proc = False, False, None
        self.level_db, self.snr = None, 0.0
        self.spec = []
        self.tmp = tempfile.mkdtemp(prefix="hrlkb-")
        self.last_spec = 0.0

    # ----- receiver
    def new_rx(self):
        self.rx = kb_rx(self.cfg["mode"], self.cfg["freq"], self.cfg.get("reverse", False))

    def retune(self, f):
        self.cfg["freq"] = int(max(KB_LO, min(KB_HI, f)))
        with self.lock:
            self.rx.set_freq(self.cfg["freq"])

    def ev(self, t):
        self.events.append((time.time(), t))

    def start(self):
        if not shutil.which("parec"):
            self.ev("parec is missing - install pulseaudio-utils")
        elif not self.src:
            self.ev("No sound input found - plug in the Digirig")
        else:
            self.proc = subprocess.Popen(["parec", "--device=" + self.src, "--format=s16le", "--rate=%d" % KB_RATE, "--channels=1",
                                          "--latency-msec=50"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        fd = self.proc.stdout.fileno()
        while self.alive:
            try:
                d = os.read(fd, 1600)
            except OSError:
                break
            if not d:
                break
            a = array.array("h")
            a.frombytes(d[: len(d) // 2 * 2])
            xs = [v / 32768.0 for v in a]
            if xs:
                self.level_db = 20 * math.log10(max(max(a), -min(a), 1) / 32768.0)
            self._ingest(xs, own=False)

    def _ingest(self, xs, own):
        with self.lock:
            self.ring = (self.ring + xs)[-KB_WIN * 2:]
            if own or not self.on_air:                      # while we are transmitting, don't decode our own sound
                t = self.rx.feed(xs)
            else:
                t = ""
        if t:
            self.rxq.append(t)
        if not own and time.time() - self.last_spec > 0.25:
            self.last_spec = time.time()
            self._analyse()

    def _tables(self):
        if not KbEngine._TABLES:
            hann = [0.5 - 0.5 * math.cos(2 * math.pi * i / (KB_WIN - 1)) for i in range(KB_WIN)]
            for f in range(KB_LO, KB_HI + 1, KB_STEP):
                w = 2 * math.pi * f / KB_RATE
                KbEngine._TABLES.append(([hann[i] * math.cos(w * i) for i in range(KB_WIN)], [hann[i] * math.sin(w * i) for i in range(KB_WIN)]))
        return KbEngine._TABLES

    def _analyse(self):
        with self.lock:
            xs = self.ring[-KB_WIN:]
        if len(xs) < KB_WIN:
            return
        mul = __import__("operator").mul
        P = []
        for c, s in self._tables():
            a, b = sum(map(mul, xs, c)), sum(map(mul, xs, s))
            P.append(a * a + b * b)
        old = self.spec
        self.spec = [0.5 * o + 0.5 * p for o, p in zip(old, P)] if len(old) == len(P) else P
        srt = sorted(self.spec)
        noise = max(srt[len(srt) // 2], 1e-12)
        fs = [self.cfg["freq"]]
        if KB_MODES[self.cfg["mode"]][0] == "rtty":
            fs.append(self.cfg["freq"] + 170)
        pk = 0.0
        for f in fs:
            i = int(round((f - KB_LO) / float(KB_STEP)))
            pk = max(pk, max(self.spec[max(0, i - 1):i + 2] or [0.0]))
        self.snr = 10 * math.log10(max(pk, 1e-12) / noise)
        sq = self.cfg.get("sq", 6)
        self.rx.open = self.practice or sq == 0 or self.snr >= sq

    def find_signal(self):
        """Move the tuning to the strongest signal within about 150 Hz. Returns the new frequency or None."""
        sp = self.spec
        if not sp:
            return None
        c = int(round((self.cfg["freq"] - KB_LO) / float(KB_STEP)))
        lo, hi = max(1, c - 6), min(len(sp) - 2, c + 6)
        if hi <= lo:
            return None
        i = max(range(lo, hi + 1), key=lambda j: sp[j])
        noise = sorted(sp)[len(sp) // 2]
        if sp[i] < noise * 3:
            return None
        a, b, d = sp[i - 1], sp[i], sp[i + 1]
        off = 0.5 * (a - d) / (a - 2 * b + d) if (a - 2 * b + d) != 0 else 0.0     # sharpen between the 25 Hz steps
        f = KB_LO + (i + max(-0.5, min(0.5, off))) * KB_STEP
        self.retune(f)
        return self.cfg["freq"]

    # ----- transmit
    def arm(self):
        if not shutil.which("paplay"):
            return "paplay is missing - install pulseaudio-utils"
        if not self.sink:
            return "No sound output found - plug in the Digirig"
        port = ft8_port(self.f8.get("port", ""))
        if not port:
            return "No serial port for the Digirig (/dev/ttyUSB0) - is it plugged in?"
        try:
            self.ptt = Ptt(port, self.f8.get("line", "RTS"))
            self.ptt.open()
        except OSError as ex:
            self.ptt = None
            return "Cannot open %s: %s (is Packet or APRS Mode using it? Is your user in the dialout group?)" % (port, ex.strerror or ex)
        self.armed = True
        return ""

    def disarm(self):
        self.armed = False
        self.halt()
        if self.ptt:
            self.ptt.close()
            self.ptt = None

    def halt(self):
        self.abort = True
        p = self.tx_proc
        if p and p.poll() is None:
            p.kill()

    def send(self, text):
        """Start sending `text`. Returns '' or the reason it can't."""
        if self.on_air:
            return "Still sending - press Esc to stop it first"
        if not self.practice and not self.armed:
            return "TX is not armed. Press F10 to arm it, or Ctrl+P to practice without the radio."
        text = text.replace("\r", "")
        if KB_MODES[self.cfg["mode"]][0] == "psk":
            text = text.replace("\n", "\r\n")
        self.abort = False
        self.on_air = True
        threading.Thread(target=self._tx, args=(text,), daemon=True).start()
        return ""

    def _tx(self, text):
        try:
            cfg = self.cfg
            xs = kb_tx(cfg["mode"], text, cfg["freq"], cfg.get("reverse", False))
            if self.practice:                               # no radio: our own receiver hears it
                t0, i = time.time(), 0
                while i < len(xs) and self.alive and not self.abort:
                    self._ingest(xs[i:i + 800], own=True)
                    i += 800
                    time.sleep(max(0.0, t0 + i / float(KB_RATE) - time.time()))
                return
            path = os.path.join(self.tmp, "tx.wav")
            a = array.array("h", [int(max(-1.0, min(1.0, v)) * 32000) for v in xs])
            with wave.open(path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(KB_RATE)
                w.writeframes(a.tobytes())
            if self.ptt:
                self.ptt.set(True)
            time.sleep(0.2)
            if not self.abort:
                self.tx_proc = subprocess.Popen(["paplay", "--device=" + (self.sink or ""), path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                while self.tx_proc.poll() is None and self.alive:
                    time.sleep(0.05)
            time.sleep(0.1)
        except Exception as ex:
            self.ev("TX problem: %s" % str(ex)[:50])
        finally:
            if self.ptt:
                self.ptt.set(False)
            self.on_air = False

    def stop(self):
        self.alive = False
        try:
            self.disarm()
        except Exception:
            pass
        if self.proc:
            try:
                self.proc.kill()
            except Exception:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ----- self-test (no radio involved)
    def selftest(self):
        out = [("Sound input", self.src or "none found"), ("Sound output", self.sink or "none found"),
               ("Input level", "no sound yet" if self.level_db is None else "%.0f dBFS (aim for -30 to -10)" % self.level_db),
               ("Serial port", ft8_port(self.f8.get("port", "")) or "not found")]
        import random as _r
        rng = _r.Random(7)
        for m, txt in (("BPSK31", "CQ CQ DE %s %s K" % (self.me or "N0CALL", self.me or "N0CALL")), ("BPSK63", "CQ CQ DE %s K" % (self.me or "N0CALL")),
                       ("RTTY45", "CQ CQ DE %s %s K" % (self.me or "N0CALL", self.me or "N0CALL"))):
            f = 1500 if m != "RTTY45" else 2125
            xs = [0.0] * 90 + kb_tx(m, txt, f) + [0.0] * 3000
            pw = sum(v * v for v in xs) / len(xs)
            sg = math.sqrt(pw / (10 ** (10 / 10.0)))                         # 10 dB signal-to-noise
            xs = [v + rng.gauss(0, sg) for v in xs]
            rx = kb_rx(m, f)
            got = "".join(rx.feed(xs[i:i + 1000]) for i in range(0, len(xs), 1000)).upper()
            ok = txt.upper() in got
            out.append(("Loopback %s (10 dB noise)" % m, ("PASS - decoded \"%s\"" % txt) if ok else "FAIL - got \"%s\"" % got[:40].strip()))
        return out


class KbScreens:
    def kb_screen(self):
        scr = self.scr
        cfg = kb_cfg()
        f8 = ft8_cfg()
        eng = KbEngine(cfg, f8)
        eng.start()
        lines = []                                   # [kind, text]  kind: rx / tx
        buf, note, note_t, their = "", "", 0.0, ""
        scr.timeout(120)
        SPARK = " ▁▂▃▄▅▆▇█"

        def tell(t):
            nonlocal note, note_t
            note, note_t = t, time.time()

        def save():
            save_settings(kb={k: cfg[k] for k in KB_DEFAULT}, ft8=f8)

        def add_text(kind, t):
            for ch in t:
                if ch == "\r":
                    continue
                if ch == "\n":
                    lines.append([kind, ""])
                    continue
                if ch == "\b":
                    if lines and lines[-1][0] == kind:
                        lines[-1][1] = lines[-1][1][:-1]
                    continue
                if not lines or lines[-1][0] != kind:
                    lines.append([kind, ""])
                lines[-1][1] += ch
            del lines[:-300]

        def macro(kind):
            nonlocal their
            me = eng.me or DEFAULT_CALL
            if kind in ("answer", "report", "73") and not their:
                v = self._prompt("THEIR CALL SIGN", "", 10)
                self.repaint = True
                their = (v or "").upper()
                if not their:
                    return ""
            return {"cq": "CQ CQ CQ DE %s %s %s PSE K" % (me, me, me),
                    "answer": "%s DE %s %s KN" % (their, me, me),
                    "report": "%s DE %s UR RST 599 599 HW? %s DE %s KN" % (their, me, their, me),
                    "73": "%s DE %s TNX FER QSO 73 SK" % (their, me),
                    "call": "DE %s %s" % (me, me)}[kind]

        def set_mode(m):
            eng.halt()
            cfg["mode"] = m
            if KB_MODES[m][0] == "rtty" and cfg["freq"] < 1000:
                cfg["freq"] = 2125
            if cfg["band"] not in dict(kb_dials(m)):
                cfg["band"] = kb_dials(m)[0][0]
            with eng.lock:
                eng.new_rx()
            save()
            tell("%s: set the radio to %.3f MHz USB (data/USB-D)" % (m, kb_dial(cfg)))

        try:
            while True:
                while eng.rxq:
                    t = eng.rxq.popleft()
                    add_text("rx", t)
                    m = KB_CALL.findall("".join(l[1] for l in lines[-4:]).upper())
                    if m and m[-1] != eng.me:
                        their = m[-1]
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                t = " HRL PSK31 / RTTY "
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                kind = KB_MODES[cfg["mode"]][0]
                sq_txt = "off" if cfg["sq"] == 0 else "%d dB" % cfg["sq"]
                state = ("ON AIR", 2) if eng.on_air and not eng.practice else (("PRACTICE (no radio)", 1) if eng.practice else
                                                                              (("TX ARMED", 1) if eng.armed else ("TX DISARMED (safe)", 3)))
                self.put(2, 3, ("● " + state[0])[: w - 6], (self.cp(25) | curses.A_BOLD) if state[1] in (1, 2) else self.cp(11))
                snr = eng.snr if eng.spec else 0
                openq = eng.rx.open
                info = "%s  TONE %d Hz%s   SIGNAL %+.0f dB  %s   SQUELCH %s   LEVEL %s   THEM %s" % (
                    cfg["mode"], cfg["freq"], (" / %d Hz" % (cfg["freq"] + 170)) if kind == "rtty" else "", snr, "[open]" if openq else "[closed]", sq_txt,
                    "no sound" if eng.level_db is None else "%.0f dB" % eng.level_db, their or "-")
                self.put(3, 3, info[: w - 6], self.cp(11))
                self.put(4, 3, ("RADIO DIAL %.3f MHz (%s) USB or USB-D. Set it on the radio yourself. Sound: %s" % (
                    kb_dial(cfg), cfg["band"], (eng.src or "no input")[:40]))[: w - 6], self.cp(10))
                # ---- spectrum
                fa = self.cp(12) | curses.A_BOLD
                sw = w - 8
                sx = 4
                sp_top = 6
                self.box_top(w - 4, "WHAT'S ON THE BAND (sound from the radio)", fa, sp_top - 1, 2)
                rows_ = ["", "", ""]
                if eng.spec:
                    sp = eng.spec
                    floor = max(sorted(sp)[len(sp) // 2], 1e-12)
                    cols = []
                    for c in range(sw):
                        f0 = KB_LO + (KB_HI - KB_LO) * c / float(sw)
                        f1 = KB_LO + (KB_HI - KB_LO) * (c + 1) / float(sw)
                        i0 = int((f0 - KB_LO) / KB_STEP)
                        i1 = max(i0 + 1, int(math.ceil((f1 - KB_LO) / KB_STEP)))
                        v = max(sp[i0:i1] or [0.0])
                        db = 10 * math.log10(max(v, 1e-12) / floor)
                        cols.append(max(0, min(24, int(db / 25.0 * 24))))
                    for r in range(3):
                        base = (2 - r) * 8
                        rows_[r] = "".join(SPARK[max(0, min(8, v - base))] for v in cols)
                else:
                    rows_[1] = "waiting for sound from the radio...".center(sw)
                for r in range(3):
                    self.put(sp_top + r, 2, "│", fa)
                    self.put(sp_top + r, w - 3, "│", fa)
                    self.put(sp_top + r, sx, rows_[r].ljust(sw), self.cp(9) | curses.A_BOLD)
                ax = [" "] * sw
                for hz in range(500, KB_HI + 1, 500):
                    c = int((hz - KB_LO) / float(KB_HI - KB_LO) * sw)
                    lab = str(hz)
                    for j, chh in enumerate(lab):
                        if 0 <= c + j < sw:
                            ax[c + j] = chh
                self.put(sp_top + 3, 2, "│", fa)
                self.put(sp_top + 3, w - 3, "│", fa)
                self.put(sp_top + 3, sx, "".join(ax), self.cp(10))
                cur = [" "] * sw
                for hz, chh in ([(cfg["freq"], "▲")] + ([(cfg["freq"] + 170, "▲")] if kind == "rtty" else [])):
                    c = int((hz - KB_LO) / float(KB_HI - KB_LO) * sw)
                    if 0 <= c < sw:
                        cur[c] = chh
                self.put(sp_top + 4, 2, "╰" + "─" * (w - 6) + "╯", fa)
                self.put(sp_top + 4, sx, "".join(cur), self.cp(13) | curses.A_BOLD)
                # ---- transcript
                top = sp_top + 6
                iy = h - 6
                rx_h = max(5, iy - top - 1)
                lw = w - 4
                self.box(top, 2, lw, "RECEIVED  (and what you send, in color)", [], fa, height=rx_h - 1)
                rows = []
                for k_, txt in lines:
                    if k_ == "tx" and not txt:
                        continue
                    for piece in (textwrap.wrap(("► " if k_ == "tx" else "") + txt, max(10, lw - 4)) or [""]):
                        rows.append((k_, piece))
                for i, (k_, piece) in enumerate(rows[-(rx_h - 2):]):
                    self.put(top + 1 + i, 4, piece, (self.cp(25) | curses.A_BOLD) if k_ == "tx" else self.cp(1) | curses.A_BOLD)
                # ---- input
                self.box_top(w - 4, "NEXT  (Enter sends, Esc stops sending)", fa, iy, 2)
                for r in (1, 2):
                    self.put(iy + r, 2, "│", fa)
                    self.put(iy + r, w - 3, "│", fa)
                self.put(iy + 3, 2, "╰" + "─" * (w - 6) + "╯", fa)
                room = w - 12
                self.put(iy + 1, 4, "NEXT> ", self.cp(9) | curses.A_BOLD)
                self.put(iy + 1, 10, (buf[-room:] + "_"), self.cp(13) | curses.A_BOLD)
                ev_ = list(eng.events)[-1:] 
                if ev_ and time.time() - ev_[0][0] < 8:
                    self.put(iy + 2, 4, ev_[0][1][: w - 8], self.cp(17) | curses.A_BOLD)
                if note and time.time() - note_t < 7:
                    self.put(h - 2, max(1, (w - len(note)) // 2), note[: w - 2], self.cp(9) | curses.A_BOLD)
                else:
                    keys = "F2 CQ  F3 answer  F4 report  F5 73  F6 my call  F7 find  F8 mode  F9 setup  F10 arm TX  F11 squelch  ←→ tune  ^L log  ^P practice  F1 test"
                    if len(keys) > w - 4:
                        keys = "F2-F6 phrases  F7 find  F8 mode  F9 setup  F10 arm  ←→ tune  F1 test  Esc menu"
                    self.put(h - 2, max(1, (w - len(keys)) // 2), keys[: w - 2], self.cp(10) | curses.A_BOLD)
                try:
                    scr.move(iy + 1, min(w - 4, 10 + min(len(buf), room)))
                except curses.error:
                    pass
                scr.refresh()
                try:
                    k = scr.get_wch()
                except curses.error:
                    continue
                if k == curses.KEY_RESIZE:
                    self.repaint = True
                elif k in ("\n", "\r", curses.KEY_ENTER):
                    if buf.strip():
                        r = eng.send(buf + "\n")
                        if r:
                            tell(r)
                        else:
                            add_text("tx", buf + "\n")
                            buf = ""
                elif k == "\x1b":
                    if eng.on_air:
                        eng.halt()
                        tell("Stopped")
                    elif buf:
                        buf = ""
                    elif self.tabscreen:
                        go_menu()
                    else:
                        break
                elif k in ("\x18", curses.KEY_F12):
                    break
                elif k == "\t" and self.tabscreen:
                    tmux("next-window")
                elif k in ("\x7f", "\x08", curses.KEY_BACKSPACE):
                    buf = buf[:-1]
                elif k == "\x15":
                    buf = ""
                elif k == "\x10":                                         # Ctrl+P
                    eng.practice = not eng.practice
                    tell("Practice %s: %s" % ("ON" if eng.practice else "OFF", "what you send is decoded by this program only, nothing goes on the air" if eng.practice else "back to the radio"))
                elif k == "\x0c":                                         # Ctrl+L
                    if not their:
                        v = self._prompt("THEIR CALL SIGN", "", 10)
                        self.repaint = True
                        their = (v or "").upper()
                    if their:
                        try:
                            book = getattr(self, "book", None) or Logbook()
                            lg = book.active()
                            dial = kb_dial(cfg)
                            row = dict(ts=time.time(), call=their, band=band_for_mhz(dial) or "", mode={"BPSK31": "PSK31", "BPSK63": "PSK63", "RTTY45": "RTTY"}[cfg["mode"]],
                                       freq=dial * 1000.0, rst_s="599", rst_r="599", grid="", my_call=eng.me, my_grid="", source="kb")
                            if lg["kind"] in ("fd", "wfd"):
                                row["my_exch"] = fd_exchange(fd_settings())
                            book.add(lg["id"], **row)
                            tell("Logged %s into %s" % (their, lg["name"]))
                            their = ""
                        except Exception as ex:
                            tell("Could not log: %s" % str(ex)[:60])
                elif k == curses.KEY_F1:
                    tell("Testing...")
                    res = eng.selftest()
                    self._view_text("PSK31 / RTTY SELF-TEST", "\n".join("%-30s %s" % (a, b) for a, b in res) +
                                    "\n\nThe loopback tests do not touch the radio. Each one makes the sound for a message, adds noise, and decodes it again.")
                    self.repaint = True
                elif k in (curses.KEY_F2, curses.KEY_F3, curses.KEY_F4, curses.KEY_F5, curses.KEY_F6):
                    kind_ = {curses.KEY_F2: "cq", curses.KEY_F3: "answer", curses.KEY_F4: "report", curses.KEY_F5: "73", curses.KEY_F6: "call"}[k]
                    m = macro(kind_)
                    if m:
                        buf = m
                elif k == curses.KEY_F7:
                    f = eng.find_signal()
                    tell("Tuned to %d Hz" % f if f else "No clear signal near the tuning marker. Use ← → to tune.")
                elif k == curses.KEY_F8:
                    set_mode(KB_MODE_LIST[(KB_MODE_LIST.index(cfg["mode"]) + 1) % len(KB_MODE_LIST)])
                elif k == curses.KEY_F9:
                    items = ["Band and dial frequency  (now %s %.3f MHz)" % (cfg["band"], kb_dial(cfg)), "Sound input (from the radio)", "Sound output (to the radio)",
                             "Squelch  (now %s)" % sq_txt, "Their call sign  (now %s)" % (their or "none")]
                    if kind == "rtty":
                        items.append("RTTY reverse  (now %s)" % ("ON" if cfg.get("reverse") else "off"))
                    i = self._menu("PSK31 / RTTY SETUP", items)
                    self.repaint = True
                    if i == 0:
                        dl = kb_dials(cfg["mode"])
                        j = self._menu("DIAL FREQUENCY", ["%s  %.3f MHz" % (b, f) for b, f in dl], note="Set the same frequency on the radio (USB or USB-D)")
                        self.repaint = True
                        if j is not None:
                            cfg["band"] = dl[j][0]
                            save()
                            tell("Set the radio to %.3f MHz USB" % dl[j][1])
                    elif i == 1:
                        srcs = ft8_sources()
                        j = self._menu("SOUND INPUT (from the radio)", [sink_label(n) + "  " + n[:50] for n in srcs] or ["(none found)"])
                        self.repaint = True
                        if j is not None and srcs:
                            f8["src"] = srcs[j]
                            save()
                            tell("Saved - leave and come back to use it")
                    elif i == 2:
                        outs = audio_outputs()[0]
                        j = self._menu("SOUND OUTPUT (to the radio)", [sink_label(n) + "  " + n[:50] for n in outs] or ["(none found)"])
                        self.repaint = True
                        if j is not None and outs:
                            f8["sink"] = outs[j]
                            save()
                            tell("Saved - leave and come back to use it")
                    elif i == 3:
                        cfg["sq"] = KB_SQ[(KB_SQ.index(cfg["sq"]) + 1) % len(KB_SQ)] if cfg["sq"] in KB_SQ else 6
                        save()
                        tell("Squelch %s" % ("off: everything is shown, including noise" if cfg["sq"] == 0 else "%d dB" % cfg["sq"]))
                    elif i == 4:
                        v = self._prompt("THEIR CALL SIGN", their, 10)
                        self.repaint = True
                        their = (v or "").upper()
                    elif i == 5:
                        cfg["reverse"] = not cfg.get("reverse")
                        with eng.lock:
                            eng.new_rx()
                        save()
                        tell("RTTY reverse %s" % ("ON" if cfg["reverse"] else "off"))
                elif k == curses.KEY_F10:
                    if eng.armed:
                        eng.disarm()
                        tell("TX disarmed")
                    else:
                        i = self._menu("ARM TRANSMIT?", ["Arm it - allow this program to key the radio", "Stay disarmed"], sel=1,
                                       note="Keep power low (25 W or less, less for digital). You are responsible for what goes out.")
                        self.repaint = True
                        if i == 0:
                            tell(eng.arm() or "TX armed - it only sends when you press Enter")
                elif k == curses.KEY_F11:
                    cfg["sq"] = KB_SQ[(KB_SQ.index(cfg["sq"]) + 1) % len(KB_SQ)] if cfg["sq"] in KB_SQ else 6
                    save()
                    tell("Squelch %s" % ("off: everything is shown, including noise" if cfg["sq"] == 0 else "%d dB" % cfg["sq"]))
                elif k in (curses.KEY_LEFT, curses.KEY_RIGHT):
                    eng.retune(cfg["freq"] + (10 if k == curses.KEY_RIGHT else -10))
                    save()
                elif k in (curses.KEY_UP, curses.KEY_DOWN):
                    eng.retune(cfg["freq"] + (1 if k == curses.KEY_UP else -1))
                    save()
                elif isinstance(k, str) and k.isprintable() and len(buf) < 300:
                    buf += k.upper() if kind == "rtty" else k
        finally:
            scr.timeout(500)
            eng.stop()
            self.repaint = True



# =====================================================================
#  WSPR Receiver: listens for the world's 2-minute WSPR beacons and decodes them with WSJT-X's own decoder (wsprd). Receive only.
# =====================================================================
WSPR_CYCLE = float(os.environ.get("GOBAG_WSPR_CYCLE", "120"))      # WSPR runs in 2-minute periods (the bench tests shorten these)
WSPR_REC = float(os.environ.get("GOBAG_WSPR_REC", "116"))
WSPR_RATE = 12000
WSPR_DIALS = [("160m", 1.8366), ("80m", 3.5686), ("60m", 5.2872), ("40m", 7.0386), ("30m", 10.1387), ("20m", 14.0956),
              ("17m", 18.1046), ("15m", 21.0946), ("12m", 24.9246), ("10m", 28.1246)]
WSPR_LOG = GB + "/wspr-spots.jsonl"
WSPR_RE = re.compile(r"^\s*(?:\d{6}\s+)?(\d{4})\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+(\d+\.\d+)\s+(-?\d+)\s+(.+?)\s*$")


def wspr_cfg():
    c = {"band": "20m"}
    c.update(settings().get("wspr") or {})
    if c["band"] not in dict(WSPR_DIALS):
        c["band"] = "20m"
    return c


def wspr_parse(text, cycle_t, home=None):
    """Lines from wsprd -> spots: time, SNR, drift, frequency, call, grid, power, and how far away (if we know where home is)."""
    out = []
    for ln in text.splitlines():
        m = WSPR_RE.match(ln)
        if not m or "Decode" in ln:
            continue
        msg = m.group(6).split()
        call = msg[0].strip("<>") if msg else ""
        grid_, dbm = "", None
        if len(msg) >= 3 and re.match(r"^[A-R]{2}\d{2}([A-X]{2})?$", msg[1].upper()) and re.match(r"^\d+$", msg[2]):
            grid_, dbm = msg[1].upper(), int(msg[2])
        elif len(msg) >= 2 and re.match(r"^\d+$", msg[-1]):
            dbm = int(msg[-1])
        s = dict(t=cycle_t, snr=int(float(m.group(2))), dt=float(m.group(3)), freq=float(m.group(4)), drift=int(m.group(5)), call=call, grid=grid_, dbm=dbm,
                 km=None, brg=None)
        ll = grid_ll(grid_) if grid_ else None
        if ll and home:
            s["km"] = int(round(hav(home[0], home[1], ll[0], ll[1])))
            s["brg"] = int(round(bearing(home[0], home[1], ll[0], ll[1])))
        if call:
            out.append(s)
    return out


class WsprEngine:
    def __init__(self, cfg, f8):
        self.cfg, self.f8 = cfg, f8
        self.alive = True
        self.decoder = ft8_tool("wsprd")
        d = (quiet(["pactl", "get-default-source"], 3) or type("x", (), {"stdout": ""})).stdout.strip()
        self.src = ft8_pick(ft8_sources(), f8.get("src"), d)
        h = settings().get("home")
        self.home = (h[0], h[1]) if h and len(h) == 2 else None
        self.spots, self.events = [], collections.deque(maxlen=20)
        self.state, self.rec_t0, self.next_t = "waiting", 0.0, 0.0
        self.cycles, self.level_db, self.proc = 0, None, None
        self.tmp = tempfile.mkdtemp(prefix="hrlwspr-")
        self.lock = threading.Lock()

    def ev(self, t):
        self.events.append((time.time(), t))

    def dial(self):
        return dict(WSPR_DIALS)[self.cfg["band"]]

    def start(self):
        if not self.decoder:
            self.ev("No WSPR decoder (wsprd) - run the Go Bag installer again, it comes with WSJT-X")
            return
        if not shutil.which("parec"):
            self.ev("parec is missing - install pulseaudio-utils")
            return
        if not self.src:
            self.ev("No sound input found - plug in the Digirig or a USB sound card")
            return
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.alive:
            now = time.time()
            self.next_t = (int(now // WSPR_CYCLE) + 1) * WSPR_CYCLE
            self.state = "waiting"
            while self.alive and time.time() < self.next_t:
                time.sleep(0.2)
            if not self.alive:
                return
            t0, dial = self.next_t, self.dial()
            self.state, self.rec_t0 = "recording", time.time()
            data = self._record()
            if not self.alive:
                return
            need = int(WSPR_REC * WSPR_RATE * 2 * 0.9)
            if len(data) < need:
                self.ev("Sound stopped early (%d%% of the period) - skipped" % (100 * len(data) // max(1, int(WSPR_REC * WSPR_RATE * 2))))
                continue
            path = os.path.join(self.tmp, "wspr_%s.wav" % time.strftime("%y%m%d_%H%M", time.gmtime(t0)))
            with wave.open(path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(WSPR_RATE)
                w.writeframes(bytes(data))
            self.cycles += 1
            self.state = "decoding"
            threading.Thread(target=self._decode, args=(path, t0, dial), daemon=True).start()

    def _record(self):
        data = bytearray()
        want = int(WSPR_REC * WSPR_RATE) * 2
        try:
            self.proc = subprocess.Popen(["parec", "--device=" + self.src, "--format=s16le", "--rate=%d" % WSPR_RATE, "--channels=1", "--latency-msec=100"],
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            fd = self.proc.stdout.fileno()
            while self.alive and len(data) < want:
                d = os.read(fd, 4800)
                if not d:
                    break
                data += d
                if len(d) >= 2:
                    a = array.array("h")
                    a.frombytes(d[: len(d) // 2 * 2])
                    self.level_db = 20 * math.log10(max(max(a), -min(a), 1) / 32768.0)
        except OSError as ex:
            self.ev("Sound problem: %s" % str(ex)[:50])
        finally:
            try:
                self.proc.kill()
                self.proc.wait(timeout=2)
            except Exception:
                pass
        return bytes(data[:want])

    def _decode(self, path, t0, dial):
        try:
            r = subprocess.run([self.decoder, "-f", "%.6f" % dial, path], cwd=self.tmp, capture_output=True, text=True, timeout=120)
            spots = wspr_parse(r.stdout, t0, self.home)
            for s in spots:
                s["band"] = self.cfg["band"]
            with self.lock:
                self.spots = (spots + self.spots)[:500]
            self.ev("%s: heard %d station%s" % (time.strftime("%H:%M", time.gmtime(t0)), len(spots), "" if len(spots) == 1 else "s"))
            if spots:
                try:
                    os.makedirs(GB, exist_ok=True)
                    with open(WSPR_LOG, "a") as f:
                        for s in spots:
                            f.write(json.dumps(s) + "\n")
                except OSError:
                    pass
        except Exception as ex:
            self.ev("Decoder problem: %s" % str(ex)[:50])
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
            if self.state == "decoding":
                self.state = "waiting"

    def stop(self):
        self.alive = False
        try:
            if self.proc:
                self.proc.kill()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def selftest(self):
        out = [("Clock", ft8_time_sync()[1]), ("Decoder (wsprd)", self.decoder or "MISSING - it comes with WSJT-X"),
               ("Sound input", self.src or "none found"),
               ("Input level", "no sound yet" if self.level_db is None else "%.0f dBFS (aim for -30 to -10)" % self.level_db)]
        if self.decoder:
            r = quiet([self.decoder], 8)
            txt = ((r.stdout or "") + (r.stderr or "")) if r else ""
            out.append(("Decoder runs", "yes" if r and ("sage" in txt or "wsprd" in txt.lower() or r.returncode in (0, 1, 2)) else "no answer"))
        t = wspr_parse("2312 -23 0.4  14.097054 0  K1ABC FN42 37", 0.0, (33.1, -117.2))
        out.append(("Reads decoder output", "PASS - %s %s %d dB %d km" % (t[0]["call"], t[0]["grid"], t[0]["snr"], t[0]["km"]) if t and t[0]["call"] == "K1ABC" else "FAIL"))
        return out


class WsprScreens:
    def wspr_screen(self):
        scr = self.scr
        cfg, f8 = wspr_cfg(), ft8_cfg()
        eng = WsprEngine(cfg, f8)
        eng.start()
        note, note_t, stats = "", 0.0, None
        scr.timeout(250)

        def tell(t):
            nonlocal note, note_t
            note, note_t = t, time.time()

        def save():
            save_settings(wspr=cfg, ft8=f8)
        try:
            while True:
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                t = " WSPR RECEIVER "
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                now = time.time()
                if stats is None or now - stats[2] > 5:
                    stats = ft8_time_sync() + (now,)
                fa = self.cp(12) | curses.A_BOLD
                st = {"waiting": "WAITING for the next 2-minute mark", "recording": "LISTENING", "decoding": "DECODING the last period"}[eng.state]
                self.put(2, 3, ("● %s" % st)[: w - 6], (self.cp(9) | curses.A_BOLD) if eng.decoder and eng.src else self.cp(17) | curses.A_BOLD)
                if eng.state == "recording":
                    frac = min(1.0, (now - eng.rec_t0) / WSPR_REC)
                    prog = "[%s%s] %3d%%" % ("█" * int(frac * 24), "░" * (24 - int(frac * 24)), int(frac * 100))
                else:
                    prog = "next period in %d:%02d" % divmod(max(0, int(eng.next_t - now)), 60) if eng.next_t else ""
                self.put(3, 3, ("DIAL %.4f MHz USB (%s)   AUDIO CENTRE 1500 Hz   %s   CLOCK %s%s" % (
                    eng.dial(), cfg["band"], prog, stats[1], "" if stats[0] is not None and abs(stats[0]) < 1.0 else "  <- WSPR needs the clock right to a second")), self.cp(11))
                lv = "no sound yet" if eng.level_db is None else "%.0f dB" % eng.level_db
                self.put(4, 3, ("Set the radio's dial yourself.  SOUND %s (%s)   PERIODS %d   STATIONS HEARD %d" % (
                    (eng.src or "none")[:34], lv, eng.cycles, len(eng.spots)))[: w - 6], self.cp(10))
                top = 6
                iy = h - 5
                with eng.lock:
                    spots = list(eng.spots)
                head = "%-6s %5s %4s %10s  %-10s %-6s %5s %8s" % ("TIME", "SNR", "DRFT", "MHz", "CALL", "GRID", "dBm", "DISTANCE")
                self.box(top, 2, w - 4, "STATIONS HEARD, newest first   ·   %s" % head, [], fa, height=iy - top - 1)
                far = max((s for s in spots if s["km"] is not None), key=lambda s: s["km"], default=None)
                for i, s in enumerate(spots[: iy - top - 3]):
                    d = ("%d km / %d mi  %s" % (s["km"], s["km"] * 0.621371, COMPASS[int(((s["brg"] + 22.5) % 360) // 45)])) if s["km"] is not None else ""
                    line = "%-6s %5d %4d %10.6f  %-10s %-6s %5s %s" % (time.strftime("%H:%M", time.gmtime(s["t"])), s["snr"], s["drift"], s["freq"], s["call"][:10],
                                                                       s["grid"] or "-", "-" if s["dbm"] is None else s["dbm"], d)
                    self.put(top + 2 + i, 4, line[: w - 8], (self.cp(25) | curses.A_BOLD) if far is s else self.cp(1) | curses.A_BOLD)
                if not spots:
                    msg = "Nothing decoded yet. The first results come about 2 minutes after the next period starts; 20 m is best in daytime, 40 m and 80 m at night."
                    for i, piece in enumerate(textwrap.wrap(msg, max(10, w - 10))):
                        self.put(top + 2 + i, 4, piece, self.cp(10))
                ev_ = list(eng.events)[-1:]
                if ev_ and time.time() - ev_[0][0] < 20:
                    self.put(iy, 4, ev_[0][1][: w - 8], self.cp(17) | curses.A_BOLD if "problem" in ev_[0][1] or "No " in ev_[0][1] or "missing" in ev_[0][1] else self.cp(9) | curses.A_BOLD)
                if far:
                    self.put(iy + 1, 4, ("FARTHEST: %s  %s  %d km / %d mi  (yellow)" % (far["call"], far["grid"], far["km"], far["km"] * 0.621371))[: w - 8], self.cp(25))
                if note and time.time() - note_t < 6:
                    self.put(h - 3, max(1, (w - len(note)) // 2), note[: w - 2], self.cp(9) | curses.A_BOLD)
                self.screen_footer("[B] band  [A] sound input  [C] clear list  [Z] self-test  [Esc] menu")
                scr.refresh()
                ch = scr.getch()
                if ch == -1:
                    continue
                if ch in (27, ord("q"), ord("Q"), ord("x"), ord("X"), 9, curses.KEY_RESIZE):
                    if self.screen_nav(ch):
                        break
                    continue
                if ch in (ord("b"), ord("B")):
                    i = self._menu("WSPR BAND", ["%s  %.4f MHz" % (b, f) for b, f in WSPR_DIALS], sel=[b for b, f in WSPR_DIALS].index(cfg["band"]),
                                   note="Set the radio to this dial frequency (USB). The next period uses it.")
                    self.repaint = True
                    if i is not None:
                        cfg["band"] = WSPR_DIALS[i][0]
                        save()
                        tell("Set the radio to %.4f MHz USB" % WSPR_DIALS[i][1])
                elif ch in (ord("a"), ord("A")):
                    srcs = ft8_sources()
                    i = self._menu("SOUND INPUT (from the radio)", [sink_label(n) + "  " + n[:50] for n in srcs] or ["(none found)"])
                    self.repaint = True
                    if i is not None and srcs:
                        f8["src"] = srcs[i]
                        save()
                        tell("Saved - leave and come back to use it")
                elif ch in (ord("c"), ord("C")):
                    with eng.lock:
                        eng.spots = []
                    tell("List cleared (the saved log is kept)")
                elif ch in (ord("z"), ord("Z")):
                    res = eng.selftest()
                    self._view_text("WSPR SELF-TEST", "\n".join("%-26s %s" % (a, b) for a, b in res) +
                                    "\n\nStations you hear are saved in ~/gobag/wspr-spots.jsonl. This screen only listens: it never transmits.")
                    self.repaint = True
        finally:
            scr.timeout(500)
            eng.stop()
            self.repaint = True



# =====================================================================
#  Packet Terminal: our own Paracon-style client, straight through Direwolf's AGW port
#  (brought over from a packet terminal program)
# =====================================================================
PT_STATIONS = CFG + "/packet-stations.txt"
PT_SESSIONS = CFG + "/packet-sessions"
PT_CALL = DEFAULT_CALL + "-7"                       # this terminal's call sign (change with /call)
PT_CALL_RX = r"[A-Z0-9]{1,6}(-\d{1,2})?"
AGW_KINDS = {"I", "UI", "RR", "RNR", "REJ", "SREJ", "SABM", "SABME", "DISC", "UA", "DM", "FRMR", "XID", "TEST"}
PT_STATIONS_START = ""


def pt_dw_find():
    """The running Direwolf and its AGW port: {running, conf, agw}. AGW is 8000 unless the config says otherwise."""
    d = dict(running=False, conf=None, agw=8000)
    r = quiet(["pgrep", "-a", "-x", "direwolf"], 3)
    line = (r.stdout.strip().splitlines() or [""])[0] if r and r.returncode == 0 else ""
    if line:
        d["running"] = True
        parts = line.split()
        pid, a = parts[0], parts[1:]
        if "-c" in a and a.index("-c") + 1 < len(a):
            p = a[a.index("-c") + 1]
            try:
                wd = os.readlink("/proc/%s/cwd" % pid)
            except OSError:
                wd = HOME
            d["conf"] = p if os.path.isabs(p) else os.path.join(wd, p)
    if not d["conf"]:
        for p in (HOME + "/direwolf-packet.conf", HOME + "/direwolf.conf", HOME + "/direwolf-aprs.conf", "/etc/direwolf.conf"):
            if os.path.exists(p):
                d["conf"] = p
                break
    if d["conf"]:
        m = re.search(r"^\s*AGWPORT\s+(\d+)", "\n".join(read_lines(d["conf"], 3000)), re.M)
        if m:
            d["agw"] = int(m.group(1))
    return d


def agw_frame(kind, port=0, pid=0, frm="", to="", data=b""):
    """One AGWPE message: a 36-byte header, then the data."""
    return struct.pack("<BxxxBxBx10s10sII", port, ord(kind), pid, frm.encode("ascii", "ignore")[:9],
                       to.encode("ascii", "ignore")[:9], len(data), 0) + data


def agw_mon_frame(data):
    """Turn one of Direwolf's AGW monitor lines (' 1:Fm K1ABC-9 To ID <UI pid=F0 Len=12 >[14:55:22]' + the data)
    into a frame dict like the KISS decoder makes."""
    head, sep, body = data.partition(b"\r")
    h = head.decode("latin-1", "replace")
    m = re.match(r"^\s*\d+:Fm (\S+) To (\S+)(?: Via (\S+))?\s*<\s*([A-Za-z]+)([^>]*)>", h)
    if not m:
        return None
    src, dst, via, kind, rest = m.groups()
    kind = kind.upper()
    if kind not in AGW_KINDS:
        return None
    num = lambda rx: int(re.search(rx, rest).group(1)) if re.search(rx, rest) else None
    pid = re.search(r"pid=?([0-9A-Fa-f]{1,2})", rest)
    info = body[:-1] if body.endswith(b"\r") and kind in ("I", "UI") else body
    return dict(src=src.upper(), dst=dst.upper(), path=[v for v in (via or "").split(",") if v], cmd=True, pf=0,
                kind=kind, ns=num(r"\bS(\d)") or (0 if kind == "I" else None),
                nr=num(r"\bR(\d)") if kind not in ("I",) else (num(r"\bR(\d)") or 0),
                pid=int(pid.group(1), 16) if pid else None, info=info if kind in ("I", "UI") else b"")


def info_text(d, most=8):
    """The data part of a frame as readable text: NODES broadcasts decoded, binary bytes shown as dots."""
    if d.get("pid") == 0xCF and d.get("dst") == "NODES" and d.get("kind") == "UI":
        nn = netrom_nodes(d["info"])
        if nn:
            routes = ", ".join("%s:%s" % (a or c, c) for c, a, q in nn[1][:most])
            if len(nn[1]) > most:
                routes += " +%d more" % (len(nn[1]) - most)
            return "NODES from %s: %s" % (nn[0], routes or "(just saying hello - no routes)")
    txt = d["info"].decode("latin-1", "replace")
    txt = txt.replace("\r\n", "↵").replace("\r", "↵").replace("\n", "↵").rstrip("↵")
    txt = "".join(ch if (ch.isprintable() and ord(ch) < 0x7F) or ch == "↵" else "·" for ch in txt)
    if txt and PIDS.get(d.get("pid")) and d.get("pid") != 0xF0:
        txt = "[%s] %s" % (PIDS[d["pid"]], txt)
    return txt


def pt_parse_target(text):
    """'K1ABC-7 via the packet node,K6ABC' -> ('K1ABC-7', ['NODE1', 'K6ABC'], '') or None."""
    t = text.strip().upper()
    note = ""
    if "#" in t:
        t, _, note = t.partition("#")
        note = note.strip()
    p = re.split(r"[\s,]+", t.strip())
    if not p or not re.fullmatch(PT_CALL_RX, p[0]):
        return None
    via = [x for x in p[1:] if x not in ("VIA", "V")]
    if not all(re.fullmatch(PT_CALL_RX, x) for x in via) or len(via) > 7:
        return None
    return p[0], via, note


def pt_load_stations():
    if not os.path.exists(PT_STATIONS):
        try:
            os.makedirs(CFG, exist_ok=True)
            open(PT_STATIONS, "w").write(PT_STATIONS_START)
        except OSError:
            pass
    out = []
    for l in read_lines(PT_STATIONS, 500):
        if not l.strip() or l.lstrip().startswith("#"):
            continue
        r = pt_parse_target(l)
        if r:
            note = l.split("#", 1)[1].strip() if "#" in l else ""
            out.append((r[0], r[1], note))
    return out


def pt_clean(s):
    s = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", s)          # colors / cursor moves some systems send
    s = s.replace("\t", "    ")
    return "".join(ch for ch in s if ch.isprintable())


class PtSession:
    """The scrollback: finished lines plus the line still coming in (a prompt like 'de K1ABC>' has no line end)."""

    def __init__(self, logname):
        self.lines, self.partial, self.lock = [], "", threading.Lock()
        self.logname = logname

    def log(self, text):
        try:
            os.makedirs(PT_SESSIONS, exist_ok=True)
            with open(os.path.join(PT_SESSIONS, "%s-%s.txt" % (time.strftime("%Y-%m-%d"), self.logname)), "a") as f:
                f.write("%s %s\n" % (time.strftime("%H:%M:%S"), text))
        except OSError:
            pass

    def add(self, text, kind):
        with self.lock:
            if kind == "tx" and self.partial:                 # an answer to a prompt goes on the prompt's line
                text = self.partial.rstrip() + " " + text
                self.partial = ""
            elif self.partial:                               # a message goes below a half-finished line
                self.lines.append((pt_clean(self.partial), "rx"))
                self.partial = ""
            for l in text.split("\n"):
                self.lines.append((pt_clean(l), kind))
            del self.lines[:-5000]
        self.log({"tx": "> ", "sys": "* ", "err": "! "}.get(kind, "  ") + text)

    def add_rx(self, chunk):
        chunk = chunk.replace("\r\n", "\r").replace("\n", "\r")
        with self.lock:
            parts = (self.partial + chunk).split("\r")
            self.partial = parts[-1]
            for l in parts[:-1]:
                self.lines.append((pt_clean(l), "rx"))
                self.log("  " + l)
            del self.lines[:-5000]

    def clear(self):
        with self.lock:
            self.lines, self.partial = [], ""

    def view(self, width):
        """All lines wrapped to the width: [(text, kind)]."""
        with self.lock:
            src = list(self.lines) + ([(pt_clean(self.partial), "rx")] if self.partial else [])
        out = []
        width = max(10, width)
        import textwrap
        for t, k in src:
            if len(t) <= width:
                out.append((t, k))
                continue
            ind = " " * min(len(t) - len(t.lstrip(" ")) + 2, width // 3)
            for piece in textwrap.wrap(t, width, subsequent_indent=ind, drop_whitespace=True) or [""]:
                out.append((piece, k))
        return out


class PtAgwLink:
    """Talks to Direwolf's AGW port. Direwolf does all the AX.25 work (connect, retries, acks); this sends and
    receives the text. Events for the screen go into self.ev as (kind, text)."""

    def __init__(self, mycall):
        import queue
        self.mycall = mycall.upper()
        self.ev = queue.Queue()
        self.sock, self.state, self.peer, self.via, self.since, self.outstanding = None, "offline", None, [], 0, 0
        self.monitor, self.wlock, self._stop = False, threading.Lock(), threading.Event()
        self.port = pt_dw_find()["agw"]
        threading.Thread(target=self._run, daemon=True).start()
        threading.Thread(target=self._poll, daemon=True).start()

    def close(self):
        if self.state in ("connected", "connecting"):
            self.disconnect()
            time.sleep(0.3)
        self._stop.set()
        try:
            self.sock and self.sock.close()
        except OSError:
            pass

    def _send(self, kind, to="", data=b"", pid=0):
        s = self.sock
        if not s:
            return False
        try:
            with self.wlock:
                s.sendall(agw_frame(kind, 0, pid, self.mycall, to, data))
            return True
        except OSError:
            return False

    def _run(self):
        told = None
        while not self._stop.is_set():
            f = pt_dw_find()
            self.port = f["agw"]
            if not f["running"]:
                why = "Direwolf isn't running - start Packet Mode from the menu (R then 3)"
            else:
                try:
                    s = socket.create_connection(("127.0.0.1", self.port), timeout=4)
                    s.settimeout(1)
                    self.sock, self.state = s, "registering"
                    self._send("X")                            # register our call sign so Direwolf passes us its frames
                    if self.monitor:
                        self._send("m")
                    self._reader(s)
                    why = "Direwolf closed the AGW connection"
                except OSError as ex:
                    why = "Direwolf is running but its AGW port %d won't connect (%s) - check AGWPORT in %s" % (
                        self.port, getattr(ex, "strerror", None) or ex, (f["conf"] or "direwolf.conf").replace(HOME, "~"))
            if self.state in ("connected", "connecting"):
                self.ev.put(("err", "*** Lost the link to Direwolf - the connection to %s is gone" % self.peer))
            self.sock, self.state, self.peer = None, "offline", None
            if why != told:
                self.ev.put(("err", why))
                told = why
            self._stop.wait(4)

    def _reader(self, s):
        buf = b""
        while not self._stop.is_set():
            try:
                chunk = s.recv(8192)
            except socket.timeout:
                continue
            if not chunk:
                return
            buf += chunk
            while len(buf) >= 36:
                port, kind, pid, frm, to, n, _ = struct.unpack("<BxxxBxBx10s10sII", buf[:36])
                if len(buf) < 36 + n:
                    break
                data, buf = buf[36:36 + n], buf[36 + n:]
                self._got(chr(kind), frm.split(b"\0")[0].decode("ascii", "ignore").strip().upper(),
                          to.split(b"\0")[0].decode("ascii", "ignore").strip().upper(), data)

    def _got(self, kind, frm, to, data):
        text = data.decode("latin-1", "replace")
        if kind == "X":
            if data[:1] == b"\x01":
                self.state = "ready"
                self.ev.put(("sys", "Ready. Direwolf answers for %s on AGW port %d." % (self.mycall, self.port)))
            else:
                self.state = "refused"
                self.ev.put(("err", "Direwolf wouldn't take %s - another program (Paracon?) may be using that call sign. "
                                    "Type /call and a different SSID." % self.mycall))
        elif kind == "C":
            self.peer = frm if frm != self.mycall else to
            self.state, self.since, self.outstanding = "connected", time.time(), 0
            incoming = "To Station" in text
            self.ev.put(("sys", "*** %s connected to you" % self.peer if incoming else "*** Connected to %s" % self.peer))
            self.ev.put(("state", ""))
        elif kind == "d":
            gone = self.peer or frm
            self.state, self.peer, self.outstanding = "ready", None, 0
            msg = text.strip().strip("\0") or "*** Disconnected from %s" % gone
            if "RETRYOUT" in msg.upper():
                msg += "   (no answer - the station may be off the air or out of range)"
            self.ev.put(("sys", msg))
            self.ev.put(("state", ""))
        elif kind == "D":
            self.ev.put(("rx", text))
        elif kind == "Y" and len(data) >= 4:
            self.outstanding = struct.unpack("<I", data[:4])[0]
        elif kind in "UISTH":
            fr = agw_mon_frame(data)
            if fr:
                head = data.partition(b"\r")[0].decode("latin-1", "replace").strip("\0")
                self.ev.put(("mon", head))
                body = info_text(fr, most=99)
                for l in body.split("↵"):
                    if l.strip():
                        self.ev.put(("mon", l))
                return
            text = "".join(ch if (ch.isprintable() and ord(ch) < 0x7F) or ch in "\r\n" else "·" for ch in text)
            for l in text.replace("\r\n", "\r").replace("\n", "\r").split("\r"):
                l = l.strip("\0")
                if l.strip():
                    self.ev.put(("mon", l))

    def _poll(self):
        while not self._stop.wait(1.5):
            if self.state == "connected" and self.peer:
                self._send("Y", self.peer)                 # how many frames are still waiting for an ack

    def connect(self, call, via=()):
        if self.state in ("connected", "connecting"):
            return "Already connected to %s - type /d first" % self.peer
        if self.state != "ready":
            return "Not ready - Direwolf's AGW port isn't connected yet"
        call, via = call.upper(), [v.upper() for v in via]
        if via:
            data = bytes([len(via)]) + b"".join(v.encode("ascii").ljust(10, b"\0") for v in via)
            self._send("v", call, data)
        else:
            self._send("C", call)
        self.state, self.peer, self.via, self.since = "connecting", call, via, time.time()
        self.ev.put(("state", ""))
        return ""

    def send(self, text):
        if self.state != "connected":
            return False
        data = text.encode("latin-1", "replace") + b"\r"
        for i in range(0, len(data), 256):
            self._send("D", self.peer, data[i:i + 256], pid=0xF0)
        return True

    def disconnect(self):
        if self.state in ("connected", "connecting") and self.peer:
            self._send("d", self.peer)
            return True
        return False

    def toggle_monitor(self):
        self.monitor = not self.monitor
        self._send("m")                                    # Direwolf turns monitoring on / off for us
        return self.monitor


PT_OUR_CMDS = {"/c", "/connect", "/d", "/disc", "/disconnect", "/b", "/bye", "/s", "/stations", "/m", "/mon", "/monitor",
               "/call", "/clear", "/cls", "/h", "/help", "/?", "/q", "/quit"}

PT_HELP = """Packet Terminal - talks to other stations through Direwolf (start Packet Mode first: R then 3).
  /c CALL                   connect, for example  /c K1ABC-7
  /c CALL via DIGI,DIGI     connect through digipeaters or nodes
  /d                        disconnect
  /s                        your saved stations (pick one to connect, or add one)
  /m                        show / hide everything heard on the channel
  /call K1ABC-7            the call sign this terminal uses
  /clear                    clear the screen      /q  close this tab
  Any other /command (like /ex) goes to the station you're connected to.  // sends a line starting with /
  F2 connect   F3 disconnect   F4 stations   F5 monitor   PgUp/PgDn scroll   ↑↓ earlier lines
Everything is saved in ~/.config/gobag/packet-sessions."""


class PacketTermScreens:
    def pterm_screen(self):
        scr = self.scr
        st = settings()
        call = (st.get("term_call") or ((fd_settings().get("call") or DEFAULT_CALL) + "-7")).upper()
        link = PtAgwLink(call)
        ses = PtSession("terminal")
        ses.add(PT_HELP, "sys")
        mon = collections.deque(maxlen=3000)
        buf, hist, hpos, scroll, asking_close = "", list(st.get("term_hist") or []), None, 0, False
        scr.timeout(150)

        def do_connect(text):
            r = pt_parse_target(text)
            if not r:
                ses.add("That doesn't look like a call sign. Example:  /c K1ABC-7   or   /c K1ABC-7 via the packet node", "err")
                return
            call_, via, _ = r
            err = link.connect(call_, via)
            if err:
                ses.add(err, "err")
            else:
                ses.add("*** Connecting to %s%s ..." % (call_, (" via " + ",".join(via)) if via else ""), "sys")

        def stations():
            lst = pt_load_stations()
            opts = ["%-10s %-18s %s" % (c, ("via " + ",".join(v)) if v else "", n) for c, v, n in lst] + \
                   ["+  Add a station", "✎  Edit the list (~/.config/gobag/packet-stations.txt)"]
            i = self._menu("SAVED STATIONS - Enter connects", opts, note="" if lst else "No stations saved yet")
            if i is None:
                return
            if i < len(lst):
                c, v, _ = lst[i]
                do_connect(c + (" via " + ",".join(v) if v else ""))
            elif i == len(lst):
                c = self._prompt("CALL SIGN-SSID TO SAVE", "", 9, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-")
                if not c or not re.fullmatch(PT_CALL_RX, c):
                    return
                v = self._prompt("VIA (digipeaters or nodes, commas between - or leave empty)", "", 40,
                                 "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-, ") or ""
                n = self._prompt("NOTE (like 'Escondido BBS' - or leave empty)", "", 30, None, upper=False) or ""
                try:
                    os.makedirs(CFG, exist_ok=True)
                    with open(PT_STATIONS, "a") as f:
                        f.write("%-10s %s%s\n" % (c, ("via " + ",".join(x for x in re.split(r"[\s,]+", v) if x) + " ") if v.strip() else "",
                                                  ("# " + n) if n else ""))
                    self.say("Saved %s" % c)
                except OSError as ex:
                    self.say("Could not save: %s" % ex)
            else:
                txt = "\n".join(read_lines(PT_STATIONS, 1000))
                self.text_editor("SAVED STATIONS  ·  one per line:  CALL-SSID  via DIGI,DIGI  # note", txt, PT_STATIONS)
            self.repaint = True

        def command(c):
            w_ = c.split(None, 1)
            k, rest = w_[0].lower(), (w_[1] if len(w_) > 1 else "")
            if k in ("/c", "/connect"):
                if rest:
                    do_connect(rest)
                else:
                    v = self._prompt("CONNECT TO  (CALL-SSID, then optional: via DIGI,DIGI)", "", 60,
                                     "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-, ")
                    self.repaint = True
                    if v:
                        do_connect(v)
            elif k in ("/d", "/disc", "/disconnect", "/b", "/bye"):
                if not link.disconnect():
                    ses.add("Not connected.", "err")
            elif k in ("/s", "/stations"):
                stations()
            elif k in ("/m", "/mon", "/monitor"):
                on = link.toggle_monitor()
                ses.add("Monitor %s - %s" % ("ON" if on else "OFF", "everything heard on the channel shows in its own box" if on else "hidden"), "sys")
            elif k == "/call":
                nc = rest.strip().upper()
                if not re.fullmatch(PT_CALL_RX, nc or "x"):
                    ses.add("Type /call and a call sign, like /call K1ABC-7", "err")
                elif link.state in ("connected", "connecting"):
                    ses.add("Disconnect first (/d), then change your call sign", "err")
                else:
                    save_settings(term_call=nc)
                    link.close()
                    return ("restart", nc)
            elif k in ("/clear", "/cls"):
                ses.clear()
            elif k in ("/h", "/help", "/?"):
                ses.add(PT_HELP, "sys")
            elif k in ("/q", "/quit", "/exit"):
                return ("close", None)
            else:
                ses.add("Unknown command %s - type /help" % k, "err")
            return None

        try:
            while True:
                # ----- news from the link
                while True:
                    try:
                        kind, text = link.ev.get_nowait()
                    except Exception:
                        break
                    if kind == "rx":
                        ses.add_rx(text)
                        scroll = 0
                    elif kind == "mon":
                        mon.append((time.time(), text))
                    elif kind in ("sys", "err"):
                        ses.add(text, kind)
                        scroll = 0
                # ----- draw
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                t = " PACKET TERMINAL · %s · Direwolf AGW %d " % (link.mycall, link.port)
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                if link.state == "connected":
                    s_ = "● CONNECTED to %s%s   %s" % (link.peer, (" via " + ",".join(link.via)) if link.via else "", hm(time.time() - link.since))
                    if link.outstanding:
                        s_ += "   · %d frame%s waiting for an ack" % (link.outstanding, "" if link.outstanding == 1 else "s")
                    sa = self.cp(9) | curses.A_BOLD
                elif link.state == "connecting":
                    s_ = "◌ CONNECTING to %s ...   %ds   (Direwolf retries a few times; /d gives up)" % (link.peer, time.time() - link.since)
                    sa = self.cp(25) | curses.A_BOLD
                elif link.state == "ready":
                    s_ = "○ not connected   ·   /c CALL to connect   ·   /s saved stations"
                    sa = self.cp(11)
                else:
                    s_ = "○ offline - see the message below"
                    sa = self.cp(17) | curses.A_BOLD
                self.put(2, 3, s_[: w - 6], sa)
                mon_on = link.monitor
                side = mon_on and w >= 150
                mw = max(50, int(w * 0.4)) if side else 0
                top, bottom = 3, h - 6
                mh = 0
                if mon_on and not side:
                    mh = max(4, (bottom - top) // 3)
                sw = w - 4 - (mw + 1 if side else 0)
                sh = bottom - top - (mh + 1 if mh else 0)
                fa = self.cp(12) | curses.A_BOLD
                lines = ses.view(sw - 4)
                view = max(1, sh - 2)
                scroll = max(0, min(scroll, max(0, len(lines) - view)))
                shown = lines[max(0, len(lines) - view - scroll): len(lines) - scroll]
                title = "SESSION" + ("  (scrolled back %d - PgDn to return)" % scroll if scroll else "")
                self.box(top, 2, sw, title, [], fa, height=view)
                att = {"rx": self.cp(11), "tx": self.cp(25) | curses.A_BOLD, "sys": self.cp(9) | curses.A_BOLD, "err": self.cp(17) | curses.A_BOLD}
                for i, (tx, k) in enumerate(shown):
                    self.put(top + 1 + i, 4, tx, att.get(k, self.cp(11)))
                if mon_on:
                    ml = []
                    for tt, l in list(mon):
                        l = pt_clean(l)
                        hdr = bool(re.match(r"^\s*\d+:Fm ", l))
                        width = (mw if side else sw) - 4
                        while l:
                            ml.append((l[:width], hdr))
                            l, hdr = l[width:], False
                    if side:
                        mx, my, mhh = w - mw - 2, top, view
                    else:
                        mx, my, mhh = 2, top + view + 2, mh - 1
                    self.box(my, mx, mw if side else sw, "CHANNEL MONITOR (everything heard)", [], self.cp(7) | curses.A_BOLD, height=mhh)
                    for i, (l, hdr) in enumerate(ml[-mhh:]):
                        self.put(my + 1 + i, mx + 2, l, self.cp(10) | curses.A_BOLD if hdr else self.cp(11))
                # input line
                iy = h - 5
                pre = "%s> " % link.peer if link.state == "connected" else "> "
                room = w - 8 - len(pre)
                self.box_top(w - 4, "TYPE HERE", fa, iy - 1, 2)
                self.put(iy, 2, "│", fa)
                self.put(iy, w - 3, "│", fa)
                self.put(iy + 1, 2, "╰" + "─" * (w - 6) + "╯", fa)
                self.put(iy, 4, pre, self.cp(9) | curses.A_BOLD)
                self.put(iy, 4 + len(pre), (buf[-room:] + "_"), self.cp(13) | curses.A_BOLD)
                if asking_close:
                    q = " You're connected to %s.  Disconnect and close this tab?  Y = yes, any other key = no " % link.peer
                    self.put(h - 2, max(1, (w - len(q)) // 2), q[: w - 2], self.cp(9) | curses.A_BOLD | curses.A_REVERSE)
                elif self.msg and time.time() - self.msg_t < 5:
                    self.put(h - 2, max(1, (w - len(self.msg)) // 2), self.msg[: w - 2], self.cp(9) | curses.A_BOLD)
                else:
                    keys = "Enter send   /c connect   /d disconnect   /s stations   /m monitor   /help   F2-F5 shortcuts   Esc menu   F9 close"
                    if len(keys) > w - 4:
                        keys = "Enter send   /help   /c connect   /d disconnect   Esc menu   F9 close"
                    self.put(h - 2, max(1, (w - len(keys)) // 2), keys[: w - 2], self.cp(10) | curses.A_BOLD)
                try:
                    scr.move(iy, min(w - 4, 4 + len(pre) + min(len(buf), room)))
                except curses.error:
                    pass
                scr.refresh()
                # ----- keys
                try:
                    k = scr.get_wch()
                except curses.error:
                    continue
                if asking_close:
                    asking_close = False
                    if k in ("y", "Y"):
                        link.disconnect()
                        time.sleep(0.5)
                        break
                    continue
                if k == curses.KEY_RESIZE:
                    self.repaint = True
                elif k in ("\n", "\r", curses.KEY_ENTER):
                    line = buf
                    buf, hpos, scroll = "", None, 0
                    if line.startswith("//"):                    # "//text" always sends "/text" to the other end
                        line = line[1:]
                    elif line.startswith("/") and link.state == "connected" and \
                            line.split()[0].lower() not in PT_OUR_CMDS:   # a slash command for the node or BBS (like /ex)
                        pass
                    elif line.startswith("/"):
                        r = command(line.strip())
                        if r and r[0] == "close":
                            if link.state == "connected":
                                asking_close = True
                                continue
                            break
                        if r and r[0] == "restart":
                            link = PtAgwLink(r[1])
                            ses.add("Now using %s" % r[1], "sys")
                        continue
                    if link.state != "connected":
                        if line.strip() and pt_parse_target(line):
                            do_connect(line)
                        elif line.strip():
                            ses.add("Not connected - type /c and a call sign (or /s for your saved stations)", "err")
                        continue
                    link.send(line)
                    ses.add(line, "tx")
                    if line.strip() and (not hist or hist[-1] != line):
                        hist = (hist + [line])[-100:]
                        save_settings(term_hist=hist)
                elif k == "\x1b":
                    if buf:
                        buf, hpos = "", None
                    elif self.tabscreen:
                        go_menu()
                    else:
                        break
                elif k == "\t" and self.tabscreen:
                    tmux("next-window")
                elif k in ("\x7f", "\x08", curses.KEY_BACKSPACE):
                    buf = buf[:-1]
                elif k == "\x15":
                    buf = ""
                elif k == curses.KEY_UP and hist:
                    hpos = len(hist) - 1 if hpos is None else max(0, hpos - 1)
                    buf = hist[hpos]
                elif k == curses.KEY_DOWN and hpos is not None:
                    hpos += 1
                    if hpos >= len(hist):
                        hpos, buf = None, ""
                    else:
                        buf = hist[hpos]
                elif k == curses.KEY_PPAGE:
                    scroll += max(1, view - 2)
                elif k == curses.KEY_NPAGE:
                    scroll = max(0, scroll - max(1, view - 2))
                elif k == curses.KEY_END:
                    scroll = 0
                elif k == curses.KEY_F2:
                    command("/c")
                elif k == curses.KEY_F3:
                    command("/d")
                elif k == curses.KEY_F4:
                    stations()
                elif k == curses.KEY_F5:
                    command("/m")
                elif k == curses.KEY_F9:
                    if link.state == "connected":
                        asking_close = True
                    else:
                        break
                elif isinstance(k, str) and k.isprintable() and len(buf) < 250:
                    buf += k
        finally:
            link.close()
            scr.timeout(500)



# =====================================================================
#  CW Station: decode CW off the air, show it in plain English, send replies.
#  Built on the radio engine of "ZBM2 CW Tool" by Deric Knight (KO6EJV), MIT license
#  (https://github.com/ko6ejv/zbm2-cw-tool). The installer downloads his files into ~/gobag/cwtool;
#  this screen is our own front end for them.
# =====================================================================
CW_DIR = os.environ.get("GOBAG_CW_DIR") or (GB + "/cwtool")
CW_VENV = GB + "/cwtool-venv"
CW_CFG = CFG + "/cw.json"
CW_TESTED = "3.5.9"                                      # the ZBM2 CW Tool version this was built and tested against
CW_LIC = {"technician": "Technician", "general": "General", "advanced": "General", "extra": "Amateur Extra"}
CW_KEYS = ("audio_in", "audio_in_ch", "rx_gain_db", "audio_out", "cat_backend", "rigctld_host", "rigctld_port", "rig_model",
           "key_method", "key_port", "key_line", "ptt_method", "tone", "auto_tone", "match_wpm", "manual_wpm", "wpm_offset",
           "tx_drive", "neural_decoder", "ptt_port")


def cw_saved():
    try:
        return json.load(open(CW_CFG))
    except (OSError, ValueError):
        return {}


def cw_save(**kw):
    d = cw_saved()
    d.update(kw)
    try:
        os.makedirs(CFG, exist_ok=True)
        json.dump(d, open(CW_CFG, "w"), indent=1)
    except OSError:
        pass


def cw_load_engine():
    """-> ((engine, plain, qso, config) modules, "") or (None, why it can't run)."""
    if not os.path.exists(CW_DIR + "/engine.py"):
        return None, "The CW engine files aren't installed yet. Run the Go Bag installer again while you're online."
    for sp in glob.glob(CW_VENV + "/lib/python3*/site-packages"):
        if sp not in sys.path:
            sys.path.append(sp)                          # (appended, so it never hides a standard module)
    if CW_DIR not in sys.path:
        sys.path.append(CW_DIR)
    try:
        import engine as E
        import plain as PL
        import qso as Q
        import config as C
        return (E, PL, Q, C), ""
    except Exception as ex:
        return None, "The CW engine couldn't start (%s). Run the Go Bag installer again while you're online." % ex


def cw_make_cfg(C, me, name, qth, grid_sq, E=None):
    cfg = dict(C.DEFAULTS)
    cfg.update(call=me, name=name, qth=qth, grid=grid_sq, license_class=CW_LIC.get(license_class(), "General"), license_guard=True,
               cat_backend="none", key_method="audio", ptt_method="VOX", tone=650, auto_tone=True,
               rbn_enable=False, bandcond_enable=False, update_check=False, gt_enable=False, earcons_on=False,
               auto_lookup=False, auto_qrz_upload=False, auto_lotw_upload=False, setup_done=True,
               data_dir=CFG + "/cw-data", log_path=CFG + "/cw-log.adi")
    port = ft8_port("")                                    # a Digirig's serial port, if one is plugged in
    if port:
        cfg.update(ptt_method="RTS", ptt_port=port)        # tone through the audio + PTT on its RTS line (same as FT8)
    saved = cw_saved()
    if E is not None:                                      # a Digirig's sound card ("USB Audio Device"): use it unless you chose another
        for key, kind in (("audio_in", "input"), ("audio_out", "output")):
            if not saved.get(key):
                try:
                    hit = [l for l in E.dev_labels(kind) if "USB Audio Device" in l and "[ALSA]" in l]
                    if hit:
                        cfg[key] = hit[0]
                except Exception:
                    pass
    cfg.update({k: v for k, v in saved.items() if k in CW_KEYS})
    return cfg


class CwScreens:
    def cw_screen(self):
        scr = self.scr
        mods, why = cw_load_engine()
        if not mods:
            self.repaint = True
            self._view_text("CW STATION", why + "\n\nThe decoder and rig control come from ZBM2 CW Tool by KO6EJV (MIT license)."
                            "\nThe installer downloads them from github.com/ko6ejv/zbm2-cw-tool.")
            return
        E, PL, Q, C = mods
        import queue as _q
        ev = _q.Queue()
        me = (fd_settings().get("call") or DEFAULT_CALL).upper()
        lat, lon, _src = self.watch.loc
        gsq = grid(lat, lon) if lat is not None else ""
        cfg = cw_make_cfg(C, me, "", "", gsq, E)
        eng = E.Engine(cfg, lambda kind, val: ev.put((kind, val)))
        lines = []                          # transcript: [kind, text]  kind: rx / tx
        pe = []                             # plain English: (who, text)
        st = dict(status="starting...", err=False, wpm=0, sn=None, tone=cfg["tone"], blocked="", armed=False, sim=False, alert="")
        buf, macro_buf, scroll = "", None, 0
        ok_new, msg_t = "", 0.0
        scr.timeout(150)

        def note(text, err=False):
            st["blocked"], st["err"] = text, err
            nonlocal msg_t
            msg_t = time.time()

        def drain():
            while True:
                try:
                    kind, val = ev.get_nowait()
                except Exception:
                    return
                if kind == "rx":
                    if lines and lines[-1][0] == "rx":
                        lines[-1][1] += val
                    else:
                        lines.append(["rx", val])
                    del lines[:-300]
                elif kind == "txstart":
                    lines.append(["tx", ""])
                elif kind == "txchar":
                    if lines and lines[-1][0] == "tx":
                        lines[-1][1] += val
                    else:
                        lines.append(["tx", val])
                elif kind == "segment":
                    s = PL.translate(val, me)
                    if s:
                        pe.append(("THEY SAID", s))
                        del pe[:-40]
                elif kind == "status":
                    st["status"], st["err"] = val
                elif kind == "blocked":
                    note(val, True)
                elif kind == "meter":
                    st["sn"], st["wpm"], _, st["tone"], _ = val[0], val[1], val[2], val[3], val[4]
                elif kind == "alerts":
                    for a in val[0]:
                        st["alert"] = a.plain
                elif kind == "txdone":
                    pass

        def arm():
            if st["armed"]:
                st["armed"] = False
                note("TX is OFF - the radio will not be keyed")
                return
            if st["sim"]:
                st["armed"] = True
                return
            i = self._menu("ARM TRANSMIT?", ["No - listen only", "Yes - I'm ready to key my radio (my license, my responsibility)"],
                           note="With CAT on, the CW Tool checks the band against your license class. Without CAT it can't.")
            self.repaint = True
            st["armed"] = i == 1
            note("TX ARMED - Enter sends, Esc stops" if st["armed"] else "TX stays OFF")

        def do_send(text, raw=False):
            nonlocal buf, macro_buf
            if not text.strip():
                return
            if not st["armed"] and not st["sim"]:
                note("TX is OFF - press F10 to arm it first", True)
                return
            full = text.upper() if raw else eng.ender.finish(text, eng.qso.call or eng.room.partner)[0]
            if eng.send(full):
                buf, macro_buf = "", None
            # (if the engine refused, it says why through a 'blocked' event)

        def setup():
            while True:
                c = eng.cfg
                opts = ["Audio in (radio):  %s" % (c.get("audio_in") or "system default"),
                        "Audio out (for tone keying):  %s" % (c.get("audio_out") or "system default"),
                        "Radio control (CAT):  %s" % ({"none": "off", "hamlib_existing": "rigctld on %s:%s" % (c["rigctld_host"], c["rigctld_port"])}.get(c["cat_backend"], c["cat_backend"])),
                        "Keying:  %s" % (("tone through the audio, PTT on %s %s" % (c["ptt_port"] or "?", c["ptt_method"])
                                          if c["key_method"] == "audio" and c["ptt_method"] in ("RTS", "DTR") else
                                          "tone through the audio (VOX)") if c["key_method"] == "audio" else
                                         {"rigkeyer": "CAT / rigctld keyer",
                                          "serial": "serial line %s is the key, on %s" % (c.get("key_line", "DTR"), c.get("key_port") or "?")}.get(c["key_method"], c["key_method"])),
                        "Pitch (Hz):  %d%s" % (c["tone"], "  (follows the signal)" if c["auto_tone"] else "  (fixed)"),
                        "Send speed:  %s" % ("match theirs" if c["match_wpm"] else "fixed %d WPM" % c["manual_wpm"]),
                        "Neural decoder:  %s" % ("ON" if c.get("neural_decoder", True) else "OFF (basic decoder)"),
                        "Done"]
                i = self._menu("CW STATION SETUP", opts, note="Call sign, license class and grid come from Go Bag Command.")
                self.repaint = True
                if i is None or i == 7:
                    return
                ch = {}
                if i in (0, 1):
                    kind = "input" if i == 0 else "output"
                    try:
                        labels = E.dev_labels(kind)
                    except Exception as ex:
                        note("No sound devices found (%s)" % ex, True)
                        continue
                    j = self._menu("AUDIO " + kind.upper(), ["(system default)"] + labels)
                    self.repaint = True
                    if j is None:
                        continue
                    ch["audio_in" if i == 0 else "audio_out"] = "" if j == 0 else labels[j - 1]
                elif i == 2:
                    j = self._menu("RADIO CONTROL", ["Off - listen and send by audio only", "rigctld (Hamlib) already running on this laptop"])
                    self.repaint = True
                    if j is None:
                        continue
                    ch["cat_backend"] = "none" if j == 0 else "hamlib_existing"
                    if j == 1:
                        p = self._prompt("RIGCTLD PORT", str(c["rigctld_port"]), 5, "0123456789")
                        self.repaint = True
                        if p:
                            ch["rigctld_port"] = int(p)
                elif i == 3:
                    j = self._menu("KEYING", ["Tone through the audio + PTT on the Digirig's RTS line  (Digirig, the usual choice)",
                                              "Tone through the audio + PTT on the Digirig's DTR line",
                                              "Tone through the audio only (radio has VOX)",
                                              "CAT / rigctld keyer (radio keys itself)",
                                              "Serial line as the CW key, DTR (radio has a CW key input)",
                                              "Serial line as the CW key, RTS"],
                                   note="Most radios used with a Digirig want the first one. The tone goes out the Digirig's audio and the serial line keys PTT.")
                    self.repaint = True
                    if j is None:
                        continue
                    if j in (0, 1, 4, 5):
                        dflt = c.get("ptt_port") or c.get("key_port") or ft8_port("") or "/dev/ttyUSB0"
                        p = self._prompt("SERIAL PORT", dflt, 80, None, upper=False)
                        self.repaint = True
                        if not p:
                            continue
                        if j in (0, 1):
                            ch.update(key_method="audio", ptt_method="RTS" if j == 0 else "DTR", ptt_port=p)
                        else:
                            ch.update(key_method="serial", key_line="DTR" if j == 4 else "RTS", key_port=p, ptt_method="VOX")
                    elif j == 2:
                        ch.update(key_method="audio", ptt_method="VOX")
                    else:
                        ch.update(key_method="rigkeyer", ptt_method="VOX")
                elif i == 4:
                    p = self._prompt("PITCH IN HZ  (400-1000; empty = follow the signal)", "" if c["auto_tone"] else str(c["tone"]), 4, "0123456789")
                    self.repaint = True
                    if p is None:
                        continue
                    if p.strip():
                        ch.update(tone=min(1000, max(300, int(p))), auto_tone=False)
                    else:
                        ch["auto_tone"] = True
                elif i == 5:
                    p = self._prompt("SEND SPEED IN WPM  (empty = match theirs)", "" if c["match_wpm"] else str(c["manual_wpm"]), 2, "0123456789")
                    self.repaint = True
                    if p is None:
                        continue
                    ch.update(match_wpm=not p.strip(), manual_wpm=min(40, max(5, int(p))) if p.strip() else c["manual_wpm"])
                elif i == 6:
                    ch["neural_decoder"] = not c.get("neural_decoder", True)
                if ch:
                    eng.cfg.update(ch)
                    cw_save(**ch)
                    try:
                        eng.apply_config()
                        eng.start_audio()
                        eng.set_tone(eng.cfg["tone"], auto=eng.cfg["auto_tone"])
                    except Exception as ex:
                        note("Couldn't apply that: %s" % ex, True)

        try:
            eng.start()
        except Exception as ex:                       # no sound hardware / PortAudio missing: the practice simulator still works
            st["status"], st["err"] = "No audio input: %s" % str(ex)[:60], True
            note("Can't open the radio's audio yet. Press F9 to pick a device, or Ctrl+P for the practice simulator.", True)
        try:
            while True:
                drain()
                self.begin_frame()
                h, w = scr.getmaxyx()
                self.frame(h, w, self.cp(12) | curses.A_BOLD)
                t = " CW STATION · %s%s " % (me, "   · PRACTICE SIMULATOR ·" if st["sim"] else "")
                self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
                self.put(2, 3, ("● " if not st["err"] else "○ ") + st["status"][: w - 8],
                         (self.cp(9) | curses.A_BOLD) if not st["err"] else self.cp(17) | curses.A_BOLD)
                rig = ("%s %s" % ("{:,.2f}".format(eng.freq / 1000.0), eng.mode)) if getattr(eng, "freq", 0) else "no CAT"
                sn = st["sn"]
                stats = "THEIR %s WPM   YOURS %d WPM   PITCH %d Hz   SIGNAL %s   RADIO %s   TX %s" % (
                    ("%d" % st["wpm"]) if st["wpm"] else "--", eng.tx_wpm(), st["tone"] or eng.cfg["tone"],
                    ("%d dB" % sn) if sn is not None else "--", rig, "ARMED" if st["armed"] else "off")
                self.put(3, 3, stats[: w - 6], (self.cp(25) | curses.A_BOLD) if st["armed"] else self.cp(11))
                side = w >= 110
                sw_ = 36 if side else 0
                lw = w - 4 - (sw_ + 1 if side else 0)
                top, bottom = 5, h - 7
                pe_h = min(8, max(4, (bottom - top) // 4))
                rx_h = max(4, bottom - top - pe_h)
                fa = self.cp(12) | curses.A_BOLD
                # transcript
                self.box(top, 2, lw, "WHAT'S BEING SENT AND RECEIVED", [], fa, height=rx_h - 2)
                rows = []
                for kind, txt in lines:
                    for k, piece in enumerate(textwrap.wrap(("► " if kind == "tx" else "") + txt, max(10, lw - 4)) or [""]):
                        rows.append((kind, piece))
                view = rx_h - 2
                for i, (kind, piece) in enumerate(rows[-view:]):
                    self.put(top + 1 + i, 4, piece, (self.cp(25) | curses.A_BOLD) if kind == "tx" else self.cp(1) | curses.A_BOLD)
                # plain english
                py = top + rx_h
                self.box(py, 2, lw, "PLAIN ENGLISH  ·  what the shorthand means", [], self.cp(7) | curses.A_BOLD, height=pe_h - 1)
                prow = []
                for who, txt in pe:
                    for k, piece in enumerate(textwrap.wrap(txt, max(10, lw - 18)) or [""]):
                        prow.append((who if k == 0 else "", piece))
                for i, (who, piece) in enumerate(prow[-(pe_h - 1):]):
                    self.put(py + 1 + i, 4, "%-10s" % who, self.cp(9) | curses.A_BOLD)
                    self.put(py + 1 + i, 15, piece, self.cp(11))
                # them
                if side:
                    q = eng.qso
                    L = [("Callsign   %s" % (q.call or "-"), 1 if q.call else 3), ("Their RST  %s" % (q.rst_rcvd or "-"), 0),
                         ("Name       %s" % (q.name or "-"), 0), ("Location   %s" % (q.qth or "-"), 0), ("Grid       %s" % (q.grid or "-"), 0)]
                    if q.grid and gsq:
                        try:
                            km, brg = Q.dist_bearing(gsq[:4] if len(gsq) < 6 else gsq, q.grid)
                            L += [("", 0), ("%d mi / %d km" % (km * 0.621371, km), 3), ("beam heading %d°" % brg, 3)]
                        except Exception:
                            pass
                    L += [("", 0), ("QSO state  %s" % q.state, 3)]
                    if st["alert"]:
                        L += [("", 0), (st["alert"][: sw_ - 4], 2)]
                    self.box(top, w - sw_ - 2, sw_, "THEM", L, self.cp(7) | curses.A_BOLD, height=bottom - top - 1)
                # input
                iy = h - 6
                full = ""
                if buf and macro_buf != buf:
                    try:
                        full = eng.ender.finish(buf, eng.qso.call or eng.room.partner)[0]
                    except Exception:
                        full = ""
                elif buf:
                    full = buf
                self.box_top(w - 4, "NEXT  (Enter sends)", fa, iy, 2)
                for r in (1, 2):
                    self.put(iy + r, 2, "│", fa)
                    self.put(iy + r, w - 3, "│", fa)
                self.put(iy + 3, 2, "╰" + "─" * (w - 6) + "╯", fa)
                room = w - 12
                self.put(iy + 1, 4, "NEXT> ", self.cp(9) | curses.A_BOLD)
                self.put(iy + 1, 10, (buf.upper()[-room:] + "_"), self.cp(13) | curses.A_BOLD)
                if full:
                    self.put(iy + 2, 4, ("goes out as: " + full)[: w - 8], self.cp(10))
                if self.msg and time.time() - self.msg_t < 5:
                    self.put(h - 2, max(1, (w - len(self.msg)) // 2), self.msg[: w - 2], self.cp(9) | curses.A_BOLD)
                elif st["blocked"] and time.time() - msg_t < 8:
                    self.put(h - 2, max(1, (w - len(st["blocked"])) // 2), st["blocked"][: w - 2],
                             (self.cp(17) | curses.A_BOLD) if st["err"] else self.cp(9) | curses.A_BOLD)
                else:
                    keys = "F2 CQ  F3 answer  F4 RST  F5 73  F6 AGN?  F7 QRS  F8 my call  Enter send  F9 setup  F10 arm TX  ^P practice  Esc menu  ^X close tab"
                    if len(keys) > w - 4:
                        keys = "F2-F8 phrases  Enter send  F9 setup  F10 arm TX  ^P practice  Esc menu  ^X close"
                    self.put(h - 2, max(1, (w - len(keys)) // 2), keys[: w - 2], self.cp(10) | curses.A_BOLD)
                try:
                    scr.move(iy + 1, min(w - 4, 10 + min(len(buf), room)))
                except curses.error:
                    pass
                scr.refresh()
                try:
                    k = scr.get_wch()
                except curses.error:
                    continue
                if k == curses.KEY_RESIZE:
                    self.repaint = True
                elif k in ("\n", "\r", curses.KEY_ENTER, curses.KEY_F1):
                    do_send(buf, raw=bool(macro_buf and macro_buf == buf))
                elif k == "\x1b":
                    if eng.tx.busy.is_set():
                        eng.stop_tx()
                    elif buf:
                        buf, macro_buf = "", None
                    elif self.tabscreen:
                        go_menu()
                    else:
                        break
                elif k in ("\x18", curses.KEY_F12):               # Ctrl+X or F12: close this tab
                    break
                elif k == "\t" and self.tabscreen:
                    tmux("next-window")
                elif k in ("\x7f", "\x08", curses.KEY_BACKSPACE):
                    buf = buf[:-1]
                elif k == "\x15":
                    buf, macro_buf = "", None
                elif k == "\x10":                                  # Ctrl+P: practice simulator
                    st["sim"] = not st["sim"]
                    st["armed"] = st["sim"]
                    try:
                        eng.set_sim(st["sim"])
                    except Exception as ex:
                        st["sim"] = False
                        note("Simulator failed: %s" % ex, True)
                    note("Practice simulator %s - nothing goes on the air" % ("ON" if st["sim"] else "OFF"))
                elif k in (curses.KEY_F2, curses.KEY_F3, curses.KEY_F4, curses.KEY_F5, curses.KEY_F6, curses.KEY_F7, curses.KEY_F8):
                    kind = {curses.KEY_F2: "cq", curses.KEY_F3: "answer", curses.KEY_F4: "report", curses.KEY_F5: "73",
                            curses.KEY_F6: "agn", curses.KEY_F7: "qrs", curses.KEY_F8: "call"}[k]
                    buf = macro_buf = Q.macro(kind, eng.cfg, eng.qso, Q.rst_from_snr(st["sn"] if st["sn"] is not None else 10))
                elif k == curses.KEY_F9:
                    setup()
                elif k == curses.KEY_F10:
                    arm()
                elif k == curses.KEY_LEFT or k == curses.KEY_RIGHT:
                    f = (st["tone"] or eng.cfg["tone"]) + (10 if k == curses.KEY_RIGHT else -10)
                    eng.set_tone(f, auto=False)
                    st["tone"] = f
                    cw_save(tone=f, auto_tone=False)
                    eng.cfg["auto_tone"] = False
                elif isinstance(k, str) and k.isprintable() and len(buf) < 200:
                    buf += k.upper()
                    macro_buf = None
        finally:
            try:
                eng.shutdown()
            except Exception:
                pass
            scr.timeout(500)


# =====================================================================
#  Satellite Station: the passes you care about, a sky plot of each one, and what to listen for
# =====================================================================
COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
SAT_POPULAR = ["METEOR-M2 3", "METEOR-M2 4", "ISS (ZARYA)"]
SAT_NOTES = [
    ("METEOR-M2", "Weather pictures. Its digital LRPT signal is in the 137 MHz band. You need an SDR and a 137 MHz antenna "
                  "(a V-dipole or quadrifilar). Passes above 40° give the best pictures."),
    ("ISS", "Ham radio on the space station: FM voice repeater 145.990 up / 437.800 down, APRS 145.825, and picture (SSTV) events "
            "on 145.800 MHz. FM, with a handheld and a simple antenna."),
]


SAT_IMG = GB + "/sat-images"                 # one folder per recorded pass
SAT_ARM = CFG + "/sat-armed.json"            # passes you armed (kept, so closing the tab doesn't lose them)
SAT_REC = {"METEOR-M2": dict(pipe="meteor_m2-x_lrpt", freq=137.9, what="Meteor weather pictures (LRPT)")}   # what SatDump can decode for us
SAT_AUTO_EL = 30                              # "record automatically" only takes passes at least this high


def sat_rec_for(name):
    for k, v in SAT_REC.items():
        if k in name:
            return v
    return None


def sat_arm_load():
    d = read_json(SAT_ARM)
    return [a for a in (d or []) if isinstance(a, dict) and "aos" in a]


def sat_arm_save(lst):
    try:
        os.makedirs(CFG, exist_ok=True)
        tmp = SAT_ARM + ".new"
        json.dump(lst, open(tmp, "w"))
        os.replace(tmp, SAT_ARM)
    except OSError:
        pass


def sat_key(p):
    return "%s@%d" % (p["sat"], int(p["aos"]))


def sat_armed_for(p, lst):
    """The armed entry for this pass, or None. Start times drift a few seconds each time the
    pass list is recomputed, so match on the satellite and an overlapping time, not an exact key."""
    for a in lst:
        if a.get("sat") == p["sat"] and abs(a["aos"] - p["aos"]) < 600:
            return a
    return None


def sat_captures():
    out = []
    for d in sorted(glob.glob(SAT_IMG + "/*"), reverse=True):
        if not os.path.isdir(d):
            continue
        meta = read_json(d + "/gobag.json") or {}
        pngs = sorted(glob.glob(d + "/**/*.png", recursive=True))
        out.append(dict(dir=d, meta=meta, pngs=pngs))
    return out


def png_ratio(path):
    try:
        b = open(path, "rb").read(32)
        w, h = struct.unpack(">II", b[16:24])
        return w / float(h) if w and h else 1.0
    except (OSError, struct.error):
        return 1.0


def compass(az):
    return "" if az is None else COMPASS[int((az % 360) / 45.0 + 0.5) % 8]


def sat_azel(sat, t, lat, lon):
    """Azimuth and elevation (degrees) of a satellite from a spot on the ground."""
    obs, up = observer(lat, lon)
    x, y, z = sat.ecef(t)
    rx, ry, rz = x - obs[0], y - obs[1], z - obs[2]
    la, lo = math.radians(lat), math.radians(lon)
    e = -math.sin(lo) * rx + math.cos(lo) * ry
    n = -math.sin(la) * math.cos(lo) * rx - math.sin(la) * math.sin(lo) * ry + math.cos(la) * rz
    u = up[0] * rx + up[1] * ry + up[2] * rz
    d = math.sqrt(rx * rx + ry * ry + rz * rz)
    return math.degrees(math.atan2(e, n)) % 360, math.degrees(math.asin(max(-1.0, min(1.0, u / d)))), d


def pass_track(sat, p, lat, lon, step=15):
    out, t = [], p["aos"]
    while t <= p["los"]:
        az, el, _ = sat_azel(sat, t, lat, lon)
        out.append((t, az, el))
        t += step
    return out


def pass_quality(el):
    return ("EXCELLENT", 1) if el >= 60 else ("GOOD", 1) if el >= 40 else ("FAIR", 0) if el >= 25 else ("LOW - weak and short", 3)


def sat_choices():
    have = {n.upper() for n in tle_entries("\n".join(read_lines(TLE, 100000)))}
    return [n for n in SAT_POPULAR if n in have]


def sky_plot(ry, track, now_pos=None):
    """Draw a sky chart as a list of strings (north up, east right): rings at the horizon and 45°, the path, rise, set, peak."""
    rx = ry * 2
    W, H = rx * 2 + 5, ry * 2 + 1
    g = [[" "] * W for _ in range(H)]
    cx, cy = rx + 2, ry

    def plot(az, el, ch):
        r = max(0.0, min(1.0, (90 - el) / 90.0))
        x = int(round(cx + rx * r * math.sin(math.radians(az))))
        y = int(round(cy - ry * r * math.cos(math.radians(az))))
        if 0 <= y < H and 0 <= x < W:
            g[y][x] = ch
    for a in range(0, 360, 6):
        plot(a, 0, "·")
    for a in range(0, 360, 12):
        plot(a, 45, "·")
    g[cy][cx] = "+"
    for lab, (x, y) in (("N", (cx, 0)), ("S", (cx, H - 1)), ("E", (W - 1, cy)), ("W", (0, cy))):
        g[y][x] = lab
    if track:
        for _, az, el in track:
            plot(az, max(0, el), "o")
        pk = max(track, key=lambda r: r[2])
        plot(pk[1], pk[2], "*")
        plot(track[0][1], 0, "R")
        plot(track[-1][1], 0, "S")
    if now_pos:
        plot(now_pos[0], max(0, now_pos[1]), "@")
    return ["".join(r) for r in g]


AWAKE_FILE = HOME + "/.cache/gobag/awake.json"       # what the screen settings were before we held them awake
_AWAKE = {"on": False, "t": 0.0, "inh": None}


def _xset(*args):
    try:
        return subprocess.run(["xset"] + list(args), capture_output=True, text=True, timeout=4).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def awake_hold():
    """Keep the screen on and unlocked (called every few seconds while the satellite tab is open)."""
    now = time.time()
    if _AWAKE["on"] and now - _AWAKE["t"] < 20:
        return
    if not _AWAKE["on"]:
        _AWAKE["on"] = True
        try:                                              # closing the tmux window sends SIGHUP: put the settings back first
            for sg in (signal.SIGHUP, signal.SIGTERM):
                signal.signal(sg, lambda n, f: (awake_release(), sys.exit(0)))
        except (ValueError, OSError):
            pass
        if not os.path.exists(AWAKE_FILE):                # remember the settings once (a crash must not lose them)
            q = _xset("q")
            m = re.search(r"timeout:\s+(\d+)\s+cycle:\s+(\d+)", q)
            try:
                os.makedirs(os.path.dirname(AWAKE_FILE), exist_ok=True)
                json.dump(dict(dpms="DPMS is Enabled" in q, to=int(m.group(1)) if m else 600, cy=int(m.group(2)) if m else 600),
                          open(AWAKE_FILE, "w"))
            except OSError:
                pass
        if shutil.which("systemd-inhibit"):               # also stops the desktop's own idle lock / sleep
            try:
                _AWAKE["inh"] = subprocess.Popen(
                    ["systemd-inhibit", "--what=idle:sleep", "--who=Go Bag Command", "--why=Satellite tab open",
                     "sh", "-c", "while kill -0 %d 2>/dev/null; do sleep 5; done" % os.getpid()],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass
    _AWAKE["t"] = now
    tmux("set", "-g", "lock-after-time", "0")             # the Go Bag idle lock
    _xset("s", "off")
    _xset("-dpms")
    _xset("s", "reset")


def awake_release():
    if not _AWAKE["on"]:
        return
    _AWAKE["on"] = False
    p = _AWAKE.get("inh")
    if p:
        try:
            p.terminate()
        except OSError:
            pass
        _AWAKE["inh"] = None
    try:
        d = json.load(open(AWAKE_FILE))
    except (OSError, ValueError):
        d = None
    if d:
        _xset("s", str(d.get("to", 600)), str(d.get("cy", 600)))
        _xset("s", "on")
        if d.get("dpms"):
            _xset("+dpms")
        try:
            os.remove(AWAKE_FILE)
        except OSError:
            pass
    lock_setup_tmux()


atexit.register(awake_release)


class SatScreens:
    def satstn_screen(self):
        """The satellite tab keeps the screen awake and unlocked while it is open, so a recording is never cut off."""
        awake_hold()
        try:
            self._satstn_loop()
        finally:
            awake_release()

    def _satstn_loop(self):
        scr = self.scr
        scr.timeout(500)
        sel = 0
        note = ""
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            lat, lon, src = self.watch.loc
            now = time.time()
            passes = self.watch.passes
            sel = max(0, min(sel, len(passes) - 1))
            side = w >= 96
            plot_w = 44 if side else 0
            lw = w - 4 - (plot_w + 1 if side else 0)
            self.sat_tick()
            armed = sat_arm_load()
            sats = load_sats()
            by = {s.name: s for s in sats}
            age = self.watch.tle_age
            head = "Tracking: %s     Orbit data: %s     Passes above %d°" % (
                ", ".join(short(s.name) for s in sats) or "nothing yet",
                ("%.1f days old" % (age / 86400)) if age else "none - press U", settings().get("min_el", 10))
            self.put(3, 3, head[: w - 6], self.cp(11))
            run = getattr(self, "sat_run", None)
            if run:
                left = max(0, int(run["los"] + 90 - now))
                self.put(4, 3, ("● RECORDING %s  ·  %d:%02d left  ·  keep this tab open" % (short(run["sat"]), left // 60, left % 60))[: w - 6], self.cp(17) | curses.A_BOLD)
            elif getattr(self, "sat_status", "") and now - getattr(self, "sat_status_t", 0) < 600:
                self.put(4, 3, self.sat_status[: w - 6], self.cp(9) | curses.A_BOLD)
            elif age and age > 7 * 86400:
                self.put(4, 3, "Orbit data is over a week old, so times may be off. Press U to update it (needs internet)."[: w - 6], self.cp(17) | curses.A_BOLD)
            elif armed or settings().get("sat_auto"):
                busy = list(getattr(self.watch, "sdr", None) or [])
                if busy:
                    self.put(4, 3, ("SDR BUSY: %s is using it. Close it before the pass or the recording will be skipped." % ", ".join(busy))[: w - 6], self.cp(17) | curses.A_BOLD)
                else:
                    self.put(4, 3, "SDR free. Armed passes will record on their own - leave this tab open."[: w - 6], self.cp(10))
            top = 5
            lh = max(4, min(h - top - 14, len(passes) + 2))
            # ----- pass list
            lines = []
            lines.append(("%-13s %-13s %-5s %-6s %-11s %s" % ("SATELLITE", "STARTS", "MAX", "LENGTH", "RISE→SET", "WHEN"), 1))
            for i, p in enumerate(passes[: max(1, lh - 2)]):
                tr_ = by.get(p["sat"])
                rs = ""
                if tr_ and lat is not None:
                    a1 = sat_azel(tr_, p["aos"], lat, lon)[0]
                    a2 = sat_azel(tr_, p["los"], lat, lon)[0]
                    rs = "%s→%s" % (compass(a1), compass(a2))
                nowp = p["aos"] <= now < p["los"]
                when = "PASSING NOW" if nowp else "in " + hm(p["aos"] - now)
                mark = "► " if i == sel else "  "
                if sat_armed_for(p, armed):
                    mark = "►●" if i == sel else " ●"
                txt = mark + "%-11s %-13s %-5s %-6s %-11s %s" % (short(p["sat"])[:11], time.strftime("%a %I:%M %p", time.localtime(p["aos"])),
                                                                 "%d°" % p["el"], "%d:%02d" % divmod(int(p["los"] - p["aos"]), 60), rs, when)
                if sat_rec_for(p["sat"]):
                    txt = txt.rstrip() + "   ◆"
                lines.append((txt[: lw - 4], 1 if (i == sel or nowp) else 0 if p["el"] >= 40 else 3))
            if not passes:
                lines.append((self.watch.sat_msg or "No passes in the next 24 hours. Press S to pick satellites or M to lower the minimum height.", 3))
            self.box(top, 2, lw, "PASSES  ·  next 24 hours  ·  ◆ = can be recorded", lines[:lh], self.cp(12) | curses.A_BOLD, height=lh)
            # ----- details of the selected pass
            dy = top + lh + 2
            det = []
            p = passes[sel] if passes else None
            sat = by.get(p["sat"]) if p else None
            if p and sat and lat is not None:
                q, ql = pass_quality(p["el"])
                a1 = sat_azel(sat, p["aos"], lat, lon)[0]
                a2 = sat_azel(sat, p["los"], lat, lon)[0]
                det.append(("%s   %s, %d°   %s" % (short(p["sat"]), time.strftime("%I:%M %p", time.localtime(p["aos"])), p["el"], q), ql))
                det.append(("Rises in the %s (%d°), peaks %s, sets in the %s (%d°)" % (compass(a1), a1, time.strftime("%I:%M:%S %p", time.localtime(p["tmax"])), compass(a2), a2), 0))
                az, el, rng = sat_azel(sat, now, lat, lon)
                det.append(("Right now: %d° %s, %s the horizon, %d km away" % (az, compass(az), "%d° above" % el if el >= 0 else "%d° below" % -el, rng), 3))
                rec = sat_rec_for(p["sat"])
                if rec:
                    det.append(("Recordable: press A to arm this pass (%s)%s" % (rec["what"], "   ARMED ●" if sat_armed_for(p, armed) else ""), 1 if sat_armed_for(p, armed) else 3))
                for nm, txt in SAT_NOTES:
                    if nm in p["sat"]:
                        for k, piece in enumerate(textwrap.wrap(txt, max(20, lw - 6))[:3]):
                            det.append((piece, 3))
                        break
            elif not passes:
                det.append(("Nothing to show yet.", 3))
            self.box(dy, 2, lw, "THIS PASS", det[:6], self.cp(7) | curses.A_BOLD, height=6)
            # ----- sky plot
            if side and p and sat and lat is not None:
                ph = h - top - 7
                ry = max(3, min(8, (ph - 4) // 2))
                tr = pass_track(sat, p, lat, lon)
                az, el, _ = sat_azel(sat, now, lat, lon)
                pos = (az, el) if p["aos"] <= now < p["los"] else None
                art = sky_plot(ry, tr, pos)
                lines2 = [(l, 1) for l in art] + [("", 0), ("R rise   S set   * highest   @ now", 3), ("North is up. Centre is straight overhead.", 3)]
                self.box(top, w - plot_w - 2, plot_w, "SKY VIEW", lines2, self.cp(7) | curses.A_BOLD, height=min(len(lines2), ph))
            if note and now - getattr(self, "_sat_note_t", 0) < 6:
                self.put(h - 3, max(1, (w - len(note)) // 2), note[: w - 2], self.cp(9) | curses.A_BOLD)
            self.screen_footer("[↑↓] pick  [A] arm  [G] pictures  [R] recording setup  [S] satellites  [M] min height  [U] update")
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if ch in (27, ord("q"), ord("Q"), ord("x"), ord("X"), 9, curses.KEY_RESIZE):
                if self.screen_nav(ch):
                    break
                continue
            if ch == curses.KEY_UP and passes:
                sel = (sel - 1) % len(passes)
            elif ch == curses.KEY_DOWN and passes:
                sel = (sel + 1) % len(passes)
            elif ch in (ord("u"), ord("U")):
                note, self._sat_note_t = "Updating orbit data...", time.time()
                threading.Thread(target=lambda: (self.watch.update_tle(True), self.watch.update_passes()), daemon=True).start()
            elif ch in (ord("m"), ord("M")):
                v = self._prompt("MINIMUM HEIGHT IN DEGREES  (5 to 60)", str(settings().get("min_el", 10)), 2, allowed="0123456789")
                self.repaint = True
                if v and v.isdigit():
                    save_settings(min_el=min(60, max(5, int(v))))
                    self.watch.update_passes()
                    sel = 0
            elif ch in (ord("a"), ord("A")) and passes:
                p = passes[sel]
                if not sat_rec_for(p["sat"]):
                    note, self._sat_note_t = "%s can't be recorded here (use your radio). Pick a METEOR pass marked ◆ and press A." % short(p["sat"]), time.time()
                else:
                    lst = sat_arm_load()
                    hit = sat_armed_for(p, lst)
                    if hit:
                        lst = [a for a in lst if a is not hit]
                        note = "Disarmed"
                    else:
                        lst.append(dict(key=sat_key(p), sat=p["sat"], aos=p["aos"], los=p["los"], el=p["el"]))
                        note = "Armed. It starts a minute before the pass. Leave this tab open."
                    self._sat_note_t = time.time()
                    sat_arm_save(lst)
            elif ch in (ord("g"), ord("G")):
                self.sat_gallery()
            elif ch in (ord("r"), ord("R")):
                self.sat_setup()
            elif ch in (ord("s"), ord("S")):
                self.sat_pick()
                self.watch.update_passes()
                sel = 0
        self.repaint = True

    def sat_tick(self):
        awake_hold()
        """Starts and stops recordings. Called a couple of times a second while this screen is open."""
        now = time.time()
        run = getattr(self, "sat_run", None)
        if run:
            p = run["proc"]
            if p.poll() is None and now < run["kill"]:
                return
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(5)
                except Exception:
                    p.kill()
            try:
                run["log"].close()
            except Exception:
                pass
            pngs = glob.glob(run["dir"] + "/**/*.png", recursive=True)
            try:
                json.dump(dict(sat=run["sat"], aos=run["aos"], los=run["los"], el=run["el"], rc=p.returncode, images=len(pngs)),
                          open(run["dir"] + "/gobag.json", "w"))
            except OSError:
                pass
            self.sat_status = ("Recorded %s: %d picture%s" % (short(run["sat"]), len(pngs), "" if len(pngs) == 1 else "s")) if pngs else \
                              ("%s: SatDump made no pictures (see %s/satdump.log)" % (short(run["sat"]), run["dir"]))
            self.sat_status_t = now
            self.sat_run = None
            return
        armed = sat_arm_load()
        if settings().get("sat_auto"):
            for p in self.watch.passes:
                if sat_rec_for(p["sat"]) and p["el"] >= SAT_AUTO_EL and not sat_armed_for(p, armed) and p["los"] > now:
                    armed.append(dict(key=sat_key(p), sat=p["sat"], aos=p["aos"], los=p["los"], el=p["el"]))
            armed.sort(key=lambda a: a["aos"])
        keep = []
        for a in armed:
            if a["los"] <= now:
                continue                                              # that pass is over
            if a["aos"] - 60 <= now and not getattr(self, "sat_run", None):
                err = self.sat_start(a)
                if err:
                    self.sat_status, self.sat_status_t = err, now
                    continue
                continue                                              # started: no longer waiting
            keep.append(a)
        sat_arm_save(keep)

    def sat_start(self, a):
        """Start SatDump for one armed pass. Returns an error message, or None when it started."""
        rec = sat_rec_for(a["sat"])
        if not rec:
            return "%s can't be recorded here" % short(a["sat"])
        exe = shutil.which("satdump")
        if not exe:
            return "SatDump isn't installed (sudo apt install satdump), so %s was skipped" % short(a["sat"])
        busy = list(self.watch.sdr) if getattr(self.watch, "sdr", None) else []
        if busy:
            return "The SDR is busy (%s), so %s was skipped" % (", ".join(busy), short(a["sat"]))
        st = settings()
        out = "%s/%s-%s" % (SAT_IMG, time.strftime("%Y%m%d-%H%M%S", time.localtime(a["aos"])), re.sub(r"[^A-Za-z0-9]+", "", short(a["sat"])))
        os.makedirs(out, exist_ok=True)
        secs = int(a["los"] - time.time()) + 90
        cmd = [exe, "live", rec["pipe"], out, "--source", "rtlsdr", "--samplerate", "1.024e6",
               "--frequency", "%se6" % st.get("sat_freq", rec["freq"]), "--gain", str(st.get("sat_gain", 40)), "--timeout", str(max(60, secs))]
        try:
            lg = open(out + "/satdump.log", "w")
            lg.write(" ".join(cmd) + "\n")
            lg.flush()
            pr = subprocess.Popen(cmd, stdout=lg, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        except OSError as ex:
            return "Couldn't start SatDump: %s" % str(ex)[:50]
        self.sat_run = dict(proc=pr, log=lg, dir=out, sat=a["sat"], aos=a["aos"], los=a["los"], el=a["el"], kill=time.time() + secs + 60, t0=time.time())
        return None

    def sat_setup(self):
        while True:
            st = settings()
            opts = ["Gain:  %s dB" % st.get("sat_gain", 40),
                    "Frequency:  %s MHz  (Meteor LRPT)" % st.get("sat_freq", 137.9),
                    "Record good passes automatically:  %s  (%d° and higher)" % ("ON" if st.get("sat_auto") else "off", SAT_AUTO_EL),
                    "Done"]
            i = self._menu("SATELLITE RECORDING SETUP", opts, note="Gain 40 and 137.9 MHz suit most RTL-SDRs on Meteor. Leave this tab open for it to record.")
            self.repaint = True
            if i is None or i == 3:
                return
            if i == 0:
                v = self._prompt("RTL-SDR GAIN IN dB  (0 to 50)", str(st.get("sat_gain", 40)), 4, allowed="0123456789.")
                self.repaint = True
                try:
                    if v:
                        save_settings(sat_gain=min(50.0, max(0.0, float(v))))
                except ValueError:
                    pass
            elif i == 1:
                v = self._prompt("MEGAHERTZ  (137.1 to 137.9)", str(st.get("sat_freq", 137.9)), 7, allowed="0123456789.")
                self.repaint = True
                try:
                    if v and 136 <= float(v) <= 138:
                        save_settings(sat_freq=float(v))
                except ValueError:
                    pass
            else:
                save_settings(sat_auto=not st.get("sat_auto"))

    def sat_gallery(self):
        scr = self.scr
        scr.timeout(500)
        sel = 0
        while True:
            caps = sat_captures()
            sel = max(0, min(sel, len(caps) - 1))
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " SATELLITE PICTURES "
            self.put(2, (w - len(t)) // 2, t, self.cp(13) | curses.A_BOLD)
            rows = []
            for i, c in enumerate(caps[: h - 9]):
                m = c["meta"]
                when = time.strftime("%a %b %d  %I:%M %p", time.localtime(m["aos"])) if m.get("aos") else os.path.basename(c["dir"])
                rows.append(("%s%-14s %-20s %s" % ("► " if i == sel else "  ", short(m.get("sat", "?")), when,
                                                   "%d picture%s" % (len(c["pngs"]), "" if len(c["pngs"]) == 1 else "s") if c["pngs"] else "no pictures"),
                             1 if i == sel else 0 if c["pngs"] else 3))
            if not caps:
                rows = [("Nothing recorded yet. Arm a pass with A on the pass list.", 3)]
            self.box(4, 2, w - 4, "WHAT YOU CAUGHT  ·  newest first", rows, self.cp(12) | curses.A_BOLD, height=max(3, min(len(rows), h - 9)))
            self.put(h - 4, 3, "Pictures are in %s" % SAT_IMG, self.cp(10))
            self.screen_footer("[↑↓] pick  [Enter] view  [D] delete")
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if ch in (27, ord("q"), ord("Q"), ord("x"), ord("X"), 9, curses.KEY_RESIZE):
                if self.screen_nav(ch):
                    break
                if ch in (27, ord("q"), ord("Q")):
                    break
                continue
            if ch == curses.KEY_UP and caps:
                sel = (sel - 1) % len(caps)
            elif ch == curses.KEY_DOWN and caps:
                sel = (sel + 1) % len(caps)
            elif ch in (10, 13, curses.KEY_ENTER) and caps:
                if caps[sel]["pngs"]:
                    self.sat_viewer(caps[sel])
                else:
                    self.watch.tle_note = "No pictures in that recording. Open satdump.log in the folder to see why."
            elif ch in (ord("d"), ord("D")) and caps:
                i = self._menu("DELETE THIS RECORDING?", ["No, keep it", "Yes, delete the folder and its pictures"], note=os.path.basename(caps[sel]["dir"]))
                self.repaint = True
                if i == 1:
                    shutil.rmtree(caps[sel]["dir"], ignore_errors=True)
        self.repaint = True

    def sat_viewer(self, cap):
        scr = self.scr
        scr.timeout(500)
        pngs = cap["pngs"]
        i = 0
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            path = pngs[i]
            nm = os.path.relpath(path, cap["dir"])
            t = " %s  ·  %d of %d " % (short(cap["meta"].get("sat", "")), i + 1, len(pngs))
            self.put(2, (w - len(t)) // 2, t, self.cp(13) | curses.A_BOLD)
            self.put(3, 3, nm[: w - 6], self.cp(11))
            GFX_RATIO["pic"] = png_ratio(path)
            GFX.pic_path = path
            sz = GFX.size("pic", w - 6, h - 8)
            if sz:
                GFX.queue("pic", 5, max(2, (w - sz[0]) // 2), sz[0], sz[1])
            else:
                self.put(6, 4, "Pictures show inside the Kitty terminal. The files are here:", self.cp(10))
                self.put(7, 4, path[: w - 8], self.cp(11))
            self.screen_footer("[←→] next picture")
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if ch in (27, ord("q"), ord("Q"), ord("x"), ord("X"), 9, curses.KEY_RESIZE):
                if ch == curses.KEY_RESIZE or ch == 9:
                    self.screen_nav(ch)
                    continue
                break
            if ch == curses.KEY_RIGHT:
                i = (i + 1) % len(pngs)
            elif ch == curses.KEY_LEFT:
                i = (i - 1) % len(pngs)
        self.repaint = True

    def sat_pick(self):
        names = sat_choices()
        if not names:
            self.watch.tle_note = "No orbit data yet. Press U to download it first."
            return
        want = [l.strip().upper() for l in read_lines(SATS) if l.strip() and not l.startswith("#")] or list(DEFAULT_SATS)
        sel = 0
        while True:
            opts = ["Done"] + ["[%s] %s" % ("x" if n in want else " ", n) for n in names]
            i = self._menu("SATELLITES TO TRACK", opts, sel=sel, note="Enter ticks or unticks a satellite. Pick Done when finished.")
            self.repaint = True
            if i is None or i == 0:
                break
            sel = i
            n = names[i - 1]
            want = [x for x in want if x != n] if n in want else want + [n]
        want = [n for n in want if n]
        try:
            os.makedirs(GB, exist_ok=True)
            open(SATS, "w").write("# satellites Go Bag Command tracks, one per line (names as in tle.txt)\n" + "\n".join(want) + "\n")
        except OSError:
            pass


US_CALL_RX = re.compile(r"^[AKNW][A-Z]?[0-9][A-Z]{1,3}$")
NOAA_CHANNELS = [(162.400, "WX2"), (162.425, "WX4"), (162.450, "WX5"), (162.475, "WX3"), (162.500, "WX6"), (162.525, "WX7"), (162.550, "WX1")]


def reset_password_cli():
    """gobag.py --reset-password : for when the password is forgotten. Needs a terminal on this laptop."""
    import getpass
    print("Go Bag Command - make a new login (this replaces the old one).")
    u = input("New username: ").strip()
    if not re.match(r"^[A-Za-z0-9_.-]{3,20}$", u):
        print("Use 3 to 20 letters, numbers, . _ or -")
        return 1
    p1, p2 = getpass.getpass("New password: "), getpass.getpass("Again: ")
    if p1 != p2 or len(p1) < 6:
        print("The two passwords must match and be at least 6 characters.")
        return 1
    save_settings(lock_accounts={u.lower(): lock_hash_new(p1)}, lock_user=u.upper())
    print("Done. Log in as %s with the new password." % u)
    return 0


BACKUP_RESTORE_HELP = """HOW TO GET YOUR FILES BACK FROM A BACKUP

A backup is one file named gobag-backup-DATE.tar.gz. It holds your settings, logbook, Winlink and
packet setup, and your Go Bag Command files. Big map and library files are left out on purpose.

TO PUT EVERYTHING BACK (for example on a new laptop, after installing Go Bag Command):
  1. Copy the newest backup file onto the laptop (or plug in the USB stick).
  2. Open a terminal and run, with the real file name:
       tar -xzf /path/to/gobag-backup-20260101-0230.tar.gz -C ~
  3. Restart Go Bag Command.

TO LOOK INSIDE FIRST:     tar -tzf /path/to/gobag-backup-....tar.gz | less
TO GET ONE FILE BACK:     tar -xzf /path/to/gobag-backup-....tar.gz -C ~ gobag/logbook.db   (use the name shown by the line above)

KEEP ONE COPY OFF THE LAPTOP. A backup on the same disk will not help if the laptop is lost. Choose a USB stick
or another drive as the backup folder, or copy the newest file somewhere else now and then.
"""


class BackupScreens:
    def backupcfg_screen(self):
        scr = self.scr
        sel, note = 0, ""
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            t = " BACKUP SETUP "
            self.put(1, max(1, (w - len(t)) // 2), t, self.cp(13) | curses.A_BOLD)
            st = settings()
            when = st.get("backup_when", "daily")
            wl = dict(BACKUP_WHEN)[when] if when in dict(BACKUP_WHEN) else when
            if when in ("daily", "weekly"):
                wl += " at %s" % st.get("backup_time", "02:30")
            dest, where = backup_target()
            rows = [("Save backups in", st.get("backup_dir") or "automatic (a USB stick if one is plugged in, otherwise ~/Backups)"),
                    ("When to back up", wl),
                    ("Time of day", st.get("backup_time", "02:30") + ("" if when in ("daily", "weekly") else "   (only used for daily and weekly)")),
                    ("Keep the newest", "%d backups" % int(st.get("backup_keep", 14)))]
            for i, (a, b) in enumerate(rows):
                on = i == sel
                self.put(4 + i * 2, 4, (" ► " if on else "   ") + a.ljust(18), self.cp(13) | curses.A_BOLD if on else self.cp(11))
                self.put(4 + i * 2, 26, b[: w - 30], self.cp(9) | curses.A_BOLD if on else self.cp(11))
            lb = st.get("last_backup") or {}
            y = 4 + len(rows) * 2 + 1
            self.put(y, 4, "Right now it saves to: %s" % where, self.cp(11))
            self.put(y + 1, 4, ("Last backup: %s  (%.1f MB)  %s" % (ago(time.time() - lb["t"]), lb.get("mb", 0), lb.get("path", "").replace(HOME, "~"))) if lb else "No backup has been made yet.", self.cp(11))
            self.put(y + 3, 4, "Tip: use a USB stick or another drive. A backup on the same disk won't help if the laptop is lost."[: w - 8], self.cp(10))
            if note:
                self.put(h - 4, 4, note[: w - 8], self.cp(17) | curses.A_BOLD)
            self.screen_footer("[↑↓] pick  [Enter] change  [B] back up now  [R] how to restore")
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            note = ""
            if ch == curses.KEY_UP:
                sel = (sel - 1) % len(rows)
            elif ch == curses.KEY_DOWN:
                sel = (sel + 1) % len(rows)
            elif ch in (ord("r"), ord("R")):
                self._view_text("RESTORE FROM A BACKUP", BACKUP_RESTORE_HELP)
            elif ch in (ord("b"), ord("B")):
                self._say_box(["Backing up... (the first one can take a minute)"])
                try:
                    note = do_backup()
                except Exception as ex:
                    note = "Backup failed: %s" % ex
            elif ch in (10, 13, curses.KEY_ENTER):
                if sel == 0:
                    a = self._ask("Folder for backups (leave empty for automatic)", st.get("backup_dir", ""), 100)
                    if a is not None:
                        if a.strip():
                            d = os.path.expanduser(a.strip())
                            try:
                                os.makedirs(d, exist_ok=True)
                                if not os.access(d, os.W_OK):
                                    raise OSError(13, "not writable")
                            except OSError as ex:
                                note = "Couldn't use that folder: %s" % (ex.strerror or ex)
                                continue
                        save_settings(backup_dir=a.strip())
                        note = "Backups will be saved in " + (a.strip() or "the automatic place")
                elif sel == 1:
                    keys = [k for k, _ in BACKUP_WHEN]
                    i = self._menu("WHEN SHOULD IT BACK UP?", [n for _, n in BACKUP_WHEN], keys.index(when) if when in keys else 0,
                                   "You can always press B on this screen, or use Backup Now on the menu.")
                    if i is not None:
                        save_settings(backup_when=keys[i], autobackup=keys[i] != "off")
                        backup_apply_schedule()
                elif sel == 2:
                    a = self._prompt("TIME OF DAY (24 hour, like 02:30)", st.get("backup_time", "02:30"), 5, "0123456789:", False)
                    if a and re.match(r"^([01]?\d|2[0-3]):[0-5]\d$", a):
                        hh, mm = a.split(":")
                        save_settings(backup_time="%02d:%s" % (int(hh), mm))
                        backup_apply_schedule()
                    elif a:
                        note = "That isn't a time. Use hours:minutes, like 02:30 or 18:45."
                elif sel == 3:
                    n = self._ask_int("How many backups to keep (1 to 60)", st.get("backup_keep", 14), 1, 60)
                    if n:
                        save_settings(backup_keep=n)
            elif self.screen_nav(ch):
                return


# ---------- Radio Setup: Direwolf configs (APRS and Packet) and a Wi-Fi hotspot ----------
def audio_cards(text=None):
    """Sound cards that can record, from `arecord -l` -> [(card id, description, looks like a Digirig / USB radio interface)]."""
    if text is None:
        r = quiet(["arecord", "-l"], timeout=6)
        text = (r.stdout if r else "") or ""
    out, seen = [], set()
    for l in text.splitlines():
        m = re.match(r"^card (\d+): (\S+) \[(.*?)\], device (\d+): (.*)$", l)
        if m and m.group(2) not in seen:
            seen.add(m.group(2))
            desc = m.group(3).strip()
            usb = bool(re.search(r"usb|c-media|cm1\d\d|digirig|aioc|signalink", desc + " " + m.group(5), re.I))
            out.append((m.group(2), desc, usb))
    return out


def serial_ports():
    """Serial ports a radio cable shows up as. The by-id names stay the same when you unplug and replug."""
    ids = sorted(glob.glob("/dev/serial/by-id/*"))
    return ids or sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))


_RS_CACHE = [0.0, True]


def radio_nag_visible():
    return radio_setup_needed() and not settings().get("radio_nag_off")


def radio_setup_needed():
    """Public build only: True until Radio Setup has written a Direwolf config (APRS or Packet). Checked at most every 3 seconds."""
    if not PUBLIC:
        return False
    now = time.time()
    if now - _RS_CACHE[0] > 3:
        _RS_CACHE[0] = now
        _RS_CACHE[1] = not any(os.path.exists(HOME + "/" + f) for f in ("direwolf-aprs.conf", "direwolf-packet.conf"))
    return _RS_CACHE[1]


def direwolf_conf(kind, call, ssid, card, ptt):
    """The text of ~/direwolf-aprs.conf or ~/direwolf-packet.conf. ptt = (method, port) with method RTS / DTR / NONE."""
    mode = "APRS" if kind == "aprs" else "packet"
    L = ["# Made by Go Bag Command (SYSTEM > Radio Setup) on %s for %s mode. You can edit it." % (time.strftime("%Y-%m-%d"), mode),
         "# Run only ONE Direwolf at a time on this sound card (APRS Mode or Packet Mode, not both).", "",
         "ADEVICE plughw:CARD=%s,DEV=0" % card, "ACHANNELS 1", "CHANNEL 0", "MYCALL %s-%d" % (call, ssid), "MODEM 1200", ""]
    if ptt[0] in ("RTS", "DTR") and ptt[1]:
        L += ["PTT %s %s" % (ptt[1], ptt[0]), ""]
    else:
        L += ["# No PTT line set. A radio with VOX will key itself; otherwise add a  PTT  line here.", ""]
    L += ["# Go Bag Command connects to these:", "AGWPORT 8000", "KISSPORT 8001", ""]
    if kind == "aprs":
        L += ["# Beaconing is OFF. Direwolf never transmits your position until YOU add a beacon line. Example (remove the #):",
              "# PBEACON delay=1 every=30 symbol=\"/>\" overlay= lat=00^00.00N long=000^00.00W comment=\"Go Bag Command\"",
              "# To send what you hear to the internet (an iGate), you need an APRS-IS passcode for your call sign:",
              "# IGSERVER noam.aprs2.net", "# IGLOGIN %s-%d YOUR-PASSCODE" % (call, ssid), "# IGTXVIA 0", ""]
    return "\n".join(L) + "\n"


def write_conf(path, text):
    """Write a config; the first time over an existing one, keep it as path.gobag-backup."""
    if os.path.exists(path) and not os.path.exists(path + ".gobag-backup"):
        shutil.copyfile(path, path + ".gobag-backup")
    with open(path, "w") as f:
        f.write(text)


WINLINK_HELP = """WINLINK (PAT) - FIRST-TIME SETUP

Winlink is email over radio. You need a free Winlink account and password (winlink.org).
Pat keeps its settings in one file, made the first time you run:

  1. Open a terminal (MENU: LOGS & TOOLS > Terminal) and type:   pat configure
     It opens your settings in an editor. Fill in:
       mycall               your call sign
       secure_login_password   your Winlink password
       locator              your 6-character grid square
  2. Save and close the editor.
  3. Then open Winlink Mail on the main menu (RADIO section).

Over the internet (telnet) it works as soon as that is done.
Over the radio (packet) it needs Direwolf running: use RADIO SETUP first, then start Packet Mode.
"""


class RadioSetupScreens:
    def _rs_audio_ptt(self):
        """Pick the sound card and the PTT line. -> (card, (method, port)) or None."""
        cards = audio_cards()
        if not cards:
            self._view_text("NO SOUND CARD FOUND", "No USB sound card was found.\n\nPlug in your Digirig or radio interface, wait a few seconds, then try again.\n"
                            "If it is plugged in, the audio tools may be missing. In a terminal:  sudo apt install alsa-utils")
            return None
        i = self._menu("WHICH SOUND CARD IS YOUR RADIO INTERFACE?", ["%s%s" % (d, "   <- looks like a radio interface" if u else "") for _, d, u in cards],
                       next((k for k, c in enumerate(cards) if c[2]), 0), "A Digirig shows up as a USB audio device.")
        if i is None:
            return None
        card = cards[i][0]
        j = self._menu("HOW DOES THE RADIO KEY UP (PTT)?",
                       ["Serial port, RTS line  (Digirig and most USB cables)", "Serial port, DTR line", "None / VOX (the radio keys itself, or listen only)"], 0,
                       "Not sure? Pick the first. A Digirig uses RTS.")
        if j is None:
            return None
        if j == 2:
            return card, ("NONE", "")
        ports = serial_ports()
        if not ports:
            self._view_text("NO SERIAL PORT FOUND", "The radio interface's serial port isn't there. Plug it in and try again.\n\n"
                            "(Your account must also be in the dialout group: the installer does this, then log out and back in once.)")
            return None
        k = self._menu("WHICH SERIAL PORT?", [p.replace("/dev/serial/by-id/", "") for p in ports], 0, "Pick the Digirig / cable. Unsure? Unplug it and see which one goes.")
        if k is None:
            return None
        return card, (("RTS", "DTR")[j], ports[k])

    def _rs_direwolf(self):
        call = (fd_settings().get("call") or "").upper()
        if not call or call == DEFAULT_CALL:
            c = self._prompt("YOUR CALL SIGN", "", 10, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/")
            if not c:
                return
            call = c
            save_settings(fd=dict(settings().get("fd") or {}, call=call))
        pick = self._rs_audio_ptt()
        if not pick:
            return
        card, ptt = pick
        a = self._ask("SSID for APRS (0-15; 9 = mobile, 7 = handheld)", "9", 2)
        p = self._ask("SSID for Packet (0-15)", "7", 2)
        try:
            sa, sp_ = max(0, min(15, int(a))), max(0, min(15, int(p)))
        except (TypeError, ValueError):
            return
        done = []
        for kind, ss in (("aprs", sa), ("packet", sp_)):
            path = HOME + "/direwolf-%s.conf" % kind
            if os.path.exists(path):
                ok = self._ask("%s already exists. Replace it? Type YES (the old one is kept as .gobag-backup)" % os.path.basename(path), "", 5)
                if not ok or ok.upper() != "YES":
                    done.append("kept your existing %s" % os.path.basename(path))
                    continue
            try:
                write_conf(path, direwolf_conf(kind, call, ss, card, ptt))
                done.append("wrote ~/%s" % os.path.basename(path))
            except OSError as ex:
                done.append("couldn't write %s: %s" % (os.path.basename(path), ex.strerror or ex))
        self._view_text("RADIO INTERFACE SET UP", "\n".join(done + ["",
            "Call sign %s   sound card %s   PTT %s" % (call, card, ("%s on %s" % (ptt[0], ptt[1].replace("/dev/serial/by-id/", "")[:40])) if ptt[1] else "none"), "",
            "NEXT: open RADIO > APRS Mode (or Packet Mode).", "If nothing is heard, set the radio's volume to about 1/3 and run  alsamixer  to lower the capture level.",
            "Beaconing and iGate are OFF in the file. Edit it to turn them on:  ~/direwolf-aprs.conf"]))

    def _rs_hotspot(self):
        if not NMCLI:
            self._view_text("HOTSPOT", "Hotspots need NetworkManager (nmcli), which wasn't found on this system.")
            return
        r = quiet([NMCLI, "-t", "-f", "DEVICE,TYPE", "device"], timeout=6)
        devs = [l.split(":")[0] for l in (r.stdout.splitlines() if r else []) if l.endswith(":wifi")]
        if not devs:
            self._view_text("HOTSPOT", "No Wi-Fi adapter was found on this laptop.")
            return
        old = hotspot_conn()
        call = (fd_settings().get("call") or "").upper()
        ssid = self._prompt("NAME OF YOUR HOTSPOT (what phones will see)", ("GoBag-" + call) if call and call != DEFAULT_CALL else "GoBag", 30, None, False)
        if not ssid:
            return
        while True:
            p1 = self._prompt("HOTSPOT PASSWORD (8 or more characters; you choose it)", "", 40, None, False, True)
            if p1 is None:
                return
            if len(p1) < 8:
                self._view_text("PASSWORD", "Wi-Fi passwords need 8 or more characters.")
                continue
            p2 = self._prompt("TYPE THE PASSWORD AGAIN", "", 40, None, False, True)
            if p2 is None:
                return
            if p1 == p2:
                break
            self._view_text("PASSWORD", "The two didn't match. Try again.")
        name = old or "Go Bag Hotspot"
        if old:
            ok, err = nm_run(["connection", "modify", name, "802-11-wireless.ssid", ssid, "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", p1])
        else:
            ok, err = nm_run(["connection", "add", "type", "wifi", "ifname", devs[0], "con-name", name, "autoconnect", "no", "ssid", ssid,
                              "802-11-wireless.mode", "ap", "802-11-wireless.band", "bg", "ipv4.method", "shared",
                              "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", p1])
        if ok:
            self._view_text("HOTSPOT READY", "Your hotspot \"%s\" is saved.\n\nTurn it on from the main menu: NETWORK > Hotspot.\n"
                            "While it is on, the laptop's own Wi-Fi connection is off (one Wi-Fi adapter can't do both).\n"
                            "Phones join it with the password you just chose." % ssid)
            self._nm_info_clear()
        else:
            self._view_text("HOTSPOT", "Couldn't save the hotspot: %s" % (err or "unknown error")[:200])

    def _nm_info_clear(self):
        try:
            _nm_info.clear()
        except Exception:
            pass

    def _rs_status(self):
        L = []
        for kind in ("aprs", "packet"):
            p = HOME + "/direwolf-%s.conf" % kind
            if os.path.exists(p):
                t = open(p).read()
                f = lambda rx: (re.search(rx, t, re.M) or [None, "-"])[1] if re.search(rx, t, re.M) else "-"
                L.append("%-7s MYCALL %s   sound %s   PTT %s" % (kind.upper(), f(r"^MYCALL\s+(\S+)"), f(r"^ADEVICE\s+(\S+)"), f(r"^PTT\s+(.+)$")))
            else:
                L.append("%-7s not set up yet" % kind.upper())
        L += ["", "Sound cards that can record:"] + ["  %s  (%s)" % (c, d) for c, d, _ in audio_cards()] if audio_cards() else ["", "No sound cards found."]
        sp = serial_ports()
        L += ["", "Serial ports:"] + (["  " + x.replace("/dev/serial/by-id/", "") for x in sp] if sp else ["  none"])
        h = hotspot_conn()
        L += ["", "Hotspot: %s" % (h if h else "not set up yet")]
        self._view_text("RADIO SETUP - WHAT IS SET UP", "\n".join(L))

    def radiosetup_screen(self):
        while True:
            i = self._menu("RADIO SETUP", ["Radio interface for APRS and Packet (Direwolf)", "Wi-Fi hotspot", "Winlink (Pat) first-time setup",
                                           "Show what is set up now"], 0, "Do these once. Run them again any time to change something.")
            if i is None:
                return
            [self._rs_direwolf, self._rs_hotspot, lambda: self._view_text("WINLINK (PAT) SETUP", WINLINK_HELP), self._rs_status][i]()


class SetupScreens:
    """The setup wizard: runs by itself the first time, and any time from SYSTEM > Setup Wizard."""

    def _say(self, title, lines):
        self._view_text(title, "\n".join(lines), "[Enter] OK")

    def _setup_call(self, st):
        fd = st.get("fd") or {}
        cur = fd.get("call") or ""
        cur = "" if cur == DEFAULT_CALL and PUBLIC else cur
        while True:
            c = self._prompt("YOUR CALL SIGN (like W1ABC)", cur, 10, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/")
            if c is None:
                return None
            if US_CALL_RX.match(c):
                break
            a = self._ask("That doesn't look like a US call sign. Use it anyway? Type YES", "", 5)
            if a and a.upper() == "YES" and c:
                break
            cur = c
        i = self._menu("YOUR LICENSE CLASS", [n for _, n in LICENSES], max(0, [k for k, _ in LICENSES].index(st.get("license") or "technician")),
                       "This decides what Can I Transmit Here? shows. Pick what is on your license.")
        if i is None:
            return None
        nm = self._prompt("YOUR NAME (used on contest and Field Day entries, optional)", fd.get("name", OWNER_NAME), 40, None, False)
        save_settings(license=LICENSES[i][0], fd=dict(fd, call=c, name=nm or ""))
        return c

    def _setup_home(self, st):
        while True:
            q = self._prompt("WHERE ARE YOU? Town and state, ZIP, address, lat,lon or grid square (blank = skip)", "", 60, None, False)
            if not q:
                self._say("HOME LOCATION", ["Skipped. The maps use your GPS when it has a fix.",
                                            "Set it any time: SYSTEM > Setup Wizard > Home location."])
                return
            self._say_box(["Looking that up..."])
            try:
                lat, lon, name = geocode(q)
            except Exception as ex:
                i = self._menu("COULDN'T FIND IT", ["Try again", "Skip for now"], 0, str(ex)[:70])
                if i == 0:
                    continue
                return
            i = self._menu("IS THIS RIGHT?", ["Yes: %s  (%.4f, %.4f)" % (name[:40], lat, lon), "No, type it again", "Skip for now"], 0)
            if i == 0:
                save_settings(home=[round(lat, 5), round(lon, 5)], home_name=name)
                return
            if i != 1:
                return

    def _setup_weather(self, st):
        cur = st.get("wx_freq")
        opts = ["%.3f MHz   (%s)" % (f, n) for f, n in NOAA_CHANNELS] + ["I don't know yet (use 162.550)"]
        sel = next((i for i, (f, _) in enumerate(NOAA_CHANNELS) if cur and abs(f - float(cur)) < 0.001), len(opts) - 1)
        i = self._menu("NOAA WEATHER RADIO CHANNEL", opts, sel,
                       "Weather alerts listen here. Your station's channel is listed at weather.gov/nwr")
        if i is not None:
            save_settings(wx_freq=NOAA_CHANNELS[i][0] if i < len(NOAA_CHANNELS) else 162.550)

    def _setup_account(self, st, call):
        have = lock_has_accounts()
        if have:
            u = (st.get("lock_user") or "").strip()
            pw = self._prompt("CURRENT PASSWORD for %s (Esc to leave it alone)" % (u or "this login"), "", 40, None, False, True)
            if pw is None:
                return
            if not lock_ok(u, pw):
                self._say("PASSWORD", ["That isn't the current password, so nothing was changed.",
                                       "Forgot it? Quit and run:  python3 ~/gobag/gobag.py --reset-password"])
                return
        i = self._menu("LOCK THIS LAPTOP WITH A LOGIN?", ["Yes - make a username and password (recommended)",
                                                         "No - don't lock it"], 0,
                       "The lock keeps people out of the screen when you walk away.")
        if i is None:
            return
        if i == 1:
            save_settings(lock_accounts={}, lock_user="")
            self._say("LOGIN", ["No lock. Turn it on later in SYSTEM > Setup Wizard."])
            return
        while True:
            u = self._prompt("USERNAME (3-20 letters or numbers)", (call or "").lower(), 20, None, False)
            if u is None:
                return
            if re.match(r"^[A-Za-z0-9_.-]{3,20}$", u):
                break
        while True:
            p1 = self._prompt("PASSWORD (6 or more characters)", "", 40, None, False, True)
            if p1 is None:
                return
            if len(p1) < 6:
                self._say("PASSWORD", ["Too short. Use 6 or more characters."])
                continue
            p2 = self._prompt("TYPE THE PASSWORD AGAIN", "", 40, None, False, True)
            if p2 is None:
                return
            if p1 == p2:
                break
            self._say("PASSWORD", ["The two didn't match. Try again."])
        save_settings(lock_accounts={u.lower(): lock_hash_new(p1)}, lock_user=u.upper())
        try:
            lock_setup_tmux()
        except Exception:
            pass
        self._say("LOGIN MADE", ["Username: %s" % u, "",
                                 "If you ever forget the password, open a terminal and run:",
                                 "    python3 ~/gobag/gobag.py --reset-password", "",
                                 "It makes a new login. It cannot be done from the lock screen."])

    def setup_wizard(self, first=False):
        st = settings()
        if first:
            self._view_text("WELCOME TO GO BAG COMMAND", "\n".join([
                "Go Bag Command is a keyboard-driven home screen for a ham radio go-bag laptop.", "",
                "GOOD TO KNOW BEFORE YOU START",
                "  - Many features need extra hardware:",
                "      An SDR receiver (such as an RTL-SDR) for aircraft radar, weather alerts, the SDR receiver,",
                "      satellite passes and the packet monitor.",
                "      A GPS receiver for your live position on the maps, time and satellite predictions.",
                "      A radio and an interface (such as a Digirig) for APRS, packet, Winlink, FT8 and CW.",
                "  - Without them the rest still works: logbook, Can I Transmit Here?, repeaters, trip planner,",
                "    power calculator, digital modes info, Q codes and the instructions.",
                "  - You can set your position by hand if you have no GPS (the next steps ask).", "",
                "Press Enter to go on."]), "[Enter] continue")
            i = self._menu("WELCOME TO GO BAG COMMAND", ["Set up now (about 2 minutes)", "Skip for now (it asks again next time)"], 0,
                           "Your call sign, license, location and a login.")
            if i != 0:
                return False
            steps = ["call", "home", "wx", "account"]
        else:
            labels = ["Everything, one after another", "Call sign, license and name", "Home location", "Weather radio channel", "Login (username and password)"]
            i = self._menu("SETUP WIZARD - WHAT DO YOU WANT TO CHANGE?", labels, 0)
            if i is None:
                return False
            steps = [["call", "home", "wx", "account"], ["call"], ["home"], ["wx"], ["account"]][i]
        call = (st.get("fd") or {}).get("call") or ""
        for step in steps:
            st = settings()
            if step == "call":
                c = self._setup_call(st)
                if c is None and first:
                    return False
                call = c or call
            elif step == "home":
                self._setup_home(st)
            elif step == "wx":
                self._setup_weather(st)
            elif step == "account":
                self._setup_account(st, call)
        if first:
            save_settings(setup_done=VERSION)
        st = settings()
        fd = st.get("fd") or {}
        self._say("ALL SET", ["Call sign:  %s    License: %s" % (fd.get("call", ""), LIC_NAME.get(st.get("license") or "", "").split(" (")[0]),
                              "Home:       %s" % (st.get("home_name") or "not set (the maps use GPS)"),
                              "Weather:    %.3f MHz" % float(st.get("wx_freq") or 162.55),
                              "Login:      %s" % ("on (%s)" % st.get("lock_user") if lock_has_accounts() else "off"), "",
                              "Next: SYSTEM > Radio Setup connects your radio interface (APRS and Packet) and",
                              "makes your Wi-Fi hotspot. SYSTEM > Instructions explains every screen.",
                              "You can run this wizard again any time: SYSTEM > Setup Wizard."])
        self.repaint = True
        return True


class App(RadioSetupScreens, BackupScreens, SetupScreens, Screens, LogScreens, DocScreens, AprsMsgScreens, WinlinkScreens, ToolScreens, ScanScreens, MapScreens, PacketScreens, RepeaterScreens, TripScreens, PowerRemoteScreens, Ft8Screens, KbScreens, WsprScreens, PacketTermScreens, CwScreens, SatScreens):
    def __init__(self, scr):
        self.scr, self.msg, self.msg_t, self.confirm = scr, "", 0, None
        st = settings()
        self.theme = st["theme"] if st["theme"] in THEMES else "green"
        self.crt = bool(st["crt"])
        self.saver_on = bool(st.get("saver", True))
        self.tabs = tabs_on()
        self.tabscreen = False
        self.repaint, self.last_full, self.last_sync = True, 0, 0
        self.files = desktop_files()
        self.entries = build_entries(self.files)
        self.items = [i for i, e in enumerate(self.entries) if e["t"] == "i"]
        self.sel = self.items[0]
        self.ip, self.ip_t = "", 0
        self.wx = WX()
        self.wxnow = WxNow()
        self.bat_warn = {}
        self.aprs = AprsFeed()
        self.watch = Watcher(self.entries)
        self.watch.start()
        self.last_key = time.time()
        curses.curs_set(0)
        curses.start_color()
        apply_theme(self.theme)
        if self.tabs:
            tmux_theme(self.theme)
        scr.bkgd(" ", curses.color_pair(6))
        scr.timeout(500)

    # ----- helpers
    def say(self, text):
        self.msg, self.msg_t = text, time.time()
        self.repaint = True

    def tog_state(self, tg):
        net = self.watch.net or {}
        return {"adsb": self.watch.adsb, "tak": self.watch.tak, "wx": self.wx.on, "saver": self.saver_on, "crt": self.crt,
                "pat": self.watch.pat, "wifi": bool(net.get("radio")), "hotspot": bool(net.get("ap")),
                "library": self.watch.kiwix, "updcheck": settings().get("upd_auto", True)}.get(tg, False)

    def put(self, y, x, text, attr=0):
        h, w = self.scr.getmaxyx()
        if self.crt and y % 2 == 1 and not attr & curses.A_REVERSE:
            attr = (attr & ~curses.A_BOLD) | curses.A_DIM
        if 0 <= y < h and 0 <= x < w and text:
            try:
                self.scr.addstr(y, x, text[: max(0, w - x - (1 if y == h - 1 else 0))], attr)
            except curses.error:
                pass

    def cp(self, n):
        return curses.color_pair(n)

    def begin_frame(self):
        """Start a frame. Every so often (and after any action) repaint the whole screen from scratch,
        so the display can never drift out of step with what the program thinks is on it."""
        now = time.time()
        if now - self.last_sync > 5:
            self.last_sync = now
            st = settings()
            if st.get("theme") in THEMES and st["theme"] != self.theme:
                self.theme = st["theme"]
                apply_theme(self.theme)
                self.repaint = True
            if bool(st.get("crt")) != self.crt:
                self.crt = bool(st.get("crt"))
                self.repaint = True
        GFX.flush()
        GFX.pending = []
        self.scr.erase()
        if self.repaint or now - self.last_full > 60:
            self.scr.clearok(True)
            GFX.force = True                 # curses repaints everything, so put the pictures back too
            self.repaint, self.last_full = False, now

    def get_ip(self):
        if time.time() - self.ip_t > 10:
            r = quiet(["hostname", "-I"], timeout=2)
            self.ip = (r.stdout.split() or ["no network"])[0] if r else "no network"
            self.ip_t = time.time()
        return self.ip

    def new_count(self, a):
        """Unread APRS messages / Winlink mail, for the menu."""
        if a == "aprsmsg":
            return getattr(getattr(self, "am", None), "unread", 0)
        if a == "winlink":
            if time.time() - getattr(self, "_wl_t", 0) > 15:
                try:
                    self._wl_n = wl_unread()
                except Exception:
                    self._wl_n = 0
                self._wl_t = time.time()
            return self._wl_n
        return 0

    def entry(self, action=None, name=None):
        for i, e in enumerate(self.entries):
            if e["t"] == "i" and ((action and e.get("a") == action) or (name and e["n"] == name)):
                return i, e
        return None, None

    def app_header(self):
        """The top band of an HRL screen: badge, name, what it is, and a few live facts on the right."""
        d = getattr(self, "hdr", None)
        if not d:
            return
        root, hh = d["root"], d["hh"]
        H, W = root.getmaxyx()
        B = curses.A_BOLD

        def rput(y, x, t, a):
            try:
                root.addstr(y, x, t, a)
            except curses.error:
                pass
        for y in range(hh):
            rput(y, 0, " " * (W - 1), 0)
        gsz = GFX.size("badge", 14, hh - 1)
        bw = (gsz[0] + 3) if gsz else 3
        if gsz:
            GFX.queue("badge", 0, 2, gsz[0], gsz[1])
        tag = " " + d["name"].upper() + " "
        rput(1, bw + 1, tag, self.cp(9) | B | curses.A_REVERSE)
        left_end = bw + 1 + len(tag)
        rput(2, bw + 1, d["desc"][: max(10, W // 2 - bw)], self.cp(11))
        left_end = max(left_end, bw + 1 + min(len(d["desc"]), max(10, W // 2 - bw)))
        # right side: clock, who/where, and something that fits this screen
        now = time.localtime()
        w_ = self.watch
        rows = [("UTC " + time.strftime("%H:%M:%S", time.gmtime()) + "   " + time.strftime("%a %b %d", now).upper(), self.cp(9) | B),
                (time.strftime("%I:%M %p %Z", now).lstrip("0"), self.cp(11))]
        try:
            lat, lon, src = w_.loc
            me = (fd_settings().get("call") or DEFAULT_CALL).upper()
            gt = gps_text(w_.gps)[0]
            g6 = grid(lat, lon) if lat is not None else ""
            if g6:
                gt = " ".join(gt.replace(g6, "").split())          # the GPS text already carries the grid: show it once
            rows.append(("%s  ·  %s%s" % (me, g6 or "no grid", ("  ·  " + gt) if gt else ""), self.cp(11)))
        except Exception:
            pass
        ex = None
        try:
            ex = d["extra"](self) if d.get("extra") else None
        except Exception:
            ex = None
        try:                                                     # battery: percentage and time left, on every screen
            bt, bl = power_text(w_.power)
            rows.append((bt, (self.cp(17) | B) if bl == 2 else self.cp(11)))
        except Exception:
            pass
        exa = self.cp(10)
        try:                                                     # a pass about to start (or happening) shows on every screen
            p0 = w_.passes[0] if w_.passes else None
            if p0 and p0["aos"] - time.time() < 300 and time.time() < p0["los"]:
                ex = ("SAT PASS  %s %d°  %s" % (short(p0["sat"]), p0["el"], "NOW" if p0["aos"] <= time.time() else "in " + hm(p0["aos"] - time.time())))
                exa = self.cp(17) | B
        except Exception:
            pass
        if ex:
            rows.append((ex, exa))
        wid = max(len(t) for t, _ in rows)
        x = W - wid - 3
        if x > left_end + 2:
            for i, (t, a) in enumerate(rows[: hh]):
                rput(i, x + wid - len(t), t, a)
        root.noutrefresh()

    def frame(self, h, w, attr):
        if getattr(self, "hdr", None):
            self.app_header()
        if h >= 12 and w >= 40:
            self.put(0, 0, "╔" + "═" * (w - 2) + "╗", attr)
            for y in range(1, h - 1):
                self.put(y, 0, "║", attr)
                self.put(y, w - 1, "║", attr)
            self.put(h - 1, 0, "╚" + "═" * (w - 2) + "╝", attr)
            ttl = None if getattr(self, "hdr", None) else getattr(self, "title", None)   # "HRL APRS Map" on the top border
            if w >= 70:                                    # Hamer Radio Labs tag on the top border
                self.put(0, 2, "╡", attr)
                tag = (" " + ttl + " ") if (ttl and w >= len(ttl) + 24) else " HRL "
                self.put(0, 3, tag, self.cp(9) | curses.A_BOLD | curses.A_REVERSE)
                x = 3 + len(tag)
                for i, pr in enumerate((4, 3, 2)):
                    self.put(0, x + i, "▰", self.cp(pr) | curses.A_BOLD)
                self.put(0, x + 3, "╞", attr)

    def times(self):
        now = time.localtime()
        return "LOCAL %s    24H %s    UTC %sZ" % (time.strftime("%I:%M:%S %p %Z", now), time.strftime("%H:%M:%S", now),
                                                  time.strftime("%H:%M:%S", time.gmtime()))

    def banner_alert(self):
        a = self.wx.active()
        if a:
            return "!! WEATHER ALERT: %s (%s) at %s !!" % (a["name"], a["code"], time.strftime("%I:%M %p", time.localtime(a["t"])))
        p = self.watch.power
        if p and p.get("have") and p["st"] == "discharging" and p["pct"] < 20:
            return "!! LOW BATTERY %d%% - plug in or shut down !!" % p["pct"]
        return None

    # ----- boot screen
    def boot(self):
        scr = self.scr
        scr.erase()
        scr.timeout(0)
        try:
            mem = int(open("/proc/meminfo").readline().split()[1])
        except Exception:
            mem = 0
        h0, w0 = scr.getmaxyx()
        gsz = GFX.size("logo", min(w0 - 8, 110), h0 - 4)
        if gsz:                                        # the real artwork, smooth
            gy, gx = max(0, (h0 - gsz[1]) // 2), max(0, (w0 - gsz[0]) // 2)
            scr.erase()
            scr.refresh()
            GFX.pending = []
            GFX.queue("logo", gy, gx, gsz[0], gsz[1])
            GFX.flush()
            t1 = time.time()
            while time.time() - t1 < 2.0 or (self.watch.gps is None and time.time() - t1 < 3.0):
                if scr.getch() != -1:
                    GFX.pending = []
                    GFX.flush()
                    scr.timeout(500)
                    self.repaint = True
                    return
                time.sleep(0.05)
            GFX.pending = []
            GFX.flush()
            scr.erase()
        iname = None if gsz else art_pick(w0 - 4, h0 - 5)
        if (iname or (h0 >= 17 and w0 >= 34)) and not gsz:          # Hamer Radio Labs splash (pixel version)
            if iname:
                aw, ar = art_size(iname)
                nrows, ay, ax = ar, max(0, (h0 - ar - 2) // 2), max(0, (w0 - aw) // 2)
            else:
                art = hrl_logo(w0 >= 66 and h0 >= 17)
                nrows, ay, ax = len(art), max(0, (h0 - len(art)) // 2), max(0, (w0 - art[0][0]) // 2)
            for n in range(1, nrows + 1):                # the logo wipes in from the top
                scr.erase()
                if iname:
                    draw_img(self.put, iname, ay, ax) if n == nrows else draw_img(lambda yy, xx, t, a: self.put(yy, xx, t, a) if yy - ay < n else None, iname, ay, ax)
                    if n == nrows:
                        t = "FROM BUB'S GARAGE"
                        self.put(ay + ar + 1, (w0 - len(t)) // 2, t, self.cp(11) | curses.A_BOLD)
                else:
                    draw_art(self.put, art[:n], ay, ax)
                scr.refresh()
                if scr.getch() != -1:
                    scr.timeout(500)
                    self.repaint = True
                    return
                time.sleep(0.07 if not iname else 0.05)
            t1 = time.time()
            while time.time() - t1 < 1.0 or (self.watch.gps is None and time.time() - t1 < 2.5):
                if scr.getch() != -1:
                    scr.timeout(500)
                    self.repaint = True
                    return
                time.sleep(0.05)
            scr.erase()
        t0 = time.time()
        while self.watch.gps is None and time.time() - t0 < 2.5:
            time.sleep(0.1)
        if w0 >= 90 and h0 >= 20:
            gb = GFX.size("badge", 24, 8)
            if gb:
                GFX.queue("badge", 1, w0 - gb[0] - 2, gb[0], gb[1])
                GFX.flush()
            else:
                draw_img(self.put, "badge16", 1, w0 - 18)
        g, lvl = gps_text(self.watch.gps)
        pw, _ = power_text(self.watch.power)
        found = sum(1 for i in self.items if self.entries[i]["ok_"])
        nsat = len(load_sats())
        lines = [
            ("GO BAG COMMAND  BIOS v%s   (c) Bub's Garage" % VERSION, None),
            ("", None),
            ("Memory test .......... %d KB" % mem, "OK"),
            ("Network .............. %s" % self.get_ip(), "OK"),
            ("%s" % g.replace("GPS ", "GPS .................. "), "OK" if lvl == 1 else "WAIT"),
            ("Power ................ %s" % pw.replace("BATT ", ""), "OK"),
            ("SDR .................. %s" % ("in use by " + ", ".join(self.watch.sdr) if self.watch.sdr else "free"), "OK"),
            ("Digirig audio ........ %s" % ("in use by " + ", ".join(self.watch.digi) if self.watch.digi else "free"), "OK"),
            ("Satellite data ....... %d satellites tracked" % nsat, "OK" if nsat else "WAIT"),
            ("Tabs ................. %s" % ("ready" if self.tabs else "off (tmux not installed)"), "OK" if self.tabs else "WAIT"),
            ("Programs ............. %d of %d found" % (found, len(self.items)), "OK"),
            ("", None),
            ("Loading Go Bag Command...", None),
        ]
        y = 1
        for text, tag in lines:
            for i in range(len(text) + 1):
                self.put(y, 2, text[:i], self.cp(6) | curses.A_BOLD)
                scr.refresh()
                if scr.getch() != -1:
                    scr.timeout(500)
                    self.repaint = True
                    return
                time.sleep(0.004)
            if tag:
                self.put(y, 66, "[ %s ]" % tag, self.cp(9) | curses.A_BOLD)
                scr.refresh()
                time.sleep(0.1)
            y += 1
        time.sleep(0.4)
        scr.timeout(500)
        self.repaint = True

    # ----- layout
    def ncols(self, w):
        return 4 if w >= 172 else 3 if w >= 124 else 2 if w >= 88 else 1

    def columns(self, w):
        """Spread the menu sections over the columns so the tallest column is as short as possible
        (that leaves the most room for the info boxes up top). Worked out once per screen width."""
        import itertools
        n = self.ncols(w)
        heads = [i for i, e in enumerate(self.entries) if e["t"] == "h"]
        bounds = heads + [len(self.entries)]
        secs = [(bounds[k], bounds[k + 1]) for k in range(len(heads))]
        if n == 1:
            return [list(range(len(self.entries)))]
        key = (n, len(self.entries))
        if getattr(self, "_colcache", (None,))[0] == key:
            return self._colcache[1]
        size = [b - a + 1 for a, b in secs]
        best = None
        for cut in itertools.combinations(range(1, len(secs)), n - 1):     # keep the menu order, top to bottom
            edges = (0,) + cut + (len(secs),)
            groups = [list(range(edges[j], edges[j + 1])) for j in range(n)]
            worst = max(sum(size[k] for k in g) for g in groups)
            if best is None or worst < best[0]:
                best = (worst, groups)
        if n <= 3:                                     # any arrangement - often a few rows shorter
            for asg in itertools.product(range(n), repeat=len(secs)):
                if asg[0] != 0 or len(set(asg)) < n:
                    continue
                tot = [0] * n
                for k, c in enumerate(asg):
                    tot[c] += size[k]
                if max(tot) < best[0]:
                    best = (max(tot), [[k for k in range(len(secs)) if asg[k] == c] for c in range(n)])
        else:                                          # biggest sections first into the shortest column
            tot, groups = [0] * n, [[] for _ in range(n)]
            for k in sorted(range(len(secs)), key=lambda k: -size[k]):
                c = tot.index(min(tot))
                groups[c].append(k)
                tot[c] += size[k]
            if max(tot) < best[0]:
                best = (max(tot), [sorted(g) for g in groups])
        groups = sorted(best[1], key=lambda g: g[0])
        out = [[i for k in g for i in range(secs[k][0], secs[k][1])] for g in groups]
        self._colcache = (key, out)
        return out

    def col_lines(self, idxs):
        out, i = [], 0
        while i < len(idxs):
            hi = idxs[i]
            s = self.entries[hi]["s"]
            out.append(("top", hi, s))
            i += 1
            while i < len(idxs) and self.entries[idxs[i]]["t"] == "i":
                out.append(("item", idxs[i], s))
                i += 1
            out.append(("bot", hi, s))
        return out

    def box_top(self, w, title, attr, y, x):
        self.put(y, x, "╭─ " + title + " " + "─" * max(0, w - len(title) - 5) + "╮", attr)

    # ----- header + status panels (the old dashboard, now on the main page)
    def header(self, w, compact=False, x0=None, total=None):
        bold = curses.A_BOLD
        if compact:                                    # two-line header for short screens
            now = time.localtime()
            title, sub = " GO BAG COMMAND ", "  by Hamer Radio Labs"
            right = time.strftime("%H:%M:%S  %a %b %d", now).upper() + "   UTC " + time.strftime("%H:%MZ", time.gmtime())
            x = max(2, (w - len(title) - len(sub) - len(right) - 6) // 2)
            for i, ch in enumerate(title):
                self.put(1, x + i, ch, self.cp(1 + (i * 5) // len(title)) | bold | curses.A_REVERSE)
            self.put(1, x + len(title), sub, self.cp(11))
            self.put(1, x + len(title) + len(sub) + 6, right, self.cp(9) | bold)
            wc = [l for l in world_clocks() if l.split()[0] in HEADER_ZONES][1:6]
            line = "    ".join(" ".join(l.split()[:2]) for l in wc)
            self.put(2, max(2, (w - len(line)) // 2), line[: w - 4], self.cp(11))
            return 4
        if w < 84:
            rows = banner("GO BAG") + banner("COMMAND")
            for ln, r in enumerate(rows):
                self.put(1 + ln, max(1, (w - len(r)) // 2), r, self.cp(1 + ln % 5) | bold)
            sub = "═══ by Hamer Radio Labs ═══"
            self.put(11, (w - len(sub)) // 2, sub, self.cp(11))
            return 13
        logo = banner4("GO BAG COMMAND")
        lw = len(logo[0])
        now = time.localtime()
        clk = big_text(time.strftime("%H:%M", now))
        cw = len(clk[0])
        wc = [l for l in world_clocks() if l.split()[0] in HEADER_ZONES]
        wcw = max([len(s) for s in wc] or [0])
        show_clk = w >= lw + cw + 10
        show_wc = show_clk and bool(wc) and w >= lw + cw + wcw + 14
        badge = bool(getattr(self, "badge_on", False)) and w >= lw + 18 + 10   # room for the HRL badge on the left?
        gsz = GFX.size("badge", 24, 6) if badge else None                      # smooth picture instead of pixels, when the terminal can
        boff = (gsz[0] + 3 if gsz else 18) if badge else 0
        oy = 1 if badge else 0
        need = boff + lw + (4 + cw if show_clk else 0) + (4 + wcw if show_wc else 0)
        gx = max(2, (w - need) // 2)
        bx = gx
        gx += boff
        cx = gx + lw + 4
        wx = cx + cw + 4
        if x0 is not None and total and total >= need:   # logo lines up with the left edge, clocks with the right
            bx = x0 + 1
            gx = bx + boff
            right = x0 + total - 1
            wx = right - wcw if show_wc else right
            cx = (wx - 4 - cw) if show_wc else (right - cw)
        if badge:
            if gsz:
                GFX.queue("badge", 2, bx, gsz[0], gsz[1])
            else:
                draw_img(self.put, "badge16", 1, bx)
        for i, r in enumerate(logo):
            self.put(1 + oy + i, gx, r, self.cp(1 + i) | bold)
        sub = "═══ by Hamer Radio Labs ═══"
        self.put(6 + oy, gx + (lw - len(sub)) // 2, sub, self.cp(11))
        if show_clk:
            for i, r in enumerate(clk):
                self.put(1 + oy + i, cx, r, self.cp(1 + i) | bold)
            if show_wc:
                dl = time.strftime("%a %b %d  %I:%M:%S %p %Z", now).upper()
            else:
                dl = time.strftime("%a %b %d", now).upper() + "   UTC " + time.strftime("%H:%MZ", time.gmtime())
            self.put(6 + oy, cx + max(0, (cw - len(dl)) // 2), dl, self.cp(11) | bold)
            if show_wc:
                for i, s in enumerate(wc[:6]):
                    self.put(1 + oy + i, wx, s, self.cp(9) | bold if i == 0 else self.cp(11))
        return 9 if badge else 8

    def p_position(self):
        w = self.watch
        g = w.gps
        lat, lon, src = w.loc
        L = []
        if g is None:
            L.append(("GPS   checking...", 3))
        elif g["state"] == "offline":
            L.append(("GPS   gpsd not running", 2))
        elif g["mode"] >= 2 and g["lat"] is not None:
            L.append(("GPS   %dD FIX  ·  %d sats" % (g["mode"], g["used"]), 1))
        else:
            L.append(("GPS   NO FIX  ·  %d/%d sats" % (g["used"], g["seen"]), 2))
        if lat is not None:
            L.append(("GRID  %s   (%s)" % (grid(lat, lon), src), 0))
            si = sun_info(lat, lon)
            if si:
                L.append(("SUN   ↑%s   ↓%s" % (si[0], si[1]), 0))
                L.append(("      %s" % si[2], 3))
        now = time.time()
        if w.passes:
            p = w.passes[0]
            if p["aos"] <= now < p["los"]:
                L += [("PASS  %s  %d°" % (short(p["sat"]), p["el"]), 1), ("      passing now", 1)]
            else:
                L += [("PASS  %s  %d°" % (short(p["sat"]), p["el"]), 1 if p["aos"] - now < 900 else 0),
                      ("      in %s (%s)" % (hm(p["aos"] - now), time.strftime("%I:%M %p", time.localtime(p["aos"]))), 3)]
        else:
            L.append(("PASS  " + ("no data · F then 6" if "no satellite" in w.sat_msg else w.sat_msg or "none in 24h"), 3))
        if lat is not None:
            L.append(("      %.4f, %.4f" % (lat, lon), 3))
        return L

    def p_radio(self):
        w = self.watch
        onoff = lambda v: "[ON]" if v else "[OFF]"
        names = [nice(self.entries[i]["n"]) for i in sorted(w.running)]
        dig = ("BUSY · " + ", ".join(w.digi)) if w.digi else ("free" if w.audio else "no USB audio")
        return [("AIRCRAFT   %s" % onoff(w.adsb), 1 if w.adsb else 0)] + ([] if PUBLIC else [
                ("TAK        %s" % onoff(w.tak), 1 if w.tak else 0)]) + [
                ("WX ALERTS  %s" % ("LISTENING" if self.wx.on else "[OFF]"), 1 if self.wx.on else 0),
                ("SDR        %s" % (("BUSY · " + ", ".join(w.sdr)) if w.sdr else "free"), 0),
                ("DIGIRIG    %s" % dig, 0 if w.audio or w.digi else 3),
                ("RUNNING    %s" % (", ".join(names) if names else "nothing"), 1 if names else 3)]

    def p_system(self, inner):
        w = self.watch
        bw = max(5, min(10, inner - 16))
        L = [("CPU   %s %3d%%%s" % (bar(w.cpu / 100.0, bw), w.cpu, "  %d°C" % w.temp if w.temp else ""), 2 if (w.temp or 0) >= 85 else 0)]
        try:
            mi = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
            used = 1 - mi["MemAvailable"] / mi["MemTotal"]
            L.append(("MEM   %s %3d%%" % (bar(used, bw), used * 100), 0))
        except Exception:
            pass
        du = shutil.disk_usage("/")
        dl = "DISK  %s %3d%%" % (bar(du.used / du.total, bw), du.used * 100 // du.total)
        L.append((dl + ("  %dG free" % (du.free // 10 ** 9) if len(dl) + 10 <= inner else ""), 0))
        p = w.power
        if p and p.get("have"):
            tail = "AC" if p["st"] in ("full", "idle") else "chg" if p["st"] == "charging" else (hm(p["secs"]) if p["secs"] else "batt")
            L.append(("BATT  %s %3d%% %s" % (bar(p["pct"] / 100.0, bw), p["pct"], tail), 2 if p["pct"] < 20 and p["st"] == "discharging" else 0))
        L.append(self.net_line())
        lb = settings().get("last_backup")
        ipl = "IP %s" % ((self.watch.net or {}).get("ip") if (self.watch.net or {}).get("ap") else self.get_ip())
        bk = "  BACKUP %s" % (ago(time.time() - lb["t"]).replace(" ago", "").replace("just now", "now") if lb else "never")
        L.append((ipl + (bk if len(ipl) + len(bk) <= inner else ""), 0))
        return L

    def net_line(self):
        n = self.watch.net
        if n is None:
            return ("WI-FI  n/a (no nmcli)" if not NMCLI else "WI-FI  checking...", 3)
        if n.get("ap"):
            c = n.get("clients", 0)
            return ("HOTSPOT ON · %d device%s" % (c, "" if c == 1 else "s"), 1)
        if n.get("radio") is False:
            return ("WI-FI  OFF", 3)
        if n.get("ssid"):
            sig = n.get("signal")
            rem = "  · %d REMOTE" % self.watch.rdp_n if self.watch.rdp_n else ""
            return ("WI-FI  %s%s%s" % (n["ssid"][:16 if not rem else 11], " %d%%" % sig if sig is not None else "", rem), 0)
        if n.get("state", "").startswith("connecting"):
            return ("WI-FI  connecting...", 0)
        return ("WI-FI  ON · not connected", 3)

    def p_bands(self, nlines=6):
        so = self.watch.solar or {}
        if not so.get("sfi"):
            return "BANDS", [("No band data yet.", 3), ("It downloads on its own", 3), ("when you're online, or", 3),
                             ("press [u] to get it now.", 1)][-nlines:] if nlines < 4 else \
                [("No band data yet.", 3), ("It downloads on its own", 3), ("when you're online, or", 3), ("press [u] to get it now.", 1)]
        top = ("SFI %.0f  SSN %s  Kp %s" % (so["sfi"], "%.0f" % so["ssn"] if so.get("ssn") is not None else "-",
                                           "%.1f" % so["kp"] if so.get("kp") is not None else "-"), 0)
        est = band_estimates(so["sfi"], so.get("kp"))
        when = ago(time.time() - so["t"])
        if nlines >= 6:                                # roomy: a little table
            L = [top, ("%-8s %-6s %s" % ("BAND", "DAY", "NIGHT"), 1)]
            for nm, d, n in est:
                L.append(("%-8s %-6s %s" % (nm, d, n), 2 if d == n == "Poor" else 0))
            return "BANDS · " + when, L
        if nlines == 5:                                # one band per line, day / night
            return "BANDS day/night · " + when, [top] + [("%-8s %s / %s" % (nm, d, n), 2 if d == n == "Poor" else 0) for nm, d, n in est]
        ab = lambda r: r[0]                            # squeezed: two bands per line, G/F/P
        pairs = [("%-6s %s/%s" % (nm[:-1], ab(d), ab(n))) for nm, d, n in est]
        return "BANDS day/night", [top, ("  ".join(pairs[:2]), 0), ("  ".join(pairs[2:]), 0), ("G good F fair P poor", 3)][:max(3, nlines)]

    def panels(self, x0, y, total, nlines):
        n = 4 if total >= 120 else 3 if total >= 90 else 2 if total >= 60 else 1
        gap = 2
        pw = (total - gap * (n - 1)) // n
        bt, bl = self.p_bands(nlines)
        wd = self.wxnow.d
        if n >= 4 and wd.get("t"):
            if int(time.time() // 10) % 2 == 1:
                bt, bl = self.p_weather(nlines)             # the 4th box alternates bands / weather every 10 seconds
            elif self.wxnow_alerts():
                bt = bt + " · WX ALERT"                     # an alert never freezes the rotation, but the bands side says so
        content = [("POSITION", self.p_position()), ("RADIO & SERVICES", self.p_radio()),
                   ("SYSTEM", self.p_system(pw - 4)), (bt, bl)][:n]
        for i, (t, L) in enumerate(content):
            x = x0 + i * (pw + gap)
            wd = pw if i < n - 1 else total - (n - 1) * (pw + gap)
            self.box(y, x, wd, t, L[:nlines], self.cp(12) | curses.A_BOLD, height=nlines)

    def draw(self):
        scr = self.scr
        self.begin_frame()
        h, w = scr.getmaxyx()
        self.frame(h, w, self.cp(12) | curses.A_BOLD)
        cols = self.columns(w)
        n = len(cols)
        colw = 40 if n > 1 and not (n == 3 and w < 132) else 38 if n > 1 else max(30, min(40, w - 6))
        gap = 2 if n == 4 else 4 if n == 3 else 6
        total = n * colw + (n - 1) * gap
        x0 = max(2, (w - total) // 2)
        need = max(len(self.col_lines(c)) for c in cols)
        last = h - 5                                  # rows below are banner / message / help / frame

        def fit(y):
            for nl, g in ((6, 1), (6, 0), (5, 0), (4, 0), (3, 0)):
                if y + nl + 2 + g + need - 1 <= last:
                    return nl, g
            return None
        bfit = w >= len(banner4("GO BAG COMMAND")[0]) + 28 and h >= 36
        yfull = 13 if w < 84 else (9 if bfit else 8)
        plan, compact = fit(yfull), False
        if w >= 84 and bfit and (plan is None or plan[0] < 5):      # no room for the badge's extra row: plain header
            bfit, yfull = False, 8
            plan = fit(yfull)
        if (plan is None or plan[0] < 5) and w >= 84:   # short screen: a slim header keeps the info boxes whole
            p2 = fit(4)
            if p2 and (plan is None or p2[0] > plan[0]):
                plan, compact = p2, True
        if plan is None:
            plan = (3, 0) if h - yfull >= need + 10 else (0, 0)
        self.badge_on = bfit and not compact
        y = self.header(w, compact, x0, total)
        nl, g = plan
        if nl:
            self.panels(x0, y, total, nl)
            y += nl + 2 + g
        # menu boxes
        avail = max(4, last - y + 1)
        marks = set(self.watch.running)
        for ci, idxs in enumerate(cols):
            x = x0 + ci * (colw + gap)
            lines = self.col_lines(idxs)
            pos = next((p for p, (k, ei, s) in enumerate(lines) if k == "item" and ei == self.sel), -1)
            off = max(0, pos - avail + 2) if pos >= avail - 1 else 0
            for row, (kind, ei, s) in enumerate(lines[off: off + avail]):
                yy = y + row
                sc = s % 3
                battr = self.cp(6 + sc) | curses.A_BOLD
                if kind == "top":
                    he = self.entries[ei]
                    here = self.entries[self.sel]["s"] == he["s"] if self.sel is not None else False
                    self.box_top(colw, "[%s] %s" % (he["sk"].upper(), he["n"]), battr, yy, x)
                    self.put(yy, x + 4, he["sk"].upper(), (self.cp(13 + sc) if here else self.cp(9)) | curses.A_BOLD)
                elif kind == "bot":
                    self.put(yy, x, "╰" + "─" * (colw - 2) + "╯", battr)
                else:
                    e = self.entries[ei]
                    inner = colw - 2
                    self.put(yy, x, "│", battr)
                    self.put(yy, x + colw - 1, "│", battr)
                    ok, sel = e["ok_"], ei == self.sel
                    tg = e.get("tg")
                    if tg:
                        tag = "[ON]" if self.tog_state(tg) else "[OFF]"
                    else:
                        tag = "[RUNNING]" if ei in marks else ""
                    nnew = self.new_count(e.get("a"))
                    if nnew:
                        tag = "[%d NEW]" % nnew
                    rs_nag = e.get("a") == "radiosetup" and radio_setup_needed()
                    if rs_nag:
                        tag = "[NOT SET UP]"
                    room = inner - 7 - (len(tag) + 2 if tag else 0)        # always a space before the tag
                    text = ((" ► " if sel else "   ") + "[%s] " % e["hot"] + e["n"][:room]).ljust(inner)
                    if sel:
                        self.put(yy, x + 1, text, self.cp(13 + sc) | curses.A_BOLD)
                    elif rs_nag:
                        self.put(yy, x + 1, text, self.cp(18) | curses.A_BOLD)
                    elif ok:
                        self.put(yy, x + 1, text, self.cp(6 + sc))
                        self.put(yy, x + 5, e["hot"], self.cp(9) | curses.A_BOLD)
                    else:
                        self.put(yy, x + 1, text, self.cp(10))
                    if tag:
                        on_ = tag != "[OFF]"
                        ta = (self.cp(13 + sc) | curses.A_BOLD) if sel else (self.cp(18) | curses.A_BOLD if rs_nag else self.cp(9) | curses.A_BOLD if on_ else self.cp(10) | curses.A_BOLD)
                        self.put(yy, x + colw - 2 - len(tag), tag, ta)
                    elif not ok:
                        self.put(yy, x + colw - 6, "n/a", self.cp(10) | (curses.A_REVERSE if sel else 0))
        # alert banner + footer
        ban = self.banner_alert()
        if ban:
            on = int(time.time() * 2) % 2 == 0
            self.put(h - 4, max(1, (w - len(ban) - 2) // 2), " " + ban + " ", self.cp(18 if on else 17) | curses.A_BOLD)
        if self.confirm:
            foot = " " + self.confirm[0] + ("  (any other key = cancel) " if isinstance(self.confirm[1], dict)
                                            else "  (Y = yes, any other key = cancel) ")
            self.put(h - 3, max(1, (w - len(foot)) // 2), foot[: w - 2], self.cp(9) | curses.A_BOLD | curses.A_REVERSE)
        elif self.msg and time.time() - self.msg_t < 6:
            self.put(h - 3, max(1, (w - len(self.msg)) // 2), self.msg[: w - 4], self.cp(9) | curses.A_BOLD)
        elif radio_nag_visible():
            nag = " Radio Setup has not been done yet. Open SYSTEM > Radio Setup (Y then 6) to get Direwolf (APRS and Packet) working.   [X] hide this note "
            if len(nag) > w - 2:
                nag = " Radio Setup not done: Y then 6.  [X] hide "
            self.put(h - 3, max(1, (w - len(nag)) // 2), nag[: w - 2], self.cp(17) | curses.A_BOLD | curses.A_REVERSE)
        if self.tabs:
            help_ = "Letter = section, number = item (R then 1 = APRS Mode)   ↑↓←→ + ENTER   Tab = next tab   M = minimize   W = browser   Q = exit"
        else:
            help_ = "Letter = section, number = item (R then 1 = APRS Mode)   ↑↓←→ + ENTER   M = minimize   W = browser   Q = exit"
        if len(help_) > w - 2:
            help_ = "Letter = section   number = item   ↑↓←→ ENTER   Q = exit"
        self.put(h - 2, max(1, (w - len(help_)) // 2), help_[: w - 2], self.cp(10) | curses.A_BOLD)
        scr.refresh()

    # ----- screens
    def go(self, log):
        if PUBLIC:
            pass
        elif os.path.exists(TAKH):
            r = quiet(["sudo", "-n", TAKH, "start"], timeout=120)
            log("TAK Server: starting" if r and r.returncode == 0 else "TAK Server: could not start")
        else:
            log("TAK Server: helper not installed")
        i, e = self.entry(name="APRS Mode (Direwolf)")
        if e and e["ok_"]:
            log("APRS Mode: " + self.open_prog(i, background=True))
        else:
            log("APRS Mode: not found")
        if not self.wx.on:
            if self.watch.sdr:
                log("Weather alerts: SDR busy (" + ", ".join(self.watch.sdr) + ")")
            else:
                log(self.wx.start(wx_alert_freq())[1])
        if not PUBLIC:
            log("TAK web page will open in 15 seconds")
            time.sleep(15)
            if browser():
                spawn([browser(), "--app=http://localhost:8080"])

    def emergency(self):
        scr = self.scr
        actions = []
        siren = siren_play() if settings().get("emergency_siren", True) else None
        try:
            self._emergency_loop(scr, actions)
        finally:
            if siren and siren.poll() is None:
                siren.terminate()

    def joke_alarm(self):
        """JOKE ALARM: a flashing ZOMBIE ALERT screen with siren, a computer voice, siren. Esc stops it."""
        scr = self.scr
        proc = siren_play(voice=True)
        t0 = time.time()
        voice = bool(tts_cmd())
        try:
            while True:
                self.begin_frame()
                h, w = scr.getmaxyx()
                on = int((time.time() - t0) * 3) % 2 == 0
                red = self.cp(17) | curses.A_BOLD
                self.frame(h, w, red)
                big = ["Z O M B I E     A L E R T"]
                lines = ["!!  ZOMBIE ALERT  !!"] + [""] + big + [""] + [
                    "UNDEAD ACTIVITY REPORTED NEAR YOUR LOCATION",
                    "LOCK THE DOORS. STAY INDOORS. DO NOT GO OUTSIDE.",
                    "AVOID ALL CONTACT. AVOID THE LIVING DEAD."]
                y = max(2, (h - len(lines)) // 2 - 2)
                for i, l in enumerate(lines):
                    a_ = self.cp(18 if on else 17) | curses.A_BOLD if i in (0, 2) else red
                    self.put(y + i, max(0, (w - len(l)) // 2), l[: w - 2], a_)
                done = proc is None or proc.poll() is not None
                msg = "[Esc] stop the alarm" + ("" if voice else "   (install espeak-ng for the voice: sudo apt install espeak-ng)")
                if done and proc is not None:
                    msg = "(it is over - just kidding)   " + msg
                self.put(h - 2, max(1, (w - len(msg)) // 2), msg[: w - 2], self.cp(10))
                scr.refresh()
                ch = scr.getch()
                if ch in (27, ord("q"), ord("Q"), ord("x"), ord("X"), 10, 13):
                    break
        finally:
            if proc and proc.poll() is None:
                proc.terminate()
            self.repaint = True

    def _emergency_loop(self, scr, actions):
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            red = self.cp(17) | curses.A_BOLD
            self.frame(h, w, red)
            t = "  !!  EMERGENCY MODE  !!  "
            self.put(2, (w - len(t)) // 2, t, self.cp(18 if int(time.time() * 2) % 2 == 0 else 17) | curses.A_BOLD)
            y = 4
            wt = self.watch
            lat, lon, src = wt.loc
            self.put(y, 3, self.times(), self.cp(11) | curses.A_BOLD)
            y += 1
            if lat is not None:
                self.put(y, 3, "POSITION  %.4f %s  %.4f %s    GRID %s   (%s)" % (abs(lat), "N" if lat >= 0 else "S", abs(lon),
                                                                              "E" if lon >= 0 else "W", grid(lat, lon), src), self.cp(9) | curses.A_BOLD)
                y += 1
            self.put(y, 3, power_text(wt.power)[0], self.cp(11))
            y += 1
            self.put(y, 3, "SDR %s   DIGIRIG %s   WEATHER ALERTS %s" % (",".join(wt.sdr) or "free", ",".join(wt.digi) or "free",
                                                                       "LISTENING" if self.wx.on else "off"), self.cp(11))
            y += 1
            a = self.wx.alerts[-1] if self.wx.alerts else None
            if a:
                self.put(y, 3, "LAST ALERT  %s (%s) %s" % (a["name"], a["code"], time.strftime("%a %I:%M %p", time.localtime(a["t"]))), red)
                y += 1
            y += 1
            reps = [l for l in read_lines(REPS, 60) if l.strip() and not l.startswith("#")]
            self.put(y, 3, "FREQUENCIES  (edit ~/gobag/repeaters.txt)", self.cp(9) | curses.A_BOLD)
            y += 1
            room = max(2, h - y - 12)
            for l in reps[:room]:
                self.put(y, 5, l[: w - 8], self.cp(6))
                y += 1
            y += 1
            if actions:
                self.put(y, 3, "WORKING ON IT", self.cp(9) | curses.A_BOLD)
                y += 1
                for l in actions[-6:]:
                    self.put(y, 5, l[: w - 8], self.cp(6))
                    y += 1
            f1 = ("[G] GO: start APRS mode + weather alerts      [W] weather alerts on/off" if PUBLIC else
                  "[G] GO: start TAK server + APRS mode + weather alerts      [W] weather alerts on/off")
            f2 = "[S] siren %s   [Esc] back to menu" % ("ON" if settings().get("emergency_siren", True) else "off")
            self.put(h - 3, max(1, (w - len(f1)) // 2), f1[: w - 2], self.cp(17) | curses.A_BOLD)
            self.put(h - 2, max(1, (w - len(f2)) // 2), f2, self.cp(10) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            if ch in (27, ord("q"), ord("Q")):
                self.repaint = True
                return
            if ch in (ord("g"), ord("G")):
                actions.clear()
                threading.Thread(target=self.go, args=(actions.append,), daemon=True).start()
            elif ch in (ord("w"), ord("W")):
                self.toggle_wx()
            elif ch in (ord("s"), ord("S")):
                on = not settings().get("emergency_siren", True)
                save_settings(emergency_siren=on)
                if on:
                    siren_play()
                actions.append("Siren %s" % ("on (plays when Emergency Mode opens)" if on else "off"))

    def saver(self):
        scr = self.scr
        scr.timeout(280)
        h0, w0 = self.scr.getmaxyx()
        gsz = GFX.size("logo", min(60, w0 - 6), h0 - 8)
        iname = None if gsz else art_pick(w0 - 4, h0 - 8, ("logo76", "logo56"))
        art = [None] * gsz[1] if gsz else ([None] * art_size(iname)[1] if iname else hrl_logo())
        bw = gsz[0] if gsz else (art_size(iname)[0] if iname else art[0][0])
        x, y, dx, dy, c = 2, 2, 1, 1, 0
        self.repaint = True
        while True:
            h, w = scr.getmaxyx()
            self.begin_frame()
            if gsz:
                GFX.queue("logo", y, x, gsz[0], gsz[1])
            elif iname:
                draw_img(self.put, iname, y, x)
            else:
                draw_art(self.put, art, y, x)
            clk = "GO BAG COMMAND   " + time.strftime("%I:%M:%S %p")
            self.put(y + len(art) + 1, x + (bw - len(clk)) // 2, clk, self.cp(9) | curses.A_BOLD)
            scr.refresh()
            GFX.flush()
            if scr.getch() != -1:
                break
            x, y = x + dx, y + dy
            if x <= 0 or x + bw >= w - 1:
                dx, c = -dx, c + 1
                x = max(0, min(x, w - bw - 1))
            if y <= 0 or y + len(art) + 3 >= h - 1:
                dy, c = -dy, c + 1
                y = max(0, min(y, h - len(art) - 4))
        scr.timeout(500)
        GFX.pending = []
        GFX.flush()
        self.last_key = time.time()
        self.repaint = True

    # ----- Field Day / log info
    def fieldday_screen(self):
        scr = self.scr
        fd = fd_settings()
        secs = [c for c, _ in SECTIONS]
        sel, editing = 0, None
        while True:
            self.begin_frame()
            h, w = scr.getmaxyx()
            self.frame(h, w, self.cp(12) | curses.A_BOLD)
            wfd = fd["event"] == "wfd"
            classes = WFD_CLASSES if wfd else FD_CLASSES
            fields = ["event", "call", "tx", "cls", "sec"] if wfd else ["event", "call", "tx", "cls", "batt", "sec"]
            sel = min(sel, len(fields) - 1)
            cur = fd_class(fd)
            t = " FIELD DAY & LOG INFO "
            self.put(1, (w - len(t)) // 2, t, self.cp(13) | curses.A_BOLD)
            two = w >= 120
            lw = min(72, w - 4) if two else w - 4
            rw = w - 4 - lw - 2
            x0, y = 2, 3
            # --- your exchange (big)
            exch = fd_exchange(fd)
            ex_lines = [("", 0)] * 6 + [("SAY IT    " + fd_spoken(fd), 1),
                                         ("SEND IT   %s   (CW / digital / in your log)" % exch, 0),
                                         ("EVENT     " + ("Winter Field Day - last full weekend of January" if wfd
                                                         else "ARRL Field Day - 4th full weekend of June"), 3)]
            bh = self.box(y, x0, lw, "YOUR EXCHANGE", ex_lines, self.cp(12) | curses.A_BOLD)
            big = big_word(exch)
            bx = x0 + max(2, (lw - len(big[0])) // 2)
            for i, r in enumerate(big):
                self.put(y + 1 + i, bx, r[: lw - 4], self.cp(1 + i) | curses.A_BOLD)
            # --- station info
            lat, lon, src = self.watch.loc
            st = [("CALL      " + fd["call"], 1),
                  ("SECTION   %s - %s  (%s)" % (fd["sec"], SEC_NAME.get(fd["sec"], "not a known section"), fd["sec_src"]),
                   1 if fd["sec"] in SEC_NAME else 2)]
            if lat is not None:
                st += [("GRID      %s   (%s)" % (grid(lat, lon), grid(lat, lon)[:4]), 1),
                       ("POSITION  %.4f, %.4f" % (lat, lon), 0), ("FROM      " + ("GPS (live)" if src == "GPS" else src), 0 if src == "GPS" else 2)]
            else:
                st += [("GRID      waiting for GPS", 2)]
            st += [("UTC       " + time.strftime("%Y-%m-%d  %H:%M:%SZ", time.gmtime()), 0)]
            if two:
                self.box(y, x0 + lw + 2, rw, "STATION", st, self.cp(12) | curses.A_BOLD, height=bh - 2)
                y += bh + 1
            else:
                y += bh
                y += self.box(y, x0, lw, "STATION", st, self.cp(12) | curses.A_BOLD)
            # --- settings
            desc = dict((c, s_) for c, s_, _, _ in classes)
            vals = {
                "event": ("EVENT", "Winter Field Day" if wfd else "ARRL Field Day", True),
                "call": ("CALL SIGN", fd["call"] + "   (Enter to type)", False),
                "tx": ("TRANSMITTERS", "%d   (radios on the air at the same time)" % fd["tx"], True),
                "cls": ("CLASS", "%s   %s" % (cur, desc.get(cur, "")), True),
                "batt": ("BATTERY", ("Yes - 5 W or less, no grid or generator" if fd["batt"] else "No") +
                         ("" if fd["cls"] in ("A", "B") else "   (A or B only)"), True),
                "sec": ("SECTION", ("AUTO → %s %s (%s)" % (fd["sec"], SEC_NAME.get(fd["sec"], "?"), fd["sec_src"])) if fd.get("sec_auto", True)
                        else "%s   %s   (Enter to type)" % (fd["sec"], SEC_NAME.get(fd["sec"], "?")), True),
            }
            sy = y
            self.box(sy, x0, lw, "SETTINGS", [], self.cp(12) | curses.A_BOLD, height=len(fields))
            for i, f in enumerate(fields):
                lab, val, arrows = vals[f]
                if editing and editing[0] == f:
                    val = editing[1] + "_      (Enter = save, Esc = cancel)"
                    arrows = False
                text = " %-13s %s %s" % (lab, "◄" if arrows else " ", val + (" ►" if arrows else ""))
                a = self.cp(13) | curses.A_BOLD if i == sel else self.cp(11)
                self.put(sy + 1 + i, x0 + 1, text[: lw - 2].ljust(lw - 2), a)
            # --- class guide (legend)
            gw = (rw if two else lw) - 4
            dw = max(10, gw - 3 - 10)
            guide = [("%-2s %-*s %s" % ("", dw, "", "MAX POWER" if not wfd else ""), 1)]
            for c, _, d, pw in classes:
                guide.append(("%-2s %-*s %s" % (c, dw, d[:dw], pw), 1 if c == cur else 3))
            if wfd:
                guide += [("", 0), ("The number is how many radios can transmit at the", 0),
                          ("same time.  Example: 2M Arizona", 0)]
            else:
                guide += [("", 0), ("Battery: an A or B station at 5 W or less on battery or", 0),
                          ("solar power - it's entered and scored separately.", 0),
                          ("The number is how many transmitters are on the air at", 0),
                          ("once, not operators. People decide A (3+) or B (1-2).", 0)]
            if two:
                self.box(sy, x0 + lw + 2, rw, "CLASS GUIDE", guide, self.cp(12) | curses.A_BOLD)
            else:
                self.box(sy + len(fields) + 2, x0, lw, "CLASS GUIDE", guide, self.cp(12) | curses.A_BOLD)
            f = "↑↓ pick a line   ←→ change it   Enter = type   [Esc] back"
            self.put(h - 2, max(1, (w - len(f)) // 2), f, self.cp(10) | curses.A_BOLD)
            if self.msg and time.time() - self.msg_t < 5:
                self.put(h - 3, max(1, (w - len(self.msg)) // 2), self.msg[: w - 4], self.cp(9) | curses.A_BOLD)
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if editing:
                fld, buf = editing
                if ch == 27:
                    editing = None
                elif ch in (10, 13, curses.KEY_ENTER):
                    if buf:
                        fd[fld] = buf
                        if fld == "sec":
                            fd["sec_auto"] = False
                        save_settings(fd=fd)
                        fd = fd_settings()
                        if fld == "sec" and buf not in SEC_NAME:
                            self.say("%s isn't a section I know - saved anyway" % buf)
                    editing = None
                elif ch in (curses.KEY_BACKSPACE, 127, 8):
                    editing = (fld, buf[:-1])
                elif 32 < ch < 127 and chr(ch).isalnum() or (fld == "call" and ch == ord("/")):
                    if len(buf) < (10 if fld == "call" else 3):
                        editing = (fld, buf + chr(ch).upper())
                continue
            if ch in (27, ord("q"), ord("Q")):
                self.repaint = True
                return
            if ch == curses.KEY_UP:
                sel = (sel - 1) % len(fields)
            elif ch == curses.KEY_DOWN:
                sel = (sel + 1) % len(fields)
            elif ch in (curses.KEY_LEFT, curses.KEY_RIGHT, 10, 13, curses.KEY_ENTER, ord(" ")):
                f = fields[sel]
                d = -1 if ch == curses.KEY_LEFT else 1
                if ch in (10, 13, curses.KEY_ENTER) and f in ("call", "sec"):
                    editing = (f, "")
                    continue
                if f == "event":
                    fd["event"] = "arrl" if wfd else "wfd"
                elif f == "tx":
                    fd["tx"] = max(1, min(30, fd["tx"] + d))
                elif f == "cls":
                    keys = [c for c, _, _, _ in classes]
                    k = "wcls" if wfd else "cls"
                    fd[k] = keys[(keys.index(fd[k]) + d) % len(keys)] if fd[k] in keys else keys[0]
                    if not wfd and fd["cls"] not in ("A", "B"):
                        fd["batt"] = False
                elif f == "batt":
                    if fd["cls"] in ("A", "B"):
                        fd["batt"] = not fd["batt"]
                    else:
                        self.say("Battery only applies to Class A or B")
                elif f == "sec":
                    opts = ["AUTO"] + secs                  # AUTO = pick the section from where you are
                    i = 0 if fd.get("sec_auto", True) else (opts.index(fd["sec"]) if fd["sec"] in opts else 0)
                    nxt = opts[(i + d) % len(opts)]
                    fd["sec_auto"] = nxt == "AUTO"
                    if nxt != "AUTO":
                        fd["sec"] = nxt
                save_settings(fd=fd)
                fd = fd_settings()                      # re-work-out the section (AUTO follows your location)

    # ----- actions
    def pick_theme(self):
        """Pick colors from a list - the whole screen previews each one as you move."""
        scr = self.scr
        orig = self.theme
        i = ORDER.index(orig) if orig in ORDER else 0
        sw = theme_swatches()
        while True:
            apply_theme(ORDER[i])
            self.draw()
            h, w = scr.getmaxyx()
            bw, bh = 54, len(ORDER) + 4
            x, y = max(1, (w - bw) // 2), max(1, (h - bh) // 2)
            fa = self.cp(12) | curses.A_BOLD
            self.box_top(bw, "COLORS", fa, y, x)
            for r in range(1, bh - 1):
                self.put(y + r, x, "│" + " " * (bw - 2) + "│", fa)
            for j, nm in enumerate(ORDER):
                sel = j == i
                at = (self.cp(13) | curses.A_BOLD) if sel else self.cp(11)
                self.put(y + 1 + j, x + 2, ("► " if sel else "  ") + nm.ljust(16) + THEME_NOTES.get(nm, "").ljust(24), at)
                if sw:
                    for k in range(3):
                        self.put(y + 1 + j, x + bw - 8 + k * 2, "██", curses.color_pair(40 + j * 3 + k))
            f = " ↑↓ try   Enter keep   Esc cancel "
            self.put(y + bh - 1, x, "╰" + f.center(bw - 2, "─") + "╯", fa)
            scr.refresh()
            ch = scr.getch()
            if ch == -1:
                continue
            if ch in (curses.KEY_UP, curses.KEY_LEFT):
                i = (i - 1) % len(ORDER)
            elif ch in (curses.KEY_DOWN, curses.KEY_RIGHT, ord("t"), ord("T")):
                i = (i + 1) % len(ORDER)
            elif ch in (10, 13, curses.KEY_ENTER):
                self.theme = ORDER[i]
                save_settings(theme=self.theme)
                if self.tabs:
                    tmux_theme(self.theme)
                self.say("Colors: " + self.theme)
                self.repaint = True
                return
            elif ch in (27, ord("q"), ord("Q")):
                apply_theme(orig)
                self.repaint = True
                return

    def lock_now(self):
        if not lock_has_accounts():
            self.say("No login yet - make one in SYSTEM > Setup Wizard")
            return
        if self.tabs:
            lock_setup_tmux()
            tmux("lock-server")
        else:
            login_screen(self.scr, False)
            curses.noraw()
            curses.cbreak()
            self.scr.timeout(500)
            self.last_key = time.time()
        self.repaint = True

    def cycle_theme(self):
        self.theme = ORDER[(ORDER.index(self.theme) + 1) % len(ORDER)]
        apply_theme(self.theme)
        save_settings(theme=self.theme)
        if self.tabs:
            tmux_theme(self.theme)
        self.say("Colors: " + self.theme)

    def run_inline(self, cmd):
        curses.endwin()
        os.system("clear")
        try:
            subprocess.call(cmd)
        except Exception as e:
            print(e)
            time.sleep(2)
        self.scr.clear()
        curses.doupdate()
        self.repaint = True

    def toggle_wx(self):
        if self.wx.on:
            self.wx.stop()
            self.say("Weather alerts off")
        elif self.watch.sdr:
            friendly = {"readsb": "the aircraft tracker", "gqrx": "Gqrx", "satdump": "SatDump", "satdump-ui": "SatDump", "sdrpp": "SDR++"}
            self.say("The SDR is in use by %s. Turn that off first." % ", ".join(friendly.get(p, p) for p in self.watch.sdr))
        else:
            ok, msg = self.wx.start(wx_alert_freq())
            self.say(msg)

    def toggle_adsb(self):
        on = self.watch.adsb
        others = [p for p in self.watch.sdr if p != "readsb"]      # readsb IS the tracker
        if not on and others:
            self.say("The SDR is in use by %s. Close that first, then turn the tracker on." % ", ".join(others))
            return
        self.watch.adsb = not on
        self.say("Aircraft tracker " + ("turning OFF..." if on else "turning ON..."))

        def job():
            if on:
                quiet(["sudo", "-n", "/usr/bin/systemctl", "disable", "--now", "readsb"])
                quiet(["pkill", "-f", "adsb.Caddyfile"])
                return "Aircraft tracker is OFF"
            r = quiet(["sudo", "-n", "/usr/bin/systemctl", "enable", "--now", "readsb"])
            if not r or r.returncode != 0:
                self.watch.adsb = False
                return "Could not start the tracker (run the ADS-B setup first)"
            return "Aircraft tracker is ON"
        self.in_thread(job)

    def toggle_tak(self):
        on = self.watch.tak
        self.say("TAK server " + ("stopping..." if on else "starting (about a minute)..."))

        def job():
            r = quiet(["sudo", "-n", TAKH, "stop" if on else "start"], timeout=120)
            if not r or r.returncode != 0:
                return "That did not work: " + ((r.stderr.strip()[:60] if r else "") or "error")
            if on:
                self.watch.tak = False
            return "TAK server is OFF" if on else "TAK server is starting"
        self.in_thread(job)

    def in_thread(self, fn):
        def work():
            try:
                self.say(fn())
            except Exception as ex:
                self.say("That did not work: " + str(ex)[:60])
        threading.Thread(target=work, daemon=True).start()

    def open_screen(self, e):
        fn = {"radar": lambda: self.radar_screen("adsb"), "aprsmap": lambda: self.radar_screen("aprs"), "gps": self.gps_screen,
              "log": self.log_screen, "cheat": self.cheat_screen, "map": self.contact_map, "winlink": self.winlink_screen,
              "scan": self.scan_screen, "family": self.family_screen, "power": self.power_screen, "bands": self.privileges_screen,
              "about": self.about_screen, "packets": self.packet_screen, "rptr": self.repeater_screen, "radiosetup": self.radiosetup_screen, "backupcfg": self.backupcfg_screen, "trip": self.trip_screen,
              "battery": self.battery_screen, "remote": self.remote_screen, "ft8": self.ft8_screen, "kb": self.kb_screen, "wspr": self.wspr_screen, "pterm": self.pterm_screen, "cw": self.cw_screen, "howto": self.howto_screen, "lingo": self.lingo_screen, "satstn": self.satstn_screen}[e["a"]]
        if self.tabs:
            cmd = "%s %s --screen %s" % (shlex.quote(sys.executable), shlex.quote(os.path.abspath(__file__)), e["a"])
            r = open_tab(e["tab"], cmd, own=True)
            self.say({"switched": "Switched to the %s tab", "opened": "Opened the %s tab - press Esc there to come back",
                      "failed": "Could not open the %s tab"}[r] % e["tab"])
        else:
            fn()
            self.repaint = True

    def open_prog(self, idx, background=False):
        """Start a terminal program (Direwolf, Paracon, Pat) in its own tab. Returns a short message."""
        e = self.entries[idx]
        running = self.watch.running
        tabs = tab_list() if self.tabs else {}
        if idx in running:
            if self.tabs and e["tab"] in tabs and not background:
                tmux("select-window", "-t", ":" + tabs[e["tab"]])
                return "Switched to the %s tab" % e["tab"]
            return "%s is already running" % nice(e["n"])
        if e.get("digi"):
            busy = [nice(self.entries[i]["n"]) for i in running if self.entries[i].get("digi") and i != idx]
            if busy:
                return "The Digirig is in use by %s. Stop that first." % ", ".join(busy)
        if e["prog"] == "pat" and port_open(pat_port()):
            if self.tabs and "PAT" in tabs and not background:
                tmux("select-window", "-t", ":" + tabs["PAT"])
                return "Switched to the PAT tab"
            return "Pat is already running in the background - use [m] Winlink Mail to read mail"
        note = ""
        if e["prog"] == "paracon" and not any("direwolf" in d for d in self.watch.digi):
            note = " (Paracon needs Packet Mode running)"
        if not e.get("cmd") and e.get("desk"):
            spawn(["gio", "launch", e["desk"]])
            return "Opening %s in its own window%s" % (nice(e["n"]), note)
        if self.tabs:
            if e["tab"] in tabs:
                tmux("kill-window", "-t", ":" + tabs[e["tab"]])
            r = open_tab(e["tab"], e["cmd"], background=background)
            if r == "failed":
                return "Could not open the %s tab" % e["tab"]
            return ("Started %s in the %s tab" % (nice(e["n"]), e["tab"])) + note
        if open_term_window(e["n"], e["cmd"]):
            return "Opening %s in a new window...%s" % (nice(e["n"]), note)
        return "No terminal program found to run %s" % nice(e["n"])

    def start_pat(self):
        i, e = self.entry(name="Pat Winlink")
        if not e or not e.get("cmd"):
            return False
        if self.tabs:
            open_tab("PAT", e["cmd"], background=True)
        else:
            spawn(["bash", "-c", e["cmd"]])
        self.watch.pat = True
        return True

    def toggle_pat(self):
        if not self.watch.pat:
            if self.start_pat():
                self.say("Pat is ON" + (" - its log is in the PAT tab" if self.tabs else "") + "   ([m] opens your mailbox)")
            else:
                self.say("Pat was not found on this laptop")
            return
        self.watch.pat = False
        self.say("Stopping Pat...")

        def job():
            if self.tabs:
                tabs = tab_list()
                if "PAT" in tabs:
                    tmux("kill-window", "-t", ":" + tabs["PAT"])
            quiet(["pkill", "-u", str(os.getuid()), "-x", "pat"])
            import pwd
            unit = "pat@" + pwd.getpwuid(os.getuid()).pw_name
            r = quiet(["systemctl", "is-active", unit])
            if r and r.stdout.strip() in ("active", "activating"):
                quiet(["sudo", "-n", "/usr/bin/systemctl", "disable", "--now", unit])
            else:
                r = quiet(["systemctl", "is-enabled", unit])
                if r and r.stdout.strip() == "enabled":          # stop it coming back at the next boot
                    quiet(["sudo", "-n", "/usr/bin/systemctl", "disable", "--now", unit])
            for _ in range(24):
                if not port_open(pat_port()):
                    self.watch.pat = False
                    return "Pat is OFF"
                time.sleep(0.25)
            self.watch.pat = True
            return "Pat is still running - it was started some other way (run the installer again to allow stopping it)"
        self.in_thread(job)

    def pat_web(self):
        port = pat_port()
        if not port_open(port):
            if not self.start_pat():
                self.say("Pat was not found on this laptop")
                return
            self.say("Starting Pat...")

        def job():
            for _ in range(48):
                if port_open(port):
                    break
                time.sleep(0.25)
            else:
                return "Pat did not start - look at the PAT tab for the reason"
            b = browser()
            if not b:
                return "Pat is running on port %d, but no web browser was found" % port
            spawn([b, "--app=http://localhost:%d/" % port] if ("brave" in b or "chrom" in b) else [b, "http://localhost:%d/" % port])
            return "Opening your Winlink mailbox..."
        self.in_thread(job)

    # ----- Wi-Fi, hotspot, offline library
    def wait_net(self, test, secs=25):
        for _ in range(int(secs * 2)):
            try:
                self.watch.net = read_net(self.watch.net)
            except Exception:
                pass
            if self.watch.net and test(self.watch.net):
                return True
            time.sleep(0.5)
        return False

    def toggle_wifi(self):
        if not NMCLI:
            self.say("Wi-Fi control needs NetworkManager (nmcli), which wasn't found")
            return
        n = self.watch.net or {}
        if not n.get("radio"):
            self.say("Turning Wi-Fi on...")

            def on():
                ok, err = nm_run(["radio", "wifi", "on"])
                if not ok:
                    return "Could not turn Wi-Fi on: " + err[:60]
                self.watch.net = dict(n, radio=True)
                if self.wait_net(lambda x: x.get("ssid"), 20):
                    return "Wi-Fi is ON - connected to %s" % self.watch.net["ssid"]
                return "Wi-Fi is ON (not connected to a network yet)"
            self.in_thread(on)
            return

        def off():
            self.say("Turning Wi-Fi off...")

            def job():
                ok, err = nm_run(["radio", "wifi", "off"])
                if not ok:
                    return "Could not turn Wi-Fi off: " + err[:60]
                self.watch.net = dict(n, radio=False, ap=False, ssid="", ip="", clients=0)
                return "Wi-Fi is OFF"
            self.in_thread(job)
        if n.get("ap"):
            self.confirm = ("Turn Wi-Fi off? That also shuts off the hotspot.", off)
        elif n.get("ssid"):
            self.confirm = ("Turn Wi-Fi off? You'll drop off %s (internet and VNC over Wi-Fi stop)." % n["ssid"], off)
        else:
            off()

    def toggle_hotspot(self):
        if not NMCLI and not os.path.exists(HOTSPOT_ON):
            self.say("Hotspot control needs NetworkManager (nmcli), which wasn't found")
            return
        n = self.watch.net or {}
        if n.get("ap"):
            c = n.get("clients", 0)
            if c:
                self.confirm = ("Turn the hotspot off? %d connected device%s will drop off." % (c, "" if c == 1 else "s"), self.hotspot_off)
            else:
                self.hotspot_off()
        elif n.get("ssid"):
            self.confirm = ("Turn the hotspot on? The laptop leaves %s while it's on (internet and VNC over Wi-Fi stop)." % n["ssid"],
                            self.hotspot_on)
        else:
            self.hotspot_on()

    def hotspot_on(self):
        self.say("Starting the hotspot...")

        def job():
            if NMCLI and not (self.watch.net or {}).get("radio"):
                nm_run(["radio", "wifi", "on"])
                time.sleep(3)
            err = ""
            if os.path.exists(HOTSPOT_ON):                          # your own script, same as the desktop icon
                r = quiet(["bash", HOTSPOT_ON], timeout=60)
                err = ((r.stderr or r.stdout).strip().splitlines() or [""])[-1] if r and r.returncode else ""
            if NMCLI and not self.wait_net(lambda x: x.get("ap"), 8 if os.path.exists(HOTSPOT_ON) else 0.5):
                name = hotspot_conn()
                if not name:
                    return "No hotspot is set up on this laptop yet" + (" (%s)" % err[:50] if err else "")
                ok, err = nm_run(["connection", "up", name], timeout=60)
                if not ok or not self.wait_net(lambda x: x.get("ap"), 15):
                    return "The hotspot did not start: " + (err or "no answer")[:60]
            net = self.watch.net or {}
            lib = ("   library: http://%s:%d" % (net.get("ip"), kiwix_port(self.watch.kiwix_args))) if self.watch.kiwix and net.get("ip") else ""
            return "Hotspot is ON - %s%s%s" % (net.get("ssid") or "", (" at " + net["ip"]) if net.get("ip") else "", lib)
        self.in_thread(job)

    def hotspot_off(self):
        self.say("Stopping the hotspot...")

        def job():
            name = (self.watch.net or {}).get("conn")
            if os.path.exists(HOTSPOT_OFF):
                quiet(["bash", HOTSPOT_OFF], timeout=60)
            if NMCLI and not self.wait_net(lambda x: not x.get("ap"), 8 if os.path.exists(HOTSPOT_OFF) else 0.5):
                ok, err = nm_run(["connection", "down", name or hotspot_conn() or "Hotspot"], timeout=30)
                if not ok or not self.wait_net(lambda x: not x.get("ap"), 10):
                    return "The hotspot did not stop: " + (err or "no answer")[:60]
            if self.wait_net(lambda x: x.get("ssid"), 15):
                return "Hotspot is OFF - Wi-Fi is back on %s" % self.watch.net["ssid"]
            return "Hotspot is OFF"
        self.in_thread(job)

    def library(self):
        if self.watch.kiwix:
            self.confirm = ("Offline Library is ON.   O or Enter = open it    F = turn it off",
                            {"o": self.library_open, "enter": self.library_open, "f": self.library_off})
            return
        self.say("Starting the Offline Library...")

        def job():
            started, opens = kiwix_start()
            if not started:
                return "Kiwix was not found (no ~/zim/launch-library.sh and no kiwix-serve with ZIM files)"
            port = kiwix_port()
            for _ in range(60):
                if port_open(port):
                    break
                time.sleep(0.5)
            else:
                return "The library did not start - see ~/.cache/gobag.log"
            self.watch.kiwix = True
            if not opens:
                self.open_url("http://localhost:%d/" % port)
            net = self.watch.net or {}
            return "Offline Library is ON" + ("   phones on the hotspot: http://%s:%d" % (net["ip"], port) if net.get("ap") and net.get("ip") else "")
        self.in_thread(job)

    def library_open(self):
        self.open_url("http://localhost:%d/" % kiwix_port(self.watch.kiwix_args))
        self.say("Opening the Offline Library...")

    def library_off(self):
        quiet(["pkill", "-u", str(os.getuid()), "-f", "kiwix-serve"])
        self.say("Stopping the Offline Library...")

        def job():
            port = kiwix_port(self.watch.kiwix_args)
            for _ in range(20):
                if not port_open(port):
                    self.watch.kiwix, self.watch.kiwix_args = False, None
                    return "Offline Library is OFF"
                time.sleep(0.25)
            return "The library is still running - it may have been started by another user or a service"
        self.in_thread(job)

    def open_url(self, url):
        b = browser()
        if b:
            spawn([b, "--app=" + url] if ("brave" in b or "chrom" in b) else [b, url])

    def update_check(self, ask):
        """Runs in a thread. Finds a newer release and asks whether to install it."""
        try:
            r = check_for_update()
        except Exception as ex:
            return "Couldn't check for updates: " + net_reason(ex)
        if not r:
            return "You have the newest version (%s)" % VERSION
        if ask:
            self.confirm = ("Go Bag Command %s is out (you have %s). Install it now? Y = yes" % (r["version"], VERSION),
                            lambda: self.in_thread(lambda: self.install_update(r)))
            self.repaint = True
            return "What's new: " + r["page"]
        return "Go Bag Command %s is out: SYSTEM > Update Go Bag Command" % r["version"]

    def install_update(self, r):
        """Runs in a thread. Downloads and checks the new installer, then runs it in its own terminal window.
        It can't run in a Go Bag tab: the installer closes Go Bag Command first so the new version starts fresh."""
        self.say("Downloading Go Bag Command %s..." % r["version"])
        try:
            path = download_update(r)
        except Exception as ex:
            return "Update download failed: " + (net_reason(ex) if hasattr(ex, "reason") or isinstance(ex, OSError) else str(ex)[:70])
        cmd = ("echo 'Updating Go Bag Command %s to %s. Your settings and logbook are kept.'; echo; bash %s; echo; "
               "echo 'When it says Done, open Go Bag Command again from the desktop icon.'" % (VERSION, r["version"], shlex.quote(path)))
        if open_term_window("Go Bag Command update", cmd):
            return "The update opened in its own window. Go Bag Command closes while it installs."
        kitty = shutil.which("kitty")
        if kitty:
            spawn([kitty, "--title", "Go Bag Command update", "bash", "-c", cmd + "; read -p 'Press Enter to close this window ' x"])
            return "The update opened in its own window. Go Bag Command closes while it installs."
        return "Downloaded. To install, quit Go Bag Command and run:  bash " + path

    def open_terminal(self):
        if self.tabs:
            r = open_tab("TERMINAL", "cd ~; exec bash", own=True)
            self.say("Opened a Terminal tab - type exit there to close it" if r == "opened" else "Switched to the TERMINAL tab")
        else:
            self.run_inline(["bash", "-c", "echo 'Terminal - type exit to come back to Go Bag Command'; cd ~; exec %s" % SHELL])

    def kill_session(self):
        tmux("kill-session")

    def exit_app(self):
        """Returns False when the menu should close."""
        if not self.tabs:
            return False
        others = [n for n in tab_list() if n != "MENU"]
        if others:
            self.confirm = ("Exit and close every tab (%s)?" % ", ".join(others), self.kill_session)
            return True
        self.kill_session()
        return False

    def activate(self, ei):
        e = self.entries[ei]
        if not e["ok_"]:
            if PUBLIC and e["n"] in ("APRS Mode (Direwolf)", "Packet Mode (Direwolf)") and radio_setup_needed():
                self.say("Radio Setup has to be done first: press Y then 6. It sets up Direwolf for APRS and Packet.")
            else:
                self.say(nice(e["n"]) + " was not found on this laptop")
            return True
        k = e["k"]
        try:
            if k == "desk":
                spawn(["gio", "launch", e["path"]])
                self.say("Opening " + e["n"] + "...")
            elif k == "url":
                b = browser()
                spawn([b, "--app=" + e["u"]] if "brave" in b or "chrom" in b else [b, e["u"]])
                self.say("Opening " + e["n"] + "...")
            elif k == "sh":
                spawn(["bash", e["p"]])
                self.say("Opening " + e["n"] + "...")
            elif k == "bg":
                spawn(e["c"])
                self.say("Opening " + e["n"] + "...")
            elif k == "tab" and e.get("tg") == "pat":
                self.toggle_pat()
            elif k == "tab":
                self.say(self.open_prog(ei))
            elif k == "screen":
                self.open_screen(e)
            elif k == "special":
                a = e["a"]
                if a == "theme":
                    self.pick_theme()
                elif a == "crt":
                    self.crt = not self.crt
                    save_settings(crt=self.crt)
                    self.say("CRT scan lines " + ("on" if self.crt else "off"))
                elif a == "adsb":
                    self.toggle_adsb()
                elif a == "tak":
                    self.toggle_tak()
                elif a == "patweb":
                    self.pat_web()
                elif a == "aprsmsg":
                    self.aprsmsg_screen()
                    self.repaint = True
                elif a == "wifi":
                    self.toggle_wifi()
                elif a == "hotspot":
                    self.toggle_hotspot()
                elif a == "library":
                    self.library()
                elif a == "saver":
                    self.saver_on = not self.saver_on
                    save_settings(saver=self.saver_on)
                    lock_setup_tmux()
                    self.say("Auto lock " + ("ON - locks after 5 idle minutes" if self.saver_on else "OFF"))
                elif a == "setup":
                    self.setup_wizard(False)
                elif a == "progupdate":
                    self.say("Checking GitHub for a newer Go Bag Command...")
                    self.in_thread(lambda: self.update_check(True))
                elif a == "updcheck":
                    on = not settings().get("upd_auto", True)
                    save_settings(upd_auto=on)
                    self.say("Daily update check " + ("ON - you'll see a note here when a new version is out" if on else "OFF"))
                elif a == "saversnow":
                    self.lock_now()
                elif a == "exit":
                    return self.exit_app()
                elif a == "minimize":
                    self.say(minimize_window())
                elif a == "browser":
                    self.say(open_default_browser())
                elif a == "shell":
                    self.open_terminal()
                elif a == "reboot":
                    self.confirm = ("Restart the laptop now?", lambda: quiet(["systemctl", "reboot"]))
                elif a == "poweroff":
                    self.confirm = ("Shut down the laptop now?", lambda: quiet(["systemctl", "poweroff"]))
                elif a == "emergency":
                    self.emergency()
                elif a == "jokealarm":
                    self.joke_alarm()
                elif a == "fieldday":
                    self.fieldday_screen()
                elif a == "wx":
                    self.toggle_wx()
                elif a == "backup":
                    self.say("Backing up...")
                    self.in_thread(do_backup)
                elif a == "update":
                    self.say("Downloading satellite orbits and band conditions...")

                    def job():
                        self.watch.update_tle(True)
                        sat = self.watch.tle_note.replace("Satellite data ", "").replace("Could not update satellite data - ", "FAILED, ")
                        try:
                            self.watch.solar = fetch_solar()
                            band = "updated" if self.watch.solar.get("sfi") else "FAILED, no numbers came back"
                        except Exception as ex:
                            band = "FAILED, " + net_reason(ex)
                        mp = ""
                        try:
                            if PUBLIC and (not os.path.exists(MAPDATA_FILE) or time.time() - os.path.getmtime(MAPDATA_FILE) > 180 * 86400):
                                mp = "   " + build_mapdata().replace("Map data: ", "Maps: ")
                        except Exception:
                            pass
                        return "Satellites: %s.   Bands: %s.%s" % (sat, band, mp)
                    self.in_thread(job)
        except Exception as ex:
            self.say("Error: " + str(ex)[:60])
        return True

    def move(self, dy, dx, w):
        cols = self.columns(w)
        ci = next(i for i, c in enumerate(cols) if self.sel in c)
        mine = [i for i in cols[ci] if self.entries[i]["t"] == "i"]
        if dy:
            self.sel = mine[(mine.index(self.sel) + dy) % len(mine)]
        elif dx and len(cols) > 1:
            p = mine.index(self.sel)
            nci = (ci + dx) % len(cols)
            other = [i for i in cols[nci] if self.entries[i]["t"] == "i"]
            self.sel = other[min(p, len(other) - 1)]

    def loop(self):
        try:                                             # contacts logged in WSJT-X land in the logbook automatically
            self.book = Logbook()
            self.wsjtx = WsjtxListener(self.book, self.say)
            self.wsjtx.start()
        except Exception as ex:
            self.book, self.wsjtx = None, None
            self.say("Logbook problem: %s" % str(ex)[:60])
        try:
            lock_setup_tmux()
        except Exception:
            pass
        try:                                             # APRS messages arrive whenever APRS Mode is running
            self.am = AprsMessenger()
        except Exception:
            self.am = None
        st = settings()
        lb = st.get("last_backup")
        if backup_due(st):
            spawn([sys.executable, os.path.abspath(__file__), "--backup"])
        if PUBLIC and st.get("upd_auto", True) and time.time() - st.get("upd_last", 0) > UPD_EVERY:
            def quiet_check():
                try:
                    r = check_for_update()
                except Exception:
                    return                               # no internet etc.: stay quiet, try again next start
                if r:
                    self.say("Go Bag Command %s is out (you have %s): SYSTEM > Update Go Bag Command" % (r["version"], VERSION))
            threading.Thread(target=quiet_check, daemon=True).start()

        self.wxnow.start(self.watch)
        while True:
            try:
                self.battery_watch()
            except Exception:
                pass
            self.draw()
            h, w = self.scr.getmaxyx()
            ch = self.scr.getch()
            if ch == -1:
                if self.saver_on and not self.tabs and lock_has_accounts() and time.time() - self.last_key > LOCK_IDLE and not self.confirm:
                    self.lock_now()                      # (with tabs, the tab system does the idle lock for every tab)
                continue
            self.last_key = time.time()
            if ch in (curses.KEY_RESIZE, 12):            # resize or Ctrl+L = redraw everything
                if ch == 12:
                    GFX.sent = {}                        # (and send the picture data again, in case the terminal lost it)
                self.repaint = True
                continue
            if self.confirm:
                fn, self.confirm = self.confirm[1], None
                self.repaint = True
                if isinstance(fn, dict):
                    pick = fn.get(chr(ch).lower()) if 32 < ch < 127 else fn.get("enter") if ch in (10, 13, curses.KEY_ENTER) else None
                    if pick:
                        pick()
                    continue
                if ch in (ord("y"), ord("Y")):
                    self.say("Please wait...")
                    fn()
                    if fn == self.kill_session:
                        return
                continue
            if ch == 27:
                if not self.tabs:
                    return
                continue
            if ch == 9 and self.tabs:
                tmux("next-window")
            elif ch == curses.KEY_UP:
                self.move(-1, 0, w)
            elif ch == curses.KEY_DOWN:
                self.move(1, 0, w)
            elif ch == curses.KEY_LEFT:
                self.move(0, -1, w)
            elif ch == curses.KEY_RIGHT:
                self.move(0, 1, w)
            elif ch in (curses.KEY_ENTER, 10, 13):
                if not self.activate(self.sel):
                    return
            elif 32 < ch < 127:
                c = chr(ch).lower()
                cur = self.entries[self.sel]["s"] if self.sel is not None else -1
                if c.isdigit():                          # a number opens that item in the section you're in
                    for i in self.items:
                        if self.entries[i]["s"] == cur and self.entries[i]["hot"] == c:
                            self.sel = i
                            if not self.activate(i):
                                return
                            break
                elif c == "m":                           # M = minimize to the desktop, W = web browser (from anywhere in the menu)
                    self.say(minimize_window())
                elif c == "w":
                    self.say(open_default_browser())
                elif c == "x" and radio_nag_visible():
                    save_settings(radio_nag_off=True)
                    self.say("Note hidden. Radio Setup stays red in the menu until it is done.")
                elif c == "q":                           # Q still exits, like always
                    i = next((i for i in self.items if self.entries[i].get("a") == "exit"), None)
                    if i is not None:
                        self.sel = i
                        if not self.activate(i):
                            return
                else:                                    # a letter jumps to that section
                    first = next((i for i in self.items if self.entries[i]["sk"] == c), None)
                    if first is not None:
                        self.sel = first
                        sec = self.entries[first]
                        names = [self.entries[i] for i in self.items if self.entries[i]["s"] == sec["s"]]
                        self.say("%s:  press 1-%s" % (next(e["n"] for e in self.entries if e["t"] == "h" and e["s"] == sec["s"]),
                                                     names[-1]["hot"]))


class HdrWin:
    """The screen area below an HRL header band. The screens draw on it as if it were the whole terminal."""

    def __init__(self, root, hh):
        self.root, self.hh = root, hh
        h, w = root.getmaxyx()
        self.win = curses.newwin(max(1, h - hh), w, hh, 0)
        self.win.keypad(True)
        self.win.timeout(500)                       # same wait as the main screen
        self.size = (h, w)

    def getmaxyx(self):
        h, w = self.root.getmaxyx()
        if (h, w) != self.size:
            self.size = (h, w)
            try:
                self.win.resize(max(1, h - self.hh), w)
                self.win.mvwin(self.hh, 0)
            except curses.error:
                pass
        return self.win.getmaxyx()

    def __getattr__(self, n):
        return getattr(self.win, n)


APP_INFO = {   # what each screen is, in one line (shown under its name)
    "radar_screen": ("Live aircraft from your ADS-B receiver, plotted around you", None),
    "gps_screen": ("Your GPS fix, satellites and grid square", None),
    "log_screen": ("Your contact logbook: log QSOs, look them up, export", None),
    "satstn_screen": ("Satellite passes, a sky view of each, and what to hear", lambda s: (
        "NEXT PASS  %s %d°  in %s" % (short(s.watch.passes[0]["sat"]), s.watch.passes[0]["el"], hm(max(0, s.watch.passes[0]["aos"] - time.time())))
        if s.watch.passes else None)),
    "lingo_screen": ("Q codes, CW shorthand and everyday ham talk, in plain English", None),
    "howto_screen": ("How to get around Go Bag Command and use its main screens", None),
    "cheat_screen": ("Quick reference for 10 m digital modes and where to find them", None),
    "contact_map": ("The contacts in your logbook, plotted on a map", None),
    "winlink_screen": ("Read and send Winlink email over the radio", None),
    "scan_screen": ("Sweep the airwaves with your SDR: spectrum and waterfall", None),
    "family_screen": ("Your family emergency plan, ready to read and edit", None),
    "power_screen": ("Work out battery runtime and the solar you need", None),
    "privileges_screen": ("What your license lets you transmit on any band", None),
    "about_screen": ("Version, contact and copyright", None),
    "packet_screen": ("Watch packet radio traffic with the SDR, receive only", None),
    "repeater_screen": ("The repeaters closest to you, ready to program", None),
    "backupcfg_screen": ("Choose where and when Go Bag Command backs up", None),
    "radiosetup_screen": ("Set up your radio interface, APRS, Packet and the Wi-Fi hotspot", None),
    "trip_screen": ("Plan a route and load the repeaters along it into your radio", None),
    "battery_screen": ("Laptop battery and power status", None),
    "remote_screen": ("Remote access to this laptop from your phone or computer", None),
    "wspr_screen": ("Listen for WSPR beacons from around the world and decode them", None),
    "kb_screen": ("Send and receive PSK31, PSK63 and RTTY keyboard modes with your radio and sound card", None),
    "ft8_screen": ("Make FT8 digital contacts using your radio and sound card", None),
    "cw_screen": ("Decode Morse code off the air into plain English and send replies", None),
    "pterm_screen": ("Talk to other packet stations through Direwolf", None),
    "aprsmsg_screen": ("Send and read APRS text messages", None),
    "fieldday_screen": ("Field Day rules and quick reference", None),
    "sats_screen_unused": ("Upcoming satellite passes over your location", lambda s: (
        "NEXT PASS  %s %d°  in %s" % (short(s.watch.passes[0]["sat"]), s.watch.passes[0]["el"], hm(max(0, s.watch.passes[0]["aos"] - time.time())))
        if s.watch.passes else None)),
}
HDR_H = 5


# every screen we built wears an "HRL ..." title, and (with the Kitty terminal) a header band with the badge
def _title_screens():
    import functools
    titles = {"gps_screen": "GPS Status", "log_screen": "Logbook", "cheat_screen": "Digital Modes Info", "howto_screen": "Instructions", "lingo_screen": "Q Codes & Lingo", "satstn_screen": "Satellite Station",
              "contact_map": "Contact Map", "winlink_screen": "Winlink Mail", "scan_screen": "SDR Receiver",
              "family_screen": "Family Emergency Plan", "power_screen": "Battery & Solar Calc",
              "privileges_screen": "Can I Transmit Here?", "about_screen": "About", "packet_screen": "SDR Packet Monitor", "pterm_screen": "Packet Terminal", "cw_screen": "CW Station",
              "repeater_screen": "Repeaters Near Me", "backupcfg_screen": "Backup Setup", "radiosetup_screen": "Radio Setup", "trip_screen": "Repeater Trip Planner",
              "battery_screen": "Battery Monitor", "remote_screen": "Remote Access", "ft8_screen": "FT8 / FT4 Station", "kb_screen": "PSK31 / RTTY Station", "wspr_screen": "WSPR Receiver",
              "aprsmsg_screen": "APRS Messages", "fieldday_screen": "Field Day Info", "sats_screen": "Satellite Passes",
              "emergency": "Emergency Mode",
              "radar_screen": lambda args: "APRS Map" if (args and args[0] == "aprs") else "Aircraft Radar"}
    for name, t in titles.items():
        fn = getattr(App, name, None)
        if fn is None:
            continue

        def wrap(fn=fn, t=t):
            @functools.wraps(fn)
            def inner(self, *a, **k):
                old = getattr(self, "title", None)
                name = "HRL " + (t(a) if callable(t) else t)
                self.title = name
                info = APP_INFO.get(fn.__name__)
                if fn.__name__ == "radar_screen" and a and a[0] == "aprs":
                    info = ("Stations heard on APRS, plotted on a map around you", None)
                if fn.__name__ == "radar_screen" and not (a and a[0] == "aprs"):
                    info = APP_INFO["radar_screen"]
                root = self.scr
                use = bool(info) and not getattr(self, "hdr", None) and GFX.on()
                if use:
                    h_, w_ = root.getmaxyx()
                    use = h_ >= 30 and w_ >= 80
                if use:
                    self.hdr = dict(name=name, desc=info[0], extra=info[1], root=root, hh=HDR_H)
                    self.scr = HdrWin(root, HDR_H)
                    self.repaint = True
                try:
                    return fn(self, *a, **k)
                finally:
                    self.title = old
                    if use:
                        self.hdr = None
                        self.scr = root
                        GFX.pending = []
                        GFX.flush()
                        root.erase()
                        root.touchwin()
                        self.repaint = True
            return inner
        setattr(App, name, wrap())


_title_screens()


def main(scr):
    app = App(scr)
    mode = None
    if "--screen" in sys.argv:
        i = sys.argv.index("--screen")
        mode = sys.argv[i + 1] if i + 1 < len(sys.argv) else None
    if mode:
        app.tabscreen = app.tabs
        {"radar": lambda: app.radar_screen("adsb"), "aprsmap": lambda: app.radar_screen("aprs"),
         "gps": app.gps_screen, "log": app.log_screen, "cheat": app.cheat_screen, "map": app.contact_map,
         "winlink": app.winlink_screen, "scan": app.scan_screen, "family": app.family_screen, "power": app.power_screen,
         "bands": app.privileges_screen, "about": app.about_screen, "packets": app.packet_screen, "rptr": app.repeater_screen, "radiosetup": app.radiosetup_screen, "backupcfg": app.backupcfg_screen, "trip": app.trip_screen,
         "battery": app.battery_screen, "remote": app.remote_screen, "ft8": app.ft8_screen, "kb": app.kb_screen, "wspr": app.wspr_screen, "pterm": app.pterm_screen, "cw": app.cw_screen, "howto": app.howto_screen, "lingo": app.lingo_screen, "satstn": app.satstn_screen}.get(mode, lambda: None)()
        return
    if PUBLIC and not settings().get("setup_done"):
        app.setup_wizard(True)
    if PUBLIC:
        backup_apply_schedule()
    if "--noboot" not in sys.argv:
        app.boot()
    app.loop()


if __name__ == "__main__":
    if "--minimize" in sys.argv:
        print(minimize_window())
        sys.exit(0)
    if "--reset-password" in sys.argv:
        sys.exit(reset_password_cli())
    if "--lock" in sys.argv:
        sys.exit(run_lock("--boot" in sys.argv))
    if "--build-mapdata" in sys.argv:
        print(build_mapdata())
        sys.exit(0)
    if "--setup-offline-map" in sys.argv:
        print(setup_offline_map())
        sys.exit(0)
    if "--trip-plan" in sys.argv or "--hearham-test" in sys.argv:
        sys.exit(trip_cli(sys.argv))
    if "--backup" in sys.argv:
        try:
            print(do_backup())
        except Exception as ex:
            print("Backup failed:", ex)
            sys.exit(1)
        sys.exit(0)
    # Anything a helper program prints goes to the log file, never onto the screen.
    real_err = os.dup(2)
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        os.dup2(os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644), 2)
    except OSError:
        pass
    signal.signal(signal.SIGINT, lambda *a: None)       # Ctrl+C won't kill the menu by accident
    try:
        curses.wrapper(main)
    except Exception:
        tb = traceback.format_exc()
        try:
            open(LOG, "a").write(time.strftime("%Y-%m-%d %H:%M:%S ") + tb)
        except OSError:
            pass
        os.write(real_err, ("\nGo Bag Command hit an error:\n%s\n(also saved in ~/.cache/gobag.log)\n" % tb).encode())
        sys.exit(1)
