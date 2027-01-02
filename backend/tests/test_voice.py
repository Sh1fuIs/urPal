"""Voice mode against what's in a real room: breaths, keys, coughs, a TV, corrections, sessions that end, microphones that go away.
Run: python -m unittest discover -s tests"""
import array
import math
import queue
import random
import sys
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import _isolate  # noqa: F401  (first: tests never touch the real urPal data)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent  # noqa: E402
import live_mode  # noqa: E402
import test_fast_mode as fast  # noqa: E402

mic, call, said, voice = live_mode.mic, fast.call, fast.said, _isolate.voice
QUIET = bytes(3200)


def noise(loudness, seed=1, share=1.0):
    """100 ms of a sound without a pitch. share: how much of it there is (a key press is over in 30 ms)."""
    luck = random.Random(seed)
    return array.array("h", [int(luck.gauss(0, loudness * 1.25)) if n < 1600 * share else 0 for n in range(1600)]).tobytes()


class WhatCountsAsSpeech(unittest.TestCase):
    def pieces(self, sounds, voice_known=0):
        marks = []
        pieces = mic.Pieces(lambda sound: None, marks.append)
        pieces.voice = voice_known
        for sound in sounds:
            pieces(sound)
            pieces.answered()
        return pieces, marks.count("activityStart")

    def test_a_voice_has_a_pitch_and_noises_have_none(self):
        for high in (90, 120, 180, 260, 340):  # deep to high voices
            self.assertGreaterEqual(mic.pitch(voice(4000, high)), mic.VOICE, high)
        for seed in range(12):
            for share in (1.0, 0.3):
                self.assertLess(mic.pitch(noise(3000, seed, share)), mic.VOICE)
        self.assertEqual(mic.pitch(QUIET), 0)
        self.assertEqual(mic.pitch(b""), 0)

    def test_a_voice_that_begins_or_ends_inside_a_piece_still_has_its_pitch(self):
        # "Stop" and "yes" in a deep voice: 0.3 s of voice, swelling and fading, and not heard at all.
        whole = array.array("h", voice(5000, 95))
        for shape in (lambda n: n / 1600, lambda n: 1 - n / 1600, lambda n: float(n > 700)):
            self.assertGreaterEqual(mic.pitch(array.array("h", [int(v * shape(n)) for n, v in enumerate(whole)]).tobytes()), mic.VOICE)

    def test_breaths_keys_and_a_fan_are_never_the_user(self):
        # Each of them held back every step for 4 s and cut off what Gemini was deciding: with a breath every 3 s, 90% of the time.
        breaths = ([QUIET] * 10 + [noise(400, n) for n in range(5)]) * 6
        keys = ([noise(2500, n, 0.3) for n in range(3)] + [QUIET] * 4) * 8
        fan = [QUIET] * 5 + [noise(300 + n % 3, n) for n in range(60)]
        for name, sounds in (("breaths", breaths), ("keys", keys)):
            pieces, started = self.pieces(sounds)
            self.assertEqual(started, 0, name)
            self.assertGreater(pieces.sounds, 3, name)  # counted, for the log
        self.assertLessEqual(self.pieces(fan)[1], 1)  # it goes on for ever, so it's the room after its first second

    def test_somebody_who_whispers_is_heard(self):
        self.assertEqual(self.pieces([QUIET] * 10 + [noise(900, n) for n in range(14)] + [QUIET] * 6)[1], 1)

    def test_one_short_word_is_heard_with_what_came_before_it(self):
        sent, marks = [], []
        pieces = mic.Pieces(sent.append, marks.append)
        soft, word = noise(300, 3), voice(5000)
        for sound in [QUIET] * 8 + [soft, word, word] + [QUIET] * 5:
            pieces(sound)
        self.assertEqual(marks, ["activityStart", "activityEnd"])
        self.assertEqual((sent.count(soft), sent.count(word)), (1, 2))  # "stop": its first letter has no pitch yet

    def test_a_softer_voice_far_away_is_not_the_user_but_the_user_may_speak_softly(self):
        far, softly = voice(200), voice(1100)
        self.assertEqual(self.pieces([QUIET] * 8 + [far] * 6 + [QUIET] * 6, voice_known=4500)[1], 0)
        self.assertEqual(self.pieces([QUIET] * 8 + [softly] * 6 + [QUIET] * 6, voice_known=4500)[1], 1)
        self.assertEqual(self.pieces([QUIET] * 8 + [far] * 6 + [QUIET] * 6)[1], 1)  # nobody spoke yet: this may be them

    def test_the_users_loudness_is_learned_from_what_had_words(self):
        pieces, _ = self.pieces([QUIET] * 8 + [voice(6000)] * 5 + [QUIET] * 6)
        self.assertEqual(pieces.voice, 0)  # no words came
        pieces.words_came()
        loud = pieces.voice
        self.assertGreater(loud, 1000)
        for sound in [voice(900)] * 5 + [QUIET] * 6:
            pieces(sound)
        pieces.words_came()
        self.assertEqual(pieces.voice, loud * 0.95)  # a TV is never soon as loud as the user
        self.assertIn("2 pieces of speech, 0 without words", pieces.summary())

    def test_a_tv_doesnt_cut_off_a_step_and_the_user_always_does(self):
        # Real Gemini with people talking in the room: 8 steps cut off, each because somebody said something right then.
        marks, working = [], [True]
        pieces = mic.Pieces(lambda sound: None, marks.append, working=lambda: working[0])
        pieces.voice = 4500
        tv, user = [voice(1500)] * 6 + [QUIET] * 6, [voice(6000)] * 4 + [QUIET] * 6
        for sound in [QUIET] * 8 + tv:
            pieces(sound)
        self.assertEqual((marks, pieces.talking()), ([], False))  # nothing is held or cut off
        for sound in user:
            pieces(sound)
        self.assertEqual(marks, ["activityStart", "activityEnd"])  # the user: at once, with all that was said before
        pieces.answered()
        marks.clear()
        for sound in tv:
            pieces(sound)
        self.assertEqual(marks, [])
        working[0] = False  # the task is done: whatever was said goes to Gemini now, it may have been the user after all
        pieces(QUIET)
        self.assertEqual(marks, ["activityStart", "activityEnd"])

    def test_gemini_is_told_when_words_were_much_softer_than_the_users(self):
        # "And now the weather", said on TV, opened Google.
        sent = []
        pieces = mic.Pieces(lambda sound: None, sent.append)
        pieces.on_soft = lambda: sent.append("soft")
        for loudness in (6000, 6000, 1500):
            for sound in [QUIET] * 8 + [voice(loudness)] * 6 + [QUIET] * 6:
                pieces(sound)
                pieces.answered()
            pieces.words_came()
            self.assertEqual(pieces.faint(), loudness == 1500)  # the page keeps the last answer up while only a TV talks
        self.assertEqual(sent, ["activityStart", "activityEnd"] * 2 + ["activityStart", "soft", "activityEnd"])

    def said(self, pieces, *sounds):
        for sound in [QUIET] * 8 + [one for one in sounds] + [QUIET] * 8:
            pieces(sound)
            pieces.answered()
        pieces.words_came()

    def test_one_shout_does_not_make_the_user_a_tv(self):
        # After one phrase ten times louder, 19 of the next 34 normal requests were told to be a TV's.
        soft = []
        pieces = mic.Pieces(lambda sound: None, lambda what: None)
        pieces.on_soft = lambda: soft.append(1)
        for loudness in (1500, 1500, 15000) + (1500,) * 6:
            self.said(pieces, *[voice(loudness)] * 6)
        self.assertEqual(soft, [])

    def test_a_shout_as_the_very_first_words_does_not_either(self):
        # Nothing was known of their voice yet: the next ten normal requests counted as a TV's.
        soft = []
        pieces = mic.Pieces(lambda sound: None, lambda what: None)
        for number, loudness in enumerate((15000,) + (1500,) * 7):
            pieces.on_soft = lambda: soft.append(number)
            self.said(pieces, *[voice(loudness)] * 6)
        self.assertLessEqual(max(soft, default=0), 2)
        self.said(pieces, *[voice(300)] * 6)
        self.assertTrue(pieces.faint())  # and a TV is still told apart

    def after_the_last_word(self, music, *said):
        """When the pieces end, in 100 ms after the last word, with this going on in the room all the time."""
        def both(one, other):
            return mic.array.array("h", [max(-32768, min(32767, a + b)) for a, b in zip(mic.array.array("h", one), mic.array.array("h", other))]).tobytes()
        ends, spoken = [], 40 + len(said)
        pieces = mic.Pieces(lambda sound: None, lambda what: ends.append(at + 1 - spoken) if what == "activityEnd" else None)
        for at, sound in enumerate([QUIET] * 40 + list(said) + [QUIET] * 60):
            pieces(both(sound, music(at)) if music else sound)
            pieces.answered()
        return [end for end in ends if end > -len(said)]

    def test_music_from_a_phone_does_not_keep_a_request_open(self):
        # It went out 3.9 s after the last word, or only after 10 s: the PC doesn't play that music, so its own echo filter doesn't know it.
        def music(at):
            return voice((1500, 1200, 900, 1300, 800)[at % 5], (196, 220, 262, 294, 330)[at // 4 % 5])
        words = [voice(6000)] * 14
        for name, sound, said in (("a song", music, words), ("nothing", None, words), ("a song, and they pause", music, words[:6] + [QUIET] * 3 + words[:5])):
            ends = self.after_the_last_word(sound, *said)
            self.assertEqual(len(ends), 1 if name != "a song" else len(ends), name)
            self.assertLessEqual(ends[0], 11, name)

    def test_a_sentence_that_fades_out_stays_whole(self):
        said = [voice(int(6000 - 4400 * n / 39)) if n % 4 < 3 else QUIET for n in range(39)]
        self.assertEqual(self.after_the_last_word(None, *said), [mic.Pieces.FIRST])

    def test_a_sentence_that_starts_loud_and_goes_on_softer_is_one(self):
        # Real recordings: five requests in 26 minutes were ended after 1 s of softer words, four of them in the middle.
        for softer in (3.5, 5):
            said = [voice(6000)] * 9 + [voice(int(6000 / softer / (1, 1.3, 1.1)[n % 4])) if n % 4 < 3 else QUIET for n in range(27)]
            for name, before in (("a quiet room", [QUIET] * 30), ("a knock before it", [QUIET] * 20 + [voice(4000)] + [QUIET] * 9), ("voice mode was just opened", [QUIET] * 2)):
                ends = []
                pieces = mic.Pieces(lambda sound: None, lambda what: ends.append(at - len(before)) if what == "activityEnd" else None)
                for at, sound in enumerate([*before, *said, *[QUIET] * 20]):
                    pieces(sound)
                self.assertEqual(len(ends), 1, (name, softer))
                self.assertGreaterEqual(ends[0], len(said), (name, softer))

    def test_a_quiet_microphone_is_heard(self):
        for loudness in (150, 100):  # (60 and 40 on average): nothing under 60 counted
            marks = []
            pieces = mic.Pieces(lambda sound: None, marks.append)
            pieces.room = 4
            self.said(pieces, *[voice(loudness)] * 6)
            self.assertEqual(marks, ["activityStart", "activityEnd"], loudness)

    def test_too_quiet_to_use_is_noticed_and_a_hum_is_not(self):
        pieces = mic.Pieces(lambda sound: None, lambda what: None)
        for n in range(60):
            pieces(voice(45) if n % 6 < 3 else voice(6))
        self.assertTrue(pieces.too_quiet())
        pieces = mic.Pieces(lambda sound: None, lambda what: None)
        for _ in range(60):
            pieces(voice(45))
        self.assertFalse(pieces.too_quiet())

    def test_typing_right_after_a_request_does_not_keep_it_open(self):
        # It went out 6 s late: each key counted as more of the sentence.
        ends = []
        pieces = mic.Pieces(lambda sound: None, lambda what: ends.append(at) if what == "activityEnd" else None)
        import random
        dice = random.Random(3)
        key = mic.array.array("h", [int(dice.gauss(0, 3000)) for _ in range(1600)]).tobytes()  # loud, and no pitch in it
        for at, sound in enumerate([QUIET] * 8 + [voice(5000)] * 6 + [key, QUIET] * 20):
            pieces(sound)
        self.assertLessEqual(ends[0] - 13, pieces.BRIDGE + pieces.FIRST + 1)

    def test_a_bang_in_a_sentence_does_not_end_it(self):
        ends = []
        pieces = mic.Pieces(lambda sound: None, lambda what: ends.append(at) if what == "activityEnd" else None)
        for at, sound in enumerate([QUIET] * 8 + [voice(2000)] * 4 + [voice(32000)] + [voice(2000)] * 10 + [QUIET] * 8):
            pieces(sound)
        self.assertEqual(len(ends), 1)
        self.assertGreater(ends[0], 22)

    def test_another_microphone_starts_afresh(self):
        pieces = mic.Pieces(lambda sound: None, lambda what: None)
        self.said(pieces, *[voice(9000)] * 6)
        pieces.new_microphone()
        self.said(pieces, *[voice(1500)] * 6)
        self.assertFalse(pieces.faint())

    def test_somebody_soft_is_never_kept_waiting_for_long(self):
        marks = []
        pieces = mic.Pieces(lambda sound: None, marks.append, working=lambda: True)
        pieces.voice = 4500
        for sound in [QUIET] * 8 + [voice(1500)] * 6 + [QUIET] * (mic.Pieces.LATER - 5):
            pieces(sound)
        self.assertEqual(marks, ["activityStart", "activityEnd"])

    def beside_a_task(self, *said, wanted=None, after=8):
        """What Gemini gets, and what is listened to on the side, while a task is under way. wanted: the answer to that, given `after` pieces later."""
        marks, asked, sent = [], [], []
        pieces = mic.Pieces(sent.append, lambda what: marks.append((what, at)), working=lambda: True)
        pieces.voice, pieces.on_later = 4500, lambda number, sound: asked.append((number, at, len(sound) // 3200))
        for at, sound in enumerate([*[QUIET] * 8, *said]):
            pieces(sound)
            if asked and wanted is not None and at == asked[-1][1] + after:
                pieces.heard_later(asked[-1][0], wanted)
        return marks, asked, pieces

    def test_soft_talk_that_is_not_for_urpal_never_interrupts_a_task(self):
        # Real: seven sounds in 100 s from a video or somebody in the room, each 5 s old when Gemini got it: it dropped its step and had to be told to go on.
        soft = [voice(1300)] * 6 + [QUIET] * 60
        marks, asked, pieces = self.beside_a_task(*soft, wanted=False)
        self.assertEqual((marks, len(asked)), ([], 1))
        self.assertLessEqual(asked[0][1], 8 + 6 + pieces.REST)  # as soon as it ends
        self.assertGreaterEqual(asked[0][2], 6 + pieces.REST)  # and all of it
        marks, asked, pieces = self.beside_a_task(*soft * 3, wanted=False)
        self.assertEqual((marks, len(asked)), ([], 3))  # the next ones are listened to by themselves, in longer parts
        self.assertGreaterEqual(asked[1][2], pieces.CHATTER)
        # The user's own voice goes at once, also right after such a sound.
        marks, _, _ = self.beside_a_task(*[voice(1300)] * 6, *[QUIET] * 20, *[voice(4500)] * 6, *[QUIET] * 8, wanted=False)
        self.assertEqual([what for what, _ in marks], ["activityStart", "activityEnd"])
        self.assertLessEqual(marks[0][1], 8 + 26 + 3)

    def test_soft_words_that_are_for_urpal_go_to_gemini_sooner(self):
        marks, asked, pieces = self.beside_a_task(*[voice(1300)] * 6, *[QUIET] * 60, wanted=True)
        self.assertEqual([what for what, _ in marks], ["activityStart", "activityEnd"])
        self.assertLess(marks[0][1], 8 + pieces.LATER - 20)
        # Nobody else could listen, or too late: Gemini gets it as before.
        for wanted, after in ((None, 0), (False, 62)):
            marks, _, pieces = self.beside_a_task(*[voice(1300)] * 6, *[QUIET] * 80, wanted=wanted, after=after)
            self.assertEqual([what for what, _ in marks], ["activityStart", "activityEnd"])
            self.assertLessEqual(marks[0][1], 8 + pieces.LATER + pieces.ANSWER)

    def called(self, *said, wanted=False, mine=150, working=False, playing=False):
        """Soft speech that only counts with "Hey Pal" in it, outside a task too. ([what Gemini gets, and when], [when it was listened to], the sounds sent, the pieces)."""
        marks, asked, sent = [], [], []
        pieces = mic.Pieces(sent.append, lambda what: marks.append((what, at)), working=lambda: working)
        pieces.calls, pieces.voice, pieces.playing = True, 4500, lambda: playing
        pieces.mine.extend([mine] * 10)
        pieces.on_later = lambda number, sound: (asked.append(at), pieces.heard_later(number, wanted))
        for at, sound in enumerate([*[QUIET] * 8, *said]):
            pieces(sound)
        return marks, asked, sent, pieces

    def test_somebody_far_away_isnt_heard_between_tasks_either(self):
        # Real: a voice from the other end of the room and a video went to Gemini, as the second listener's limit was used up.
        marks, asked, _, pieces = self.called(*([voice(1300)] * 8 + [QUIET] * 12) * 4)
        self.assertEqual((marks, pieces.talking()), ([], False))
        self.assertGreater(len(asked), 1)

    def test_with_hey_pal_somebody_far_away_is_heard(self):
        marks, asked, _, pieces = self.called(*[voice(1300)] * 8, *[QUIET] * 12, wanted=True)
        self.assertEqual([what for what, _ in marks], ["activityStart", "activityEnd"])
        self.assertFalse(pieces.faint() or pieces.others(1))  # Gemini isn't told that it was a TV, and no card asks who it was

    def test_the_users_own_voice_waits_for_nothing(self):
        plain = self.beside_a_task(*[voice(4500)] * 6, *[QUIET] * 8)[0]
        self.assertEqual(self.called(*[voice(4500)] * 6, *[QUIET] * 8)[0], plain)

    def test_only_what_something_was_done_about_teaches_how_the_user_sounds(self):
        # Real: others in the room talked for a minute, and it took them for the user: half as loud as before, and higher.
        pieces = mic.Pieces(lambda sound: None, lambda what: None)
        pieces.calls = True

        def say(loud, done):
            pieces.count += 1
            pieces.story.append([pieces.count, loud, 0, None, False, [130] * 8, False])
            pieces.words_came()
            if done:
                pieces.learned()
        for loud in (1200, 1300, 1250):
            say(loud, True)
        before = pieces.voice
        for _ in range(10):
            say(600, False)
        self.assertEqual(pieces.voice, before)
        say(2400, True)  # one shout
        self.assertLess(pieces.voice, 1500)

    def test_what_a_video_said_before_the_user_spoke_up_is_cut_off(self):
        far, own, high = voice(1200, 260), voice(4500, 150), mic.tone(voice(1200, 260))[1]
        marks, _, sent, _ = self.called(*[far] * 8, *[QUIET] * 3, *[own] * 6, *[QUIET] * 8, mine=150)
        self.assertEqual((sent.count(far) <= 3, sent.count(own), len(marks)), (True, 6, 2))  # 0.6 s before they begin always stay
        # As high as the user: their own sentence, begun softly.
        _, _, sent, _ = self.called(*[far] * 8, *[QUIET] * 3, *[voice(6000, 260)] * 6, *[QUIET] * 8, mine=high)
        self.assertEqual(sent.count(far), 8)

    def test_with_nobody_to_listen_soft_words_wait_no_longer(self):
        # The limit used up, no internet, or a ninth sound in a minute: they still waited for an answer that couldn't come, 7 s instead of 5.
        marks, pieces = [], mic.Pieces(lambda sound: None, lambda what: marks.append((what, at)), working=lambda: True)
        pieces.voice, pieces.on_later = 4500, lambda number, sound: pieces.nobody_listens(number)
        for at, sound in enumerate([*[QUIET] * 8, *[voice(1300)] * 6, *[QUIET] * 80]):
            pieces(sound)
        self.assertEqual([what for what, _ in marks], ["activityStart", "activityEnd"])
        self.assertLessEqual(marks[0][1], 8 + pieces.LATER + 1)

    def test_an_answer_that_comes_late_is_not_for_the_next_sound(self):
        # The user's own loud words took the soft ones along. "For urPal" came after that, and the next talk in the room interrupted the task.
        for late in (True, None):
            marks, asked, pieces = self.beside_a_task(*[voice(1300)] * 6, *[QUIET] * 8, *[voice(4500)] * 6, *[QUIET] * 8)
            self.assertEqual(([what for what, _ in marks], len(asked)), (["activityStart", "activityEnd"], 1))
            if late:
                pieces.heard_later(asked[0][0], True)
            for sound in [voice(1300)] * 6 + [QUIET] * 3:
                pieces(sound)
            self.assertEqual(len(marks), 2, late)

    def test_a_sentence_ends_with_a_tv_on(self):
        ends, pieces = [], None
        pieces = mic.Pieces(lambda sound: None, lambda what: ends.append(at) if what == "activityEnd" else None)
        for at, sound in enumerate([QUIET] * 8 + [voice(6000)] * 6 + [voice(400, 200)] * 12):
            pieces(sound)
        self.assertLessEqual(ends[0] - 13, pieces.FIRST)  # the TV went on, and the sentence only ended after 10 s

    def test_a_sound_without_words_holds_a_step_for_a_moment_only(self):
        pieces, _ = self.pieces([QUIET] * 8 + [voice(5000)] * 4 + [QUIET] * 6)
        self.assertTrue(pieces.unheard())
        pieces.ended -= pieces.UNHEARD
        self.assertFalse(pieces.unheard())
        self.assertLessEqual(pieces.UNHEARD, 1.5)

    def test_the_next_request_begins_quickly_also_with_noise_between(self):
        ends = []
        pieces = mic.Pieces(lambda sound: None, lambda what: ends.append(at) if what == "activityEnd" else None)
        sounds = [QUIET] * 8 + [voice(5000)] * 5 + [QUIET] * 6 + [noise(500, n) for n in range(3)] + [QUIET] * 4 + [voice(5000)] * 5 + [QUIET] * 6
        for at, sound in enumerate(sounds):
            pieces(sound)
            pieces.answered()
        self.assertEqual(ends[1] - (len(sounds) - 7), pieces.FIRST)  # as soon after its last word as the first one


class ANoisyRoom(unittest.TestCase):
    """The user's own room: noise of 180 to 400 all the time, a voice between 450 and 1,200 in it. 16 of 43 pieces were cut while they were still
    talking, whole sentences never reached Gemini, and the first request ended 4 s after its last word."""
    def room(self, count, seed=0):
        return [noise((190, 260, 400, 230, 310, 210, 380)[n % 7], seed + n) for n in range(count)]

    def hear(self, *sounds, start=()):
        marks, sent = [], []
        pieces = mic.Pieces(sent.append, lambda what: marks.append((at, what == "activityStart")))
        for at, sound in enumerate([*start, *sum(map(list, sounds), [])]):
            pieces(sound)
            pieces.answered()
        return [at for at, began in marks if began], [at for at, began in marks if not began], sent

    def test_the_first_request_ends_soon_after_its_last_word(self):
        begins, ends, _ = self.hear(self.room(18), [voice(3000)] * 8, self.room(30, 50), start=[QUIET] * 4)
        self.assertTrue(ends)
        self.assertLessEqual(ends[0] - 29, 8)  # its last word is piece 29; it was 38 more

    def test_softer_words_dont_end_a_sentence(self):
        soft = [voice(1450 + n) for n in range(6)]  # twice the room, not three times
        begins, ends, sent = self.hear(self.room(90), [voice(3000)] * 4, soft, [voice(2800)] * 3, self.room(20, 50))
        self.assertEqual((len(begins), len(ends)), (1, 1))
        self.assertTrue(all(sound in sent for sound in soft))

    def test_a_sentence_said_softly_is_heard(self):
        soft = [voice(1450 + n) for n in range(8)]
        begins, ends, sent = self.hear(self.room(90), soft, self.room(20, 50))
        self.assertEqual(len(begins), 1)
        self.assertTrue(all(sound in sent for sound in soft))

    def test_a_noise_that_loud_is_not(self):
        begins, _, _ = self.hear(self.room(90), [noise(560, n) for n in range(8)], self.room(20, 50))
        self.assertEqual(begins, [])

    def test_a_word_held_long_and_equally_loud_is_not_the_room(self):
        begins, ends, _ = self.hear([QUIET] * 8, [voice(5000)] * 40, [QUIET] * 8)
        self.assertEqual((len(begins), len(ends)), (1, 1))
        self.assertGreaterEqual(ends[0], 47)

    def test_somebody_who_speaks_as_the_microphone_opens_is_heard(self):
        words = [voice(3000 + n) for n in range(6)]
        begins, ends, sent = self.hear(words, self.room(20))
        self.assertEqual(len(begins), 1)
        self.assertTrue(all(sound in sent for sound in words))


class WhenTheSessionEnds(unittest.TestCase):
    def test_what_was_being_said_goes_whole_to_the_next_session(self):
        # The thread that sends the sound ended with the session: after that voice mode "listened" and heard nothing.
        words, sent, marks = [voice(5000 + n) for n in range(8)], [], []

        def gone(sound):
            if sound == words[4]:
                raise ConnectionResetError("closed")
        pieces = mic.Pieces(gone, lambda what: None)
        feed = mic.Feed()
        feed.send_to(pieces)
        for sound in [QUIET] * 8 + words[:6]:
            feed(sound)
        until = time.time() + 2
        while len(pieces.missed) < 1 and time.time() < until:
            time.sleep(0.01)
        pieces.rest()
        pieces.resume(sent.append, marks.append)
        for sound in words[6:] + [QUIET] * 6:
            feed(sound)
        while marks.count("activityEnd") < 1 and time.time() < until:
            time.sleep(0.01)
        feed.over = True
        self.assertEqual([sound for sound in sent if sound in words], words)
        self.assertEqual(marks, ["activityStart", "activityEnd"])

    def test_a_word_that_begins_as_the_session_changes_is_whole(self):
        old, new, marks, words = [], [], [], [voice(5000 + n) for n in range(6)]
        pieces = mic.Pieces(old.append, lambda what: None)
        for sound in [QUIET] * 8 + words[:1]:  # one loud piece: not speech yet
            pieces(sound)
        pieces.move()
        pieces(words[1])
        pieces.resume(new.append, marks.append)
        for sound in words[2:] + [QUIET] * 6:
            pieces(sound)
        self.assertEqual((old, marks), ([], ["activityStart", "activityEnd"]))
        self.assertEqual([sound for sound in new if sound in words], words)

    def test_nothing_from_before_the_agents_is_said_again(self):
        sent = []
        pieces = mic.Pieces(lambda sound: None, lambda what: None)
        for sound in [QUIET] * 8 + [voice(5000)] * 5 + [QUIET] * 6:
            pieces(sound)
        pieces.rest()
        pieces.resume(sent.append, lambda what: None)
        pieces(QUIET)
        self.assertEqual(sent, [])


class Spoken(fast.FastSetup):
    CLOSED = {"_closed": "1000 session over"}

    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode, "REOPENS", 0))
        self.start(patch.object(mic.Pieces, "UNHEARD", 0.05))
        self.start(patch.object(agent, "full_screen_app", return_value=False))

    def run_voice(self, *scripts, acted=None, stop_after=None):
        """Voice mode with one pretend session after another. (the sessions, what was said to the user, the steps done)."""
        lives, events, steps = [fast.FakeLive(script) if isinstance(script, list) else script for script in scripts], [], []
        waiting = list(lives)

        def connect(*a, **k):
            live = waiting.pop(0) if waiting else OSError("offline")
            if isinstance(live, Exception):
                raise live
            return live

        def act(task, name, args):
            steps.append((name, args))
            return acted(name, args) if acted else {"ok": True}
        checks = [0]

        def check():
            checks[0] += 1
            if stop_after and checks[0] > stop_after:
                raise agent.Stopped()
        with patch.object(live_mode, "Live", side_effect=connect), patch.object(mic, "Mic", side_effect=lambda on_sound: fast.FakeMic(on_sound)), \
             patch.object(agent, "remember"), patch.object(live_mode.Task, "act", act), patch.object(agent, "check_stop", side_effect=check):
            live_mode.run(live_mode.VOICE_PROMPT, lambda kind, **k: events.append((kind, k)), voice=True)
        return lives, events, steps

    def said(self, events):
        return [k["text"] for kind, k in events if kind == "said"]


class TurnsItselfOff(Spoken):
    """Real: "Okay, can you turn off?" was answered with "I have turned off.", and it went on listening."""
    def test_told_to_turn_off_it_does(self):
        later = [fast.said("open YouTube"), fast.call("open_url", url="https://www.youtube.com")]
        lives, events, steps = self.run_voice([fast.said("can you turn off?"), None, fast.call("stop_listening")] + later)
        self.assertEqual(steps, [])  # nothing that came after it was heard
        self.assertTrue(lives[0].closed)
        self.assertFalse(agent.VOICE_ON.is_set())
        self.assertEqual(events[-1], ("done", {"label": "Voice off", "completed": True}))
        self.assertEqual(self.said(events), [])

    def test_what_else_they_asked_for_comes_first(self):
        both = {"toolCall": {"functionCalls": [{"id": "1", "name": "open_url", "args": {"url": "https://www.youtube.com"}}, {"id": "2", "name": "stop_listening", "args": {}}]}}
        lives, events, steps = self.run_voice([fast.said("open YouTube and turn off"), None, both, None, fast.call("open_url", url="https://www.youtube.com"), None, fast.call("stop_listening")])
        self.assertEqual([name for name, _ in steps], ["open_url"])
        self.assertEqual([one["response"]["held"] for one in lives[0].answers[0]], [live_mode.REST_FIRST] * 2)
        self.assertEqual(events[-1][1]["label"], "Voice off")

    def test_half_a_sentence_doesnt_turn_it_off(self):
        # "Turn off ... the Wi-Fi"
        lines = []
        with patch.object(mic.Pieces, "talking", side_effect=lambda *a: len(lines) < 1), \
             patch.object(live_mode, "heard_in", side_effect=lambda m, real=live_mode.heard_in: lines.append(m) or real(m) if "Wi-Fi" in str(m) else real(m)):
            lives, events, steps = self.run_voice([fast.said("turn off"), None, fast.call("stop_listening"), fast.said(" the Wi-Fi"), None, fast.call("open_app", name="Settings"), {"_closed": "1000 over"}])
        self.assertIn(live_mode.GOES_ON, [one["response"].get("held") for answer in lives[0].answers for one in answer])
        self.assertEqual([name for name, _ in steps], ["open_app"])

    def test_a_video_that_goes_on_doesnt_keep_it_on(self):
        with patch.object(mic.Pieces, "talking", return_value=True), patch.object(live_mode, "SECOND_WORDS", .2):
            lives, events, steps = self.run_voice([fast.said("turn off"), None, fast.call("stop_listening"), None, None, None, None, None, None, None, None, fast.call("open_app", name="Settings")])
        self.assertEqual((steps, events[-1][1]["label"]), ([], "Voice off"))

    def test_nothing_is_left_over_from_it(self):
        with patch.object(live_mode.Task, "cut_off", autospec=True) as over:
            self.run_voice([fast.said("please close yourself"), None, fast.call("stop_listening")])
        self.assertTrue(over.call_args[0][0].idle)


class StepsAndSounds(Spoken):
    def test_soft_words_during_a_task_are_listened_to_by_somebody_else_first(self):
        import agents
        told, busy_with, answers = [], [], iter([("the weather today", "no"), ("stop that", "yes"), ConnectionError("busy")])

        def closer(*_, doing=""):
            busy_with.append(doing)
            got = next(answers)
            if isinstance(got, Exception):
                raise got
            return got

        def act(name, args):
            pieces = made[0]
            for number in (1, 2, 3):
                pieces.on_later(number, b"sound")
                time.sleep(0.05)
            return {"ok": True}
        made, build = [], mic.Pieces

        def pieces(*a, **k):
            made.append(build(*a, **k))
            made[-1].heard_later = lambda number, wanted: told.append((number, wanted))
            made[-1].nobody_listens = lambda number: told.append((number, "nobody"))
            return made[-1]
        with patch.object(agents, "listen_closer", side_effect=closer), patch.object(mic, "Pieces", side_effect=pieces), patch.object(live_mode, "open_names", return_value=[]):
            self.run_voice([said("press the first"), call("press", keys="1"), call("done", reply="Pressed."), self.CLOSED], acted=act)
        self.assertEqual(told, [(1, False), (2, True), (3, "nobody")])  # nobody could listen to the third: Gemini gets it as before
        self.assertEqual(set(busy_with), {"press the first"})  # "the second one" is a remark to somebody who doesn't know that

    def test_a_step_waits_for_a_sound_and_is_then_done(self):
        # A cough: "the user is still talking" went back to Gemini, which then waited for words that never came.
        busy = iter([True] * 6)
        with patch.object(mic.Pieces, "talking", side_effect=lambda: next(busy, False)):
            (live,), events, steps = self.run_voice([said("press the first"), call("press", keys="1")] + [None] * 8 + [call("done", reply="Pressed."), self.CLOSED])
        self.assertEqual(steps, [("press", {"keys": "1"})])
        self.assertNotIn("held", str(live.answers[0]))
        self.assertIn("Pressed.", self.said(events))

    def test_a_step_goes_back_when_the_user_said_more(self):
        busy = iter([True] * 4)
        with patch.object(mic.Pieces, "talking", side_effect=lambda: next(busy, False)):
            (live,), events, steps = self.run_voice([said("press the first"), call("press", keys="1"), said(" no, the second"), call("press", keys="2"),
                                                     call("done", reply="Pressed 2."), self.CLOSED])
        self.assertEqual(steps, [("press", {"keys": "2"})])
        self.assertIn("still talking", live.answers[0][0]["response"]["held"])

    def test_the_same_step_again_is_done_with_a_tv_always_talking(self):
        with patch.object(mic.Pieces, "talking", return_value=True), patch.object(live_mode, "MORE_WORDS", 0.05):
            (live,), events, steps = self.run_voice([said("press the first"), call("press", keys="1"), said(" and now the weather"), call("press", keys="1"),
                                                     self.CLOSED])
        self.assertEqual(steps, [("press", {"keys": "1"})])  # once held, then done; it was held for ever

    def test_an_answer_comes_with_a_tv_always_talking(self):
        # Real Gemini with a TV on: "the second video is playing" was held three times, each time in other words, and never shown.
        with patch.object(mic.Pieces, "talking", return_value=True), patch.object(live_mode, "MORE_WORDS", 0.05):
            (live,), events, steps = self.run_voice([said("press the first"), call("press", keys="1"), call("press", keys="1"), call("done", reply="It's pressed."),
                                                     said(" and now the weather"), call("done", reply="I pressed the first one."), self.CLOSED])
        self.assertEqual(len(steps), 1)
        self.assertIn("I pressed the first one.", self.said(events))

    def test_a_step_gemini_took_back_is_not_done(self):
        with patch.object(mic.Pieces, "talking", return_value=True):
            (live,), events, steps = self.run_voice([said("press the first"), call("press", keys="1"), {"toolCallCancellation": {"ids": ["press1"]}}, self.CLOSED])
        self.assertEqual(steps, [])

    def test_a_step_done_already_is_not_done_twice_when_gemini_took_it_back(self):
        # Pause, a cough right then, and Gemini asked for Pause again: the video went on.
        again = {"toolCall": {"functionCalls": [{"id": "click2", "name": "click", "args": {"name": "Pause"}}]}}
        with patch.object(live_mode, "REPEAT_GAP", 0):
            (live,), events, steps = self.run_voice([said("pause it"), call("click", name="Pause"), {"toolCallCancellation": {"ids": ["click1"]}}, again,
                                                     call("done", reply="Paused."), self.CLOSED])
            self.assertEqual(len(steps), 1)
            self.assertIn("exactly the action just done", live.answers[1][0]["response"]["held"])
            (live,), events, steps = self.run_voice([said("next"), call("click", name="Next"), said("next"), dict(again), self.CLOSED])
        self.assertEqual(len(steps), 2)

    def test_a_step_done_and_taken_back_isnt_undone_when_they_say_it_again(self):
        # Real: "pause the video", done and taken back because they spoke on, "pause the video" once more, and the second key press started the video again.
        def step(ident, keys):
            return {"toolCall": {"functionCalls": [{"id": ident, "name": "press_keys", "args": {"keys": keys}}]}}
        script = [said("pause the video"), step("one", "space"), {"toolCallCancellation": {"ids": ["one"]}}, said("pause the video"), step("two", "k")]
        (live,), events, steps = self.run_voice([*script, call("done", reply="It's paused."), self.CLOSED])
        self.assertEqual(len(steps), 1)
        self.assertIn("press_keys", live.answers[1][0]["response"]["held"])
        self.assertIn("WAS done", live.answers[1][0]["response"]["held"])
        (live,), events, steps = self.run_voice([*script, step("three", "k"), call("done", reply="It plays."), self.CLOSED])
        self.assertEqual(len(steps), 2)  # held once only: they may want it
        (live,), events, steps = self.run_voice([*script[:4], call("click", name="Next"), step("two", "k"), call("done", reply="Done."), self.CLOSED])
        self.assertEqual(len(steps), 3)  # another step showed it how things are

    def test_an_answer_to_nothing_is_not_shown(self):
        # A noise was taken for a request, and "Nothing further was requested" came up in the bubble.
        with patch.object(live_mode, "LATE_WORDS", 0):
            (live,), events, steps = self.run_voice([call("done", reply="Nothing further was requested."), said("open settings"), call("press", keys="win+i"),
                                                     call("done", reply="Settings is open."), call("done", reply="Settings is open."), self.CLOSED])
        self.assertEqual(self.said(events)[:-1], ["Settings is open."])  # and not a second time when a nudge crossed it

    def test_a_cough_after_the_request_doesnt_stop_the_two_agents(self):
        import agents
        parts = [{"task": "price on Amazon", "open": "https://www.amazon.in"}, {"task": "price on Flipkart", "open": "https://www.flipkart.com"}]
        for more, split in ((None, 1), (said(" and on Croma"), 0)):
            busy, crew = iter([True] * 5), SimpleNamespace(run=lambda: ("Amazon is cheaper.", ""), later=[], said=[], stopped=threading.Event(), cooled=False)
            with patch.object(mic.Pieces, "talking", side_effect=lambda: next(busy, False)), patch.object(mic.Pieces, "OVER", 0.01), \
                 patch.object(live_mode, "agents_wanted", return_value=True), patch.object(live_mode, "agents_offer", return_value="auto"), \
                 patch.object(agents, "parts_of", return_value=parts), patch.object(agents, "Crew", return_value=crew) as made:
                lives, events, steps = self.run_voice([said("which is cheaper on Amazon and Flipkart"), call("split", parts=parts)] + ([more] if more else [None] * 8) + [self.CLOSED],
                                                      [self.CLOSED])
            self.assertEqual(made.call_count, split, more)
        self.assertIn("still talking", str(lives[0].answers[0]))

    ALOUD = staticmethod(lambda words, **end: {"serverContent": {"outputTranscription": {"text": words}, **end}})

    def test_a_promise_out_loud_is_not_the_end(self):
        # "Sure, opening YouTube" came up as the answer and nothing was opened.
        (live,), events, steps = self.run_voice([said("open youtube"), self.ALOUD("Sure, opening YouTube for you.", generationComplete=True), call("open_app", name="YouTube"),
                                                 call("done", reply="YouTube is open."), self.CLOSED])
        self.assertEqual((self.said(events)[0], len(steps)), ("YouTube is open.", 1))
        self.assertIn("said that out loud", " ".join(live.texts))

    def test_an_answer_out_loud_doesnt_wait_until_it_would_have_been_spoken(self):
        # The end of its turn came 3 to 9 s later; its words are all there with generationComplete.
        (live,), events, steps = self.run_voice([said("what is the capital of france"), self.ALOUD("It's Paris.", generationComplete=True),
                                                 self.ALOUD("The capital of France is Paris.", generationComplete=True), self.CLOSED])
        self.assertEqual(self.said(events)[0], "The capital of France is Paris.")

    def test_three_dots_are_not_an_answer(self):
        # What Gemini "said" about a TV's words: it stood in the bubble as the answer.
        with patch.object(mic.Pieces, "faint", return_value=True):
            (live,), events, steps = self.run_voice([said("tomorrow will be sunny"), self.ALOUD("...", generationComplete=True), said("open settings"),
                                                     call("press", keys="win+i"), call("done", reply="Settings is open."), self.CLOSED])
        self.assertFalse([t for t in live.texts if "finished" in t])
        self.assertEqual(self.said(events)[0], "Settings is open.")
        self.assertEqual([k["text"] for kind, k in events if kind == "heard"][-1], "open settings")  # a request of its own

    def test_what_is_done_for_a_soft_voice_takes_the_last_answer_away(self):
        # Their words may be a TV's, so the answer and its drawing stay up; once something is done for them, both would be in the way.
        heard = lambda events: [bool(k.get("faint")) for kind, k in events if kind == "heard"]
        with patch.object(mic.Pieces, "faint", return_value=True):
            (live,), events, steps = self.run_voice([said("open settings"), call("press", keys="win+i"), call("press", keys="tab"),
                                                     call("done", reply="Settings is open."), self.CLOSED])
            self.assertEqual((heard(events), len(steps)), ([True, False], 2))  # told once, not at every step
            again = [k for kind, k in events if kind == "heard"]
            self.assertEqual((again[0]["text"], again[0]["caption"], again[0]["turn"]), (again[1]["text"], again[1]["caption"], again[1]["turn"]))
            (live,), events, steps = self.run_voice([said("tomorrow will be sunny"), self.ALOUD("...", generationComplete=True), self.CLOSED])
            self.assertEqual(heard(events), [True])  # nothing done for it: they stay
        (live,), events, steps = self.run_voice([said("open settings"), call("press", keys="win+i"), call("done", reply="Settings is open."), self.CLOSED])
        self.assertEqual(heard(events), [False])  # a voice as loud as ever: nothing is said twice

    def test_the_opposite_with_the_same_key_is_a_new_step(self):
        # Real: "exit full screen" was f again, held as sent twice, and "I've exited full screen mode for you" came up with nothing done.
        (live,), events, steps = self.run_voice([said("full screen"), call("press", keys="f"), call("done", reply="It's full screen."), said("exit full screen"),
                                                 call("press", keys="f"), call("done", reply="Full screen is off."), self.CLOSED])
        self.assertEqual((len(steps), self.said(events)[:2]), (2, ["It's full screen.", "Full screen is off."]))

    def test_the_same_step_sent_twice_in_one_task_is_still_held(self):
        (live,), events, steps = self.run_voice([said("full screen"), call("press", keys="f"), call("press", keys="f"), call("done", reply="It's full screen."), self.CLOSED])
        self.assertEqual(len(steps), 1)

    def test_an_old_answer_doesnt_come_back(self):
        # Real: "All right." was answered with "I've clicked on the CORE video for you", the answer to the request before it.
        script = [said("click the video"), call("press", keys="1"), call("done", reply="I've clicked the video."), said("All right."), call("done", reply="I've clicked the video.")]
        (live,), events, steps = self.run_voice([*script, call("done", reply="Great!"), self.CLOSED])
        self.assertEqual(self.said(events)[:2], ["I've clicked the video.", "Great!"])
        (live,), events, steps = self.run_voice([*script, call("done", reply="I've clicked the video."), self.CLOSED])  # it means it: "did you click it?"
        self.assertEqual(self.said(events)[:2], ["I've clicked the video."] * 2)
        (live,), events, steps = self.run_voice([said("what's 2 and 2"), call("done", reply="It's four."), said("what's 2 and 2"), call("done", reply="It's four."), self.CLOSED])
        self.assertEqual((self.said(events)[:2], str(live.answers).count("Not shown")), (["It's four."] * 2, 0))  # a question asked twice has the same answer

    def test_half_a_sentence_is_asked_about_and_the_rest_belongs_to_it(self):
        # Real: "Can you open", twice. Gemini said "..." to it, and the user saw nothing at all.
        dots = self.ALOUD("...", generationComplete=True)
        with patch.object(live_mode, "HALF_WAIT", 0.02), patch.object(mic.Pieces, "HOLD", 0.02), patch.object(mic.Pieces, "UNHEARD", 0.02):
            (live,), events, steps = self.run_voice([said("can you open"), dots] + [None] * 20 + [call("done", reply="Open what?"), self.CLOSED])
            self.assertEqual((live.texts.count(live_mode.HALF_NOTE), self.said(events)[0]), (1, "Open what?"))
            (live,), events, steps = self.run_voice([said("can you open"), dots] + [None] * 20 + [dots] + [None] * 20 + [said("open settings"), call("press", keys="win+i"),
                                                     call("done", reply="Settings is open."), self.CLOSED])  # no request after all: asked about once, and then it's over
            self.assertEqual((live.texts.count(live_mode.HALF_NOTE), [k["text"] for kind, k in events if kind == "heard"][-1]), (1, "open settings"))
        (live,), events, steps = self.run_voice([said("can you open"), dots, said(" the settings"), call("press", keys="win+i"), call("done", reply="Settings is open."), self.CLOSED])
        self.assertEqual((live.texts.count(live_mode.HALF_NOTE), [k["text"] for kind, k in events if kind == "heard"][-1]), (0, "can you open the settings"))

    def test_nothing_is_waited_for_before_anything_was_begun(self):
        # Real: 5 s of waiting before "click on the video", on a page that was there; and with real Gemini 11 waits "for user input" after "can you open".
        (live,), events, steps = self.run_voice([said("click the video"), call("wait"), call("press", keys="1"), call("wait"), call("done", reply="Clicked."), self.CLOSED])
        self.assertEqual([name for name, _ in steps], ["press", "wait"])
        self.assertIn("nothing to wait for", str(live.answers[0]))
        (live,), events, steps = self.run_voice([said("wait for the download"), call("wait"), call("wait"), call("done", reply="It's there."), self.CLOSED])
        self.assertEqual([name for name, _ in steps], ["wait"])  # asked for: once more, and it waits

    def test_a_question_back_is_shown_without_a_search(self):
        # Real Gemini: "Could you please specify what you would like me to open?", missing true, and 8 s went on looking for a site that says it.
        ask = call("done", reply="Open what?", missing=True)
        with patch.object(live_mode.Task, "find_out", return_value=None) as looked:
            (live,), events, steps = self.run_voice([said("can you open"), ask, ask, self.CLOSED])
            self.assertEqual((self.said(events)[0], looked.call_count, len(live.answers)), ("Open what?", 0, 2))
            (live,), events, steps = self.run_voice([said("can you open"), call("wait"), ask, self.CLOSED])
            self.assertEqual((self.said(events)[0], looked.call_count, len(live.answers)), ("Open what?", 0, 2))
            self.run_voice([said("how many downloads"), call("press", keys="1"), ask, ask, self.CLOSED])
            self.assertTrue(looked.call_count)  # it has looked somewhere: the search step is there as before

    TWO = {"parts": [{"open": "web.whatsapp.com", "task": "Open the chat with Dad", "only_waits": False, "steps": 2},
                     {"open": "discord.com/app", "task": "Open the chat with Max", "only_waits": False, "steps": 2}], "after_in": "", "after": "", "notes": False}

    def test_i_cant_is_not_an_answer_before_anything_was_tried(self):
        # Real: "Can you get two agents, one for WhatsApp and one for Discord?" got "I cannot set up specific agents ... Is there anything else?", twice.
        cant = call("done", reply="I cannot set up specific agents. Is there anything else I can help you with?", missing=True)
        with patch.object(live_mode.Task, "find_out", return_value=None), patch.object(live_mode, "agents_offer", return_value="auto"):
            (live,), events, steps = self.run_voice([said("get two agents"), cant, call("press", keys="1"), call("done", reply="Both work."), self.CLOSED])
            self.assertIn("call split now", live.answers[0][0]["response"]["error"])
            self.assertEqual((len(steps), self.said(events)[0]), (1, "Both work."))
            (live,), events, steps = self.run_voice([said("fly to the moon"), cant, call("done", reply="I can't do that.", missing=True), self.CLOSED])
            self.assertEqual((self.said(events)[0][:16], len(live.answers)), ("I can't do that.", 2))  # sent back once, never round and round
        for reply, only in (("Open what?", True), ("What should I type in Claude?", True), ("¿Qué abro?", True), ("何を開きますか？", True), ("I can't. Anything else?", False),
                            ("できません。他にありますか？", False), ("I can't do that.", False)):
            self.assertEqual(bool(live_mode.ONLY_ASKS.fullmatch(reply)), only, reply)

    def test_an_answer_with_nothing_tried_is_no_rule_for_the_next_session(self):
        # Real: a fresh session read "I cannot set up specific agents for WhatsApp and Discord" among the answers, and said it again word for word.
        self.start(patch.object(agent, "HISTORY", []))
        self.start(patch.object(agent, "UNTRIED", []))
        agent.remember("open youtube", "YouTube is open.")
        self.assertNotIn("nothing tried", live_mode.recent_context())
        agent.remember("get two agents", "I can't set up agents.", tried=False)
        told = live_mode.recent_context()
        self.assertIn("get two agents / You answered: (nothing was tried)", told)
        self.assertNotIn("I can't set up agents", told)
        agent.remember("type in Claude", "What should I type?", tried=False)
        self.assertIn("You answered: What should I type?", live_mode.recent_context())  # their next words answer it
        self.assertIn("asked again, do it", told)
        self.assertIn("You answered: YouTube is open.", told)

    def test_what_was_asked_is_told_again_in_a_long_request(self):
        # Voice mode drops the oldest steps of a long session, and the request may be the oldest of all.
        presses = [call("press", keys=str(n)) for n in range(live_mode.REMIND + 1)]
        (live,), events, steps = self.run_voice([said("press them all"), *presses, call("done", reply="Pressed."), self.CLOSED])
        told = [n for n, answer in enumerate(live.answers, 1) if "press them all" in str(answer[0]["response"].get("asked_for"))]
        self.assertEqual(told, [live_mode.REMIND])

    def test_urpals_own_notes_and_silence_written_out_are_not_answers(self):
        # Real, in the bubble as the answer to "can you install it on my PC and look for" and to a noise.
        for aloud in (live_mode.STILL_TALKING, "The user is still talking. Call nothing more and say nothing", "... (Waiting for user input) ...", "[silence]", "*waits*", "<no speech detected>"):
            self.assertTrue(live_mode.says_nothing(aloud), aloud)
        for answer in ("Okay.", "Hello! How can I help?", "It's 4 (four).", "The user is Sam.", "7", "नमस्ते"):
            self.assertFalse(live_mode.says_nothing(answer), answer)
        (live,), events, steps = self.run_voice([said("press the first and"), call("press", keys="1"), self.ALOUD(live_mode.STILL_TALKING, generationComplete=True),
                                                 call("press", keys="2"), call("done", reply="Both are pressed."), self.CLOSED])
        self.assertEqual((self.said(events)[0], len(steps)), ("Both are pressed.", 2))

    def test_nothing_is_done_when_nothing_was_said(self):
        # Real Gemini: a knock on the desk, and it opened apps, typed an address and wanted to close Chrome's windows, 16 steps without a word heard.
        with patch.object(live_mode, "LATE_WORDS", 0):
            (live,), events, steps = self.run_voice([call("open_app", name="File Explorer"), call("close_windows", name="Google Chrome", what="app"), said("open settings"),
                                                     call("press", keys="win+i"), call("done", reply="Settings is open."), call("press", keys="win+d"), self.CLOSED])
        self.assertEqual(steps, [("press", {"keys": "win+i"})])
        self.assertIn("said nothing", str(live.answers[0]))
        self.assertEqual(self.said(events)[:-1], ["Settings is open."])

    def test_words_that_come_after_their_step_still_count(self):
        (live,), events, steps = self.run_voice([call("press", keys="win+i"), None, said("open settings"), call("press", keys="win+i"), call("done", reply="Settings is open."),
                                                 self.CLOSED])
        self.assertIn("call it again", str(live.answers[0]))
        self.assertEqual((steps, self.said(events)[0]), ([("press", {"keys": "win+i"})], "Settings is open."))
        self.assertEqual([k["text"] for kind, k in events if kind == "heard"], ["open settings"])

    def test_somebody_who_wasnt_understood_is_asked_to_say_it_again(self):
        with patch.object(live_mode, "LATE_WORDS", 0.05), patch.object(live_mode, "SURELY_SPOKEN", 0), patch.object(mic.Pieces, "count", 1, create=True), \
             patch.object(mic.Pieces, "talking", return_value=False), patch.object(mic.Pieces, "unheard", return_value=False):
            made = mic.Pieces.__init__
            with patch.object(mic.Pieces, "__init__", lambda pieces, *a, **k: (made(pieces, *a, **k), setattr(pieces, "count", 1))[0]):
                (live,), events, steps = self.run_voice([call("type_text", text="A"), call("type_text", text="B"), self.CLOSED])
        self.assertEqual((steps, [w for w in self.said(events) if "say it again" in w]), ([], ["I didn't catch that. Please say it again."]))  # once

    def clearly(self, *script, clear=True):
        """run_voice() with one piece of speech in it, spoken clearly, that Gemini Live wrote no words down for."""
        with patch.object(live_mode, "LATE_WORDS", 0.05), patch.object(live_mode, "WORDS_SOON", 0.05), \
             patch.object(mic.Pieces, "talking", return_value=False), patch.object(mic.Pieces, "unheard", return_value=False), \
             patch.object(mic.Pieces, "clearly", return_value=clear):
            (live,), events, steps = self.run_voice([*script, None, None, None, self.CLOSED])
        return live, events, [(name, *args.values()) for name, args in steps]

    def test_what_was_clearly_said_is_done_without_its_words(self):
        # Real, 2026-12-23, with a video on: "can you pause, can you pause", Gemini clicked Pause twice, and both were thrown away: no words had come.
        live, events, steps = self.clearly(call("click", name="Pause"), None, None, None, call("done", reply="Paused."))
        self.assertEqual((steps, self.said(events)[0]), ([("click", "Pause")], "Paused."))
        # A knock, a TV, or a step that can't be taken back: as before.
        self.assertEqual(self.clearly(call("click", name="Pause"), None, None, None, clear=False)[2], [])
        for step in (call("type_text", text="hello"), call("close_windows", name="Chrome", what="app")):
            self.assertEqual(self.clearly(step, None, None, None)[2], [])
        # Once it's under way too: what it types or closes needs the words.
        live, events, steps = self.clearly(call("click", name="Box"), None, None, None, call("type_text", text="hello"), call("done", reply="Please say it again."))
        self.assertEqual((steps, self.said(events)[0]), ([("click", "Box")], "Please say it again."))
        self.assertIn("nobody wrote them down", str(live.answers))

    def test_words_that_come_after_what_was_done_by_the_sound(self):
        second = {**said("can you pause"), "second": True, "piece": 1}
        for late in ([second], [said("can you"), said(" pause")], [said("can you"), said(" pause"), second]):
            live, events, steps = self.clearly(call("click", name="Pause"), None, None, None, *late, call("done", reply="Paused."))
            self.assertEqual((steps, self.said(events)[0]), ([("click", "Pause")], "Paused."), late)
            self.assertEqual([k["text"] for kind, k in events if kind == "heard"][-1], "can you pause", late)
            self.assertNotIn("still talking", str(live.answers), late)
        # Too late even for that: no second request. Words of a later piece are one.
        live, events, steps = self.clearly(call("click", name="Pause"), None, None, None, call("done", reply="Paused."), second, None)
        self.assertEqual((steps, len([1 for kind, k in events if kind == "heard"])), ([("click", "Pause")], 1))
        live, events, steps = self.clearly(call("click", name="Pause"), None, None, None, call("done", reply="Paused."), {**second, "piece": 2}, None)
        self.assertEqual([k["text"] for kind, k in events if kind == "heard"][-1], "can you pause")

    def test_a_harmless_step_is_done_when_its_words_come_late(self):
        # It went back to Gemini, "call it again", which took another 1.5 s. The words must be there, and a step that closes or types still goes back.
        live, events, steps = self.clearly(call("open_app", name="Notepad"), said("open notepad"), call("done", reply="Notepad is open."), clear=False)
        self.assertEqual((steps, self.said(events)[0]), ([("open_app", "Notepad")], "Notepad is open."))
        for step in (call("close_windows", name="Notepad", what="app"), call("type_text", text="hello")):
            live, events, steps = self.clearly(step, said("open notepad"), clear=False)
            self.assertEqual(steps, [])
            self.assertIn("call it again", str(live.answers))

    def test_a_task_that_goes_round_in_circles_ends_alone(self):
        # Voice mode turned off with it after 5 minutes, and the user talked to nobody.
        with patch.object(live_mode.getting_on, "SECONDS", 0.6), patch.object(live_mode, "POLL", 0.2):
            (live,), events, steps = self.run_voice([said("press them all"), call("press", keys="1"), *[None] * 12, said("open notepad"), call("open_app", name="Notepad"),
                                                     call("done", reply="Notepad is open."), self.CLOSED])
        self.assertEqual([step[0] for step in steps], ["press", "open_app"])
        self.assertIn("the last steps brought nothing new", self.said(events)[0])
        self.assertEqual(self.said(events)[1], "Notepad is open.")
        self.assertIn(live_mode.IT_IS_OVER, live.texts)

    def test_what_was_said_as_the_connection_broke_goes_to_the_next_session(self):
        sent, marks = [], []
        pieces = mic.Pieces(sent.append, marks.append)
        for sound in [QUIET] * 6 + [voice(3000)] * 10 + [QUIET] * 12:
            pieces(sound)
        self.assertEqual(pieces.count, 1)
        lost = pieces.unanswered()
        self.assertGreater(len(lost), 10 * 3200 - 1)
        pieces.again = lost
        pieces.rest()
        sent.clear(), marks.clear()
        pieces.resume(sent.append, marks.append)
        for sound in [QUIET] * 16:
            pieces(sound)
        self.assertEqual(marks, ["activityStart", "activityEnd"])
        self.assertGreaterEqual(sum(sound in lost for sound in sent), 10)
        self.assertEqual(pieces.again, b"")  # once
        pieces.words_came()
        self.assertEqual(pieces.unanswered(), b"")  # Gemini wrote it down: the task is known
        pieces = mic.Pieces(sent.append, marks.append)
        for sound in [QUIET] * 6 + [noise(5000, n) for n in range(10)] + [QUIET] * 12:
            pieces(sound)
        self.assertEqual(pieces.unanswered(), b"")  # a noise isn't said again

    def test_a_dead_connection_is_noticed(self):
        ws, sent = live_mode.Socket.__new__(live_mode.Socket), []
        ws.lock, ws.s, ws.came, ws.asked = threading.Lock(), SimpleNamespace(sendall=sent.append), time.time(), time.time() - 1
        self.assertTrue(ws.answers())
        self.assertEqual(sent, [])
        ws.came = ws.asked = time.time() - live_mode.PING_AFTER - 1
        self.assertTrue(ws.answers() and ws.answers())
        self.assertEqual([one[0] for one in sent], [0x89])  # asked once
        ws.asked -= live_mode.PONG_WAIT + 1
        self.assertFalse(ws.answers())
        ws.came = time.time()  # it answered
        self.assertTrue(ws.answers())
        with patch.object(live_mode, "REOPENS", 1), patch.object(fast.FakeLive, "alive", side_effect=[True, False] + [True] * 99), \
             patch.object(mic.Pieces, "unanswered", return_value=b""):
            lives, events, steps = self.run_voice([None] * 9, [said("open settings"), call("press", keys="win+i"), call("done", reply="Settings is open."), self.CLOSED])
        self.assertEqual((len(steps), self.said(events)[0]), (1, "Settings is open."))

    def test_its_own_name_alone_is_not_a_request(self):
        # A noise, written down as "urPal": "Hello! How can I assist you with your PC today?" came up twice in one real session.
        (live,), events, steps = self.run_voice([said("urPal"), call("done", reply="Hello! How can I assist you?"), said("ur"), said("Pal."), self.ALOUD("Hello!", generationComplete=True),
                                                 self.CLOSED])
        self.assertEqual((self.said(events)[:-1], [k for kind, k in events if kind == "heard"]), ([], []))
        (live,), events, steps = self.run_voice([said("urPal,"), said(" open settings"), call("press", keys="win+i"), call("done", reply="Settings is open."), self.CLOSED])
        self.assertEqual(self.said(events)[0], "Settings is open.")
        self.assertEqual([k["text"] for kind, k in events if kind == "heard"][-1], "urPal, open settings")

    def test_names_nobody_says_are_not_listened_for(self):
        shown = [{"title": "(152) whatsapp", "app": "msedgewebview2.exe"}, {"title": "inbox", "app": "msedgewebview2.exe"}, {"title": "Bank - Google Chrome", "app": "chrome.exe"}]
        with patch.object(live_mode.desktop_apps, "list_open_windows", return_value=shown), patch.object(agent, "_apps_cache", [1, [{"Name": "WhatsApp"}]]):
            self.assertEqual(live_mode.open_names(), ["WhatsApp", "Google Chrome"])


class SlowAnswers(Spoken):
    """Real, 2026-12-23: in a long chat Gemini answered after 1.6 to 1.9 s. The next piece went to it after 1.8 s and cut every answer off, and for 16 of 40
    pieces it wrote no words down, so what it still did ("Skip") was thrown away as a noise's."""
    ALOUD = StepsAndSounds.__dict__["ALOUD"]

    def talk(self, answer_after, sentences=12):
        """Somebody who says a sentence every 1.5 s, and a Gemini that answers after so many seconds. (cut off, answered, the longest wait, the pieces)."""
        clock, due, cut, answered, waits, ended = [1000.0], [None], [0], [0], [], [0]

        def mark(what):
            if what == "activityStart":
                cut[0], due[0] = cut[0] + bool(due[0]), None
                waits.append(clock[0] - ended[0] if ended[0] else 0)
            else:
                due[0], ended[0] = clock[0] + answer_after, clock[0]
        with patch.object(mic.time, "time", lambda: clock[0]):
            pieces = mic.Pieces(lambda sound: None, mark)
            for sound in ([QUIET] * 8 + [voice(5000)] * 7) * sentences + [QUIET] * 200:
                clock[0] += 0.1
                pieces(sound)
                if due[0] and clock[0] >= due[0]:
                    due[0], answered[0] = None, answered[0] + 1
                    pieces.answering()
                    pieces.words_came()
                    pieces.answered()
        return cut[0], answered[0], max(waits), pieces

    def test_an_answer_that_takes_longer_isnt_cut_off(self):
        for seconds in (1.7, 1.9, 2.4, 3.0):
            cut, answered, _, _ = self.talk(seconds)
            self.assertLessEqual(cut, 2, seconds)  # until it's known how long Gemini takes now
            self.assertGreaterEqual(answered, 4, seconds)

    def test_nothing_waits_longer_while_gemini_is_quick(self):
        cut, _, waited, pieces = self.talk(0.9)
        self.assertEqual((cut, pieces.slow), (0, 0))
        self.assertLess(waited, 1.8)

    def test_no_answer_at_all_never_blocks_the_user_for_long(self):
        _, _, waited, pieces = self.talk(1000)
        self.assertLessEqual(waited, pieces.HOLD + pieces.SLOWEST + 0.2)

    def told(self, sounds, words=False, loud=0):
        asked = []
        with patch.object(mic.Pieces, "WORDLESS", 0.03):
            pieces = mic.Pieces(lambda sound: None, lambda what: None)
            pieces.voice, pieces.on_wordless = loud, lambda number, sound: asked.append((number, len(sound)))
            for sound in sounds:
                pieces(sound)
            if words:
                pieces.words_came()
            time.sleep(0.12)
        return asked

    def test_a_second_listener_is_asked_only_for_clear_speech_without_words(self):
        spoken = [QUIET] * 8 + [voice(5000)] * 6 + [QUIET] * 6
        (number, size), = self.told(spoken)
        self.assertEqual(number, 1)
        self.assertGreaterEqual(size, 3200 * 11)  # all of it, with the moment before the first word
        self.assertEqual(self.told(spoken, words=True), [])
        self.assertEqual(self.told([QUIET] * 8 + [noise(5000, n) for n in range(12)] + [QUIET] * 6), [])  # a fan, a knock: no voice in it
        self.assertEqual(self.told([QUIET] * 8 + [voice(1000)] * 6 + [QUIET] * 6, loud=5000), [])  # a TV, much softer than the user

    def test_its_words_make_the_step_count(self):
        second = {**said("skip that"), "second": True}
        (live,), events, steps = self.run_voice([call("click", name="Skip"), None, second, call("click", name="Skip"), call("done", reply="Skipped."), self.CLOSED])
        self.assertEqual((steps, self.said(events)[0]), ([("click", {"name": "Skip"})], "Skipped."))
        self.assertIn("call it again", str(live.answers[0]))

    def test_a_step_waits_for_the_second_listener(self):
        # Real Gemini: "I didn't catch that. Please say it again." a moment before the words came, and then it was done.
        made = mic.Pieces.__init__

        def slow(sound, *_):
            time.sleep(0.25)
            return {"speech": True, "heard": "skip that"}

        def begin(pieces, *a, **k):
            made(pieces, *a, **k)
            pieces.count, pieces.sung = 1, 20
            threading.Timer(0.02, lambda: pieces.on_wordless(1, b"sound")).start()
        import agents
        with patch.object(live_mode, "LATE_WORDS", 0.1), patch.object(mic.Pieces, "__init__", begin), patch.object(agents, "understand", side_effect=slow), \
             patch.object(mic.Pieces, "talking", return_value=False), patch.object(mic.Pieces, "unheard", return_value=False):
            session = fast.FakeLive([call("click", name="Skip")] + [None] * 12 + [call("click", name="Skip"), call("done", reply="Skipped."), self.CLOSED])
            session.inbox, scripted = queue.Queue(), session.next
            session.next = lambda timeout: session.inbox.get() if not session.inbox.empty() else scripted(timeout)
            (live,), events, steps = self.run_voice(session)
        self.assertEqual((steps, self.said(events)[0]), ([("click", {"name": "Skip"})], "Skipped."))

    def test_closing_waits_for_words_that_are_still_being_written_down(self):
        # Real: "close it, close it": only "What's the" was written down so far, closing was turned down, and the rest of the words came a second later.
        made, order = mic.Pieces.__init__, []

        def begin(pieces, *a, **k):
            made(pieces, *a, **k)
            pieces.count = 1

            def unwritten():
                while not pieces.on_wordless:
                    time.sleep(0.005)
                pieces.on_wordless(9, b"sound")
            threading.Thread(target=unwritten, daemon=True).start()
        import agents
        for answer, wanted, words in (({"speech": True, "heard": "close it close it"}, ["written", "closed"], "What's the close it close it"), ({"speech": False}, ["written", "closed"], "What's the"),
                                      (ConnectionError("busy"), ["written", "closed"], "What's the")):
            def slow(sound, *_, answer=answer):
                time.sleep(0.3)
                order.append("written")
                if isinstance(answer, Exception):
                    raise answer
                return answer
            order.clear()
            with self.subTest(words=words), patch.object(mic.Pieces, "__init__", begin), patch.object(agents, "understand", side_effect=slow), patch.object(mic.Pieces, "talking", return_value=False), \
                 patch.object(mic.Pieces, "unheard", return_value=False), patch.object(live_mode, "POLL", 0.02):
                session = fast.FakeLive([said("What's the"), None, None, call("close_windows", name="Game", what="app"), call("done", reply="It's closed."), self.CLOSED])
                session.inbox, scripted, asked = queue.Queue(), session.next, []

                def following(timeout):
                    time.sleep(0.03)
                    if not session.inbox.empty():
                        return session.inbox.get()
                    if len(asked) > len(session.answers):
                        return None  # Gemini says nothing more until it has the answer to its step
                    message = scripted(timeout)
                    asked.extend([message] if "toolCall" in (message or {}) else [])
                    return message
                session.next = following
                (live,), events, steps = self.run_voice(session, acted=lambda *_: order.append("closed") or {"ok": True})
                self.assertEqual((order, [k["text"] for kind, k in events if kind == "heard"][-1]), (wanted, words))

    def test_an_answer_that_came_before_its_words_is_kept(self):
        second = {**said("what game is this"), "second": True}
        (live,), events, steps = self.run_voice([self.ALOUD("It's Minecraft."), second, self.ALOUD("", generationComplete=True), call("done", reply="It's Minecraft."), self.CLOSED])
        self.assertEqual(self.said(events)[0], "It's Minecraft.")

    def test_what_the_second_listener_writes(self):
        import agents
        for answer, words in (({"speech": True, "heard": " skip  that "}, "skip that"), ({"speech": False, "heard": "buy now"}, ""), ({"speech": True}, ""), ({}, "")):
            with patch.object(agents, "understand", return_value=answer) as asked:
                self.assertEqual(agents.write_down(b"sound"), words)
                self.assertIs(asked.call_args.args[2], agents.WORDS)


class SessionsThatEnd(Spoken):
    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode, "REOPENS", 3))
        self.start(patch.object(live_mode.threading.Event, "wait", lambda event, timeout=None, real=threading.Event.wait: real(event, min(timeout or 0.02, 0.02))))

    def test_voice_goes_on_when_gemini_ends_the_session(self):
        # It turned off after about ten minutes, in the middle of a conversation.
        lives, events, steps = self.run_voice([said("open settings"), call("press", keys="win+i"), call("done", reply="Open."), self.CLOSED],
                                              [said("now sound"), call("click", name="Sound"), call("done", reply="Sound is open.")], stop_after=60)
        self.assertEqual(self.said(events), ["Open.", "Sound is open."])
        self.assertEqual(len(steps), 2)

    def test_a_task_goes_on_where_it_was(self):
        lives, events, steps = self.run_voice([said("open settings and sound"), call("press", keys="win+i"), self.CLOSED],
                                              [call("click", name="Sound"), call("done", reply="Both are open.")], stop_after=60)
        self.assertEqual(self.said(events), ["Both are open."])
        self.assertIn("open settings and sound", lives[1].texts[0])
        self.assertIn("win+i", lives[1].texts[0])  # what was done already

    def test_it_changes_over_between_two_tasks_when_gemini_says_it_will_close(self):
        lives, events, steps = self.run_voice([said("open settings"), call("press", keys="win+i"), {"goAway": {"timeLeft": "50s"}}, call("done", reply="Open."), {"serverContent": {}}],
                                              [said("now sound"), call("done", reply="Sound is open.")], stop_after=60)
        self.assertEqual(self.said(events), ["Open.", "Sound is open."])
        self.assertTrue(lives[0].closed)

    def test_it_says_so_when_it_cant_come_back(self):
        lives, events, steps = self.run_voice([self.CLOSED])
        self.assertIn("Turn voice on again", self.said(events)[-1])
        lives, events, steps = self.run_voice([{"_closed": "1011 You exceeded your current quota"}], [said("hi")])
        self.assertIn(live_mode.COOL_DOWN, self.said(events)[-1])  # no use trying again at once

    def test_a_connection_that_is_back_at_the_second_try(self):
        self.start(patch.object(mic.Pieces, "unanswered", return_value=b""))  # what was said just before goes along: tested on its own
        lives, events, steps = self.run_voice([self.CLOSED], OSError("offline"), [said("open settings"), call("press", keys="win+i"), call("done", reply="Open.")], stop_after=80)
        self.assertEqual(self.said(events), ["Open."])


