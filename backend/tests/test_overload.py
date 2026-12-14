"""A busy model (overloaded, erroring, out of quota or not answering) is left for the next one at once,
not waited on or retried, and goes to the back of the line for a couple of minutes."""
import io
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import answer_memory

FIRST, SECOND = agent.CANDIDATES[0], agent.CANDIDATES[1]


def model_of(request):
    return request.full_url.split("/models/")[1].split(":")[0]


def answer():
    return io.BytesIO(json.dumps({"candidates": []}).encode())


def overloaded(url):
    return HTTPError(url, 503, "overloaded", {}, io.BytesIO(b"{}"))


class Overload(unittest.TestCase):
    def setUp(self):
        self.called, self.waits, self.statuses = [], [], []
        self.enterContext(patch.dict(agent.BUSY_UNTIL, clear=True))
        # A fresh settings database: no saved model order, so models() is the built-in list.
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(answer_memory, "DATABASE", Path(folder) / "answers.sqlite3"))
        self.suggest = self.enterContext(patch.object(agent.library, "suggest_checkup"))
        self.enterContext(patch.dict(agent.os.environ, {"JARVIS_MODEL": ""}))
        self.enterContext(patch.object(agent, "read_key", side_effect=lambda name: "k1" if name == "api_key.txt" else "k2"))
        self.enterContext(patch.object(agent.library, "count_request"))
        self.enterContext(patch.object(agent.time, "sleep"))

    def call(self, fake):
        def fake_urlopen(request, timeout):
            self.called.append(model_of(request))
            self.waits.append(timeout)
            return fake(request)
        with patch.object(agent, "urlopen", side_effect=fake_urlopen):
            return agent.gemini({}, lambda kind, **k: self.statuses.append(k.get("label")))

    def run_with(self, failure):
        def fake(request):
            if model_of(request) == FIRST:
                raise failure(request.full_url)
            return answer()
        self.call(fake)
        first = list(self.called)
        self.called.clear()
        self.call(fake)
        # One try on the busy model (no retry, no second key), then the next model; next time it waits its turn.
        self.assertEqual(first, [FIRST, SECOND])
        self.assertEqual(self.called, [SECOND])

    def test_overloaded(self):
        self.run_with(overloaded)

    def test_server_error(self):
        self.run_with(lambda url: HTTPError(url, 500, "internal", {}, io.BytesIO(b"{}")))

    def test_no_answer_in_time(self):
        self.run_with(lambda url: TimeoutError("The read operation timed out"))
        self.assertEqual(self.waits[0], agent.FALLBACK_WAIT)

    def test_busy_models_are_tried_last_not_dropped(self):
        agent.BUSY_UNTIL[FIRST] = agent.time.time() + 60
        def fake(request):
            if model_of(request) != FIRST:
                raise overloaded(request.full_url)
            return answer()
        self.call(fake)
        self.assertEqual(self.called[0], SECOND)
        self.assertEqual(self.called[-1], FIRST)

    def test_every_model_overloaded(self):
        def fake(request):
            raise overloaded(request.full_url)
        with self.assertRaises(HTTPError), patch.object(agent, "log_line"):
            self.call(fake)
        # Each model once (only the last, which said so at once, gets one more try), then after a pause one more
        # round: busy spells and per-minute limits usually clear within seconds.
        one_round = agent.models() + agent.models()[-1:]
        self.assertEqual(self.called, one_round * 2)
        self.assertEqual(self.statuses, ["Gemini is busy · Trying again in a moment"])

    def test_a_busy_spell_that_clears_is_ridden_out(self):
        # Seen live: every model said 503 or 429 within 13 s, and the task crashed with 107 s of its time left.
        rounds = []
        def fake(request):
            if len(self.called) <= len(agent.models()) + 1:
                raise overloaded(request.full_url)
            rounds.append(model_of(request))
            return answer()
        with patch.object(agent, "log_line"):
            self.call(fake)
        self.assertEqual(len(rounds), 1)

    def test_a_short_call_or_a_daily_limit_doesnt_wait(self):
        def fake(request):
            raise overloaded(request.full_url)
        with patch.object(agent, "urlopen", side_effect=lambda r, timeout: fake(r)), patch.object(agent, "log_line"), \
             self.assertRaises(HTTPError):
            agent.gemini({}, lambda *a, **k: None, budget=agent.EXTRA_WAIT)
        agent.BUSY_UNTIL.clear()
        def out_for_today(request, timeout):
            raise HTTPError(request.full_url, 429, "quota", {}, io.BytesIO(b'{"quotaId": "GenerateRequestsPerDay"}'))
        with patch.object(agent, "urlopen", side_effect=out_for_today) as sent, \
             patch.object(agent, "log_line"), self.assertRaises(HTTPError):
            agent.gemini({}, lambda *a, **k: None)
        self.assertEqual(sent.call_count, len(agent.models()) * 2)  # each model on both keys, one round only

    def test_tells_the_user_once_when_it_takes_a_while(self):
        def fake(request):
            raise overloaded(request.full_url)
        with patch.object(agent, "BUSY_NOTICE", -1), patch.object(agent, "log_line"), self.assertRaises(HTTPError):
            self.call(fake)
        self.assertEqual(self.statuses, ["Gemini is busy · Trying again", "Gemini is busy · Trying again in a moment"])

    def test_out_of_quota_tries_the_backup_key(self):
        keys = []
        def fake(request):
            keys.append(request.get_header("X-goog-api-key"))
            if keys[-1] == "k1":
                raise HTTPError(request.full_url, 429, "quota", {}, io.BytesIO(b"{}"))
            return answer()
        self.call(fake)
        self.assertEqual(list(zip(self.called, keys)), [(FIRST, "k1"), (FIRST, "k2")])

    def test_never_waits_more_than_two_minutes(self):
        clock = [1000.0]
        def fake(request):
            clock[0] += self.waits[-1]
            raise TimeoutError("The read operation timed out")
        with patch.object(agent.time, "time", side_effect=lambda: clock[0]), self.assertRaises(TimeoutError):
            self.call(fake)
        self.assertLessEqual(clock[0] - 1000, agent.TOTAL_WAIT)
        self.assertLess(len(self.called), len(agent.models()))

    def test_a_slow_reply_suggests_a_check_up(self):
        self.call(lambda request: answer())
        self.suggest.assert_not_called()  # the first model answered at once
        def fake(request):
            if model_of(request) == FIRST:
                raise overloaded(request.full_url)
            return answer()
        agent.BUSY_UNTIL.clear()
        self.call(fake)
        self.suggest.assert_called_once()  # it had to skip a model

    def test_last_model_gets_the_full_wait(self):
        def fake(request):
            if model_of(request) != agent.models()[-1]:
                raise TimeoutError("The read operation timed out")
            return answer()
        self.call(fake)
        self.assertEqual(self.waits, [agent.FALLBACK_WAIT] * (len(agent.models()) - 1) + [90])

    def slow_then(self, answers):
        """Models answer after a real delay (seconds) or fail at once (None)."""
        import time as real
        def fake(request):
            delay = answers.get(model_of(request), 0)
            if delay is None:
                raise overloaded(request.full_url)
            threading.Event().wait(delay)  # time.sleep is mocked in these tests
            return io.BytesIO(json.dumps({"candidates": [], "from": model_of(request)}).encode())
        with patch.object(agent, "HEDGE_AFTER", 0.05), patch.object(agent, "log_line"):
            started = real.monotonic()
            data = self.call(fake)
            return data["from"], real.monotonic() - started

    def test_a_hanging_model_doesnt_hold_up_one_that_answers(self):
        # Seen live: two models hung for 30 s each while a lite model answered in under a second.
        winner, took = self.slow_then({FIRST: 3, SECOND: 0})
        self.assertEqual(winner, SECOND)
        self.assertLess(took, 1)

    def test_the_slow_model_still_wins_if_it_answers_first(self):
        winner, took = self.slow_then({FIRST: 0.2, SECOND: 2, agent.CANDIDATES[2]: 2})
        self.assertEqual(winner, FIRST)
        self.assertLess(took, 1.5)

    def test_when_every_other_model_fails_the_slow_one_is_waited_for(self):
        answers = {m: None for m in agent.models()}
        answers[FIRST] = 0.4
        winner, _ = self.slow_then(answers)
        self.assertEqual(winner, FIRST)

    def test_offline_is_still_an_error(self):
        with patch.object(agent, "urlopen", side_effect=URLError(OSError("no internet"))):
            with self.assertRaises(URLError):
                agent.gemini({}, lambda *a, **k: None)
        self.assertEqual(agent.BUSY_UNTIL, {})


if __name__ == "__main__":
    unittest.main()
