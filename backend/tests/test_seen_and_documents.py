"""Files open in their app (real .docx, no fake binary formats), and nothing is reported about a page or app
urPal opened but never looked at."""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import documents
import file_changes


def call(tool, **args):
    return {"candidates": [{"content": {"parts": [{"functionCall": {"name": tool, "args": args}}]}}]}


def say(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]}


REPORT = "# urPal Launch Stats\n\n## GitHub\n- Stars: **2**\n- Forks: 0\n\nChecked today & it's <fine>."


class RealDocuments(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def test_docx_is_a_real_word_file(self):
        path = documents.write(self.folder / "report.docx", REPORT)
        self.assertTrue(zipfile.is_zipfile(path))
        with zipfile.ZipFile(path) as package:
            self.assertIn("word/document.xml", package.namelist())
            self.assertIn("[Content_Types].xml", package.namelist())
            xml = package.read("word/document.xml").decode()
        self.assertIn('w:val="Title"', xml)
        self.assertIn('w:val="Heading2"', xml)
        self.assertIn("<w:b/>", xml)
        self.assertEqual(documents.read_back(path), documents.as_saved("report.docx", REPORT))
        self.assertIn("• Stars: 2", documents.read_back(path))
        self.assertIn("&amp; it's &lt;fine&gt;", xml)

    def test_other_binary_formats_are_refused_with_a_format_that_works(self):
        for name, better in (("stats.xlsx", ".csv"), ("report.pdf", ".docx"), ("deck.pptx", ".docx"),
                             ("photo.png", None)):
            with self.assertRaises(documents.Unsupported) as refused:
                documents.check(name)
            if better:
                self.assertIn(better, str(refused.exception))

    def test_text_formats_stay_text(self):
        for name in ("notes.txt", "list.md", "data.csv", "page.html", "script.py"):
            documents.check(name)
            path = documents.write(self.folder / name, "a,b\n1,2")
            self.assertEqual(path.read_text(encoding="utf-8"), "a,b\n1,2")

    def test_create_file_makes_a_word_file_word_can_open(self):
        with patch.object(agent.Path, "home", return_value=self.folder), \
             patch.object(agent.file_changes, "HOME", self.folder), \
             patch.object(agent.os, "startfile", create=True), \
             patch.object(agent.subprocess, "Popen"), \
             patch.object(agent.answer_memory, "record_action"):
            result = agent.create_file("urPal-Stats-Report.docx", REPORT, "default", lambda *a, **k: None, "make a word")
            refused = agent.create_file("stats.xlsx", "a,b", "default", lambda *a, **k: None, "make a sheet")
        self.assertTrue(result["ok"], result)
        self.assertTrue(zipfile.is_zipfile(result["path"]))
        self.assertFalse(refused["ok"])
        self.assertIn(".csv", refused["error"])
        self.assertFalse((self.folder / "Documents" / "urPal" / "Made" / "stats.xlsx").exists())
        self.assertEqual(Path(result["path"]).parent, self.folder / "Documents" / "urPal" / "Made")

    def test_approved_file_changes_make_real_word_files_too(self):
        target = self.folder / "Documents" / "plan.docx"
        with patch.object(file_changes, "HOME", self.folder), \
             patch.object(file_changes, "resolve", side_effect=lambda raw, root: Path(raw)):
            planned = file_changes.plan([{"action": "create", "path": str(target), "content": REPORT}], self.folder)
            results = file_changes.apply(planned)
            self.assertTrue(results[0]["ok"], results)
            self.assertTrue(zipfile.is_zipfile(target))
            with self.assertRaises(file_changes.Refused):
                file_changes.plan([{"action": "create", "path": str(self.folder / "x.xlsx"), "content": "a"}], self.folder)


class LooksBeforeReporting(unittest.TestCase):
    def setUp(self):
        agent.TASK.unseen, agent.TASK.holds = [], 0

    def test_opening_is_not_seeing(self):
        with patch.object(agent.webbrowser, "open_new_tab", return_value=True), \
             patch.object(agent.answer_memory, "record_action"):
            result = agent.open_in_browser("https://www.linkedin.com/feed/", "LinkedIn profile", lambda *a, **k: None, "x")
        self.assertIn("can't see it yet", result["note"])
        self.assertEqual([item["label"] for item in agent.TASK.unseen], ["LinkedIn profile"])

    def test_looking_or_reading_marks_a_page_seen(self):
        agent.opened("LinkedIn profile", "https://www.linkedin.com/feed/")
        agent.opened("dev.to article", "https://dev.to/sh1fuis/post")
        agent.opened("X profile", "https://x.com/someone")
        agent.mark_seen(title="Feed | LinkedIn - Google Chrome")
        self.assertEqual([i["label"] for i in agent.TASK.unseen], ["dev.to article", "X profile"])
        agent.mark_seen(url="https://dev.to/sh1fuis/post")
        self.assertEqual([i["label"] for i in agent.TASK.unseen], ["X profile"])
        agent.mark_seen(title="Someone (@someone) / X - Google Chrome")  # no word match: the newest tab
        self.assertEqual(agent.TASK.unseen, [])

    def test_report_about_unseen_pages_is_held_back(self):
        agent.opened("AlternativeTo listing", "https://alternativeto.net/software/urpal/")
        hold = agent.unseen_hold("open each website and see then make a word")
        self.assertIn("haven't looked", hold)
        self.assertIn("never say a page needs a login", hold)
        self.assertIsNone(agent.unseen_hold("open youtube"))  # just opening: nothing to report

    def test_holds_give_way_after_two(self):
        agent.opened("Product Hunt", "https://www.producthunt.com/")
        prompt = "check my stats"
        self.assertTrue(agent.unseen_hold(prompt))
        self.assertTrue(agent.unseen_hold(prompt))
        self.assertIsNone(agent.unseen_hold(prompt))

    def test_the_whole_task_looks_before_writing_the_report(self):
        """The real failure: open 2 sites, write a Word report straight away. Now the report waits for a look."""
        steps = [call("open_url", url="https://dev.to/a", label="dev.to article"),
                 call("create_file", name="report.docx", content="Stats: requires login", open_with="default"),
                 call("look_at_window", window="Chrome"),
                 call("create_file", name="report.docx", content="dev.to: 12 views", open_with="default"),
                 say("Saved the report.")]
        responses = []

        def fake_gemini(body, emit, quiet=False):
            responses.append(body)
            return steps[len(responses) - 1]
        made = []
        with patch.object(agent, "gemini", side_effect=fake_gemini), \
             patch.object(agent, "broken_links", return_value=[]), \
             patch.object(agent.webbrowser, "open_new_tab", return_value=True), \
             patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="My post - DEV Community - Google Chrome"), \
             patch.object(agent.desktop_apps, "screenshot_png", return_value=(b"png", False)), \
             patch.object(agent, "create_file", side_effect=lambda *a: made.append(a[1]) or {"ok": True}), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", return_value=""), \
             patch.object(agent, "remember"):
            agent.run("open each website and see then make a word", lambda *a, **k: None)
        self.assertEqual(made, ["dev.to: 12 views"])  # the guessed "requires login" report was never saved
        errors = [p["functionResponse"]["response"].get("error", "") for body in responses
                  for turn in body["contents"] for p in turn.get("parts", []) if "functionResponse" in p]
        self.assertTrue(any("haven't looked" in e for e in errors))

    def test_final_reply_waits_for_a_look(self):
        steps = [call("open_url", url="https://x.com/a", label="X profile"),
                 say("X engagement isn't visible without login."),
                 call("look_at_window", window="Chrome"),
                 say("Your X post has 1 like.")]
        events, count = [], []

        def fake_gemini(body, emit, quiet=False):
            count.append(1)
            return steps[len(count) - 1]
        with patch.object(agent, "gemini", side_effect=fake_gemini), \
             patch.object(agent, "broken_links", return_value=[]), \
             patch.object(agent.webbrowser, "open_new_tab", return_value=True), \
             patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="Home / X - Google Chrome"), \
             patch.object(agent.desktop_apps, "screenshot_png", return_value=(b"png", False)), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "saved_context", return_value=""), \
             patch.object(agent, "self_check", return_value=""), \
             patch.object(agent, "remember"):
            agent.run("check my x stats", lambda kind, **k: events.append((kind, k)))
        reply = [k["text"] for kind, k in events if kind == "reply"][-1]
        self.assertEqual(reply, "Your X post has 1 like.")