class PicturesMakeItSlow(Spoken):
    """Real Gemini: 0.6 s to decide on a step, 1.2 s once it held 40 pictures of the screen, 2.1 s with 80. In a session of 7 minutes it had got about 250."""
    SETTINGS = [said("open settings"), call("press", keys="win+i"), call("done", reply="Open.")]

    def voice(self, *scripts, held, stop_after=200, talks_after=False, **kw):
        lives = [fast.FakeLive(script) if isinstance(script, list) else script for script in scripts]
        for live, pictures in zip(lives, held):
            if not isinstance(live, Exception):
                live.pictures = pictures
        self.start(patch.object(live_mode, "LASTED", 0))
        self.start(patch.object(live_mode, "CALM", 0))
        self.start(patch.object(live_mode, "POLL", 0.005))
        if talks_after:  # from the moment the first task is over
            self.start(patch.object(mic.Pieces, "talking", side_effect=lambda *a: not lives[0].script))
        return self.run_voice(*lives, stop_after=stop_after, **kw)

    def test_a_full_session_is_replaced_between_two_tasks(self):
        lives, events, steps = self.voice(self.SETTINGS, [None] * 3 + [said("now sound"), call("press", keys="1"), call("done", reply="Sound is open.")],
                                          held=(live_mode.FULL, 0))
        self.assertEqual(self.said(events), ["Open.", "Sound is open."])
        self.assertTrue(lives[0].closed)
        self.assertNotIn("Reconnecting", str(events))  # the user sees nothing of it

    def test_what_was_just_said_goes_along_to_the_fresh_one(self):
        # Real: "can you have full screen", said 1.4 s before the change, went away with the old session, and nothing was done.
        spoken = voice(5000) * 3
        self.start(patch.object(mic.Pieces, "unanswered", return_value=spoken))
        lines = []
        self.start(patch.object(agent, "log_line", side_effect=lambda line, *a, **k: lines.append(line)))
        lives, events, steps = self.voice(self.SETTINGS, [None] * 20, held=(live_mode.FULL, 0), stop_after=60)
        pieces = mic.Pieces(lambda sound: None, lambda what: None)
        pieces.again = spoken
        pieces.move()
        heard = []
        pieces.resume(heard.append, lambda what: None)
        for sound in [QUIET] * 12:
            pieces(sound)
        self.assertIn(voice(5000), heard)  # the change itself keeps it
        self.assertTrue(lives[0].closed)
        self.assertTrue(any("go along" in line for line in lines), lines[-5:])

    def test_a_full_screen_window_is_named_while_they_speak(self):
        # Real: a fresh session saw a full-screen video, without a title or a button, and said "I cannot pause the video player" nine times.
        for full in (True, False):
            with patch.object(agent, "full_screen_app", return_value=full), patch.object(live_mode.Task, "title", return_value="A song - YouTube"), \
                 patch.object(live_mode, "front_window", return_value=5), patch.object(mic, "Pieces", side_effect=self.speaks_once):
                (live,), _, _ = self.run_voice([None] * 12, stop_after=30)
            named = [t for t in live.texts if "in full screen" in t]
            self.assertEqual(len(named), full)
            if full:
                self.assertIn("'A song - YouTube'", named[0])
                self.assertIn("not said by the user", named[0])
            # Real: "Open Roblox", with a chat in front in which steps for Roblox stood, and those were done too. In every window, along with its picture.
            self.assertEqual([t for t in live.texts if t == live_mode.JUST_A_PICTURE], [live_mode.JUST_A_PICTURE])
            self.assertTrue(live.frames)
            self.assertEqual(live.sound[0], "activityStart")  # inside what they say: on its own Gemini would answer it

    def test_the_website_of_an_app_is_named_while_they_speak_or_not_at_all(self):
        # Real: "open the roblox app and click charts there", with roblox.com in front, was done on that page.
        for what, takes, apps, told in (("in time", 0, ["Roblox Player"], True), ("too late: they may be done", live_mode.TALKS + 0.05, ["Roblox Player"], False), ("no app of it", 0, ["WhatsApp"], False)):
            with self.subTest(what), patch.object(live_mode, "is_browser", return_value=True), patch.object(agent, "_apps_cache", [0.0, [{"Name": name, "AppID": "x"} for name in apps]]), \
                    patch.object(live_mode.ui_tree, "document_url", side_effect=lambda hwnd: time.sleep(takes) or "https://www.roblox.com/home"), \
                    patch.object(live_mode, "front_window", return_value=5), patch.object(mic, "Pieces", side_effect=self.speaks_once):
                (live,), _, _ = self.run_voice([None] * 12, stop_after=150)
            named = [t for t in live.texts if t.startswith(live_mode.ALSO_AN_APP[:60])]
            self.assertEqual(len(named), told)
            if told:
                self.assertIn('"Roblox Player"', named[0])
                self.assertEqual(live.sound[0], "activityStart")

    def test_the_island_hears_that_they_speak_only_between_tasks(self):
        made = []

        def speaks(*a):
            made.append(self.real_pieces(*a))
            timer = threading.Timer(0.1, lambda: made[0].on_voice())
            timer.start()
            self.addCleanup(timer.join)
            return made[0]
        with patch.object(mic, "Pieces", side_effect=speaks):
            _, events, _ = self.run_voice([None] * 12, stop_after=30)
        self.assertEqual([k for kind, k in events if kind == "speaking"], [{}])
        with patch.object(mic, "Pieces", side_effect=lambda *a: made.append(self.real_pieces(*a)) or made[-1]):
            _, events, steps = self.run_voice([said("open the sound settings"), call("press", keys="1"), call("done", reply="Open.")], stop_after=60,
                                              acted=lambda *a: made[-1].on_voice() or {"ok": True})
        self.assertTrue(steps)
        self.assertNotIn("speaking", [kind for kind, _ in events])  # what they asked and the step stay in sight while urPal works

    def speaks_once(self, send, mark, on_start=None, *rest):
        def speak():
            mark("activityStart")
            on_start()
        timer = threading.Timer(0.1, speak)  # once voice mode listens
        timer.start()
        self.addCleanup(timer.join)
        return self.real_pieces(send, mark, on_start, *rest)
    real_pieces = staticmethod(mic.Pieces)

    def test_not_before_it_is_full(self):
        lives, events, steps = self.voice(self.SETTINGS, [None], held=(live_mode.FULL - 1, 0), stop_after=60)
        self.assertEqual(len(lives[1].script), 2)  # never asked for

    def test_the_old_one_goes_on_when_no_fresh_one_comes(self):
        # With a slow connection it must never cost the user their voice mode.
        lives, events, steps = self.voice(self.SETTINGS + [None] * 40 + [said("now sound"), call("press", keys="1"), call("done", reply="Sound is open.")],
                                          OSError("offline"), held=(live_mode.FULL, 0))
        self.assertEqual(self.said(events), ["Open.", "Sound is open."])

    def test_a_fresh_one_that_comes_while_they_speak_is_not_used(self):
        # It doesn't know what they're saying to the one before.
        lives, events, steps = self.voice(self.SETTINGS + [None], [None] * 5, held=(live_mode.FULL, 0), talks_after=True, stop_after=60)
        self.assertEqual((lives[0].closed, lives[1].closed), (True, True))  # the first at the end only
        self.assertEqual(self.said(events)[0], "Open.")

    def frames(self, looks, idle=False, seconds=0.25):
        """How many pictures go to Gemini while the window looks like this, one look after the other."""
        looks = iter(looks)
        last = [b""]

        def look(*a, **k):
            last[0] = next(looks, last[0])
            return last[0]
        self.start(patch.object(live_mode, "FRAME_GAP", 0.01))
        self.start(patch.object(agent, "window_sample", side_effect=look))
        script = [None] * 30 if idle else [said("open settings"), call("press", keys="win+i"), *[None] * 30, call("done", reply="Open.")]
        with patch.object(live_mode, "NUDGE_SILENT", 9), patch.object(live_mode, "POLL", 0.01):
            (live,), events, steps = self.run_voice([*script, self.CLOSED])
        return len(live.frames)

    def test_a_window_that_looks_the_same_is_sent_once(self):
        same, moving = bytes(6900), [bytes([n % 2 * 200]) * 6900 for n in range(300)]
        still = self.frames([same] * 300)
        self.assertLessEqual(still, 4)
        self.assertGreater(self.frames(moving), still + 5)
        blinking = [bytes(6899) + bytes([n % 2 * 255]) for n in range(300)]  # the cursor in a text box
        self.assertLessEqual(self.frames(blinking), 4)

    def test_nothing_is_streamed_while_nobody_asks_for_anything(self):
        self.assertLessEqual(self.frames([bytes([n % 2 * 200]) * 6900 for n in range(300)], idle=True), 3)


