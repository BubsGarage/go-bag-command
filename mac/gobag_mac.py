#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Go Bag Command, Copyright (C) Bub's Garage. The Mac layer. See the LICENSE file.
"""Go Bag Command for Mac.

gobag.py is written for Linux. The Mac build is that same file with one line added near the end, which calls install() here.
install() swaps the functions that talk to the operating system (battery, sound devices, serial ports, Wi-Fi, GPS, the aircraft
tracker, opening apps, backups on a schedule) for Mac versions. Everything else runs unchanged.

Also a command:  gobag_mac.py doctor | wifi-scan | gps-start | gps [auto|/dev/cu.NAME] """
import glob, io, json, os, plistlib, re, shlex, shutil, signal, socket, subprocess, sys, threading, time

HOME = os.path.expanduser("~")
GB = os.environ.get("GOBAG_HOME_DIR") or HOME + "/gobag"
CACHE = HOME + "/.cache/gobag"
MACBIN = GB + "/macbin"
PORTS = os.environ.get("GOBAG_MACPORTS", "/opt/local")
KITTY_APP = "/Applications/kitty.app"
ADSB_RUN = GB + "/run/readsb"
AGENT = "com.bubsgarage.gobag.backup"
APP_DIRS = ("/Applications", HOME + "/Applications", "/Applications/MacPorts", "/Applications/Utilities",
            "/System/Applications", "/System/Applications/Utilities")
G = {}                                                      # gobag.py's own names, filled in by install()


def set_environment():
    """The Mac opens apps with a nearly empty PATH, so set what the programs need."""
    want = [MACBIN, GB + "/bin", PORTS + "/bin", PORTS + "/sbin", HOME + "/.local/bin", "/usr/local/bin", "/usr/local/sbin",
            "/opt/homebrew/bin", "/opt/homebrew/sbin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]
    have = [p for p in os.environ.get("PATH", "").split(":") if p]
    os.environ["PATH"] = ":".join(want + [p for p in have if p not in want])
    if "SSL_CERT_FILE" not in os.environ and os.path.exists("/etc/ssl/cert.pem"):
        os.environ["SSL_CERT_FILE"] = "/etc/ssl/cert.pem"    # the certificates macOS keeps for command-line programs
    os.environ.setdefault("LANG", "en_US.UTF-8")
    os.environ.setdefault("BASH_SILENCE_DEPRECATION_WARNING", "1")


def run(cmd, timeout=10):
    """The output of a command, or "" if it isn't there, fails or takes too long."""
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        return r.stdout or ""
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        return ""


def ok(cmd, timeout=20):
    try:
        return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def fake(out="", rc=0, err=""):
    return subprocess.CompletedProcess([], rc, out, err)


def note(text):
    try:
        os.makedirs(HOME + "/.cache", exist_ok=True)
        with open(HOME + "/.cache/gobag.log", "a") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "mac: " + text + "\n")
    except OSError:
        pass


def cached(secs):
    """Remember a function's answer for a few seconds, so the screens can ask as often as they like."""
    def deco(fn):
        box = {"t": -1e9, "v": None}
        lock = threading.Lock()

        def inner():
            with lock:
                if time.monotonic() - box["t"] > secs:
                    box["v"] = fn()
                    box["t"] = time.monotonic()
                return box["v"]
        inner.forget = lambda: box.update(t=-1e9)
        return inner
    return deco


# ---------- battery, processor, memory ----------
def parse_batt(text):
    """`pmset -g batt` -> the same dict Linux's read_power gives."""
    ac = "'AC Power'" in text
    m = re.search(r"InternalBattery[^\n]*?(\d+)%;\s*([^;\n]+)(?:;\s*([^\n]*))?", text)
    if not m:
        return dict(have=False, ac=ac)
    word, rest = m.group(2).strip().lower(), m.group(3) or ""
    if word == "discharging":
        st = "discharging"
    elif word in ("charging", "finishing charge"):
        st = "charging"
    elif word == "charged":
        st = "full"
    else:
        st = "idle"                                            # "AC attached; not charging"
    t = re.search(r"(\d+):(\d\d) remaining", rest)
    secs = int(t.group(1)) * 3600 + int(t.group(2)) * 60 if t else None
    return dict(have=True, ac=ac, pct=int(m.group(1)), st=st, secs=secs or None)


@cached(5)
def _batt():
    return parse_batt(run(["pmset", "-g", "batt"], 5))


def read_power():
    return dict(_batt())


def parse_watts(text):
    """Watts out of the battery from `ioreg -rn AppleSmartBattery` (millivolts and milliamps; discharge is negative)."""
    v = re.search(r'^\s*(?:\|\s*)*"Voltage" = (\d+)', text, re.M)
    a = re.search(r'^\s*(?:\|\s*)*"InstantAmperage" = (-?\d+)', text, re.M) or re.search(r'^\s*(?:\|\s*)*"Amperage" = (-?\d+)', text, re.M)
    if not v or not a:
        return None
    amps = int(a.group(1))
    if amps >= 1 << 63:                                        # ioreg prints negative numbers as huge positive ones
        amps -= 1 << 64
    return abs(int(v.group(1)) * amps) / 1e6 or None


