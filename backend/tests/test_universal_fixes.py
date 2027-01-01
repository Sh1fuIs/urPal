"""Fixes found in the 14-test runs: each one a rule for every app, not for the app where it showed up."""
import ctypes
import os
import shutil
import tempfile
import sys
import re
import struct
import itertools
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
import agent  # noqa: E402
import desktop_apps  # noqa: E402
import page_events  # noqa: E402
import live_mode  # noqa: E402
import ui_focus  # noqa: E402
import ui_tree  # noqa: E402


class FakeUser32:
    def __init__(self, fronts):
        self.fronts = list(fronts)

    def GetForegroundWindow(self):  # noqa: N802 - the Windows name
        return self.fronts.pop(0) if len(self.fronts) > 1 else self.fronts[0]

    def NotifyWinEvent(self, *_):  # noqa: N802
        pass


class UniversalFixes(unittest.TestCase):
    def setUp(self):
        # What's open on the PC that runs the tests says nothing about urPal: with no window in front there, four of these failed.
        for name, value in (("front_window", 7), ("usable", True)):
            standing = patch.object(live_mode, name, return_value=value)
            standing.start()
            self.addCleanup(standing.stop)

    def test_a_scroll_with_no_spot_uses_the_middle_instead_of_crashing(self):
        with patch.object(agent, "target_window", return_value=(7, None)), patch.object(agent, "show_buddy"), \
             patch.object(desktop_apps, "screen_point", return_value=(1, 1)), \
             patch.object(agent.ui_tree, "scroll_at", return_value=None), \
             patch.object(desktop_apps, "scroll", return_value={"ok": True}) as scroll:
            agent.scroll_window("Wikipedia", "down", 5, None, None, lambda *a, **k: None)
        self.assertEqual(scroll.call_args.args[3:5], (500, 500))

    def test_a_real_name_never_fits_a_thing_named_only_by_short_bits(self):
        # Asked for "ABC programming language", number 82 was the citation "[68]": it was clicked anyway.
        self.assertFalse(live_mode.fits("ABC programming language", "[68]"))
        self.assertTrue(live_mode.fits("4", "Four"))  # a short name asked for can't be judged by words
        self.assertTrue(live_mode.fits("Guido van Rossum", "Guido van Rossum"))
        self.assertTrue(live_mode.fits("Save", ""))  # a thing with no name at all: can't tell

    def test_a_browser_tab_naming_the_app_is_not_the_app(self):
        page = {"app": "chrome", "title": "Notepad - Google Search - Google Chrome"}
        self.assertTrue(agent.is_browser_page(page, "Notepad"))
        self.assertFalse(agent.is_browser_page(page, "Google Chrome"))
        self.assertFalse(agent.is_browser_page({"app": "Notepad", "title": "Untitled - Notepad"}, "Notepad"))

    def test_keys_wait_a_moment_between_and_longer_only_after_the_last(self):
        waits = []
        with patch.object(desktop_apps, "bring_to_front", return_value=True), \
             patch.object(desktop_apps, "user32", FakeUser32([5])), \
             patch.object(desktop_apps.keys, "tap"), patch.object(desktop_apps.keys, "title", return_value="Calc"), \
             patch.object(desktop_apps.time, "sleep", side_effect=waits.append):
            desktop_apps.press(5, [("1",), ("9",), ("9",), ("1",)])
        self.assertEqual(waits, [desktop_apps.KEY_GAP] * 3 + [desktop_apps.KEY_SETTLE])
        self.assertLess(sum(waits), 0.4)  # it was 1.0 s (0.25 after each key)

    def test_a_window_in_front_at_once_costs_no_fixed_wait(self):
        waits = []
        with patch.object(desktop_apps, "user32", FakeUser32([1, 9])), \
             patch.object(desktop_apps.keys, "focus", return_value=True), \
             patch.object(desktop_apps.time, "sleep", side_effect=waits.append):
            self.assertTrue(desktop_apps.bring_to_front(9))
        self.assertLessEqual(sum(waits), 0.02)  # it was a fixed 0.3 s

    def test_the_installed_apps_list_is_read_once_and_reused(self):
        agent._apps_cache[:] = [0.0, []]
        with patch.object(agent, "_read_start_apps", return_value=[{"Name": "Notepad", "AppID": "n"}]) as read:
            agent.start_apps()
            agent.start_apps()
        self.assertEqual(read.call_count, 1)
        agent._apps_cache[:] = [0.0, []]

    def test_a_folder_asked_for_as_an_app_opens_in_file_explorer(self):
        with patch.object(agent, "start_apps", return_value=[]), \
             patch.object(agent.subprocess, "Popen") as popen, patch.object(agent, "wait_for_window", return_value=None):
            result = agent.open_app("Documents", lambda *a, **k: None, "p")
        self.assertTrue(result["ok"])
        self.assertEqual(popen.call_args.args[0], ["explorer.exe", "shell:Personal"])

    def test_switch_window_goes_back_to_a_window_used_in_the_task(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 2
        agent.TASK.windows = {"python (programming language) - wikipedia - google chrome": 1}
        apps = {1: {"app": "chrome", "title": "Python - Wikipedia - Google Chrome"}, 2: {"app": "CalculatorApp", "title": "Calculator"}}
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "describe", side_effect=lambda h: apps[h]), \
             patch.object(agent, "bring_up", return_value=True):
            result = task.switch("Wikipedia")
        self.assertTrue(result["ok"])
        self.assertEqual(task.hwnd, 1)
        agent.TASK.windows = {}

    def test_numbers_from_another_page_are_forgotten(self):
        # After a click opened a new page, number 77 from the old page was clicked again (it opened a photo).
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 1
        task.marks, task.marks_page = [{77: {"kind": "link", "name": "Guido van Rossum"}}], (1, "Python - Wikipedia")
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "visible_rect", return_value=None), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": "Guido van Rossum - Wikipedia", "app": "chrome"}):
            task.listing()
        self.assertEqual(task.marks, [{}])

    def _wipe(self, box_text, typed):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd, task.typed_all = 3, typed
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "control_text", return_value=box_text), \
             patch.object(live_mode, "point_at_focus"), patch.object(live_mode, "card_for", return_value=""), \
             patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}) as press:
            result = task.keys("Notepad", "ctrl+a, backspace", None)
        return result, press.called

    def test_text_the_task_didnt_type_is_never_selected_all_and_wiped(self):
        # Notepad opened on an old document; Fast pressed ctrl+a, backspace and typed over it, then saved.
        result, pressed = self._wipe("Shopping list\nmilk", [])
        self.assertFalse(result["ok"])
        self.assertFalse(pressed)
        self.assertIn("ctrl+n", result["error"])

    def test_its_own_text_or_an_empty_box_can_still_be_replaced(self):
        self.assertTrue(self._wipe("Designer: Guido\nAge: 35", ["Designer: Guido\nAge: 35"])[1])
        self.assertTrue(self._wipe("", [])[1])
        self.assertTrue(self._wipe(None, [])[1])  # Windows can't say (a browser page): as before

    def test_replacing_a_file_asks_even_when_only_the_message_says_so(self):
        dialog = patch.object(agent, "is_dialog", return_value=True)
        dialog.start()
        self.addCleanup(dialog.stop)
        message = [{"name": "python-facts.txt already exists."}, {"name": "Do you want to replace it?"}, {"name": "Yes"}]
        with patch.object(agent, "visible_controls", return_value=message):
            self.assertTrue(agent.confirms_loss("Confirm Save As", "Yes", 5))
        with patch.object(agent, "visible_controls", return_value=[{"name": "Do you want to save changes?"}]):
            self.assertFalse(agent.confirms_loss("Notepad", "Yes", 5))
        with patch.object(agent, "visible_controls", side_effect=AssertionError("read only for Yes/OK")):
            self.assertFalse(agent.confirms_loss("Confirm Save As", "Cancel", 5))
        dialog.stop()
        with patch.object(agent, "is_dialog", return_value=False), \
             patch.object(agent, "visible_controls", side_effect=AssertionError("a whole page isn't read")):
            self.assertFalse(agent.confirms_loss("Survey - Google Chrome", "Yes", 5))

    def _type(self, box_text, document):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 3
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(task, "where", return_value="Notepad"), \
             patch.object(live_mode.desktop_apps, "control_text", return_value=box_text), \
             patch.object(live_mode.desktop_apps, "focus_is_document", return_value=document), \
             patch.object(live_mode, "program_of", return_value="notepad.exe"), \
             patch.object(agent, "type_in_window", return_value={"ok": True}) as typed:
            result = task.act("type_text", {"text": "Designer: Guido van Rossum"})
        return result, typed.called

    def test_new_writing_never_goes_into_the_users_document(self):
        result, typed = self._type("Designer: old\nAge at release: 35", True)
        self.assertFalse(typed)
        self.assertIn("ctrl+n", result["error"])
        self.assertTrue(self._type("", True)[1])            # a new, empty document
        self.assertTrue(self._type("New folder", False)[1])  # a one-line box (a file name being renamed)

    def test_text_for_a_box_that_isnt_there_is_not_typed_anywhere_else(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 3
        with patch.object(live_mode, "usable", return_value=True), patch.object(task, "where", return_value="Notepad"), \
             patch.object(agent, "visible_controls", return_value=[{"kind": "document", "name": "Text editor"}]), \
             patch.object(agent, "find_box", return_value=(None, None)), \
             patch.object(live_mode.ui_tree, "focused_box", return_value={"kind": "document", "name": "Text editor"}), \
             patch.object(agent, "type_in_window", return_value={"ok": True}) as typed:
            result = task.act("type_text", {"text": "python-facts.txt", "into": "File name:"})
        self.assertFalse(result["ok"])
        self.assertFalse(typed.called)

    def test_switch_window_prefers_the_window_whose_title_was_asked_for(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 0
        agent.TASK.windows = {"documents - file explorer": 1, "confirm folder replace": 2}
        apps = {1: {"app": "explorer", "title": "Documents - File Explorer"},
                2: {"app": "explorer", "title": "Confirm Folder Replace"}}
        with patch.object(live_mode, "usable", side_effect=lambda h: h in apps), \
             patch.object(live_mode.desktop_apps, "describe", side_effect=lambda h: apps[h]), \
             patch.object(agent, "bring_up", return_value=True):
            task.switch("Documents - File Explorer")
            self.assertEqual(task.hwnd, 1)
            task.switch("File Explorer")  # no title fits better: the program counts
            self.assertIn(task.hwnd, (1, 2))
        agent.TASK.windows = {}

    def test_the_timing_line_accounts_for_every_millisecond(self):
        live_mode.STEP.clear()
        live_mode.STEP.update({"gemini deciding": 0.8, "type_text": 3.0, "typing": 1.2, "_inner_typing": True,
                               "listing the window": 0.25, "taking the frame": 0.13, "sending": 0.02})
        line = live_mode.step_line(5.0, 1)
        live_mode.STEP.clear()
        self.assertIn("gemini deciding 800", line)
        self.assertIn("typing 1200", line)       # shown, but inside type_text: not counted twice
        self.assertIn("other 800", line)         # 5.0 - (0.8 + 3.0 + 0.25 + 0.13 + 0.02)
        self.assertIn("1 Gemini message(s) without an action", line)

    def test_the_working_windows_own_dialog_in_front_is_where_the_work_goes(self):
        # ctrl+s in Notepad: Save as came up a moment late, and the file name and Enter went to Notepad behind it.
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 10
        user32 = type("U", (), {"IsWindow": lambda self, h: True, "IsWindowEnabled": lambda self, h: True, "GetWindow": lambda self, h, kind: 10 if h == 20 else None,
                                "GetAncestor": lambda self, h, kind: 10})()
        with patch.object(live_mode, "front_window", return_value=20), patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "user32", user32), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": "Save as", "app": "Notepad"}):
            task.into_dialog()
        self.assertEqual(task.hwnd, 20)
        task.hwnd = 10
        other = type("U", (), {"IsWindowEnabled": lambda self, h: True, "GetWindow": lambda self, h, kind: None, "GetAncestor": lambda self, h, kind: h})()
        with patch.object(live_mode, "front_window", return_value=30), patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "user32", other):
            task.into_dialog()
        self.assertEqual(task.hwnd, 10)  # another app's window in front isn't taken over

    def test_an_approval_card_says_what_the_dialog_asks(self):
        texts = [{"kind": "text", "name": "Designer Guido van Rossum.txt already exists."},
                 {"kind": "text", "name": "Do you want to replace it?"}, {"kind": "button", "name": "Yes"}]
        with patch.object(agent, "is_dialog", return_value=True), patch.object(agent, "visible_controls", return_value=texts):
            self.assertEqual(agent.dialog_question(5),
                             "Designer Guido van Rossum.txt already exists. Do you want to replace it?")
        with patch.object(agent, "is_dialog", return_value=False):
            self.assertEqual(agent.dialog_question(5), "")

    def test_a_key_that_answers_a_replace_dialog_asks_like_a_click(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 7
        with patch.object(live_mode, "usable", return_value=True), patch.object(live_mode, "point_at_focus"), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": "Confirm Save As", "app": "Notepad"}), \
             patch.object(agent, "dialog_asks_loss", return_value=True), \
             patch.object(agent, "dialog_question", return_value="python-facts.txt already exists. Replace it?"), \
             patch.object(agent, "press_keys", return_value={"ok": False, "error": "Not approved."}) as asked, \
             patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}) as pressed:
            task.keys("Confirm Save As", "enter", None)
            task.keys("Confirm Save As", "y", None)
        self.assertEqual(asked.call_count, 2)
        self.assertIn("already exists", asked.call_args.args[2])
        self.assertFalse(pressed.called)
        self.assertFalse(live_mode.answers_dialog([("ctrl", "s")]))  # a shortcut, not a dialog answer

    def test_done_is_held_once_while_a_window_has_unsaved_changes(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 7
        agent.TASK.windows = {}
        task.typed_all = ["Designer notes"]  # the task wrote in it
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": "*Designer - Notepad", "app": "Notepad"}):
            self.assertEqual(task.unsaved(), "*Designer - Notepad")
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": "python-facts.txt - Notepad", "app": "Notepad"}):
            self.assertEqual(task.unsaved(), "")

    def test_save_and_open_windows_get_whole_paths_to_the_real_folders(self):
        self.assertIn("type the whole path into the File name box", live_mode.SYSTEM)
        with patch.object(agent, "known_folders", return_value={"Documents": "D:\\Docs", "Downloads": "D:\\Down"}):
            note = live_mode.folders_note()
        self.assertIn("Documents = D:\\Docs", note)  # moved folders: the real place, not a guessed C:\\Users path
        with patch.object(agent, "known_folders", return_value={}):
            self.assertEqual(live_mode.folders_note(), "")

    def test_wait_returns_once_the_screen_is_still_and_keeps_going_while_it_changes(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        clock = [0.0]
        frame = [bytes([v]) * 400 for v in (0, 60, 120, 180)]  # an upload's progress, then done
        looks = iter(frame + [frame[-1]] * 20)
        with patch.object(task, "look", side_effect=lambda: next(looks, frame[-1])), \
             patch.object(agent, "stopping", return_value=None), \
             patch.object(live_mode.time, "time", side_effect=lambda: clock[0]), \
             patch.object(live_mode.time, "sleep", side_effect=lambda s: clock.__setitem__(0, clock[0] + s)):
            result = task.wait(30, "the upload")
        self.assertEqual(result["screen"], "stopped changing")
        self.assertGreaterEqual(result["waited_seconds"], 1.5)   # waited through the changes
        self.assertLess(result["waited_seconds"], 3.0)           # and stopped about a second after they ended

    def test_a_wait_with_no_time_given_is_short_even_on_a_page_that_never_goes_still(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        clock, n = [0.0], [0]
        def look():
            n[0] += 1
            return bytes([(n[0] * 60) % 256]) * 400  # a page that keeps really changing
        with patch.object(task, "look", side_effect=look), patch.object(agent, "stopping", return_value=None), \
             patch.object(live_mode.time, "time", side_effect=lambda: clock[0]), \
             patch.object(live_mode.time, "sleep", side_effect=lambda s: clock.__setitem__(0, clock[0] + s)):
            result = task.wait(None)
        self.assertLessEqual(result["waited_seconds"], live_mode.WAIT_DEFAULT + 0.5)

    def test_a_blinking_cursor_or_spinner_is_not_a_changing_screen(self):
        page = bytes(range(256)) * 4
        cursor = bytearray(page); cursor[10] = (cursor[10] + 200) % 256; cursor[11] = (cursor[11] + 200) % 256
        self.assertFalse(live_mode.screen_moved(page, bytes(cursor)))          # 2 of 1024 samples: a cursor, a spinner
        opened = bytearray(page); opened[100:300] = bytes(200)          # a list or dialog opening
        self.assertTrue(live_mode.screen_moved(page, bytes(opened)))

    def test_a_wait_on_an_animated_page_that_is_done_ends_in_about_a_second(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        clock, n = [0.0], [0]
        def look():
            n[0] += 1
            frame = bytearray(bytes(range(256)) * 4); frame[n[0] % 1000] ^= 0xFF  # only a blinking cursor
            return bytes(frame)
        with patch.object(task, "look", side_effect=look), patch.object(agent, "stopping", return_value=None), \
             patch.object(live_mode.time, "time", side_effect=lambda: clock[0]), \
             patch.object(live_mode.time, "sleep", side_effect=lambda s: clock.__setitem__(0, clock[0] + s)):
            result = task.wait(30)
        self.assertLessEqual(result["waited_seconds"], live_mode.WAIT_STILL + 0.5)

    def test_unsaved_work_the_task_never_typed_is_not_the_tasks_to_save(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 5
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": "*my own notes - Notepad"}):
            self.assertEqual(task.unsaved(), "")                         # the user's own unsaved work
            task.typed_all = ["hello"]
            self.assertEqual(task.unsaved(), "*my own notes - Notepad")  # work this task typed

    def press_on_page(self, target, frames, title="Submit to Reddit - Google Chrome", front=True):
        """A press through Windows in a browser window; frames are what the window looks like before and after it."""
        looks = iter(frames)
        agent.TASK.unused_approvals, agent.TASK.final_held, agent.TASK.final_clicked = set(), set(), set()
        agent.TASK.unchecked_typing, agent.TASK.typed, agent.TASK.sent, agent.TASK.spots = False, [], set(), []
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value=title), \
             patch.object(agent.desktop_keys, "program", return_value="chrome.exe"), \
             patch.object(agent.desktop_apps.user32, "GetForegroundWindow", return_value=1 if front else 2), \
             patch.object(agent, "clicking_streak", return_value=None), \
             patch.object(agent, "same_spot", return_value=None), \
             patch.object(agent, "show_buddy"), \
             patch.object(agent, "press_in", return_value=target) as pressed, \
             patch.object(agent, "window_sample", side_effect=lambda h: next(looks, frames[-1])), \
             patch.object(agent, "PRESS_LOOK", 0), \
             patch.object(agent.desktop_apps, "click", return_value={"ok": True}) as clicked, \
             patch.object(agent, "watch_for_download", return_value=None), \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: r), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "unfinished", return_value=None), \
             patch.object(agent, "final_hold", return_value=(None, "")), \
             patch.object(agent, "ask_approval", return_value=True):
            agent.click_in_window("Reddit", 300, 200, target, False, lambda *a, **k: None, "make a post")
        return pressed, clicked

    def test_a_press_a_web_page_ignored_gets_a_real_click_when_asked_again(self):
        page = bytes(range(256)) * 4
        agent.TASK.dead_press = None
        pressed, clicked = self.press_on_page("Select Community", [page])          # nothing changed after the press
        self.assertEqual((pressed.call_count, clicked.call_count), (1, 0))         # a slow page may still be opening it
        pressed, clicked = self.press_on_page("Select Community", [page])
        self.assertEqual((pressed.call_count, clicked.call_count), (0, 1))
        agent.TASK.dead_press = (1, "Select Community")
        agent.new_task("something else")
        self.assertIsNone(agent.TASK.dead_press)

    def test_an_app_that_stays_busy_does_not_hold_urpal(self):
        with patch.object(agent, "window_sample", return_value=b"same" * 100), patch.object(agent, "PRESS_CHECK", 0), \
             patch.object(agent, "SCROLL_SETTLE", 0.01), patch.object(agent, "busy_for", return_value=3) as asked:
            self.assertTrue(agent.press_did_nothing(5, b"same" * 100))
        asked.assert_called_once()

    def test_a_press_that_opened_something_is_not_clicked_again(self):
        page = bytes(range(256)) * 4
        opened = bytes(page[:100]) + bytes(200) + bytes(page[300:])                 # a list opened
        pressed, clicked = self.press_on_page("Select Community", [page, opened])
        self.assertEqual(clicked.call_count, 0)

    def test_a_final_button_is_never_pressed_twice_even_if_nothing_shows(self):
        page = bytes(range(256)) * 4
        pressed, clicked = self.press_on_page("Post", [page])
        self.assertEqual(pressed.call_count, 1)
        self.assertEqual(clicked.call_count, 0)

    def test_a_browser_behind_other_windows_is_not_checked(self):
        page = bytes(range(256)) * 4
        pressed, clicked = self.press_on_page("Select Community", [page], front=False)  # the screen shows another window
        self.assertEqual(clicked.call_count, 0)

    def test_a_made_up_file_name_in_an_open_window_is_refused_with_the_real_files(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as folder:
            for name in ("Fast-urPal-60fps.mp4", "notes.txt"):
                open(os.path.join(folder, name), "w").close()
            made_up = os.path.join(folder, "Video.mp4")
            error = agent.missing_file("Open", made_up)
            self.assertIn("no file", error)
            self.assertLess(error.index("Fast-urPal-60fps.mp4"), error.index("notes.txt"))  # the typed kind first
            self.assertEqual(agent.missing_file("Open", os.path.join(folder, "Fast-urPal-60fps.mp4")), "")  # real file
            self.assertEqual(agent.missing_file("Open", folder), "")                    # a folder: Enter goes there
            self.assertEqual(agent.missing_file("Save As", made_up), "")                # saving makes a new file
            self.assertEqual(agent.missing_file("Notepad", made_up), "")                # not an Open window
            self.assertIn("no folder", agent.missing_file("Open", os.path.join(folder, "nope", "a.mp4")))

    def test_fast_never_types_a_made_up_path_into_an_open_window(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        with patch.object(task, "where", return_value="Open"), \
             patch.object(agent, "missing_file", return_value="Not typed: there's no file X.") as check:
            result = task.act("type_text", {"text": "C:\\made\\up.mp4", "enter": True})
        self.assertEqual(result, {"ok": False, "error": "Not typed: there's no file X."})
        check.assert_called_once_with("Open", "C:\\made\\up.mp4")

    def scroll_page(self, frames, moved):
        looks = iter(frames)
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="Submit - Google Chrome"), \
             patch.object(agent, "show_buddy"), \
             patch.object(agent.desktop_apps, "screen_point", return_value=(10, 10)), \
             patch.object(agent.ui_tree, "scroll_at", return_value=moved), \
             patch.object(agent.desktop_apps, "scroll", return_value={"ok": True}), \
             patch.object(agent, "window_sample", side_effect=lambda h: next(looks)), \
             patch.object(agent, "SCROLL_SETTLE", 0), \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: r):
            return agent.scroll_window("Submit", "down", 5, 500, 500, lambda *a, **k: None)

    def test_a_scroll_that_moved_nothing_says_so(self):
        page = bytes(range(256)) * 4
        result = self.scroll_page([page, page], False)
        self.assertIs(result["moved"], False)
        self.assertIn("Nothing moved", result["note"])

    def test_a_scroll_that_moved_the_page_is_plain_ok(self):
        page = bytes(range(256)) * 4
        result = self.scroll_page([page, bytes(reversed(page))], None)
        self.assertNotIn("moved", result)

    def test_a_scroll_direction_with_extra_words_keeps_its_direction(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        with patch.object(task, "where", return_value="Page - Google Chrome"), \
             patch.object(agent, "scroll_window", return_value={"ok": True}) as scrolled:
            task.act("scroll", {"direction": "up, seconds:1", "x": 500, "y": 500})
        self.assertEqual(scrolled.call_args[0][1], "up")

    def test_a_fresh_session_hears_the_done_steps_first_and_numbered(self):
        text = live_mode.continuing("Post this body: hello", ['type_text {"text": "title"}', 'type_text {"text": "hello"}'])
        self.assertLess(text.index("ALREADY DONE"), text.index("Post this body"))
        self.assertIn('1. type_text {"text": "title"}', text)
        self.assertIn("2. ", text)
        self.assertIn("nothing has been done", live_mode.continuing("Do it", []))

    def test_a_long_text_typed_twice_is_held_once_then_typed(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        body = "Fast urPal is the best free, open-source alternative to OpenAI's Skydive."
        task.typed_all = [body]
        with patch.object(live_mode, "front_window", return_value=7), patch.object(live_mode, "usable", return_value=True), patch.object(task, "where", return_value="Submit - Google Chrome"), \
             patch.object(agent, "missing_file", return_value="stop here") as reached:
            first = task.act("type_text", {"text": body})
            self.assertIn("already typed", first["error"])
            reached.assert_not_called()
            task.act("type_text", {"text": body})                       # asked again: it goes on to be typed
            reached.assert_called_once()
            task.act("type_text", {"text": "a short search"})          # short texts are never held
            self.assertEqual(reached.call_count, 2)

    def test_a_menu_button_clicked_again_in_each_new_mode_is_never_blocked(self):
        agent.TASK.spots = []
        modes = [bytes([v]) * 400 for v in (0, 60, 120, 180, 240, 30)]   # Programmer, Date, Length, ...: each looks new
        for look in modes:
            self.assertIsNone(agent.same_spot("calculatorapp.exe", 20, 30, look))

    def test_the_same_spot_clicked_while_nothing_changes_is_still_stopped(self):
        agent.TASK.spots = []
        stuck = bytes(range(256)) * 4
        for _ in range(agent.SAME_SPOT):
            self.assertIsNone(agent.same_spot("chrome.exe", 500, 500, stuck))
        self.assertIn("looks just the same", agent.same_spot("chrome.exe", 500, 500, stuck)["error"])

    def test_keys_find_the_buttons_they_press_in_order(self):
        items = [{"name": "One", "x": 10, "y": 80}, {"name": "Two", "x": 20, "y": 80}, {"name": "Plus", "x": 90, "y": 70},
                 {"name": "Equals", "x": 90, "y": 95}, {"name": "B", "x": 30, "y": 50}, {"name": "Save", "x": 5, "y": 5}]
        spots = live_mode.key_spots([["1"], ["2"], ["+"], ["b"], ["ctrl", "s"], ["x"], ["enter"]], items)
        self.assertEqual([name for _, _, name in spots], ["One", "Two", "Plus", "B", "Equals"])  # ctrl+s, x: no button

    def test_the_cursor_follows_keys_on_its_own_thread_without_holding_them(self):
        shown = []
        with patch.object(live_mode, "point_at", side_effect=lambda e, h, label, x, y, act: shown.append((x, y))), \
             patch.object(live_mode, "CURSOR_HOP", 0.2):
            began = time.time()
            live_mode.follow_keys(None, 1, [(1, 1, "One"), (2, 2, "Two"), (3, 3, "Three")], "Pressing 123")
            self.assertLess(time.time() - began, 0.05)   # the keys aren't held for the cursor
            time.sleep(0.7)
        self.assertEqual(shown, [(1, 1), (2, 2), (3, 3)])

    def test_urpal_never_waits_for_its_cursor_before_a_click(self):
        self.assertEqual(agent.POINT_LEAD, 0)

    def test_fast_never_closes_apps_or_jumps_windows_with_keys(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        with patch.object(live_mode.desktop_apps, "press") as pressed:
            for keys in ("alt+f4", "alt+tab", "ctrl+s, alt+f4", "ctrl+alt+tab"):
                result = task.keys("a.txt - Notepad", keys, None)
                self.assertFalse(result["ok"])
                self.assertIn("Not pressed", result["error"])
        pressed.assert_not_called()

    def test_windows_are_closed_only_the_ones_asked_for_and_unsaved_work_is_the_users(self):
        shown = {1: ("News - Google Chrome", "chrome"), 2: ("Mail - Google Chrome", "chrome"), 3: ("notes.txt - Notepad", "notepad"),
                 4: ("YouTube - Google Chrome", "chrome")}
        for what, name, asked in (("app", "Chrome", [1, 2, 4]), ("app", "notepad.exe", [3]), ("front", "", [3]),
                                  ("everything", "", [1, 2, 3, 4]), ("tabs", "", [1, 2, 4]), ("agents", "", [2, 4]), ("app", "YouTube", []), ("app", "", [])):
            for waiting in ([], [3]):  # Notepad asks about unsaved work and stays
                task, gone = live_mode.Task("close them", lambda *a, **k: None), []
                task.hwnd = 3
                user32 = types.SimpleNamespace(PostMessageW=lambda h, m, a, b: gone.append(h.value), IsWindowVisible=lambda h: True,
                                               IsWindow=lambda h: h not in gone or h in waiting, IsWindowEnabled=lambda h: True)
                with patch.object(live_mode, "closable", return_value=list(shown)), patch.object(live_mode, "usable", return_value=True), \
                     patch.object(live_mode.chrome_agents, "left_open", return_value={2, 4, 9}), \
                     patch.object(live_mode.desktop_apps, "user32", user32), patch.object(live_mode.desktop_apps, "cloaked", return_value=False), \
                     patch.object(live_mode.desktop_apps, "describe", side_effect=lambda h: dict(zip(("title", "app"), shown[h]))), \
                     patch.object(live_mode, "CLOSING", 0.05), patch.object(agent, "bring_up", return_value=True), patch.object(agent, "log_line"):
                    result = task.act("close_windows", {"what": what, "name": name, "keep": []})
                    if what == "everything":  # told once that it isn't only the browser
                        self.assertEqual((result["ok"], gone), (False, []))
                        self.assertIn("Notepad too, not only the browser", result["error"])
                        result = task.act("close_windows", {"what": what, "name": name, "keep": []})
                self.assertEqual(gone, asked)
                stays = [h for h in asked if h in waiting]
                self.assertEqual(result["ok"], bool(asked) and not stays)
                if stays:
                    self.assertIn("unsaved", result["error"])
                    self.assertEqual(result["still_open"], ["Notepad"])

    def _windows_down(self, *keys, stuck=(), fixed=(), low=(), crew=None):
        """(what Gemini is told after each press, the windows sent down in order, the task)"""
        shown = {1: ("News - Google Chrome", "chrome.exe"), 2: ("notes.txt - Notepad", "notepad.exe"), 3: ("Task Manager", "taskmgr.exe"), 4: ("Mail - Google Chrome", "chrome.exe")}
        task, sent, down = live_mode.Task("Can you minimize all windows?", lambda *a, **k: None), [], set(low)
        task.hwnd = 1
        user32 = types.SimpleNamespace(IsWindow=lambda h: True, IsWindowVisible=lambda h: True, IsIconic=lambda h: h in down,
                                       GetWindowLongW=lambda h, what: 0 if h in fixed else 0x20000,
                                       ShowWindowAsync=lambda h, how: sent.append((h.value, how)) or (h.value in stuck or down.add(h.value)))
        with patch.object(live_mode, "closable", return_value=list(shown)), patch.object(live_mode.desktop_apps, "user32", user32), \
             patch.object(live_mode.desktop_apps, "press") as pressed, patch.object(agent, "log_line"), patch.object(live_mode, "MINIMIZING", 0.05), \
             patch.object(live_mode, "mine", return_value=crew), \
             patch.object(live_mode.desktop_apps, "describe", side_effect=lambda h: dict(zip(("title", "app"), shown[h]))):
            told = [live_mode.tell(task.act("press_keys", {"keys": k}), None) for k in keys]
        pressed.assert_not_called()  # never the real Windows key
        return told, sent, task

    def test_minimize_all_is_one_step_and_a_second_time_never_brings_them_back(self):
        # Real: win+d and windows+d were "Unknown key", and after 8 s "I have minimized the current window for you".
        for keys in ("win+d", "Windows + D", "super+m"):
            told, sent, task = self._windows_down(keys, keys)
            self.assertEqual(sent, [(4, 7), (3, 7), (2, 7), (1, 7)])  # from the back, and nothing the second time
            self.assertEqual([t["ok"] for t in told], [True, True])
            self.assertEqual(told[0]["minimized"], sorted(told[0]["minimized"]))
            self.assertEqual(len(told[0]["minimized"]), 3)  # Chrome once
            self.assertIn("already", told[1]["check"])
            self.assertIsNone(task.hwnd)

    def test_minimize_all_leaves_what_cant_go_down_and_says_what_stayed(self):
        told, sent, _ = self._windows_down("win+d", low=(2,), fixed=(4,))
        self.assertEqual([h for h, _ in sent], [3, 1])
        told, _, task = self._windows_down("win+d", stuck=(3,))
        self.assertFalse(told[0]["ok"])
        self.assertEqual(len(told[0]["still_open"]), 1)
        self.assertIn("tell the user", told[0]["error"])
        self.assertEqual(task.hwnd, 3)

    def test_no_other_windows_key_and_none_by_an_agent(self):
        for keys in ("win+r", "windows+l", "win", "win+x, u", "win+d, enter", "ctrl+win+d", "Windows"):
            (told,), sent, _ = self._windows_down(keys)
            self.assertEqual((told["ok"], sent), (False, []), keys)
            self.assertIn("open_app", told["error"])
        (told,), sent, _ = self._windows_down("win+d", crew=object())
        self.assertEqual((told["ok"], sent), (False, []))
        for keys in ("ctrl+s", "ctrl+w, enter", "d", "alt+space, n", "ctrl+shift+n", "w i n"):
            self.assertEqual(live_mode.windows_key(keys), "", keys)

    def _close_all(self, prompt, *calls):
        """(what Gemini is told after each call, the windows that were closed)"""
        shown = {1: ("News about Claude - Google Chrome", "chrome.exe"), 2: ("App review \u2014 Claude", "claude.exe"), 3: ("notes.txt - Notepad", "notepad.exe")}
        task, gone = live_mode.Task(prompt, lambda *a, **k: None), []
        with patch.object(live_mode, "closable", return_value=list(shown)), patch.object(agent, "log_line"), \
             patch.object(live_mode, "ask_to_close", side_effect=lambda hs: (gone.extend(hs) or [], [])), \
             patch.object(live_mode.desktop_apps, "describe", side_effect=lambda h: dict(zip(("title", "app"), shown[h]))):
            return [task.act("close_windows", {"what": "everything", **more}) for more in calls], gone

    def test_what_the_user_leaves_out_stays_open(self):
        prompt = "close all winowds except claude"  # real: everything was closed, Claude too
        results, gone = self._close_all(prompt, {"keep": ["Claude"]})
        self.assertEqual((results[0]["ok"], gone), (True, [1, 3]))  # the app, not a page about it
        self.assertEqual(self._close_all("close all but my notes", {"keep": ["notes.txt"]})[1], [1, 2])  # by its title

    def test_nothing_closes_while_it_is_unclear_what_stays(self):
        for prompt, more, words in (("close all except claude", {}, "say in keep"), ("close all except claude", {"keep": []}, "names Claude"),
                                    ("close all except spotify", {"keep": ["Spotify"]}, "no open app")):
            results, gone = self._close_all(prompt, more)
            self.assertEqual((results[0]["ok"], gone), (False, []), prompt)
            self.assertIn(words, results[0]["error"])
        self.assertEqual(self._close_all("close everything, claude too", {"keep": []}, {"keep": []})[1], [1, 2, 3])  # asked once
        self.assertEqual(self._close_all("close all windows", {"keep": []})[1], [1, 2, 3])

    def test_unsaved_work_is_never_thrown_away_by_itself(self):
        buttons = {1: {"kind": "button", "name": "Save", "x": 300, "y": 500}, 2: {"kind": "button", "name": "Don\u2019t save", "x": 500, "y": 500},
                   3: {"kind": "button", "name": "Cancel", "x": 700, "y": 500}}
        for prompt, name, args, refused in (
                ("close all windows", "click", {"name": "Don't save", "mark": 2}, True), ("close all windows", "click", {"name": "button", "mark": 2}, True),
                ("close all windows", "click", {"name": "that", "x": 505, "y": 498}, True), ("close all windows", "press_keys", {"keys": "Alt+N"}, True),
                ("close all windows", "press_keys", {"keys": "enter"}, True), ("close all windows", "press_keys", {"keys": "escape"}, False),
                ("close all windows", "click_several", {"clicks": [{"name": "Don't save", "mark": 2}]}, True),
                ("close all windows", "click", {"name": "Cancel", "mark": 3}, False), ("close notepad without saving", "click", {"name": "Don't save", "mark": 2}, False),
                ("close it, don't save", "press_keys", {"keys": "n"}, False)):
            task = live_mode.Task(prompt, lambda *a, **k: None)
            task.hwnd, task.marks = 3, [buttons]
            with patch.object(live_mode.ui_tree, "focus_info", return_value={"name": "Don\u2019t save"}), patch.object(agent, "dialog_question", return_value=""):
                self.assertEqual(task.loses_work(name, args), refused, (prompt, args))
                if refused:
                    with patch.object(agent, "log_line"):
                        self.assertIn("only the user decides", task.act(name, args)["error"])

    def test_no_means_dont_save_only_when_the_question_is_about_saving(self):
        for question, refused in (("Do you want to save changes to Book1?", True), ("Do you want to restart?", False)):
            task = live_mode.Task("close it", lambda *a, **k: None)
            task.hwnd, task.marks = 3, [{1: {"kind": "button", "name": "No"}}]
            with patch.object(agent, "dialog_question", return_value=question):
                self.assertEqual(task.loses_work("click", {"name": "No", "mark": 1}), refused)

    def test_agents_never_get_the_closing_tool(self):
        self.assertNotIn("close_windows", [t["name"] for t in live_mode.TOOLS[0]["functionDeclarations"]])

    def test_switch_window_finds_a_window_by_the_title_it_has_now(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = None
        agent.TASK.windows = {"agent-test-04 - file explorer": 42}       # first seen in another folder
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": "inbox - File Explorer", "app": "explorer.exe"}), \
             patch.object(agent, "bring_up", return_value=True):
            result = task.switch("inbox - File Explorer")
        self.assertTrue(result["ok"])
        self.assertEqual(task.hwnd, 42)

    def test_text_the_task_typed_in_pieces_is_still_its_own(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd, task.typed_all = 5, ["alpha", "bravo"]
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "control_text", return_value="alphabravo"):
            self.assertFalse(task.foreign_text())
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "control_text", return_value="alphabravo\nthe user's notes"):
            self.assertTrue(task.foreign_text())

    def test_going_to_the_same_path_again_is_never_held(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        path = "C:\\Users\\sahar\\Documents\\agent-test-04\\inbox"
        task.typed_all = [path]
        with patch.object(task, "where", return_value="archive - File Explorer"), \
             patch.object(live_mode, "explorer_path_typing", return_value=False), \
             patch.object(agent, "missing_file", return_value="stop here") as reached:
            task.act("type_text", {"text": path, "into": "Address Bar", "enter": True})
        reached.assert_called_once()   # went on to type it

    def test_a_windows_close_button_is_never_clicked_but_a_dialogs_is(self):
        self.assertTrue(live_mode.closes_window("Close", 980, 10))
        self.assertFalse(live_mode.closes_window("Close", 500, 900))      # a dialog's Close button
        self.assertFalse(live_mode.closes_window("Close Tab", 300, 20))   # a tab the task made

    def test_file_explorer_goes_to_folders_by_clicks_not_typed_paths(self):
        with patch.object(live_mode, "program_of", return_value="explorer.exe"):
            self.assertTrue(live_mode.explorer_path_typing(1, "archive - File Explorer", "C:\\Users\\me\\Documents\\inbox"))
            self.assertTrue(live_mode.explorer_path_typing(1, "archive - File Explorer", "inbox", "Address Bar"))
            self.assertFalse(live_mode.explorer_path_typing(1, "inbox - File Explorer", "b-kept"))          # a rename
            self.assertFalse(live_mode.explorer_path_typing(1, "Save as", "C:\\Users\\me\\a.txt"))      # a Save window
        with patch.object(live_mode, "program_of", return_value="notepad.exe"):
            self.assertFalse(live_mode.explorer_path_typing(1, "a.txt - Notepad", "C:\\Users\\me\\a.txt"))

    def test_text_made_of_the_tasks_pieces_in_any_order_is_its_own(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd, task.typed_all = 5, ["alpha", "a.txt", "charlie"]
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "control_text", return_value="alphacharlie"):
            self.assertFalse(task.foreign_text())

    def _saved_doc(self, title, args, focus=None, document=True, saved=("a.txt",), have="alpha"):
        """(the tool's answer, what reached the window) for typing in a window with this title."""
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd, task.typed_all, task.saved_files = 5, ["alpha"], set(saved)
        typed = []
        items = [{"kind": "textbox", "name": n, "x": 5, "y": 5, "enabled": True} for n in ("Text editor", "Find")]
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode, "program_of", return_value="notepad.exe"), \
             patch.object(task, "where", return_value=title, create=True), \
             patch.object(task, "foreign_text", return_value=False), \
             patch.object(live_mode, "point_at"), patch.object(live_mode, "point_at_focus"), \
             patch.object(agent, "visible_controls", return_value=items), \
             patch.object(agent, "missing_file", return_value=""), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": title}), \
             patch.object(live_mode.desktop_apps, "focus_is_document", return_value=document), \
             patch.object(live_mode.desktop_apps, "control_text", return_value=have), \
             patch.object(live_mode.ui_tree, "focused_box", return_value=None), \
             patch.object(live_mode.ui_tree, "focus_info", return_value=focus or {"kind": 50030, "name": "Text editor"}), \
             patch.object(agent, "type_in_window", side_effect=lambda w, text, *a, **k: typed.append(text) or {"ok": True}):
            return task.act("type_text", args), typed, task

    def test_another_files_text_never_goes_into_a_saved_file(self):
        for title in ("a.txt - Notepad", "*a.txt - Notepad", "a - Notepad", "a.txt - inbox - Visual Studio Code"):
            for args in ({"text": "bravo"}, {"text": "bravo", "into": "Text editor"}):
                result, typed, _ = self._saved_doc(title, args)
                self.assertFalse(result["ok"], (title, args))
                self.assertIn("ctrl+n", result["error"])
                self.assertEqual(typed, [])

    def test_a_new_document_other_boxes_and_the_same_file_on_purpose_still_work(self):
        find = {"kind": 50004, "name": "Find"}
        for title, args, focus, document in (
                ("Untitled - Notepad", {"text": "bravo"}, None, True),
                ("data.txt - Notepad", {"text": "bravo"}, None, True),          # not a.txt
                ("a.txt - Notepad", {"text": "more", "same_file": True}, None, True),
                ("a.txt - Notepad", {"text": "alpha", "into": "Find"}, None, True),
                ("a.txt - Notepad", {"text": "alpha"}, find, False)):
            result, typed, _ = self._saved_doc(title, args, focus, document)
            self.assertTrue(result["ok"], (title, args, result))
            self.assertEqual(typed, [args["text"]])

    def test_a_file_saved_while_empty_gets_its_text_without_a_refusal(self):
        self.assertTrue(self._saved_doc("a.txt - Notepad", {"text": "line"}, have="")[0]["ok"])
        self.assertFalse(self._saved_doc("a.txt - Notepad", {"text": "line"}, have=None)[0]["ok"])  # can't be read

    def test_a_name_typed_in_a_save_window_marks_that_file_saved_and_an_open_one_does_not(self):
        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "b.txt")                  # a folder that is there
        self.assertEqual(self._saved_doc("Save as", {"text": path}, saved=())[2].saved_files, {"b.txt"})
        self.assertEqual(self._saved_doc("Open", {"text": path}, saved=())[2].saved_files, set())

    def test_the_saved_file_check_asks_windows_nothing_until_a_file_is_saved(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        with patch.object(live_mode.desktop_apps, "describe", side_effect=AssertionError("asked")), \
             patch.object(live_mode.ui_tree, "focus_info", side_effect=AssertionError("asked")):
            self.assertEqual(task.saved_document(), "")

    def _round(self, trail, title, name, args, hwnd=5):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd, task.trail = hwnd, trail
        with patch.object(task, "title", return_value=title):
            return task.went_round(name, args)

    def test_enter_never_reopens_the_folder_just_left(self):
        enter = ("press_keys", {"keys": "enter"})
        trail = [(5, "agent-test-04", "enter"), (5, "archive", "")]   # opened archive, came back
        self.assertEqual(self._round(trail, "agent-test-04", *enter), "archive")
        self.assertEqual(self._round(trail + [(5, "agent-test-04", "")], "agent-test-04", *enter), "")  # selected another
        self.assertEqual(self._round(trail, "Documents", *enter), "")                    # somewhere else now
        self.assertEqual(self._round(trail, "agent-test-04", *enter, hwnd=6), "")          # another window
        self.assertEqual(self._round(trail, "agent-test-04", "press_keys", {"keys": "down,enter"}), "")  # the next one
        self.assertEqual(self._round([], "agent-test-04", *enter), "")

    def test_a_clicked_thing_can_be_opened_twice_but_not_round_and_round(self):
        click, trip = ("click", {"name": "Reviews"}), [(5, "Shop", "click reviews"), (5, "Reviews page", "")]
        self.assertEqual(self._round(trip, "Shop", *click), "")
        self.assertEqual(self._round(trip * 2, "Shop", *click), "Reviews page")
        other = [(5, "Shop", "click photos"), (5, "Photos page", "")]
        self.assertEqual(self._round(trip + other, "Shop", *click), "")

    def test_going_back_is_never_called_a_loop(self):
        # Every item page has the same title: open one, back, open the next, back.
        for name, args in (("press_keys", {"keys": "alt+left"}), ("click", {"name": "Back"}),
                           ("click", {"name": 'Up to "agent-test-04" (Alt + Up Arrow)'})):
            self.assertEqual(live_mode.step_key(name, args), "")

    def test_one_rule_says_when_to_click_and_when_to_press_enter(self):
        rule = "Press Enter only right after typing something"
        self.assertEqual(live_mode.SYSTEM.count(rule), 1)
        self.assertIn("one click selects it, to copy, rename or delete it or see its details; double true opens it", live_mode.SYSTEM)
        self.assertIn("only if clicking it did nothing may you select it and use Enter", live_mode.SYSTEM)
        self.assertNotIn("never with enter:", live_mode.SYSTEM)   # no second rule for File Explorer

    def test_the_same_row_in_another_folder_is_another_place(self):
        # 'archive' refused three times for files clicked in 'inbox' at that height; the task ended there.
        same = b"\x50" * 2000
        with patch.object(agent.TASK, "spots", [], create=True):
            for _ in range(3):
                self.assertIsNone(agent.same_spot("explorer.exe", 300, 300, same, "inbox - File Explorer"))
            self.assertIsNone(agent.same_spot("explorer.exe", 300, 300, same, "agent-test-04 - File Explorer"))
            stuck = agent.same_spot("explorer.exe", 300, 300, same, "inbox - File Explorer")
        self.assertIn("looks just the same", stuck["error"])

    def test_a_double_click_gets_a_look_only_where_it_clicked_before(self):
        with patch.object(agent, "target_window", return_value=(5, None)), \
             patch.object(agent.desktop_keys, "title", return_value="inbox"), \
             patch.object(agent.desktop_keys, "program", return_value="explorer.exe"), \
             patch.object(agent, "risky_click", return_value=False), patch.object(agent, "confirms_loss", return_value=False), \
             patch.object(agent, "clicking_streak", return_value=None), \
             patch.object(agent, "window_sample", return_value=b"look") as look, \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, s: r), \
             patch.object(agent.TASK, "spots", [], create=True), \
             patch.object(agent, "same_spot", return_value={"ok": False, "error": "stop here"}) as spot:
            def double():
                agent.click_in_window("inbox", 1, 1, "archive", True, lambda *a, **k: None, "p")
            double()
            look.assert_not_called()
            agent.TASK.spots = [("explorer.exe", 1, 1, b"", "another folder")]
            double()
            look.assert_not_called()
            agent.TASK.spots = [("explorer.exe", 1, 1, b"", "inbox")]
            double()
            look.assert_called_once()
        self.assertEqual(spot.call_args.args[3:], (b"look", "inbox"))

    def _words(self, text, focused, boxes=("Text editor",), browser=False):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 5
        task.marks = [{1: {"kind": "button", "name": "File"}, **{n + 2: {"kind": "textbox", "name": b} for n, b in enumerate(boxes)}}]
        with patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=focused), \
             patch.object(live_mode, "is_browser", return_value=browser):
            return task.words_to_nowhere(text)

    def test_words_are_never_sent_as_key_presses_where_there_is_a_text_box(self):
        self.assertIn("'Text editor'", self._words("alpha", False))
        for text in ("alpha", "backspace,backspace,charlie", "ctrl+a, charlie"):
            self.assertIn("type_text", self._words(text, True), text)
        self.assertEqual(self._words("alpha", None), "")            # Windows can't say
        self.assertEqual(self._words("alpha", False, boxes=()), "")  # an app with no text box
        self.assertEqual(self._words("crane", False, boxes=("Address and search bar",), browser=True), "")  # a word game
        for keys in ("ctrl+s", "k", "enter", "space", "1991-1956=", "alt+left, enter", "down, down", "ctrl+s then enter"):
            self.assertEqual(self._words(keys, True), "", keys)

    def test_a_file_saved_with_ctrl_s_is_finished_too(self):
        for title, want in (("*b.txt - Notepad", {"b.txt"}), ("*Untitled - Notepad", set())):
            task = live_mode.Task("p", lambda *a, **k: None)
            task.hwnd, task.typed_all = 5, ["bravo"]
            with patch.object(task, "title", return_value=title), patch.object(live_mode, "point_at_focus"), \
                 patch.object(live_mode, "card_for", return_value=""), patch.object(live_mode, "is_browser", return_value=False), \
                 patch.object(live_mode, "program_of", return_value="notepad.exe"), \
                 patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}):
                self.assertTrue(task.keys(title, "ctrl+s", None)["ok"])
            self.assertEqual(task.saved_files, want)

    def test_gemini_is_told_when_another_document_is_in_front(self):
        self.assertIn("shows 'b.txt'", live_mode.wrong_document("c", "*b.txt - Notepad"))
        for title in ("c.txt - Notepad", "*c.txt - Notepad", "c - Notepad", ""):
            self.assertEqual(live_mode.wrong_document("c", title), "", title)
        self.assertEqual(live_mode.wrong_document("c.txt", "c - Notepad"), "")

    def _steps(self, steps, world, title="Documents - File Explorer"):
        """Runs keyboard steps in a pretend Windows: world maps a step to the (window, title, in a box) it leads to."""
        task, did = live_mode.Task("p", lambda *a, **k: None), []
        now = [(5, title, False)]
        task.hwnd = 5

        def act(name, args):
            key = args.get("keys") or args["text"] + ("\n" if args.get("enter") else "")
            did.append(key)
            now[0] = world.get(key, now[0])
            return {"ok": True} if now[0] else {"ok": False, "error": "no."}
        with patch.object(task, "act", side_effect=act), \
             patch.object(live_mode, "front_window", side_effect=lambda: now[0][0]), \
             patch.object(task, "title", side_effect=lambda: now[0][1] if now[0] else ""), \
             patch.object(live_mode.ui_tree, "focus_info", side_effect=lambda: {"name": now[0][1], "rect": now[0][2], "kind": (now[0][3:] or (None,))[0]}), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", side_effect=lambda: now[0][2]), \
             patch.object(live_mode.desktop_apps, "control_text", return_value="old"), \
             patch.multiple(live_mode, STEP_LOOK=0.001, STEP_OPENS=0.02, STEP_CHANGES=0.01):
            return task.keyboard(steps), did

    def test_a_folder_is_made_in_one_keyboard_call(self):
        result, did = self._steps([{"keys": "ctrl+shift+n"}, {"text": "inbox", "enter": True}],
                                  {"ctrl+shift+n": (5, "Documents - File Explorer", True)})
        self.assertTrue(result["ok"])
        self.assertEqual(did, ["ctrl+shift+n", "inbox\n"])

    def test_a_text_file_is_made_in_one_keyboard_call_and_stops_at_a_question(self):
        steps = [{"keys": "ctrl+n"}, {"text": "alpha"}, {"keys": "ctrl+s"}, {"text": "a.txt", "enter": True}, {"keys": "ctrl+n"}]
        world = {"ctrl+n": (5, "Untitled - Notepad", True), "alpha": (5, "*alpha - Notepad", True),
                 "ctrl+s": (6, "Save as", True), "a.txt\n": (5, "a.txt - Notepad", True)}
        result, did = self._steps(steps, world)
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(did), 5)
        for asks in ((7, "Confirm Save As", False), (6, "Save as", True)):   # replace it? / the save didn't go through
            result, did = self._steps(steps, dict(world, **{"a.txt\n": asks}))
            self.assertIn("look at it first", result["error"])
            self.assertEqual(len(did), 4)                                     # the next ctrl+n is never pressed

    def test_a_file_is_saved_into_a_new_folder_in_one_keyboard_call(self):
        """In a Save window the steps stopped after the new folder's name, so making it, opening it and naming the
        file were five clicks, in every app."""
        steps = [{"keys": "ctrl+s"}, {"text": "C:\\Docs", "enter": True}, {"keys": "ctrl+shift+n"}, {"text": "inbox", "enter": True},
                 {"keys": "enter"}, {"keys": "alt+n"}, {"text": "shapes.png", "enter": True}, {"keys": "ctrl+n"}]
        world = {"ctrl+s": (6, "Save as", True, 50004), "ctrl+shift+n": (6, "Save as", "New folder", 50004),
                 "inbox\n": (6, "Save as", False, 50007), "enter": (6, "Save as", False, 50008),
                 "alt+n": (6, "Save as", True, 50004), "shapes.png\n": (5, "shapes - Paint", False, 50033)}
        with patch.object(live_mode.os.path, "isdir", side_effect=lambda path: path == "C:\\Docs"):
            result, did = self._steps(steps, world, "Untitled - Paint")
            self.assertTrue(result["ok"], result)
            self.assertEqual(len(did), 8)
            for key, after, count in (("shapes.png\n", (6, "Save as", True, 50004), 7),      # the save didn't go through
                                      ("inbox\n", (7, "Confirm Folder Replace", False, 50000), 4),  # a folder with that name
                                      ("C:\\Docs\n", (8, "Save as", False, 50000), 2)):        # "Path does not exist"
                result, did = self._steps(steps, dict(world, **{key: after}), "Untitled - Paint")
                self.assertIn("look at it first", result["error"], key)
                self.assertEqual(len(did), count, key)
            # The file's name typed right after opening the folder: no box has the cursor, and it's typed all the same...
            short = steps[:5] + steps[6:]
            result, did = self._steps(short, dict(world, enter=(6, "Save as", False, 50008)), "Untitled - Paint")
            self.assertTrue(result["ok"], result)
            # ...but not after only naming the folder: the file would land next to it, not in it.
            result, did = self._steps(steps[:4] + steps[6:], world, "Untitled - Paint")
            self.assertIn("not open yet. Press enter", result["error"])
            self.assertEqual(len(did), 4)
        result, did = self._steps(steps, world, "Untitled - Paint")                            # no such folder
        self.assertEqual((result["ok"], len(did)), (False, 2))

    def test_in_a_save_window_a_name_with_no_cursor_goes_in_the_file_name_box(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 5
        items = [{"kind": "textbox", "name": "Search Box", "x": 800, "y": 100}, {"kind": "textbox", "name": "Dateiname:", "x": 500, "y": 700}]

        def place(_hwnd, pointer):
            pointer._obj.left, pointer._obj.top, pointer._obj.right, pointer._obj.bottom = 100, 690, 900, 710
            return True
        with patch.object(live_mode.file_dialog, "save_name_box", return_value=77) as box, \
             patch.object(live_mode.file_dialog, "user32") as user32, \
             patch.object(agent, "visible_controls", return_value=items), \
             patch.object(live_mode.desktop_apps, "screen_point", side_effect=lambda h, x, y: (x, y)):
            user32.GetWindowRect.side_effect = place
            self.assertEqual(task.file_name_spot(), (500, 700))
            box.return_value = None
            self.assertIsNone(task.file_name_spot())
        for title, has_cursor, want in (("Save as", False, (500, 700)), ("Save as", True, None), ("Notes - Notepad", False, None)):
            with patch.object(task, "into_dialog"), patch.object(task, "keys_go_to"), patch.object(task, "clear_notice", return_value=""), \
                 patch.object(task, "where", return_value=title), patch.object(task, "title", return_value=title), \
                 patch.object(task, "file_name_spot", return_value=(500, 700)), patch.object(task, "foreign_text", return_value=False), \
                 patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=has_cursor), \
                 patch.object(live_mode.ui_tree, "focused_box", return_value=None), patch.object(live_mode, "usable", return_value=True), \
                 patch.object(live_mode, "program_of", return_value="mspaint.exe"), patch.object(live_mode, "point_at"), \
                 patch.object(live_mode, "point_at_focus"), \
                 patch.object(agent, "type_in_window", return_value={"ok": True}) as typed:
                task.act("type_text", {"text": f"{title}{has_cursor}.png"})
            self.assertEqual(typed.call_args.kwargs["at"], want, title)

    def test_the_file_name_box_is_found_in_save_and_open_windows(self):
        files = live_mode.file_dialog
        # child: (id, class, parent's class). The address bar of a Save window has the same id as its File name box.
        save = {1: (1001, "ToolbarWindow32", "Breadcrumb Parent"), 2: (1001, "Edit", "ComboBox"), 3: (1, "Button", "#32770")}
        for children, want in ((save, 2), ({1: save[1], 3: save[3]}, None), ({1: save[1], 4: (1148, "Edit", "#32770")}, 4)):
            names = {**{k: v[1] for k, v in children.items()}, **{100 + k: v[2] for k, v in children.items()}}
            with patch.object(files, "windows", return_value=list(children)), patch.object(files, "user32") as user32, \
                 patch.object(files, "class_name", side_effect=names.get):
                user32.GetDlgCtrlID.side_effect = lambda child: children[child][0]
                user32.GetAncestor.side_effect = lambda child, _: 100 + child
                self.assertEqual(files.save_name_box(9), want)

    def _shortcut(self, name, title="Untitled - Paint", program="mspaint.exe", kind="button", beside=(), focus=50033, browser=False, web=None,
                  works=True, task=None):
        """What a click on the named thing does: the keys pressed instead, or "clicked"; and what Gemini hears."""
        task = task or live_mode.Task("p", lambda *a, **k: None)
        task.hwnd, pressed = 5, []
        item = {"kind": kind, "name": name, "x": 100, "y": 100}
        task.marks, task.marks_for = [{1: item, **{n: {"kind": "button", "name": b, "x": 200, "y": 100} for n, b in enumerate(beside, 2)}}], 5
        with patch.object(task, "title", return_value=title), patch.object(live_mode, "program_of", return_value=program), \
             patch.object(live_mode, "is_browser", return_value=browser), patch.object(live_mode.ui_tree, "web_part", return_value=web), \
             patch.object(live_mode.ui_tree, "focus_info", return_value={"kind": focus, "rect": (0, 0, 9, 9)}), \
             patch.object(task, "moved_away", return_value=""), patch.object(task, "off_limits", return_value=""), \
             patch.object(task, "address_bar", return_value=None), \
             patch.object(task, "keys", side_effect=lambda where, keys, box: pressed.append(keys) or {"ok": works}), \
             patch.object(agent, "click_in_window", side_effect=lambda *a, **k: pressed.append("clicked") or {"ok": True}):
            result = task.click(title, {"mark": 1, "name": name})
        return pressed, result, task

    def test_a_click_on_something_with_a_shortcut_goes_on_the_keyboard(self):
        """Told only in words that shortcuts come first, a long task clicked Save and New folder, one call for each step."""
        pressed, told, task = self._shortcut("Save")
        self.assertEqual(pressed, ["ctrl+s"])
        self.assertIn("one keyboard call", told["faster"])
        pressed, _, task = self._shortcut("Save", task=task)                      # nothing came of it: the button itself
        self.assertEqual(pressed, ["clicked"])
        self.assertEqual(self._shortcut("Save", task=task)[0], ["ctrl+s"])
        self.assertEqual(self._shortcut("Save (Ctrl+S)")[0], ["ctrl+s"])
        pressed, told, _ = self._shortcut("New folder", "Save as")
        self.assertEqual(pressed, ["ctrl+shift+n"])
        self.assertIn("keys enter (opens it)", told["faster"])
        pressed, told, _ = self._shortcut("New folder", "Documents - File Explorer", "explorer.exe")
        self.assertEqual(pressed, ["ctrl+shift+n"])
        self.assertNotIn("opens it", told["faster"])
        for name, keys in (("Cut", "ctrl+x"), ("Copy", "ctrl+c"), ("Paste", "ctrl+v"), ("Rename", "f2")):
            self.assertEqual(self._shortcut(name, "Documents - File Explorer", "explorer.exe", focus=50007)[0], [keys])
            self.assertEqual(self._shortcut(name, "Documents - File Explorer", "explorer.exe", focus=50004)[0], ["clicked"])  # a box has it
            self.assertEqual(self._shortcut(name)[0], ["clicked"])                # another app: its button may mean more

    def test_a_button_whose_shortcut_does_something_else_is_clicked(self):
        for where in ({"title": "Save as"}, {"beside": ("Don't save", "Cancel")}, {"browser": True}, {"web": 9}, {"kind": "link"},
                      {"kind": "listitem"}, {"title": "Documents - File Explorer", "program": "explorer.exe"}):
            self.assertEqual(self._shortcut("Save", **where)[0], ["clicked"], where)
        self.assertEqual(self._shortcut("New folder")[0], ["clicked"])            # an app's own New folder
        for name in ("Save as", "Saved games", "OK", "Send"):
            self.assertEqual(self._shortcut(name)[0], ["clicked"], name)
        self.assertEqual(self._shortcut("Save", works=False)[0], ["ctrl+s", "clicked"])  # the keys were refused

    def test_enter_after_text_on_a_drawing_is_left_out(self):
        """In Paint it added an empty line, which pushed the text out of its box: the picture was saved without it."""
        for canvas, place, settings, want in (((100, 100, 900, 900), (300, 300, 400, 330), False, False),  # on the drawing
                                              ((100, 100, 900, 900), (20, 20, 60, 40), False, True),       # the font size box
                                              ((100, 100, 900, 900), (300, 300, 400, 330), True, True),    # a settings box over it
                                              (None, (300, 300, 400, 330), False, True)):                  # no drawing here
            task = live_mode.Task("p", lambda *a, **k: None)
            task.hwnd, task.canvas = 5, canvas
            with patch.object(task, "title", return_value="Untitled - Paint"), patch.object(live_mode, "point_at_focus"), \
                 patch.object(live_mode, "program_of", return_value="mspaint.exe"), patch.object(task, "settings_box", return_value=settings), \
                 patch.object(live_mode.ui_tree, "focus_info", return_value={"kind": 50030, "rect": place}), \
                 patch.object(live_mode.desktop_apps, "screen_point", side_effect=lambda h, x, y: (x, y)), \
                 patch.object(agent, "dialog_asks_loss", return_value=False), \
                 patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}) as press:
                result = task.keys("Untitled - Paint", "enter", {"kind": "textbox", "name": ""})
            self.assertTrue(result["ok"])
            self.assertEqual(press.called, want, (canvas, place, settings))

    def test_a_new_folders_name_is_never_taken_for_the_users_document(self):
        for title, program, want in (("Save as", "mspaint.exe", False), ("Documents - File Explorer", "explorer.exe", False),
                                     ("letter.txt - Notepad", "notepad.exe", True)):
            task = live_mode.Task("p", lambda *a, **k: None)
            task.hwnd = 5
            with patch.object(task, "title", return_value=title), patch.object(live_mode, "program_of", return_value=program), \
                 patch.object(live_mode, "usable", return_value=True), patch.object(live_mode.desktop_apps, "control_text", return_value="New folder"):
                self.assertEqual(task.foreign_text(), want, title)

    def test_enter_in_a_save_window_is_pressed_at_once(self):
        """Naming a new folder there went the long way round: a fixed 1.2 s after every Enter."""
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 5
        for title, at_once in (("Save as", True), ("Chat with Sam", False)):
            with patch.object(task, "title", return_value=title), patch.object(live_mode, "point_at_focus"), \
                 patch.object(live_mode, "program_of", return_value="someapp.exe"), patch.object(task, "settings_box", return_value=False), \
                 patch.object(agent, "dialog_asks_loss", return_value=False), \
                 patch.object(agent, "press_keys", return_value={"ok": True}) as asks, \
                 patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}) as pressed:
                task.keys(title, "enter", {"kind": "textbox", "name": "New folder"})
            self.assertEqual((pressed.called, asks.called), (at_once, not at_once), title)

    def test_a_paste_is_waited_for_only_until_it_is_there(self):
        apps = live_mode.desktop_apps
        for shows, before, least, most in ((["", "", "hello there"], "", 0, 0.3), ([""], "", 0.6, 1.0),   # landed / never did
                                           ([None], None, 0.6, 1.0),                                     # can't be read
                                           (["hello there"], "hello there", 0.6, 1.0)):                   # there already
            looks, slept = list(shows), []
            clock = [100.0]
            with patch.object(apps, "control_text", side_effect=lambda h: looks.pop(0) if len(looks) > 1 else looks[0]), \
                 patch.object(apps.time, "sleep", side_effect=lambda s: (slept.append(s), clock.__setitem__(0, clock[0] + s))), \
                 patch.object(apps.time, "time", side_effect=lambda: clock[0]):
                apps.wait_for_paste(5, "hello  there", before)
            self.assertTrue(least - 0.001 <= sum(slept) <= most, (shows, sum(slept)))

    def test_a_web_pages_box_is_read_through_windows_instead_of_waiting(self):
        # Every text in a web page took 1.4 s: 0.6 s fixed, then select-all and copy to see it.
        apps = live_mode.desktop_apps
        for text, had, then, quick in (("Lagoon Stay", "", "Lagoon Stay", True), ("9876543210", "", "98765 43210", True),
                                       ("24/12/2026", "", "24-12-2026", True), ("Lagoon", "", "", False), ("Lagoon", None, None, False)):
            slept, pressed, values = [], [], [had, had, then]
            with patch.object(apps, "bring_to_front", return_value=True), patch.object(apps.keys, "title", return_value="Form - Google Chrome"), \
                 patch("ui_focus.focus_is_password", return_value=False), patch("ui_focus.focus_in_text_box", return_value=True), \
                 patch.object(apps.keys, "get_clipboard", return_value=""), patch.object(apps.keys, "set_clipboard"), \
                 patch.object(apps.user32, "GetForegroundWindow", return_value=5), patch.object(apps, "control_text", return_value=None), \
                 patch.object(apps.keys, "tap", side_effect=lambda *k: pressed.append(k)), \
                 patch.object(apps.keys, "focused_text", side_effect=lambda: pressed.append("copied") or "other"), \
                 patch.object(apps.ui_tree, "focused_value", side_effect=lambda: values.pop(0) if len(values) > 1 else values[0]), \
                 patch.object(apps, "PASTE_WAIT", 0.1), patch.object(apps.time, "sleep", side_effect=slept.append):
                result = apps.type_into(5, text, replace=True)
            self.assertEqual((result["ok"], "copied" in pressed, not quick or sum(slept) < 0.4), (quick, not quick, True), text)

    def test_enter_waits_for_the_results_where_it_opens_the_first_one(self):
        search, where_to, name = {"kind": "textbox", "name": "Search"}, {"kind": "combobox", "name": "Where to?"}, {"kind": "textbox", "name": "Name"}
        for box, title, program, waits in ((search, "WhatsApp", "whatsapp.root.exe", True), (search, "(2) WhatsApp - Google Chrome", "chrome.exe", True),
                                           (search, "YouTube - Google Chrome", "chrome.exe", False), (where_to, "Trips - Google Chrome", "chrome.exe", True),
                                           ({"kind": "combobox", "name": "Search"}, "Google - Google Chrome", "chrome.exe", False),
                                           (name, "Form - Google Chrome", "chrome.exe", False), (None, "x", "chrome.exe", False)):
            self.assertEqual(live_mode.results_first(box, title, program), waits, (title, box))

    def test_text_is_never_typed_when_nothing_opened_or_a_step_failed(self):
        result, did = self._steps([{"keys": "ctrl+shift+n"}, {"text": "inbox", "enter": True}], {})
        self.assertIn("nothing opened", result["error"])
        self.assertEqual(did, ["ctrl+shift+n"])
        result, did = self._steps([{"keys": "f2"}, {"text": "x"}], {"f2": None})
        self.assertFalse(result["ok"])
        self.assertEqual(did, ["f2"])
        self.assertFalse(self._steps([], {})[0]["ok"])
        self.assertFalse(self._steps([{"keys": "down"}] * (live_mode.MAX_STEPS + 1), {})[0]["ok"])

    def test_keys_that_only_select_or_copy_never_wait(self):
        for combo in ("ctrl+a", "ctrl+c", "ctrl+v", "down", "shift+down", "backspace", "home"):
            self.assertFalse(live_mode.opens_something(combo), combo)
        for combo in ("ctrl+n", "ctrl+s", "ctrl+shift+n", "f2", "enter", "alt+up", "alt+left", "ctrl+f"):
            self.assertTrue(live_mode.opens_something(combo), combo)

    def test_a_blocked_key_is_blocked_in_a_keyboard_call_too(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 5
        with patch.object(task, "into_dialog"), patch.object(task, "where", return_value="Notepad"), \
             patch.object(task, "state", return_value=()), \
             patch.object(live_mode.desktop_apps, "press", side_effect=AssertionError("pressed")):
            result = task.act("keyboard", {"steps": [{"keys": "alt+f4"}]})
        self.assertIn("never closes", result["error"])

    def test_every_shortcut_gemini_is_told_about_can_be_pressed(self):
        told = live_mode.SYSTEM[live_mode.SYSTEM.index("has a keyboard shortcut"):live_mode.SYSTEM.index("any other shortcut you know")]
        combos = re.findall(r"\b(?:(?:ctrl|alt|shift)\+)+\w+|\bf\d+\b", told)
        self.assertGreaterEqual(len(combos), 24)
        for combo in combos:
            keys = live_mode.desktop_apps.parse_keys(combo)
            self.assertNotIn(tuple(keys[0]), live_mode.NEVER_KEYS, combo)
            self.assertEqual(live_mode.card_for(keys, None, "chrome.exe"), "", combo)

    def test_the_cursor_goes_to_the_button_a_shortcut_stands_for(self):
        items = [{"name": n, "x": 10 * i, "y": 5} for i, n in enumerate(
            ("New", "Cut", "Copy", "Paste", "Rename", "Back", 'Up to "Documents" (Alt + Up Arrow)', "Copy"), 1)]
        spot = lambda keys: live_mode.shortcut_spot(live_mode.desktop_apps.parse_keys(keys), items)
        for keys, name in (("ctrl+shift+n", "New"), ("ctrl+x", "Cut"), ("f2", "Rename"), ("alt+left", "Back"),
                           ("alt+up", 'Up to "Documents" (Alt + Up Arrow)'), ("ctrl+a, ctrl+c", "Copy")):
            self.assertEqual(spot(keys)[2], name)
        self.assertEqual(spot("ctrl+c")[0], 30)        # the first of two
        self.assertIsNone(spot("ctrl+b"))              # no such button on screen

    def test_the_cursor_always_goes_somewhere_for_a_key(self):
        def where(marks, focus, marks_for=5):
            at, task = [], live_mode.Task("p", lambda kind, **d: at.append((d.get("x"), d.get("y"))) if kind == "pointer" else None)
            task.hwnd, task.marks, task.marks_for = 5, [marks], marks_for
            with patch.object(task, "title", return_value="inbox"), patch.object(live_mode, "program_of", return_value="explorer.exe"), \
                 patch.object(live_mode, "is_browser", return_value=False), \
                 patch.object(live_mode.ui_tree, "focus_info", return_value=focus), \
                 patch.object(live_mode.desktop_apps, "screen_point", side_effect=lambda h, x, y: (x, y)), \
                 patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}):
                task.keys("inbox", "ctrl+x", None)
            return [p for p in at if p[0] is not None]
        cut, box = {1: {"name": "Cut", "x": 70, "y": 8, "kind": "button"}}, {"rect": (100, 100, 200, 120), "kind": 50004}
        self.assertEqual(where(cut, box), [(70, 8)])                    # its button
        self.assertEqual(where({}, box), [(150, 110)])                  # no button: where the keys go
        self.assertEqual(where(cut, box, marks_for=9), [(150, 110)])    # the list is of another window
        self.assertEqual(where({}, None), [(500, 500)])                 # nothing has the focus: the window

    def test_deleting_by_key_always_asks_first(self):
        ask = lambda keys, program, typing: self._with_focus(typing, lambda: live_mode.card_for(
            live_mode.desktop_apps.parse_keys(keys), None, program))
        for typing in (False, None):
            for keys, program in (("del", "explorer.exe"), ("up, delete", "explorer.exe"), ("ctrl+d", "explorer.exe"),
                                  ("delete", "olk.exe"), ("del", "photos.exe")):
                self.assertTrue(ask(keys, program, typing), (keys, program, typing))
        for keys in ("shift+del", "shift+delete"):                          # for good: asks wherever the cursor is
            self.assertIn("for good", ask(keys, "explorer.exe", True))
        self.assertEqual(ask("delete", "notepad.exe", True), "")             # a letter in a text
        self.assertEqual(ask("ctrl+d", "chrome.exe", False), "")             # a bookmark

    def _with_focus(self, typing, do):
        with patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=typing):
            return do()

    def test_a_second_file_is_added_to_the_selection(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 5
        task.marks = [{3: {"kind": "listitem", "name": "c", "x": 10, "y": 10}}]
        for added in ("c", None):
            with patch.object(task, "moved_away", return_value=""), patch.object(task, "off_limits", return_value=""), \
                 patch.object(live_mode, "point_at"), patch.object(live_mode.desktop_apps, "screen_point", return_value=(1, 2)), \
                 patch.object(live_mode.ui_tree, "select_also", return_value=added) as also, \
                 patch.object(agent, "click_in_window", side_effect=AssertionError("a plain click drops the first file")):
                self.assertEqual(task.click("inbox", {"mark": 3, "name": "c", "also": True})["ok"], bool(added))
            also.assert_called_once_with(1, 2)

    def test_the_first_file_is_said_to_be_dropped_when_a_second_is_clicked_plainly(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 5
        task.marks = [{3: {"kind": "listitem", "name": "c", "x": 10, "y": 10}, 1: {"kind": "listitem", "name": "a", "x": 9, "y": 9}}]

        def click(mark, name, straight_after):
            task.picked_last = straight_after
            with patch.object(task, "moved_away", return_value=""), patch.object(task, "off_limits", return_value=""), \
                 patch.object(task, "title", return_value="inbox"), patch.object(agent, "click_in_window", return_value={"ok": True}):
                return live_mode.tell(task.click("inbox", {"mark": mark, "name": name}), None).get("check")

        self.assertIsNone(click(1, "a", False))
        self.assertEqual(click(3, "c", True), live_mode.ONLY_THIS_ONE)
        self.assertIsNone(click(1, "a", False))  # after a copy in between, it's just the next file

    def test_after_a_save_window_closes_the_document_is_worked_in_again(self):
        # 8.8 s and a "window has closed" went by on keys meant for a Save window that had saved and gone.
        alive = {5, 6}
        with patch.object(live_mode.desktop_apps, "user32") as user32, patch.object(live_mode, "front_window", return_value=5), \
             patch.object(live_mode, "usable", side_effect=lambda h: h in alive):
            user32.IsWindow.side_effect = lambda h: h in alive
            task = live_mode.Task("p", lambda *a, **k: None)
            task.hwnd = 6                              # Save as, over the document
            self.assertFalse(task.back_from_closed())  # still open
            alive.discard(6)
            with patch.object(live_mode, "front_window", return_value=9):  # the user is somewhere else: never grabbed
                self.assertFalse(task.back_from_closed())
            self.assertTrue(task.back_from_closed())
            self.assertEqual(task.hwnd, 5)

    def _drag(self, args, under=(), approve=True, blocked="", looks=(0, 9), task=None):
        task, did, asked = task or live_mode.Task("draw", lambda *a, **k: None), [], []
        task.hwnd, looks = 5, [bytes([n]) * live_mode.LOOK_WIDTH * 100 for n in looks]
        task.marks = [{1: {"kind": "thumb", "name": "Volume", "x": 100, "y": 200}, 2: {"kind": "listitem", "name": "Recycle Bin", "x": 10, "y": 900}}]
        with patch.object(task, "moved_away", return_value=""), patch.object(task, "off_limits", return_value=blocked), \
             patch.object(live_mode, "point_at"), patch.object(task, "drag_look", side_effect=lambda ends: looks.pop(0) if len(looks) > 1 else looks[0]), \
             patch.object(live_mode.desktop_apps, "screen_point", return_value=(1, 2)), \
             patch.object(live_mode.ui_tree, "things_at", return_value=[("pane", n) for n in under]), \
             patch.object(agent, "ask_approval", side_effect=lambda *a, **k: asked.append(k.get("always_ask")) or approve), \
             patch.object(live_mode.desktop_apps, "drag", side_effect=lambda h, a, b: did.append((a, b)) or {"ok": True}):
            return task.drag("Paint", args), did, asked

    def test_a_drag_goes_from_one_spot_to_the_other(self):
        result, did, asked = self._drag({"name": "draw a rectangle", "x": 100, "y": 100, "to_x": 400, "to_y": 300})
        self.assertEqual((did, asked, result["ok"]), ([((100, 100), (400, 300))], [], True))
        result, did, asked = self._drag({"name": "turn it up", "mark": 1, "to_x": 500, "to_y": 200})
        self.assertEqual(did, [((100, 200), (500, 200))])  # a listed thing: its exact place, not a guess

    def test_a_drag_with_an_end_missing_or_not_allowed_never_starts(self):
        for args in ({"name": "a", "x": 1, "y": 1, "to_x": 5}, {"name": "a", "x": 5, "y": 5, "to_x": 5, "to_y": 5},
                     {"name": "a", "mark": 77, "to_x": 5, "to_y": 5}, {"name": "a", "x": 2000, "y": 5, "to_x": 5, "to_y": 5}):
            result, did, _ = self._drag(args)
            self.assertFalse(result["ok"] or did, args)
        result, did, _ = self._drag({"name": "a", "x": 1, "y": 1, "to_x": 5, "to_y": 5}, blocked="the user's own tab: not clicked")
        self.assertFalse(result["ok"] or did)

    def _drags(self, args, fails_at=0, fronts=()):
        """A drag with more in "then": (what comes back, every drag that was made, as (from, to, on the way)). fails_at: that one changes nothing on the screen."""
        task, did, fronts = live_mode.Task("draw the plan", lambda *a, **k: None), [], list(fronts)
        task.hwnd = task.marks_for = 5
        looks = lambda ends: len(did) if len(did) != fails_at else -1  # noqa: E731
        with patch.object(task, "off_limits", return_value=None), patch.object(live_mode, "point_at"), patch.object(live_mode, "DRAG_LATE", 0), \
             patch.object(task, "drag_look", side_effect=lambda ends: looks(ends) if len(did) != fails_at else b"same"), \
             patch.object(live_mode, "front_window", side_effect=lambda: fronts.pop(0) if fronts else 5), \
             patch.object(live_mode.desktop_apps, "screen_point", return_value=(1, 2)), patch.object(live_mode.ui_tree, "things_at", return_value=[]), \
             patch.object(live_mode.desktop_apps, "drag", side_effect=lambda h, a, b, way=(): did.append((a, b, *way)) or {"ok": True}):
            return task.drags("Plan", args), did

    def test_several_drags_go_in_one_call(self):
        line = lambda *at: dict(zip(("x", "y", "to_x", "to_y"), at))  # noqa: E731
        walls = dict(line(100, 100, 400, 100), name="wall", then=[line(400, 100, 400, 300), line(400, 300, 100, 300)])
        result, did = self._drags(walls)
        self.assertTrue(result["ok"])
        self.assertEqual(did, [((100, 100), (400, 100)), ((400, 100), (400, 300)), ((400, 300), (100, 300))])
        self.assertIn("All 3", live_mode.tell(result, None)["note"])
        self.assertEqual(len(self._drags(line(1, 1, 5, 5))[1]), 1)                      # one alone: as ever
        self.assertEqual(self._drags(dict(walls, then=[line(1, n, 5, 9) for n in range(live_mode.MAX_STEPS)]))[1], [])  # too many: none is made

    def test_several_drags_stop_where_one_doesnt_work(self):
        line = lambda *at: dict(zip(("x", "y", "to_x", "to_y"), at))  # noqa: E731
        given = dict(line(10, 10, 40, 40), name="a", then=[dict(line(1, 5, 5, 0), to_x=None), line(7, 7, 9, 9)])
        result, did = self._drags(given)                                                 # the second has no end
        self.assertEqual((result["ok"], len(did)), (False, 1))
        self.assertIn("Number 2 of 3", result["error"])
        self.assertIn("don't do it again", result["error"])
        result, did = self._drags(dict(given, then=[line(7, 7, 9, 9)]), fronts=[5, 8])     # a window came in front after the first
        self.assertEqual((result["ok"], len(did)), (False, 1))

    def test_a_drag_can_go_round_a_corner(self):
        spots = lambda *at: [{"x": x, "y": y} for x, y in at]  # noqa: E731
        loop = {"name": "round it", "x": 100, "y": 100, "to_x": 100, "to_y": 100, "through": spots((300, 100), (300, 300), (100, 300))}
        self.assertEqual(self._drags(loop)[1], [((100, 100), (100, 100), (300, 100), (300, 300), (100, 300))])  # it may end where it began
        self.assertFalse(self._drags(dict(loop, through=[]))[1])
        for wrong in ([{"x": 5}], [7], spots(*[(n, n) for n in range(live_mode.MAX_WAY + 1)])):
            result, did = self._drags(dict(loop, through=wrong))
            self.assertEqual((result["ok"], did), (False, []), wrong[:2])
        task = live_mode.Task("draw", lambda *a, **k: None)
        with patch.object(task, "off_limits", side_effect=lambda x, y: "the user's own tab: not clicked" if x == 300 else None):
            self.assertIn("not dragged", task.way(spots((100, 1), (300, 1))))             # every spot on the way is checked

    def test_dropping_something_in_the_bin_asks_first(self):
        spot = {"x": 1, "y": 1, "to_x": 5, "to_y": 5}
        for args, under in ((dict(spot, name="move a.txt"), ["Recycle Bin"]), (dict(spot, name="drag it to the trash"), []),
                            ({"name": "move a.txt", "x": 1, "y": 1, "to_mark": 2}, [])):
            result, did, asked = self._drag(args, under, approve=False)
            self.assertEqual((did, asked, result["ok"]), ([], [True], False))
            self.assertEqual(len(self._drag(args, under)[1]), 1)  # approved: done
        self.assertEqual(self._drag(dict(spot, name="move a.txt"), ["archive"])[2], [])

    def test_a_drag_that_changed_nothing_is_said(self):
        spot = {"name": "draw", "x": 1, "y": 1, "to_x": 5, "to_y": 5}
        result = live_mode.tell(self._drag(spot, looks=(7, 7))[0], None)
        self.assertFalse(result["ok"])  # a failed step: "I've drawn the ellipse" was said over an empty canvas
        self.assertIn("nothing was drawn or moved", result["error"])
        self.assertTrue(self._drag(spot)[0]["ok"])
        self.assertTrue(self._drag(spot, looks=(7, 7, 9))[0]["ok"])  # it showed a moment later

    def test_a_drag_that_moved_nothing_in_a_drawn_window_isnt_about_a_tool(self):
        """Real: a tip had come up over a panel of faders, and three drags in a row were told to pick the right tool first."""
        with patch.object(live_mode.Task, "lists_nothing", return_value=True):
            result = live_mode.tell(self._drag({"name": "Fader", "x": 1, "y": 1, "to_x": 5, "to_y": 5}, looks=(7, 7))[0], None)
        self.assertFalse(result["ok"])
        self.assertIn("closed first", result["error"])
        self.assertNotIn("tool", result["error"])

    def test_a_drag_that_drew_nothing_names_the_last_pick_and_isnt_repeated_unchanged(self):
        task = live_mode.Task("draw", lambda *a, **k: None)
        task.tell_story("click_several", {"clicks": [{"name": "Indigo"}, {"name": "Oval"}, {"name": "Fill"}]}, True)
        spot = {"name": "ellipse", "x": 1, "y": 1, "to_x": 5, "to_y": 5}
        result, did, _ = self._drag(spot, looks=(7, 7), task=task)
        self.assertIn("'Indigo', 'Oval', 'Fill'", result["error"])
        result, did, _ = self._drag(spot, looks=(7, 7), task=task)
        self.assertEqual(did, [])                                        # the same again: refused at once
        self.assertIn("same drag that drew nothing", result["error"])
        task.tell_story("click", {"name": "Oval"}, True)
        self.assertEqual(len(self._drag(spot, task=task)[1]), 1)         # a new pick: it goes

    def test_only_the_dragged_part_of_the_screen_counts_as_a_change(self):
        width, blank = live_mode.LOOK_WIDTH, bytearray(live_mode.LOOK_WIDTH * 100)
        status_bar, line = bytearray(blank), bytearray(blank)
        status_bar[99 * width + 2] = 200
        line[30 * width + width // 4] = 200
        part = lambda sample: live_mode.part_of(bytes(sample), (400, 400), (200, 200))  # noqa: E731
        self.assertEqual(part(blank), part(status_bar))
        self.assertNotEqual(part(blank), part(line))

    def test_an_on_off_button_isnt_pressed_by_name_either(self):
        def at(miss):
            def press(*_):
                agent.ui_tree.LAST.miss = miss
            with patch.object(desktop_apps, "screen_point", return_value=(1, 1)), patch.object(desktop_apps, "user32") as user32, \
                 patch.object(agent.ui_tree, "press_at", side_effect=press), \
                 patch.object(agent.ui_tree, "press_named", return_value="Fill") as named:
                user32.GetAncestor.return_value = 5
                return agent.press_in(5, 1, 1, name="Fill"), named.called
        self.assertEqual(at(agent.ui_tree.ON_OFF), (None, False))  # the caller clicks it with the mouse
        self.assertEqual(at("nothing pressable at the spot"), ("Fill", True))

    def test_the_canvas_is_listed_by_its_place_in_the_window(self):
        # Paint's 400 x 300 canvas in a 2048 x 1280 window: Gemini took the picture's pixels for places.
        canvas = {"kind": "canvas", "name": "Using Text tool on Canvas", "rect": (1078, 749, 1478, 1049)}
        area = live_mode.drawing_area([canvas], (255, 159, 2048, 1280))
        self.assertEqual(area, (408, 471, 591, 685))  # a little inside, clear of its resize handles
        self.assertIsNone(live_mode.drawing_area([], (0, 0, 10, 10)))
        self.assertIsNone(live_mode.drawing_area([canvas, dict(canvas, rect=(0, 0, 5, 5))], (0, 0, 2000, 2000)))
        self.assertTrue(agent.ui_tree.CANVAS.search("Drawing canvas"))
        self.assertFalse(agent.ui_tree.CANVAS.search("Canvas size"))

    def test_a_drag_beside_the_canvas_is_refused(self):
        task = live_mode.Task("draw", lambda *a, **k: None)
        task.hwnd = task.marks_for = 5
        task.canvas = (402, 461, 597, 695)
        def beside(x, y, thing):
            with patch.object(desktop_apps, "screen_point", return_value=(1, 1)), \
                 patch.object(agent.ui_tree, "things_at", return_value=[thing]):
                return task.beside_canvas(x, y)
        self.assertTrue(beside(250, 210, ("pane", "")))
        self.assertFalse(beside(450, 500, ("group", "Canvas")))
        self.assertFalse(beside(400, 460, ("pane", "")))         # its corner handle
        self.assertFalse(beside(900, 975, ("slider", "Zoom")))   # a slider of the app's
        task.canvas = None
        self.assertFalse(beside(250, 210, ("pane", "")))         # an app that doesn't say where its canvas is

    def test_a_drag_on_the_canvas_edge_starts_just_inside(self):
        # Right on the corner is Paint's resize handle: the canvas shrank from 300 to 2 px high.
        task = live_mode.Task("draw", lambda *a, **k: None)
        task.hwnd = task.marks_for = 5
        task.canvas = (408, 471, 591, 685)
        self.assertEqual(task.off_the_edge(402, 461), (408, 471))
        self.assertEqual(task.off_the_edge(597, 695), (591, 685))
        self.assertEqual(task.off_the_edge(500, 500), (500, 500))
        self.assertEqual(task.off_the_edge(900, 975), (900, 975))  # the zoom slider
        self.assertTrue(live_mode.RESIZES.search("resize the canvas"))
        self.assertFalse(live_mode.RESIZES.search("draw a red rectangle in the top-left corner"))

    def test_enter_in_a_box_of_settings_needs_no_card(self):
        item = lambda kind, name, x, y: {"kind": kind, "name": name, "x": x, "y": y}  # noqa: E731
        def settings(box="Horizontal", buttons=("OK", "Cancel"), now=("OK",), browser=False):
            task = live_mode.Task("resize", lambda *a, **k: None)
            task.hwnd = task.marks_for = 5
            things = [item("textbox", box, 450, 400)] + [item("button", b, 450 + 60 * n, 700) for n, b in enumerate(buttons)]
            task.marks = [dict(enumerate(things, 1))]
            with patch.object(live_mode, "is_browser", return_value=browser), patch.object(agent.ui_tree, "web_part", return_value=None), \
                 patch.object(desktop_apps, "screen_point", return_value=(1, 1)), \
                 patch.object(agent.ui_tree, "names_at", return_value=list(now)):
                return task.settings_box({"kind": "textbox", "name": box})
        self.assertTrue(settings())
        self.assertFalse(settings(browser=True))
        self.assertFalse(settings(box="Message"))
        self.assertFalse(settings(box="Amount to pay"))
        self.assertFalse(settings(buttons=("OK",)))
        self.assertFalse(settings(buttons=("OK", "Cancel", "Send")))
        self.assertFalse(settings(now=("Chat",)))                # the box has closed since it was listed

    def test_a_selected_file_comes_with_its_details(self):
        with patch.object(live_mode.picked_file, "_read", return_value=('"a.png"; Dimensions: 400 x 300', "C:\\x")):
            self.assertIn("400 x 300", live_mode.picked_file.selected(5, "x"))
        with patch.object(live_mode.picked_file, "_read", side_effect=OSError("closing")):
            self.assertEqual(live_mode.picked_file.selected(5, "x"), "")
        with patch.object(live_mode.picked_file, "_read", side_effect=lambda *a: time.sleep(1) or ("late", "")), \
             patch.object(live_mode.picked_file, "WAIT", 0.02):
            self.assertEqual(live_mode.picked_file.selected(5, "x"), "")  # a slow drive isn't waited for

    def test_a_stray_number_never_moves_the_drag(self):
        spot = {"name": "draw the red rectangle", "x": 485, "y": 480, "to_x": 515, "to_y": 550}
        for number in (2, 77):  # the Recycle Bin, far from the spot; a number that isn't listed
            result, did, _ = self._drag(dict(spot, mark=number))
            self.assertEqual(did, [((485, 480), (515, 550))], number)
        _, did, _ = self._drag(dict(spot, name="turn the volume up", mark=1))
        self.assertEqual(did[0][0], (100, 200))  # the number of the thing it's about still wins
        _, did, _ = self._drag(dict(spot, x=101, y=199, mark=1))
        self.assertEqual(did[0][0], (100, 200))  # and one at the spot

    def test_enter_waits_until_every_setting_can_be_typed(self):
        # Paint's Resize: width, Enter, opened again, height: the canvas was 125 x 300.
        item = lambda kind, name, y: {"kind": kind, "name": name, "x": 450, "y": y}  # noqa: E731
        task = live_mode.Task("resize", lambda *a, **k: None)
        task.hwnd = task.marks_for = 5
        task.marks = [dict(enumerate([item("textbox", "Horizontal", 400), item("textbox", "Vertical", 450),
                                      item("button", "OK", 700), item("textbox", "Zoom", 950)], 1))]
        with patch.object(task, "settings_box", return_value=True):
            self.assertEqual(task.more_settings({"name": "Horizontal"}), ["Vertical"])
            self.assertEqual(task.more_settings({"name": "Vertical"}), [])      # the second time Enter is pressed
            task.marks = [{1: item("textbox", "Name", 400), 2: item("button", "OK", 700)}]
            self.assertEqual(task.more_settings({"name": "Name"}), [])          # only one box: Enter straight away
        with patch.object(task, "settings_box", return_value=False):
            self.assertEqual(task.more_settings({"name": "Search"}), [])

    def _several(self, clicks, results=None, titles=None, risky=()):
        task, did = live_mode.Task("select them", lambda *a, **k: None), []
        task.hwnd = task.marks_for = 5
        task.marks = [{n: {"kind": "button", "name": f"available seat, row G, column {n}", "x": 100 * n, "y": 200} for n in (5, 6, 7, 8)}]
        titles = iter(titles or ["Tickets"] * 99)
        def click(where, args):
            did.append((args["name"], agent.TASK.series))
            return (results or {}).get(len(did), {"ok": True})
        with patch.object(task, "click", side_effect=click), patch.object(live_mode, "front_window", return_value=5), \
             patch.object(task, "title", side_effect=lambda: next(titles)), \
             patch.object(agent, "risky_click", side_effect=lambda n, k="": n in risky):
            return task.click_several("Tickets", clicks), did

    def test_spots_of_a_picture_are_clicked_in_one_call(self):
        def several(clicks, told=(), canvas=(100, 300, 900, 900)):
            task, did, told = live_mode.Task("play it", lambda *a, **k: None), [], list(told)
            task.hwnd = task.marks_for = 5
            task.marks, task.canvas = [{1: {"kind": "button", "name": "New game", "x": 50, "y": 50}}], canvas
            with patch.object(task, "click", side_effect=lambda where, args: did.append(args) or {"ok": True}), patch.object(live_mode, "front_window", return_value=5), \
                 patch.object(task, "title", return_value="Board"), patch.object(task, "area_look", return_value=b"a look"), \
                 patch.object(task, "whole_picture", side_effect=lambda look, area, result: live_mode.noting(result, told.pop(0)) if told else result):
                return task.click_several("Board", clicks), did
        spots = [{"name": "the third square", "x": 200, "y": 400}, {"name": "the ninth square", "x": 700, "y": 800}]
        result, did = several(spots)
        self.assertTrue(result["ok"])
        self.assertEqual([(d["x"], d["y"]) for d in did], [(200, 400), (700, 800)])
        self.assertEqual(several(spots, canvas=None)[1], [])                              # no picture there: by its number and name, as ever
        self.assertEqual(several([{"name": "a corner", "x": 20, "y": 20}])[1], [])        # beside the picture
        self.assertEqual(several([{"name": "Delete all", "x": 200, "y": 400}])[1], [])    # a final button isn't one of many, wherever it's drawn
        result, did = several(spots, told=[live_mode.WHOLE_PICTURE])                      # the first one changed the whole board: the second may be nowhere now
        self.assertEqual((result["ok"], len(did)), (False, 1))
        self.assertIn("an area filled", several(spots, told=["an area filled with red"])[0]["told"])

    def test_seats_are_clicked_in_one_call(self):
        seat = lambda n, mark=72: {"name": f"available seat, row G, column {n}", "mark": mark}  # noqa: E731
        result, did = self._several([seat(5), seat(6), seat(7), seat(8)])  # the name decides, not a stale number
        self.assertTrue(result["ok"])
        self.assertEqual([n[-1] for n, _ in did], ["5", "6", "7", "8"])
        self.assertEqual([more for _, more in did], [True, True, True, False])  # waits only after the last
        self.assertFalse(agent.TASK.series)
        result, did = self._several([seat(5), {"name": "Balcony box", "mark": 99}])
        self.assertFalse(result["ok"] or did)                                # one wrong name: nothing is clicked
        result, did = self._several([seat(5), seat(6)], risky=("available seat, row G, column 6",))
        self.assertFalse(result["ok"] or did)                                # a final button goes on its own
        self.assertFalse(self._several([])[0]["ok"])

    def test_a_series_of_clicks_stops_when_something_goes_wrong(self):
        seats = [{"name": f"available seat, row G, column {n}", "mark": n} for n in (5, 6, 7)]
        result, did = self._several(seats, results={2: {"ok": False, "error": "taken"}})
        self.assertEqual(len(did), 2)
        self.assertIn("column 5", result["error"])                           # what's done, so it isn't done again
        result, did = self._several(seats, titles=["Tickets", "Payment"])
        self.assertEqual(len(did), 1)                                        # the page changed: the rest isn't clicked

    def test_shortcuts_come_before_clicking(self):
        self.assertNotIn("if you can see it, click it", live_mode.SYSTEM)
        self.assertLess(live_mode.SYSTEM.index("has a keyboard shortcut"), live_mode.SYSTEM.index("without a shortcut is clicked"))

    def test_a_small_thing_that_changed_is_not_clicked_again(self):
        # A cinema seat turned green: too small for the window's look, so it was clicked again, which unselected it.
        before = (b"\x20" * 256, (("available seat 5", None, None, None),))
        green, named = (b"\xc0" * 256, before[1]), (before[0], (("selected seat 5", None, None, None),))
        ticked = (before[0], (("available seat 5", 1, None, None),))
        ring = (b"\xc0" * 40 + b"\x20" * 216, before[1])
        for after, changed in ((green, True), (named, True), (ticked, True), (ring, False), (before, False), ((b"", ()), False)):
            self.assertEqual(agent.spot_changed(before, after), changed)
        with patch.object(agent, "window_sample", return_value=b"same" * 100), patch.object(agent, "PRESS_CHECK", 0.05):
            with patch.object(agent, "spot_look", return_value=green):
                self.assertFalse(agent.press_did_nothing(5, b"same" * 100, before, 1, 1))
            with patch.object(agent, "spot_look", return_value=before):
                self.assertTrue(agent.press_did_nothing(5, b"same" * 100, before, 1, 1))  # a dead press is still found

    def test_a_change_of_colour_alone_counts(self):
        # Blue to green, as bright in green as before: taken for no change, and the button was clicked twice.
        blue, green = agent.Colours(b"\xb4" * 100 + b"\x82" * 100 + b"\x46" * 100), agent.Colours(b"\x57" * 100 + b"\x8b" * 100 + b"\x2e" * 100)
        self.assertTrue(agent.screen_moved(blue, green))
        self.assertFalse(agent.screen_moved(blue, agent.Colours(blue)))
        self.assertTrue(agent.spot_changed((blue, ()), (green, ())))

    def click_button(self, nothing_changes, target="Open", times=1, moving=False, how="press"):
        """click_in_window in an app that isn't a browser; gives the results and how each click was made."""
        agent.new_task("click it")
        agent.TASK.more_after, made, looks = True, [], itertools.cycle([b"a" * 100, b"z" * 100])

        def press(*a, **k):
            made.append("press")
            agent.ui_tree.LAST.press = how
            return target
        with patch.object(agent, "target_window", return_value=(5, None)), patch.object(desktop_apps.user32, "GetForegroundWindow", return_value=5), \
             patch.object(agent.desktop_keys, "title", return_value="Some app"), patch.object(agent.desktop_keys, "program", return_value="some.exe"), \
             patch.object(agent, "window_sample", side_effect=lambda *a: next(looks) if moving else b"a" * 100), \
             patch.object(agent, "spot_look", return_value=(b"", ())), patch.object(agent, "SCROLL_SETTLE", 0.01), \
             patch.object(agent, "press_did_nothing", **({"side_effect": nothing_changes} if isinstance(nothing_changes, list) else {"return_value": nothing_changes})), \
             patch.object(agent, "press_in", side_effect=press), \
             patch.object(desktop_apps, "click", side_effect=lambda *a: made.append("mouse") or {"ok": True}), \
             patch.object(agent, "ask_approval", return_value=True), patch.object(agent, "final_hold", return_value=(None, "")), \
             patch.object(agent, "confirms_loss", return_value=False), patch.object(agent, "show_buddy"), patch.object(agent.time, "sleep"):
            return [agent.click_in_window("app", 5, 5, target, False, lambda *a, **k: None, "click it") for _ in range(times)], made

    def test_a_press_that_did_nothing_is_told_in_every_app_and_never_clicked_twice_by_itself(self):
        results, made = self.click_button(True, times=2)
        self.assertEqual(made, ["press", "mouse"])  # the second only because Gemini asked again
        self.assertEqual([r["check"] for r in results], [agent.RETRY, agent.NO_CHANGE])
        results, made = self.click_button(False)
        self.assertEqual((made, results[0].get("check")), (["press"], None))

    def test_an_app_that_ignores_presses_is_learned_and_gets_the_mouse_first(self):
        import pathlib, tempfile
        with tempfile.TemporaryDirectory() as folder, patch.object(agent, "LOG", pathlib.Path(folder, "tasks.log")), \
             patch.object(agent, "_mouse_apps", None):
            made = self.click_button([True, False, False], times=3)[1]  # dead, then the mouse works
            self.assertEqual(made, ["press", "mouse", "mouse"])
            agent._mouse_apps = None  # urPal started again
            self.assertEqual(self.click_button(False)[1], ["mouse"])
            for exe in ("chrome.exe", "explorer.exe", ""):
                agent.learn_mouse_app(exe)
            self.assertEqual(agent.mouse_apps(), {"some.exe"})
        with patch.object(agent, "_mouse_apps", set()):
            self.assertEqual(self.click_button(False, times=2)[1], ["press", "press"])  # presses that work stay

    def test_a_row_selected_already_gets_a_real_click_except_a_file(self):
        # "Documents" in File Explorer's left pane stays selected in a folder inside it: going back was a dead click.
        ui = agent.ui_tree
        for kind, framework, selected, pressed in ((50024, "Win32", True, None), (50024, "Win32", False, "Documents"),
                                                   (50007, "Chrome", True, None), (50007, "DirectUI", True, "Documents")):
            with patch.object(ui, "_automation"), patch.object(ui, "_method", return_value=lambda *a: None), \
                 patch("ui_focus._kind", return_value=kind), patch.object(ui, "_framework", return_value=framework), \
                 patch.object(ui, "_selected", return_value=selected), patch.object(ui, "_run", return_value=True), \
                 patch.object(ui, "_name", return_value="Documents"), patch.object(ui, "_release"), \
                 patch.object(ui.ctypes, "c_void_p", return_value=True), patch.object(ui.ctypes, "byref"), patch.object(ui.ctypes, "POINTER"), \
                 patch.object(ui.LAST, "miss", ""):
                self.assertEqual(ui._press(5, 5), pressed, (kind, framework, selected))
                self.assertEqual(ui.LAST.miss == ui.ALREADY, pressed is None)

    def test_an_on_off_button_gets_the_press_for_its_kind(self):
        # WhatsApp's Calls and Chats: the default action did nothing and said it worked. Toggle is what they offer.
        ui = agent.ui_tree
        for offers, framework, used in (({"invoke", "toggle", "default"}, "Chrome", "invoke"), ({"toggle", "default"}, "Chrome", "toggle"),
                                        ({"default"}, "Chrome", "default"), ({"toggle", "default"}, "XAML", None)):
            did = []
            patterns = {ui.INVOKE_PATTERN: "invoke", ui.TOGGLE_PATTERN: "toggle", ui.LEGACY_PATTERN: "default"}

            def pattern(element, number, iid):
                return patterns[number] if patterns[number] in offers else None

            def method(thing, *a):
                return lambda *b: did.append(thing) if thing in patterns.values() else None
            with patch.object(ui, "_automation"), patch.object(ui, "_method", side_effect=method), patch.object(ui, "_pattern", side_effect=pattern), \
                 patch("ui_focus._kind", return_value=50000), patch.object(ui, "_framework", return_value=framework), \
                 patch.object(ui, "_enabled", return_value=True), patch.object(ui, "_name", return_value="Calls"), \
                 patch.object(ui, "_release"), patch.object(ui.ctypes, "c_void_p", return_value=True), \
                 patch.object(ui.ctypes, "byref"), patch.object(ui.ctypes, "POINTER"), patch.object(ui.LAST, "miss", ""):
                self.assertEqual(ui._press(5, 5), "Calls" if used else None)
            self.assertEqual(did, [used] if used else [])

    def test_one_of_a_row_in_a_newer_app_gets_a_real_click(self):
        # Paint's Select said it was the one in use, and the next drag still drew with the brush. In a page or an older app the press does it.
        ui = agent.ui_tree
        for framework, pressed in (("XAML", None), ("Chrome", "Select"), ("Win32", "Select")):
            with patch.object(ui, "_automation"), patch.object(ui, "_method", return_value=lambda *a: None), patch.object(ui, "_pattern", return_value=True), \
                 patch("ui_focus._kind", return_value=50013), patch.object(ui, "_framework", return_value=framework), \
                 patch.object(ui, "_enabled", return_value=True), patch.object(ui, "_name", return_value="Select"), \
                 patch.object(ui, "_release"), patch.object(ui.ctypes, "c_void_p", return_value=True), \
                 patch.object(ui.ctypes, "byref"), patch.object(ui.ctypes, "POINTER"), patch.object(ui.LAST, "miss", ""):
                self.assertEqual(ui._press(5, 5), pressed, framework)
                self.assertEqual(ui.LAST.miss == ui.ON_OFF, pressed is None)

    def test_words_that_describe_another_row_are_not_the_thing_itself(self):
        # File Explorer's Home: the grey "Documents" under a recent file only says where it is. Clicking it opened the file.
        row = lambda kind, name, top: {"kind": kind, "name": name, "value": "", "password": False, "enabled": True, "rect": (10, top, 90, top + 10)}
        listed = [row("treeitem", "Documents (pinned)", 0), row("listitem", "notes", 20), row("text", "notes", 20), row("text", "Documents", 22)]
        with patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 100, 100)), patch.object(agent.ui_tree, "controls", return_value=listed):
            items = agent.visible_controls(5)
        self.assertEqual([i.get("part_of") for i in items], [None, None, None, "notes"])
        self.assertEqual(agent.find_named(items, "Documents")[0]["kind"], "treeitem")
        self.assertEqual(agent.find_named(items[1:], "Documents")[0]["kind"], "text")  # nothing else has that name
        task = live_mode.Task("open it", lambda *a, **k: None)
        task.marks = [dict(enumerate(items, 1))]
        self.assertEqual(task.named_exactly("Documents")[0], 1)

    def test_a_mouse_click_hides_urpal_only_when_something_is_in_the_way(self):
        for clear, hidden in ((True, 0), (False, 1)):
            with patch.object(desktop_apps, "clear_at", return_value=clear), patch.object(desktop_apps, "jarvis_hidden") as hide, \
                 patch.object(desktop_apps, "_mouse", return_value={"ok": True}) as mouse:
                self.assertTrue(desktop_apps.click(5, 1, 1)["ok"])
            self.assertEqual((hide.call_count, mouse.call_count), (hidden, 1))

    def test_the_wait_after_a_click_ends_when_the_window_is_still(self):
        for looks, least, most in (([b"a" * 100], 0.09, 0.25), ([b"a" * 100, b"z" * 100], 0.38, 0.6), ([b""], 0.38, 0.6)):
            turn = iter(looks * 200)
            with patch.object(desktop_apps.user32, "GetForegroundWindow", return_value=5), \
                 patch.object(agent, "window_sample", side_effect=lambda *a: next(turn)):
                began = time.time()
                agent.settled(5, 0.4)
            self.assertTrue(least <= time.time() - began < most, looks)

    def test_a_final_button_is_never_pressed_again(self):
        results, made = self.click_button(True, target="Send")
        self.assertEqual((made, results[0]["check"]), (["press"], agent.NO_CHANGE_FINAL))

    def test_a_moving_window_and_a_row_say_what_is_known(self):
        self.assertEqual(self.click_button(False, moving=True)[0][0]["check"], agent.MOVING)
        results, made = self.click_button(True, how="select")  # selected already: nothing changes, and that's fine
        self.assertEqual((made, results[0]["check"]), (["press"], agent.ONLY_SELECTED))

    def test_one_wait_after_a_click_watches_for_a_page_and_a_download(self):
        task = live_mode.Task("click it", lambda *a, **k: None)
        bad = {"ok": False, "error": "downloaded"}
        with patch.object(live_mode, "CLICK_WATCH", 0.1), patch.object(live_mode, "LINK_WATCH", 0.4), patch.object(live_mode, "PAGE_DRAW", 0), \
             patch.object(agent, "wants_download", return_value=False), patch.object(task, "title", return_value="Page"):
            for kind, least, most in (("button", 0.1, 0.3), ("link", 0.4, 0.7)):
                task.clicked_kind, began = kind, time.time()
                with patch.object(agent, "unwanted_download", return_value=None):
                    self.assertIsNone(task.after_click(began, "Page"))
                self.assertTrue(least <= time.time() - began < most, kind)
            with patch.object(agent, "unwanted_download", side_effect=[None, bad]):
                self.assertEqual(task.after_click(time.time(), "Page"), bad)
            with patch.object(agent, "unwanted_download", return_value=None):
                began = time.time()
                task.after_click(began, "The page before")  # a new page: no need to wait longer
                self.assertLess(time.time() - began, 0.3)

    def test_every_seat_fits_in_the_list(self):
        seats = [{"kind": "button", "enabled": True, "name": f"available seat, row {row}, column {n}, price 345", "x": 100 + 30 * n, "y": 100 + 40 * r}
                 for r, row in enumerate("ABCDEFGHIJKLMNOP") for n in range(1, 26) if (row, n) != ("H", 9)]
        chosen = live_mode.pick_marks(seats)
        lines = live_mode.list_lines(chosen)
        self.assertEqual((len(chosen), len(lines)), (399, 16))
        self.assertIn('"available seat, row H, column #, price 345" with # = 1-8, 10-25', lines[7])
        self.assertEqual(live_mode.ranges([2, 3, 4, 10]), "2-4, 10")
        self.assertEqual(live_mode.ranges([9, 8, 7, 5]), "9-7, 5")
        plain = [(1, dict(seats[0], name="Home")), (2, dict(seats[1], name="Cart 2")), (3, dict(seats[2], name="Help"))]
        self.assertEqual(len(live_mode.list_lines(plain)), 3)          # ordinary things keep a line each
        self.assertIn("(has the cursor)", live_mode.list_lines(plain, 2)[1])

    def test_the_number_in_the_name_decides_which_seat(self):
        # Seat 11 asked for with seat 9's place in the list: seat 9 was clicked.
        task = live_mode.Task("select them", lambda *a, **k: None)
        task.hwnd = task.marks_for = 5
        seat = lambda n: {"kind": "button", "name": f"available seat, row A, column {n}, price 50", "x": 30 * n, "y": 100}  # noqa: E731
        task.marks = [{n + 1: seat(n) for n in range(1, 25)}]
        self.assertEqual(task.named_exactly("available seat, row A, column 11")[0], 12)
        self.assertEqual(task.named_exactly("row A, column 1")[0], 2)        # never column 10 to 19
        self.assertIsNone(task.named_exactly("available seat, row A"))       # several fit: not guessed
        self.assertTrue(live_mode.other_number("seat 11", "seat 9, price 50"))
        self.assertFalse(live_mode.other_number("seat 11", "seat 11, price 50"))
        self.assertFalse(live_mode.other_number("video 2", "How to cook rice"))  # no number to compare
        did = []
        with patch.object(task, "click", side_effect=lambda w, a: did.append(a["name"]) or {"ok": True}), \
             patch.object(live_mode, "front_window", return_value=5), patch.object(task, "title", return_value="Seats"), \
             patch.object(agent, "risky_click", return_value=False):
            self.assertTrue(task.click_several("Seats", [{"name": f"available seat, row A, column {n}", "mark": n - 1} for n in (11, 12)])["ok"])
            self.assertFalse(task.click_several("Seats", [{"name": "available seat, row A, column 77", "mark": 5}])["ok"])
        self.assertEqual(did, [seat(11)["name"], seat(12)["name"]])

    def test_a_word_is_not_a_website(self):
        task = live_mode.Task("draw", lambda *a, **k: None)
        with patch.object(agent, "open_in_browser", side_effect=AssertionError("opened")), \
             patch.object(task, "went_round", return_value=""):
            self.assertIn("isn't a website", task.act("open_url", {"url": "Blue"})["error"])

    def test_a_file_can_be_renamed_in_icon_view(self):
        task = live_mode.Task("rename it", lambda *a, **k: None)
        task.hwnd = 5
        with patch.object(live_mode, "usable", return_value=True), patch.object(desktop_apps, "control_text", return_value="drawing"):
            with patch.object(live_mode, "program_of", return_value="explorer.exe"):
                self.assertFalse(task.foreign_text())
            with patch.object(live_mode, "program_of", return_value="notepad.exe"):
                self.assertTrue(task.foreign_text())  # the user's own document is still protected

    def pieces(self, pattern, answer_at=(), tone=_isolate.VOICE, **kw):
        """Plays loud (#) and quiet (.) 100 ms pieces; gives what went to Gemini: < start, > end, # and . sound."""
        out, now, hush = [], [100.0], struct.pack("<h", 5) * 1600
        p = live_mode.mic.Pieces(lambda s: out.append("#" if s == tone else "."),
                                 lambda what: out.append("<" if what == "activityStart" else ">"), **kw)
        talking = []
        with patch.object(live_mode.mic.time, "time", side_effect=lambda: now[0]):
            for i, c in enumerate(pattern):
                if i in answer_at:
                    p.answered()
                p(tone if c == "#" else hush)
                talking.append(p.talking())
                now[0] += 0.1
        return "".join(out), talking, p

    def test_the_first_piece_of_a_sentence_goes_at_a_short_pause(self):
        sent, talking, p = self.pieces("....#####......")
        self.assertEqual(sent, "<....#####.....>")  # the moment before the first word is kept, and it ends after 0.5 s
        self.assertFalse(talking[-1])

    def test_words_said_while_gemini_decides_wait_and_then_go_as_one_piece(self):
        pattern = "....#####......####...####........"
        sent, talking, p = self.pieces(pattern, answer_at=(22,))
        self.assertEqual(sent.count("<"), 2)
        self.assertEqual(sent.count(">"), 2)  # the 0.3 s pause inside the rest doesn't cut it
        self.assertEqual(sent.count("#"), 13)  # nothing said is lost
        self.assertTrue(talking[18])  # waiting here, not with Gemini yet: the user counts as talking
        self.assertFalse(talking[-1])

    def test_the_end_of_the_turn_a_piece_cut_off_is_not_its_answer(self):
        # "Delete this ... no wait ... don't delete it": the old turn's end let the last words go too early; they were lost.
        with patch.object(live_mode.mic.time, "time", return_value=50.0):
            p = live_mode.mic.Pieces(lambda s: None, lambda what: None)
            p.count, p.deciding, p.ended = 2, 49.5, 49.5
            p.words_came()
            p.count = 3  # the next piece has gone, and Gemini hasn't written it down
            self.assertTrue(p.unheard())
            p.turn_ended()
            self.assertTrue(p.deciding)
            p.speaking = True
            p.words_came()  # the words of piece 2, late
            self.assertTrue(p.unheard())
            p.speaking = False
            p.words_came()
            p.turn_ended()
            self.assertFalse(p.deciding or p.unheard())

    def test_a_click_or_a_steady_noise_is_not_speech_for_long(self):
        self.assertEqual(self.pieces("....#.......#......")[0], "")
        sent, talking, p = self.pieces("...." + "#" * 260, tone=struct.pack("<h", 3000) * 1600)
        self.assertEqual(sent.count("<"), 1)  # a fan: ended after 10 s, and from then on it's the room
        self.assertFalse(talking[-1])

    def test_the_next_piece_waits_while_an_action_runs(self):
        sent = self.pieces("....#####....####......" + "." * 40, busy=lambda: True)[0]
        self.assertEqual(sent.count("<"), 1)

    def test_only_what_the_user_named_is_opened_mid_sentence(self):
        early = live_mode.said_by_name
        self.assertTrue(early("open_url", {"url": "https://www.youtube.com"}, "Open YouTube"))
        self.assertTrue(early("open_app", {"name": "Google Chrome"}, "open chrome"))
        self.assertFalse(early("open_url", {"url": "https://www.the.com"}, "Open the"))
        self.assertFalse(early("open_app", {"name": "File Explorer"}, "Open the"))
        self.assertFalse(early("open_url", {"url": ""}, "open"))

    def test_number_0_means_no_number(self):
        args = {"mark": 0, "to_mark": "0", "x": 0, "y": 480, "to_x": 500, "to_y": 550}
        self.assertEqual(live_mode.without_number_0(args), {"x": 0, "y": 480, "to_x": 500, "to_y": 550})
        self.assertEqual(live_mode.without_number_0({"mark": 10}), {"mark": 10})
        task = live_mode.Task("draw", lambda *a, **k: None)
        with patch.object(live_mode, "is_browser", return_value=False), patch.object(live_mode, "usable", return_value=True), \
             patch.object(task, "title", return_value="Paint"), patch.object(task, "drag", return_value={"ok": True}) as drag:
            task.hwnd = 5
            task.act("drag", args)
        self.assertNotIn("mark", drag.call_args[0][1])

    def test_the_mouse_button_is_always_let_go(self):
        for fail in (False, True):
            events, moves = [], []

            class Mouse:
                def GetAncestor(self, h, kind): return 5  # noqa: N802,E704
                def WindowFromPoint(self, p): return 5  # noqa: N802,E704
                def mouse_event(self, kind, *rest): events.append(kind)  # noqa: E704


            def move(x, y):
                moves.append((x, y))
                if fail and len(moves) > 2:
                    raise OSError("gone")
            with patch.object(desktop_apps, "user32", Mouse()), patch.object(desktop_apps.time, "sleep"), \
                 patch.object(desktop_apps, "_move_mouse", side_effect=move), \
                 patch.object(desktop_apps, "screen_point", side_effect=lambda h, x, y: (x, y)), \
                 patch.object(desktop_apps, "_at_mouse", side_effect=lambda h, x, y, act, also, quick=False: also == [(160, 80)] and act() or {"ok": True}):
                if fail:
                    self.assertRaises(OSError, desktop_apps.drag, 5, (0, 0), (160, 80))
                else:
                    self.assertTrue(desktop_apps.drag(5, (0, 0), (160, 80))["ok"])
                    self.assertEqual(moves[-1], (160, 80))
            self.assertEqual(events, [0x0002, 0x0004])

    def test_a_short_follow_up_to_try_again_is_a_task(self):
        for prompt in ("try now", "try bniw", "again", "retry"):
            self.assertFalse(live_mode.not_a_task(prompt), prompt)
        for prompt in ("hi", "thanks", "ok cool"):
            self.assertTrue(live_mode.not_a_task(prompt), prompt)

    def test_a_window_that_closed_is_said_at_once(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = task.was_open = 5
        with patch.object(live_mode.desktop_apps, "user32") as user32, \
             patch.object(agent, "click_in_window", side_effect=AssertionError("looked for it")):
            user32.IsWindow.return_value = 0
            self.assertIn("has closed", task.act("click", {"name": "Close", "x": 1, "y": 1})["error"])

    def test_text_the_task_copied_and_pasted_is_its_own(self):
        for copied, want in ((True, ["C:\\x"]), (False, [])):
            task = live_mode.Task("p", lambda *a, **k: None)
            task.hwnd, task.typed_all, task.copied = 5, [], copied
            with patch.object(task, "title", return_value="x"), patch.object(live_mode, "point_at"), \
                 patch.object(live_mode, "point_at_focus"), patch.object(live_mode, "program_of", return_value="notepad.exe"), \
                 patch.object(live_mode.desktop_keys, "get_clipboard", return_value="C:\\x"), \
                 patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}):
                task.keys("x", "ctrl+v", None)
            self.assertEqual(task.typed_all, want)

    def test_an_enter_step_on_its_own_is_pressed(self):
        result, did = self._steps([{"keys": "ctrl+shift+n"}, {"text": "inbox"}, {"enter": True}],
                                  {"ctrl+shift+n": (5, "Documents - File Explorer", True)})
        self.assertTrue(result["ok"])
        self.assertEqual(did, ["ctrl+shift+n", "inbox", "enter"])

    def test_a_copy_that_copied_nothing_is_not_ok(self):
        for counts, ok in (([7, 8], True), ([7, 7, 7, 8], True), ([7] * 500, False)):
            task = live_mode.Task("p", lambda *a, **k: None)
            task.hwnd = 5
            with patch.object(task, "title", return_value="x"), patch.object(live_mode, "point_at"), \
                 patch.object(live_mode, "point_at_focus"), patch.object(live_mode, "program_of", return_value="explorer.exe"), \
                 patch.object(live_mode, "COPY_WAIT", 0.1), patch.object(live_mode, "clipboard_count", side_effect=counts), \
                 patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}):
                result = task.keys("x", "ctrl+c", None)
            self.assertEqual(result["ok"], ok, counts[:4])
        self.assertIn("ctrl+l", result["error"])

    def test_keys_go_to_the_window_that_has_the_keyboard_not_its_popup(self):
        # 9 is File Explorer, 5 the suggestions its address bar opened, 7 another app.
        for front, owners, want in ((9, {5: 9, 9: 9}, 9), (7, {5: 9, 7: 7}, 5), (5, {5: 9}, 5), (9, {}, 5)):
            task = live_mode.Task("p", lambda *a, **k: None)
            task.hwnd = 5
            with patch.object(live_mode.desktop_apps, "user32") as user32, patch.object(live_mode, "usable", return_value=True):
                user32.GetForegroundWindow.return_value = front
                user32.GetAncestor.side_effect = lambda h, _: owners.get(h, 0)
                task.keys_go_to()
            self.assertEqual(task.hwnd, want)

    def test_the_next_spoken_task_is_looked_over_on_its_own(self):
        task = live_mode.Task("first", lambda *a, **k: None)
        for prompt in ("first", "second"):
            task.prompt, task.done = prompt, []
            for n in range(live_mode.REVIEW_FROM):
                task.tell_story("click", {"name": f"{prompt} {n}"}, True)
                task.done.append("x")
            over = task.review()
            self.assertIn(f"{prompt} 3", over)
            self.assertEqual("first 3" in over, prompt == "first")
            self.assertEqual(task.review(), "")                    # once for each task
        self.assertEqual(live_mode.in_short("keyboard", {"steps": [{"keys": "f2"}, {"text": "b-kept", "enter": True}]}),
                         "keyboard: f2, 'b-kept' enter")

    def test_clicking_the_address_bar_selects_the_address(self):
        for program, browser, name, want in (("explorer.exe", False, "Address Bar", True), ("chrome.exe", True, "Address and search bar", True),
                                             ("notepad.exe", False, "Address Bar", False), ("explorer.exe", False, "archive", False)):
            task = live_mode.Task("p", lambda *a, **k: None)
            task.hwnd = 5
            with patch.object(live_mode, "program_of", return_value=program), patch.object(live_mode, "is_browser", return_value=browser), \
                 patch.object(live_mode, "point_at_focus") as points, \
                 patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}) as press:
                result = task.address_bar(name)
            self.assertEqual(bool(result), want, name)
            self.assertEqual(press.called and points.called, want)

    def test_a_new_document_is_never_taken_for_the_file_already_open(self):
        for after, ok in (("index.txt - Notepad", False), ("Untitled - Notepad", True)):   # a cursor appeared / a new tab
            result, did = self._steps([{"keys": "ctrl+n"}, {"text": "alpha"}], {"ctrl+n": (5, after, True)}, "index.txt - Notepad")
            # The same file still showing: ctrl+n is pressed once more, and "alpha" is never typed into index.txt.
            self.assertEqual((result["ok"], did), (ok, ["ctrl+n", "alpha"] if ok else ["ctrl+n", "ctrl+n"]), after)

    def _notice(self, name, args, buttons=("OK",), focus="OK"):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd, now = 5, [{"kind": live_mode.BUTTON, "name": focus, "rect": (1, 1, 9, 9)}]
        items = [{"kind": "button", "name": b, "x": 500, "y": 500} for b in buttons] \
            + [{"kind": "text", "name": "Cannot find the index.txt file.", "x": 500, "y": 450}]

        def press(*_):
            now[0] = {"kind": live_mode.DOCUMENT_KIND, "name": "Text editor", "rect": (0, 0, 5, 5)}
            return "OK"
        with patch.object(task, "into_dialog"), patch.object(task, "keys_go_to"), patch.object(task, "title", return_value="index.txt - Notepad"), \
             patch.object(live_mode, "point_at"), patch.object(live_mode.ui_tree, "focus_info", side_effect=lambda: now[0]), \
             patch.object(agent, "visible_controls", return_value=items), patch.object(agent, "dialog_asks_loss", return_value=False), \
             patch.object(live_mode.ui_tree, "press_named", side_effect=press) as closed, \
             patch.object(live_mode.desktop_apps.user32, "GetForegroundWindow", return_value=5), \
             patch.object(task, "keys", return_value={"ok": True}) as keys:
            return task.act(name, args), closed.called, keys.called

    def test_a_message_with_only_ok_is_closed_before_the_keys(self):
        result, closed, pressed = self._notice("press_keys", {"keys": "ctrl+n"})
        self.assertTrue(result["ok"] and closed and pressed)
        for name, args in (("press_keys", {"keys": "ctrl+s"}), ("type_text", {"text": "alpha"})):   # what's behind it may have changed
            result, closed, pressed = self._notice(name, args)
            self.assertTrue(closed and not pressed)
            self.assertIn("Cannot find", result["error"])

    def test_a_question_is_never_answered_as_a_message(self):
        for extra in (dict(buttons=("OK", "Cancel")), dict(buttons=("Yes", "No", "OK")), dict(focus="Send")):
            self.assertFalse(self._notice("press_keys", {"keys": "ctrl+n"}, **extra)[1], extra)
        self.assertFalse(self._notice("press_keys", {"keys": "enter"})[1])

    def test_an_app_that_draws_its_page_in_another_window_is_read_there(self):
        ui = live_mode.ui_tree
        host, page = (25, (778, 377, 1978, 1277)), (72, (789, 378, 1967, 1266))
        parents = {72: ("msedgewebview2.exe", 25), 80: ("msedgewebview2.exe", 99), 81: ("chrome.exe", 25)}
        small = (72, (800, 400, 1000, 600))                                      # a web corner in a native app
        for window, want in ((page, 9), ((80, page[1]), None), ((81, page[1]), None), (small, None),
                             ((72, (700, 378, 1967, 1266)), None)):                # another app's, Chrome, sticking out
            with patch.object(ui, "_web_owner", {}), patch.object(ui, "_place", return_value=host), \
                 patch.object(ui, "_web_windows", return_value=[(9,) + window]), patch.object(ui, "_parents", return_value=parents):
                self.assertEqual(ui.web_part(5), want, window)
        with patch.object(ui, "web_part", return_value=9), patch.object(ui, "_read", return_value=[]) as read:
            ui._once(5, 1)
        read.assert_called_once_with(9)

    def test_a_button_in_such_a_page_is_still_checked_before_the_click(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd, item = 5, {"name": "Clear search", "x": 5, "y": 5}
        for there, moved in (("Clear search", ""), ("Archived", "Archived")):
            with patch.object(live_mode.ui_tree, "web_part", return_value=9), \
                 patch.object(live_mode.desktop_apps, "screen_point", return_value=(15, 15)), \
                 patch.object(live_mode.ui_tree, "controls", return_value=[{"name": there, "rect": (10, 10, 20, 20)}]):
                self.assertEqual(task.moved_away(item), moved)

    def test_the_cursor_is_found_inside_a_page_drawn_in_another_window(self):
        focus, kinds = live_mode.ui_focus, {1: 50033, 2: 50004}       # 1 the app's window, 2 the search box in its page

        def method(obj, index, *types):
            def call(*args):
                if index == 8:
                    args[-1]._obj.value = 1                            # GetFocusedElement
                elif index in (6, 23):
                    args[-1]._obj.value = 7                            # the page, the condition, what it found
                elif index == 3:
                    args[-1]._obj.value = 1
                elif index == 4:
                    args[-1]._obj.value = 2
            return call
        for page, want in ((9, 2), (None, 1)):
            out = live_mode.ctypes.c_void_p()
            with patch.object(focus, "_method", side_effect=method), patch.object(focus, "_release"), \
                 patch.object(focus, "_kind", side_effect=lambda e: kinds[e.value]), \
                 patch.object(live_mode.ui_tree, "web_part", return_value=page):
                focus._focused(live_mode.ctypes.c_void_p(99), out)
            self.assertEqual(out.value, want)


class PageChangesAreHeard(unittest.TestCase):
    """The browser tells Windows the moment a page changes: a menu no longer costs a fixed 1.1 s."""

    def _after(self, opens, settled, loading, titles=("Page",), downloads=None):
        task = live_mode.Task("open the menu", lambda *a, **k: None)
        task.clicked_kind, task.hwnd, task.opens = "button", 5, types.SimpleNamespace(yes=opens)
        task.changes = types.SimpleNamespace(settled=lambda since: settled, close=lambda: None, loaded=1.0)
        names = iter(titles)
        last = titles[-1]
        with patch.object(live_mode, "CLICK_WATCH", 0.3), patch.object(live_mode, "LINK_WATCH", 0.3), patch.object(live_mode, "PAGE_DRAW", 0), \
             patch.object(agent, "wants_download", return_value=False), patch.object(task, "title", side_effect=lambda: next(names, last)), \
             patch.object(agent, "unwanted_download", return_value=downloads), patch.object(live_mode.page_events, "loading", return_value=loading):
            began = time.time()
            result = task.after_click(began, "Page")
            return task, result, time.time() - began

    def test_a_menu_goes_on_as_soon_as_the_page_has_changed(self):
        for kind, settled, loading, early in ((True, True, False, True), (True, False, False, False),
                                              (False, True, False, False),                           # a filter: its results come later
                                              (True, True, True, False), (True, True, None, False)):     # a new page is coming; can't tell
            task, result, took = self._after(kind, settled, loading)
            self.assertIsNone(result)
            self.assertEqual(took < 0.2, early, (kind, settled, loading))
            self.assertEqual(task.unchecked is not None, early)

    def test_a_download_that_starts_after_an_early_end_is_still_caught(self):
        task, _, _ = self._after(True, True, False)
        bad = {"ok": False, "error": "downloaded"}
        with patch.object(agent, "unwanted_download", return_value=bad) as look:
            self.assertEqual(task.late_download(), bad)
            self.assertIsNone(task.late_download())
        self.assertEqual(look.call_count, 1)

    def test_calm_means_something_changed_and_then_nothing_more(self):
        heard = live_mode.page_events.Changes.__new__(live_mode.page_events.Changes)
        now = time.time()
        for news, calm in (([], False), ([now - 5], False), ([now - 0.5, now - 0.4], True), ([now - 0.5, now - 0.05], True),
                           ([now - 0.5, now - 0.05, now - 0.02], False), ([now - 0.05], False)):
            heard.news = news
            self.assertEqual(heard.settled(now - 1), calm, news)


class GeminiThinksWhileThePageFinishes(unittest.TestCase):
    """After a click on a website Gemini gets its look early, and its answer counts only if the page is still the same."""

    def _click(self, kind, titles=("Page",), opens=False, rush=True):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.clicked_kind, task.hwnd, task.rush, task.opens = kind, 5, rush, types.SimpleNamespace(yes=opens)
        task.changes = types.SimpleNamespace(settled=lambda since: False, close=lambda: None, news=[])
        names, last = iter(titles), titles[-1]
        with patch.multiple(live_mode, CLICK_WATCH=0.3, LINK_WATCH=0.3, PAGE_DRAW=0.2), patch.object(agent, "wants_download", return_value=False), \
             patch.object(task, "title", side_effect=lambda: next(names, last)), patch.object(agent, "unwanted_download", return_value=None):
            began = time.time()
            task.after_click(began, "Page")
            return task, time.time() - began

    def test_the_look_is_early_and_remembers_when_the_wait_would_end(self):
        for kind, titles, opens, rush, early in (("button", ("Page",), False, True, True), ("link", ("Page", "New"), False, True, True),
                                                 ("link", ("Page",), False, True, False),      # still the old page: nothing to think about
                                                 ("button", ("Page",), True, True, False),     # a menu: over when it's calm
                                                 ("button", ("Page",), False, False, False)):
            task, took = self._click(kind, titles, opens, rush)
            self.assertEqual(took < 0.15, early, (kind, titles, opens, rush))
            self.assertEqual(bool(task.early_until), early)
            self.assertEqual(task.unchecked is not None, early)                               # a download is still looked for

    def test_a_click_that_brings_no_page_is_thought_about_before_the_last_moment(self):
        """A link, or something clicked by eye, was waited for until 1.9 s, also when the browser wasn't loading anything."""
        for loading, calm, early in ((False, False, True), (True, False, False), (True, True, False), (None, False, False), (None, True, True)):  # a web app's window can't say: its page can
            task = live_mode.Task("p", lambda *a, **k: None)
            task.clicked_kind, task.hwnd, task.rush, task.opens = "", 5, True, types.SimpleNamespace(yes=False)
            task.changes = types.SimpleNamespace(settled=lambda since: calm, close=lambda: None, news=[])
            with patch.multiple(live_mode, CLICK_WATCH=0.1, LINK_WATCH=0.4, PAGE_START=0.2), patch.object(agent, "wants_download", return_value=False), \
                 patch.object(live_mode.page_events, "loading", return_value=loading) as asked, \
                 patch.object(task, "title", return_value="Page"), patch.object(agent, "unwanted_download", return_value=None):
                began = time.time()
                task.after_click(began, "Page")
                self.assertEqual(time.time() - began < 0.25, early, loading)
            self.assertEqual(asked.call_count, 1)
            self.assertEqual(round(task.early_until - began, 1) if early else task.early_until, 0.4 if early else 0.0)  # its step still comes no sooner than that

    def _moved(self, had, now, calls=({"name": "click"},), news=5, title="Page", wait=0.0, words=(), opened=True, says=(), front=0, calls_=None, clicked=""):
        task = live_mode.Task("p", lambda *a, **k: None)
        marks = lambda things: {n: {"kind": "link", "name": name, "x": x, "y": 5} for n, (name, x) in enumerate(things.items(), 1)}  # noqa: E731
        task.marks = [marks(had)]
        self.task = task
        task.changes = types.SimpleNamespace(news=[time.time() + 1] * news, close=lambda: None)
        task.hwnd = 5
        task.early = {"until": time.time() + wait, "title": "Page", "at": time.time(), "things": task.things(), "texts": frozenset(),
                      "front": 5, "opened": opened, "lines": {"Mouse"}, "clicked": clicked}

        def listing():
            task.marks, task.texts_seen = task.marks + [marks(now)], frozenset(words)
        with patch.object(task, "listing", side_effect=listing) as look, patch.object(task, "title", return_value=title), \
             patch.object(agent, "log_line"), patch.object(live_mode, "front_window", return_value=front or 5), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": "New"}), patch.object(task, "back_from_closed", return_value=False), \
             patch.object(task, "read_page", return_value=(types.SimpleNamespace(join=lambda t: None), {"text": "\n".join(("Mouse",) + tuple(says))}, None)):
            result = task.page_moved_on(list(calls))
        if title == "Page" and not front:
            self.assertEqual(task.marks[0], marks(had))                                             # its numbers still mean the same
        self.assertIsNone(task.early)
        return result, look.call_count

    def test_an_answer_counts_only_for_the_page_it_was_about(self):
        page = {f"Thing {n}": n * 20 for n in range(20)}
        more, other = dict(page, **{f"More {n}": 500 + n for n in range(20)}), {f"Result {n}": n * 20 for n in range(20)}
        shifted = {name: x + 100 for name, x in page.items()}
        self.assertEqual(self._moved(page, page, news=0), (False, 0))                          # nothing heard: not even looked
        self.assertTrue(self.task.page_still)
        self.assertEqual(self._moved(page, dict(page, Ad=3)), (False, 1))
        self.assertFalse(self.task.page_still)                                                 # it changed: a click may be made again
        self.assertEqual(self._moved(page, page), (False, 1))                                  # an ad
        self.assertEqual(self._moved(page, dict(page, Ad=3)), (False, 1))
        self.assertEqual(self._moved(page, dict(page, Ad=3), calls=[{"name": "done"}]), (True, 1))
        self.assertEqual(self._moved(page, page, calls=[{"name": "done"}], news=0), (False, 0))
        self.assertEqual(self._moved(page, page, calls=[{"name": "done"}]), (False, 1))         # exactly the same page
        self.assertEqual(self._moved(page, page, calls=[{"name": "done"}], words=["₹499"]), (True, 1))  # a price came in
        self.assertEqual(self._moved(page, other), (True, 1))                                  # the filter's results came
        self.assertEqual(self._moved(page, shifted), (True, 1))
        self.assertEqual(self._moved(page, more), (False, 1))                                  # it only grew: the click still fits
        self.assertEqual(self._moved(page, more, calls=[{"name": "done"}]), (True, 1))         # an answer read off half a page
        self.assertEqual(self._moved(page, other, news=0, title="Another"), (True, 1))
        self.assertFalse(live_mode.Task("p", lambda *a, **k: None).page_moved_on([]))

    def test_the_same_click_again_isnt_made_once_the_first_has_worked_after_all(self):
        page = {f"Thing {n}": n * 20 for n in range(20)}
        grown = dict(page, **{"What it opened": 500})
        again, another = {"name": "click", "args": {"name": "Thing 3"}}, {"name": "click", "args": {"name": "Thing 4"}}
        self.assertEqual(self._moved(page, grown, calls=[again], opened=False, clicked="Thing 3"), (True, 1))
        self.assertEqual(self._moved(page, grown, calls=[another], opened=False, clicked="Thing 3"), (False, 1))
        self.assertEqual(self._moved(page, page, calls=[again], opened=False, clicked="Thing 3"), (False, 1))  # nothing came of it

    def test_a_step_that_needs_nothing_of_what_changed_goes_ahead(self):
        # Real, five times: "pause it", said while a video's page still loaded: 9 of 10 things still there and 42 now, and "k" was held for 2 to 4 s.
        page = {f"Thing {n}": n * 20 for n in range(10)}
        full = dict({name: x for name, x in page.items() if name not in ("Thing 3", "Thing 7")}, **{f"More {n}": 500 + n for n in range(32)})
        keys = lambda text: {"name": "press_keys", "args": {"keys": text}}  # noqa: E731
        click = lambda n, **more: dict({"mark": n + 1, "name": f"Thing {n}"}, **more)  # noqa: E731
        several = lambda *clicks: {"name": "click_several", "args": {"clicks": list(clicks)}}  # noqa: E731
        scroll = {"name": "scroll", "args": {"direction": "down"}}
        with patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=False):
            for calls, again in (([keys("k")], False), ([keys("f, k")], False), ([keys("escape")], False), ([scroll], False), ([scroll, keys("k")], False),
                                 ([{"name": "click", "args": click(1)}], False), ([several(click(1), click(2))], False),
                                 ([several(click(1), click(3))], True),                             # one of them is gone
                                 ([several(click(1), {"mark": 2, "name": "Another"})], True),       # the number isn't that thing's
                                 ([several(click(1), click(2, final=True))], True), ([several()], True), ([several(None)], True),
                                 ([keys("enter")], True), ([keys("f, space")], True), ([keys("ctrl+v")], True), ([keys("ctrl+enter")], True),
                                 ([keys("alt+left")], True), ([keys("f5")], True),                  # "it doesn't load", thought of half a page
                                 ([keys("k"), {"name": "done"}], True), ([{"name": "wait"}], True), ([keys("no+such")], True),
                                 ([{"name": "type_text", "args": {"text": "k"}}], True)):
                with self.subTest(calls=calls):
                    self.assertEqual(self._moved(page, full, calls=calls), (again, 1))
            self.assertEqual(self._moved(page, full, calls=[keys("k")], title="(98) Page"), (False, 1))    # one more message came
            self.assertEqual(self._moved(page, full, calls=[keys("k")], title="Another"), (True, 1))       # it went on to another page
            other = dict({f"Thing {n}": n * 20 for n in range(4)}, **{f"Result {n}": n * 20 for n in range(30)})
            for calls in ([scroll], [keys("k")], [several(click(1), click(2))]):                           # sorted anew: it hasn't seen the first ones yet
                self.assertEqual(self._moved(page, other, calls=calls), (True, 1))
        with patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=True):
            self.assertEqual(self._moved(page, full, calls=[keys("k")]), (True, 1))                        # the cursor is in a box: it's typing

    def test_single_keys_dont_wait_for_new_words_and_the_others_do(self):
        page = {f"Thing {n}": n * 20 for n in range(20)}
        for text, again in (("k", (False, 1)), ("enter", (True, 0))):
            with patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=False):
                self.assertEqual(self._moved(page, page, news=1, opened=False, says=["First comment"], calls=[{"name": "press_keys", "args": {"keys": text}}]), again)

    def test_a_page_named_after_what_was_clicked_needs_no_second_look(self):
        # Real: a video was open 0.2 s after the click, and its comments still loading held "I've opened it" back for another 1.1 s.
        page = {f"Thing {n}": n * 20 for n in range(20)}
        more = dict(page, **{f"More {n}": 500 + n for n in range(20)})
        for clicked, title, args, again in (
                ("Mouse Tries to Build a Boat 56 minutes", "Mouse Tries to Build a Boat - Tube", {"seen": "nothing"}, False),
                ("Mouse Tries to Build a Boat 56 minutes", "Mouse Tries to Build a Boat - Tube", {"seen": "Mouse Tries to Build"}, False),
                ("Mouse Tries to Build a Boat 56 minutes", "Mouse Tries to Build a Boat - Tube", {"seen": "1,204 likes"}, True),  # an answer read off half a page
                ("Mouse Tries to Build a Boat 56 minutes", "Mouse Tries to Build a Boat - Tube", {"seen": "nothing", "missing": True}, True),
                ("Mouse Tries to Build a Boat 56 minutes", "Page not found - Tube", {"seen": "nothing"}, True),
                ("Add to cart", "Shopping cart", {"seen": "nothing"}, True)):
            real = live_mode.Task.page_moved_on

            def moved(task, calls):
                task.early["clicked"] = clicked
                return real(task, calls)
            with self.subTest(clicked=clicked, title=title, args=args), patch.object(live_mode.Task, "page_moved_on", moved):
                self.assertEqual(self._moved(page, more, calls=[{"name": "done", "args": args}], title=title)[0], again)

    def test_what_comes_late_is_seen_before_the_next_step(self):
        page = {f"Thing {n}": n * 20 for n in range(20)}
        size = ["Please choose a size"]
        self.assertEqual(self._moved(page, page, news=1, opened=False, says=size, calls=[{"name": "done"}]), (True, 0))  # the answer
        self.assertEqual(self._moved(page, page, news=1, opened=False, says=size, calls=[{"name": "click", "args": {"name": "Pay now"}}]), (True, 0))
        self.assertEqual(self._moved(page, page, news=1, opened=False, says=size, calls=[{"name": "click", "args": {"name": "View bag"}}]), (False, 1))  # a click goes on
        self.assertEqual(self._moved(page, page, news=1, opened=False, says=["12:04"], calls=[{"name": "done"}]), (False, 1))  # a clock isn't
        self.assertEqual(self._moved(page, page, news=1, opened=True, says=size), (False, 0))   # a new page is always busy
        self.assertEqual(self._moved(page, page, news=0, front=9), (True, 0))                   # a sign-in window came up

    def test_looking_again_waits_for_a_list_with_something_in_it(self):
        for fills, wait, expected in ((3, 0.5, 3), (10 ** 6, 0.2, None), (10 ** 6, 0.0, 1)):
            task, looks = live_mode.Task("p", lambda *a, **k: None), []

            def listing():
                looks.append(1)
                task.marks = task.marks + [{1: {"kind": "link", "name": "a", "x": 1, "y": 1}} if len(looks) >= fills else {}]
                return f"list {len(looks)}"
            task.fill_until = time.time() + wait
            with patch.object(task, "listing", side_effect=listing):
                self.assertEqual(task.early_list(task.listing()), f"list {len(looks)}")
            self.assertEqual(len(looks), expected or len(looks))
            self.assertIsNone(task.early)                                                      # never held twice for one step

    def test_a_held_step_is_named_so_it_isnt_skipped(self):
        self.assertIn("Clicking 'View bag' has NOT been done", live_mode.held_back([{"name": "click", "args": {"name": "View bag"}}]))
        self.assertIn("This step (press_keys)", live_mode.held_back([{"name": "press_keys", "args": {}}]))
        self.assertIn("call done again", live_mode.held_back([{"name": "done", "args": {"reply": "x"}}]))

    def test_a_click_that_did_nothing_isnt_made_again_and_stop_ends_the_listening(self):
        source = open(live_mode.__file__, encoding="utf-8").read()
        ending = source[source.index("    finally:\n        over.set()"):]
        self.assertIn("task.stop_listening()", ending[:200])
        self.assertIn("NOTHING_CHANGED if dead and task.page_still and any(", source)   # only while the page is still as it was

    def test_a_sites_own_tabs_are_clicked_and_the_browsers_are_not(self):
        task = live_mode.Task("click Videos", lambda *a, **k: None)
        task.hwnd, task.marks = 5, [{1: {"kind": "tabitem", "name": "Videos", "x": 200, "y": 200, "rect": (180, 190, 240, 210)}}]
        with patch.object(live_mode, "is_browser", return_value=True), patch.object(live_mode.desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)), \
             patch.object(live_mode.ui_tree, "things_at", return_value=[("text", "Videos"), ("tabitem", "Videos")]):
            self.assertEqual(task.off_limits(200, 200), "")
            self.assertIn("own tabs", task.off_limits(200, 10))

    def test_nothing_is_done_before_the_usual_wait_is_over(self):
        began = time.time()
        self._moved({"a": 1}, {"a": 1}, news=0, wait=0.2)
        self.assertGreaterEqual(time.time() - began, 0.19)

    def test_a_blank_page_is_listed_until_there_is_something(self):
        for fills, early in ((3, True), (10 ** 6, False)):
            task, looks = live_mode.Task("p", lambda *a, **k: None), []

            def listing():
                looks.append(1)
                task.marks = task.marks + [{n: {"kind": "link", "name": str(n), "x": 1, "y": 1} for n in range(9 if len(looks) >= fills else 0)}]
                return f"list {len(looks)}"
            task.early_until = time.time() + 0.4
            with patch.object(task, "listing", side_effect=listing), patch.object(task, "title", return_value="Page"):
                screen = task.early_list(task.listing())
            self.assertEqual((bool(task.early), len(task.marks)), (early, 1))
            self.assertEqual(screen, f"list {len(looks)}")


