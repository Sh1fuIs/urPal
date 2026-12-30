"""What task 4 showed on a slow PC (24 December 2026): paths typed while the Save window was still being put together out of sight, three files under other names
that nobody noticed, and 50 switches to the window that was in front already."""
import ctypes
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import agents
import desktop_apps
import last_look
import live_mode
import test_fast_mode
from test_fast_mode import FakeLive, FastSetup, WINDOW, call, control, quiet


class StillOpening(unittest.TestCase):
    """Real windows, off the screen and never in front."""

    def setUp(self):
        user32 = desktop_apps.user32
        user32.CreateWindowExW.restype = ctypes.c_void_p
        user32.CreateWindowExW.argtypes = [ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong] + [ctypes.c_int] * 4 + [ctypes.c_void_p] * 4
        self.task = live_mode.Task("export the drawing", quiet)
        for patcher in (patch.object(desktop_apps, "bring_to_front", return_value=True), patch.object(live_mode, "front_window", return_value=None)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.page = self.task.hwnd = self.window("Drawing 4 - Sketcher")

    def window(self, title, owner=None, shown=True):
        hwnd = desktop_apps.user32.CreateWindowExW(0x00000080, "STATIC", title, 0x80000000, -5000, -5000, 60, 40, owner, None, None, None)
        self.assertTrue(hwnd)
        self.addCleanup(desktop_apps.user32.DestroyWindow, hwnd)
        if shown:
            desktop_apps.user32.ShowWindow(hwnd, 8)  # shown, not activated
        return hwnd

    def naps(self, at, then):
        """Each short wait is counted, not slept; then() happens in the one with this number."""
        self.waits = 0

        def nap(seconds):
            self.waits += 1
            if self.waits == at:
                then()
        return patch.object(live_mode.time, "sleep", side_effect=nap)

    def test_the_dialog_that_isnt_shown_yet_is_waited_for(self):
        dialog = self.window("Exporter", self.page, shown=False)
        desktop_apps.user32.EnableWindow(self.page, False)
        with self.naps(7, lambda: desktop_apps.user32.ShowWindow(dialog, 8)):
            self.task.into_dialog()
        self.assertEqual((self.task.hwnd, self.waits), (dialog, 7))  # and not a moment longer

    def test_a_window_that_comes_back_on_without_a_dialog_is_worked_in(self):
        desktop_apps.user32.EnableWindow(self.page, False)
        with self.naps(3, lambda: desktop_apps.user32.EnableWindow(self.page, True)):
            self.task.into_dialog()
        self.assertEqual((self.task.hwnd, self.waits), (self.page, 3))

    def test_nothing_is_waited_for_when_nothing_is_opening(self):
        self.window("Tools", self.page)  # a tool window beside it
        with self.naps(0, None):
            self.assertFalse(self.task.wait_for_dialog())
            dialog = self.window("Exporter", self.page)
            desktop_apps.user32.EnableWindow(self.page, False)
            self.task.into_dialog()  # there already
        self.assertEqual((self.task.hwnd, self.waits), (dialog, 0))

    def test_a_window_that_stays_off_is_waited_for_once(self):
        desktop_apps.user32.EnableWindow(self.page, False)
        with patch.object(live_mode, "DIALOG_SHOWS", 0.1), patch.object(agent, "log_line"):
            began = time.time()
            self.task.into_dialog()
            first, began = time.time() - began, time.time()
            self.task.into_dialog()
            second = time.time() - began
        self.assertGreater(first, 0.09)
        self.assertLess(second, 0.05)
        desktop_apps.user32.EnableWindow(self.page, True)
        self.assertFalse(self.task.wait_for_dialog())
        self.assertIsNone(self.task.off_waited)  # the next time it's waited for again

    def test_a_box_that_takes_the_cursor_late_gets_the_whole_time(self):
        # The app was busy for longer than the whole wait, then its window came up with the cursor not in the box yet: "nothing opened to type in".
        before, after = (7, "Drawing 4", "Page", (0, 0, 5, 5), 50030), (9, "Exporter", "Desktop 1", (0, 0, 5, 5), 50033)
        looks = [0]

        def state():
            looks[0] += 1
            if looks[0] == 1:
                time.sleep(0.25)
            return after
        self.task.hwnd = 9
        with patch.object(live_mode, "STEP_OPENS", 0.2), patch.object(live_mode, "front_window", return_value=9), patch.object(self.task, "state", side_effect=state), \
             patch.object(self.task, "title", return_value="Exporter"), patch.object(live_mode.ui_focus, "focus_in_text_box", side_effect=[False, False, True, True]):
            self.assertEqual(self.task.ready(before, {"keys": "ctrl+e"}, {"text": "plan.svg"}, {9}), "")
        self.assertEqual(looks[0], 3)


class OneByOne(unittest.TestCase):
    """A rule about many things is held against each of them, and what that finds counts, whatever the verdict on the whole says."""
    ROW = {"rule": "every bill over 500 goes into Big", "thing": "gas.txt in Bills", "has": "6-1-0: over 500", "fits": True}

    def look(self, rows, *more, right=True):
        asked, answers = [], [{"actual": "Three bills.", "one_by_one": rows, "checked": [{"part": "bills over 500 moved", "shows": "rent.txt is in Big", "right": right}], "fix": ""}, *more]
        with patch.object(agents, "ask", side_effect=lambda rules, tool, words, *a: asked.append(words) or answers[len(asked) - 1]), patch.object(agent, "log_line"):
            return last_look.look("put every bill over 500 into Big", "1. moved rent.txt", " Files: ...", "Big - Files"), asked

    def test_one_that_was_left_behind_is_found_though_the_verdict_was_fine(self):
        sure = {"points": [{"task_says": "every bill over 500", "there": "gas.txt, 610, in Bills", "wrong": True}], "fix": "move gas.txt into Big"}
        told, asked = self.look([dict(self.ROW, treated_right=False)], sure)
        self.assertIn("gas.txt in Bills", told)
        self.assertIn("move gas.txt into Big", told)
        self.assertIn("6-1-0", asked[1])  # the second opinion gets what decides it

    def test_the_second_opinion_still_has_the_last_word(self):
        told, _ = self.look([dict(self.ROW, treated_right=False)], {"points": [{"task_says": "over 500", "there": "gas.txt: 490", "wrong": False}], "fix": ""})
        self.assertEqual(told, "")

    def test_all_treated_right_or_no_such_rule_is_one_question(self):
        for rows in ([dict(self.ROW, treated_right=True)], []):
            told, asked = self.look(rows)
            self.assertEqual((told, len(asked)), ("", 1))


class InADocument(FastSetup):
    def test_enter_is_written_where_the_app_corrects_words_and_pressed_anywhere_else(self):
        # Pressed after the text, it made Notepad write "Charlie" for "charlie".
        for corrects, keys, card, presses in ((True, "enter", "", 0), (True, "enter, enter", "", 0), (False, "enter", "", 1), (True, "ctrl+s", "", 1), (True, "enter", "may send", 0)):
            task = live_mode.Task("write the names down", quiet)
            task.hwnd = WINDOW
            with patch.object(desktop_apps, "new_lines", return_value=corrects) as lines, patch.object(desktop_apps, "press", return_value={"ok": True}) as press, \
                 patch.object(live_mode, "is_browser", return_value=False), patch.object(task, "title", return_value="names - Writer"), \
                 patch.object(live_mode, "card_for", return_value=card), patch.object(live_mode, "point_at_focus"), patch.object(agent, "log_line"), \
                 patch.object(live_mode.ui_tree, "focus_info", return_value={}), patch.object(live_mode.ui_tree, "focused_box", return_value=None), \
                 patch.object(agent, "dialog_asks_loss", return_value=False), patch.object(agent, "press_keys", return_value={"ok": True}) as asks, \
                 self.subTest(keys, corrects=corrects, card=card):
                self.assertTrue(task.keys("names - Writer", keys, None, typed=True)["ok"])
                self.assertEqual((press.call_count, asks.call_count), (presses, 1 if card else 0))  # what may send something is asked first, and is a real key
                if keys != "ctrl+s" and not card:
                    lines.assert_called_once_with(WINDOW, keys.count("enter"))
                else:
                    lines.assert_not_called()

    def test_every_message_in_the_way_of_a_new_document_is_closed(self):
        # Three tabs whose files were gone, each with a message that took ctrl+n: given up after the first, 32 s were lost.
        task = live_mode.Task("write it down", quiet)
        task.hwnd = WINDOW
        old, new = (WINDOW, "ivy.txt - Writer", "OK", (0, 0, 5, 5), live_mode.BUTTON), (WINDOW, "Untitled - Writer", "Page", (0, 0, 5, 5), 50030)
        messages, pressed = ["ivy.txt can't be found", "oak.txt can't be found", "elm.txt can't be found"], []
        with patch.object(task, "clear_notice", side_effect=lambda: messages.pop(0) if messages else ""), patch.object(live_mode, "STEP_OPENS", 0.1), \
             patch.object(task, "act", side_effect=lambda name, args: pressed.append(args["keys"]) or {"ok": True}), patch.object(agent, "log_line"), \
             patch.object(task, "state", side_effect=lambda: new if len(pressed) == 3 else old), patch.object(task, "title", return_value="Writer"), \
             patch.object(task, "in_document", return_value=False), patch.object(desktop_apps, "focus_is_document", return_value=False), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", side_effect=lambda: len(pressed) == 3), patch.object(desktop_apps, "control_text", return_value=""):
            self.assertEqual(task.ready(old, {"keys": "ctrl+n"}, {"text": "roses"}, {WINDOW}), "")
        self.assertEqual((pressed, messages), (["ctrl+n"] * 3, []))


class WordsStayAsWritten(unittest.TestCase):
    """A real text box of Windows' own, off the screen, with its spelling on."""

    def setUp(self):
        ctypes.WinDLL("Msftedit.dll")
        user32 = desktop_apps.user32
        user32.CreateWindowExW.restype = ctypes.c_void_p
        user32.CreateWindowExW.argtypes = [ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong] + [ctypes.c_int] * 4 + [ctypes.c_void_p] * 4
        self.box = user32.CreateWindowExW(0x08000080, "RICHEDIT50W", "", 0x80000004, -5000, -5000, 300, 200, None, None, None, None)  # WS_POPUP | ES_MULTILINE
        self.assertTrue(self.box)
        self.addCleanup(user32.DestroyWindow, self.box)
        self.start(patch.object(user32, "GetForegroundWindow", return_value=self.box))
        self.switch(True)

    def start(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def switch(self, on):
        was = desktop_apps._box_number(self.box, desktop_apps.EM_GETLANGOPTIONS)
        desktop_apps._box_number(self.box, desktop_apps.EM_SETLANGOPTIONS, was | desktop_apps.SPELLING if on else was & ~desktop_apps.SPELLING)

    def spelling(self):
        return bool(desktop_apps._box_number(self.box, desktop_apps.EM_GETLANGOPTIONS) & desktop_apps.SPELLING)

    def test_its_corrections_pause_only_while_something_is_written(self):
        before = desktop_apps._box_number(self.box, desktop_apps.EM_GETLANGOPTIONS)
        with desktop_apps.as_written(self.box) as paused:
            self.assertTrue(paused)
            self.assertFalse(self.spelling())
        self.assertEqual(desktop_apps._box_number(self.box, desktop_apps.EM_GETLANGOPTIONS), before)
        with self.assertRaises(ValueError), desktop_apps.as_written(self.box):
            raise ValueError
        self.assertTrue(self.spelling())  # back on after a step that broke, too

    def test_a_box_without_it_and_no_box_are_left_alone(self):
        self.switch(False)
        with desktop_apps.as_written(self.box) as paused:
            self.assertFalse(paused)
        self.assertFalse(self.spelling())
        with desktop_apps.as_written(None) as paused:
            self.assertFalse(paused)

    def test_text_and_line_ends_go_in_with_it_paused(self):
        paused, real = [], desktop_apps.flow_into

        def flow(*args):
            paused.append(not self.spelling())
            return real(*args)
        with patch.object(desktop_apps, "flow_into", side_effect=flow), patch.object(desktop_apps, "focus_is_document", return_value=True), \
             patch.object(desktop_apps, "text_box", return_value=self.box), patch.object(desktop_apps.keys, "title", return_value="names"), \
             patch.object(desktop_apps, "control_text", side_effect=lambda _: desktop_apps.text_in(self.box)):
            self.assertTrue(desktop_apps.letters_into(self.box, "ivy met charlie\n", "names", False, None)["ok"])
            self.assertTrue(desktop_apps.new_lines(self.box, 2))
            self.switch(False)
            self.assertFalse(desktop_apps.new_lines(self.box, 1))  # a plain box: the key is pressed, as ever
            self.switch(True)
            with patch.object(desktop_apps.user32, "GetWindowLongW", return_value=0):
                self.assertFalse(desktop_apps.new_lines(self.box, 1))  # a box of one line: Enter starts something there
        self.assertEqual(paused, [True, True])
        self.assertEqual(desktop_apps.text_in(self.box).replace("\r\n", "\n").replace("\r", "\n"), "ivy met charlie\n\n\n")


class ThePageLostTheCursor(FastSetup):
    """A real window off the screen with a real page in it: after a message closed, the keys went to nothing, and 25 s went by."""

    def setUp(self):
        super().setUp()
        ctypes.WinDLL("Msftedit.dll")
        self.user32 = desktop_apps.user32
        self.user32.CreateWindowExW.restype = ctypes.c_void_p
        self.user32.CreateWindowExW.argtypes = [ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong] + [ctypes.c_int] * 4 + [ctypes.c_void_p] * 4
        self.window = self.user32.CreateWindowExW(0x08000080, "Static", "names - Writer", 0x90000000, -5000, -5000, 400, 300, None, None, None, None)  # WS_POPUP | WS_VISIBLE
        self.page = self.child("RICHEDIT50W", 0x4, 380, 260)
        self.addCleanup(self.user32.DestroyWindow, self.window)
        self.task = live_mode.Task("write the names down", quiet)
        self.task.hwnd = self.window
        for patcher in (patch.object(self.user32, "GetForegroundWindow", return_value=self.window), patch.object(live_mode, "is_browser", return_value=False),
                        patch.object(agent, "log_line"), patch.object(agent, "dialog_asks_loss", return_value=False)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.keys_to(None)

    def child(self, kind, style, width, height):
        made = self.user32.CreateWindowExW(0, kind, "", 0x50000000 | style, 0, 0, width, height, self.window, None, None, None)  # WS_CHILD | WS_VISIBLE
        self.assertTrue(made)
        return made

    def keys_to(self, part):
        self.user32.SetFocus(ctypes.c_void_p(part))
        self.assertEqual(desktop_apps.focused_in(self.window), part)

    def put_back(self, *buttons):
        shown = [{"kind": "button", "name": b, "x": 5, "y": 5} for b in buttons]
        with patch.object(agent, "visible_controls", return_value=shown), patch.object(self.task, "clear_notice", return_value=""):
            return self.task.cursor_in_page()

    def test_it_gets_it_back_from_nothing_and_from_a_toolbar(self):
        self.assertTrue(self.put_back("Bold", "Add New Tab"))
        self.assertEqual(desktop_apps.focused_in(self.window), self.page)
        self.assertTrue(desktop_apps.cursor_in_document(self.window))
        self.assertFalse(self.put_back())  # it has it: nothing to do
        self.keys_to(self.child("Button", 0, 20, 20))
        self.assertFalse(desktop_apps.cursor_in_document(self.window))
        self.assertTrue(self.put_back())

    def test_never_while_the_window_asks_something(self):
        self.assertFalse(self.put_back("Don't save", "Bold"))
        self.assertIsNone(desktop_apps.focused_in(self.window))

    def test_only_a_page_that_is_the_window_and_can_be_written_in(self):
        self.user32.SetWindowPos(ctypes.c_void_p(self.page), None, 0, 0, 100, 60, 0x0016)  # a small box among other things: not the window's page
        self.assertFalse(self.put_back())
        self.user32.DestroyWindow(ctypes.c_void_p(self.page))
        self.page = self.child("RICHEDIT50W", 0x804, 380, 260)  # read only: a licence to read
        self.assertFalse(self.put_back())
        self.keys_to(self.page)
        self.assertFalse(desktop_apps.cursor_in_document(self.window))
        self.child("RICHEDIT50W", 0x4, 190, 260)  # two pages side by side: which one isn't said
        self.keys_to(None)
        self.assertFalse(self.put_back())

    def test_keys_that_would_go_to_nothing_get_it_first(self):
        pressed = []
        with patch.object(self.task, "cursor_in_page", side_effect=lambda: pressed.append("cursor")), patch.object(self.task, "title", return_value="names - Writer"), \
             patch.object(desktop_apps, "press", side_effect=lambda *a: pressed.append("keys") or {"ok": True}), patch.object(live_mode, "point_at_focus"), \
             patch.object(live_mode.ui_tree, "focus_info", return_value={}), patch.object(live_mode.ui_tree, "focused_box", return_value=None):
            self.assertTrue(self.task.keys("names - Writer", "ctrl+n", None)["ok"])
            self.keys_to(self.page)
            self.assertTrue(self.task.keys("names - Writer", "ctrl+n", None)["ok"])
        self.assertEqual(pressed, ["cursor", "keys", "keys"])

    def test_a_message_is_closed_at_once_not_after_a_wait(self):
        old, new = (self.window, "ivy.txt - Writer", "OK", (0, 0, 5, 5), live_mode.BUTTON), (self.window, "Untitled - Writer", "Page", (0, 0, 5, 5), 50030)
        pressed, began = [], time.time()
        with patch.object(self.task, "clear_notice", side_effect=["ivy.txt can't be found", ""]), patch.object(live_mode, "STEP_OPENS", 4.0), \
             patch.object(self.task, "act", side_effect=lambda name, args: pressed.append(args["keys"]) or {"ok": True}), \
             patch.object(self.task, "state", side_effect=lambda: new if pressed else old), patch.object(self.task, "in_document", return_value=False), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", side_effect=lambda: bool(pressed)), patch.object(desktop_apps, "control_text", return_value=""):
            self.assertEqual(self.task.ready(old, {"keys": "ctrl+n"}, {"text": "roses"}, {self.window}), "")
        self.assertEqual(pressed, ["ctrl+n"])
        self.assertLess(time.time() - began, 1.0)


class PastingIsWriting(FastSetup):
    def ready(self, step, following, page, now, notices=(), before=None):
        """What ready() says after `step`, the keys it pressed again, and the seconds it took. now: what the window shows once a key was pressed again."""
        task, pressed, began = live_mode.Task("copy the address into a new note", quiet), [], time.time()
        task.hwnd = WINDOW
        old, left = before or (WINDOW, "ivy.txt - Writer", "OK", (0, 0, 5, 5), live_mode.BUTTON), list(notices)
        with patch.object(task, "clear_notice", side_effect=lambda: left.pop(0) if left else ""), patch.object(live_mode, "STEP_OPENS", 0.3), \
             patch.object(live_mode, "STEP_CHANGES", 0.1), patch.object(task, "state", side_effect=lambda: now if pressed or not notices else old), \
             patch.object(task, "act", side_effect=lambda name, args: pressed.append(args["keys"]) or {"ok": True}), patch.object(agent, "log_line"), \
             patch.object(task, "title", return_value=now[1]), patch.object(task, "in_document", return_value=False), \
             patch.object(desktop_apps, "document_box", return_value=page), patch.object(desktop_apps, "focus_is_document", return_value=False), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=now[4] == 50030), patch.object(desktop_apps, "control_text", return_value=""):
            return task.ready(old, step, following, {WINDOW}), pressed, time.time() - began

    def test_a_message_that_took_ctrl_n_is_closed_before_a_paste_too(self):
        # "Cannot find c.txt": the paste after ctrl+n was held, the address copied a second time, 12 s.
        new = (WINDOW, "Untitled - Writer", "Page", (0, 0, 5, 5), 50030)
        told, pressed, _ = self.ready({"keys": "ctrl+n"}, {"keys": "ctrl+v"}, 5, new, ["ivy.txt can't be found"])
        self.assertEqual((told, pressed), ("", ["ctrl+n"]))

    def test_a_program_without_a_page_isnt_asked_for_a_cursor(self):
        # A copied picture into a new drawing: there's nothing to type in, and nothing's wrong.
        told, pressed, _ = self.ready({"keys": "ctrl+n"}, {"keys": "ctrl+v"}, None, (WINDOW, "Untitled - Painter", "Canvas", (0, 0, 9, 9), 50033),
                                      before=(WINDOW, "ivy.png - Painter", "Canvas", (0, 0, 5, 5), 50033))
        self.assertEqual((told, pressed), ("", []))

    def test_a_window_that_opened_is_still_looked_at_before_a_paste(self):
        other = 77
        with patch.object(live_mode, "front_window", return_value=other), patch.object(live_mode.Task, "keys_go_to"), patch.object(live_mode.Task, "wait_for_dialog"):
            told, _, _ = self.ready({"keys": "ctrl+s"}, {"keys": "ctrl+v"}, 5, (other, "Save as", "File name:", (0, 0, 5, 5), 50004))
        self.assertIn("look at it first", told)


class NothingToWriteIn(FastSetup):
    def test_ctrl_n_and_a_text_in_file_explorer_is_told_before_it_opens_another_window(self):
        for program, steps, goes in (("explorer.exe", [{"keys": "ctrl+n"}, {"text": "roses"}], False), ("explorer.exe", [{"keys": "ctrl+n"}, {"keys": "ctrl+l"}], True),
                                     ("explorer.exe", [{"keys": "ctrl+shift+n"}, {"text": "roses"}], True), ("writer.exe", [{"keys": "ctrl+n"}, {"text": "roses"}], True)):
            task = live_mode.Task("write roses down", quiet)
            task.hwnd = WINDOW
            with patch.object(live_mode, "program_of", return_value=program), patch.object(task, "title", return_value="Garden"), patch.object(agent, "log_line"), \
                 patch.object(task, "act", return_value={"ok": True}) as act, patch.object(task, "ready", return_value=""), patch.object(task, "state", return_value=()), \
                 patch.object(task, "folder_here", return_value=""), patch.object(task, "folder_taken", return_value=""), self.subTest(program, steps=steps):
                result = task.keyboard(steps)
                self.assertEqual((result["ok"], act.call_count), (goes, 2 if goes else 0))
                if not goes:
                    self.assertIn("open_app", result["error"])


class GoOn(FastSetup):
    """A "carry on" cut off the answer that was coming, its end was taken for a stop, and the next one cut off the answer to this one: 14 s."""
    CLICK, DONE = call("click", name="Save", x=50, y=50), call("done", reply="Saved.")
    CUT, ENDED = {"serverContent": {"interrupted": True}}, {"serverContent": {"turnComplete": True}}

    def told(self, *script, **times):
        """How often it was told to carry on until it was done."""
        self.controls = [control("button", "Save", 50, 50)]
        with patch.multiple(live_mode, **{"NUDGE_SILENT": 0.02, "NUDGE_AFTER": 0.02, "NUDGE_AGAIN": 1.5, "CUT_OFF": 0.0, **times}):
            live = self.fast("save it", [self.CLICK, *script, self.DONE])
        self.assertEqual(self.finished[-1], "Saved.")
        return sum("Carry on" in t for t in live.texts)

    def test_the_end_of_the_turn_it_cut_off_is_no_stop(self):
        self.assertEqual(self.told(*[None] * 8, self.CUT, self.ENDED, *[None] * 12), 1)

    def test_a_turn_that_really_ended_without_a_step_is_told_again_soon(self):
        self.assertGreaterEqual(self.told(*[None] * 8, self.ENDED, *[None] * 12), 2)

    def test_a_sound_that_cut_it_off_gets_it_going_at_once(self):
        # Nothing was said by urPal just before: nobody but Gemini can go on, and it won't by itself.
        self.assertGreaterEqual(self.told(self.CUT, self.ENDED, *[None] * 8, NUDGE_SILENT=9.0), 1)

    def test_real_silence_is_found_as_fast_as_before(self):
        # Four of them a second apart, or two with two seconds each.
        self.assertEqual(live_mode.QUIET_LIMIT * 1.0, live_mode.QUIET_LIMIT // 2 * 2.0)
        first, second = FakeLive([self.CLICK]), FakeLive([self.DONE])
        self.controls = [control("button", "Save", 50, 50)]
        with patch.object(live_mode, "NUDGE_SILENT", 0.02), patch.object(live_mode, "Live", side_effect=[first, second]):
            live_mode.run("save it", quiet)
        self.assertEqual(sum("Carry on" in t for t in first.texts), live_mode.QUIET_LIMIT // 2)
        self.assertEqual(self.finished, ["Saved."])


class ItWasToldToChangeThatFile(FastSetup):
    def test_no_second_question_before_a_file_its_check_named(self):
        for said, asks in (("- list.txt lacks ivy\nto do: add ivy to list.txt", False), ("- the picture has no roof", True), ("", True)):
            task = live_mode.Task("list the plants", quiet)
            task.hwnd, task.put_right = WINDOW, (task.done, said)
            with patch.object(task, "saved_document", return_value="List.txt"), patch.object(task, "foreign_text", return_value=False), patch.object(agent, "log_line"), \
                 patch.object(desktop_apps, "press", return_value={"ok": True}) as press, patch.object(live_mode, "point_at_focus"), patch.object(live_mode, "is_browser", return_value=False), \
                 patch.object(live_mode, "card_for", return_value=""), patch.object(live_mode.ui_tree, "focused_box", return_value=None), self.subTest(said):
                result = task.keys("List.txt - Writer", "ctrl+a", None)
                self.assertEqual((result["ok"], press.called), (not asks, not asks))
        task.done = ["a new task"]
        task.put_right = ([], "list.txt")
        with patch.object(task, "saved_document", return_value="List.txt"), patch.object(task, "foreign_text", return_value=False), patch.object(agent, "log_line"):
            self.assertFalse(task.keys("List.txt - Writer", "ctrl+a", None)["ok"])  # what an earlier task's check said counts no more


class NotWhereItWasSaved(FastSetup):
    def setUp(self):
        super().setUp()
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.path = Path(place.name) / "plan.svg"
        self.task = live_mode.Task("save it as plan.svg", quiet)
        self.task.hwnd, self.task.done = WINDOW, []
        self.start(patch.object(live_mode, "SAVE_SHOWS", 0.05))
        self.start(patch.object(agent, "log_line"))

    def saved(self, pressed=True, task=None):
        self.task.saving = [self.task.done if task is None else task, str(self.path), pressed]
        return self.task.saved_elsewhere()

    def test_a_file_that_is_there_costs_nothing(self):
        self.path.write_text("x")
        with patch.object(live_mode.time, "sleep") as sleep:
            self.assertEqual(self.saved(), "")
        sleep.assert_not_called()
        self.assertIsNone(self.task.saving)

    def test_the_ending_may_be_the_apps_own(self):
        Path(str(self.path) + ".txt").write_text("x")
        self.assertEqual(self.saved(), "")

    def test_a_file_that_isnt_there_holds_the_next_step_once(self):
        with patch.object(self.task, "title", return_value="Drawing 4.svg - Sketcher"), patch.object(agent, "bring_up", return_value=True):
            self.task.saving = [self.task.done, str(self.path), True]
            held = self.task.act("switch_window", {"name": "Documents"})
            self.assertFalse(held["ok"])
            self.assertIn(str(self.path), held["error"])
            self.assertIn("Drawing 4.svg", held["error"])
            self.assertNotIn(str(self.path), str(self.task.act("switch_window", {"name": "Documents"})))

    def test_it_isnt_said_too_early_or_for_another_task(self):
        self.assertEqual(self.saved(pressed=False), "")                    # only typed so far
        self.assertEqual(self.saved(task=["another"]), "")
        with patch.object(live_mode, "is_browser", return_value=True):     # a download is there when it's finished
            self.assertEqual(self.saved(), "")
        for name, answers in (("a question over it", {"IsWindow": 1, "IsWindowVisible": 1, "IsWindowEnabled": 0}), ("still open", {"IsWindow": 1, "IsWindowVisible": 1, "IsWindowEnabled": 1})):
            with self.subTest(name), patch.object(desktop_apps, "class_name", return_value="#32770" if name == "still open" else "Notepad"):
                for question, answer in answers.items():
                    self.start(patch.object(desktop_apps.user32, question, return_value=answer))
                self.assertEqual(self.saved(), "")
                self.assertTrue(self.task.saving)                          # asked again at the next step

    def test_enter_and_the_save_button_count_and_escape_takes_it_back(self):
        for keys, then in (("enter", True), ("esc", None), ("tab", False)):
            self.task.saving = [self.task.done, str(self.path), False]
            with self.subTest(keys), patch.object(agent, "press_keys", return_value={"ok": True}), patch.object(desktop_apps, "press", return_value={"ok": True}), \
                    patch.object(self.task, "title", return_value="Save as"):
                self.task.keys("Save as", keys, None)
            self.assertEqual(self.task.saving and bool(self.task.saving[2]), then)


class TheWindowInFrontAlready(FastSetup):
    def switched(self, name, title, app="Files", known=None):
        task = live_mode.Task("tidy up", quiet)
        task.hwnd = WINDOW
        with patch.object(agent.TASK, "windows", {known or title.casefold(): WINDOW}, create=True), patch.object(agent, "log_line"), \
             patch.object(desktop_apps, "describe", return_value={"title": title, "app": app}), patch.object(agent, "bring_up", return_value=True) as brought:
            return task.switch(name), brought

    def test_it_says_that_nothing_changed(self):
        for name in ("Garden - Files", "Files"):
            result, brought = self.switched(name, "Garden - Files")
            self.assertTrue(result["ok"])
            self.assertIn("in this window already ('Garden - Files')", result["check"])
            brought.assert_not_called()

    def test_a_window_asked_for_by_the_name_it_had_is_the_right_one(self):
        result, _ = self.switched("Untitled - Writer", "poem.txt - Writer", known="untitled - writer")
        self.assertTrue(result["ok"])
        self.assertIn("'poem.txt - Writer'", result["check"])

    def test_a_view_that_is_gone_isnt_ok(self):
        # The search results had been left for a folder, in the same window: "ok", 50 times.
        result, _ = self.switched("roses - Search Results in Garden - Files", "Tools - Files", known="garden - files")
        self.assertFalse(result["ok"])
        self.assertIn("no window is called 'roses - Search Results in Garden - Files' now", result["error"])
        self.assertIn("'Tools - Files'", result["error"])
        self.assertIn("error", live_mode.tell(result, None))

    def test_a_window_behind_is_brought_up_as_ever(self):
        with patch.object(live_mode, "front_window", return_value=WINDOW + 1), patch.object(live_mode, "closable", return_value=[WINDOW]):
            result, brought = self.switched("Garden", "Garden - Files")
        self.assertEqual((result["ok"], result.get("check")), (True, None))
        brought.assert_called_once()


class RoundInCircles(FastSetup):
    STEP = call("open_app", name="Weather")

    def setUp(self):
        super().setUp()
        self.controls = [control("button", "Today", 80, 300)]
        self.start(patch.object(agent, "open_app", return_value={"ok": True}))
        self.start(patch.object(agent, "window_sample", side_effect=lambda *a, **k: b"\0" * 4000))
        self.logged = []
        self.start(patch.object(agent, "log_line", side_effect=lambda line, *a: self.logged.append(line)))

    def sessions(self, *scripts):
        lives = [FakeLive(script) for script in scripts]
        with patch.object(live_mode, "Live", side_effect=lives):
            live_mode.run("what's the weather", quiet)
        return lives

    def test_the_same_step_over_and_over_gets_a_fresh_session(self):
        first, second = self.sessions([self.STEP] * 20, [call("done", reply="Sunny.")])
        self.assertEqual(self.finished, ["Sunny."])
        self.assertEqual(len(first.answers), live_mode.CIRCLE_FRESH - 1)
        self.assertNotIn("next", first.answers[1][-1]["response"])
        self.assertIn("exactly this 3 times in a row", first.answers[2][-1]["response"]["next"])
        self.assertTrue(first.closed)
        self.assertRegex(second.texts[0], r"1\. open_app .*\(\d times in a row\)\n\n")    # one line in the list of what's done, not one for each
        self.assertEqual(second.texts[0].count('Weather'), 2)
        self.assertIn("got stuck", second.texts[0])

    def test_it_ends_in_plain_words_when_fresh_sessions_do_the_same(self):
        self.sessions(*[[self.STEP] * 20 for _ in range(live_mode.RESTARTS + 1)])
        self.assertIn("I stopped halfway: it kept doing the same step, and nothing changed.", self.finished[0])

    def test_a_spoken_task_ends_and_voice_goes_on(self):
        self.start(patch.object(live_mode, "REOPENS", 0))
        said = test_fast_mode.said
        live, events, _ = test_fast_mode.VoiceMode.voice(self, [said("open the weather"), None, None] + [self.STEP] * live_mode.CIRCLE_FRESH
                                                         + [None, None, said("what time is it"), None, None, call("done", reply="Ten past nine."), test_fast_mode.VoiceMode.CLOSED])
        self.assertEqual([f["text"] for kind, f in events if kind == "said"][:2], [live_mode.LOST_TRACK, "Ten past nine."])

    def test_steps_that_change_something_go_on(self):
        names = iter(range(1000))
        with patch.object(live_mode.Task, "listing", side_effect=lambda: f"1 button 'Day {next(names)}'"):
            self.sessions([self.STEP] * 9 + [call("done", reply="Sunny.")])
        self.assertEqual(self.finished, ["Sunny."])

    def test_other_steps_in_between_start_the_count_again(self):
        self.sessions(([self.STEP] * 2 + [call("open_app", name="Clock")]) * 4 + [call("done", reply="Sunny.")])
        self.assertEqual(self.finished, ["Sunny."])
        self.assertFalse([line for line in self.logged if "times in a row and nothing changed" in line])

    def test_a_key_may_be_meant_so_often(self):
        with patch.object(live_mode.Task, "keys", return_value={"ok": True}):
            for times, fresh in ((9, False), (4 * live_mode.CIRCLE_FRESH, True)):
                self.finished.clear()
                lives = [FakeLive([call("press_keys", keys="volumeup")] * times + [call("done", reply="Louder.")]), FakeLive([call("done", reply="Loud enough.")])]
                with patch.object(live_mode, "Live", side_effect=lives):
                    live_mode.run("turn it up", quiet)
                self.assertEqual(self.finished, ["Loud enough." if fresh else "Louder."])

    def test_keys_that_move_the_picture_never_count(self):
        frames = iter(range(10 ** 6))
        with patch.object(live_mode.Task, "keys", return_value={"ok": True}), patch.object(agent, "window_sample", side_effect=lambda *a, **k: bytes([next(frames) % 250]) * 4000), \
             patch.object(agent, "pixels_moved", return_value=(500, 0)):
            self.sessions([call("press_keys", keys="right")] * (4 * live_mode.CIRCLE_FRESH + 5) + [call("done", reply="There.")])
        self.assertEqual(self.finished, ["There."])


if __name__ == "__main__":
    unittest.main()
