"""Which one of several things beside each other is the chosen one: the tab, the day, the page or the row that's drawn unlike all the others, measured from the pixels.

Real (Dec 28): a board in a window that tells Windows nothing had the days Today, Yesterday and Tomorrow in a row, with yesterday's in blue. The words that were read off it named all three and not which one was chosen, a small model that
was shown the picture didn't look, and yesterday's orders were closed as today's. No word counts here, only how a thing is drawn next to those beside it, so it holds in every app and language."""
import re

from squares import np

LEAST, WORDS_MOST = 3, 4  # things beside each other, at the least: with two nobody can say which one is unlike the other; words in one, at the most
APART, BESIDE, UNDER = .9, 14, 5  # times a letter's height: a wider gap ends a thing, things in one row are no further from each other, and rows of a list
FILLED, INKED, FARTHER = 28, 70, 1.8  # of 255: how far its ground, or its letters, are from what most of them have; and how many times farther than the next one is (the mouse over another tab changes that one a little)
SHORT = 3  # times its height: what stands in a grid is as short as a day or an hour; longer things in rows and columns are a table, with colours that mean something else
MOST = 4  # told of one window, at the most
SAYS = "Drawn unlike the others beside it, as the one that's chosen now is: {one!r} (the others: {others})"


def pieces(read):
    """The words that were read, put together to things: [[(text, (left, top, right, bottom)), ...], ...], one list for each row, from left to right."""
    words = sorted(((word, (left, top, left + width, top + height)) for line in read for word, (left, top, width, height) in line if height > 4), key=lambda w: w[1][1] + w[1][3])
    rows = []
    for word, box in words:
        middle, high = (box[1] + box[3]) / 2, box[3] - box[1]
        row = next((r for r in reversed(rows[-6:]) if abs((r[0][1][1] + r[0][1][3]) / 2 - middle) <= .45 * max(high, r[0][1][3] - r[0][1][1])), None)
        if row is None:
            rows.append([(word, box)])
        else:
            row.append((word, box))
    found = []
    for row in rows:
        row, things = sorted(row, key=lambda w: w[1][0]), []
        for word, box in row:
            before = things[-1] if things else None
            if before and box[0] - before[1][2] <= APART * max(box[3] - box[1], before[1][3] - before[1][1]):
                text, (a, b, c, d) = before
                things[-1] = f"{text} {word}", (a, min(b, box[1]), max(c, box[2]), max(d, box[3]))
            else:
                things.append((word, box))
        found.append([(text, box) for text, box in things if re.search(r"\w", text)])
    return [row for row in found if row]


def beside(one, other):
    """Whether these are of one size and near each other in a row."""
    a, b = one[1], other[1]
    high, low = max(a[3] - a[1], b[3] - b[1]), min(a[3] - a[1], b[3] - b[1])
    return high <= 1.7 * low and b[0] - a[2] <= BESIDE * high


def lined_up(one, other):
    """Whether two rows stand in the same columns."""
    return len(one) == len(other) and sum(min(abs(a[1][0] - b[1][0]), abs(a[1][0] + a[1][2] - b[1][0] - b[1][2]) / 2) <= max(a[1][3] - a[1][1], 4) for a, b in zip(one, other)) >= .8 * len(one)


def groups(rows):
    """What belongs together: ([(things, whether only the ground counts), ...] for the parts of a row and the days of a calendar, [things, ...] for the lists)."""
    parts = []
    for row in rows:
        part = []
        for thing in row:
            if part and not beside(part[-1], thing):
                parts.append(part)
                part = []
            part.append(thing)
        parts.append(part)
    found, taken = [], set()
    for n, part in enumerate(parts):
        if n in taken or len(part) < LEAST:
            continue
        grid, last = [part], part
        for m in range(n + 1, len(parts)):
            other = parts[m]
            if m not in taken and len(other) >= LEAST and other[0][1][1] - last[0][1][3] <= UNDER * (last[0][1][3] - last[0][1][1]) and other[0][1][1] >= last[0][1][3] and lined_up(last, other):
                grid.append(other)
                taken.add(m)
                last = other
        things = [thing for row in grid for thing in row]
        if len(grid) == 1:
            found.append((things, False))
        elif all(box[2] - box[0] <= SHORT * (box[3] - box[1]) for _, box in things):
            found.append((things, True))
    lists = []
    for thing in (thing for part in parts for thing in part):
        a = thing[1]
        high = a[3] - a[1]
        own = next((one for one in reversed(lists) if abs(one[-1][1][0] - a[0]) <= .4 * high and .7 * high <= a[1] - one[-1][1][3] <= UNDER * high and high <= 1.5 * (one[-1][1][3] - one[-1][1][1]) and one[-1][1][3] - one[-1][1][1] <= 1.5 * high), None)
        if own:
            own.append(thing)
        else:
            lists.append([thing])
    return found, [one for one in lists if len(one) >= LEAST]


