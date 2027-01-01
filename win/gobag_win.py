#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Go Bag Command, Copyright (C) Bub's Garage. The Windows layer. See the LICENSE file.
"""Go Bag Command for Windows.

gobag.py is written for Linux. The Windows build is that same file with two lines added. The first, near the top, imports this file,
which gives Python on Windows the few things gobag.py expects (signals, file paths with /, programs without a window). The second,
near the end, calls install(), which swaps the functions that talk to the operating system for Windows versions.

Also a command:  gobag_win.py open | doctor | gps [auto|COMx] | gps-start | tab NAME CODE"""
import base64, ctypes, glob, io, json, os, re, shlex, shutil, signal, socket, struct, subprocess, sys, threading, time

WIN = sys.platform == "win32"
NO_WINDOW, NEW_GROUP, NEW_CONSOLE = 0x08000000, 0x00000200, 0x00000010


# ---------- the basics, set up as soon as this is imported ----------
def fwd(p):
    return p.replace("\\", "/") if isinstance(p, str) else p


def short_path(p):
    """C:/Users/Bob Smith -> C:/Users/BOBSMI~1: some programs split their command line at spaces."""
    if WIN and " " in p:
        b = ctypes.create_unicode_buffer(600)
        if ctypes.windll.kernel32.GetShortPathNameW(p, b, 600) and " " not in b.value:
            return fwd(b.value)
    return p


_expand, _glob, _which, _replace, _kill, _run, _open, _Popen = (os.path.expanduser, glob.glob, shutil.which, os.replace, os.kill,
                                                              subprocess.run, open, subprocess.Popen)
HOME = short_path(fwd(os.environ.get("GOBAG_USER_HOME") or _expand("~")))
GB = fwd(os.environ.get("GOBAG_HOME_DIR") or HOME + "/gobag")
CACHE = HOME + "/.cache/gobag"
TABS = CACHE + "/tabs"
ADSB_RUN = CACHE + "/adsb"
TERM_DIR = GB + "/terminal"
TASK = "Go Bag Command Backup"
G = {}                                                      # gobag.py's own names, filled in by install()
SHIMS = {"paplay": ["winaudio.py", "paplay"], "parec": ["winaudio.py", "parec"], "multimon-ng": ["gobag_winradio.py", "eas"],
         "espeak-ng": ["gobag_win.py", "say"]}              # programs Windows doesn't have, done by our own Python
PRETEND = ("pactl", "bluetoothctl")                         # asked for by name; their questions are answered in translate()
NOT_HERE = ("bash", "sh", "sudo", "crontab", "xset", "xdotool", "aplay", "arecord", "ss", "ip", "iw", "nmcli", "gio", "journalctl", "rfkill",
            "xdg-settings", "gtk-launch", "chronyc", "xfconf-query", "tmux")          # (Windows may have its own bash or sudo: not those)


def program_dirs():
    pf = [fwd(os.environ.get(k, "")) for k in ("ProgramFiles", "ProgramFiles(x86)")]
    d = [GB + "/bin", GB + "/apps/direwolf", GB + "/apps/rtl-sdr"]
    for base in [p for p in pf if p] + [fwd(os.environ.get("LOCALAPPDATA", HOME)) + "/Programs", "C:/WSJT"]:
        d += [base + "/SatDump/bin", base + "/SatDump"] + [fwd(x) for x in _glob(base + "/wsjt*/bin")]
    return d


def set_environment():
    e = os.environ
    have = [p for p in e.get("PATH", "").split(os.pathsep) if p]
    first = [p.replace("/", os.sep) for p in program_dirs() if os.path.isdir(p)]
    e["PATH"] = os.pathsep.join(first + [p for p in have if p not in first])
    e["PYTHONUTF8"] = "1"
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.setdefault("HOME", HOME)
    e.setdefault("USER", e.get("USERNAME", "user"))
    for k, v in (("XDG_CONFIG_HOME", "/.config"), ("XDG_DATA_HOME", "/.local/share"), ("XDG_STATE_HOME", "/.local/state")):
        e[k] = HOME + v                                     # keeps Pat's settings and mail where Go Bag Command looks


def python(*args):
    return [fwd(sys.executable).replace("/pythonw.exe", "/python.exe"), "-X", "utf8"] + list(args)


def expanduser(p):
    if isinstance(p, str) and (p == "~" or p.startswith(("~/", "~\\"))):
        return HOME + fwd(p[1:])
    return fwd(_expand(p))


def replace(src, dst, **k):
    """Windows refuses to replace a file another tab is reading at that moment, or one marked read-only. Try for a second."""
    end = time.monotonic() + 1.0
    while True:
        try:
            return _replace(src, dst, **k)
        except PermissionError:
            if os.path.isfile(dst) and not os.access(dst, os.W_OK):
                os.chmod(dst, 0o644)
            elif time.monotonic() > end:
                raise
            time.sleep(0.03)


def which(cmd, *a, **k):
    n = os.path.basename(str(cmd))
    if n in SHIMS or n in PRETEND:
        return n
    if n in NOT_HERE:
        return None
    return fwd(_which(cmd, *a, **k))


class fcntl:
    """gobag.py uses this Linux module only to keep two tabs from saving the settings at the same moment."""
    LOCK_SH, LOCK_EX, LOCK_NB, LOCK_UN = 1, 2, 4, 8

    @staticmethod
    def flock(f, op):
        import msvcrt
        fd = f if isinstance(f, int) else f.fileno()
        at, end = os.lseek(fd, 0, os.SEEK_CUR), time.monotonic() + 10
        try:
            while True:
                os.lseek(fd, 0, os.SEEK_SET)
                try:
                    msvcrt.locking(fd, msvcrt.LK_UNLCK if op & 8 else msvcrt.LK_NBLCK, 1)
                    return
                except OSError:
                    if op & 8:
                        return
                    if op & 4 or time.monotonic() > end:
                        raise BlockingIOError(11, "locked by another program")
                    time.sleep(0.02)
        finally:
            os.lseek(fd, at, os.SEEK_SET)

    @staticmethod
    def ioctl(*a):
        raise OSError(22, "not on Windows")


class termios:
    """Named by gobag.py when it starts; the serial port code itself is swapped below."""
    B1200, B2400, B4800, B9600, B19200, B38400, B57600, B115200 = 1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200
    TIOCGWINSZ = 0
    error = OSError


class pwd:
    @staticmethod
    def getpwuid(_uid):
        import types
        return types.SimpleNamespace(pw_name=os.environ.get("USERNAME", "user"))


# ---------- processes ----------
_job = {"h": None}


def die_with_us(p):
    """Put a helper program in a Windows "job" that ends when this process does, however that happens (so the SDR is freed)."""
    if not WIN:
        return
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = ctypes.c_void_p
    k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    if not _job["h"]:
        h = k.CreateJobObjectW(None, None)
        info = ctypes.create_string_buffer(144)             # JOBOBJECT_EXTENDED_LIMIT_INFORMATION; LimitFlags is at byte 16
        struct.pack_into("<I", info, 16, 0x2000)            # kill on job close
        if h and k.SetInformationJobObject(h, 9, info, 144):
            _job["h"] = h
    if _job["h"]:
        k.AssignProcessToJobObject(_job["h"], int(p._handle))


def note_detached(pid):
    """Remember a program that must outlive the tab it was started from (the Bluetooth hub, the GPS service)."""
    try:
        os.makedirs(TABS, exist_ok=True)
        with _open(TABS + "/detached.txt", "a") as f:
            f.write("%d %.3f\n" % (pid, ps_module().Process(pid).create_time()))      # (Windows uses process numbers again)
    except Exception:
        pass


def shim(args):
    """["paplay", ...] -> our own Python doing the same job."""
    if isinstance(args, (list, tuple)) and args:
        a = [str(x) for x in args]
        s = SHIMS.get(os.path.basename(fwd(a[0])))
        if s:
            return python(GB + "/" + s[0], *(s[1:] + a[1:]))
        return a
    return args


class Popen(_Popen):
    """subprocess.Popen that accepts the Linux options gobag.py uses, and opens no console windows."""

    def __init__(self, args, *a, **kw):
        tied = kw.pop("preexec_fn", None) is not None
        apart = kw.pop("start_new_session", False)
        window = kw.pop("own_window", False)
        flags = kw.get("creationflags", 0)
        hidden = any(kw.get(k) is not None for k in ("stdin", "stdout", "stderr"))
        if WIN:
            if window:
                flags |= NEW_CONSOLE
            elif hidden and not flags & (NEW_CONSOLE | 0x8):
                flags |= NO_WINDOW
            if apart:
                flags |= NEW_GROUP
            kw["creationflags"] = flags
        if isinstance(args, (list, tuple)) and args and os.path.basename(fwd(str(args[0]))) == "direwolf" and os.path.isdir(GB + "/apps/direwolf"):
            kw.setdefault("cwd", GB + "/apps/direwolf")     # it looks for its device and symbol lists in the current folder
        super().__init__(shim(args), *a, **kw)
        if apart and not tied:
            note_detached(self.pid)
        elif hidden and not window:
            try:
                die_with_us(self)
            except Exception:
                pass


def ps_module():
    import psutil
    return psutil


def proc_name(p, cmd=None):
    """"direwolf" for direwolf.exe, "" if Windows won't say."""
    try:
        n = p.name()
    except Exception:
        try:
            n = os.path.basename(fwd((cmd or p.cmdline())[0]))
        except Exception:
            return ""
    return re.sub(r"\.exe$", "", n, flags=re.I)


def proc_line(p):
    """One process the way Linux's ps shows it: "direwolf -c C:/Users/me/direwolf-aprs.conf". Remembered, because asking is slow on Windows."""
    line = getattr(p, "_gobag_line", None)
    if line is None:
        try:
            cmd = p.cmdline()
        except Exception:
            cmd = []
        name = proc_name(p, cmd)
        if not name:
            return ""
        line = p._gobag_line = " ".join([name] + [fwd(c) for c in cmd[1:]]).strip()
    return line


def processes():
    """[(pid, line)] of every program running now."""
    out = []
    for p in ps_module().process_iter():
        line = proc_line(p)
        if line:
            out.append((p.pid, re.sub(r"^rtl_adsb\b", "readsb", line)))      # the aircraft tracker, by the name gobag.py knows it by
    return out


