"""A letter or a figure that stands by itself beside other words, and that Windows' own reader leaves out. Real (Dec 28, a game drawn on a page): of buttons that say "take  1", "take  2", "take  3" it read "take" three
times, so "take 1" was "more than one thing here", and the key that each of them names was taken for a guess. It's found by its ink: something as high as the words, in their line, that no word that was read covers.
Then it's read by itself. No names, no kinds of app and no language: any line of words, in any window."""
import re

BESIDE, WIDEST = 3.4, 2.2  # heights of the words: how far beside them something is looked for; how wide it is at most (a letter, or a number of two or three figures)
LOW, HIGH = .45, 1.35  # heights of the words: how high it is
CLEAR = .3  # heights of the words: so much is empty after it, and between it and the words at least half of that
SOLID = .36  # of its height: a square of ink so big in it is a dot, a box or an arrow, and no letter: a stroke isn't so thick
CLOSE = .3  # heights of the words: how far from them it's put for the look at both. As far off as it stands it's left out again, and by itself one letter is never read
FEW = 5  # words in a line at most: what stands after more is a sentence's, and those are read
TALL = 54  # pixels: a picture lower than that is made so much bigger. Of one 30 high the reader said nothing at all, of the same one 45 high every word
MOST = 12  # read again in one reading at most, 3 to 4 ms each
SEEN = {}  # what small pictures said when they were read by themselves: {(how wide, their pixels): text}


def np():
    try:
        from squares import np as numbers
    except Exception:  # noqa: BLE001 - it can't be loaded on this PC
        return None
    return numbers


def runs(there):
    """[(from, to)] of each stretch of columns with something in it."""
    found, start = [], None
    for n, one in enumerate(list(there) + [False]):
        if one and start is None:
            start = n
        elif not one and start is not None:
            found.append((start, n))
            start = None
    return found


def solid(ink, side):
    """Whether there's a square of ink so big in it."""
    if min(ink.shape) < side:
        return False
    sums = np().pad(ink.astype("int32").cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    return bool((sums[side:, side:] - sums[:-side, side:] - sums[side:, :-side] + sums[:-side, :-side] == side * side).any())


def ink_beside(picture, line, side, others):
    """The box of what stands alone beside the words of a line, in the picture's pixels: None when there's nothing, or something that is no letter. side: 1 after the last word, -1 before the first."""
    numbers = np()
    left, top, wide, high = (line[-1] if side > 0 else line[0])[1]
    rows, columns = picture.shape[:2]
    a, b, reach = max(0, int(top - .2 * high)), min(rows, int(top + 1.2 * high) + 1), int(BESIDE * high)
    c, d = (int(left + wide) + 1, min(columns, int(left + wide) + reach)) if side > 0 else (max(0, int(left) - reach), int(left) - 1)
    for x, y, w, h in others:
        if y < b and y + h > a:
            c, d = (c, min(d, int(x))) if side > 0 and x >= left + wide else (max(c, int(x + w) + 1), d) if side < 0 and x + w <= left else (c, d)
    if high < 7 or d - c < .3 * high:
        return None
    part = picture[a:b, c:d, :3].astype("int16")
    ground = part[:, 1:max(3, int(.15 * high))] if side > 0 else part[:, -max(3, int(.15 * high)):-1]
    if not ground.size:
        return None
    level = numbers.median(ground.reshape(-1, 3), 0)
    if abs(ground - level).max(2).mean() > 12:
        return None  # what they stand on isn't of one colour: words over a picture
    ink = abs(part - level).max(2) > 60
    lasting = ink.mean(0) > .9  # the edge of the button
    if side < 0:
        ink, lasting = ink[:, ::-1], lasting[::-1]
    end = next((n for n, one in enumerate(lasting) if one and n + 1 < len(lasting) and (n < .1 * high or not ink[:, :n].any() or not ink[:, n - 1].any())), ink.shape[1])
    edge = end < ink.shape[1]
    ink = ink[:, :end]
    stretches = runs(ink.any(0))
    if not stretches or stretches[0][0] < .5 * CLEAR * high:
        return None
    from_, to = stretches[0]
    for one in stretches[1:]:
        if one[0] - to > CLEAR * high:
            break
        to = one[1]
    after = next((one[0] for one in stretches if one[0] > to), None)
    if to - from_ > WIDEST * high or after is not None and after - to < CLEAR * high or after is None and not edge and ink.shape[1] - to < CLEAR * high:
        return None
    lines = ink[:, from_:to].any(1).nonzero()[0]
    up, low = int(lines[0]), int(lines[-1]) + 1
    if not LOW * high <= low - up <= HIGH * high or up == 0 or low == ink.shape[0]:
        return None
    if solid(ink[up:low, from_:to], max(3, round(SOLID * (low - up)))):
        return None
    if side > 0:
        return c + from_, a + up, to - from_, low - up
    return d - to, a + up, to - from_, low - up


def beside_words(lines, picture):
    """[(number of the line, 1 or -1, box)] of all that stands alone beside a line's words."""
    words, found = [box for line in lines for _, box in line], []
    for n, line in enumerate(lines):
        if 0 < len(line) <= FEW and any(re.search(r"\w", word) for word, _ in line):
            found += [(n, side, box) for side in (1, -1) for box in [ink_beside(picture, line, side, words)] if box]
    return found[:MOST]


def closer(picture, line, side, box):
    """The last word of a line and what stands after it, close together and at least twice as big: (pixels, wide, high)."""
    numbers = np()
    left, top, wide, high = map(int, (line[-1] if side > 0 else line[0])[1])
    x, y, w, h = box
    a, b = max(0, min(top, y) - high // 3), min(len(picture), max(top + high, y + h) + high // 3)
    word, one = picture[a:b, max(0, left - 3):left + wide + 2], picture[a:b, x - 1:x + w + 1]
    empty = picture[a:b, x - 3:x - 2] if side > 0 else picture[a:b, x + w + 2:x + w + 3]
    space, rim = empty.repeat(max(2, int(CLOSE * high)), 1), empty.repeat(max(3, high // 2), 1)
    times = max(2, -(-TALL // (b - a)))
    both = numbers.concatenate([rim, *((word, space, one) if side > 0 else (one, space, word)), rim], 1).repeat(times, 0).repeat(times, 1)
    return both.tobytes(), both.shape[1], both.shape[0]


def filled(lines, pixels, wide, high, read):
    """The lines, with what the reader left out in its place. read(pixels, wide, high): what a small picture says, None when it didn't get to it in time."""
    numbers = np()
    if numbers is None or not lines:
        return lines
    picture = numbers.frombuffer(pixels, "uint8").reshape(high, wide, 4)
    new = [list(line) for line in lines]
    for n, side, box in beside_words(lines, picture):
        both = closer(picture, lines[n], side, box)
        if len(SEEN) > 200:
            SEEN.clear()
        says = SEEN[both[:2]] if both[:2] in SEEN else read(*both)
        if says is None:
            break  # the reader is busy: with the next reading
        SEEN[both[:2]] = says
        words, beside = says.split(), (lines[n][-1] if side > 0 else lines[n][0])[0]
        it, rest = (words[-1], words[:-1]) if side > 0 and words else (words[0], words[1:]) if words else ("", [])
        if re.fullmatch(r"[^\W_]{1,3}", it) and "".join(rest).casefold() == beside.casefold():
            new[n].insert(len(new[n]) if side > 0 else 0, (it, box))
    return new
