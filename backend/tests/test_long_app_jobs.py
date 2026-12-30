"""A job in an app that keeps getting somewhere (a post, a form, a settings change) isn't cut short by the limits
meant for going round in circles; repeats and wandering still stop; a missed paste shows Gemini the window and
typing can click the box first."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent


def call(tool, **args):
    return {"candidates": [{"content": {"parts": [{"functionCall": {"name": tool, "args": args}}]}}]}


def say(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]}


class LongJobs(unittest.TestCase):
    def run_steps(self, steps, prompt="post about urpal on reddit, it's open"):
        """Gemini makes these calls in turn, then says it's done. Returns the reply and every note it was sent."""
        steps, seen, events = list(steps), [], []

        def fake_gemini(body, emit, quiet=False, **k):
            seen.append(body)
            if "tools" not in body:  # the answer urPal writes when it stops a task
                return say("Stopped early.")
            return steps.pop(0) if steps else say("Posted it.")
        with patch.object(agent, "gemini", side_effect=fake_gemini), \
             patch.object(agent, "dispatch", return_value={"ok": True}), \
             patch.object(agent, "HISTORY", []), patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", return_value=""), patch.object(agent, "remember"):
            agent.run(prompt, lambda kind, **k: events.append((kind, k)))
        notes = [str(p["functionResponse"]["response"]) for body in seen for turn in body["contents"]
                 for p in turn.get("parts", []) if "functionResponse" in p]
        return [k["text"] for kind, k in events if kind == "reply"][-1], notes

    def test_a_long_job_that_keeps_working_finishes(self):
        clicks = [call("click_in_window", window="Reddit", x=100 + 30 * i, y=200, target=f"field {i}") for i in range(10)]
        typing = [call("type_in_window", window="Reddit", text=f"part {i}") for i in range(8)]
        reply, notes = self.run_steps([s for pair in zip(clicks, typing) for s in pair] + clicks[8:])
        self.assertEqual(reply, "Posted it.")
        self.assertFalse([n for n in notes if "search_limit" in n])

    def test_the_same_click_again_and_again_still_stops(self):
        same = [call("click_in_window", window="Reddit", x=500 + i % 3, y=300, target="Title") for i in range(30)]
        reply, _ = self.run_steps(same)
        self.assertEqual(reply, "Stopped early.")

    def test_wandering_has_a_ceiling(self):
        wander = [call("click_in_window", window="Reddit", x=(37 * i) % 1000, y=(53 * i) % 1000, target="x")
                  for i in range(agent.SCREEN_STOP + 10)]
        reply, _ = self.run_steps(wander)
        self.assertEqual(reply, "Stopped early.")

    def test_what_counts_as_progress(self):
        agent.TASK.acted = []
        self.assertTrue(agent.made_progress("type_in_window", {"window": "Notepad", "text": "hi"}, {"ok": True}))
        self.assertFalse(agent.made_progress("type_in_window", {"window": "Notepad", "text": "hi"}, {"ok": True}))
        self.assertFalse(agent.made_progress("type_in_window", {"window": "Notepad", "text": "yo"}, {"ok": False}))
        self.assertFalse(agent.made_progress("look_at_window", {"window": "Notepad"}, {"ok": True}))
        self.assertTrue(agent.made_progress("click_in_window", {"window": "A", "x": 100, "y": 100}, {"ok": True}))
        self.assertFalse(agent.made_progress("click_in_window", {"window": "A", "x": 110, "y": 95}, {"ok": True}))
        self.assertTrue(agent.made_progress("click_in_window", {"window": "B", "x": 110, "y": 95}, {"ok": True}))


class Typing(unittest.TestCase):
    def typed(self, result, at=None, replace=False):
        order = []
        with patch.object(agent, "target_window", return_value=(7, None)), \
             patch.object(agent.desktop_apps, "is_terminal", return_value=False), \
             patch.object(agent.desktop_keys, "title", return_value="Submit to Reddit - Google Chrome"), \
             patch.object(agent.desktop_keys, "program", return_value="chrome.exe"), \
             patch.object(agent.desktop_apps, "click_text_box", side_effect=lambda *a: order.append(("click",) + a) or {"ok": True}), \
             patch.object(agent.desktop_apps, "type_into", side_effect=lambda *a: order.append(("type",) + a[2:]) or dict(result)), \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: dict(r, _png=b"png")), \
             patch.object(agent.answer_memory, "record_action"):
            out = agent.type_in_window("Reddit", "urPal", False, lambda *a, **k: None, "x", at, replace)
        return out, order

    def test_the_box_is_clicked_before_typing(self):
        out, order = self.typed({"ok": True, "verified": True, "window": "w"}, at=(340, 221))
        self.assertTrue(out["ok"])
        self.assertEqual(order, [("click", 7, 340, 221), ("type", False, False)])

    def test_a_missed_paste_shows_the_window(self):
        out, order = self.typed({"ok": False, "error": "didn't land", "window": "w"})
        self.assertFalse(out["ok"])
        self.assertEqual(out["_png"], b"png")
        self.assertEqual(order, [("type", False, False)])

    def test_replace_reaches_the_paste(self):
        _, order = self.typed({"ok": True, "verified": True, "window": "w"}, at=(400, 230), replace=True)
        self.assertEqual(order[-1], ("type", False, True))

    def test_a_missed_box_shows_the_window_and_types_nothing(self):
        order = []
        with patch.object(agent, "target_window", return_value=(7, None)), \
             patch.object(agent.desktop_apps, "is_terminal", return_value=False), \
             patch.object(agent.desktop_keys, "title", return_value="Reddit"), \
             patch.object(agent.desktop_apps, "click_text_box", return_value={"ok": False, "error": "no text box"}), \
             patch.object(agent.desktop_apps, "type_into", side_effect=lambda *a: order.append("typed")), \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: dict(r, _png=b"png")):
            out = agent.type_in_window("Reddit", "urPal", False, lambda *a, **k: None, "x", (400, 200))
        self.assertFalse(out["ok"])
        self.assertEqual(out["_png"], b"png")
        self.assertEqual(order, [])

    def test_dispatch_passes_the_point(self):
        with patch.object(agent, "type_in_window", return_value={"ok": True}) as typed:
            agent.dispatch("type_in_window", {"window": "Reddit", "text": "hi", "x": 340, "y": 221},
                           lambda *a, **k: None, "x")
            agent.dispatch("type_in_window", {"window": "Reddit", "text": "hi"}, lambda *a, **k: None, "x")
        self.assertEqual(typed.call_args_list[0].args[-2], (340, 221))
        self.assertIsNone(typed.call_args_list[1].args[-2])


