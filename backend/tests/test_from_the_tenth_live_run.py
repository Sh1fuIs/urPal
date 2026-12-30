"""What the runs on the twenty-third build showed (24 December 2026): a report that was right was changed because the check at the end counted three changes where there were four, a tab closed in its own
window was told as closed in the user's, and its own saved file was refused as the user's. And what took time for nothing: folders clicked to one by one, a pause after every key, 0.6 s after a letter
that was in the text already."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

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


class StepsForAnApp(FastSetup):
    """A step list for an app that isn't in front opens it first: a note written from Calculator took three calls, and ctrl+n went to Calculator."""

    def setUp(self):
        super().setUp()
        self.task = live_mode.Task("note the total in total.txt", quiet)
        self.task.hwnd, self.did, self.page_holds = 5, [], ""
        self.start(patch.object(live_mode, "app_has", side_effect=lambda hwnd, name: 2 * (hwnd == 6)))
        self.start(patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=True))
        self.start(patch.object(desktop_apps, "document_box", side_effect=lambda hwnd: 7 if hwnd == 6 else None))
        self.start(patch.object(desktop_apps, "control_text", side_effect=lambda hwnd: self.page_holds if hwnd == 6 else None))
        self.start(patch.object(live_mode.Task, "ready", return_value=""))
        self.start(patch.object(live_mode, "front_window", side_effect=lambda: self.task.hwnd))
        self.start(patch.object(live_mode.Task, "act", side_effect=lambda name, args: self.did.append(args.get("keys") or args["text"]) or {"ok": True}))
        self.steps = [{"keys": "ctrl+n"}, {"text": "Total: 12"}, {"keys": "ctrl+s"}, {"text": "C:\\x\\total.txt", "enter": True}]

    def opens(self, to, ok=True):
        def open_app(task, name):
            task.hwnd = to
            task.new_windows.add(to)
            return {"ok": ok, "opened": name} if ok else {"ok": False, "error": "No installed app called that."}
        self.opened = Mock(side_effect=lambda name: open_app(self.task, name))
        self.start(patch.object(live_mode.Task, "open_app", self.opened))

    def test_it_comes_up_first_and_its_empty_page_is_used(self):
        self.opens(6)
        self.assertTrue(self.task.keyboard(self.steps, "Notes")["ok"])
        self.assertEqual(self.did, ["Total: 12", "ctrl+s", "C:\\x\\total.txt"])                                 # no second empty page
        self.page_holds, self.did[:] = "Total: 12", []
        self.assertTrue(self.task.keyboard(self.steps, "Notes")["ok"])
        self.assertEqual((self.did[0], self.opened.call_count), ("ctrl+n", 1))                              # in front already, with a text in it

    def test_nothing_is_typed_when_it_doesnt_come(self):
        self.opens(5)
        self.assertIn("didn't come to the front", self.task.keyboard(self.steps, "Notes")["error"])
        self.opens(6, ok=False)
        self.assertIn("No installed app", self.task.keyboard(self.steps, "Notes")["error"])
        self.assertEqual(self.did, [])

    def test_the_users_own_window_in_front_is_the_one_they_mean(self):
        self.opens(9)
        self.task.hwnd, self.page_holds = 6, "their notes"
        self.assertTrue(self.task.keyboard(self.steps, "Notes")["ok"])
        self.assertEqual((self.did[0], self.opened.call_count), ("ctrl+n", 0))

    def test_a_file_left_without_enter_is_saved_before_the_next(self):
        path = lambda n: f"C:\\x\\{n}.txt"  # noqa: E731
        typed = []
        with patch.object(live_mode.Task, "act", side_effect=lambda name, args: typed.append((args.get("keys") or args["text"], args.get("enter"))) or {"ok": True}):
            self.task.keyboard([{"text": "one"}, {"keys": "ctrl+s"}, {"text": path(1)}, {"keys": "ctrl+n"}, {"text": "two"}, {"keys": "ctrl+s"}, {"text": path(2)}])
            self.assertEqual([t for t in typed if t[0].startswith("C:")], [(path(1), True), (path(2), True)])
            self.assertEqual([e for t, e in typed if t in ("one", "two")], [False, False])
            for steps, enter in (([{"keys": "ctrl+s"}, {"text": path(3)}], False), ([{"keys": "ctrl+s"}, {"text": path(3)}, {"keys": "tab"}], False),
                                 ([{"keys": "ctrl+s"}, {"text": "a line of text"}, {"keys": "ctrl+n"}], False), ([{"keys": "F12"}, {"text": "plan.docx"}, {"keys": "ctrl + w"}], True)):
                typed.clear()
                self.task.keyboard(steps)
                self.assertEqual(typed[1][1], enter, steps)

    def test_a_forms_boxes_go_in_one_call(self):
        got = []
        self.task.chained = False
        with patch.object(live_mode.Task, "act", side_effect=lambda name, args: got.append((args["text"], args.get("into"), self.task.chained)) or {"ok": True}):
            self.assertTrue(self.task.keyboard([{"text": "Ann", "into": "First name"}, {"text": "Lee", "into": "Last name"}, {"text": " Junior"}])["ok"])
        self.assertEqual(got, [("Ann", "First name", False), ("Lee", "Last name", False), (" Junior", None, True)])
        self.assertEqual(live_mode.in_short("keyboard", {"steps": [{"text": "Ann", "into": "First name"}]}), "keyboard: 'Ann' into 'First name'")

    def test_it_is_told_as_done_in_that_app(self):
        with patch.object(live_mode.Task, "title", return_value="total.txt - Notes"):
            self.task.tell_story("keyboard", {"app": "Notes", "steps": [{"text": "Total: 12"}]}, True, "", "Calculator")
        self.assertEqual(self.task.story, ["[in Notes] keyboard: 'Total: 12'"])


