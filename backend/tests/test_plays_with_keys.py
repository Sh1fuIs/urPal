"""Playing a game. Real, by voice: "fly the kite" took 57 s and then 27 s for nothing. The game's screen said "Fly the kite E"; F was pressed instead, and 11 of 13 keys were stopped as a guess,
E among them, for want of a reason or with one that quoted both the user and the screen."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import time
import unittest
from unittest.mock import patch

import agent
import live_mode
import read_screen
from test_in_a_game import Reading, in_game


def at(name, left, top, wide=None, kind="words"):
    return {"kind": kind, "name": name, "rect": (left, top, left + (wide or 12 * len(name)), top + 24)}


class NamedOnTheScreen(unittest.TestCase):
    def test_a_key_is_known_by_how_its_written(self):
        for line, keys in (("Fly the kite E", {"e": "Fly the kite"}), ("[Q] Drop it", {"q": "Drop it"}), ("E - Fly the kite", {"e": "Fly the kite"}), ("E: fly the kite", {"e": "fly the kite"}),
                           ("Press Shift to run", {"shift": "Press to run"}), ("Press Enter to start", {"enter": "Press to start"}), ("ESC Close", {"escape": "Close"}),
                           ("Drücke F zum Öffnen", {"f": "Drücke zum Öffnen"}), ("凧を飛ばす E", {"e": "凧を飛ばす"}), ("PRESS E TO FLY", {"e": "PRESS TO FLY"})):
            self.assertEqual(read_screen.keys_named([at(line, 100, 100)]), keys, line)

    def test_words_are_no_keys(self):
        for line in ("A new day", "Y luego vamos", "Escape the prison", "Enter your name", "ENTER CODE", "Level 11", "0.25 KB/s", "Friends (3)", "no words, blue", "E"):
            self.assertEqual(read_screen.keys_named([at(line, 100, 100)]), {}, line)
        self.assertEqual(read_screen.keys_named([at("Settings", 100, 100), at("X", 260, 100, 20), at("Enter", 100, 200, kind="button"), at("the code", 200, 200)]), {})

    def test_one_that_stands_alone_goes_with_the_words_beside_it(self):
        keys = [at("Fly the kite", 100, 100), at("E", 300, 100, 20, "button"), at("Pull the string", 100, 140), at("Q", 300, 140, 20, "button"), at("R", 700, 100, 20), at("Reload", 680, 130)]
        self.assertEqual(read_screen.keys_named(keys), {"e": "Fly the kite", "q": "Pull the string", "r": "Reload"})
        self.assertEqual(read_screen.keys_named([at("E", 100, 100, 20), at("Shop", 900, 100)]), {})  # too far away to belong to it


class Keys(unittest.TestCase):
    def setUp(self):
        self.reads, self.shown = 0, ["Fly the kite E", "Shop"]
        for p in (patch.object(agent, "log_line"), patch.object(live_mode.Task, "read_off", autospec=True, side_effect=self.read)):
            p.start()
            self.addCleanup(p.stop)

    def read(self, task, *_, **__):
        self.reads += 1
        task.reading, task.read_at = Reading(self.shown), time.time()
        return task.reading.items

    def task(self, said="can you fly the kite and cut everyone's", read=True):
        task = in_game(said)
        if read:
            self.read(task)
            self.reads = 0
        return task

    def test_the_one_the_screen_names_goes_through_at_once(self):
        self.assertEqual(self.task().guessed_key("e", None), "")
        self.assertEqual(self.task().guessed_key("E", "user: fly the kite, screen: Fly the kite E"), "")
        self.assertEqual(self.reads, 0)

    def test_and_for_the_rest_of_the_task(self):
        task = self.task()
        self.assertEqual(task.guessed_key("e", None), "")
        self.shown = ["Pull Q"]
        self.read(task)
        self.assertEqual((task.guessed_key("e", None), task.guessed_key("q", None), task.guessed_key("e, q", None)), ("", "", ""))
        task.done = []  # the next spoken task
        self.assertTrue(task.guessed_key("e", None))
        self.assertEqual(task.guessed_key("q", None), "")

    def test_a_guess_is_told_which_keys_there_are(self):
        self.shown = ["Fly the kite E", "Q Drop it", "Shop"]
        told = self.task().guessed_key("f", None)
        self.assertIn("e: Fly the kite; q: Drop it", told)
        self.assertIn("click what leads on", told)
        self.shown = ["Shop"]
        self.assertNotIn("The screen itself", self.task().guessed_key("f", None))

    def test_another_key_than_the_one_named_for_it_is_told_once(self):
        for reason in ("Fly the kite", "user: fly the kite", "screen: Fly the kite"):
            task = self.task()
            self.assertIn("e: Fly the kite", task.guessed_key("f", reason), reason)
            self.assertEqual(task.guessed_key("f", reason), "", reason)

    def test_a_letter_the_reader_missed_is_taken_from_the_reason(self):
        self.shown = ["Fly the kite", "Shop"]
        self.assertEqual(self.task().guessed_key("e", "user: fly the kite, screen: Fly the kite E"), "")
        self.shown = ["Fly the kite F", "Shop"]  # or misread
        self.assertEqual(self.task().guessed_key("e", "screen: Fly the kite E"), "")

    def test_what_was_fine_once_needs_no_reason_again(self):
        task = self.task("move forward and jump")
        self.assertTrue(task.guessed_key("w", None))
        self.assertEqual([task.guessed_key("w", "user: move forward"), task.guessed_key("w", None), task.guessed_key("w, w", None)], ["", "", ""])
        self.assertTrue(task.guessed_key("w, x", None))

    def test_a_random_one_is_still_stopped(self):
        for key, reason in (("escape", None), ("escape", "user: fly the kite"), ("enter", "user: cut everyone's"), ("f", "user: open the shop door"), ("tab", "")):
            self.assertTrue(self.task().guessed_key(key, reason), (key, reason))
        self.shown = ["ESC Close"]
        self.assertEqual([self.task().guessed_key(name, None) for name in ("esc", "escape")], ["", ""])

    def test_the_screen_is_read_before_a_key_is_stopped_but_not_twice(self):
        task = self.task(read=False)
        self.assertEqual((task.guessed_key("e", None), self.reads), ("", 1))
        task = self.task(read=False)
        self.assertTrue(task.guessed_key("f", None))
        self.assertTrue(task.guessed_key("f", None))
        self.assertEqual(self.reads, 2)
        task.read_at -= live_mode.JUST_READ  # what's there may be something else by now
        self.shown = ["Punch F"]
        self.assertEqual((task.guessed_key("f", None), self.reads), ("", 3))

    def test_other_windows_are_never_read_for_it(self):
        task = in_game("fly the kite", bare={})
        with patch.object(live_mode, "usable", return_value=False):
            self.assertEqual((task.guessed_key("f", None), self.reads), ("", 0))


if __name__ == "__main__":
    unittest.main()
