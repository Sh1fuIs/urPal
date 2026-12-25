"""Windows' own Save and Open windows are known by what they're made of, in any language and with any title; and old-style buttons, saves and the like don't make
urPal wait for what is there already."""
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent  # noqa: E402
import file_dialog  # noqa: E402
import live_mode  # noqa: E402
import ui_tree  # noqa: E402


def made_of(*things):
    """A window made of (id, class, class of what it's in)."""
    ids = {n: thing for n, thing in enumerate(things, 1)}
    classes = {9: "#32770", **{n: thing[1] for n, thing in ids.items()}, **{100 + n: thing[2] for n, thing in ids.items()}}
    return [patch.object(file_dialog, "windows", side_effect=lambda parent=None: list(ids) if parent == 9 else []), patch.object(file_dialog, "class_name", side_effect=classes.get),
            patch.object(file_dialog.user32, "GetDlgCtrlID", side_effect=lambda hwnd: ids[hwnd][0]), patch.object(file_dialog.user32, "GetAncestor", side_effect=lambda hwnd, _: 100 + hwnd),
            patch.object(agent.desktop_apps.user32, "GetForegroundWindow", return_value=9), patch.object(agent.desktop_apps, "class_name", side_effect=classes.get)]


VIEW = (0, "SHELLDLL_DefView", "DUIViewWndClassName")
SAVE, OPEN = (1001, "Edit", "ComboBox"), (1148, "Edit", "ComboBox")  # as real ones have them, seen on Windows 11


class FileWindows(unittest.TestCase):
    def says(self, title, *things, asked=None):
        for one in made_of(*things) + [patch.object(agent.desktop_keys, "title", return_value=title)]:
            one.start()
            self.addCleanup(one.stop)
        got = agent.is_save_dialog(asked or title), agent.saves_file(asked or title)
        patch.stopall()
        self.doCleanups()
        return got

    def test_in_any_language_and_with_a_title_of_the_apps_own(self):
        for title in ("Speichern unter", "名前を付けて保存", "Export"):
            self.assertEqual(self.says(title, VIEW, SAVE), (True, True), title)
        for title in ("Öffnen", "Insert Picture"):
            self.assertEqual(self.says(title, VIEW, OPEN), (True, False), title)

    def test_the_english_titles_as_before(self):
        self.assertEqual([(agent.is_save_dialog(t), agent.saves_file(t)) for t in ("Save As", "Open", "Confirm Save As", "Notepad", "")],
                         [(True, True), (True, False), (False, False), (False, False), (False, False)])

    def test_nothing_else_is_taken_for_one(self):
        self.assertEqual(self.says("Suchen", SAVE), (False, False))  # any old-style window with a list to write in has that id
        self.assertEqual(self.says("Ordner auswählen", VIEW), (False, False))
        self.assertEqual(self.says("Speichern unter", VIEW, SAVE, asked="Bericht - Editor"), (False, False))  # it's in front, and isn't what's asked about

    def test_a_missing_file_is_told_in_an_open_window_only(self):
        with patch.object(agent, "file_window", return_value=9), patch.object(file_dialog, "file_name_box", return_value=4):
            self.assertIn("missing-for-sure.mp4", agent.missing_file("Öffnen", r"C:\Windows\missing-for-sure.mp4"))
        with patch.object(agent, "file_window", return_value=9), patch.object(file_dialog, "file_name_box", return_value=None):
            self.assertEqual(agent.missing_file("Speichern unter", r"C:\Windows\missing-for-sure.mp4"), "")


class NoWaiting(unittest.TestCase):
    def test_a_save_isnt_waited_for_twice(self):
        # Real: 1.7 to 1.9 s for each click on Save, 1.2 of them asleep. Fast mode looks for the file itself, by its path, and never passed on what was found.
        live_mode.agent.TASK.watch_later = True
        self.addCleanup(setattr, agent.TASK, "watch_later", False)
        with patch.object(agent.time, "sleep", side_effect=AssertionError("waited")), patch.object(agent, "recent_files", side_effect=AssertionError("looked")):
            self.assertEqual(agent.note_saved({"ok": True}, 0), {"ok": True})
        agent.TASK.watch_later = False
        with patch.object(agent.time, "sleep"), patch.object(agent, "recent_files", return_value=[]):
            self.assertIn("saved_note", agent.note_saved({"ok": True}, 0))  # normal urPal as before

    def press(self, front, lasts=2.0):
        """How long a press takes that only says it's over after `lasts` seconds. front: what's in front after how many seconds."""
        began = time.time()
        with patch.object(ui_tree, "_front", side_effect=lambda: next(what for after, what in reversed(front) if time.time() - began >= after)):
            helper = threading.Thread(target=time.sleep, args=(lasts,), daemon=True)
            ui_tree._until_pressed(helper)
        return time.time() - began

    def test_a_window_it_opened_says_that_a_button_was_pressed(self):
        # Measured with a small .NET window: its button's press was still going on 2 s after the window it opened was there.
        self.assertLess(self.press([(0, (1, 5)), (0.05, (2, 5))]), 0.6)
        self.assertLess(self.press([(0, (1, 5))], lasts=0.02), 0.15)

    def test_what_is_in_front_is_asked_of_windows(self):
        hwnd, program = ui_tree._front()
        self.assertTrue(isinstance(program, int) and (program > 0 or not hwnd))

    def test_another_apps_window_or_one_that_goes_again_says_nothing(self):
        with patch.object(ui_tree, "PRESS_WAIT", 0.9):
            self.assertGreater(self.press([(0, (1, 5)), (0.05, (2, 6))]), 0.85)
            self.assertGreater(self.press([(0, (1, 5)), (0.3, (2, 5)), (0.4, (1, 5))]), 0.85)
            self.assertGreater(self.press([(0, (1, 5)), (0.05, (0, 0))]), 0.85)


if __name__ == "__main__":
    unittest.main()