def seen(kind, name, x, y):
    """control(), with the place it takes on screen."""
    return dict(control(kind, name, x, y), rect=(x - 50, y - 15, x + 50, y + 15))


class SeveralClicks(FastSetup):
    def test_text_boxes_are_left_out_unless_the_last(self):
        self.start(patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 800)))
        self.controls = [seen("textbox", "Name", 300, 200), seen("textbox", "Street", 300, 300), seen("radio", "Large", 300, 400), seen("checkbox", "Candles", 300, 500),
                         seen("textbox", "Note", 300, 600)]
        live = self.fast("order a cake", [call("click_several", clicks=[{"mark": n, "name": i["name"]} for n, i in enumerate(self.controls, 1)]), call("done", reply="Done.")])
        self.assertEqual([c[0] for c in self.clicks], ["Large", "Candles", "Note"])
        self.assertIn("a text box needs none: Name; Street", str(live.answers))


class TheSameClickAgain(FastSetup):
    """A third click on one name is refused when the first two led nowhere, not when each showed something new."""

    def clicked(self, *pages, times=5):
        self.controls, after = [seen("button", "Continue", 500, 600), seen("text", pages[0], 500, 500)], iter(pages[1:])

        def click(where, x, y, label, double, emit, prompt, **k):
            self.clicks.append(label)
            self.controls = [self.controls[0], seen("text", next(after, pages[-1]), 500, 500)]
            return {"ok": True}
        with patch.object(agent, "click_in_window", side_effect=click), patch.object(live_mode, "REPEAT_GAP", 0), \
                patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 800)):
            self.fast("go through the messages", [call("click", mark=1, name="Continue")] * times + [call("done", reply="All read.")])
        return len(self.clicks)

    def test_one_message_after_another(self):
        self.assertEqual(self.clicked("Cannot find a", "Cannot find b", "Cannot find c", "Cannot find d", "Cannot find e", "All closed"), 5)

    def test_nothing_new_to_see(self):
        self.assertLess(self.clicked("Pick a day"), 5)
        self.clicks.clear()
        self.assertLess(self.clicked("shut", "open", "shut", "open", "shut", "open"), 5)                      # it only opens and closes a list


