"""What a page says reaches Gemini, and what goes wrong is said: the bug list of 22 December."""
import _isolate  # noqa: F401
import json
import re
import shutil
import ssl
import subprocess
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import agent
import agents
import desktop_apps
import live_mode
import remote
import server

quiet = lambda *a, **k: None  # noqa: E731
SHOP = "Mouse shop\nAll categories\n" + "Welcome to the shop where everything for your desk is sold.\n" * 2 + \
    "Logitech M331\n₹1,299\nLogitech M185\n₹1,299\nFree delivery above 499 rupees\nAbout us"


class PageWords(unittest.TestCase):
    def task(self, text, browser=True, title="Shop"):
        task = live_mode.Task("what's the price", quiet)
        task.hwnd = 5
        for one in (patch.object(live_mode, "is_browser", side_effect=lambda h: browser), patch.object(task, "title", side_effect=lambda: self.title),
                    patch.object(live_mode.ui_tree, "document_text", side_effect=lambda h, n=8000: self.text[:n])):
            one.start()
            self.addCleanup(one.stop)
        self.text, self.title = text, title
        return task

    def test_a_new_page_gives_its_prices_with_their_names(self):
        task = self.task(SHOP)
        task.marks = [{1: {"name": "All categories"}, 2: {"name": "About us"}}]
        said = task.new_words(task.read_page())
        self.assertTrue(task.first_look)
        self.assertIn("Logitech M331\n₹1,299\nLogitech M185\n₹1,299\nFree delivery above 499 rupees", said)  # both prices, each under its own name
        self.assertNotIn("All categories", said)  # in the on_screen list already
        self.assertEqual(task.new_words(task.read_page()), "")  # once
        self.title = "Shop, page 2"
        self.text = SHOP + "\nLogitech G102\n₹1,799"
        again = task.new_words(task.read_page())
        self.assertIn("₹1,799", again)
        self.assertNotIn("Free delivery", again)  # told before in this task

    def test_a_page_that_was_still_loading_is_told_when_its_there(self):
        task = self.task("Loading")
        self.assertEqual(task.new_words(task.read_page()), "")
        self.text = SHOP
        self.assertIn("₹1,299", task.new_words(task.read_page()))

    def test_numbers_come_first_and_the_length_is_kept(self):
        page = "\n".join(f"Some words about nothing much, line {'abcdefghij'[n % 10]}{n // 10 * 'x'}" for n in range(200)) + "\nTotal\n12,480"
        said = live_mode.page_facts(page)
        self.assertIn("Total\n12,480", said)
        self.assertLessEqual(len(said), live_mode.PAGE_FACTS)

    def test_an_apps_words_come_from_its_list(self):
        task = self.task("", browser=False, title="Calculator")
        task.app_words = ((5, "Calculator"), "Standard calculator with a long history of what was worked out before\nDisplay is 0\nNothing in memory yet")
        self.assertIn("Display is 0", task.new_words(None))
        task.app_words = ((5, "Calculator"), task.app_words[1].replace("is 0", "is 1,234") + "\nIt's 10:31 PM")
        self.assertEqual(task.new_words(None), "Display is 1,234")

    def test_a_page_that_was_cut_isnt_called_whole(self):
        task = self.task("a\n\n\n   b   \n" * 2000)
        with patch.object(agent, "visible_controls", return_value=[]):
            self.assertFalse(task.words().startswith(live_mode.WHOLE_PAGE))
            self.text = "x" * (live_mode.WORDS_LENGTH - 10)
            self.assertTrue(task.words().startswith(live_mode.WHOLE_PAGE))

    def test_two_things_at_one_price_keep_their_prices(self):
        task = self.task("")
        rows = ["Mouse A", "₹1,299", "₹1,299", "Mouse B", "₹1,299"]
        with patch.object(agent, "visible_controls", return_value=[{"name": n, "kind": "text", "x": 1, "y": y} for y, n in enumerate(rows)]):
            self.assertIn("Mouse A\n₹1,299\nMouse B\n₹1,299", task.words())

    def test_a_long_link_keeps_the_numbers_at_its_end(self):
        name = "Logitech M331 Silent Plus Wireless Mouse, 2.4 GHz with USB Nano Receiver, Black 4.5 out of 5 stars ₹1,299"
        line = live_mode.list_lines([(7, {"name": name, "kind": "link", "x": 10, "y": 20})])[0]
        self.assertIn('at 10,20 (its name goes on, with 4.5, 5, ₹1,299)', line)
        self.assertNotIn("goes on", live_mode.list_lines([(7, {"name": "Short 1,299", "kind": "link", "x": 1, "y": 2})])[0])

    def test_a_price_is_found_however_its_written(self):
        for words, page in (("1299", "It costs ₹1,299 now"), ("₹1,299", "It costs ₹ 1,299 now"), ("₹1299", "₹\u00a01,299"), ("$5", "only $ 5 left"), ("a.b", "x a.b y")):
            self.assertEqual(len(live_mode.find_places(page, words)), 1, words)
        self.assertEqual(live_mode.find_places("axb 12999", "a.b"), [])

    def test_an_empty_answer_goes_back_once(self):
        task = self.task(SHOP)
        task.done.append("read the page")
        with patch.object(task, "only_looking", return_value=True):
            self.assertIn("empty", task.wordless({"reply": " "}, ""))
            self.assertEqual(task.wordless({"reply": ""}, ""), "")
            task.wordless_told = None
            self.assertEqual(task.wordless({"reply": "It's 5."}, ""), "")
        with patch.object(task, "only_looking", return_value=False):
            self.assertEqual(task.wordless({"reply": ""}, ""), "")  # something was done: "Done." says it