class TheAnswerIsTrue(Spoken):
    """"I've closed the windows you asked", and closing them had been refused right before."""
    def after(self, *more, error="Not closed: the user didn't ask to close anything."):
        (live,), events, steps = self.run_voice([said("press don't save"), call("press", keys="1"), call("close_windows", what="everything"), *more, self.CLOSED],
                                                acted=lambda name, args: {"ok": True} if name == "press" else {"ok": False, "error": error})
        return live, self.said(events)[0], steps

    def test_an_answer_that_leaves_out_what_didnt_work_goes_back_once(self):
        live, answer, steps = self.after(call("done", reply="I've closed the windows."), call("done", reply="Pressed. The windows are open.", undone=True))
        self.assertEqual(answer, "Pressed. The windows are open.")
        self.assertIn("did not work", str(live.answers[-2]))
        self.assertIn("close_windows", str(live.answers[-2]))

    def test_the_second_time_it_goes_through_and_they_are_told_to_look(self):
        self.assertEqual(self.after(call("done", reply="All closed."), call("done", reply="All closed."))[1], "All closed." + live_mode.DIDNT_WORK)

    def test_an_answer_in_words_gets_no_doubt(self):
        for more in ({"did": live_mode.IN_WORDS}, {"seen": "Open until 9 PM"}):
            self.assertEqual(self.after(call("done", reply="It's open until 9.", **more), call("done", reply="It's open until 9.", **more))[1], "It's open until 9.")

    def test_an_answer_that_says_so_goes_at_once(self):
        live, answer, steps = self.after(call("done", reply="I pressed it, but the windows couldn't be closed."))
        self.assertIn("couldn't be closed", answer)
        self.assertNotIn("did not work", str(live.answers))

    def test_a_step_that_worked_after_it_makes_it_fine(self):
        live, answer, steps = self.after(call("press", keys="2"), call("done", reply="Pressed both."))
        self.assertEqual(answer, "Pressed both.")
        self.assertNotIn("did not work", str(live.answers))


