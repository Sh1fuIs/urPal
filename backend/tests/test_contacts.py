"""Contacts work for any app, Jarvis offers to save new ones, and a screen search that finds nothing ends in a question."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import answer_memory


def call(tool, **args):
    return {"candidates": [{"content": {"parts": [{"functionCall": {"name": tool, "args": args}}]}}]}


class Contacts(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(answer_memory, "DATABASE", Path(temp) / "history.db"))
        agent.TASK.declined, agent.TASK.prompt = set(), "message dad"
        self.events = []
        self.emit = lambda kind, **data: self.events.append((kind, data))

    def test_any_app_and_loose_names(self):
        answer_memory.remember_contact("whatsapp", "Dad", "918499997387")
        answer_memory.remember_contact("discord", "Dexter", "dexter_99")
        self.assertEqual(agent.find_contact("WhatsApp", "dad")["contacts"][0]["address"], "918499997387")
        self.assertEqual(agent.find_contact("", "my dad")["contacts"][0]["app"], "whatsapp")
        self.assertEqual(agent.find_contact("discord.com", "Dexter")["contacts"][0]["address"], "dexter_99")
        self.assertFalse(agent.find_contact("telegram", "Mom")["ok"])

    def test_save_asks_first_and_checks_the_address(self):
        with patch.object(agent, "ask_approval", return_value=True) as ask:
            self.assertTrue(agent.save_contact("web.whatsapp.com", "Dad", "+91 84999 97387", self.emit, "x")["saved"])
            self.assertEqual(ask.call_args.args[0], "contact")
            self.assertEqual(answer_memory.contact("whatsapp", "dad"), "918499997387")
            self.assertEqual(agent.save_contact("whatsapp", "Dad", "918499997387", self.emit, "x")["note"], "Already saved.")
            self.assertEqual(ask.call_count, 1)
            self.assertFalse(agent.save_contact("gmail", "Sam", "not-an-email", self.emit, "x")["ok"])
            self.assertTrue(agent.save_contact("Telegram", "Sam", "@sam_t", self.emit, "x")["saved"])
        with patch.object(agent, "ask_approval", return_value=False):
            self.assertFalse(agent.save_contact("discord", "Ana", "ana#1", self.emit, "x")["saved"])
        self.assertEqual(answer_memory.contact("discord", "ana"), "")

    def test_save_card_is_never_skipped_by_autopilot(self):
        import autopilot
        autopilot.set_trust("whatsapp", True)
        self.assertIsNone(autopilot.approval_app("contact"))

    def test_unsaved_number_gets_a_save_hint(self):
        hint = agent.unsaved_contact("send_whatsapp", {"phone": "918499997387"}, {"ok": True})
        self.assertIn("save_contact", hint)
        answer_memory.remember_contact("whatsapp", "dad", "918499997387")
        self.assertEqual(agent.unsaved_contact("send_whatsapp", {"phone": "918499997387"}, {"ok": True}), "")

    def test_endless_screen_search_stops_with_a_question(self):
        replies = iter([call("look_at_window", window="WhatsApp")] * 30)
        with patch.object(agent, "gemini", side_effect=lambda *a, **k: next(replies)), \
             patch.object(agent, "dispatch", return_value={"ok": True}) as dispatch:
            agent.run("message dad on whatsapp", self.emit)
        self.assertEqual(dispatch.call_count, agent.SEARCH_STOP)
        done = [d for k, d in self.events if k == "done"][-1]
        self.assertEqual(done["label"], "Answer needed")

    def run_with(self, replies, results):
        replies, results = iter(replies), iter(results)
        with patch.object(agent, "gemini", side_effect=lambda *a, **k: next(replies)), \
             patch.object(agent, "dispatch", side_effect=lambda *a, **k: next(results)) as dispatch:
            agent.run("message Dexter on discord", self.emit)
        return [c.args[0] for c in dispatch.call_args_list]

    def test_unsaved_person_is_searched_for_before_asking(self):
        ask = call("ask_user", question="What is Dexter's Discord username?")
        tools = self.run_with(
            [call("find_contact", app="discord", name="Dexter"), ask, call("look_at_window", window="Discord"), ask],
            [{"ok": False, "error": "No saved contact"}, {"ok": True}])
        self.assertEqual(tools, ["find_contact", "look_at_window"])  # the first question was turned back
        done = [d for k, d in self.events if k == "done"][-1]
        self.assertEqual(done["label"], "Answer needed")  # after searching, asking is fine

    def test_asking_for_a_username_straight_away_is_turned_back_once(self):
        ask = call("ask_user", question="What's his username?")
        tools = self.run_with([ask, ask], [])
        self.assertEqual(tools, [])
        self.assertEqual(len([d for k, d in self.events if k == "done"]), 1)  # the second ask goes through

    def test_other_questions_are_not_held_back(self):
        self.assertFalse(agent.asks_before_searching([], "Which file do you mean?"))
        self.assertTrue(agent.asks_before_searching([("find_contact", False)], "Which Dexter?"))
        self.assertFalse(agent.asks_before_searching([("find_contact", False), ("look_at_window", True)], "Which Dexter?"))


if __name__ == "__main__":
    unittest.main()
