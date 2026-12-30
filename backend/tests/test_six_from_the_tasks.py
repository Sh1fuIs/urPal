"""Six things that went wrong in the 14 long tasks, each tried here on something else than the task it was seen in: the clock during a card, names that
are nearly the same, text typed twice in a document, finished work done again, a result not looked at, and drop-down lists."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps
import live_mode
import ui_tree
from test_fast_mode import FastSetup, FakeLive, call, control, quiet


class TheClock(FastSetup):
    """The time a card waits for the user is none of the task's own time."""

    def test_the_wait_is_measured_and_taken_once(self):
        with patch.object(agent, "ask_on_card", side_effect=lambda *a, **k: time.sleep(0.05) or True):
            agent.waited_on_cards()
            self.assertTrue(agent.ask_approval("click", "Click", "Pay later", "", quiet))
        self.assertGreaterEqual(agent.waited_on_cards(), 0.05)
        self.assertEqual(agent.waited_on_cards(), 0)

    def test_it_counts_when_the_card_is_stopped_too(self):
        def stop(*a, **k):
            time.sleep(0.03)
            raise agent.Stopped()
        agent.waited_on_cards()
        with patch.object(agent, "ask_on_card", side_effect=stop), self.assertRaises(agent.Stopped):
            agent.ask_approval("click", "Click", "Remove", "", quiet)
        self.assertGreaterEqual(agent.waited_on_cards(), 0.03)

    def test_a_long_wait_on_a_card_doesnt_end_the_task(self):
        def slow_card(*a, **k):
            agent.TASK.card_wait = getattr(agent.TASK, "card_wait", 0) + 1000  # the user came back a quarter of an hour later
            real.append(1)
            return {"ok": True}
        real, clock = [], time.time
        self.controls = [control("button", "Archive", 500, 500)]
        with patch.object(agent, "click_in_window", side_effect=slow_card), \
                patch.object(live_mode.time, "time", side_effect=lambda: clock() + 1000 * len(real)):
            self.fast("archive the newsletter", [call("click", x=500, y=500, name="Archive"), call("done", reply="Archived.")])
        self.assertEqual(self.finished, ["Archived."])

    def test_a_step_that_took_very_long_doesnt_end_it_either(self):
        real, clock = [], time.time
        self.controls = [control("button", "Archive", 500, 500)]
        with patch.object(agent, "click_in_window", side_effect=lambda *a, **k: real.append(1) or {"ok": True}), \
                patch.object(live_mode.time, "time", side_effect=lambda: clock() + 1000 * len(real)):
            self.fast("archive the newsletter", [call("click", x=500, y=500, name="Archive"), call("done", reply="Archived.")])
        self.assertEqual(self.finished, ["Archived."])


class NamesNearlyTheSame(unittest.TestCase):
    """A number that belongs to another thing with nearly the same name isn't clicked; another way to say its name is."""

    def other(self, want, have, kind="button"):
        return live_mode.another_thing(want, {"kind": kind, "name": have})

    def test_one_word_apart_is_another_thing(self):
        for want, have in (("Accept invite", "Decline invite"), ("Mute Priya", "Mute Rahul"), ("Export as PDF", "Export as PNG"),
                           ("Datei öffnen", "Datei löschen"), ("Удалить чат", "Открыть чат"), ("फ़ाइल खोलें", "फ़ाइल हटाएँ")):
            self.assertTrue(self.other(want, have), (want, have))

    def test_the_same_thing_said_otherwise_is_clicked(self):
        for want, have in (("Send button", "Send"), ("Settings", "Settings and more"), ("Inbox", "Inbox (12 unread)"), ("Pull requests tab", "Pull requests 4"),
                           ("Play", "Play (k)"), ("Notif settings", "Notification settings"), ("परिणाम", "परिणाम देखें")):
            self.assertFalse(self.other(want, have), (want, have))

    def test_a_box_is_named_freely(self):
        self.assertFalse(self.other("First name", "Last name", "textbox"))