@cached(10)
def _watts():
    return parse_watts(run(["ioreg", "-rn", "AppleSmartBattery"], 5))


def laptop_watts():
    p = read_power()
    w = _watts() if p.get("have") else None
    return (w, {"discharging": "Discharging", "charging": "Charging"}.get(p.get("st"), "")) if w else (None, "")


@cached(3)
def cpu_percent():
    v = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", run(["ps", "-A", "-o", "%cpu="], 5).replace(",", "."))]
    return min(100, int(sum(v) / (os.cpu_count() or 1)))


def parse_mem(vm, total):
    """vm_stat's page counts -> (total kB, available kB)."""
    m = re.search(r"page size of (\d+) bytes", vm)
    page = int(m.group(1)) if m else 4096
    n = {k.strip().lower(): int(v) for k, v in re.findall(r'^"?([A-Za-z -]+?)"?:\s+(\d+)\.', vm, re.M)}
    free = sum(n.get("pages " + k, 0) for k in ("free", "inactive", "speculative", "purgeable")) * page
    return total // 1024, min(free, total) // 1024


@cached(5)
def _mem():
    t = run(["sysctl", "-n", "hw.memsize"], 5).strip()
    return parse_mem(run(["vm_stat"], 5), int(t) if t.isdigit() else 0)


_open = open


def mac_open(path, *a, **k):
    """gobag.py reads a few Linux status files. Answer the ones a Mac can answer; the rest say "no such file", which it expects."""
    if isinstance(path, str) and path.startswith(("/proc/", "/sys/")):
        if path == "/proc/meminfo":
            tot, av = _mem()
            if tot:
                return io.StringIO("MemTotal: %d kB\nMemAvailable: %d kB\n" % (tot, av))
        if path == "/proc/asound/cards":
            return io.StringIO("USB" if any(is_digirig(n) for n in sound_devices_slow()["out"]) else "")
        raise FileNotFoundError(2, "No such file or directory", path)
    return _open(path, *a, **k)


# ---------- sound devices ----------
NO_SOUND = {"in": [], "out": [], "in_default": "", "out_default": ""}


def _ask_sound():
    t = run([sys.executable, GB + "/macaudio.py", "list"], 12)
    try:
        d = json.loads(t)
        return d if set(NO_SOUND) <= set(d) else dict(NO_SOUND)
    except ValueError:
        return dict(NO_SOUND)


sound_devices = cached(8)(_ask_sound)
_slow = {"ports": None, "t": 0.0}


def sound_devices_slow():
    """For the menu, which asks all the time: look again only every 2 minutes, or as soon as something USB is plugged in or out."""
    ports = tuple(sorted(glob.glob("/dev/cu.*")))
    if ports != _slow["ports"] or time.monotonic() - _slow["t"] > 120:
        sound_devices.forget()
        _slow.update(ports=ports, t=time.monotonic(), v=sound_devices())
    return _slow["v"]


def is_digirig(name):
    """Sound cards that sit between a computer and a radio: the Digirig, AIOC, SignaLink and other small USB sound chips."""
    return bool(re.search(r"c-media|cm1[01]\d|usb[ _](pnp[ _])?(audio|sound)[ _](device|codec)|digirig|all-in-one-cable|aioc|signalink", name or "", re.I))


def audio_outputs():
    d = sound_devices()
    return list(d["out"]), d["out_default"] or None


def ft8_sources():
    return list(sound_devices()["in"])


def output_state(name):
    """(muted, volume %) - macOS only tells us about the output that is selected right now."""
    if not name or name != sound_devices()["out_default"]:
        return False, None
    t = run(["osascript", "-e", "get volume settings"], 4)
    v = re.search(r"output volume:(\d+)", t)
    return "output muted:true" in t, int(v.group(1)) if v else None


def audio_cards(text=None):
    if text is not None:
        return G["_linux_audio_cards"](text)
    d = sound_devices()
    outs = {n.rsplit(":", 1)[0] if n.rsplit(":", 1)[-1].isdigit() else n for n in d["out"]}
    rows = [(n, n, is_digirig(n)) for n in d["in"] if (n.rsplit(":", 1)[0] if n.rsplit(":", 1)[-1].isdigit() else n) in outs or is_digirig(n)]
    return rows


def direwolf_conf(kind, call, ssid, card, ptt):
    """Direwolf on a Mac names sound cards the way the Mac does, in quotes: ADEVICE "in" "out"."""
    t = G["_linux_direwolf_conf"](kind, call, ssid, card, ptt)
    outs = sound_devices()["out"]
    base = card.rsplit(":", 1)[0] if card.rsplit(":", 1)[-1].isdigit() else card
    out = card if card in outs else next((o for o in outs if o == base or o.rsplit(":", 1)[0] == base), card)
    q = lambda s: '"' + s.replace('"', '""') + '"'
    return t.replace("ADEVICE plughw:CARD=%s,DEV=0" % card, "ADEVICE %s %s" % (q(card), q(out)))


