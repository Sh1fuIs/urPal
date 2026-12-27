"""What the first runs on the third round's build showed (24 December 2026): a red outline taken for a filled rectangle by the last look, clicks on the canvas
refused after one that changed nothing, the task's own picture called an old file."""
import os
import shutil
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import agents
import last_look
import desktop_apps
import live_mode
import picture_facts
import ui_tree
from test_fast_mode import FastSetup, WINDOW

WHITE, RED, BLUE, GREEN, BLACK = (255, 255, 255), (237, 28, 36), (0, 90, 200), (20, 160, 60), (0, 0, 0)
LAST_LOOK = last_look.look


def canvas(width=200, height=120, ground=WHITE):
    return [[ground] * width for _ in range(height)]


def box(picture, x1, y1, x2, y2, line, inside=None, thick=3):
    for y in range(y1, y2):
        for x in range(x1, x2):
            edge = min(x - x1, x2 - 1 - x, y - y1, y2 - 1 - y) < thick
            if edge or inside:
                picture[y][x] = line if edge else inside
    return picture


def png(picture):
    raw = b"".join(b"\0" + b"".join(bytes(p) for p in row) for row in picture)
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))  # noqa: E731
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", len(picture[0]), len(picture), 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def sample(picture):
    points = [p for row in picture for p in row]
    return agent.Colours(bytes(p[2] for p in points) + bytes(p[1] for p in points) + bytes(p[0] for p in points))


class PictureFactsTest(unittest.TestCase):
    def test_a_line_and_a_filled_shape_are_told_apart(self):
        picture = box(box(canvas(), 10, 10, 80, 60, RED), 110, 20, 180, 90, BLUE, BLUE)
        facts = picture_facts.facts(png(picture))
        self.assertIn("from (10, 10) to (80, 59): only a line in red RGB(237, 28, 36), not filled: its middle is white RGB(255, 255, 255)", facts)
        self.assertIn("from (110, 20) to (180, 89): an area filled with blue RGB(0, 90, 200)", facts)
        self.assertIn("background white RGB(255, 255, 255)", facts)

    def test_a_shape_with_a_border_of_its_own_on_a_dark_ground(self):
        facts = picture_facts.facts(png(box(canvas(ground=BLACK), 30, 20, 150, 100, WHITE, GREEN)))
        self.assertIn("not filled: its middle is green RGB(20, 160, 60)", facts)
        self.assertIn("an area filled with green RGB(20, 160, 60)", facts)
        self.assertIn("background black RGB(0, 0, 0)", facts)

    def test_letters_are_only_marks(self):
        picture = canvas()
        for x in range(20, 80, 6):
            box(picture, x, 40, x + 3, 43, BLACK, BLACK)
        self.assertIn("small marks (letters, dots) in black RGB(0, 0, 0), from (20, 40) to (77, 42)", picture_facts.facts(png(picture)))

    def test_nothing_is_said_about_a_photo_or_what_isnt_a_picture(self):
        photo = [[((x * 7919 + y * 104729) % 256, (x * 31 + y * 17) % 256, (x * y) % 256) for x in range(160)] for y in range(120)]
        self.assertEqual(picture_facts.facts(png(photo)), "")
        for bad in (b"", b"\x89PNG", b"hello" * 50):
            self.assertEqual(picture_facts.facts(bad), "")

    def test_a_big_picture_is_measured_on_fewer_points(self):
        with patch.object(picture_facts, "POINTS", 160_000):
            facts = picture_facts.facts(png(box(canvas(900, 700), 100, 100, 700, 500, BLUE, thick=6)))
        self.assertIn("only a line in blue RGB(0, 90, 200), not filled", facts)
        self.assertIn("from (100, 100)", facts.replace("(99, 99)", "(100, 100)").replace("(102, 102)", "(100, 100)"))

    def test_what_a_drag_drew(self):
        for picture, words in ((box(canvas(), 10, 10, 190, 110, RED), "only a line in red RGB(237, 28, 36), not filled: its middle is white RGB(255, 255, 255)"),
                               (box(canvas(), 10, 10, 190, 110, GREEN, GREEN), "an area filled with green RGB(20, 160, 60)"), (canvas(), "")):
            self.assertEqual(picture_facts.drawn(sample(picture), 200), words)
        frame = canvas()  # a dashed frame alone: something selected, or a text box
        for x in range(10, 190, 6):
            box(frame, x, 10, x + 3, 11, BLACK, BLACK), box(frame, x, 109, x + 3, 110, BLACK, BLACK)
        self.assertEqual(picture_facts.drawn(sample(frame), 200), "")
        shape = box(canvas(), 10, 10, 190, 110, RED, thick=5)
        for x in range(5, 195, 6):  # and one around a new shape, through its line
            box(shape, x, 12, x + 3, 13, BLACK, BLACK), box(shape, x, 107, x + 3, 108, BLACK, BLACK)
        for y in range(5, 115, 6):
            box(shape, 12, y, 13, y + 3, BLACK, BLACK), box(shape, 187, y, 188, y + 3, BLACK, BLACK)
        self.assertIn("not filled: its middle is white RGB(255, 255, 255)", picture_facts.drawn(sample(shape), 200))
        for look, width in ((b"", 200), (b"abc", 0), (b"abcd", 3)):
            self.assertEqual(picture_facts.drawn(look, width), "")


