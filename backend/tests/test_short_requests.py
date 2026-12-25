"""A short request in voice mode ("open YouTube", "pause it"): all of it is counted, somebody else is asked for its words when Gemini wrote none down, Gemini gets them,
and it's never dropped without a word to the user. Real, 2026-12-24: the first 0.2 to 0.3 s weren't counted, so nothing of this happened for requests that short."""
import queue
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import live_mode
import test_fast_mode as fast
from test_voice import QUIET, Spoken, noise

mic, call, said, voice = live_mode.mic, fast.call, fast.said, _isolate.voice
NOT_CAUGHT = "I didn't catch that. Please say it again."


class AllOfItCounts(unittest.TestCase):
    def pieces(self, *sounds, known=0):
        asked = []
        with patch.object(mic.Pieces, "WORDLESS", 0.01):
            pieces = mic.Pieces(lambda sound: None, lambda what: None)
            pieces.voice, pieces.on_wordless = known, lambda number, sound: asked.append(number)
            for sound in [QUIET] * 8 + list(sounds) + [QUIET] * 8:
                pieces(sound)
                pieces.answered()
            time.sleep(0.06)
        return pieces, asked

    def test_a_request_counts_from_its_first_sound(self):
        for long in (3, 4, 6, 15):
            for high in (110, 230):
                pieces, asked = self.pieces(*[voice(5000, high)] * long)
                self.assertEqual((pieces.sang, len(pieces.story[-1][5])), (long, long), (long, high))
                self.assertEqual(asked, [1], (long, high))  # nobody wrote it down: a second listener is asked
                self.assertTrue(pieces.unanswered())  # and the next session gets it when this one ends

    def test_a_knock_a_breath_and_a_tv_are_still_asked_about_by_nobody(self):
        for sounds, known in (([noise(6000, 1, 0.3)] * 2, 0), ([noise(900, n) for n in range(5)], 0), ([noise(5000, n) for n in range(12)], 0), ([voice(1000)] * 6, 5000)):
            self.assertEqual(self.pieces(*sounds, known=known)[1], [])

    def test_as_much_as_before_makes_it_surely_spoken(self):
        # Without any words, a click is done only for what was clearly said: 0.9 s of voice, as before (7 of the 9 or 10 were counted).
        self.assertTrue(self.pieces(*[voice(5000)] * 10, known=5000)[0].clearly(live_mode.SURELY_SPOKEN))
        self.assertFalse(self.pieces(*[voice(5000)] * 7, known=5000)[0].clearly(live_mode.SURELY_SPOKEN))

    def test_nothing_is_surely_them_before_their_first_words(self):
        # A song on a phone, before the user had said a word, was "clearly spoken": the click Gemini made of it was done.
        for long in (10, 30):
            self.assertFalse(self.pieces(*[voice(5000)] * long)[0].clearly(live_mode.SURELY_SPOKEN), long)


def speaks():
    """In a script: the user says something short, 0.4 s."""
    for sound in [_isolate.VOICE] * 4 + [QUIET] * 6:
        fast.FakeMic.opened[-1].on_sound(sound)


class NeverDroppedSilently(Spoken):
    """The pretend microphone begins with 0.4 s of voice; Gemini writes nothing down for it."""

    def short(self, *script, heard="", after=0.03):
        """heard: what the second listener writes down, or its error; after: how long it takes."""
        def write_down(sound):
            time.sleep(after)
            if isinstance(heard, Exception):
                raise heard
            return heard
        session = fast.FakeLive(list(script))
        session.inbox, scripted = queue.Queue(), session.next

        def following(timeout):
            got = session.inbox.get() if not session.inbox.empty() else scripted(timeout)
            if got is None:
                fast.FakeMic.opened[-1].on_sound(QUIET)  # a microphone never stops
            return got() if callable(got) else got
        session.next = following
        with patch.object(live_mode, "LATE_WORDS", 0.15), patch.object(mic.Pieces, "WORDLESS", 0.02), patch.object(mic.Pieces, "HOLD", 0.02), \
             patch.object(mic.Pieces, "SPARE", 0), patch("agents.write_down", side_effect=write_down):
            (live,), events, steps = self.run_voice(session)
        return live, events, steps

    def test_the_user_is_told_when_nobody_could_write_it_down(self):
        # Real: "open YouTube". The step was thrown away, nothing came up, and voice mode was turned off and on again four times.
        page = call("open_url", url="https://www.youtube.com")
        for heard, told in ((ConnectionError("HTTP Error 429"), [NOT_CAUGHT]), ("", [])):
            live, events, steps = self.short(page, *[None] * 60, self.CLOSED, heard=heard)
            self.assertEqual((steps, [text for text in self.said(events) if text == NOT_CAUGHT]), ([], told), heard)

    def test_the_second_listeners_words_make_it_count(self):
        live, events, steps = self.short(call("open_url", url="https://www.youtube.com"), *[None] * 10, call("done", reply="YouTube is open."), self.CLOSED, heard="open youtube")
        self.assertEqual((steps, self.said(events)[0]), ([("open_url", {"url": "https://www.youtube.com"})], "YouTube is open."))
        self.assertFalse([text for text in live.texts if "wasn't written down" in text])  # it understood by itself

    def test_gemini_gets_the_words_it_did_nothing_about(self):
        live, events, steps = self.short(*[None] * 60, call("click", name="Pause"), call("done", reply="Paused."), self.CLOSED, heard="pause it")
        told = [text for text in live.texts if "wasn't written down" in text]
        self.assertEqual(len(told), 1)
        self.assertIn("pause it", told[0])
        self.assertEqual((steps, self.said(events)[0]), ([("click", {"name": "Pause"})], "Paused."))
        self.assertEqual([fields["text"] for kind, fields in events if kind == "heard"][-1], "pause it")

    def test_also_in_the_middle_of_a_task_but_never_after_a_step_of_its_own(self):
        # A second "pause" plays the video again.
        for script, told in (([None] * 60, 1), ([*[None] * 20, call("click", name="Pause"), *[None] * 60], 0)):
            live, events, steps = self.short(said("open the video"), call("press", keys="1"), speaks, *script, call("done", reply="Done."), self.CLOSED, heard="pause it", after=0.15)
            self.assertEqual(len([text for text in live.texts if "go on with what's left" in text]), told, len(script))
            self.assertIn("pause it", [fields["text"] for kind, fields in events if kind == "heard"][-1])

    def test_its_name_written_down_for_a_short_request(self):
        # Real: "exit full screen" was written down as "urPal", which is how noises are, and left out.
        live, events, steps = self.short(said("play the video"), call("press", keys="k"), speaks, said("urPal"), *[None] * 60, call("press", keys="f"), call("done", reply="Done."), self.CLOSED,
                                         heard="exit full screen")
        self.assertEqual(len([text for text in live.texts if "only a noise" in text]), 1)  # at once: "urPal" was typed into a search
        self.assertIn("exit full screen", [fields["text"] for kind, fields in events if kind == "heard"][-1])
        for heard in ("", "urPal", "Ur pal!"):
            live, events, steps = self.short(said("play the video"), call("press", keys="k"), speaks, said("urPal"), *[None] * 60, call("done", reply="Done."), self.CLOSED, heard=heard)
            self.assertEqual([fields["text"] for kind, fields in events if kind == "heard"], ["play the video"], heard)


if __name__ == "__main__":
    unittest.main()
