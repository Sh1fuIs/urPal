"""A window that lists nothing for Windows, a game say. Real: "click not now" pressed escape and waited 19 s, "click play" clicked "DAY", "Dragon" pressed c and was "done"."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import time
import unittest
from unittest.mock import patch

import agent
import desktop_apps
import live_mode
from test_fast_mode import control


class Reading:
    """The screen as it was read (read_screen.Reading)."""
    hwnd = 7

    def __init__(self, names):
        self.items = [{"name": name} for name in names]


def in_game(prompt="", **more):
    task = live_mode.Task.__new__(live_mode.Task)
    task.hwnd, task.prompt, task.part, task.done, task.closeup, task.canvas = 7, prompt, "", [], None, None
    task.new_windows = []
    task.missed, task.doubted, task.bare = set(), set(), {7: {"title": "Game", "since": 0, "asked": 0, "times": 9, "items": []}}
    for name, value in more.items():
        setattr(task, name, value)
    return task


class AskedOnce(unittest.TestCase):
    """Asking such a window for its list takes 0.2 to 0.9 s."""

    def setUp(self):
        self.asked, self.items, self.now, self.browser, self.name = 0, [], 1000.0, False, "Game"
        for p in (patch.object(agent, "visible_controls", side_effect=self.controls), patch.object(live_mode, "is_browser", side_effect=lambda h: self.browser),
                  patch.object(live_mode.Task, "title", side_effect=lambda *a: self.name), patch.object(live_mode.time, "time", side_effect=lambda: self.now),
                  patch.object(desktop_apps, "visible_rect", return_value=(0, 100, 900, 600))):
            p.start()
            self.addCleanup(p.stop)
        self.task = in_game()
        self.task.bare = {}

    def controls(self, hwnd):
        self.asked += 1
        return self.items

    def test_a_click_right_after_the_list_doesnt_ask_again(self):
        self.task.listed()
        self.now += 1
        self.assertEqual((self.task.listed(just_now=True), self.asked, self.task.lists_nothing()), ([], 1, True))
        self.now += 5
        self.task.listed(just_now=True)
        self.assertEqual(self.asked, 2)

    def test_after_a_while_its_asked_only_now_and_then(self):
        for _ in range(4):
            self.task.listed()
            self.now += 1.5
        self.assertEqual(self.asked, 3)
        self.now += 5
        self.task.listed()
        self.assertEqual(self.asked, 4)

    def test_an_ordinary_window_is_asked_every_time(self):
        for self.items, self.browser in (([dict(control("button", "Save", 100, 300), rect=(0, 300, 50, 330))], False), ([], True)):
            self.asked = 0
            for _ in range(5):
                self.task.listed(just_now=True)
                self.now += 1
            self.assertEqual((self.asked, self.task.lists_nothing()), (5, False))

    def test_its_title_bar_alone_doesnt_count_and_another_title_is_asked(self):
        self.items = [dict(control("button", n, 900, 10), rect=(800, 101, 850, 140)) for n in ("Minimize", "Maximize", "Close")]
        self.assertEqual(len(self.task.listed()), 3)
        self.assertTrue(self.task.lists_nothing())
        self.name = "Game - settings"
        self.task.listed(just_now=True)
        self.assertEqual(self.asked, 2)


class Waiting(unittest.TestCase):
    def wait(self, bare, moves=True):
        task = in_game()
        task.emit, task.calm, task.waits, task.coming = (lambda *a, **k: None), None, 0, None
        task.bare = task.bare if bare else {}
        looks = iter(range(10 ** 6))
        with patch.object(live_mode, "WAIT_STEP", 0.02), patch.object(live_mode.Task, "look", side_effect=lambda *a: next(looks)), patch.object(live_mode, "screen_moved", return_value=moves), \
                patch.object(live_mode, "is_browser", return_value=False), patch.object(agent, "stopping", return_value=None), patch.object(live_mode, "WAIT_STILL", 0.1):
            began = time.time()
            return task.wait(1, "the pop-up to close"), time.time() - began

    def test_a_game_isnt_waited_for(self):
        result, took = self.wait(True)
        self.assertEqual(result["check"], live_mode.MOVES_BY_ITSELF)
        self.assertLess(took, 0.5)

    def again(self, bare, still=False):
        """Two waits of a second in a row while something moves in every second look, as a slow tram does: how long the second took, and what it said."""
        task = in_game()
        task.emit, task.calm, task.waits, task.coming = (lambda *a, **k: None), None, 0, None
        task.bare, looks = task.bare if bare else {}, iter(range(10 ** 6))
        with patch.object(live_mode.Task, "look", side_effect=lambda *a: next(looks) // 2), patch.object(live_mode, "screen_moved", side_effect=lambda a, b: a != b and not still), \
                patch.object(live_mode, "is_browser", return_value=False), patch.object(agent, "stopping", return_value=None), patch.object(live_mode.window_set, "shot", return_value=None):
            task.wait(1, "the platform to come nearer")
            task.waits, began = 1, time.time()
            return task.wait(1, "the platform to come nearer")["screen"], time.time() - began

    def test_a_second_wait_in_a_game_is_no_longer_than_it_was_asked_to_be(self):
        """Real: 1 s, then 1 s again "until the platform is nearer": the second took 4, and the tram drove past the stop."""
        screen, took = self.again(True)
        self.assertLess(took, 1.6)
        self.assertIn("still changing", screen)
        self.assertGreater(self.again(False)[1], 3.5)  # an upload in an ordinary window: a second wait gets more time, as before

    def test_a_short_wait_in_which_nothing_moved_doesnt_say_that_it_still_changes(self):
        screen, took = self.again(True, still=True)
        self.assertEqual(screen, "stopped changing")
        self.assertLess(took, 2.6)

    def small(self, picture, task=None):
        """A wait "for the level to be steady" while nothing large moves. picture(seconds since it began): the window's own picture, 40 by 10."""
        task = task or in_game()
        task.emit, task.calm, task.waits, task.coming, began = (lambda *a, **k: None), None, 0, None, time.time()
        with patch.object(live_mode, "WAIT_STEP", 0.02), patch.object(live_mode.Task, "look", return_value=b"same"), patch.object(live_mode, "screen_moved", return_value=False), \
                patch.object(live_mode, "is_browser", return_value=False), patch.object(agent, "stopping", return_value=None), patch.object(live_mode, "WAIT_STILL", 0.1), patch.object(live_mode, "SMALL_MOST", 0.6), \
                patch.object(live_mode.window_set, "shot", side_effect=lambda hwnd: (picture(time.time() - began), 40, 10)):
            return task.wait(5, "the level to be steady"), time.time() - began, task

    @staticmethod
    def marked(first, last):
        """That picture with one line of pixels changed, from the first to the last."""
        return bytes(40 * 4) + bytes(4 * first) + bytes([200]) * (4 * (last - first)) + bytes(4 * (40 - last)) + bytes(40 * 8 * 4)

    def test_a_small_number_that_still_runs_is_waited_for(self):
        """Real: the wait was over after 1.2 s, and the page said "the level is still moving"."""
        result, took, _ = self.small(lambda at: self.marked(4, 14 if int(at * 50) % 2 else 20) if at < .35 else self.marked(4, 14))
        self.assertGreater(took, .4)
        self.assertEqual(result["screen"], "stopped changing")

    def test_a_cursor_that_blinks_isnt_and_what_never_stops_only_once(self):
        result, took, _ = self.small(lambda at: self.marked(4, 6) if int(at * 40) % 2 else self.marked(4, 4))
        self.assertLess(took, .3)
        self.assertEqual(result["screen"], "stopped changing")
        blinks = lambda at: self.marked(4, 20) if int(at * 40) % 2 else self.marked(4, 4)  # noqa: E731
        result, took, task = self.small(blinks)
        self.assertEqual(result["screen"], live_mode.SMALL_THING)
        self.assertLess(took, 1)
        self.assertLess(self.small(blinks, task)[1], .3)

    def on_a_page(self, words, task=None):
        """A wait "for the reading to stand still" on an ordinary page, where nothing large moves. words(seconds since it began): what the page says."""
        task = task or in_game()
        task.emit, task.calm, task.waits, task.coming, began = (lambda *a, **k: None), None, 0, None, time.time()
        task.page_now = lambda: words(time.time() - began)
        with patch.object(live_mode, "WAIT_STEP", 0.02), patch.object(live_mode.Task, "look", return_value=b"same"), patch.object(live_mode, "screen_moved", return_value=False), \
                patch.object(live_mode.Task, "lists_nothing", return_value=False), patch.object(live_mode.Task, "drawn_at", return_value=None), patch.object(live_mode, "is_browser", return_value=True), \
                patch.object(agent, "stopping", return_value=None), patch.object(live_mode, "WAIT_STILL", 0.1), patch.object(live_mode, "SMALL_MOST", 0.6):
            return task.wait(5, "the reading to stand still"), time.time() - began, task

    def test_a_number_on_a_page_that_still_runs_is_waited_for(self):
        """Real: over after 1.1 s, with an Arabic meter that went on for five more. Its list sorts itself again meanwhile."""
        shows = lambda at: "\n".join((["one", "two"] if int(at * 9) % 2 else ["two", "one"]) + ["١٦" + "٠١٢٣٤٥٦٧٨٩"[int(at * 20)] if at < .4 else "١٧٢"])  # noqa: E731
        result, took, _ = self.on_a_page(shows)
        self.assertGreater(took, .4)
        self.assertLess(took, .8)
        self.assertEqual(result["screen"], "stopped changing")

    def test_a_page_that_stands_still_costs_nothing_and_a_clock_only_once(self):
        for words in (lambda at: "42 things", lambda at: "", lambda at: "loading 7" if at < .05 else "ready 8", lambda at: "one\ntwo" if int(at * 40) % 2 else "two\none"):
            self.assertLess(self.on_a_page(words)[1], .3)
        clock = lambda at: f"it is {int(at * 1000)}"  # noqa: E731
        result, took, task = self.on_a_page(clock)
        self.assertEqual(result["screen"], live_mode.SMALL_THING)
        self.assertLess(took, 1)
        self.assertLess(self.on_a_page(clock, task)[1], .3)

    def test_any_other_window_and_one_that_stands_still_as_before(self):
        self.assertIn("still changing", self.wait(False)[0]["screen"])
        self.assertEqual(self.wait(True, moves=False)[0]["screen"], "stopped changing")


