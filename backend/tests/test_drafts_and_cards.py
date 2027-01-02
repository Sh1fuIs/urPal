"""New words take an old draft's place, also in an editor that ignores a script's delete; no made-up words and no wrong chat; no card where Enter only searches or starts something; and an app
that only asks back whether it should close is closed. All from one real session."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import json
import shutil
import subprocess
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import agent
import chrome_agents
import desktop_apps
import live_mode
import small_ask
import ui_focus
import read_screen
import test_any_language
import test_drafts_and_claims
from test_fast_mode import WINDOW, FastSetup, control, quiet

SOURCE = Path(__file__).resolve().parents[2] / "extension/agents.js"
PAGE = """
// An editor that keeps its own copy of the text and of the selection, as chat pages do: it hears of a selection a moment after the page has made it, takes typed words over what it
// believes is selected, shows them a moment later, and what a script deletes it doesn't hear of at all (it only lets go of the selection then).
const editor = (held, more = {}) => {
  let model = held, shown = held, seen = [held.length, held.length], page = null, listeners = []
  const say = () => { page = [0, shown.length]; setTimeout(() => { if (page) seen = [0, model.length]; listeners.forEach(one => one()) }, more.hears ?? 1).unref() }
  const el = { tagName: 'DIV', isContentEditable: true, isConnected: true, get innerText() { return shown } }
  const log = []
  globalThis.document = { hidden: !!more.hidden, activeElement: el, body: {},
    addEventListener: (what, one) => listeners.push(one), removeEventListener: (what, one) => { listeners = listeners.filter(l => l !== one) },
    createRange: () => ({ selectNodeContents() {} }), getSelection: () => ({ toString: () => page ? shown : '', removeAllRanges() { page = null }, addRange() { say() } }),
    execCommand: (what, _, words) => {
      log.push(what === 'delete' ? 'delete' : words)
      page = null
      if (what === 'delete') { seen = [model.length, model.length]; return true }
      model = model.slice(0, seen[0]) + words + model.slice(seen[1])
      seen = [seen[0] + words.length, seen[0] + words.length]
      if (more.back && log.length === 1) { model = model + held; }
      setTimeout(() => { shown = model }, 1)
      return true } }
  return { log, text: () => model }
}
const run = async (text, held, more = {}) => {
  const page = editor(held, more), began = performance.now()
  const got = await pageType(text, true, false)
  await new Promise(r => setTimeout(r, 5))
  return { got, text: page.text(), log: page.log, took: performance.now() - began }
}
"""


def in_the_page(body, *runs):
    script = f"{body}{PAGE}\n;(async () => console.log(JSON.stringify([{', '.join(f'await run({one})' for one in runs)}])))()"
    return json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", check=True).stdout)


@unittest.skipUnless(shutil.which("node"), "needs node")
class AnEditorOfItsOwn(unittest.TestCase):
    """Real: WhatsApp's box in Chrome. "see you at 5" stood there, and what went out would have been both."""

    def setUp(self):
        source = SOURCE.read_text(encoding="utf-8")
        body = source[source.index("async function pageType("):]
        self.body = body[:body.index("\n}\n") + 3]

    def test_new_words_take_the_old_ones_place(self):
        long = "x" * 1200
        out = in_the_page(self.body, "'running late', 'see you at 5'", "'see you at 6', 'see you at 5'", "'* one', 'old\\ndraft\\nlines'", "'hi there', 'old', { hidden: true }", f"'{long}', 'old'",
                          "'hello', ''")
        self.assertEqual([o["text"] for o in out], ["running late", "see you at 6", "* one", "hi there", long, "hello"])
        self.assertTrue(all(o["got"] == {"ok": True, "verified": True} for o in out), [o["got"] for o in out])
        self.assertNotIn("delete", sum((o["log"] for o in out), []))

    def test_an_editor_that_hears_late_or_puts_the_draft_back_gets_the_words_once_more(self):
        late, back = in_the_page(self.body, "'running late', 'see you at 5', { hears: 30 }", "'running late', 'see you at 5', { back: true }")
        self.assertEqual((late["text"], late["got"]["ok"]), ("running late", True))
        self.assertEqual((back["text"], back["got"]["ok"]), ("running late", True))

    def test_one_that_never_hears_of_it_is_left_to_the_real_keys(self):
        never, = in_the_page(self.body, "'running late', 'see you at 5', { hears: 5000 }")
        self.assertFalse(never["got"]["ok"])  # chrome_agents.type_in gives None then, and the keyboard does it, checked
        self.assertLess(never["took"], 1500)

    def test_the_old_way_would_be_noticed(self):
        told = "else if (had) await allNoticed()"
        self.assertIn(told, self.body)
        broken, = in_the_page(self.body.replace(told, "else if (had) { all(); put('') }").replace("had && !field && left()", "false"), "'running late', 'see you at 5'")
        self.assertEqual(broken["text"], "see you at 5running late")

    def test_the_browser_loads_it_anew(self):
        version = json.loads((SOURCE.parent / "manifest.json").read_text(encoding="utf-8"))["version"]
        self.assertGreaterEqual(tuple(map(int, version.split("."))), (1, 4, 7))  # Chrome keeps the old one until the number goes up


