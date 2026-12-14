import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent


def parts(*texts, thought=None):
    out = [{"text": thought, "thought": True}] if thought else []
    return out + [{"text": t} for t in texts]


class AnswerText(unittest.TestCase):
    def test_note_to_itself_is_left_out(self):
        said = agent.answer_text(parts(
            'I see the sidebar. The chats listed are:\n- A\n- B\n\nThere is no chat named "jarvis".\n'
            'I will inform the user about this.',
            "I've checked the Claude app, and there is no chat named \"jarvis\" in your sidebar."))
        self.assertEqual(said, "I've checked the Claude app, and there is no chat named \"jarvis\" in your sidebar.")

    def test_note_inside_one_part(self):
        said = agent.answer_text(parts("The page shows 42 stars. Now I'll tell the user. Your repo has 42 stars."))
        self.assertEqual(said, "Your repo has 42 stars.")

    def test_other_ways_of_saying_it(self):
        for note in ("Let me tell the user what I found.", "I should let the user know.",
                     "I'm going to reply to the user now.", "I need to inform the user that it failed."):
            self.assertEqual(agent.answer_text(parts(note, "It's done.")), "It's done.", note)

    def test_separate_parts_never_glued(self):
        said = agent.answer_text(parts("I opened YouTube.", "The newest video is up."))
        self.assertEqual(said, "I opened YouTube.\n\nThe newest video is up.")

    def test_sentence_split_across_parts_stays_whole(self):
        self.assertEqual(agent.answer_text(parts("Your meeting is at ", "3 pm today.")), "Your meeting is at 3 pm today.")

    def test_ordinary_answers_untouched(self):
        for text in ("I told the user's contact Mum the time.", "Tell the user manual to open.", "Done.",
                     "I'll send it when you approve the card."):
            self.assertEqual(agent.answer_text(parts(text)), text)

    def test_only_a_note_still_says_something(self):
        self.assertEqual(agent.answer_text(parts("I will inform the user about this.")),
                         "I will inform the user about this.")

    def test_thoughts_skipped(self):
        self.assertEqual(agent.answer_text(parts("Done.", thought="secret plan")), "Done.")


if __name__ == "__main__":
    unittest.main()
