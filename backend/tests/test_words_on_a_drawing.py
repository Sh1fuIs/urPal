"""Two tasks timed on 25 December 2026. "... tell me the top three with prices": the answer was ready after 25 s, but the look at the end wasn't given it, looked for it in the window three times,
27 s, and then a file nobody had asked for was typed. "Open Paint and write both names with their heights in it": the box that a click with the Text tool makes is one word wide, so all the saved
picture had was "1,089.41 metres higher", and nobody looked, as the task had only eight actions."""
import unittest
from unittest.mock import Mock, patch

import _isolate  # noqa: F401
import agent
import agents
import desktop_apps
import last_look
import live_mode
import ui_tree
from test_fast_mode import FastSetup, WINDOW, call, quiet

LOOK = last_look.look
THREE = "Mount Kilimanjaro: 5,895 metres\nMont Blanc: 4,805.59 metres\nKilimanjaro is 1,089.41 metres higher"


class Paint:
    """A drawing app with its Text tool in use: a click makes a small box for words, a drag one of its size, Esc takes it away. Its window is 1000 pixels wide and high."""

    def __init__(self, box=None, tool_after_esc="Text", drags=True):
        self.box, self.tool, self.after, self.drags, self.did = box, "Text", tool_after_esc, drags, []

    def click(self, hwnd, x, y, double=False, hold=0):
        self.did.append(("click", round(x), round(y), hold))
        self.box = None if self.box and self.did[-2:-1] and self.did[-2][0] == "typed" else (round(x) + 3, round(y) + 3, round(x) + 111, round(y) + 23)
        return {"ok": True}

    def drag(self, hwnd, start, end):
        self.did.append(("drag", tuple(map(round, start)), tuple(map(round, end))))
        if self.drags:
            self.box = round(start[0]) + 4, round(start[1]) + 4, round(end[0]) - 4, round(end[1]) - 4
        return {"ok": True}

    def press(self, hwnd, combos):
        self.did += [("key", *combo) for combo in combos]
        if combos == [("esc",)]:
            self.box, self.tool = None, self.after
        return {"ok": True}

    def focus(self):
        return {"kind": 50004, "name": "Text edit box", "rect": self.box, "text": True} if self.box else {"kind": 50000, "name": "Text", "rect": (10, 10, 50, 50), "text": False}

    def controls(self, hwnd=None):
        return [{"kind": "button", "name": name, "x": 50, "y": 50, "rect": (30, 30, 70, 70), "on": name == self.tool} for name in ("Text", "Pencil")]


