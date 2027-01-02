"""A longer request is thought through while it begins, with the windows that are open told along. Real, in five long requests: urPal opened the user's own folders because nobody had told it that the
photo and the list they spoke of were open beside it, walked one key a second into the walls of a maze, and saw two of a board's three pages."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import json
import threading
import time
import unittest
import urllib.error
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import agent
import agents
import desktop_apps
import file_dialog
import foresight
import last_look
import live_mode
import read_screen
import small_ask
import window_set
from test_fast_mode import WINDOW, FakeLive, FastSetup, call, control, quiet

LONG = ("Look at the delivery note in the picture on the right, compare it with the stock list, and put a cross in front of every article of which fewer came than were ordered, but leave the two "
        "that are marked as returned alone.")


def notes(**more):
    return {**{k: "" if v["type"] == "STRING" else [] for k, v in foresight.FIELDS["properties"].items()}, "steps": ["open the stock list"], **more}


class Clean(unittest.TestCase):
    def setUp(self):
        for patcher in (patch.object(foresight, "ON", True), patch.object(agent, "BUSY_UNTIL", {}), patch.object(foresight, "PLAIN", set())):
            patcher.start()
            self.addCleanup(patcher.stop)


class WhatsOpen(Clean):
    ROOM = (0, 0, 1000, 800)

    def test_where_a_window_is(self):
        for seen, words in (((0, 0, 1000, 800), "over the whole screen"), ((0, 0, 500, 800), "on the left"), ((520, 0, 1000, 800), "on the right"), ((300, 0, 700, 800), "in the middle"),
                            ((0, 0, 480, 390), "top left"), ((520, 410, 1000, 800), "bottom right"), ((0, 420, 1000, 800), "at the bottom"), ((1700, 0, 1950, 800), "on the right")):
            self.assertEqual(foresight.place(seen, self.ROOM), words, seen)

    def test_how_much_of_it_shows(self):
        self.assertEqual(foresight.shows((0, 0, 400, 400), []), 1)
        self.assertEqual(foresight.shows((0, 0, 400, 400), [(0, 0, 200, 400)]), .5)
        self.assertEqual(foresight.shows((0, 0, 400, 400), [(-10, -10, 900, 900)]), 0)

    def test_what_the_first_message_says(self):
        rows = [{"hwnd": 1, "title": "Lieferschein.png - Fotos", "app": "Photos", "place": "on the right", "shows": 1.0, "folder": ""},
                {"hwnd": 2, "title": "Lager", "app": "Explorer", "place": "on the left", "shows": .5, "folder": "D:\\Lager"},
                {"hwnd": 3, "title": "Musik", "app": "Player", "place": "", "shows": 0.0, "folder": ""}]
        with patch.object(foresight, "windows", return_value=rows), patch.object(agent, "log_line"):
            told = foresight.Around().told(2)
        for line in ('- "Lieferschein.png - Fotos" (Photos), on the right', '- "Lager" (Explorer), on the left, partly behind others, shows the folder D:\\Lager', '- "Musik" (Player), minimized'):
            self.assertIn(line + "\n", told)
        with patch.object(foresight, "windows", return_value=rows[:1]):
            self.assertEqual(foresight.Around().told(2), "")  # only the one it's in
        with patch.object(foresight, "windows", side_effect=OSError("gone")), patch.object(agent, "log_line"):
            self.assertEqual(foresight.Around().told(2), "")

    def test_nobody_waits_for_a_slow_windows(self):
        with patch.object(foresight, "windows", side_effect=lambda: time.sleep(.6) or []):
            began = time.time()
            self.assertEqual(foresight.Around().told(.05), "")
            self.assertLess(time.time() - began, .3)


class Answers(Clean):
    def test_the_answer_is_the_last_part_that_is_one(self):
        def data(*parts):
            return {"candidates": [{"content": {"parts": list(parts)}}]}
        right = {"text": json.dumps({"steps": ["b"]})}
        self.assertEqual(foresight.answer_in(data({"text": "I think", "thought": True}, {"executableCode": {"code": "1"}}, {"text": json.dumps({"steps": ["a"]})}, right)), {"steps": ["b"]})
        self.assertEqual(foresight.answer_in(data(right, {"text": "Done."})), {"steps": ["b"]})
        self.assertEqual(foresight.answer_in(data({"text": "```json\n{\"steps\": [\"b\"]}\n```"})), {"steps": ["b"]})
        for nothing in ({}, {"candidates": []}, data(), data({"text": "no"}), data({"text": "[1]"})):
            self.assertIsNone(foresight.answer_in(nothing))

    def asked(self, answers, wait=3, live=None):
        """think() with these answers by model; what was asked: [(model, key, body)]."""
        sent = []

        def urlopen(request, timeout=0):
            model = request.full_url.split("/models/")[1].split(":")[0]
            sent.append((model, request.headers["X-goog-api-key"], json.loads(request.data)))
            answer = answers[model](sent[-1][2]) if callable(answers[model]) else answers[model]
            if isinstance(answer, int):
                raise urllib.error.HTTPError(request.full_url, answer, "", {}, None)
            held = MagicMock()
            held.__enter__.return_value.read.return_value = json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]})
            return held
        with patch.object(agent, "models", return_value=list(answers)), patch.object(agent, "read_key", side_effect=lambda name: "one" if name == "api_key.txt" else ""), \
                patch.object(foresight.urllib.request, "urlopen", side_effect=urlopen), patch.object(foresight.library, "count_request"), patch.object(agent, "log_line"):
            return foresight.think("system", ["words", b"\x89PNG"], foresight.FIELDS, wait, code=True, live=live), sent

    def test_the_next_model_answers_when_one_is_over_its_limit(self):
        (got, model), sent = self.asked({"big": 429, "bigger-lite": {"steps": ["never asked"]}, "good": {"steps": ["x"]}})
        self.assertEqual((got, model, [one[0] for one in sent]), ({"steps": ["x"]}, "good", ["big", "good"]))
        self.assertTrue(agent.BUSY_UNTIL)

    def test_what_a_model_doesnt_know_is_left_out(self):
        (got, _), sent = self.asked({"plain": lambda body: 400 if "tools" in body or "thinkingConfig" in body["generationConfig"] else {"steps": ["x"]}}, wait=9)
        self.assertEqual(got, {"steps": ["x"]})
        self.assertLessEqual(len(sent), 4)
        self.assertIn(("plain", "tools"), foresight.PLAIN)

    def test_a_live_session_goes_first(self):
        """Real: four models let an evening's requests wait 45 s each, for nothing, while a Live session answered in 5."""
        (got, model), sent = self.asked({"big": {"steps": ["late"]}}, live=lambda: {"steps": ["soon"]})
        self.assertEqual((got, model, sent), ({"steps": ["soon"]}, "live", []))
        (got, model), sent = self.asked({"big": {"steps": ["x"]}}, live=lambda: None)  # it has no room: the next one is asked at once
        self.assertEqual((got, model), ({"steps": ["x"]}, "big"))
        with patch.object(foresight, "NEXT_AFTER", .1):
            (got, model), sent = self.asked({"big": {"steps": ["x"]}}, live=lambda: time.sleep(1))  # it takes long: the next one is asked as well
        self.assertEqual((got, model), ({"steps": ["x"]}, "big"))

    def test_nobody_answers(self):
        began = time.time()
        self.assertEqual(self.asked({"a": 500, "b": 503})[0], (None, ""))
        self.assertLess(time.time() - began, 2)
        self.assertEqual(self.asked({})[0], (None, ""))


