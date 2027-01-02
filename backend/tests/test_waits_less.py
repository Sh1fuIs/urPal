"""Time that went by for nothing, as the logs of the laptop rounds show it (Dec 28): models that never answered were waited for again and again, a check of finished work was made twice over the same thing, and a
page that changes in place was waited on for a title that stays."""
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import agents
import desktop_apps
import foresight
import last_look
import live_mode
import page_events
import test_from_the_third_live_run
import test_thinks_while_it_waits
from test_fast_mode import WINDOW, FakeLive, call, control, quiet
from test_thinks_while_it_waits import picture

TOOL = {"name": "verdict"}
CALLS = {"toolCall": {"functionCalls": [{"name": "verdict", "args": {"fix": ""}}]}}
OVER = {"serverContent": {"turnComplete": True}}


class AskedOnce(unittest.TestCase):
    """One question to a Live session of its own."""

    def setUp(self):
        self.enterContext(patch.dict(live_mode.KEY_FULL, clear=True))
        self.enterContext(patch.object(agent, "check_stop"))
        self.enterContext(patch.object(agent, "log_line"))
        self.keys = {"api_key.txt": "first"}
        self.enterContext(patch.object(agent, "read_key", side_effect=lambda name: self.keys.get(name, "")))
        self.lives = []
        self.enterContext(patch.object(live_mode.Ready, "take", side_effect=lambda setup: (self.lives.pop(0), {"setupComplete": {}})))

    def ask(self, *said, wait=.6):
        live = FakeLive([])
        live.script = list(said)
        self.lives.append(live)
        began = time.time()
        try:
            return agents.ask("rules", TOOL, "is it right?", "low", wait), live, time.time() - began
        except ConnectionError as error:
            return error, live, time.time() - began

    def test_a_turn_that_ends_in_words_is_told_to_use_the_tool(self):
        got, live, took = self.ask(None, {"serverContent": {"modelTurn": {"parts": [{"text": "It is right."}]}}}, OVER, CALLS, wait=5)
        self.assertEqual(got, {"fix": ""})
        self.assertEqual(live.texts, ["is it right?", agents.ONLY_THE_TOOL.format(name="verdict")])
        self.assertLess(took, 1)

    def test_a_second_time_ends_it(self):
        got, live, took = self.ask(OVER, OVER, wait=5)
        self.assertIn("twice", str(got))
        self.assertTrue(live.closed)
        self.assertLess(took, 1)
        self.assertEqual(live_mode.KEY_FULL, {})                                                     # it did answer: nothing says it's over a limit

    def test_a_silent_one_isnt_asked_again_at_once(self):
        """Real: seven moves of a game in a row waited 25 s each for a session that said nothing at all."""
        got, _, _ = self.ask()
        self.assertIsInstance(got, agents.Silent)
        got, _, took = self.ask(CALLS)
        self.assertIn("not asked again yet", str(got))
        self.assertLess(took, .1)
        self.assertEqual(len(self.lives), 1)                                                         # nobody was asked
        self.keys["api_key_backup.txt"] = "second"
        self.assertEqual(self.ask(CALLS)[0], {"fix": ""})
        del self.keys["api_key_backup.txt"]
        live_mode.KEY_FULL.update({k: time.time() - 1 for k in live_mode.KEY_FULL})
        self.assertEqual(self.ask(CALLS)[0], {"fix": ""})

    def test_one_that_was_at_it_isnt_silent(self):
        got, _, _ = self.ask({"serverContent": {"modelTurn": {"parts": []}}})
        self.assertNotIsInstance(got, agents.Silent)
        self.assertEqual(self.ask(CALLS)[0], {"fix": ""})


