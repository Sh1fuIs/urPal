"""The phone remote (remote.py): only the paired phone can read or send anything, nothing is replayed, keys are
kept protected on disk, every task is mirrored to phones without ever breaking the task, and screenshots stay off
unless the user switches them on."""
import base64
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import remote


class FakeLink:
    """A phone link that records what would have gone through the relay."""
    def __init__(self, key=b"k" * 32, phone=None):
        self.key, self.phone, self.sent, self.notes, self.online, self.started = key, phone, [], [], True, time.time()

    def send(self, message):
        self.sent.append(message)
        return True

    def notify(self, title, body):
        self.notes.append((title, body))

    def stop(self):
        self.stopped = True


class Isolated(unittest.TestCase):
    def setUp(self):
        folder = Path(tempfile.mkdtemp())
        self.patches = [patch.object(remote, "SETTINGS", folder / "remote.json"), patch.object(remote, "RELAY", "https://relay.test"),
                        patch.dict(remote.STATE, {"screenshots": False, "phones": []}), patch.dict(remote.LINKS, clear=True)]
        for p in self.patches:
            p.start()
        remote.RECENT.clear()
        remote.SEEN.clear()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        remote.RECENT.clear()


class Encryption(Isolated):
    def test_only_the_key_opens_a_message_and_only_in_its_direction(self):
        key = b"\x01" * 32
        sealed = remote.seal(key, {"type": "task", "prompt": "hi"}, remote.TO_PC)
        self.assertEqual(remote.unseal(key, sealed)["prompt"], "hi")
        with self.assertRaises(ValueError):
            remote.unseal(b"\x02" * 32, sealed)            # another phone's key
        with self.assertRaises(ValueError):
            remote.unseal(key, sealed, remote.TO_PHONE)     # bounced back to the side that sent it
        raw = bytearray(base64.b64decode(sealed))
        raw[20] ^= 1
        with self.assertRaises(ValueError):
            remote.unseal(key, base64.b64encode(bytes(raw)).decode())  # changed on the way

    def test_the_relay_only_sees_scrambled_data(self):
        sealed = remote.seal(b"\x03" * 32, {"type": "event", "text": "Email to Dana about the invoice"})
        self.assertNotIn(b"Dana", base64.b64decode(sealed))
        self.assertNotIn("Dana", sealed)

    def test_a_replayed_or_stale_message_is_ignored(self):
        message = remote.unseal(b"\x04" * 32, remote.seal(b"\x04" * 32, {"type": "decide"}, remote.TO_PC))
        self.assertTrue(remote.fresh(message))
        self.assertFalse(remote.fresh(message))           # the same message again
        old = dict(message, n="other", at=message["at"] - (remote.REPLAY_WINDOW + 5) * 1000)
        self.assertFalse(remote.fresh(old))

    def test_the_room_name_doesnt_reveal_the_key(self):
        key = b"\x05" * 32
        self.assertRegex(remote.room(key), "^[0-9a-f]{64}$")
        self.assertNotIn(key.hex(), remote.room(key))
        # the phone page computes the same name (remote/phone/app.js roomFor)
        self.assertEqual(remote.room(key), __import__("hashlib").sha256(b"urpal-room:" + key).hexdigest())


class Storage(Isolated):
    def test_phone_keys_are_saved_protected_and_load_back(self):
        phone = {"id": "abc", "name": "iPhone · Safari", "added": 1, "key": b"\x06" * 32}
        remote.save({"screenshots": False, "phones": [phone]})
        saved = remote.SETTINGS.read_text()
        self.assertNotIn(base64.b64encode(phone["key"]).decode(), saved)
        loaded = remote.load()
        self.assertEqual(loaded["phones"][0]["key"], phone["key"])
        self.assertFalse(loaded["screenshots"])

    def test_screenshots_are_off_until_switched_on(self):
        self.assertFalse(remote.load()["screenshots"])
        remote.set_screenshots(True)
        self.assertTrue(remote.load()["screenshots"])