class ThePageSaysAPressWorked(unittest.TestCase):
    """After a press in a browser, Chrome's own word that the page changed ends the check: no picture is waited for."""

    def _check(self, news, since, hwnd=5):
        changes = page_events.Changes.__new__(page_events.Changes)
        changes.hwnd, changes.news = hwnd, news
        looks = []
        with patch.object(agent, "TASK", types.SimpleNamespace(page_news=changes)), patch.object(agent, "PRESS_CHECK", 0.15), \
             patch.object(agent, "window_sample", side_effect=lambda *a, **k: looks.append(1) or b"same" * 100), \
             patch.object(agent, "busy_for", return_value=0):
            return agent.press_did_nothing(5, b"same" * 100, since=since), len(looks)

    def test_the_page_saying_it_changed_is_enough(self):
        now = time.time()
        self.assertEqual(self._check([now + 0.01], now), (False, 0))                          # heard: no picture at all
        self.assertTrue(self._check([], now)[0])                                              # nothing: still a dead press
        self.assertTrue(self._check([now - 0.05, now + 0.01], now)[0])                        # a page that changes by itself: pictures decide
        self.assertTrue(self._check([now + 0.01], now, hwnd=9)[0])                            # another window's news
        self.assertTrue(self._check([now + 0.01], None)[0])                                   # a mouse click: pictures, as before


