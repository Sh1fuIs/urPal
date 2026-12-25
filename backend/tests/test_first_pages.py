"""Opening a site: its page shows in the window urPal just opened, a slow site is waited for instead of loaded twice, and nothing waits longer than the page takes."""
import threading
import types
import unittest
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import agents
import chrome_agents
import chrome_bridge
import desktop_apps
import live_mode
import page_events

OLD, NEW = "https://old.example/", "https://new.example/"


def quiet(*_a, **_k):
    pass


class Clock:
    """Time that only passes when something waits."""

    def __init__(self):
        self.now = 1000.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class InFront(unittest.TestCase):
    """Chrome took a new window for covered by the one that was in front before, and drew no page in it: 21 of 43 first pages stayed empty."""

    def test_chrome_is_told_once_more(self):
        fronts, told = [5, 5, 9], []
        windows = types.SimpleNamespace(GetForegroundWindow=lambda: fronts.pop(0) if len(fronts) > 1 else fronts[0], NotifyWinEvent=lambda *a: told.append(a))
        with patch.object(desktop_apps, "user32", windows), patch.object(desktop_apps.keys, "focus"):
            self.assertTrue(desktop_apps.bring_to_front(9))
            self.assertEqual(told, [(3, 9, 0, 0)])
            self.assertFalse(desktop_apps.tell_in_front(8))  # another window is in front: nothing untrue is told
        self.assertEqual(len(told), 1)


class OnItsWay(unittest.TestCase):
    """Chrome's extension tells of a page only once the site has answered. 33 of 139 sites took over a second, and were loaded a second time."""

    def went(self, told=None, button=None, page=""):
        with patch.object(chrome_agents, "visited", return_value=told), patch.object(page_events, "button", return_value=button) as asked, \
             patch.object(page_events.ui_tree, "document_url", return_value=page):
            return page_events.went(9, 0, OLD, 0.05), asked.call_count

    def test_the_first_sign_is_enough(self):
        self.assertEqual(self.went(told=True), (True, 0))  # Chrome's own word: nothing is asked
        self.assertEqual(self.went(told=False, button=True), (True, 1))  # a slow site: the Reload button says so at the first look
        self.assertIs(self.went(told=False, button=False, page=NEW)[0], True)
        self.assertIs(self.went(told=False, button=False, page=OLD)[0], False)  # Enter did nothing
        self.assertIsNone(self.went()[0])  # a browser that doesn't say

    def test_a_page_on_its_way_counts_as_loading(self):
        for told, button, loads in ((True, False, True), (False, True, True), (False, False, False), (False, None, False), (None, None, None), (None, True, True)):
            with patch.object(chrome_agents, "loading", return_value=told), patch.object(page_events, "button", return_value=button):
                self.assertIs(page_events.loading(9), loads, (told, button))

    def test_what_chrome_said_after_an_earlier_task_is_old_news(self):
        self.addCleanup(chrome_agents.finish, close=False)
        with patch.object(chrome_bridge, "connected", return_value=True):
            chrome_agents.own(5, 7, "urPal", "#ff8c00")
            chrome_agents._page({"window": 7, "status": "complete", "url": OLD})
            chrome_agents.own(5, 7, "urPal", "#ff8c00", told=False)
            self.assertIsNone(chrome_agents.visited(5, 0, "", 5))  # it doesn't tell: nobody waits for its word


