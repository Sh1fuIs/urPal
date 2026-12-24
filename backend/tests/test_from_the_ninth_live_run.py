"""What tasks 5, 6 and 9 showed on the twenty-first build (24 December 2026): a word of the user's spelled the American way, the same text thought about three times, a letter that took the place
of a whole report, a small change refused twice, its own tab taken for the user's, and two waits for nothing in an editor."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import desktop_apps
import last_look
import live_mode
import picture_facts
import ui_tree
from test_fast_mode import FakeLive, FastSetup, WINDOW, call, control, quiet
from test_from_the_fourth_live_run import RED, WHITE, box, canvas, sample

SIGN = "Write this on the sign: \"The theatre in the centre opens at nine. The town centre's grey tower is closed.\" Change 'centre' to 'center' in it."
RIGHT = "The theatre in the center opens at nine. The town center's grey tower is closed."


class TheirOwnWords(FastSetup):
    def task(self, prompt=SIGN):
        task, self.typed = live_mode.Task(prompt, quiet), []
        task.hwnd = WINDOW
        self.start(patch.object(live_mode.Task, "saved_document", return_value=""))
        self.start(patch.object(live_mode.Task, "foreign_text", return_value=False))
        self.start(patch.object(agent, "type_in_window", side_effect=lambda where, text, *a, **k: self.typed.append(text) or {"ok": True}))
        return task

    def test_a_word_they_didnt_name_keeps_their_spelling(self):
        task, wrong = self.task(), RIGHT.replace("theatre", "theater")
        held = task.act("type_text", {"text": wrong})
        self.assertFalse(held["ok"])
        self.assertIn("'theatre' where yours has 'theater'", held["error"])
        self.assertNotIn("center", held["error"])                                    # that one they asked for
        self.assertTrue(task.act("type_text", {"text": RIGHT})["ok"])
        self.assertEqual(self.typed, [RIGHT])

    def test_it_is_said_once_and_then_done_as_meant(self):
        task, wrong = self.task(), RIGHT.replace("theatre", "theater")
        self.assertFalse(task.act("keyboard", {"steps": [{"text": wrong}]})["ok"])
        self.assertTrue(task.act("type_text", {"text": wrong + "\nThe end"})["ok"])  # they did mean it: not asked about that word again
        self.assertFalse(task.act("type_text", {"text": wrong.replace("tower", "towers")})["ok"])

    def test_what_isnt_their_text_goes_in_at_once(self):
        for prompt, text in ((SIGN, RIGHT), (SIGN, "The theater opens at nine, and the tower in the middle of the town is closed for now."),
                             ("tell mum im coming home at 6 and will bring bred", "I'm coming home at 6 and will bring bread"),
                             ("Put \"wir sehen uns alle morgen frueh um acht\" in proper German", "Wir sehen uns alle morgen früh um acht."),
                             ("Type 'colour' in the box", "color")):
            self.assertEqual(live_mode.not_asked_for(live_mode.changed_words(text, prompt), text, prompt), [], text)

    def test_other_quotes_other_languages_and_numbers(self):
        for prompt, text, pair in (("Schreib „Das ist ein sehr schöner Tag für uns alle hier“ in die Notiz", "Das ist ein sehr schoner Tag für uns alle hier", ("schöner", "schoner")),
                                   ("Écris «Nous partirons tous ensemble demain matin à la gare»", "Nous partirons tous ensemble demain matin a la garre", ("gare", "garre")),
                                   ("Type 'We don't meet on 24 March 2027 in the big room'", "We don't meet on 24 March 2026 in the big room", ("2027", "2026"))):
            self.assertEqual(live_mode.not_asked_for(live_mode.changed_words(text, prompt), text, prompt), [pair])

    def test_a_text_that_is_changed_all_over_is_what_they_asked_for(self):
        prompt = "Correct this: 'I recieved teh pakage yestarday but the adress was rong'"
        self.assertEqual(live_mode.not_asked_for(live_mode.changed_words("I received the package yesterday but the address was wrong", prompt), "I received the package", prompt), [])

    def test_the_check_at_the_end_gets_it_as_a_fact(self):
        note = live_mode.held_note(RIGHT.replace("theatre", "theater"), SIGN)
        self.assertIn("3 of its words are changed here, 1. 'theatre' is 'theater' (before 'in'); 2. 'centre' is 'center'", note)
        self.assertIn("Nothing in the task names 'theatre'", note)
        self.assertNotIn("names 'centre'", note)
        self.assertEqual(live_mode.held_note("Milk\nEggs", SIGN), "")
        folder = Path(tempfile.mkdtemp())
        (folder / "sign.txt").write_text(RIGHT.replace("theatre", "theater"), encoding="utf-8")
        (folder / "other.txt").write_text(RIGHT, encoding="utf-8")
        task = live_mode.Task(SIGN, quiet)
        task.places_of, task.places = task.done, [str(folder / "sign.txt")]
        with patch.object(live_mode.Task, "work_roots", return_value=[str(folder)]):
            shown = task.files_now()
        self.assertEqual(shown.count("held word by word"), 1)                        # only for the file this task saved


class ThoughtAboutOnce(FastSetup):
    NOTE = "Packing list for the weekend: two warm jumpers, the blue rain jacket, walking boots, a torch and the small first aid box."

    def run_it(self, prompt, *lives):
        made, waiting = [], list(lives)
        with patch.object(live_mode, "Live", side_effect=lambda key, voice=False, context="", thinking=False: made.append(thinking) or waiting.pop(0)), \
                patch.object(live_mode.Task, "act", return_value={"ok": True}) as act:
            live_mode.run(prompt, quiet)
        return made, [c.args[1].get("text") for c in act.call_args_list if c.args[0] == "type_text"]

    def test_their_text_with_some_words_changed_is_typed_at_once(self):
        prompt = f"Type '{self.NOTE}' but with a red jacket"
        text = self.NOTE.replace("blue", "red")
        self.assertEqual(self.run_it(prompt, FakeLive([call("type_text", text=text), call("done", reply="Typed.")])), ([False], [text]))

    def test_a_text_from_the_plan_or_thought_about_before_is_typed(self):
        for steps, typed in ((f"1. Open Notepad\n2. Type: {self.NOTE}", self.NOTE), ("1. Open Notepad\n2. Type the list\n3. Save it", self.NOTE.replace("a torch", "a good torch"))):
            quick = FakeLive([call("type_text", text=self.NOTE), call("type_text", text=typed), call("done", reply="Written.")])
            deep = FakeLive([call("plan", steps=steps, watch="nothing forgotten", start="this window")])
            self.assertEqual(self.run_it("write me a packing list for the weekend", quick, deep), ([False, True], [typed]))

    def test_another_text_of_its_own_is_still_thought_about(self):
        self.assertTrue(live_mode.own_text("type_text", {"text": self.NOTE}, "write me a packing list for the weekend", "1. Look at the weather\nWhat counts: rain", "Dear Tom, " * 12))


class NotesOfFacts(FastSetup):
    """What was given or found is written down at once; what has to be made up is thought about."""
    PAGE = "Tide times for Whitby\nHigh water 05:42 5.1 m\nLow water 11:58 1.2 m\nHigh water 18:06 5.3 m\nSunset 15:41"
    NOTE = "Tides in Whitby\nHigh water: 05:42 (5.1 m) and 18:06 (5.3 m)\nLow water: 11:58 (1.2 m)\nSunset: 15:41"
    LONG = PAGE + "\n" + " ".join(f"The harbour of the town was built in {1700 + n} and the boats that leave it each day bring fish, crab and guests to the old pier." for n in range(40))

    def found(self, text, *read, prompt="write the tides in Whitby down", held=()):
        task = live_mode.Task(prompt, quiet)
        task.hwnd = WINDOW
        for words in read:
            task.note_numbers(words)
        task.boxes_held.update(held)
        return task.found_it(text)

    def test_what_was_read_or_given_is_only_written_down(self):
        self.assertTrue(self.found(self.NOTE, self.PAGE))
        self.assertTrue(self.found(self.NOTE, self.LONG))                             # further down a long page, in its words
        self.assertTrue(self.found("Volume of the call: 64\nMicrophone: Headset\nCamera: off", "Microphone Headset Camera off Volume", prompt="note the settings of the call", held=["64"]))
        self.assertTrue(self.found("Moved the old invoices into the archive and renamed the newest invoice", prompt="move old invoices to archive, rename the newest"))

    def test_a_number_nobody_showed_it_is_made_up(self):
        self.assertFalse(self.found(self.NOTE.replace("18:06", "18:31"), self.PAGE))
        self.assertFalse(self.found(self.NOTE))                                       # it hasn't looked yet

    def test_a_text_of_its_own_is_thought_about_even_about_a_long_page(self):
        for text in ("Whitby is worth a visit: take a walk along the pier in the morning, eat crab for lunch, and stay until the lights come on.",
                     "Dear Sam, shall we go to the sea on Sunday? We could walk at low water and be home before it gets dark. Tell me if you like the idea."):
            for page in (self.PAGE, self.LONG):
                self.assertFalse(self.found(text, page))

    def test_no_thinking_session_starts_for_such_a_note(self):
        made, live = [], FakeLive([call("open_app", name="Editor"), call("type_text", text="Tides in Whitby: high water 05:42 and 18:06, low water 11:58, and the sunset is at 15:41 today."),
                                   call("done", reply="Written.")])
        self.page = self.PAGE

        def act(task, name, args):
            task.note_numbers(self.PAGE)
            return {"ok": True}
        with patch.object(live_mode, "Live", side_effect=lambda key, voice=False, context="", thinking=False: made.append(thinking) or live), \
                patch.object(live_mode.Task, "act", autospec=True, side_effect=act) as done:
            live_mode.run("write down the tides in Whitby and the sunset", quiet)
        self.assertEqual((made, [c.args[1] for c in done.call_args_list]), ([False], ["open_app", "type_text"]))

    def test_what_a_box_or_slider_holds_is_known(self):
        self.controls = [dict(control("slider", "Speaker", 500, 300), value="64"), dict(control("textbox", "Code", 500, 400), value="hidden", password=True)]
        task = live_mode.Task("note the volume", quiet)
        task.hwnd = WINDOW
        with patch.object(desktop_apps, "visible_rect", return_value=(0, 0, 1000, 800)), patch.object(live_mode, "in_view", side_effect=lambda hwnd, items: items):
            task.listing()
        self.assertEqual(task.boxes_held, {"64"})


class WhatIsSelected(FastSetup):
    PAGE = "Three kinds of apples grow in the garden.\r\nAll of them are red."

    def write(self, text, span, page=PAGE, keys="", over="replace"):
        """How a text was typed: "whole", "part" or "at the cursor"."""
        task, seen = live_mode.Task("write about the garden", quiet), []
        task.hwnd, task.typed_all, task.last_keys, task.keys_after = WINDOW, [page], keys, 1

        def type_in(where, words, new, emit, prompt, at=None, replace=False, decide=None):
            seen.append("whole" if replace or decide(page, False) == "replace" else "part")
            return {"ok": True}
        with patch.object(live_mode.Task, "own_page", return_value=page), patch.object(live_mode.Task, "saved_document", return_value=""), \
                patch.object(live_mode.Task, "foreign_text", return_value=False), patch.object(desktop_apps, "selection", return_value=span), \
                patch.object(live_mode.Task, "doubled", side_effect=lambda text, over, into: ("", text, False)), \
                patch.object(live_mode, "program_of", return_value="editor.exe"), patch.object(agent, "type_in_window", side_effect=type_in):
            out = task.act("type_text", {"text": text, "over": over})
        return seen[0], str(out.get("check"))

    def test_only_the_part_that_is_selected_is_replaced(self):
        how, told = self.write("Four", (0, 5))
        self.assertEqual(how, "part")
        self.assertIn("The rest of the document is as it was", told)

    def test_a_whole_new_text_still_takes_the_place_of_all_of_it(self):
        new = self.PAGE.replace("Three", "Four")
        for span in ((0, 5), (7, 7), (0, len(self.PAGE)), None):                      # a word the search had found, only the cursor, all of it, no answer
            self.assertEqual(self.write(new, span)[0], "whole", span)
        self.assertEqual(self.write("Gone.", (7, 7))[0], "whole")

    def test_an_editor_that_doesnt_say_what_is_selected(self):
        self.assertEqual(self.write("Four", None, keys="shift+right")[0], "part")
        self.assertEqual(self.write("Four", None, keys="ctrl+end")[0], "whole")

    def test_where_a_selection_begins_and_ends(self):
        for answer, span, some in (((5 << 16) | 2, (2, 5), True), ((7 << 16) | 7, (7, 7), False), (0xFFFFFFFF, None, False)):
            def send(box, message, a, b, how, wait, result, answer=answer):
                result._obj.value = answer
                return 1
            with patch.object(desktop_apps, "text_box", return_value=9), patch.object(desktop_apps, "user32") as user32:
                user32.SendMessageTimeoutW.side_effect = send
                self.assertEqual((desktop_apps.selection(1), desktop_apps.anything_selected(1)), (span, some))
        with patch.object(desktop_apps, "text_box", return_value=None):
            self.assertIsNone(desktop_apps.selection(1))


class AChangeInItsOwnFile(FastSetup):
    def setUp(self):
        super().setUp()
        self.span = (0, 0)
        self.start(patch.object(live_mode.Task, "saved_document", return_value="brief.txt"))
        self.start(patch.object(live_mode.Task, "foreign_text", return_value=False))
        self.start(patch.object(desktop_apps, "selection", side_effect=lambda hwnd: self.span))
        self.start(patch.object(desktop_apps, "control_text", return_value="Dear Ms Okafor, thank you"))
        self.start(patch.object(desktop_apps, "press", return_value={"ok": True}))
        self.start(patch.object(agent, "type_in_window", return_value={"ok": True}))
        self.task = live_mode.Task("write the letter, save it, then put the date on top", quiet)
        self.task.hwnd = WINDOW

    def typed(self, text="24 December"):
        return self.task.act("type_text", {"text": text})["ok"]

    def keys(self, keys):
        return self.task.act("press_keys", {"keys": keys})["ok"]

    def test_a_change_where_the_cursor_was_put_needs_no_second_try(self):
        self.assertFalse(self.typed())                                               # may be the next file's text
        self.assertTrue(self.keys("ctrl+home") and self.typed() and self.typed("\n"))
        self.assertTrue(self.keys("ctrl+s"))
        self.assertFalse(self.typed())                                               # finished again
        self.assertTrue(self.task.act("keyboard", {"steps": [{"keys": "ctrl+end"}, {"text": "\nYours, Ada"}]})["ok"])

    def test_keys_that_dont_put_it_somewhere_dont_count(self):
        self.assertTrue(self.keys("alt+left"))
        self.assertFalse(self.typed())
        self.assertTrue(self.keys("ctrl+end") and self.keys("ctrl+n"))
        self.assertFalse(self.typed())

    def test_a_part_that_is_selected_is_a_change_and_all_of_it_isnt(self):
        self.span = (5, 7)
        self.assertTrue(self.typed("Mr"))
        self.task.rewriting, self.span = None, (0, 25)
        self.assertFalse(self.typed("A whole other text"))


class ItsOwnTab(FastSetup):
    def close(self, held, tabs, new):
        """Whether ctrl+w goes through at once in a window that had these tabs and this text when the task came to it."""
        shown = [((n,), name, n == len(tabs)) for n, name in enumerate(tabs, 1)]
        with patch.object(ui_tree, "_frame_tabs", return_value=shown), patch.object(ui_tree, "frame_tabs", return_value=shown), patch.object(live_mode, "is_window", return_value=True), \
                patch.object(desktop_apps, "control_text", return_value=held), patch.object(desktop_apps, "press", return_value={"ok": True}):
            task = live_mode.Task("write it down and close your tab", quiet)
            task.hwnd = WINDOW
            if new:
                task.new_windows.add(WINDOW)
            task.know_tabs()
            task.tabs_there[WINDOW]["helper"].join()
            return task.act("press_keys", {"keys": "ctrl+w"})["ok"]

    def test_the_empty_page_of_a_window_it_opened_is_its_own(self):
        self.assertTrue(self.close("", ["Untitled"], new=True))
        self.assertFalse(self.close("", ["Untitled"], new=False))                     # the user had that window open
        self.assertFalse(self.close("bread, milk", ["Shopping"], new=True))           # an app that brings back what was open last time
        self.assertFalse(self.close("", ["Shopping", "Untitled"], new=True))
        self.assertFalse(self.close(None, ["Something"], new=True))                   # doesn't say what's in it

    def test_a_window_that_wasnt_there_before_is_known_as_new(self):
        for windows, before, new in (([5, 7], {5}, True), ([5], {5}, False)):
            task = live_mode.Task("open it", quiet)
            with patch.object(live_mode, "app_has", return_value=0), patch.object(agent, "wait_for_window", return_value={"hwnd": windows[-1], "title": "x"}):
                task.app_window("Editor", before)
            self.assertEqual(bool(task.new_windows), new)


class ClicksByNumber(FastSetup):
    def test_numbers_alone_get_their_names_from_the_list(self):
        task = live_mode.Task("tick them", quiet)
        task.hwnd = WINDOW
        cheese, olives, tuna = (dict(control("checkbox", name, 300, 200 + 90 * n)) for n, name in enumerate(("Cheese", "Olives", "Tuna")))
        self.controls = [cheese, olives, tuna]
        for given, lists, clicked in (({"marks": [4, 6]}, [{4: cheese, 6: tuna}] * 2, ["Cheese", "Tuna"]), ({"clicks": ["4", {"mark": 5, "name": "Olives"}]}, [{4: cheese, 5: olives}], ["Cheese", "Olives"]),
                                      ({"marks": [4]}, [{4: olives}, {4: cheese}], None), ({"marks": [9]}, [{4: cheese}] * 2, None), ({}, [{4: cheese}], None)):
            self.clicks.clear()
            task.marks = list(lists)
            out = task.act("click_several", given)
            self.assertEqual(out["ok"], bool(clicked), given)
            self.assertEqual([c[0] for c in self.clicks], clicked or [])
            if not clicked:
                self.assertIn('{"clicks": [{"mark": 5', out["error"])


class NoWaitForNothing(FastSetup):
    def test_an_editors_own_find_box_has_no_results_to_wait_for(self):
        find = control("textbox", "Find", 400, 80)
        self.controls = [find]
        for page, waits in ((77, False), (None, True)):
            task, slept = live_mode.Task("find the word", quiet), []
            task.hwnd = WINDOW
            with patch.object(desktop_apps, "editor_page", return_value=page), patch.object(live_mode, "program_of", return_value="editor.exe"), \
                    patch.object(ui_tree, "focused_box", return_value=dict(find)), patch.object(agent, "type_in_window", return_value={"ok": True}), \
                    patch.object(desktop_apps, "press", return_value={"ok": True}), patch.object(live_mode.time, "sleep", side_effect=slept.append):
                task.act("type_text", {"into": "Find", "text": "apples", "enter": True})
            self.assertEqual(any(s > 1 for s in slept), waits)

    def test_the_start_of_a_page_isnt_scrolled_to_once_the_cursor_is_there(self):
        for page, focus, wheel in ((77, 77, False), (77, 78, True), (None, 78, True)):
            task = live_mode.Task("go to the top", quiet)
            task.hwnd = WINDOW
            with patch.object(desktop_apps, "editor_page", return_value=page), patch.object(desktop_apps, "focused_in", return_value=focus), \
                    patch.object(desktop_apps, "press", return_value={"ok": True}) as press, patch.object(agent, "window_sample", return_value=b"the same"), \
                    patch.object(agent, "scroll_to_end", return_value={"ok": True, "note": "This is the very top"}) as turned:
                self.assertTrue(task.act("press_keys", {"keys": "ctrl+home"})["ok"])
            self.assertEqual((turned.called, press.called), (wheel, True))


class WhatAClickMade(FastSetup):
    def test_only_a_click_that_changed_most_of_it_to_that_colour_made_it(self):
        wide = live_mode.WHOLE_LOOK_WIDTH
        red = box(canvas(wide, 60), wide // 4, 10, wide // 2, 40, RED, RED)
        bar = [row[:] for row in red]
        for y in (5, 6, 45, 46):                                                       # the bar of a tool came up: grey lines above and below the red box
            bar[y][2:-2] = [(150, 150, 150)] * (wide - 4)
        for before, after, told in ((canvas(wide, 60), red, True), (red, bar, False)):
            task = live_mode.Task("draw it", quiet)
            task.hwnd, task.look_wide, task.area_now = WINDOW, wide, sample(after)
            with patch.object(live_mode.Task, "drag_look", return_value=sample(red)):
                out = task.made_there(sample(before), (0, 0, 1000, 1000), {"ok": True})
            self.assertEqual("red" in str(out), told, out)

    def test_most_of_the_places_have_the_colour_that_is_told(self):
        told = "an area filled with red RGB(237, 28, 36)"
        self.assertTrue(picture_facts.mostly(told, [RED, RED, WHITE]))
        self.assertFalse(picture_facts.mostly(told, [RED, WHITE, WHITE]))
        self.assertFalse(picture_facts.mostly("nothing", [RED]))


class EverythingWrittenDown(unittest.TestCase):
    def test_the_check_counts_the_values_on_the_way_too(self):
        self.assertIn("every value the task had looked up", last_look.RULES)


if __name__ == "__main__":
    unittest.main()
