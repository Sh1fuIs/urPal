"""What went wrong when all the long tasks were run for real a third time, each tried here on something else than the task it was seen in."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import agents
import desktop_apps
import file_dialog
import last_look
import live_mode
import ui_tree
from test_fast_mode import WINDOW, FastSetup, call, control, quiet


class Helped(FastSetup):
    def task(self, prompt, *controls):
        self.controls = list(controls)
        task = live_mode.Task(prompt, quiet)
        task.hwnd = WINDOW
        return task

    def folders(self):
        root = Path(tempfile.mkdtemp(prefix="urpal-third-"))
        self.addCleanup(shutil.rmtree, root, True)
        self.docs, self.pics = root / "Dokumente", root / "Bilder"
        self.docs.mkdir(), self.pics.mkdir()
        self.start(patch.object(agent, "known_folders", return_value={"Documents": str(self.docs), "Pictures": str(self.pics)}))


class FoldersTheRequestNames(Helped):
    """Saving into a folder the user named makes it. One nobody named is never made."""

    def setUp(self):
        super().setUp()
        self.folders()

    def made(self, prompt, *parts, root=None):
        path = os.path.join(str(root or self.docs), *parts)
        return self.task(prompt).make_asked_folder(path) and os.path.isdir(path)

    def test_a_named_folder_and_one_in_it(self):
        self.assertTrue(self.made(r"put the list in Documents\Umzug as kisten.txt", "Umzug"))
        self.assertTrue(self.made("make a folder Garten with a folder 2031 inside and save plan.txt there", "Garten", "2031"))
        self.assertTrue(self.made("save it in Umzug", "Umzug"))  # there already

    def test_never_one_nobody_named_nor_in_another_place(self):
        for prompt, parts, root in (("save the list", ("Listen",), None), ("save it as umzug.txt", ("umzug",), None), ("make Umzug-2 for it", ("Umzug",), None),
                                    (r"make Pictures\Garten and save it there", ("Garten",), None), ("make a folder Garten", ("Garten", "Neu"), None),
                                    ("make a folder Garten", ("Garten",), self.docs.parent)):
            self.assertFalse(self.made(prompt, *parts, root=root), (prompt, parts))
        self.assertEqual((os.listdir(self.docs), os.listdir(self.pics)), ([], []))

    def save_window(self, prompt, shown):
        self.start(patch.object(desktop_apps, "describe", return_value={"title": "Save as", "app": "notepad"}))
        self.start(patch.object(agent, "is_save_dialog", side_effect=lambda title: title == "Save as"))
        self.start(patch.object(file_dialog, "folder", return_value=str(shown)))
        self.start(patch.object(agent, "type_in_window", side_effect=lambda where, text, *a, **k: self.typed.append(text) or {"ok": True}))
        self.start(patch.object(live_mode.Task, "keys", return_value={"ok": True}))
        self.typed = []
        return self.task(prompt)

    def test_the_folders_own_path_goes_there_and_makes_no_file_of_that_name(self):
        task = self.save_window(r"write it to Documents\Umzug\kisten.txt", self.docs)
        self.assertTrue(task.act("type_text", {"text": str(self.docs / "Umzug"), "enter": True})["ok"])
        self.assertTrue((self.docs / "Umzug").is_dir())
        self.assertEqual(task.saved_files, set())

    def test_the_whole_path_is_typed_at_once(self):
        task = self.save_window(r"write it to Documents\Umzug\kisten.txt", self.docs)
        self.assertTrue(task.act("type_text", {"text": str(self.docs / "Umzug" / "kisten.txt"), "enter": True})["ok"])
        self.assertEqual(self.typed, [str(self.docs / "Umzug" / "kisten.txt")])
        refused = task.act("type_text", {"text": str(self.docs / "Anderes" / "kisten.txt"), "enter": True})
        self.assertIn("doesn't exist yet", refused["error"])

    def test_a_new_folder_by_hand_in_the_folder_used_last_is_held_once(self):
        task = self.save_window(r"write it to Documents\Umzug\kisten.txt", self.pics)
        why = task.folder_elsewhere()
        self.assertIn(str(self.docs / "Umzug"), why)
        self.assertEqual(task.folder_elsewhere(), "")
        for prompt, shown in ((r"write it to Documents\Umzug\kisten.txt", self.docs), ("save it", self.pics)):
            with patch.object(file_dialog, "folder", return_value=str(shown)):
                self.assertEqual(self.task(prompt).folder_elsewhere(), "")


class TheRightTextForAFile(Helped):
    def test_all_of_it_selected_on_purpose_is_written_over_without_a_second_question(self):
        task = self.task("write the poem to gedicht.txt")
        self.start(patch.object(agent, "type_in_window", return_value={"ok": True}))
        for selected, asked, goes in ((True, True, True), (False, True, False), (True, False, False)):
            task.wipe_told, task.rewriting = (WINDOW, "gedicht.txt") if asked else None, None
            with patch.object(live_mode.Task, "saved_document", return_value="gedicht.txt"), patch.object(desktop_apps, "anything_selected", return_value=selected):
                self.assertEqual(bool(task.act("type_text", {"text": f"Der Mond {selected}{asked}"})["ok"]), goes)

    def test_a_copy_under_a_name_nobody_asked_for_is_not_the_file(self):
        self.folders()
        (self.docs / "Neu.txt").write_text("Der Mond ist aufgegangen", encoding="utf-8")
        for prompt, found in (("write it to gedicht.txt", False), ("write it to neu.txt", True), ("write a poem and save it", True)):
            task = self.task(prompt)
            task.places_of, task.places, task.typed_names = task.done, [str(self.docs / "Neu")], {"gedicht.txt", "neu.txt"}
            self.assertEqual(bool(task.file_with("Der Mond ist aufgegangen")), found, prompt)

    def test_a_file_renamed_since_isnt_missed(self):
        self.folders()
        old = self.docs / "roh.txt"
        old.write_text("x", encoding="utf-8")
        for seen in (True, False):
            task = self.task("write roh.txt, then call it fertig.txt")
            task.to_save.add(str(old))
            if seen:
                old.write_text("x", encoding="utf-8")
                task.note_work("press_keys", {"keys": "ctrl+s"})
            old.unlink(missing_ok=True)
            self.assertEqual("roh.txt" in task.unwritten({"reply": "I wrote roh.txt and gave it its new name."}), not seen)


class DragsByName(Helped):
    def setUp(self):
        super().setUp()
        self.drags = []
        self.start(patch.object(desktop_apps, "drag", side_effect=lambda hwnd, a, b: self.drags.append((a, b)) or {"ok": True}))
        self.start(patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)))
        self.start(patch.object(desktop_apps, "make_way"))
        self.start(patch.object(live_mode.Task, "drag_look", return_value=b""))
        self.start(patch.object(ui_tree, "things_at", return_value=[]))
        self.old = [control("treeitem", "Bilder", 80, 500), control("listitem", "Fertig", 450, 300), control("listitem", "eins", 450, 340), control("listitem", "zwei", 450, 380)]
        self.new = [control("treeitem", "Bilder", 80, 500), control("treeitem", "Musik", 80, 540), control("listitem", "Fertig", 450, 300), control("listitem", "zwei", 450, 340)]

    def go(self, **args):
        task = self.task("sort them", *self.new)
        task.marks = [dict(enumerate(self.old, 1)), dict(enumerate(self.new, 1))]
        self.drags.clear()
        return task.drag("Ordner", args), list(self.drags)

    def test_an_old_number_is_put_right_by_the_name(self):
        result, drags = self.go(name="zwei", mark=2, to_mark=2, to_name="Fertig")  # number 2 is the user's own "Musik" now
        self.assertTrue(result["ok"])
        self.assertEqual(drags, [((450, 340), (450, 300))])
        self.assertEqual(self.go(name="move zwei to Fertig", mark=4, to_mark=3)[1], [((450, 340), (450, 300))])

    def test_what_isnt_there_any_more_moves_nothing(self):
        result, drags = self.go(name="eins", mark=4, to_mark=3, to_name="Fertig")
        self.assertEqual(drags, [((450, 340), (450, 300))] if result["ok"] else [])
        result, drags = self.go(name="eins", mark=3, to_mark=2, to_name="Fertig")
        self.assertFalse(result["ok"])
        self.assertEqual(drags, [])
        self.assertIn("list has changed", result["error"])

    def test_both_ends_by_name_alone(self):
        self.new = [control("listitem", "Bericht", 450, 340), control("listitem", "Archiv", 600, 340), control("listitem", "Archiv", 600, 700), control("listitem", "Alt", 700, 340)]
        self.assertEqual(self.go(name="Bericht", to_name="Alt")[1], [((450, 340), (700, 340))])
        result, dragged = self.go(name="Bericht", to_name="Archiv")  # two are called that
        self.assertEqual((dragged, "the end is missing" in result["error"]), ([], True))
        self.assertIn("the start is missing", self.go(name="move it", to_name="Alt")[0]["error"])

    def test_words_that_say_what_a_drag_does_leave_the_number_alone(self):
        self.new = [control("slider", "Lautstärke", 450, 340), control("button", "Stumm", 600, 340)]
        self.assertEqual(self.go(name="louder", mark=1, to_x=520, to_y=340)[1], [((450, 340), (520, 340))])


class FurtherThingsOnTheList(Helped):
    def test_a_clock_says_that_it_goes_to_23(self):
        ranges = {100: (0, 23), 200: (0, 59), 300: (1, 12), 400: None}
        boxes = [dict(control("spinner", name, x, 100), value="07") for name, x in (("Stunde", 100), ("Minute", 200), ("Monat", 300), ("Menge", 400))]
        task = self.task("x")

        def lines(*items):
            for item in items:
                item["range"] = ranges[item["x"]]
            task.limits(list(enumerate(items, 1)))
            return live_mode.list_lines(list(enumerate(items, 1)))
        said = lines(*boxes)
        self.assertIn("takes 0 to 23, a 24-hour clock", said[0])
        self.assertIn("(takes 0 to 59)", said[1])
        self.assertIn("(takes 1 to 12)", said[2])
        self.assertNotIn("takes", said[3])
        self.assertNotIn("clock", lines(dict(boxes[0]))[0])  # 0 to 23 of something else
        ranges[200] = None
        self.assertIn("a 24-hour clock", lines(dict(boxes[0]), dict(boxes[1]))[0])
        self.assertNotIn("clock", lines(dict(boxes[0]), dict(boxes[1], y=400))[0])
        ranges[100], ranges[200] = (11, 21), (0, 59)                                   # a site that takes orders from 11:00 to 21:00
        self.assertIn("(takes 11 to 21, a 24-hour clock", lines(dict(boxes[0]), dict(boxes[1]))[0])
        ranges[100], ranges[200] = (1, 20), None                                       # up to 20 adults, and beside it any number of children
        self.assertNotIn("clock", lines(dict(boxes[0], name="Erwachsene"), dict(boxes[1], name="Kinder"))[0])

    def test_file_explorer_tells_the_endings_it_hides(self):
        folder = Path(tempfile.mkdtemp(prefix="urpal-names-"))
        self.addCleanup(shutil.rmtree, folder, True)
        for name in ("Rechnung.pdf", "Rechnung.alt.docx", "daten.xyz", "ohne", "weg.lnk", "nicht gezeigt.txt"):
            (folder / name).write_text("", encoding="utf-8")
        rows = [control("listitem", n, 100, 40 * k) for k, n in enumerate(("Rechnung", "Rechnung.alt", "daten.xyz", "ohne", "weg"))]
        with patch.object(live_mode, "extensions_hidden", return_value=True):
            self.assertEqual(live_mode.real_names(str(folder), rows), ["Rechnung.alt.docx", "Rechnung.pdf"])
            self.assertEqual((live_mode.real_names("", rows), live_mode.real_names("::{645FF040}", rows), live_mode.real_names(str(folder / "x"), rows)), ([], [], []))
            chosen = list(enumerate(rows, 1))
            live_mode.real_in_rows(live_mode.real_names(str(folder), rows), chosen)
            told = live_mode.list_lines(chosen, None)
            self.assertIn("(really called Rechnung.alt.docx)", told[1])  # it looks like an .alt file
            self.assertNotIn("really", told[0] + told[2] + told[3])      # these don't look like anything else
            self.assertEqual(live_mode.plain_names({"name": told[1]})["name"], "Rechnung.alt")
        with patch.object(live_mode, "extensions_hidden", return_value=False):
            self.assertEqual(live_mode.real_names(str(folder), rows), [])


class WhatWasDrawnKeepsItsLook(Helped):
    def picks(self, *steps, text=False, brush=False):
        task, pressed = self.task("draw a sun and a sea"), []
        task.canvas, task.marks_for = (300, 300, 900, 900), WINDOW
        swatch = lambda name, x, size=20: dict(control("listitem", name, x, 100), rect=(x - size, 90, x + size, 110))  # noqa: E731
        looks = iter([b"\xff" * 9] * 40) if not brush else iter([b"\xff" * 9, b"\xff\0\xff", b"\xff\0\xff"] * 9)
        with patch.object(desktop_apps, "click", side_effect=lambda hwnd, x, y, hold=0: pressed.append((x, y)) or {"ok": True}), \
                patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: pressed.append(combos) or {"ok": True}), \
                patch.object(live_mode, "DRAG_LATE", 0), patch.object(task, "drag_look", side_effect=lambda ends: next(looks)), \
                patch.object(ui_tree, "focus_info", return_value={"kind": 50004, "name": "", "rect": (0, 0, 1, 1), "text": text}):
            for step in steps:
                if step == "draw":
                    task.drawn = (WINDOW, task.done, [(700, 700), (880, 880)])
                elif step == "new task":
                    task.done = []
                else:
                    task.put_down(swatch(*step))
        self.assertFalse([p for p in pressed if isinstance(p, tuple) and p[0] > 640 and p[1] > 640], "clicked on what was just drawn")
        return len(pressed)

    def test_the_next_colour_is_for_the_next_thing(self):
        self.assertEqual(self.picks(("Gelb", 100), "draw", ("Blau", 160), "draw", ("Rot", 220)), 2)
        self.assertEqual(self.picks(("Gelb", 100), "draw", ("Blau", 160), ("Rot", 220)), 1)

    def test_nothing_is_pressed_otherwise(self):
        self.assertEqual(self.picks(("Auswahl", 100), "draw", ("Zuschneiden", 160, 60)), 0)  # select, then crop: a click would undo the selection
        self.assertEqual(self.picks(("Gelb", 100), ("Blau", 160)), 0)
        self.assertEqual(self.picks(("Gelb", 100), "draw", ("Blau", 160), text=True), 0)  # writing in the picture
        self.assertEqual(self.picks(("Gelb", 100), "draw", "new task", ("Blau", 160)), 0)  # "now make it blue"

    def test_a_brushs_dot_is_taken_back_and_no_other_is_made(self):
        self.assertEqual(self.picks(("Gelb", 100), "draw", ("Blau", 160), "draw", ("Rot", 220), brush=True), 2)  # the click and ctrl+z

    def test_only_an_empty_spot_is_clicked(self):
        task = self.task("x")
        for look, spot in ((b"\xff" * 9, (864, 864)), (b"\xff\xff\x20", None), (b"", None)):
            with patch.object(task, "drag_look", return_value=look):
                self.assertEqual(task.empty_spot((300, 300, 900, 900), [(350, 350), (500, 500)])[0], spot)


class TheLastLook(Helped):
    def looks(self, *answers, steps=last_look.FROM):
        self.start(patch.object(live_mode.Task, "act", return_value={"ok": True}))
        asked = self.start(patch.object(live_mode.last_look, "look", side_effect=list(answers)))
        live = self.fast("sort the invoices by year", [call("press_keys", keys=f"f{n % 9 + 3}") for n in range(steps)]
                         + [one for n in range(4) for one in (call("done", reply="Sorted."), call("press_keys", keys=f"f{(steps + n) % 9 + 3}"))])  # something is done in between: the same screen isn't looked over twice
        held = [r["response"]["error"] for a in live.answers for r in a if r["name"] == "done" and not r["response"]["ok"]]
        return asked.call_count, held

    def test_all_right_goes_through_at_once(self):
        self.assertEqual(self.looks(""), (1, []))

    def test_what_isnt_right_is_told_and_looked_at_once_more(self):
        self.assertEqual(self.looks("2029.pdf is left", ""), (2, ["2029.pdf is left"]))

    def test_never_more_than_three(self):
        self.assertEqual(self.looks("one", "two", "three", "four"), (3, ["one", "two", "three"]))
        self.assertEqual(self.looks("one", "", "three"), (2, ["one"]))

    def test_a_short_task_isnt_looked_at(self):
        self.assertEqual(self.looks(steps=last_look.FROM - 1), (0, []))

    def test_without_an_answer_it_looks_itself_as_before(self):
        asked, held = self.looks(*[None] * 4, steps=live_mode.REVIEW_FROM)
        self.assertEqual((asked, len(held)), (1, 1))
        self.assertIn("Look it over", held[0])

    def test_the_picture_goes_along_with_its_size(self):
        png = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + (640).to_bytes(4, "big") + (480).to_bytes(4, "big") + b"\x08\x02"
        asked = []
        with patch.object(agents, "ask", side_effect=lambda *a: asked.append(a) or {}):
            LOOK("draw a house", "1. x", "", "Paint", png, "haus.png")
            LOOK("draw a house", "1. x", "", "Paint", b"jpeg")
        self.assertIn("haus.png as it was saved, 640 x 480 pixels", asked[0][2])
        self.assertEqual(asked[0][-1], png)
        self.assertNotIn("as it was saved", asked[1][2])

    def test_what_comes_of_an_answer(self):
        part = lambda right: {"part": "2029.pdf moved", "shows": "still in Neu", "right": right}  # noqa: E731
        self.start(patch.object(agent, "log_line"))
        real = last_look.look.__wrapped__ if hasattr(last_look.look, "__wrapped__") else LOOK
        for answer, said in (({"checked": [part(True)], "fix": ""}, ""), ({"checked": [part(True), part(False)], "fix": "Move 2029.pdf"}, "Move 2029.pdf"),
                             ({"checked": [part(True)], "fix": "Make it nicer"}, ""), ({}, None), (ConnectionError("closed"), None)):
            with patch.object(agents, "ask", side_effect=[answer, ConnectionError("no second opinion")]):
                got = real("sort them", "1. x", "", "Explorer")
            self.assertEqual(got if not said else said in got, said if not said else True, answer)


LOOK = last_look.look

if __name__ == "__main__":
    unittest.main()
