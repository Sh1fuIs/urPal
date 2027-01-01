"""The waits that were left (December 25): a right name with a wrong number took a step of 2 s more, Chrome asked who uses it, two waits in the agents' windows and in
File Explorer, and scrolling to the very end. Each test here fails on the code before its fix."""
import json
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent  # noqa: E402
import live_mode  # noqa: E402
from test_fast_mode import WINDOW, FastSetup, control, quiet  # noqa: E402


class TheRightNameWithAWrongNumber(FastSetup):
    """Real, 28 times in two days: "Number 12 is 'Sort by', not 'Winter Olympics'". The one with that name was in the same list."""
    LIST = {1: control("button", "Sort by", 100, 100), 2: control("link", "Winter Olympics 43 minutes", 300, 400), 3: control("link", "Summer Olympics 12 minutes", 300, 500),
            4: control("button", "Send message now", 800, 900)}

    def click(self, number, name, things=None):
        """(what was clicked, the answer to Gemini)."""
        task = live_mode.Task("open it", quiet)
        task.hwnd, task.marks_for, task.marks = WINDOW, WINDOW, [things or self.LIST]
        self.clicks.clear()
        result = task.click("Page", {"mark": number, "name": name})
        return [label for label, *_ in self.clicks], result

    def test_the_only_thing_with_that_name_is_clicked_at_once(self):
        clicked, result = self.click(1, "Winter Olympics")
        self.assertEqual(clicked, ["Winter Olympics 43 minutes"])
        self.assertIn("number 2", result["clicked"])  # Gemini is told which one it was

    def test_a_guess_is_never_clicked(self):
        two = {**self.LIST, 5: control("link", "Winter Olympics opening night", 300, 600)}
        for number, name, things in ((1, "Winter Olympics", two), (1, "Olympics", None), (1, "Winter minutes", None), (1, "Winter Olympics 44 minutes", None), (1, "Close it", None)):
            clicked, result = self.click(number, name, things)
            self.assertEqual((clicked, result["ok"]), ([], False), name)
            self.assertIn("not clicked", result["error"])

    def test_the_card_for_a_final_button_still_gets_its_name(self):
        # click_in_window asks before it presses Send, by the name it's given: the button's own, never the wrong number's.
        self.assertEqual(self.click(1, "Send message")[0], ["Send message now"])


class NobodyIsAskedWhoUsesChrome(unittest.TestCase):
    """Real: "open Chrome" ended on "Who's using Chrome?", a profile was picked by guessing, and it was somebody else's: 17 s."""

    def setUp(self):
        self.local = tempfile.mkdtemp(prefix="urpal-chrome-")
        self.addCleanup(shutil.rmtree, self.local, True)
        self.data = Path(self.local, "Google", "Chrome", "User Data")

    def profiles(self, *names, ours=(), last="Default", **settings):
        for name in names:
            (self.data / name).mkdir(parents=True, exist_ok=True)
            held = {live_mode.agent.chrome_bridge.EXTENSION_ID: {}} if name in ours else {"another": {}}
            (self.data / name / "Secure Preferences").write_text(json.dumps({"extensions": {"settings": held}}), encoding="utf-8")
        about = {"info_cache": {name: {"name": "Somebody"} for name in names}, "last_used": last, **settings}
        (self.data / "Local State").write_text(json.dumps({"profile": about}), encoding="utf-8")

    def starts(self, program="C:/Chrome/chrome.exe"):
        with patch.dict(os.environ, {"LOCALAPPDATA": self.local}), patch.object(agent, "chrome_program", return_value=program):
            return agent.chrome_straight()

    def test_it_starts_in_the_profile_urpal_is_in_else_in_the_one_used_last(self):
        for ours, last, folder in (((), "Profile 2", "Profile 2"), (("Default",), "Profile 2", "Default"), (("Profile 2",), "Default", "Profile 2"),
                                   (("Default", "Profile 2"), "Profile 2", "Profile 2")):
            self.profiles("Default", "Profile 2", ours=ours, last=last)
            self.assertEqual(self.starts(), ["C:/Chrome/chrome.exe", f"--profile-directory={folder}"], (ours, last))

    def test_everything_else_starts_as_always(self):
        self.profiles("Default")
        self.assertIsNone(self.starts())  # only one: Chrome asks nothing
        self.profiles("Default", "Profile 2")
        self.assertIsNone(self.starts(program=""))
        self.profiles("Default", "Profile 2", show_picker_on_startup=False)
        self.assertIsNone(self.starts())
        self.profiles("Default", "Profile 2", last="Profile 9")  # deleted since
        self.assertIsNone(self.starts())
        for broken in ("", "[]", "{}", '{"profile": 3}'):
            (self.data / "Local State").write_text(broken, encoding="utf-8")
            self.assertIsNone(self.starts(), broken)
        shutil.rmtree(self.data)
        self.assertIsNone(self.starts())

    def test_also_when_chrome_is_open_already(self):
        """Real: its window from the task before was open, Chrome asked all the same, and a profile was picked."""
        self.profiles("Default", "Profile 2", ours=("Profile 2",))
        with patch.dict(os.environ, {"LOCALAPPDATA": self.local}), patch.object(agent, "chrome_program", return_value="C:/Chrome/chrome.exe"), patch.object(agent, "windows_now", return_value={5}), \
             patch.object(agent.desktop_keys, "program", return_value="chrome.exe"), patch.object(agent, "start_apps", return_value=[{"Name": "Google Chrome", "AppID": "Chrome"}]), \
             patch.object(agent.subprocess, "Popen") as popen, patch.object(agent, "wait_for_window", return_value=None), patch.object(agent.answer_memory, "record_action"), patch.object(agent, "opened"):
            agent.open_app("Chrome", quiet, "open Chrome")
        self.assertEqual(popen.call_args.args[0], ["C:/Chrome/chrome.exe", "--profile-directory=Profile 2"])

    def test_open_app_starts_it_that_way(self):
        for name, app, straight, started in (("Google Chrome", "Chrome", ["chrome.exe", "--profile-directory=Default"], ["chrome.exe", "--profile-directory=Default"]),
                                             ("Google Chrome", "Chrome", None, ["explorer.exe", "shell:AppsFolder\\Chrome"]),
                                             ("Chrome Remote Desktop", "Chrome._crx_x", None, ["explorer.exe", "shell:AppsFolder\\Chrome._crx_x"]),
                                             ("Microsoft Edge", "MSEdge", ["never"], ["explorer.exe", "shell:AppsFolder\\MSEdge"])):
            with patch.object(agent, "start_apps", return_value=[{"Name": name, "AppID": app}]), patch.object(agent, "chrome_straight", return_value=straight), \
                 patch.object(agent.subprocess, "Popen") as popen, patch.object(agent, "wait_for_window", return_value=None), \
                 patch.object(agent.answer_memory, "record_action"), patch.object(agent, "opened"):
                agent.open_app(name, quiet, "open " + name)
            self.assertEqual(popen.call_args.args[0], started, name)