class Covered(unittest.TestCase):
    def test_a_covered_spot_names_the_window_and_says_what_to_do(self):
        import desktop_apps
        with patch.object(desktop_apps.keys, "title", return_value="Claude"):
            error = desktop_apps.covered_error(5)
        self.assertIn("'Claude'", error)
        self.assertIn("isn't covered", error)
        self.assertIn("nothing was done", desktop_apps.covered_error(0))


class RenamedWindow(unittest.TestCase):
    def setUp(self):
        unlocked = patch.object(agent.desktop_apps, "screen_locked", return_value=False)
        unlocked.start()
        self.addCleanup(unlocked.stop)

    def test_a_window_that_changed_its_title_is_still_found(self):
        agent.TASK.windows = {}
        events = lambda *a, **k: None
        with patch.object(agent.desktop_apps, "wait_for", side_effect=lambda q, s=10: 42 if "reddit" in q.casefold() else None), \
             patch.object(agent.desktop_apps, "describe", return_value={"title": "Submit to Reddit - Google Chrome"}):
            self.assertEqual(agent.target_window("Submit to Reddit - Google Chrome", events), (42, None))
        with patch.object(agent.desktop_apps, "wait_for", return_value=None) as wait, \
             patch.object(agent.desktop_apps, "describe", return_value={"title": "Submit to r/windowsapps - Google Chrome"}), \
             patch.object(agent.desktop_apps.user32, "IsWindow", return_value=1), \
             patch.object(agent.desktop_apps.user32, "IsWindowVisible", return_value=1):
            self.assertEqual(agent.target_window("Submit to Reddit - Google Chrome", events), (42, None))
            self.assertEqual(wait.call_count, 1)  # found at once, without the 8-second wait

    def test_a_closed_or_unknown_window_is_not_guessed(self):
        agent.TASK.windows = {"notepad": 7}
        with patch.object(agent.desktop_apps.user32, "IsWindow", return_value=0):
            self.assertIsNone(agent.renamed_window("notepad"))
        self.assertIsNone(agent.renamed_window("paint"))


class TaskLog(unittest.TestCase):
    def test_steps_failures_and_the_reply_are_logged(self):
        import tempfile
        from pathlib import Path as P
        folder = P(tempfile.mkdtemp())
        replies = iter([call("type_in_window", window="Notepad", text="call 9876543210"), say("Typed it.")])
        with patch.object(agent, "LOG", folder / "tasks.log"), \
             patch.object(agent, "gemini", side_effect=lambda *a, **k: next(replies)), \
             patch.object(agent, "dispatch", return_value={"ok": False, "error": "didn't land", "_png": b"x"}), \
             patch.object(agent, "HISTORY", []), patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", return_value=""), patch.object(agent, "remember"):
            agent.run("type it in notepad", lambda *a, **k: None)
        log = (folder / "tasks.log").read_text(encoding="utf-8")
        self.assertIn("TASK type it in notepad", log)
        self.assertIn("didn't land", log)
        self.assertIn("REPLY", log)
        self.assertNotIn("9876543210", log)
        self.assertNotIn("_png", log)


class WrittenCalls(unittest.TestCase):
    def test_tool_calls_written_as_text_are_recognised(self):
        for text in ("_default_api:click_in_window{target:b/SideProjects board,x:450,y:580}",
                     "print(default_api.open_url(url='https://x.com'))", "click_in_window(window='Board', x=1)",
                     "type_in_window{window: Board, text: hi}"):
            self.assertTrue(agent.written_call(text), text)
        for text in ("I posted it to b/SideProjects.", "I did some research (on GitHub) and wrote the post.",
                     "Done: I opened the page (it's in Chrome)."):
            self.assertFalse(agent.written_call(text), text)

    def test_a_written_call_is_sent_back_not_shown_to_the_user(self):
        replies = iter([say("_default_api:click_in_window{target:Post,x:1,y:2}"),
                        call("click_in_window", window="Board", x=1, y=2, target="Post"), say("Posted it.")])
        events = []
        with patch.object(agent, "gemini", side_effect=lambda *a, **k: next(replies)), \
             patch.object(agent, "dispatch", return_value={"ok": True}) as dispatch, \
             patch.object(agent, "HISTORY", []), patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", return_value=""), patch.object(agent, "remember"):
            agent.run("click post on the board", lambda kind, **k: events.append((kind, k)))
        self.assertEqual([k["text"] for kind, k in events if kind == "reply"], ["Posted it."])
        self.assertEqual(dispatch.call_count, 1)


