"""The same request, the same button and the same box in other languages than English. urPal's own checks know English words; where they would say no, a small model is asked once
(small_ask.py), or the thing says by itself what it's for. English costs nothing more. Gemini is made up here."""
import json
import re
import sys
import threading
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
import small_ask
import ui_tree
from test_fast_mode import FastSetup, call, quiet

GERMAN, ENGLISH = 0x0407, 0x0409
NOTHING = {"means": "", "task": False, "closes": "nothing", "tabs": False, "download": False, "send_it": False, "turns": "nothing", "to_know": False, "only_opens": "",
           "is_open": ""}


class Asked(FastSetup):
    """says: what the small model answers, by the request, the button or the box it is asked about."""
    says = {}

    def setUp(self):
        super().setUp()
        for kept in (small_ask.ASKED, small_ask.KNOWN):
            kept.clear()
        small_ask.DOWN[0] = 0.0
        self.addCleanup(small_ask.ASKED.clear)
        self.addCleanup(small_ask.KNOWN.clear)
        self.questions, self.says = [], dict(self.says)
        self.start(patch("agents.usual_hearers", return_value=["small"]))
        self.start(patch("agents.understand", side_effect=self.small_model))
        self.start(patch.object(agent, "windows_language", return_value=ENGLISH))
        self.page_is = 0
        self.start(patch.object(ui_tree, "language_at", side_effect=lambda x, y: self.page_is))

    def small_model(self, sound, words, fields=None, thinking="low", every=False, patient=False):
        self.assertIsNone(sound)
        if fields is small_ask.OWN_CHANGE:  # only asked where a card would come (test_what_was_named.AskedForItThemselves)
            return {"asked": False, "only_theirs": False}
        self.questions.append(words)
        quoted = [json.loads(q) for q in re.findall(r'(?m)^(?:\d+\. )?("(?:[^"\\]|\\.)*")$', words)]
        if fields is small_ask.BUTTONS:
            return {kind: [n for n, name in enumerate(quoted, 1) if self.says.get(name) == kind] for kind in ("sends", "comment", "final")}
        got = self.says.get(" > ".join(quoted[::-1]))  # what urPal had asked, then their words
        if got is None:
            raise ConnectionError("busy")
        return {"for": got} if fields is small_ask.BOX else {**NOTHING, **got}


class KeepsLooking(Asked):
    """Real: "how many downloads my repo have" got "GitHub doesn't display the exact number", missing false, after two pages. The search step waits for missing true."""
    ASKED = "Can you check how many downloads my repo have now?"
    NOT_SHOWN = "I've checked your GitHub repository, but GitHub doesn't display the exact number of downloads."
    says = {ASKED: {"to_know": True}, f"{NOT_SHOWN} > {ASKED}": {"told": "no"}, f"There are none yet. > {ASKED}": {"told": "yes"}, f"The tool is down. > {ASKED}": {"told": "no"},
            f"I can't tell. Whose do you mean? > {ASKED}": {"told": "asks"}, "open my repo": {"task": True}}

    def setUp(self):
        super().setUp()
        self.free = list(agents.HEARERS)
        self.start(patch("agents.usual_hearers", side_effect=lambda: self.free))
        self.opened, self.notes = [], []
        self.start(patch.object(agent, "open_in_browser", side_effect=lambda url, *a, **k: (self.opened.append(url), {"ok": True})[1]))
        self.start(patch.object(live_mode.Task, "browser_after_open", return_value=None))
        self.start(patch("agents.where_to_look", side_effect=lambda notes, looked: self.notes.append(notes) or [("https://counter.example/tool", "Type the name.")]))

    def asks(self, *answers, words=ASKED, steps=None):
        return self.fast(words, (steps or [call("open_url", url="https://github.com/a/b")]) + [call("done", **{"missing": False, "seen": "nothing", **a}) for a in answers])

    def test_it_goes_on_looking_when_the_answer_only_says_it_isnt_shown(self):
        live = self.asks({"reply": self.NOT_SHOWN}, {"reply": "The tool counts all of them.", "seen": "Total"})
        self.assertEqual(self.opened, ["https://github.com/a/b", "https://counter.example/tool"])
        self.assertIn(self.NOT_SHOWN, self.notes[0])
        self.assertIn("opened a page for you", live.answers[1][0]["response"]["check"])
        self.assertEqual((self.finished, len(self.questions)), (["The tool counts all of them."], 2))   # what they want, and whether it's told: no more

    def test_it_ends_when_no_page_shows_it(self):
        self.asks({"reply": self.NOT_SHOWN}, {"reply": "The tool is down."}, {"reply": "The tool is down."}, {"reply": "The tool is down."})
        self.assertEqual((len(self.finished), len(self.notes)), (1, live_mode.FIND_TIMES))
        self.assertIn("The tool is down.", self.finished[0])

    def test_what_is_answered_or_only_done_is_left_alone(self):
        for words, answer, asked in ((self.ASKED, {"reply": "There are none yet."}, 2), (self.ASKED, {"reply": "I can't tell. Whose do you mean?"}, 2),
                                     (self.ASKED, {"reply": "Whose do you mean?"}, 1),                           # only a question back
                                     (self.ASKED, {"reply": "It has many.", "seen": "Many downloads"}, 1),       # read on a page
                                     ("open my repo", {"reply": "I have opened it."}, 1)):                       # nothing to know
            small_ask.ASKED.clear()
            self.questions.clear()
            self.finished.clear()
            with self.subTest(answer=answer):
                self.asks(answer, words=words)
                self.assertEqual((self.finished, self.notes, len(self.questions)), ([answer["reply"]], [], asked))

    def test_without_an_answer_from_the_small_model_its_as_before(self):
        self.says = {}
        self.asks({"reply": self.NOT_SHOWN})
        self.assertEqual((self.finished, self.notes), ([self.NOT_SHOWN], []))

    def test_hearing_comes_first_when_a_limit_is_used_up(self):
        self.free = self.free[:1]
        self.asks({"reply": self.NOT_SHOWN})
        self.assertEqual((self.finished, self.questions), ([self.NOT_SHOWN], []))

    def test_the_first_question_is_asked_while_it_works(self):
        task, release = live_mode.Task(self.ASKED, quiet), threading.Event()
        with patch("agents.understand", side_effect=lambda *a, **k: release.wait(2) and {**NOTHING, "to_know": True}), patch.object(live_mode, "is_browser", return_value=True):
            began = time.time()
            task.ask_ahead("scroll", {})
            self.assertLess(time.time() - began, 0.2)                                              # nothing waits for it
            release.set()
            self.assertTrue(small_ask.about(self.ASKED)["to_know"])
        for name, args, browser, done in (("press_keys", {"keys": "k"}, True, []), ("wait", {}, True, []), ("type_text", {"text": "a line"}, True, []), ("click", {}, False, []),
                                          ("click", {}, True, ['type_text {"text": "a line in a form"}'])):
            other = live_mode.Task(self.ASKED, quiet)
            other.done = done
            with self.subTest(name=name), patch.object(live_mode, "is_browser", return_value=browser), patch.object(small_ask, "about", side_effect=AssertionError("asked")):
                other.ask_ahead(name, args)
                self.assertIsNone(other.ahead)

    def test_words_that_changed_since_are_not_waited_for(self):
        task = live_mode.Task(self.ASKED, quiet)
        with patch.object(live_mode, "is_browser", return_value=True):
            task.ask_ahead("click", {})
        task.done.append('click {"name": "Releases"}')
        self.assertTrue(task.not_told({"reply": self.NOT_SHOWN, "seen": "nothing", "missing": False}))
        self.assertFalse(task.not_told({"reply": self.NOT_SHOWN, "seen": "nothing", "missing": True}))   # Gemini says so itself: nothing to ask
        task.prompt += " And close the tab."
        with patch.object(small_ask, "about", side_effect=AssertionError("asked")):
            self.assertFalse(task.not_told({"reply": self.NOT_SHOWN, "seen": "nothing", "missing": False}))


