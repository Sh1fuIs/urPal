"""What a drawing is made of, measured from its pixels: which colours, where, and whether each thing is filled or only a line around something else.
A model that was shown a red outline called it "a filled red rectangle", twice. Nothing is said about a photo: too much is in it."""
import ctypes
from collections import Counter
from itertools import groupby

POINTS = 160_000  # looked at, at most: a bigger picture is measured on every 2nd, 3rd ... pixel
STEP_MOST = 4  # beyond that a thin line falls between the pixels
BUSY = 60  # bigger things than this many: a photo or a screenshot
BACKGROUND = 0.3  # of the picture in one colour, at least
THING = 0.03  # of the picture's width or height, at least: smaller ones are marks (letters, dots)
MOST = 8  # things told, at most


def pixels(data):
    """(width, height, blue, green, red) of a PNG's or JPEG's bytes, one byte for each pixel in each; None when Windows can't read it."""
    plus, shell, ole = ctypes.WinDLL("gdiplus"), ctypes.WinDLL("shlwapi"), ctypes.WinDLL("ole32")
    pointer, number = ctypes.c_void_p, ctypes.c_uint
    shell.SHCreateMemStream.restype, shell.SHCreateMemStream.argtypes = pointer, [ctypes.c_char_p, number]
    token, image, stream = ctypes.c_size_t(), pointer(), None
    if plus.GdiplusStartup(ctypes.byref(token), (number * 6)(1, 0, 0, 0, 0, 0), None):
        return None
    try:
        stream = shell.SHCreateMemStream(data, len(data))
        if not stream or plus.GdipCreateBitmapFromStream(pointer(stream), ctypes.byref(image)):
            return None
        width, height = number(), number()
        plus.GdipGetImageWidth(image, ctypes.byref(width))
        plus.GdipGetImageHeight(image, ctypes.byref(height))
        w, h = width.value, height.value
        if not w or not h or w * h > POINTS * STEP_MOST ** 2:
            return None

        class Bits(ctypes.Structure):
            _fields_ = [("width", number), ("height", number), ("stride", ctypes.c_int), ("format", ctypes.c_int), ("at", pointer), ("reserved", ctypes.c_size_t)]
        bits, all_of_it = Bits(), (ctypes.c_int * 4)(0, 0, w, h)
        if plus.GdipBitmapLockBits(image, all_of_it, 1, 0x26200A, ctypes.byref(bits)):  # to read, 32 bits a pixel
            return None
        try:
            raw = ctypes.string_at(bits.at, bits.stride * h) if bits.stride == w * 4 else b""
        finally:
            plus.GdipBitmapUnlockBits(image, ctypes.byref(bits))
        return (w, h, raw[0::4], raw[1::4], raw[2::4]) if raw else None
    finally:
        if image:
            plus.GdipDisposeImage(image)
        if stream:
            release = ctypes.WINFUNCTYPE(ctypes.c_ulong, pointer)(ctypes.cast(ctypes.cast(stream, ctypes.POINTER(pointer))[0], ctypes.POINTER(pointer))[2])
            release(stream)
        plus.GdiplusShutdown(token)


