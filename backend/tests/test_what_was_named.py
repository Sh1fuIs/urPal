"""What urPal presses, opens and says it did is the thing that was named. From one real night; every case here has other names, languages and apps than the one it came from."""
import ctypes
import sys
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps
import live_mode
import small_ask
import test_any_language
import ui_focus
import ui_tree
from test_any_language import ENGLISH
from test_fast_mode import FastSetup, WINDOW, call, control

BUTTON, LINK, MENU_ITEM, TOOLBAR, PAGE = 50000, 50005, 50011, 50021, 50030
FRAME, SHEET = (0, 0, 1600, 900), (0, 90, 1600, 900)  # a browser's window, and where its page is in it
X, TABS_X = (1546, 0, 1600, 40), (260, 12, 284, 36)  # the window's own Close, and one of its tabs'


class ByName(unittest.TestCase):
    """_press_named: a thing on the page has moved, and is looked for by its name."""

    def press(self, name, things, at, page=SHEET, own=lambda x, y: "", corner=False, on_page=()):
        """The number of the thing that was pressed, None for none. things: (kind, rect) each; on_page: those the page holds, though they're out of sight."""
        pressed, freed = [], []

        def method(obj, index, *types):
            def call(*args):
                if index == 6:
                    args[-1]._obj.value = 99
                elif index == 43:
                    rect = args[-1]._obj
                    rect.left, rect.top, rect.right, rect.bottom = things[obj.value - 1][1]
                return 0
            return call
        with patch.object(ui_tree, "_automation", return_value=ctypes.c_void_p(99)), patch.object(ui_tree, "_method", side_effect=method), patch.object(ui_tree, "_dialog_inside", return_value=False), \
                patch.object(ui_tree, "_all_of", return_value=[ctypes.c_void_p(n + 1) for n in range(len(things))]), patch.object(ui_tree, "_enabled", return_value=True), \
                patch.object(ui_tree, "_page_at", return_value=page), patch.object(ui_tree, "_page_around", side_effect=lambda e: (e.value in on_page, None)), \
                patch.object(ui_tree, "own_button", side_effect=lambda hwnd, x, y: own(x, y)), patch.object(ui_tree, "in_corner", side_effect=lambda hwnd, rect: corner and rect == X), \
                patch.object(ui_focus, "_kind", side_effect=lambda e: things[e.value - 1][0]), patch.object(ui_tree, "_run", side_effect=lambda element, *_: not pressed.append(element.value)), \
                patch.object(ui_tree, "_release", side_effect=lambda e: freed.append(e.value)):
            self.assertEqual(ui_tree._press_named(5, name, *at), name if pressed else None)
        self.assertEqual(sorted(n for n in freed if n and n != 99), list(range(1, len(things) + 1)))  # each let go of, once
        return pressed[0] if pressed else None

    def test_the_windows_own_button_is_never_the_one_that_moved(self):
        # Real: a "Close" on a page wasn't at its spot any more, and Chrome's own X was the nearest with that name.
        at_x = lambda x, y: "close" if x >= 1546 and y < 40 else ""  # noqa: E731
        for name in ("Close", "Schließen", "閉じる", "إغلاق"):
            self.assertIsNone(self.press(name, [(BUTTON, X)], (800, 500), own=at_x), name)
            self.assertIsNone(self.press(name, [(BUTTON, X)], (800, 500), page=None, own=at_x), name)  # in any app, not only a browser
        self.assertIsNone(self.press("Minimize", [(BUTTON, (1400, 0, 1460, 40))], (800, 500), page=None, own=lambda x, y: "minimize" if y < 40 else ""))

    def test_an_apps_own_drawn_x_neither(self):
        self.assertIsNone(self.press("Fermer", [(BUTTON, X)], (800, 500), page=FRAME, corner=True))
        self.assertEqual(self.press("Fermer", [(BUTTON, X), (BUTTON, (900, 400, 940, 430))], (800, 500), page=FRAME, corner=True), 2)

    def test_the_one_on_the_page_is_pressed_though_the_windows_is_nearer(self):
        at_x = lambda x, y: "close" if x >= 1546 and y < 40 else ""  # noqa: E731
        self.assertEqual(self.press("Close", [(BUTTON, X), (BUTTON, (700, 700, 760, 730))], (1500, 100), own=at_x), 2)

    def test_what_belongs_to_the_browser_isnt_taken_for_the_page(self):
        # Chrome calls the x of a tab "Close" too, and has a Back, a Reload and a Downloads of its own.
        self.assertIsNone(self.press("Close", [(BUTTON, TABS_X)], (300, 200)))
        self.assertIsNone(self.press("Zurück", [(BUTTON, (10, 50, 40, 80))], (300, 200)))
        self.assertEqual(self.press("Back", [(BUTTON, (10, 50, 40, 80)), (LINK, (900, 600, 960, 620))], (30, 100)), 2)

    def test_what_is_further_down_the_page_is_still_found(self):
        self.assertEqual(self.press("Show more", [(BUTTON, (300, 2400, 400, 2430))], (350, 500), on_page={1}), 1)
        self.assertEqual(self.press("Show more", [(BUTTON, (300, -400, 400, -370))], (350, 500), on_page={1}), 1)

    def test_a_menu_over_the_page_and_the_toolbar_itself_are_as_before(self):
        self.assertEqual(self.press("Allow", [(BUTTON, (200, 120, 280, 150))], (240, 180)), 1)  # the browser's own question, lying over the page
        self.assertEqual(self.press("Back", [(BUTTON, (10, 50, 40, 80))], (60, 60), page=None), 1)  # meant up there

    def test_the_x_itself_when_the_spot_is_on_it(self):
        self.assertEqual(self.press("Close", [(BUTTON, X)], (1570, 20), page=None, own=lambda x, y: "close"), 1)


