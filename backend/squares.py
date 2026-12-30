"""A drawn board (a maze, a chess board, a field of tiles, a crossword) told in letters: which squares look the same, compared pixel by pixel.

A model that looks at a picture names what's in a square well and counts squares badly. Real, a maze of 13 by 9: it saw the walls, the key and the ghosts, put half of them one square off, and the way it worked out went
into a wall at the second step. Counting is what a computer is good at: the size and the place of the squares come from where the edges in the picture repeat, and squares that look the same get the same letter. What a
letter is, the model tells from the picture. And a board that's looked at after every key shows how everything on it moves."""
import string
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().with_name("lib")))  # the app's numpy is in there, and its Python looks nowhere but here. Real: every request was gone through without its plan, "No module named 'numpy'"
import numpy as np  # noqa: E402

ACROSS = 1100  # pixels: a wider picture is halved first
SMALL, LEAST, SQUARES = 11, 5, 36  # pixels a square has at the least; squares in a row and in a column, and all together, at the least
EDGE = 14  # how much a pixel has to differ from the one beside it, of 255
REPEATS = 1.7  # times as many edges where the squares meet as elsewhere, at the least
SIZES = 6  # sizes that are tried out
SHARE = .7  # a size counts as good as the best from this share on: the smallest of those is the size of one square, the others are two or three of them
LOOK_COSTS, LEFT_OUT = .05, 3  # bits for each pixel of a look: what telling one more look costs against telling which look a square has; and how many times that a pixel costs that no square covers though something is drawn there
SPOT, SPOTS_LEAST, SPOTS_MOST = 6, 5, 12  # a square is compared in spots of about so many pixels, that many in a row at the least and at the most
SIDE = .05  # of a square on each side that isn't compared: a line around it, a neighbour's edge
LOOKS_MOST, SINGLES_MOST, ALIKE = .5, .3, 4  # a board has fewer looks than this share of its squares, fewer squares like no other than that share, and at least two that so many of them have: a shop's page or a form is laid out in squares too, and every one is another thing
TURNS = .06  # of the places where four squares that aren't the only ones of their look meet, at the least, are a corner: not a line that goes on straight
NEW_VIEW, SMALL_CHANGE = .3, .15  # of the squares changed at once, where a key changed fewer than this share before: another part of the board came into view, or it's another board
SAME, SHIFTS = 11, 1.7  # how much a spot can differ and still be the same (a sheet of glass over it, a rounded colour), and how many pixels an edge can lie elsewhere
HALVES = .4  # half a square is one only when it's told in so much less: a chess board's squares can be cut in four as well
PART, CELL, OTHER, TAKES = .12, 8, 10, .15  # a board that takes this share of a window's picture is all of it; pixels: a window is looked at in spots of that size to find what stands out in it; how much one has to differ from what's behind; a board takes this share of its width or height
FRAME, FRAMED = .85, .35  # of each side of a frame that's of its one look, at the least (there's a door in it), and of that look's squares that are in it; and how much of what was found it closes in, at the least
FILM = 60  # keys whose changes are kept
REPEATED = string.ascii_uppercase  # squares that look like others, the most frequent first
SINGLE = string.ascii_lowercase + string.digits  # the ones there's only one of
ANY = "?"  # more looks than there are letters


def fits(wide, size, phases):
    """How many edges there are where squares of this size meet, for each place the first one can begin."""
    at = np.rint(np.asarray(phases)[:, None] + size * np.arange(int(len(wide) / size))[None, :]).astype(int)
    inside = at < len(wide)
    return np.where(inside, wide[np.minimum(at, len(wide) - 1)], 0.0).sum(1) / np.maximum(1, inside.sum(1))


def widened(profile):
    return np.maximum(profile, np.maximum(np.roll(profile, 1), np.roll(profile, -1)))