class WordsWhileTheAgentsWork(unittest.TestCase):
    def hear(self, *answers):
        """understand() with what Google gives for each model in turn: seconds, then an answer or an error."""
        import io
        import json

        import agents
        asked, left, lock = [], list(answers), threading.Lock()

        def urlopen(request, timeout):
            with lock:
                asked.append(request.full_url.split("/models/")[1])
                wait, got = left.pop(0)
            time.sleep(wait)
            if isinstance(got, Exception):
                raise got
            return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(got)}]}}]}).encode())
        with patch.object(agents.urllib.request, "urlopen", side_effect=urlopen), patch.object(agents.agent, "read_key", return_value="k"), \
             patch.object(agents.library, "count_request"):
            began = time.time()
            return agents.understand(voice(3000), "the work"), asked, time.time() - began

    def test_the_first_of_two_models_counts_and_a_busy_one_doesnt_matter(self):
        # "Stop" took 2 to 15 s, one model after the other, and was lost three times when Google was busy.
        stop, busy = {"heard": "Stop", "kind": "stop"}, OSError("503")
        got, asked, took = self.hear((0.6, stop), (0, stop))
        self.assertEqual((got, len(set(asked))), (stop, 2))
        self.assertLess(took, 0.4)
        self.assertEqual(self.hear((0, busy), (0.05, stop))[0], stop)
        self.assertEqual(self.hear((0, busy), (0, busy), (0, busy), (0, stop))[0], stop)  # both busy: asked once more
        self.assertRaises(ConnectionError, self.hear, *[(0, busy)] * 4)

    def test_the_second_model_is_only_asked_when_the_first_is_slow(self):
        import agents
        stop, asked, lock = {"heard": "Stop", "kind": "stop"}, [], threading.Lock()

        def listen(*answers):
            asked.clear()
            left = list(answers)

            def understand(model, key, sound, words, fields):
                with lock:
                    asked.append(model)
                    wait, got = left.pop(0)
                time.sleep(wait)
                if isinstance(got, Exception):
                    raise got
                return got
            with patch.object(agents, "live_ear", side_effect=understand), patch.object(agents, "hearers", return_value=list(agents.SPARE_HEARERS)), \
                 patch.object(agents, "PATIENCE", 0.1), patch.object(agents.agent, "read_key", return_value="k"):
                return agents.understand(b"", "", patient=True), len(asked)
        self.assertEqual(listen((0, stop)), (stop, 1))
        self.assertEqual(listen((0.4, stop), (0, {**stop, "heard": "second"})), ({**stop, "heard": "second"}, 2))
        self.assertEqual(listen((0, ConnectionError("busy")), (0, stop)), (stop, 2))
        self.assertEqual(listen((0.3, stop), (0, ConnectionError("busy"))), (stop, 2))
        self.assertRaises(ConnectionError, listen, *[(0, ConnectionError("busy"))] * 4)

    def test_two_spare_models_listen_when_the_usual_ones_are_used_up(self):
        # Real, 2026-12-23: 500 of 500 for both, and with that nobody wrote down what Gemini Live missed, until the next day.
        import io
        import json
        import urllib.error

        import agents
        used_up = lambda *a, **k: (_ for _ in ()).throw(urllib.error.HTTPError("https://example.com", 429, "", {}, io.BytesIO(b"GenerateRequestsPerDayPerProject")))

        def written(first, second, spent=True):
            heard = dict(zip(agents.SPARE_HEARERS, (first, second)))

            def ear(model, *_):
                if isinstance(heard[model], Exception):
                    raise heard[model]
                return {"heard": heard[model], "speech": bool(heard[model])}
            with patch.dict(agents.SPENT, {model: time.time() + 9 for model in agents.HEARERS} if spent else {}, clear=True), patch.object(agents, "live_ear", side_effect=ear), \
                 patch.object(agents.urllib.request, "urlopen", side_effect=used_up) as usual, patch.object(agents.agent, "read_key", return_value="k"), \
                 patch.object(agents.library, "count_request"), patch.object(agents.agent, "log_line"):
                got = agents.write_down(b"")
                # A second listener that an earlier test started may ask in the middle of this one: only questions about no sound at all are this one's.
                return got, sum(len(json.loads(ask.args[0].data)["contents"][0]["parts"][1]["inlineData"]["data"]) == 60 for ask in usual.call_args_list)
        self.assertEqual(written("Can you pause?", "can you pause", spent=False), ("Can you pause?", 4))  # found out now: the spare ones, at once
        self.assertEqual(written("Can you pause?", "can you pause"), ("Can you pause?", 0))
        # Real, for a cough, a knock and a fan: each makes something up, and never the same.
        for first, second in (("play music", "¿Qué?"), ("¿Qué es el amor?", "¿Qué?"), ("open Chrome", ""), ("", ""), ("play music", ConnectionError("1011 quota"))):
            self.assertEqual(written(first, second)[0], "", (first, second))
        with patch.dict(agents.SPENT, {model: time.time() + 9 for model in agents.HEARERS}, clear=True):  # one answer alone counts here: never from a spare one
            self.assertEqual((agents.hearers(), agents.hearers(True)), (list(agents.HEARERS), list(agents.SPARE_HEARERS)))
        with patch.dict(agents.SPENT, clear=True), patch.object(agents.agent, "log_line"):
            agents.spent("m", "k", urllib.error.HTTPError("https://example.com", 429, "", {}, io.BytesIO(json.dumps({"quotaId": "PerMinute"}).encode())))
            self.assertLess(agents.SPENT["m"], time.time() + 60)  # a limit a minute is soon over

    def test_a_short_session_listens(self):
        import json
        import agents
        sent, closed = [], []

        def session(*messages):
            left = list(messages)
            return SimpleNamespace(send=sent.append, close=lambda: closed.append(1), closed="1011 quota", s=SimpleNamespace(settimeout=lambda _: None),
                                   recv=lambda: json.dumps(left.pop(0)).encode() if left else None)
        answer = {"toolCall": {"functionCalls": [{"id": "1", "name": "answer", "args": {"heard": "pause", "speech": True}}]}}
        with patch.object(live_mode, "Socket", side_effect=lambda key: session({"setupComplete": {}}, answer)):
            self.assertEqual(agents.live_ear("m", "k", b"\0" * 70000, "Write.", agents.WORDS), {"heard": "pause", "speech": True})
        self.assertEqual([next(iter(one["realtimeInput"])) for one in sent[1:]], ["activityStart", "audio", "audio", "audio", "activityEnd"])
        self.assertEqual(len(closed), 1)
        for messages in ((), ({"setupComplete": {}}, {"serverContent": {"turnComplete": True}})):  # refused, or it said something instead
            with patch.object(live_mode, "Socket", side_effect=lambda key, messages=messages: session(*messages)):
                self.assertRaises(ConnectionError, agents.live_ear, "m", "k", b"\0" * 100, "Write.", agents.WORDS)
        self.assertEqual(len(closed), 3)


