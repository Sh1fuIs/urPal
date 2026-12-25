"""Waits for something that can't come any more: a window that asks "Save changes?", a folder that is called something else on this PC, a download that's gone."""
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent  # noqa: E402
import desktop_apps  # noqa: E402
import live_mode  # noqa: E402
from test_fast_mode import FastSetup, call  # noqa: E402

DIALOG = 1000  # a pretend window's own dialog has its number and this


class Windows:
    """Pretend windows, each with what it does when it's asked to close: "closes", "asks" (a dialog of its own), "slow" (can't be used for a second, then closes), "stays"."""

    def __init__(self, does):
        self.does, self.asked = does, {}

    def PostMessageW(self, hwnd, *_):
        self.asked[getattr(hwnd, "value", hwnd)] = time.time()

    def after(self, hwnd, seconds):
        return hwnd in self.asked and time.time() - self.asked[hwnd] > seconds

    def IsWindow(self, hwnd):
        return not (self.does[hwnd] == "closes" and self.after(hwnd, 0.1) or self.does[hwnd] == "slow" and self.after(hwnd, 1))

    def IsWindowVisible(self, hwnd):
        return hwnd > DIALOG or self.IsWindow(hwnd)

    def IsWindowEnabled(self, hwnd):
        return not (self.does[hwnd] in ("asks", "slow") and self.after(hwnd, 0.05))

    def GetLastActivePopup(self, hwnd):
        return hwnd + DIALOG if self.does[hwnd] == "asks" and not self.IsWindowEnabled(hwnd) else hwnd


class ClosingWindows(unittest.TestCase):
    def close(self, *does):
        pretend = Windows(dict(enumerate(does, 1)))
        with patch.object(desktop_apps, "user32", pretend), patch.object(desktop_apps, "cloaked", return_value=False), \
             patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": str(hwnd), "app": str(hwnd)}), patch.object(live_mode, "window_app", side_effect=lambda about: about["app"]):
            began = time.time()
            return live_mode.ask_to_close(list(pretend.does)), time.time() - began

    def test_a_question_about_unsaved_work_is_told_at_once(self):
        # Only the user can answer it, and urPal sat there for 2 s before it said so.
        for does, closed, left in ((["asks"], [], [1]), (["asks", "closes"], ["2"], [1])):
            result, took = self.close(*does)
            self.assertEqual(result, (closed, left))
            self.assertLess(took, 1)

    def test_a_window_that_only_takes_long_is_waited_for(self):
        self.assertEqual(self.close("slow")[0], (["1"], []))

    def test_one_that_does_nothing_gets_all_of_its_time(self):
        with patch.object(live_mode, "CLOSING", 0.6):
            result, took = self.close("stays")
        self.assertEqual(result, ([], [1]))
        self.assertGreaterEqual(took, 0.55)


class AFolderByItsNameHere(unittest.TestCase):
    """"Open downloads" on a Spanish PC: the window is titled Descargas."""

    def open(self, name, comes, shown=""):
        """comes: (class, title) of the window that is in front after 0.1 s. shown: the path of the user's own folder with that name."""
        began = time.time()
        front = lambda: 5 if time.time() - began > 0.1 else 1
        with patch.object(desktop_apps, "user32", SimpleNamespace(GetForegroundWindow=front)), patch.object(desktop_apps, "find", return_value=None), \
             patch.object(desktop_apps, "class_name", side_effect=lambda hwnd: comes[0] if hwnd == 5 else ""), \
             patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": comes[1], "app": "x"}), \
             patch.object(agent, "start_apps", return_value=[]), patch.object(agent, "stopping", return_value=None), patch.object(agent, "_apps_cache", [0, None]), \
             patch.object(agent, "folder_shown_as", return_value=shown), patch.object(agent, "bring_up", return_value=True) as up, patch.object(agent.subprocess, "Popen") as started:
            result = agent.open_app(name, lambda *a, **k: None, "open " + name)
        return result, started, up, time.time() - began

    def test_its_window_is_found_whatever_it_is_called(self):
        result, started, up, took = self.open("downloads", ("CabinetWClass", "Descargas"))
        self.assertEqual((result["ok"], started.call_args.args[0]), (True, ["explorer.exe", "shell:Downloads"]))
        up.assert_called_once_with(5)
        self.assertLess(took, 1)

    def test_an_app_that_comes_to_the_front_is_not_it(self):
        real = agent.folder_window
        with patch.object(agent, "folder_window", side_effect=lambda name, front, seconds: real(name, front, 0.4)):
            result, _, up, _ = self.open("downloads", ("Chrome_WidgetWin_1", "Descargas - WhatsApp"))
        self.assertTrue(result["ok"])
        up.assert_not_called()

    def test_by_the_name_this_pc_shows(self):
        result, started, _, _ = self.open("Descargas", ("CabinetWClass", "Descargas"), shown=r"C:\Users\x\Downloads")
        self.assertEqual((result["ok"], started.call_args.args[0]), (True, ["explorer.exe", r"C:\Users\x\Downloads"]))
        self.assertFalse(self.open("Nada", ("CabinetWClass", "x"))[0]["ok"])

    def test_windows_itself_says_what_it_is_called(self):
        shown = {name: agent.folder_shown_as(name.casefold()) for name in agent.known_folders()}
        for name, path in shown.items():
            self.assertIn(path, ("", agent.known_folders()[name]))  # "" on a PC in another language
        self.assertEqual(agent.folder_shown_as("no such folder"), "")


