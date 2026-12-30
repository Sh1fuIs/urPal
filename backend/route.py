"""A line that shows a way through a drawing (a plan, a map, a maze on paper), led round the walls and the things in it and through its openings, in straight pieces. It's found in the picture's own pixels: no word, sign or colour of
any kind of plan is known here. What's walked on is the colour around the start and the end; a wall is anything long and thin in another colour; whatever else stands there is gone round when there's room.
Real, a flat's plan: told to draw the way one walks from the front door to a room, the model that looks at the picture gave corners by eye, and the line went through two walls and a closet."""
import heapq
import math

from squares import np

CELLS = 260  # cells along the longer side of the picture: a way is looked for among them, not among pixels
ALIKE = 48  # distance of two colours (0 to 441) up to which they count as one
FAINT = 60  # so near to the ground's colour: a shade of it, the lines of squared paper, the soft edge of a letter
PALETTE, RARE = 24, .0001  # colours told apart at most; the share of the picture below which one is only an edge
PLAIN = .6  # the share of the picture that those have to make up: less, and it's a photo, not a drawing
LONG, THIN = .25, .045  # of the picture's longer side: what reaches so far, and is no thicker than this, is a wall
WALL, THING, AREA = 100000, 100, 30  # what one pixel of each costs, a pixel of ground being 1: no way round is too long to go through a wall instead
AT_A_DOOR = .3  # what a wall costs there, of what it costs elsewhere
DOOR = .045  # of the longer side: how far from the spot given for a door the door may be
BY = .08  # the way counts as going by a door that it passes this near
ROOM = 18  # pixels a line keeps from walls and things where it can
CORNER = 25  # pixels of detour that one corner less is worth
ARC = .45  # of the walls' thickness: a line in their colour that's thinner than this (the swing of a door) is none


def _classes(picture):
    """(the number of its colour for every pixel, the colours, most of the picture first), or None when it has no plain colours."""
    high, wide = picture.shape[:2]
    small = picture.astype(np.int32) >> 4
    keys, count = np.unique(small[:, :, 0] << 8 | small[:, :, 1] << 4 | small[:, :, 2], return_counts=True)
    order, found = np.argsort(-count), []
    for n in order[:4096]:
        key = int(keys[n])
        colour = np.array([(key >> 8) * 16 + 8, (key >> 4 & 15) * 16 + 8, (key & 15) * 16 + 8])
        if len(found) < PALETTE and count[n] >= max(4, RARE * high * wide) and all(np.linalg.norm(colour - one) > ALIKE for one in found):
            found.append(colour)
    if not found:
        return None
    exact = np.array(found)
    table = np.array([[(int(k) >> 8) * 16 + 8, (int(k) >> 4 & 15) * 16 + 8, (int(k) & 15) * 16 + 8] for k in keys])
    apart = np.linalg.norm(table[:, None, :] - exact[None, :, :], axis=2)
    if count[apart.min(axis=1) <= ALIKE].sum() < PLAIN * high * wide:
        return None
    which = np.zeros(4096, dtype=np.int16)
    which[keys] = apart.argmin(axis=1)
    return which[small[:, :, 0] << 8 | small[:, :, 1] << 4 | small[:, :, 2]], exact


