"""Work in any app window, and check the result instead of assuming it worked.

- list_open_windows: what's open, so the right window can be picked.
- type_into: bring a window to the front, paste text at its cursor, then read it back to confirm.
- press: press keys or shortcuts in a window that is verified to be in front.
- screenshot_png: a picture of a window (JPEG, or PNG if Windows can't make one), so Gemini can look at the result itself.
"""
import contextlib
import ctypes
import re
import struct
import time
import zlib

import desktop_keys as keys

user32, gdi32 = keys.user32, ctypes.WinDLL("gdi32")
try:  # real pixel coordinates on scaled displays
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except (AttributeError, OSError):
    user32.SetProcessDPIAware()

from ctypes import wintypes as w
H = w.HANDLE
user32.GetWindowRect.argtypes = [w.HWND, ctypes.c_void_p]
user32.GetDC.argtypes, user32.GetDC.restype = [w.HWND], H
user32.ReleaseDC.argtypes = [w.HWND, H]
gdi32.CreateCompatibleDC.argtypes, gdi32.CreateCompatibleDC.restype = [H], H
gdi32.CreateCompatibleBitmap.argtypes, gdi32.CreateCompatibleBitmap.restype = [H, ctypes.c_int, ctypes.c_int], H
gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = [H, H], H
gdi32.SetStretchBltMode.argtypes = [H, ctypes.c_int]
gdi32.StretchBlt.argtypes = [H] + [ctypes.c_int] * 4 + [H] + [ctypes.c_int] * 4 + [w.DWORD]
gdi32.GetDIBits.argtypes = [H, H, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT]
gdi32.DeleteObject.argtypes = [H]
gdi32.DeleteDC.argtypes = [H]

# urPal's own windows (the old name too, for a copy that is still running from before the rename).
JARVIS = {"urpal.exe", "e.a.s.y-j.a.r.v.i.s.exe"}
SKIP_TITLES = {"program manager", "pop-uphost", "windows input experience", "settings"}

keys.VK.update({
    "shift": 0x10, "alt": 0x12, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "v": 0x56, "n": 0x4E,
})
for i in range(26):
    keys.VK.setdefault(chr(97 + i), 0x41 + i)
for i in range(10):
    keys.VK.setdefault(str(i), 0x30 + i)
for i in range(1, 13):
    keys.VK["f" + str(i)] = 0x70 + i - 1


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def all_windows():
    """Visible app windows, front-most first (Windows lists them in stacking order)."""
    found = []
    for hwnd in keys.windows(lambda t, p: p not in JARVIS and t.strip().casefold() not in SKIP_TITLES):
        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        if rect.right - rect.left > 80 and rect.bottom - rect.top > 60:
            found.append(hwnd)
    return found


def describe(hwnd):
    return {"title": keys.title(hwnd), "app": keys.program(hwnd).removesuffix(".exe")}


def list_open_windows():
    return [describe(h) for h in all_windows()][:25]


def find(query):
    """The front-most window whose title or program name contains query (case-insensitive)."""
    want = query.casefold().strip()
    if not want:
        return None
    for hwnd in all_windows():
        if want in keys.title(hwnd).casefold() or want in keys.program(hwnd).casefold():
            return hwnd
    return None


def wait_for(query, seconds=10):
    deadline = time.time() + seconds
    while True:
        hwnd = find(query)
        if hwnd or time.time() > deadline:
            return hwnd
        time.sleep(0.4)


def parse_keys(text):
    """'ctrl+s, enter' -> [('ctrl', 's'), ('enter',)]. Unknown keys raise ValueError."""
    combos = []
    for part in re.split(r"[,;]\s*|\s+then\s+", text.strip().casefold()):
        if not part:
            continue
        names = tuple(n.strip().replace("control", "ctrl").replace("return", "enter")
                      for n in part.split("+"))
        unknown = [n for n in names if n not in keys.VK]
        if unknown or "win" in names:
            raise ValueError("Unknown key: " + ", ".join(unknown or ["win"]))
        combos.append(names)
    if not combos:
        raise ValueError("No keys given.")
    return combos


def bring_to_front(hwnd):
    if not keys.focus(hwnd):
        return False
    time.sleep(0.3)
    return user32.GetForegroundWindow() == hwnd


