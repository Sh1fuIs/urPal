"""urPal's Chrome extension bridge: only the extension can use it, jobs round-trip, late answers are dropped, and the
Chrome tools ask before a click or Enter that can't be undone."""
import json
import sys
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import chrome_bridge

PORT = 47698
EXT = {"X-urPal-Bridge": "1", "Origin": f"chrome-extension://{chrome_bridge.EXTENSION_ID}"}


def request(method, path, headers=None, body=None):
    connection = HTTPConnection("127.0.0.1", PORT, timeout=30)
    connection.request(method, path, body=json.dumps(body) if body is not None else None,
                       headers={"Host": f"127.0.0.1:{PORT}", **(headers or {})})
    response = connection.getresponse()
    data = response.read()
    connection.close()
    return response.status, (json.loads(data) if data else None)


class Bridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = patch.object(chrome_bridge, "PORT", PORT)
        cls.port.start()
        chrome_bridge._server.clear()
        assert chrome_bridge.start()

    @classmethod
    def tearDownClass(cls):
        chrome_bridge._server[0].shutdown()
        chrome_bridge._server.clear()
        cls.port.stop()
        chrome_bridge._last_poll[0] = 0.0  # other tests must not think Chrome is connected

    def test_web_pages_and_strangers_are_refused(self):
        self.assertEqual(request("GET", "/bridge/poll")[0], 403)  # no bridge header
        self.assertEqual(request("GET", "/bridge/poll", {"X-urPal-Bridge": "1", "Origin": "https://evil.example"})[0], 403)
        self.assertEqual(request("GET", "/bridge/poll", {**EXT, "Host": "evil.example:47698"})[0], 403)
        self.assertEqual(request("OPTIONS", "/bridge/poll", EXT)[0], 403)  # no CORS for pages

    def test_a_job_goes_to_the_extension_and_its_answer_comes_back(self):
        chrome_bridge._last_poll[0] = time.time()
        answer = {}
        worker = threading.Thread(target=lambda: answer.update(chrome_bridge.call("open", timeout=10, url="https://a.com")))
        worker.start()
        status, job = request("GET", "/bridge/poll", EXT)
        self.assertEqual((status, job["cmd"], job["args"]), (200, "open", {"url": "https://a.com"}))
        self.assertEqual(request("POST", "/bridge/result", {**EXT, "Content-Type": "application/json"},
                                 {"id": job["id"], "result": {"ok": True, "tab": 7}})[0], 204)
        worker.join(5)
        self.assertEqual(answer, {"ok": True, "tab": 7})
        self.assertTrue(chrome_bridge.connected())

    def test_the_extension_is_told_when_it_is_too_late(self):
        # It looks at this right before it types or presses (background.js, start): without it a page that was busy for
        # two seconds still typed, after urPal had pasted the same text.
        chrome_bridge._last_poll[0] = time.time()
        asker = threading.Thread(target=chrome_bridge.call, args=("type_in", 0.6), kwargs={"text": "Hi"})
        asker.start()
        status, job = request("GET", "/bridge/poll", EXT)
        asker.join()
        self.assertEqual((status, job["cmd"], job["args"]), (200, "type_in", {"text": "Hi"}))
        self.assertAlmostEqual(job["until"], time.time(), delta=0.4)  # the moment urPal gave up

    def test_an_expired_job_is_never_run(self):
        chrome_bridge._last_poll[0] = time.time()
        self.assertFalse(chrome_bridge.call("click", timeout=0.3, tab=1, ref="e1")["ok"])
        time.sleep(0.4)
        with patch.object(chrome_bridge, "POLL_WAIT", 1):
            self.assertEqual(request("GET", "/bridge/poll", EXT)[0], 204)  # the late click was dropped
        self.assertEqual(chrome_bridge._results, {})


