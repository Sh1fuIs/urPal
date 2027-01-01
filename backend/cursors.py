"""What the user sees of every agent: urPal's own cursor (Shifter.cs: an arrow that turns into what's being done; or the older one
with Pal's eyes, Buddy.cs) in one of the colours of the island's look, what it's doing beside it on a small dark tag (Tag.cs), and what it found in the same bubble as urPal's own
answers, filled with its colour and with Pal's face, at a fixed place a little below the middle of its part of the screen. Both go away by themselves once they can have been read. The real mouse isn't touched, clicks go through all of it, and none of it is in the pictures Gemini gets.

It's drawn by a process of its own (this file, run), so it can't hold an agent up: an agent looks at the open windows many times
a step, and each window drawn by the agents' own process had to answer every look."""
import ctypes
import math
import os
import queue
import subprocess
import sys
import threading
import time
from ctypes import c_float as F, c_int as I, c_uint32 as U, c_void_p as V, wintypes as w

# The colours of the island's looks (globals.css, .fast-look-*), urPal's own first (Buddy.cs, Themes); every agent gets one.
THEMES = {"sunset": (("Orange", "#FF7A30"), ("Pink", "#FF5478"), ("Black", "#2A1200")),
          "citrus": (("Orange", "#FF8C00"), ("Black", "#2A1200"), ("Yellow", "#FFB347")),
          "tangerine": (("Orange", "#FF8C00"), ("Pink", "#FF5E62"), ("Black", "#2A1200")),
          "peach": (("Orange", "#FF9628"), ("Pink", "#FF708C"), ("Black", "#2A1200"))}


def team(look=None):
    """[(name, "#RRGGBB")] for the agents, in the colours of the look the island has."""
    return THEMES.get(look) or THEMES["sunset"]


class Cursors:
    """agents: [(name, "#RRGGBB", (left, top, width, height) of its part of the screen)], or none yet (add). pal: the older cursor, with Pal's eyes.
    untold: no words at the cursors: every step comes up in the bubble."""

    def __init__(self, agents=(), in_pictures=False, pal=False, untold=False):
        self.lock = threading.Lock()
        self.shown = subprocess.Popen([sys.executable, os.path.abspath(__file__)] + ["film"] * bool(in_pictures) + ["pal"] * bool(pal) + ["untold"] * bool(untold),
                                      stdin=subprocess.PIPE, creationflags=0x08000000)
        for name, colour, area in agents:
            self.add(name, colour, area)

    def add(self, name, colour, area):
        self._tell("add", name, colour, *area)

    def move(self, name, x=None, y=None, act=None):
        """act: what it does there, for its shape (Shifter); without a spot it does it where it is."""
        self._tell("move", name, "-" if x is None else x, "-" if y is None else y, act or "go")

    def say(self, name, text):
        self._tell("say", name, " ".join(str(text).split())[:200])

    def close(self):
        try:
            self.shown.stdin.close()  # it ends when its input does, so it can't stay behind if urPal stops
            self.shown.wait(2)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            self.shown.kill()

    def _tell(self, *fields):
        with self.lock:
            try:
                self.shown.stdin.write(("\t".join(str(f) for f in fields) + "\n").encode("utf-8"))
                self.shown.stdin.flush()
            except (OSError, ValueError):
                pass  # only what the user sees: the work goes on without it


# ---- the process that draws ----
GLIDE, SPARK_TURN, ARROW_SWAY, STEPS = 0.06, 1400, 1600, 18
STARTING = "Starting"
# The bubble, as in Buddy.cs: seconds to come and go, how long an update and an agent's report stay, and lines at most.
FADE_IN, FADE_OUT, STEP_STAYS, MOST_LINES = 0.14, 0.28, 2.6, 4
WHITE, LOW, LETTER, LINE_STEP, AROUND, PAD_X, PAD_Y = 0xFFFFFFFF, 0.74, 17, 1.33, 16, 16, 12
FACE, GAP, POP = 30, 11, 0.35  # Pal's face in the bubble, the room after it, and the seconds of its little bounce
BOX_GLIDE, SOFT = 0.08, 26  # seconds the box takes to follow its words; the words come up out of nothing over this many pixels


def drawing():
    """Everything below needs Windows' drawing library, which the agents' own process never loads."""
    global user, gdi, kernel, plus, PROC, TYPO
    user, gdi, kernel, plus = (ctypes.WinDLL(n) for n in ("user32", "gdi32", "kernel32", "gdiplus"))
    PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
    for call, takes, gives in (
            (user.DefWindowProcW, [w.HWND, w.UINT, w.WPARAM, w.LPARAM], ctypes.c_ssize_t),
            (user.CreateWindowExW, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, I, I, I, I, w.HWND, w.HMENU, w.HINSTANCE, V], w.HWND),
            (user.SetWindowPos, [w.HWND, w.HWND, I, I, I, I, w.UINT], w.BOOL), (user.SetWindowDisplayAffinity, [w.HWND, w.DWORD], w.BOOL),
            (user.UpdateLayeredWindow, [w.HWND, w.HDC, V, V, w.HDC, V, w.DWORD, V, w.DWORD], w.BOOL),
            (kernel.GetModuleHandleW, [w.LPCWSTR], w.HMODULE), (gdi.CreateCompatibleDC, [w.HDC], w.HDC), (gdi.DeleteDC, [w.HDC], w.BOOL),
            (gdi.CreateDIBSection, [w.HDC, V, w.UINT, V, w.HANDLE, w.DWORD], w.HGDIOBJ), (gdi.SelectObject, [w.HDC, w.HGDIOBJ], w.HGDIOBJ),
            (gdi.DeleteObject, [w.HGDIOBJ], w.BOOL), (user.MsgWaitForMultipleObjectsEx, [w.DWORD, V, w.DWORD, w.DWORD, w.DWORD], w.DWORD)):
        call.argtypes, call.restype = takes, gives
    token, TYPO = ctypes.c_size_t(), V()
    plus.GdiplusStartup(ctypes.byref(token), (U * 6)(1, 0, 0, 0, 0, 0), None)
    plus.GdipStringFormatGetGenericTypographic(ctypes.byref(TYPO))