def type_into(hwnd, text, new_document=False):
    """Paste text at the cursor in hwnd and confirm it arrived. Returns a result for Gemini."""
    name = keys.title(hwnd)
    if not bring_to_front(hwnd):
        return {"ok": False, "error": f"Windows wouldn't bring '{name}' to the front, so nothing was typed."}
    if new_document:
        keys.tap("ctrl", "n")
        time.sleep(1.2)
        hwnd = user32.GetForegroundWindow()
        name = keys.title(hwnd)
    saved = keys.get_clipboard()
    try:
        keys.set_clipboard(text)
        time.sleep(0.1)
        if user32.GetForegroundWindow() != hwnd:
            return {"ok": False, "error": f"'{name}' lost focus before typing, so nothing was typed."}
        keys.tap("ctrl", "v")
        time.sleep(0.6)
    finally:
        keys.set_clipboard(saved)
    # Read the text back: the focused control's own text if it's a classic text box, otherwise
    # select all + copy. Apps that allow neither get a screenshot for Gemini to check.
    tidy = lambda s: " ".join((s or "").split())
    seen = control_text(hwnd)
    if seen is None or tidy(text) not in tidy(seen):
        copied = keys.focused_text()
        keys.tap("ctrl", "end")
        seen = copied if copied is not None else seen
    result = {"window": keys.title(hwnd)}
    if seen is None:
        image, blank = screenshot_png(hwnd)
        result.update(ok=True, verified=False, _png=image, note=(
            "Pasted, but this app doesn't let urPal read its text back. Check the attached screenshot "
            "before telling the user it worked." if not blank else
            "Pasted, but this app hides its content, so it couldn't be checked. Tell the user to check it."))
    elif tidy(text) in tidy(seen):
        result.update(ok=True, verified=True)
    else:
        result.update(ok=False, verified=False, error=(
            "Pasted, but the text isn't in the focused box, so it didn't land. Use look_at_window "
            "to see what's on screen, then try another way."))
    return result


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("flags", w.DWORD), ("hwndActive", w.HWND), ("hwndFocus", w.HWND),
                ("hwndCapture", w.HWND), ("hwndMenuOwner", w.HWND), ("hwndMoveSize", w.HWND),
                ("hwndCaret", w.HWND), ("rcCaret", RECT)]


user32.GetGUIThreadInfo.argtypes = [w.DWORD, ctypes.POINTER(GUITHREADINFO)]
user32.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
user32.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, ctypes.c_void_p, w.UINT, w.UINT,
                                       ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = ctypes.c_size_t
TEXT_CLASSES = ("edit", "richedit", "windowsforms10.edit", "windowsforms10.richedit", "scintilla")


def class_name(hwnd):
    name = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, name, 128)
    return name.value


def is_terminal(hwnd):
    """A console or Windows Terminal window, where pasted text could run as commands."""
    return class_name(hwnd) in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "PseudoConsoleWindow")


def control_text(hwnd):
    """Text of the focused control in hwnd if it's a classic text box (Notepad, WinForms, many tools)."""
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    thread = user32.GetWindowThreadProcessId(hwnd, None)
    if not user32.GetGUIThreadInfo(thread, ctypes.byref(info)) or not info.hwndFocus:
        return None
    if not class_name(info.hwndFocus).casefold().startswith(TEXT_CLASSES):
        return None
    length = ctypes.c_size_t()
    if not user32.SendMessageTimeoutW(info.hwndFocus, 0x000E, 0, None, 2, 1000, ctypes.byref(length)):  # WM_GETTEXTLENGTH
        return None
    buffer = ctypes.create_unicode_buffer(min(length.value, 2_000_000) + 1)
    copied = ctypes.c_size_t()
    if not user32.SendMessageTimeoutW(info.hwndFocus, 0x000D, len(buffer), buffer, 2, 1000, ctypes.byref(copied)):  # WM_GETTEXT
        return None
    return buffer.value


def press(hwnd, combos):
    name = keys.title(hwnd)
    if not bring_to_front(hwnd):
        return {"ok": False, "error": f"Windows wouldn't bring '{name}' to the front, so no keys were pressed."}
    for combo in combos:
        if user32.GetForegroundWindow() != hwnd:
            return {"ok": False, "error": f"'{name}' lost focus, so the remaining keys weren't pressed."}
        keys.tap(*combo)
        time.sleep(0.25)
    return {"ok": True, "window": keys.title(user32.GetForegroundWindow()),
            "note": "Keys pressed. Use look_at_window if you need to confirm the result."}