class FromAnotherApp(FastSetup):
    """A step for the browser or for a text editor, sent while another app is in front, goes there by itself: each took a refusal and two steps more."""

    def setUp(self):
        super().setUp()
        self.task = live_mode.Task("look up two trains and note them", quiet)
        self.task.hwnd, self.did = 5, []
        self.program = {5: "mail.exe", 6: "chrome.exe", 7: "chrome.exe"}
        self.start(patch.object(live_mode, "program_of", side_effect=lambda hwnd: self.program.get(hwnd, "")))
        self.start(patch.object(live_mode, "is_browser", side_effect=lambda hwnd: self.program.get(hwnd) == "chrome.exe"))
        self.start(patch.object(desktop_apps, "all_windows", return_value=[5, 7, 6]))
        self.start(patch.object(agent, "bring_up", side_effect=lambda hwnd: self.did.append(("up", hwnd)) or True))
        self.start(patch.object(live_mode, "type_address", side_effect=lambda hwnd, url, emit: self.did.append((hwnd, url)) or {"ok": True}))
        self.start(patch.object(live_mode, "page_comes", return_value=True))

    def test_an_address_goes_to_this_tasks_own_browser_window(self):
        self.task.new_windows.add(6)  # 7 is the user's
        self.address = "https://trains.example/b"
        self.assertTrue(self.task.go_to("trains.example/a", "")["ok"])
        self.assertEqual((self.did, self.task.hwnd), ([("up", 6), (6, "https://trains.example/a")], 6))
        self.task.hwnd, self.did[:] = 5, []
        self.assertIn("still open", self.task.go_to("https://trains.example/b", "")["check"])                # nothing loaded again
        self.assertEqual(self.did, [("up", 6)])

    def test_without_one_it_opens_like_any_site(self):
        with patch.object(live_mode.Task, "act", side_effect=lambda name, args: self.did.append((name, args)) or {"ok": True}):
            self.assertTrue(self.task.go_to("trains.example/a", "")["ok"])
        self.assertEqual(self.did, [("open_url", {"url": "https://trains.example/a"})])
        self.assertIn("No address", self.task.go_to("", "the second one")["error"])

    def test_a_text_file_is_written_in_the_app_for_it(self):
        steps = [{"keys": "ctrl+n"}, {"text": "07:10 and 09:40"}, {"keys": "ctrl+s"}, {"text": "C:\\x\\trains.txt", "enter": True}]
        focus = self.start(patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=False))
        self.start(patch.object(picked_file, "text_app", side_effect=lambda path: "Editor" if path.endswith(".txt") else ""))
        self.assertEqual(self.task.writes_in(steps), "Editor")
        for given in (steps[1:], steps[:2], [steps[0], {"keys": "ctrl+v"}, *steps[2:]], [*steps[:3], {"text": "trains.txt"}], [*steps[:3], {"text": "C:\\x\\trains.docx"}]):
            self.assertEqual(self.task.writes_in(given), "", given)
        for said in (True, None):
            focus.return_value = said  # an editor, or an app that doesn't say
            self.assertEqual(self.task.writes_in(steps), "")
        for program in ("explorer.exe", "chrome.exe"):
            self.program[5] = program
            self.assertEqual(self.task.writes_in(steps), "Editor")

    def test_which_files_are_plain_text_is_windows_to_say(self):
        name = picked_file.text_app("C:\\x\\list.txt")
        self.assertEqual([picked_file.text_app(f"C:\\x\\list{e}") for e in (".png", ".docx", "", ".exe")], [""] * 4)
        self.assertEqual(picked_file.text_app("a.ini"), name)

    def test_a_program_file_is_the_apps_name(self):
        with patch.object(agent, "open_app", side_effect=lambda name, *a, **k: self.did.append(name) or {"ok": False, "error": "x"}):
            for name in ("chrome.exe", "Calc.EXE", "Paint", "node.js", ".exe"):
                self.task.open_app(name)
        self.assertEqual(self.did, ["chrome", "Calc", "Paint", "node.js", ".exe"])

    def test_a_whole_line_of_the_list_as_a_name(self):
        plain = live_mode.plain_names
        self.assertEqual(plain({"name": 'link "Gold" at 292,933', "mark": 115}), {"name": "Gold", "mark": 115})
        self.assertEqual(plain({"name": 'combobox "Input unit" at 209,283 holds "Feet"'}), {"name": "Input unit", "x": 209, "y": 283})
        self.assertEqual(plain({"name": '7: button "Up to "work" (Alt + Up)" at 9,12 (has the cursor)', "x": 1, "y": 2}), {"name": 'Up to "work" (Alt + Up)', "x": 1, "y": 2})
        for name in ('Meeting "Gold" at 10,30', 'link to "Gold" at 292,933', "Gold at 292,933"):
            self.assertEqual(plain({"name": name}), {"name": name})


