"""0.9.5: island settings that survive restarts (issue #18), Report a problem, and Update now."""
import hashlib
import io
import json
import tempfile
import os
import ssl
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import library

SETUP = "https://github.com/Sh1fuIs/urPal/releases/download/v9.9.9/urPal-Setup.exe"


class IslandSettings(unittest.TestCase):
    def setUp(self):
        library.set_prefs({name: "" for name in library.prefs()})

    def test_they_are_kept_by_the_backend_not_the_page(self):
        library.handle({"action": "set_prefs", "prefs": {"urpal-quiet": "on", "urpal-move-aside": "off", "urpal-pin": "left"}})
        self.assertEqual(library.handle({"action": "prefs"})[1]["prefs"],
                         {"urpal-quiet": "on", "urpal-move-aside": "off", "urpal-pin": "left"})
        library.set_prefs({"urpal-pin": ""})
        self.assertNotIn("urpal-pin", library.prefs())

    def test_only_island_choices_are_taken(self):
        for bad in [{"theme": "on"}, {"urpal-quiet": "<script>"}, {"urpal-quiet": 1}, ["urpal-quiet"], {f"urpal-x{i}": "on" for i in range(30)}]:
            code, _ = library.handle({"action": "set_prefs", "prefs": bad})
            self.assertNotEqual(code, 200, bad)
        self.assertEqual(library.prefs(), {})

    def test_choices_saved_at_the_same_moment_are_all_kept(self):
        # Turning on Fast urPal saves two choices in one click; each save used to read, change and write the whole
        # set, so the slower one wiped out the other.
        import threading
        import time
        real = library.answer_memory.set_setting

        def slow(name, value):
            time.sleep(0.05)
            real(name, value)

        names = [f"urpal-same-{letter}" for letter in "abcdefgh"]
        with patch.object(library.answer_memory, "set_setting", side_effect=slow):
            saves = [threading.Thread(target=library.set_prefs, args=({name: "on"},)) for name in names]
            for save in saves:
                save.start()
            for save in saves:
                save.join()
        self.assertEqual(library.prefs(), {name: "on" for name in names})


class ReportAProblem(unittest.TestCase):
    def test_private_details_are_hidden(self):
        home = str(Path.home())
        text = library.private_text(f"{home}\\Documents\\cv.docx me@mail.com +91 98765 43210 AIzaSyA1234567890abcdefghijkl 4111111111111111")
        self.assertNotIn(home, text)
        self.assertIn("%USERPROFILE%\\Documents\\cv.docx", text)
        for secret in ["me@mail.com", "98765", "AIzaSy", "4111111111111111"]:
            self.assertNotIn(secret, text)

    def test_the_log_is_one_task(self):
        log = Path(agent.LOG)
        log.parent.mkdir(parents=True, exist_ok=True)
        old = log.read_text(encoding="utf-8") if log.exists() else None
        try:
            log.write_text("2026-12-14 10:00:00 TASK first #0123456789ab\n2026-12-14 10:00:01 REPLY {\"text\": \"one\"} #0123456789ab\n"
                           "2026-12-14 11:00:00 TASK open youtube #0123456789ab\n2026-12-14 11:00:02 STEP open_url -> ok #0123456789ab\n",
                           encoding="utf-8")
            last = library.task_log()
            self.assertTrue(last.startswith("11:00:00 TASK open youtube"))
            self.assertNotIn("first", last)
            self.assertNotIn("#0123456789ab", last)
            self.assertIn("TASK first", library.task_log("first"))
        finally:
            if old is None:
                log.unlink()
            else:
                log.write_text(old, encoding="utf-8")

    def test_github_opens_with_the_report_filled_in_and_nothing_is_sent(self):
        with patch.object(library.webbrowser, "open") as opened, patch.object(library, "urlopen") as net:
            library.handle({"action": "report_problem", "what": "It didn't play the video", "log": "11:00 TASK x"})
        net.assert_not_called()
        url = urlparse(opened.call_args[0][0])
        self.assertEqual(f"{url.scheme}://{url.netloc}{url.path}", "https://github.com/Sh1fuIs/urPal/issues/new")
        fields = parse_qs(url.query)
        self.assertEqual(fields["template"], ["bug.yml"])
        self.assertEqual(fields["expected"], ["It didn't play the video"])
        self.assertEqual(fields["log"], ["11:00 TASK x"])
        self.assertLess(len(opened.call_args[0][0]), 8000)