class TheWindowsOwnX(FastSetup):
    """A click on a window's Close, in any language, by its number, its name or by eye: closing goes through close_windows."""

    def setUp(self):
        super().setUp()
        self.task = live_mode.Task("tidy this up", lambda *a, **k: None)
        self.task.hwnd = WINDOW
        self.start(patch.object(live_mode.desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)))
        self.start(patch.object(live_mode.Task, "moved_away", return_value=""))
        self.start(patch.object(live_mode.Task, "judge", return_value=({}, "", "")))  # no internet in a test
        self.start(patch.object(ui_tree, "things_at", return_value=[]))

    def test_refused_in_any_language(self):
        self.start(patch.object(ui_tree, "own_button", side_effect=lambda hwnd, x, y: "close" if x > 960 and y < 30 else ""))
        self.controls = [control("button", "Schließen", 980, 10), control("button", "Schließen", 500, 700), control("button", "Hilfe", 200, 300)]
        self.task.marks, self.task.marks_for = [dict(enumerate(self.controls, 1))], WINDOW
        self.assertEqual(self.task.act("click", {"mark": 1, "name": "Schließen"})["error"], live_mode.CLOSE_REFUSED)
        self.assertEqual(self.task.act("click", {"mark": 2, "name": "Schließen"}).get("error"), None)  # a dialog's, lower down
        self.assertEqual([c[1:3] for c in self.clicks], [(500, 700)])

    def test_refused_by_eye(self):
        self.start(patch.object(ui_tree, "own_button", side_effect=lambda hwnd, x, y: "close" if x > 960 and y < 30 else ""))
        self.assertEqual(self.task.off_limits(985, 8), live_mode.CLOSE_REFUSED)
        self.assertEqual(self.task.off_limits(500, 500), "")

    def test_an_app_that_draws_its_own_title_bar(self):
        self.start(patch.object(ui_tree, "in_corner", side_effect=lambda hwnd, rect: rect[2] >= 1590 and rect[1] <= 10))
        row = [dict(control("button", "Réduire", 900, 10), rect=(1462, 0, 1508, 32)), dict(control("button", "Agrandir", 940, 10), rect=(1508, 0, 1554, 32)), dict(control("button", "Fermer", 985, 10), rect=(1554, 0, 1600, 32))]
        self.task.marks = [dict(enumerate(row, 1))]
        self.assertTrue(self.task.its_own_x(row[2]))
        self.assertFalse(self.task.its_own_x(row[0]))
        alone = dict(control("button", "Menü", 985, 10), rect=(1554, 0, 1600, 32))
        self.task.marks[-1] = {1: alone}
        self.assertFalse(self.task.its_own_x(alone))  # one button alone in the corner may be anything