OURS = re.compile(r"^(pythonw?|direwolf|pat|rtl_\w+|jt9|wsprd|gen_ft8|dft_detect|\w+mod|imet4iq|satdump|powershell|cmd)$", re.I)


def detached_pids():
    out = {}
    try:
        for l in _open(TABS + "/detached.txt"):
            a, b = l.split()
            out[int(a)] = float(b)
    except (OSError, ValueError):
        pass
    return out


def kill_tree(pid, whole=True):
    """End a program and the helpers it started. What was started to run on its own (the Bluetooth hub, desktop programs) is left alone."""
    ps = ps_module()
    try:
        top = ps.Process(int(pid))
    except (ps.Error, ValueError, TypeError):
        raise ProcessLookupError(3, "no such process")
    apart = detached_pids()

    def kids(p):
        out = []
        try:
            for c in p.children():
                if abs(apart.get(c.pid, 0) - c.create_time()) < 0.1 or not OURS.match(proc_name(c)):
                    continue
                out += [c] + kids(c)
        except ps.Error:
            pass
        return out
    for p in ([] if not whole else kids(top)) + [top]:
        try:
            p.kill()
        except ps.Error:
            pass


def os_kill(pid, sig):
    if sig == 0:
        if not ps_module().pid_exists(int(pid)):
            raise ProcessLookupError(3, "no such process")
        return
    kill_tree(pid)


def fake(out="", rc=0, err=""):
    return subprocess.CompletedProcess([], rc, out, err)


def find_procs(args):
    """pgrep's options -> [(pid, line)]"""
    full, exact, pat, skip = "-f" in args, "-x" in args, "", False
    for a in args:
        if skip:
            skip = False
        elif a == "-u":
            skip = True
        elif not a.startswith("-"):
            pat = a
    rx = re.compile(pat)
    out = []
    for pid, line in processes():
        if pid == os.getpid():
            continue
        name = line.split(" ", 1)[0]
        if rx.search(line) if full else (rx.fullmatch(name) if exact else rx.search(name)):
            out.append((pid, line))
    return out


def translate(cmd):
    """The answer to a Linux command gobag.py runs, or None if it is a real program to start."""
    if isinstance(cmd, str) or not cmd:
        return None
    c = [str(x) for x in cmd]
    if c[:2] == ["sudo", "-n"]:
        c = c[2:]
    name, a = os.path.basename(fwd(c[0])), c[1:]
    if name == "systemctl":
        return systemctl(a)
    if name == "ps" and "-eo" in a:
        return fake("".join("%d %s\n" % x for x in processes()))
    if name in ("pgrep", "pkill"):
        rows = find_procs(a)
        if name == "pkill":
            for pid, _ in rows:
                try:
                    kill_tree(pid)
                except OSError:
                    pass
        return fake("".join("%d %s\n" % r if "-a" in a else "%d\n" % r[0] for r in rows), 0 if rows else 1)
    if name == "hostname" and "-I" in a:
        return fake(my_ip() + "\n")
    if name == "uname":
        import platform
        return fake(platform.platform() + "\n")
    if name == "pactl":
        if a[:1] == ["get-default-source"]:
            return fake(sound_devices()["in_default"] + "\n")
        return fake(rc=1)
    if name == "bluetoothctl":
        return bluetoothctl(a)
    if name in NOT_HERE or name == "timedatectl":
        raise FileNotFoundError(2, "not on Windows", name)
    return None


def run_shim(*popenargs, **kw):
    r = translate(popenargs[0]) if popenargs else None
    if r is None:
        return _run(*popenargs, **kw)
    if not (kw.get("text") or kw.get("universal_newlines") or kw.get("encoding")):
        r.stdout, r.stderr = r.stdout.encode(), r.stderr.encode()
    if kw.get("check") and r.returncode:
        raise subprocess.CalledProcessError(r.returncode, popenargs[0], r.stdout, r.stderr)
    return r


_strftime = time.strftime
ZONES = {"Greenwich Standard Time": "GMT", "GMT Standard Time": "GMT", "GMT Daylight Time": "BST", "Alaskan Standard Time": "AKST", "Alaskan Daylight Time": "AKDT",
         "US Mountain Standard Time": "MST", "US Eastern Standard Time": "EST", "W. Europe Standard Time": "CET", "W. Europe Daylight Time": "CEST",
         "Coordinated Universal Time": "UTC"}


def zone_short(name):
    """Windows says "Pacific Standard Time" where Linux says PST."""
    return ZONES.get(name) or ("".join(w[0] for w in name.split()) if " " in name else name)


def strftime(fmt, *t):
    if "%Z" in fmt:
        fmt = fmt.replace("%Z", zone_short(_strftime("%Z", *t)).replace("%", "%%"))
    return _strftime(fmt, *t)


def early():
    """Runs when gobag.py starts, before anything else in it."""
    set_environment()
    os.path.expanduser = expanduser
    glob.glob = lambda p, *a, **k: [fwd(x) for x in _glob(p, *a, **k)]
    os.replace = replace
    time.strftime = strftime
    time.tzname = tuple(zone_short(z) for z in time.tzname)
    shutil.which = which
    subprocess.Popen = Popen
    subprocess.run = run_shim
    if not hasattr(os, "getuid"):
        os.getuid = lambda: 1000
    for n, v in (("SIGHUP", getattr(signal, "SIGBREAK", 21)), ("SIGKILL", 9), ("SIGTSTP", 20), ("SIGQUIT", 3)):
        if not hasattr(signal, n):
            setattr(signal, n, v)
    os.kill = os_kill
    os.killpg = lambda pid, sig: os_kill(pid, sig)
    if WIN:
        sys.executable = fwd(sys.executable).replace("/pythonw.exe", "/python.exe")


def run(cmd, timeout=10):
    """The output of a command, or "" if it isn't there, fails or takes too long."""
    try:
        r = _run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, errors="replace", creationflags=NO_WINDOW if WIN else 0)
        return r.stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


