"""read_window lists a window's controls from Windows UI Automation, with click points in the same 0-1000 frame
as click_in_window, so urPal can find and click things without a screenshot."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import ui_tree


def item(kind, name, rect, value="", enabled=True, password=False):
    return {"kind": kind, "name": name, "value": value, "enabled": enabled, "password": password, "rect": rect}


WINDOW = (100, 50, 1000, 500)  # left, top, width, height


class ReadWindow(unittest.TestCase):
    def lines(self, items):
        with patch.object(agent.desktop_apps, "visible_rect", return_value=WINDOW), \
             patch.object(agent.ui_tree, "controls", return_value=items):
            return agent.window_lines(1)

    def test_click_points_use_the_screenshot_frame(self):
        lines = self.lines([item("button", "Attach", (590, 280, 610, 320)),
                            item("textbox", "Search", (100, 50, 300, 70), value="docx")])
        self.assertEqual(lines, ['button "Attach" @500,500', 'textbox "Search" = "docx" @100,20'])

    def test_off_screen_things_are_left_out(self):
        self.assertEqual(self.lines([item("listitem", "Old chat", (200, 900, 400, 950))]), [])

    def test_password_boxes_never_show_what_is_typed(self):
        lines = self.lines([item("textbox", "Password", (200, 100, 400, 120), value="hunter2", password=True)])
        self.assertNotIn("hunter2", lines[0])
        self.assertIn("(password box)", lines[0])

    def test_disabled_buttons_say_so(self):
        self.assertIn("(disabled)", self.lines([item("button", "Send", (200, 100, 260, 120), enabled=False)])[0])

    def test_long_windows_keep_every_button(self):
        texts = [item("text", f"line {i}", (110, 60 + i, 300, 61 + i)) for i in range(300)]
        lines = self.lines(texts + [item("button", "Send", (900, 400, 960, 430))])
        self.assertEqual(len(lines), agent.READ_LIMIT)
        self.assertTrue(any(line.startswith('button "Send"') for line in lines))

    def test_little_to_list_points_to_a_screenshot(self):
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="A game"), \
             patch.object(agent, "window_lines", return_value=[]):
            result = agent.read_window("game", lambda *a, **k: None)
        self.assertIn("look_at_window", result["note"])


class WakingChromiumApps(unittest.TestCase):
    def test_an_app_that_lists_only_its_title_bar_is_asked_again(self):
        asleep = [item("button", "Close", (0, 0, 9, 9)), item("document", "", (0, 0, 9, 9))]
        awake = asleep + [item("button", f"b{i}", (0, 10, 9, 19)) for i in range(20)]
        ui_tree.WOKEN.discard(42)
        with patch.object(ui_tree, "_once", side_effect=[asleep, asleep, awake]), patch.object(ui_tree.time, "sleep"):
            self.assertEqual(len(ui_tree.controls(42)), 22)
        self.assertIn(42, ui_tree.WOKEN)


if __name__ == "__main__":
    unittest.main()
