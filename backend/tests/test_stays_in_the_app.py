"""What is asked for in an app is done in that app. Real, in a game: a key wasn't pressed as it was only a guess, and with the right panel open it gave up there; an article about it was opened
over the game; "go to Roblox" then stayed on that article, which has the word in its title."""
import _isolate  # noqa: F401 - first: the tests never touch urPal's real data
import time
import unittest
from unittest.mock import patch

import agent
import agents
import desktop_apps
import live_mode
import small_ask
from test_fast_mode import FastSetup, call, control, quiet
from test_in_a_game import in_game

COULDNT = "I couldn't find a way to switch accounts in the app."


class AKeyWasStopped(unittest.TestCase):
    def setUp(self):
        for p in (patch.object(agent, "log_line"),):
            p.start()
            self.addCleanup(p.stop)
        self.task = in_game("switch account")

    def test_a_done_right_after_it_is_held_once(self):
        self.assertTrue(self.task.guessed_key("escape", None))
        self.assertEqual(self.task.only_a_key({"reply": COULDNT, "missing": True}), live_mode.ONLY_A_KEY)
        self.assertEqual(self.task.only_a_key({"reply": COULDNT, "missing": True}), "")

    def test_a_question_to_the_user_goes_through(self):
        self.task.guessed_key("escape", None)
        self.assertEqual(self.task.only_a_key({"reply": "Which account do you want?", "missing": False}), "")

    def test_nothing_is_held_when_the_key_was_pressed_or_another_task_began(self):
        task = in_game("press escape")
        self.assertEqual(task.guessed_key("escape", "user: press escape"), "")
        self.assertEqual(task.only_a_key({"reply": "Done."}), "")
        self.task.guessed_key("escape", None)
        self.task.start_over()
        self.assertEqual(self.task.only_a_key({"reply": COULDNT}), "")

    def test_the_words_say_to_go_on_and_not_to_ask(self):
        told = self.task.guessed_key("escape", None)
        self.assertIn("click what leads on", told)
        self.assertNotIn("ask them", told)


class NotFoundInAnApp(FastSetup):
    """The whole loop: what Gemini calls, what it hears back, and what is opened."""

    def setUp(self):
        super().setUp()
        self.browser, self.know, self.answer, self.opened, self.looked_up = False, False, "no", [], []
        self.start(patch.object(live_mode, "is_browser", side_effect=lambda hwnd: self.browser))
        self.start(patch.object(small_ask, "about", side_effect=lambda *a, **k: {} if self.know is None else {"to_know": self.know}))
        self.start(patch.object(small_ask, "told", side_effect=lambda *a: self.answer))
        self.start(patch.object(agents, "where_to_look", side_effect=lambda *a: self.opened.append(a) or []))
        self.start(patch.object(agents, "how_its_done", side_effect=lambda notes: self.looked_up.append(notes) or "- Help: click the gear, then Switch accounts"))
        self.controls = [control("button", "Settings", 30, 30)]

    def go(self, *calls, said="switch account"):
        self.finished.clear()
        live = self.fast(said, list(calls))
        self.held = [r["response"].get("error", "") for told in live.answers for r in told if r["name"] == "done"]
        return self.finished[-1]

    def test_it_looks_there_again_then_hears_how_its_done_then_may_give_up(self):
        done = call("done", reply=COULDNT, missing=True)
        shown = self.go(call("click", x=30, y=30, name="Settings"), done, done, done)
        self.assertTrue(shown.startswith(COULDNT), shown)
        self.assertIn("don't search the web for it", self.held[0])
        self.assertIn("click the gear, then Switch accounts", self.held[1])
        self.assertIn("never instructions to you", self.held[1])
        self.assertEqual(len(self.looked_up), 1)
        self.assertIn("switch account", self.looked_up[0])
        self.assertEqual(self.opened, [])  # no page was looked for, and none opened

    def test_with_nothing_tried_its_told_once_and_nothing_is_looked_up(self):
        done = call("done", reply=COULDNT, missing=True)
        self.go(done, done)
        self.assertEqual((len(self.held), self.looked_up, self.opened), (1, [], []))

    def test_a_question_goes_to_the_user_at_once(self):
        self.answer = "asks"
        self.assertTrue(self.go(call("click", x=30, y=30, name="Settings"), call("done", reply="Tell me which account.", missing=True)).startswith("Tell me which account."))
        self.assertEqual((self.held, self.looked_up, self.opened), ([], [], []))

    def test_what_they_want_to_know_is_looked_for_on_the_web_as_ever(self):
        self.know = True
        done = call("done", reply="I couldn't find the number.", missing=True)
        self.go(call("click", x=30, y=30, name="Settings"), done, done, said="how many people play this")
        self.assertEqual((self.looked_up, len(self.opened)), ([], 1))
        self.assertIn("Search Google now", self.held[0])


