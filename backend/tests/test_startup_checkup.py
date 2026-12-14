"""On start, urPal runs a quiet key check-up unless one ran recently, there's no key, or check-ups are off."""
import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import answer_memory
import library


class StartupCheckup(unittest.TestCase):
    def setUp(self):
        answer_memory.set_setting("checkup", "on")
        answer_memory.set_setting("checkup_at", "0")
        os.environ.pop("JARVIS_MODEL", None)

    def start(self, key="test-key"):
        with patch.object(library.agent, "read_key", return_value=key), \
             patch.object(library, "checkup", return_value={"chosen": "fast"}) as ran:
            library.startup_checkup()
        return ran.called

    def test_new_pc_runs_one(self):
        self.assertTrue(self.start())

    def test_recent_checkup_is_not_repeated(self):
        answer_memory.set_setting("checkup_at", str(time.time() - 60))
        self.assertFalse(self.start())

    def test_old_checkup_runs_again(self):
        answer_memory.set_setting("checkup_at", str(time.time() - library.CHECKUP_AT_START - 60))
        self.assertTrue(self.start())

    def test_no_key_or_turned_off(self):
        self.assertFalse(self.start(key=""))
        answer_memory.set_setting("checkup", "off")
        self.assertFalse(self.start())

    def test_failure_never_stops_urpal(self):
        with patch.object(library.agent, "read_key", return_value="k"), \
             patch.object(library, "checkup", side_effect=ValueError("offline")):
            self.assertIsNone(library.startup_checkup())


if __name__ == "__main__":
    unittest.main()