class OnTheDrawing(unittest.TestCase):
    def start(self, patcher):
        made = patcher.start()
        self.addCleanup(patcher.stop)
        return made

    def paint(self, **more):
        self.app, self.said = Paint(**more), []
        self.task = live_mode.Task("write it in the picture", quiet)
        self.task.hwnd = self.task.marks_for = WINDOW
        self.task.canvas, self.task.marks = (100, 100, 900, 900), [dict(enumerate(self.app.controls(), 1))]
        for where, name, does in ((desktop_apps, "visible_rect", lambda h: (0, 0, 1000, 1000)), (desktop_apps, "click", self.app.click), (desktop_apps, "drag", self.app.drag),
                                  (desktop_apps, "press", self.app.press), (ui_tree, "focus_info", self.app.focus), (agent, "visible_controls", self.app.controls),
                                  (agent, "log_line", self.said.append), (live_mode, "BOX_COMES", 0.05),
                                  (agent, "click_in_window", lambda query, x, y, *a, **k: self.app.click(WINDOW, x, y, False, desktop_apps.DRAWING_HOLD))):
            self.start(patch.object(where, name, does))
        return self.task

    def click(self, x, y):
        return self.task.click_spot("Untitled - Paint", x, y, "canvas", False, {}, True)

    def did(self, *kinds):
        return [step for step in self.app.did if step[0] in kinds]

    def test_the_box_gets_as_big_as_the_words(self):
        task = self.paint()
        self.click(300, 350)
        self.assertTrue(task.room_for(THREE))
        left, top, right, bottom = self.app.box
        self.assertEqual((left, top), (303, 353))  # where the click went
        self.assertGreater(right - left, 38 * 20 * 0.45)  # its longest line stays one line, in wide letters too
        self.assertGreater(bottom - top, 3 * 18)
        self.assertEqual([len(self.did(kind)) for kind in ("click", "key", "drag")], [1, 1, 1])
        self.assertTrue(task.pictured())

    def test_words_that_fit_cost_nothing(self):
        task = self.paint()
        self.click(300, 350)
        self.assertFalse(task.room_for("House"))
        self.assertEqual(self.did("key", "drag"), [])
        self.assertTrue(task.pictured())  # it's looked at all the same

    def test_a_box_that_holds_words_already_is_left_alone(self):
        old = (250, 300, 500, 400)
        for what, before, after, spot in (("it had the cursor before", old, old, (250, 300)), ("clicked in its middle", None, old, (400, 350))):
            with self.subTest(what):
                task = self.paint(box=before)
                with patch.object(self.app, "click", side_effect=lambda *a, **k: setattr(self.app, "box", after) or {"ok": True}), \
                        patch.object(agent, "click_in_window", lambda *a, **k: self.app.click()):
                    self.click(*spot)
                self.assertFalse(task.room_for(THREE))
                self.assertEqual((self.app.box, self.did("key", "drag")), (old, []))

    def test_not_after_another_step_or_for_another_box(self):
        task = self.paint()
        self.click(300, 350)
        with patch.object(task, "keys", return_value={"ok": True}), patch.object(task, "clear_notice", return_value=""), patch.object(task, "where", return_value="Paint"):
            task.act("press_keys", {"keys": "a"})
        self.assertFalse(task.room_for(THREE))  # the box may hold that letter by now
        self.app.box = None
        self.click(300, 350)
        self.assertFalse(task.room_for(THREE, {"rect": (10, 10, 60, 30)}))  # typed into the box for the size of the letters
        self.assertEqual(self.did("key", "drag"), [])

    def test_near_the_edges_it_stays_on_the_drawing(self):
        long = "A longer line that doesn't fit in what is left there, near the corner"
        task = self.paint()
        self.click(700, 860)
        self.assertTrue(task.room_for(long))
        left, top, right, bottom = self.app.box
        self.assertEqual(left, 703)
        self.assertLessEqual(right, 900)
        self.assertLessEqual(bottom, 900)
        self.assertGreater(bottom - top, 4 * 18)  # it breaks there, so it's higher, and began further up
        self.assertGreaterEqual(top, 100)

    def test_letters_as_wide_as_they_are_high_get_more_room(self):
        wide = {}
        for text in ("a" * 20, "\u5c71" * 20):
            self.paint()
            self.click(110, 350)
            self.assertTrue(self.task.room_for(text))
            wide[text[0]] = self.app.box[2] - self.app.box[0]
        self.assertGreaterEqual(wide["\u5c71"], 20 * 20)
        self.assertGreater(wide["\u5c71"], wide["a"])

    def test_an_app_that_drops_the_tool_with_esc_is_never_dragged_in(self):
        task = self.paint(tool_after_esc="Pencil")
        self.click(300, 350)
        self.assertTrue(task.room_for(THREE))
        self.assertEqual(self.did("drag"), [])  # a line right across the picture
        self.assertEqual(self.did("click")[-1][1:3], (300, 350))  # the box is there again
        self.app.did.clear()
        self.click(300, 500)
        self.assertFalse(task.room_for(THREE))
        self.assertEqual(self.did("key", "drag"), [])  # known by now

    def test_no_bigger_box_and_it_goes_on_as_before(self):
        task = self.paint(drags=False)
        self.click(300, 350)
        self.assertTrue(task.room_for(THREE))
        self.assertEqual(self.app.box, (303, 353, 411, 373))
        self.assertIn("no bigger box came", self.said[-1])

    def test_esc_after_words_puts_them_down(self):
        task = self.paint()
        with patch.object(task, "clear_notice", return_value=""), patch.object(task, "where", return_value="Paint"), patch.object(task, "keys", return_value={"ok": True}) as keys, \
                patch.object(task, "empty_spot", return_value=((850, 850), b"")):
            task.act("press_keys", {"keys": "Esc"})
            self.assertEqual(keys.call_count, 1)  # no words: Esc is Esc
            self.click(300, 350)
            task.room_for("House")
            self.app.did.append(("typed",))
            result = task.act("press_keys", {"keys": "esc"})
            self.assertEqual((keys.call_count, self.app.box), (1, None))
            self.assertIn("click beside them", str(result))
            self.assertEqual(self.did("click")[-1], ("click", 850, 850, desktop_apps.DRAWING_HOLD))
            task.act("press_keys", {"keys": "esc"})
            self.assertEqual(keys.call_count, 2)  # they are down

    def test_a_click_on_a_drawing_is_held_and_no_other(self):
        events = []
        for hold, wanted in ((desktop_apps.DRAWING_HOLD, [2, desktop_apps.DRAWING_HOLD, 4]), (0, [2, 4])):
            events.clear()
            with patch.object(desktop_apps, "clear_at", return_value=True), patch.object(desktop_apps, "_mouse", side_effect=lambda h, x, y, act, quick: act() or {"ok": True}), \
                    patch.object(desktop_apps, "user32", Mock(mouse_event=lambda what, *a: events.append(what))), patch.object(desktop_apps.time, "sleep", events.append):
                desktop_apps.click(WINDOW, 1, 1, hold=hold)
            self.assertEqual(events, wanted)