class Board:
    """The squares of one window's picture. left, top: where the first one begins in the picture, in its pixels; size: of one square, in pixels too (not always a whole number); step: only every so many pixels of
    the window's picture are in it."""
    def __init__(self, left, top, size, across, down, step=1):
        self.left, self.top, self.size, self.across, self.down, self.step = left, top, size, across, down, step
        self.by = max(SPOTS_LEAST, min(SPOTS_MOST, round(size / SPOT)))  # spots in a row
        self.telling, self.seen = 0.0, 0  # how much there is to say of each of its pixels, and how many looks there are, from costs()
        self.looks, self.names = [], []  # every look there was, and the letter it's told by
        self.part = (0, down, 0, across)  # the rows and columns that are the board, from and up to
        self.now, self.film = None, []  # the look of every square of that part; [(the key, [(row, column, letter before, letter after), ...], share of the squares), ...]

    def spots(self, total, at=(0, 0), part=None):
        """What each square looks like: (squares, spots * 3) numbers, the mean colour of each spot. total: from summed(), of the picture from `at` on. A few ms."""
        by = self.by
        r0, r1, c0, c1 = part or (0, self.down, 0, self.across)
        high, wide = total.shape[0] - 1, total.shape[1] - 1
        inner = self.size * (1 - 2 * SIDE) / by
        x = (self.left - at[0] + self.size * np.arange(c0, c1)[:, None] + self.size * SIDE + inner * np.arange(by + 1)[None, :]).ravel()
        y = (self.top - at[1] + self.size * np.arange(r0, r1)[:, None] + self.size * SIDE + inner * np.arange(by + 1)[None, :]).ravel()
        if x[0] < 0 or y[0] < 0 or x[-1] > wide or y[-1] > high:
            return None

        def between(sums, at, axis):  # also where an edge falls inside a pixel: rounded, every square was cut a little differently
            low = np.minimum(at.astype(int), sums.shape[axis] - 2)
            share = (at - low).astype(np.float32).reshape((-1, 1, 1) if axis == 0 else (1, -1, 1))
            return np.take(sums, low, axis) * (1 - share) + np.take(sums, low + 1, axis) * share
        sums = between(between(total, y, 0), x, 1).reshape(r1 - r0, by + 1, c1 - c0, by + 1, 3)
        mean = np.diff(np.diff(sums, axis=1), axis=3) / inner ** 2
        return mean.transpose(0, 2, 1, 3, 4).reshape((r1 - r0) * (c1 - c0), -1)

    def allowed(self, squares):
        """How much each spot of these squares can differ and still be the same thing: an enlarged drawing has the same edge a pixel further in one square than in another. Where there's no edge: next to nothing."""
        by = self.by
        spots = np.pad(squares.reshape(-1, by, by, 3), ((0, 0), (1, 1), (1, 1), (0, 0)), mode="edge")
        most, least = spots, spots
        for axis in (1, 2):  # the highest and the lowest among the nine around each
            cut = [np.take(most, range(n, n + by), axis) for n in range(3)], [np.take(least, range(n, n + by), axis) for n in range(3)]
            most, least = np.maximum(np.maximum(cut[0][0], cut[0][1]), cut[0][2]), np.minimum(np.minimum(cut[1][0], cut[1][1]), cut[1][2])
        return (SAME + SHIFTS * (most - least) / max(1.0, self.size * (1 - 2 * SIDE) / by)).reshape(len(squares), -1)

    def kinds(self, spots, across=0):
        """The number of each square's look; a look that wasn't there before gets a new one."""
        known = len(self.looks)
        alike, first, which = np.unique((spots / 6).astype(np.uint8), axis=0, return_index=True, return_inverse=True)  # the very same ones are compared once
        ones = spots[first].astype(np.float32)
        looks, allowed, allowed_ones = np.zeros((known + len(first), spots.shape[1]), np.float32), np.zeros((known + len(first), spots.shape[1]), np.float32), self.allowed(ones)
        if known:
            looks[:known], allowed[:known] = self.looks, self.allowed(self.looks)
        numbers = np.zeros(len(first), int)
        for n in np.argsort(first):
            worst = (np.abs(looks[:known] - ones[n]) - np.maximum(allowed[:known], allowed_ones[n])).max(1) if known else [1.0]
            m = int(np.argmin(worst))
            if worst[m] >= 0:
                m, known = known, known + 1
                looks[m], allowed[m] = ones[n], allowed_ones[n]
            numbers[n] = m
        self.looks = looks[:known].copy()
        return numbers[which.ravel()].reshape(-1, across or self.across)

    def costs(self, total, busy=None):
        """How much there would be to say to tell the picture by its squares: every look once, and which one each square has. The least for squares of the right size, in the right place: cut in the wrong place, or two
        squares taken for one, nearly every one looks different; half squares are four times as many."""
        spots = self.spots(total)
        if spots is None:
            return 1e9
        self.looks = []
        looks, pixels = int(self.kinds(spots).max()) + 1, (self.size * self.step) ** 2
        self.looks = []
        self.seen = looks
        bits = looks * pixels * LOOK_COSTS + len(spots) * np.log2(looks + 1)
        self.telling = bits / (len(spots) * pixels)
        if busy is None:
            return bits
        r0, r1, c0, c1 = (int(round(v / CELL)) for v in (self.top, self.top + self.size * self.down, self.left, self.left + self.size * self.across))
        inside = busy[r1, c1] - busy[r0, c1] - busy[r1, c0] + busy[r0, c0]
        # what's left out isn't told: cut half a square further down, a chess board has a row of pieces less, and that alone made it cheaper
        return bits + float(busy[-1, -1] - inside) * (CELL * self.step) ** 2 * LOOK_COSTS * LEFT_OUT

    def crop(self, kinds):
        """The part of the squares that is the board, the likeliest first: what stands around it (a menu, points, a margin) is of one look only, or like nothing else."""
        counts = np.bincount(kinds.ravel())
        edge = np.bincount(np.concatenate([kinds[0], kinds[-1], kinds[:, 0], kinds[:, -1]]))
        behind = int(edge.argmax())
        plain = float(np.ptp(self.looks[behind].reshape(-1, 3), axis=0).max()) < 8 and edge[behind] > edge.sum() / 2
        for behind_costs in (.3, 3):  # the second time round when what's behind the board is hardly in it: it ends there then
            worth = np.where(counts[kinds] >= 2, 1.0, -.35)
            if plain:
                worth[kinds == behind] = -behind_costs
            found = richest(worth) or found if behind_costs > 1 else richest(worth)
            if not found or not plain or (kinds[found[0]:found[1], found[2]:found[3]] == behind).mean() > .12:
                break
        if not plain:  # nothing is around it: all of it is the board, with rows of pieces on its edge that are like no others
            return [(0, self.down, 0, self.across), found]
        if not found:
            return []
        filled = kinds != behind  # and every row and column beside it that's filled too
        top, bottom, left, right = found
        while top > 0 and filled[top - 1, left:right].mean() >= .7:
            top -= 1
        while bottom < self.down and filled[bottom, left:right].mean() >= .7:
            bottom += 1
        while left > 0 and filled[top:bottom, left - 1].mean() >= .7:
            left -= 1
        while right < self.across and filled[top:bottom, right].mean() >= .7:
            right += 1
        return [(top, bottom, left, right)]

    def framed(self, kinds, part):
        """The part of a board that a frame of squares of one look closes in (its walls, a border): what's outside of it is laid out in the same squares and isn't the board (a menu, points, a title). None without such a
        frame. Real: 13 by 11 squares were told, two rows of them a menu and a counter with 15 looks of their own; asked what all of them are, a model took those for things on the board, and no way was found through it."""
        r0, r1, c0, c1 = part
        inside, best = kinds[r0:r1, c0:c1], None
        for look in np.unique(inside):
            mine = inside == look
            if mine.sum() < 4 * LEAST - 4:
                continue
            rows, columns = np.pad(mine.cumsum(1), ((0, 0), (1, 0))), np.pad(mine.cumsum(0), ((1, 0), (0, 0)))
            wide = np.arange(mine.shape[1] + 1)
            for top in np.flatnonzero(mine.sum(1) >= LEAST - 1):
                for bottom in np.flatnonzero(mine.sum(1) >= LEAST - 1):
                    if bottom - top + 1 < LEAST:
                        continue
                    high = bottom - top + 1
                    sides = np.flatnonzero((columns[bottom + 1] - columns[top]) >= FRAME * high)  # columns that go down there in that look
                    for left in sides:  # the widest one: from the first such column to the last whose top and bottom hold
                        if best and high * (sides[-1] + 1 - left) <= best[0]:
                            break
                        for right in sides[::-1]:
                            across = wide[right + 1] - wide[left]
                            if across < LEAST or best and high * across <= best[0]:
                                break
                            if min(rows[top, right + 1] - rows[top, left], rows[bottom, right + 1] - rows[bottom, left]) >= FRAME * across:
                                if mine[top:bottom + 1, left:right + 1].sum() >= FRAME * mine.sum() and self.is_one(inside[top:bottom + 1, left:right + 1]):
                                    best = high * across, (int(r0 + top), int(r0 + bottom + 1), int(c0 + left), int(c0 + right + 1))
                                    break
        return best[1] if best and best[0] >= FRAMED * inside.size else None

    def settle(self, total):
        """Looks at the whole picture and keeps the part of it that's the board. False when none of it is one."""
        spots = self.spots(total)
        if spots is None:
            return False
        self.kinds(spots)
        kinds = self.kinds(spots)  # once more, now that every look is known: each square gets the one it's closest to
        part = next((one for one in self.crop(kinds) if one and self.is_one(kinds[one[0]:one[1], one[2]:one[3]])), None)
        if not part:
            return False
        part = self.framed(kinds, part) or part
        self.part, self.now = part, kinds[part[0]:part[1], part[2]:part[3]]
        counts = np.bincount(self.now.ravel(), minlength=len(self.looks))
        order, self.names = [int(n) for n in np.argsort(-counts, kind="stable") if counts[n]], []
        self.looks, self.now = self.looks[order], np.argsort([*order, *(n for n in range(len(counts)) if not counts[n])])[self.now]
        self.named([int(counts[n]) for n in order])
        return True

    @staticmethod
    def is_one(now):
        """Whether these squares are a board: many enough, with looks that come again, and not only in stripes (a page with a head and a few things on it; a table)."""
        if min(now.shape) < LEAST or now.size < SQUARES:
            return False
        counts = np.bincount(now.ravel())
        if (counts > 0).sum() > LOOKS_MOST * now.size or (counts == 1).sum() > SINGLES_MOST * now.size or (counts >= ALIKE).sum() < 2 or (counts > 1).sum() > len(REPEATED):
            return False
        many, a, b, c, d = counts[now] > 1, now[:-1, :-1], now[:-1, 1:], now[1:, :-1], now[1:, 1:]
        turns = many[:-1, :-1] & many[:-1, 1:] & many[1:, :-1] & many[1:, 1:] & ((a != b) | (c != d)) & ((a != c) | (b != d))
        return turns.sum() >= max(ALIKE, TURNS * now.size)

    def named(self, counts):
        """A letter for every look that has none yet: a capital one for those that several squares have."""
        for count in counts:
            left = [sign for sign in (REPEATED if count > 1 else SINGLE) if sign not in self.names]
            self.names.append(left[0] if left else ANY)

    def look(self, pixels, width, height, at=(0, 0)):
        """The look of every square of the board in a later picture, whose first pixel is at `at` in the window's; None when hardly any of the board is in it. 3 to 8 ms."""
        if not self.inside(width, height, at):
            return None
        r0, r1, c0, c1 = self.part
        left, right = (int((self.left + self.size * c) * self.step) - at[0] for c in (c0, c1))
        top, bottom = (int((self.top + self.size * r) * self.step) - at[1] for r in (r0, r1))
        if left < 0 or top < 0 or right > width or bottom > height:
            return None
        picture = np.frombuffer(pixels, np.uint8).reshape(height, width, 4)[top:bottom + 2 * self.step, left:right + 2 * self.step, :3][::self.step, ::self.step]
        spots = self.spots(summed(picture), ((left + at[0]) / self.step, (top + at[1]) / self.step), self.part)
        if spots is None:
            return None
        kinds = self.kinds(spots, c1 - c0)
        counts = np.bincount(kinds.ravel(), minlength=len(self.looks))
        self.named([int(n) for n in counts[len(self.names):]])
        return kinds

    def inside(self, width, height, at):
        """Leaves out the rows and columns that aren't in a picture of this size which begins at `at`: what's around a drawing (its page, a menu) can go on in squares of the same size. False when that's most of it."""
        def whole(first, begins, count, from_, long):
            spots = [int((begins + self.size * n) * self.step) - from_ for n in range(first, first + count + 1)]
            return [first + n for n in range(count) if spots[n] >= 0 and spots[n + 1] <= long]
        r0, r1, c0, c1 = self.part
        rows, columns = whole(r0, self.top, r1 - r0, at[1], height), whole(c0, self.left, c1 - c0, at[0], width)
        if len(rows) < LEAST or len(columns) < LEAST or 2 * len(rows) * len(columns) < (r1 - r0) * (c1 - c0):
            return False
        if (len(rows), len(columns)) != (r1 - r0, c1 - c0):
            down, across = rows[0] - r0, columns[0] - c0
            self.part, self.now = (rows[0], rows[-1] + 1, columns[0], columns[-1] + 1), self.now[down:down + len(rows), across:across + len(columns)]
            self.film = [(key, [(r - down, c - across, *names) for r, c, *names in changed if 0 <= r - down < len(rows) and 0 <= c - across < len(columns)], share) for key, changed, share in self.film]
        return True

    def moved(self, key, pixels, width, height, at=(0, 0)):
        """After a key: what changed on the board is kept for the film (key "": something else was done in between). True when so much of it did, after keys that changed little, that it's another part of it, or another
        board."""
        kinds = self.look(pixels, width, height, at)
        if kinds is None:
            return False
        if not key and (kinds == self.now).all():
            return False
        changed = [(int(r), int(c), self.names[self.now[r, c]], self.names[kinds[r, c]]) for r, c in np.argwhere(kinds != self.now)]
        share, before = len(changed) / kinds.size, [one[2] for one in self.film[-6:]]
        self.now = kinds
        self.film = [*self.film, (key or "(something else)", changed, share)][-FILM:]
        return share >= NEW_VIEW and bool(before) and max(before) < SMALL_CHANGE

    def another(self, pixels, width, height, at=(0, 0)):
        """Whether a later picture doesn't show this board any more: it isn't in it, or too many of its squares look like nothing there was before."""
        known, kinds = len(self.looks), self.look(pixels, width, height, at)
        if kinds is None or (kinds >= known).mean() > SMALL_CHANGE or (kinds != self.now).mean() >= NEW_VIEW:
            return True
        self.now = kinds
        return False

    def rows(self):
        return ["".join(self.names[n] for n in row) for row in self.now]

    def told(self, inside):
        """The board in words, for whoever sees the picture. inside: (left, top, width, height) of the part of the window's picture that they see."""
        rows = self.rows()
        size = self.size * self.step
        x, y = self.left * self.step + size * (self.part[2] + .5) - inside[0], self.top * self.step + size * (self.part[0] + .5) - inside[1]
        text = TOLD.format(across=len(rows[0]), down=len(rows), any=ANY, x=round(1000 * x / inside[2]), y=round(1000 * y / inside[3]), wide=f"{1000 * size / inside[2]:.1f}", high=f"{1000 * size / inside[3]:.1f}",
                           rows="\n".join(f"row {n}: {row}" for n, row in enumerate(rows, 1)))
        film = [f"{key}: " + (", ".join(f"{r + 1},{c + 1} {a}>{b}" for r, c, a, b in changed) if share < NEW_VIEW else "nearly everything, another part of it is shown since") for key, changed, share in self.film]
        return text + (FILMED.format(film="\n".join(film)) if film else "")


