"""Several open windows at once: a picture of each one, also of those behind others, on one numbered sheet with the words it shows, so windows that are called the same can be told apart;
and windows put where somebody wants them on the screen (a half, a corner, all of it). Real: six order sheets were open, each titled "Order sheet", and there was no way to get to any."""
import ctypes
import re
import struct
import time
from ctypes import byref, c_int, c_void_p, wintypes

import desktop_apps
import marks
import read_screen
import ui_tree

user32, gdi32 = desktop_apps.user32, read_screen.gdi32
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
user32.IsHungAppWindow.argtypes = [wintypes.HWND]
user32.MonitorFromWindow.argtypes, user32.MonitorFromWindow.restype = [wintypes.HWND, wintypes.DWORD], wintypes.HANDLE
user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, c_void_p]
gdi32.StretchDIBits.argtypes = [c_void_p] + [c_int] * 8 + [c_void_p, c_void_p, wintypes.UINT, wintypes.DWORD]
gdi32.SetStretchBltMode.argtypes = [c_void_p, c_int]

MOST = 12  # windows on one sheet
SHEET, GAP = 1200, 8  # pixels across the sheet, and between two pictures
WORDS, WORDS_WAIT = 220, 0.3  # characters of what each window says, and seconds one may take to tell them
BEHIND = 0.15  # seconds after a window that gives no picture of itself was brought up, before it's taken off the screen
BACK = (43, 43, 43)
# Where a window can be put: left, top, width and height as parts of the screen without the taskbar.
AREAS = {"left half": (0, 0, 1 / 2, 1), "right half": (1 / 2, 0, 1 / 2, 1), "top half": (0, 0, 1, 1 / 2), "bottom half": (0, 1 / 2, 1, 1 / 2),
         "top left": (0, 0, 1 / 2, 1 / 2), "top right": (1 / 2, 0, 1 / 2, 1 / 2), "bottom left": (0, 1 / 2, 1 / 2, 1 / 2), "bottom right": (1 / 2, 1 / 2, 1 / 2, 1 / 2),
         "left third": (0, 0, 1 / 3, 1), "middle third": (1 / 3, 0, 1 / 3, 1), "right third": (2 / 3, 0, 1 / 3, 1), "middle": (1 / 6, 1 / 10, 2 / 3, 4 / 5)}
WHOLE, AWAY = "whole screen", "minimized"
WHERE = [*AREAS, WHOLE, AWAY]
NEAR = 40  # pixels: a window that ends up this close to its place is in it (a terminal's size goes by whole letters)


def header(width, height):
    return ctypes.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0) + b"\x00" * 16)


