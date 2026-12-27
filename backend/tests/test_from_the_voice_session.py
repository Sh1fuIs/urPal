"""What went wrong in one voice session on 0.4.0: a message sent without its card, "I sent it" that nobody had checked, a comment box that wasn't known as one, a tab that
couldn't be found again, and waits for nothing. Each is tried here on something else than what it was seen on."""
import json
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import agents
import chrome_agents
import desktop_apps
import live_mode
import small_ask
import ui_focus
import ui_tree
from test_fast_mode import FastSetup, call, control, quiet

WINDOW = 5


def thing(kind, name, rect, value="", **more):
    return {"kind": kind, "name": name, "value": value, "password": False, "enabled": True, "rect": rect, "x": (rect[0] + rect[2]) // 2, "y": (rect[1] + rect[3]) // 2, **more}


BOX = thing("textbox", "Message to Priya", (100, 600, 700, 640), "see you at nine")
SEND = thing("button", "Send", (720, 600, 780, 640))


class OnlyWithACard(FastSetup):
    """Whatever way a final button is reached, the user is asked first."""

    def setUp(self):
        super().setUp()
        self.start(patch.object(agent, "TASK", SimpleNamespace(typed=["see you at nine"])))
        self.start(patch.object(live_mode.Task, "title", return_value="Chat"))
        self.start(patch.object(desktop_apps, "screen_point", return_value=(1, 1)))
        self.start(patch.object(live_mode.Task, "off_limits", return_value=""))
        self.start(patch.object(agent, "confirms_loss", return_value=False))
        self.named = self.start(patch.object(ui_tree, "press_named", return_value="Send"))
        self.asked = []
        self.start(patch.object(agent, "click_in_window", side_effect=lambda *a, **k: self.asked.append((a[3], k)) or {"ok": True}))
        self.task = live_mode.Task("tell Priya see you at nine", quiet)
        self.task.hwnd = WINDOW

    def click(self, item, *others, moved="", by_name=True, **args):
        self.task.marks, self.controls = [{1: item, **dict(enumerate(others, 2))}], [item, *others]
        with patch.object(live_mode.Task, "moved_away", return_value=moved):
            return self.task.click("Chat", {"mark": 1, "name": item["name"], **args})

    def test_a_covered_final_button_is_asked_about_too(self):
        for name in ("Send", "Delete chat", "Post", "Pay now"):
            self.asked.clear()
            result = self.click(dict(SEND, name=name), moved="a page's own title")
            self.assertTrue(result["ok"], name)
            self.assertEqual([(who, k["covered"]) for who, k in self.asked], [(name, True)])
        self.named.assert_not_called()  # never pressed past the card

    def test_what_gemini_calls_final_is_asked_about_on_every_way(self):
        there = dict(SEND, name="Enviar")
        for more in ({"moved": "a page's own title"}, {}):
            self.asked.clear()
            self.click(there, final=True, **more)
            self.assertEqual([(who, k.get("says_final")) for who, k in self.asked], [("Enviar", True)])
        self.asked.clear()
        self.click(there)
        self.assertNotIn("says_final", self.asked[0][1])
        self.named.assert_not_called()

    def test_a_covered_button_that_does_no_harm_is_as_quick_as_before(self):
        self.assertEqual(self.click(dict(SEND, name="Zoom in"), moved="a page's own title")["clicked"], "number 1: 'Zoom in' (by name)")
        self.assertEqual((self.asked, self.named.call_count), ([], 1))

    def test_a_covered_button_that_is_gone_is_not_pressed(self):
        self.task.marks, self.controls = [{1: SEND}], [BOX]
        with patch.object(live_mode.Task, "moved_away", return_value="something else"):
            result = self.task.click("Chat", {"mark": 1, "name": "Send"})
        self.assertFalse(result.get("ok"))
        self.assertEqual((self.asked, self.named.call_count), ([], 0))

    def test_the_card_says_the_words_that_go_out(self):
        self.click(SEND, BOX, thing("textbox", "Search chats", (100, 10, 700, 40), "priya"))
        self.assertEqual(self.asked[0][1]["words"], "see you at nine")

    def test_words_from_before_are_told_once_and_not_sent(self):
        old = dict(BOX, value="an old draft nobody finished")
        first = self.click(SEND, old)
        self.assertIn("an old draft nobody finished", first["error"])
        self.assertEqual(self.asked, [])
        self.assertTrue(self.click(SEND, old)["ok"])  # meant after all: it still gets its card
        self.assertEqual(self.asked[0][1]["words"], "an old draft nobody finished")

    def test_its_own_words_are_never_held(self):
        for typed, holds in (("see you at nine", "see you at nine"), ("nine", "see you at nine"), ("see you at nine\nPriya!", "see you at nine")):
            agent.TASK.typed, self.task.old_told = [typed], frozenset()
            self.asked.clear()
            self.click(SEND, dict(BOX, value=holds))
            self.assertEqual(len(self.asked), 1, typed)

    def test_an_empty_box_shows_only_its_grey_words(self):
        self.click(SEND, dict(BOX, value="Message to Priya"))
        self.assertNotIn("words", self.asked[0][1])

    def test_comment_sends_only_with_words_in_its_box(self):
        button = dict(SEND, name="Comment")
        self.click(button, dict(BOX, name="Add a comment"))
        self.assertEqual(self.asked[-1][1]["words"], "see you at nine")
        self.click(button, dict(BOX, name="Add a comment", value=""))
        self.assertNotIn("words", self.asked[-1][1])  # it only opens the box
        self.click(button, dict(BOX, rect=(100, 10, 700, 40)))
        self.assertNotIn("words", self.asked[-1][1])  # a box at the other end of the page isn't its own
        self.click(dict(button, kind="link"), dict(BOX, name="Add a comment"))
        self.assertNotIn("words", self.asked[-1][1])


class TheClickItself(unittest.TestCase):
    """agent.click_in_window: the card comes before anything is pressed."""

    def click(self, answer, target="the arrow", at_spot=("", ""), seen=b"", **more):
        cards, pressed = [], []
        task = SimpleNamespace()
        with patch.object(agent, "TASK", task), patch.object(agent, "target_window", return_value=(WINDOW, None)), \
             patch.object(agent.desktop_keys, "title", return_value="Chat"), patch.object(agent.desktop_keys, "program", return_value="chrome.exe"), \
             patch.object(agent, "confirms_loss", return_value=False), patch.object(agent, "final_hold", return_value=(None, "")), \
             patch.object(agent, "dialog_question", return_value=""), patch.object(agent, "show_buddy"), patch.object(agent, "window_sample", return_value=seen), \
             patch.object(agent, "spot_look", return_value=b""), patch.object(agent, "press_did_nothing", return_value=False), \
             patch.object(agent, "on_show", return_value=bool(seen)), patch.object(desktop_apps, "screen_point", return_value=(1, 1)), \
             patch.object(desktop_apps, "make_way"), patch.object(ui_tree, "pressable_at", return_value=at_spot) as look, \
             patch.object(agent, "with_screenshot", side_effect=lambda hwnd, result, *a, **k: result), \
             patch.object(agent, "ask_approval", side_effect=lambda *a, **k: cards.append((a[2], a[3])) or answer), \
             patch.object(agent, "press_in", side_effect=lambda *a, **k: pressed.append("spot") or "x"), \
             patch.object(ui_tree, "press_named", side_effect=lambda hwnd, name, *a, **k: pressed.append(name) or name):
            result = agent.click_in_window("Chat", 500, 500, target, False, quiet, "p", **more)
        return result, cards, pressed, look.call_count

    def test_covered_no_presses_nothing_and_yes_only_by_name(self):
        result, cards, pressed, _ = self.click(False, "Send", covered=True, words="hello")
        self.assertEqual((result["ok"], pressed), (False, []))
        self.assertIn("hello", cards[0][1])
        result, cards, pressed, _ = self.click(True, "Send", covered=True)
        self.assertEqual((result["ok"], len(cards), pressed), (True, 1, ["Send"]))
        self.assertEqual(self.click(True, "Send", covered=True, seen=b"a window on the screen")[2], ["Send"])  # the look afterwards has its time to go by

    def test_a_spot_picked_by_eye_is_judged_by_what_is_there(self):
        for there, asks in ((("Send", "button"), 1), (("Delete for everyone", "menuitem"), 1), (("Emoji", "button"), 0), (("", ""), 0), (("Send feedback", "link"), 0)):
            result, cards, pressed, looks = self.click(False, at_spot=there, by_eye=True)
            self.assertEqual((len(cards), looks), (asks, 1), there)
            self.assertEqual(pressed, [] if asks else ["spot"], there)
            if asks:
                self.assertEqual(cards[0][0], there[0])  # the card names the button, not what it looked like

    def test_a_listed_thing_costs_no_look(self):
        self.assertEqual(self.click(True)[3], 0)

    def test_a_final_button_in_any_language(self):
        for name in ("Enviar", "\u092d\u0947\u091c\u0947\u0902", "\u9001\u4fe1", "L\u00f6schen"):
            for covered in (False, True):
                result, cards, pressed, _ = self.click(False, name, says_final=True, covered=covered)
                self.assertEqual((result["ok"], [c[0] for c in cards], pressed), (False, [name], []), name)
        self.assertEqual(self.click(False, "Nachricht", kind="textbox", says_final=True)[1], [])  # a box to type in never is one

    def test_words_that_go_out_always_ask(self):
        _, cards, _, _ = self.click(False, "Comment", words="lovely")
        self.assertEqual(len(cards), 1)
        self.assertEqual(self.click(False, "Comment")[1], [])


class KeysOnAFinalButton(FastSetup):
    def press(self, keys, focus, box=None, holds=None, typed=()):
        task = live_mode.Task("write to Sam", quiet)
        task.hwnd = WINDOW
        with patch.object(agent, "TASK", SimpleNamespace(typed=list(typed))), patch.object(ui_tree, "focus_info", return_value=focus), \
             patch.object(ui_tree, "focused_box", return_value=box), patch.object(ui_tree, "focused_value", return_value=holds), \
             patch.object(live_mode, "program_of", return_value="chrome.exe"), patch.object(live_mode, "is_browser", return_value=True), \
             patch.object(live_mode, "own_page", return_value=False), patch.object(agent, "dialog_asks_loss", return_value=False), \
             patch.object(desktop_apps, "focused_in", return_value=True), patch.object(live_mode, "point_at_focus", return_value=True), \
             patch.object(agent, "press_keys", side_effect=lambda where, text, why, *a, **k: {"ok": True, "card": why}) as asked, \
             patch.object(desktop_apps, "press", return_value={"ok": True}):
            return task.keys("Mail", keys, None), asked.call_count

    def test_enter_and_space_on_send_are_a_click_on_it(self):
        for keys in ("enter", "space", "tab,enter"):
            result, cards = self.press(keys, {"kind": 50000, "name": "Send", "rect": (0, 0, 9, 9), "text": False})
            self.assertEqual(cards, 1, keys)
            self.assertIn("Send", result["card"])

    def test_on_anything_else_they_stay_as_they_were(self):
        for focus in ({"kind": 50000, "name": "Play", "rect": (0, 0, 9, 9), "text": False}, {"kind": 50005, "name": "Send feedback", "rect": (0, 0, 9, 9), "text": False}, None):
            self.assertEqual(self.press("enter", focus)[1], 0, focus)

    def test_enter_in_a_message_box_with_somebody_elses_words_is_told_once(self):
        box = {"kind": "textbox", "name": "Type a message to Sam"}
        result, cards = self.press("enter", None, box, "half a thought from yesterday")
        self.assertEqual(cards, 0)
        self.assertIn("half a thought from yesterday", result["error"])
        result, cards = self.press("enter", None, box, "on my way", typed=["on my way"])
        self.assertEqual(cards, 1)
        self.assertIn("on my way", result["card"])


class SaysItSent(FastSetup):
    def answer(self, *replies, approve=False):
        script = [call("done", reply=reply) for reply in replies]
        agent.TASK.allowed = 0
        if approve:
            self.controls = [control("button", "Send", 750, 620)]
            self.start(patch.object(agent, "click_in_window", side_effect=lambda *a, **k: setattr(agent.TASK, "allowed", 1) or {"ok": True}))
            script.insert(0, call("click", x=750, y=620, name="Send"))
        self.fast("tell Priya I'm late", script)
        return self.finished[-1]

    def test_the_second_time_the_user_is_told_to_look(self):
        for claim in ("I sent it.", "I\u2019ve just sent Priya your message.", "Sent."):
            shown = self.answer(claim, claim)
            self.assertTrue(shown.startswith(claim))
            self.assertIn("didn't ask", shown)

    def test_what_was_sent_before_or_not_at_all_is_no_claim(self):
        for true in ("The invoice was sent on May 3.", "I have not sent it.", "She sent you a photo."):
            self.assertEqual(self.answer(true, true), true)

    def test_with_an_ok_it_is_believed(self):
        self.assertEqual(self.answer("I sent it.", approve=True), "I sent it.")


class ABoxThePageMade(unittest.TestCase):
    """A part of a page made into a text box without saying so is only a group to Windows."""

    def kind(self, number, *marks):
        with patch.object(ui_focus, "_kind", return_value=number), patch.object(ui_focus, "_flag", side_effect=lambda element, prop: prop in marks):
            return ui_focus._takes_text("element")

    def test_it_can_be_typed_in(self):
        self.assertTrue(self.kind(50026, ui_focus.TEXT_EDIT, ui_focus.TAKES_KEYS))
        for marks in ((), (ui_focus.TEXT_EDIT,), (ui_focus.TAKES_KEYS,)):
            self.assertIsNot(self.kind(50026, *marks), True, marks)
        self.assertFalse(self.kind(50000, ui_focus.TEXT_EDIT, ui_focus.TAKES_KEYS))  # a button never is

    def test_it_holds_the_texts_inside_it(self):
        def boxed(name, *texts):
            items = [thing("textbox", name, (100, 100, 500, 200), made=True), *(thing("text", t, (110, 110 + 20 * n, 300, 125 + 20 * n)) for n, t in enumerate(texts)),
                     thing("text", "by somebody else", (110, 300, 300, 320))]
            box = ui_tree._filled(items)[0]
            self.assertNotIn("made", box)
            return box["value"]
        self.assertEqual(boxed("Write a reply", "good", "work"), "good work")
        self.assertEqual(boxed("Write a reply", "Write a reply"), "")
        self.assertEqual(boxed("Write a reply"), "")


class AQuestionToTheUser(FastSetup):
    def test_nothing_is_searched_or_looked_for(self):
        with patch.object(agents, "ask", return_value={"asked_about": agents.ASKS, "search": "x"}), patch.object(agent, "web_results", side_effect=AssertionError("searched")):
            self.assertIsNone(agents.where_to_look("The agent says: which photo do you mean?"))

    def test_it_is_shown_at_once(self):
        for reply, browser, searches in (("Tell me which photo you want there.", True, 1), ("Tell me which photo you want there.", False, 0), ("Which photo do you want there?", False, None)):
            with patch.object(agents, "where_to_look", return_value=None) as look, patch.object(live_mode, "is_browser", return_value=browser), patch.object(small_ask, "told", return_value="asks"):
                self.controls = [control("button", "Like", 30, 30)]
                self.fast("open the album, like it and add the photo", [call("click", x=30, y=30, name="Like"), call("done", reply=reply, missing=True)])
            self.assertTrue(self.finished[-1].startswith(reply), self.finished[-1])
            if searches is not None:
                self.assertEqual(look.call_count, searches)


class TheTabItWasIn(FastSetup):
    TABS = {5: [((1,), "Song of the day - Player", True), ((2,), "Inbox (12) - me@example.com - Mail", False), ((3,), "Weather", False)], 6: [((9,), "Bank", True), ((8,), "Recipes - Kitchen", False)]}

    def setUp(self):
        super().setUp()
        self.shown, self.picked = {5: "(3) Song of the day - Player - Google Chrome", 6: "Bank - Google Chrome"}, []
        self.start(patch.object(agent, "TASK", SimpleNamespace(windows={"song": 5, "bank": 6})))
        self.start(patch.object(live_mode, "is_browser", return_value=True))
        self.start(patch.object(live_mode, "point_at"))
        self.start(patch.object(agent, "bring_up", return_value=True))
        self.start(patch.object(desktop_apps, "all_windows", return_value=[]))
        self.start(patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": self.shown.get(hwnd, ""), "app": "Google Chrome"}))
        self.start(patch.object(ui_tree, "frame_tabs", side_effect=self.tabs))
        self.task = live_mode.Task("back to my mail", quiet)
        self.task.hwnd, self.task.chrome_windows = 5, {5}

    def tabs(self, hwnd, select=None):
        if not select:
            return self.TABS[hwnd]
        tab = next(t for t in self.TABS[hwnd] if t[0] == select)
        self.picked.append(tab[1])
        self.shown[hwnd] = tab[1] + " - Google Chrome"
        return [tab]

    def test_it_is_found_by_any_name_for_it(self):
        for name in ("Mail", "Mail - Google Chrome", "Inbox (12)", "Inbox (13) - me@example.com - Mail - Google Chrome"):
            self.shown[5], self.task.hwnd = "Song of the day - Player - Google Chrome", 5
            self.picked.clear()
            result = self.task.switch(name)
            self.assertTrue(result["ok"], (name, result))
            self.assertEqual(self.picked, ["Inbox (12) - me@example.com - Mail"], name)

    def test_the_users_own_tabs_only_when_they_spoke_of_them(self):
        self.assertFalse(self.task.switch("Recipes").get("ok"))
        self.task.prompt = "go to my recipes"
        self.assertTrue(self.task.switch("Recipes")["ok"])
        self.assertEqual((self.picked, self.task.hwnd), (["Recipes - Kitchen"], 6))

    def test_nothing_is_picked_for_a_name_no_tab_has(self):
        for name in ("Calendar", "Google Chrome", "Song of the day", ""):
            self.task.hwnd = 5
            self.task.switch(name)
            self.assertEqual(self.picked, [], name)

    def test_a_window_with_that_title_needs_no_look_at_the_tabs(self):
        with patch.object(ui_tree, "frame_tabs", side_effect=AssertionError("looked")):
            self.assertTrue(self.task.switch("Bank")["ok"])


class SoundKeys(FastSetup):
    def test_they_need_no_window_and_say_how_loud_it_is(self):
        task = live_mode.Task("a bit louder", quiet)
        task.hwnd = None
        with patch.object(desktop_apps.keys, "tap") as tap, patch.object(live_mode.mic, "pc_volume", return_value=(46, False)):
            result = task.act("press_keys", {"keys": "volumeup, volumeup, AudioVolumeUp"})
            self.assertEqual([c.args for c in tap.call_args_list], [("volumeup",)] * 3)
            self.assertIn("46 of 100", result["check"])
            tap.reset_mock()
            self.assertTrue(task.act("press_keys", {"keys": "MediaStop"})["ok"])
            tap.assert_called_once_with("mediastop")

    def test_every_other_key_goes_its_usual_way(self):
        for keys in ("ctrl+s", "volumeup, ctrl+s", "stop", "enter", "", "nonsense+key"):
            self.assertEqual(live_mode.sound_keys(keys), [], keys)

    def test_never_more_than_the_whole_way(self):
        task = live_mode.Task("full volume", quiet)
        with patch.object(desktop_apps.keys, "tap") as tap, patch.object(live_mode.mic, "pc_volume", return_value=None):
            self.assertEqual(task.act("press_keys", {"keys": ", ".join(["volumeup"] * 80)}), {"ok": True})
        self.assertEqual(tap.call_count, live_mode.SOUND_PRESSES)


class NoNeedlessWaits(FastSetup):
    keep_look = True

    def wait(self, task, loading):
        clock, n = [0.0], [0]

        def look():
            n[0] += 1
            return bytes([(n[0] * 60) % 256]) * 400  # a video
        with patch.object(task, "look", side_effect=look), patch.object(agent, "stopping", return_value=None), patch.object(live_mode, "is_browser", return_value=True), \
             patch.object(live_mode.page_events, "loading", side_effect=lambda hwnd: loading(clock[0])), \
             patch.object(live_mode.time, "time", side_effect=lambda: clock[0]), \
             patch.object(live_mode.time, "sleep", side_effect=lambda s: clock.__setitem__(0, clock[0] + s)):
            return task.wait(5, "the page")

    def test_a_video_on_a_loaded_page_isnt_waited_for(self):
        task = live_mode.Task("p", quiet)
        task.hwnd = WINDOW
        self.assertLessEqual(self.wait(task, lambda now: False)["waited_seconds"], live_mode.WAIT_STILL + 0.6)
        self.assertLessEqual(self.wait(task, lambda now: now < 2)["waited_seconds"], 2 + live_mode.WAIT_STILL + 0.6)  # loading first
        self.assertGreaterEqual(self.wait(task, lambda now: True)["waited_seconds"], 4.9)
        self.assertGreaterEqual(self.wait(task, lambda now: None)["waited_seconds"], 4.9)  # the browser doesn't say
        task.waits = 1  # asked to wait again: an upload gets its whole time
        self.assertGreaterEqual(self.wait(task, lambda now: False)["waited_seconds"], 4.9)

    def test_chromes_word_isnt_waited_for_in_a_window_it_tells_nothing_about(self):
        self.start(patch.object(chrome_agents.chrome_bridge, "connected", return_value=True))
        self.addCleanup(chrome_agents._windows.pop, 77, None)
        self.addCleanup(chrome_agents._silent.discard, 31)
        self.addCleanup(chrome_agents._pages.pop, 31, None)
        chrome_agents.own(77, 31, "urPal", "#ff7a30", told=False)
        began = time.time()
        self.assertIsNone(chrome_agents.visited(77, time.time(), "", 5))
        self.assertLess(time.time() - began, 0.5)
        chrome_agents._page({"window": 31, "status": "loading", "url": "https://example.com"})
        self.assertTrue(chrome_agents.visited(77, 0, "", 1))  # it does tell: believed again
        chrome_agents._pages[31].clear()
        chrome_agents.own(77, 31, "urPal", "#ff7a30")
        self.assertIs(chrome_agents.visited(77, time.time(), "", 0.05), False)


class ClosingTabs(unittest.TestCase):
    """"Close all tabs" closed every window there was, the app they were talking in too."""
    SHOWN = {1: ("News - Google Chrome", "chrome"), 2: ("Plan \u2014 Claude", "claude"), 3: ("Shop - Google Chrome", "chrome")}

    def close(self, prompt, shown, *calls):
        task, gone = live_mode.Task(prompt, quiet), []
        with patch.object(live_mode, "closable", return_value=list(shown)), patch.object(agent, "log_line"), \
             patch.object(live_mode, "ask_to_close", side_effect=lambda hs: (gone.extend(hs) or [], [])), \
             patch.object(desktop_apps, "describe", side_effect=lambda h: dict(zip(("title", "app"), shown[h]))):
            return [task.act("close_windows", {"keep": [], **more}) for more in calls], gone

    def test_tabs_are_the_browsers_windows_only(self):
        (result,), gone = self.close("close all tabs", self.SHOWN, {"what": "tabs"})
        self.assertEqual((result["ok"], gone), (True, [1, 3]))

    def test_everything_is_asked_about_once_when_that_is_more_than_the_browser(self):
        (first, second), gone = self.close("close all of them", self.SHOWN, {"what": "everything"}, {"what": "everything"})
        self.assertEqual((first["ok"], second["ok"], gone), (False, True, [1, 2, 3]))
        self.assertIn("Claude too", first["error"])

    def test_no_question_when_it_makes_no_difference(self):
        for shown in ({n: self.SHOWN[n] for n in (1, 3)}, {2: self.SHOWN[2]}):
            (result,), gone = self.close("close all of them", shown, {"what": "everything"})
            self.assertEqual((result["ok"], gone), (True, list(shown)))

    def test_one_question_not_two(self):
        (first, second), gone = self.close("close everything and open Claude", self.SHOWN, {"what": "everything"}, {"what": "everything"})
        self.assertIn("names Claude", first["error"])
        self.assertIn("what is tabs", first["error"])
        self.assertEqual((second["ok"], gone), (True, [1, 2, 3]))


class SeveralAtOnce(OnlyWithACard):
    def several(self, **more):
        items = {1: dict(SEND, name="Rojo", rect=(10, 10, 50, 30)), 2: dict(SEND, name="Enviar")}
        self.task.marks = [items]
        with patch.object(live_mode.Task, "named_exactly", side_effect=lambda n: next(((k, i) for k, i in items.items() if i["name"] == n), None)), \
             patch.object(live_mode.Task, "moved_away", return_value=""):
            return self.task.click_several("Chat", [{"mark": 1, "name": "Rojo"}, {"mark": 2, "name": "Enviar", **more}])

    def test_a_final_button_in_any_language_is_never_one_of_them(self):
        result = self.several(final=True)
        self.assertEqual((result["ok"], self.asked), (False, []))  # not even the first
        self.assertIn("'Enviar' is a final button", result["error"])

    def test_the_others_go_as_before(self):
        self.assertTrue(self.several()["ok"])
        self.assertEqual([name for name, _ in self.asked], ["Rojo", "Enviar"])


class AddingToItsOwnFile(FastSetup):
    """"Write that in the Notepad too": refused first, as the file was saved already."""

    def type(self, prompt, **more):
        task = live_mode.Task(prompt, quiet)
        task.hwnd = WINDOW
        with patch.object(live_mode.Task, "saved_document", return_value="list.txt"), patch.object(live_mode.Task, "changes_here", return_value=False), \
             patch.object(live_mode.Task, "foreign_text", return_value=False), patch.object(live_mode, "is_browser", return_value=False), \
             patch.object(live_mode, "program_of", return_value="notepad.exe"), patch.object(agent, "type_in_window", return_value={"ok": True, "verified": True}) as typed:
            result = task.act("type_text", {"text": "and a kilo of apples", **more})
        return result, typed.called

    def test_keep_says_that_it_is_this_file(self):
        self.assertTrue(self.type("write that in there too", over="keep")[1])

    def test_without_it_or_with_a_file_still_to_make_it_is_asked(self):
        for prompt, more in (("write that in there too", {}), ("save pears as a.txt and apples as b.txt", {"over": "keep"})):
            result, typed = self.type(prompt, **more)
            self.assertEqual((result["ok"], typed), (False, False), prompt)
            self.assertIn("already saved as 'list.txt'", result["error"])


class ThisPc(unittest.TestCase):
    def test_nothing_keeps_it_out_of_the_pcs_own_settings(self):
        for text in (live_mode.SYSTEM, live_mode.NOT_FOUND_YET):
            self.assertNotIn("never open a Settings page", text)
            self.assertIn("never open a site's settings", text)
        self.assertIn("Settings app", live_mode.SYSTEM)
        self.assertIn("open_app", live_mode.CANT_YET.format(look="", agents=""))


class SeenAlready(FastSetup):
    """Every Send after typing was held back once, to show what was typed. The picture after typing had shown it."""

    def test_the_picture_after_typing_is_enough(self):
        left = []
        self.controls = [control("textbox", "Message", 400, 600), control("button", "Send", 700, 600)]

        def act(task, name, args):
            left.append((name, getattr(agent.TASK, "unchecked_typing", None)))
            agent.TASK.unchecked_typing = name == "type_text" or getattr(agent.TASK, "unchecked_typing", False)
            return {"ok": True}
        with patch.object(live_mode.Task, "act", autospec=True, side_effect=act):
            self.fast("type hello in the chat box and click on Send", [call("type_text", text="hello"), call("click", name="Send", mark=2), call("done", reply="There.")])
        self.assertEqual(left[:2], [("type_text", left[0][1]), ("click", False)])

    def test_both_in_one_message_are_still_held(self):
        left = []

        def act(task, name, args):
            left.append((name, getattr(agent.TASK, "unchecked_typing", None)))
            agent.TASK.unchecked_typing = name == "type_text" or getattr(agent.TASK, "unchecked_typing", False)
            return {"ok": True}
        both = {"toolCall": {"functionCalls": [{"id": "a", "name": "type_text", "args": {"text": "hello"}}, {"id": "b", "name": "click", "args": {"name": "Send"}}]}}
        with patch.object(live_mode.Task, "act", autospec=True, side_effect=act):
            self.fast("type hello in the chat box and click on Send", [both, call("done", reply="There.")])
        self.assertIn(("click", True), left)


class WaitsThatEnd(NoNeedlessWaits):
    def again(self, *args, talking=None):
        clock, n = [0.0], [0]
        task = live_mode.Task("p", quiet)
        task.hwnd, task.waits = WINDOW, 1
        if talking:
            task.talking = lambda: talking(clock[0])

        def look():
            n[0] += 1
            return bytes([(n[0] * 60) % 256]) * 400
        with patch.object(task, "look", side_effect=look), patch.object(agent, "stopping", return_value=None), patch.object(live_mode, "is_browser", return_value=True), \
             patch.object(live_mode.page_events, "loading", return_value=False), patch.object(live_mode.time, "time", side_effect=lambda: clock[0]), \
             patch.object(live_mode.time, "sleep", side_effect=lambda s: clock.__setitem__(0, clock[0] + s)):
            return task.wait(*args)

    def test_a_second_wait_for_nothing_in_particular_is_short(self):
        self.assertLessEqual(self.again(None)["waited_seconds"], live_mode.WAIT_STILL + 0.6)
        self.assertGreaterEqual(self.again(None, "the upload")["waited_seconds"], live_mode.WAIT_DEFAULT - 0.1)
        self.assertGreaterEqual(self.again(8)["waited_seconds"], 7.9)

    def test_it_ends_when_the_user_speaks(self):
        result = self.again(8, "the upload", talking=lambda now: now > 1)
        self.assertLessEqual(result["waited_seconds"], 1.6)
        self.assertIn("the user is saying something", result["screen"])


class NothingToWaitFor(FastSetup):
    """After a step that was refused before anything was done, it waited as if a page would open."""

    def settle(self, worked, touched=False, part=None, declined=()):
        task, slept = live_mode.Task("p", quiet), []
        task.hwnd, task.part = WINDOW, part
        now = [(1, 1)]
        with patch.object(agent, "TASK", SimpleNamespace(watch_from=None, declined=set(declined))), patch.object(live_mode, "touches", side_effect=lambda: now[0]), \
             patch.object(live_mode, "SETTLE", 0.2), patch.object(live_mode, "is_browser", return_value=False), patch.object(live_mode.time, "sleep", side_effect=slept.append):
            task.touch = live_mode.touches()
            now[0] = (2, 1) if touched else now[0]
            task.settle("click", {"name": "Send"}, "Chat", worked)
        return sum(slept)

    def test_refused_and_nothing_touched(self):
        self.assertEqual(self.settle(False), 0)
        self.assertEqual(self.settle(False, touched=True, declined=("click",)), 0)  # the user said no

    def test_everything_else_waits_as_before(self):
        for case in ({"worked": True}, {"worked": False, "touched": True}, {"worked": False, "part": "one"}):
            self.assertGreaterEqual(self.settle(**case), 0.2, case)

    def test_a_press_without_the_mouse_counts(self):
        before = live_mode.touches()
        with ui_tree._turn():
            pass
        self.assertNotEqual(live_mode.touches(), before)


class ASmallPage(unittest.TestCase):
    """"Who's using Chrome?" was taken for an app that hasn't woken up yet: 2.4 s."""

    def looks(self, *lists):
        lists, waits = list(lists), []
        with patch.object(ui_tree, "_once", side_effect=lambda hwnd, wait: list(lists.pop(0) if len(lists) > 1 else lists[0])), \
             patch.object(ui_tree.time, "sleep", side_effect=waits.append), patch.object(ui_tree, "WOKEN", set()):
            return len(ui_tree.controls(5)), round(sum(waits), 1)

    PAGE = thing("document", "Who's using Chrome?", (0, 0, 900, 700))
    PEOPLE = [thing("button", f"Open profile {n}", (100 * n, 300, 100 * n + 80, 380)) for n in range(1, 5)]

    def test_it_is_there_once_it_stays_the_same(self):
        self.assertEqual(self.looks([self.PAGE, *self.PEOPLE]), (5, 0.4))
        self.assertEqual(self.looks([self.PAGE], [self.PAGE, *self.PEOPLE[:2]], [self.PAGE, *self.PEOPLE]), (5, 1.2))  # still being built

    def test_an_app_that_shows_only_its_own_buttons_is_asleep(self):
        buttons = [thing("button", name, (700 + 60 * n, 0, 760 + 60 * n, 40)) for n, name in enumerate(("Minimize", "Restore", "Close"))]
        self.assertEqual(self.looks([self.PAGE, *buttons]), (4, 2.4))


if __name__ == "__main__":
    unittest.main()
