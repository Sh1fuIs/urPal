"""The wake word (wake.py): "Hey Pal" turns voice mode on. No test opens a microphone.
Run: python -m unittest discover -s tests"""
import sys
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent  # noqa: E402
import library  # noqa: E402
import live_mode  # noqa: E402
import wake  # noqa: E402

QUIET, VOICE = bytes(3200), _isolate.voice(5000)


class FakeMic:
    opened = []

    def __init__(self, on_sound):
        self.on_sound, self.stopped = on_sound, False

    def start(self):
        FakeMic.opened.append(self)

    def stop(self):
        self.stopped = True


class FakeEar:
    """Writes down whatever it's told to, at once."""
    over = False

    def __init__(self, words=""):
        self.words, self.asked = words, []

    def ask(self, sound, then):
        self.asked.append(sound)
        if self.words:
            then(self.words)


class Setup(unittest.TestCase):
    def setUp(self):
        FakeMic.opened, self.ear = [], FakeEar()
        for change in (patch.object(wake.mic, "Mic", FakeMic), patch.object(wake, "locked", return_value=False), patch.object(wake, "WAIT", 0.02),
                       patch.object(wake.own_ear, "start", side_effect=lambda *a: self.ear), patch.object(wake.own_ear, "stop_later")):
            change.start()
            self.addCleanup(change.stop)
        self.addCleanup(wake.release)

    def say(self, *sounds):
        for sound in sounds:
            FakeMic.opened[-1].on_sound(sound)


class WhatCounts(unittest.TestCase):
    def test_hey_pal_however_its_written_down(self):
        for words, rest in (("Hey pal!", ""), ("Hey, Pal.", ""), ("hay pal", ""), ("Hey Paul.", ""), ("Hey pal, open my calendar.", "open my calendar."), ("\u201cHey Pal\u201d what's up", "what's up")):
            self.assertEqual(wake.after(words), rest, words)

    def test_everything_else_isnt_it(self):
        for words in ("", "Hey", "PayPal.", "My pal is coming over.", "Hey people!", "Hey pass me that.", "A pale blue shirt.", "Okay, let us go.", "I said hey pal to him.", "Hey Palace"):
            self.assertIsNone(wake.after(words), words)


class Called(unittest.TestCase):
    def test_it_may_stand_anywhere(self):
        for words, there in (("and that is why. Hey Pal, open the door", True), ("hey, Paul", True), ("hey my pal", False), ("a pal says hey", False), ("", False), (None, False)):
            self.assertEqual(wake.called(words), there, words)


class Waiting(Setup):
    def test_it_wakes_and_the_page_is_told_once(self):
        self.ear.words = "Hey pal!"
        self.assertEqual(wake.wait(), {"woke": False, "waiting": True})
        self.say(*[QUIET] * 4, *[VOICE] * 6, *[QUIET] * 3)
        self.assertEqual([wake.wait()["woke"], wake.wait()["woke"]], [True, False])
        self.assertEqual(len(FakeMic.opened), 1)  # one microphone, however often the page asks

    def test_of_two_pages_only_one_is_told(self):
        """Real: urPal's page was open a second time, both turned voice mode on, and everything was done twice."""
        self.ear.words, told = "Hey pal!", []
        wake.wait()
        with patch.object(wake, "WAIT", 1):
            pages = [threading.Thread(target=lambda: told.append(wake.wait()["woke"])) for _ in range(2)]
            for page in pages:
                page.start()
            time.sleep(.2)  # both are waiting
            self.say(*[QUIET] * 4, *[VOICE] * 6, *[QUIET] * 3)
            for page in pages:
                page.join(5)
        self.assertEqual(sorted(told), [False, True])

    def test_only_the_beginning_is_listened_to(self):
        wake.wait()
        self.say(*[QUIET] * 4, *[VOICE] * 100)
        self.assertEqual(len(self.ear.asked), len(wake.ASKS))  # long talk, a film: nothing more of it is written down
        self.say(*[QUIET] * (wake.OVER + 1), *[VOICE] * 5, *[QUIET] * 3)
        self.assertEqual(len(self.ear.asked), len(wake.ASKS) + 1)  # and after a pause somebody begins anew

    def test_silence_and_faint_sounds_ask_nobody(self):
        wake.wait()
        self.say(*[QUIET] * 50, *[_isolate.voice(100)] * 20)
        self.assertEqual(self.ear.asked, [])

    def test_nobody_asking_closes_the_microphone(self):
        with patch.object(wake, "GRACE", 0.05):
            wake.wait()
            end = time.time() + 3
            while not FakeMic.opened[0].stopped and time.time() < end:
                time.sleep(0.01)
        self.assertTrue(FakeMic.opened[0].stopped)
        self.assertIsNone(wake.here)

    def test_a_locked_pc_stays_asleep(self):
        self.ear.words, wake.locked.return_value = "Hey pal!", True
        wake.wait()
        self.say(*[QUIET] * 4, *[VOICE] * 6, *[QUIET] * 3)
        self.assertFalse(wake.wait()["woke"])

    def test_it_never_opens_beside_voice_mode_or_without_the_listener(self):
        with patch.object(agent, "VOICE_ON", SimpleNamespace(is_set=lambda: True)):
            self.assertFalse(wake.wait()["waiting"])
        self.ear = None
        self.assertFalse(wake.wait()["waiting"])
        self.assertEqual(FakeMic.opened, [])

    def test_its_off_until_the_user_wants_it(self):
        with patch.object(wake, "wait", return_value={"woke": False, "waiting": True}) as waits:
            with patch.object(library, "prefs", return_value={}):
                self.assertEqual(library.handle({"action": "wake"}), (200, {"woke": False, "waiting": False}))
            waits.assert_not_called()
            with patch.object(library, "prefs", return_value={"urpal-wake": "on"}):
                self.assertTrue(library.handle({"action": "wake"})[1]["waiting"])

    def test_the_log_never_says_what_was_heard(self):
        self.ear.words = "Hey pal, call my doctor"
        with patch.object(agent, "log_line") as log:
            wake.wait()
            self.say(*[QUIET] * 4, *[VOICE] * 8)
        self.assertEqual([call.args[0] for call in log.call_args_list], ["WAKE WORD heard"])