class ADocument(FastSetup):
    """A document window that keeps what's typed in it, as an editor does."""
    TEXT = "The bakery opens at six. Fresh bread comes out of the oven at seven, and the cakes at nine."
    NEW = "The bakery opens at five. Fresh bread comes out of the oven at seven, and the cakes at ten."

    def setUp(self):
        super().setUp()
        self.held, self.picked, self.box, self.saved_as = "", False, 70, "Untitled"
        self.start(patch.object(desktop_apps, "control_text", side_effect=lambda hwnd: self.held))
        self.start(patch.object(desktop_apps, "text_box", side_effect=lambda hwnd: self.box))
        self.start(patch.object(desktop_apps, "focus_is_document", side_effect=lambda hwnd: True))
        self.start(patch.object(desktop_apps, "anything_selected", side_effect=lambda hwnd: self.picked))
        self.start(patch.object(live_mode.ui_tree, "focus_info", return_value={"name": "Text editor", "kind": live_mode.DOCUMENT_KIND, "rect": None}))
        self.start(patch.object(live_mode.ui_tree, "focused_box", return_value=None))
        self.start(patch.object(live_mode, "program_of", return_value="wordpad.exe"))
        self.start(patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": f"{self.saved_as} - WordPad", "app": "wordpad"}))
        self.typings = 0
        self.start(patch.object(agent, "type_in_window", side_effect=self.type))
        self.task = live_mode.Task("write about the bakery", quiet)
        self.task.hwnd = 5

    def type(self, where, text, new, emit, prompt, at=None, replace=False, decide=None):
        self.typings += 1
        self.held = text if replace or self.picked else self.held + text
        self.picked = False
        return {"ok": True, "verified": True}

    def keys(self, keys):
        with patch.object(live_mode.Task, "keys", return_value={"ok": True}):
            self.task.act("press_keys", {"keys": keys})

    def write(self, text, **more):
        return self.task.act("type_text", {"text": text, **more})


class TypedTwice(ADocument):
    """No text stands twice in a document because it was typed again; the user's own text is never touched."""

    def test_the_same_text_isnt_added_however_often_its_asked(self):
        self.assertTrue(self.write(self.TEXT)["ok"])
        for _ in range(3):
            self.assertFalse(self.write(self.TEXT)["ok"])
        self.assertEqual((self.held, self.typings), (self.TEXT, 1))

    def test_meant_to_stand_there_twice(self):
        self.write(self.TEXT)
        self.assertTrue(self.write(self.TEXT, over="keep")["ok"])
        self.assertEqual(self.held, self.TEXT * 2)

    def test_going_on_from_a_cut_text_adds_only_whats_new(self):
        self.write(self.TEXT)
        self.assertTrue(self.write("akes at nine.\nClosed on Monday")["ok"])
        self.assertEqual(self.held, self.TEXT + "\nClosed on Monday")

    def test_a_line_that_starts_like_the_end_of_the_last_one_is_typed_whole(self):
        self.write("Eggs, flour and sugar")
        self.write("sugar free cakes: none")
        self.assertEqual(self.held, "Eggs, flour and sugarsugar free cakes: none")

    def test_other_words_ask_and_replace_changes_it(self):
        self.write(self.TEXT)
        refused = self.write(self.NEW)
        self.assertFalse(refused["ok"])
        self.assertIn("replace", refused["error"])
        self.assertTrue(self.write(self.NEW, over="replace")["ok"])
        self.assertEqual(self.held, self.NEW)

    def test_in_another_language(self):
        old = "La boulangerie ouvre à six heures et ferme à midi le dimanche en été"
        new = "La boulangerie ouvre à cinq heures et ferme à midi le dimanche en hiver"
        self.write(old)
        self.assertFalse(self.write(new)["ok"])
        self.assertTrue(self.write(new, over="replace")["ok"])
        self.assertEqual(self.held, new)

    def test_ordinary_lines_are_never_asked_about(self):
        lines = ["1. Sony WH-1000XM5 - Rs 24,990 - rating 4.4 - delivery by Friday\n", "2. Bose QC Ultra - Rs 25,900 - rating 4.5 - delivery by Sunday\n",
                 "Best buy: the Sony, because it's cheaper and comes sooner.\n", "Best buy: the Sony\n"]
        for line in lines:
            self.assertTrue(self.write(line)["ok"], line)
        self.assertEqual(self.held, "".join(lines))

    def test_selected_text_is_typed_over_without_a_question(self):
        self.write(self.TEXT)
        self.picked = True
        self.assertTrue(self.write(self.NEW)["ok"])
        self.assertEqual(self.held, self.NEW)

    def test_taken_out_and_put_back_isnt_held(self):
        self.write(self.TEXT)
        self.held = ""
        self.keys("ctrl+a,backspace")
        self.assertTrue(self.write(self.TEXT)["ok"])
        self.assertEqual(self.held, self.TEXT)

    def test_doubled_text_can_be_put_right(self):
        self.write(self.TEXT)
        self.held = self.TEXT + "\n" + self.TEXT
        self.assertTrue(self.write(self.TEXT, over="replace")["ok"])
        self.assertEqual(self.held, self.TEXT)

    def test_the_users_own_text_is_never_replaced(self):
        self.held = "Call Asha about the rent on Friday"
        with patch.object(live_mode.Task, "new_page", return_value=False):
            self.assertFalse(self.write(self.NEW, over="replace")["ok"])
        self.assertEqual((self.held, self.typings), ("Call Asha about the rent on Friday", 0))

    def test_a_word_taken_out_of_its_own_line_is_still_its_own(self):
        self.write(self.TEXT)
        self.assertFalse(self.task.not_ours(self.TEXT.replace("The ", "", 1)))
        self.assertTrue(self.task.not_ours("Bread"))  # too little of it to be sure
        self.assertTrue(self.task.not_ours(self.TEXT + "\nCall Asha about the rent"))
        self.box = 71  # another document
        self.assertTrue(self.task.not_ours(self.TEXT.replace("The ", "", 1)))

    def test_a_step_is_remembered_whole(self):
        step = live_mode.step_words("type_text", {"text": self.TEXT * 3})
        self.assertIn(self.TEXT * 3, step)
        long = live_mode.step_words("keyboard", {"steps": [{"text": "word " * 900}]})
        self.assertLess(len(long), 900)
        self.assertIn("4500 characters are in", long)
        self.assertTrue(live_mode.is_writing(long))
        self.assertFalse(live_mode.is_writing(live_mode.step_words("type_text", {"text": "cat videos", "enter": True})))
        self.assertTrue(live_mode.is_writing(live_mode.step_words("type_text", {"text": "a long message " * 12, "enter": True})))


class DoneOnce(ADocument):
    """What's finished isn't made a second time."""

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "bakery.md")

    def saved(self):
        self.write(self.TEXT)
        Path(self.path).write_text(self.TEXT + "\r\n", encoding="utf-8")
        self.task.places_of, self.task.places, self.saved_as = self.task.done, [self.path], "bakery.md"
        self.task.saved_files.add("bakery.md")

    def test_the_same_text_over_itself_does_nothing(self):
        self.saved()
        pressed = []
        with patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos: pressed.append(combos) or {"ok": True}):
            for steps in ([{"keys": "ctrl+a"}, {"keys": "backspace"}, {"text": self.TEXT}, {"keys": "ctrl+s"}], [{"keys": "ctrl+a"}, {"text": self.TEXT}]):
                result = self.task.keyboard(steps)
                self.assertFalse(result["ok"])
                self.assertIn("exactly this already", result["error"])
        self.assertEqual((self.held, pressed), (self.TEXT, []))

    def test_other_text_over_it_isnt_stopped_by_this(self):
        self.saved()
        self.assertEqual(self.task.says_this([{"keys": "ctrl+a"}, {"text": self.NEW}]), "")

    def test_a_second_file_asked_for_in_another_language_is_made(self):
        for prompt in ("Schreib den Text über die Bäckerei in bakery.md und auch in kopie.md", "बेकरी का यह पाठ bakery.md और copy2.md दोनों में लिखो"):
            self.task = live_mode.Task(prompt, quiet)
            self.task.hwnd, self.held, self.saved_as = 5, "", "Untitled"
            self.saved()
            self.task.typed_names = {"bakery.md"}
            self.assertEqual(len(self.task.files_named()), 1, prompt)
            self.assertEqual(self.task.file_with(self.TEXT), "", prompt)
            self.task.typed_names |= set(self.task.files_named())  # that one is made too: now it's finished
            self.assertEqual(self.task.file_with(self.TEXT), self.path, prompt)

    def test_a_copy_can_always_be_asked_for(self):
        self.saved()
        self.held, self.saved_as = "", "Untitled"
        self.keys("ctrl+n")
        self.assertIn("over 'keep'", self.write(self.TEXT)["error"])
        self.assertTrue(self.write(self.TEXT, over="keep")["ok"])

    def test_no_second_file_with_the_same_text(self):
        self.saved()
        self.held, self.saved_as = "", "Untitled"
        self.keys("ctrl+n")
        for _ in range(3):
            result = self.write(self.TEXT)
            self.assertFalse(result["ok"])
            self.assertIn("bakery.md", result["error"])

    def test_a_second_file_the_user_asked_for_is_made(self):
        self.task.prompt = "save the text as bakery.md and again as copy.md"
        self.saved()
        self.held, self.saved_as = "", "Untitled"
        self.keys("ctrl+n")
        self.write(self.TEXT)
        self.assertTrue(self.write(self.TEXT)["ok"])  # held once at most, as before

    def test_the_file_that_was_just_emptied_gets_its_text_back(self):
        self.saved()
        self.held = ""
        self.keys("backspace")
        self.assertTrue(self.write(self.TEXT, same_file=True)["ok"])
        self.assertEqual(self.held, self.TEXT)


