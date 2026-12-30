"""A session with Gemini that's connected before somebody waits for it: for the request being typed, the last look, the one answer of two agents, a search's second question."""
import http.client
import json
import queue
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import _isolate  # noqa: F401
import agent
import agents
import last_look
import live_mode
import server

quiet = lambda *a, **k: None  # noqa: E731
FRONT = Path(__file__).resolve().parents[2] / "frontend" / "project"


class Line:
    """live_mode.Socket without a network: takes `slow` seconds to connect, says that the session is set up, and then only what it's given."""
    made, slow, refuses, dead = [], 0.0, "", False

    def __init__(self, key, aside=False):
        if not aside:
            live_mode.drawing.stop()
            live_mode.Ready.drop()
        time.sleep(self.slow)
        self.aside, self.sent, self.came, self.over, self.closed = aside, [], queue.Queue(), False, ""
        Line.made.append(self)

    def send(self, message):
        self.sent.append(message)
        if "setup" in message:
            self.came.put({"_closed": self.refuses} if self.refuses else {"setupComplete": {}})
        elif "realtimeInput" in message and "text" in message["realtimeInput"]:
            name = self.sent[0]["setup"]["tools"][0]["functionDeclarations"][0]["name"]
            self.came.put({"toolCall": {"functionCalls": [{"name": name, "args": {"heard": message["realtimeInput"]["text"]}}]}})

    def recv(self):
        message = self.came.get()
        return None if message is None else json.dumps(message)

    def there(self):
        return not self.dead

    def close(self):
        self.over = True
        self.came.put(None)


class Case(unittest.TestCase):
    def setUp(self):
        Line.made, Line.slow, Line.refuses, Line.dead = [], 0.0, "", False
        for each in (patch.object(live_mode, "Socket", Line), patch.object(agent, "read_key", return_value="k"), patch.object(agent, "warm_start_apps"),
                     patch.object(live_mode, "AHEAD", True), patch.dict(live_mode.COOLING, {"since": 0.0}), patch.dict(live_mode.KEY_FULL, clear=True), patch.object(agent, "log_line", side_effect=lambda line: self.log.append(line))):
            each.start()
            self.addCleanup(each.stop)
        self.log = []
        live_mode.Ready.drop()
        self.addCleanup(live_mode.Ready.drop)

    def until(self, true, most=2.0):
        end = time.time() + most
        while not true() and time.time() < end:
            time.sleep(0.005)
        self.assertTrue(true())


