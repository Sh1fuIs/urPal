"""What a window shows, read off the screen itself, for one that tells Windows nothing about what's in it (a game, say): its words, by the text reader that's built into Windows, and
the shapes that look like buttons and icons. So Gemini gets a numbered list there too. By eye alone "Play" hit the game's title twice, 134 pixels too high, and the close-up it got to
aim better was often answered without a look at it: its picture can come after the answer. Nothing leaves the PC for this and nothing is downloaded. 0.13 s for a window of 2560 x 1600."""
import ctypes
import queue
import re
import struct
import threading
import time
import uuid
from collections import Counter
from ctypes import byref, c_float, c_int, c_uint32, c_void_p, wintypes
from difflib import SequenceMatcher

import desktop_apps
import picture_facts

KINDS = {"words", "button", "icon"}  # of the things read: words can be a button or only text; a button is shaped like one; an icon is something small drawn on a plain area
NO_WORDS = "no words"  # how the name of a button or an icon without any begins
LOOK = 640  # pixels across the small look that shapes are found in
SHORT, TALL, UNEVEN = 14, 100, 24  # pixels at 100%: a button is at least and at most so high, and at least so wide; one that isn't of one plain colour has to be bigger
WIDE = 0.5  # of the window: wider is a panel
ICON = 64  # pixels at 100%: an icon is no bigger
PANEL, PLAIN, SMALL = 0.004, 0.9, 0.02  # of the window in one piece: something drawn on that is seen. So much of it is of one colour; all of it when it's smaller than the last
ICONS_MOST, BUTTONS_MOST, WORDS_IN_BUTTON = 25, 64, 3  # icons listed, and buttons without words, the biggest; pieces of text in a button: more is a card with a text on it
READ_MOST = 1.5  # seconds for the words; after that only the shapes are told
NO_SPACE = re.compile("(?<=[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]) (?=[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff])")  # Chinese and Japanese are read letter by letter
STRETCH = re.compile(r"(.)\1{2,}", re.S)  # three pixels or more of one colour in a row
NEXT_TO = frozenset(r * 4096 + g * 64 + b for r in (-1, 0, 1) for g in (-1, 0, 1) for b in (-1, 0, 1))  # colours this far apart are one, with 64 steps for each part
OTHER, MOVED = 24, 0.15  # levels between two colours that aren't the same any more; the part of a thing that has to differ to call it another one
STROKES, DIGITS = str.maketrans("1i0", "llo"), str.maketrans("oil|", "0111")  # what looks the same on a screen, as one letter, and as a digit
SAME_STROKES = 0.98  # how much two names are the same that only differ in such letters: one that's the same to the letter comes first
ALIKE, SAME_NAME = 0.6, 0.8  # how much of two names has to be the same: "SECRCT" is SECRET, a little misread; for the same thing in a newer reading
MOST_WORDS = 0.8  # of a few words that something says are on the screen, this many are enough: the reader misses one now and then
SAME_PLACE, BESIDE = 25, 6  # on the 0-1000 grid: how far a thing without words can have moved and still be the same one; how far beside a thing a spot still means it
SLOW = 0.6  # seconds: words that take longer than that to read are read in a picture half as big the next time
KEY_NAMES = {"esc": "escape", "enter": "enter", "tab": "tab", "backspace": "backspace", "space": "space", "spacebar": "space", "shift": "shift", "ctrl": "ctrl", "alt": "alt",
             **{f"f{number}": f"f{number}" for number in range(1, 13)}}  # as they're printed on keyboards
KEY_FAR = 12  # times a key's own height: how far from it the words that say what it does can begin; a third of that above or below it


