"""urPal's main window: a window of its own next to the island (MainWindow.cs), its page (frontend/project/app/window) and what the two pages say to each other.
Run: python -m unittest discover -s tests"""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import library  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "frontend/project"


def text(path):
    return (REPO / path).read_text(encoding="utf-8")


def node(script, page, given=None):
    ran = subprocess.run(["node", "--no-warnings", str(Path(__file__).with_name(script)), str(PAGE / page)], input=json.dumps(given), capture_output=True, text=True, encoding="utf-8", timeout=30)
    if ran.returncode:
        raise AssertionError(ran.stderr[-800:])
    return json.loads(ran.stdout)


def pages():
    """The code of both pages, file by file."""
    return {path.relative_to(PAGE).as_posix(): path.read_text(encoding="utf-8") for folder in ("app", "components/window", "components/jarvis", "lib/jarvis")
            for path in sorted((PAGE / folder).rglob("*.ts*"))}


@unittest.skipUnless(shutil.which("node"), "needs node")
class InTheWindowsWords(unittest.TestCase):
    """What a task did, as the list shows it (did.ts)."""

    def steps(self, did):
        return node("did_words.mjs", "lib/jarvis/did.ts", [did])[0]

    def test_steps_by_window(self):
        got = self.steps("[in Trip plan - Word] click 'Bold'; keyboard: ctrl+b, 'hello' into 'Title' enter, enter; [in Downloads] click 'a.txt' (double); open url 'https://www.example.com/a/'")
        self.assertEqual(got, {"earlier": False, "parts": [
            {"place": "Trip plan - Word", "steps": ["Clicked Bold", "Pressed Ctrl + B, typed “hello” into Title, then Enter, pressed Enter"]},
            {"place": "Downloads", "steps": ["Double-clicked a.txt", "Opened example.com/a"]}]})

    def test_a_typed_text_with_quotes_and_semicolons_stays_one(self):
        self.assertEqual(self.steps("keyboard: 'it's fine; really, isn't it' enter; click 'Send'")["parts"], [{"place": "", "steps": ["Typed “it's fine; really, isn't it”, then Enter", "Clicked Send"]}])

    def test_a_message_and_a_private_text_stay_out(self):
        got = self.steps("(earlier steps left out) [in WhatsApp] keyboard: '(a message, its words left out here)' enter; [in a private window] keyboard: '(words left out here)'")
        self.assertEqual(got, {"earlier": True, "parts": [{"place": "WhatsApp", "steps": ["Typed the message, then Enter"]}, {"place": "a private window", "steps": ["Typed something private"]}]})

    def test_saved_files_come_last(self):
        self.assertEqual(self.steps(r"saved C:\Trip\Plan, old.docx, C:\Trip\b.txt; open app 'Notepad'")["parts"],
                         [{"place": "", "steps": ["Opened Notepad"]}, {"place": "", "steps": ["Saved Plan, old.docx", "Saved b.txt"]}])

    def test_nothing_done_is_an_empty_list(self):
        self.assertEqual(self.steps(""), {"earlier": False, "parts": []})

    def test_every_step_of_a_task_is_told_in_words(self):
        # A new tool gets its words from in_short too; none of its own code shows.
        import live_mode
        said = [live_mode.in_short(name, args) for name, args in (
            ("click", {"name": "Save"}), ("click", {"name": "a.txt", "double": True}), ("keyboard", {"steps": [{"keys": "ctrl+s"}, {"text": "hi", "enter": True}]}), ("open_app", {"name": "Paint"}), ("switch_window", {"name": "Word"}),
            ("scroll", {"direction": "down"}), ("press_keys", {"keys": "alt+left"}), ("click_several", {"clicks": [{"name": "One"}, {"name": "Two"}]}), ("open_url", {"url": "https://example.com/"}), ("close_windows", {"name": "Paint"}))]
        self.assertEqual([step for part in self.steps("; ".join(said))["parts"] for step in part["steps"]],
                         ["Clicked Save", "Double-clicked a.txt", "Pressed Ctrl + S, typed “hi”, then Enter", "Opened Paint", "Went to Word", "Scrolled down", "Pressed Alt + Left", "Clicked One, Two", "Opened example.com", "Closed Paint"])


