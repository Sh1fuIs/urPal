"""After a step in an app the window got a fixed 0.2 s more before Gemini saw it. Gemini thinks during that time now, and what the window still did then is looked at before its
next step."""
import contextlib
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps
import live_mode
from test_fast_mode import WINDOW, FakeLive, FastSetup, call, control, quiet

OTHER = 222


def picture(shade):
    return agent.Colours(bytes([shade]) * 900)


class SlowGemini(FakeLive):
    """Takes a while to decide, as the real one does (0.5 s and more)."""

    def next(self, timeout):
        if self.script and isinstance(self.script[0], dict) and "toolCall" in self.script[0]:
            time.sleep(0.12)
        return super().next(timeout)


class ThinksWhileItWaits(FastSetup):
    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode, "SETTLE", 0.1))
        self.start(patch.object(agent, "STILL", 0.02))
        self.start(patch.dict(live_mode.ANSWERS, clear=True))
        self.start(patch.object(live_mode, "is_browser", side_effect=lambda hwnd: self.browser))
        self.start(patch.object(live_mode, "program_of", side_effect=lambda hwnd: self.program))
        self.start(patch.object(agent, "on_show", return_value=True))
        self.start(patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 1000)))
        self.browser, self.program = False, "mixer.exe"
        self.changes = {}  # seconds after the latest click: (how the window looks from then on, the window in front, what it lists)
        self.at, self.shade, self.front = None, 10, WINDOW
        self.start(patch.object(agent, "window_sample", side_effect=lambda hwnd, *a, **k: picture(self.now()[0])))
        self.start(patch.object(live_mode, "front_window", side_effect=lambda: self.now()[1]))
        self.start(patch.object(agent, "click_in_window", side_effect=self.clicked))
        self.controls = [control("button", "Mute", 100, 100), control("button", "Solo", 200, 100), control("button", "Close", 300, 100)]

    def now(self):
        for after in sorted(self.changes):
            if self.at and time.time() - self.at >= after:
                self.shade, self.front, listed = self.changes[after]
                self.controls = listed or self.controls
        return self.shade, self.front

    def clicked(self, where, x, y, label, double, emit, prompt, **k):
        self.clicks.append(label)
        self.at, self.shade = time.time(), self.shade + 40  # what the click did shows at once
        return agent.with_screenshot(WINDOW, {"ok": True})

    def play(self, *steps):
        live = SlowGemini([*steps, call("done", reply="ok")])
        with patch.object(live_mode, "Live", return_value=live):
            live_mode.run("mute and solo the first channel", quiet)
        return live

    def told(self, live):
        return [one["response"].get("held") for answer in live.answers for one in answer]

    def settle(self, name="click", stood=True, title="Documents - File Explorer", **args):
        """How long the wait after a step takes, and the task."""
        task = live_mode.Task("p", quiet)
        task.hwnd, task.glance = WINDOW, True
        agent.TASK.stood_still = (WINDOW, picture(10), time.time()) if stood else None
        began = time.time()
        task.settle(name, args, title)
        return time.time() - began, task

    def test_the_wait_goes_by_while_it_thinks(self):
        took, task = self.settle()
        self.assertLess(took, 0.05)
        self.assertFalse(task.moved_since([call("click", mark=1, name="Mute")]))
        self.assertGreaterEqual(self.settle(title="Another title")[0], 0.1)  # something else came up
        self.assertLess(self.settle("press_keys", stood=False, keys="ctrl+b")[0], 0.09)  # nobody has looked after keys: until it stands still
        self.browser = True
        self.assertGreaterEqual(self.settle()[0], 0.1)  # a page may load
        self.assertLess(self.settle("press_keys", keys="ctrl+b")[0], 0.05)
        self.assertGreaterEqual(self.settle("press_keys", keys="enter")[0], 0.1)

    def test_a_wait_needs_no_wait_after_it(self):
        self.assertLess(self.settle("wait", stood=False)[0], 0.02)

    def test_a_window_that_stands_still_costs_nothing(self):
        live = self.play(call("click", mark=1, name="Mute"), call("click", mark=2, name="Solo"))
        self.assertEqual((self.clicks, any(self.told(live))), (["Mute", "Solo"], False))

    def test_what_came_up_meanwhile_is_looked_at_first(self):
        self.changes = {0.09: (200, WINDOW, [control("button", "Yes, both", 400, 300), control("button", "No", 500, 300)])}
        live = self.play(call("click", mark=1, name="Mute"), call("click", mark=2, name="Solo"), call("click", mark=1, name="Yes, both"))
        self.assertEqual(self.clicks, ["Mute", "Yes, both"])
        self.assertIn("the page changed", self.told(live)[1])
        self.assertIn("Yes, both", str(live.answers[1]))  # and the new list came with it

    def test_a_window_that_came_to_the_front_is_the_one_worked_in(self):
        self.changes = {0.09: (200, OTHER, None)}
        live = self.play(call("click", mark=1, name="Mute"), call("click", mark=2, name="Solo"))
        self.assertEqual(self.clicks, ["Mute"])
        self.assertIn("the page changed", self.told(live)[1])

    def test_a_click_on_what_is_still_there_goes_on_but_not_the_same_one_again(self):
        self.changes = {0.09: (200, WINDOW, None)}
        self.play(call("click", mark=1, name="Mute"), call("click", mark=2, name="Solo"))
        self.assertEqual(self.clicks, ["Mute", "Solo"])
        self.clicks.clear()
        self.at, self.shade = None, 10
        live = self.play(call("click", mark=1, name="Mute"), call("click", mark=1, name="Mute"))
        self.assertEqual(self.clicks, ["Mute"])  # "nothing happened", it thought, from a picture that came too early
        self.assertTrue(self.told(live)[1])

    def test_a_program_that_is_often_late_gets_its_wait_again(self):
        self.assertLess(self.settle()[0], 0.05)
        live_mode.ANSWERS["mixer.exe", "click"][1] += 1
        self.assertGreaterEqual(self.settle()[0], 0.1)
        self.program = "another.exe"
        self.assertLess(self.settle()[0], 0.05)
        self.program = "mixer.exe"
        live_mode.ANSWERS["mixer.exe", "click"][0] = 20
        self.assertLess(self.settle()[0], 0.05)

    def test_enter_in_a_dialog_waits_for_no_results(self):
        task = live_mode.Task("p", quiet)
        task.hwnd, task.box = WINDOW, {"kind": "combobox", "name": "Dateiname:"}
        for window, waits in (("#32770", False), ("ApplicationFrameWindow", True)):
            with patch.object(desktop_apps, "class_name", return_value=window), patch.object(desktop_apps, "editor_page", return_value=0):
                self.assertEqual(task.waits_for_results("Speichern unter"), waits, window)

    def test_the_mouse_goes_back_as_soon_as_a_drag_has_landed(self):
        """After every drag 0.15 s went by, though it had rested at its end before letting go."""
        slept, let_go = [], []

        class Mouse(MagicMock):
            def GetAncestor(self, *_): return WINDOW  # noqa: N802,E704
            def GetForegroundWindow(self): return WINDOW  # noqa: N802,E704

            def mouse_event(self, kind, *_):
                if kind == 0x0004:
                    let_go.append(len(slept))
        with patch.object(desktop_apps, "user32", Mouse()), patch.object(desktop_apps.time, "sleep", side_effect=slept.append), patch.object(desktop_apps, "_move_mouse"), \
                patch.object(desktop_apps, "bring_to_front", return_value=True), patch.object(desktop_apps, "screen_point", side_effect=lambda h, x, y: (x, y)), \
                patch.object(desktop_apps, "spots_of", return_value=[]), patch.object(desktop_apps, "jarvis_hidden", lambda *_: contextlib.nullcontext()), \
                patch.object(desktop_apps, "clear_view", lambda *_: contextlib.nullcontext()):
            self.assertTrue(desktop_apps.drag(WINDOW, (100, 100), (400, 300))["ok"])
        self.assertLessEqual(sum(slept[let_go[0]:]), .06)


if __name__ == "__main__":
    unittest.main()