TOLD = ("Something in this window is laid out in squares: {across} across, {down} down, counted and compared pixel by pixel, so go by these rows for how many there are and where each one is. Squares with the same letter look the "
        "same ({any}: too many different ones). What each letter is (a wall, a floor, a figure, a digit) you see in the picture. The middle of row 1, column 1 is at x {x}, y {y} of the picture, 0 to 1000; each column is {wide} "
        "further across, each row {high} further down.\n{rows}")
FILMED = "\nWhat changed on it after each key that was pressed since, as row,column before>after (from this comes how things on it move by themselves):\n{film}"


def richest(worth):
    """The rectangle whose sum is the highest: (top, bottom, left, right); None when nothing is worth anything."""
    best, found = 0, None
    for top in range(len(worth)):
        sums = np.zeros(worth.shape[1])
        for bottom in range(top, len(worth)):
            sums += worth[bottom]
            here = begin = 0
            for x, value in enumerate(sums.tolist()):
                if here <= 0:
                    here, begin = 0, x
                here += value
                if here > best:
                    best, found = here, (top, bottom + 1, begin, x + 1)
    return found


def refined(sides, size):
    """The size to a hundredth of a pixel or so: a small mistake adds up over forty squares."""
    tried = np.arange(size - .5, size + .52, max(.02, size / max(map(len, sides)) / 2))
    fit = np.array([sum(float(fits(side, one, np.arange(0, one, 1.0)).max()) for side in sides) for one in tried])
    return float(tried[fit >= fit.max() * .985].mean())


