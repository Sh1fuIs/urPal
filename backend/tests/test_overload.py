"""A busy model (overloaded, erroring, or not answering) is skipped for a couple of minutes, not waited on."""
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent


class Overload(unittest.TestCase):
    def setUp(self):
        self.called, self.waits = [], []
        self.enterContext(patch.dict(agent.BUSY_UNTIL, clear=True))
        self.enterContext(patch.object(agent, "read_key", side_effect=lambda name: "k1" if name == "api_key.txt" else "k2"))
        self.enterContext(patch.object(agent.library, "count_request"))
        self.enterContext(patch.object(agent.time, "sleep"))

    def run_with(self, failure):
        def fake_urlopen(request, timeout):
            model = request.full_url.split("/models/")[1].split(":")[0]
            self.called.append(model)
            self.waits.append(timeout)
            if model == "gemini-3.5-flash":
                raise failure(request.full_url)
            return io.BytesIO(json.dumps({"candidates": []}).encode())
        with patch.object(agent, "urlopen", side_effect=fake_urlopen):
            agent.gemini({}, lambda *a, **k: None)
            first = list(self.called)
            self.called.clear()
            agent.gemini({}, lambda *a, **k: None)
        # One try on the busy model (no retry, no second key), then the next model; next time it's skipped.
        self.assertEqual(first, ["gemini-3.5-flash", "gemini-3.1-flash-lite"])
        self.assertEqual(self.called, ["gemini-3.1-flash-lite"])

    def test_overloaded(self):
        self.run_with(lambda url: HTTPError(url, 503, "overloaded", {}, io.BytesIO(b"{}")))

    def test_server_error(self):
        self.run_with(lambda url: HTTPError(url, 500, "internal", {}, io.BytesIO(b"{}")))

    def test_no_answer_in_time(self):
        self.run_with(lambda url: TimeoutError("The read operation timed out"))
        self.assertEqual(self.waits[0], agent.FALLBACK_WAIT)

    def test_last_model_gets_the_full_wait(self):
        waits = {}
        def fake_urlopen(request, timeout):
            model = request.full_url.split("/models/")[1].split(":")[0]
            waits[model] = timeout
            if model != agent.models()[-1]:
                raise TimeoutError("The read operation timed out")
            return io.BytesIO(json.dumps({"candidates": []}).encode())
        with patch.object(agent, "urlopen", side_effect=fake_urlopen):
            agent.gemini({}, lambda *a, **k: None)
        self.assertEqual(list(waits.values()), [agent.FALLBACK_WAIT] * (len(agent.models()) - 1) + [90])

    def test_offline_is_still_an_error(self):
        with patch.object(agent, "urlopen", side_effect=URLError(OSError("no internet"))):
            with self.assertRaises(URLError):
                agent.gemini({}, lambda *a, **k: None)
        self.assertEqual(agent.BUSY_UNTIL, {})


if __name__ == "__main__":
    unittest.main()
