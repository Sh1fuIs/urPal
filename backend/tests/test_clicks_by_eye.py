"""Clicks on things Windows knows nothing of (a game's own buttons), aimed by eye. Real: 37 s of clicks in one app, each with a close-up first, and none of them landed."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import time
import unittest
from unittest.mock import patch

import agent
import desktop_apps
import live_mode
import ui_tree
from test_fast_mode import FastTask, call, control

DARK, BLUE, WHITE = (32, 34, 39), (51, 136, 255), (255, 255, 255)


def picture(boxes, wide=1000, high=1000):
    """window_sample() of a window drawn with (left, top, right, bottom, colour) boxes, later ones on top."""
    def look(hwnd, width=64, rect=None):
        left, top, w, h = rect or (0, 0, wide, high)
        across, down = min(width, w), max(1, min(width, w) * h // w)
        rows = []
        for y in range(down):
            for x in range(across):
                px, py = left + x * w // across, top + y * h // down
                rows.append(next((c for l, t, r, b, c in reversed(boxes) if l <= px < r and t <= py < b), DARK))
        return agent.Colours(bytes(c[part] for part in (2, 1, 0) for c in rows))
    return look


class ClicksByEye(FastTask):
    """The whole way, with a session that's played."""
    for _name in [n for n in dir(FastTask) if n.startswith("test_")]:
        locals()[_name] = None  # only its tools are wanted here: its tests run in their own file

    def play(self, *calls, empty=False, checks=(), look=None):
        results = iter(checks)

        def click(where, x, y, name, double, emit, prompt, **rest):
            self.clicks.append((name, x, y, double))
            check = next(results, "")
            return dict({"ok": True}, **({"check": check} if check else {}))
        with patch.object(live_mode.Task, "nothing_there", return_value=empty), patch.object(live_mode, "is_browser", return_value=False), \
                patch.object(agent, "click_in_window", side_effect=click), patch.object(agent, "window_sample", side_effect=look or (lambda *a, **k: b"")):
            return self.fast("press play", [*calls, call("done", reply="Pressed Play.")])

    def test_where_windows_lists_nothing_its_clicked_at_once(self):
        self.controls = [control("button", "Close", 985, 15)]  # the window's own button, far away
        live = self.play(call("click", name="Play", x=463, y=161))
        self.assertEqual(self.clicks, [("Play", 463, 161, False)])
        self.assertEqual(live.answers[0][0]["response"]["clicked"], "at the spot where you see it")

    def test_these_still_get_a_close_up_first(self):
        near = [control("button", "Next", 480, 200)]
        for controls, name, extra, empty in ((near, "Play", {}, False), ([], "Play", {}, True), ([], "Delete account", {}, False), ([], "Play", {"final": True}, False)):
            with self.subTest(name=name, controls=len(controls), extra=extra, empty=empty):
                self.controls, self.clicks[:] = controls, []
                live = self.play(call("click", name=name, x=463, y=161, **extra), empty=empty)
                self.assertEqual(self.clicks, [])
                self.assertIn("close-up", live.answers[0][0]["response"]["closeup"])

    def test_a_dead_button_gets_two_tries_and_no_more(self):
        self.controls = []
        live = self.play(call("click", name="Play", x=463, y=161), call("click", name="Play", x=470, y=161), call("click", name="Play", closeup_x=500, closeup_y=500),
                         call("click", name="Play", x=480, y=160), call("click", name="Play", closeup_x=520, closeup_y=500), checks=[agent.NO_CHANGE, agent.NO_CHANGE])
        said = [a[0]["response"] for a in live.answers[:5]]
        self.assertEqual(len(self.clicks), 2)
        self.assertIn("close-up", said[1]["closeup"])  # the second try looks closer
        for refused in said[3:5]:
            self.assertIn("clicked twice", refused["error"])

    def test_on_another_page_it_may_be_tried_again(self):
        self.controls, shown = [], [DARK]
        task = live_mode.Task.__new__(live_mode.Task)
        task.hwnd, task.closeup, task.missed, task.doubted, task.canvas = 7, None, {("Game", "play")}, {("Game", "play")}, None
        look = lambda *a, **k: picture([(0, 0, 1000, 1000, shown[0])])(7)
        with patch.object(agent, "window_sample", side_effect=look), patch.object(live_mode.Task, "title", return_value="Game"), patch.object(agent, "visible_controls", return_value=[]), \
                patch.object(live_mode, "is_browser", return_value=False), patch.object(live_mode.Task, "address_bar", return_value=None), \
                patch.object(live_mode.Task, "sure_aim", return_value=False), patch.object(live_mode.Task, "close_up", return_value={"ok": False, "closeup": b"x"}):
            task.vain_look = look()
            self.assertIn("clicked twice", task.click("Game", {"name": "Play", "x": 463, "y": 161})["error"])
            shown[0] = BLUE
            self.assertIn("closeup", task.click("Game", {"name": "Play", "x": 463, "y": 161}))
            self.assertEqual((task.missed, task.doubted), (set(), set()))


    def on_a_page(self, *calls, checks=(), look=None, said="click the youtube link", listed=()):
        """The same in a browser, where a page lists other things than the one that's meant."""
        self.controls, results = [control("button", "Close", 985, 15), *listed], iter(checks)

        def click(where, x, y, name, double, emit, prompt, **rest):
            self.clicks.append((name, x, y, double))
            check = next(results, "")
            return dict({"ok": True}, **({"check": check} if check else {}))
        with patch.object(live_mode.Task, "nothing_there", return_value=False), patch.object(live_mode, "is_browser", return_value=True), \
                patch.object(agent, "click_in_window", side_effect=click), patch.object(agent, "window_sample", side_effect=look or (lambda *a, **k: b"")):
            return self.fast(said, [*calls, call("done", reply="It is open.")])

    def test_on_a_page_a_guess_gets_a_close_up_also_when_they_named_it(self):
        """Real: "YouTube link" on a story, which the page doesn't list. They had said those words, so three guesses went without a close-up."""
        live = self.on_a_page(call("click", name="YouTube link", x=500, y=690), call("click", name="YouTube link", closeup_x=400, closeup_y=300))
        self.assertIn("closeup", live.answers[0][0]["response"])
        self.assertEqual([(name, double) for name, x, y, double in self.clicks], [("YouTube link", False)])
        self.assertNotEqual(self.clicks[0][1:3], (500, 690))  # where it is in the close-up

    def test_a_miss_is_known_by_its_place_whatever_its_called_and_while_the_picture_moves(self):
        self.controls, moving = [], iter(range(10 ** 6))
        look = lambda *a, **k: agent.Colours(bytes([next(moving) * 90 % 256]) * 3 * 64 * 64)  # a video: never the same twice
        live = self.play(call("click", name="Play", x=463, y=161), call("click", name="Press play", x=470, y=170), checks=[agent.NO_CHANGE], look=look)
        self.assertEqual(self.clicks, [("Play", 463, 161, False)])
        self.assertIn("closeup", live.answers[1][0]["response"])

    def test_another_place_is_clicked_at_once_as_before(self):
        self.controls = []
        self.play(call("click", name="Play", x=463, y=161), call("click", name="Play all", x=463, y=400), checks=[agent.NO_CHANGE])
        self.assertEqual([spot[:3] for spot in self.clicks], [("Play", 463, 161), ("Play all", 463, 400)])

    ROW, LINK = "Priya 9:24 am https://example.com/trips/Kx81VbQq2HcZ", "https://example.com/trips/Kx81VbQq2HcZ#from_chat"

    def test_an_address_with_a_space_in_it_is_still_that_link(self):
        """Real: the right address, with a space that wasn't there, and a guess on the chat list: the chat was clicked instead of the link."""
        listed = [control("listitem", self.ROW, 128, 229), control("link", self.LINK, 871, 860)]
        for named in ("https://example.com/trips/Kx81V bQq2HcZ#from_chat", self.LINK):
            with self.subTest(named):
                self.clicks[:] = []
                self.on_a_page(call("click", name=named, x=128, y=229), said="open the link", listed=listed)
                self.assertEqual([spot[1:3] for spot in self.clicks], [(871, 860)])

    def test_a_row_that_only_shows_the_address_opens_first_and_then_its_the_link(self):
        listed = [control("listitem", self.ROW, 128, 229), control("link", self.LINK, 871, 860)]
        self.on_a_page(call("click", mark=2, name=self.ROW), call("click", mark=2, name=self.ROW, double=True), said="open the link", listed=listed)
        self.assertEqual([spot[1:] for spot in self.clicks], [(128, 229, False), (871, 860, False)])


