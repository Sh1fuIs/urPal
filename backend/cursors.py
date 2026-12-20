"""What the user sees of every agent: urPal's own cursor (Buddy.cs: the same arrow, eyes, sparks, sizes and glide) in the agent's
colour, and what it's doing in the same small white bubble as urPal's own updates, with a dot in its colour, at a fixed place at
the top of its part of the screen. A bubble goes away by itself once it can have been read. The real mouse isn't touched, clicks go through all of it, and none of it is in the pictures Gemini gets.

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


class Cursors:
    """agents: [(name, "#RRGGBB", (left, top, width, height) of its part of the screen)], or none yet (add)."""

    def __init__(self, agents=(), in_pictures=False):
        self.lock = threading.Lock()
        self.shown = subprocess.Popen([sys.executable, os.path.abspath(__file__)] + (["film"] if in_pictures else []),
                                      stdin=subprocess.PIPE, creationflags=0x08000000)
        for name, _, area in agents:
            self.add(name, area)

    def add(self, name, area):
        self._tell("add", name, *area)

    def move(self, name, x, y):
        self._tell("move", name, x, y)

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
LOOKS = {  # ink (eyes, text, the arrow's edge), peel, zest (the pill's two shades), the pill's rim. Orange is urPal's own.
    "Orange": (0xFF2A1200, 0xFFFF8C00, 0xFFFFA228, 0x6EFFD6A0),
    "Blue": (0xFF00142E, 0xFF2E9BFF, 0xFF5CB4FF, 0x6EB0DBFF),
    "Green": (0xFF002612, 0xFF2BC96A, 0xFF5ADE8E, 0x6EB8F7D0)}
GLIDE, SPARK_TURN, ARROW_SWAY, STEPS = 0.06, 1400, 1600, 18
STARTING = "Starting"
# The bubble, as in Buddy.cs: seconds to come and go, how long an update and an agent's report stay, and lines at most.
FADE_IN, FADE_OUT, STEP_STAYS, REPORT_STAYS, STEP_LINES, REPORT_LINES = 0.14, 0.28, 2.6, (5, 14), 2, 4
WHITE, INK = 0xFFFFFFFF, 0xFF0E0E10


def drawing():
    """Everything below needs Windows' drawing library, which the agents' own process never loads."""
    global user, gdi, kernel, plus, PROC, TYPO, WRAP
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
    token, TYPO, WRAP = ctypes.c_size_t(), V(), V()
    plus.GdiplusStartup(ctypes.byref(token), (U * 6)(1, 0, 0, 0, 0, 0), None)
    plus.GdipStringFormatGetGenericTypographic(ctypes.byref(TYPO))
    plus.GdipCloneStringFormat(TYPO, ctypes.byref(WRAP))
    plus.GdipSetStringFormatFlags(WRAP, I(0x2000))  # whole lines only
    plus.GdipSetStringFormatTrimming(WRAP, I(4))  # "…" after the last word that fits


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


def font(size, name="Segoe UI Semibold", _made={}):
    if (size, name) not in _made:
        family, made = V(), V()
        plus.GdipCreateFontFamilyFromName(ctypes.c_wchar_p(name), None, ctypes.byref(family))
        plus.GdipCreateFont(family, F(size), I(0), I(2), ctypes.byref(made))
        _made[(size, name)] = made
    return _made[(size, name)]


def measure(canvas, text, face):
    took = (F * 4)()
    plus.GdipMeasureString(canvas, ctypes.c_wchar_p(text), I(-1), face, (F * 4)(), TYPO, took, None, None)
    return took[2], took[3]


def wrapped(canvas, text, face, width, lines):
    """(width, height, letters that fit, lines) of text in at most that width and that many lines."""
    took, letters, filled, line = (F * 4)(), I(), I(), F()
    plus.GdipGetFontHeight(face, canvas, ctypes.byref(line))
    plus.GdipMeasureString(canvas, ctypes.c_wchar_p(text), I(-1), face, (F * 4)(0, 0, width, line.value * lines + 2), WRAP, took,
                           ctypes.byref(letters), ctypes.byref(filled))
    return took[2], took[3], letters.value, filled.value


def bubble(text, lines, colour, room, s):
    """The white bubble of Buddy.cs, with a dot in the agent's colour before the words."""
    ruler, face = Picture(1, 1), font(15 * s)
    wide, high, letters, count = wrapped(ruler.canvas, text, face, room, lines)
    narrower = room - 12 * s  # as narrow as the same number of lines allows, so the last line isn't one lonely word
    while count > 1 and narrower > 120 * s:
        tried = wrapped(ruler.canvas, text, face, narrower, lines)
        if tried[3] != count or tried[2] < letters:
            break
        wide, high, narrower = tried[0], tried[1], narrower - 12 * s
    ruler.close()
    edge, pad, down, dot = 10 * s, 16 * s, 11 * s, 18 * s
    left, top, width, height = edge, edge * 0.6, wide + 2 * s + pad * 2 + dot, high + down * 2
    picture = Picture(left + width + edge, top + height + edge * 1.4)
    for ring in range(10, 0, -1):
        out = edge * 0.95 * ring * ring / 100
        shade_ = rounded(left - out, top - out + 2 * s, width + out * 2, height + out * 2, 18 * s + out)
        fill(picture.canvas, shade_, 0x06000000)
        plus.GdipDeletePath(shade_)
    body = rounded(left, top, width, height, min(18 * s, height / 2))
    fill(picture.canvas, body, WHITE)
    outline(picture.canvas, body, 0x1A000000, 1)
    plus.GdipDeletePath(body)
    spot = rounded(left + pad, top + down + (high / count - 10 * s) / 2, 10 * s, 10 * s, 5 * s)
    fill(picture.canvas, spot, colour)
    plus.GdipDeletePath(spot)
    ink = solid(INK)
    plus.GdipDrawString(picture.canvas, ctypes.c_wchar_p(text), I(-1), face, (F * 4)(left + pad + dot, top + down, wide + 2 * s, high + 2), WRAP, ink)
    plus.GdipDeleteBrush(ink)
    return picture