class AskingTheWindow(unittest.TestCase):
    def answer(self, value, asked=1):
        class User32:
            def SendMessageTimeoutW(self, hwnd, message, w, l, flags, wait, out):
                self.sent = message, l.value & 0xFFFFFFFF, flags
                out._obj.value = value
                return asked
        self.user32 = User32()
        with patch.object(ctypes, "WinDLL", return_value=self.user32, create=True):
            return ui_tree.own_button(7, -300, 20)

    def test_what_a_window_answers(self):
        self.assertEqual([self.answer(v) for v in (20, 8, 9, 1, 2, 12)], ["close", "minimize", "maximize", "", "", ""])
        self.assertEqual(self.user32.sent, (0x84, (20 << 16) | (-300 & 0xFFFF), 2))  # a screen to the left has numbers below zero
        self.assertEqual(self.answer(20, asked=0), "")  # one that hangs says nothing


class TheOneTheyNamed(FastSetup):
    """Real: a practice test was asked for by its name, another test was opened, and the answer was that it's the right one. Other things, other languages here."""
    CASES = ({"ask": "open the march invoice", "want": "the March invoice", "right": "Invoice March 2027.pdf", "wrong": "Invoice April 2027.pdf"},
             {"ask": "zeig mir kapitel 3 im geschichtsbuch", "want": "Kapitel 3 im Geschichtsbuch", "right": "Kapitel 3: Die Römer", "wrong": "Kapitel 2: Die Griechen"},
             {"ask": "दूसरा पाठ चलाओ", "want": "दूसरा पाठ", "right": "पाठ 2", "wrong": "पाठ 5"})

    def begin(self, ask, want, now="", before="Folder"):
        self.asked, self.where = [], {"title": before}
        self.start(patch.object(live_mode.Task, "title", side_effect=lambda: self.where["title"], autospec=False))
        self.start(patch.object(small_ask, "has_spare", return_value=True))
        self.start(patch.object(small_ask, "known", side_effect=lambda words: {"one_thing": want}))
        self.start(patch.object(small_ask, "about", side_effect=lambda words, wait=True: {"one_thing": want}))
        self.start(patch.object(small_ask, "opened", side_effect=lambda want, shown, wait=True: self.asked.append((want, shown, wait)) or self.says(shown)))
        self.task = live_mode.Task(ask, lambda *a, **k: None)
        self.task.hwnd = WINDOW
        self.start(patch.object(live_mode.Task, "click", side_effect=lambda *a: {"ok": True}))
        self.start(patch.object(live_mode.Task, "click_went_somewhere", return_value=""))

    def opens(self, title, *biggest):
        """Something was opened, and it's listed."""
        before = WINDOW, self.where["title"]
        self.task.done = [*self.task.done, "click it"]
        self.where["title"], self.task.biggest = title, biggest
        self.task.look_what_opened(before)

    def test_another_one_is_held_before_anything_is_done_in_it(self):
        for case in self.CASES:
            with self.subTest(case["ask"]):
                self.says = lambda shown: "another" if case["wrong"] in shown else "it"  # noqa: B023
                self.begin(case["ask"], case["want"])
                self.opens(case["wrong"], "Start")
                self.assertEqual(self.asked, [(case["want"], f"{case['wrong']} | Start", False)])  # begun by itself, and nobody waited
                told = self.task.act("click", {"name": "Start", "mark": 1})
                self.assertFalse(told["ok"])
                self.assertIn(case["wrong"], told["error"])
                self.assertIn(case["want"], told["error"])
                self.assertEqual(self.task.another_one({"name": "Start"}), "")  # said once: it may be right after all
                self.opens(case["right"], "Start")
                self.assertEqual(self.task.another_one({"name": "Start"}), "")
                self.assertEqual(self.task.still_another(), "")

    def test_its_name_on_the_page_asks_nobody(self):
        self.says = lambda shown: self.fail("asked")
        self.begin("play the lullaby in C from my list", "the lullaby in C")
        self.opens("Player", "The Lullaby in C", "Track 4")
        self.assertEqual((self.task.another_one({"name": "Play"}), self.asked), ("", []))
        self.says = lambda shown: "another"
        self.opens("My list")
        self.assertEqual(self.task.another_one({"name": "Open The Lullaby in C"}), "")  # on the list, the right one is about to be clicked

    def test_where_it_began_isnt_what_was_opened(self):
        self.says = lambda shown: "another"
        self.begin("open the march invoice", "the March invoice", before="Invoice April 2027.pdf")
        self.task.done = ["press ctrl+o"]
        self.task.look_what_opened((WINDOW, "Invoice April 2027.pdf"))
        self.assertEqual(self.task.another_one({"name": "File"}), "")  # the one that was there: it has to be left through its own buttons
        self.assertIn("Invoice April", self.task.another_one({}, wait=True))  # but it's never the answer

    def test_a_box_of_the_window_worked_in_is_no_other_one(self):
        """Real: "that's another one than the floor plan", of the Save window it had opened itself."""
        self.says = lambda shown: "another"
        for ask, want, title in (("color the floor plan and save it", "floor plan", "Save as"), ("rechne die tabelle aus", "Tabelle Mai", "Zellen formatieren")):
            self.begin(ask, want)
            with patch.object(live_mode.desktop_apps.user32, "GetWindow", side_effect=lambda hwnd, which: 77 if which == 4 else 0), \
                 patch.object(live_mode.desktop_apps.user32, "IsWindowVisible", return_value=1):
                self.opens(title)
                self.assertEqual((self.task.another_one({"name": "OK"}), self.task.another_one({}, wait=True)), ("", ""))

    def test_a_page_that_went_on_and_kept_its_title(self):
        """Real: the practice test they named was open, under the title of the list it came from, and it was held as another one."""
        self.says = lambda shown: "it" if "Rivers" in shown else "another"
        for biggest in (("Quiz on Rivers", "12 questions"), ("Rivers and lakes",)):
            self.begin("open the quiz on rivers", "the quiz on rivers")
            self.opens("Lessons", "Everything in this part")
            self.task.biggest = biggest
            self.assertEqual(self.task.another_one({}, wait=True), "")

    def test_what_is_left_after_closing_isnt_another_one(self):
        self.says = lambda shown: "another"
        self.begin("close it and the garden one too", "garden")
        self.start(patch.object(small_ask, "known", side_effect=lambda words: {"one_thing": "garden", "closes": "named"}))
        self.opens("Scratch pad")
        self.assertEqual(self.task.another_one({}, wait=True), "")

    def test_nothing_named_or_nobody_to_ask_holds_nothing(self):
        for want, says in (("", "another"), ("the March invoice", None), ("the March invoice", "unclear")):
            self.says = lambda shown: says  # noqa: B023
            self.begin("open it", want)
            self.opens("Invoice April 2027.pdf")
            self.assertEqual((self.task.another_one({"name": "Print"}), self.task.another_one({}, wait=True)), ("", ""), (want, says))

    def test_done_is_held_once_and_then_the_user_is_told(self):
        self.says = lambda shown: "another"
        self.begin("open the march invoice", "the March invoice")
        self.opens("Invoice April 2027.pdf")
        self.assertIn("Held, once", self.task.another_one({}, wait=True))
        self.assertEqual(self.task.another_one({}, wait=True), "")
        self.assertIn("Invoice April 2027.pdf", self.task.still_another())
        self.assertIn("the March invoice", self.task.still_another())
        self.task.start_over()
        self.assertEqual((self.task.ones_told, self.task.came_to, self.task.start_page), ((), None, None))

    def test_the_biggest_words_are_the_pages_own_name(self):
        lines = [dict(control("text", name, 100, y), rect=(0, y, 400, y + high)) for name, y, high in
                 (("a long line of a paragraph " * 5, 300, 60), ("Home", 10, 14), ("Unit 2: Fractions", 80, 40), ("Quiz", 130, 28), ("5 questions", 170, 16), ("Help", 700, 12), ("Terms", 720, 11))]
        self.assertEqual(live_mode.biggest_words(lines + [control("button", "Start", 5, 5)])[:2], ("Home", "Unit 2: Fractions"))
        self.assertNotIn("Terms", live_mode.biggest_words(lines))


