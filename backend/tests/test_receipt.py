"""The receipt on the screen (Receipt.cs): a line for every step that's finished, torn off and stamped at the end, with an Undo where there is one. The page tells it
(frontend/project/lib/jarvis/receipt.ts), from what the task says as it goes (live_mode.tell_story). Run: python -m unittest discover -s tests"""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent  # noqa: E402
import live_mode  # noqa: E402
from test_fast_mode import FakeLive, FastSetup, call, control  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SAVE, CLOSE = ["did", "click 'Save'"], ["did", "click 'Close'"]
SAVED = {"id": 7, "request": "Write a packing list", "answer": "Saved.", "undo": "now"}


def text(path):
    return (REPO / path).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "needs node")
class WhatThePageTells(unittest.TestCase):
    def run_it(self, *does, **more):
        ran = subprocess.run(["node", "--no-warnings", str(Path(__file__).with_name("receipt_lines.mjs")), str(REPO / "frontend/project/lib/jarvis/receipt.ts")],
                             input=json.dumps([{"does": does, **more}]), capture_output=True, text=True, encoding="utf-8", timeout=30)
        if ran.returncode:
            raise AssertionError(ran.stderr[-800:])
        return json.loads(ran.stdout)[0]

    def typed(self, *does, **more):
        return self.run_it(["began", "Write a packing list", False], *does, **more)

    def spoken(self, *does, **more):
        return self.run_it(["began", "", True], *does, **more)

    def test_the_request_comes_before_the_first_line_and_says_how_long_ago_it_was(self):
        got = self.run_it(["began", "Write a packing list\nfor Boston", False], ["wait", 2600], ["did", "open app 'Notepad'"], ["wait", 900], SAVE, ["ended", True], ["said", "Saved."])
        self.assertEqual(got["posted"], ["buddy asked 2600 Write a packing list for Boston", "buddy did - Opened Notepad", "buddy did - Clicked Save"])

    def test_nothing_is_told_of_a_question(self):
        self.assertEqual(self.typed(["ended", False], ["said", "It's Friday."]), {"posted": [], "asked": [], "sent": [], "said": []})

    def test_a_long_line_is_one_line_and_cut(self):
        got = self.run_it(["began", "word " * 50, False], ["did", "keyboard: '" + "long\nwords " * 30 + "'"])["posted"]
        for told in got:
            self.assertNotIn("\n", told)
            self.assertLess(len(told), 120)

    def test_two_agents_have_the_colours_they_swim_in(self):
        self.assertEqual(self.typed(["did", "click 'A'", 0], ["did", "click 'B'", 1], look="peach")["posted"][1:], ["buddy did ff9628 Clicked A", "buddy did ff708c Clicked B"])
        # Six letters: what Receipt.cs takes for a colour. "-" is one agent.
        self.assertIn('agent.Length == 6 ? ColorTranslator.FromHtml("#" + agent)', text("backend/Receipt.cs"))

    def test_an_undo_is_offered_when_the_list_has_one(self):
        # The list is written in the background: the first time it's asked for, the task may not be on it yet.
        got = self.typed(SAVE, CLOSE, ["ended", True], ["said", "Saved."], list=[{"id": 6, "answer": "Older.", "undo": "now"}, SAVED])
        self.assertEqual((got["posted"][-1], got["asked"]), ("buddy undo", [["tasks", {"most": 1}]] * 2))

    def test_and_otherwise_not(self):
        for why, does, last in (
            ("it can't be undone", [SAVE, CLOSE, ["ended", True], ["said", "Saved."]], {**SAVED, "undo": ""}),
            ("it wasn't done", [SAVE, CLOSE, ["ended", False], ["said", "Saved."]], SAVED),
            ("one step alone has no receipt", [SAVE, ["ended", True], ["said", "Saved."]], SAVED),
            ("it isn't on the list", [SAVE, CLOSE, ["ended", True], ["said", "Saved."]], None),
            ("the same answer, long ago", [SAVE, CLOSE, ["ended", True], ["said", "Saved."]], {**SAVED, "when": 1_700_000_000}),
            ("they asked for something else by then", [SAVE, CLOSE, ["ended", True], ["said", "Saved."], ["wait", 5], ["began", "Close it", False]], SAVED),
        ):
            with self.subTest(why):
                self.assertNotIn("buddy undo", self.typed(*does, list=[last])["posted"])

    def test_by_voice_each_request_gets_its_own(self):
        got = self.spoken(["heard", "write", 1], ["wait", 400], ["heard", "write a list", 1], ["wait", 2000], SAVE, ["heard", "and hurry", 2], CLOSE, ["said", "Saved."], ["ended", True], ["later"],
                          ["wait", 9000], ["heard", "close", 3], ["wait", 300], ["heard", "close it", 3], ["wait", 700], CLOSE, list=[SAVED])
        # What was said while the first one went on belongs to it. The answer comes before the end.
        self.assertEqual(got["posted"], ["buddy asked 2400 write a list", "buddy did - Clicked Save", "buddy did - Clicked Close", "buddy undo", "buddy asked 1000 close it", "buddy did - Clicked Close"])

    def test_while_it_listens_only_what_it_can_do_at_once_is_offered(self):
        does = [["heard", "make it bold", 1], SAVE, CLOSE, ["said", "Saved."], ["ended", True]]
        self.assertNotIn("buddy undo", self.spoken(*does, list=[{**SAVED, "undo": "ask"}])["posted"])
        self.assertIn("buddy undo", self.spoken(*does, list=[SAVED])["posted"])

    def test_its_undo_takes_back_that_task(self):
        done = [SAVE, CLOSE, ["ended", True], ["said", "Saved."], ["later"], ["undo"]]
        got = self.typed(*done, ["undo"], list=[SAVED], came={"ok": True, "said": "Undone."})
        self.assertEqual((got["posted"][-2:], got["said"][0], got["asked"][-1]), (["buddy undone yes", "buddy undone no"], "Undone.", ["undo_task", {"id": 7}]))  # once only
        got = self.typed(*done, list=[SAVED])
        self.assertEqual(got["posted"][-1], "buddy undone no")
        self.assertIn("Undo in urPal’s window", got["said"][0])

    def test_what_only_the_app_takes_back_is_a_task_of_its_own(self):
        got = self.typed(SAVE, CLOSE, ["ended", True], ["said", "Saved."], ["later"], ["undo"], list=[{**SAVED, "undo": "ask"}])
        self.assertEqual((got["sent"], got["said"], got["posted"][-1]), ([["Undo: Write a packing list", 7]], [""], "buddy undo"))


