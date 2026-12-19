"""Commands: risky ones always ask (even on Autopilot), and a task that keeps running commands stops and answers."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent


def call(tool, **args):
    return {"candidates": [{"content": {"parts": [{"functionCall": {"name": tool, "args": args}}]}}]}


def say(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]}


class RiskyCommands(unittest.TestCase):
    def ran(self, command):
        with patch.object(agent, "ask_approval", return_value=False) as asked:
            agent.run_powershell(command, "Look at the app.", lambda *a, **k: None, "what is screen scan")
        return asked.call_args.kwargs.get("always_ask")

    def test_downloading_a_tool_always_asks(self):
        self.assertTrue(self.ran("""& node -e "require('child_process').execSync('npx asar list app.asar')" """))
        self.assertTrue(self.ran("Remove-Item C:\\temp\\x -Recurse"))

    def test_reading_stays_on_autopilot(self):
        self.assertFalse(self.ran("Get-ChildItem 'C:\\Program Files\\Screen Scan' | Select-Object Name"))


class StopsDigging(unittest.TestCase):
    def test_answers_after_too_many_commands(self):
        replies = [call("run_powershell", command=f"Get-ChildItem {i} | Select-Object Name", explanation="look") for i in range(20)]
        events = []
        with patch.object(agent, "gemini", side_effect=replies[:agent.COMMAND_STOP] + [say("Screen Scan is a screen capture app.")]), \
             patch.object(agent, "run_powershell", return_value={"ok": True, "output": "files"}), \
             patch.object(agent, "run_read_only", return_value={"ok": True, "output": "files"}), \
             patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "remember"):
            agent.run("check what the app named screen scan is", lambda kind, **k: events.append((kind, k)))
        reply = [k["text"] for kind, k in events if kind == "reply"][-1]
        self.assertEqual(reply, "Screen Scan is a screen capture app.")
        done = [k for kind, k in events if kind == "done"][-1]
        self.assertEqual(done["label"], "Stopped")

    def test_step_note_reminds_to_answer(self):
        seen = []

        def fake_gemini(body, emit, quiet=False):
            seen.append(body)
            return call("open_app", name="Notepad") if len(seen) <= agent.STEP_NUDGE else say("Done.")
        with patch.object(agent, "gemini", side_effect=fake_gemini), \
             patch.object(agent, "open_app", side_effect=lambda *a: {"ok": True}), \
             patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", return_value=""), \
             patch.object(agent, "remember"):
            agent.run("open notepad", lambda *a, **k: None)
        notes = [p for body in seen for turn in body["contents"] for p in turn.get("parts", [])
                 if "functionResponse" in p and "step_note" in p["functionResponse"]["response"]]
        self.assertTrue(notes)


if __name__ == "__main__":
    unittest.main()