class BoxesOverAList(FastSetup):
    """A form in a pop-up over a list ("New issue" over the issues, a new mail over the inbox): its boxes were taken for cells of the rows behind it, weren't told, and Enter in
    one asked "Send ...?"."""
    ROWS = [dict(control("listitem", f"Mail {n}", 500, 200 + 40 * n), rect=(100, 180 + 40 * n, 900, 220 + 40 * n)) for n in range(12)]
    PAGE = dict(control("document", "Inbox", 500, 500), rect=(0, 0, 1000, 1000))

    def box(self, name, x1, y1, x2, y2):
        return dict(control("textbox", name, (x1 + x2) // 2, (y1 + y2) // 2), rect=(x1, y1, x2, y2))

    def listed(self, *items):
        return [i["name"] for _, i in live_mode.pick_marks(list(items), (0, 0, 1000, 1000)) if i["kind"] == "textbox"]

    def test_they_are_told(self):
        form = [self.box("To", 400, 262, 700, 298), self.box("Subject", 400, 305, 700, 335), self.box("Text", 400, 350, 700, 640)]
        self.assertEqual(self.listed(self.PAGE, *self.ROWS, *form), ["To", "Subject", "Text"])
        self.assertEqual(self.listed(self.PAGE, *self.ROWS, self.box("Quantity", 800, 185, 860, 215)), ["Quantity"])  # one in the row itself, as in a basket

    def test_a_cell_of_a_file_list_still_isnt(self):
        cells = [self.box("Name", 100, 181, 300, 219), self.box("Mail 1", 100, 221, 300, 259)]  # the second is a rename box: it has its file's name
        self.assertEqual(self.listed(*self.ROWS, *cells), ["Mail 1"])
        self.assertEqual(self.listed(*self.ROWS, self.box("New name", 200, 190, 600, 290)), ["New name"])                    # over two rows: no cell of either

    def test_a_form_that_opened_after_the_list_was_made(self):
        # The list was the inbox's; "New mail" came up a moment later with the cursor in its first box, and "Hello" with Enter brought the card that sends.
        form = [self.box("Subject", 400, 305, 700, 335), self.box("Text", 400, 350, 700, 640), dict(control("button", "Send", 450, 660), rect=(400, 645, 500, 675))]
        for box, now, held, looks in ((form[0], form, True, 1), (form[0], form[:1], False, 1),                  # a form; one box alone isn't one
                                      (dict(form[0], name="Type a message to Ann"), form, False, 0),            # a chat: its Enter keeps its card
                                      (dict(form[0], name="Search mail"), form, False, 0), (dict(form[0], name=""), form, False, 0)):
            task = live_mode.Task("write to Ann, don't send it", quiet)
            task.hwnd, task.marks_for, task.marks = WINDOW, WINDOW, [dict(enumerate(self.ROWS, 1))]
            numbers = dict(task.marks[0])
            with patch.object(live_mode, "is_browser", return_value=True), patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 1000)), \
                 patch.object(live_mode, "in_view", side_effect=lambda hwnd, items: items), \
                 patch.object(agent, "visible_controls", return_value=[self.PAGE, *self.ROWS, *now]) as look:
                self.assertEqual(task.would_send(box), held, box["name"])
                task.in_form(box)
                self.assertEqual(look.call_count, looks, box["name"])  # asked twice in one second: looked once
            self.assertEqual(task.marks, [numbers])                    # Gemini's own list and its numbers stay
        task.marks = [dict(enumerate(form, 1))]
        with patch.object(live_mode, "is_browser", return_value=True), patch.object(agent, "visible_controls") as look:
            self.assertTrue(task.in_form(form[0]))
        look.assert_not_called()                                       # it's in the list: nothing is asked of Windows

    def test_enter_in_the_title_is_held_when_the_text_box_below_is_tall(self):
        task = live_mode.Task("write to Ann, don't send it", quiet)
        task.hwnd, task.marks_for = WINDOW, WINDOW
        for text, form in ((self.box("Text", 400, 350, 700, 990), True), (self.box("Text", 400, 700, 700, 990), False), (self.box("Text", 750, 350, 990, 990), False)):
            task.marks = [dict(enumerate([self.box("Subject", 400, 305, 700, 335), text], 1))]
            with patch.object(live_mode, "is_browser", return_value=True):
                self.assertEqual(task.in_form(task.marks[0][1]), form, text["rect"])


