"""What stands without words beside words that don't react to a click: the switch of a control panel, the box of a list. Drawn here in several colours and sizes."""
import _isolate  # noqa: F401 - first: the test's own data folder
import unittest
from unittest.mock import patch

import agent
import live_mode
import read_screen

try:
    import numpy as np
except ImportError:  # the test Python on a PC may lack numpy; the app has it
    np = None

WIDE, HIGH = 900, 300
LOOKS = {"light": ((255, 255, 255), (30, 40, 30), (74, 111, 31), (188, 195, 184), (255, 255, 255)),  # the ground, the words, a switch that's on, one that's off, its knob (blue, green, red)
         "dark": ((40, 34, 30), (230, 230, 230), (240, 160, 60), (90, 84, 80), (250, 250, 250)),
         "grey": ((232, 236, 234), (20, 20, 20), (60, 60, 200), (170, 170, 170), (245, 245, 245))}


class Drawn:
    """A window with words and what's beside them."""
    def __init__(self, look, size=22):
        self.ground, self.ink, self.on, self.off, self.knob = LOOKS[look]
        self.size, self.items = size, []
        self.picture = np.full((HIGH, WIDE, 4), 255, np.uint8)
        self.picture[:, :, :3] = self.ground
        self.y, self.x = np.mgrid[0:HIGH, 0:WIDE]

    def words(self, name, left, top=140):
        wide = len(name) * self.size // 2
        for n in range(0, wide - 4, 9):  # letters, roughly
            self.picture[top + 3:top + self.size - 3, left + n:left + n + 5, :3] = self.ink
        item = {"kind": "words", "name": name, "rect": (left, top, left + wide, top + self.size), "x": round((left + wide / 2) * 1000 / WIDE), "y": round((top + self.size / 2) * 1000 / HIGH), "size": (wide * 1000 / WIDE, self.size * 1000 / HIGH)}
        self.items.append(item)
        return item

    def round_(self, x, y, radius, colour):
        self.picture[np.hypot(self.y - y, self.x - x) <= radius, :3] = colour

    def switch(self, left, top, wide, high, on):
        half, colour = high / 2, self.on if on else self.off
        self.round_(left + half, top + half, half, colour)
        self.round_(left + wide - half, top + half, half, colour)
        self.picture[top:top + high, round(left + half):round(left + wide - half), :3] = colour
        self.round_(left + wide - half if on else left + half, top + half, half * .75, self.knob)

    def box(self, left, top, side, fill=None, round_=False):
        if round_:
            self.round_(left + side / 2, top + side / 2, side / 2, self.ink)
            self.round_(left + side / 2, top + side / 2, side / 2 - 2, fill or self.ground)
        else:
            self.picture[top:top + side, left:left + side, :3] = self.ink
            self.picture[top + 2:top + side - 2, left + 2:left + side - 2, :3] = fill or self.ground

    def bin(self, left, top, side):
        self.picture[top + 2:top + 4, left:left + side, :3] = self.ink
        self.picture[top + 5:top + side, left + 3:left + side - 3, :3] = self.ink
        self.picture[top + 8:top + side - 3, left + 6:left + side - 6:4, :3] = self.ground

    def cross(self, left, top, side):
        for n in range(side):
            self.picture[top + n, max(left, left + n - 1):left + n + 2, :3] = self.ink
            self.picture[top + n, max(left, left + side - n - 2):left + side - n + 1, :3] = self.ink

    def reading(self):
        one = read_screen.Reading(7, (100, 50, WIDE, HIGH), self.picture.tobytes())
        one.items = [dict(item, rect=tuple(side + (100, 50)[n % 2] for n, side in enumerate(item["rect"]))) for item in self.items]
        return one

    def beside(self, n=0):
        reading = self.reading()
        return read_screen.beside(reading, reading.items[n])