gdi32, user32 = ctypes.WinDLL("gdi32"), desktop_apps.user32
user32.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
gdi32.CreateCompatibleDC.argtypes, gdi32.CreateCompatibleDC.restype = [c_void_p], c_void_p
gdi32.CreateDIBSection.argtypes, gdi32.CreateDIBSection.restype = [c_void_p, c_void_p, c_uint32, ctypes.POINTER(c_void_p), c_void_p, c_uint32], c_void_p
gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = [c_void_p, c_void_p], c_void_p
gdi32.BitBlt.argtypes = [c_void_p] + [c_int] * 4 + [c_void_p] + [c_int] * 2 + [wintypes.DWORD]
gdi32.DeleteObject.argtypes, gdi32.DeleteDC.argtypes = [c_void_p], [c_void_p]


def grab(left, top, width, height):
    """The pixels of a part of the screen (blue, green, red and one more byte each). 38 ms for 2560 x 1600."""
    info = ctypes.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0) + b"\x00" * 16)
    screen, bits = user32.GetDC(None), c_void_p()
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateDIBSection(screen, info, 0, byref(bits), None, 0)
    old = gdi32.SelectObject(memory, bitmap) if bitmap else None
    try:
        if not bitmap or not gdi32.BitBlt(memory, 0, 0, width, height, screen, left, top, 0x00CC0020):
            raise OSError("the screen can't be copied")
        gdi32.GdiFlush()
        return ctypes.string_at(bits, width * height * 4)
    finally:
        if bitmap:
            gdi32.SelectObject(memory, old)
            gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)


class Engine:
    """Windows' own text reader (Windows.Media.Ocr), called as it is: no program of its own, no download. It reads the languages the user has in Windows."""
    BGRA = 87

    def __init__(self):
        self.combase = ctypes.WinDLL("combase")
        self.combase.WindowsCreateString.argtypes = [ctypes.c_wchar_p, c_uint32, ctypes.POINTER(c_void_p)]
        self.combase.WindowsDeleteString.argtypes = [c_void_p]
        self.combase.WindowsGetStringRawBuffer.argtypes = [c_void_p, ctypes.POINTER(c_uint32)]
        self.combase.WindowsGetStringRawBuffer.restype = ctypes.c_wchar_p
        self.combase.RoGetActivationFactory.argtypes = [c_void_p, c_void_p, ctypes.POINTER(c_void_p)]
        self.combase.RoInitialize(1)  # for this thread; "already done" is fine
        self.buffers = self.factory("Windows.Security.Cryptography.CryptographicBuffer", "320B7E22-3CB0-4CDF-8663-1D28910065EB")
        self.bitmaps = self.factory("Windows.Graphics.Imaging.SoftwareBitmap", "DF0385DB-672F-4A9D-806E-C2442F343E86")
        makes = self.factory("Windows.Media.Ocr.OcrEngine", "5BFFA85A-3384-3540-9940-699120D428A8")
        most = c_uint32()
        self.call(makes, 6, byref(most), types=(c_void_p,))
        self.most, self.engine = most.value or 2600, self.get(makes, 10)
        self.free(makes)
        if not self.engine:
            raise OSError("no language on this PC can be read")

    @staticmethod
    def call(thing, slot, *args, types=()):
        table = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(c_void_p))[0], ctypes.POINTER(c_void_p))
        result = ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, *types)(table[slot])(thing, *args)
        if result < 0:
            raise OSError(f"Windows' text reader says {result & 0xFFFFFFFF:08x}")

    def get(self, thing, slot, *args, types=()):
        found = c_void_p()
        self.call(thing, slot, *args, byref(found), types=(*types, c_void_p))
        return found

    @staticmethod
    def free(*things):
        for thing in things:
            if thing:
                table = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(c_void_p))[0], ctypes.POINTER(c_void_p))
                ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(table[2])(thing)

    @staticmethod
    def named(ident):
        return ctypes.create_string_buffer(uuid.UUID(ident).bytes_le, 16)

    def factory(self, name, ident):
        text, found = c_void_p(), c_void_p()
        self.combase.WindowsCreateString(name, len(name), byref(text))
        result = self.combase.RoGetActivationFactory(text, self.named(ident), byref(found))
        self.combase.WindowsDeleteString(text)
        if result < 0:
            raise OSError(f"this Windows has no {name}")
        return found

    def text(self, held):
        size = c_uint32()
        text = self.combase.WindowsGetStringRawBuffer(held, byref(size)) or ""
        self.combase.WindowsDeleteString(held)
        return text

    def count(self, many):
        size = c_uint32()
        self.call(many, 7, byref(size), types=(c_void_p,))
        return size.value

    def read(self, pixels, width, height):
        """The lines of text in a picture: [[(word, (left, top, width, height)), ...], ...]."""
        held = []

        def keep(thing):
            held.append(thing)
            return thing
        try:
            buffer = keep(self.get(self.buffers, 9, len(pixels), pixels, types=(c_uint32, ctypes.c_char_p)))
            picture = keep(self.get(self.bitmaps, 9, buffer, self.BGRA, width, height, types=(c_void_p, c_int, c_int, c_int)))
            job, info = keep(self.get(self.engine, 6, picture, types=(c_void_p,))), c_void_p()
            self.call(job, 0, self.named("00000036-0000-0000-C000-000000000046"), byref(info), types=(c_void_p, c_void_p))
            keep(info)
            state, until = c_int(), time.time() + 2 * READ_MOST
            while not state.value:
                self.call(info, 7, byref(state), types=(c_void_p,))
                if time.time() > until:
                    raise OSError("it takes too long")
                if not state.value:
                    time.sleep(0.002)
            if state.value != 1:
                raise OSError(f"it ended with {state.value}")
            lines, found = keep(self.get(keep(self.get(job, 8)), 6)), []
            for n in range(self.count(lines)):
                line = self.get(lines, 6, n, types=(c_uint32,))
                words, one = self.get(line, 6), []
                for m in range(self.count(words)):
                    word, place = self.get(words, 6, m, types=(c_uint32,)), (c_float * 4)()
                    self.call(word, 6, byref(place), types=(c_void_p,))
                    one.append((self.text(self.get(word, 7)), tuple(place)))
                    self.free(word)
                self.free(words, line)
                found.append(one)
            return found
        finally:
            self.free(*reversed(held))