class ADownloadThatIsGone(unittest.TestCase):
    def tidy(self, *looks):
        """looks: the files that are there, look by look; the last one stays."""
        slept, seen = [], list(looks)
        there = lambda since: [SimpleNamespace(name=name, stat=lambda: SimpleNamespace(st_ctime=time.time())) for name in (seen.pop(0) if len(seen) > 1 else seen[0])]
        with patch.object(agent, "TASK", SimpleNamespace(unwanted_downloads=[time.time()])), patch.object(agent, "new_downloads", side_effect=there), \
             patch.object(agent.file_changes, "recycle") as binned, patch.object(agent.time, "sleep", side_effect=slept.append):
            return agent.tidy_downloads(), sum(slept), binned.call_count

    def test_it_is_not_waited_for(self):
        said, waited, binned = self.tidy([])  # cancelled, or the user took it: looked for all 10 s
        self.assertEqual((said, binned), ("", 0))
        self.assertLessEqual(waited, 1)

    def test_one_that_is_still_coming_is(self):
        said, waited, binned = self.tidy(*[["a.zip.crdownload"]] * 12, [], ["a.zip"])  # between its two names there may be no file for a moment
        self.assertEqual(binned, 1)
        self.assertIn("a.zip", said)
        self.assertGreater(waited, 2)


class OnlyLookedUp(FastSetup):
    """A question that took many steps to look up: nothing was made, so there's nothing for a session that thinks to look over (2 to 4 s). Its answer is held against the pages."""
    READ = [("open_url", {"url": "https://shop.test"}), ("type_text", {"into": "Search", "text": "laptops", "enter": True}), ("click", {"name": "Laptop A", "kind": "link"}), ("scroll", {"direction": "down"}),
            ("find_on_page", {"text": "memory"}), ("press_keys", {"keys": "alt+left"}), ("click", {"name": "Laptop B", "kind": "listitem"}), ("press_keys", {"keys": "pagedown"}), ("wait", {"seconds": 0.01}),
            ("go_to", {"to": "Specs"}), ("switch_window", {"name": "Chrome"})]

    def looks(self, steps, seen="16 GB of memory"):
        def act(task, name, args):
            task.clicked_kind, task.box = args.get("kind", ""), {"kind": "textbox", "name": args["into"]} if name == "type_text" else None
            return {"ok": True}
        for name in ("unproven", "look_elsewhere", "review", "enough"):
            self.start(patch.object(live_mode.Task, name, return_value=""))
        self.start(patch.object(live_mode.Task, "act", act))
        asked = self.start(patch.object(live_mode.last_look, "look", return_value=""))
        self.fast("which of these two laptops has more memory", [call(name, **args) for name, args in steps] + [call("done", reply="Laptop B, with 16 GB.", missing=False, seen=seen)] * 2)
        self.assertEqual(self.finished[-1], "Laptop B, with 16 GB.")
        return asked.call_count

    def test_nothing_is_looked_over(self):
        self.assertGreaterEqual(len(self.READ), live_mode.last_look.FROM)
        self.assertEqual(self.looks(self.READ), 0)

    def test_where_something_may_have_changed_it_is(self):
        for step in (("click", {"name": "Add to basket", "kind": "button"}), ("type_text", {"into": "Message to Sam", "text": "B it is", "enter": True}), ("type_text", {"into": "Notes", "text": "B has 16 GB"}),
                     ("press_keys", {"keys": "ctrl+v"}), ("press_keys", {"keys": "enter"}), ("click", {"name": "that spot"})):
            self.assertEqual(self.looks([*self.READ, step]), 1, step)

    def test_the_checks_that_cost_nothing_come_first(self):
        order = []
        for name in ("claimed_missing", "not_on_disk", "unwritten"):
            self.start(patch.object(live_mode.Task, name, side_effect=lambda *a, name=name, **k: "" if name in order else order.append(name) or f"{name} isn't right"))
        self.start(patch.object(live_mode.last_look, "look", side_effect=lambda *a, **k: order.append("look") or ""))
        self.start(patch.object(live_mode.Task, "act", return_value={"ok": True}))
        self.fast("sort the invoices by year", [call("press_keys", keys=f"f{n % 9 + 3}") for n in range(live_mode.last_look.FROM)] + [call("done", reply="Sorted.")] * 4)
        self.assertEqual((order, self.finished), (["claimed_missing", "not_on_disk", "unwritten", "look"], ["Sorted."]))

    def test_and_where_the_answer_names_no_place_it_was_read(self):
        self.assertEqual(self.looks(self.READ, seen="nothing"), 1)


if __name__ == "__main__":
    unittest.main()
