"""Phone remote: use urPal from a phone, from anywhere.

A phone pairs by scanning a QR code that urPal shows in Settings. The code carries a fresh 256-bit key that only
this PC and that phone ever hold. Both connect to urPal's relay (remote/relay), which joins them in a "room" named
by a hash of the key and passes their messages along. Every message is AES-256-GCM encrypted with the key before
it leaves the PC or the phone, so the relay can't read or forge anything: tasks, updates, approvals and
screenshots stay between the two devices.

From the phone the user can start a task, follow every task's progress (also ones started on the PC) and answer
approval cards. When the phone page is closed, the relay wakes the phone with a notification (also encrypted).
Screenshots of the app an approval is about are a separate switch, off by default.
"""
import base64
import ctypes
import ctypes.util
import hashlib
import json
import os
import secrets
import socket
import ssl
import struct
import sys
import threading
import time
import uuid
from collections import deque
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urlsplit

DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Jarvis"
SETTINGS = DATA / "remote.json"
# The relay that joins PCs and phones. It only ever sees encrypted messages (see the module docstring).
RELAY = os.environ.get("URPAL_RELAY", "https://urpal-relay.urpal-app.workers.dev").rstrip("/")
PAIR_TIME = 600          # seconds a QR code stays valid
REPLAY_WINDOW = 300      # seconds: an older (or repeated) message from a phone is ignored
KEEPALIVE = 30           # seconds between pings while the link is quiet
TASKS_KEPT = 4           # recent tasks a phone sees when it opens
EVENTS_KEPT = 80         # events kept per task
PICTURE_AFTER = 4        # seconds a card of a task started on the PC waits before its picture goes to a phone: it's mostly answered there by then
IDLE_SENDER = 30         # seconds the thread that sends to a phone waits for something new before it ends
GOODBYE = 2              # seconds a phone that's being removed gets to be told so
AWAY_AFTER = 20          # seconds an approval from a task started on the PC waits before the phone is notified
SHOT_LIMIT = 600_000     # bytes: a bigger screenshot is made smaller (the relay passes at most 1 MiB)
TEXT_LIMIT = 4000
TOO_LONG = "That's {length:,} characters, and one message can have 4,000. Make it shorter, or send it in parts."
FORWARDED = {"status", "reply", "approval", "approval_result", "done", "error", "answered"}

LOCK = threading.RLock()
LINKS = {}               # phone id (or "pairing") -> Link
RECENT = deque(maxlen=TASKS_KEPT)
SEEN = {}                # nonce -> time, against replayed messages
RUNNER = [None]          # runs one prompt: RUNNER[0](prompt, emit), set by start()


# ---------- encryption: AES-256-GCM through the OpenSSL that ships with Python ----------

def _libcrypto():
    import _ssl  # noqa: F401  (loads OpenSSL's libcrypto into the process)
    folders = [Path(sys.executable).parent, Path(sys.base_prefix), Path(sys.base_prefix) / "DLLs"]
    for folder in folders:
        for name in ("libcrypto-3-x64.dll", "libcrypto-3.dll"):
            if (folder / name).exists():
                return ctypes.CDLL(str(folder / name))
    found = ctypes.util.find_library("libcrypto-3-x64") or ctypes.util.find_library("crypto")
    if not found:
        raise OSError("OpenSSL's libcrypto wasn't found next to Python.")
    return ctypes.CDLL(found)


