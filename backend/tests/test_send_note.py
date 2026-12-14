"""After a message goes, Gemini hears plainly that it's done, including when Autopilot sent it with no card."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent


class SentNote(unittest.TestCase):
    def test_autopilot_send_is_reported_as_done(self):
        with patch.object(agent.autopilot, "is_trusted", return_value=True):
            note = agent.sent_note("in WhatsApp", "WhatsApp", "whatsapp")
        self.assertIn("WhatsApp is on Autopilot", note)
        self.assertIn("It's done", note)
        self.assertIn("Don't ask them to press Send", note)

    def test_send_after_the_card_is_reported_as_done(self):
        with patch.object(agent.autopilot, "is_trusted", return_value=False):
            note = agent.sent_note("from Gmail", "Gmail", "gmail")
        self.assertNotIn("Autopilot", note)
        self.assertIn("It's done", note)

    def test_instructions_know_autopilot_sends_at_once(self):
        system = agent.SYSTEM.format(today="Monday", user="user", home="C:\\Users\\user")
        self.assertIn("on Autopilot they send at once", system)
        self.assertIn("never ask the user to press Send", system)
        for name in ("send_whatsapp", "send_gmail"):
            tool = next(t for t in agent.TOOLS if t["name"] == name)
            self.assertIn("Autopilot", tool["description"])


if __name__ == "__main__":
    unittest.main()
