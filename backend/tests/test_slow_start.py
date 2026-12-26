"""What made a task by voice start slowly, 2026-12-26: a site that was "already open" in no browser at all, and a slow Gemini whose answers were cut off."""
import unittest
from unittest.mock import patch

import _isolate  # noqa: F401 - keeps the user's real files out of reach
import agent
import live_mode

SITE = "https://www.youtube.com"


class AlreadyOpen(unittest.TestCase):
    def opens(self, hwnd, browser, address, opened_in=5):
        """Whether open_url opens the page, with this window in front."""
        task = live_mode.Task("open youtube", lambda *a, **k: None)
        task.hwnd, task.opened = hwnd, {live_mode.site_page(SITE): opened_in}
        with patch.object(live_mode, "usable", return_value=True), patch.object(live_mode, "is_browser", return_value=browser), \
                patch.object(live_mode, "front_window", return_value=None), patch.object(live_mode.ui_tree, "document_url", return_value=address), \
                patch.object(live_mode.ui_tree, "frame_tabs", return_value=[]), patch.object(agent, "open_in_browser", return_value={"ok": False}) as opener:
            task.act("open_url", {"url": SITE})
        return opener.called

    def test_it_opens_again_when_its_window_was_closed(self):
        self.assertTrue(self.opens(hwnd=7, browser=False, address=""))  # Claude is in front, which has no address
        self.assertTrue(self.opens(hwnd=8, browser=True, address=""))  # a new, empty browser window
        self.assertTrue(self.opens(hwnd=5, browser=True, address="https://github.com/"))  # its window shows another page

    def test_it_is_not_opened_twice_in_its_own_window(self):
        self.assertFalse(self.opens(hwnd=5, browser=True, address="https://www.youtube.com/"))
        self.assertFalse(self.opens(hwnd=5, browser=True, address=""))  # a browser that doesn't say


class ASlowGemini(unittest.TestCase):
    def test_it_gets_longer_only_when_it_is_slow(self):
        self.assertEqual(live_mode.unhurried(live_mode.NUDGE_AGAIN, []), live_mode.NUDGE_AGAIN)
        self.assertEqual(live_mode.unhurried(live_mode.NUDGE_AGAIN, [0.6, 0.7, 0.5]), live_mode.NUDGE_AGAIN)  # its usual pace: nothing changes
        slow = live_mode.unhurried(live_mode.NUDGE_AGAIN, [2.1, 2.3, 1.4, 3.2, 0.2])
        self.assertGreater(slow, 2.6)  # what the answer took that was cut off
        self.assertLessEqual(live_mode.unhurried(live_mode.NUDGE_SILENT, [30, 30, 30]), live_mode.SLOW_MOST)  # a stall is still found

    def test_the_log_says_how_much_it_read(self):
        live_mode.STEP.clear()
        self.addCleanup(live_mode.STEP.clear)
        self.assertNotIn("tokens", live_mode.step_line(1, 0))
        live_mode.STEP["_read"] = 31204
        self.assertIn("31204 tokens read", live_mode.step_line(1, 0))


if __name__ == "__main__":
    unittest.main()
