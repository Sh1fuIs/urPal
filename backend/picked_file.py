"""What File Explorer knows about the file that's selected in a window: its type, size, a picture's dimensions, a song's
length. Asked straight from File Explorer (a few ms), so nothing has to be opened to find out. And a folder opened in such a window in one step."""
import ctypes
import os
import re
import threading
import time

from ui_focus import GUID, VARIANT, _method, _release, ole32

oleaut32 = ctypes.windll.oleaut32
oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
oleaut32.SysAllocString.argtypes, oleaut32.SysAllocString.restype = [ctypes.c_wchar_p], ctypes.c_void_p
user32 = ctypes.WinDLL("user32")
user32.FindWindowExW.argtypes, user32.FindWindowExW.restype = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p], ctypes.c_void_p
CLSID_WINDOWS = "{9ba05972-f6a8-11cf-a442-00a0c90a8f39}"  # ShellWindows: the open File Explorer windows
IID_DISPATCH = "{00020400-0000-0000-c000-000000000046}"
IID_PROVIDER = "{6d5140c1-7436-11ce-8034-00aa006009fa}"
IID_BROWSER = "{000214e2-0000-0000-c000-000000000046}"
WAIT = 0.3       # seconds; a folder on a slow network drive isn't waited for
GO_WAIT, GO_LOOK = 2.5, 0.02  # seconds a folder gets to open (0.05 to 0.16 on this PC's own disk), and between looks
INVISIBLE = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")  # "‎400 x 300‏" comes wrapped in these


def text_app(path):
    """The name of the app Windows opens plain text files with ("Notepad", "Editor"), when path is one by its ending; else "". Under 10 ms."""
    shell = ctypes.windll.shlwapi
    ending, kind = os.path.splitext(path)[1], ctypes.c_int()

    def app(of):
        name, size = ctypes.create_unicode_buffer(260), ctypes.c_uint(260)
        return name.value if not shell.AssocQueryStringW(0, 4, of, None, name, ctypes.byref(size)) else ""  # its name as the Start menu has it
    try:
        plain = ending and not shell.AssocGetPerceivedType(ctypes.c_wchar_p(ending), ctypes.byref(kind), ctypes.byref(ctypes.c_int()), None) and kind.value == 1
        writes = app(".txt")
        return writes if plain or ending and app(ending) == writes else ""
    except (OSError, AttributeError):
        return ""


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
        values[at].vt, values[at].val = (3, arg) if isinstance(arg, int) else (8, oleaut32.SysAllocString(arg)) if isinstance(arg, str) \
            else (9, arg.value)  # a number, a text or an object
    params, result = DISPPARAMS(values, None, len(args), 0), VARIANT()
    try:
        _method(thing, 6, ctypes.c_long, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ushort, ctypes.c_void_p, ctypes.c_void_p,
                ctypes.c_void_p, ctypes.c_void_p)(thing, number.value, ctypes.byref(none), 0, 3, ctypes.byref(params),
                                                  ctypes.byref(result), None, None)  # Invoke: a method or a property
    finally:
        for value in values:
            if value.vt == 8:
                oleaut32.SysFreeString(ctypes.c_void_p(value.val))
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


def _tab(window, held):
    """Which tab of its window this folder is in, as Windows numbers it (File Explorer shows several folders in one window)."""
    provider, browser, tab = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    _method(window, 0, ctypes.c_void_p, ctypes.c_void_p)(window, ctypes.byref(GUID(IID_PROVIDER)), ctypes.byref(provider))
    held.append(provider)
    wanted = GUID(IID_BROWSER)
    _method(provider, 3, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(provider, ctypes.byref(wanted), ctypes.byref(wanted), ctypes.byref(browser))
    held.append(browser)
    _method(browser, 3, ctypes.c_void_p)(browser, ctypes.byref(tab))
    return tab.value


def same_folder(one, other):
    """Two paths of one folder, also when one leads to the other (My Documents, a folder kept in OneDrive)."""
    if os.path.normcase(os.path.normpath(one)) == os.path.normcase(os.path.normpath(other)):
        return True
    try:
        return os.path.samefile(one, other)
    except OSError:
        return False


def _go(hwnd, path, until):
    held = []

    def ask(thing, name, *args):
        value = _ask(thing, name, *args)
        if isinstance(value, ctypes.c_void_p):
            held.append(value)
        return value
    ole32.CoInitializeEx(None, 2)
    try:
        windows = ctypes.c_void_p()
        ole32.CoCreateInstance(ctypes.byref(GUID(CLSID_WINDOWS)), None, 4 | 1, ctypes.byref(GUID(IID_DISPATCH)), ctypes.byref(windows))
        held.append(windows)
        front = user32.FindWindowExW(hwnd, None, "ShellTabWindowClass", None)  # the tab in front is the first; Windows 10 has none
        for index in range(ask(windows, "Count") or 0):
            try:
                window = ask(windows, "Item", index)
                if window and ask(window, "HWND") == hwnd & 0xFFFFFFFF and (not front or _tab(window, held) == front):
                    break
            except OSError:  # one just closing
                continue
        else:
            return False
        ask(window, "Navigate", path)
        while time.time() < until:
            try:
                if same_folder(ask(ask(ask(ask(window, "Document"), "Folder"), "Self"), "Path") or "", path):
                    return True
            except OSError:  # between two folders it shows none
                pass
            time.sleep(GO_LOOK)
        return False
    finally:
        for thing in reversed(held):
            _release(thing)
        ole32.CoUninitialize()


def go(hwnd, path, wait=GO_WAIT):
    """The folder `path` opened in the tab in front of File Explorer's window hwnd, as if its path was typed in the address bar, but in one step and without the
    list of suggestions in the way. True once it's shown; the keyboard is in the list of files then. Only for a folder that's there: about any other File
    Explorer opens a message, and that is waited for."""
    box, until = [], time.time() + wait

    def work():
        try:
            box.append(_go(hwnd, path, until))
        except (OSError, ValueError, TypeError, ctypes.ArgumentError):
            pass
    helper = threading.Thread(target=work, daemon=True, name="urPal opens a folder")
    helper.start()
    helper.join(wait + WAIT)
    return bool(box and box[0])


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