class UpdateNow(unittest.TestCase):
    BODY = b"setup bytes"

    def release(self, url=SETUP, body=BODY):
        return {"tag_name": "fast-v9.9.9", "assets": [{"name": "FastUrPal-Setup.exe", "browser_download_url": url,
                                                  "digest": "sha256:" + hashlib.sha256(body).hexdigest(), "size": len(body)}]}

    def run_update(self, release, download=BODY):
        def fake_urlopen(request, timeout=0):
            url = request.full_url
            return io.BytesIO(json.dumps(release if isinstance(release, list) else [release]).encode() if url == library.RELEASES_API else download)
        with patch.object(library, "urlopen", side_effect=fake_urlopen), \
             patch.object(library.subprocess, "Popen") as started:
            code, result = library.update_now()
        return code, result, started

    def test_it_downloads_checks_and_runs_setup_quietly(self):
        code, result, started = self.run_update(self.release())
        self.assertEqual((code, result["started"]), (200, True))
        command = started.call_args[0][0]
        self.assertEqual(command[1], "/S")
        self.assertEqual(Path(command[0]).read_bytes(), self.BODY)

    def test_a_changed_download_is_deleted_and_never_run(self):
        code, result, started = self.run_update(self.release(), download=b"something else")
        self.assertEqual(code, 502)
        started.assert_not_called()
        self.assertEqual(list((agent.DATA / "updates").glob("*.exe")), [])

    def test_only_urpals_own_releases(self):
        code, _, started = self.run_update(self.release(url="https://example.com/urPal-Setup.exe"))
        self.assertEqual(code, 502)
        started.assert_not_called()

    def test_a_hand_managed_copy_never_updates_itself(self):
        with patch.object(library, "NO_SELF_UPDATE", Path(__file__)):
            code, _, started = self.run_update(self.release())
        self.assertEqual(code, 409)
        started.assert_not_called()

    def test_it_finds_its_own_newest_release(self):
        def listed(tag, name, **more):
            return {**self.release(url=library.SETUP_FROM + tag + "/" + name), "tag_name": tag, **more} | {"assets": [
                dict(self.release()["assets"][0], name=name, browser_download_url=library.SETUP_FROM + tag + "/" + name)]}
        page = [listed("fast-v0.1.9", "FastUrPal-Setup.exe"), listed("fast-v0.1.10", "FastUrPal-Setup.exe"),
                listed("fast-v0.2.0", "FastUrPal-Setup.exe", prerelease=True), listed("v0.9.8", "urPal-Setup.exe")]
        with patch.object(library, "app_version", return_value=(0, 1, 9)):
            code, result, started = self.run_update(page)
        self.assertEqual((code, result["version"]), (200, "0.1.10"))  # not v0.9.8: that's another, older app
        self.assertEqual(Path(started.call_args[0][0][0]).name, "FastUrPal-Setup-0.1.10.exe")

    def test_it_goes_by_its_own_version(self):
        root = Path(tempfile.mkdtemp())
        (root / "backend").mkdir()
        with patch.object(agent, "ROOT", root):
            self.assertEqual(library.app_version(), (0, 0, 0))
            (root / "backend" / "version.txt").write_text("0.1.9")
            self.assertEqual(library.app_version(), (0, 1, 9))

    # "Update now" said on another laptop to do it by hand, and nothing told why.
    def fetched(self, *answers, start=None, **asset):
        """update_now with the file's answers played one after another: bytes, an error, or (status, bytes, an error after them). Gives (code, result, Popen, the requests for the file, the log)."""
        release, asked, waiting, log = self.release(), [], list(answers), []
        release["assets"][0].update({"url": library.SETUP_ASSET + "123", **asset})

        class Answer(io.BytesIO):
            status, broken = 200, None

            def read(self, most=-1):
                chunk = super().read(most)
                if not chunk and self.broken:
                    raise self.broken
                return chunk

        def fake_urlopen(request, timeout=0):
            if request.full_url == library.RELEASES_API:
                return io.BytesIO(json.dumps([release]).encode())
            asked.append((request.full_url, request.get_header("Range"), request.get_header("Accept")))
            answer = waiting.pop(0) if len(waiting) > 1 else waiting[0]
            if isinstance(answer, Exception):
                raise answer
            status, body, broken = answer if isinstance(answer, tuple) else (200, answer, None)
            found = Answer(body)
            found.status, found.broken = status, broken
            return found
        with patch.object(library, "urlopen", side_effect=fake_urlopen), patch.object(library.subprocess, "Popen", side_effect=start) as started, \
                patch.object(library, "FETCH_WAIT", 0), patch.object(library, "windows_learns", self.learned.append), patch.object(agent, "log_line", side_effect=log.append):
            code, result = library.update_now()
        return code, result, started, asked, log

    def setUp(self):
        self.learned = []  # the addresses Windows was asked to look at

    UNKNOWN = URLError(ssl.SSLCertVerificationError(1, "certificate verify failed: unable to get local issuer certificate"))

    def test_the_file_comes_from_where_the_check_was_answered(self):
        code, result, started, asked, log = self.fetched(self.BODY)
        self.assertEqual((code, result["started"]), (200, True))
        self.assertEqual(asked, [(library.SETUP_ASSET + "123", None, "application/octet-stream")])
        self.assertEqual(Path(started.call_args[0][0][0]).read_bytes(), self.BODY)
        self.assertIn("Setup is started", log[-1])

    def test_a_site_this_pc_doesnt_trust_yet_isnt_the_end(self):
        code, result, _, asked, _ = self.fetched(self.UNKNOWN, self.BODY)
        self.assertEqual((code, result["started"]), (200, True))
        self.assertEqual([url for url, *_ in asked], [library.SETUP_ASSET + "123", SETUP])

    def test_when_neither_is_trusted_it_says_so_at_once_and_the_log_says_why(self):
        code, result, started, asked, log = self.fetched(self.UNKNOWN)
        self.assertEqual((code, len(asked)), (502, 3))  # each asked once, and the last one again after Windows had looked at it: waiting doesn't help
        self.assertEqual(self.learned, [SETUP])
        self.assertIn("didn't finish", result["message"])
        self.assertIn("unable to get local issuer certificate", log[-1])
        started.assert_not_called()

    def test_windows_gets_to_know_the_site_and_then_it_works(self):
        code, result, _, asked, _ = self.fetched(self.UNKNOWN, self.UNKNOWN, self.BODY)
        self.assertEqual((code, result["started"], len(asked)), (200, True, 3))

    def test_the_page_can_ask_how_far_it_is(self):
        self.fetched(self.BODY)
        self.assertEqual(library.handle({"action": "update_progress"}), (200, {"got": len(self.BODY), "size": len(self.BODY)}))

    def test_a_broken_connection_goes_on_where_it_stopped(self):
        for broken in (ConnectionResetError("reset"), TimeoutError("timed out"), None):
            code, result, started, asked, _ = self.fetched((200, self.BODY[:5], broken), (206, self.BODY[5:], None))
            self.assertEqual((code, result["started"]), (200, True), broken)
            self.assertEqual([after for _, after, _ in asked], [None, "bytes=5-"])
            self.assertEqual(Path(started.call_args[0][0][0]).read_bytes(), self.BODY)

    def test_the_whole_file_again_doesnt_end_up_behind_the_first_part(self):
        code, _, started, _, _ = self.fetched((200, self.BODY[:5], ConnectionResetError()), self.BODY)
        self.assertEqual(code, 200)
        self.assertEqual(Path(started.call_args[0][0][0]).read_bytes(), self.BODY)

    def test_it_gives_up_when_nothing_new_comes(self):
        with patch.object(library, "FETCH_PATIENCE", 0.05):
            code, result, started, asked, log = self.fetched((200, self.BODY[:5], ConnectionResetError("cut off")))
        self.assertEqual(code, 502)
        self.assertGreater(len(asked), 1)
        self.assertIn("didn't finish", result["message"])
        self.assertIn("cut off", log[-1])
        started.assert_not_called()
        self.assertEqual(list((agent.DATA / "updates").glob("*.exe")), [])

    def test_an_address_that_says_no_isnt_asked_again(self):
        no = HTTPError(library.SETUP_ASSET + "123", 403, "rate limit exceeded", {}, None)
        code, _, _, asked, _ = self.fetched(no, (200, self.BODY[:5], ConnectionResetError()), (206, self.BODY[5:], None))
        self.assertEqual(code, 200)
        self.assertEqual([url for url, *_ in asked], [library.SETUP_ASSET + "123", SETUP, SETUP])

    def test_a_setup_that_may_not_start_is_said_and_logged(self):
        code, result, _, _, log = self.fetched(self.BODY, start=OSError(22, "the file contains a virus or potentially unwanted software", None, 225))
        self.assertEqual(code, 502)  # the card got no answer at all
        self.assertIn("Windows or a virus scanner", result["message"])
        self.assertIn("potentially unwanted software", log[-1])
        self.assertEqual(list((agent.DATA / "updates").glob("*.exe")), [])

    def test_only_its_own_address_counts(self):
        _, _, _, asked, _ = self.fetched(self.BODY, url="https://api.github.com/repos/someone/else/releases/assets/123")
        self.assertEqual([url for url, *_ in asked], [SETUP])

    def test_without_github_it_doesnt_say_youre_up_to_date(self):
        with patch.object(library, "urlopen", side_effect=URLError("offline")), patch.object(library.subprocess, "Popen") as started:
            code, result = library.update_now()
        self.assertEqual(code, 502)
        self.assertIn("couldn't reach GitHub", result["message"])
        started.assert_not_called()

    def test_nothing_happens_when_up_to_date(self):
        release = self.release()
        release["tag_name"] = "fast-v0.0.1"
        code, result, started = self.run_update(release)
        self.assertEqual((code, result["started"]), (200, False))
        started.assert_not_called()


if __name__ == "__main__":
    unittest.main()