class ThoughtThrough(Clean):
    def setUp(self):
        super().setUp()
        self.kind, self.got, self.took, self.asked, self.squares = "thought", notes(), 0, [], ""
        shown = [({"hwnd": WINDOW, "title": "Stock", "app": "Sheets", "place": "on the left", "shows": 1.0, "folder": ""}, b"\x89PNG", "bolts 40"),
                 ({"hwnd": 9, "title": "Note.png", "app": "Photos", "place": "on the right", "shows": 1.0, "folder": ""}, b"\x89PNG", "")]
        for patcher in (patch.object(foresight, "pictures", side_effect=lambda front, also=(), look=None: ([one for one, _, _ in shown], [(*one, self.squares) if look else one for one in shown])),
                        patch.object(foresight, "think", side_effect=self.think),
                        patch.object(small_ask, "ask", side_effect=lambda *a, **k: {"kind": self.kind} if self.kind else {}), patch.object(foresight, "MOVED", 0), patch.object(agent, "check_stop"),
                        patch.object(foresight.Ahead, "_live", return_value=None)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.logged = []
        self.addCleanup(patch.object(agent, "log_line", side_effect=self.logged.append).stop)
        patch.object(agent, "log_line", side_effect=self.logged.append).start()
        self.addCleanup(patch.stopall)

    def tearDown(self):
        for one in threading.enumerate():
            if one.name == "urPal thinks it through":
                one.join(3)  # else what it asks counts for the next test

    def think(self, system, parts, fields, wait=45, level="", code=False, live=None, small=False, gone=None, soon=0):
        self.asked.append(parts)
        time.sleep(self.took)
        return self.got, "a model"

    def ahead(self, words=LONG):
        ahead = foresight.Ahead(words, WINDOW)
        ahead.story = lambda: "1. opened the list"
        return ahead

    def done(self, ahead):
        self.assertTrue(ahead.job["done"].wait(3))
        return ahead

    def test_a_short_one_isnt(self):
        for words in ("open the settings", "schreib Oma, dass wir um drei kommen", "把音量调低一点", ""):
            ahead = self.ahead(words)
            self.assertIsNone(ahead.job)
            self.assertEqual((ahead.before([call("type_text", text="x")]), ahead.for_next(), ahead.instead(), ahead.again() if ahead.notes else ""), ("", "", "", ""))
        self.assertFalse(self.asked)

    def test_a_sign_of_chinese_says_more_than_a_letter(self):
        self.assertEqual(foresight.width("把照片里的数字"), 14)
        self.assertEqual(foresight.width("a  b"), 3)
        self.assertIsNotNone(self.ahead("请把右边照片里的每个数字读出来，和左边表格里的数字比较，把不一样的那几行标成红色，然后把一共有几行不一样写在下面的空格里，其他的不要动。").job)

    def test_a_long_text_to_type_isnt_thought_about(self):
        for kind in ("words", "steps"):
            self.kind = kind
            ahead = self.done(self.ahead())
            self.assertFalse(self.asked)
            self.assertFalse(ahead.hard)
            self.assertEqual(ahead.before([{"name": "press_keys", "args": {"keys": "ctrl+s"}}]), "")

    def test_when_nobody_can_say_it_is(self):
        self.kind = None
        self.assertTrue(self.done(self.ahead()).hard)
        self.assertTrue(self.asked)

    def test_it_gets_the_pictures_and_the_words(self):
        self.done(self.ahead())
        told = "".join(p if isinstance(p, str) else "<picture>" for p in self.asked[0])
        for words in (LONG, '1. "Stock" (Sheets), on the left (the one in front, worked in now)', '2. "Note.png" (Photos), on the right', "bolts 40"):
            self.assertIn(words, told)
        self.assertEqual(told.count("<picture>"), 2)

    def test_a_step_that_changes_something_waits_and_one_that_looks_doesnt(self):
        self.took = .4
        ahead = self.ahead()
        began = time.time()
        for name in ("switch_window", "scroll", "read_file", "find_on_page", "look_at_window"):
            self.assertEqual(ahead.before([{"name": name, "args": {}}]), "")
        self.assertEqual(ahead.before([{"name": "type_text", "args": {"text": "fewer came than were ordered"}}]), "")  # their own words
        self.assertLess(time.time() - began, .2)
        told = ahead.before([{"name": "scroll", "args": {}}, {"name": "type_text", "args": {"text": "x"}}])
        self.assertIn("open the stock list", told)
        self.assertGreater(time.time() - began, .3)
        self.assertEqual(ahead.before([{"name": "type_text", "args": {"text": "x"}}]), "")  # told once

    def test_nobody_waits_longer_than_that(self):
        self.took = 1
        with patch.object(foresight, "FIRST_WAIT", .2):
            ahead = self.ahead()
            began = time.time()
            self.assertEqual(ahead.before([{"name": "place_windows", "args": {}}]), "")
            self.assertLess(time.time() - began, .5)
            self.assertTrue(ahead.before([{"name": "press_keys", "args": {"keys": "up"}}], drawn=True))  # a wrong step in a game is hard to take back
            ahead.job["told"] = False
        self.assertIn("open the stock list", self.done(ahead).for_next())  # it goes along with a later step

    def test_nothing_came_of_it(self):
        self.got = None
        ahead = self.done(self.ahead())
        self.assertEqual((ahead.before([{"name": "done", "args": {}}]), ahead.for_next()), ("", ""))
        self.assertIsNone(ahead.for_check(WINDOW, []))

    def test_the_notes_as_text(self):
        told = foresight.lines(notes(things=[{"said": "the note", "is": "window 2"}], facts=["bolts: 40"], worked_out=["nuts: 12 < 20, a cross"], keep=["the returned two"], not_seen="page 2",
                                     spots=[{"what": "the box for nuts", "x": 120, "y": 340, "title": "Stock"}]))
        for words in ("- the note: window 2", "- bolts: 40", "- nuts: 12 < 20, a cross", "- the returned two", "Not seen yet, so look at it when you get there: page 2", "- the box for nuts: x 120, y 340 (in 'Stock')"):
            self.assertIn(words, told)
        self.assertEqual(foresight.lines(notes(steps=[])), "")

    def test_another_day_that_is_shown_comes_first(self):
        """Real (Dec 28): today's orders were asked for, the board stood on yesterday, and yesterday's were closed."""
        got = notes(facts=["4711 done"], chosen=[{"window": 1, "shows": "Gestern", "means": "Heute", "same": False, "title": "Tafel"}, {"window": 2, "shows": "Alle", "means": "Alle", "same": True}])
        text = foresight.lines(got)
        self.assertTrue(text.startswith("Before anything else"))
        self.assertIn("'Tafel' shows 'Gestern' now, and they mean 'Heute'", text)
        self.assertNotIn("Alle", text)
        self.assertLess(text.index("Heute"), text.index("4711"))

    def test_the_right_one_isnt_spoken_of(self):
        for chosen in ([], None, [{"window": 1, "shows": "Today", "means": "Today", "same": True}], [{"window": 1, "shows": "Today ", "means": "today", "same": False}], [{"window": 1, "shows": "Today", "means": "", "same": False}], ["x"]):
            self.assertNotIn("Before anything else", foresight.lines(notes(facts=["a"], chosen=chosen)), chosen)

    def test_moves_are_given_and_looked_at_again_when_they_are_made(self):
        self.got = notes(keys=["Up", "up", "left", "space"])
        ahead = self.done(self.ahead())
        self.assertIn("up, up, left, space", ahead.for_next())
        self.assertTrue(ahead.playing)
        self.assertFalse(ahead.after("press_keys", {"keys": "up, up"}, {"ok": True}, WINDOW, "Stock", drawn=True))
        self.assertTrue(ahead.after("press_keys", {"keys": "left, space"}, {"ok": True}, WINDOW, "Stock", drawn=True))
        self.assertIn("up, up, left, space", ahead.for_next())  # waits for the next ones
        self.assertIn("1. opened the list", self.asked[-1][0])
        self.assertTrue(ahead.after("press_keys", {"keys": "up, up, left, space"}, {"ok": True, "stopped_at": "up"}, WINDOW, "Stock", drawn=True))  # a wall
        self.assertNotIn("Moves worked out", ahead.again())

    def test_a_board_goes_along_and_another_part_of_it_is_thought_about(self):
        self.got, self.squares = notes(keys=["w", "a", "a", "d"]), "row 1: ABBA"
        ahead = self.done(self.ahead())
        self.assertIn("\nrow 1: ABBA", "".join(p for p in self.asked[0] if isinstance(p, str)))
        ahead.for_next()
        self.assertTrue(ahead.after("press_keys", {"keys": "w, a, a, d"}, {"ok": True, "pressed": ["w"], "left": "a, a, d", "new_view": True}, WINDOW, "Stock", drawn=True))
        self.assertIn("another part came into view", " ".join(line for line in self.done(ahead) and self.logged))

    def test_a_drawing_shows_something_else_after_a_click_with_the_same_title(self):
        self.got = notes(not_seen="the board, behind Start")
        ahead = self.done(self.ahead())
        ahead.take()
        self.assertFalse(ahead.after("click", {}, {"ok": True}, WINDOW, "Stock"))
        self.assertTrue(ahead.after("click", {}, {"ok": True}, WINDOW, "Stock", drawn=True))

    def test_one_key_after_the_other_in_a_drawing_is_nobodys_plan(self):
        ahead = self.done(self.ahead())
        ahead.take()
        for _ in range(foresight.WANDERS - 1):
            self.assertFalse(ahead.after("press_keys", {"keys": "right"}, {"ok": True}, WINDOW, "Stock", drawn=True))
        self.assertFalse(ahead.after("press_keys", {"keys": "right"}, {"ok": True}, WINDOW, "Stock", drawn=False))
        self.assertTrue(ahead.after("press_keys", {"keys": "down"}, {"ok": True}, WINDOW, "Stock", drawn=True))

    def test_what_was_missing_is_looked_for_where_it_can_be_now(self):
        self.got = notes(not_seen="the second page of the note")
        ahead = self.done(self.ahead())
        ahead.take()
        self.assertFalse(ahead.after("scroll", {}, {"ok": True}, WINDOW, "Stock"))
        self.assertTrue(ahead.after("switch_window", {}, {"ok": True}, 77, "Note page 2"))
        self.assertIn("Your notes from before", self.done(ahead).asked and self.asked[-1][0])
        for _ in range(40):  # never without an end
            self.done(ahead).take()
            ahead.after("switch_window", {}, {"ok": True}, 78, f"Page {len(self.asked)}")
        self.assertLessEqual(len(self.asked), foresight.MOST)

    def test_all_the_pages_of_a_display_are_thought_about(self):
        self.took = .15
        ahead = self.ahead()
        pages = {"ok": True, "screen": "it began again, so that was all of it", "pages": ["page 1:\n" + "Turku 7:10 track 1 late\n" * 3, "page 2:\nOulu 7:25"]}
        self.assertFalse(ahead.after("wait", {"all": True}, pages, WINDOW, "Trains"))  # the first notes are still on their way
        self.done(ahead)
        self.assertTrue(ahead.after("scroll", {}, {"ok": True}, WINDOW, "Trains"))  # so it's thought about with the next step
        self.assertIn('wait in "Trains":\npage 1:\nTurku 7:10 track 1 late', self.done(ahead).asked and self.asked[-1][0])
        self.assertFalse(ahead.after("scroll", {}, {"ok": True}, WINDOW, "Trains"))  # once

    def test_what_was_read_goes_along_and_what_urpal_says_doesnt(self):
        long = "The key is under the third stone from the gate, and the dog is called Karhu. " * 2
        self.assertEqual(foresight.told_in({"ok": True, "check": long, "file": {"text": long, "name": "a.txt"}, "rows": ["short", long + "2"], "n": 3}), [long, long + "2"])
        ahead = self.done(self.ahead())
        for n in range(30):
            ahead.after("read_file", {}, {"ok": True, "text": f"{n} {long * 30}"}, WINDOW, f"file {n}")
        self.assertLessEqual(sum(map(len, ahead.read.values())), foresight.READ_ALL)
        self.assertIn(("read_file", "file 29"), ahead.read)

    def test_the_check_at_the_end_gets_all_the_windows(self):
        ahead = self.done(self.ahead())
        ahead.take()
        more = ahead.for_check(WINDOW, [9])
        self.assertEqual(len(more["shots"]), 2)
        self.assertIn("the one in front", more["shots"][0][0])
        self.assertNotIn("which", more["shots"][0][0])
        self.assertIn("which 4", ahead.for_check(WINDOW, [9], {WINDOW: 4})["shots"][0][0])  # as the steps name it
        self.assertIn("open the stock list", more["known"])


class LastLook(Clean):
    RIGHT = {"actual": "", "one_by_one": [], "checked": [{"part": "a", "shows": "b", "right": True}], "fix": ""}

    def test_all_the_windows_go_to_the_check(self):
        with patch.object(foresight, "last_look", return_value=self.RIGHT) as large, patch.object(agents, "ask") as live, patch.object(agent, "log_line"):
            self.assertEqual(last_look.look("t", "d", "", "s", b"front", "", {}, "ok", more={"shots": [("window a", b"1"), ("window b", b"2")], "known": "bolts: 40"}), "")
            self.assertEqual([png for _, png in large.call_args[0][3]], [b"1", b"2"])  # the small one of the window in front isn't needed
            self.assertIn("bolts: 40", large.call_args[0][2])
            live.assert_not_called()
            last_look.look("t", "d", "", "s", b"file", "a.png", {}, "ok", more={"shots": [("window a", b"1")], "known": ""})
            self.assertEqual([png for _, png in large.call_args[0][3]], [b"file", b"1"])
            # The small models look when nobody else has room, but not at a drawing.
            self.assertEqual([one.kwargs["small"] for one in large.call_args_list], [True, False])

    def test_a_live_session_is_asked_first(self):
        def think(rules, parts, fields, wait, level, live, small, soon=0, alone=0):
            return live(), "live"
        with patch.object(foresight, "think", think), patch.object(agents, "ask", return_value=self.RIGHT) as live, patch.object(agent, "log_line"):
            self.assertEqual(last_look.look("t", "d", "", "s", b"front", "", {}, "ok", more={"shots": [("window a", b"1"), ("window b", b"2")], "known": ""}), "")
        self.assertEqual(live.call_args[0][5], [b"1", b"2"])
        self.assertIn("window b", live.call_args[0][2])

    def test_a_session_gets_several_pictures(self):
        live = MagicMock()
        live.next.side_effect = [{"setupComplete": {}}, {"toolCall": {"functionCalls": [{"name": "verdict", "args": {"fix": ""}}]}}]
        with patch.object(live_mode.Ready, "take", return_value=(live, None)):
            for png, many in (([b"1", b"2", b"3"], 3), (b"1", 1), (None, 0)):
                live.reset_mock()
                live.next.side_effect = [{"setupComplete": {}}, {"toolCall": {"functionCalls": [{"name": "verdict", "args": {"fix": ""}}]}}]
                self.assertEqual(agents.ask("s", last_look.VERDICT, "w", "low", 5, png), {"fix": ""})
                self.assertEqual(live.frame.call_count, many)


class Display(unittest.TestCase):
    """A display that turns its own pages."""
    def watched(self, pages, turns, most=6.0, stands=1.2, ticks=False, covered=False):
        """watch_pages() over a display that shows these pages one after the other, each for `turns` seconds. Covered: another window stands over it all the time."""
        began = time.time()

        def page():
            return pages[int((time.time() - began) / turns) % len(pages)]

        def look(*a, **k):
            shades = bytearray(b"\x14" * 900)
            shades[:300] = bytes([40 * (1 + pages.index(page())) % 250]) * 300
            if ticks:
                shades[600] = int(time.time() * 3) % 2 * 200
            return agent.Colours(bytes(shades))
        reader = SimpleNamespace(start=lambda *a: SimpleNamespace(wait=lambda most: [[(word, (60 * n, 30 * row, 50, 20)) for n, word in enumerate(line.split())] for row, line in enumerate(page().split("\n"))]))
        with patch.object(live_mode.Task, "look", (lambda task: agent.Colours(bytes(900))) if covered else look), patch.object(live_mode.Task, "own_look", look if covered else lambda task: b""), \
                patch.object(live_mode, "PAGES_WATCH", most), patch.object(live_mode, "PAGE_STANDS", stands), patch.object(live_mode, "NEW_STILL", .05), \
                patch.object(live_mode, "STEP_LOOK", .02), patch.object(window_set, "shot", return_value=(b"1", 1, 1)), patch.object(window_set, "empty", return_value=False), \
                patch.object(window_set, "one_picture", return_value=b"PNG"), patch.object(read_screen, "READER", reader), patch.object(agent, "log_line"), \
                patch.object(small_ask, "ask", side_effect=lambda words, fields, wait=True, picture=None: {"rows": [f"exact {words.split('page ')[1][0]}"]} if self.model else {}):
            task = live_mode.Task("which trains are late?", quiet)
            task.hwnd = WINDOW
            return task.watch_pages("the trains"), time.time() - began, task
    model = True
    BOARD = ["7:10 Turku track 1 late", "7:25 Oulu track 4 on time", "7:40 Pori track 2 late"]

    def test_every_page_once_and_no_longer(self):
        got, took, task = self.watched(self.BOARD, .3)
        self.assertEqual(got["pages"], ["page 1:\nexact 1", "page 2:\nexact 2", "page 3:\nexact 3"])
        self.assertIn("began again", got["screen"])
        self.assertLess(took, 1.4)
        self.assertIn("exact 2", str(task.read_words["worked out"]))

    def test_without_a_model_its_what_was_read_off_the_screen(self):
        self.model = False
        self.assertEqual(self.watched(self.BOARD, .3)[0]["pages"], [f"page {n}:\n{text}" for n, text in enumerate(self.BOARD, 1)])

    def test_every_page_is_told_to_gemini(self):
        """Real: a board with three pages was watched for 21 s and read right, and the answer said only that it began again: four of ten orders were known, those that happened to be shown last."""
        got = live_mode.tell(self.watched(self.BOARD, .3)[0], None)
        self.assertEqual([page.split("\n")[1] for page in got["pages"]], ["exact 1", "exact 2", "exact 3"])
        self.assertIn(live_mode.PAGES_TOLD, got["screen"])
        self.assertNotIn(live_mode.PAGES_TOLD, live_mode.tell(self.watched(self.BOARD[:1], 1, stands=.3)[0], None)["screen"])

    def test_one_that_stands_still_isnt_watched_for_a_minute(self):
        got, took, _ = self.watched(self.BOARD[:1], 1, stands=.5)
        self.assertIn("doesn't turn", got["screen"])
        self.assertEqual(len(got["pages"]), 1)
        self.assertLess(took, 1)

    def test_what_stands_over_it_doesnt_matter(self):
        """Real, on a slow machine: the window in front of the board was still closing, so nothing changed on the screen there, and page 1 of 3 was told as all of it."""
        self.assertEqual(self.watched(self.BOARD, .3, covered=True)[0]["pages"], ["page 1:\nexact 1", "page 2:\nexact 2", "page 3:\nexact 3"])

    def test_the_windows_own_picture_as_a_look(self):
        task = live_mode.Task("p", quiet)
        task.hwnd = WINDOW
        wide, high = 2 * live_mode.LOOK_WIDTH, 40
        with patch.object(live_mode, "usable", return_value=True), patch.object(window_set, "shot", return_value=(bytes([10, 20, 30, 0]) * (wide * high), wide, high)):
            look = task.own_look()
        places = live_mode.LOOK_WIDTH * 20
        self.assertEqual(bytes(look), bytes([10]) * places + bytes([20]) * places + bytes([30]) * places)
        self.assertEqual(agent.pixels_moved(look, look), (0, places))
        with patch.object(live_mode, "usable", return_value=True), patch.object(window_set, "shot", return_value=None):
            self.assertEqual(task.own_look(), b"")

    def test_a_clock_is_no_new_page(self):
        same = foresight.Pages.same
        page = " ".join(f"word{n}" for n in range(60))
        self.assertTrue(same(page + " 12:01", page + " 12:02"))
        self.assertFalse(same("7:10 Turku track 1", "7:25 Oulu track 4"))
        self.assertFalse(same("", ""))

    def test_a_table_with_other_numbers_is_another_page(self):
        one = agent.Colours(bytes(30000))
        other = bytearray(30000)
        other[100:140] = b"\xff" * 40
        self.assertTrue(live_mode.differs(one, agent.Colours(bytes(other))))
        self.assertFalse(live_mode.differs(one, agent.Colours(bytes(30000))))

    def test_the_wait_step_brings_it(self):
        task = live_mode.Task("p", quiet)
        task.hwnd = WINDOW
        with patch.object(task, "watch_pages", return_value={"ok": True}) as watched:
            self.assertEqual(task.act("wait", {"all": True, "for": "the trains"}), {"ok": True})
        watched.assert_called_once_with("the trains")


class Keys(unittest.TestCase):
    """A run of keys in a drawn game, each one watched."""
    def pressed(self, board, combos, over=None, moves=False, seen=None):
        """board: what each key does to the drawing; None for one that does nothing."""
        state, tapped, looks = [0], [], [0]

        def tap(*combo, **more):
            tapped.append(combo[0])
            state[0] += 1 if board.pop(0) else 0

        def look():
            looks[0] += 1
            return state[0], looks[0] if moves else 0
        with patch.object(desktop_apps, "bring_to_front", return_value=True), patch.object(desktop_apps.keys, "title", return_value="Game"), patch.object(desktop_apps.keys, "tap", side_effect=tap), \
                patch.object(desktop_apps, "on_this_keyboard", side_effect=lambda combo, hwnd: combo), patch.object(desktop_apps.user32, "GetForegroundWindow", return_value=WINDOW), \
                patch.object(desktop_apps, "ANSWERS_IN", .05):
            return desktop_apps.press_watched(WINDOW, [(k,) for k in combos], look, over=over, seen=seen), tapped

    def test_every_key_that_does_something(self):
        result, tapped = self.pressed([1, 1, 1], ["up", "a", "space"])
        self.assertEqual((result["pressed"], tapped), (["up", "a", "space"], ["up", "a", "space"]))
        self.assertNotIn("stopped_at", result)

    def test_the_same_key_again_and_again_isnt_watched_to_a_rest_each_time(self):
        """Real: 22 presses of an arrow took 4.4 s, 0.035 s or more of each for a drawing that stood still already."""
        waits = []
        with patch.object(desktop_apps.time, "sleep", side_effect=waits.append):
            result, tapped = self.pressed([1] * 12, ["left"] * 12)
            self.assertEqual(result["pressed"], ["left"] * 12)
            self.assertEqual(waits.count(desktop_apps.STANDS), 4)  # the first three, and the last
            waits.clear()
            self.pressed([1] * 6, ["left", "up"] * 3)
            self.assertEqual(waits.count(desktop_apps.STANDS), 6)
        self.assertEqual(self.pressed([1] * 6 + [0, 1, 1], ["left"] * 9)[0]["stopped_at"], "left")

    def test_the_first_one_that_does_nothing_ends_it(self):
        result, tapped = self.pressed([1, 0, 1, 1], ["left", "left", "down", "x"])
        self.assertEqual((result["stopped_at"], result["left"], tapped), ("left", "down, x", ["left", "left"]))

    def test_one_that_moves_by_itself_gets_no_key(self):
        self.assertEqual(self.pressed([1], ["up"], moves=True), ({"moves": True}, []))

    def test_what_watches_the_board_is_told_every_key_and_can_end_the_row(self):
        told = []
        result, tapped = self.pressed([1, 1, 1, 1], ["d", "d", "s", "d"], seen=lambda key, drawing: told.append((key, drawing[0])) or key == "s")
        self.assertEqual(told, [("", 0), ("d", 1), ("d", 2), ("s", 3)])
        self.assertEqual((result["new_view"], result["left"], tapped), (True, "d", ["d", "d", "s"]))
        self.assertNotIn("new_view", self.pressed([1], ["d"], seen=lambda key, drawing: True)[0], "nothing was left to press")

    def test_it_can_be_ended(self):
        result, tapped = self.pressed([1, 1, 1], ["up", "up", "up"], over=lambda: True)
        self.assertEqual((result["left"], tapped), ("up, up", ["up"]))


class SaveBox(unittest.TestCase):
    def test_a_name_takes_the_place_of_the_old_one(self):
        with patch.object(desktop_apps, "class_name", return_value=file_dialog.DIALOG), patch.object(desktop_apps, "text_box", return_value=5), patch.object(file_dialog, "save_name_box", return_value=5), \
                patch.object(file_dialog, "text", return_value="Unbenannt.png"), patch.object(file_dialog, "send") as send:
            self.assertTrue(desktop_apps.whole_name(WINDOW))
            send.assert_called_once_with(5, 0xB1, 0, -1)
            with patch.object(file_dialog, "save_name_box", return_value=6):  # the search box of that window
                self.assertFalse(desktop_apps.whole_name(WINDOW))
            with patch.object(desktop_apps, "class_name", return_value="Notepad"):
                self.assertFalse(desktop_apps.whole_name(WINDOW))


class NamesOfThings(FastSetup):
    """"Order 4711" on a board isn't a button that orders."""
    def task(self, *names):
        task = live_mode.Task("what is on the board?", quiet)
        task.hwnd = WINDOW
        task.marks = [{n: {"kind": "button", "name": name, "x": 1, "y": n} for n, name in enumerate(names, 1)}]
        return task

    def test_one_of_several_like_it_is_asked_about(self):
        with patch.object(small_ask, "ask", return_value={"is": "name"}) as ask:
            self.assertTrue(self.task("Report 12", "Report 13", "Close").numbered_thing("Report 12"))
            self.assertIn("Report 13", ask.call_args[0][0])
        with patch.object(small_ask, "ask", return_value={"is": "action"}):
            self.assertFalse(self.task("Pay 20", "Pay 50").numbered_thing("Pay 20"))
        with patch.object(small_ask, "ask", return_value={}):  # nobody can say: the card stays
            self.assertFalse(self.task("Block 3", "Block 4").numbered_thing("Block 3"))

    def test_a_single_one_is_a_button(self):
        with patch.object(small_ask, "ask", return_value={"is": "name"}) as ask:
            for names in (("Pay 20", "Cancel"), ("Delete 4 items", "Keep them"), ("Send", "Send later")):
                self.assertFalse(self.task(*names).numbered_thing(names[0]))
            ask.assert_not_called()

    def kind_told(self, label, does, words=False):
        """What the click on a thing read off the screen is told to be: "link" needs no card."""
        task = self.task("Menu")
        item = {"kind": "button", "name": label if words else read_screen.NO_WORDS + ", blue", "x": 100, "y": 100, "size": (30, 30), "rect": (85, 85, 115, 115), "read": (1, b"")}
        task.reading = SimpleNamespace(hwnd=WINDOW, items=[item], own=[item])
        with patch.object(small_ask, "button", return_value=does) as asked, patch.object(small_ask, "own_change", return_value=False), patch.object(read_screen, "still", return_value=True), \
                patch.object(live_mode.Task, "lists_nothing", return_value=True), patch.object(live_mode.Task, "read_off", return_value=[item]), patch.object(live_mode.Task, "to_prove"), \
                patch.object(agent, "click_in_window", return_value={"ok": True}) as click:
            task.click_read("Sheet", item, label, False, {})
        return click.call_args.kwargs.get("kind"), asked.call_count

    def test_what_a_picture_looks_like_is_no_action(self):
        """Real: "Order sheet icon" was Gemini's own name for a small picture on a tab, and a card asked whether to click it."""
        self.assertEqual(self.kind_told("Order sheet icon", "plain"), ("link", 1))
        for does in ("final", "sends", "comment", None):  # nobody can say: the card stays
            self.assertEqual(self.kind_told("Order sheet icon", does)[0], None, does)
        self.assertEqual(self.kind_told("Delete icon", "plain"), (None, 0))          # as short as what a button does
        self.assertEqual(self.kind_told("Send the reply icon", "plain"), (None, 0))  # what sends always asks
        self.assertEqual(self.kind_told("Order sheet now", "plain", words=True), (None, 0))  # it says so itself


class Told(FastSetup):
    """The whole loop: what goes to the quick session."""
    def setUp(self):
        super().setUp()
        self.start(patch.object(foresight, "ON", True))
        self.start(patch.object(foresight, "windows", return_value=[
            {"hwnd": WINDOW, "title": "Stock", "app": "Sheets", "place": "on the left", "shows": 1.0, "folder": ""}, {"hwnd": 9, "title": "Note.png", "app": "Photos", "place": "on the right", "shows": 1.0, "folder": ""}]))
        self.start(patch.object(foresight, "pictures", return_value=([], [])))
        self.start(patch.object(foresight.Ahead, "_live", return_value=None))
        self.start(patch.object(small_ask, "ask", return_value={"kind": "thought"}))

    def run_it(self, words, *steps, got=None):
        live = FakeLive([*steps, call("done", reply="ok")])
        with patch.object(live_mode, "Live", return_value=live), patch.object(foresight, "think", return_value=(got, "a model")):
            live_mode.run(words, quiet)
        return live

    def test_the_open_windows_go_along_with_the_first_message(self):
        live = self.run_it("close the second tab", call("click", mark=1, name="OK"))
        self.assertIn('"Note.png" (Photos), on the right', live.texts[0])
        self.assertIn("close the second tab", live.texts[0])

    def test_the_notes_come_before_the_first_step_that_writes(self):
        live = self.run_it(LONG, call("type_text", text="x bolts"), got=notes(facts=["bolts: 40"]))
        answers = [one["response"] for answer in live.answers for one in answer]
        self.assertTrue(any("bolts: 40" in str(one.get("worked_out")) for one in answers), answers)
        self.assertEqual(sum("bolts: 40" in str(one) for one in answers), 1)


if __name__ == "__main__":
    unittest.main()