class Keys(unittest.TestCase):
    def refused(self, said, keys, asked=None, **more):
        with patch.object(agent, "log_line"):
            return bool(in_game(said, **more).guessed_key(keys, asked))

    def test_a_guess_isnt_pressed(self):
        for said, keys, asked in (("click not now", "escape", None), ("click not now", "escape", "user: click not now"), ("play the game", "enter", "user: play the game"),
                                  ("dragon", "enter", "screen:"), ("play", "tab,tab,enter", None), ("walk to the shop and open it", "w, enter", None)):
            self.assertTrue(self.refused(said, keys, asked), (said, keys, asked))

    def test_what_they_or_the_screen_ask_for_is(self):
        for said, keys, asked in (("press escape", "escape", "user: press escape"), ("okay press Enter now", "enter", "user: press enter"), ("punch him", "x", "screen: X Punch"),
                                  ("press escape", "escape", None), ("hit return for me", "enter", None), ("drück mal Esc", "escape", None),
                                  ("jump over it", "space", "user: jump"), ("save it", "ctrl+s", None), ("spring", "space", "spring")):
            self.assertFalse(self.refused(said, keys, asked), (said, keys, asked))

    def test_the_keys_a_game_is_played_with_need_no_reason(self):
        # Real, all of them stopped: Gemini leaves the reason out nearly every time.
        for said, keys, held in (("play it, then walk forward a bit and jump 2 times", "w+space, space", [1.0, 0]), ("play it, then walk forward a bit and jump 2 times", "w, space, space", [1.0, 0, 0]),
                                 ("play it, then walk forward a bit and jump 2 times", "w", 1.0), ("play it, then walk forward a bit and jump 2 times", "up, space, space", 0),
                                 ("walk in a small square and jump at the end", "w, d, s, a, space", [1.0] * 4 + [0]), ("tackle him", "c", 0), ("take the second one", "2", 0)):
            for asked in (None, "", "user: move", "to get there"):
                with patch.object(agent, "log_line"):
                    self.assertEqual(in_game(said).guessed_key(keys, asked, held), "", (said, keys, asked))

    def test_one_that_was_stopped_goes_through_with_a_reason_of_its_own(self):
        with patch.object(agent, "log_line"):
            for reason, fine in (("press escape to open the menu and leave the game", True), ("to open the menu", True), ("screen: Esc Menu", True), (None, False), ("user: leave this game", False), ("user:", False)):
                task = in_game("leave this game")
                self.assertTrue(task.guessed_key("esc", None))
                self.assertEqual(not task.guessed_key("esc", reason), fine, reason)
                self.assertEqual(not task.guessed_key("escape", None), fine, reason)
            task = in_game("leave this game")
            self.assertIn("say so in asked", task.guessed_key("esc", "press escape to open the menu and leave the game"))  # the first time it's told to look at what's there
            self.assertTrue(task.guessed_key("enter", "to open the menu"))  # another one than the one that was stopped

    def test_as_the_first_step_the_window_is_asked_what_it_is(self):
        rect = (0, 300, 50, 330)
        for items, browser, refused in (([], False, True), ([dict(control("button", "Save", 100, 300), rect=rect)], False, False), ([], True, False)):
            task = in_game("switch account", bare={})
            with patch.object(agent, "visible_controls", return_value=items) as asked, patch.object(live_mode, "is_browser", return_value=browser), patch.object(live_mode, "usable", return_value=True), \
                    patch.object(live_mode.Task, "title", return_value="Game"), patch.object(desktop_apps, "visible_rect", return_value=(0, 100, 900, 600)), patch.object(agent, "log_line"):
                self.assertEqual(bool(task.guessed_key("escape", None)), refused)
                task.guessed_key("escape", None)
                self.assertEqual(asked.call_count, 0 if browser else 1)  # once, and never for keys pressed together
                self.assertEqual(in_game("copy it", bare={}).guessed_key("ctrl+c", None), "")
                self.assertEqual(asked.call_count, 0 if browser else 1)

    def test_other_windows_and_after_typing_as_before(self):
        self.assertFalse(self.refused("click not now", "escape", bare={}))
        self.assertFalse(self.refused("say hello", "enter", typed_all=["hello"]))