class Picture:
    """A see-through picture to draw on (GDI+) and put on the screen."""

    def __init__(self, width, height):
        self.size = (max(1, math.ceil(width)), max(1, math.ceil(height)))
        width, height = self.size
        self.dc, self.bits, self.image, self.canvas = gdi.CreateCompatibleDC(None), V(), V(), V()
        head = (ctypes.c_byte * 44)()
        ctypes.memmove(head, b"".join(v.to_bytes(n, "little", signed=True) for v, n in ((40, 4), (width, 4), (-height, 4), (1, 2), (32, 2))), 16)
        self.bitmap = gdi.CreateDIBSection(self.dc, head, 0, ctypes.byref(self.bits), None, 0)
        gdi.SelectObject(self.dc, self.bitmap)
        plus.GdipCreateBitmapFromScan0(I(width), I(height), I(width * 4), I(0xE200B), self.bits, ctypes.byref(self.image))
        plus.GdipGetImageGraphicsContext(self.image, ctypes.byref(self.canvas))
        plus.GdipSetSmoothingMode(self.canvas, I(4))
        plus.GdipSetTextRenderingHint(self.canvas, I(3))

    def close(self):
        plus.GdipDeleteGraphics(self.canvas)
        plus.GdipDisposeImage(self.image)
        gdi.DeleteDC(self.dc)
        gdi.DeleteObject(self.bitmap)


class Layer:
    """One window on top that shows a Picture and lets every click through."""

    def __init__(self, film):
        self.hwnd = user.CreateWindowExW(0x80000 | 0x20 | 0x8 | 0x80 | 0x8000000, "urPalAgent", "", 0x80000000, -32000, -32000, 1, 1,
                                         None, None, kernel.GetModuleHandleW(None), None)
        if not film:
            user.SetWindowDisplayAffinity(self.hwnd, 0x11)  # not in any screenshot, so not in Gemini's pictures
        self.visible = False

    def show(self, picture, x, y, seen=1.0):
        plus.GdipFlush(picture.canvas, I(1))
        user.UpdateLayeredWindow(self.hwnd, None, ctypes.byref(w.POINT(x, y)), ctypes.byref(w.SIZE(*picture.size)), picture.dc,
                                 ctypes.byref(w.POINT(0, 0)), 0, (ctypes.c_ubyte * 4)(0, 0, int(255 * seen), 1), 2)
        if not self.visible:
            self.visible = True
            self.keep_on_top(0x0040)

    def hide(self):
        if self.visible:
            self.visible = False
            user.SetWindowPos(self.hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0080)

    def keep_on_top(self, also=0):
        user.SetWindowPos(self.hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | also)


def font(size, name="Segoe UI", _made={}):
    """Bold, but for a name that says how heavy it is ("Segoe UI Semibold")."""
    if (size, name) not in _made:
        family, made = V(), V()
        plus.GdipCreateFontFamilyFromName(ctypes.c_wchar_p(name), None, ctypes.byref(family))
        plus.GdipCreateFont(family, F(size), I(int(name == "Segoe UI")), I(2), ctypes.byref(made))
        _made[(size, name)] = made
    return _made[(size, name)]


def measure(canvas, text, face):
    took = (F * 4)()
    plus.GdipMeasureString(canvas, ctypes.c_wchar_p(text), I(-1), face, (F * 4)(), TYPO, took, None, None)
    return took[2], took[3]


def in_lines(text, face, room, most, s):
    """(the lines, how wide): at most that wide and that many, the rest cut with "…". As narrow as the same number of lines
    allows, so the last isn't one lonely word. Worked out for the whole text, so no word jumps while it's being typed."""
    ruler = Picture(1, 1)

    def wide(words):
        return measure(ruler.canvas, words, face)[0]

    def fill_lines(width):
        made, line = [], ""
        for word in text.split():
            if line and wide(line + " " + word) <= width:
                line += " " + word
                continue
            if line:
                made.append(line)
            while len(word) > 1 and wide(word) > width:  # a long address: cut where the line ends
                fits = 1
                while fits < len(word) - 1 and wide(word[:fits + 1]) <= width:
                    fits += 1
                made.append(word[:fits])
                word = word[fits:]
            line = word
            if len(made) > most:
                break
        return made + [line] if line else made
    best = fill_lines(room)
    if len(best) > most:
        last = best[most - 1]
        while len(last) > 1 and wide(last + "…") > room:
            last = last[:-1]
        best = best[:most - 1] + [last.rstrip(" ,.;:") + "…"]
    else:
        narrower = room - 12 * s
        while len(best) > 1 and narrower > 120 * s:
            tried = fill_lines(narrower)
            if len(tried) != len(best):
                break
            best, narrower = tried, narrower - 12 * s
    widest = max(map(wide, best), default=0)
    ruler.close()
    return best, widest


def paper(picture, box, s, glow, fills):
    """The bubble of Buddy.cs without its words and eyes, on an empty picture: filled with the cursor's colour, with its glow and
    Pal's white face. box: where it is in there."""
    edge, (left, top, width, height) = AROUND * s, box
    for ring in range(10, 0, -1):
        out = edge * 0.95 * ring * ring / 100
        above = min(out, top)
        shade_ = rounded(left - out, top - above, width + out * 2, height + out + above, 22 * s + out)
        fill(picture.canvas, shade_, 0x14000000 | glow & 0xFFFFFF)
        plus.GdipDeletePath(shade_)
    body, brush = rounded(left, top, width, height, min(22 * s, height / 2)), V()
    plus.GdipCreateLineBrush((F * 2)(left - 1, 0), (F * 2)(left + width + 1, 0), U(fills[0]), U(fills[1]), I(0), ctypes.byref(brush))
    plus.GdipFillPath(picture.canvas, brush, body)
    plus.GdipDeleteBrush(brush)
    outline(picture.canvas, body, 0x73FFFFFF, 1.5 * s)
    plus.GdipDeletePath(body)
    face = rounded(left + PAD_X * s, top + (height - FACE * s) / 2, FACE * s, FACE * s, FACE * s / 2)
    fill(picture.canvas, face, WHITE)
    plus.GdipDeletePath(face)
    plus.GdipFlush(picture.canvas, I(1))