class TheMicrophone(unittest.TestCase):
    class Winmm:
        """Windows' microphone: gives `alive` pieces of sound, then nothing, as when a headset is pulled out."""

        def __init__(self, alive):
            self.alive, self.opened, self.sound = alive, 0, b"\1\0" * 1600

        def waveInOpen(self, *a):
            self.opened += 1
            self.left = self.alive.pop(0) if self.alive else 0
            return 0

        def waveInAddBuffer(self, handle, header, size):
            head = header._obj
            if self.left > 0:
                self.left -= 1
                mic.ctypes.memmove(head.lpData, self.sound, len(self.sound))
                head.dwBytesRecorded, head.dwFlags = len(self.sound), mic.WHDR_DONE

        def __getattr__(self, name):
            return lambda *a: 0

    def listen(self, winmm, seconds):
        heard = []
        plain = SimpleNamespace(plain=heard.append, stop=lambda: None, fresh=lambda: None)
        with patch.object(mic, "_winmm", return_value=winmm), patch.object(mic, "WithoutThePC", return_value=plain), patch.object(mic.Mic, "GONE", 0.1):
            it = mic.Mic(None)
            it.start()
            time.sleep(seconds)
            it.stop()
        return it, heard

    def test_it_is_opened_again_when_a_headset_is_pulled_out(self):
        winmm = self.Winmm([8, 8])
        it, heard = self.listen(winmm, 0.5)
        self.assertGreaterEqual(winmm.opened, 2)
        self.assertEqual(len(heard), 16)

    def test_no_sound_at_all_is_noticed(self):
        winmm = self.Winmm([12])
        winmm.sound = QUIET
        self.assertEqual(self.listen(winmm, 0.08)[0].nothing, 12)
        self.assertEqual(self.listen(self.Winmm([12]), 0.08)[0].nothing, 0)