class ByItsNameAlone(FastSetup):
    """A click without a number is the same as one with it, when the thing is in the list: a file clicked by its name couldn't be renamed after, it "wasn't clicked"."""

    def setUp(self):
        super().setUp()
        self.start(patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 800)))
        self.start(patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)))
        self.controls = [seen("listitem", "plan", 300, 200), seen("listitem", "budget", 300, 240), seen("button", "Rename", 500, 60), seen("button", "Close", 980, 12)]
        self.task = live_mode.Task("rename plan to plan-2 and put budget beside it", quiet)
        self.task.hwnd = WINDOW
        self.task.listing()

    def test_a_file_is_remembered_as_clicked(self):
        for args in ({"name": "plan"}, {"name": "plan", "x": 305, "y": 205}, {"name": "plan", "mark": 1}):
            self.task.picked = None
            self.assertTrue(self.task.act("click", args)["ok"])
            self.assertEqual(self.task.picked, (WINDOW, self.task.title()), args)
        with patch.object(ui_tree, "selected_now", return_value=["plan"]):
            self.assertEqual(self.task.wrong_rename(), "")

    def test_a_second_one_is_added_when_told(self):
        self.task.act("click", {"name": "plan"})
        with patch.object(ui_tree, "select_also", return_value=True) as added:
            self.assertIn("selected too", self.task.act("click", {"name": "budget", "also": True})["clicked"])
        self.assertEqual((added.call_count, len(self.clicks)), (1, 1))

    def test_the_checks_are_the_same(self):
        with patch.object(ui_tree, "selected_now", return_value=["plan", "budget"]):
            self.assertIn("2 things are selected", self.task.act("click", {"name": "Rename"})["error"])
        self.assertEqual(self.task.act("click", {"name": "Close"})["error"], live_mode.CLOSE_REFUSED)
        self.assertEqual(self.clicks, [])

    def test_what_isnt_in_the_list_yet_is_still_clicked(self):
        self.controls = [*self.controls, seen("button", "Details", 700, 300)]
        self.assertEqual(self.task.act("click", {"name": "Details"})["clicked"], "by name")
        self.assertEqual(self.task.clicked_kind, "button")  # and no page is waited for after it, as after a link: 1.7 s