class ChromeTools(unittest.TestCase):
    def setUp(self):
        agent.TASK.chrome_refs, agent.TASK.unseen, agent.TASK.declined = {}, [], set()
        self.calls = []

    def bridge(self, cmd, timeout=45, **args):
        self.calls.append((cmd, args))
        if cmd in ("open", "read", "click", "type"):
            return {"ok": True, "tab": 5, "title": "Analytics | LinkedIn", "url": "https://www.linkedin.com/x",
                    "text": "Impressions 340", "elements": [{"ref": "e1", "kind": "button", "label": "Post"},
                                                            {"ref": "e2", "kind": "tab", "label": "Analytics"},
                                                            {"ref": "e3", "kind": "textbox", "label": "Search"},
                                                            {"ref": "e4", "kind": "textbox", "label": "Add a comment"},
                                                            {"ref": "e5", "kind": "a", "href": "https://www.youtube.com/@AMP",
                                                             "label": "AMP 8.28M subscribers. We post new videos"}]}
        return {"ok": True}

    def use(self, name, approve=False, **args):
        with patch.object(chrome_bridge, "connected", return_value=True), \
             patch.object(chrome_bridge, "call", side_effect=self.bridge), \
             patch.object(agent, "broken_links", return_value=[]), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "ask_approval", return_value=approve) as asked:
            result = agent.chrome_tool(name, args, lambda *a, **k: None, "check my linkedin stats")
        return result, asked.called

    def test_open_reads_the_signed_in_page(self):
        agent.opened("LinkedIn", "https://www.linkedin.com/feed/")
        result, _ = self.use("chrome_open", url="https://www.linkedin.com/x", label="LinkedIn")
        self.assertEqual(result["text"], "Impressions 340")
        self.assertIn('e2 tab "Analytics"', result["elements"])
        self.assertEqual(agent.TASK.unseen, [])  # reading it in Chrome counts as seeing it

    def test_plain_clicks_go_through_and_risky_ones_ask(self):
        self.use("chrome_open", url="https://www.linkedin.com/x", label="LinkedIn")
        result, asked = self.use("chrome_click", tab=5, ref="e2", target="Analytics")
        self.assertTrue(result["ok"])
        self.assertFalse(asked)
        result, asked = self.use("chrome_click", tab=5, ref="e1", target="the blue button")  # the page calls it Post
        self.assertTrue(asked)
        self.assertFalse(result["ok"])
        self.assertNotIn(("click", {"tab": 5, "ref": "e1"}), self.calls)
        result, asked = self.use("chrome_click", tab=5, ref="e5", target="AMP channel")
        self.assertTrue(result["ok"])
        self.assertFalse(asked)  # a channel link that mentions "post" is still just a link

    def test_enter_in_a_search_box_is_fine_but_elsewhere_asks(self):
        self.use("chrome_open", url="https://www.linkedin.com/x", label="LinkedIn")
        _, asked = self.use("chrome_type", tab=5, ref="e3", text="urPal", enter=True)
        self.assertFalse(asked)
        result, asked = self.use("chrome_type", tab=5, ref="e4", text="Thanks!", enter=True)
        self.assertTrue(asked)
        self.assertFalse(result["ok"])

    def test_without_the_extension_it_falls_back(self):
        with patch.object(chrome_bridge, "connected", return_value=False):
            result = agent.chrome_tool("chrome_open", {"url": "https://a.com"}, lambda *a, **k: None, "x")
            self.assertIn("open_url", result["error"])
            self.assertIn("isn't connected", agent.chrome_status())
        with patch.object(chrome_bridge, "connected", return_value=True):
            self.assertIn("chrome_open", agent.chrome_status())