class WhichLink(unittest.TestCase):
    def test_only_one_that_is_sure(self):
        def there(*names):
            return [control("link", name, 100 * n, 100) for n, name in enumerate(names)]
        one, two = "https://example.com/trips/Kx81VbQq2HcZ", "https://example.com/trips/Kx81VbQq2Hother"
        for names, asked, found in (((one, two), one, one), ((one,), "www.example.com/trips/Kx81VbQq2HcZ/", one), ((one, one), one, one), ((one,), one[:-4], one),
                                    ((one, two), "https://example.com/trips/Kx81VbQq2H", None), ((one,), "https://example.com", None), ((one,), "trips", None), ((one + "#food", one + "#hotels"), one + "#hotels", one + "#hotels"), ((one,), "", None),
                                    (("Trips",), one, None)):
            with self.subTest(asked=asked, names=names):
                item = live_mode.link_to(there(*names), asked)
                self.assertEqual(item and item["name"], found)


del FastTask


class EmptySpots(unittest.TestCase):
    """A button, an icon or a picture is clicked at once; an empty part of the window isn't."""
    BOXES = [(300, 120, 600, 190, BLUE), (440, 140, 470, 170, WHITE), (10, 60, 30, 80, WHITE), (10, 110, 30, 130, WHITE), (0, 0, 1000, 40, BLUE)]

    def empty(self, x, y):
        task = live_mode.Task.__new__(live_mode.Task)
        task.hwnd = 7
        with patch.object(agent, "window_sample", side_effect=picture(self.BOXES)), patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)):
            return task.nothing_there(x, y)

    def test_what_counts_as_empty(self):
        for x, y, wanted in ((455, 155, False), (360, 155, False), (20, 70, False), (20, 95, True), (800, 600, True), (700, 155, True)):
            self.assertEqual(self.empty(x, y), wanted, (x, y))

    def test_it_takes_no_time_to_speak_of(self):
        self.empty(800, 600)
        look = picture(self.BOXES)(7, live_mode.EMPTY_WIDTH, (690, 490, 220, 220))
        task = live_mode.Task.__new__(live_mode.Task)
        task.hwnd = 7
        with patch.object(agent, "window_sample", return_value=look), patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)):
            began = time.perf_counter()
            self.assertTrue(task.nothing_there(800, 600))
            self.assertLess(time.perf_counter() - began, 0.2)

    def test_a_window_that_cant_be_seen_gets_the_close_up(self):
        task = live_mode.Task.__new__(live_mode.Task)
        task.hwnd = 7
        with patch.object(desktop_apps, "screen_point", side_effect=ValueError):
            self.assertTrue(task.nothing_there(500, 500))


