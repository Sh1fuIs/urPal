"""Has a click changed the page yet? Chrome and the other browsers tell Windows at the moment something on a page is added,
removed or changed (made for screen readers), so urPal listens for that instead of waiting a fixed time or comparing
pictures. Nothing is put in the page, no extension is needed, and only when something changed is known, never what."""
import ctypes
import threading
import time
from ctypes import wintypes

import chrome_agents
import ui_tree
from ui_focus import POINT, VARIANT, _automation, _method, _parent, _release

user32 = ctypes.WinDLL("user32", use_last_error=True)
CALLBACK = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG, wintypes.LONG,
                              wintypes.DWORD, wintypes.DWORD)
user32.SetWinEventHook.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE, CALLBACK, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
user32.SetWinEventHook.restype = wintypes.HANDLE
user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
WM_QUIT = 0x0012
LOADED = 0x0105  # the page has finished loading
CONTENT = {0x8002, 0x8003, 0x8004, 0x011E, 0x011F}  # something shown, hidden, put in another order; text added, removed
CALM = 0.15  # seconds without news: what the click brought is there
RESTLESS = 1  # this many changes in CALM still count as calm: an ad that swaps its text
CAN_EXPAND, EXPANDED = 30028, 30070
NAME, DESCRIPTION, CLASS_NAME, RELOAD = 30005, 30159, 30012, "ReloadButton"  # its class in every browser made from Chromium
oleaut32 = ctypes.WinDLL("oleaut32")
oleaut32.SysAllocString.argtypes, oleaut32.SysAllocString.restype = [ctypes.c_wchar_p], ctypes.c_void_p
oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]


class Changes:
    """Listens to one browser window, in a thread of its own, until closed."""

    def __init__(self, hwnd):
        self.hwnd, self.news, self.loaded, self.thread = hwnd, [], 0.0, 0
        self.began = time.time()
        self.over = False
        self.reload = None  # what the Reload button says: while a page loads it says "Stop" instead
        threading.Thread(target=self._listen, daemon=True, name="urPal page changes").start()

    def close(self):
        self.over = True
        if self.thread:
            user32.PostThreadMessageW(self.thread, WM_QUIT, 0, 0)

    def settled(self, since):
        """True once something on the page changed after `since` and it has been calm for CALM."""
        news = [t for t in self.news if t >= since]
        return bool(news) and time.time() - news[0] >= CALM and sum(t > time.time() - CALM for t in news) <= RESTLESS

    def answered(self, since):
        """True when the page changed after `since` and was quiet from when listening began until then: what changed came
        from what was done at `since`, not from a page that changes by itself (a clock, a rotating banner)."""
        news = list(self.news)
        return any(t >= since for t in news) and not any(t < since for t in news)

    def _heard(self, _hook, event, hwnd, *_):
        if hwnd and user32.GetAncestor(hwnd, 2) == self.hwnd:
            if event == LOADED:
                self.loaded = time.time()
            elif event in CONTENT:
                self.news.append(time.time())

    def _listen(self):
        pid, heard, hooks, message = wintypes.DWORD(), CALLBACK(self._heard), [], wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # gives this thread a message queue before close() needs it
        self.thread = ctypes.windll.kernel32.GetCurrentThreadId()
        user32.GetWindowThreadProcessId(self.hwnd, ctypes.byref(pid))
        for first, last in ((LOADED, LOADED), (0x011E, 0x011F), (0x8002, 0x8004)):
            hooks.append(user32.SetWinEventHook(first, last, None, heard, pid.value, 0, 0))
        try:
            while not self.over and user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                user32.DispatchMessageW(ctypes.byref(message))
        finally:
            for hook in hooks:
                if hook:
                    user32.UnhookWinEvent(hook)


