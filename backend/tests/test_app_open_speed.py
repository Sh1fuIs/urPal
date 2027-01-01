"""Opening an app waits for nothing it doesn't need: the installed-apps list is read in the background (PowerShell took
about a second before every app opened after two quiet minutes), and the app's window is looked for often, so it's
found as soon as it shows."""
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps

NOTEPAD = [{"Name": "Notepad", "AppID": "n"}]


class ByItsProgram(unittest.TestCase):
    """Real: "mspaint" had the whole list read anew for 5.9 s, and wasn't found."""
    APPS = [{"Name": "Paint", "AppID": "Microsoft.Paint_8wekyb3d8bbwe!App"}, {"Name": "Word", "AppID": "Microsoft.Office.WINWORD.EXE.15"},
            {"Name": "Scan", "AppID": "{1AC1}\\one\\tool.exe"}, {"Name": "Scan (x86)", "AppID": "{D652}\\two\\tool.exe"}]

    def test_its_found_by_what_windows_has_noted(self):
        with patch.object(agent, "alias_of", side_effect=lambda program: self.APPS[0]["AppID"] if program == "mspaint" else ""):
            for want, name in (("mspaint", "Paint"), ("mspaint.exe", "Paint"), ("winword", "Word"), ("tool", None), ("nothing like it", None), ("app", None), ("..\\x", None)):
                self.assertEqual((agent.app_of_program(want, self.APPS) or {}).get("Name"), name, want)

    def test_no_such_link(self):
        self.assertEqual(agent.alias_of("no-such-program-here"), "")


class InstalledAppsList(unittest.TestCase):
    def setUp(self):
        agent._apps_cache[:] = [0.0, []]
        warm = patch.object(agent, "WARM_APPS", True)
        warm.start()
        self.addCleanup(warm.stop)
        self.addCleanup(lambda: agent._apps_cache.__setitem__(slice(None), [0.0, []]))

    def wait_for_reads(self):
        with agent._apps_reading:  # the background read has finished
            pass

    def test_an_old_list_is_used_at_once_and_read_again_in_the_background(self):
        agent._apps_cache[:] = [time.time() - agent.APPS_FRESH - 5, NOTEPAD]
        newer = [{"Name": "Notepad", "AppID": "n"}, {"Name": "Paint", "AppID": "p"}]
        gate = threading.Event()
        with patch.object(agent, "_read_start_apps", side_effect=lambda: gate.wait(5) and newer) as read:
            began = time.time()
            self.assertEqual(agent.start_apps(), NOTEPAD)  # didn't wait for PowerShell
            self.assertLess(time.time() - began, 0.5)
            gate.set()
            self.wait_for_reads()
        self.assertEqual(read.call_count, 1)
        self.assertEqual(agent.start_apps(), newer)  # the next app opened gets the new list

    def test_a_fresh_list_isnt_read_again(self):
        agent._apps_cache[:] = [time.time(), NOTEPAD]
        with patch.object(agent, "_read_start_apps") as read:
            agent.warm_start_apps()
            agent.start_apps()
        read.assert_not_called()

    def test_the_task_starting_reads_it_once_and_open_app_waits_for_that_read(self):
        gate = threading.Event()
        with patch.object(agent, "_read_start_apps", side_effect=lambda: gate.wait(5) and NOTEPAD) as read:
            agent.warm_start_apps()
            agent.warm_start_apps()  # already under way: not read twice
            threading.Timer(0.1, gate.set).start()
            self.assertEqual(agent.start_apps(), NOTEPAD)
        self.assertEqual(read.call_count, 1)

    def test_an_app_missing_from_the_list_still_reads_it_again(self):
        agent._apps_cache[:] = [time.time() - 30, NOTEPAD]
        with patch.object(agent, "_read_start_apps", return_value=NOTEPAD + [{"Name": "Paint", "AppID": "p"}]) as read, \
             patch.object(agent.subprocess, "Popen") as popen, patch.object(agent, "wait_for_window", return_value=None), \
             patch.object(agent.answer_memory, "record_action"), patch.object(agent, "opened"):
            result = agent.open_app("Paint", lambda *a, **k: None, "open paint")
        self.assertTrue(result["ok"])
        self.assertEqual(read.call_count, 1)
        self.assertEqual(popen.call_args.args[0], ["explorer.exe", "shell:AppsFolder\\p"])

    def test_a_failed_background_read_leaves_open_app_to_read_it_itself(self):
        with patch.object(agent, "_read_start_apps", side_effect=OSError("no PowerShell")):
            agent.warm_start_apps()
            self.wait_for_reads()
        with patch.object(agent, "_read_start_apps", return_value=NOTEPAD):
            self.assertEqual(agent.start_apps(), NOTEPAD)