class _Cipher:
    GET_TAG, SET_TAG = 0x10, 0x11

    def __init__(self):
        lib = self.lib = _libcrypto()
        p, i, c = ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p
        for name, args, result in (
                ("EVP_CIPHER_CTX_new", [], p), ("EVP_CIPHER_CTX_free", [p], None), ("EVP_aes_256_gcm", [], p),
                ("EVP_EncryptInit_ex", [p, p, p, c, c], i), ("EVP_DecryptInit_ex", [p, p, p, c, c], i),
                ("EVP_EncryptUpdate", [p, p, ctypes.POINTER(i), c, i], i),
                ("EVP_DecryptUpdate", [p, p, ctypes.POINTER(i), c, i], i),
                ("EVP_EncryptFinal_ex", [p, p, ctypes.POINTER(i)], i), ("EVP_DecryptFinal_ex", [p, p, ctypes.POINTER(i)], i),
                ("EVP_CIPHER_CTX_ctrl", [p, i, i, p], i)):
            function = getattr(lib, name)
            function.argtypes, function.restype = args, result

    def seal(self, key, iv, data, aad):
        lib, ctx = self.lib, self.lib.EVP_CIPHER_CTX_new()
        try:
            size = ctypes.c_int(0)
            out = ctypes.create_string_buffer(len(data) + 16)
            tag = ctypes.create_string_buffer(16)
            ok = (lib.EVP_EncryptInit_ex(ctx, lib.EVP_aes_256_gcm(), None, key, iv) == 1
                  and lib.EVP_EncryptUpdate(ctx, None, ctypes.byref(size), aad, len(aad)) == 1
                  and lib.EVP_EncryptUpdate(ctx, ctypes.addressof(out), ctypes.byref(size), data, len(data)) == 1)
            written = size.value
            ok = ok and lib.EVP_EncryptFinal_ex(ctx, ctypes.addressof(out) + written, ctypes.byref(size)) == 1
            ok = ok and lib.EVP_CIPHER_CTX_ctrl(ctx, self.GET_TAG, 16, ctypes.cast(tag, ctypes.c_void_p)) == 1
            if not ok:
                raise ValueError("Encryption failed.")
            return out.raw[:written + size.value] + tag.raw
        finally:
            lib.EVP_CIPHER_CTX_free(ctx)

    def open(self, key, iv, sealed, aad):
        if len(sealed) < 16:
            raise ValueError("Too short.")
        data, tag = sealed[:-16], sealed[-16:]
        lib, ctx = self.lib, self.lib.EVP_CIPHER_CTX_new()
        try:
            size = ctypes.c_int(0)
            out = ctypes.create_string_buffer(len(data) + 16)
            tag_buffer = ctypes.create_string_buffer(tag, 16)
            ok = (lib.EVP_DecryptInit_ex(ctx, lib.EVP_aes_256_gcm(), None, key, iv) == 1
                  and lib.EVP_DecryptUpdate(ctx, None, ctypes.byref(size), aad, len(aad)) == 1
                  and lib.EVP_DecryptUpdate(ctx, ctypes.addressof(out), ctypes.byref(size), data, len(data)) == 1)
            written = size.value
            ok = ok and lib.EVP_CIPHER_CTX_ctrl(ctx, self.SET_TAG, 16, ctypes.cast(tag_buffer, ctypes.c_void_p)) == 1
            ok = ok and lib.EVP_DecryptFinal_ex(ctx, ctypes.addressof(out) + written, ctypes.byref(size)) == 1
            if not ok:
                raise ValueError("This message wasn't sealed with the pairing key.")
            return out.raw[:written + size.value]
        finally:
            lib.EVP_CIPHER_CTX_free(ctx)


_CIPHER = []


def cipher():
    if not _CIPHER:
        _CIPHER.append(_Cipher())
    return _CIPHER[0]


TO_PC, TO_PHONE = b"urpal/1 to-pc", b"urpal/1 to-phone"


def seal(key, message, direction=TO_PHONE):
    """A message -> base64 text: 12-byte IV, then the AES-GCM ciphertext and tag. The direction is bound in, so
    a message can't be bounced back to the side that sent it."""
    iv = secrets.token_bytes(12)
    body = json.dumps(dict(message, at=int(time.time() * 1000), n=secrets.token_hex(8)), ensure_ascii=False).encode()
    return base64.b64encode(iv + cipher().seal(key, iv, body, direction)).decode()


def unseal(key, text, direction=TO_PC):
    raw = base64.b64decode(text, validate=True)
    message = json.loads(cipher().open(key, raw[:12], raw[12:], direction))
    if not isinstance(message, dict):
        raise ValueError("Not a message.")
    return message