def glide(at, to, speed, dt, seconds):
    """(where, how fast) a moment later: a spring that eases out and in, and keeps its speed when the goal changes mid-move."""
    omega = 2 / seconds
    x = omega * dt
    decay, change = 1 / (1 + x + 0.48 * x * x + 0.235 * x * x * x), at - to
    temp = (speed + omega * change) * dt
    return to + (change + temp) * decay, (speed - omega * temp) * decay


def bounce(part):
    """From 0 to 1, a little past it and back."""
    back = min(1.0, max(0.0, part)) - 1
    return 1 + 2.7 * back ** 3 + 1.7 * back ** 2


class Bubble:
    """What an agent says. Buddy.cs' Say, Type, Grow and BubbleTick, as urPal's final answer has them: the words come up softly, and
    the box opens with them, to the sides and line by line, always a little ahead of them. Every update comes up the moment it's
    told, and the quicker they come, the quicker they're typed."""

    def __init__(self, layer, area, scale, colour, rim=None):
        self.layer, self.area, self.scale, self.colour, self.rim = layer, area, scale, colour, rim or colour
        self.fills = filled(colour)
        self.popped, self.hop, self.blink = 0, 0, False
        self.said, self.told, self.pace, self.report = "", 0, 1.8, False
        self.lines, self.widths, self.letters, self.typing = [], [], 0, 1
        self.typed_from = self.until = 0
        self.seen, self.drawn, self.last, self.fresh = 0.0, 0, time.time(), False
        self.room = min(340 * scale, area[2] - 120 * scale)
        self.reach = self.total = 0.0  # how far the words have come, in pixels along all the lines; all of it
        self.wide = self.high = self.wide_speed = self.high_speed = 0.0  # the words' part of the box now
        self.sheet, self.plain, self.plain_for = None, b"", None

    def say(self, text):
        text, now, report = " ".join(text.split()), time.time(), text.startswith("Done")
        if not text:
            return
        if not report:
            gap = now - self.told
            if gap > 0.15:  # less: the same step, told twice
                self.told = now
                if gap < 8:
                    self.pace = self.pace * 0.6 + gap * 0.4
            if text == self.said and now < self.until:
                self.until = max(self.until, now + STEP_STAYS)
                return
        self.type(text, report)

    def type(self, text, report=False):
        face, s = font(LETTER * self.scale), self.scale
        self.said, self.report = text, report
        self.lines, _ = in_lines(text, face, self.room, MOST_LINES, s)
        ruler = Picture(1, 1)
        self.widths = [measure(ruler.canvas, line, face)[0] for line in self.lines]
        ruler.close()
        self.letters, self.total, self.reach, self.drawn = sum(map(len, self.lines)), sum(self.widths) + SOFT * s, 0.0, 0
        self.typing = min(self.letters / 30, 4) if report else min(self.letters / 28, max(0.3, min(1.2, self.pace * 0.45)))
        self.typed_from = time.time() + (0 if self.seen else FADE_IN)
        self.until = self.typed_from + self.typing + (min(10, 3.5 + self.letters * 0.04) if report else STEP_STAYS)
        if not self.seen:  # opens from Pal's face
            self.wide = self.wide_speed = self.high_speed = 0.0
            self.high = LETTER * LINE_STEP * s
        self.popped, self.hop, self.fresh = time.time(), 7 if self.seen else 18, True

    def grow(self, t, dt):
        """One moment further, t seconds after the first letter. True when something changed."""
        s, was = self.scale, (self.wide, self.high, self.reach)
        step, pace = LETTER * LINE_STEP * s, self.total / self.typing  # pixels a second
        self.reach = self.total * max(0.0, min(1.0, t / self.typing))
        wide = least = before = 0.0
        lines = 1
        for n, width in enumerate(self.widths):
            edge = self.reach - before
            if edge > 0:
                wide = max(wide, min(width, edge + pace * BOX_GLIDE + 8 * s))  # a little ahead of the words
                least = max(least, min(width, edge - SOFT * s / 2))
            if n and edge > -pace * 0.15:
                lines = n + 1  # the next line's room is there when its first word is
            before += width
        high = step * lines
        if not self.report:  # the next update goes on from the size it has, or a quick run of them would open and close it all the time
            wide, high = max(wide, min(self.wide, max(self.widths))), max(high, min(self.high, step * len(self.lines)))
        self.wide, self.wide_speed = glide(self.wide, wide, self.wide_speed, dt, BOX_GLIDE * 2 if wide < self.wide else BOX_GLIDE)
        self.high, self.high_speed = glide(self.high, high, self.high_speed, dt, BOX_GLIDE)
        self.wide = wide if abs(self.wide - wide) < 0.2 else max(least, self.wide)
        self.high = high if abs(self.high - high) < 0.2 else self.high
        self.drawn = int(self.letters * self.reach / self.total)
        return was != (self.wide, self.high, self.reach)

    def picture(self):
        """The bubble as it is at this moment. The picture always has the same size, so nothing shakes while the box opens: from its
        middle to both sides, and up."""
        s, most = self.scale, (LETTER * LINE_STEP * MOST_LINES + PAD_Y * 2) * self.scale
        if not self.sheet:
            self.sheet = Picture(self.room + (PAD_X * 2 + FACE + GAP + AROUND * 2 + 4) * s, most + AROUND * 2 * s)
        sheet, size = self.sheet, self.sheet.size[0] * self.sheet.size[1] * 4
        width, height = self.wide + (PAD_X * 2 + FACE + GAP) * s, self.high + PAD_Y * 2 * s
        left, top = (sheet.size[0] - width) / 2, AROUND * 0.6 * s + most - height
        if self.plain_for != (self.wide, self.high):
            plus.GdipFlush(sheet.canvas, I(1))
            ctypes.memset(sheet.bits, 0, size)
            paper(sheet, (left, top, width, height), s, self.rim, self.fills)
            self.plain, self.plain_for = ctypes.string_at(sheet.bits, size), (self.wide, self.high)
        else:
            ctypes.memmove(sheet.bits, self.plain, size)
        eyes(sheet.canvas, left + (PAD_X + FACE / 2 - 15.9) * s, top + height / 2, s, self.colour, self.blink)
        body = rounded(left, top, width, height, min(22 * s, height / 2))
        x, y, before = left + (PAD_X + FACE + GAP) * s, top + PAD_Y * s, 0.0
        if self.reach >= self.total:
            x, y = round(x), round(y)
        for n, words in enumerate(self.lines):
            appear(sheet.canvas, words, x, y + LETTER * LINE_STEP * n * s, font(LETTER * s), self.widths[n], self.reach - before, SOFT * s, body)
            before += self.widths[n]
        plus.GdipDeletePath(body)
        return sheet

    def tick(self):
        now = time.time()
        dt, self.last = min(0.05, max(0.001, now - self.last)), now
        on, was = now < self.until, self.seen
        if not on and not was:
            return self.layer.hide()
        self.seen = max(0.0, min(1.0, was + (dt / FADE_IN if on else -dt / FADE_OUT)))
        grew = on and self.grow(now - self.typed_from, dt) or self.fresh
        popping, blink = on and now - self.popped < POP + 0.05, now % 4 > 3.86
        if self.seen != was or grew or popping or blink != self.blink or not self.layer.visible:
            self.blink, self.fresh = blink, False
            s, ease, (left, top, width, height) = self.scale, self.seen * self.seen * (3 - 2 * self.seen), self.area
            whole = (AROUND * 0.6 + PAD_Y * 2 + LETTER * LINE_STEP * MOST_LINES) * s  # its bottom edge is always at the same height
            lower = (1 - bounce((now - self.popped) / POP)) * self.hop if on else (1 - ease) * 6
            shown = self.picture()
            self.layer.show(shown, int(left + (width - shown.size[0]) / 2), int(top + height * LOW - whole + lower * s), ease)


