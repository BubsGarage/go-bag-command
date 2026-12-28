#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Go Bag Command for Windows: sound in and out. The work is done by macaudio.py (shared with the Mac edition); this picks the right
Windows devices for it. Windows lists every sound card four times, once for each of its sound systems. Only DirectSound's list is
used: it gives whole names and changes the sample rate by itself.
    winaudio.py paplay|parec|list ..."""
import os, signal, sys
import macaudio as A


def device_list(sd):
    devs, apis = list(sd.query_devices()), list(sd.query_hostapis())
    api = next((i for i, a in enumerate(apis) if "DirectSound" in a["name"]), None)
    if api is None:
        api = sd.default.hostapi if sd.default.hostapi >= 0 else 0

    def names(field):
        rows = [(i, d["name"].replace("\t", " ").strip()) for i, d in enumerate(devs)
                if d["hostapi"] == api and d[field] > 0 and not d["name"].startswith("Primary Sound")]
        count = {}
        for _, n in rows:
            count[n] = count.get(n, 0) + 1
        return [(i, n if count[n] == 1 else "%s:%d" % (n, i)) for i, n in rows]

    def default(rows, field):
        """DirectSound's own default is called "Primary Sound Driver", so find the real card through the older sound system, whose names stop at 31 letters."""
        try:
            i = apis[api][field]
            n = devs[i]["name"] if i >= 0 else ""
            if n.startswith("Primary Sound"):
                old = next((a for a in apis if a["name"] == "MME"), None)
                n = devs[old[field]]["name"] if old and old[field] >= 0 else ""
        except (KeyError, IndexError, TypeError):
            n = ""
        return next((x for _, x in rows if n and x.startswith(n)), rows[0][1] if rows else "")
    ins, outs = names("max_input_channels"), names("max_output_channels")
    return ins, outs, default(ins, "default_input_device"), default(outs, "default_output_device")


A.device_list = device_list

if __name__ == "__main__":
    if sys.platform == "win32":
        import msvcrt
        for f in (sys.stdin, sys.stdout):
            if f is not None:
                msvcrt.setmode(f.fileno(), os.O_BINARY)
    signal.signal(signal.SIGINT, signal.SIG_IGN)                       # Ctrl+C in a tab is for the screen, not for us
    signal.signal = lambda *a: None
    sys.exit(A.main())
