"""An OK, a "sent already" and what was asked for belong to one message, one person and one request. By voice a session holds many of them."""
import contextlib
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps
import live_mode
from test_fast_mode import WINDOW, FakeLive, FastSetup, call, quiet


def thing(kind, name, rect, value="", **more):
    return {"kind": kind, "name": name, "value": value, "password": False, "enabled": True, "rect": rect, "x": (rect[0] + rect[2]) // 2, "y": (rect[1] + rect[3]) // 2, **more}


class Clicks(unittest.TestCase):
    """agent.click_in_window with everything on the screen made up: which clicks happen, and which of them ask first."""

    def session(self, *steps, window="Chat"):
        """steps: ("type", words), ("next",) another request, ("click" or "fails", button, more of click_in_window's own fields). For each click: (it happened, cards)."""
        agent.new_task("voice")
        said, asked = [], []
        with contextlib.ExitStack() as all_of:
            for where, name, back in ((agent, "target_window", (WINDOW, None)), (agent.desktop_keys, "title", window), (agent.desktop_keys, "program", "chat.exe"),
                                      (agent, "confirms_loss", False), (agent, "dialog_question", ""), (agent, "show_buddy", None), (agent, "window_sample", b""), (agent, "spot_look", b""),
                                      (agent, "on_show", False), (agent, "clicking_streak", None), (agent, "same_spot", None), (desktop_apps, "screen_point", (1, 1)),
                                      (agent.answer_memory, "record_action", None), (agent.chrome_agents, "press_at", None)):
                all_of.enter_context(patch.object(where, name, return_value=back))
            all_of.enter_context(patch.object(agent, "with_screenshot", side_effect=lambda hwnd, result, *a, **k: result))
            all_of.enter_context(patch.object(agent, "ask_approval", side_effect=lambda *a, **k: asked.append(a[3]) or True))
            for what, *rest in steps:
                if what == "next":
                    agent.next_request()
                elif what == "type":
                    agent.TASK.typed = [*(agent.TASK.typed or []), rest[0]]
                    agent.went_on(window.casefold())
                else:
                    asked.clear()
                    button, more, works = rest[0], rest[1] if len(rest) > 1 else {}, what == "click"
                    with patch.object(agent, "press_in", return_value=button if works else None), \
                            patch.object(desktop_apps, "click", return_value={"ok": works, "error": "something is in the way"}):
                        result = agent.click_in_window(window, 500, 500, button, False, quiet, "p", **{"kind": "button", **more})
                    said.append((bool(result.get("ok")), len(asked)))
        return said


class AnOkIsForOneMessage(Clicks):
    def test_the_next_request_asks_again(self):
        self.assertEqual(self.session(("type", "ok"), ("fails", "Send"), ("next",), ("type", "I quit"), ("click", "Send")), [(False, 1), (True, 1)])
        self.assertEqual(self.session(("fails", "Delete chat"), ("next",), ("click", "Delete chat")), [(False, 1), (True, 1)])

    def test_other_words_ask_again_in_the_same_request(self):
        self.assertEqual(self.session(("type", "ok"), ("fails", "Send", {"words": "ok"}), ("click", "Send", {"words": "ok, I quit"})), [(False, 1), (True, 1)])
        self.assertEqual(self.session(("type", "ok"), ("fails", "Send"), ("type", "I quit"), ("click", "Send")), [(False, 1), (True, 1)])

    def test_somebody_else_asks_again(self):
        mom, dad = {"words": "ok", "to": "Message to Mom"}, {"words": "ok", "to": "Message to Dad"}
        self.assertEqual(self.session(("type", "ok"), ("fails", "Send", mom), ("click", "Send", dad)), [(False, 1), (True, 1)])
        # An app whose box doesn't say who it goes to: another chat was picked in between.
        self.assertEqual(self.session(("type", "ok"), ("fails", "Send"), ("click", "Dad", {"kind": "listitem"}), ("click", "Send")), [(False, 1), (True, 0), (True, 1)])

    def test_another_file_asks_again(self):
        self.assertEqual(self.session(("fails", "Delete"), ("click", "b.txt", {"kind": "listitem"}), ("click", "Delete")), [(False, 1), (True, 0), (True, 1)])

    def test_the_same_one_isnt_asked_about_twice(self):
        self.assertEqual(self.session(("type", "ok"), ("fails", "Send"), ("click", "Close this tip"), ("click", "Send")), [(False, 1), (True, 0), (True, 0)])


class SentAlready(Clicks):
    def test_the_same_words_to_somebody_else(self):
        for more in ({}, {"words": "ok", "to": "Type a message"}):
            self.assertEqual(self.session(("type", "ok"), ("click", "Send", more), ("next",), ("type", "ok"), ("click", "Send", more)), [(True, 1), (True, 1)])

    def test_to_two_people_in_one_request(self):
        mom, dad = {"words": "ok", "to": "Message to Mom"}, {"words": "ok", "to": "Message to Dad"}
        self.assertEqual(self.session(("type", "ok"), ("click", "Send", mom), ("type", "ok"), ("click", "Send", dad)), [(True, 1), (True, 1)])
        self.assertEqual(self.session(("type", "ok"), ("click", "Send", mom), ("type", "ok"), ("click", "Send", mom)), [(True, 1), (False, 0)])  # never twice to one

    def test_never_pressed_twice(self):
        self.assertEqual(self.session(("type", "ok"), ("click", "Send"), ("click", "Send")), [(True, 1), (False, 0)])
        self.assertEqual(self.session(("type", "ok"), ("click", "the Send button", {"kind": ""}), ("click", "Send", {"kind": ""})), [(True, 1), (False, 0)])  # as seen, not as listed

    def test_the_question_after_it_is_another_button(self):
        self.assertEqual(self.session(("type", "ok"), ("click", "Send"), ("click", "Send without a subject")), [(True, 1), (True, 1)])

    def test_rename_one_then_delete_two(self):
        row = {"kind": "listitem"}
        self.assertEqual(self.session(("type", "new name.txt"), ("click", "b.txt", row), ("click", "Delete"), ("click", "c.txt", row), ("click", "Delete")),
                         [(True, 0), (True, 1), (True, 0), (True, 1)])

    def test_what_was_typed_stays_for_now_send_it(self):
        agent.new_task("voice")
        agent.TASK.typed = ["hello"]
        agent.next_request()
        self.assertEqual(agent.TASK.typed, ["hello"])


class WhoItGoesTo(FastSetup):
    def test_the_box_says_it(self):
        self.start(patch.object(agent, "TASK", SimpleNamespace(typed=["ok"])))
        for where, name, back in ((desktop_apps, "screen_point", (1, 1)), (live_mode.Task, "off_limits", ""), (agent, "confirms_loss", False), (live_mode.Task, "title", "Chat")):
            self.start(patch.object(where, name, return_value=back))
        send, box = thing("button", "Send", (720, 600, 780, 640)), thing("textbox", "Message to Priya", (100, 600, 700, 640), "ok")
        task, given = live_mode.Task("say ok to Priya", quiet), []
        task.hwnd, task.marks, self.controls = WINDOW, [{1: send, 2: box}], [send, box]
        with patch.object(agent, "click_in_window", side_effect=lambda *a, **k: given.append(k) or {"ok": True}):
            for moved in ("", "a tip over it"):
                with patch.object(live_mode.Task, "moved_away", return_value=moved):
                    task.click("Chat", {"mark": 1, "name": "Send"})
        self.assertEqual([(k["words"], k["to"]) for k in given], [("ok", "Message to Priya")] * 2)

    def test_a_final_button_found_by_its_name_only(self):
        """Not in Gemini's list any more, but in the window: what it said about it was dropped on the way."""
        self.start(patch.object(live_mode.Task, "off_limits", return_value=""))
        self.controls, given = [thing("button", "Enviar", (720, 600, 780, 640))], []
        task = live_mode.Task("say ok to Priya", quiet)
        task.hwnd = WINDOW
        with patch.object(agent, "click_in_window", side_effect=lambda *a, **k: given.append(k) or {"ok": True}), patch.object(live_mode.Task, "by_shortcut", return_value=None) as keys:
            task.click("Chat", {"name": "Enviar", "final": True})
        self.assertTrue(given[0]["says_final"])
        keys.assert_not_called()


class TheRequestItself(FastSetup):
    def test_every_check_knows_what_was_said(self):
        agent.new_task("")
        task = live_mode.Task("", quiet)
        self.assertFalse(agent.wants_download())
        task.prompt = "download the invoice for October"
        self.assertTrue(agent.wants_download())
        task.prompt = "now close it"
        self.assertFalse(agent.wants_download())

    def test_what_was_told_once_may_be_told_again(self):
        task = live_mode.Task("a", quiet)
        for name in ("drafts_told", "switches_told", "hours_told", "back_told", "missed", "repeat_told"):
            getattr(task, name).add("x")
        task.worked_spots.append("x")
        task.start_over()
        self.assertEqual([getattr(task, n) for n in ("drafts_told", "switches_told", "hours_told", "back_told", "missed", "repeat_told", "worked_spots")], [set()] * 6 + [[]])

    def test_two_agents_know_their_own(self):
        """Each has its own thread, and so its own request."""
        seen = {}

        def one(name):
            agent.new_task(name)
            live_mode.Task(name, quiet)
            seen[name] = agent.TASK.prompt
        for thread in [threading.Thread(target=one, args=(name,)) for name in ("download a", "read b")]:
            thread.start()
            thread.join()
        self.assertEqual(seen, {"download a": "download a", "read b": "read b"})


if __name__ == "__main__":
    unittest.main()
