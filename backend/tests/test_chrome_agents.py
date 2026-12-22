"""The agents' Chrome windows through urPal's extension (chrome_agents.py): speed first. Without Chrome nothing waits and
the old way runs at once; with Chrome, a replaced wait never runs longer than the old one; when the task ends,
everything of the agents' goes from Chrome. Pure Python: runs anywhere, Windows or not."""
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chrome_agents  # noqa: E402
import chrome_bridge  # noqa: E402


class Clock:
    """A clock that moves only when something sleeps: waits are measured, not slept."""

    def __init__(self):
        self.now = 1000.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def reset():
    chrome_bridge._sick[0] = 0.0
    chrome_agents._windows.clear()
    chrome_agents._pages.clear()
    chrome_agents._cards.clear()
    chrome_agents._left.clear()
    chrome_bridge._last_poll[0] = 0.0
    chrome_bridge._held[0] = 0
    chrome_bridge._sick[0] = 0.0
    chrome_bridge._running[0] = ""
    chrome_bridge._reload_asked[0] = 0.0
    while not chrome_bridge._jobs.empty():
        chrome_bridge._jobs.get_nowait()


def connect(version="1.4.0"):
    """As if the extension polls right now, at this version."""
    chrome_bridge._last_poll[0] = time.time()
    chrome_bridge._held[0] = 1
    chrome_bridge._running[0] = version


class Colours(unittest.TestCase):

    def test_each_agent_gets_the_tab_group_colour_closest_to_its_own(self):
        self.assertEqual(chrome_agents.group_colour("#ff8c00"), "orange")
        self.assertEqual(chrome_agents.group_colour("#c040ff"), "purple")
        self.assertEqual(chrome_agents.group_colour("#2f80ff"), "blue")
        self.assertEqual(chrome_agents.group_colour("#888888"), "grey")      # no colour at all
        self.assertEqual(chrome_agents.group_colour("not a colour"), "grey")

    def test_orange_and_pink_agents_get_orange_and_pink_groups_in_every_look(self):
        import json
        sent = []
        connect()
        with patch.object(chrome_bridge, "quick", side_effect=lambda cmd, **a: sent.append(a) or {"ok": True, "window": 1}):
            for name, hex_colour in (("Orange", "#FF7A30"), ("Pink", "#FF5478"), ("Pink", "#FF5E62"), ("Pink", "#FF708C")):
                chrome_agents.open_window(name, hex_colour, "https://a.test", (0, 0, 800, 600))
        self.assertEqual([a["colour"] for a in sent], ["orange", "pink", "pink", "pink"], json.dumps(sent)[:200])


class WithoutChrome(unittest.TestCase):
    """The extension isn't there: every call answers None at once (the old way), and nothing waits."""

    def setUp(self):
        reset()

    def test_nothing_waits_and_everything_falls_back(self):
        began = time.perf_counter()
        self.assertFalse(chrome_agents.ready())
        self.assertIsNone(chrome_agents.open_window("Orange", "#ff8c00", "https://example.com", (0, 0, 800, 600)))
        self.assertIsNone(chrome_agents.press_at(5, 10, 10, "Add to cart"))
        self.assertIsNone(chrome_agents.focus_at(5, 10, 10))
        self.assertIsNone(chrome_agents.type_in(5, "hello"))
        self.assertIsNone(chrome_agents.go(5, "https://example.com"))
        self.assertIsNone(chrome_agents.new_tab(5, "https://example.com"))
        self.assertIsNone(chrome_agents.find(5, "warranty"))
        self.assertIsNone(chrome_agents.key(5, "alt+left"))
        self.assertIsNone(chrome_agents.loading(5))
        self.assertFalse(chrome_agents.card(5, "id", 1, 1, "Click", "Buy", "Click", "Orange", "#ff8c00"))
        self.assertEqual(chrome_agents.finish(), set())
        self.assertLess(time.perf_counter() - began, 0.05)

    def test_a_window_chrome_didnt_open_keeps_the_old_fixed_wait(self):
        clock = Clock()
        waited = chrome_agents.wait_drawn(5, 0, 0.7, clock=clock.time, sleep=clock.sleep)
        self.assertAlmostEqual(waited, 0.7)

    def test_an_extension_older_than_the_agents_need_is_not_used(self):
        connect("1.3.1")
        self.assertTrue(chrome_bridge.ready())
        self.assertFalse(chrome_agents.ready())  # urPal goes on the old way, with no added wait
        self.assertTrue(chrome_agents.too_old())
        chrome_bridge._reload_asked[0] = time.time()  # urPal just asked Chrome to load the newer copy: no note yet
        self.assertFalse(chrome_agents.too_old())
        connect("1.5.0")
        self.assertTrue(chrome_agents.ready())  # a newer extension works too
        self.assertFalse(chrome_agents.too_old())