class SignedOutReads(unittest.TestCase):
    """read_page isn't signed in: a sign-in wall or empty app shell is not a look at the user's page."""
    def setUp(self):
        agent.TASK.unseen, agent.TASK.holds = [], 0

    def test_sign_in_walls_and_app_shells_are_spotted(self):
        long_public = "Open source assistant for Windows. " * 60
        self.assertTrue(agent.signed_out_view("https://www.linkedin.com/authwall?trk=x", "LinkedIn", long_public))
        self.assertTrue(agent.signed_out_view("https://x.com/i/flow/login", "X", long_public))
        self.assertTrue(agent.signed_out_view("https://x.com/home", "X", "JavaScript is not available."))
        self.assertTrue(agent.signed_out_view("https://site.com/a", "Sign in", "Sign in to continue " * 20))
        self.assertFalse(agent.signed_out_view("https://github.com/Sh1fuIs/urPal", "urPal", long_public))
        self.assertFalse(agent.signed_out_view("https://example.com/joinery-guide", "Joinery", long_public))

    def test_a_sign_in_wall_does_not_count_as_seeing_the_page(self):
        agent.opened("LinkedIn post", "https://www.linkedin.com/feed/")
        wall = {"ok": True, "url": "u", "title": "LinkedIn", "text": "", "signed_out": agent.SIGNED_OUT_NOTE}
        with patch.object(agent, "read_page", return_value=wall):
            result = agent.dispatch("read_page", {"url": "https://www.linkedin.com/feed/"}, lambda *a, **k: None, "x")
        self.assertIn("user IS signed in", result["signed_out"])
        self.assertEqual([i["label"] for i in agent.TASK.unseen], ["LinkedIn post"])

    def test_a_refused_fetch_points_to_the_browser(self):
        refused = agent.HTTPError("https://alternativeto.net/", 403, "Forbidden", {}, None)
        with patch.object(agent, "urlopen", side_effect=refused):
            result = agent.read_page("https://alternativeto.net/software/urpal/")
        self.assertFalse(result["ok"])
        self.assertIn("look_at_window", result["error"])