class OneThatIsReady(Case):
    A, B = {"model": "a"}, {"model": "b"}

    def test_it_is_taken_by_who_asks_for_the_same_and_only_once(self):
        live_mode.Ready.prepare(self.A)
        self.until(lambda: live_mode.Ready.now.connected.is_set())
        live, first = live_mode.Ready.take(dict(self.A))
        self.assertIn("setupComplete", first)
        self.assertEqual(live.ws.sent, [{"setup": self.A}])  # nothing else was said yet
        self.assertIsNone(live_mode.Ready.take(self.A))
        time.sleep(0.05)
        self.assertFalse(live.ws.over)  # its keeper lets go of it

    def test_one_that_still_connects_is_waited_for(self):
        Line.slow = 0.3
        began = time.time()
        live_mode.Ready.prepare(self.A)
        self.assertLess(time.time() - began, 0.1)  # who types waits for nothing
        time.sleep(0.15)
        began = time.time()
        self.assertIsNotNone(live_mode.Ready.take(self.A))
        self.assertLess(time.time() - began, 0.28)

    def test_one_that_hangs_is_not_waited_for_long(self):
        Line.slow = 1.0
        with patch.object(live_mode, "READY_WAIT", 0.1):
            live_mode.Ready.prepare(self.A)
            began = time.time()
            self.assertIsNone(live_mode.Ready.take(self.A))
            self.assertLess(time.time() - began, 0.4)
        self.until(lambda: Line.made and Line.made[0].over)  # and it's closed once it's there after all

    def test_another_question_another_session_and_a_dead_line_close_it(self):
        def ready():
            live_mode.Ready.prepare(self.A)
            one = live_mode.Ready.now
            self.until(one.connected.is_set)
            return one.live.ws
        ws = ready()
        self.assertIsNone(live_mode.Ready.take(self.B))
        self.assertTrue(ws.over)
        ws = ready()
        live_mode.Socket("k")  # any session that begins: a key allows only a few at once
        self.assertTrue(ws.over)
        self.assertIsNone(live_mode.Ready.now)
        ws, Line.dead = ready(), True
        self.assertIsNone(live_mode.Ready.take(self.A))
        self.assertTrue(ws.over)

    def test_the_same_again_keeps_it_and_one_that_closed_is_replaced(self):
        live_mode.Ready.prepare(self.A)
        one = live_mode.Ready.now
        self.until(one.connected.is_set)
        live_mode.Ready.prepare(dict(self.A))
        self.assertIs(live_mode.Ready.now, one)
        one.live.ws.came.put(None)  # Gemini closed it
        self.until(lambda: not one.good())
        live_mode.Ready.prepare(self.A)
        self.assertIsNot(live_mode.Ready.now, one)
        self.until(lambda: len(Line.made) == 2)  # its own thread makes it

    def test_nobody_needed_it(self):
        with patch.object(live_mode, "READY_FOR", 0.05):
            live_mode.Ready.prepare(self.A)
            self.until(lambda: Line.made and Line.made[0].over)
        self.assertIsNone(live_mode.Ready.now)

    def test_a_refused_one_costs_nothing(self):
        Line.refuses = "You exceeded your current quota"
        live_mode.Ready.prepare(self.A)
        self.until(live_mode.Ready.now.connected.is_set)
        self.assertIsNone(live_mode.Ready.take(self.A))
        self.assertTrue(any("not connected ahead" in line for line in self.log))
        with patch.dict(live_mode.COOLING, {"since": time.time()}):  # the limit is known: not one try more
            live_mode.Ready.prepare(self.A)
        self.assertIsNone(live_mode.Ready.now)

    def test_whether_it_answers(self):
        ws, sent = live_mode.Socket.__new__(REAL_SOCKET), []
        ws.came = ws.asked = time.time()
        ws.lock, ws.s = threading.Lock(), types.SimpleNamespace(sendall=sent.append)
        self.assertTrue(ws.there())  # it said something a moment ago
        self.assertEqual(sent, [])
        ws.came -= 60
        with patch.object(live_mode, "READY_PONG", 0.05):
            self.assertFalse(ws.there())
        self.assertEqual(sent[0][:1], b"\x89")  # a ping
        ws.s.sendall = lambda _: setattr(ws, "came", time.time() + 0.01)
        self.assertTrue(ws.there())


REAL_SOCKET = live_mode.Socket