class TheirWord(unittest.TestCase):
    def test_a_name_they_didnt_say_is_looked_at_closer(self):
        for said, label, sure in (("click play", "Play button", True), ("click play", "DAY", False), ("click later", "LATER", True), ("play the game", "JUST PICK", False), ("click ok", "OK", True)):
            with patch.object(live_mode.Task, "title", return_value="Game"), patch.object(live_mode.Task, "nothing_there", return_value=False), patch.object(live_mode, "is_browser", return_value=False):
                self.assertEqual(in_game(said).sure_aim([], 460, 240, label, {}), sure, (said, label))


class Done(unittest.TestCase):
    """What shows that the last step did it has to be on the screen, and new there."""

    def game(self, said, step, now=(), before=(), told=False, **more):
        task = in_game(said)
        task.to_prove(step, Reading(before) if before is not None else None, **more)
        task.unseen_told = task.done if told else None
        task.read_off = lambda *a, **k: [{"name": name} for name in now]
        return task

    def test_the_next_spoken_task_starts_without_it(self):
        task = self.game("punch", "pressing x")
        task.unseen_told = task.done
        task.start_over()
        self.assertEqual((task.unseen, task.unseen_told), (None, None))

    def held(self, task, **more):
        with patch.object(agent, "log_line"):
            return task.unseen_work({"reply": "I have done it.", "missing": False, "seen": "nothing", **more})

    def test_what_nothing_shows_is_asked_about_once_and_then_told(self):
        task = self.game("punch", "pressing x", ["Health"], ["Health"])
        told = self.held(task)
        self.assertIn("pressing x", told)
        self.assertIn(live_mode.NONE_SINCE.strip(), told)
        self.assertEqual(self.held(task), "")
        self.assertTrue(task.unseen)  # the user is told that nobody can see it

    def test_nothing_is_asked_when_its_not_claimed_or_theres_nothing_to_prove(self):
        for more in ({"reply": "I pressed x, but I can't see whether it worked."}, {"missing": True}, {"reply": "Which account do you want?"}):
            self.assertEqual(self.held(self.game("punch", "pressing x", ["Health"], ["Health"]), **more), "", more)
        self.assertEqual(self.held(in_game("open the game")), "")

    def test_the_words_have_to_be_there_and_new(self):
        before, now = ["Settings", "Switch accounts", "R11"], ["Account switcher", "R11", "Add account"]
        for seen, ok, why in (("Account switcher", True, ""), ("accoumt switcher", True, ""), ("Welcome back, Sam", False, "isn't on the screen now"), ("R11", False, "before that step already"), ("nothing", False, "nothing shows")):
            task = self.game("switch account", "the click on 'Switch accounts'", now, before)
            told = self.held(task, seen=seen)
            self.assertEqual(not told, ok, seen)
            self.assertIn(why, told)
            self.assertEqual(bool(task.unseen), not ok)

    def test_it_hears_what_is_new_there(self):
        # Real: "I have switched to the R11 account for you", with the accounts still to choose from.
        told = self.held(self.game("switch account", "the click on 'Switch accounts'", ["Account switcher", "R11", "Add account"], ["Settings", "Switch accounts", "R11"]))
        self.assertIn("New on the screen since then: 'Account switcher', 'Add account'.", told)
        self.assertIn("Does it take another step? Do that now.", told)
        self.assertNotIn("on the screen since then", self.held(self.game("switch account", "the click", ["R11"], None)))  # what was there before isn't known

    def test_asked_once_the_words_only_have_to_be_there(self):
        for seen, proven in (("R11", True), ("picture: R11's page", True), ("Welcome back, Sam", False), ("nothing", False)):
            task = self.game("switch account", "the click on 'R11'", ["R11"], ["R11"], told=True)
            self.assertEqual((self.held(task, seen=seen), not task.unseen), ("", proven), seen)

    def test_an_answer_that_names_whats_new_shows_it_by_itself(self):
        # Real: sent back, and then told to the user with "(I can't see on the screen whether that worked.)", with all of these on it.
        before, now = ["Home", "Charts", "Marketplace", "R11"], ["Home", "Charts", "Marketplace", "Top Trending", "Up-and-Coming", "Top Playing Now", "Account", "R11", "1.1M"]
        told = "I have navigated to the Charts section in Roblox, which displays Top Trending, Up-and-Coming, and Top Playing Now charts."
        for reply, known, ok in ((told, True, True), (told, False, False), ("The Charts are open.", True, False), ("I opened Marketplace, Charts and Home for you.", True, False),
                                 ("I have switched to the R11 account for you.", True, False), ("It has 1.1M players.", True, False), ("Top Trendy games are there.", True, False)):
            task = self.game("click charts", "the click on 'Charts'", now, before if known else None)
            self.assertEqual(not self.held(task, reply=reply, seen="10: button 'Charts'" if known else "nothing"), ok, (reply, known))
            self.assertEqual(not task.unseen, ok)

    def test_what_is_given_as_the_list_has_it_is_known_too(self):
        for seen in ("10: button 'Charts'", '10: words "Charts"', "Charts", "10: button \u201cCharts\u201d"):
            task = self.game("click charts", "the click on 'Charts'", ["Charts", "Games"], ["Charts"], told=True)
            self.assertEqual((self.held(task, seen=seen), task.unseen), ("", None), seen)  # so nothing is added to the answer
            self.assertIn("'Charts" if seen == "Charts" else "Charts", self.held(self.game("click charts", "the click", ["Charts", "Games"], ["Charts"]), seen=seen))

    def test_keys_they_asked_for_by_name_are_done_when_pressed(self):
        for said, keys, reply, ok in (("hold w for 2 seconds then press space 2 times", "w, space, space", "I held W for 2 seconds and pressed Space twice.", True), ("press escape", "esc", "I pressed Escape.", True),
                                      ("hold w for 2 seconds then press space 2 times", "w, space", "I walked forward and jumped.", False), ("click not now", "escape", "I pressed escape, and it's closed.", False),
                                      ("walk in a small square", "w, d, s, a", "I pressed w, d, s and a.", False), ("press blob", "blob", "I pressed blob.", False),
                                      ("press e", "e", "I pressed the E key.", True), ("hold w for 2 seconds", "w", "I held W for 2 seconds.", True), ("press a and d", "a, d", "I pressed A and D.", True),
                                      ("walk to a house", "a", "I walked to a house.", False), ("can I see my inventory", "i", "I opened your inventory.", False)):
            task = self.game(said, f"pressing {keys}", ["Health"], ["Health"], keys=keys)
            self.assertEqual(not self.held(task, reply=reply), ok, (said, reply))

    def test_a_picture_counts_when_the_window_became_another_one(self):
        for changed in (True, False):
            self.assertEqual(not self.held(self.game("click play", "the click on 'Play'", ["Loading"], ["Play"], changed=changed), seen="picture: the game is loading"), changed)

    def test_typed_words_show_it_by_themselves(self):
        self.assertEqual(self.held(self.game("say hello there", "typing 'hello there'", ["Chat", "hello there"], ["Chat"], words="hello there")), "")
        self.assertTrue(self.held(self.game("say hello there", "typing 'hello there'", ["Chat"], ["Chat"], words="hello there")))

    def test_another_window_or_one_that_cant_be_read_asks_for_nothing_more(self):
        task = self.game("click play", "the click on 'Play'", ["Play"], ["Play"])
        task.unseen.window = 8
        self.assertEqual((self.held(task), task.unseen), ("", None))
        self.assertEqual(self.held(self.game("click play", "the click on 'Play'", [], ["Play"]), seen="Loading"), "")

    def test_every_click_there_has_to_be_shown(self):
        for judged, page in ((None, False), (False, False), (True, False), (True, True)):
            task = in_game("click play", emit=None)
            task.reading = Reading(["Play"])

            def click(*a, **k):
                self.assertTrue(k["bare"])
                agent.TASK.judged, agent.TASK.new_page = judged, page
                return {"ok": True}
            with patch.object(agent, "click_in_window", side_effect=click):
                task.click_spot("Game", 460, 240, "Play", False, {}, False)
            self.assertEqual((task.unseen.step, task.unseen.changed, task.unseen.before), ("the click on 'Play'", bool(judged and page), ["Play"]))
        self.addCleanup(setattr, agent.TASK, "judged", None)