@unittest.skipUnless(shutil.which("node"), "needs node")
class TheTwoPages(unittest.TestCase):
    """The window asks, the island works (pages.ts)."""

    @classmethod
    def setUpClass(cls):
        cls.got = node("two_pages.mjs", "lib/jarvis/pages.ts")

    def test_the_window_comes_along_only_once_it_was_agreed_to(self):
        self.assertEqual((self.got["before"], self.got["agreed"]), ([False, []], [True, ["window start"]]))

    def test_an_island_that_starts_later_is_found(self):
        # The window asked before anybody was there, and stayed at "Starting".
        self.assertTrue(self.got["agreed"][0])

    def test_a_request_and_an_undo_go_to_the_island_and_the_window_makes_room(self):
        self.assertEqual(self.got["taken"], [True, True, [["ask", "Write it down", None], ["ask", "Undo: it", 7]], ["window away", "window away"]])

    def test_nothing_is_taken_while_it_is_busy(self):
        for when in ("working", "listening", "card"):
            self.assertEqual(self.got[when], [False, False, [], []], when)

    def test_voice_and_stop(self):
        self.assertEqual(self.got["pressed"], [["voice"], ["stop"]])


class WhatItAsksFor(unittest.TestCase):
    def test_the_backend_knows_everything_the_pages_ask_for(self):
        asked = {name for code in pages().values() for name in re.findall(r"\blibrary(?:<[^(]*>)?\('([a-z_]+)'", code)}
        handled = text("backend/library.py") + text("backend/remote.py")
        handled = set(re.findall(r'action == "([a-z_]+)"', handled)) | {name for names in re.findall(r"action in \(([^)]*)\)", handled) for name in re.findall(r'"([a-z_]+)"', names)}
        self.assertGreater(len(asked), 25)
        self.assertEqual(asked - handled, set())

    def test_the_launcher_knows_everything_the_pages_tell_it(self):
        known = text("backend/Launcher.cs") + text("backend/ApprovalKeys.cs")
        said = {words.strip() for code in pages().values() for call in re.findall(r"postToLauncher\((.*)", code) for words in re.findall(r"['`]([a-z]+(?: [a-z?-]+)*) ?['`]", re.sub(r"\$\{[^}]*\}", "", call))}
        self.assertLessEqual({"window away", "window start", "window allowed", "quit", "recordings ?", "keys wanted on", "keys approval voice"}, said)
        for words in said:
            first = words.split(" ")[0]
            self.assertTrue(f'"{first} ' in known or f'"{first}"' in known, f"nobody hears '{words}'")

    def test_every_choice_can_be_kept(self):
        # A name or value that set_prefs doesn't take was a switch that forgot itself.
        names = {name for code in pages().values() for name in re.findall(r"(?:prefValue|usePref|savePref|setPref|pref)\(\s*'(urpal-[a-z-]+)'", code)}
        names |= set(re.findall(r"= '(urpal-(?:window|voice-key|voice-yes|share-less|cursor|fast-look|fullscreen|summon)[a-z-]*)'", "\n".join(pages().values())))
        self.assertLessEqual({"urpal-window", "urpal-voice-key"}, names)
        for name in names:
            self.assertRegex(name, library.PREF_NAME)
        for value in ("on", "off", "3.77", "6.75", "shifter", "sunset", ""):
            self.assertTrue(library.PREF_VALUE.fullmatch(value), value)

    def test_the_switches_the_backend_reads_are_the_ones_the_window_sets(self):
        code = "\n".join(pages().values())
        for name in ("urpal-voice-yes", "urpal-share-less"):
            self.assertIn(name, code)
            self.assertIn(name, text("backend/library.py"))
        self.assertEqual((library.takes_a_spoken_yes(), library.shares_less()), (True, False))  # as it was before there was a switch