class OnlyWhatWasSent(FastSetup):
    """Real: a message was sent to an assistant. It waited for the answer, 18 times in 39 s, though nobody had asked for it."""

    def setUp(self):
        super().setUp()
        self.after = False
        self.start(patch.object(small_ask, "known", side_effect=lambda words: {} if self.after is None else {"for_after": self.after}))
        self.task = live_mode.Task("sag dem bot er soll den fehler beheben", lambda *a, **k: None)
        self.task.hwnd, self.task.done = WINDOW, ["type_text", "press enter"]
        self.waited = []
        self.start(patch.object(live_mode.Task, "wait", side_effect=lambda seconds, what="": self.waited.append(seconds) or {"ok": True, "waited_seconds": 1, "screen": "still changing"}))

    def go(self, times=1):
        self.waited.clear()
        return [self.task.act("wait", {"seconds": 20, "for": "the answer"}) for _ in range(times)]

    def test_a_wait_after_sending_is_refused_once(self):
        self.task.sent_now = True
        first, second = self.go(2)
        self.assertEqual((first["ok"], first["error"], second["ok"], len(self.waited)), (False, live_mode.SENT_IS_ALL, True, 1))

    def test_who_wants_the_answer_gets_the_wait(self):
        for self.after in (True, None):  # they asked for it, or nobody can say
            self.task.sent_now, self.task.waits = True, 0
            self.assertTrue(self.go()[0]["ok"], self.after)
        self.after, self.task.sent_now, self.task.waits = False, False, 0  # nothing was sent: a page that loads
        self.assertTrue(self.go()[0]["ok"])

    def test_from_the_third_in_a_row_it_is_told_that_it_may_be_done(self):
        for self.after, more in ((False, False), (True, True)):
            self.task.waits, self.task.sent_now = 0, False
            told = [live_mode.tell(one, None) for one in self.go(4)]
            self.assertEqual(["wait number" in str(one) for one in told], [False, False, True, True])
            self.assertEqual(live_mode.WAITS_GO_ON in str(told[2]), more)

    def test_each_further_wait_takes_longer_to_call_it_finished(self):
        task, clock = live_mode.Task("x", lambda *a, **k: None), [100.0]
        task.hwnd = WINDOW
        took = []
        with patch.object(live_mode.time, "time", side_effect=lambda: clock[0]), patch.object(live_mode.time, "sleep", side_effect=lambda s: clock.__setitem__(0, clock[0] + s)), \
                patch.object(agent, "stopping", return_value=None), patch.object(live_mode, "screen_moved", return_value=False):
            for task.waits in range(6):
                task.calm = None
                took.append(WAIT(task, 2, "the answer")["waited_seconds"])
        self.assertEqual([round(t) for t in took], [1, 2, 4, 8, 8, 8])