class GoingStraightToAPage(unittest.TestCase):
    """go_to types a page's address into the address bar: one step for what took several clicks."""

    def _go(self, address="", link="", titles=("Repo", "Actions · python/cpython"), browser=True, seen=(), focus=True):
        task = live_mode.Task("open the actions", lambda *a, **k: None)
        task.hwnd, typed, keys = 5, [], []
        task.remember_addresses([{"kind": "link", "name": n, "value": v} for n, v in seen])
        with patch.object(live_mode, "is_browser", return_value=browser), \
             patch.object(task, "title", side_effect=lambda: titles[-1 if ("enter",) in keys else 0]), patch.object(live_mode, "page_comes", return_value=True), \
             patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}) as press, \
             patch.object(live_mode, "type_letters", side_effect=lambda text, hwnd, **k: typed.append(text) or True), \
             patch.object(live_mode.desktop_apps.keys, "tap", side_effect=lambda *k: keys.append(k)), \
             patch.object(live_mode.page_events, "loading", return_value=False), patch.object(live_mode, "point_at_focus"), \
             patch.object(live_mode.ui_tree, "document_url", return_value="https://github.com/python/cpython"), patch.object(agent, "log_line"), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=focus):
            result = task.act("go_to", {"address": address, "link": link})
        return result, typed, keys, press.call_count

    def test_the_address_is_typed_and_gone_to(self):
        result, typed, keys, presses = self._go("github.com/python/cpython/actions")
        self.assertTrue(result["ok"])
        self.assertEqual(typed, ["github.com/python/cpython/actions"])                         # as a person types it
        self.assertEqual(keys, [("delete",), ("enter",)])                                      # Chrome's guess is dropped first
        self.assertEqual(presses, 1)                                                           # ctrl+l

    def test_a_link_seen_on_the_site_goes_to_its_real_address(self):
        result, typed, _, _ = self._go(link="Actions", seen=[("Actions", "https://github.com/python/cpython/actions"),
                                                             ("Sponsored", "https://ad.doubleclick.net/x")])
        self.assertEqual(typed, ["github.com/python/cpython/actions"])
        result, typed, _, _ = self._go("/python/cpython/pulls")                                # a path on this site
        self.assertEqual(typed, ["github.com/python/cpython/pulls"])

    def test_what_it_wont_do(self):
        self.assertIn("search box", self._go("www.youtube.com/results?search_query=python")[0]["error"])  # searching stays by hand
        self.assertIn("No address", self._go(link="Settings")[0]["error"])                      # never made up
        result, typed, _, _ = self._go("github.com/x", focus=False)                            # the cursor isn't in the address bar
        self.assertEqual((result["ok"], typed), (False, []))
        result = self._go("github.com/python/cpython/actionz", titles=("Repo", "Page not found · GitHub"))[0]
        self.assertFalse(result["ok"])
        self.assertIn("by clicking", result["error"])

    def test_it_comes_first_in_the_order_of_ways(self):
        self.assertLess(live_mode.SYSTEM.index("go_to it first"), live_mode.SYSTEM.index("How to do a step, in every app"))
        self.assertIn("go_to", [tool["name"] for tool in live_mode.TOOLS[0]["functionDeclarations"]])