def ok(cmd, timeout=20):
    try:
        return _run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, creationflags=NO_WINDOW if WIN else 0).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def note(text):
    try:
        os.makedirs(HOME + "/.cache", exist_ok=True)
        with _open(HOME + "/.cache/gobag.log", "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "windows: " + text + "\n")
    except OSError:
        pass


def cached(secs):
    """Remember a function's answer for a few seconds, so the screens can ask as often as they like."""
    def deco(fn):
        box, lock = {"t": -1e9, "v": None}, threading.Lock()

        def inner():
            with lock:
                if time.monotonic() - box["t"] > secs:
                    box["v"] = fn()
                    box["t"] = time.monotonic()
                return box["v"]
        inner.forget = lambda: box.update(t=-1e9)
        return inner
    return deco


# ---------- the hub's private socket ----------
# On Linux programs talk to the Bluetooth hub through a file only you can open. Python on Windows can't do that, so it is a local port that
# answers only to programs that can read a random key from a file in your user folder.
class Sock(socket.socket):
    def __init__(self, family=-1, type=-1, proto=-1, fileno=None):
        self._key = None
        self._unix = family == UNIX
        super().__init__(socket.AF_INET if self._unix else family, type, proto, fileno)

    def setsockopt(self, *a):
        if WIN and a[:2] == (socket.SOL_SOCKET, socket.SO_REUSEADDR):
            return None                                     # on Windows this would let two programs share one port and miss half the packets
        return super().setsockopt(*a)

    def bind(self, addr):
        if not self._unix:
            return super().bind(addr)
        super().bind(("127.0.0.1", 0))
        self._key = os.urandom(16).hex()
        with _open(addr, "w") as f:
            f.write("%d %s" % (self.getsockname()[1], self._key))

    def connect(self, addr):
        if not self._unix:
            return super().connect(addr)
        with _open(addr) as f:
            port, key = f.read().split()
        super().connect(("127.0.0.1", int(port)))
        self.sendall(key.encode())

    def accept(self):
        s, addr = super().accept()
        if self._key:
            s.settimeout(2)
            got = b""
            try:
                while len(got) < 32:
                    d = s.recv(32 - len(got))
                    if not d:
                        break
                    got += d
            except OSError:
                pass
            if got != self._key.encode():
                s.close()
                raise socket.timeout("not one of ours")
            s.settimeout(None)
        return s, addr


UNIX = 0x7001


class SocketModule:
    AF_UNIX, socket = UNIX, Sock

    def __getattr__(self, n):
        return getattr(socket, n)


# ---------- battery, processor, memory ----------
def parse_batt(raw):
    """Windows' SYSTEM_BATTERY_STATE -> the same dict Linux's read_power gives, plus watts."""
    ac, have, chg, dis, _, _, full, left, rate, est = struct.unpack("<4B3sBIIiI", raw[:24])
    if not have or not full or full == 0xFFFFFFFF:
        return dict(have=False, ac=bool(ac))
    pct = min(100, int(round(100.0 * left / full)))
    st = "charging" if chg else "discharging" if dis or not ac else "full" if pct >= 98 else "idle"
    if rate in (0, -0x80000000):
        rate = 0
    secs = None
    if st == "charging" and rate > 0:
        secs = (full - left) * 3600.0 / rate
    elif st == "discharging":
        secs = est if 0 < est < 0x7FFFFFFF else (left * 3600.0 / -rate if rate < 0 else None)
    return dict(have=True, ac=bool(ac), pct=pct, st=st, secs=secs or None, watts=abs(rate) / 1000.0 or None)


@cached(5)
def _batt():
    b = ctypes.create_string_buffer(32)
    try:
        if ctypes.windll.powrprof.CallNtPowerInformation(5, None, 0, b, 32) == 0:
            return parse_batt(b.raw)
    except (OSError, AttributeError):
        pass
    return dict(have=False, ac=True)


def read_power():
    d = dict(_batt())
    d.pop("watts", None)
    return d


def laptop_watts():
    p = _batt()
    w = p.get("watts")
    return (w, {"discharging": "Discharging", "charging": "Charging"}.get(p.get("st"), "")) if w else (None, "")


def win_open(path, *a, **k):
    """gobag.py reads a few Linux status files. Answer the ones Windows can answer; the rest say "no such file", which it expects."""
    if isinstance(path, str) and path.startswith(("/proc/", "/sys/", "/etc/")):
        if path == "/proc/meminfo":
            m = ps_module().virtual_memory()
            return io.StringIO("MemTotal: %d kB\nMemAvailable: %d kB\n" % (m.total // 1024, m.available // 1024))
        if path == "/proc/asound/cards":
            return io.StringIO("USB" if any(is_digirig(n) for n in sound_devices_slow()["out"]) else "")
        raise FileNotFoundError(2, "No such file or directory", path)
    return _open(path, *a, **k)


# ---------- sound devices ----------
NO_SOUND = {"in": [], "out": [], "in_default": "", "out_default": ""}


def _ask_sound():
    t = run(python(GB + "/winaudio.py", "list"), 15)
    try:
        d = json.loads(t.strip().splitlines()[-1])
        return d if set(NO_SOUND) <= set(d) else dict(NO_SOUND)
    except (ValueError, IndexError):
        return dict(NO_SOUND)


sound_devices = cached(8)(_ask_sound)
_slow = {"ports": None, "t": 0.0}


def sound_devices_slow():
    """For the menu, which asks all the time: look again only every 2 minutes, or as soon as something with a serial port is plugged in or out."""
    ports = tuple(_ports())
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
    return False, None                                      # (muted, volume %): not looked up on Windows


def card_core(name):
    """The card itself, from "Microphone (2- USB PnP Sound Device)" or "Speakers (USB PnP Sound Device):7" -> "USB PnP Sound Device"."""
    m = re.search(r"\((?:\d+- ?)?(.+?)\)(?::\d+)?$", name)
    return (m.group(1) if m else re.sub(r":\d+$", "", name)).strip().lower()


def audio_cards(text=None):
    if text is not None:
        return G["_linux_audio_cards"](text)
    d = sound_devices()
    outs = {card_core(n) for n in d["out"]}
    return [(n, n, is_digirig(n)) for n in d["in"] if card_core(n) in outs or is_digirig(n)]


def direwolf_conf(kind, call, ssid, card, ptt):
    """Direwolf on Windows looks for a piece of the sound card's name, in quotes. Windows gives it only the first 31 letters of each name."""
    t = G["_linux_direwolf_conf"](kind, call, ssid, card, ptt)
    out = next((o for o in sound_devices()["out"] if card_core(o) == card_core(card)), card)
    q = lambda s: '"' + re.sub(r":\d+$", "", s)[:31].replace('"', '""') + '"'
    return t.replace("ADEVICE plughw:CARD=%s,DEV=0" % card, "ADEVICE %s %s" % (q(card), q(out)))


def say(text):
    """The joke alarm asks espeak-ng for a voice and wants a WAV file back. Windows has its own voice."""
    out = CACHE + "/voice-%d.wav" % os.getpid()
    os.makedirs(CACHE, exist_ok=True)
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Rate = -2; "
          "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(22050, 'Sixteen', 'Mono'); "
          "$s.SetOutputToWaveFile($env:GB_OUT, $f); $s.Speak($env:GB_SAY); $s.Dispose()")
    try:
        _run(["powershell.exe", "-NoProfile", "-Command", ps], env=dict(os.environ, GB_OUT=out, GB_SAY=text), stdin=subprocess.DEVNULL,
             stdout=subprocess.DEVNULL, timeout=30, check=True, creationflags=NO_WINDOW)
        with _open(out, "rb") as f:
            os.write(sys.stdout.fileno(), f.read()) if not WIN else (__import__("msvcrt").setmode(1, os.O_BINARY), sys.stdout.buffer.write(f.read()))
        return 0
    except (OSError, subprocess.SubprocessError):
        return 1
    finally:
        try:
            os.remove(out)
        except OSError:
            pass


# ---------- serial ports and the GPS ----------
def port_info():
    """[(device, USB maker number or None, description)]"""
    out = []
    try:
        from serial.tools import list_ports
        for p in list_ports.comports():
            if "BTHENUM" in (p.hwid or ""):                 # Windows makes COM ports for paired Bluetooth devices: not cables
                continue
            out.append((p.device, p.vid, " ".join(str(x) for x in (p.description, p.manufacturer, p.product) if x)))
    except Exception:
        pass
    return sorted(out, key=lambda x: (len(x[0]), x[0]))


_ports = cached(3)(port_info)


def pick_gps(ports, chosen=""):
    """Which serial port is the GPS: the chosen one, else a u-blox or anything that calls itself a GPS."""
    if chosen and any(d.upper() == chosen.upper() for d, _, _ in ports):
        return chosen.upper()
    for d, vid, text in ports:
        if vid == 0x1546 or re.search(r"u-?blox|gps|gnss", text, re.I):
            return d
    return None


def saved_gps():
    try:
        return json.load(_open(HOME + "/.config/gobag/windows.json")).get("gps", "")
    except (OSError, ValueError, AttributeError):
        return ""


def gps_port():
    return pick_gps(_ports(), saved_gps())


def serial_ports():
    g = gps_port()
    return [d for d, _, _ in _ports() if d != g]


def ft8_port(saved=""):
    rows = _ports()
    if saved and any(d.upper() == saved.upper() for d, _, _ in rows):
        return saved
    g = gps_port()
    rows = [r for r in rows if r[0] != g]
    for d, vid, text in rows:                               # the Digirig's serial chip is a Silicon Labs CP2102
        if vid == 0x10C4 or re.search(r"cp210|silicon|digirig", text, re.I):
            return d
    return next((d for d, vid, _ in rows if vid), None)


def ser_dev_name(dev):
    t = next((x for d, _, x in _ports() if d == dev), "")
    m = re.match(r"(.+?)\s*\(COM\d+\)", t)
    return "%s (%s)" % (dev, m.group(1)[:34]) if m else dev


def serial_open(port, baud=9600):
    """Opens a port with both control lines off, so a radio on it doesn't start transmitting."""
    import serial
    s = serial.Serial()
    s.port, s.baudrate, s.timeout, s.write_timeout = port, baud, 0.2, 3
    s.rts = s.dtr = False
    try:
        s.open()
    except serial.SerialException as ex:
        t = str(ex)
        code = 2 if "FileNotFound" in t or "cannot find" in t else 16 if "PermissionError" in t or "denied" in t else 5
        raise OSError(code, {2: "that port isn't there", 16: "another program is using it", 5: "Windows couldn't open it"}[code])
    return s


def make_serial_classes(g):
    Base, Err = g["SerialTransport"], g["BtLinkError"]

    class SerialTransport(Base):
        def open(self):
            if self.baud not in g["SER_BAUDS"]:
                raise Err("%d baud isn't a speed this program can use (try 9600 or 19200)" % self.baud)
            try:
                self.fd = serial_open(self.dev, self.baud)
                self.fd.rts = self.fd.dtr = True            # what Linux does when it opens a port; TNCs expect it
            except OSError as ex:
                raise Err(g["ser_why"](ex))

        def read(self, timeout=1.0):
            try:
                self.fd.timeout = timeout
                d = self.fd.read(1)
                return (d + self.fd.read(self.fd.in_waiting)) if d else None
            except Exception:
                return b""

        def write(self, data):
            with self.wlock:
                self.fd.write(data)

        def close(self):
            f, self.fd = self.fd, None
            try:
                f is not None and f.close()
            except Exception:
                pass

    class Ptt(g["Ptt"]):
        def open(self):
            self.fd = serial_open(self.port)

        def set(self, on):
            if self.fd is not None:
                self.fd.rts, self.fd.dtr = bool(on and self.line == "RTS"), bool(on and self.line == "DTR")

        def close(self):
            try:
                self.set(False)
                self.fd.close()
            except Exception:
                pass
            self.fd = None
    return SerialTransport, Ptt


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
        return Popen(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)


def gps_start():
    """Start the GPS service on the GPS receiver, if one is plugged in and it isn't running. -> (ok, what happened)"""
    if port_listening(2947):
        return True, "The GPS service is already running"
    port = gps_port()
    if not port:
        return False, "No GPS receiver was found. If yours is plugged in, choose its port:  ~\\gobag\\gobag gps COM5"
    try:
        p = detached(python(GB + "/gobag_winradio.py", "gpsd", port), "gps.log")
    except OSError as ex:
        return False, "Couldn't start the GPS service: %s" % ex
    for _ in range(24):
        if port_listening(2947):
            return True, "GPS service started on %s" % port
        if p.poll() is not None:
            break
        time.sleep(0.25)
    return False, "The GPS service did not start - see %s/gps.log" % CACHE


def gps_restart():
    for pid, _ in find_procs(["-f", r"gobag_winradio\.py gpsd"]):
        kill_tree(pid)
    time.sleep(0.5)
    _ports.forget()
    return gps_start()


# ---------- the aircraft tracker ----------
def adsb_running():
    return bool(find_procs(["-f", r"gobag_winradio\.py adsb"]))


def adsb_start():
    if not which("rtl_adsb"):
        return False
    if adsb_running():
        return True
    cmd = python(GB + "/gobag_winradio.py", "adsb", ADSB_RUN)
    h = G["settings"]().get("home") if G else None
    if h and len(h) == 2:
        cmd += ["%.4f" % h[0], "%.4f" % h[1]]
    try:
        p = detached(cmd, "adsb.log")
    except OSError as ex:
        note("aircraft tracker: %s" % ex)
        return False
    time.sleep(2.5)
    return p.poll() is None                                 # with no SDR plugged in it stops right away


def adsb_stop():
    for pid, _ in find_procs(["-f", r"gobag_winradio\.py adsb"]):
        kill_tree(pid)
    for f in _glob(ADSB_RUN + "/*.json"):
        try:
            os.remove(f)
        except OSError:
            pass
    return True


def systemctl(args):
    args = [a for a in args if not a.startswith("-")]
    act, units = (args[0] if args else ""), args[1:]
    if act == "is-active":
        st = ["active" if u == "readsb" and adsb_running() else "inactive" for u in units]
        return fake("\n".join(st) + "\n", 0 if "active" in st else 3)
    if act == "is-enabled":
        return fake("disabled\n", 1)
    if act in ("reboot", "poweroff"):
        return fake(rc=0 if ok(["shutdown.exe", "/r" if act == "reboot" else "/s", "/t", "0"], 30) else 1)
    if units and units[0].startswith("gpsd"):
        good, why = gps_restart()
        note(why)
        return fake(rc=0 if good else 1, err=why)
    if units and units[0] == "readsb":
        good = adsb_start() if act in ("start", "enable", "restart") else adsb_stop()
        return fake(rc=0 if good else 1)
    return fake(rc=1, err="not on Windows")


# ---------- Bluetooth pairing ----------
def bluetoothctl(a):
    """Go Bag Command's Bluetooth screens ask bluetoothctl. These are the same answers from Windows."""
    what = a[0] if a else ""
    if what == "--version":
        return fake("Windows Bluetooth\n")
    if what in ("devices", "info", "pair", "remove"):
        t = run(python(GB + "/gobag_win.py", "bt-" + what, *a[1:]), 45 if what == "pair" else 12)
        return fake(t, 0 if t else 1)
    return fake(rc=0 if what == "trust" else 1, err="not needed on Windows")


def bt_command(what, addr=""):
    """Runs as its own program: devices | info ADDRESS | pair ADDRESS | remove ADDRESS"""
    import asyncio
    from winrt.windows.devices.bluetooth import BluetoothDevice, BluetoothLEDevice
    from winrt.windows.devices.enumeration import DeviceInformation, DevicePairingKinds, DevicePairingResultStatus

    async def devices():
        seen = {}
        for cls in (BluetoothLEDevice, BluetoothDevice):
            for d in await DeviceInformation.find_all_async_aqs_filter(cls.get_device_selector_from_pairing_state(True)):
                m = re.findall(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", d.id, re.I)
                if m:
                    seen.setdefault(m[-1].upper(), d.name or "(no name)")
        for k, n in seen.items():
            print("Device %s %s" % (k, n))

    async def info():
        paired = False
        for cls in (BluetoothLEDevice, BluetoothDevice):
            d = await cls.from_bluetooth_address_async(int(addr.replace(":", ""), 16))
            if d is not None:
                di = await DeviceInformation.create_from_id_async(d.device_information.id)
                paired = paired or di.pairing.is_paired
                d.close()
        print("Device %s\n\tPaired: %s" % (addr, "yes" if paired else "no"))

    async def pair():
        d = await BluetoothLEDevice.from_bluetooth_address_async(int(addr.replace(":", ""), 16))
        if d is None:
            print("Windows can't see the radio. Scan again with the radio in pairing mode")
            return
        di = await DeviceInformation.create_from_id_async(d.device_information.id)
        if di.pairing.is_paired:
            print("Already paired")
            return
        custom = di.pairing.custom
        custom.add_pairing_requested(lambda _s, args: args.accept())
        r = await custom.pair_async(DevicePairingKinds.CONFIRM_ONLY)
        print("Paired" if r.status == DevicePairingResultStatus.PAIRED else "Windows said: " + str(r.status).split(".")[-1].lower().replace("_", " "))

    async def remove():
        for cls in (BluetoothLEDevice, BluetoothDevice):
            d = await cls.from_bluetooth_address_async(int(addr.replace(":", ""), 16))
            if d is not None:
                di = await DeviceInformation.create_from_id_async(d.device_information.id)
                if di.pairing.is_paired:
                    r = await di.pairing.unpair_async()
                    print("Windows said: " + str(r.status).split(".")[-1].lower().replace("_", " "))
                d.close()
    try:
        asyncio.run({"devices": devices, "info": info, "pair": pair, "remove": remove}[what]())
    except Exception as ex:
        print("Bluetooth: %s" % (str(ex) or ex.__class__.__name__))
    return 0


# ---------- Wi-Fi ----------
class GUID(ctypes.Structure):
    _fields_ = [("b", ctypes.c_ubyte * 16)]


class SSID(ctypes.Structure):
    _fields_ = [("n", ctypes.c_uint32), ("s", ctypes.c_ubyte * 32)]


class WlanInfo(ctypes.Structure):
    _fields_ = [("guid", GUID), ("desc", ctypes.c_uint16 * 256), ("state", ctypes.c_uint32)]


class BssEntry(ctypes.Structure):
    _fields_ = [("ssid", SSID), ("phy", ctypes.c_uint32), ("bssid", ctypes.c_ubyte * 6), ("kind", ctypes.c_uint32), ("phytype", ctypes.c_uint32),
                ("rssi", ctypes.c_int32), ("quality", ctypes.c_uint32), ("inreg", ctypes.c_ubyte), ("beacon", ctypes.c_uint16),
                ("ts", ctypes.c_uint64), ("hts", ctypes.c_uint64), ("cap", ctypes.c_uint16), ("freq", ctypes.c_uint32),
                ("nrates", ctypes.c_uint32), ("rates", ctypes.c_uint16 * 126), ("ie_off", ctypes.c_uint32), ("ie_len", ctypes.c_uint32)]


class Assoc(ctypes.Structure):
    _fields_ = [("state", ctypes.c_uint32), ("mode", ctypes.c_uint32), ("profile", ctypes.c_uint16 * 256), ("ssid", SSID), ("kind", ctypes.c_uint32),
                ("bssid", ctypes.c_ubyte * 6), ("phytype", ctypes.c_uint32), ("phyidx", ctypes.c_uint32), ("quality", ctypes.c_uint32)]


def ssid_text(s):
    return bytes(s.s[:min(s.n, 32)]).decode("utf-8", "replace").strip("\0")


class Wlan:
    """Windows' own Wi-Fi functions (wlanapi.dll). They answer the same in every language, unlike the netsh command."""

    def __enter__(self):
        self.dll = ctypes.WinDLL("wlanapi")
        self.h, v = ctypes.c_void_p(), ctypes.c_uint32()
        if self.dll.WlanOpenHandle(2, None, ctypes.byref(v), ctypes.byref(self.h)):
            raise OSError("Windows' Wi-Fi service isn't running")
        return self

    def __exit__(self, *a):
        self.dll.WlanCloseHandle(self.h, None)

    def cards(self):
        p = ctypes.c_void_p()
        if self.dll.WlanEnumInterfaces(self.h, None, ctypes.byref(p)) or not p:
            return []
        n = ctypes.cast(p, ctypes.POINTER(ctypes.c_uint32))[0]
        out = [WlanInfo.from_buffer_copy(ctypes.string_at(p.value + 8 + i * ctypes.sizeof(WlanInfo), ctypes.sizeof(WlanInfo))) for i in range(min(n, 8))]
        self.dll.WlanFreeMemory(p)
        return out

    def query(self, card, what):
        size, p = ctypes.c_uint32(), ctypes.c_void_p()
        if self.dll.WlanQueryInterface(self.h, ctypes.byref(card.guid), what, None, ctypes.byref(size), ctypes.byref(p), None) or not p:
            return b""
        d = ctypes.string_at(p, size.value)
        self.dll.WlanFreeMemory(p)
        return d

    def radio_on(self, card):
        d = self.query(card, 4)                             # {count, {number, software, hardware}...}: 1 = on, 2 = off
        if len(d) < 16:
            return None
        n = struct.unpack_from("<I", d)[0]
        return any(struct.unpack_from("<III", d, 4 + 12 * i)[1:] == (1, 1) for i in range(min(n, 64)) if len(d) >= 16 + 12 * i)

    def heard(self, card, scan=True):
        if scan:
            self.dll.WlanScan(self.h, ctypes.byref(card.guid), None, None, None)
            time.sleep(4)                                   # Windows allows itself 4 seconds for a scan
        p = ctypes.c_void_p()
        rc = self.dll.WlanGetNetworkBssList(self.h, ctypes.byref(card.guid), None, 3, False, None, ctypes.byref(p))
        if rc == 5:
            raise PermissionError("Windows blocks Wi-Fi scans: turn on Location in Windows Settings > Privacy")
        if rc or not p:
            return []
        size = ctypes.cast(p, ctypes.POINTER(ctypes.c_uint32))[0]
        d = ctypes.string_at(p, size)
        self.dll.WlanFreeMemory(p)
        return parse_bss(d)


def security(ies, cap):
    """Kind of protection, from what a network's beacon says."""
    rsn = wpa = None
    i = 0
    while i + 2 <= len(ies):
        t, n = ies[i], ies[i + 1]
        b = ies[i + 2:i + 2 + n]
        if t == 48:
            rsn = b
        elif t == 221 and b[:4] == b"\x00\x50\xf2\x01":
            wpa = b
        i += 2 + n
    if rsn is not None:
        kinds = set()
        try:
            p = 6 + 2 + 4 * struct.unpack_from("<H", rsn, 6)[0]
            for k in range(struct.unpack_from("<H", rsn, p)[0]):
                kinds.add(rsn[p + 5 + 4 * k])
        except (struct.error, IndexError):
            pass
        if kinds & {8, 9, 24, 25}:
            return "WPA3"
        return "WPA3 802.1X" if kinds & {12, 13} else "WPA2 802.1X" if kinds & {1, 5} else "WPA2"
    return "WPA" if wpa is not None else "WEP" if cap & 0x10 else "open"


def channel(khz):
    f = khz // 1000
    if f == 2484:
        return 14, "2.4 GHz"
    if f < 3000:
        return (f - 2407) // 5, "2.4 GHz"
    if f >= 5950:
        return (f - 5950) // 5, "6 GHz"
    return (f - 5000) // 5, "5 GHz"


def parse_bss(d):
    """The list WlanGetNetworkBssList gives -> rows for Sentry Scanner."""
    out, size = [], ctypes.sizeof(BssEntry)
    for i in range(struct.unpack_from("<I", d, 4)[0]):
        at = 8 + i * size
        if at + size > len(d):
            break
        e = BssEntry.from_buffer_copy(d[at:at + size])
        ch, band = channel(e.freq)
        out.append({"bssid": ":".join("%02X" % x for x in e.bssid), "ssid": ssid_text(e.ssid), "chan": str(ch), "band": band, "rssi": e.rssi,
                    "sec": security(d[at + e.ie_off:at + e.ie_off + e.ie_len], e.cap)})
    return out


def my_ip():
    """This computer's address on its own network. A VPN changes the default route, so the Wi-Fi and cable addresses are looked at first."""
    try:
        ps = ps_module()
        up = {n for n, s in ps.net_if_stats().items() if s.isup}
        best = []
        for n, addrs in ps.net_if_addrs().items():
            for a in addrs:
                if a.family == socket.AF_INET and n in up and not a.address.startswith(("127.", "169.254.")):
                    skip = re.search(r"vEthernet|VirtualBox|VMware|WSL|Loopback|Tailscale|WireGuard|VPN|TAP|TUN", n, re.I)
                    best.append((bool(skip), 0 if re.search(r"wi-?fi|wireless|wlan", n, re.I) else 1, a.address))
        if best and not min(best)[0]:
            return min(best)[2]
    except Exception:
        pass
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))                         # sends nothing: only asks which address would be used
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


_wifi = {"dbm": None, "q": 0}


def read_net(prev=None):
    n = dict(radio=None, dev="", state="", conn="", ap=False, ssid="", ip="", clients=0, signal=None, sig_t=0)
    _wifi["dbm"] = None
    try:
        with Wlan() as w:
            cards = w.cards()
            if not cards:
                return n
            c = next((x for x in cards if x.state == 1), cards[0])
            n["dev"], n["radio"] = "Wi-Fi", w.radio_on(c)
            if c.state == 1:
                d = w.query(c, 7)
                if len(d) >= ctypes.sizeof(Assoc):
                    a = Assoc.from_buffer_copy(d[:ctypes.sizeof(Assoc)])
                    n.update(state="connected", ssid=ssid_text(a.ssid) or "connected", signal=a.quality, sig_t=time.time(), ip=my_ip())
                    _wifi.update(q=a.quality, dbm=int(a.quality / 2 - 100))
    except (OSError, AttributeError):
        pass
    return n


def wifi_signal():
    return ("Wi-Fi", _wifi["q"], _wifi["dbm"]) if _wifi["dbm"] is not None else None


def nm_run(args, timeout=30):
    if args[:2] == ["radio", "wifi"]:
        t = run(python(GB + "/gobag_win.py", "wifi-radio", args[2]), 20).strip()
        return (True, "") if t == "ok" else (False, t[:80] or "Windows refused")
    return False, "not on Windows"


def wifi_radio(on):
    """Runs as its own program: the same switch as Windows' Wi-Fi button."""
    import asyncio
    from winrt.windows.devices.radios import Radio, RadioAccessStatus, RadioKind, RadioState

    async def go():
        await Radio.request_access_async()
        for r in await Radio.get_radios_async():
            if r.kind == RadioKind.WI_FI:
                st = await r.set_state_async(RadioState.ON if on else RadioState.OFF)
                return "ok" if st == RadioAccessStatus.ALLOWED else "Windows refused"
        return "no Wi-Fi adapter was found"
    try:
        print(asyncio.run(go()))
    except Exception as ex:
        print(str(ex) or ex.__class__.__name__)
    return 0


def open_hotspot(app):
    launch("ms-settings:network-mobilehotspot")
    app.say("Windows calls this Mobile hotspot. Opening its page: the switch, name and password are there.")


def rdp_on():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Terminal Server") as k:
            return winreg.QueryValueEx(k, "fDenyTSConnections")[0] == 0
    except (OSError, ImportError):
        return False


def remote_screen(self):
    while True:
        i = self._menu("REMOTE ACCESS", ["Remote Desktop is %s" % ("ON" if rdp_on() else "OFF"), "Open the Remote Desktop settings", "Back"], 1,
                       "From another device, connect a Remote Desktop app to  %s   (Windows Home can't be controlled this way; Pro can)" % (my_ip() or "(no network)"))
        if i != 1:
            return
        launch("ms-settings:remotedesktop")


# ---------- the clock ----------
_clock = {"t": -1e9, "try": -1e9, "off": None}


def sntp(host, timeout=2.0):
    """How far this computer's clock is off, in seconds (+ = fast), or None."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        t0 = time.time()
        s.sendto(b"\x23" + 47 * b"\0", (host, 123))
        d, _ = s.recvfrom(512)
        t3 = time.time()
    except OSError:
        return None
    finally:
        s.close()
    if len(d) < 48 or d[1] in (0, 16):
        return None
    ts = lambda at: struct.unpack_from(">I", d, at)[0] - 2208988800 + struct.unpack_from(">I", d, at + 4)[0] / 2.0 ** 32
    return -((ts(32) - t0) + (ts(40) - t3)) / 2


def ft8_time_sync():
    """(offset in seconds or None, text), checked against internet time in the background."""
    now = time.monotonic()

    def check():
        for h in ("time.cloudflare.com", "pool.ntp.org", "time.windows.com"):
            v = sntp(h)
            if v is not None:
                _clock.update(off=v, t=time.monotonic())
                return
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
_awake = {"on": False}


def awake_hold():
    if not _awake["on"]:
        _awake["on"] = True
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint32(0x80000003))     # keep the computer and the screen awake
        except (OSError, AttributeError):
            pass
        tmux("set", "-g", "lock-after-time", "0")


def awake_release():
    if _awake["on"]:
        _awake["on"] = False
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint32(0x80000000))
        except (OSError, AttributeError):
            pass
        G["lock_setup_tmux"]()


# ---------- backups ----------
def backup_target():
    chosen = (G["settings"]().get("backup_dir") or "").strip()
    if chosen:
        d = expanduser(chosen)
        try:
            os.makedirs(d, exist_ok=True)
            if os.access(d, os.W_OK):
                return d, "your folder (%s)" % chosen
        except OSError:
            pass                                            # e.g. the USB stick is not plugged in: use the automatic place
    try:
        for p in ps_module().disk_partitions():
            if "removable" in p.opts and p.fstype and os.access(p.mountpoint, os.W_OK):
                return fwd(p.mountpoint).rstrip("/") + "/GoBagBackups", "USB stick"
    except OSError:
        pass
    return HOME + "/Backups", "this computer (Backups folder)"


def backup_xml(st, exe, script):
    """What Windows' Task Scheduler needs, or None when there is no daily or weekly backup. Unlike its usual settings, it also runs on battery,
    and catches up when the computer was off at the chosen time."""
    from xml.sax.saxutils import escape
    when = st.get("backup_when", "daily")
    if not st.get("autobackup", True) or when not in ("daily", "weekly"):
        return None
    try:
        h, m = [int(x) for x in str(st.get("backup_time", "02:30")).split(":")]
    except ValueError:
        h, m = 2, 30
    days = "<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>" if when == "daily" else \
           "<ScheduleByWeek><WeeksInterval>1</WeeksInterval><DaysOfWeek><Sunday /></DaysOfWeek></ScheduleByWeek>"
    return ('<?xml version="1.0" encoding="UTF-16"?>\n<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
            "<Triggers><CalendarTrigger><StartBoundary>2026-01-04T%02d:%02d:00</StartBoundary><Enabled>true</Enabled>%s</CalendarTrigger></Triggers>\n"
            "<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>"
            "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable>"
            "<ExecutionTimeLimit>PT2H</ExecutionTimeLimit></Settings>\n"
            '<Actions><Exec><Command>%s</Command><Arguments>-X utf8 "%s" --backup</Arguments></Exec></Actions>\n</Task>\n'
            % (h, m, days, escape(exe.replace("/", "\\")), escape(script.replace("/", "\\"))))


def backup_apply_schedule():
    want = backup_xml(G["settings"](), sys.executable.replace("/python.exe", "/pythonw.exe"), GB + "/gobag.py")
    mark = CACHE + "/backup-task.xml"
    try:
        have = _open(mark, encoding="utf-16").read()
    except (OSError, UnicodeError):
        have = None
    if want is None:
        if have is not None:
            ok(["schtasks.exe", "/Delete", "/TN", TASK, "/F"])
            os.remove(mark)
        return True
    if have == want:
        return True
    try:
        os.makedirs(CACHE, exist_ok=True)
        with _open(mark, "w", encoding="utf-16") as f:
            f.write(want)
    except OSError:
        return False
    if ok(["schtasks.exe", "/Create", "/TN", TASK, "/XML", mark.replace("/", "\\"), "/F"]):
        return True
    os.remove(mark)
    return False


# ---------- tabs (Windows Terminal) ----------
def wt_exe():
    if os.environ.get("GOBAG_WT"):                          # (for the tests)
        return os.environ["GOBAG_WT"]
    p = TERM_DIR + "/wt.exe"
    return p if os.path.exists(p) else fwd(_which("wt"))


def wt(*args):
    exe = wt_exe()
    if not exe:
        return False
    try:
        _Popen([exe, "-w", "gobag"] + list(args), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError as ex:
        note("Windows Terminal: %s" % ex)
        return False


def tab_records():
    """[(name, pid)] of the open tabs, in the order they were opened (the order they stand in)."""
    rows = []
    for f in _glob(TABS + "/*.json"):
        try:
            d = json.load(_open(f))
            if d["pid"]:
                alive = ps_module().pid_exists(d["pid"]) and abs(ps_module().Process(d["pid"]).create_time() - d["ctime"]) < 2
            else:
                alive = time.time() - d["t"] < 12           # just asked for, not running yet
        except (OSError, ValueError, KeyError):
            continue
        except Exception:                                   # it ended while we looked
            alive = False
        if alive:
            rows.append((0 if d["name"] == "MENU" else 1, d["t"], d["name"], d["pid"]))
        else:
            try:
                os.remove(f)
            except OSError:
                pass
    return [(n, p) for _, _, n, p in sorted(rows, key=lambda r: r[:3])]


def tab_note(name, pid=0):
    os.makedirs(TABS, exist_ok=True)
    f = "%s/%s.json" % (TABS, re.sub(r"[^A-Za-z0-9_-]", "_", name))
    t = time.time()
    if pid:
        try:
            t = json.load(_open(f))["t"]
        except (OSError, ValueError, KeyError):
            pass
    with _open(f, "w") as h:
        json.dump(dict(name=name, pid=pid, t=t, ctime=ps_module().Process(pid).create_time() if pid else 0), h)


def tabs_on():
    return bool(os.environ.get("GOBAG_TAB")) and bool(wt_exe())


def tab_list():
    return {n: str(i) for i, (n, _) in enumerate(tab_records())}


def tab_command(name, cmd, own):
    code = base64.urlsafe_b64encode(json.dumps([cmd, bool(own)]).encode()).decode()
    return [x.replace("/", "\\") if x.lower().endswith((".exe", ".py")) else x for x in python(GB + "/gobag_win.py", "tab", name, code)]


def open_tab(name, cmd, own=False, background=False):
    """Open (or switch to) a tab. own=True for our own screens (no 'press Enter' at the end)."""
    wins = tab_list()
    if name in wins:
        if not background:
            wt("focus-tab", "-t", wins[name])
        return "switched"
    tab_note(name)
    args = ["new-tab", "-p", "Go Bag Command", "--title", name, "--suppressApplicationTitle"] + tab_command(name, cmd, own)
    if background:
        args += [";", "focus-tab", "-t", wins.get(os.environ.get("GOBAG_TAB", ""), "0")]
    return "opened" if wt(*args) else "failed"


def open_term_window(name, cmd):
    try:
        Popen(tab_command(name, cmd, False), own_window=True, start_new_session=True)
        return True
    except OSError:
        return False


LOCK_AFTER, LOCKED = CACHE + "/lock-after", CACHE + "/locked"


def put_file(path, text=""):
    try:
        os.makedirs(CACHE, exist_ok=True)
        with _open(path, "w") as f:
            f.write(text)
    except OSError:
        pass


def tmux(*a):
    """The tab commands gobag.py gives to tmux, done with Windows Terminal."""
    what = a[0] if a else ""
    target = a[a.index("-t") + 1].lstrip(":") if "-t" in a else ""
    if what == "select-window":
        wt("focus-tab", "-t", str(int(target)) if target.isdigit() else "0")
    elif what in ("next-window", "previous-window"):
        wt("focus-tab", "--next" if what[0] == "n" else "--previous")
    elif what == "kill-window":
        rows = tab_records()
        if target.isdigit() and int(target) < len(rows) and rows[int(target)][1]:
            try:
                kill_tree(rows[int(target)][1])
            except OSError:
                pass
    elif what == "kill-session":
        close_all()
    elif what == "set" and "lock-after-time" in a:
        put_file(LOCK_AFTER, a[-1])
    elif what in ("lock-server", "lock-session"):
        put_file(LOCKED)
    else:
        return None
    return fake()


def go_menu():
    tmux("select-window", "-t", ":0")


def close_all():
    """Exit: every other tab first, then this one."""
    me = os.environ.get("GOBAG_TAB", "")
    mine = 0
    for name, pid in tab_records():
        if name == me:
            mine = pid
        elif pid:
            try:
                kill_tree(pid)
            except OSError:
                pass
    if mine and mine != os.getpid():
        try:
            kill_tree(mine, whole=False)
        except OSError:
            pass
        os._exit(0)


def run_line(cmd):
    """Runs one of gobag.py's shell command lines:  [cd FOLDER &&] [NAME=value ...] program arguments"""
    if cmd == "!shell":
        os.chdir(HOME)
        print("Type  exit  to close this. Go Bag Command's own programs (direwolf, rtl_test, pat, jt9) work here.\n")
        return subprocess.call([_which("powershell") or os.environ.get("COMSPEC", "cmd.exe"), "-NoLogo"] if _which("powershell") else [os.environ.get("COMSPEC", "cmd.exe")])
    env, rc = dict(os.environ), 0
    parts, cur = [], []
    for t in shlex.split(cmd):
        if t == "&&":
            parts.append(cur)
            cur = []
        else:
            cur.append(t)
    for w in parts + [cur]:
        if not w:
            continue
        if w[0] == "cd":
            os.chdir(expanduser(w[1]) if len(w) > 1 else HOME)
            continue
        while w and re.match(r"[A-Za-z_]\w*=", w[0]):
            k, _, v = w.pop(0).partition("=")
            env[k] = v
        if not w:
            continue
        if w[0] in ("python3", "python") or fwd(w[0]) == fwd(sys.executable):
            w = python(*w[1:])
        try:
            rc = subprocess.call(w, env=env)
        except OSError as ex:
            print("Couldn't start %s: %s" % (w[0], ex.strerror or ex))
            rc = 1
        if rc:
            break
    return rc


def tab_main(name, code):
    """What runs in every tab: notes that the tab exists, runs the program, and keeps the tab open if a program (not a screen) stops."""
    signal.signal(signal.SIGINT, lambda *a: None)           # Ctrl+C is for the program in the tab
    cmd, own = json.loads(base64.urlsafe_b64decode(code))
    os.environ["GOBAG_TAB"] = name
    tab_note(name, os.getpid())
    if WIN:
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)    # so Direwolf's and Pat's own text shows accents and degree signs
    if cmd == "!menu":
        for f in (LOCKED,):
            try:
                os.remove(f)
            except OSError:
                pass
        threading.Thread(target=gps_start, daemon=True).start()
        subprocess.call(python(GB + "/gobag.py", "--lock", "--boot"))
        while subprocess.call(python(GB + "/gobag.py")):
            print("\nThe menu stopped with an error (see above). It starts again in 10 seconds.")
            time.sleep(10)
        own = True
    else:
        try:
            rc = run_line(cmd)
        except Exception as ex:
            print("%s: %s" % (name, ex))
            own = False
    try:
        os.remove("%s/%s.json" % (TABS, re.sub(r"[^A-Za-z0-9_-]", "_", name)))
    except OSError:
        pass
    if not own:
        print("\n[ %s has stopped. Press Enter to close this tab ]" % name)
        try:
            sys.stdin.readline()
        except (OSError, ValueError):
            pass
    return 0


