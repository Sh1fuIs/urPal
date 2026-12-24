"""What the runs on the twenty-third build showed (24 December 2026): a report that was right was changed because the check at the end counted three changes where there were four, a tab closed in its own
window was told as closed in the user's, and its own saved file was refused as the user's. And what took time for nothing: folders clicked to one by one, a pause after every key, 0.6 s after a letter
that was in the text already."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import desktop_apps
import last_look
import live_mode
import picked_file
import ui_tree
from test_fast_mode import FakeLive, FastSetup, WINDOW, call, control, quiet

MENU = "Write this in menu.txt: 'Fresh soup of the day, bread with butter, and a small salad with every dish'. Then make 'butter' 'oil' and count your changes."


class CountedForTheCheck(FastSetup):
    """The words of a text they gave are compared by the computer and numbered, so nobody has to count them."""

    def test_every_change_has_a_number_of_its_own(self):
        given = "Send the red box to the red house by the red gate, and leave the blue box here"
        prompt = f"Type '{given}' and make every 'red' 'green'. Write how many you changed."
        note = live_mode.held_note(given.replace("red", "green") + "\nChanged: 3", prompt)
        self.assertIn("3 of its words are changed here, 1. 'red' is 'green' (before 'box'); 2. 'red' is 'green' (before 'house'); 3. 'red' is 'green' (before 'gate'). Every other word is as given]", note)
        self.assertNotIn("wasn't asked for", note)

    def test_what_is_new_gone_or_written_small_shows(self):
        given = "The market opens on Friday at eight and closes when it gets dark"
        for text, says in ((given, "every word of it is here as given"), (given.replace("Friday", "friday"), "1 of its words is changed here, 1. 'Friday' is 'friday' (before 'at')"),
                           (given.replace("at eight ", ""), "1. 'at eight' is gone (before 'and')"), (given.replace("gets", "really gets"), "1. 'really' is new (before 'gets')"),
                           ("Dear all\n" + given + "\nSee you there", "every word of it is here as given")):
            self.assertIn(says, live_mode.held_note(text, f"Write '{given}' in a note"), text)
        self.assertEqual(live_mode.held_note("Milk, eggs and flour for the weekend", f"Write '{given}' in a note"), "")

    def test_the_check_and_the_second_opinion_go_by_those_numbers(self):
        for rules in (last_look.RULES, last_look.SURE_RULES):
            self.assertIn("compared and numbered for you", rules)


class WhereAStepWasDone(FastSetup):
    def test_a_key_is_told_with_the_window_it_went_to(self):
        titles = iter(["notes.txt - Notepad", "notes.txt - Notepad", "My chat - Browser", "My chat - Browser", "My chat - Browser"])
        task = live_mode.Task("write a note and close its tab", quiet)
        with patch.object(live_mode.Task, "title", side_effect=lambda: next(titles)):
            task.tell_story("type_text", {"text": "Water the plants"}, True, "", "Untitled - Notepad")
            task.tell_story("press_keys", {"keys": "ctrl+w"}, True, "", "notes.txt - Notepad")      # its window closed with it: another one is in front now
        self.assertEqual(task.story, ["[in Notepad] type text 'Water the plants'", "press keys 'ctrl+w'"])

    def test_a_step_that_leads_to_a_window_is_told_with_that_one(self):
        task = live_mode.Task("open the music app", quiet)
        with patch.object(live_mode.Task, "title", return_value="Songs - Music"):
            task.tell_story("open_app", {"name": "Music"}, True, "", "My chat - Browser")
        self.assertEqual(task.story, ["[in Music] open app 'Music'"])

    def test_a_run_tells_it_so(self):
        now = ["shopping.txt - Editor"]
        self.start(patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": now[0], "app": "x"}))
        stories = []

        def act(task, name, args):
            now[0] = "My chat - Browser"
            return {"ok": True}
        real = live_mode.Task.tell_story
        with patch.object(live_mode.Task, "act", autospec=True, side_effect=act), \
                patch.object(live_mode.Task, "tell_story", autospec=True, side_effect=lambda task, *a: (real(task, *a), stories.append(list(task.story)))):
            self.fast("close the list", [call("press_keys", keys="ctrl+w"), call("done", reply="Closed.")])
        self.assertEqual(stories[0], ["[in Editor] press keys 'ctrl+w'"])


class ItsOwnFileAgain(FastSetup):
    """A file this task saved is its own text, also when it's opened again in another window."""

    def setUp(self):
        super().setUp()
        self.folder = Path(tempfile.mkdtemp())
        (self.folder / "list.txt").write_text("A pound of apples\nTwo loaves\nItems: 3", encoding="utf-8")
        self.task = live_mode.Task("write a list and save it as list.txt", quiet)
        self.task.hwnd, self.task.typed_all = WINDOW, ["One pound of apples\nTwo loaves", "A"]
        self.task.places_of, self.task.places = self.task.done, [str(self.folder / "list.txt")]
        self.start(patch.object(live_mode, "program_of", return_value="editor.exe"))
        self.shown = self.start(patch.object(desktop_apps, "describe", return_value={"title": "list.txt - Editor", "app": "editor"}))
        self.start(patch.object(desktop_apps, "control_text", side_effect=lambda hwnd: self.have))

    def foreign(self, have):
        self.have = have
        return self.task.foreign_text()

    def test_opened_again_it_can_be_changed(self):
        self.assertFalse(self.foreign("A pound of apples\nTwo loaves\nItems: 3"))
        self.assertFalse(self.foreign("A pound of apples\nTwo loaves\nItems: "))                 # with something taken out already

    def test_another_file_of_that_name_is_still_theirs(self):
        self.assertTrue(self.foreign("Passports\nTickets for the ferry\nCall the vet"))
        self.assertTrue(self.foreign("A pound of apples\nTwo loaves\nItems: 3\nCall the vet"))  # they wrote in it since

    def test_a_file_it_never_saved_is_theirs(self):
        self.shown.return_value = {"title": "diary.txt - Editor", "app": "editor"}
        self.assertTrue(self.foreign("Items: 3"))


