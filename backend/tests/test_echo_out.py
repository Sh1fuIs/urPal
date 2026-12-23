"""urPal's own echo filter (echo_out.py, mic.EchoOut): what the PC plays is taken out of the microphone, and the user's voice stays. No test opens a microphone or
plays a sound. The filter itself needs numpy, which only the app's own Python has: run this file with that one too."""
import array
import math
import random
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import _isolate  # noqa: F401  (first: tests never touch the real urPal data)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mic  # noqa: E402

try:
    import echo_out  # noqa: E402
except ImportError:
    echo_out = None

BACKEND = Path(__file__).resolve().parents[1]
RATE = mic.RATE


def level(samples):
    return 10 * math.log10(sum(v * v for v in samples) / max(1, len(samples)) + 1)


@unittest.skipUnless(echo_out, "no numpy in this Python")
class TheFilter(unittest.TestCase):
    def through(self, heard, played):
        """[(how much more than the PC's leftovers, whether it was found, the sound)] for each 100 ms."""
        np, there, out = echo_out.np, [0], []
        played, heard = np.array(played, float), np.clip(np.rint(np.array(heard)), -32768, 32767).astype("<i2")

        def pc(start, size):  # as it comes live: never more of it than of the microphone
            at = np.arange(start, start + size)
            return np.where((at >= 0) & (at < there[0]), played[np.clip(at, 0, len(played) - 1)], 0.0)
        it = echo_out.Filter(pc)
        for at in range(0, len(heard), 1600):
            there[0] = at + 1600
            it.feed(heard[at:at + 1600].tobytes())
            it.go(there[0], out.append)
        return [(*echo_out.HEAD.unpack(piece[:8]), array.array("h", piece[8:])) for piece in out]

    def room(self, seconds, delay, faster=0.0, voice=(8, 9.5)):
        """(microphone, PC's sound): a noise that changes like speech, through speakers and a room, and somebody speaking over it."""
        random.seed(4)
        n = seconds * RATE
        played, low = [], 0.0
        for i in range(n):
            low = 0.9 * low + random.gauss(0, 1) * 1300 * (0.25 + abs(math.sin(i / 2900)) * abs(math.sin(i / 7100)))
            played.append(low if i > RATE // 2 else 0.0)
        heard = []
        for i in range(n):
            at = i * (1 + faster) - delay
            whole = math.floor(at)
            part = at - whole
            echo = sum(much * ((1 - part) * played[whole - late] + part * played[whole - late + 1])
                       for late, much in ((0, 0.5), (37, -0.2), (211, 0.15), (900, 0.08)) if 0 <= whole - late < n - 1)
            speaking = voice[0] * RATE <= i < voice[1] * RATE
            heard.append(echo + random.gauss(0, 12) + (sum(math.sin(2 * math.pi * 140 * k * i / RATE) / k for k in range(1, 12)) * 700 if speaking else 0))
        return heard, played

    def check(self, heard, played):
        out = self.through(heard, played)
        self.assertEqual(len(out), len(heard) // 1600)  # a piece in is a piece out: nothing waits
        part = lambda sound, a, b: [v for piece in sound[int(a * 10):int(b * 10)] for v in piece]
        cleaned, plain = [piece[2] for piece in out], [heard[at:at + 1600] for at in range(0, len(heard), 1600)]
        self.assertLess(level(part(cleaned, 6, 7.9)), level(part(plain, 6, 7.9)) - 15)  # the PC's sound
        voice = [sum(math.sin(2 * math.pi * 140 * k * i / RATE) / k for k in range(1, 12)) * 700 for i in range(RATE)]
        self.assertAlmostEqual(level(part(cleaned, 8.2, 9.3)), level(voice), delta=1.5)  # the user's voice
        self.assertGreater(min(more for more, _, _ in out[82:93]), 5)
        self.assertLess(sorted(more for more, _, _ in out[60:79])[14], mic.Pieces.BEGINS)
        self.assertTrue(all(found for _, found, _ in out[30:]))
        self.assertFalse(out[2][1])  # nothing played yet

    def test_what_the_pc_plays_is_taken_out_and_the_voice_stays(self):
        self.check(*self.room(10, 1300))

    def test_speakers_that_are_late_and_a_clock_of_their_own(self):
        self.check(*self.room(10, 5200, faster=6e-5))  # a third of a second, as Bluetooth is; 60 of a million faster

    def test_with_nothing_playing_or_headphones_the_microphone_is_as_it_was(self):
        random.seed(5)
        heard = [random.randint(-3000, 3000) for _ in range(4 * RATE)]
        for played in ([0] * len(heard), [random.randint(-3000, 3000) for _ in heard]):
            out = self.through(heard, played)
            sound = [v for piece in out for v in piece[2]]
            self.assertLessEqual(max(abs(a - b) for a, b in zip(sound[1000 + 448:], heard[1000:])), 1)  # 28 ms later, nothing else
            self.assertFalse(any(found for _, found, _ in out))

    def test_every_piece_comes_back_in_order_and_it_ends_with_voice_mode(self):
        got = []
        # As the app's own Python runs it: that one doesn't look next to the file. It never got the PC's sound then, and nothing said so.
        numpy, file = str(Path(echo_out.np.__file__).parents[1]), str(BACKEND / "echo_out.py")
        program = [sys.executable, "-P", "-c", f"import sys, runpy; sys.path = [p for p in sys.path if p] + [{numpy!r}]; runpy.run_path({file!r}, run_name='__main__')"]
        with patch.object(mic.EchoOut, "NEEDS", BACKEND), patch.object(mic.EchoOut, "PROGRAM", program):
            it = mic.EchoOut(lambda sound, found, was: got.append((sound, was)))
            until = time.time() + 10
            while not it.ready and time.time() < until:
                time.sleep(0.01)
            given = [bytes([n, 1]) * 1600 for n in range(20)]
            began = time.time()
            for n, sound in enumerate(given):
                self.assertTrue(it.give(sound))
                while len(got) <= n and time.time() < until:  # each before the next one is given: one held back was 0.1 s late
                    time.sleep(0.002)
            took = time.time() - began
        self.assertEqual([was for _, was in got], given)
        self.assertIsInstance(got[0][0], mic.Heard)
        self.assertFalse(it.broken())
        self.assertLess(took, 2)
        self.assertEqual(it.stop(), [])
        self.assertIsNotNone(it.process.wait(5))
        self.assertFalse(it.give(given[0]))


class InUrPal(unittest.TestCase):
    def without(self, **now):
        it, heard = object.__new__(mic.WithoutThePC), []
        it.on_sound, it.over, it.heard, it.thread = heard.append, threading.Event(), time.time(), SimpleNamespace(is_alive=lambda: True)
        it.playing = now.get("playing", True)
        return it, heard

    def test_until_it_finds_the_pcs_sound_windows_filter_goes_on(self):
        it, heard = self.without()
        it._cleaned(mic.Heard(b"own"), False, b"plain")  # Windows' filter gives its own meanwhile
        self.assertEqual((heard, it.found), ([], False))
        it._cleaned(mic.Heard(b"own"), True, b"plain")
        self.assertEqual((heard, it.found), ([b"own"], True))
        it.playing = False
        it._cleaned(b"quiet", False, b"plain")
        self.assertEqual(heard, [b"own", b"quiet"])
        it.playing, it.heard = True, 0
        it._cleaned(b"own", False, b"plain")  # and Windows' filter gives nothing: never deaf
        self.assertEqual(heard, [b"own", b"quiet", b"plain"])

    def test_with_nothing_playing_the_microphone_goes_on_as_it_is(self):
        # The filter gives everything back 0.03 s later: only while there's something to take out.
        it, heard = self.without(playing=False)
        def piece(more):
            sound = mic.Heard(b"own")
            sound.more = more
            return sound
        for _ in range(it.SILENT + 2):
            it._cleaned(piece(99.0), False, b"plain")
        self.assertEqual(heard, [b"own"] * it.SILENT + [b"plain"] * 2)
        it._cleaned(piece(1.1), True, b"plain")
        self.assertEqual(heard[-1], b"own")  # at once, when something plays

    def test_the_log_says_how_it_did_in_numbers_only(self):
        it, _ = self.without()
        self.assertIn("didn't run", it.summary())
        it.own = SimpleNamespace(ready=True)
        for found in (True, True, False):
            sound = mic.Heard(b"own")
            sound.took = 0.006
            it._cleaned(sound, found, b"plain")
        self.assertEqual(it.summary(), "the PC's sound taken out of 2 pieces, 6 ms each")

    def test_a_filter_that_hangs_loses_no_sound(self):
        blocked = threading.Event()
        self.addCleanup(blocked.set)
        out = SimpleNamespace(read=lambda size, first=[1]: bytes(size) if first and first.pop() else blocked.wait(9) and b"", close=lambda: None)
        process = SimpleNamespace(stdin=SimpleNamespace(write=lambda sound: blocked.wait(9), flush=lambda: None, close=lambda: None), stdout=out, poll=lambda: None, kill=lambda: None)
        it, heard = self.without(playing=False)
        sounds = [bytes([n]) * mic.PIECE for n in range(6)]
        with patch.object(mic.subprocess, "Popen", return_value=process) as started, patch.object(mic.EchoOut, "LATE", 0.15), patch.object(it, "TRIES", 1), \
             patch.object(mic.EchoOut, "NEEDS", BACKEND):
            it.fresh()
            until = time.time() + 2
            while not it.own.ready and time.time() < until:
                time.sleep(0.005)
            began = time.time()
            for sound in sounds:
                it.plain(sound)
                time.sleep(0.05)
        self.assertLess(time.time() - began, 1)  # and never holds up the microphone
        self.assertEqual((heard, started.call_count, it.own), (sounds, 1, None))

    def test_without_numpy_everything_is_as_before(self):
        it, heard = self.without(playing=False)
        with patch.object(mic.subprocess, "Popen") as started, patch.object(mic.EchoOut, "NEEDS", BACKEND / "not there"):
            it.fresh()
        it.plain(b"user")
        self.assertEqual((heard, it.own, started.called), ([b"user"], None, False))

    def test_whats_left_of_a_video_is_nobody_speaking(self):
        def begun(more):
            marks = []
            pieces = mic.Pieces(lambda sound: None, marks.append)
            for sound in [bytes(3200)] * 5 + [_isolate.VOICE] * 10:
                sound = mic.Heard(sound)
                sound.more = more
                pieces(sound)
            return marks
        self.assertEqual(begun(1.1), [])
        self.assertEqual(begun(8.0), ["activityStart"])
        self.assertEqual(begun(99.0), ["activityStart"])

    def test_a_release_is_never_built_without_it(self):
        self.assertIn(r"backend\lib\numpy", (BACKEND.parent / "installer/build.ps1").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