def empty(pixels, width, height):
    """Nothing drawn in it: one colour all over the middle. A window that was behind others from the start can give its title bar and no more."""
    view, inside = memoryview(pixels).cast("I"), slice(width // 10, max(width // 10 + 1, width * 9 // 10))
    rows = [view[y * width:(y + 1) * width][inside].tobytes() for y in range(height // 4, max(height // 4 + 1, height * 9 // 10), max(1, height // 40))]
    return not rows or all(row == rows[0][:4] * (len(row) // 4) for row in rows)


GIVES_PICTURE = 300  # ms: an app that doesn't answer gives no picture of itself either, and Windows would wait for it forever


def shot(hwnd):
    """(pixels, width, height) of a window as it is, behind others too: blue, green, red and one more byte each. None when it gives none. About 20 ms."""
    rect = desktop_apps.RECT()
    if user32.IsIconic(hwnd) or user32.IsHungAppWindow(hwnd) or not user32.GetWindowRect(hwnd, byref(rect)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if not (0 < width <= 8192 and 0 < height <= 8192):
        return None
    screen, bits = user32.GetDC(None), c_void_p()
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateDIBSection(screen, header(width, height), 0, byref(bits), None, 0)
    old = gdi32.SelectObject(memory, bitmap) if bitmap else None
    try:
        if not bitmap or not desktop_apps.keys.answers(hwnd, GIVES_PICTURE) or not user32.PrintWindow(hwnd, memory, 2):  # 2: with what the graphics card drew, as browsers and new apps are
            return None
        gdi32.GdiFlush()
        pixels = ctypes.string_at(bits, width * height * 4)
    finally:
        if bitmap:
            gdi32.SelectObject(memory, old)
            gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)
    return None if empty(pixels, width, height) else (pixels, width, height)


def off_screen(hwnd, bring_up):
    """The same for one that gives no picture of itself: brought in front and taken off the screen."""
    if user32.IsIconic(hwnd) or not bring_up(hwnd):
        return None
    time.sleep(BEHIND)
    try:
        left, top, width, height = desktop_apps.visible_rect(hwnd)
        return read_screen.grab(left, top, width, height), width, height
    except (OSError, ValueError):
        return None


def layout(sizes, across=SHEET):
    """Where each picture goes: ((width, height) of the sheet, [(left, top, width, height), ...]). In rows of the same number, each as big as fits."""
    columns = next(n for n in range(1, len(sizes) + 1) if n * n >= len(sizes) or n == 3 and len(sizes) <= 9)
    wide = (across - GAP * (columns + 1)) // columns
    high = min(wide, max((height * min(1, wide / width) for width, height in sizes), default=wide))
    rows, places = -(-len(sizes) // columns), []
    for n, (width, height) in enumerate(sizes):
        by = min(1, wide / width, high / height)
        places.append((GAP + n % columns * (wide + GAP), GAP + n // columns * (int(high) + GAP), max(1, int(width * by)), max(1, int(height * by))))
    return (across, GAP + rows * (int(high) + GAP)), places


def sheet(shots, numbers):
    """One picture (PNG) of several windows, each with its number in its corner; None when it can't be made."""
    (across, down), places = layout([(width, height) for _, width, height in shots])
    screen, bits = user32.GetDC(None), c_void_p()
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateDIBSection(screen, header(across, down), 0, byref(bits), None, 0)
    old = gdi32.SelectObject(memory, bitmap) if bitmap else None
    try:
        if not bitmap:
            return None
        gdi32.SetStretchBltMode(memory, 4)  # smooth
        for (pixels, width, height), (left, top, wide, high) in zip(shots, places):
            gdi32.StretchDIBits(memory, left, top, wide, high, 0, 0, width, height, pixels, header(width, height), 0, 0x00CC0020)
        gdi32.GdiFlush()
        drawn = ctypes.string_at(bits, across * down * 4)
    finally:
        if bitmap:
            gdi32.SelectObject(memory, old)
            gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)
    return painted(drawn, across, down, places, numbers)


def painted(drawn, across, down, places, numbers):
    rgb = bytearray(across * down * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = drawn[2::4], drawn[1::4], drawn[0::4]
    for (left, top, _, _), number in zip(places, numbers):
        marks._label(rgb, across, down, left, top, str(number))
    return marks.encode(across, down, rgb)


def without_edge(hwnd, width, height):
    """(left, top, width, height) of what can be seen of a window in its picture of this size: Windows keeps a see-through edge around it."""
    rect, inside = desktop_apps.RECT(), desktop_apps.visible_rect(hwnd)
    user32.GetWindowRect(hwnd, byref(rect))
    left, top = (max(0, inside[0] - rect.left), max(0, inside[1] - rect.top)) if (width, height) != (inside[2], inside[3]) else (0, 0)
    wide, high = min(inside[2], width - left), min(inside[3], height - top)
    return (left, top, wide, high) if wide > 0 and high > 0 else (0, 0, width, height)


def one_picture(hwnd, taken, across):
    """A PNG of one window, at most `across` pixels wide, from shot(): without the see-through edge Windows keeps around it, so that places in it are the same as in the frames. None when it can't be made."""
    pixels, width, height = taken
    left, top, wide, high = without_edge(hwnd, width, height)
    by = min(1, across / wide)
    out_wide, out_high = max(1, int(wide * by)), max(1, int(high * by))
    screen, bits = user32.GetDC(None), c_void_p()
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateDIBSection(screen, header(out_wide, out_high), 0, byref(bits), None, 0)
    old = gdi32.SelectObject(memory, bitmap) if bitmap else None
    try:
        if not bitmap:
            return None
        gdi32.SetStretchBltMode(memory, 4)  # smooth
        rows = pixels[top * width * 4:(top + high) * width * 4]  # cut here: Windows doesn't always count the rows of such a picture from the top
        gdi32.StretchDIBits(memory, 0, 0, out_wide, out_high, left, 0, wide, high, rows, header(width, high), 0, 0x00CC0020)
        gdi32.GdiFlush()
        drawn = ctypes.string_at(bits, out_wide * out_high * 4)
    finally:
        if bitmap:
            gdi32.SelectObject(memory, old)
            gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)
    rgb = bytearray(out_wide * out_high * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = drawn[2::4], drawn[1::4], drawn[0::4]
    return marks.encode(out_wide, out_high, rgb)


def words(hwnd, taken):
    """What a window says, its beginning: from the app itself, or read off its picture when that tells nothing. Real: six sheets that a page only draws each "said" the one sign that
    stands for a picture in a text, which counted as words: which was which was told of none."""
    text = "" if user32.IsHungAppWindow(hwnd) else ui_tree.document_text(hwnd, WORDS, wait=WORDS_WAIT).replace("\ufffc", " ")
    return " ".join((text if re.search(r"\w", text) or not taken else drawn(taken)).split())[:WORDS]


def drawn(taken):
    """What's read off a window's picture, a row at a time."""
    return "; ".join(read_screen.in_rows(read_screen.READER.start(*taken).wait(read_screen.READ_MOST) or []))


def look_at(windows, bring_up):
    """What several windows show: [(hwnd, its words, its picture or None), ...]."""
    told = []
    for hwnd in windows[:MOST]:
        try:
            taken = shot(hwnd)
        except (OSError, AttributeError, ValueError):
            taken = None
        told.append([hwnd, "", taken])
    for one in told:
        if not one[2]:
            one[2] = off_screen(one[0], bring_up)
        try:
            one[1] = words(one[0], one[2])
        except (OSError, AttributeError, ValueError):
            pass  # its picture is there
    said = [words for _, words, _ in told]
    for one in told:
        if one[1] and one[2] and said.count(one[1]) > 1:  # it begins like another one, as sheets with one heading do: that tells none of them apart, and what's drawn in it may
            try:
                one[1] = " ".join(f"{one[1][:WORDS // 3]} \u2026 {drawn(one[2])}".split())[:2 * WORDS]
            except (OSError, AttributeError, ValueError):
                pass
    return [tuple(one) for one in told]


class MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", desktop_apps.RECT), ("rcWork", desktop_apps.RECT), ("dwFlags", wintypes.DWORD)]


def room(hwnd):
    """(left, top, width, height) of the screen this window is on, without the taskbar."""
    info = MonitorInfo()
    info.cbSize = ctypes.sizeof(info)
    if not user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), byref(info)):
        raise OSError("this screen can't be measured")
    work = info.rcWork
    return work.left, work.top, work.right - work.left, work.bottom - work.top


def seen(hwnd):
    """(left, top, right, bottom) of what's seen of a window, without the see-through edge Windows keeps around it to be pulled by."""
    rect = desktop_apps.RECT()
    if desktop_apps.dwmapi.DwmGetWindowAttribute(hwnd, 9, byref(rect), ctypes.sizeof(rect)) or rect.right <= rect.left:
        user32.GetWindowRect(hwnd, byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def area_of(where, screen):
    """An area's (left, top, right, bottom) in pixels: two halves next to each other share an edge, also on a screen of 1707."""
    left, top, width, height = screen
    x, y, wide, high = AREAS[where]
    return left + round(width * x), top + round(height * y), left + round(width * (x + wide)), top + round(height * (y + high))


def put(hwnd, where):
    """Puts a window there at once, without Windows' own question which one goes beside it. "" when it's there, else what it did instead. A few ms."""
    if not desktop_apps.keys.answers(hwnd):
        raise OSError("its app isn't answering")
    if where == AWAY:
        user32.ShowWindow(hwnd, 6)
        return ""
    if where == WHOLE:
        user32.ShowWindow(hwnd, 3)
        return ""
    if user32.IsZoomed(hwnd) or user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    want = area_of(where, room(hwnd))
    edge = (0, 0, 0, 0)
    for _ in range(3):  # its see-through edge is only known once it's no longer over the whole screen
        left, top, right, bottom = (w + e for w, e in zip(want, edge))
        if not user32.SetWindowPos(hwnd, 0, left, top, right - left, bottom - top, 0x0014):
            raise OSError("Windows wouldn't move it")
        rect, now = desktop_apps.RECT(), seen(hwnd)
        user32.GetWindowRect(hwnd, byref(rect))
        whole = rect.left, rect.top, rect.right, rect.bottom
        new = tuple(a - b if abs(a - b) <= 20 else 0 for a, b in zip(whole, now))
        if new == edge:
            break
        edge = new
    if all(abs(a - b) <= NEAR for a, b in zip(now, want)):
        return ""
    return f"it won't be made that size: it's {now[2] - now[0]} x {now[3] - now[1]} pixels, and there it would be {want[2] - want[0]} x {want[3] - want[1]}"