class BrokenCalls(unittest.TestCase):
    def go(self, replies):
        replies, events, bodies = iter(replies), [], []
        def fake(body, *a, **k):
            bodies.append(str(body["contents"][-1]))
            return next(replies)
        with patch.object(agent, "gemini", side_effect=fake), \
             patch.object(agent, "dispatch", return_value={"ok": True}), \
             patch.object(agent, "HISTORY", []), patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", return_value=""), patch.object(agent, "remember"):
            agent.run("post about urpal on the board", lambda kind, **k: events.append((kind, k)))
        return events, bodies

    def test_a_broken_tool_call_is_asked_again(self):
        broken = {"candidates": [{"content": {"parts": []}, "finishReason": "MALFORMED_FUNCTION_CALL"}]}
        events, bodies = self.go([call("look_at_window", window="Board"), broken, broken, say("Posted it.")])
        self.assertEqual([k["text"] for kind, k in events if kind == "reply"], ["Posted it."])
        self.assertIn("broken tool call", bodies[-1])  # the second retry carries the nudge

    def test_endless_broken_calls_stop_and_say_so(self):
        broken = {"candidates": [{"content": {"parts": []}, "finishReason": "MALFORMED_FUNCTION_CALL"}]}
        events, _ = self.go([broken] * 5)
        done = [k for kind, k in events if kind == "done"][-1]
        self.assertEqual(done, {"label": "Stopped", "completed": False})


class Honest(unittest.TestCase):
    def setUp(self):
        agent.TASK.honesty_held = 0

    def test_made_up_experience_is_held_and_honest_text_goes_through(self):
        with patch.object(agent, "saved_context", return_value=""):
            fake = {"text": "I've been using urPal, and it's a game-changer for productivity on Windows."}
            self.assertIn("fake", agent.honesty_hold("type_in_window", fake, "post about urpal")["error"])
            honest = {"text": "urPal is a free, open-source Jarvis-style assistant for Windows, powered by Gemini."}
            self.assertIsNone(agent.honesty_hold("type_in_window", honest, "post about urpal"))
            # The user said it themselves: then it isn't made up.
            self.assertIsNone(agent.honesty_hold("type_in_window", fake, "post that urpal has been a game-changer for me"))

    def test_held_at_most_twice(self):
        fake = {"text": "A real game changer."}
        with patch.object(agent, "saved_context", return_value=""):
            self.assertTrue(agent.honesty_hold("type_in_window", fake, "post it"))
            self.assertTrue(agent.honesty_hold("type_in_window", fake, "post it"))
            self.assertIsNone(agent.honesty_hold("type_in_window", fake, "post it"))


class LookBeforeFinalClick(unittest.TestCase):
    def click(self, target):
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="Board - Chrome"), \
             patch.object(agent.desktop_keys, "program", return_value="chrome.exe"), \
             patch.object(agent, "clicking_streak", return_value=None), \
             patch.object(agent.desktop_apps, "click", return_value={"ok": True}), \
             patch.object(agent.desktop_apps, "screenshot_png", return_value=(b"png", False)), \
             patch.object(agent, "watch_for_download", return_value=None), \
             patch.object(agent.time, "sleep"), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "ask_approval", return_value=True) as asked:
            return agent.click_in_window("Board", 680, 490, target, False, lambda *a, **k: None, "x"), asked.called

    def test_post_right_after_typing_waits_for_a_look(self):
        agent.TASK.unused_approvals = set()
        agent.TASK.unchecked_typing = True
        result, asked = self.click("Post button")
        self.assertFalse(result["ok"])
        self.assertIn("required field", result["error"])
        self.assertEqual(result["_png"], b"png")  # the look comes with it
        self.assertFalse(asked)  # no card for a click that isn't happening
        result, asked = self.click("Post button")
        self.assertTrue(result["ok"])
        self.assertTrue(asked)

    def test_ordinary_clicks_after_typing_go_straight_through(self):
        agent.TASK.unchecked_typing = True
        result, _ = self.click("Select a board")
        self.assertTrue(result["ok"])


class SnapToTextBox(unittest.TestCase):
    def snap(self, at, focus_after):
        """at(x, y) says what's at each spot; focus_after(x, y) whether a click there put the cursor in a box."""
        import contextlib
        import desktop_apps
        import ui_focus
        clicks, last = [], {}
        def click(hwnd, px, py, action, quick=False):
            clicks.append((px, py)); last["p"] = (px, py)
            return {"ok": True}
        with patch.object(desktop_apps, "bring_to_front", return_value=True), \
             patch.object(desktop_apps, "jarvis_hidden", contextlib.nullcontext), \
             patch.object(desktop_apps, "clear_view", lambda *a: contextlib.nullcontext()), \
             patch.object(desktop_apps, "screen_point", side_effect=lambda h, x, y: (x, y)), \
             patch.object(desktop_apps, "_mouse_at", side_effect=click), \
             patch.object(desktop_apps.time, "sleep"), \
             patch.object(ui_focus, "what_is_at", side_effect=at), \
             patch.object(ui_focus, "focus_in_text_box", side_effect=lambda: focus_after(*last["p"])):
            return desktop_apps.click_text_box(1, 400, 200), clicks

    def test_a_click_just_above_the_box_moves_down_onto_it(self):
        result, clicks = self.snap(lambda x, y: "other", lambda x, y: 210 <= y <= 260)
        self.assertTrue(result["ok"])
        self.assertEqual((result["x"], result["y"]), (400, 215))
        self.assertEqual(clicks, [(400, 200), (400, 215)])

    def test_buttons_near_the_spot_are_never_clicked(self):
        at = lambda x, y: "control" if y == 215 else "other"
        result, clicks = self.snap(at, lambda x, y: y == 185)
        self.assertNotIn((400, 215), clicks)
        self.assertEqual(result["y"], 185)

    def test_no_box_anywhere_types_nothing(self):
        result, clicks = self.snap(lambda x, y: "other", lambda x, y: False)
        self.assertFalse(result["ok"])
        self.assertEqual(len(clicks), 7)

    def test_when_windows_cant_tell_the_first_click_stands(self):
        result, clicks = self.snap(lambda x, y: None, lambda x, y: None)
        self.assertTrue(result["ok"])
        self.assertEqual(clicks, [(400, 200)])


