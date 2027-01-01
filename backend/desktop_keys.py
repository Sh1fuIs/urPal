"""Press a key in a specific app window, only after checking that window is really in front.

Used for actions the user approved on the island's card, such as pressing Enter in WhatsApp to
send a drafted message. If the right window can't be brought to the front, nothing is pressed.
"""
import ctypes
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

VK = {"enter": 0x0D, "ctrl": 0x11, "a": 0x41, "c": 0x43, "unused": 0xE8}
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
KEYUP = 0x0002
SW_RESTORE = 9
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.restype = wintypes.HGLOBAL
user32.EnumClipboardFormats.argtypes = [wintypes.UINT]
user32.EnumClipboardFormats.restype = wintypes.UINT
user32.GetClipboardFormatNameW.argtypes = [wintypes.UINT, wintypes.LPWSTR, ctypes.c_int]


def open_clipboard():
    for _ in range(100):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.01)
    return False


def clipboard_count():
    """Windows' count of clipboard changes: it goes up with every copy, even of the same text. Nothing is read."""
    return user32.GetClipboardSequenceNumber()


def get_clipboard():
    """The clipboard's text, or None if it holds no text."""
    if not open_clipboard():
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        pointer = kernel32.GlobalLock(handle)
        try:
            return ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


# What Windows looks for beside a copied text. Without them, all that urPal types, its own marker and the user's text it puts back
# were each kept in Win+V, and sent to the user's other PCs and phone where that's switched on.
NOT_KEPT = ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard")


def set_clipboard(text):
    if not open_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        if text is None:
            return True
        kept = put(CF_UNICODETEXT, ctypes.create_unicode_buffer(text))
        for name in NOT_KEPT:
            put(user32.RegisterClipboardFormatW(name), wintypes.DWORD(0))
        return kept
    finally:
        user32.CloseClipboard()


def put(kind, data):
    """Puts data on the open clipboard as one of its formats."""
    size = ctypes.sizeof(data)
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
    pointer = kernel32.GlobalLock(handle) if handle else None
    if not pointer:
        return False
    ctypes.memmove(pointer, ctypes.byref(data), size)
    kernel32.GlobalUnlock(handle)
    if user32.SetClipboardData(kind, handle):
        return True
    kernel32.GlobalFree(handle)
    return False


CF_DIB, CF_HDROP, CF_DIBV5, REGISTERED = 8, 15, 17, 0xC000
PICTURES = (CF_DIB, CF_DIBV5)  # one is enough: Windows makes the other, and the plain picture, of it
# What the user copied is kept in this order: the text, files and whether they were cut, a picture, how a text looks. Then what else the app offers, as long as there's time:
# Excel has two dozen kinds and makes each one only when it's asked for.
KEPT_FIRST = (CF_UNICODETEXT, CF_HDROP, "Preferred DropEffect", *PICTURES, "PNG", "HTML Format", "Rich Text Format")
PLAIN_BYTES = {4, 5, 6, 11, 12}  # Windows' own other kinds that are bytes too: tables, a scanned picture, sound
ONLY_THE_APP = {"DataObject", "Ole Private Data", *NOT_KEPT}  # where in the app that copied it the rest is: nothing to anybody once it's gone
KEEP_TIME, KEEP_SIZE = 0.15, 100_000_000  # seconds after which no further kind is asked for, and bytes in all


def kinds_there():
    """The formats on the open clipboard that keep_clipboard copies, in its order."""
    there, kind, name = [], user32.EnumClipboardFormats(0), ctypes.create_unicode_buffer(100)
    while kind and len(there) < 200:
        there.append(kind)
        kind = user32.EnumClipboardFormats(kind)
    picture = next((k for k in there if k in PICTURES), None)  # the one the app put there comes before the one Windows makes of it
    first = [k for k in (user32.RegisterClipboardFormatW(k) if isinstance(k, str) else k for k in KEPT_FIRST) if k in there and (k not in PICTURES or k == picture)]
    named = lambda k: user32.GetClipboardFormatNameW(k, name, 100) and name.value  # noqa: E731
    return first + [k for k in there if k not in first and (k in PLAIN_BYTES or k >= REGISTERED and named(k) not in ONLY_THE_APP)]