# ---------- serial ports and the GPS ----------
def port_info():
    """[(device, USB maker number or None, description)] for the real serial ports."""
    out = []
    try:
        from serial.tools import list_ports
        for p in list_ports.comports():
            out.append((p.device.replace("/dev/tty.", "/dev/cu."), p.vid, " ".join(str(x) for x in (p.description, p.manufacturer, p.product) if x)))
    except Exception:
        out = [(d, None, "") for d in glob.glob("/dev/cu.usb*") + glob.glob("/dev/cu.SLAB*") + glob.glob("/dev/cu.wch*")]
    skip = re.compile(r"Bluetooth|debug-console|wlan-debug|wireless|/cu\.URT\d*$", re.I)   # built into the Mac, not cables
    return sorted({(d, v, t) for d, v, t in out if not skip.search(d)}, key=lambda x: x[0])


_ports = cached(3)(port_info)


def pick_gps(ports, chosen=""):
    """Which serial port is the GPS: the chosen one, else a u-blox or anything that calls itself a GPS."""
    if chosen and any(d == chosen for d, _, _ in ports):
        return chosen
    for d, vid, text in ports:
        if vid == 0x1546 or re.search(r"u-?blox|gps|gnss", text, re.I):
            return d
    return None


def saved_gps():
    try:
        return json.load(_open(HOME + "/.config/gobag/mac.json")).get("gps", "")
    except (OSError, ValueError, AttributeError):
        return ""


def gps_port():
    return pick_gps(_ports(), saved_gps())


def serial_ports():
    g = gps_port()
    return [d for d, _, _ in _ports() if d != g]


def ft8_port(saved=""):
    if saved and os.path.exists(saved):
        return saved
    g = gps_port()
    rows = [r for r in _ports() if r[0] != g]
    for d, vid, text in rows:                                  # the Digirig's serial chip is a Silicon Labs CP2102
        if vid == 0x10C4 or re.search(r"cp210|silicon|digirig", text, re.I):
            return d
    return next((d for d, _, _ in rows if re.search(r"usbserial|SLAB|wch", d)), None)


def port_listening(port):
    s = socket.socket()
    s.settimeout(0.3)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


def detached(cmd, log):
    os.makedirs(CACHE, exist_ok=True)
    with _open(CACHE + "/" + log, "a") as out:
        return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)


def gps_start():
    """Start the GPS service on the GPS receiver, if one is plugged in and it isn't running. -> (ok, what happened)"""
    if port_listening(2947):
        return True, "The GPS service is already running"
    exe, port = shutil.which("gpsd"), gps_port()
    if not exe:
        return False, "gpsd isn't installed (run the installer again)"
    if not port:
        return False, "No GPS receiver was found. If yours is plugged in, choose its port:  ~/gobag/gobag gps /dev/cu.NAME"
    try:
        p = detached([exe, "-N", "-n", port], "gpsd.log")
    except OSError as ex:
        return False, "Couldn't start gpsd: %s" % ex
    for _ in range(20):
        if port_listening(2947):
            return True, "GPS service started on %s" % port
        if p.poll() is not None:
            break
        time.sleep(0.25)
    return False, "gpsd did not start - see ~/.cache/gobag/gpsd.log"


def gps_restart():
    run(["pkill", "-u", str(os.getuid()), "-x", "gpsd"])
    time.sleep(1)
    _ports.forget()
    return gps_start()


# ---------- the aircraft tracker (readsb) ----------
def readsb_running():
    return ok(["pgrep", "-x", "readsb"], 4)


def readsb_start():
    exe = GB + "/bin/readsb"
    if not os.path.exists(exe):
        return False
    if readsb_running():
        return True
    os.makedirs(ADSB_RUN, exist_ok=True)
    cmd = [exe, "--quiet", "--net", "--device-type", "rtlsdr", "--gain", "auto", "--write-json", ADSB_RUN, "--write-json-every", "1"]
    h = G["settings"]().get("home") if G else None
    if h and len(h) == 2:
        cmd += ["--lat", "%.4f" % h[0], "--lon", "%.4f" % h[1]]
    try:
        p = detached(cmd, "readsb.log")
    except OSError as ex:
        note("readsb: %s" % ex)
        return False
    time.sleep(2)
    return p.poll() is None                                    # with no SDR plugged in it stops right away


def readsb_stop():
    ok(["pkill", "-x", "readsb"], 5)
    for f in glob.glob(ADSB_RUN + "/*.json"):
        try:
            os.remove(f)
        except OSError:
            pass
    return True


# ---------- the Linux commands gobag.py runs, answered the Mac way ----------
def systemctl(args):
    args = [a for a in args if not a.startswith("-")]
    act, units = (args[0] if args else ""), args[1:]
    if act == "is-active":
        st = ["active" if u == "readsb" and readsb_running() else "inactive" for u in units]
        return fake("\n".join(st) + "\n", 0 if "active" in st else 3)
    if act == "is-enabled":
        return fake("disabled\n", 1)
    if act in ("reboot", "poweroff"):
        word = "restart" if act == "reboot" else "shut down"
        return fake(rc=0 if ok(["osascript", "-e", 'tell application "System Events" to ' + word], 60) else 1)
    if units and units[0].startswith("gpsd"):
        good, why = gps_restart()
        note(why)
        return fake(rc=0 if good else 1, err=why)
    if units and units[0] == "readsb":
        good = readsb_start() if act in ("start", "enable", "restart") else readsb_stop()
        return fake(rc=0 if good else 1)
    return fake(rc=1, err="not on a Mac")