class WhatALineNeverHolds(FastSetup):
    """A finished step goes to the page at once. What nobody else should read isn't in it: the words of a message, a key, a password."""

    def steps(self, script, title, ask="write it down"):
        events = []
        self.start(patch.object(live_mode.Task, "title", return_value=title))
        self.controls = [control("edit", "Body", 300, 200)]
        self.start(patch.object(agent, "type_in_window", return_value={"ok": True}))
        with patch.object(live_mode, "Live", return_value=FakeLive(script)):
            live_mode.run(ask, lambda kind, **data: events.append((kind, data)))
        return [data["step"] for kind, data in events if kind == "did"]

    def test_each_step_that_worked_is_told_once_it_is_finished(self):
        self.controls = []
        with patch.object(agent, "open_app", return_value={"ok": True, "window": "Calculator"}), patch.object(live_mode.desktop_apps, "find", return_value=222):
            self.assertEqual(self.steps([call("open_app", name="Calculator"), None, call("done", reply="Open.")], "Calculator", "open calculator"), ["open app 'Calculator'"])

    def test_a_private_window(self):
        got = self.steps([call("type_text", text="red lemon tree", into="Body"), call("done", reply="It's in.")], "my passwords.txt - Notepad")
        self.assertTrue(got)
        self.assertNotIn("lemon", " ".join(got))

    def test_the_words_of_a_message_and_a_link_that_holds_them(self):
        told = lambda name, args, to_somebody=False, message=False, title="Chat": live_mode.Task.step_told((title, name, args, message), to_somebody)  # noqa: E731
        for to_somebody, message in ((True, False), (False, True)):
            got = told("type_text", {"text": "see you at 5", "into": "Message"}, to_somebody, message)
            self.assertNotIn("see you", got)
            self.assertIn(live_mode.MESSAGE_KEPT_OUT, got)
            self.assertNotIn("see you", told("keyboard", {"steps": [{"text": "see you at 5", "enter": True}]}, to_somebody, message))
        self.assertEqual(told("open_url", {"url": "https://example.com/send?text=see+you"}, True), "open url 'https://example.com/send")
        self.assertIn("see you at 5", told("type_text", {"text": "see you at 5", "into": "Title"}))  # a text of their own is told

    def test_a_key_typed_anywhere(self):
        key = "sk-" + "a1B2c3D4" * 5
        self.assertTrue(live_mode.secret_in(key, ""))
        got = live_mode.Task.step_told(("Notes", "type_text", {"text": key, "into": "Body"}, False), False)
        self.assertNotIn(key[:12], got)

    def test_a_very_long_step_is_cut(self):
        self.assertIn('self.emit("did", step=self.step_told(self.steps[-1], self.to_somebody())[:DID_MOST])', text("backend/live_mode.py"))
        self.assertLessEqual(live_mode.DID_MOST, 400)


