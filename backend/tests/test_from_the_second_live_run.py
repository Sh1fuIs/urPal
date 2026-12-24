"""What went wrong when the long tasks were run for real a second time, each tried here on something else than the task it was seen in."""
import ctypes
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps
import live_mode
import ui_focus
import ui_tree
from test_fast_mode import WINDOW, FastSetup, control, quiet
from test_five_from_the_live_run import AForm, box


class Helped(FastSetup):
    def task(self, prompt, *controls):
        self.controls = list(controls)
        task = live_mode.Task(prompt, quiet)
        task.hwnd = WINDOW
        return task


class APartOfAForm(AForm):
    """The boxes of a form are found through what stands between them."""

    def test_a_box_far_below_the_others_is_still_part_of_the_form(self):
        parts = [box("Company", 150), *(box(n, 330 + 40 * i, 200, 60, "radio") for i, n in enumerate(("Klein", "Mittel", "Groß"))),
                 *(box(n, 560 + 40 * i, 200, 60, "checkbox") for i, n in enumerate(("Pfand", "Eilig"))), box("Stunden", 700, 420, 40, "spinner"), box("Hinweise", 860)]
        task = self.open_page("fill this in and leave it like that", *parts)
        self.assertTrue(task.act("type_text", {"into": "Hinweise", "text": "ring twice", "enter": True})["ok"])
        self.assertEqual((self.pressed, self.cards), ([], []))

    def test_a_lone_box_with_a_few_things_to_tick_is_no_form(self):
        task = self.open_page("add milk", box("New to-do", 150), *(box(n, 300 + 60 * i, 200, 60, "checkbox") for i, n in enumerate(("Eggs", "Bread"))))
        self.assertFalse(task.in_form(box("New to-do", 150)))


class TheNewTabPage(AForm):
    def ask(self, address, bar=None):
        self.address, self.pressed[:], self.cards[:] = address, [], []
        self.start(patch.object(ui_tree, "address_shown", return_value=bar))
        task = self.open_page("look it up", box("Ask Bing or type here", 400, kind="combobox"))
        task.act("type_text", {"into": "Ask Bing or type here", "text": "tide times", "enter": True})
        return len(self.cards)

    def test_a_search_there_needs_no_card_and_the_same_box_on_a_site_does(self):
        self.assertEqual([self.ask(a) for a in ("edge://newtab/", "chrome://new-tab-page/", "https://chat.example.com/newtab", "")], [0, 0, 1, 1])
        # Chrome says no address for that page: then the address bar decides, and one that can't be read is no proof.
        self.assertEqual([self.ask("", bar) for bar in ("", "chat.example.com", None)], [0, 1, 1])


class ItsOwnDocument(Helped):
    """A text this task wrote stays its own when the app changes it for the task; anybody else's never becomes its own."""
    WROTE = "The colour of the harbour is grey. Colour plates of 1910 show it green, in full colour."

    def theirs(self, have, own=True):
        task = self.task("write about the harbour")
        task.typed_all = [self.WROTE, "Kapitel eins: der Hafen im Winter"]
        task.own_boxes = {77} if own else set()
        with patch.object(desktop_apps, "text_box", return_value=77):
            return task.not_ours(have)

    def test_words_replaced_corrected_or_moved_to_new_lines(self):
        changed = self.WROTE.replace("colour", "color").replace("Colour", "Color")
        for have in (changed, changed + "\n\nKapitel eins: der Haven im Winter", self.WROTE.upper(), changed + "Kapitel eins: der Hafen im Winter"):
            self.assertFalse(self.theirs(have), have)

    def test_the_users_own_words_are_never_taken_for_it(self):
        for have in ("Dear Ann, the colour samples arrive on Monday and I will be in the office until five.", self.WROTE + "\nbuy milk and call the bank",
                     "Passwort: hafen-1910", "Notes from the meeting with the harbour master about next year"):
            self.assertTrue(self.theirs(have), have)
        self.assertTrue(self.theirs(self.WROTE.replace("colour", "color"), own=False))  # another box: maybe an older copy of the user's


class OnlyShows(Helped):
    """A tab or a file in a list is shown or picked by a click, whatever it's called. A button still asks."""

    def kind(self, kind, name, browser=False):
        task = self.task("x")
        with patch.object(live_mode, "is_browser", return_value=browser):
            return agent.risky_click(name, task.click_kind(control(kind, name, 100, 20)))

    def test_what_a_click_is_on_decides(self):
        for kind, name in (("tabitem", "Delete list.md. Modified."), ("tabitem", "Order 66"), ("treeitem", "Reports to send"), ("listitem", "invoice to pay.pdf")):
            self.assertFalse(self.kind(kind, name), name)
        for kind, name in (("button", "Delete list.md"), ("menuitem", "Send"), ("listitem", "Delete chat"), ("button", "Report")):
            self.assertTrue(self.kind(kind, name), name)
        self.assertTrue(self.kind("listitem", "Send notes.pdf", browser=True))  # on a page a list's row can be the button itself


