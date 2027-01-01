"""What a house drawn in Paint showed (25 December 2026): "Fill" with a spot inside the house pressed the toolbar's Fill button once more by its name, so nothing was filled; the bucket, still
in use, then poured over the whole picture when urPal itself put the house down; after that nothing was put down any more, and the second line of the roof pulled the first one flat. The last
look then saw "a red outline of a triangle on top" of a house without a roof, and called it right."""
import unittest
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import agents
import desktop_apps
import last_look
import live_mode
import picture_facts
import ui_tree
from test_fast_mode import FastSetup, WINDOW, call, control, quiet
from test_from_the_fourth_live_run import BLACK, GREEN, RED, WHITE, box, canvas, png, sample
from test_from_the_seventh_live_run import stroke

REAL_CLICK, REAL_LOOK = agent.click_in_window, last_look.look
BROWN, YELLOW, GREY, SKY = (185, 122, 87), (255, 242, 0), (225, 225, 225), (0, 120, 215)
INKS = [WHITE, BLACK, BROWN, RED, GREEN, YELLOW, GREY, SKY]
PLANES = [bytes(ink[part] for ink in INKS).ljust(256, b"\0") for part in (2, 1, 0)]
SIDE = 1000  # the window is that many pixels wide and high, so its pixels are the places of the 0-1000 grid


