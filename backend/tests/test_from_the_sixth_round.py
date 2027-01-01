"""What five long requests on a real laptop showed one night: a limit a minute that left them without a plan, menus taken for a part of a game's board, a sum called wrong that was right, and cards for things that need none."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import itertools
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import agent
import agents
import desktop_apps
import foresight
import last_look
import live_mode
import small_ask
import window_set
try:
    from squares import np
except ImportError:
    raise unittest.SkipTest("numpy comes with the app, not with this Python") from None
import squares
import test_foresight
from test_fast_mode import WINDOW, FakeLive, FastSetup, call, control, quiet
from test_way import WINDOW as DRAWN, Cave, InUrPal

LONG = test_foresight.LONG
MAZE = ["###########", "#P...#...o#", "#.##.#.##.#", "#..#...#..#", "##...#...##", "#..#.##.#.#", "#.o#.....E#", "###########"]


class NoRoomForAPlan(unittest.TestCase):
    """Real: every strong model was over its limit for the day and the Live session over its limit a minute; four of five requests went on without a plan."""

    def think(self, answers, live=None, small=True, gone=None, wait=3):
        def urlopen(request, timeout=0):
            model = request.full_url.split("/models/")[1].split(":")[0]
            self.sent.append(model)
            if isinstance(answers[model], int):
                raise foresight.urllib.error.HTTPError(request.full_url, answers[model], "", {}, None)
            held = MagicMock()
            held.__enter__.return_value.read.return_value = foresight.json.dumps({"candidates": [{"content": {"parts": [{"text": foresight.json.dumps(answers[model])}]}}]})
            return held
        self.sent = []
        with patch.object(agent, "models", return_value=list(answers)), patch.object(agent, "read_key", side_effect=lambda name: "one" if name == "api_key.txt" else ""), patch.object(agent, "BUSY_UNTIL", {}), \
                patch.object(foresight.urllib.request, "urlopen", side_effect=urlopen), patch.object(foresight.library, "count_request"), patch.object(agent, "log_line"):
            return foresight.think("system", ["words"], foresight.FIELDS, wait, code=True, live=live, small=small, gone=gone)

    def test_a_small_model_only_when_no_other_has_room(self):
        self.assertEqual(self.think({"big": 429, "tiny-lite": {"steps": ["x"]}}), ({"steps": ["x"]}, "tiny-lite"))
        self.assertEqual(self.sent, ["big", "tiny-lite"])
        self.assertEqual(self.think({"big": {"steps": ["y"]}, "tiny-lite": {"steps": ["x"]}}), ({"steps": ["y"]}, "big"))
        self.assertEqual(self.sent, ["big"])
        self.assertEqual(self.think({"big": 429, "tiny-lite": {"steps": ["x"]}}, small=False), (None, ""))

    def test_one_that_never_answers_isnt_waited_for_alone(self):
        with patch.object(foresight, "SMALL_AFTER", .2), patch.object(foresight, "NEXT_AFTER", .1):
            began = time.time()
            self.assertEqual(self.think({"big": 429, "tiny-lite": {"steps": ["x"]}}, live=lambda: time.sleep(2)), ({"steps": ["x"]}, "tiny-lite"))
        self.assertLess(time.time() - began, 1.5)
        self.assertEqual(self.think({"big": 429, "tiny-lite": {"steps": ["x"]}}, live=lambda: time.sleep(.2) or {"steps": ["live"]}), ({"steps": ["live"]}, "live"))
        self.assertNotIn("tiny-lite", self.sent)

    def test_what_nobody_needs_any_more_ends(self):
        began, over = time.time(), threading.Event()
        threading.Timer(.2, over.set).start()
        self.assertEqual(self.think({}, live=lambda: time.sleep(2), gone=over.is_set), (None, ""))
        self.assertLess(time.time() - began, 1.2)

    def test_its_session_is_closed_then(self):
        live = FakeLive([])
        with patch.object(live_mode.Ready, "take", return_value=(live, {"setupComplete": {}})), patch.object(agent, "check_stop"):
            live.frame = lambda *a: None
            with self.assertRaises(ConnectionError):
                agents._ask({}, "m", "k", {"name": "x"}, "words", 5, None, gone=lambda: True)
        self.assertTrue(live.closed)


class PlansMadeAnew(test_foresight.ThoughtThrough):
    def test_nobody_answered_so_its_left_for_a_while(self):
        """Real: asked again after 2 to 7 s, five times in one request, and each time took more of the limit."""
        self.got = None
        ahead = self.done(self.ahead())
        asked = len(self.asked)
        self.assertFalse(ahead.ask(WINDOW, "something new came up"))
        self.assertEqual(len(self.asked), asked)
        ahead.empty = time.time() - foresight.AGAIN_AFTER - 1
        self.got = foresight_notes()
        ahead.ask(WINDOW, "something new came up")
        self.assertIn("open the stock list", self.done(ahead).for_next())

    def another_page(self, old):
        ahead = self.done(self.ahead())
        ahead.take()
        ahead.job["said"] = {WINDOW: "Orders of Monday 4711 bolts 40 nuts 12 screws 80 for Harbour Works"}
        asked = []
        with patch.object(foresight, "TURNED", 0), patch.object(window_set, "shot", return_value=(b"", 1, 1)), patch.object(foresight, "words", return_value="Orders of Tuesday 5120 paint 3 brushes 9 rollers 2 for Mill Lane"), \
                patch.object(small_ask, "ask", side_effect=lambda words, fields=None, *a, **k: asked.append(words) or {"old": old}), patch.object(ahead, "ask") as again:
            ahead._gone_on(ahead.job, WINDOW)
            ahead._gone_on(ahead.job, WINDOW)  # looked at once
        return asked, again

    def test_the_day_was_changed_after_the_notes_were_there(self):
        """Real: yesterday's board was in the picture, today's was asked for, and yesterday's orders were opened."""
        asked, again = self.another_page(True)
        self.assertEqual((len(asked), again.call_count), (1, 1))
        self.assertIn("Mill Lane", asked[0])
        self.assertIn("Harbour Works", asked[0])

    def test_a_page_the_notes_lead_to_leaves_them(self):
        asked, again = self.another_page(False)
        self.assertEqual((len(asked), again.call_count), (1, 0))

    def test_a_quick_models_notes_say_so(self):
        ahead = self.done(self.ahead())
        self.assertNotIn(foresight.READ_SMALL, ahead.for_next())
        ahead.job["small"], ahead.job["told"] = True, False
        self.assertIn(foresight.READ_SMALL, ahead.take())


