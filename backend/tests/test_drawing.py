"""The drawing that goes with an answer (drawing.py): what is let through to the page, what goes along to Gemini, and that it never stands in a task's way."""
import _isolate  # noqa: F401
import json
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import agent
import drawing
import library
import live_mode

WEB = Path(__file__).resolve().parents[2] / "frontend" / "project" / "lib" / "jarvis"


RAIN = "Water rises from the sea, cools into clouds and falls as rain."


def items(*words, **more):
    return [{"words": w, **more} for w in words]


class Box(unittest.TestCase):
    def test_the_page_can_draw_every_name_gemini_is_given(self):
        self.assertEqual(drawing.names(), list(json.loads((WEB / "quickdraw.json").read_text("utf-8"))))
        self.assertGreater(len(drawing.names()), 300)
        self.assertLessEqual(set(drawing.SAME.values()), set(drawing.names()))

    def test_google_is_credited(self):
        self.assertIn("Quick, Draw!", (Path(__file__).resolve().parents[2] / "README.md").read_text("utf-8"))


class Clean(unittest.TestCase):
    def test_a_drawing_that_only_has_something_to_do_with_it_is_left_out(self):
        got = drawing.clean({"kind": "compare", "title": "Bacteria and viruses", "items": [
            {"words": "Bacteria", "drawing": "apple", "fits": "no"}, {"words": "Virus", "drawing": "virus", "fits": "it"}]})
        self.assertEqual([i.get("drawing") for i in got["items"]], [None, "virus"])

    def test_without_a_word_on_how_it_fits_it_is_left_out_too(self):
        got = drawing.clean({"kind": "steps", "items": [{"words": "Lungs", "drawing": "airplane"}, {"words": "Heart", "drawing": "heart", "fits": "it"}]})
        self.assertNotIn("drawing", got["items"][0])

    def test_a_name_that_is_not_in_the_box(self):
        got = drawing.clean({"kind": "steps", "items": [{"words": "Substation", "drawing": "substation", "fits": "it"}, {"words": "Home", "drawing": "Home", "fits": "it"}]})
        self.assertEqual([i.get("drawing") for i in got["items"]], [None, "house"])

    def test_the_same_drawing_for_every_step_says_nothing(self):
        got = drawing.clean({"kind": "steps", "items": items("Cross", "Around", "Pull", drawing="bowtie", fits="it")})
        self.assertFalse(any("drawing" in i for i in got["items"]))

    def test_two_things_side_by_side_with_the_same_drawing(self):
        got = drawing.clean({"kind": "compare", "items": items("Frog", "Toad", drawing="frog", fits="it")})
        self.assertFalse(any("drawing" in i for i in got["items"]))

    def test_words_after_the_kind(self):
        self.assertEqual(drawing.clean({"kind": "steps, from the router", "title": "Earth\\'s tilt", "items": items("a", "b")})["title"], "Earth's tilt")

    def test_none_and_what_cannot_be_drawn(self):
        for bad in (None, "x", {}, {"kind": "none"}, {"kind": "free", "items": items("a", "b")}, {"kind": "steps", "items": items("a")}, {"kind": "steps"},
                    {"kind": "change", "items": items("Jan", "Feb")}, {"kind": "scene", "items": items("Sun", "Earth", x=5, y=5)}, {"kind": "steps", "items": [1, 2]}):
            self.assertIsNone(drawing.clean(bad), bad)

    def test_two_circles_need_two_names(self):
        both = [{"words": "Strings", "under": "both"}, {"words": "Bow", "under": "Violin"}, {"words": "Frets", "under": "Guitar"}]
        self.assertEqual(drawing.clean({"kind": "overlap", "items": both})["kind"], "overlap")
        got = drawing.clean({"kind": "overlap", "items": items("Strings", "Bow", "Frets")})
        self.assertEqual((got["kind"], [i.get("under") for i in got["items"]]), ("parts", [None] * 3))

    def test_only_plain_words_and_numbers_get_through(self):
        got = drawing.clean({"kind": "amounts", "title": "x" * 300, "script": "<b>", "items": [
            {"words": " Rent \n now ", "number": "40", "unit": "%", "onclick": "x"}, {"words": "Food", "number": float("nan")}, {"words": "Fun", "number": "lots"}]})
        self.assertEqual(got["items"], [{"words": "Rent now", "number": 40.0, "unit": "%"}, {"words": "Food"}, {"words": "Fun"}])
        self.assertEqual((len(got["title"]), set(got)), (80, {"kind", "title", "items"}))


class About(unittest.TestCase):
    PAGE = "Menu\nCart\nHelp\nLogin\nNova 5\n18,999\nbattery 6000 mAh\nOrbit X\n22,999\n" + "\n".join(f"Row {n}" for n in range(40)) + "\nFooter"

    def test_the_lines_the_answer_is_about(self):
        got = drawing.about("Take the Nova 5, it costs 18,999.", self.PAGE)
        self.assertIn("battery 6000 mAh", got)
        self.assertIn("22,999", drawing.about("Take the Nova 5.", self.PAGE))  # the other one, to compare it with
        self.assertNotIn("Row 9", got)

    def test_a_page_that_only_happened_to_be_open(self):
        self.assertEqual(drawing.about(RAIN, self.PAGE), "")

    def test_never_more_than_a_little(self):
        self.assertLessEqual(len(drawing.about("It costs 18,999.", "18,999 each\n" * 5000)), drawing.SEEN_MOST)


