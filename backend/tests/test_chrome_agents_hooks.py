"""Where urPal's agents use their Chrome window through the extension: the same steps in the same order as without it,
each one carried out inside the page instead of with the real keys and mouse. When Chrome doesn't answer, the old way
runs at once. Windows' side is faked: the tests never touch the real screen."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent  # noqa: E402
import agents  # noqa: E402
import chrome_agents  # noqa: E402
import desktop_apps  # noqa: E402
import live_mode  # noqa: E402
import ui_focus  # noqa: E402

PAGE = "Price: Rs. 24,900\n" + "Reviews.\n" * 50 + "Warranty: 1 year\n" + "More.\n" * 50 + "Extended warranty available"


def task_in_chrome(titles=("Shop",)):
    task = live_mode.Task("find the warranty", lambda *a, **k: None)
    task.hwnd = 5
    names, last = iter(titles), titles[-1]
    task.title = lambda: next(names, last)
    return task


class ShortcutsTheExtensionsWay(unittest.TestCase):
    """The priority table's Chrome shortcuts: done by the extension in an agent's window, by keys everywhere else."""

    def run_find(self, through_chrome):
        task, typed = task_in_chrome(), []
        with patch.object(live_mode, "is_browser", return_value=True), \
             patch.object(chrome_agents, "find", return_value=through_chrome) as find, \
             patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}) as press, \
             patch.object(live_mode, "type_letters", side_effect=lambda words, hwnd: typed.append(words) or True), \
             patch.object(live_mode.desktop_apps.keys, "tap"), \
             patch.object(live_mode.ui_tree, "document_text", side_effect=lambda hwnd, limit: PAGE[:limit]), \
             patch.object(live_mode, "point_at_focus"), patch.object(agent, "log_line"), \
             patch.object(live_mode, "FIND_SETTLE", 0), patch.object(live_mode.desktop_apps, "KEY_SETTLE", 0), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=True):
            result = task.act("find_on_page", {"text": "warranty", "match": 2})
        return result, find.call_args, press.called, typed

    def test_find_shows_the_place_with_no_find_bar_and_no_typing(self):
        result, asked, pressed, typed = self.run_find(2)
        self.assertTrue(result["ok"])
        self.assertEqual(asked.args, (5, "warranty", 2))
        self.assertFalse(pressed)
        self.assertEqual(typed, [])
        self.assertIn("place 2", result["found"])  # the same answer as with ctrl+f

    def test_find_without_the_extension_is_ctrl_f_as_before(self):
        result, _asked, pressed, typed = self.run_find(None)
        self.assertTrue(result["ok"])
        self.assertTrue(pressed)
        self.assertEqual(typed, ["warranty"])

    def run_keys(self, keys, through_chrome):
        task = task_in_chrome()
        with patch.object(chrome_agents, "key", return_value=through_chrome) as key, \
             patch.object(live_mode, "usable", return_value=True), patch.object(live_mode, "is_browser", return_value=False), \
             patch.object(live_mode, "point_at_focus", return_value=True), patch.object(live_mode, "card_for", return_value=""), \
             patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}) as press, \
             patch.object(agent, "log_line"):
            result = task.keys("Shop", keys, None)
        return result, key.called, press.called

    def test_back_is_done_by_chrome_and_other_keys_by_the_keyboard(self):
        result, asked, pressed = self.run_keys("alt+left", True)
        self.assertTrue(result["ok"])
        self.assertTrue(asked)
        self.assertFalse(pressed)
        result, asked, pressed = self.run_keys("alt+right", None)  # Chrome didn't answer: the keys, at once
        self.assertTrue(pressed)


class ClickTable(unittest.TestCase):
    """The click table keeps its order: Windows' press, then (new) inside the agent's page, then the real mouse."""

    def click(self, pressed_by_windows, in_page):
        with patch.object(agent, "target_window", return_value=(5, None)), \
             patch.object(agent.desktop_keys, "title", return_value="Shop - Google Chrome"), \
             patch.object(agent.desktop_keys, "program", return_value="chrome.exe"), \
             patch.object(agent, "clicking_streak", return_value=None), \
             patch.object(agent, "on_show", return_value=False), \
             patch.object(agent, "mouse_apps", return_value=set()), \
             patch.object(agent, "press_in", return_value=pressed_by_windows), \
             patch.object(chrome_agents, "press_at", return_value=in_page) as page, \
             patch.object(agent.desktop_apps, "click", return_value={"ok": True}) as mouse, \
             patch.object(agent, "watch_for_download", return_value=None), \
             patch.object(agent, "with_screenshot", side_effect=lambda hwnd, result, *a: result), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "ask_approval", return_value=True):
            result = agent.click_in_window("Shop", 500, 400, "Next page", False, lambda *a, **k: None, "find the warranty")
        return result, page.called, mouse.called

    def test_windows_press_first_as_before(self):
        result, page, mouse = self.click("Next page", None)
        self.assertTrue(result["ok"])
        self.assertFalse(page)
        self.assertFalse(mouse)

    def test_then_inside_the_page_so_the_mouse_stays_free(self):
        result, page, mouse = self.click(None, {"ok": True, "pressed": "Next page (inside the page)", "in_page": True})
        self.assertTrue(result["ok"])
        self.assertTrue(page)
        self.assertFalse(mouse)

    def test_then_the_real_mouse_when_chrome_cant(self):
        result, page, mouse = self.click(None, None)
        self.assertTrue(result["ok"])
        self.assertTrue(page)
        self.assertTrue(mouse)


class Typing(unittest.TestCase):

    def type_into(self, in_page):
        with patch.object(desktop_apps, "bring_to_front", return_value=True), \
             patch.object(desktop_apps.keys, "title", return_value="Shop"), \
             patch.object(ui_focus, "focus_in_text_box", return_value=True), \
             patch.object(ui_focus, "focus_is_password", return_value=False), \
             patch.object(chrome_agents, "type_in", return_value=in_page), patch.object(desktop_apps, "by_letters", return_value=False), \
             patch.object(desktop_apps.keys, "keep_clipboard", side_effect=AssertionError("clipboard used")) as clip:
            try:
                return desktop_apps.type_into(5, "airpods pro"), clip.called
            except AssertionError:
                return None, True

    def test_typed_inside_the_page_without_the_clipboard(self):
        result, clipboard = self.type_into({"ok": True, "verified": True, "in_page": True})
        self.assertFalse(clipboard)
        self.assertEqual((result["ok"], result["verified"]), (True, True))

    def test_a_password_box_is_never_typed_into(self):
        result, clipboard = self.type_into({"ok": False, "password_field": True})
        self.assertFalse(clipboard)
        self.assertTrue(result["password_field"])

    def test_without_the_extension_it_pastes_as_before(self):
        _result, clipboard = self.type_into(None)
        self.assertTrue(clipboard)


class TakingTurns(unittest.TestCase):

    def test_in_page_work_doesnt_wait_for_the_other_agents_keyboard(self):
        task = SimpleNamespace(hwnd=5)
        with patch.object(chrome_agents, "owns", return_value=True), patch.object(chrome_agents, "ready", return_value=True):
            self.assertTrue(agents.Member.in_page(task, "find_on_page", {}))
            self.assertTrue(agents.Member.in_page(task, "press_keys", {"keys": "alt+left"}))
            self.assertFalse(agents.Member.in_page(task, "press_keys", {"keys": "ctrl+a"}))
            self.assertFalse(agents.Member.in_page(task, "type_text", {"text": "hi"}))  # typing still takes turns
        with patch.object(chrome_agents, "owns", return_value=False):
            self.assertFalse(agents.Member.in_page(task, "find_on_page", {}))

    def test_the_rules_mention_chromes_shortcuts_only_when_chrome_opened_the_window(self):
        self.assertIn("{chrome}", agents.RULES)
        self.assertIn("find_on_page", agents.CHROME)


if __name__ == "__main__":
    unittest.main()


class OneAgentOpensInUrPalsChromeWindow(unittest.TestCase):
    """Fast urPal with one agent: with the extension connected, a page opens in urPal's own Chrome window (not a tab
    of the user's browser), so the rest of the task goes through the extension; without it, as before."""

    def open(self, task, url, ready=True, opened=11, windows=((1, 2), (1, 2, 9))):
        listing = iter(windows)
        last = windows[-1]
        with patch.object(chrome_agents, "ready", return_value=ready), \
             patch.object(chrome_agents, "connected", return_value=True), \
             patch.object(chrome_agents, "open_window", return_value=opened) as open_window, \
             patch.object(chrome_agents, "new_tab", return_value=True) as new_tab, \
             patch.object(live_mode.desktop_apps, "all_windows", side_effect=lambda: list(next(listing, last))), \
             patch.object(live_mode, "usable", return_value=True), patch.object(live_mode, "is_browser", return_value=True), \
             patch.object(live_mode.desktop_apps, "bring_to_front"), \
             patch.object(live_mode.desktop_apps.user32, "SystemParametersInfoW", create=True), \
             patch.object(live_mode.desktop_apps.user32, "GetDpiForSystem", return_value=96, create=True), \
             patch.object(agent, "log_line"):
            got = task.open_in_chrome(url)
        return got, open_window, new_tab

    def setUp(self):
        for left in ("unseen", "open_holds"):  # pages another test opened aren't waiting to be looked at here
            agent.TASK.__dict__.pop(left, None)

    def tearDown(self):
        chrome_agents.finish(close=False)
        live_mode.URPALS_WINDOWS.clear()

    def test_the_next_task_opens_a_tab_in_urpals_window_not_a_new_window(self):
        first = live_mode.Task("open youtube", lambda *a, **k: None)
        self.open(first, "https://youtube.com")
        chrome_agents.finish(close=False, only=first.chrome_windows)  # the first task is over: its colours went
        task = live_mode.Task("open github", lambda *a, **k: None)
        task.hwnd = 9
        got, open_window, new_tab = self.open(task, "https://github.com")
        self.assertEqual(got, 9)
        self.assertFalse(open_window.called)
        self.assertEqual(new_tab.call_args.args, (9, "https://github.com"))
        self.assertEqual(task.chrome_windows, {9})

    def test_the_first_page_opens_urpals_window_and_the_next_a_tab_in_it(self):
        task = live_mode.Task("open youtube", lambda *a, **k: None)
        got, open_window, new_tab = self.open(task, "https://youtube.com")
        self.assertEqual(got, 9)
        self.assertEqual(open_window.call_args.args[0], "urPal")
        self.assertTrue(chrome_agents.owns(9))
        self.assertEqual(task.chrome_windows, {9})
        task.hwnd = got
        got, open_window, new_tab = self.open(task, "https://youtube.com/results?search_query=lofi")
        self.assertEqual(got, 9)
        self.assertFalse(open_window.called)
        self.assertEqual(new_tab.call_args.args, (9, "https://youtube.com/results?search_query=lofi"))

    def test_without_the_extension_the_default_browser_opens_it(self):
        task = live_mode.Task("open youtube", lambda *a, **k: None)
        got, open_window, _new_tab = self.open(task, "https://youtube.com", ready=False)
        self.assertIsNone(got)
        self.assertFalse(open_window.called)

    def test_no_tab_of_urpals_in_a_window_of_theirs(self):
        """Real: a search went into the window with their film."""
        def pressed(task, ready=True, tabs=False):
            with patch.object(chrome_agents, "ready", return_value=ready), patch.object(live_mode, "is_browser", return_value=True), patch.object(task, "asks", return_value=tabs):
                return task.tab_in_theirs()
        task = live_mode.Task("find three tents", lambda *a, **k: None)
        task.hwnd = 4
        self.assertFalse(pressed(task, ready=False))  # there's no other window for it
        self.assertFalse(pressed(task, tabs=True))
        self.assertTrue(pressed(task))
        self.assertFalse(pressed(task))  # told once
        for own in ("new_windows", "chrome_windows"):
            task = live_mode.Task("find three tents", lambda *a, **k: None)
            task.hwnd = 4
            getattr(task, own).add(4)
            self.assertFalse(pressed(task), own)
        task = live_mode.Task("find three tents", lambda *a, **k: None)
        task.hwnd = 4
        with patch.object(task, "tab_in_theirs", return_value=True), patch.object(agent, "log_line"), patch.object(live_mode, "front_window", return_value=4):
            self.assertIn("open_url", task.act("press_keys", {"keys": "ctrl+t"})["error"])

    def test_open_url_goes_through_urpals_window(self):
        task = live_mode.Task("open youtube", lambda *a, **k: None)
        with patch.object(task, "open_in_chrome", return_value=9) as through, \
             patch.object(agent.webbrowser, "open_new_tab") as browser, \
             patch.object(live_mode, "front_window", return_value=None), \
             patch.object(live_mode, "point_at"), patch.object(agent, "log_line"), \
             patch.object(agent.answer_memory, "record_action"), patch.object(agent, "opened"):
            result = task.act("open_url", {"url": "youtube.com"})
        self.assertTrue(result["ok"], result)
        self.assertEqual(through.call_args.args, ("https://youtube.com",))
        self.assertFalse(browser.called)
        self.assertEqual(task.hwnd, 9)

    def test_an_agents_part_never_opens_urpals_own_window(self):
        task = live_mode.Task("compare prices", lambda *a, **k: None, part="Amazon's price")
        with patch.object(task, "open_in_chrome", return_value=9) as through, \
             patch.object(agent.webbrowser, "open_new_tab", return_value=True), \
             patch.object(live_mode, "front_window", return_value=None), \
             patch.object(task, "browser_after_open", return_value=4), \
             patch.object(live_mode, "point_at"), patch.object(agent, "log_line"), \
             patch.object(agent.answer_memory, "record_action"), patch.object(agent, "opened"):
            task.act("open_url", {"url": "amazon.in"})
        self.assertFalse(through.called)