def foresight_notes():
    return test_foresight.notes()


class BegunAgain(unittest.TestCase):
    """Real: a request ended before it began, 44 s after the one before."""

    def go(self, *firsts, backup="", first=None):
        lives = [FakeLive([]) for _ in firsts]
        for live, answer in zip(lives, firsts):
            live.next = lambda timeout, answer=answer: answer
        begun, said = iter(lives), []
        self.keys = []
        with patch.object(agent, "read_key", side_effect=lambda name: backup if "backup" in name else "one"), patch.object(live_mode, "ROOM_WAITS", (0, 0, 0)), patch.object(agent, "log_line"), patch.object(agent, "check_stop"):
            old = FakeLive([])
            got = live_mode.begun_once_theres_room(old, first, "one", lambda key: self.keys.append(key) or next(begun), lambda kind, **more: said.append(more))
        return got, old

    def test_until_theres_room(self):
        full, fine = {"_closed": "1011 You exceeded your current quota, please check your plan"}, {"setupComplete": {}}
        (live, first, key), old = self.go(full, fine, first=full)
        self.assertEqual((first, key, self.keys, old.closed), (fine, "one", ["one", "one"], True))
        (live, first, key), _ = self.go(fine, backup="two", first=full)
        self.assertEqual((first, key), (fine, "two"))
        (live, first, key), _ = self.go(full, full, full, full, first=full)
        self.assertEqual((first, len(self.keys)), (full, 3))

    def test_any_other_session_as_it_is(self):
        for first in ({"setupComplete": {}}, None, {"_closed": "1008 the key isn't valid"}):
            (live, got, key), old = self.go(first=first)
            self.assertIs(live, old)
            self.assertEqual((got, self.keys, old.closed), (first, [], False))


