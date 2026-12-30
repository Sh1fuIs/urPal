"""A message only goes without a card to someone the user gave or saved, even on Autopilot."""
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import answer_memory
import autopilot

REQUEST = "send the urpal repo to sam on whatsapp and 98765 43210"


class Recipients(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(answer_memory, "DATABASE", Path(temp) / "history.db"))
        agent.TASK.declined, agent.TASK.prompt, agent.TASK.unknown_chat = set(), REQUEST, False
        agent.clear()
        self.events = []
        self.emit = lambda kind, **data: self.events.append((kind, data))

    def test_numbers_the_user_gave_or_saved(self):
        self.assertTrue(agent.given_by_user("whatsapp", "919876543210", REQUEST))  # country code added: still theirs
        self.assertFalse(agent.given_by_user("whatsapp", "919000000354", REQUEST))  # read off the screen or guessed
        self.assertFalse(agent.given_by_user("whatsapp", "919876543210", "send that to sam too"))  # another request's number
        answer_memory.remember_contact("whatsapp", "Sam", "919000000354")
        self.assertTrue(agent.given_by_user("whatsapp", "919000000354", "message sam"))
        self.assertTrue(agent.given_by_user("gmail", "sam@example.com", "email sam@example.com hi"))
        self.assertFalse(agent.given_by_user("gmail", "other@example.com", "email sam hi"))

    def test_saved_contact_counts_only_when_named(self):
        answer_memory.remember_contact("whatsapp", "Mom", "919811111950")
        self.assertTrue(agent.given_by_user("whatsapp", "919811111950", "message mom on whatsapp"))
        self.assertFalse(agent.given_by_user("whatsapp", "919811111950", "send the newest Core video to myself"))
        self.assertFalse(agent.given_by_user("whatsapp", "919811111950", "hi"))
        self.assertFalse(agent.given_by_user("whatsapp", "919811111950", "tell my mommy"))  # whole words only
        answer_memory.remember_contact("whatsapp", "me", "919822222387")
        self.assertTrue(agent.given_by_user("whatsapp", "919822222387", "send that to myself"))
        prompt = "open the newest video from Core and send that to myself in whatsapp"
        agent.TASK.prompt = prompt
        with patch.object(agent, "open_whatsapp") as opened:
            result = agent.dispatch("draft_whatsapp", {"phone": "919811111950", "text": "video"}, self.emit, "draft it to myself")
        self.assertFalse(result["ok"])
        opened.assert_not_called()

    def test_number_without_its_country_code_is_refused(self):
        self.assertTrue(agent.missing_country_code("9876543210", [REQUEST]))
        self.assertFalse(agent.missing_country_code("919876543210", [REQUEST]))
        self.assertFalse(agent.missing_country_code("919876543210", ["text +91 98765 43210"]))
        result = agent.dispatch("send_whatsapp", {"phone": "9876543210", "text": "hi"}, self.emit, REQUEST)
        self.assertFalse(result["ok"])
        self.assertIn("country code", result["error"])

    def approve_in_background(self):
        """Click Send on the next card that shows; returns a list that records the cards."""
        shown = []

        def watch():
            for _ in range(200):
                cards = [d for k, d in self.events if k == "approval"]
                if cards:
                    shown.append(cards[0])
                    agent.decide(cards[0]["id"], "run")
                    return
                threading.Event().wait(0.01)
        threading.Thread(target=watch, daemon=True).start()
        return shown

    def test_autopilot_still_shows_a_card_for_an_unknown_number(self):
        autopilot.set_trust("whatsapp", True)
        shown = self.approve_in_background()
        with patch.object(agent, "open_whatsapp", return_value={"ok": True, "app": True}), \
             patch.object(agent.desktop_keys, "windows", return_value=[1]), \
             patch.object(agent.desktop_keys, "press_in", return_value=(True, "")), \
             patch.object(agent.desktop_keys, "focused_text", return_value=""), \
             patch.object(agent.time, "sleep"):
            agent.send_whatsapp("919000000354", "hi", self.emit, "bro thats not sam")
        self.assertEqual(len(shown), 1)
        self.assertIn("didn't give", shown[0]["explanation"])

    def test_autopilot_asks_once_then_sends_at_once_to_a_number_the_user_gave(self):
        self.enterContext(patch.object(autopilot, "SWITCH", True))  # with a switch to turn it off again
        autopilot.set_trust("whatsapp", True)
        agent.answer_memory.set_setting("autopilot_recipients", "[]")
        shown = self.approve_in_background()
        with patch.object(agent, "open_whatsapp", return_value={"ok": True, "app": True}), \
             patch.object(agent.desktop_keys, "windows", return_value=[1]), \
             patch.object(agent.desktop_keys, "press_in", return_value=(True, "")), \
             patch.object(agent.desktop_keys, "focused_text", return_value=""), \
             patch.object(agent.time, "sleep"):
            first = agent.send_whatsapp("919876543210", "hi", self.emit, REQUEST)
            self.assertTrue(first["sent"])
            self.assertEqual(len(shown), 1)  # a new contact: asked once, even on Autopilot
            self.assertIn("first Autopilot message", shown[0]["explanation"])
            self.events.clear()
            again = agent.send_whatsapp("919876543210", "hi again", self.emit, REQUEST)
        self.assertTrue(again["sent"])
        self.assertEqual([d for k, d in self.events if k == "approval"], [])  # known now: sent at once

    def test_made_up_number_is_blocked(self):
        prompt = "send the github repo opened in my browser and its setup link too"
        agent.TASK.prompt = prompt
        for tool in ("send_whatsapp", "draft_whatsapp", "open_whatsapp_chat"):
            with patch.object(agent, "open_whatsapp") as opened, patch.object(agent, "open_whatsapp_chat") as chat:
                result = agent.dispatch(tool, {"phone": "919000000361", "text": "hi"}, self.emit, prompt)
            self.assertFalse(result["ok"])
            if tool != "draft_whatsapp":  # (a draft is refused even earlier here: the user asked to send)
                self.assertIn("Blocked", result["error"])
            opened.assert_not_called()
            chat.assert_not_called()

    def test_chat_opened_by_another_requests_number_is_remembered(self):
        agent.remember(REQUEST, "Sent.")
        agent.TASK.prompt = "send that to sam too"
        with patch.object(agent, "open_whatsapp_chat", return_value={"ok": True}):
            agent.dispatch("open_whatsapp_chat", {"phone": "919876543210"}, self.emit, agent.TASK.prompt)
        self.assertTrue(agent.TASK.unknown_chat)  # so pressing Enter there needs the user's click
        agent.TASK.unknown_chat, agent.TASK.prompt = False, REQUEST
        with patch.object(agent, "open_whatsapp_chat", return_value={"ok": True}):
            agent.dispatch("open_whatsapp_chat", {"phone": "919876543210"}, self.emit, REQUEST)
        self.assertFalse(agent.TASK.unknown_chat)


