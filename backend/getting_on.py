"""Whether a long task is getting on. A task had 90 steps or 5 minutes, and then it was over, however well it went: "I stopped halfway: it was taking too long." Real: four games in a row
were ended after 90 steps, in 2.5 to 4 minutes, each while it was being played. How long something may take is for the user to say: they have Stop. So a task goes on as long as its steps
bring something new, and only one that goes round in circles is ended.

A stretch is looked at once it's over, by what was kept of its steps: until then a step only puts three things on a list."""
import re

STEPS, SECONDS = 90, 300  # a stretch: so many steps, or so long
NEW = 10  # one step in so many has to do or show something for the first time in this task
# Stretches in a row with the same steps over and over, in which only what the window showed was new: 1,800 moves in a game, or pages of a book.
# A video or a chat others write in shows something new at every step too, and never comes to an end.
ONLY_SHOWN = 20
DULL = 2  # stretches in a row with nothing new, and the task is over. Before that it's told once
NUMBERS = re.compile(r"\d+")  # a clock, a counter and the numbers of the list change by themselves
ROUGH = bytes(value >> 6 for value in range(256))  # four shades of each colour: a video's noise is no news


class Going:
    def __init__(self):
        self.begin()

    def begin(self):
        """A new request."""
        self.known, self.lines, self.kept, self.dull, self.only_shown = set(), set(), [], 0, 0

    def step(self, did, screen, look=b""):
        """One answer to Gemini. did: the steps in it that worked, in words; screen: what the window lists now; look: its picture, small (agent.window_sample)."""
        self.kept.append((did, screen, look))

    def _news(self):
        """Of the steps kept, how many did something for the first time, and how many only showed something new."""
        did_new = shown_new = 0
        for did, screen, look in self.kept:
            lines = set((screen or "").splitlines()) - self.lines  # most of a list is there at every step
            self.lines |= lines
            does = {("did", one) for one in did}
            shows = {("says", NUMBERS.sub("#", line)) for line in lines}
            if look:  # the picture as a whole: on a board every square has been seen long before the game is over
                shows.add(hash(bytes(look).translate(ROUGH)))
            if does - self.known:
                did_new += 1
            elif shows - self.known:
                shown_new += 1
            self.known |= does | shows
        return did_new, shown_new

    def look_back(self):
        """The stretch is over: "new" when it brought something new, "dull" when it didn't, "over" when that's so again."""
        steps, (did_new, shown_new) = len(self.kept), self._news()
        self.kept = []
        if steps and did_new * NEW >= steps:
            self.dull = self.only_shown = 0
            return "new"
        self.only_shown += 1
        if steps and (did_new + shown_new) * NEW >= steps and self.only_shown <= ONLY_SHOWN:
            self.dull = 0
            return "new"
        self.dull += 1
        return "dull" if self.dull < DULL else "over"