class Opens:
    """Whether the thing at a screen pixel opens and closes (a menu button, a list, a fold-out), asked in a thread just before
    it's clicked so the click waits for nothing. A button that fetches something is news at once and has its result much
    later (YouTube's "Videos"), so only for these does calm mean done."""

    def __init__(self, x, y):
        self.yes = False
        threading.Thread(target=self._look, args=(int(x), int(y)), daemon=True, name="urPal does it open").start()

    def _look(self, x, y):
        element = ctypes.c_void_p()
        try:
            auto = _automation()
            _method(auto, 7, POINT, ctypes.POINTER(ctypes.c_void_p))(auto, POINT(x, y), ctypes.byref(element))
            for _ in range(3):  # the picture or the words inside the button are what's at the pixel
                if not element:
                    return
                if _number(element, CAN_EXPAND):
                    self.yes = _number(element, EXPANDED) in (0, 1)  # closed or open; 3 is a thing with nothing to open
                    return
                parent = _parent(element)
                _release(element)
                element = parent
        except (OSError, ctypes.ArgumentError):
            pass
        finally:
            _release(element)


def _number(element, prop):
    value = VARIANT()
    _method(element, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(element, prop, ctypes.byref(value))
    return (value.val or 0) & 0xFFFF if value.vt in (3, 11) else None  # a number, or yes and no


def _ask(element, prop):
    value = VARIANT()
    _method(element, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(element, prop, ctypes.byref(value))  # GetCurrentPropertyValue
    try:
        return ctypes.wstring_at(ctypes.c_void_p(value.val)) if value.vt == 8 and value.val else ""
    finally:
        if value.vt == 8 and value.val:
            oleaut32.SysFreeString(value.val)


def loading(hwnd):
    """Whether the browser is loading a page; None when it doesn't say. In a window that Chrome opened for urPal its extension has told already when one loads: no
    call at all. It tells of a page only once the site has answered, so when none loads the button is asked: the next page can be on its way."""
    known = chrome_agents.loading(hwnd)
    if known:
        return True
    asked = button(hwnd)
    return known if asked is None else asked


def went(hwnd, since, before, most, step=0.02):
    """Whether the browser took the address that was entered at `since`: there's a page already, or its button says one is loading. False: neither within `most`
    seconds; None: it doesn't say. before: the page it was on. Real: of 139 addresses, 33 were sites that took over a second to answer. Enter was taken for lost
    and the page loaded a second time, which began the waiting all over."""
    began = time.time()
    while True:
        told = chrome_agents.visited(hwnd, since, before, 0)
        says = told or button(hwnd)
        if says:
            return True
        page = ui_tree.document_url(hwnd)
        if page.startswith("http") and page != before:
            return True
        if says is None and told is None:
            return None
        if time.time() - began >= most:
            return False
        time.sleep(step)


def button(hwnd):
    """What the browser's Reload button says: it describes itself as "Stop loading this page" from the moment an address is entered until the page has loaded.
    None when the browser doesn't say. 7 to 45 ms."""
    pointer = ctypes.POINTER(ctypes.c_void_p)
    root, condition, found, kind = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), VARIANT()
    text = oleaut32.SysAllocString(RELOAD)
    kind.vt, kind.val = 8, text
    try:
        auto = _automation()
        _method(auto, 6, ctypes.c_void_p, pointer)(auto, hwnd, ctypes.byref(root))  # ElementFromHandle
        if not root:
            return None
        _method(auto, 23, ctypes.c_int, VARIANT, pointer)(auto, CLASS_NAME, kind, ctypes.byref(condition))
        _method(root, 5, ctypes.c_int, ctypes.c_void_p, pointer)(root, ui_tree.DESCENDANTS, condition, ctypes.byref(found))
        if not found:
            return None
        name, says = _ask(found, NAME).casefold().strip(), _ask(found, DESCRIPTION).casefold()
        return None if not name or not says else name not in says
    except (OSError, ctypes.ArgumentError):
        return None
    finally:
        oleaut32.SysFreeString(text)
        for each in (found, condition, root):
            _release(each)
