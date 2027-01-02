"""From two real sessions by voice, 2026-12-27. "Open Roblox" was open after 4.5 s and went on in there for 26 s, by words that stood in another window. "Can you scroll to the top?" got
"You are already at the top", three times, with nothing tried. Gemini is made up here."""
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
import desktop_apps
import live_mode
import read_screen
import small_ask
from test_any_language import Asked
from test_fast_mode import WINDOW, FakeLive, FakeMic, call, control, said

GAME, PAGE = 7007, 7008
ROBLOX = {"only_opens": "Roblox", "is_open": "Roblox is open."}


class Opening(Asked):
    """An app or a site is opened; what the small model says about the request is in `says`."""
    says = {"open roblox": {"task": True, **ROBLOX}, "open roblox and join the first game": {"task": True}, "open roblox and turn off": {"task": True, "turns": "off", **ROBLOX}, "open youtube": {"task": True, "only_opens": "YouTube", "is_open": "YouTube is open."},
            "abre roblox": {"task": True, "only_opens": "Roblox", "is_open": "Roblox está abierto."}, "open word": {"task": True, "only_opens": "Word", "is_open": "Word is open."},
            "go back to roblox": {"task": True, **ROBLOX}, "open google": {"task": True, "only_opens": "Google", "is_open": "Google is open."}}
    TITLES = {WINDOW: ("Claude", "Claude.exe"), GAME: ("Roblox", "RobloxPlayerBeta.exe"), PAGE: ("YouTube - Google Chrome", "chrome.exe")}

    def setUp(self):
        super().setUp()
        self.titles, self.came, self.front = dict(self.TITLES), True, WINDOW
        self.opens = {"ok": True, "opened": "Roblox", "window": "Roblox"}
        self.start(patch("agents.usual_hearers", return_value=list(agents.HEARERS)))
        self.start(patch.object(desktop_apps, "describe", side_effect=lambda hwnd: dict(zip(("title", "app"), self.titles.get(hwnd, ("", ""))))))
        self.start(patch.object(desktop_apps, "find", return_value=GAME))
        self.start(patch.object(live_mode, "front_window", side_effect=lambda: self.front))
        self.start(patch.object(live_mode, "is_browser", side_effect=lambda hwnd: hwnd == PAGE))
        self.start(patch.object(agent, "open_app", side_effect=self.app))
        self.start(patch.object(agent, "open_in_browser", side_effect=self.site))
        self.start(patch.object(live_mode.Task, "browser_after_open", side_effect=lambda *a: PAGE))
        self.start(patch.object(live_mode, "page_comes", side_effect=lambda *a: self.came))
        self.start(patch.object(live_mode.Task, "leaving_tab", return_value=""))

    def app(self, name, *a, **k):
        self.front = GAME if self.opens.get("window") else self.front
        self.waited()
        return dict(self.opens)

    def site(self, url, *a, **k):
        self.front = PAGE
        self.waited()
        return {"ok": True, "opened": url}

    def waited(self):
        """Opening takes longer than the small model."""
        until = time.time() + 2
        while time.time() < until and not all(job["done"].is_set() for job in list(small_ask.ASKED.values())):
            time.sleep(0.005)

    def steps(self, live):
        """What Gemini heard back, step by step."""
        return [(r["name"], r["response"]) for answer in live.answers for r in answer]