class AnAgentsLinkWaitsForItsPageAndNoLonger(unittest.TestCase):
    def click(self, part, loaded):
        """(seconds waited after a link that opened a page, the task)."""
        task = live_mode.Task("p", quiet)
        task.part, task.clicked_kind, task.hwnd, task.rush, task.changes = part, "link", 5, False, None
        with patch.multiple(live_mode, CLICK_WATCH=0.6, LINK_WATCH=0.6, PAGE_DRAW=0.5, SETTLE=0.05), patch.object(agent, "wants_download", return_value=False), \
             patch.object(agent, "unwanted_download", return_value=None), patch.object(task, "title", return_value="New page"), \
             patch.object(live_mode.chrome_agents, "window_of", return_value={"tab": 1}), patch.object(live_mode.chrome_agents, "loaded_since", side_effect=lambda hwnd, since: loaded):
            began = time.time()
            self.assertIsNone(task.after_click(began, "The page before"))
            return time.time() - began, task

    def test_chrome_says_when_the_page_is_there(self):
        took, task = self.click("1", True)
        self.assertLess(took, 0.3)
        self.assertTrue(task.unchecked)  # a download it started is still looked for, before the next step

    def test_never_longer_than_before_and_the_users_own_window_as_before(self):
        for part, loaded in (("1", False), ("", True)):
            took, task = self.click(part, loaded)
            self.assertTrue(0.45 < took < 0.9, (part, took))


class NoFolderOnAStartPage(unittest.TestCase):
    def keyboard(self, shows, steps, title="Home - File Explorer"):
        """(the answer, the steps that were done)."""
        task, did = live_mode.Task("make a folder", quiet), []
        task.hwnd = 5
        with patch.object(live_mode, "program_of", return_value="explorer.exe"), patch.object(task, "title", return_value=title), patch.object(agent, "log_line"), \
             patch.object(live_mode.picked_file, "look", return_value=("", shows)), patch.object(task, "folder_taken", return_value=""), patch.object(task, "folder_here", return_value=""), \
             patch.object(live_mode.desktop_apps, "text_box", return_value=None), patch.object(task, "state", return_value=None), patch.object(task, "in_its_app", return_value=None), \
             patch.object(task, "act", side_effect=lambda name, args: did.append(args) or {"ok": True}), patch.object(task, "ready", return_value="", create=True):
            return task.keyboard(steps), did

    NEW = [{"keys": "ctrl+shift+n"}, {"text": "Trips", "enter": True}]

    def test_it_is_said_at_once(self):
        for page in ("::{F874310E-B6B7-47DC-BC84-B9E6B38F5903}", "::{20D04FE0-3AEA-1069-A2D8-08002B30309D}"):  # Home, This PC
            result, did = self.keyboard(page, self.NEW)
            self.assertEqual((result["ok"], did), (False, []))
            self.assertIn("ctrl+l", result["error"])  # what to do instead

    def test_a_real_folder_a_library_and_steps_that_go_there_first_are_left_alone(self):
        for shows, steps in (("C:\\Users\\me\\Documents", self.NEW), ("::{031E4825-7B94-4DC3-B131-E946B44C8DD5}\\Documents.library-ms", self.NEW), ("", self.NEW),
                             ("::{20D04FE0-3AEA-1069-A2D8-08002B30309D}", [{"keys": "ctrl+l"}, {"text": "C:\\Users", "enter": True}, *self.NEW])):
            result, did = self.keyboard(shows, steps)
            self.assertNotIn("start page", str(result.get("error")), shows)
            self.assertTrue(did, shows)


if __name__ == "__main__":
    unittest.main()
