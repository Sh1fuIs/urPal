"""What five long requests on a real laptop showed the night urPal learned to think ahead: a board whose pages were never all read, a plan made from yesterday's list, notes that came too late twice, a line through a wall."""
import contextlib
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps
import foresight
import live_mode
import marks
import read_screen
import small_ask
import window_set
from test_fast_mode import WINDOW, FastSetup, quiet
from test_foresight import LONG, notes

BOARD, SHEET = 500, 501


class Screen:
    """A display that turns its own pages: each one for a moment, a sign that it loads between them."""
    def __init__(self, pages, each=.12, loads=0.0):
        self.pages, self.each, self.loads, self.began = pages, each, loads, time.time()

    def now(self):
        gone = (time.time() - self.began) % ((self.each + self.loads) * len(self.pages))
        n, inside = divmod(gone, self.each + self.loads)
        return self.pages[int(n)] if inside >= self.loads else "one moment"

    def shot(self, hwnd):
        say = self.now()
        return bytes(b for n in range(64 * 32) for b in [hash((say, n // 40)) % 200 + 20] * 4), 64, 32


@contextlib.contextmanager
def shown(screen):
    """Windows whose words are what the display says at that moment."""
    def start(pixels, wide, high):
        class Job:
            def wait(self, _):
                return [[(word, (0, 20 * n, 9, 9))] for n, word in enumerate(screen.now().split())]
        return Job()
    with patch.object(window_set, "shot", side_effect=screen.shot), patch.object(window_set, "empty", return_value=False), patch.object(read_screen.READER, "start", side_effect=start), \
            patch.object(window_set, "one_picture", return_value=b"PNG"), patch.object(small_ask, "ask", return_value={}), patch.object(foresight, "PAGE_LOOK", .01), patch.object(foresight, "PAGE_STILL", .03), \
            patch.object(foresight, "PAGE_COMES", .5), patch.object(agent, "log_line"):
        yield


ROWS = ["pots and seeds go to bay four now", "lamps and wire go to bay seven now", "boots and gloves go to bay one now"]


class Torn(Screen):
    """One whose picture holds half of two pages when it's taken right after another one: it turned just then."""
    last, says = 0.0, ""

    def shot(self, hwnd):
        again, self.last = time.time() - self.last < .008, time.time()
        self.says = "halfpots and lamps go to bay foven now" if again else self.now()
        return bytes(b for n in range(64 * 32) for b in [hash((self.says, n // 40)) % 200 + 20] * 4), 64, 32


class PagesThatComeByThemselves(unittest.TestCase):
    def watch(self, screen, wait=5):
        with shown(screen):
            one = foresight.Turning(BOARD, lambda: False)
            self.assertTrue(one.round.wait(wait))
            return one, one.pages.told()

    def test_every_page_is_read_until_one_comes_again(self):
        one, told = self.watch(Screen(ROWS))
        self.assertEqual({" ".join(page.split()) for page in told}, set(ROWS))
        self.assertIn("began again", one.why)

    def test_a_page_that_went_by_while_nobody_looked_is_waited_for(self):
        """Real: on a slow machine one of three pages came and went between two looks, the first came again, and two were told as all of them."""
        screen, slow = Screen(ROWS, each=.15), []
        real = foresight.Pages.add

        def add(pages, shot=None):
            new = real(pages, shot)
            if len(pages.seen) == 2 and not slow:
                slow.append(time.sleep(.24))  # the third page is there and gone meanwhile
            return new
        with patch.object(foresight.Pages, "add", add):
            _, told = self.watch(screen)
        self.assertEqual({" ".join(page.split()) for page in told}, set(ROWS))

    def test_a_picture_of_half_of_two_pages_is_never_read(self):
        """Real (Dec 29): "7:10 Tutka track 1" was told as a page of its own, half Turku and half Kotka."""
        screen, was = Torn(ROWS), Screen.now
        with patch.object(Screen, "now", lambda me: me.says if sys._getframe(1).f_code.co_name == "wait" else was(me)):  # what's read is what the picture holds
            _, told = self.watch(screen)
        self.assertEqual({" ".join(page.split()) for page in told}, set(ROWS))

    def test_what_comes_between_two_pages_doesnt_end_it(self):
        _, told = self.watch(Screen(ROWS, each=.12, loads=.1))
        self.assertLessEqual(set(ROWS), {" ".join(page.split()) for page in told})

    def test_a_window_that_stays_as_it_is(self):
        one, told = self.watch(Screen(ROWS[:1]))
        self.assertEqual((len(told), one.why), (1, "nothing else came any more"))

    def test_a_step_in_it_begins_it_anew(self):
        screen = Screen(ROWS[:1])
        with shown(screen):
            one = foresight.Turning(BOARD, lambda: False)
            time.sleep(.15)
            screen.pages = ["tins and jars go to bay nine now", "rope and nails go to bay two now"]
            one.anew()
            self.assertTrue(one.round.wait(5))
            self.assertEqual({" ".join(page.split()) for page in one.pages.told()}, set(screen.pages))

    def test_nobody_is_asked_about_a_window_that_doesnt_turn(self):
        with shown(Screen(ROWS[:1])):
            one = foresight.Turning(BOARD, lambda: False)
            one.round.wait(5)
            small_ask.ask.assert_not_called()


class ThoughtOver(unittest.TestCase):
    """The notes for a request, with the pictures and the model stood in for."""
    def setUp(self):
        self.asked, self.answers, self.took, self.says = [], [], 0, {BOARD: "Monday pots 4", SHEET: "sheet 12"}
        rows = [{"hwnd": h, "title": t, "app": "Shop", "place": "", "shows": 1.0, "folder": ""} for h, t in ((BOARD, "Board"), (SHEET, "Sheet"))]
        self.pictured = 0
        for patcher in (patch.object(foresight, "pictures", side_effect=lambda front, also=(), look=None: time.sleep(self.pictured) or (rows, [(one, b"PNG", self.says[one["hwnd"]], "") for one in rows])),
                        patch.object(foresight, "think", side_effect=self.think), patch.object(small_ask, "ask", return_value={"kind": "thought"}), patch.object(agent, "check_stop"),
                        patch.object(foresight.Ahead, "watch_for_pages"), patch.object(foresight, "words", side_effect=lambda hwnd, shot, **k: self.now), patch.object(window_set, "shot", return_value=(b"", 1, 1)),
                        patch.object(foresight, "TURNED", .02), patch.object(foresight, "MOVED", 0), patch.object(agent, "log_line")):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.now = self.says[BOARD]

    def tearDown(self):
        for one in threading.enumerate():
            if one.name == "urPal thinks it through":
                one.join(3)  # else it takes the next test's answers

    def think(self, rules, parts, fields, **more):
        self.asked.append("\n".join(p for p in parts if isinstance(p, str)))
        time.sleep(self.took)
        return (self.answers.pop(0) if self.answers else notes(steps=["go on"])), "a model"

    def test_a_click_while_the_pictures_are_taken_isnt_missed(self):
        """Real: "today's board" was opened 0.4 s before the pictures were there, and the plan was made from yesterday's."""
        self.pictured, self.took = .3, .3
        ahead = foresight.Ahead(LONG, BOARD)
        self.now = "Tuesday lamps 9 wire 3"
        self.says = dict(self.says)
        ahead.after("click", {}, {"ok": True}, BOARD, "Board")
        old, end = ahead.job, time.time() + 3
        while ahead.job is old and time.time() < end:
            time.sleep(.02)
        self.assertIsNot(ahead.job, old)
        self.assertTrue(old.get("dropped"))

    def pages(self, said):
        one = type("One", (), {"round": threading.Event(), "pages": type("P", (), {"seen": said, "told": lambda self: said})(), "began": time.time(), "why": "", "anew": lambda self: None})()
        one.round.set()
        return one

    def test_the_notes_are_made_once_more_with_every_page(self):
        self.took, self.answers = .1, [notes(steps=["look at the board"], turning=1), notes(steps=["close sheet 12"])]
        ahead = foresight.Ahead(LONG, SHEET)
        ahead.turning[BOARD] = self.pages(["pots 4", "sheet 12 done"])
        self.assertTrue(ahead.job["done"].wait(3))
        self.assertEqual((len(self.asked), ahead.job["got"]["steps"]), (2, ["close sheet 12"]))
        self.assertIn("page 2:\nsheet 12 done", self.asked[1])
        self.assertIn((foresight.ALL_PAGES, "Board"), ahead.read)
        ahead.after("click", {}, {"ok": True}, BOARD, "Board")
        self.assertNotIn((foresight.ALL_PAGES, "Board"), ahead.read, "it may show something else now")

    def test_when_nobody_can_think_it_over_the_pages_themselves_are_told(self):
        self.took, self.answers = .1, [notes(steps=["look at the board"], turning=1), None]
        ahead = foresight.Ahead(LONG, SHEET)
        ahead.turning[BOARD] = self.pages(["pots 4", "sheet 12 done"])
        self.assertTrue(ahead.job["done"].wait(3))
        self.assertIn("sheet 12 done", foresight.lines(ahead.job["got"]))

    def test_a_new_picture_isnt_thought_through_before_there_is_a_canvas(self):
        """Real: the notes sent a house to an old picture and its sun to the app's buttons."""
        for new, open_first, thought in ((True, False, False), (True, True, True), (False, False, True)):
            small_ask.ask.return_value = {"kind": "thought", "draws_new": new, "from_open": open_first}
            self.asked.clear()
            ahead = foresight.Ahead(LONG, SHEET)
            self.assertTrue(ahead.job["done"].wait(3))
            self.assertEqual((bool(self.asked), ahead.closed), (thought, not thought))

    def test_a_film_in_front_isnt_watched(self):
        """Real: a paused film was in front as they asked for a drawing and for tents, and the first step came after 38 s."""
        for needed, soon in (("no", True), ("yes", False), ("unclear", False)):
            small_ask.ask.side_effect = lambda words, fields, *a, **k: {"needed": needed} if fields is small_ask.PAGES else {"kind": "thought"}
            self.took, self.answers = .05, [notes(steps=["open the drawing"], not_seen="what the tents cost")]
            ahead = foresight.Ahead(LONG, SHEET)
            film = ahead.turning[BOARD] = self.pages(["a film 1:50:30", "paused"])
            film.round.clear()  # it goes on and on
            self.assertEqual(ahead.job["done"].wait(1), soon, needed)
            film.round.set()
            self.assertTrue(ahead.job["done"].wait(3))
            self.assertEqual((ahead.job["got"]["steps"] == ["open the drawing"], ahead.job["reading"]), (soon, not soon), needed)
            self.assertEqual((foresight.ALL_PAGES, "Board") in ahead.read, not soon)

    def test_a_window_that_shows_all_it_has_costs_nothing(self):
        self.took, self.answers = .1, [notes(steps=["close sheet 12"], turning=0)]
        ahead = foresight.Ahead(LONG, SHEET)
        ahead.turning[BOARD] = self.pages(["pots 4"])
        self.assertTrue(ahead.job["done"].wait(3))
        self.assertEqual(len(self.asked), 1)

    def noted(self, **more):
        """Notes that were told, and new ones being made since something wasn't seen before."""
        self.answers = [notes(steps=["type 12.40"], not_seen="the second page")]
        ahead = foresight.Ahead(LONG, BOARD)
        self.assertTrue(ahead.job["done"].wait(3))
        self.assertTrue(ahead.for_next())
        self.took, self.answers = .4, [notes(**more)]
        ahead.ask(SHEET, foresight.MISSING)
        return ahead

    def test_new_notes_hold_back_only_what_cant_be_taken_back(self):
        """Real: the sum was typed, held twice for notes made anew, and never typed in the end."""
        ahead = self.noted(steps=["go on"])
        began = time.time()
        self.assertEqual(ahead.before([{"name": "press_keys", "args": {"keys": "6, 3, ., 4, 4"}}]), "")
        self.assertEqual(ahead.before([{"name": "type_text", "args": {"text": "12.40"}}]), "")
        self.assertLess(time.time() - began, .2)
        self.assertIn("go on", ahead.before([{"name": "close_windows", "args": {"what": "numbered"}}]))

    def dragged(self, waits):
        """(whether the drag went on at once, what it was told, the notes)"""
        small_ask.ask.side_effect = lambda words, fields, *a, **k: {"waits": waits} if fields is small_ask.STANDS else {"kind": "thought"}
        ahead, began = self.noted(steps=["tell the prices"]), time.time()
        told = ahead.before([{"name": "drag", "args": {"name": "draw the house", "x": 1, "y": 1, "to_x": 9, "to_y": 9}}], drawn=True)
        return time.time() - began < .25, told, ahead

    def test_a_drag_that_needs_nothing_of_it_goes_on(self):
        """Real: the walls of a house waited 6.9 and 6.1 s for the prices of tents."""
        soon, told, ahead = self.dragged("no")
        self.assertEqual((soon, told), (True, ""))
        self.assertTrue(ahead.job["done"].wait(3))
        self.assertIn("tell the prices", ahead.for_next())  # they go along with its answer

    def test_a_drag_that_needs_it_waits(self):
        soon, told, _ = self.dragged("yes")
        self.assertEqual((soon, "tell the prices" in told), (False, True))

    def test_a_drag_nobody_is_sure_of_waits(self):
        soon, told, _ = self.dragged("unclear")
        self.assertEqual((soon, "tell the prices" in told), (False, True))

    def test_what_the_notes_say_too_is_done_at_once(self):
        self.answers = [notes(worked_out=["the total is 63.44"], steps=["press it in the calculator"])]
        ahead = foresight.Ahead(LONG, BOARD)
        self.assertTrue(ahead.job["done"].wait(3))
        self.assertEqual(ahead.before([{"name": "press_keys", "args": {"keys": "6, 3, ., 4, 4"}}]), "")
        self.assertIn("63.44", ahead.for_next())  # they go along with its answer
        self.answers = [notes(worked_out=["the total is 63.44"])]
        ahead = foresight.Ahead(LONG, BOARD)
        self.assertTrue(ahead.job["done"].wait(3))
        self.assertIn("63.44", ahead.before([{"name": "press_keys", "args": {"keys": "6, 8, ., 6, 0"}}]))

    def test_the_last_press_waits_for_the_first_notes(self):
        """Real: "Apply all" was the very first step, before anything had been set."""
        self.took = .2
        ahead = foresight.Ahead(LONG, BOARD)
        self.assertIn("go on", ahead.before([{"name": "click", "args": {"name": "Übernehmen", "final": True}}]))
        self.assertEqual(ahead.before([{"name": "click", "args": {"name": "Übernehmen", "final": True}}]), "")

    def test_any_other_click_doesnt(self):
        self.took = .3
        ahead = foresight.Ahead(LONG, BOARD)
        began = time.time()
        self.assertEqual(ahead.before([{"name": "click", "args": {"name": "Übernehmen"}}]), "")
        self.assertLess(time.time() - began, .1)


class WhereWordsStand(unittest.TestCase):
    def words(self, lines, places=True):
        class Job:
            def wait(self, _):
                return lines
        with patch.object(read_screen.READER, "start", return_value=Job()), patch.object(foresight.ui_tree, "document_text", return_value=""), \
                patch.object(window_set, "without_edge", side_effect=lambda hwnd, wide, high: (0, 0, wide, high)):
            return foresight.words(BOARD, (b"", 1000, 500), places)

    def test_labels_of_a_drawing_come_with_their_place(self):
        """Real: two rooms of a plan side by side were read as one line, and the click for the small one went into the next room."""
        said = self.words([[("Bath", (100, 100, 40, 20)), ("1.6", (300, 100, 30, 20)), ("x", (335, 100, 10, 20)), ("1.2", (350, 100, 30, 20))]])
        self.assertIn("Bath [120 220]", said)
        self.assertIn("1.6 x 1.2 [340 220]", said)
        self.assertNotIn("[", foresight.bare(said))

    def test_a_long_text_has_none(self):
        self.assertNotIn("[", self.words([[("word", (10 * n, 9 * m, 9, 9)) for n in range(20)] for m in range(20)]))
        self.assertNotIn("[", self.words([[("Bath", (100, 100, 40, 20))]], places=False))


class ShouldItClose(FastSetup):
    """Real: of six sheets with one title three were to stay, and one of those was closed."""
    def setUp(self):
        super().setUp()
        self.task = live_mode.Task("close the order sheets that are done on the board", quiet)
        self.task.window_numbers = {11: 1, 12: 2}
        self.task.foresaw = type("F", (), {"read": {("wait", "Board"): "4174 done\n4471 on hold"}})()
        self.says = {11: "order 4174", 12: "order 4471"}
        self.closed, self.answer = [], lambda words: {"close": "no", "why": "4471 is on hold"} if "order 4471" in words else {"close": "yes", "why": ""}
        for patcher in (patch.object(live_mode, "closable", side_effect=lambda: [h for h in (11, 12) if h not in self.closed]), patch.object(live_mode, "ask_to_close", side_effect=self.close),
                        patch.object(foresight, "words", side_effect=lambda hwnd, shot, **k: self.says[hwnd]), patch.object(window_set, "shot", return_value=None), patch.object(small_ask, "has_spare", return_value=True),
                        patch.object(small_ask, "ask", side_effect=lambda words, fields, wait=True, picture=None: self.answer(words)), patch.object(desktop_apps, "describe", return_value={"title": "Order sheet", "app": "Sheets"})):
            self.start(patcher)

    def close(self, windows):
        self.closed += windows
        return ["Order sheet"] * len(windows), []

    def test_one_that_stays_by_what_was_read_isnt_closed(self):
        result = self.task.close_windows("numbered", "", None, [1, 2])
        self.assertEqual((result["ok"], self.closed), (False, []))
        self.assertIn("number 2 has to stay open (4471 is on hold)", result["error"])
        self.assertTrue(self.task.close_windows("numbered", "", None, [1])["ok"])
        self.assertEqual(self.closed, [11])

    def test_its_asked_about_once(self):
        self.task.close_windows("numbered", "", None, [1, 2])
        self.assertTrue(self.task.close_windows("numbered", "", None, [1, 2])["ok"])

    def test_what_looks_like_a_password_stays_here(self):
        desktop_apps.describe.return_value = {"title": "Passwords", "app": "Sheets"}
        self.assertTrue(self.task.close_windows("numbered", "", None, [1, 2])["ok"])
        small_ask.ask.assert_not_called()

    def test_with_nothing_read_nobody_is_asked(self):
        self.task.foresaw = None
        self.assertTrue(self.task.close_windows("numbered", "", None, [1, 2])["ok"])
        small_ask.ask.assert_not_called()


class TheCrossInTheMiddle(unittest.TestCase):
    """Real: a close-up beside a window's edge had its cross off the middle, "just there" was answered as 500, 500, and the click went beside the button, in four rounds."""
    def test_the_picture_grows_until_it_is(self):
        pixels = b"".join(bytes([n, n, n]) for n in range(6)) * 4  # 6 wide, 4 high
        wide, high, out = marks.centred(6, 4, pixels, 5, 1)
        self.assertEqual((wide, high), (10, 6))
        middle = 3 * (wide * (high // 2) + wide // 2)
        self.assertEqual(bytes(out[middle:middle + 3]), b"\x05\x05\x05")
        self.assertEqual(bytes(out[:3]), b"\x80\x80\x80")
        self.assertIs(marks.centred(6, 4, pixels, 3, 2)[2], pixels)

    def test_the_middle_is_the_spot_it_was_asked_about(self):
        task = live_mode.Task("close that panel", quiet)
        task.closeup, task.closeup_from = (849, 101, 1049, 301), None
        self.assertEqual(task.closeup_spot({"closeup_x": 500, "closeup_y": 500}), (949, 201))
        self.assertEqual(task.closeup_spot({"closeup_x": 1000, "closeup_y": 500})[0], 1000)


class StandsStill(unittest.TestCase):
    """Real: urPal's own island, recorded that night, lay over a game with its moving text, and the game counted as one that moves by itself."""
    def rest(self, looks):
        looks, last = list(looks), [None]

        def look():
            last[0] = looks.pop(0) if looks else last[0]
            return last[0]
        with patch.object(desktop_apps, "MOVES_BY_ITSELF", 0), patch.object(desktop_apps, "STANDS", .005), patch.object(desktop_apps, "RESTS", .02), patch.object(desktop_apps, "COMES_TO_REST", .15):
            return desktop_apps.at_rest(look)

    def test_one_that_comes_to_rest(self):
        self.assertEqual(self.rest([b"a", b"a"]), (b"a", True))
        self.assertEqual(self.rest([b"a", b"b", b"c", b"d"]), (b"d", True))

    def test_one_that_never_does(self):
        self.assertFalse(self.rest(bytes([n % 250]) + bytes([n // 250]) for n in range(500))[1])

    def test_its_own_island_is_left_out(self):
        def rect(hwnd, place):
            place._obj.left, place._obj.top, place._obj.right, place._obj.bottom = 14, 0, 18, 3
            return 1
        user32 = MagicMock()
        user32.IsWindowVisible.return_value, user32.GetWindowRect.side_effect, user32.GetWindowRgnBox.return_value = 1, rect, 0
        for copies, left_out in ((True, True), (False, False)):
            with patch.object(desktop_apps, "user32", user32), patch.object(desktop_apps.keys, "windows", return_value=[77]), patch.object(desktop_apps, "shown_in_copies", return_value=copies), \
                    patch.object(desktop_apps, "AROUND_IT", 0):
                pixels = desktop_apps.without_urpal(lambda: b"\x09" * (4 * 10 * 10), 10, 0, 10, 10)()
            self.assertEqual(pixels[4 * 5] == 0, left_out)  # the fifth pixel of the first row
            self.assertEqual((pixels[4 * 9], pixels[4 * 50]), (9, 9))


if __name__ == "__main__":
    unittest.main()