class StraightToAFolder(FastSetup):
    """A folder's path in File Explorer opens it at once: no address bar, no clicking through every folder on the way."""

    def setUp(self):
        super().setUp()
        self.folder = os.path.realpath(tempfile.mkdtemp())
        os.mkdir(os.path.join(self.folder, "letters"))
        Path(self.folder, "letters", "to mum.txt").write_text("Hi", encoding="utf-8")
        self.went, self.goes = [], True
        self.start(patch.object(picked_file, "go", side_effect=lambda hwnd, path: self.went.append(path) or self.goes))
        self.program = self.start(patch.object(live_mode, "program_of", return_value="explorer.exe"))
        self.start(patch.object(desktop_apps, "bring_to_front", return_value=True))
        self.focus = self.start(patch.object(ui_tree, "focus_info", return_value={"kind": 50007, "name": "letters", "rect": (300, 400, 380, 420), "text": False}))
        self.pressed = []
        self.start(patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: self.pressed.append(combos) or {"ok": True}))
        self.typed = []
        self.start(patch.object(agent, "type_in_window", side_effect=lambda where, text, *a, **k: self.typed.append(text) or {"ok": True}))
        self.task = live_mode.Task("tidy up my letters", quiet)
        self.task.hwnd = WINDOW

    def test_the_path_alone_opens_it(self):
        path = os.path.join(self.folder, "letters")
        for text in (path, f'"{path}"', path.replace("\\", "/") + "/"):
            result = self.task.act("type_text", {"text": text, "enter": True})
            self.assertEqual((result["ok"], result["opened"]), (True, f"the folder {path}"))
        self.assertEqual((self.went, self.typed), ([path] * 3, []))
        self.assertNotIn("letters", self.task.typed_names)                             # looked into, not made by this task: its files aren't told as its own

    def test_steps_for_the_address_bar_arent_needed(self):
        path = os.path.join(self.folder, "letters")
        for steps in ([{"keys": "ctrl+l"}, {"text": path, "enter": True}], [{"keys": "alt+d"}, {"text": path}, {"keys": "enter"}], [{"text": path}, {"keys": "Return"}]):
            self.assertTrue(self.task.act("keyboard", {"steps": steps})["ok"])
        self.assertEqual((self.went, self.pressed, self.typed), ([path] * 3, [], []))   # above all no Enter: that would open what's selected there
        with patch.object(live_mode.Task, "ready", return_value=""):                    # (the new folder's name box: nothing opens in this fake window)
            result = self.task.act("keyboard", {"steps": [{"keys": "ctrl+l"}, {"text": path, "enter": True}, {"keys": "ctrl+shift+n"}, {"text": "old", "enter": True}]})
        self.assertTrue(result["ok"], result)
        self.assertEqual((len(self.went), self.pressed[0], self.typed), (4, [("ctrl", "shift", "n")], ["old"]))

    def test_a_folder_that_isnt_there_is_said_and_the_nearest_opened(self):
        missing = os.path.join(self.folder, "letters", "2027", "January")
        result = self.task.act("keyboard", {"steps": [{"keys": "ctrl+l"}, {"text": missing, "enter": True}, {"keys": "ctrl+shift+n"}, {"text": "week 1", "enter": True}]})
        self.assertFalse(result["ok"])
        self.assertIn("ctrl+shift+n, its name and enter", result["error"])
        self.assertEqual((self.went, self.pressed, self.typed), ([os.path.join(self.folder, "letters")], [], []))   # and no "week 1" in the wrong place

    def test_a_files_path_opens_the_folder_its_in(self):
        result = self.task.act("type_text", {"text": os.path.join(self.folder, "letters", "to mum.txt"), "enter": True})
        self.assertTrue(result["ok"])
        self.assertIn("double-click 'to mum.txt'", result["check"])
        self.assertEqual(self.went, [os.path.join(self.folder, "letters")])

    def test_naming_a_folder_and_other_windows_are_as_before(self):
        path = os.path.join(self.folder, "letters")
        for focus in ({"name": "New folder", "kind": 50004, "rect": (300, 400, 380, 420), "text": True}, None):       # its name box is open; Windows can't say
            self.task.new_folder_at, self.focus.return_value = live_mode.time.time(), focus
            self.assertIn("folder's own name", self.task.act("type_text", {"text": path, "enter": True})["error"])
        self.task.new_folder_at, self.program.return_value = 0, "editor.exe"
        self.task.act("type_text", {"text": path})
        self.program.return_value = "explorer.exe"
        self.start(patch.object(desktop_apps, "describe", return_value={"title": "Save As", "app": "editor"}))
        self.task.act("type_text", {"text": path, "enter": True})
        self.assertEqual(self.went, [])

    def test_a_folder_made_a_moment_ago_can_be_gone_into(self):
        path = os.path.join(self.folder, "letters")
        self.task.new_folder_at = live_mode.time.time()                                 # named, and its box closed: the folder itself has the keys
        self.assertTrue(self.task.act("type_text", {"text": path, "enter": True})["ok"])
        self.task.new_folder_at = live_mode.time.time()
        self.focus.return_value = {"name": "New folder", "kind": 50004, "rect": (300, 400, 380, 420), "text": True}
        self.assertTrue(self.task.act("type_text", {"text": "bills", "enter": True})["ok"])
        self.assertTrue(self.task.act("type_text", {"text": path, "enter": True})["ok"])   # the box is just closing
        self.assertEqual((self.went, self.typed), ([path] * 2, ["bills"]))

    def test_when_file_explorer_doesnt_go_it_is_typed_as_before(self):
        self.goes, path = False, os.path.join(self.folder, "letters")
        self.controls = [control("textbox", "Address Bar", 500, 100)]
        first, second = (self.task.act("type_text", {"text": path, "into": "Address Bar", "enter": True}) for _ in range(2))
        self.assertIn("whole path", first["error"])
        self.assertEqual(self.typed, [path], second)
        self.assertTrue(second["ok"])

    def test_open_app_takes_a_folder_too(self):
        opened = self.start(patch.object(agent, "open_app", side_effect=lambda name, *a, **k: {"ok": True, "opened": name, "window": "Home - File Explorer"}))
        self.start(patch.object(desktop_apps, "find", return_value=WINDOW))
        result = self.task.act("open_app", {"name": os.path.join(self.folder, "letters")})
        self.assertEqual((opened.call_args.args[0], self.went, result["ok"]), ("File Explorer", [os.path.join(self.folder, "letters")], True))
        self.task.act("open_app", {"name": "Notepad"})
        self.assertEqual((opened.call_args.args[0], len(self.went)), ("Notepad", 1))

    def test_only_a_drives_path_is_looked_up_and_never_for_long(self):
        for text in ("letters", "https://example.com/a", "\\\\server\\share\\a", "C:", "a: b"):
            self.assertEqual(live_mode.drive_path(text), "", text)
        with patch.object(live_mode, "DISK_WAIT", 0.02), patch.object(os.path, "isdir", side_effect=lambda path: live_mode.time.sleep(0.3)):
            began = live_mode.time.time()
            self.assertIsNone(live_mode.on_disk("Z:\\far away"))
            self.assertLess(live_mode.time.time() - began, 0.2)

    def test_gemini_is_told(self):
        live = self.fast("open my letters", [call("done", reply="Open.")])
        self.assertIn("every folder is one step away", str(live.__dict__) + Path(live_mode.__file__).read_text(encoding="utf-8"))
        self.assertNotIn("never type a path, double-click the folder", Path(live_mode.__file__).read_text(encoding="utf-8"))


