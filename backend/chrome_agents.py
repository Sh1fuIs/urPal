"""The agents' windows in Chrome, through urPal's own extension (extension/ in the app).

When the extension is connected, each agent's window is opened by Chrome itself, in a tab group of the agent's colour,
with a coloured edge and its name on the page. Chrome then tells urPal the moment a page starts and finishes loading, so
the fixed waits after a click or an address end as soon as the page is there. Clicks that Windows can't press are pressed
inside the agent's own page, so the two agents click at the same time and the real mouse stays free. An approval card
shows next to the button, in the agent's own window. When the task ends, the groups, colours, cards and windows go.

Speed is the rule here: nothing in this file waits on Chrome when it isn't there. ready() is a look at the bridge (no
call), every command on an agent's path has a short limit, and a miss means the old way at once. Every wait that the
extension shortens keeps the old wait as its limit, so with Chrome it's never slower than without.

Only pure Python at the top: the Windows parts are imported where they're used, so the logic is tested anywhere."""
import re
import threading
import time

import chrome_bridge

VERSION = (1, 4, 0)  # the extension that knows the agents' commands
GROUP_COLOURS = {"grey": None, "blue": 220, "red": 0, "yellow": 50, "green": 130, "pink": 330, "purple": 275, "cyan": 185,
                 "orange": 25}
NAMED = {"orange": "orange", "pink": "pink", "yellow": "yellow", "black": "grey"}  # an agent's name is its colour (cursors.THEMES)

_lock = threading.Lock()
_windows = {}   # hwnd -> {"id": Chrome's window id, "name", "colour", "since": when it opened}
_pages = {}     # Chrome's window id -> [(time, "loading" | "complete", url)]
_cards = {}     # approval id -> hwnd
_used = [False]  # this task's crew opened a window through Chrome


def version_of(text):
    try:
        return tuple(int(part) for part in str(text).split(".")[:3])
    except ValueError:
        return ()


def too_old():
    """Chrome runs this extension from somewhere else than urPal's folder, older than the agents need, and reloading it
    didn't help: worth one line to the user. A look, never a call."""
    running = version_of(chrome_bridge.running_version())
    return chrome_bridge.connected() and bool(running) and running < VERSION and not chrome_bridge.reloading()


def ready():
    """Chrome can take an agent's command now, and its extension knows the agents' commands. A look, never a call."""
    return chrome_bridge.ready() and version_of(chrome_bridge.running_version()) >= VERSION


def group_colour(hex_colour):
    """The tab group colour (Chrome has nine) nearest to an agent's colour."""
    hue = hue_of(hex_colour)
    if hue is None:
        return "grey"
    best, gap = "grey", 999
    for name, at in GROUP_COLOURS.items():
        if at is None:
            continue
        far = min(abs(hue - at), 360 - abs(hue - at))
        if far < gap:
            best, gap = name, far
    return best


def hue_of(hex_colour):
    match = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(hex_colour or "").strip())
    if not match:
        return None
    r, g, b = (int(match.group(1)[i:i + 2], 16) / 255 for i in (0, 2, 4))
    high, low = max(r, g, b), min(r, g, b)
    if high - low < 0.08:
        return None  # grey
    if high == r:
        hue = (g - b) / (high - low) % 6
    elif high == g:
        hue = (b - r) / (high - low) + 2
    else:
        hue = (r - g) / (high - low) + 4
    return hue * 60


# ---------- what the extension tells urPal by itself ----------

def _page(event):
    try:
        window = int(event.get("window"))
    except (TypeError, ValueError):
        return
    status = event.get("status")
    if status not in ("loading", "complete"):
        return
    with _lock:
        if window not in _pages and len(_pages) >= 16:  # the user's own windows say nothing; a few stray ones at most
            _pages.pop(next(iter(_pages)))
        news = _pages.setdefault(window, [])
        news.append((time.time(), status, str(event.get("url") or "")[:300]))
        del news[:-20]


def _decide(event):
    import agent
    ident, choice = str(event.get("id") or ""), event.get("decision")
    if choice in ("run", "cancel"):
        agent.decide(ident, choice)


def _closed(event):
    with _lock:
        for hwnd, known in list(_windows.items()):
            if known["id"] == event.get("window"):
                _windows.pop(hwnd, None)
                _pages.pop(known["id"], None)


def _ask(event):
    """Ask urPal about…, Compare…, typed in the side panel: a task of its own, like one sent from a paired phone. Its
    progress and answer go back to the side panel."""
    import remote
    prompt = " ".join(str(event.get("text") or "").split())[:2000]
    if not prompt:
        return
    if remote.busy() or not remote.RUNNER[0]:
        chrome_bridge.send("answer", state="busy", text="urPal is busy with another task. Try again when it's done.")
        return

    def tell(kind, fields):
        if kind == "status" and fields.get("label"):
            chrome_bridge.send("answer", state="working", text=str(fields["label"])[:200])
        elif kind == "reply" and fields.get("text"):
            chrome_bridge.send("answer", state="reply", text=str(fields["text"])[:2000])
        elif kind in ("done", "error"):
            chrome_bridge.send("answer", state="done", text=str(fields.get("message") or "")[:300])

    def run():
        emit, done = remote.tap(lambda kind, **fields: tell(kind, fields), prompt, source="chrome")
        try:
            remote.RUNNER[0](prompt, emit)
        finally:
            done()
    chrome_bridge.send("answer", state="working", text="Starting")
    threading.Thread(target=run, daemon=True, name="urPal Chrome task").start()