def quiet(cmd, timeout=60):
    """gobag.py's quiet(), with the commands a Mac doesn't have (or spells differently) translated first."""
    c = [str(x) for x in cmd]
    if c[:2] == ["sudo", "-n"]:
        c = c[2:]
    name = os.path.basename(c[0]) if c else ""
    if name == "systemctl":
        return systemctl(c[1:])
    if name == "ps" and "-eo" in c:
        return G["_linux_quiet"](["ps", "-axww", "-o", "pid=", "-o", "args="], timeout)
    if name == "pgrep" and "-a" in c:                          # on a Mac -a means something else: look the command lines up
        r = G["_linux_quiet"]([x for x in c if x != "-a"], timeout)
        rows = [p + " " + run(["ps", "-ww", "-o", "args=", "-p", p], 3).strip() for p in (r.stdout.split() if r else [])]
        return fake("\n".join(rows) + ("\n" if rows else ""), 0 if rows else 1)
    if name == "hostname" and "-I" in c:
        return fake(my_ip() + "\n")
    if name == "pactl":
        if c[1:2] == ["get-default-source"]:
            return fake(sound_devices()["in_default"] + "\n")
        return fake(rc=1)
    if name in ("ss", "ip", "iw", "nmcli", "timedatectl", "gio", "xfconf-query", "bluetoothctl", "rfkill", "journalctl"):
        return None
    return G["_linux_quiet"](cmd, timeout)


def spawn(cmd):
    c = list(cmd)
    if c[:2] == ["gio", "launch"]:
        c = ["open", c[2]]
    elif c and os.path.basename(c[0]) == "xdg-open":
        c = ["open"] + c[1:]
    return G["_linux_spawn"](c)


# ---------- apps, windows, the browser ----------
def desktop_files():
    out = []
    for d in APP_DIRS:
        out += sorted(glob.glob(d + "/*.app")) + (sorted(glob.glob(d + "/*/*.app")) if d.endswith("/Applications") else [])
    return [p for p in dict.fromkeys(out) if "Go Bag Command" not in p]


def browser():
    return "/usr/bin/open"


def open_default_browser():
    G["spawn"](["open", "https://www.google.com"])
    return "Opening your web browser..."


def minimize_window():
    """Hides Go Bag Command's window. Kitty does it for us through its own control socket, so macOS needs no extra permission."""
    minimize_window.wayland_fail = False
    try:
        to = _open(CACHE + "/kitty-socket").read().strip()
    except OSError:
        to = ""
    kitten = KITTY_APP + "/Contents/MacOS/kitten"
    if to and os.path.exists(kitten) and ok([kitten, "@", "--to", to, "action", "hide_macos_app"], 5):
        return "Hidden - open Go Bag Command again, or click kitty in the Dock, to bring it back"
    return "Press Cmd+H to hide this window. Click it in the Dock to bring it back."


minimize_window.wayland_fail = False


def open_term_window(name, cmd):
    path = CACHE + "/window.command"
    try:
        os.makedirs(CACHE, exist_ok=True)
        with _open(path, "w") as f:
            f.write("#!/bin/bash\nexport PATH=%s\n%s\necho; read -p 'Press Enter to close this window ' x\n" % (shlex.quote(os.environ.get("PATH", "")), cmd))
        os.chmod(path, 0o700)
    except OSError:
        return False
    return ok(["open", "-a", "Terminal", path], 20)


# ---------- Wi-Fi ----------
@cached(300)
def wifi_dev():
    m = re.search(r"Hardware Port: Wi-Fi\s*\nDevice: (\S+)", run(["networksetup", "-listallhardwareports"], 6))
    return m.group(1) if m else ""


def my_ip():
    """This Mac's address on its own network. A VPN changes the default route, so the Wi-Fi address is asked for first."""
    a = run(["ipconfig", "getifaddr", wifi_dev() or "en0"], 3).strip()
    if a:
        return a
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))                            # sends nothing: only asks which address would be used
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


def read_net(prev=None):
    dev = wifi_dev()
    n = dict(radio=None, dev=dev, state="", conn="", ap=False, ssid="", ip="", clients=0, signal=None, sig_t=0)
    if not dev:
        return n
    t = run(["networksetup", "-getairportpower", dev], 5).strip()
    n["radio"] = True if t.endswith("On") else False if t.endswith("Off") else None
    n["ip"] = run(["ipconfig", "getifaddr", dev], 3).strip()
    if n["ip"]:
        m = re.search(r"^\s*SSID : (.+)$", run(["ipconfig", "getsummary", dev], 4), re.M)
        name = m.group(1).strip() if m else ""
        n["ssid"] = name if name and "redacted" not in name else "connected"      # newer macOS keeps the network's name private
        n["state"] = "connected"
    return n


