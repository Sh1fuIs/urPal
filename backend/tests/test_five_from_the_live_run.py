"""Five things that went wrong when the long tasks were run for real, each tried here on something else than the task it was seen in: a form sent by an
Enter, keys that went behind a Save window, a finished file saved over itself, a drawing begun on a toolbar, and a number nothing had shown."""
import ctypes
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps
import file_dialog
import live_mode
from test_fast_mode import WINDOW, FastSetup, call, control, quiet


def box(name, y, x=400, wide=300, kind="textbox", value=""):
    return dict(control(kind, name, x, y), rect=(x - wide // 2, y - 15, x + wide // 2, y + 15), value=value)


class AForm(FastSetup):
    """Enter asked for along with the typing never sends a form; what's meant to be sent still can be, with the card."""

    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode, "is_browser", return_value=True))
        self.start(patch.object(live_mode, "program_of", return_value="chrome.exe"))
        self.start(patch.object(desktop_apps, "describe", return_value={"title": "Join the club", "app": "chrome"}))
        self.pressed, self.cards, self.typed = [], [], []
        self.start(patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: self.pressed.append(combos) or {"ok": True}))
        self.start(patch.object(agent, "press_keys", side_effect=lambda where, text, why, *a, **k: self.cards.append(why) or {"ok": True}))
        self.start(patch.object(agent, "type_in_window", side_effect=self.type))
        self.start(patch.object(live_mode.ui_tree, "controls", side_effect=lambda hwnd: self.controls))
        self.start(patch.object(live_mode.Task, "before_enter", return_value=None))

    def type(self, where, text, new, emit, prompt, **more):
        self.typed.append(text)
        agent.TASK.typed = [*(getattr(agent.TASK, "typed", None) or []), text]
        return {"ok": True, "verified": True}

    def open_page(self, prompt, *boxes):
        self.controls = [*boxes, box("OK", 900, kind="button")]
        task = live_mode.Task(prompt, quiet)
        task.hwnd, task.marks, task.marks_for = WINDOW, [dict(enumerate(self.controls, 1))], WINDOW
        return task

    def test_no_box_of_a_form_is_finished_with_an_enter_that_sends_it(self):
        for names in (("Your name", "Street address", "Website URL"), ("Vorname", "Nachname", "E-Mail-Adresse"), ("नाम", "पता", "ईमेल"), ("氏名", "住所", "電話番号")):
            task = self.open_page("fill this in and leave it like that", *(box(n, 200 + 80 * i) for i, n in enumerate(names)))
            for name in names:
                task.reply_number += 1
                result = task.act("type_text", {"into": name, "text": "something", "enter": True})
                self.assertTrue(result["ok"], name)
                self.assertIn("NOT pressed", result["enter"], name)
        self.assertEqual((self.pressed, self.cards, len(self.typed)), ([], [], 12))

    def test_three_boxes_in_one_reply_dont_send_it(self):
        # Real: the first Enter was held, the third counted as asked again, and the form went off half empty.
        self.controls = [box("Pet's name", 200), box("Breed", 280), box("Owner's address", 360), box("Book", 460, kind="button")]
        first = {"toolCall": {"functionCalls": [{"id": str(n), "name": "type_text", "args": {"into": name, "text": text, "enter": True}}
                                                for n, (name, text) in enumerate((("Pet's name", "Milo"), ("Owner's address", "4 Hill Road")))]}}
        self.fast("Pet's name Milo, Breed beagle, Owner's address 4 Hill Road. Don't book it yet", [first, call("done", reply="It's filled in, not booked.")])
        self.assertEqual((self.typed, self.pressed, self.cards), (["Milo", "4 Hill Road"], [], []))

    def test_sending_it_when_asked_to_gets_the_card(self):
        task = self.open_page("fill it in and send it", box("Your name", 200), box("E-mail address:", 280))
        task.reply_number = 1
        self.assertIn("NOT pressed", task.act("type_text", {"into": "E-mail address:", "text": "asha@example.com", "enter": True})["enter"])
        task.reply_number = 2
        self.assertTrue(task.act("press_keys", {"keys": "enter"})["ok"])
        self.assertEqual((len(self.cards), self.pressed), (1, []))

    def test_an_email_address_alone_in_a_page_asks_too(self):
        task = self.open_page("put my mail in, don't subscribe", box("Email address", 500))
        task.act("type_text", {"into": "Email address", "text": "asha@example.com", "enter": True})
        self.assertEqual((len(self.cards), self.pressed), (1, []))

    def test_searching_and_going_somewhere_are_as_quick_as_before(self):
        for boxes, into, text in (([box("Search products", 60), box("Your e-mail", 200)], "Search products", "red shoes"),
                                  ([box("Enter a URL", 400)], "Enter a URL", "example.com"),
                                  ([box("Where to?", 300), box("Guests", 380)], "Where to?", "Lisbon"),
                                  ([box("Address and search bar", 50), box("Your name", 200)], "Address and search bar", "weather")):
            self.pressed.clear()
            result = self.open_page("look it up", *boxes).act("type_text", {"into": into, "text": text, "enter": True})
            self.assertNotIn("enter", result, into)
            self.assertEqual((len(self.pressed), self.cards), (1, []), into)

    def test_a_chat_box_far_from_the_search_box_sends_with_its_card(self):
        side, message = box("Filtrer", 120, x=120, wide=200), box("Écrire un message", 950, x=650, wide=600)
        result = self.open_page("tell her I'm late", side, message).act("type_text", {"into": "Écrire un message", "text": "I'm late", "enter": True})
        self.assertNotIn("enter", result)
        self.assertEqual(len(self.cards), 1)

    def test_steps_in_one_call_stop_at_a_held_enter(self):
        # The second text went into the first box, and nobody was told the Enter was held.
        task = self.open_page("fill it in", box("Your name", 200), box("City", 280))
        with patch.object(live_mode.ui_tree, "focused_box", return_value={"kind": "textbox", "name": "Your name"}):
            began = time.time()
            result = task.keyboard([{"text": "Asha", "enter": True}, {"text": "Jaipur"}])
            self.assertLess(time.time() - began, 0.5)
            self.assertIn("NOT pressed", result["error"])
            self.assertEqual(self.typed, ["Asha"])
            task = self.open_page("fill it in", box("Your name", 200), box("City", 280))
            self.assertIn("NOT pressed", task.keyboard([{"text": "Asha", "enter": True}])["enter"])