class AskedBeside(unittest.TestCase):
    """When the next model is asked as well."""

    def think(self, answers, live=None, **more):
        self.sent, began = [], time.time()

        def urlopen(request, timeout=0):
            model = request.full_url.split("/models/")[1].split(":")[0]
            self.sent.append((model, round(time.time() - began, 1)))
            wait, got = answers[model]
            if isinstance(got, int):
                raise foresight.urllib.error.HTTPError(request.full_url, got, "", {}, None)
            time.sleep(wait)
            held = MagicMock()
            held.__enter__.return_value.read.return_value = foresight.json.dumps({"candidates": [{"content": {"parts": [{"text": foresight.json.dumps(got)}]}}]})
            return held
        with patch.object(agent, "models", return_value=list(answers)), patch.object(agent, "read_key", side_effect=lambda name: "one" if name == "api_key.txt" else ""), patch.object(agent, "BUSY_UNTIL", {}), \
                patch.object(foresight.urllib.request, "urlopen", side_effect=urlopen), patch.object(foresight.library, "count_request"), patch.object(agent, "log_line"):
            return foresight.think("system", ["words"], foresight.FIELDS, 4, live=live, small=True, **more)[1], time.time() - began

    def test_a_check_asks_the_next_one_sooner(self):
        silent = lambda: time.sleep(3)  # noqa: E731
        with patch.object(foresight, "NEXT_AFTER", 1.2), patch.object(foresight, "SMALL_AFTER", 1.2):
            model, took = self.think({"big": (0, {"fix": ""})}, silent, soon=.2)
            self.assertEqual(model, "big")
            self.assertLess(took, .9)
            self.assertGreater(self.think({"big": (0, {"fix": ""})}, silent)[1], 1.1)
            self.assertEqual(self.think({"big": (0, 429), "tiny-lite": (0, {"fix": ""})}, silent, soon=.2)[0], "tiny-lite")
            self.assertEqual(self.sent[0][0], "tiny-lite") if self.sent[0][0] != "big" else self.assertLess(self.sent[1][1], .9)

    def test_a_check_waits_for_its_first_one_a_little(self):
        self.assertEqual(self.think({"big": (0, {"fix": "x"})}, lambda: time.sleep(.1) or {"fix": ""}, soon=.4)[0], "live")
        self.assertEqual(self.sent, [])

    def test_the_others_get_only_a_moment_once_the_live_session_had_no_room(self):
        """Real: a task was done, and its last look stood there for 14 s: no room, and the slow ones never answered."""
        slow = {"big": (2.5, {"fix": "late"})}
        model, took = self.think(slow, lambda: None, soon=.2, alone=.5)
        self.assertEqual(model, "")
        self.assertLess(took, 1)
        self.assertEqual(self.think(slow, lambda: None, soon=.2)[0], "big")  # without it they get all the time, as before
        self.assertEqual(self.think({"big": (.1, {"fix": ""})}, lambda: None, soon=.2, alone=.8)[0], "big")
        self.assertEqual(self.think(slow, lambda: time.sleep(1) or {"fix": ""}, soon=3, alone=.2)[0], "live")  # one that only takes long had room

    def test_a_drawing_keeps_the_whole_wait(self):
        for png, more in ((None, {"alone": last_look.ALONE_WAIT}), (b"png", {})):
            with patch.object(foresight, "last_look", return_value={"wrong": []}) as asked:
                last_look.asked("rules", {"parameters": {}}, "words", png, {"shots": [("a window", b"png")]}, 8)
            self.assertEqual({k: v for k, v in asked.call_args.kwargs.items() if k == "alone"}, more)

    def test_small_ones_come_closer_together(self):
        """Real: the first small one took 24 s, and the second was asked 9 s after it."""
        with patch.object(foresight, "NEXT_AFTER", 2.5), patch.object(foresight, "SMALL_AFTER", .1), patch.object(foresight, "SMALL_NEXT", .3):
            model, took = self.think({"one-lite": (3, {"steps": ["a"]}), "two-lite": (0, {"steps": ["b"]})})
        self.assertEqual(model, "two-lite")
        self.assertLess(took, 1.5)

    def test_the_last_look_asks_soon(self):
        with patch.object(foresight, "think", return_value=({"fix": ""}, "x")) as think:
            last_look.asked("rules", last_look.VERDICT, "words", None, {"shots": [("a window", b"PNG")]}, 8)
        self.assertEqual(think.call_args.kwargs["soon"], last_look.SOON)


