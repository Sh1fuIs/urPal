"""A window that tells Windows nothing about what's in it is read off the screen. Real: "Play" by eye hit the game's title twice, 134 pixels too high, "Menu" and "Settings" hit nothing, and each
of those clicks had a close-up of 1 s before it."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import ctypes
import json
import math
import random
import struct
import threading
import time
import unittest
from ctypes import byref, c_int, c_uint32, c_void_p
from unittest.mock import patch

import agent
import desktop_apps
import live_mode
import read_screen
import ui_tree
from test_fast_mode import WINDOW, FastSetup, call
from test_in_a_game import in_game

WIDE, HIGH = 1600, 1000
GREY, BLUE, DARK, WHITE = 0x201E1D, 0x3350D8, 0x34323A, 0xF5F5F5  # red, green, blue


def paint(*things):
    """A page as it is on a screen, painted by Windows itself and never shown: ("box", left, top, right, bottom, colour, round) and ("text", x, y, height, words)."""
    gdi = ctypes.WinDLL("gdi32")
    for name, result, *kinds in (("CreateCompatibleDC", c_void_p, c_void_p), ("SelectObject", c_void_p, c_void_p, c_void_p), ("CreateSolidBrush", c_void_p, c_uint32), ("DeleteObject", c_int, c_void_p),
                                 ("DeleteDC", c_int, c_void_p), ("SetTextColor", c_uint32, c_void_p, c_uint32), ("SetBkMode", c_int, c_void_p, c_int), ("GetStockObject", c_void_p, c_int),
                                 ("RoundRect", c_int, c_void_p, *[c_int] * 6), ("TextOutW", c_int, c_void_p, c_int, c_int, ctypes.c_wchar_p, c_int),
                                 ("CreateFontW", c_void_p, *[c_int] * 5, *[c_uint32] * 8, ctypes.c_wchar_p),
                                 ("CreateDIBSection", c_void_p, c_void_p, c_void_p, c_uint32, ctypes.POINTER(c_void_p), c_void_p, c_uint32)):
        getattr(gdi, name).restype, getattr(gdi, name).argtypes = result, kinds
    turned = lambda colour: (colour & 255) << 16 | colour & 0xFF00 | colour >> 16  # noqa: E731 - Windows wants blue, green, red
    canvas, bits = gdi.CreateCompatibleDC(None), c_void_p()
    picture = gdi.CreateDIBSection(canvas, struct.pack("<IiiHHIIiiII", 40, WIDE, -HIGH, 1, 32, 0, 0, 0, 0, 0, 0) + b"\0" * 16, 0, byref(bits), None, 0)
    before = [gdi.SelectObject(canvas, picture), gdi.SelectObject(canvas, gdi.GetStockObject(8))]  # no edge round a box
    gdi.SetBkMode(canvas, 1)
    for kind, *more in (("box", 0, 0, WIDE + 1, HIGH + 1, GREY, 0), *things):
        if kind == "box":
            left, top, right, bottom, colour, rounded = more
            brush = gdi.CreateSolidBrush(turned(colour))
            old = gdi.SelectObject(canvas, brush)
            gdi.RoundRect(canvas, left, top, right, bottom, rounded, rounded)
        else:
            x, y, height, words = more
            brush = gdi.CreateFontW(-height, 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 4, 0, "Segoe UI")
            old = gdi.SelectObject(canvas, brush)
            gdi.SetTextColor(canvas, turned(WHITE))
            gdi.TextOutW(canvas, x, y, words, len(words))
        gdi.SelectObject(canvas, old)
        gdi.DeleteObject(brush)
    gdi.GdiFlush()
    pixels = ctypes.string_at(bits, WIDE * HIGH * 4)
    for old in before:
        gdi.SelectObject(canvas, old)
    gdi.DeleteObject(picture)
    gdi.DeleteDC(canvas)
    return pixels


GAME = (("text", 60, 180, 30, "Home"), ("text", 60, 260, 30, "Moments"), ("text", 560, 120, 54, "Grow a Secret Egg"), ("box", 560, 300, 960, 380, BLUE, 16),
        ("box", 742, 326, 756, 354, WHITE, 0), ("box", 560, 440, 760, 490, DARK, 50), ("text", 610, 450, 24, "Notify"), ("box", 780, 440, 980, 490, DARK, 50), ("text", 825, 450, 24, "Favorite"),
        ("box", 40, 40, 76, 46, WHITE, 0), ("box", 40, 50, 76, 56, WHITE, 0), ("box", 40, 60, 76, 66, WHITE, 0))


def can_read():
    found = []

    def look():
        try:
            found.append(read_screen.Engine().engine)
        except (OSError, AttributeError):
            pass
    asking = threading.Thread(target=look)  # its own: Windows ties a thread to one kind of work, and other tests need this one for another
    asking.start()
    asking.join()
    return any(found)


class AnOpenMenuIsNoButton(unittest.TestCase):
    """read_screen.things: rows of a menu that's drawn on one white field."""

    def named(self, *rows, shape):
        lines = [[(word, (left + 60 * n, top, 50, 12)) for n, word in enumerate(text.split())] for text, left, top in rows]
        return [(kind, name) for kind, name, _ in read_screen.things(lines, [(*shape, (255, 255, 255))], [])]

    def test_its_rows_are_told_one_by_one(self):
        self.assertEqual([("words", "Pause"), ("words", "Reset level")], self.named(("Pause", 116, 60), ("Reset level", 116, 94), shape=(100, 50, 290, 118)))
        self.assertEqual([("words", "Datei"), ("words", "Neu"), ("words", "Ende")], self.named(("Datei", 20, 10), ("Neu", 20, 40), ("Ende", 22, 70), shape=(10, 0, 200, 100)))

    def test_a_button_with_two_lines_stays_one(self):
        self.assertEqual([("button", "Save and close")], self.named(("Save and", 30, 10), ("close", 60, 27), shape=(10, 0, 200, 50)))
        self.assertEqual([("button", "7 Days")], self.named(("7", 95, 10), ("Days", 75, 40), shape=(10, 0, 200, 60)))  # not from the same place on
        self.assertEqual([("button", "Play")], self.named(("Play", 30, 10), shape=(10, 0, 200, 50)))


class Screen:
    """What the screen shows, for read_screen. Its size is the window's; at: where the window is."""

    def __init__(self, test, *things):
        self.show(*things)
        self.copied = 0
        for p in (patch.object(read_screen, "grab", side_effect=self.grab), patch.object(read_screen.user32, "GetDpiForWindow", return_value=96), patch.object(read_screen.user32, "GetDpiForSystem", return_value=96)):
            p.start()
            test.addCleanup(p.stop)

    def show(self, *things):
        self.pixels = paint(*things)

    def grab(self, left, top, width, height):
        self.copied += width * height
        return self.pixels if (width, height) == (WIDE, HIGH) else read_screen.cut(self.pixels, WIDE, left, top, left + width, top + height)

    def read(self, last=None, **more):
        return read_screen.read(7, (0, 0, WIDE, HIGH), last, **more)