def visible_rect(hwnd):
    """The on-screen part of the window: what a screenshot shows and what click coordinates refer to."""
    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    screen_w, screen_h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    left, top = max(rect.left, 0), max(rect.top, 0)
    width, height = min(rect.right, screen_w) - left, min(rect.bottom, screen_h) - top
    if width <= 0 or height <= 0:
        raise ValueError("The window is off screen or minimised.")
    return left, top, width, height


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


user32.mouse_event.argtypes = [w.DWORD, w.DWORD, w.DWORD, w.DWORD, ctypes.c_size_t]
user32.WindowFromPoint.argtypes = [POINT]
user32.WindowFromPoint.restype = w.HWND
user32.GetAncestor.argtypes = [w.HWND, w.UINT]
user32.GetAncestor.restype = w.HWND


def screen_point(hwnd, x, y):
    """Screen position of (x, y) given from 0 to 1000 across the window's screenshot."""
    left, top, width, height = visible_rect(hwnd)
    return left + round(width * min(max(x, 0), 1000) / 1000), top + round(height * min(max(y, 0), 1000) / 1000)


@contextlib.contextmanager
def jarvis_hidden():
    """Hide urPal's own windows for a moment so they don't cover what's being looked at or clicked."""
    own = keys.windows(lambda t, p: p in JARVIS)
    for hwnd in own:
        user32.ShowWindow(hwnd, 0)          # SW_HIDE
    try:
        if own:
            time.sleep(0.15)
        yield
    finally:
        for hwnd in own:
            user32.ShowWindow(hwnd, 8)      # SW_SHOWNA: show again without taking the focus


def _at_mouse(hwnd, x, y, action):
    with jarvis_hidden():
        return _mouse(hwnd, x, y, action)


def _mouse(hwnd, x, y, action):
    """Move the mouse to (x, y) in hwnd, act, then put the user's mouse back."""
    if not bring_to_front(hwnd):
        return {"ok": False, "error": f"Windows wouldn't bring '{keys.title(hwnd)}' to the front."}
    px, py = screen_point(hwnd, x, y)
    if user32.GetAncestor(user32.WindowFromPoint(POINT(px, py)), 2) != hwnd:  # GA_ROOT
        return {"ok": False, "error": "Something else is covering that spot, so nothing was done."}
    saved = POINT()
    user32.GetCursorPos(ctypes.byref(saved))
    try:
        user32.SetCursorPos(px, py)
        time.sleep(0.08)
        if user32.GetForegroundWindow() != hwnd:
            return {"ok": False, "error": "The window lost focus, so nothing was done."}
        action()
    finally:
        time.sleep(0.15)
        user32.SetCursorPos(saved.x, saved.y)
    return {"ok": True}


def click(hwnd, x, y, double=False):
    def act():
        for _ in range(2 if double else 1):
            user32.mouse_event(0x0002, 0, 0, 0, 0)   # left down
            user32.mouse_event(0x0004, 0, 0, 0, 0)   # left up
            time.sleep(0.05)
    return _at_mouse(hwnd, x, y, act)


def scroll(hwnd, direction, steps=5, x=500, y=500):
    amount = 120 if direction == "up" else -120
    def act():
        for _ in range(max(1, min(int(steps), 30))):
            user32.mouse_event(0x0800, 0, 0, amount & 0xFFFFFFFF, 0)   # wheel
            time.sleep(0.04)
    return _at_mouse(hwnd, x, y, act)


class _Guid(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, text):
        import uuid
        value = uuid.UUID(text)
        super().__init__(value.time_low, value.time_mid, value.time_hi_version, (ctypes.c_ubyte * 8)(*value.bytes[8:]))


class _Param(ctypes.Structure):
    _fields_ = [("guid", _Guid), ("count", ctypes.c_ulong), ("kind", ctypes.c_ulong), ("value", ctypes.c_void_p)]


class _Params(ctypes.Structure):
    _fields_ = [("count", ctypes.c_uint), ("param", _Param * 1)]


class _Startup(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint32), ("callback", ctypes.c_void_p), ("no_thread", ctypes.c_int), ("no_codecs", ctypes.c_int)]


_GDIPLUS = []  # [gdiplus dll] once started