class Session:
    """A Live session that answers with one picture, or not at all."""

    def __init__(self, picture=None, dead=False):
        self.picture, self.dead, self.sent, self.closed, self.shut = picture, dead, [], None, threading.Event()
        self.s = mock.Mock()

    def send(self, what):
        self.sent.append(what)

    def recv(self):
        if self.dead:
            self.shut.wait(5)
            raise OSError("closed")
        return json.dumps({"setupComplete": {}} if len(self.sent) == 1 else {"toolCall": {"functionCalls": [{"id": "1", "name": "picture", "args": self.picture}]}})

    def close(self):
        self.shut.set()


class Picture(unittest.TestCase):
    def setUp(self):
        drawing.now.update(rest=0.0, seen="", live=None)
        for patch in (mock.patch.object(agent, "read_key", return_value="k"), mock.patch.object(agent, "log_line")):
            patch.start()
            self.addCleanup(patch.stop)

    def with_session(self, session):
        patch = mock.patch.object(drawing, "connect", return_value=session)
        self.addCleanup(patch.stop)
        return patch.start()

    def test_a_picture_through_the_page_s_request(self):
        session = Session({"kind": "cycle", "title": "Rain", "items": [{"words": "Sea", "drawing": "sea", "fits": "it"}, {"words": "Cloud", "drawing": "cloud", "fits": "it"}]})
        self.with_session(session)
        code, got = library.handle({"action": "picture", "ask": "Why does it rain?", "reply": RAIN})
        self.assertEqual((code, got["picture"]["kind"], got["picture"]["items"][0]["drawing"]), (200, "cycle", "sea"))
        self.assertTrue(session.shut.is_set())
        self.assertIsNone(drawing.now["live"])

    def test_nothing_is_asked_for_a_done(self):
        connect = self.with_session(Session())
        self.assertIsNone(drawing.picture("open it", "Done."))
        self.assertIsNone(drawing.picture("open Spotify", "I've opened Spotify for you."))
        connect.assert_not_called()

    def test_a_new_task_ends_it_at_once(self):
        session, got = Session(dead=True), []
        self.with_session(session)
        asking = threading.Thread(target=lambda: got.append(drawing.picture("Why does it rain?", RAIN)), daemon=True)
        asking.start()
        while not session.sent:
            time.sleep(0.01)
        began = time.time()
        drawing.stop()
        asking.join(2)
        self.assertEqual((got, session.shut.is_set()), ([None], True))
        self.assertLess(time.time() - began, 1)
        self.assertEqual(drawing.now["rest"], 0.0)  # it was stopped, not refused: the next answer may have one

    def test_after_a_refusal_it_rests(self):
        with mock.patch.object(drawing, "connect", side_effect=ConnectionError("429")) as connect:
            self.assertIsNone(drawing.picture("Why does it rain?", RAIN))
            self.assertIsNone(drawing.picture("Why does it snow?", "Water freezes high up in the clouds and falls as snow."))
        self.assertEqual(connect.call_count, 1)

    def test_it_makes_room_for_every_other_session(self):
        session, got = Session(dead=True), []
        self.with_session(session)
        asking = threading.Thread(target=lambda: got.append(drawing.picture("Why does it rain?", RAIN)), daemon=True)
        asking.start()
        while not session.sent:
            time.sleep(0.01)
        with mock.patch.object(live_mode.socket, "create_connection", side_effect=OSError), self.assertRaises(OSError):
            live_mode.Socket("k")
        asking.join(2)
        self.assertEqual((got, session.shut.is_set()), ([None], True))

    def test_its_own_session_doesn_t_end_it(self):
        turn = drawing.now["turn"]
        with mock.patch.object(live_mode.socket, "create_connection", side_effect=OSError), self.assertRaises(OSError):
            drawing.connect("k")
        self.assertEqual(drawing.now["turn"], turn)

    def test_every_answer_says_what_was_read(self):
        self.assertEqual(Path(live_mode.__file__).read_text("utf-8").count("drawing.noted(task.pages_read())"), 2)

    def test_what_a_task_read(self):
        task = live_mode.Task("compare", lambda *a, **k: None)
        self.assertEqual(task.pages_read(), "")
        task.done = ["click"]
        task.keep_page("Shop", "Nova 5\n18,999")
        task.reports = task.done, "Agent 1: 18,999"
        self.assertIn("Agent 1: 18,999\nNova 5", task.pages_read())
        task.done = []  # the next spoken task: nothing of the last one
        self.assertEqual(task.pages_read(), "")


if __name__ == "__main__":
    unittest.main()