class WrittenOnceAndInTheRightPlace(unittest.TestCase):
    """Seen on 20 December: index.txt held "a.txt" three times, and calc.txt was "saved" in another task's folder."""

    def _document(self, document, kind=None, browser=False, text="old", title="*index.txt - Notepad"):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 5
        for target, name, value in ((live_mode, "front_window", lambda: 5), (task, "title", lambda: title),
                                    (live_mode.ui_tree, "focus_info", lambda: {"name": "Text editor", "rect": (1, 1, 2, 2), "kind": kind}),
                                    (live_mode.ui_focus, "focus_in_text_box", lambda: True),
                                    (live_mode.desktop_apps, "focus_is_document", lambda hwnd: document),
                                    (live_mode.desktop_apps, "control_text", lambda hwnd: text),
                                    (live_mode, "is_browser", lambda hwnd: browser),
                                    (live_mode, "STEP_OPENS", 0.02), (live_mode, "STEP_CHANGES", 0.01), (live_mode, "STEP_LOOK", 0.001)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        return task

    def test_lines_typed_with_their_enter_go_on_in_a_document(self):
        steps = [{"text": "a.txt", "enter": True}, {"text": "c.txt", "enter": True}, {"text": "end"}]
        for document, kind in ((True, None), (False, live_mode.DOCUMENT_KIND)):      # Notepad; Word
            task = self._document(document, kind)
            with patch.object(task, "act", return_value={"ok": True}) as act:
                self.assertTrue(task.keyboard(steps)["ok"])
            self.assertEqual(act.call_count, 3)
        for document, kind, browser in ((False, 50004, False), (False, live_mode.DOCUMENT_KIND, True)):  # a one-line box; a web page
            task = self._document(document, kind, browser)
            with patch.object(task, "act", return_value={"ok": True}) as act:
                self.assertIn("nothing opened", task.keyboard(steps)["error"])
            self.assertEqual(act.call_count, 1)

    def test_words_already_in_the_document_arent_typed_again_after_a_stop(self):
        path, line, after = {"keys": "ctrl+v"}, {"text": "a.txt", "enter": True}, {"text": "c.txt"}
        for done, steps, skipped in ((["", "C:\\x", "a.txt"], [path, line, after], 2), (["", "C:\\x", "a.txt"], [line, after], 1),
                                     (["a.txt"], [line], 1), (["a.txt"], [after], 0), (["a.txt", ""], [line], 0),
                                     (["", "C:\\x", "a.txt"], [{"keys": "ctrl+n"}, path, line], 0), (["a.txt", "b.txt"], [line], 0)):
            task = self._document(True, text="C:\\x\ra.txt\r")
            with patch.object(live_mode.desktop_keys, "get_clipboard", return_value="C:\\x"):
                task.halfway = (5, done)
                self.assertEqual(task.typed_already("keyboard", {"steps": steps}), skipped, (done, steps))
                self.assertEqual(task.typed_already("keyboard", {"steps": steps}), 0)          # only right after the stop
                task.halfway = (6, done)                                                       # another window
                self.assertEqual(task.typed_already("keyboard", {"steps": steps}), 0)
        task = self._document(True, text="something else")
        task.halfway = (5, ["a.txt"])
        self.assertEqual(task.typed_already("type_text", {"text": "a.txt"}), 0)                # it never landed: typed again

    def test_the_steps_after_the_words_already_there_are_done(self):
        task = self._document(True, text="a.txt\r")
        with patch.object(live_mode.desktop_apps.user32, "IsWindow", return_value=True), \
             patch.object(task, "keyboard", return_value={"ok": True}) as keyboard:
            task.halfway = (5, ["a.txt"])
            task.act("keyboard", {"steps": [{"text": "a.txt", "enter": True}, {"text": "c.txt"}]})
            keyboard.assert_called_once_with([{"text": "c.txt"}], "")
            task.halfway = (5, ["a.txt"])
            self.assertIn("not typed again", task.act("type_text", {"text": "a.txt"})["check"])

    def test_a_stop_says_what_the_document_holds(self):
        task = self._document(True, text="alpha")
        with patch.object(task, "act", return_value={"ok": True}), patch.object(task, "ready", side_effect=["", "no."]):
            error = task.keyboard([{"text": "alpha"}, {"keys": "ctrl+s"}, {"text": "a.txt"}])["error"]
        self.assertIn('ends with: "alpha"', error)
        self.assertEqual(task.halfway, (5, ["alpha", ""]))

    def test_nothing_is_pasted_into_another_file_when_no_new_document_opened(self):
        steps = [{"keys": "ctrl+n"}, {"keys": "ctrl+v"}]
        for text, works in (("bravo", False), ("", True)):
            task = self._document(True, text=text, title="bravo.txt - Notepad")
            states = iter([(5, "c.txt - Notepad", "", None, None)])
            with patch.object(task, "act", return_value={"ok": True}) as act, \
                 patch.object(live_mode.desktop_keys, "get_clipboard", return_value="C:\\x"), \
                 patch.object(task, "state", side_effect=lambda: next(states, (5, "bravo.txt - Notepad", "", None, None))):
                self.assertEqual(task.keyboard(steps)["ok"], works, text)
            self.assertEqual(act.call_count, 2 if works else 1)

    def test_words_for_a_menu_never_go_into_the_document(self):
        task = self._document(True)
        with patch.object(live_mode.agent, "visible_controls", return_value=[{"kind": "menuitem", "name": "File", "x": 30, "y": 40, "enabled": True}]), \
             patch.object(task, "into_dialog"), patch.object(task, "keys_go_to"), patch.object(task, "clear_notice", return_value=""), \
             patch.object(live_mode.desktop_apps.user32, "IsWindow", return_value=True), \
             patch.object(task, "where", return_value="*index.txt - Notepad"), \
             patch.object(live_mode.agent, "type_in_window", side_effect=AssertionError("typed")):
            self.assertIn("not a text box", task.act("type_text", {"text": "Save as...", "into": "File"})["error"])

    def test_a_folders_path_is_entered_before_a_new_folder_is_made_there(self):
        for path, entered in ((os.path.dirname(os.path.abspath(__file__)), True), ("C:\\no such folder here", False), ("notes", False)):
            task = self._document(False)
            with patch.object(task, "act", return_value={"ok": True}) as act, patch.object(task, "ready", return_value=""):
                task.keyboard([{"text": path}, {"keys": "ctrl+shift+n"}])
            self.assertEqual(bool(act.call_args_list[0].args[1]["enter"]), entered, path)

    def test_a_file_saved_outside_the_folder_asked_for_holds_done_once(self):
        with tempfile.TemporaryDirectory() as root, patch.object(live_mode.agent, "known_folders", return_value={"Documents": root}):
            def saved(request, typed, shows, make=True):
                task = live_mode.Task(request, lambda *a, **k: None)
                with patch.object(live_mode.file_dialog, "folder", return_value=shows):
                    task.note_place(typed)
                path = task.places[0]
                if make:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    Path(path if os.path.splitext(path)[1] else path + ".txt").write_text("x")
                return task
            request = "Make a folder Documents\\test-03 and write the results in Notepad as calc.txt."
            inner = os.path.join(root, "test-02", "test-03")
            task = saved(request, "calc.txt", inner)
            error = task.wrong_place()
            self.assertIn("test-02", error)
            self.assertIn("Documents\\test-03", error)
            self.assertEqual(task.wrong_place(), "")                                  # told once
            for typed, shows in (("calc.txt", "Documents"), ("calc", "Documents"), ("calc", inner)):
                self.assertIn("was saved in", saved(request, typed, shows).wrong_place(), (typed, shows))
            right = os.path.join(root, "test-03")
            for ask, typed, shows, make in (
                    (request, "calc.txt", right, True), (request, os.path.join(right, "calc.txt"), "", True),
                    (request, "deep.txt", os.path.join(right, "sub"), True),
                    (request, "gone.txt", os.path.join(root, "elsewhere"), False),                     # moved or renamed since
                    ("Make Documents\\test-02b... actually call it test-04, with a.txt", "a.txt", os.path.join(root, "test-04"), True),
                    ("Save it as Documents\\notes.txt", "notes.txt", "Documents", True),
                    ("Write a note about tea and save it as tea.txt", "tea.txt", os.path.join(root, "anywhere"), True)):
                self.assertEqual(saved(ask, typed, shows, make).wrong_place(), "", (ask, typed))
            task = live_mode.Task(request, lambda *a, **k: None)
            self.assertEqual(task.wrong_place(), "")                                  # nothing saved: nothing to look at


if __name__ == "__main__":
    unittest.main()


class RenamingOnlyTheOneMeant(unittest.TestCase):
    """A rename renames whatever is selected: never several things, never one this task didn't click in this folder."""

    def _task(self, selected, picked_here=True):
        task = live_mode.Task("rename b.txt and the inbox folder", lambda *a, **k: None)
        task.hwnd = 5
        task.picked = (5, "inbox - File Explorer") if picked_here else (5, "agent-test-04 - File Explorer")
        task.picked_at = (100, 200)
        self.addCleanup(patch.stopall)
        patch.object(live_mode.desktop_apps, "screen_point", return_value=(10, 20)).start()
        return task, patch.object(live_mode.ui_tree, "selected_now", return_value=selected)

    def _wrong(self, selected, picked_here=True):
        task, reader = self._task(selected, picked_here)
        with reader, patch.object(task, "title", return_value="inbox - File Explorer"), patch.object(agent, "log_line"):
            return task.wrong_rename()

    def test_several_selected_is_refused(self):
        self.assertIn("2 things are selected", self._wrong(["a.txt", "b.txt"]))
        self.assertEqual(self._wrong(["b.txt"]), "")                         # the one clicked: renamed
        self.assertEqual(self._wrong([]), "")                                # nothing selected: nothing to guard
        self.assertEqual(self._wrong(None), "")                              # Windows can't say: as before

    def test_a_thing_the_window_selected_by_itself_is_refused(self):
        self.assertIn("didn't click it in this folder", self._wrong(["inbox"], picked_here=False))

    def test_f2_goes_through_the_same_rule(self):
        task, reader = self._task(["a.txt", "b.txt"])
        with reader, patch.object(task, "title", return_value="inbox - File Explorer"), patch.object(agent, "log_line"), \
             patch.object(live_mode.desktop_apps, "press") as press:
            result = task.keys("inbox - File Explorer", "f2", None)
        self.assertFalse(result["ok"])
        self.assertIn("rename every one", result["error"])
        press.assert_not_called()

    def test_only_what_the_request_names_or_the_task_made(self):
        task = live_mode.Task(r"In File Explorer, create Documents\agent-test-02b... actually call it agent-test-04. Rename b.txt",
                              lambda *a, **k: None)
        self.assertFalse(task.ours_to_rename("agent-test-02"))   # the user's folder from another test
        self.assertTrue(task.ours_to_rename("b.txt"))
        self.assertTrue(task.ours_to_rename("b"))                # extensions hidden
        self.assertTrue(task.ours_to_rename("New folder"))
        self.assertFalse(task.ours_to_rename("notes"))
        with patch.object(agent, "log_line"):
            task.typed_names.add("notes.txt")
        self.assertTrue(task.ours_to_rename("notes"))            # made in this task


class ClosingOnlyWhenAsked(unittest.TestCase):
    """close_windows does nothing unless the request asks to close something."""

    def _close(self, prompt):
        task = live_mode.Task(prompt, lambda *a, **k: None)
        with patch.object(task, "close_windows", return_value={"ok": True}) as closing, patch.object(agent, "log_line"):
            result = task.act("close_windows", {"what": "app", "name": "Notepad"})
        return result, closing.call_count

    def test_not_asked_is_refused(self):
        result, calls = self._close("Make a folder agent-test-04 and three text files in it")
        self.assertFalse(result["ok"])
        self.assertEqual(calls, 0)

    def test_asked_closes(self):
        for prompt in ("close Notepad", "Quit Chrome please", "notepad band karo"):
            self.assertEqual(self._close(prompt)[1], 1, prompt)


class SweepOfNeverRules(unittest.TestCase):
    """Rules Gemini was only told, now kept by the code: no card numbers or keys typed unless the user wrote them, and
    no keys that go to the user's other tabs."""

    def test_card_numbers_and_keys_are_found(self):
        self.assertTrue(live_mode.secret_in("card 4111 1111 1111 1111", "buy it"))
        self.assertTrue(live_mode.secret_in("AIzaSyA1234567890abcdefghijklmnopqrstu", "set it up"))
        self.assertEqual(live_mode.secret_in("4111111111111111", "use my card 4111 1111 1111 1111"), "")  # the user gave it
        self.assertEqual(live_mode.secret_in("order 1234567890123 and +91 98765 43210", "x"), "")         # not a card's number
        self.assertEqual(live_mode.secret_in("The colour of the sky", "x"), "")

    def test_a_secret_is_not_typed(self):
        task = live_mode.Task("fill in the payment form", lambda *a, **k: None)
        task.hwnd = 5
        with patch.object(agent, "type_in_window") as typing, patch.object(agent, "log_line"), \
             patch.object(task, "title", return_value="Checkout"):
            result = task.act("type_text", {"text": "4111 1111 1111 1111"})
        self.assertFalse(result["ok"])
        typing.assert_not_called()

    def _tab_key(self, keys, prompt="find the price", opened=()):
        task = live_mode.Task(prompt, lambda *a, **k: None)
        task.hwnd, task.opened = 5, dict.fromkeys(opened, 5)
        with patch.object(live_mode, "is_browser", return_value=True), patch.object(agent, "log_line"), \
             patch.object(task, "title", return_value="Shop - Chrome"), \
             patch.object(agent, "press_keys", return_value={"ok": True}), patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}):
            return task.keys("Shop - Chrome", keys, None)

    def test_keys_to_the_users_tabs_are_refused(self):
        for keys in ("ctrl+tab", "shift+ctrl+tab", "ctrl+2", "ctrl+pagedown"):
            self.assertIn("other tabs here are the user's own", self._tab_key(keys).get("error", ""), keys)

    def test_tab_keys_allowed_when_asked_or_among_its_own_tabs(self):
        for kwargs in ({"prompt": "compare the two tabs"}, {"opened": ("a.com/x", "b.com/y")}):
            self.assertNotIn("other tabs here", str(self._tab_key("ctrl+tab", **kwargs).get("error", "")), kwargs)