def keep_clipboard():
    """What the user has on the clipboard, to put it back after urPal pasted something: {format: its bytes}; None when another program holds it. Only a text was kept:
    a picture or files they had copied were gone, and a table came back as bare words."""
    if not open_clipboard():
        return None
    kept, left, until = {}, KEEP_SIZE, time.time() + KEEP_TIME
    try:
        for kind in kinds_there():
            if kept and time.time() > until:
                break
            handle = user32.GetClipboardData(kind)
            size = kernel32.GlobalSize(handle) if handle else 0
            pointer = kernel32.GlobalLock(handle) if 0 < size <= left else None
            if pointer:
                kept[kind], left = ctypes.string_at(pointer, size), left - size
                kernel32.GlobalUnlock(handle)
        return kept
    finally:
        user32.CloseClipboard()


def put_back(kept):
    """What keep_clipboard kept, on the clipboard again. Windows is told not to note it down in Win+V: it's in there from when the user copied it."""
    if kept is None or not open_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        done = [put(kind, ctypes.create_string_buffer(data, len(data))) for kind, data in kept.items()]
        for name in NOT_KEPT if kept else ():
            put(user32.RegisterClipboardFormatW(name), wintypes.DWORD(0))
        return all(done)
    finally:
        user32.CloseClipboard()


COPY_MOST = 1.0  # seconds an app gets to copy what was selected; from an empty box nothing comes


def focused_text():
    """Select and copy the text in the focused box, then put the user's clipboard back. None when nothing came."""
    saved, before, copied = keep_clipboard(), clipboard_count(), None
    if saved is None:
        return None  # another program holds the clipboard
    tap("ctrl", "a")
    time.sleep(0.02)
    tap("ctrl", "c")
    until = time.time() + COPY_MOST
    while copied is None and time.time() < until:
        time.sleep(0.01)
        if clipboard_count() != before:  # Windows' own count tells that something was copied: no fixed waits, and nothing of urPal's in between
            copied = get_clipboard()
            break
    if clipboard_count() != before:
        put_back(saved)
    return copied


def same_text(a, b):
    tidy = lambda s: " ".join((s or "").split())
    return bool(tidy(b)) and tidy(a) == tidy(b)

EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [EnumProc, wintypes.LPARAM]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]


class _LASTINPUT(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_ulong)]


def last_input():
    """When the last key, click or mouse move came, in Windows' own ticks (sent ones count too); 0 when it can't be told."""
    info = _LASTINPUT(ctypes.sizeof(_LASTINPUT), 0)
    return info.dwTime if user32.GetLastInputInfo(ctypes.byref(info)) else 0


def title(hwnd):
    size = user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(size + 1)
    user32.GetWindowTextW(hwnd, buffer, size + 1)
    return buffer.value