class OnlyTheBoard(InUrPal):
    """Real: a menu and a counter in two rows of squares above a game were called 15 new kinds of square, so no way was found; and the way was given up as a message still faded."""

    def test_a_frame_leaves_out_what_is_laid_out_around_it(self):
        rng = np.random.default_rng(4)
        board = np.array([[ord(sign) for sign in row] for row in MAZE])
        whole = np.concatenate([rng.integers(200, 230, (2, board.shape[1])), board, rng.integers(200, 230, (1, board.shape[1]))])
        one = squares.Board.__new__(squares.Board)
        with patch.object(squares.Board, "is_one", return_value=True):
            self.assertEqual(one.framed(whole, (0, len(whole), 0, board.shape[1])), (2, 2 + len(MAZE), 0, board.shape[1]))
            self.assertIsNone(one.framed(rng.integers(0, 9, (12, 14)), (0, 12, 0, 14)))
            open_side = np.where(np.arange(board.shape[1]) > 5, rng.integers(200, 230, board.shape), board)  # a wall on one side only
            self.assertIsNone(one.framed(open_side, (0, len(MAZE), 0, board.shape[1])))

    def test_something_that_moves_beside_the_board_doesnt_stop_it(self):
        ahead = self.begin(Cave(MAZE))
        self.assertTrue(ahead.way.good, ahead.way.why)
        _, wide, high = self.cave.picture()
        clock = itertools.count()

        def look():
            pixels = np.frombuffer(self.cave.picture()[0], np.uint8).reshape(high, wide, 4).copy()
            pixels[-20:-8, 60:60 + next(clock) % 50] = 120  # below it, on and on
            return pixels.tobytes()
        with patch.object(desktop_apps, "COMES_TO_REST", .3), patch.object(desktop_apps, "RESTS", .05):
            got = ahead.play(DRAWN, ["right"], look, self.area(), 0, None)
        self.assertTrue(got and got["ok"], (got, ahead.way.why))
        self.assertTrue(self.cave.over, (got, ahead.way.why, self.cave.keys, self.logged[-3:]))
        self.assertEqual(self.cave.lost, 0)

    def area(self):
        import test_way
        _, wide, high = self.cave.picture()
        return 300 + test_way.LEFT, 200 + test_way.TOP, wide, high


class RightAfterAll(unittest.TestCase):
    """Real: two amounts that were right were called wrong after another sum, and the second opinion nodded."""

    def sure(self, **point):
        point = {"task_says": "who pays what", "there": "M 32.20 J 31.24", "now": "different", "wrong": True, "worked_out": "", "comes_to": "", **point}
        with patch.object(last_look, "asked", return_value={"points": [point], "fix": "change it"}), patch.object(agent, "log_line"):
            return last_look.sure("words", [{"part": "the amounts", "shows": "M 32.20 instead of M 44.62"}], "change it to M 44.62", None)[0]

    def test_its_own_calculation_decides(self):
        self.assertEqual(self.sure(worked_out="5.90 + 26.30 = 32.20; the rest 31.24", comes_to="M 32.2, J 31.24"), [])
        self.assertTrue(self.sure(worked_out="20 + 24.62", comes_to="M 44.62, J 18.82"))
        read = "the blue tent, item 77, shows \u20b91,799. The answer has \u20b9999. They are different."
        self.assertTrue(self.sure(there="\u20b9999 blue tent price in answer", worked_out=read, comes_to="\u20b9999 blue tent price in answer"))  # read off, not worked out
        self.assertTrue(self.sure())  # nothing to work out

    def test_values_in_any_way_of_writing_them(self):
        self.assertTrue(last_look.same_values("1200 / 3,5", "1,200 and 3.50"))
        self.assertFalse(last_look.same_values("1200", "120"))
        self.assertFalse(last_look.same_values("1200", ""))