WAIT = live_mode.Task.wait


class TheAppOfThatName(FastSetup):
    """Real: a game was asked for by its name, and its website was opened, though the game is on the PC."""
    APPS = [{"Name": "Meadow Player", "AppID": "1"}, {"Name": "Harbour Mail", "AppID": "2"}, {"Name": "Google Chrome", "AppID": "3"}]

    def setUp(self):
        super().setUp()
        self.start(patch.object(agent, "_apps_cache", [0.0, self.APPS]))
        self.start(patch.object(live_mode.Task, "site_meant", set()))

    def held(self, words, url):
        return live_mode.Task(words, lambda *a, **k: None).app_instead(url)

    def test_it_is_told_before_the_site_opens_and_once(self):
        for words, url, app in (("open meadow", "https://www.meadow.com", "Meadow Player"), ("harbour kholo", "https://harbour.io/home", "Harbour Mail")):
            self.assertIn(f'"{app}"', self.held(words, url))
            task = live_mode.Task(words, lambda *a, **k: None)
            self.assertIn(f'"{app}"', task.app_instead(url))  # the next request in these words: the app went first the last time
            self.assertEqual(task.app_instead(url), "")  # sent again: the site it is
            self.assertEqual(self.held(words, url), "")  # and from now on, in the same words
            self.assertIn(f'"{app}"', self.held(words + " now", url))

    def test_everything_else_just_opens(self):
        for words, url in (("open my garden", "https://www.meadow.com"), ("open meadow.com", "https://meadow.com/"), ("what's new on meadow", "https://meadow.com/blog/2027/news"),
                           ("search meadow for boats", "https://meadow.com/search?q=boats"), ("open google", "https://google.com"), ("open the lake site", "https://lake.org")):
            self.assertEqual(self.held(words, url), "", words)
        with patch.object(agent, "_apps_cache", [0.0, []]):
            self.assertEqual(self.held("open meadow", "https://www.meadow.com"), "")

    def test_the_step_itself_is_held_and_then_goes(self):
        opened = []
        self.start(patch.object(agent, "open_in_browser", side_effect=lambda url, *a, **k: opened.append(url) or {"ok": True}))
        self.start(patch.object(live_mode.Task, "browser_after_open", return_value=None))
        task = live_mode.Task("open meadow", lambda *a, **k: None)
        self.assertEqual((task.act("open_url", {"url": "meadow.com"})["ok"], opened), (False, []))
        self.assertEqual((task.act("open_url", {"url": "meadow.com"})["ok"], opened), (True, ["https://meadow.com"]))


