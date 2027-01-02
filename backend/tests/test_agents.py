"""Agent mode (agents.py): one request split over two agents side by side, each in its own window."""
import ctypes
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import agents
import cursors
import live_mode
from test_fast_mode import FakeLive, FastSetup, call, control, quiet

FRONT = live_mode.front_window  # the real one, before any test replaces it
AREAS = [(0, 0, 800, 900), (800, 0, 800, 900)]
PARTS = [{"open": "a.example", "task": "look at a", "only_waits": False, "steps": 4}, {"open": "b.example", "task": "look at b", "only_waits": False, "steps": 3}]


REAL_WIDE_ENOUGH = agents.wide_enough  # FastSetup fakes it; this test checks the real one

class FakeCursors:
    def __init__(self, *a):
        self.said, self.closed = [], False

    def say(self, name, text):
        self.said.append((name, text))

    def move(self, *a):
        pass

    def close(self):
        self.closed = True


class FakeLayer:
    """A picture on the screen, only noted down."""
    def __init__(self, film):
        self.visible, self.shown = False, []

    def show(self, picture, x, y, seen=1.0):
        self.visible = True
        self.shown.append((picture, x, y, seen))

    def hide(self):
        self.visible = False

    def keep_on_top(self, also=0):
        pass


class Bubble(unittest.TestCase):
    """What an agent says: typed into a small bubble a little below the middle of its half, which comes and goes. What it found always comes up there, each step
    only when the words at the cursors are off (test_cursor.py has those)."""
    def setUp(self):
        cursors.drawing()
        fake = patch.object(cursors, "Layer", FakeLayer)
        fake.start()
        self.addCleanup(fake.stop)
        self.now = 1000.0
        clock = patch.object(cursors.time, "time", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.pal = cursors.Pal("#FF5478", (800, 0, 800, 900), 1.0, False, untold=True)
        self.words = self.pal.words
        self.run_for(5)  # "Starting" has come and gone

    def run_for(self, seconds):
        for _ in range(round(seconds / 0.02)):
            self.now += 0.02
            self.pal.tick()

    def bottom(self):
        picture, _, y, _ = self.pal.card.shown[-1]
        return y + picture.size[1]

    def test_an_update_is_typed_in_below_the_middle_of_its_half_and_goes_away(self):
        self.pal.say("Opening a.example")
        self.run_for(0.3)
        self.assertTrue(0 < self.words.drawn < self.words.letters)  # part of it
        self.run_for(1)
        self.assertEqual(self.words.drawn, self.words.letters)
        picture, x, y, seen = self.pal.card.shown[-1]
        self.assertEqual(seen, 1)
        self.assertAlmostEqual(x + picture.size[0] / 2, 1200, delta=1)  # the middle of its half
        self.assertAlmostEqual(y + picture.size[1] - cursors.AROUND * 1.4, 900 * cursors.LOW, delta=3)  # below the middle, well off the taskbar
        self.run_for(cursors.STEP_STAYS + 0.5)
        self.assertFalse(self.pal.card.visible)

    def test_its_bottom_edge_stays_put_and_typed_words_are_not_drawn_again(self):
        self.pal.say("Opening a.example")
        self.run_for(1.5)
        one, drawn = self.bottom(), len(self.pal.card.shown)
        self.run_for(0.5)
        self.assertEqual(len(self.pal.card.shown), drawn)
        self.pal.say("Typing Logitech M185 wireless mouse in Search for products")
        self.run_for(1.5)
        self.assertEqual(len(self.words.lines), 2)
        self.assertAlmostEqual(self.bottom(), one, delta=1)

    def test_quick_updates_are_typed_quicker(self):
        words = "Typing Logitech M185 wireless mouse in Search"
        took = []
        for gap in (3.0, 0.9):
            for n in range(8):
                self.pal.say(f"{words} {n}")
                self.run_for(gap)
            took.append(self.words.typing)
        self.assertGreater(took[0], took[1] * 1.8)
        self.assertLess(took[1], 0.5)

    def test_every_update_comes_up_at_once(self):
        for word in ("one", "two", "three"):
            self.pal.say(word)
            self.pal.tick()
            self.assertEqual(self.words.said, word)
            self.run_for(0.06)

    def test_a_report_comes_at_once_and_stays_longer(self):
        self.pal.say("Opening a.example")
        self.run_for(0.04)
        self.pal.say("Done: the mouse is 780 rupees on Amazon.")
        self.assertTrue(self.words.said.startswith("Done"))
        self.run_for(self.words.typing + cursors.STEP_STAYS + 1)
        self.assertTrue(self.pal.card.visible)
        self.run_for(10)
        self.assertFalse(self.pal.card.visible)

    def test_long_words_are_cut_to_two_lines(self):
        lines, wide = cursors.in_lines("Opening a page " * 30, cursors.font(15), 300, 2, 1.0)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[1].endswith("…"))
        self.assertLessEqual(wide, 300)
        address = cursors.in_lines("https://example.com/" + "a" * 200, cursors.font(15), 300, 2, 1.0)[0]
        self.assertEqual(len(address), 2)  # one endless word is cut too

    def test_agents_have_the_colours_of_the_islands_look(self):
        css = (Path(__file__).resolve().parents[2] / "frontend/project/app/globals.css").read_text(encoding="utf-8")
        buddy = (Path(__file__).resolve().parents[1] / "Buddy.cs").read_text(encoding="utf-8")
        for look, colours in cursors.THEMES.items():
            self.assertEqual(len({c for _, c in colours}), 3)  # one each
            rule = css[css.index(f".fast-look-{look} {{"):].split("}")[0].replace(" ", "")
            for name, colour in colours[:2]:
                red, green, blue = (int(colour[n:n + 2], 16) for n in (1, 3, 5))
                if look != "citrus":
                    self.assertIn(f"rgb({red}{green}{blue}/", rule)
                words = cursors.shades(colour)[4]
                self.assertGreaterEqual(1.05 / (cursors.light(words) + 0.05), 3.1, (look, name))  # white words on it
            peel, zest, rim, words = (cursors.shades(colours[0][1])[n] for n in (1, 2, 3, 4))
            shown = cursors.filled(words, cursors.shades(colours[1][1])[4])
            for shade in shown + cursors.filled(words):
                self.assertGreaterEqual(1.05 / (cursors.light(shade) + 0.05), 3.1, look)  # white words on it
            row = "{ " + ", ".join("Color.FromArgb(0x%02X, 0x%02X, 0x%02X)" % (v >> 16 & 255, v >> 8 & 255, v & 255) for v in (peel, zest, rim, *shown)) + " }"
            self.assertIn(f'"{look}", new[] {row}', buddy)  # urPal's own cursor has the same first colour
        with patch.object(agents.library, "prefs", lambda: {"urpal-fast-look": "citrus"}):
            self.assertEqual([name for name, _ in agents.colours()][:2], ["Orange", "Black"])
        with patch.object(agents.library, "prefs", dict):
            self.assertEqual([name for name, _ in agents.colours()][:2], ["Orange", "Pink"])


