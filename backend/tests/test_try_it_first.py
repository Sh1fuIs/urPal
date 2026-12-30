"""Issue 34: "call omar in whatsapp" got "I can't", though a call is a button like any other. "I can't", with nothing tried, is sent back to try, whichever way it's said and in any language,
and it isn't kept as an answer, which would be said again the next time. And an app that isn't on the PC is looked for twice, not for ever."""
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent  # noqa: E402
import live_mode  # noqa: E402
import small_ask  # noqa: E402
import test_voice  # noqa: E402
from test_fast_mode import FastSetup, call, quiet  # noqa: E402

CANT = {"English": "I can't make calls in WhatsApp.", "Spanish": "No puedo hacer llamadas en WhatsApp.", "Hindi": "मैं WhatsApp में कॉल नहीं कर सकता।", "Japanese": "WhatsAppで電話をかけることはできません。"}
DONE, KNOW = {"task": True, "to_know": False}, {"task": True, "to_know": True}


def aloud(words):
    return {"serverContent": {"outputTranscription": {"text": words}, "generationComplete": True}}


def cant(reply=CANT["English"], **marks):
    return call("done", **{"reply": reply, "missing": False, "undone": True, "seen": "nothing", "did": "cannot", **marks})


class Typed(FastSetup):
    CALLS = [call("open_app", name="WhatsApp"), call("click", name="Voice call"), call("done", reply="Calling Omar.", missing=False, undone=False, seen="nothing")]

    def setUp(self):
        super().setUp()
        self.start(patch.object(agent, "HISTORY", []))
        self.start(patch.object(agent, "UNTRIED", []))
        self.start(patch.object(live_mode.Task, "find_out", return_value=None))
        self.wants = {}
        self.start(patch.object(small_ask, "about", side_effect=lambda request, wait=True: {}))
        self.start(patch.object(small_ask, "known", side_effect=lambda request: self.wants))

    def answer(self, *script, asked="call omar in whatsapp"):
        """(what the user read, the steps done, how often "I can't" was sent back)"""
        steps = []
        self.finished.clear()
        with patch.object(live_mode.Task, "act", lambda task, name, args: steps.append(name) or {"ok": True}):
            live = self.fast(asked, script)
        back = [r["response"].get("error") or "" for a in live.answers for r in a] + [text for text in live.texts if "nothing was tried" in text]
        return self.finished[-1], steps, sum("nothing was tried for these words" in told or "nothing was done for this" in told for told in back)

    def test_the_issue(self):
        for language, words in CANT.items():
            self.assertEqual(self.answer(cant(words), *self.CALLS), ("Calling Omar.", ["open_app", "click"], 1), language)
        for marks in ({"missing": True, "undone": False, "did": "answered"}, {"undone": True, "did": "answered"}, {"undone": False}, {"undone": True, "did": None}):  # one mark is enough, whichever it is
            self.assertEqual(self.answer(cant(**marks), *self.CALLS), ("Calling Omar.", ["open_app", "click"], 1), marks)

    def test_it_is_sent_back_once_and_never_kept_as_an_answer(self):
        self.assertEqual(self.answer(cant(), cant("I really can't.")), ("I really can't.", [], 1))
        self.assertFalse(agent.TASK.tried)
        agent.remember("call omar in whatsapp", "I really can't.", tried=agent.TASK.tried)
        told = live_mode.recent_context()
        self.assertIn("call omar in whatsapp / You answered: (nothing was tried)", told)
        self.assertNotIn("I really can't", told)

    def test_what_was_tried_and_a_question_back_are_shown_at_once(self):
        tries = [call("open_app", name="WhatsApp"), call("click", name="Search"), call("press", keys="ctrl+f")]  # after fewer it's asked about another way (test_what_was_named)
        self.assertEqual(self.answer(*tries, cant("Omar isn't in WhatsApp.")), ("Omar isn't in WhatsApp.", ["open_app", "click", "press"], 0))
        self.assertTrue(agent.TASK.tried)
        self.assertEqual(self.answer(cant("Which Omar?")), ("Which Omar?", [], 0))
        self.assertEqual(self.answer(cant("It's Friday.", undone=False, did="answered"), asked="what day is it"), ("It's Friday.", [], 0))

    def test_said_out_loud_it_goes_by_what_they_want(self):
        self.wants = DONE
        for language, words in CANT.items():
            self.assertEqual(self.answer(aloud(words), aloud(words), *self.CALLS), ("Calling Omar.", ["open_app", "click"], 1), language)
        self.wants = KNOW  # an answer in words is what they wanted
        self.assertEqual(self.answer(aloud("Loki is still alive."), aloud("Loki is still alive."), asked="is loki still alive"), ("Loki is still alive.", [], 0))
        self.wants = {}  # not known yet: nobody waits for it
        self.assertEqual(self.answer(aloud(CANT["English"]), aloud(CANT["English"])), (CANT["English"], [], 0))

    def test_said_out_loud_and_then_nothing_more(self):
        with patch.object(live_mode, "SPOKEN_WAIT", 0.05):
            for wants, tried in ((DONE, False), (KNOW, True), ({}, True)):
                self.wants = wants
                self.assertEqual(self.answer(aloud("It is so."))[:2], ("It is so.", []))
                self.assertEqual(agent.TASK.tried, tried, wants)

    def test_gemini_has_to_say_whether_it_was_done(self):
        done = next(tool for tool in live_mode.TOOLS[0]["functionDeclarations"] if tool["name"] == "done")["parameters"]
        self.assertLessEqual({"undone", "did"}, set(done["required"]))
        self.assertLessEqual(set(done["required"]), set(done["properties"]))
        self.assertIn("to_know", small_ask.REQUEST["required"])
        self.assertEqual(small_ask.REQUEST["required"], small_ask.REQUEST["propertyOrdering"])

    def test_a_call_is_no_send(self):
        for name in ("Voice call", "Video call", "Call", "Start call", "Join"):  # the user asked for it, and as in 0.4.0 no card comes in between
            self.assertFalse(agent.risky_click(name), name)