class TheLookOverSeesTheRealFiles(unittest.TestCase):
    """At the end, Gemini sees each saved file where it really is, with its text, to check the task against."""

    def test_files_are_listed_with_their_text(self):
        import tempfile
        root = tempfile.mkdtemp()
        top = os.path.join(root, "agent-test-04")
        for part, text in (("inbox/a.txt", "alpha"), ("archive/2026/c.txt", "charlie"), ("b-kept.txt", "bravo")):
            os.makedirs(os.path.dirname(os.path.join(top, part)), exist_ok=True)
            with open(os.path.join(top, part), "w") as f:
                f.write(text)
        task = live_mode.Task("make the files", lambda *a, **k: None)
        task.places_of = task.done
        task.places = [os.path.join(top, "inbox", "a.txt")]
        with patch.object(agent, "known_folders", return_value={"Documents": root}):
            shown = task.files_now()
        self.assertIn(os.path.join("agent-test-04", "inbox", "a.txt") + ': "alpha"', shown)
        self.assertIn(os.path.join("agent-test-04", "archive", "2026", "c.txt") + ': "charlie"', shown)
        self.assertIn(os.path.join("agent-test-04", "b-kept.txt") + ': "bravo"', shown)

    def test_the_users_own_files_beside_it_are_not_sent(self):
        """note.txt saved right in Documents: the starts of the user's own files there went to Gemini, and note.txt didn't."""
        import tempfile
        root, before = tempfile.mkdtemp(), time.time() - 3600
        os.makedirs(os.path.join(root, "Bank"))
        old = [f"diary {n:02}.txt" for n in range(60)] + [os.path.join("Bank", "account.txt"), "todo.txt", "plan.txt"]
        for name in old:
            with open(os.path.join(root, name), "w") as f:
                f.write("private words")
            os.utime(os.path.join(root, name), (before, before))
        os.utime(os.path.join(root, "Bank"), (before, before))
        os.makedirs(os.path.join(root, "trip"))
        for name in ("note.txt", os.path.join("trip", "list.txt")):
            with open(os.path.join(root, name), "w") as f:
                f.write("milk")
        task = live_mode.Task("put milk in note.txt, and what's in todo.txt too", lambda *a, **k: None)
        task.places_of, task.places, task.story_began = task.done, [os.path.join(root, "note.txt")], time.time()
        task.typed_names.add("plan.txt")
        with patch.object(agent, "known_folders", return_value={"Documents": root}), \
             patch.object(os.path, "getctime", side_effect=os.path.getmtime):  # when it was made, on Windows only
            shown = task.files_now()
        for name, there in (("note.txt", '"milk"'), (os.path.join("trip", "list.txt"), '"milk"'), ("todo.txt", '"private words"'), ("plan.txt", '"private words"')):
            self.assertIn(os.path.join(os.path.basename(root), name) + ": " + there, shown)
        self.assertNotIn("diary", shown)
        self.assertNotIn("Bank", shown)
        self.assertIn("60 the user already had there", shown)

    def test_nothing_saved_nothing_shown(self):
        task = live_mode.Task("open youtube", lambda *a, **k: None)
        self.assertEqual(task.files_now(), "")