def _jpeg(pixels, width, height, quality=82):
    """Encode top-down 32-bit BGRX pixels as a JPEG with Windows' own GDI+. None if that fails."""
    try:
        if not _GDIPLUS:
            gdiplus = ctypes.WinDLL("gdiplus")
            token = ctypes.c_size_t()
            if gdiplus.GdiplusStartup(ctypes.byref(token), ctypes.byref(_Startup(1, None, 0, 0)), None) != 0:
                return None
            gdiplus.GdipCreateBitmapFromScan0.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
            gdiplus.GdipSaveImageToStream.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
            gdiplus.GdipDisposeImage.argtypes = [ctypes.c_void_p]
            _GDIPLUS.append(gdiplus)
        gdiplus = _GDIPLUS[0]
        ole32, kernel32 = ctypes.WinDLL("ole32"), ctypes.WinDLL("kernel32")
        ole32.CreateStreamOnHGlobal.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
        ole32.GetHGlobalFromStream.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        kernel32.GlobalSize.argtypes, kernel32.GlobalSize.restype = [ctypes.c_void_p], ctypes.c_size_t
        kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [ctypes.c_void_p], ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]

        image, stream, memory = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        if gdiplus.GdipCreateBitmapFromScan0(width, height, width * 4, 0x00022009, pixels, ctypes.byref(image)) != 0:  # 32bppRGB
            return None
        try:
            if ole32.CreateStreamOnHGlobal(None, 1, ctypes.byref(stream)) != 0:
                return None
            try:
                level = ctypes.c_ulong(quality)
                params = _Params(1, (_Param * 1)(_Param(_Guid("1d5be4b5-fa4a-452d-9cdd-5db35105e7eb"), 1, 4,  # quality, a long
                                                       ctypes.cast(ctypes.byref(level), ctypes.c_void_p))))
                jpeg = _Guid("557cf401-1a04-11d3-9a73-0000f81ef32e")
                if gdiplus.GdipSaveImageToStream(image, stream, ctypes.byref(jpeg), ctypes.byref(params)) != 0:
                    return None
                if ole32.GetHGlobalFromStream(stream, ctypes.byref(memory)) != 0:
                    return None
                size = kernel32.GlobalSize(memory)
                start = kernel32.GlobalLock(memory)
                try:
                    data = ctypes.string_at(start, size)
                finally:
                    kernel32.GlobalUnlock(memory)
                return data if data.startswith(bytes((0xFF, 0xD8))) else None
            finally:
                table = ctypes.cast(stream, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(stream)  # IStream::Release
        finally:
            gdiplus.GdipDisposeImage(image)
    except (OSError, AttributeError, ValueError):
        return None


def screenshot_png(hwnd, max_width=1280):
    """PNG of the window's area of the screen, after bringing it to the front."""
    with jarvis_hidden():
        return _screenshot(hwnd, max_width)


def _screenshot(hwnd, max_width):
    bring_to_front(hwnd)
    time.sleep(0.3)
    left, top, width, height = visible_rect(hwnd)
    scale = min(1.0, max_width / width)
    out_w, out_h = max(1, int(width * scale)), max(1, int(height * scale))

    screen = user32.GetDC(None)
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, out_w, out_h)
    old = gdi32.SelectObject(memory, bitmap)
    try:
        gdi32.SetStretchBltMode(memory, 4)                       # HALFTONE: smooth downscaling
        gdi32.StretchBlt(memory, 0, 0, out_w, out_h, screen, left, top, width, height, 0x00CC0020 | 0x40000000)
        header = struct.pack("<IiiHHIIiiII", 40, out_w, -out_h, 1, 32, 0, 0, 0, 0, 0, 0)
        info = ctypes.create_string_buffer(header + b"\x00" * 16)
        pixels = ctypes.create_string_buffer(out_w * out_h * 4)
        gdi32.GetDIBits(memory, bitmap, 0, out_h, pixels, info, 0)
    finally:
        gdi32.SelectObject(memory, old)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)

    data = pixels.raw
    blank = data == data[:4] * (len(data) // 4)
    # A JPEG is several times smaller than a PNG, so it uploads and is read faster; text stays sharp at this quality.
    jpeg = None if blank else _jpeg(pixels, out_w, out_h)
    if jpeg:
        return jpeg, blank
    raw = bytearray()
    stride = out_w * 4
    for y in range(out_h):
        row = data[y * stride:(y + 1) * stride]
        rgb = bytearray(out_w * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = row[2::4], row[1::4], row[0::4]
        raw += b"\x00" + rgb

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", out_w, out_h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))
    return png, blank