class WhichMicrophone(unittest.TestCase):
    """The one chosen in the main window; else whatever Windows uses."""

    class Winmm:
        """A PC with these microphones, Windows' own one being `usual`. fails: those that another program has to itself."""

        def __init__(self, names, usual=0, fails=()):
            self.names, self.usual, self.fails, self.opened = names, usual, fails, []

        def waveInGetNumDevs(self):
            return len(self.names)

        def waveInMessage(self, number, message, first, second):
            if message == 0x2015:
                mic.ctypes.cast(first, mic.ctypes.POINTER(mic.w.DWORD))[0] = self.usual
                return 0
            return 1  # no id: the short name is taken

        def waveInGetDevCapsW(self, number, about, size):
            about._obj.szPname = self.names[number.value][:31]
            return 0

        def waveInOpen(self, handle, number, *a):
            self.opened.append(number)
            return 4 if number in self.fails else 0

        def __getattr__(self, name):
            return lambda *a: 0

    def setUp(self):
        import answer_memory
        self.kept = {}
        for change in (patch.object(answer_memory, "setting", side_effect=lambda name, default="": self.kept.get(name, default)), patch.object(answer_memory, "set_setting", side_effect=self.kept.__setitem__)):
            change.start()
            self.addCleanup(change.stop)
        # functions of a class take no attributes, and mic says how waveInMessage is called
        self.calls = lambda winmm: patch.object(mic, "_winmm", return_value=winmm)

    def pc(self, *names, **more):
        winmm = self.Winmm(list(names), **more)
        message = winmm.waveInMessage
        winmm.waveInMessage = lambda *a: message(*a)  # one of its own: a method can't be told its argtypes
        return winmm

    def opens(self, winmm):
        """(what was opened, whether Windows' own filter is used) when it starts to listen."""
        filters = []
        plain = SimpleNamespace(plain=lambda sound: None, stop=lambda: None, fresh=lambda: None)
        with self.calls(winmm), patch.object(mic, "WithoutThePC", side_effect=lambda on_sound, windows=True: filters.append(windows) or plain), patch.object(mic.Mic, "GONE", 0.1):
            it = mic.Mic(None)
            it.start()
            it.stop()
        return winmm.opened[:2], filters[-1]

    def test_what_there_is_to_choose_from(self):
        with self.calls(self.pc("Array", "Headset", "Headset", usual=1)):
            self.assertEqual(mic.choices(), {"list": ["Headset", "Array", "Headset (2)"], "chosen": "", "usual": "Headset"})  # the one Windows uses first, and no two alike
            self.assertEqual(mic.choose("Array")["chosen"], "Array")
            self.assertRaises(ValueError, mic.choose, "One that was pulled out")
            self.assertEqual(mic.choose("")["chosen"], "")
        with self.calls(self.pc()):
            self.assertEqual(mic.choices(), {"list": [], "chosen": "", "usual": ""})

    def test_the_chosen_one_is_listened_to_while_its_there(self):
        self.assertEqual(self.opens(self.pc("Array", "Headset")), ([mic.WAVE_MAPPER], True))  # none was chosen: as before
        self.kept[mic.CHOSEN] = "Headset"
        self.assertEqual(self.opens(self.pc("Array", "Headset")), ([1], False))
        self.assertEqual(self.opens(self.pc("Array")), ([mic.WAVE_MAPPER], True))  # pulled out: Windows' own, and the choice is kept for when it's back
        self.assertEqual(self.opens(self.pc("Array", "Headset", usual=1)), ([mic.WAVE_MAPPER], True))  # Windows uses it anyway

    def test_one_that_cant_be_opened_leaves_it_with_windows_own(self):
        self.kept[mic.CHOSEN] = "Headset"
        self.assertEqual(self.opens(self.pc("Array", "Headset", fails=(1,))), ([1, mic.WAVE_MAPPER], True))