def open_main():
    """The desktop icon runs this."""
    rows = tab_records()
    if any(n == "MENU" for n, _ in rows):
        wt("focus-tab", "-t", "0")
        return 0
    for f in _glob(TABS + "/*.json") + [LOCKED]:
        try:
            os.remove(f)
        except OSError:
            pass
    live = detached_pids()                                  # keep the list short
    put_file(TABS + "/detached.txt", "".join("%d %.3f\n" % x for x in live.items() if ps_module().pid_exists(x[0]))) if live else None
    tab_note("MENU")
    if not wt("new-tab", "-p", "Go Bag Command", "--title", "MENU", "--suppressApplicationTitle", *tab_command("MENU", "!menu", True)):
        Popen(tab_command("MENU", "!menu", True), own_window=True, start_new_session=True)
    return 0


# ---------- the screen and keyboard ----------
class Unlocked(Exception):
    pass


def idle_seconds():
    """Seconds since anyone touched the keyboard or mouse, in any program."""
    try:
        b = (ctypes.c_uint32 * 2)(8, 0)
        ctypes.windll.user32.GetLastInputInfo(ctypes.byref(b))
        return ((ctypes.windll.kernel32.GetTickCount() - b[1]) & 0xFFFFFFFF) / 1000.0
    except (OSError, AttributeError):
        return 0.0