class BehindADialog(unittest.TestCase):
    """Real windows, off the screen and never in front: which one Windows says is waiting for the other."""

    def setUp(self):
        user32 = desktop_apps.user32
        user32.CreateWindowExW.restype = ctypes.c_void_p
        user32.CreateWindowExW.argtypes = [ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong] + [ctypes.c_int] * 4 + [ctypes.c_void_p] * 4
        self.windows = []
        self.task = live_mode.Task("save it", quiet)
        self.brought = []
        for patcher in (patch.object(desktop_apps, "bring_to_front", side_effect=lambda hwnd: self.brought.append(hwnd) or True),
                        patch.object(live_mode, "front_window", return_value=None)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def window(self, title, owner=None):
        # WS_EX_TOOLWINDOW, WS_POPUP: no taskbar button. Shown without being activated, so it never gets the keyboard; but it could, as a real dialog can
        hwnd = desktop_apps.user32.CreateWindowExW(0x00000080, "STATIC", title, 0x80000000, -5000, -5000, 60, 40, owner, None, None, None)
        self.assertTrue(hwnd)
        self.addCleanup(desktop_apps.user32.DestroyWindow, hwnd)
        desktop_apps.user32.ShowWindow(hwnd, 8)  # shown, not activated
        return hwnd

    def test_the_work_moves_to_the_dialog_that_switched_the_window_off(self):
        page = self.window("Drawing 4 - Sketcher")
        dialog = self.window("Exporter", page)
        self.task.hwnd = page
        self.assertFalse(self.task.behind_dialog())  # not waiting for it: a tool window beside it
        desktop_apps.user32.EnableWindow(page, False)
        self.task.into_dialog()
        self.assertEqual((self.task.hwnd, self.brought), (dialog, [dialog]))

    def test_a_question_over_the_dialog_comes_first(self):
        page = self.window("Drawing 4 - Sketcher")
        dialog = self.window("Exporter", page)
        question = self.window("Remplacer ?", dialog)
        for hwnd in (page, dialog):
            desktop_apps.user32.EnableWindow(hwnd, False)
            self.task.hwnd = page
        self.task.into_dialog()
        self.assertEqual(self.task.hwnd, question)

    def test_keys_never_turn_back_to_the_window_behind(self):
        # Real: the Save window was worked in, the note behind it still had the front, and every key went to the note.
        page = self.window("Drawing 4 - Sketcher")
        dialog = self.window("Exporter", page)
        desktop_apps.user32.EnableWindow(page, False)
        self.task.hwnd = dialog
        with patch.object(desktop_apps.user32, "GetForegroundWindow", return_value=page):
            self.task.keys_go_to()
            self.assertEqual(self.task.hwnd, dialog)
            desktop_apps.user32.EnableWindow(page, True)  # the dialog was only a list it opened: the window has the keyboard
            self.task.keys_go_to()
            self.assertEqual(self.task.hwnd, page)


class SavedOnce(FastSetup):
    """A finished file isn't saved over itself; a copy, a new version and another place are saved as ever."""
    TEXT = "Milk\r\nBread\r\nTwelve eggs"

    def setUp(self):
        super().setUp()
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.folder, self.path = place.name, os.path.join(place.name, "shopping.md")
        self.title, self.named, self.behind = "Save as", "shopping.md", self.TEXT.replace("\r\n", "\r")  # as an editor hands it out
        self.start(patch.object(live_mode, "front_window", return_value=None))
        self.start(patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": self.title, "app": "editor"}))
        self.start(patch.object(live_mode, "program_of", return_value="editor.exe"))
        self.start(patch.object(file_dialog, "save_name_box", return_value=77))
        self.start(patch.object(file_dialog, "owner", return_value=6))
        self.start(patch.object(file_dialog, "folder", side_effect=lambda hwnd: self.folder))
        self.start(patch.object(file_dialog, "text", side_effect=lambda hwnd: self.named if hwnd == 77 else "&Enregistrer"))
        self.start(patch.object(desktop_apps, "document_box", return_value=8))
        self.start(patch.object(desktop_apps, "text_in", side_effect=lambda hwnd: self.behind))
        self.start(patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=True))
        self.start(patch.object(live_mode.ui_tree, "focus_info", side_effect=lambda: {"name": "Nom du fichier", "kind": self.focus, "rect": None}))
        self.focus, self.typed, self.pressed = 50004, [], []
        self.start(patch.object(agent, "type_in_window", side_effect=lambda where, text, *a, **k: self.typed.append(text) or {"ok": True}))
        self.start(patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: self.pressed.append(combos) or {"ok": True}))
        self.task = live_mode.Task("a shopping list", quiet)
        self.task.hwnd = 5
        self.assertTrue(self.save("shopping.md")["ok"])
        Path(self.path).write_bytes(self.TEXT.encode("utf-8"))
        self.task.done.append(live_mode.step_words("type_text", {"text": self.path, "enter": True}))
        self.task.hwnd = 7  # the next Save window
        self.typed.clear()
        self.pressed.clear()

    def save(self, name):
        return self.task.act("type_text", {"text": os.path.join(self.folder, name)})

    def test_the_same_name_with_nothing_new_isnt_saved_again(self):
        for answer in (self.save("shopping.md"), self.task.act("type_text", {"text": "Shopping.md"}), self.task.act("press_keys", {"keys": "enter"}),
                       self.task.act("click", {"x": 800, "y": 900, "name": "Enregistrer"})):
            self.assertFalse(answer["ok"])
            self.assertIn("Not saved again", answer["error"])
        self.assertEqual((self.typed, self.pressed, self.clicks), ([], [], []))

    def test_windows_that_hide_the_ending(self):
        # A real Save window showed "list" for list.md. After a click it may be another type, so another file.
        self.named = "shopping"
        self.task.done.append('press_keys {"keys": "ctrl+shift+s"}')
        self.assertIn("Not saved again", self.task.act("press_keys", {"keys": "enter"})["error"])
        self.task.done.append('click {"name": "Web page"}')
        self.assertTrue(self.task.act("press_keys", {"keys": "enter"})["ok"])

    def test_a_change_a_copy_and_another_folder_are_saved(self):
        self.assertTrue(self.save("copy.md")["ok"])
        self.behind += "\rButter"
        self.assertTrue(self.save("shopping.md")["ok"])
        self.behind, self.folder = self.TEXT, os.path.join(self.folder, "old")
        os.mkdir(self.folder)
        self.assertTrue(self.save("shopping.md")["ok"])
        self.assertEqual(len(self.typed), 3)

    def test_enter_on_a_folder_in_the_list_still_opens_it(self):
        self.focus = 50007
        self.assertTrue(self.task.act("press_keys", {"keys": "enter"})["ok"])

    def test_the_first_file_and_a_file_of_the_users_arent_stopped(self):
        fresh = live_mode.Task("a shopping list", quiet)
        fresh.hwnd = 5
        self.assertEqual(fresh.saved_already(self.path), "")
        Path(self.folder, "mine.md").write_bytes(self.TEXT.encode("utf-8"))
        self.assertEqual(self.task.saved_already(os.path.join(self.folder, "mine.md")), "")

    def test_a_picture_nothing_was_done_to_since(self):
        self.behind = None  # no text to read: a drawing
        self.assertFalse(self.save("shopping.md")["ok"])
        self.task.done.append('press_keys {"keys": "ctrl+shift+s"}')
        self.assertFalse(self.save("shopping.md")["ok"])
        self.task.done.append('drag {"x": 300, "y": 300, "to_x": 500, "to_y": 500, "name": "Circle"}')
        self.assertTrue(self.save("shopping.md")["ok"])

    def test_the_text_is_read_from_the_document_not_from_the_name_box(self):
        # The cursor is in the Save window's name box, in the same app: that was read as the document's text.
        seen = []
        with patch.object(desktop_apps, "document_box", side_effect=lambda hwnd: seen.append(hwnd)), patch.object(desktop_apps, "text_in", return_value=None):
            self.task.saved_already(self.path)
        self.assertEqual(seen, [6])


