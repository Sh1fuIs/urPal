"""ui_tree._press: pressing a link or button through Windows instead of moving the user's mouse. Windows' interface is
faked: the test never touches the real screen."""
import ctypes
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ui_focus
import ui_tree

TEXT, LINK, LIST_ITEM, TAB, TREE_ITEM, BUTTON, CELL = 50020, 50005, 50007, 50019, 50024, 50000, 50004


class FakeWindows:
    """A chain of elements under the point (innermost first), each with a kind, a name and the patterns it has."""

    def __init__(self, chain):
        self.chain = chain  # [(kind, name, {pattern ids})]
        self.done = []

    def method(self, obj, index, *types):
        def call(*args):
            if index == 7:  # ElementFromPoint: the innermost element
                args[-1]._obj.value = 1
            elif index == 3:
                self.done.append(("invoke or select", obj.value))
            elif index == 4:
                self.done.append(("default action", obj.value))
            return 0
        return call

    def pattern(self, element, pattern_id, iid):
        kind, name, patterns = self.chain[element.value - 1]
        return ctypes.c_void_p(element.value) if pattern_id in patterns else ctypes.c_void_p()

    def run(self, double=False):
        at = lambda e: self.chain[e.value - 1]  # noqa: E731
        with patch.object(ui_tree, "_automation", return_value=ctypes.c_void_p(99)), \
             patch.object(ui_tree, "_method", side_effect=self.method), \
             patch.object(ui_tree, "_pattern", side_effect=self.pattern), \
             patch.object(ui_tree, "_release"), patch.object(ui_tree, "_enabled", return_value=True), \
             patch.object(ui_tree, "_name", side_effect=lambda e: at(e)[1]), \
             patch.object(ui_focus, "_kind", side_effect=lambda e: at(e)[0]), \
             patch.object(ui_focus, "_parent", side_effect=lambda e: ctypes.c_void_p(e.value + 1 if e.value < len(self.chain) else 0)):
            return ui_tree._press(10, 10, double)


class PressWithoutMouse(unittest.TestCase):
    def test_a_click_in_a_web_search_box_puts_the_cursor_there_without_the_mouse(self):
        windows = FakeWindows([(CELL, "Search Wikipedia", set()), (50026, "", set()), (50030, "Wikipedia", set())])
        self.assertEqual(windows.run(), "Search Wikipedia")
        self.assertEqual(windows.done, [("invoke or select", 1)])  # method 3 of the box: SetFocus

    def test_a_web_link_without_invoke_is_pressed_by_its_default_action(self):
        windows = FakeWindows([(TEXT, "Tenzing Norgay", set()), (LINK, "Tenzing Norgay", {ui_tree.LEGACY_PATTERN})])
        self.assertEqual(windows.run(), "Tenzing Norgay")
        self.assertEqual(windows.done, [("default action", 2)])

    def test_invoke_is_still_used_first_where_there_is_one(self):
        windows = FakeWindows([(LINK, "Downloads", {ui_tree.INVOKE_PATTERN, ui_tree.LEGACY_PATTERN})])
        self.assertEqual(windows.run(), "Downloads")
        self.assertEqual(windows.done, [("invoke or select", 1)])

    def test_a_tab_is_pressed_by_its_default_action(self):
        windows = FakeWindows([(TAB, "Music", {ui_tree.LEGACY_PATTERN})])
        self.assertEqual(windows.run(), "Music")

    def test_a_click_on_a_file_selects_it_and_never_opens_it(self):
        windows = FakeWindows([(CELL, "Date modified", set()),
                               (LIST_ITEM, "report.pdf", {ui_tree.LEGACY_PATTERN, ui_tree.SELECTION_PATTERN})])
        self.assertEqual(windows.run(), "report.pdf")
        self.assertEqual(windows.done, [("invoke or select", 2)])  # Select, not the default action (Open)

    def test_a_double_click_on_a_file_opens_it(self):
        windows = FakeWindows([(CELL, "Date modified", set()),
                               (LIST_ITEM, "urPal test", {ui_tree.LEGACY_PATTERN, ui_tree.SELECTION_PATTERN})])
        self.assertEqual(windows.run(double=True), "urPal test")
        self.assertEqual(windows.done, [("default action", 2)])

    def test_a_click_in_file_explorers_left_pane_selects_the_place(self):
        windows = FakeWindows([(TREE_ITEM, "Documents (pinned)", {ui_tree.SELECTION_PATTERN})])
        self.assertEqual(windows.run(), "Documents (pinned)")

    def test_a_double_click_on_a_button_uses_the_mouse(self):
        windows = FakeWindows([(BUTTON, "Play", {ui_tree.INVOKE_PATTERN})])
        self.assertIsNone(windows.run(double=True))
        self.assertEqual(windows.done, [])

    def test_a_list_item_without_the_new_select_is_selected_the_old_way(self):
        # File Explorer's Home page: its folders have only the older interface.
        windows = FakeWindows([(LIST_ITEM, "Documents", {ui_tree.LEGACY_PATTERN})])
        self.assertEqual(windows.run(), "Documents")
        self.assertEqual(windows.done, [("invoke or select", 1)])  # Select, never DoDefaultAction (Open)

    def test_a_list_item_with_no_way_to_select_it_uses_the_mouse(self):
        windows = FakeWindows([(LIST_ITEM, "Shorts", set())])
        self.assertIsNone(windows.run())
        self.assertEqual(windows.done, [])


