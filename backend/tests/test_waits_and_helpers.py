"""Needless waits for notes, a helper that was given a file of this PC, a shape filled with another colour, and two things from a real voice session: what comes after a message is sent, and
"send it" said before the card was up."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import time
import unittest
from unittest.mock import patch

import agent
import agents
import desktop_apps
import foresight
import library
import live_mode
import small_ask
import test_foresight
import window_set
from test_fast_mode import WINDOW, FastSetup
from test_foresight import notes


def call(name, **args):
    return {"name": name, "args": args}


class NoNeedlessWait(test_foresight.ThoughtThrough):
    def made_anew(self, old):
        """Notes were told already, new ones are on their way, and another page comes up meanwhile."""
        ahead = self.done(self.ahead())
        ahead.take()
        self.took = 2
        ahead.ask(WINDOW, foresight.MISSING)
        ahead.job["said"] = {WINDOW: "Orders of Monday 4711 bolts 40 nuts 12 screws 80 for Harbour Works"}
        job = ahead.job
        self.judged = []
        with patch.object(foresight, "TURNED", 0), patch.object(window_set, "shot", return_value=(b"", 1, 1)), \
                patch.object(foresight, "words", return_value="Orders of Tuesday 5120 paint 3 brushes 9 rollers 2 for Mill Lane"), \
                patch.object(small_ask, "ask", side_effect=lambda words, *a, **k: self.judged.append(words) or {"old": old}):
            ahead._turned(job, WINDOW)
        return ahead, job

    def test_a_page_of_its_own_work_doesnt_throw_good_notes_away(self):
        """Real: its own new tab and the file it had saved were "another page", and "done" waited 27 and 10 s for notes that said the same."""
        ahead, job = self.made_anew(False)
        self.assertEqual(len(self.judged), 1)
        self.assertIs(ahead.job, job)
        self.assertFalse(job.get("dropped"))

    def test_notes_of_the_wrong_page_are_still_made_anew(self):
        ahead, job = self.made_anew(True)
        self.assertIsNot(ahead.job, job)
        self.assertTrue(job.get("dropped"))

    def waits(self, calls, job, playing=False, **seconds):
        ahead = self.done(self.ahead())
        ahead.take()
        ahead.job = {**ahead.job, "done": foresight.threading.Event(), "began": time.time(), "got": None, "told": False, **job}
        ahead.playing = playing
        began = time.time()
        with patch.multiple(foresight, **{"FIRST_WAIT": .9, "MOVE_WAIT": .9, "ALONE_WAIT": .2, "AGAIN_WAIT": .3, **seconds}), patch.object(small_ask, "ask", return_value={}):
            ahead.before(calls)
        return time.time() - began

    def test_done_waits_only_a_moment_for_notes_made_anew(self):
        self.assertLess(self.waits([call("done", reply="Filled in.")], {"beside": True}), .7)

    def test_done_still_waits_for_the_first_notes(self):
        self.assertGreater(self.waits([call("done", reply="Filled in.")], {"beside": False}), .8)

    def test_done_doesnt_wait_when_the_work_is_all_there(self):
        with patch.object(small_ask, "done_stands", return_value=True):
            self.assertLess(self.waits([call("done", reply="Filled in.")], {"beside": True}, AGAIN_WAIT=.9), .4)

    def test_no_long_wait_when_only_the_slow_models_are_left(self):
        self.assertLess(self.waits([call("type_text", text="milk")], {"beside": False, "alone": True}), .6)

    def test_a_game_waits_as_before(self):
        self.assertGreater(self.waits([call("press_keys", keys="up")], {"beside": False, "alone": True}, playing=True), .8)

    def test_it_knows_when_the_live_session_had_no_room(self):
        self.assertTrue(self.done(self.ahead()).job.get("alone") in (None, True))  # _live is never asked by a faked think
        with patch.object(foresight, "think", side_effect=lambda *a, live=None, **k: (live(), (notes(), "a model"))[1]):
            self.assertTrue(self.done(self.ahead()).job["alone"])
            with patch.object(foresight.Ahead, "_live", return_value=notes()):
                self.assertFalse(self.done(self.ahead()).job["alone"])


class AFileOfThisPc(unittest.TestCase):
    PARTS = [{"open": "https://a.example", "task": "read the opening hours"}, {"open": "https://b.example", "task": "read the prices"}]

    def split(self, task=None, request="", after=""):
        parts = [self.PARTS[0], dict(self.PARTS[1], **({"task": task} if task else {}))]
        with patch.object(live_mode, "is_browser", return_value=True):
            return bool(agents.parts_of({"parts": parts, "after": after, "after_in": "Notepad" if after else ""}, 7, request))

    def test_no_helper_gets_a_file_it_cant_write(self):
        for task in (r"read the prices, then open Notepad and save them to C:\\Users\\me\\prices.txt", r"Preise lesen und in Documents\\Laden\\preise.txt speichern", "价格保存到 D:/shop/a.txt",
                     r"write them to %USERPROFILE%\\prices.txt"):
            with self.subTest(task):
                self.assertFalse(self.split(task.replace("\\\\", "\\")))

    def test_web_addresses_are_no_files(self):
        for task in ("read the prices on https://b.example/c/d.txt", "compare 3/4 inch and 1/2 inch bolts", "read and/or note: the prices"):
            with self.subTest(task):
                self.assertTrue(self.split(task))

    def test_a_file_that_nobody_was_given(self):
        request = "compare both and save it to C:\\shop\\prices.txt"
        self.assertFalse(self.split(request=request))
        self.assertTrue(self.split(request=request, after="open Notepad and save both to C:\\shop\\prices.txt"))


class AfterItsSent(FastSetup):
    """Real: a sentence was dictated into a chat and sent, and something named in it was looked for as if it were a page, for 24 s."""

    def setUp(self):
        super().setUp()
        self.start(patch.object(small_ask, "has_spare", return_value=True))
        for name in ("known", "about"):
            self.start(patch.object(small_ask, name, side_effect=lambda *a, **k: {"one_thing": "the harbour report"}))
        self.start(patch.object(small_ask, "opened", return_value="another"))
        self.where = "Chat with Robin"
        self.start(patch.object(live_mode.Task, "title", side_effect=lambda: self.where))
        self.task = live_mode.Task("type in the chat that they should read the harbour report again", lambda *a, **k: None)
        self.task.hwnd, self.task.done = WINDOW, ["typed it"]

    def test_the_chat_it_went_into_is_the_right_one(self):
        self.task.sent_now = True
        self.assertEqual(self.task.another_one({}, wait=True), "")
        with patch.object(live_mode.Task, "wait", return_value={"ok": True}):
            self.task.act("wait", {})
        self.task.act("press_keys", {"keys": "not a key"})
        self.assertFalse(self.task.sent_now)
        self.assertEqual(self.task.another_one({}, wait=True), "")

    def test_another_page_later_is_still_checked(self):
        self.task.sent_in = WINDOW, self.where
        self.where = "Garden report"
        self.assertIn("Garden report", self.task.another_one({}, wait=True))

    def test_nothing_sent_is_checked_as_before(self):
        self.assertIn("Chat with Robin", self.task.another_one({}, wait=True))


class SaidBeforeTheCard(FastSetup):
    """Real: "Yes, send" came 2.6 s before the card, which then waited for it once more."""
    TYPED = "see you at five"

    def setUp(self):
        super().setUp()
        self.start(patch.object(library, "takes_a_spoken_yes", side_effect=lambda: self.by_voice))
        self.start(patch.object(live_mode.Task, "title", side_effect=lambda: self.where))
        self.asked, self.answer, self.by_voice, self.where = [], "yes", True, "Chat with Robin"
        self.start(patch.object(small_ask, "ask", side_effect=lambda words, *a, **k: self.asked.append(words) or {"send": self.answer}))
        self.task = live_mode.Task("type see you at five", lambda *a, **k: None)
        self.task.hwnd = WINDOW
        self.task.typed_at = time.time() - 3, (WINDOW, self.where), self.TYPED
        self.events = []
        agent.TASK.declined, agent.TASK.unknown_chat, agent.TASK.said_so = set(), False, self.task.said_to_send
        self.addCleanup(setattr, agent.TASK, "said_so", None)
        self.start(patch.object(agent, "APPROVAL_TIMEOUT", .05))

    def say(self, words="Yes, send.", ago=1):
        self.task.note_spoken(4, time.time() - ago, words)

    def card(self, question=None, action="keys", **more):
        return agent.ask_approval(action, "Press keys in Chat", "enter", question or f"Send \u201c{self.TYPED}\u201d? It goes into: Message.", lambda kind, **k: self.events.append(kind), confirm="Press", **more)

    def test_it_sends_without_asking_again(self):
        self.say()
        self.assertTrue(self.card())
        self.assertNotIn("approval", self.events)
        self.assertIn("Yes, send.", self.asked[0])

    def test_it_counts_once(self):
        self.say()
        self.assertTrue(self.card())
        self.assertFalse(self.card())
        self.assertIn("approval", self.events)

    def test_the_send_button_too(self):
        self.say("schick es ab")
        self.assertTrue(self.card(f"Send \u201c{self.TYPED}\u201d?", "click", final=False))

    def test_everything_else_still_gets_its_card(self):
        def elsewhere():
            self.where = "Chat with Kim"
        cases = {"nothing said": (lambda: None, {}), "said before it was typed": (lambda: self.say(ago=5), {}), "something else said": (lambda: (self.say("no, wait"), setattr(self, "answer", "no")), {}),
                 "nobody can say": (lambda: (self.say(), setattr(self, "answer", "unclear")), {}), "other words in the box": (self.say, {"question": "Send \u201csee you at five or so\u201d? It goes into: Message."}),
                 "only Enter": (self.say, {"question": "Press Enter? It may send what's typed."}), "a warning first": (self.say, {"question": f"Already sent. Send \u201c{self.TYPED}\u201d?"}),
                 "a warning": (self.say, {"always_ask": True}), "pays or deletes": (self.say, {"final": True}), "risky": (self.say, {"risk": "deletes"}), "a click that is for good": (self.say, {"action": "click"}),
                 "another window": (lambda: (self.say(), elsewhere()), {}), "only clicks count": (lambda: (self.say(), setattr(self, "by_voice", False)), {}),
                 "a chat nobody named": (lambda: (self.say(), setattr(agent.TASK, "unknown_chat", True)), {}), "still talking": (lambda: (self.say(), setattr(self.task, "talking", lambda: True)), {}),
                 "somebody else's box": (lambda: (self.say(), setattr(self.task, "others_told", ("Kim",))), {})}
        for name, (before, more) in cases.items():
            with self.subTest(name):
                self.answer, self.by_voice, self.where, self.events[:], self.task.spoken, self.task.others_told = "yes", True, "Chat with Robin", [], (), ()
                self.task.talking, agent.TASK.unknown_chat, agent.TASK.declined = (lambda: False), False, set()
                before()
                self.assertFalse(self.card(**more))
                self.assertIn("approval", self.events)


class AFilledShape(FastSetup):
    """Real: "Solid fill" gave an oval the colour of the shape before it, and nobody said so: the picked one had gone to its edge."""

    def test_it_is_told_which_colour_was_picked(self):
        task = live_mode.Task("draw it", lambda *a, **k: None)
        filled = "an area filled with red RGB(237, 28, 36)"
        with patch.object(live_mode.Task, "last_pick", side_effect=["click 'Red'", "click 'Indigo'", "click 'Indigo'", "click 'Oval'"]):
            told = [task.about_shape(filled) for _ in range(3)]
            self.assertIn("What you clicked last: click 'Red'", told[0])
            self.assertIn("What you clicked last: click 'Indigo'", told[1])
            self.assertEqual(told[2], "")  # said already
            self.assertEqual(task.about_shape("only a line in red RGB(237, 28, 36), not filled"), live_mode.ONLY_OUTLINE)
            self.assertEqual(task.about_shape("a text box"), "")


class AWindowThatIsGone(unittest.TestCase):
    """Real: Enter for a window that wasn't there went into the text box of the window in front."""

    def test_the_one_in_front_never_stands_for_it(self):
        with patch.object(desktop_apps.user32, "GetWindowThreadProcessId", return_value=0), patch.object(desktop_apps.user32, "GetGUIThreadInfo") as asked, \
                patch.object(desktop_apps.user32, "SendMessageTimeoutW") as sent:
            self.assertIsNone(desktop_apps.text_box(WINDOW))
            self.assertIsNone(desktop_apps.focused_in(WINDOW))
            self.assertFalse(desktop_apps.new_lines(WINDOW, 1))
        asked.assert_not_called()
        sent.assert_not_called()


if __name__ == "__main__":
    unittest.main()
