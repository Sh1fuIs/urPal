"""A task with a lot of steps is done to its end. Real: four games in a row were ended after 90 steps each, while they were being played."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import getting_on
import live_mode
import test_voice
from test_fast_mode import FakeLive, FastSetup, call, control, quiet, said


def filled(number):
    """A picture that no other number has."""
    return bytes((number >> bit & 1) * 200 for bit in range(12)) + bytes(600)


def stretch(going, steps):
    for step in steps:
        going.step(*step)
    return going.look_back()


class GettingOn(unittest.TestCase):
    def test_words_that_come_by_themselves_are_no_end_to_it(self):
        # a page others write on: always something new to read, and the same two steps for ever
        came = [stretch(self.going, [(["wait 5"], f"{chr(97 + part)}{'x' * n} wrote", b"") for n in range(90)]) for part in range(getting_on.ONLY_SHOWN + 3)]
        self.assertEqual((set(came[:-3]), came[-2:]), ({"new"}, ["over", "over"]))

    def setUp(self):
        self.going = getting_on.Going()

    def test_new_things_done_keep_it_going_for_ever_and_new_words_for_long(self):
        for part in range(40):
            self.assertEqual(stretch(self.going, [([f"click Row {part} {'abcdefghij'[n % 10]}"], "a list", b"") for n in range(90)]), "new")
        for part in range(getting_on.ONLY_SHOWN):
            self.assertEqual(stretch(self.going, [(["press down"], f"Dear {'x' * part}{'y' * (n % 9)},", b"") for n in range(90)]), "new")

    def test_one_new_step_in_ten_is_enough_and_fewer_are_not(self):
        same = (["press down"], "a list", b"")
        self.going.step(*same)
        self.going.look_back()
        fresh = [([f"open {name}"], "a list", b"") for name in "abcdefghij"]
        self.assertEqual(stretch(self.going, [same] * 81 + fresh[:9]), "new")
        self.assertEqual(stretch(self.going, [same] * 85 + fresh[9:]), "dull")

    def test_a_clock_or_a_counter_is_nothing_new(self):
        stretch(self.going, [(["press r"], "Time 10:00", b"")] * 3)
        self.assertEqual([stretch(self.going, [(["press r"], f"Time 10:{n:02}", b"") for n in range(60)]) for _ in range(2)], ["dull", "over"])

    def test_a_game_whose_list_never_changes_is_seen_by_its_picture(self):
        stretch(self.going, [(["press right"], "Game", filled(0))])
        shown = iter(range(1, 4000))
        self.assertEqual({stretch(self.going, [(["press right"], "Game", filled(next(shown))) for _ in range(90)]) for _ in range(getting_on.ONLY_SHOWN)}, {"new"})
        # and not for ever: a video in the window gives a new picture at every step too
        self.assertEqual([stretch(self.going, [(["press right"], "Game", filled(next(shown))) for _ in range(90)]) for _ in range(2)], ["dull", "over"])

    def test_a_picture_seen_before_is_nothing_new(self):
        both = [(["press left"], "Game", filled(1)), (["press right"], "Game", filled(2))]
        stretch(self.going, both)
        self.assertEqual([stretch(self.going, both * 45) for _ in range(2)], ["dull", "over"])

    def test_something_new_after_a_warning_starts_it_over(self):
        same = [(["press down"], "a list", b"")] * 20
        came = [stretch(self.going, steps) for steps in (same, same, [([f"open {n * 'x'}"], "a list", b"") for n in range(1, 20)], same, same)]
        self.assertEqual(came, ["dull", "over", "new", "dull", "over"])

    def test_no_steps_at_all_are_nothing_new(self):
        self.assertEqual([self.going.look_back(), self.going.look_back()], ["dull", "over"])

    def test_a_new_request_knows_nothing_of_the_one_before(self):
        steps = [(["press down"], "a list", b"")] * 9
        stretch(self.going, steps)
        self.assertEqual(stretch(self.going, steps), "dull")
        self.going.begin()
        self.assertEqual((stretch(self.going, steps), self.going.dull), ("new", 0))


class LongTasks(FastSetup):
    maxDiff = None

    def game(self, moves, looks):
        """A window that lists nothing, played with the arrow keys."""
        presses = []

        def act(task, name, args):
            presses.append(args.get("keys"))
            return {"ok": True}
        shown = iter(looks)
        with patch.object(live_mode.Task, "act", act), patch.object(agent, "window_sample", side_effect=lambda *a, **k: next(shown, filled(0))):
            live = self.fast("play it until you win", [*[call("press_keys", keys=("right", "down", "left", "up")[n % 4]) for n in range(moves)], *[call("done", reply="You won.")] * 2])
        return presses, live

    def test_a_game_of_300_moves_is_played_to_its_end(self):
        presses, live = self.game(300, (filled(n) for n in range(1, 4000)))
        self.assertEqual((len(presses), self.finished), (300, ["You won."]))
        told = [a[-1]["response"]["how_far"] for a in live.answers if "how_far" in a[-1]["response"]]
        self.assertEqual([words.split(" for this")[0] for words in told], ["That's 90 steps", "That's 180 steps", "That's 270 steps"])
        for words in told:
            self.assertIn("play it until you win", words)
            self.assertIn("no limit", words)

    def test_a_game_that_shows_the_same_for_ever_ends_and_says_why(self):
        presses, live = self.game(900, ())
        self.assertLess(len(presses), 300)
        self.assertIn("the last steps brought nothing new", self.finished[0])
        self.assertNotIn("too long", self.finished[0])
        self.assertTrue(any("take another way" in a[-1]["response"].get("how_far", "") for a in live.answers))

    def test_a_long_form_is_filled_in_to_its_last_page(self):
        names = [f"{a}{b} box" for a in "abcdefghijklmnop" for b in "qrstuvwxyz"]
        self.controls = [control("button", names[0], 500, 500)]
        done = []

        def act(task, name, args):
            done.append(args["name"])
            self.controls = [control("button", args["name"], 500, 500)]
            return {"ok": True}
        with patch.object(live_mode.Task, "act", act):
            live = self.fast("fill it all in", [*[call("click", name=name, x=500, y=500) for name in names], *[call("done", reply="All filled in.")] * 2])  # twice: it's asked to look its work over once
        self.assertEqual((done, self.finished), (names, ["All filled in."]))
        again = [n for n, a in enumerate(live.answers, 1) if "asked_for" in a[-1]["response"]]  # what they asked for, once more on the way
        self.assertEqual(again, [30, 60, 90, 120, 150])
        self.assertIn("fill it all in", live.answers[29][-1]["response"]["asked_for"])

    def test_the_time_is_no_end_either(self):
        self.controls = [control("button", "Save", 50, 50)]
        with patch.object(live_mode.getting_on, "SECONDS", 0), patch.object(live_mode.Task, "act", lambda task, name, args: {"ok": True}):
            self.fast("do them all", [*[call("open_url", url=f"https://example.com/{'x' * n}") for n in range(1, 9)], call("done", reply="Done with all of them.")])
        self.assertEqual(self.finished, ["Done with all of them."])

    def test_the_words_for_gemini_say_it_and_come_after_every_other_rule(self):
        for more in ({}, {"voice": True}, {"thinking": True}):
            live = live_mode.Live.__new__(live_mode.Live)
            sent = live.told(**more)
            rules = (sent.get("setup") or sent)["systemInstruction"]["parts"][0]["text"]
            self.assertGreater(rules.index(live_mode.NO_LIMIT), rules.index(live_mode.SYSTEM) + len(live_mode.SYSTEM) - 1)
            if not more.get("thinking"):
                self.assertGreater(rules.index(live_mode.NO_LIMIT), rules.index(live_mode.TOOLS_ONLY))


class NoRoomHalfway(FastSetup):
    """Gemini's limit a minute, reached in the middle of a task: it ended there, though the same refusal at the start was waited for."""
    FULL = {"_closed": "1011 You exceeded your current quota, please check your plan"}

    def refused(self):
        live = FakeLive([])
        live.script = [self.FULL]
        return live

    def go(self, *sessions, backup=""):
        self.controls, self.keys = [control("button", "Downloads", 80, 300)], []
        lives = iter([FakeLive([call("click", name="Downloads", x=80, y=300), self.FULL]), *sessions])
        with patch.object(live_mode, "Live", side_effect=lambda key, **more: self.keys.append(key) or next(lives)), patch.object(live_mode, "ROOM_WAITS", (0, 0, 0)), \
             patch.object(agent, "read_key", side_effect=lambda name="": backup if "backup" in name else "one"):
            live_mode.run("open downloads and tell me the biggest file", quiet)

    def test_it_waits_and_goes_on_where_it_was(self):
        fresh = FakeLive([call("done", reply="setup.exe is the biggest.")])
        self.go(self.refused(), self.refused(), fresh)
        self.assertEqual(self.finished, ["setup.exe is the biggest."])
        self.assertIn("open downloads and tell me the biggest file", fresh.texts[0])

    def test_the_backup_key_is_used_at_once(self):
        self.go(self.refused(), FakeLive([call("done", reply="setup.exe is the biggest.")]), backup="two")
        self.assertEqual((self.finished, self.keys), (["setup.exe is the biggest."], ["one", "one", "two"]))

    def test_with_no_room_for_a_minute_it_says_so(self):
        self.go(*[self.refused() for _ in range(9)])
        self.assertEqual(len(self.keys), 1 + 1 + 3)  # not all of it once more
        self.assertIn("I'd done 1 step already", self.finished[0])