class LookedAt(FastSetup):
    """Before done, Gemini gets what's really there: what boxes hold, whole files, the saved picture; and a filled-in page isn't loaded again."""

    def test_the_list_says_what_a_box_holds(self):
        box = dict(control("spinner", "Guests", 100, 100), value="4")
        lines = live_mode.list_lines([(1, box), (2, dict(control("textbox", "City", 100, 200), value="Pune")), (3, control("textbox", "Street", 100, 300))])
        self.assertIn('holds "4"', lines[0])
        self.assertIn('holds "Pune"', lines[1])
        self.assertNotIn("holds", lines[2])

    def test_never_a_password_or_a_key(self):
        self.assertEqual(live_mode.holds(dict(control("textbox", "Password", 1, 1), value="x", password=True), "Password"), "")
        self.assertNotIn("AKIA", live_mode.holds(dict(control("textbox", "Token", 1, 1), value="AKIA" + "ABCDEFGHIJKLMNOP"), "Token"))

    def test_a_link_and_a_page_say_no_value(self):
        self.assertEqual(live_mode.holds(dict(control("link", "Help", 1, 1), value="https://example.com"), "Help"), "")

    def review_of(self, name, data):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "trip", name)
        os.makedirs(os.path.dirname(path))
        Path(path).write_bytes(data)
        self.start(patch.object(agent, "known_folders", return_value={"Documents": folder.name}))
        task = live_mode.Task("make it", quiet)
        task.hwnd, task.done = 5, ["click {}"] * live_mode.REVIEW_FROM
        task.places_of, task.places, task.story_of, task.story, task.story_began = task.done, [path], task.done, ["x"], time.time() - 5
        return task, task.review()

    def test_the_look_over_shows_this_tasks_files_whole(self):
        text = "Pack:\r\n- passport\r\n- charger\r\n- " + "socks, " * 20 + "umbrella"
        _, said = self.review_of("list.csv", text.encode())
        self.assertIn("umbrella", said)
        self.assertIn('passport" 3 "- charger"', said)

    def test_the_saved_picture_goes_along_once(self):
        data = b"\xff\xd8\xff" + b"picture"
        task, said = self.review_of("card.jpg", data)
        self.assertIn("card.jpg", said)
        self.assertEqual(task.to_show, ("card.jpg", data))

    def test_a_huge_picture_or_another_kind_of_file_doesnt(self):
        for name, data in (("big.png", b"\x89PNG" + b"0" * live_mode.PICTURE_MOST), ("fake.png", b"hello"), ("a.pdf", b"%PDF")):
            self.assertIsNone(self.review_of(name, data)[0].to_show, name)

    def test_the_picture_takes_the_place_of_a_frame(self):
        with patch.object(live_mode.Task, "review", side_effect=[None], autospec=True) as review:
            def look(task):
                task.to_show = ("card.png", b"\x89PNGsaved")
                review.side_effect = lambda task: ""
                return "Look it over once."
            review.side_effect = look
            live = self.fast("draw a birthday card", [call("click", x=5, y=5, name="Star"), call("done", reply="It's drawn."), call("done", reply="It's drawn.")])
        self.assertEqual(live.frames.count(b"\x89PNGsaved"), 1)
        self.assertEqual(self.finished, ["It's drawn."])

    def test_the_kind_of_a_picture_is_told_right(self):
        sent = []
        live = SimpleNamespace(pictures=0, ws=SimpleNamespace(send=sent.append))
        live_mode.Live.frame(live, b"\xff\xd8\xffjpg")
        live_mode.Live.frame(live, b"\x89PNGpng")
        self.assertEqual([s["realtimeInput"]["video"]["mimeType"] for s in sent], ["image/jpeg", "image/png"])