class LookingForTheWindow(unittest.TestCase):
    def test_an_apps_window_is_looked_for_often(self):
        waits = []
        seen = iter([None, None, 7])
        with patch.object(agent.desktop_apps, "find", side_effect=lambda q: next(seen, 7)), \
             patch.object(agent.desktop_apps, "describe", return_value={"title": "Untitled - Notepad", "app": "notepad"}), \
             patch.object(agent, "stopping", return_value=None), patch.object(agent.time, "sleep", side_effect=waits.append):
            self.assertEqual(agent.wait_for_window("Notepad")["hwnd"], 7)
        self.assertTrue(waits)
        self.assertLessEqual(max(waits), 0.05)  # it was 0.5

    def opened(self, name, windows, front, seconds=1.0):
        """What is found, and how long it took. windows: {number: (title, program)}; 1 was there before."""
        with patch.object(agent.desktop_apps, "find", side_effect=lambda q: next((h for h, (title, app) in windows.items() if q.casefold() in (title + app).casefold()), None)), \
             patch.object(agent.desktop_apps, "all_windows", return_value=list(windows)), patch.object(agent, "OTHER_NAME", 0.2), \
             patch.object(agent.desktop_apps, "describe", side_effect=lambda h: dict(zip(("title", "app"), windows[h]))), \
             patch.object(agent.desktop_apps.user32, "GetForegroundWindow", side_effect=front), patch.object(agent, "stopping", return_value=None):
            began = time.time()
            found = agent.wait_for_window(name, seconds, before={1})
            return found and found["hwnd"], time.time() - began

    def test_an_app_whose_window_has_another_name_isnt_waited_for_to_the_end(self):
        for name, title, program in (("Git Bash", "MINGW64:/c/Users/Maya", "mintty"), ("7-Zip File Manager", "C:\\Users\\Maya\\", "7zFM"), ("记事本", "Untitled", "notes")):
            with self.subTest(name):
                hwnd, took = self.opened(name, {1: ("Inbox", "outlook"), 5: (title, program)}, lambda: 5)
                self.assertEqual(hwnd, 5)
                self.assertLess(took, 0.5)  # 30 s, and then "its window hasn't appeared"

    def test_only_a_new_window_that_stays_in_front_counts(self):
        inbox, other = (1, ("Inbox", "outlook")), (5, ("MINGW64:/", "mintty"))
        for what, windows, front in (("the user's own", dict([inbox]), lambda: 1), ("one behind", dict([inbox, other]), lambda: 1),
                                     ("an updater", {5: ("Updater", "setup")}, lambda: 5), ("a page", {5: ("News", "chrome")}, lambda: 5),
                                     ("one without a name", {5: ("", "splash")}, lambda: 5)):
            with self.subTest(what):
                self.assertIsNone(self.opened("Git Bash", windows, front, 0.4)[0])

    def test_the_window_with_the_right_name_still_wins(self):
        seen, windows = [], {5: ("Loading", "tool")}

        def front():
            seen.append(1)
            if len(seen) > 2:
                windows[6] = ("Git Bash", "mintty")
            return 5
        self.assertEqual(self.opened("Git Bash", windows, front)[0], 6)

    def comes_up(self, name, windows, late, front=1, seconds=2.0):
        """What is found, and how long after it was there. windows: {number: (title, program)}, the front-most first; late: the one that isn't there yet."""
        shows_at = time.time() + 0.15
        with patch.object(desktop_apps, "all_windows", side_effect=lambda: [h for h in windows if h != late or time.time() >= shows_at]), patch.object(desktop_apps.keys, "title", side_effect=lambda h: windows[h][0]), \
                patch.object(desktop_apps.keys, "program", side_effect=lambda h: windows[h][1]), patch.object(desktop_apps.user32, "GetForegroundWindow", return_value=front), \
                patch.object(agent, "stopping", return_value=None):
            found = agent.wait_for_window(name, seconds, before={h for h in windows if h != late})
        return found and found["hwnd"], time.time() - shows_at

    def test_an_app_that_comes_up_behind_a_page_with_its_name_is_found_at_once(self):
        # Real: "open the roblox app" with roblox.com in front took all 30 s, twice.
        page, app, mail = ("Home - Roblox - Google Chrome", "chrome.exe"), ("Roblox", "RobloxPlayerBeta.exe"), ("Inbox", "outlook.exe")
        for windows in ({1: page, 9: app, 2: mail}, {2: mail, 1: page, 9: app}, {1: page, 3: ("Roblox - Wikipedia - Mozilla Firefox", "firefox.exe"), 9: app}, {1: ("Discord Updater", "Update.exe"), 9: ("Friends - Discord", "Discord.exe")}):
            with self.subTest(windows):
                hwnd, took = self.comes_up("Discord" if "Discord" in windows[9][0] else "Roblox Player", windows, 9)
                self.assertEqual(hwnd, 9)
                self.assertLess(took, 0.15)

    def test_the_page_itself_is_never_taken_for_the_app(self):
        self.assertIsNone(self.comes_up("Roblox Player", {1: ("Home - Roblox - Google Chrome", "chrome.exe")}, None, seconds=0.3)[0])
        self.assertEqual(self.comes_up("Google Chrome", {1: ("Home - Roblox - Google Chrome", "chrome.exe")}, None, seconds=0.3)[0], 1)  # it is the app, then

    def test_a_window_can_be_looked_for_behind_others_with_that_name(self):
        windows = {1: ("Notepad help - Google Chrome", "chrome.exe"), 2: ("Notepad", "tool.exe"), 3: ("a.txt", "notepad.exe"), 4: ("b.txt", "notepad.exe")}
        with patch.object(desktop_apps, "all_windows", return_value=list(windows)), patch.object(desktop_apps.keys, "title", side_effect=lambda h: windows[h][0]), \
                patch.object(desktop_apps.keys, "program", side_effect=lambda h: windows[h][1]):
            for fits, found in ((None, 3), (lambda h: h != 3, 4), (lambda h: h < 3, 1), (lambda h: h == 2, 2), (lambda h: False, None)):
                self.assertEqual(desktop_apps.find("notepad", fits), found)

    def test_a_short_look_for_a_window_ends_on_time(self):
        with patch.object(desktop_apps, "find", return_value=None):
            began = time.time()
            self.assertIsNone(desktop_apps.wait_for("Nothing like this", 0.5))
            took = time.time() - began
        self.assertGreaterEqual(took, 0.45)
        self.assertLess(took, 0.7)  # it was 0.8: the renamed-window check after it waited longer than asked

    def test_a_window_that_shows_is_found_soon_after(self):
        shows_at = time.time() + 0.12
        with patch.object(desktop_apps, "find", side_effect=lambda q: 5 if time.time() >= shows_at else None):
            self.assertEqual(desktop_apps.wait_for("Notepad", 8), 5)
            self.assertLess(time.time() - shows_at, 0.1)


if __name__ == "__main__":
    unittest.main()