class Locked(unittest.TestCase):
    def test_a_locked_pc_stops_window_steps_with_a_clear_message(self):
        with patch.object(agent.desktop_apps, "screen_locked", return_value=True), \
             patch.object(agent.desktop_apps, "wait_for") as wait:
            hwnd, error = agent.target_window("Reddit", lambda *a, **k: None)
        self.assertIsNone(hwnd)
        self.assertTrue(error["locked"])
        self.assertIn("unlock", error["error"])
        wait.assert_not_called()

    def test_when_windows_cant_say_work_goes_on(self):
        import desktop_apps
        from unittest.mock import MagicMock
        wts = MagicMock()
        wts.WTSQuerySessionInformationW.return_value = 0
        with patch.object(desktop_apps.ctypes, "WinDLL", return_value=wts):
            self.assertFalse(desktop_apps.screen_locked())
        self.assertIn(desktop_apps.screen_locked(), (True, False))  # the real call answers either way


class TrustFeatures(unittest.TestCase):
    def test_risky_commands_get_a_plain_label(self):
        self.assertEqual(agent.risk_label("Get-ChildItem C:\\"), "")
        self.assertIn("Deletes", agent.risk_label("Remove-Item C:\\temp\\x.txt"))
        self.assertIn("Downloads", agent.risk_label("Invoke-WebRequest https://x.com/a.zip -OutFile a.zip"))
        self.assertIn("Installs", agent.risk_label("winget install foo"))
        self.assertIn("restarts", agent.risk_label("Restart-Computer"))

    def test_every_card_decision_is_logged(self):
        lines = []
        with patch.object(agent, "log_line", side_effect=lines.append), \
             patch.object(agent.autopilot, "is_trusted", return_value=False), \
             patch.object(agent, "APPROVAL_TIMEOUT", 0.01):
            agent.TASK.declined = set()
            agent.ask_approval("powershell", "PowerShell command", "Get-Date", "why", lambda *a, **k: None)
        self.assertTrue(any(line.startswith("DECISION timeout") and "Get-Date" in line for line in lines), lines)

    def test_undo_puts_back_created_edited_and_deleted_files(self):
        import tempfile, pathlib
        from file_changes import apply, undo, fingerprint
        with tempfile.TemporaryDirectory() as folder, patch.object(agent.file_changes, "BACKUPS", pathlib.Path(folder) / "b"), \
             patch.object(agent.file_changes, "recycle", side_effect=lambda path: path.unlink()):
            import file_changes
            file_changes.BACKUPS = pathlib.Path(folder) / "b"
            root = pathlib.Path(folder)
            edit, gone, new = root / "edit.txt", root / "gone.txt", root / "new.txt"
            edit.write_text("old text", encoding="utf-8")
            gone.write_text("keep me", encoding="utf-8")
            planned = [
                {"id": "1", "action": "edit", "path": str(edit), "new": "new text", "bom": False, "fingerprint": fingerprint(edit)},
                {"id": "2", "action": "delete", "path": str(gone), "fingerprint": fingerprint(gone)},
                {"id": "3", "action": "create", "path": str(new), "new": "hello"},
            ]
            with patch.object(file_changes, "recycle", side_effect=lambda path: path.unlink()):
                results = apply(planned)
                self.assertTrue(all(r["ok"] for r in results), results)
                self.assertFalse(gone.exists())
                report = undo(results)
            self.assertTrue(all(r["ok"] for r in report), report)
            self.assertEqual(edit.read_text(encoding="utf-8"), "old text")
            self.assertEqual(gone.read_text(encoding="utf-8"), "keep me")
            self.assertFalse(new.exists())

    def test_undo_leaves_a_file_changed_since_alone(self):
        import tempfile, pathlib, file_changes
        with tempfile.TemporaryDirectory() as folder:
            file_changes.BACKUPS = pathlib.Path(folder) / "b"
            edit = pathlib.Path(folder) / "edit.txt"
            edit.write_text("old", encoding="utf-8")
            results = file_changes.apply([{"id": "1", "action": "edit", "path": str(edit), "new": "urpal",
                                           "bom": False, "fingerprint": file_changes.fingerprint(edit)}])
            edit.write_text("the user's newer work", encoding="utf-8")
            report = file_changes.undo(results)
            self.assertFalse(report[0]["ok"])
            self.assertEqual(edit.read_text(encoding="utf-8"), "the user's newer work")

    def test_undo_button_works_once(self):
        with patch.object(agent.file_changes, "undo", return_value=[{"path": "x", "ok": True, "done": "Restored"}]), \
             patch.object(agent, "log_line"), patch.object(agent.answer_memory, "record_action"):
            ident = agent.remember_undo([{"ok": True}])
            self.assertEqual(agent.undo_changes(ident)[0]["done"], "Restored")
            self.assertIsNone(agent.undo_changes(ident))

    def test_autopilot_asks_once_for_a_new_contact(self):
        store = {}
        with patch.object(agent.autopilot, "is_trusted", return_value=True), \
             patch.object(agent.answer_memory, "setting", side_effect=lambda name, default="": store.get(name, default)), \
             patch.object(agent.answer_memory, "set_setting", side_effect=lambda name, value: store.__setitem__(name, value)):
            self.assertTrue(agent.first_autopilot_message("whatsapp", "12025550100"))
            agent.note_autopilot_recipient("whatsapp", "12025550100")
            self.assertFalse(agent.first_autopilot_message("whatsapp", "12025550100"))
            self.assertTrue(agent.first_autopilot_message("gmail", "sky@example.com"))
        with patch.object(agent.autopilot, "is_trusted", return_value=False):
            self.assertFalse(agent.first_autopilot_message("whatsapp", "12025550199"))  # not on Autopilot: card anyway