def mixed(colour, other, part):
    return 0xFF000000 | sum(round((colour >> n & 0xFF) * (1 - part) + (other >> n & 0xFF) * part) << n for n in (16, 8, 0))


def light(colour):
    """How light a colour looks, 0 to 1 (WCAG)."""
    parts = ((colour >> n & 0xFF) / 255 for n in (16, 8, 0))
    return sum(k * (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4) for k, c in zip((0.2126, 0.7152, 0.0722), parts))


def shades(colour):
    """From one colour: ink (eyes, the arrow's edge), peel and zest (the pill's two shades), its rim, and the words: the same
    colour, only as much deeper as white words need to read on it."""
    peel = 0xFF000000 | int(colour.lstrip("#"), 16)
    words = 0xFF000000 | sum(round(((peel >> n & 0xFF) / 255) ** 1.15 * 255) << n for n in (16, 8, 0))  # fuller, not browner
    while 1.05 / (light(words) + 0.05) < 3.1:
        words = mixed(words, 0, 0.02)
    ink = 0xFFFFFFFF if light(peel) < 0.1 else 0xFF2A1200
    return ink, peel, mixed(peel, WHITE, 0.16), 0x6E000000 | mixed(peel, WHITE, 0.6) & 0xFFFFFF, words


def filled(words, other=None):
    """The bubble's left and right shade, both deep enough for white words: urPal's own goes from the first colour of the look to
    the second, an agent's keeps to its own colour."""
    if other and light(other) > 0.05:
        return words, other
    return words, mixed(words, WHITE if light(words) < 0.05 else 0, 0.06)


def solid(colour):
    brush = V()
    plus.GdipCreateSolidFill(U(colour), ctypes.byref(brush))
    return brush


def write(canvas, text, x, y, face, colour):
    brush = solid(colour)
    plus.GdipDrawString(canvas, ctypes.c_wchar_p(text), I(-1), face, (F * 4)(x, y, 0, 0), TYPO, brush)
    plus.GdipDeleteBrush(brush)


def appear(canvas, text, x, y, face, width, edge, soft, body):
    """The words of a line as far as they've come (edge, in pixels), the last of them still coming up, and none outside the box."""
    if edge <= 0:
        return
    if edge >= width + soft:
        plus.GdipSetClipPath(canvas, body, I(0))
        write(canvas, text, x, y, face, WHITE)
        return plus.GdipResetClip(canvas)
    high = soft * 2
    for start, end in ((x - soft, x + edge - soft), (x + edge - soft, x + edge)):
        if end <= x:
            continue
        plus.GdipSetClipPath(canvas, body, I(0))
        plus.GdipSetClipRect(canvas, F(start), F(y - high), F(end - start), F(high * 3), I(1))  # 1: only where both are
        if start < x + edge - soft:
            write(canvas, text, x, y, face, WHITE)
        else:
            brush = V()
            plus.GdipCreateLineBrush((F * 2)(start - 0.5, 0), (F * 2)(end + 0.5, 0), U(WHITE), U(0x00FFFFFF), I(0), ctypes.byref(brush))
            plus.GdipDrawString(canvas, ctypes.c_wchar_p(text), I(-1), face, (F * 4)(x, y, 0, 0), TYPO, brush)
            plus.GdipDeleteBrush(brush)
    plus.GdipResetClip(canvas)


