"""The app around the tasks: its island and cards, the tray that quits it, the installer that asks for the key."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import library

REPO = Path(__file__).resolve().parents[2]


def text(path):
    return (REPO / path).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "needs node")
class WhatTheBackendSends(unittest.TestCase):
    def events(self, *pieces):
        ran = subprocess.run(["node", "--no-warnings", str(Path(__file__).with_name("event_lines.mjs")), str(REPO / "frontend/project/lib/jarvis/backend.ts")],
                             input=json.dumps(pieces), capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(ran.returncode, 0, ran.stderr[-600:])
        return json.loads(ran.stdout)

    def test_a_line_that_cant_be_read_does_not_end_the_task(self):
        # The page said "Couldn't reach urPal", while the task went on behind it.
        good, last = {"type": "status", "label": "Opening"}, {"type": "reply", "text": "Done."}
        self.assertEqual(self.events(json.dumps(good) + "\n", '{"type": "stat\n', "\n", json.dumps(last)), [good, last])
        self.assertEqual(self.events(json.dumps(good)[:9], json.dumps(good)[9:] + "\n" + json.dumps(last)[:7]), [good])  # cut off at the very end


class FastApp(unittest.TestCase):
    def test_the_first_card_says_what_is_shared_and_cancel_only_stops_the_setup(self):
        fast, page = text("frontend/project/components/jarvis/fast-mode.tsx"), text("frontend/project/components/jarvis/jarvis-island.tsx")
        card = fast[fast.index("export function FastConsent"):]
        card = card[:card.index("\n}\n")]
        for said in ("Google&apos;s Gemini sees the window urPal works in", "With a free key, Google may use that to improve its products", "Risky steps still ask you first",
                     "Cancel only stops the setup. urPal stays on your PC: click its eyes any time to start again."):
            self.assertIn(said, card)
        self.assertEqual(re.findall(r'className="pond-card-(?:first|second)">([^<]+)<', card), ["Cancel", "OK, start"])
        self.assertIn("onCancel={() => setAsking(false)} onContinue={agree}", page)
        left = page[page.index("// Cancel was pressed"):page.index("<ChromeConnect")]
        self.assertIn("onClick={() => setAsking(true)}", left)  # the eyes bring the card back
        self.assertIn("inert", left)  # and nothing else works before the OK
        self.assertLess(page.index("if (!agreed) return setAsking(true)"), page.index("void send(VOICE_PROMPT"))  # the voice shortcut neither

    def test_the_first_card_does_not_wait(self):
        # It came about 3 s after the start, behind a greeting that was never on the small island.
        page = text("frontend/project/components/jarvis/jarvis-island.tsx")
        self.assertIn("void loadPrefs().then(() => { if (live && prefValue(FAST_OK) !== 'on') setAsking(true) })", page)

    def test_a_click_on_the_eyes_puts_the_cursor_in_the_box(self):
        self.assertIn('onClick={() => box.current?.focus()} className="fast-eyes"', text("frontend/project/components/jarvis/fast-mode.tsx"))

    def test_the_launcher_quits_from_the_tray(self):
        launcher = text("backend/Launcher.cs")
        self.assertIn('appName = "Fast urPal"', launcher)
        self.assertIn('Items.Add("Quit " + appName', launcher)

    def test_more_opens_the_whole_answer_on_the_island(self):
        fast = text("frontend/project/components/jarvis/fast-mode.tsx")
        self.assertIn("setExpanded(!expanded)", fast)
        self.assertIn("{expanded ? 'Less' : 'More'}", fast)

    def test_done_goes_as_soon_as_the_user_speaks(self):
        page, island = text("frontend/project/lib/jarvis/use-jarvis.ts"), text("frontend/project/components/jarvis/fish-view.tsx")
        speaking = page[page.index("event.type === 'speaking'"):page.index("event.type === 'said'")]
        self.assertIn("said: '', speaking: true", speaking)
        self.assertIn("at === saidAt.current", speaking)  # never the answer that came after it
        self.assertNotIn("buddy hush", speaking)  # a cough doesn't take the whole answer away: urPal's own bubble waits for words
        self.assertIn("speaking ? 'Listening'", island)  # not "Say something" to somebody who's talking

    def test_the_koi_darts_off_with_every_finished_step(self):
        page, island, fish = (text(f"frontend/project/{name}") for name in ("lib/jarvis/use-jarvis.ts", "components/jarvis/fish-view.tsx", "lib/jarvis/fish.ts"))
        self.assertIn("new CustomEvent('urpal-did', { detail: event.who ?? 0 })", page)
        self.assertIn("window.addEventListener('urpal-did', stepped)", island)
        self.assertIn("window.cancelAnimationFrame(this.frame)", fish[fish.index("  destroy() {"):])  # nothing runs once it's the orb again

    def test_everything_urpal_says_comes_up_in_the_bubble_not_on_the_island(self):
        page, buddy = text("frontend/project/lib/jarvis/use-jarvis.ts"), text("backend/Buddy.cs")
        for told in ("say(event.text)", "say(words)", "say(event.message)"):
            self.assertIn(told, page)
        self.assertNotIn("say step", page)  # urPal's own steps aren't shown, only its agents' and the answer
        self.assertNotIn("Say(part[4], false)", buddy)
        for part in ('part[1] == "say"', 'part[1] == "hush"'):
            self.assertIn(part, buddy)
        fast = text("frontend/project/components/jarvis/fast-mode.tsx")
        self.assertNotIn("setSteps", fast)  # no list of steps on the island
        self.assertNotIn("|| view === 'reply'", fast)  # an answer doesn't open it by itself
        self.assertIn("high ? under - lower * scale : ", buddy)  # with agents at work: right under the island
        self.assertIn("highNext = false; Hush()", buddy)  # a new task: in the middle again
        self.assertIn("high = highNext;", buddy)  # moves with the next thing it says, never while it's being read
        self.assertIn("black = isAnswer && BrightBehind();", buddy)  # white on a dark screen, black on a bright one
        self.assertIn("area.Height * Low", buddy)  # a little below the middle, as high as the agents' (cursors.py, LOW)

    def test_the_closed_island_always_shows_pals_eyes(self):
        # With the answer still in it, the closed orb showed the answer's empty corner: an orange dot without eyes.
        self.assertIn("reply && asked ? 'reply' : 'idle'", text("frontend/project/components/jarvis/fast-mode.tsx"))

    def test_a_question_is_a_bubble_the_window_lets_clicks_into(self):
        bubble = text("frontend/project/components/jarvis/approval-bubble.tsx")
        self.assertIn("<ApprovalBubble", text("frontend/project/components/jarvis/fast-mode.tsx"))
        self.assertIn('<dialog open aria-label="urPal needs your answer"', bubble)
        self.assertIn("querySelectorAll('dialog[open]", text("backend/Launcher.cs"))
        self.assertIn("useApproval(message, onDecide)", bubble)  # the safety pause and the shortcuts

    def test_installer_key_screen_has_three_buttons_and_keeps_shared_data(self):
        fast = text("installer/FastSetupUi.cs")
        for part in ('"How?"', '"Continue"', "https://aistudio.google.com/apikey", '"Install Fast urPal"', '"Cancel"', '"Install"'):
            self.assertIn(part, fast)
        self.assertIn("new FastSetupForm()", text("installer/Installer.cs"))
        self.assertIn("FastSetupUi.cs", text("installer/build.ps1"))
        setup = text("installer/Installer.cs")
        self.assertIn('Name = "Fast urPal"', setup)
        self.assertIn('Exe = "Fast urPal.exe"', setup)
        self.assertIn('OtherInstallDir = Path.Combine(Programs, "urPal")', setup)
        self.assertIn("!Directory.Exists(OtherInstallDir)", setup)  # an older urPal beside it keeps its key

    def test_the_installer_is_a_card_of_koi_water_with_nothing_behind_it(self):
        fast, build = text("installer/FastSetupUi.cs"), text("installer/build.ps1")
        for part in ("p.ExStyle |= 0x80000", "UpdateLayeredWindow(Handle", "RoundCorners();", "water.Paint("):  # only what's painted is there
            self.assertIn(part, fast)
        self.assertEqual(build.count("KoiWater.cs"), build.count("FastSetupUi.cs"))  # the setup and its uninstaller
        self.assertIn("Koi", text("installer/KoiWater.cs"))

    def test_the_installer_and_the_app_have_one_version(self):
        setup = re.search(r'Version = "([^"]+)"', text("installer/Installer.cs")).group(1)
        self.assertIn(f'AssemblyVersion("{setup}.0")', text("installer/Installer.cs"))
        self.assertEqual(text("backend/version.txt").strip(), setup)  # the update check goes by it

    def test_every_card_has_koi_water(self):
        page = text("frontend/project/components/jarvis/jarvis-island.tsx")
        for part in ("<FastConsent look={look}", "<ChromeConnect look={look}", "<UpdatePopup update={update} look={look}"):
            self.assertIn(part, page)
        for card in ("fast-mode", "chrome-connect", "update-popup"):
            self.assertIn("<PondCard", text(f"frontend/project/components/jarvis/{card}.tsx"), card)
        # The window is cut out along the dialog's own round edge: a square one showed dark corners round the card.
        self.assertIn("rounded-[26px]", text("frontend/project/components/jarvis/update-popup.tsx"))

    def test_connect_chrome_comes_for_an_old_copy_and_goes_when_chrome_reports(self):
        # The extension first reports up to 30 s after urPal starts: a Chrome that was fine got the card at every start, and one with an old copy never.
        card, page = text("frontend/project/components/jarvis/chrome-connect.tsx"), text("frontend/project/components/jarvis/jarvis-island.tsx")
        self.assertIn("ok: Boolean(chrome?.ok) && !old && !updating", card)
        self.assertIn("const wasThere = step === 'ask' && chrome.ok", card)
        self.assertIn("if (chrome.old || !known) return ask()", card)
        self.assertIn("setPrefValue(CHROME_OK, 'on')", page)
        self.assertIn("onDone={chromeIsOk}", page)
        self.assertRegex("urpal-chrome-ok", r"^urpal-[a-z-]{1,24}$")  # a name the backend keeps (library.set_prefs)
        self.assertIn("CHROME_OK = 'urpal-chrome-ok'", card)

    def test_urpals_own_moving_water_is_not_in_the_pictures_it_takes(self):
        # A page under a pond that never stands still never "finished loading", and the pond hid what's under it.
        launcher, fast = text("backend/Launcher.cs"), text("frontend/project/components/jarvis/fast-mode.tsx")
        self.assertIn("postToLauncher(`pictures ${working ? 'without' : 'with'} island`)", fast)
        self.assertIn("SetWindowDisplayAffinity(window.Handle, unseen && !recorded.Checked ? 0x11u : 0u)", launcher)
        told = launcher[launcher.index('text.StartsWith("pictures ")'):]
        self.assertLess(told.index("message.Source.StartsWith(address"), told.index("unseen = text =="))  # only urPal's own page may say so

    def test_the_drawing_never_keeps_the_answer_waiting(self):
        page = text("frontend/project/lib/jarvis/use-jarvis.ts")
        self.assertLess(page.index("say(words)"), page.index("draw(words)"))  # the answer is up before the drawing is asked for
        self.assertLess(page.index("say(event.text)\n            if (fast) draw"), page.index("event.type === 'done'"))
        self.assertNotIn("await library", page)
        heard = page[page.index("event.type === 'heard'"):page.index("event.type === 'level'")]
        self.assertIn("wipe()", heard)  # it goes when the next request is heard
        card = page[page.index("event.type === 'approval')"):]
        self.assertIn("wipe()", card[:80])  # and makes room for a card
        self.assertNotIn("event.message)", page[page.index("draw(words)") - 200:page.index("draw(words)")])

    def test_the_page_can_draw_every_kind_of_picture(self):
        import drawing
        page = text("frontend/project/lib/jarvis/picture-layouts.ts")
        kinds = page[page.index("export type Kind = "):].split("\n")[0]
        self.assertEqual([kind.strip(" '") for kind in kinds.split("=")[1].split("|")], list(drawing.KINDS))
        for kind in drawing.KINDS:
            self.assertRegex(page, rf"\n  {kind}\(")

    def test_the_voice_introduction_comes_after_chrome_and_keeps_the_island_open(self):
        page, fast, intro = (text(f"frontend/project/components/jarvis/{name}.tsx") for name in ("jarvis-island", "fast-mode", "voice-intro"))
        self.assertIn(".finally(() => setChromeKnown(true))", page)
        self.assertIn("if (!chromeKnown || chromeAsk || loading || status !== 'idle' || voiceShown.current || !voiceIntroDue(prefValue)) return", page)
        self.assertIn("|| asked || !!onSkipVoice", fast)
        self.assertIn("Skip for later", intro)
        self.assertIn("setPrefValue(VOICE_INTRO, 'done')", page)
        self.assertRegex("urpal-voice-intro", library.PREF_NAME)
        self.assertIn("!voiceIntro && !picture", page)  # the update card waits: both would be in the same place

    def test_the_send_button_and_the_dots_stay_where_they_are_when_the_words_need_more_lines(self):
        fast = text("frontend/project/components/jarvis/fast-mode.tsx")
        self.assertIn('className="flex min-h-[48px] items-start', fast)
        self.assertNotIn('className="flex min-h-[48px] items-end', fast)

    def test_build_refuses_a_key_in_the_shipped_app(self):
        build = text("installer/build.ps1")
        self.assertIn("is not empty. Remove the key first.", build)

    def test_the_fast_app_never_works_in_its_own_window(self):
        # Fast urPal.exe's island was taken for the window to work in ("window: Fast urPal" in the log).
        import desktop_apps
        for program in ("urpal.exe", "fast urpal.exe", "Fast urPal.exe", "e.a.s.y-j.a.r.v.i.s.exe"):
            self.assertTrue(desktop_apps.is_urpal(program), program)
        for program in ("chrome.exe", "explorer.exe", "", None):
            self.assertFalse(desktop_apps.is_urpal(program), program)

    def test_older_apps_on_the_same_page_never_take_our_releases(self):
        self.assertIsNone(library.parse_version("fast-v0.1.0"))


if __name__ == "__main__":
    unittest.main()