class HeldAgainstAPicture(Done):
    """What no words on the screen show is looked at by a small model that didn't do the work. Real: "guided the character to the house", with the character still in front of the gap; and
    "I jumped over it", when it had fallen in."""

    def setUp(self):
        self.asked, self.says = [], ("unclear", "")
        for p in (patch.object(desktop_apps, "_capture", return_value=(b"PNG", False)), patch.object(live_mode.Task, "title", return_value="Game"),
                  patch.object(live_mode.small_ask, "shown", side_effect=lambda *about: self.asked.append(about) or self.says)):
            p.start()
            self.addCleanup(p.stop)

    def test_it_is_so(self):
        self.says = "yes", "The character stands at the door of the house."
        for seen in ("picture: the character is at the house", "nothing"):
            task = self.game("walk to the house", "pressing d", ["Lives 3"], ["Lives 3"])
            self.assertEqual((self.held(task, seen=seen), task.unseen), ("", None))  # with no second round
        self.assertEqual(("walk to the house", "I have done it.", b"PNG"), (self.asked[0][0], self.asked[0][2], self.asked[0][4]))

    def test_it_isnt_so(self):
        self.says = "no", "the character is still left of the gap"
        for more in ({}, {"changed": True}, {"told": True}):  # also when most of the window was another one at once, and when it was asked before
            task = self.game("jump over the gap", "pressing space", ["Lives 3"], ["Lives 3"], **more)
            told = self.held(task, seen="picture: the character is over the gap")
            self.assertIn("The character is still left of the gap.", told)
            self.assertTrue(task.unseen)

    def test_after_a_few_times_the_user_is_told(self):
        self.says = "no", "The character is in the gap."
        task = self.game("jump over the gap", "pressing space", ["Lives 3"], ["Lives 3"])
        for _ in range(live_mode.LOOKED_MOST):
            self.assertTrue(self.held(task, seen="picture: it's over"))
        self.assertEqual("", self.held(task, seen="picture: it's over"))
        self.assertTrue(task.unseen and task.unseen_told is task.done)  # NOT_SEEN goes with the answer
        self.assertEqual(live_mode.LOOKED_MOST, len(self.asked))
        task.done = []  # another task
        self.assertTrue(self.held(task, seen="picture: it's over"))

    def test_words_that_show_it_need_no_picture(self):
        self.says = "no", "Nothing."
        self.assertEqual("", self.held(self.game("switch account", "the click", ["Account switcher"], ["Settings"]), seen="Account switcher"))
        self.assertEqual("", self.held(self.game("write hello", "typing", ["hello"], [], words="hello")))
        self.assertEqual([], self.asked)

    def test_a_long_task_and_a_drawing_get_the_last_look(self):
        task = self.game("jump over the gap", "pressing space", ["Lives 3"], ["Lives 3"])
        task.done = ["step"] * live_mode.last_look.FROM
        task.to_prove("pressing space", Reading(["Lives 3"]))
        self.held(task)
        with patch.object(live_mode.Task, "pictured", return_value=True):
            self.held(self.game("draw a cat", "the drag", ["Pen"], ["Pen"]))
        with patch.object(live_mode.Task, "title", return_value="My api key"):
            self.held(self.game("open it", "the click", ["Pen"], ["Pen"]))
        self.assertEqual([], self.asked)