class ItsOwnFile(FastSetup):
    """Real: a picture was saved, then saved again under the same name, and a card asked whether to replace it."""

    def setUp(self):
        super().setUp()
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.path = str(Path(room.name, "plan.png"))
        self.task = live_mode.Task("draw it and save it as plan.png", quiet)
        self.task.saving, self.task.places_of = (self.task.done, self.path), self.task.done
        self.task.places = [self.path, self.path]
        self.asks = "plan.png already exists. Do you want to replace it?"

    def test_a_file_made_in_this_task(self):
        self.task.story_began = time.time() - 60
        Path(self.path).write_bytes(b"x")
        with patch.object(os.path, "getctime", return_value=time.time() - 5):
            self.assertTrue(self.task.made_it(self.asks))
            self.assertFalse(self.task.made_it("holiday.png already exists. Do you want to replace it?"))
            with patch.object(agent, "is_dialog", return_value=True), patch.object(agent, "visible_controls", return_value=[control("text", self.asks, 10, 10)]):
                self.assertFalse(agent.dialog_asks_loss(7))
            self.task.places = [self.path]
            self.assertFalse(self.task.made_it(self.asks))  # the first save there: it was there before

    def test_the_users_own_keeps_its_card(self):
        self.task.story_began = time.time() - 60
        Path(self.path).write_bytes(b"x")
        with patch.object(os.path, "getctime", return_value=time.time() - 86400):
            self.assertFalse(self.task.made_it(self.asks))
            with patch.object(agent, "is_dialog", return_value=True), patch.object(agent, "visible_controls", return_value=[control("text", self.asks, 10, 10)]):
                self.assertTrue(agent.dialog_asks_loss(7))

    def test_another_task_knows_nothing_of_it(self):
        other = live_mode.Task("something else", quiet)
        self.assertFalse(other.made_it(self.asks))


class CalledFinal(FastSetup):
    """Real: "set it up like the note says and apply it" stopped at a card for "Apply all settings", as Gemini had called it final."""

    def click(self, own):
        self.controls, cards = [control("button", "Apply all settings", 500, 500)], []
        task = live_mode.Task("set the lamp like the note says and apply it", quiet)
        task.listing()
        with patch.object(small_ask, "own_change", return_value=True), patch.object(small_ask, "only_sets", return_value=own), patch.object(agent, "click_in_window", side_effect=lambda *a, says_final=False, **k: cards.append(says_final) or {"ok": True}):
            task.click("Lamp", {"name": "Apply all settings", "mark": 1, "final": True})
        return cards

    def test_what_can_be_set_again_needs_none(self):
        self.assertEqual(self.click(True), [False])

    def test_what_cant_keeps_it(self):
        self.assertEqual(self.click(False), [True])

    def test_what_deletes_or_sends_never_does(self):
        """A name with a risky word that Gemini calls final too: whatever else a small model says, the press has to be one that only sets values."""
        for press, wanted in (("sets values", True), ("deletes or empties", False), ("sends or shares", False), ("pays or orders", False), ("unclear", False), (None, False)):
            with patch.object(small_ask, "ask", return_value={"press": press, "asked": True, "only_theirs": True}):
                self.assertIs(small_ask.only_sets("do it", "Whatever it's called", "Lamp"), wanted, press)
        with patch.object(small_ask, "ask", return_value={"press": "sets values", "asked": False, "only_theirs": True}):
            self.assertFalse(small_ask.only_sets("do it", "Apply", "Lamp"))

    def test_a_late_answer_still_spares_the_card(self):
        """Real: the answer that no card was needed came after 3.3 s, and nobody waited longer than 2."""
        waited = []

        class Late(small_ask.threading.Event):
            def wait(self, seconds=None):
                waited.append(seconds)
                return True
        with patch.object(small_ask, "ASKED", small_ask.collections.OrderedDict()), patch.object(small_ask, "DOWN", [0.0]), patch.object(agent, "read_key", return_value="key"), \
                patch.object(small_ask.threading, "Event", Late), patch.object(small_ask, "_work"):
            small_ask.only_sets("do it", "Apply", "Lamp"), small_ask.own_change("do it", "Apply", "Lamp"), small_ask.about("open it")
        self.assertEqual([seconds > 3.3 for seconds in waited if seconds], [True, True, False])


if __name__ == "__main__":
    unittest.main()