class EnterOnlyOnWhatWasClicked(unittest.TestCase):
    """In a file list, Enter opens whatever is selected: only what this task clicked there, or just made."""

    def _enter(self, selected, picked_here=False, typed=()):
        task = live_mode.Task("open the inbox folder", lambda *a, **k: None)
        task.hwnd = 5
        task.picked = (5, "agent-test-04 - File Explorer") if picked_here else None
        task.typed_names.update(typed)
        with patch.object(live_mode.ui_tree, "selected_now", return_value=selected), patch.object(agent, "log_line"), \
             patch.object(task, "title", return_value="agent-test-04 - File Explorer"), \
             patch.object(live_mode, "program_of", return_value="explorer.exe"):
            return task.not_clicked_here()

    def test_the_folder_explorer_selected_by_itself_is_refused(self):
        self.assertIn("Double-click the one you mean", self._enter(["inbox"]))

    def test_clicked_made_or_nothing_selected_goes(self):
        self.assertEqual(self._enter(["inbox"], picked_here=True), "")
        self.assertEqual(self._enter(["agent-test-04"], typed={"agent-test-04"}), "")
        self.assertEqual(self._enter(None), "")   # the focus is in a rename box or a dialog


class StepsAndFinishedFilesStayWhole(unittest.TestCase):
    """A step with keys and text is refused, not half done; a file this task saved isn't selected all and replaced;
    short file texts are spelled out for the look-over."""

    def test_a_step_with_keys_and_text_is_refused(self):
        task = live_mode.Task("make the files", lambda *a, **k: None)
        with patch.object(task, "act") as act:
            result = task.keyboard([{"keys": "ctrl+n"}, {"text": "alpha", "keys": "ctrl+shift+v"}])
        self.assertIn("step 2 has both keys and text", result["error"])
        act.assert_not_called()

    def test_select_all_in_a_finished_file_is_refused(self):
        task = live_mode.Task("make the files", lambda *a, **k: None)
        task.hwnd = 5
        with patch.object(task, "saved_document", return_value="a.txt"), patch.object(task, "foreign_text", return_value=False), \
             patch.object(agent, "log_line"), patch.object(agent, "press_keys") as pressing:
            result = task.keys("a.txt - Notepad", "ctrl+a", None)
        self.assertIn("replace the whole file", result["error"])
        pressing.assert_not_called()
        with patch.object(task, "saved_document", return_value="a.txt"), patch.object(task, "foreign_text", return_value=False), \
             patch.object(agent, "log_line"), patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}) as pressing, \
             patch.object(live_mode, "point_at"), patch.object(live_mode, "point_at_focus", return_value=True):
            self.assertTrue(task.keys("a.txt - Notepad", "ctrl+a", None)["ok"])
        pressing.assert_called_once()                                    # asked again on purpose: it goes

    def test_short_texts_are_spelled(self):
        import tempfile
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "t", "inbox"))
        with open(os.path.join(root, "t", "inbox", "a.txt"), "w") as f:
            f.write("alpha")
        task = live_mode.Task("x", lambda *a, **k: None)
        task.places_of, task.places = task.done, [os.path.join(root, "t", "inbox", "a.txt")]
        with patch.object(agent, "known_folders", return_value={"Documents": root}):
            self.assertIn('"alpha" (spelled a-l-p-h-a)', task.files_now())