class NoPauseBetweenKeys(FastSetup):
    def test_keys_that_only_move_or_delete_go_in_one_run(self):
        joined = live_mode.joined_keys([{"keys": "ctrl+home"}, {"keys": "delete"}, {"keys": "Delete"}, {"text": "A"}, {"keys": "shift+end"}, {"keys": "backspace, left"}, {"keys": "ctrl+s"}, {"keys": "down"}], True)
        self.assertEqual(joined, [{"keys": "ctrl+home,delete,Delete"}, {"text": "A"}, {"keys": "shift+end,backspace, left"}, {"keys": "ctrl+s"}, {"keys": "down"}])
        self.assertEqual(desktop_apps.parse_keys(joined[2]["keys"]), [("shift", "end"), ("backspace",), ("left",)])

    def test_where_nothing_is_written_a_delete_stays_a_step_of_its_own(self):
        steps = [{"keys": "down"}, {"keys": "down"}, {"keys": "delete"}, {"keys": "enter"}, {"keys": "tab"}, {"keys": "alt+left"}, {"keys": "left"}]
        self.assertEqual(live_mode.joined_keys(steps, False), [{"keys": "down,down"}, *steps[2:]])     # the question about it needs the right file selected

    def test_a_new_document_isnt_asked_for_twice_where_nothing_is_written(self):
        for kind, presses in ((50000, 1), (50030, 2)):                                    # a button of Settings has the focus; a document
            with self.subTest(kind):
                pressed = []
                task = live_mode.Task("note it", quiet)
                task.hwnd = WINDOW
                with patch.object(live_mode, "STEP_OPENS", 0.2), patch.object(ui_tree, "focus_info", return_value={"kind": kind, "name": "x", "rect": (0, 0, 9, 9)}), \
                        patch.object(desktop_apps, "document_box", return_value=None), patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=False), \
                        patch.object(live_mode, "program_of", return_value="any.exe"), patch.object(live_mode.Task, "keys", side_effect=lambda where, text, *a, **k: pressed.append(text) or {"ok": True}):
                    self.assertFalse(task.act("keyboard", {"steps": [{"keys": "ctrl+n"}, {"text": "The brightness is 40"}]})["ok"])
                self.assertEqual(pressed, ["ctrl+n"] * presses)