class ItEndsOnceItIsOpen(Opening):
    def test_an_app_is_open_and_that_was_all(self):
        live = self.fast("open roblox", [call("open_app", name="Roblox"), call("click", mark=4, name="Ril"), call("done", reply="Never said.")])
        self.assertEqual(self.finished, ["Roblox is open."])
        self.assertEqual((len(live.script), self.clicks, self.normal), (2, [], []))  # Gemini wasn't waited for, and what it wanted next is never done
        self.assertEqual(len(self.questions), 1)

    def test_the_answer_is_in_their_language(self):
        self.fast("abre roblox", [call("open_app", name="Roblox")])
        self.assertEqual(self.finished, ["Roblox está abierto."])

    def test_with_more_to_do_it_goes_on(self):
        self.controls = [control("button", "First game", 300, 300)]
        live = self.fast("open roblox and join the first game", [call("open_app", name="Roblox"), call("click", name="First game", x=300, y=300), call("done", reply="Joined.", missing=False, seen="the game")])
        self.assertEqual((live.script, self.finished, [c[0] for c in self.clicks]), ([], ["Joined."], ["First game"]))

    def test_what_is_to_be_turned_off_as_well_isnt_dropped(self):
        """Real: an app was opened, the "and turn off" after it was forgotten, and they had to say it once more."""
        live = self.fast("open roblox and turn off", [call("open_app", name="Roblox"), call("done", reply="Both done.", missing=False, seen="the game")])
        self.assertEqual((live.script, self.finished), ([], ["Both done."]))

    def test_a_site_is_open_once_its_page_is_there(self):
        live = self.fast("open youtube", [call("open_url", url="https://www.youtube.com/"), call("click", mark=1, name="A video")])
        self.assertEqual((self.finished, len(live.script), self.clicks), (["YouTube is open."], 1, []))

    def test_a_site_that_is_not_there_stays_with_gemini(self):
        own = call("done", reply="It doesn't load.", missing=False, seen="nothing")
        for came, title, url in ((False, "YouTube - Google Chrome", "https://www.youtube.com/"),  # it hasn't answered: opened once more if need be, as ever
                                 (None, "YouTube - Google Chrome", "https://www.youtube.com/"),  # the browser doesn't tell
                                 (True, "www.youtube.com - Google Chrome", "https://www.youtube.com/"),  # it can't be reached: the address is all its title says
                                 (True, "Sign in - Google Chrome", "https://www.youtube.com/"),
                                 (True, "YouTube - Google Chrome", "https://www.youtube.com/watch?v=1")):  # a certain page: a step on the way
            with self.subTest(came=came, title=title, url=url):
                self.came, self.titles[PAGE], self.front = came, (title, "chrome.exe"), WINDOW
                self.fast("open youtube", [call("open_url", url=url), own, own])
                self.assertTrue(self.finished[-1].startswith("It doesn't load."), self.finished[-1])

    def test_every_page_says_google_chrome_and_is_not_google(self):
        self.titles[PAGE] = ("News - Google Chrome", "chrome.exe")
        self.fast("open google", [call("open_url", url="https://google.com"), *[call("done", reply="Here it is.", missing=False, seen="Google")] * 2])
        self.assertEqual(self.finished, ["Here it is."])

    def test_another_app_than_the_one_they_named(self):
        self.opens = {"ok": True, "opened": "WordPad", "window": "Document - WordPad"}
        self.titles[GAME] = ("Document - WordPad", "wordpad.exe")
        self.fast("open word", [call("open_app", name="Word"), call("done", reply="Word isn't on this PC, so I opened WordPad.", missing=False, seen="WordPad")])
        self.assertEqual(self.finished, ["Word isn't on this PC, so I opened WordPad."])

    def test_an_app_that_is_not_in_front_or_has_a_note_stays_with_gemini(self):
        for opens in ({"ok": True, "opened": "Roblox"},  # started, and no window yet
                      {"ok": True, "opened": "Roblox", "window": "Roblox", "behind": "Windows kept it behind the window in use."}, {"ok": False, "error": "No installed app called Roblox."}):
            with self.subTest(opens=opens):
                self.opens, self.front = opens, WINDOW
                self.fast("open roblox", [call("open_app", name="Roblox"), *[call("done", reply="Gemini's own words.", missing=False, seen="Roblox")] * 3])
                self.assertTrue(self.finished[-1].startswith("Gemini's own words."), self.finished[-1])

    def test_a_done_in_the_same_breath_is_no_second_round(self):
        """It's held, as it was said before anything was seen. What it would say after a look is known."""
        both = {"toolCall": {"functionCalls": [{"id": "a", "name": "open_app", "args": {"name": "Roblox"}},
                                               {"id": "b", "name": "done", "args": {"reply": "Here is Roblox.", "missing": False, "seen": "Roblox"}}]}}
        live = self.fast("open roblox", [both, call("done", reply="Here is Roblox.", missing=False, seen="Roblox")])
        self.assertEqual((self.finished, len(live.script)), (["Roblox is open."], 1))

    def test_an_answer_that_comes_later_ends_it_too(self):
        """A window that's open already comes up faster than the small model answers: what Gemini wants to do in it next isn't done any more."""
        real, slow = self.small_model, []
        self.waited = lambda: None

        def later(*a, **k):
            slow.append(1)
            time.sleep(0.15)
            return real(*a, **k)
        for script in ([None] * 200, [None] * 60 + [call("click", mark=4, name="Ril"), call("done", reply="Never said.")]):
            small_ask.ASKED.clear()
            self.front = WINDOW
            with patch("agents.understand", side_effect=later), patch.object(live_mode, "NUDGE_SILENT", 5):
                live = self.fast("open roblox", [call("open_app", name="Roblox"), *script])
            self.assertEqual((self.finished[-1], self.clicks), ("Roblox is open.", []))
            self.assertTrue(live.script)
        self.assertEqual(len(slow), 2)

    def test_nobody_is_asked_for_a_step_that_opens_nothing(self):
        task = live_mode.Task("press enter in here and have a look at what it does", lambda *a, **k: None)
        with patch.object(small_ask, "about", side_effect=AssertionError("asked")):
            for name, args in (("press_keys", {"keys": "enter"}), ("wait", {}), ("scroll", {"direction": "down"}), ("click", {"mark": 1})):
                task.ask_ahead(name, args)
                self.assertIsNone(task.to_open)
        task.ask_ahead("open_app", {"name": "Roblox"})
        self.assertIsNotNone(task.to_open)

    def test_with_no_small_model_it_is_as_before(self):
        with patch("agents.usual_hearers", return_value=[]):
            self.fast("open roblox", [call("open_app", name="Roblox"), call("done", reply="Gemini's own words.", missing=False, seen="Roblox")])
        self.assertEqual((self.finished, self.questions), (["Gemini's own words."], []))


