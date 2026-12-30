"""Reads what's in a window without a screenshot: its buttons, text boxes, list items, links and text, with their
names and positions, from Windows UI Automation (the same thing screen readers use, built into Windows, called with
plain ctypes). One cached request fetches everything at once, so even a big window takes a fraction of a second.
Apps that draw everything themselves (games, video) have nothing to list; then the caller uses a screenshot."""
import contextlib
import re
import ctypes
import struct
import threading
import time

import ui_focus
from ui_focus import GUID, VARIANT, _automation, _method, _release

oleaut32 = ctypes.OleDLL("oleaut32")
oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
oleaut32.SysFreeString.restype = None

# UI Automation property ids
BOUNDS, CONTROL_TYPE, NAME, ENABLED, OFFSCREEN, PASSWORD, VALUE, HELP = 30001, 30003, 30005, 30010, 30022, 30019, 30045, 30013
READ_ONLY = 30046  # a value that can't be changed: File Explorer's Date modified, Type and Size cells
# Whether a checkbox is ticked and a radio button chosen: Paint's "Maintain aspect ratio" was clicked twice, on and
# off again, because the list didn't say which it was.
TOGGLE_STATE, IS_SELECTED = 30086, 30079
CAN_PRESS = 30031  # it does something when pressed: said by Windows for any part of a page or app with a click of its own, whatever it calls itself
LEAST, MOST = 30049, 30050  # how far a number box goes
DESCENDANTS = 4

KINDS = {50000: "button", 50001: "calendar", 50002: "checkbox", 50003: "combobox", 50004: "textbox", 50005: "link",
         50006: "image", 50007: "listitem", 50008: "list", 50009: "menu", 50011: "menuitem", 50012: "progress",
         50013: "radio", 50014: "scrollbar", 50015: "slider", 50016: "spinner", 50018: "tab", 50019: "tabitem",
         50020: "text", 50021: "toolbar", 50023: "tree", 50024: "treeitem", 50025: "custom", 50026: "group",
         50028: "datagrid", 50029: "dataitem", 50030: "document", 50031: "splitbutton", 50032: "window",
         50033: "pane", 50034: "header", 50035: "headeritem", 50036: "table"}
# Worth listing: things to click or type in, and text to read. Containers (panes, groups) are skipped.
USEFUL = {"button", "checkbox", "combobox", "textbox", "link", "listitem", "menuitem", "radio", "slider", "spinner",
          "tabitem", "text", "treeitem", "splitbutton", "dataitem", "headeritem", "document", "image", "custom"}
CLICKABLE = USEFUL - {"text", "image", "document"}
# A drawing area ("Using Text tool on Canvas" in Paint) is listed as "canvas": where it is can't be told by eye on a small one.
CANVAS, AREAS = re.compile(r"(?i)\bcanvas$"), {"group", "image", "custom", "pane", "document"}
# What a page or app can put a click of its own on without calling it a button. Real: the word "Close" in a tips panel was only text to Windows, so it had no number, and four
# clicks aimed by eye missed it. The second lot already is something to click when it has a name; without one it wasn't listed at all.
PARTS, NAMELESS = {"group", "pane", "text", "image", "header"}, {"custom", "listitem", "dataitem", "treeitem", "headeritem"}
DRAWING, DRAWING_LEAST = "drawing", 200  # a picture without a name in a web page, and how many screen pixels it has at least on both sides: what a page draws by itself (a game, a board, a plan) is only that to Windows
PART_NAME = 120  # letters: a part with more words in it than this is a piece of the page, not a button
MAX_ELEMENTS = 3000   # read at most this many from Windows (a huge web page has tens of thousands)
WAIT = 2.5            # seconds; an app that doesn't answer by then is treated as having nothing to list


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _cache_request(auto):
    request = ctypes.c_void_p()
    _method(auto, 20, ctypes.POINTER(ctypes.c_void_p))(auto, ctypes.byref(request))  # CreateCacheRequest
    for prop in (BOUNDS, CONTROL_TYPE, NAME, ENABLED, OFFSCREEN, PASSWORD, VALUE, READ_ONLY, TOGGLE_STATE, IS_SELECTED, LEAST, MOST, ui_focus.TEXT_EDIT, ui_focus.TAKES_KEYS, CAN_PRESS):
        _method(request, 3, ctypes.c_int)(request, prop)  # AddProperty
    return request


def _cached_variant(element, prop):
    value = VARIANT()
    _method(element, 12, ctypes.c_int, ctypes.POINTER(VARIANT))(element, prop, ctypes.byref(value))  # GetCachedPropertyValue
    return value


def _text(element, prop):
    value = _cached_variant(element, prop)
    try:
        if value.vt == 8 and value.val:  # VT_BSTR
            return ctypes.wstring_at(ctypes.c_void_p(value.val)).strip()
        return ""
    finally:
        if value.vt == 8 and value.val:
            oleaut32.SysFreeString(ctypes.c_void_p(value.val))


def _number(element, prop):
    value = _cached_variant(element, prop)
    return value.val & 0xFFFFFFFF if value.vt == 3 else None  # VT_I4


def _flag(element, prop):
    value = _cached_variant(element, prop)
    return value.vt == 11 and value.val & 0xFFFF == 0xFFFF  # VT_BOOL true


def _state(element, kind):
    """True / False for a ticked / not ticked checkbox or a chosen / not chosen radio button; None when it doesn't say."""
    if kind == "checkbox":
        state = _number(element, TOGGLE_STATE)
        return None if state not in (0, 1) else state == 1
    value = _cached_variant(element, IS_SELECTED)
    return (value.val & 0xFFFF == 0xFFFF) if value.vt == 11 else None


def _limits(element):
    """(least, most) that a number box takes; None for one without limits. Read with the list: asked afterwards, Chrome says nothing about the hours in a time field."""
    limits = []
    for prop in (LEAST, MOST):
        value = _cached_variant(element, prop)
        if value.vt != 5:  # not a number
            return None
        limits.append(struct.unpack("<d", struct.pack("<Q", value.val & 0xFFFFFFFFFFFFFFFF))[0])
    return tuple(limits) if limits[0] < limits[1] < 1e9 else None


def _bounds(element):
    rect = RECT()
    _method(element, 75, ctypes.POINTER(RECT))(element, ctypes.byref(rect))  # get_CachedBoundingRectangle
    return rect.left, rect.top, rect.right, rect.bottom


FAST_SCAN = True


# ---- Apps that show a web page in a window of its own -------------------------------------------------------------
# WhatsApp and other WebView2 apps draw their page in a second, hidden-from-view top-level window laid over their own.
# Asked about its own window, WhatsApp listed that page 26 times over (1537 controls for 59, 4 s): past WAIT, so urPal
# had no list at all and clicked by eye, missing small buttons. Asked about the page's window: the 59, in 0.06 s.
WEB_CLASS, WEB_PROGRAM, WEB_COVERS = "Chrome_WidgetWin_1", "msedgewebview2.exe", 0.9
_web_owner = {}  # page window -> the process that opened it


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong), ("pid", ctypes.c_ulong),
                ("heap", ctypes.c_size_t), ("module", ctypes.c_ulong), ("threads", ctypes.c_ulong),
                ("parent", ctypes.c_ulong), ("priority", ctypes.c_long), ("flags", ctypes.c_ulong),
                ("exe", ctypes.c_wchar * 260)]


def _parents():
    """{process id: (its program, the process that started it)} for everything running. A few ms."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    snapshot, entry, found = kernel32.CreateToolhelp32Snapshot(2, 0), _PROCESSENTRY32W(), {}
    entry.dwSize = ctypes.sizeof(entry)
    more = kernel32.Process32FirstW(ctypes.c_void_p(snapshot), ctypes.byref(entry))
    while more:
        found[entry.pid] = (entry.exe.casefold(), entry.parent)
        more = kernel32.Process32NextW(ctypes.c_void_p(snapshot), ctypes.byref(entry))
    kernel32.CloseHandle(ctypes.c_void_p(snapshot))
    return found


def _web_windows():
    """[(window, its process, its rect)] of the visible top-level windows web pages are drawn in."""
    user32 = ctypes.WinDLL("user32")  # its own copy: argument types set elsewhere don't apply
    user32.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    user32.FindWindowExW.restype = ctypes.c_void_p
    found, window = [], None
    for _ in range(200):
        window = user32.FindWindowExW(None, window, WEB_CLASS, None)
        if not window:
            break
        if user32.IsWindowVisible(ctypes.c_void_p(window)):
            found.append((window,) + _place(window))
    return found


def _place(hwnd):
    """(the process, the rect) of a window."""
    user32 = ctypes.WinDLL("user32")
    pid, rect = ctypes.c_ulong(), RECT()
    user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
    user32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rect))
    return pid.value, (rect.left, rect.top, rect.right, rect.bottom)


def web_part(hwnd):
    """The window an app's web page is really drawn in, when that's a separate one filling hwnd; else None. Only one
    the app itself opened: another app's page lying over it is never taken for its own."""
    try:
        mine, (l, t, r, b) = _place(hwnd)
        for window, pid, (wl, wt, wr, wb) in _web_windows():
            if window == hwnd or pid == mine or wl < l - 2 or wt < t - 2 or wr > r + 2 or wb > b + 2 \
                    or (wr - wl) * (wb - wt) < WEB_COVERS * (r - l) * (b - t):
                continue
            if (window, pid) not in _web_owner:
                program, parent = _parents().get(pid, ("", 0))
                _web_owner[window, pid] = parent if program == WEB_PROGRAM else 0
            if _web_owner[window, pid] == mine:
                return window
    except (OSError, ctypes.ArgumentError):
        pass
    return None


def _on_screen_only(auto, condition):
    """condition AND IsOffscreen == false (the condition given back as it was if Windows can't make it)."""
    value = VARIANT()
    value.vt, value.val = 11, 0  # VT_BOOL false
    visible, both = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        _method(auto, 23, ctypes.c_int, VARIANT, ctypes.POINTER(ctypes.c_void_p))(
            auto, OFFSCREEN, value, ctypes.byref(visible))  # CreatePropertyCondition
        _method(auto, 25, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
            auto, condition, visible, ctypes.byref(both))  # CreateAndCondition
    except OSError:
        return condition
    finally:
        _release(visible)
    _release(condition)
    return both