class FourthLiveRunTest(FastSetup):
    def task(self, words):
        task = live_mode.Task(words, lambda *a, **k: None)
        task.hwnd = WINDOW
        return task

    def test_the_last_look_gets_what_was_measured(self):
        asked = []
        with patch.object(agents, "ask", side_effect=lambda *a: asked.append(a) or {}):
            LAST_LOOK("draw a filled circle", "1. x", "", "Paint", png(box(canvas(), 10, 10, 80, 60, RED)), "kreis.png")
            LAST_LOOK("draw a filled circle", "1. x", "", "Paint", png(box(canvas(), 10, 10, 80, 60, RED)))
        self.assertIn("only a line in red RGB(237, 28, 36), not filled", asked[0][2])
        self.assertNotIn("Measured", asked[1][2])  # the window itself: not a drawing

    def test_a_spot_on_the_canvas_can_be_aimed_at_again(self):
        task = self.task("x")
        for area, spot, refused in (((300, 300, 900, 900), (550, 500), False), ((300, 300, 900, 900), (100, 100), True), (None, (550, 500), True)):
            task.canvas, task.closeup = area, None
            task.missed = {(task.title(), "canvas")}
            with patch.object(agent, "visible_controls", return_value=[]), patch.object(task, "close_up", return_value={"ok": True, "close": "up"}):
                got = task.act("click", {"name": "Canvas", "x": spot[0], "y": spot[1]})
            self.assertEqual(str(got.get("error")).startswith("Not clicked"), refused, (area, spot))

    def test_a_file_of_its_own_isnt_old(self):
        task = self.task("x")
        self.assertFalse(task.saved_here("karte"))
        task.places, task.places_of = [r"C:\Users\x\Documents\Karte.png"], task.done
        for shown, own in (("karte", True), ("Karte.png", True), ("karte 2", False), ("", False)):
            self.assertEqual(task.saved_here(shown), own, shown)
        task.places_of = None
        self.assertFalse(task.saved_here("karte"))

    def test_a_file_being_rewritten_takes_all_its_lines(self):
        task, pressed = self.task("put the list in liste.txt"), []
        self.start(patch.object(agent, "type_in_window", return_value={"ok": True}))
        self.start(patch.object(live_mode.Task, "saved_document", return_value="liste.txt"))
        self.start(patch.object(live_mode.Task, "foreign_text", return_value=""))
        self.start(patch.object(desktop_apps, "anything_selected", return_value=False))
        self.start(patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: pressed.append(combos) or {"ok": True}))
        self.assertFalse(task.act("type_text", {"text": "Birne"})["ok"])  # may be meant for another file
        self.assertFalse(task.act("press_keys", {"keys": "ctrl+a"})["ok"])  # asked once
        self.assertTrue(task.act("press_keys", {"keys": "ctrl+a"})["ok"])
        for line in ("Apfel", "Kirsche", "Zitrone"):
            self.assertTrue(task.act("type_text", {"text": line})["ok"], line)
        task.act("press_keys", {"keys": "ctrl+s"})
        self.assertFalse(task.act("type_text", {"text": "Etwas ganz anderes"})["ok"])  # finished: asked again


