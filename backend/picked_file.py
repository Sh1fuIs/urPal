"""What File Explorer knows about the file that's selected in a window: its type, size, a picture's dimensions, a song's
length. Asked straight from File Explorer (a few ms), so nothing has to be opened to find out."""
import ctypes
import re
import threading

from ui_focus import GUID, VARIANT, _method, _release, ole32

oleaut32 = ctypes.windll.oleaut32
oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
CLSID_WINDOWS = "{9ba05972-f6a8-11cf-a442-00a0c90a8f39}"  # ShellWindows: the open File Explorer windows
IID_DISPATCH = "{00020400-0000-0000-c000-000000000046}"
WAIT = 0.3       # seconds; a folder on a slow network drive isn't waited for
INVISIBLE = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")  # "‎400 x 300‏" comes wrapped in these


class DISPPARAMS(ctypes.Structure):
    _fields_ = [("args", ctypes.POINTER(VARIANT)), ("names", ctypes.c_void_p), ("count", ctypes.c_uint),
                ("named", ctypes.c_uint)]


def _ask(thing, name, *args):
    """thing.name(*args) of a Windows scripting object: a number, text, another such object (release it), or None."""
    none, number = GUID("{00000000-0000-0000-0000-000000000000}"), ctypes.c_long()
    _method(thing, 5, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p), ctypes.c_uint, ctypes.c_ulong, ctypes.c_void_p)(
        thing, ctypes.byref(none), ctypes.byref(ctypes.c_wchar_p(name)), 1, 0, ctypes.byref(number))  # GetIDsOfNames
    values = (VARIANT * max(1, len(args)))()
    for at, arg in enumerate(reversed(args)):
        values[at].vt, values[at].val = (3, arg) if isinstance(arg, int) else (9, arg.value)  # a number or an object
    params, result = DISPPARAMS(values, None, len(args), 0), VARIANT()
    _method(thing, 6, ctypes.c_long, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ushort, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p)(thing, number.value, ctypes.byref(none), 0, 3, ctypes.byref(params),
                                              ctypes.byref(result), None, None)  # Invoke: a method or a property
    if result.vt == 8:
        text = ctypes.wstring_at(ctypes.c_void_p(result.val)) if result.val else ""
        oleaut32.SysFreeString(ctypes.c_void_p(result.val))
        return text
    if result.vt == 9:
        return ctypes.c_void_p(result.val) if result.val else None
    if result.vt == 11:
        return bool(result.val & 0xFFFF)
    return result.val & 0xFFFFFFFF if result.vt in (3, 19, 20, 21) else None  # a window handle comes as a 64-bit number


def _read(hwnd, title):
    held = []

    def ask(thing, name, *args):
        value = _ask(thing, name, *args)
        if isinstance(value, ctypes.c_void_p):
            held.append(value)
        return value
    ole32.CoInitializeEx(None, 2)
    try:
        windows = ctypes.c_void_p()
        ole32.CoCreateInstance(ctypes.byref(GUID(CLSID_WINDOWS)), None, 4 | 1, ctypes.byref(GUID(IID_DISPATCH)),
                               ctypes.byref(windows))
        held.append(windows)
        for index in range(ask(windows, "Count") or 0):
            try:
                window = ask(windows, "Item", index)
                if not window or ask(window, "HWND") != hwnd & 0xFFFFFFFF:
                    continue
                view = ask(window, "Document")
                folder = ask(view, "Folder")
                if not title.startswith(ask(folder, "Title") or "\0"):
                    continue  # another tab of the same window
                path = ask(ask(folder, "Self"), "Path") or ""
                picked = ask(view, "SelectedItems")
                count = ask(picked, "Count") or 0
                if count != 1:
                    return f"{count} things" if count else "", path
                item = ask(picked, "Item", 0)
                name = ask(item, "Name") or ""
                if ask(item, "IsFolder"):
                    return f'folder "{name}"', path  # its details mean counting everything in it: slow
                about = INVISIBLE.sub("", ask(folder, "GetDetailsOf", item, -1) or "")
                return f'"{name}"' + "".join("; " + " ".join(line.split()) for line in about.splitlines() if line.strip())[:300], path
            except OSError:
                continue  # not a folder window (or one just closing)
        return "", ""
    finally:
        for thing in reversed(held):
            _release(thing)
        ole32.CoUninitialize()


def selected(hwnd, title):
    """What's selected there: the first half of look()."""
    return look(hwnd, title)[0]


def look(hwnd, title):
    """(what's selected, the folder's path) in the File Explorer window hwnd: '"shapes.png"; Item type: PNG File; Dimensions: 400 x 300; Size: 1.15 KB' for
    one file, "2 things" for more, "" for none or if Windows doesn't say in time."""
    box = []

    def go():
        try:
            box.append(_read(hwnd, title))
        except (OSError, ValueError, TypeError, ctypes.ArgumentError):
            pass
    helper = threading.Thread(target=go, daemon=True, name="urPal selected file")
    helper.start()
    helper.join(WAIT)
    return box[0] if box else ("", "")