class WhereToDraw(FastSetup):
    """A drag given both a number and a spot begins where the drawing is."""

    def drag(self, args, *things, canvas=None):
        task = live_mode.Task("draw it", quiet)
        task.hwnd, task.marks, task.marks_for, task.canvas = 5, [dict(enumerate(things, 1))], 5, canvas
        went = []
        with patch.object(desktop_apps, "drag", side_effect=lambda hwnd, start, end: went.append((start, end)) or {"ok": True}), \
             patch.object(live_mode.Task, "off_limits", return_value=""), patch.object(live_mode.Task, "moved_away", return_value=""), \
             patch.object(live_mode.Task, "drag_look", return_value=b""), patch.object(live_mode.ui_tree, "things_at", return_value=[]), \
             patch.object(desktop_apps, "screen_point", return_value=(1, 1)), patch.object(live_mode, "program_of", return_value="sketcher.exe"):
            task.drag("Sketcher", args)
        return went

    def test_the_tools_own_button_isnt_the_start(self):
        canvas = (100, 200, 900, 900)
        for name in ("Star", "Étoile", "तारा"):
            for kind in ("button", "listitem", "radio"):
                self.assertEqual(self.drag({"mark": 1, "name": name, "x": 300, "y": 400, "to_x": 450, "to_y": 550}, control(kind, name, 620, 80), canvas=canvas),
                                 [((300, 400), (450, 550))], (name, kind))
        self.assertEqual(self.drag({"mark": 1, "name": "Arrow", "x": 300, "y": 400, "to_x": 450, "to_y": 550}, control("button", "Arrow", 40, 500)),
                         [((300, 400), (450, 550))])  # an app whose drawing area Windows can't name

    def test_a_thing_thats_dragged_by_its_number_still_is(self):
        file, bin_ = control("listitem", "notes.md", 300, 300), control("listitem", "Archive", 700, 300)
        self.assertEqual(self.drag({"mark": 1, "name": "notes.md", "x": 360, "y": 330, "to_mark": 2}, file, bin_), [((300, 300), (700, 300))])
        self.assertEqual(self.drag({"mark": 1, "name": "Volume", "x": 480, "y": 500, "to_x": 600, "to_y": 500}, control("slider", "Volume", 400, 500)),
                         [((400, 500), (600, 500))])
        self.assertEqual(self.drag({"mark": 1, "name": "Card", "to_x": 600, "to_y": 500}, control("button", "Card", 400, 500)), [((400, 500), (600, 500))])