class TheAnswerIsKnown(FastSetup):
    def look(self, verdict, **more):
        asked = []
        with patch.object(agents, "ask", side_effect=lambda rules, tool, words, *a: asked.append(words) or verdict), patch.object(agent, "log_line"):
            return LOOK("find a mouse, sort by rating and tell me the top three", "1. searched", "", "Mice - Google Chrome", **more), asked

    def test_the_look_gets_what_the_user_is_about_to_hear(self):
        right = {"checked": [{"part": "tell", "shows": "the answer", "right": True}], "fix": ""}
        said, asked = self.look(right, answer="1. Clutch GT900, 599. 2. GT500, 699. 3. M90, 799.")
        self.assertEqual(said, "")
        self.assertIn("2. GT500, 699", asked[0])
        self.assertIn('as soon as you\'re done: "none"', self.look(right, answer=" ")[1][0])
        self.assertNotIn("The answer, which", self.look(right)[1][0])

    def test_both_looks_know_that_an_answer_is_never_written_anywhere(self):
        self.assertIn("held against the answer alone", last_look.RULES)
        self.assertIn("never opening, typing or saving something for it", last_look.RULES)
        self.assertIn("held against the answer alone", last_look.SURE_RULES)
        self.assertIn("goes in the reply of done, nowhere else", last_look.WRONG)

    def test_what_done_says_goes_along(self):
        looks = self.start(patch.object(live_mode.last_look, "look", return_value=""))
        self.start(patch.object(live_mode.Task, "act", return_value={"ok": True}))
        steps = [call("press_keys", keys=f"f{n % 9 + 3}") for n in range(last_look.FROM)]
        self.fast("sort the pictures by year", steps + [call("done", reply="They're sorted by year.", missing=False, seen="nothing")])
        self.assertEqual(looks.call_args[0][-1], "They're sorted by year.")

    def test_a_picture_is_looked_at_after_a_short_task_too(self):
        for drew, steps, wanted in ((True, 4, 1), (False, 4, 0), (False, last_look.FROM, 1)):
            with self.subTest(drew=drew, steps=steps):
                task = live_mode.Task("write both names in the picture", quiet)
                task.done += ["a step"] * steps
                task.changed_in, task.drew = task.done, (task.hwnd, task.done) if drew else None
                with patch.object(last_look, "look", return_value="") as look, patch.object(task, "review", return_value=""), patch.object(task, "picture", return_value=b""), \
                        patch.object(task, "listing", return_value=""), patch.object(last_look, "ready") as ready:
                    task.look_ready()
                    task.last_look("Done.")
                self.assertEqual((look.call_count, ready.call_count), (wanted, wanted))


if __name__ == "__main__":
    unittest.main()
