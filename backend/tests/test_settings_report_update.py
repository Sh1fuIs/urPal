"""0.9.5: island settings that survive restarts (issue #18), Report a problem, and Update now."""
import hashlib
import io
import json
import tempfile
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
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
        return {"tag_name": "v9.9.9", "assets": [{"name": "urPal-Setup.exe", "browser_download_url": url,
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

    def test_each_app_finds_its_own_newest_release(self):
        def listed(tag, name, **more):
            return {**self.release(url=library.SETUP_FROM + tag + "/" + name), "tag_name": tag, **more} | {"assets": [
                dict(self.release()["assets"][0], name=name, browser_download_url=library.SETUP_FROM + tag + "/" + name)]}
        page = [listed("fast-v0.1.9", "FastUrPal-Setup.exe"), listed("fast-v0.1.10", "FastUrPal-Setup.exe"),
                listed("fast-v0.2.0", "FastUrPal-Setup.exe", prerelease=True), listed("v0.9.8", "urPal-Setup.exe")]
        for fast, version, latest, setup in ((True, (0, 1, 9), "0.1.10", "FastUrPal-Setup"), (False, (0, 9, 7), "0.9.8", "urPal-Setup")):
            with patch.object(library, "fast_app", return_value=fast), patch.object(library, "app_version", return_value=version):
                code, result, started = self.run_update(page)
            self.assertEqual((code, result["version"]), (200, latest))
            self.assertEqual(Path(started.call_args[0][0][0]).name, f"{setup}-{latest}.exe")

    def test_fast_urpal_goes_by_its_own_version(self):
        root = Path(tempfile.mkdtemp())
        (root / "backend").mkdir()
        (root / "backend" / "version.txt").write_text("0.9.7")
        with patch.object(agent, "ROOT", root):
            self.assertEqual((library.fast_app(), library.app_version()), (False, (0, 9, 7)))
            (root / "backend" / "fast-version.txt").write_text("0.1.9")
            self.assertEqual((library.fast_app(), library.app_version()), (True, (0, 1, 9)))

    def test_nothing_happens_when_up_to_date(self):
        release = self.release()
        release["tag_name"] = "v0.0.1"
        code, result, started = self.run_update(release)
        self.assertEqual((code, result["started"]), (200, False))
        started.assert_not_called()


if __name__ == "__main__":
    unittest.main()
