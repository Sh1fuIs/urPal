"""Cards answered out loud (card_ear.py): the send card, "Did you say this?" and the two agents' cards.
Run: python -m unittest discover -s tests"""
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import _isolate  # noqa: F401  (first: tests never touch the real urPal data)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent  # noqa: E402
import agents  # noqa: E402
import card_ear  # noqa: E402
import live_mode  # noqa: E402
import test_fast_mode as fast  # noqa: E402

mic, voice, QUIET = live_mode.mic, _isolate.voice, bytes(3200)
SPOKEN = [voice(5000)] * 3 + [QUIET] * 6


class CardSetup(unittest.TestCase):
    def setUp(self):
        for change in (patch.object(card_ear, "SEEN", 0), patch.object(agent, "stopping", return_value=None)):
            change.start()
            self.addCleanup(change.stop)
        agent.TASK.declined = set()
        self.addCleanup(agent.PENDING.clear)
        self.events = []

    def ask(self, title="Press keys in Chat", question="Send Hello to Priya?", confirm="Press", **more):
        """A send card that waits on a thread of its own, as a step does. [whether it was allowed], once it's answered."""
        allowed = []

        def step():
            agent.TASK.declined = set()
            allowed.append(agent.ask_on_card("keys", title, "enter", question, lambda kind, **k: self.events.append((kind, k)), confirm=confirm,
                                             always_ask=True, **more))
        self.step = threading.Thread(target=step, daemon=True)
        self.step.start()
        self.until(card_ear.waiting)
        return allowed

    def until(self, check, seconds=3):
        end = time.time() + seconds
        while not check() and time.time() < end:
            time.sleep(0.005)
        return check()


