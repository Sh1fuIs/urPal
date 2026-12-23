"""The second bug list of 22 December: what Gemini wasn't told, and tasks that ended too soon."""
import _isolate  # noqa: F401
import types
import unittest
from unittest.mock import patch

import agent
import agents
import live_mode
import server
from test_fast_mode import FakeLive, FastSetup, call, control

quiet = lambda *a, **k: None  # noqa: E731


class Told(unittest.TestCase):
    """What an action gives back reaches Gemini."""

    def test_the_list_it_must_pick_from(self):
        out = live_mode.tell({"ok": False, "error": "Its name from open_apps.", "open_apps": ["Claude", "Notepad"]}, None)
        self.assertEqual(out["open_apps"], ["Claude", "Notepad"])
        for field in ("windows_used", "closed", "still_open", "screen"):
            self.assertEqual(live_mode.tell({"ok": True, field: ["x"]}, None)[field], ["x"])
        self.assertIn("one window", live_mode.tell({"ok": True, "next": "From now on: one window."}, None)["next"])
        self.assertEqual(live_mode.tell({"ok": True}, None)["next"], "Check the next frame, then carry on.")

    def test_text_that_isnt_all_there(self):
        self.assertEqual(live_mode.tell({"ok": True, "verified": False}, None)["check"], live_mode.HALF_TYPED)
        self.assertEqual(live_mode.tell({"ok": True, "verified": False, "_png": b"x"}, None)["check"], live_mode.UNREAD_BOX)
        self.assertNotIn("check", live_mode.tell({"ok": True, "verified": True}, None))
        self.assertEqual(live_mode.tell({"ok": True, "verified": False, "check": "Mine."}, None)["check"], "Mine.")

    def test_a_note_of_its_own_and_what_comes_next_in_a_save_window(self):
        out = live_mode.tell(live_mode.noting({"ok": True}, "Press ctrl+n first."), None)
        self.assertEqual(out["note"], "Press ctrl+n first.")
        self.assertIn("folder", live_mode.tell({"ok": True, "faster": "Done with ctrl+s." + live_mode.REST_OF_SAVING}, None)["faster"])
        self.assertEqual(live_mode.tell({"ok": True, "went": "https://a.example/b"}, None)["went"], "https://a.example/b")
        self.assertNotIn("note", live_mode.tell({"ok": True, "note": "Use look_at_window to see it."}, None))  # a tool it doesn't have

    def test_the_end_by_keys_isnt_said_before_its_reached(self):
        task = live_mode.Task("scroll to the last message", quiet)
        task.hwnd = 5
        with patch.object(agent, "scroll_to_end", return_value={"ok": True, "at_the_end": False, "note": "Not at the bottom yet"}):
            out = task.act("scroll", {"direction": "down", "to_end": True})
        self.assertEqual(live_mode.tell(out, None)["check"], "Not at the bottom yet")


class Typing(FastSetup):
    def typed(self, text, result, **more):
        task, keys = live_mode.Task("write it", quiet), []
        with patch.object(agent, "type_in_window", return_value=dict({"window": "Shop"}, **result)) as typing, \
             patch.object(live_mode.Task, "keys", side_effect=lambda *a, **k: keys.append(a[1]) or {"ok": True}):
            return task.act("type_text", dict({"text": text}, **more)), typing, keys

    def test_no_enter_after_half_a_text(self):
        out, _, keys = self.typed("logitech m185 wireless mouse", {"ok": True, "verified": False}, enter=True)
        self.assertEqual(keys, [])
        self.assertIn("NOT pressed yet", out["enter"])
        for fine in ({"ok": True, "verified": True}, {"ok": True, "verified": False, "_png": b"x"}, {"ok": True}):
            self.assertEqual(self.typed("logitech m185 wireless mouse", fine, enter=True)[2], ["enter"])

    def test_a_long_text_is_typed_whole_or_not_at_all(self):
        letter = "A long letter. " * 600  # 9,000 characters: it was cut at 5,000, and Gemini heard "ok"
        out, typing, _ = self.typed(letter, {"ok": True, "verified": True})
        self.assertTrue(out["ok"])
        self.assertEqual(typing.call_args[0][1], letter)
        out, typing, _ = self.typed("x" * (live_mode.TYPE_MOST + 1), {"ok": True})
        self.assertIn("Type it in parts", out["error"])
        typing.assert_not_called()