class Split(FastSetup):
    """The quick session decides on the split, as its first step."""
    asks = "compare a and b"


    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode, "agents_wanted", return_value=True))

    def task(self, *lives, answer=("Both done.", "reports")):
        made, waiting, self.crews = [], list(lives), []
        case = self

        class Crew:
            def __init__(self, prompt, emit, parts, front, after, notes, pieces=None):
                self.stopped, self.said, self.later = threading.Event(), [], []
                case.crews.append((prompt, [p["task"] for p in parts], front, lives[0].closed))
                case.told = (after, notes)

            def run(self):
                return answer

        def connect(key, voice=False, context="", thinking=False, split=False):
            made.append(split in (True, "auto"))
            return waiting.pop(0)
        with patch.object(live_mode, "Live", side_effect=connect), patch.object(agents, "Crew", Crew):
            live_mode.run(self.asks, quiet)
        return made

    def test_a_request_with_two_parts_goes_to_the_agents(self):
        live = FakeLive([call("split", parts=PARTS)])
        self.assertEqual(self.task(live), [True])
        # its own session is closed before theirs begin: a key allows only a few at once
        self.assertEqual(self.crews, [("compare a and b", ["look at a", "look at b"], 111, True)])
        self.assertEqual((self.finished, self.normal, self.clicks), (["Both done."], [], []))

    def test_no_windows_for_the_agents_and_one_agent_does_it(self):
        first, second = FakeLive([call("split", parts=PARTS)]), FakeLive([call("split", parts=PARTS), call("done", reply="Done alone.")])
        self.assertEqual(self.task(first, second, answer=None), [True, False])
        self.assertEqual((len(self.crews), self.finished), (1, ["Done alone."]))
        self.assertEqual(second.answers[0][0]["response"]["next"], live_mode.NOT_SPLIT)  # asked again: never a second time

    def test_what_comes_after_the_agents_parts_is_done_by_one_agent_with_what_they_found(self):
        self.controls = [control("button", "Go", 100, 100)]
        first = FakeLive([call("split", parts=PARTS, after_in="Notepad", after="write it in Notepad", notes=False)])
        second = FakeLive([call("click", name="Go", x=100, y=100), call("done", reply="A is cheaper. It's in Notepad.")])
        self.task(first, second, answer=("A is cheaper.", "Orange: A 900. Pink: B 950"))
        self.assertEqual(self.told, ("write it in Notepad", False))
        self.assertEqual((self.finished, len(self.clicks)), (["A is cheaper. It's in Notepad."], 1))
        self.assertIn("Orange: A 900. Pink: B 950", second.texts[0])
        self.assertIn("Do only this, with that answer: write it in Notepad", second.texts[0])
        self.assertIn("the answer is: A is cheaper.", second.texts[0])

    def test_the_last_answer_tells_what_the_agents_found(self):
        # "I have saved the license type and copyright line": what they are, and that the other part's text wasn't sent, was never told.
        self.controls = [control("button", "Go", 100, 100)]
        found = "Der Zug fährt um 14:05 von Gleis 7. Das Formular ist ausgefüllt, aber nicht abgeschickt."
        for last, told in (("Es steht in notiz.txt.", f"{found}\nEs steht in notiz.txt."), (f"{found} Es steht in notiz.txt.", f"{found} Es steht in notiz.txt.")):
            self.finished.clear()
            first = FakeLive([call("split", parts=PARTS, after_in="Notepad", after="write it in Notepad", notes=False)])
            self.task(first, FakeLive([call("click", name="Go", x=100, y=100), call("done", reply=last)]), answer=(found, "Orange: 14:05"))
            self.assertEqual(self.finished, [told])

    def test_nothing_after_is_nothing(self):
        for where, after in (("", "compare them and tell the user"), ("None", "tell the user"), ("", ""), (None, None), ("Notepad", ""), ('""', "x")):
            self.finished.clear()
            self.task(FakeLive([call("split", parts=PARTS, after_in=where, after=after, notes=True)]))
            self.assertEqual((self.told, self.finished), (("", True), ["Both done."]))
        self.assertEqual(agents.after_of({"after_in": "c.example/form", "after": "type its name"}), "type its name (in c.example/form)")

    def test_what_the_agents_found_is_kept_when_the_limit_stops_the_rest(self):
        # It crashed here, with nothing said at all.
        refused = [FakeLive([]) for _ in range(1 + 3)]  # and once more for each wait
        for live in refused:
            live.script = [{"_closed": "1011 You exceeded your current quota, please check your plan and billing details."}]
        with patch.object(live_mode, "ROOM_WAITS", (0, 0, 0)):
            self.task(FakeLive([call("split", parts=PARTS, after_in="Notepad", after="write it in Notepad", notes=False)]), *refused,
                      answer=("A is cheaper.", "Orange: A 900. Pink: B 950"))
        self.assertEqual(self.finished, ["A is cheaper. I haven't done the rest yet. " + live_mode.COOL_DOWN])

    def test_who_asks_for_two_agents_gets_two_with_work_from_the_start(self):
        # "let 1 agent do that and 1 agent to draft": the second only waited, so one agent did it all, and no draft came.
        self.asks = "research a and let 1 agent draft something about b"
        live = FakeLive([call("split", parts=[PARTS[0], dict(PARTS[1], only_waits=True)]), call("split", parts=PARTS)])
        self.task(live)
        self.assertEqual(live.answers[0][0]["response"]["next"], live_mode.SPLIT_AGAIN)
        self.assertEqual((len(self.crews), self.finished), (1, ["Both done."]))

    def test_asked_again_only_once(self):
        self.controls, self.asks = [control("button", "Go", 100, 100)], "do it with 2 agents"
        waits = [PARTS[0], dict(PARTS[1], only_waits=True)]
        live = FakeLive([call("split", parts=waits), call("split", parts=waits), call("click", name="Go", x=100, y=100), call("done", reply="Done.")])
        self.task(live)
        self.assertEqual([x[0]["response"].get("next") for x in live.answers[:2]], [live_mode.SPLIT_AGAIN, live_mode.NOT_SPLIT])
        self.assertEqual((self.crews, self.finished), ([], ["Done."]))

    def test_a_part_for_an_app_is_no_split_with_a_browser_in_front(self):
        for in_app, two in ((True, False), (False, True)):
            parts = [{"open": "this window", "task": "draw a house in Paint", "in_app": in_app}, dict(PARTS[1], in_app=False)]
            with patch.object(live_mode, "is_browser", return_value=True):
                self.assertEqual(bool(agents.parts_of({"parts": parts}, 7)), two)

    def test_a_part_that_only_waits_is_no_split(self):
        self.controls = [control("button", "Go", 100, 100)]
        waits = [PARTS[0], dict(PARTS[1], only_waits=True)]
        live = FakeLive([call("split", parts=waits), call("click", name="Go", x=100, y=100), call("done", reply="Done.")])
        self.task(live)
        self.assertEqual((self.crews, self.finished, len(self.clicks)), ([], ["Done."], 1))
        self.assertEqual(live.answers[0][0]["response"]["next"], live_mode.NOT_SPLIT)

    def test_only_two_real_parts_count(self):
        here = [dict(PARTS[0], open="this window"), dict(PARTS[1], open="this window")]
        app = [PARTS[0], dict(PARTS[1], open="Paint")]
        self.start(patch.object(live_mode, "is_browser", side_effect=lambda hwnd: hwnd == 7))
        self.assertFalse(agents.parts_of({"parts": [here[0], PARTS[1]]}, 8))  # "this window" is an app
        same = [dict(p, task="find the cheapest hotel") for p in PARTS]  # the same words, two sites
        opened = [PARTS[0], dict(PARTS[1], steps=0)]
        for parts, two in ((same, True), (opened, True), (app, False), (PARTS, True), (PARTS[:1], False), ([], False), (None, False), ("both", False), ([PARTS[0], PARTS[0]], False),
                           ([PARTS[0], {"open": "b"}], False), (here, False), ([here[0], PARTS[1]], True), (PARTS + PARTS[:1], False)):
            self.assertEqual(bool(agents.parts_of({"parts": parts}, 7)), two, parts)

    def test_one_question_for_one_place_is_no_split(self):
        # Real: both agents were sent to the same site with the same question, in other words, and it took 66 s.
        def two(request, *parts):
            return bool(agents.parts_of({"parts": [{"open": site, "task": task} for site, task in parts]}, 7, request))
        ask = "has the museum said when the night tour is and what it costs"
        self.assertFalse(two(ask, ("museum.example/tours", "Find when the night tour is and what it costs."), ("https://www.museum.example", "Look up the night tour: when it is, and report what it costs too.")))
        self.assertTrue(two(ask, ("museum.example", "Find when the night tour is."), ("tickets.example", "Find when the night tour is.")))         # two places
        self.assertTrue(two("cheapest hotel in rome and in goa", ("rooms.example", "Find the cheapest hotel in Rome."), ("rooms.example", "Find the cheapest hotel in Goa.")))
        self.assertTrue(two("precio del tren a Lugo y a Vigo", ("tren.example", "Busca el precio del tren a Lugo."), ("tren.example", "Busca el precio del tren a Vigo.")))
        self.assertFalse(two("precio del tren a Lugo", ("tren.example", "Busca el precio del tren a Lugo."), ("tren.example", "Mira cu\u00e1nto cuesta ir a Lugo, precio del tren.")))
        # Asked in one language, written down in another: two cities are still two parts, and one is one.
        self.assertTrue(two("\u6771\u4eac\u3068\u5927\u962a\u306e\u5929\u6c17", ("weather.example", "Report the weather in Tokyo."), ("weather.example", "Report the weather in Osaka.")))
        self.assertFalse(two("\u6771\u4eac\u306e\u5929\u6c17", ("weather.example", "Report the weather in Tokyo."), ("weather.example", "Report the weather in Tokyo now, for today.")))
        self.assertTrue(two("compare model 14 and 15", ("shop.example", "Find the price of model 14."), ("shop.example", "Find the price of model 15.")))

    def test_with_agents_off_a_request_that_asks_for_side_by_side_work_still_gets_them(self):
        """Agents turned off: the split is still offered, with rules that allow it only when the request asks for side-by-side work
        (in any words, judged by Gemini, not by a list of words), and a narrow screen offers nothing."""
        sent = []

        class Socket:
            def __init__(self, key):
                pass

            def send(self, message):
                sent.append(message["setup"])

            def recv(self):
                return None
            closed = ""
        with patch.object(live_mode, "Socket", Socket):
            live_mode.Live("k", split="asked"), live_mode.Live("k", split="auto")
        words = [s["systemInstruction"]["parts"][0]["text"] for s in sent]
        names = [[t["name"] for t in s["tools"][0]["functionDeclarations"]] for s in sent]
        self.assertTrue(words[0].startswith(live_mode.SPLIT_ASKED) and "split" in names[0])
        self.assertTrue(words[1].startswith(live_mode.SPLIT_FIRST) and "split" in names[1])
        self.assertIn("6. The user asks for the work to be shared out or done side by side", live_mode.SPLIT_FIRST)
        with patch.object(live_mode, "agents_wanted", return_value=False), patch.object(agents, "wide_enough", return_value=True):
            self.assertEqual(live_mode.agents_offer(), "asked")
        with patch.object(live_mode, "agents_wanted", return_value=True):
            self.assertEqual(live_mode.agents_offer(), "auto")
        with patch.object(live_mode, "agents_wanted", return_value=False), patch.object(agents, "wide_enough", return_value=False):
            self.assertEqual(live_mode.agents_offer(), "")

    def test_it_is_offered_first_and_never_to_an_agent_a_thinking_session_or_voice(self):
        sent = []

        class Socket:
            def __init__(self, key):
                pass

            def send(self, message):
                sent.append(message["setup"])

            def recv(self):
                return None
            closed = ""
        crew = object.__new__(agents.Crew)
        crew.said = []
        crew.prompt, crew.board, crew.cursors, crew.notes, crew.after = "compare a and b", agents.Board(), None, True, "fill in the form"
        crew.members = [agents.Member(crew, n, p, a) for n, (p, a) in enumerate(zip(PARTS, AREAS))]
        with patch.object(live_mode, "Socket", Socket):
            live_mode.Live("k", split=True), live_mode.Live("k"), live_mode.Live("k", thinking=True, split=True), live_mode.Live("k", voice=True)
            agent.TASK.crew = crew.members[1]
            try:
                live_mode.Live("k")
            finally:
                agent.TASK.crew = None
        names = [[t["name"] for t in s["tools"][0]["functionDeclarations"]] for s in sent]
        words = [s["systemInstruction"]["parts"][0]["text"] for s in sent]
        self.assertEqual([n[0] == "split" for n in names], [True, False, False, False, False])
        self.assertEqual([w.startswith("WORK FOR TWO GOES TO YOUR AGENTS FIRST") for w in words], [True, False, False, False, False])
        self.assertTrue(words[4].startswith("FIRST PRIORITY: THE WORK IS SPLIT") and "You are agent Pink" in words[4])
        self.assertTrue({"share", "wait_for_note", "click", "keyboard"} <= set(names[4]) and not {"think", "split"} & set(names[4]))
        self.assertIn("never you: fill in the form", words[4])
        self.assertIn(live_mode.SYSTEM, words[4])  # every rule of one agent holds for each of them

    def test_off_in_the_settings_or_on_a_narrow_screen_it_is_not_offered(self):
        for setting, wide, want in (("auto", 1280, True), ("off", 1280, False), ("auto", 500, False)):
            with patch.object(agents.answer_memory, "setting", return_value=setting), patch.object(agents, "wide_enough", REAL_WIDE_ENOUGH), \
                 patch.object(agents, "areas", return_value=[(0, 0, wide, 900)] * 2), \
                 patch.object(agents.desktop_apps.user32, "GetDpiForSystem", return_value=96, create=True):
                self.assertEqual(agents.wanted(), want)