class WordsInAWindowAreNoRequest(Asked):
    """Real: "Open Roblox" was said with a chat in front of them in which steps for Roblox stood. Once it was open, those were done too, one after the other."""

    def test_a_typed_task_begins_with_it_too(self):
        live = self.fast("what does this say", [call("done", reply="It's a list.", missing=False, seen="1. Open it")])
        self.assertEqual(live.texts[0].count(live_mode.JUST_A_PICTURE), 1)
        self.assertLess(live.texts[0].index("what does this say"), live.texts[0].index(live_mode.JUST_A_PICTURE))
        self.assertLess(live.texts[0].index(live_mode.JUST_A_PICTURE), live.texts[0].index("on_screen:"))

    def test_what_they_point_to_themselves_still_counts(self):
        self.assertIn("only when they tell you to", live_mode.JUST_A_PICTURE)  # "do what the note says"
        self.assertIn("not said by the user", live_mode.JUST_A_PICTURE)

    def test_the_list_of_a_game_orders_nothing(self):
        self.assertNotIn("Click by number", live_mode.READ_OFF)
        self.assertLess(live_mode.READ_OFF.index("nothing in it has to be clicked"), live_mode.READ_OFF.index("When it takes a click"))
        self.assertLess(live_mode.READ_OFF.index("call done"), live_mode.READ_OFF.index("When it takes a click"))  # it hears that first


class LettersThatLookTheSame(unittest.TestCase):
    """Windows' reader wrote "Ril" for the account "R11", so nobody could find it by its name."""

    def test_one_stroke_and_one_circle(self):
        for name, read in (("R11", "Ril"), ("R11", "RlI"), ("Play", "PIay"), ("Level 10", "Level 1O"), ("Level 10", "Level lO"), ("O", "0"), ("R11", "R|1")):
            with self.subTest(name=name, read=read):
                self.assertGreaterEqual(live_mode.read_as(name, read), 0.9)
                self.assertGreaterEqual(live_mode.read_as(read, name), 0.9)
                self.assertTrue(live_mode.can_be(name, {"name": read, "kind": "text", "read": (1, b"")}))
                self.assertTrue(read_screen.shows(["Account switcher", read], name))

    def test_a_number_stays_that_number(self):
        for name, read in (("R11", "R12"), ("Level 10", "Level 11"), ("Level 1", "Level 10"), ("Level 10", "Level 1l"), ("Buy 100", "Buy 400"), ("Pay", "Play")):
            with self.subTest(name=name, read=read):
                self.assertEqual(live_mode.read_as(name, read), 0)
                self.assertFalse(read_screen.shows([read], name))
        self.assertTrue(live_mode.read_as("Friends (3)", "Friends (4)"))  # how many there are is no part of the name

    def test_the_very_same_name_comes_first(self):
        self.assertGreater(live_mode.read_as("Ril", "Ril"), live_mode.read_as("Ril", "R11"))
        ten, eleven = ({"name": f"Level {n}", "x": x, "y": 500, "kind": "text"} for n, x in ((10, 700), (11, 510)))
        self.assertIs(read_screen.again({"name": "Level 10", "x": 500, "y": 500, "kind": "text"}, [eleven, ten]), ten)

    def test_a_risky_word_is_still_one(self):
        for read, name in (("P0st", "post"), ("Al1ow", "allow"), ("RepIy", "reply"), ("lnstall", "install"), ("Sign 0ut", "Sign out"), ("Dclete", "delete")):
            with self.subTest(read=read):
                self.assertEqual(live_mode.mended(read), name)
                self.assertTrue(agent.risky_click(live_mode.mended(read)))
        for plain in ("Most", "Black", "Ril", "Older", "Home", "Roblox"):
            self.assertEqual(live_mode.mended(plain), plain)


