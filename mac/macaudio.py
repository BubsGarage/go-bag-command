#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Go Bag Command for Mac: sound in and out through PortAudio (the sounddevice package).

Go Bag Command plays and records with two small commands, paplay and parec. Macs don't have them, so the installer puts
scripts with those names in ~/gobag/macbin that run this file:
    macaudio.py paplay [--device=NAME] [--raw --rate=N --channels=N --format=s16le] [FILE.wav]
    macaudio.py parec  [--device=NAME] --rate=N [--channels=1]          16-bit sound to standard output
    macaudio.py list                                                    the sound devices, as JSON
Two devices with the same name get their PortAudio number added ("USB Audio Device:3"), the way Direwolf writes them."""
import json, os, queue, signal, sys, wave


def device_list(sd):
    devs = list(sd.query_devices())

    def names(field):
        rows = [(i, d["name"].replace("\t", " ").strip()) for i, d in enumerate(devs) if d[field] > 0]
        count = {}
        for _, n in rows:
            count[n] = count.get(n, 0) + 1
        return [(i, n if count[n] == 1 else "%s:%d" % (n, i)) for i, n in rows]
    ins, outs = names("max_input_channels"), names("max_output_channels")
    try:
        di, do = sd.default.device[0], sd.default.device[1]
    except Exception:
        di = do = -1
    return ins, outs, dict(ins).get(di, ""), dict(outs).get(do, "")


def find(sd, name, output):
    """PortAudio number of a device by the name Go Bag Command uses, None for the default. LookupError if it isn't there."""
    if not name:
        return None
    ins, outs, _, _ = device_list(sd)
    rows = outs if output else ins
    base = name.rsplit(":", 1)[0] if name.rsplit(":", 1)[-1].isdigit() else name
    for want in (name, base):
        for i, n in rows:
            if n == want or (want == base and n.rsplit(":", 1)[0] == base):
                return i
    raise LookupError("no sound device called %r" % name)


def options(argv):
    o, rest = {}, []
    for a in argv:
        if a.startswith("--"):
            k, _, v = a[2:].partition("=")
            o[k] = v or True
        else:
            rest.append(a)
    return o, rest


def resampler(src, dst):
    """A function that turns 16-bit mono sound at one rate into another, block by block (only used when a device refuses the rate)."""
    import numpy as np
    taps = 0
    if src > dst:                                             # keep what's above the new limit from folding back
        taps = 8 * int(round(src / float(dst))) + 1
        t = np.arange(taps) - (taps - 1) / 2.0
        fir = np.sinc(t * dst * 0.9 / src) * np.hamming(taps)
        fir /= fir.sum()
        tail = np.zeros(taps - 1)
    state = dict(pos=0.0, last=np.zeros(1), tail=tail if taps else None)
    step = src / float(dst)

    def run(block):
        x = np.frombuffer(block, dtype="<i2").astype(float)
        if not len(x):
            return b""
        if taps:
            joined = np.concatenate([state["tail"], x])
            state["tail"] = joined[-(taps - 1):]
            x = np.convolve(joined, fir, "valid")
        y = np.concatenate([state["last"], x])                # y[0] is the last sample of the block before
        at = np.arange(state["pos"], len(y) - 1, step)
        out = np.interp(at, np.arange(len(y)), y) if len(at) else np.zeros(0)
        state["pos"] = (at[-1] + step if len(at) else state["pos"]) - (len(y) - 1)
        state["last"] = y[-1:]
        return np.clip(np.round(out), -32768, 32767).astype("<i2").tobytes()
    return run


def paplay(argv):
    import sounddevice as sd
    o, rest = options(argv)
    wf = None
    if o.get("raw") or not rest:
        rate, ch = int(o.get("rate", 44100)), int(o.get("channels", 1))
        read = lambda n: sys.stdin.buffer.read1(n * ch * 2)
    else:
        wf = wave.open(rest[-1], "rb")
        if wf.getsampwidth() != 2:
            sys.exit("only 16-bit WAV files can be played")
        rate, ch = wf.getframerate(), wf.getnchannels()
        read = wf.readframes
    dev = find(sd, o.get("device") if o.get("device") is not True else "", True)
    conv = None
    try:
        st = sd.RawOutputStream(samplerate=rate, channels=ch, dtype="int16", device=dev, latency="low")
    except sd.PortAudioError:
        if ch != 1:
            raise
        real = int(sd.query_devices(dev, "output")["default_samplerate"])
        conv = resampler(rate, real)
        st = sd.RawOutputStream(samplerate=real, channels=1, dtype="int16", device=dev, latency="low")
    st.start()
    left = b""
    while True:
        d = read(1024)
        if not d:
            break
        d = left + d
        cut = len(d) - len(d) % (2 * ch)                      # a pipe can split a sample in half
        d, left = d[:cut], d[cut:]
        if conv:
            d = conv(d)
        if d:
            st.write(d)
    st.stop()                                                 # waits until everything has been heard
    st.close()
    return 0


def parec(argv):
    import sounddevice as sd
    o, _ = options(argv)
    rate = int(o.get("rate", 44100))
    dev = find(sd, o.get("device") if o.get("device") is not True else "", False)
    q = queue.Queue()

    def got(data, _frames, _time, _status):
        q.put(bytes(data))
    conv = None
    try:
        st = sd.RawInputStream(samplerate=rate, channels=1, dtype="int16", device=dev, callback=got)
    except sd.PortAudioError:
        real = int(sd.query_devices(dev, "input")["default_samplerate"])
        conv = resampler(real, rate)
        st = sd.RawInputStream(samplerate=real, channels=1, dtype="int16", device=dev, callback=got)
    out = sys.stdout.fileno()
    with st:
        while True:
            try:
                d = q.get(timeout=5)
            except queue.Empty:
                if not st.active:
                    return 1                                  # the device was unplugged
                continue
            if conv:
                d = conv(d)
            while d:
                d = d[os.write(out, d):]


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if what == "list":
            import sounddevice as sd
            ins, outs, di, do = device_list(sd)
            print(json.dumps({"in": [n for _, n in ins], "out": [n for _, n in outs], "in_default": di, "out_default": do}))
            return 0
        if what == "paplay":
            return paplay(sys.argv[2:])
        if what == "parec":
            return parec(sys.argv[2:])
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
        return 0
    except Exception as ex:
        sys.stderr.write("macaudio %s: %s\n" % (what, ex))
        return 1
    sys.stderr.write(__doc__ + "\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