class NoQuestions(unittest.TestCase):
    def test_windows_isnt_asked_for_a_button_it_doesnt_know(self):
        for bare in (True, False):
            with patch.object(agent, "target_window", return_value=(7, None)), patch.object(agent.desktop_keys, "title", return_value="Game"), patch.object(agent.desktop_keys, "program", return_value="game.exe"), \
                    patch.object(agent, "final_at", return_value="") as safe, patch.object(agent, "press_in", return_value=None) as asked, patch.object(agent, "on_show", return_value=True), \
                    patch.object(agent, "show_buddy"), patch.object(agent, "window_sample", return_value=b"same"), patch.object(agent, "spot_look", return_value=(b"", ())), \
                    patch.object(agent, "with_screenshot", side_effect=lambda hwnd, r, *a: r), patch.object(agent, "log_line"), patch.object(agent.answer_memory, "record_action"), \
                    patch.object(agent.chrome_agents, "press_at", return_value=None), patch.object(desktop_apps, "click", return_value={"ok": True}), patch.object(agent, "click_did_nothing", return_value=False):
                agent.TASK.spots, agent.TASK.streak = [], ("", 0)
                agent.click_in_window("Game", 463, 161, "Play", False, lambda *a, **k: None, "press play", by_eye=True, bare=bare)
            self.assertEqual((asked.called, safe.called, agent.TASK.judged), (not bare, True, True))  # a send or delete button there is still found
        self.addCleanup(setattr, agent.TASK, "judged", None)
        self.addCleanup(setattr, agent.TASK, "waited", False)


if __name__ == "__main__":
    unittest.main()