class Routing(unittest.TestCase):
    """Check-and-report requests read pages in urPal's own tabs; pages to look at or play open in front."""
    def test_who_opens_where(self):
        with patch.object(chrome_bridge, "connected", return_value=True):
            for prompt in ("check stats on all my sites", "how many views does my latest post have",
                           "open each website and see then make a word"):
                self.assertTrue(agent.reads_in_background(prompt), prompt)
            for prompt in ("open youtube", "play lofi on youtube", "open my channel so i can see it",
                           "show me my github"):
                self.assertFalse(agent.reads_in_background(prompt), prompt)
        with patch.object(chrome_bridge, "connected", return_value=False):
            self.assertFalse(agent.reads_in_background("check stats on all my sites"))

    def test_open_url_goes_to_the_background_for_a_report(self):
        page = {"ok": True, "tab": 3, "title": "urPal", "url": "https://github.com/a", "text": "2 stars", "elements": []}
        agent.TASK.unseen, agent.TASK.chrome_refs = [], {}
        with patch.object(chrome_bridge, "connected", return_value=True),              patch.object(chrome_bridge, "call", return_value=page) as bridge,              patch.object(agent, "broken_links", return_value=[]),              patch.object(agent.webbrowser, "open_new_tab") as browser,              patch.object(agent.answer_memory, "record_action"):
            result = agent.dispatch("open_url", {"url": "https://github.com/a", "label": "GitHub"},
                                    lambda *a, **k: None, "check my github stars")
        self.assertEqual(result["text"], "2 stars")
        self.assertIn("background", result["note"])
        bridge.assert_called_once()
        browser.assert_not_called()
        self.assertEqual(agent.TASK.unseen, [])


class ShowMe(unittest.TestCase):
    """"Show me ..." ends with urPal's page in front of the user, not hidden in its background tabs."""
    def setUp(self):
        agent.TASK.chrome_refs, agent.TASK.chrome_last, agent.TASK.chrome_shown = {}, None, False

    def page(self, prompt):
        agent.TASK.prompt = prompt
        return agent.chrome_page({"ok": True, "tab": 9, "title": "Post analytics", "url": "https://x.com/a", "text": "19 views"})

    def test_a_see_request_is_told_to_show_and_stop(self):
        self.assertIn("chrome_show", self.page("open x and show me the stats of my post")["note"])
        self.assertNotIn("chrome_show", self.page("tell me the stats of my post")["note"])

    def test_finishing_shows_the_last_page_once(self):
        self.page("open x and show me the stats of my post")
        with patch.object(chrome_bridge, "connected", return_value=True),              patch.object(chrome_bridge, "call", return_value={"ok": True}) as bridge,              patch.object(agent, "remember"):
            agent.finish("open x and show me the stats of my post", "Here are your stats.", lambda *a, **k: None)
            agent.finish("open x and show me the stats of my post", "Here are your stats.", lambda *a, **k: None)
        bridge.assert_called_once_with("show", timeout=10, tab=9)

    def test_a_report_request_leaves_the_page_in_the_background(self):
        self.page("tell me the stats of my post")
        with patch.object(chrome_bridge, "call") as bridge, patch.object(agent, "remember"):
            agent.finish("tell me the stats of my post", "19 views.", lambda *a, **k: None)
        bridge.assert_not_called()


