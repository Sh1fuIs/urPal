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
        hwnd = desktop_apps.user32.CreateWindowExW(0x08000080, "STATIC", title, 0x80000000, -5000, -5000, 60, 40, owner, None, None, None)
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
    def test_the_lines_end_goes_in_with_its_text(self):
        # Pressed as a key after it, Enter made Notepad write "Charlie" for "charlie".
        task, typed = live_mode.Task("write the names down", quiet), []
        task.hwnd = WINDOW
        for document, text, enters in ((True, "ivy\n", 0), (False, "ivy", 1)):
            typed.clear()
            with patch.object(desktop_apps, "focus_is_document", return_value=document), patch.object(desktop_apps, "text_box", return_value=5), \
                 patch.object(agent, "type_in_window", side_effect=lambda where, words, *a, **k: typed.append(words) or {"ok": True}), \
                 patch.object(desktop_apps, "control_text", return_value=""), patch.object(live_mode, "is_browser", return_value=False), \
                 patch.object(task, "keys", return_value={"ok": True}) as keys, self.subTest(document=document):
                self.assertTrue(task.act("type_text", {"text": "ivy", "enter": True})["ok"])
                self.assertEqual((typed, keys.call_count), ([text], enters))
            task.typed_all, task.typed_last = [], None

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
            self.assertEqual(self.task.saving and self.task.saving[2], then)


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
        with patch.object(live_mode, "front_window", return_value=WINDOW + 1):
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
