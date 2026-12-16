"""From a live run: Discord took longer to start than urPal waited, so it reopened it again and again, and the files
the user's dad sent in WhatsApp were never found, though WhatsApp had already downloaded them to the PC."""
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


class SlowApps(unittest.TestCase):
    def test_open_app_waits_until_the_window_shows(self):
        seen = iter([None, None, None, 7])
        with patch.object(agent.desktop_apps, "find", side_effect=lambda q: next(seen, 7)), \
             patch.object(agent.desktop_apps, "describe", return_value={"title": "Friends - Discord", "app": "discord"}), \
             patch.object(agent.time, "sleep"):
            self.assertEqual(agent.wait_for_window("Discord")["title"], "Friends - Discord")

    def test_a_window_that_never_comes_says_so_instead_of_inviting_a_reopen(self):
        apps = [{"Name": "Discord", "AppID": "x"}]
        with patch.object(agent, "start_apps", return_value=apps), patch.object(agent.subprocess, "Popen"), \
             patch.object(agent, "wait_for_window", return_value=None), patch.object(agent.answer_memory, "record_action"):
            result = agent.open_app("discord", lambda *a, **k: None, "p")
        self.assertTrue(result["ok"])
        self.assertIn("Don't open it again", result["note"])

    def test_stop_ends_the_wait(self):
        switch = agent.threading.Event()
        switch.set()
        agent.TASK.stop = switch
        try:
            with patch.object(agent.desktop_apps, "find", return_value=None), self.assertRaises(agent.Stopped):
                agent.wait_for_window("Discord")
        finally:
            agent.TASK.stop = None


class FilesFromWhatsApp(unittest.TestCase):
    def setUp(self):
        self.week = Path(os.environ["LOCALAPPDATA"]) / "Packages" / "5319275A.WhatsAppDesktop_x" / "LocalState" / "sessions" / "AB" / "transfers" / "2026-50"
        self.week.mkdir(parents=True, exist_ok=True)
        for name in ["History .docx", "Economics.docx", "photo.jpg"]:
            (self.week / name).write_bytes(name.encode())
        old = self.week / "Old.docx"
        old.write_bytes(b"old")
        os.utime(old, (time.time() - 40 * 86400,) * 2)
        self.home = Path(tempfile.mkdtemp(prefix="urpal-home-"))

    def test_it_lists_received_files_by_name(self):
        result = agent.chat_files(".docx")
        self.assertEqual(sorted(f["name"] for f in result["files"]), ["Economics.docx", "History .docx"])

    def test_copies_go_to_downloads_where_they_can_be_attached(self):
        with patch.object(agent.file_changes, "HOME", self.home), patch.object(agent.answer_memory, "record_action"):
            first = agent.chat_files("docx", copy=True)
            again = agent.chat_files("docx", copy=True)
        paths = sorted(f["path"] for f in first["files"])
        self.assertTrue(all(Path(p).parent == self.home / "Documents" / "urPal" / "Received" for p in paths))
        self.assertEqual(Path(paths[1]).read_bytes(), b"History .docx")
        self.assertEqual(sorted(f["path"] for f in again["files"]), paths)  # the same file isn't copied twice

    def test_the_tool_is_offered_and_needs_no_card(self):
        names = [t["name"] for t in agent.TOOLS] if hasattr(agent, "TOOLS") else []
        if names:
            self.assertIn("chat_files", names)
        with patch.object(agent, "ask_approval") as card, patch.object(agent, "log_line"):
            result = agent.dispatch("chat_files", {"name": ".docx"}, lambda *a, **k: None, "p")
        card.assert_not_called()
        self.assertTrue(result["ok"])


if __name__ == "__main__":
    unittest.main()