class GivesUpTooEarly(FastSetup):
    """Real: "I can't" came after one key press."""

    def told(self, done, attempts=None, declined=(), **args):
        task = live_mode.Task("dim the screen", lambda *a, **k: None)
        task.done, task.attempts = done, len(done) if attempts is None else attempts
        self.task = task
        with patch.object(agent, "TASK", types.SimpleNamespace(declined=set(declined))):
            return task.gave_up_early({"reply": "No pude hacerlo.", "undone": True, **args})

    def test_one_or_two_ways_are_asked_about(self):
        self.assertIn('press_keys {"keys": "f5"}', self.told(['press_keys {"keys": "f5"}'] * 4))  # the same key four times is one way
        self.assertIn("press_keys a and click b", self.told(["press_keys a", "wait 1", "click b"]))
        self.assertIn("two things", self.told(["press_keys a"], attempts=2))  # one of them failed
        self.assertIn("tried only", self.told(["press_keys a"], undone=False, did=live_mode.NOT_ABLE))

    def test_who_tried_or_has_to_stop_is_believed(self):
        self.assertEqual(self.told(["press_keys a", "click b", "scroll c"]), "")
        self.assertEqual(self.told(["click b"], declined=["send"]), "")  # the user said no
        self.assertTrue(self.told(["click b"], declined=["contact"]))
        self.assertEqual(self.told(["click b"], reply="Welchen meinst du?"), "")
        self.assertEqual(self.told(["click b"], undone=False), "")
        self.assertEqual(self.told(["click b"], missing=True), "")
        self.assertEqual(self.told([], attempts=0), "")
        self.told(["close_windows {}"])
        self.task.theirs = self.task.done
        self.assertEqual(self.task.gave_up_early({"reply": "Notepad asks about unsaved work.", "undone": True}), "")

    def test_it_goes_on_and_the_second_time_it_is_shown(self):
        self.controls = [control("treeitem", "Brightness", 80, 300), control("treeitem", "Sound", 80, 500)]
        live = self.fast("dim the screen", [call("click", name="Sound", x=80, y=500), call("done", reply="I can't dim it.", undone=True), call("click", name="Brightness", x=80, y=300),
                                            call("done", reply="It's dimmed.", undone=False)])
        self.assertIn("tried only", str(live.answers))
        self.assertEqual(self.finished, ["It's dimmed."])
        live = self.fast("dim the screen", [call("click", name="Sound", x=80, y=500), call("done", reply="I can't dim it.", undone=True), call("done", reply="I can't dim it.", undone=True)])
        self.assertEqual((str(live.answers).count("tried only"), self.finished[-1]), (1, "I can't dim it."))


class CloseThem(FastSetup):
    """Real: "close them" meant the tabs named one request before. No agent had worked, "agents" closed nothing, and the answer was that they'd already been closed."""

    def told(self, words, tabs):
        with patch.object(small_ask, "known", return_value={"tabs": tabs}), patch.object(live_mode.Task, "asks", return_value=True), patch.object(live_mode, "closable", return_value=[5]), patch.object(live_mode.chrome_agents, "left_open", return_value=set()), \
                patch.object(live_mode, "ask_to_close", side_effect=AssertionError("closed")):
            return live_mode.Task(words, lambda *a, **k: None).act("close_windows", {"what": "agents", "keep": []})

    def test_no_window_of_the_agents_says_what_else_it_may_be(self):
        for words, tabs in (("close them", True), ("mach sie zu", False)):
            told = self.told(words, tabs)
            self.assertEqual((told["ok"], live_mode.THEY_SAY_TABS in told["error"]), (False, tabs))
            self.assertIn("Never say that it's closed", told["error"])

    def test_a_session_that_takes_over_knows_what_was_said_just_before(self):
        with patch.object(agent, "TOLD_AT", 1000.0), patch.object(live_mode.time, "time", return_value=1060.0), patch.dict(live_mode.LEFT, words="und die zwei Listen", at=1050.0):
            self.assertIn('"und die zwei Listen"', live_mode.recent_context())
            live_mode.LEFT["at"] = 990.0  # something was answered since
            self.assertNotIn("und die zwei Listen", live_mode.recent_context())
        with patch.object(agent, "TOLD_AT", 0.0), patch.dict(live_mode.LEFT, words="und die zwei Listen", at=live_mode.time.time() - 200):
            self.assertNotIn("und die zwei Listen", live_mode.recent_context())

    def test_already_closed_doesnt_own_up_to_a_step_that_failed(self):
        for reply, owns in (("They've already been closed.", False), ("I couldn't close them.", True), ("Closed.", False), ("Which ones do you mean?", True)):
            self.assertEqual(live_mode.owns_up({"reply": reply}), owns, reply)
            self.assertEqual(live_mode.owns_up({"reply": reply, "undone": True}), True)


