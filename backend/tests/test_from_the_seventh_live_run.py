"""What task 5 showed on the eighteenth build (24 December 2026): a rectangle drawn with the brush that was still in use, so a line from corner to corner, called an outline and then filled
by half; and what trying the repair in Paint showed: the next shape moved the one before it, a tool that said it was picked and wasn't, squares an app puts on a new shape."""
import math
import unittest
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import chrome_agents
import desktop_apps
import live_mode
import picture_facts
import ui_focus
import ui_tree
from test_fast_mode import FastSetup, WINDOW, control, quiet
from test_from_the_fourth_live_run import BLACK, BLUE, GREEN, RED, WHITE, box, canvas, png, sample

RECTANGLE, OVAL = [(30, 25), (170, 25), (170, 95), (30, 95)], [(100 + 70 * math.cos(n / 20 * math.pi), 60 + 35 * math.sin(n / 20 * math.pi)) for n in range(40)]
TRIANGLE, STAR = [(100, 25), (170, 95), (30, 95)], [(100 + r * math.sin(math.pi * n / 5), 62 - r * math.cos(math.pi * n / 5)) for n in range(10) for r in [40 if n % 2 == 0 else 17]]
CORNER_TO_CORNER = (30 / 200, 25 / 120), (170 / 200, 95 / 120)


def stroke(picture, points, colour, thick=5, closed=True):
    """A line through the points; back to the first one when closed."""
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1] * closed):
        steps = int(2 * max(abs(x2 - x1), abs(y2 - y1))) + 1
        for n in range(steps + 1):
            x, y = x1 + (x2 - x1) * n / steps, y1 + (y2 - y1) * n / steps
            for down in range(thick):
                for across in range(thick):
                    picture[round(y - thick / 2 + down)][round(x - thick / 2 + across)] = colour
    return picture