class ForTheRequestBeingTyped(Case):
    def test_it_is_the_session_the_task_would_open(self):
        with patch.object(live_mode, "agents_offer", return_value="auto"), patch.object(live_mode, "recent_context", return_value="\nRecent: x"):
            live_mode.get_ready()
            self.until(live_mode.Ready.now.connected.is_set)
            opened = live_mode.Live("k", voice=False, context=live_mode.recent_context(), split="auto").ws
        def model(line):
            return line.sent[0]["setup"]["model"] if line.sent else None
        now = opened
        ahead = next(line for line in Line.made if line is not now and model(line) == model(now))  # the session that thinks is connected ahead too, and either may be first
        self.assertEqual(ahead.sent, now.sent)
        self.assertTrue(ahead.aside)  # the drawing for the last answer goes on while somebody types
        self.assertFalse(now.aside)

    def test_not_while_a_task_runs_nor_without_a_key(self):
        switch = threading.Event()
        with patch.object(agent, "RUNNING", {switch}):
            live_mode.get_ready()
        with patch.object(agent, "read_key", return_value=""):
            live_mode.get_ready()
        self.assertIsNone(live_mode.Ready.now)

    def test_the_task_goes_on_with_it(self):
        with patch.object(live_mode, "agents_offer", return_value=""), patch.object(live_mode, "recent_context", return_value=""), \
                patch.object(live_mode, "front_window", return_value=0), patch.object(live_mode, "to_normal", side_effect=lambda *a, **k: "normal"), \
                patch.object(agent, "finish", side_effect=lambda prompt, reply, emit, **k: reply):
            live_mode.get_ready()
            self.until(live_mode.Ready.now.connected.is_set)
            ws = Line.made[0]
            ws.send = lambda message: (ws.sent.append(message), "realtimeInput" in message and "text" in message["realtimeInput"] and ws.came.put(
                {"toolCall": {"functionCalls": [{"id": "1", "name": "done", "args": {"reply": "Blue.", "from": "what I know"}}]}}))
            stop = threading.Timer(4, lambda: ws.came.put(None))
            stop.start()
            self.addCleanup(stop.cancel)
            live_mode.run("which colour does the clear sky have at noon", quiet)
        self.assertEqual(len(Line.made), 1)  # no second connection
        self.assertTrue(any("(while it was typed)" in line for line in self.log), self.log)
        self.assertTrue(ws.over)

    def test_the_page_asks_for_it_and_sends_nothing_that_was_typed(self):
        box = (FRONT / "components" / "jarvis" / "fast-mode.tsx").read_text(encoding="utf-8")
        self.assertIn("if (!working && event.target.value.trim()) getReady()", box)
        code = (FRONT / "lib" / "jarvis" / "backend.ts").read_text(encoding="utf-8")
        asks = code[code.index("export function getReady()"):].split("\n}")[0]
        self.assertIn("body: '{}'", asks)
        self.assertNotIn("prompt", asks)

    def test_the_way_there(self):
        httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        port = httpd.server_port
        with patch.object(live_mode, "get_ready") as ready, patch.object(server.Handler, "log_message", quiet):
            for origin, code in ((f"http://127.0.0.1:{port}", 204), ("http://evil.example", 403)):
                line = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                line.request("POST", "/ready", "{}", {"Content-Type": "application/json", "Origin": origin})
                self.assertEqual(line.getresponse().status, code)
                line.close()
        self.assertEqual(ready.call_count, 1)