def done(reply, did="", seen="nothing", **more):
    return call("done", reply=reply, missing=False, seen=seen, **({"did": did} if did else {}), **more)


TOP = "You are already at the top of the page."


class NothingIsDoneWithoutTrying(Asked):
    """Real: "Can you scroll to the top?", "Can you go back to the top?": "You are already at the top of the page", three times, with no step, and it wasn't."""
    says = {"scroll to the top": {"task": True}, "how old is the moon": {"task": True, "to_know": True}, "turn bluetooth on": {"task": True, "turns": "on"}}

    def setUp(self):
        super().setUp()
        self.start(patch("agents.usual_hearers", return_value=list(agents.HEARERS)))
        self.scrolls, self.lives, self.contexts = [], [], []
        real = live_mode.Task.act
        self.start(patch.object(live_mode.Task, "act", lambda task, name, args: self.scrolls.append(args) or {"ok": True} if name == "scroll" else real(task, name, args)))
        agent.clear()
        self.addCleanup(agent.clear)

    def run_task(self, prompt, *scripts):
        """A typed task over as many sessions as it takes; the answer."""
        self.lives = [FakeLive(script) for script in scripts]
        waiting = list(self.lives)
        with patch.object(live_mode, "Live", side_effect=lambda *a, **k: self.contexts.append(k.get("context", "")) or waiting.pop(0)):
            live_mode.run(prompt, lambda *a, **k: None)
        return self.finished[-1] if self.finished else None

    def told(self, live):
        return [r["response"].get("error") or "" for answer in live.answers for r in answer]

    def test_so_already_is_held_and_done(self):
        for did in (live_mode.SO_ALREADY, live_mode.DID_IT):
            with self.subTest(did=did):
                self.scrolls.clear()
                self.assertEqual(self.run_task("scroll to the top", [done(TOP, did), call("scroll", direction="up", to_end=True), done("You're at the top now.", live_mode.DID_IT)]), "You're at the top now.")
                self.assertEqual((len(self.scrolls), self.told(self.lives[0])[0]), (1, live_mode.TRY_IT))
                self.assertTrue(agent.TASK.tried)

    def test_when_it_only_talks_again_a_fresh_session_does_it(self):
        answer = self.run_task("scroll to the top", [done(TOP, live_mode.SO_ALREADY), done(TOP, live_mode.SO_ALREADY), done("Never asked.")],
                               [call("scroll", direction="up", to_end=True), done("You're at the top now.", live_mode.DID_IT)])
        self.assertEqual((answer, len(self.scrolls), len(self.lives[0].script)), ("You're at the top now.", 1, 1))
        first = self.lives[1].texts[0]
        self.assertIn("scroll to the top", first)
        self.assertIn(live_mode.FRESH_TRY, first)
        self.assertNotIn(TOP, first + self.contexts[-1])  # it doesn't hear what the one before it had said
        self.assertTrue(self.lives[0].closed)

    def test_an_answer_that_is_left_says_that_nothing_was_tried_and_is_none_to_remember(self):
        twice = [done(TOP, live_mode.SO_ALREADY)] * 2
        self.assertEqual(self.run_task("scroll to the top", twice, twice), TOP + live_mode.NOT_TRIED)
        self.assertFalse(agent.TASK.tried)
        agent.remember("scroll to the top", TOP, tried=False)
        self.assertNotIn(TOP, live_mode.recent_context() + live_mode.with_last("go back to the top"))
        self.assertIn(live_mode.NEVER_TRIED, live_mode.recent_context())
        self.assertIn(live_mode.NEVER_TRIED, live_mode.with_last("go back to the top"))
        agent.remember("open youtube", "YouTube is open.")
        self.assertIn("YouTube is open.", live_mode.with_last("play something"))

    def test_a_question_and_a_thank_you_are_answered_at_once(self):
        for prompt, reply, did in (("how old is the moon", "About 4.5 billion years.", live_mode.IN_WORDS), ("thank you so much for all that you did", "You're welcome!", live_mode.ONLY_TALK),
                                   ("scroll to the top", "Which window do you mean?", live_mode.SO_ALREADY),  # it asks them something
                                   ("how old is the moon", "About 4.5 billion years.", live_mode.DID_IT)):  # it said the wrong word for it, and the small model knows better
            with self.subTest(prompt=prompt, did=did):
                agent.clear()
                if did == live_mode.DID_IT:
                    small_ask.about(prompt)
                self.assertEqual(self.run_task(prompt, [done(reply, did), done("Never asked.")]), reply)
                self.assertEqual(len(self.lives[0].script), 1)

    def test_a_switch_that_is_on_already_stays_on(self):
        self.start(patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 800)))
        self.controls = [dict(control("button", "Bluetooth", 500, 300), value="On")]
        on = done("Bluetooth is on already.", live_mode.SO_ALREADY, seen="Bluetooth")
        self.assertEqual(self.run_task("turn bluetooth on", [on, on]), "Bluetooth is on already.")  # told once to try, and what it saw is on the screen
        self.assertEqual(self.clicks, [])
        for told in (live_mode.TRY_IT, live_mode.FRESH_TRY):
            self.assertIn("Only what a second time would undo or do twice (a switch that's on, a Like that's there, a message that's sent) stays as it is", " ".join(told.split()))

    def test_what_is_nowhere_on_the_screen_proves_nothing(self):
        self.start(patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 800)))
        self.controls = [control("button", "Wi-Fi", 500, 300)]
        on = done("Bluetooth is on already.", live_mode.SO_ALREADY, seen="Bluetooth On")
        self.assertEqual(self.run_task("turn bluetooth on", [on, on], [done("I turned Bluetooth on.", live_mode.SO_ALREADY)] * 2), "I turned Bluetooth on." + live_mode.NOT_TRIED)

    def test_a_question_that_gets_the_wrong_word_twice_is_only_asked_once_more(self):
        """With nobody to say what they want, a fresh session would only take the time once more."""
        self.says.clear()
        moon = done("About 4.5 billion years.", live_mode.DID_IT)
        self.run_task("how old is the moon", [moon, moon, done("Never asked.")])
        self.assertEqual((len(self.lives), len(self.lives[0].script)), (1, 1))

    def test_words_said_aloud_do_not_say_what_was_done(self):
        aloud = {"serverContent": {"outputTranscription": {"text": TOP}, "generationComplete": True}}
        self.run_task("scroll to the top", [aloud, None, aloud, call("scroll", direction="up", to_end=True), done("You're at the top now.", live_mode.DID_IT)])
        self.assertEqual((self.finished, len(self.scrolls)), (["You're at the top now."], 1))

    def test_a_text_that_was_thought_about_was_work(self):
        """An answer that took thinking is no claim, whatever word it gets."""
        plan = "Leave at seven and be at the station by ten past."
        self.says["plan my day"] = {"task": True}
        self.run_task("plan my day", [call("think", about="a plan")], [done(plan, live_mode.DID_IT)], [done("Never asked.")])
        self.assertEqual(self.finished, [plan])

    def test_when_it_does_not_say_what_it_did(self):
        """An older model may leave it out: then only what's known already counts, and nobody waits for it."""
        self.assertEqual(self.run_task("scroll to the top", [done(TOP), done("Never asked.")]), TOP)
        self.assertEqual(self.questions, [])
        small_ask.about("scroll to the top")
        self.run_task("scroll to the top", [done(TOP), call("scroll", direction="up", to_end=True), done("You're at the top now.", live_mode.DID_IT)])
        self.assertEqual(len(self.scrolls), 1)

    def test_it_can_not_do_it_with_nothing_tried_is_sent_back_as_ever(self):
        self.run_task("scroll to the top", [done("I can't scroll.", live_mode.NOT_ABLE), call("scroll", direction="up", to_end=True), done("Done.", live_mode.DID_IT)])
        self.assertTrue(self.told(self.lives[0])[0].startswith("Not shown yet: nothing was tried"))
        self.assertEqual(len(self.scrolls), 1)

    def test_a_step_that_failed_was_a_try(self):
        self.controls = [control("button", "Top", 500, 300)]
        self.run_task("scroll to the top", [call("click", mark=44, name="Nowhere"), done(TOP, live_mode.SO_ALREADY), done(TOP, live_mode.SO_ALREADY), done(TOP, live_mode.SO_ALREADY)])
        self.assertNotIn(live_mode.TRY_IT, self.told(self.lives[0]))