class Links(unittest.TestCase):
    OLD = "https://github.com/Sh1fuIs/urPal/releases/download/v0.5.0/E.A.S.Y-J.A.R.V.I.S-Setup.exe"
    NEW = "https://github.com/Sh1fuIs/urPal/releases/latest/download/urPal-Setup.exe"

    def fake_web(self, request, timeout):
        from urllib.error import HTTPError
        if request.full_url == self.OLD:
            raise HTTPError(request.full_url, 404, "Not Found", {}, None)
        if request.full_url == "https://private.example.com/doc":
            raise HTTPError(request.full_url, 403, "Forbidden", {}, None)

        class Page:
            def __enter__(self): return self
            def __exit__(self, *a): return False
        return Page()

    def test_dead_link_is_refused_before_typing(self):
        with patch.object(agent, "urlopen", side_effect=self.fake_web):
            self.assertEqual(agent.broken_links(f"Setup: {self.OLD}. Repo: {self.NEW}."), [self.OLD])
            self.assertEqual(agent.broken_links("https://private.example.com/doc"), [])  # private, not missing
            with patch.object(agent, "type_in_window") as typed:
                result = agent.dispatch("type_in_window", {"window": "WhatsApp", "text": "Setup: " + self.OLD},
                                        lambda *a, **k: None, "send the setup link to sam")
            self.assertFalse(result["ok"])
            self.assertIn("doesn't exist", result["error"])
            typed.assert_not_called()


class Lookups(unittest.TestCase):
    def latest(self, creator, prompt):
        agent.TASK.prompt = prompt
        with patch.object(agent.youtube_video, "latest_upload", return_value=("t", "https://youtu.be/x", "CORE", "id")) as up:
            agent.dispatch("youtube_latest_video", {"creator": creator}, lambda *a, **k: None, prompt)
        return up.call_args[0][0]

    def test_guessed_handle_is_searched_as_a_name(self):
        self.assertEqual(self.latest("@core", "open the newest video from Core"), "core")

    def test_handle_the_user_gave_is_kept(self):
        self.assertEqual(self.latest("@CoreDasAntigas", "newest video from @CoreDasAntigas"), "@CoreDasAntigas")

    def test_top_result_with_exact_name_wins(self):
        yv = agent.youtube_video
        with patch.object(yv, "channel_matches", return_value=("UC_top", {"UC_top": False, "UC_other": False}, [])):
            self.assertEqual(yv.resolve_channel("Core", prefer_top=True), "UC_top")
        with patch.object(yv, "channel_matches", return_value=("UC_top", {"UC_other": False, "UC_more": False},
                                                               [{"title": "Core", "handle": "@x", "id": "UC_other"}])):
            with self.assertRaises(yv.LookupFailed):  # top result isn't named that: ask, don't guess
                yv.resolve_channel("Core", prefer_top=True)


class CancelStops(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(answer_memory, "DATABASE", Path(temp) / "history.db"))
        agent.TASK.declined, agent.TASK.unknown_chat = set(), False
        agent.clear()
        self.events = []
        self.emit = lambda kind, **data: self.events.append((kind, data))

    def run_task(self, kind):
        def cancel(name, args, emit, prompt):  # the user presses Cancel on the card this step shows
            if name == "click_in_window":
                agent.TASK.declined.add(kind)
                return {"ok": False, "error": "The user cancelled."}
            return {"ok": True}
        replies = iter([{"candidates": [{"content": {"parts": [{"functionCall": {"name": "click_in_window", "args": {}}}]}}]},
                        {"candidates": [{"content": {"parts": [{"functionCall": {"name": "ask_user",
                                                                                 "args": {"question": "What's Sam's number?"}}}]}}]}])
        with patch.object(agent, "gemini", side_effect=lambda *a, **k: next(replies)) as gemini, \
             patch.object(agent, "dispatch", side_effect=cancel):
            agent.run("send that to sam too", self.emit)
        return gemini.call_count

    def test_cancel_on_send_ends_the_task(self):
        self.assertEqual(self.run_task("click"), 1)  # Gemini isn't asked again, so no question for a number
        replies = [d["text"] for k, d in self.events if k == "reply"]
        self.assertEqual(len(replies), 1)
        self.assertIn("nothing was sent", replies[0])
        self.assertEqual([d for k, d in self.events if k == "done"][-1]["label"], "Cancelled")

    def test_not_now_on_saving_a_contact_carries_on(self):
        self.assertEqual(self.run_task("contact"), 2)


if __name__ == "__main__":
    unittest.main()