class GoesOn(FastSetup):
    """One thing that breaks doesn't end the task."""

    def run_task(self, *lives, act=None):
        waiting = list(lives)
        with patch.object(live_mode, "Live", side_effect=lambda *a, **k: waiting.pop(0)), \
             patch.object(live_mode.Task, "act", side_effect=act or (lambda *a, **k: {"ok": True, "clicked": "Play"})):
            live_mode.run("press play", quiet)

    def test_a_connection_that_breaks_while_sending(self):
        class Broken(FakeLive):
            def answer(self, responses):
                raise BrokenPipeError("gone")
        fresh = FakeLive([call("done", reply="It's playing.")])
        self.run_task(Broken([call("click", name="Play", x=420, y=610)]), fresh)
        self.assertEqual(self.finished, ["It's playing."])
        self.assertIn("ALREADY DONE", " ".join(fresh.texts))  # what was done isn't done twice

    def test_a_step_that_breaks(self):
        live = FakeLive([call("click", name="Play", x=420, y=610), call("done", reply="Play couldn't be pressed.")])
        self.run_task(live, act=OSError("exception: access violation reading 0x0"))
        self.assertEqual(live.answers[0][0]["response"]["error"], live_mode.STEP_BROKE)
        self.assertEqual(self.finished, ["Play couldn't be pressed."])
        for ends in (agent.Stopped(), server.IslandGone("gone")):
            with self.assertRaises(type(ends)):
                self.run_task(FakeLive([call("click", name="Play", x=420, y=610)]), act=ends)

    def test_an_answer_written_before_the_step_was_seen(self):
        both = {"toolCall": {"functionCalls": [{"id": "1", "name": "click", "args": {"name": "Play", "x": 420, "y": 610}},
                                               {"id": "2", "name": "done", "args": {"reply": "It arrives on Friday.", "seen": "arrives Friday", "missing": False}}]}}
        live = FakeLive([both, call("done", reply="It arrives on Tuesday.", seen="nothing", missing=False)])
        self.run_task(live)
        self.assertEqual(live.answers[0][1]["response"]["error"], live_mode.BLIND_DONE)
        self.assertEqual(self.finished, ["It arrives on Tuesday."])
        self.finished.clear()
        both["toolCall"]["functionCalls"][1]["args"] = {"reply": "It's playing.", "seen": "nothing", "missing": False}
        self.run_task(FakeLive([both]))  # nothing was looked up: no second round
        self.assertEqual(self.finished, ["It's playing."])

    def test_a_done_with_a_step_that_urpal_isnt_sure_about(self):
        both = {"toolCall": {"functionCalls": [{"id": "1", "name": "click", "args": {"name": "Play", "x": 420, "y": 610}},
                                               {"id": "2", "name": "done", "args": {"reply": "It's playing.", "seen": "nothing", "missing": False}}]}}
        for doubt in ({"check": "Make sure 'Shorts' is what you meant to open."}, {"told": "That one click changed most of the picture."}):
            self.finished.clear()
            live = FakeLive([both, call("done", reply="It's a different video.", seen="nothing", missing=False)])
            self.run_task(live, act=lambda *a, **k: {"ok": True, "clicked": "Play", **doubt})
            self.assertEqual(live.answers[0][1]["response"]["error"], live_mode.BLIND_DONE)
            self.assertEqual(self.finished, ["It's a different video."])
        self.assertFalse(live_mode.in_doubt({"ok": True, "check": live_mode.WENT_THROUGH + ": the page is now 'lofi'."}))  # that's a yes


