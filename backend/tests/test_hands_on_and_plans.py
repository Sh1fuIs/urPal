"""Hands-on chains, one-card command plans, urPal's own folder and the Auto / Hands-on / Fast choice."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import folders
import library

quiet = lambda *a, **k: None  # noqa: E731


def control(kind, name, x, y, enabled=True):
    return {"kind": kind, "name": name, "value": "", "password": False, "enabled": enabled, "x": x, "y": y}


class UrPalFolder(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="urpal-home-"))
        self.patch = patch.object(folders.file_changes, "HOME", self.home)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_it_lives_in_documents_and_is_arranged(self):
        folder = folders.urpal_folder(make=True)
        self.assertEqual(folder, self.home / "Documents" / "urPal")
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["Downloads", "Made", "Received", "Sorted"])

    def test_commands_inside_it_are_trusted_from_the_start(self):
        made = folders.part("Made")
        self.assertEqual(folders.covering(f'Get-ChildItem "{made}"'), str(self.home / "Documents" / "urPal"))
        self.assertIsNone(folders.covering(f'Copy-Item "{self.home / "Downloads" / "a.pdf"}" "{made}"'))

    def test_only_saving_something_makes_the_folders(self):
        chat = self.home / "transfers"
        chat.mkdir()
        (chat / "History.docx").write_bytes(b"doc")
        with patch.object(agent, "whatsapp_transfers", return_value=[chat]), patch.object(agent.answer_memory, "record_action"):
            agent.chat_files("docx")
            self.assertFalse((self.home / "Documents" / "urPal").exists())
            copied = agent.chat_files("docx", copy=True)
        self.assertEqual(Path(copied["files"][0]["path"]).parent, self.home / "Documents" / "urPal" / "Received")

    def test_gemini_is_told_where_it_is(self):
        text = folders.describe_home()
        for part in ("Received", "Made", "Downloads", "Sorted", str(self.home / "Documents" / "urPal")):
            self.assertIn(part, text)


class OneCardPlans(unittest.TestCase):
    def run_plan(self, steps, approve=True, fails_at=None, extra_cards=None):
        cards, ran = [], []

        def ask(action, title, detail, explanation, emit, **kw):
            cards.append({"title": title, "detail": detail, **kw})
            return approve if extra_cards is None or len(cards) == 1 else extra_cards.pop(0)

        def run(args, emit, label, cwd=None):
            ran.append(label)
            ok = fails_at is None or len(ran) != fails_at
            return {"ok": ok, "output": "done" if ok else "boom"}
        with patch.object(agent, "ask_approval", side_effect=ask), patch.object(agent, "run_process", side_effect=run), \
             patch.object(agent.answer_memory, "record_action"), patch.object(agent.folders, "covering", return_value=None):
            result = agent.run_plan(steps, "Tidy the school files", quiet, "tidy")
        return result, cards, ran

    STEPS = [{"command": r'New-Item -ItemType Directory "C:\Users\me\Documents\School"', "explanation": "Make a School folder"},
             {"command": r'Copy-Item "C:\Users\me\Downloads\*.docx" "C:\Users\me\Documents\School"', "explanation": "Copy the Word files"},
             {"command": r'Compress-Archive "C:\Users\me\Documents\School" "C:\Users\me\Documents\School.zip"', "explanation": "Zip it"}]

    def test_every_step_is_on_one_numbered_card_and_runs_in_order(self):
        result, cards, ran = self.run_plan(self.STEPS)
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["confirm"], "Run all")
        detail = cards[0]["detail"]
        self.assertLess(detail.index("1. Make a School folder"), detail.index("2. Copy the Word files"))
        self.assertIn("3. Zip it", detail)
        self.assertIn("Compress-Archive", detail)
        self.assertTrue(result["ok"])
        self.assertEqual(ran, ["Step 1 of 3", "Step 2 of 3", "Step 3 of 3"])

    def test_cancel_runs_nothing(self):
        result, cards, ran = self.run_plan(self.STEPS, approve=False)
        self.assertFalse(result["ok"])
        self.assertEqual(ran, [])

    def test_a_failed_step_stops_the_rest(self):
        result, _, ran = self.run_plan(self.STEPS, fails_at=2)
        self.assertFalse(result["ok"])
        self.assertEqual(len(ran), 2)
        self.assertIn("didn't run", result["note"])

    def test_a_risky_step_asks_again_on_its_own(self):
        steps = self.STEPS[:2] + [{"command": r'Remove-Item "C:\Users\me\Downloads\old.docx"', "explanation": "Delete the old copy"}]
        result, cards, ran = self.run_plan(steps, extra_cards=[False])
        self.assertEqual(len(cards), 2)
        self.assertIn("(asks again: risky)", cards[0]["detail"])
        self.assertTrue(cards[1]["always_ask"])
        self.assertEqual(len(ran), 2)  # the delete was cancelled, so it never ran
        self.assertFalse(result["ok"])

    def test_a_plan_that_only_looks_needs_no_card(self):
        home = agent.file_changes.HOME  # read-only needs the user's own folders
        looks = [{"command": f'Get-ChildItem "{home / "Downloads"}"', "explanation": "List Downloads"},
                 {"command": f'Get-ChildItem "{home / "Documents"}" | Sort-Object Length', "explanation": "List Documents"}]
        result, cards, ran = self.run_plan(looks)
        self.assertEqual(cards, [])
        self.assertEqual(len(ran), 2)

    def test_the_same_refusals_as_single_commands(self):
        fake = [{"command": "[System.Windows.Forms.SendKeys]::SendWait('hi')", "explanation": "type"}]
        self.assertFalse(self.run_plan(fake)[0]["ok"])
        self.assertFalse(self.run_plan([{"command": "dir", "explanation": "x"}] * (agent.PLAN_LIMIT + 1))[0]["ok"])

    def test_gemini_is_offered_the_tool(self):
        self.assertIn("run_plan", [t["name"] for t in agent.TOOLS])


class FindingByName(unittest.TestCase):
    EXPLORER = [control("treeitem", "Downloads", 80, 300), control("listitem", "Downloads", 400, 200),
                control("listitem", "History.docx", 400, 260), control("text", "History.docx", 410, 260),
                control("button", "Delete", 300, 60, enabled=False), control("listitem", "Notes", 400, 320),
                control("listitem", "Notes", 400, 380)]

    def test_an_exact_name_wins_and_the_extension_is_optional(self):
        item, _ = agent.find_named(self.EXPLORER, "History")
        self.assertEqual((item["kind"], item["name"]), ("listitem", "History.docx"))

    def test_different_kinds_with_one_name_pick_the_likelier_one(self):
        item, _ = agent.find_named(self.EXPLORER, "downloads")
        self.assertEqual(item["kind"], "treeitem")

    def test_two_of_the_same_kind_are_never_guessed(self):
        self.assertEqual(agent.find_named(self.EXPLORER, "Notes"), (None, "several"))

    def test_a_name_that_only_contains_it_is_never_clicked(self):
        items = [control("treeitem", "urPal demo", 80, 600), control("treeitem", "Downloads (pinned)", 80, 380),
                 control("treeitem", "Start of Quick Access - Desktop (pinned)", 80, 280)]
        self.assertEqual(agent.find_named(items, "urPal"), (None, "missing"))
        self.assertEqual(agent.find_named(items, "Downloads")[0]["y"], 380)  # "(pinned)" is only a note
        self.assertEqual(agent.find_named(items, "Desktop")[0]["y"], 280)
        self.assertEqual(agent.not_found("urPal", "missing", items)["close_names"], ['treeitem "urPal demo"'])

    def test_the_plain_name_beats_a_decorated_one(self):
        items = [control("treeitem", "Downloads (pinned)", 80, 380), control("treeitem", "Downloads", 80, 700)]
        self.assertEqual(agent.find_named(items, "Downloads")[0]["y"], 700)

    def test_missing_and_greyed_out(self):
        self.assertEqual(agent.find_named(self.EXPLORER, "Pictures"), (None, "missing"))
        self.assertEqual(agent.find_named(self.EXPLORER, "Delete"), (None, "disabled"))


class HandsOnChains(unittest.TestCase):
    def setUp(self):
        agent.TASK.streak, agent.TASK.more_after = ("", 0), False

    def chain(self, steps, screens):
        clicks, more = [], []

        def click(query, x, y, target, double, emit, prompt):
            clicks.append((target, x, y, double))
            more.append(agent.TASK.more_after)
            agent.clicking_streak("click", "File Explorer", "explorer.exe")
            return {"ok": True}
        screens = iter(screens)
        with patch.object(agent, "target_window", return_value=(5, None)), \
             patch.object(agent, "visible_controls", side_effect=lambda h: next(screens)), \
             patch.object(agent, "click_in_window", side_effect=click), patch.object(agent.time, "sleep"), \
             patch.object(agent.desktop_apps, "describe", return_value={"title": "Downloads - File Explorer"}):
            result = agent.hands_on("File Explorer", steps, quiet, "open history")
        return result, clicks, more

    def test_a_chain_clicks_each_named_thing_and_opens_files_with_a_double_click(self):
        home = [control("treeitem", "Downloads", 80, 300)]
        downloads = [control("listitem", "History.docx", 400, 260)]
        result, clicks, more = self.chain([{"do": "click", "name": "Downloads"}, {"do": "open", "name": "History.docx"}],
                                          [home, downloads])
        self.assertTrue(result["ok"], result)
        self.assertEqual(clicks, [("Downloads", 80, 300, False), ("History.docx", 400, 260, True)])
        self.assertEqual(more, [True, False])  # one picture, after the last step
        self.assertEqual(agent.TASK.streak[1], 1)  # the whole chain counts as one move
        self.assertEqual(result["window_now"], "Downloads - File Explorer")

    def test_a_name_that_never_shows_stops_the_chain_and_says_what_is_there(self):
        home = [control("treeitem", "Downloads", 80, 300)]
        screens = [home] + [[control("listitem", "Economics.docx", 400, 260)]] * 40
        with patch.object(agent.time, "time", side_effect=[0, 0] + [100] * 50):
            result, clicks, _ = self.chain([{"do": "click", "name": "Downloads"}, {"do": "open", "name": "History.docx"}],
                                           screens)
        self.assertFalse(result["ok"])
        self.assertEqual(result["stopped_at"], "step 2 of 2")
        self.assertIn('listitem "Economics.docx"', result["on_screen"])
        self.assertEqual(len(clicks), 1)

    def test_a_file_further_down_a_long_list_is_scrolled_to(self):
        top = [control("listitem", n, 400, 100 + 30 * k) for k, n in enumerate(("Arduino", "autoanswer", "auto-app"))]
        lower = [control("listitem", n, 400, 100 + 30 * k) for k, n in enumerate(("notes", "urPal", "Zoom"))]
        with patch.object(agent.desktop_apps, "scroll", return_value={"ok": True}) as wheel, \
             patch.object(agent.time, "time", side_effect=[0, 0, 0.5, 2, 2] + [3] * 20):
            result, clicks, _ = self.chain([{"do": "open", "name": "urPal"}], [top, top, top, lower])
        self.assertTrue(result["ok"], result)
        self.assertEqual(wheel.call_count, 1)
        self.assertEqual(clicks, [("urPal", 400, 130, True)])

    def test_scrolling_stops_at_the_end_of_the_list(self):
        rows = [control("listitem", "Arduino", 400, 100)]
        with patch.object(agent.desktop_apps, "scroll", return_value={"ok": True}) as wheel, \
             patch.object(agent.time, "time", side_effect=[0, 0, 0.5, 2, 2] + [3] * 20):
            result, clicks, _ = self.chain([{"do": "open", "name": "urPal"}], [rows] * 10)
        self.assertFalse(result["ok"])
        self.assertEqual(wheel.call_count, 1)  # the list didn't move, so it's at its end
        self.assertEqual(clicks, [])

    def test_an_app_that_lists_nothing_is_sent_to_screenshots(self):
        with patch.object(agent.time, "time", side_effect=[0] + [100] * 10):
            result, clicks, _ = self.chain([{"do": "click", "name": "Send"}], [[]] * 10)
        self.assertIn("look_at_window", result["error"])
        self.assertEqual(clicks, [])

    def test_gemini_is_offered_the_tool(self):
        self.assertIn("hands_on", [t["name"] for t in agent.TOOLS])
        self.assertIn("hands_on", agent.BATCHABLE)


class WorkStyle(unittest.TestCase):
    def test_auto_reads_the_request(self):
        self.assertEqual(agent.style_hint("show me how to turn on bluetooth", "auto")[0], "hands")
        self.assertEqual(agent.style_hint("rename all the photos in Downloads", "auto")[0], "commands")
        self.assertEqual(agent.style_hint("zip my school folder", "auto")[0], "commands")
        self.assertEqual(agent.style_hint("open my history doc", "auto"), (None, ""))
        self.assertEqual(agent.style_hint("open my history doc", "auto", full_screen=True)[0], "commands")

    def test_a_fixed_choice_is_kept(self):
        self.assertEqual(agent.style_hint("rename all the photos", "hands"), (None, ""))
        with patch.object(agent.answer_memory, "setting", return_value="hands"):
            self.assertIn("Hands-on", agent.work_style_note("rename all the photos"))
        with patch.object(agent.answer_memory, "setting", return_value="nonsense"):
            self.assertEqual(agent.work_style(), "auto")

    def test_settings_save_it(self):
        self.assertEqual(library.handle({"action": "set_work_style", "style": "fast"}), (200, {"style": "fast"}))
        self.assertEqual(agent.work_style(), "fast")
        self.assertEqual(library.handle({"action": "set_work_style", "style": "x"})[0], 400)
        library.handle({"action": "set_work_style", "style": "auto"})

if __name__ == "__main__":
    unittest.main()
