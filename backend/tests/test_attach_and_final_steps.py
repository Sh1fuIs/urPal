"""urPal attaches the user's files through the Windows file window, always after a card, and never takes a step that
can't be undone (Post, Send, Enter in a chat) while part of the request is missing from it without telling the user."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import file_dialog

NOTHING = lambda *a, **k: None


class AttachFile(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp()).resolve()  # the long folder name (runneradmin, not RUNNER~1), as urPal resolves paths
        (self.home / "Videos").mkdir()
        self.video = self.home / "Videos" / "demo.mp4"
        self.video.write_bytes(b"x" * 3_000_000)
        agent.TASK.typed = []
        agent.TASK.declined = set()

    def attach(self, path, picker=(5, 9, "Submit to r/saasbuild - Google Chrome"), approve=True,
               chosen={"ok": True, "window": "Submit to r/saasbuild - Google Chrome", "owner": 9}):
        with patch.object(agent.file_changes, "HOME", self.home), \
             patch.object(file_dialog, "find", return_value=picker), \
             patch.object(file_dialog, "choose", return_value=chosen) as choose, \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: dict(r, shot=h)), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "ask_approval", return_value=approve) as card:
            result = agent.attach_file(str(path), "Submit to r/saasbuild", NOTHING, "post it with the video")
        return result, card, choose

    def test_an_approved_file_goes_into_the_file_window_and_counts_as_new_content(self):
        result, card, choose = self.attach(self.video)
        self.assertTrue(result["ok"])
        self.assertEqual(result["shot"], 9)  # Gemini sees the page it went into
        choose.assert_called_once_with(self.video, "Submit to r/saasbuild - Google Chrome")
        self.assertIn("2.9 MB", card.call_args.args[2])
        self.assertTrue(agent.TASK.typed[-1].endswith("demo.mp4"))  # a Post after it isn't a duplicate

    def test_every_attach_asks_even_on_autopilot(self):
        _, card, _ = self.attach(self.video)
        self.assertEqual(card.call_args.args[0], "attach")
        self.assertIs(card.call_args.kwargs["always_ask"], True)  # the file leaves the PC

    def test_cancel_attaches_nothing(self):
        result, _, choose = self.attach(self.video, approve=False)
        self.assertFalse(result["ok"])
        choose.assert_not_called()

    def test_no_file_window_open_says_to_click_the_button_first(self):
        result, card, choose = self.attach(self.video, picker=None)
        self.assertEqual(result["error"], file_dialog.NO_PICKER)
        card.assert_not_called()
        choose.assert_not_called()

    def test_a_file_window_problem_is_reported(self):
        result, _, _ = self.attach(self.video, chosen={"ok": False, "error": "The file window said: no."})
        self.assertEqual(result, {"ok": False, "error": "The file window said: no."})
        self.assertEqual(agent.TASK.typed, [])

    def test_keys_sign_in_details_and_missing_files_are_never_attached(self):
        for name in ("id_rsa", "server.pem", "api_key.txt"):
            (self.home / name).write_text("secret")
            result, card, choose = self.attach(self.home / name)
            self.assertFalse(result["ok"], name)
            self.assertIn("won't", result["error"])
            card.assert_not_called()
        result, card, _ = self.attach(self.home / "Videos" / "nope.mp4")
        self.assertIn("doesn't exist", result["error"])
        card.assert_not_called()

    def test_files_outside_the_users_own_folders_are_refused(self):
        result, card, _ = self.attach(r"C:\Windows\System32\drivers\etc\hosts")
        self.assertFalse(result["ok"])
        card.assert_not_called()

    def test_gemini_is_told_it_can_attach(self):
        names = [t["name"] for t in agent.TOOLS]
        self.assertIn("attach_file", names)
        self.assertNotIn("can't attach or upload files", agent.SYSTEM)
        self.assertIn("attach_file", agent.SYSTEM)
        self.assertIn("attach_file", agent.ACTING_TOOLS)


class FileWindowPicking(unittest.TestCase):
    def test_the_window_opened_by_the_named_app_is_used(self):
        found = [(1, 10, "Notepad"), (2, 20, "Submit to r/saasbuild - Google Chrome")]
        with patch.object(file_dialog, "pickers", return_value=found):
            self.assertEqual(file_dialog.find("submit to r/saasbuild")[0], 2)
            self.assertEqual(file_dialog.find("something else")[0], 1)  # else the top-most
            self.assertEqual(file_dialog.find("")[0], 1)
        with patch.object(file_dialog, "pickers", return_value=[]):
            self.assertIsNone(file_dialog.find("anything"))

    def test_choose_with_no_file_window(self):
        with patch.object(file_dialog, "find", return_value=None):
            self.assertEqual(file_dialog.choose("C:\\a.mp4"), {"ok": False, "error": file_dialog.NO_PICKER})


def verdict(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


class NothingLeftOutBeforeFinalSteps(unittest.TestCase):
    def setUp(self):
        agent.TASK.unused_approvals, agent.TASK.final_held = set(), set()
        agent.TASK.unchecked_typing, agent.TASK.typed, agent.TASK.sent = False, [], set()
        agent.TASK.final_clicked = set()
        agent.TASK.spots = []
        agent.TASK.turns = ([{"role": "user", "parts": [{"text": "post it with the demo video"}]}], 0)

    def tearDown(self):
        agent.TASK.turns = None

    def click(self, missing, target="Post button", trusted=False):
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="Submit to r/saasbuild - Google Chrome"), \
             patch.object(agent.desktop_keys, "program", return_value="chrome.exe"), \
             patch.object(agent, "clicking_streak", return_value=None), \
             patch.object(agent.desktop_apps, "click", return_value={"ok": True}) as clicked, \
             patch.object(agent, "watch_for_download", return_value=None), \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: r), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "unfinished", return_value=missing) as checked, \
             patch.object(agent, "ask_approval", return_value=True) as card:
            result = agent.click_in_window("Submit", 680, 490, target, False, NOTHING, "post it with the demo video")
        return result, card, clicked, checked

    def test_a_post_missing_its_video_is_held_once_with_what_to_do(self):
        result, card, clicked, _ = self.click("the demo video isn't attached")
        self.assertFalse(result["ok"])
        self.assertIn("the demo video isn't attached", result["error"])
        self.assertIn("attach_file", result["error"])
        self.assertIn("ask_user", result["error"])
        card.assert_not_called()
        clicked.assert_not_called()

    def test_coming_back_without_it_puts_it_on_the_card_even_on_autopilot(self):
        self.click("the demo video isn't attached")
        result, card, clicked, _ = self.click("the demo video isn't attached")
        self.assertTrue(result["ok"])  # the user saw what's missing and chose to post anyway
        self.assertIn("Heads up: the demo video isn't attached", card.call_args.args[3])
        self.assertIs(card.call_args.kwargs["always_ask"], True)

    def test_nothing_missing_goes_straight_to_the_usual_card(self):
        result, card, clicked, checked = self.click("")
        self.assertTrue(result["ok"])
        self.assertEqual(card.call_args.args[3], "Click Post button?")
        self.assertIs(card.call_args.kwargs["always_ask"], False)
        checked.assert_called_once()

    def test_a_check_that_cant_run_leaves_the_decision_to_the_card(self):
        result, card, _, _ = self.click(None)
        self.assertTrue(result["ok"])
        card.assert_called_once()

    def test_ordinary_clicks_arent_checked(self):
        _, card, clicked, checked = self.click("the video", target="Add flair button")
        checked.assert_not_called()
        card.assert_not_called()
        clicked.assert_called_once()

    def keys(self, keys, missing):
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="general - Discord"), \
             patch.object(agent.desktop_keys, "program", return_value="discord.exe"), \
             patch.object(agent, "clicking_streak", return_value=None), \
             patch.object(agent.desktop_apps, "press", return_value={"ok": True}) as pressed, \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: r), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "unfinished", return_value=missing) as checked, \
             patch.object(agent, "ask_approval", return_value=True):
            return agent.press_keys("Discord", keys, "send it", NOTHING, "x"), pressed, checked

    def test_enter_in_a_chat_is_checked_but_other_keys_arent(self):
        result, pressed, _ = self.keys("Enter", "the screenshot isn't attached")
        self.assertTrue(result.get("held"))
        pressed.assert_not_called()
        result, pressed, checked = self.keys("ctrl+a", "the screenshot isn't attached")
        checked.assert_not_called()
        pressed.assert_called_once()

    def chrome(self, name, args, missing, label="Post"):
        agent.TASK.chrome_refs = {3: {"title": "Submit", "url": "https://x.test", "elements": {"e5": {"label": label}}}}
        with patch.object(agent.chrome_bridge, "connected", return_value=True), \
             patch.object(agent.chrome_bridge, "call", return_value={"ok": True}) as call, \
             patch.object(agent, "chrome_page", side_effect=lambda r: r), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "unfinished", return_value=missing), \
             patch.object(agent, "ask_approval", return_value=True):
            return agent.chrome_tool(name, dict(args, tab=3, ref="e5"), NOTHING, "x"), call

    def test_chrome_posts_and_enter_are_held_the_same_way(self):
        result, call = self.chrome("chrome_click", {"target": "Post"}, "the video")
        self.assertTrue(result.get("held"))
        call.assert_not_called()
        agent.TASK.final_held = set()
        result, call = self.chrome("chrome_type", {"text": "hi", "enter": True}, "the video", label="Message")
        self.assertTrue(result.get("held"))
        call.assert_not_called()

    def test_emails_and_whatsapp_messages_are_held_the_same_way(self):
        common = [patch.object(agent, "given_by_user", return_value=True),
                  patch.object(agent, "first_autopilot_message", return_value=False),
                  patch.object(agent, "unfinished", return_value="the invoice isn't attached")]
        with patch.object(agent, "open_in_browser", return_value={"ok": True}), \
             patch.object(agent, "ask_approval") as card, patch.object(agent.desktop_keys, "press_in") as sent, \
             common[0], common[1], common[2]:
            result = agent.send_gmail("a@b.test", "Invoice", "Attached.", NOTHING, "email the invoice to a@b.test")
        self.assertTrue(result.get("held"))
        card.assert_not_called()
        sent.assert_not_called()
        with patch.object(agent, "open_whatsapp", return_value={"ok": True, "app": True}), \
             patch.object(agent.desktop_keys, "windows", return_value=[1]), \
             patch.object(agent, "ask_approval") as card, common[0], common[1], common[2]:
            result = agent.send_whatsapp("911234567890", "Here it is", NOTHING, "send the photo on whatsapp")
        self.assertTrue(result.get("held"))
        card.assert_not_called()

    def ask(self, text=None, error=None):
        with patch.object(agent, "gemini", side_effect=error, return_value=verdict(text or "")) as sent:
            return agent.unfinished("post it with the video", "click Post", NOTHING), sent

    def test_the_check_reads_its_verdict_strictly(self):
        self.assertEqual(self.ask('{"ok": true}')[0], "")
        self.assertEqual(self.ask('{"ok": false, "missing": "the video"}')[0], "the video")
        self.assertTrue(self.ask('{"ok": false}')[0])
        for broken in ("not json", '{"missing": "x"}', '["ok"]'):
            self.assertIsNone(self.ask(broken)[0])
        self.assertIsNone(self.ask(error=TimeoutError())[0])

    def test_the_check_sees_the_request_the_step_and_the_latest_screenshot(self):
        shot = {"inlineData": {"mimeType": "image/png", "data": "AAA"}}
        agent.TASK.turns = ([{"role": "user", "parts": [{"text": "old task"}]},
                             {"role": "user", "parts": [{"text": "post it with the video"}]},
                             {"role": "user", "parts": [shot]}], 1)
        _, sent = self.ask('{"ok": true}')
        body = sent.call_args.args[0]
        parts = body["contents"][0]["parts"]
        self.assertIn("click Post", parts[0]["text"])
        self.assertNotIn("old task", parts[0]["text"])  # only this task's work
        self.assertEqual(parts[-1], shot)
        self.assertEqual(sent.call_args.kwargs["budget"], agent.EXTRA_WAIT)

    def test_no_check_outside_a_task(self):
        agent.TASK.turns = None
        with patch.object(agent, "gemini") as sent:
            self.assertIsNone(agent.unfinished("x", "click Post", NOTHING))
        sent.assert_not_called()

    def test_the_task_ends_with_nothing_left_to_check(self):
        with patch.object(agent, "remember"), patch.object(agent, "show_result_page"):
            agent.finish("x", "Done.", NOTHING)
        self.assertIsNone(agent.TASK.turns)


class WholeTask(unittest.TestCase):
    """Gemini goes for Post without the video, is held, attaches it, then posts."""

    def test_held_post_then_attach_then_post(self):
        def call(tool, **args):
            return {"candidates": [{"content": {"parts": [{"functionCall": {"name": tool, "args": args}}]}}]}
        replies = iter([call("click_in_window", window="Submit", x=1, y=1, target="Post button"),
                        call("click_in_window", window="Submit", x=5, y=5, target="Add video button"),
                        call("attach_file", path="C:\\v.mp4", window="Submit"),
                        call("click_in_window", window="Submit", x=1, y=1, target="Post button"),
                        {"candidates": [{"content": {"parts": [{"text": "Posted with the video."}]},
                                         "finishReason": "STOP"}]}])
        checks = iter(["the video isn't attached", ""])
        steps, events = [], []

        def fake_attach(path, window, emit, prompt):
            steps.append("attached")
            return {"ok": True}

        def fake_click(hwnd, x, y, double):
            steps.append(("click", x))
            return {"ok": True}
        with patch.object(agent, "gemini", side_effect=lambda *a, **k: next(replies)), \
             patch.object(agent, "unfinished", side_effect=lambda *a, **k: next(checks)), \
             patch.object(agent, "attach_file", side_effect=fake_attach), \
             patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="Submit - Google Chrome"), \
             patch.object(agent.desktop_keys, "program", return_value="chrome.exe"), \
             patch.object(agent.desktop_apps, "click", side_effect=fake_click), \
             patch.object(agent, "watch_for_download", return_value=None), \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: r), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "ask_approval", return_value=True), \
             patch.object(agent, "HISTORY", []), patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", return_value=""), patch.object(agent, "remember"), \
             patch.object(agent, "log_line"):
            agent.run("post it on reddit with the demo video", lambda kind, **k: events.append((kind, k)))
        self.assertEqual(steps, [("click", 5), "attached", ("click", 1)])  # the first Post never happened
        self.assertEqual([k["label"] for kind, k in events if kind == "done"], ["Done"])


if __name__ == "__main__":
    unittest.main()
