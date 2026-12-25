"""Little windows that belong to another one: which of them is the dialog somebody has to answer, and which is only shown. And what a look at the end is told of what was typed."""
import unittest
from unittest.mock import patch

import _isolate  # noqa: F401

import agents
import desktop_apps
import live_mode

PAINT, BAR, SAVE, REPLACE = 1, 2, 3, 4
CHROME, BUBBLE, FIND, OTHER = 11, 12, 13, 21
NO_ACTIVATE = live_mode.NO_ACTIVATE


class Windows:
    """Pretend windows, front-most first: number -> (the one it belongs to, whether it's switched on, whether it can take the keyboard)."""

    def __init__(self, active=None, front=None, **_):
        self.all, self.active, self.front = {}, active or {}, front

    def GetWindow(self, hwnd, which):
        if which == 4:  # GW_OWNER
            return self.all[hwnd][0]
        owned = [h for h, (owner, on, _) in self.all.items() if owner == hwnd and on]  # GW_ENABLEDPOPUP: the first one, whatever it is
        return owned[0] if owned else hwnd

    def GetAncestor(self, hwnd, _):
        while self.all[hwnd][0]:
            hwnd = self.all[hwnd][0]
        return hwnd

    def GetWindowLongW(self, hwnd, _):
        return 0 if self.all[hwnd][2] else NO_ACTIVATE

    def GetLastActivePopup(self, hwnd):
        return self.active.get(hwnd, hwnd)

    def IsWindow(self, hwnd):
        return hwnd in self.all

    IsWindowVisible = IsWindow

    def IsIconic(self, _):
        return False

    def IsWindowEnabled(self, hwnd):
        return self.all[hwnd][1]

    def GetForegroundWindow(self):
        return self.front


class LittleWindows(unittest.TestCase):
    def on(self, windows, **more):
        desk = Windows(**more)
        desk.all = windows
        for one in (patch.object(desktop_apps, "user32", desk), patch.object(desktop_apps, "all_windows", side_effect=lambda: list(desk.all)),
                    patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": f"window {hwnd}", "app": "app"}), patch.object(desktop_apps, "bring_to_front")):
            one.start()
            self.addCleanup(one.stop)
        return desk

    def test_the_save_window_is_the_dialog_not_the_bar_for_the_font(self):
        self.on({SAVE: (PAINT, True, True), BAR: (PAINT, True, False), PAINT: (None, False, True)})
        self.assertEqual(live_mode.dialog_over(PAINT), SAVE)
        self.on({BAR: (PAINT, True, False), SAVE: (PAINT, True, True), PAINT: (None, False, True)})  # and when the bar lies on top of it
        self.assertEqual(live_mode.dialog_over(PAINT), SAVE)

    def test_a_question_over_the_save_window_comes_first(self):
        self.on({BAR: (PAINT, True, False), REPLACE: (SAVE, True, True), SAVE: (PAINT, False, True), PAINT: (None, False, True)})
        self.assertEqual(live_mode.dialog_over(PAINT), REPLACE)
        self.assertEqual(live_mode.dialog_over(SAVE), REPLACE)

    def test_only_the_bar_there_is_no_dialog_yet(self):
        self.on({BAR: (PAINT, True, False), PAINT: (None, False, True)}, active={PAINT: BAR})
        self.assertIsNone(live_mode.dialog_over(PAINT))

    def test_a_task_goes_on_in_the_save_window(self):
        self.on({BAR: (PAINT, True, False), SAVE: (PAINT, True, True), PAINT: (None, False, True)}, front=SAVE)
        task = live_mode.Task("save it", lambda *a, **k: None)
        task.hwnd = PAINT
        with patch.object(live_mode.agent, "log_line"):
            self.assertTrue(task.behind_dialog())
        self.assertEqual(task.hwnd, SAVE)

    def test_a_box_of_the_save_window_is_no_text_on_the_drawing(self):
        self.on({SAVE: (PAINT, True, True), PAINT: (None, False, True)})
        task = live_mode.Task("save it", lambda *a, **k: None)
        task.canvas, task.marks_for = (100, 100, 900, 900), PAINT
        with patch.object(live_mode.ui_tree, "focus_info", return_value={"rect": (400, 400, 500, 420)}), patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)):
            for task.hwnd, wanted in ((PAINT, True), (SAVE, False)):
                self.assertEqual(task.text_in_drawing({"name": ""}), wanted)

    def test_translate_this_page_is_not_where_somebody_works(self):
        page = {BUBBLE: (CHROME, True, True), CHROME: (None, True, True), OTHER: (None, True, True)}
        self.on(page)
        self.assertEqual(live_mode.front_window(), CHROME)
        self.on(page, active={CHROME: BUBBLE})  # somebody clicked into it: now it is
        self.assertEqual(live_mode.front_window(), BUBBLE)

    def test_a_dialog_nobody_was_in_yet_still_counts(self):
        self.on({SAVE: (CHROME, True, True), CHROME: (None, False, True)})
        self.assertEqual(live_mode.front_window(), SAVE)

    def test_a_window_of_a_hidden_one_is_a_window_like_any_other(self):
        desk = self.on({FIND: (99, True, True), CHROME: (None, True, True)})
        desk.all = {**desk.all, 99: (None, True, True)}
        with patch.object(desktop_apps, "all_windows", return_value=[FIND, CHROME]):  # its owner isn't one that shows
            self.assertEqual(live_mode.front_window(), FIND)

    def test_an_agent_works_in_its_page_not_in_the_bubble_over_it(self):
        member = agents.Member.__new__(agents.Member)
        member.windows = [CHROME]
        self.on({OTHER: (None, True, True), BUBBLE: (CHROME, True, True), CHROME: (None, True, True)})
        self.assertEqual(member.front(), CHROME)
        self.on({SAVE: (CHROME, True, True), CHROME: (None, False, True)})
        self.assertEqual(member.front(), SAVE)


class WhatWasTyped(unittest.TestCase):
    LINES = "Mount Kilimanjaro: 5,895 metres\nMont Blanc: 4,805.59 metres\nDifference: 1,089.41 metres higher"

    def test_a_few_lines_are_told_whole(self):
        for said in (live_mode.in_short("type_text", {"text": self.LINES}), live_mode.in_short("keyboard", {"steps": [{"text": self.LINES}]})):
            self.assertIn("'Mount Kilimanjaro: 5,895 metres Mont Blanc: 4,805.59 metres Difference: 1,089.41 metres higher'", said)

    def test_a_long_text_has_its_start_its_end_and_a_note(self):
        said = live_mode.in_short("type_text", {"text": "Start " + "word " * 200 + "the end"})
        self.assertLess(len(said), 340)
        self.assertRegex(said, r"^type text 'Start word .*shortened only in this list, it has 1013 characters.* the end'$")

    def test_a_very_long_task_says_that_there_was_more(self):
        task = live_mode.Task("write them all", lambda *a, **k: None)
        task.story = [f"type text '{'x' * 200}{n}'" for n in range(3)]
        self.assertTrue(task.steps_told().startswith("1. type text"))
        task.story = [f"type text '{'x' * 200}{n}'" for n in range(40)]
        said = task.steps_told()
        self.assertRegex(said, r"^\[the steps before these aren't listed here\] \d+\. type text 'x")
        self.assertTrue(said.endswith("39'"))
        self.assertLess(len(said), live_mode.REVIEW_LENGTH + 60)


if __name__ == "__main__":
    unittest.main()
