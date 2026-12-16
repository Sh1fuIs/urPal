"""The link between urPal and its Chrome extension (the extension folder in the app).

The extension asks this bridge for jobs (open a page in urPal's tab group, read it, click, type) and posts back
the results. It listens on 127.0.0.1 only, and answers only the urPal extension: web pages can't reach it,
because it requires a header a page can't send to another site without this server's permission (which it never
gives), refuses any other origin, and refuses other Host names (DNS rebinding)."""
import json
import queue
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

_jobs = queue.Queue()
_results = {}
_pending = set()   # jobs urPal is still waiting for; a late answer is dropped
_done = threading.Condition()
_last_poll = [0.0]
_reload_asked = [0.0]
EXTENSION = Path(__file__).resolve().parents[1] / "extension" / "manifest.json"
_server = []


def folder_version():
    """The version of the extension in urPal's folder (what Chrome should be running)."""
    try:
        return str(json.loads(EXTENSION.read_text(encoding="utf-8")).get("version") or "")
    except (OSError, ValueError):
        return ""


_running = [""]  # the extension version Chrome said it runs, in its last poll


def running_version():
    return _running[0]


def outdated(running):
    """Chrome runs an older copy than urPal's folder holds, and it wasn't asked to reload in the last minute.
    (Chrome loads a folder extension once; after a urPal update it has to be told to load the new files.)"""
    newest = folder_version()
    if not running or not newest or running == newest or time.time() - _reload_asked[0] < 60:
        return False
    _reload_asked[0] = time.time()
    return True


class NotConnected(Exception):
    pass


def connected():
    return time.time() - _last_poll[0] < ALIVE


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
        return {"ok": False, "error": "Chrome didn't answer in time. The page may still be loading: read it again."}
    return result if isinstance(result, dict) else {"ok": False, "error": "Chrome sent an unreadable answer."}


def _next_job():
    """The next job that hasn't expired (a late click must never happen after urPal gave up on it)."""
    deadline = time.time() + POLL_WAIT
    while True:
        try:
            job = _jobs.get(timeout=max(0.1, deadline - time.time()))
        except queue.Empty:
            return None
        if job["until"] > time.time():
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
        _last_poll[0] = time.time()
        _running[0] = self.headers.get("X-urPal-Version", "")
        if outdated(_running[0]):
            return self.reply(200, {"id": "reload", "cmd": "reload", "args": {}})
        job = _next_job()
        _last_poll[0] = time.time()
        if job is None:
            return self.reply(204)
        self.reply(200, {"id": job["id"], "cmd": job["cmd"], "args": job["args"]})

    def do_POST(self):
        if self.path != "/bridge/result" or not self.allowed():
            return self.reply(403)
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self.reply(413)
        try:
            body = json.loads(self.rfile.read(length))
        except ValueError:
            return self.reply(400)
        _last_poll[0] = time.time()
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
