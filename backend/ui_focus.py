"""Is there a text box here? Asks Windows UI Automation (built into Windows, called with plain ctypes) what is at a
point on screen, or what has the keyboard focus, without clicking anything. Every answer is True, False, or None
when Windows couldn't say, so callers carry on as before when it can't help."""
import ctypes
import re
import threading

ole32 = ctypes.OleDLL("ole32")

EDIT, DOCUMENT, PANE, HAS_FOCUS = 50004, 50030, 50033, 30008
# Things a click would set off: never clicked while looking for a text box.
CONTROLS = {50000, 50002, 50003, 50005, 50011, 50013, 50019, 50031, 50015, 50024}  # button, checkbox, combo box,
# link, menu item, radio button, tab, split button, slider, tree item
# Never a text box, even with a value that can be changed: a file or folder in File Explorer has one (its name, for
# renaming), and typing there jumps to a file by its letters, then Enter opens it.
NOT_TEXT = (CONTROLS - {50003}) | {50007, 50029}  # the controls above (not a combo box), list item, data item
NAME, VALUE_PATTERN, READ_ONLY, PASSWORD = 30005, 30043, 30046, 30019
# A part of a web page made into a box without saying so (YouTube's comments) is only a group to Windows. It can be typed in when it takes the
# keyboard and its text can be edited: the same marks on every site, in every language.
GROUPS, TEXT_EDIT, TAKES_KEYS = {50026, 50025}, 30149, 30009
VT_BOOL, VT_BSTR = 11, 8
CULTURE = 30015  # the language of a thing, as Windows numbers them: a page says which one it's in
# What a box says about itself in no language: its role on a page, the name its makers gave it in the code, and the part of the page it's in.
CODE_NAME, CLASS_NAME, ARIA_ROLE, LANDMARK, SEARCH_PART = 30011, 30012, 30101, 30157, 80004


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, text):
        super().__init__()
        ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(self))


class VARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("val", ctypes.c_longlong), ("extra", ctypes.c_void_p)]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


CLSID_CUIAutomation = "{ff48dba4-60ef-4201-aa87-54103eef594e}"
IID_IUIAutomation = "{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}"
CLSID_CUIAutomation8, IID_IUIAutomation2 = "{e22ad333-b25f-460c-83d0-0581107395c9}", "{34723aff-0c9d-49d0-9896-7ab52df8cd8a}"
# How long Windows waits for an app to answer one question, in milliseconds. By itself it's 20 s: with a frozen app in front, one look at
# it took 74 s, the next 137 s, and the task was over. More than the 2 s a press may take (ui_tree.PRESS_WAIT), so that one isn't cut short.
ANSWER_LIMIT = 3000
LOCAL = threading.local()


def _method(ptr, index, *types):
    table = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[index])


def _release(ptr):
    if ptr:
        _method(ptr, 2)(ptr)


def _automation():
    """One UI Automation object per thread."""
    auto = getattr(LOCAL, "auto", None)
    if auto is None:
        ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED; an "already initialised" result is fine
        auto = ctypes.c_void_p()
        try:
            ole32.CoCreateInstance(ctypes.byref(GUID(CLSID_CUIAutomation8)), None, 1,
                                   ctypes.byref(GUID(IID_IUIAutomation2)), ctypes.byref(auto))
            _method(auto, 63, ctypes.c_ulong)(auto, ANSWER_LIMIT)  # put_TransactionTimeout
        except OSError:  # Windows 7: without the limit
            auto = ctypes.c_void_p()
            ole32.CoCreateInstance(ctypes.byref(GUID(CLSID_CUIAutomation)), None, 1,
                                   ctypes.byref(GUID(IID_IUIAutomation)), ctypes.byref(auto))
        LOCAL.auto = auto
    return auto