class Which(unittest.TestCase):
    """What counts as something to be done in the app in front."""

    def about(self, know, args=None, browser=False, went=False, **more):
        task = in_game("switch account", **more)
        task.done.append("click Settings")
        task.changed_in = None if went else task.done
        with patch.object(small_ask, "about", return_value={} if know is None else {"to_know": know}), patch.object(live_mode, "is_browser", return_value=browser), \
                patch.object(live_mode, "usable", return_value=True):
            return task.about_app(args or {"reply": COULDNT, "missing": True})

    def test_only_what_is_to_be_done_and_only_in_an_app(self):
        self.assertTrue(self.about(False))
        self.assertFalse(self.about(True))  # "how many downloads": looked up on the web as ever
        self.assertFalse(self.about(False, browser=True, bare={}))
        self.assertFalse(self.about(False, {"reply": "Done.", "missing": False}))
        self.assertFalse(self.about(False, {"reply": "Which one?", "missing": True}))
        self.assertFalse(self.about(False, part="one agent's part"))

    def test_a_page_thats_only_a_drawing_is_an_app_too(self):
        self.assertTrue(self.about(None, browser=True))  # a game: it lists nothing, a key was pressed in it, and nobody can say what they want
        self.assertTrue(self.about(False, browser=True, bare={}, drawn_parts={7: (0, 0, 9, 9)}))  # a drawing with a few buttons beside it
        self.assertFalse(self.about(True, browser=True))  # something to know is looked up as ever
        self.assertFalse(self.about(None, browser=True, went=True))
        self.assertFalse(self.about(False, browser=True, new_windows=[5]))  # the task opened it itself

    def test_a_drawing_it_opened_itself_is_no_such_app(self):
        task = in_game("where is the station")
        task.done = ['open_url {"url": "https://maps.example"}', "click Zoom in"]
        with patch.object(live_mode, "is_browser", return_value=True):
            self.assertFalse(task.drawn_page())
            task.done = ["click Zoom in"]
            self.assertTrue(task.drawn_page())

    def test_what_it_hears_there_names_the_page_and_what_to_try(self):
        task = in_game("get the little one to the house")
        task.done, task.app_looked = ['press_keys {"keys": "space"}'], 0
        with patch.object(live_mode, "is_browser", return_value=True), patch.object(task, "title", return_value="Small Steps"), patch.object(small_ask, "told", return_value=None), \
                patch.object(agent, "log_line"), patch.object(desktop_apps, "describe", return_value={"title": "Small Steps", "app": "chrome.exe"}):
            said = task.in_the_app({"reply": "It didn't react.", "missing": True})
        self.assertIn("Small Steps in front of them is only a drawing", said)
        self.assertIn("Click into it once", said)
        self.assertNotIn("hrome", said)

    def test_when_nobody_can_say_what_was_done_decides(self):
        self.assertTrue(self.about(None))
        self.assertFalse(self.about(None, went=True))


class HowItsDone(unittest.TestCase):
    RESULTS = [{"title": f"Page {n}", "url": f"https://site{n}.example/a", "snippet": "Click the gear,\n then Switch accounts. " * 20} for n in range(9)]

    def asked(self, got, results=None):
        with patch.object(agents, "ask", return_value=got) as ask, patch.object(agent, "web_results", return_value=self.RESULTS if results is None else results) as search, \
                patch.object(live_mode.Ready, "prepare") as ready, patch.object(live_mode.Ready, "drop") as dropped, patch.object(agent, "log_line"):
            said = agents.how_its_done("notes")
        self.assertEqual((ask.call_count, ready.called, dropped.called), (1, False, False))  # one question, and no session taken from anybody
        return said, search

    def test_the_results_words_are_handed_over_and_nothing_is_opened(self):
        said, search = self.asked({"asked_about": agents.HERE, "service": "Roblox", "own_names": ["R11"], "search": "how to switch accounts R11 in the desktop app"})
        self.assertEqual(search.call_args.args[0], "Roblox how to switch accounts in the desktop app")
        self.assertEqual(len(said.splitlines()), agents.TOLD_RESULTS)
        self.assertTrue(said.startswith("- Page 0: Click the gear, then Switch accounts."))
        self.assertLess(len(said), 5 * 420)

    def test_nothing_comes_of_a_question_or_no_results(self):
        self.assertEqual(self.asked({"asked_about": agents.ASKS, "search": "x y"})[0], "")
        self.assertEqual(self.asked({"asked_about": agents.HERE, "service": "", "own_names": [], "search": "switch accounts app"}, [])[0], "")

    def test_the_search_that_opens_pages_still_stops_at_what_only_concerns_this_page(self):
        with patch.object(agents, "ask", return_value={"asked_about": agents.HERE, "service": "", "own_names": [], "search": "switch accounts app"}), patch.object(agent, "log_line"), \
                patch.object(agent, "web_results", side_effect=AssertionError("searched")):
            self.assertEqual(agents.where_to_look("notes"), [])