def places(sides, size, most):
    """Where the first square can begin, across and down, the likeliest first: (size, left, top)."""
    firsts = []
    for side in sides:
        phases = np.arange(0, size, .5)
        fit, chosen = fits(side, size, phases), []
        for n in np.argsort(-fit):
            if all(min(abs(phases[n] - p), size - abs(phases[n] - p)) > 2.5 for p in chosen):
                chosen.append(float(phases[n]))
            if len(chosen) == most:
                break
        firsts.append(chosen)
    return [(size, x, y) for x in firsts[0] for y in firsts[1]]


def summed(picture):
    """For the mean of any part of a picture at once: the sum of everything above and to the left of each pixel."""
    total = np.zeros((picture.shape[0] + 1, picture.shape[1] + 1, 3), np.float64)
    picture.astype(np.float64).cumsum(0, out=total[1:, 1:])
    total.cumsum(1, out=total)
    return total


def drawn(picture):
    """How many spots with something in them there are above and to the left of each spot of CELL pixels."""
    high, wide = -(-picture.shape[0] // CELL), -(-picture.shape[1] // CELL)
    spots = np.pad(picture[::2, ::2], ((0, high * CELL // 2 - len(picture[::2])), (0, wide * CELL // 2 - len(picture[0, ::2])), (0, 0)), mode="edge").reshape(high, CELL // 2, wide, CELL // 2, 3)
    busy = np.zeros((high + 2, wide + 2), np.int32)
    busy[1:-1, 1:-1] = (spots.max((1, 3)).astype(np.int16) - spots.min((1, 3)) > EDGE).any(2)
    return busy.cumsum(0).cumsum(1)


def board(total, busy, size, left, top, step=1):
    """(what it costs, the board of the squares of this size over the whole picture)."""
    high, wide = total.shape[0] - 1, total.shape[1] - 1
    one = Board(left + 1, top + 1, float(size), int((wide - left - 2) / size), int((high - top - 2) / size), step)
    return one.costs(total, busy), one


def parts(whole):
    """Where a board can be in a window's picture: (left, top, right, bottom) of each thing that stands out from what's behind it and is large, the largest first, and the whole picture. Real windows have tabs, an address, a
    column of text or buttons beside the board, and what repeats in it is lost among their edges."""
    high, wide = whole.shape[0] // CELL, whole.shape[1] // CELL
    spots = whole[:high * CELL:2, :wide * CELL:2].reshape(high, CELL // 2, wide, CELL // 2, 3)
    low, up = spots.min((1, 3)).astype(np.int16), spots.max((1, 3)).astype(np.int16)
    colours, counts = np.unique((low // 4).reshape(-1, 3)[(up - low).max(2).ravel() < OTHER], axis=0, return_counts=True)
    if not len(colours):
        return [(0, 0, whole.shape[1], whole.shape[0])]
    behind = colours[counts.argmax()] * 4 + 2
    stands_out = np.maximum(np.abs(low - behind), np.abs(up - behind)).max(2) > OTHER
    found, open_ones = [], []  # runs of spots, row by row: those that touch belong together
    for y, row in enumerate(stands_out):
        edges = np.flatnonzero(np.diff(np.concatenate(([0], row.view(np.int8), [0]))))
        now = []
        for left, right in zip(edges[::2].tolist(), edges[1::2].tolist()):
            touched = [one for one in open_ones if any(a <= right and b >= left for a, b in one["runs"])]
            one = {"runs": [], "box": [left, y, right, y + 1], "new": [(left, right)]}
            for other in touched:
                one["box"] = [min(one["box"][0], other["box"][0]), min(one["box"][1], other["box"][1]), max(one["box"][2], other["box"][2]), y + 1]
                one["runs"] += other["runs"]
                one["new"] += other["new"]
            open_ones = [other for other in open_ones if other not in touched] + [one]
        for one in open_ones:
            if one["new"]:
                now.append({"runs": one["new"], "box": one["box"], "new": []})
            else:
                found.append(one["box"])
        open_ones = now
    found += [one["box"] for one in open_ones]
    large = sorted((box for box in found if box[2] - box[0] >= TAKES * wide and box[3] - box[1] >= TAKES * high), key=lambda b: (b[0] - b[2]) * (b[3] - b[1]))
    if large and (large[0][2] - large[0][0]) * (large[0][3] - large[0][1]) > .8 * wide * high:  # what is most frequent is the board's own floor: what stands out are its walls and all that's around it
        large = []
    boxes = [(max(0, l - 1) * CELL, max(0, t - 1) * CELL, min(wide, r + 1) * CELL, min(high, b + 1) * CELL) for l, t, r, b in large[:2]]
    return boxes + [(0, 0, whole.shape[1], whole.shape[0])]


def find(pixels, width, height):
    """The board in a window's picture (blue, green, red and one more byte for each pixel), or None: most windows have none. 0.02 to 0.5 s."""
    whole = np.frombuffer(pixels, np.uint8).reshape(height, width, 4)[..., :3]
    found, covers = None, 0
    for left, top, right, bottom in parts(whole):
        step = max(1, -(-(right - left) // ACROSS))
        one = within(whole[top:bottom:step, left:right:step], step)
        if not one:
            continue
        one.left, one.top = one.left + left / step, one.top + top / step
        size, now = one.size * one.step, one.now.size * (one.size * one.step) ** 2
        if not found or now > 1.5 * covers and abs(size - found.size * found.step) < .02 * size:
            found, covers = one, now
        if covers > PART * width * height:  # smaller, it can be a part of one: where the board's floor is the most frequent colour, what stands out are walls and figures
            break
    return found


def within(picture, step=1):
    """The board in this picture, every so many pixels of a larger one, or None."""
    high, wide = picture.shape[:2]
    if min(high, wide) < SMALL * LEAST:
        return None
    whole = picture.astype(np.int16)
    across = (np.abs(np.diff(whole, axis=1)).max(2) > EDGE).sum(0).astype(float)
    down = (np.abs(np.diff(whole, axis=0)).max(2) > EDGE).sum(1).astype(float)
    sides = []
    for profile in (across, down):  # one strong line (a window's edge) doesn't count for more than a few usual ones
        side = widened(np.minimum(profile, 5 * max(1.0, float(profile.mean()))))
        sides.append(side / max(1e-6, float(side.mean())))
    good = {}
    for half in range(2 * SMALL, int(2 * min(high, wide) / LEAST) + 1):
        good[half / 2] = min(float(fits(side, half / 2, np.arange(0, half / 2, 1.0)).max()) for side in sides)
    best = max(good.values(), default=0)
    if best < REPEATS:
        return None
    total, busy, tried = summed(picture), drawn(picture), []
    for one in sorted((one for one in good if good[one] >= SHARE * best and good[one] == max(good.get(one + d / 2, 0) for d in range(-3, 4))), key=lambda one: -good[one]):
        size = refined(sides, one)
        if len(tried) < SIZES and all(abs(size - other[1].size) > .01 * size for other in tried):
            tried.append(min((board(total, busy, *place, step) for place in places(sides, size, 2)), key=lambda b: b[0]))
    one = min((b for _, b in tried), key=lambda b: b.telling)
    while True:  # squares that are really two by two, or three by three (the thick lines of a sudoku)
        smaller = [min((board(total, busy, *place, step) for place in places(sides, refined(sides, one.size / n), 2)), key=lambda b: b[0])[1] for n in (2, 3) if one.size / n >= SMALL]
        smaller = min(smaller, key=lambda b: b.telling, default=None)
        if not smaller or smaller.telling >= HALVES * one.telling:
            break
        one = smaller
    size = one.size
    cost, one = min((board(total, busy, *place, step) for place in places(sides, size, 4)), key=lambda b: b[0])
    end = 1 / max(one.across, one.down)  # of a pixel: so much more for each square is one pixel at the far end
    for more in (0, -end, end, -2 * end, 2 * end, 0):
        for x, y in ((0, 0), (-1, 0), (-.5, 0), (.5, 0), (1, 0), (0, -1), (0, -.5), (0, .5), (0, 1)) if not more else ((0, 0),):
            other = board(total, busy, size + more, one.left - 1 + x, one.top - 1 + y, step)
            if other[1].seen < one.seen if more else other[0] < cost:
                cost, one = other
        size = one.size
    return one if one.settle(total) else None