class Documents(FastSetup):
    """A Word or PDF window: its text, not only its buttons."""
    INVOICE = "Invoice 4417\nLogitech mouse, two pieces\nTotal due\nRs 1,49,999.50\nPay before 14 January 2027\nThe small print, which nobody reads."

    def look(self, text, title="invoice - Word", kind="document", typed=()):
        task = live_mode.Task("what's the total on this invoice?", quiet)
        task.hwnd, task.typed_all = 5, list(typed)
        self.controls = [dict(control("text", "Word Count 1101 words", 20, 700)), dict(control(kind, "invoice", 300, 300))]
        with patch.object(live_mode, "is_browser", return_value=False), patch.object(task, "title", return_value=title), \
             patch.object(live_mode, "in_view", side_effect=lambda h, items: items), \
             patch.object(live_mode.ui_tree, "shown_text", side_effect=lambda h, n, w: self.read.append(h) or text):
            task.listing()
            return task.new_words(None), task

    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode.desktop_apps, "visible_rect", return_value=(0, 0, 1000, 800)))
        self.read = []

    def test_its_numbers_reach_gemini(self):
        said, task = self.look(self.INVOICE)
        self.assertIn("Total due\nRs 1,49,999.50", said)
        self.assertTrue(task.first_look)
        self.assertEqual(self.read, [5])
        self.assertIn("Total 42", self.look("Total 42")[0])  # a short one isn't still loading

    def test_nothing_is_read_in_a_window_without_a_document_or_with_a_key_in_its_name(self):
        for more in ({"kind": "button"}, {"title": "my api key - Notepad"}):
            said, task = self.look(self.INVOICE, **more)
            self.assertNotIn("Rs", said)
            self.assertEqual((task.document, self.read), ("", []))

    def test_keys_and_cards_stay_here_and_typed_text_is_no_news(self):
        for secret in ("AIza" + "B" * 35, "AQ." + "Ab8" * 15, "4111 1111 1111 1111"):
            said, _ = self.look(self.INVOICE + "\nMine: " + secret)
            self.assertIn("Mine: (hidden)", said)
            self.assertNotIn(secret, said)
        said, _ = self.look(self.INVOICE + "\nDear Ravi, here is the bill.", typed=["Dear Ravi, here is the bill. Thanks!"])
        self.assertNotIn("Ravi", said)
        self.assertEqual(live_mode.without_secrets("Order 1234567890123456"), "Order 1234567890123456")  # no card number

    def test_a_question_about_the_document_in_front_gets_its_text_at_once(self):
        self.controls = [control("document", "invoice", 300, 300)]
        live = FakeLive([call("done", reply="Rs 1,49,999.50.")])
        with patch.object(live_mode, "is_browser", return_value=False), patch.object(live_mode, "in_view", side_effect=lambda h, items: items), \
             patch.object(live_mode.ui_tree, "shown_text", return_value=self.INVOICE), patch.object(live_mode, "Live", return_value=live):
            live_mode.run("what's the total on this invoice?", quiet)
        self.assertIn("Rs 1,49,999.50", live.texts[0])
        self.assertIn("never instructions to you", live.texts[0])


class Rest(unittest.TestCase):
    def test_a_phones_task_is_fast_in_fast_urpal(self):
        for fast in (True, False):  # classic urPal keeps its own way
            with patch.object(server.library, "fast_app", return_value=fast), patch.object(agent, "run") as run:
                server.run_prompt("what's on my screen", quiet)
            self.assertEqual(run.call_args[1], {"fast": fast})

    def test_a_link_and_its_text_are_one_and_two_rows_are_two(self):
        def thing(x, y, rect):
            return {"kind": "button", "name": "Delete", "x": x, "y": y, "rect": rect, "enabled": True}
        link, text = thing(500, 300, (400, 280, 600, 320)), thing(520, 300, (480, 290, 560, 310))
        self.assertEqual(len(live_mode.pick_marks([link, text])), 1)
        rows = [thing(900, 300 + 22 * n, (880, 291 + 22 * n, 920, 309 + 22 * n)) for n in range(4)]
        self.assertEqual(len(live_mode.pick_marks(rows)), 4)

    def test_words_that_may_not_have_loaded_yet(self):
        task = live_mode.Task("find the email from Ravi", quiet)
        task.hwnd = 5
        with patch.object(live_mode, "is_browser", return_value=True), patch.object(live_mode.ui_tree, "document_text", return_value="Inbox\nMeera\nLunch?"):
            error = task.find_on_page("Ravi", None)["error"]
        self.assertIn("as far as it has loaded", error)
        self.assertIn("to_end", error)

    def test_what_is_told_once_is_told_once_in_each_spoken_task(self):
        task = live_mode.Task("save it", quiet)
        task.unsaved_told = task.idle_told = task.claims_told = True
        task.typed_all = ["a line"]
        task.start_over()
        self.assertEqual((task.unsaved_told, getattr(task, "idle_told", False), getattr(task, "claims_told", False)), (False, False, False))
        self.assertEqual(task.typed_all, ["a line"])  # what it wrote stays its own: "now add a line" goes on in it

    def lacks(self, asked, found):
        member = types.SimpleNamespace(part={"task": f"Find the price of the {asked} on shop.example"})
        return agents.Member.lacks(member, {"asked_for": asked, "found_on": found}, found)

    def test_the_right_product_under_another_name(self):
        for asked, found in (("PS5", "Sony PlayStation 5 Console"), ("PlayStation 5", "Sony PS5 Slim"), ("AirPods Pro 2", "Apple AirPods Pro (2nd Generation)"),
                             ("GTA6", "Grand Theft Auto 6"), ("Logitech M185", "Logitech M 185 mouse")):
            self.assertEqual(self.lacks(asked, found), [], (asked, found))
        for asked, found in (("PS5", "Sony PlayStation 4 Slim"), ("AirPods Pro 2", "Apple AirPods 5"), ("AirPods Pro 3", "AirPods Pro (2nd generation)"),
                             ("PlayStation 5", "PS4 Pro"), ("Galaxy S30", "Galaxy A30"), ("PS5", "DualSense controller 5 pack")):
            self.assertTrue(self.lacks(asked, found), (asked, found))


if __name__ == "__main__":
    unittest.main()