class TestFourRunsMadeRight(unittest.TestCase):
    """Mistakes from the test 4 runs, caught for every app: a folder named like a file, a document saved under the
    name Notepad offered, an answer naming files that aren't there, a Save window's alt key, and screen work sent to
    the slow thinking session."""

    def test_a_folder_named_like_a_file_is_refused_once(self):
        task = live_mode.Task("make a.txt in inbox", lambda *a, **k: None)
        with patch.object(task, "act") as act, patch.object(agent, "log_line"):
            result = task.keyboard([{"keys": "ctrl+shift+n"}, {"text": "a.txt"}, {"keys": "enter"}])
        self.assertIn("makes a FOLDER", result["error"])
        act.assert_not_called()
        with patch.object(task, "act", return_value={"ok": True}) as act, patch.object(task, "ready", return_value=""):
            task.keyboard([{"keys": "ctrl+shift+n"}, {"text": "a.txt"}, {"keys": "enter"}])
        self.assertEqual(act.call_count, 3)                              # asked again on purpose: it goes

    def test_a_folder_name_without_a_file_type_goes(self):
        task = live_mode.Task("make inbox", lambda *a, **k: None)
        with patch.object(task, "act", return_value={"ok": True}) as act, patch.object(task, "ready", return_value=""):
            self.assertTrue(task.keyboard([{"keys": "ctrl+shift+n"}, {"text": "inbox"}, {"keys": "enter"}])["ok"])
        self.assertEqual(act.call_count, 3)

    def test_a_document_saved_with_the_offered_name_is_finished(self):
        task = live_mode.Task("make the files", lambda *a, **k: None)
        task.hwnd = 5
        task.saved_windows.add(5)
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": "bravo.txt - Notepad"}), \
             patch.object(live_mode.ui_tree, "focus_info", return_value={"name": "Text editor"}), \
             patch.object(live_mode.desktop_apps, "focus_is_document", return_value=True), \
             patch.object(live_mode.desktop_apps, "control_text", return_value="bravo"):
            self.assertEqual(task.saved_document(), "bravo.txt")
        with patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": "*bravo.txt - Notepad"}):
            self.assertEqual(task.saved_document(), "")                  # changed since: still being written

    def _claims(self, reply, files, typed=("b-kept.txt",)):
        import tempfile
        root = tempfile.mkdtemp()
        for part in files:
            os.makedirs(os.path.dirname(os.path.join(root, "t", part)), exist_ok=True)
            open(os.path.join(root, "t", part), "w").close()
        task = live_mode.Task("rename b.txt to b-kept.txt", lambda *a, **k: None)
        task.places_of, task.places = task.done, [os.path.join(root, "t", "inbox", "x.txt")]
        task.typed_names.update(typed)
        with patch.object(agent, "known_folders", return_value={"Documents": root}), patch.object(agent, "log_line"):
            return task.claimed_missing(reply)

    def test_an_answer_naming_a_file_that_isnt_there_is_held(self):
        said = self._claims("Renamed b.txt to b-kept.txt.", ["inbox/bravo.txt"])
        self.assertIn("'b-kept.txt'", said)
        self.assertNotIn("'b.txt'", said)                                # meant to be gone

    def test_an_answer_whose_files_are_there_goes(self):
        self.assertEqual(self._claims("Renamed b.txt to b-kept.txt.", ["inbox/b-kept.txt"]), "")

    def test_alt_and_a_letter_in_a_save_window_is_ready_at_once(self):
        task = live_mode.Task("save it", lambda *a, **k: None)
        task.hwnd = 7
        with patch.object(live_mode, "front_window", return_value=7), patch.object(task, "in_document", return_value=False), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=True), patch.object(task, "state") as state:
            began = time.time()
            self.assertEqual(task.ready(("x",), {"keys": "alt+n"}, {"text": "a.txt"}, {7}), "")
        self.assertLess(time.time() - began, 0.2)
        state.assert_not_called()

    def test_screen_work_is_kept_from_the_thinking_session(self):
        self.assertIn("never for steps on the screen", live_mode.THINK["description"])
        self.assertIn("you just do now yourself, without think", live_mode.SPLIT_BEFORE)


class NamesAreTypedOnceAndFinished(unittest.TestCase):
    """A name typed after ctrl+shift+n or F2 gets its Enter; typed again into the same open box it isn't doubled; a
    doubled name this task made is still its own; ctrl+n that moved nothing is pressed once more."""

    def setUp(self):  # not the window really in front: Documents was open there, with an agent-test-04 in it
        front = patch.object(live_mode.Task, "folder_taken", return_value="")
        front.start()
        self.addCleanup(front.stop)

    def test_a_name_after_ctrl_shift_n_gets_its_enter(self):
        task = live_mode.Task("make agent-test-04", lambda *a, **k: None)
        with patch.object(task, "act", return_value={"ok": True}) as act, patch.object(task, "ready", return_value=""):
            task.keyboard([{"keys": "ctrl+shift+n"}, {"text": "agent-test-04"}])
        self.assertEqual(act.call_args_list[1][0], ("type_text", {"text": "agent-test-04", "enter": True}))

    def test_an_enter_step_after_the_name_isnt_doubled(self):
        task = live_mode.Task("make inbox", lambda *a, **k: None)
        with patch.object(task, "act", return_value={"ok": True}) as act, patch.object(task, "ready", return_value=""):
            task.keyboard([{"keys": "ctrl+shift+n"}, {"text": "inbox"}, {"keys": "enter"}])
        self.assertEqual(act.call_args_list[1][0], ("type_text", {"text": "inbox", "enter": False}))

    def test_same_name(self):
        self.assertTrue(live_mode.same_name("agent-test-04", "agent-test-04"))
        self.assertTrue(live_mode.same_name("index", "index.txt"))
        self.assertFalse(live_mode.same_name("New folder", "inbox"))
        self.assertFalse(live_mode.same_name("", "inbox"))

    def test_a_doubled_name_this_task_typed_is_its_own(self):
        task = live_mode.Task("make agent-test-04", lambda *a, **k: None)
        task.typed_names.add("agent-test-04")
        self.assertTrue(task.ours_to_rename("agent-test-04agent-test-04"))
        self.assertFalse(task.ours_to_rename("agent-test-02"))

    def test_ctrl_n_that_moved_nothing_is_pressed_once_more(self):
        task = live_mode.Task("write it", lambda *a, **k: None)
        task.hwnd = 7
        same = (7, "a.txt - Notepad", "Text editor", (0, 0, 1, 1), 50030)
        with patch.object(live_mode, "front_window", return_value=7), patch.object(task, "state", return_value=same), \
             patch.object(task, "in_document", return_value=False), patch.object(task, "title", return_value="a.txt - Notepad"), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=True), \
             patch.object(live_mode.desktop_apps, "focus_is_document", return_value=True), \
             patch.object(live_mode.desktop_apps, "control_text", return_value="alpha"), \
             patch.object(task, "act", return_value={"ok": True}) as act, patch.object(agent, "log_line"), \
             patch.object(live_mode, "STEP_OPENS", 0.1):
            task.ready(same, {"keys": "ctrl+n"}, {"text": "bravo"}, {7})
        self.assertEqual(act.call_args_list, [unittest.mock.call("press_keys", {"keys": "ctrl+n"})])


class AMessageThatTookTheKeyIsClosed(unittest.TestCase):
    """Notepad's "Cannot find c.txt" came up just after ctrl+n and took it: closed, and ctrl+n goes again."""

    def test_ctrl_n_taken_by_a_message_is_pressed_again(self):
        task = live_mode.Task("write it", lambda *a, **k: None)
        task.hwnd = 5
        message, new_tab = (9, "Notepad", "OK", (1, 1, 2, 2), live_mode.BUTTON), (5, "Untitled - Notepad", "Text editor", (0, 0, 5, 5), 50030)
        now = [message]

        def press(name, args):
            now[0] = new_tab
            return {"ok": True}
        with patch.object(live_mode, "front_window", side_effect=lambda: now[0][0]), patch.object(task, "keys_go_to"), \
             patch.object(task, "state", side_effect=lambda: now[0]), patch.object(task, "in_document", return_value=False), \
             patch.object(task, "title", return_value="Notepad"), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", side_effect=lambda: now[0] is new_tab), \
             patch.object(task, "clear_notice", return_value="Cannot find the c.txt file.") as notice, \
             patch.object(task, "act", side_effect=press) as act, patch.object(agent, "log_line"), \
             patch.multiple(live_mode, STEP_OPENS=0.2, STEP_LOOK=0.001):
            self.assertEqual(task.ready((5, "c.txt - Notepad", "Text editor", (0, 0, 5, 5), 50030), {"keys": "ctrl+n"}, {"text": "alpha"}, {5}), "")
        notice.assert_called_once()
        self.assertEqual(act.call_args_list, [unittest.mock.call("press_keys", {"keys": "ctrl+n"})])


class SavingOnlyIntoAFolderThatIsThere(unittest.TestCase):
    """A whole path typed in a Save window whose folder doesn't exist is refused before Windows says so."""

    def _type(self, path, isdir):
        task = live_mode.Task("save a.txt in inbox", lambda *a, **k: None)
        task.hwnd = 6
        with patch.object(live_mode.os.path, "isdir", side_effect=isdir), patch.object(agent, "log_line"), \
             patch.object(task, "saved_document", return_value=""), patch.object(task, "foreign_text", return_value=False), \
             patch.object(agent, "type_in_window", return_value={"ok": True}) as typed, \
             patch.object(live_mode, "point_at_focus"), patch.object(live_mode, "program_of", return_value="notepad.exe"), \
             patch.object(task, "where", return_value="Save as"), patch.object(live_mode, "front_window", return_value=6), \
             patch.object(live_mode, "usable", return_value=True):
            return task.act("type_text", {"text": path}), typed.called

    def test_a_missing_folder_is_refused(self):
        result, typed = self._type("C:\\Docs\\agent-test-04\\inbox\\a.txt", lambda p: False)
        self.assertIn("doesn't exist yet", result.get("error", ""))
        self.assertFalse(typed)

    def test_the_answer_check_skips_files_it_says_werent_saved(self):
        import tempfile
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "t", "inbox"))
        task = live_mode.Task("make b.txt", lambda *a, **k: None)
        task.places_of, task.places = task.done, [os.path.join(root, "t", "inbox", "a.txt")]
        with patch.object(agent, "known_folders", return_value={"Documents": root}), patch.object(agent, "log_line"):
            self.assertEqual(task.claimed_missing("I was unable to save 'b.txt'."), "")


class FoldersGoWhereTheRequestSays(unittest.TestCase):
    """Documents\\agent-test-05 asked, Pictures\\agent-test-05 made (Paint's Save window opened in Pictures)."""

    def setUp(self):
        import tempfile
        self.root = tempfile.mkdtemp()
        self.docs, self.pics = os.path.join(self.root, "Documents"), os.path.join(self.root, "Pictures")
        os.makedirs(os.path.join(self.pics, "agent-test-05"))
        open(os.path.join(self.pics, "agent-test-05", "shapes.png"), "w").close()
        self.start = patch.object(agent, "known_folders", return_value={"Documents": self.docs, "Pictures": self.pics})
        self.start.start()
        self.addCleanup(self.start.stop)
        self.task = live_mode.Task("Make a folder Documents\\agent-test-05 and save the image there as shapes.png", lambda *a, **k: None)

    def test_making_it_in_the_wrong_save_window_folder_is_refused(self):
        with patch.object(self.task, "title", return_value="Save as"), patch.object(live_mode.file_dialog, "folder", return_value="Pictures"), \
             patch.object(agent, "log_line"), patch.object(self.task, "act") as act:
            result = self.task.keyboard([{"keys": "ctrl+shift+n"}, {"text": "agent-test-05", "enter": True}])
        self.assertIn("this Save window shows", result["error"])
        act.assert_not_called()

    def test_making_it_in_the_right_folder_goes(self):
        with patch.object(self.task, "title", return_value="Save as"), patch.object(live_mode.file_dialog, "folder", return_value="Documents"):
            self.assertEqual(self.task.folder_here("agent-test-05"), "")

    def test_saved_under_another_known_folder_is_held(self):
        self.task.places_of, self.task.places = self.task.done, [os.path.join(self.pics, "agent-test-05", "shapes.png")]
        with patch.object(agent, "log_line"):
            said = self.task.wrong_place()
        self.assertIn(os.path.join(self.docs, "agent-test-05"), said)


class AClickThatRepaintsThePictureIsSaid(unittest.TestCase):
    """Paint's fill bucket clicked on the empty canvas turned the whole background blue: said at once, with ctrl+z."""

    def _click(self, after_value):
        task = live_mode.Task("draw", lambda *a, **k: None)
        task.hwnd, task.marks_for, task.canvas = 5, 5, (100, 100, 600, 600)
        looks = [bytes([250]) * live_mode.LOOK_WIDTH * 100, bytes([after_value]) * live_mode.LOOK_WIDTH * 100]
        with patch.object(task, "area_look", side_effect=lambda area: looks.pop(0)), patch.object(task, "click", return_value={"ok": True}), \
             patch.object(task, "where", return_value="Untitled - Paint"), patch.object(agent, "log_line"), \
             patch.object(task, "clear_notice", return_value=""), patch.object(task, "keys_go_to"), \
             patch.object(live_mode, "front_window", return_value=5), patch.object(live_mode, "usable", return_value=True):
            return task.act("click", {"x": 300, "y": 300, "name": "canvas"})

    def test_most_of_the_picture_changing_is_said(self):
        self.assertIn("ctrl+z", self._click(90).get("note", ""))

    def test_a_small_change_says_nothing(self):
        self.assertNotIn("note", self._click(250))

    def test_a_toolbar_click_isnt_looked_at(self):
        task = live_mode.Task("draw", lambda *a, **k: None)
        task.hwnd, task.marks_for, task.canvas = 5, 5, (100, 100, 600, 600)
        with patch.object(task, "area_look") as look, patch.object(task, "click", return_value={"ok": True}), \
             patch.object(task, "where", return_value="Untitled - Paint"), patch.object(agent, "log_line"), \
             patch.object(task, "clear_notice", return_value=""), patch.object(task, "keys_go_to"), \
             patch.object(live_mode, "front_window", return_value=5), patch.object(live_mode, "usable", return_value=True):
            task.act("click", {"x": 900, "y": 50, "name": "Oval"})
        look.assert_not_called()


class AnAppThatOpensOnAnOldFileSaysSo(unittest.TestCase):
    """Paint came back on the last picture, blue background and all: open_app says so, and that ctrl+n starts anew."""

    def _open(self, title, program="mspaint.exe"):
        task = live_mode.Task("open paint and start a new image", lambda *a, **k: None)
        with patch.object(agent, "open_app", return_value={"ok": True, "window": title}), \
             patch.object(live_mode.desktop_apps, "find", return_value=5), patch.object(live_mode, "point_at"), \
             patch.object(live_mode.desktop_apps, "describe", return_value={"title": title}), \
             patch.object(live_mode, "usable", return_value=True), patch.object(live_mode, "program_of", return_value=program):
            return task.act("open_app", {"name": "Paint"})

    def test_an_old_picture_is_said(self):
        self.assertIn("press ctrl+n first", self._open("shapes - Paint").get("note", ""))
        self.assertIn("press ctrl+n first", self._open("dims.txt - Notepad", "notepad.exe").get("note", ""))

    def test_a_new_one_says_nothing(self):
        self.assertNotIn("note", self._open("Untitled - Paint"))
        self.assertNotIn("note", self._open("Calculator", "calculatorapp.exe"))


class AFolderThatIsThereIsntMadeAgain(unittest.TestCase):
    """Test 5 made agent-test-05 again in Documents and Windows asked to merge: refused before typing, with what to do."""

    def setUp(self):
        self.docs = tempfile.mkdtemp()
        os.mkdir(os.path.join(self.docs, "agent-test-05"))
        self.task = live_mode.Task("make a folder Documents\\agent-test-05", lambda *a, **k: None)
        self.task.hwnd, self.task.new_folder_at = 5, time.time()
        self.addCleanup(shutil.rmtree, self.docs, True)

    def _type(self, name):
        title = os.path.basename(self.docs) + " - File Explorer"
        with patch.object(self.task, "title", return_value=title), patch.object(live_mode, "program_of", return_value="explorer.exe"), \
             patch.object(agent, "known_folders", return_value={"Documents": self.docs}), patch.object(agent, "log_line"):
            return self.task.folder_taken(name)

    def test_a_name_that_is_there_is_refused(self):
        self.assertIn("ask to merge", self._type("agent-test-05"))

    def test_a_new_name_is_fine(self):
        self.assertEqual("", self._type("agent-test-06"))


class TheLookOverSaysWhichWindow(unittest.TestCase):
    """'agent-test-05' typed as a folder's name was taken for the picture's text: the look-over names each window."""

    def test_each_window_is_named_when_it_changes(self):
        task = live_mode.Task("draw", lambda *a, **k: None)
        titles = iter(["Untitled - Paint", "Untitled - Paint", "Documents - File Explorer"])
        with patch.object(task, "title", side_effect=lambda: next(titles)):
            task.tell_story("click", {"name": "Oval"}, True)
            task.tell_story("drag", {"x": 1, "y": 1, "to_x": 2, "to_y": 2}, True)
            task.tell_story("type_text", {"text": "agent-test-05"}, True)
        self.assertTrue(task.story[0].startswith("[in Paint]"))
        self.assertFalse(task.story[1].startswith("[in"))
        self.assertTrue(task.story[2].startswith("[in File Explorer]"))


class AnOldFileIsntChangedFirst(unittest.TestCase):
    """Told Paint showed 'shapes', Gemini saved the old picture at once: the first change there is held once."""

    def _act(self, task, name, args, title="shapes - Paint"):
        with patch.object(task, "title", return_value=title), patch.object(live_mode, "usable", return_value=True), \
             patch.object(live_mode.desktop_apps.user32, "IsWindow", return_value=True), patch.object(agent, "log_line"), \
             patch.object(task, "back_from_closed", return_value=False), patch.object(task, "typed_already", return_value=0), \
             patch.object(task, "keyboard", return_value={"ok": True}), patch.object(task, "where", return_value=title), \
             patch.object(task, "clear_notice", return_value=""), patch.object(task, "keys_go_to"), \
             patch.object(live_mode, "front_window", return_value=5):
            return task.act(name, args)

    def test_held_once_then_goes(self):
        task = live_mode.Task("draw", lambda *a, **k: None)
        task.hwnd, task.old_doc, task.old_doc_told = 5, 5, False
        self.assertIn("ctrl+n first", self._act(task, "press_keys", {"keys": "ctrl+shift+s"}).get("error", ""))
        self.assertNotIn("ctrl+n first", str(self._act(task, "press_keys", {"keys": "ctrl+shift+s"}).get("error", "")))

    def test_ctrl_n_isnt_held(self):
        task = live_mode.Task("draw", lambda *a, **k: None)
        task.hwnd, task.old_doc, task.old_doc_told = 5, 5, False
        self.assertNotIn("ctrl+n first", str(self._act(task, "press_keys", {"keys": "ctrl+n"}).get("error", "")))
        self.assertIsNone(task.old_doc)


class APictureIsTheTypeItsNameSays(unittest.TestCase):
    """shapes.png was a HEIF file inside: held once at done."""

    def test_a_png_that_isnt_one_is_said(self):
        top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, top, True)
        with open(os.path.join(top, "shapes.png"), "wb") as f:
            f.write(b"\x00\x00\x00 ftypmif1")
        with open(os.path.join(top, "ok.png"), "wb") as f:
            f.write(b"\x89PNG\r\n")
        task = live_mode.Task("draw", lambda *a, **k: None)
        task.places_of = task.done
        with patch.object(task, "work_roots", return_value=[top]), patch.object(agent, "log_line"):
            said = task.wrong_types()
            self.assertIn("shapes.png'", said)
            self.assertNotIn("ok.png", said)
            self.assertEqual("", task.wrong_types())  # not saved again since: not told again


class ADragIsJudgedWhereItWas(unittest.TestCase):
    """The whole-window look kept one pixel in eleven and a thin ellipse fell between them: the drag's own area is looked
    at sharply instead."""

    def test_only_the_dragged_area_is_looked_at(self):
        task = live_mode.Task("draw", lambda *a, **k: None)
        task.hwnd, seen = 5, []
        with patch.object(live_mode.desktop_apps, "screen_point", side_effect=lambda h, x, y: (x, y)), \
             patch.object(agent, "window_sample", side_effect=lambda h, w, rect=None: seen.append((w, rect)) or b"x"):
            task.drag_look(((530, 580), (580, 650)))
        self.assertEqual(seen, [(live_mode.DRAG_LOOK_WIDTH, (520, 570, 70, 90))])


class TheListSaysWhatIsTicked(unittest.TestCase):
    """Paint's 'Maintain aspect ratio' was clicked on and off again: the list now says ticked or not, chosen or not."""

    def test_states_are_shown(self):
        chosen = [(1, {"kind": "checkbox", "name": "Maintain aspect ratio", "x": 10, "y": 10, "on": True}),
                  (2, {"kind": "radio", "name": "Pixels", "x": 10, "y": 300, "on": False}),
                  (3, {"kind": "button", "name": "OK", "x": 10, "y": 600})]
        lines = live_mode.list_lines(chosen)
        self.assertTrue(lines[0].endswith("(ticked)"))
        self.assertTrue(lines[1].endswith("(not chosen)"))
        self.assertTrue(lines[2].endswith("at 10,600"))


class APathIsntAFoldersName(unittest.TestCase):
    """ctrl+shift+n then 'C:\\Users\\sahar\\Documents\\agent-test-05' made 'CUserssaharDocumentsagent-test-05' in Pictures."""

    def test_keyboard_refuses_a_path_after_ctrl_shift_n(self):
        task = live_mode.Task("make a folder", lambda *a, **k: None)
        task.hwnd = 5
        with patch.object(task, "title", return_value="Save as"), patch.object(agent, "log_line"):
            result = task.keyboard([{"keys": "ctrl+shift+n"}, {"text": "C:\\Users\\me\\Documents\\agent-test-05"}, {"enter": True}])
        self.assertIn("is a path", result.get("error", ""))

    def test_only_the_typing_right_after_names_it(self):
        task = live_mode.Task("make a folder", lambda *a, **k: None)
        task.hwnd, task.new_folder_at = 5, time.time()
        with patch.object(task, "click", return_value={"ok": True}), patch.object(task, "where", return_value="Save as"), \
             patch.object(task, "clear_notice", return_value=""), patch.object(task, "keys_go_to"), \
             patch.object(live_mode, "front_window", return_value=5), patch.object(live_mode, "usable", return_value=True), \
             patch.object(task, "back_from_closed", return_value=False), patch.object(agent, "log_line"):
            task.act("click", {"name": "File name:"})
        self.assertEqual(task.new_folder_at, 0)


class OnlyThisTasksPicturesAreChecked(unittest.TestCase):
    """An old shapes.png in Pictures was taken for this task's and 'fixed' into an extra file."""

    def test_an_older_picture_isnt_looked_at(self):
        top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, top, True)
        old = os.path.join(top, "shapes.png")
        with open(old, "wb") as f:
            f.write(b"\x00\x00\x00 ftypmif1")
        os.utime(old, (time.time() - 600, time.time() - 600))
        task = live_mode.Task("draw", lambda *a, **k: None)
        task.places_of, task.story_began = task.done, time.time()
        with patch.object(task, "work_roots", return_value=[top]), patch.object(agent, "log_line"):
            self.assertEqual("", task.wrong_types())