class Reader:
    """The engine on a thread of its own: it needs a kind of thread that the caller's may not be, and it reads while the caller looks for shapes."""

    def __init__(self):
        self.jobs, self.broken, self.by = queue.SimpleQueue(), "", 1
        self.thread = None

    def start(self, pixels, width, height):
        """Begins to read a picture; ask the answer for its lines with wait()."""
        if self.thread is None:
            self.thread = threading.Thread(target=self.run, daemon=True, name="urPal reads the screen")
            self.thread.start()
        job = Job()
        self.jobs.put((job, pixels, width, height))
        return job

    def run(self):
        try:
            engine = Engine()
        except (OSError, AttributeError) as error:
            engine, self.broken = None, str(error)[:120] or "no text reader"
        while True:
            job, pixels, width, height = self.jobs.get()
            began = time.time()
            try:
                if engine:
                    by = max(self.by, -(-max(width, height) // engine.most))  # bigger than it takes, or a slow PC: every second pixel
                    pixels, width, height = smaller(pixels, width, height, by)
                    job.lines = [[(word, tuple(side * by for side in place)) for word, place in line] for line in engine.read(pixels, width, height)]
                    if time.time() - began > SLOW and self.by < 3:
                        self.by += 1
            except OSError as error:
                job.error = str(error)[:120]
            finally:
                del pixels
                job.over.set()


class Job:
    def __init__(self):
        self.over, self.lines, self.error = threading.Event(), [], ""

    def wait(self, seconds):
        if not self.over.wait(seconds):
            self.error = "it takes too long"
            return []
        return self.lines


READER = Reader()


def smaller(pixels, width, height, step):
    """The picture with only every so many pixels of it, the middle one of each: (pixels, width, height). 2 ms."""
    if step <= 1:
        return pixels, width, height
    view, half = memoryview(pixels).cast("I"), step // 2
    rows = [view[y * width + half:(y + 1) * width:step].tobytes() for y in range(half, height, step)]
    return b"".join(rows), len(rows[0]) // 4, len(rows)


def areas(look, wide, high):
    """The areas of one colour in a small look: {area: [left, top, right, bottom, pixels]}, and each row's stretches [(from, to, area, colour), ...]. A stretch is found by a regular
    expression, on a text with a letter for each pixel's colour: 25 ms in place of 170 for one pixel after another."""
    size = wide * high
    value, ones = int.from_bytes(look, "little"), int.from_bytes(b"\x01\0\0\0" * size, "little")
    colours = ((value >> 2) & (ones * 0x3F)) | ((value >> 4) & (ones * 0xFC0)) | ((value >> 6) & (ones * 0x3F000))
    letters = colours.to_bytes(size * 4, "little").decode("utf-32-le", "surrogatepass")
    above, rows, sizes = [], [], []  # above: the stretch each one is joined to, itself when it's the first of its area

    def first(n):
        while above[n] != n:
            above[n] = above[above[n]]
            n = above[n]
        return n
    last = []
    for y in range(high):
        start, now, k = y * wide, [], 0
        for found in STRETCH.finditer(letters, start, start + wide):
            a, b, colour, n = found.start() - start, found.end() - start, ord(found[1]), len(above)
            above.append(n)
            sizes.append((y, a, b))
            while k < len(last) and last[k][1] <= a:
                k += 1
            j = k
            while j < len(last) and last[j][0] < b:
                if last[j][2] - colour in NEXT_TO:
                    one, two = first(last[j][3]), first(n)
                    if one != two:
                        above[max(one, two)] = min(one, two)
                j += 1
            now.append((a, b, colour, n))
        rows.append(now)
        last = now
    found = {}
    for n, (y, a, b) in enumerate(sizes):
        area = found.setdefault(first(n), [a, y, b, y + 1, 0])
        area[0], area[2], area[3], area[4] = min(area[0], a), max(area[2], b), y + 1, area[4] + b - a
    return found, [[(a, b, first(n), colour) for a, b, colour, n in row] for row in rows]


def coloured(rows, wanted):
    """{area: (its colour, how much of it has that, how many it has)} of the areas asked about."""
    has = {area: Counter() for area in wanted}
    for row in rows:
        for a, b, area, colour in row:
            if area in has:
                has[area][colour] += b - a
    most = {area: colours.most_common(1)[0][0] for area, colours in has.items()}
    return {area: (most[area], sum(n for colour, n in colours.items() if colour - most[area] in NEXT_TO) / sum(colours.values()), len(colours)) for area, colours in has.items()}


def boxes(found, rows, wide, high, unit):
    """The areas that are shaped like a button: as far in on the left as on the right in most rows, whatever its corners are like. In a game's page 12 of 13 found were real buttons;
    of the bits of its artwork that were as big, 43 were none by their shape and 5 by their colours. unit: pixels of the look for one at 100%."""
    low, tall, bigger = max(4, SHORT * unit), max(TALL * unit, 0.12 * high), UNEVEN * unit
    size = {n: (right - left, bottom - top) for n, (left, top, right, bottom, pixels) in found.items()
            if low <= right - left <= WIDE * wide and low <= bottom - top <= tall and right - left >= 0.8 * (bottom - top) and pixels >= 0.45 * (right - left) * (bottom - top)}
    colours, shaped = coloured(rows, size), []
    for area, (across, down) in size.items():
        left, top, right, bottom, _ = found[area]
        colour, _, many = colours[area]
        if many > 1 and min(across, down) < bigger:
            continue
        even = reaches = 0
        for y in range(top, bottom):
            own = [(a, b) for a, b, n, _ in rows[y] if n == area]
            if own:
                one, other = own[0][0] - left, right - own[-1][1]
                even, reaches = even + (abs(one - other) <= 1), reaches + (one <= 1 and other <= 1)
        if even >= 0.6 * down and reaches >= max(2, 0.25 * down):
            shaped.append((left, top, right, bottom, colour))
    return shaped


def drawn_on(found, rows, wide, high, least, most):
    """What's drawn on a big plain area, with that area all round it: [(left, top, right, bottom), ...]. Three lines over each other (a menu's button) are one."""
    size = {n: area[4] / (wide * high) for n, area in found.items() if area[4] >= PANEL * wide * high}
    big = {n for n, (_, plainly, many) in coloured(rows, size).items() if plainly >= PLAIN and (many == 1 or size[n] >= SMALL)}
    going, done = [], []
    for y, row in enumerate(rows):
        until = {}
        for a, b, n, _ in row:
            if n not in big:
                continue
            if n in until and 0 < a - until[n] <= most:
                gap = [until[n], y, a, y + 1, n]
                for one in [g for g in going if g[4] == n and g[0] < a + 2 and until[n] - 2 < g[2]]:
                    gap[:3] = min(gap[0], one[0]), min(gap[1], one[1]), max(gap[2], one[2])
                    going.remove(one)
                going.append(gap)
            until[n] = b
        done += [g for g in going if y + 1 - g[3] >= 4]
        going = [g for g in going if y + 1 - g[3] < 4]

    def plain(y, a, b, n):
        return 0 <= y < high and any(m == n and p <= a and b <= q for p, q, m, _ in rows[y])
    return [(a, top, b, bottom) for a, top, b, bottom, n in done + going if least <= max(b - a, bottom - top) <= most and min(b - a, bottom - top) * 5 >= max(b - a, bottom - top)
            and plain(top - 2, a, b, n) and plain(bottom + 1, a, b, n)]


def within(x, y, box):
    return box[0] <= x < box[2] and box[1] <= y < box[3]


def middle(box):
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def pieces(lines, shapes):
    """The words of each line, put together to what belongs together: [(text, box)]. Not across a wide gap, and not from one button into the next: "Notify Favorite" was one line."""
    found = []
    for line in lines:
        part, last = [], None
        for word, (left, top, width, height) in line:
            box = left, top, left + width, top + height
            home = next((n for n, shape in enumerate(shapes) if within(*middle(box), shape)), None)
            if part and (home != last or left - part[-1][1][2] > max(height, part[-1][1][3] - part[-1][1][1])):
                found.append(part)
                part = []
            part.append((word, box))
            last = home
        if part:
            found.append(part)
    return [(NO_SPACE.sub("", " ".join(word for word, _ in part)), (min(b[0] for _, b in part), min(b[1] for _, b in part), max(b[2] for _, b in part), max(b[3] for _, b in part)))
            for part in found if re.search(r"\w", "".join(word for word, _ in part))]


def things(lines, shapes, icons):
    """[(kind, name, box)] from the lines of text, the buttons' shapes [(left, top, right, bottom, colour)] and the icons, all in pixels."""
    written = [(left - height / 4, top - height / 4, left + width + height / 4, top + height * 1.25) for line in lines for _, (left, top, width, height) in line]
    shapes = [s for s in shapes if not any(a <= s[0] and b <= s[1] and s[2] <= c and s[3] <= d for a, b, c, d in written)]  # the letters of a big heading are shapes too
    shapes = [s for s in shapes if not any(o is not s and within(*middle(o), s) and (o[2] - o[0]) * (o[3] - o[1]) * 30 > (s[2] - s[0]) * (s[3] - s[1])
                                           and (o[2] - o[0]) * (o[3] - o[1]) < (s[2] - s[0]) * (s[3] - s[1]) for o in shapes)]  # one with others in it is what they stand on
    words, listed, taken, silent = pieces(lines, shapes), [], set(), 0
    for shape in sorted(shapes, key=lambda s: (s[0] - s[2]) * (s[3] - s[1])):
        own = [n for n, (_, box) in enumerate(words) if within(*middle(box), shape)]
        silent += not own
        if len(own) > WORDS_IN_BUTTON or not own and silent > BUTTONS_MOST:
            continue
        taken.update(own)
        listed.append(("button", " ".join(words[n][0] for n in own) or f"{NO_WORDS}, {picture_facts.called(shape[4])}", shape[:4]))
    listed += [("words", text, box) for n, (text, box) in enumerate(words) if n not in taken]
    clear = [icon for icon in icons if not any(icon[0] < box[2] and box[0] < icon[2] and icon[1] < box[3] and box[1] < icon[3] for _, _, box in listed)]
    return listed + [("icon", NO_WORDS, icon) for icon in clear[:ICONS_MOST]]


class Reading:
    """One reading of a window: .items as agent.visible_controls gives them, each with "read" (how it looked then), and the pixels it was made from."""

    def __init__(self, hwnd, box, pixels):
        self.hwnd, self.box, self.pixels, self.items, self.why = hwnd, box, pixels, [], ""
        self.own = None  # those of .items that are the window's own and in view, once somebody looked (live_mode.Task.own_things): this is a part of the screen, with whatever lies over it


def read(hwnd, box, last=None, meanwhile=None):
    """Reads a window that's in sight at box (left, top, width, height), in screen pixels. last: the reading before this one, which still holds when the window looks just the
    same (45 ms). meanwhile: what the caller can do while the words are being read."""
    left, top, width, height = box
    reading = Reading(hwnd, box, grab(*box))
    pixels = reading.pixels
    if last and (last.hwnd, last.box, last.pixels) == (hwnd, box, pixels):
        return last
    if pixels == pixels[:4] * (width * height):
        reading.why = "it's all one colour"  # a game that keeps the screen to itself
        return reading
    job, step = READER.start(pixels, width, height), max(1, round(width / LOOK))
    look, wide, high = smaller(pixels, width, height, step)
    unit = max(user32.GetDpiForWindow(hwnd) or 96, user32.GetDpiForSystem() or 96) / 96 / step
    found, rows = areas(look, wide, high)
    shaped = boxes(found, rows, wide, high, unit)
    icons = drawn_on(found, rows, wide, high, max(3, 6 * unit), max(ICON * unit, 0.08 * high))
    if meanwhile:
        meanwhile()
    lines = job.wait(READ_MOST)
    reading.why = job.error or READER.broken

    def full(shape):
        return tuple(side * step for side in shape[:4])
    for kind, name, (a, b, c, d) in things(lines, [(*full(shape), colour(shape[4])) for shape in shaped], [full(icon) for icon in icons]):
        a, b, c, d = max(0, int(a)), max(0, int(b)), min(width, int(c)), min(height, int(d))
        if c > a and d > b:
            reading.items.append({"kind": kind, "name": name, "rect": (left + a, top + b, left + c, top + d), "enabled": True,
                                  "x": min(1000, round((a + c) * 500 / width)), "y": min(1000, round((b + d) * 500 / height)),
                                  "size": ((c - a) * 1000 / width, (d - b) * 1000 / height), "read": (step, smaller(cut(pixels, width, a, b, c, d), c - a, d - b, step)[0])})
    return reading


def cut(pixels, width, a, b, c, d):
    """A part of a picture: its pixels from (a, b) to (c, d)."""
    return b"".join(pixels[(y * width + a) * 4:(y * width + c) * 4] for y in range(b, d))


def still(item):
    """Whether a thing that was read off the screen still looks as it did. 1 to 5 ms: only its own part of the screen is copied."""
    (step, then), (left, top, right, bottom) = item["read"], item["rect"]
    try:
        now = smaller(grab(left, top, right - left, bottom - top), right - left, bottom - top, step)[0]
    except OSError:
        return True  # can't look: as it was read
    if now == then:
        return True
    changed = sum(any(abs(now[n + part] - then[n + part]) > OTHER for part in range(3)) for n in range(0, len(then), 4))
    return changed <= MOVED * len(then) / 4


def again(item, items):
    """The same thing in a newer reading, None when it isn't there any more: by its name, wherever that is now, or by its place when it has no words."""
    def apart(other):
        return max(abs(other["x"] - item["x"]), abs(other["y"] - item["y"]))
    if wordless(item):
        near = [i for i in items if wordless(i) and apart(i) <= SAME_PLACE]
    else:
        near = [i for i in items if not wordless(i) and alike(i["name"], item["name"]) >= SAME_NAME]
        near = [i for i in near if drawn(i["name"]) == drawn(item["name"])] or near  # "Level 10" before "Level 11", which is nearer now
    return min(near, key=apart, default=None)


def compared(told, items):
    """A list that was told, {number: thing}, brought up to date with a newer reading: (the list now, the numbers in it of what's new there or says something else, those of what wasn't
    found any more). A thing keeps its number as long as it's found: by its name, by its place when it says something else now (a score, a clock) or has no words. What isn't found stays in
    the list as well: a letter can be misread, and whether it's still there is looked at when it's clicked."""
    left, now, new, names = {n: item for n, item in told.items() if item.get("read")}, dict(told), [], {}
    for n, item in left.items():
        if not wordless(item):
            names.setdefault(plain(item["name"]), []).append(n)

    def apart(n, item):
        return max(abs(left[n]["x"] - item["x"]), abs(left[n]["y"] - item["y"]))
    others = []
    for item in items:  # most names are the same to the letter: comparing each one with every other takes long
        same = [] if wordless(item) else [n for n in names.get(plain(item["name"]), ()) if n in left]
        if same:
            n = min(same, key=lambda n: apart(n, item))
            now[n] = item
            del left[n]
        else:
            others.append(item)
    most = max(told, default=0)
    for item in others:
        same = again(item, list(left.values()))
        if same and not wordless(item) and numbers(same["name"]) != numbers(item["name"]):
            same = None  # "Level 11" isn't "Level 10" gone on, unless it stands in its place
        there = same or next((i for i in left.values() if not wordless(item) and not wordless(i) and (within(*middle(i["rect"]), item["rect"]) or within(*middle(item["rect"]), i["rect"]))), None)
        n = next((n for n, i in left.items() if i is there), None)
        if n is None:
            n = most = most + 1
        else:
            del left[n]
        if not same:
            new.append(n)
        now[n] = item
    return now, new, set(left)


def numbers(text):
    return re.findall(r"\d+", as_numbers(text))


def at_spot(items, x, y):
    """The thing at a spot of the window (0-1000 grid), the smallest one there; None when nothing was read there."""
    there = [i for i in items if reaches(i, x, y)]
    return min(there, key=lambda i: (i["rect"][2] - i["rect"][0]) * (i["rect"][3] - i["rect"][1]), default=None)


def reaches(item, x, y):
    """Whether a spot is on a thing or just beside it. Its size on the grid goes by where its middle is: both are parts of one window."""
    wide, high = item["size"]
    return abs(item["x"] - x) <= wide / 2 + BESIDE and abs(item["y"] - y) <= high / 2 + BESIDE


def colour(code):
    """(red, green, blue) of a colour as areas() counts it."""
    return tuple(min(255, (code >> shift & 63) * 4 + 2) for shift in (12, 6, 0))


def plain(text):
    return NO_SPACE.sub("", " ".join(re.findall(r"\w+", str(text or "").casefold())))


def drawn(text):
    """A name by how it's drawn: 1, l and I are one stroke, 0 and O a circle. Real: the account "R11" was read as "Ril", and nobody finds it under its name then."""
    return plain(re.sub(r"(?<=\w)\||\|(?=\w)", "l", str(text or ""))).translate(STROKES)


def as_numbers(text):
    """A name with what stands in its numbers and looks like a digit taken for one: "Level 1O" is level 10. A word without any digit stays as it is."""
    return re.sub(r"[oil|]*\d[\doil|]*", lambda number: number.group().translate(DIGITS), str(text or "").casefold())


def wordless(item):
    return item["name"].startswith(NO_WORDS)


def in_copies(hwnd):
    """Whether a window is there in a copy of the screen: one can ask Windows to leave it out."""
    hidden = wintypes.DWORD()
    return not (user32.GetWindowDisplayAffinity(hwnd, byref(hidden)) and hidden.value)


def keys_named(items):
    """{key: the words with it}: the keys a screen names itself, as games do. "Fly the kite E", "[Q] Drop it", "Press Shift to run", an "R" on its own beside "Reload". Known by how it's
    written and not by the words, so in any language: a letter that stands alone is a key's when it's a capital, only not before a small word at the start of a line ("A new day")."""
    found, alone = {}, []
    for item in items:
        words = [] if wordless(item) else [word for word in item["name"].split() if re.search(r"\w", word)]
        for n, word in enumerate(words):
            bare = re.sub(r"^\W+|\W+$", "", word)
            key = KEY_NAMES.get(bare.casefold()) or (bare.casefold() if re.fullmatch("[A-Z]", bare) else "")
            if not key:
                continue
            framed, letter = word[0] in "[({<" or word[-1] in "])}>:", len(bare) == 1
            if len(words) == 1:
                if framed or bare != "X" if letter else framed or item.get("kind") != "button":  # an X closes something, and "Enter" on a button is to be clicked
                    alone.append((key, item))
            elif framed or (bare[0].isupper() if n else words[1][0].isupper() and (letter or bare.isupper() and not item["name"].isupper())):
                found.setdefault(key, " ".join(words[:n] + words[n + 1:]))
    for key, item in alone:
        words = "" if key in found else words_beside(item, items)
        if words:
            found[key] = words
    return found


def words_beside(item, items):
    """The words that go with a key that stands on its own: the nearest ones in its row, or right above or below it."""
    if not item.get("rect"):
        return ""
    left, top, right, bottom = item["rect"]
    high, near = max(bottom - top, 1), []
    for other in items:
        if other is item or wordless(other) or not other.get("rect") or not re.search(r"[^\W\d_]{2}", other["name"]) or other["name"].casefold() in KEY_NAMES:
            continue
        a, b, c, d = other["rect"]
        across, down = max(a - right, left - c, 0), max(b - bottom, top - d, 0)
        if across + 3 * down <= KEY_FAR * high and not (across and down):
            near.append((across + 3 * down, other["name"]))
    return min(near, default=(0, ""))[1]


def shows(names, words):
    """Whether these words are among the names that were read, wherever they are and a letter misread or not. A number has to be just that one."""
    want, whole = plain(words).split(), plain(" ".join(names))
    there = set(whole.split())
    strokes = set(drawn(" ".join(names)).split())

    def misread(word):  # one letter in five, and none more or less: "accounts" is another word than "account"
        return word.isalpha() and any(len(other) == len(word) and sum(a != b for a, b in zip(word, other)) <= len(word) // 5 for other in there)
    found = sum(word in there or drawn(word) in strokes or word[0] > "\u2e7f" and word in whole or misread(word) for word in want)
    return bool(want) and found >= len(want) * MOST_WORDS


def alike(one, other):
    """Whether two names are the same thing's, though a letter or two were misread, or one says more than the other: from 0 (no) to 1."""
    if plain(one) and plain(one) == plain(other):
        return 1.0
    one, other = drawn(one), drawn(other)
    if not one or not other:
        return 0.0
    if one == other:
        return SAME_STROKES
    if min(len(one), len(other)) >= 3 and (f" {one} " in f" {other} " or f" {other} " in f" {one} "):
        return 0.9
    if min(len(one), len(other)) < 5 and len(one) != len(other):
        return 0.0  # "Pay" isn't "Play"
    ratio = SequenceMatcher(None, one, other).ratio()
    return ratio if ratio >= ALIKE else 0.0