class Pairing(Isolated):
    def test_the_qr_link_carries_the_key_after_the_hash(self):
        with patch.object(remote, "Link", lambda key: FakeLink(key)):
            result = remote.pair()
        self.assertTrue(result["url"].startswith("https://relay.test/#"))
        key = remote.LINKS["pairing"].key
        self.assertEqual(result["url"].split("#")[1], remote.b64url(key))

    def test_the_first_phone_to_say_hello_is_paired_and_saved(self):
        link = FakeLink(b"\x07" * 32)
        remote.LINKS["pairing"] = link
        remote.handle_message(link, {"type": "hello", "device": "Pixel 9 · Chrome"})
        self.assertEqual(remote.STATE["phones"][0]["name"], "Pixel 9 · Chrome")
        self.assertNotIn("pairing", remote.LINKS)
        self.assertEqual(link.sent[0]["type"], "welcome")
        self.assertEqual(remote.load()["phones"][0]["key"], b"\x07" * 32)

    def test_a_link_waiting_to_pair_takes_nothing_but_hello(self):
        link = FakeLink()
        remote.LINKS["pairing"] = link
        with patch.object(remote, "run_task") as run, patch.object(agent, "decide") as decide:
            remote.handle_message(link, {"type": "task", "prompt": "delete everything"})
            remote.handle_message(link, {"type": "decide", "id": "x", "decision": "run"})
        run.assert_not_called()
        decide.assert_not_called()
        self.assertEqual(remote.STATE["phones"], [])

    def test_removing_a_phone_tells_it_and_forgets_its_key(self):
        link = FakeLink(phone={"id": "p1", "name": "Phone", "added": 1, "key": b"\x08" * 32})
        remote.STATE["phones"].append(link.phone)
        remote.LINKS["p1"] = link
        remote.remove("p1")
        self.assertEqual(link.sent[-1], {"type": "unpaired"})
        self.assertEqual(remote.load()["phones"], [])
        self.assertNotIn("p1", remote.LINKS)


class FromThePhone(Isolated):
    def paired(self):
        link = FakeLink(phone={"id": "p1", "name": "Phone", "added": 1, "key": b"\x09" * 32})
        remote.LINKS["p1"] = link
        return link

    def test_a_task_from_the_phone_runs_like_one_typed_on_the_pc(self):
        link = self.paired()
        ran = threading.Event()

        def runner(prompt, emit):
            emit("status", label="Working")
            emit("done", label="Done", completed=True)
            ran.prompt = prompt
            ran.set()
        with patch.object(remote, "RUNNER", [runner]):
            remote.handle_message(link, {"type": "task", "prompt": "  open my notes  "})
            self.assertTrue(ran.wait(5))
        self.assertEqual(ran.prompt, "open my notes")
        kinds = [m.get("event", {}).get("type") or m["type"] for m in link.sent]
        self.assertEqual(kinds[:3], ["task", "status", "done"])
        self.assertTrue(any(t.startswith("urPal · Done") for t, _ in link.notes))  # the phone is told it finished

    def test_a_second_task_waits_until_the_first_is_done(self):
        link = self.paired()
        remote.tap(lambda *a, **k: None, "still running")
        with patch.object(remote, "run_task") as run:
            remote.handle_message(link, {"type": "task", "prompt": "another"})
        run.assert_not_called()
        self.assertEqual(link.sent[-1]["type"], "busy")

    def test_approve_and_deny_reach_the_waiting_card(self):
        link = self.paired()
        with patch.object(agent, "decide", return_value=True) as decide:
            remote.handle_message(link, {"type": "decide", "id": "card1", "decision": "run"})
            remote.handle_message(link, {"type": "decide", "id": "card1", "decision": "erase"})
        decide.assert_called_once_with("card1", "run")
        self.assertEqual(link.sent[-1], {"type": "decided", "id": "card1", "ok": False})

    def test_stop_from_the_phone_ends_a_card_that_is_waiting(self):
        link = self.paired()
        agent.TASK.declined = set()
        agent.TASK.stop = threading.Event()
        self.addCleanup(setattr, agent.TASK, "stop", None)  # left on, it stopped the tests after this one
        agent.RUNNING.add(agent.TASK.stop)
        outcome = {}

        def ask():
            agent.TASK.stop = switch
            try:
                with patch.object(agent.autopilot, "is_trusted", return_value=False), patch.object(agent, "log_line"):
                    agent.ask_approval("powershell", "PowerShell command", "Get-Date", "Shows the date.", lambda *a, **k: None)
            except agent.Stopped:
                outcome["stopped"] = True
        switch = agent.TASK.stop
        worker = threading.Thread(target=ask)
        worker.start()
        time.sleep(0.2)
        remote.handle_message(link, {"type": "stop"})
        worker.join(5)
        agent.RUNNING.discard(switch)
        self.assertEqual(link.sent[-1], {"type": "stopping", "stopped": 1})
        self.assertTrue(outcome.get("stopped"))
        self.assertTrue(remote.snapshot()["can_stop"])

    def test_an_answer_from_the_phone_works_on_a_real_card(self):
        link = self.paired()
        agent.TASK.declined = set()
        result = {}

        def ask():
            with patch.object(agent.autopilot, "is_trusted", return_value=False), patch.object(agent, "log_line"):
                result["ok"] = agent.ask_approval("powershell", "PowerShell command", "Get-Date", "Shows the date.", emit)
        emit, finish = remote.tap(lambda *a, **k: None, "what's the date", source="phone")
        worker = threading.Thread(target=ask)
        worker.start()
        for _ in range(100):
            card = next((m["event"] for m in link.sent if m.get("event", {}).get("type") == "approval"), None)
            if card:
                break
            time.sleep(0.02)
        remote.handle_message(link, {"type": "decide", "id": card["id"], "decision": "run"})
        worker.join(5)
        finish()
        self.assertTrue(result["ok"])
        self.assertIn(("urPal needs your OK", "PowerShell command"), link.notes)