# number-pad keys have codes of their own in Windows' curses
PAD = {449: "KEY_HOME", 450: "KEY_UP", 451: "KEY_PPAGE", 452: "KEY_LEFT", 454: "KEY_RIGHT", 455: "KEY_END", 456: "KEY_DOWN", 457: "KEY_NPAGE"}
PAD_CHARS = {458: "/", 459: "\n", 463: "*", 464: "-", 465: "+"}


def pics():
    """gobag.py's picture keeper, once install() has put the Windows one in."""
    g = G.get("GFX")
    return g if hasattr(g, "lost") else None


class Scr:
    """The curses window, with the differences between Windows' curses and Linux's smoothed over."""

    def __init__(self, win, top=True):
        self._w, self._top, self._wait, self._look = win, top, None, 0.0
        for n in dir(win):
            if not n.startswith("_") and n not in Scr.__dict__:
                setattr(self, n, getattr(win, n))

    def timeout(self, ms):
        self._wait = ms
        self._w.timeout(ms)

    def nodelay(self, flag):
        self._wait = 0 if flag else -1
        self._w.nodelay(flag)

    def _fix(self, k):
        import curses
        if k == curses.KEY_RESIZE:                          # Windows' curses only learns the new size when asked to look
            try:
                curses.resize_term(0, 0)
            except curses.error:
                pass
            g = pics()
            if g:
                g.lost()
                g.root is not None and g.root.clearok(True)         # the terminal has moved its lines around: write them all again
        elif k == getattr(curses, "KEY_SLEFT", -99):
            tmux("previous-window")
        elif k == getattr(curses, "KEY_SRIGHT", -99):
            tmux("next-window")
        elif isinstance(k, int) and k in PAD:
            return getattr(curses, PAD[k])
        return k

    def _locked(self):
        """Every tab asks for the login when one of them locks, and opens again when one of them is unlocked."""
        now = time.monotonic()
        root = pics().root if pics() and pics().root is not None else self._w
        if not self._top or not G or now - self._look < 1:
            return False
        self._look = now
        if not os.path.exists(LOCKED):
            try:
                after = int(_open(LOCK_AFTER).read() or 0)
            except (OSError, ValueError):
                after = 0
            if after <= 0 or idle_seconds() < after or not G["lock_has_accounts"]():
                return False
            put_file(LOCKED)
        elif not G["lock_has_accounts"]():
            return False
        import curses
        wait = self._wait
        try:
            G["GFX"].pending = []
            G["login_screen"](LockScr(root), False)
            os.remove(LOCKED)
        except (Unlocked, OSError):
            pass
        G["GFX"].pending = []
        curses.noraw()
        self._w.timeout(-1 if wait is None else wait)
        root.clear()
        root.refresh()
        self._w.clear()
        if pics():
            pics().lost()
        return True

    def _pictures(self):
        """Everything is drawn and we are about to wait: put the logos on now, and notice pop-ups that covered one."""
        g = pics()
        if g and g.ok:
            if g.fresh:
                self._w.refresh()
                g.flush()
            g.look()

    def getch(self, *a):
        import curses
        if self._locked():
            return curses.KEY_RESIZE
        self._pictures()
        k = self._fix(self._w.getch(*a))
        return ord(PAD_CHARS[k]) if k in PAD_CHARS else k

    def get_wch(self, *a):
        import curses
        if self._locked():
            return curses.KEY_RESIZE
        self._pictures()
        k = self._fix(self._w.get_wch(*a))
        return PAD_CHARS[k] if isinstance(k, int) and k in PAD_CHARS else k