class UntilItIsThere(unittest.TestCase):
    def comes(self, answers=None, loads=0.0, words=300, says=True, url=NEW, before=OLD):
        """(what it gives, the seconds it took). answers: when the site does; loads: how long it goes on loading then; words: how many are on it. says: False for a
        browser that goes nowhere, None for one that doesn't tell whether it loads."""
        clock = Clock()

        def past(seconds):
            return seconds is not None and clock.now - 1000 >= seconds - 1e-9

        def loading(_hwnd):
            return None if says is None else says and not (past(answers) and past(answers + loads))
        with patch.object(live_mode, "time", clock), patch.object(chrome_agents, "visited", return_value=None), patch.object(desktop_apps, "tell_in_front"), \
             patch.object(live_mode.ui_tree, "document_url", side_effect=lambda h: url if past(answers) else before), \
             patch.object(live_mode.ui_tree, "document_text", side_effect=lambda h, most: "w" * words), \
             patch.object(page_events, "button", side_effect=loading), patch.object(page_events, "loading", side_effect=loading):
            came = live_mode.page_comes(9, before, 1000, sleep=clock.sleep)
        return came, round(clock.now - 1000, 1)

    def test_it_takes_as_long_as_the_page_does(self):
        self.assertEqual(self.comes(0), (True, 0.0))
        self.assertEqual(self.comes(0.3), (True, 0.3))
        self.assertEqual(self.comes(1.8), (True, 1.8))
        self.assertEqual(self.comes(0.6, url=OLD), (True, 0.6))  # the same address once more

    def test_it_never_waits_long(self):
        self.assertEqual(self.comes(9), (False, 2.5))  # no answer
        self.assertEqual(self.comes(says=False), (None, 0.4))  # it isn't going anywhere
        self.assertEqual(self.comes(0.3, loads=9), (True, 0.7))  # YouTube, which goes on loading: its words are there
        self.assertEqual(self.comes(0.3, loads=9, words=0), (True, 1.5))
        self.assertEqual(self.comes(2.1, loads=9, words=0), (True, 2.5))

    def test_a_browser_that_does_not_say(self):
        self.assertEqual(self.comes(0.9, says=None), (True, 1.3))  # by the page's address
        self.assertEqual(self.comes(says=None, before=""), (None, 0.0))  # it gives none either: nothing to wait for


class SaidAsItIs(unittest.TestCase):
    """While a site hasn't answered, the window shows the page before or an empty tab. Gemini took that for a failure and opened the site again: 4 s."""

    def setUp(self):
        self.task, self.clock, self.came = live_mode.Task("open the kite game's site", quiet), Clock(), []
        self.task.hwnd = 5

        def comes(hwnd, before, since, most, sleep):
            self.clock.sleep(0.5)
            return self.came.pop(0) if len(self.came) > 1 else self.came[0]
        for one in (patch.object(live_mode, "page_comes", side_effect=comes), patch.object(live_mode, "time", self.clock), patch.object(agent, "log_line"),
                    patch.object(live_mode, "is_browser", return_value=True), patch.object(self.task, "look", return_value=b"same" * 50)):
            one.start()
            self.addCleanup(one.stop)

    def goes(self, *came):
        self.came = list(came)
        return self.task.arrives(self.clock.now)

    def waits(self, *came):
        self.came = list(came)
        return self.task.after_wait(self.task.wait(None))

    def test_a_page_that_came_needs_no_word(self):
        self.assertEqual((self.goes(True), self.task.coming, self.task.page_came), ("", None, True))
        self.assertEqual((self.goes(None), self.task.coming, self.task.page_came), ("", None, False))

    def test_a_wait_ends_with_the_page(self):
        self.assertIn("don't open it again", self.goes(False))
        got = self.waits(False, False, True)
        self.assertEqual((got["screen"], got["waited_seconds"], "check" in got), ("the page is there now", 1.5, False))

    def test_a_site_that_never_answers(self):
        self.goes(False)
        first, second = self.waits(False), self.waits(False)
        self.assertEqual((first["check"], first["waited_seconds"]), (live_mode.STILL_COMING, live_mode.WAIT_DEFAULT))
        self.assertIn("another address", second["check"])
        self.goes(False)
        with patch.object(self.task, "talking", return_value=True):
            self.assertEqual(self.waits(False)["waited_seconds"], 0.5)  # the user says something
        self.goes(False)
        self.assertEqual(self.waits(None)["screen"], "stopped changing")  # it gave up: an ordinary wait

    def test_the_answer_of_the_step_says_so(self):
        self.came = [False]
        with patch.object(live_mode, "type_address", return_value={"ok": True}), patch.object(self.task, "title", return_value="Old page"):
            self.assertEqual(live_mode.tell(self.task.go_to(NEW, ""), None)["check"], live_mode.STILL_COMING)
        with patch.object(live_mode, "front_window", return_value=0), patch.object(live_mode, "usable", return_value=False), patch.object(live_mode, "point_at"), \
             patch.object(agent, "open_in_browser", return_value={"ok": True}), patch.object(self.task, "browser_after_open", return_value=6):
            told = live_mode.tell(self.task.act("open_url", {"url": NEW}), None)
        self.assertEqual((told["note"], self.task.coming[0]), (live_mode.STILL_COMING, 6))

    def test_a_browser_that_tells_nothing_goes_by_its_title(self):
        self.came = [None]
        for button, took in ((None, 1.5), (False, 0.5)):  # the second does tell: it isn't going anywhere
            began = self.clock.now
            with patch.object(live_mode, "type_address", return_value={"ok": True}), patch.object(page_events, "button", return_value=button), \
                 patch.object(self.task, "title", side_effect=lambda: "New page" if self.clock.now - began >= 1.5 else "Old page"):
                self.assertTrue(self.task.go_to(NEW, "")["ok"])
            self.assertAlmostEqual(self.clock.now - began, took, delta=0.06)

    def test_an_agent_is_told_too(self):
        member = agents.Crew("p", quiet, [{"task": "a"}, {"task": "b"}]).members[0]
        member.windows, member.arriving, self.came = [5], [quiet], [False]
        member.arrive()
        self.assertEqual(member.coming[0], 5)
        with patch.object(chrome_agents, "new_tab", return_value=True), patch.object(live_mode, "visit"):
            self.assertEqual(member.do(self.task, "open_url", {"url": NEW})["check"], live_mode.STILL_COMING)


