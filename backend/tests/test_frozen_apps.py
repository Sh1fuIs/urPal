"""An app that freezes takes nothing of urPal with it. Real (2027-01-01): Paint hung in the middle of a drawing. Windows makes whoever moves, shows or pictures a window wait for its app, without
a limit, so the task hung too, and "Stopping" stayed up for minutes."""
import http.client
import json
import subprocess
import sys
import threading
import time
import unittest
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps
import live_mode
import server
import window_set

# A window of its own beside the visible screen, never in front, whose program doesn't look at its messages.
FREEZES = """
import ctypes, time
from ctypes import wintypes as w
u = ctypes.WinDLL("user32"); u.CreateWindowExW.restype = w.HWND
u.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [ctypes.c_int] * 4 + [w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
print(u.CreateWindowExW(0x08000080, "Static", "frozen", 0x90000000, -3000, -3000, 200, 100, None, None, None, None), flush=True)
time.sleep(30)
"""


class AFrozenWindow(unittest.TestCase):
    def setUp(self):
        program = subprocess.Popen([sys.executable, "-c", FREEZES], stdout=subprocess.PIPE, text=True, creationflags=0x08000000)
        self.addCleanup(program.stdout.close)
        self.addCleanup(program.wait)
        self.addCleanup(program.kill)
        self.hwnd = int(program.stdout.readline())
        waits = patch.object(desktop_apps.keys.answers, "__defaults__", (300,))
        waits.start()
        self.addCleanup(waits.stop)

    def soon(self, work):
        """What work gives; it may hang, then the test fails instead."""
        box = []
        helper = threading.Thread(target=lambda: box.append(work()), daemon=True)
        helper.start()
        helper.join(3)
        self.assertFalse(helper.is_alive(), "it waits for the frozen app")
        return box[0] if box else None

    def test_it_isnt_waited_for(self):
        with patch.object(desktop_apps.keys, "tap") as tapped:
            self.assertFalse(self.soon(lambda: desktop_apps.keys.focus(self.hwnd)))
            self.assertFalse(self.soon(lambda: agent.bring_up(self.hwnd)))
        tapped.assert_not_called()
        self.assertIsNone(self.soon(lambda: window_set.shot(self.hwnd)))

        def moved():
            try:
                return window_set.put(self.hwnd, window_set.WHOLE)
            except OSError as error:
                return str(error)
        self.assertEqual(self.soon(moved), "its app isn't answering")

    def test_one_that_answers_costs_no_time(self):
        shell = desktop_apps.user32.GetShellWindow()
        if not shell:
            self.skipTest("no desktop here")
        began = time.perf_counter()
        self.assertTrue(all(desktop_apps.keys.answers(shell) for _ in range(100)))
        self.assertLess(time.perf_counter() - began, 1)


class StopAlwaysWorks(unittest.TestCase):
    def test_a_task_that_hangs_is_let_go(self):
        hangs, later = threading.Event(), []

        def stuck(prompt, emit, voice=False):
            emit("status", label="Drawing")
            hangs.wait(20)  # as in a call that Windows doesn't give back: Stop isn't looked at
            emit("status", label="Much later")
            agent.check_stop()
        quiet = type("Quiet", (server.Handler,), {"log_message": lambda *a: None})
        web = ThreadingHTTPServer(("127.0.0.1", 0), partial(quiet, directory="."))
        web.daemon_threads = True
        threading.Thread(target=web.serve_forever, daemon=True).start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        self.addCleanup(hangs.set)
        here = f"127.0.0.1:{web.server_port}"

        def post(path, body):
            line = http.client.HTTPConnection(here, timeout=8)
            self.addCleanup(line.close)
            line.request("POST", path, json.dumps(body), {"Content-Type": "application/json", "Origin": "http://" + here})
            return line.getresponse()
        with patch.object(live_mode, "run", stuck), patch.object(agent, "STOP_SURE", 0.3), patch.object(agent, "log_line", later.append), patch.object(agent, "remember") as kept:
            stream = post("/chat", {"prompt": "draw a house", "mode": "fast"})
            self.assertEqual(stream.status, 200)
            self.assertEqual(json.loads(stream.readline())["label"], "Drawing")
            self.assertEqual(json.loads(post("/stop", {}).read()), {"stopped": 1})
            rest = [json.loads(line) for line in stream.read().splitlines()]  # to its end: the page waits for that
            self.assertEqual([e["type"] for e in rest], ["reply", "done"])
            self.assertEqual((rest[0]["text"], rest[1]["label"]), (agent.STOPPED_REPLY, "Stopped"))
            self.assertFalse(agent.RUNNING)
            hangs.set()  # the app is back: the old task ends without another word
            time.sleep(.3)
            kept.assert_not_called()
        self.assertEqual([line for line in later if line.startswith("STOPPED")], ["STOPPED by the user, and let go: it hangs in something"])

    def test_the_page_doesnt_go_on_saying_stopping(self):
        page = (Path(__file__).resolve().parents[2] / "frontend/project/lib/jarvis/use-jarvis.ts").read_text(encoding="utf-8")
        over = page[page.index("postToLauncher('buddy idle')"):]
        self.assertIn("setStopping(false)", over[:over.index("[appendMessage, settleStatus, draw, wipe]")])

    def test_one_that_ends_by_itself_is_told_once(self):
        told = []

        def works(prompt, emit, voice=False):
            agent.stop()
            agent.check_stop()
        with patch.object(live_mode, "run", works), patch.object(agent, "STOP_SURE", 0.1), patch.object(agent, "log_line"), patch.object(agent, "remember"):
            agent.run("draw a house", lambda kind, **f: told.append(kind), fast=True)
            time.sleep(.3)
        self.assertEqual(told, ["reply", "done"])


if __name__ == "__main__":
    unittest.main()
