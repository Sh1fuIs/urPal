"""The key check-up times every model once and puts the fastest first; urPal offers it after a slow reply."""
import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import answer_memory
import library

A, B, C, D, E, F, G = agent.CANDIDATES


def model_of(request):
    return request.full_url.split("/models/")[1].split(":")[0]


class Checkup(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(answer_memory, "DATABASE", Path(folder) / "answers.sqlite3"))
        self.enterContext(patch.dict(agent.BUSY_UNTIL, clear=True))
        self.enterContext(patch.dict(agent.os.environ, {"JARVIS_MODEL": ""}))
        self.enterContext(patch.object(agent, "read_key", return_value="k1"))
        self.counted = self.enterContext(patch.object(library, "count_request"))

    def run_checkup(self, behaviour):
        def fake_urlopen(request, timeout):
            sent = json.loads(request.data)  # a real urPal step, so the times match real use
            self.assertEqual(sent["tools"][0]["functionDeclarations"], agent.TOOLS)
            self.assertIn("urPal", sent["systemInstruction"]["parts"][0]["text"])
            self.assertNotIn(str(Path.home()), json.dumps(sent))  # nothing about the user
            outcome = behaviour.get(model_of(request), 503)
            if isinstance(outcome, float):
                time.sleep(outcome)
                return io.BytesIO(b'{"candidates": []}')
            if outcome == "timeout":
                raise TimeoutError("The read operation timed out")
            if outcome == "offline":
                raise URLError(OSError("no internet"))
            raise HTTPError(request.full_url, outcome, "error", {}, io.BytesIO(b"{}"))
        with patch.object(library, "urlopen", side_effect=fake_urlopen):
            return library.checkup()

    def test_fastest_first(self):
        result = self.run_checkup({B: 0.3, D: 0.0, A: 503, C: "timeout", E: 429, F: 404})
        order = [r["model"] for r in result["results"]]
        self.assertEqual(order, [D, B, C, A, G, E, F])  # answered by score, then slow, busy, out of quota, not offered
        self.assertEqual(result["chosen"], D)
        self.assertEqual(result["fastest"], D)
        self.assertEqual(agent.models(), order)
        self.assertEqual(self.counted.call_count, 2)  # only answered requests count against the quota
        self.assertNotIn(D, agent.BUSY_UNTIL)
        self.assertIn(A, agent.BUSY_UNTIL)

    def test_every_model_busy_keeps_the_order(self):
        result = self.run_checkup({})
        self.assertEqual(result["chosen"], "")
        self.assertEqual(agent.models(), agent.CANDIDATES)

    def test_a_full_flash_model_wins_a_small_difference(self):
        lite, flash = "gemini-3.1-flash-lite", "gemini-3.6-flash"
        found = lambda lite_s, flash_s: [{"model": lite, "state": "ok", "seconds": lite_s},
                                         {"model": flash, "state": "ok", "seconds": flash_s},
                                         {"model": "gemini-3.8-flash", "state": "busy", "seconds": None}]
        best = lambda lite_s, flash_s: library.checkup_order(found(lite_s, flash_s))[0]["model"]
        self.assertEqual(best(1.0, 3.5), flash)  # 2.5 s slower but more capable
        self.assertEqual(best(1.0, 4.5), lite)  # 3.5 s slower: too much
        self.assertEqual(best(2.0, 2.0), flash)
        self.assertEqual(library.checkup_order(found(1.0, 4.5))[-1]["state"], "busy")

    def test_offline(self):
        with self.assertRaises(ValueError):
            self.run_checkup({m: "offline" for m in agent.CANDIDATES})

    def test_saved_order_survives_new_and_removed_models(self):
        answer_memory.set_setting("model_order", json.dumps([C, "gemini-old-model", A]))
        self.assertEqual(agent.models(), [C, A] + [m for m in agent.CANDIDATES if m not in (C, A)])
        answer_memory.set_setting("model_order", "not json")
        self.assertEqual(agent.models(), agent.CANDIDATES)

    def test_offered_at_most_every_few_hours_and_never_after_dont(self):
        events = []
        emit = lambda kind, **fields: events.append((kind, fields))
        library.suggest_checkup(emit)
        library.suggest_checkup(emit)
        self.assertEqual(events, [("checkup", {"requests": len(agent.CANDIDATES)})])
        answer_memory.set_setting("checkup_offered", str(time.time() - library.CHECKUP_EVERY - 1))
        answer_memory.set_setting("checkup", "off")
        library.suggest_checkup(emit)
        self.assertEqual(len(events), 1)


if __name__ == "__main__":
    unittest.main()