class SaidWhenItGoesWrong(unittest.TestCase):
    def guarded(self, error):
        def work():
            raise error
        told = []
        server.guarded(work, lambda kind, **f: told.append((kind, f.get("message", ""))))
        return told

    def test_every_crash_gives_an_answer(self):
        for error, words in ((ConnectionResetError("reset"), "cut off"), (ssl.SSLError("bad record"), "cut off"), (PermissionError("no"), "PermissionError"),
                             (AttributeError("x"), "AttributeError"), (ValueError("Say it another way."), "Say it another way.")):
            told = self.guarded(error)
            self.assertEqual([k for k, _ in told], ["error"], error)
            self.assertIn(words, told[0][1])
        self.assertEqual(self.guarded(server.IslandGone("gone")), [])  # the island hung up: nobody to tell

    def test_the_island_hanging_up_while_an_error_is_told(self):
        def gone(kind, **fields):
            raise server.IslandGone("gone")
        server.guarded(lambda: 1 / 0, gone)

    def test_a_spoken_answer_reaches_the_phone(self):
        with patch.object(remote, "broadcast") as sent:
            emit, _ = remote.tap(quiet, "(spoken)")
            emit("said", text="It's 21 degrees.")
        self.assertEqual(sent.call_args[0][0]["event"], {"type": "reply", "text": "It's 21 degrees."})

    def test_a_message_that_is_too_long_is_told_so(self):
        link = types.SimpleNamespace(phone={"id": "a"}, sent=[])
        link.send = link.sent.append
        remote.handle_message(link, {"type": "task", "prompt": "x" * 4001})
        self.assertIn("4,001 characters", link.sent[0]["message"])


class RightWindow(unittest.TestCase):
    def test_the_program_itself_comes_before_a_page_with_its_name(self):
        windows = {1: ("Notepad++ download - Google Chrome", "chrome.exe"), 2: ("notes.txt - Notepad", "notepad.exe"), 3: ("Inbox", "outlook.exe")}
        with patch.object(desktop_apps, "all_windows", return_value=list(windows)), patch.object(desktop_apps.keys, "title", side_effect=lambda h: windows[h][0]), \
             patch.object(desktop_apps.keys, "program", side_effect=lambda h: windows[h][1]):
            self.assertEqual([desktop_apps.find(q) for q in ("Notepad", "download", "inbox", "notepad.exe", "word")], [2, 1, 3, 2, None])


class Agents(unittest.TestCase):
    def test_reports_that_cant_be_joined_say_whose_they_are(self):
        crew, crew.members = agents.Crew.__new__(agents.Crew), []
        for name, shop, reply in (("Pip", "Amazon", "It's 79,900."), ("Dot", "Flipkart", "Stopped.")):
            member = agents.Member.__new__(agents.Member)
            member.name, member.part, member.reply, member.failed, member.noted = name, {"task": f"price on {shop}"}, reply, "", []
            crew.members.append(member)
        self.assertEqual(crew.unjoined(), "Pip (price on Amazon): It's 79,900.\nDot (price on Flipkart): couldn't finish this part.")

    def test_a_last_note_is_never_missed(self):
        me, other = agents.Member.__new__(agents.Member), types.SimpleNamespace(reply="", waiting=False)
        board = agents.Board()
        me.crew, me.seen, me.waited, me.name = types.SimpleNamespace(members=[me, other], board=board), 0, 0.0, "Pip"
        me.reply, me.waiting, me.say = "", True, quiet
        real = me.news

        def news():  # the other one ends between the two looks
            fresh = real()
            if not other.reply:
                board.add("Dot", "finished: 77,999")
                other.reply = "77,999"
            return fresh
        me.news = news
        with patch.object(agent, "check_stop"):
            self.assertIn("77,999", str(me.wait_for_news().get("notes_from_others")))


@unittest.skipUnless(shutil.which("node"), "needs node")
class Extension(unittest.TestCase):
    def test_a_late_job_does_nothing(self):
        source = (Path(__file__).resolve().parents[2] / "extension" / "agents.js").read_text(encoding="utf-8")
        pages = "".join(re.search(rf"(?ms)^(?:async )?function {name}\(.*?^}}", source).group() + "\n" for name in ("pagePress", "pageType"))
        script = pages + """
        globalThis.pageAt = () => { throw new Error('acted') }
        globalThis.document = { get activeElement() { throw new Error('acted') } }
        const past = Date.now() - 1000, later = Date.now() + 60000
        const tries = async by => { const out = []; for (const go of [() => pagePress(1, 1, 9, 9, 'Buy', false, by), () => pageType('x', false, false, by)]) {
          try { out.push((await go()).ok) } catch (e) { out.push(e.message) } } return out }
        Promise.all([tries(past), tries(later), tries(0)]).then(r => console.log(JSON.stringify(r)))"""
        got = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=20)
        self.assertEqual(json.loads(got.stdout or "null"), [[False, False], ["acted", "acted"], ["acted", "acted"]], got.stderr[:300])


if __name__ == "__main__":
    unittest.main()