class NotLookedOverTwice(test_from_the_third_live_run.Helped):
    """done again with nothing done since the last look: 8.6 and 14.7 s went by for a second check of the very same windows."""

    def looks(self, *replies, wrong="2029.pdf is left", fix="move 2029.pdf"):
        def look(prompt, did, files, windows, shot, saved, kept, answer, **more):
            kept.update(said=wrong, fix=fix)
            return wrong
        self.start(patch.object(live_mode.Task, "act", return_value={"ok": True}))
        asked = self.start(patch.object(live_mode.last_look, "look", side_effect=look))
        live = self.fast("sort the invoices by year", [call("press_keys", keys=f"f{n % 9 + 3}") for n in range(last_look.FROM)] + [call("done", reply=one) for one in replies])
        return asked.call_count, [r["response"].get("error") for a in live.answers for r in a if r["name"] == "done"]

    def test_the_same_screen_is_looked_over_once(self):
        asked, held = self.looks("Sorted.", "Sorted.", "Sorted.", "Sorted.")
        self.assertEqual((asked, held), (1, ["2029.pdf is left", live_mode.NOTHING_SINCE + "2029.pdf is left"]))  # told twice; it stands by it, and the third one goes through

    def test_an_answer_put_right_goes_through(self):
        asked, held = self.looks("Paid 40.", "Paid 45.", fix=f"- {last_look.IN_ANSWER} that 45 was paid")
        self.assertEqual((asked, held), (1, ["2029.pdf is left"]))

    def test_also_when_the_second_opinion_said_it_in_its_own_words(self):
        part = {"part": "the price", "shows": "40", "right": False}
        kept = {}
        with patch.object(last_look, "asked", side_effect=[{"checked": [part], "fix": f"{last_look.IN_ANSWER}: 45 was paid"}, {"points": [{"wrong": True, "now": "different"}], "fix": "Tell them 45 was paid"}]):
            test_from_the_third_live_run.LOOK("what was paid", "1. x", "", "a page", kept=kept)
        self.assertEqual((kept["fix"], kept["only_answer"]), ("Tell them 45 was paid", True))
        task = live_mode.Task("what was paid", lambda *a, **k: None)
        task.look_kept, task.look_told = (task.done, kept), (task.done, 0, "wrong", "Paid 40.")
        self.assertEqual(task.told_before("Paid 45."), "")
        self.assertIn("wrong", task.told_before("Paid 40."))

    def test_the_same_answer_again_does_not(self):
        asked, held = self.looks("Paid 40.", "Paid  40.", fix=f"{last_look.IN_ANSWER} that 45 was paid")
        self.assertEqual((asked, held[1]), (1, live_mode.NOTHING_SINCE + "2029.pdf is left"))


class APressThatDoesNothing(unittest.TestCase):
    """Of 369 clicks on a real PC 108 did nothing, and each of them was watched for 0.8 to 1.2 s before Gemini heard of it."""

    def press(self, comes=None, soon=True, series=False):
        began = time.time()
        self.enterContext(patch.object(agent, "PRESS_CHECK", .4))
        self.enterContext(patch.object(agent, "PRESS_SOON", .1))
        self.enterContext(patch.object(agent, "SERIES_CHECK", .15))
        self.enterContext(patch.object(agent, "PRESS_LOOK", .02))
        self.enterContext(patch.object(agent, "busy_for", return_value=0))
        self.enterContext(patch.object(agent, "window_sample", side_effect=lambda hwnd, *a, **k: bytes(picture(200 if comes and time.time() - began > comes else 10))))
        for name, value in dict(late_looks=soon, late=None, series=series, page_news=None, turned=None).items():
            setattr(agent.TASK, name, value)
            self.addCleanup(setattr, agent.TASK, name, None)
        return agent.press_did_nothing(7, bytes(picture(10))), time.time() - began, agent.TASK.late

    def test_gemini_hears_of_it_soon_and_the_rest_is_watched(self):
        nothing, took, late = self.press()
        self.assertTrue(nothing)
        self.assertLess(took, .2)
        began = time.time()
        self.assertFalse(late.waited_out())
        self.assertGreater(took + time.time() - began, .35)  # it had all of its time

    def test_what_comes_later_is_seen(self):
        nothing, _, late = self.press(comes=.25)
        self.assertTrue(nothing)
        self.assertTrue(late.waited_out())

    def test_what_comes_at_once_leaves_nothing_to_watch(self):
        nothing, _, late = self.press(comes=.05)
        self.assertEqual((nothing, late), (False, None))

    def test_all_of_the_time_where_nobody_watches_on(self):
        nothing, took, late = self.press(soon=False)
        self.assertEqual((nothing, late), (True, None))
        self.assertGreaterEqual(took, .38)

    def test_a_run_of_clicks_keeps_its_own_short_look(self):
        nothing, took, late = self.press(series=True)
        self.assertEqual((nothing, late), (True, None))
        self.assertLess(took, .3)

    def test_a_final_button_gets_all_of_it(self):
        source = Path(agent.__file__).read_text(encoding="utf-8")
        self.assertIn("    if risky:\n        TASK.late_looks = False", source)


