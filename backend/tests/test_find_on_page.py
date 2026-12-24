"""find_on_page: an agent finds words on a long page like a person with ctrl+f, instead of scrolling and looking."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent  # noqa: E402
import agents  # noqa: E402
import live_mode  # noqa: E402

PAGE = ("AirPods Pro (2nd generation)\nPrice: Rs. 24,900\n" + "Customers say the sound is great.\n" * 400 +
        "Warranty: 1 year from Apple\nIn the box: case, cable\n" + "More reviews.\n" * 200 + "Battery life\nup to 6 hours\n"
        "Extended warranty available")


class FindingOnAPage(unittest.TestCase):

    def _find(self, text, match=None, page=PAGE, browser=True, focus=True, titles=("AirPods Pro",)):
        task = live_mode.Task("find the warranty of the airpods", lambda *a, **k: None)
        task.hwnd, typed, keys = 5, [], []
        names, last = iter(titles), titles[-1]
        with patch.object(live_mode, "is_browser", return_value=browser), patch.object(task, "title", side_effect=lambda: next(names, last)), \
             patch.object(live_mode.desktop_apps, "press", return_value={"ok": True}) as press, \
             patch.object(live_mode, "type_letters", side_effect=lambda words, hwnd: typed.append(words) or True), \
             patch.object(live_mode.desktop_apps.keys, "tap", side_effect=lambda *k: keys.append(k)), \
             patch.object(live_mode.ui_tree, "document_text", side_effect=lambda hwnd, limit: page[:limit]), \
             patch.object(live_mode, "point_at_focus"), patch.object(agent, "log_line"), \
             patch.object(live_mode, "FIND_SETTLE", 0), patch.object(live_mode.desktop_apps, "KEY_SETTLE", 0), \
             patch.object(live_mode.ui_focus, "focus_in_text_box", return_value=focus):
            result = task.act("find_on_page", {"text": text, "match": match} if match else {"text": text})
        return result, typed, keys, [c.args[1] for c in press.call_args_list]

    def test_every_place_comes_back_at_once_and_the_page_jumps_to_the_first(self):
        result, typed, keys, pressed = self._find("warranty")
        self.assertTrue(result["ok"])
        self.assertEqual(pressed, [[("ctrl", "f")]])                                           # the find bar
        self.assertEqual(typed, ["warranty"])
        self.assertEqual(keys, [("escape",)])                                                  # typing shows the first; the bar closes
        self.assertIn("2 places", result["found"])
        self.assertIn("1 year from Apple", result["places"][0])                                # far below the screen, read at once
        self.assertIn("[Warranty]", result["places"][0])                                       # whatever the case
        self.assertIn("Extended [warranty] available", result["places"][1])

    def test_a_later_place_is_jumped_to_with_enter(self):
        result, _, keys, _ = self._find("warranty", match=2)
        self.assertEqual(keys, [("enter",), ("escape",)])
        self.assertIn("place 2", result["found"])
        result, _, keys, _ = self._find("warranty", match=9)                                   # there are only 2: the last one
        self.assertEqual(keys, [("enter",), ("escape",)])

    def test_words_split_over_lines_are_still_found(self):
        result, *_ = self._find("Battery   life up")
        self.assertTrue(result["ok"])
        self.assertIn("6 hours", result["places"][0])

    def test_words_that_are_not_on_the_page_press_nothing(self):
        result, typed, keys, pressed = self._find("headphone jack")
        self.assertFalse(result["ok"])
        self.assertIn("isn't written anywhere", result["error"])
        self.assertEqual((typed, keys, pressed), ([], [], []))

    def test_what_it_wont_do(self):
        with patch.object(live_mode.ui_tree, "lines", return_value=["Ink", "Paper"]):                 # an app's window: looked for in that, no keys
            result, typed, keys, pressed = self._find("headphone jack", browser=False, page="")
        self.assertEqual((result["ok"], typed, keys, pressed), (False, [], [], []))
        self.assertIn("Give the word", self._find("  ")[0]["error"])
        result, typed, keys, _ = self._find("warranty", focus=False)                          # the find bar didn't take the cursor
        self.assertEqual((result["ok"], typed, keys), (False, [], [("escape",)]))
        result = self._find("warranty", titles=("AirPods Pro", "Something else"))[0]           # a key landed somewhere else
        self.assertFalse(result["ok"])

    def test_a_page_that_gives_no_text_still_jumps(self):
        result, typed, keys, _ = self._find("warranty", page="")
        self.assertTrue(result["ok"])
        self.assertEqual((typed, keys), (["warranty"], [("escape",)]))
        self.assertIn("look at the frame", result["found"])

    def test_many_places_are_listed_around_the_one_shown(self):
        result, *_ = self._find("great", match=100)
        self.assertEqual(len(result["places"]), live_mode.FIND_SHOWN)
        self.assertTrue(result["places"][0].startswith("98: "))
        self.assertIn("more places", result["more"])


class OfferedWithoutChangingTheOtherRules(unittest.TestCase):

    def test_the_tool_and_its_rule_go_to_quick_sessions_and_agents_not_the_thinking_one(self):
        sent = []
        with patch.object(live_mode, "Socket", return_value=SimpleNamespace(send=sent.append)), patch.object(live_mode.threading, "Thread"):
            for options in ({}, {"thinking": True}):
                live_mode.Live("test-key", **options)
        quick, deep = (m["setup"] for m in sent)
        tools = [[t["name"] for t in s["tools"][0]["functionDeclarations"]] for s in (quick, deep)]
        self.assertEqual(["find_on_page" in names for names in tools], [True, False])
        rules = [s["systemInstruction"]["parts"][0]["text"] for s in (quick, deep)]
        self.assertEqual([live_mode.FIND_WHEN in text for text in rules], [True, False])
        # A rule of its own after the others: the order of ways in SYSTEM stays as it was.
        self.assertGreater(rules[0].index(live_mode.FIND_WHEN), rules[0].index(live_mode.SYSTEM) + len(live_mode.SYSTEM) - 1)
        self.assertNotIn("find_on_page", live_mode.SYSTEM)
        self.assertLess(live_mode.SYSTEM.index("go_to it first"), live_mode.SYSTEM.index("How to do a step, in every app"))

    def test_agents_take_turns_for_it_and_say_what_they_do(self):
        self.assertIn("find_on_page", agents.NEEDS_HANDS)                                      # ctrl+f and typing: one at a time
        self.assertEqual(agents.in_words("find_on_page", {"text": "warranty"}), "Finding warranty on the page")

    def test_a_cut_page_points_at_it(self):
        task = live_mode.Task("p", lambda *a, **k: None)
        task.hwnd = 5
        with patch.object(live_mode.ui_tree, "document_text", return_value="Start. " + "word " * 4000), \
             patch.object(agent, "visible_controls", return_value=[]), patch.object(live_mode, "is_browser", return_value=True):
            words = task.words()
        self.assertIn("scroll to it", words)                                                   # what it said before stays
        self.assertIn("call find_on_page", words)


if __name__ == "__main__":
    unittest.main()