class Thinking(unittest.TestCase):
    def test_the_task_loop_asks_for_deep_thinking_and_drops_it_if_refused(self):
        import io, json
        from urllib.error import HTTPError
        bodies = []
        class Reply(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        def fake(request, timeout=None):
            bodies.append(json.loads(request.data))
            if len(bodies) == 1:
                raise HTTPError(request.full_url, 400, "bad", {}, io.BytesIO(b"thinking_level not supported"))
            return Reply(json.dumps({"candidates": []}).encode())
        with patch.object(agent, "urlopen", side_effect=fake), patch.object(agent, "read_key", return_value="k"), \
             patch.object(agent.library, "count_request"):
            agent.BUSY_UNTIL.clear()
            agent.gemini({"generationConfig": {"temperature": 0.2, "thinkingConfig": {"thinkingLevel": "high"}}},
                         lambda *a, **k: None)
        self.assertIn("thinkingConfig", bodies[0]["generationConfig"])
        self.assertNotIn("thinkingConfig", bodies[1]["generationConfig"])
        source = open(agent.__file__, encoding="utf-8").read()
        self.assertIn('"thinkingLevel": thinking_level(struggling or broken)', source)  # low; high after trouble
        self.assertEqual(agent.thinking_level(True), "high")
        self.assertIn("Think like a careful expert", agent.SYSTEM if hasattr(agent, "SYSTEM") else
                      open(agent.__file__, encoding="utf-8").read())


class NetworkBlips(unittest.TestCase):
    def test_a_dropped_connection_is_asked_again(self):
        import io, json, ssl
        from urllib.error import URLError
        calls = []
        class Reply(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        def fake(request, timeout=None):
            calls.append(1)
            if len(calls) == 1:
                raise URLError(ssl.SSLEOFError(8, "EOF occurred in violation of protocol"))
            return Reply(json.dumps({"candidates": []}).encode())
        with patch.object(agent, "urlopen", side_effect=fake), patch.object(agent.time, "sleep"), \
             patch.object(agent, "read_key", return_value="k"), \
             patch.object(agent.library, "count_request"):
            agent.BUSY_UNTIL.clear()
            self.assertEqual(agent.gemini({}, lambda *a, **k: None), {"candidates": []})
        self.assertEqual(len(calls), 2)


class SeveralPlaces(unittest.TestCase):
    def test_powershell_that_only_opens_pages_is_recognised(self):
        self.assertEqual(agent.only_opens_pages('Start-Process chrome "https://www.reddit.com/r/opensource/"'),
                         ["https://www.reddit.com/r/opensource/"])
        self.assertEqual(agent.only_opens_pages("start https://a.com/x; Start-Process 'https://b.com'"),
                         ["https://a.com/x", "https://b.com"])
        self.assertEqual(agent.only_opens_pages('Start-Process -FilePath msedge.exe -ArgumentList "https://c.com"'),
                         ["https://c.com"])
        for command in ('Start-Process chrome "https://a.com"; Remove-Item C:\\x', "Get-Process",
                        'Start-Process notepad.exe', 'Start-Process "https://a.com/$(whoami)"',
                        'Start-Process cmd "/c del x"'):
            self.assertIsNone(agent.only_opens_pages(command), command)

    def test_powershell_that_only_reads_is_recognised(self):
        self.assertEqual(agent.only_reads("Get-Content 'C:\\Users\\me\\notes.txt'"), "C:\\Users\\me\\notes.txt")
        self.assertEqual(agent.only_reads('dir "C:\\Users\\me\\Downloads"'), "C:\\Users\\me\\Downloads")
        self.assertEqual(agent.only_reads("Get-ChildItem -Path C:\\temp"), "C:\\temp")
        for command in ("Get-Content a.txt | Set-Content b.txt", "Get-Content $env:APPDATA\\x", "Remove-Item x",
                        "Get-Content a.txt; Remove-Item a.txt", "Get-ChildItem C:\\ -Recurse | Remove-Item"):
            self.assertIsNone(agent.only_reads(command), command)

    def test_such_a_read_runs_without_a_card(self):
        with patch.object(agent, "read_files", return_value={"ok": True, "text": "hi"}) as reads, \
             patch.object(agent, "run_powershell") as powershell:
            result = agent.dispatch("run_powershell", {"command": "Get-Content 'C:\\x\\notes.txt'"}, lambda *a, **k: None, "x")
        self.assertTrue(result["read_directly"])
        reads.assert_called_once_with("C:\\x\\notes.txt")
        powershell.assert_not_called()

    def test_such_a_command_opens_the_pages_without_a_card(self):
        opened = []
        real = agent.dispatch
        def fake(name, args, emit, prompt):
            if name == "open_url":
                opened.append(args["url"])
                return {"ok": True}
            return real(name, args, emit, prompt)
        with patch.object(agent, "dispatch", side_effect=fake), \
             patch.object(agent, "run_powershell") as powershell:
            result = real("run_powershell", {"command": 'Start-Process chrome "https://www.reddit.com/r/Python/"',
                                             "explanation": "Open r/Python"}, lambda *a, **k: None, "x")
        self.assertTrue(result["opened_directly"])
        self.assertEqual(opened, ["https://www.reddit.com/r/Python/"])
        powershell.assert_not_called()

    def click(self, title, target="Post button", ok=True):
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value=title), \
             patch.object(agent.desktop_keys, "program", return_value="chrome.exe"), \
             patch.object(agent, "clicking_streak", return_value=None), \
             patch.object(agent.desktop_apps, "click", return_value={"ok": ok}), \
             patch.object(agent, "watch_for_download", return_value=None), \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: r), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "ask_approval", return_value=True) as asked:
            return agent.click_in_window("Chrome", 595, 968, target, False, lambda *a, **k: None, "x"), asked.called

    def test_the_same_post_twice_in_the_same_place_is_blocked(self):
        agent.TASK.typed, agent.TASK.sent, agent.TASK.unused_approvals = ["I built urPal"], set(), set()
        agent.TASK.unchecked_typing = False
        result, asked = self.click("Submit to r/SideProject - Google Chrome")
        self.assertTrue(result["ok"])
        agent.TASK.typed = ["I built urPal"]  # typed again on what turned out to be the same page
        result, asked = self.click("Submit to r/SideProject - Google Chrome")
        self.assertFalse(result["ok"])
        self.assertIn("duplicate", result["error"])
        self.assertFalse(asked)  # no card for it either
        result, asked = self.click("Submit to r/opensource - Google Chrome")  # another community is fine
        self.assertTrue(result["ok"])

    def test_a_second_final_click_with_nothing_new_typed_is_blocked(self):
        agent.TASK.typed, agent.TASK.sent, agent.TASK.final_clicked = ["I built urPal"], set(), set()
        agent.TASK.unused_approvals, agent.TASK.unchecked_typing = set(), False
        result, asked = self.click("Submit to r/LocalLLaMA - Google Chrome")
        self.assertTrue(result["ok"])
        result, asked = self.click("Submit to r/LocalLLaMA - Google Chrome")  # page still spinning: clicked again
        self.assertFalse(result["ok"])
        self.assertIn("twice", result["error"])
        self.assertFalse(asked)
        # Something new typed in that window (the next message in a chat) makes Post fine again.
        agent.TASK.typed = ["a different message"]
        agent.TASK.final_clicked.discard("submit to r/localllama - google chrome")
        result, asked = self.click("Submit to r/LocalLLaMA - Google Chrome")
        self.assertTrue(result["ok"])

    def test_the_check_keeps_pushing_while_work_gets_done(self):
        replies = iter([call("click_in_window", window="A", x=1, y=1, target="a"), say("Done."),
                        call("click_in_window", window="A", x=500, y=500, target="b"), say("Done."),
                        call("click_in_window", window="A", x=900, y=900, target="c"), say("Done."),
                        say("Posted in all three.")])
        checks = iter(["Only one of three done.", "Two of three done.", "Say which are done."])
        events = []
        with patch.object(agent, "gemini", side_effect=lambda *a, **k: next(replies)), \
             patch.object(agent, "dispatch", return_value={"ok": True}), \
             patch.object(agent, "HISTORY", []), patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", side_effect=lambda *a, **k: next(checks, "")), \
             patch.object(agent, "remember"):
            agent.run("post it in each of the three", lambda kind, **k: events.append((kind, k)))
        self.assertEqual([k["text"] for kind, k in events if kind == "reply"], ["Posted in all three."])


