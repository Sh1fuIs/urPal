"""The work check runs after tasks with tool steps, and urPal hides its own window."""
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
    """Once the work is done, the answer never waits long on the check of it. A check that gives up is reported
    as not run (None), never as a pass."""
    def test_the_check_gets_a_short_budget_and_gives_up_quietly(self):
        budgets = []

        def slow(body, emit, quiet=False, budget=agent.TOTAL_WAIT):
            budgets.append((quiet, budget))
            raise TimeoutError("Gemini is out of quota")
        with patch.object(agent, "gemini", side_effect=slow):
            self.assertIsNone(agent.self_check("show me my stats", [], "Here they are.", lambda *a, **k: None))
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


    def gemini_with(self, answers, budget):
        """Calls Gemini with models a, b, c; each answer is a TimeoutError (the model stalls) or the reply."""
        import io, json
        answers, waits = iter(answers), []

        def send(request, timeout):
            waits.append((request.full_url.split("/models/")[1].split(":")[0], timeout))
            answer = next(answers)
            if isinstance(answer, Exception):
                raise answer
            return io.BytesIO(json.dumps(answer).encode())
        with patch.object(agent, "read_key", return_value="k"), patch.object(agent, "urlopen", side_effect=send), \
             patch.object(agent, "models", return_value=["a", "b", "c"]), patch.object(agent, "library"), \
             patch.dict(agent.BUSY_UNTIL, clear=True):
            reply = agent.gemini({}, lambda *a, **k: None, quiet=True, budget=budget)
            return reply, waits, dict(agent.BUSY_UNTIL)

    def test_a_stalled_model_leaves_the_check_time_for_the_next_one(self):
        reply, waits, busy = self.gemini_with([TimeoutError(), {"ok": 1}], agent.EXTRA_WAIT)
        self.assertEqual(reply, {"ok": 1})
        self.assertEqual([m for m, _ in waits], ["a", "b"])
        self.assertNotIn("a", busy)  # slow for a few seconds isn't swamped: real tasks still use it first

    def test_a_check_keeps_a_slow_model_while_asking_the_next(self):
        # Seen live: each model got 4 s of a 12 s check, none answered in its share, and the check never ran.
        import io, json, threading
        def send(request, timeout):
            model = request.full_url.split("/models/")[1].split(":")[0]
            if model == "a":
                threading.Event().wait(0.6)  # answers, but only after its share of the check
                return io.BytesIO(json.dumps({"from": "a"}).encode())
            raise TimeoutError()
        with patch.object(agent, "read_key", return_value="k"), patch.object(agent, "urlopen", side_effect=send), \
             patch.object(agent, "models", return_value=["a", "b", "c"]), patch.object(agent, "library"), \
             patch.object(agent, "SHORT_TRIES", 30), patch.object(agent, "log_line"), patch.dict(agent.BUSY_UNTIL, clear=True):
            self.assertEqual(agent.gemini({}, lambda *a, **k: None, quiet=True, budget=3), {"from": "a"})

    def test_two_stalled_models_still_leave_time_for_a_third(self):
        reply, waits, _ = self.gemini_with([TimeoutError(), TimeoutError(), {"ok": 1}], agent.EXTRA_WAIT)
        self.assertEqual((reply, [m for m, _ in waits]), ({"ok": 1}, ["a", "b", "c"]))

    def test_a_real_task_still_waits_the_full_time_on_each_model(self):
        reply, waits, busy = self.gemini_with([TimeoutError(), {"ok": 1}], agent.TOTAL_WAIT)
        self.assertEqual(waits[0], ("a", agent.FALLBACK_WAIT))
        self.assertIn("a", busy)  # a model that let a real task wait that long goes to the back

if __name__ == "__main__":
    unittest.main()