class TheMicrophoneAnswers(CardSetup):
    def ears(self, got):
        """(pieces, the Live session, what was asked) with a listener that understands `got`."""
        live, asked = fast.FakeLive([]), []

        def understand(sound, words, fields=None, thinking="low", every=False):
            asked.append((len(sound), words))
            if isinstance(got, Exception):
                raise got
            said = [{"talking_to": "assistant", **one} for one in (got if isinstance(got, list) else [got, got])]
            return said if every else said[-1]
        change = patch.object(agents, "understand", side_effect=understand)
        change.start()
        self.addCleanup(change.stop)
        answers = card_ear.Answers()
        pieces = answers.pieces = mic.Pieces(*answers.to(live))
        pieces.expecting = card_ear.expected
        return pieces, live, asked

    def say(self, pieces, sounds=SPOKEN):
        for sound in [QUIET] * 8 + sounds:
            pieces(sound)

    def test_a_spoken_yes_presses_the_button_and_never_reaches_the_task(self):
        allowed, (pieces, live, asked) = self.ask(), self.ears({"heard": "haan bhej do", "answer": "yes"})
        self.say(pieces)
        self.assertTrue(self.until(lambda: allowed))
        self.assertEqual(allowed, [True])
        self.assertEqual(live.sound, [])  # there it would count as more of the request, and the step could be done twice
        self.assertIn("Send Hello to Priya?", asked[0][1])
        self.assertEqual((pieces.count, pieces.unheard(), pieces.talking()), (0, False, False))  # nothing waits for words that never come

    def test_nobody_is_asked_to_write_an_answer_down(self):
        pieces, _, _ = self.ears({"heard": "yes", "answer": "yes"})
        self.say(pieces)  # the request; its words are still on their way when the card comes
        pieces.answered()
        allowed, wordless = self.ask(), []
        pieces.WORDLESS, pieces.on_wordless = 0, lambda number, sound: wordless.append(number)
        self.say(pieces, [voice(5000)] * 6 + [QUIET] * 6)
        self.assertTrue(self.until(lambda: allowed))
        time.sleep(0.05)
        self.assertEqual((wordless, pieces.count), ([], 1))

    def test_a_spoken_no_is_a_no(self):
        allowed, (pieces, live, _) = self.ask(), self.ears({"heard": "no", "answer": "no"})
        self.say(pieces)
        self.assertTrue(self.until(lambda: allowed))
        self.assertEqual((allowed, live.sound), ([False], []))

    def test_noise_and_talk_leave_the_card_up(self):
        for got in ({"heard": "", "answer": "yes"}, {"heard": "yes mom, coming", "answer": "nothing"}, {}, {"heard": "yes", "answer": "sure"}, ConnectionError("busy")):
            allowed, (pieces, live, asked) = self.ask(), self.ears(got)
            self.say(pieces)
            self.assertTrue(self.until(lambda: asked))
            time.sleep(0.05)
            self.assertEqual((allowed, live.sound), ([], []), got)
            self.assertTrue(card_ear.waiting())
            agent.let_go_of_cards()
            self.step.join(2)

    def lines(self):
        return [k["text"] for kind, k in self.events if kind == "approval_heard"]

    def test_words_that_cant_answer_it_are_shown_on_the_card(self):
        # Real: "Send" was misheard, and the card stayed up as if nobody had said anything.
        heard = lambda words, **more: {"heard": words, "answer": "nothing", **more}  # noqa: E731
        for got, shown in (([heard("sand"), heard("ascend")], "\u201csand\u201d"), ([heard("", talking_to="nobody"), heard("bhej")], "\u201cbhej\u201d"), (ConnectionError("busy"), "couldn't hear"),
                           ([heard("", talking_to="nobody")] * 2, None), ([heard("yes mom, coming", talking_to="somebody_else")] * 2, None)):  # the room, and talk that isn't for urPal
            self.events.clear()
            allowed, (pieces, live, asked) = self.ask(), self.ears(got)
            self.say(pieces)
            self.assertTrue(self.until(lambda: asked))
            self.until(self.lines, 0.3 if shown else 0.05)
            self.assertEqual((allowed, live.sound, len(self.lines())), ([], [], int(bool(shown))), got)
            if shown:
                self.assertIn(shown, self.lines()[0])
            agent.let_go_of_cards()
            self.step.join(2)

    def test_a_yes_that_doesnt_count_says_why(self):
        yes = {"heard": "yes", "answer": "yes"}
        self.ask(risk="Deletes files or settings")
        pieces, _, _ = self.ears(yes)
        self.say(pieces)
        self.assertTrue(self.until(self.lines))
        self.assertIn("click", self.lines()[0])
        self.assertIn("very soft", card_ear.no_answer("yes", "yes", {}, True))

    def test_the_page_shows_it(self):
        root = Path(__file__).resolve().parents[2] / "frontend/project"
        self.assertIn("approval.heard ?", (root / "components/jarvis/approval-bubble.tsx").read_text(encoding="utf-8"))
        self.assertIn("'approval_heard'", (root / "lib/jarvis/use-jarvis.ts").read_text(encoding="utf-8"))
        # What agent.by_voice() says about a card was dropped on the way to it: with voice on, the card named its keys and never that a yes or no will do.
        self.assertIn("voice: event.voice", (root / "lib/jarvis/use-jarvis.ts").read_text(encoding="utf-8"))

    def test_a_risky_card_needs_a_click_for_yes_but_takes_a_no(self):
        allowed, (pieces, _, asked) = self.ask(risk="Deletes files or settings"), self.ears({"heard": "yes", "answer": "yes"})
        self.say(pieces)
        self.assertTrue(self.until(lambda: asked))
        time.sleep(0.05)
        self.assertEqual(allowed, [])
        agents.understand.side_effect = lambda *a, **k: [{"heard": "no", "talking_to": "assistant", "answer": "no"}] * 2
        self.say(pieces)
        self.assertTrue(self.until(lambda: allowed))
        self.assertEqual(allowed, [False])

    def test_paying_and_deleting_need_a_click_for_yes(self):
        # The README said so, and a spoken yes was enough. Every card for a click, whatever the button is called and in any language, unless it's known to only send.
        for action, more in (("click", {}), ("keys", {"final": True}), ("files", {"final": True})):
            with self.subTest(action=action):
                self.events.clear()
                allowed = []
                step = threading.Thread(target=lambda: allowed.append(agent.ask_approval(  # noqa: B023
                    action, "Klicken in Shop", "Bestellen", "Bestellen?", lambda kind, **k: self.events.append((kind, k)), always_ask=True, **more)), daemon=True)  # noqa: B023
                step.start()
                self.until(card_ear.waiting)
                shown = next(card for kind, card in self.events if kind == "approval")
                self.assertTrue(shown["final"])  # the page says so, and lets its shortcut go
                pieces, _, _ = self.ears({"heard": "yes", "answer": "yes"})
                self.say(pieces)
                self.assertTrue(self.until(self.lines))
                self.assertIn("click", self.lines()[0])
                self.assertEqual(allowed, [])
                agent.decide(shown["id"], "run")
                step.join(3)
                self.assertEqual(allowed, [True])

    def test_a_simple_card_still_takes_a_spoken_yes(self):
        allowed, (pieces, _, _) = self.ask(), self.ears({"heard": "yes", "answer": "yes"})
        self.assertNotIn("final", next(card for kind, card in self.events if kind == "approval"))
        self.say(pieces)
        self.assertTrue(self.until(lambda: allowed))
        self.assertEqual(allowed, [True])

    def test_sending_takes_a_spoken_yes(self):
        # The user's own wish: saying "send" is how they send. In the apps, in Chrome, by key and by button.
        for action, more in (("whatsapp", {}), ("gmail", {}), ("attach", {}), ("click", {"final": False})):
            with self.subTest(action=action):
                self.events.clear()
                allowed = []
                threading.Thread(target=lambda: allowed.append(agent.ask_approval(  # noqa: B023
                    action, "Message to Priya", "Hello", "Send this?", lambda kind, **k: self.events.append((kind, k)), confirm="Send", always_ask=True, **more)), daemon=True).start()  # noqa: B023
                self.until(card_ear.waiting)
                pieces, _, _ = self.ears({"heard": "send", "answer": "yes"})
                self.say(pieces)
                self.assertTrue(self.until(lambda: allowed))  # noqa: B023
                self.assertEqual(allowed, [True])

    def test_which_buttons_only_send(self):
        for name, known, sends in (("Send", False, True), ("Post", False, True), ("Reply all", False, True), ("Senden", True, True), ("Senden", False, False), ("Send money", True, False),
                                   ("Send \u20b9500", True, False), ("Send payment", False, False), ("Delete", True, False), ("Pay now", True, False), ("Place order", False, False),
                                   ("Confirm and send", True, False), ("", False, False),
                                   ("Install it", False, True), ("Uninstall", False, False), ("Accept and install", False, False), ("Buy and install", False, False)):
            with self.subTest(name=name, known=known):
                self.assertEqual(agent.only_sends(name, known), sends)

    def test_which_keys_need_a_click(self):
        for keys, more, final in (("enter", {}, False), ("ctrl+enter", {}, False), ("enter", {"final": True}, True), ("shift+delete", {}, True), ("alt+f4", {}, False), ("ctrl+d", {"final": True}, True)):
            with self.subTest(keys=keys), patch.object(agent, "target_window", return_value=(1, None)), patch.object(agent, "show_buddy"), patch.object(agent, "clicking_streak", return_value=None), \
                    patch.object(agent, "is_save_dialog", return_value=False), patch.object(agent, "final_hold", return_value=(None, "")), patch.object(agent.desktop_keys, "title", return_value="Chat"), \
                    patch.object(agent.desktop_keys, "program", return_value="chat.exe"), patch.object(agent, "ask_approval", return_value=False) as asked:
                agent.press_keys("Chat", keys, "", lambda *a, **k: None, "", **more)
                self.assertEqual(asked.call_args.kwargs["final"], final)

    def test_deleting_a_file_needs_a_click_and_an_edit_doesnt(self):
        for action, final in (("delete", True), ("edit", False)):
            with self.subTest(action=action), patch.object(agent.file_changes, "plan", return_value=[{"action": action}]), patch.object(agent, "no_card_needed", return_value=False), \
                    patch.object(agent.file_changes, "summary", return_value=""), patch.object(agent.file_changes, "for_sheet", return_value=[]), patch.object(agent, "ask_approval", return_value=False) as asked:
                agent.change_files([{}], "", lambda *a, **k: None, "")
                self.assertEqual(asked.call_args.kwargs["final"], final)

    def test_the_page_lets_no_shortcut_say_yes_to_it(self):
        root = Path(__file__).resolve().parents[2] / "frontend/project"
        self.assertIn("final: event.final", (root / "lib/jarvis/use-jarvis.ts").read_text(encoding="utf-8"))
        self.assertIn("useApprovalKeys(armed && !decided && !sending, clickOnly", (root / "components/jarvis/approval-bubble.tsx").read_text(encoding="utf-8"))

    def test_only_a_click_says_yes_when_the_user_wants_it_so(self):
        # The switch in the main window: a spoken yes counts for no card then, and the card says so. A spoken no still does.
        with patch.object(card_ear.library, "prefs", return_value={"urpal-voice-yes": "off"}):
            allowed = self.ask()
            shown = next(card for kind, card in self.events if kind == "approval")
            pieces, live, asked = self.ears({"heard": "yes", "answer": "yes"})
            self.say(pieces)
            self.assertTrue(self.until(self.lines))
            self.assertIn("click", self.lines()[0])
            self.assertEqual(allowed, [])
            agent.decide(shown["id"], "run")
            self.step.join(3)
            self.assertEqual(allowed, [True])

    def test_a_spoken_no_counts_all_the_same(self):
        with patch.object(card_ear.library, "prefs", return_value={"urpal-voice-yes": "off"}):
            allowed = self.ask()
            pieces, live, asked = self.ears({"heard": "no", "answer": "no"})
            self.say(pieces)
            self.step.join(3)
            self.assertEqual(allowed, [False])

    def test_the_card_says_whether_it_can_be_answered_out_loud(self):
        with patch.object(agent, "VOICE_ON") as listening:
            listening.is_set.return_value = True
            self.assertEqual(agent.by_voice(), {"voice": True})
            with patch.object(agent.library, "prefs", return_value={"urpal-voice-yes": "off"}):
                self.assertEqual(agent.by_voice(), {"voice": True, "click": True})
            listening.is_set.return_value = False
            self.assertEqual(agent.by_voice(), {})

    def test_a_yes_takes_both_listeners(self):
        # Real Gemini, asked once: nothing but a fan was "enter", yes (it had read that word on the card), and "Yes Mom, I'm coming" was a yes too.
        yes = {"heard": "yes", "answer": "yes"}
        for got, taken in (([yes, {"heard": "", "answer": "nothing"}], False), ([yes, {**yes, "talking_to": "somebody_else"}], False), ([yes, yes], True),
                           ([yes, {"heard": "", "answer": "yes"}], False)):
            allowed, (pieces, _, asked) = self.ask(), self.ears(got)
            self.say(pieces)
            self.assertTrue(self.until(lambda: asked))
            time.sleep(0.05)
            self.assertEqual(allowed, [True] if taken else [], got)
            self.assertNotIn("enter", asked[0][1])
            agent.let_go_of_cards()
            self.step.join(2)

    def test_reading_the_button_out_loud_sends(self):
        # Real: the button says Press, "press" was heard well by both ("press", "Press keys"), and as something else it took the card away unsent.
        allowed, (pieces, live, _) = self.ask(question=live_mode.send_words({"name": "Prompt"}, "check the log")), self.ears(
            [{"heard": "press", "answer": "something_else"}, {"heard": "Press keys", "answer": "something_else"}])
        self.say(pieces)
        self.assertTrue(self.until(lambda: allowed))
        self.assertEqual((allowed, live.sound), ([True], []))

    def test_reading_the_button_of_a_card_that_deletes_never_deletes(self):
        allowed, (pieces, _, asked) = self.ask("Delete by dragging in Files", "This drops it in the bin: a.txt.", "Delete"), self.ears({"heard": "Delete", "answer": "something_else"})
        self.say(pieces)
        self.assertTrue(self.until(lambda: asked))
        time.sleep(0.05)
        self.assertNotIn(True, allowed)

    def test_what_counts_as_reading_the_button(self):
        other = lambda heard, **more: {"heard": heard, "answer": "something_else", "talking_to": "assistant", **more}  # noqa: E731
        sends = {"title": "Press keys in Chat", "explanation": live_mode.send_words({"name": "Prompt"}, "check the log"), "confirm": "Press"}
        for card, got, answer in (
                (sends, [other("press"), other("press")], "yes"), (sends, [other("Send"), other("send.")], "yes"), (sends, [other("Press!"), other("yes", answer="yes")], "yes"),
                ({**sends, "explanation": live_mode.send_words(None)}, [other("press")] * 2, "yes"),       # "It may send what's typed."
                (sends, [other("press"), other("", answer="nothing")], "nothing"),                         # only one of them heard it
                (sends, [other("press"), other("press", talking_to="somebody_else")], "nothing"),
                (sends, [other("send"), other("said", answer="nothing")], "nothing"),                      # a word like it is no yes
                (sends, [other("Press keys")] * 2, "something_else"),                                      # the title's words, and nobody heard the button itself
                (sends, [other("press"), other("Yes, and press the other one")], "something_else"),        # they want more than that
                (sends, [other("press it on Friday")] * 2, "something_else"),
                # A card that warns, pays, deletes or runs something is answered as before.
                ({**sends, "explanation": "You sent this already. " + sends["explanation"]}, [other("press")] * 2, "something_else"),
                ({**sends, "title": "Click in Shop", "explanation": "Click Place order?", "confirm": "Click"}, [other("click")] * 2, "something_else"),
                ({**sends, "title": "Delete by dragging in Files", "explanation": "This drops it in the bin: a.txt.", "confirm": "Delete"}, [other("Delete")] * 2, "something_else"),
                ({**sends, "risk": "Deletes files"}, [other("press")] * 2, "something_else")):
            with self.subTest(card=card["explanation"], got=[one["heard"] for one in got]), patch.object(agents, "understand", return_value=got) as asked:
                self.assertEqual(card_ear.meant(b"", card)[0], answer)
                self.assertNotIn("button", asked.call_args[0][1])                                          # they aren't told its words: one that was heard "enter" in a fan

    def test_one_listener_alone_is_asked_again_before_its_yes_counts(self):
        yes = {"heard": "yes", "answer": "yes"}
        allowed, (pieces, _, asked) = self.ask(), self.ears([yes])  # the other model is busy, both times
        self.say(pieces)
        self.assertTrue(self.until(lambda: allowed))
        self.assertEqual((allowed, len(asked)), ([True], 2))

    def test_a_yes_from_a_tv_is_not_the_users(self):
        allowed, (pieces, _, asked) = self.ask(), self.ears({"heard": "yes", "answer": "yes"})
        pieces.voice = 20000  # how loud the user speaks
        self.say(pieces, [voice(2500)] * 5 + [QUIET] * 6)
        self.assertTrue(self.until(lambda: asked))
        time.sleep(0.05)
        self.assertEqual(allowed, [])

    def test_something_else_takes_the_card_away_and_goes_to_gemini(self):
        allowed, (pieces, live, _) = self.ask(), self.ears({"heard": "no, say tomorrow instead", "answer": "something_else"})
        self.say(pieces)
        self.assertTrue(self.until(lambda: "activityEnd" in live.sound))
        self.assertEqual(allowed, [False])
        self.assertEqual((live.sound[0], live.sound[-1]), ("activityStart", "activityEnd"))
        self.assertGreater(len(live.sound), 8)  # the whole sound, not a word of it lost
        self.assertEqual(pieces.count, 1)

    def test_without_a_card_everything_goes_to_gemini_as_before(self):
        pieces, live, asked = self.ears({"heard": "yes", "answer": "yes"})
        self.say(pieces)
        self.assertEqual((live.sound[0], live.sound[-1], asked), ("activityStart", "activityEnd", []))

    def test_what_was_begun_before_the_card_is_no_answer_to_it(self):
        pieces, live, asked = self.ears({"heard": "yes", "answer": "yes"})
        self.say(pieces, SPOKEN[:3])
        allowed = self.ask()
        for sound in SPOKEN[3:]:
            pieces(sound)
        self.assertEqual((live.sound[-1], asked, allowed), ("activityEnd", [], []))

    def test_a_step_that_waits_for_the_card_does_not_hold_the_answer_back(self):
        # While a step goes on, what's said next waits for its end; the step waits for the card, and the card for the user.
        pieces, live, asked = self.ears({"heard": "yes", "answer": "yes"})
        pieces.busy, pieces.deciding, allowed = lambda: True, time.time(), self.ask()
        self.say(pieces)
        self.assertTrue(self.until(lambda: allowed))
        self.assertEqual(allowed, [True])

    def test_one_short_soft_word_is_enough_for_a_card_only(self):
        # Real: a word of 0.3 s, 1.3 to 2.3 times the fan, was left out while the send card was up; two seconds later they clicked.
        import test_voice
        fan = test_voice.SoftWords.FAN
        for up, loudness, heard in ((True, 1300, True), (False, 1300, False), (False, 1700, True)):  # "play", twice the fan, is heard without a card too
            began, clock = [], [1000.0]
            with patch.object(mic, "time", SimpleNamespace(time=lambda: clock[0], sleep=time.sleep)):
                pieces = mic.Pieces(lambda sound: None, lambda what: began.append(what))
                pieces.expecting = lambda: up
                for n, sound in enumerate(fan * 2 + [test_voice.SoftWords.over(None, piece, loudness) for piece in fan[:2]] + fan[:12]):
                    clock[0] += 0.1
                    if n == 80:
                        began.clear()
                    pieces(sound)
                    pieces.answered()
            self.assertEqual("activityStart" in began, heard, (up, loudness))


    def test_a_slow_second_model_is_not_waited_for(self):
        # Real: a "yes" took 7.8 s, 6 of them for a model that never answered.
        import io
        import json

        def ask(request, timeout=0):
            if agents.HEARERS[1] in request.full_url:
                time.sleep(2)
            return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [{"text": '{"answer": "yes"}'}]}}]}).encode())
        with patch.object(agents.urllib.request, "urlopen", side_effect=ask), patch.object(agents, "OTHER_WAIT", 0.1), patch.object(agents.library, "count_request"):
            began = time.time()
            self.assertEqual(agents.understand(QUIET, "?", card_ear.ANSWER, every=True), [{"answer": "yes"}])
            self.assertLess(time.time() - began, 1)


