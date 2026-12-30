"""One certain thing they want from the page in front of them, and it isn't there: that is said, and no look-alike from another site is opened in its place."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import live_mode
import small_ask
import ui_tree
from test_fast_mode import WINDOW, FastSetup, call, control, quiet

SAID, NOT_THERE = "öffne das Rezept für Quittengelee", "Hier gibt es kein Rezept für Quittengelee, nur Apfelgelee."


class NotOnThisPage(FastSetup):
    """The page has other things of that kind (recipes in German here, a course's practice tests where it was seen first), and not the one they want."""

    def setUp(self):
        super().setUp()
        self.wants, self.searched, self.opened, self.address = {"task": True, "to_know": False, "one_thing": "Rezept für Quittengelee"}, [], [], "https://kochbuch.example/gelee"
        self.start(patch.object(live_mode, "is_browser", return_value=True))
        self.start(patch.object(ui_tree, "document_url", side_effect=lambda hwnd: self.address))
        self.start(patch.object(small_ask, "about", side_effect=lambda request, wait=True: self.wants))
        self.start(patch.object(live_mode.Task, "find_out", side_effect=lambda args: self.searched.append(args.get("reply")) and None))
        self.start(patch.object(live_mode.Task, "last_look", return_value=""))
        self.controls = [control("link", "Apfelgelee", 30, 30)]

    def go(self, *calls, said=SAID):
        self.finished.clear()
        live = self.fast(said, list(calls))
        self.held = [r["response"].get("error", "") for told in live.answers for r in told if r["name"] == "done"]
        return self.finished[-1]

    def test_its_looked_for_here_once_more_and_then_said(self):
        done = call("done", reply=NOT_THERE, missing=True)
        shown = self.go(call("click", x=30, y=30, name="Apfelgelee"), done, done)
        self.assertTrue(shown.startswith(NOT_THERE), shown)
        self.assertEqual(len([h for h in self.held if h]), 1, self.held)
        self.assertIn("look where else on this site", self.held[0])
        self.assertEqual(self.searched, [])  # no other site was looked up for it

    def about(self, args=None, did=("click Apfelgelee",), **state):
        task = live_mode.Task(SAID, quiet)
        task.hwnd, task.done[:] = WINDOW, did
        for name, value in state.items():
            setattr(task, name, value)
        with patch.object(live_mode, "usable", return_value=True), patch.object(agent, "log_line"):
            return task.about_page(args or {"reply": NOT_THERE, "missing": True})

    def test_only_one_certain_thing_and_only_where_they_were(self):
        self.assertTrue(self.about())
        self.assertFalse(self.about({"reply": "Offen.", "missing": False}))
        self.assertFalse(self.about({"reply": "Welches?", "missing": True}))
        self.assertFalse(self.about(did=()))  # nothing looked at yet
        self.assertFalse(self.about(did=('open_url {"url": "https://other.example/"}',)))  # it went elsewhere for it itself
        self.assertFalse(self.about(new_windows={7}))
        self.wants = {"task": True, "to_know": True, "one_thing": "die Zahl der Downloads"}
        self.assertFalse(self.about())  # what they want to know is looked for on the web as ever
        self.wants = {"task": True, "to_know": False, "one_thing": ""}
        self.assertFalse(self.about())
        self.wants = {}
        self.assertFalse(self.about())  # nobody could say: as before

    def test_a_list_of_results_is_no_place_of_its_own(self):
        self.address = "https://www.google.com/search?q=quittengelee"
        self.assertFalse(self.about())


if __name__ == "__main__":
    unittest.main()