class FilledIn(FastSetup):
    PAGE = "https://hotel.example/booking"

    def setUp(self):
        super().setUp()
        self.tab, self.address, self.went, self.picks = "Booking - Google Chrome", self.PAGE, [], []
        self.start(patch.object(live_mode, "is_browser", return_value=True))
        self.start(patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": self.tab, "app": "chrome"}))
        self.start(patch.object(live_mode, "type_address", side_effect=lambda hwnd, url, emit: self.went.append(url) or {"ok": True}))
        self.start(patch.object(live_mode, "LINK_WATCH", 0))
        self.start(patch.object(live_mode.page_events, "loading", return_value=False))
        self.start(patch.object(live_mode.ui_tree, "pick_tab", side_effect=self.pick))
        self.tabs, self.pages = ["Booking - Memory usage - 21.3 MB", "Weather"], {"Booking": self.PAGE}
        self.task = live_mode.Task("book a room", quiet)
        self.task.hwnd = 5
        self.task.note_filled({"kind": "textbox", "name": "Guests"}, False)

    def pick(self, hwnd, wanted):
        self.picks.append(hwnd)
        fits = [tab for tab in self.tabs if wanted(tab)]
        if len(fits) != 1:
            return False
        title = fits[0].split(" - Memory")[0]
        self.tab, self.address = title + " - Google Chrome", self.pages.get(title, "https://weather.example/")
        return True

    def test_it_goes_back_to_the_tab(self):
        self.tab, self.address = "Weather - Google Chrome", "https://weather.example/"
        result = self.task.go_to("hotel.example/booking", "")
        self.assertTrue(result["ok"])
        self.assertIn("everything you filled in", result["check"])
        self.assertEqual((self.went, self.tab), ([], "Booking - Google Chrome"))

    def test_never_over_another_tab_of_that_name(self):
        for tabs, pages in ((["Booking", "Weather"], {"Booking": "https://train.example/"}), (["Booking - trains", "Weather"], {})):
            self.tab, self.address, self.tabs, self.pages = "Weather - Google Chrome", "https://weather.example/", tabs, pages
            self.task.back_told.clear()
            self.assertFalse(self.task.go_to(self.PAGE, "")["ok"], tabs)
            self.assertEqual((self.went, self.tab), ([], "Weather - Google Chrome"))

    def test_open_url_does_the_same(self):
        self.tab, self.address = "Weather - Google Chrome", "https://weather.example/"
        with patch.object(agent, "open_in_browser", side_effect=AssertionError("loaded again")):
            self.assertIn("everything you filled in", self.task.act("open_url", {"url": self.PAGE})["check"])

    def from_another_window(self, prompt="book a room", there=True, comes=True):
        """open_url with the form's address while window 9 is in front; the form was filled in in window 5. What it said, None when it was loaded."""
        task = live_mode.Task(prompt, quiet)
        task.hwnd, task.opened, task.filled = 9, {live_mode.site_page(self.PAGE): 5}, dict(self.task.filled)
        loaded = []
        with patch.object(live_mode, "is_browser", lambda hwnd: hwnd == 5), patch.object(live_mode.desktop_apps.user32, "IsWindow", lambda hwnd: there), \
                patch.object(live_mode.ui_tree, "document_url", side_effect=lambda hwnd: self.address if hwnd == 5 else ""), patch.object(agent, "bring_up", return_value=comes), \
                patch.object(live_mode, "front_window", return_value=None), patch.object(agent, "open_in_browser", side_effect=lambda url, *a, **k: loaded.append(url) or {"ok": False}):
            result = task.act("open_url", {"url": self.PAGE})
        return None if loaded else (task.hwnd, result["check"])

    def test_a_form_left_for_another_app_comes_back_as_it_was(self):
        # Half filled in, a look into Notepad, then open_url with its address: it was loaded once more, empty.
        window, says = self.from_another_window()
        self.assertEqual(window, 5)
        self.assertIn("still open", says)

    def test_it_comes_back_from_another_tab_of_its_window_too(self):
        self.tab, self.address = "Weather - Google Chrome", "https://weather.example/"
        window, says = self.from_another_window()
        self.assertEqual((window, self.tab), (5, "Booking - Google Chrome"))
        self.assertIn("everything you filled in", says)

    def test_it_is_loaded_when_its_window_cant_come_back(self):
        self.assertIsNone(self.from_another_window(there=False))
        self.assertIsNone(self.from_another_window(comes=False))
        self.assertIsNone(self.from_another_window("open the booking page in a new tab"))
        self.task.filled = {}
        self.tab, self.address = "Weather - Google Chrome", "https://weather.example/"
        self.assertIsNone(self.from_another_window())

    def test_already_on_it_nothing_is_loaded_and_twice_it_is(self):
        self.assertIn("still there", self.task.go_to(self.PAGE, "")["check"])
        self.assertEqual(self.went, [])
        self.task.go_to(self.PAGE, "")
        self.assertEqual(len(self.went), 1)

    def test_a_tab_thats_gone_and_a_page_not_filled_in_are_loaded(self):
        self.tab, self.address, self.tabs = "Weather - Google Chrome", "https://weather.example/", ["Weather"]
        self.task.go_to(self.PAGE, "")
        self.task.go_to("https://hotel.example/prices", "")
        self.assertEqual(len(self.went), 2)

    def test_a_search_isnt_something_filled_in(self):
        task = live_mode.Task("find a room", quiet)
        task.hwnd = 5
        task.note_filled({"kind": "textbox", "name": "Search hotels"}, False)
        task.note_filled({"kind": "textbox", "name": "Guests"}, True)
        self.assertEqual(task.filled, {})


class DropDowns(FastSetup):
    """Lists that drop down, in any app."""

    def box(self, name, rect, kind="combobox", value=""):
        return dict(control(kind, name, 0, 0), rect=rect, value=value)

    def test_the_row_a_box_shows_is_its_value(self):
        items = [self.box("Paper size", (100, 100, 300, 140)), self.box("A4", (110, 105, 180, 135), "text"), self.box("Colour", (100, 200, 300, 240), value="Black"),
                 self.box("Copies", (100, 300, 300, 340))]
        live_mode.show_choices(items)
        self.assertEqual([i["value"] for i in items if i["kind"] == "combobox"], ["A4", "Black", ""])

    def test_an_open_list_isnt_taken_for_what_it_holds(self):
        items = [self.box("Paper size", (100, 100, 300, 140))] + [self.box(name, (100, 60 + 40 * n, 300, 100 + 40 * n), "listitem")
                                                                 for n, name in enumerate(("A3", "A4", "A5"))]
        live_mode.show_choices(items)
        self.assertEqual(items[0]["value"], "")
        self.assertFalse(any(i.get("shown_in") for i in items))

    def test_a_box_to_pick_from_is_listed_with_what_it_shows(self):
        items = [dict(self.box("Paper size", (100, 100, 300, 140)), readonly=True, x=200, y=120), dict(self.box("A4", (102, 102, 298, 138), "listitem"), x=200, y=120),
                 dict(self.box("Date modified", (400, 100, 500, 140), "textbox"), readonly=True, x=450, y=120), dict(self.box("Print", (100, 300, 300, 340), "button"), x=200, y=320)]
        live_mode.show_choices(items)
        lines = live_mode.list_lines(live_mode.pick_marks(items))
        self.assertEqual(len(lines), 2)
        self.assertIn('combobox "Paper size"', lines[0])
        self.assertIn('holds "A4"', lines[0])

    def test_named_by_what_it_shows(self):
        self.controls = [dict(self.box("Paper size", (100, 100, 300, 140), value="A4"), x=200, y=120)]
        self.start(patch.object(live_mode.Task, "moved_away", return_value=""))
        self.start(patch.object(live_mode.Task, "off_limits", return_value=""))
        self.start(patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 1000)))
        self.fast("print on A3", [call("click", mark=1, name="A4"), call("done", reply="Opened it.")])
        self.assertEqual([c[0] for c in self.clicks], ["Paper size"])

    def test_the_very_window_is_clicked_not_another_of_that_name(self):
        task = live_mode.Task("print it", quiet)
        task.hwnd = 5
        with patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": "Print", "app": "reader"}), \
                patch.object(desktop_apps, "find", return_value=6), patch.object(desktop_apps, "screen_locked", return_value=False), \
                patch.object(desktop_apps, "user32", SimpleNamespace(IsWindow=lambda h: h in (5, 6), IsWindowVisible=lambda h: True)):
            where = task.where()
            self.assertEqual(agent.target_window(where, quiet), (5, None))
            self.assertEqual(agent.target_window("Reader", quiet), (6, None))  # asked for by another name: found as before
            agent.TASK.working_in = None
            self.assertEqual(agent.target_window(where, quiet), (6, None))  # normal urPal, which names its window: as before

    def test_an_app_that_shows_its_list_is_found_itself(self):
        user32 = SimpleNamespace(GetAncestor=lambda h, n: 5, GetWindowLongW=lambda h, n: live_mode.NO_ACTIVATE if h == 6 else 0)
        with patch.object(desktop_apps, "user32", user32):
            self.assertEqual([live_mode.not_its_popup(h) for h in (6, 7, None)], [5, 7, None])

    def test_a_click_on_the_shown_row_opens_its_box(self):
        task = live_mode.Task("print it", quiet)
        task.hwnd = 5
        shown, box = self.box("A4", (110, 105, 180, 135), "text"), self.box("Paper size", (100, 100, 300, 140))
        task.marks = [{1: box, 2: shown}]
        with patch.object(desktop_apps, "screen_point", return_value=(145, 120)), patch.object(desktop_apps, "make_way"), \
                patch.object(ui_tree, "web_part", return_value=None), patch.object(ui_tree, "names_at", return_value=["Paper size", "Print"]):
            self.assertEqual(task.moved_away(shown), "")
            self.assertEqual(task.moved_away(self.box("Landscape", (400, 400, 500, 440), "text")), "Paper size")  # really gone


if __name__ == "__main__":
    unittest.main()