class SelfUpdate(unittest.TestCase):
    def test_an_older_extension_is_asked_to_reload_once_a_minute(self):
        chrome_bridge._reload_asked[0] = 0
        with patch.object(chrome_bridge, "folder_version", return_value="1.1.0"):
            self.assertFalse(chrome_bridge.outdated("1.1.0"))
            self.assertFalse(chrome_bridge.outdated(""))  # a version that can't say what it is can't reload either
            self.assertTrue(chrome_bridge.outdated("1.0.0"))
            self.assertFalse(chrome_bridge.outdated("1.0.0"))  # not again straight away

    def test_a_reload_that_changes_nothing_is_not_asked_for_ever(self):
        # Chrome can have loaded another folder (classic urPal's, an older copy): each reload kills the worker in the middle
        # of the agents' steps, and it comes back as the same old copy.
        with patch.object(chrome_bridge, "folder_version", return_value="1.4.6"), patch.dict(chrome_bridge._reloads, clear=True):
            asked = []
            for _minute in range(5):
                chrome_bridge._reload_asked[0] = 0
                asked.append(chrome_bridge.outdated("1.3.0"))
            self.assertEqual(asked, [True, True, False, False, False])
            chrome_bridge._reload_asked[0] = 0
            self.assertTrue(chrome_bridge.outdated("1.4.5"))  # another older copy: it's asked

    def test_an_old_copy_from_another_folder_is_known_at_once(self):
        # Classic urPal's folder and Fast urPal's are two: Chrome kept the old one's copy, it counted as connected, and Connect Chrome never came up.
        import chrome_agents
        now, seen = [1000.0], lambda: (chrome_agents.too_old(), chrome_agents.updating())
        with patch.object(chrome_bridge, "folder_version", return_value="1.4.6"), patch.dict(chrome_bridge._reloads, clear=True), \
             patch.object(chrome_bridge, "_same", set()), patch.object(chrome_bridge, "_running", [""]), patch.object(chrome_bridge, "_last_poll", [0.0]), \
             patch.object(chrome_bridge, "_reload_asked", [0.0]), patch.object(chrome_bridge, "_polls", [0]), patch.object(chrome_bridge.time, "time", side_effect=lambda: now[0]):
            def poll(version, after):
                now[0] += after
                chrome_bridge.polled(version)
                return chrome_bridge.outdated(version)
            self.assertTrue(poll("1.3.1", 0))
            self.assertEqual(seen(), (False, True))
            self.assertFalse(poll("1.3.1", 0.02))  # the worker that got the job asks once more before it's gone
            self.assertEqual(seen(), (False, True))
            self.assertFalse(poll("1.3.1", 0.3))   # back, and still the old one
            self.assertEqual(seen(), (True, False))
            poll("1.4.6", 20)                      # the new one was added: it took the old one's place
            self.assertEqual(seen(), (False, False))
            self.assertTrue(poll("1.2.0", 100))    # another old copy, whose worker didn't ask again: the first poll a while later tells
            self.assertFalse(poll("1.2.0", 1.5))
            self.assertEqual(seen(), (True, False))

    def test_a_copy_that_a_reload_updates_is_never_called_old(self):
        import chrome_agents
        with patch.object(chrome_bridge, "folder_version", return_value="1.4.6"), patch.dict(chrome_bridge._reloads, clear=True), \
             patch.object(chrome_bridge, "_same", set()), patch.object(chrome_bridge, "_running", [""]), patch.object(chrome_bridge, "_last_poll", [0.0]), \
             patch.object(chrome_bridge, "_reload_asked", [0.0]), patch.object(chrome_bridge, "_polls", [0]):
            for version in ("1.3.1", "1.3.1", "1.4.6"):
                chrome_bridge.polled(version)
                chrome_bridge.outdated(version)
                self.assertFalse(chrome_agents.too_old())
            self.assertFalse(chrome_agents.updating())

    def test_the_page_is_told_which_it_is(self):
        import chrome_agents
        import library
        for old, updating in ((True, False), (False, True), (False, False)):
            with patch.object(chrome_agents, "too_old", return_value=old), patch.object(chrome_agents, "updating", return_value=updating):
                chrome = next(a for a in library.connections()["apps"] if a["id"] == "chrome")
                self.assertEqual((chrome["old"], chrome["updating"]), (old, updating))

    def test_a_newer_copy_is_left_alone(self):
        chrome_bridge._reload_asked[0] = 0
        with patch.object(chrome_bridge, "folder_version", return_value="1.4.6"), patch.dict(chrome_bridge._reloads, clear=True):
            self.assertFalse(chrome_bridge.outdated("1.4.7"))
            self.assertFalse(chrome_bridge.outdated("1.10.0"))
        self.assertTrue(chrome_bridge.folder_version())


if __name__ == "__main__":
    unittest.main()
