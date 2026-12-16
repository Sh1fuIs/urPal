"""Speed-ups from the research on fast computer-use agents: medium-detail screenshots with zoom, screenshots trimmed
in batches so Gemini can reuse the start of each request, several steps per reply with one screenshot at the end,
buttons pressed through Windows, and app links."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent


def picture():
    return {"inlineData": {"mimeType": "image/png", "data": "x"}}


class CacheFriendlyHistory(unittest.TestCase):
    def test_screenshots_are_trimmed_in_batches_not_every_turn(self):
        contents = [{"role": "user", "parts": [picture()]} for _ in range(agent.PRUNE_AT - 1)]
        before = [dict(turn["parts"][0]) for turn in contents]
        agent.prune_screenshots(contents, 1)   # still within PRUNE_AT: nothing earlier changes
        self.assertEqual([turn["parts"][0] for turn in contents], before)
        contents.append({"role": "user", "parts": [picture()]})
        agent.prune_screenshots(contents, 1)   # over: back to KEEP_IMAGES, counting the one coming
        kept = sum("inlineData" in turn["parts"][0] for turn in contents)
        self.assertEqual(kept, agent.KEEP_IMAGES - 1)
        self.assertIn("inlineData", contents[-1]["parts"][0])  # the newest stay

    def test_images_are_asked_for_in_medium_detail(self):
        self.assertEqual(agent.IMAGE_DETAIL, "MEDIA_RESOLUTION_MEDIUM")
        self.assertIn("mediaResolution", agent.OPTIONAL_SETTINGS)


class OneScreenshotPerReply(unittest.TestCase):
    def tearDown(self):
        agent.TASK.more_after = False

    def test_steps_before_the_last_skip_the_screenshot(self):
        agent.TASK.more_after = True
        with patch.object(agent.desktop_apps, "screenshot_png") as shot, patch.object(agent.time, "sleep"):
            result = agent.with_screenshot(1, {"ok": True})
        shot.assert_not_called()
        self.assertNotIn("_png", result)

    def test_the_last_step_gets_its_screenshot(self):
        agent.TASK.more_after = False
        with patch.object(agent.desktop_apps, "screenshot_png", return_value=(b"png", False)), \
             patch.object(agent.time, "sleep"):
            self.assertEqual(agent.with_screenshot(1, {"ok": True})["_png"], b"png")


class Zoom(unittest.TestCase):
    def test_zoom_takes_a_close_up_and_warns_about_positions(self):
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="WhatsApp"), \
             patch.object(agent.desktop_apps, "screenshot_png", return_value=(b"png", False)) as shot:
            result = agent.look_at_window("WhatsApp", lambda *a, **k: None, [0, 0, 500, 200])
        self.assertEqual(shot.call_args.kwargs["region"], (0, 0, 500, 200))
        self.assertIn("NOT window positions", result["note"])


class PressThroughWindows(unittest.TestCase):
    def test_a_window_on_top_means_a_real_click_not_a_press(self):
        with patch.object(agent.desktop_apps, "screen_point", return_value=(10, 10)), \
             patch.object(agent.desktop_apps.user32, "WindowFromPoint", return_value=5), \
             patch.object(agent.desktop_apps.user32, "GetAncestor", return_value=99), \
             patch.object(agent.desktop_apps, "own_popup", return_value=False), \
             patch.object(agent.ui_tree, "press_at") as press:
            self.assertIsNone(agent.press_in(7, 500, 500))
        press.assert_not_called()

    def test_a_menu_the_app_opened_itself_is_pressed_without_the_mouse(self):
        with patch.object(agent.desktop_apps, "screen_point", return_value=(10, 10)), \
             patch.object(agent.desktop_apps.user32, "WindowFromPoint", return_value=5), \
             patch.object(agent.desktop_apps.user32, "GetAncestor", return_value=99), \
             patch.object(agent.desktop_apps, "own_popup", return_value=True), \
             patch.object(agent.ui_tree, "press_at", return_value="Folder") as press:
            self.assertEqual(agent.press_in(7, 500, 500), "Folder")
        press.assert_called_once_with(10, 10)

    def test_its_own_button_is_pressed(self):
        with patch.object(agent.desktop_apps, "screen_point", return_value=(10, 10)), \
             patch.object(agent.desktop_apps.user32, "WindowFromPoint", return_value=5), \
             patch.object(agent.desktop_apps.user32, "GetAncestor", return_value=7), \
             patch.object(agent.ui_tree, "press_at", return_value="Send") as press:
            self.assertEqual(agent.press_in(7, 500, 500), "Send")
        press.assert_called_once_with(10, 10)


class PressByName(unittest.TestCase):
    def press(self, at_spot, by_name, on_top=7, double=False):
        with patch.object(agent.desktop_apps, "screen_point", return_value=(10, 10)), \
             patch.object(agent.desktop_apps.user32, "WindowFromPoint", return_value=5), \
             patch.object(agent.desktop_apps.user32, "GetAncestor", return_value=on_top), \
             patch.object(agent.desktop_apps, "own_popup", return_value=False), \
             patch.object(agent.ui_tree, "press_at", return_value=at_spot), \
             patch.object(agent.ui_tree, "press_named", return_value=by_name) as named:
            return agent.press_in(7, 500, 500, double, name="Pause (k)"), named

    def test_a_hidden_player_button_is_pressed_by_its_name(self):
        pressed, named = self.press(None, "Pause (k)")
        self.assertEqual(pressed, "Pause (k)")
        named.assert_called_once_with(7, "Pause (k)", 10, 10)

    def test_a_covered_spot_still_presses_the_named_control(self):
        self.assertEqual(self.press(None, "Pause (k)", on_top=99)[0], "Pause (k)")

    def test_the_spot_comes_first_and_costs_no_search(self):
        pressed, named = self.press("Pause (k)", "x")
        named.assert_not_called()

    def test_no_such_name_means_the_mouse(self):
        self.assertIsNone(self.press(None, None)[0])

    def test_a_double_click_is_never_by_name(self):
        pressed, named = self.press(None, "Pause (k)", double=True)
        named.assert_not_called()


class TypingWhereTheFocusIs(unittest.TestCase):
    def setUp(self):
        self.task = agent.TASK
        agent.TASK = type("T", (), {})()
        self.addCleanup(setattr, agent, "TASK", self.task)

    def type(self, focused):
        with patch.object(agent, "target_window", return_value=(7, None)), \
             patch.object(agent.desktop_apps, "is_terminal", return_value=False), \
             patch.object(agent.desktop_keys, "title", return_value="Documents - File Explorer"), \
             patch.object(agent.desktop_keys, "program", return_value="explorer.exe"), \
             patch.object(agent.desktop_apps, "screen_point", return_value=(300, 300)), \
             patch.object(agent.ui_tree, "focus_box_at", return_value=focused), \
             patch.object(agent.desktop_apps, "click_text_box", return_value={"ok": True}) as click, \
             patch.object(agent.desktop_apps, "type_into", return_value={"ok": True, "window": "Documents"}), \
             patch.object(agent.answer_memory, "record_action"), patch.object(agent.time, "sleep"):
            agent.type_in_window("Documents", "urPal test", False, lambda *a, **k: None, "p", at=(300, 300))
        return click

    def test_a_box_that_already_has_the_focus_is_not_clicked_so_its_highlighted_name_is_replaced(self):
        self.type(True).assert_not_called()

    def test_any_other_box_is_clicked_first(self):
        self.type(False).assert_called_once()


class ReplaceConfirmations(unittest.TestCase):
    def test_yes_in_a_replace_or_delete_box_is_risky(self):
        self.assertTrue(agent.confirms_loss("Confirm Folder Replace", "Yes"))
        self.assertTrue(agent.confirms_loss("Replace or Skip Files", "Replace the file in the destination"))
        self.assertTrue(agent.confirms_loss("Delete File", "Yes"))

    def test_ordinary_yes_and_replace_words_elsewhere_are_not(self):
        self.assertFalse(agent.confirms_loss("Documents - File Explorer", "Yes"))
        self.assertFalse(agent.confirms_loss("Confirm Folder Replace", "No"))
        self.assertFalse(agent.confirms_loss("Settings", "OK"))


class ScrollWithoutTheMouse(unittest.TestCase):
    def scroll(self, moved):
        with patch.object(agent, "target_window", return_value=(7, None)), \
             patch.object(agent.desktop_keys, "title", return_value="Documents - File Explorer"), \
             patch.object(agent.desktop_apps, "screen_point", return_value=(300, 300)), \
             patch.object(agent.ui_tree, "scroll_at", return_value=moved), \
             patch.object(agent.desktop_apps, "scroll", return_value={"ok": True}) as mouse, \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, w=0: r), patch.object(agent, "show_buddy"):
            result = agent.scroll_window("Documents", "down", 5, 500, 500, lambda *a, **k: None)
        return result, mouse

    def test_a_list_windows_can_scroll_is_scrolled_without_the_mouse(self):
        result, mouse = self.scroll(True)
        self.assertTrue(result["ok"])
        mouse.assert_not_called()

    def test_something_windows_cant_scroll_uses_the_mouse_wheel(self):
        result, mouse = self.scroll(None)
        mouse.assert_called_once()


class KeySequences(unittest.TestCase):
    def test_a_sum_goes_in_as_one_sequence_of_keys(self):
        self.assertEqual(agent.desktop_apps.parse_keys("1 2 ctrl+q + @ 1 4 4 enter"),
                         [("1",), ("2",), ("ctrl", "q"), ("shift", "="), ("shift", "2"), ("1",), ("4",), ("4",), ("enter",)])
        self.assertEqual(agent.desktop_apps.parse_keys("144"), [("1",), ("4",), ("4",)])

    def test_combos_still_work(self):
        self.assertEqual(agent.desktop_apps.parse_keys("ctrl+s, enter"), [("ctrl", "s"), ("enter",)])
        self.assertEqual(agent.desktop_apps.parse_keys("shift+delete"), [("shift", "delete")])


class AppLinks(unittest.TestCase):
    def test_only_place_links_open(self):
        with patch.object(agent.os, "startfile", create=True) as start, \
             patch.object(agent.answer_memory, "record_action"):
            self.assertTrue(agent.open_link("ms-settings:bluetooth", lambda *a, **k: None, "p")["ok"])
            for bad in ("C:\\\\Windows\\\\System32\\\\cmd.exe", "file:///C:/x.bat", "https://example.com", "javascript:x"):
                self.assertFalse(agent.open_link(bad, lambda *a, **k: None, "p")["ok"])
        start.assert_called_once_with("ms-settings:bluetooth")


if __name__ == "__main__":
    unittest.main()
