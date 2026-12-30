"""A page or a window whose words are in another language than the one it says. Many pages say English because their template did, or say nothing: "Senden" counted as an English word that does no harm there and
sent with no card. Windows' own detector tells it (tongue.py); it's made up here, and tried on a real Windows apart."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps
import live_mode
import tongue
import ui_tree
from test_any_language import Asked, ENGLISH, GERMAN, button
from test_fast_mode import quiet

HERE = 5, "Chat"


class There(unittest.TestCase):
    """What a page says, and what its words are in."""

    def setUp(self):
        self.enterContext(patch.dict(tongue.KEPT, clear=True))
        self.enterContext(patch.object(tongue, "of", side_effect=lambda text: {"de": GERMAN, "en": tongue.ENGLISH, "x": tongue.NOT_NAMED}.get(text, 0)))
        self.read = 0

    def says(self, language, buttons, everything, here=HERE):
        def words():
            self.read += 1
            return buttons, everything
        return tongue.there(here, language, words)

    def test_its_own_words_count_when_it_says_none_or_english(self):
        for language in (0, ENGLISH):
            for buttons, everything in (("de", "de"), ("", "de"), ("de", "")):
                tongue.KEPT.clear()
                self.assertEqual(self.says(language, buttons, everything), GERMAN, (language, buttons, everything))
        tongue.KEPT.clear()
        self.assertEqual(self.says(ENGLISH, "x", ""), tongue.NOT_NAMED)          # one that Windows has no number for is a foreign one too
        self.assertTrue(agent.foreign("Vepe", tongue.NOT_NAMED))

    def test_a_list_of_german_mails_doesnt_make_a_german_program(self):
        self.assertEqual(self.says(ENGLISH, "en", "de"), tongue.ENGLISH)
        tongue.KEPT.clear()
        self.assertEqual(self.says(0, "de", "en"), tongue.ENGLISH)

    def test_one_that_says_another_language_is_believed_and_not_read(self):
        self.assertEqual((self.says(0x0411, "en", "en"), self.read), (0x0411, 0))

    def test_its_read_once_for_each_page_and_again_when_it_said_too_little(self):
        self.assertEqual((self.says(ENGLISH, "", ""), self.says(ENGLISH, "", "")), (ENGLISH, ENGLISH))
        self.assertEqual(self.read, 2)
        self.assertEqual([self.says(ENGLISH, "de", "de"), self.says(ENGLISH, "", "")], [GERMAN, GERMAN])
        self.assertEqual(self.read, 3)
        for n in range(tongue.PAGES + 5):
            self.says(0, "en", "en", (n, "x"))
        self.assertEqual(len(tongue.KEPT), tongue.PAGES)


class Of(unittest.TestCase):
    def names(self, *names):
        return patch.object(tongue, "likely", return_value=list(names))

    def test_a_text_that_could_be_english_too_isnt_called_foreign(self):
        for names, wanted in ((("en", "da"), tongue.ENGLISH), (("da", "de", "en"), 0), ((), 0)):
            with self.names(*names):
                self.assertEqual(tongue.of("whatever"), wanted, names)

    def test_a_language_windows_has_no_number_for(self):
        with self.names("rw"), patch("ctypes.windll", SimpleNamespace(kernel32=SimpleNamespace(LocaleNameToLCID=lambda name, flags: 0)), create=True):
            self.assertEqual(tongue.of("whatever"), tongue.NOT_NAMED)
        with self.names("de"), patch("ctypes.windll", SimpleNamespace(kernel32=SimpleNamespace(LocaleNameToLCID=lambda name, flags: 0x0407)), create=True):
            self.assertEqual(tongue.of("whatever"), GERMAN)

    def test_few_words_ask_nobody(self):
        with patch.object(tongue, "detector", side_effect=AssertionError("asked")):
            self.assertEqual(tongue.likely("Senden 1234567890 1234567890 1234567890 1234567890"), [])

    def test_a_windows_without_one_says_nothing(self):
        with patch.object(tongue, "detector", return_value=None):
            self.assertEqual(tongue.of("Ihre Bestellung ist eingegangen, wir schicken Ihnen eine Mail"), 0)


class Clicked(Asked):
    """The whole click, on a page that says English or nothing and is a German one."""
    says = {"Senden": "sends", "Weiter": "plain"}

    def setUp(self):
        super().setUp()
        for one in (patch.dict(tongue.KEPT, clear=True), patch.object(agent, "TASK", SimpleNamespace(typed=["bis morgen"])), patch.object(live_mode.Task, "title", return_value="Chat"),
                    patch.object(desktop_apps, "screen_point", return_value=(1, 1)), patch.object(live_mode.Task, "off_limits", return_value=""),
                    patch.object(live_mode.Task, "moved_away", return_value=""), patch.object(agent, "confirms_loss", return_value=False),
                    patch.object(tongue, "of", side_effect=lambda text: self.read.append(text) or (GERMAN if "Neuer Chat" in text or "Kommst du" in text else 0)),
                    patch.object(agent, "click_in_window", side_effect=lambda *a, **k: self.asked.append(k) or {"ok": True})):
            self.start(one)
        self.asked, self.read = [], []
        self.task = live_mode.Task("sag Priya bis morgen", quiet)
        self.task.hwnd = 5
        self.box = dict(button("Nachricht an Priya", 100), kind="textbox", value="bis morgen", rect=(100, 600, 690, 640))

    def click(self, name, *others):
        self.task.marks = [{1: button(name), 2: self.box, **{n: button(other, 100 * n) for n, other in enumerate(others, 3)}}]
        self.controls = list(self.task.marks[0].values())
        self.task.click("Chat", {"mark": 1, "name": name})
        return self.asked[-1]

    def test_its_send_button_asks_first(self):
        for language in (0, ENGLISH):
            tongue.KEPT.clear()
            self.page_is, self.task.page_language = language, (None, 0)
            asked = self.click("Senden", "Neuer Chat", "Anhängen")
            self.assertEqual((asked.get("says_final"), asked.get("words"), asked.get("to")), (True, "bis morgen", "Nachricht an Priya"), language)
            self.assertNotIn("says_final", self.click("Weiter"))
        self.assertEqual(self.read.count("Senden Neuer Chat Anhängen"), 2)             # once for each: what a page is in stays

    def test_the_page_read_last_tells_it_too(self):
        self.task.kept = self.task.done, {"Chat": "Kommst du heute Abend?"}
        self.assertIs(self.click("Senden").get("says_final"), True)

    def test_a_page_in_a_browser_with_no_list_is_read_for_it(self):
        with patch.object(live_mode, "is_browser", return_value=True), patch.object(ui_tree, "document_text", return_value="Kommst du heute Abend?") as read:
            self.task.marks = [{1: button("Senden")}]
            self.assertEqual(self.task.language_there(button("Senden")), GERMAN)
            self.assertEqual(read.call_args.args, (5, tongue.MOST))
            self.task.marks = [{n: button("Anhängen und mehr", n) for n in range(1, 9)}]
            tongue.KEPT.clear()
            self.task.language_there(button("Senden"))
            self.assertEqual(read.call_count, 1)

    def test_a_spot_picked_by_eye_goes_by_the_page_too(self):
        with patch.object(desktop_apps, "make_way", create=True), patch.object(ui_tree, "pressable_at", return_value=("Senden", "button")), \
                patch.object(ui_tree, "document_text", return_value="Kommst du heute Abend?"), patch.object(agent.desktop_keys, "title", return_value="Chat"):
            self.assertEqual(agent.final_at(5, 1, 1), "Senden")
            tongue.KEPT.clear()
            self.says["Senden"] = "plain"
            live_mode.small_ask.KNOWN.clear()
            live_mode.small_ask.ASKED.clear()
            self.assertEqual(agent.final_at(5, 1, 1), "")


if __name__ == "__main__":
    unittest.main()