class HowMany(FastSetup):
    """"Always use one agent", said, typed or with the pill."""

    def setUp(self):
        super().setUp()
        self.saved = {}
        self.start(patch.object(agents.answer_memory, "setting", side_effect=lambda name, default="": self.saved.get(name, default)))
        self.start(patch.object(agents.answer_memory, "set_setting", side_effect=self.saved.__setitem__))
        self.wide = self.start(patch.object(agents, "wide_enough", return_value=True))

    def test_one_and_back_to_two(self):
        self.assertTrue(agents.wanted())
        one = live_mode.how_many(1)
        self.assertFalse(agents.wanted())
        self.assertIn("use two agents", one["next"])  # how to go back is always told
        self.assertTrue(live_mode.how_many(2)["ok"] and agents.wanted())
        self.assertFalse(live_mode.how_many(3)["ok"])
        self.assertTrue(agents.wanted())

    def test_two_on_a_narrow_screen_says_that_it_cannot(self):
        self.wide.return_value = False
        self.assertIn("too narrow", live_mode.how_many(2)["next"])

    def test_the_pill_saves_the_same_setting(self):
        self.assertEqual(agents.library.handle({"action": "set_agents", "count": 1}), (200, {"count": 1}))
        self.assertFalse(agents.wanted())
        for count in (0, 3, "1", None):
            self.assertEqual(agents.library.handle({"action": "set_agents", "count": count})[0], 400)
        agents.library.handle({"action": "set_agents", "count": 2})  # Undo
        self.assertTrue(agents.wanted())

    def test_it_is_a_tool_of_the_main_session_only(self):
        sent = []
        self.start(patch.object(live_mode, "Socket", side_effect=lambda key: types.SimpleNamespace(
            send=lambda m: sent.append(m["setup"]), recv=lambda: None, close=lambda: None)))
        for more in ({}, {"split": True}, {"voice": True}, {"voice": True, "split": True}, {"thinking": True}):
            live_mode.Live("k", **more)
        names = [[f["name"] for tool in s["tools"] for f in tool.get("functionDeclarations", [])] for s in sent]
        self.assertEqual(["set_agents" in n for n in names], [True, True, True, True, False])
        self.assertEqual(["split" in n for n in names], [False, True, False, True, False])
        self.assertEqual(["stop_listening" in n for n in names], [False, False, True, True, False])  # only what listens can stop it