class OnTheScreen(unittest.TestCase):
    def setUp(self):
        self.receipt, self.buddy = text("backend/Receipt.cs"), text("backend/Buddy.cs")

    def test_it_hears_all_that_the_page_says(self):
        page = "\n".join(text(f"frontend/project/{name}") for name in ("lib/jarvis/receipt.ts", "lib/jarvis/use-jarvis.ts", "components/jarvis/fast-mode.tsx"))
        said = set(re.findall(r"['`]buddy ([a-z]+)", page))
        self.assertLessEqual({"asked", "did", "undo", "undone", "receipt"}, said)
        for word in said:
            self.assertIn(f'part[1] == "{word}"', self.buddy)
        for name in ("Asked", "Did", "Over", "Undo", "Undone", "Wanted", "Away"):
            self.assertIn(f"Receipt.{name}(", self.buddy)
            self.assertIn(f"public static void {name}(", self.receipt)

    def test_only_more_than_one_step_that_ended_well_is_torn_off(self):
        self.assertIn("done = well && Things() > 1;", self.receipt)
        self.assertIn('Receipt.Over(part[2] == "done");', self.buddy)  # the end of the task, as the cursor's tick has it
        self.assertEqual(self.buddy.count("Receipt.Over(false);"), 2)  # stopped, and a page that's gone

    def test_it_is_never_in_the_way(self):
        self.assertIn("class Press : Buddy.Layer", self.receipt)  # in no picture of the screen: WDA_EXCLUDEFROMCAPTURE in Layer
        self.assertIn("m.Result = (IntPtr)3; return; }  // WM_MOUSEACTIVATE: MA_NOACTIVATE", self.receipt)
        self.assertEqual(len(re.findall(r"~0x20", self.receipt)), 1)  # clicks go through all of it but its button
        self.assertIn("bool hides = !ends && (mine.Contains(Cursor.Position) || there && mine.Contains(cursor));", self.receipt)
        self.assertIn("Receipt.Full(full);", text("backend/Launcher.cs"))  # a game or a video over the whole screen
        self.assertIn("postToLauncher('buddy receipt away')", text("frontend/project/lib/jarvis/use-jarvis.ts"))  # a drawing comes up in the same place
        self.assertNotRegex(self.receipt, r"Thread\.Sleep|\.Wait\(|\.Result\b(?! =)")

    def test_its_letters_are_loaded_before_anything_is_clicked(self):
        # Measured on the real screen: the first picture held the program up for 19 ms, just when a click may wait for the island to make way.
        self.assertIn('Receipt.Asked("", 0); }', self.buddy[self.buddy.index('if (part[1] == "work")'):self.buddy.index('else if (part[1] == "place"')])
        asked = self.receipt[self.receipt.index("public static void Asked("):self.receipt.index("public static void Did(")]
        self.assertRegex(asked, r"if \(image != null \|\| !wanted\) return;[^}]*Paint\(g,")

    def test_nothing_flies_with_animations_turned_off_in_windows(self):
        # The page follows that setting by itself. Here: no dot from the cursor to the slip, and the receipt stands in the middle at once.
        self.assertIn("moves = !SystemParametersInfo(0x1042, 0, out on, 0) || on;", self.receipt)
        did = self.receipt[self.receipt.index("public static void Did("):self.receipt.index("public static void Over(")]
        self.assertLess(did.index("there = there && moves;"), did.index("if (there) { flies = from;"))
        self.assertIn("float part = moves ? (float)Part(t, Move) : 1,", self.receipt)

    def test_the_dark_island_has_no_orange_rim(self):
        # Real: a thin orange line around it in voice mode, from the glass of the open box under it.
        from pathlib import Path
        style = (Path(__file__).resolve().parents[2] / "frontend/project/app/globals.css").read_text(encoding="utf-8")
        self.assertIn('.fast-orb[data-fish="true"] > .fast-glass { border-radius: inherit; background: #070708; box-shadow: none; }', style)

    def test_it_can_be_turned_off(self):
        self.assertIn("usePref('urpal-receipt')", text("frontend/project/lib/jarvis/launcher.ts"))
        self.assertIn("buddy receipt ${printed ? 'on' : 'off'}", text("frontend/project/components/jarvis/fast-mode.tsx"))
        self.assertIn('<Switch name="Receipt" on={printed} onChange={setPrinted} />', text("frontend/project/components/window/settings.tsx"))
        self.assertIn("if (words.Length == 0 || !wanted || over != DateTime.MinValue) return;", self.receipt)


if __name__ == "__main__":
    unittest.main()