def one_table(one, other):
    """Whether two lists are columns of one table: nearly every thing of the shorter one has one beside it in the other."""
    short, long = sorted((one, other), key=len)
    middles = [box[1] + box[3] for _, box in long]
    return sum(any(abs(box[1] + box[3] - m) <= .8 * (box[3] - box[1]) for m in middles) for _, box in short) >= .8 * len(short)


def looks(picture, box):
    """(the ground it stands on, the line under it, its letters): the colours of one thing."""
    high, wide = picture.shape[:2]
    left, top, right, bottom = (int(v) for v in box)
    rim = max(2, round(.3 * (bottom - top)))
    a, b, c, d = max(0, left - rim), max(0, top - rim), min(wide, right + rim), min(high, bottom + rim)
    around = np.concatenate([picture[b:max(b + 1, top - 1), a:c].reshape(-1, 3), picture[min(d - 1, bottom + 1):d, a:c].reshape(-1, 3), picture[b:d, a:max(a + 1, left - 1)].reshape(-1, 3)])
    ground = np.median(around, axis=0)
    inside = picture[max(0, top):bottom, max(0, left):right].reshape(-1, 3)
    far = np.abs(inside - ground).max(axis=1)
    ink = np.median(inside[far >= max(1, np.sort(far)[-max(1, len(far) // 12)])], axis=0)
    below = picture[min(high - 1, bottom + 1):min(high, bottom + max(4, round(1.2 * (bottom - top)))), max(0, left):right]
    apart = np.abs(below - ground).max(axis=2) >= FILLED
    share = apart.mean(axis=1) if below.size else np.zeros(1)
    line = np.median(below[int(share.argmax())], axis=0) if share.max() >= .9 else ground
    return ground, line, ink


def unlike(colours, least):
    """The number of the one that's far from what most have, and how far; None when there's none or more than one."""
    apart = np.abs(colours - np.median(colours, axis=0)).max(axis=1)
    order = np.argsort(apart)
    return (int(order[-1]), float(apart[order[-1]])) if apart[order[-1]] >= max(least, FARTHER * apart[order[-2]]) else None


def chosen(read, shot):
    """[(what's drawn unlike the others, [the others]), ...] of a window: read is what the reader gives, shot (pixels, width, height)."""
    pixels, width, height = shot
    if not read or len(pixels) < 4 * width * height:
        return []
    picture = np.frombuffer(pixels, np.uint8, 4 * width * height).reshape(height, width, 4)[:, :, :3].astype(np.int16)
    def odd(things, least):
        """(the feature, the one, the others) when one of these is unlike all the others."""
        seen = [looks(picture, box) for _, box in things]
        for part, far in enumerate(least):
            one = unlike(np.array([look[part] for look in seen], np.float32), far)
            if one:
                return part, things[one[0]], [thing for n, thing in enumerate(things) if n != one[0]]
        return None
    together, lists = groups(pieces(read))
    found = [odd(things, (FILLED,) if ground_only else (FILLED, FILLED, INKED)) for things, ground_only in together if all(len(text.split()) <= WORDS_MOST for text, _ in things)]
    marked = [(one, odd(one, (FILLED,))) for one in lists]
    for one, is_odd in marked:
        if not is_odd or sum(len(text.split()) > 2 * WORDS_MOST for text, _ in one) > len(one) / 3:
            continue
        columns = [own for other, own in marked if other is not one and one_table(one, other)]
        _, (text, box), others = is_odd
        row = [own[1] for own in columns if own and abs(own[1][1][1] + own[1][1][3] - box[1] - box[3]) <= .8 * (box[3] - box[1])]
        if columns and 2 * len(row) < len(columns) or any(b[0] < box[0] for _, b in row):
            continue  # one cell in a colour of its own says something about that cell; a chosen row has it all along, and is told once
        found.append((0, (" ".join([text, *(t for t, _ in sorted(row, key=lambda r: r[1][0]))]), box), others))
    said, seen = [], set()
    for _, (text, box), others in sorted((f for f in found if f), key=lambda f: f[0]):
        if box not in seen:
            seen.add(box)
            said.append((text, [other for other, _ in others]))
    return said[:MOST]


def lines(found):
    """What chosen() found as lines of text."""
    return [SAYS.format(one=one, others=", ".join(others[:8]) + (", ..." if len(others) > 8 else "")) for one, others in found]
