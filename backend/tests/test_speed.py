"""Faster tasks: simple successful actions skip the extra work check, and screenshots go out as JPEG."""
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

    def test_simple_success_is_not_checked(self):
        self.assertEqual(self.run_task([call("open_app", name="Notepad"), say("Notepad is open.")], {"ok": True}), 0)

    def test_failed_simple_action_is_checked(self):
        self.assertEqual(self.run_task([call("open_app", name="Notepad"), say("Notepad is open.")], {"ok": False}), 1)

    def test_written_message_is_checked(self):
        steps = [call("type_in_window", window="Notepad", text="hi"), say("Typed it.")]
        self.assertEqual(self.run_task(steps, {"ok": True}), 1)


class Screenshots(unittest.TestCase):
    def test_jpeg_from_pixels(self):
        width, height = 64, 32
        pixels = bytes([30, 120, 220, 0]) * (width * height)
        import ctypes
        image = desktop_apps._jpeg(ctypes.create_string_buffer(pixels, len(pixels)), width, height)
        self.assertIsNotNone(image)
        self.assertTrue(image.startswith(bytes((0xFF, 0xD8))))

    def test_urpal_hides_its_own_window(self):
        self.assertIn("urpal.exe", desktop_apps.JARVIS)


if __name__ == "__main__":
    unittest.main()