class SpokenWithNoRoomHalfway(test_voice.Spoken):
    FULL = NoRoomHalfway.FULL
    FIRST = (said("open notepad and then settings"), call("open_app", name="Notepad"), FULL)

    def refused(self):
        live = FakeLive([])
        live.script = [self.FULL]
        return live

    def go(self, *sessions):
        with patch.object(live_mode, "ROOM_WAITS", (0, 0, 0)), patch.object(live_mode, "REOPENS", 4):
            return self.run_voice(list(self.FIRST), *sessions)

    def test_it_waits_and_goes_on_where_it_was(self):
        lives, events, steps = self.go(self.refused(), self.refused(), [call("open_app", name="Settings"), call("done", reply="Both are open."), self.FULL])
        self.assertEqual([args["name"] for name, args in steps], ["Notepad", "Settings"])
        self.assertIn("Both are open.", self.said(events))
        self.assertIn("open notepad and then settings", lives[3].texts[0])
        self.assertIn("Waiting for Gemini to have room again", [more.get("label") for kind, more in events if kind == "status"])

    def test_with_no_room_for_a_minute_it_says_so(self):
        lives, events, steps = self.go(*[self.refused() for _ in range(9)])
        self.assertEqual(sum(live.closed for live in lives), 1 + 1 + 3)
        self.assertIn(live_mode.COOL_DOWN, self.said(events)[-1])


