"""The work check runs after tasks with tool steps, and urPal hides its own window."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import answer_memory
import desktop_apps


def call(tool, **args):
    return {"candidates": [{"content": {"parts": [{"functionCall": {"name": tool, "args": args}}]}}]}


def say(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]}


class WorkCheck(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(answer_memory, "DATABASE", Path(temp) / "history.db"))
        agent.TASK.declined = set()
        agent.clear()
        self.emit = lambda kind, **data: None

    def run_task(self, steps, result):
        replies = iter(steps)
        with patch.object(agent, "gemini", side_effect=lambda *a, **k: next(replies)), \
             patch.object(agent, "dispatch", return_value=result), \
             patch.object(agent, "self_check", return_value="") as check:
            agent.run("do it", self.emit)
        return check.call_count

    def test_simple_success_is_checked_too(self):
        self.assertEqual(self.run_task([call("open_app", name="Notepad"), say("Notepad is open.")], {"ok": True}), 1)

    def test_failed_simple_action_is_checked(self):
        self.assertEqual(self.run_task([call("open_app", name="Notepad"), say("Notepad is open.")], {"ok": False}), 1)

    def test_written_message_is_checked(self):
        steps = [call("type_in_window", window="Notepad", text="hi"), say("Typed it.")]
        self.assertEqual(self.run_task(steps, {"ok": True}), 1)


class Screenshots(unittest.TestCase):
    def test_urpal_hides_its_own_window(self):
        self.assertIn("urpal.exe", desktop_apps.JARVIS)


class FinishedWorkDoesntWait(unittest.TestCase):
    """Once the work is done, the answer never waits long on the optional check of it."""
    def test_the_check_gets_a_short_budget_and_gives_up_quietly(self):
        budgets = []

        def slow(body, emit, quiet=False, budget=agent.TOTAL_WAIT):
            budgets.append((quiet, budget))
            raise TimeoutError("Gemini is out of quota")
        with patch.object(agent, "gemini", side_effect=slow):
            self.assertEqual(agent.self_check("show me my stats", [], "Here they are.", lambda *a, **k: None), "")
        self.assertEqual(budgets, [(True, agent.EXTRA_WAIT)])
        self.assertLessEqual(agent.EXTRA_WAIT, 15)

    def test_a_budget_stops_the_model_loop(self):
        tried = []

        def busy(request, timeout):
            tried.append(timeout)
            raise TimeoutError()
        with patch.object(agent, "read_key", return_value="k"), patch.object(agent, "urlopen", side_effect=busy),              patch.object(agent, "models", return_value=["a", "b", "c"]), patch.object(agent.time, "time",
                                                                                     side_effect=[0, 0, 0, 13, 13, 13, 13]):
            with self.assertRaises(TimeoutError):
                agent.gemini({}, lambda *a, **k: None, quiet=True, budget=12)
        self.assertEqual(len(tried), 1)  # after the first model ran out the budget, no other model was tried
        self.assertLessEqual(tried[0], 12)


if __name__ == "__main__":
    unittest.main()
