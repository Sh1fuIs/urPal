"""What the third round of long requests showed, run on a real laptop: windows with nearly the same name, notes made from a page that was gone 2 s later, a rename that was refused as nobody had said the
file's name, a card for a harmless Apply, and a copy that was to lie beside its original."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import os
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import agent
import desktop_apps
import file_dialog
import foresight
import live_mode
import open_file
import small_ask
import window_set
from test_foresight import LONG, Clean, notes
from test_fast_mode import WINDOW, FastSetup, control


def window(hwnd, title, shows=1.0, place="on the left"):
    return {"hwnd": hwnd, "title": title, "app": "App", "place": place, "shows": shows, "folder": ""}


class ExactlyThatOne(unittest.TestCase):
    """"Untitled - Text pad" was asked for and stood open, and the owner's own "Notepad" came to the front, as its name was found first."""

    def test_a_whole_title(self):
        for want, title, same in (("sin título - bloc", "Sin título - Bloc", True), ("rechnung 7", "Rechnung 7 - Google Chrome", True), ("rechnung", "Rechnung 7 - Google Chrome", False),
                                  ("plan b", "Plan B - Zeichnen", True), ("zeichnen", "Plan B - Zeichnen", False), ("", "", False)):
            self.assertEqual(bool(live_mode.exactly_called(want, title)), same, (want, title))

    def switch(self, name, titles):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd, agent.TASK.windows = 1, {}
        self.addCleanup(patch.stopall)
        for patcher in (patch.object(live_mode, "usable", return_value=True), patch.object(agent, "log_line"), patch.object(agent, "bring_up", return_value=True), patch.object(live_mode, "front_window", return_value=1),
                        patch.object(live_mode.desktop_apps, "describe", side_effect=lambda h: {"app": f"app{h}", "title": titles[h]}),
                        patch.object(live_mode, "closable", return_value=list(titles)),
                        patch.object(live_mode.Task, "open_app_window", return_value=None, create=True)):
            patcher.start()
        shown = patch.object(live_mode.Task, "show_all", return_value={"ok": True, "several": True}).start()
        return task.switch(name), task.hwnd, shown

    def test_several_called_just_that_are_shown(self):
        got, _, shown = self.switch("Lieferschein", {1: "Tafel", 2: "Lieferschein", 3: "Lieferschein", 4: "Lieferschein alt"})
        self.assertTrue(got.get("several"))
        self.assertEqual(sorted(shown.call_args.args[1]), [2, 3])


