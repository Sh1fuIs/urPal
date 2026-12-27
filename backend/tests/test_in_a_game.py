"""A window that lists nothing for Windows, a game say. Real: "click not now" pressed escape and waited 19 s, "click play" clicked "DAY", "Dragon" pressed c and was "done"."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import time
import unittest
from unittest.mock import patch

import agent
import desktop_apps
import live_mode
from test_fast_mode import control


def in_game(prompt="", **more):
    task = live_mode.Task.__new__(live_mode.Task)
    task.hwnd, task.prompt, task.part, task.done, task.closeup, task.canvas = 7, prompt, "", [], None, None
    task.missed, task.doubted, task.bare = set(), set(), {7: {"title": "Game", "since": 0, "asked": 0, "times": 9, "items": []}}
    for name, value in more.items():
        setattr(task, name, value)
    return task


class AskedOnce(unittest.TestCase):
    """Asking such a window for its list takes 0.2 to 0.9 s."""

    def setUp(self):
        self.asked, self.items, self.now, self.browser, self.name = 0, [], 1000.0, False, "Game"
        for p in (patch.object(agent, "visible_controls", side_effect=self.controls), patch.object(live_mode, "is_browser", side_effect=lambda h: self.browser),
                  patch.object(live_mode.Task, "title", side_effect=lambda *a: self.name), patch.object(live_mode.time, "time", side_effect=lambda: self.now),
                  patch.object(desktop_apps, "visible_rect", return_value=(0, 100, 900, 600))):
            p.start()
            self.addCleanup(p.stop)
        self.task = in_game()
        self.task.bare = {}

    def controls(self, hwnd):
        self.asked += 1
        return self.items

    def test_a_click_right_after_the_list_doesnt_ask_again(self):
        self.task.listed()
        self.now += 1
        self.assertEqual((self.task.listed(just_now=True), self.asked, self.task.lists_nothing()), ([], 1, True))
        self.now += 5
        self.task.listed(just_now=True)
        self.assertEqual(self.asked, 2)

    def test_after_a_while_its_asked_only_now_and_then(self):
        for _ in range(4):
            self.task.listed()
            self.now += 1.5
        self.assertEqual(self.asked, 3)
        self.now += 5
        self.task.listed()
        self.assertEqual(self.asked, 4)

    def test_an_ordinary_window_is_asked_every_time(self):
        for self.items, self.browser in (([dict(control("button", "Save", 100, 300), rect=(0, 300, 50, 330))], False), ([], True)):
            self.asked = 0
            for _ in range(5):
                self.task.listed(just_now=True)
                self.now += 1
            self.assertEqual((self.asked, self.task.lists_nothing()), (5, False))

    def test_its_title_bar_alone_doesnt_count_and_another_title_is_asked(self):
        self.items = [dict(control("button", n, 900, 10), rect=(800, 101, 850, 140)) for n in ("Minimize", "Maximize", "Close")]
        self.assertEqual(len(self.task.listed()), 3)
        self.assertTrue(self.task.lists_nothing())
        self.name = "Game - settings"
        self.task.listed(just_now=True)
        self.assertEqual(self.asked, 2)


class Waiting(unittest.TestCase):
    def wait(self, bare, moves=True):
        task = in_game()
        task.emit, task.calm, task.waits, task.coming = (lambda *a, **k: None), None, 0, None
        task.bare = task.bare if bare else {}
        looks = iter(range(10 ** 6))
        with patch.object(live_mode, "WAIT_STEP", 0.02), patch.object(live_mode.Task, "look", side_effect=lambda *a: next(looks)), patch.object(live_mode, "screen_moved", return_value=moves), \
                patch.object(live_mode, "is_browser", return_value=False), patch.object(agent, "stopping", return_value=None), patch.object(live_mode, "WAIT_STILL", 0.1):
            began = time.time()
            return task.wait(1, "the pop-up to close"), time.time() - began

    def test_a_game_isnt_waited_for(self):
        result, took = self.wait(True)
        self.assertEqual(result["check"], live_mode.MOVES_BY_ITSELF)
        self.assertLess(took, 0.5)

    def test_any_other_window_and_one_that_stands_still_as_before(self):
        self.assertIn("still changing", self.wait(False)[0]["screen"])
        self.assertEqual(self.wait(True, moves=False)[0]["screen"], "stopped changing")


class Keys(unittest.TestCase):
    def refused(self, said, keys, asked=None, **more):
        with patch.object(agent, "log_line"):
            return bool(in_game(said, **more).guessed_key(keys, asked))

    def test_a_guess_isnt_pressed(self):
        for said, keys, asked in (("click not now", "escape", None), ("click not now", "escape", "user: click not now"), ("play the game", "enter", "user: play the game"),
                                  ("dragon", "c", None), ("dragon", "c", "user: tackle him"), ("dragon", "c", "screen:"), ("play", "tab,tab,enter", None)):
            self.assertTrue(self.refused(said, keys, asked), (said, keys, asked))

    def test_what_they_or_the_screen_ask_for_is(self):
        for said, keys, asked in (("press escape", "escape", "user: press escape"), ("okay press Enter now", "enter", "user: press enter"), ("punch him", "x", "screen: X Punch"),
                                  ("jump over it", "space", "user: jump"), ("save it", "ctrl+s", None), ("spring", "space", "spring")):
            self.assertFalse(self.refused(said, keys, asked), (said, keys, asked))

    def test_other_windows_and_after_typing_as_before(self):
        self.assertFalse(self.refused("click not now", "escape", bare={}))
        self.assertFalse(self.refused("say hello", "enter", typed_all=["hello"]))


class TheirWord(unittest.TestCase):
    def test_a_name_they_didnt_say_is_looked_at_closer(self):
        for said, label, sure in (("click play", "Play button", True), ("click play", "DAY", False), ("click later", "LATER", True), ("play the game", "JUST PICK", False), ("click ok", "OK", True)):
            with patch.object(live_mode.Task, "title", return_value="Game"), patch.object(live_mode.Task, "nothing_there", return_value=False), patch.object(live_mode, "is_browser", return_value=False):
                self.assertEqual(in_game(said).sure_aim([], 460, 240, label, {}), sure, (said, label))


class Done(unittest.TestCase):
    def test_the_next_spoken_task_starts_without_it(self):
        task = in_game("punch", unseen="pressing x")
        task.unseen_told = task.done
        task.start_over()
        self.assertEqual((task.unseen, task.unseen_told), (None, None))

    def test_what_nothing_shows_is_asked_about_once(self):
        task = in_game("punch", unseen="pressing x")
        done = {"reply": "I performed the punch action.", "missing": False, "seen": "nothing"}
        self.assertIn("pressing x", task.unseen_work(done))
        self.assertEqual(task.unseen_work(done), "")

    def test_nothing_is_asked_when_its_seen_said_or_proven(self):
        for more, unseen in (({"seen": "picture: the game's own screen"}, "pressing x"), ({"reply": "I pressed x, but I can't see whether it worked."}, "pressing x"), ({"missing": True}, "pressing x"), ({}, None)):
            task = in_game("punch", unseen=unseen)
            self.assertEqual(task.unseen_work({"reply": "Punched.", "missing": False, "seen": "nothing", **more}), "", more)

    def test_a_click_that_showed_nothing_is_remembered_and_one_that_did_isnt(self):
        for judged, page, wanted in ((None, False, "the click on 'Play'"), (False, False, "the click on 'Play'"), (True, False, "the click on 'Play'"), (True, True, None)):
            task = in_game("click play", emit=None)

            def click(*a, **k):
                self.assertTrue(k["bare"])
                agent.TASK.judged, agent.TASK.new_page = judged, page
                return {"ok": True}
            with patch.object(agent, "click_in_window", side_effect=click), patch.object(agent, "window_sample", return_value=b"after"):
                task.click_spot("Game", 460, 240, "Play", False, {}, False)
            self.assertEqual((task.unseen, task.unseen_look), (wanted, b"after" if judged else None))
        self.addCleanup(setattr, agent.TASK, "judged", None)


    def test_a_window_that_goes_on_changing_proves_nothing(self):
        # My own always moving window: a click on nothing "worked", as something moved right after it.
        for now, asked in ((b"after", False), (b"other", True)):
            task = in_game("click play", unseen="the click on 'Play'", unseen_look=b"after")
            with patch.object(agent, "window_sample", return_value=now), patch.object(live_mode, "screen_moved", side_effect=lambda a, b: a != b):
                self.assertEqual(bool(task.unseen_work({"reply": "Clicked.", "missing": False, "seen": "nothing"})), asked)
                self.assertEqual(bool(task.unseen), asked)


class NoQuestions(unittest.TestCase):
    def test_windows_isnt_asked_for_a_button_it_doesnt_know(self):
        for bare in (True, False):
            with patch.object(agent, "target_window", return_value=(7, None)), patch.object(agent.desktop_keys, "title", return_value="Game"), patch.object(agent.desktop_keys, "program", return_value="game.exe"), \
                    patch.object(agent, "final_at", return_value="") as safe, patch.object(agent, "press_in", return_value=None) as asked, patch.object(agent, "on_show", return_value=True), \
                    patch.object(agent, "show_buddy"), patch.object(agent, "window_sample", return_value=b"same"), patch.object(agent, "spot_look", return_value=(b"", ())), \
                    patch.object(agent, "with_screenshot", side_effect=lambda hwnd, r, *a: r), patch.object(agent, "log_line"), patch.object(agent.answer_memory, "record_action"), \
                    patch.object(agent.chrome_agents, "press_at", return_value=None), patch.object(desktop_apps, "click", return_value={"ok": True}), patch.object(agent, "click_did_nothing", return_value=False):
                agent.TASK.spots, agent.TASK.streak = [], ("", 0)
                agent.click_in_window("Game", 463, 161, "Play", False, lambda *a, **k: None, "press play", by_eye=True, bare=bare)
            self.assertEqual((asked.called, safe.called, agent.TASK.judged), (not bare, True, True))  # a send or delete button there is still found
        self.addCleanup(setattr, agent.TASK, "judged", None)
        self.addCleanup(setattr, agent.TASK, "waited", False)


if __name__ == "__main__":
    unittest.main()