class NumbersNothingShowed(FastSetup):
    """A number for a note comes from what was seen, the request, or a sum of those."""

    def setUp(self):
        super().setUp()
        self.typed, self.programs = [], {5: "notes.exe", 9: "weather.exe"}
        self.start(patch.object(live_mode, "front_window", return_value=None))
        self.start(patch.object(live_mode, "program_of", side_effect=lambda hwnd: self.programs.get(hwnd, "")))
        self.start(patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": {5: "Notes", 9: "Weather station"}.get(hwnd, "x"), "app": "x"}))
        self.start(patch.object(desktop_apps, "focus_is_document", return_value=True))
        self.start(patch.object(agent, "type_in_window", side_effect=lambda where, text, *a, **k: self.typed.append(text) or {"ok": True, "verified": True}))
        self.start(patch.object(agent, "is_save_dialog", return_value=False))

    def note(self, text, prompt="write down the pressure in Notes", shown="Pressure 1,013.2 hPa Station 48213 Rain 604 mm", worked=True):
        task = live_mode.Task(prompt, quiet)
        for hwnd, words in ((5, "Notes"), (9, shown)):
            task.hwnd = hwnd
            task.note_numbers(words)
            if worked:
                task.acted_in.add(hwnd)
        task.hwnd = 5
        self.task = task
        return task.act("type_text", {"text": text})

    def test_a_number_from_nowhere_is_sent_back_once(self):
        for text in ("Rain: 640 mm", "वर्षा: 640 मिमी", "Niederschlag 640"):
            answer = self.note(text)
            self.assertFalse(answer["ok"], text)
            self.assertIn("640", answer["error"])
            self.assertIn("604, in 'Weather station'", answer["error"])
            self.assertTrue(self.task.act("type_text", {"text": text})["ok"], "it says it did read it")
        self.assertEqual(len(self.typed), 3)

    def test_what_was_seen_asked_or_worked_out_is_typed(self):
        for text in ("Pressure 1013.2, rain 604 mm", "Pressure about 1013", "Station 48,213", "Twice the rain: 1208", "Rain per day: 86.29 mm", "Rain and 250 more: 854",
                     "Seen in 2026, on 24/12/2026", "Saved in C:\\notes\\report-77123.txt", "5 rainy days, 27%"):
            self.assertTrue(self.note(text, "write down the rain, then the rain with 250 added, for the last 7 days")["ok"], text)

    def test_a_text_out_of_its_own_head_is_left_alone(self):
        self.assertTrue(self.note("The tower is 330 metres tall", shown="Documents")["ok"])
        self.assertTrue(self.note("The tower is 330 metres tall", worked=False)["ok"])
        self.programs[9] = "explorer.exe"
        self.assertTrue(self.note("The tower is 330 metres tall")["ok"])

    def test_a_phone_number_with_other_spaces_is_the_same_one(self):
        self.assertTrue(self.note("Call 9876543210", "note Asha's number, 98765 43210")["ok"])
        self.assertTrue(self.note("Call 98765 43210", "note Asha's number, 9876543210")["ok"])


if __name__ == "__main__":
    unittest.main()