def _condition(auto, prop, wanted, flags=None):
    """prop == wanted, for a search: a truth value, a number, or a text (flags: 1 in any case, 2 as a part of it). The caller releases it."""
    value, made = VARIANT(), ctypes.c_void_p()
    if isinstance(wanted, bool):
        value.vt, value.val = 11, 0xFFFF if wanted else 0  # VT_BOOL
    elif isinstance(wanted, int):
        value.vt, value.val = 3, wanted  # VT_I4
    else:
        value.vt, value.val = 8, _bstr(wanted) or 0  # VT_BSTR
    try:
        if flags is None:
            _method(auto, 23, ctypes.c_int, VARIANT, ctypes.POINTER(ctypes.c_void_p))(auto, prop, value, ctypes.byref(made))  # CreatePropertyCondition
        else:
            _method(auto, 24, ctypes.c_int, VARIANT, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(auto, prop, value, flags, ctypes.byref(made))  # ...Ex
        return made
    finally:
        if value.vt == 8 and value.val:
            oleaut32.SysFreeString(ctypes.c_void_p(value.val))


def _both(auto, one, other):
    """one AND other; both are given away."""
    made = ctypes.c_void_p()
    try:
        _method(auto, 25, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, one, other, ctypes.byref(made))  # CreateAndCondition
        return made
    finally:
        _release(one)
        _release(other)


def _item(element):
    """What controls() says of one thing, from what was read with it; None for a container, and for what isn't on screen."""
    kind = KINDS.get(_number(element, CONTROL_TYPE), "")
    if kind in AREAS and CANVAS.search(_text(element, NAME)):
        kind = "canvas"
    made = kind in ("group", "custom") and _flag(element, ui_focus.TEXT_EDIT) and _flag(element, ui_focus.TAKES_KEYS)
    if made:  # a box the page made by itself. Real: YouTube's comment box was open, and typing into it was refused for half a minute
        kind = "textbox"
    part = not made and (kind in PARTS or kind in NAMELESS and not _text(element, NAME)) and _flag(element, CAN_PRESS)
    if part:
        kind = "button"  # named by the words in it: _parts
    if kind not in USEFUL and kind != "canvas" or _flag(element, OFFSCREEN):
        return None
    left, top, right, bottom = _bounds(element)
    if right - left < 2 or bottom - top < 2:
        return None
    name = _text(element, NAME)
    password = _flag(element, PASSWORD)
    value = "" if password else _text(element, VALUE)
    if kind == "image" and not name and min(right - left, bottom - top) >= DRAWING_LEAST:
        kind = DRAWING
    if not name and not value and kind not in ("textbox", "document", DRAWING) and not part:
        return None
    item = {"kind": kind, "name": name, "value": value, "password": password,
            "enabled": _flag(element, ENABLED), "rect": (left, top, right, bottom),
            "readonly": not made and _flag(element, READ_ONLY)}
    if made:
        item["made"] = True  # what it holds is only in the texts inside it: _filled
    if part:
        item["part"] = True
    if kind in ("checkbox", "radio"):
        item["on"] = _state(element, kind)
    elif kind == "button":  # a switch is a button that says on or off; any other says nothing (2)
        state = _number(element, TOGGLE_STATE)
        if state in (0, 1):
            item["on"] = state == 1
    elif kind == "spinner":
        item["range"] = _limits(element)
    return item


def _within(inner, outer):
    return outer[0] <= inner[0] and inner[2] <= outer[2] and outer[1] <= inner[1] and inner[3] <= outer[3]


def _parts(items):
    """The parts with a click of their own, each a button by its own name or the words in it. What's around other things to click is left out (a whole panel or list that listens for
    clicks), and so is what only repeats the row or link it's in. The list is in the page's own order, so what's in a part comes right after it: each is over within a few looks."""
    kept, around = [], []
    for n, item in enumerate(items):
        while around and not _within(item["rect"], around[-1]["rect"]):
            around.pop()
        if not item.pop("part", False):
            kept.append(item)
            if item["kind"] in CLICKABLE:
                around.append(item)
            continue
        words, pictures, box = [], [], item["rect"]
        for inner in items[n + 1:n + 1 + PART_NAME]:
            if not _within(inner["rect"], box):
                break
            if inner.get("part") or inner["kind"] in CLICKABLE or inner["kind"] in ("canvas", "document"):
                words = None  # it holds something to click by itself
                break
            (words if inner["kind"] == "text" else pictures).append(inner["name"])
        name = item["name"] or " ".join(words or pictures or []) if words is not None else ""
        size = lambda rect: (rect[2] - rect[0]) * (rect[3] - rect[1])  # noqa: E731
        if name and len(name) <= PART_NAME and not (around and size(box) * 2 >= size(around[-1]["rect"])):
            item["name"] = name
            kept.append(item)
            around.append(item)
    return kept


def _filled(items):
    """The boxes a page made by itself, each with what it holds: the texts inside it, but not the grey words of an empty one. And its buttons that aren't called one: _parts."""
    items = _parts(items)
    if not any(item["kind"] == "document" for item in items):
        items = [item for item in items if item["kind"] != DRAWING]  # an app's own window, not a web page
    for box in [item for item in items if item.pop("made", False)]:
        left, top, right, bottom = box["rect"]
        held = " ".join(i["name"] for i in items if i["kind"] == "text" and left <= i["rect"][0] and i["rect"][2] <= right and top <= i["rect"][1] and i["rect"][3] <= bottom)
        box["value"] = "" if held.casefold() == box["name"].casefold() else held
    return items


def _is_web(hwnd):
    """A browser's window, or an app's that is a web page (Chrome, Edge, Electron apps): Windows' newer dialogs are never in there."""
    name = ctypes.create_unicode_buffer(64)
    ctypes.windll.user32.GetClassNameW(ctypes.c_void_p(hwnd), name, 64)
    return name.value.startswith(("Chrome_", "Mozilla"))


# ---- A dialog inside an app's own window ---------------------------------------------------------------------------
# Windows' newer apps draw their dialogs inside their window. A list in one that holds the same thing more than once (the empty places for
# one's own colours, in Paint) has no end: each names itself, or an earlier one, as the next. Asked for all at once, the app went round in
# there for minutes, frozen ("Not Responding"), and the task with it. Such a window is gone through one thing at a time, and a list is left
# as soon as one comes back.
CHILDREN = 2
IS_DIALOG = 30174  # Windows' own mark for a dialog: the same in every app and language
DRAWN_IN = ("DesktopChildSiteBridge", "DesktopWindowContentBridge", "Windows.UI.Core.CoreWindow")  # the windows such apps draw in; others have none
DIALOG_DEPTH, DIALOG_LOOK, DIALOG_IN = 2, 60, 8  # how deep a dialog is looked for in one, among how many things, and in how many of them
HOLDERS = {50032, 50033}  # window, pane: what a dialog can be in
ROW_KINDS = {50007, 50024, 50029}  # list item, tree item, data item
DEEPEST = 60


def _next(walker, step, element, request=None):
    """The first thing in element (step 4) or the one after it (step 6); None when there's none."""
    found = ctypes.c_void_p()
    if request:
        _method(walker, step + 6, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(walker, element, request, ctypes.byref(found))
    else:
        _method(walker, step, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(walker, element, ctypes.byref(found))
    return found if found else None


def _drawn_in(hwnd):
    """The windows inside this one that one of Windows' newer apps draws in. 0.02 ms; none in a browser, Word or an older app."""
    found, name = [], ctypes.create_unicode_buffer(100)
    user32 = ctypes.windll.user32

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(child, _):
        ctypes.windll.user32.GetClassNameW(ctypes.c_void_p(child), name, 100)
        if name.value.endswith(DRAWN_IN) and user32.IsWindowVisible(ctypes.c_void_p(child)):
            found.append(child)
        return True
    user32.EnumChildWindows(ctypes.c_void_p(hwnd), each, None)
    return found


def _dialog_inside(auto, hwnd):
    """Whether a dialog is open inside this window, drawn by the app itself: 2 to 8 ms in an app that draws its own, else none."""
    windows = [] if _is_web(hwnd) else _drawn_in(hwnd)
    if not windows:
        return False
    condition, request, level = ctypes.c_void_p(), ctypes.c_void_p(), []
    try:
        _method(auto, 18, ctypes.POINTER(ctypes.c_void_p))(auto, ctypes.byref(condition))  # ControlViewCondition
        _method(auto, 20, ctypes.POINTER(ctypes.c_void_p))(auto, ctypes.byref(request))  # CreateCacheRequest
        for prop in (CONTROL_TYPE, IS_DIALOG):
            _method(request, 3, ctypes.c_int)(request, prop)  # AddProperty
        for window in windows[:DIALOG_IN]:
            element = ctypes.c_void_p()
            _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, window, ctypes.byref(element))  # ElementFromHandle
            level.append(element)
        for _ in range(DIALOG_DEPTH):
            parents, level = level, []
            try:
                for parent in filter(None, parents):
                    found, count = ctypes.c_void_p(), ctypes.c_int()
                    _method(parent, 8, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
                        parent, CHILDREN, condition, request, ctypes.byref(found))  # FindAllBuildCache
                    try:
                        if found:
                            _method(found, 3, ctypes.POINTER(ctypes.c_int))(found, ctypes.byref(count))
                        for index in range(min(count.value, DIALOG_LOOK)):
                            child = ctypes.c_void_p()
                            _method(found, 4, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(found, index, ctypes.byref(child))
                            if _flag(child, IS_DIALOG):
                                _release(child)
                                return True
                            if len(level) < DIALOG_IN and _number(child, CONTROL_TYPE) in HOLDERS:
                                level.append(child)
                            else:
                                _release(child)
                    finally:
                        _release(found)
            finally:
                for element in parents:
                    _release(element)
        return False
    except OSError:  # a Windows that doesn't know the mark, or an app that doesn't answer
        return False
    finally:
        for element in level:
            _release(element)
        _release(request)
        _release(condition)


def _one_by_one(auto, root, request, most):
    """Everything in this window, each with what request asks for, without going round in a list that names an earlier row as the next.
    The one that asked must be done with a thing before it takes the next."""
    walker, given = ctypes.c_void_p(), 0
    _method(auto, 14, ctypes.POINTER(ctypes.c_void_p))(auto, ctypes.byref(walker))  # ControlViewWalker
    levels = [(_next(walker, 4, root, request), {})]  # the thing to go on with at each level, and the rows that were there
    kept = []
    try:
        while levels:
            element, rows = levels.pop()
            if not element:
                continue
            kept.append(element)
            if _number(element, CONTROL_TYPE) in ROW_KINDS:
                key = _bounds(element), _text(element, NAME)
                same = ctypes.c_int()
                if key in rows:
                    _method(auto, 3, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int))(auto, rows[key], element, ctypes.byref(same))  # CompareElements
                    if same.value:
                        continue  # the list goes round from here
                rows.setdefault(key, element)
            yield element
            given += 1
            if given >= most:
                return
            levels.append((_next(walker, 6, element, request), rows))
            if len(levels) < DEEPEST:
                levels.append((_next(walker, 4, element, request), {}))
    finally:
        for element in kept + [element for element, _ in levels if element]:
            _release(element)
        _release(walker)


def _read(hwnd):
    auto = _automation()
    root, request, condition, found = ctypes.c_void_p(), None, ctypes.c_void_p(), ctypes.c_void_p()
    items = []
    try:
        _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, hwnd, ctypes.byref(root))  # ElementFromHandle
        if not root:
            return []
        request = _cache_request(auto)
        if _dialog_inside(auto, hwnd):
            for element in _one_by_one(auto, root, request, MAX_ELEMENTS):
                item = _item(element)
                if item:
                    items.append(item)
            return _filled(items)
        _method(auto, 18, ctypes.POINTER(ctypes.c_void_p))(auto, ctypes.byref(condition))  # ControlViewCondition
        if FAST_SCAN:
            # Only on-screen things, read from the cache alone: Windows skips the rest of a long page instead of
            # building it (a Wikipedia article: about 490 ms down to about 250 ms, the same controls listed).
            _method(request, 11, ctypes.c_int)(request, 0)  # put_AutomationElementMode(None): cached values only
            condition = _on_screen_only(auto, condition)
        _method(root, 8, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
            root, DESCENDANTS, condition, request, ctypes.byref(found))  # FindAllBuildCache
        if not found:
            return []
        count = ctypes.c_int()
        _method(found, 3, ctypes.POINTER(ctypes.c_int))(found, ctypes.byref(count))
        for index in range(min(count.value, MAX_ELEMENTS)):
            element = ctypes.c_void_p()
            _method(found, 4, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(found, index, ctypes.byref(element))
            try:
                item = _item(element)
                if item:
                    items.append(item)
            finally:
                _release(element)
        return _filled(items)
    finally:
        for ptr in (found, condition, request, root):
            _release(ptr)


WOKEN = set()       # windows whose app was given the time to build its full list (Chromium/Electron apps build it lazily)
WAKE_TRIES, WAKE_GAP = 6, 0.4
AWAKE, ASKED_FIRST = set(), {}  # the processes one of whose pages listed what's on it: another page of theirs that lists nothing isn't asleep; when a window was asked first, also by the look ahead (foresight.Around)
SILENT, EMPTY = {}, {}  # window: the title of the page in it that lists nothing at all, though its app was given the time; the title of one that listed nothing, and since when
TITLE_BAR = 64  # pixels at the top of an app without a title bar of its own that may hold its close and minimize buttons


def _once(hwnd, wait):
    box = {}

    def go():
        try:
            box["items"] = _read(web_part(hwnd) or hwnd)
        except OSError:
            box["items"] = []
    helper = threading.Thread(target=go, daemon=True, name="urPal read window")
    helper.start()
    helper.join(wait)
    return box.get("items") or []


def _process(hwnd):
    try:
        return _place(hwnd)[0]
    except (OSError, AttributeError):
        return None


def _title(hwnd):
    try:
        text = ctypes.create_unicode_buffer(300)
        ctypes.WinDLL("user32").GetWindowTextW(ctypes.c_void_p(hwnd), text, 300)
        return text.value
    except (OSError, AttributeError):
        return ""


def _asleep(items):
    """Chromium and Electron apps (Chrome, Discord, WhatsApp, Slack, VS Code) list only their title bar until a
    screen-reader-style request has reached them, then build the rest within a second or two."""
    return any(item["kind"] == "document" for item in items) and len(items) < 15


def picture_at(x, y):
    """The place (left, top, right, bottom) of the picture at screen pixel (x, y), None when something else is there or Windows can't say. A picture without a name isn't always listed."""
    from ui_focus import POINT
    element = ctypes.c_void_p()
    try:
        _method(_automation(), 7, POINT, ctypes.POINTER(ctypes.c_void_p))(_automation(), POINT(int(x), int(y)), ctypes.byref(element))
        kind, rect = ctypes.c_int(), RECT()
        if not element:
            return None
        _method(element, 21, ctypes.POINTER(ctypes.c_int))(element, ctypes.byref(kind))  # get_CurrentControlType
        if KINDS.get(kind.value) != "image":
            return None
        _method(element, 43, ctypes.POINTER(RECT))(element, ctypes.byref(rect))  # get_CurrentBoundingRectangle
        return rect.left, rect.top, rect.right, rect.bottom
    except (OSError, ValueError):  # no answer in time, or Windows' own list isn't there at all
        return None
    finally:
        _release(element)


DRAWN_FEW = 12  # things to click that may lie around or over a drawing before the page counts as an ordinary one with a picture in it
MOST_ABOVE = 200  # windows looked at on the way up from one: a few microseconds each


def opened_over(hwnd):
    """[(left, top, right, bottom)] of what the window itself has opened over it: a menu, a list, a question in a bubble. Each is a small window of its own that belongs to it, yet Windows lists what's
    in it together with what's in the window."""
    try:
        user32, found = ctypes.WinDLL("user32"), []
        for ask in (user32.GetWindow, user32.GetAncestor):
            ask.argtypes, ask.restype = [ctypes.c_void_p, ctypes.c_uint], ctypes.c_void_p
        above = user32.GetWindow(hwnd, 3)  # GW_HWNDPREV: the next window up
        for _ in range(MOST_ABOVE):
            if not above:
                break
            if user32.IsWindowVisible(ctypes.c_void_p(above)) and user32.GetAncestor(above, 3) == hwnd:  # GA_ROOTOWNER
                found.append(_place(above)[1])
            above = user32.GetWindow(above, 3)
        return found
    except (OSError, AttributeError, ctypes.ArgumentError):
        return []


def _under(over, x, y):
    return any(l <= x < r and t <= y < b for l, t, r, b in over)


def drawn_part(items, hwnd=None):
    """(its place in screen pixels, how many things to click are listed on the page) for the part of a web page that's only a drawing: a game, a board, a plan it draws by itself. None for any
    other page. Real: a board of orders and a jumping game in Chrome listed nothing, and as Chrome's own buttons were listed they didn't count as windows that do."""
    size = lambda r: max(0, r[2] - r[0]) * max(0, r[3] - r[1])  # noqa: E731
    page = max((item["rect"] for item in items if item["kind"] == "document" and item.get("rect")), key=size, default=None)
    if not page or not size(page):
        return None
    inside = [i for i in items if i["kind"] != "document" and i.get("rect") and page[0] <= (i["rect"][0] + i["rect"][2]) / 2 < page[2] and page[1] <= (i["rect"][1] + i["rect"][3]) / 2 < page[3]]
    # Real: a list in another language that a page draws by itself was never read, as the browser had asked in a bubble over it whether to translate the page: the bubble's five buttons were all there was.
    over = opened_over(hwnd) if inside and hwnd else []
    if over:
        inside = [i for i in inside if not _under(over, (i["rect"][0] + i["rect"][2]) / 2, (i["rect"][1] + i["rect"][3]) / 2)]
    pressable = sum(i["kind"] in CLICKABLE and i["kind"] != "canvas" for i in inside)
    if pressable > DRAWN_FEW or any(i["kind"] == "canvas" for i in inside):
        return None
    pictures = [(i["rect"], 4 if i["kind"] == DRAWING else 2) for i in inside if i["kind"] in (DRAWING, "image")]  # one with a name is told by it, mostly: it counts when it's half of the page
    if not inside:
        spots = [(page[0] + (page[2] - page[0]) * x // 4, page[1] + (page[3] - page[1]) * y // 4) for x, y in ((2, 2), (1, 2), (3, 2), (2, 3), (1, 3), (3, 3), (2, 1), (1, 1), (3, 1))]
        there = picture_at(*next((spot for spot in spots if not _under(over, *spot)), spots[0]))
        pictures = [(there, 4)] if there else [(page, 1)] if hwnd in SILENT and SILENT[hwnd] == _title(hwnd) else []  # a picture opened by itself: Chrome says nothing of it, not even at the spot
    best = max(((max(r[0], page[0]), max(r[1], page[1]), min(r[2], page[2]), min(r[3], page[3])) for r, share in pictures if size(r) * share >= size(page)), key=size, default=None)
    return (best, pressable) if best and size(best) else None


def _page_things(items):
    """What's listed inside the page itself, below where an app keeps its own buttons (close, minimize): an app that's asleep lists none of it."""
    page = max((item["rect"] for item in items if item["kind"] == "document"), key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), default=None)
    if not page:
        return set()
    top = page[1] + max(TITLE_BAR, (page[3] - page[1]) // 10)
    return {(item["kind"], item["name"], tuple(item["rect"])) for item in items if item["kind"] != "document" and (item["name"] or item["kind"] == DRAWING)
            and page[0] <= item["rect"][0] and top <= item["rect"][1] < page[3]}


def controls(hwnd, wait=WAIT):
    """The window's buttons, fields, links, list items and text, top to bottom: [{"kind", "name", "value",
    "password", "enabled", "rect": (left, top, right, bottom) in screen pixels}]. [] if Windows can't say in time."""
    items = _once(hwnd, wait)
    if hwnd not in WOKEN:
        process, first = _process(hwnd), ASKED_FIRST.setdefault(hwnd, time.time())
        for turn in range(WAKE_TRIES):
            if not _asleep(items) or drawn_part(items):
                break
            before = _page_things(items)
            if turn > 1 and not before and (process in AWAKE or time.time() - first > WAKE_TRIES * WAKE_GAP):
                break  # Real: two pictures open in a browser that was in use took 2.4 s each to say that nothing is listed there
            time.sleep(WAKE_GAP)
            items = _once(hwnd, wait)
            if before and before == _page_things(items):
                break  # a small page, there and done (which profile to open): it was waited for as if asleep, 2.4 s
        if _asleep(items) and not _page_things(items):
            SILENT[hwnd] = _title(hwnd)
        elif process and _page_things(items):
            AWAKE.add(process)
        # Its app was asked now, whatever came of it. A page with only a few things on it (a sign-in, a video, a picture)
        # looks just like one that's asleep: it was waited for again, 2.4 s, on every look.
        WOKEN.add(hwnd)
    elif _asleep(items) and not _page_things(items):
        title, (was, since) = _title(hwnd), EMPTY.get(hwnd) or (None, 0)
        if was != title:
            EMPTY[hwnd] = title, time.time()
        elif time.time() - since > WAKE_GAP:
            SILENT[hwnd] = title  # it still lists nothing: a page that was only loading would by now
    items.sort(key=lambda item: (item["rect"][1] // 8, item["rect"][0]))
    return items


# ---- Pressing a button through Windows -----------------------------------------------------------------------
# A button, link or menu item can be pressed through UI Automation's Invoke, the way screen readers do: the mouse
# doesn't move and the window doesn't need the focus. Anything else (a text box, a chat in a list, a canvas) is left
# to a real click, which the caller does when this returns None.

INVOKABLE = {50000, 50005, 50011, 50031}   # button, link, menu item, split button
INVOKE_PATTERN = 10000
IID_INVOKE = "{fb377fbe-8ea6-46d5-9c73-6499642d3059}"
# Web pages often don't offer Invoke on a link or button, but do offer the accessibility "default action", which is
# the same as a click there. Tabs, checkboxes and radio buttons only have that. Never list items: in File Explorer
# their default action opens the file, where a click only selects it.
LEGACY_PATTERN = 10018
IID_LEGACY = "{828055ad-355b-4435-86d5-3b51c14a9b1b}"
DEFAULT_ACTION = {50000, 50005, 50011, 50031, 50002, 50013, 50019}  # those four, checkbox, radio, tab item
# A button that stays on or off (WhatsApp's Calls and Chats, a web page's aria-pressed button) offers Toggle in place of
# Invoke. Its default action says it worked and does nothing.
TOGGLE_PATTERN = 10015
IID_TOGGLE = "{94CF8058-9B8D-4AB9-8BFD-4CD0A33C8C70}"
# Files and folders (File Explorer's list, its left pane, a grid's rows): a click selects one (SelectionItem, which in
# the left pane also goes there) and a double-click opens one (its default action is Open). Both without the mouse.
SELECTABLE = {50007, 50024, 50029}  # list item, tree item, data item
OPENABLE = {50007, 50029}           # list item, data item
FOCUSABLE = {50004}                  # text box (edit): a click there only puts the cursor in it
SELECTION_PATTERN = 10010
IID_SELECTION = "{A8EFA66A-0FDA-421A-9194-38021F3578EA}"


class Last(threading.local):
    """How this task's last press went. Each agent has its own: with one for all, an agent could read the other's."""
    miss = ""   # why it couldn't be done without the mouse, for the log
    press = ""  # what it was: "press" (a button, link), "select" (a list's row) or "focus" (a text box)
    turns = 0   # how often this thread pressed something, or tried to
    tool = False  # what's pressed now is one of a list of tools beside a drawing area


LAST = Last()
# With agents side by side, the lock for the keyboard. Any press in a browser brings its window to the front, so it waits
# while the other agent types: without it, text landed in the wrong agent's box 6 of 12 times, and wasn't typed the other 6.
KEYBOARD = None


def _turn():
    LAST.turns += 1
    return KEYBOARD or contextlib.nullcontext()


PRESS_WAIT = 2.0
OPENED = 0.25  # seconds a new window of the same app is in front, after which it's what the press opened
# How far up from the spot to look for what a click there would press. A real click goes to the nearest link or
# button around the spot, however deep: YouTube's thumbnail sits 5-7 boxes inside its link, so 4 used the mouse.
PRESS_DEPTH = 10


def _name(element):
    text = ctypes.c_void_p()
    _method(element, 23, ctypes.POINTER(ctypes.c_void_p))(element, ctypes.byref(text))  # get_CurrentName
    try:
        return ctypes.wstring_at(text).strip() if text else ""
    finally:
        if text:
            oleaut32.SysFreeString(text)


def _enabled(element):
    flag = ctypes.c_int()
    _method(element, 28, ctypes.POINTER(ctypes.c_int))(element, ctypes.byref(flag))  # get_CurrentIsEnabled
    return bool(flag.value)


def _pattern(element, pattern_id, iid):
    pattern = ctypes.c_void_p()
    _method(element, 14, ctypes.c_int, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))(
        element, pattern_id, ctypes.byref(GUID(iid)), ctypes.byref(pattern))  # GetCurrentPatternAs
    return pattern


def _run(element, pattern_id, iid, method):
    """Runs one method of one of the element's patterns; False if it doesn't have that pattern."""
    pattern = _pattern(element, pattern_id, iid)
    if not pattern:
        return False
    try:
        _method(pattern, method)(pattern)
        return True
    finally:
        _release(pattern)


ALREADY = "selected already: only a real click acts on it"
SPARED = "only a button of the window itself has that name"
# Real: "Rectangle" was selected in the list of shapes of the Paint that Windows 10 has, it lit up, and the three frames came out as three lines of the brush. A newer app
# (XAML) takes the selecting for the click, with every colour and shape of its own Paint.
PICKED_UP = "a tool in an older app's list, which only a real click picks up"
FILE_LISTS = ("DirectUI", "Win32")  # how File Explorer, Open and Save windows and the desktop draw their lists


def _selected(element):
    """True when Windows says this row is selected now. Under 1 ms."""
    value = VARIANT()
    try:
        _method(element, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(element, 30079, ctypes.byref(value))
    except OSError:
        return False
    return value.vt == 11 and bool(value.val & 0xFFFF)


def _select_old_way(element):
    """Selects (and focuses) an item through the older accessibility interface, for lists that don't offer the
    newer Select. False if it doesn't have that either."""
    pattern = _pattern(element, LEGACY_PATTERN, IID_LEGACY)
    if not pattern:
        return False
    try:
        _method(pattern, 3, ctypes.c_long)(pattern, 3)  # Select(SELFLAG_TAKEFOCUS | SELFLAG_TAKESELECTION)
        return True
    finally:
        _release(pattern)


def select_also(x, y):
    """Adds the file, folder or row at screen pixel (x, y) to what's already selected, as a ctrl+click does, without
    the mouse or the ctrl key. Its name, or None when the list doesn't allow it."""
    from ui_focus import POINT, _kind, _parent
    auto, element = _automation(), ctypes.c_void_p()
    try:
        _method(auto, 7, POINT, ctypes.POINTER(ctypes.c_void_p))(auto, POINT(int(x), int(y)), ctypes.byref(element))
        for _ in range(PRESS_DEPTH):
            if not element:
                return None
            if _kind(element) in SELECTABLE:
                return (_name(element) or "the item") if _run(element, SELECTION_PATTERN, IID_SELECTION, 4) else None  # AddToSelection
            parent = _parent(element)
            _release(element)
            element = parent
        return None
    except OSError:
        return None
    finally:
        _release(element)


# An on/off button of a newer Windows app has no plain press (Invoke), only "toggle", which flips how it's reported and
# nothing else: Paint's Fill said it was pressed and the Oval tool stayed. Those get a real click. So does one of a row of which one is on (a radio button): Paint's
# Select said it was the one, and the next drag still drew with the brush.
ON_OFF = "an on/off button, which only a real click works"


def _framework(element):
    """What drew the element: "XAML" for newer Windows apps, "Chrome", "Win32"..."""
    text = ctypes.c_void_p()
    _method(element, 40, ctypes.POINTER(ctypes.c_void_p))(element, ctypes.byref(text))  # get_CurrentFrameworkId
    try:
        return ctypes.wstring_at(text) if text else ""
    finally:
        if text:
            oleaut32.SysFreeString(text)


def pressable_at(x, y):
    """(name, kind) of what a press at screen pixel (x, y) would press: the button, link or menu item there, or the one around it; ("", "") when
    there's none, or Windows can't say. Nothing is pressed."""
    from ui_focus import POINT, _kind, _parent
    auto, element = _automation(), ctypes.c_void_p()
    try:
        _method(auto, 7, POINT, ctypes.POINTER(ctypes.c_void_p))(auto, POINT(int(x), int(y)), ctypes.byref(element))
        for _ in range(PRESS_DEPTH):
            if not element:
                break
            kind = _kind(element)
            if kind in DEFAULT_ACTION or kind in SELECTABLE:
                return _name(element) or "", KINDS.get(kind, "")
            parent = _parent(element)
            _release(element)
            element = parent
    except OSError:
        pass
    finally:
        _release(element)
    return "", ""


def _press(x, y, double=False):
    LAST.press = "press"
    from ui_focus import POINT, _kind, _parent
    auto = _automation()
    element = ctypes.c_void_p()
    _method(auto, 7, POINT, ctypes.POINTER(ctypes.c_void_p))(auto, POINT(int(x), int(y)), ctypes.byref(element))
    seen = []
    box = None  # a text box at the spot, focused if nothing around it is pressed instead
    try:
        for _ in range(PRESS_DEPTH):  # the text or picture inside a link or button, then the link or button itself
            if not element:
                break
            kind = _kind(element)
            seen.append(str(kind))
            if not double and kind in FOCUSABLE and box is None and _enabled(element):
                # A text box: if nothing around it takes the click (a file's row, a link), the click only puts the
                # cursor in it, which Windows does without the mouse. Kept until the walk ends.
                box, element = element, _parent(element)
                continue
            if double and kind in OPENABLE:
                if _run(element, LEGACY_PATTERN, IID_LEGACY, 4):  # DoDefaultAction: Open
                    return _name(element) or "the item"
                LAST.miss = f"{kind} can't be opened without the mouse"
                return None
            if double and kind in DEFAULT_ACTION:
                LAST.miss = f"double-click on {kind}"
                return None
            if not double and kind in SELECTABLE:
                LAST.press = "select"
                if LAST.tool and _framework(element) != "XAML":
                    LAST.miss = PICKED_UP
                    return None
                # Selecting what's selected already does nothing, and Windows still says it worked: "Documents" in File
                # Explorer's left pane stays selected in a folder inside it, so going back there was a dead click. A real
                # click works. Not in lists of files, where a second click on a name renames it.
                if _selected(element) and (kind == 50024 or _framework(element) not in FILE_LISTS):
                    LAST.miss = ALREADY
                    return None
                if _run(element, SELECTION_PATTERN, IID_SELECTION, 3):  # Select
                    return _name(element) or "the item"
                if _select_old_way(element):  # File Explorer's Home page has only this
                    return _name(element) or "the item"
                LAST.miss = f"{kind} can't be selected without the mouse"
                return None
            if kind in DEFAULT_ACTION:
                if not _enabled(element):
                    LAST.miss = f"disabled {kind}"
                    return None
                name = _name(element) or "the button"
                if kind == 50013 and _framework(element) == "XAML":
                    LAST.miss = ON_OFF
                    return None
                if kind in INVOKABLE:
                    pattern = _pattern(element, INVOKE_PATTERN, IID_INVOKE)
                    if pattern:
                        try:
                            _method(pattern, 3)(pattern)  # Invoke
                            return name
                        finally:
                            _release(pattern)
                    if kind == 50000 and _framework(element) == "XAML":
                        LAST.miss = ON_OFF
                        return None
                    if kind == 50000 and _run(element, TOGGLE_PATTERN, IID_TOGGLE, 3):  # Toggle
                        return name
                pattern = _pattern(element, LEGACY_PATTERN, IID_LEGACY)
                if pattern:
                    try:
                        _method(pattern, 4)(pattern)  # DoDefaultAction
                        return name
                    finally:
                        _release(pattern)
                LAST.miss = f"{kind} '{name[:40]}' has no press"
                return None
            parent = _parent(element)
            _release(element)
            element = parent
        if box is not None:
            LAST.press = "focus"
            _method(box, 3)(box)  # SetFocus
            return _name(box) or "the box"
        LAST.miss = "nothing pressable at the spot (" + "<".join(seen) + ")"
        return None
    finally:
        _release(element)
        _release(box)


def focused_box():
    """The box that has the keyboard focus, as {"kind", "name"} like a visible_controls item (kind "combobox" or
    "textbox"), or None if Windows can't say. Used when a box couldn't be found by the name Gemini gave it. "searches": it says by itself that it's one for searching."""
    from ui_focus import _kind, _searches
    element = ctypes.c_void_p()
    try:
        ui_focus._focused(_automation(), element)
        if not element:
            return None
        return {"kind": "combobox" if _kind(element) == 50003 else "textbox", "name": _name(element) or "", "searches": _searches(element)}
    except OSError:
        return None
    finally:
        _release(element)


def names_at(x, y):
    """The names of the thing at screen pixel (x, y) and of the two things it sits in (text in a link in a list
    item...), to check it's still what a list said was there; [] if Windows can't say. Not further out: those are
    whole views ("Shell Folder View"), whose names prove nothing."""
    from ui_focus import POINT, _parent
    element = ctypes.c_void_p()
    names = []
    try:
        _method(_automation(), 7, POINT, ctypes.POINTER(ctypes.c_void_p))(
            _automation(), POINT(int(x), int(y)), ctypes.byref(element))
        for _ in range(3):
            if not element:
                break
            names.append(_name(element))
            parent = _parent(element)
            _release(element)
            element = parent
    except OSError:
        return []
    finally:
        _release(element)
    return [name for name in names if name]


STATES = (30086, 30079, 30070)  # ticked or pressed, selected, expanded


def state_at(x, y):
    """What the thing at screen pixel (x, y) and the two it sits in say about themselves: name, ticked, selected,
    opened; () if Windows can't say. Compared before and after a press to see that it worked."""
    from ui_focus import POINT, _parent
    element, found = ctypes.c_void_p(), []
    try:
        _method(_automation(), 7, POINT, ctypes.POINTER(ctypes.c_void_p))(
            _automation(), POINT(int(x), int(y)), ctypes.byref(element))
        for _ in range(3):
            if not element:
                break
            said = [_name(element)]
            for prop in STATES:
                value = VARIANT()
                _method(element, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(element, prop, ctypes.byref(value))
                said.append(value.val & 0xFFFF if value.vt in (3, 11) else None)
            found.append(tuple(said))
            parent = _parent(element)
            _release(element)
            element = parent
    except OSError:
        return ()
    finally:
        _release(element)
    return tuple(found)


CAN_UNFOLD, UNFOLDED = 30028, 30070  # whether it unfolds something, and how it stands: folded, unfolded, partly; 3 is a leaf with nothing in it


def unfolds(x, y):
    """The name of the button at screen pixel (x, y) when all it does is unfold something (a question in a list of them, a menu, a part of a page), as the app itself says; ""
    when it says nothing of the kind, or it's one that also does something (a split button). A few ms."""
    from ui_focus import POINT, _kind, _parent
    auto, element = _automation(), ctypes.c_void_p()
    try:
        _method(auto, 7, POINT, ctypes.POINTER(ctypes.c_void_p))(auto, POINT(int(x), int(y)), ctypes.byref(element))
        for _ in range(PRESS_DEPTH):
            if not element:
                break
            kind, said = _kind(element), []
            for prop in (CAN_UNFOLD, UNFOLDED):
                value = VARIANT()
                _method(element, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(element, prop, ctypes.byref(value))
                said.append(value.val & 0xFFFF if value.vt in (3, 11) else None)
            if said[0] and said[1] in (0, 1, 2):
                return _name(element) or "" if kind != 50031 else ""
            if kind in INVOKABLE:
                break
            parent = _parent(element)
            _release(element)
            element = parent
    except OSError:
        pass
    finally:
        _release(element)
    return ""


def things_at(x, y):
    """[(kind, name)] of the thing at screen pixel (x, y) and the two things it sits in; [] if Windows can't say.
    About 8 ms: used to check a click isn't on another tab or an ad."""
    from ui_focus import POINT, _kind, _parent
    element = ctypes.c_void_p()
    found = []
    try:
        _method(_automation(), 7, POINT, ctypes.POINTER(ctypes.c_void_p))(
            _automation(), POINT(int(x), int(y)), ctypes.byref(element))
        for _ in range(3):
            if not element:
                break
            found.append((KINDS.get(_kind(element), ""), _name(element)))
            parent = _parent(element)
            _release(element)
            element = parent
    except OSError:
        return []
    finally:
        _release(element)
    return found


SCROLL_PATTERN = 10004
IID_SCROLL = "{88f4d42a-e881-459d-a77c-73bbbb7e02dc}"


SCROLL_LOOKS = 12  # times, 20 ms apart, for the page's new position after a scroll


def at_the_end(percent, up):
    """Whether a page at this place (0 to 100, less than 0: it doesn't scroll) can't go further that way."""
    return percent >= 0 and (percent <= 0.1 if up else percent >= 99.9)


def _scroll(x, y, up):
    """Scrolls the list or page at screen pixel (x, y) one screenful through Windows: no mouse, so the user's
    pointer never jumps. True if it moved, "end" if its real position says it's at the very top or bottom already, False if
    nothing there scrolls or it didn't say. Chrome gives the new position a moment later: read at once it looked like the end,
    23% down a page."""
    from ui_focus import POINT, _parent
    element = ctypes.c_void_p()
    _method(_automation(), 7, POINT, ctypes.POINTER(ctypes.c_void_p))(_automation(), POINT(int(x), int(y)),
                                                                        ctypes.byref(element))
    try:
        for _ in range(12):  # from the thing under the point out to the list or page that scrolls
            if not element:
                return False
            pattern = _pattern(element, SCROLL_PATTERN, IID_SCROLL)
            if pattern:
                try:
                    able, before, after = ctypes.c_int(), ctypes.c_double(), ctypes.c_double()
                    _method(pattern, 10, ctypes.POINTER(ctypes.c_int))(pattern, ctypes.byref(able))  # VerticallyScrollable
                    if able.value:
                        _method(pattern, 6, ctypes.POINTER(ctypes.c_double))(pattern, ctypes.byref(before))
                        if at_the_end(before.value, up):
                            return "end"
                        _method(pattern, 3, ctypes.c_int, ctypes.c_int)(pattern, 2, 0 if up else 3)  # a page up or down
                        for _ in range(SCROLL_LOOKS):
                            _method(pattern, 6, ctypes.POINTER(ctypes.c_double))(pattern, ctypes.byref(after))
                            if abs(after.value - before.value) > 0.01:
                                return True
                            time.sleep(0.02)
                        return False
                finally:
                    _release(pattern)
            parent = _parent(element)
            _release(element)
            element = parent
        return False
    finally:
        _release(element)


def scroll_at(x, y, up):
    """_scroll, given at most PRESS_WAIT seconds (an app that hangs is scrolled with the mouse instead). None if it
    couldn't be done without the mouse."""
    box = {}

    def go():
        try:
            box["moved"] = _scroll(x, y, up)
        except OSError:
            box["moved"] = None
    helper = threading.Thread(target=go, daemon=True, name="urPal scroll")
    helper.start()
    helper.join(PRESS_WAIT)
    return None if helper.is_alive() else box.get("moved")


LIST_PATTERN = 10001  # Selection: the list that holds the rows, and which of them are selected
IID_LIST_PATTERN = "{5ED5202E-B2AC-47A6-B638-4B0BF140D78E}"


def selected_now(x=None, y=None):
    """The names of the files, folders or rows selected in the list that has the keyboard focus, or else the list at
    screen pixel (x, y) (the file clicked last), as Windows reports them (a few ms); None when there's no such list or
    Windows can't say. A rename, a delete or a cut acts on
    all of them, not just the one meant."""
    from ui_focus import _kind, _parent
    element, pattern, found = ctypes.c_void_p(), None, ctypes.c_void_p()
    try:
        ui_focus._focused(_automation(), element)
        if (not element or _kind(element) not in SELECTABLE) and x is not None:
            _release(element)
            element = ctypes.c_void_p()
            auto = _automation()
            _method(auto, 7, ui_focus.POINT, ctypes.POINTER(ctypes.c_void_p))(auto, ui_focus.POINT(int(x), int(y)),
                                                                               ctypes.byref(element))  # ElementFromPoint
            for _ in range(3):  # the name's text inside the row: up to the row
                if not element or _kind(element) in SELECTABLE:
                    break
                parent = _parent(element)
                _release(element)
                element = parent
        if not element or _kind(element) not in SELECTABLE:
            return None
        for _ in range(4):
            parent = _parent(element)
            _release(element)
            element = parent
            if not element:
                return None
            pattern = _pattern(element, LIST_PATTERN, IID_LIST_PATTERN)
            if pattern:
                break
        if not pattern:
            return None
        _method(pattern, 3, ctypes.POINTER(ctypes.c_void_p))(pattern, ctypes.byref(found))  # GetCurrentSelection
        if not found:
            return []
        count = ctypes.c_int()
        _method(found, 3, ctypes.POINTER(ctypes.c_int))(found, ctypes.byref(count))  # get_Length
        names = []
        for i in range(min(count.value, 50)):
            row = ctypes.c_void_p()
            _method(found, 4, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(found, i, ctypes.byref(row))
            try:
                names.append(_name(row) if row else "")
            finally:
                _release(row)
        return names + [""] * max(0, count.value - 50)
    except OSError:
        return None
    finally:
        _release(found)
        _release(pattern)
        _release(element)


def focus_info():
    """The thing with the keyboard focus: {"kind": its control type, "name", "rect": screen pixels, "text": True if
    typing goes into it, "language": Windows' number for its language, 0 when it doesn't say}; None if Windows can't say."""
    from ui_focus import _kind, _takes_text
    element = ctypes.c_void_p()
    try:
        ui_focus._focused(_automation(), element)
        if not element:
            return None
        box = RECT()
        _method(element, 43, ctypes.POINTER(RECT))(element, ctypes.byref(box))  # get_CurrentBoundingRectangle
        return {"kind": _kind(element), "name": _name(element), "rect": (box.left, box.top, box.right, box.bottom),
                "text": bool(_takes_text(element)), "language": _language(element)}
    except OSError:
        return None
    finally:
        _release(element)


def _language(element):
    """Windows' number for the language a thing is in, 0 when it doesn't say."""
    try:
        number = ui_focus._says(element, ui_focus.CULTURE) or 0
    except OSError:
        return 0
    return 0 if number & 0x3FF == NO_LANGUAGE else number


NO_LANGUAGE = 0x7F  # some apps say this one, which is none at all. Taken for a foreign one, somebody was asked what each button does there, up to 2 s each


def language_at(x, y):
    """The same for what is at screen pixel (x, y). A few ms."""
    from ui_focus import POINT
    element = ctypes.c_void_p()
    try:
        _method(_automation(), 7, POINT, ctypes.POINTER(ctypes.c_void_p))(_automation(), POINT(int(x), int(y)), ctypes.byref(element))
        return _language(element) if element else 0
    except OSError:
        return 0
    finally:
        _release(element)


def _own_text(element):
    """The text in a box a page made by itself, which has no value of its own; None when it doesn't say."""
    pattern, whole, text = _pattern(element, TEXT_PATTERN, IID_TEXT), ctypes.c_void_p(), ctypes.c_void_p()
    if not pattern:
        return None
    try:
        _method(pattern, 7, ctypes.POINTER(ctypes.c_void_p))(pattern, ctypes.byref(whole))  # get_DocumentRange
        if not whole:
            return None
        _method(whole, 12, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(whole, OWN_TEXT, ctypes.byref(text))  # GetText
        return (ctypes.wstring_at(text) if text else "").replace("\r", "\n").strip("\n\ufffc")
    finally:
        if text:
            oleaut32.SysFreeString(text)
        _release(whole)
        _release(pattern)


OWN_TEXT = 100000  # characters read of such a box


def focused_value():
    """What the box with the keyboard focus holds now, about 3 ms; None when Windows can't say. Only for boxes one types
    in: a web page's own "value" is its address."""
    from ui_focus import _kind
    element, value = ctypes.c_void_p(), VARIANT()
    try:
        ui_focus._focused(_automation(), element)
        if element and _kind(element) in ui_focus.GROUPS and ui_focus._takes_text(element):
            return _own_text(element)
        if not element or _kind(element) not in (50003, 50004):  # combo box, edit box
            return None
        _method(element, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(element, VALUE, ctypes.byref(value))
        if value.vt != 8:  # not a text
            return None
        return ctypes.wstring_at(ctypes.c_void_p(value.val)) if value.val else ""
    except OSError:
        return None
    finally:
        if value.vt == 8 and value.val:
            oleaut32.SysFreeString(ctypes.c_void_p(value.val))
        _release(element)


def focus_box_at(x, y):
    """True if the keyboard focus is in a text box that covers screen pixel (x, y): typing there needs no click
    first, and a click would undo what's highlighted in it (the name File Explorer selects for a rename)."""
    from ui_focus import _takes_text
    element = ctypes.c_void_p()
    try:
        ui_focus._focused(_automation(), element)
        if not element or not _takes_text(element):
            return False
        box = RECT()
        _method(element, 43, ctypes.POINTER(RECT))(element, ctypes.byref(box))  # get_CurrentBoundingRectangle
        return box.left <= x < box.right and box.top <= y < box.bottom
    except OSError:
        return False
    finally:
        _release(element)


_bstr = ctypes.windll.oleaut32.SysAllocString
_bstr.argtypes, _bstr.restype = [ctypes.c_wchar_p], ctypes.c_void_p


def _all_of(root, condition, found, most):
    """The first things in the window that fit the condition, each for the caller to release."""
    _method(root, 6, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
        root, DESCENDANTS, condition, ctypes.byref(found))  # FindAll
    count = ctypes.c_int()
    if found:
        _method(found, 3, ctypes.POINTER(ctypes.c_int))(found, ctypes.byref(count))
    for index in range(min(count.value, most)):
        element = ctypes.c_void_p()
        _method(found, 4, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(found, index, ctypes.byref(element))
        yield element


def _picked(auto, root, prop, wanted, most=20):
    """_all_of for a window with a dialog inside: the first things whose name, or kind, is the one wanted."""
    request, found = _cache_request(auto), []
    things = _one_by_one(auto, root, request, MAX_ELEMENTS)
    try:
        for element in things:
            if (_text if prop == NAME else _number)(element, prop) == wanted:
                _method(element, 1)(element)  # AddRef: the caller releases it
                found.append(element)
                if len(found) >= most:
                    break
        return found
    finally:
        things.close()
        _release(request)


def _the_one_meant(there):
    """Of things with one name, (how far away, kind, rect, ...) each: the nearest; when that's a row, what can be pressed in it."""
    nearest = min(there, key=lambda one: one[0])
    if nearest[1] in DEFAULT_ACTION:
        return nearest
    row = nearest[2]
    inside = [one for one in there if one[1] in DEFAULT_ACTION and row.left <= (one[2].left + one[2].right) / 2 <= row.right and row.top <= (one[2].top + one[2].bottom) / 2 <= row.bottom]
    return min(inside, key=lambda one: one[0], default=nearest)


# ---- A window's own buttons ----------------------------------------------------------------------------------------
# Close, minimize and maximize are in the same list as what's in the window, and named like it. Real: a "Close" on a page had moved, the nearest thing with that name was
# Chrome's own X, and the whole window went, with all its tabs.
HIT_TEST, ITS_BUTTONS = 0x0084, {8: "minimize", 9: "maximize", 20: "close"}  # WM_NCHITTEST, and what a window answers: the same in every language
HIT_WAIT = 100  # ms a window gets to answer; one that isn't busy needs less than 0.1
DOCUMENT, PAGE_DEPTH = 50030, 60  # how far up from a thing on a page the page itself is looked for
IN_CORNER, FRAME_BUTTON = 14, (80, 64)  # px at 96 dpi: how near the corner, and how big at most, a button is that an app draws there for its own window


def own_button(hwnd, x, y):
    """Which of the window's own buttons screen pixel (x, y) is on: "close", "minimize" or "maximize"; "" for anything else. Windows asks a window the same for every
    click, so it's right in any language, also where the app draws its title bar itself."""
    user32, answer = ctypes.WinDLL("user32"), ctypes.c_size_t()  # its own copy: argument types set elsewhere don't apply
    try:
        asked = user32.SendMessageTimeoutW(ctypes.c_void_p(hwnd), HIT_TEST, ctypes.c_size_t(0), ctypes.c_ssize_t((int(y) & 0xFFFF) << 16 | int(x) & 0xFFFF),
                                           2, HIT_WAIT, ctypes.byref(answer))  # 2: not one that hangs
    except (OSError, ctypes.ArgumentError, TypeError, ValueError):
        return ""
    return ITS_BUTTONS.get(answer.value, "") if asked else ""


def in_corner(hwnd, rect):
    """Whether this button (left, top, right, bottom) sits in the top right corner of a window that can be made bigger: an app that is a web page all over draws its Close there, and
    tells Windows nothing about it. Not in a window that fills the screen without a frame: what's in the corner then belongs to the page or the game."""
    try:
        user32 = ctypes.WinDLL("user32")
        if not user32.GetWindowLongW(ctypes.c_void_p(hwnd), -16) & 0x00040000:  # GWL_STYLE, WS_THICKFRAME
            return False
        _, (_, top, right, _) = _place(hwnd)
        size = (user32.GetDpiForWindow(ctypes.c_void_p(hwnd)) or 96) / 96
    except (OSError, AttributeError, ctypes.ArgumentError):
        return False
    return rect[2] >= right - IN_CORNER * size and rect[1] <= top + IN_CORNER * size and 0 < rect[2] - rect[0] <= FRAME_BUTTON[0] * size and 0 < rect[3] - rect[1] <= FRAME_BUTTON[1] * size


def _page_around(element):
    """(whether the thing is on a page, the page's rect): the outermost document around it. A frame in a page is one too."""
    from ui_focus import _kind, _parent
    rect, on_page, mine = RECT(), False, None
    try:
        for _ in range(PAGE_DEPTH):
            if not element:
                break
            if _kind(element) == DOCUMENT:
                on_page = True
                _method(element, 43, ctypes.POINTER(RECT))(element, ctypes.byref(rect))
            above = _parent(element)
            _release(mine)
            element = mine = above
    finally:
        _release(mine)
    return on_page, (rect.left, rect.top, rect.right, rect.bottom)


def _page_at(auto, hwnd, x, y):
    """The rect of the web page that screen pixel (x, y) is on; None beside it, and in a window that isn't a browser's or a web page itself. Its window says so at once; asked
    thing by thing (Firefox) it's a few ms."""
    from ui_focus import POINT
    if not _is_web(hwnd):
        return None
    found, name, user32 = [], ctypes.create_unicode_buffer(64), ctypes.windll.user32

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(child, _):
        user32.GetClassNameW(ctypes.c_void_p(child), name, 64)
        if name.value == "Chrome_RenderWidgetHostHWND" and user32.IsWindowVisible(ctypes.c_void_p(child)):
            found.append(_place(child)[1])
        return True
    user32.EnumChildWindows(ctypes.c_void_p(hwnd), each, None)
    if found:
        return min((r for r in found if r[0] <= x < r[2] and r[1] <= y < r[3]), key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), default=None)
    spot = ctypes.c_void_p()
    try:
        _method(auto, 7, POINT, ctypes.POINTER(ctypes.c_void_p))(auto, POINT(int(x), int(y)), ctypes.byref(spot))  # ElementFromPoint
        on_page, rect = _page_around(spot)
    finally:
        _release(spot)
    return rect if on_page else None


def _meant_there(auto, hwnd, there, x, y):
    """Of the things in the window with the name that was wanted at screen pixel (x, y): those it can have been. Never the window's own Close, minimize or maximize when the spot
    isn't on it; and for a spot on a web page only what's on the page or lies over it: not a tab's Close, nor the browser's Back or Downloads. Well under 1 ms."""
    page = _page_at(auto, hwnd, x, y)

    def fits(one):
        left, top, right, bottom = one[2].left, one[2].top, one[2].right, one[2].bottom
        middle = (left + right) // 2, (top + bottom) // 2
        if left <= x < right and top <= y < bottom:
            return True
        if own_button(hwnd, *middle) or in_corner(hwnd, (left, top, right, bottom)):
            return False
        return not page or page[0] <= middle[0] < page[2] and page[1] <= middle[1] < page[3] or _page_around(one[3])[0]  # further down the page: outside of its window too
    return [one for one in there if fits(one)]


def _keys_into_page(hwnd, boxes):
    from ui_focus import _takes_text
    auto = _automation()
    has, root, condition, found = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    kind = VARIANT()
    kind.vt, kind.val = 3, DOCUMENT  # VT_I4
    try:
        try:
            _method(auto, 8, ctypes.POINTER(ctypes.c_void_p))(auto, ctypes.byref(has))  # GetFocusedElement
        except OSError:
            has = ctypes.c_void_p()  # nothing has it
        if has and (_page_around(has)[0] or not boxes and _takes_text(has)):
            return False
        _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, hwnd, ctypes.byref(root))  # ElementFromHandle
        if not root:
            return False
        _method(auto, 23, ctypes.c_int, VARIANT, ctypes.POINTER(ctypes.c_void_p))(auto, CONTROL_TYPE, kind, ctypes.byref(condition))  # CreatePropertyCondition
        _method(root, 5, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(root, DESCENDANTS, condition, ctypes.byref(found))  # FindFirst
        if not found:
            return False
        _method(found, 3)(found)  # SetFocus
        return True
    finally:
        for ptr in (has, found, condition, root):
            _release(ptr)


def keys_into_page(hwnd, boxes=False):
    """The keyboard for the page of a browser's or a web app's window, when nothing in the page has it: a window that came up behind another one and was brought forward since shows its page, and no key gets there
    until somebody clicks in it. True when it was put there now. boxes: also when it's in a box of the browser's own frame (the address, the search in the page). Real: ten key presses in a game, 60 s, before a
    click by chance let the first one in. A few ms; given at most TEXT_WAIT seconds."""
    box = {}

    def go():
        try:
            box["done"] = _keys_into_page(hwnd, boxes)
        except (OSError, ValueError, ctypes.ArgumentError):
            pass
    helper = threading.Thread(target=go, daemon=True, name="urPal keys into the page")
    helper.start()
    helper.join(TEXT_WAIT)
    return bool(box.get("done"))


def _press_named(hwnd, name, x, y, rows=False):
    """Presses the control named exactly `name` in hwnd, the one nearest screen pixel (x, y), found by its name in
    the window rather than at a spot: a player's buttons that hide while the mouse is away, a menu that moved. Of a row and the link in it, the link: they have one name and one
    place on a web page, but Chrome presses a row with a click at its middle, and what lies over it gets that. Real: with an extension's box over roblox.com, "Charts" was
    pressed four times, Windows said each time that it worked, and nothing opened."""
    from ui_focus import NAME, _kind
    auto = _automation()
    root, condition, found = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    value = VARIANT()
    value.vt, value.val = 8, _bstr(name) or 0  # VT_BSTR
    try:
        _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, hwnd, ctypes.byref(root))  # ElementFromHandle
        if not root:
            return None
        _method(auto, 23, ctypes.c_int, VARIANT, ctypes.POINTER(ctypes.c_void_p))(
            auto, NAME, value, ctypes.byref(condition))  # CreatePropertyCondition
        there = []  # (how far away, kind, rect, element)
        for element in _picked(auto, root, NAME, name) if _dialog_inside(auto, hwnd) else _all_of(root, condition, found, 20):
            kind = _kind(element)
            # rows: a web page's list rows too (a search box's suggestions), whose default action is a click. Not in
            # File Explorer, where a row's default action opens it.
            if (kind not in DEFAULT_ACTION and not (rows and kind in SELECTABLE)) or not _enabled(element):
                _release(element)
                continue
            rect = RECT()
            _method(element, 43, ctypes.POINTER(RECT))(element, ctypes.byref(rect))  # get_CurrentBoundingRectangle
            there.append((abs((rect.left + rect.right) / 2 - x) + abs((rect.top + rect.bottom) / 2 - y), kind, rect, element))
        meant = _meant_there(auto, hwnd, there, x, y)
        if there and not meant:
            LAST.miss = SPARED
        best = _the_one_meant(meant) if meant else None
        for other in there:
            if other is not best:
                _release(other[3])
        if not best:
            return None
        _, kind, _, element = best
        try:
            if kind in INVOKABLE and _run(element, INVOKE_PATTERN, IID_INVOKE, 3):  # Invoke
                return name
            if kind == 50000 and _framework(element) != "XAML" and _run(element, TOGGLE_PATTERN, IID_TOGGLE, 3):  # Toggle
                return name
            if _run(element, LEGACY_PATTERN, IID_LEGACY, 4):  # DoDefaultAction
                return name
            return None
        finally:
            _release(element)
    finally:
        if value.val:
            oleaut32.SysFreeString(ctypes.c_void_p(value.val))
        for ptr in (found, condition, root):
            _release(ptr)


TEXT_PATTERN = 10014
IID_TEXT = "{32EBA289-3583-42C9-9C59-3B6D9A1E9B6A}"
TEXT_WAIT = 1.5  # seconds an app gets to hand over its text
SHOWN_PARTS = 200  # stretches of a document in view that are read at most


def _shown_text(pattern, limit):
    """The text of a document that's in view now, from its text pattern: a part for each stretch (a line, a page) that shows."""
    ranges, parts, count = ctypes.c_void_p(), [], ctypes.c_int()
    try:
        _method(pattern, 6, ctypes.POINTER(ctypes.c_void_p))(pattern, ctypes.byref(ranges))  # GetVisibleRanges
        if ranges:
            _method(ranges, 3, ctypes.POINTER(ctypes.c_int))(ranges, ctypes.byref(count))  # get_Length
        for n in range(min(count.value, SHOWN_PARTS)):
            one, text = ctypes.c_void_p(), ctypes.c_void_p()
            try:
                _method(ranges, 4, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(ranges, n, ctypes.byref(one))  # GetElement
                if one:
                    _method(one, 12, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(one, limit, ctypes.byref(text))  # GetText
                    parts.append(ctypes.wstring_at(text) if text else "")
            finally:
                if text:
                    oleaut32.SysFreeString(text)
                _release(one)
    finally:
        _release(ranges)
    return "\n".join(parts)[:limit]


def _document_text(hwnd, limit, shown=False):
    """The text of the window's document (a web page, a Word or Notepad file), the part below the screen included; shown: only what's in view."""
    auto = _automation()
    root, condition, found, text = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    pattern = whole = None
    kind = VARIANT()
    kind.vt, kind.val = 3, 50030  # VT_I4, document
    try:
        _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, hwnd, ctypes.byref(root))  # ElementFromHandle
        if not root:
            return ""
        _method(auto, 23, ctypes.c_int, VARIANT, ctypes.POINTER(ctypes.c_void_p))(
            auto, CONTROL_TYPE, kind, ctypes.byref(condition))  # CreatePropertyCondition
        if _dialog_inside(auto, hwnd):
            found = (_picked(auto, root, CONTROL_TYPE, 50030, 1) or [None])[0]
        else:
            _method(root, 5, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
                root, DESCENDANTS, condition, ctypes.byref(found))  # FindFirst
        pattern = _pattern(found, TEXT_PATTERN, IID_TEXT) if found else None
        if not pattern:
            return ""
        if shown:
            return _shown_text(pattern, limit)
        whole = ctypes.c_void_p()
        _method(pattern, 7, ctypes.POINTER(ctypes.c_void_p))(pattern, ctypes.byref(whole))  # get_DocumentRange
        if not whole:
            return ""
        _method(whole, 12, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(whole, limit, ctypes.byref(text))  # GetText
        return ctypes.wstring_at(text) if text else ""
    finally:
        if text:
            oleaut32.SysFreeString(text)
        for ptr in (whole, pattern, found, condition, root):
            _release(ptr)


def _document_url(hwnd):
    """The address of the page in a browser window: the value Windows has for its document."""
    auto = _automation()
    root, condition, found = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    kind = VARIANT()
    kind.vt, kind.val = 3, 50030  # VT_I4, document
    try:
        _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, hwnd, ctypes.byref(root))  # ElementFromHandle
        if not root:
            return ""
        _method(auto, 23, ctypes.c_int, VARIANT, ctypes.POINTER(ctypes.c_void_p))(
            auto, CONTROL_TYPE, kind, ctypes.byref(condition))  # CreatePropertyCondition
        _method(root, 5, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
            root, DESCENDANTS, condition, ctypes.byref(found))  # FindFirst
        if not found:
            return ""
        value = VARIANT()
        _method(found, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(found, VALUE, ctypes.byref(value))  # GetCurrentPropertyValue
        address = ctypes.wstring_at(ctypes.c_void_p(value.val)).strip() if value.vt == 8 and value.val else ""  # VT_BSTR
        if value.vt == 8 and value.val:
            oleaut32.SysFreeString(ctypes.c_void_p(value.val))
        return address
    finally:
        for ptr in (found, condition, root):
            _release(ptr)


def document_url(hwnd):
    """_document_url, given at most TEXT_WAIT seconds. "" when the window has no page or doesn't say."""
    box = {}

    def go():
        try:
            box["url"] = _document_url(web_part(hwnd) or hwnd)
        except (OSError, ctypes.ArgumentError):
            pass
    helper = threading.Thread(target=go, daemon=True, name="urPal read address")
    helper.start()
    helper.join(TEXT_WAIT)
    return str(box.get("url") or "")


TAB_THINGS = 400  # parts of a browser's own frame looked through for its tabs, at most


def _pick_tab(hwnd, wanted, last=False):
    """The browser's tab that wanted(name) is true for is shown, when there's exactly one (last: of several, the one furthest along). The page itself isn't gone through, only the frame round it."""
    from ui_focus import _kind
    auto, root, walker = _automation(), ctypes.c_void_p(), ctypes.c_void_p()
    found, waiting, looked = [], [], 0
    try:
        _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, hwnd, ctypes.byref(root))  # ElementFromHandle
        _method(auto, 14, ctypes.POINTER(ctypes.c_void_p))(auto, ctypes.byref(walker))  # ControlViewWalker
        waiting = [root] if root else []
        while waiting and looked < TAB_THINGS:
            parent = waiting.pop(0)
            child = ctypes.c_void_p()
            _method(walker, 4, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(walker, parent, ctypes.byref(child))  # GetFirstChildElement
            while child:
                looked += 1
                kind, following = _kind(child), ctypes.c_void_p()
                _method(walker, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(walker, child, ctypes.byref(following))  # GetNextSiblingElement
                if kind == 50019 and wanted(_name(child) or ""):
                    found.append(child)
                elif kind in (50030, 50019, 50000, 50004):  # the page, another tab, a button, the address: nothing to look for in there
                    _release(child)
                else:
                    waiting.append(child)
                child = following
            if parent is not root:
                _release(parent)
        if not found or len(found) > 1 and not last:
            return False
        return _run(found[-1], SELECTION_PATTERN, IID_SELECTION, 3) or _run(found[-1], LEGACY_PATTERN, IID_LEGACY, 4)  # Select, else its default action
    finally:
        for element in found + [e for e in waiting if e is not root] + [walker, root]:
            _release(element)


def pick_tab(hwnd, wanted, last=False):
    """_pick_tab, given at most PRESS_WAIT seconds. False when it can't."""
    box = {}

    def go():
        try:
            box["done"] = _pick_tab(hwnd, wanted, last)
        except (OSError, ValueError, ctypes.ArgumentError):
            box["done"] = False
    helper = threading.Thread(target=go, daemon=True, name="urPal pick tab")
    with _turn():
        helper.start()
        helper.join(PRESS_WAIT)
    return bool(box.get("done"))


def _address_shown(hwnd):
    """What a browser's address bar holds: the first box in the frame round the page. None when there's none."""
    from ui_focus import _kind
    auto, root, walker, value = _automation(), ctypes.c_void_p(), ctypes.c_void_p(), VARIANT()
    waiting, looked = [], 0
    try:
        _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, hwnd, ctypes.byref(root))  # ElementFromHandle
        _method(auto, 14, ctypes.POINTER(ctypes.c_void_p))(auto, ctypes.byref(walker))  # ControlViewWalker
        waiting = [root] if root else []
        while waiting and looked < TAB_THINGS:
            parent = waiting.pop(0)
            child = ctypes.c_void_p()
            _method(walker, 4, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(walker, parent, ctypes.byref(child))  # GetFirstChildElement
            if parent is not root:
                _release(parent)
            while child:
                looked += 1
                kind, following = _kind(child), ctypes.c_void_p()
                if kind == 50004:
                    waiting.append(child)
                    _method(child, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(child, VALUE, ctypes.byref(value))
                    if value.vt != 8:  # not a text
                        return None
                    return ctypes.wstring_at(ctypes.c_void_p(value.val)) if value.val else ""
                _method(walker, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(walker, child, ctypes.byref(following))  # GetNextSiblingElement
                if kind in (50030, 50019, 50000):  # the page, a tab, a button
                    _release(child)
                else:
                    waiting.append(child)
                child = following
        return None
    finally:
        if value.vt == 8 and value.val:
            oleaut32.SysFreeString(ctypes.c_void_p(value.val))
        for element in [e for e in waiting if e is not root] + [walker, root]:
            _release(element)


def address_shown(hwnd):
    """_address_shown, given at most TEXT_WAIT seconds. None when it can't be told."""
    box = {}

    def go():
        try:
            box["shown"] = _address_shown(hwnd)
        except (OSError, ValueError, ctypes.ArgumentError):
            pass
    helper = threading.Thread(target=go, daemon=True, name="urPal read address bar")
    helper.start()
    helper.join(TEXT_WAIT)
    return box.get("shown")


def _tab_id(element):
    """The id Windows gives this part of a window for as long as it's there: a tab keeps it whatever page it shows. () when there's none."""
    array = ctypes.c_void_p()
    _method(element, 4, ctypes.POINTER(ctypes.c_void_p))(element, ctypes.byref(array))  # GetRuntimeId
    if not array:
        return ()
    try:
        last, number, found = ctypes.c_long(), ctypes.c_int(), []
        oleaut32.SafeArrayGetUBound(array, 1, ctypes.byref(last))
        for n in range(min(last.value + 1, 16)):
            at = ctypes.c_long(n)
            oleaut32.SafeArrayGetElement(array, ctypes.byref(at), ctypes.byref(number))
            found.append(number.value)
        return tuple(found)
    finally:
        oleaut32.SafeArrayDestroy(array)


def _frame_tabs(hwnd, select=None):
    """[(id, name, whether it's the one shown)] of the tabs in a window's own frame, never those inside a page. select: the id of one to go to; then
    [that tab] when it went there, else []."""
    from ui_focus import _kind
    auto, root, walker = _automation(), ctypes.c_void_p(), ctypes.c_void_p()
    waiting, looked, tabs = [], 0, []
    try:
        _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, hwnd, ctypes.byref(root))  # ElementFromHandle
        _method(auto, 14, ctypes.POINTER(ctypes.c_void_p))(auto, ctypes.byref(walker))  # ControlViewWalker
        waiting = [root] if root else []
        while waiting and looked < TAB_THINGS:
            parent = waiting.pop(0)
            child = ctypes.c_void_p()
            _method(walker, 4, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(walker, parent, ctypes.byref(child))  # GetFirstChildElement
            if parent is not root:
                _release(parent)
            while child:
                looked += 1
                kind, following = _kind(child), ctypes.c_void_p()
                if kind == 50019:
                    tab = _tab_id(child), _name(child), _selected(child)
                    tabs.append(tab)
                    if select and tab[0] == tuple(select):
                        waiting.append(child)  # let go of below
                        return [tab] if _run(child, SELECTION_PATTERN, IID_SELECTION, 3) else []  # Select
                _method(walker, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(walker, child, ctypes.byref(following))  # GetNextSiblingElement
                if kind in (50030, 50019, 50000, 50004):  # the page, a tab, a button, the address bar
                    _release(child)
                else:
                    waiting.append(child)
                child = following
        return [] if select else tabs
    finally:
        for element in [e for e in waiting if e is not root] + [walker, root]:
            _release(element)


def frame_tabs(hwnd, select=None):
    """_frame_tabs, given at most TEXT_WAIT seconds; [] when it can't be told."""
    box = {}

    def go():
        try:
            box["tabs"] = _frame_tabs(hwnd, select)
        except (OSError, ValueError, ctypes.ArgumentError):
            pass
    helper = threading.Thread(target=go, daemon=True, name="urPal read tabs")
    helper.start()
    helper.join(TEXT_WAIT)
    return box.get("tabs") or []


def shown_text(hwnd, limit, wait):
    """What's in view of the window's document, given at most wait seconds. "" for one that doesn't tell."""
    return document_text(hwnd, limit, True, wait)


def document_text(hwnd, limit=8000, shown=False, wait=None):
    """_document_text, given at most TEXT_WAIT seconds (or wait). "" for an app without a document or that doesn't answer."""
    box = {}

    def go():
        try:
            box["text"] = _document_text(web_part(hwnd) or hwnd, limit, shown)
        except (OSError, ctypes.ArgumentError):
            pass
    helper = threading.Thread(target=go, daemon=True, name="urPal read text")
    helper.start()
    helper.join(TEXT_WAIT if wait is None else wait)
    return box.get("text") or ""


# ---- What an app's window holds that isn't in view -----------------------------------------------------------------
# An app of Windows' own hands over its whole page, also the part one has to scroll to: Settings' About page is 145 things in 35 ms. Only what was
# in view was read, and the Windows edition, further down that page, was "not found" after 11 scrolls.
LINES_MOST = 1500  # things looked through for their words, at most
SCROLL_ITEM, IID_SCROLL_ITEM = 10017, "{B488300F-D015-4F19-9C29-BB595E3645EF}"


def _lines(hwnd, below):
    """The words of what's in the window, one line for each thing, in the window's own order; below: only its plain text that isn't in view."""
    auto = _automation()
    root, request, condition, found = ctypes.c_void_p(), None, None, ctypes.c_void_p()
    count, lines = ctypes.c_int(), []
    if below and _is_web(hwnd) or _dialog_inside(auto, hwnd):
        return []  # a web page's text is read as one (document_text), and a dialog is all in view
    try:
        _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, hwnd, ctypes.byref(root))  # ElementFromHandle
        if not root:
            return []
        request = _cache_request(auto)
        _method(request, 11, ctypes.c_int)(request, 0)  # put_AutomationElementMode(None): cached values only
        if below:
            condition = _both(auto, _condition(auto, OFFSCREEN, True), _condition(auto, CONTROL_TYPE, 50020))
        else:
            condition = ctypes.c_void_p()
            _method(auto, 18, ctypes.POINTER(ctypes.c_void_p))(auto, ctypes.byref(condition))  # ControlViewCondition
        _method(root, 8, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
            root, DESCENDANTS, condition, request, ctypes.byref(found))  # FindAllBuildCache
        if found:
            _method(found, 3, ctypes.POINTER(ctypes.c_int))(found, ctypes.byref(count))
        for index in range(min(count.value, LINES_MOST)):
            element = ctypes.c_void_p()
            _method(found, 4, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(found, index, ctypes.byref(element))
            try:
                if not below and KINDS.get(_number(element, CONTROL_TYPE), "") not in USEFUL:
                    continue
                line = " ".join(_text(element, NAME).split())
                if line and (below or line != (lines or [None])[-1]):  # a button and the text on it: one
                    lines.append(line)
            finally:
                _release(element)
        return lines
    finally:
        for ptr in (found, condition, request, root):
            _release(ptr)


def lines(hwnd, below=False, wait=None):
    """_lines, given at most TEXT_WAIT seconds (or wait): [] for an app that doesn't answer in time."""
    box = {}

    def go():
        try:
            box["lines"] = _lines(hwnd, below)
        except (OSError, ctypes.ArgumentError):
            pass
    helper = threading.Thread(target=go, daemon=True, name="urPal read lines")
    helper.start()
    helper.join(TEXT_WAIT if wait is None else wait)
    return box.get("lines") or []


def _bring_in_view(hwnd, words, nth):
    """Scrolls the nth thing (from 1) in the window with just these words as its name to where it shows. True when Windows says it did."""
    auto = _automation()
    root, condition, found, count = ctypes.c_void_p(), None, ctypes.c_void_p(), ctypes.c_int()
    try:
        _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, hwnd, ctypes.byref(root))  # ElementFromHandle
        if not root:
            return False
        condition = _condition(auto, NAME, words)
        _method(root, 6, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(root, DESCENDANTS, condition, ctypes.byref(found))  # FindAll
        if found:
            _method(found, 3, ctypes.POINTER(ctypes.c_int))(found, ctypes.byref(count))
        if count.value < nth:
            return False
        element = ctypes.c_void_p()
        _method(found, 4, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(found, nth - 1, ctypes.byref(element))
        try:
            return bool(_run(element, SCROLL_ITEM, IID_SCROLL_ITEM, 3))  # ScrollIntoView
        finally:
            _release(element)
    finally:
        for ptr in (found, condition, root):
            _release(ptr)


def bring_in_view(hwnd, words, nth=1):
    """_bring_in_view, given at most PRESS_WAIT seconds."""
    box = {}

    def go():
        try:
            box["done"] = _bring_in_view(hwnd, words, nth)
        except (OSError, ctypes.ArgumentError):
            pass
    helper = threading.Thread(target=go, daemon=True, name="urPal bring in view")
    helper.start()
    helper.join(PRESS_WAIT)
    return bool(box.get("done"))


def _front():
    """(the window in front, the program it belongs to)."""
    user32, pid = ctypes.windll.user32, ctypes.c_ulong()
    hwnd = user32.GetForegroundWindow()
    user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
    return hwnd, pid.value


def _until_pressed(helper):
    """Runs a press, and waits until it's over: PRESS_WAIT at most. In an app made with .NET's older windows a button that opens one is only done being pressed when
    that is closed again: a new window of the same app in front says it sooner. Measured: 2.0 s, now 0.3. Other buttons are over after 0.01 s."""
    was, since, end = _front(), None, time.time() + PRESS_WAIT
    helper.start()
    helper.join(0.05)
    while helper.is_alive() and time.time() < end:
        now = _front()
        since = None if now[0] == was[0] or now[1] != was[1] or not now[0] else since or time.time()
        if since and time.time() - since >= OPENED:
            return
        helper.join(0.03)


def press_named(hwnd, name, x, y, rows=False):
    """Like press_at, but finds the control by its exact name in the window (nearest the spot). Its name, or None."""
    if not name or len(name) > 300:
        return None
    box = {}

    def go():
        LAST.miss = ""
        try:
            box["name"] = _press_named(web_part(hwnd) or hwnd, name, x, y, rows)
        except (OSError, ctypes.ArgumentError):
            box["name"] = None
        box["miss"] = LAST.miss  # this thread's own: handed to the one that asked
    helper = threading.Thread(target=go, daemon=True, name="urPal press by name")
    with _turn():
        _until_pressed(helper)
    if helper.is_alive():
        return name
    if not box.get("name") and box.get("miss"):
        LAST.miss = box["miss"]
    return box.get("name")


def press_at(x, y, double=False):
    """Presses the button, link or menu item at screen pixel (x, y) through Windows, without the mouse. Its name if
    it was pressed; None if there's no such control there (or Windows can't say), so the caller clicks instead.
    Invoke can wait until a dialog it opens is closed: once that is in front, or after PRESS_WAIT seconds, it counts as pressed, so the caller
    never clicks a second time."""
    box, tool = {}, LAST.tool

    def go():
        LAST.tool = tool  # the thread that asked said so, and this is another one
        try:
            box["name"] = _press(x, y, double)
        except OSError:
            box["name"] = None
        box["last"] = LAST.miss, LAST.press  # this thread's own: handed to the one that asked
    helper = threading.Thread(target=go, daemon=True, name="urPal press")
    with _turn():
        _until_pressed(helper)
    if helper.is_alive():
        LAST.press = "press"
        return "the button"
    LAST.miss, LAST.press = box.get("last", ("", "press"))
    return box.get("name")
