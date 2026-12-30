"""The way through a drawn board: found here, played key by key, on boards of other sizes, colours and rules than the one it was first seen on."""
import _isolate  # noqa: F401 - first: the test's own data folder
import itertools
import threading
import time
import unittest
from unittest.mock import patch

import agent
import desktop_apps
import foresight
import live_mode
import window_set

try:
    import numpy as np
    import squares
    import way
except ImportError:  # the test Python on a PC may lack numpy; the app has it
    np = None

KEYS = {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}


class Cave:
    """A small game, drawn: # wall, . floor, P the figure, o to pick up, k a key, D a door for it, t a tool, B a block it breaks, ^ a trap that's up every other turn, ! one that nobody sees, * fire, E the way out. walkers: rows or columns that
    something walks up and down. dark: columns from there on aren't lit until the door is open."""
    def __init__(self, rows, walkers=(), size=36, dark=None, shades=1, margin=(50, 70), colours=None, rest="space", use="z", wait_keys=True):
        self.rows, self.size, self.dark, self.shades, self.margin = rows, size, dark, shades, margin
        self.walkers = [list(one) for one in walkers]  # each: the squares of its round, in order
        self.high, self.wide = len(rows), len(rows[0])
        self.rest, self.use = rest, use
        self.colours = {"wall": (58, 71, 49), "floor": (174, 207, 217), "figure": (214, 111, 47), **(colours or {})}
        self.lost, self.over = 0, False
        self.keys = []
        self.start()

    def start(self):
        self.turn, self.face, self.got, self.open, self.broken = 0, 1, set(), False, False
        self.at = next((r, c) for r, row in enumerate(self.rows) for c, sign in enumerate(row) if sign == "P")

    def lit(self, c):
        return self.dark is None or self.open or c < self.dark

    def on(self, r, c):
        return self.rows[r][c]

    def walker(self, n, turn=None):
        return self.walkers[n][(self.turn if turn is None else turn) % len(self.walkers[n])]

    def press(self, key):
        self.keys.append(key)
        if self.over:
            return
        step = KEYS.get(key, (0, 0))
        if key == self.use:
            near = [(r, c) for r in range(self.high) for c in range(self.wide) if self.on(r, c) == "B" and abs(r - self.at[0]) + abs(c - self.at[1]) == 1]
            if not near or self.broken or not any(self.on(*one) == "t" for one in self.got):
                return
            self.broken = True
        elif key not in KEYS and key != self.rest:
            return
        self.face = step[1] or self.face
        r, c = self.at[0] + step[0], self.at[1] + step[1]
        sign = self.on(r, c)
        if sign == "#" or sign == "B" and not self.broken:
            return
        if sign == "D" and not self.open:
            if not any(self.on(*one) == "k" for one in self.got):
                return
            self.open, (r, c) = True, self.at
        was = self.at
        self.at, self.turn = (r, c), self.turn + 1
        for n in range(len(self.walkers)):
            before, now = self.walker(n, self.turn - 1), self.walker(n)
            if self.lit(now[1]) and (now == self.at or before == self.at and now == was):
                return self.hurt()
        if self.on(r, c) == "*" or self.on(r, c) == "^" and self.turn % 2 or self.on(r, c) == "!":
            return self.hurt()
        if self.on(r, c) in "okt":
            self.got.add((r, c))
        if self.on(r, c) == "E":
            self.over = True

    def hurt(self):
        self.lost += 1
        self.at = next((r, c) for r, row in enumerate(self.rows) for c, sign in enumerate(row) if sign == "P")

    def what(self, r, c):
        """The truth of a square, as somebody would say it who sees it."""
        if not (0 <= r < self.high and 0 <= c < self.wide):
            return "wall"  # what's around it
        if (r, c) == self.at:
            return "player"
        if not self.lit(c):
            return "hidden"
        if any(self.walker(n) == (r, c) for n in range(len(self.walkers))):
            return "hurts"
        sign = self.on(r, c)
        if (r, c) in self.got or sign == "D" and self.open or sign == "B" and self.broken:
            return "floor"
        return {"#": "wall", "o": "take", "k": "take", "t": "take", "D": "locked", "B": "breakable", "*": "hurts", "E": "end", "^": "hurts" if self.turn % 2 else "floor"}.get(sign, "floor")

    def picture(self):
        """(its pixels as Windows gives them, width, height)."""
        size, (top, left) = self.size, self.margin
        whole = np.full((top + self.high * size + 60, left + self.wide * size + 40, 3), (24, 28, 20), np.uint8)
        for r in range(self.high):
            for c in range(self.wide):
                whole[top + r * size:top + (r + 1) * size, left + c * size:left + (c + 1) * size] = self.square(r, c)
        whole[10:20, left:left + 8 + self.turn % 97] = 200  # something beside it that counts
        return np.dstack([whole, np.zeros(whole.shape[:2], np.uint8)]).tobytes(), whole.shape[1], whole.shape[0]

    def square(self, r, c):
        size = self.size
        one = np.empty((size, size, 3), np.uint8)
        y, x = np.mgrid[0:size, 0:size] / size - .5
        if not self.lit(c):
            one[:] = (24, 28, 20)
            return one
        sign, floor = self.on(r, c), np.array(self.colours["floor"]) - ({2: 12, 3: 45}[self.shades] if self.shades > 1 and (r + c) % 2 else 0)
        one[:] = floor
        if sign == "#":
            one[:] = self.colours["wall"]
            one[:size // 6] = np.array(self.colours["wall"]) + 30
            one[size // 2:size // 2 + 2, 4:size // 2] = 20
        elif sign == "D":
            one[:] = (43, 90, 138) if not self.open else floor
            one[:, :size // 6] = (33, 69, 109)
            if not self.open:
                one[np.hypot(y, x - .2) < .1] = (18, 154, 213)
        elif sign == "B" and not self.broken:
            one[:] = (122, 138, 125)
            one[np.abs(y - x) < .06] = 30
        elif sign == "E":
            one[(np.abs(x) < .35) & (y > -.4)] = (174, 224, 124)
        elif sign == "*":
            one[(np.abs(x) < .4 + y) & (y < .4)] = (30, 90, 240)
        elif sign == "^":
            one[(np.abs(x) < .4) & (np.abs(y) < .4)] = np.array(floor) - 50
            for n in (-.25, 0, .25):
                one[(np.abs(x - n) < (.1 * (y + .3) if self.turn % 2 else .03)) & (np.abs(y) < (.3 if self.turn % 2 else .03))] = (70, 60, 50)
        elif (r, c) not in self.got and sign == "o":
            one[np.abs(x) + np.abs(y) < .3] = (123, 69, 224)
        elif (r, c) not in self.got and sign == "k":
            one[(np.abs(np.hypot(y, x + .2) - .12) < .05) | (np.abs(y) < .05) & (x > -.1) & (x < .35)] = (18, 154, 213)
        elif (r, c) not in self.got and sign == "t":
            one[(np.abs(x) < .06) & (np.abs(y) < .35) | (np.abs(x) < .3) & (np.abs(y + .25) < .1)] = (90, 80, 70)
        for n in range(len(self.walkers)):
            if self.walker(n) == (r, c):
                to = self.walker(n, self.turn + 1)[1] - c
                one[(np.hypot(y + .05, x) < .32) | (np.abs(x) < .32) & (y > 0) & (y < .35)] = (255, 246, 244)
                one[(np.hypot(y + .1, x + .1 - .06 * to) < .06) | (np.hypot(y + .1, x - .12 - .06 * to) < .06)] = 30
        if (r, c) == self.at:
            one[np.hypot(y - .05, x) < .33] = self.colours["figure"]
            one[(np.hypot(y + .1, x - .1 * self.face) < .1)] = (60, 60, 200)
        return one


def there_and_back(squares_):
    return squares_ + squares_[-2:0:-1]


def play(test, cave, says=None, request="play this level, get everything and get out", most=600):
    """Plays it as urPal does, with a model that sees what's there now and says it right. Gives the Way."""
    shot = cave.picture()
    test.assertIsNotNone(squares.find(*shot), "the board wasn't found")

    truth = {}  # (the board, a look): what it is, noted when it was there to see

    def note():
        board = one.board
        r0, c0 = round((board.top - cave.margin[0]) / cave.size) + board.part[0], round((board.left - cave.margin[1]) / cave.size) + board.part[2]
        for r, c in sorted(np.ndindex(board.now.shape), key=lambda at: not (0 <= at[0] + r0 < cave.high and 0 <= at[1] + c0 < cave.wide)):
            truth.setdefault((id(board), int(board.now[r, c])), cave.what(r + r0, c + c0))

    def ask(words, picture):
        note()
        one.questions.append(words)
        letters = {one.board.names[n]: kind for (board, n), kind in truth.items() if board == id(one.board)}
        answer = {"moves": "step by step", "letters": [{"letters": letter, "what": kind, "is": kind, "needs": ""} for letter, kind in letters.items()],
                  "left": "left", "right": "right", "up": "up", "down": "down", "wait": cave.rest, "use": cave.use}
        return says(answer, len(one.questions), letters) if says else answer
    one = way.Way(squares.find(*shot), ask, request)
    one.questions = []
    one.sample(*shot)
    if not one.learn():
        return one
    for _ in range(most):
        key = one.next(shot)
        if not key:
            break
        cave.press(key)
        shot = cave.picture()
        view = one.board.moved(key, *shot)
        note()
        one.sample(*shot)
        if view and one.unknown() and not one.learn():
            break
        if not one.pressed(key, view):
            break
    return one


@unittest.skipUnless(np, "needs numpy")
class TheWayThrough(unittest.TestCase):
    def test_a_plain_maze(self):
        cave = Cave(["###########", "#P#.....#E#", "#.#.###.#.#", "#.#.#...#.#", "#...#.###.#", "###.#.....#", "###########"], rest="", use="")
        one = play(self, cave)
        self.assertTrue(cave.over, one.why)
        self.assertEqual((one.why, len(cave.keys), len(one.questions)), ("done", 26, 1))

    def test_things_to_pick_up_and_somebody_who_walks(self):
        cave = Cave(["#########", "#P..o...#", "#.#####.#", "#.......#", "#.#####.#", "#o..o..E#", "#########"], [there_and_back([(3, c) for c in range(1, 8)])], shades=2)
        one = play(self, cave)
        self.assertTrue(cave.over, one.why)
        self.assertEqual((cave.lost, len(cave.got)), (0, 3))

    def test_a_door_a_dark_room_a_tool_and_traps(self):
        cave = Cave(["#############", "#P..#o#o#.^E#", "#.#.#.#.#.###", "#.....#.....#", "#.#.#.#.#^#.#", "#.#.#.D.#.#.#", "#.#.#.###.###", "#k..t.###.Bo#", "#############"],
                    [there_and_back([(3, c) for c in range(1, 6)]), there_and_back([(3, c) for c in range(7, 12)])], dark=7, shades=2, size=48)
        one = play(self, cave)
        self.assertTrue(cave.over, one.why)
        self.assertEqual((cave.lost, len(cave.got)), (0, 5))
        self.assertLessEqual(len(one.questions), 3)
        self.assertLess(len(cave.keys), 110)

    def test_without_a_key_that_waits(self):
        cave = Cave(["#########", "#P......#", "#.#####.#", "#.#####.#", "#......E#", "#########"], [there_and_back([(r, 7) for r in range(1, 4)])], rest="", use="")
        one = play(self, cave)
        self.assertTrue(cave.over, one.why)
        self.assertEqual(cave.lost, 0)

    def test_a_trap_that_was_said_to_be_a_floor_is_asked_about_again(self):
        cave = Cave(["#########", "#P..*..E#", "#.#####.#", "#.......#", "#.#.#.#.#", "#...#...#", "#########"], rest="", use="")
        one = play(self, cave, says=lambda answer, n, letters: {**answer, "letters": [dict(part, **{"is": "floor"}) if part["is"] == "hurts" and n == 1 else part for part in answer["letters"]]})
        self.assertEqual((cave.lost, one.why, cave.over), (1, "put back", False))  # it says so, and doesn't play on as if nothing was

    def test_a_locked_door_with_no_key_isnt_run_against_for_ever(self):
        cave = Cave(["#########", "#P..D..E#", "#.#.#####", "#...#..##", "#.#.##..#", "#...#...#", "#########"], rest="", use="")
        one = play(self, cave)
        self.assertFalse(cave.over)
        self.assertLess(len(cave.keys), 12)
        self.assertLessEqual(len(one.questions), way.ASKED_MOST)
        self.assertNotEqual(one.why, "done")

    def test_what_isnt_a_game_isnt_played(self):
        cave = Cave(["#########", "#P.....E#", "#.#.#.#.#", "#...#...#", "#.#...#.#", "#########"])
        for moves in ("no", "by itself"):
            one = play(self, cave, says=lambda answer, n, letters: {**answer, "moves": moves})
            self.assertEqual((one.good, cave.keys), (False, []))
            self.assertTrue(one.why)
        self.assertTrue(play(self, cave, says=lambda answer, n, letters: {}).why)
        one = play(self, cave, says=lambda answer, n, letters: {**answer, "letters": [dict(part, **{"is": "other", "what": "a box to push"}) if part["is"] == "end" else part for part in answer["letters"]]})
        self.assertIn("a box to push", one.why)

    def wrongly(self, cave, *before):
        """The way through a cave where keys were pressed before anybody was asked, and every look that came up since is said to be one more thing to pick up."""
        shot = cave.picture()
        board = squares.find(*shot)
        known = lambda: {int(n): cave.what(r + round((board.top - cave.margin[0]) / cave.size) + board.part[0], c + round((board.left - cave.margin[1]) / cave.size) + board.part[2]) for (r, c), n in np.ndenumerate(board.now)}
        first = known()
        for key in before:
            cave.press(key)
            shot = cave.picture()
            board.moved(key, *shot)
        self.assertGreater(len(set(known()) - set(first)), 0)

        def ask(words, picture):
            truth = {**dict.fromkeys(known(), "take"), **first}
            return {"moves": "step by step", "letters": [{"letters": board.names[n], "what": kind, "is": kind, "needs": ""} for n, kind in truth.items()], "left": "left", "right": "right", "up": "up", "down": "down",
                    "wait": cave.rest, "use": cave.use}
        one = way.Way(board, ask, "play it")
        one.sample(*shot)
        return one, one.learn()

    def test_the_figure_is_known_by_where_it_went(self):
        """Real: on the lighter floor it was said to be a gem, and "0 squares look like the figure" ended a game after one step."""
        cave = Cave(["#########", "#P..o...#", "#.#####.#", "#.......#", "#.#####.#", "#o..o..E#", "#########"], shades=3)
        one, good = self.wrongly(cave, "right")
        self.assertTrue(good, one.why)
        self.assertEqual(one.kind[int(one.board.now[one.at])], "player")

    def test_so_is_what_walks_about(self):
        cave = Cave(["#########", "#P......#", "#.#####.#", "#.......#", "#.#####.#", "#o..o..E#", "#########"], [there_and_back([(3, c) for c in range(3, 8)])], shades=3)
        one, good = self.wrongly(cave, "right")
        self.assertTrue(good, one.why)
        walker = [int(n) for (r, c), n in np.ndenumerate(one.board.now) if one.kind[int(n)] == "hurts"]
        self.assertEqual(len(walker), 1, [one.what[int(n)] for n in np.unique(one.board.now)])

    def named(self, cave, **wrong):
        """Played by a model that takes something for something else each time it's asked."""
        one = play(self, cave, says=lambda answer, n, letters: {**answer, "letters": [dict(part, **{"is": wrong.get(part["is"], part["is"])}) for part in answer["letters"]]})
        return one, cave.lost, cave.over

    def unknown(self, cave, *before, figure="other", walkers="other"):
        """The way through a cave whose figure (and what walks in it) nobody could name, and then these keys pressed by somebody else, one by one. Gives it and after how many of them it was known."""
        shot = cave.picture()
        board = squares.find(*shot)
        r0, c0 = round((board.top - cave.margin[0]) / cave.size) + board.part[0], round((board.left - cave.margin[1]) / cave.size) + board.part[2]

        def ask(words, picture):
            said = {int(n): cave.what(r + r0, c + c0) for (r, c), n in sorted(np.ndenumerate(board.now), key=lambda one: not (0 <= one[0][0] + r0 < cave.high and 0 <= one[0][1] + c0 < cave.wide), reverse=True)}
            return {"moves": "step by step", "letters": [{"letters": board.names[n], "what": "a round thing", "is": {"player": figure, "hurts": walkers}.get(kind, kind), "needs": ""} for n, kind in said.items()],
                    "left": "left", "right": "right", "up": "up", "down": "down", "wait": cave.rest, "use": cave.use}
        one = way.Way(board, ask, "play it")
        one.sample(*shot)
        self.assertEqual((one.learn(), one.waits), (False, True), one.why)
        for n, key in enumerate(before, 1):
            cave.press(key)
            shot = cave.picture()
            board.moved(key, *shot)
            one.sample(*shot)
            if one.seen_since():
                return one, n
        return one, None

    def played_on(self, cave, one):
        for _ in range(200):
            key = one.next(cave.picture())
            if not key:
                break
            cave.press(key)
            one.board.moved(key, *cave.picture())
            one.sample(*cave.picture())
            if not one.pressed(key):
                break
        return cave.over, cave.lost

    ROOMS = ["#########", "#P......#", "#.#####.#", "#.......#", "#.#####.#", "#o..o..E#", "#########"]

    def test_a_figure_that_nobody_named_shows_itself(self):
        """Real (Dec 28): it was called "a round button", no square looked like the figure, and the board was given up for good."""
        for called in ("other", "take", "end"):
            with self.subTest(called=called):
                cave = Cave(self.ROOMS)
                one, after = self.unknown(cave, "up", "right", "right", figure=called)  # the first one leads against a wall
                self.assertEqual(after, 2, one.why)
                self.assertEqual(self.played_on(cave, one), (True, 0), one.why)

    def test_so_does_one_among_others_that_walk(self):
        """What walks about moves with every key as well: only the figure goes the way of all of them."""
        for walkers in ([there_and_back([(3, c) for c in range(1, 8)])], [there_and_back([(3, c) for c in range(1, 8)]), there_and_back([(r, 7) for r in range(1, 5)])]):
            with self.subTest(walkers=len(walkers)):
                cave = Cave(self.ROOMS, walkers)
                one, after = self.unknown(cave, "right", "right", "left", "right", "left")
                self.assertIn(after, (3, 4, 5), one.why)
                self.assertEqual(one.at, tuple(int(n) for n in np.argwhere(one.has(one.board.now, "player"))[0]))
                self.assertEqual(self.played_on(cave, one), (True, 0), one.why)

    def test_a_door_that_opens_and_a_figure_that_turns_round_are_the_figures_still(self):
        """It stayed where it was both times, though the way was free: the keys of a door and of a turn of the head."""
        cave = Cave(["#########", "#Pk.D..E#", "#.###.#.#", "#...#...#", "#########"])
        one, after = self.unknown(cave, "right", "right", "right", "left", figure="other")
        self.assertIsNotNone(after, one.why)
        for key in ("right", "right", "right", "down"):
            cave.press(key)
            one.board.moved(key, *cave.picture())
            one.sample(*cave.picture())
        self.assertTrue(one.figure(), "what was seen of it until now is gone through once more")
        self.assertEqual(one.at, tuple(int(n) for n in np.argwhere(one.has(one.board.now, "player"))[0]))

    def test_nothing_is_taken_for_the_figure_that_only_walks_the_same_way(self):
        cave = Cave(self.ROOMS, [there_and_back([(3, c) for c in range(1, 8)])])
        one, after = self.unknown(cave, "up", "right", "right")  # both went to the right twice
        self.assertIsNone(after)
        self.assertIsNone(one.at)

    def test_what_isnt_known_but_doesnt_walk_isnt_played_by_itself(self):
        cave = Cave([*self.ROOMS[:3], "#..*....#", *self.ROOMS[4:]])
        one, after = self.unknown(cave, "right", "right", "left")
        self.assertIsNone(after)
        self.assertIn("a round thing", one.why)

    def test_what_walks_isnt_a_thing_to_pick_up(self):
        """Real: the ghost was said to be a key, and then a block to push."""
        for floors in (1, 2):
            for called in ("take", "locked", "wall"):
                cave = Cave(["#########", "#P..o...#", "#.#####.#", "#.......#", "#.#####.#", "#o..o..E#", "#########"], [there_and_back([(3, c) for c in range(2, 8)])], shades=floors)
                one, lost, over = self.named(cave, hurts=called)
                self.assertEqual((lost, over, len(one.questions)), (0, True, 1), (floors, called, one.why, cave.keys))

    def test_a_block_that_walks_when_its_asked_again(self):
        cave = Cave(["#########", "#P..o...#", "#.#####.#", "#.......#", "#.#####.#", "#o..o..E#", "#########"], [there_and_back([(3, c) for c in range(1, 8)])], shades=2)
        one = play(self, cave, most=9)
        self.assertGreater(one.keys, 5)
        one.asks = lambda words, picture: {"moves": "step by step", "letters": [{"letters": one.board.names[n], "what": "a block", "is": {"hurts": "other"}.get(kind, kind), "needs": ""} for n, kind in one.kind.items() if n < len(one.board.names)]}
        self.assertTrue(one.learn(), one.why)
        self.assertIn("hurts", one.kind.values())

    def test_a_floor_that_was_walked_on_does_nothing(self):
        cave = Cave(["###########", "#P..o.....#", "#.#######.#", "#.........#", "#.#######.#", "#o..o....E#", "###########"], shades=3)
        one = play(self, cave, most=4)
        ground = int(one.film[0]["looks"][one.film[1]["at"]])
        one.kind[ground] = "hurts"
        self.assertTrue(one.corrected())
        self.assertEqual(one.kind[ground], "floor")

    def test_a_trap_that_was_stepped_on_stays_one(self):
        cave = Cave(["#########", "#P......#", "#.#####.#", "#......E#", "#########"], rest="", use="")
        one = play(self, cave, most=3)
        trap = int(one.film[0]["looks"][one.film[1]["at"]])
        for turn in one.film:  # the same ground, but on two squares only
            for at in np.argwhere(turn["looks"] == trap).tolist():
                if tuple(at) != one.film[1]["at"]:
                    turn["looks"][tuple(at)] = next(n for n, kind in one.kind.items() if kind == "wall")
        one.kind[trap] = "hurts"
        one.corrected()
        self.assertEqual(one.kind[trap], "hurts")

    def test_the_picture_of_the_letters(self):
        cave = Cave(["#########", "#P.....E#", "#.#.#.#.#", "#...#...#", "#.#...#.#", "#########"])
        board = squares.find(*cave.picture())
        one = way.Way(board, None)
        one.sample(*cave.picture())
        picture = way.sheet([(board.names[n], pixels) for n, pixels in one.samples.items()])
        self.assertTrue(picture.startswith(b"\x89PNG"))
        self.assertEqual({board.names[n] for n in one.samples}, set("".join(board.rows())))


WINDOW, TOP, LEFT = 4242, 90, 12  # where the drawing begins in its window


@unittest.skipUnless(np, "needs numpy")
class InUrPal(unittest.TestCase):
    """From the picture of a window to the keys in it, with Windows and the model stood in for."""
    def setUp(self):
        self.logged, self.front, self.extra = [], [WINDOW], (0, 0)
        for patcher in (patch.object(foresight, "ON", True), patch.object(agent, "log_line", side_effect=self.logged.append), patch.object(window_set, "shot", side_effect=lambda hwnd: self.window()),
                        patch.object(window_set, "one_picture", return_value=b"PNG"), patch.object(window_set, "without_edge", side_effect=lambda hwnd, wide, high: (0, 0, wide, high)),
                        patch.object(desktop_apps, "visible_rect", side_effect=lambda hwnd: (300, 200, self.window()[1], self.window()[2])), patch.object(desktop_apps, "bring_to_front", return_value=True),
                        patch.object(desktop_apps.keys, "title", return_value="Game"), patch.object(desktop_apps.keys, "tap", side_effect=self.tap), patch.object(desktop_apps, "on_this_keyboard", side_effect=lambda combo, hwnd: combo),
                        patch.object(desktop_apps.user32, "GetForegroundWindow", side_effect=lambda: self.front[0]), patch.object(desktop_apps, "ANSWERS_IN", .01), patch.object(desktop_apps, "STANDS", 0),
                        patch.object(desktop_apps, "MOVES_BY_ITSELF", 0), patch.object(foresight, "think", side_effect=self.think)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def tap(self, key, **more):
        self.cave.press(key)

    def window(self):
        """The whole window: the drawing with something above and beside it."""
        pixels, wide, high = self.cave.picture()
        whole = np.full((high + TOP + 20, wide + LEFT + 30, 4), 240, np.uint8)
        whole[TOP:TOP + high, LEFT:LEFT + wide] = np.frombuffer(pixels, np.uint8).reshape(high, wide, 4)
        return whole.tobytes(), whole.shape[1], whole.shape[0]

    def think(self, rules, parts, fields, *more, **kinds):
        one = self.ahead.way
        board = one.board
        y, x = ((0, 0) if one.shift is not None else (TOP, LEFT))
        r0, c0 = round((board.top - y - self.cave.margin[0]) / self.cave.size) + board.part[0], round((board.left - x - self.cave.margin[1]) / self.cave.size) + board.part[2]
        said = {}
        for r, c in sorted(np.ndindex(board.now.shape), key=lambda at: not (0 <= at[0] + r0 < self.cave.high and 0 <= at[1] + c0 < self.cave.wide)):
            said.setdefault(board.names[board.now[r, c]], self.cave.what(r + r0, c + c0))
        return {"moves": "step by step", "letters": [{"letters": letter, "what": kind, "is": kind, "needs": ""} for letter, kind in said.items()], "left": "left", "right": "right", "up": "up", "down": "down", "wait": self.cave.rest,
                "use": self.cave.use}, "a model"

    def begin(self, cave):
        self.cave, self.ahead = cave, foresight.Ahead("play it", WINDOW)
        self.assertTrue(self.ahead.on_squares(WINDOW, self.window()))
        self.ahead.find_way(WINDOW, "")
        self.assertTrue(self.ahead.way.ready.wait(10))
        return self.ahead

    def keys(self, *names, over=None):
        _, wide, high = self.cave.picture()
        return self.ahead.play(WINDOW, names, lambda: self.cave.picture()[0], (300 + LEFT, 200 + TOP, wide, high), 0, over)

    def came_up(self, first):
        """The game after a step that brought up its board, when `first` was the picture that was looked at before."""
        self.cave = Cave(["#########", "#P.....E#", "#.#.#.#.#", "#...#...#", "#.#...#.#", "#########"])
        self.ahead = ahead = foresight.Ahead("play it", WINDOW)
        ahead.hard, ahead.board_looks, now = True, 0, self.window()
        self.assertEqual(ahead.on_squares(WINDOW, (first or b"\x30\x20\x10\xff" * (now[1] * now[2]), *now[1:])), "")
        ahead.job = {"done": threading.Event(), "began": 0, "told": False, "got": None, "said": {WINDOW: "Cave START"}}
        ahead.job["done"].set()
        return ahead

    def test_a_board_that_comes_up_after_the_start_screen_is_played_too(self):
        """Real (Dec 28): only the title with its START button was looked at, and nobody had room to think the request through: the keys were guessed one by one."""
        for how in ("nobody was thinking any more", "the thinking ended meanwhile"):
            with self.subTest(how=how), patch.object(foresight, "TURNED", 0), patch.object(foresight, "words", return_value="Cave"):
                ahead = self.came_up(None)
                if how.startswith("nobody"):
                    ahead.after("click", {"name": "START"}, {"ok": True}, WINDOW, "Cave", drawn=True)
                    for _ in range(100):
                        if ahead.way or not ahead.looking.locked() and ahead.board_looks:
                            break
                        time.sleep(.05)
                else:
                    ahead.drawn = True
                    ahead._turned(ahead.job, WINDOW)
                self.assertTrue(ahead.way and ahead.way.ready.wait(10), self.logged)
                self.assertTrue(ahead.way.good, ahead.way.why)
                self.assertIn("press_keys", ahead.before([{"name": "press_keys", "args": {"keys": "right"}}], drawn=True))
                self.assertEqual(self.keys("right")["played"], "done")

    def test_a_drawing_without_a_board_isnt_looked_through_after_every_step(self):
        ahead = self.came_up(None)
        ahead.drawn, (_, wide, high), now = True, self.window(), [b"\x30\x20\x10\xff"]
        with patch.object(foresight, "TURNED", 0), patch.object(window_set, "shot", side_effect=lambda hwnd: (now[0] * (wide * high), wide, high)), patch.object(squares, "find", return_value=None) as find:
            for _ in range(5):
                ahead._board_came(WINDOW)
            self.assertEqual(find.call_count, 0, "it's the picture that was looked at already")
            for n in range(9):
                now[0] = bytes([n, 99, 99, 255])
                if ahead.no_board(WINDOW):
                    ahead._board_came(WINDOW)
            self.assertEqual(find.call_count, foresight.BOARDS_MOST)
        ahead.drawn = False
        self.assertFalse(ahead.no_board(WINDOW))

    def test_keys_that_show_the_figure_are_played_on_from_here(self):
        """The whole way of it in a task: the keys of a quick session show what nobody could name, and the computer goes on in the same step."""
        self.nobody_named(Cave(["#########", "#P......#", "#.#####.#", "#.......#", "#.#####.#", "#o..o..E#", "#########"], [there_and_back([(3, c) for c in range(1, 8)])]))

    def test_two_looks_that_were_called_the_same_are_the_same_thing(self):
        """Real (GitHub's Windows, Dec 28): a room was lit after 20 keys, and all of it was asked about anew. The figure and the ghosts, with other looks there, were called "a round button" and "a white shape" once more, and it wasn't
        played on, though it was known by then what the others of these names were."""
        self.nobody_named(Cave(["###########", "#P..#o#..E#", "#.#.#.#.###", "#...#.....#", "#.#.D.###.#", "#k..#o...o#", "###########"], [there_and_back([(3, c) for c in range(1, 4)]), there_and_back([(3, c) for c in range(5, 10)])],
                               dark=5, size=40, shades=2))
        self.assertGreater(self.ahead.way.asked, 1)

    def nobody_named(self, cave):
        """Played through from three keys of somebody's own on, with neither the figure nor what walks about ever known by name."""
        real, names = self.think, {"player": "a round button", "hurts": "a white shape"}
        self.think = lambda *args, **more: ((lambda got: {**got, "letters": [dict(one, **({"is": "other", "what": names[one["is"]]} if one["is"] in names else {})) for one in got["letters"]]})(real(*args, **more)[0]), "a model")
        with patch.object(foresight, "think", side_effect=self.think):
            ahead = self.begin(cave)
            self.assertFalse(ahead.way.good)
            self.assertEqual((ahead.way_told(), self.keys("right"), ahead.way_shows(WINDOW), ahead.way_shows(7)), ("", None, True, False))
            self.assertFalse(ahead.shown(WINDOW), "nothing was pressed yet")
            task = live_mode.Task.__new__(live_mode.Task)
            task.hwnd, task.foresaw, task.part = WINDOW, ahead, None
            _, wide, high = self.cave.picture()
            with patch.object(live_mode.Task, "drawn_at", return_value=(300 + LEFT, 200 + TOP, 300 + LEFT + wide, 200 + TOP + high)), patch.object(live_mode.Task, "focus", return_value={}), \
                    patch.object(live_mode.Task, "let_keys_up", return_value=False), patch.object(desktop_apps, "without_urpal", side_effect=lambda look, *area: look), \
                    patch.object(live_mode.read_screen, "grab", side_effect=lambda *area: self.cave.picture()[0]):
                result = task.drawing_played([("right",), ("left",), ("right",)], {})
        self.assertTrue(self.cave.over, self.logged)
        self.assertEqual((result["ok"], result["played"], self.cave.lost), (True, "done", 0))

    def test_its_told_once_and_one_key_plays_it_to_the_end(self):
        ahead = self.begin(Cave(["#########", "#P..o...#", "#.#####.#", "#.......#", "#.#####.#", "#o..o..E#", "#########"], [there_and_back([(3, c) for c in range(1, 8)])], shades=2))
        told = ahead.way_told()
        self.assertIn('press_keys with keys "space"', told)
        self.assertEqual(ahead.way_told(), "")
        self.assertIsNone(self.keys("enter"), "that's no key of the board's")
        self.assertEqual(self.cave.keys, [])
        result = self.keys("space")
        self.assertTrue(self.cave.over, self.logged)
        self.assertEqual((result["ok"], result["played"], self.cave.lost), (True, "done", 0))
        self.assertIn("3 things picked up", result["check"])
        self.assertTrue(any(line.startswith("FAST the way: ") and " keys in " in line for line in self.logged))
        self.assertFalse(ahead.after("press_keys", {"keys": "space"}, result, WINDOW, "Game", drawn=True), "nothing is left to think about on it")
        self.assertIsNone(self.keys("space"), "it's over")

    def test_a_dark_room_that_lights_up(self):
        self.begin(Cave(["###########", "#P..#o#..E#", "#.#.#.#.###", "#...#.....#", "#.#.D.###.#", "#k..#o...o#", "###########"], dark=5, size=40))
        result = self.keys("right")
        self.assertTrue(self.cave.over, self.logged)
        self.assertEqual((result["played"], self.cave.lost, len(self.cave.got)), ("done", 0, 4))

    def test_it_stops_when_they_speak_and_goes_on_from_there(self):
        self.begin(Cave(["###########", "#P#.....#E#", "#.#.###.#.#", "#.#.#...#.#", "#...#.###.#", "###.#.....#", "###########"], rest="", use=""))
        result = self.keys("right", over=lambda: len(self.cave.keys) >= 9)
        self.assertEqual((result["played"], result["keys_pressed"]), ("cut", 9))
        self.assertIn('press_keys with "right"', result["check"])
        self.front[0] = 1  # another window came in front
        self.assertFalse(self.keys("right")["ok"])
        self.front[0] = WINDOW
        self.assertEqual(self.keys("right")["played"], "done")
        self.assertEqual(len(self.cave.keys), 26)

    def test_a_figure_that_was_put_back_isnt_played_on_as_if_nothing_was(self):
        self.begin(Cave(["#########", "#P..!..E#", "###.###.#", "###.....#", "###.#..##", "#########"], rest="", use=""))
        result = self.keys("right")
        self.assertEqual((result["played"], self.cave.lost), ("put back", 1))
        self.assertIn("begin the level anew, if it says so", result["check"])
        self.cave.start()
        self.assertEqual(self.keys("right")["played"], "done")
        self.assertEqual(self.cave.lost, 1, "it goes round the place where that happened")

    def test_only_what_the_figure_can_reach_counts(self):
        """Real: the hearts and the counter over a cave lay on squares of their own, were called something else, and no way was looked for."""
        begun = self.begin(Cave(["o#^######", "#P.....E#", "#.#.#.#.#", "#...#...#", "#.#...#.#", "#########"]))
        one = begun.way
        self.assertTrue(one.field[one.at])
        self.assertFalse(one.field.all())
        self.assertTrue(one.good or not one.why.startswith("something on it goes by rules"), one.why)

    def test_a_drawing_that_moves_by_itself_isnt_played(self):
        self.begin(Cave(["#########", "#P.....E#", "#.#.#.#.#", "#...#...#", "#.#...#.#", "#########"]))
        looks = itertools.count()
        with patch.object(desktop_apps, "COMES_TO_REST", .1), patch.object(desktop_apps, "RESTS", .05):
            for n in range(foresight.MOVING_MOST):  # something may have been going on just then, so it's tried again
                self.assertTrue(self.ahead.way.good, n)
                self.assertIsNone(self.ahead.play(WINDOW, ["right"], lambda: next(looks), (0, 0, 9, 9), 0, None))
        self.assertFalse(self.ahead.way.good)

    def test_notes_with_moves_of_a_models_own_leave_them_out(self):
        ahead = self.begin(Cave(["#########", "#P.....E#", "#.#.#.#.#", "#...#...#", "#.#...#.#", "#########"]))
        notes = {**{k: "" if v["type"] == "STRING" else [] for k, v in foresight.FIELDS["properties"].items()}, "steps": ["play it", "save it"], "keys": ["right"] * 5}
        ahead.job = {"done": threading.Event(), "began": 0, "told": False, "got": notes, "said": {}}
        ahead.job["done"].set()
        told = ahead.take()
        self.assertIn("save it", told)
        self.assertIn("The computer finds the way through it by itself", told)
        self.assertNotIn("right, right", told)
        self.assertFalse(ahead.playing)

    def test_a_key_isnt_pressed_before_its_known_whether_the_board_can_be_played(self):
        ahead = self.begin(Cave(["#########", "#P.....E#", "#.#.#.#.#", "#...#...#", "#.#...#.#", "#########"]))
        ahead.job = {"done": threading.Event(), "began": 0, "told": True, "got": None, "said": {}}
        ahead.job["done"].set()
        self.assertIn("press_keys", ahead.before([{"name": "press_keys", "args": {"keys": "right, right"}}], drawn=True))
        self.assertEqual(ahead.before([{"name": "press_keys", "args": {"keys": "space"}}], drawn=True), "")


if __name__ == "__main__":
    unittest.main()
