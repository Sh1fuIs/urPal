"""Types into a text box that a page or a game draws by itself. Windows says there that the whole page has the keyboard, never that a box has the cursor, so nothing was typed. Real (Dec 28): a game drawn on a page asked for a
name at its end; "Clicked there, but no text box near that spot took the cursor" came after 3 s, and the score was saved under the name of whoever had played before. What tells that letters go there is what a person goes by: the
first one shows up. Until it does, nothing more is typed. No names and no kinds of app: a box to type in is known by its shape and by where its words stand."""
import difflib
import re
import time

import read_screen

SETTLE = .25  # seconds at most until a box that was clicked stands still
SHOWS = .35  # seconds at most until a letter is there
LANDS = .3  # seconds at most until the last one is
OFF = 24  # of 255: a pixel that changed by more than that changed
BESIDE, BELOW = 8, 2.5  # heights of its name that a box can be away from it: in its line, under it
KEEP_OF_IT = .72  # how much of what's read in the box has to be the text; of one with a figure in it, all of it
MOST_BACK = 120  # letters that are taken out again at most


def np():
    try:
        from squares import np as numbers
    except Exception:  # noqa: BLE001 - it can't be loaded on this PC
        return None
    return numbers


LOOKS_LIKE = (("rn", "m"), ("vv", "w"), ("cl", "d"), ("0", "o"), ("1", "l"), ("i", "l"))  # what's read for what: only two texts treated the same way are compared


def letters(text):
    return re.sub(r"[\W_]+", "", str(text or "").casefold())


def same(said, text):
    """Whether what's read in a box is the text, a letter misread here and there. Of a long one a box shows a part."""
    said, text = letters(said), letters(text)
    figures = re.search(r"\d", text)
    for one, other in LOOKS_LIKE:
        said, text = said.replace(one, other), text.replace(one, other)
    if not said or not text:
        return False
    return said == text or len(said) >= 6 and said in text or not figures and difflib.SequenceMatcher(None, said, text, autojunk=False).ratio() >= KEEP_OF_IT


def words_in(reading, rect):
    """The boxes of the words that were read inside a part of the screen, in its pixels."""
    left, top = reading.box[:2]
    found = [(left + x, top + y, left + x + wide, top + y + high) for line in reading.lines for word, (x, y, wide, high) in line if letters(word)]
    return [box for box in found if read_screen.within(*read_screen.middle(box), rect)]


def typed_in(reading, item, least=0):
    """Whether a shape looks like a box to type in: wide, and empty or with its words at one end of it. Those on a button are in its middle."""
    if item["kind"] != "button":
        return False
    left, top, right, bottom = item["rect"]
    wide, high, words = right - left, bottom - top, words_in(reading, item["rect"])
    if not words:
        return read_screen.wordless(item) and wide >= 3 * high and high >= max(least, 12)
    before, after, line = min(b[0] for b in words) - left, right - max(b[2] for b in words), max(b[3] - b[1] for b in words)
    return wide >= 2 * high and min(before, after) <= 2 * line and abs(before - after) > 2 * line


def box_of(reading, item, seen):
    """(the box to type in that a thing on the screen names, whether that's sure): the thing itself, or what's drawn beside its name in the same line, or right under it. (None, True) when nothing like a box is near it: the words may
    be all there is of it; (None, False) when a shape is there that could as well be a button."""
    if typed_in(reading, item):
        return item, True
    if item["kind"] == "button" or read_screen.wordless(item):
        return None, item["kind"] != "button"
    left, top, right, bottom = item["rect"]
    high, others, near = bottom - top, [i for i in seen if i is not item], []
    for other in others:
        a, b, c, d = other["rect"]
        if other["kind"] != "button" or d - b < .8 * high:
            continue
        gap = max(a - right, left - c)
        if b <= (top + bottom) / 2 <= d and 0 <= gap <= BESIDE * high:
            near.append((0, gap, other))
        elif 0 <= b - bottom <= BELOW * high and a - 2 * high <= left and left < c:
            near.append((1, b - bottom, other))
    if not near:
        return None, True
    row = min(n[0] for n in near)
    first = min((n for n in near if n[0] == row), key=lambda n: n[1])[2]
    if any(o["kind"] == "words" and read_screen.within(*read_screen.middle(o["rect"]), between(item["rect"], first["rect"])) for o in others):
        return None, True  # something else stands between them: it isn't this one's
    return (first, True) if typed_in(reading, first, .8 * high) else (None, False)


def one_line(reading, thing):
    """Whether a box holds one line: it's less than three times as high as its words. An empty one, by its shape."""
    left, top, right, bottom = thing["rect"]
    words = words_in(reading, thing["rect"])
    return bottom - top < 3 * max(b[3] - b[1] for b in words) if words else right - left >= 3 * (bottom - top)


