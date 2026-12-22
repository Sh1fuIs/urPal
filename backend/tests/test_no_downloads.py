"""Clicking around a page: no downloads the user didn't ask for, no endless clicking, no dead pages opened."""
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


class NoDownloads(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        (self.folder / "old-setup.exe").write_bytes(b"x")  # was there before: never touched
        old = time.time() - 3600
        os.utime(self.folder / "old-setup.exe", (old, old))
        time.sleep(0.05)  # created before the clicks below
        vars(agent.TASK).clear()  # nothing left from a task in another test file
        agent.TASK.prompt = "are u unable to send the exe file"
        agent.TASK.streak = ("", 0)
        agent.TASK.spots = []  # a new task: no spot clicked yet
        agent.TASK.unwanted_downloads = []
        self.spot = 0
        self.binned = []
        patches = [patch.object(agent, "downloads_folder", return_value=self.folder),
                   patch.object(agent.file_changes, "recycle", side_effect=lambda p: (self.binned.append(Path(p).name), os.remove(p))),
                   patch.object(agent, "target_window", return_value=(1, None)),
                   patch.object(agent.desktop_keys, "title", return_value="Release urPal 0.8.2 - Google Chrome"),
                   patch.object(agent.desktop_keys, "program", return_value="chrome.exe"),
                   patch.object(agent, "ask_approval", return_value=True),
                   patch.object(agent.answer_memory, "record_action"),
                   patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: r)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def click(self, makes_file=None):
        def fake_click(*a):
            if makes_file:
                (self.folder / makes_file).write_bytes(b"setup")
            return {"ok": True}
        self.spot += 100  # a different spot each time: these tests are about the clicks in a row, not one spot
        with patch.object(agent.desktop_apps, "click", side_effect=fake_click):
            return agent.dispatch("click_in_window", {"window": "Chrome", "x": self.spot % 1000, "y": 1 + self.spot // 1000 * 100,
                                                      "target": "download"},
                                  lambda *a, **k: None, agent.TASK.prompt)

    def test_unasked_download_is_reported_and_binned(self):
        result = self.click("urPal-Setup (1).exe")
        self.assertFalse(result["ok"])
        self.assertIn("didn't ask for", result["error"])
        reply = agent.tidy_downloads()
        self.assertEqual(self.binned, ["urPal-Setup (1).exe"])
        self.assertIn("Recycle Bin", reply)
        self.assertTrue((self.folder / "old-setup.exe").exists())

    def test_asked_download_is_kept(self):
        agent.TASK.prompt = "download the urPal setup"
        self.assertTrue(self.click("urPal-Setup.exe")["ok"])
        self.assertEqual(agent.tidy_downloads(), "")
        self.assertEqual(self.binned, [])

    def test_endless_clicking_stops(self):
        for _ in range(agent.CLICK_LIMIT):
            self.assertTrue(self.click()["ok"])
        result = self.click()
        self.assertFalse(result["ok"])
        self.assertIn("in a row", result["error"])

    def test_typing_resets_the_count(self):
        for _ in range(agent.CLICK_LIMIT):
            self.click()
        with patch.object(agent, "type_in_window", return_value={"ok": True}):
            agent.dispatch("type_in_window", {"window": "Chrome", "text": "hi"}, lambda *a, **k: None, "x")
        self.assertTrue(self.click()["ok"])


class DeadPagesNotOpened(unittest.TestCase):
    def test_misspelled_repo_is_not_opened(self):
        with patch.object(agent, "broken_links", return_value=["https://github.com/Sh1fuls/urPal"]), \
             patch.object(agent, "open_in_browser") as opened:
            result = agent.dispatch("open_url", {"url": "https://github.com/Sh1fuls/urPal"}, lambda *a, **k: None, "x")
        self.assertFalse(result["ok"])
        opened.assert_not_called()


if __name__ == "__main__":
    unittest.main()
