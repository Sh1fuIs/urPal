"""The Windows file window ("Open", "File Upload") that a site or app shows after its attach, upload, photo or video
button is clicked. urPal puts the file's full path in its File name box and presses Open by sending window messages
straight to it, so it works in every app that uses the standard Windows file window, without urPal taking the
keyboard focus or typing anything."""
import ctypes
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

WM_SETTEXT, WM_GETTEXT, WM_GETTEXTLENGTH, WM_COMMAND, WM_CLOSE = 0x000C, 0x000D, 0x000E, 0x0111, 0x0010
SMTO_ABORTIFHUNG = 0x0002
IDOK = 1
SAVE_NAME_BOX = 1001  # ...and in a Save window
FILE_NAME_BOX = 1148  # the File name box's id in every Windows Open dialog, old style and new
GW_OWNER = 4
DIALOG = "#32770"
CLOSE_WAIT = 8  # seconds for the window to close after Open (a big file on a slow disk takes a moment)

ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]
user32.EnumChildWindows.argtypes = [wintypes.HWND, ENUM, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetDlgCtrlID.argtypes = [wintypes.HWND]
user32.GetDlgItem.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetDlgItem.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, ctypes.c_uint]
user32.GetWindow.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
user32.GetAncestor.restype = wintypes.HWND
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM,
                                       ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = wintypes.LPARAM

NO_PICKER = ("No Windows file window is open, so nothing was attached. First click the site's or app's attach, upload, "
             "photo or video button (with click_in_window: a chrome_click often can't open it), check the screenshot "
             "shows the file window, then call attach_file again.")


def class_name(hwnd):
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buffer, 256)
    return buffer.value


def send(hwnd, message, wparam=0, lparam=0):
    """SendMessage that gives up on a window that has stopped responding instead of hanging urPal."""
    out = ctypes.c_size_t()
    if not user32.SendMessageTimeoutW(hwnd, message, wparam, lparam, SMTO_ABORTIFHUNG, 2000, ctypes.byref(out)):
        raise OSError("the window isn't responding")
    return out.value


def text(hwnd):
    size = send(hwnd, WM_GETTEXTLENGTH)
    buffer = ctypes.create_unicode_buffer(size + 1)
    send(hwnd, WM_GETTEXT, size + 1, ctypes.addressof(buffer))
    return buffer.value


def windows(parent=None):
    found = []
    callback = ENUM(lambda hwnd, _: found.append(hwnd) or True)
    if parent:
        user32.EnumChildWindows(parent, callback, 0)  # every descendant, not only direct children
    else:
        user32.EnumWindows(callback, 0)
    return found


def save_name_box(dialog):
    """The File name box's edit control in a Save or an Open window: a Save window's has another id (the address bar's
    has the same one, so the edit has to sit in a combo box)."""
    return file_name_box(dialog) or next((child for child in windows(dialog) if user32.GetDlgCtrlID(child) == SAVE_NAME_BOX
                                          and class_name(child) == "Edit"
                                          and class_name(user32.GetAncestor(child, 1)) == "ComboBox"), None)


VIEWS = {"SHELLDLL_DefView", "DUIViewWndClassName"}  # what the files are shown in, in every one of them, old and new


def is_one(hwnd):
    """Whether a window is one of Windows' own Save or Open windows, whatever its title and its language. A box to write in inside a list has the same id in any
    old-style window, so the files have to be shown in it too."""
    return class_name(hwnd) == DIALOG and any(class_name(child) in VIEWS for child in windows(hwnd)) and bool(save_name_box(hwnd))


def folder(dialog):
    """The folder a Save or an Open window shows: its whole path, or only its name for Documents and the like; "" when
    Windows doesn't say. Read from its address bar ("Address: C:\\..."), found by its id, so in any language."""
    bar = next((c for c in windows(dialog) if user32.GetDlgCtrlID(c) == SAVE_NAME_BOX and class_name(c) == "ToolbarWindow32"), None)
    return text(bar).partition(": ")[2].strip() if bar else ""


def file_name_box(dialog):
    """The File name box's edit control, or None when the window isn't a file window."""
    for child in windows(dialog):
        if user32.GetDlgCtrlID(child) == FILE_NAME_BOX:
            if class_name(child) == "Edit":
                return child
            # The new-style dialog wraps the edit in a combo box (ComboBoxEx32 > ComboBox > Edit).
            return next((inner for inner in windows(child) if class_name(inner) == "Edit"), None)
    return None


def owner(dialog):
    return user32.GetWindow(dialog, GW_OWNER) or None


def pickers():
    """Every open file window, top-most first: [(dialog, owner window, owner's title)]."""
    found = []
    for hwnd in windows():
        if class_name(hwnd) != DIALOG or not user32.IsWindowVisible(hwnd):
            continue
        if not user32.GetDlgItem(hwnd, IDOK) or not file_name_box(hwnd):
            continue
        parent = owner(hwnd)
        try:
            title = text(parent) if parent else ""
        except OSError:
            title = ""
        found.append((hwnd, parent, title))
    return found


def find(near=""):
    """The file window to use: the one opened by the window named `near` if there is one, else the top-most."""
    found = pickers()
    near = " ".join(str(near or "").casefold().split())
    if near:
        matching = [p for p in found if near in p[2].casefold() or p[2].casefold() in near and p[2]]
        if matching:
            return matching[0]
    return found[0] if found else None


def problem_box(dialog):
    """A message the file window popped up after Open ("File not found"), as text, closing it; or ""."""
    for hwnd in windows():
        if hwnd != dialog and class_name(hwnd) == DIALOG and owner(hwnd) == dialog and user32.IsWindowVisible(hwnd):
            words = []
            for child in windows(hwnd):
                if class_name(child) == "Static":
                    try:
                        words.append(text(child).strip())
                    except OSError:
                        pass
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            return " ".join(w for w in words if w) or "Windows showed a message instead of attaching the file."
    return ""


def choose(path, near=""):
    """Put `path` in the open file window and press Open. {"ok": True, "window": title} once the window closed with
    the file chosen, otherwise {"ok": False, "error": ...}."""
    picked = find(near)
    if not picked:
        return {"ok": False, "error": NO_PICKER}
    dialog, parent, title = picked
    box = file_name_box(dialog)
    path = str(path)
    try:
        value = ctypes.create_unicode_buffer(path)
        send(box, WM_SETTEXT, 0, ctypes.addressof(value))
        if text(box) != path:
            return {"ok": False, "error": "The file window didn't take the file's path, so nothing was attached."}
    except OSError as error:
        return {"ok": False, "error": f"The file window isn't responding ({error}), so nothing was attached."}
    # Posted, not sent: if Windows answers with a message box, a sent message would wait until someone closed it.
    user32.PostMessageW(dialog, WM_COMMAND, IDOK, user32.GetDlgItem(dialog, IDOK) or 0)
    deadline = time.time() + CLOSE_WAIT
    while time.time() < deadline:
        if not user32.IsWindow(dialog) or not user32.IsWindowVisible(dialog):
            return {"ok": True, "window": title, "owner": parent}
        problem = problem_box(dialog)
        if problem:
            return {"ok": False, "error": "The file window said: " + problem[:300] + " Nothing was attached; the file "
                    "window is still open."}
        time.sleep(0.15)
    return {"ok": False, "error": "The file window is still open after pressing Open, so the file may not be attached. "
            "Look at the window to see why."}
