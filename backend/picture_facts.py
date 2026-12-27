"""What a drawing is made of, measured from its pixels: which colours, where, and whether each thing is filled or only a line around something else.
A model that was shown a red outline called it "a filled red rectangle", twice. Nothing is said about a photo: too much is in it."""
import ctypes
import re
from collections import Counter
from functools import lru_cache

POINTS = 800_000  # looked at, at most: a bigger picture is measured on every 2nd pixel. With one in three a line 3 pixels wide fell apart: a green outline was "an area filled with green"
STEP_MOST = 2  # beyond that a thin line falls between the pixels
RUNS = 120_000  # stretches of one colour in its rows, at most: more has only a photo
BUSY = 60  # bigger things than this many: a photo or a screenshot
BACKGROUND = 0.3  # of the picture in one colour, at least
THING = 0.03  # of the picture's width or height, at least: smaller ones are marks (letters, dots)
MOST = 8  # things told, at most
SOLID, AREA = 0.75, 0.35  # filled: this much of each row between its ends, and of its box (a triangle has half, a line from corner to corner a tenth)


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


COARSE = [bytes((v >> 5) << 5 for v in range(256)), bytes((v >> 5) << 2 for v in range(256)), bytes((v >> 6) or v >> 5 for v in range(256))]  # blue, green and red in one byte
SAME = re.compile(rb"(.)\1*", re.S)