class LooksBeforeItAsks(FastSetup):
    """Real: "Open my Gmail and see if anything has come from him" was asked back twice, and the mailbox was never opened."""

    def looks(self, words, reply, first, **more):
        task = live_mode.Task(words, lambda *a, **k: None)
        with patch.object(small_ask, "has_spare", return_value=True), patch.object(small_ask, "about", side_effect=lambda words, wait=True: self.assertIs(wait, False) or {"look_first": first}):
            return task.look_first({"reply": reply, **more})

    def test_a_place_that_can_be_opened_first(self):
        for words, reply, first in (("did the plumber write back", "Which plumber do you mean?", "their mailbox"), ("wann ist das Treffen", "Welches Treffen meinst du?", "their calendar"),
                                    ("\u8377\u7269\u306f\u5c4a\u3044\u305f\uff1f", "\u3069\u306e\u8377\u7269\u3067\u3059\u304b\uff1f", "their orders page")):
            self.assertIn(first, self.looks(words, reply, first))

    def test_a_real_question_is_shown(self):
        for words, reply, first in (("can you open", "Open what?", ""), ("text my aunt", "What should I write?", ""), ("did the plumber write", "Nothing from a plumber in the last week.", "their mailbox")):
            self.assertEqual(self.looks(words, reply, first), "")
        self.assertEqual(self.looks(live_mode.UNWRITTEN, "Open what?", "their mailbox"), "")

    def test_it_looks_and_the_second_question_is_shown(self):
        self.controls = [control("treeitem", "Mail", 80, 300)]
        for second, answer in ((call("click", name="Mail", x=80, y=300), "One from Tuesday."), (None, "From whom?")):
            steps = [second, call("done", reply=answer)] if second else [call("done", reply=answer, missing=True)] * 2
            with patch.object(small_ask, "has_spare", return_value=True), patch.object(small_ask, "about", return_value={"look_first": "their mailbox"}), \
                    patch.object(live_mode.Task, "find_out", return_value=None):
                live = self.fast("see if anything has come from the garage", [call("done", reply="From whom?", missing=True), *steps])
            self.assertIn("their mailbox", live.answers[0][0]["response"]["error"])
            self.assertEqual(sum("their mailbox" in str(one) for one in live.answers), 1)
            self.assertEqual(self.finished[-1], answer)


class OnlyShowsSomething(test_any_language.Buttons):
    """A help page's question with "reset" in it only unfolds its answer. Real: "How do I reset my password?" got a card."""
    says = {"How do I reset my password?": "plain", "Wie kann ich etwas bestellen und bezahlen?": "plain", "Delete all my messages for good": "final",
            "What happens when I cancel my order?": "plain", "Yes, permanently delete my whole account": "final"}

    def setUp(self):
        super().setUp()
        self.box["value"], self.page_is, self.unfolding = "", ENGLISH, {}
        self.start(patch.object(ui_tree, "unfolds", side_effect=lambda x, y: self.unfolding.get("name", "")))

    def test_what_gets_a_card(self):
        for name, unfolds, card in (("How do I reset my password?", False, False), ("What happens when I cancel my order?", False, False), ("Delete all my messages for good", False, True),
                                    ("Yes, permanently delete my whole account", False, True), ("Where to pay", True, False), ("Where to pay", False, True), ("Delete?", True, True),
                                    ("Delete", True, True), ("Pay now", True, True), ("Send and archive", False, True)):
            self.unfolding["name"] = name if unfolds else ""
            more = self.click(name)
            self.assertEqual(bool(more.get("says_final")) or agent.risky_click(name, more.get("kind", "")), card, (name, unfolds))

    def test_words_in_the_box_beside_it_always_get_one(self):
        self.box["value"] = self.unfolding["name"] = "How do I send a message?"
        self.box["value"] = "bis morgen"
        self.assertEqual(self.click("How do I send a message?")["words"], "bis morgen")

    def test_nobody_can_say(self):
        small_ask.DOWN[0] = time.time() + 60
        self.assertIs(self.click("How do I reset my password?").get("says_final"), True)

    def test_other_buttons_wait_for_nothing(self):
        with patch.object(agent, "only_opens", side_effect=AssertionError("asked")):
            for name in ("Next", "Show more", "How it works in detail and why"):
                self.click(name)

    def test_the_keyboard_on_it(self):
        self.assertEqual(self.task.under_the_key({"kind": 50000, "name": "How do I reset my password?", "rect": (1, 1, 9, 9)}), "plain")
        self.assertEqual(self.task.under_the_key({"kind": 50000, "name": "Delete all my messages for good"}), "final")

    def test_a_spot_picked_by_eye(self):
        with patch.object(desktop_apps, "make_way"):
            for name, final in (("How do I reset my password?", False), ("Delete all my messages for good", True), ("Delete", True)):
                with patch.object(ui_tree, "pressable_at", return_value=(name, "button")):
                    self.assertEqual(agent.final_at(5, 1, 1), name if final else "")