class TabsAndNewTabs(FastSetup):
    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode, "is_browser", return_value=True))
        self.pressed, self.shown = [], 1
        self.names = {1: "Mein Formular", 2: "Mein Formular", 3: "Wetter"}
        self.start(patch.object(live_mode, "TAB_WAIT", 0.05))
        self.start(patch.object(ui_tree, "frame_tabs", side_effect=self.tabs))
        self.start(patch.object(desktop_apps, "press", side_effect=self.press))
        self.task = live_mode.Task("fill the form, open a new tab, look the weather up, go back to the tab", lambda *a, **k: None)
        self.task.hwnd = WINDOW

    def tabs(self, hwnd, select=None):
        if select:
            self.shown = select[0]
            return [(select, self.names[select[0]], False)]
        return [((n,), name, n == self.shown) for n, name in self.names.items()]

    def press(self, hwnd, combos):
        self.pressed += ["+".join(c) for c in combos]
        if combos == [["ctrl", "t"]] or combos == [("ctrl", "t")]:
            self.shown = max(self.names) + 1
            self.names[self.shown] = "New Tab"
        elif "tab" in combos[0]:
            order = sorted(self.names)
            self.shown = order[(order.index(self.shown) + (-1 if "shift" in combos[0] else 1)) % len(order)]
        return {"ok": True}

    def test_back_goes_to_the_tab_it_left(self):
        self.shown = 2
        self.task.act("press_keys", {"keys": "ctrl+t"})
        self.assertEqual(self.shown, 4)
        got = self.task.act("press_keys", {"keys": "ctrl+tab"})  # round to the first one: the same form, not the one it filled
        self.assertEqual(self.shown, 2)
        self.assertIn("the one you left, 'Mein Formular'", got["note"])

    def test_the_same_in_urpals_own_chrome_window_where_the_extension_changes_tabs(self):
        self.shown = 2
        self.task.act("press_keys", {"keys": "ctrl+t"})

        def next_tab(hwnd, keys):
            self.shown = 1
            return "next"
        with patch.object(live_mode.chrome_agents, "key", side_effect=next_tab):
            self.task.act("press_keys", {"keys": "ctrl+tab"})
        self.assertEqual(self.shown, 2)

    def test_the_other_tab_can_still_be_meant(self):
        self.shown = 2
        self.task.act("press_keys", {"keys": "ctrl+t"})
        for _ in range(2):
            self.shown = 4
            self.task.act("press_keys", {"keys": "ctrl+tab"})
        self.assertEqual(self.shown, 1)

    def test_its_own_tabs_and_tasks_without_a_new_tab_are_left_alone(self):
        self.task.act("press_keys", {"keys": "ctrl+tab"})
        self.assertEqual(self.shown, 2)  # no tab of its own: where the key goes
        self.shown = 3
        self.task.act("press_keys", {"keys": "ctrl+t"})
        self.task.act("press_keys", {"keys": "ctrl+t"})
        got = self.task.act("press_keys", {"keys": "ctrl+shift+tab"})
        self.assertEqual((self.shown, got.get("note")), (4, None))

    def test_a_new_tabs_box_is_typed_into_through_the_address_bar(self):
        typed = []
        self.start(patch.object(agent, "type_in_window", side_effect=lambda where, text, *a, at=None, **k: typed.append((text, at)) or {"ok": True}))
        for own, focus, into, before in ((True, {"kind": "textbox", "name": "Adresse"}, "Google fragen", []), (True, None, "Google fragen", ["ctrl+l"])):
            self.pressed.clear()
            with patch.object(live_mode, "own_page", return_value=own), patch.object(ui_tree, "focused_box", return_value=focus):
                self.assertTrue(self.task.act("type_text", {"text": f"wetter {len(before)}", "into": into, "enter": True})["ok"])
            self.assertEqual(self.pressed, before + ["delete", "enter"])  # delete: what the browser added of its own
            self.assertEqual(typed[-1], (f"wetter {len(before)}", None))
        self.pressed.clear()
        with patch.object(live_mode, "own_page", return_value=False), patch.object(ui_tree, "focused_box", return_value=None), \
                patch.object(agent, "ask_approval", return_value=True):
            self.task.act("type_text", {"text": "regen", "enter": True})
        self.assertNotIn("delete", self.pressed)


