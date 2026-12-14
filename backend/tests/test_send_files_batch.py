"""From a live run: sending 4 files to a friend on Discord showed 3 cards per file (upload, attach, Enter). One card
for the whole batch now covers those steps, in that chat only, for those files only."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent

CHAT = "@PRT! - Discord"


class SendFiles(unittest.TestCase):
    def setUp(self):
        folder = Path(tempfile.mkdtemp(prefix="urpal-send-"))
        self.files = []
        for name in ["History .docx", "Economics.docx"]:
            (folder / name).write_bytes(b"x")
            self.files.append(folder / name)
        self.other = folder / "secret plan.docx"
        self.other.write_bytes(b"x")
        agent.TASK.batch = None
        agent.TASK.declined = set()
        agent.TASK.stop = None
        self.cards = []
        self.patches = [patch.object(agent, "log_line"), patch.object(agent.answer_memory, "record_action"),
                        patch.object(agent.desktop_apps, "find", return_value=1),
                        patch.object(agent.desktop_apps, "describe", return_value={"title": CHAT, "app": "discord"}),
                        patch.object(agent.file_changes, "resolve", side_effect=lambda raw, root: Path(raw))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        agent.TASK.batch = None

    def approve(self, answer):
        def card(*args, **kwargs):
            self.cards.append(args[1])
            return answer
        return patch.object(agent.autopilot, "is_trusted", return_value=False), card

    def start(self, answer=True):
        with patch.object(agent, "ask_approval", side_effect=lambda *a, **k: (self.cards.append(a[1]), answer)[1]):
            return agent.send_files([str(f) for f in self.files], "Discord", lambda *a, **k: None, "p")

    def covered(self, action, title, detail):
        return agent.batch_covers(action, title, detail)

    def test_one_card_then_each_files_steps_need_none(self):
        self.assertTrue(self.start()["ok"])
        self.assertEqual(self.cards, [f"Send 2 files in {CHAT}"])
        for f in self.files:
            self.assertTrue(self.covered("click", f"Click in {CHAT}", "Upload a File"))
            self.assertTrue(self.covered("attach", f"Attach {f.name}", f"{f}\n1 B, to {CHAT}"))
            self.assertTrue(self.covered("keys", f"Press keys in {CHAT}", "enter"))
        # every approved send used: a third Enter asks again
        self.assertFalse(self.covered("keys", f"Press keys in {CHAT}", "enter"))

    def test_another_chat_or_file_still_asks(self):
        self.start()
        self.assertFalse(self.covered("keys", "Press keys in @Someone - Discord", "enter"))
        self.assertFalse(self.covered("attach", "Attach secret plan.docx", f"{self.other}\n1 B, to {CHAT}"))
        self.assertFalse(self.covered("attach", "Attach History .docx", f"{self.files[0]}\n1 B, to @Someone - Discord"))
        self.assertFalse(self.covered("click", f"Click in {CHAT}", "Delete message"))
        self.assertFalse(self.covered("keys", f"Press keys in {CHAT}", "ctrl+a"))

    def test_the_same_file_is_not_covered_twice(self):
        self.start()
        detail = f"{self.files[0]}\n1 B, to {CHAT}"
        self.assertTrue(self.covered("attach", "Attach", detail))
        self.assertFalse(self.covered("attach", "Attach", detail))

    def test_declined_card_covers_nothing(self):
        self.assertFalse(self.start(answer=False)["ok"])
        self.assertFalse(self.covered("keys", f"Press keys in {CHAT}", "enter"))

    def test_warning_cards_still_show(self):
        self.start()
        shown = []
        with patch.object(agent, "emit_card", create=True), patch.object(agent.autopilot, "is_trusted", return_value=False):
            def emit(kind, **data):
                if kind == "approval":
                    shown.append(data["title"])
                    agent.decide(data["id"], "run")
            agent.ask_approval("keys", f"Press keys in {CHAT}", "enter", "warn", emit, always_ask=True)
        self.assertEqual(shown, [f"Press keys in {CHAT}"])

    def test_ask_approval_skips_the_card_for_a_covered_step(self):
        self.start()
        shown = []
        with patch.object(agent.autopilot, "is_trusted", return_value=False):
            ok = agent.ask_approval("keys", f"Press keys in {CHAT}", "enter", "x",
                                    lambda kind, **d: shown.append(kind))
        self.assertTrue(ok)
        self.assertNotIn("approval", shown)

    def test_needs_two_files_and_real_ones(self):
        with patch.object(agent, "ask_approval", return_value=True):
            self.assertFalse(agent.send_files([str(self.files[0])], "Discord", lambda *a, **k: None, "p")["ok"])
            self.assertFalse(agent.send_files([str(self.files[0]), "C:/nope/x.docx"], "Discord",
                                              lambda *a, **k: None, "p")["ok"])


if __name__ == "__main__":
    unittest.main()
