"""Voice mode hears Indian English: Gemini is told which languages to expect when it writes down what the user says, and
the model itself is told how the user speaks. The app names are dropped before the languages when Gemini refuses them."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import live_mode  # noqa: E402


class Languages(unittest.TestCase):

    def _languages(self, own, india, chosen="", added=()):
        with patch.object(live_mode, "windows_languages", return_value=list(added)), patch.object(live_mode, "own_language", return_value=own), patch.object(live_mode, "in_india", return_value=india), \
             patch.dict(live_mode.os.environ, {"URPAL_VOICE_LANGUAGES": chosen}):
            return live_mode.languages()

    def test_a_pc_in_india_set_to_us_english_hears_indian_english(self):
        self.assertEqual(self._languages("en-US", True), ["en-IN"])
        self.assertEqual(self._languages("en-IN", True), ["en-IN"])
        self.assertEqual(self._languages("", True), ["en-IN"])

    def test_a_pc_set_to_hindi_hears_indian_english_and_hindi(self):
        self.assertEqual(self._languages("hi-IN", True), ["en-IN", "hi-IN"])

    def test_every_language_of_this_windows_once(self):
        # English spoken to a German PC, or both, was expected to be German.
        self.assertEqual(self._languages("de-DE", False, added=["de-DE", "en-US", "en-GB", "tr-TR"]), ["de-DE", "en-US", "tr-TR"])
        self.assertEqual(self._languages("en-US", False, added=["en-US", "es-MX", "fr-FR", "it-IT", "ja-JP"]), ["en-US", "es-MX", "fr-FR", "it-IT"])
        self.assertEqual(self._languages("en-IN", True, added=["en-IN", "en-US"]), ["en-IN"])  # the user's own PC: as before
        self.assertEqual(self._languages("en-US", True, added=["en-US", "ta-IN", "hi-IN"]), ["en-IN", "ta-IN", "hi-IN"])

    def test_the_languages_added_to_windows(self):
        import winreg
        with patch.object(winreg, "OpenKey"), patch.object(winreg, "QueryValueEx", return_value=(["hi", "zh-Hans-CN", "de-AT", "ja", "x-nonsense"], 7)):
            self.assertEqual(live_mode.windows_languages(), ["hi-IN", "zh-CN", "de-AT", "ja-JP"])
        with patch.object(winreg, "OpenKey", side_effect=OSError):
            self.assertEqual(live_mode.windows_languages(), [])

    def test_elsewhere_the_language_windows_is_set_to_as_before(self):
        self.assertEqual(self._languages("en-GB", False), ["en-GB"])
        self.assertEqual(self._languages("", False), [])

    def test_the_setting_wins_and_nonsense_in_it_is_left_out(self):
        self.assertEqual(self._languages("en-US", True, "en-IN, hi-IN"), ["en-IN", "hi-IN"])
        self.assertEqual(self._languages("en-US", True, "hindi"), ["en-IN"])

    def test_india_from_its_clock_when_windows_names_no_country(self):
        with patch.object(live_mode, "own_language", return_value="en-US"), \
             patch.object(live_mode.time, "timezone", -19800), patch.object(live_mode.time, "daylight", 0), \
             patch.object(live_mode.agent.ctypes, "windll", create=True, new=None):
            self.assertTrue(live_mode.in_india())
        with patch.object(live_mode, "own_language", return_value="en-US"), \
             patch.object(live_mode.time, "timezone", 18000), patch.object(live_mode.time, "daylight", 1), \
             patch.object(live_mode.agent.ctypes, "windll", create=True, new=None):
            self.assertFalse(live_mode.in_india())


class Hints(unittest.TestCase):

    def test_each_level_of_hints(self):
        with patch.object(live_mode, "languages", return_value=["en-IN"]):
            self.assertEqual(live_mode.hearing(["Claude"], "all"), {"customVocabulary": ["urPal", "Claude"], "languageCodes": ["en-IN"]})
            self.assertEqual(live_mode.hearing(["Claude"], "language"), {"languageCodes": ["en-IN"]})
            self.assertEqual(live_mode.hearing(["Claude"], ""), {})
        with patch.object(live_mode, "languages", return_value=["de-DE", "en-US"]):
            self.assertEqual(live_mode.hearing([], "language"), {"languageCodes": ["de-DE", "en-US"]})
            self.assertEqual(live_mode.hearing([], "one"), {"languageCodes": ["de-DE"]})
        with patch.object(live_mode, "languages", return_value=[]):
            self.assertEqual(live_mode.hearing(["Claude"], "language"), {})


class Sent:
    def __init__(self, key):
        self.sent = []
        Sent.last = self

    def send(self, message):
        self.sent.append(message)

    def recv(self):
        return None


class TheSession(unittest.TestCase):

    def _setup(self, voice=True, india=True, hints="all"):
        with patch.object(live_mode, "Socket", Sent), patch.object(live_mode, "in_india", return_value=india), \
             patch.object(live_mode, "languages", return_value=["en-IN"] if india else ["en-GB"]), \
             patch.object(live_mode, "open_names", return_value=["Chrome"]), patch.object(live_mode.Live, "hints", hints), \
             patch.object(live_mode, "mine", return_value=None):
            live_mode.Live("key", voice=voice)
        return Sent.last.sent[0]["setup"]

    def test_voice_in_india_tells_the_model_how_the_user_speaks_after_every_other_rule(self):
        setup = self._setup()
        text = setup["systemInstruction"]["parts"][0]["text"]
        self.assertIn(live_mode.ACCENT_NOTE, text)
        self.assertIn(live_mode.SYSTEM, text)  # the rules themselves are untouched, in their order
        self.assertLess(text.index(live_mode.SYSTEM), text.index(live_mode.VOICE_NOTE))
        self.assertLess(text.index(live_mode.VOICE_NOTE + live_mode.PIECES_NOTE), text.index(live_mode.ACCENT_NOTE))
        self.assertEqual(setup["inputAudioTranscription"], {"customVocabulary": ["urPal", "Chrome"], "languageCodes": ["en-IN"]})

    def test_names_refused_the_language_still_goes(self):
        self.assertEqual(self._setup(hints="language")["inputAudioTranscription"], {"languageCodes": ["en-IN"]})
        self.assertEqual(self._setup(hints="")["inputAudioTranscription"], {})

    def test_every_country_gets_help_with_its_accent_not_only_india(self):
        for home, own, told in (("DE", "de-DE", ("DE", "de-DE")), ("US", "es-MX", ("US", "es-MX")), ("NG", "", ("NG",)), ("", "fr-FR", ("fr-FR",))):
            with patch.object(live_mode, "country", return_value=home), patch.object(live_mode, "own_language", return_value=own):
                text = self._setup(india=False)["systemInstruction"]["parts"][0]["text"]
                with patch.object(live_mode, "in_india", return_value=False):
                    note = live_mode.accent_note()
            self.assertIn(note, text)
            self.assertIn("accent", note)
            self.assertNotIn("India", note)
            for word in told:
                self.assertIn(word, note)
        with patch.object(live_mode, "country", return_value=""), patch.object(live_mode, "own_language", return_value=""), \
             patch.object(live_mode, "in_india", return_value=False):
            self.assertEqual(live_mode.accent_note(), "")  # nothing known, nothing made up

    def test_nothing_of_india_is_said_elsewhere_or_for_typed_tasks(self):
        self.assertNotIn(live_mode.ACCENT_NOTE, self._setup(india=False)["systemInstruction"]["parts"][0]["text"])
        typed = self._setup(voice=False)
        self.assertNotIn(live_mode.ACCENT_NOTE, typed["systemInstruction"]["parts"][0]["text"])
        self.assertNotIn("inputAudioTranscription", typed)


class Refused(unittest.TestCase):

    def test_names_are_dropped_first_then_the_languages(self):
        tried = []

        class Fake:
            def __init__(self, key, voice=False, **kwargs):
                tried.append(live_mode.Live.hints)
                self.ws = self

            def next(self, timeout):
                return {"_closed": "1007 Request contains an invalid argument."}

            def close(self):
                pass

        Fake.hints = "all"
        emitted = []

        class Mic:
            def __init__(self, on_sound):
                pass

            def stop(self):
                pass

        with patch.object(live_mode, "Live", Fake), patch.object(live_mode, "Opening", Mic), \
             patch.object(live_mode, "languages", return_value=["en-IN"]), patch.object(live_mode, "recent_context", return_value=""), \
             patch.object(live_mode, "agents_offer", return_value=""), patch.object(live_mode.agent, "read_key", return_value="key"), \
             patch.object(live_mode.agent, "new_task"), patch.object(live_mode.agent, "log_line"):
            live_mode.run(live_mode.VOICE_PROMPT, lambda kind, **k: emitted.append((kind, k)), voice=True)
        self.assertEqual(tried, ["all", "language", ""])
        self.assertIn(("done", {"label": "Voice off", "completed": True}), emitted)


if __name__ == "__main__":
    unittest.main()