def _flag(element, prop):
    value = VARIANT()
    _method(element, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(element, prop, ctypes.byref(value))
    return value.vt == VT_BOOL and value.val & 0xFFFF == 0xFFFF


def _says(element, prop):
    """What a thing says for this property: words, a number, or None, also when it knows nothing of it."""
    value = VARIANT()
    try:
        _method(element, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(element, prop, ctypes.byref(value))
    except OSError:
        return None
    try:
        if value.vt == VT_BSTR:
            return ctypes.wstring_at(ctypes.c_void_p(value.val)) if value.val else ""
        return value.val & 0xFFFFFFFF if value.vt == 3 else None  # VT_I4
    finally:
        if value.vt == VT_BSTR and value.val:
            ctypes.WinDLL("oleaut32").SysFreeString(ctypes.c_void_p(value.val))


def _searches(element):
    """Whether a box says by itself, in no language, that it's made for searching: its role on the page, "search" in the name its makers gave it in the code, or the page's
    search part around it. A browser's own address bar counts too: Enter there goes to a page."""
    if str(_says(element, ARIA_ROLE) or "").casefold() in ("searchbox", "search") or CODE_SEARCH.search(str(_says(element, CODE_NAME) or "")) \
            or str(_says(element, CLASS_NAME) or "").startswith("OmniboxView"):
        return True
    around, found = None, False
    try:
        around = _parent(element)
        for _ in range(SEARCH_DEPTH):
            if not around or found:
                break
            found = _says(around, LANDMARK) == SEARCH_PART
            if not found:
                further = _parent(around)
                _release(around)
                around = further
    except OSError:
        pass  # nothing further up
    finally:
        _release(around)
    return found


SEARCH_DEPTH = 6  # things around a box that are looked at for the page's search part
CODE_SEARCH = re.compile(r"(?<![A-Za-z])(?i:search)|(?<=[a-z])Search")  # "search-input", "mainSearchBox"; not "research_notes"


def _kind(element):
    kind = ctypes.c_int()
    _method(element, 21, ctypes.POINTER(ctypes.c_int))(element, ctypes.byref(kind))
    return kind.value


def _takes_text(element):
    """True for a box you can type in (an edit control, or a value that can be changed), False for something whose
    value is read-only (a web page itself), None when it can't be told (Word's page, an app's own canvas)."""
    kind = _kind(element)
    if kind == EDIT:
        return True
    if kind in NOT_TEXT:
        return False
    if kind in GROUPS and _flag(element, TEXT_EDIT) and _flag(element, TAKES_KEYS):
        return True
    if _flag(element, VALUE_PATTERN):
        return not _flag(element, READ_ONLY)
    return None


def _parent(element):
    walker, parent = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        _method(_automation(), 14, ctypes.POINTER(ctypes.c_void_p))(_automation(), ctypes.byref(walker))
        _method(walker, 3, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(walker, element, ctypes.byref(parent))
    finally:
        _release(walker)
    return parent


def _focused(auto, out):
    """Puts the thing with the keyboard focus in out. An app that draws its page in another window (WhatsApp) only says
    "somewhere in my window": the page is then asked which of its boxes has the cursor. Without that, every box there
    read as "no cursor", and Enter in WhatsApp's search box asked as if it sent a message."""
    _method(auto, 8, ctypes.POINTER(ctypes.c_void_p))(auto, ctypes.byref(out))
    if not out or _kind(out) != PANE:
        return
    import ui_tree
    page = ui_tree.web_part(ctypes.WinDLL("user32").GetForegroundWindow())
    if not page:
        return
    root, condition, found = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    value = VARIANT()
    value.vt, value.val = VT_BOOL, 0xFFFF
    try:
        _method(auto, 6, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(auto, page, ctypes.byref(root))  # ElementFromHandle
        if not root:
            return
        _method(auto, 23, ctypes.c_int, VARIANT, ctypes.POINTER(ctypes.c_void_p))(
            auto, HAS_FOCUS, value, ctypes.byref(condition))  # CreatePropertyCondition
        _method(root, 6, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
            root, 4, condition, ctypes.byref(found))  # FindAll, descendants
        count, inner = ctypes.c_int(), ctypes.c_void_p()
        if found:
            _method(found, 3, ctypes.POINTER(ctypes.c_int))(found, ctypes.byref(count))
        if count.value:  # the page itself can say it has the focus too: the innermost, listed last, is the box
            _method(found, 4, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(found, count.value - 1, ctypes.byref(inner))
        if inner:
            _release(out)
            out.value = inner.value
    except OSError:
        pass  # the page can't say: what Windows said stands
    finally:
        for ptr in (found, condition, root):
            _release(ptr)


def _ask(get):
    element = ctypes.c_void_p()
    try:
        get(_automation(), element)
        return _takes_text(element) if element else None
    except OSError:
        return None
    finally:
        _release(element)


def what_is_at(x, y):
    """At screen pixel (x, y): "text" (a text box, or text inside one), "control" (a button, link, menu item...:
    clicking it would do something), "other" (page background, a label), or None if Windows can't say."""
    element = ctypes.c_void_p()
    try:
        _method(_automation(), 7, POINT, ctypes.POINTER(ctypes.c_void_p))(
            _automation(), POINT(int(x), int(y)), ctypes.byref(element))
        if not element:
            return None
        if _kind(element) in CONTROLS:
            return "control"
        for _ in range(3):  # the text inside a box, then the box itself
            if not element:
                break
            if _takes_text(element):
                return "text"
            if _kind(element) in CONTROLS:
                return "control"
            parent = _parent(element)
            _release(element)
            element = parent
        return "other"
    except OSError:
        return None
    finally:
        _release(element)


def focus_in_text_box():
    """True if the keyboard focus is in a text box, False if it isn't, None if Windows can't say."""
    return _ask(_focused)


def focus_is_password():
    """True if the keyboard focus is in a box Windows marks as a password field (any app: Win32, WPF, UWP and
    browser password inputs all set it), False if not, None if Windows can't say."""
    element = ctypes.c_void_p()
    try:
        _focused(_automation(), element)
        return _flag(element, PASSWORD) if element else None
    except OSError:
        return None
    finally:
        _release(element)