def arcs(*corners):
    path = V()
    plus.GdipCreatePath(I(0), ctypes.byref(path))
    for x, y, across, start, sweep in corners:
        plus.GdipAddPathArc(path, F(x), F(y), F(across), F(across), F(start), F(sweep))
    plus.GdipClosePathFigure(path)
    return path


def stadium(x, y, width, height):
    return arcs((x, y, height, 90, 180), (x + width - height, y, height, 270, 180))


def rounded(x, y, width, height, r):
    d = r * 2
    return arcs((x, y, d, 180, 90), (x + width - d, y, d, 270, 90), (x + width - d, y + height - d, d, 0, 90), (x, y + height - d, d, 90, 90))


def fill(canvas, path, colour):
    brush = solid(colour)
    plus.GdipFillPath(canvas, brush, path)
    plus.GdipDeleteBrush(brush)


def outline(canvas, path, colour, width):
    pen = V()
    plus.GdipCreatePen1(U(colour), F(width), I(0), ctypes.byref(pen))
    plus.GdipSetPenLineJoin(pen, I(2))
    plus.GdipDrawPath(canvas, pen, path)
    plus.GdipDeletePen(pen)


def shade(canvas, path, top, bottom, zest, peel):
    brush = V()
    plus.GdipCreateLineBrush((F * 2)(0, top), (F * 2)(0, bottom), U(zest), U(peel), I(0), ctypes.byref(brush))
    plus.GdipFillPath(canvas, brush, path)
    plus.GdipDeleteBrush(brush)


def eyes(canvas, left, middle, scale, colour, blink=False):
    wide, high = 3.4 * scale, (1.4 if blink else 8) * scale
    for eye in range(2):
        x, y = left + 11 * scale + eye * 6.4 * scale, middle - high / 2
        bar = arcs((x, y, wide, 180, 180), (x, y + high - wide, wide, 0, 180))
        fill(canvas, bar, colour)
        plus.GdipDeletePath(bar)


# ---- the Shifter, as in Shifter.cs: the same shapes, times and sizes ----
POINTS, TURNS, REST, TUMBLE, RING, DIP, DONE_STAYS, TYPES_AT_MOST = 72, 0.2, 1.0, 0.62, 0.5, 0.28, 1.6, 30  # seconds, but the first
BIG, BEFORE, AFTER = 1.12, 20, 33  # its size; the room in its picture left of (above) its tip and right of (below) it
SHADOW = (5, 4.2, 3.4, 2.6, 1.8, 1, 0.2)  # how far each layer of its soft shadow reaches
DONE = 0xFF1FA79B


def spread(corners):
    """That many points, evenly along the outline through these corners: one shape can turn into another."""
    sides = [(a, b, math.dist(a, b)) for a, b in zip(corners, corners[1:] + corners[:1])]
    whole, made = sum(side[2] for side in sides), []
    for n in range(POINTS):
        at, side = whole * n / POINTS, 0
        while at > sides[side][2] and side < len(sides) - 1:
            at, side = at - sides[side][2], side + 1
        (ax, ay), (bx, by), long = sides[side]
        made.append((ax + (bx - ax) * at / long, ay + (by - ay) * at / long))
    return made


SHAPES = {"arrow": spread([(1.4, 1.4), (7.9, 19), (10.2, 10.2), (19, 7.9)]),
          "line": spread([(-0.5, -9), (0.5, -9), (0.5, 9), (-0.5, 9)]),
          "tile": spread([(4.6, 4.6), (15.4, 4.6), (15.4, 15.4), (4.6, 15.4)]),
          "tick": spread([(2.6, 10.2), (4, 8.8), (8.4, 13.2), (17.4, 3.4), (18.9, 4.7), (8.5, 16.2)])}


def paired(points, goal):
    """The goal's points in the order that lets every point go the shortest way."""
    best = min(range(POINTS), key=lambda turn: sum((points[n][0] - goal[(n + turn) % POINTS][0]) ** 2 + (points[n][1] - goal[(n + turn) % POINTS][1]) ** 2
                                                   for n in range(0, POINTS, 3)))
    return goal[best:] + goal[:best]


def eased(part):
    part = min(1.0, max(0.0, part))
    return 2 * part * part if part < 0.5 else 1 - (2 - 2 * part) ** 2 / 2