class ShortRequests(Asked):
    says = {"abre youtube": {"task": True}, "\u6253\u5f00\u5fae\u4fe1": {"task": True}, "thanks": {}, "jo": {}, "soy vegano": {}, "Which folder? > desktop": {"task": True},
            "\u00bfCierro Spotify? > s\u00ed": {"task": True, "closes": "named"}, "Done. Anything else? > thanks": {}, "s\u00ed": {}}

    def test_a_request_in_another_language_is_done(self):
        for words in ("abre youtube", "\u6253\u5f00\u5fae\u4fe1"):
            live = self.fast(words, [call("click", x=500, y=300, name="YouTube"), call("done", reply="Listo.")])
            self.assertIn(words, live.texts[0])
            self.assertIn("on_screen", live.texts[0])
        self.assertEqual((self.finished, self.normal, len(self.questions)), (["Listo."] * 2, [], 2))

    def test_thanks_is_answered_and_nothing_is_touched(self):
        for words in ("thanks", "jo"):
            live = self.fast(words, [call("click", x=5, y=5, name="Send"), call("type_text", text=words), call("done", reply="You're welcome!")])
            self.assertEqual([r[0]["response"]["error"] for r in live.answers], [live_mode.NOTHING_ASKED] * 2)
            self.assertNotIn("on_screen", live.texts[0])
        self.assertEqual((self.clicks, self.normal, self.finished), ([], [], ["You're welcome!"] * 2))

    def test_an_answer_said_out_loud_counts(self):
        spoken = {"serverContent": {"outputTranscription": {"text": "Anytime."}, "generationComplete": True}}
        self.fast("thanks", [spoken])
        self.assertEqual(self.finished, ["Anytime."])

    def test_a_fact_about_them_is_still_kept(self):
        with patch.object(live_mode, "keep_fact", return_value={"ok": True}) as keep:
            self.fast("soy vegano", [call("remember", note="soy vegano", forget=False, reply="Anotado.")])
        self.assertEqual((keep.call_count, self.finished), (1, ["Anotado."]))

    def said_before(self, told, ago=5):
        self.start(patch.object(agent, "HISTORY", [("put the report somewhere", told)]))
        self.start(patch.object(agent, "TOLD_AT", time.time() - ago))

    def test_a_short_answer_to_its_question_goes_on_with_the_task(self):
        self.said_before("Which folder?")
        live = self.fast("desktop", [call("click", x=500, y=300, name="Desktop"), call("done", reply="It's on the desktop.")])
        self.assertIn("Which folder?", live.texts[0])
        self.assertIn("on_screen", live.texts[0])
        self.assertEqual((self.finished, self.normal), (["It's on the desktop."], []))

    def test_a_yes_asks_for_what_it_says_yes_to(self):
        for told, ago, closes in (("\u00bfCierro Spotify?", 5, True), ("\u00bfCierro Spotify?", 5000, False), ("Abierto.", 5, False)):
            self.said_before(told, ago)
            self.assertEqual(live_mode.Task("s\u00ed", quiet).asks("closes", "named"), closes, (told, ago))

    def test_thanks_after_a_question_is_still_thanks(self):
        self.said_before("Done. Anything else?")
        live = self.fast("thanks", [call("click", x=5, y=5, name="Send"), call("done", reply="Anytime!")])
        self.assertEqual((live.answers[0][0]["response"]["error"], self.clicks, self.finished), (live_mode.NOTHING_ASKED, [], ["Anytime!"]))

    def test_when_nobody_can_say_it_is_as_before(self):
        live = self.fast("hmm ok", [call("click", x=5, y=5, name="Send")])
        self.assertEqual((live.texts, self.clicks), ([], []))
        self.assertIn("not a task", self.normal[0])

    def test_english_and_long_requests_are_never_asked_about(self):
        for words in ("open downloads", "next", "what is on my screen", "\u8bf7\u5e2e\u6211\u6253\u5f00\u5fae\u4fe1\u7136\u540e\u7ed9\u5988\u5988\u53d1\u4e00\u6761\u6d88\u606f\u8bf4\u6211\u4eca\u5929\u665a\u4e0a\u4f1a\u665a\u4e00\u70b9\u56de\u5bb6"):
            self.assertFalse(live_mode.not_a_task(words), words)
        self.fast("open downloads", [call("done", reply="Done.")])
        self.assertEqual(self.questions, [])


