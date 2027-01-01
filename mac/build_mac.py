#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Makes gobag-mac-setup.sh from the same gobag.py the Linux edition uses.

    python3 mac/build_mac.py [--src FOLDER_WITH_gobag.py] [--out FOLDER]

gobag.py itself is never changed. The Mac copy gets one hook (the Mac layer, gobag_mac.py) and Mac wording in place of
Linux advice. If a piece of text this looks for is gone, it stops and says which, so nothing is missed quietly."""
import argparse, base64, hashlib, os, re, struct, subprocess, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = "/dev/cu.usbserial-0001"
AGAIN = "run the Go Bag installer again"

# (Linux text, Mac text, how many times it must appear; 0 = one or more)
TEXT = [
    ('name = "gobag-public-setup.sh"', 'name = "gobag-mac-setup.sh"', 1),
    ('for base in ("/media/" + user, "/run/media/" + user):', 'for base in ("/Volumes",):', 1),
    ('or "node_modules" in n or', 'or "node_modules" in n or re.match(r"gobag/(venv|chirp-venv|cwtool-venv|cwtool|macbin|bin|run)(/|$)", n) or', 1),
    ('it["ok_"] = bool(shutil.which("systemctl"))', 'it["ok_"] = os.path.exists(GB + "/bin/readsb")', 1),
    ('if "USB Audio Device" in l and "[ALSA]" in l]', 'if is_digirig(l)]', 1),
    ('f(r"^ADEVICE\\s+(\\S+)")', 'f(r"^ADEVICE\\s+(.+)$")', 1),
    ('"Radio address (like 38:D2:00:12:34:56)"', '"Radio address (the long ID the Mac shows after a scan)"', 1),
    ('python3 ~/gobag/gobag.py', '~/gobag/gobag', 0),
    ('sudo apt install multimon-ng rtl-sdr', AGAIN, 1),
    ("sudo apt install rtl-sdr", AGAIN, 1),
    ("sudo apt install python3-bleak", AGAIN, 0),
    ("sudo apt install satdump", AGAIN, 1),
    ("install pulseaudio-utils", AGAIN, 0),
    ("the audio tools may be missing. In a terminal:  sudo apt install alsa-utils", "look for it in the Audio MIDI Setup app, and allow the microphone for kitty in System Settings > Privacy & Security", 1),
    ("(Your account must also be in the dialout group: the installer does this, then log out and back in once.)", "(Some cables need their maker's Mac driver. A Digirig doesn't.)", 1),
    ("this account isn't allowed to use serial ports. Run:  sudo usermod -aG dialout $USER  then log out and back in", "macOS didn't allow that serial port", 1),
    (" Is your user in the dialout group?", "", 2),
    ("/dev/ttyUSB0", PORT, 0),
    ("and run  alsamixer  to lower the capture level", "and lower the input level in the Audio MIDI Setup app", 1),
    ("(pactl is missing) ", "", 1),
    ("run  sudo systemctl restart bluetooth  and try again", "turn Bluetooth off and on in the menu bar and try again", 1),
    ("Still stuck? Press F (Fix pairing) with the radio in pairing mode: this computer forgets the radio and pairs it fresh.",
     "Still stuck? In System Settings > Bluetooth, forget the radio, put it in pairing mode, and press C again.", 1),
    ("Is Bluetooth on?  bluetoothctl power on", "Is Bluetooth on, and may kitty use it? System Settings > Privacy & Security > Bluetooth", 1),
    ('"WI-FI  n/a (no nmcli)"', '"WI-FI  n/a"', 1),
    ("open Go Bag Command again from the desktop icon", "open Go Bag Command again", 1),
    ("Go Bag Command runs on any Debian or Ubuntu based Linux laptop.", "This is the Mac edition of Go Bag Command. On a MacBook, hold fn for the F keys.", 1),
    ("NETWORK then Hotspot Name & Password makes your Wi-Fi hotspot.", "A Mac's hotspot is Internet Sharing, in System Settings.", 1),
    ("Starts or stops your hotspot (set its name and password with Hotspot Name & Password, just below). While it is on, this laptop is not on your other Wi-Fi.",
     "Opens the Mac's Internet Sharing page, where the hotspot is switched on. macOS doesn't let programs switch it.", 1),
    ("Shows whether remote desktop is ready. Optional: it needs xrdp and x11vnc, which are not installed by default.", "Shows whether the Mac's Screen Sharing is on, and opens its settings.", 1),
    ('["Audio Mixer", "Opens the sound volume panel (PulseAudio)."]', '["Audio MIDI Setup", "Opens the Mac\'s sound device levels."]', 1),
    ('          ["QSSTV", "Opens QSSTV to send and receive slow-scan TV pictures. Optional: the installer asks."],\n', '', 1),
    ('          ["Meshy", "A MeshCore mesh-radio app (MeshCore only, not Meshtastic). Optional and installed separately; the line stays grey until it is."],\n',
     '          ["MeshCore", "The official MeshCore app, for MeshCore radios (not Meshtastic). Optional: the installer asks."],\n', 1),
    ('"SatDump, Meshy, Mesh Client"', '"SatDump, MeshCore, Mesh Client"', 1),
    ('["pavucontrol capture slider", "100% (leave it)"]', '["Audio MIDI Setup input level", "Start near the middle"]', 1),
    ("In `alsamixer`, press F6 to pick the Digirig, then F3 for playback. Start the output near 25–30% ", "Open `Audio MIDI Setup`, pick the Digirig and its Output tab. Start the level near 25–30% ", 1),
    ("Audio: Input is the Digirig's `alsa_input.usb-C-Media...mono-fallback`, not a `.monitor` source. ", "Audio: Input is the Digirig, usually called `USB Audio Device` or `USB PnP Sound Device`. ", 1),
    ("Output is the Digirig's `alsa_output.usb-C-Media...analog-stereo`, not the laptop's built-in sound.", "Output is that same device, not the Mac's own speakers.", 1),
    ("Audio: use PulseAudio, then run `pavucontrol` and set both Fldigi streams to the Digirig ", "Audio: use PortAudio, and pick the Digirig for both Capture and Playback.", 1),
    ('\n                "(Recording: USB Audio Device Mono; Playback: USB Audio Device Analog Stereo).",', ',', 1),
    ("Input device is the Digirig's `alsa_input` entry, not a `.monitor`. Radio volume ", "Input device is the Digirig, not the Mac's own microphone. Radio volume ", 1),
    ("The output stream is on Built-in Audio. Change it to the USB Audio ", "The output is the Mac's own speakers. Change it to the USB Audio ", 1),
    ('"Device in `pavucontrol`."', '"Device in the program\'s audio settings."', 1),
    ('("js8call", HOME + "/.local/share/JS8Call/*.adi")]', '("js8call", HOME + "/Library/Application Support/JS8Call/*.adi")]', 1),
    ("It needs Bluetooth turned on and the python3-bleak package for Bluetooth, and NetworkManager (nmcli) for Wi-Fi. ",
     "For Wi-Fi, macOS wants Location permission first: System Settings > Privacy & Security > Location Services, then switch on Python and kitty. For Bluetooth, a Mac shows an ID it makes up instead of each device's address, and it may hide some trackers. ", 1),
    ("Linux's own automatic reconnect is handled for you.", "The first time, macOS may ask to pair: say yes.", 1),
]
HOOK = ("# ---- Mac edition: swap in the Mac versions of everything that talks to the operating system (see gobag_mac.py) ----\n"
        "import gobag_mac\ngobag_mac.install(globals())\n_title_screens()\n")


def mac_source(src):
    missing = []
    for old, new, n in TEXT:
        have = src.count(old)
        if have == 0 or (n and have != n):
            missing.append("found %d times, expected %s: %s" % (have, n or "1 or more", old[:90].strip()))
        src = src.replace(old, new)
    if src.count("\n_title_screens()\n") != 1:
        missing.append("the line  _title_screens()  (where the Mac layer goes in)")
    if missing:
        sys.exit("gobag.py has changed. Fix these lines in the TEXT table of mac/build_mac.py:\n  " + "\n  ".join(missing))
    return src.replace("\n_title_screens()\n", "\n" + HOOK)


def png(size, draw):
    raw = b"".join(b"\0" + bytes(draw(x, y)[k] for x in range(size) for k in range(4)) for y in range(size))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


LETTERS = {"G": ["01110", "10000", "10111", "10001", "01110"], "O": ["01110", "10001", "10001", "10001", "01110"], "B": ["11110", "10001", "11110", "10001", "11110"],
           "A": ["01110", "10001", "11111", "10001", "10001"], "_": ["00000", "00000", "00000", "00000", "11111"]}


def icon():
    """The black, green and blue GO BAG_ badge as a Mac icon file (256 and 512 pixels), drawn as chunky pixels."""
    green, blue, black, clear = (47, 220, 79, 255), (58, 160, 255, 255), (0, 0, 0, 255), (0, 0, 0, 0)

    def at(size):
        u = size / 64.0

        def word(text, top, scale, color, x, y):
            w = len(text) * 6 * scale - scale
            cx, cy = (x - (64 - w) / 2) / scale, (y - top) / scale
            if 0 <= cy < 5 and 0 <= cx < w / scale and int(cx) % 6 < 5:
                return color if LETTERS[text[int(cx) // 6]][int(cy)][int(cx) % 6] == "1" else None
            return None

        def draw(px, py):
            x, y = (px + 0.5) / u, (py + 0.5) / u
            dx, dy = max(14 - x, x - 50, 0), max(14 - y, y - 50, 0)
            d = (dx * dx + dy * dy) ** 0.5
            if d > 10:
                return clear
            if 7 < d <= 8.6:
                return green
            return word("GO", 17, 3, green, x, y) or word("BAG_", 37, 1.6, blue, x, y) or black
        return draw
    parts = b"".join(t + struct.pack(">I", len(p) + 8) + p for t, p in ((b"ic08", png(256, at(256))), (b"ic09", png(512, at(512)))))
    return b"icns" + struct.pack(">I", len(parts) + 8) + parts


def heredoc(name, text, n):
    tag = "GBCMAC_%d_EOF" % n
    if ("\n" + text).find("\n" + tag + "\n") >= 0:
        sys.exit("the end marker %s is inside %s" % (tag, name))
    return "cat > \"$DIR/%s\" <<'%s'\n%s%s\n" % (name, tag, text if text.endswith("\n") else text + "\n", tag)


def between(text, start, end):
    i = text.index(start) + len(start)
    return text[i:text.index(end, i)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=os.path.dirname(HERE))
    ap.add_argument("--out")
    a = ap.parse_args()
    out = a.out or a.src
    read = lambda *p: open(os.path.join(*p), encoding="utf-8").read()
    gobag = read(a.src, "gobag.py")
    version = re.search(r'^VERSION = "([^"]+)"', gobag, re.M).group(1)
    linux = read(a.src, "gobag-public-setup.sh")
    mac = mac_source(gobag)
    compile(mac, "gobag.py (Mac)", "exec")
    tmux = between(linux, "<<'TMUXEOF'\n", "TMUXEOF\n").replace("python3 $HOME/gobag/gobag.py --minimize", "$HOME/gobag/gobag --minimize")
    if "gobag/gobag --minimize" not in tmux:
        sys.exit("tmux.conf in the Linux installer has changed: the --minimize line wasn't found")
    credits = read(a.src, "THIRD-PARTY-NOTICES.md").rstrip() + (
        "\n\n## Also used by the Mac edition\n\nMacPorts (BSD), PortAudio (MIT) through python-sounddevice (MIT), pySerial (BSD), Bleak (MIT) with PyObjC (MIT), NumPy (BSD), "
        "readsb (GPL-3.0-or-later), CHIRP (GPL-3.0) with wxPython (wxWindows Library Licence). The installer downloads them from their own projects.\n")
    files = [("gobag.py", mac), ("gobag_mac.py", read(HERE, "gobag_mac.py")), ("macaudio.py", read(HERE, "macaudio.py")),
             ("radio_ble.py", read(a.src, "radio_ble.py")), ("radio_audio.py", read(a.src, "radio_audio.py")),
             ("sentry_scanner.py", read(a.src, "sentry_scanner.py")), ("sentry_rules.json", read(a.src, "sentry_rules.json")),
             ("tmux.conf", tmux), ("gfx-clear.sh", between(linux, "<<'GCEOF'\n", "GCEOF\n")),
             ("docs/README.md", read(HERE, "README-MAC.md")), ("docs/LICENSE", read(a.src, "LICENSE")),
             ("docs/THIRD-PARTY-NOTICES.md", credits), ("docs/DATA-SOURCES.md", read(a.src, "DATA-SOURCES.md"))]
    body = "".join(heredoc(n, t, i) for i, (n, t) in enumerate(files))
    # starter files (never overwrites yours): the Linux installer's own block
    starter = between(linux, "# starter files (never overwrites yours)\n", "# Kitty (a terminal that can show real pictures)")
    cw = {k: re.search(r'^%s="([^"]+)"' % k, linux, re.M).group(1) for k in ("CW_VERSION", "CW_SHA256")}
    sh = read(HERE, "installer.sh")
    icns = base64.b64encode(icon()).decode()
    for k, v in dict(VERSION=version, FILES=body + starter, ICNS="\n".join(icns[i:i + 100] for i in range(0, len(icns), 100)),
                     FT8_COMMIT="9fec6ca39886edbf96f4f5e71edc76da5074e871", READSB_COMMIT="621ea2f2f364e9eb25fea4c42888205547397cff", **cw).items():
        if "@%s@" % k not in sh:
            sys.exit("installer.sh has no @%s@" % k)
        sh = sh.replace("@%s@" % k, v)
    path = os.path.join(out, "gobag-mac-setup.sh")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(sh)
    os.chmod(path, 0o755)
    subprocess.run(["bash", "-n", path], check=True)
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    with open(path + ".sha256", "w") as f:
        f.write("%s  gobag-mac-setup.sh\n" % digest)
    print("Made %s  (Go Bag Command %s for Mac, %.1f MB)\nSHA-256 %s" % (path, version, os.path.getsize(path) / 1e6, digest))


if __name__ == "__main__":
    main()