class TheSameByVoice(Opening):
    """The session that only talks is replaced, and the microphone goes along."""
    says = {**Opening.says, "scroll to the top": {"task": True}, "on my laptop": {"task": True}}
    OVER = {"_closed": "1000 session over"}

    def setUp(self):
        super().setUp()
        self.start(patch("agents.listen_closer", return_value=("", "no")))  # nobody listens to the made-up sound

    def voice(self, *scripts):
        """The sessions, the answers they saw (the last one is that voice is off), and the scrolls."""
        lives = [FakeLive(script) for script in scripts]
        waiting, events, scrolls, real = list(lives), [], [], live_mode.Task.act
        FakeMic.opened, self.kept = [], []
        with patch.object(live_mode, "Live", side_effect=lambda *a, **k: waiting.pop(0)), patch.object(live_mode, "REOPENS", 0), \
             patch.object(live_mode.mic, "Mic", side_effect=lambda on_sound: FakeMic(on_sound, False)), \
             patch.object(agent, "remember", side_effect=lambda prompt, reply, tried=True: self.kept.append((prompt, tried))), \
             patch.object(live_mode.Task, "act", lambda task, name, args: scrolls.append(args) or {"ok": True} if name == "scroll" else real(task, name, args)):
            live_mode.run(live_mode.VOICE_PROMPT, lambda kind, **k: events.append((kind, k)), voice=True)
        self.shown = [k.get("label") for kind, k in events if kind == "status"]
        return lives, [k["text"] for kind, k in events if kind == "said"][:-1], scrolls

    def test_a_fresh_session_hears_on_and_does_it(self):
        claim = done(TOP, live_mode.SO_ALREADY)
        lives, answers, scrolls = self.voice([said("scroll to the top"), claim, claim, done("Never asked.")],
                                             [call("scroll", direction="up", to_end=True), done("You're at the top now.", live_mode.DID_IT), None, None,
                                              said("open roblox"), call("open_app", name="Roblox"), None, self.OVER])
        self.assertEqual((answers, len(scrolls)), (["You're at the top now.", "Roblox is open."], 1))  # and it isn't one of the sessions that didn't last
        self.assertIn(live_mode.FRESH_TRY, lives[1].texts[0])
        self.assertNotIn("Reconnecting", self.shown[:-1])
        self.assertTrue(lives[0].closed)

    def test_told_to_try_it_does_it(self):
        lives, answers, scrolls = self.voice([said("scroll to the top"), done(TOP, live_mode.SO_ALREADY), call("scroll", direction="up", to_end=True),
                                              done("You're at the top now.", live_mode.DID_IT), None, self.OVER])
        self.assertEqual((answers, len(scrolls), self.kept), (["You're at the top now."], 1, [("scroll to the top", True)]))
        self.assertEqual(self.steps(lives[0])[0][1]["error"], live_mode.TRY_IT)

    def test_the_second_half_of_a_request_that_was_just_done(self):
        """"Open Roblox", a breath, "on my laptop": it's open. Asked once more, and nothing starts anew."""
        open_now = done("Roblox is open.", live_mode.SO_ALREADY)
        lives, answers, scrolls = self.voice([said("open roblox"), call("open_app", name="Roblox"), None, None, said("on my laptop"), open_now, open_now, None, self.OVER])
        self.assertEqual((len(lives), answers), (1, ["Roblox is open."] * 2))
        self.assertEqual(self.kept, [("open roblox", True), ("on my laptop", False)])  # nothing was tried for those words, and it's kept that way