def nm_run(args, timeout=30):
    if args[:2] == ["radio", "wifi"] and wifi_dev():
        r = G["_linux_quiet"](["networksetup", "-setairportpower", wifi_dev(), args[2]], timeout)
        t = ((r.stdout or "") + (r.stderr or "")).strip() if r else "no answer"
        return (True, "") if r and r.returncode == 0 and "rror" not in t else (False, t[:80] or "macOS refused")
    return False, "not on a Mac"


SHARING = "x-apple.systempreferences:com.apple.Sharing-Settings.extension"


def open_sharing(app, what):
    G["spawn"](["open", SHARING])
    app.say("A Mac's %s is switched on in System Settings > General > Sharing. Opening it now." % what)


def remote_screen(self):
    while True:
        on = port_listening(5900)
        i = self._menu("REMOTE ACCESS", ["Screen Sharing is %s" % ("ON" if on else "OFF"), "Open the Mac's Sharing settings", "Back"], 1,
                       "From another computer, connect a VNC or Screen Sharing app to  %s" % (my_ip() or "(no network)"))
        if i != 1:
            return
        G["spawn"](["open", SHARING])


# ---------- the clock ----------
_clock = {"t": -1e9, "try": -1e9, "off": None}


def parse_sntp(text):
    m = re.search(r"([+-]\d+\.\d+)\s+\+/-", text)
    return float(m.group(1)) if m else None


def ft8_time_sync():
    """(offset in seconds or None, text), checked against Apple's time server in the background."""
    now = time.monotonic()

    def check():
        v = parse_sntp(run(["sntp", "-t", "3", "time.apple.com"], 12))
        if v is not None:
            _clock.update(off=v, t=time.monotonic())
    if now - _clock["try"] > (600 if _clock["off"] is not None else 20):
        first = _clock["off"] is None
        _clock["try"] = now
        th = threading.Thread(target=check, daemon=True)
        th.start()
        if first:
            th.join(1.5)
    if _clock["off"] is not None and now - _clock["t"] < 12 * 3600:
        return _clock["off"], "%+.3f s" % _clock["off"]
    return None, "not synced"


# ---------- keep the screen on ----------
_awake = {"p": None}