class TheKeyboardToo(unittest.TestCase):
    """The same with real keys, in any other app: a ctrl+a that went by unnoticed."""

    def go(self, text, box, misses=1, reads=True, replace=True, completes=""):
        state = {"box": box, "sel": False, "misses": misses, "pasted": 0}

        def letters(words):
            state["box"] = ("" if state["sel"] else state["box"].removesuffix(completes) if completes else state["box"]) + words + completes
            state["sel"] = False

        def tap(*combo):
            if combo == ("ctrl", "a"):
                state["misses"] -= 1
                state["sel"] = state["misses"] < 0
            elif combo == ("backspace",):
                state.update(box="" if state["sel"] else state["box"][:-1], sel=False)
            elif combo == ("ctrl", "v"):
                state["pasted"] += 1
                letters(text)
        with patch.object(desktop_apps, "bring_to_front", return_value=True), patch.object(desktop_apps.keys, "title", return_value="App"), patch.object(ui_focus, "focus_in_text_box", return_value=True), \
             patch.object(ui_focus, "focus_is_password", return_value=False), patch.object(desktop_apps, "control_text", side_effect=lambda h: state["box"] if reads else None), \
             patch.object(desktop_apps.keys, "tap", side_effect=tap), patch.object(desktop_apps.keys, "send_letters", side_effect=letters), patch.object(desktop_apps.keys, "set_clipboard"), \
             patch.object(desktop_apps.keys, "get_clipboard", return_value=""), patch.object(desktop_apps, "PASTE_WAIT", 0.05), patch.object(desktop_apps.keys, "focused_text", return_value=None), \
             patch.object(chrome_agents, "type_in", return_value=None), patch.object(desktop_apps.user32, "GetForegroundWindow", return_value=5), patch.object(desktop_apps, "focus_is_document", return_value=False):
            return desktop_apps.type_into(5, text, replace=replace), state

    def test_a_missed_select_all_is_put_right(self):
        result, state = self.go("running late", "see you at 5")
        self.assertEqual((result["ok"], state["box"]), (True, "running late"))

    def test_nothing_is_said_to_be_right_with_the_old_words_beside(self):
        result, state = self.go("running late", "see you at 5", misses=99)
        self.assertFalse(result["ok"], (result, state))

    def test_what_counts_as_left_over(self):
        for seen, text, old, left in (("see you at 5running late", "running late", "see you at 5", True), ("running late", "running late", "see you at 5", False), ("running late", "running late", "", False),
                                      ("running late\u200b", "running late", "late", False), ("see you at 6", "see you at 6", "see you at 5", False), ("github.com/urpal/issues", "github.com", "news.example", False),
                                      ("something else", "running late", "see you at 5", False), (None, "running late", "see you at 5", False)):
            with self.subTest(seen=seen):
                self.assertEqual(desktop_apps.left_over(seen, text, old), left)