def room(reading, box, thing, spot, area):
    """The part of the screen in which letters typed at a spot show up: the inside of the box, or, when only words or nothing at all is drawn there, the line they stand on, as far as the drawing goes."""
    if box or thing and thing["kind"] == "button":
        left, top, right, bottom = (box or thing)["rect"]
        rim = max(1, (bottom - top) // 12)
        return left + rim, top + rim, right - rim, bottom - rim
    x, y = spot
    left, top, right, bottom = thing["rect"] if thing else (x, y - 14, x, y + 14)
    high = max(12, bottom - top)
    return max(area[0], left - 2 * high), max(area[1], top - high // 2), min(area[2], right + 20 * high), min(area[3], bottom + high // 2)


def free_spot(reading, box):
    """Where to click in a box, 0-1000: behind its last word, so that the cursor comes to its end, or its middle when it's empty or full."""
    left, top, right, bottom = box["rect"]
    begins = max((b[2] for b in words_in(reading, box["rect"])), default=left)
    x = (begins + right) // 2 if left < begins < right - (bottom - top) else (left + right) // 2
    return min(1000, max(0, round((x - reading.box[0]) * 1000 / reading.box[2]))), box["y"]


def between(one, other):
    return min(one[2], other[2]), min(one[1], other[1]), max(one[0], other[0]), max(one[3], other[3])


def look(rect):
    left, top, right, bottom = (int(v) for v in rect)
    return np().frombuffer(read_screen.grab(left, top, right - left, bottom - top), np().uint8).reshape(bottom - top, right - left, 4)[:, :, :3].astype(np().int16)


def changed(one, other):
    """The columns in which two looks at a part of the screen aren't the same: a set."""
    return set(np().flatnonzero((np().abs(one - other).max(axis=2) > OFF).any(axis=0)).tolist())


def until_still(rect, most, sleep, clock):
    """The first look at a part of the screen that's the same as the one before it, a cursor that blinks aside; None when it never stands still."""
    before, over = look(rect), clock() + most
    while True:
        sleep(.03)
        now = look(rect)
        if len(changed(before, now)) <= read_screen.CARET:
            return now
        if clock() >= over:
            return None
        before = now


def says(rect):
    """What stands in a part of the screen now, read bigger: at twice and at three times its size."""
    left, top, right, bottom = (int(v) for v in rect)
    pixels, wide, high = read_screen.grab(left, top, right - left, bottom - top), right - left, bottom - top
    for by in (2, 3):
        lines = read_screen.READER.start(*read_screen.bigger(pixels, wide, high, by)).wait(read_screen.READ_MOST)
        yield " ".join(word for line in lines for word, _ in line)


def reads(rect, text):
    """What stands there: as the text says it when one of the two sizes is read that way."""
    seen = []
    for said in says(rect):
        if same(said, text):
            return said
        seen.append(said)
    return max(seen, key=lambda said: len(letters(said)), default="")


def type_in(rect, text, old, decide, send, press, log, sleep=time.sleep, clock=time.time):
    """Types text into the part of the screen that was just clicked, and gives (what became of it, what stands there now): "typed", "unread" (it's there, but the words can't be read), "nothing" (the first letter didn't show up:
    nothing more was typed), "moves" (what's there never stands still: nothing was typed), "lost" (another window came in front) or "held" (decide gave a result of its own, which comes with it).
    old: what the box held, "" for nothing. decide(): what to do with it: "replace", None (it stays) or a result. send(text): types letters, False when the window is no longer in front. press(key)."""
    before = until_still(rect, SETTLE, sleep, clock)
    if before is None:
        return "moves", ""
    first = len(text) - len(text.lstrip()) + 1
    if not send(text[:first]):
        return "lost", ""
    line, grown, over = rect[3] - rect[1], set(), clock() + SHOWS
    enough = max(read_screen.CARET + 1, min(line, 60) // 12)
    while len(grown) <= enough and clock() < over:
        sleep(.01)
        grown = changed(before, look(rect))
    if len(grown) <= enough:  # a narrow letter, or only the cursor that blinks: a second one shows which
        if not grown:
            return "nothing", ""
        if text[first:].strip():
            if not send(text[first:first + 1]):
                return "lost", ""
            first, wider, over = first + 1, grown, clock() + SHOWS
            while len(wider - grown) <= 1 and clock() < over:
                sleep(.01)
                wider = changed(before, look(rect))
            if len(wider - grown) <= 1:
                return "nothing", ""
    held = letters(old)
    choice = decide() if held else None
    if isinstance(choice, dict):  # their own words, and a question first: only what was grey in an empty box is gone by now
        if held in letters(reads(rect, old)):
            for _ in range(first):
                press("backspace")
            return "held", choice
        choice = "replace"
    if text[first:] and not send(text[first:]):
        return "lost", ""
    said = there(rect, text, sleep, clock)
    if choice == "replace" and not same(said, text) and left_of(held, said):
        log(f"what the box held is still there: '{said[:60]}'")
        for _ in range(2):
            press("end")
            for _ in range(min(MOST_BACK, len(said) + 3)):
                press("backspace")
            sleep(.05)
            said = reads(rect, "")
            if not letters(said):
                break
        if not send(text):
            return "lost", ""
        said = there(rect, text, sleep, clock)
    return ("typed" if same(said, text) or choice is None and held and letters(text) in letters(said) else "unread" if not letters(said) else "other"), said


def left_of(held, said):
    """Whether words that were in a box are still in it, with others beside them."""
    said = letters(said)
    return bool(held) and (held in said or sum(m.size for m in difflib.SequenceMatcher(None, held, said, autojunk=False).get_matching_blocks()) >= KEEP_OF_IT * len(held) and len(said) > len(held))


def there(rect, text, sleep, clock):
    """What stands in the box once the last letter is drawn."""
    over, said = clock() + LANDS, ""
    while True:
        until_still(rect, .1, sleep, clock)
        said = reads(rect, text) or said
        if same(said, text) or clock() >= over:
            return said
