"""Autopilot: one card per app (web and desktop merged), and trusted apps skip the approval card."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import answer_memory
import autopilot


class Autopilot(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(answer_memory, "DATABASE", Path(temp) / "history.db"))

    def test_web_and_desktop_names_are_one_app(self):
        for name in ("WhatsApp", "WhatsApp.exe", "https://web.whatsapp.com/", "wa.me", "WhatsApp.Root.exe"):
            self.assertEqual(autopilot.canon(name)[0], "whatsapp", name)
        self.assertEqual(autopilot.canon("https://www.youtube.com/watch?v=x")[0], "youtube")
        self.assertEqual(autopilot.from_window("Inbox - Gmail - Google Chrome", "chrome.exe")[0], "gmail")
        self.assertEqual(autopilot.from_window("notes.txt - Notepad", "notepad.exe")[0], "notepad")

    def test_scan_merges_and_counts_tasks(self):
        answer_memory.record_action("text mom", "Sent a WhatsApp message", {"ok": True})
        answer_memory.record_action("open chat", "Opened a page", {"url": "https://web.whatsapp.com/"})
        answer_memory.record_action("list files", "Ran PowerShell", {"ok": True})
        apps = {a["id"]: a for a in autopilot.scan()}
        self.assertEqual(set(apps), {"whatsapp", "powershell"})
        self.assertEqual(apps["whatsapp"]["kind"], "app + web")
        self.assertEqual(apps["whatsapp"]["tasks"], 2)

    def test_trusted_app_is_approved_without_a_card(self):
        events = []
        emit = lambda kind, **data: events.append(kind)
        agent.TASK.declined, agent.TASK.prompt = set(), "list my files"
        self.enterContext(patch.object(autopilot, "SWITCH", True))  # with a switch to turn it off again
        autopilot.set_trust("powershell", True)
        self.assertTrue(agent.ask_approval("powershell", "Run PowerShell", "dir", "", emit))
        self.assertNotIn("approval", events)
        self.assertTrue(answer_memory.task_history()[0]["autopilot"])
        state = autopilot.set_trust("powershell", False)
        self.assertFalse(any(a["trusted"] for a in state["apps"]))
        self.assertFalse(autopilot.is_trusted(autopilot.approval_app("powershell")))


class LeftOnByAnOlderVersion(unittest.TestCase):
    """Fast urPal has no Autopilot switch, so what was switched on in an older version never skips a card: a Send always asks."""

    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(answer_memory, "DATABASE", Path(temp) / "history.db"))
        for app in ("whatsapp", "gmail", "powershell"):
            autopilot.set_trust(app, True)
        self.enterContext(patch.object(agent, "TASK", SimpleNamespace(typed=["see you at nine"], prompt="tell Priya see you at nine", declined=set())))
        self.cards, self.pressed = [], []

    def emit(self, kind, **data):
        if kind == "approval":
            self.cards.append(data["title"])
            agent.decide(data["id"], "cancel")

    def start(self, window, exe):
        for one in (patch.object(agent, "target_window", return_value=(1, None)), patch.object(agent, "final_hold", return_value=(None, "")),
                    patch.object(agent.desktop_keys, "title", return_value=window), patch.object(agent.desktop_keys, "program", return_value=exe),
                    patch.object(agent, "confirms_loss", return_value=False), patch.object(agent, "dialog_question", return_value=""),
                    patch.object(agent, "show_buddy"), patch.object(agent, "window_sample", return_value=b""), patch.object(agent, "spot_look", return_value=b""),
                    patch.object(agent, "press_did_nothing", return_value=False), patch.object(agent, "on_show", return_value=False),
                    patch.object(agent, "with_screenshot", side_effect=lambda hwnd, result, *a, **k: result),
                    patch.object(agent.desktop_apps, "screen_point", return_value=(1, 1)), patch.object(agent.desktop_apps, "make_way"),
                    patch.object(agent, "press_in", side_effect=lambda *a, **k: self.pressed.append("mouse") or "x"),
                    patch.object(agent.ui_tree, "press_named", side_effect=lambda hwnd, name, *a, **k: self.pressed.append(name) or name)):
            self.enterContext(one)

    def test_a_send_click_asks(self):
        for window, exe in (("WhatsApp", "whatsapp.exe"), ("Inbox - Gmail - Google Chrome", "chrome.exe")):
            self.start(window, exe)
            self.cards.clear()
            agent.TASK.declined = set()
            result = agent.click_in_window(window, 500, 500, "Send", False, self.emit, "tell Priya see you at nine", kind="button", words="see you at nine")
            self.assertEqual((result["ok"], len(self.cards), self.pressed), (False, 1, []), window)

    def test_enter_that_may_send_asks(self):
        self.start("WhatsApp", "whatsapp.exe")
        result = agent.press_keys("WhatsApp", "enter", "", self.emit, "tell Priya see you at nine")
        self.assertEqual((result["ok"], len(self.cards)), (False, 1))

    def test_a_command_asks(self):
        self.assertFalse(agent.ask_approval("powershell", "Run PowerShell", "dir", "", self.emit))
        self.assertEqual(len(self.cards), 1)


if __name__ == "__main__":
    unittest.main()