class Shifter:
    """The cursor that turns into what's being done: an arrow goes and presses (a ring opens), a thin line types, a tile tumbles while
    nothing moves it (the model thinks, a page loads), and a tick says it's done. Nothing ever waits for it."""

    def __init__(self, scale, colour):
        self.scale, self.colour, self.sheet = scale, colour, Picture((BEFORE + AFTER) * scale, (BEFORE + AFTER) * scale)
        self.act, self.since, self.tiled, self.tapped = "go", time.time(), 0.0, 0.0
        self.anew()

    def anew(self):
        """It went away: it comes back as an arrow."""
        self.shape, self.points, self.old, self.new = "arrow", SHAPES["arrow"], SHAPES["arrow"], SHAPES["arrow"]
        self.turned, self.armed, self.drawn = 1.0, False, None

    def told(self, act):
        """The next step. A press shows when the cursor is there (next), or at once when the step after it has come already."""
        now = time.time()
        if self.armed:
            self.tapped = now
        self.act, self.since, self.armed = act, now, act == "tap"

    def over(self):
        return self.act == "done" and time.time() - self.since >= DONE_STAYS

    def wanted(self, now):
        still = now - self.since
        if self.act == "done":
            return "tick"
        if still < (TYPES_AT_MOST if self.act == "type" else REST if self.act == "typed" else 0):
            return "line"
        return "tile" if still >= REST else "arrow"

    def next(self, now, dt, there):
        """One moment further; there: the cursor has reached its spot. True when it looks different, and then it's drawn."""
        if self.armed and there:
            self.armed, self.tapped = False, now
        want = self.wanted(now)
        if want != self.shape:
            self.old, self.new = self.points, paired(self.points, SHAPES[want])
            self.shape, self.turned, self.tiled = want, 0.0, now
        self.turned = min(1.0, self.turned + dt / TURNS)
        part, turn = eased(self.turned), 0.0
        if want == "tile":
            rounds = (now - self.tiled) / TUMBLE
            turn = (int(rounds) % 4 + eased((rounds - int(rounds)) * 1.5)) * math.pi / 2 * part
        pressed, ring = (now - self.tapped) / DIP, (now - self.tapped) / RING
        dip, ring = math.sin(pressed * math.pi) if 0 <= pressed < 1 else 0.0, ring if 0 <= ring < 1 else 1.0
        look = (want, self.turned, round(turn, 3), round(dip, 3), ring)
        if look == self.drawn:
            return False
        self.drawn = look
        cos, sin = math.cos(turn), math.sin(turn)
        self.points = []
        for (ax, ay), (bx, by) in zip(self.old, self.new):
            x, y = ax + (bx - ax) * part - 10, ay + (by - ay) * part - 10
            self.points.append((10 + x * cos - y * sin, 10 + x * sin + y * cos))
        self.draw(dip, ring, DONE if want == "tick" else self.colour)
        return True

    def draw(self, dip, ring, colour):
        canvas, s, path = self.sheet.canvas, self.scale, V()
        plus.GdipFlush(canvas, I(1))
        ctypes.memset(self.sheet.bits, 0, self.sheet.size[0] * self.sheet.size[1] * 4)
        k, tip = s * BIG * (1 - dip * 0.16), BEFORE * s
        spots = [v for x, y in self.points for v in (tip + x * k, tip + y * k)]
        plus.GdipCreatePath(I(0), ctypes.byref(path))
        plus.GdipAddPathPolygon(path, (F * len(spots))(*spots), I(POINTS))
        plus.GdipTranslateWorldTransform(canvas, F(0), F(2 * s), I(0))
        for far in SHADOW:
            outline(canvas, path, 0x0D000000, 6.4 * k + far * 2 * s)
        plus.GdipResetWorldTransform(canvas)
        if ring < 1:
            pen, round_ = V(), (2 + 15 * (1 - (1 - ring) ** 3)) * s
            plus.GdipCreatePen1(U(int(255 * (1 - ring)) << 24 | self.colour & 0xFFFFFF), F(2.2 * (1 - ring * 0.6) * s), I(0), ctypes.byref(pen))
            plus.GdipDrawEllipse(canvas, pen, F(tip - round_), F(tip - round_), F(round_ * 2), F(round_ * 2))
            plus.GdipDeletePen(pen)
        outline(canvas, path, WHITE, 6.4 * k)
        outline(canvas, path, colour, 3 * k)
        fill(canvas, path, colour)
        plus.GdipDeletePath(path)


# ---- what it's doing, beside the cursor, as in Tag.cs: the same times and sizes ----
DELAY, SLIDE, UP, WIDEN, TAG_IN, TAG_OUT, STAYS, GOES_ON = 0.08, 0.34, 0.22, 0.35, 0.14, 0.28, 2.6, 30  # seconds
TAG_LETTER, PAD, MOST, WAY = 12, 10, 260, 15  # MOST: as wide as it gets; WAY: how far the words slide
HIGH, RIGHT, BELOW, LEFT, ABOVE, EDGE = 24, 20, 24, 12, 6, 10  # its height; where it is from the cursor's tip; the room it leaves to the edge
PILL_ENDS, PILL_TOP = 60, 20  # beside the older cursor's pill (Buddy.cs)
DARK, RIM = 0xFF070708, 0x17FFFFFF


def slowing(part):
    return 1 - (1 - min(1.0, max(0.0, part))) ** 3


