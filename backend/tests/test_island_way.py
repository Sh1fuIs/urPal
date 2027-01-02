"""urPal's own island is on top of everything, and its clicks hit it instead of the box under it: YouTube's search box got no
word in four tries. It makes way for each click now (desktop_apps.make_way, Launcher.cs) and dives to a free place (dive.ts)."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import desktop_apps
import live_mode

ROOT = Path(__file__).resolve().parents[2]
ISLAND, APP, MAIN = 111, 222, 333  # MAIN: urPal's main window, an ordinary one
LAUNCHER = (ROOT / "backend/Launcher.cs").read_text(encoding="utf-8")


class Screen:
    """An app with urPal's island over part of it. The island opens up when it's asked, unless it's an old one."""

    def __init__(self, program="fast urpal.exe", answers=True):
        self.program, self.answers, self.open, self.asked, self.shown, self.placed, self.own = program, answers, set(), [], [], [], [ISLAND]

    def at(self, px, py):
        return ISLAND if px < 500 and (px, py) not in self.open else None

    def message(self, hwnd, message, wparam, spot, flags, wait, out):
        at = (spot & 0xFFFF, spot >> 16)
        self.asked.append((hwnd, message, at))
        if self.answers:
            self.open.add(at)
            out._obj.value = 1
        return 1