def _stop(_event):
    import agent
    agent.stop()


def _show(event):
    """Show Orange's window: brought to the front."""
    import desktop_apps
    hwnd = hwnd_of(event.get("window"))
    if hwnd:
        desktop_apps.bring_to_front(hwnd)


for _kind, _handler in (("page", _page), ("decide", _decide), ("closed", _closed), ("ask", _ask), ("stop", _stop),
                        ("show", _show)):
    chrome_bridge.on(_kind, _handler)


def hwnd_of(window):
    with _lock:
        return next((h for h, w in _windows.items() if w["id"] == window), None)


def window_of(hwnd):
    with _lock:
        known = _windows.get(hwnd)
        return known["id"] if known else None


def owns(hwnd):
    """An agent's window that Chrome opened for urPal: clicks, typing and waits there can go through the extension."""
    return window_of(hwnd) is not None


# ---------- opening ----------

def open_window(name, colour, url, area, scale=1.0, task=""):
    """Has Chrome open a window for an agent, at its place, in a tab group of its colour. Chrome's window id, or None (the
    old way then). area: (left, top, width, height) in screen pixels; Chrome wants them at 100% size (scale)."""
    if not ready():
        return None
    left, top, width, height = (int(round(v / (scale or 1))) for v in area)
    got = chrome_bridge.quick("agent_open", timeout=3, url=url, name=name, hex=colour, colour=NAMED.get(str(name).casefold()) or group_colour(colour),
                              left=left, top=top, width=width, height=height, task=task[:300])
    if not got or not got.get("ok") or not isinstance(got.get("window"), int):
        return None
    _used[0] = True
    return got["window"]


def own(hwnd, window, name, colour):
    with _lock:
        _windows[hwnd] = {"id": window, "name": name, "colour": colour, "since": time.time()}
        _pages.setdefault(window, [])


# ---------- page loads: what the extension said, no call ----------

def loading(hwnd):
    """True while the agent's page loads, False once it has, None when Chrome hasn't said (the old way asks Windows)."""
    window = window_of(hwnd)
    if window is None or not chrome_bridge.connected():
        return None
    with _lock:
        news = list(_pages.get(window) or [])
    return news[-1][1] == "loading" if news else None


def loaded_since(hwnd, since):
    """A page that began loading after `since` has finished: True; still loading: False; none began: None."""
    window = window_of(hwnd)
    if window is None:
        return None
    with _lock:
        news = [n for n in _pages.get(window) or [] if n[0] >= since]
    if not news:
        return None
    return news[-1][1] == "complete"


def wait_drawn(hwnd, since, most, step=0.02, clock=time.time, sleep=time.sleep):
    """After a new page showed up: waits until Chrome says it has loaded, but never longer than `most` (the old fixed wait).
    Without Chrome's word it's the old wait. Returns the seconds waited."""
    began = clock()
    if window_of(hwnd) is None:
        sleep(most)
        return clock() - began
    while clock() - began < most:
        if loaded_since(hwnd, since) is True:
            break
        sleep(step)
    return clock() - began


# ---------- doing things in the page ----------

def viewport(hwnd):
    """Where the page itself is drawn in the window, in screen pixels: (left, top, right, bottom), or None."""
    try:
        import ctypes
        from ctypes import wintypes
    except ImportError:
        return None
    user32 = ctypes.WinDLL("user32")
    found = []
    name = ctypes.create_unicode_buffer(64)

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(child, _):
        user32.GetClassNameW(child, name, 64)
        if name.value == "Chrome_RenderWidgetHostHWND" and user32.IsWindowVisible(child):
            rect = wintypes.RECT()
            user32.GetWindowRect(child, ctypes.byref(rect))
            found.append((rect.left, rect.top, rect.right, rect.bottom))
        return True
    user32.EnumChildWindows(wintypes.HWND(hwnd), each, 0)
    return max(found, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), default=None)


def in_page(hwnd, x, y):
    """A screen pixel as the page's own spot: dict(x, y, vw, vh) for the extension, or None when it isn't on the page."""
    rect = viewport(hwnd)
    if not rect:
        return None
    left, top, right, bottom = rect
    if not (left <= x < right and top <= y < bottom) or right - left < 50:
        return None
    return {"x": x - left, "y": y - top, "vw": right - left, "vh": bottom - top}


