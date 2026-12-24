"""The link between urPal and its Chrome extension (the extension folder in the app).

The extension asks this bridge for jobs (open a page in urPal's tab group, read it, click, type) and posts back
the results. It listens on 127.0.0.1 only, and answers only the urPal extension: web pages can't reach it,
because it requires a header a page can't send to another site without this server's permission (which it never
gives), refuses any other origin, and refuses other Host names (DNS rebinding)."""
import json
import queue
import re
import select
import socket
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 47613
EXTENSION_ID = "hhcflcodkfnljkldagpbpoeepidhhhfp"   # fixed by the "key" in extension/manifest.json
POLL_WAIT = 20      # seconds a poll waits for a job
ALIVE = 45          # the extension counts as connected if it polled this recently
MAX_BODY = 8_000_000
LOOK = 0.5          # seconds between looks at whether a waiting poll is still there

_jobs = queue.Queue()
_results = {}
_pending = set()   # jobs urPal is still waiting for; a late answer is dropped
_done = threading.Condition()
_last_poll = [0.0]
_reload_asked = [0.0]
_reloads = {}      # an extension version Chrome runs -> how often it was asked to load the folder's
RELOADS = 2
_held = [0]        # polls held open right now: a job given now reaches Chrome at once
_held_lock = threading.Lock()
_handlers = {}     # what the extension tells urPal by itself (a page loaded, a card answered): kind -> function
QUICK = 1.5        # seconds at most for a command on an agent's path; past it urPal does it the old way
_sick = [0.0]      # when Chrome last missed QUICK: until it answers again, no job waits on it
EXTENSION = Path(__file__).resolve().parents[1] / "extension" / "manifest.json"
_server = []


def folder_version():
    """The version of the extension in urPal's folder (what Chrome should be running)."""
    try:
        return str(json.loads(EXTENSION.read_text(encoding="utf-8")).get("version") or "")
    except (OSError, ValueError):
        return ""


_running = [""]  # the extension version Chrome said it runs, in its last poll
_same = set()    # versions that were still the same after the reload they were asked for: that copy comes from another folder
_polls = [0]     # polls by such a version since it was asked: the worker that got the job sends one more at once, the next is from the copy loaded again
RELOADED = 1     # seconds after which any poll is


def running_version():
    return _running[0]


def polled(running):
    """The extension just asked for a job, running this version. One that asks again after the reload it was told to do is a copy from another folder."""
    _last_poll[0], _running[0] = time.time(), running
    if running in _reloads:
        _polls[0] += 1
        if _polls[0] > 1 or time.time() - _reload_asked[0] > RELOADED:
            _same.add(running)


def _numbers(version):
    return [int(n) for n in re.findall(r"\d+", str(version))]


def outdated(running):
    """Chrome runs an older copy than urPal's folder holds, and it wasn't asked to reload in the last minute.
    (Chrome loads a folder extension once; after a urPal update it has to be told to load the new files.)
    A copy that's newer, or that is still the same one after RELOADS, comes from another folder or the store: loading it
    again changes nothing, and each time its worker forgets the agents' windows and drops the step it was on."""
    newest = folder_version()
    if not running or not newest or _numbers(running) >= _numbers(newest) or time.time() - _reload_asked[0] < 60:
        return False
    if _reloads.get(running, 0) >= RELOADS:
        return False
    _reloads[running] = _reloads.get(running, 0) + 1
    _reload_asked[0], _polls[0] = time.time(), 0
    return True


def reloading():
    """urPal asked Chrome to load the newer copy in its folder less than a minute ago, and it isn't back as the same old one."""
    return time.time() - _reload_asked[0] < 60 and _running[0] not in _same


class NotConnected(Exception):
    pass


def connected():
    return time.time() - _last_poll[0] < ALIVE


def ready():
    """Chrome takes a job this very moment: its extension polled just now, or has a poll waiting here. False costs nothing,
    so urPal falls back to the old way at once and never waits on Chrome."""
    return connected() and (_held[0] > 0 or time.time() - _last_poll[0] < 1) and time.time() - _sick[0] > ALIVE


def sick():
    """Chrome missed QUICK less than ALIVE seconds ago: the agents' commands skip it until then."""
    return time.time() - _sick[0] <= ALIVE


def quick(cmd, timeout=QUICK, **args):
    """A command on an agent's path: its result, or None at once when Chrome can't take it now, and None after `timeout`
    when it didn't answer (then Chrome isn't asked again on the path for ALIVE seconds: no second wait)."""
    if not ready():
        return None
    try:
        result = call(cmd, timeout, **args)
    except NotConnected:
        return None
    if result.get("late"):
        _sick[0] = time.time()
        return None
    return result