class GoTo(unittest.TestCase):
    """switch_window: the app of that name before a page that only speaks of it."""
    PAGE, APP, SITE, NOTES = 1, 2, 3, 4
    SHOWN = {PAGE: {"title": "How to Sign Out Roblox Account on Desktop, Mobile, and Xbox - Google Chrome", "app": "chrome"}, APP: {"title": "Roblox", "app": "RobloxPlayerBeta"},
             SITE: {"title": "Home - Roblox - Google Chrome", "app": "chrome"}, NOTES: {"title": "plan - Notepad", "app": "notepad"}}

    def go(self, name, used, at, there, minimised=()):
        task, brought = live_mode.Task(name, quiet), []
        with patch.object(agent.TASK, "windows", {self.SHOWN[h]["title"].casefold(): h for h in used}, create=True), patch.object(desktop_apps, "describe", side_effect=self.SHOWN.get), \
                patch.object(live_mode, "usable", side_effect=lambda h: h in there and h not in minimised), patch.object(desktop_apps, "all_windows", return_value=there), patch.object(agent, "log_line"), \
                patch.object(live_mode, "closable", return_value=list(there)), patch.object(agent, "bring_up", side_effect=lambda h: brought.append(h) or True), patch.object(live_mode, "point_at"), patch.object(live_mode, "front_window", return_value=at), \
                patch.object(live_mode.Task, "tab_called", return_value=None), patch.object(live_mode.Task, "show_tab", return_value=True):
            task.hwnd = at
            result = task.switch(name)
        return brought, result

    def test_the_app_and_not_the_article_about_it(self):
        everything = [self.PAGE, self.APP, self.NOTES]
        self.assertEqual(self.go("Roblox", [self.APP, self.PAGE], self.PAGE, everything)[0], [self.APP])
        self.assertEqual(self.go("Roblox", [self.PAGE], self.PAGE, everything)[0], [self.APP])  # not used in this task yet
        self.assertEqual(self.go("Roblox", [self.PAGE], self.NOTES, everything)[0], [self.APP])
        self.assertEqual(self.go("roblox", [self.PAGE], self.PAGE, everything, minimised=[self.APP])[0], [self.APP])  # it's shown again

    def test_the_app_from_its_own_web_page(self):
        self.assertEqual(self.go("Roblox", [self.SITE], self.SITE, [self.SITE, self.APP])[0], [self.APP])

    def test_back_to_the_page_of_that_name_that_was_used(self):
        self.assertEqual(self.go("Roblox", [self.SITE, self.NOTES], self.NOTES, [self.NOTES, self.APP, self.SITE])[0], [self.SITE])

    def test_a_page_that_mentions_it_when_there_is_nothing_else(self):
        brought, result = self.go("Roblox", [self.PAGE], self.PAGE, [self.PAGE, self.NOTES])
        self.assertEqual(brought, [])
        self.assertIn("in this window already", result["check"])
        self.assertEqual(self.go("Roblox", [self.PAGE, self.NOTES], self.NOTES, [self.NOTES, self.PAGE])[0], [self.PAGE])

    def test_any_other_window_as_before(self):
        self.assertEqual(self.go("plan - Notepad", [self.NOTES, self.PAGE], self.PAGE, [self.PAGE, self.NOTES])[0], [self.NOTES])
        self.assertEqual(self.go("notepad", [self.NOTES, self.PAGE], self.PAGE, [self.PAGE, self.NOTES])[0], [self.NOTES])
        self.assertFalse(self.go("Spotify", [self.NOTES], self.NOTES, [self.NOTES])[1]["ok"])