class TheCardSaysSo(CardSetup):
    def test_only_while_voice_mode_listens(self):
        for on in (True, False):
            self.events.clear()
            agent.VOICE_ON.set() if on else agent.VOICE_ON.clear()
            self.ask()
            agent.let_go_of_cards()
            self.step.join(2)
            (card,) = [k for kind, k in self.events if kind == "approval"]
            self.assertEqual(card.get("voice", False), on)
        page = (Path(__file__).resolve().parents[2] / "frontend/project/components/jarvis/approval-bubble.tsx").read_text(encoding="utf-8")
        self.assertIn("You can just say yes or no", page)
        self.assertIn("Risky: approve with a click, or say no", page)

    def test_voice_mode_turns_it_on_and_off(self):
        import test_voice
        case = test_voice.Spoken()
        case.setUp()
        self.addCleanup(case.doCleanups)
        seen = []
        case.run_voice([fast.said("press the first"), fast.call("press", keys="1"), fast.call("done", reply="Pressed."), case.CLOSED],
                       acted=lambda name, args: seen.append(agent.VOICE_ON.is_set()) or {"ok": True})
        self.assertEqual((seen, agent.VOICE_ON.is_set()), ([True], False))


class TheAgentsCards(CardSetup):
    def test_an_answer_is_not_taken_for_a_change_of_the_work(self):
        heard = []
        crew = SimpleNamespace(situation=lambda: "", heard=heard.append, all_say=lambda text: None, stopped=threading.Event())
        for answer, told in (("yes", 0), ("no", 0), ("nothing", 0), ("something_else", 1)):
            heard.clear()
            allowed, asked = self.ask(), []

            def understand(sound, words, fields=None, thinking="low", every=False):
                asked.append(fields)
                return [{"heard": "words", "talking_to": "assistant", "answer": answer}] * 2 if every else {"heard": "words", "kind": "change"}
            with patch.object(agents, "understand", side_effect=understand):
                ears = agents.Ears(crew, mic.Pieces(lambda sound: None, lambda what: None))
                for sound in [QUIET] * 8 + [voice(5000)] * 5 + [QUIET] * 10:
                    ears.hear(sound)
                self.until(lambda: len(asked) >= 1 + told and not ears.busy and ears.said.empty())
                time.sleep(0.03)
                ears.close()
            self.assertEqual(len(heard), told, answer)
            self.assertEqual(self.until(lambda: allowed, 0.3), {"yes": [True], "no": [False]}.get(answer, []))
            agent.let_go_of_cards()
            self.step.join(2)


if __name__ == "__main__":
    unittest.main()