class NoWaitForWhatIsThere(unittest.TestCase):
    def test_a_letter_the_text_had_already_isnt_waited_for(self):
        texts = iter([" garden with a gate", " garden with a gate", "A garden with a gate"])
        with patch.object(desktop_apps, "control_text", side_effect=lambda hwnd: next(texts)), patch.object(desktop_apps.time, "sleep") as slept:
            self.assertEqual(desktop_apps.wait_for_paste(5, "A", " garden with a gate"), "A garden with a gate")
        self.assertNotIn(desktop_apps.PASTE_WAIT, [c.args[0] for c in slept.call_args_list])

    def test_a_page_that_only_shows_its_text_still_gets_the_whole_wait(self):
        with patch.object(desktop_apps.time, "sleep") as slept:
            desktop_apps.wait_for_paste(5, "A", None, held="A garden")
        slept.assert_called_once_with(desktop_apps.PASTE_WAIT)

    def test_a_name_that_came_out_wrong_in_a_save_window_is_done_again(self):
        import file_dialog
        for name_box, again in ((77, True), (None, False)):                               # any other box may hold something of the user's
            with patch.object(desktop_apps.user32, "GetForegroundWindow", return_value=5), patch.object(desktop_apps, "focus_is_document", return_value=False), \
                    patch.object(desktop_apps, "text_box", return_value=77), patch.object(file_dialog, "save_name_box", return_value=name_box), \
                    patch.object(desktop_apps, "control_text", side_effect=["report.txt"] + ["ort.txt"] * 500), patch.object(desktop_apps, "type_letters", return_value=True), \
                    patch.object(desktop_apps, "PASTE_WAIT", 0.03), patch.object(desktop_apps.keys, "title", return_value="Save as"):
                result = desktop_apps.letters_into(5, "report.txt", "Save as", False, None)
            self.assertEqual(result is None, again)


if __name__ == "__main__":
    unittest.main()