class PageLoads(unittest.TestCase):

    def setUp(self):
        reset()
        connect()
        chrome_agents.own(7, 11, "Orange", "#ff8c00")

    def test_the_wait_ends_the_moment_chrome_says_the_page_loaded(self):
        clock = Clock()
        since = clock.now
        chrome_agents._page({"window": 11, "status": "loading", "url": "https://a.test"})
        chrome_agents._pages[11][-1] = (clock.now + 0.01, "loading", "https://a.test")

        def sleep(seconds):
            clock.sleep(seconds)
            if clock.now - since >= 0.12 and chrome_agents._pages[11][-1][1] == "loading":
                chrome_agents._pages[11].append((clock.now, "complete", "https://a.test"))
        waited = chrome_agents.wait_drawn(7, since, 0.7, clock=clock.time, sleep=sleep)
        self.assertLess(waited, 0.2)
        self.assertGreaterEqual(waited, 0.12)

    def test_never_longer_than_the_old_wait_when_chrome_says_nothing(self):
        clock = Clock()
        waited = chrome_agents.wait_drawn(7, clock.now, 0.7, clock=clock.time, sleep=clock.sleep)
        self.assertLessEqual(waited, 0.7 + 0.021)

    def test_loading_is_known_without_asking_windows(self):
        self.assertIsNone(chrome_agents.loading(7))  # Chrome said nothing yet: Windows is asked, as before
        chrome_agents._page({"window": 11, "status": "loading"})
        self.assertTrue(chrome_agents.loading(7))
        chrome_agents._page({"window": 11, "status": "complete"})
        self.assertFalse(chrome_agents.loading(7))

    def test_events_from_before_the_window_was_urpals_are_kept(self):
        chrome_agents._page({"window": 12, "status": "loading"})  # it loads while it opens
        chrome_agents.own(8, 12, "Pink", "#ff5478")
        self.assertTrue(chrome_agents.loading(8))

    def test_stray_windows_are_kept_only_a_few(self):
        for window in range(100, 140):
            chrome_agents._page({"window": window, "status": "loading"})
        self.assertLessEqual(len(chrome_agents._pages), 16)


class OnThePath(unittest.TestCase):
    """A command on an agent's path when Chrome is slow: one short wait at most, then the old way with no wait."""

    def setUp(self):
        reset()
        connect()

    def test_a_slow_chrome_is_waited_for_once_then_left_alone(self):
        with patch.object(chrome_bridge, "QUICK", 0.05):
            began = time.perf_counter()
            self.assertIsNone(chrome_bridge.quick("press_at", timeout=0.05))
            self.assertLess(time.perf_counter() - began, 0.5)
            began = time.perf_counter()
            self.assertIsNone(chrome_bridge.quick("press_at", timeout=0.05))  # marked slow: no second wait
            self.assertLess(time.perf_counter() - began, 0.01)
            self.assertFalse(chrome_agents.ready())

    def test_an_answer_comes_back_and_a_send_never_blocks(self):
        def chrome():
            job = chrome_bridge._jobs.get(timeout=2)
            with chrome_bridge._done:
                chrome_bridge._results[job["id"]] = {"ok": True, "count": 3}
                chrome_bridge._done.notify_all()
        threading.Thread(target=chrome, daemon=True).start()
        chrome_agents.own(7, 11, "Orange", "#ff8c00")
        self.assertEqual(chrome_agents.find(7, "warranty"), 3)
        began = time.perf_counter()
        for _ in range(50):
            chrome_agents.status(7, "working", "Reading the page")
        self.assertLess(time.perf_counter() - began, 0.05)

    def test_only_chromes_own_shortcuts_go_through_the_extension(self):
        for keys in ("alt+left", "Alt + Right", "ctrl+r", "f5", "ctrl+tab", "ctrl+shift+tab"):
            self.assertIn(" ".join(keys.casefold().replace(" ", "").split()), chrome_agents.KEYS)
        for keys in ("ctrl+c", "enter", "ctrl+a", "tab"):
            self.assertIsNone(chrome_agents.key(7, keys))


