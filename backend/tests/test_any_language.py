"""The same request, the same button and the same box in other languages than English. urPal's own checks know English words; where they would say no, a small model is asked once
(small_ask.py), or the thing says by itself what it's for. English costs nothing more. Gemini is made up here."""
import json
import re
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
import desktop_apps
import live_mode
import small_ask
import ui_tree
from test_fast_mode import FastSetup, call, quiet

GERMAN, ENGLISH = 0x0407, 0x0409
NOTHING = {"means": "", "task": False, "closes": "nothing", "tabs": False, "download": False, "send_it": False, "turns": "nothing"}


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
        self.questions.append(words)
        quoted = [json.loads(q) for q in re.findall(r'(?m)^(?:\d+\. )?("(?:[^"\\]|\\.)*")$', words)]
        if fields is small_ask.BUTTONS:
            return {kind: [n for n, name in enumerate(quoted, 1) if self.says.get(name) == kind] for kind in ("sends", "comment", "final")}
        got = self.says.get(" > ".join(quoted[::-1]))  # what urPal had asked, then their words
        if got is None:
            raise ConnectionError("busy")
        return {"for": got} if fields is small_ask.BOX else {**NOTHING, **got}


class ShortRequests(Asked):
    says = {"abre youtube": {"task": True}, "\u6253\u5f00\u5fae\u4fe1": {"task": True}, "thanks": {}, "jo": {}, "soy vegano": {}, "Which folder? > desktop": {"task": True},
            "\u00bfCierro Spotify? > s\u00ed": {"task": True, "closes": "named"}, "Done. Anything else? > thanks": {}, "s\u00ed": {}}

    def test_a_request_in_another_language_is_done(self):
        for words in ("abre youtube", "\u6253\u5f00\u5fae\u4fe1"):
            live = self.fast(words, [call("wait", seconds=0.01), call("done", reply="Listo.")])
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
        live = self.fast("desktop", [call("wait", seconds=0.01), call("done", reply="It's on the desktop.")])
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

    def test_with_nobody_to_ask_it_clicks_as_before(self):
        small_ask.DOWN[0] = time.time() + 60
        self.assertNotIn("says_final", self.click("Weiter"))
        self.assertIs(self.click("Senden", final=True).get("says_final"), True)  # what Gemini says counts all the same

    def test_a_spot_picked_by_eye(self):
        with patch.object(desktop_apps, "make_way"):
            for name, kind, final in (("Senden", "button", True), ("Weiter", "button", False), ("Senden", "link", False), ("Send", "button", True)):
                with patch.object(ui_tree, "pressable_at", return_value=(name, kind)):
                    self.assertEqual(agent.final_at(5, 1, 1), name if final else "", (name, kind))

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
            self.assertEqual(sum(1 for a in live.answers for r in a if r["name"] == "done" and not r["response"]["ok"]), held, more)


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


import agents  # noqa: E402
REAL_UNDERSTAND = agents.understand

if __name__ == "__main__":
    unittest.main()