class Together(FastSetup):
    """Two agents at work, with their windows, cursors and Gemini faked."""

    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode, "front_window", FRONT))
        self.start(patch.object(agents, "take_turns"))
        self.start(patch.object(agents.Crew, "tidy"))
        self.start(patch.object(agents, "areas", return_value=AREAS))
        self.start(patch.object(agents, "covering", return_value=None))
        self.start(patch.object(agents.cursors, "Cursors", FakeCursors))
        self.asked = []
        self.start(patch.object(agents, "ask", side_effect=lambda system, tool, words, thinking: self.asked.append(words) or {"reply": "A is cheaper."}))
        self.start(patch.object(agents.Member, "front", lambda member: 501 + member.number))
        self.start(patch.object(agents.Crew, "open_windows", return_value=True))
        self.sent = []

    def crew(self, orange, pink, **more):
        waiting, self.connected = {"Orange": list(orange), "Pink": list(pink)}, []

        def connect(*_a, **_k):
            member = live_mode.mine()
            live = waiting[member.name].pop(0)
            live.rules = member.rules()
            self.connected.append((member.name, time.time()))
            return live
        with patch.object(live_mode, "Live", side_effect=connect):
            self.made = agents.Crew("compare a and b", lambda kind, **f: self.sent.append((kind, f)), PARTS, **more)
            return self.made.run()

    def test_each_does_its_part_in_its_own_window_and_one_answer_comes_out(self):
        self.page = "Room 900"
        orange = FakeLive([call("share", note="A costs 900"), call("done", reply="A: 900")])
        pink = FakeLive([None, None, None, None, call("wait_for_note", what="A's price"), call("done", reply="B: 950")])
        self.assertEqual(self.crew([orange], [pink], notes=True)[0], "A is cheaper.")
        self.assertIn("look at a", orange.texts[0])
        self.assertIn("Room 900", orange.texts[0])  # it reads its page whole: no scrolling in half a screen
        self.assertIn("look at b", pink.texts[0])
        self.assertEqual(pink.answers[0][0]["response"]["notes_from_others"][0], "Orange: A costs 900")
        self.assertTrue({501, 502} <= set(self.captured))
        self.assertIn("A: 900", self.asked[0])
        self.assertIn("B: 950", self.asked[0])
        self.assertEqual(self.finished, [])  # one answer, given by the main agent: no agent ends the task by itself
        self.assertEqual({k for k, _ in self.sent}, {"status", "did"})  # what they're doing is on their own cards; the page only hears what's finished, and by whom
        self.assertTrue({f.get("who") for k, f in self.sent if k == "did"} <= {0, 1})
        self.assertEqual([f["agents"] for _, f in self.sent if "agents" in f], [2])  # urPal's own bubble goes up by the island
        self.assertTrue(self.made.cursors.closed)

    def test_they_connect_while_their_windows_open(self):
        # Each began to connect when all windows were there: 0.7 s in half of the user's sessions, 1.6 at most, and nothing else went on meanwhile.
        opened = []
        with patch.object(agents.Crew, "open_windows", side_effect=lambda: time.sleep(0.3) or opened.append(time.time()) or True):
            self.crew([FakeLive([call("done", reply="A: 900")])], [FakeLive([call("done", reply="B: 950")])])
        self.assertEqual(sorted(name for name, _ in self.connected), ["Orange", "Pink"])  # once each
        self.assertLess(max(at for _, at in self.connected), opened[0] - 0.1)
        self.assertIn("A: 900", self.asked[0])

    def test_a_session_that_was_told_something_else_is_not_used(self):
        # "Not B, use C" while the windows open: the one connected already knows only the old part.
        old, new = FakeLive([call("done", reply="B: 950")]), FakeLive([call("done", reply="C: 800")])
        old.ws, closed = types.SimpleNamespace(close=lambda: closed.append(1)), []

        def windows():
            time.sleep(0.1)
            self.made.members[1].change = ("not b, use c", "look at c")
            return True
        with patch.object(agents.Crew, "open_windows", side_effect=windows):
            self.crew([FakeLive([call("done", reply="A: 900")])], [old, new])
        self.assertIn("C: 800", self.asked[0])
        self.assertNotIn("B: 950", self.asked[0])
        self.assertEqual((closed, old.texts), ([1], []))

    def test_sessions_nobody_needs_are_closed(self):
        lives, closed = [FakeLive([]), FakeLive([])], []
        for live in lives:
            live.ws = types.SimpleNamespace(close=lambda: closed.append(1))
        with patch.object(agents.Crew, "open_windows", side_effect=lambda: time.sleep(0.1)):  # one agent does it all
            self.assertIsNone(self.crew(lives[:1], lives[1:]))
        self.assertEqual(closed, [1, 1])

    def test_a_connection_that_fails_ahead_is_made_as_always(self):
        tries = []

        def connect(*_a, **_k):
            tries.append(live_mode.mine().name)
            if len(tries) <= 2:
                raise ConnectionError("away")
            live = FakeLive([call("done", reply=f"{live_mode.mine().name}: 900")])
            live.rules = live_mode.mine().rules()
            return live
        with patch.object(live_mode, "Live", side_effect=connect), \
             patch.object(agents.Crew, "open_windows", side_effect=lambda: time.sleep(0.1) or True):
            agents.Crew("compare a and b", quiet, PARTS).run()
        self.assertEqual(len(tries), 4)
        self.assertTrue("Orange: 900" in self.asked[0] and "Pink: 900" in self.asked[0])

    def test_its_first_look_is_at_a_page_and_not_at_an_empty_tab(self):
        # Real: Enter didn't open GitHub's issues, Chrome was told to, and the agent saw "New Tab": it typed the address again, 3 s later.
        chrome, crew = agents.chrome_agents, agents.Crew("p", quiet, PARTS)
        member = crew.members[0]
        chrome.own(5, 7, "Orange", "#ff8c00")
        self.addCleanup(chrome.finish, close=False)
        member.windows, member.since = [5], time.time()
        chrome._page({"window": 7, "status": "complete", "url": "chrome://newtab/"})
        went = []

        def go():
            went.append(1)
            for after, status in ((0.15, "loading"), (0.25, "complete")):
                threading.Timer(after, chrome._page, ({"window": 7, "status": status, "url": "https://a.example/"},)).start()
        member.arriving = [go]
        with patch.object(chrome.chrome_bridge, "connected", return_value=True):
            began = time.time()
            member.arrive()
            self.assertTrue(0.24 <= time.time() - began < 0.5, time.time() - began)
            member.arrive()  # working once more, on a changed part: nothing to wait for
            self.assertLess(time.time() - began, 0.6)
            member.arriving, member.since = [lambda: None], time.time() + 1  # a site that doesn't answer: Stop still works
            agent.TASK.stop = switch = threading.Event()
            threading.Timer(0.1, switch.set).start()
            try:
                self.assertRaises(agent.Stopped, member.arrive)
            finally:
                agent.TASK.stop = None
        self.assertEqual(went, [1])

    def test_the_rules_say_chromes_window_before_it_is_there(self):
        member = agents.Crew("p", quiet, [dict(PARTS[0], open="https://a.example"), dict(PARTS[1], open="this window")]).members
        with patch.object(agents.chrome_agents, "ready", return_value=True):
            self.assertEqual([agents.CHROME in one.rules() for one in member], [True, False])
        with patch.object(agents.chrome_agents, "ready", return_value=False):
            self.assertNotIn(agents.CHROME, member[0].rules())
        member[0].windows = [5]
        with patch.object(agents.chrome_agents, "ready", return_value=True), patch.object(agents.chrome_agents, "owns", return_value=False):
            self.assertNotIn(agents.CHROME, member[0].rules())  # opened the old way after all

    def test_what_an_agent_only_noted_goes_along_with_its_report(self):
        # "I have identified the license type", and which one it is stood only in its note for the other: the step after them searched Google for it.
        orange = FakeLive([call("share", note="The ferry leaves at 6:40 from pier 3"), call("share", note="B is closed"), call("done", reply="I found the ferry. B is closed.")])
        reports = self.crew([orange], [FakeLive([call("done", reply="B: 950")])], notes=True)[1]
        self.assertIn("I found the ferry. B is closed. (It noted while working: The ferry leaves at 6:40 from pier 3)\n", reports)  # not what the report says itself
        self.assertIn("6:40 from pier 3", self.asked[0])  # for the one answer too
        with patch.object(agents, "ask", side_effect=OSError("gone")):  # and when it can't be put together
            orange = FakeLive([call("share", note="The ferry leaves at 6:40"), call("done", reply="I found the ferry.")])
            self.assertIn("6:40", self.crew([orange], [FakeLive([call("done", reply="B: 950")])], notes=True)[0])

    def talk(self, orange, pink, meanings, when=0.1):
        """The crew works while the user says something: each meaning is what Gemini makes of one sentence."""
        pieces = agents.mic.Pieces(lambda sound: None, lambda what: None)
        pieces.rest()

        def speak():
            while not pieces.meanwhile:
                time.sleep(0.01)
            time.sleep(when)
            for sound in [bytes(3200)] + [_isolate.VOICE] * 4 + [bytes(3200)] * 9:
                if pieces.meanwhile:
                    pieces(sound)
        threading.Thread(target=speak, daemon=True).start()
        with patch.object(agents, "understand", side_effect=lambda sound, words: self.situations.append(words) or meanings.pop(0)):
            return self.crew(orange, pink, pieces=pieces)

    def setUp_talk(self):
        self.situations = []

    def test_a_change_reaches_only_the_agent_it_is_for(self):
        # Real: "not Flipkart, use Croma", heard by both sessions, made the Amazon agent give up too.
        self.setUp_talk()
        orange = FakeLive([None] * 30 + [call("wait", seconds=0), call("done", reply="A: 900")])
        pink = FakeLive([None] * 30 + [call("done", reply="B: 950"), call("done", reply="C: 800")])
        answer = self.talk([orange], [pink], [{"heard": "not b, use c", "kind": "change", "agent_1": "", "agent_2": "look at c"}])
        self.assertEqual(answer[0], "A is cheaper.")
        self.assertNotIn("your_part_changed", str(orange.answers))
        self.assertIn("look at c", str(pink.answers[0]))  # its report was held: it was about the old part
        self.assertIn("C: 800", self.asked[0])
        self.assertIn("not b, use c", self.asked[0])  # the answer is held against the request as it is now
        self.assertIn("look at b", self.situations[0])

    def test_an_agent_that_had_finished_does_its_changed_part_again(self):
        self.setUp_talk()
        orange = FakeLive([None] * 60 + [call("done", reply="A: 900")])
        self.talk([orange], [FakeLive([call("done", reply="B: 950")]), FakeLive([call("done", reply="C: 800")])],
                  [{"heard": "not b, use c", "kind": "change", "agent_2": "look at c"}])
        self.assertIn("C: 800", self.asked[0])
        self.assertNotIn("B: 950", self.asked[0])

    def test_stop_said_out_loud_ends_the_agents_and_not_voice_mode(self):
        self.setUp_talk()
        agent.TASK.stop = switch = threading.Event()
        try:
            reply, _ = self.talk([FakeLive([])], [FakeLive([])], [{"heard": "stop", "kind": "stop"}])
        finally:
            agent.TASK.stop = None
        self.assertEqual((reply, self.asked, switch.is_set()), ("Stopped.", [], False))

    def test_something_else_is_kept_for_after_and_other_talk_is_left_alone(self):
        self.setUp_talk()
        crew = agents.Crew("p", quiet, PARTS)
        crew.heard({"heard": "then open claude", "kind": "later", "later": "Open Claude"})
        crew.heard({"heard": "mom, dinner is at eight", "kind": "not_for_us"})
        self.assertEqual((crew.later, crew.said, [m.change for m in crew.members]), (["Open Claude"], [], [None, None]))
        crew.reported = True  # the answer is being written already
        crew.heard({"heard": "only the black one", "kind": "change", "agent_1": "x"})
        self.assertEqual(crew.later, ["Open Claude", "only the black one"])

    def ears(self, sounds, understand):
        """What the crew is told when these pieces of 100 ms come in; loud ones are 1, quiet ones 0."""
        crew, told = agents.Crew("p", quiet, PARTS), []
        crew.heard = told.append
        pieces = agents.mic.Pieces(lambda sound: None, lambda what: None)
        with patch.object(agents, "understand", side_effect=understand), patch.object(agents.Crew, "situation", return_value=""):
            ears = agents.Ears(crew, pieces)
            for loud in sounds:
                pieces.meanwhile(_isolate.VOICE if loud else bytes(3200))
                time.sleep(0.005)
            ears.settle()
            ears.close()
        return told

    def test_understanding_begins_before_the_pause_is_over_and_is_asked_for_once(self):
        asked = []
        told = self.ears([0] + [1] * 5 + [0] * 8, lambda sound, words: asked.append(len(sound)) or {"heard": "x"})
        self.assertEqual((len(asked), told), (1, [{"heard": "x"}]))

    def waits(self, mine, sounds, understands=0.0):
        """How long the end waits for this sound; mine: how loud and how high the user's own voice is."""
        crew, pieces = agents.Crew("p", quiet, PARTS), agents.mic.Pieces(lambda sound: None, lambda what: None)
        crew.heard, (pieces.voice, height) = lambda got: None, mine
        pieces.mine.extend([height] * 20)
        with patch.object(agents, "understand", side_effect=lambda sound, words: time.sleep(understands) or {"heard": "x"}), \
             patch.object(agents.Crew, "situation", return_value=""):
            ears = agents.Ears(crew, pieces)
            for sound in sounds:
                pieces.meanwhile(sound)
            began = time.time()
            ears.settle(most=0.6, others=0.2)
            took = time.time() - began
            ears.close()
        return took

    def test_the_end_waits_for_the_user_and_not_for_a_tv(self):
        # With a TV on it was 4 s before the answer was written, and 4 s after.
        speech, quiet_room = [bytes(3200)] + [_isolate.VOICE] * 6, [bytes(3200)] * 9
        heard = agents.mic.Pieces(lambda sound: None, lambda what: None)
        for sound in speech:
            heard(sound)
        loud, high = heard.top, heard.tones[-1]
        self.assertGreaterEqual(self.waits((loud, high), speech), 0.6)  # they're still speaking
        self.assertTrue(0.2 <= self.waits((loud * 5, high), speech) < 0.4)  # much softer than they are
        self.assertTrue(0.2 <= self.waits((loud * 5, high), speech + quiet_room, understands=1.0) < 0.4)  # and what it means isn't waited for either
        self.assertGreaterEqual(self.waits((loud, high), speech + quiet_room, understands=1.0), 0.6)
        self.assertLess(self.waits((loud, high), quiet_room), 0.1)

    def test_half_a_sentence_understood_early_never_counts(self):
        # "Not Flipkart ... use Croma": the first half alone would end that agent's work.
        told = self.ears([0] + [1] * 5 + [0] * 5 + [1] * 5 + [0] * 8, lambda sound, words: {"heard": len(sound) // 3200})
        self.assertEqual(len(told), 1)
        self.assertGreater(told[0]["heard"], 14)

    def test_pausing_a_lot_costs_two_early_tries_at_most(self):
        asked = []
        self.ears([0] + ([1] * 4 + [0] * 5) * 5 + [1] * 4 + [0] * 8, lambda sound, words: asked.append(1) or {"heard": "x"})
        self.assertEqual(len(asked), 3)  # and the whole sentence

    def test_an_early_try_that_fails_is_asked_again(self):
        answers = [ConnectionError("away"), {"heard": "x"}]
        self.assertEqual(self.ears([0] + [1] * 5 + [0] * 8, answers), [{"heard": "x"}])

    def test_a_change_that_changes_nothing_is_not_lost(self):
        crew = agents.Crew("p", quiet, PARTS)
        crew.heard({"heard": "and then open claude", "kind": "change", "agent_1": PARTS[0]["task"], "agent_2": ""})
        self.assertEqual((crew.later, crew.said), (["and then open claude"], []))

    def test_the_browser_is_not_among_the_names_to_listen_for(self):
        shown = [{"title": "Shop - Google Chrome", "app": "chrome"}, {"title": "Claude", "app": "claude"}]
        with patch.object(live_mode.desktop_apps, "list_open_windows", return_value=shown):
            self.assertEqual(live_mode.open_names(browsers=False), ["Claude"])
            self.assertEqual(live_mode.open_names(), ["Google Chrome", "Claude"])

    def test_not_understood_changes_nothing(self):
        self.setUp_talk()
        done = [FakeLive([None] * 20 + [call("done", reply="A: 900")])], [FakeLive([None] * 20 + [call("done", reply="B: 950")])]
        self.assertEqual(self.talk(*done, [])[0], "A is cheaper.")  # pop from an empty list: as when Gemini is away

    def test_a_report_goes_back_for_an_option_that_could_win_and_was_never_opened(self):
        crew = agents.Crew("p", quiet, PARTS)
        member, titles = crew.members[0], ["All hotels", "The Dunes on BeachRooms"]

        def option(name, opened=False, why="", total=0):
            return {"name": name, "opened": opened, "cannot_win": why, "list_total": total}
        dunes = option("The Dunes", True, total=8600)
        fine = [[], [dunes], [dunes, option("Surf Shack", why="full on 25 December")], [dunes, option("Palace", why="20,000", total=20000)],
                "not a list", [dunes, "odd"]]
        for options in fine:  # nothing to choose, or the list rules it out: no step more
            self.assertEqual(member.skipped({"choosing": True, "options": options, "best_total": 11600}, titles), "", options)
        # the price of one model, with others beside it in the list: no page is opened for those
        self.assertEqual(member.skipped({"choosing": False, "options": [option("M185", total=780), option("M186", total=899)], "best_total": 780}, titles), "")
        self.assertIn("Lagoon Stay", member.skipped({"choosing": True, "options": [dunes, option("Lagoon Stay")]}, titles))
        # ruled out, but cheaper by its own numbers; and one it says it opened, with no such page read
        self.assertIn("Lagoon Stay", member.skipped({"choosing": True, "options": [dunes, option("Lagoon Stay", why="dearer", total=9800)], "best_total": 11600}, titles))
        self.assertEqual(member.skipped({"choosing": True, "options": [dunes, option("Lagoon Stay")]}, titles), "")  # twice at most: never round in circles
        self.assertIn("Lagoon Stay", crew.members[1].skipped({"choosing": True, "options": [dunes, option("Lagoon Stay", True)], "best_total": "x"}, titles))

    def test_the_report_is_held_before_it_counts(self):
        skipped = [{"name": "One", "opened": False, "cannot_win": "", "list_total": 5}, {"name": "Two", "opened": False, "cannot_win": "", "list_total": 6}]
        orange = FakeLive([call("done", reply="too early", choosing=True, options=skipped, best_total=9), call("done", reply="A: 900", options=[], best_total=0)])
        self.crew([orange], [FakeLive([call("done", reply="B: 950")])])
        self.assertIn("never opened One; Two", str(orange.answers[0]))
        self.assertNotIn("too early", self.asked[0])

    def test_not_split_after_all_brings_urpals_bubble_back_down(self):
        with patch.object(agents.Crew, "open_windows", return_value=False):
            self.assertIsNone(self.crew([], []))
        self.assertEqual([f["agents"] for _, f in self.sent if "agents" in f], [2, 0])

    def test_urpals_own_cursor_goes_away_while_the_agents_show_theirs(self):
        # Real: with two agents at work, urPal's own orange cursor stayed where it last acted, beside the agents' orange and pink.
        with patch.object(agents.Crew, "open_windows", return_value=False):
            self.crew([], [])
        self.assertEqual([f["agents"] for _, f in self.sent if "agents" in f][0], 2)  # "buddy place top" (use-jarvis.ts)
        buddy = (Path(__file__).resolve().parents[1] / "Buddy.cs").read_text(encoding="utf-8")
        self.assertIn("if (highNext) shown = false;", buddy)  # hidden at once; the next "buddy point" shows it again

    def test_a_click_waits_while_the_other_agent_types(self):
        # Real: one agent typed while the other clicked its own text box; the text landed in the wrong window 6 of 12 times.
        # And every click in a browser brings its window to the front: with links, none of the 12 was typed.
        ui, pressed = agents.ui_tree, []
        with patch.object(ui, "_press", lambda x, y, double=False: pressed.append("spot") or "Go"), \
             patch.object(ui, "_press_named", lambda *a: pressed.append("name") or "Go"), patch.object(ui, "web_part", return_value=5), \
             patch.object(ui, "KEYBOARD", agents.HANDS):
            with agents.HANDS:  # the other agent is typing
                threads = [threading.Thread(target=ui.press_at, args=(1, 5)), threading.Thread(target=ui.press_named, args=(5, "Go", 1, 5))]
                for t in threads:
                    t.start()
                time.sleep(0.15)
                self.assertEqual(pressed, [])
            for t in threads:
                t.join(2)
            self.assertEqual(sorted(pressed), ["name", "spot"])
            with agents.HANDS:  # its own turn already: no waiting for itself
                self.assertEqual(ui.press_at(1, 5), "Go")

    def test_only_agents_wait_for_the_keyboard(self):
        seen = []
        orange = FakeLive([call("done", reply="A: 900")])
        with patch.object(agents.Crew, "side_by_side", lambda crew, members, stop: seen.append(agents.ui_tree.KEYBOARD) or [
                setattr(m, "reply", "ok") for m in members]):
            self.crew([orange], [FakeLive([])])
        self.assertEqual((seen, agents.ui_tree.KEYBOARD), ([agents.HANDS], None))

    def test_each_agent_reads_how_its_own_press_went(self):
        ui, gate, got = agents.ui_tree, threading.Barrier(2), {}

        def press(x, y, double=False):
            ui.LAST.miss, ui.LAST.press = f"miss {x}", f"press {x}"
            return "Go"

        def one(x):
            ui.press_at(x, 5)
            gate.wait(2)  # both have pressed before either looks
            got[x] = ui.LAST.miss, ui.LAST.press
        with patch.object(ui, "_press", press):
            threads = [threading.Thread(target=one, args=(x,)) for x in (1, 2)]
            [t.start() for t in threads]
            [t.join(3) for t in threads]
        self.assertEqual(got, {1: ("miss 1", "press 1"), 2: ("miss 2", "press 2")})

    def test_two_agents_never_wait_for_each_other(self):
        began = time.time()
        self.crew([FakeLive([call("wait_for_note", what="B"), call("done", reply="A: 900")])],
                  [FakeLive([call("wait_for_note", what="A"), call("done", reply="B: 950")])], notes=True)
        self.assertLess(time.time() - began, 5)
        self.assertTrue("A: 900" in self.asked[0] and "B: 950" in self.asked[0])

    def test_without_a_need_for_it_no_agent_hears_of_the_others_results(self):
        self.controls = [control("button", "Go", 100, 100)]
        pink = FakeLive([None] * 20 + [call("click", name="Go", x=100, y=100), call("done", reply="B: 950")])
        self.crew([FakeLive([call("done", reply="A: 900")])], [pink])
        self.assertNotIn("notes_from_others", pink.answers[0][0]["response"])
        self.assertEqual(self.made.members[0].tools, [])
        self.assertNotIn("share", self.made.members[0].rules())

    def test_what_comes_after_is_never_done_by_an_agent(self):
        orange = FakeLive([call("open_url", url="https://c.example/form"), call("done", reply="A: 900")])
        with patch.object(agents, "open_in_window") as opened:
            self.crew([orange], [FakeLive([call("done", reply="B: 950")])], after="type the best one in the form at https://c.example/form")
        self.assertFalse(opened.called)
        self.assertIn("the main agent does it", orange.answers[0][0]["response"]["error"])
        self.assertIn("comes next, so don't mention it", self.asked[0])

    def test_every_check_of_what_the_user_asked_for_uses_the_users_own_words(self):
        seen = []
        with patch.object(agent, "click_in_window", side_effect=lambda where, x, y, label, double, emit, prompt, **k: seen.append(prompt) or {"ok": True}):
            self.controls = [control("button", "Go", 100, 100)]
            self.crew([FakeLive([call("click", name="Go", x=100, y=100), call("done", reply="a")])], [FakeLive([call("done", reply="b")])])
        self.assertEqual(seen, ["compare a and b"])  # never the part Gemini wrote

    def test_an_agent_gemini_refuses_starts_again_when_the_other_one_is_done(self):
        refused = FakeLive([])
        refused.script = [{"_closed": "1011 You exceeded your current quota"}]
        self.crew([FakeLive([None, None, call("done", reply="A: 900")])], [refused, FakeLive([call("done", reply="B: 950")])])
        self.assertIn("B: 950", self.asked[0])
        self.assertNotIn("quota", self.asked[0])

    def stuck(self, orange, pink, pages):
        """The two at work, each not finding its part at first. pages: what the search step finds, or raises. (what it was told, what was opened by whom)."""
        told, opened = [], []

        def look(notes, looked):
            told.append((live_mode.mine().name, notes))
            if isinstance(pages, Exception):
                raise pages
            return list(pages)

        def do(member, task, name, args):
            if name != "open_url":
                return real(member, task, name, args)
            refused = member.astray(task, name, args)
            opened.append((member.name, args["url"], bool(refused)))
            return {"ok": False, "error": refused} if refused else {"ok": True}
        real = agents.Member.do
        with patch.object(agents, "where_to_look", side_effect=look), patch.object(agents.Member, "do", do):
            self.crew([orange], [pink])
        return told, opened

    def test_an_agent_that_is_stuck_gets_a_page_in_its_own_window(self):
        # Asked by the user: what if one of the two runs into this? Only the main agent had it.
        pink = FakeLive([call("done", reply="Not shown.", missing=True), call("done", reply="B: 950", missing=False)])
        told, opened = self.stuck(FakeLive([call("done", reply="A: 900", missing=False)]), pink, [("https://counter.example/tool", "Type b.")])
        self.assertEqual([name for name, _ in told], ["Pink"])
        self.assertIn("The agent's own part of that, the only thing to look for: look at b", told[0][1])
        self.assertIn(f"(it isn't there): {PARTS[1]['open']}", told[0][1])
        self.assertEqual(opened, [("Pink", "https://counter.example/tool", False)])  # in the window of the one that's stuck
        self.assertIn("Type b.", pink.answers[0][0]["response"]["check"])
        self.assertEqual(pink.answers[0][0]["name"], "done")
        self.assertIn("A: 900", self.asked[0])
        self.assertIn("B: 950", self.asked[0])

    def test_both_can_be_stuck_at_once(self):
        lives = [FakeLive([call("done", reply="No.", missing=True), call("done", reply=f"{n}: 7", missing=False)]) for n in "AB"]
        told, opened = self.stuck(*lives, [("https://counter.example/tool", "Type it.")])
        self.assertEqual(sorted(name for name, _ in told), ["Orange", "Pink"])
        self.assertEqual(sorted(opened), [(name, "https://counter.example/tool", False) for name in ("Orange", "Pink")])
        self.assertTrue("A: 7" in self.asked[0] and "B: 7" in self.asked[0])

    def test_an_agent_only_leaves_its_site_for_the_page_that_was_found(self):
        # A shop's price: nothing to find elsewhere, so it looks once more there and says so. Never off to another shop.
        for pages in ([], ConnectionError("no answer")):
            self.asked.clear()
            pink = FakeLive([call("done", reply="Not sold here.", missing=True), call("open_url", url="https://othershop.example/b"),
                             call("done", reply="B: not found", missing=True)])
            told, opened = self.stuck(FakeLive([call("done", reply="A: 900", missing=False)]), pink, pages)
            self.assertEqual(len(told), 1)
            self.assertEqual(pink.answers[0][0]["response"]["error"], live_mode.NOT_FOUND_THERE)
            self.assertEqual(opened, [("Pink", "https://othershop.example/b", True)])
            self.assertIn("B: not found", self.asked[0])
        pink = FakeLive([call("done", reply="No.", missing=True), call("open_url", url="https://othershop.example/b"),
                         call("open_url", url="https://counter.example/more"), call("done", reply="B: 950", missing=False)])
        _, opened = self.stuck(FakeLive([call("done", reply="A: 900", missing=False)]), pink, [("https://counter.example/tool", "")])
        self.assertEqual([refused for *_, refused in opened], [False, True, False])

    def test_ideas_and_lists_are_given_whole(self):
        self.assertIn("is given whole", agents.FINISHER)

    def test_the_keys_limit_is_said_once_and_kindly(self):
        def refused():
            live = FakeLive([])
            live.script = [{"_closed": "1011 You exceeded your current quota, please check your plan and billing details."}]
            return live
        reply = self.crew([refused(), refused()], [refused(), refused()])[0]
        self.assertEqual((reply, self.made.cooled, self.asked), (live_mode.COOL_DOWN, True, []))  # nothing more is asked of Gemini
        reports = self.crew([FakeLive([call("done", reply="A: 900")])], [refused(), refused()])[1]
        self.assertIn("A: 900", reports)
        self.assertNotIn("quota", reports)
        self.assertNotIn("billing", reports)

    def test_no_session_for_the_one_answer_gives_the_reports(self):
        with patch.object(agents, "ask", side_effect=ConnectionError("refused")):
            self.assertEqual(self.crew([FakeLive([call("done", reply="A: 900.")])], [FakeLive([call("done", reply="B: 950.")])])[0],
                         "Orange (look at a): A: 900.\nPink (look at b): B: 950.")  # whose price is whose

    def test_stop_ends_both(self):
        agent.TASK.stop = switch = threading.Event()
        threading.Timer(0.15, switch.set).start()
        try:
            with self.assertRaises(agent.Stopped):
                self.crew([FakeLive([])], [FakeLive([])])
        finally:
            agent.TASK.stop = None
        self.assertTrue(self.made.cursors.closed)

    def test_a_card_is_shown_alone_and_the_other_agent_works_on_meanwhile(self):
        crew = agents.Crew("p", quiet, PARTS)
        shown, most, worked = [], [], []

        def card(*a, **k):
            shown.append(1)
            most.append(len(shown))
            worked.append(free())
            time.sleep(0.05)
            shown.pop()
            return True

        def free():  # could another agent use the mouse and keyboard now?
            got = []
            other = threading.Thread(target=lambda: got.append(agents.HANDS.acquire(timeout=1)) or (got[0] and agents.HANDS.release()))
            other.start()
            other.join()
            return got[0]

        def work(member):
            agent.TASK.crew, agent.TASK.stop = member, None
            with agents.HANDS, agents.HANDS:  # in the middle of an action
                self.assertTrue(agent.ask_approval("click", "Post it", "", "", quiet))
        with patch.object(agent, "ask_on_card", side_effect=card):
            threads = [threading.Thread(target=work, args=(m,)) for m in crew.members]
            [t.start() for t in threads], [t.join(5) for t in threads]
        self.assertEqual((most, worked), ([1, 1], [True, True]))
        self.assertTrue(agents.HANDS.acquire(timeout=1))  # and nothing is left held
        agents.HANDS.release()


class Windows(unittest.TestCase):
    """Which windows become an agent's own, and how they go back."""

    def crew(self, opens=("a.example", "b.example"), front=None):
        with patch.object(agents, "areas", return_value=AREAS):
            return agents.Crew("p", quiet, [{"open": o, "task": f"part {n}"} for n, o in enumerate(opens)], front)

    def test_a_new_window_is_its_own_and_one_with_keys_in_it_never(self):
        crew, windows = self.crew(), [10]
        orange, pink = crew.members
        with patch.object(agents, "place") as placed, patch.object(agents, "where_it_was", return_value="was here"), \
             patch.object(live_mode, "usable", return_value=True), \
             patch.object(agents.desktop_apps, "all_windows", side_effect=lambda: list(windows)), patch.object(agents, "open_in_window") as opening:
            opening.side_effect = lambda url: windows.insert(0, 20) or True
            self.assertEqual(orange.open("https://a.example"), 20)
            self.assertFalse(pink.take(20))  # the other agent works in it
            self.assertTrue(pink.take(10, had=True))  # the user's own: goes back after
            opening.side_effect = lambda url: False
            self.assertIsNone(orange.open("https://b.example"))
            with patch.object(agents.desktop_apps.keys, "title", return_value="api_key.txt - Notepad"):
                self.assertFalse(orange.take(30))  # a window with keys in it: never
        self.assertEqual([c.args for c in placed.call_args_list], [(20, AREAS[0]), (10, AREAS[1])])
        self.assertEqual((orange.borrowed, pink.borrowed), ({}, {10: "was here"}))

    def test_after_the_work_the_windows_stay_open_side_by_side(self):
        # They were made full size, one over the other: the user took them for closed, and wants them left split.
        for split, full, back in ((True, [], []), (False, [(20, 3)], [10])):  # False: a window didn't open, one agent does it all
            crew = self.crew()
            was = agents.Placement()
            crew.members[0].windows, crew.members[0].pulled = [20], {20}
            crew.members[1].windows, crew.members[1].borrowed = [10, 30], {10: was, 30: None}
            with patch.object(live_mode, "usable", return_value=True), patch.object(agents.desktop_apps.keys, "answers", return_value=True), patch.object(agents.desktop_apps, "user32") as user32:
                crew.tidy(split)
            self.assertEqual([c.args for c in user32.ShowWindow.call_args_list], full)
            self.assertEqual([c.args[0] for c in user32.SetWindowPlacement.call_args_list], back)
            self.assertEqual([c.args[:2] for c in user32.SetWindowPos.call_args_list], [(20, -2)])  # no longer kept on top
            user32.DestroyWindow.assert_not_called()
            user32.PostMessageW.assert_not_called()

    def test_agents_never_close_their_pages(self):
        orange = self.crew().members[0]
        task = live_mode.Task("p", quiet)
        tab, popup = {"kind": "button", "name": "Close", "rect": (400, 24, 430, 66)}, {"kind": "button", "name": "Close", "rect": (900, 300, 930, 330)}
        task.hwnd, task.marks = 20, [{1: tab, 2: popup}]
        with patch.object(live_mode, "is_browser", return_value=True), patch.object(task, "browser_buttons", return_value=(35, 84, 217, 51)), \
             patch.object(task, "act", return_value={"ok": True}) as act:
            for name, args, fine in (("press_keys", {"keys": "ctrl+w"}, False), ("press_keys", {"keys": "Ctrl + Shift + W"}, False),
                                     ("keyboard", {"steps": [{"text": "a"}, {"keys": "ctrl+f4"}]}, False), ("click", {"mark": 1, "name": "Close"}, False),
                                     ("click_several", {"clicks": [{"mark": 2}, {"mark": 1}]}, False), ("click", {"mark": 2, "name": "Close"}, True),
                                     ("press_keys", {"keys": "ctrl+a"}, True), ("type_text", {"text": "ctrl+w"}, True)):
                self.assertEqual(orange.do(task, name, args)["ok"], fine, (name, args))
        self.assertEqual(act.call_count, 3)

    def test_a_part_about_the_window_in_front_takes_it(self):
        crew = self.crew(("this window", "b.example"), front=10)
        with patch.object(agents, "place"), patch.object(agents, "where_it_was", return_value="was"), patch.object(live_mode, "usable", return_value=True), \
             patch.object(agents.Member, "open", side_effect=[20, None]) as opened:
            self.assertTrue(crew.open_windows())
            self.assertEqual((crew.members[0].windows, opened.call_count), ([10], 1))
            self.assertFalse(self.crew(("this window", "b.example")).open_windows())  # nothing in front

    def test_sites_open_in_a_new_window_of_the_users_browser(self):
        for browser, flag in ((r"C:\Chrome\chrome.exe", "--new-window"), (r"C:\Firefox\firefox.exe", "-new-window")):
            with patch.object(agents.library, "browser_program", return_value=browser), patch.object(agents.subprocess, "Popen") as started:
                self.assertTrue(agents.open_in_window("https://amazon.in"))
                self.assertEqual(started.call_args.args[0], [browser, flag, "https://amazon.in"])
        with patch.object(agents.library, "browser_program", return_value=""), patch.object(agents.webbrowser, "open_new", return_value=True) as other:
            self.assertTrue(agents.open_in_window("https://amazon.in"))
            self.assertTrue(other.called)
        for what, want in (("dims.txt", ""), ("Paint", ""), ("this window", ""), ("http://127.0.0.1:5/x", "http://127.0.0.1:5/x"),
                           ("www.a.com/b", "https://www.a.com/b"), ("file:///C:/x", "")):
            self.assertEqual(agents.address(what), want, what)

    def test_an_agent_only_goes_to_its_own_windows(self):
        crew = self.crew()
        orange, task = crew.members[0], live_mode.Task.__new__(live_mode.Task)
        orange.windows = [20]
        with patch.object(live_mode, "usable", return_value=True), patch.object(agents.desktop_apps.keys, "title", return_value="Shop - Chrome"), \
             patch.object(agents.desktop_apps, "bring_to_front") as front:
            self.assertFalse(orange.do(task, "switch_window", {"name": "Claude"})["ok"])
            self.assertFalse(front.called)

    def test_a_window_side_by_side_counts_as_seen(self):
        crew = self.crew()
        crew.members[0].windows = [20]
        with patch.object(agent.desktop_apps, "user32") as user32:
            user32.GetForegroundWindow.return_value = 10
            self.assertEqual([agent.on_show(10), agent.on_show(20)], [True, False])
            agent.TASK.crew = crew.members[0]
            try:
                self.assertTrue(agent.on_show(20))
            finally:
                agent.TASK.crew = None

    def test_each_agent_times_its_own_steps(self):
        live_mode.STEP.clear()
        live_mode.STEP["typing"] = 1.0
        seen = []
        other = threading.Thread(target=lambda: seen.append("typing" in live_mode.STEP))
        other.start()
        other.join()
        self.assertEqual((seen, "typing" in live_mode.STEP), ([False], True))
        live_mode.STEP.clear()


if __name__ == "__main__":
    unittest.main()
