"""Regression coverage for chained Gemini lookups in the desktop chat path."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class LookupRecovery(unittest.TestCase):
    def test_each_lookup_can_recover_after_the_previous_one_made_progress(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(server.answer_memory, "DATABASE", Path(temp) / "history.db"))
        reference = self.enterContext(patch.object(server.planner, "reference", return_value={
            "tool": "reference", "title": "Rae Jones", "text": "Rae Jones hosts Orbit Club.",
            "link": "https://example.org/rae",
        }))
        channel_id = "UC" + "X" * 22
        channel = self.enterContext(patch.object(server.planner.youtube_video, "resolve_channel",
                                                  return_value=channel_id))
        browser = self.enterContext(patch.object(server.webbrowser, "open_new_tab", return_value=True))
        missing_reference = "Searching for the host before providing the query"
        missing_channel = "Searching for the channel before providing the name"
        model_replies = [
            {"state": "lookup", "progress": missing_reference},
            {"state": "lookup", "progress": "Looking up the host", "lookups": [
                {"id": "host", "tool": "reference", "query": "Orbit Club host"}]},
            {"state": "lookup", "progress": missing_channel},
            {"state": "lookup", "progress": "Finding the host's channel", "lookups": [
                {"id": "channel", "tool": "channel", "source": "s1", "creator": "Rae Jones",
                 "identity_fact": "host"}]},
            {"state": "execute", "progress": "Opening the channel", "steps": [["open_channel", "channel"]]},
        ]
        labels = []
        with patch.object(server, "gemini", side_effect=model_replies):
            server.execute("Open the YouTube channel of the host of Orbit Club",
                           lambda kind, **event: labels.append(event.get("label")))

        reference.assert_called_once_with("Orbit Club host")
        channel.assert_called_once()
        self.assertEqual(channel.call_args.args[0], "Rae Jones")
        browser.assert_called_once_with("https://www.youtube.com/channel/" + channel_id)
        self.assertNotIn(missing_reference, labels)
        self.assertNotIn(missing_channel, labels)


if __name__ == "__main__":
    unittest.main()