def awake_hold():
    if _awake["p"] and _awake["p"].poll() is None:
        return
    try:
        _awake["p"] = subprocess.Popen(["caffeinate", "-dis", "-w", str(os.getpid())], stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return
    try:                                                       # closing the tab must turn the idle lock back on
        for sg in (signal.SIGHUP, signal.SIGTERM):
            signal.signal(sg, lambda n, f: (awake_release(), sys.exit(0)))
    except (ValueError, OSError):
        pass
    G["tmux"]("set", "-g", "lock-after-time", "0")


def awake_release():
    p, _awake["p"] = _awake["p"], None
    if p:
        p.terminate()
        G["lock_setup_tmux"]()


# ---------- backups on a schedule ----------
def backup_plist(st, python, script):
    """What launchd (the Mac's scheduler) needs, or None when there is no daily or weekly backup."""
    when = st.get("backup_when", "daily")
    if not st.get("autobackup", True) or when not in ("daily", "weekly"):
        return None
    try:
        h, m = [int(x) for x in str(st.get("backup_time", "02:30")).split(":")]
    except ValueError:
        h, m = 2, 30
    cal = {"Hour": h, "Minute": m}
    if when == "weekly":
        cal["Weekday"] = 0
    return {"Label": AGENT, "ProgramArguments": [python, script, "--backup"], "StartCalendarInterval": cal, "ProcessType": "Background"}


def backup_apply_schedule():
    path = HOME + "/Library/LaunchAgents/%s.plist" % AGENT
    want = backup_plist(G["settings"](), sys.executable, GB + "/gobag.py")
    try:
        with _open(path, "rb") as f:
            have = plistlib.load(f)
    except (OSError, ValueError, plistlib.InvalidFileException):
        have = None
    if have == want:
        return True
    dom = "gui/%d" % os.getuid()
    ok(["launchctl", "bootout", dom + "/" + AGENT], 10)
    try:
        if want is None:
            if os.path.exists(path):
                os.remove(path)
            return True
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with _open(path, "wb") as f:
            plistlib.dump(want, f)
    except OSError:
        return False
    return ok(["launchctl", "bootstrap", dom, path], 10)


# ---------- Sentry Scanner ----------
def fix_sentry(SM):
    """macOS shows a made-up ID instead of a Bluetooth device's address, and names Wi-Fi networks only to programs with Location permission."""
    S = SM.Sentry
    if getattr(S, "_mac", False):
        return
    S._mac, heard = True, S.on_ble

    def on_ble(self, addr, name, rssi, mfr, svc_data, svc_uuids, random_addr=None, now=None):
        # a device that gives its name keeps its ID on this Mac; a nameless one usually changes it, so it must not count as "new"
        named = bool((name or "").strip())
        with self.lock:
            d = self.devs.get("B:" + addr.upper())
        heard(self, addr, name, rssi, mfr, svc_data, svc_uuids, not (named or (d is not None and d.name)), now)

    def wifi_main(self):
        load_vendors(SM)
        while not self.stop_ev.is_set():
            if self.paused:
                self.wifi_note = "paused"
                self.stop_ev.wait(1)
                continue
            rows, self.wifi_note = read_wifi_scan(run([sys.executable, GB + "/gobag_mac.py", "wifi-scan"], 60))
            if rows:
                self.on_wifi(rows)
            self.stop_ev.wait(max(8, int(self.cfg.get("wifi_every", 12))))
    S.on_ble, S._wifi_main = on_ble, wifi_main


def load_vendors(SM, path=None):
    """Wi-Fi maker names, from the IEEE list the installer downloads."""
    SM._OUI_TRIED[0] = True
    try:
        with _open(path or GB + "/oui.txt", encoding="utf-8", errors="replace") as f:
            for m in re.finditer(r"^([0-9A-F]{2}-[0-9A-F]{2}-[0-9A-F]{2})\s+\(hex\)\s+(.+?)\s*$", f.read(), re.M):
                SM._OUI[m.group(1).replace("-", "")] = m.group(2)
    except OSError:
        pass


def read_wifi_scan(text):
    """What wifi-scan printed -> (rows for Sentry Scanner, note for its screen)."""
    try:
        d = json.loads(text.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return [], "Wi-Fi scan didn't work on this Mac (Bluetooth still does)"
    rows = []
    for n in d.get("nets", []):
        parts = (n.get("bssid") or "").split(":")
        if len(parts) == 6:                                    # macOS drops leading zeros: 0:1b:... is 00:1B:...
            rows.append({"bssid": ":".join(x.zfill(2) for x in parts).upper(), "ssid": n.get("ssid") or "", "chan": str(n.get("chan") or ""),
                         "band": {1: "2.4 GHz", 2: "5 GHz", 3: "6 GHz"}.get(n.get("band"), ""), "rssi": int(n.get("rssi") or -100), "sec": n.get("sec") or ""})
    if rows:
        return rows, ""
    if d.get("error"):
        return [], str(d["error"])[:70]
    if d.get("nets"):
        return [], "%d networks, names hidden. Turn on Location Services for Python and kitty" % len(d["nets"])
    return [], "no Wi-Fi networks heard (is Wi-Fi turned on?)"


def wifi_scan():
    """Runs as its own program: asks macOS for Location permission once, scans, and prints JSON."""
    out = {"nets": []}
    try:
        import CoreLocation, CoreWLAN
        from Foundation import NSDate, NSRunLoop
        man = CoreLocation.CLLocationManager.alloc().init()
        if man.authorizationStatus() == 0:                     # not asked yet
            man.requestWhenInUseAuthorization()
            man.startUpdatingLocation()
            end = time.monotonic() + 30
            while man.authorizationStatus() == 0 and time.monotonic() < end:
                NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.3))
            man.stopUpdatingLocation()
        dev = CoreWLAN.CWWiFiClient.sharedWiFiClient().interface()
        nets, err = dev.scanForNetworksWithName_error_(None, None) if dev else (None, "this Mac has no Wi-Fi")
        if nets is None:
            out["error"] = str(err.localizedDescription() if hasattr(err, "localizedDescription") else err)
        kinds = ((11, "WPA3"), (4, "WPA2"), (2, "WPA"), (9, "WPA2 802.1X"), (12, "WPA3 802.1X"), (1, "WEP"), (0, "open"))      # CWSecurity numbers
        for n in nets or []:
            ch = n.wlanChannel()
            out["nets"].append({"bssid": n.bssid(), "ssid": n.ssid(), "rssi": int(n.rssiValue()), "chan": int(ch.channelNumber()) if ch else 0,
                                "band": int(ch.channelBand()) if ch else 0, "sec": next((t for k, t in kinds if n.supportsSecurity_(k)), "")})
    except Exception as ex:
        out["error"] = str(ex) or ex.__class__.__name__
    print(json.dumps(out))
    return 0


NOTES = {"MeshCore": "The official MeshCore app: messages and maps for MeshCore radios. For Meshtastic, use Mesh Client.",
         "Hotspot": "Opens the Mac's Internet Sharing page, where the hotspot is switched on.",
         "Remote Access": "Shows whether the Mac's Screen Sharing is on, to reach this Mac from another computer.",
         "Audio MIDI Setup": "Opens the Mac's sound device levels.",
         "Exit to Desktop": "Leaves Go Bag Command. Open it again from the Desktop or Applications.",
         "Minimize to Desktop": "Hides this window. Open Go Bag Command again to bring it back."}


def check_for_update():
    """Only offers a release that has a Mac installer attached."""
    r = G["latest_release"]()
    G["save_settings"](upd_last=time.time(), upd_ver=r["version"])
    return r if G["newer_version"](r["version"], G["VERSION"]) and "gobag-mac-setup.sh" in r["assets"] else None


# ---------- putting it all in ----------
SWAP = ("read_power laptop_watts audio_outputs is_digirig output_state ft8_sources audio_cards direwolf_conf serial_ports ft8_port quiet spawn "
        "desktop_files browser open_default_browser minimize_window open_term_window read_net nm_run ft8_time_sync awake_hold awake_release "
        "backup_apply_schedule check_for_update").split()