class Easel:
    """A drawing app of the kind Paint is. A shape that was just drawn is held, with a frame and little squares: a colour picked then is for it, a drag that starts on it moves it, and one
    from a line's end stretches that line. It's put down by another tool, or a click beside it. The bucket fills what is clicked, the whole background too."""
    AREA = (300, 300, 700, 700)
    TOOLS = "Rectangle", "Triangle", "Line", "Brush", "Fill"
    COLOURS = {"Black": 1, "Brown": 2, "Red": 3, "Green": 4, "Yellow": 5}
    SHAPES = "Rectangle", "Triangle", "Line"

    def __init__(self):
        self.rows, self.before, self.held = [bytearray(400) for _ in range(400)], [], None
        self.tool, self.colour, self.drawn, self.pressed = "Brush", "Black", None, []
        self.places = {name: 100 + 40 * n for n, name in enumerate((*self.TOOLS, *self.COLOURS))}

    def controls(self):
        def one(name, x):
            half = 8 if name in self.COLOURS else 10 if name in self.SHAPES else 14  # every kind has its own size, as in Paint
            item = dict(control("listitem" if half == 8 else "button", name, x, 100), rect=(x - half, 100 - half, x + half, 100 + half))
            return item if half == 8 else dict(item, on=name == self.tool)
        left, top, right, bottom = self.AREA
        edge = live_mode.HANDLE
        return [one(*place) for place in self.places.items()] + [dict(control("canvas", "Canvas", 500, 500), rect=(left - edge, top - edge, right + edge, bottom + edge))]

    # What it shows
    def picture(self, marks=True):
        if not self.held:
            return self.rows
        rows, (kind, a, b, ink) = [bytearray(row) for row in self.rows], self.held
        (x1, x2), (y1, y2) = sorted((a[0], b[0])), sorted((a[1], b[1]))
        points = {"Rectangle": [(x1, y1), (x2, y1), (x2, y2), (x1, y2)], "Triangle": [((x1 + x2) / 2, y1), (x2, y2), (x1, y2)], "Line": [a, b]}[kind]
        stroke(rows, points, ink, 3, kind != "Line")
        for x, y in ([a, b] if kind == "Line" else [(x, y) for x in (x1, x2) for y in (y1, y2)]) if marks else ():
            for down in range(max(0, y - 4), min(400, y + 4)):  # white, with a black line all around: 8 pixels wide on the PC this was seen on
                for across in range(max(0, x - 4), min(400, x + 4)):
                    rows[down][across] = 1 if down in (y - 4, y + 3) or across in (x - 4, x + 3) else 0
        for x in range(x1, x2, 8) if marks and kind != "Line" else ():
            for y in (max(0, y1 - 3), min(399, y2 + 3)):
                rows[y][x:x + 4] = b"\7" * 4
        return rows

    def screen(self):
        now = self.tool, self.colour, self.held, [bytes(row) for row in self.rows]
        if self.drawn is None or self.drawn[0] != now:
            rows = [bytearray(b"\6") * SIDE for _ in range(SIDE)]
            for name, x in self.places.items():
                for y in range(90, 110):
                    rows[y][x - 8:x + 8] = bytes([self.COLOURS.get(name, 1)]) * 16
                for y in range(120, 180) if name in (self.tool, self.colour) else ():
                    rows[y][x - 20:x + 20] = b"\1" * 40
            for y, row in enumerate(self.picture()):
                rows[300 + y][300:700] = row
            self.drawn = now, b"".join(rows)
        return self.drawn[1]

    def sample(self, hwnd, width=64, rect=None):
        left, top, wide, high = rect or (0, 0, SIDE, SIDE)
        across, down = max(1, min(width, wide)), max(1, min(width, wide) * high // wide)
        shows, columns = self.screen(), [min(SIDE - 1, max(0, left + n * wide // across)) for n in range(across)]
        rows = []
        for n in range(down):
            row = shows[SIDE * min(SIDE - 1, max(0, top + n * high // down)):][:SIDE]
            rows.append(row[columns[0]:columns[0] + across] if across == wide and 0 <= left <= SIDE - wide else bytes(map(row.__getitem__, columns)))
        data = b"".join(rows)
        return agent.Colours(b"".join(data.translate(plane) for plane in PLANES))

    def at(self, x, y):
        return INKS[self.picture(marks=False)[y - 300][x - 300]]

    # What is done in it
    def put_down(self):
        if self.held:
            self.before.append([bytearray(row) for row in self.rows])
            self.rows, self.held = self.picture(marks=False), None

    def pick(self, name):
        if name in self.COLOURS:
            self.colour = name
            self.held = self.held and (*self.held[:3], self.COLOURS[name])
        elif name != self.tool:
            self.put_down()
            self.tool = name

    def click(self, hwnd, x, y, double=False, hold=0):
        name = next((n for n, at in self.places.items() if abs(at - x) <= 14 and abs(100 - y) <= 14), None)
        inside = x - 300, y - 300
        if name:
            self.pick(name)
        elif not (0 <= inside[0] < 400 and 0 <= inside[1] < 400):
            return {"ok": True}
        elif self.tool == "Fill":
            self.pour(*inside)
        elif self.tool == "Brush":
            self.line(inside, inside)
        elif self.held and not self.touches(inside):
            self.put_down()
        return {"ok": True}

    def touches(self, spot):
        _, a, b, _ = self.held
        return all(min(p, q) - 6 <= at <= max(p, q) + 6 for at, p, q in zip(spot, a, b))

    def drag(self, hwnd, start, end):
        a, b = ((x - 300, y - 300) for x, y in (start, end))
        if self.tool == "Fill":
            self.pour(*a)
        elif self.tool == "Brush":
            self.line(a, b)
        elif self.held and self.held[0] == "Line" and max(abs(a[0] - self.held[2][0]), abs(a[1] - self.held[2][1])) <= 6:
            self.held = "Line", self.held[1], b, self.held[3]
        elif self.held and self.touches(a):
            by = b[0] - a[0], b[1] - a[1]
            self.held = self.held[0], *((x + by[0], y + by[1]) for x, y in self.held[1:3]), self.held[3]
        else:
            self.put_down()
            if self.tool == "Line" or a[0] != b[0] and a[1] != b[1]:
                self.held = self.tool, a, b, self.COLOURS[self.colour]
        return {"ok": True}

    def line(self, a, b):
        self.before.append([bytearray(row) for row in self.rows])
        stroke(self.rows, [a, b], self.COLOURS[self.colour], 3, False)

    def pour(self, x, y):
        old, new, todo = self.rows[y][x], self.COLOURS[self.colour], [(x, y)]
        if old == new:
            return
        self.before.append([bytearray(row) for row in self.rows])
        while todo:
            x, y = todo.pop()
            row = self.rows[y]
            if row[x] != old:
                continue
            left = right = x
            while left and row[left - 1] == old:
                left -= 1
            while right < 399 and row[right + 1] == old:
                right += 1
            row[left:right + 1] = bytes([new]) * (right + 1 - left)
            for near in (y - 1, y + 1):
                if 0 <= near < 400:
                    todo += [(n, near) for n in range(left, right + 1) if self.rows[near][n] == old and (n == left or self.rows[near][n - 1] != old)]

    def keys(self, hwnd, combos):
        if [tuple(c) for c in combos] == [("ctrl", "z")]:
            if self.held:
                self.held = None
            elif self.before:
                self.rows = self.before.pop()
        return {"ok": True}

    # How Windows' own way of pressing things sees it
    def press_at(self, x, y, double=False):
        name = next((n for n, at in self.places.items() if abs(at - x) <= 14 and abs(100 - y) <= 14), None)
        ui_tree.LAST.miss = ui_tree.ON_OFF if name in self.TOOLS else "" if name else "nothing pressable at the spot"

    def press_named(self, hwnd, name, x, y, rows=False):
        if name in self.TOOLS:
            self.pressed.append(name)
            ui_tree.LAST.press = "press"
            self.pick(name)
            return name


class InADrawingApp(FastSetup):
    """urPal's real clicks and drags, in the drawing app above."""

    def setUp(self):
        super().setUp()
        self.app, self.log = Easel(), []
        for module, name, value in ((live_mode, "DRAG_LATE", 0), (live_mode, "UNDO_SHOWS", 0), (agent, "PRESS_CHECK", 0.01), (agent, "PRESS_LOOK", 0.001),
                                    (agent, "click_in_window", REAL_CLICK), (agent, "window_sample", self.app.sample), (agent, "log_line", self.log.append), (agent, "show_buddy", quiet),
                                    (live_mode, "point_at", quiet), (agent, "target_window", lambda *a: (WINDOW, None)), (agent, "confirms_loss", lambda *a: False), (agent, "final_at", lambda *a: ""),
                                    (agent, "busy_for", lambda *a: 0), (agent, "mouse_apps", lambda: set()), (agent, "learn_mouse_app", quiet), (live_mode, "program_of", lambda hwnd: "easel.exe"),
                                    (agent.desktop_keys, "title", lambda hwnd: "Untitled - Easel"), (agent.desktop_keys, "program", lambda hwnd: "easel.exe"),
                                    (desktop_apps, "screen_point", lambda hwnd, x, y: (x, y)), (desktop_apps, "visible_rect", lambda hwnd: (0, 0, SIDE, SIDE)), (desktop_apps, "make_way", lambda x, y: True),
                                    (desktop_apps, "click", self.app.click), (desktop_apps, "drag", self.app.drag), (desktop_apps, "press", self.app.keys),
                                    (ui_tree, "press_at", self.app.press_at), (ui_tree, "press_named", self.app.press_named), (ui_tree, "things_at", lambda *a: []), (ui_tree, "state_at", lambda *a: ())):
            self.start(patch.object(module, name, value))
        for name, value in (("GetForegroundWindow", WINDOW), ("WindowFromPoint", WINDOW), ("GetAncestor", WINDOW), ("IsHungAppWindow", 0)):
            self.start(patch.object(desktop_apps.user32, name, return_value=value))
        self.start(patch.object(live_mode.desktop_apps, "describe", return_value={"title": "Untitled - Easel", "app": "easel"}))
        self.start(patch.object(agent, "visible_controls", side_effect=lambda hwnd: self.app.controls()))
        agent.new_task("draw a house")
        self.task = live_mode.Task("draw a house", quiet)
        self.task.hwnd = WINDOW

    def do(self, tool, name, *spots, **more):
        """One call as Gemini makes it, with a fresh list before it."""
        self.task.listing()
        args = dict({"name": name}, **dict(zip(("x", "y", "to_x", "to_y"), (n for spot in spots for n in spot))), **more)
        said = self.task.act(tool, args)
        self.task.tell_story(tool, args, bool(said.get("ok")))
        return said

    def pick(self, *names):
        for name in names:
            self.assertTrue(self.do("click", name)["ok"], name)


class TheHouse(InADrawingApp):
    def test_it_gets_its_colours_and_its_roof(self):
        self.pick("Brown", "Rectangle")
        self.do("drag", "Rectangle", (350, 500), (500, 600))
        self.pick("Fill")
        self.do("click", "Fill", (425, 550))
        self.pick("Red", "Line")
        self.do("drag", "Line", (350, 500), (425, 420))
        self.do("drag", "Line", (425, 420), (500, 500))
        self.pick("Fill")
        self.do("click", "Fill", (425, 470))
        self.pick("Green", "Rectangle")
        self.do("drag", "Rectangle", (600, 450), (650, 600))
        self.pick("Yellow")
        self.assertEqual({part: self.app.at(*spot) for part, spot in (("house", (425, 550)), ("roof", (425, 470)), ("its left side", (388, 460)), ("tree", (600, 500)), ("sky", (550, 350)))},
                         {"house": BROWN, "roof": RED, "its left side": RED, "tree": GREEN, "sky": WHITE})
        self.assertEqual(self.app.pressed, [])  # "Fill" with a spot was never the button

    def test_a_roof_whose_lines_tell_their_start_twice(self):
        """Real (1 January 2027): each line came with its own start as a spot on the way, so nobody noticed that the first one was still held: the second pulled it flat, and the house had no roof."""
        self.pick("Brown", "Rectangle")
        self.do("drag", "house", (350, 500), (500, 600), through=[{"x": 350, "y": 500}, {"x": 500, "y": 600}])
        self.pick("Red", "Line")
        self.do("drag", "roof left side", (350, 500), (425, 420), through=[{"x": 350, "y": 500}])
        self.do("drag", "roof right side", (425, 420), (500, 500), through=[{"x": 425, "y": 420}])
        self.pick("Fill")
        self.do("click", "fill the roof", (425, 470))
        self.assertEqual((self.app.at(388, 460), self.app.at(425, 470), self.app.at(550, 350)), (RED, RED, WHITE))

    def test_a_flat_line_is_put_down_too(self):
        """Real: the bottom wall was still held, and the sides of the door, which began on it, carried it off."""
        self.pick("Black", "Line")
        self.do("drag", "bottom wall", (350, 600), (500, 600))
        self.do("drag", "door side", (420, 600), (420, 560))
        self.do("drag", "door top", (420, 560), (450, 560))
        self.assertEqual((self.app.at(360, 600), self.app.at(490, 600), self.app.at(420, 580), self.app.at(440, 560)), (BLACK,) * 4)

    def another(self, where, opens):
        """The first click in a window that was there before, with a picture in it: (what it was told, the apps opened)."""
        self.app.rows[200][100:300] = b"\3" * 200
        started = []

        def start(task, name):
            started.append(name)
            task.hwnd = WINDOW + opens
            return {"ok": True}
        with patch.object(live_mode.small_ask, "ask", return_value=where), patch.object(agent, "start_apps", return_value=[]), patch.object(live_mode, "front_window", return_value=WINDOW), \
                patch.object(agent, "app_of_program", return_value={"Name": "Easel"}), patch.object(live_mode.Task, "open_app", start):
            return self.do("click", "Red"), started

    def test_a_new_picture_gets_a_window_of_its_own(self):
        """Real: the house was drawn on top of the one from the task before."""
        told, started = self.another({"draws": True, "one_there": ""}, 1)
        self.assertEqual((told["ok"], started, self.task.hwnd), (False, ["Easel"], WINDOW + 1))
        self.assertIn("a new, empty window", told["error"])

    def test_also_when_open_app_ended_up_in_the_old_one(self):
        self.task.apps_opened = self.task.done, {WINDOW: "easel"}
        told, started = self.another({"draws": True, "one_there": ""}, 1)
        self.assertEqual((told["ok"], started, self.task.hwnd), (False, ["Easel"], WINDOW + 1))

    def test_one_they_mean_is_drawn_on(self):
        for where in ({"draws": True, "one_there": "a house"}, {"draws": False, "one_there": ""}, {}):  # the request here is "draw a house"
            told, started = self.another(where, 1)
            self.assertEqual((told["ok"], started), (True, []), where)
            self.task.pictures_seen = None

    def test_an_app_with_one_window_keeps_what_is_there(self):
        told, _ = self.another({"draws": True, "one_there": "the open picture"}, 0)  # words that aren't theirs
        self.assertIn("Never clear, close or cover", told["error"])
        self.assertTrue(self.do("click", "Red")["ok"])  # told once

    def test_an_empty_one_is_used(self):
        with patch.object(live_mode.small_ask, "new_picture", return_value=True) as asked, patch.object(live_mode, "front_window", return_value=WINDOW):
            self.task.listing()
            self.assertEqual(self.task.another_picture(), "")
            asked.assert_not_called()
            self.app.rows[200][100:300], self.task.pictures_seen = b"\3" * 200, None
            self.task.new_windows.add(WINDOW)  # one this task opened
            self.assertEqual(self.task.another_picture(), "")
            asked.assert_not_called()

    def test_a_triangle_by_its_corners(self):
        """Real: from one foot over the tip to the other foot, three times, and nothing was drawn."""
        self.pick("Red", "Triangle")
        drag = self.app.drag
        self.start(patch.object(desktop_apps, "drag", lambda hwnd, start, end, through=(): drag(hwnd, start, end)))
        said = self.do("drag", "roof", (350, 500), (500, 500), through=[{"x": 350, "y": 500}, {"x": 425, "y": 420}])
        self.assertTrue(said["ok"], said)
        self.pick("Fill")
        self.do("click", "fill the roof", (425, 470))
        self.assertEqual((self.app.at(425, 470), self.app.at(360, 430), self.app.at(550, 350)), (RED, WHITE, WHITE))

    def test_a_drawing_nobody_could_look_at(self):
        self.pick("Red", "Rectangle")
        self.do("drag", "house", (350, 500), (500, 600))
        with patch.object(live_mode.last_look, "look", return_value=None) as look:
            self.task.last_look("Drawn.")
            self.assertIs(self.task.not_looked, self.task.done)
            self.task.last_look("Drawn.")
            self.assertEqual(look.call_count, 1)  # nothing was done since
            self.task.done.append("click 'Yellow'")
            self.task.last_look("Drawn.")
            self.assertEqual(look.call_count, 2)
            self.task.done.append("click 'Red'")
            self.task.last_look("Drawn.")
            self.assertEqual(look.call_count, 2)  # nobody is waited for a third time
        self.assertIs(self.task.not_looked, self.task.done)

    def test_what_another_tool_put_down_isnt_put_down_again(self):
        self.pick("Brown", "Rectangle")
        self.do("drag", "Rectangle", (350, 500), (500, 600))
        self.assertTrue(self.task.squared)
        self.pick("Fill", "Red", "Brown")  # with the bucket in use, a click on the empty canvas poured brown over everything
        self.assertEqual((self.app.at(550, 350), self.app.at(350, 550)), (WHITE, BROWN))
        self.assertFalse([line for line in self.log if "put down" in line or "dot" in line], self.log)

    def test_what_is_still_held_is_put_down_before_the_next_colour(self):
        self.pick("Brown", "Rectangle")
        self.do("drag", "Rectangle", (350, 500), (500, 600))
        self.pick("Red")
        self.assertEqual(self.app.at(350, 550), BROWN)
        self.assertEqual(len([line for line in self.log if "put down" in line]), 1, self.log)

    def test_after_a_key_or_behind_another_window_it_is_put_down_as_before(self):
        for tool, args in (("press_keys", {"keys": "right"}), ("scroll", {"direction": "down"}), (None, {})):
            self.pick("Brown", "Rectangle")
            self.do("drag", "Rectangle", (350, 500), (500, 600))
            self.assertTrue(self.task.squared)
            with patch.object(live_mode.Task, "keys", return_value={"ok": True}), patch.object(live_mode.Task, "scroll", return_value={"ok": True}, create=True), \
                    patch.object(agent, "scroll_in_window", return_value={"ok": True}, create=True):
                if tool:
                    self.task.act(tool, args)
            self.assertEqual(self.task.squared, tool is None, tool)
            self.log.clear()
            with patch.object(live_mode.Task, "squares_at", return_value=False), patch.object(live_mode, "front_window", return_value=WINDOW if tool else WINDOW + 1):
                self.assertTrue(self.task.let_go(self.task.canvas, "the next colour"), tool)
            self.app.rows, self.app.held = [bytearray(400) for _ in range(400)], None

    def test_a_dot_of_the_brush_doesnt_leave_the_shapes_after_it_unprotected(self):
        self.pick("Black", "Brush")
        self.do("drag", "Brush", (350, 350), (450, 380))
        self.assertFalse(self.task.squared)
        self.pick("Red")  # a dot, taken back: nothing was held
        self.assertIs(self.task.dotted, self.task.done)
        self.pick("Rectangle")
        self.do("drag", "Rectangle", (350, 500), (500, 600))
        self.pick("Green")
        self.assertEqual((self.app.at(350, 550), self.app.at(550, 350)), (RED, WHITE))

    def test_a_shape_with_no_height_is_told_what_it_lacks(self):
        self.pick("Red", "Triangle")
        said = self.do("drag", "Triangle", (350, 500), (500, 500))
        self.assertFalse(said["ok"])
        self.assertIn("both ends have the same y (500)", said["error"])
        self.assertIn("drag again with another to_y", said["error"])
        self.assertTrue(self.do("drag", "Triangle", (350, 500), (500, 420))["ok"])
        self.assertIn("the same x (350)", self.do("drag", "Triangle", (350, 320), (350, 400))["error"])

    def test_the_bucket_dragged_on_what_has_its_colour_is_told_as_before(self):
        self.pick("Rectangle")
        self.task.failed_drag = None
        with patch.object(self.app, "drag", return_value={"ok": True}):
            self.start(patch.object(desktop_apps, "drag", self.app.drag))
            self.assertIn("Pick the right tool last", self.do("drag", "something", (350, 350), (450, 450))["error"])

    def test_a_tool_needed_again_after_something_was_drawn_isnt_refused(self):
        for n in range(6):
            self.pick("Rectangle")
            self.assertTrue(self.do("drag", "Rectangle", (320 + 50 * n, 500), (350 + 50 * n, 560))["ok"])
            self.pick("Fill")
        said = [self.do("click", "Fill").get("ok") for _ in range(5)]  # nothing is drawn between these
        self.assertFalse(said[-1], said)

    def test_a_fill_on_the_line_says_so(self):
        self.pick("Brown", "Rectangle")
        self.do("drag", "Rectangle", (350, 500), (500, 600))
        self.pick("Red", "Fill")
        self.assertIn("closeup", self.do("click", "Fill", (350, 550)))
        said = self.task.act("click", {"name": "Fill", "x": 350, "y": 550, "closeup_x": 500, "closeup_y": 500})
        self.assertEqual(self.app.at(350, 550), RED)
        self.assertIn(live_mode.LINE_COLOURED, str(said))
        self.assertNotIn(live_mode.LINE_COLOURED, str(self.do("click", "Fill", (425, 550))))

    def test_one_name_at_three_spots_of_a_picture_is_three_clicks(self):
        self.task.listing()
        fill = lambda **where: self.task.aim(dict(name="Fill", **where))  # noqa: E731
        self.assertEqual(len({fill(x=400, y=500), fill(x=400, y=600), fill(x=600, y=500), fill()}), 4)
        self.assertEqual((fill(x=400, y=500), fill(x=400, y=100), fill(mark=5, x=400, y=500)), (fill(x=400, y=500), "fill", "fill"))
        self.task.closeup = (300, 300, 500, 500)
        near = fill(x=350, y=350, closeup_x=500, closeup_y=500)
        self.task.closeup = (500, 500, 700, 700)
        self.assertNotEqual(near, fill(x=350, y=350, closeup_x=500, closeup_y=500))

    def test_it_isnt_refused_as_the_same_click(self):
        self.start(patch.object(live_mode.Task, "act", return_value={"ok": True}))
        self.start(patch.object(live_mode.Task, "on_canvas", return_value=True))
        for spots, refused in (((400, 420, 440, 460), []), ((400, 400, 400, 400, 400), ["FAST same click refused | fill at 400, 500 x2"])):
            self.log.clear()
            self.fast("fill them", [call("click", name="Fill", x=x, y=500) for x in spots] + [call("done", reply="Filled.")])
            self.assertEqual([line for line in self.log if "refused |" in line], refused, spots)


class LittleSquares(unittest.TestCase):
    """An app puts one on each end of what it still holds. As soon as they're gone, it's down."""

    def around(self, x, y, picture):
        room = picture_facts.ROOM
        return picture_facts.square(sample([row[x - room:x + room + 1] for row in picture[y - room:y + room + 1]]), 2 * room + 1)

    def test_one_is_seen_whatever_its_size_and_the_colours_under_it(self):
        for size in (6, 8, 10, 16):
            for ground, line in ((WHITE, BROWN), (WHITE, BLACK), (GREEN, BLACK)):
                picture = stroke(canvas(120, 120, ground), [(60, 60), (110, 60), (110, 110), (60, 110)], line, 5)
                half = size // 2
                self.assertIsNone(self.around(60, 60, picture), (size, ground, line))
                box(picture, 60 - half, 60 - half, 60 + half, 60 + half, BLACK, WHITE, 1)
                self.assertEqual(self.around(60, 60, picture), (size - 2, size - 2), (size, ground, line))
                self.assertEqual(self.around(61, 62, picture), (size - 2, size - 2), (size, ground, line))  # beside its middle

    def test_a_round_one_and_a_solid_one(self):
        round_one, solid = canvas(80, 80), box(canvas(80, 80), 35, 35, 45, 45, SKY, SKY)
        for y in range(80):
            for x in range(80):
                far = ((x - 40) ** 2 + (y - 40) ** 2) ** 0.5
                round_one[y][x] = SKY if 5 <= far < 7 else WHITE
        self.assertEqual(self.around(40, 40, round_one), (9, 9))
        self.assertEqual(self.around(40, 40, solid), (10, 10))

    def test_nothing_else_is_one(self):
        lines = [stroke(canvas(120, 120), [(60, 60), end], ink, thick, False) for end in ((115, 60), (115, 90), (115, 110), (60, 115), (75, 115)) for ink in (RED, BLACK) for thick in (1, 3, 5, 9)]
        for picture in (canvas(120, 120), box(canvas(120, 120), 60, 60, 115, 115, RED, RED), box(canvas(120, 120), 60, 60, 115, 115, RED, thick=1), *lines):
            self.assertIsNone(self.around(60, 60, picture))
        for look, width in ((b"", 33), (b"abc", 1), (b"abcd", 3), (b"x" * 30, 0)):
            self.assertIsNone(picture_facts.square(look, width))

    def test_both_ends_need_one_of_the_same_size(self):
        task = live_mode.Task("draw", quiet)
        for sizes, seen in (([(6, 6), (6, 6)], True), ([(6, 6), (7, 8)], True), ([(6, 6), None], False), ([None, None], False), ([(6, 6), (12, 12)], False)):
            with patch.object(picture_facts, "square", side_effect=sizes), patch.object(agent, "window_sample", return_value=b""), patch.object(desktop_apps, "screen_point", return_value=(5, 5)):
                self.assertEqual(task.squares_at([(1, 1), (2, 2)]), seen, sizes)
        with patch.object(desktop_apps, "screen_point", side_effect=OSError):
            self.assertFalse(task.squares_at([(1, 1), (2, 2)]))


class WhatTheLastLookGets(InADrawingApp):
    def looked(self):
        """What the session that looks the work over is asked: its words and its picture."""
        asked = []
        self.task.done += ["a step"] * last_look.FROM
        with patch.object(last_look, "look", REAL_LOOK), patch.object(agents, "ask", side_effect=lambda *a: asked.append(a) or {}), patch.object(live_mode.Task, "picture", return_value=b"frame"):
            self.task.last_look()
        self.assertEqual(len(asked), 1)
        return asked[0][2], asked[0][-1]

    def test_the_drawing_itself_and_what_was_measured_in_it(self):
        self.pick("Brown", "Rectangle")
        self.do("drag", "Rectangle", (350, 500), (500, 600))
        words, picture = self.looked()
        self.assertIn("The picture you got is the drawing in that window as it is now, as much of it as shows, not saved as a file, 400 x 400 pixels. Measured in it", words)
        self.assertIn("from (48, 198) to (201, 300): only a line in brown RGB(185, 122, 87), not filled", words)
        self.assertNotIn("in red", words)  # nor a roof that isn't there
        self.assertNotIn("marks", words)  # the frame and the squares are gone: it was put down for the picture
        self.assertEqual(picture_facts.pixels(picture)[:2], (400, 400))
        self.assertEqual(self.app.at(350, 550), BROWN)

    def test_the_drawing_behind_another_window(self):
        """Real: a finished house was drawn over twice, as the browser was in front when it was looked over."""
        self.pick("Brown", "Rectangle")
        self.do("drag", "Rectangle", (350, 500), (500, 600))
        self.pick("Fill")
        self.do("click", "Fill", (425, 550))

        def shot(hwnd):  # with a frame of 7 pixels around what shows
            shows, wide = self.app.screen(), SIDE + 14
            rows = [b"\0" * 4 * wide] * 7 + [b"\0" * 28 + b"".join(bytes((*INKS[p][::-1], 0)) for p in shows[y * SIDE:(y + 1) * SIDE]) + b"\0" * 28 for y in range(SIDE)] + [b"\0" * 4 * wide] * 7
            return b"".join(rows), wide, SIDE + 14

        def rect(hwnd, to):
            to._obj.left, to._obj.top, to._obj.right, to._obj.bottom = -7, -7, SIDE + 7, SIDE + 7
            return 1
        self.task.hwnd = WINDOW + 1
        with patch.object(live_mode.window_set, "shot", side_effect=shot) as taken, patch.object(desktop_apps.user32, "GetWindowRect", side_effect=rect):
            words, picture = self.looked()
        taken.assert_called_once_with(WINDOW)
        self.assertIn("The picture you got is the drawing in the window 'Untitled - Easel', which is open behind that one, as it is now", words)
        self.assertIn("an area filled with brown RGB(185, 122, 87)", words)
        self.assertEqual(picture_facts.pixels(picture)[:2], (400, 400))
        with patch.object(live_mode.window_set, "shot", return_value=None):  # it's closed
            self.assertIsNone(self.task.drawing())

    def test_with_no_room_for_a_live_session_another_model_looks(self):
        self.pick("Brown", "Rectangle")
        self.do("drag", "Rectangle", (350, 500), (500, 600))
        right = {"checked": [{"part": "a house", "right": True}], "fix": ""}
        for error, other, asked, said in ((ConnectionError("over the limit a minute"), right, 1, ""), (agents.Silent("no answer in time"), right, 0, None), (ConnectionError("1011"), None, 1, None)):
            with patch.object(agents, "ask", side_effect=error), patch.object(last_look.foresight, "last_look", return_value=other) as models:
                self.assertEqual(REAL_LOOK("draw a house", "1. drew", "", "a window", self.task.drawing()[1], last_look.DRAWING), said)
            self.assertEqual(models.call_count, asked)
            if asked:
                self.assertFalse(models.call_args.kwargs["small"])  # the small ones read a drawing wrong

    def test_a_second_opinion_isnt_waited_for_at_the_limit(self):
        wrong = {"checked": [{"part": "a red roof", "shows": "a blue roof", "right": False}], "fix": "Fill the roof with red"}
        with patch.object(agents, "ask", side_effect=[wrong, ConnectionError("over the limit a minute")]) as asked, patch.object(last_look.foresight, "last_look") as models:
            said = REAL_LOOK("draw a house", "1. drew", "", "a window", b"png", last_look.DRAWING)
        self.assertEqual((asked.call_count, models.call_count), (2, 0))
        self.assertIn("Fill the roof with red", said)

    def test_the_other_windows_it_was_done_in_are_named(self):
        titles = {WINDOW: "Report - Writer", 8: "Shop - Browser", 9: "Untitled - Easel", 10: ""}
        agent.TASK.windows = {"writer": WINDOW, "browser": 8, "easel": 9, "gone": 10}
        self.task.hwnd = 8
        with patch.object(live_mode, "usable", return_value=True), patch.object(live_mode.desktop_keys, "title", side_effect=titles.get):
            self.assertEqual(self.task.done_in(), ["Report - Writer", "Untitled - Easel"])
            self.task.drew = 9, self.task.done
            self.assertEqual(self.task.done_in((last_look.DRAWING, b"")), ["Report - Writer"])  # that one is pictured
        asked = []
        with patch.object(agents, "ask", side_effect=lambda *a: asked.append(a) or {}):
            REAL_LOOK("write it down", "1. typed", "", "a shop", b"", others=["Report - Writer"])
        self.assertIn("'Report - Writer'. A part that was done there", asked[0][2])

    def test_a_spoken_task_gets_it_too(self):
        self.pick("Red", "Triangle")
        self.do("drag", "Triangle", (350, 500), (500, 420))
        self.task.done += ["a step"] * live_mode.REVIEW_FROM
        said = self.task.review()
        self.assertIn("The picture you get with this is the drawing as it is now, not the window", said)
        self.assertRegex(said, r"Measured in it, in pixels from its top left corner:\n- background white .*\n- from .* only a line in red RGB\(237, 28, 36\), not filled")
        self.assertEqual(self.task.to_show[0], last_look.DRAWING)

    def test_the_window_when_this_task_drew_nothing_or_it_cant_be_measured(self):
        self.app.rows = stroke(self.app.rows, [(50, 50), (150, 50), (150, 150)], 3, 5)
        self.assertIn("The picture you got is that window.", self.looked()[0])  # it was there before
        self.pick("Brown", "Rectangle")
        self.do("drag", "Rectangle", (350, 500), (500, 600))
        self.assertIsNotNone(self.task.drawing())
        with patch.object(picture_facts, "facts", return_value=""):  # a photo
            self.assertIsNone(self.task.drawing())
        self.task.hwnd = WINDOW + 1
        self.assertIsNone(self.task.drawing())

    def test_a_thing_from_life_is_coloured_in(self):
        for rules in (last_look.RULES, last_look.SURE_RULES):
            self.assertIn("a red roof", rules)
            self.assertIn("green circle", rules)

    def test_thin_lines_in_a_big_picture_are_still_lines(self):
        picture = stroke(stroke(canvas(1100, 640), [(700, 160), (1000, 160), (1000, 410), (700, 410)], GREEN, 3), [(170, 220), (375, 100), (580, 220)], RED, 3)
        facts = picture_facts.facts(png(picture))
        self.assertIn("only a line in green RGB(20, 160, 60), not filled", facts)
        self.assertIn("only a line in red RGB(237, 28, 36), not filled", facts)
        self.assertNotIn("filled with", facts)

    def test_every_colour_of_the_smaller_things_is_named(self):
        picture, inks = canvas(600, 300), [BLACK, RED, GREEN, BROWN, SKY]
        for n in range(20):
            box(picture, 10 + n * 29, 100, 10 + n * 29 + (21 if n < 8 else 19), 121, inks[0 if n < 8 else 1 + n % 4], inks[0 if n < 8 else 1 + n % 4])
        last = picture_facts.facts(png(picture)).splitlines()[-1]
        self.assertTrue(last.startswith("- and 12 smaller things, in "), last)
        for name in ("red RGB(237, 28, 36)", "green RGB(20, 160, 60)", "brown RGB(185, 122, 87)", "blue RGB(0, 120, 215)"):
            self.assertIn(name, last)


if __name__ == "__main__":
    unittest.main()