class NotGivenUpForItsLength(FastSetup):
    def go(self, *last, act=None, prompt="rename all of the forty files"):
        self.controls = [control("button", "Rename", 500, 500)]
        steps = [call("click", name=name, x=500, y=500) for name in ("Rename", "First file", "Second file", "Third file", "Notes", "Pictures")]
        with patch.object(live_mode.Task, "act", act or (lambda task, name, args: {"ok": True})), patch.object(live_mode.Task, "claimed_missing", return_value=""):
            return self.fast(prompt, [*steps, *last])

    def test_it_is_told_once_to_do_the_rest(self):
        live = self.go(call("done", reply="I renamed three. The rest are too many steps for me.", undone=True), call("click", name="Fourth file", x=500, y=500), call("done", reply="All forty are renamed."))
        self.assertIn("there's no limit", live.answers[6][0]["response"]["error"])
        self.assertEqual(self.finished, ["All forty are renamed."])

    def test_a_second_time_it_is_believed(self):
        live = self.go(*[call("done", reply="I renamed three. The others are open in another app.", undone=True)] * 2)
        self.assertEqual(self.finished, ["I renamed three. The others are open in another app."])
        self.assertEqual(sum("there's no limit" in str(a[0]["response"].get("error")) for a in live.answers), 1)

    def test_what_stands_in_the_way_is_no_reason_to_hold_it(self):
        for more, reply in (({"missing": True}, "The other files aren't there."), ({}, "Three are renamed. Which name should the others get?")):
            self.finished.clear()
            live = self.go(call("done", reply=reply, undone=True, **more))
            self.assertFalse(any("there's no limit" in str(a[0]["response"].get("error")) for a in live.answers))

    def test_when_they_said_no_or_its_left_to_them(self):
        task = live_mode.Task("rename all of them", quiet)
        task.done = list("abcdef")
        args = {"reply": "Three are renamed, the rest isn't.", "undone": True}
        with patch.object(agent, "TASK", SimpleNamespace(declined={"delete"})), patch.object(agent, "log_line"):
            self.assertEqual(task.stops_halfway(args), "")
        with patch.object(agent, "TASK", SimpleNamespace(declined=set())), patch.object(agent, "log_line"):
            task.theirs = task.done
            self.assertEqual(task.stops_halfway(args), "")
            task.theirs, task.failed_last = None, ("click Save", "it isn't there")
            self.assertEqual(task.stops_halfway(args), "")
            task.failed_last = None
            task.done = list("abcde")
            self.assertEqual(task.stops_halfway(args), "")  # after so few it's an answer
            task.done = list("abcdef")
            self.assertEqual(task.stops_halfway(args), live_mode.HALFWAY)
            self.assertEqual(task.stops_halfway(args), "")


class InOneCall(FastSetup):
    def test_a_hundred_keys_go_in_one_call(self):
        self.assertGreaterEqual(live_mode.MAX_STEPS, 100)


if __name__ == "__main__":
    unittest.main()