class Tag:
    """The words at an agent's cursor: new ones come up from below while the last ones go up. A step at a spot is told for a moment, then the tag
    goes (the agent is thinking); what goes on, a wait, stays until the next thing. Nothing ever waits for it."""

    def __init__(self, layer, area, scale):
        self.layer, self.area, self.scale = layer, area, scale
        self.said = self.words = self.was = ""
        self.start = self.goal = self.there = 0.0  # the width it came from and goes to; how much of the last words was there when new ones came
        self.since = self.until = self.seen = self.wide = 0.0
        self.sheet = self.drawn = self.at = None

    def face(self):
        return font(TAG_LETTER * self.scale, "Segoe UI Semibold")

    def told(self, text):
        """What it's doing now; until the next thing, unless it's over with one act (acted)."""
        text, now, s = " ".join(text.split()), time.time(), self.scale
        if not text:
            return
        self.until = now + GOES_ON
        if text == self.said and self.seen:
            return
        self.said = text
        (line, *_), wide = in_lines(text, self.face(), (MOST - PAD * 2) * s, 1, s)
        goal = math.ceil(wide + PAD * 2 * s)
        if not self.seen:
            self.was, self.start, self.since = "", goal, 0.0
        elif now - self.since > DELAY:  # else the last words hadn't come up yet, the same step told twice: these take their place
            self.was, self.there, self.start, self.since = self.words, slowing((now - self.since - DELAY) / SLIDE), self.wide, now
        self.words, self.goal = line, goal

    def acted(self):
        """That was one act at a spot: its words stay long enough to read them."""
        self.until = time.time() + STAYS

    def over(self):
        self.until = 0.0

    def tick(self, now, dt, at, pal):
        """One moment further, beside the cursor at this spot: on its left where its part of the screen ends, and above it where that ends below."""
        self.seen = max(0.0, min(1.0, self.seen + (dt / TAG_IN if now < self.until else -dt / TAG_OUT)))
        if not self.seen:
            self.at = None
            return self.layer.hide()
        s, t, (left, top, width, height) = self.scale, min(1.0, now - self.since), self.area
        self.wide = self.start + (self.goal - self.start) * slowing(t / WIDEN)
        look = (self.words, self.was, min(t, DELAY + SLIDE), self.wide)
        x, y = at[0] + (PILL_ENDS if pal else RIGHT) * s, at[1] + (PILL_TOP if pal else BELOW) * s
        if x + self.wide > left + width - EDGE * s:
            x = at[0] - LEFT * s - self.wide
        if y + HIGH * s > top + height - EDGE * s:
            y = at[1] - (ABOVE + HIGH) * s
        where = round(max(left + EDGE * s, x)) - 1, round(max(top + EDGE * s, y)) - 1, self.seen
        if look != self.drawn:
            self.draw(t)
        if look != self.drawn or where != self.at:
            self.layer.show(self.sheet, *where)
        self.drawn, self.at = look, where

    def draw(self, t):
        s = self.scale
        if not self.sheet:
            self.sheet = Picture(MOST * s + 2, HIGH * s + 2)
        canvas, face = self.sheet.canvas, self.face()
        plus.GdipFlush(canvas, I(1))
        ctypes.memset(self.sheet.bits, 0, self.sheet.size[0] * self.sheet.size[1] * 4)
        body = stadium(1, 1, self.wide - 1, HIGH * s - 1)
        fill(canvas, body, DARK)
        outline(canvas, body, RIM, s)
        plus.GdipDeletePath(body)
        plus.GdipSetClipRect(canvas, F(1 + 5 * s), F(2), F(self.wide - 1 - 10 * s), F(HIGH * s - 3), I(0))
        middle = 1 + (HIGH * s - 1 - measure(canvas, self.words, face)[1]) / 2 - TAG_LETTER * s * 0.06  # its letters stand a little low in their line
        come = slowing((t - DELAY) / SLIDE)
        for words, y, much in ((self.was, middle - WAY * s * slowing(t / UP), self.there * (1 - t / UP)), (self.words, middle + WAY * s * (1 - come), come)):
            if words and much > 0:  # at whole pixels, so no letter changes its shape on the way
                write(canvas, words, round(PAD * s) + 1, round(y), face, int(255 * much) << 24 | 0xFFFFFF)
        plus.GdipResetClip(canvas)