class ClocksAndNames(FastSetup):
    CLOCK = {1: {"kind": "spinner", "name": "Stunden Abholung", "x": 100, "y": 100, "clock": True}, 2: {"kind": "spinner", "name": "Anzahl", "x": 300, "y": 300}}

    def held(self, prompt, text, into="Stunden Abholung", again=False):
        task = live_mode.Task(prompt, lambda *a, **k: None)
        task.hwnd, task.marks = WINDOW, [self.CLOCK]
        first = task.hour_of_the_day(text, into)
        return task.hour_of_the_day(text, into) if again else first

    def test_an_hour_in_the_evening_isnt_typed_as_one_in_the_morning(self):
        self.assertIn("type 20.", self.held("book a table for 8:15 PM", "08"))
        self.assertIn("type 15.", self.held("pick it up at 3 p.m.", "3"))
        for prompt, text, into in (("book it for 8:15 AM", "08", "Stunden Abholung"), ("from 8 am to 8 pm", "8", "Stunden Abholung"), ("at 20:15", "20", "Stunden Abholung"),
                                   ("at 8:15 PM", "20", "Stunden Abholung"), ("8 of them, at 6 PM", "8", "Anzahl"), ("at 12:30 PM", "12", "Stunden Abholung"),
                                   ("at 18 pm", "8", "Stunden Abholung"), ("at 8:15 PM", "acht", "Stunden Abholung")):
            self.assertEqual(self.held(prompt, text, into), "", (prompt, text))
        self.assertEqual(self.held("book a table for 8:15 PM", "08", again=True), "")  # asked once

    def test_the_box_with_the_cursor_counts_when_none_is_named(self):
        for rect, held in (((90, 90, 110, 110), True), ((290, 290, 310, 310), False)):
            with patch.object(ui_tree, "focus_info", return_value={"rect": rect}), patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)):
                self.assertEqual(bool(self.held("at 8:15 PM", "08", "")), held)

    def test_what_a_box_said_before_still_holds(self):
        task = live_mode.Task("at 8:15 PM", lambda *a, **k: None)
        task.hwnd = WINDOW
        for says in ((0.0, 23.0), None):
            boxes = [{"kind": "spinner", "name": n, "x": x, "y": 100, "range": r} for n, x, r in (("Stunden", 100, says), ("Minuten", 200, None))]
            task.limits(list(enumerate(boxes, 1)))
            self.assertEqual((boxes[0]["clock"], boxes[1]["clock"]), (True, False))

    def test_keys_that_come_as_a_text_are_pressed(self):
        for text, keys in (("^s", "ctrl+s"), ("^+s", "ctrl+shift+s"), ("%n", "alt+n"), ("Ctrl + S", "ctrl+s"), ("ctrl+shift+n", "ctrl+shift+n"), ("%fs", "?"),
                           ("+s", ""), ("s", ""), ("5%", ""), ("C++", ""), ("press ctrl+s to save", ""), ("a^b", ""), ("ctrl", "")):
            self.assertEqual(live_mode.keys_written(text), keys, text)
        pressed, typed = [], []
        self.start(patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: pressed.append(["+".join(c) for c in combos]) or {"ok": True}))
        self.start(patch.object(agent, "type_in_window", side_effect=lambda where, text, *a, **k: typed.append(text) or {"ok": True}))
        task = live_mode.Task("write a poem", lambda *a, **k: None)
        task.hwnd = WINDOW
        self.assertTrue(task.act("type_text", {"text": "^s"})["ok"])
        self.assertFalse(task.act("type_text", {"text": "%fs"})["ok"])
        self.assertEqual((pressed, typed), ([["ctrl+s"]], []))
        task = live_mode.Task("write ^s in the note", lambda *a, **k: None)
        task.hwnd = WINDOW
        task.act("type_text", {"text": "^s"})
        self.assertEqual(typed, ["^s"])

    def test_a_line_of_the_list_as_a_name(self):
        plain = live_mode.plain_names
        self.assertEqual(plain({"name": 'radio "Mittel"', "mark": 6}), {"name": "Mittel", "mark": 6})
        self.assertEqual(plain({"into": 'textbox "Name:"', "text": 'radio "x"'}), {"into": "Name:", "text": 'radio "x"'})
        self.assertEqual(plain({"clicks": [{"name": "checkbox 'Speck'"}, {"mark": 2}]})["clicks"], [{"name": "Speck"}, {"mark": 2}])
        for name in ('Say "hello"', "Medium", 'open "file"', 'radio'):
            self.assertEqual(plain({"name": name})["name"], name)