def fresh(message):
    """False for a message that's too old, from the future or seen before (a replay)."""
    now = time.time()
    sent, nonce = message.get("at"), message.get("n")
    if not isinstance(sent, (int, float)) or not isinstance(nonce, str) or abs(now - sent / 1000) > REPLAY_WINDOW:
        return False
    with LOCK:
        for old in [n for n, t in SEEN.items() if now - t > 2 * REPLAY_WINDOW]:
            del SEEN[old]
        if nonce in SEEN:
            return False
        SEEN[nonce] = now
    return True


def room(key):
    """The relay room for a key: a hash, so the relay never learns the key itself."""
    return hashlib.sha256(b"urpal-room:" + key).hexdigest()


def b64url(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


# ---------- keys at rest: Windows DPAPI, so only this Windows account can read them ----------

class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, protect):
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    buffer = ctypes.create_string_buffer(data, len(data))
    blob_in, blob_out = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), _Blob()
    call = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not call(ctypes.byref(blob_in), None, None, None, None, 0x1, ctypes.byref(blob_out)):  # UI_FORBIDDEN
        raise OSError("Windows couldn't protect the phone key.")
    try:
        return ctypes.string_at(blob_out.data, blob_out.size)
    finally:
        kernel32.LocalFree(blob_out.data)


def load():
    try:
        saved = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    phones = []
    for phone in saved.get("phones", []) if isinstance(saved, dict) else []:
        try:
            phones.append(dict(phone, key=_dpapi(base64.b64decode(phone["key"]), False)))
        except (OSError, KeyError, TypeError, ValueError):
            continue  # a key from another Windows account or PC: that phone pairs again
    return {"screenshots": saved.get("screenshots") is True if isinstance(saved, dict) else False, "phones": phones}


def save(state):
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    stored = {"screenshots": state["screenshots"],
              "phones": [dict(p, key=base64.b64encode(_dpapi(p["key"], True)).decode()) for p in state["phones"]]}
    temp = SETTINGS.with_suffix(".tmp")
    temp.write_text(json.dumps(stored, indent=1), encoding="utf-8")
    os.replace(temp, SETTINGS)


STATE = {"screenshots": False, "phones": []}


# ---------- a minimal WebSocket client (RFC 6455), enough for the relay ----------

def tls():
    """A checked TLS connection that refuses TLS 1.0 and 1.1, whatever Python's defaults are."""
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