class TypedOnce(FastSetup):
    """Real: one sentence for a chat was typed five times in 11 s, because urPal's own notes pushed it to."""

    def setUp(self):
        box = test_drafts_and_claims.Box("test_a_draft_is_told_once_and_then_becomes_one_message")  # the box from there, without running its tests again
        box.setUp()
        self.addCleanup(box.doCleanups)
        self.box, self.type = box, box.type

    def test_the_same_words_that_stand_there_arent_typed_again(self):
        self.assertTrue(self.type("I'm running late, sorry")["ok"])
        with patch.object(desktop_apps, "box_holds", side_effect=lambda hwnd: self.box.held):
            for more in ({}, {"over": "replace"}, {}):
                result = self.type("I'm running late, sorry", **more)
                self.assertTrue(result["ok"], result)
                self.assertIn("wasn't typed again", result["check"])
        self.assertEqual(self.box.held, "I'm running late, sorry")

    def test_a_better_version_takes_the_first_ones_place_without_a_word(self):
        self.type("I'm late")
        with patch.object(desktop_apps, "box_holds", side_effect=lambda hwnd: self.box.held):
            result = self.type("I'm late, start without me")
        self.assertEqual((self.box.held, "check" in result), ("I'm late, start without me", False))  # its own words: nothing to put back

    def test_somebody_elses_draft_is_told(self):
        self.box.held = "see you at 5"
        said = self.type("I'm late")["check"]
        self.assertIn("see you at 5", said)
        self.assertNotIn("keep", said)


class Chats(test_any_language.Asked):
    """A chat page with one box for the message."""
    says = {"send a message to my dad": {"writes_to": "my dad", "no_words": True}, "tell my dad I'm running late": {"writes_to": "my dad"}, "write something nice to Priya": {"writes_to": "Priya"},
            "tell it to check the logs": {}, "tell Claude to check the logs": {"writes_to": "Claude"}}
    boxes = {"Type a message to Aunt Mia": "another", "Type a message to Suresh Kumar": "unclear", "Type a message to Papa": "theirs", "Type a message to Priya Sharma": "theirs"}

    def setUp(self):
        super().setUp()
        self.wanted = []
        self.start(patch.object(desktop_apps, "focus_is_document", return_value=False))
        self.start(patch.object(live_mode.ui_tree, "focused_box", side_effect=lambda: {"kind": "textbox", "name": self.box}))
        self.box = "Type a message to Aunt Mia"

    def small_model(self, sound, words, fields=None, thinking="low", every=False, patient=False):
        if fields is small_ask.THEIRS:
            self.questions.append(words)
            self.wanted.append(next(name for name in self.boxes if name in words))
            return {"whose": self.boxes[self.wanted[-1]]}
        got = super().small_model(sound, words, fields, thinking, every, patient)
        return {"writes_to": "", "no_words": False, **got} if fields is small_ask.REQUEST else got

    def task(self, prompt, ahead=True):
        task = live_mode.Task(prompt, lambda *a, **k: None)
        task.hwnd = 5
        if ahead:  # as after a list with that box in it, a step before
            task.whose_boxes([control("textbox", self.box, 500, 900)])
            self.known()
            task.whose_boxes([control("textbox", self.box, 500, 900)])
            self.known()
        return task

    def known(self):
        for job in list(small_ask.ASKED.values()):
            job["done"].wait(2)

    def test_words_nobody_gave_arent_made_up(self):
        for box in self.boxes:
            self.box = box
            task = self.task("send a message to my dad")
            for text in ("Boston to Berlin", "Hi, how are you?"):
                with self.subTest(box=box, text=text):
                    said = task.not_for_this_box(text)
                    self.assertIn("doesn't say what to write", said)
                    self.assertIn("ask them", said)

    def test_it_never_types_into_somebody_elses_chat(self):
        task = self.task("tell my dad I'm running late")
        for _ in range(2):
            self.assertIn("'Type a message to Aunt Mia' goes to somebody else, and they want to write to my dad", task.not_for_this_box("I'm running late"))
        self.assertEqual(task.not_for_this_box("I'm running late"), "")  # a third time: the card shows where it goes
        for self.box in ("Type a message to Suresh Kumar", "Type a message to Papa"):
            self.assertEqual(self.task("tell my dad I'm running late").not_for_this_box("I'm running late"), "")

    def test_a_name_that_is_there_asks_nobody(self):
        self.box = "Type a message to Priya Sharma"
        self.assertEqual(self.task("write something nice to Priya").not_for_this_box("You did great today!"), "")
        self.assertEqual(self.wanted, [])

    def test_nobody_waits_when_the_words_are_theirs(self):
        self.box = "Prompt"

        def slow(*a, **k):
            time.sleep(0.6)
            return {**test_any_language.NOTHING, "writes_to": "Claude", "no_words": True}
        with patch("agents.understand", side_effect=slow):
            for words in ("tell it to check the logs", "tell Claude to check the logs"):
                task, began = self.task(words, ahead=False), time.time()
                task.whose_boxes([control("textbox", self.box, 500, 900)])  # the list a moment before: it's asked, and the answer isn't there yet
                self.assertEqual(task.not_for_this_box("check the logs"), "")
                self.assertLess(time.time() - began, 0.2)
                self.known()
                self.assertTrue(small_ask.known(words)["no_words"])
                self.assertEqual(task.not_for_this_box("check the logs"), "")  # what they said is typed, whatever the small model makes of it

    def test_a_box_for_anything_else_isnt_asked_about(self):
        self.box = "Search or start a new chat"
        task = self.task("send a message to my dad")
        self.assertEqual((task.not_for_this_box("Dad"), task.not_for_this_box("Papa 2")), ("", ""))
        with patch.object(desktop_apps, "focus_is_document", return_value=True):
            self.box = "Type a message to Aunt Mia"
            self.assertEqual(task.not_for_this_box("A page of my own"), "")

    def test_with_nobody_to_ask_its_as_before(self):
        small_ask.DOWN[0] = time.time() + 60
        self.assertEqual(self.task("send a message to my dad").not_for_this_box("Boston to Berlin"), "")
        self.assertEqual(self.task(live_mode.UNWRITTEN).not_for_this_box("Boston to Berlin"), "")

    def test_it_is_checked_before_anything_is_typed(self):
        typed = self.start(patch.object(agent, "type_in_window", return_value={"ok": True}))
        self.controls = [control("textbox", self.box, 500, 900)]
        task = self.task("send a message to my dad")
        said = task.act("type_text", {"text": "Boston to Berlin", "into": self.box, "enter": True})
        self.assertIn("doesn't say what to write", said["error"])
        self.box = "Prompt"
        self.controls = [control("textbox", self.box, 500, 900)]
        self.assertIn("doesn't say what to write", self.task("send a message to my dad").act("type_text", {"text": "Boston to Berlin"})["error"])
        typed.assert_not_called()
        self.assertTrue(self.task("tell it to check the logs").act("type_text", {"text": "check the logs"})["ok"])
        typed.assert_called_once()

    def test_whose_words_they_are(self):
        for text, request, theirs in (("check the logs", "tell it to check the logs", True), ("Check logs.", "can you tell it to check logs?", True), ("Boston to Berlin", "Send a message to my dad.", False),
                                      ("Hello Dad!", "Send a message to my dad", False), ("", "send it", False), ("I'm running late today", "tell him that I'm running late", True)):
            with self.subTest(text=text):
                self.assertEqual(live_mode.in_their_words(text, request), theirs)
        for whom, name, there in (("Priya", "Type a message to Priya Sharma", True), ("ana", "Type a message to Anand", False), ("", "Type a message to Priya", False), ("my dad", "Type a message to Dad", False),
                                  ("team group", "Message Team Group", True)):
            self.assertEqual(live_mode.in_name(whom, name), there, (whom, name))


