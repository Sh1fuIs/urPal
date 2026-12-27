"""Opening apps quickly and visibly: urPal waits for an app's real window (not its updater or splash), puts what it
opened in front, and thinks hard only when a step went wrong."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent


class RealWindow(unittest.TestCase):
    def test_updaters_and_splash_screens_dont_count(self):
        for title in ("Discord Updater", "Updating Teams", "Spotify is starting", "Loading Steam", "Zoom Installer"):
            self.assertFalse(agent.real_window(title, "Discord"), title)

    def test_the_apps_own_window_counts(self):
        for title, app in (("Friends - Discord", "Discord"), ("WhatsApp", "WhatsApp"), ("Windows Update", "Windows Update")):
            self.assertTrue(agent.real_window(title, app), title)

    def test_waiting_skips_the_updater_until_the_real_window_shows(self):
        titles = iter(["Discord Updater", "Discord Updater", "Friends - Discord"])
        with patch.object(agent.desktop_apps, "find", side_effect=lambda query, fits=None: None if fits else 7), \
             patch.object(agent.desktop_apps, "describe", side_effect=lambda h: {"title": next(titles), "app": "Discord"}), \
             patch.object(agent, "stopping", return_value=None), patch.object(agent.time, "sleep"):
            window = agent.wait_for_window("Discord", seconds=60)
        self.assertEqual(window["title"], "Friends - Discord")
        self.assertEqual(window["hwnd"], 7)


class OpenedAppsComeToTheFront(unittest.TestCase):
    def test_open_app_brings_its_window_up(self):
        app = {"Name": "Discord", "AppID": "x"}
        with patch.object(agent, "start_apps", return_value=[app]), patch.object(agent.subprocess, "Popen"), \
             patch.object(agent.answer_memory, "record_action"), patch.object(agent, "opened"), \
             patch.object(agent, "wait_for_window", return_value={"title": "Friends - Discord", "app": "Discord", "hwnd": 9}), \
             patch.object(agent, "bring_up", return_value=True) as up:
            result = agent.open_app("Discord", lambda *a, **k: None, "open discord")
        up.assert_called_once_with(9)
        self.assertNotIn("behind", result)

    def test_a_window_windows_kept_behind_is_reported(self):
        app = {"Name": "Discord", "AppID": "x"}
        with patch.object(agent, "start_apps", return_value=[app]), patch.object(agent.subprocess, "Popen"), \
             patch.object(agent.answer_memory, "record_action"), patch.object(agent, "opened"), \
             patch.object(agent, "wait_for_window", return_value={"title": "Friends - Discord", "app": "Discord", "hwnd": 9}), \
             patch.object(agent, "bring_up", return_value=False):
            self.assertIn("behind", agent.open_app("Discord", lambda *a, **k: None, "open discord"))


class Thinking(unittest.TestCase):
    def test_low_normally_high_after_trouble(self):
        self.assertEqual(agent.thinking_level(False), "low")
        self.assertEqual(agent.thinking_level(True), "high")


if __name__ == "__main__":
    unittest.main()