def things(width, height, blue, green, red):
    """(the background's colour, [thing], [small mark]): each {"box": (x1, y1, x2, y2), "colour": (r, g, b), "count", "filled", "share", "middle"}, biggest first;
    None when it isn't a drawing. A thing is every pixel of about one colour that touches. middle: the colour of what it goes all around, None for a line that
    goes around nothing; share: how much of what lies between its ends has its colour."""
    keys = 0
    for plane, part in zip((blue, green, red), COARSE):  # one number of all the pixels: 12 ms for 700,000 of them, where one by one took 75
        keys |= int.from_bytes(plane.translate(part), "big")
    keys = keys.to_bytes(width * height, "big")
    lines = [keys[y * width:(y + 1) * width] for y in range(height)]
    if 16 * sum(len(SAME.findall(line)) for line in lines[::16]) > RUNS:
        return None
    parent, runs, above = [], [], []

    def top(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n
    for y, line in enumerate(lines):
        now = []
        for same in SAME.finditer(line):
            number = len(runs)
            runs.append((y, same.start(), same.end(), same[1]))
            parent.append(number)
            now.append(number)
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
        if len(runs) > RUNS:
            return None
    found, whose = {}, []
    for number, (y, x1, x2, _) in enumerate(runs):
        whole = top(number)
        whose.append(whole)
        one = found.setdefault(whole, {"box": [x1, y, x2, y], "count": 0, "seen": Counter()})
        box = one["box"]
        box[0], box[2], box[3] = min(box[0], x1), max(box[2], x2), y
        one["count"] += x2 - x1
        ends = one.setdefault("rows", {}).setdefault(y, [x1, x2, x2 - x1])
        ends[0], ends[1] = min(ends[0], x1), max(ends[1], x2)
        spot = y * width + (x1 + x2) // 2
        one["seen"][red[spot], green[spot], blue[spot]] += x2 - x1
    for one in found.values():
        one["colour"] = one.pop("seen").most_common(1)[0][0]
    base = max(found, key=lambda n: found[n]["count"])
    if found[base]["count"] < BACKGROUND * width * height:
        return None
    # The background is what lies along the picture's edge: a rectangle's inside can be the bigger one.
    edge = {n for n, one in found.items() if one["box"][0] == 0 or one["box"][1] == 0 or one["box"][2] == width or one["box"][3] == height - 1}
    around = max(edge, key=lambda n: found[n]["count"])
    base = around if found[around]["count"] >= 0.1 * width * height else base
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
        one["share"] = one["count"] / sum(b - a for a, b, _ in one["rows"].values())
        one["wide"] = one["count"] >= AREA * (x2 - x1) * (y2 - y1 + 1)
        one["filled"] = one["wide"] and one["share"] >= SOLID
        one["wide"] = one["filled"] or one["wide"] and not only_line([first for _, _, first in one["rows"].values()], one["count"], x2 - x1, y2 - y1 + 1)
        one["middle"] = found[middle]["colour"] if middle != number and middle not in edge else None
        if near(one["colour"], ground):
            continue  # the inside of an outline, told with the outline
        big.append(one)
    if len(big) > BUSY:
        return None
    for one in big:  # a rectangle with a line across it has its own line in the middle, and still goes around something
        if not one["wide"] and one["middle"] is None:
            (x1, y1, x2, y2) = one["box"]
            holes = [found[n] for n in found if n not in edge and near(found[n]["colour"], ground) and found[n]["count"] >= 0.1 * (x2 - x1) * (y2 - y1)]
            one["middle"] = next((h["colour"] for h in holes if x1 < h["box"][0] and y1 < h["box"][1] and h["box"][2] < x2 and h["box"][3] < y2), None)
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
    return "%s RGB(%d, %d, %d)" % (called(colour), *colour)


HUES = (15, "red"), (42, "orange"), (66, "yellow"), (165, "green"), (202, "turquoise"), (250, "blue"), (312, "purple"), (345, "pink"), (361, "red")  # up to so many degrees


def called(colour):
    """A colour in a word or two: for "a blue ellipse" the one named "Blue-grey" was picked, and the blue one there is called "Indigo"."""
    most, least = max(colour), min(colour)
    if most < 50:
        return "black"
    full = (most - least) / most
    if full < 0.1:
        return "white" if most > 230 else "light grey" if most > 170 else "grey"
    red, green, blue = colour
    hue = 60 * (((green - blue) / (most - least)) % 6 if most == red else (blue - red) / (most - least) + 2 if most == green else (red - green) / (most - least) + 4)
    name = next(word for end, word in HUES if hue < end)
    if name == "orange" and (most < 200 or full < 0.5):
        return "brown" if most < 200 else "beige"
    return ("dark " if most < 150 else "" if full >= 0.5 else "pale " if most > 200 else "greyish ") + name


def every_name():
    """All the names that called() gives a colour."""
    return {called((red, green, blue)) for red in range(0, 256, 17) for green in range(0, 256, 17) for blue in range(0, 256, 17)}


def told(thing, step=1):
    x1, y1, x2, y2 = (v * step for v in thing["box"])
    where = f"from ({x1}, {y1}) to ({x2}, {y2}): "
    if thing["filled"]:
        return f"{where}an area filled with {rgb(thing['colour'])}"
    if thing["wide"]:
        return f"{where}{NOT_SOLID.format(rgb(thing['colour']), thing['share'])}"
    if thing["middle"] is None:
        return f"{where}{A_LINE.format(rgb(thing['colour']))}"
    return f"{where}only a line in {rgb(thing['colour'])}, not filled: its middle is {rgb(thing['middle'])}"


A_LINE = "a line in {}, not a closed shape"
NOT_SOLID = "a shape in {}, not solid: {:.0%} of it has that colour"


def only_line(firsts, count, wide, high):
    """True when there's no more of a colour than a line of one thickness all around has. firsts: how long it is at the start of each row. A small shape's line
    alone covers half of it, and isn't a filling that was left half done."""
    thick = sorted(firsts)[len(firsts) // 4]
    return count <= 1.2 * 2 * thick * (wide + high - 2 * thick)


@lru_cache(4)  # asked for twice by the last look at a drawing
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
        inks = []
        for colour in (t["colour"] for t in big[MOST:]):
            inks += [colour] * (not any(near(colour, ink) for ink in inks))
        lines.append(f"and {len(big) - MOST} smaller things, in {', '.join(map(rgb, inks))}")
    # The specks a repair had left in a rectangle were taken for the black text, which was gone.
    on = [any(b["box"][0] <= t["box"][0] and b["box"][1] <= t["box"][1] and t["box"][2] <= b["box"][2] and t["box"][3] <= b["box"][3] for b in big) for t in small]
    for inside in (False, True):
        marks = [t for t, its in zip(small, on) if its == inside]
        if marks:
            x1, y1, x2, y2 = (f(t["box"][n] for t in marks) * step for n, f in enumerate((min, min, max, max)))
            lines.append(f"small marks (letters, dots) in {rgb(ink(marks, ground))}, from ({x1}, {y1}) to ({x2}, {y2}){', on or in one of the things above' * inside}")
            lines[-1] += PALER
    return "\n".join(f"- {line}" for line in lines)


def ink(marks, ground):
    """The colour small marks were made with: the one furthest from the background, of a hundredth of them at least. A letter's soft edge has more shades than its
    middle: by what there was most of, black text was light grey, and by a twentieth of them still grey. It was written twice more, and undone with what came after it."""
    left = 0.01 * sum(mark["count"] for mark in marks)
    for mark in sorted(marks, key=lambda m: -max(abs(a - b) for a, b in zip(m["colour"], ground))):
        left -= mark["count"]
        if left <= 0:
            return mark["colour"]


def drawn(look, width, path=None, before=b""):
    """What a dragged area shows now, in a few words; "" when it's nothing clear. look: an agent.window_sample() width pixels across; before: the same one before the
    drag, so only what's new counts; path: where the mouse went, ((x, y), (x, y)) from 0 to 1 across and down the look. Only the colour there's most of is measured,
    by how much of it there is and not by what touches: an app puts a dashed frame, little squares and a handle to turn it by on a new shape, and they cut its line."""
    n = len(look) // 3
    if not n or not width or n % width:
        return ""
    points, height = list(zip(look[2 * n:], look[n:2 * n], look[:n])), n // width
    ground = Counter(points[:width] + points[-width:] + points[::width] + points[width - 1::width]).most_common(1)[0][0]
    new = points if len(before) != len(look) else [p if p != q else ground for p, q in zip(points, zip(before[2 * n:], before[n:2 * n], before[:n]))]
    seen = Counter(new).most_common(200)
    groups = sorted(((sum(count for c, count in seen if near(c, one)), one) for one, _ in seen[:9] if not near(one, ground)), reverse=True)
    colour = next((c for c, _ in seen if groups and near(c, groups[0][1])), ground)
    like = {c for c, _ in seen if groups and near(c, colour)}
    much = sum(count for c, count in seen if c in like)
    # On a small shape the black squares can be more than its own line: with two colours that could be it, none is named.
    sure = all(near(one, colour) or count < (0.1 if max(colour) - min(colour) <= 24 else 0.7) * much for count, one in groups)
    has = [[x for x, p in enumerate(new[y * width:(y + 1) * width]) if p in like] for y in range(height)]
    rows = [row for row in has if row]
    if len(rows) < 8:
        return ""
    top, bottom = next(y for y in range(height) if has[y]), next(y for y in range(height, 0, -1) if has[y - 1])
    left, right = min(row[0] for row in rows), max(row[-1] for row in rows) + 1
    wide, high = right - left, bottom - top
    if wide < 8 or high < 8 or much < 0.5 * (wide + high):
        return ""
    down, across = high // 5, wide // 5
    middle = Counter(p for y in range(top + 2 * down, bottom - 2 * down) for p in points[y * width + left + 2 * across:y * width + right - 2 * across]).most_common(1)[0][0]
    if much >= AREA * wide * high:
        share = much / sum(row[-1] + 1 - row[0] for row in rows)
        if share >= SOLID:
            return f"an area filled with {rgb(colour)}" if near(middle, colour) else ""
        if not only_line([next((n for n in range(1, len(row)) if row[n] != row[n - 1] + 1), len(row)) for row in rows], much, wide, high):
            return NOT_SOLID.format(rgb(colour), share)
    # Only what goes all around its middle can be filled: a line from corner to corner was called "not filled", and a tool to fill it with was looked for.
    met = missed = 0
    steps = max(wide, high) // 2 + 1
    for ray in range(RAYS):
        side, at = divmod(ray, RAYS // 4)
        at = 2 * (at + 0.5) / (RAYS // 4) - 1
        dx, dy = ((at, -1), (1, at), (-at, 1), (-1, -at))[side]
        hidden = False  # behind one of the little squares
        for step in range(steps + 1):
            far = (0.3 + 0.75 * step / steps) / 2
            x, y = round(left + wide / 2 + dx * far * wide), round(top + high / 2 + dy * far * high)
            if not (0 <= x < width - 1 and 0 <= y < height):
                continue
            spot = new[y * width + x]
            if spot in like or new[y * width + x + 1] in like:
                met += 1
                break
            hidden = hidden or not near(spot, ground)
        else:
            missed += not hidden
    if met >= RAYS // 4 and missed <= RAYS // 13:
        return "" if near(middle, colour) else f"only a line{f' in {rgb(colour)}' * sure}, not filled: its middle is {rgb(middle)}"
    if path:
        (x1, y1), (x2, y2) = path
        spots = [(round((x1 + (x2 - x1) * n / 40) * width), round((y1 + (y2 - y1) * n / 40) * height)) for n in range(4, 37)]
        on = sum(any(0 <= y + b < height and 0 <= x + a < width and new[(y + b) * width + x + a] in like for a in (-1, 0, 1) for b in (-1, 0, 1)) for x, y in spots)
        if on >= 0.9 * len(spots):
            return A_LINE.format(rgb(colour))
    return ""


ROOM = 16  # pixels on every side of a spot for square()


def square(look, width):
    """(how wide, how high) of the little square that has the middle of this look in it, as an app puts one on each end of a shape it still holds; None when there's none there. It's a
    small spot of one colour, about as wide as high, that ends on every side: a line goes on, and so does the empty canvas. look: an agent.window_sample() width pixels across."""
    n = len(look) // 3
    if not n or not width or n % width or n < 25:
        return None
    high = n // width
    middle = high // 2 * width + width // 2
    for start in (middle, *(middle + 2 * down * width + 2 * across for down in (-1, 1) for across in (-1, 1))):  # Paint draws it a pixel or two beside the end
        colour, seen, todo = (look[2 * n + start], look[n + start], look[start]), {start}, [start]
        while todo:
            spot = todo.pop()
            if spot < width or spot >= n - width or spot % width in (0, width - 1):
                break
            for beside in (spot - 1, spot + 1, spot - width, spot + width):
                if beside not in seen and near((look[2 * n + beside], look[n + beside], look[beside]), colour):
                    seen.add(beside)
                    todo.append(beside)
        else:
            wide, tall = (max(at) - min(at) + 1 for at in ([s % width for s in seen], [s // width for s in seen]))
            if min(wide, tall) >= 3 and abs(wide - tall) <= 2 and len(seen) >= 0.7 * wide * tall:
                return wide, tall
    return None


RAYS = 40  # directions looked in from the middle of what was drawn
PALER = " (thin letters are partly mixed with the background)"


def palette(look, width, boxes):
    """The one colour that each of a row of small things shows in its middle, None for one that has none (an icon, a word, the bar they stand on); [] when they
    aren't colours to pick from: fewer than three different ones. look: an agent.window_sample() width pixels across; boxes: where they are in it."""
    n = len(look) // 3
    if not n or not width or n % width:
        return []
    high, shown, corners = n // width, [], Counter()

    def at(x, y):
        spot = min(max(y, 0), high - 1) * width + min(max(x, 0), width - 1)
        return look[2 * n + spot], look[n + spot], look[spot]
    for x1, y1, x2, y2 in boxes:
        across, down = (x2 - x1) // 3, (y2 - y1) // 3
        seen = Counter(at(x, y) for y in range(y1 + down, y2 - down) for x in range(x1 + across, x2 - across))
        colour = seen.most_common(1)[0][0] if seen else None
        shown.append(colour if seen and sum(count for c, count in seen.items() if near(c, colour)) >= 0.95 * sum(seen.values()) else None)
        corners[at(x1, y1)] += 1
    ground, count = corners.most_common(1)[0] if corners else (None, 0)
    if 2 * count >= len(boxes):
        shown = [None if c and near(c, ground) else c for c in shown]
    different = []
    for colour in filter(None, shown):
        if not any(near(colour, other) for other in different):
            different.append(colour)
    return shown if len(different) >= 3 else []


def mostly(told, points):
    """True when at least half of these colours are the one that's told in "an area filled with red RGB(237, 28, 36)"."""
    said = re.search(r"RGB\((\d+), (\d+), (\d+)\)", told)
    return bool(said) and 2 * sum(near(tuple(map(int, said.groups())), point) for point in points) >= len(points)


def empty(look, width, box):
    """"nothing but white RGB(255, 255, 255)" when that place of a look has one colour, "" when it has more."""
    n, (left, top, right, bottom) = len(look) // 3, box
    seen = Counter()
    for y in range(top, bottom):
        at = y * width
        seen.update(zip(look[2 * n + at + left:2 * n + at + right], look[n + at + left:n + at + right], look[at + left:at + right]))
    colour, count = seen.most_common(1)[0] if seen else (None, 0)
    return f"nothing but {rgb(colour)}" if colour and count >= 0.995 * sum(seen.values()) else ""


def moved(before, after, width):
    """(left, top, right, bottom) around all that differs between two looks of the same place, in their own pixels; None when nothing does, or they can't be compared."""
    n = len(before) // 3
    if before == after or not width or len(after) != len(before) or n % width:
        return None
    rows, left, right = [], width, 0
    for y in range(n // width):
        for plane in range(3):
            at = plane * n + y * width
            a, b = before[at:at + width], after[at:at + width]
            if a != b:
                bits = int.from_bytes(a, "big") ^ int.from_bytes(b, "big")
                left, right = min(left, width - (bits.bit_length() + 7) // 8), max(right, width - ((bits & -bits).bit_length() - 1) // 8)
                rows.append(y)
    return left, rows[0], right, rows[-1] + 1