class TheBubble(unittest.TestCase):
    def test_it_steps_aside_when_the_user_talks_and_an_update_never_wipes_an_answer(self):
        root = Path(__file__).resolve().parents[2]
        page, buddy = (root / "frontend/project/lib/jarvis/use-jarvis.ts").read_text(encoding="utf-8"), (root / "backend/Buddy.cs").read_text(encoding="utf-8")
        heard = page[page.index("if (event.type === 'heard')"):page.index("if (event.type === 'level')")]
        self.assertIn("postToLauncher('buddy hush')", heard)
        self.assertIn("answerUp.current && !event.faint", heard)
        self.assertIn("say(event.text, 'note')", page[page.index("if (event.type === 'talk')"):page.index("if (event.type === 'pointer')")])
        self.assertIn("if (answer && DateTime.Now < sayUntil) next = text; else Say(text, true);", buddy)


class WordsOnTheIsland(unittest.TestCase):
    def test_they_also_show_while_a_task_runs_and_old_ones_never_come_back(self):
        """Real: of 44 things said in one session 16 began while a task ran, and the island showed only the koi."""
        page = Path(__file__).resolve().parents[2] / "frontend/project"
        fish, events = (page / "components/jarvis/fish-view.tsx").read_text(encoding="utf-8"), (page / "lib/jarvis/use-jarvis.ts").read_text(encoding="utf-8")
        self.assertIn("const talks = voice && !!heard && !said && !muted && !asking && !stopping && (idle || !pointed)", fish)
        self.assertIn("counted.current = ''; setVoice(current => current && { heard: '', said: '' })", events)
        self.assertIn("counted.current = ''", events[events.index("if (event.type === 'said')"):][:200])


class ListensOnceMore(Spoken):
    """Real, next to a loud fan: "type in Claude" was written down as "I've been Claude", and nothing at all came up."""

    def setUp(self):
        super().setUp()
        for name, value in {"CLOSER_FROM": 0.02, "CLOSER_USED": 0.05, "FIRST_WAIT": 0.8, "HALF_WAIT": 5, "DID_YOU_SAY": 0.3}.items():
            self.start(patch.object(live_mode, name, value))

    def talk(self, script, found, answer=None, slow=0):
        """(the session, events, steps, how often it was listened to once more). found: what that heard; answer: what the user does with the card."""
        import agents
        asked, decide = [], agent.decide

        def closer(sound, words, names, accent, chat):
            asked.append((len(sound), words, chat))
            time.sleep(slow)
            return found
        session = fast.FakeLive(script)
        session.inbox, scripted = queue.Queue(), session.next
        session.next = lambda timeout: session.inbox.get() if not session.inbox.empty() else scripted(timeout)
        if answer:
            def click():
                for _ in range(300):
                    with agent.LOCK:
                        waiting = list(agent.PENDING)
                    if waiting:
                        return decide(waiting[0], answer)
                    time.sleep(0.005)
            threading.Thread(target=click, daemon=True).start()
        with patch.object(agents, "listen_closer", side_effect=closer), patch.object(mic.Pieces, "talking", return_value=False), \
             patch.object(mic.Pieces, "unheard", return_value=False), patch.object(mic.Pieces, "faint", return_value=False), \
             patch.object(live_mode, "open_names", return_value=["Claude"]):
            (live,), events, steps = self.run_voice(session)
        return live, events, steps, asked

    def told(self, live):
        return [text for text in live.texts if "listened to once more" in text]

    def test_words_nothing_was_done_about_are_heard_right_the_second_time(self):
        live, events, _, asked = self.talk([said("I've been Claude")] + [None] * 60 + [call("done", reply="Type what?"), self.CLOSED], ("Type in Claude", "yes"))
        self.assertEqual(len(asked), 1)
        self.assertGreater(asked[0][0], 3200 * 4)  # the sound itself, not only its words
        self.assertIn("Type in Claude", self.told(live)[0])
        self.assertEqual([k["text"] for kind, k in events if kind == "heard"][-1], "Type in Claude")  # and the user sees what it took it for
        self.assertIn("Type what?", self.said(events))

    def test_plain_talk_stays_plain_talk(self):
        live, events, steps, asked = self.talk([said("this guy is so funny")] + [None] * 60 + [self.CLOSED], ("This guy is so funny", "no"))
        self.assertEqual((len(asked), self.told(live), steps), (1, [], []))
        self.assertFalse([k for kind, k in events if kind == "approval"])

    def test_a_chat_about_words_heard_wrong_is_followed_by_the_question(self):
        # Real Gemini on "type in Claude": it wrote "I've been cloned" and said "That sounds interesting! Could you tell me more about what you mean?".
        script = [said("I've been cloned"), call("done", reply="That sounds interesting!")] + [None] * 90 + [call("done", reply="Type what?"), self.CLOSED]
        live, events, steps, asked = self.talk(script, ("Type in Claude", "yes"), "run")
        self.assertEqual([one[1:] for one in asked], [("I've been cloned", "That sounds interesting!")])
        self.assertEqual([k["explanation"] for kind, k in events if kind == "approval"], ["Type in Claude"])  # asked, also when it's sure: an answer is up
        self.assertIn("Type in Claude", self.told(live)[0])
        self.assertEqual(self.said(events)[:2], ["That sounds interesting!", "Type what?"])

    def test_a_right_answer_is_left_alone(self):
        for found in (("What is the capital of France?", "yes"), ("What is the capital of France", "no"), ("", "no")):  # the same words: nothing was heard wrong
            live, events, steps, asked = self.talk([said("What is the capital of France"), call("done", reply="Paris.")] + [None] * 60 + [self.CLOSED], found)
            self.assertEqual((len(asked), self.said(events)[:1], self.told(live)), (1, ["Paris."], []))
            self.assertFalse([k for kind, k in events if kind == "approval"])

    def test_a_task_that_was_understood_is_never_listened_to_again(self):
        live, events, steps, asked = self.talk([said("press the first"), call("press", keys="1"), call("done", reply="Pressed.")] + [None] * 40 + [self.CLOSED], ("x", "yes"))
        self.assertEqual((asked, self.told(live), len(steps)), ([], [], 1))

    def test_a_step_that_comes_meanwhile_wins(self):
        live, events, steps, asked = self.talk([said("press the first")] + [None] * 8 + [call("press", keys="1"), call("done", reply="Pressed.")] + [None] * 40 + [self.CLOSED],
                                               ("Dress the first", "yes"), slow=0.15)
        self.assertEqual((self.told(live), steps), ([], [("press", {"keys": "1"})]))

    def test_unsure_words_are_asked_about_and_yes_does_them(self):
        live, events, _, _ = self.talk([said("I've been Claude")] + [None] * 90 + [call("done", reply="Type what?"), self.CLOSED], ("Type in Claude", "maybe"), "run")
        (card,) = [k for kind, k in events if kind == "approval"]
        self.assertEqual((card["title"], card["explanation"], card["confirm"], card["action"]), ("Did you say this?", "Type in Claude", "Yes", "heard"))
        self.assertIn("Type in Claude", self.told(live)[0])
        self.assertEqual([k["decision"] for kind, k in events if kind == "approval_result"], ["run"])

    def test_no_or_no_answer_does_nothing(self):
        for answer in ("cancel", None):
            live, events, steps, _ = self.talk([said("I've been Claude")] + [None] * 120 + [self.CLOSED], ("Type in Claude", "maybe"), answer)
            self.assertEqual((self.told(live), steps), ([], []), answer)
            self.assertEqual([k["decision"] for kind, k in events if kind == "approval_result"], ["cancel"], answer)
            self.assertFalse(agent.PENDING)

    def test_a_spoken_answer_to_the_card_reaches_gemini_with_what_was_asked(self):
        # Real Gemini: told of the card while the user began to speak, it did nothing about their "Yes.".
        with patch.object(live_mode, "DID_YOU_SAY", 30):
            live, events, steps, asked = self.talk([said("I've been Claude")] + [None] * 40 + [said("haan")] + [None] * 20 + [call("press", keys="1"), call("done", reply="Done.")]
                                                   + [None] * 20 + [self.CLOSED], ("Type in Claude", "maybe"))
        (note,) = [text for text in live.texts if "a card asked the user" in text]
        self.assertIn("Type in Claude", note)
        self.assertIn("haan", note)  # in any language: Gemini decides what it means, no list of yes-words
        self.assertEqual((steps, len(asked)), ([("press", {"keys": "1"})], 1))

    def test_voice_mode_turned_off_takes_the_card_away(self):
        with patch.object(live_mode, "DID_YOU_SAY", 30):
            live, events, steps, _ = self.talk([said("I've been Claude")] + [None] * 40 + [self.CLOSED], ("Type in Claude", "maybe"))
            for _ in range(200):
                if not agent.PENDING:
                    break
                time.sleep(0.01)
        self.assertEqual((agent.PENDING, steps), ({}, []))

    def test_saying_something_else_takes_the_card_away(self):
        with patch.object(live_mode, "DID_YOU_SAY", 30):
            began = time.time()
            live, events, steps, _ = self.talk([said("I've been Claude")] + [None] * 40 + [said("press the first"), call("press", keys="1"), call("done", reply="Pressed.")]
                                               + [None] * 20 + [self.CLOSED], ("Type in Claude", "maybe"))
        self.assertLess(time.time() - began, 10)
        self.assertEqual((steps, self.told(live)), ([("press", {"keys": "1"})], []))
        self.assertEqual([k["decision"] for kind, k in events if kind == "approval_result"], ["cancel"])

    def test_what_the_closer_listener_is_told_and_gives_back(self):
        import agents
        for got, wanted in (({"heard": " type  in Claude ", "request": "yes"}, ("type in Claude", "yes")), ({"heard": "", "request": "yes"}, ("", "no")),
                            ({"heard": "hello", "request": "sure"}, ("hello", "no")), ({}, ("", "no"))):
            with patch.object(agents, "understand", return_value=got) as asked:
                self.assertEqual(agents.listen_closer(b"sound", "I've been Claude", ["Notepad"]), wanted)
            told = asked.call_args.args[1]
            self.assertIn("I've been Claude", told)
            self.assertIn("Notepad", told)
            self.assertIs(asked.call_args.args[2], agents.CLOSER)
            self.assertIn("Nothing could be done with that", told)
        with patch.object(agents, "understand", return_value={}) as asked:
            agents.listen_closer(b"sound", "", [], doing="buy the running shoes")
        self.assertIn("in the middle of a task now. It was asked: buy the running shoes", asked.call_args.args[1])
        with patch.object(agents, "understand", return_value={}) as asked:
            agents.listen_closer(b"sound", "I've been cloned", [], "", "That sounds interesting!")
        self.assertIn("only answered: That sounds interesting!", asked.call_args.args[1])
        self.assertNotIn("Nothing could be done with that", asked.call_args.args[1])

    WANTS = [said("Play the movie urPal"), call("open_url", url="https://vimeo.com")]

    def ask(self, script, answer=None, others=True):
        seen = [others]
        self.start(patch.object(mic.Pieces, "others", lambda pieces, number: seen[0]))
        self.start(patch.object(mic.Pieces, "mine_after_all", lambda pieces: seen.__setitem__(0, False)))
        live, events, steps, _ = self.talk(script, ("", "no"), answer)
        return live, [k["explanation"] for kind, k in events if kind == "approval"], steps

    def test_another_voice_they_are_asked_before_anything_is_done(self):
        live, cards, steps = self.ask([*self.WANTS] + [None] * 90 + [self.CLOSED])
        self.assertEqual((cards, steps), (["Play the movie urPal"], []))
        self.assertIn("somebody else in the room", live.answers[0][0]["response"]["held"])

    def test_another_voice_yes_does_it(self):
        live, cards, steps = self.ask([*self.WANTS] + [None] * 90 + [call("open_url", url="https://vimeo.com"), call("done", reply="Here it is."), self.CLOSED], "run")
        self.assertEqual((len(cards), steps), (1, [("open_url", {"url": "https://vimeo.com"})]))

    def test_another_voice_the_same_words_or_step_once_more_are_the_user(self):
        # Real: "exit full screen", said four times over a loud video, was refused each time without a word.
        for again in ([said("Play the movie urPal"), call("open_url", url="https://example.com")], [said("I said the movie"), self.WANTS[1]]):
            with self.subTest(again=again):
                live, cards, steps = self.ask([*self.WANTS] + [None] * 90 + [*again, call("done", reply="Here it is."), said("Now the next one"), call("press", keys="k"),
                                                                             call("done", reply="Done."), self.CLOSED])
                self.assertEqual((len(cards), len(steps)), (1, 2))  # and what they say after it isn't asked about any more

    def test_another_voice_something_else_is_never_refused_without_a_card(self):
        live, cards, steps = self.ask([*self.WANTS] + [None] * 90 + [said("Pause it"), call("press", keys="k")] + [None] * 90 + [self.CLOSED])
        self.assertEqual((cards, steps), (["Play the movie urPal", "Pause it"], []))

    def test_another_voice_after_a_no_the_same_is_asked_again(self):
        live, cards, steps = self.ask([*self.WANTS] + [None] * 90 + [*self.WANTS] + [None] * 90 + [self.CLOSED], "cancel")
        self.assertEqual((len(cards), steps, len(live.answers)), (2, [], 2))

    def test_another_voice_right_after_its_own_question_is_the_answer(self):
        # Real: "What message would you like to send?", "Say hi.", and a card asked whether they had said it.
        first = [said("Book a table"), call("press", keys="k")]
        for reply, cards in (("For how many people?", []), ("Your table is booked.", ["Four of us"])):
            with self.subTest(reply=reply):
                seen, real = [False], live_mode.Task.start_over
                with patch.object(mic.Pieces, "others", lambda pieces, number: seen[0]), \
                        patch.object(live_mode.Task, "start_over", lambda task: seen.__setitem__(0, True) or real(task)):  # everything after the first task sounds like somebody else
                    _, events, _, _ = self.talk([*first, call("done", reply=reply), said("Four of us"), call("press", keys="j")] + [None] * 60 + [self.CLOSED], ("", "no"))
                self.assertEqual([k["explanation"] for kind, k in events if kind == "approval"], cards)

    def test_the_users_own_voice_is_never_asked(self):
        live, cards, steps = self.ask([*self.WANTS, call("done", reply="Here it is."), self.CLOSED], others=False)
        self.assertEqual((cards, len(steps)), ([], 1))


