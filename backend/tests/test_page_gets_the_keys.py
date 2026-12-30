"""Keys for a page that nothing in has the keyboard, and the picture after a key in a drawing. Real: a game's window came up behind the others and was brought forward; for 60 s no key got there, until a click by
chance. Then every hop (0.9 s) was looked at after 0.2 s, 25 "wait" rounds went by, and nobody saw it land: 154 s for a thing of seconds."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import ctypes
import threading
import time
import unittest
from unittest.mock import patch

import agent
import desktop_apps
import live_mode
import read_screen
import ui_focus
import ui_tree
from test_in_a_game import in_game

FRAME, PAGE, THING, BOX = 11, 12, 13, 14


class IntoThePage(unittest.TestCase):
    """ui_tree.keys_into_page, with Windows' list of what's there faked."""

    def ask(self, focused, boxes=False, page=PAGE, on_page=(PAGE, THING), text=(BOX,)):
        given = []

        def method(ptr, index, *types):
            def call(this, *args):
                if index == 8 and this.value == 99:
                    if focused is None:
                        raise OSError("nothing has it")
                    args[0]._obj.value = focused
                elif index == 6 and this.value == 99:
                    args[1]._obj.value = FRAME
                elif index == 23:
                    args[2]._obj.value = 50
                elif index == 5:
                    args[2]._obj.value = page
                elif index == 3:
                    given.append(this.value)
            return call
        with patch.object(ui_tree, "_automation", return_value=ctypes.c_void_p(99)), patch.object(ui_tree, "_method", side_effect=method), patch.object(ui_tree, "_release"), \
                patch.object(ui_tree, "_page_around", side_effect=lambda e: (e.value in on_page, None)), patch.object(ui_focus, "_takes_text", side_effect=lambda e: e.value in text):
            return ui_tree.keys_into_page(7, boxes), given

    def test_the_page_gets_it_when_only_the_window_has_it(self):
        self.assertEqual(self.ask(FRAME), (True, [PAGE]))

    def test_and_when_nothing_has_it(self):
        self.assertEqual(self.ask(None), (True, [PAGE]))

    def test_it_stays_with_what_has_it_in_the_page(self):
        for focused in (PAGE, THING):
            self.assertEqual(self.ask(focused), (False, []))
            self.assertEqual(self.ask(focused, boxes=True), (False, []))

    def test_a_box_of_the_browsers_own_keeps_it_unless_a_key_came_to_nothing(self):
        self.assertEqual(self.ask(BOX), (False, []))
        self.assertEqual(self.ask(BOX, boxes=True), (True, [PAGE]))

    def test_a_window_with_no_page_is_left_alone(self):
        self.assertEqual(self.ask(FRAME, page=None), (False, []))


class Drawn:
    """A drawing that shows b"0" and goes through `after` once a key came to it: [(seconds since the key, what it shows)]."""

    def __init__(self, after, deaf=False):
        self.after, self.deaf, self.pressed_at, self.pressed, self.shows = after, deaf, None, 0, b"0"

    def press(self, *_, **__):
        self.pressed += 1
        if not self.deaf:
            self.pressed_at = time.time()
        return {"ok": True, "pressed": ["space"]}

    def look(self, *_):
        since = time.time() - self.pressed_at if self.pressed_at else -1
        return next((shows for at, shows in reversed(self.after) if since >= at), self.shows)


class AfterAKey(unittest.TestCase):
    def press(self, drawn, focus=lambda *a: False, web=True, **more):
        task = in_game("play it", frame_look=b"\0" * 9, **more)
        log = []
        for p in (patch.object(live_mode.Task, "drawn_at", return_value=(0, 0, 9, 9)), patch.object(live_mode.Task, "focus", return_value={}), patch.object(live_mode.Task, "title", return_value="A page"),
                  patch.object(live_mode.Task, "lists_nothing", return_value=False), patch.object(ui_tree, "_is_web", return_value=web), patch.object(ui_tree, "keys_into_page", side_effect=focus),
                  patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 9, 9)), patch.object(desktop_apps, "without_urpal", side_effect=lambda look, *a: look),
                  patch.object(read_screen, "grab", side_effect=drawn.look), patch.object(agent, "window_sample", return_value=b"\0" * 9), patch.object(agent, "log_line", side_effect=log.append)):
            p.start()
            self.addCleanup(p.stop)
        self.task, self.log = task, log
        look = task.drawing_at_rest([("space",)])
        self.assertTrue(look)
        began = time.time()
        result = task.what_keys_did(look, drawn.press, drawn.press())
        return result, time.time() - began

    def test_the_picture_waits_until_the_hop_is_over(self):
        drawn = Drawn([(.0, b"1"), (.1, b"2"), (.2, b"3"), (.3, b"4"), (.4, b"5")])
        result, took = self.press(drawn)
        self.assertEqual((drawn.look(), result.get("told")), (b"5", None))
        self.assertTrue(.45 < took < 1.1, took)
        self.assertEqual(agent.TASK.stood_still[0], 7)  # what Gemini's next picture goes by

    def test_a_key_that_shows_its_effect_at_once_costs_little(self):
        _, took = self.press(Drawn([(0, b"1")]))
        self.assertLess(took, .4)

    def test_what_moves_on_and_on_isnt_waited_for_long(self):
        drawn = Drawn([(n / 50, bytes([n + 1])) for n in range(200)])
        _, took = self.press(drawn)
        self.assertLess(took, desktop_apps.AFTER_A_KEY + .4)

    def test_one_that_changed_nothing_is_said_so(self):
        result, _ = self.press(Drawn([], deaf=True))
        self.assertEqual(result["told"], live_mode.KEY_CHANGED_NOTHING)

    def test_a_key_that_went_to_the_browsers_own_box_is_pressed_again_in_the_page(self):
        drawn = Drawn([(0, b"1")], deaf=True)

        def focus(hwnd, boxes):
            self.assertTrue(boxes)
            drawn.deaf = False
            return True
        result, _ = self.press(drawn, focus)
        self.assertEqual((drawn.pressed, result.get("told")), (2, None))
        self.assertIn("the page has the keyboard now", self.log[0])

    def test_never_again_when_the_page_had_it_or_its_no_page(self):
        for web in (True, False):
            drawn = Drawn([], deaf=True)
            self.press(drawn, web=web)
            self.assertEqual(drawn.pressed, 1)

    def test_a_window_is_asked_once(self):
        task, asked = in_game("play it"), []
        with patch.object(ui_tree, "_is_web", return_value=True), patch.object(ui_tree, "keys_into_page", side_effect=lambda hwnd, boxes: asked.append(hwnd)):
            task.keys_to_page()
            task.keys_to_page()
            task.hwnd = 8
            task.keys_to_page()
        self.assertEqual(asked, [7, 8])

    def test_a_drawing_that_moves_by_itself_or_a_box_isnt_waited_for(self):
        task = in_game("play it", frame_look=b"\0" * 9)
        with patch.object(live_mode.Task, "drawn_at", return_value=(0, 0, 9, 9)), patch.object(live_mode.Task, "focus", return_value={"text": True}):
            self.assertIsNone(task.drawing_at_rest([("a",)]))
        with patch.object(live_mode.Task, "drawn_at", return_value=(0, 0, 9, 9)), patch.object(live_mode.Task, "focus", return_value={}), patch.object(agent, "window_sample", return_value=b"\xff" * 9):
            self.assertIsNone(task.drawing_at_rest([("a",)]))
            self.assertIsNone(task.drawing_at_rest([("ctrl", "s")]))


if __name__ == "__main__":
    unittest.main()