def held(picture, x1, y1, x2, y2, frame=True):
    """The dashed frame and the eight squares that an app puts on a new shape, the squares with a white edge that cuts its line."""
    if frame:
        for x in range(x1, x2):
            if x % 8 < 4:
                picture[y1][x] = picture[y2][x] = BLACK
        for y in range(y1, y2):
            if y % 8 < 4:
                picture[y][x1] = picture[y][x2] = BLACK
    for x in (x1, (x1 + x2) // 2, x2):
        for y in (y1, (y1 + y2) // 2, y2):
            if (x, y) != ((x1 + x2) // 2, (y1 + y2) // 2):
                box(picture, x - 5, y - 5, x + 5, y + 5, WHITE, WHITE, 1)
                box(picture, x - 4, y - 4, x + 4, y + 4, BLACK, WHITE, 1)
    return picture


class WhatADragDrew(unittest.TestCase):
    def test_a_shape_goes_around_something_also_under_the_apps_squares(self):
        for points in (RECTANGLE, OVAL, TRIANGLE, STAR):
            for picture in (stroke(canvas(), points, BLUE), held(stroke(canvas(), points, BLUE), 30, 25, 170, 95)):
                self.assertEqual(picture_facts.drawn(sample(picture), 200, CORNER_TO_CORNER), "only a line in blue RGB(0, 90, 200), not filled: its middle is white RGB(255, 255, 255)", points[:3])

    def test_a_line_isnt_an_outline_to_fill(self):
        for thick in (1, 5, 9):
            for picture in (stroke(canvas(), [(30, 25), (170, 95)], RED, thick), held(stroke(canvas(), [(30, 25), (170, 95)], RED, thick), 30, 25, 30, 25, frame=False)):
                self.assertEqual(picture_facts.drawn(sample(picture), 200, CORNER_TO_CORNER), "a line in red RGB(237, 28, 36), not a closed shape")
        self.assertIn("a line in red RGB(237, 28, 36), not a closed shape", picture_facts.facts(png(stroke(canvas(), [(30, 25), (170, 95)], RED))))

    def test_only_what_the_drag_added_counts(self):
        before = stroke(stroke(canvas(), [(30, 25), (170, 95)], RED), [(5, 5), (195, 5)], GREEN, 7)
        after = stroke([list(row) for row in before], RECTANGLE, RED)
        self.assertIn("only a line in red RGB(237, 28, 36), not filled", picture_facts.drawn(sample(after), 200, CORNER_TO_CORNER, sample(before)))
        self.assertEqual(picture_facts.drawn(sample(before), 200, CORNER_TO_CORNER, sample(before)), "")
        selected = held([list(row) for row in after], 20, 15, 180, 105)  # an area selected around it: no shape was drawn
        self.assertEqual(picture_facts.drawn(sample(selected), 200, CORNER_TO_CORNER, sample(after)), "")

    def test_a_small_shapes_colour_isnt_guessed(self):
        said = picture_facts.drawn(sample(held(stroke(canvas(60, 60), [(18, 18), (42, 18), (42, 42), (18, 42)], RED, 3), 18, 18, 42, 42)), 60)
        self.assertEqual(said, "only a line, not filled: its middle is white RGB(255, 255, 255)")

    def test_half_a_filling_is_neither_filled_nor_an_outline(self):
        picture = stroke(canvas(), RECTANGLE, RED)
        for y in range(25, 95):
            for x in range(30, 170):
                if (x - 30) / 140 > (y - 25) / 70:
                    picture[y][x] = RED
        for said in (picture_facts.drawn(sample(picture), 200), picture_facts.facts(png(picture))):
            self.assertRegex(said, r"a shape in red RGB\(237, 28, 36\), not solid: [56]\d% of it has that colour")

    def test_the_line_of_a_small_shape_is_no_filling(self):
        for points in ([(30, 25), (58, 25), (58, 50), (30, 50)], [(44, 25), (60, 52), (28, 52)]):  # it covers half of them
            picture = stroke(canvas(), points, GREEN)
            self.assertIn("only a line in green RGB(20, 160, 60), not filled", picture_facts.drawn(sample([row[10:80] for row in picture[8:70]]), 70))
            self.assertIn("only a line in green RGB(20, 160, 60), not filled", picture_facts.facts(png(picture)))


class WhatAPictureHolds(unittest.TestCase):
    def test_a_rectangle_with_a_line_across_is_still_one(self):
        self.assertIn("only a line in red RGB(237, 28, 36), not filled: its middle is white RGB(255, 255, 255)", picture_facts.facts(png(stroke(stroke(canvas(), RECTANGLE, RED), [(30, 25), (170, 95)], RED))))

    def test_the_background_is_at_the_edge(self):
        facts = picture_facts.facts(png(box(canvas(ground=GREEN), 15, 10, 185, 110, RED, WHITE)))  # more inside than outside
        self.assertIn("background green RGB(20, 160, 60)", facts)
        self.assertIn("from (15, 10) to (185, 109): only a line in red RGB(237, 28, 36), not filled: its middle is white RGB(255, 255, 255)", facts)

    def test_specks_in_a_shape_arent_the_text(self):
        picture = box(canvas(), 20, 10, 100, 60, RED, RED)
        for x in range(30, 90, 9):
            box(picture, x, 30, x + 2, 32, WHITE, WHITE), box(picture, x, 90, x + 3, 93, BLACK, BLACK)
        box(picture, 40, 45, 42, 47, BLUE, BLUE)
        facts = picture_facts.facts(png(picture))
        self.assertIn("in black RGB(0, 0, 0), from (30, 90) to (87, 92)", facts)
        self.assertRegex(facts, r"RGB\(0, 90, 200\), from \(40, 45\) to \(42, 46\), on or in one of the things above")


    def test_letters_have_the_colour_of_their_middle(self):
        for ground, colour in ((WHITE, BLACK), (WHITE, RED), (BLACK, WHITE), (BLUE, WHITE)):
            picture = canvas(ground=ground)
            soft = [tuple(round(a + (b - a) * part) for a, b in zip(ground, colour)) for part in (0.2, 0.3, 0.45, 0.6)]
            for x in range(20, 120, 5):  # each letter: a thin middle, and more of its soft edge around it
                for y in range(50, 58):
                    picture[y][x] = colour if y % 3 else soft[3]
                    picture[y][x + 1], picture[y][x + 2] = soft[(x + y) % 3], soft[y % 2]
            r, g, b = colour
            self.assertIn(f"small marks (letters, dots) in {picture_facts.rgb((r, g, b))}, from (20, 50)", picture_facts.facts(png(picture)))


class ABoxThatNeverTells(unittest.TestCase):
    """Paint's text box, a document written online: they say they're empty whatever is in them. All they held was deleted and the text pasted in its place."""

    def write(self, text, holds="", tells=False, takes=lambda text: text, copies=True, replace=False):
        """What came of typing it: (the result, what's in there now, the seconds it took, how often it was pasted)"""
        state, pasted, clock = {"in": holds, "all": False}, [], [0.0]

        def put(words):
            state.update({"in": ("" if state["all"] else state["in"]) + takes(words), "all": False})

        def tap(*keys):
            if keys == ("ctrl", "a"):
                state["all"] = True
            elif keys == ("backspace",):
                state.update({"in": "" if state["all"] else state["in"][:-1], "all": False})
            elif keys == ("ctrl", "end"):
                state["all"] = False
            elif keys == ("ctrl", "v"):
                pasted.append(1)
                put(text)
        with patch.object(desktop_apps, "bring_to_front", return_value=True), patch.object(desktop_apps.keys, "title", return_value="App"), \
                patch.object(ui_focus, "focus_in_text_box", return_value=True), patch.object(ui_focus, "focus_is_password", return_value=False), \
                patch.object(desktop_apps, "control_text", return_value=None), patch.object(ui_tree, "focused_value", side_effect=lambda: state["in"] if tells else ""), \
                patch.object(desktop_apps.keys, "tap", side_effect=tap), patch.object(desktop_apps.keys, "send_letters", side_effect=put), \
                patch.object(desktop_apps.keys, "focused_text", side_effect=lambda: state.update(all=True) or (state["in"] if copies else None) or None), \
                patch.object(desktop_apps.keys, "set_clipboard"), patch.object(desktop_apps.keys, "get_clipboard", return_value=""), \
                patch.object(desktop_apps, "screenshot_png", return_value=(b"png", False)), patch.object(chrome_agents, "type_in", return_value=None), \
                patch.object(desktop_apps.user32, "GetForegroundWindow", return_value=5), patch.object(desktop_apps.time, "time", side_effect=lambda: clock[0]), \
                patch.object(desktop_apps.time, "sleep", side_effect=lambda s: clock.__setitem__(0, clock[0] + s)):
            return desktop_apps.type_into(5, text, replace=replace), state["in"], clock[0], len(pasted)

    def test_what_was_in_it_stays(self):
        result, now, _, pasted = self.write(" Best wishes", holds="Dear Anna, this took me three days.")
        self.assertEqual((result["ok"], result["verified"], now, pasted), (True, True, "Dear Anna, this took me three days. Best wishes", 0))

    def test_an_empty_one_gets_the_text_once_and_soon(self):
        result, now, took, pasted = self.write("agent-test-05")
        self.assertEqual((result["verified"], now, pasted), (True, "agent-test-05", 0))
        self.assertLess(took, desktop_apps.TYPE_TIME + desktop_apps.SILENT_WAIT + 0.1)

    def test_nothing_is_deleted_or_typed_twice_when_it_cant_be_checked_or_changed_the_text(self):
        result, now, _, pasted = self.write("Best wishes", holds="Dear Anna. ", copies=False)
        self.assertEqual((now, pasted, result["verified"]), ("Dear Anna. Best wishes", 0, False))
        self.assertIn("screenshot", result["note"])
        result, now, _, pasted = self.write("teh end", holds="Dear Anna. ", takes=lambda text: text.replace("e", "3"))
        self.assertEqual((now, pasted, result["ok"]), ("Dear Anna. t3h 3nd", 0, False))

    def test_asked_for_the_old_text_still_goes(self):
        self.assertEqual(self.write("Best wishes", holds="Dear Anna.", replace=True)[1], "Best wishes")

    def test_a_box_that_tells_is_still_put_right(self):
        result, now, _, pasted = self.write("lofi beats", tells=True, takes=lambda text: text if len(text) > 5 else text.replace("o", "0"))
        self.assertEqual((result["ok"], now, pasted), (True, "lofi beats", 1))


class DrawingOneThingAfterAnother(FastSetup):
    AREA = (300, 300, 900, 900)

    def setUp(self):
        super().setUp()
        self.task = live_mode.Task("draw a face", quiet)
        self.task.hwnd = self.task.marks_for = WINDOW
        self.task.canvas, self.did = self.AREA, []
        self.task.marks = [{20: control("listitem", "Ellipse", 100, 50), 21: dict(control("button", "Brush", 130, 50), on=True), 27: control("listitem", "Black", 200, 50), 30: control("text", "Smile", 220, 50)}]
        self.start(patch.object(live_mode, "point_at"))
        self.start(patch.object(live_mode.Task, "off_limits", return_value=""))
        self.start(patch.object(agent, "log_line"))
        self.start(patch.object(ui_tree, "things_at", return_value=[]))
        self.text = self.start(patch.object(ui_tree, "focus_info", return_value={"text": False}))
        self.start(patch.object(self.task, "area_look", return_value=b""))
        self.start(patch.object(self.task, "drag_look", return_value=b""))
        self.start(patch.object(self.task, "empty_spot", return_value=((880, 880), b"")))
        self.start(patch.object(desktop_apps, "click", side_effect=lambda hwnd, x, y, hold=0: self.did.append(("click", x, y)) or {"ok": True}))
        self.start(patch.object(desktop_apps, "drag", side_effect=lambda hwnd, a, b: self.did.append(("drag", a, b)) or {"ok": True}))
        self.pick = self.start(patch.object(self.task, "click", side_effect=lambda where, args: self.did.append(("pick", args["name"])) or {"ok": True}))
        self.shows = self.start(patch.object(picture_facts, "drawn", return_value="only a line in blue RGB(0, 90, 200), not filled: its middle is white RGB(255, 255, 255)"))

    def drag(self, name, x, y, to_x, to_y, after="drag", **more):
        self.task.picked_last = after == "click"
        self.did.clear()
        return self.task.drag("Paint", {"name": name, "x": x, "y": y, "to_x": to_x, "to_y": to_y, **more})

    def kinds(self):
        return [one[0] for one in self.did]

    def test_the_tool_named_with_its_number_is_picked_first(self):
        said = self.drag("Ellipse", 400, 400, 500, 500, mark=20)
        self.assertEqual(self.did, [("pick", "Ellipse"), ("drag", (400, 400), (500, 500))])
        self.assertIn("'Ellipse' was picked first", said["told"])
        self.assertIn("In the picture there now", said["told"])
        self.assertIn("click 'Ellipse'", self.task.last_pick())
        self.drag("a blue ellipse", 600, 600, 700, 700, mark=20)  # picked last: it's in use
        self.assertEqual(self.kinds(), ["drag"])

    def test_no_other_number_picks_anything(self):
        for name, number in (("draw the lake", 27), ("Brush", 21), ("the smile", 30), ("Ellipse", 99), ("Ellipse", "x")):  # a colour it isn't about, on already, no tool, not there
            self.drag(name, 400, 400, 500, 500, "click", mark=number)
            self.assertEqual(self.did, [("drag", (400, 400), (500, 500))], name)

    def test_nothing_is_drawn_when_the_tool_cant_be_picked(self):
        self.pick.side_effect = lambda where, args: {"ok": False, "error": "It's greyed out."}
        said = self.drag("Ellipse", 400, 400, 500, 500, mark=20)
        self.assertFalse(said["ok"] or self.did)
        self.assertIn("It's greyed out.", said["error"])

    def test_the_next_shape_doesnt_move_the_last_one(self):
        self.drag("the face", 400, 400, 600, 600)
        told = self.drag("left eye", 450, 450, 480, 480)["told"]  # in it
        self.assertEqual(self.did, [("click", 880, 880), ("drag", (450, 450), (480, 480))])
        self.assertIn("put down first", told)
        told = self.drag("right ear", 495, 440, 520, 470)["told"]  # just beside it
        self.assertEqual(self.kinds(), ["click", "drag"])
        self.assertNotIn("put down first", told)  # said once
        self.drag("a cloud", 700, 350, 800, 400)
        self.assertEqual(self.kinds(), ["drag"])

    def test_what_is_meant_for_the_last_thing_still_reaches_it(self):
        for name, first, after in (("move the face to the right", None, "drag"), ("resize it", None, "drag"), ("the face", "", "drag"), ("left eye", None, "click")):
            self.shows.return_value = self.shows.return_value if first is None else first  # an area selected: to be dragged elsewhere
            self.drag("the face", 400, 400, 600, 600)
            self.drag(name, 500, 500, 700, 500, after)
            self.assertEqual(self.kinds(), ["drag"], name)

    def test_nothing_is_clicked_for_a_brush_or_while_writing(self):
        self.drag("one line", 400, 400, 600, 600)
        self.task.dotted = self.task.done
        self.drag("the next", 600, 600, 700, 700)
        self.assertEqual(self.kinds(), ["drag"])
        self.task.dotted, self.text.return_value = None, {"text": True}
        self.drag("the next", 700, 700, 750, 750)
        self.assertEqual(self.kinds(), ["drag"])

    def test_a_hint_is_given_once(self):
        self.shows.return_value = "a line in blue RGB(0, 90, 200), not a closed shape"
        told = [self.drag("a road", 320 + 200 * n, 700, 400 + 200 * n, 800)["told"] for n in range(2)]
        self.assertEqual(["its tool wasn't in use" in one for one in told], [True, False])
        self.assertTrue(all("not a closed shape" in one for one in told))
        self.task.done = []
        self.assertIn("its tool wasn't in use", self.drag("a road", 320, 700, 400, 800)["told"])


if __name__ == "__main__":
    unittest.main()
