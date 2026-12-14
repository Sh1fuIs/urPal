"""Autopilot: one card per app (web and desktop merged), and trusted apps skip the approval card."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import answer_memory
import autopilot


class Autopilot(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(answer_memory, "DATABASE", Path(temp) / "history.db"))

    def test_web_and_desktop_names_are_one_app(self):
        for name in ("WhatsApp", "WhatsApp.exe", "https://web.whatsapp.com/", "wa.me", "WhatsApp.Root.exe"):
            self.assertEqual(autopilot.canon(name)[0], "whatsapp", name)
        self.assertEqual(autopilot.canon("https://www.youtube.com/watch?v=x")[0], "youtube")
        self.assertEqual(autopilot.from_window("Inbox - Gmail - Google Chrome", "chrome.exe")[0], "gmail")
        self.assertEqual(autopilot.from_window("notes.txt - Notepad", "notepad.exe")[0], "notepad")

    def test_scan_merges_and_counts_tasks(self):
        answer_memory.record_action("text mom", "Sent a WhatsApp message", {"ok": True})
        answer_memory.record_action("open chat", "Opened a page", {"url": "https://web.whatsapp.com/"})
        answer_memory.record_action("list files", "Ran PowerShell", {"ok": True})
        apps = {a["id"]: a for a in autopilot.scan()}
        self.assertEqual(set(apps), {"whatsapp", "powershell"})
        self.assertEqual(apps["whatsapp"]["kind"], "app + web")
        self.assertEqual(apps["whatsapp"]["tasks"], 2)

    def test_trusted_app_is_approved_without_a_card(self):
        events = []
        emit = lambda kind, **data: events.append(kind)
        agent.TASK.declined, agent.TASK.prompt = set(), "list my files"
        autopilot.set_trust("powershell", True)
        self.assertTrue(agent.ask_approval("powershell", "Run PowerShell", "dir", "", emit))
        self.assertNotIn("approval", events)
        self.assertTrue(answer_memory.task_history()[0]["autopilot"])
        state = autopilot.set_trust("powershell", False)
        self.assertFalse(any(a["trusted"] for a in state["apps"]))
        self.assertFalse(autopilot.is_trusted(autopilot.approval_app("powershell")))


if __name__ == "__main__":
    unittest.main()
