"""Windows that aren't on any screen, or that go while their picture is being made: they never keep the others from being read. Real (Dec 28): one window that was off the screen just then, and the
whole plan for a long request was lost, though the five others stood there to be read."""
import unittest
from unittest.mock import patch

import _isolate  # noqa: F401
import foresight

BESIDE, ONE, TWO = 11, 12, 13


class BesideTheScreen(unittest.TestCase):
    def setUp(self):
        self.gone, self.lines = set(), []
        for patcher in (patch.object(foresight.desktop_apps.keys, "windows", lambda fits: [h for h in (BESIDE, ONE, TWO)]), patch.object(foresight.desktop_apps, "cloaked", lambda hwnd: False),
                        patch.object(foresight.desktop_apps, "describe", lambda hwnd: {"title": f"Lista {hwnd}", "app": "planner"}), patch.object(foresight.desktop_apps, "user32"),
                        patch.object(foresight.window_set, "seen", lambda hwnd: (-9000, 0, -8000, 700) if hwnd == BESIDE else (0, 0, 700, 700) if hwnd == ONE else (700, 0, 1400, 700)),
                        patch.object(foresight.window_set, "room", lambda hwnd: (0, 0, 1400, 700)), patch.object(foresight.desktop_apps, "visible_rect", self.visible),
                        patch.object(foresight.window_set, "shot", lambda hwnd: (b"\1" * 16, 2, 2)), patch.object(foresight.window_set, "empty", lambda *shot: False),
                        patch.object(foresight.window_set, "one_picture", self.picture), patch.object(foresight, "words", lambda hwnd, shot, places=False: f"the words of {hwnd}"),
                        patch.object(foresight.agent, "log_line", self.lines.append)):
            patcher.start()
            self.addCleanup(patcher.stop)
        foresight.desktop_apps.user32.IsIconic.return_value = 0

    def visible(self, hwnd):
        if hwnd == BESIDE or hwnd in self.gone:
            raise ValueError("The window is off screen or minimised.")
        return 0, 0, 700, 700

    def picture(self, hwnd, shot, across):
        self.visible(hwnd)
        return b"\x89PNG"

    def test_one_that_is_on_no_screen_isnt_in_view(self):
        self.assertEqual([one["hwnd"] for one in foresight.windows()], [ONE, TWO])

    def test_one_that_goes_meanwhile_is_left_out_and_the_others_are_read(self):
        found = foresight.windows()
        self.gone.add(ONE)
        with patch.object(foresight, "windows", lambda: found):
            told = foresight.pictures(ONE)[1]
        self.assertEqual([(one["hwnd"], said) for one, _, said in told], [(TWO, f"the words of {TWO}")])
        self.assertTrue(any("left out of the pictures" in line for line in self.lines), self.lines)

    def test_all_of_them_when_all_stand_there(self):
        self.assertEqual([one["hwnd"] for one, _, _ in foresight.pictures(TWO)[1]], [TWO, ONE])


if __name__ == "__main__":
    unittest.main()
