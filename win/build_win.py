#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds gobag-windows-setup.ps1 (the Windows installer) from gobag.py and the files in this folder.

    python3 win/build_win.py [--src DIR] [--out DIR]

gobag.py itself is never edited: this makes a Windows copy with a few words changed (the list below) and the Windows layer hooked in.
If gobag.py changes in a way that a line here no longer fits, the build stops and says which one."""
import argparse, base64, hashlib, io, os, re, shutil, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "mac"))
sys.dont_write_bytecode = True
import build_mac                                                    # noqa: E402  (between(), icon())
AGAIN = "run the installer again"
RUN = "powershell -ExecutionPolicy Bypass -File gobag-windows-setup.ps1"

# (old, new, how many times it appears; 0 = one or more)
TEXT = [
    ("import calendar, collections, curses,", "import gobag_win\nimport calendar, collections, curses,", 1),
    ("import atexit, base64, fcntl, struct, termios, zlib\n", "import atexit, base64, struct, zlib\nfrom gobag_win import fcntl, termios\n", 1),
    ("import fcntl, select, termios\n", "import select\n", 1),
    ("import array, fcntl, struct, tempfile, termios, wave\n", "import array, struct, tempfile, wave\n", 1),
    ("            import pwd\n", "            from gobag_win import pwd\n", 1),
    ('name = "gobag-public-setup.sh"', 'name = "gobag-windows-setup.ps1"', 1),
    ('if not got[name].startswith(b"#!") or', 'if not got[name].startswith(b"#") or', 1),
    ('or "node_modules" in n or', 'or "node_modules" in n or re.match(r"gobag/(python|terminal|apps|cwtool|bin)(/|$)", n) or', 1),
    ('"~/.wl2k", "~/.config/WSJT-X.ini",', '"~/AppData/Local/WSJT-X/WSJT-X.ini", "~/AppData/Local/WSJT-X/wsjtx_log.adi", "~/AppData/Local/WSJT-X/wsjtx.log",', 1),
    ('"~/.local/share/WSJT-X", "~/.fldigi",', '"~/AppData/Local/JS8Call/js8call_log.adi", "~/.local/share/pat", "~/fldigi.files",', 1),
    ('it["ok_"] = bool(shutil.which("systemctl"))', 'it["ok_"] = bool(shutil.which("rtl_adsb"))', 1),
    ('if "USB Audio Device" in l and "[ALSA]" in l]', 'if is_digirig(l)]', 1),
    ('f(r"^ADEVICE\\s+(\\S+)")', 'f(r"^ADEVICE\\s+(.+)$")', 1),
    ('if not dev.startswith("/dev/"):', 'if not re.match(r"(?i)COM\\d+$", dev):', 1),
    ('return "A port name starts with /dev/ (like /dev/ttyUSB0)."', 'return "A port name looks like COM5. Windows\' Device Manager lists them under Ports."', 1),
    ("USB serial adapters show up as /dev/ttyUSB0 or similar.", "Windows gives each USB serial adapter a COM number.", 1),
    ("python3 ~/gobag/gobag.py", "~\\\\gobag\\\\gobag", 0),
    ("sudo apt install multimon-ng rtl-sdr", AGAIN, 1),
    ("sudo apt install rtl-sdr", AGAIN, 1),
    ("sudo apt install python3-bleak", AGAIN, 0),
    ("sudo apt install satdump", AGAIN, 1),
    ("sudo apt install pulseaudio-utils", AGAIN, 0),
    ("the audio tools may be missing. In a terminal:  sudo apt install alsa-utils",
     "look for it in Windows' Sound settings, and check Settings > Privacy > Microphone: 'Allow desktop apps to access your microphone' must be on", 1),
    ("(Your account must also be in the dialout group: the installer does this, then log out and back in once.)",
     "(A Digirig needs the Silicon Labs CP210x driver. Windows Update usually installs it; if not, it is on silabs.com.)", 1),
    ("this account isn't allowed to use serial ports. Run:  sudo usermod -aG dialout $USER  then log out and back in", "Windows didn't allow that serial port", 1),
    (" Is your user in the dialout group?", "", 2),
    ("/dev/ttyUSB0", "COM5", 0),
    ("and run  alsamixer  to lower the capture level", "and lower the input level in Windows' Sound settings", 1),
    ("(pactl is missing) ", "", 1),
    ("run  sudo systemctl restart bluetooth  and try again", "turn Bluetooth off and on in Windows and try again", 1),
    ("Is Bluetooth on?  bluetoothctl power on", "Is Bluetooth on in Windows?", 1),
    ('"WI-FI  n/a (no nmcli)"', '"WI-FI  n/a"', 1),
    ("off (tmux not installed)", "off (Windows Terminal not found)", 1),
    ("Go Bag Command runs on any Debian or Ubuntu based Linux laptop.", "This is the Windows edition of Go Bag Command.", 1),
    ("NETWORK then Hotspot Name & Password makes your Wi-Fi hotspot.", "Windows' own Mobile hotspot page makes your Wi-Fi hotspot.", 1),
    ("Starts or stops your hotspot (set its name and password with Hotspot Name & Password, just below). While it is on, this laptop is not on your other Wi-Fi.",
     "Opens Windows' Mobile hotspot page, where the hotspot is switched on.", 1),
    ("Shows whether remote desktop is ready. Optional: it needs xrdp and x11vnc, which are not installed by default.",
     "Shows whether Windows' Remote Desktop is on, and opens its settings.", 1),
    ('["Audio Mixer", "Opens the sound volume panel (PulseAudio)."]', '["Sound Settings", "Opens Windows\' sound device levels."]', 1),
    ('          ["QSSTV", "Opens QSSTV to send and receive slow-scan TV pictures. Optional: the installer asks."],\n', '', 1),
    ('          ["Meshy", "A MeshCore mesh-radio app (MeshCore only, not Meshtastic). Optional and installed separately; the line stays grey until it is."],\n',
     '          ["MeshCore", "The official MeshCore app, for MeshCore radios (not Meshtastic). Optional: the installer asks."],\n', 1),
    ('"SatDump, Meshy, Mesh Client"', '"SatDump, MeshCore, Mesh Client"', 1),
    ('["pavucontrol capture slider", "100% (leave it)"]', '["Windows input level (Digirig)", "Start near the middle"]', 1),
    ("In `alsamixer`, press F6 to pick the Digirig, then F3 for playback. Start the output near 25–30% ",
     "In Windows' Sound settings, open the Digirig's output properties. Start the level near 25–30% ", 1),
    ("Audio: Input is the Digirig's `alsa_input.usb-C-Media...mono-fallback`, not a `.monitor` source. ",
     "Audio: Input is the Digirig, usually called `Microphone (USB PnP Sound Device)`. ", 1),
    ("Output is the Digirig's `alsa_output.usb-C-Media...analog-stereo`, not the laptop's built-in sound.", "Output is `Speakers (USB PnP Sound Device)`, not the laptop's own speakers.", 1),
    ("Audio: use PulseAudio, then run `pavucontrol` and set both Fldigi streams to the Digirig ", "Audio: use PortAudio, and pick the Digirig for both Capture and Playback.", 1),
    ('\n                "(Recording: USB Audio Device Mono; Playback: USB Audio Device Analog Stereo).",', ',', 1),
    ("Input device is the Digirig's `alsa_input` entry, not a `.monitor`. Radio volume ", "Input device is the Digirig, not the laptop's own microphone. Radio volume ", 1),
    ("The output stream is on Built-in Audio. Change it to the USB Audio ", "The output is the laptop's own speakers. Change it to the USB Audio ", 1),
    ('"Device in `pavucontrol`."', '"Device in the program\'s audio settings."', 1),
    ("Run `chronyc tracking`. The offset should be well under half a second.", "Settings > Time & Language > Date & time > Sync now. The offset should be well under half a second.", 1),
    ('ADIF_WATCH = [("fldigi", HOME + "/.fldigi*/logs/*.adi"), ("fldigi", HOME + "/.fldigi*/logs/*.adif"),',
     'ADIF_WATCH = [("fldigi", HOME + "/fldigi.files/logs/*.adi"), ("fldigi", HOME + "/fldigi.files/logs/*.adif"),', 1),
    ('("js8call", HOME + "/.local/share/JS8Call/*.adi")]', '("js8call", HOME + "/AppData/Local/JS8Call/*.adi")]', 1),
    ("Pictures show inside the Kitty terminal. The files are here:", "This picture can't be shown here. The file is:", 1),
    ("It needs Bluetooth turned on and the python3-bleak package for Bluetooth, and NetworkManager (nmcli) for Wi-Fi. ",
     "It needs Bluetooth and Wi-Fi turned on. If no Wi-Fi networks show, turn on Location in Windows' Settings > Privacy: Windows hides them without it. ", 1),
    ("Linux's own automatic reconnect is handled for you.", "On Windows, pair the radio once with [P] before the first connection.", 1),
    ("   (install espeak-ng for the voice: sudo apt install espeak-ng)", "", 1),
    ("run the installer again (`bash gobag-public-setup.sh`)", "SYSTEM > Update Go Bag Command, or run the newest installer (`%s`)" % RUN, 1),
    ("Add `--dry-run` first to see what it would do.", "Add `-DryRun` to see what it would do first.", 1),
    ("`bash gobag-public-setup.sh --uninstall` keeps your logbook and settings. `--purge` removes those too.",
     "`%s -Uninstall` keeps your logbook and settings. `-Purge` removes those too." % RUN, 1),
]
HOOK = ("# ---- Windows edition: swap in the Windows versions of everything that talks to the operating system (see gobag_win.py) ----\n"
        "gobag_win.install(globals())\n_title_screens()\n")


def win_source(src):
    missing = []
    for old, new, n in TEXT:
        have = src.count(old)
        if have == 0 or (n and have != n):
            missing.append("found %d times, expected %s: %s" % (have, n or "1 or more", old[:90].strip()))
        src = src.replace(old, new)
    if src.count("\n_title_screens()\n") != 1:
        missing.append("the line  _title_screens()  (where the Windows layer goes in)")
    if missing:
        sys.exit("gobag.py has changed. Fix these lines in the TEXT table of win/build_win.py:\n  " + "\n  ".join(missing))
    return src.replace("\n_title_screens()\n", "\n" + HOOK)


def ico():
    """The GO BAG_ badge as a Windows icon: the 256-pixel picture from the Mac icon."""
    d = build_mac.icon()
    n = int.from_bytes(d[12:16], "big") - 8
    pic = d[16:16 + n]
    return b"\0\0\1\0\1\0" + bytes([0, 0, 0, 0]) + (1).to_bytes(2, "little") + (32).to_bytes(2, "little") + n.to_bytes(4, "little") + (22).to_bytes(4, "little") + pic


def starter_files(linux):
    """The Linux installer's own starter files (emergency frequencies, example add-ons, satellite list), made by running that part of it."""
    part = build_mac.between(linux, "# starter files (never overwrites yours)\n", "# Kitty (a terminal that can show real pictures)")
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(["bash", "--norc", "-e", "-c", part], env={"DIR": t, "HOME": t, "PATH": os.environ["PATH"]}, check=True)
        out = {}
        for base, _, names in os.walk(t):
            for n in names:
                p = os.path.join(base, n)
                out["starter/" + os.path.relpath(p, t).replace(os.sep, "/")] = open(p, "rb").read()
        return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=os.path.dirname(HERE))
    ap.add_argument("--out")
    a = ap.parse_args()
    out = a.out or a.src
    read = lambda *p: open(os.path.join(*p), encoding="utf-8").read()
    gobag, linux = read(a.src, "gobag.py"), read(a.src, "gobag-public-setup.sh")
    version = re.search(r'^VERSION = "([^"]+)"', gobag, re.M).group(1)
    win = win_source(gobag)
    compile(win, "gobag.py (Windows)", "exec")
    credits = read(a.src, "THIRD-PARTY-NOTICES.md").rstrip() + (
        "\n\n## Also used by the Windows edition\n\nPython (PSF licence, python-build-standalone builds), Windows Terminal with the Cascadia font (MIT / SIL OFL), windows-curses (PSF) with "
        "PDCurses (public domain), PortAudio (MIT) through python-sounddevice (MIT), pySerial (BSD), Bleak (MIT) with PyWinRT (MIT), NumPy (BSD), Pillow (MIT-CMU), psutil (BSD), "
        "ONNX Runtime (MIT), rtl-sdr (GPL-2.0-or-later, RTL-SDR Blog builds), CHIRP (GPL-3.0) with wxPython (wxWindows Library Licence). The installer downloads them "
        "from their own projects. gen_ft8.exe is ft8_lib (MIT) by Karlis Goba, compiled with win/make-gen_ft8.sh; it is included in the installer. "
        "The weather balloon decoders in bin\\sonde are RS by rs1729 (GPL-3.0, commit a22dac0), unchanged, compiled with win/make-sonde.sh. Their complete source is "
        "win/bin/sonde-src.zip in Go Bag Command's own repository (github.com/BubsGarage/go-bag-command).\n")
    files = {"gobag.py": win, "gobag_win.py": read(HERE, "gobag_win.py"), "gobag_winradio.py": read(HERE, "gobag_winradio.py"), "winaudio.py": read(HERE, "winaudio.py"), "gobag_winpics.py": read(HERE, "gobag_winpics.py"),
             "macaudio.py": read(a.src, "mac", "macaudio.py"), "run-chirp.py": read(HERE, "run-chirp.py"), "terminal-settings.json": read(HERE, "terminal-settings.json"),
             "radio_ble.py": read(a.src, "radio_ble.py"), "radio_audio.py": read(a.src, "radio_audio.py"),
             "sentry_scanner.py": read(a.src, "sentry_scanner.py"), "sentry_rules.json": read(a.src, "sentry_rules.json"),
             "docs/README.md": read(HERE, "README-WINDOWS.md"), "docs/LICENSE": read(a.src, "LICENSE"),
             "docs/THIRD-PARTY-NOTICES.md": credits, "docs/DATA-SOURCES.md": read(a.src, "DATA-SOURCES.md"),
             "gen_ft8.exe": open(os.path.join(HERE, "bin", "gen_ft8.exe"), "rb").read(), "gobag.ico": ico()}
    for n in sorted(os.listdir(os.path.join(HERE, "bin", "sonde"))):
        files["sonde/" + n] = open(os.path.join(HERE, "bin", "sonde", n), "rb").read()
    files["sonde/LICENSE"] = zipfile.ZipFile(os.path.join(HERE, "bin", "sonde-src.zip")).read("RS/LICENSE")
    files.update(starter_files(linux))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n in sorted(files):
            zi = zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, files[n].encode("utf-8") if isinstance(files[n], str) else files[n])
    pay = buf.getvalue()
    b64 = base64.b64encode(pay).decode()
    ps = read(HERE, "installer.ps1")
    keys = dict(VERSION=version, PAYLOAD_SHA=hashlib.sha256(pay).hexdigest(), PAYLOAD="\n".join("#:" + b64[i:i + 120] for i in range(0, len(b64), 120)),
                **{k: re.search(r'^%s="([^"]+)"' % k, linux, re.M).group(1) for k in ("CW_VERSION", "CW_SHA256")})
    for k, v in keys.items():
        if "@%s@" % k not in ps:
            sys.exit("installer.ps1 has no @%s@" % k)
        ps = ps.replace("@%s@" % k, v)
    try:
        raw = ps.replace("\r\n", "\n").encode("ascii")          # Windows PowerShell reads anything else wrongly
    except UnicodeEncodeError as ex:
        sys.exit("installer.ps1 must be plain ASCII: %s" % ex)
    path = os.path.join(out, "gobag-windows-setup.ps1")
    with open(path, "wb") as f:
        f.write(raw)
    digest = hashlib.sha256(raw).hexdigest()
    with open(path + ".sha256", "w") as f:
        f.write("%s  gobag-windows-setup.ps1\n" % digest)
    print("Made %s  (Go Bag Command %s for Windows, %.1f MB)\nSHA-256 %s" % (path, version, len(raw) / 1e6, digest))
    if shutil.which("makensis"):                                    # the same installer as a program to double-click
        exe = os.path.join(out, "GoBagCommand-Setup-%s.exe" % version)
        with tempfile.TemporaryDirectory() as t:
            open(t + "/gobag.ico", "wb").write(ico())
            subprocess.run(["makensis", "-V2", "-DVERSION=" + version, "-DPS1=" + os.path.abspath(path), "-DICON=" + t + "/gobag.ico", "-DOUT=" + os.path.abspath(exe),
                            os.path.join(HERE, "installer.nsi")], check=True)
        d = hashlib.sha256(open(exe, "rb").read()).hexdigest()
        with open(exe + ".sha256", "w") as f:
            f.write("%s  %s\n" % (d, os.path.basename(exe)))
        print("Made %s\nSHA-256 %s" % (exe, d))
    else:
        print("(No .exe: that needs NSIS, sudo apt install nsis)")


if __name__ == "__main__":
    main()