class SmallThings(FastSetup):
    def setUp(self):
        super().setUp()
        self.task = live_mode.Task("tidy up", quiet)
        self.task.hwnd = WINDOW

    def test_a_word_typed_over_another_keeps_the_space_after_it(self):
        for text, selected, want in (("A", ("", "The ", "c"), "A "), ("plums", (" ", "cherries ", "a"), "plums "), ("A ", ("", "The ", "c"), "A "), ("now.", (" ", "today.", ""), "now."),
                                     ("A", ("", "The ", ""), "A"), ("A", ("", "The ", "\n"), "A"), ("red", ("e", " big", " "), " red"), ("x", ("a", " ", "b"), "x"), ("A", None, "A"), ("", ("", "The ", "c"), "")):
            self.assertEqual(live_mode.beside_words(text, selected), want, (text, selected))

    def test_what_is_selected_and_beside_it(self):
        with patch.object(desktop_apps, "text_box", return_value=7), patch.object(desktop_apps, "text_in", return_value="one\r\ntwo three"):
            for kind, span, want in (("RichEditD2DPT", (4, 8), ("\n", "two ", "t")), ("Edit", (5, 9), ("\n", "two ", "t")), ("Edit", (0, 3), ("", "one", "\r")), ("Edit", (2, 2), None)):
                with patch.object(desktop_apps, "class_name", return_value=kind), patch.object(desktop_apps, "selection", return_value=span):
                    self.assertEqual(desktop_apps.selected_text(1), want)

    def test_a_window_that_goes_with_its_last_tab_is_said(self):
        there = {"now": True}
        self.start(patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: there.update(now=False) or {"ok": True}))
        self.start(patch.object(desktop_apps.user32, "IsWindow", side_effect=lambda hwnd: there["now"]))
        self.start(patch.object(live_mode.Task, "not_its_tab", return_value=""))
        self.start(patch.object(live_mode, "front_window", return_value=99))
        self.start(patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": "their diary - Editor" if hwnd == 99 else "mine.txt - Editor", "app": "editor"}))
        told = self.task.keys("mine.txt - Editor", "ctrl+w", None)["told"]
        self.assertIn("its window closed with it", told)
        self.assertIn("'their diary - Editor' is in front now; it isn't part of this task", told)
        there["now"] = True
        self.task.new_windows.add(99)
        self.assertNotIn("isn't part", self.task.keys("mine.txt - Editor", "ctrl+w", None)["told"])

    def test_a_rename_with_nothing_selected_is_said_at_once(self):
        self.start(patch.object(ui_tree, "selected_now", return_value=[]))
        with patch.object(live_mode, "program_of", return_value="explorer.exe"):
            self.assertEqual(self.task.wrong_rename(), live_mode.NOTHING_SELECTED)
        with patch.object(live_mode, "program_of", return_value="sheets.exe"):
            self.assertEqual(self.task.wrong_rename(), "")                              # f2 opens a cell there

    def test_going_from_folder_to_folder_by_hand_is_told_once(self):
        titles = iter(["one", "two", "three", "four", "five"])
        now = {"title": "zero"}
        self.start(patch.object(live_mode.Task, "title", side_effect=lambda: now["title"]))
        self.start(patch.object(picked_file, "look", return_value=("", "C:\\work\\letters")))
        program = self.start(patch.object(live_mode, "program_of", return_value="explorer.exe"))

        def step(name, moves=True):
            was = now["title"]
            now["title"] = next(titles) if moves else was
            return self.task.by_hand(name, was)
        self.assertEqual([bool(step("click")), bool(step("press_keys", moves=False)), bool(step("click")), bool(step("keyboard")), bool(step("click"))], [False, False, False, True, False])
        self.task.done, program.return_value, titles = [], "browser.exe", iter("abc")
        self.assertEqual([step("click"), step("click")], ["", ""])

    def test_a_search_in_a_new_tab_stays_a_search(self):
        self.start(patch.object(live_mode, "is_browser", return_value=True))
        self.start(patch.object(live_mode, "own_page", return_value=True))
        self.start(patch.object(ui_tree, "focused_box", return_value={"kind": "textbox", "name": "Address and search bar"}))
        did = []
        self.start(patch.object(agent, "type_in_window", side_effect=lambda where, text, *a, **k: did.append(text) or {"ok": True}))
        self.start(patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: did.append("+".join(combos[0])) or {"ok": True}))
        self.start(patch.object(live_mode.Task, "keys", side_effect=lambda where, text, *a, **k: did.append(text) or {"ok": True}))
        for text, enter, want in (("bakery", False, ["bakery", "delete"]), ("bakery", True, ["bakery", "delete", "enter"]), ("https://bakery.example", False, ["https://bakery.example"])):
            did.clear()
            self.task.act("type_text", {"text": text, "into": "Search", **({"enter": True} if enter else {})})
            self.assertEqual(did, want)

    def test_an_hour_in_the_evening_on_a_site_that_opens_at_eleven(self):
        boxes = [dict(control("spinner", name, x, 100), range=r) for name, x, r in (("Hours", 100, (11.0, 21.0)), ("Minutes", 120, (0.0, 59.0)))]
        task = live_mode.Task("a cake at 7:30 PM", quiet)
        task.hwnd = WINDOW
        task.limits(list(enumerate(boxes, 1)))
        task.marks = [dict(enumerate(boxes, 1))]
        self.assertIn("goes from 11 to 21 and has no AM or PM", said := task.hour_of_the_day("7", "Hours"))
        self.assertTrue(said.endswith("type 19."))

    def test_a_folders_path_that_isnt_there_is_no_apps_name(self):
        self.start(patch.object(agent, "open_app", side_effect=lambda name, *a, **k: {"ok": True, "opened": name, "window": "Home - File Explorer"}))
        self.start(patch.object(desktop_apps, "find", return_value=WINDOW))
        self.start(patch.object(live_mode, "program_of", return_value="explorer.exe"))
        with patch.object(live_mode.Task, "typed_folder", autospec=True, return_value={"ok": False, "error": "There's no such folder."}) as typed:
            self.assertEqual(self.task.act("open_app", {"name": "C:\\no such\\folder here"})["error"], "There's no such folder.")
        self.assertEqual(typed.call_args.args[1], "C:\\no such\\folder here")


if __name__ == "__main__":
    unittest.main()