class ToldApart(Clean):
    """Six windows had the same title. The ones behind the others could only tell by their words which they are, and their numbers were given twice."""

    def test_words_of_windows_nobody_sees(self):
        everything = [window(1, "Tafel"), window(2, "Lieferschein", 0.0), window(3, "Lieferschein", 0.0), window(4, "Musik", 0.0), window(5, "Garten 2031", 0.0), window(6, "Lieferschein", 0.0, place="")]
        says = {2: "Nr 4711", 3: "Nr 4171", 4: "Lied", 5: "Beet"}
        with patch.object(foresight, "words", side_effect=lambda hwnd, shot: says[hwnd]), patch.object(window_set, "shot", return_value=(b"", 1, 1)):
            self.assertEqual(foresight.alike(everything, {1: 1}, "hol den Garten nach vorn"), {2: "Nr 4711", 3: "Nr 4171", 5: "Beet"})
            self.assertEqual(foresight.alike(everything, {1: 1, 2: 2, 3: 3}, "mach das zu"), {})
        with patch.object(foresight, "words", side_effect=OSError), patch.object(window_set, "shot", return_value=(b"", 1, 1)):
            self.assertEqual(foresight.alike(everything, {1: 1}, "x"), {})

    def test_the_number_is_part_of_its_row(self):
        self.assertIn("which 3", foresight.row(window(2, "Lieferschein"), which=3))
        self.assertNotIn("which", foresight.row(window(2, "Lieferschein")))

    def test_each_keeps_its_number_whoever_asks_first(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        first = dict(task.numbered([7, 9]))
        got = []
        for windows in ([9, 11], [7, 12]):
            threading.Thread(target=lambda w=windows: got.append(task.numbered(w))).start()
        time.sleep(.1)
        now = task.numbered([12, 11, 9, 7])
        self.assertEqual({k: now[k] for k in first}, first)
        self.assertEqual(sorted(now.values()), [1, 2, 3, 4])


class AnotherPageMeanwhile(Clean):
    """The notes were made from yesterday's board: 2 s after they were asked for, a click had brought up today's."""

    def setUp(self):
        super().setUp()
        self.page, self.asked, self.logged = "gestern 11 12 13 14", [], []
        self.addCleanup(patch.stopall)
        for patcher in (patch.object(foresight, "pictures", side_effect=lambda front, also=(), look=None: ([window(WINDOW, "Tafel")], [(window(WINDOW, "Tafel"), b"\x89PNG", self.page, "")[:4 if look else 3]])),
                        patch.object(foresight, "think", side_effect=self.think), patch.object(foresight, "words", side_effect=lambda hwnd, shot: self.page), patch.object(window_set, "shot", return_value=(b"", 1, 1)),
                        patch.object(small_ask, "ask", return_value={"kind": "thought"}), patch.object(foresight, "MOVED", 0), patch.object(foresight, "TURNED", .02), patch.object(agent, "check_stop"),
                        patch.object(agent, "log_line", side_effect=self.logged.append)):
            patcher.start()

    def think(self, system, parts, fields, wait=45, level="", code=False, live=None, **more):
        said = " ".join(p for p in parts if isinstance(p, str))
        self.asked.append(said)
        time.sleep(.3)
        return notes(facts=["heute" if "heute" in said else "gestern"]), "a model"

    def test_they_are_made_anew_and_the_step_waits_for_the_new_ones(self):
        ahead = foresight.Ahead(LONG, WINDOW)
        time.sleep(.08)
        self.page = "heute 21 22 23 24"
        ahead.after("click", {"name": "Heute"}, {"ok": True}, WINDOW, "Tafel")
        told = ahead.before([{"name": "type_text", "args": {"text": "x"}}])
        self.assertIn("heute", told)
        self.assertNotIn("gestern", told)
        self.assertEqual(len(self.asked), 2)

    def test_a_step_that_leaves_the_page_as_it_is_changes_nothing(self):
        ahead = foresight.Ahead(LONG, WINDOW)
        time.sleep(.08)
        self.page += " 15"
        ahead.after("click", {"name": "15"}, {"ok": True}, WINDOW, "Tafel")
        self.assertIn("gestern", ahead.before([{"name": "type_text", "args": {"text": "x"}}]))
        self.assertEqual(len(self.asked), 1)

    def test_how_much_of_a_page_is_still_there(self):
        self.assertEqual(foresight.kept_of("eins zwei drei vier", "vier drei zwei eins fünf"), 1)
        self.assertEqual(foresight.kept_of("eins zwei drei vier", "sechs zwei"), .25)
        self.assertEqual(foresight.kept_of("", "x"), 1)

    def test_what_they_didnt_name_is_opened_only_once_the_notes_are_there(self):
        ahead = foresight.Ahead(LONG, WINDOW)
        self.assertIn("gestern", ahead.before([{"name": "open_app", "args": {"name": "Bloc de notas"}}]))
        ahead = foresight.Ahead(LONG, WINDOW)
        self.assertEqual(ahead.before([{"name": "open_app", "args": {"name": "stock list"}}]), "")  # they said that one

    def test_a_short_game_gets_its_plan_after_two_keys(self):
        ahead = foresight.Ahead("bring ihn ins haus", WINDOW)
        self.assertFalse(ahead.after("press_keys", {"keys": "left"}, {"ok": True}, WINDOW, "Spiel", drawn=True))
        self.assertTrue(ahead.after("press_keys", {"keys": "left"}, {"ok": True}, WINDOW, "Spiel", drawn=True))


class TheOneTheyMean(unittest.TestCase):
    """"Rename that receipt pic to cabin 63.44" was refused three times: nobody had said IMG_2044."""

    def renamed(self, name, said, request="nenn das foto vom beleg hütte 63"):
        task = live_mode.Task(request, lambda *a, **k: None)
        task.hwnd, task.picked, task.picked_at = 5, (5, "Beleg"), (100, 200)
        self.asked = []
        with patch.object(live_mode.ui_tree, "selected_now", return_value=[name]), patch.object(desktop_apps, "screen_point", return_value=(1, 2)), patch.object(task, "title", return_value="Beleg"), \
             patch.object(agent, "log_line"), patch.object(small_ask, "ask", side_effect=lambda words, *a, **k: self.asked.append(words) or said):
            return task.wrong_rename()

    def test_a_small_model_says_whether_its_that_one(self):
        self.assertEqual(self.renamed("DSC_0917", {"is": "theirs"}), "")
        self.assertIn("DSC_0917", self.asked[0])
        for said in ({"is": "another"}, {"is": "unclear"}, {}):
            self.assertTrue(self.renamed("DSC_0917", said), said)

    def one_after_another(self, *tries, said=None, request="die scans im ordner heft sind falsch nummeriert, nenn sie seite 1, seite 2 und so weiter"):
        """What each try is told: (the file that's selected, the folder it's in)."""
        task, told = live_mode.Task(request, lambda *a, **k: None), []
        for name, folder in tries:
            task.hwnd, task.picked, task.picked_at = 5, (5, folder), (100, 200)
            with patch.object(live_mode.ui_tree, "selected_now", return_value=[name]), patch.object(desktop_apps, "screen_point", return_value=(1, 2)), patch.object(task, "title", return_value=folder), \
                 patch.object(agent, "log_line"), patch.object(small_ask, "ask", return_value=said or {}):
                told.append(task.wrong_rename())
        return told

    def test_when_nobody_can_say_the_same_rename_again_says_yes(self):
        first, again, next_one = self.one_after_another(("Seite 4", "Heft"), ("Seite 4", "Heft"), ("Seite 7", "Heft"))
        self.assertIn("send the same rename once more", first)
        self.assertEqual((again, next_one), ("", ""), "and the others in that folder needn't be asked about")

    def test_another_file_or_folder_is_no_second_try(self):
        for tries in ((("Seite 4", "Heft"), ("Rechnung", "Heft")), (("Seite 4", "Heft"), ("Seite 4", "Heft"), ("Vertrag", "Papiere"))):
            self.assertIn("send the same rename once more", self.one_after_another(*tries)[-1], tries)

    def test_no_second_try_when_its_known_to_be_another_one(self):
        told = self.one_after_another(*[("Vertrag", "Heft")] * 3, said={"is": "another"})
        self.assertTrue(all("isn't yours to rename" in one for one in told), told)

    def test_nobody_is_asked_about_one_they_named(self):
        self.assertEqual(self.renamed("beleg.jpg", {}, "benenne beleg.jpg um in hütte 63"), "")
        self.assertEqual(self.asked, [])


class BesideTheOriginal(unittest.TestCase):
    """"Save it next to the original": the original lay in a folder of its own, and the copy went to a made-up path in Documents."""

    def beside(self, path, request, where="beside", open_now="/daten/umbau/grundriss.png"):
        task = live_mode.Task(request, lambda *a, **k: None)
        task.hwnd, self.asked = 5, []
        with patch.object(file_dialog, "owner", return_value=4), patch.object(open_file, "behind", return_value=open_now), patch.object(agent, "log_line"), \
             patch.object(small_ask, "ask", side_effect=lambda words, *a, **k: self.asked.append(words) or ({"where": where} if where else {})):
            return task.beside_it(path)

    def test_it_goes_where_the_open_file_is(self):
        self.assertEqual(self.beside("/heim/Dokumente/grundriss neu.png", "leg die kopie neben das original"), os.path.join("/daten/umbau", "grundriss neu.png"))

    def test_it_stays_when_they_want_it_there_or_nobody_can_say(self):
        for where in ("there", "unclear", ""):
            self.assertEqual(self.beside("/heim/Dokumente/grundriss neu.png", "leg die kopie ab", where), "")

    def test_nobody_is_asked_when_its_plain(self):
        for path, request, open_now in (("/heim/Dokumente/neu.png", "leg es in Dokumente ab", "/daten/umbau/grundriss.png"), ("/daten/umbau/neu.png", "neben das original", "/daten/umbau/grundriss.png"),
                                        ("/heim/Dokumente/neu.png", "neben das original", "")):
            self.assertEqual(self.beside(path, request, open_now=open_now), "")
            self.assertEqual(self.asked, [], path)

    def test_a_path_from_the_home_folder_is_written_out(self):
        task, typed = live_mode.Task("schreib das auf", lambda *a, **k: None), []
        task.hwnd = 5
        home = Path(os.path.expanduser("~"))
        with patch.object(agent, "is_save_dialog", return_value=True), patch.object(task, "title", return_value="Speichern unter"), patch.object(desktop_apps, "describe", return_value={"title": "Speichern unter", "app": "x"}), \
             patch.object(agent, "type_in_window", side_effect=lambda where, text, *a, **k: typed.append(text) or {"ok": True}), patch.object(live_mode, "usable", return_value=True), patch.object(agent, "log_line"), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=True), patch.object(live_mode.ui_tree, "focused_box", return_value=None), patch.object(live_mode.ui_tree, "focus_info", return_value=None), \
             patch.object(live_mode.Task, "keys", return_value={"ok": True}):
            task.act("type_text", {"text": "~/liste.txt"})
        self.assertEqual([t for t in typed if "liste" in t], [str(home / "liste.txt")])


