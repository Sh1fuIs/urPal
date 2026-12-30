"""What a window shows, read off the screen itself, for one that tells Windows nothing about what's in it (a game, say): its words, by the text reader that's built into Windows, and
the shapes that look like buttons and icons. So Gemini gets a numbered list there too. By eye alone "Play" hit the game's title twice, 134 pixels too high, and the close-up it got to
aim better was often answered without a look at it: its picture can come after the answer. Nothing leaves the PC for this and nothing is downloaded. 0.13 s for a window of 2560 x 1600."""
import ctypes
import math
import queue
import re
import struct
import threading
import time
import uuid
from collections import Counter
from ctypes import byref, c_double, c_float, c_int, c_uint32, c_void_p, wintypes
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
SMALL_MOST = .15  # seconds for a word that's read once more by itself: it takes 3 to 4 ms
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
SLOW = 1.0  # seconds: a picture whose words would take longer than that to read is read with every second pixel of it, or every third
RATES, LARGE = 3, 200_000  # reads that tell how fast this PC reads, the best of the last ones; pixels a picture has at least to count for that
KEY_NAMES = {"esc": "escape", "enter": "enter", "tab": "tab", "backspace": "backspace", "space": "space", "spacebar": "space", "shift": "shift", "ctrl": "ctrl", "alt": "alt",
             **{f"f{number}": f"f{number}" for number in range(1, 13)}}  # as they're printed on keyboards
A_NUMBER, PER_CENT = re.compile(r"[+\-−–]?\s*\d+(?:[.,:]\d+)*\s*[^\d\s]{0,4}"), re.compile(r"(?<=\d)\s*[oO0]\s?[/|lI]\s?[oO0]$")  # a number with what it's counted in; the ways a % is misread
CLOSER = {}  # what small parts of the screen said when they were read by themselves: {(how wide, its pixels): text}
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


def upright(place, width, height, angle):
    """Where a word stands in the picture itself: the reader turns a picture that it takes for a tilted one, by so many degrees round its middle, and tells the places in the turned one. Real: a window with a
    few words, all of them straight, was read as tilted by 3 degrees, and everything near its sides was told 16 pixels too high or too low."""
    if not angle:
        return place
    left, top, wide, high = place
    across, down, turn = left + wide / 2 - width / 2, top + high / 2 - height / 2, math.radians(angle)
    return (width / 2 + across * math.cos(turn) - down * math.sin(turn) - wide / 2, height / 2 + across * math.sin(turn) + down * math.cos(turn) - high / 2, wide, high)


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
            result = keep(self.get(job, 8))
            lines, found, tilted, angle = keep(self.get(result, 6)), [], keep(self.get(result, 7)), c_double()
            if tilted:
                self.call(tilted, 6, byref(angle), types=(c_void_p,))
            for n in range(self.count(lines)):
                line = self.get(lines, 6, n, types=(c_uint32,))
                words, one = self.get(line, 6), []
                for m in range(self.count(words)):
                    word, place = self.get(words, 6, m, types=(c_uint32,)), (c_float * 4)()
                    self.call(word, 6, byref(place), types=(c_void_p,))
                    one.append((self.text(self.get(word, 7)), upright(tuple(place), width, height, angle.value)))
                    self.free(word)
                self.free(words, line)
                found.append(one)
            return found
        finally:
            self.free(*reversed(held))