def month(before, days, after, kind="dataitem", top=300):
    numbers = list(range(32 - before, 32)) + list(range(1, days + 1)) + list(range(1, after + 1))
    return [dict(control(kind, str(n), 100 + 120 * (i % 7), top + 60 * (i // 7)), rect=(90 + 120 * (i % 7), top + 60 * (i // 7), 130 + 120 * (i % 7), top + 40 + 60 * (i // 7)))
            for i, n in enumerate(numbers)]


class DaysOfAnotherMonth(Helped):
    def listed(self, items):
        return [i["name"] for _, i in live_mode.pick_marks(items)]

    def test_only_the_month_thats_open_is_listed(self):
        for before, days, after, kind in ((3, 30, 9, "button"), (0, 31, 4, "listitem"), (6, 28, 8, "dataitem"), (2, 31, 0, "text"), (4, 31, 7, "dataitem")):
            sheet = month(before, days, after, kind)
            away = live_mode.other_months(sheet)
            self.assertEqual([i["name"] for i in sheet if id(i) not in away], [str(n) for n in range(1, days + 1)])
        self.assertEqual(self.listed([control("button", "June", 300, 200)] + month(3, 30, 9, "button")), ["June"] + [str(n) for n in range(1, 31)])

    def test_other_numbers_side_by_side_stay(self):
        seats = [control("button", str(n), 100 + 60 * (n - 1), 300 + 60 * row) for row in range(4) for n in range(1, 11)]
        keys = [control("button", str(n), 100, 100 + 60 * n) for n in range(10)]
        scores = [control("dataitem", str(n), 100 + 90 * i, 300) for i, n in enumerate((28, 29, 30, 1, 2, 3))]
        moving = month(3, 30, 9) + month(2, 31, 9, top=330)  # two months sliding past each other: nothing is guessed
        for items in (seats, keys, scores, moving):
            self.assertEqual(live_mode.other_months(items), set())

    def test_a_day_asked_for_is_the_open_months(self):
        sheet = month(3, 30, 9)
        task = self.task("the 30th", *sheet)
        task.act("click", {"name": "30", "x": 500, "y": 300})
        wanted = [i for i in sheet if i["name"] == "30"][-1]
        self.assertTrue(all(click[1:3] == (wanted["x"], wanted["y"]) for click in self.clicks), self.clicks)

    def test_another_number_at_the_spot_is_a_list_thats_old(self):
        task = self.task("x")
        for name, there, moved in (("17", ["24"], "24"), ("17", ["17", "October 2031"], ""), ("\u0661\u0667", ["17"], ""), ("17", ["Friday"], ""), ("OK", ["24"], "")):
            with patch.object(ui_tree, "names_at", return_value=there), patch.object(ui_tree, "web_part", return_value=None), \
                    patch.object(desktop_apps, "screen_point", return_value=(5, 5)), patch.object(desktop_apps, "make_way"):
                got = task.moved_away(control("dataitem", name, 100, 100))
            self.assertEqual(got, moved, (name, there))


class BackToATab(Helped):
    """Going back to a page this task had open shows its tab, not just the window."""

    def go(self, now, tabs, name="Tide tables - Google Chrome"):
        showing, picked = [now], []

        def pick(hwnd, wanted, last=False):
            fits = [t for t in tabs if wanted(t)]
            if not fits or len(fits) > 1 and not last:
                return False
            picked.append(len(tabs) - 1 - tabs[::-1].index(fits[-1]))
            showing[0] = fits[-1] + " - Google Chrome"
            return True
        task = self.task("compare the pages")
        agent.TASK.windows = {"tide tables - google chrome": WINDOW}
        with patch.object(live_mode, "is_browser", return_value=True), patch.object(agent, "bring_up", return_value=True), patch.object(live_mode, "point_at"), \
                patch.object(ui_tree, "pick_tab", side_effect=pick), patch.object(live_mode, "TAB_WAIT", 0.05), \
                patch.object(desktop_apps, "describe", side_effect=lambda hwnd: {"title": showing[0], "app": "chrome"}):
            return task.switch(name), picked

    def test_the_tab_comes_too_and_of_several_the_newest(self):
        result, picked = self.go("Weather - Google Chrome", ["Tide tables", "Mail", "Tide tables", "Weather"])
        self.assertEqual((result["window_now"], picked), ("Tide tables - Google Chrome", [2]))
        self.assertNotIn("check", result)

    def test_nothing_is_picked_when_its_there_already(self):
        self.assertEqual(self.go("Tide tables - Google Chrome", ["Tide tables", "Tide tables"])[1], [])

    def test_a_tab_thats_gone_is_said(self):
        result, picked = self.go("Weather - Google Chrome", ["Mail", "Weather"])
        self.assertEqual(picked, [])
        self.assertIn("no tab called", result["check"])


class LabelsAndValues(Helped):
    def text(self, *rows):
        return [control("text", name, x, y) for name, x, y in rows]

    def test_a_value_stays_with_its_label(self):
        rows = self.text(("Lenovo ThinkPad X1", 200, 100), ("ANNA-PC", 200, 60), ("Gerätename", 100, 301), ("ANNA-PC", 600, 300), ("Edition", 100, 360), ("Windows 11 Pro", 600, 360))
        self.assertEqual(live_mode.text_rows(rows, set()), ["ANNA-PC", "Lenovo ThinkPad X1", "Gerätename: ANNA-PC", "Edition: Windows 11 Pro"])

    def test_headings_side_by_side_numbers_and_listed_things_keep_their_own_lines(self):
        rows = self.text(("Name", 100, 100), ("Size", 300, 100), ("Type", 500, 100), ("Result", 100, 200), ("48", 300, 200), ("Open", 100, 300), ("Last week", 300, 300))
        self.assertEqual(live_mode.text_rows(rows, {"Open"}), ["Name", "Size", "Type", "Result", "48", "Open", "Last week"])

    def test_a_label_told_later_brings_what_it_is_for(self):
        task = self.task("x")
        for page in ("ANNA-PC\nThinkPad X1", "ANNA-PC\nThinkPad X1\nGerätename: ANNA-PC"):
            task.app_words = ((WINDOW, "Info"), page)
            told = task.new_words(None)
        self.assertIn("Gerätename: ANNA-PC", told)


class TheNextPage(Helped):
    """"Look at it first" isn't said about a page Gemini was shown already."""

    def open(self, replies):
        answers = []
        task = self.task("see what the three pages say and report it")
        agent.TASK.prompt, agent.TASK.open_holds = task.prompt, 0
        with patch.object(agent.webbrowser, "open_new_tab", return_value=True), patch.object(live_mode.Task, "open_in_chrome", return_value=None), \
                patch.object(live_mode.Task, "browser_after_open", return_value=WINDOW), patch.object(live_mode, "point_at"), patch.object(live_mode, "is_browser", return_value=True):
            for n, address in zip(replies, ("https://one.example", "https://two.example", "https://three.example")):
                task.reply_number = n
                answers.append(bool(task.act("open_url", {"url": address}).get("ok")))
        return answers

    def test_one_after_another_goes_and_all_at_once_waits(self):
        self.assertEqual(self.open((1, 2, 3)), [True, True, True])
        self.assertEqual(self.open((4, 4, 4)), [True, False, False])


class AnAppThatDoesntAnswer(Helped):
    def test_its_said_at_once_and_nothing_is_asked_of_it(self):
        task = self.task("x", control("button", "Save", 100, 100))
        with patch.object(desktop_apps.user32, "IsHungAppWindow", return_value=1, create=True), patch.object(agent, "visible_controls") as asked:
            self.assertIn("isn't answering", task.listing())
        asked.assert_not_called()
        self.assertEqual(task.marks, [])

    def test_windows_waits_three_seconds_for_an_answer_and_a_press_two(self):
        limit = ctypes.c_ulong()
        ui_focus._method(ui_focus._automation(), 62, ctypes.POINTER(ctypes.c_ulong))(ui_focus._automation(), ctypes.byref(limit))
        self.assertEqual(limit.value, ui_focus.ANSWER_LIMIT)
        self.assertGreater(ui_focus.ANSWER_LIMIT, ui_tree.PRESS_WAIT * 1000 + 500)


class AListWithoutAnEnd(unittest.TestCase):
    """The walk through a window with a dialog, over a made-up tree: "blank" names itself as the next one."""

    def walk(self, tree, same=lambda a, b: a == b):
        def follow(walker, step, element, request=None):
            for parent, inside in tree.items():
                if step == 4 and element == parent:
                    return inside[0]
                if step == 6 and element in inside:
                    at = inside.index(element)
                    return element if element.startswith("blank") else inside[at + 1] if at + 1 < len(inside) else None
            return None

        def method(ptr, index, *types):
            def run(this, *given):
                if index == 3 and len(given) == 3:
                    given[2]._obj.value = int(same(given[0], given[1]))
            return run
        with patch.object(ui_tree, "_next", side_effect=follow), patch.object(ui_tree, "_method", side_effect=method), patch.object(ui_tree, "_release"), \
                patch.object(ui_tree, "_number", side_effect=lambda e, p: 50007 if e.startswith(("row", "blank")) else 50033), \
                patch.object(ui_tree, "_bounds", side_effect=lambda e: (0, 0, 9, 9) if e.startswith("blank") else (0, sum(map(ord, e)), 9, 9)), \
                patch.object(ui_tree, "_text", side_effect=lambda e, p: "Empty" if e.startswith("blank") else e):
            return list(ui_tree._one_by_one("auto", "root", "request", 500))

    def test_it_goes_on_after_the_list(self):
        tree = {"root": ["bar", "dialog", "foot"], "dialog": ["list", "ok"], "list": ["row 1", "row 2", "blank"], "ok": ["words"]}
        self.assertEqual(self.walk(tree), ["bar", "dialog", "list", "row 1", "row 2", "blank", "ok", "words", "foot"])


del AForm  # its own tests run in its own file

if __name__ == "__main__":
    unittest.main()