class WhatTheyAsked(Asked):
    says = {"cierra Spotify": {"closes": "named"}, "\u092c\u0902\u0926 \u0915\u0930\u094b": {"closes": "this"}, "ordena mis notas": {}, "schick es ab": {"send_it": True},
            "dile hola": {}, "close this tab": {"closes": "this"}, "mach nur deine Tabs zu": {"closes": "named"}, "turn off night light": {"turns": "off", "means": "Turn off night light"},
            "schalte wifi ein": {"turns": "on", "means": "Turn on Wi-Fi"}, "is night light on?": {}, "descarga el informe": {"download": True}, "lee el informe": {}}

    def task(self, prompt):
        task = live_mode.Task(prompt, quiet)
        task.hwnd = 5
        return task

    def test_closing_only_when_the_words_ask_for_it(self):
        with patch.object(live_mode.Task, "close_windows", return_value={"ok": True}) as close:
            for words, closes in (("cierra Spotify", True), ("\u092c\u0902\u0926 \u0915\u0930\u094b", True), ("ordena mis notas", False), ("nobody can say", False), ("close it", True)):
                close.reset_mock()
                result = self.task(words).act("close_windows", {"what": "front", "keep": []})
                self.assertEqual((result["ok"], close.call_count), (closes, int(closes)), words)
        self.assertNotIn("close it", " ".join(self.questions))  # plain English: nobody is asked

    def test_words_from_before_go_out_when_that_is_what_they_ask(self):
        self.start(patch.object(agent, "TASK", SimpleNamespace(typed=[])))
        self.assertEqual(self.task("schick es ab").old_words("bis morgen"), "")
        self.assertIn("bis morgen", self.task("dile hola").old_words("bis morgen"))
        self.assertIn("bis morgen", self.task("nobody can say").old_words("bis morgen"))

    def closing(self, words, *, front=True, did=()):
        task = self.task(words)
        task.done = list(did)
        task.tabs_there[5] = {"ids": {1, 2}, "told": set(), "helper": SimpleNamespace(join=lambda t: None)}
        with patch.object(ui_tree, "frame_tabs", return_value=[(1, "Mail", front), (2, "News", not front)]):
            return task, task.not_its_tab() if front else task.not_its_tab("Mail")

    def test_close_this_tab_is_not_told_no_first(self):
        self.assertEqual(self.closing("close this tab")[1], "")
        self.assertIn("Mail", self.closing("close this tab", front=False)[1])       # not the one they look at
        self.assertIn("Mail", self.closing("close this tab", did=["click Next"])[1])  # nor after something else was done
        self.assertIn("Mail", self.closing("mach nur deine Tabs zu")[1])

    def test_a_switch_is_turned_when_they_ask_for_that(self):
        row, switch = [{"kind": "button", "name": "Night light", "on": on, "x": 5, "y": 5} for on in (None, True)]
        for words, name, on, held in (("turn off night light", "Night light", True, False), ("turn off night light", "Night light", False, True), ("is night light on?", "Night light", True, True),
                                      ("turn off night light", "Airplane mode", True, True), ("schalte wifi ein", "Wi-Fi", False, False)):
            task = self.task(words)
            task.marks = [{1: dict(row, name=name), 2: dict(switch, name=name, on=on)}]
            with patch.object(live_mode.Task, "title", return_value="Settings"):
                self.assertEqual(bool(task.a_switch(task.marks[0][2])), held, (words, name, on))

    def test_a_file_they_asked_for_stays(self):
        file = SimpleNamespace(name="informe.pdf")
        for words, stays in (("descarga el informe", True), ("lee el informe", False)):
            self.start(patch.object(agent, "TASK", SimpleNamespace(prompt=words)))
            with patch.object(agent, "new_downloads", return_value=[file]):
                self.assertEqual(agent.unwanted_download(1.0) is None, stays, words)
                self.assertEqual(bool(getattr(agent.TASK, "unwanted_downloads", [])), not stays)
        self.questions.clear()
        with patch.object(agent, "new_downloads", return_value=[]):
            self.assertIsNone(agent.unwanted_download(1.0))
        self.assertEqual(self.questions, [])  # no file, no question


def button(name, x=700, **more):
    return {"kind": "button", "name": name, "value": "", "password": False, "enabled": True, "x": x, "y": 620, "rect": (x, 600, x + 60, 640), **more}