class AskedForItThemselves(test_any_language.Buttons):
    """"Set it up like this and apply it": the card asked once more whether to click Apply. Only what sets something of their own, and only when their words ask for it."""

    def setUp(self):
        super().setUp()
        self.box["value"], self.page_is, self.own = "", ENGLISH, {"asked": True, "only_theirs": True}
        self.start(patch.object(ui_tree, "unfolds", return_value=""))
        self.start(patch.object(small_ask, "ask", side_effect=lambda words, fields, wait=True, **more: self.own if fields is small_ask.OWN_CHANGE else {}))

    def card(self, name, **args):
        more = self.click(name, **args)
        return bool(more.get("says_final")) or agent.risky_click(name, more.get("kind", ""))

    def test_no_card_for_their_own_setting(self):
        for name in ("Apply", "Reset zoom", "Format cells"):
            self.assertFalse(self.card(name), name)

    def test_the_others_keep_theirs(self):
        self.assertTrue(self.card("Apply", final=True))  # Gemini itself says that it's final
        self.assertTrue(self.card("Send"))  # whatever anybody says
        for says in ({"asked": True, "only_theirs": False}, {"asked": False, "only_theirs": True}, {"asked": "yes", "only_theirs": True}, {}):  # {}: nobody can say
            self.own = says
            self.assertTrue(self.card("Delete row"), says)
            self.assertTrue(self.card("Apply"), says)

    def test_a_button_in_a_picture(self):
        for says, kind in (({"asked": True, "only_theirs": True}, "link"), ({"asked": True, "only_theirs": False}, None)):
            self.own = says
            with patch.object(live_mode.Task, "lists_nothing", return_value=False), patch.object(ui_tree, "focus_info", return_value={}):
                self.task.click_spot("Chat", 500, 500, "Apply", False, {}, True)
            self.assertEqual(self.asked[-1][1].get("kind"), kind)


for case in (OnlyShowsSomething, AskedForItThemselves):
    for inherited in [name for name in dir(test_any_language.Buttons) if name.startswith("test_") and name not in vars(case)]:
        setattr(case, inherited, None)  # they run in their own file


class WhatUnfolds(unittest.TestCase):
    """ui_tree.unfolds: what the app says about the thing at a spot. A thing that can't be unfolded says 0, folded, too, so whether it can is read as well."""

    def at(self, *things):
        """things, from the spot outwards: (kind, name, can it unfold, how it stands)."""
        def method(obj, index, *types):
            def call(*args):
                if index == 7:
                    args[-1]._obj.value = 1
                elif index == 10:
                    prop, value = args[1], args[2]._obj
                    value.vt, value.val = (11, -1 if things[obj.value - 1][2] else 0) if prop == ui_tree.CAN_UNFOLD else (3, things[obj.value - 1][3])
                return 0
            return call
        with patch.object(ui_tree, "_automation", return_value=ctypes.c_void_p(99)), patch.object(ui_tree, "_method", side_effect=method), patch.object(ui_tree, "_release"), \
                patch.object(ui_tree, "_name", side_effect=lambda e: things[e.value - 1][1]), patch.object(ui_focus, "_kind", side_effect=lambda e: things[e.value - 1][0]), \
                patch.object(ui_focus, "_parent", side_effect=lambda e: ctypes.c_void_p(e.value + 1 if e.value < len(things) else None)):
            return ui_tree.unfolds(3, 3)

    def test_what_counts(self):
        words = (50020, "words", False, 0)
        for things, name in ((((50000, "How to pay", True, 0),), "How to pay"), ((words, (50000, "Wie zahle ich", True, 1)), "Wie zahle ich"), ((words, (50000, "Pay", False, 0)), ""),
                             (((50000, "Pay", True, 3),), ""), (((50031, "Send", True, 0),), ""), ((words, (50000, "Pay", False, 0), (50026, "Shop", True, 1)), "")):
            self.assertEqual(self.at(*things), name, things)


if __name__ == "__main__":
    unittest.main()