class SaveAsTypeMatchesTheName(unittest.TestCase):
    """Paint kept the last type: shapes.png was saved as HEIF, then BMP. The name is checked against 'Save as type'."""

    def _task(self, shown):
        task = live_mode.Task("save it as shapes.png", lambda *a, **k: None)
        task.hwnd = task.marks_for = 5
        task.marks = [{28: {"kind": "combobox", "name": "Save as type:", "value": shown, "x": 1, "y": 1}}]
        return task

    def test_another_type_is_refused(self):
        with patch.object(agent, "log_line"):
            said = self._task("Bitmap (*.bmp;*.dib)").save_type_wrong("shapes.png")
        self.assertIn("number 28", said)
        self.assertIn(".png", said)

    def test_the_right_type_or_no_extension_goes(self):
        self.assertEqual("", self._task("PNG (*.png)").save_type_wrong("shapes.png"))
        self.assertEqual("", self._task("Bitmap (*.bmp)").save_type_wrong("shapes"))
        self.assertEqual("", self._task("All files (*.*)").save_type_wrong("shapes.png"))

    def test_keyboard_in_a_save_window_is_checked(self):
        task = self._task("JPEG (*.jpg;*.jpeg)")
        with patch.object(task, "title", return_value="Save as"), patch.object(agent, "log_line"):
            result = task.keyboard([{"text": "shapes.png", "enter": True}])
        self.assertIn("Save as type", result.get("error", ""))


class TheListOfFileTypes(unittest.TestCase):
    """Real: Paint's Save window stood on its own project files, a .png name was refused, and six steps with the mouse and the keys couldn't change it: 12 s. The windows of a Save
    window are made up here, in several languages; only what it's told by Windows' own messages counts."""
    NAMES, NAME_BOX, TYPES, PANE = 11, 12, 13, 9
    SHOWN = (["Projekt (*.proj)", "PNG (*.png)", "JPEG (*.jpg;*.jpeg)", "Alle Dateien (*.*)"], ["テキスト文書 (*.txt)", "すべてのファイル (*.*)"], ["Mapa de bits (*.bmp;*.dib)", "Mapa de bits de 24 bits (*.bmp)"])

    def window(self, lines, now=0, takes=True):
        self.now, self.told = now, []

        def send(hwnd, message, wparam=0, lparam=0):
            d = live_mode.file_dialog
            rows = lines if hwnd == self.TYPES else ["old name"]
            if message == d.CB_GETCOUNT:
                return len(rows)
            if message == d.CB_GETCURSEL:
                return self.now
            if message == d.CB_GETLBTEXTLEN:
                return len(rows[wparam])
            if message == d.CB_GETLBTEXT:
                ctypes.memmove(lparam, ctypes.create_unicode_buffer(rows[wparam]), (len(rows[wparam]) + 1) * ctypes.sizeof(ctypes.c_wchar))
            if message == d.CB_SETCURSEL and takes:
                self.now = wparam
            if message == d.WM_COMMAND:
                self.told.append((hwnd, wparam >> 16, wparam & 0xFFFF, lparam))
            return 0
        user32 = types.SimpleNamespace(GetAncestor=lambda hwnd, _: self.NAMES if hwnd == self.NAME_BOX else self.PANE, GetDlgCtrlID=lambda hwnd: 1136)
        for name, value in (("send", send), ("user32", user32), ("save_name_box", lambda dialog: self.NAME_BOX), ("windows", lambda parent=None: [self.NAMES, self.NAME_BOX, self.TYPES]),
                            ("class_name", lambda hwnd: "Edit" if hwnd == self.NAME_BOX else "ComboBox")):
            on = patch.object(live_mode.file_dialog, name, value)
            on.start()
            self.addCleanup(on.stop)

    def test_it_is_set_to_what_the_name_ends_in(self):
        for lines, now, ending, then in ((self.SHOWN[0], 0, "png", 1), (self.SHOWN[0], 1, "jpeg", 2), (self.SHOWN[0], 0, "md", 3), (self.SHOWN[1], 0, "csv", 1), (self.SHOWN[2], 1, "dib", 0)):
            with self.subTest(ending):
                self.window(lines, now)
                self.assertEqual(live_mode.file_dialog.set_kind(5, ending), (lines[then], True))
                self.assertEqual(self.now, then)
                self.assertEqual(self.told, [(self.PANE, 1, 1136, self.TYPES), (self.PANE, 9, 1136, self.TYPES)])  # as after a click in the list

    def test_the_right_one_stays(self):
        for lines, now, ending in ((self.SHOWN[0], 1, "png"), (self.SHOWN[2], 1, "bmp"), (self.SHOWN[1], 1, "txt")):  # "all files" takes any name
            self.window(lines, now)
            self.assertEqual(live_mode.file_dialog.set_kind(5, ending), (lines[now], False))
            self.assertEqual((self.now, self.told), (now, []))

    def test_no_type_for_it_or_no_list(self):
        self.window(self.SHOWN[2])
        self.assertEqual(live_mode.file_dialog.set_kind(5, "2"), ("", False))  # "plan v1.2"
        self.window(["one", "two"])
        self.assertIsNone(live_mode.file_dialog.set_kind(5, "png"))
        self.window(self.SHOWN[0], takes=False)
        self.assertIsNone(live_mode.file_dialog.set_kind(5, "png"))  # it didn't take it: Gemini has to

    def test_a_name_is_typed_at_once(self):
        self.window(self.SHOWN[0])
        task = live_mode.Task("save it as shapes.png", lambda *a, **k: None)
        task.hwnd = 5
        with patch.object(agent, "log_line") as log:
            self.assertEqual(task.save_type_wrong("C:\\work\\shapes.png"), "")
        self.assertIn("PNG (*.png)", log.call_args[0][0])
        self.assertEqual(self.now, 1)


class ASaveWindowsOwnButton(unittest.TestCase):
    """Real: a card asked "Click Save?" for the new name that they had given themselves, because Gemini had called it a last step."""

    def test_saving_a_file_is_no_last_step(self):
        for title, own, clicked, saves, only in (("Save as", "&Save", "Save", True, True), ("Speichern unter", "&Speichern", "Speichern", True, True), ("Save as", "&Save", "Delete", True, False),
                                                 ("Open", "&Open", "Open", False, False), ("Report - Mail", "", "Send", False, False)):
            with self.subTest(title), patch.object(agent, "saves_file", return_value=saves), patch.object(agent.file_dialog, "text", return_value=own):
                self.assertEqual(agent.only_saves(title, 5, clicked), only)


class WhereTheOpenFileIs(unittest.TestCase):
    """Real: "save it next to the original" went to Documents: nothing on screen says where the original is."""

    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)

    def file(self, *parts):
        path = os.path.join(self.top, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as made:
            made.write(b"x")
        return path

    def link(self, name, path, when, wide=True):
        base, header = path.encode("latin-1", "replace") + b"\0", 0x24 if wide else 0x1C
        letters = path.encode("utf-16-le") + b"\0\0"
        place = struct.pack("<7I", header + len(base) + 1 + len(letters) + 2, header, 1, 0, header, 0, header + len(base)) + (
            struct.pack("<2I", header + len(base) + 1, header + len(base) + 1 + len(letters)) if wide else b"") + base + b"\0" + letters + b"\0\0"
        raw = struct.pack("<I16sI", 76, b"", 3).ljust(76, b"\0") + struct.pack("<H", 6) + b"abcdef" + place
        at = self.file("Recent", name + ".lnk")
        with open(at, "wb") as made:
            made.write(raw)
        os.utime(at, (when, when))

    def test_the_words_it_was_started_with(self):
        path = self.file("Überblick 2", "grund riss.png")
        with patch.object(live_mode.open_file, "started_with", return_value=f'"C:\\Apps\\paint.exe" "{path}"'), patch.object(live_mode.open_file, "lately", return_value="another"), \
             patch.object(live_mode.open_file, "paths_in", return_value=[path]):
            for title in ("grund riss - Paint", "*grund riss.png - Paint", "Grund Riss.png \u2013 Editor"):
                with patch.object(live_mode.open_file.desktop_keys, "title", return_value=title):
                    self.assertEqual(live_mode.open_file.behind(5), path)
            with patch.object(live_mode.open_file.desktop_keys, "title", return_value="other - Paint"):
                self.assertEqual(live_mode.open_file.behind(5), "another")

    def test_the_paths_in_a_command_line(self):
        for words, paths in (('"C:\\Apps\\paint.exe" "D:\\my plans\\a.png"', ["D:\\my plans\\a.png"]), ("C:\\Windows\\notepad.exe D:\\notes.txt", ["D:\\notes.txt"]),
                             ('"C:\\Apps\\app.exe" --type=x', []), ("", [])):
            self.assertEqual(list(dict.fromkeys(live_mode.open_file.paths_in(words))), paths)

    def test_the_newest_link_with_its_name(self):
        old, new = self.file("a", "plan.png"), self.file("b", "plan.png")
        gone = os.path.join(self.top, "c", "plan.png")
        self.link("plan.png", old, 1000), self.link("plan", new, 2000, wide=False), self.link("plan (2).png", gone, 4000), self.link("plan.txt", gone, 3000)
        self.assertEqual(live_mode.open_file.lately("plan", os.path.join(self.top, "Recent")), new)
        os.remove(new)
        self.assertEqual(live_mode.open_file.lately("plan", os.path.join(self.top, "Recent")), old)
        self.assertEqual(live_mode.open_file.lately("nothing", os.path.join(self.top, "Recent")), "")

    def test_it_is_told_with_the_save_windows_list(self):
        task = live_mode.Task("save a copy next to it", lambda *a, **k: None)
        task.hwnd = 5
        with patch.object(live_mode.open_file, "behind", return_value="D:\\plans\\a.png") as looked, patch.object(live_mode.file_dialog, "folder", return_value="Pictures"), \
             patch.object(live_mode.file_dialog, "owner", return_value=4):
            told = task.saves_beside() and task.saves_beside()
        self.assertEqual(looked.call_count, 1)
        self.assertIn("Pictures", told[0])
        self.assertIn("D:\\plans\\a.png", told[1])


class AWrongPictureIsToldAgainWhenSavedAgain(unittest.TestCase):
    def test_told_again_after_a_new_save(self):
        top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, top, True)
        path = os.path.join(top, "shapes.png")
        with open(path, "wb") as f:
            f.write(b"\x00\x00\x00 ftypmif1")
        task = live_mode.Task("draw", lambda *a, **k: None)
        task.places_of, task.story_began = task.done, time.time() - 5
        with patch.object(task, "work_roots", return_value=[top]), patch.object(agent, "log_line"):
            self.assertIn("shapes.png", task.wrong_types())
            self.assertEqual("", task.wrong_types())  # not saved since: not told again
            with open(path, "wb") as f:
                f.write(b"BM\x00\x00")
            os.utime(path, (time.time() + 2, time.time() + 2))
            self.assertIn("shapes.png", task.wrong_types())


class AnEarlierRequestIsntCarriedOn(unittest.TestCase):
    """'close all notepad windows' typed 'hello world' and opened dims.txt, both from earlier requests: held once."""

    def test_text_only_an_earlier_request_has(self):
        with patch.object(agent, "HISTORY", [("type hello world in notepad", "done"), ("write size ok in dims.txt", "done")]):
            self.assertTrue(live_mode.from_history("hello world", "close all notepad windows"))
            self.assertTrue(live_mode.from_history("dims.txt", "close all notepad windows"))
            self.assertFalse(live_mode.from_history("hello world", "type hello world again"))
            self.assertFalse(live_mode.from_history("abc", "close all notepad windows"))
            self.assertFalse(live_mode.from_history("goodbye", "close all notepad windows"))

    def test_held_once_then_goes(self):
        task = live_mode.Task("close all notepad windows", lambda *a, **k: None)
        task.hwnd = 5
        with patch.object(agent, "HISTORY", [("type hello world", "done")]), patch.object(agent, "log_line"), \
             patch.object(live_mode, "usable", return_value=True), patch.object(task, "back_from_closed", return_value=False), \
             patch.object(live_mode.desktop_apps.user32, "IsWindow", return_value=True), \
             patch.object(task, "typed_already", return_value=0), patch.object(task, "keyboard", return_value={"ok": True}):
            self.assertIn("earlier request", task.act("keyboard", {"steps": [{"text": "hello world"}]}).get("error", ""))
            self.assertNotIn("earlier request", str(task.act("keyboard", {"steps": [{"text": "hello world"}]}).get("error", "")))


def _part(name, box, kind="button"):
    return {"kind": kind, "name": name, "value": "", "rect": box, "part": True}


def _told(kind, name, box):
    return {"kind": kind, "name": name, "value": "", "rect": box}


class APartWithAClickOfItsOwn(unittest.TestCase):
    """A word or picture a page put a click on, without calling it a button, wasn't listed: Gemini aimed at it by eye."""

    def names(self, *items):
        return [(i["kind"], i["name"]) for i in ui_tree._filled(list(items)) if i["kind"] != "text"]

    def test_it_is_a_button_by_the_words_in_it(self):
        self.assertEqual([("button", "Sluiten")], self.names(_part("", (10, 10, 60, 30)), _told("text", "Sluiten", (12, 12, 58, 28))))
        self.assertEqual([("button", "Row 4 full")], self.names(_part("", (10, 10, 160, 30)), _told("text", "Row 4", (12, 12, 58, 28)), _told("text", "full", (62, 12, 98, 28))))
        self.assertEqual([("button", "Zoom in")], self.names(_part("Zoom in", (10, 10, 30, 30))))  # its own name, nothing in it

    def test_the_words_stay_listed_as_text(self):
        kept = ui_tree._filled([_part("", (10, 10, 60, 30)), _told("text", "Sluiten", (12, 12, 58, 28))])
        self.assertEqual(["button", "text"], [i["kind"] for i in kept])
        self.assertNotIn("part", kept[0])

    def test_only_the_innermost(self):
        # a panel that listens for clicks, and the word in it that closes it
        self.assertEqual([("button", "閉じる")], self.names(_part("", (0, 0, 300, 400)), _part("", (260, 5, 295, 25)), _told("text", "閉じる", (262, 7, 293, 23)), _told("text", "tips", (5, 50, 200, 70))))
        # one around a real button
        self.assertEqual([("button", "Save")], self.names(_part("", (0, 0, 300, 400)), _told("text", "All your changes", (5, 5, 200, 25)), _told("button", "Save", (5, 50, 80, 70))))

    def test_a_piece_of_a_page_isnt_one(self):
        self.assertEqual([], self.names(_part("", (0, 0, 600, 400)), *(_told("text", f"line {n} of a story that goes on", (5, 20 * n, 500, 20 * n + 15)) for n in range(9))))
        self.assertEqual([], self.names(_part("", (0, 0, 20, 20)), _told("text", "beside it", (30, 0, 90, 20))))  # nothing to call it by

    def test_not_twice_for_one_row(self):
        row = _told("listitem", "Miro 12:40", (0, 0, 300, 50))
        self.assertEqual([("listitem", "Miro 12:40")], self.names(row, _part("", (2, 2, 298, 48)), _told("text", "Miro", (5, 5, 60, 20)), _told("text", "12:40", (240, 5, 290, 20))))
        # the small cross in a row is something else than the row
        self.assertEqual([("listitem", "Milk"), ("button", "✕")], self.names(_told("listitem", "Milk", (0, 0, 300, 50)), _part("", (270, 10, 290, 30)), _told("text", "✕", (272, 12, 288, 28))))

    def item(self, kind, name="", *flags, box=(0, 0, 80, 20)):
        number = next(n for n, k in ui_tree.KINDS.items() if k == kind)
        with patch.object(ui_tree, "_number", side_effect=lambda e, prop: number if prop == ui_tree.CONTROL_TYPE else None), patch.object(ui_tree, "_bounds", return_value=box), \
             patch.object(ui_tree, "_text", side_effect=lambda e, prop: name if prop == ui_tree.NAME else ""), patch.object(ui_tree, "_flag", side_effect=lambda e, prop: prop in (ui_tree.ENABLED, *flags)):
            return ui_tree._item("element")

    def test_what_windows_says_decides(self):
        for kind in ("group", "pane", "text", "image", "listitem", "dataitem", "custom"):
            self.assertEqual("button", (self.item(kind, "", ui_tree.CAN_PRESS) or {}).get("kind"), kind)
            self.assertIsNone(self.item(kind), kind)  # no click of its own and no name: nothing
        self.assertEqual("listitem", self.item("listitem", "report.docx", ui_tree.CAN_PRESS)["kind"])  # a file stays one: it opens with two clicks
        self.assertEqual("text", self.item("text", "Close")["kind"])
        self.assertIsNone(self.item("group", "", ui_tree.CAN_PRESS, ui_tree.OFFSCREEN))
        self.assertIsNone(self.item("window", "", ui_tree.CAN_PRESS))
        self.assertEqual("textbox", self.item("group", "Reply", ui_tree.CAN_PRESS, ui_focus.TEXT_EDIT, ui_focus.TAKES_KEYS)["kind"])

    def test_a_long_page_of_them_costs_little(self):
        items = [_part("", (0, 0, 1000, 99999))]
        for n in range(1500):
            items += [_part("", (0, 60 * n, 900, 60 * n + 50)), _told("text", f"person {n}", (5, 60 * n + 5, 200, 60 * n + 45))]
        began = time.perf_counter()
        self.assertEqual(1500, sum(i["kind"] == "button" for i in ui_tree._filled(items)))
        self.assertLess(time.perf_counter() - began, 0.1)

    def test_a_large_picture_without_a_name_is_kept(self):
        """What a page draws by itself is a picture that nothing describes, for Windows."""
        self.assertEqual("drawing", self.item("image", box=(0, 0, 900, 500))["kind"])
        self.assertIsNone(self.item("image", box=(0, 0, 900, 100)))  # a banner
        self.assertIsNone(self.item("image", box=(0, 0, 32, 32)))  # an icon
        self.assertEqual("image", self.item("image", "Two hikers", box=(0, 0, 900, 500))["kind"])


class APageThatIsOnlyADrawing(unittest.TestCase):
    """ui_tree.drawn_part: which part of a web page is read off the screen, for Windows lists nothing of it."""

    PAGE = _told("document", "Anything", (0, 100, 1000, 900))

    def part(self, *items, at=None):
        with patch.object(ui_tree, "picture_at", return_value=at) as asked:
            found = ui_tree.drawn_part([self.PAGE, *items])
        self.asked = asked.call_count
        return found

    def test_a_game_that_fills_the_page(self):
        self.assertEqual(((0, 100, 1000, 900), 0), self.part(_told("drawing", "", (0, 100, 1000, 900))))
        self.assertEqual(((0, 100, 1000, 900), 0), self.part(_told("drawing", "", (-50, 60, 1050, 1400))))  # only what's in view
        self.assertEqual(0, self.asked)

    def test_a_board_among_a_few_buttons(self):
        buttons = [_told("button", f"Tool {n}", (900, 100 + 40 * n, 1000, 130 + 40 * n)) for n in range(5)]
        self.assertEqual(((100, 200, 800, 800), 5), self.part(_told("drawing", "", (100, 200, 800, 800)), *buttons))

    def test_one_that_isnt_listed_at_all(self):
        self.assertEqual(((0, 100, 1000, 900), 0), self.part(at=(0, 100, 1000, 900)))
        self.assertIsNone(self.part(at=None))  # a page still loading
        self.assertIsNone(self.part(_told("text", "Loading", (10, 110, 90, 130)), at=(0, 100, 1000, 900)))
        self.assertEqual(0, self.asked)  # words are there: nothing to ask about

    def test_a_bubble_over_it_isnt_part_of_it(self):
        """Real: the browser's own question over a page that's only a drawing (whether to translate it) had five buttons, so the page counted as one that lists what's in it, and none of its words were read."""
        bubble = [_told("tabitem", "One", (600, 120, 700, 140)), _told("button", "Close", (900, 120, 930, 140)), _told("text", "A question?", (610, 150, 800, 170))]
        for over, spot in ([(580, 90, 960, 260)], (500, 500)), ([(400, 90, 960, 640)], (250, 500)):  # the picture is asked for at a spot that the bubble doesn't cover
            with patch.object(ui_tree, "opened_over", return_value=over), patch.object(ui_tree, "picture_at", return_value=(0, 100, 1000, 900)) as asked:
                self.assertEqual(((0, 100, 1000, 900), 0), ui_tree.drawn_part([self.PAGE, *bubble], 7))
                self.assertEqual([spot], [tuple(c.args) for c in asked.call_args_list])
                self.assertIsNone(ui_tree.drawn_part([self.PAGE, *bubble, _told("text", "A story", (0, 700, 300, 720))], 7))  # the page has words of its own
        with patch.object(ui_tree, "opened_over", return_value=[]), patch.object(ui_tree, "picture_at", return_value=(0, 100, 1000, 900)):
            self.assertIsNone(ui_tree.drawn_part([self.PAGE, *bubble], 7))  # the page's own

    def test_an_ordinary_page_isnt_one(self):
        links = [_told("link", f"Story {n}", (10, 110 + 20 * n, 300, 125 + 20 * n)) for n in range(ui_tree.DRAWN_FEW + 1)]
        self.assertIsNone(self.part(_told("drawing", "", (300, 100, 1000, 900)), *links))
        self.assertIsNone(self.part(_told("drawing", "", (300, 300, 600, 500)), _told("text", "A story", (0, 100, 300, 120))))  # a picture in a text
        self.assertIsNone(self.part(_told("image", "Two hikers", (300, 300, 800, 700))))  # it has a name
        self.assertIsNone(self.part(_told("canvas", "Slide 2", (0, 100, 1000, 900))))  # Windows knows of that one
        self.assertIsNone(ui_tree.drawn_part([_told("drawing", "", (0, 0, 900, 900))]))  # not a page
        self.assertIsNone(ui_tree.drawn_part([]))

    def test_its_first_look_doesnt_wait_for_more(self):
        """Real: Chrome's list was asked for six times over 2.4 s, as if it was asleep: a drawing has nothing more to give."""
        items = [self.PAGE, _told("button", "Reload", (0, 0, 30, 30)), _told("drawing", "", (0, 100, 1000, 900))]
        with patch.object(ui_tree, "_once", return_value=items) as asked, patch.object(ui_tree, "WOKEN", set()), patch.object(ui_tree.time, "sleep") as slept:
            ui_tree.controls(4711)
        self.assertEqual((1, 0), (asked.call_count, slept.call_count))

    def test_a_picture_opened_by_itself_is_read_off_the_screen(self):
        """Real: two photos open in the browser listed nothing, took 2.4 s each to say so, and nobody read what's written on them."""
        with patch.object(ui_tree, "SILENT", {}), patch.object(ui_tree, "EMPTY", {}), patch.object(ui_tree, "WOKEN", set()), patch.object(ui_tree, "AWAKE", set()), patch.object(ui_tree, "ASKED_FIRST", {}), \
                patch.object(ui_tree, "_title", side_effect=lambda hwnd: titles[hwnd]), patch.object(ui_tree, "_process", return_value=9), patch.object(ui_tree, "picture_at", return_value=None), \
                patch.object(ui_tree.time, "sleep") as slept, patch.object(ui_tree, "_once", side_effect=lambda hwnd, wait: list(pages[hwnd])):
            titles, page = {1: "Photo.png", 2: "Post", 3: "Photo 2.png"}, _told("document", "", (0, 100, 1000, 900))
            pages = {1: [page], 2: [page, *(_told("link", f"Story {n}", (10, 300 + 20 * n, 300, 315 + 20 * n)) for n in range(20))], 3: [page]}
            ui_tree.controls(1)
            self.assertEqual(ui_tree.WAKE_TRIES, slept.call_count)  # nothing told yet whether its program answers at all
            self.assertEqual(((0, 100, 1000, 900), 0), ui_tree.drawn_part(ui_tree.controls(1), 1))
            ui_tree.controls(2)
            slept.reset_mock()
            ui_tree.controls(3)
            self.assertEqual(2, slept.call_count)
            self.assertEqual(((0, 100, 1000, 900), 0), ui_tree.drawn_part([page], 3))
            titles[3], pages[2] = "Another page", [page]  # both went on to another page: it may still be loading
            self.assertIsNone(ui_tree.drawn_part(ui_tree.controls(3), 3))
            self.assertIsNone(ui_tree.drawn_part(ui_tree.controls(2), 2))
            ui_tree.EMPTY[2] = "Post", time.time() - 1
            self.assertEqual(((0, 100, 1000, 900), 0), ui_tree.drawn_part(ui_tree.controls(2), 2))
            self.assertIsNone(ui_tree.drawn_part(pages[2] + [_told("text", "Loading", (10, 110, 90, 130))], 2))


class TheSameNumbersMeanTheSamePicture(unittest.TestCase):
    """Task.closeup_spot. Real: asked for the spot in a close-up of a page's close button, Gemini gave the very numbers it had guessed on the whole frame, the right ones; read as a spot in the
    close-up they ended up beside the button, twice."""

    def spot(self, x, y, first=(812, 214), **more):
        task = live_mode.Task.__new__(live_mode.Task)
        task.closeup, task.closeup_from = (700, 100, 900, 300), first
        return task.closeup_spot({"closeup_x": x, "closeup_y": y, **more})

    def test_the_first_guess_once_more(self):
        self.assertEqual((812, 214), self.spot(812, 214))
        self.assertEqual((812, 214), self.spot(810, 216))

    def test_any_other_numbers_are_in_the_close_up(self):
        self.assertEqual((800, 200), self.spot(500, 500))
        self.assertEqual((862, 242), self.spot(812, 714))
        self.assertEqual((860, 242), self.spot(800, 714))
        self.assertEqual((800, 200), self.spot(500, 500, first=(500, 500)))  # the middle of both
        self.assertEqual((862, 142), self.spot(812, 214, mark=3))  # a number was picked: the numbers are only what goes with it
        self.assertEqual((862, 142), self.spot(812, 214, first=None))

    def test_nothing_without_a_close_up(self):
        task = live_mode.Task.__new__(live_mode.Task)
        task.closeup, task.closeup_from = None, (812, 214)
        self.assertIsNone(task.closeup_spot({"closeup_x": 812, "closeup_y": 214}))


class AClickThatTookBefore(unittest.TestCase):
    """Task.took_before. Real: "Today" on a board of orders showed "Loading today" for 3 s. Told that the click did nothing, it was clicked again and again, by eye and with a close-up each time."""

    def setUp(self):
        self.window = "Orders"
        self.task = live_mode.Task.__new__(live_mode.Task)
        self.task.hwnd, self.task.done, self.task.missed, self.task.doubted = 7, [], set(), set()
        for p in (patch.object(live_mode.Task, "title", side_effect=lambda *a: self.window), patch.object(agent, "log_line")):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(setattr, agent.TASK, "judged", None)

    def click(self, name, changed=None, **result):
        agent.TASK.judged = changed
        return self.task.took_before({"name": name}, {"ok": True, **result})

    def test_the_second_click_on_it(self):
        self.click("Heute", changed=True)
        self.task.missed = {("Orders", "heute")}
        for check in (agent.NO_CHANGE, live_mode.NO_REACTION, live_mode.DID_NOTHING):
            self.assertEqual(live_mode.TOOK_BEFORE, self.click("Heute", check=check)["check"])
        self.assertEqual(set(), self.task.missed)  # it isn't a thing that can't be clicked

    def test_one_that_never_worked_is_told_as_before(self):
        self.assertEqual(agent.NO_CHANGE, self.click("Heute", check=agent.NO_CHANGE)["check"])
        self.click("Heute")  # nobody can say whether it changed anything
        self.assertEqual(agent.NO_CHANGE, self.click("Heute", check=agent.NO_CHANGE)["check"])

    def test_another_thing_page_or_task(self):
        self.click("Heute", changed=True)
        self.assertEqual(agent.NO_CHANGE, self.click("Morgen", check=agent.NO_CHANGE)["check"])
        self.window = "Orders 2"
        self.assertEqual(agent.NO_CHANGE, self.click("Heute", check=agent.NO_CHANGE)["check"])
        self.window, self.task.done = "Orders", []
        self.assertEqual(agent.NO_CHANGE, self.click("Heute", check=agent.NO_CHANGE)["check"])

    def test_what_else_a_click_says_stays(self):
        self.click("Heute", changed=True)
        self.assertEqual("A menu opened.", self.click("Heute", check="A menu opened.")["check"])
        self.assertNotIn("check", self.click("Heute", changed=True))
        self.assertEqual({"ok": False, "error": "Not clicked"}, self.task.took_before({"name": "Heute"}, {"ok": False, "error": "Not clicked"}))