class Socket:
    GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    def __init__(self, url, timeout=10):
        parts = urlsplit(url)
        secure = parts.scheme in ("wss", "https")
        port = parts.port or (443 if secure else 80)
        raw = socket.create_connection((parts.hostname, port), timeout=timeout)
        raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # each frame goes at once, as in live_mode.Socket
        self.sock = tls().wrap_socket(raw, server_hostname=parts.hostname) if secure else raw
        self.lock = threading.Lock()
        self.buffer = b""
        nonce = base64.b64encode(secrets.token_bytes(16))
        path = (parts.path or "/") + ("?" + parts.query if parts.query else "")
        host = parts.hostname + ("" if parts.port is None else f":{parts.port}")
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {nonce.decode()}\r\nSec-WebSocket-Version: 13\r\n"
                           f"User-Agent: urPal\r\n\r\n").encode())
        while b"\r\n\r\n" not in self.buffer:
            chunk = self.sock.recv(4096)
            if not chunk or len(self.buffer) > 16384:
                raise ConnectionError("The relay closed the connection.")
            self.buffer += chunk
        head, self.buffer = self.buffer.split(b"\r\n\r\n", 1)
        lines = head.decode("latin-1").split("\r\n")
        headers = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in lines[1:])}
        expected = base64.b64encode(hashlib.sha1(nonce + self.GUID).digest()).decode()
        if " 101 " not in lines[0] + " " or headers.get("sec-websocket-accept") != expected:
            raise ConnectionError("The relay refused the connection: " + lines[0])

    def _read(self, size):
        while len(self.buffer) < size:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("The relay closed the connection.")
            self.buffer += chunk
        data, self.buffer = self.buffer[:size], self.buffer[size:]
        return data

    def _frame(self, opcode, data):
        mask = secrets.token_bytes(4)
        size = len(data)
        head = bytes([0x80 | opcode])
        if size < 126:
            head += bytes([0x80 | size])
        elif size < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", size)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", size)
        if size:
            repeated = (mask * (size // 4 + 1))[:size]
            data = (int.from_bytes(data, "big") ^ int.from_bytes(repeated, "big")).to_bytes(size, "big")
        with self.lock:
            self.sock.sendall(head + mask + data)

    def send(self, text):
        self._frame(0x1, text.encode())

    def recv(self):
        """The next text message; None once the relay closes."""
        parts = []
        while True:
            first, second = self._read(2)
            opcode, size = first & 0x0F, second & 0x7F
            if size == 126:
                size = struct.unpack(">H", self._read(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self._read(8))[0]
            if size > 2_000_000:
                raise ConnectionError("Message too large.")
            mask = self._read(4) if second & 0x80 else None
            data = self._read(size)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x8:
                return None
            if opcode == 0x9:
                self._frame(0xA, data)
                continue
            if opcode == 0xA:
                continue
            parts.append(data)
            if first & 0x80:
                return b"".join(parts).decode("utf-8", "replace")

    def close(self):
        try:
            self._frame(0x8, b"")
        except OSError:
            pass
        self.drop()

    def drop(self):
        """Hangs up without a goodbye, also while another thread is stuck sending."""
        for hang_up in (lambda: self.sock.shutdown(socket.SHUT_RDWR), self.sock.close):
            try:
                hang_up()
            except OSError:
                pass


# ---------- one phone's link through the relay ----------

class Outbox:
    """What goes to one phone, sent on a thread of its own, so a task never waits for the phone's connection. The task sent it itself:
    a picture stuck on a slow line held a click back 43 s after the user's Yes, and an Enter 82 s. A picture lets everything else go
    first, and isn't sent any more once its card is answered."""
    MOST = 200               # messages that wait at most: with a dead connection the oldest go, and a phone that opens gets the newest state

    def __init__(self, send):
        self.send, self.ready = send, threading.Condition()
        self.waiting, self.pictures, self.sending, self.running = deque(maxlen=self.MOST), deque(maxlen=2), False, False

    def put(self, message, wanted=None):
        """message: bytes or text ready to go. wanted: for a picture, whether it's still of use."""
        with self.ready:
            if wanted:
                self.pictures.append((message, wanted))
            else:
                self.waiting.append(message)
            if not self.running:
                self.running = True
                threading.Thread(target=self._run, daemon=True, name="urPal phone sender").start()
            self.ready.notify_all()

    def _run(self):
        while True:
            with self.ready:
                self.sending = False
                self.ready.notify_all()
                if not self.waiting and not self.pictures and not self.ready.wait(IDLE_SENDER):
                    if not self.waiting and not self.pictures:
                        self.running = False
                        return
                message, wanted = (self.waiting.popleft(), None) if self.waiting else self.pictures.popleft() if self.pictures else (None, None)
                self.sending = message is not None
            try:
                if message is not None and (wanted is None or wanted()):
                    self.send(message)
            except Exception:  # noqa: BLE001 - one message lost, the next ones still go
                pass

    def empty(self, longest):
        """Waits until everything is sent, `longest` seconds at most. Whether it is."""
        with self.ready:
            return self.ready.wait_for(lambda: not (self.waiting or self.pictures or self.sending), longest)


class Link:
    def __init__(self, key, phone=None):
        self.key, self.phone = key, phone      # phone: its saved entry, or None while waiting to be paired
        self.socket = None
        self.outbox = Outbox(self._send_now)
        self.online = False                    # a phone page is connected right now
        self.stopped = threading.Event()
        self.started = time.time()
        threading.Thread(target=self.run, daemon=True, name="urPal phone link").start()

    def url(self):
        base = RELAY.replace("https://", "wss://", 1).replace("http://", "ws://", 1)
        return f"{base}/ws/{room(self.key)}?role=pc"

    def run(self):
        delay = 1
        while not self.stopped.is_set():
            if self.phone is None and time.time() - self.started > PAIR_TIME:
                break
            try:
                self.socket = Socket(self.url())
                self.socket.sock.settimeout(KEEPALIVE + 15)
                delay = 1
                self.listen()
            except (OSError, ConnectionError, ValueError):
                pass
            finally:
                self.online = False
                if self.socket:
                    self.socket.close()
                self.socket = None
            self.stopped.wait(delay)
            delay = min(delay * 2, 15)   # a phone waiting for its PC never waits long
        with LOCK:
            if LINKS.get("pairing") is self:
                del LINKS["pairing"]

    def listen(self):
        quiet = 0
        while not self.stopped.is_set():
            try:
                text = self.socket.recv()
            except (socket.timeout, TimeoutError):
                quiet += 1
                if quiet > 1:
                    raise ConnectionError("The relay stopped answering.")
                self.socket.send('{"t":"ping"}')
                continue
            quiet = 0
            if text is None:
                return
            try:
                frame = json.loads(text)
            except ValueError:
                continue
            if not isinstance(frame, dict):
                continue
            if frame.get("t") == "peers":
                self.online = bool(frame.get("phone"))
            elif frame.get("t") == "msg" and isinstance(frame.get("d"), str):
                try:
                    message = unseal(self.key, frame["d"])
                except (ValueError, TypeError):
                    continue  # not from this phone: ignore it
                if fresh(message):
                    threading.Thread(target=handle_message, args=(self, message), daemon=True).start()

    def send(self, message, wanted=None):
        """Puts it in the outbox and is done: never waits for the connection."""
        if self.socket:
            self.outbox.put(json.dumps({"t": "msg", "d": seal(self.key, message)}), wanted)
        return bool(self.socket)

    def _send_now(self, text):
        line = self.socket
        try:
            if line:
                line.send(text)
        except OSError:  # half a message may have gone, so nothing after it would be understood: a fresh connection
            line.drop()

    def notify(self, title, body):
        """Wakes the phone with a notification, if its page is closed (the relay decides)."""
        if self.socket:
            self.outbox.put(json.dumps({"t": "push", "d": seal(self.key, {"title": title[:80], "body": body[:200]})}))

    def stop(self):
        self.stopped.set()
        if self.socket:
            if self.outbox.empty(GOODBYE):
                self.socket.close()
            else:
                self.socket.drop()


def phone_links():
    with LOCK:
        return [link for name, link in LINKS.items() if name != "pairing"]


def broadcast(message):
    """Sends to every paired phone. A phone that can't be reached never affects the task or the island."""
    for link in phone_links():
        try:
            link.send(message)
        except Exception:
            pass


def notify(title, body):
    for link in phone_links():
        try:
            link.notify(title, body)
        except Exception:
            pass


# ---------- what phones are told ----------

def _clean(value, limit=TEXT_LIMIT):
    """JSON-safe copy of an event field, without private parts (keys starting with _) and long text cut."""
    if isinstance(value, str):
        return value[:limit]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): _clean(v, limit) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, (list, tuple)):
        return [_clean(v, limit) for v in value[:40]]
    return str(value)[:limit]


def tap(emit, prompt, source="pc"):
    """Wraps a task's emit so every phone follows the task live. Returns (emit, finish)."""
    task = {"id": uuid.uuid4().hex[:12], "prompt": prompt[:TEXT_LIMIT], "from": source, "at": int(time.time() * 1000),
            "events": [], "done": False}
    with LOCK:
        RECENT.append(task)
    broadcast({"type": "task", "task": {k: task[k] for k in ("id", "prompt", "from", "at")}})

    def forward(kind, fields):
        kind = "reply" if kind == "said" else kind  # a spoken task's answers: the phone knows them as replies
        if kind not in FORWARDED:
            return
        event = dict(_clean(fields), type=kind)
        with LOCK:
            task["events"] = (task["events"] + [event])[-EVENTS_KEPT:]
            if kind in ("done", "error"):
                task["done"] = True
        broadcast({"type": "event", "task": task["id"], "event": event})
        if kind == "approval":
            approval(task, event, source)
        elif kind in ("done", "error") and source == "phone":
            notify("urPal · " + ("Done" if kind == "done" else "Stopped"),
                   fields.get("label") or fields.get("message") or task["prompt"])

    def wrapped(kind, **fields):
        try:
            emit(kind, **fields)
        finally:
            try:
                forward(kind, fields)
            except Exception:  # the phone must never break a task
                pass

    def finish():
        if not task["done"]:
            with LOCK:
                task["done"] = True
            broadcast({"type": "event", "task": task["id"], "event": {"type": "done", "label": "Stopped"}})

    return wrapped, finish


def approval(task, event, source):
    ident = event.get("id")
    if STATE["screenshots"] and phone_links():
        threading.Thread(target=send_screenshot, args=(task, ident), daemon=True).start()

    def remind():
        import agent
        with agent.LOCK:
            waiting = ident in agent.PENDING
        if waiting:
            notify("urPal needs your OK", event.get("title") or "Approve or deny on your phone")
    if source == "phone":
        remind()
    else:  # started at the PC: only buzz the phone if nobody answers there for a while
        timer = threading.Timer(AWAY_AFTER, remind)
        timer.daemon = True
        timer.start()


def screenshot():
    """PNG of the window in front, as it is now: nothing is moved or focused."""
    import desktop_apps
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    if not hwnd:
        return None
    for width in (900, 640, 420):
        image, blank = desktop_apps._capture(hwnd, width)
        if blank:
            return None
        if len(image) <= SHOT_LIMIT:
            return image
    return None


def send_screenshot(task, ident):
    try:
        image = screenshot()
    except Exception:  # a window that can't be captured: the card still works, in words
        image = None
    if not image:
        return
    import agent
    shot = base64.b64encode(image).decode()

    def wanted():
        with agent.LOCK:
            return ident in agent.PENDING
    with LOCK:
        for event in task["events"]:
            if event.get("type") == "approval" and event.get("id") == ident:
                event["shot"] = shot
    if task.get("from") == "pc":  # its upload would only slow down Gemini's own connection
        time.sleep(PICTURE_AFTER)
        if not wanted():
            return
    for link in phone_links():
        if link.online:  # a phone that opens later gets it with everything else (snapshot)
            try:
                link.send({"type": "shot", "task": task["id"], "id": ident, "png": shot}, wanted)
            except Exception:  # noqa: BLE001 - the card still works, in words
                pass


def snapshot():
    """Recent tasks for a phone that just opened. Screenshots only for approvals still waiting."""
    import agent
    with agent.LOCK:
        waiting = set(agent.PENDING)
    with LOCK:
        tasks = []
        for task in RECENT:
            events = [event if event.get("id") in waiting or "shot" not in event else
                      {k: v for k, v in event.items() if k != "shot"} for event in task["events"]]
            tasks.append(dict(task, events=events))
    return {"type": "state", "pc": os.environ.get("COMPUTERNAME", "your PC"), "tasks": tasks, "waiting": sorted(waiting),
            "screenshots": STATE["screenshots"], "can_stop": True}


def busy():
    with LOCK:
        return any(not task["done"] for task in RECENT)


# ---------- messages from a phone ----------

def handle_message(link, message):
    import agent
    kind = message.get("type")
    if link.phone is None:                      # waiting for the phone that scans the QR code
        if kind == "hello":
            paired(link, str(message.get("device") or "Phone"))
        return
    if kind == "hello" or kind == "sync":
        link.send(snapshot())
    elif kind == "task":
        prompt = message.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            return
        if len(prompt.strip()) > TEXT_LIMIT:
            link.send({"type": "busy", "message": TOO_LONG.format(length=len(prompt.strip()))})
            return
        if busy():
            link.send({"type": "busy", "message": "urPal is busy with another task. Try again when it's done."})
            return
        threading.Thread(target=run_task, args=(prompt.strip(),), daemon=True, name="urPal phone task").start()
    elif kind == "stop":
        link.send({"type": "stopping", "stopped": agent.stop()})
    elif kind == "decide":
        ident, decision = message.get("id"), message.get("decision")
        ok = isinstance(ident, str) and decision in ("run", "cancel", "trust") and agent.decide(ident, decision)
        link.send({"type": "decided", "id": ident, "ok": bool(ok)})
    elif kind == "bye":
        remove(link.phone["id"], tell=False)


def run_task(prompt):
    emit, finish = tap(lambda kind, **fields: None, prompt, source="phone")
    try:
        RUNNER[0](prompt, emit)
    finally:
        finish()


def paired(link, device):
    device = " ".join(device.split())[:40] or "Phone"
    phone = {"id": uuid.uuid4().hex[:12], "name": device, "added": int(time.time()), "key": link.key}
    with LOCK:
        if LINKS.get("pairing") is not link:
            return
        del LINKS["pairing"]
        link.phone = phone
        LINKS[phone["id"]] = link
        STATE["phones"].append(phone)
        save(STATE)
    link.send({"type": "welcome", "pc": os.environ.get("COMPUTERNAME", "your PC"), "id": phone["id"]})
    link.send(snapshot())


# ---------- the Settings page ----------

def pair():
    """Starts pairing a phone. Returns the link its QR code opens."""
    if not RELAY:
        raise ValueError("The phone remote isn't available in this version of urPal yet.")
    key = secrets.token_bytes(32)
    with LOCK:
        old = LINKS.pop("pairing", None)
        LINKS["pairing"] = Link(key)
    if old:
        old.stop()
    return {"url": f"{RELAY}/#{b64url(key)}", "expires": PAIR_TIME}


def cancel_pairing():
    with LOCK:
        link = LINKS.pop("pairing", None)
    if link:
        link.stop()


def remove(ident, tell=True):
    with LOCK:
        link = LINKS.pop(ident, None)
        STATE["phones"] = [p for p in STATE["phones"] if p["id"] != ident]
        save(STATE)
    if link:
        if tell:
            link.send({"type": "unpaired"})
        link.stop()


def set_screenshots(on):
    with LOCK:
        STATE["screenshots"] = on is True
        save(STATE)
    broadcast({"type": "settings", "screenshots": STATE["screenshots"]})


def info():
    with LOCK:
        pairing = LINKS.get("pairing")
        phones = [{"id": p["id"], "name": p["name"], "added": p["added"],
                   "online": bool(LINKS.get(p["id"]) and LINKS[p["id"]].online)} for p in STATE["phones"]]
    return {"available": bool(RELAY), "phones": phones, "screenshots": STATE["screenshots"],
            "pairing": bool(pairing) and time.time() - pairing.started < PAIR_TIME}


def handle(action, payload):
    """remote_* requests from the Settings page. Returns a JSON-ready result; ValueError for a bad request."""
    if action == "remote_info":
        return info()
    if action == "remote_pair":
        return pair()
    if action == "remote_cancel":
        cancel_pairing()
        return info()
    if action == "remote_remove":
        if not isinstance(payload.get("id"), str):
            raise ValueError("Choose a phone.")
        remove(payload["id"])
        return info()
    if action == "remote_screenshots":
        set_screenshots(payload.get("on"))
        return info()
    raise ValueError("Unknown request.")


def start(runner):
    """Called once at startup: connects every paired phone. runner(prompt, emit) runs a task like the island does."""
    RUNNER[0] = runner
    loaded = load()
    with LOCK:
        STATE.update(loaded)
        if RELAY:
            for phone in STATE["phones"]:
                LINKS[phone["id"]] = Link(phone["key"], phone)