class ByVoice(test_voice.Spoken):
    def test_the_issue(self):
        said = test_voice.said
        self.start(patch.object(live_mode.Task, "find_out", return_value=None))
        self.start(patch.object(small_ask, "about", side_effect=lambda request, wait=True: {}))
        self.start(patch.object(small_ask, "known", return_value=DONE))
        for first in ([cant()], [cant(CANT["Hindi"])], [aloud(CANT["English"]), aloud(CANT["English"])]):
            (live,), events, steps = self.run_voice([said("call omar in whatsapp"), *first, call("open_app", name="WhatsApp"), call("click", name="Voice call"), call("done", reply="Calling Omar."),
                                                     self.CLOSED])
            self.assertEqual(([name for name, _ in steps], self.said(events)[0]), (["open_app", "click"], "Calling Omar."), first)


class WhatIsKnownByNow(unittest.TestCase):
    def test_nobody_is_asked_and_nothing_is_waited_for(self):
        self.addCleanup(small_ask.ASKED.clear)
        small_ask.ASKED.clear()
        with patch.object(agent, "HISTORY", []), patch.object(small_ask.threading, "Thread") as asks:
            began = time.time()
            self.assertEqual(small_ask.known("call omar"), {})
            self.assertEqual(small_ask.known(""), {})
            small_ask.ASKED[small_ask.what_it_asks("call omar")] = {"done": small_ask.threading.Event(), "got": dict(DONE), "until": 0}
            self.assertEqual(small_ask.known(" call  omar "), DONE)
            self.assertFalse(asks.called)
            self.assertLess(time.time() - began, 0.2)


class AnAppThatIsNotThere(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: agent._apps_cache.__setitem__(slice(None), [0.0, []]))
        self.now, self.reads, self.later = 1000.0, 0, []

    def read(self):
        """Windows' list, on a PC that needs 1.4 s for it."""
        self.reads += 1
        self.now += 1.4
        if self.reads > 4:
            raise AssertionError("read over and over")
        return [{"Name": "Notepad", "AppID": "n"}] + (self.later if self.reads > 1 else [])

    def open(self, name, known=()):
        agent._apps_cache[:] = [self.now - 60, list(known)]
        with patch.object(agent, "_read_start_apps", side_effect=self.read), patch.object(agent.time, "time", side_effect=lambda: self.now), patch.object(agent, "warm_start_apps"), \
             patch.object(agent, "windows_now", return_value=set()), patch.object(agent.subprocess, "Popen") as started, patch.object(agent, "opened"), \
             patch.object(agent.answer_memory, "record_action"):
            return agent.open_app(name, quiet, "open it", wait=lambda *a, **k: None), started.called

    def test_it_is_looked_for_twice_and_then_said(self):
        result, started = self.open("TalkBox")
        self.assertEqual((result["ok"], result["error"], started), (False, "No installed app called TalkBox.", False))
        self.assertLessEqual(self.reads, 2)
        self.reads = 0
        self.assertFalse(self.open("TalkBox", [{"Name": "Notepad", "AppID": "n"}])[0]["ok"])
        self.assertEqual(self.reads, 1)

    def test_one_installed_a_moment_ago_is_found(self):
        self.reads, self.later = 1, [{"Name": "TalkBox", "AppID": "t"}]
        result, started = self.open("TalkBox", [{"Name": "Notepad", "AppID": "n"}])
        self.assertEqual((result["ok"], result["opened"], started, self.reads), (True, "TalkBox", True, 2))


if __name__ == "__main__":
    unittest.main()
