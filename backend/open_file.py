"""Where the file is that an app has open, when only its name shows in the window's title: from the words the app was started with, else from Windows' own list of files opened lately.
No app is asked, so it works in any of them. About 2 ms."""
import ctypes
import os
import re
import struct
from ctypes import wintypes

import desktop_keys

COMMAND_LINE = 60  # ProcessCommandLineInformation: Windows 8.1 and later
SPLITS = re.compile(r"\s+[-\u2013\u2014|]\s+")  # "plan.png - Paint"
LINKS_READ = 5  # the newest links with that name that are looked into
HEADER, HAS_IDS, HAS_PLACE = 76, 1, 2  # a link's fixed first part, and its two flags that matter here


def named(title):
    """The file's name in a window's title, without its ending and the marks for unsaved work: "*plan.png - Paint" -> "plan"."""
    return os.path.splitext(SPLITS.split(" ".join(str(title or "").split()).strip("*\u25cf\u2022 "))[0].strip("*\u25cf\u2022 "))[0].casefold()


def started_with(hwnd):
    """The words the window's program was started with, "" when Windows doesn't say."""
    pid = wintypes.DWORD()
    desktop_keys.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = desktop_keys.kernel32.OpenProcess(desktop_keys.PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        size, ask = wintypes.ULONG(), ctypes.WinDLL("ntdll").NtQueryInformationProcess
        ask.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG)]
        ask(handle, COMMAND_LINE, None, 0, ctypes.byref(size))
        if not 0 < size.value < 100_000:
            return ""
        held = ctypes.create_string_buffer(size.value)
        if ask(handle, COMMAND_LINE, held, size.value, ctypes.byref(size)):
            return ""
        length = struct.unpack_from("<H", held.raw)[0]  # a UNICODE_STRING: its length, then where its letters are, right after it in the same memory
        at = ctypes.cast(held, ctypes.POINTER(ctypes.c_void_p))[1] - ctypes.addressof(held)
        return held.raw[at:at + length].decode("utf-16-le", "replace") if 0 < at <= size.value - length else ""
    finally:
        desktop_keys.kernel32.CloseHandle(handle)


def paths_in(words):
    """The whole paths in a command line, the program's own left out: in quotation marks, or up to the next space."""
    found = [quoted or bare for quoted, bare in re.findall(r'"([^"]+)"|(\S+)', str(words or ""))]
    return [one for one in found[1:] if re.match(r"[A-Za-z]:[\\/]|\\\\", one)] + re.findall(r"(?<=\s)[A-Za-z]:\\[^\"<>|?*]+$", str(words or ""))


def goes_to(link):
    """The path of the file a Windows shortcut leads to, read from the shortcut itself; "" for one that leads elsewhere (a site, a phone)."""
    with open(link, "rb") as opened:
        raw = opened.read(20_000)
    flags = struct.unpack_from("<I", raw, 20)[0]
    at = HEADER + (2 + struct.unpack_from("<H", raw, HEADER)[0] if flags & HAS_IDS else 0)
    if not flags & HAS_PLACE:
        return ""
    size, header, kind, _, base, _, rest = struct.unpack_from("<7I", raw, at)
    if not kind & 1 or not base:
        return ""
    wide = struct.unpack_from("<2I", raw, at + 28) if header >= 0x24 else None

    def words(start, letters):
        part = raw[at + start:at + size]
        if letters == 2:
            return part[:next((n for n in range(0, len(part), 2) if part[n:n + 2] == b"\0\0"), len(part))].decode("utf-16-le", "replace")
        return part.split(b"\0")[0].decode("mbcs" if os.name == "nt" else "latin-1", "replace")
    return words(wide[0], 2) + words(wide[1], 2) if wide and all(wide) else words(base, 1) + (words(rest, 1) if rest else "")


def lately(name, folder=None):
    """The file with this name, without its ending, that was opened last and is still there."""
    folder = folder or os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent")
    if not name or not os.path.isdir(folder):
        return ""
    with os.scandir(folder) as entries:  # the link is called "plan.png.lnk", or "plan.lnk" where endings are hidden
        links = [(one.stat().st_mtime, one.path) for one in entries if one.name.casefold().endswith(".lnk") and name in (
            one.name[:-4].casefold(), os.path.splitext(one.name[:-4])[0].casefold())]
    for _, link in sorted(links, reverse=True)[:LINKS_READ]:
        try:
            path = goes_to(link)
        except (OSError, struct.error):
            continue
        if named(os.path.basename(path)) == name and os.path.isfile(path):
            return path
    return ""


def behind(hwnd):
    """The whole path of the file whose name this window's title shows, "" when nothing tells."""
    name = named(desktop_keys.title(hwnd)) if hwnd else ""
    if not name:
        return ""
    return next((path for path in paths_in(started_with(hwnd)) if named(os.path.basename(path)) == name and os.path.isfile(path)), "") or lately(name)
