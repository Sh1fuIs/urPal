"""A text box that a page or a game draws by itself: Windows says that nothing there takes a cursor, so nothing was typed. What tells that letters arrive is the first of them showing up."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import types
import unittest
from unittest.mock import patch

import agent
import desktop_apps
import drawn_box
import live_mode
import read_screen
from test_fast_mode import WINDOW, FastSetup, quiet

BOX = (100, 100, 400, 150)


class Page:
    """A box drawn at BOX, letters 9 pixels wide and an "l" 2, with a clock of its own."""

    def __init__(self, text="", takes=True, picked=False, cursor=True, moves=False, grey=""):
        self.text, self.takes, self.picked, self.cursor, self.moves, self.grey = text, takes, picked, cursor, moves, grey
        self.now, self.sent, self.pressed, self.after = 0.0, [], [], None

    def sleep(self, seconds):
        self.now += seconds

    def clock(self):
        self.now += .001
        return self.now

    def send(self, letters):
        self.sent.append(letters)
        if self.takes:
            self.text, self.picked = ("" if self.picked else self.text) + letters, False
        return True

    def press(self, key):
        self.pressed.append(key)
        if key == "backspace" and self.takes:
            self.text = self.text[:-1]

    def shows(self):
        return self.text or self.grey

    def grab(self, left, top, wide, high):
        import numpy as np
        picture = np.full((high, wide, 4), 255, np.uint8)
        x = 10
        for letter in self.shows():
            across = 2 if letter in "il" else 9
            if letter != " ":
                picture[15:15 + 8 + ord(letter) % 12, x:x + across] = 60
            x += across + 2
        if self.cursor and self.now % 1 < .5 and x < wide - 3:
            picture[12:38, x:x + 1] = 0
        if self.moves:
            picture[5:9, int(self.now * 700) % (wide - 40):][:, :40] = 90
        return picture.tobytes()

    def start(self, pixels, wide, high):
        said = self.shows()
        return types.SimpleNamespace(wait=lambda most: [[(word, (0, 0, 9, 9)) for word in said.split()]])

    def type(self, text, old="", choice="replace"):
        self.logged = []
        with patch.object(read_screen, "grab", self.grab), patch.object(read_screen, "READER", self), patch.object(read_screen, "bigger", lambda pixels, wide, high, by: (pixels, wide, high)):
            return drawn_box.type_in(BOX, text, old, lambda: choice, self.send, self.press, self.logged.append, self.sleep, self.clock)


@unittest.skipIf(drawn_box.np() is None, "numbers can't be loaded here")
class LettersThatShowUp(unittest.TestCase):
    def test_the_first_letter_shows_and_the_rest_follows(self):
        for page in (Page(), Page(cursor=False), Page(grey="Type here")):
            self.assertEqual(page.type("Mira", page.grey), ("typed", "Mira"))
            self.assertEqual((page.sent, page.pressed), (["M", "ira"], []))
            self.assertLess(page.now, .3)

    def test_what_was_picked_goes_by_itself_and_what_stays_is_taken_out(self):
        page = Page("otter", picked=True)
        self.assertEqual(page.type("tern", "otter"), ("typed", "tern"))
        self.assertEqual(page.pressed, [])
        page = Page("otter")
        self.assertEqual(page.type("tern", "otter"), ("typed", "tern"))
        self.assertEqual(page.text, "tern")
        self.assertIn("backspace", page.pressed)

    def test_what_has_to_stay_stays(self):
        page = Page("otter")
        self.assertEqual(page.type(" and tern", "otter", choice=None), ("typed", "otter and tern"))
        self.assertEqual(page.pressed, [])

    def test_nothing_more_is_typed_where_no_letter_shows(self):
        for page, text, sent in ((Page(takes=False), "Mira", 1), (Page(takes=False, cursor=False), "Mira", 1), (Page(moves=True), "Mira", 0)):
            page.now = .3  # the cursor goes out while the first letter is waited for: that isn't one
            became, _ = page.type(text)
            self.assertIn(became, ("nothing", "moves"))
            self.assertLessEqual(len("".join(page.sent)), sent + 1)
            self.assertLess(page.now, 1.2)

    def test_a_narrow_letter_isnt_taken_for_the_cursor(self):
        for cursor in (True, False):
            page = Page(cursor=cursor)
            self.assertEqual(page.type("lily"), ("typed", "lily"))
            self.assertEqual("".join(page.sent), "lily")
        self.assertEqual(Page(cursor=False).type("l"), ("typed", "l"))

    def test_a_question_first_takes_back_the_letter(self):
        asks = {"ok": False, "draft": True, "error": "a draft"}
        page = Page("their own words")
        self.assertEqual(page.type("Mira", "their own words", choice=asks), ("held", asks))
        self.assertEqual(page.text, "their own words")
        page = Page(grey="Write something")  # only the grey words of an empty box: nobody has to be asked
        self.assertEqual(page.type("Mira", "Write something", choice=asks), ("typed", "Mira"))

    def test_the_window_that_went_away(self):
        page = Page()
        page.send = lambda letters: False
        self.assertEqual(page.type("Mira"), ("lost", ""))

    def test_a_letter_misread_is_still_the_text(self):
        for said, text, right in (("tem", "tern", True), ("Mira", "mira", True), ("otter", "tern", False), ("", "tern", False), ("and the last part", "a long text and the last part", True), ("12", "13", False),
                                  ("ottertern", "tern", False)):
            self.assertEqual(drawn_box.same(said, text), right, (said, text))


class ABoxIsKnownByItsShape(unittest.TestCase):
    def reading(self, *things):
        """things: (kind, name, rect, the boxes of its words)."""
        items = [{"kind": kind, "name": name, "rect": rect, "x": 0, "y": 0} for kind, name, rect, _ in things]
        lines = [[(name, (a, b, c - a, d - b))] for _, name, _, words in things for a, b, c, d in words]
        return types.SimpleNamespace(box=(0, 0, 1000, 1000), lines=lines, pixels=b"", own=items), items

    def named(self, name, *things):
        reading, items = self.reading(*things)
        box, sure = drawn_box.box_of(reading, next(i for i in items if i["name"] == name), items)
        return box and box["name"], sure

    LABEL = "words", "Name", (40, 110, 90, 130), [(40, 110, 90, 130)]
    FIELD = "button", "otter", (120, 100, 420, 150), [(134, 112, 190, 132)]
    EMPTY = "button", read_screen.NO_WORDS + ", white", (120, 100, 420, 150), []
    SAVE = "button", "Save score", (440, 100, 600, 150), [(470, 112, 570, 132)]

    def test_the_box_beside_its_name(self):
        self.assertEqual(self.named("Name", self.LABEL, self.FIELD, self.SAVE), ("otter", True))
        self.assertEqual(self.named("Name", self.LABEL, self.EMPTY, self.SAVE), (self.EMPTY[1], True))
        self.assertEqual(self.named("otter", self.LABEL, self.FIELD, self.SAVE), ("otter", True))

    def test_the_box_under_its_name_and_before_it(self):
        under = "words", "Name", (120, 70, 170, 90), [(120, 70, 170, 90)]
        self.assertEqual(self.named("Name", under, self.FIELD, self.SAVE), ("otter", True))
        after = "words", "Name", (440, 110, 490, 130), [(440, 110, 490, 130)]
        right = "button", "retto", (120, 100, 420, 150), [(350, 112, 406, 132)]  # written from the right
        self.assertEqual(self.named("Name", after, right), ("retto", True))

    def test_a_button_is_never_taken_for_one(self):
        self.assertEqual(self.named("Name", self.LABEL, ("button", "Mute", (120, 100, 280, 150), [(175, 112, 225, 132)])), (None, False))
        self.assertEqual(self.named("Save score", self.LABEL, self.SAVE), (None, False))
        self.assertEqual(self.named("Name", self.LABEL, ("button", read_screen.NO_WORDS + ", blue", (120, 100, 170, 150), [])), (None, False))  # a square one without words
        self.assertEqual(self.named("Name", self.LABEL, ("button", read_screen.NO_WORDS + ", blue", (120, 116, 420, 124), [])), (None, True))  # the line of a slider

    def test_words_alone_and_a_box_that_belongs_to_others(self):
        self.assertEqual(self.named("Name", self.LABEL), (None, True))
        other = "words", "Town", (100, 110, 116, 130), [(100, 110, 116, 130)]
        self.assertEqual(self.named("Name", self.LABEL, other, self.FIELD), (None, True))

    def test_where_it_is_clicked(self):
        reading, items = self.reading(self.LABEL, self.FIELD, self.EMPTY)
        self.assertEqual(drawn_box.free_spot(reading, items[1])[0], 305)  # behind the last word
        self.assertTrue(drawn_box.one_line(reading, items[1]))
        self.assertFalse(drawn_box.one_line(*self.high()))

    def high(self):
        reading, items = self.reading(("button", "their words", (120, 100, 420, 300), [(134, 112, 190, 132)]))
        return reading, items[0]


@unittest.skipIf(drawn_box.np() is None, "numbers can't be loaded here")
class TheStep(FastSetup):
    """type_text on a page that's only a drawing."""

    def setUp(self):
        super().setUp()
        self.task, self.became, self.typed = live_mode.Task("save it under tern", quiet), ("typed", "tern"), []
        self.task.hwnd = WINDOW
        self.box = {"kind": "button", "name": "otter", "rect": (120, 100, 420, 150), "x": 270, "y": 125, "size": (300, 50)}
        self.task.reading = types.SimpleNamespace(hwnd=WINDOW, box=(0, 0, 1000, 1000), lines=[[("otter", (134, 112, 56, 20))]], pixels=b"", own=[self.box], why="")

        def type_in(rect, text, old, *more):
            self.typed.append((rect, text, old))
            return self.became
        self.boxes = self.start(patch.object(agent, "type_in_window", return_value={"ok": False, "error": "No text box has the cursor in 'Game', so nothing was typed."}))
        for patcher in (patch.object(live_mode.Task, "read_box", return_value=(270, 125)), patch.object(live_mode.Task, "drawn_at", return_value=(0, 0, 1000, 1000)), patch.object(live_mode, "point_at"),
                        patch.object(live_mode.Task, "title", return_value="Game"), patch.object(live_mode.Task, "cursor_in_page"), patch.object(live_mode.Task, "clear_way", create=True), patch.object(agent, "log_line"),
                        patch.object(live_mode.Task, "listed", return_value=[]), patch.object(live_mode.Task, "read_off", return_value=[self.box]), patch.object(drawn_box, "type_in", side_effect=type_in),
                        patch.object(desktop_apps, "click", return_value={"ok": True}), patch.object(desktop_apps, "bring_to_front", return_value=True), patch.object(agent.answer_memory, "record_action"),
                        patch.object(desktop_apps, "screen_point", side_effect=lambda hwnd, x, y: (x, y)), patch.object(live_mode.ui_focus, "focus_in_text_box", side_effect=lambda: self.takes)):
            self.start(patcher)
        self.takes = False

    def test_its_typed_there(self):
        result = self.task.act("type_text", {"text": "tern", "into": "otter"})
        self.assertTrue(result.get("ok"), result)
        self.assertEqual([(text, old) for _, text, old in self.typed], [("tern", "otter")])
        self.boxes.assert_not_called()
        self.assertEqual(self.task.box, {"kind": "textbox", "name": "otter"})

    def test_without_a_name_its_what_was_just_clicked(self):
        self.task.act("type_text", {"text": "tern"})  # nothing was clicked: as before
        self.assertEqual((self.typed, self.boxes.call_count), ([], 1))
        self.task.clicked_at = WINDOW, "Game", 270, 125
        self.assertTrue(self.task.act("type_text", {"text": "tern"}).get("ok"))
        self.assertEqual(len(self.typed), 1)
        desktop_apps.click.assert_not_called()  # it was clicked already: a second click would be a double one

    def test_a_box_of_the_page_itself_is_typed_into_as_ever(self):
        """Many pages that draw everything keep a real box out of sight for the keyboard: once that has the cursor, Windows says so."""
        self.takes = True
        self.task.act("type_text", {"text": "tern", "into": "otter"})
        self.assertEqual((self.typed, self.boxes.call_count, self.boxes.call_args.kwargs["at"]), ([], 1, None))

    def test_what_didnt_arrive_can_be_typed_again(self):
        self.became = "nothing", ""
        text = "a long enough text to be asked about twice"
        for _ in range(2):
            result = self.task.act("type_text", {"text": text, "into": "otter"})
            self.assertIn("it didn't show up at that spot", result["error"])
        self.became = "typed", text
        self.assertTrue(self.task.act("type_text", {"text": text, "into": "otter"}).get("ok"))


if __name__ == "__main__":
    unittest.main()