class FilesThatWerentWritten(FastSetup):
    def setUp(self):
        super().setUp()
        self.docs = Path(tempfile.mkdtemp(prefix="urpal-fourth-"))
        self.addCleanup(shutil.rmtree, self.docs, True)
        self.start(patch.object(agent, "known_folders", return_value={"Documents": str(self.docs)}))

    def task(self, prompt):
        task = live_mode.Task(prompt, lambda *a, **k: None)
        task.hwnd = WINDOW
        return task

    def test_a_file_isnt_written_in_the_browser(self):
        writes = [{"keys": "ctrl+n"}, {"text": "Milch\nBrot"}, {"keys": "ctrl+s"}, {"text": str(self.docs / "liste.txt"), "enter": True}]
        page = [{"keys": "ctrl+s"}, {"text": str(self.docs / "seite.html"), "enter": True}]
        pressed = []
        self.start(patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: pressed.append(combos) or {"ok": True}))
        for browser, steps, refused in ((True, writes, True), (False, writes, False), (True, page, False), (True, [{"keys": "ctrl+n"}, {"text": "wetter"}], False)):
            with patch.object(live_mode, "is_browser", return_value=browser):
                self.assertEqual(bool(self.task("write my list").file_in_browser(steps)), refused)
        opened = self.start(patch.object(live_mode.Task, "open_app", return_value={"ok": False, "error": "not there"}))
        with patch.object(live_mode, "is_browser", return_value=True):
            with patch.object(live_mode.picked_file, "text_app", return_value="Editor"):  # the app for it comes up by itself
                self.assertEqual(self.task("write my list").act("keyboard", {"steps": writes})["error"], "not there")
            opened.assert_called_once_with("Editor")
            with patch.object(live_mode.picked_file, "text_app", return_value=""):
                self.assertIn("is a browser", self.task("write my list").act("keyboard", {"steps": writes})["error"])
        self.assertEqual(pressed, [])

    def test_a_file_that_isnt_there_at_the_end_is_told_once(self):
        task = self.task("Write the prices and save them to Documents\\markt\\preise.txt.")
        task.typed_names.add("preise.txt")  # typed, but into something else
        self.assertIn("preise.txt' isn't on the disk", task.not_on_disk())
        self.assertEqual(task.not_on_disk(), "")
        (self.docs / "markt").mkdir()
        (self.docs / "markt" / "preise.txt").write_text("1", encoding="utf-8")
        self.assertEqual(self.task("Write the prices and save them to Documents\\markt\\preise.txt.").not_on_disk(), "")
        for other in ("Open Documents\\alt.txt and read it to me", "Save the prices", "make a folder Documents\\markt2"):
            self.assertEqual(self.task(other).not_on_disk(), "", other)

    def test_a_second_opinion_on_what_isnt_right(self):
        first = {"checked": [{"part": "gray to grey", "shows": "'greyhound' and 'Gray Street'", "right": False}, {"part": "close own tabs", "shows": "todo.txt is open", "right": False},
                             {"part": "saved", "shows": "a.txt", "right": True}], "fix": "Change Gray Street. Close todo.txt."}
        point = lambda wrong: {"task_says": "x", "there": "y", "wrong": wrong}  # noqa: E731
        for second, said, unsaid in (({"points": [point(False), point(False)], "fix": ""}, "", "Gray Street"),                      # neither: it goes through
                                     ({"points": [point(True), point(False)], "fix": "Make it Grey Street."}, "Make it Grey Street.", "todo.txt"),
                                     ({"points": [point(True), point(True)], "fix": ""}, "Close todo.txt.", "saved"),
                                     (ConnectionError("no quota"), "Close todo.txt.", "saved"), ({}, "Close todo.txt.", "saved")):
            asked = []

            def ask(rules, tool, words, *rest, answers=[first, second]):
                asked.append((tool["name"], words))
                answer = answers[len(asked) - 1]
                if isinstance(answer, Exception):
                    raise answer
                return answer
            with patch.object(agents, "ask", side_effect=ask):
                got = LAST_LOOK("replace every gray with grey", "1. x", "", "Notepad")
            self.assertEqual([name for name, _ in asked], ["verdict", "sure"])
            self.assertIn("todo.txt is open", asked[1][1])
            self.assertTrue(got == "" if not said else said in got, got)
            self.assertNotIn(unsaid, got)
        with patch.object(agents, "ask", side_effect=[{"checked": [{"part": "saved", "shows": "a.txt", "right": True}], "fix": ""}]):
            self.assertEqual(LAST_LOOK("save it", "1. x", "", "Notepad"), "")                                                     # all right: asked once

    def test_a_tab_from_before_the_task_stays_open(self):
        tabs = [((1,), "todo.txt", False), ((2,), "ideas.txt", True)]
        self.start(patch.object(ui_tree, "frame_tabs", side_effect=lambda hwnd, select=None: list(tabs)))
        self.start(patch.object(ui_tree, "_frame_tabs", side_effect=lambda hwnd, select=None: list(tabs)))
        self.start(patch.object(live_mode, "is_window", return_value=True))
        pressed = []
        self.start(patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: pressed.append(["+".join(c) for c in combos]) or {"ok": True}))
        task = live_mode.Task("write a poem, save it, close only what you opened", lambda *a, **k: None)
        task.hwnd = WINDOW
        task.know_tabs()
        task.tabs_there[WINDOW]["helper"].join()
        tabs[:] = [((1,), "todo.txt", False), ((2,), "ideas.txt", False), ((3,), "poem.txt", True)]
        self.assertTrue(task.act("press_keys", {"keys": "ctrl+w"})["ok"])                          # its own
        tabs[:] = [((1,), "todo.txt", False), ((2,), "ideas.txt", True)]
        held = task.act("press_keys", {"keys": "ctrl+w"})
        self.assertFalse(held["ok"])
        self.assertIn("'ideas.txt' was open before this task", held["error"])
        self.assertEqual(pressed, [["ctrl+w"]])
        self.assertIn("todo.txt", task.not_its_tab("todo.txt"))                                     # by the button in the tab
        self.assertTrue(task.act("press_keys", {"keys": "ctrl+w"})["ok"])                          # they did mean it
        tabs[:] = [((1,), "todo.txt", True)]
        self.assertTrue(task.act("press_keys", {"keys": "ctrl+w"})["ok"])                          # and then the rest too
        tabs[:] = []
        other = live_mode.Task("close it", lambda *a, **k: None)
        other.hwnd = WINDOW
        self.assertTrue(other.act("press_keys", {"keys": "ctrl+w"})["ok"])                         # a window without tabs

    def test_suggestions_over_a_thing_are_closed_first(self):
        item = {"kind": "listitem", "name": "beet", "x": 100, "y": 100, "enabled": True}
        for above, typing, closed in ((77, True, True), (77, False, False), (WINDOW, True, False), (88, True, False)):
            task, pressed = self.task("open beet"), []
            task.marks = [{1: item}]
            shown = [above]
            with patch.object(desktop_apps, "screen_point", return_value=(5, 6)), patch.object(ui_tree, "focus_info", return_value={"text": typing}), \
                    patch.object(desktop_apps, "own_popup", side_effect=lambda top, hwnd: top == 77), \
                    patch.object(desktop_apps, "press", side_effect=lambda hwnd, keys: pressed.append(keys) or shown.__setitem__(0, WINDOW) or {"ok": True}), \
                    patch.object(desktop_apps, "user32") as user32:
                user32.GetAncestor.side_effect = lambda *a: shown[0]
                self.assertEqual(task.suggestions_away(item), closed)
            self.assertEqual(pressed, [[("esc",)]] if closed else [])                               # a menu, or another app's window: no Escape

    def test_a_click_that_went_somewhere_isnt_counted(self):
        task, title, look = self.task("sort the photos"), ["Fotos - File Explorer"], [b"a"]
        self.start(patch.object(agent.TASK, "spots", [], create=True))
        self.start(patch.object(task, "title", side_effect=lambda: title[0]))
        self.start(patch.object(agent, "screen_moved", side_effect=lambda a, b: a != b))
        self.start(patch.object(agent, "window_sample", side_effect=lambda hwnd: look[0]))

        def click(leads_to, shows=b"a", y=283):
            title[0], look[0] = "Fotos - File Explorer", b"a"
            refused = agent.same_spot("explorer.exe", 456, y, b"a", "Fotos - File Explorer")
            title[0], look[0] = leads_to, shows
            task.click_went_somewhere()
            return refused
        self.assertEqual([click("2026 - File Explorer") for _ in range(live_mode.WORKED + agent.SAME_SPOT)], [None] * 8)     # opened it each time
        self.assertIsNotNone(click("2026 - File Explorer"))                                                                  # round and round: enough
        agent.TASK.spots, task.worked_spots = [], []
        self.assertEqual([click("Fotos - File Explorer", y=600) for _ in range(3)], [None] * 3)
        self.assertIsNotNone(click("Fotos - File Explorer", y=600))                                                          # nothing ever happened: as before
        agent.TASK.spots, task.worked_spots = [], []
        self.assertEqual([click("Fotos - File Explorer", b"b") for _ in range(5)], [None] * 5)                               # one title, another month shown

    def test_files_arent_pasted_into_a_text(self):
        pressed = []
        self.start(patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: pressed.append(combos) or {"ok": True}))
        for files, program, text, goes in ((True, "notepad.exe", "", False), (False, "notepad.exe", "", True), (True, "explorer.exe", None, True), (True, "discord.exe", None, True)):
            task = self.task("write the list")
            with patch.object(live_mode, "nothing_to_paste", return_value=files), patch.object(live_mode, "program_of", return_value=program), \
                    patch.object(desktop_apps, "control_text", return_value=text):
                self.assertEqual(task.act("press_keys", {"keys": "ctrl+v"})["ok"], goes, (files, program))
        self.assertEqual(len(pressed), 3)

    def test_what_can_be_pasted(self):
        for kinds, nothing in (({13}, False), ({15}, True), (set(), True), ({15, 13}, False), ({2}, False), ({8}, False)):
            with patch.object(live_mode.ctypes.windll.user32, "IsClipboardFormatAvailable", side_effect=lambda kind: kind in kinds, create=True):
                self.assertEqual(live_mode.nothing_to_paste(), nothing, kinds)

    def test_what_was_cut_is_said(self):
        task = self.task("move the letters with an r")
        for program, names, said in (("explorer.exe", ["brief.txt"], "took 1 thing: 'brief.txt'."), ("explorer.exe", ["a", "b"], "took 2 things: 'a', 'b'."),
                                     ("explorer.exe", None, ""), ("notepad.exe", ["a"], "")):
            with patch.object(live_mode, "program_of", return_value=program), patch.object(ui_tree, "selected_now", return_value=names):
                self.assertEqual(task.files_taken()[5:], said)
        with patch.object(task, "act", side_effect=[{"ok": True}, live_mode.noting({"ok": True}, "That took 1 thing: 'b'.")]):
            got = task.keyboard([{"keys": "down"}, {"keys": "ctrl+x"}])
        self.assertEqual(live_mode.tell(got, None)["note"], "That took 1 thing: 'b'.")

    def test_two_spaces_where_its_text_met_one(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "brief.txt")
        for text, typed, told in (("Ein  Hund bellt.", ["Der Hund bellt.", "Ein "], "Ein  Hund"), ("Ein Hund bellt.", ["Der Hund bellt.", "Ein "], ""),
                                  ("a  b", ["a  b"], ""), ("Name  Age", ["x "], ""), ("Der Hund  laut bellt.", ["Der Hund bellt.", " laut"], "Hund  laut")):
            with open(path, "w", encoding="utf-8") as out:
                out.write(text)
            task = self.task("write the letter")
            task.places, task.places_of, task.typed_all = [path], task.done, typed
            got = task.doubled_space()
            self.assertEqual(bool(got), bool(told), text)
            self.assertIn(told, got)
            self.assertEqual(task.doubled_space(), "")                                             # once

    def test_a_switch_says_so_and_isnt_the_row_that_opens_it(self):
        row = {"kind": "button", "name": "Bluetooth", "x": 860, "y": 378, "enabled": True}
        switch, alone = dict(row, x=928, on=False), {"kind": "button", "name": "Airplane mode", "x": 928, "y": 500, "enabled": True, "on": True}
        lines = live_mode.list_lines([(1, row), (2, switch), (3, alone)])
        self.assertEqual([line.split(" at ")[1] for line in lines], ["860,378", "928,378 (a switch, off now)", "928,500 (a switch, on now)"])
        task, clicked = self.task("is bluetooth on?"), []
        task.marks = [{1: row, 2: switch, 3: alone}]
        self.start(patch.object(task, "title", return_value="Settings"))
        self.start(patch.object(task, "moved_away", return_value=""))
        self.start(patch.object(task, "off_limits", return_value=""))
        self.start(patch.object(agent, "click_in_window", side_effect=lambda where, x, y, *a, **k: clicked.append((x, y)) or {"ok": True}))
        held = task.click("Settings", {"mark": 2, "name": "Bluetooth"})
        self.assertFalse(held["ok"])
        self.assertIn("off now: a click turns it on", held["error"])
        self.assertIn("click number 1", held["error"])
        self.assertEqual(clicked, [])
        self.assertTrue(task.click("Settings", {"mark": 1, "name": "Bluetooth"})["ok"])         # the row that opens it: at once
        self.assertTrue(task.click("Settings", {"mark": 3, "name": "Airplane mode"})["ok"])     # nothing else is called that: at once
        self.assertTrue(task.click("Settings", {"mark": 2, "name": "Bluetooth"})["ok"])         # they do want it switched
        self.assertEqual(clicked, [(860, 378), (928, 500), (928, 378)])

    def test_next_years_months_are_left_out(self):
        def sheet(names, wide=100, extra=()):
            items = [{"kind": "button", "name": name, "x": 100 + 200 * (n % 4), "y": 400 + 130 * (n // 4),
                      "rect": (200 * (n % 4), 130 * (n // 4), 200 * (n % 4) + wide, 130 * (n // 4) + 60)} for n, name in enumerate(names)]
            return items + [dict(items[0], name=name, x=280, y=448, rect=(0, 0, 400, 80)) for name in extra]
        months = "January February March April May June July August September October November December".split()
        german = "Januar Februar M\u00e4rz April Mai Juni Juli August September Oktober November Dezember".split()
        for year, first in ((months, {"january"}), (german, {"januar"})):
            with patch.object(live_mode, "first_months", return_value=first):
                items = sheet(year + year[:4], extra=["To", "From"])
                away = live_mode.other_months(items)
                self.assertEqual([n for n, i in enumerate(items) if id(i) in away], [12, 13, 14, 15])
                items = sheet(year[8:] + year)                                                 # scrolled: the year before stands first
                self.assertEqual([n for n, i in enumerate(items) if id(i) in live_mode.other_months(items)], [0, 1, 2, 3])
                self.assertEqual(live_mode.other_months(sheet(year)), set())
        with patch.object(live_mode, "first_months", return_value={"january"}):
            self.assertEqual(live_mode.other_months(sheet(german + german[:4])), set())        # a language this PC doesn't have: as before
            self.assertEqual(live_mode.other_months(sheet(["Delete", "Edit"] * 8)), set())     # buttons of a list's rows
        self.assertIn("january", live_mode.first_months())

    def test_files_clicked_in_one_go_are_selected_together(self):
        rows = {n: {"kind": "listitem", "name": name, "x": 100, "y": 100 * n} for n, name in ((1, "Apfel"), (2, "Birne"), (3, "Kirsche"))}
        for program, kind, also in (("explorer.exe", "listitem", [None, True, True]), ("chrome.exe", "listitem", [None, None, None]),
                                    ("explorer.exe", "button", [None, None, None])):
            task, did = self.task("move the fruit"), []
            task.marks = [{n: dict(i, kind=kind) for n, i in rows.items()}]
            with patch.object(live_mode, "program_of", return_value=program), \
                    patch.object(task, "click", side_effect=lambda where, args: did.append(args.get("also")) or {"ok": True}):
                got = task.click_several("Obst", [{"name": i["name"], "mark": n} for n, i in rows.items()])
            self.assertEqual(did, also)
            self.assertEqual("selected together" in got["clicked"], also[1] is True)

    def test_one_renamed_since_isnt_missing(self):
        task = self.task("save Documents\\roh.txt, then call it fertig.txt")
        task.was_there = frozenset({str(self.docs / "roh.txt")})
        self.assertEqual(task.not_on_disk(), "")


if __name__ == "__main__":
    unittest.main()