def send(cmd, **args):
    """A command nobody waits for (a colour, a card closing): queued, never blocks."""
    if not connected():
        return False
    _jobs.put({"id": uuid.uuid4().hex, "cmd": cmd, "args": args, "until": time.time() + 10})
    return True


def on(kind, handler):
    """handler(event) runs when the extension tells urPal something of this kind (in the bridge's thread: keep it short)."""
    _handlers[kind] = handler


def call(cmd, timeout=45, **args):
    """Run a command in Chrome and return its result (a dict). Raises NotConnected if the extension isn't there."""
    if not connected():
        raise NotConnected()
    job = {"id": uuid.uuid4().hex, "cmd": cmd, "args": args, "until": time.time() + timeout}
    with _done:
        _pending.add(job["id"])
    _jobs.put(job)
    with _done:
        _done.wait_for(lambda: job["id"] in _results, timeout)
        _pending.discard(job["id"])
        result = _results.pop(job["id"], None)
    if result is None:
        return {"ok": False, "late": True, "error": "Chrome didn't answer in time. The page may still be loading: read it again."}
    return result if isinstance(result, dict) else {"ok": False, "error": "Chrome sent an unreadable answer."}


def _gone(connection):
    """The extension's poll was dropped (Chrome put its worker to sleep, or closed): nothing reads an answer sent there."""
    try:
        readable, _, _ = select.select([connection], [], [], 0)
        return bool(readable) and connection.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True


def _again(job):
    """A job taken by a poll nobody reads any more: first in line again, for the next poll."""
    with _jobs.mutex:
        _jobs.queue.appendleft(job)
        _jobs.unfinished_tasks += 1
        _jobs.not_empty.notify()


def _next_job(connection=None):
    """The next job that hasn't expired (a late click must never happen after urPal gave up on it), or None at the end
    of the wait, or as soon as the poll was dropped (then it doesn't count as Chrome being ready)."""
    deadline = time.time() + POLL_WAIT
    while True:
        try:
            job = _jobs.get(timeout=max(0.05, min(LOOK, deadline - time.time())))
        except queue.Empty:
            if time.time() >= deadline or (connection is not None and _gone(connection)):
                return None
            continue
        if job["until"] <= time.time():
            continue
        if connection is not None and _gone(connection):
            _again(job)
            return None
        return job


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def allowed(self):
        if self.headers.get("Host", "") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return False
        if self.headers.get("X-urPal-Bridge") != "1":
            return False
        origin = self.headers.get("Origin")
        return not origin or origin == f"chrome-extension://{EXTENSION_ID}"

    def reply(self, code, body=None):
        data = json.dumps(body).encode() if body is not None else b""
        self.send_response(code)
        if data:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def do_OPTIONS(self):  # no CORS: web pages never get permission to talk to the bridge
        self.reply(403)

    def do_GET(self):
        if self.path != "/bridge/poll" or not self.allowed():
            return self.reply(403)
        polled(self.headers.get("X-urPal-Version", ""))
        if outdated(_running[0]):
            return self.reply(200, {"id": "reload", "cmd": "reload", "args": {}})
        with _held_lock:
            _held[0] += 1
        try:
            job = _next_job(self.connection)
        finally:
            with _held_lock:
                _held[0] -= 1
        if job is None:
            if not _gone(self.connection):
                _last_poll[0] = time.time()
                self.reply(204)
            return
        try:
            # until: past it urPal does it another way, so the page must not do it any more (background.js, start)
            self.reply(200, {"id": job["id"], "cmd": job["cmd"], "args": job["args"], "until": job["until"]})
        except OSError:  # the poll went away just now: the job waits for the next one
            _again(job)
            return
        _last_poll[0] = time.time()

    def do_POST(self):
        if self.path not in ("/bridge/result", "/bridge/event") or not self.allowed():
            return self.reply(403)
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self.reply(413)
        try:
            body = json.loads(self.rfile.read(length))
        except ValueError:
            return self.reply(400)
        _last_poll[0] = time.time()
        if not isinstance(body, dict):
            return self.reply(400)
        if self.path == "/bridge/event":
            handler = _handlers.get(str(body.get("kind")))
            if handler:
                try:
                    handler(body)
                except Exception:  # noqa: BLE001 - one odd event never stops the bridge
                    pass
            return self.reply(204)
        with _done:
            if str(body.get("id")) in _pending:
                _results[str(body.get("id"))] = body.get("result")
                _done.notify_all()
        self.reply(204)


def start():
    """Start the bridge once, in the background. If the port is taken, urPal works without Chrome."""
    if _server:
        return True
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        return False
    server.daemon_threads = True
    _server.append(server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return True