class Buttons(Asked):
    says = {"Senden": "sends", "L\u00f6schen": "final", "\u092d\u0947\u091c\u0947\u0902": "sends", "Weiter": "plain", "Kaufen": "final", "Kommentieren": "comment"}

    def setUp(self):
        super().setUp()
        self.start(patch.object(agent, "TASK", SimpleNamespace(typed=["bis morgen"])))
        self.start(patch.object(live_mode.Task, "title", return_value="Chat"))
        self.start(patch.object(desktop_apps, "screen_point", return_value=(1, 1)))
        self.start(patch.object(live_mode.Task, "off_limits", return_value=""))
        self.start(patch.object(live_mode.Task, "moved_away", return_value=""))
        self.start(patch.object(agent, "confirms_loss", return_value=False))
        self.page_is, self.asked = GERMAN, []
        self.start(patch.object(agent, "click_in_window", side_effect=lambda *a, **k: self.asked.append((a[3], k)) or {"ok": True}))
        self.task = live_mode.Task("sag Priya bis morgen", quiet)
        self.task.hwnd = 5
        self.box = dict(button("Nachricht an Priya", 100), kind="textbox", value="bis morgen", rect=(100, 600, 690, 640))

    def click(self, name, *others, **args):
        self.task.marks = [{1: button(name), 2: self.box, **{n: button(other, 100 * n) for n, other in enumerate(others, 3)}}]
        self.controls = list(self.task.marks[0].values())
        self.task.click("Chat", {"mark": 1, "name": name, **args})
        return self.asked[-1][1]

    def test_a_final_button_is_known_whatever_its_language(self):
        for name in ("Senden", "L\u00f6schen", "\u092d\u0947\u091c\u0947\u0902", "Kaufen"):
            self.assertIs(self.click(name).get("says_final"), True, name)
        self.assertNotIn("says_final", self.click("Weiter"))

    def test_the_card_shows_what_would_be_sent_and_to_whom(self):
        more = self.click("Senden")
        self.assertEqual((more["words"], more["to"]), ("bis morgen", "Nachricht an Priya"))
        self.assertNotIn("words", self.click("L\u00f6schen"))

    def test_a_comment_button_asks_only_with_words_in_its_box(self):
        for name, language in (("Kommentieren", GERMAN), ("Comment", ENGLISH)):
            self.page_is, self.task.page_language = language, (None, 0)
            self.assertEqual(self.click(name)["words"], "bis morgen")
            self.box["value"] = ""
            more = self.click(name)
            self.assertEqual((more.get("words"), more.get("says_final")), (None, None), name)
            self.box["value"] = "bis morgen"

    def test_a_page_is_asked_about_once(self):
        self.click("Weiter", "Senden", "L\u00f6schen")
        self.click("Senden", "Weiter", "L\u00f6schen")
        self.click("L\u00f6schen")
        self.assertEqual(len(self.questions), 1)

    def test_english_asks_nobody(self):
        self.page_is = ENGLISH
        for name in ("Next", "Play", "Send", "Delete chat"):
            self.click(name)
        self.assertEqual(self.questions, [])
        self.assertEqual([bool(k.get("says_final")) for _, k in self.asked], [False, False, True, True])

    def pressed(self, name, **args):
        """(what the click said, what the card was told) for one click; None when nothing was clicked."""
        self.asked.clear()
        self.task.marks = [{1: button(name), 2: self.box}]
        self.controls = list(self.task.marks[0].values())
        return self.task.click("Chat", {"mark": 1, "name": name, **args}), self.asked[-1][1] if self.asked else None

    def test_with_nobody_to_ask_typed_words_never_go_out_without_a_card(self):
        """A slow internet or the key's limit: "Senden" that Gemini didn't call final sent the message, with no card."""
        small_ask.DOWN[0] = time.time() + 60
        for name in ("Senden", "\u092d\u0947\u091c\u0947\u0902", "Skicka"):
            _, told = self.pressed(name)
            self.assertEqual((told["words"], told["to"], told["unsure"]), ("bis morgen", "Nachricht an Priya", True), name)
        self.assertEqual(self.pressed("Senden", final=True)[1], {**self.pressed("Senden", final=True)[1], "says_final": True, "words": "bis morgen"})
        self.assertEqual(self.questions, [])  # and it costs no wait

    def test_with_nobody_to_ask_gemini_says_it_once(self):
        small_ask.DOWN[0], self.box["value"] = time.time() + 60, ""
        for name, final, told_final in (("L\u00f6schen", True, True), ("Weiter", False, None), ("Zur\u00fcck", None, None)):
            held, told = self.pressed(name)
            self.assertEqual((held["ok"], told), (False, None), name)
            self.assertIn("with final true", held["error"])
            result, told = self.pressed(name, **({} if final is None else {"final": final}))
            self.assertTrue(result["ok"], name)  # never held twice
            self.assertEqual(told.get("says_final"), told_final, name)
        self.assertTrue(self.pressed("Speichern", final=False)[0]["ok"])  # it had said so by itself
        self.task.start_over()
        self.assertFalse(self.pressed("Weiter")[0]["ok"])  # another request, by voice

    def test_an_old_draft_beside_it_is_not_what_was_typed(self):
        small_ask.DOWN[0], self.box["value"] = time.time() + 60, "ein alter Entwurf"
        self.assertIn("with final true", self.pressed("Senden")[0]["error"])

    def test_an_app_that_doesnt_say_its_language_on_an_english_pc(self):
        self.page_is = 0
        with patch.object(live_mode, "program_of", return_value="chat.exe"):
            self.assertEqual(self.pressed("Senden")[1]["words"], "bis morgen")
            self.assertNotIn("words", self.pressed("Weiter")[1])
            small_ask.KNOWN.clear()
            small_ask.ASKED.clear()
            small_ask.DOWN[0] = time.time() + 60
            self.assertIn("with final true", self.pressed("Senden")[0]["error"])  # held, not a card: most of these are English, and "Emoji" would ask too
            self.assertIs(self.pressed("Senden", final=True)[1]["says_final"], True)

    def test_an_english_app_waits_for_nobody(self):
        self.page_is = 0
        for program, browser, typed, value in (("notepad.exe", False, ["bis morgen"], "bis morgen"), ("chrome.exe", True, ["bis morgen"], "bis morgen"), ("chat.exe", False, [], "")):
            agent.TASK.typed, self.box["value"] = typed, value
            with patch.object(live_mode, "program_of", return_value=program), patch.object(live_mode, "is_browser", return_value=browser):
                self.assertTrue(self.pressed("Next")[0]["ok"], program)
        self.assertEqual(self.questions, [])

    def test_a_button_clicked_by_its_name_alone_is_judged_too(self):
        # Not in Gemini's list yet, so it had no number: it was clicked with no look at what it does.
        def by_name(name):
            self.asked.clear()
            self.task.marks, self.controls = [], [button(name), self.box]
            return self.task.click("Chat", {"name": name}), self.asked[-1][1] if self.asked else None
        self.assertEqual(by_name("Senden")[1]["words"], "bis morgen")
        self.assertIs(by_name("L\u00f6schen")[1]["says_final"], True)
        self.assertNotIn("says_final", by_name("Weiter")[1])

    def test_one_that_is_greyed_out_is_said_to_be_there(self):
        """Real: "isn't in the window's list: give x and y for where you see it", for a button that only waited for a meter to be read."""
        self.task.marks, self.controls = [], [dict(button("قراءة جديدة"), enabled=False), self.box]
        got = self.task.click("Chat", {"name": "قراءة جديدة"})
        self.assertEqual((got["ok"], self.asked), (False, []))
        self.assertIn("greyed out", got["error"])
        self.assertNotIn("x and y", got["error"])

    def test_a_spot_picked_by_eye(self):
        with patch.object(desktop_apps, "make_way"):
            for name, kind, final in (("Senden", "button", True), ("Weiter", "button", False), ("Senden", "link", False), ("Send", "button", True)):
                with patch.object(ui_tree, "pressable_at", return_value=(name, kind)):
                    self.assertEqual(agent.final_at(5, 1, 1), name if final else "", (name, kind))
            small_ask.KNOWN.clear()
            small_ask.DOWN[0] = time.time() + 60  # nobody can say: it asks
            with patch.object(ui_tree, "pressable_at", return_value=("Senden", "button")):
                self.assertEqual(agent.final_at(5, 1, 1), "Senden")

    def test_what_counts_as_another_language(self):
        for name, says, windows, foreign in (("Weiter", GERMAN, ENGLISH, True), ("Weiter", 0, ENGLISH, False), ("Weiter", 0, GERMAN, True), ("Next", ENGLISH, GERMAN, False), ("5", GERMAN, GERMAN, False),
                                             ("\u092d\u0947\u091c\u0947\u0902", ENGLISH, ENGLISH, True), ("Caf\u00e9 menu", ENGLISH, ENGLISH, False), ("L\u00f6schen", 0, ENGLISH, True), ("", 0, GERMAN, False)):
            with patch.object(agent, "windows_language", return_value=windows):
                self.assertEqual(agent.foreign(name, lambda: says), foreign, (name, says, windows))


