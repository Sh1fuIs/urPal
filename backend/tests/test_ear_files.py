"""Getting urPal's own listener (ear_files.py): only the right files, only when asked, and the page knows how far it is. Nothing is downloaded here."""
import hashlib
import io
import sys
import tarfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ear_files
import library
import own_ear


def packed(*names):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as files:
        for name in names:
            one = tarfile.TarInfo(name)
            one.size = 3
            files.addfile(one, io.BytesIO(b"dll"))
    return out.getvalue()


ALL = packed("native/bin/transcribe.dll", "native/bin/ggml.dll", "native/bin/ggml-cpu-x64.dll", "native/bin/ggml-vulkan.dll", "../../evil.dll", "native/run.exe")
WEIGHTS = b"weights" * 10


def about(body, name):
    return {"urls": ["https://example.com/" + name], "sha256": hashlib.sha256(body).hexdigest(), "size": len(body)}


class Getting(unittest.TestCase):
    def setUp(self):
        self.forget()
        self.addCleanup(self.forget)

    def forget(self):
        import shutil
        shutil.rmtree(ear_files.folder(), ignore_errors=True)
        ear_files.job.update(state="", got=0, message="")
        ear_files.choose(True)

    def get(self, library_file=ALL, weights=WEIGHTS, said=None, works=True, free=10 ** 12, each=lambda: None):
        bodies, asked = {"lib": library_file, "model": weights}, []

        def urlopen(request, timeout=0):
            asked.append(request.full_url)
            each()
            return io.BytesIO(bodies[request.full_url.rsplit("/", 1)[1]])
        said = said or {"lib": library_file, "model": weights}
        ear = SimpleNamespace(ready=works, over=not works)
        with patch.object(library, "urlopen", side_effect=urlopen), patch.object(library, "FETCH_WAIT", 0), patch.object(library, "FETCH_PATIENCE", 0.05), \
                patch.object(ear_files, "LIBRARY", about(said["lib"], "lib")), patch.object(ear_files, "MODEL", about(said["model"], "model")), \
                patch.object(ear_files.live_mode, "languages", return_value=["en-IN"]), patch.object(ear_files.shutil, "disk_usage", return_value=SimpleNamespace(free=free)), \
                patch.object(own_ear, "start", return_value=ear):
            code, _ = library.handle({"action": "ear_get"})
            until = time.time() + 5
            while ear_files.job["state"] in ("getting", "starting") and time.time() < until:
                time.sleep(0.01)
            return library.handle({"action": "ear"})[1], asked

    def files(self):
        return sorted(str(one.relative_to(ear_files.folder())).replace("\\", "/") for one in ear_files.folder().rglob("*") if one.is_file())

    def test_it_puts_only_what_it_needs_in_its_place(self):
        now, asked = self.get()
        self.assertEqual((now["state"], now["there"], now["on"], len(asked)), ("ready", True, True, 2))
        self.assertEqual(self.files(), ["lib/ggml-cpu-x64.dll", "lib/ggml.dll", "lib/transcribe.dll", "model/" + own_ear.MODEL])

    def test_other_bytes_than_expected_are_never_kept(self):
        for which in ("lib", "model"):
            self.forget()
            said = {"lib": ALL, "model": WEIGHTS}
            said[which] = bytes(len(said[which]))
            now, _ = self.get(said=said)
            self.assertEqual((now["state"], now["there"]), ("failed", False))
            self.assertFalse([name for name in self.files() if name.endswith((".part", ".gz", ".gguf")) or which == "lib"])

    def test_what_came_already_isnt_fetched_again(self):
        self.get(said={"lib": ALL, "model": bytes(len(WEIGHTS))})
        now, asked = self.get()
        self.assertEqual((now["state"], asked), ("ready", ["https://example.com/model"]))

    def test_cancel_leaves_nothing_half(self):
        now, _ = self.get(each=ear_files.stopped.set)
        self.assertEqual((now["state"], now["got"], now["message"], self.files()), ("", 0, "", []))

    def test_one_that_doesnt_start_asks_for_a_restart(self):
        now, _ = self.get(works=False)
        self.assertEqual((now["state"], now["there"]), ("stuck", True))
        self.assertIn("Restart urPal", now["message"])

    def test_a_full_disk_is_said_before_anything_is_fetched(self):
        now, asked = self.get(free=10 ** 6)
        self.assertEqual((now["state"], asked), ("failed", []))
        self.assertIn("room", now["message"])

    def test_it_can_be_turned_off_and_on(self):
        for on in (False, True):
            self.assertIs(library.handle({"action": "set_ear", "on": on})[1]["on"], on)

    def test_it_isnt_offered_for_a_language_it_doesnt_know(self):
        for spoken, knows in ((["hi-IN"], False), (["de-DE", "en-US"], True)):
            with patch.object(ear_files.live_mode, "languages", return_value=spoken):
                self.assertIs(ear_files.now()["knows"], knows)

    def test_both_come_from_fixed_https_addresses(self):
        for one in (ear_files.MODEL, ear_files.LIBRARY):
            self.assertRegex(one["sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(all(url.startswith(("https://huggingface.co/handy-computer/", "https://github.com/handy-computer/")) for url in one["urls"]))


if __name__ == "__main__":
    unittest.main()