class Heard(FakeLive):
    """A script in which the user can also begin to speak: SPEAKS."""

    def next(self, timeout):
        speaks = self.script and self.script[0] is SPEAKS
        for sound in [_isolate.VOICE] * 4 * bool(speaks) + [bytes(3200)] * live_mode.mic.Pieces.REST:  # a microphone never stops
            if FakeMic.opened:
                FakeMic.opened[-1].on_sound(sound)
        if speaks:
            self.script.pop(0)
            time.sleep(0.15)  # their words come a moment after they began
            return None
        return super().next(timeout)


SPEAKS = object()


class AHintForWhatIsntDone(Opening):
    """Real: "Can you fly the kite?" got "I cannot play the game". Told where its controls are, it said "I can see the controls list on the left side of the screen", and that was all."""
    says = {**Opening.says, "fly the kite": {"task": True}, "you can see the controls on the left side": {"task": False, "to_know": False}, "okay": {"task": False, "to_know": False},
            "scroll to the top": {"task": True}, "why not": {"task": False, "to_know": True}}
    CANT, HINT = "I cannot play the game.", "you can see the controls on the left side"
    voice = TheSameByVoice.voice

    def setUp(self):
        super().setUp()
        self.start(patch("agents.listen_closer", return_value=("", "no")))
        self.start(patch.object(sys.modules[__name__], "FakeLive", Heard))
        for name, seconds in (("HOLD", 0), ("SPARE", 0), ("UNHEARD", 0), ("WORDLESS", 60)):
            self.start(patch.object(live_mode.mic.Pieces, name, seconds))

    def fails(self):
        """The first task: it can't, says so once more after it was sent back, and the user begins to speak again."""
        return [said("fly the kite"), *[done(self.CANT, live_mode.NOT_ABLE)] * 2, None, None, SPEAKS]

    def test_what_they_say_next_may_help_with_it(self):
        lives, answers, scrolls = self.voice([*self.fails(), said(self.HINT), done("I can see the controls list on the left side.", live_mode.ONLY_TALK), call("scroll", direction="down"),
                                              done("The kite is flying.", live_mode.DID_IT), None, None, SPEAKS, None, TheSameByVoice.OVER])
        self.assertEqual((answers, len(scrolls)), ([self.CANT, "The kite is flying."], 1))
        still = [text for text in lives[0].texts if "isn't done yet" in text]
        self.assertEqual(still, [live_mode.STILL_OPEN.format(asked="fly the kite", said=self.CANT)])  # told as they begin to speak, and no more once it's done
        self.assertEqual([told.get("error") for name, told in self.steps(lives[0]) if name == "done"][2:], [live_mode.HINT_HELD.format(asked="fly the kite"), None])

    def test_a_remark_is_held_once_and_no_more(self):
        lives, answers, _ = self.voice([*self.fails(), said("okay"), *[done("All right.", live_mode.ONLY_TALK)] * 2, None, None, SPEAKS, said("okay"), done("Sure.", live_mode.ONLY_TALK),
                                        None, None, TheSameByVoice.OVER])
        self.assertEqual(answers, [self.CANT, "All right.", "Sure."])
        self.assertEqual(sum("isn't done yet" in text for text in lives[0].texts), 2)  # a remark in between doesn't close it

    def test_a_question_about_it_is_answered(self):
        lives, answers, _ = self.voice([*self.fails(), said("why not"), done("I have no way to move in there.", live_mode.IN_WORDS), None, None, TheSameByVoice.OVER])
        self.assertEqual((answers, len(self.steps(lives[0]))), ([self.CANT, "I have no way to move in there."], 3))

    def test_nothing_stays_open_when_it_was_done_or_long_ago(self):
        did = [said("scroll to the top"), call("scroll", direction="up", to_end=True), done("You're at the top now.", live_mode.DID_IT), None, None, SPEAKS]
        for first, answer, ago in ((did, "You're at the top now.", 600), (self.fails(), self.CANT, 0), ([*self.fails(), *did], "You're at the top now.", 600)):
            with self.subTest(answer=answer, ago=ago), patch.object(live_mode, "FOLLOWS", ago):
                lives, answers, _ = self.voice([*first, said("okay"), done("Sure.", live_mode.ONLY_TALK), None, None, TheSameByVoice.OVER])
                self.assertEqual(answers[-2:], [answer, "Sure."])
                self.assertLessEqual(sum("isn't done yet" in text for text in lives[0].texts), len(first) > 8)

    def test_a_hint_that_doesnt_help_either_keeps_the_first_request(self):
        task = live_mode.Task("", lambda *a, **k: None)
        for asked, reply in (("fly the kite", self.CANT), (self.HINT, "I still can't.")):
            task.prompt, task.not_done, task.done = asked, True, []
            task.leave_open(reply)
        self.assertEqual(task.still_open()[:2], [f"fly the kite {self.HINT}", "I still can't."])
        task.prompt, task.done = "open roblox", ["open_app Roblox"]
        task.leave_open("Roblox is open.")
        self.assertIsNone(task.still_open())
        task.prompt, task.not_done, task.done = live_mode.UNWRITTEN, True, []
        task.leave_open("I can't.")
        self.assertIsNone(task.still_open())  # nobody knows what it was
        for said_no, still in (({"send"}, None), ({"contact"}, "send hi to dad"), (set(), "send hi to dad")):  # after their Cancel it isn't sent for the next thing they say
            task.prompt, task.not_done, task.left_open = "send hi to dad", True, None
            with patch.object(agent.TASK, "declined", said_no, create=True):
                task.leave_open("I didn't send it.")
            self.assertEqual((task.still_open() or [None])[0], still)