class KeysOnThings(Asked):
    says = {"Senden": "sends", "Weiter": "plain", "Suchen oder neuen Chat beginnen": "search", "Nachricht an Maria": "message", "Buscar": "search"}

    def press(self, keys, focus=None, box=None, program="chrome.exe", typed=False):
        task = live_mode.Task("schreib Maria", quiet)
        task.hwnd = 5
        with patch.object(agent, "TASK", SimpleNamespace(typed=["bis morgen"])), patch.object(ui_tree, "focus_info", return_value=focus), \
             patch.object(ui_tree, "focused_box", return_value=box or {"kind": "textbox", "name": (focus or {}).get("name", ""), "searches": False}), \
             patch.object(ui_tree, "focused_value", return_value="bis morgen"), patch.object(live_mode, "program_of", return_value=program), \
             patch.object(live_mode, "is_browser", return_value=False), patch.object(agent, "dialog_asks_loss", return_value=False), \
             patch.object(desktop_apps, "focused_in", return_value=True), patch.object(live_mode, "point_at_focus", return_value=True), \
             patch.object(agent, "press_keys", side_effect=lambda where, text, why, *a, **k: {"ok": True, "card": why}), \
             patch.object(desktop_apps, "press", return_value={"ok": True}):
            return task.keys("Mail", keys, box if typed else None, typed=typed).get("card", "")

    def on(self, name, kind=50000, language=ENGLISH):
        return {"kind": kind, "name": name, "rect": (0, 0, 9, 9), "text": False, "language": language}

    def test_enter_on_a_button_that_does_no_harm_just_presses_it(self):
        for focus in (self.on("Next"), self.on("Play"), self.on("Weiter", language=GERMAN), self.on("Report.pdf", 50007), self.on("Send feedback", 50005)):
            self.assertEqual(self.press("enter", focus), "", focus["name"])
        self.assertEqual(len(self.questions), 1)

    def test_enter_and_space_on_a_final_one_ask_and_name_it(self):
        for keys in ("enter", "space"):
            for name, language in (("Send", ENGLISH), ("Delete chat", ENGLISH), ("Senden", GERMAN)):
                self.assertIn(name, self.press(keys, self.on(name, language=language)))

    def test_enter_on_a_button_nobody_can_judge_asks_as_before(self):
        small_ask.DOWN[0] = time.time() + 60
        self.assertIn("send", self.press("enter", self.on("Abschicken", language=GERMAN)).casefold())
        self.assertIn("send", self.press("enter", self.on("")).casefold())  # and one without a name

    def test_enter_on_a_page_where_nothing_was_written_asks_nothing(self):
        """Real: "Press Enter? It may send what's typed" stopped a request to close a panel, on a page nobody had written a word in."""
        page = {"kind": 50030, "name": "Gartenplaner", "rect": (0, 0, 900, 900), "text": False, "language": GERMAN}
        for wants, typed, focus, asks in ((False, False, page, False), (False, True, page, True), (True, False, page, True), (False, False, dict(page, kind=50004, text=True), True)):
            with patch.object(small_ask, "known", return_value={"send_it": wants}), patch.object(live_mode.Task, "typed_since", return_value=typed):
                self.assertEqual("send" in self.press("enter", focus).casefold(), asks, (wants, typed, focus["kind"]))

    def test_after_tab_its_what_has_the_keyboard_then_that_counts(self):
        with patch.object(small_ask, "known", return_value={"send_it": False}), patch.object(live_mode.Task, "typed_since", return_value=False):
            for keys in ("tab, enter", "shift+tab, tab, enter"):
                self.assertIn("Send", self.press(keys, self.on("Send")))  # pressed without a word before
                self.assertEqual(self.press(keys, self.on("Close")), "")
            self.assertEqual(self.press("tab, enter", self.on("Send"), program="explorer.exe"), self.press("enter", self.on("Send"), program="explorer.exe"))

    def test_the_space_bar_on_a_button_nobody_can_judge_asks_when_words_were_typed(self):
        small_ask.DOWN[0] = time.time() + 60
        for typed, asks in ((True, True), (False, False)):
            with patch.object(live_mode.Task, "typed_since", return_value=typed):
                self.assertEqual("Abschicken" in self.press("space", self.on("Abschicken", language=GERMAN)), asks)
        with patch.object(live_mode.Task, "typed_since", return_value=True):
            self.assertEqual(self.press("space", self.on("Next")), "")

    def box(self, name, searches=False):
        return {"kind": "textbox", "name": name, "searches": searches}

    def test_a_search_in_another_language_needs_no_card(self):
        german = {"kind": 50004, "name": "x", "text": True, "language": GERMAN}
        self.assertEqual(self.press("enter", german, self.box("Suchen oder neuen Chat beginnen"), typed=True), "")
        self.assertIn("bis morgen", self.press("enter", german, self.box("Nachricht an Maria"), typed=True))
        self.assertEqual(len(self.questions), 2)
        self.assertEqual(self.press("enter", german, self.box("Buscar", searches=True), typed=True), "")  # the box says so itself: nobody is asked
        self.assertEqual(self.press("enter", german, self.box("", searches=True), typed=True), "")
        self.assertEqual(len(self.questions), 2)

    def test_english_boxes_ask_as_they_did(self):
        english = {"kind": 50004, "name": "x", "text": True, "language": ENGLISH}
        for name, card in (("Search mail", False), ("Message to Maria", True), ("Title", True), ("What's on your mind?", True)):
            self.assertEqual(bool(self.press("enter", english, self.box(name), typed=True)), card, name)
        self.assertTrue(self.press("enter", english, self.box("Message to Maria", searches=True), typed=True))  # its name says whose words they are
        self.assertEqual(self.questions, [])

    def test_the_results_of_a_search_get_their_time(self):
        found = dict(self.box("Suchen oder neuen Chat beginnen"), search=True)
        self.assertTrue(live_mode.results_first(found, "WhatsApp", "whatsapp.root.exe"))
        self.assertTrue(live_mode.results_first(found, "WhatsApp Web", "chrome.exe"))
        self.assertFalse(live_mode.results_first(found, "Zeitung", "chrome.exe"))


