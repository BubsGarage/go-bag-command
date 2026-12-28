# SPDX-License-Identifier: GPL-3.0-or-later
"""Go Bag Command for Windows: the real HRL logos and satellite pictures.

On Linux and the Mac, gobag.py sends pictures to the kitty terminal. Windows Terminal (1.22 and newer) shows pictures too, in an older format
called Sixel. The differences that matter here:
  - every character cell counts as 10 x 20 picture dots, whatever the font size, and one picture can have 256 colors
  - a picture lives in the cells it covers: text written there wipes that part of it, and it can't be moved or hidden with a command
So this keeps track of what is on screen, puts a picture back when something was drawn over it, and blanks the cells it leaves."""
import base64, ctypes, io, os, re, sys

CELL_W, CELL_H = 10, 20


def sixel(img):
    """A picture (Pillow, RGBA) as Sixel text, laid on black, the screen's own background."""
    import numpy as np
    from PIL import Image
    w, h = img.size
    flat = Image.new("RGB", img.size)
    flat.paste(img, mask=img.getchannel("A"))
    pal = flat.quantize(255, dither=Image.Dither.NONE)
    idx = np.asarray(pal).astype(np.int32)
    table = pal.getpalette()
    out = ['\x1bP0;1;0q"1;1;%d;%d' % (w, h)]
    for c in np.unique(idx).tolist():
        out.append("#%d;2;%d;%d;%d" % ((c,) + tuple(int(round(v * 100 / 255.0)) for v in table[3 * c:3 * c + 3])))
    bit = np.array([1, 2, 4, 8, 16, 32])[:, None]
    for y in range(0, h, 6):                                        # a sixel is a column of 6 dots
        band = idx[y:y + 6]
        parts = []
        for c in np.unique(band).tolist():
            s = ((band == c) * bit[:len(band)]).sum(0) + 63
            t = bytes(s.astype(np.uint8)).decode().rstrip("?")
            parts.append("#%d" % c + re.sub(r"(.)\1{3,}", lambda m: "!%d%s" % (len(m.group(0)), m.group(1)), t))
        out.append("$".join(parts) + ("-" if y + 6 < h else ""))
    out.append("\x1b\\")
    return "".join(out)


def console_write(text):
    """Straight to the terminal, past curses. In pieces: Windows limits how much it takes at once."""
    if os.environ.get("GOBAG_GFX_LOG"):                             # (for the tests)
        with open(os.environ["GOBAG_GFX_LOG"], "a", encoding="utf-8") as f:
            f.write(text)
        return
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = ctypes.c_void_p
    h = k.CreateFileW("CONOUT$", 0xC0000000, 3, None, 3, 0, None)
    if not h or h == ctypes.c_void_p(-1).value:
        return
    h = ctypes.c_void_p(h)
    mode, n = ctypes.c_uint32(), ctypes.c_uint32()
    k.GetConsoleMode(h, ctypes.byref(mode))
    k.SetConsoleMode(h, mode.value | 5)                             # understand terminal codes
    try:
        for i in range(0, len(text), 8000):
            p = text[i:i + 8000]
            k.WriteConsoleW(h, p, len(p), ctypes.byref(n), None)
    finally:
        k.SetConsoleMode(h, mode)
        k.CloseHandle(h)


