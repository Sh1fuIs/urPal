"""urPal's own listener (own_ear.py): its words go to Gemini with the sound, they're what the user sees, nothing waits for them, and without it everything is as before."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import live_mode
import own_ear
import test_fast_mode as fast
from test_voice import QUIET, Spoken

agent = live_mode.agent
mic, call, said, voice = live_mode.mic, fast.call, fast.said, _isolate.voice


class Pretend:
    """A listener that hears these words in everything, after so many seconds."""

    def __init__(self, *words, after=0.0):
        self.words, self.after, self.sounds = list(words), after, []

    def free(self):
        return self.live

    live = False

    def ask(self, sound, then=None):
        asked = own_ear.Asked(sound)
        if then:
            then("open")
            return asked
        self.sounds.append(sound)
        asked.words, late = (self.words.pop(0) if len(self.words) > 1 else self.words[0]), self.after
        threading.Timer(late, asked.done.set).start() if late else asked.done.set()
        return asked

    def summary(self):
        return "pretend"


class WithTheSound(unittest.TestCase):
    def say(self, ear, *sounds, known=0, live=None):
        went = []
        pieces = mic.Pieces(lambda sound: went.append("sound"), went.append)
        pieces.ear, pieces.on_own, pieces.voice = ear, lambda words: went.append("words: " + words), known
        pieces.on_live, pieces.on_voice = live, lambda: None
        for sound in [QUIET] * 8 + list(sounds) + [QUIET] * 8:
            pieces(sound)
        return pieces, [what for what in went if what != "sound"]

    def test_the_words_go_before_the_end_of_the_piece(self):
        ear = Pretend("open YouTube")
        pieces, went = self.say(ear, *[voice(5000)] * 10)
        self.assertEqual(went, ["activityStart", "words: open YouTube", "activityEnd"])
        self.assertEqual((len(ear.sounds), pieces.own_words(1), pieces.own_words(2)), (1, "open YouTube", ""))  # asked once, at the first pause

    def test_a_pause_in_the_middle_is_asked_again_with_all_of_it(self):
        ear = Pretend("open", "open YouTube")
        pieces, went = self.say(ear, *[voice(5000)] * 6, QUIET, QUIET, QUIET, *[voice(5000)] * 6)
        self.assertEqual([what for what in went if what.startswith("words")], ["words: open YouTube"])
        self.assertGreater(len(ear.sounds[1]), 1.5 * len(ear.sounds[0]))

    def test_the_words_are_shown_while_they_are_said(self):
        ear, shown = Pretend("open YouTube"), []
        ear.live = True
        _, went = self.say(ear, *[voice(5000)] * 10, live=shown.append)
        self.assertGreater(len(shown), 1)
        self.assertEqual((set(shown), went), ({"open"}, ["activityStart", "words: open YouTube", "activityEnd"]))

    def test_a_slow_one_holds_nothing_up_for_long(self):
        with patch.object(mic.Pieces, "OWN_WAIT", 0.05):
            began = time.time()
            _, went = self.say(Pretend("open YouTube", after=5), *[voice(5000)] * 10)
        self.assertLess(time.time() - began, 2)
        self.assertEqual(went, ["activityStart", "activityEnd"])

    def test_nothing_is_said_about_a_sound_without_words_or_a_soft_voice(self):
        for ear, sounds, known in ((Pretend(""), [voice(5000)] * 10, 0), (Pretend("thank you"), [voice(1000)] * 10, 5000)):
            self.assertEqual(self.say(ear, *sounds, known=known)[1], ["activityStart", "activityEnd"])

    def test_an_answer_to_a_card_leaves_no_words_behind(self):
        pieces, _ = self.say(Pretend("yes"), *[voice(5000)] * 10)
        pieces.forget()
        self.assertEqual(pieces.own_words(1), "")


class InVoiceMode(Spoken):
    def run_with(self, ear, *script, spoken=("en-US",)):
        with patch.object(own_ear, "start", return_value=ear), patch.object(live_mode, "languages", lambda: list(spoken)):
            (live,), events, steps = self.run_voice(fast.FakeLive(list(script)))
        return live, [fields["text"] for kind, fields in events if kind == "heard"], steps

    def test_the_sessions_words_count_when_both_heard_about_the_same(self):
        # Real: "How many dollars it has?" for "how many downloads it has".
        live, heard, steps = self.run_with(Pretend("How many dollars it has?"), said("How many downloads"), said(" it has?"), call("click", name="Releases"), call("done", reply="Done."), self.CLOSED)
        self.assertEqual(heard[-1], "How many downloads it has?")
        self.assertTrue([text for text in live.texts if "dollars" in text and "can be wrong" in text])
        self.assertEqual(steps, [("click", {"name": "Releases"})])

    def test_its_own_count_when_the_session_heard_something_else_altogether(self):
        # Real: "Can you open Roblox?" was written down in French, and other requests in Hindi or Spanish.
        for written in (("बहुत है।",), ("¿Qué leo", " después?")):
            _, heard, _ = self.run_with(Pretend("Can you go back?"), *map(said, written), call("done", reply="Done."), self.CLOSED)
            self.assertEqual(heard, ["Can you go back?"])

    def test_who_speaks_two_languages_is_understood_in_both(self):
        # urPal's own listener writes down one language only: words in the other one became wrong English.
        for spoken, expected in ((("en-US", "es-US"), "¿Qué leo después?"), (("en-US",), "Kelly old spray")):
            _, heard, _ = self.run_with(Pretend("Kelly old spray"), said("¿Qué leo"), said(" después?"), call("done", reply="Done."), self.CLOSED, spoken=spoken)
            self.assertEqual(heard[-1], expected)

    def test_its_own_never_replace_words_in_the_same_language(self):
        # Real: "Can you open Claude?" became "Kelly Owen Clark", and nothing was opened.
        _, heard, _ = self.run_with(Pretend("Kelly Owen Clark."), said("Can you open Claude?"), call("done", reply="Done."), self.CLOSED)
        self.assertEqual(heard, ["Can you open Claude?"])

    def test_another_language_in_another_voice_is_nobodys_request(self):
        # Real: talk in the room in another language became English words that nobody had said, and urPal looked for what to do about it.
        for theirs, expected in ((False, []), (True, ["Blue garden"])):
            with patch.object(mic.Pieces, "theirs", return_value=theirs), patch.object(mic.Pieces, "voice", 1000, create=True):
                build = mic.Pieces.__init__

                def known(pieces, *a, **k):
                    build(pieces, *a, **k)  # noqa: B023
                    pieces.voice = 1000
                with patch.object(mic.Pieces, "__init__", known):
                    _, heard, _ = self.run_with(Pretend("Blue garden"), said("आज मौसम अच्छा है।"), call("done", reply="Done."), self.CLOSED)
            self.assertEqual(heard, expected)

    def test_over_a_video_the_sessions_words_count(self):
        # Real: "Pause." was "Plus..." for urPal's own listener, with a video on.
        with patch.object(mic.Pieces, "with_video", return_value=True):
            live, heard, _ = self.run_with(Pretend("Plus"), said("Pause."), call("done", reply="Done."), self.CLOSED)
            self.assertEqual(heard, ["Pause."])
            self.assertFalse([text for text in live.texts if "Plus" in text])
            _, heard, _ = self.run_with(Pretend("Can you go back?"), said("बहुत है।"), call("done", reply="Done."), self.CLOSED)
            self.assertEqual(heard, ["Can you go back?"])

    def test_soft_words_are_listened_to_on_this_pc_for_hey_pal(self):
        made, told, build = [], [], mic.Pieces

        def pieces(*a, **k):
            made.append(build(*a, **k))
            made[-1].heard_later = lambda number, wanted: told.append((number, wanted))
            made[-1].nobody_listens = lambda number: told.append((number, "nobody"))
            return made[-1]

        def act(name, args):
            for number in (1, 2, 3, 4):
                made[0].on_later(number, b"sound")
                time.sleep(.05)
            return {"ok": True}
        ear = Pretend("nice weather today", "so he said hey Pal, open the door", "turn it up", "Turn it up!")
        ear.ready, ear.over = True, False
        with patch.object(mic, "Pieces", side_effect=pieces), patch.object(own_ear, "start", return_value=ear), patch.object(agent, "log_line") as log:
            self.run_voice([said("press the first"), call("press", keys="1"), call("done", reply="Pressed."), self.CLOSED], acted=act)
        self.assertEqual(told, [(1, False), (2, True), (3, False), (4, True)])  # the same once more: it's the user
        self.assertNotIn("weather", str(log.call_args_list))  # what others say stays out of the log

    def test_without_words_or_without_it_everything_is_as_before(self):
        for ear in (None, Pretend("")):
            live, heard, _ = self.run_with(ear, said("open the video"), call("done", reply="Done."), self.CLOSED)
            self.assertEqual(heard, ["open the video"])
            self.assertFalse([text for text in live.texts if "a second listener wrote" in text])


class ItsProcess(unittest.TestCase):
    ECHO = ("import sys, struct\nsys.path.insert(0, {here!r})\nimport own_ear\nout = sys.stdout.buffer\nown_ear.give(out, b'ready')\n"
            "while (sound := own_ear.part(sys.stdin.buffer)) is not None:\n    if sound == b'end': break\n    own_ear.give(out, str(len(sound)).encode())\n")

    def ear(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        script = Path(folder.name) / "echo.py"
        script.write_text(self.ECHO.format(here=str(Path(own_ear.__file__).parent)), encoding="utf-8")
        with patch.object(own_ear, "__file__", str(script)):
            ear = own_ear.Ear(Path(folder.name), "en")
        self.addCleanup(ear.process.wait, 5)
        self.addCleanup(ear.process.stdin.close)
        self.addCleanup(ear.process.stdout.close)
        self.addCleanup(ear.close)
        until = time.time() + 10
        while not ear.ready and time.time() < until:
            time.sleep(0.01)
        return ear

    def test_sound_goes_there_and_words_come_back(self):
        asked = self.ear().ask(b"ab" * 500)
        self.assertTrue(asked.done.wait(5))
        self.assertEqual(asked.words, "1000")

    def test_one_that_ended_is_asked_nothing_more(self):
        ear = self.ear()
        ear.ask(b"end")
        ear.process.wait(5)
        until = time.time() + 5
        while not ear.over and time.time() < until:
            time.sleep(0.01)
        self.assertTrue(ear.ask(b"ab").done.is_set())

    def test_it_only_starts_with_its_files_and_a_language_it_knows(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(own_ear, "Ear") as made:
            self.assertIsNone(own_ear.start(Path(folder), ["en-IN"]))
            for file in ("model/" + own_ear.MODEL, "lib/transcribe.dll"):
                (Path(folder) / file).parent.mkdir()
                (Path(folder) / file).write_bytes(b"")
            self.assertIsNone(own_ear.start(Path(folder), ["hi-IN", "en-IN"]))
            self.assertIs(own_ear.start(Path(folder), ["en-IN"]), made.return_value)
            own_ear.here = None


if __name__ == "__main__":
    unittest.main()