class LockScr(Scr):
    def __init__(self, win):
        super().__init__(win, False)

    def get_wch(self, *a):
        if not os.path.exists(LOCKED):
            raise Unlocked()
        return super().get_wch(*a)


def fix_curses():
    import curses
    if getattr(curses, "_gobag", False):
        return
    curses._gobag = True
    plain, newwin = curses.wrapper, curses.newwin

    def start(s, fn, *a, **k):
        if pics():
            pics().root = s
        return fn(Scr(s), *a, **k)
    curses.wrapper = lambda fn, *a, **k: plain(start, fn, *a, **k)

    def header_window(*a):                                  # the part of the screen under an HRL header
        w = newwin(*a)
        if pics():
            pics().child = w
        return Scr(w)
    curses.newwin = header_window


def run_inline(self, cmd):
    """Leaves the full-screen view, runs a program in the same window, and comes back."""
    import curses
    curses.endwin()
    os.system("cls" if WIN else "clear")
    try:
        if cmd[:2] == ["bash", "-c"]:
            s = cmd[2]
            shell = "exec " in s and "cd ~" in s
            run_line("!shell" if shell else re.sub(r";\s*echo;.*$", "", s))
            if not shell:
                input("\nPress Enter to return to Go Bag Command ")
        else:
            subprocess.call(cmd)
    except Exception as e:
        print(e)
        time.sleep(2)
    if pics():
        pics().lost()
        pics().root is not None and pics().root.clearok(True)
    self.scr.clear()
    curses.doupdate()
    self.repaint = True