class Reader:
    """The engine on a thread of its own: it needs a kind of thread that the caller's may not be, and it reads while the caller looks for shapes."""

    def __init__(self):
        self.jobs, self.broken = queue.SimpleQueue(), ""
        self.rates, self.warm = [], False  # seconds for each pixel in the last large reads; whether the first large one is over, which loads the reader's words
        self.thread = None

    def start(self, pixels, width, height):
        """Begins to read a picture; ask the answer for its lines with wait()."""
        if self.thread is None:
            self.thread = threading.Thread(target=self.run, daemon=True, name="urPal reads the screen")
            self.thread.start()
        job = Job()
        self.jobs.put((job, pixels, width, height))
        return job

    def get_ready(self):
        """Loads the reader before it's needed: the first read of all takes 0.5 to 3 s, any other 0.1 to 0.4."""
        if self.thread is None:
            self.start(*a_word())

    def every(self, width, height):
        """Every how many pixels of a picture that big are read: 1 when this PC reads all of them in SLOW seconds. Real: one read that took long, the very first or one while a browser was starting, counted
        for good, and so did a second: from then on every third pixel was read, of small numbers cut out for a closer look too, and most words were gone from the lists until urPal was started again. The
        first large read never counts, and one that does isn't enough (measured: the first window took 0.74 s, the same one after that 0.2). Never more than the screen is scaled by: letters of the usual size can't be read
        at half of it (measured at 100%: 17 of 46 words were left), and words that take long come with the next reading (Reading.late)."""
        most = width * height * min(self.rates) / SLOW if len(self.rates) > 1 else 0
        return min(1 if most <= 1 else 2 if most <= 4 else 3, scale())

    def run(self):
        try:
            engine = Engine()
        except (OSError, AttributeError) as error:
            engine, self.broken = None, str(error)[:120] or "no text reader"
        while True:
            job, pixels, width, height = self.jobs.get()
            began, large = time.time(), width * height >= LARGE
            try:
                if engine:
                    by = max(self.every(width, height), -(-max(width, height) // engine.most))  # bigger than it takes, or a slow PC: every second pixel
                    pixels, width, height = softer(pixels, width, height, by)
                    job.lines = [[(word, tuple(side * by for side in place)) for word, place in line] for line in engine.read(pixels, width, height)]
                    if large and self.warm:
                        self.rates = [*self.rates, (time.time() - began) / (width * height)][-RATES:]
                    self.warm = self.warm or large
            except OSError as error:
                job.error = str(error)[:120]
            finally:
                del pixels
                job.over.set()


def scale():
    """How many pixels the screen has for one, across: 1 up to 199%, 2 from 200% on."""
    return max(1, (user32.GetDpiForSystem() or 96) // 96)


def a_word(big=5):
    """A small picture that says HELLO TILL, black on white: (pixels, width, height)."""
    rows = ["X.X.XXX.X...X...XXX...XXX.X.X...X..", "X.X.X...X...X...X.X....X..X.X...X..", "XXX.XX..X...X...X.X....X..X.X...X..", "X.X.X...X...X...X.X....X..X.X...X..", "X.X.XXX.XXX.XXX.XXX....X..X.XXX.XXX"]
    rows = ["." * len(rows[0])] * 3 + rows + ["." * len(rows[0])] * 3
    line = [b"".join((b"\0\0\0\xff" if c == "X" else b"\xff" * 4) * big for c in "..." + row + "...") * big for row in rows]
    return b"".join(line), (len(rows[0]) + 6) * big, len(rows) * big


class Job:
    def __init__(self):
        self.over, self.lines, self.error, self.late = threading.Event(), [], "", False

    def wait(self, seconds):
        self.late = not self.over.wait(seconds)
        return [] if self.late else self.lines


READER = Reader()


CARET = 3  # pixels: a change no wider than that is a cursor that blinks


def runs_on(one, other):
    """Whether anything but a blinking cursor differs between two pictures of a window, however small it is: a number that still runs up. About 2 ms."""
    try:
        from squares import np
    except Exception:  # noqa: BLE001 - it can't be loaded on this PC: only what is large counts
        return False
    if one[1:] != other[1:] or one[0] == other[0]:
        return one[1:] != other[1:]
    first, second = (np.frombuffer(shot[0], np.uint32).reshape(shot[2], shot[1]) for shot in (one, other))
    return int((first != second).any(axis=0).sum()) > CARET


def smaller(pixels, width, height, step):
    """The picture with only every so many pixels of it, the middle one of each: (pixels, width, height). 2 ms."""
    if step <= 1:
        return pixels, width, height
    view, half = memoryview(pixels).cast("I"), step // 2
    rows = [view[y * width + half:(y + 1) * width:step].tobytes() for y in range(half, height, step)]
    return b"".join(rows), len(rows[0]) // 4, len(rows)


def softer(pixels, width, height, step):
    """The same for the reader: each pixel is the middle colour of all that it stands for, 10 ms. Real (measured): with every second pixel of a window it read 7 of its 34 words, and "South bench" as "Nurul"."""
    if step <= 1:
        return pixels, width, height
    try:
        from squares import np
    except Exception:  # noqa: BLE001 - it can't be loaded on this PC: every so many pixels it is
        return smaller(pixels, width, height, step)
    wide, high = width // step, height // step
    whole = np.frombuffer(pixels, np.uint8).reshape(height, width, 4)[:high * step, :wide * step]
    total = sum(whole[y::step, x::step].astype(np.uint16) for y in range(step) for x in range(step))
    return (total // (step * step)).astype(np.uint8).tobytes(), wide, high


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


def rows_of_a_list(boxes):
    """Whether these pieces of text in one shape are rows under each other that begin at the same place, with more than a line's height between them: an open menu, no button with two lines on it.
    Real: "Pause" and "Reset level" were one button to click on, and the middle of it was neither."""
    boxes = sorted(boxes, key=lambda b: b[1])
    return len(boxes) > 1 and all(low[1] - up[3] > max(low[3] - low[1], up[3] - up[1]) >= abs(low[0] - up[0]) for up, low in zip(boxes, boxes[1:]))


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
        if len(own) > WORDS_IN_BUTTON or not own and silent > BUTTONS_MOST or rows_of_a_list([words[n][1] for n in own]):
            continue
        taken.update(own)
        listed.append(("button", " ".join(words[n][0] for n in own) or f"{NO_WORDS}, {picture_facts.called(shape[4])}", shape[:4]))
    listed += [("words", text, box) for n, (text, box) in enumerate(words) if n not in taken]
    clear = [icon for icon in icons if not any(icon[0] < box[2] and box[0] < icon[2] and icon[1] < box[3] and box[1] < icon[3] for _, _, box in listed)]
    return listed + [("icon", NO_WORDS, icon) for icon in clear[:ICONS_MOST]]


def in_rows(lines):
    """Words that were read off a picture, as the eye takes them: what stands beside each other in one row is one line, however far apart. Real: a table was read a column at a time, every
    order's number and then every shop, so which order was which shop's, and which was packed, was lost."""
    rows = []
    for line in sorted((sorted(line, key=lambda w: w[1][0]) for line in lines if line), key=lambda line: sum(top + high / 2 for _, (_, top, _, high) in line) / len(line)):
        middle, tall = sum(top + high / 2 for _, (_, top, _, high) in line) / len(line), max(high for _, (*_, high) in line)
        if rows and abs(middle - rows[-1][0]) <= .4 * min(tall, rows[-1][1]):
            rows[-1][2].append(line)
        else:
            rows.append((middle, tall, [line]))
    return [" | ".join(" ".join(word for word, _ in line) for line in sorted(row, key=lambda line: line[0][1][0])) for _, _, row in rows]


class Reading:
    """One reading of a window: .items as agent.visible_controls gives them, each with "read" (how it looked then), and the pixels it was made from."""

    def __init__(self, hwnd, box, pixels):
        self.hwnd, self.box, self.pixels, self.items, self.why = hwnd, box, pixels, [], ""
        self.lines, self.chosen = [], None  # the words as they were read; which tab, day or row is drawn as the chosen one, once somebody asked (says_chosen)
        self.late = None  # the words weren't there in time: the job that still reads them
        self.own = None  # those of .items that are the window's own and in view, once somebody looked (live_mode.Task.own_things): this is a part of the screen, with whatever lies over it

    def says_chosen(self):
        """Which tab, day or row in it is drawn as the chosen one, in lines (stands_out): 3 ms for a board with a table, once for each reading."""
        if self.chosen is None:
            try:
                import stands_out
                self.chosen = stands_out.lines(stands_out.chosen(self.lines, (self.pixels, *self.box[2:])))
            except Exception:  # noqa: BLE001 - the words have to do
                self.chosen = []
        return self.chosen


def read(hwnd, box, last=None, meanwhile=None):
    """Reads a window that's in sight at box (left, top, width, height), in screen pixels. last: the reading before this one, which still holds when the window looks just the
    same (45 ms). meanwhile: what the caller can do while the words are being read."""
    left, top, width, height = box
    reading = Reading(hwnd, box, grab(*box))
    pixels = reading.pixels
    same = last and (last.hwnd, last.box, last.pixels) == (hwnd, box, pixels)
    if same and last.why in ("", READER.broken):
        return last
    if pixels == pixels[:4] * (width * height):
        reading.why = "it's all one colour"  # a game that keeps the screen to itself
        return reading
    job, step = same and getattr(last, "late", None) or READER.start(pixels, width, height), max(1, round(width / LOOK))  # Real: words that came too late never came at all while the window stood still, as the list without them was kept
    look, wide, high = smaller(pixels, width, height, step)
    unit = max(user32.GetDpiForWindow(hwnd) or 96, user32.GetDpiForSystem() or 96) / 96 / step
    found, rows = areas(look, wide, high)
    shaped = boxes(found, rows, wide, high, unit)
    icons = drawn_on(found, rows, wide, high, max(3, 6 * unit), max(ICON * unit, 0.08 * high))
    if meanwhile:
        meanwhile()
    lines = reading.lines = with_left_out(job.wait(READ_MOST) or [], pixels, width, height)
    reading.late = job if getattr(job, "late", False) else None
    reading.why = getattr(job, "error", "") or READER.broken or ("it takes too long" if reading.late else "")

    def full(shape):
        return tuple(side * step for side in shape[:4])
    for kind, name, (a, b, c, d) in things(lines, [(*full(shape), colour(shape[4])) for shape in shaped], [full(icon) for icon in icons]):
        a, b, c, d = max(0, int(a)), max(0, int(b)), min(width, int(c)), min(height, int(d))
        if c > a and d > b:
            reading.items.append({"kind": kind, "name": name, "rect": (left + a, top + b, left + c, top + d), "enabled": True,
                                  "x": min(1000, round((a + c) * 500 / width)), "y": min(1000, round((b + d) * 500 / height)),
                                  "size": ((c - a) * 1000 / width, (d - b) * 1000 / height), "read": (step, smaller(cut(pixels, width, a, b, c, d), c - a, d - b, step)[0])})
    return reading


def with_left_out(lines, pixels, width, height):
    """The lines, with the letters and figures by themselves that the reader left out (left_out.py)."""
    def says(*small):
        job = READER.start(*small)
        lines = job.wait(SMALL_MOST)
        return None if job.late else " ".join(word for line in lines for word, _ in line)
    try:
        import left_out
        return left_out.filled(lines, pixels, width, height, says)
    except Exception:  # noqa: BLE001 - what was read has to do
        return lines


def bigger(pixels, width, height, by):
    """The picture with every pixel that many times across and down: (pixels, width, height)."""
    view = memoryview(pixels).cast("I")
    rows = [b"".join(view[n:n + 1].tobytes() * by for n in range(y * width, (y + 1) * width)) * by for y in range(height)]
    return b"".join(rows), width * by, height * by


def closer(reading, rect):
    """What a small part of a reading says when it's read by itself, bigger: a number, or "". Real (measured on two PCs): of a drawing with "40 %", "90" and "25 %" in it Windows' reader found only the first,
    and cut out with a rim of a quarter of its height, twice as big, it reads all three, 3 ms each."""
    known, rows = part_of(reading, rect)
    if known in CLOSER:
        return CLOSER[known]
    if len(CLOSER) > 200:
        CLOSER.clear()
    CLOSER[known] = ""
    for by in (2, 3):
        lines = READER.start(*bigger(known[1], known[0], rows, by)).wait(READ_MOST)
        said = PER_CENT.sub("%", " ".join(word for line in lines for word, _ in line))
        if A_NUMBER.fullmatch(said):
            CLOSER[known] = said
            break
    return CLOSER[known]


def part_of(reading, rect):
    """A small part of a reading with a rim of a quarter of its height: ((its width, its pixels), its height)."""
    left, top, wide, high = reading.box
    rim = max(3, (rect[3] - rect[1]) // 4)
    a, b, c, d = max(0, rect[0] - left - rim), max(0, rect[1] - top - rim), min(wide, rect[2] - left + rim), min(high, rect[3] - top + rim)
    return (c - a, cut(reading.pixels, wide, a, b, c, d)), d - b


def words_closer(reading, rect):
    """What a small part of a reading says when it's read by itself, bigger, at twice and at three times its size: a word that was misread is mostly read right then. Real: "rain" on a strip of clips was read as
    "ram", so the click on it wasn't done, and the keys after it went to another clip."""
    known, rows = part_of(reading, rect)
    for by in (2, 3):
        lines = READER.start(*bigger(known[1], known[0], rows, by)).wait(READ_MOST)
        yield " ".join(word for line in lines for word, _ in line)


def side_by_side(items):
    """The small things without words that stand in one row close to each other: [[one, the next, ...], ...]. The digits of a number are such things when they don't touch."""
    rows = []
    for item in sorted((i for i in items if i["kind"] == "icon" and wordless(i)), key=lambda i: i["rect"][0]):
        left, top, right, bottom = item["rect"]
        for row in rows:
            _, up, end, low = row[-1]["rect"]
            if left - end <= max(low - up, bottom - top) and min(low, bottom) - max(up, top) >= 0.6 * max(low - up, bottom - top):
                row.append(item)
                break
        else:
            rows.append([item])
    return rows


def with_numbers(items, reading, most=24):
    """The things of a reading, and what a closer look says of the small ones without words and of those with a number in them that isn't a clear one: digits by themselves are what the reader misses."""
    left, top, width, height = reading.box
    gone, found = [], []

    def parts(row):
        """All of a row, then what's on either side of its widest gap: a number and what it's counted in."""
        yield row
        gaps = [(after["rect"][0] - one["rect"][2], n) for n, (one, after) in enumerate(zip(row, row[1:]), 1)]
        if gaps:
            wide, n = max(gaps)
            if wide >= 0.25 * max(i["rect"][3] - i["rect"][1] for i in row):
                yield from (row[:n], row[n:])
    for whole in side_by_side(items)[:most]:
        for row in parts(whole):
            rects = [i["rect"] for i in row]
            a, b, c, d = min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects)
            says = closer(reading, (a, b, c, d)) if 6 <= d - b <= 2 * ICON else ""
            if says:
                break
        if says:
            gone += [i for i in whole if max(a - i["rect"][2], i["rect"][0] - c) <= 0.6 * (d - b)]  # what it's counted in stands right beside it, and is no thing of its own
            found.append(dict(row[0], name=says, kind="words", rect=(a, b, c, d), x=min(1000, round((a + c - 2 * left) * 500 / width)), y=min(1000, round((b + d - 2 * top) * 500 / height)),
                              size=((c - a) * 1000 / width, (d - b) * 1000 / height)))
    for item in items:
        if any(item is one for one in gone):
            continue
        if not wordless(item) and re.search(r"\d", item["name"]) and re.fullmatch(r"\W*\d[\s\d.,:]*\S{0,4}", item["name"]) and not A_NUMBER.fullmatch(item["name"]):
            item = dict(item, name=closer(reading, item["rect"]) or item["name"])
        found.append(item)
    return found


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
        near = [i for i in items if not wordless(i) and alike(i["name"], item["name"], apart(i) <= SAME_PLACE) >= SAME_NAME]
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


SWITCH_WIDE, SWITCH_HIGH = (1.4, 3.2), (.7, 3)  # a switch is so many times as wide as it's high, and as high as the words beside it
ONE_END, UPRIGHT = .12, .1  # how much of the half without the knob may be of another colour, the other half has twice that at least; how much a switch's upper and lower half may differ


def beside(reading, item):
    """What's drawn without words right beside words that were read, on the same ground and the same line: {"kind": "switch", "box" or "" (anything else), "x", "y", "rect"}; None when there's nothing, or something on both sides
    that's as near. A switch is known by its knob, which is at one end of it, and a box to tick by being empty: a bin or a cross beside a name is neither. 3 to 15 ms, only after a click on the words changed nothing. Real (Dec 28): in a
    control panel a click on "Roof vent shut" did nothing, as only the switch beside it reacts, and that one was in the list as a white button without words."""
    from squares import np
    if np is None or item["kind"] != "words" or wordless(item):
        return None
    left, top, wide, high = reading.box
    a, b, c, d = item["rect"][0] - left, item["rect"][1] - top, item["rect"][2] - left, item["rect"][3] - top
    picture, tall = np.frombuffer(reading.pixels, np.uint8).reshape(high, wide, 4)[:, :, :3].astype(np.int16), max(6, d - b)
    codes, counts = np.unique((picture[max(0, b):d, max(0, a):c] // 4 @ np.array([1, 64, 4096], np.int32)).ravel(), return_counts=True)
    ground = np.array([int(codes[counts.argmax()]) >> shift & 63 for shift in (0, 6, 12)]) * 4 + 2
    begins, ends = max(0, (b + d) // 2 - 3 * tall), min(high, (b + d) // 2 + 3 * tall)
    drawn_there = (np.abs(picture[begins:ends] - ground) > OTHER).any(2)
    line = drawn_there[max(0, b + tall // 3 - begins):d - tall // 3 - begins].any(0)
    found = []
    for side, spots in ((-1, range(a - max(2, tall // 6), -1, -1)), (1, range(c + max(2, tall // 6), wide))):
        near = next((x for x in spots if line[x]), None)
        if near is None or any(not wordless(i) and i is not item and i["rect"][0] - left - 2 <= near < i["rect"][2] - left + 2 and i["rect"][1] < item["rect"][3] and item["rect"][1] < i["rect"][3] for i in reading.items):
            continue  # more words
        shape = in_one_piece(drawn_there, near, line, max(0, b + tall // 3 - begins), int(SWITCH_WIDE[1] * SWITCH_HIGH[1] * tall))
        if shape is None:
            continue
        l, t, r, q = shape
        gap, across, down = abs(near - (a if side < 0 else c)), r - l, q - t
        if not SWITCH_HIGH[0] * tall <= down <= SWITCH_HIGH[1] * tall:
            continue
        kind = what_shape(picture[begins + t:begins + q, l:r], tall)
        if kind or gap <= 4 * tall:
            rect = left + l, top + begins + t, left + r, top + begins + q
            found.append((gap, {"kind": kind, "rect": rect, "x": min(1000, round((l + r) * 500 / wide)), "y": min(1000, round((2 * begins + t + q) * 500 / high))}))
    found.sort(key=lambda one: one[0])
    return None if not found or len(found) > 1 and found[1][0] < 2 * found[0][0] else found[0][1]


TURNED = .08  # how much of a small thing's inside looks different once it was turned on or off: a thin tick in a box is .15 to .25 of it, a cursor that blinks in a text box .02


class Turned:
    """Looks, while a click is at work, whether it turned something on or off that's too small to see in a look at the whole window: the box or switch right beside the words that were clicked, or the thing without words
    itself. Called after the click, again and again: True once its inside looks different than in the reading before the click and has stopped changing. Its edge doesn't count: that's where the light under the mouse
    and the ring of what has the cursor are. Nothing is worked out before the click; 1 ms a look, and 3 to 15 once to find what's beside. Real (Dec 29): a click on "Urgent" on a drawn order sheet ticked its
    box, and Gemini was told that nothing had changed and to click what's drawn beside it, which takes the tick out again; a box that a click had emptied was clicked again by urPal itself."""

    def __init__(self, reading, item, rect=None):
        self.reading, self.item, self.rect, self.looked, self.last, self.took = reading, item, rect, rect is not None, None, False
        self.by_words = rect is None and not wordless(item)

    def __call__(self):
        if self.took:
            return True
        try:
            if not self.looked:
                self.looked = True
                self.rect = (beside(self.reading, self.item) or {}).get("rect") if self.by_words else self.item["rect"]
            now = self.rect and self._now()
            now = now if now and other_inside(self._then(), now, TURNED) else self.by_words and self._in_the_line() or None
        except Exception:  # noqa: BLE001 - it can't be looked at: the look at the whole window decides
            self.rect, self.by_words, now = None, False, None
        self.took, self.last = bool(now and self.last and len(now) == len(self.last) and not other_inside(self.last, now, TURNED / 4)), now
        return self.took

    def _in_the_line(self):
        """What looks different in the line of the words that were clicked, when that's one small thing: a box or a switch, also one that Windows' reader took for a letter ("o Fragile" for an empty box and its name,
        "e" for one with a tick; Dec 29, both were told as nothing changed). None when it's as wide as a row (the light under the mouse), as thin as a text cursor, or the words themselves (a link that turns purple)."""
        from squares import np
        (left, top, wide, high), (a, b, c, d) = self.reading.box, self.item["rect"]
        if np is None:
            return None
        tall = max(6, d - b)
        l, t, r, q = max(left, a - 5 * tall), max(top, b - tall // 2), min(left + wide, c + 5 * tall), min(top + high, d + tall // 2)
        now = grab(l, t, r - l, q - t)
        one, other = (np.frombuffer(part, np.uint8).reshape(q - t, r - l, 4)[:, :, :3].astype(np.int16) for part in (cut(self.reading.pixels, wide, l - left, t - top, r - left, q - top), now))
        turned = (np.abs(one - other) > OTHER).any(2)
        across, down = np.flatnonzero(turned.any(0)), np.flatnonzero(turned.any(1))
        if not len(across):
            return None
        x1, x2, y1, y2 = int(across[0]), int(across[-1]) + 1, int(down[0]), int(down[-1]) + 1
        small = tall // 4 <= x2 - x1 <= 9 * tall // 4 and tall // 4 <= y2 - y1 <= 7 * tall // 4 and abs(2 * t + y1 + y2 - b - d) <= tall
        in_words, across, down = min(l + x2, c) - max(l + x1, a), (x2 - x1) // 5, (y2 - y1) // 5
        return cut(now, r - l, x1, y1, x2, y2) if small and in_words <= .4 * (c - a) and turned[y1 + down:y2 - down, x1 + across:x2 - across].mean() > TURNED else None  # not its edge alone: that lights up under the mouse

    def differs(self):
        """One look, for a place that was found only after the click."""
        try:
            return other_inside(self._then(), self._now(), TURNED)
        except Exception:  # noqa: BLE001 - it can't be looked at
            return False

    def _inside(self):
        """Its middle, three fifths of it each way."""
        a, b, c, d = self.rect
        across, down = (c - a) // 5, (d - b) // 5
        return a + across, b + down, c - across, d - down

    def _now(self):
        a, b, c, d = self._inside()
        return grab(a, b, c - a, d - b)

    def _then(self):
        (left, top, wide, _), (a, b, c, d) = self.reading.box, self._inside()
        return cut(self.reading.pixels, wide, a - left, b - top, c - left, d - top)


def other_inside(one, other, share):
    """Whether more than this share of two pictures of the same size is of another colour."""
    if one == other or not one or len(one) != len(other):
        return False
    return sum(any(abs(one[n + part] - other[n + part]) > OTHER for part in range(3)) for n in range(0, len(one), 4)) > share * len(one) / 4


def in_one_piece(there, x, line, first, most):
    """The box round everything that hangs together with what's drawn in this column of the line: (left, top, right, bottom); None when it goes on for further than `most` pixels or out of the strip that's looked at."""
    rows = [y for y in range(first, len(there)) if there[y, x]]
    if not rows:
        return None
    todo, seen = [(rows[0], x)], {(rows[0], x)}
    l, t, r, q = x, rows[0], x + 1, rows[0] + 1
    while todo:
        y, at = todo.pop()
        l, t, r, q = min(l, at), min(t, y), max(r, at + 1), max(q, y + 1)
        if r - l > most or t == 0 or q == len(there):
            return None
        for down, across in ((y + 1, at), (y - 1, at), (y, at + 1), (y, at - 1)):
            if 0 <= across < there.shape[1] and there[down, across] and (down, across) not in seen:
                seen.add((down, across))
                todo.append((down, across))
    return l, t, r, q


def what_shape(cut, tall):
    """"switch", "box" (to tick, empty) or "" by how a small thing is drawn: cut holds its pixels, tall is how high the words beside it are."""
    from squares import np
    down, across = cut.shape[:2]
    if min(down, across) < 6:
        return ""
    edge = max(1, round(down / 12))
    core = cut[2 * edge:-2 * edge]
    if not core.size or (np.abs(core - core[::-1]) > OTHER).any(2).mean() > UPRIGHT:
        return ""
    if SWITCH_WIDE[0] * down <= across <= SWITCH_WIDE[1] * down:
        rows = cut[down // 5:down - down // 5]  # not where its round ends leave the corners
        halves, mains = (rows[:, 2 * edge:across // 2], rows[:, across - across // 2:-2 * edge]), []
        for half in halves:
            codes, counts = np.unique((half // 8 @ np.array([1, 32, 1024], np.int32)).ravel(), return_counts=True)
            mains.append(np.array([int(codes[counts.argmax()]) >> shift & 31 for shift in (0, 5, 10)]) * 8 + 4)

        def other(half, main):
            return (np.abs(half - main) > OTHER).any(2).mean()
        return "switch" if any(other(halves[n], mains[n]) <= ONE_END and other(halves[1 - n], mains[n]) >= 2 * ONE_END for n in (0, 1)) else ""
    if .85 * down <= across <= 1.18 * down and down <= 1.8 * tall:
        inside = cut[down // 4:down - down // 4, across // 4:across - across // 4]
        within_it = np.median(inside, (0, 1))
        rim = (np.abs(cut - within_it) > OTHER).any(2)  # a line round it, which a patch of one colour hasn't
        across_it, down_it = rim[down // 2 - 1:down // 2 + 1].any(0), rim[:, across // 2 - 1:across // 2 + 1].any(1)
        return "box" if (np.abs(inside - within_it) > OTHER).any(2).mean() < .03 and all(one[:3].any() and one[-3:].any() for one in (across_it, down_it)) else ""
    return ""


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


def but_for_its_key(name):
    """A button's name with its one letter or figure left out: the same for "take 1" and "take 2"."""
    return " ".join("." if len(re.sub(r"^\W+|\W+$", "", word)) == 1 else word.casefold() for word in name.split())


def keys_named(items):
    """{key: the words with it}: the keys a screen names itself, as games do. "Fly the kite E", "[Q] Drop it", "Press Shift to run", an "R" on its own beside "Reload". Known by how it's
    written and not by the words, so in any language: a letter that stands alone is a key's when it's a capital, only not before a small word at the start of a line ("A new day")."""
    found, alone, unsure = {}, [], set()
    buttons = {but_for_its_key(item["name"]) for item in items if item.get("kind") == "button" and not wordless(item)}
    for item in items:
        words = [] if wordless(item) else [word for word in item["name"].split() if re.search(r"\w", word)]
        # Real: of "take 1" to "take 4" one was found as words only, as its box wasn't seen while it lit up, and the key 2 was turned down as a guess.
        button = item.get("kind") == "button" or len(words) > 1 and "." in (like := but_for_its_key(item["name"])).split() and like in buttons
        for n, word in enumerate(words):
            bare = re.sub(r"^\W+|\W+$", "", word)
            key = KEY_NAMES.get(bare.casefold()) or (bare.casefold() if re.fullmatch("[A-Z]", bare) else "")
            if not key:
                if button and len(words) > 1 and n in (0, len(words) - 1) and re.fullmatch(r"\d|[ckopsuvwxz]", bare) and not re.search(r"\d", "".join(words[:n] + words[n + 1:])):
                    unsure.add(bare)  # "take 2" may be a row's number, and "leave w" the end of a sentence: no key that's told, but one that may be pressed
                continue
            framed, letter = word[0] in "[({<" or word[-1] in "])}>:", len(bare) == 1
            if bare in ("O", "I") and len(words) > 1 and not framed and not button:
                unsure.add(key)  # mostly a 0 or a 1. Real: "Wagon moves: 0" and "track 1" were told as the keys o and i, and the right key was turned down
                continue
            if len(words) == 1:
                if framed or bare != "X" if letter else framed or item.get("kind") != "button":  # an X closes something, and "Enter" on a button is to be clicked
                    alone.append((key, item))
            elif framed or (bare[0].isupper() if n else words[1][0].isupper() and (letter or bare.isupper() and not item["name"].isupper())):
                found.setdefault(key, " ".join(words[:n] + words[n + 1:]))
    for key, item in alone:
        words = "" if key in found else words_beside(item, items)
        if words:
            found[key] = words
    return {**dict.fromkeys(unsure - found.keys(), ""), **found}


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
    want = plain(words).split()
    return bool(want) and len(want) - len(not_there(names, want)) >= len(want) * MOST_WORDS


def not_there(names, want, least=0):
    """Those of the words (as plain() has them) that aren't among the names that were read. least: so many letters may be misread at the least, one in five else."""
    whole = plain(" ".join(names))
    there, strokes = set(whole.split()), set(drawn(" ".join(names)).split())

    def misread(word):  # none more or less: "accounts" is another word than "account"
        return word.isalpha() and any(len(other) == len(word) and sum(a != b for a, b in zip(word, other)) <= max(least, len(word) // 5) for other in there)
    return [word for word in want if not (word in there or drawn(word) in strokes or word[0] > "\u2e7f" and word in whole or misread(word))]


def news(names, now):
    """Those of the things read now that say something that wasn't there (names: what was read before): a word of its own, not a number that ran on or a letter that's read another way this time. Real: "Episode 12 is
    saved, 1:44" had come up; five of its six words were somewhere on the page before, so nothing new was seen, and the user was told that nobody can see whether it was saved."""
    return [name for name in now if any(len(word) >= (2 if word[0] > "\u2e7f" else 4) and not word.isdigit() for word in not_there(names, plain(name).split(), 1))]


def alike(one, other, there=False):
    """Whether two names are the same thing's, though a letter or two were misread, or one says more than the other: from 0 (no) to 1. there: they stand at the same place, so a word in it may have become another."""
    if plain(one) and plain(one) == plain(other):
        return 1.0
    counts = [re.findall(r"\d+", as_numbers(name)) for name in (one, other)]
    if not there and all(counts) and counts[0] != counts[1] and len(counts[0]) == len(counts[1]):
        return 0.0  # "Level 110" isn't "Level 100", however much of it is the same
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
    if ratio < ALIKE or there:
        return ratio if there and ratio >= ALIKE else 0.0
    a, b = one.split(), other.split()
    if len(a) != len(b):
        a, b = ["".join(a)], ["".join(b)]  # a space too many, or one that was missed
    long = len(a) > 1 and len(one) >= 8
    return ratio if all(misread(x, y, long) for x, y in zip(a, b)) else 0.0


def misread(one, other, long=False):
    """Whether a word can be the other one with a letter misread, two when it's long, and not a word of its own. Real: a click on "South bench" went to "North bench", the only one of the two that was read, and
    "Export" would have gone to "Import". long: more words around it say the same, so a short one can be misread as well."""
    if one == other:
        return True
    size, least = max(len(one), len(other)), min(len(one), len(other))
    most = max(1, size // 5)
    if least < (3 if long else 5) or size - least > most:
        return False
    row = list(range(len(other) + 1))
    for n, x in enumerate(one, 1):  # how many letters are different, one too many or missing
        before, row[0] = row[0], n
        for m, y in enumerate(other, 1):
            before, row[m] = row[m], min(row[m] + 1, row[m - 1] + 1, before + (x != y))
    return row[-1] <= most
