"""Reading the user's files needs no card (it changes nothing), but never reaches keys, sign-ins or app data."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import documents
import file_changes


class ReadFiles(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp()).resolve()
        (self.home / "Documents" / "urPal").mkdir(parents=True)
        (self.home / "Documents" / "urPal" / "urpal-launch-links.txt").write_text("GitHub: https://github.com/a", "utf-8")
        documents.write(self.home / "Documents" / "urPal" / "report.docx", "# Stats\n- Stars: 2")
        (self.home / ".ssh").mkdir()
        (self.home / ".ssh" / "id_rsa").write_text("secret", "utf-8")
        (self.home / "AppData").mkdir()
        self.patches = [patch.object(file_changes, "HOME", self.home), patch.object(agent, "ROOT", self.home / "app")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def read(self, path):
        return agent.read_files(str(self.home / path))

    def test_lists_a_folder_and_reads_text_and_word(self):
        listing = self.read("Documents/urPal")
        self.assertEqual([e["name"] for e in listing["entries"]], ["report.docx", "urpal-launch-links.txt"])
        self.assertEqual(self.read("Documents/urPal/urpal-launch-links.txt")["text"], "GitHub: https://github.com/a")
        self.assertIn("• Stars: 2", self.read("Documents/urPal/report.docx")["text"])

    def test_keys_sign_ins_and_app_data_stay_closed(self):
        self.assertIn("keys", self.read(".ssh/id_rsa")["error"])
        self.assertFalse(self.read("AppData")["ok"])
        self.assertNotIn(".ssh", [e["name"] for e in self.read("")["entries"]])

    def test_reading_never_asks(self):
        with patch.object(agent, "ask_approval") as asked:
            result = agent.dispatch("read_files", {"path": str(self.home / "Documents/urPal")}, lambda *a, **k: None, "x")
        self.assertTrue(result["ok"])
        asked.assert_not_called()


if __name__ == "__main__":
    unittest.main()