def things(width, height, blue, green, red):
    """(the background's colour, [thing], [small mark]): each {"box": (x1, y1, x2, y2), "colour": (r, g, b), "count", "filled", "middle"}, biggest first;
    None when it isn't a drawing. A thing is every pixel of about one colour that touches."""
    coarse = bytes(v >> 5 for v in range(256))
    keys = [bytes(map(lambda b, g, r: 0 if (b, g, r) == (0, 0, 0) else (b << 5 | g << 2 | r >> 1) or 1,
                      *(p[y * width:(y + 1) * width].translate(coarse) for p in (blue, green, red)))) for y in range(height)]
    parent, runs, above = [], [], []

    def top(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n
    for y, row in enumerate(keys):
        x, now = 0, []
        for key, same in groupby(row):
            end, number = x + len(list(same)), len(runs)
            runs.append((y, x, end, key))
            parent.append(number)
            now.append(number)
            x = end
        at = 0
        for number in now:
            _, x1, x2, key = runs[number]
            while at < len(above) and runs[above[at]][2] < x1:
                at += 1
            for other in above[at:]:
                if runs[other][1] > x2:
                    break
                if runs[other][3] == key:
                    parent[top(number)] = top(other)
        above = now
        if len(runs) > 60_000:
            return None
    found, whose = {}, []
    for number, (y, x1, x2, _) in enumerate(runs):
        whole = top(number)
        whose.append(whole)
        one = found.setdefault(whole, {"box": [x1, y, x2, y], "count": 0, "seen": Counter()})
        box = one["box"]
        box[0], box[2], box[3] = min(box[0], x1), max(box[2], x2), y
        one["count"] += x2 - x1
        spot = y * width + (x1 + x2) // 2
        one["seen"][red[spot], green[spot], blue[spot]] += x2 - x1
    for one in found.values():
        one["colour"] = one.pop("seen").most_common(1)[0][0]
    base = max(found, key=lambda n: found[n]["count"])
    if found[base]["count"] < BACKGROUND * width * height:
        return None
    ground, big, small = found[base]["colour"], [], []
    rows = {}
    for number, run in enumerate(runs):
        rows.setdefault(run[0], []).append(number)
    for number, one in found.items():
        x1, y1, x2, y2 = one["box"]
        if number == base:
            continue
        size = max((x2 - x1) / width, (y2 - y1 + 1) / height)
        if size < THING:
            small.append(one)
            continue
        across, down = (x1 + x2) // 2, (y1 + y2) // 2
        middle = next(whose[n] for n in rows[down] if runs[n][1] <= across < runs[n][2])
        one["filled"] = one["count"] >= 0.6 * (x2 - x1) * (y2 - y1 + 1)
        one["middle"] = found[middle]["colour"] if middle != number else None
        if near(one["colour"], ground):
            continue  # the inside of an outline, told with the outline
        big.append(one)
    if len(big) > BUSY:
        return None
    return ground, sorted(big, key=lambda t: -(t["box"][2] - t["box"][0]) * (t["box"][3] - t["box"][1] + 1)), [t for t in small if not near(t["colour"], ground)]


def near(a, b):
    return max(abs(x - y) for x, y in zip(a, b)) <= 24


def thinned(width, height, *planes):
    """The picture on every 2nd, 3rd ... pixel, so that it has POINTS at most, and which."""
    step = next(n for n in range(1, STEP_MOST + 2) if width * height <= POINTS * n * n or n > STEP_MOST)
    if step == 1:
        return 1, width, height, planes
    kept = [b"".join(p[y * width:(y + 1) * width][::step] for y in range(0, height, step)) for p in planes]
    return step, (width + step - 1) // step, (height + step - 1) // step, kept


def rgb(colour):
    return "RGB(%d, %d, %d)" % colour


def told(thing, step=1):
    x1, y1, x2, y2 = (v * step for v in thing["box"])
    where = f"from ({x1}, {y1}) to ({x2}, {y2}): "
    if thing["filled"]:
        return f"{where}an area filled with {rgb(thing['colour'])}"
    if thing["middle"] is None:
        return f"{where}a line or open shape in {rgb(thing['colour'])}"
    return f"{where}only a line in {rgb(thing['colour'])}, not filled: its middle is {rgb(thing['middle'])}"


def facts(data):
    """The things in a picture's bytes, one line each, for a model that judges it; "" for a photo or what can't be read."""
    try:
        got = pixels(data)
        if not got:
            return ""
        step, width, height, planes = thinned(*got)
        found = things(width, height, *planes)
    except Exception:  # noqa: BLE001 - not measured: judged by eye alone, as before
        return ""
    if not found:
        return ""
    ground, big, small = found
    lines = [f"background {rgb(ground)}", *(told(t, step) for t in big[:MOST])]
    if len(big) > MOST:
        lines.append(f"and {len(big) - MOST} smaller things")
    if small:
        x1, y1, x2, y2 = (f(t["box"][n] for t in small) * step for n, f in enumerate((min, min, max, max)))
        lines.append(f"small marks (letters, dots) from ({x1}, {y1}) to ({x2}, {y2})")
    return "\n".join(f"- {line}" for line in lines)


def drawn(look, width):
    """What a dragged area shows now, in a few words; "" when it's nothing clear. look: an agent.window_sample() width pixels across. By how much there is of each
    colour, not by what touches: the dashed frame an app puts around a new shape cuts its line into pieces. A frame alone, or a thin stroke, is too little."""
    n = len(look) // 3
    if not n or not width or n % width:
        return ""
    points = list(zip(look[2 * n:], look[n:2 * n], look[:n]))
    ground = Counter(points[:width] + points[-width:] + points[::width] + points[width - 1::width]).most_common(1)[0][0]
    empty, height = [ground] * width, n // width
    rows = [y for y in range(height) if points[y * width:(y + 1) * width] != empty]
    columns = [x for x in range(width) if points[x::width] != [ground] * height]
    if len(rows) < 8 or len(columns) < 8:
        return ""
    top, bottom, left, right = rows[0], rows[-1] + 1, columns[0], columns[-1] + 1
    seen = Counter(points)
    colour = next((c for c, _ in seen.most_common(6) if not near(c, ground)), None)
    much = sum(count for c, count in seen.items() if colour and near(c, colour))
    if much < 0.8 * 2 * (right - left + bottom - top):
        return ""
    down, across = (bottom - top) // 5, (right - left) // 5
    middle = Counter(p for y in range(top + 2 * down, bottom - 2 * down) for p in points[y * width + left + 2 * across:y * width + right - 2 * across]).most_common(1)[0][0]
    if near(middle, colour):
        return f"an area filled with {rgb(colour)}" if much >= 0.5 * (right - left) * (bottom - top) else ""
    return f"only a line in {rgb(colour)}, not filled: its middle is {rgb(middle)}"