class InAGame(FastSetup):
    """A game's search box, and its Enter. Real: four cards for one word, two of them for an Enter with nothing typed."""

    def setUp(self):
        super().setUp()
        self.cards, self.pressed, self.written = [], [], ["Search", "Moments", "Play"]

        def typed(where, text, *a, **k):
            agent.TASK.typed = [*(getattr(agent.TASK, "typed", None) or []), text]
            return {"ok": True}

        def asked(where, keys, explanation, emit, prompt, just_before=None, final=False):
            self.cards.append(explanation)
            if self.allowed and just_before:
                just_before()
            return {"ok": self.allowed}

        def read(hwnd, box, last=None, meanwhile=None):
            if meanwhile:
                meanwhile()
            return SimpleNamespace(hwnd=hwnd, box=box, why="", own=None, says_chosen=list, items=[
                {"kind": "words", "name": name, "x": 100, "y": 200 + 100 * n, "rect": (60, 184 + 100 * n, 140, 216 + 100 * n), "enabled": True, "size": (80, 32), "read": (4, b"")} for n, name in enumerate(self.written)])
        self.allowed, self.wants = True, {"send_it": False}
        user32 = desktop_apps.user32
        for p in (patch.object(agent, "type_in_window", side_effect=typed), patch.object(agent, "press_keys", side_effect=asked), patch.object(live_mode.ui_tree, "focused_box", return_value={"kind": "textbox", "name": "Game"}),
                  patch.object(live_mode.ui_tree, "focused_value", return_value=""), patch.object(desktop_apps, "press", side_effect=lambda hwnd, combos, *a, **k: self.pressed.append([list(c) for c in combos]) or {"ok": True}),
                  patch.object(desktop_apps, "focused_in", return_value=7), patch.object(desktop_apps, "focus_is_document", return_value=False), patch.object(small_ask, "about", side_effect=lambda *a, **k: self.wants),
                  patch.object(small_ask, "box_for", return_value=None), patch.object(live_mode, "FIRST_RESULT_WAIT", 0), patch.object(live_mode.Task, "words_to_nowhere", return_value=""), patch.object(live_mode, "point_at"),
                  patch.object(live_mode.Task, "guessed_key", return_value=""),  # whether a key is a guess has its own tests (test_plays_with_keys.py)
                  patch.object(live_mode.Task, "nothing_there", return_value=False), patch.object(read_screen, "read", side_effect=read), patch.object(read_screen, "still", return_value=True),
                  patch.object(live_mode, "is_browser", return_value=False), patch.object(live_mode, "program_of", return_value="game.exe"), patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 1000)),
                  patch.object(user32, "WindowFromPoint", return_value=WINDOW), patch.object(user32, "GetAncestor", return_value=WINDOW), patch.object(user32, "GetForegroundWindow", return_value=WINDOW)):
            self.start(p)
        agent.TASK.typed = []
        self.addCleanup(setattr, agent.TASK, "typed", [])

    def new(self, said):
        self.task = live_mode.Task(said, quiet)
        self.task.hwnd = WINDOW
        self.task.listing()
        self.assertTrue(self.task.lists_nothing())

    def step(self, tool, **args):
        self.task.listing()
        return self.task.act(tool, args)

    def keys(self, keys):
        return self.task.act("press_keys", {"keys": keys})

    def test_enter_in_its_search_box_needs_no_card(self):
        for first in ({"name": "Search bar", "x": 104, "y": 203}, None):  # clicked just before, or named
            with self.subTest(first=first):
                self.new("search kite")
                if first:
                    self.assertTrue(self.step("click", **first)["ok"])
                self.assertTrue(self.step("type_text", text="kite", enter=True, **({} if first else {"into": "Search"}))["ok"])
                self.assertEqual(self.cards, [])
                self.assertEqual(self.pressed.pop(), [["enter"]])

    def test_its_chat_still_asks_with_the_words(self):
        self.written[0] = "Chat"
        for name in ("Chat", "Search bar"):  # what is written there counts, whatever Gemini calls it
            self.cards.clear()
            self.new("say hello in the chat")
            self.assertTrue(self.task.click_spot("Game", 100, 200, name, False, {}, False)["ok"])
            self.task.last_tool = "click"
            self.step("type_text", text="hello all", enter=True)
            self.assertEqual(len(self.cards), 1, name)
            self.assertIn("hello all", self.cards[0])

    def test_a_plain_enter_with_nothing_typed_needs_none(self):
        self.new("start the game")
        self.assertTrue(self.keys("enter")["ok"])
        self.assertEqual(self.cards, [])
        self.step("type_text", text="hello all", enter=True)  # somewhere in the game: nobody knows where it goes
        self.assertEqual(len(self.cards), 1)
        self.keys("enter")
        self.assertEqual(len(self.cards), 1)

    def test_whatever_was_written_since_brings_it_back(self):
        for keys in (["h", "i", "enter"], ["h, i", "enter"], ["enter, h, i", "enter"], ["shift+h", "left", "enter"]):
            with self.subTest(keys=keys):
                self.new("say hi")
                for one in keys:
                    self.cards.clear()
                    self.keys(one)
                self.assertEqual(self.cards, ["Press Enter? It may send what's typed. It goes into: Game."])
        self.cards.clear()
        self.keys("enter")
        self.assertEqual(self.cards, [])

    def test_after_a_no_the_words_are_still_there_to_ask_about(self):
        self.allowed = False
        self.new("say hello")
        self.step("type_text", text="hello all", enter=True)
        self.keys("enter")
        self.assertEqual([("hello all" in card) for card in self.cards], [True, True])

    def test_when_they_ask_to_send_it_or_nobody_knows_the_card_comes(self):
        for wants in ({"send_it": True}, {}):
            self.cards.clear()
            self.wants = {"send_it": False}
            self.new("send it")
            self.step("type_text", text="kite", into="Search", enter=True)
            self.assertTrue(self.step("click", name="Play", x=100, y=400)["ok"])
            self.assertEqual(self.cards, [])
            self.wants = wants
            self.keys("enter")
            self.assertEqual(self.cards, ["Press Enter? It may send what's typed. It goes into: Game."])  # and never an old word

    def test_in_any_other_window_its_as_before(self):
        self.new("press enter")
        with patch.object(live_mode.Task, "lists_nothing", return_value=False), patch.object(live_mode.ui_tree, "focused_box", return_value={"kind": "textbox", "name": "Message"}):
            self.keys("enter")
        self.assertEqual(len(self.cards), 1)