class WatchedOn(test_thinks_while_it_waits.ThinksWhileItWaits):
    """What a click, a key, a switched window or Enter still does is looked at while Gemini is thinking."""
    locals().update({name: None for name in dir(test_thinks_while_it_waits.ThinksWhileItWaits) if name.startswith("test_")})  # those run in their own file

    def dead(self, comes=None):
        """A press that did nothing in its first moments."""
        began = time.time()
        return agent.Late(WINDOW, began + .3, lambda: bool(comes and time.time() - began > comes), picture(10))

    def test_the_wait_goes_by_while_it_thinks(self):
        agent.TASK.late = self.dead()
        took, task = self.settle()
        self.assertLess(took, .05)
        self.assertIs(task.looking.press.came, False)
        self.assertFalse(task.moved_since([call("click", mark=2, name="Solo")]))

    def test_late_is_seen_before_the_next_step(self):
        agent.TASK.late = self.dead(.1)
        _, task = self.settle()
        task.marks = [{1: control("button", "Mute", 100, 100)}]
        task.trail = [(0, 0, live_mode.step_key("click", {"mark": 1, "name": "Mute"}))]
        self.assertTrue(task.moved_since([{"name": "click", "args": {"mark": 1, "name": "Mute"}}]))  # the very same click again, as "nothing happened"
        self.assertEqual(live_mode.ANSWERS["mixer.exe", "click"], [1, 1])

    def test_something_right_after_it_waits_it_out(self):
        agent.TASK.late = self.dead(.1)
        task = live_mode.Task("p", quiet)
        task.hwnd, task.glance = WINDOW, False
        began = time.time()
        task.settle("click", {}, "Documents - File Explorer")
        self.assertGreater(time.time() - began, .1)
        self.assertIsNone(agent.TASK.late)

    def test_a_window_that_is_switched_to_is_no_news(self):
        self.assertLess(self.settle("switch_window", stood=False, title="Another title")[0], .09)
        self.assertGreaterEqual(self.settle("open_app", stood=False, title="Another title")[0], .1)

    def test_nothing_was_typed_so_nothing_loads(self):
        self.browser = True
        task = live_mode.Task("p", quiet)
        task.hwnd = WINDOW
        with patch.object(live_mode, "SEARCH_START", .5), patch.object(live_mode, "PAGE_START", .5), patch.object(live_mode, "QUIET_ENTER", .3):
            for worked, least, most in ((False, 0, .3), (True, .5, 1.2)):
                agent.TASK.stood_still, task.entered = None, None
                began = time.time()
                task.settle("type_text", {"enter": True}, "Documents - File Explorer", worked=worked)
                self.assertTrue(least <= time.time() - began <= most, (worked, time.time() - began))

    def test_a_page_that_answers_in_place(self):
        """A search that only makes the list shorter: 1.7 s went by for a title that stays."""
        self.browser = True
        for rush, loading, soon in ((True, False, True), (False, False, False), (True, True, False)):
            task = live_mode.Task("p", quiet)
            task.hwnd, task.rush, task.changes = WINDOW, rush, SimpleNamespace(settled=lambda since: True)
            agent.TASK.stood_still, task.early_until = None, 0
            began = time.time()
            with patch.object(live_mode, "SEARCH_START", .5), patch.object(page_events, "loading", return_value=loading):
                task.settle("type_text", {"enter": True}, "Documents - File Explorer")
            took = time.time() - began
            self.assertEqual(took < .35, soon, (rush, loading, took))
            self.assertEqual(bool(task.early_until), soon)  # and it looks again before it does anything: page_moved_on()

    def test_the_page_answers_before_the_key_is_over(self):
        """Real: the page had its answer 0.03 s after Enter, the key took 0.2 s, and only what came after that was listened to: 1.7 s went by all the same."""
        self.browser = True
        for ago, soon in ((.3, True), (None, False)):  # None: an Enter of an earlier step says nothing about this one
            task, now = live_mode.Task("p", quiet), time.time()
            task.acted_at, task.enter_at = now - .5, now - (ago or 9)
            task.hwnd, task.rush, task.changes = WINDOW, True, SimpleNamespace(settled=lambda since: now - .28 >= since)
            agent.TASK.stood_still, task.early_until = None, 0
            with patch.object(live_mode, "SEARCH_START", .5), patch.object(page_events, "loading", return_value=None):
                task.settle("type_text", {"enter": True}, "Documents - File Explorer")
            self.assertEqual((time.time() - now < .35, bool(task.early_until)), (soon, soon), ago)

    def after(self, check, risky=""):
        """A whole request with one click that has done nothing so far: what the wait after it goes by."""
        seen = []

        def clicked(where, x, y, label, *a, **k):
            if label == "Mute" + risky:
                agent.TASK.late = self.dead() if agent.TASK.late_looks else None
                return agent.with_screenshot(WINDOW, dict({"ok": True}, **({"check": check} if check else {})))
            return self.clicked(where, x, y, label, *a, **k)
        real = live_mode.Task.settle

        def settle(task, *a, **k):
            seen.append((task.glance, task.rush, agent.TASK.late is not None))
            return real(task, *a, **k)
        with patch.object(agent, "click_in_window", side_effect=clicked), patch.object(live_mode.Task, "settle", settle):
            self.play(call("click", mark=1, name="Mute" + risky), call("click", mark=2, name="Solo"))
        return seen[0]

    def test_a_dead_click_in_a_whole_request(self):
        """The result of every such click says "nothing changed yet", and with anything to look into nobody watched on: the shorter look had saved nothing."""
        self.assertEqual(self.after(agent.RETRY), (True, True, True))
        self.assertEqual(self.after("Something else to look into"), (True, True, True))  # it's still being watched: that's what counts
        self.assertEqual(self.after(""), (True, True, False))  # it did something after all: nothing to watch

    def test_a_dead_click_on_a_page(self):
        self.browser = True
        for kind, opens, soon in (("button", False, True), ("button", True, True), ("link", False, False)):
            task = live_mode.Task("p", quiet)
            task.hwnd, task.glance, task.rush, task.clicked_kind, task.opens = WINDOW, True, True, kind, SimpleNamespace(yes=opens)
            task.changes, agent.TASK.stood_still, agent.TASK.late = SimpleNamespace(settled=lambda since: False), None, self.dead(.1)
            agent.TASK.watch_from = began = time.time()
            with patch.object(live_mode, "CLICK_WATCH", .4), patch.object(live_mode, "LINK_WATCH", .5), patch.object(agent, "unwanted_download", return_value=None), \
                    patch.object(page_events, "loading", return_value=True):
                task.settle("click", {}, "Documents - File Explorer")
            self.assertEqual((time.time() - began < .3, bool(task.early_until)), (soon, soon), (kind, opens))
            self.assertIsNone(task.looking)  # a page has its own look: page_moved_on()
            if not soon:
                continue
            # Only a colour changed 0.1 s later: a page doesn't say so. The same click again would undo it, and another one would be made for something that isn't so.
            for name, came in (("Mute", True), ("Solo", True), ("Mute", False)):
                task.pressing.press.came = came
                task.early = {"until": 0, "title": task.title(), "at": time.time(), "things": {}, "texts": frozenset(), "front": WINDOW, "opened": False, "lines": set(), "clicked": "Mute", "press": task.pressing}
                task.changes = SimpleNamespace(news=[], close=lambda: None)
                self.assertEqual((task.page_moved_on([{"name": "click", "args": {"name": name}}]), task.after_all), (came, came))
            self.assertEqual(live_mode.ANSWERS["mixer.exe", "click"], [3, 2])  # where that's often so, a click gets all of its time first
            live_mode.ANSWERS.clear()

    def test_gemini_hears_that_it_did_something_after_all(self):
        """It had been told that nothing changed. "Clicking 'Mute' has NOT been done, send it again" would undo what it did."""
        def clicked(where, x, y, label, *a, **k):
            self.clicks.append(label)
            agent.TASK.late = self.dead(.1) if agent.TASK.late_looks else None
            return agent.with_screenshot(WINDOW, {"ok": True, "check": agent.NO_CHANGE})
        with patch.object(agent, "click_in_window", side_effect=clicked), patch.dict(live_mode.ANSWERS, {("mixer.exe", "click"): [9, 0]}):
            live = self.play(call("click", mark=1, name="Mute"), call("click", mark=2, name="Solo"))
        self.assertEqual(self.clicks, ["Mute"])
        self.assertIn("Your last click, on 'Mute', did do something after all", self.told(live)[1])
        self.assertIn("Clicking 'Solo' hasn't been done", self.told(live)[1])

    def test_a_busy_pc_gets_its_looks(self):
        """Two looks went into the short time, and the tick was only sure at the third."""
        looks = []

        def turned():
            looks.append(time.time())
            time.sleep(.06)
            return len(looks) >= 3
        with patch.object(agent, "PRESS_CHECK", .6), patch.object(agent, "PRESS_SOON", .1), patch.object(agent, "PRESS_LOOK", .02), patch.object(agent, "busy_for", return_value=0), \
                patch.object(agent, "window_sample", return_value=bytes(picture(10))):
            for name, value in dict(late_looks=True, late=None, series=False, page_news=None, turned=turned).items():
                setattr(agent.TASK, name, value)
                self.addCleanup(setattr, agent.TASK, name, None)
            self.assertFalse(agent.press_did_nothing(7, bytes(picture(10))))


