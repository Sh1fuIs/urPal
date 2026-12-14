"""Ordinary clicks happen without a card, only clicks that can't be undone ask; a search that finds nothing
moves on and reports what was found; pages are opened and looked at one at a time."""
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


class Clicks(unittest.TestCase):
    def test_only_clicks_that_cant_be_undone_are_risky(self):
        for target in ("LinkedIn tab", "GitHub Repository tab", "Analytics", "Show more", "Next page", "Menu"):
            self.assertFalse(agent.risky_click(target), target)
        for target in ("Send button", "Post", "Delete draft", "Buy now", "Install", "Accept all cookies", "Reply"):
            self.assertTrue(agent.risky_click(target), target)

    def test_words_deep_in_a_description_or_a_link_are_not_actions(self):
        channel = "AMP @AMPEXCLUSIVE•8.28M subscribers Welcome to the AMP channel! We post new videos"
        self.assertFalse(agent.risky_click(channel, "a"))
        self.assertFalse(agent.risky_click(channel, "button"))  # "post" is description, not the button's action
        self.assertFalse(agent.risky_click("Delete account", "link"))  # a link only goes to a page
        self.assertTrue(agent.risky_click("Delete account", "button"))
        self.assertTrue(agent.real_link("https://youtube.com/@AMP", "https://youtube.com/results"))
        self.assertFalse(agent.real_link("https://site.com/page#", "https://site.com/page"))
        self.assertFalse(agent.real_link("javascript:void(0)", "https://site.com/page"))

    def click(self, target):
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="Feed | LinkedIn - Google Chrome"), \
             patch.object(agent.desktop_keys, "program", return_value="chrome.exe"), \
             patch.object(agent, "clicking_streak", return_value=None), \
             patch.object(agent.desktop_apps, "click", return_value={"ok": True}), \
             patch.object(agent, "watch_for_download", return_value=None), \
             patch.object(agent, "with_screenshot", side_effect=lambda hwnd, result, *a: result), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "ask_approval", return_value=False) as asked:
            result = agent.click_in_window("Chrome", 500, 40, target, False, lambda *a, **k: None, "check my sites")
        return result, asked.called

    def test_a_tab_click_needs_no_card(self):
        result, asked = self.click("X tab")
        self.assertTrue(result["ok"])
        self.assertFalse(asked)

    def test_a_send_click_still_asks(self):
        result, asked = self.click("Send button")
        self.assertTrue(asked)
        self.assertFalse(result["ok"])


class MovesOn(unittest.TestCase):
    def test_person_searches_are_told_apart(self):
        self.assertTrue(agent.looking_for_person([], "message mom on whatsapp"))
        self.assertTrue(agent.looking_for_person([("find_contact", False)], "do it"))
        self.assertFalse(agent.looking_for_person([], "check all my sites and tell me the stats"))

    def run_until_stop(self, prompt):
        events, notes = [], []

        def fake_gemini(body, emit, quiet=False):
            if "tools" not in body:  # the final answer, written without tools
                notes.append(body["contents"][-1]["parts"][0]["text"])
                return say("GitHub: 2 stars. I couldn't find view counts on LinkedIn.")
            return call("look_at_window", window="Chrome")
        with patch.object(agent, "gemini", side_effect=fake_gemini), \
             patch.object(agent, "look_at_window", return_value={"ok": True, "window": "Chrome"}), \
             patch.object(agent, "HISTORY", []), patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", return_value=""), patch.object(agent, "remember"):
            agent.run(prompt, lambda kind, **k: events.append((kind, k)))
        return [k["text"] for kind, k in events if kind == "reply"][-1], notes

    def test_a_long_look_for_things_ends_with_what_was_found(self):
        reply, notes = self.run_until_stop("check all my sites and tell me the stats")
        self.assertEqual(reply, "GitHub: 2 stars. I couldn't find view counts on LinkedIn.")
        self.assertNotIn("username", reply)
        self.assertEqual(notes, [agent.MOVE_ON_STOP])

    def test_a_long_look_for_a_person_still_asks_who(self):
        reply, notes = self.run_until_stop("message riya on discord")
        self.assertIn("username", reply)
        self.assertEqual(notes, [])


class OnePageAtATime(unittest.TestCase):
    def setUp(self):
        agent.TASK.unseen, agent.TASK.holds, agent.TASK.open_holds = [], 0, 0

    def test_the_next_page_waits_for_a_look_at_the_last(self):
        agent.TASK.prompt = "check all my sites"
        with patch.object(agent.webbrowser, "open_new_tab", return_value=True) as browser, \
             patch.object(agent.answer_memory, "record_action"):
            first = agent.open_in_browser("https://github.com/a", "GitHub", lambda *a, **k: None, "x")
            second = agent.open_in_browser("https://dev.to/a", "dev.to", lambda *a, **k: None, "x")
            self.assertTrue(first["ok"])
            self.assertFalse(second["ok"])
            self.assertIn("Look at GitHub first", second["error"])
            agent.mark_seen(title="Sh1fuIs/urPal - Google Chrome")
            third = agent.open_in_browser("https://dev.to/a", "dev.to", lambda *a, **k: None, "x")
        self.assertTrue(third["ok"])
        self.assertEqual(browser.call_count, 2)

    def test_just_opening_sites_opens_them_all(self):
        agent.TASK.prompt = "open github and dev.to"
        with patch.object(agent.webbrowser, "open_new_tab", return_value=True), \
             patch.object(agent.answer_memory, "record_action"):
            self.assertTrue(agent.open_in_browser("https://github.com/a", "GitHub", lambda *a, **k: None, "x")["ok"])
            self.assertTrue(agent.open_in_browser("https://dev.to/a", "dev.to", lambda *a, **k: None, "x")["ok"])


if __name__ == "__main__":
    unittest.main()