class PressedByName(unittest.TestCase):
    """_press_named, with several things of that name in the window."""

    def press(self, things, rows=True, at=(120, 22)):
        """The number of the one that was pressed. things: (kind, its rect) each."""
        pressed, freed = [], []

        def method(obj, index, *types):
            def call(*args):
                if index == 6:  # ElementFromHandle
                    args[-1]._obj.value = 99
                elif index == 43:  # get_CurrentBoundingRectangle
                    rect = args[-1]._obj
                    rect.left, rect.top, rect.right, rect.bottom = things[obj.value - 1][1]
                return 0
            return call
        with patch.object(ui_tree, "_automation", return_value=ctypes.c_void_p(99)), patch.object(ui_tree, "_method", side_effect=method), patch.object(ui_tree, "_dialog_inside", return_value=False), \
                patch.object(ui_tree, "_all_of", return_value=[ctypes.c_void_p(n + 1) for n in range(len(things))]), patch.object(ui_tree, "_enabled", return_value=True), \
                patch.object(ui_focus, "_kind", side_effect=lambda e: things[e.value - 1][0]), patch.object(ui_tree, "_run", side_effect=lambda element, *_: not pressed.append(element.value)), \
                patch.object(ui_tree, "_release", side_effect=lambda e: freed.append(e.value)):
            self.assertEqual(ui_tree._press_named(5, "Charts", *at, rows), "Charts" if pressed else None)
        self.assertEqual(sorted(n for n in freed if n and n != 99), list(range(1, len(things) + 1)))  # each let go of, once
        return pressed[0] if pressed else None

    def test_the_link_in_a_row_is_pressed_and_not_the_row(self):
        # Real: Roblox's menu, with a box over the page. Row and link have one name and one place; the row was pressed, and the box got the click. Windows calls that a success.
        here, small, far = (0, 0, 240, 44), (10, 10, 70, 34), (900, 600, 960, 624)
        for things, right in (([(LIST_ITEM, here), (LINK, here)], 2), ([(LINK, here), (LIST_ITEM, here)], 1), ([(LIST_ITEM, here), (LINK, small)], 2), ([(LIST_ITEM, here), (BUTTON, small), (LINK, far)], 2)):
            self.assertEqual(self.press(things), right, things)

    def test_a_row_without_a_link_is_pressed_itself(self):
        here, far = (0, 0, 240, 44), (900, 600, 960, 624)
        for things, right in (([(LIST_ITEM, here)], 1), ([(LINK, far), (LIST_ITEM, here)], 2), ([(LIST_ITEM, far), (LIST_ITEM, here), (LINK, far)], 2)):  # another one's link is another thing
            self.assertEqual(self.press(things), right, things)

    def test_of_several_links_the_nearest(self):
        self.assertEqual(self.press([(LINK, (900, 600, 960, 624)), (LINK, (0, 0, 240, 44)), (BUTTON, (0, 90, 240, 134))]), 2)

    def test_rows_only_where_they_may_be_pressed(self):
        here, far = (0, 0, 240, 44), (900, 600, 960, 624)
        self.assertIsNone(self.press([(LIST_ITEM, here)], rows=False))  # File Explorer: it would open the file
        self.assertEqual(self.press([(LIST_ITEM, here), (LINK, far)], rows=False), 2)


class FilesAreNotTextBoxes(unittest.TestCase):
    """A file in File Explorer has a value that can be changed (its name, for renaming): typing there would jump to a
    file by its letters, and Enter would open it."""

    def takes_text(self, kind, value=True):
        with patch.object(ui_focus, "_kind", return_value=kind), \
             patch.object(ui_focus, "_flag", side_effect=lambda e, prop: value if prop == ui_focus.VALUE_PATTERN else False):
            return ui_focus._takes_text(ctypes.c_void_p(1))

    def test_a_file_or_folder_is_not_a_text_box(self):
        self.assertFalse(self.takes_text(LIST_ITEM))
        self.assertFalse(self.takes_text(TREE_ITEM))
        self.assertFalse(self.takes_text(BUTTON))

    def test_a_real_box_still_is(self):
        self.assertTrue(self.takes_text(CELL))  # an edit control
        self.assertTrue(self.takes_text(50003))  # an editable combo box
        self.assertTrue(self.takes_text(50033))  # a pane with a value that can be changed (a web editor)


if __name__ == "__main__":
    unittest.main()