def make(G, terminal_ok):
    """The Windows version of gobag.py's Gfx. G = gobag.py's names."""

    class Pictures(G["Gfx"]):
        def __init__(self):
            super().__init__()
            self.root, self.child, self.fresh, self.dirty = None, None, False, False
            self.made, self.seen, self.offset = {}, {}, 0

        def _open(self):
            if not terminal_ok():
                return
            import numpy, PIL.Image                                  # noqa: F401  (without these the pixel-art logos are used)
            self.cell, self.ok = (float(CELL_W), float(CELL_H)), True
            import atexit
            atexit.register(self.clear)

        def wipe_all(self):
            pass                                                    # curses starts with an empty screen, and that takes pictures with it

        def _w(self, data):
            pass

        # ----- making a picture
        def picture(self, name, cols, rows):
            src = getattr(self, "pic_path", "") if name == "pic" else self.theme
            key = (name, src, cols, rows)
            if key not in self.made:
                from PIL import Image
                size = (cols * CELL_W, rows * CELL_H // 6 * 6)      # whole sixels only, so nothing spills into the row below
                if name == "pic":
                    im = Image.open(src)
                    im.draft("RGB", size)
                    if im.mode.startswith("I") or im.mode == "F":   # 16-bit satellite pictures
                        im = im.convert("I").point(lambda v: v / 256).convert("L")
                    im = im.convert("RGBA")
                else:
                    th, rgb = G["THEMES"].get(self.theme, G["THEMES"]["green"]), G["xterm_rgb"]
                    cols_ = {"w": rgb(th["hot"]), "y": rgb(th["logo"][1]), "o": rgb(th["logo"][2]), "r": rgb(th["logo"][4]), "g": rgb(th["sub"])}
                    im = Image.open(io.BytesIO(G["tint_png"](base64.b64decode(G["GFX_B64"][name]), cols_))).convert("RGBA")
                if len(self.made) > 12:
                    self.made.clear()
                k = min(size[0] / float(im.width), size[1] / float(im.height))      # the right shape, in the middle of its cells
                im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.Resampling.LANCZOS, reducing_gap=3)
                page = Image.new("RGBA", size)
                page.paste(im, ((size[0] - im.width) // 2, (size[1] - im.height) // 2))
                self.made[key] = sixel(page)
            return self.made[key]

        # ----- what curses has on a piece of the screen
        def text(self, geom):
            y, x, c, r = geom
            out = []
            for row in range(y, y + r):
                win, top = self.root, 0
                if self.child is not None:
                    try:
                        cy = self.child.getbegyx()[0]
                    except Exception:
                        cy = 0
                    if row >= cy > 0:
                        win, top = self.child, cy
                try:
                    at = win.getyx()
                    out.append(win.instr(row - top, x, c))
                    win.move(*at)
                except Exception:
                    out.append(b"")
            return out

        # ----- putting them on screen
        def queue(self, name, y, x, cols, rows):
            super().queue(name, y + (self.offset if name == "pic" else 0), x, cols, rows)
            self.fresh = True

        def look(self):
            """Before waiting for a key: has a pop-up drawn over a picture since we put it there?"""
            for name, geom in self.placed.items():
                t = self.text(geom)
                if self.seen.setdefault(name, t) != t:
                    self.seen[name], self.dirty = t, True

        def lost(self):
            """The whole screen was just written again, and the pictures went with it."""
            self.placed, self.seen, self.force = {}, {}, True

        def _flush(self):
            want = {n: (y, x, c, r) for n, y, x, c, r in self.pending}
            gone = [n for n in self.placed if n not in want]
            if not self.fresh and not gone:
                return                                              # nothing new was drawn since last time
            again = self.fresh and (self.force or self.dirty)
            put = [n for n in want if self.fresh and (again or self.placed.get(n) != want[n] or self.sent.get(n) != self._look(n))]
            old = [self.placed[n] for n in self.placed if n in gone or (n in put and (self.placed[n] != want[n] or self.sent.get(n) != self._look(n)))]
            s = ""
            for geom in old:
                rows = self.text(geom)
                if any(t.strip() for t in rows):                    # words have come in its place: have curses write the whole screen again
                    if self.root is not None:
                        self.root.clearok(True)
                        self.root.refresh()
                    put = list(want) if self.fresh else []
                    s = ""
                    break
                y, x, c, r = geom
                s += "\x1b[0;40m" + "".join("\x1b[%d;%dH%s" % (y + i + 1, x + 1, " " * c) for i in range(r)) + "\x1b[0m"
            for n in gone:
                self.placed.pop(n, None)
                self.seen.pop(n, None)
            for n in put:
                y, x, c, r = want[n]
                try:
                    pic = self.picture(n, c, r)
                except Exception as ex:                             # a picture that can't be read is left out
                    G["_pic_note"]("picture %s: %s" % (n, ex))
                    pic = ""
                s += "\x1b[%d;%dH%s" % (y + 1, x + 1, pic)
                self.placed[n], self.sent[n] = want[n], self._look(n)
                self.seen.pop(n, None)
            if s:
                console_write("\x1b7\x1b[?80l\x1b[?2026h" + s + "\x1b[?2026l\x1b8")
            if self.fresh:
                self.force = self.dirty = self.fresh = False

        def _look(self, name):
            return (name, getattr(self, "pic_path", "") if name == "pic" else self.theme)

        def clear(self):
            if self.ok and self.placed:
                s = "".join("\x1b[%d;%dH%s" % (y + i + 1, x + 1, " " * c) for y, x, c, r in self.placed.values() for i in range(r))
                self.placed = {}
                console_write("\x1b7\x1b[0m" + s + "\x1b8")
    return Pictures()