class ForQuestionsInATask(Case):
    def test_a_question_uses_the_one_that_is_ready(self):
        live_mode.Ready.prepare(agents.question("rules", {"name": "verdict"}, "low"))
        self.until(live_mode.Ready.now.connected.is_set)
        got = agents.ask("rules", {"name": "verdict"}, "is it right?", "low", 2)
        self.assertEqual(got, {"heard": "is it right?"})
        self.assertEqual(len(Line.made), 1)
        self.until(lambda: Line.made[0].over)  # in the background: the answer doesn't wait for that
        self.assertEqual(agents.ask("rules", {"name": "verdict"}, "and now?", "low", 2), {"heard": "and now?"})  # none ready: as always
        self.assertEqual([line.aside for line in Line.made], [True, False])

    def test_one_over_its_limit_a_minute_is_not_asked_again_at_once(self):
        """Real: "not connected ahead: You exceeded your current quota" fifty times, once a second, and the question it was for found no room either."""
        about = agents.question("rules", {"name": "verdict"}, "low")
        Line.refuses = "1011 You exceeded your current quota, please check your plan"
        live_mode.Ready.prepare(about)
        self.until(live_mode.Ready.now.connected.is_set)
        live_mode.Ready.drop()
        made = len(Line.made)
        live_mode.Ready.prepare(about)
        self.assertIsNone(live_mode.Ready.now)
        with self.assertRaises(ConnectionError):
            agents.ask("rules", {"name": "verdict"}, "is it right?", "low", 2)
        self.assertEqual(len(Line.made), made)
        Line.refuses = ""
        self.assertEqual(agents.ask("rules", {"name": "verdict"}, "another model?", "", 2), {"heard": "another model?"})  # counted apart
        live_mode.KEY_FULL.update({k: time.time() - 1 for k in live_mode.KEY_FULL})
        self.assertEqual(agents.ask("rules", {"name": "verdict"}, "and now?", "low", 2), {"heard": "and now?"})

    def test_the_backup_key_takes_over(self):
        keys = []

        class Two(Line):
            def __init__(self, key, aside=False):
                super().__init__(key, aside)
                keys.append(key)
                if key == "first":
                    self.refuses = "1011 You exceeded your current quota"
        with patch.object(agent, "read_key", side_effect=lambda name: "second" if "backup" in name else "first"), patch.object(live_mode, "Socket", Two):
            self.assertEqual(agents.ask("rules", {"name": "verdict"}, "is it right?", "low", 2), {"heard": "is it right?"})
            self.assertEqual(agents.ask("rules", {"name": "verdict"}, "and now?", "low", 2), {"heard": "and now?"})
        self.assertEqual(keys, ["first", "second", "second"])  # the second question goes straight to it

    def test_what_a_question_took_is_written_down(self):
        live = types.SimpleNamespace(next=lambda wait: {"usageMetadata": {"totalTokenCount": 9000, "promptTokenCount": 7000, "thoughtsTokenCount": 900}}, ws=types.SimpleNamespace(close=lambda: self.log.append("closed")))
        agents.written_off(live, "a-model", None)
        self.assertIn("9000 tokens: 7000 to read, 900 to think | a-model", self.log[-2])
        self.assertEqual(self.log[-1], "closed")

    def test_the_last_look_is_prepared_when_it_is_near(self):
        task = live_mode.Task("make three files", quiet)
        for steps, changed, looked, wanted in ((last_look.FROM - 2, True, None, False), (last_look.FROM - 1, True, None, True), (last_look.FROM + 5, False, None, False),
                                               (last_look.FROM + 5, True, (1, True), True), (last_look.FROM + 5, True, (1, False), False),
                                               (last_look.FROM + 5, True, (last_look.MOST, True), False)):
            with self.subTest(steps=steps, changed=changed, looked=looked), patch.object(last_look, "ready") as ready:
                task.done = ["a step"] * steps
                task.changed_in = task.done if changed else None
                task.looked = (task.done, *looked) if looked else None
                task.look_ready()
                self.assertEqual(ready.called, wanted)
        last_look.ready()
        self.assertEqual(live_mode.Ready.now.setup, agents.question(last_look.RULES, last_look.VERDICT, last_look.THINKING))

    def test_the_answer_of_two_agents_is_prepared_when_the_first_one_is_done(self):
        crew = types.SimpleNamespace(prompt="p", emit=quiet, cursors=None, stopped=threading.Event(), board=types.SimpleNamespace(add=quiet), members=[])
        one, two = (agents.Member.__new__(agents.Member) for _ in range(2))
        crew.members = [one, two]
        for member, name in ((one, "Orange"), (two, "Pink")):
            member.__dict__.update(crew=crew, name=name, part={"task": "t"}, reply="", failed="", other="", took=0.0, noted=[], ahead=None, change=None, windows=[])
        with patch.object(live_mode, "run", return_value="It's 79,900."), patch.object(agents.Member, "arrive", quiet), patch.object(agents.Member, "say", quiet):
            one.work(crew.stopped)
            self.assertEqual(live_mode.Ready.now.setup, agents.question(agents.FINISHER, agents.FINISH, "low"))
            live_mode.Ready.drop()
            two.work(crew.stopped)  # the last one: the question comes at once
        self.assertIsNone(live_mode.Ready.now)

    def test_a_search_prepares_its_second_question(self):
        seen = []

        def results(search, count):
            seen.append(live_mode.Ready.now and live_mode.Ready.now.setup)
            return []
        with patch.object(agents, "ask", return_value={"search": "how to see it", "asked_about": "ANYTHING_ELSE"}), patch.object(agent, "web_results", side_effect=results):
            self.assertEqual(agents.where_to_look("notes"), [])
        self.assertEqual(seen, [agents.question(agents.FINDER, agents.GO_THERE, "low")])
        self.assertIsNone(live_mode.Ready.now)  # nothing found, so no second question


if __name__ == "__main__":
    unittest.main()