class WhatDoneSays(FastSetup):
    """Whether its answer claims that something was sent, or admits that something wasn't done: Gemini marks it on its own reply, so it holds in every language."""

    def answer(self, *dones, approve=False):
        agent.TASK.allowed = 0
        script = [call("done", **{"missing": False, "seen": "nothing", **done}) for done in dones]
        if approve:
            self.controls = [button("Enviar", 750)]
            self.start(patch.object(agent, "click_in_window", side_effect=lambda *a, **k: setattr(agent.TASK, "allowed", 1) or {"ok": True}))
            script.insert(0, call("click", x=750, y=620, name="Enviar", final=True))
        live = self.fast("dile a Priya que llego tarde", script)
        return self.finished[-1], [r["response"].get("error") for a in live.answers for r in a if r["name"] == "done" and not r["response"]["ok"]]

    def test_a_message_that_never_went_out(self):
        for more, claims in (({"sent": True}, True), ({}, False), ({"sent": False}, False)):
            done = {"reply": "Le envi\u00e9 el mensaje a Priya.", **more}
            shown, held = self.answer(done, done)
            self.assertEqual((held == [live_mode.NOT_SENT], shown.endswith(live_mode.UNPROVEN_SEND)), (claims, claims), more)

    def test_one_that_did(self):
        self.assertEqual(self.answer({"reply": "Enviado.", "sent": True}, approve=True), ("Enviado.", []))

    def test_an_answer_that_admits_what_failed_needs_no_reminder(self):
        for more, held in (({"undone": True}, 0), ({}, 1)):
            with patch.object(live_mode.Task, "act", return_value={"ok": False, "error": "refused"}):
                live = self.fast("cierra Spotify ahora mismo", [call("press_keys", keys="f5")] + [call("done", reply="Imposible cerrar Spotify.", missing=False, seen="nothing", **more)] * 2)
            self.assertEqual(sum("did not work" in str(r["response"].get("error")) for a in live.answers for r in a if r["name"] == "done"), held, more)  # asked for another way, it is


class TheQuestionItself(Asked):
    says = {"eins": {"task": True}, "zwei": {}}

    def test_it_is_asked_once_however_many_need_it(self):
        self.assertTrue(small_ask.asks("eins", "task"))
        self.assertFalse(small_ask.asks("eins", "download"))
        self.assertFalse(small_ask.asks("eins", "closes", "this"))
        self.assertEqual(len(self.questions), 1)

    def test_a_slow_one_costs_one_wait(self):
        def slow(*a, **k):
            time.sleep(0.4)
            return {**NOTHING, "task": True}
        with patch("agents.understand", side_effect=slow), patch.object(small_ask, "LIMIT", 0.15):
            began = time.time()
            for _ in range(3):
                self.assertFalse(small_ask.asks("eins", "task"))
            self.assertLess(time.time() - began, 0.35)
            time.sleep(0.4)
            self.assertTrue(small_ask.asks("eins", "task"))  # it came too late for that step, and is there for the next

    def test_after_a_failure_nobody_is_asked_for_a_while(self):
        self.assertEqual(small_ask.about("kaputt"), {})
        self.assertEqual(small_ask.about("eins"), {})
        self.assertFalse(small_ask.can_ask())
        self.assertEqual(len(self.questions), 1)
        small_ask.DOWN[0] = 0.0
        self.assertTrue(small_ask.asks("eins", "task"))

    def test_without_a_key_or_a_limit_left_it_costs_nothing(self):
        with patch.object(agent, "read_key", return_value=""):
            self.assertEqual((small_ask.about("eins"), small_ask.can_ask()), ({}, False))
        with patch("agents.usual_hearers", return_value=[]):
            self.assertEqual((small_ask.about("eins"), small_ask.can_ask()), ({}, False))
        self.assertEqual(self.questions, [])

    def test_what_is_sent_is_words_only(self):
        import agents
        import io
        sent = []

        class Answer(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        answer = json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps({"for": "search"})}]}}]}).encode()
        with patch("agents.understand", side_effect=REAL_UNDERSTAND), patch("agents.HEARERS", ("small",)), patch.object(agents.library, "count_request"), \
             patch.object(agents.urllib.request, "urlopen", side_effect=lambda request, timeout: sent.append(json.loads(request.data)) or Answer(answer)):
            self.assertEqual(small_ask.box_for('Suchen "alles"'), "search")
        self.assertEqual([list(part) for part in sent[0]["contents"][0]["parts"]], [["text"]])
        self.assertIn('"Suchen \\"alles\\""', sent[0]["contents"][0]["parts"][0]["text"])
        self.assertEqual(sent[0]["generationConfig"]["thinkingConfig"], {"thinkingLevel": "minimal"})


class WhichLanguage(unittest.TestCase):
    def test_an_app_that_says_it_has_none_isnt_a_foreign_one(self):
        # Real: eleven tests failed while such an app was open, and in the app each of its buttons would have been asked about.
        for says, number in ((0x7F, 0), (None, 0), (0, 0), (GERMAN, GERMAN), (ENGLISH, ENGLISH)):
            with patch.object(ui_tree.ui_focus, "_says", return_value=says):
                self.assertEqual(ui_tree._language(object()), number, says)


import agents  # noqa: E402
REAL_UNDERSTAND = agents.understand

def row(name, place, kind="listitem", left=100):
    top = 200 + 40 * place
    return {"kind": kind, "name": name, "value": "", "enabled": True, "x": 200, "y": top + 20, "rect": (left, top, left + 200, top + 40)}