class LitUp(unittest.TestCase):
    """A button that only lights up under the mouse did nothing."""

    def judged(self, *looks):
        looks, last = list(looks), [None]

        def look(*a, **k):
            last[0] = looks.pop(0) if looks else last[0]
            return picture(last[0])(7)
        before = picture([(300, 120, 600, 190, BLUE)])(7)
        with patch.object(agent, "window_sample", side_effect=look), patch.object(agent, "spot_look", return_value=(b"", ())), patch.object(agent, "busy_for", return_value=0), \
                patch.object(agent, "PRESS_CHECK", 0.1), patch.object(agent, "page_answered", return_value=False):
            began = time.time()
            return agent.click_did_nothing(7, before, None, 450, 155), time.time() - began

    def test_the_light_goes_and_nothing_happened(self):
        dead, lit = [(300, 120, 600, 190, BLUE)], [(300, 120, 600, 190, WHITE)]
        self.assertTrue(self.judged(lit, dead)[0])

    def test_a_menu_that_stays_open_did_happen(self):
        self.assertFalse(self.judged([(300, 120, 600, 190, BLUE), (300, 190, 600, 400, WHITE)])[0])

    def test_a_new_page_is_seen_at_once(self):
        nothing, took = self.judged([(0, 0, 1000, 1000, WHITE)])
        self.assertFalse(nothing)
        self.assertLess(took, 0.1)


class Held(unittest.TestCase):
    """How long the button is held, and which check follows."""

    def click(self, **how):
        done, checked = [], []
        with patch.object(agent, "target_window", return_value=(7, None)), patch.object(agent.desktop_keys, "title", return_value="Game"), patch.object(agent.desktop_keys, "program", return_value="game.exe"), \
                patch.object(agent, "final_at", return_value=""), patch.object(agent, "press_in", return_value=None), patch.object(agent, "on_show", return_value=True), patch.object(agent, "show_buddy"), \
                patch.object(agent, "window_sample", return_value=b"same"), patch.object(agent, "spot_look", return_value=(b"", ())), patch.object(agent, "with_screenshot", side_effect=lambda hwnd, r, *a: r), \
                patch.object(agent, "log_line"), patch.object(agent.answer_memory, "record_action"), patch.object(agent.chrome_agents, "press_at", return_value=None), \
                patch.object(desktop_apps, "click", side_effect=lambda hwnd, x, y, double, hold=0: done.append(hold) or {"ok": True}), \
                patch.object(agent, "click_did_nothing", side_effect=lambda *a: checked.append("by eye") or True), patch.object(agent, "press_did_nothing", side_effect=lambda *a: checked.append("usual") or False):
            agent.TASK.spots, agent.TASK.streak, agent.TASK.waited = [], ("", 0), False
            ui_tree.LAST.miss = "nothing pressable at the spot"
            result = agent.click_in_window("Game", 463, 161, "Play", how.pop("double", False), lambda *a, **k: None, "press play", **how)
        self.addCleanup(setattr, agent.TASK, "waited", False)
        return done, checked, result.get("check"), agent.TASK.waited

    def test_by_eye_the_button_is_held_and_judged(self):
        self.assertEqual(self.click(by_eye=True), ([desktop_apps.DRAWING_HOLD], ["by eye"], agent.NO_CHANGE, True))

    def test_everything_else_stays_as_it_was(self):
        self.assertEqual(self.click(), ([0], ["usual"], None, False))
        self.assertEqual(self.click(by_eye=True, in_drawing=True), ([desktop_apps.DRAWING_HOLD], ["usual"], None, False))
        self.assertEqual(self.click(by_eye=True, double=True)[0], [0])


if __name__ == "__main__":
    unittest.main()