class AfterAKey(unittest.TestCase):
    """Each move in a game waited 0.28 to 0.35 s: 0.2 for the key, a look whether the window stands still, and 0.2 more where it never does."""

    def setUp(self):
        self.enterContext(patch.object(desktop_apps.user32, "keybd_event"))
        self.enterContext(patch.object(desktop_apps.user32, "GetForegroundWindow", return_value=7))
        self.enterContext(patch.object(desktop_apps, "bring_to_front", return_value=True))
        self.enterContext(patch.object(desktop_apps, "KEY_SETTLE", .15))
        self.enterContext(patch.object(live_mode, "SETTLE", .15))
        self.enterContext(patch.object(live_mode, "front_window", return_value=7))

    def test_its_one_wait(self):
        task = live_mode.Task("p", quiet)
        task.hwnd = 7
        for look in (picture(10), b""):  # it stands still; it never does (a running game)
            with patch.object(agent, "settled", side_effect=lambda hwnd, most: time.sleep(.02 if look else most) or look):
                began = time.time()
                self.assertTrue(desktop_apps.press(7, desktop_apps.parse_keys("w"), still=task.stands_after_keys)["ok"])
                took = time.time() - began
            self.assertTrue(.15 <= took < .25, took)
            self.assertEqual((agent.TASK.stood_still[1], agent.TASK.waited), (look, not look))
        agent.TASK.stood_still, agent.TASK.waited = None, False

    def test_only_after_the_last_one(self):
        seen = []
        desktop_apps.press(7, desktop_apps.parse_keys("w, a, d"), still=lambda: seen.append(1))
        self.assertEqual(seen, [1])


if __name__ == "__main__":
    unittest.main()