class ItOnlyAsksBack(FastSetup):
    """Real: "close" and a game's name took four requests and 39 s. The game asked "Close?", and urPal took that for a question about unsaved work."""

    def setUp(self):
        super().setUp()
        self.words, self.answer, self.stays, self.asked, self.told = ["Close the game?", "Close", "Stay"], "only_closing", 1, [], []
        for p in (patch.object(live_mode, "closable", return_value=[WINDOW]), patch.object(live_mode, "ask_to_close", side_effect=self.close), patch.object(live_mode, "behind_a_question", return_value=False),
                  patch.object(desktop_apps, "describe", return_value={"title": "Game", "app": "game.exe"}), patch.object(agent, "bring_up"), patch.object(small_ask, "closing", side_effect=self.model),
                  patch.object(live_mode, "is_browser", return_value=False), patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 1000))):
            self.start(p)
        self.controls = [control("text", name, 500, 300 + 60 * n) for n, name in enumerate(self.words)]
        self.task = live_mode.Task("close the game", quiet)
        self.task.hwnd = 5  # another window: the user's own

    def close(self, windows):
        self.asked.append(list(windows))
        return ([], list(windows)) if len(self.asked) <= self.stays else (["Game"] * len(windows), [])

    def model(self, words):
        self.told.append(words)
        return self.answer

    def go(self, *words):
        if words:
            self.controls = [dict(one, name=name) for one, name in zip(self.controls, words)]
        self.asked.clear()
        self.told.clear()
        return self.task.act("close_windows", {"what": "app", "name": "Game", "keep": []})

    def test_it_is_told_once_more_and_closes(self):
        result = self.go()
        self.assertEqual((result["ok"], self.asked), (True, [[WINDOW], [WINDOW]]))
        self.assertEqual(self.told, ["Close the game? | Close | Stay"])
        self.assertEqual(self.task.hwnd, 5)  # the other window is still the one worked in

    def test_when_it_still_stays_its_own_button_needs_no_card_once(self):
        self.stays = 9
        result = self.go()
        self.assertEqual((result["ok"], result["error"], len(self.asked)), (False, live_mode.STILL_ASKS_BACK, 2))
        self.assertEqual(self.task.hwnd, WINDOW)
        cards, self.controls = [], [control("button", "Leave now", 500, 500)]
        with patch.object(agent, "click_in_window", side_effect=lambda *a, says_final=False, **k: cards.append(says_final) or {"ok": True}):
            for _ in range(2):
                self.task.listing()
                self.assertTrue(self.task.click("Game", {"name": "Leave now", "mark": 1, "final": True})["ok"])
        self.assertEqual(cards, [False, True])

    def test_whatever_could_be_lost_is_left_to_the_user(self):
        for self.answer in ("more", None):
            result = self.go()
            self.assertEqual((result["ok"], len(self.asked), self.task.may_close), (False, 1, None), self.answer)
            self.assertIn("never choose Save", result["error"])
        self.answer = "only_closing"  # whatever the small model would say
        for words in (("Do you want to save your changes?", "Save", "Cancel"), ("Unsaved work", "Quit", "Stay"), ("You will lose your progress", "Quit", "Stay")):
            result = self.go(*words)
            self.assertEqual((result["ok"], len(self.asked), self.told), (False, 1, []), words)
        with patch.object(live_mode.Task, "listed", side_effect=OSError("gone")):
            self.assertEqual((self.go()["ok"], len(self.asked)), (False, 1))

    def test_no_question_yet_is_looked_at_once_more_and_then_told_again(self):
        # Real: the game's question was read while it was still coming up, and "leave it to the user" was the answer. The same request 2 s later closed it.
        coming = [["Level 4", "Pause"], ["Level 4", "Pause", "Leave the game?", "Leave"]]
        self.start(patch.object(live_mode.Task, "words_shown", side_effect=lambda hwnd: " | ".join(coming[min(len(self.told), 1)])))
        self.start(patch.object(live_mode, "still_there", return_value=True))
        self.model = lambda words: self.told.append(words) or ("only_closing" if "Leave" in words else "nothing")
        self.start(patch.object(small_ask, "closing", side_effect=self.model))
        self.stays = 9
        self.assertEqual((self.go()["error"], len(self.asked), self.told), (live_mode.STILL_ASKS_BACK, 2, ["Level 4 | Pause", "Level 4 | Pause | Leave the game? | Leave"]))
        self.assertEqual(self.task.may_close, WINDOW)

    def test_a_window_that_never_asks_is_told_once_more_and_its_buttons_keep_their_card(self):
        self.answer, self.stays = "nothing", 9
        with patch.object(live_mode, "still_there", return_value=True):
            result = self.go("Level 4", "Pause", "Map")
        self.assertEqual((result["ok"], len(self.asked), self.task.may_close, len(self.told)), (False, 2, None, 1))
        self.assertIn("never choose Save", result["error"])
        self.stays = 1
        with patch.object(live_mode, "still_there", return_value=True):
            self.assertTrue(self.go("Level 4", "Pause", "Map")["ok"])
        # It was only slow: gone by the time it's looked at again.
        with patch.object(live_mode, "still_there", return_value=False):
            self.assertTrue(self.go("Level 4", "Pause", "Map")["ok"])
        # A question in front of it that nobody can read, or no words at all: that's the user's.
        for shown, front in (("Level 4 | Pause", True), ("", False)):
            with patch.object(live_mode, "still_there", return_value=True), patch.object(live_mode, "behind_a_question", return_value=front), \
                 patch.object(live_mode.Task, "words_shown", return_value=shown):
                self.assertEqual((self.go()["ok"], len(self.asked)), (False, 1), shown)

    def test_a_new_request_starts_with_the_card_again(self):
        self.stays = 9
        self.go()
        self.assertEqual(self.task.may_close, WINDOW)
        self.task.start_over()
        self.assertIsNone(self.task.may_close)

    def test_a_window_that_closes_at_once_asks_nobody(self):
        self.stays = 0
        self.assertEqual((self.go()["ok"], len(self.asked), self.told), (True, 1, []))


