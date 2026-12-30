"""Which tab, day, page or row is the chosen one, by how it's drawn next to those beside it (stands_out.py). The words are said where they were drawn, as the reader says them."""
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import foresight
import read_screen
from squares import np

import stands_out

PAGE, WHITE = (16, 25, 35), (255, 255, 255)


class Drawing:
    """A window with words in it. A letter is a block with holes, 11 pixels high and 7 wide, which is what a colour is measured on."""
    def __init__(self, wide=900, high=420, page=PAGE):
        self.picture, self.lines = np.zeros((high, wide, 4), np.uint8), []
        self.fill(0, 0, wide, high, page)

    def fill(self, left, top, wide, high, colour):
        self.picture[top:top + high, left:left + wide, :3] = colour[::-1]

    def say(self, left, top, text, colour=(169, 185, 200), high=11):
        line, x = [], left
        for word in text.split():
            start = x
            for n, _ in enumerate(word):
                self.fill(x, top, 2, high, colour)
                self.fill(x, top + (n % 3) * (high // 3), 5, 2, colour)
                x += 7
            line.append((word, (start, top, x - start - 2, high)))
            x += 5
        self.lines.append(line)

    def chosen(self):
        high, wide = self.picture.shape[:2]
        return stands_out.chosen(self.lines, (self.picture.tobytes(), wide, high))


def board(chosen, hover=None, words=("Today", "Yesterday", "Tomorrow")):
    """The board of the third round: days as tabs, and a table with colours of its own under them."""
    draw = Drawing()
    draw.say(24, 30, "Shop orders", WHITE, 20)
    for n, word in enumerate(words):
        draw.fill(24 + n * 150, 84, 140, 44, (43, 108, 176) if n == chosen else (34, 51, 68) if n == hover else (24, 35, 46))
        draw.say(60 + n * 150, 100, word, WHITE if n == chosen else (169, 185, 200))
    for n, (number, shop, how) in enumerate([("Order", "Shop", "Status"), ("4471", "North gate", "Shipped"), ("4502", "Old town", "Waiting"), ("4174", "Harbour", "Urgent"), ("4714", "North gate", "Shipped")]):
        for x, text in ((40, number), (220, shop), (460, how)):
            draw.say(x, 160 + n * 36, text, (230, 80, 80) if text == "Urgent" else (230, 235, 240))
    draw.say(40, 380, "Page 1 of 3")
    return draw


class Tabs(unittest.TestCase):
    def test_the_filled_one(self):
        for n, (one, others) in enumerate([("Today", ["Yesterday", "Tomorrow"]), ("Yesterday", ["Today", "Tomorrow"]), ("Tomorrow", ["Today", "Yesterday"])]):
            self.assertEqual(board(n).chosen(), [(one, others)])

    def test_the_mouse_over_another_one_changes_nothing(self):
        self.assertEqual(board(1, hover=2).chosen(), [("Yesterday", ["Today", "Tomorrow"])])

    def test_in_any_language(self):
        self.assertEqual(board(1, words=("आज", "कल", "परसों")).chosen(), [("कल", ["आज", "परसों"])])

    def test_one_with_a_line_under_it(self):
        draw = Drawing(page=WHITE)
        for n, word in enumerate(("Overview", "Files", "People", "Settings")):
            draw.say(40 + n * 110, 50, word, (60, 60, 60))
        draw.fill(0, 74, 900, 1, (215, 215, 215))
        draw.fill(260, 68, 44, 3, (190, 60, 20))
        self.assertEqual(draw.chosen(), [("People", ["Overview", "Files", "Settings"])])

    def test_one_with_letters_of_another_colour(self):
        draw = Drawing(page=WHITE)
        for n, word in enumerate(("Day", "Week", "Month")):
            draw.say(40 + n * 60, 50, word, (20, 90, 220) if n == 2 else (120, 120, 120))
        self.assertEqual(draw.chosen(), [("Month", ["Day", "Week"])])

    def test_an_old_kind_that_opens_into_its_page(self):
        draw = Drawing(page=(236, 233, 216))
        for n, word in enumerate(("General", "Sound", "Network")):
            draw.fill(20 + n * 100, 40, 98, 26, WHITE if n == 0 else (222, 218, 200))
            draw.say(30 + n * 100, 48, word, (0, 0, 0))
        draw.fill(20, 66, 600, 200, WHITE)
        self.assertEqual(draw.chosen(), [("General", ["Sound", "Network"])])

    def test_nothing_is_told_when_all_are_drawn_alike(self):
        draw = Drawing()
        for n, word in enumerate(("New", "Open", "Print", "Close")):
            draw.fill(20 + n * 100, 40, 90, 30, (60, 70, 80))
            draw.say(30 + n * 100, 50, word)
        self.assertEqual(draw.chosen(), [])

    def test_nor_when_each_has_a_colour_of_its_own(self):
        draw = Drawing()
        for n, colour in enumerate(((200, 40, 40), (40, 160, 60), (40, 60, 200), (220, 180, 30))):
            draw.fill(20 + n * 100, 40, 90, 30, colour)
            draw.say(30 + n * 100, 50, "Team", WHITE)
        self.assertEqual(draw.chosen(), [])

    def test_two_say_nothing(self):
        draw = Drawing()
        for n, word in enumerate(("Yes", "No")):
            draw.fill(20 + n * 100, 40, 90, 30, (43, 108, 176) if n else (24, 35, 46))
            draw.say(30 + n * 100, 50, word)
        self.assertEqual(draw.chosen(), [])


class Days(unittest.TestCase):
    def calendar(self, chosen):
        draw = Drawing(page=WHITE)
        for n in range(35):
            x, y = 40 + n % 7 * 40, 60 + n // 7 * 34
            if n + 1 == chosen:
                draw.fill(x - 10, y - 8, 34, 28, (20, 90, 220))
            draw.say(x, y, str(n + 1), WHITE if n + 1 == chosen else (200, 30, 30) if n % 7 == 6 else (40, 40, 40))
        return draw.chosen()

    def test_the_day_of_a_calendar(self):
        found = self.calendar(17)
        self.assertEqual([one for one, _ in found], ["17"])
        self.assertEqual(len(found[0][1]), 34)

    def test_a_calendar_with_none(self):
        self.assertEqual(self.calendar(0), [])


class Lists(unittest.TestCase):
    def test_the_one_of_a_menu_at_the_side(self):
        draw = Drawing(page=(245, 245, 245))
        for n, word in enumerate(("Inbox", "Sent", "Drafts", "Old mail")):
            if n == 2:
                draw.fill(10, 60 + n * 30 - 8, 180, 27, (205, 225, 250))
            draw.say(24, 60 + n * 30, word, (50, 50, 50))
        for n in range(6):
            draw.say(300, 52 + n * 47, f"A letter from someone about something number {n}", (50, 50, 50))
        self.assertEqual(draw.chosen(), [("Drafts", ["Inbox", "Sent", "Old mail"])])

    def table(self, row=None, cell=None):
        draw = Drawing(page=WHITE)
        for n in range(6):
            if n == row:
                draw.fill(20, 60 + n * 32 - 9, 640, 30, (190, 215, 250))
            for x, text in ((40, f"{4470 + n}"), (240, "North"), (440, "Open")):
                if (n, x) == cell:
                    draw.fill(x - 10, 60 + n * 32 - 6, 70, 23, (250, 200, 200))
                draw.say(x, 60 + n * 32, text, (50, 50, 50))
        return draw.chosen()

    def test_the_marked_row_of_a_table_is_told_once_and_whole(self):
        self.assertEqual([one for one, _ in self.table(row=3)], ["4473 North Open"])

    def test_one_cell_with_a_colour_is_no_choice(self):
        self.assertEqual(self.table(cell=(2, 440)), [])

    def test_a_page_of_text_says_nothing(self):
        draw = Drawing(page=WHITE)
        for n in range(8):
            draw.say(40, 40 + n * 24, "This is a line of a long text that somebody wrote about a thing", (40, 40, 40))
        self.assertEqual(draw.chosen(), [])


class Told(unittest.TestCase):
    def test_as_a_line_and_fast(self):
        draw = board(1)
        high, wide = draw.picture.shape[:2]
        shot = draw.picture.tobytes(), wide, high
        began = time.perf_counter()
        said = stands_out.lines(stands_out.chosen(draw.lines, shot))
        self.assertLess(time.perf_counter() - began, .15)
        self.assertEqual(said, [stands_out.SAYS.format(one="Yesterday", others="Today, Tomorrow")])

    def test_nothing_read_or_no_picture(self):
        self.assertEqual(stands_out.chosen([], (b"", 0, 0)), [])
        self.assertEqual(stands_out.chosen([[("Day", (0, 0, 30, 12))]], (b"", 900, 400)), [])


class InTheNotes(unittest.TestCase):
    """Where it's told: in the words of a window, on each page of a display that turns them, and over what a small model thought it saw."""
    def shot(self, chosen):
        draw = board(chosen)
        high, wide = draw.picture.shape[:2]
        return draw.lines, (draw.picture.tobytes(), wide, high)

    def test_the_words_say_which_day_it_is_first(self):
        read, shot = self.shot(1)
        with mock.patch.object(foresight.ui_tree, "document_text", return_value="", create=True), mock.patch.object(foresight.window_set, "user32", create=True) as user32, \
                mock.patch.object(foresight.read_screen, "READER") as reader:
            user32.IsHungAppWindow.return_value = 0
            reader.start.return_value.wait.return_value = read
            said = foresight.words(7, shot)
        self.assertEqual(said.splitlines()[0], stands_out.SAYS.format(one="Yesterday", others="Today, Tomorrow"))
        self.assertIn("4174", said)

    def test_each_page_says_whose_it_is(self):
        read, shot = self.shot(1)
        with mock.patch.object(foresight.window_set, "shot", return_value=shot, create=True), mock.patch.object(foresight.window_set, "empty", return_value=False, create=True), \
                mock.patch.object(foresight.read_screen, "READER") as reader, mock.patch.object(foresight.Pages, "_write", lambda self, one, n, shot: one["done"].set()):
            reader.start.return_value.wait.return_value = read
            pages = foresight.Pages(7)
            pages.add()
            said = pages.told()
        self.assertEqual(len(said), 1)
        self.assertTrue(said[0].startswith(stands_out.SAYS.format(one="Yesterday", others="Today, Tomorrow")))

    def test_how_it_is_drawn_counts_more_than_what_a_small_model_saw(self):
        foresight.is_chosen(7, *self.shot(1))
        got = {"chosen": [{"window": 1, "shows": "Today", "means": "today", "same": True}, {"window": 2, "shows": "List", "means": "Map", "same": False}]}
        foresight.as_drawn(got, {1: 7, 2: 8})
        self.assertEqual([(c["window"], c["shows"], c["means"]) for c in foresight.another_chosen(got)], [(1, "Yesterday", "today"), (2, "List", "Map")])
        foresight.is_chosen(7, *self.shot(0))
        foresight.as_drawn(got, {1: 7, 2: 8})
        self.assertEqual([c["window"] for c in foresight.another_chosen(got)], [2])

    def test_a_reading_says_it_once(self):
        draw = board(2)
        high, wide = draw.picture.shape[:2]
        reading = read_screen.Reading(7, (100, 100, wide, high), draw.picture.tobytes())
        reading.lines = draw.lines
        self.assertEqual(reading.says_chosen(), [stands_out.SAYS.format(one="Tomorrow", others="Today, Yesterday")])
        self.assertIs(reading.says_chosen(), reading.says_chosen())

    def test_what_nobody_measured_stays(self):
        foresight.MARKED.clear()
        got = {"chosen": [{"window": 1, "shows": "Today", "means": "Today", "same": True}, "x", None]}
        foresight.as_drawn(got, {1: 7})
        self.assertEqual(got["chosen"][0]["same"], True)


if __name__ == "__main__":
    unittest.main()