def solid(colour):
    brush = V()
    plus.GdipCreateSolidFill(U(colour), ctypes.byref(brush))
    return brush


def write(canvas, text, x, y, face, colour):
    brush = solid(colour)
    plus.GdipDrawString(canvas, ctypes.c_wchar_p(text), I(-1), face, (F * 4)(x, y, 0, 0), TYPO, brush)
    plus.GdipDeleteBrush(brush)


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


class Pal:
    """One agent on the screen. Buddy.cs' Orange, Edge, Sparks, BlobArrow, Glide and Bubble, for this agent's colour."""

    def __init__(self, name, area, scale, film):
        self.name, self.area, self.scale = name, area, scale
        self.ink, self.peel, self.zest, self.rim = LOOKS.get(name) or LOOKS["Orange"]
        self.at = self.to = (area[0] + area[2] / 2, area[1] + area[3] / 2)
        self.speed, self.drawn_at, self.last, self.ticks = [0.0, 0.0], None, time.time(), 0
        self.said, self.words, self.until, self.seen = "", None, 0, 0.0
        self.card, self.pointer = Layer(film), Layer(film)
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

        self.draw_pill()
        self.say(STARTING)

    def say(self, text):
        report = text.startswith("Done")
        self.until = time.time() + (max(REPORT_STAYS[0], min(REPORT_STAYS[1], 3.5 + len(text) * 0.045)) if report else STEP_STAYS)
        if text != self.said:
            self.said = text
            if self.words:
                self.words.close()
            room = min(300 * self.scale, self.area[2] - 90 * self.scale)
            self.words = bubble(text, REPORT_LINES if report else STEP_LINES, self.peel, room, self.scale)
            self.seen = min(self.seen, 0.99)  # shows the new words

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

    def show_words(self, now, dt):
        on, was = now < self.until, self.seen
        if not on and not was:
            return self.card.hide()
        self.seen = max(0.0, min(1.0, was + (dt / FADE_IN if on else -dt / FADE_OUT)))
        if self.seen != was or not self.card.visible:
            ease, (left, top, width, _) = self.seen * self.seen * (3 - 2 * self.seen), self.area
            self.card.show(self.words, int(left + (width - self.words.size[0]) / 2), int(top + (64 - (1 - ease) * 6) * self.scale), ease)

    def tick(self):
        self.ticks, now = self.ticks + 1, time.time()
        dt, self.last = min(0.05, max(0.001, now - self.last)), now
        at = []
        for n in (0, 1):  # a spring that eases out and in, and keeps its speed when the spot changes mid-move
            omega = 2 / GLIDE
            x = omega * dt
            decay, change = 1 / (1 + x + 0.48 * x * x + 0.235 * x * x * x), self.at[n] - self.to[n]
            temp = (self.speed[n] + omega * change) * dt
            self.speed[n] = (self.speed[n] - omega * temp) * decay
            at.append(self.to[n] + (change + temp) * decay)
        self.at = tuple(at)
        if max(abs(self.to[n] - self.at[n]) for n in (0, 1)) < 0.5 and sum(map(abs, self.speed)) < 20:
            self.at, self.speed = self.to, [0.0, 0.0]
        if self.ticks % 2 == 0 or self.at != self.drawn_at:
            self.sparks()
            tip = int(3 * self.scale)
            self.pointer.show(self.frame, round(self.at[0]) - tip, round(self.at[1]) - tip)
            self.drawn_at = self.at
        self.show_words(now, dt)
        if self.ticks % 3 == 0:  # an agent's own window, opened or typed in, comes up over them
            if self.card.visible:
                self.card.keep_on_top()
            self.pointer.keep_on_top()


def show(film):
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
            if job == "add" and len(rest) == 5:
                pals[rest[0]] = Pal(rest[0], [int(v) for v in rest[1:]], scale, film)
            elif len(rest) >= 2 and rest[0] in pals:
                pal = pals[rest[0]]
                if job == "move" and len(rest) == 3:
                    pal.to = (float(rest[1]), float(rest[2]))
                elif job == "say" and rest[1]:
                    pal.say(rest[1])
        for pal in pals.values():
            pal.tick()
        user.MsgWaitForMultipleObjectsEx(0, None, 12, 0x04FF, 4)


if __name__ == "__main__":
    show("film" in sys.argv[1:])