class StandaloneReplies(unittest.TestCase):
    """The user reads only the final reply, so it can't lean on a draft they never saw."""
    def test_draft_references_are_spotted(self):
        self.assertTrue(agent.leans_on_draft("The other statistics provided for LinkedIn remain accurate."))
        self.assertTrue(agent.leans_on_draft("I apologize for the previous error."))
        self.assertFalse(agent.leans_on_draft("GitHub: 2 stars, 0 forks. LinkedIn post: 340 impressions."))

    def test_diff_headers_never_reach_the_user(self):
        self.assertEqual(agent.clean_reply("@@ -0,0 +1 @@\nGitHub has 2 stars."), "GitHub has 2 stars.")

    def test_a_reply_leaning_on_a_bounced_draft_is_sent_back(self):
        steps = [call("read_page", url="https://github.com/a"), say("LinkedIn: 3 likes."),
                 say("GitHub has 2 stars. The other statistics remain accurate."),
                 say("GitHub: 2 stars. LinkedIn: 3 likes.")]
        events, bodies = [], []

        def fake_gemini(body, emit, quiet=False):
            bodies.append(body)
            return steps[len(bodies) - 1]
        checks = iter(["GitHub wasn't checked.", ""])
        with patch.object(agent, "gemini", side_effect=fake_gemini), \
             patch.object(agent, "self_check", side_effect=lambda *a: next(checks)), \
             patch.object(agent, "read_page", return_value={"ok": True, "text": "2 stars"}), \
             patch.object(agent, "HISTORY", []), \
             patch.object(agent, "saved_context", return_value=""), patch.object(agent, "remember"):
            agent.run("check stats on the sites", lambda kind, **k: events.append((kind, k)))
        reply = [k["text"] for kind, k in events if kind == "reply"][-1]
        self.assertEqual(reply, "GitHub: 2 stars. LinkedIn: 3 likes.")
        texts = [p.get("text", "") for turn in bodies[-1]["contents"] for p in turn.get("parts", [])]
        leaning = texts.index("GitHub has 2 stars. The other statistics remain accurate.")
        self.assertEqual(texts[leaning + 1], agent.STANDALONE)


if __name__ == "__main__":
    unittest.main()