OFF_MENU = ("QSSTV (slow-scan TV)", "Bluetooth Radio Audio (CW)", "Hotspot Name & Password", "Aircraft Map (Web)", "Offline Map", "TAK Server",
            "TAK Web Page", "Control Panel")


def fix_menu(menu):
    """Leave out what a Mac can't run, and point the rest at the Mac programs."""
    chirp_app = next((p for p in ("/Applications/CHIRP.app", HOME + "/Applications/CHIRP.app") if os.path.exists(p)), "")
    out = []
    for title, items in menu:
        keep = [it for it in items if it.get("n") not in OFF_MENU]
        for it in keep:
            if it["n"] == "Audio Mixer":
                it.update(n="Audio MIDI Setup", run=r"Audio MIDI Setup", m=r"audio midi setup")
            elif it["n"] == "Meshy":                           # Linux only: the official MeshCore app takes its place
                it.pop("c", None)
                it.pop("have", None)
                it.update(n="MeshCore", k="desk", m=r"meshcore", run=r"MeshCore\.app")
            elif it["n"] == "Mesh Client":
                it.update(k="desk", m=r"mesh-?client", run=r"[Mm]esh-?[Cc]lient")
            elif it["n"] == "CHIRP (Program Radios)":
                it.update(c=["open", chirp_app] if chirp_app else [GB + "/chirp-venv/bin/chirp"],
                          have=[chirp_app or GB + "/chirp-venv/bin/chirp"], run=r"/bin/chirp( |$)|CHIRP\.app")
        if keep:
            out.append((title, keep))
    menu[:] = out
    for title, items in menu:
        for i, it in enumerate(items):
            it["hot"] = {"exit": "Q", "minimize": "M", "progupdate": "U", "updcheck": "C", "whatsnew": "?"}.get(it.get("a"), "1234567890"[i] if i < 10 else "")
            it["sk"] = G["SEC_KEYS"][title]


def install(g):
    set_environment()
    for n in ("quiet", "spawn", "audio_cards", "direwolf_conf"):
        g["_linux_" + n] = g[n]
    me = globals()
    for n in SWAP:
        if n not in g:
            raise RuntimeError("the Mac layer expects %s() in gobag.py and it isn't there" % n)
        g[n] = me[n]
    globals()["G"] = g                                         # from here on, look names up in gobag.py itself
    g["open"] = mac_open
    g["ADSB_DIR"] = os.environ.get("GOBAG_ADSB_DIR") or ADSB_RUN
    g["NMCLI"] = "networksetup"                                # "there is Wi-Fi control"
    g["wifi_signal"] = lambda: None
    g["hotspot_conn"] = lambda: None
    g["remote_count"] = lambda: 0
    g["x11_launchers"] = lambda: []
    g["tnc_serial_ports"] = lambda: (serial_ports(), [])
    g["ser_dev_name"] = lambda dev: dev.replace("/dev/cu.", "")
    g["bt_known"] = lambda: []                                 # macOS keeps pairing to itself and asks when it's needed
    g["bt_paired"] = lambda addr: None
    g["bt_trust"] = lambda addr: None
    g["bt_ready"] = lambda progress=None: ""                   # the scan itself says when Bluetooth is off or not allowed
    g["bt_pair_radio"] = lambda mac: (False, "a Mac pairs by itself when you connect: just press C, and say yes if macOS asks")
    g["bt_forget"] = lambda mac: ""
    g["BT_CAN_FORGET"] = False                                 # only System Settings can make a Mac forget a device
    g["cw_bt_hint"] = lambda: False
    g["rp_release_classic"] = lambda addr, progress: False
    g["rp_bt_recover"] = lambda addr, progress: False
    fix_menu(g["MENU"])
    g["MENU_NOTES"].update(NOTES)
    linux_sentry = g["sentry_module"]

    def sentry_module():
        SM, why = linux_sentry()
        if SM:
            fix_sentry(SM)
        return SM, why
    g["sentry_module"] = sentry_module
    App, Watcher = g["App"], g["Watcher"]
    App.remote_screen = remote_screen
    App.toggle_hotspot = lambda self: open_sharing(self, "hotspot (Internet Sharing)")
    App.hotspot_on = App.hotspot_off = App.toggle_hotspot
    App._rs_hotspot = lambda self: self._view_text("HOTSPOT", "On a Mac the hotspot is called Internet Sharing.\n\nSystem Settings > General > Sharing > Internet Sharing "
                                                   "is where you turn it on and choose its name and password. NETWORK > Hotspot opens that page for you.")
    old_states, old_gps = Watcher.read_states, Watcher.read_gps
    tries = {"t": -1e9}

    def read_states(self):
        old_states(self)
        self.cpu = cpu_percent()

    def read_gps(self):
        d = old_gps(self)
        if d.get("state") == "offline" and not g["SCREEN_PROC"] and time.monotonic() - tries["t"] > 30:
            tries["t"] = time.monotonic()                      # plugged in after we started: start its service now
            if gps_port():
                gps_start()
        return d

    def cable_detected():
        """Same answer as on Linux, without asking the sound system every few seconds."""
        r = g["quiet"](["pgrep", "-f", r"(^|/)direwolf( |$)|gobag\.py --ser-tnc"], 3)
        return bool(r and r.returncode == 0) or any(is_digirig(n) for n in sound_devices_slow()["out"])
    Watcher.read_states, Watcher.read_gps = read_states, read_gps
    box = g["_CABLE"]

    def cable_cached():
        if time.time() - box["t"] >= 4:
            box["v"], box["t"] = cable_detected(), time.time()
        return box["v"]
    g["cable_detected"] = cable_cached