class OutOfTheWay(unittest.TestCase):
    def test_a_window_on_top_is_moved_aside_and_always_put_back(self):
        import desktop_apps
        calls = []
        with patch.object(desktop_apps, "blockers", return_value=[11]), \
             patch.object(desktop_apps.user32, "ShowWindow", side_effect=lambda h, c: calls.append((h, c))), \
             patch.object(desktop_apps.user32, "SetWindowPos"), \
             patch.object(desktop_apps.user32, "GetForegroundWindow", return_value=5), \
             patch.object(desktop_apps.time, "sleep"):
            with self.assertRaises(RuntimeError):
                with desktop_apps.clear_view(5, (10, 10)):
                    self.assertEqual(calls, [(11, 7)])  # minimised without taking the focus
                    raise RuntimeError("click failed")
        self.assertEqual(calls, [(11, 7), (11, 4)])  # shown again where it was, without the focus


class DoneWell(unittest.TestCase):
    def setUp(self):
        agent.TASK.researched = agent.TASK.research_held = False
        agent.TASK.fails = {}

    def test_a_long_post_waits_for_research_once(self):
        long = "urPal is great. " * 20
        held = agent.research_hold("type_in_window", {"text": long}, "post about urpal on reddit")
        self.assertIn("research", held["error"])
        self.assertIsNone(agent.research_hold("type_in_window", {"text": long}, "post about urpal on reddit"))

    def test_short_text_plain_typing_and_researched_tasks_go_straight_through(self):
        long = "urPal is great. " * 20
        self.assertIsNone(agent.research_hold("type_in_window", {"text": "urPal"}, "post about urpal"))
        self.assertIsNone(agent.research_hold("type_in_window", {"text": long}, "type this in notepad"))
        self.assertIsNone(agent.research_hold("click_in_window", {"x": 1}, "post about urpal"))
        agent.TASK.researched = True
        self.assertIsNone(agent.research_hold("type_in_window", {"text": long}, "write a blog post about urpal"))

    def test_the_same_failure_twice_says_change_approach(self):
        failed = {"ok": False, "error": "covered"}
        args = {"window": "Board", "x": 680, "y": 490, "target": "Post"}
        self.assertEqual(agent.repeat_note("click_in_window", args, failed), "")
        self.assertIn("do something different", agent.repeat_note("click_in_window", dict(args, target="the Post"), failed))
        self.assertEqual(agent.repeat_note("click_in_window", args, {"ok": True}), "")

    def test_research_in_a_run_lets_the_post_through(self):
        long = "urPal is a free Windows assistant. " * 10
        replies = iter([call("type_in_window", window="Board", text=long), call("research", question="urPal"), call("read_page", url="https://github.com/Sh1fuIs/urPal"),
                        call("type_in_window", window="Board", text=long), say("Posted.")])
        typed = []
        def fake_dispatch(name, args, emit, prompt):
            if name == "type_in_window":
                typed.append(args["text"])
            return {"ok": True}
        with patch.object(agent, "gemini", side_effect=lambda *a, **k: next(replies)), \
             patch.object(agent, "dispatch", side_effect=fake_dispatch), \
             patch.object(agent, "HISTORY", []), patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", return_value=""), patch.object(agent, "remember"):
            agent.run("post about urpal on the board", lambda *a, **k: None)
        self.assertEqual(typed, [long])  # the first try was held until after the research

    def test_an_approved_click_that_didnt_happen_isnt_asked_again(self):
        agent.TASK.unused_approvals = set()
        results = iter([{"ok": False, "error": "covered"}, {"ok": True}, {"ok": True}])
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="Board - Chrome"), \
             patch.object(agent.desktop_keys, "program", return_value="chrome.exe"), \
             patch.object(agent, "clicking_streak", return_value=None), \
             patch.object(agent.desktop_apps, "click", side_effect=lambda *a: next(results)), \
             patch.object(agent, "watch_for_download", return_value=None), \
             patch.object(agent, "with_screenshot", side_effect=lambda hwnd, result, *a: result), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "ask_approval", return_value=True) as asked:
            for target in ("Post button", "the Post button", "Post button"):
                agent.click_in_window("Board", 680, 490, target, False, lambda *a, **k: None, "x")
        self.assertEqual(asked.call_count, 2)  # asked, missed, retried without asking, then a new post asks again


