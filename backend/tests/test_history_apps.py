"""Task history names the apps each task used, so the page can show their icons."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import answer_memory
import autopilot
import library


class HistoryApps(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(answer_memory, "DATABASE", Path(folder) / "answers.sqlite3"))

    def history(self, query=""):
        status, data = library.handle({"action": "history", "query": query})
        self.assertEqual(status, 200)
        return data["tasks"]

    def test_each_task_lists_its_apps_in_order(self):
        answer_memory.record_action("Find a video and tell Alex", "Opened a page", {"url": "https://www.youtube.com/watch?v=x"})
        answer_memory.record_action("Find a video and tell Alex", "Sent a WhatsApp message to Alex", {"ok": True})
        answer_memory.record_action("Find a video and tell Alex", "Opened a page", {"url": "https://www.youtube.com/watch?v=y"})
        answer_memory.record_action("What's the weather?", "Researched the forecast", {})
        weather, video = self.history()
        self.assertEqual(weather["apps"], [])
        self.assertEqual([a["id"] for a in video["apps"]], ["youtube", "whatsapp"])
        self.assertEqual(video["apps"][1]["label"], "WhatsApp")
        self.assertEqual(len(video["steps"]), 3)

    def test_autopilot_and_problems_still_marked(self):
        answer_memory.record_action("Text Sam", "Sent a WhatsApp message to Sam",
                                    {"autopilot": True, "app": "whatsapp", "label": "WhatsApp"})
        answer_memory.record_action("Post in the channel", "Typed into #general - Discord",
                                    {"ok": False, "window": "#general - Discord", "program": "Discord.exe"})
        post, text = self.history()
        self.assertTrue(post["failed"])
        self.assertEqual([a["id"] for a in post["apps"]], ["discord"])
        self.assertTrue(text["autopilot"])
        self.assertEqual([a["id"] for a in text["apps"]], ["whatsapp"])

    def test_search_still_works_and_callers_without_apps_are_unchanged(self):
        answer_memory.record_action("Email Sam the notes", "Sent an email to Sam", {"ok": True})
        self.assertEqual(len(self.history("notes")), 1)
        self.assertEqual(self.history("nothing like this"), [])
        self.assertEqual(answer_memory.task_history()[0]["apps"], [])
        self.assertIsNotNone(autopilot.from_action("Sent an email to Sam", {}))


if __name__ == "__main__":
    unittest.main()