class HandedOver(Setup):
    def woken(self, words, *sounds):
        self.ear.words = words
        wake.wait()
        self.say(*[QUIET] * 4, *sounds)
        got = []
        return wake.hand_to(got.append), got

    def test_what_was_said_with_it_goes_along_to_the_last_piece(self):
        woke, got = self.woken("Hey pal, open my calendar", *[VOICE] * 12)
        self.assertTrue(woke)
        self.assertGreaterEqual(got.count(VOICE), 12)
        self.say(VOICE, VOICE)  # until voice mode's own microphone is open
        self.assertGreaterEqual(got.count(VOICE), 14)
        wake.release()
        self.assertTrue(FakeMic.opened[0].stopped)

    def test_the_word_alone_is_no_request(self):
        self.assertEqual(self.woken("Hey pal!", *[VOICE] * 6, *[QUIET] * 3), (True, []))

    def test_a_request_right_behind_it_isnt_lost(self):
        woke, got = self.woken("Hey pal!", *[VOICE] * 6, *[QUIET] * 3, *[VOICE] * 4)
        self.assertEqual((woke, got.count(VOICE)), (True, 10))

    def test_voice_mode_turned_on_by_hand_gets_nothing_from_before(self):
        self.ear.words = ""
        wake.wait()
        self.say(*[QUIET] * 4, *[VOICE] * 9)
        got = []
        self.assertFalse(wake.hand_to(got.append))
        self.say(VOICE)
        self.assertEqual(got, [])

    def test_a_word_nobody_took_is_forgotten(self):
        self.ear.words = "Hey pal!"
        wake.wait()
        self.say(*[QUIET] * 4, *[VOICE] * 6, *[QUIET] * 3)
        wake.here.at -= wake.KEEPS + 1
        self.say(QUIET)
        got = []
        self.assertFalse(wake.hand_to(got.append))


class BackToWaiting(unittest.TestCase):
    def test_after_quiet_and_never_while_they_speak(self):
        def pieces(ended, speaking=False, talking=False, unheard=False):
            return SimpleNamespace(ended=time.time() - ended, speaking=speaking, talking=lambda: talking, unheard=lambda: unheard)
        long_ago = time.time() - 100
        self.assertTrue(live_mode.gone_quiet(pieces(wake.REST + 1), long_ago))
        for still in (pieces(5), pieces(90, speaking=True), pieces(90, talking=True), pieces(90, unheard=True)):
            self.assertFalse(live_mode.gone_quiet(still, long_ago))
        self.assertFalse(live_mode.gone_quiet(pieces(90), time.time() - 5))  # a long task ended just now


if __name__ == "__main__":
    unittest.main()
