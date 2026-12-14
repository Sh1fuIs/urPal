"""Exercise collection, clarification, persisted evidence and all-or-nothing preflight."""
import tempfile
import unittest
from pathlib import Path
import sys
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from urllib.error import URLError

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
import planner


def execute_steps(*steps):
    return {"state": "execute", "progress": "Starting the requested steps", "steps": list(steps)}


class PlanChecks(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(server.answer_memory, "DATABASE", Path(temp) / "answers.sqlite3"))
        self.enterContext(patch.object(server.discord_dm, "TOKEN_FILE", Path(temp) / "discord.bot"))
        self.launch = self.enterContext(patch.object(server.webbrowser, "open_new_tab", return_value=True))
        self.lookup = self.enterContext(patch.object(planner.youtube_video, "lookup",
            return_value=("Live result", "12 views", "https://www.youtube.com/watch?v=abcdefghijk&autoplay=1")))

    def ask(self, prompt, responses, saved=None):
        events = []
        with patch.object(server, "gemini", side_effect=responses) as model:
            server.execute(prompt, lambda kind, **event: events.append(dict(event, type=kind)), saved)
        self.stages = [call.args[0] for call in model.call_args_list]
        return events

    def test_every_site_request_uses_direct_planning_once(self):
        for prompt in ["Open YouTube", "Bring up the place where I watch clips", "yt please"]:
            self.ask(prompt, [execute_steps(["open", "youtube"])])
            self.assertEqual(self.stages, [planner.DIRECT])
        self.assertEqual(self.launch.call_count, 3)

    def test_does_not_run_a_partial_plan_or_offline_shortcut(self):
        source = "Send Alex a WhatsApp message"
        data = {"app": "whatsapp", "source": source, "recipient": "+12025550100", "text": "invented"}
        events = self.ask("Open YouTube and " + source, [
            execute_steps(["open", "youtube"], ["message", data]),
            {"state": "question", "progress": "Checking a required detail", "question": "What should Alex receive and at which number?", "reason": "Missing contact and body."}])
        self.assertEqual(self.stages, [planner.DIRECT, planner.DIRECT])
        self.assertEqual(events[-1]["label"], "Answer needed")
        with self.assertRaises(URLError):
            self.ask("Open YouTube", [URLError("offline")])
        self.launch.assert_not_called()

    def test_read_then_ask_then_plan_the_whole_request_exactly_once(self):
        video = "Find the most viewed video ever"
        message = "draft a Gmail message to Sky with its link"
        prompt = video + " then " + message
        spec = {"id": "winner", "tool": "video", "source": video, "sort": "views", "upload_window": "any", "query": ""}
        question = {"state": "question", "progress": "Checking a required detail", "question": "What email address should I use for Sky?",
                    "alias": "Sky", "reason": "I need a recipient for the Gmail draft."}
        events = self.ask(prompt, [{"state": "lookup", "progress": "Collecting a result", "lookups": [spec]}, question])
        self.assertEqual(self.stages, [planner.DIRECT, planner.DIRECT])
        self.launch.assert_not_called()
        fix = next(e["help"]["fix"] for e in events if "help" in e)
        answer = server.answer_memory.save(fix["id"], "sky@example.com")
        self.assertEqual(answer["task"], prompt)
        args = {"source": message, "app": "gmail", "recipient": "sky@example.com", "alias": "Sky",
                "fact_id": "winner", "include": "link"}
        replies = [execute_steps(["show_result", "winner"], ["message", args])]
        self.ask(prompt, replies, answer)
        self.ask(prompt, replies, answer)
        self.lookup.assert_called_once()
        self.launch.assert_called_once()
        self.assertEqual(parse_qs(urlsplit(self.launch.call_args.args[0]).query)["body"],
                         ["https://www.youtube.com/watch?v=abcdefghijk"])
        self.assertEqual(server.answer_memory.contact("gmail", "Sky"), "sky@example.com")

    def test_failed_lookup_never_produces_play_or_share(self):
        self.lookup.side_effect = planner.youtube_video.LookupFailed("Provider unavailable")
        prompt = "Play an astronomy video"
        spec = {"id": "v", "tool": "video", "source": prompt, "query": "astronomy", "sort": "relevance", "upload_window": "any"}
        self.ask(prompt, [{"state": "lookup", "progress": "Collecting a result", "lookups": [spec]}, execute_steps(["play_video", "v"]), {"state": "unavailable", "progress": "Reporting the lookup failure", "reason": "Could not verify a video."}])
        self.launch.assert_not_called()

    def test_cannot_substitute_opening_a_site_for_a_collected_message_goal(self):
        context = {"outcomes": [{"kind": "message"}], "facts": {}, "sites": server.SITES}
        with self.assertRaisesRegex(planner.InvalidPlan, "does not fulfill"):
            planner.validate([["open", "discord"]], context)

    def test_missing_contact_requires_a_model_question_without_requiring_explanatory_copy(self):
        source = "Get a note to Robin using Discord"
        spec = {"id": "contact1", "tool": "contact", "app": "discord", "alias": "Robin"}
        question = "What Discord user ID belongs to Robin, and what should the note say?"
        events = self.ask(source, [{"state": "lookup", "progress": "Collecting a result", "lookups": [spec]}, {"state": "question", "progress": "Checking a required detail", "question": question}])
        fix = next(e["help"]["fix"] for e in events if "help" in e)
        self.assertEqual(fix["question"], question)
        self.launch.assert_not_called()

    def test_information_request_cannot_autoplay_a_bare_ranking(self):
        prompt = "most viewd video of all time"
        spec = {"id": "v", "tool": "video", "source": "s1", "query": "", "sort": "views", "upload_window": "any"}
        self.ask(prompt, [{"state": "lookup", "progress": "Collecting a result", "lookups": [spec]}, execute_steps(["play_video", "v"]),
                          execute_steps(["show_result", "v"])])
        self.launch.assert_not_called()

    def test_wrong_scope_is_returned_to_gemini_before_lookup(self):
        prompt = "most viewd video of all time"
        bad = {"id": "v", "tool": "video", "source": prompt, "query": "", "sort": "views", "upload_window": "today"}
        self.ask(prompt, [{"state": "lookup", "progress": "Collecting a result", "lookups": [bad]}, {"state": "lookup", "progress": "Collecting a result", "lookups": [dict(bad, upload_window="any")]},
                          execute_steps(["show_result", "v"])])
        self.lookup.assert_called_once_with({"sort": "views", "upload_window": "any", "query": ""})
        self.launch.assert_not_called()

    def test_whatsapp_verification_ignores_body_numbers_and_invented_text(self):
        source = 'Tell Alex on WhatsApp saying "Call +1 (202) 555-0100"'
        data = {"source": source, "recipient": "+12025550100", "text": "Call +1 (202) 555-0100", "app": "whatsapp"}
        context = {"request": source, "answers": []}
        for wrong in (data, dict(data, text="Call")):
            with self.assertRaises(planner.InvalidPlan):
                planner.message(wrong, context)
        context["answers"] = [{"answer": "choose the contact", "question": "Which WhatsApp contact?"}]
        step = planner.message(dict(data, recipient="picker"), context)
        self.assertEqual(parse_qs(urlsplit(server.destination(step)[1]).query)["text"], [data["text"]])

    def test_country_code_question_retains_order(self):
        source = 'Text 2025550100 on WhatsApp saying "Bring tea"'
        prompt = source + " then open YouTube."
        question = {"state": "question", "progress": "Checking a required detail", "question": "Which country code should I use?", "reason": "Only a local number was supplied."}
        events = self.ask(prompt, [question])
        self.launch.assert_not_called()
        ident = next(e["help"]["fix"]["id"] for e in events if "help" in e)
        answer = server.answer_memory.save(ident, "+1")
        self.ask(prompt, [execute_steps(
            ["message", {"app": "whatsapp", "source": source, "recipient": "+12025550100", "text": "Bring tea"}], ["open", "youtube"])], answer)
        self.assertEqual([urlsplit(c.args[0]).netloc for c in self.launch.call_args_list], ["wa.me", "www.youtube.com"])

    def test_national_number_with_country_in_message_request(self):
        source = 'send amsg to my dad in whatssap his number is 9876501234 indian number btw send "hi"'
        context = {"request": source, "answers": []}
        data = {"app": "whatsapp", "recipient": "+919876501234", "source": source, "text": "hi"}
        for spelling in ("+919876501234", "9876501234"):
            step = planner.message(dict(data, recipient=spelling), context)
            self.assertEqual(server.destination(step)[1], "https://wa.me/919876501234?text=hi")
        for wrong in ("+449876501234", "+919876501235"):
            with self.assertRaises(planner.InvalidPlan):
                planner.message(dict(data, recipient=wrong), context)
        for other in (source.replace("indian number", "not an indian number"),
                      source.replace("indian number btw ", "").replace('"hi"', '"indian number"')):
            with self.assertRaises(planner.InvalidPlan):
                planner.message(dict(data, source=other, text=server.whatsapp_draft.quoted_body(other)),
                                {"request": other, "answers": []})

    def test_whatsapp_address_and_body_from_separate_clarifications(self):
        source = "send a msg to my dad in whatssa["
        answers = [{"question": "What text message would you like to send to your dad?", "answer": "hi", "alias": "dad"},
                   {"question": "What is your dad's full WhatsApp number, including the country code?",
                    "answer": "indian number 9876501234", "alias": "dad"}]
        context = {"request": source, "answers": answers}
        data = {"app": "whatsapp", "source": source, "recipient": "+919876501234", "text": "hi"}
        self.assertEqual(server.destination(planner.message(data, context))[1], "https://wa.me/919876501234?text=hi")
        with self.assertRaises(planner.InvalidPlan):
            planner.message(dict(data, recipient="+919876501235"), context)

    def test_number_only_request_accepts_its_own_named_clarification(self):
        source = "+91 9876501234"
        context = {"request": source, "answers": [{"question": "What message would you like to send to your dad on WhatsApp?",
                                                   "answer": "hi", "alias": "dad"}]}
        data = {"app": "whatsapp", "source": source, "recipient": "+919876501234", "alias": "dad", "text": "hi"}
        step = planner.message(data, context)
        self.assertEqual(server.destination(step)[1], "https://wa.me/919876501234?text=hi")
        self.assertEqual(step[1]["alias"], "")
        with self.assertRaises(planner.InvalidPlan):
            planner.message(dict(data, recipient="+919876501235"), context)

    def test_verified_discord_dispatch_is_one_time(self):
        source = 'Tell 123456789012345678 on Discord saying "Hello!"'
        data = {"app": "discord", "source": source, "recipient": "123456789012345678", "text": "Hello!"}
        events = self.ask(source, [execute_steps(["message", data])])
        setup = next(e["help"]["fix"] for e in events if "help" in e)
        self.assertEqual(setup["kind"], "connection")
        server.discord_dm.TOKEN_FILE.touch()
        saved = server.answer_memory.save(setup["requestId"], "Send")
        with patch.object(server.discord_dm, "send_dm") as dispatch:
            self.ask(source, [], saved)
            self.ask(source, [], saved)
        dispatch.assert_called_once()

    def test_model_composes_answer_from_collected_reference(self):
        prompt = "Look up how a thermos keeps tea warm and tell me briefly"
        fact = {"tool": "reference", "link": "https://en.wikipedia.org/wiki/Vacuum_flask",
                "title": "Vacuum flask", "text": "A vacuum reduces heat transfer."}
        with patch.object(planner, "reference", return_value=fact):
            events = self.ask(prompt, [{"state": "lookup", "progress": "Collecting a result", "lookups": [{"id": "r", "tool": "reference", "query": "vacuum flask"}]},
                execute_steps(["answer", {"text": "The vacuum slows heat transfer.", "facts": ["r"]}])])
        self.assertIn({"type": "reply", "text": "The vacuum slows heat transfer."}, events)
        self.assertIn({"type": "reply", "text": fact["link"]}, events)


if __name__ == "__main__":
    unittest.main()
