"""Opt-in live checks. Uses real /chat and /answer, Gemini, and YouTube.
Captures browser launches and uses an isolated answer store. No messages are delivered.
Run directly with the Jarvis Python runtime.
"""
import json
import re
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class LivePrompts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(server.answer_memory, "DATABASE", Path(temp.name) / "memory.sqlite3"))
        self.enterContext(patch.object(server.discord_dm, "TOKEN_FILE", Path(temp.name) / "absent.bot"))
        self.browser = self.enterContext(patch("webbrowser.open_new_tab", return_value=True))
        video = server.planner.youtube_video
        self.lookup = self.enterContext(patch.object(video, "lookup", wraps=video.lookup))
        self.gemini = self.enterContext(patch.object(server, "gemini", wraps=server.gemini))
        self.enterContext(patch.object(server.Handler, "log_message"))
        http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.addCleanup(http.server_close)
        threading.Thread(target=http.serve_forever, kwargs={"poll_interval": .05}, daemon=True).start()
        self.addCleanup(http.shutdown)
        self.origin = f"http://127.0.0.1:{http.server_port}"

    def post(self, path, payload):
        request = Request(self.origin + path, data=json.dumps(payload).encode(), headers={
            "Origin": self.origin, "Content-Type": "application/json"})
        with build_opener(ProxyHandler({})).open(request, timeout=120) as response:
            self.events = [json.loads(row) for row in response if row.strip()]
        self.assertEqual(self.events[-1]["type"], "done", self.events)

    def ask(self, prompt):
        print("\n" + prompt, flush=True)
        self.post("/chat", {"prompt": prompt})
        self.assertTrue(any(call.args[0] == server.planner.COLLECT for call in self.gemini.call_args_list))

    def answer(self, contains, value):
        fixes = [event["help"].get("fix", {}) for event in self.events if "help" in event]
        found = next((fix for fix in fixes if fix.get("kind") == "clarify" and contains.lower() in fix["question"].lower()), None)
        self.assertIsNotNone(found, self.events)
        self.post("/answer", {"id": found["id"], "answer": value})

    def urls(self):
        return [urlsplit(call.args[0]) for call in self.browser.call_args_list]

    def watch(self):
        self.assertEqual(self.urls()[0].path, "/watch", self.events)
        self.assertEqual(parse_qs(self.urls()[0].query)["autoplay"], ["1"])

    def test_01_ranked_typo(self):
        self.ask("open yt and seach of thr most viwed video of todat and play it")
        self.assertEqual(self.lookup.call_args.args[0], {"sort":"views","upload_window":"today","query":""})
        self.watch()

    def test_02_ranked_topic(self):
        self.ask("On YouTube, restrict the search to cricket uploads from today. Play the one with the highest view count.")
        options = self.lookup.call_args.args[0]
        self.assertEqual((options["sort"], options["upload_window"]), ("views", "today"))
        self.assertIn("cricket", options["query"].lower())
        self.watch()

    def test_03_two_searches(self):
        self.ask("Play a jazz piano tutorial on YouTube, then search Google for beginner jazz chord progressions.")
        self.watch()
        self.assertEqual(self.urls()[1].netloc, "www.google.com")
        self.assertIn("chord",parse_qs(self.urls()[1].query)["q"][0].lower())

    def test_04_search_only(self):
        self.ask("Search YouTube for lunar eclipse photography tutorials. Show the results without playing a video.")
        self.lookup.assert_not_called()
        self.assertEqual(len(self.urls()), 1)
        self.assertEqual(self.urls()[0].path, "/results")
        self.assertIn("lunar eclipse",parse_qs(self.urls()[0].query)["search_query"][0].lower())
        self.assertNotIn("without playing",parse_qs(self.urls()[0].query)["search_query"][0].lower())

    def test_05_missing_topic(self):
        self.ask("Play a video on YouTube. Ask which topic I want before you choose one.")
        self.browser.assert_not_called()
        self.answer("", "coral reef documentaries")
        self.assertIn("coral", self.lookup.call_args.args[0]["query"].lower())
        self.watch()

    def test_06_discord_identity(self):
        self.ask("Open Gmail and then open dc and send a msg to Sky.")
        self.browser.assert_not_called()
        self.answer("","Sky's Discord ID is 123456789012345678. The message is \"The rehearsal starts at six.\"")
        setup=next(event["help"] for event in self.events if "help" in event)
        self.assertEqual(setup["fix"]["kind"], "connection")
        self.assertEqual(setup["preview"], "The rehearsal starts at six.")
        self.assertEqual([url.netloc for url in self.urls()],["mail.google.com"], self.events)

    def test_07_whatsapp_country(self):
        self.ask('Text 2025550100 on WhatsApp saying "Bring tea & biscuits", then open YouTube.')
        self.browser.assert_not_called()
        self.answer("","+1")
        self.assertEqual([url.netloc for url in self.urls()],["wa.me","www.youtube.com"])
        self.assertEqual(self.urls()[0].path,"/12025550100")
        self.assertEqual(parse_qs(self.urls()[0].query)["text"], ["Bring tea & biscuits"])

    def test_08_gmail_quoted_text(self):
        self.ask('Draft a Gmail message to sam@example.com saying "open YouTube and search for tea", then open Google.')
        self.assertEqual([url.netloc for url in self.urls()],["mail.google.com","www.google.com"], self.events)
        fields=parse_qs(self.urls()[0].query)
        self.assertEqual(fields["to"],["sam@example.com"])
        self.assertEqual(fields["body"],["open YouTube and search for tea"])

    def test_09_two_recipients(self):
        self.ask('Open dc and send a msg to River saying "See you soon" then email River on Gmail saying "Here is the agenda".')
        fixes=[event["help"]["fix"] for event in self.events if event.get("help", {}).get("fix", {}).get("kind") == "clarify"]
        self.assertEqual(len(fixes),1,self.events)
        self.browser.assert_not_called()
        self.answer("", "River's Discord ID is 123456789012345678 and River's Gmail address is river@example.com.")
        self.assertEqual([url.netloc for url in self.urls()], ["mail.google.com"], self.events)
        self.assertEqual(parse_qs(self.urls()[0].query)["to"], ["river@example.com"])

    def test_10_share_actual_result(self):
        self.ask("Find the most-viewed YouTube upload today without playing it. Draft a Gmail message to sam@example.com containing that video's actual title and watch link.")
        self.assertEqual(self.lookup.call_args.args[0]["upload_window"], "today")
        self.assertEqual([url.netloc for url in self.urls()],["mail.google.com"], self.events)
        fields=parse_qs(self.urls()[0].query)
        self.assertEqual(fields["to"],["sam@example.com"])
        self.assertRegex(fields["body"][0], r"https://www\.youtube\.com/watch\?v=[\w-]{11}")
        title=next(e["text"].split(" · ")[0] for e in self.events if e["type"]=="reply")
        self.assertIn(title, fields["body"][0])

    def test_11_lifetime_record_after_today(self):
        self.ask("Find the most viewed video today")
        self.assertEqual(self.lookup.call_args.args[0]["upload_window"], "today")
        self.lookup.reset_mock()
        self.ask("most viewd video of all time")
        self.assertTrue(self.lookup.called, self.events)
        self.assertTrue(server.planner.youtube_video.is_chart(self.lookup.call_args.args[0]), (self.lookup.call_args, self.events))
        self.assertTrue(any("views on the chart" in e.get("text", "") for e in self.events), self.events)
        self.assertTrue(any("youtube.com/watch?v=" in e.get("text", "") for e in self.events))
        self.browser.assert_not_called()

    def test_12_scoped_upload_search(self):
        self.ask("On YouTube find the astronomy upload with the highest view count this week without playing it.")
        options = self.lookup.call_args.args[0]
        self.assertEqual((options["sort"], options["upload_window"]), ("views", "week"))
        self.assertIn("astronomy", options["query"].lower())
        self.assertTrue(any("youtube.com/watch?v=" in e.get("text", "") for e in self.events), self.events)
        self.browser.assert_not_called()

    def test_13_reference_before_answer(self):
        self.ask("Look up how a vacuum flask limits heat transfer and give me a one-sentence explanation with a source.")
        replies = [e["text"] for e in self.events if e["type"] == "reply"]
        self.assertTrue(any(re.search(r"https?://[a-z-]+\.wikipedia\.org/", text) for text in replies), self.events)
        self.assertTrue(any("heat" in text.lower() for text in replies), self.events)
        self.browser.assert_not_called()


if __name__=="__main__":
    unittest.main(verbosity=2)