class TheSmallQuestions(test_any_language.Asked):
    def test_what_is_asked_and_what_comes_back(self):
        asked = []

        def answer(sound, words, fields, *a, **k):
            asked.append((words, fields))
            return {"whose": "another"} if fields is small_ask.THEIRS else {"asks": "more"}
        with patch("agents.understand", side_effect=answer):
            self.assertEqual((small_ask.whose("my dad", 'Type to "Mia"'), small_ask.closing("Quit? | Yes")), ("another", "more"))
            self.assertEqual((small_ask.whose("", "Type a message"), small_ask.whose("my dad", ""), small_ask.closing(" ")), (None, None, None))
        self.assertEqual([fields for _, fields in asked], [small_ask.THEIRS, small_ask.CLOSING])
        self.assertIn('"Type to \\"Mia\\""', asked[0][0])
        self.assertIn('"my dad"', asked[0][0])
        for _, fields in asked + [("", small_ask.REQUEST)]:
            self.assertLessEqual(set(fields["required"]), set(fields["properties"]))
        self.assertEqual(set(small_ask.REQUEST["properties"]), set(small_ask.REQUEST["required"]))
        self.assertEqual(small_ask.REQUEST["required"], small_ask.REQUEST["propertyOrdering"])


if __name__ == "__main__":
    unittest.main()