class AskedForAndOnlyTheirs(FastSetup):
    """"Set it up like the photo and apply it" stopped at a card for "Apply all": Gemini had called that final."""

    def pressed(self, name, answer, **args):
        self.controls = [control("button", name, 500, 500)]
        task = live_mode.Task("stell alles so ein und übernimm es", lambda *a, **k: None)
        task.hwnd = WINDOW
        with patch.object(small_ask, "own_change", return_value=answer), patch.object(live_mode.Task, "judge", side_effect=lambda item, args, double=False: ({"says_final": True} if args.get("final") else {}, "", "")) as judged:
            task.act("click", {"name": name, "x": 500, "y": 500, "final": True, **args})
        return [bool(one.args[1].get("final")) for one in judged.call_args_list]

    def test_no_card_for_what_they_asked_for_and_can_set_again(self):
        self.assertEqual(self.pressed("Alles übernehmen", True), [False])

    def test_the_card_stays_when_it_isnt_sure(self):
        self.assertEqual(self.pressed("Alles übernehmen", False), [True])

    def test_a_button_that_sends_or_deletes_is_never_let_through_by_that(self):
        with patch.object(small_ask, "own_change", return_value=True):
            for name in ("Send", "Delete all"):
                self.assertNotEqual(self.pressed(name, True), [False], name)


if __name__ == "__main__":
    unittest.main()
