"""Playing a game. Real, by voice: "fly the kite" took 57 s and then 27 s for nothing. The game's screen said "Fly the kite E"; F was pressed instead, and 11 of 13 keys were stopped as a guess,
E among them, for want of a reason or with one that quoted both the user and the screen."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import json
import re
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import agent
import desktop_apps
import desktop_keys
import live_mode
import read_screen
from test_fast_mode import WINDOW, FakeLive, FastSetup, call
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

    def test_one_at_the_end_of_a_button_may_be_pressed_but_isnt_told(self):
        """Real (Dec 28): of a drawn page with the keys on its buttons, "take 2" and "leave w", 2 was turned down as a guess."""
        for line, key in (("take 2", "2"), ("7 anbauen", "7"), ("leave w", "w")):
            self.assertEqual(read_screen.keys_named([at(line, 100, 100, kind="button")]), {key: ""}, line)
            self.assertEqual(read_screen.keys_named([at(line, 100, 100)]), {}, line)  # words are no button
        for line in ("Level 2 of 3", "page 12", "2", "call it a day", "24 h", "from a to b then"):
            self.assertEqual(read_screen.keys_named([at(line, 100, 100, kind="button")]), {}, line)
        # one of a row of buttons whose box wasn't seen is one of them; other words with a figure aren't
        self.assertEqual(read_screen.keys_named([at("take 1", 100, 100, kind="button"), at("take 2", 200, 100), at("leave w", 300, 100), at("wagon 4", 400, 100)]), {"1": "", "2": ""})

    def test_a_nought_or_a_one_is_no_key(self):
        """Real: "Wagon moves: 0" and "track 1, room for 5" were told as what o and i do."""
        self.assertEqual(read_screen.keys_named([at("Wagon moves: O", 100, 100), at("track I room for 5", 100, 200)]), {"o": "", "i": ""})
        self.assertEqual(read_screen.keys_named([at("[I] Bag", 100, 100), at("Open map O", 300, 100, kind="button")]), {"i": "Bag", "o": "Open map"})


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

    def test_one_that_a_button_names_by_a_figure_goes_through(self):
        self.shown = ["Undo Z", "take 2"]
        task = self.task("move them, undo it if it's wrong")
        self.assertIn("z: Undo", task.guessed_key("2", None))
        task = self.task("move them, undo it if it's wrong")
        task.reading.items[1]["kind"] = "button"
        self.assertEqual(task.guessed_key("2", None), "")

    def test_and_for_the_rest_of_the_task(self):
        self.shown = ["Players Tab"]
        task = self.task()
        self.assertEqual(task.guessed_key("tab", None), "")
        self.shown = ["Close Esc"]
        self.read(task)
        self.assertEqual((task.guessed_key("tab", None), task.guessed_key("esc", None), task.guessed_key("tab, escape", None)), ("", "", ""))
        task.done = []  # the next spoken task
        self.assertTrue(task.guessed_key("tab", None))
        self.assertEqual(task.guessed_key("esc", None), "")

    def test_a_guess_is_told_which_keys_there_are(self):
        self.shown = ["Fly the kite E", "Q Drop it", "Shop"]
        told = self.task().guessed_key("f", None)
        self.assertIn("e: Fly the kite; q: Drop it", told)
        self.assertIn("click what leads on", told)
        self.shown = ["Shop"]
        self.assertNotIn("The screen itself", self.task().guessed_key("tab", None))

    def test_another_key_than_the_one_named_for_it_is_told_once(self):
        for reason in ("Fly the kite", "user: fly the kite", "screen: Fly the kite", None):  # with none, it's what the user said that counts
            task = self.task()
            self.assertIn("e: Fly the kite", task.guessed_key("f", reason), reason)
            self.assertEqual(task.guessed_key("f", reason), "", reason)

    def test_a_move_isnt_held_against_the_words_on_the_screen(self):
        self.shown = ["Run Shift", "Jump Space", "Shop M"]
        for keys, held in (("w", 2.0), ("w, d", [2.0, 1.0]), ("w, space", 0), ("w, space, space", [1.0, 0, 0])):
            self.assertEqual(self.task("run to the shop and jump over the wall").guessed_key(keys, None, held), "", keys)
        self.assertIn("m: Shop", self.task("run to the shop").guessed_key("b", None))
        self.assertEqual(self.task("walk about").guessed_key("b", None), "")

    def test_the_words_of_what_lies_over_the_window_name_no_key(self):
        # Real: a film's name in a notification over the game's corner, and "o" was told as the key that does it.
        user32, over = desktop_apps.user32, lambda point: 55 if point.y > 600 else 7
        task = self.task("fly the kite")
        reading = read_screen.Reading(7, (0, 0, 1000, 800), b"")
        reading.items = [at("Fly the kite E", 100, 100), at("Now on: Fly the kite O", 700, 700)]
        with patch.object(live_mode, "is_browser", return_value=False), patch.object(user32, "WindowFromPoint", side_effect=over), patch.object(user32, "GetAncestor", side_effect=lambda hwnd, _: hwnd), \
                patch.object(desktop_apps, "own_popup", return_value=False), patch.object(desktop_apps, "is_urpal", return_value=False):
            self.assertEqual([item["name"] for item in task.own_things(7, reading)], ["Fly the kite E"])
        task.reading = reading
        self.assertEqual(task.keys_here(), {"e": "Fly the kite"})
        self.assertNotIn("Now on", task.guessed_key("f", None))
        task.to_prove("pressing e", reading)
        self.assertEqual(task.unseen.before, ["Fly the kite E"])

    def test_a_letter_the_reader_missed_is_taken_from_the_reason(self):
        self.shown = ["Fly the kite", "Shop"]
        self.assertEqual(self.task().guessed_key("e", "user: fly the kite, screen: Fly the kite E"), "")
        self.shown = ["Fly the kite F", "Shop"]  # or misread
        self.assertEqual(self.task().guessed_key("e", "screen: Fly the kite E"), "")

    def test_what_was_fine_once_needs_no_reason_again(self):
        task = self.task("show me who's playing")
        self.assertTrue(task.guessed_key("tab", None))
        self.assertEqual([task.guessed_key("tab", "screen: Players Tab"), task.guessed_key("tab", None), task.guessed_key("tab, tab", None)], ["", "", ""])
        self.assertTrue(task.guessed_key("tab, enter", None))

    def test_a_random_one_is_still_stopped(self):
        for key, reason in (("escape", None), ("escape", "user: fly the kite"), ("enter", "user: cut everyone's"), ("backspace", "user: open the shop door"), ("tab", "")):
            self.assertTrue(self.task().guessed_key(key, reason), (key, reason))
        self.shown = ["ESC Close"]
        self.assertEqual([self.task().guessed_key(name, None) for name in ("esc", "escape")], ["", ""])

    def test_the_screen_is_read_before_a_key_is_stopped_but_not_twice(self):
        self.shown = ["Players Tab"]
        task = self.task(read=False)
        self.assertEqual((task.guessed_key("tab", None), self.reads), ("", 1))
        self.shown = ["Fly the kite E"]
        task = self.task(read=False)
        self.assertTrue(task.guessed_key("tab", None))
        self.assertTrue(task.guessed_key("tab", None))
        self.assertEqual(self.reads, 2)
        task.read_at -= live_mode.JUST_READ  # what's there may be something else by now
        self.shown = ["Players Tab"]
        self.assertEqual((task.guessed_key("tab", None), self.reads), ("", 3))

    def test_nobody_reads_the_screen_for_a_key_that_goes_through_anyway(self):
        task = self.task("walk to the shop", read=False)
        with patch.object(live_mode.Task, "read_by_now", side_effect=lambda wait=False: self.assertFalse(wait)):
            self.assertEqual([task.guessed_key(keys, None, held) for keys, held in (("w", 2.0), ("w, space", 0), ("f", 0))], ["", "", ""])
        self.assertEqual(self.reads, 0)

    def test_other_windows_are_never_read_for_it(self):
        task = in_game("fly the kite", bare={})
        with patch.object(live_mode, "usable", return_value=False):
            self.assertEqual((task.guessed_key("escape", None), self.reads), ("", 0))


class Held(unittest.TestCase):
    """In a game a key is held down, not only tapped: "I lack the necessary interaction tools" was right."""

    def setUp(self):
        self.sent, self.front, self.speaks = [], 7, False
        for p in (patch.object(desktop_keys.user32, "keybd_event", side_effect=lambda code, scan, how, more: self.sent.append((chr(code), "up" if how & desktop_keys.KEYUP else "down", time.time()))),
                  patch.object(desktop_apps.user32, "GetForegroundWindow", side_effect=lambda: self.front), patch.object(desktop_apps, "bring_to_front", return_value=True),
                  patch.object(desktop_keys, "title", return_value="Game"), patch.object(desktop_apps, "KEY_SETTLE", 0)):
            p.start()
            self.addCleanup(p.stop)

    def press(self, keys, seconds=0, over=None, **more):
        return desktop_apps.press(7, desktop_apps.parse_keys(keys), seconds, over, **more)

    def order(self):
        return [(key, way) for key, way, _ in self.sent]

    def test_its_down_that_long_and_comes_up(self):
        self.assertTrue(self.press("w", 0.3)["ok"])
        self.assertEqual(self.order(), [("W", "down"), ("W", "up")])
        self.assertAlmostEqual(self.sent[1][2] - self.sent[0][2], 0.32, delta=0.06)

    def test_two_at_once_and_one_after_another(self):
        self.press("w+e", 0.05)
        self.assertEqual(self.order(), [("W", "down"), ("E", "down"), ("E", "up"), ("W", "up")])
        self.sent.clear()
        self.press("w, e", 0.05)
        self.assertEqual(self.order(), [("W", "down"), ("W", "up"), ("E", "down"), ("E", "up")])

    def test_a_plain_press_is_as_short_as_before(self):
        self.press("w")
        self.assertLess(self.sent[1][2] - self.sent[0][2], 0.05)

    def test_a_tap_in_a_game_lasts_longer_than_a_picture_of_it(self):
        """A game that looks at the keys once for each picture it draws missed one of 21 taps of 0.02 s."""
        def down():
            return [round(self.sent[i + 1][2] - self.sent[i][2], 2) for i in range(0, len(self.sent), 2)]
        self.press("w, d", least=desktop_apps.HOLD_LEAST)
        self.assertTrue(all(0.045 <= long <= 0.09 for long in down()), down())
        self.sent.clear()
        self.press("w, space, d", [0.2, 0, 0.1], None, least=desktop_apps.HOLD_LEAST)  # a tap between two that are held, too
        for long, meant in zip(down(), (0.22, 0.05, 0.12)):
            self.assertAlmostEqual(long, meant, delta=0.04)

    def test_it_comes_up_at_once_when_they_speak_or_another_window_comes(self):
        def speaks():
            return time.time() - self.sent[0][2] > 0.1

        def comes():
            self.front = 9 if time.time() - self.sent[0][2] > 0.1 else 7
            return False
        for over in (speaks, comes):
            self.sent.clear()
            self.press("w", 5, over)
            self.assertEqual(self.order(), [("W", "down"), ("W", "up")])
            self.assertLess(self.sent[1][2] - self.sent[0][2], 0.4)

    def test_stop_lets_go_of_it(self):
        def stop():
            raise agent.Stopped()
        with self.assertRaises(agent.Stopped):
            self.press("w+e", 5, stop)
        self.assertEqual(self.order()[-2:], [("E", "up"), ("W", "up")])

    def held(self):
        """[(key, seconds it was down)], in the order they came up."""
        down, held = {}, []
        for key, way, at in self.sent:
            if way == "down":
                down[key] = at
            else:
                held.append((key, round(at - down[key], 2)))
        return held

    def test_each_move_has_its_own_time(self):
        """Three moves were three calls, and each call takes Gemini a second."""
        self.assertTrue(self.press(*desktop_apps.timed_keys("w 0.3s, space, d+space 0.15s"))["ok"])
        self.assertEqual(self.order(), [("W", "down"), ("W", "up"), (" ", "down"), (" ", "up"), ("D", "down"), (" ", "down"), (" ", "up"), ("D", "up")])
        for (key, seconds), meant in zip(self.held(), (0.32, 0.02, 0.17, 0.21)):
            self.assertAlmostEqual(seconds, meant, delta=0.06, msg=key)

    def test_how_a_time_can_be_written(self):
        for text, keys, times in (("w 2s", "w", [2.0]), ("w 2 seconds, then a for 500ms", "w, a", [2.0, 0.5]), ("w a 3 sec", "w a", [0, 3.0]), ("W 2S, D", "W, D", [2.0, 0]), ("w: 2s", "w", [2.0]),
                                  ("w, 2s, a", "w, a", [2.0, 0]), ("w+space 1.5s then e", "w+space, e", [1.5, 0])):
            self.assertEqual(desktop_apps.timed_keys(text), (keys, times), text)
        for text in ("ctrl+s", "12+144=", "5s", "1 2 s", "alt+left, enter", "f5", "", "volumeup, volumeup", "1, 5"):  # no time in these: a number is a key
            self.assertEqual(desktop_apps.timed_keys(text), (text, []), text)

    def test_the_rest_isnt_pressed_when_they_speak(self):
        result = self.press("w, space, d", [0.5, 0, 1], lambda: time.time() - self.sent[0][2] > 0.1)
        self.assertEqual(self.order(), [("W", "down"), ("W", "up")])
        self.assertLess(self.held()[0][1], 0.3)
        self.assertEqual((result["ok"], result["left"]), (True, "space, d"))

    def test_nor_when_another_window_comes_to_the_front(self):
        def comes():
            self.front = 9
            return False
        self.assertFalse(self.press("w, space, d", [0.5, 0, 1], comes)["ok"])
        self.assertEqual(self.order(), [("W", "down"), ("W", "up")])

    def test_all_moves_together_stay_within_the_limit(self):
        with patch.object(desktop_apps, "HOLD_MOST", 0.3):
            self.press("w, a, d", [0.2, 5, 5])
        for (key, seconds), meant in zip(self.held(), (0.22, 0.12, 0.02)):
            self.assertAlmostEqual(seconds, meant, delta=0.06, msg=key)

    def test_never_longer_than_the_limit(self):
        with patch.object(desktop_apps, "HOLD_MOST", 0.2):
            self.press("w, e", 60)
        self.assertLess(self.sent[-1][2] - self.sent[0][2], 0.5)
        for given, seconds in ((3, 3.0), ("2.5", 2.5), (None, 0.0), ("long", 0.0), (-1, 0.0), (99, 10.0), (float("nan"), 0.0)):
            self.assertEqual(live_mode.held_for({"seconds": given}), seconds, given)


class PlayedByGemini(FastSetup):
    """The whole loop in a game: what Gemini calls, what it hears back, and how often the screen is read for it: 1 s each time while the game runs, and 0.25 s for a picture."""

    def setUp(self):
        super().setUp()
        self.reads, self.pictures, self.pressed, self.least, self.moves = 0, 0, [], [], False
        self.waited_for = 0  # those readings the step itself waited for
        self.shown = ["Fly the kite E", "Shop", "Level 11", "Coins", "Friends", "no words, blue"]
        self.asked, self.box, self.thinks = 0, None, 0  # thinks: seconds Gemini takes for its next step
        self.start(patch.object(live_mode, "SETTLE", 0.05))  # the time a key has to show what it does: the words are read meanwhile
        user32 = desktop_apps.user32
        for p in (patch.object(read_screen, "read", side_effect=self.read), patch.object(read_screen, "still", side_effect=lambda item: not self.moves), patch.object(live_mode, "is_browser", return_value=False),
                  patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 2000, 1000)), patch.object(user32, "WindowFromPoint", return_value=WINDOW), patch.object(user32, "GetAncestor", return_value=WINDOW),
                  patch.object(user32, "GetForegroundWindow", return_value=WINDOW), patch.object(live_mode, "REPEAT_GAP", 0),
                  patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos, *held, least=0, still=None: self.least.append(least) or self.pressed.append(("+".join(combos[0]), *held[:1])) or {"ok": True}),
                  patch.object(live_mode.small_ask, "about", return_value={"to_know": False}), patch.object(desktop_apps, "_capture", side_effect=self.picture),
                  patch.object(live_mode.ui_tree, "focus_info", side_effect=self.focus)):
            self.start(p)

    def focus(self):
        self.asked += threading.current_thread() is threading.main_thread()
        return self.box

    def read(self, hwnd, box, last=None, meanwhile=None):
        self.reads += 1
        self.waited_for += threading.current_thread() is threading.main_thread()
        if meanwhile:
            meanwhile()
        return SimpleNamespace(hwnd=hwnd, box=box, why="", says_chosen=list, items=[dict(at(name, 100, 100 + 60 * n), kind="button" if name.startswith("no") else "words", enabled=True, x=60, y=112 + 60 * n, size=(60, 24),
                                                                       read=(4, b"")) for n, name in enumerate(self.shown)])

    def picture(self, *_, **__):
        self.pictures += threading.current_thread() is threading.main_thread()  # not those of the stream
        return b"png", None

    def play(self, *steps, said="fly the kite"):
        """What Gemini heard back after each step, and in self.counts how often the screen had been read and pictured by then."""
        self.counts, self.asks, real = [], [], FakeLive.answer

        def answer(live, responses):
            self.counts.append((self.reads, self.pictures, self.waited_for))
            self.asks.append(self.asked)
            time.sleep(self.thinks)
            return real(live, responses)
        with patch.object(FakeLive, "answer", answer):
            live = self.fast(said, [*steps, *[call("done", reply="The kite is up.", missing=False, seen="picture: a kite in the air")] * 5])
        return [r["response"] for answers in live.answers for r in answers]

    def test_a_tap_is_held_long_enough_for_a_game(self):
        self.play(call("press_keys", keys="f"), call("press_keys", keys="e"))
        self.assertEqual((self.pressed, self.least), ([("e",)], [desktop_apps.HOLD_LEAST]))

    def test_the_key_is_told_and_then_pressed_and_held(self):
        told = self.play(call("press_keys", keys="f"), call("press_keys", keys="e"), call("press_keys", keys="e", seconds=2))
        self.assertIn("e: Fly the kite", told[0]["error"])
        self.assertEqual([one["ok"] for one in told[:3]], [False, True, True])
        self.assertEqual(self.pressed, [("e",), ("e", 2.0)])
        self.assertIn("Held down for", told[2]["note"])
        self.assertNotIn("note", told[1])

    def test_several_moves_go_in_one_call(self):
        def press(hwnd, combos, seconds=0, over=None, least=0):
            self.pressed.append((["+".join(combo) for combo in combos], seconds))
            return {"ok": True, **({"left": "space"} if len(self.pressed) > 1 else {})}
        with patch.object(desktop_apps, "press", side_effect=press):
            told = self.play(call("press_keys", keys="e 2s, space, w+space 500ms", asked="user: fly the kite"), call("press_keys", keys="e 1s, space"), call("press_keys", keys="space 1s, escape"),
                             call("keyboard", steps=[{"keys": "e 1.5s"}]))
        self.assertEqual(self.pressed, [(["e", "space", "w+space"], [2.0, 0, 0.5]), (["e", "space"], [1.0, 0]), (["e"], [1.5])])  # one guess among them stops the whole call
        self.assertEqual([one["ok"] for one in told[:4]], [True, True, False, True], told[:4])
        self.assertNotIn("pressed any more", told[0]["note"])
        self.assertIn("this wasn't pressed any more: space", told[1]["note"])

    def test_after_a_step_that_did_nothing_the_screen_isnt_read_again(self):
        for step in (call("press_keys", keys="tab"), call("click", mark=6, name="no words, blue")):
            with self.subTest(step=step):
                self.reads = self.pictures = 0
                told = self.play(step, step, step)
                self.assertEqual([one["ok"] for one in told[:3]], [False] * 3)
                self.assertEqual({one[0] for one in self.counts[:3]}, {1})  # for the start of the task
                self.assertEqual(len({one[1] for one in self.counts[:3]}), 1)
                self.assertIn('"Fly the kite E"', told[1]["on_screen"])
                self.assertIn(live_mode.READ_OFF, told[1]["on_screen"])

    def test_moves_go_through_without_a_word_of_why(self):
        # Real: four calls like these were stopped one after the other, and it gave up: "I cannot perform the requested movements inside the game."
        told = self.play(call("press_keys", keys="w 1s, d 1s, s 1s, a 1s, space"), call("press_keys", keys="w", seconds=1), said="walk in a small square and jump at the end")
        self.assertEqual([one["ok"] for one in told[:2]], [True, True], told[:2])
        self.assertEqual(self.pressed, [("w", [1.0, 1.0, 1.0, 1.0, 0]), ("w", 1.0)])

    def test_a_number_from_that_list_is_still_the_same_thing(self):
        told = self.play(call("press_keys", keys="f"), call("click", mark=6, name="play"))
        self.assertTrue(told[1]["ok"], told[1])
        self.assertEqual(self.clicks[0][0], "play")
        self.assertIn("6: button ? (blue) at 60,", told[0]["on_screen"])

    def test_after_a_step_that_did_something_it_is(self):
        self.play(call("press_keys", keys="e"), call("press_keys", keys="e"))
        (reads, pictures, waited), (more, others, still) = self.counts[:2]
        self.assertGreater(more, reads)
        self.assertEqual((waited, still - waited, others - pictures), (1, 0, 1))  # nobody waits for it: the one is for the list at the start

    def test_one_picture_for_each_step_however_long_the_reading_takes(self):
        """Taken while the words were read, 1 s in a running game, it counted as too old, and a second one was taken: 0.25 s in every step."""
        real = self.read
        for slow, most, each in ((0.35, 1.5, 1), (0.35, 0.2, 2)):  # one that's older than that is taken again

            def read(*a, **k):
                got = real(*a, **k)
                time.sleep(slow)
                return got
            with self.subTest(most=most), patch.object(read_screen, "read", side_effect=read), patch.object(live_mode, "AHEAD_MOST", most):
                self.play(call("click", mark=2, name="Shop"), call("click", mark=3, name="Level 11"))
                self.assertEqual(self.counts[1][1] - self.counts[0][1], each)

    def slowly(self, seconds):
        """The screen takes this long to read from the second time on, as on a slow PC with a game running."""
        real = self.read

        def read(*a, **k):
            got = real(*a, **k)
            if self.reads > 1:
                time.sleep(seconds)
            return got
        self.start(patch.object(read_screen, "read", side_effect=read))

    def test_after_a_key_only_whats_new_is_told(self):
        """The whole list came after every key: Gemini waited for it to be read, and then read it all itself."""
        def key(*_, **__):
            self.shown = ["Pull S", *self.shown[1:], "Release W"]
            return {"ok": True}
        with patch.object(desktop_apps, "press", side_effect=key):
            told = self.play(call("press_keys", keys="e"))
        self.assertEqual(told[0]["on_screen"].splitlines()[0], live_mode.NEW_THERE.format(when=""))
        self.assertIn('1: words "Pull S" at', told[0]["on_screen"])  # it stands where the first thing stood
        self.assertIn('7: words "Release W" at', told[0]["on_screen"])
        self.assertNotIn("Shop", told[0]["on_screen"])

    def test_nobody_waits_for_a_slow_reading_and_it_comes_a_step_later(self):
        self.slowly(0.6)
        self.thinks, began = 0.7, []

        def key(*_, **__):
            began.append(time.time())
            if len(began) == 1:
                self.shown = [*self.shown, "Pull S"]
            return {"ok": True}
        with patch.object(desktop_apps, "press", side_effect=key):
            told = self.play(*[call("press_keys", keys="e")] * 3)
        self.assertEqual(told[0]["on_screen"], live_mode.READS_ON)
        self.assertIn('7: words "Pull S" at', told[1]["on_screen"])
        self.assertIn(live_mode.JUST_BEFORE, told[1]["on_screen"])
        self.assertLess(began[1] - began[0], 1.1)  # 0.7 of it is Gemini's

    def test_another_screen_is_told_whole(self):
        def key(*_, **__):
            self.shown = ["Resume", "Settings", "Leave", "Report", "Help"]
            return {"ok": True}
        with patch.object(desktop_apps, "press", side_effect=key):
            told = self.play(call("press_keys", keys="e"), call("click", mark=3, name="Leave the game"))
        self.assertIn(live_mode.READ_OFF, told[0]["on_screen"])
        self.assertIn('3: words "Leave" at', told[0]["on_screen"])
        self.assertTrue(told[1]["ok"], told[1])

    def test_a_new_number_can_be_clicked_and_the_old_ones_too(self):
        def key(*_, **__):
            self.shown = [*self.shown, "Drop it"]
            return {"ok": True}
        with patch.object(desktop_apps, "press", side_effect=key):
            told = self.play(call("press_keys", keys="e"), call("click", mark=7, name="Drop it"), call("press_keys", keys="e"), call("click", mark=2, name="Shop"))
        self.assertEqual([one["ok"] for one in told[:4]], [True] * 4, told[:4])
        self.assertEqual([one[0] for one in self.clicks[:2]], ["Drop it", "Shop"])

    def test_a_click_by_name_right_after_doesnt_wait_for_a_reading(self):
        """What it names was read while Gemini thought about it, and whether it's still there is looked at in the click."""
        self.play(call("press_keys", keys="e"), call("click", name="Shop", x=60, y=172))
        self.assertEqual([one[0] for one in self.clicks[:1]], ["Shop"])
        self.assertEqual(self.counts[1][2] - self.counts[0][2], 1)  # for the whole list after the click

    def test_what_has_gone_again_isnt_told_as_new(self):
        seen = [["Pull S"], []]

        def key(*_, **__):
            self.shown = ["Fly the kite E", "Shop", "Level 11", "Coins", "Friends", *(seen.pop(0) if seen else [])]
            return {"ok": True}
        self.slowly(0.1)
        self.thinks = 0.4
        with patch.object(desktop_apps, "press", side_effect=key):
            told = self.play(call("press_keys", keys="e"), call("press_keys", keys="e"), call("press_keys", keys="e"))
        self.assertNotIn("Pull S", told[2]["on_screen"])

    def test_a_window_with_a_private_title_isnt_read(self):
        with patch.object(agent, "PRIVATE_TITLE", re.compile("window")), patch.object(live_mode.Task, "title", return_value="a private window"), \
                patch.object(live_mode.Task, "lists_nothing", return_value=True):
            task = live_mode.Task("fly the kite", lambda *_, **__: None)
            task.hwnd, task.marks, task.marks_for, task.marks_page = WINDOW, [{1: {"name": "Close", "rect": (0, 0, 1, 1)}}], WINDOW, (WINDOW, "a private window")
            self.assertFalse(task.goes_by_frame("press_keys", {"ok": True}))
            with patch.object(agent, "PRIVATE_TITLE", re.compile("password")):
                self.assertTrue(task.goes_by_frame("press_keys", {"ok": True}))

    def test_done_right_after_a_key_is_checked_in_what_was_read_meanwhile(self):
        def key(*_, **__):
            self.shown = [*self.shown[:5], "The kite is up"]
            return {"ok": True}
        with patch.object(desktop_apps, "press", side_effect=key):
            self.play(call("press_keys", keys="e"), call("done", reply="The kite is up.", missing=False, seen="The kite is up"))
        self.assertEqual(self.waited_for, 1)

    def test_now_and_then_the_whole_list_comes_again(self):
        with patch.object(live_mode, "PLAYED_MOST", 2):
            told = self.play(*[call("press_keys", keys="e")] * 4)
        self.assertEqual([live_mode.READ_OFF in one["on_screen"] for one in told[:4]], [False, False, True, False])
        self.assertEqual(told[0]["on_screen"], live_mode.NOTHING_NEW)

    def test_what_was_read_for_the_step_itself_is_enough_and_its_picture_comes(self):
        self.moves = True  # the thing is gone: it was looked for in a new reading
        started = call("click", mark=2, name="Shop")
        real = self.read

        def read(*a, **k):
            if self.reads == 1:
                self.shown = ["Fly the kite E", "Sky", "Cloud", "Sun", "Roof"]
            return real(*a, **k)
        with patch.object(read_screen, "read", side_effect=read):
            told = self.play(started)
        self.assertIn("isn't there any more", told[0]["error"])
        self.assertIn('"Cloud"', told[0]["on_screen"])
        self.assertEqual(self.counts[0][0], 2)
        self.assertGreater(self.counts[0][1], 1)  # the picture it had was of the screen before

    def test_where_its_keyboard_is_is_asked_now_and_then(self):
        """A running game took up to half a second to say that it doesn't know, for each of three questions in every step."""
        press = call("press_keys", keys="e")
        self.play(press, press, press)
        self.assertEqual(len(set(self.asks[:3])), 1)
        self.play(press, call("click", mark=2, name="Shop"), press)  # a click can put the cursor somewhere
        self.assertGreater(self.asks[1], self.asks[0])
        self.play(press, call("press_keys", keys="tab", asked="screen: Tab"), press)
        self.assertGreater(self.asks[1], self.asks[0])
        with patch.object(live_mode, "BARE_AGAIN", 0):
            self.play(press, press)
        self.assertGreater(self.asks[1], self.asks[0])
        self.box = {"kind": 50004, "name": "Chat", "rect": (0, 0, 9, 9), "text": True, "language": 0}  # it does say something: asked each time
        self.play(press, press)
        self.assertGreater(self.asks[1], self.asks[0])

    def test_an_old_reading_isnt_used_again(self):
        with patch.object(live_mode, "JUST_READ", 0):
            self.play(call("press_keys", keys="f"))
        self.assertGreaterEqual(self.counts[0][0], 2)

    def test_a_button_without_words_is_asked_about_in_the_list_itself(self):
        """Real: it was listed with "no words, blue" as its name, and that's what Gemini gave as its name, three times out of three. Each one cost a round of 1.3 to 2.4 s."""
        self.shown += ["no words"]
        listed = self.play(call("press_keys", keys="f"))[0]["on_screen"]
        self.assertEqual([line for line in listed.splitlines() if re.match(r"\d+: ", line) and "no words" in line], [])
        self.assertIn("7: button ? at 60,", listed)
        self.assertIn("as its name give what pressing it does", listed)
        for name in ("? (blue)", "?", "button ?", "blue button"):  # and one that still says nothing isn't pressed: it may send or delete something
            self.assertTrue(live_mode.unnamed(name), name)
        for tool, name in (("click", self.tool("click")["parameters"]["properties"]["name"]), ("click_several", self.tool("click_several")["parameters"]["properties"]["clicks"]["items"]["properties"]["name"])):
            self.assertIn("listed as ?", name["description"], tool)

    @staticmethod
    def tool(name):
        return next(one for one in json.loads(json.dumps(live_mode.TOOLS))[0]["functionDeclarations"] if one["name"] == name)

    def test_the_tool_says_that_it_can_hold(self):
        tool = self.tool("press_keys")
        self.assertIn("holds it down that long", tool["description"])
        self.assertEqual(desktop_apps.timed_keys(re.search(r"in one call: '([^']+)'", tool["description"])[1]), ("w, space, d+space", [2.0, 0, 1.5]))  # its own example works
        self.assertEqual(set(tool["parameters"]["properties"]), {"keys", "seconds", "asked"})
        self.assertEqual(tool["parameters"]["required"], ["keys"])
        for key in live_mode.GENERAL_KEYS:  # it says for which keys a reason is needed
            self.assertIn(key, tool["parameters"]["properties"]["asked"]["description"])


if __name__ == "__main__":
    unittest.main()