class Mirroring(Isolated):
    def test_every_task_reaches_the_phone_without_private_fields(self):
        link = FakeLink(phone={"id": "p1"})
        remote.LINKS["p1"] = link
        seen = []
        emit, finish = remote.tap(lambda kind, **f: seen.append(kind), "check my mail")
        emit("status", label="Reading")
        emit("step", tool="click")                         # island-only detail: not forwarded
        emit("reply", text="2 new emails", _png=b"\x89PNG")
        finish()
        self.assertEqual(seen, ["status", "step", "reply"])  # the island still gets everything
        events = [m["event"] for m in link.sent if m["type"] == "event"]
        self.assertEqual([e["type"] for e in events], ["status", "reply", "done"])
        self.assertNotIn("_png", events[1])

    def test_a_broken_phone_link_never_breaks_the_task(self):
        link = FakeLink(phone={"id": "p1"})
        link.send = lambda message: (_ for _ in ()).throw(OSError("relay down"))
        remote.LINKS["p1"] = link
        seen = []
        emit, finish = remote.tap(lambda kind, **f: seen.append(kind), "anything")
        emit("status", label="Still working")
        self.assertEqual(seen, ["status"])

    def test_no_screenshot_unless_switched_on(self):
        link = FakeLink(phone={"id": "p1"})
        remote.LINKS["p1"] = link
        with patch.object(remote, "screenshot", return_value=b"\x89PNG") as shot, patch.object(remote, "send_screenshot") as send:
            emit, finish = remote.tap(lambda *a, **k: None, "send it", source="phone")
            emit("approval", id="c1", title="Email to Dana")
            send.assert_not_called()
            remote.STATE["screenshots"] = True
            emit("approval", id="c2", title="Email to Dana")
            for _ in range(50):
                if send.called:
                    break
                time.sleep(0.02)
            send.assert_called_once()
        shot.assert_not_called()

    def test_a_card_started_at_the_pc_only_buzzes_the_phone_if_nobody_answers(self):
        link = FakeLink(phone={"id": "p1"})
        remote.LINKS["p1"] = link
        with patch.object(remote, "AWAY_AFTER", 0.1):
            emit, finish = remote.tap(lambda *a, **k: None, "post it", source="pc")
            emit("approval", id="answered", title="Post")      # answered at the PC straight away
            time.sleep(0.3)
            self.assertEqual(link.notes, [])
            with agent.LOCK:
                agent.PENDING["waiting"] = {"event": threading.Event(), "decision": None}
            try:
                emit("approval", id="waiting", title="Send email")
                time.sleep(0.3)
            finally:
                with agent.LOCK:
                    agent.PENDING.pop("waiting", None)
        self.assertEqual(link.notes, [("urPal needs your OK", "Send email")])

    def test_a_phone_that_opens_later_sees_recent_tasks_and_waiting_cards(self):
        emit, finish = remote.tap(lambda *a, **k: None, "first")
        emit("approval", id="old", title="Old card", shot="AAAA")
        emit("done", label="Done")
        state = remote.snapshot()
        self.assertEqual(state["tasks"][0]["prompt"], "first")
        self.assertNotIn("shot", state["tasks"][0]["events"][0])   # screenshots only for cards still waiting
        json.dumps(state)


class WebSocketFrames(unittest.TestCase):
    def test_frames_are_masked_and_sized_like_rfc_6455(self):
        socket = remote.Socket.__new__(remote.Socket)
        socket.lock = threading.Lock()
        sent = []
        socket.sock = type("S", (), {"sendall": lambda self, data: sent.append(data)})()
        for size in (5, 300, 70000):
            sent.clear()
            socket.send("x" * size)
            frame = sent[0]
            self.assertEqual(frame[0], 0x81)
            self.assertTrue(frame[1] & 0x80)                 # a client always masks
            length, at = frame[1] & 0x7F, 2
            if length == 126:
                length, at = int.from_bytes(frame[2:4], "big"), 4
            elif length == 127:
                length, at = int.from_bytes(frame[2:10], "big"), 10
            mask, body = frame[at:at + 4], frame[at + 4:]
            self.assertEqual(length, size)
            self.assertEqual(bytes(b ^ mask[i % 4] for i, b in enumerate(body)), b"x" * size)

    def test_reading_a_server_message_and_answering_ping(self):
        socket = remote.Socket.__new__(remote.Socket)
        socket.lock = threading.Lock()
        sent = []
        socket.sock = type("S", (), {"sendall": lambda self, data: sent.append(data), "recv": lambda self, n: b""})()
        socket.buffer = bytes([0x89, 0]) + bytes([0x01, 3]) + b"hel" + bytes([0x80, 2]) + b"lo"
        self.assertEqual(socket.recv(), "hello")
        self.assertEqual(sent[0][0], 0x8A)                    # pong


if __name__ == "__main__":
    unittest.main()