class ItsOwnWindow(unittest.TestCase):
    def test_it_starts_with_urpal_and_never_takes_the_keyboard(self):
        window = text("backend/MainWindow.cs")
        begin = window[window.index("public void Begin()"):window.index("public void Open()")]
        self.assertIn("ShowWindow(Handle, 7)", begin)  # minimized, without the focus
        self.assertNotRegex(re.sub(r"//[^\n]*", "", begin), r"\bShow\(\)|Activate\(\)|TopMost")
        self.assertNotIn("TopMost = true", window)  # an ordinary window, not one that lies over everything

    def test_closing_it_only_puts_it_away(self):
        self.assertIn("if (e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; Hide(); }", text("backend/MainWindow.cs"))

    def test_the_icon_by_the_clock_opens_it_once_the_sharing_was_agreed_to(self):
        launcher = text("backend/Launcher.cs")
        self.assertIn("Action openMain = delegate { if (main.Allowed) main.Open(); else open(); };", launcher)
        self.assertIn("if (e.Button == MouseButtons.Left) openMain();", launcher)
        self.assertIn('Items.Add("Open urPal", null, delegate { openMain(); })', launcher)

    def test_it_makes_way_for_a_click_and_is_in_no_picture(self):
        window, launcher = text("backend/MainWindow.cs"), text("backend/Launcher.cs")
        self.assertIn("message.Msg != IslandWindow.MakeWay", window)
        self.assertIn("main.Unseen(unseen && !recorded.Checked);", launcher)

    def test_opening_it_brings_it_up_again_after_it_made_way(self):
        # Found on the real screen: it lay behind the others, and a click on the icon by the clock did nothing.
        window = text("backend/MainWindow.cs")
        opens = window[window.index("public void Open()"):window.index("public void Away()")]
        self.assertLess(opens.index("BringToFront();"), opens.index("Activate();"))

    def test_opened_from_the_taskbar_it_isnt_empty(self):
        # Real: started minimized and opened with its button in the taskbar, the window stayed black. Only Open had shown the page.
        window = text("backend/MainWindow.cs")
        resized = window[window.index("protected override void OnResize("):window.index("protected override void OnFormClosing(")]
        self.assertIn("if (Opened()) BeginInvoke(new Action(delegate { if (Opened()) Open(); }));", resized)
        self.assertIn("!Visible && WindowState != FormWindowState.Minimized && IsWindowVisible(Handle)", resized)

    def test_only_urpals_own_page_is_shown_and_listened_to(self):
        window = text("backend/MainWindow.cs")
        for guard in ("if (!Ours(goes.Uri)) goes.Cancel = true;", "asks.Handled = true;", "if (Ours(message.Source) && Said != null)"):
            self.assertIn(guard, window)

    def test_everything_the_compiler_that_windows_has_can_read(self):
        # csc 4.0.30319, which every PC has, knows C# 5 and no more.
        for path in sorted((REPO / "backend").glob("*.cs")):
            code = re.sub(r'@"(?:[^"]|"")*"|"(?:\\.|[^"\\\n])*"|//[^\n]*', '""', path.read_text(encoding="utf-8"))
            for new in (r'\$"', r"\?\.", r"\?\[", r"\bnameof\(", r"=> [^{\n]*;\s*$(?<=\)\s=>.{0,0})", r"\bout var\b"):
                self.assertIsNone(re.search(new, code, re.M), f"{path.name}: {new}")

    def test_every_source_file_is_in_the_way_to_build_it(self):
        line = re.search(r"csc /target:winexe.*?(?:\n\s*\n|```)", text("BUILDING.md"), re.S).group(0)
        for path in (REPO / "backend").glob("*.cs"):
            self.assertIn(f"backend\\{path.name}", line)

    def test_the_island_still_opens_what_it_did(self):
        # "keep the island as it is": its three dots don't open the window.
        for name, code in pages().items():
            if name.startswith("components/jarvis/"):
                self.assertNotIn("window.html", code, name)
                self.assertNotIn("window start", code, name)


if __name__ == "__main__":
    unittest.main()