def open_terminal(self):
    if self.tabs:
        r = open_tab("TERMINAL", "!shell", own=True)
        self.say("Opened a Terminal tab - type exit there to close it" if r == "opened" else "Switched to the TERMINAL tab")
    else:
        run_inline(self, ["bash", "-c", "cd ~; exec shell"])


# ---------- apps, windows, the browser ----------
def launch(what):
    """Open a program, shortcut, folder, web page or settings page, the way double-clicking it does."""
    try:
        os.startfile(what.replace("/", "\\") if re.match(r"[A-Za-z]:/", what) else what)
        return True
    except (OSError, AttributeError) as ex:
        note("couldn't open %s: %s" % (what, ex))
        return False


def spawn(cmd):
    c = [str(x) for x in cmd]
    name = os.path.basename(fwd(c[0]))
    if c[:2] == ["gio", "launch"]:
        return launch(c[2])
    if name in ("xdg-open", "open") or c[0] == browser():
        return launch(c[-1].replace("--app=", ""))
    if c[:2] == ["bash", "-c"]:
        c = python(GB + "/gobag_win.py", "line", c[2])
    return G["_linux_spawn"](c)


BAD_LINK = re.compile(r"uninstall|unins\d|readme|manual|help|website|web site|license|release notes|documentation|console", re.I)


@cached(20)
def _links():
    out = []
    for base in (os.environ.get("ProgramData", ""), os.environ.get("APPDATA", "")):
        if base:
            out += _glob(fwd(base) + "/Microsoft/Windows/Start Menu/Programs/**/*.lnk", recursive=True)
    for base in ("PUBLIC", "USERPROFILE"):
        if os.environ.get(base):
            out += _glob(fwd(os.environ[base]) + "/Desktop/*.lnk")
    apps = []
    for d in (GB + "/apps/*/*.exe", GB + "/apps/*/*/*.exe"):
        apps += [p for p in _glob(d) if re.search(r"meshcore", os.path.basename(p), re.I)]
    return [fwd(p) for p in out + apps if not BAD_LINK.search(os.path.basename(p)) and "Go Bag Command" not in p]


def desktop_files():
    return list(_links())


def find_desktop(files, rx):
    """The Start Menu shortcut for a program. Only its name counts, and the shortest match wins ("Fldigi" over "Fldigi arq")."""
    hits = [f for f in files if re.search(rx, os.path.splitext(os.path.basename(f))[0].lower())]
    return min(hits, key=lambda f: len(os.path.basename(f))) if hits else None


def browser():
    return "gobag-browser"


def open_default_browser():
    launch("https://www.google.com")
    return "Opening your web browser..."


def minimize_window():
    minimize_window.wayland_fail = False
    try:
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        h = u.GetForegroundWindow()                         # M was just pressed, so the window in front is ours
        if h and u.ShowWindowAsync(ctypes.c_void_p(h), 6) is not None:
            return "Minimized - click Go Bag Command on the taskbar to bring it back"
    except (OSError, AttributeError):
        pass
    return "Couldn't minimize the window. Windows+Down does the same."


minimize_window.wayland_fail = False


# ---------- Sentry Scanner ----------
def load_vendors(SM, path=None):
    """Wi-Fi maker names, from the IEEE list the installer downloads."""
    SM._OUI_TRIED[0] = True
    try:
        with _open(path or GB + "/oui.txt", encoding="utf-8", errors="replace") as f:
            for m in re.finditer(r"^([0-9A-F]{2}-[0-9A-F]{2}-[0-9A-F]{2})\s+\(hex\)\s+(.+?)\s*$", f.read(), re.M):
                SM._OUI[m.group(1).replace("-", "")] = m.group(2)
    except OSError:
        pass


def wifi_rows():
    """-> (networks heard, note for the screen)"""
    try:
        with Wlan() as w:
            cards = w.cards()
            if not cards:
                return [], "this computer has no Wi-Fi"
            rows = w.heard(cards[0])
            if not rows and w.radio_on(cards[0]) is False:
                return [], "Wi-Fi is turned off"
            return rows, "" if rows else "no Wi-Fi networks heard"
    except PermissionError as ex:
        return [], str(ex)
    except (OSError, AttributeError) as ex:
        return [], "Wi-Fi scan didn't work (%s)" % str(ex)[:50]


def fix_sentry(SM):
    S = SM.Sentry
    if getattr(S, "_win", False):
        return
    S._win = True

    def wifi_main(self):
        load_vendors(SM)
        while not self.stop_ev.is_set():
            if self.paused:
                self.wifi_note = "paused"
                self.stop_ev.wait(1)
                continue
            rows, self.wifi_note = wifi_rows()
            if rows:
                self.on_wifi(rows)
            self.stop_ev.wait(max(8, int(self.cfg.get("wifi_every", 12))))
    S._wifi_main = wifi_main


# ---------- updates ----------
def check_for_update():
    """Only offers a release that has a Windows installer attached."""
    r = G["latest_release"]()
    G["save_settings"](upd_last=time.time(), upd_ver=r["version"])
    return r if G["newer_version"](r["version"], G["VERSION"]) and "gobag-windows-setup.ps1" in r["assets"] else None


def install_update(self, r):
    self.say("Downloading Go Bag Command %s..." % r["version"])
    try:
        path = G["download_update"](r)
    except Exception as ex:
        return "Update download failed: " + (G["net_reason"](ex) if hasattr(ex, "reason") or isinstance(ex, OSError) else str(ex)[:70])
    try:
        Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path.replace("/", "\\"), "-Pause"], own_window=True, start_new_session=True)
        return "The update opened in its own window. Go Bag Command closes while it installs."
    except OSError:
        return "Downloaded. To install, quit Go Bag Command and run  " + path


# ---------- putting it all in ----------
SWAP = ("read_power laptop_watts audio_outputs is_digirig output_state ft8_sources audio_cards direwolf_conf serial_ports ft8_port ser_dev_name spawn "
        "desktop_files find_desktop browser open_default_browser minimize_window open_term_window read_net nm_run wifi_signal ft8_time_sync awake_hold "
        "awake_release backup_target backup_apply_schedule check_for_update tabs_on tmux tab_list open_tab go_menu").split()
OFF_MENU = ("QSSTV (slow-scan TV)", "Bluetooth Radio Audio (CW)", "Hotspot Name & Password", "Aircraft Map (Web)", "Offline Map", "TAK Server",
            "TAK Web Page", "Control Panel")
NOTES = {"MeshCore": "The official MeshCore app: messages and maps for MeshCore radios. For Meshtastic, use Mesh Client.",
         "Hotspot": "Opens Windows' Mobile hotspot page, where the hotspot is switched on.",
         "Remote Access": "Shows whether Remote Desktop is on, to reach this computer from another one.",
         "Sound Settings": "Opens Windows' sound device levels.",
         "Exit to Desktop": "Closes Go Bag Command and all its tabs. Open it again from the desktop icon.",
         "Minimize to Desktop": "Minimizes this window. Click it on the taskbar to bring it back."}


def fix_menu(menu):
    """Leave out what Windows can't run, and point the rest at the Windows programs."""
    out = []
    for title, items in menu:
        keep = [it for it in items if it.get("n") not in OFF_MENU]
        for it in keep:
            if it["n"] == "Audio Mixer":
                it.clear()
                it.update(n="Sound Settings", k="url", u="ms-settings:sound", run=r"^$")
            elif it["n"] == "Meshy":                        # Linux only: the official MeshCore app takes its place
                it.clear()
                it.update(n="MeshCore", k="desk", m=r"meshcore", run=r"(?i)^meshcore")
            elif it["n"] == "Mesh Client":
                it.clear()
                it.update(n="Mesh Client", k="desk", m=r"mesh-?client", run=r"(?i)^mesh-?client")
            elif it["n"] == "CHIRP (Program Radios)":
                exe = next((p for p in (fwd(os.environ.get("ProgramFiles(x86)", "")) + "/CHIRP/chirpwx.exe", fwd(os.environ.get("ProgramFiles", "")) + "/CHIRP/chirpwx.exe")
                            if os.path.exists(p)), "")
                it.update(c=[exe] if exe else [sys.executable.replace("/python.exe", "/pythonw.exe"), "-X", "utf8", GB + "/apps/chirp/run-chirp.py"],
                          have=[exe or GB + "/apps/chirp/run-chirp.py"], run=r"run-chirp\.py|(?i:^chirp)")
        if keep:
            out.append((title, keep))
    menu[:] = out
    for title, items in menu:
        for i, it in enumerate(items):
            it["hot"] = {"exit": "Q", "minimize": "M", "progupdate": "U", "updcheck": "C", "whatsnew": "?"}.get(it.get("a"), "1234567890"[i] if i < 10 else "")
            it["sk"] = G["SEC_KEYS"][title]


