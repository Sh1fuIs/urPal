"""The main window's list of finished tasks (past_tasks.py): what it did, and the Undo of each.
Run: python -m unittest discover -s tests"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent  # noqa: E402
import answer_memory  # noqa: E402
import file_changes  # noqa: E402
import library  # noqa: E402
import live_mode  # noqa: E402
import past_tasks  # noqa: E402

quiet = lambda *a, **k: None  # noqa: E731


class Setup(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(answer_memory, "DATABASE", self.folder / "history.db"))
        self.enterContext(patch.object(file_changes, "HOME", self.folder))
        self.enterContext(patch.object(file_changes, "BACKUPS", self.folder / "backups"))
        self.bin = []  # nothing of a test goes into the real Recycle Bin
        self.enterContext(patch.object(file_changes, "recycle", side_effect=lambda path: (self.bin.append(Path(path).name), Path(path).unlink())))
        past_tasks.forget()
        self.addCleanup(past_tasks.forget)
        self.addCleanup(lambda: [delattr(agent.TASK, name) for name in ("back", "left", "undoes", "needed_yes", "acted") if hasattr(agent.TASK, name)])

    def keep(self, request="Write it down", answer="Done.", did="click 'a'", **what):
        past_tasks.keep(request, answer, did, **what)
        return past_tasks.listed()[0]["id"]

    def undo(self, ident):
        return next(row["undo"] for row in past_tasks.listed() if row["id"] == ident)


class TheList(Setup):
    def test_what_can_be_taken_back_has_an_undo_and_nothing_else(self):
        note = self.folder / "list.txt"
        note.write_text("milk", encoding="utf-8")
        for what, undo, again in (
            (dict(made=[str(note)]), "now", False),                        # a file it saved: urPal puts it in the Recycle Bin
            (dict(back=[{"note": "Asha likes tea"}]), "now", False),
            (dict(changed=True), "ask", False),                            # changed in an app: that app takes it back
            (dict(changed=True, needed_yes=True), "", False),              # sent, paid, deleted
            (dict(changed=True, apart=True), "", False),                   # two agents, each in its own window
            (dict(changed=True, an_undo=True), "", False),                 # an Undo that broke off
            (dict(acted=True), "", False),
            (dict(), "", True),                                            # only looked something up: nothing to take back, but it can be asked again
        ):
            with self.subTest(what):
                self.keep(**what)
                row = past_tasks.listed()[0]
                self.assertEqual((row["undo"], row["again"], row["undone"]), (undo, again, False))

    def test_newest_first_and_found_by_its_words(self):
        for request, answer in (("Find a lemon cake", "Here's one."), ("Plan Saturday", "At five."), ("Write to Priya", "Written.")):
            self.keep(request, answer, did="[in Calendar] click 'Save'")
        self.assertEqual([row["request"] for row in past_tasks.listed()], ["Write to Priya", "Plan Saturday", "Find a lemon cake"])
        self.assertEqual([row["request"] for row in past_tasks.listed("five plan")], ["Plan Saturday"])  # any order, request and answer
        self.assertEqual(len(past_tasks.listed("calendar")), 3)  # what it did counts too
        self.assertEqual(past_tasks.listed("nothing like it"), [])
        self.assertEqual(past_tasks.listed("100%_'"), [])  # its signs are only signs

    def test_only_the_last_ones_are_taken_back_on_the_screen(self):
        # An older change has others on top of it by now, and another window in front.
        first = self.keep(changed=True)
        for _ in range(past_tasks.LATELY.maxlen - 1):
            self.keep(changed=True)
        self.assertEqual(self.undo(first), "ask")
        self.keep("What's the weather?", changed=False)
        self.assertEqual(self.undo(first), "ask")  # one that changed nothing doesn't push it out
        self.keep(changed=True)
        self.assertEqual(self.undo(first), "")
        past_tasks.forget()  # urPal was started again
        self.assertEqual({row["undo"] for row in past_tasks.listed()}, {""})

    def test_an_undo_is_there_only_as_long_as_its_backup(self):
        ident = self.keep(back=[{"note": "a"}])
        self.assertEqual(self.undo(ident), "now")
        with patch.object(past_tasks.time, "time", return_value=time.time() + past_tasks.FRESH + 5):
            self.assertEqual(self.undo(ident), "")
            self.assertFalse(past_tasks.take_back(ident)["ok"])
        self.assertLess(past_tasks.FRESH, file_changes.BACKUP_DAYS * 24 * 3600)

    def test_a_request_whose_words_nobody_has_is_told_by_its_answer(self):
        self.keep("(spoken)", "The title is bold.")
        row = past_tasks.listed()[0]
        self.assertEqual((row["request"], row["answer"], row["again"]), ("", "The title is bold.", False))  # and there's nothing to ask again
        self.assertLessEqual({live_mode.VOICE_PROMPT, live_mode.UNWRITTEN}, past_tasks.SPOKEN)

    def test_the_oldest_go(self):
        with patch.object(past_tasks, "KEPT", 3):
            for n in range(5):
                self.keep(f"task {n}", window=n + 1)
        self.assertEqual([row["request"] for row in past_tasks.listed()], ["task 4", "task 3", "task 2"])
        self.assertLessEqual(len(past_tasks.WINDOWS), 3)

    def test_a_list_that_cant_be_written_ends_no_task(self):
        with patch.object(answer_memory, "keep_task", side_effect=OSError("the disk is full")), patch.object(agent, "log_line") as log:
            past_tasks.keep("a", "b", "")
        self.assertIn("isn't in the list", log.call_args.args[0])


class TakenBack(Setup):
    def changes(self, *changes):
        """Files that a task changed, through the code that does it in the app."""
        planned = file_changes.plan(list(changes), self.folder / "nowhere")
        return file_changes.apply(planned)

    def test_files_are_as_before(self):
        old, gone = self.folder / "plan.txt", self.folder / "old.txt"
        old.write_text("at five", encoding="utf-8")
        gone.write_text("keep me", encoding="utf-8")
        results = self.changes({"action": "create", "path": str(self.folder / "new.txt"), "content": "hello"},
                               {"action": "edit", "path": str(old), "content": "at six"},
                               {"action": "delete", "path": str(gone)})
        self.assertEqual([r["ok"] for r in results], [True] * 3, results)
        self.assertEqual((old.read_text(encoding="utf-8"), gone.exists()), ("at six", False))
        self.bin.clear()
        ident = self.keep(back=[{"files": results}])
        came = past_tasks.take_back(ident)
        self.assertEqual(came, {"ok": True, "said": "new.txt is in the Recycle Bin. old.txt and plan.txt are as before."})
        self.assertEqual((old.read_text(encoding="utf-8"), gone.read_text(encoding="utf-8"), self.bin), ("at five", "keep me", ["new.txt"]))
        row = past_tasks.listed()[0]
        self.assertEqual((row["undo"], row["undone"]), ("", True))
        self.assertEqual(past_tasks.take_back(ident), {"ok": False, "said": "That can't be undone any more."})  # pressed twice

    def test_newer_work_is_never_thrown_away(self):
        made = self.folder / "list.txt"
        made.write_text("milk", encoding="utf-8")
        ident = self.keep(made=[str(made)])
        made.write_text("milk, and what I added myself", encoding="utf-8")
        self.assertEqual(past_tasks.take_back(ident), {"ok": False, "said": "list.txt stayed as it is: it was changed since."})
        self.assertTrue(made.exists())
        self.assertEqual(self.undo(ident), "now")  # still there, for when they put it back

    def test_one_in_use_says_what_to_do(self):
        made = self.folder / "list.txt"
        made.write_text("milk", encoding="utf-8")
        ident = self.keep(made=[str(made)])
        with patch.object(file_changes, "recycle", side_effect=OSError(32, "in use")):
            came = past_tasks.take_back(ident)
        self.assertEqual(came, {"ok": False, "said": "list.txt stayed as it is: something has it open. Close it there and press Undo again."})
        self.assertTrue(past_tasks.take_back(ident)["ok"])

    def test_a_name_that_is_taken_again_is_left_alone(self):
        gone = self.folder / "old.txt"
        gone.write_text("first", encoding="utf-8")
        ident = self.keep(back=[{"files": self.changes({"action": "delete", "path": str(gone)})}])
        gone.write_text("second", encoding="utf-8")
        self.assertEqual(past_tasks.take_back(ident), {"ok": False, "said": "old.txt stayed as it is: another file has that name now."})
        self.assertEqual(gone.read_text(encoding="utf-8"), "second")

    def test_notes_and_people(self):
        answer_memory.add_memory("Asha likes tea")
        answer_memory.remember_contact("whatsapp", "priya", "15550100999")
        ident = self.keep(back=[{"note": "Asha likes tea"}, {"forgot": "Home is in Boston"}, {"contact": ["whatsapp", "priya", "15550100123"]}, {"contact": ["gmail", "mia", ""]}])
        answer_memory.remember_contact("gmail", "mia", "mia@example.com")
        self.assertEqual(past_tasks.take_back(ident), {"ok": True, "said": "Undone."})
        self.assertEqual([m["note"] for m in answer_memory.memories()], ["Home is in Boston"])
        self.assertEqual((answer_memory.contact("whatsapp", "priya"), answer_memory.contact("gmail", "mia")), ("15550100123", ""))

    def test_a_file_that_cant_be_looked_at_gets_no_undo(self):
        big = self.folder / "film.mp4"
        big.write_bytes(b"12345")
        with patch.object(past_tasks, "LARGEST", 4):
            self.assertIsNone(past_tasks.new_file(big))
        self.assertIsNone(past_tasks.new_file(self.folder / "moved away.txt"))
        self.assertIsNone(past_tasks.new_file(self.folder))

    def test_many_files_are_told_in_a_few_words(self):
        self.assertEqual([past_tasks.names(paths) for paths in (["C:/a.txt"], ["C:/a.txt", "b.txt"], ["a", "b", "c"], ["a", "b", "c", "d", "e"])],
                         ["a.txt", "a.txt and b.txt", "a, b and c", "a, b and 3 more"])

    def test_what_gemini_is_told_for_one_on_the_screen(self):
        ident = self.keep('Make the "title" bold\nplease', "The title is bold now.", "[in Trip plan - Word] click 'Bold'", changed=True)
        said = past_tasks.told(ident)
        for part in (r'They had asked: "Make the \"title\" bold please"', 'You had answered: "The title is bold now."', "click 'Bold'", "nothing else", "ctrl+y", "undone: true"):
            self.assertIn(part, said)
        self.assertEqual(past_tasks.told(self.keep(changed=True, needed_yes=True)), "")
        self.assertEqual((past_tasks.told(None), past_tasks.told(999)), ("", ""))


class WrittenDown(Setup):
    """agent.write_down: what goes from a task into the list."""

    def task(self, prompt="Make the title bold", left=None, **task):
        agent.new_task(prompt)
        agent.TASK.left = (lambda: {"changed": True, "worked": True, "window": 77, **left}) if left is not None else None
        agent.TASK.undoes = task.pop("undoes", None)
        for name, value in task.items():
            setattr(agent.TASK, name, value)
        agent.write_down(prompt, "The title is bold.", "click 'Bold'")
        return past_tasks.listed()

    def test_a_task_and_the_window_it_was_in(self):
        row = self.task(left={})[0]
        self.assertEqual((row["request"], row["answer"], row["did"], row["undo"]), ("Make the title bold", "The title is bold.", "click 'Bold'", "ask"))
        self.assertEqual(past_tasks.WINDOWS, {row["id"]: 77})

    def test_what_needed_a_yes_has_no_undo(self):
        self.assertEqual(self.task(left={}, needed_yes=True)[0]["undo"], "")

    def test_the_next_task_begins_with_nothing_to_take_back(self):
        agent.new_task("one")
        agent.can_take_back(note="a")
        agent.TASK.needed_yes = True
        self.assertEqual(agent.TASK.back, [{"note": "a"}])
        agent.next_request()  # spoken, in the same conversation
        self.assertEqual((agent.TASK.back, agent.TASK.needed_yes), ([], False))
        agent.can_take_back(note="b")
        agent.new_task("two")
        self.assertEqual((agent.TASK.back, agent.TASK.needed_yes), ([], False))

    def test_an_undo_that_worked_marks_its_task_and_is_none_of_its_own(self):
        ident = self.task(left={})[0]["id"]
        rows = self.task("Undo: Make the title bold", left={}, undoes=ident)
        self.assertEqual([(row["id"], row["undone"], row["undo"]) for row in rows], [(ident, True, "")])

    def test_an_undo_that_didnt_is_told_and_can_be_pressed_again(self):
        ident = self.task(left={})[0]["id"]
        rows = self.task("Undo: Make the title bold", left={"worked": False}, undoes=ident)
        self.assertEqual([(row["request"], row["undo"], row["again"]) for row in rows], [("Undo: Make the title bold", "", False), ("Make the title bold", "ask", False)])

    def test_thanks_is_no_task(self):
        self.assertEqual(self.task("thanks"), [])

    def test_a_yes_on_a_card_is_remembered(self):
        for pressed in (False, True):
            agent.new_task("delete it")
            emit = lambda kind, pressed=pressed, **card: agent.decide(card["id"], "run" if pressed else "cancel") if kind == "approval" else None  # noqa: E731
            self.assertEqual(agent.ask_approval("delete", "Delete it", "a.txt", "It's gone then.", emit), pressed)
            self.assertEqual(agent.TASK.needed_yes, pressed)

    def test_changed_files_can_be_put_back(self):
        agent.new_task("write a list")
        with patch.object(agent, "ask_approval", return_value=True):
            came = agent.change_files([{"action": "create", "path": str(self.folder / "list.txt"), "content": "milk"}], "A list.", quiet, "write a list")
        self.assertTrue(came["ok"], came)
        agent.TASK.left = None
        agent.write_down("write a list", "It's there.", "")
        row = past_tasks.listed()[0]
        self.assertEqual(row["undo"], "now")
        self.assertEqual(library.handle({"action": "undo_task", "id": row["id"]}), (200, {"ok": True, "said": "list.txt is in the Recycle Bin."}))
        self.assertEqual(self.bin, ["list.txt"])

    def test_a_contact_it_saved_can_be_taken_away(self):
        agent.new_task("message Priya")
        with patch.object(agent, "ask_approval", return_value=True):
            agent.save_contact("whatsapp", "Priya", "+1 555 0100 123", quiet, "x")
        self.assertEqual(agent.TASK.back, [{"contact": ["whatsapp", "Priya", ""]}])


class WhatATaskLeaves(Setup):
    """live_mode.Task.what_it_left"""

    def task(self, **now):
        task = live_mode.Task.__new__(live_mode.Task)
        task.done, task.hwnd, task.did_it = [], 5, True
        task.story_of, task.story_began = task.done, time.time()
        task.changed_in = task.done
        for name, value in now.items():
            setattr(task, name, value)
        return task

    def file(self, name, text="x"):
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_new_files_and_not_the_ones_from_before(self):
        before, new, notepad = self.file("before.txt"), self.file("new.docx"), self.file("list.txt")
        task = self.task(was_there={before, new, notepad[:-4], str(self.folder / "renamed since.txt")}, files_before=frozenset({before}))
        self.assertEqual(task.what_it_left(), {"changed": True, "apart": False, "made": [notepad, new], "back": [], "window": 5, "worked": True})

    def test_one_it_was_saved_over_is_the_users(self):
        old = self.file("report.docx")
        task = self.task(was_there={old})
        with patch.object(live_mode.os.path, "getctime", return_value=task.story_began - 3600):
            self.assertEqual(task.what_it_left()["made"], [])

    def test_the_files_of_the_task_before_are_not_this_ones(self):
        task = self.task(was_there={self.file("new.docx")}, done=["another list"])
        left = task.what_it_left()
        self.assertEqual((left["made"], left["changed"]), ([], False))

    def test_what_was_pressed_only_for_an_answer_is_nothing_to_take_back(self):
        # "How many plates for 47 guests?": the calculator was filled in for it.
        task = self.task()
        self.assertTrue(task.what_it_left()["changed"])
        task.only_told = task.done
        self.assertFalse(task.what_it_left()["changed"])

    def test_two_agents_leave_what_each_of_them_did(self):
        part = lambda **more: {"changed": False, "made": [], "back": [], **more}  # noqa: E731
        task = self.task(changed_in=None)
        task.apart = task.done, [part(made=["C:/a.txt"]), part(changed=True, back=[{"note": "tea"}])]
        left = task.what_it_left()
        self.assertEqual((left["apart"], left["changed"], left["made"], left["back"]), (True, True, ["C:/a.txt"], [{"note": "tea"}]))
        task.apart = ["the task before"], [part(made=["C:/a.txt"])]
        self.assertEqual((task.what_it_left()["apart"], task.what_it_left()["made"]), (False, []))


class TheUndoOnTheScreen(Setup):
    """live_mode.run with the number of the task to take back."""

    def test_one_that_cant_be_taken_back_any_more_says_so_at_once(self):
        ident = self.keep(changed=True, needed_yes=True)
        finished = []
        agent.TASK.undoes = ident
        with patch.object(agent, "finish", side_effect=lambda prompt, reply, emit, **k: finished.append(reply)), patch.object(live_mode, "Live", side_effect=AssertionError("nothing is asked")):
            live_mode.run("Undo: it", quiet)
        self.assertEqual(finished, ["That can't be undone any more."])

    def test_the_number_comes_from_the_window_and_is_gone_for_the_next_task(self):
        seen = []
        with patch.object(live_mode, "run", side_effect=lambda prompt, emit, voice=False: seen.append(agent.TASK.undoes)):
            agent.run("Undo: it", quiet, fast=True, undoes=3)
            agent.run("something else", quiet, fast=True)
        self.assertEqual(seen, [3, None])


class AskedFor(Setup):
    """What the main window asks of library.py."""

    def test_the_list_and_everything_forgotten(self):
        self.keep("Find a cake", "Here's one.")
        answer_memory.add_memory("Asha likes tea")
        answer_memory.remember_contact("whatsapp", "priya", "15550100123")
        agent.log_line("TASK Find a cake")
        self.assertTrue(agent.LOG.exists())
        self.assertEqual([row["request"] for row in library.handle({"action": "tasks", "query": "cake"})[1]["tasks"]], ["Find a cake"])
        self.assertEqual(library.handle({"action": "forget_everything"}), (200, {"memories": [], "tasks": []}))
        self.assertEqual((library.handle({"action": "tasks"})[1]["tasks"], answer_memory.memories(), agent.LOG.exists()), ([], [], False))
        self.assertEqual(answer_memory.contact("whatsapp", "priya"), "15550100123")  # people stay, and the page says so

    def test_a_number_that_is_none_takes_nothing_back(self):
        for ident in (None, "1", True, -4, 1.0):
            self.assertEqual(library.handle({"action": "undo_task", "id": ident})[1]["ok"], False, ident)

    def test_only_a_folder_that_was_trusted_comes_back_without_a_card(self):
        trusted = ["C:/Users/you/Documents/Trip"]
        with patch.object(library.folders, "trusted", side_effect=lambda: list(trusted)), patch.object(library.folders, "trust", side_effect=trusted.append), \
             patch.object(library.folders, "untrust", side_effect=lambda path: (trusted.remove(path), list(trusted))[1]), patch.object(library, "UNTRUSTED", set()):
            self.assertEqual((library.handle({"action": "trust_folder", "path": "C:/"})[0], trusted), (400, ["C:/Users/you/Documents/Trip"]))
            self.assertEqual(library.handle({"action": "untrust_folder", "path": trusted[0]})[1], {"folders": []})
            self.assertEqual(library.handle({"action": "trust_folder", "path": "C:/Users/you/Documents/Trip"})[1], {"folders": ["C:/Users/you/Documents/Trip"]})


class SharingLess(Setup):
    """The switch in the main window: Gemini hears of no other window than the one a request is about."""
    OPEN = [{"title": "Trip plan - Word", "app": "WINWORD.EXE"}]

    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(agent.desktop_apps, "list_open_windows", return_value=self.OPEN))
        self.enterContext(patch.object(live_mode, "closable", return_value=[1]))
        self.enterContext(patch.object(live_mode.desktop_apps, "describe", return_value=self.OPEN[0]))

    def told(self):
        with patch.object(agent.desktop_apps, "wait_for", return_value=None), patch.object(agent, "renamed_window", return_value=None), patch.object(agent.desktop_apps, "screen_locked", return_value=False):
            return live_mode.open_names(), live_mode.apps_open(), agent.target_window("Paint", quiet)[1], agent.dispatch("list_windows", {}, quiet, "x")

    def test_off_by_itself(self):
        self.assertFalse(library.shares_less())
        names, apps, missing, windows = self.told()
        self.assertEqual((names, list(apps), missing["open_windows"], windows["windows"]), (["Word"], ["open_apps"], self.OPEN, self.OPEN))

    def test_nothing_of_the_others_goes_out(self):
        library.handle({"action": "set_prefs", "prefs": {"urpal-share-less": "on"}})
        self.assertTrue(library.shares_less())
        for told in self.told():
            self.assertNotIn("Word", str(told))
            self.assertNotIn("Trip", str(told))
        self.assertEqual(self.told()[3], {"ok": False, "error": agent.NOT_TOLD})


if __name__ == "__main__":
    unittest.main()
