"""What the next request is told about the task that just ended: which window it was in, what was done there and which file came of it, also after Stop, an error and voice mode."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import live_mode
import mic
from test_fast_mode import FakeLive, FakeMic, FastSetup, call, control, quiet, said

FINISH, RUN = agent.finish, agent._run
NOTES = "shopping - Notepad"


class RightAfter(FastSetup):
    """One request after another, each in a session of its own, as they come in from the island."""

    def setUp(self):
        super().setUp()
        self.start(patch.object(agent, "finish", FINISH))
        for name in ("HISTORY", "UNTRIED"):
            self.start(patch.object(agent, name, []))
        if hasattr(agent, "DID"):
            self.start(patch.object(agent, "DID", []))
        self.start(patch.object(agent, "TOLD_AT", 0.0))
        self.start(patch.object(agent, "show_result_page"))
        self.start(patch.object(agent, "tidy_downloads", return_value=""))
        self.title = NOTES
        self.start(patch.object(live_mode.desktop_apps, "describe", side_effect=lambda hwnd: {"title": self.title, "app": "x"}))
        self.start(patch.object(agent, "type_in_window", return_value={"ok": True}))

    def ask(self, prompt, *script, does=None):
        """Sends it, with Gemini's side played by script. What Gemini was told at the start: its instructions and the first message."""
        told, lives = [], []

        def connect(*_, context="", **__):
            told.append(context)
            lives.append(FakeLive(script))
            return lives[-1]
        acts = patch.object(live_mode.Task, "act", lambda task, name, args: does(name, args)) if does else patch.object(live_mode, "RECENT", live_mode.RECENT)
        with patch.object(live_mode, "Live", side_effect=connect), acts:
            agent.run(prompt, quiet, fast=True)
        return told[0] + "\n" + "\n".join(lives[0].texts[:1])

    def works(self, name, args):
        return {"ok": True}

    def list_written(self):
        return self.ask("make a shopping list with milk and eggs", call("open_app", name="Notepad"), call("type_text", text="milk\neggs"), call("press", keys="ctrl+s"),
                        call("done", reply="Saved."), does=self.works)

    def test_the_next_request_knows_where_it_was_done_and_what_was_done(self):
        self.list_written()
        told = self.ask("make the first line bold", call("done", reply="It's bold.", did="in_words"), does=self.works)
        for words in ("[in shopping - Notepad]", "open app 'Notepad'", "milk eggs", "ctrl+s"):
            self.assertIn(words, told)

    def test_the_file_that_was_saved_is_told_with_its_place(self):
        def saves(name, args):
            if name == "press":
                self.task.was_there = {*self.task.was_there, r"C:\Users\x\Documents\list.txt"}
            return {"ok": True}
        first = live_mode.Task.__init__

        def begins(task, *a, **k):
            first(task, *a, **k)
            self.task = task
        with patch.object(live_mode.Task, "__init__", begins):
            self.ask("save the list", call("type_text", text="milk"), call("press", keys="ctrl+s"), call("done", reply="Saved."), does=saves)
        self.assertIn(r"C:\Users\x\Documents\list.txt", self.ask("send me that file", call("done", reply="Where to?", did="in_words"), does=self.works))

    def test_after_stop_it_knows_what_was_done_until_then(self):
        def stopped(name, args):
            if name == "press":
                raise agent.Stopped()
            return {"ok": True}
        self.ask("make a shopping list with milk and eggs", call("open_app", name="Notepad"), call("type_text", text="milk\neggs"), call("press", keys="ctrl+s"), does=stopped)
        told = self.ask("go on", call("done", reply="Done.", did="in_words"), does=self.works)
        self.assertIn("make a shopping list with milk and eggs", told)
        self.assertIn("milk eggs", told)
        self.assertIn("Stopped", told)

    def test_after_an_error_the_request_isnt_forgotten(self):
        def broken(name, args):
            if name == "press":
                raise ConnectionError("Gemini is busy")
            return {"ok": True}
        with self.assertRaises(ConnectionError):
            self.ask("make a shopping list with milk and eggs", call("type_text", text="milk\neggs"), call("press", keys="ctrl+s"), does=broken)
        told = self.ask("try that again", call("done", reply="Done.", did="in_words"), does=self.works)
        self.assertIn("make a shopping list with milk and eggs", told)
        self.assertIn("milk eggs", told)
        self.assertEqual(len(agent.HISTORY), 2)

    def test_after_thanks_the_task_before_it_is_still_told(self):
        self.list_written()
        with patch.object(agent, "gemini", return_value={"candidates": [{"content": {"parts": [{"text": "You're welcome!"}]}}]}):
            agent.run("thanks", quiet, fast=True)
        self.assertEqual(agent.HISTORY[-1], ("thanks", "You're welcome!"))
        told = self.ask("now make it bold", call("done", reply="Done.", did="in_words"), does=self.works).split("Just before this")[-1]
        self.assertIn("make a shopping list with milk and eggs", told)
        self.assertIn("milk eggs", told)

    def test_the_end_of_a_long_request_isnt_lost(self):
        long = "make a table of the planets with their size, their distance from the sun and how many moons they have, sorted from the biggest to the smallest, with a line under each group, " \
               "a short text about each of them below it, then the dwarf planets in the same way with the year in which each of them was found, and the names of the ones with rings written in the colour teal"
        self.ask(long, call("type_text", text="Jupiter"), call("done", reply="Done."), does=self.works)
        self.assertIn("colour teal", self.ask("use another colour for those", call("done", reply="Which?", did="in_words"), does=self.works))

    def test_a_question_answered_in_words_knows_it_too(self):
        self.list_written()
        asked = []

        def gemini(body, *_, **__):
            asked.append(str(body))
            return {"candidates": [{"content": {"parts": [{"text": "It's in Notepad."}]}}]}
        with patch.object(agent, "_run", RUN), patch.object(agent, "gemini", side_effect=gemini), patch.object(agent, "chrome_status", return_value=""):
            agent.run("where did you write it?", quiet)
        self.assertIn("milk eggs", asked[0])
        self.assertIn("[in shopping - Notepad]", asked[0])

    def test_an_answer_in_words_takes_over_nothing_from_the_task_before(self):
        self.list_written()
        self.ask("how many days does june have", call("done", reply="30 days.", did="in_words"), does=self.works)
        agent.clear()
        self.ask("how many days does june have", call("done", reply="30 days.", did="in_words"), does=self.works)
        self.assertNotIn("milk", self.ask("tell me how many july has", call("done", reply="31.", did="in_words"), does=self.works))

    def test_the_words_of_a_message_arent_told(self):
        # "message X" with no words must not get those of the message before it.
        self.title = "Chat"
        self.controls = [control("textbox", "Message", 400, 900)]
        with patch.object(agent, "press_keys", return_value={"ok": True}):
            self.ask("tell them something nice", call("type_text", text="You did a great job today", into="Message", enter=True), call("done", reply="Sent."))
        told = self.ask("message the next one", call("done", reply="What should it say?", did="in_words"), does=self.works)
        self.assertNotIn("great job", told)
        self.assertIn("its words left out", told)

    def test_the_words_of_a_message_arent_told_in_any_language(self):
        # The box says nothing that is known; the small model says that it's to write to somebody.
        with patch.object(live_mode.small_ask, "known", return_value={"writes_to": "Priya"}):
            self.ask("प्रिया को कुछ अच्छा लिखो", call("keyboard", steps=[{"text": "You did a great job today", "enter": True}]), call("done", reply="Sent."), does=self.works)
        self.assertNotIn("great job", self.ask("next one", call("done", reply="What?", did="in_words"), does=self.works))

    def test_a_secret_and_a_window_with_passwords_arent_told(self):
        self.ask("put my key in", call("type_text", text="AIzaSyA1234567890abcdefghijklmnopqrstuv"), call("done", reply="Done."), does=self.works)
        self.assertNotIn("AIzaSyA1234567890", self.ask("again", call("done", reply="Done.", did="in_words"), does=self.works))
        self.title = "my passwords - Notepad"
        self.ask("add the new one", call("type_text", text="hunter2 for the router"), call("done", reply="Added."), does=self.works)
        self.assertNotIn("hunter2", self.ask("again", call("done", reply="Done.", did="in_words"), does=self.works))

    def test_words_typed_before_go_into_a_message_only_when_that_is_meant(self):
        # "message Priya" with no words: those of the task before it are known now, and must not go out without a second look. Into a document they go at once.
        typed = []
        self.start(patch.object(agent, "type_in_window", side_effect=lambda where, text, *a, **k: typed.append(text) or {"ok": True}))
        self.ask("write something about the sea", call("type_text", text="The sea is calm tonight"), call("done", reply="Written."), does=self.works)
        self.title, self.controls = "Chat", [control("textbox", "Message Priya", 400, 900)]
        with patch.object(live_mode.Task, "not_for_this_box", return_value=""):
            self.ask("send a message to priya", call("type_text", text="The sea is calm tonight", into="Message Priya"), call("done", reply="What should it say?", did="in_words"))
            self.assertEqual(typed, [])
            again = call("type_text", text="The sea is calm tonight", into="Message Priya")
            self.ask("send that to priya", again, again, call("done", reply="It's written there."))
            self.assertEqual(typed, ["The sea is calm tonight"])
        self.title, self.controls = "Untitled - Notepad", []
        self.ask("write it here too", call("type_text", text="The sea is calm tonight"), call("done", reply="Written."))
        self.assertEqual(len(typed), 2)

    def test_only_so_much_is_told(self):
        for n in range(8):
            self.ask(f"write part {n}", *[call("type_text", text=f"{n}{m} " + "word " * 300) for m in range(12)], call("done", reply="Written."), does=self.works)
        self.assertLess(len(live_mode.recent_context()), 6000)
        self.assertLess(len(live_mode.with_last("make it bold")), 3000)

    def test_forgetting_the_conversation_forgets_what_was_done(self):
        self.list_written()
        agent.clear()
        self.assertNotIn("milk", self.ask("make it bold", call("done", reply="What?", did="in_words"), does=self.works))


    def talk(self, *scripts, stop_after=None):
        """Voice mode with one session after another; what each of them was told at its start."""
        told, waiting, checks = [], [FakeLive(script) for script in scripts], [0]

        def connect(*_, context="", **__):
            if not waiting:
                raise OSError("offline")
            told.append(context)
            return waiting.pop(0)

        def check():
            checks[0] += 1
            if stop_after and checks[0] > stop_after:
                raise agent.Stopped()
        with patch.object(live_mode, "Live", side_effect=connect), patch.object(mic, "Mic", side_effect=lambda on_sound: FakeMic(on_sound)), patch.object(live_mode, "REOPENS", 0), \
             patch.object(mic.Pieces, "UNHEARD", 0.05), patch.object(agent, "full_screen_app", return_value=False), patch.object(live_mode.Task, "act", lambda task, name, args: self.works(name, args)), \
             patch.object(agent, "check_stop", side_effect=check):
            agent.run(live_mode.VOICE_PROMPT, quiet, fast=True, voice=True)
        return told

    def test_a_spoken_task_is_told_to_the_next_request(self):
        self.talk([said("make a shopping list with milk and eggs"), call("type_text", text="milk\neggs"), call("done", reply="Written."), {"_closed": "1000 session over"}])
        told = self.ask("make it bold", call("done", reply="Done.", did="in_words"), does=self.works)
        self.assertIn("make a shopping list with milk and eggs", told)
        self.assertIn("type text 'milk eggs'", told)

    def test_a_spoken_task_isnt_forgotten_when_voice_is_turned_off_in_the_middle(self):
        self.talk([said("make a shopping list with milk and eggs"), call("type_text", text="milk\neggs")], stop_after=60)
        told = self.ask("go on with it", call("done", reply="Done.", did="in_words"), does=self.works)
        self.assertIn("make a shopping list with milk and eggs", told)
        self.assertIn("type text 'milk eggs'", told)


if __name__ == "__main__":
    unittest.main()