class AListThatSortsItself(Asked):
    """Between the look and the click a list can put itself in another order. Real: flat 7 was asked for, flat 8 had come up to its spot and was opened and ticked, told as flat 7."""

    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode.Task, "title", return_value="Meters"))
        self.start(patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 1000)))
        self.start(patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (int(x), int(y))))
        self.start(patch.object(desktop_apps, "make_way"))
        self.web = self.start(patch.object(live_mode.ui_tree, "web_part", return_value=9))
        self.now = self.start(patch.object(live_mode.ui_tree, "controls", return_value=[]))
        self.names = self.start(patch.object(live_mode.ui_tree, "names_at", return_value=[]))
        self.task = live_mode.Task("read flat 7", quiet)
        self.task.hwnd = self.task.marks_for = 5

    def moved(self, before, after, wanted):
        """(what's at the wanted one's old spot, the thing itself now) when the list was `before` and is `after`."""
        listed = {n: row(name, n) for n, name in enumerate(before)}
        self.task.marks = [listed]
        self.now.return_value = [row(name, n) for n, name in enumerate(after)]
        item = next(i for i in listed.values() if i["name"] == wanted)
        self.names.return_value = [after[before.index(wanted)]]
        moved = self.task.moved_away(item)
        return moved, (self.task.went or {}).get("name")

    def test_the_thing_is_found_where_it_stands_now(self):
        for before, after in (
                (["شقة ٧ آخر قراءة ١٠:٣١", "شقة ٨ آخر قراءة ١٠:٣٠"], ["شقة ٨ آخر قراءة ١٠:٣٥", "شقة ٧ آخر قراءة ١٠:٣١"]),
                (["Flat 7", "Flat 8"], ["Flat 8", "Flat 7"]),
                (["Квартира 7, вода", "Квартира 8, вода"], ["Квартира 8, вода", "Квартира 7, вода"]),
                (["七号室 10:31", "八号室 10:30"], ["八号室 10:35", "七号室 10:31"]),
                (["report 12.pdf", "report 13.pdf"], ["report 13.pdf", "report 12.pdf"])):
            for page in (9, None):
                self.web.return_value = page
                self.assertEqual(self.moved(before, after, before[0]), (after[0], after[1]), (before[0], page))

    def test_also_when_its_own_words_changed_a_little(self):
        before, after = ["شقة ٧ آخر قراءة ١٠:٣١", "شقة ٨ آخر قراءة ١٠:٣٠"], ["شقة ٨ آخر قراءة ١٠:٣٥", "شقة ٧ آخر قراءة ١٠:٣٤"]
        self.assertEqual(self.moved(before, after, before[0]), (after[0], after[1]))

    def test_one_that_only_changed_its_words_where_it_stands_is_clicked_as_ever(self):
        for before, after in ((["Like 12", "Like 12 ", "Reply"], ["Like 13", "Like 12 ", "Reply"]), (["Slide 2 of 5", "Next"], ["Slide 3 of 5", "Next"]),
                              (["Входящие 5", "Архив"], ["Входящие 6", "Архив"]), (["受信箱 5", "保存"], ["受信箱 6", "保存"])):
            for page in (9, None):
                self.web.return_value = page
                self.assertEqual(self.moved(before, after, before[0]), ("", None), before[0])

    def test_a_window_whose_thing_is_still_there_is_not_listed_again(self):
        self.web.return_value = None
        self.names.return_value = ["Flat 7"]
        self.assertEqual(self.task.moved_away(row("Flat 7", 0)), "")
        self.now.assert_not_called()

    def test_another_thing_is_known_as_such_in_any_letters(self):
        for want, have, same in (("сохранить", "Сохранение", True), ("сохранить", "Удалить", False), ("المياه", "مياه", True), ("ماء بارد", "كهرباء", False), ("保存", "另存为", False),
                                 ("保存", "保存する", True), ("Save", "保存", True), ("water", "ماء", True), ("в архив", "Удалить вход", False), ("Größe", "Größe ändern", True), ("メッセージ入力欄", "メッセージを入力", True)):
            self.assertIs(live_mode.fits(want, have), same, (want, have))

    def click(self, before, after, **result):
        listed = {n: row(name, n) for n, name in enumerate(before)}
        self.task.marks, self.now.return_value = [listed], [row(name, n) for n, name in enumerate(after)]
        with patch.object(live_mode.Task, "off_limits", return_value=""), patch.object(agent, "confirms_loss", return_value=False), \
                patch.object(live_mode.Task, "judge", return_value=({}, "", "")), \
                patch.object(agent, "click_in_window", return_value={"ok": True, **result}) as clicked:
            return self.task.click("Meters", {"mark": 0, "name": before[0]}), clicked

    def test_the_click_goes_where_the_thing_is_now(self):
        done, clicked = self.click(["Flat 7", "Flat 8"], ["Flat 8", "Flat 7"], pressed="Flat 7")
        self.assertEqual(clicked.call_args.args[2:4], ("Flat 7", False) if isinstance(clicked.call_args.args[2], str) else (260, "Flat 7"))
        self.assertIn("Flat 7", done["clicked"])
        self.assertNotIn("check", done)

    def test_what_was_pressed_is_told_when_it_slipped_in_the_moment_of_the_press(self):
        done, _ = self.click(["Flat 7", "Flat 8"], ["Flat 7", "Flat 8"], pressed="Flat 8")
        self.assertIn("Flat 8", done["clicked"])
        self.assertIn("not 'Flat 7'", done["check"])
        done, _ = self.click(["Flat 7", "Flat 8"], ["Flat 7", "Flat 8"], pressed="Open Flat 7")
        self.assertNotIn("check", done)


class ChecksThatOnlyKnewEnglish(Asked):
    """What a request asks for by its meaning, once that is known: nobody is waited for."""
    says = {"Schreib die Preise auf und speichere sie als Dokumente\\preise.txt": {"means": "Write down the prices and save them as Documents\\preise.txt"},
            "Lies mir preise.txt vor": {"means": "Read preise.txt to me"}, "abre otra pesta\u00f1a": {"means": "Open another tab"}, "nimm zwei Agenten": {"means": "Use two agents"}}

    def test_in_another_language_too_once_its_known(self):
        for words, pattern, meant in ((*list(self.says)[:1], live_mode.SAVES, True), (list(self.says)[1], live_mode.SAVES, False), (list(self.says)[2], live_mode.AGAIN_ASKED, True),
                                      (list(self.says)[3], live_mode.ASKS_AGENTS, True)):
            task = live_mode.Task(words, quiet)
            self.assertFalse(task.says(pattern))
            self.assertEqual(self.questions, [])      # it isn't asked for this
            small_ask.about(words)
            self.assertEqual(task.says(pattern), meant, words)
            self.questions.clear()
        self.assertTrue(live_mode.Task("save it as a.txt", quiet).says(live_mode.SAVES))
        self.assertEqual(self.questions, [])

    def test_a_file_they_asked_for_is_looked_for(self):
        words = list(self.says)[0]
        self.assertEqual(live_mode.Task(words, quiet).files_to_make(), [])
        small_ask.about(words)
        self.assertEqual(live_mode.Task(words, quiet).files_to_make(), ["preise.txt"])


if __name__ == "__main__":
    unittest.main()