class TheEnd(unittest.TestCase):

    def setUp(self):
        reset()
        connect()

    def test_everything_goes_and_the_windows_close(self):
        chrome_agents.own(7, 11, "Orange", "#ff8c00")
        chrome_agents.own(8, 12, "Pink", "#ff5478")
        chrome_agents._cards["card"] = 7
        self.assertEqual(chrome_agents.finish(close=True), {7, 8})
        job = chrome_bridge._jobs.get_nowait()
        self.assertEqual(job["cmd"], "agent_done")
        self.assertEqual(sorted(job["args"]["windows"]), [11, 12])
        self.assertTrue(job["args"]["close"])
        self.assertFalse(chrome_agents.owns(7))
        self.assertEqual(chrome_agents._cards, {})

    def test_windows_the_next_step_works_in_stay_open_but_lose_the_marks(self):
        chrome_agents.own(7, 11, "Orange", "#ff8c00")
        self.assertEqual(chrome_agents.finish(close=False), set())
        self.assertFalse(chrome_bridge._jobs.get_nowait()["args"]["close"])

    def test_an_answered_card_goes_at_once(self):
        chrome_agents.own(7, 11, "Orange", "#ff8c00")
        chrome_agents._cards["abc"] = 7
        chrome_agents.card_gone("abc")
        job = chrome_bridge._jobs.get_nowait()
        self.assertEqual((job["cmd"], job["args"]), ("card_close", {"window": 11, "id": "abc"}))


if __name__ == "__main__":
    unittest.main()


class FinishOnlyItsOwnWindows(unittest.TestCase):
    def setUp(self):
        reset()

    tearDown = setUp

    def test_the_agents_finish_leaves_the_one_agents_window(self):
        connect()
        chrome_agents.own(1, 101, "urPal", "#FF7A30")
        chrome_agents.own(2, 102, "Orange", "#FF7A30")
        with patch.object(chrome_bridge, "send") as send:
            gone = chrome_agents.finish(close=True, only={2})
        self.assertEqual(gone, {2})
        self.assertEqual(send.call_args.kwargs["windows"], [102])
        self.assertTrue(chrome_agents.owns(1))
        self.assertFalse(chrome_agents.owns(2))
        chrome_agents.finish(close=False)

    def test_why_not_says_why_chrome_is_skipped(self):
        connect("1.3.1")
        self.assertIn("1.3.1", chrome_agents.why_not())
        connect()
        self.assertEqual(chrome_agents.why_not(), "")


class ADroppedPollLosesNoJob(unittest.TestCase):
    """Chrome can put the extension's worker to sleep in the middle of a poll. That poll no longer counts as Chrome
    being ready, and a job it took goes to the next poll instead of being lost (which made urPal skip Chrome for 45 s)."""

    def setUp(self):
        import socket
        reset()
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        self.port = probe.getsockname()[1]
        probe.close()
        self.patches = [patch.object(chrome_bridge, "PORT", self.port), patch.object(chrome_bridge, "POLL_WAIT", 3)]
        for p in self.patches:
            p.start()
        chrome_bridge._server.clear()
        self.assertTrue(chrome_bridge.start())

    def tearDown(self):
        server = chrome_bridge._server.pop()
        server.shutdown()
        server.server_close()
        for p in self.patches:
            p.stop()
        reset()

    def poll(self, drop=False):
        import http.client
        import socket
        headers = {"Host": f"127.0.0.1:{self.port}", "X-urPal-Bridge": "1", "X-urPal-Version": chrome_bridge.folder_version()}
        if drop:
            s = socket.create_connection(("127.0.0.1", self.port))
            s.sendall(b"GET /bridge/poll HTTP/1.1\r\n" + b"".join(f"{k}: {v}\r\n".encode() for k, v in headers.items()) + b"\r\n")
            time.sleep(0.1)
            s.close()
            return None
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", "/bridge/poll", headers=headers)
        r = c.getresponse()
        return json.loads(r.read() or b"null")

    def test_a_dropped_poll_isnt_ready_and_its_job_goes_to_the_next(self):
        self.poll(drop=True)
        time.sleep(1.2)
        self.assertEqual(chrome_bridge._held[0], 0)
        self.assertFalse(chrome_bridge.ready())
        self.poll(drop=True)  # this one is still open when the job comes, but gone before it's answered
        chrome_bridge._jobs.put({"id": "j1", "cmd": "hello", "args": {}, "until": time.time() + 5})
        time.sleep(0.8)
        job = self.poll()
        self.assertEqual(job["id"], "j1")