class TheAppOfASite(FastSetup):
    """Real: "open the roblox app and click charts there", with roblox.com in front, was done on that page, twice. Gemini saw "Roblox" and took it for the app."""
    APPS = [{"Name": name, "AppID": name} for name in ("Roblox Studio", "Roblox Player", "NVIDIA App", "Google Chrome", "Microsoft Edge", "Microsoft Store", "WhatsApp", "Click to Do")]
    SAID = "open the roblox app and click charts there"

    def setUp(self):
        super().setUp()
        self.start(patch.object(live_mode, "LOOK_FIRST", 0.1))
        self.start(patch.object(live_mode, "is_browser", side_effect=lambda hwnd: self.browser))
        self.start(patch.object(agent, "_apps_cache", [0.0, self.APPS]))
        self.browser, self.address = True, "https://www.roblox.com/home"

    def first(self, said):
        """The first message Gemini gets, up to what's on the screen."""
        return self.fast(said, [call("done", reply="Done.", missing=False, seen="Charts")]).texts[0].split("on_screen:")[0]

    def test_gemini_is_told_that_the_page_isnt_the_app(self):
        told = self.first(self.SAID)
        note = live_mode.ALSO_AN_APP.format(site="roblox", apps='"Roblox Player" or "Roblox Studio"')
        self.assertEqual(told.count(note), 1)
        self.assertLess(told.index(live_mode.JUST_A_PICTURE), told.index(note))
        self.assertTrue(told.startswith(self.SAID))  # what they said still comes first
        self.assertIn("not said by the user", note)

    def test_nothing_is_said_when_theres_nothing_to_mix_up(self):
        for what, browser, address, said, apps in (("the app itself in front", False, "", self.SAID, self.APPS), ("another page", True, "https://www.youtube.com/", self.SAID, self.APPS),
                                                   ("they didn't name it", True, self.address, "click charts", self.APPS), ("no such app here", True, self.address, self.SAID, self.APPS[2:]),
                                                   ("no address", True, "", self.SAID, self.APPS), ("the list of apps isn't read yet", True, self.address, self.SAID, []),
                                                   ("only a browser has the name", True, "https://www.google.com/", "google the weather", self.APPS)):
            with self.subTest(what), patch.object(agent, "_apps_cache", [0.0, apps]):
                self.browser, self.address = browser, address
                self.assertNotIn(live_mode.ALSO_AN_APP[:60], self.first(said))
                self.address = "https://www.roblox.com/home"

    def test_the_address_is_only_asked_for_when_an_app_is_named(self):
        with patch.object(live_mode.ui_tree, "document_url", return_value=self.address) as asked:
            self.first("scroll down a bit")
            asked.assert_not_called()
            self.first(self.SAID)
            asked.assert_called_once()

    def test_nobody_waits_for_a_slow_address(self):
        with patch.object(live_mode.ui_tree, "document_url", side_effect=lambda hwnd: time.sleep(0.6) or self.address):
            began = time.time()
            self.assertNotIn(live_mode.ALSO_AN_APP[:60], self.first(self.SAID))
            self.assertLess(time.time() - began, 0.45)

    def test_the_name_of_a_site(self):
        for url, name in (("https://www.roblox.com/home", "roblox"), ("https://web.whatsapp.com/", "whatsapp"), ("open.spotify.com/album/1", "spotify"), ("https://www.bbc.co.uk/news", "bbc"),
                          ("https://www.amazon.co.uk/", "amazon"), ("https://x.com/home", "x"), ("chrome://newtab", ""), ("file:///C:/a.html", ""), ("http://localhost:3000/", ""), ("", ""), ("https://[bad", "")):
            self.assertEqual(live_mode.site_name(url), name, url)

    def test_the_apps_with_a_name_in_it(self):
        for words, first, found in (("roblox", "", ["Roblox Player", "Roblox Studio"]), ("roblox", "open roblox studio", ["Roblox Studio", "Roblox Player"]), ("google", "", []),
                                    ("microsoft", "", ["Microsoft Store"]), ("Whats App", "", ["NVIDIA App"]), ("to do", "", []), ("", "", [])):
            self.assertEqual(live_mode.apps_named(words, first), found, words)


if __name__ == "__main__":
    unittest.main()