@unittest.skipUnless(np, "needs numpy")
class Beside(unittest.TestCase):
    def near(self, found, kind, x, y):
        self.assertIsNotNone(found)
        self.assertEqual(found["kind"], kind)
        self.assertLessEqual(max(abs(found["x"] - x * 1000 / WIDE), abs(found["y"] - y * 1000 / HIGH)), 3, found)

    def test_a_switch_on_either_side_on_and_off(self):
        """Real (Dec 28): "Roof vent" and "Side vent" of a control panel, each with its switch to the left."""
        for look in LOOKS:
            for on in (False, True):
                for wide, high in ((76, 36), (44, 24), (52, 32)):
                    with self.subTest(look=look, on=on, wide=wide):
                        one = Drawn(look)
                        one.switch(100, 151 - high // 2, wide, high, on)
                        one.words("Roof vent", 100 + wide + 16)
                        self.near(one.beside(), "switch", 100 + wide / 2, 151)
                        far = Drawn(look)
                        far.words("Dark mode", 60)
                        far.switch(700, 151 - high // 2, wide, high, on)
                        self.near(far.beside(), "switch", 700 + wide / 2, 151)

    def test_two_in_one_row_each_with_its_own(self):
        one = Drawn("light")
        for left, name, on in ((40, "Roof vent shut", False), (440, "Side vent open", True)):
            one.switch(left, 133, 76, 36, on)
            one.words(name, left + 92)
        self.near(one.beside(0), "switch", 78, 151)
        self.near(one.beside(1), "switch", 478, 151)

    def test_the_one_of_other_words_isnt_taken(self):
        one = Drawn("light")
        one.words("Name", 40)
        one.words("Dark mode", 200)
        one.switch(320, 133, 76, 36, True)
        self.assertIsNone(one.beside(0))
        one = Drawn("light")
        one.switch(40, 133, 76, 36, False)
        one.words("Heat", 126)
        one.switch(180, 133, 76, 36, False)  # as near on both sides: nobody knows
        self.assertIsNone(one.beside())

    def test_an_empty_box_is_to_be_ticked(self):
        for look in LOOKS:
            for round_ in (False, True):
                one = Drawn(look)
                one.box(60, 140, 22, round_=round_)
                one.words("Buy milk", 94)
                self.near(one.beside(), "box", 71, 151)

    def test_a_bin_a_cross_or_a_patch_of_colour_is_only_told(self):
        for draw in ("bin", "cross"):
            one = Drawn("light")
            one.words("Buy milk", 60)
            getattr(one, draw)(160, 139, 24)
            found = one.beside()
            self.assertEqual(found["kind"], "", draw)
        one = Drawn("light")
        one.picture[140:162, 160:182, :3] = (40, 90, 200)
        one.words("Buy milk", 60)
        self.assertEqual(one.beside()["kind"], "")
        one = Drawn("light")
        one.words("Buy milk", 60)
        one.box(160, 139, 24)
        one.cross(163, 142, 18)  # a cross in a box
        self.assertEqual(one.beside()["kind"], "")
        far = Drawn("light")
        far.words("Buy milk", 60)
        far.bin(700, 139, 24)
        self.assertIsNone(far.beside(), "it's the row's own, not the words'")

    def test_nothing_beside_and_a_button_itself(self):
        one = Drawn("light")
        item = one.words("Heat", 300)
        self.assertIsNone(one.beside())
        one.picture[:, 420:, :3] = (200, 200, 220)  # another panel begins
        self.assertIsNone(one.beside())
        one.switch(200, 133, 76, 36, False)
        item["kind"] = "button"
        self.assertIsNone(one.beside())


def on_screen(one):
    """What read_screen.grab gives while this picture is on the screen, at 100, 50."""
    def grab(left, top, wide, high):
        return one.picture[top - 50:top - 50 + high, left - 100:left - 100 + wide].tobytes()
    return grab


@unittest.skipUnless(np, "needs numpy")
class WhatAClickTurned(unittest.TestCase):
    """A tick that came or went beside the words that were clicked: too small for the look at the whole window."""
    def looks(self, before, *after, item=0):
        """What each look after the click says."""
        turned = read_screen.Turned((was := before.reading()), was.items[item])
        return [self.look(turned, one) for one in after]

    def look(self, turned, one):
        with patch.object(read_screen, "grab", side_effect=on_screen(one)):
            return turned()

    def drawn(self, look="light", fill=None, tick=False, left=160, ground=None, ring=False, round_=False):
        one = Drawn(look)
        if ground:
            one.picture[120:180, 100:500, :3] = ground
        if ring:
            one.picture[136:166, left - 3:left + 27, :3] = (200, 120, 20)
            one.picture[139:163, left:left + 24, :3] = one.ground
        one.box(left, 139, 24, fill, round_)
        if tick:
            for n in range(12):
                one.picture[157 - n:159 - n, left + 6 + n:left + 8 + n, :3] = one.ink
        one.words("Urgent", 200)
        return one

    def test_a_tick_that_comes_or_goes_in_any_look(self):
        for look in LOOKS:
            for on in ({"fill": LOOKS[look][2]}, {"tick": True}, {"fill": LOOKS[look][2], "round_": True}):
                with self.subTest(look=look, on=on):
                    off = {"round_": on.get("round_", False)}
                    self.assertEqual(self.looks(self.drawn(look, **off), self.drawn(look, **on), self.drawn(look, **on)), [False, True])
                    self.assertEqual(self.looks(self.drawn(look, **on), self.drawn(look, **off), self.drawn(look, **off)), [False, True])

    def test_a_knob_that_slid_across_counts_once_it_stands(self):
        def switch(at):
            one = Drawn("light")
            one.switch(110, 135, 64, 32, at > .5)
            one.words("Roof vent", 200)
            if 0 < at < 1:
                one.round_(126 + 32 * at, 151, 12, one.knob)
            return one
        self.assertEqual(self.looks(switch(0), switch(0), switch(.3), switch(.6), switch(1), switch(1)), [False, False, False, False, True])

    def test_light_under_the_mouse_and_a_ring_dont_count(self):
        same = self.drawn()
        self.assertEqual(self.looks(same, same, same), [False, False])
        self.assertEqual(self.looks(same, *[self.drawn(ring=True)] * 2), [False, False], "the ring of what has the cursor")
        lit = self.drawn(ground=(226, 237, 240), fill=(255, 255, 255))
        self.assertEqual(self.looks(same, lit, lit), [False, False], "the row under the mouse")

    def test_a_box_that_was_read_as_a_letter_counts_too(self):
        """Real (Dec 29): an empty box and its name were read as "o Fragile", and one with a tick as a word of its own, "e". Both were told as nothing changed."""
        def one(name, at, as_word=False, letters="", **how):
            drawn = self.drawn(**how)
            drawn.items[0].update(name=name, rect=(at, 139, 266, 163))
            if as_word:
                drawn.items.append(dict(drawn.items[0], name=letters, rect=(160, 139, 184, 163)))
            return drawn
        for off, on in ((one("o Urgent", 160), one("o Urgent", 160, tick=True)), (one("Urgent", 200, True, "o"), one("Urgent", 200, True, "e", tick=True)), (one("Urgent", 200, True, "o"), one("Urgent", 200, True, "e", fill=(74, 111, 31)))):
            self.assertEqual(self.looks(off, on, on), [False, True])
            self.assertEqual(self.looks(on, off, off), [False, True])

    def test_nothing_else_in_the_line_counts(self):
        def page(letters=None, cursor=False, edge=False, far=False):
            one = Drawn("light")
            one.box(160, 139, 24)
            if edge:
                one.picture[137:165, 158:186, :3], one.picture[141:161, 162:182, :3] = (200, 120, 20), one.ground
            if letters:
                one.ink = letters
            one.words("Go", 200)
            one.items[0]["rect"] = (200, 140, 222, 162)
            if cursor:
                one.picture[138:164, 240:242, :3] = 0
            if far:
                one.picture[100:110, 240:260, :3] = 0
            return one
        for changed in ({"letters": (160, 40, 130)}, {"cursor": True}, {"edge": True}, {"far": True}):
            with self.subTest(changed=changed):
                self.assertEqual(self.looks(page(), page(**changed), page(**changed)), [False, False])

    def test_what_never_stands_still_doesnt_count(self):
        spins = [self.drawn(fill=(40 * n % 256, 90 * n % 256, 170 * n % 256)) for n in range(1, 6)]
        self.assertFalse(any(self.looks(self.drawn(), *spins)))

    def test_the_press_is_over_as_soon_as_its_seen(self):
        looks = iter([False, True])
        agent.TASK.turned = lambda: next(looks)
        self.addCleanup(setattr, agent.TASK, "turned", None)
        with patch.object(agent, "window_sample", return_value=b"same"), patch.object(agent, "page_answered", return_value=False), patch.object(agent, "busy_for", return_value=0), patch.object(agent.time, "sleep"):
            self.assertFalse(agent.press_did_nothing(7, b"same"))
            agent.TASK.turned = lambda: False
            with patch.object(agent, "PRESS_CHECK", 0):
                self.assertTrue(agent.press_did_nothing(7, b"same"))


@unittest.skipUnless(np, "needs numpy")
class TheClick(unittest.TestCase):
    """What a click on such words does."""
    def click(self, draw, reacts, name="Roof vent"):
        one = Drawn("light")
        draw(one)
        words, spots, logged = one.words(name, 192), [], []
        task = live_mode.Task.__new__(live_mode.Task)
        task.hwnd, task.reading, task.reads_on, task.doubted = 7, one.reading(), None, set()

        def spot(where, x, y, label, *more):
            spots.append((x, y, label))
            return {"ok": True} if reacts(x, y) else {"ok": True, "check": agent.NO_CHANGE}
        with patch.object(live_mode.Task, "click_spot", side_effect=spot), patch.object(live_mode.Task, "in_sight"), patch.object(live_mode.Task, "title", return_value="Panel"), patch.object(live_mode.Task, "vain_no_more"), \
                patch.object(read_screen, "still", return_value=True), patch.object(agent, "window_sample", return_value=b""), patch.object(agent, "log_line", side_effect=logged.append), \
                patch.object(read_screen, "grab", side_effect=on_screen(one)):
            result = task.click_read("Panel", task.reading.items[0], name, False, "")
        return result, spots, words

    def test_the_switch_is_clicked_when_the_words_do_nothing(self):
        result, spots, words = self.click(lambda one: one.switch(100, 133, 76, 36, False), lambda x, y: x < 200)
        self.assertEqual([spot[2] for spot in spots], ["Roof vent"] * 2)
        self.assertEqual((spots[0][:2], result["ok"], result["clicked"]), ((words["x"], words["y"]), True, "'Roof vent'"))
        self.assertIn("the switch right beside", str(result))
        self.assertNotIn("Nothing on screen changed", str(result))

    def on_a_page(self, before, after, left=150):
        """A click on words that turns the box beside them, on a page where the look at the whole window sees nothing of it: the page after it, and what came of the click."""
        def drawn(fill):
            one = Drawn("light")
            one.box(left, 139, 24, fill)
            one.words("Urgent", 200)
            return one
        now, spots, logged = drawn(before), [], []
        task = live_mode.Task.__new__(live_mode.Task)
        task.hwnd, task.reading, task.reads_on, task.doubted = 7, now.reading(), None, set()

        def spot(where, x, y, *more):
            spots.append((x, y))
            now.picture = drawn(after if len(spots) % 2 else before).picture
            return {"ok": True} if [agent.TASK.turned(), agent.TASK.turned()][1] else {"ok": True, "check": agent.NO_CHANGE}

        def read(*a, **k):
            task.reading = now.reading()
            return task.reading.items
        with patch.object(live_mode.Task, "click_spot", side_effect=spot), patch.object(live_mode.Task, "in_sight"), patch.object(live_mode.Task, "title", return_value="Sheet"), patch.object(live_mode.Task, "vain_no_more"), \
                patch.object(read_screen, "still", return_value=True), patch.object(agent, "window_sample", return_value=b""), patch.object(agent, "log_line", side_effect=logged.append), \
                patch.object(read_screen, "grab", side_effect=lambda *a: on_screen(now)(*a)), patch.object(live_mode.Task, "read_off", side_effect=read), patch.object(live_mode, "front_window", return_value=7):
            return task.click_read("Sheet", task.reading.items[0], "Urgent", False, ""), spots

    def test_a_tick_by_its_words_is_told_and_never_taken_back(self):
        blue = (176, 108, 43)
        for name, before, after in (("ticked", None, blue), ("the tick taken out", blue, None)):
            for left in (150, 100, 20):
                with self.subTest(name, left=left):
                    result, spots = self.on_a_page(before, after, left)
                    self.assertEqual(len(spots), 1, result)
                    self.assertNotIn("check", result)
                    self.assertIn("The same click again would turn it back", result["told"])
                    self.assertEqual(result["clicked"], "'Urgent'")

    def test_words_that_react_are_clicked_once(self):
        _, spots, _ = self.click(lambda one: one.switch(100, 133, 76, 36, False), lambda x, y: True)
        self.assertEqual(len(spots), 1)

    def test_a_bin_is_never_clicked_by_itself(self):
        result, spots, _ = self.click(lambda one: one.bin(150, 139, 24), lambda x, y: x < 200)
        self.assertEqual(len(spots), 1)
        self.assertIn("something without words is drawn, at ", result["check"])

    def test_a_name_that_needs_a_card_gets_no_second_click(self):
        result, spots, _ = self.click(lambda one: one.switch(100, 133, 76, 36, False), lambda x, y: x < 200, name="Delete account")
        self.assertEqual(len(spots), 1)
        self.assertIn("Nothing on screen changed", result["check"])

    def test_when_neither_reacts_its_said(self):
        result, spots, _ = self.click(lambda one: one.switch(100, 133, 76, 36, False), lambda x, y: False)
        self.assertEqual(len(spots), 2)
        self.assertIn("Nothing on screen changed", result["check"])


if __name__ == "__main__":
    unittest.main()