class Reading(unittest.TestCase):
    def setUp(self):
        self.screen = Screen(self, *GAME)

    def named(self, reading):
        return {(i["kind"], i["name"]): (i["x"], i["y"]) for i in reading.items}

    @unittest.skipUnless(can_read(), "Windows can't read text here")
    def test_words_buttons_and_icons_are_found_where_they_are(self):
        found = self.named(self.screen.read())
        for thing, (x, y) in {("words", "Home"): (62, 196), ("words", "Moments"): (77, 276), ("words", "Grow a Secret Egg"): (500, 158), ("button", "Notify"): (412, 465), ("button", "Favorite"): (550, 465),
                              ("button", "no words, blue"): (475, 340), ("icon", "no words"): (36, 53)}.items():
            self.assertIn(thing, found)
            self.assertLess(max(abs(found[thing][0] - x), abs(found[thing][1] - y)), 22, (thing, found[thing]))
        self.assertEqual(len(found), 7, found)

    def test_with_no_text_reader_the_shapes_are_still_told(self):
        with patch.object(read_screen, "Engine", side_effect=OSError("no language on this PC can be read")), patch.object(read_screen, "READER", read_screen.Reader()):
            reading = self.screen.read()
        self.assertEqual({i["kind"] for i in reading.items}, {"button", "icon"})
        self.assertIn("no language", reading.why)

    def test_a_reader_that_never_answers_isnt_waited_for(self):
        with patch.object(read_screen.READER, "start", return_value=read_screen.Job()), patch.object(read_screen, "READ_MOST", 0.05):
            reading = self.screen.read()
        self.assertEqual((reading.why, {i["kind"] for i in reading.items}), ("it takes too long", {"button", "icon"}))

    def test_words_that_come_late_are_taken_when_its_read_once_more(self):
        """Real: the first read of all took 2 s. The list was made without words, and as the window stood still, it was kept: each click and each value by its name was turned down."""
        job = read_screen.Job()
        with patch.object(read_screen.READER, "start", return_value=job) as start, patch.object(read_screen, "READ_MOST", 0.01):
            first = self.screen.read()
            self.assertEqual(first.why, "it takes too long")
            self.assertIsNot(self.screen.read(first), first)
            job.lines = [[("Home", (60, 184, 78, 26))]]
            job.over.set()
            then = self.screen.read(first)
            self.assertIs(self.screen.read(then), then)
        self.assertEqual((then.why, start.call_count), ("", 1))
        self.assertIn(("words", "Home"), self.named(then))

    def test_a_picture_that_didnt_change_isnt_read_again(self):
        first = self.screen.read()
        with patch.object(read_screen.READER, "start") as again:
            self.assertIs(self.screen.read(first), first)
        again.assert_not_called()
        self.screen.show(*GAME[:-1])
        self.assertIsNot(self.screen.read(first), first)

    def test_the_caller_does_something_while_the_words_are_read(self):
        did = []
        self.screen.read(meanwhile=lambda: did.append(1))
        self.assertEqual(did, [1])

    def test_nothing_is_told_of_a_black_picture(self):
        self.screen.pixels = b"\0\0\0\0" * (WIDE * HIGH)
        reading = self.screen.read()
        self.assertEqual((reading.items, reading.why), ([], "it's all one colour"))

    def shapes(self, *things):
        self.screen.show(*things)
        with patch.object(read_screen.READER, "start", return_value=read_screen.Job()), patch.object(read_screen, "READ_MOST", 0.01):
            return self.screen.read().items

    def test_a_landscape_has_no_buttons(self):
        hill = lambda x, high, long, tint: ("box", x, int(high + 90 * math.sin(x / long)), x + 5, HIGH + 1, tint + (x // 40) * 0x010201, 0)  # noqa: E731
        self.assertEqual(self.shapes(*[("box", 0, y, WIDE + 1, y + 9, 0x2050A0 + (y // 8) * 0x010100, 0) for y in range(0, HIGH, 8)],
                                     *[hill(x, 520, 70, 0x204010) for x in range(0, WIDE, 4)], *[hill(x, 760, 110, 0x305018) for x in range(0, WIDE, 4)]), [])

    def test_a_picture_full_of_boxes_doesnt_fill_the_list(self):
        random.seed(4)
        bits = [("box", x, y, x + random.randint(9, 60), y + random.randint(9, 60), random.randrange(1 << 24), 0) for x in range(0, WIDE, 24) for y in range(0, HIGH, 24)]
        self.assertLessEqual(len(self.shapes(*bits)), read_screen.BUTTONS_MOST + read_screen.ICONS_MOST)  # of 2,814

    def test_the_letters_of_a_heading_are_no_buttons(self):
        shapes = [(560, 130, 590, 170, (245, 245, 245)), (600, 140, 625, 170, (245, 245, 245)), (500, 100, 900, 200, (10, 20, 200))]
        line = [("Grow", (558, 128, 130, 44)), ("it", (700, 128, 40, 44))]
        self.assertEqual(read_screen.things([line], shapes, []), [("button", "Grow it", (500, 100, 900, 200))])
        self.assertEqual(read_screen.things([line], shapes[:2], []), [("words", "Grow it", (558, 128, 740, 172))])

    def test_whether_a_thing_is_still_there(self):
        items = self.screen.read().items
        blue = next(i for i in items if i["name"] == "no words, blue")
        self.screen.copied = 0
        self.assertTrue(read_screen.still(blue))
        self.assertLess(self.screen.copied, WIDE * HIGH / 20)  # only its own part of the screen
        self.screen.show(*GAME[:3])
        self.assertFalse(read_screen.still(blue))


class Names(unittest.TestCase):
    def test_names_a_little_misread_are_the_same_and_others_arent(self):
        for one, other, same in (("Notify", "O Notify", True), ("SECRET", "SECRCT", True), ("Switch accounts", "Switch accounts >", True), ("Play", "Piay", True), ("active", "207K active", True), ("設定", "設 定", True),
                                 ("Play", "Pay", False), ("Play", "SECRET", False), ("Home", "Moments", False), ("Sign out", "Switch accounts", False), ("Play", "Grow a Secret Egg", False), ("", "Play", False),
                                 ("Greenhouse", "Greenhousc", True), ("Notifications", "Notificatlons", True), ("Turn sound off", "Turn sourd off", True), ("South bench", "North bench", False), ("Export", "Import", False),
                                 ("Increase", "Decrease", False), ("Include", "Exclude", False), ("Enable", "Disable", False), ("Turn on", "Turn off", False), ("Card", "Cart", False), ("保存", "保管", False),
                                 ("Открыть", "Закрыть", False), ("Annehmen", "Abnehmen", True), ("Open in new tab", "Open in new window", False)):
            self.assertEqual(bool(read_screen.alike(one, other)), same, (one, other))
            self.assertEqual(bool(read_screen.alike(other, one)), same, (other, one))

    def test_a_name_with_another_number_in_it_is_the_same_thing_only_at_its_place(self):
        """A price that went up is still that button; "Level 11" further down isn't level 10, which is out of sight."""
        def named(name, x, y):
            return {"kind": "button", "name": name, "x": x, "y": y}
        self.assertEqual(read_screen.again(named("Buy for 100", 500, 400), [named("Buy for 110", 500, 400)])["name"], "Buy for 110")
        self.assertIsNone(read_screen.again(named("Level 100", 500, 400), [named("Level 110", 500, 700)]))
        self.assertIsNone(read_screen.again(named("South bench", 200, 700), [named("North bench", 200, 200)]))

    def test_whether_words_are_on_the_screen(self):
        names = ["Account switcher", "207K active", "R11", "\u8a2d\u5b9a\u3092\u958b\u304f", "Friends (12)"]
        for words, there in (("account switcher", True), ("switcher, account", True), ("Accoumt switcher", True), ("R11", True), ("12 friends", True), ("\u8a2d\u5b9a", True), ("R11 ... 207K active", True),
                             ("Switch accounts", False), ("R12", False), ("13 friends", False), ("207", False), ("Welcome back", False), ("", False), ("...", False)):
            self.assertEqual(read_screen.shows(names, words), there, words)
        self.assertFalse(read_screen.shows([], "R11"))

    def test_a_message_with_one_new_word_is_new(self):
        """Real: "Episode 12 is saved, 1:44" had come up in small letters. All but "saved" was somewhere on the page before, so it counted as there already, and the user was told that nobody can see whether it's saved."""
        before = ["Episode 12", "Total 1:44", "This is a cutting room", "Save", "Files (3)", "\u4fdd\u5b58"]
        for now, new in (("Episode 12 is saved, 1:44.", True), ("Not saved, it is still moving", True), ("\u5df2\u4fdd\u5b58\u5b8c\u6210", True), ("Gespeichert", True),
                         ("Episode 12", False), ("Episade 12", False), ("Tota1 1:45", False), ("Files (4)", False), ("cutting roorn", True), ("12 is a", False), ("1:52", False)):
            self.assertEqual(bool(read_screen.news(before, [now])), new, now)
        self.assertEqual(read_screen.news([], ["Saved", "ok"]), ["Saved"])

    def test_a_line_is_cut_at_a_wide_gap_and_at_a_buttons_edge(self):
        line = [("Notify", (10, 10, 60, 20)), ("Favorite", (90, 10, 70, 20)), ("Share", (300, 10, 50, 20)), ("it", (355, 10, 15, 20)), ("-", (600, 10, 9, 20))]
        self.assertEqual([text for text, _ in read_screen.pieces([line], [(0, 0, 80, 40, None), (82, 0, 170, 40, None)])], ["Notify", "Favorite", "Share it"])
        self.assertEqual([text for text, _ in read_screen.pieces([[("設", (0, 0, 20, 20)), ("定", (21, 0, 20, 20))]], [])], ["設定"])

    def test_the_same_thing_is_found_again(self):
        thing = lambda name, x, y: {"kind": "words", "name": name, "x": x, "y": y}  # noqa: E731
        now = [thing("Home", 500, 300), thing("Moments", 20, 160), thing("no words, blue", 470, 240), thing("no words", 900, 50)]
        self.assertIs(read_screen.again(thing("Home", 20, 100), now), now[0])  # wherever it went
        self.assertIs(read_screen.again(thing("no words, dark blue", 465, 250), now), now[2])  # it lights up under the mouse
        self.assertIsNone(read_screen.again(thing("no words", 700, 50), now))
        self.assertIsNone(read_screen.again(thing("Chat", 20, 160), now))


class WhatsNew(unittest.TestCase):
    """While a game is played only what's new is told: a list Gemini has is brought up to date with a newer reading, and a thing keeps its number."""

    def setUp(self):
        self.told = {1: self.at("Fly the kite E", 100, 100), 2: self.at("Score 12", 800, 20), 3: self.at("Shop", 100, 300), 4: self.at("no words, blue", 900, 500, "button"),
                     5: {"kind": "button", "name": "Close", "x": 990, "y": 5, "rect": (0, 0, 1, 1)}}

    @staticmethod
    def at(name, x, y, kind="words"):
        return {"kind": kind, "name": name, "x": x, "y": y, "rect": (2 * x, y, 2 * x + 9 * len(name), y + 24), "read": (4, b"")}

    def test_nothing_new(self):
        now, new, lost = read_screen.compared(self.told, [self.at("Shop", 101, 300), self.at("Fly the kite E", 100, 101), self.at("Score 12", 800, 20), self.at("no words, blue", 902, 499, "button")])
        self.assertEqual((new, lost, sorted(now)), ([], set(), [1, 2, 3, 4, 5]))
        self.assertEqual((now[1]["y"], now[3]["x"], now[5]["name"]), (101, 101, "Close"))  # where they are now, and Windows' own button as it was

    def test_other_words_in_its_place_keep_its_number(self):
        for name in ("Pull S", "Fly the kite higher and higher E"):  # shorter and longer
            now, new, lost = read_screen.compared(self.told, [self.at(name, 100, 100), self.at("Score 13", 800, 20)])
            self.assertEqual((sorted(new), now[1]["name"], now[2]["name"]), ([1, 2], name, "Score 13"))
            self.assertEqual(lost, {3, 4})

    def test_what_wasnt_there_gets_a_number_of_its_own(self):
        now, new, _ = read_screen.compared(self.told, [*list(self.told.values())[:4], self.at("Level 11", 400, 700), self.at("no words, red", 700, 500, "button")])
        self.assertEqual(([now[n]["name"] for n in new], new), (["Level 11", "no words, red"], [6, 7]))

    def test_a_misread_letter_is_nothing_new(self):
        _, new, lost = read_screen.compared(self.told, [self.at("Fly the kitc E", 100, 100), self.at("Score 12", 800, 20), self.at("Shop", 100, 300), self.at("no words, blue", 900, 500, "button")])
        self.assertEqual((new, lost), ([], set()))

    def test_two_of_the_same_name_keep_their_places(self):
        told = {1: self.at("Buy", 100, 100), 2: self.at("Buy", 100, 500)}
        now, new, _ = read_screen.compared(told, [self.at("Buy", 100, 502), self.at("Buy", 100, 99)])
        self.assertEqual((new, now[1]["y"], now[2]["y"]), ([], 99, 502))


class Slow(unittest.TestCase):
    def test_a_smaller_picture_keeps_thin_lines(self):
        black, white = b"\0\0\0\xff", b"\xff" * 4
        thin = (black + white * 3) * 4  # every fourth pixel across is black
        self.assertEqual(read_screen.softer(thin * 4, 16, 4, 2), ((b"\x7f\x7f\x7f\xff" + white) * 4 * 2, 8, 2))
        self.assertEqual(read_screen.softer(thin * 5, 16, 5, 1), (thin * 5, 16, 5))
        self.assertEqual(read_screen.softer(b"\5" * 4 * 17 * 5, 17, 5, 3)[1:], (5, 1))

    def reads(self, took, picture=(1000, 600), scale=3):
        """The sizes that were read, and where a word was said to be, with a reader that takes so many seconds for each picture, one after the other."""
        sizes, clock = [], [0.0]

        class Late:
            most = 10000

            def read(self, pixels, width, height):
                clock[0] += took[len(sizes)]
                sizes.append((width, height))
                return [[("Home", (10.0, 20.0, 30.0, 8.0))]]
        reader, places = read_screen.Reader(), []
        with patch.object(read_screen, "Engine", Late), patch.object(read_screen, "scale", return_value=scale), patch.object(read_screen.time, "time", side_effect=lambda: clock[0]):
            for n in range(len(took)):
                wide, high = picture[n] if isinstance(picture, list) else picture
                job = reader.start(b"\1\2\3\4" * wide * high, wide, high)
                places.append(job.over.wait(5) and job.lines[0][0][1])
        return sizes, places

    def test_on_a_slow_pc_the_next_picture_is_smaller_and_places_stay_right(self):
        sizes, places = self.reads([1.6, 1.4, 1.4, .5, .5])
        self.assertEqual(sizes, [(1000, 600)] * 3 + [(500, 300)] * 2)
        self.assertEqual(places[2:4], [(10, 20, 30, 8), (20, 40, 60, 16)])

    def test_letters_of_the_usual_size_are_never_made_smaller(self):
        """Measured on a screen at 100%: of 46 words 17 are left when every second pixel is read, none at every third. On a slow PC the words come with the next reading then."""
        self.assertEqual({size for size in self.reads([5, 5, 5, 5, 5], scale=1)[0]}, {(1000, 600)})
        self.assertEqual(self.reads([5, 5, 5, 5, 5], scale=2)[0][-1], (500, 300))
        for dots, times in ((96, 1), (144, 1), (191, 1), (192, 2), (240, 2), (288, 3), (0, 1)):
            with patch.object(read_screen.user32, "GetDpiForSystem", return_value=dots):
                self.assertEqual(read_screen.scale(), times)

    def test_the_first_read_loads_the_reader_and_says_nothing_about_the_pc(self):
        self.assertEqual({size for size in self.reads([3, .2, .2])[0]}, {(1000, 600)})
        sizes, _ = self.reads([.02, 3, 1.4, .2], [(120, 60)] + [(1000, 600)] * 3)  # a small picture first, then the first window
        self.assertEqual({size for size in sizes[1:]}, {(1000, 600)})

    def test_one_slow_moment_doesnt_make_everything_after_it_hard_to_read(self):
        """Real: a browser was starting. From then on every second pixel was read, after the next such moment every third, and most words were missing until urPal was started again."""
        self.assertEqual({size for size in self.reads([.2, .2, 2, .2, .2, 2, 2, .2, .2])[0]}, {(1000, 600)})

    def test_a_pc_that_gets_quick_again_reads_every_pixel_again(self):
        self.assertEqual(self.reads([.2, 2, 2, 2, .05, .2, .2])[0][-1], (1000, 600))

    def test_a_small_part_is_read_whole_on_any_pc(self):
        self.assertEqual(self.reads([2, 2, 2, .01], [(1000, 600)] * 3 + [(120, 60)])[0][-1], (120, 60))


class InTheApp(unittest.TestCase):
    """urPal's own steps in such a window."""

    def setUp(self):
        self.screen, self.clicks, self.changes, self.covered = Screen(self, *GAME), [], True, []
        self.lines = [[("Home", (60, 184, 78, 26))], [("Moments", (60, 264, 128, 26))], [("Grow", (560, 128, 130, 60)), ("a", (706, 128, 30, 60)), ("Secret", (750, 128, 170, 60)), ("Egg", (940, 128, 110, 60))],
                      [("Notify", (612, 454, 74, 24)), ("Favorite", (826, 454, 88, 24))]]

        def start(pixels, width, height):
            job = read_screen.Job()
            job.lines = self.lines
            job.over.set()
            return job

        def click(where, x, y, name, double, emit, prompt, **more):
            self.clicks.append((x, y, name, more))
            agent.TASK.judged, agent.TASK.new_page = self.changes, False
            return {"ok": True} if self.changes else {"ok": True, "check": agent.NO_CHANGE}
        user32 = desktop_apps.user32
        for p in (patch.object(read_screen.READER, "start", side_effect=start), patch.object(agent, "click_in_window", side_effect=click), patch.object(agent, "visible_controls", side_effect=lambda h: self.listed),
                  patch.object(agent, "window_sample", return_value=b"look"), patch.object(agent, "log_line"), patch.object(agent, "on_show", return_value=True), patch.object(live_mode, "is_browser", return_value=False),
                  patch.object(live_mode.Task, "title", side_effect=lambda *a: self.title), patch.object(live_mode, "front_window", return_value=7), patch.object(live_mode, "usable", return_value=True),
                  patch.object(desktop_apps, "visible_rect", return_value=(0, 0, WIDE, HIGH)), patch.object(live_mode, "shown", side_effect=lambda h, x, y: not any(a <= x < c and b <= y < d for a, b, c, d in self.covered)),
                  patch.object(user32, "WindowFromPoint", return_value=7), patch.object(user32, "GetAncestor", return_value=7), patch.object(user32, "IsHungAppWindow", return_value=0),
                  patch.object(live_mode.ui_tree, "focus_info", return_value=None), patch.object(live_mode, "program_of", return_value="game.exe"), patch.object(desktop_apps, "_capture", return_value=(b"picture", False))):
            p.start()
            self.addCleanup(p.stop)
        self.listed, self.title = [], "Game"
        self.task = self.new()
        self.addCleanup(setattr, agent.TASK, "judged", None)

    def test_a_thing_without_words_is_named_before_it_is_pressed(self):
        """Real: two icons without a word were pressed in a game, and nobody had said what they are. One that sends or deletes would have gone through without its card."""
        number = self.number(self.task.listing(), "? (blue)")
        x, y = 475, 340
        for name in ("no words, blue", "icon", "button", "blue button", "", "white icon at 475, 340"):
            with self.subTest(name=name):
                said = self.click(mark=number, name=name)
                self.assertEqual((said["ok"], self.clicks), (False, []))
                self.assertIn("what does pressing it do?", said["error"])
        self.assertIn(f"number {number} has no words", self.click(mark=number, name="icon")["error"])
        self.assertIn("what does pressing it do?", self.click(name="icon", x=x, y=y)["error"])  # by its spot too
        self.assertIn("what does pressing it do?", self.click(name="button", x=300, y=900)["error"])  # and where nothing at all was read
        for name in ("settings", "unknown", "papierkorb"):
            with self.subTest(name=name):
                self.assertTrue(self.click(mark=number, name=name)["ok"])
                self.assertEqual(self.clicks[0][2], name)
        self.click(mark=number, name="Delete account")
        self.assertTrue(agent.risky_click(self.clicks[0][2]))  # what the card goes by
        self.assertTrue(self.click(mark=self.number(self.task.listing(), '"Home"'), name="Home")["ok"])  # with words of its own nothing changes

    def test_the_user_may_call_it_by_its_colour(self):
        self.task = self.new("click the blue button please")
        number = self.number(self.task.listing(), "? (blue)")
        self.assertTrue(self.click(mark=number, name="blue button")["ok"])
        self.assertTrue(self.click(mark=number, name="the blue button")["ok"])
        self.assertFalse(self.click(mark=number, name="icon")["ok"])

    def new(self, said="click play"):
        task = in_game(said, emit=lambda *a, **k: None, marks=[], bare={}, lock=live_mode.threading.Lock(), ranges={}, boxes_held=set(), links={}, numbers=None)
        return task

    def number(self, screen, thing):
        return next(int(line.split(":")[0]) for line in screen.splitlines() if thing in line)

    def near(self, spot, wanted):
        self.assertLessEqual(max(abs(spot[0] - wanted[0]), abs(spot[1] - wanted[1])), 1, (spot, wanted))

    def click(self, **args):
        self.clicks.clear()
        return self.task.click("Game", args)

    def test_the_list_says_what_is_there_and_that_it_was_read(self):
        screen = self.task.listing()
        for line in ('words "Home" at 62,197', 'button ? (blue) at 47', 'button "Notify" at', 'icon ? at'):
            self.assertIn(line, screen)
        self.assertIn(live_mode.READ_OFF, screen)
        self.assertEqual(self.task.ahead_picture[2], b"picture")  # Gemini's picture was taken while the words were read
        with patch.object(desktop_apps, "_capture") as again:
            self.assertEqual(self.task.picture(), b"picture")
        again.assert_not_called()

    def test_any_other_window_isnt_read(self):
        rect = (0, 300, 80, 330)
        self.listed = [{"kind": "button", "name": "Save", "rect": rect, "x": 25, "y": 315, "enabled": True}]
        with patch.object(read_screen, "read") as read:
            self.assertNotIn(live_mode.READ_OFF, self.task.listing())
        read.assert_not_called()

    def test_what_another_window_covers_isnt_told_and_a_key_on_the_screen_is_hidden(self):
        self.covered = [(0, 240, 400, 330)]
        self.lines[0][0] = ("sk-" + "a1B2" * 8, (60, 184, 300, 26))
        screen = self.task.listing()
        self.assertNotIn("Moments", screen)
        self.assertNotIn("sk-", screen)
        self.assertIn("(hidden)", screen)

    def test_urpals_own_words_are_left_out_when_they_show(self):
        for shows in (True, False):  # it's hidden from copies of the screen, unless the user wants it in recordings
            with patch.object(desktop_apps.user32, "GetAncestor", return_value=99), patch.object(desktop_apps, "urpal_at", side_effect=lambda x, y: y < 220), patch.object(read_screen, "in_copies", return_value=shows):
                self.assertEqual("Home" in self.task.listing(), not shows)
            self.assertIn("Moments", self.task.listing())

    def test_whether_a_window_is_in_copies_of_the_screen(self):
        for says, there in ((0, True), (0x11, False), (1, False)):
            def affinity(hwnd, out, says=says):
                out._obj.value = says
                return 1
            with patch.object(read_screen.user32, "GetWindowDisplayAffinity", side_effect=affinity):
                self.assertEqual(read_screen.in_copies(5), there, says)

    def test_a_window_with_a_private_title_isnt_read(self):
        self.title = "my passwords.txt"
        with patch.object(read_screen, "read") as read:
            self.task.listing()
        read.assert_not_called()

    def test_a_click_by_number_is_on_its_very_middle(self):
        number = self.number(self.task.listing(), "? (blue)")
        self.assertTrue(self.click(mark=number, name="Play")["ok"])
        x, y, name, more = self.clicks[0]
        self.near((x, y), (475, 340))
        self.assertEqual((name, more["by_eye"], more["bare"]), ("Play", True, True))
        self.click(mark=self.number(self.task.listing(), '"Home"'), name="Home")
        self.assertEqual(self.clicks[0][:3], (62, 197, "Home"))

    def test_the_name_has_to_fit_when_it_has_words(self):
        number = self.number(self.task.listing(), '"Home"')
        self.assertIn("not 'Settings'", self.click(mark=number, name="Settings")["error"])
        self.assertEqual(self.clicks, [])

    def test_a_click_by_eye_goes_to_the_thing_with_that_name(self):
        self.assertTrue(self.click(name="Notify", x=400, y=520)["ok"])  # 55 too low
        self.near(self.clicks[0][:2], (412, 465))
        self.assertEqual(self.clicks[0][2], "Notify")
        self.assertTrue(self.click(mark=22, name="Moments")["ok"])  # a number from no list: the first step of a spoken task
        self.assertEqual(self.clicks[0][:3], (78, 277, "Moments"))

    def test_a_cell_is_called_by_its_row_and_its_column(self):
        """Real (Dec 28): a free hour in a table was called by its day and its hour, and the click was refused: "there is 'free', not that"."""
        def cell(words, x, y, wide=90):
            return [(words, (x, y, wide, 26))]
        self.lines += [cell("Saturday", 400, 560), cell("Sunday", 600, 560), cell("19-20", 200, 640), cell("taken", 400, 640), cell("free", 600, 640), cell("20-21", 200, 720), cell("free", 400, 720), cell("taken", 600, 720)]
        spot = {"x": 278, "y": 733}
        for name in ("Saturday 20-21", "20-21, Saturday", "free 20-21"):
            self.assertTrue(self.click(name=name, **spot)["ok"], name)
            self.near(self.clicks[-1][:2], (278, 733))
            self.assertEqual(self.clicks[-1][2], "free")  # what's written on it decides whether it needs a card
        for name, heads in (("Sunday 20-21", ""), ("Saturday 19-20", ""), ("Lauantai 20-21", "' in line with '20-21"), ("oranges 20-21", "' in line with '20-21")):  # another column, another row, words nobody can place
            self.assertIn(f"there is 'free{heads}', not '{name}'", self.click(name=name, **spot)["error"])
            self.assertEqual(self.clicks, [])

    def test_a_head_alone_isnt_the_cell_beside_it(self):
        def item(name, x, y, wide=80):
            return {"kind": "button", "name": name, "x": x + wide // 2, "y": y + 13, "rect": (x, y, x + wide, y + 26)}
        save, cancel, head = item("Save", 100, 720), item("Cancel", 800, 720), item("Files", 790, 640, 120)
        self.assertEqual((["Save"], False), live_mode.by_its_heads("Save", cancel, [save, cancel, head]))
        self.assertEqual((["Save", "Files"], True), live_mode.by_its_heads("Files, Save", cancel, [save, cancel, head]))
        self.assertEqual(([], False), live_mode.by_its_heads("Files, Save", cancel, [save, cancel, item("Files", 100, 640)]))  # above another one
        self.assertEqual((["20-21"], True), live_mode.by_its_heads("free 20-21", item("free", 800, 720), [item("20", 100, 640), item("20-21", 100, 720)]))

    def test_play_isnt_clicked_on_the_games_title(self):
        told = self.click(name="Play", x=480, y=170)["error"]
        self.assertEqual(self.clicks, [])
        self.assertIn("there is 'Grow a Secret Egg', not 'Play'", told)
        self.assertTrue(self.click(name="Play", x=440, y=350)["ok"])  # on the blue button, though not its middle
        self.near(self.clicks[0][:2], (475, 340))

    def test_where_nothing_was_read_its_clicked_by_eye_without_a_close_up(self):
        with patch.object(live_mode.Task, "nothing_there", return_value=False):
            self.assertTrue(self.click(name="the dragon", x=700, y=700)["ok"])
        self.assertEqual(self.clicks[0][:3], (700, 700, "the dragon"))
        with patch.object(live_mode.Task, "nothing_there", return_value=False):
            with patch.object(live_mode.Task, "close_up", return_value={"closeup": b""}):
                self.assertIn("closeup", self.click(name="Delete", x=700, y=800))  # what can't be taken back is looked at first, as ever

    def test_what_sends_pays_or_deletes_is_told_by_its_name_or_by_geminis(self):
        self.lines[3][0] = ("Delete", (612, 454, 74, 24))
        number = self.number(self.task.listing(), '"Delete"')
        self.click(mark=number, name="Delete")
        self.assertTrue(agent.risky_click(self.clicks[0][2]))
        self.click(mark=self.number(self.task.listing(), "? (blue)"), name="Buy")
        self.assertEqual(self.clicks[0][2], "Buy")
        self.assertTrue(agent.risky_click("Buy"))
        self.click(mark=self.number(self.task.listing(), "? (blue)"), name="Senden", final=True)
        self.assertTrue(self.clicks[0][3]["says_final"])
        refused = self.task.click_several("Game", [{"mark": 2, "name": "Home"}, {"mark": self.number(self.task.listing(), "? (blue)"), "name": "Buy"}])
        self.assertIn("final button", refused["error"])

    def test_a_misread_letter_doesnt_get_past_the_card(self):
        for read, name in (("Dclete", "delete"), ("Purchasc now", "purchase now"), ("Delete all", "Delete all"), ("Favorite", "Favorite"), ("Black", "Black"), ("Most played", "Most played")):
            self.assertEqual(live_mode.mended(read), name)
        self.lines[3][0] = ("Dclete", (612, 454, 74, 24))
        self.click(mark=self.number(self.task.listing(), '"delete"'), name="Dclete")
        self.assertTrue(agent.risky_click(self.clicks[0][2]))

    def test_a_thing_that_moved_is_clicked_where_it_is_now_and_one_thats_gone_isnt(self):
        number = self.number(self.task.listing(), '"Home"')
        self.screen.show(("text", 460, 580, 30, "Home"), *GAME[1:])
        self.lines[0] = [("Home", (460, 584, 78, 26))]
        self.click(mark=number, name="Home")
        self.assertEqual(self.clicks[0][:2], (312, 597))
        self.screen.show(*GAME[1:])
        self.lines.pop(0)
        self.assertIn("isn't there any more", self.click(mark=number, name="Home")["error"])
        self.assertEqual(self.clicks, [])

    def test_a_click_that_changes_nothing_twice_ends_it(self):
        self.changes = False
        with patch.object(agent, "screen_moved", return_value=False):
            number = self.number(self.task.listing(), "? (blue)")
            self.assertEqual(self.click(mark=number, name="Play")["check"], live_mode.NO_REACTION)
            self.assertEqual(self.click(mark=number, name="Play")["check"], live_mode.DID_NOTHING)

    def misread(self, *said):
        """"rain" is on the screen and gets read as "ram"; said: what it's read as by itself, bigger."""
        self.lines, said = [[("ram", (300, 500, 60, 24))], [("lake", (420, 500, 60, 24))], [("Home", (60, 184, 78, 26))]], list(said)

        def start(pixels, width, height):
            job, small = read_screen.Job(), width < WIDE // 2
            self.sizes += [(width, height)] if small else []
            job.lines = [[(said[min(len(self.sizes), len(said)) - 1], (10, 10, 60, 24))]] if small else self.lines
            job.over.set()
            return job
        self.sizes = []
        p = patch.object(read_screen.READER, "start", side_effect=start)
        p.start()
        self.addCleanup(p.stop)

    def test_a_misread_word_is_read_closer_before_a_click_is_turned_down(self):
        """Real: "rain" on a strip of clips was read as "ram". The click on it was turned down two times, and the keys after it went to another clip."""
        self.misread("rain")
        for how in ({"mark": self.number(self.task.listing(), '"ram"')}, {"x": 206, "y": 512}, {}):
            with self.subTest(how=how):
                self.sizes.clear()
                self.assertTrue(self.click(name="rain", **how)["ok"], how)
                self.assertEqual((self.clicks[0][2], len(self.clicks)), ("rain", 1))
                self.near(self.clicks[0][:2], (206, 512))
                self.assertEqual(len(self.sizes), 1)

    def test_one_that_is_read_right_only_at_three_times_its_size(self):
        self.misread("ram", "rain")
        self.assertTrue(self.click(name="rain", x=206, y=512)["ok"])
        self.assertEqual(self.sizes[1][0], self.sizes[0][0] // 2 * 3)

    def test_what_says_something_else_closer_too_isnt_clicked(self):
        for closer in ("ram", "main", ""):
            with self.subTest(closer=closer):
                self.misread(closer)
                self.assertFalse(self.click(name="rain", x=206, y=512)["ok"])
                self.assertFalse(self.click(name="rain", mark=self.number(self.task.listing(), '"ram"'))["ok"])
                self.assertEqual(self.clicks, [])

    def test_a_name_read_right_is_never_read_closer(self):
        self.misread("rain")
        self.assertTrue(self.click(name="lake", x=281, y=512)["ok"])
        self.assertTrue(self.click(name="ram", x=206, y=512)["ok"])
        self.assertEqual(self.sizes, [])

    def answered(self, *lines):
        """A click that changes next to nothing: only these small words come up."""
        self.changes, was = False, agent.click_in_window.side_effect

        def click(*a, **more):
            result = was(*a, **more)
            self.lines = [*self.lines, *([(line, (60, 600 + 30 * n, 300, 20))] for n, line in enumerate(lines))]
            self.screen.show(*GAME, ("text", 60, 600 + len(self.clicks), 20, "words"))
            return result
        agent.click_in_window.side_effect = click

    def test_a_small_message_after_a_click_is_no_nothing(self):
        """Real: "Not saved, the level is still moving" had come up below the button, and Gemini was told that nothing on the screen changed and not to click it again."""
        self.task.listing()
        self.answered("Not saved, the level is still moving")
        with patch.object(agent, "screen_moved", return_value=False):
            said = self.click(name="Home")
        self.assertNotIn("check", said)
        self.assertIn("'Not saved, the level is still moving'", said["told"])
        self.assertEqual((len(self.clicks), agent.TASK.judged), (1, True))  # nothing beside it is tried

    def test_a_number_that_ran_on_is_no_answer(self):
        self.task.listing()
        self.answered("1:52", "Hame")
        with patch.object(agent, "screen_moved", return_value=False):
            self.assertIn("check", self.click(name="Home"))

    def test_two_of_one_name_need_a_number(self):
        self.lines.append([("Home", (60, 700, 78, 26))])
        self.assertEqual(self.click(name="Home")["error"], live_mode.READ_SEVERAL.format(label="Home"))
        self.assertTrue(self.click(name="Home", x=60, y=690)["ok"])
        self.assertEqual(self.clicks[0][:2], (62, 713))

    def test_two_of_one_name_with_another_number_before_them(self):
        """Real (Dec 28): a list of saved games, "3" and "empty" read apart, was refused as two things with that name."""
        for top, number, word in ((500, "3", "empty"), (560, "4", "Cave, turn 9"), (620, "5", "empty")):
            self.lines += [[(number, (560, top, 14, 26))], [(word, (620, top, 80, 26))]]
        self.assertTrue(self.click(name="5 empty")["ok"])
        first = self.clicks[-1]
        self.assertTrue(self.click(name="3 empty")["ok"])
        self.assertLess(self.clicks[-1][1], first[1])
        self.assertEqual(self.click(name="empty")["error"], live_mode.READ_SEVERAL.format(label="empty"))
        self.assertEqual(self.click(name="4 empty")["ok"], False)

    def test_a_box_is_found_by_the_words_in_it(self):
        self.near(self.task.read_box("Notify", []), (412, 465))
        self.assertIsNone(self.task.read_box("Search", []))
        self.listed = [{"kind": "button", "name": "Save", "rect": (0, 300, 80, 330), "x": 25, "y": 315}]
        self.assertIsNone(self.task.read_box("Notify", self.listed))

    def test_when_the_screen_cant_be_read_its_as_before(self):
        with patch.object(read_screen, "read", side_effect=OSError("no")), patch.object(live_mode.Task, "nothing_there", return_value=False):
            self.assertIn("nothing listed", self.task.listing())
            self.assertTrue(self.click(name="Play", x=460, y=240)["ok"])
        self.assertEqual(self.clicks[0][:2], (460, 240))

    def test_several_clicks_at_once(self):
        screen = self.task.listing()
        with patch.object(live_mode, "is_calculator", return_value=False):
            result = self.task.click_several("Game", [{"mark": self.number(screen, '"Home"'), "name": "Home"}, {"mark": self.number(screen, "? (blue)"), "name": "the blue one"}])
        self.assertTrue(result["ok"], result)
        self.near(self.clicks[0][:2], (62, 197))
        self.near(self.clicks[1][:2], (475, 340))



class APageThatIsADrawing(InTheApp):
    """The same in a browser, when the page draws everything by itself. Real: a board of orders and a jumping game there listed nothing, and were gone at by eye, a close-up for each click."""

    def setUp(self):
        super().setUp()
        for p in (patch.object(live_mode, "is_browser", return_value=True), patch.object(ui_tree, "names_at", return_value=[])):  # a real window at that spot of the screen isn't this page
            p.start()
            self.addCleanup(p.stop)
        self.listed = self.page()

    def page(self, *more, drawing=(0, 30, WIDE, HIGH), name=""):
        thing = lambda kind, name, rect: {"kind": kind, "name": name, "rect": rect, "x": (rect[0] + rect[2]) * 500 // WIDE, "y": (rect[1] + rect[3]) * 500 // HIGH, "enabled": True}  # noqa: E731
        return [thing("button", "Reload", (60, 4, 90, 26)), thing("textbox", "Address and search bar", (100, 4, 900, 26)), thing("document", "Orders", (0, 30, WIDE, HIGH)),
                *([thing("image" if name else ui_tree.DRAWING, name, drawing)] if drawing else []), *(thing(*one) for one in more)]

    def test_any_other_window_isnt_read(self):
        links = [("link", f"Story {n}", (10, 100 + 20 * n, 300, 115 + 20 * n)) for n in range(20)]
        with patch.object(read_screen, "read") as read, patch.object(ui_tree, "picture_at", return_value=None):
            for self.listed in (self.page(*links), self.page(*links, drawing=None), self.page(("text", "Loading", (10, 100, 90, 120)), drawing=None), self.page(drawing=(0, 30, 300, 300)),
                                self.page(name="A hill", drawing=(0, 80, WIDE, 30 + (HIGH - 30) // 3)), self.page(drawing=None)):
                self.assertNotIn(live_mode.READ_OFF, self.task.listing())
                self.assertFalse(self.task.lists_nothing())
        read.assert_not_called()

    def test_the_browsers_own_buttons_arent_in_the_list(self):
        self.lines.append([("Bookmarks", (300, 6, 90, 20))])
        screen = self.task.listing()
        self.assertIn('words "Home"', screen)
        for name in ("Bookmarks", "Reload", "Address"):
            self.assertNotIn(name, screen)

    def test_a_drawing_that_isnt_listed_is_found_where_it_is(self):
        self.listed = self.page(drawing=None)
        with patch.object(ui_tree, "picture_at", return_value=(0, 30, WIDE, HIGH)):
            self.assertIn('words "Home"', self.task.listing())
            self.assertTrue(self.task.lists_nothing())

    def test_a_box_is_found_by_the_words_in_it(self):
        self.task.listing()
        self.near(self.task.read_box("Notify", self.listed), (412, 465))
        self.assertIsNone(self.task.read_box("Search", self.listed))

    def test_a_box_that_the_page_draws_itself_is_typed_into(self):
        """Real: a game drawn on a page asked for a name at its end. "No text box near that spot took the cursor", 3 s, and the score was saved under the name of whoever had played before."""
        page, typed = {"name": "otter", "takes": True}, []

        def show():
            self.screen.show(("text", 60, 312, 28, "Name"), ("box", 200, 300, 600, 360, DARK, 8), ("text", 220, 312, 28, page["name"]), ("box", 640, 300, 900, 360, BLUE, 8), ("text", 700, 312, 28, "Save score"))
            self.lines[:] = [[("Name", (60, 316, 74, 24)), *([(page["name"], (220, 316, 14 * len(page["name"]), 24))] if page["name"] else []), ("Save", (700, 316, 60, 24)), ("score", (768, 316, 66, 24))]]

        def letters(hwnd, text, seconds):
            typed.append(text)
            if page["takes"]:
                page["name"] = (page["name"] if len(typed) > 1 else "") + text  # the click picked what was in it
                show()
            return True

        def reads(rect, text):
            self.assertTrue(200 <= rect[0] < rect[2] <= 600 and 300 <= rect[1] < rect[3] <= 360, rect)
            return page["name"]
        show()
        screen = self.task.listing()
        self.assertIn('button "otter" at 2', screen)
        clicked = []
        with patch.object(desktop_apps, "click", side_effect=lambda hwnd, x, y: clicked.append((x, y)) or {"ok": True}), patch.object(desktop_apps, "bring_to_front", return_value=True), \
                patch.object(desktop_apps, "type_letters", side_effect=letters), patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=False), patch.object(live_mode.drawn_box, "reads", side_effect=reads), \
                patch.object(agent.answer_memory, "record_action"), patch.object(live_mode.drawn_box, "SHOWS", .05), \
                patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x * WIDE // 1000, y * HIGH // 1000)):
            def name(into, text="tern"):
                typed.clear()
                at = self.task.read_box(into, self.listed)
                return self.task.type_in_drawn(into, at, self.task.drawn_field(at), text, False, lambda held, one_line: "replace")
            result, _ = name("Name")
            self.assertEqual((result["ok"], result["verified"], result["check"]), (True, True, "The box reads 'tern' now."))
            self.assertEqual((typed, len(clicked)), (["t", "ern"], 1))
            self.assertTrue(125 < clicked[0][0] < 375 and 300 < clicked[0][1] < 360, clicked)  # in the box, behind its word
            self.task.listing()
            result, _ = name("Save score")  # that's a button: nobody types into it
            self.assertEqual((result["ok"], typed, len(clicked)), (False, [], 1))
            self.assertIn("may be a button", result["error"])
            page["takes"] = False
            result, _ = name("Name")
            self.assertEqual((result["ok"], typed), (False, ["t"]))
            self.assertIn("'t' was typed first, and it didn't show up", result["error"])

    def test_with_a_few_buttons_of_the_page_both_are_there(self):
        self.task.unsure_told = set()
        self.listed = self.page(("button", "Full screen", (900, 700, 990, 730)))
        screen = self.task.listing()
        self.assertIn('button "Full screen"', screen)
        self.assertIn('words "Moments"', screen)
        self.assertFalse(self.task.lists_nothing())  # what holds only in a game doesn't here
        self.assertTrue(self.click(name="Moments", x=80, y=280)["ok"])
        self.assertEqual(self.clicks[0][2], "Moments")
        said = self.click(name="Full screen", x=590, y=715, final=False)
        self.assertTrue(said["ok"], said)
        self.assertEqual(self.clicks[0][2], "Full screen")

    def test_a_click_in_it_waits_for_no_other_page(self):
        """Real: a board that's drawn answered each click at once, and 1.2 s more were waited for a page a link might open. A drawing has none."""
        self.task.unsure_told = set()
        self.listed = self.page(("button", "Full screen", (900, 700, 990, 730)), drawing=(0, 30, WIDE, 690))
        self.task.listing()

        def waited(judged, title=None, **click):
            self.assertTrue(self.click(**click)["ok"])
            agent.TASK.judged, self.task.unchecked, began = judged, None, time.time()
            with patch.multiple(live_mode, CLICK_WATCH=0.3, LINK_WATCH=0.4, PAGE_DRAW=0.05), patch.object(agent, "wants_download", return_value=False), \
                 patch.object(agent, "unwanted_download", return_value=None):
                self.assertIsNone(self.task.after_click(began, title or self.title))
            return time.time() - began
        spot = {"name": "Moments", "x": 80, "y": 280}
        for judged in (True, None):  # its picture changed, or never stands still (a game)
            self.assertLess(waited(judged, **spot), 0.15)
            self.assertTrue(self.task.unchecked)  # what it may have started to download is still looked for
        self.assertGreater(waited(False, **spot), 0.25)  # nothing showed yet: as long as ever
        self.assertGreater(waited(True, name="Full screen", x=590, y=715, final=False), 0.25)  # beside the drawing the page is one like any other

    def test_drawing_with_a_tool_and_a_drawn_page_dont_mix_up(self):
        """Real: both kept what they know under the same name, and after the first stroke in Paint every step broke."""
        self.task.listing()
        self.task.drawn = None
        self.assertTrue(self.task.drawn_at())
        self.task.drawn = 7, self.task.done, [(1, 1), (9, 9)], ""
        self.task.listing()
        self.assertEqual(self.task.drawn[0], 7)

    def test_it_isnt_loaded_again_for_having_no_words(self):
        self.task.listing()
        self.task.waits = 1
        with patch.object(live_mode.Task, "open_again", return_value=""), patch.object(live_mode.Task, "only_looking", return_value=True), patch.object(live_mode.Task, "act") as act, \
             patch.object(ui_tree, "document_url", return_value="file:///C:/board.html"), patch.object(ui_tree, "document_text", return_value=""):
            self.assertNotIn("check", self.task.after_wait({"ok": True, "screen": "stopped changing"}))
        act.assert_not_called()

    def test_it_is_asked_for_each_step(self):
        with patch.object(agent, "visible_controls", return_value=self.listed) as asked:
            for _ in range(6):
                self.task.listed(just_now=True)
        self.assertEqual(asked.call_count, 6)  # it may get buttons of its own at any time


class TheWholeTask(FastSetup):
    """A task from the first word to the answer, in a window that lists nothing."""

    def setUp(self):
        super().setUp()
        self.screen, self.lines, self.controls = Screen(self, *GAME), [[("Home", (60, 184, 78, 26))], [("Switch", (60, 264, 60, 26)), ("accounts", (126, 264, 80, 26))]], []
        user32 = desktop_apps.user32

        def start(pixels, width, height):
            job = read_screen.Job()
            job.lines = self.lines
            job.over.set()
            return job

        def click(where, x, y, name, *a, **more):
            self.clicks.append((x, y, name))
            agent.TASK.judged, agent.TASK.new_page = True, True
            self.lines = [[("Account", (60, 184, 90, 26)), ("switcher", (156, 184, 90, 26))], [("R11", (60, 264, 60, 26))]]
            self.screen.show(("text", 60, 180, 30, "Account switcher"), ("text", 60, 260, 30, "R11"))
            return {"ok": True}
        for p in (patch.object(read_screen.READER, "start", side_effect=start), patch.object(agent, "click_in_window", side_effect=click), patch.object(live_mode, "is_browser", return_value=False),
                  patch.object(live_mode, "front_window", return_value=WINDOW), patch.object(desktop_apps, "visible_rect", return_value=(0, 0, WIDE, HIGH)), patch.object(live_mode, "shown", return_value=True),
                  patch.object(user32, "WindowFromPoint", return_value=WINDOW), patch.object(user32, "GetAncestor", return_value=WINDOW), patch.object(live_mode.small_ask, "about", return_value={"to_know": False})):
            self.start(p)

    def test_a_click_by_name_and_a_done_that_has_to_be_shown(self):
        claim = "I have switched to the R11 account for you."
        live = self.fast("switch account", [call("click", mark=22, name="Switch accounts"), call("done", reply=claim, missing=False, seen="nothing"), call("done", reply=claim, missing=False, seen="R11")])
        self.assertEqual([c[2] for c in self.clicks], ["Switch accounts"])  # the number was made up, the name is there
        told = [r["response"] for said in live.answers for r in said]
        self.assertTrue(told[0]["ok"], told[0])
        self.assertIn(live_mode.READ_OFF, json.dumps(told[0], ensure_ascii=False).replace('\\"', '"'))
        self.assertIn("New on the screen since then: 'Account switcher', 'R11'.", told[1]["error"])
        self.assertTrue(self.finished[-1].startswith(claim))
        self.assertNotIn(live_mode.NOT_SEEN.strip(), self.finished[-1])

    def test_what_nothing_shows_is_told_to_the_user(self):
        claim = "I have switched to another account."
        done = call("done", reply=claim, missing=False, seen="nothing")
        self.fast("switch account", [call("click", mark=2, name="Switch accounts"), done, done])
        self.assertIn(live_mode.NOT_SEEN.strip(), self.finished[-1])

    def test_what_the_app_says_itself_is_told_to_the_user_then(self):
        """Real: the app said "Not saved, the level is still moving", and the user heard only that nobody can see whether it was saved."""
        was = agent.click_in_window.side_effect

        def click(*a, **more):
            result = was(*a, **more)
            self.lines = [[("Not", (60, 184, 40, 26)), ("saved,", (105, 184, 60, 26)), ("the", (170, 184, 40, 26)), ("level", (215, 184, 60, 26)), ("still", (280, 184, 60, 26)), ("moves", (345, 184, 60, 26))], [("R11", (60, 264, 60, 26))]]
            return result
        agent.click_in_window.side_effect = click
        done = call("done", reply="It's saved for you.", missing=False, seen="nothing")
        self.fast("save it", [call("click", mark=2, name="Switch accounts"), done, done])
        self.assertEqual(self.finished[-1], "It's saved for you." + live_mode.SCREEN_SAYS.format(words="Not saved, the level still moves"))

    def test_a_stopped_key_and_then_done_goes_on(self):
        live = self.fast("switch account", [call("press_keys", keys="escape"), call("done", reply="I couldn't find it.", missing=True), call("click", mark=2, name="Switch accounts"),
                                            call("done", reply="The accounts are open now.", missing=False, seen="Account switcher")])
        told = [r["response"].get("error", "") for said in live.answers for r in said]
        self.assertIn("Only this key was stopped", told[0])
        self.assertIn("only a key was stopped", told[1])
        self.assertEqual(self.finished[-1], "The accounts are open now.")


if __name__ == "__main__":
    unittest.main()