class MakesWay(unittest.TestCase):
    def on(self, screen):
        for target, name, value in [
                (desktop_apps, "urpal_at", screen.at), (desktop_apps.user32, "SendMessageTimeoutW", screen.message),
                (desktop_apps.user32, "ShowWindow", lambda hwnd, how: screen.shown.append((hwnd, how))),
                (desktop_apps.user32, "SetWindowPos", lambda hwnd, after, *a: screen.placed.append((hwnd, after))), (desktop_apps.time, "sleep", lambda s: None),
                (desktop_apps.user32, "GetWindowLongW", lambda hwnd, index: 0x8 if hwnd == ISLAND and index == -20 else 0), (desktop_apps.user32, "IsIconic", lambda hwnd: False),
                (desktop_apps.keys, "windows", lambda match: screen.own), (desktop_apps.keys, "program", lambda hwnd: screen.program)]:
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        return screen

    def test_it_opens_up_where_the_click_goes(self):
        screen = self.on(Screen())
        self.assertTrue(desktop_apps.make_way(420, 72))
        self.assertEqual(screen.asked, [(ISLAND, desktop_apps.MAKE_WAY, (420, 72))])
        self.assertIsNone(desktop_apps.urpal_at(420, 72))

    def test_a_spot_that_is_free_costs_nothing(self):
        screen = self.on(Screen())
        self.assertTrue(desktop_apps.make_way(900, 72))
        self.assertEqual(screen.asked, [])

    def test_an_island_that_does_not_answer_is_hidden_as_before(self):
        screen = self.on(Screen(answers=False))
        self.assertFalse(desktop_apps.make_way(420, 72))
        with desktop_apps.jarvis_hidden([(420, 72)]):
            self.assertEqual(screen.shown, [(ISLAND, 0)])
        self.assertEqual(screen.shown, [(ISLAND, 0), (ISLAND, 8)])

    def test_it_stays_on_the_screen_for_a_click(self):
        screen = self.on(Screen())
        with desktop_apps.jarvis_hidden([(420, 72), (430, 90)]):  # a drag has two ends
            self.assertIsNone(desktop_apps.urpal_at(420, 72))
            self.assertIsNone(desktop_apps.urpal_at(430, 90))
        self.assertEqual(screen.shown, [])

    def test_an_older_urpal_beside_it_is_hidden_as_before(self):
        screen = self.on(Screen(program="urpal.exe"))
        with desktop_apps.jarvis_hidden([(900, 72)]):
            self.assertEqual(screen.shown, [(ISLAND, 0)])
        self.assertEqual(screen.asked, [])

    def test_a_picture_still_hides_it(self):
        screen = self.on(Screen())
        with desktop_apps.jarvis_hidden():
            self.assertEqual(screen.shown, [(ISLAND, 0)])

    def test_the_main_window_goes_behind_the_others_and_is_never_put_on_top(self):
        screen = self.on(Screen())
        screen.own = [ISLAND, MAIN]
        with desktop_apps.jarvis_hidden():
            self.assertEqual(screen.shown, [(ISLAND, 0)])  # only the island goes off the screen
            self.assertEqual(screen.placed, [(MAIN, 1)])
        self.assertEqual(screen.shown, [(ISLAND, 0), (ISLAND, 8)])
        self.assertEqual(screen.placed, [(MAIN, 1), (ISLAND, -1)])

    def test_the_main_window_behind_another_is_no_part_of_a_picture(self):
        # Its place was blacked out in the pictures of a game in front of it.
        screen, pixels = self.on(Screen()), bytes(range(256)) * 4 * 4
        screen.own = [MAIN]

        def place(hwnd, rect):
            rect._obj.left, rect._obj.top, rect._obj.right, rect._obj.bottom = 0, 0, 32, 32
            return 1
        with patch.object(desktop_apps.user32, "GetWindowRect", place), patch.object(desktop_apps.user32, "IsWindowVisible", return_value=True), \
                patch.object(desktop_apps.user32, "GetWindowRgnBox", return_value=0), patch.object(desktop_apps, "shown_in_copies", return_value=True):
            for top, black in ((APP, False), (MAIN, True)):
                with patch.object(desktop_apps, "urpal_at", lambda x, y: top if top == MAIN else None):
                    self.assertEqual(desktop_apps.without_urpal(lambda: pixels, 0, 0, 32, 32)() != pixels, black)

    def test_every_way_to_click_asks_first(self):
        asked = []
        with patch.object(desktop_apps, "make_way", side_effect=lambda x, y: asked.append((x, y)) or True), \
                patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)), \
                patch.object(desktop_apps.user32, "WindowFromPoint", return_value=APP), patch.object(desktop_apps.user32, "GetAncestor", return_value=APP), \
                patch.object(agent.ui_tree, "press_at", return_value="Search"), patch.object(agent.ui_tree, "web_part", return_value=None), \
                patch.object(agent.ui_tree, "names_at", return_value=["Search"]):
            self.assertEqual(agent.press_in(APP, 420, 72), "Search")
            task = live_mode.Task.__new__(live_mode.Task)
            task.hwnd = APP
            self.assertEqual(task.moved_away({"name": "Search", "x": 421, "y": 73}), "")
        self.assertEqual(asked, [(420, 72), (421, 73)])

    def test_the_box_is_clicked_with_the_island_open_there(self):
        screen, clicked = self.on(Screen()), []
        import ui_focus
        with patch.object(desktop_apps, "bring_to_front", return_value=True), patch.object(desktop_apps, "clear_view"), \
                patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)), \
                patch.object(ui_focus, "what_is_at", side_effect=lambda x, y: "text" if not desktop_apps.urpal_at(x, y) else "other"), \
                patch.object(ui_focus, "focus_in_text_box", return_value=True), \
                patch.object(desktop_apps, "_mouse_at", side_effect=lambda hwnd, x, y, do, quick=False: clicked.append((x, y, desktop_apps.urpal_at(x, y))) or {"ok": True}):
            self.assertTrue(desktop_apps.click_text_box(APP, 420, 72)["ok"])
        self.assertEqual(clicked, [(420, 72, None)])
        self.assertEqual(screen.shown, [])  # taking it off the screen and back could take the cursor out of the box


