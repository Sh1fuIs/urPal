"""What two requests in the Paint of Windows 10 showed (29 December 2026): "Rectangle" was picked in its list of shapes, lit up, and three frames came out as three lines; and a run of
clicks on the squares of a pattern stopped at the second one with "it didn't work", when all it wanted was a closer look."""
import unittest
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import desktop_apps
import live_mode
import ui_tree
from test_fast_mode import FastSetup, WINDOW, control, quiet
from test_from_the_fourth_live_run import BLUE, WHITE

AREA = (100, 200, 900, 900)


class PickedUp(unittest.TestCase):
    def press(self, framework, tool, kind=50007):
        ui, ran = ui_tree, []
        with patch.object(ui, "_automation"), patch.object(ui, "_method", return_value=lambda *a: None), patch("ui_focus._kind", return_value=kind), \
                patch.object(ui, "_framework", return_value=framework), patch.object(ui, "_selected", return_value=False), \
                patch.object(ui, "_run", side_effect=lambda *a: ran.append(a[1]) or True), patch.object(ui, "_name", return_value="Rectangle"), patch.object(ui, "_release"), \
                patch.object(ui.ctypes, "c_void_p", return_value=True), patch.object(ui.ctypes, "byref"), patch.object(ui.ctypes, "POINTER"), \
                patch.object(ui.LAST, "miss", ""), patch.object(ui.LAST, "tool", tool):
            return ui._press(5, 5), ui.LAST.miss, ran

    def test_a_tool_in_an_older_apps_list_gets_a_real_click(self):
        for framework in ("Win32", "", "WPF"):
            self.assertEqual(self.press(framework, True), (None, ui_tree.PICKED_UP, []), framework)

    def test_any_other_row_is_selected_as_ever(self):
        self.assertEqual(self.press("XAML", True)[0], "Rectangle")  # the newer Paint takes that for the click
        self.assertEqual(self.press("Win32", False)[0], "Rectangle")  # a list with no drawing area beside it

    def test_the_press_knows_it_in_its_own_thread(self):
        said = []
        for tool in (True, False):
            with patch.object(ui_tree, "_press", side_effect=lambda *a: said.append(ui_tree.LAST.tool)), patch.object(ui_tree.LAST, "tool", tool):
                ui_tree.press_at(5, 5)
        self.assertEqual(said, [True, False])

    def test_it_isnt_looked_for_by_its_name_then(self):
        def missed(*a):
            ui_tree.LAST.miss = ui_tree.PICKED_UP
        with patch.object(desktop_apps, "screen_point", return_value=(10, 10)), patch.object(desktop_apps.user32, "WindowFromPoint", return_value=5), \
                patch.object(desktop_apps.user32, "GetAncestor", return_value=7), patch.object(ui_tree, "press_at", side_effect=missed), \
                patch.object(ui_tree, "press_named", return_value="Rectangle") as named, patch.object(ui_tree.LAST, "miss", ""):
            self.assertIsNone(agent.press_in(7, 500, 500, name="Rectangle"))
        named.assert_not_called()  # it would only be selected again