def press_at(hwnd, x, y, name, double=False):
    """Presses the thing named `name` at a screen pixel inside the agent's own page: no mouse, no focus, at the same time as
    the other agent. A result like the real click's, or None (the real mouse then): Chrome isn't there, the spot isn't on
    the page, what's there isn't what was named, or it's something only a real click opens (a file picker, a drop-down)."""
    window = window_of(hwnd)
    if window is None or not str(name or "").strip():
        return None
    spot = in_page(hwnd, x, y)
    if not spot:
        return None
    got = chrome_bridge.quick("press_at", window=window, name=str(name)[:120], double=bool(double), **spot)
    if not got or not got.get("ok"):
        return None
    return {"ok": True, "pressed": f"{got.get('what') or name} (inside the page)"[:80], "in_page": True}


def focus_at(hwnd, x, y):
    """Puts the cursor in the text box at a screen pixel, inside the page. True, False (no box there), None (old way)."""
    window = window_of(hwnd)
    spot = in_page(hwnd, x, y) if window is not None else None
    if not spot:
        return None
    got = chrome_bridge.quick("focus_at", window=window, **spot)
    if not got:
        return None
    return bool(got.get("ok"))


def type_in(hwnd, text, replace=False):
    """Types into the box that has the cursor in the agent's page, without the clipboard or the keyboard. A result like
    desktop_apps.type_into's, or None (the old way)."""
    window = window_of(hwnd)
    if window is None:
        return None
    got = chrome_bridge.quick("type_in", window=window, text=text, replace=bool(replace))
    if not got:
        return None
    if got.get("password"):
        return {"ok": False, "password_field": True}
    if got.get("no_box"):
        return None  # Windows' own checks say what's wrong
    if not got.get("ok"):
        return None
    return {"ok": True, "verified": bool(got.get("verified")), "in_page": True}


def go(hwnd, url):
    """Goes to an address in the agent's window, as ctrl+l and typing it would. True, or None (the keys then)."""
    window = window_of(hwnd)
    if window is None:
        return None
    got = chrome_bridge.quick("go", window=window, url=url)
    return True if got and got.get("ok") else None


def new_tab(hwnd, url):
    """Opens an address in a new tab of the agent's window, in its group, as ctrl+t would. True, or None (the keys then)."""
    window = window_of(hwnd)
    if window is None:
        return None
    got = chrome_bridge.quick("new_tab", window=window, url=url)
    return True if got and got.get("ok") else None


def find(hwnd, words, which=1):
    """Shows the `which`th place of the words on the page, selected, with the agent's tag beside it, as ctrl+f, typing and
    Enter would. The places found (0 when none), or None (the keys then)."""
    window = window_of(hwnd)
    if window is None:
        return None
    with _lock:
        known = _windows.get(hwnd) or {}
    got = chrome_bridge.quick("find", window=window, text=words, which=int(which), name=known.get("name", ""),
                              hex=known.get("colour", ""))
    if not got or not got.get("ok"):
        return None
    return int(got.get("count") or 0)


KEYS = {"alt+left": "back", "browserback": "back", "alt+right": "forward", "browserforward": "forward",
        "ctrl+r": "reload", "f5": "reload", "ctrl+tab": "next_tab", "ctrl+pagedown": "next_tab",
        "ctrl+shift+tab": "previous_tab", "ctrl+pageup": "previous_tab"}


def key(hwnd, keys):
    """Chrome's own shortcuts that the extension does without the keyboard (back, forward, reload, the next tab). True when
    done, None for every other key (pressed as before)."""
    what = KEYS.get(" ".join(str(keys or "").casefold().replace(" ", "").split()))
    window = window_of(hwnd)
    if not what or window is None:
        return None
    got = chrome_bridge.quick("page_key", window=window, key=what)
    return True if got and got.get("ok") else None


# ---------- approval cards, status, the end ----------

def card(hwnd, ident, x, y, title, detail, confirm, name, colour):
    """Shows the approval card next to the spot in the agent's own window. Never waits: the island's card is up as well."""
    window = window_of(hwnd)
    if window is None:
        return False
    spot = in_page(hwnd, x, y) if x is not None else None
    with _lock:
        _cards[ident] = hwnd
    return chrome_bridge.send("card", window=window, id=ident, title=str(title)[:120], detail=str(detail)[:300],
                              confirm=str(confirm or "Allow")[:20], name=name, hex=colour, **(spot or {}))


def card_gone(ident):
    """The card was answered (here, on the island or on a phone) or the run stopped: it goes at once."""
    with _lock:
        hwnd = _cards.pop(ident, None)
    window = window_of(hwnd) if hwnd else None
    if window is not None:
        chrome_bridge.send("card_close", window=window, id=ident)


def status(hwnd, state, text=""):
    """What an agent is doing, for its tab group's name, the badge and the side panel. Never waits."""
    window = window_of(hwnd)
    if window is not None:
        chrome_bridge.send("agent_status", window=window, state=state, text=str(text)[:160])


def begin():
    _used[0] = False


def finish(close=True):
    """The task is over: every group, colour, tag and card goes, and the agents' windows close (unless what comes next
    still works in them). Never waits on Chrome."""
    with _lock:
        mine = dict(_windows)
        _windows.clear()
        _pages.clear()
        _cards.clear()
    if mine:
        chrome_bridge.send("agent_done", windows=[w["id"] for w in mine.values()], close=bool(close))
    _used[0] = False
    return set(mine) if close else set()