def program(hwnd):
    """File name (lower case) of the program that owns the window, e.g. whatsapp.root.exe."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return buffer.value.rsplit("\\", 1)[-1].casefold()
    finally:
        kernel32.CloseHandle(handle)


def windows(match):
    """Visible top-level windows for which match(title, program) is true."""
    found = []

    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            text = title(hwnd)
            if text and match(text, program(hwnd)):
                found.append(hwnd)
        return True

    user32.EnumWindows(EnumProc(visit), 0)
    return found


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_ulong), ("u", _U)]


def send_letters(text):
    """Types letters into whatever has the keyboard: each is sent as itself, whatever the keyboard layout (emoji as their two halves).
    A new line is the Enter key."""
    for index, line in enumerate(text.split("\n")):
        if index:
            tap("enter")
        raw = line.encode("utf-16-le", "surrogatepass")
        events = (_INPUT * len(raw))()  # two bytes a unit, each pressed and let go: one event a byte
        for at in range(0, len(raw), 2):
            unit = int.from_bytes(raw[at:at + 2], "little")
            for up in (0, 1):
                events[at + up].type = 1
                events[at + up].ki = _KEYBDINPUT(0, unit, 0x0004 | 0x0002 * up, 0, 0)  # KEYEVENTF_UNICODE, KEYEVENTF_KEYUP
        if raw:
            user32.SendInput(len(raw), ctypes.byref(events), ctypes.sizeof(_INPUT))


# Page up and down, end, home, the arrows, insert and delete. Without this mark Windows takes them for the number pad's own
# (NumLock is on for most people), and lets go of shift for each: "shift+down" moved the cursor and selected nothing.
EXTENDED = {*range(0x21, 0x29), 0x2D, 0x2E}


def tap(*keys, until=None):
    """until: called while they're all down, to hold them. They come up again whatever happens in it: a key left down would go on walking."""
    codes = [k if isinstance(k, int) else VK[k] for k in keys]  # a name, or Windows' own number for a key without one
    codes = [(code, user32.MapVirtualKeyW(code, 0), 1 if code in EXTENDED else 0) for code in codes]  # KEYEVENTF_EXTENDEDKEY
    try:
        for code, scan, mark in codes:
            user32.keybd_event(code, scan, mark, 0)
            time.sleep(0.02)
        if until:
            until()
    finally:
        for code, scan, mark in reversed(codes):
            user32.keybd_event(code, scan, KEYUP | mark, 0)
            time.sleep(0.02)


ANSWER_WAIT = 3000  # ms an app that is busy gets to answer; one that Windows calls Not Responding isn't waited for at all


def answers(hwnd, wait=ANSWER_WAIT):
    """Whether the app of this window answers; about 10 µs when it does. Asked before anything that Windows makes the caller wait for, without a limit: moving, showing and bringing up a window,
    and a picture of it. Real: Paint froze in the middle of a drawing, and the whole task hung with it, Stop included, for as long as Paint was there."""
    return bool(user32.SendMessageTimeoutW(wintypes.HWND(hwnd), 0, wintypes.WPARAM(0), None, 2, wait, ctypes.byref(ctypes.c_size_t())))  # WM_NULL, SMTO_ABORTIFHUNG


def focus(hwnd):
    if not answers(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    # Windows only lets the process that received the last input change the foreground window.
    # Pressing a key code no keyboard has (so no app reacts to it) makes that this process. Alt
    # would also work but opens menus in many apps, which would swallow the next keys.
    tap("unused")
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    for _ in range(20):
        if user32.GetForegroundWindow() == hwnd:
            return True
        time.sleep(0.05)
    return False


def press_in(match, keys, wait=8.0, expect_text=None):
    """Wait up to `wait` seconds for a window where match(title, program) is true, focus it, press keys.

    With expect_text, the keys are pressed only if the focused box holds exactly that text, so a
    keypress can never send a different draft or land somewhere unexpected.
    Returns (ok, window title or error).
    """
    deadline = time.time() + wait
    while True:
        found = windows(match)
        if found:
            break
        if time.time() > deadline:
            return False, "The window isn't open."
        time.sleep(0.4)
    hwnd = found[0]
    name = title(hwnd)
    # An app that was just opened may still be loading the draft (Autopilot doesn't wait for a click),
    # so keep checking the box for a few seconds before giving up.
    check_until = max(deadline, time.time() + 6)
    while True:
        if not focus(hwnd):
            return False, f"Windows wouldn't bring {name} to the front."
        time.sleep(0.25)
        if expect_text is None or same_text(focused_text(), expect_text):
            break
        if time.time() > check_until:
            return False, f"The message box in {name} doesn't hold the approved message."
        time.sleep(0.6)
        name = title(hwnd) or name
    if user32.GetForegroundWindow() != hwnd:  # the user switched away: don't press into another app
        return False, f"{name} lost focus."
    tap(*keys)
    return True, name


def wait_until(check, seconds):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if check():
            return True
        time.sleep(0.3)
    return False