def _pooled(mask, size):
    """How many pixels of a mask are in each cell."""
    high, wide = mask.shape
    full = np.zeros((math.ceil(high / size) * size, math.ceil(wide / size) * size), dtype=np.int32)
    full[:high, :wide] = mask
    return full.reshape(full.shape[0] // size, size, full.shape[1] // size, size).sum(axis=(1, 3))


def _parts(there):
    """The parts of a mask of cells that hang together, corners included: lists of (row, column)."""
    left, parts = set(map(tuple, np.argwhere(there).tolist())), []
    while left:
        heap, part = [left.pop()], []
        while heap:
            row, column = heap.pop()
            part.append((row, column))
            for near in ((row + i, column + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                if near in left:
                    left.remove(near)
                    heap.append(near)
        parts.append(part)
    return parts


def _thickness(mask):
    """How thick what's in a mask is, in pixels, in the middle: twice its area over the length of its edge."""
    edge = int((mask[1:] != mask[:-1]).sum() + (mask[:, 1:] != mask[:, :-1]).sum())
    return 2 * int(mask.sum()) / max(1, edge)


def _solid(mask, least):
    """What of a mask is at least so many pixels thick both ways."""
    grown = mask
    for axis in (0, 1):
        for step in range(1, least):
            grown = grown & np.roll(mask if axis == 0 else first, -step, axis)
        first = grown
    for axis in (0, 1):
        first = grown
        for step in range(1, least):
            grown = grown | np.roll(first, step, axis)
    return grown & mask


def _near(there, cells):
    """For every cell how many cells it is from the nearest one of a mask, as far as asked."""
    far = np.where(there, 0, cells + 1)
    for step in range(1, cells + 1):
        grown = far <= step - 1
        wide = grown.copy()
        wide[1:] |= grown[:-1]
        wide[:-1] |= grown[1:]
        both = wide.copy()
        both[:, 1:] |= wide[:, :-1]
        both[:, :-1] |= wide[:, 1:]
        far = np.where(both & (far > step), step, far)
    return far


class Drawing:
    """A picture, with what in it is ground, wall, thing."""

    def __init__(self, picture, start, end):
        self.high, self.wide = picture.shape[:2]
        self.side = max(self.high, self.wide)
        self.size = max(1, math.ceil(self.side / CELLS))
        self.why, told = "", _classes(picture)
        if told is None:
            self.why = "the picture has no plain lines and areas to go by"
            return
        which, colours = told
        walls, things, areas = (np.zeros(which.shape, bool) for _ in range(3))
        kind = {}
        for n in range(len(colours)):
            mask = which == n
            if not mask.any():
                continue
            cells = _pooled(mask, self.size) > 0
            long = np.zeros(cells.shape, bool)
            for part in _parts(cells):
                rows, columns = [p[0] for p in part], [p[1] for p in part]
                if max(max(rows) - min(rows), max(columns) - min(columns)) * self.size >= LONG * self.side:
                    long[rows, columns] = True
            reaching = mask & np.kron(long, np.ones((self.size, self.size), bool))[:self.high, :self.wide]
            width = _thickness(reaching) if reaching.any() else 0
            kind[n] = "thing" if not width else "wall" if width <= THIN * self.side else "area"
            if kind[n] == "area":  # a big one, and the small ones that have its colour
                areas |= reaching
                things |= mask & ~reaching
            elif kind[n] == "wall":
                solid = _solid(mask, int(ARC * width) + 1)
                walls |= solid
                things |= mask & ~solid
            else:
                things |= mask
        ground = [n for n in (self.around(which, spot, kind) for spot in (start, end)) if n is not None]
        if not ground:
            self.why = "only lines are where it should begin and end"
            return
        plain = np.zeros(which.shape, bool)
        for n in range(len(colours)):
            if min(np.linalg.norm(colours[n] - colours[one]) for one in ground) <= FAINT:
                plain |= which == n
        self.walls = walls & ~plain
        things, areas = things & ~plain, areas & ~plain
        counted = {name: _pooled(mask, self.size) for name, mask in (("wall", self.walls), ("thing", things), ("area", areas))}
        reach = max(1, round(ROOM / self.size))
        self.from_wall, self.from_thing = _near(counted["wall"] > 0, reach), _near(counted["thing"] > 0, reach)
        self.wall_cost = WALL * counted["wall"] / self.size
        self.others = self.size * (1 + 12 * (1 - self.from_wall / (reach + 1)) ** 2 + 4 * (1 - self.from_thing / (reach + 1)) ** 2) + (THING * counted["thing"] + AREA * counted["area"]) / self.size
        self.counted, self.reach = counted, reach

    def around(self, which, spot, kind):
        """The colour that most of the ground around a spot has."""
        for reach in (20, 40, 80):
            x, y = (min(max(0, round(at)), most - 1) for at, most in zip(spot, (self.wide, self.high)))
            numbers, count = np.unique(which[max(0, y - reach):y + reach + 1, max(0, x - reach):x + reach + 1], return_counts=True)
            for n in np.argsort(-count):
                if kind[int(numbers[n])] != "wall" and count[n] > reach * reach / 4:
                    return int(numbers[n])
        return None

    def cell(self, spot):
        return min(max(0, int(spot[1] // self.size)), self.wall_cost.shape[0] - 1), min(max(0, int(spot[0] // self.size)), self.wall_cost.shape[1] - 1)

    def off_walls(self, spot, calm):
        """The cell for a spot: the nearest one that's no wall; calm: one with nothing on it or right beside it, when one is near."""
        row, column = self.cell(spot)
        rows, columns = np.indices(self.wall_cost.shape)
        far = np.hypot(rows - row, columns - column) * self.size
        free = self.counted["wall"] == 0
        if calm:
            empty = free & (self.counted["thing"] == 0) & (self.from_wall > self.reach // 2) & (self.from_thing > self.reach // 2)
            if (far[empty] <= DOOR * 2 * self.side).any():
                free = empty
        if not free.any():
            return row, column
        at = int(np.argmin(np.where(free, far, np.inf)))
        return at // self.wall_cost.shape[1], at % self.wall_cost.shape[1]

    def cheap(self, doors):
        """What each cell costs, with walls costing less at the doors that were given."""
        walls = self.wall_cost
        if doors:
            rows, columns = np.indices(walls.shape)
            for x, y in doors:
                row, column = self.cell((x, y))
                walls = np.where(np.hypot(rows - row, columns - column) * self.size <= DOOR * self.side, self.wall_cost * AT_A_DOOR, walls)
        return self.others + walls

    def walked(self, cost, stops):
        """The cells of the cheapest way from the first stop to the last, by each one."""
        path = []
        for a, b in zip(stops, stops[1:]):
            piece = _cheapest(cost, a, b, self.size)
            path += piece[1 if path else 0:]
        return path

    def line_cost(self, cost, a, b):
        steps = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) * 2))
        t = (np.arange(steps) + .5) / steps
        rows, columns = np.rint(a[0] + (b[0] - a[0]) * t).astype(int), np.rint(a[1] + (b[1] - a[1]) * t).astype(int)
        return float(cost[rows, columns].sum()) * math.hypot(b[0] - a[0], b[1] - a[1]) / steps

    def straight(self, cost, path):
        """The way in as few straight pieces as it can have without costing more."""
        every = max(1, len(path) // 70)
        spots = [*path[:-1:every], path[-1]]
        best = [(0.0, -1)]
        for n in range(1, len(spots)):
            best.append(min((best[m][0] + self.line_cost(cost, spots[m], spots[n]) + CORNER, m) for m in range(n)))
        corners, n = [], len(spots) - 1
        while n >= 0:
            corners.append(spots[n])
            n = best[n][1]
        return [((column + .5) * self.size, (row + .5) * self.size) for row, column in reversed(corners)]

    def through_walls(self, corners, doors):
        """Where a line through these corners crosses a wall: [(how thick, (x, y))], but for what's at a door that was given."""
        found, run = [], []

        def over():
            if run:
                x, y = run[len(run) // 2]
                if not any(math.hypot(x - a, y - b) <= DOOR * self.side for a, b in doors):
                    found.append((len(run), (x, y)))
                run.clear()
        for (ax, ay), (bx, by) in zip(corners, corners[1:]):
            steps = max(1, round(math.hypot(bx - ax, by - ay)))
            for step in range(steps + 1):
                x, y = min(self.wide - 1, round(ax + (bx - ax) * step / steps)), min(self.high - 1, round(ay + (by - ay) * step / steps))
                run.append((x, y)) if self.walls[y, x] else over()
        over()
        return found


def _cheapest(cost, a, b, size):
    """The cheapest way between two cells (A*): corner to corner, too, but never between two cells of a wall that touch only there."""
    high, wide = cost.shape
    price, goal = cost.ravel().tolist(), b[0] * wide + b[1]
    begin = a[0] * wide + a[1]
    best, came, heap, done = {begin: 0.0}, {}, [(0.0, begin)], set()
    while heap:
        _, at = heapq.heappop(heap)
        if at == goal:
            break
        if at in done:
            continue
        done.add(at)
        row, column = divmod(at, wide)
        for i in (-1, 0, 1):
            if not 0 <= row + i < high:
                continue
            for j in (-1, 0, 1):
                if not (i or j) or not 0 <= column + j < wide:
                    continue
                to = at + i * wide + j
                step = (price[at] + price[to]) / 2
                if i and j:
                    step = step * 1.4142 + (max(0, price[at + j] - size * 20) + max(0, price[at + i * wide] - size * 20)) / 2
                now = best[at] + step
                if now < best.get(to, math.inf):
                    best[to], came[to] = now, at
                    heapq.heappush(heap, (now + math.hypot(row + i - b[0], column + j - b[1]) * size, to))
    path, at = [goal], goal
    while at != begin:
        at = came[at]
        path.append(at)
    return [divmod(at, wide) for at in reversed(path)]


def _by(corners, spot):
    """How far a line through these corners passes from a spot."""
    far = math.inf
    for (ax, ay), (bx, by) in zip(corners, corners[1:]):
        length = (bx - ax) ** 2 + (by - ay) ** 2
        t = max(0, min(1, ((spot[0] - ax) * (bx - ax) + (spot[1] - ay) * (by - ay)) / length)) if length else 0
        far = min(far, math.hypot(ax + (bx - ax) * t - spot[0], ay + (by - ay) * t - spot[1]))
    return far


def find(picture, start, end, doors=()):
    """The corners of a line from start to end, in pixels, that goes through no wall, by the doors that were given: (corners, ""), or ([], why there's none). picture: (height, width, 3) numbers."""
    drawing = Drawing(picture, start, end)
    if drawing.why:
        return [], drawing.why
    first, last, walls = drawing.off_walls(start, False), drawing.off_walls(end, True), []
    ways = [((), ())] + ([(doors, ()), ((), doors), (doors, doors)] if doors else [])
    for by, open_at in ways:  # as it is; by way of the doors; with a wall at a door taken for one that opens
        cost = drawing.cheap(open_at)
        corners = drawing.straight(cost, drawing.walked(cost, [first, *(drawing.off_walls(door, False) for door in by), last]))
        crossed = drawing.through_walls(corners, open_at)
        if not crossed and (by or all(_by(corners, door) <= BY * drawing.side for door in doors)):
            return corners, ""
        walls = walls or crossed
    if not walls:  # it never came by one of the doors: the way without them is still one that can be walked
        cost = drawing.cheap(())
        return drawing.straight(cost, drawing.walked(cost, [first, last])), ""
    thick, (x, y) = min(walls)
    return [], (x, y)