class Pal:
    """One agent on the screen: its cursor, the Shifter or the older one (Buddy.cs' Orange, Edge, Sparks, BlobArrow), which glides
    (Glide) to where it acts, with its words beside it, and its bubble, in this agent's colour."""

    def __init__(self, colour, area, scale, film, pal=False, untold=False):
        self.area, self.scale = area, scale
        self.ink, self.peel, self.zest, self.rim, words = shades(colour)
        self.at = self.to = (area[0] + area[2] / 2, area[1] + area[3] / 2)
        self.speed, self.drawn_at, self.last, self.ticks = [0.0, 0.0], None, time.time(), 0
        self.card, self.pointer = Layer(film), Layer(film)
        self.words = Bubble(self.card, area, scale, words, self.peel)
        self.tag = None if untold else Tag(Layer(film), area, scale)
        self.shifter = None if pal else Shifter(scale, self.peel)
        if pal:
            self.draw_arrow()
            self.draw_pill()
        self.say(STARTING)

    def draw_arrow(self):
        scale = self.scale
        f = 1.05 * scale
        self.arrow = V()
        plus.GdipCreatePath(I(0), ctypes.byref(self.arrow))
        curve = lambda *v: plus.GdipAddPathBezier(self.arrow, *(F(x * f) for x in v))  # noqa: E731
        line = lambda *v: plus.GdipAddPathLine(self.arrow, *(F(x * f) for x in v))  # noqa: E731
        curve(1, 0, 0, 0, -1, 1, -0.5, 2)
        line(-0.5, 2, 6, 24)
        curve(6, 24, 6.5, 25.5, 8.5, 25.5, 9, 24)
        line(9, 24, 11.5, 16)
        line(11.5, 16, 19.5, 13.5)
        curve(19.5, 13.5, 21, 13, 21, 11, 19.5, 10.5)
        plus.GdipClosePathFigure(self.arrow)
        self.pens = []
        for step in range(STEPS):
            pen = V()
            plus.GdipCreatePen1(U(int(255 * (1 - step / STEPS) ** 1.6) << 24 | 0xFFFFFF), F(2.4 * scale), I(0), ctypes.byref(pen))
            plus.GdipSetPenLineCap197819(pen, I(2), I(2), I(0))
            self.pens.append(pen)

    def say(self, text):
        """A step beside its cursor, what it found in the bubble."""
        done = text.startswith("Done")
        if self.tag and not done:
            return self.tag.told(text)
        self.words.say(text)
        if done and self.tag:
            self.tag.over()
        if done and self.shifter:
            self.shifter.told("done")

    def move(self, x, y, act):
        if x is not None:
            if self.shifter and self.shifter.over():  # it had gone: it comes back where it acts
                self.at, self.speed = (x, y), [0.0, 0.0]
                self.shifter.anew()
            self.to = (x, y)
        if self.shifter:
            self.shifter.told(act)
        if self.tag and act != "type":
            self.tag.acted()

    def draw_pill(self):
        s, k = self.scale, self.scale * 1.35
        left, top, width, height = 16 * k, 15 * k, 32 * s, 30 * s
        self.frame, self.pill = Picture(left + width + 5 * s, top + height + 5 * s), (left, top, width, height)
        canvas, body = self.frame.canvas, stadium(left, top, width, height)
        shade(canvas, body, top, top + height, self.zest, self.peel)
        outline(canvas, body, self.rim, 2.2 * s)
        plus.GdipDeletePath(body)
        plus.GdipFlush(canvas, I(1))
        self.plain = ctypes.string_at(self.frame.bits, self.frame.size[0] * self.frame.size[1] * 4)

    def edge(self, along):
        left, top, width, height = self.pill
        r, flat = height / 2, max(0, width - height)
        arc = math.pi * r
        along %= 2 * flat + 2 * arc
        if along < flat:
            return left + r + along, top
        along -= flat
        if along < arc:
            a = along / r - math.pi / 2
            return left + width - r + r * math.cos(a), top + r + r * math.sin(a)
        along -= arc
        if along < flat:
            return left + width - r - along, top + height
        a = math.pi / 2 + (along - flat) / r
        return left + r + r * math.cos(a), top + r + r * math.sin(a)

    def sparks(self):
        """This moment of the cursor: two sparks with fading tails chasing round the pill, Pal's eyes, and the arrow swaying."""
        ctypes.memmove(self.frame.bits, self.plain, len(self.plain))
        canvas, now, s = self.frame.canvas, time.time() * 1000, self.scale
        left, top, width, height = self.pill
        whole = 2 * max(0, width - height) + math.pi * height
        head, tail = now % SPARK_TURN / SPARK_TURN * whole, whole * 0.22
        for spark in (0, whole / 2):
            spots = [self.edge(head + spark - tail * step / STEPS) for step in range(STEPS + 1)]
            for step, pen in enumerate(self.pens):
                plus.GdipDrawLine(canvas, pen, F(spots[step][0]), F(spots[step][1]), F(spots[step + 1][0]), F(spots[step + 1][1]))
        eyes(canvas, left, top + height / 2, s, self.ink, now % 4000 > 3860)
        plus.GdipTranslateWorldTransform(canvas, F(3 * s), F(3 * s), I(0))
        plus.GdipRotateWorldTransform(canvas, F(math.sin(now / ARROW_SWAY * 2 * math.pi) * -5), I(0))
        fill(canvas, self.arrow, self.peel)
        outline(canvas, self.arrow, self.ink, 2 * s)
        plus.GdipResetWorldTransform(canvas)

    def tick(self):
        self.ticks, now = self.ticks + 1, time.time()
        dt, self.last = min(0.05, max(0.001, now - self.last)), now
        at = []
        for n in (0, 1):
            where, self.speed[n] = glide(self.at[n], self.to[n], self.speed[n], dt, GLIDE)
            at.append(where)
        self.at = tuple(at)
        if max(abs(self.to[n] - self.at[n]) for n in (0, 1)) < 0.5 and sum(map(abs, self.speed)) < 20:
            self.at, self.speed = self.to, [0.0, 0.0]
        if self.shifter:
            self.shift(now, dt)
        elif self.ticks % 2 == 0 or self.at != self.drawn_at:
            self.sparks()
            tip = int(3 * self.scale)
            self.pointer.show(self.frame, round(self.at[0]) - tip, round(self.at[1]) - tip)
            self.drawn_at = self.at
        self.words.tick()
        if self.tag:
            self.tag.tick(now, dt, self.at, not self.shifter)
        if self.ticks % 3 == 0:  # an agent's own window, opened or typed in, comes up over them
            for layer in (self.card, self.tag and self.tag.layer):
                if layer and layer.visible:
                    layer.keep_on_top()
            self.pointer.keep_on_top()

    def shift(self, now, dt):
        if self.shifter.over():
            self.drawn_at = None
            return self.pointer.hide()
        changed = self.shifter.next(now, dt, max(abs(self.to[n] - self.at[n]) for n in (0, 1)) < 3 * self.scale)
        if changed or self.at != self.drawn_at:
            tip = int(BEFORE * self.scale)
            self.pointer.show(self.shifter.sheet, round(self.at[0]) - tip, round(self.at[1]) - tip)
            self.drawn_at = self.at


def show(film, pal=False, untold=False):
    drawing()
    user.SetProcessDPIAware()
    user.GetDC.restype, gdi.GetDeviceCaps.argtypes = w.HDC, [w.HDC, I]
    scale = gdi.GetDeviceCaps(user.GetDC(None), 88) / 96
    proc = PROC(user.DefWindowProcW)

    class Kind(ctypes.Structure):
        _fields_ = [("style", w.UINT), ("proc", PROC), ("a", I), ("b", I), ("instance", w.HINSTANCE), ("icon", w.HANDLE),
                    ("cursor", w.HANDLE), ("brush", w.HANDLE), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]
    user.RegisterClassW(ctypes.byref(Kind(0, proc, 0, 0, kernel.GetModuleHandleW(None), None, None, None, None, "urPalAgent")))
    told, pals, message = queue.Queue(), {}, w.MSG()

    def read():
        for line in sys.stdin.buffer:
            told.put(line.decode("utf-8", "replace").rstrip("\r\n").split("\t"))
        told.put(["close"])
    threading.Thread(target=read, daemon=True).start()
    while True:
        while user.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
            user.DispatchMessageW(ctypes.byref(message))
        while not told.empty():
            job, *rest = told.get()
            if job == "close":
                return
            if job == "add" and len(rest) == 6:
                pals[rest[0]] = Pal(rest[1], [int(v) for v in rest[2:]], scale, film, pal, untold)
            elif len(rest) >= 2 and rest[0] in pals:
                one = pals[rest[0]]
                if job == "move" and len(rest) == 4:
                    one.move(*(None if v == "-" else float(v) for v in rest[1:3]), rest[3])
                elif job == "say" and rest[1]:
                    one.say(rest[1])
        for one in pals.values():
            one.tick()
        user.MsgWaitForMultipleObjectsEx(0, None, 12, 0x04FF, 4)


if __name__ == "__main__":
    show(*(word in sys.argv[1:] for word in ("film", "pal", "untold")))