class AskedWithAPicture(unittest.TestCase):
    """small_ask.shown: the one question that goes with a picture of the window."""

    def setUp(self):
        for kept in (small_ask.ASKED,):
            kept.clear()
            self.addCleanup(kept.clear)
        small_ask.DOWN[0], self.sent, self.says = 0.0, [], {"there": "The kite  is up in the air", "happened": "yes"}
        for p in (patch.object(agent, "read_key", return_value="key"), patch.object(agent, "log_line"), patch("agents.usual_hearers", return_value=["small"]), patch("agents.library.count_request"),
                  patch("agents.urllib.request.urlopen", side_effect=self.answer)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(small_ask.DOWN.__setitem__, 0, 0.0)

    def answer(self, request, timeout=None):
        import io
        self.sent.append(json.loads(request.data))
        if self.says is None:
            raise OSError("no internet")
        return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(self.says)}]}}]}).encode())

    def test_it_goes_along(self):
        self.assertEqual(("yes", "The kite is up in the air"), small_ask.shown("fly the kite", "pressing e", "It's flying.", "picture: a kite", b"PNG"))
        parts = self.sent[0]["contents"][0]["parts"]
        self.assertEqual({"mimeType": "image/png", "data": "UE5H"}, parts[0]["inlineData"])
        for words in ("fly the kite", "pressing e", "It's flying.", "picture: a kite"):
            self.assertIn(words, parts[1]["text"])

    def test_another_picture_is_another_question(self):
        for picture in (b"one", b"two", b"two"):
            small_ask.shown("fly the kite", "", "It's flying.", "", picture)
        self.assertEqual(2, len(self.sent))

    def test_with_nobody_to_ask(self):
        self.says = None
        self.assertEqual((None, ""), small_ask.shown("fly the kite", "", "It's flying.", "", b"PNG"))
        self.assertEqual((None, ""), small_ask.shown("fly the kite", "", "It's flying.", "", None))


class FiguresOfAnyScript(unittest.TestCase):
    """Real (Dec 28, a page in Arabic): the button "شقة ٧ آخر قراءة ١٠:٣١" was called "شقة ٧", that wasn't found, and nothing told that the list has it."""
    SHOWN = {1: "شقة ٢٧ آخر قراءة ٩:٠٢", 2: "شقة ٧ آخر قراءة ١٠:٣١", 3: "شقة ١٧ آخر قراءة ٨:١٥", 4: "طباعة"}

    def test_the_longer_name_is_told(self):
        task = object.__new__(live_mode.Task)
        task.marks = [{n: {"name": name} for n, name in self.SHOWN.items()}]
        for asked in ("شقة ٧", "شقة 7", "\u200fشقة ٧"):
            told = task.alike(asked)
            self.assertIn("2: '", told, asked)
            self.assertNotIn("1: '", told, asked)
            self.assertNotIn("3: '", told, asked)
        self.assertEqual("", task.alike("حفظ"))

    def test_a_number_read_in_other_figures_was_read(self):
        """Real: a page showed 392.7 and 1625 in Arabic figures, and the line with both was held: "3927 is nowhere in what you've seen"."""
        self.assertEqual(live_mode.numbers_in("٣٩٢٫٧ م³ · ١٬٦٢٥ · १,६२५.00 · １２３"), {"3927", "1625", "123"})
        self.assertEqual(live_mode.plain_words("المياه: ٣٩٢٫٧"), live_mode.plain_words("المياه 392.7"))
        self.assertEqual(live_mode.numbers_in("3 files, 10:30, 1 625"), {"3", "10", "30", "1", "625"})
        self.assertEqual(live_mode.numbers_in("1 625 kWh, 12\u202f345\u202f678, 1'204", seen=True) & {"1625", "12345678", "1204"}, {"1625", "12345678", "1204"})

    def test_what_a_page_showed_in_other_figures_is_typed(self):
        for shown, text in (("الماء ٣٩٢٫٧ الكهرباء ١٦٢٥", "december water 392.7 power 1625"), ("Strom 1 625 kWh", "power 1625"), ("Courant 1625 kWh", "courant 1\u202f625"),
                            ("बिजली १,६२५", "power 1625"), ("Strom 1'625", "Strom 1,625")):
            task = live_mode.Task("write the readings down", quiet)
            with patch.object(live_mode, "program_of", side_effect=lambda hwnd: {5: "pad.exe", 9: "reader.exe"}[hwnd]), patch.object(live_mode, "is_browser", return_value=False), \
                    patch.object(live_mode.Task, "title", lambda task: str(task.hwnd)), patch.object(live_mode.Task, "source_name", return_value="the page"), patch.object(agent, "log_line"):
                for hwnd, words in ((5, "Notes"), (9, shown)):
                    task.hwnd = hwnd
                    task.note_numbers(words)
                    task.acted_in.add(hwnd)
                task.hwnd = 5
                self.assertEqual(task.unread_numbers(text), "", text)
                self.assertIn("1652", task.unread_numbers("power 1652"))

    def test_an_answer_read_in_other_figures_is_proven(self):
        for reply, seen, page in (("We used 392.7 litres.", "الماء ٣٩٢٫٧", "عداد\nالماء ٣٩٢٫٧\nالكهرباء ٥"), ("1 625 kWh i år", "Förbrukning 1625 kWh", "Förbrukning 1625 kWh\nPris"), ("1625 kWh", "Förbrukning 1 625 kWh", "Förbrukning 1 625 kWh\nPris")):
            task = live_mode.Task("how much was it", quiet)
            task.hwnd, task.numbers, task.first_window, task.read_words = 2, {}, (1, "Chat"), {}
            with patch.object(live_mode.Task, "title", lambda task: "Zähler"), patch.object(live_mode.ui_tree, "document_text", return_value=""), patch.object(agent, "log_line"), \
                    patch.object(live_mode.Task, "only_looking", return_value=True), patch.object(live_mode.Task, "lists_nothing", return_value=False):
                task.been, task.trail_of = {"a": 1}, task.done
                task.note_numbers(page)
                self.assertEqual(task.unproven({"reply": reply, "seen": seen}), "", reply)
                self.assertTrue(task.unproven({"reply": "938 litres", "seen": seen}), reply)

    def test_a_figure_is_what_it_says(self):
        rows = [{"kind": "button", "name": name, "x": 500, "y": 100 * n, "enabled": True} for n, name in enumerate(("شقة ٢٧", "شقة ٧", "房间 １２", "कमरा ५", "\u200e12/28/2026"))]
        for asked, y in (("شقة 7", 100), ("شقة ٧", 100), ("房间 12", 200), ("कमरा 5", 300), ("12/28/2026", 400), ("شقة 27", 0)):
            self.assertEqual(y, (agent.find_named(rows, asked)[0] or {}).get("y"), asked)
        self.assertFalse(live_mode.other_number("شقة 7", "شقة ٧"))
        self.assertTrue(live_mode.other_number("شقة 7", "شقة ٢٧"))