class CursorLost(unittest.TestCase):
    LOST = {"ok": False, "error": "No text box has the cursor in 'YouTube', so nothing was typed."}

    def type(self, results, back=True):
        with patch.object(agent, "target_window", return_value=(APP, None)), patch.object(desktop_apps, "is_terminal", return_value=False), \
                patch.object(agent, "show_buddy"), patch.object(agent, "focus_already_in", return_value=False), \
                patch.object(agent.chrome_agents, "focus_at", return_value=False), patch.object(agent.answer_memory, "record_action"), \
                patch.object(desktop_apps, "click_text_box", return_value={"ok": True, "x": 420, "y": 80}), \
                patch.object(desktop_apps, "type_into", side_effect=results) as typed, patch.object(agent, "cursor_is_in", return_value="kind 50033"), \
                patch.object(agent, "back_in_box", return_value=back) as put, patch.object(agent, "with_screenshot", side_effect=lambda hwnd, r, wait: r), \
                patch.object(agent.time, "sleep"), patch.object(agent.desktop_keys, "title", return_value="YouTube"):
            result = agent.type_in_window("YouTube", "core", False, lambda *a, **k: None, "play core", at=(420, 72))
        return result, typed.call_count, [call.args[1:] for call in put.call_args_list]

    def test_it_goes_back_in_the_box_and_types(self):
        done = {"ok": True, "window": "YouTube"}
        self.assertEqual(self.type([self.LOST, done]), (done, 2, [(420, 80)]))  # where the click found the box

    def test_only_once(self):
        result, typed, _ = self.type([self.LOST, self.LOST])
        self.assertFalse(result["ok"])
        self.assertEqual(typed, 2)

    def test_nothing_is_typed_when_the_box_cannot_get_it_back(self):
        self.assertEqual(self.type([self.LOST], back=False)[1], 1)

    def test_a_box_that_keeps_the_cursor_pays_nothing(self):
        self.assertEqual(self.type([{"ok": True, "window": "YouTube"}])[1:], (1, []))


class OutOfThePicture(unittest.TestCase):
    """Real: the main window was gone from the user's own pictures of the screen for as long as urPal worked. Now it only goes out of the ones urPal takes."""
    MAIN, OTHER = 91, 92

    def asked(self, box, place=(100, 100, 900, 700), covers=lambda x, y: False, there=True, small=False):
        def rect(hwnd, out):
            out._obj.left, out._obj.top, out._obj.right, out._obj.bottom = place
            return 1
        sent, user32 = [], desktop_apps.user32
        with patch.object(desktop_apps, "main_window", return_value=self.MAIN if there else None), patch.object(user32, "IsWindowVisible", return_value=1), patch.object(user32, "IsIconic", return_value=small), \
                patch.object(user32, "GetWindowRect", side_effect=rect), patch.object(user32, "GetAncestor", side_effect=lambda hwnd, _: hwnd), \
                patch.object(user32, "WindowFromPoint", side_effect=lambda point: self.OTHER if covers(point.x, point.y) or not (place[0] <= point.x < place[2] and place[1] <= point.y < place[3]) else self.MAIN), \
                patch.object(user32, "SendMessageTimeoutW", side_effect=lambda hwnd, message, *_: sent.append((hwnd, message)) or 1):
            desktop_apps.out_of_picture(*box)
        return sent

    def test_it_goes_when_its_to_be_seen_there(self):
        gone = [(self.MAIN, desktop_apps.NOT_IN_THIS)]
        self.assertEqual(self.asked((0, 0, 1920, 1080)), gone)
        self.assertEqual(self.asked((850, 650, 1920, 1080)), gone)  # only a corner of it
        self.assertEqual(self.asked((0, 0, 1920, 1080), covers=lambda x, y: x < 600), gone)  # half of it behind another window

    def test_otherwise_its_left_alone(self):
        self.assertEqual(self.asked((1000, 0, 1920, 1080)), [])  # beside it
        self.assertEqual(self.asked((0, 0, 1920, 1080), covers=lambda x, y: True), [])  # behind the window that's looked at
        self.assertEqual(self.asked((0, 0, 1920, 1080), small=True), [])
        self.assertEqual(self.asked((0, 0, 1920, 1080), there=False), [])

    def test_every_picture_asks_first(self):
        import read_screen
        with patch.object(desktop_apps, "out_of_picture", side_effect=InterruptedError) as asks, self.assertRaises(InterruptedError):
            read_screen.grab(10, 20, 30, 40)
        asks.assert_called_once_with(10, 20, 40, 60)

    def test_a_folder_of_the_same_name_isnt_it(self):
        found = iter([self.OTHER, self.MAIN])
        with patch.object(desktop_apps, "main_found", [None, -99.0]), patch.object(desktop_apps.user32, "FindWindowExW", side_effect=lambda *_: next(found, None)), \
                patch.object(desktop_apps.keys, "program", side_effect=lambda hwnd: "fast urpal.exe" if hwnd == self.MAIN else "explorer.exe"):
            self.assertEqual(desktop_apps.main_window(), self.MAIN)

    def test_its_back_by_itself_and_stays_out_only_while_urpal_works(self):
        window = (ROOT / "backend/MainWindow.cs").read_text(encoding="utf-8")
        self.assertIn("back.Tick += delegate { Gone(false); };", window)
        self.assertIn("if (leaves) Gone(true);", window)
        self.assertIn("main.Unseen(unseen && !recorded.Checked);", LAUNCHER)  # "Show in screen recordings" still keeps it in all of them