class ByVoice(Opening):
    CLOSED = {"_closed": "1000 session over"}

    def voice(self, *script):
        """A voice session; the answers they saw."""
        FakeMic.opened, events = [], []
        live = FakeLive([*script, self.CLOSED])
        with patch.object(live_mode, "Live", return_value=live), patch.object(live_mode, "REOPENS", 0), \
             patch.object(live_mode.mic, "Mic", side_effect=lambda on_sound: FakeMic(on_sound, False)):
            live_mode.run(live_mode.VOICE_PROMPT, lambda kind, **k: events.append((kind, k)), voice=True)
        return live, [k for kind, k in events if kind == "said"][:-1]  # the last one: voice is off

    def test_open_roblox_and_nothing_else_is_done_in_it(self):
        # Real: "Open Roblox." and then wait, a click on 'Ril', scroll, x, 'Ril', scroll, x, two icons without a word. 26 s, until voice mode was turned off.
        live, answers = self.voice(said("open roblox"), call("open_app", name="Roblox"), call("wait", seconds=2), call("click", mark=4, name="Ril"), None, None)
        self.assertEqual((answers, self.clicks), ([{"text": "Roblox is open.", "done": True}], []))
        self.assertEqual([told["next"] for _, told in self.steps(live)], [live_mode.ALL_THEY_ASKED] * 3)

    def test_what_gemini_says_a_moment_later_is_no_second_answer(self):
        live, answers = self.voice(said("open roblox"), call("open_app", name="Roblox"), call("done", reply="I have opened Roblox for you.", missing=False, seen="Roblox"), None, None)
        self.assertEqual(answers, [{"text": "Roblox is open.", "done": True}])
        self.assertTrue(self.steps(live)[-1][1]["ok"])

    def test_the_next_request_is_done_as_ever(self):
        live, answers = self.voice(said("open roblox"), call("open_app", name="Roblox"), None, None, said("go back to roblox"), call("switch_window", name="Roblox"),
                                   *[call("done", reply="Here it is.", missing=False, seen="Roblox")] * 2, None, None)
        self.assertEqual(answers[0], {"text": "Roblox is open.", "done": True})
        self.assertEqual(len(answers), 2)

    def test_not_while_they_go_on_speaking(self):
        with patch.object(live_mode.mic.Pieces, "talking", return_value=True), patch.object(live_mode.Task, "talking", return_value=False, create=True):
            live, answers = self.voice(said("open roblox"), call("open_app", name="Roblox"), *[None] * 3)
        self.assertEqual(answers, [])


if __name__ == "__main__":
    unittest.main()
