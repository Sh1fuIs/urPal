"""Waits that did nothing, and steps done twice: found by following whole tasks through the code (December 24). Each test
here fails on the code before its fix."""
import ast
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
import agent  # noqa: E402
import live_mode  # noqa: E402
import ui_tree  # noqa: E402
from test_fast_mode import FakeLive, FastSetup, call, quiet  # noqa: E402


class NamesGivenTwice(unittest.TestCase):
    """RESULTS_WAIT stood twice in live_mode.py: 1.4 s before Enter in an app's search box, and 4000 lines further down 4.0 s
    for a search page's results. Python keeps the last one, so every search in WhatsApp, Slack or Spotify waited 4 s."""
    KNOWN = {("agent.py", "READ_LIMIT")}  # its read_files shows 160 characters of a file, not 60,000

    def test_no_setting_has_the_name_of_another_one(self):
        twice = set()
        for file in BACKEND.glob("*.py"):
            seen = set()
            for node in ast.parse(file.read_text(encoding="utf-8")).body:
                if isinstance(node, ast.Assign):
                    names = {n.id for t in node.targets for n in (t.elts if isinstance(t, ast.Tuple) else [t]) if isinstance(n, ast.Name)}
                elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    names = {node.name}
                else:
                    continue
                twice |= {(file.name, name) for name in names & seen}
                seen |= names
        self.assertEqual(twice - self.KNOWN, set())

    def test_nothing_a_task_remembers_has_the_name_of_something_else(self):
        """"app_told" was the site it had been told about, and 550 lines further down whose "not found" was looked at: each forgot what the other had put there."""
        twice = set()
        for file in BACKEND.glob("*.py"):
            for made in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                if isinstance(made, ast.ClassDef):
                    seen = set()
                    for node in made.body:
                        if isinstance(node, ast.Assign):
                            names = {n.id for t in node.targets for n in (t.elts if isinstance(t, ast.Tuple) else [t]) if isinstance(n, ast.Name)}
                        elif isinstance(node, ast.FunctionDef) and not any(isinstance(d, ast.Attribute) for d in node.decorator_list):  # not a property's own setter
                            names = {node.name}
                        else:
                            continue
                        twice |= {(file.name, made.name, name) for name in names & seen}
                        seen |= names
        self.assertEqual(twice, set())


class EnterInAnAppsSearch(FastSetup):
    def before_enter(self, title, program, name):
        """Seconds waited between typing in this box and Enter."""
        waits, task = [], live_mode.Task("find Maya", quiet)
        with patch.object(live_mode, "program_of", return_value=program), patch.object(live_mode.desktop_apps, "describe", return_value={"title": title, "app": program}), \
             patch.object(live_mode.desktop_apps, "control_text", return_value=None), patch.object(agent, "type_in_window", return_value={"ok": True}), \
             patch.object(live_mode.ui_tree, "focused_box", return_value={"kind": "textbox", "name": name}), \
             patch.object(live_mode.Task, "keys", return_value={"ok": True}), patch.object(live_mode.Task, "more_settings", return_value=[]), \
             patch.object(live_mode.Task, "still_empty", return_value=[]), patch.object(live_mode.time, "sleep", side_effect=waits.append):
            task.hwnd = 7
            self.assertTrue(task.act("type_text", {"text": "Maya", "enter": True})["ok"])
        return sum(waits)

    def test_the_results_get_a_moment_and_no_more(self):
        self.assertLess(self.before_enter("WhatsApp", "whatsapp.root.exe", "Search or start a new chat"), 1.5)
        self.assertGreater(self.before_enter("Slack", "slack.exe", "Search"), 1.0)  # the first chat in the old list is another person
        self.assertEqual(self.before_enter("YouTube - Google Chrome", "chrome.exe", "Search"), 0)