class BesideAPicture(FastSetup):
    def setUp(self):
        super().setUp()
        self.task = live_mode.Task("colour the pattern", quiet)
        self.task.hwnd = self.task.marks_for = WINDOW
        self.task.canvas = AREA
        self.start(patch.object(live_mode, "point_at"))
        self.start(patch.object(live_mode.Task, "off_limits", return_value=""))
        self.start(patch.object(agent, "log_line"))

    def test_only_a_row_beside_the_drawing_area_is_a_tool(self):
        shape, layer = control("listitem", "Rectangle", 230, 60), control("listitem", "Sheet 2", 500, 500)
        self.assertTrue(self.task.tool_in_a_list(shape))
        self.assertFalse(self.task.tool_in_a_list(layer))  # in the picture itself
        with patch.object(live_mode, "is_browser", return_value=True):
            self.assertFalse(self.task.tool_in_a_list(shape))
        self.task.canvas = None
        self.assertFalse(self.task.tool_in_a_list(shape))

    def test_the_click_is_told_that_its_a_tool(self):
        told = []
        rows = {1: control("listitem", "Rectangle", 230, 60), 2: control("button", "Fill", 140, 60)}
        self.task.marks = [rows]
        with patch.object(agent, "click_in_window", side_effect=lambda *a, **k: told.append((a[3], k.get("tool"))) or {"ok": True}), \
                patch.object(self.task, "moved_away", return_value=""), patch.object(ui_tree, "things_at", return_value=[]):
            for number, item in rows.items():
                self.task.click("Paint", {"mark": number, "name": item["name"]})
        self.assertEqual(told, [("Rectangle", True), ("Fill", None)])

    def test_a_square_of_a_pattern_in_a_wide_window_needs_no_closer_look(self):
        def look(hwnd, width=64, rect=None):  # squares of 48 pixels with lines between, in a window of 1920 by 1040
            left, top, wide, high = rect
            rows = [[BLUE if x % 48 < 2 or y % 48 < 2 else WHITE for x in range(left, left + wide)] for y in range(top, top + high)]
            return bytes(colour[part] for part in range(3) for row in rows for colour in row)
        with patch.object(agent, "window_sample", side_effect=look), patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1920, 1040)), \
                patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x * 1920 // 1000, y * 1040 // 1000)):
            self.assertTrue(self.task.plain_spot(412, 485))   # 791, 504: 23 pixels in, and 24 down
            self.assertTrue(self.task.plain_spot(407, 485))   # 781, 504: 13 in from the line on its left
            self.assertFalse(self.task.plain_spot(403, 485))  # 773: 5 in
            self.assertFalse(self.task.plain_spot(50, 50))    # not in the picture

    def test_ten_clicks_in_one_go_arent_going_round_in_circles(self):
        self.task.marks, spots = [{}], [{"name": f"A{n}", "x": 200 + 50 * n, "y": 400} for n in range(1, 11)]
        with patch.object(self.task, "click", side_effect=lambda where, args: agent.clicking_streak("click", "Pattern", "paint.exe") or {"ok": True}), \
                patch.object(live_mode, "front_window", return_value=WINDOW), patch.object(self.task, "title", return_value="Pattern"), patch.object(self.task, "area_look", return_value=b""):
            result = self.task.click_several("Pattern", spots)
        self.assertEqual(result.get("clicked"), "; ".join(spot["name"] for spot in spots), result)
        self.addCleanup(setattr, agent.TASK, "streak", ("", 0))

    def test_a_run_of_clicks_that_needs_one_shows_it_and_says_what_is_left(self):
        did, self.task.marks = [], [{}]

        def click(where, args):
            did.append(args["name"])
            return {"ok": False, "closeup": b"png", "label": args["name"]} if args["name"] == "B1" else {"ok": True}
        spots = [{"name": name, "x": 200 + 100 * n, "y": 400} for n, name in enumerate(("A1", "B1", "C1", "D1"))]
        with patch.object(self.task, "click", side_effect=click), patch.object(live_mode, "front_window", return_value=WINDOW), patch.object(self.task, "title", return_value="Pattern"), \
                patch.object(self.task, "area_look", return_value=b""):
            result = self.task.click_several("Pattern", spots)
        self.assertEqual(did, ["A1", "B1"])
        self.assertEqual(result["closeup"], b"png")  # the frame that Gemini gets
        said = live_mode.tell(result, None)["closeup"]
        self.assertIn("your guess for 'B1'", said)
        self.assertIn("Already clicked, don't click them again: A1.", said)
        self.assertIn("give the 2 still left in one click_several", said)
        alone = live_mode.tell({"ok": False, "closeup": b"png", "label": "B1"}, None)["closeup"]
        self.assertNotIn("Already clicked", alone)
        self.assertNotIn("still left", alone)


if __name__ == "__main__":
    unittest.main()