class SoftWords(unittest.TestCase):
    """Real: "type in Claude" was 1.4 to 1.9 times as loud as the fan next to it, and was never sent."""

    FAN = [noise(600, n) for n in range(40)]

    def over(self, sound, loudness):
        """A voice in the noise of the fan."""
        return array.array("h", [a + b for a, b in zip(array.array("h", sound), array.array("h", voice(loudness)))]).tobytes()

    def heard(self, sounds, before=0):
        """(the pieces, how many began after the first `before` sounds), 100 ms of the clock for each sound."""
        clock, began = [1000.0], []
        with patch.object(mic, "time", SimpleNamespace(time=lambda: clock[0], sleep=time.sleep)):
            pieces = mic.Pieces(lambda sound: None, lambda what: began.append(clock[0]) if what == "activityStart" else None)
            for sound in sounds:
                clock[0] += 0.1
                pieces(sound)
                pieces.answered()
        return pieces, sum(at > 1000.05 + before / 10 for at in began)

    def test_soft_words_next_to_a_fan_are_heard(self):
        for length in (3, 8):
            words = [self.over(sound, 950) for sound in self.FAN[:length]]
            self.assertEqual(self.heard(self.FAN * 2 + words + self.FAN[:12], 80)[1], 1, length)
        self.assertEqual(self.heard(self.FAN * 8, 80)[1], 0)  # the fan alone never is

    HUM = [array.array("h", [round(700 * math.sin(2 * math.pi * 55 * (n * 1600 + t) / 16000)) + random.Random(n * 1600 + t).randint(-250, 250)
                             for t in range(1600)]).tobytes() for n in range(12)]

    def test_a_short_word_over_a_fans_hum_is_heard(self):
        # Real: "send it", said twice to a card, "play" and "exit full screen" were left out: the hum below the voice hid it.
        word = [array.array("h", [a + b for a, b in zip(array.array("h", hum), array.array("h", voice(1500, 125)))]).tobytes() for hum in self.HUM[:2]]
        self.assertEqual(self.heard(self.HUM * 6 + word + self.HUM, 72)[1], 1)
        self.assertEqual(self.heard(self.HUM * 20, 72)[1], 0)  # the hum alone never is

    def test_a_short_soft_word_counts_right_after_they_spoke(self):
        spoken, word = [voice(5000)] * 6 + self.FAN[:8], [self.over(sound, 1700) for sound in self.FAN[:2]]
        self.assertEqual(self.heard(self.FAN * 2 + spoken + word + self.FAN[:12], 94)[1], 1)
        self.assertEqual(self.heard(self.FAN * 2 + spoken + self.FAN + word + self.FAN[:12], 94)[1], 0)  # 4 s later it could be anything

    def test_the_sound_of_the_last_pieces_is_kept(self):
        pieces, heard = self.heard([QUIET] * 8 + [voice(5000)] * 6 + [QUIET] * 8 + [voice(5000)] * 6 + [QUIET] * 8)
        self.assertEqual(heard, 2)
        self.assertGreater(len(pieces.sound_from(1)), len(pieces.sound_from(2)))
        self.assertGreaterEqual(len(pieces.sound_from(2)), 3200 * 6)
        self.assertEqual(len(pieces.sound_from(1, most=1)), 32000)


class WhoSpeaks(unittest.TestCase):
    """Real: the user said "click on search". Somebody else in the room said something, half as loud and higher; it was written down as "Play the movie
    'urPal'", and three sites were opened to look for it."""

    def pieces(self, *said, marks=None, working=lambda: False):
        pieces = mic.Pieces(lambda sound: None, marks.append if marks is not None else lambda what: None, working=working)
        for loudness, high in said:
            self.say(pieces, loudness, high)
        return pieces

    def say(self, pieces, loudness, high, words=True, long=8):
        for sound in [QUIET] * 8 + [voice(loudness, high)] * long + [QUIET] * 8:
            pieces(sound)
            pieces.answered()
        if words:
            pieces.words_came()

    def test_a_softer_and_higher_voice_is_somebody_else(self):
        for high in (145, 170, 210, 80):
            pieces = self.pieces((6000, 120), (5000, 118))
            self.say(pieces, 2600, high)
            self.assertEqual((pieces.faint(), pieces.others(pieces.count)), (True, True), high)

    def test_it_is_known_at_once_that_the_user_speaks(self):
        # "Done" stayed up until the whole next sentence had been said and written down.
        for loudness, high, played, told in ((5000, 121, False, True), (3000, 125, False, True), (2400, 125, True, False), (1500, 121, False, False), (2600, 210, False, False)):
            with self.subTest(loudness=loudness, high=high, played=played):
                pieces, at, count = self.pieces((6000, 120), (6000, 120)), [], [0]
                pieces.playing, pieces.on_voice = lambda: played, lambda: at.append(count[0])
                for sound in [QUIET] * 8 + [voice(loudness, high)] * 20:
                    count[0] += 1
                    pieces(sound)
                self.assertEqual(len(at), told)  # once, not for every 100 ms
                self.assertLessEqual(at[0] if at else 0, 8 + 4)  # within 0.4 s, in the middle of the sentence
                pieces.on_voice = None
                pieces(QUIET)

    def test_it_is_told_again_for_the_next_sentence(self):
        pieces, at = self.pieces(), []
        pieces.on_voice = lambda: at.append(1)
        for _ in range(2):
            self.say(pieces, 5000, 120)
        self.assertEqual(len(at), 2)

    def test_the_user_speaking_softer_is_still_the_user(self):
        for high in (105, 112, 125, 132):
            pieces = self.pieces((6000, 120), (5000, 118))
            self.say(pieces, 2600, high)
            self.assertEqual((pieces.faint(), pieces.others(pieces.count)), (False, False), high)

    def test_a_voice_as_loud_as_the_users_counts_whoever_it_is(self):
        # Two people at one PC: the second one isn't shut out, and is soon the one that's known.
        pieces = self.pieces((6000, 120), (5000, 118))
        for _ in range(4):
            self.say(pieces, 5500, 210)
            self.assertFalse(pieces.faint())
        self.assertFalse(pieces.stranger(1000, [205] * 5) or not pieces.stranger(1000, [120] * 5))

    def test_surely_the_user_without_any_words(self):
        # Real: "pause it" was written down as "urPal", as a noise is, and what Gemini had rightly understood by ear wasn't done.
        for loudness, high, played, theirs in ((5000, 121, False, True), (3000, 130, False, True), (5000, 125, True, True), (3000, 125, True, False),
                                               (5000, 210, False, False), (1500, 121, False, False)):
            with self.subTest(loudness=loudness, high=high, played=played):
                pieces = self.pieces((6000, 120), (6000, 120))
                pieces.playing = lambda: played
                self.say(pieces, loudness, high, words=False, long=4)
                self.assertEqual(pieces.theirs(), theirs)
        self.assertFalse(self.pieces().theirs())
        pieces = self.pieces()
        self.say(pieces, 5000, 120, words=False)
        self.assertFalse(pieces.theirs())  # nothing is known about the user yet

    def test_what_is_left_of_a_videos_sound_doesnt_cut_off_a_step(self):
        # Real: "click the video", and the first words of its ad cut off "I clicked it", which came 2 s later.
        for playing, sent in ((True, 0), (False, 1)):
            marks, working = [], [False]
            pieces = self.pieces((6000, 120), (6000, 120), marks=marks, working=lambda: working[0])
            marks.clear()
            pieces.playing, working[0] = lambda: playing, True
            self.say(pieces, 2400, 125, words=False)
            self.assertEqual(marks.count("activityStart"), sent)
            self.say(pieces, 5000, 125, words=False)
            self.assertEqual(marks.count("activityStart"), sent + 1)  # the user goes at once

    def test_a_video_teaches_nothing_about_the_user(self):
        # Real: a cooking video came through three times as loud as the user, was taken for them, and then they were somebody else.
        for before in ([], [(1500, 121), (1500, 125)]):
            pieces = self.pieces(*before)
            known, playing = pieces.voice, [True]
            pieces.playing = lambda: playing[0]
            for _ in range(4):
                self.say(pieces, 5000, 260)
                self.assertEqual(pieces.others(pieces.count), bool(before))  # however loud it is
            playing[0] = False
            self.assertEqual(pieces.voice, known)
            for high in (121, 137):
                self.say(pieces, 1500, high)
                self.assertEqual((pieces.faint(), pieces.others(pieces.count)), (False, False), high)

    def test_the_user_speaks_up_and_higher_over_a_video(self):
        pieces = self.pieces((1500, 121), (1500, 121))
        pieces.playing = lambda: True
        for loudness, high in ((1600, 137), (2900, 142), (1700, 153)):
            self.say(pieces, loudness, high)
            self.assertEqual((pieces.faint(), pieces.others(pieces.count)), (False, False), high)

    def test_after_a_wrong_guess_it_doesnt_guess_again(self):
        pieces = self.pieces((6000, 120), (5000, 118))
        self.say(pieces, 2600, 170)
        self.assertTrue(pieces.others(pieces.count))
        pieces.mine_after_all()
        for loudness, high in ((6000, 120), (6000, 120), (3000, 170)):
            self.say(pieces, loudness, high)
        self.assertFalse(pieces.others(pieces.count))

    def test_other_voices_teach_nothing_about_the_user(self):
        pieces = self.pieces((6000, 120), (6000, 120))
        known, own = pieces.voice, list(pieces.mine)
        for _ in range(8):
            self.say(pieces, 2600, 170)
        self.assertEqual((pieces.voice, list(pieces.mine)), (known, own))
        self.assertTrue(pieces.faint())  # it was let down to them bit by bit, until they counted as the user

    def test_a_sound_before_the_first_words_is_not_how_loud_the_user_is(self):
        pieces = self.pieces()
        self.say(pieces, 900, 200, words=False, long=4)
        self.say(pieces, 6000, 120)
        self.assertGreater(pieces.voice, 2000)  # 5 times too little, and only a third more after each request
        self.assertEqual(pieces.worded, 1)

    def test_without_knowing_the_user_nobody_is_somebody_else(self):
        pieces = self.pieces()
        self.say(pieces, 2600, 170)
        self.assertEqual((pieces.faint(), pieces.others(1)), (False, False))

    def test_somebody_else_waits_until_the_step_is_done(self):
        marks, working = [], [False]
        pieces = self.pieces((6000, 120), (5000, 118), marks=marks, working=lambda: working[0])
        marks.clear()
        working[0] = True
        self.say(pieces, 2600, 170, words=False)
        self.assertEqual(marks, [])
        self.say(pieces, 5000, 120, words=False)
        self.assertEqual(marks, ["activityStart", "activityEnd"])  # the user goes at once

    def test_overtones_teach_nothing_about_how_high_they_speak(self):
        # Real: "open YouTube", the first thing they said, was 400, 400, 210, 137, 133, 400 and 129 Hz. With 210 as their voice every normal sentence was somebody else's.
        for heights, softer in (((400, 400, 210, 137, 133, 400, 129), False), ((133, 137, 137, 133, 129, 121, 400), True)):
            pieces = self.pieces()
            for sound in [QUIET] * 8 + [voice(6000, high) for high in heights] + [QUIET] * 8:
                pieces(sound)
                pieces.answered()
            pieces.words_came()
            self.assertGreater(pieces.voice, 2000)  # how loud they are is known all the same
            self.assertEqual(bool(pieces.mine), softer)
            self.say(pieces, 2600, 131, words=False)
            self.assertFalse(pieces.faint(), heights)
            self.say(pieces, 2600, 210, words=False)
            self.assertEqual(pieces.faint(), softer)  # once their voice is known, another one is told from it as before
        self.say(pieces, 5000, 133)
        self.assertAlmostEqual(sorted(pieces.mine)[len(pieces.mine) // 2], 133, delta=1)

    def test_the_rest_of_a_sentence_goes_straight_on(self):
        """Real: "Open", a breath of 0.3 s, "Roblox". The first half had begun a task, so the second one, just as soft, was listened to on the side first: 1.7 s."""
        after = mic.Pieces.BREATH
        for name, pause, loudness, high, playing, goes in (("the same", 3, 1500, 124, False, True), ("a bit softer", 3, 1250, 118, False, True), ("a longer breath", after - 2, 1500, 121, False, True),
                                                           ("much later", after + 4, 1500, 121, False, False), ("much softer", 3, 1000, 121, False, False),
                                                           ("another voice", 3, 1500, 170, False, False), ("a video", 3, 1500, 121, True, False)):
            with self.subTest(name):
                marks, asked, working = [], [], [False]
                pieces = self.pieces((6000, 120), (6000, 120), marks=marks, working=lambda: working[0])
                pieces.on_later = lambda number, sound: asked.append(number)
                for sound in [QUIET] * 20 + [voice(1600, 121)] * 5 + [QUIET] * pieces.REST:
                    pieces(sound)
                    pieces.answered()
                pieces.words_came()
                marks.clear()
                working[0], pieces.playing = True, lambda: playing
                for sound in [QUIET] * pause + [voice(loudness, high)] * 5 + [QUIET] * 8:
                    pieces(sound)
                    pieces.answered()
                self.assertEqual((marks, len(asked)), (["activityStart", "activityEnd"], 0) if goes else ([], 1))

    def test_only_one_rest_goes_straight_on(self):
        # A TV that got one sentence in while nothing was under way would get all the others in too, and Gemini drops its step for each.
        marks, working = [], [False]
        pieces = self.pieces((6000, 120), (6000, 120), marks=marks, working=lambda: working[0])
        pieces.on_later = lambda number, sound: None
        marks.clear()
        for n in range(4):
            for sound in [QUIET] * 3 + [voice(1500, 121)] * 5 + [QUIET] * pieces.REST:
                pieces(sound)
                pieces.answered()
            working[0] = True
        self.assertEqual(marks.count("activityStart"), 2)

    def test_it_was_them_after_all(self):
        pieces = self.pieces((6000, 120), (5000, 118))
        self.say(pieces, 2600, 170)
        pieces.mine_after_all()
        self.assertFalse(pieces.faint() or pieces.others(pieces.count))
        self.say(pieces, 2600, 170)
        self.assertFalse(pieces.faint())

    def test_how_high_a_voice_is(self):
        for high in (85, 110, 125, 145, 170, 210, 260):
            self.assertAlmostEqual(mic.tone(voice(4000, high))[1], high, delta=high * 0.05)
        self.assertEqual(mic.tone(QUIET), (0, 0))


class ItsNameAlone(Spoken):
    def words(self, *script, clearly):
        with patch.object(mic.Pieces, "clearly", return_value=clearly):
            (live,), events, steps = self.run_voice([said("Can you click on search?"), call("press", keys="1"), *script, call("done", reply="Done."), self.CLOSED])
        return live, [k["text"] for kind, k in events if kind == "heard"], steps

    def test_a_sound_written_down_as_its_name_is_left_out_of_a_task(self):
        # Real: "click on search", then a short soft sound. "urPal" was written down for it, and typed into the search.
        live, heard, _ = self.words(said("ur"), said("Pal"), clearly=False)
        self.assertEqual(heard, ["Can you click on search?"])
        told = [text for text in live.texts if "only a noise" in text]
        self.assertEqual(len(told), 1)
        self.assertIn("Can you click on search?", told[0])

    def test_its_name_said_clearly_counts(self):
        live, heard, _ = self.words(said(" urPal"), clearly=True)
        self.assertEqual(heard[-1], "Can you click on search? urPal")
        self.assertFalse([text for text in live.texts if "only a noise" in text])

    def test_other_words_are_never_left_out(self):
        live, heard, _ = self.words(said(" and type cats"), clearly=False)
        self.assertEqual(heard[-1], "Can you click on search? and type cats")


if __name__ == "__main__":
    unittest.main()