class TheStartOfATask(FastSetup):
    """Gemini gets 0.3 s with the picture before it hears the task. The list of things to click was only made after that."""

    def first_message(self, list_takes):
        """Seconds between the first picture and the task."""
        at, live = {}, FakeLive([call("done", reply="Done.")])
        frame, text = live.frame, live.text
        live.frame = lambda png: at.setdefault("picture", time.time()) and frame(png)
        live.text = lambda words: at.setdefault("task", time.time()) and text(words)

        def listing(task):
            time.sleep(list_takes if "task" not in at else 0)
            return "(nothing)"
        with patch.object(live_mode, "LOOK_FIRST", 0.3), patch.object(live_mode, "Live", return_value=live), \
             patch.object(live_mode.Task, "listing", listing):
            live_mode.run("what is this?", quiet)
        return at["task"] - at["picture"]

    def test_the_list_is_made_during_that_moment_not_after_it(self):
        for takes, least, most in ((0.2, 0.29, 0.4), (0.0, 0.29, 0.4), (0.45, 0.44, 0.6)):
            with self.subTest(takes):
                took = self.first_message(takes)
                self.assertGreaterEqual(took, least)  # never less than before for the picture
                self.assertLess(took, most)


class APageWithLittleOnIt(unittest.TestCase):
    """A sign-in page or a video has fewer than 15 things on it, like an app that hasn't listed its window yet."""

    def looks(self, *lists):
        lists, waits = list(lists), []
        with patch.object(ui_tree, "_once", side_effect=lambda hwnd, wait: list(lists.pop(0) if len(lists) > 1 else lists[0])), \
             patch.object(ui_tree.time, "sleep", side_effect=waits.append), patch.object(ui_tree, "WOKEN", set()):
            return [(len(ui_tree.controls(5)), round(sum(waits), 1)) for _ in range(4)]

    def things(self, many):
        return [{"kind": "document" if not n else "button", "name": f"b{n}", "rect": (0, n * 20, 50, n * 20 + 10)} for n in range(many)]

    def test_it_is_waited_for_once(self):
        few = self.things(6)
        self.assertEqual(self.looks(few), [(6, 2.4)] * 4)  # the first look only: it was 2.4 s more on each one, 9.6 s in all

    def test_an_app_that_is_waking_up_still_gets_its_time(self):
        few, all_of_it = self.things(3), self.things(40)
        self.assertEqual(self.looks(few, few, few, all_of_it), [(40, 1.2)] * 4)


class MessagesToGemini(unittest.TestCase):
    def test_the_end_of_a_message_never_waits_for_the_answer_to_its_start(self):
        import socket
        raw = MagicMock()
        with patch.object(live_mode.socket, "create_connection", return_value=raw), patch.object(live_mode.drawing, "stop"), \
             patch.object(live_mode.ssl, "create_default_context", side_effect=OSError("far enough")), self.assertRaises(OSError):
            live_mode.Socket("key")
        raw.setsockopt.assert_any_call(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def connected(self, server, limit):
        """A live_mode.Socket to a server on this PC, without encryption, that says hello as Gemini does."""
        import socket
        real = socket.create_connection
        with patch.object(live_mode, "SEND_WAIT", limit), patch.object(live_mode.drawing, "stop"), \
             patch.object(live_mode.socket, "create_connection", side_effect=lambda *a, **k: real(server.getsockname(), timeout=5)), \
             patch.object(live_mode.ssl, "create_default_context", return_value=MagicMock(wrap_socket=lambda raw, server_hostname: raw)):
            return live_mode.Socket("key")

    def test_a_dead_connection_ends_and_a_quiet_one_does_not(self):
        # The network was gone and nobody said so: sending a picture held the whole task.
        import socket
        import struct
        import threading
        import time
        there = []

        def gemini():
            one, _ = server.accept()
            one.recv(4096)
            one.sendall(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")
            there.append(one)  # it never reads again
        with socket.create_server(("127.0.0.1", 0)) as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8192)
            threading.Thread(target=gemini, daemon=True).start()
            line = self.connected(server, 0.5)
            threading.Thread(target=lambda: time.sleep(1) or there[0].sendall(bytes([0x81, 2]) + b"{}"), daemon=True).start()
            self.assertEqual(line.recv(), b"{}")  # Gemini may take longer than that to answer
            began = time.time()
            with self.assertRaises(OSError):
                for _ in range(40):
                    line.send({"picture": "x" * 400_000})
            self.assertLess(time.time() - began, 5)
            line.s.close()
            there[0].close()


if __name__ == "__main__":
    unittest.main()