def install(g):
    me = globals()
    for n in ("spawn", "audio_cards", "direwolf_conf"):
        g["_linux_" + n] = g[n]
    for n in SWAP:
        if n not in g:
            raise RuntimeError("the Windows layer expects %s() in gobag.py and it isn't there" % n)
        g[n] = me[n]
    me["G"] = g                                             # from here on, look names up in gobag.py itself
    import gobag_winpics
    g["_pic_note"] = note
    g["GFX"] = gobag_winpics.make(g, lambda: bool(os.environ.get("GOBAG_GFX_LOG")) or (bool(os.environ.get("WT_SESSION")) and os.path.exists(TERM_DIR + "/wt.exe")))
    fix_curses()
    g["open"] = win_open
    g["socket"] = SocketModule()
    g["SerialTransport"], g["Ptt"] = make_serial_classes(g)
    g["ADSB_DIR"] = os.environ.get("GOBAG_ADSB_DIR") or ADSB_RUN
    g["NMCLI"] = "wlanapi"                                  # "there is Wi-Fi control"
    g["terminal_cmd"] = lambda path: None                   # a Start Menu shortcut has no command line to read
    g["hotspot_conn"] = lambda: None
    g["remote_count"] = lambda: 0
    g["x11_launchers"] = lambda: []
    g["tnc_serial_ports"] = lambda: (serial_ports(), [])
    g["bt_trust"] = lambda addr: None
    g["bt_ready"] = lambda progress=None: ""                # the scan itself says when Bluetooth is off
    g["bt_pair"] = lambda mac, timeout=45: (g["bt_run"](["bluetoothctl", "pair", mac], timeout).strip().splitlines() or ["Windows gave no reason"])[-1]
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
    App.remote_screen, App.run_inline, App.open_terminal, App.install_update = remote_screen, run_inline, open_terminal, install_update
    App.toggle_hotspot = App.hotspot_on = App.hotspot_off = open_hotspot
    App._rs_hotspot = lambda self: self._view_text("HOTSPOT", "Windows calls the hotspot Mobile hotspot.\n\nSettings > Network & Internet > Mobile hotspot "
                                                   "is where you turn it on and choose its name and password. NETWORK > Hotspot opens that page for you.")
    viewer = App.sat_viewer

    def sat_viewer(self, cap):
        """The picture goes under the header band, not over the titles."""
        d = getattr(self, "hdr", None)
        g["GFX"].offset = d["hh"] if d else 0
        try:
            return viewer(self, cap)
        finally:
            g["GFX"].pending = []
            g["GFX"].flush()
    App.sat_viewer = sat_viewer
    old_states, old_gps = Watcher.read_states, Watcher.read_gps
    tries = {"t": -1e9}

    def read_states(self):
        old_states(self)
        self.cpu = int(ps_module().cpu_percent(None))

    def read_gps(self):
        d = old_gps(self)
        if d.get("state") == "offline" and not g["SCREEN_PROC"] and time.monotonic() - tries["t"] > 30:
            tries["t"] = time.monotonic()                   # plugged in after we started: start its service now
            if gps_port():
                gps_start()
        return d
    Watcher.read_states, Watcher.read_gps = read_states, read_gps
    box = g["_CABLE"]

    def cable_detected():
        """Same answer as on Linux, without asking the sound system every few seconds."""
        if time.time() - box["t"] >= 4:
            box["v"] = bool(find_procs(["-f", r"^direwolf( |$)|gobag\.py --ser-tnc"])) or any(is_digirig(n) for n in sound_devices_slow()["out"])
            box["t"] = time.time()
        return box["v"]
    g["cable_detected"] = cable_detected


# ---------- the doctor: one page that says what works on this computer ----------
def doctor():
    import platform
    rows = []

    def row(what, good, detail=""):
        rows.append((good, what))
        print("%s  %-26s %s" % ({True: "[ok]", False: "[--]", None: "[  ]"}[good], what, detail), flush=True)
    print("Go Bag Command for Windows: check-up\n")
    row("Windows", True, "%s (%s)" % (platform.platform(), platform.machine()))
    try:
        row("Go Bag Command", True, re.search(r'^VERSION = "([^"]+)"', _open(GB + "/gobag.py", encoding="utf-8").read(), re.M).group(1))
    except (OSError, AttributeError):
        row("Go Bag Command", False, "gobag.py is missing: run the installer")
    row("Python", True, "%s (%s)" % (sys.version.split()[0], fwd(sys.executable)))
    row("Windows Terminal (tabs)", bool(wt_exe()), wt_exe() or "missing: screens open without tabs")
    for exe, why in (("rtl_fm", "SDR receiver"), ("rtl_power", "SDR scanning"), ("rtl_adsb", "aircraft tracker"), ("direwolf", "APRS and packet by cable"),
                     ("pat", "Winlink"), ("jt9", "FT8 / FT4 decoding"), ("wsprd", "WSPR decoding"), ("gen_ft8", "FT8 / FT4 sending"),
                     ("kiwix-serve", "offline library"), ("satdump", "satellite pictures")):
        p = which(exe)
        row(exe, bool(p), p or "missing (%s)" % why)
    files = desktop_files()
    for name, rx in (("Fldigi", "fldigi"), ("WSJT-X", r"wsjt-?x"), ("JS8Call", "js8call"), ("FreeDV", "freedv"), ("SatDump", "satdump"), ("Mesh Client", r"mesh-?client"),
                     ("MeshCore", "meshcore")):
        p = find_desktop(files, rx)
        row("App: " + name, bool(p), os.path.basename(p) if p else "not in the Start Menu")
    row("App: CHIRP", any(os.path.exists(p) for p in (GB + "/apps/chirp/run-chirp.py", "C:/Program Files (x86)/CHIRP/chirpwx.exe")))
    for mod, why in (("curses", "the screens"), ("bleak", "Bluetooth radios"), ("sounddevice", "sound"), ("serial", "radio cables"), ("numpy", "sound"), ("psutil", "battery and programs"), ("PIL", "logos and pictures"),
                     ("onnxruntime", "CW Station's decoder")):
        try:
            __import__(mod)
            row("Python: " + mod, True, why)
        except Exception as ex:
            row("Python: " + mod, False, "%s (%s)" % (ex, why))
    d = sound_devices()
    for k, t in (("in", "Sound inputs"), ("out", "Sound outputs")):
        row(t, bool(d[k]), "; ".join(n + (" <- radio interface" if is_digirig(n) else "") for n in d[k]) or "none found")
    g, ps = gps_port(), _ports()
    row("Serial ports", True if ps else None, "; ".join("%s (%s)%s" % (a, c or "no description", " <- GPS" if a == g else "") for a, _, c in ps) or "none plugged in")
    if which("rtl_test"):
        t = run_err([which("rtl_test"), "-t"], 6)
        n = re.search(r"Found (\d+) device", t)
        row("RTL-SDR", None if not n or n.group(1) == "0" else "usb_open error" not in t and "Failed to open" not in t,
            "none plugged in, or it still needs the Zadig driver step" if not n or n.group(1) == "0" else (t.strip().splitlines() or [""])[-1][:80])
    p = read_power()
    row("Battery", True if p.get("have") else None, "%(pct)s%%, %(st)s" % p if p.get("have") else "no battery")
    off, text = ft8_time_sync()
    row("Clock", off is not None and abs(off) < 1, text + ("" if off is None or abs(off) < 1 else "  (FT8 needs it within 1 second: Settings > Time > Sync now)"))
    n = read_net()
    row("Wi-Fi", None if n["radio"] is None else True, "%s, address %s" % (n["ssid"] or "not connected", my_ip() or "none"))
    try:
        t = _open(HOME + "/.cache/gobag.log", encoding="utf-8", errors="replace").read().strip().splitlines()[-6:]
        if t:
            print("\nLast lines of the log:\n  " + "\n  ".join(t))
    except OSError:
        pass
    bad = [w for good, w in rows if good is False]
    print("\n" + ("Everything is in place." if not bad else "Not in place: " + ", ".join(bad) + ". Run the installer again, or ignore what you don't use."))
    return 0


def run_err(cmd, timeout):
    """What a program says in its first seconds, then stop it (rtl_test runs until it is stopped)."""
    try:
        p = _Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NO_WINDOW if WIN else 0)
    except OSError as ex:
        return str(ex)
    try:
        return p.communicate(timeout=timeout)[0].decode("latin-1")
    except subprocess.TimeoutExpired:
        p.kill()
        return p.communicate()[0].decode("latin-1")


def main():
    a = sys.argv[1:]
    what = a[0] if a else "open"
    if what == "tab" and len(a) > 2:
        return tab_main(a[1], a[2])
    if what == "line" and len(a) > 1:
        return run_line(a[1])
    if what == "open":
        return open_main()
    if what == "say":
        return say(a[-1])
    if what in ("bt-devices", "bt-info", "bt-pair", "bt-remove"):
        return bt_command(what[3:], *a[1:2])
    if what == "wifi-radio":
        return wifi_radio(a[1:2] == ["on"])
    if what == "doctor":
        return doctor()
    if what == "gps-start":
        print(gps_start()[1])
        return 0
    if what == "gps":
        if len(a) > 1:
            os.makedirs(HOME + "/.config/gobag", exist_ok=True)
            with _open(HOME + "/.config/gobag/windows.json", "w") as f:
                json.dump({"gps": "" if a[1] == "auto" else a[1].upper()}, f)
            print(gps_restart()[1])
            return 0
        for dev, vid, text in _ports():
            print("%-8s %s%s" % (dev, text, "   <- the GPS" if dev == gps_port() else ""))
        print("Choose one with:  ~\\gobag\\gobag gps COM5   (or: gps auto)")
        return 0
    print(__doc__)
    return 2


if WIN or os.environ.get("GOBAG_WIN_TEST"):
    early()
if __name__ == "__main__":
    sys.exit(main())