class TheFirstPage(unittest.TestCase):
    """The page in a window Chrome has just opened. Another tab stays the way out when nothing else helps."""

    def setUp(self):
        self.task = live_mode.Task("open youtube", quiet)
        self.task.hwnd, self.task.first_tab = 9, (9, NEW)
        for one in (patch.object(live_mode, "is_browser", return_value=True), patch.object(live_mode, "usable", return_value=True), patch.object(agent, "log_line"),
                    patch.object(live_mode, "AGAIN_WAIT", 0.1), patch.object(live_mode, "FIRST_EMPTY", 0.15), patch.object(live_mode, "FIRST_WATCH", 0.6)):
            one.start()
            self.addCleanup(one.stop)

    def test_told_that_it_is_in_front_the_page_is_there(self):
        words = ["", "Everything on the page. " * 9]
        with patch.object(desktop_apps, "tell_in_front", return_value=True) as told, patch.object(live_mode.ui_tree, "document_url", return_value=""), \
             patch.object(live_mode.ui_tree, "document_text", side_effect=lambda *a: words.pop(0) if len(words) > 1 else words[0]), \
             patch.object(chrome_agents, "new_tab") as tab:
            self.assertEqual(self.task.open_again(), "")
        self.assertEqual((told.called, tab.called, self.task.first_tab), (True, False, None))

    def test_a_site_on_its_way_gets_no_second_tab(self):
        for loads, tabs in ((True, 0), (False, 1)):  # the empty tab's own words are there the whole time
            self.task.first_tab = (9, NEW)
            with patch.object(live_mode.ui_tree, "document_url", return_value="chrome://new-tab-page/"), patch.object(chrome_agents, "loading", return_value=False), \
                 patch.object(live_mode.ui_tree, "document_text", return_value="Search Google or type a URL. " * 9), patch.object(page_events, "button", return_value=loads), \
                 patch.object(desktop_apps, "tell_in_front", return_value=False), patch.object(chrome_agents, "new_tab", return_value=True) as tab:
                self.task.watch_first()
                for one in [t for t in threading.enumerate() if t.name == "urPal first page"]:
                    one.join(3)
            self.assertEqual(tab.call_count, tabs)


if __name__ == "__main__":
    unittest.main()