# ---------- the doctor: one page that says what works on this Mac ----------
def doctor():
    set_environment()
    rows = []

    def row(what, good, detail=""):
        rows.append((good, what, detail))
        print("%s  %-26s %s" % ({True: "[ok]", False: "[--]", None: "[  ]"}[good], what, detail), flush=True)
    print("Go Bag Command for Mac: check-up\n")
    ver = run(["sw_vers", "-productVersion"]).strip()
    row("macOS", True, "%s on %s" % (ver, os.uname().machine))
    try:
        t = _open(GB + "/gobag.py", encoding="utf-8").read()
        row("Go Bag Command", True, re.search(r'^VERSION = "([^"]+)"', t, re.M).group(1))
    except (OSError, AttributeError):
        row("Go Bag Command", False, "gobag.py is missing: run the installer")
    row("Python", True, "%s (%s)" % (sys.version.split()[0], sys.executable))
    row("kitty (terminal)", os.path.exists(KITTY_APP), "" if os.path.exists(KITTY_APP) else "it will open in Terminal instead")
    for exe, why in (("tmux", "tabs"), ("rtl_fm", "SDR receiver"), ("rtl_power", "SDR scanning"), ("multimon-ng", "weather alerts"), ("direwolf", "APRS and packet by cable"),
                     ("gpsd", "GPS"), ("pat", "Winlink"), ("jt9", "FT8 / FT4 decoding"), ("wsprd", "WSPR decoding"), ("gen_ft8", "FT8 / FT4 sending"),
                     ("readsb", "aircraft tracker"), ("kiwix-serve", "offline library"), ("satdump", "satellite pictures")):
        p = shutil.which(exe)
        row(exe, bool(p), p or "missing (%s)" % why)
    apps = " ".join(os.path.basename(p) for p in desktop_files()).lower()
    for name, key in (("Fldigi", "fldigi"), ("WSJT-X", "wsjtx"), ("JS8Call", "js8call"), ("FreeDV", "freedv"), ("Mesh Client", "mesh-client"), ("MeshCore", "meshcore")):
        row("App: " + name, key in apps, "" if key in apps else "not in Applications")
    if not os.path.exists(GB + "/bin/gen_ft8"):
        try:
            print("      last lines of the FT8 build log:\n        " + "        ".join(_open(CACHE + "/ft8lib-build.log").readlines()[-8:]))
        except OSError:
            pass
    for mod, why in (("bleak", "Bluetooth radios"), ("sounddevice", "sound"), ("serial", "radio cables"), ("numpy", "sound")):
        try:
            __import__(mod)
            row("Python: " + mod, True, why)
        except Exception as ex:
            row("Python: " + mod, False, "%s (%s)" % (ex, why))
    d = sound_devices()
    row("Sound inputs", bool(d["in"]), "; ".join(n + (" <- radio interface" if is_digirig(n) else "") for n in d["in"]) or "none found")
    row("Sound outputs", bool(d["out"]), "; ".join(n + (" <- radio interface" if is_digirig(n) else "") for n in d["out"]) or "none found")
    g = gps_port()
    ps = _ports()
    row("Serial ports", True if ps else None, "; ".join("%s (%s)%s" % (a, c or "no description", " <- GPS" if a == g else "") for a, _, c in ps) or "none plugged in")
    row("Battery", None if not read_power().get("have") else True, "%(pct)s%%, %(st)s" % read_power() if read_power().get("have") else "no battery")
    row("Clock", ft8_time_sync()[0] is not None, ft8_time_sync()[1])
    row("Wi-Fi", True, "%s, address %s" % (wifi_dev() or "none", my_ip() or "none"))
    bad = [w for good, w, _ in rows if good is False]
    print("\n" + ("Everything is in place." if not bad else "Not in place: " + ", ".join(bad) + ". Run the installer again, or ignore what you don't use."))
    return 0


def main():
    set_environment()
    a = sys.argv[1:]
    if a[:1] == ["doctor"]:
        return doctor()
    if a[:1] == ["wifi-scan"]:
        return wifi_scan()
    if a[:1] == ["gps-start"]:
        print(gps_start()[1])
        return 0
    if a[:1] == ["gps"]:
        if len(a) > 1:
            os.makedirs(HOME + "/.config/gobag", exist_ok=True)
            with _open(HOME + "/.config/gobag/mac.json", "w") as f:
                json.dump({"gps": "" if a[1] == "auto" else a[1]}, f)
            print(gps_restart()[1])
            return 0
        for dev, vid, text in _ports():
            print("%-34s %s%s" % (dev, text, "   <- the GPS" if dev == gps_port() else ""))
        print("Choose one with:  ~/gobag/gobag gps /dev/cu.NAME   (or: gps auto)")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