class Instructions(unittest.TestCase):
    def test_gemini_is_told_to_finish_and_the_check_catches_handing_back(self):
        self.assertIn("Finish what you start in an app", agent.SYSTEM)
        self.assertIn("Never hand the user the rest of a job", agent.SYSTEM)
        self.assertIn("hands the user steps", agent.CHECK_SYSTEM)
        self.assertGreaterEqual(agent.MAX_STEPS, agent.SCREEN_STOP + 10)

    def test_gemini_is_told_to_do_the_work_well_and_honestly(self):
        self.assertIn("Do the work well", agent.SYSTEM)
        self.assertIn("Never invent experiences", agent.SYSTEM)
        self.assertIn("rules and required flair", agent.SYSTEM)
        self.assertIn("never into extra actions", agent.SYSTEM)
        self.assertIn("generic or made up", agent.CHECK_SYSTEM)


if __name__ == "__main__":
    unittest.main()


class PasswordsAndLogChain(unittest.TestCase):
    def test_a_password_box_in_any_app_is_never_typed_into(self):
        import ui_focus
        apps = agent.desktop_apps
        with patch.object(apps, "bring_to_front", return_value=True), \
             patch.object(apps.keys, "title", return_value="Sign in"), \
             patch.object(ui_focus, "focus_is_password", return_value=True), \
             patch.object(apps.keys, "set_clipboard") as clipboard:
            result = apps.type_into(5, "hunter2")
        self.assertFalse(result["ok"])
        self.assertTrue(result["password_field"])
        self.assertIn("never types passwords", result["error"])
        clipboard.assert_not_called()

    def test_text_meant_for_a_password_box_stays_out_of_the_log(self):
        import tempfile
        from pathlib import Path as P
        folder = P(tempfile.mkdtemp())
        replies = iter([call("type_in_window", window="Sign in", text="hunter2-secret"), say("It's a password box.")])
        refused = {"ok": False, "password_field": True, "error": agent.desktop_apps.PASSWORD_FIELD}
        with patch.object(agent, "LOG", folder / "tasks.log"), \
             patch.object(agent, "gemini", side_effect=lambda *a, **k: next(replies)), \
             patch.object(agent, "dispatch", return_value=refused), \
             patch.object(agent, "HISTORY", []), patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", return_value=""), patch.object(agent, "remember"):
            agent.run("sign me in", lambda *a, **k: None)
        log = (folder / "tasks.log").read_text(encoding="utf-8")
        self.assertIn("[not logged: password field]", log)
        self.assertNotIn("hunter2-secret", log)

    def test_chrome_refusing_a_password_field_is_reported_the_same_way(self):
        agent.TASK.chrome_refs = {3: {"title": "Sign in", "elements": {"e5": {"label": "Password"}}}}
        with patch.object(agent.chrome_bridge, "connected", return_value=True), \
             patch.object(agent.chrome_bridge, "call",
                          return_value={"ok": False, "error": "urPal never types into password fields."}):
            result = agent.chrome_tool("chrome_type", {"tab": 3, "ref": "e5", "text": "hunter2"},
                                       lambda *a, **k: None, "sign me in")
        self.assertEqual(result, {"ok": False, "password_field": True, "error": agent.desktop_apps.PASSWORD_FIELD})

    def write_log(self, folder, lines):
        with patch.object(agent, "LOG", folder / "tasks.log"):
            for text in lines:
                agent.log_line(text)
        return folder / "tasks.log"

    def test_every_line_is_chained_and_an_untouched_log_checks_out(self):
        import tempfile
        from pathlib import Path as P
        log = self.write_log(P(tempfile.mkdtemp()), ["TASK one", "STEP two", "REPLY three"])
        lines = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(agent.CHAINED.match(line) for line in lines))
        self.assertIn("TASK one", lines[0])  # still plain, readable text
        self.assertEqual(agent.check_log(log), {"ok": True, "lines": 3})

    def test_an_edited_removed_or_added_line_is_caught(self):
        import tempfile
        from pathlib import Path as P
        log = self.write_log(P(tempfile.mkdtemp()), ["TASK one", "STEP ran Get-Date", "REPLY done"])
        lines = log.read_text(encoding="utf-8").splitlines()
        edited = lines[:]
        edited[1] = edited[1].replace("Get-Date", "Get-Help")
        log.write_text("\n".join(edited) + "\n", encoding="utf-8")
        self.assertEqual(agent.check_log(log), {"ok": False, "line": 2})
        log.write_text("\n".join([lines[0], lines[2]]) + "\n", encoding="utf-8")
        self.assertEqual(agent.check_log(log), {"ok": False, "line": 2})
        log.write_text("\n".join([lines[0], "2026-01-01 00:00:00 STEP slipped in", lines[1], lines[2]]) + "\n",
                       encoding="utf-8")
        self.assertEqual(agent.check_log(log), {"ok": False, "line": 2})

    def test_an_old_log_from_before_chaining_carries_on(self):
        import tempfile
        from pathlib import Path as P
        folder = P(tempfile.mkdtemp())
        (folder / "tasks.log").write_text("2026-01-01 00:00:00 TASK from an older urPal\n", encoding="utf-8")
        log = self.write_log(folder, ["TASK new", "REPLY new"])
        self.assertEqual(agent.check_log(log), {"ok": True, "lines": 3})

    def test_a_full_log_moves_aside_and_the_new_one_starts_its_own_chain(self):
        import tempfile
        from pathlib import Path as P
        folder = P(tempfile.mkdtemp())
        with patch.object(agent, "LOG_SIZE", 200):
            log = self.write_log(folder, ["STEP " + "x" * 150, "STEP " + "y" * 150, "REPLY after"])
        self.assertTrue((folder / "tasks.old.log").exists())
        self.assertEqual(agent.check_log(log)["ok"], True)
        self.assertEqual(agent.check_log(folder / "tasks.old.log")["ok"], True)