class Launcher(unittest.TestCase):
    def test_both_sides_know_the_message(self):
        names = re.findall(r'RegisterWindowMessageW\("([^"]+)"\)', (ROOT / "backend/desktop_apps.py").read_text(encoding="utf-8"))
        self.assertEqual(len(names), 2)
        for name in names:
            self.assertIn(f'RegisterWindowMessage("{name}")', LAUNCHER + (ROOT / "backend/MainWindow.cs").read_text(encoding="utf-8"))

    def test_the_island_makes_way(self):
        self.assertIn("window.InTheWay = spot => {", LAUNCHER)
        self.assertIn("InTheWay == null) { base.WndProc", LAUNCHER)

    def test_the_page_is_told_after_the_answer(self):
        self.assertIn("BeginInvoke(InTheWay, spot)", LAUNCHER)  # the click never waits for the animation
        dive = (ROOT / "frontend/project/lib/jarvis/use-dive.ts").read_text(encoding="utf-8")
        self.assertIn("urpal-in-the-way", LAUNCHER)
        self.assertIn("'urpal-in-the-way'", dive)

    def test_the_open_spots_stay_open_when_the_shape_changes(self):
        self.assertEqual(len(re.findall(r"\bwindow\.Region = ", LAUNCHER)), 0)  # always through Shape, which keeps them

    def test_the_water_it_leaves_is_seen(self):
        self.assertIn("dialog[open], .dive-water", LAUNCHER)
        self.assertIn("'dive-water'", (ROOT / "frontend/project/lib/jarvis/dive.ts").read_text(encoding="utf-8"))


@unittest.skipUnless(shutil.which("node"), "needs node")
class FreePlace(unittest.TestCase):
    POND, SCREEN = {"width": 400, "height": 186}, {"width": 1440, "height": 810}

    def ask(self, *cases):
        file = ROOT / "frontend/project/lib/jarvis/free-place.ts"
        ran = subprocess.run(["node", "--no-warnings", str(Path(__file__).with_name("free_place.mjs")), str(file)], input=json.dumps(
            [{"island": self.POND, "screen": self.SCREEN, "at": [0, 0], **case} for case in cases]), capture_output=True, text=True, timeout=60)
        if "ERR_UNKNOWN_FILE_EXTENSION" in ran.stderr:
            self.skipTest("this node can't read TypeScript")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return json.loads(ran.stdout)

    def test_it_never_comes_up_on_the_spot(self):
        spots = [[x, y] for x in range(0, 1440, 45) for y in range(0, 810, 45)]
        homes = [[0, 0], [-504, 0], [504, 340]]
        cases = [{"spots": [spot], "at": at} for spot in spots for at in homes]
        for case, to in zip(cases, self.ask(*cases)):
            left, top = 720 - 200 + (to or case["at"])[0], 8 + (to or case["at"])[1]
            (x, y), = case["spots"]
            self.assertFalse(left <= x <= left + 400 and top <= y <= top + 186, (case, to))
            self.assertTrue(0 <= left and left + 400 <= 1440 and top + 186 <= 810, (case, to))  # and all of it is on the screen

    def test_it_stays_when_it_is_not_in_the_way(self):
        self.assertEqual(self.ask({"spots": [[720, 500]]}, {"spots": []}), [None, None])

    def test_it_goes_where_urpal_did_not_just_click(self):
        left, right = self.ask({"spots": [[720, 100], [1300, 60]]}, {"spots": [[720, 100], [100, 60]]})
        self.assertEqual((left, right), ([-504, 0], [504, 0]))

    def test_a_small_screen_still_has_a_place(self):
        to, = self.ask({"screen": {"width": 600, "height": 700}, "spots": [[300, 60]]})
        self.assertEqual(to, [0, 294])


if __name__ == "__main__":
    unittest.main()
