"""Typing lands in the box that was meant, and checking it never selects a whole page.

Once on YouTube, "type core into Search" clicked the magnifier (a button also called Search) instead of the search
box, and the check after pasting pressed Ctrl+A with no box focused, selecting the whole page.
"""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import ui_focus


def item(kind, name, x, y):
    return {"kind": kind, "name": name, "value": "", "password": False, "enabled": True, "x": x, "y": y}


SEARCH_BAR = [item("textbox", "Search", 400, 60), item("button", "Search", 640, 60), item("link", "Home", 40, 60)]


class TheBoxThatWasMeant(unittest.TestCase):
    def test_typing_into_a_name_picks_the_text_box_over_the_button_with_the_same_name(self):
        found, _ = agent.find_box(SEARCH_BAR, "Search")
        self.assertEqual(found["kind"], "textbox")
        self.assertEqual(found["x"], 400)

    def test_a_combo_box_counts_as_a_box(self):
        found, _ = agent.find_box([item("combobox", "Address and search bar", 300, 20),
                                   item("button", "Address and search bar", 500, 20)], "Address and search bar")
        self.assertEqual(found["kind"], "combobox")

    def test_with_no_box_of_that_name_the_usual_finder_answers(self):
        found, _ = agent.find_box(SEARCH_BAR, "Home")
        self.assertEqual(found["kind"], "link")
        self.assertEqual(agent.find_box(SEARCH_BAR, "Settings"), (None, "missing"))

    def test_clicking_still_prefers_the_button(self):
        found, _ = agent.find_named(SEARCH_BAR, "Search")
        self.assertEqual(found["kind"], "button")

    def test_fast_urpal_types_into_the_box_not_the_button(self):
        import live_mode
        task = live_mode.Task("search core", lambda *a, **k: None)
        task.hwnd = 7
        seen = {}
        with patch.object(agent, "visible_controls", return_value=SEARCH_BAR), \
             patch.object(task, "where", return_value="YouTube"), \
             patch.object(agent, "type_in_window", side_effect=lambda where, text, new, emit, prompt, at=None, **k: (
                 seen.update(at=at), {"ok": True})[1]):
            task.act("type_text", {"into": "Search", "text": "core"})
        self.assertEqual(seen["at"], (400, 60))


class CheckingNeverSelectsAPage(unittest.TestCase):
    def paste(self, in_box, readable=None):
        apps = agent.desktop_apps
        pressed = []
        with patch.object(apps, "bring_to_front", return_value=True), \
             patch.object(apps.keys, "title", return_value="YouTube - Google Chrome"), \
             patch.object(ui_focus, "focus_is_password", return_value=False), \
             patch.object(ui_focus, "focus_in_text_box", return_value=in_box), \
             patch.object(apps.keys, "get_clipboard", return_value=""), \
             patch.object(apps.keys, "set_clipboard"), \
             patch.object(apps.user32, "GetForegroundWindow", return_value=5), \
             patch.object(apps.keys, "tap", side_effect=lambda *keys: pressed.append(keys)), \
             patch.object(apps.keys, "focused_text", side_effect=lambda: (pressed.append(("ctrl", "a")), "core")[1]), \
             patch.object(apps, "control_text", return_value=readable), \
             patch.object(apps, "screenshot_png", return_value=(b"png", False)), \
             patch.object(apps.time, "sleep"):
            return apps.type_into(5, "core"), pressed

    def test_where_windows_cant_tell_if_the_cursor_is_in_a_box_ctrl_a_is_never_pressed(self):
        result, pressed = self.paste(in_box=None)
        self.assertNotIn(("ctrl", "a"), pressed)
        self.assertEqual(pressed, [("ctrl", "v")])
        self.assertFalse(result["verified"])  # checked on a screenshot instead
        self.assertIn("screenshot", result["note"])

    def test_inside_a_known_text_box_the_text_is_read_back(self):
        result, pressed = self.paste(in_box=True)
        self.assertIn(("ctrl", "a"), pressed)
        self.assertTrue(result["verified"])

    def test_a_box_that_shows_its_text_needs_no_select_all(self):
        result, pressed = self.paste(in_box=True, readable="core")
        self.assertNotIn(("ctrl", "a"), pressed)
        self.assertTrue(result["verified"])


class TheClipboardCantBeUsed(unittest.TestCase):
    def test_what_the_user_copied_before_is_never_pasted_instead(self):
        apps, pressed = agent.desktop_apps, []
        with patch.object(apps, "bring_to_front", return_value=True), \
             patch.object(apps.keys, "title", return_value="Maya - Chat"), \
             patch.object(ui_focus, "focus_is_password", return_value=False), \
             patch.object(ui_focus, "focus_in_text_box", return_value=True), \
             patch.object(apps, "by_letters", return_value=False), \
             patch.object(apps.ui_tree, "focused_value", return_value=None), \
             patch.object(apps.keys, "get_clipboard", return_value="my password"), \
             patch.object(apps.keys, "open_clipboard", return_value=False), \
             patch.object(apps.user32, "GetForegroundWindow", return_value=5), \
             patch.object(apps.keys, "tap", side_effect=lambda *keys: pressed.append(keys)), \
             patch.object(apps, "control_text", return_value=None), \
             patch.object(apps, "screenshot_png", return_value=(b"png", False)), \
             patch.object(apps.time, "sleep"):
            result = apps.type_into(5, "See you at 6")
        self.assertNotIn(("ctrl", "v"), pressed)
        self.assertFalse(result["ok"])
        self.assertIn("clipboard", result["error"])


if __name__ == "__main__":
    unittest.main()