class OnlyDoneWhenChecked(unittest.TestCase):
    """Work done with tools is only called "Done" once the check passed. A check that can't run, or that still
    finds problems after urPal's tries at fixing them, ends as "Not confirmed" with the reason in the reply."""

    def run_task(self, replies, checks):
        replies, checks, events = iter(replies), iter(checks), []
        with patch.object(agent, "gemini", side_effect=lambda *a, **k: next(replies)), \
             patch.object(agent, "dispatch", return_value={"ok": True}), \
             patch.object(agent, "HISTORY", []), patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", side_effect=lambda *a, **k: next(checks)), \
             patch.object(agent, "remember"), patch.object(agent, "log_line"):
            agent.run("rename the file in notepad", lambda kind, **k: events.append((kind, k)))
        reply = [k["text"] for kind, k in events if kind == "reply"]
        done = [k for kind, k in events if kind == "done"]
        return reply[-1], done[-1]["label"]

    def test_a_passing_check_is_done(self):
        reply, label = self.run_task([call("click_in_window", window="A", x=1, y=1), say("Renamed it.")], [""])
        self.assertEqual(label, "Done")
        self.assertNotIn("Not confirmed", reply)

    def test_a_check_that_could_not_run_is_not_confirmed(self):
        reply, label = self.run_task([call("click_in_window", window="A", x=1, y=1), say("Renamed it.")], [None])
        self.assertEqual(label, agent.NOT_CONFIRMED)
        self.assertTrue(reply.startswith("Renamed it."))
        self.assertIn("didn't run", reply)

    def test_problems_left_after_the_last_try_are_shown(self):
        replies = [call("click_in_window", window="A", x=1, y=1), say("Renamed it."), say("Renamed it."),
                   say("Renamed it, all good.")]
        checks = ["The file still has the old name.", "Still the old name.", "Still the old name in the screenshot."]
        reply, label = self.run_task(replies, checks)
        self.assertEqual(label, agent.NOT_CONFIRMED)
        self.assertIn("Still the old name in the screenshot.", reply)
        self.assertIn("couldn't fix", reply)

    def test_a_fix_that_passes_the_next_check_is_done(self):
        replies = [call("click_in_window", window="A", x=1, y=1), say("Renamed it."),
                   call("click_in_window", window="A", x=5, y=5), say("Renamed it now.")]
        reply, label = self.run_task(replies, ["The file still has the old name.", ""])
        self.assertEqual((reply, label), ("Renamed it now.", "Done"))

    def test_an_answer_with_no_steps_needs_no_check(self):
        reply, label = self.run_task([say("Paris is the capital of France.")], [])
        self.assertEqual((reply, label), ("Paris is the capital of France.", "Done"))

    def verdict(self, text=None, error=None):
        reply = {"candidates": [{"content": {"parts": [{"text": text or ""}]}}]}
        with patch.object(agent, "gemini", side_effect=error, return_value=reply):
            return agent.self_check("rename it", [], "Done.", lambda *a, **k: None)

    def test_the_check_never_counts_a_missing_verdict_as_a_pass(self):
        self.assertIsNone(self.verdict(error=TimeoutError("slow")))
        self.assertIsNone(self.verdict("not json"))
        self.assertIsNone(self.verdict('{"problems": "x"}'))
        self.assertIsNone(self.verdict('["ok"]'))
        self.assertEqual(self.verdict('{"ok": true}'), "")
        self.assertEqual(self.verdict('{"ok": false, "problems": "Not renamed."}'), "Not renamed.")
        self.assertTrue(self.verdict('{"ok": false}'))  # a failed verdict with no reason is still a failure
