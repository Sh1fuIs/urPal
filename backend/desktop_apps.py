"""Work in any app window, and check the result instead of assuming it worked.

- list_open_windows: what's open, so the right window can be picked.
- type_into: bring a window to the front, paste text at its cursor, then read it back to confirm.
- press: press keys or shortcuts in a window that is verified to be in front.
- screenshot_png: a picture of a window, so Gemini can look at the result itself.
"""
import contextlib
import ctypes
import re
import struct
import time
import zlib

import desktop_keys as keys
import ui_tree

user32, gdi32 = keys.user32, ctypes.WinDLL("gdi32")
try:  # real pixel coordinates on scaled displays
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except (AttributeError, OSError):
    user32.SetProcessDPIAware()

from ctypes import wintypes as w
H = w.HANDLE
user32.SetWindowPos.argtypes = [H, H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
user32.GetWindowRect.argtypes = [w.HWND, ctypes.c_void_p]
user32.NotifyWinEvent.argtypes, user32.NotifyWinEvent.restype = [w.DWORD, w.HWND, w.LONG, w.LONG], None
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


def is_urpal(program):
    """One of urPal's own programs: urPal.exe, Fast urPal.exe (any name ending in urpal.exe) or the old name."""
    program = (program or "").casefold()
    return program in JARVIS or program.endswith("urpal.exe")

SKIP_TITLES = {"program manager", "pop-uphost", "windows input experience"}
# A window Windows keeps but doesn't show (a suspended Store app's frame, another desktop's window) is "cloaked".
# Those are skipped, not windows by their title: the real Settings app is called "Settings" too.
dwmapi = ctypes.WinDLL("dwmapi")
dwmapi.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD]
DWMWA_CLOAKED = 14


def cloaked(hwnd):
    value = ctypes.c_int(0)
    try:
        return dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(value), ctypes.sizeof(value)) == 0 and value.value != 0
    except OSError:
        return False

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
# The punctuation keys (US layout), and the symbols typed with shift on them: "1 2 + 1 4 4 =" works in one call.
keys.VK.update({"=": 0xBB, "-": 0xBD, ".": 0xBE, "/": 0xBF, ";": 0xBA, "'": 0xDE, "[": 0xDB, "]": 0xDD,
                "\\": 0xDC, "`": 0xC0})
# The keyboard's sound keys. Windows takes them itself, whatever window is in front.
SOUND_KEYS = {"volumemute": 0xAD, "volumedown": 0xAE, "volumeup": 0xAF, "nexttrack": 0xB0, "previoustrack": 0xB1, "mediastop": 0xB2, "playpause": 0xB3}
SOUND_NAMES = {"volup": "volumeup", "voldown": "volumedown", "audiovolumeup": "volumeup", "audiovolumedown": "volumedown", "audiovolumemute": "volumemute",
               "mediaplaypause": "playpause", "mediaplay": "playpause", "mediapause": "playpause", "medianext": "nexttrack", "medianexttrack": "nexttrack",
               "mediatracknext": "nexttrack", "mediaprevious": "previoustrack", "mediaprevioustrack": "previoustrack", "mediatrackprevious": "previoustrack"}
keys.VK.update(SOUND_KEYS)
SHIFTED = {"+": "=", "_": "-", ">": ".", "?": "/", ":": ";", '"': "'", "{": "[", "}": "]", "|": "\\", "~": "`",
           "!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8", "(": "9", ")": "0"}


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def all_windows():
    """Visible app windows, front-most first (Windows lists them in stacking order)."""
    found = []
    for hwnd in keys.windows(lambda t, p: not is_urpal(p) and t.strip().casefold() not in SKIP_TITLES):
        if cloaked(hwnd):
            continue
        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        if rect.right - rect.left > 80 and rect.bottom - rect.top > 60:
            found.append(hwnd)
    return found


def describe(hwnd):
    return {"title": keys.title(hwnd), "app": keys.program(hwnd).removesuffix(".exe")}


def list_open_windows():
    return [describe(h) for h in all_windows()][:25]


def find(query, fits=None):
    """The front-most window of the program with exactly this name, else the first whose title or program name contains it
    (case-insensitive): a page called "Notepad++ download" isn't Notepad. fits(window): only one it says yes to, however many others with that name lie over it."""
    want = query.casefold().strip()
    if not want:
        return None
    close = None
    for hwnd in all_windows():
        program = keys.program(hwnd).casefold()
        if want in (program, program.removesuffix(".exe")) and (fits is None or fits(hwnd)):
            return hwnd
        if close is None and (want in program or want in keys.title(hwnd).casefold()) and (fits is None or fits(hwnd)):
            close = hwnd
    return close


WINDOW_LOOK = 0.05  # seconds between looks for a window. 0.4 made target_window's half-second look take 0.8 s
                    # before it tried the window a changed title was known by, and found a new window up to 0.4 s late


def wait_for(query, seconds=10):
    deadline = time.time() + seconds
    while True:
        hwnd = find(query)
        left = deadline - time.time()
        if hwnd or left <= 0:
            return hwnd
        time.sleep(min(WINDOW_LOOK, left))


class Sign(tuple):
    """The keys for one sign, where a US keyboard has it ("+" is shift with "="), and which sign it is: other keyboards have it
    elsewhere."""
    sign = ""

    @classmethod
    def of(cls, sign):
        keys_for = cls(("shift", SHIFTED[sign]) if sign in SHIFTED else (sign,))
        keys_for.sign = sign if not sign.isalpha() else ""  # a letter's key goes by its letter on every keyboard
        return keys_for


user32.GetKeyboardLayout.argtypes = [ctypes.c_ulong]
user32.GetKeyboardLayout.restype = ctypes.c_void_p
user32.VkKeyScanExW.argtypes = [ctypes.c_wchar, ctypes.c_void_p]
user32.VkKeyScanExW.restype = ctypes.c_short


def on_this_keyboard(combo, hwnd):
    """The keys that make this sign on the keyboard the window is typed in with. "12+144=" pressed where a US keyboard has them
    came out as "12*144+" on a German one, and as "&é+&''=" on a French one. Keys that aren't one sign stay as they are."""
    sign = getattr(combo, "sign", "")
    if not sign:
        return combo
    layout = user32.GetKeyboardLayout(user32.GetWindowThreadProcessId(hwnd, None)) or user32.GetKeyboardLayout(0)
    found = user32.VkKeyScanExW(sign, layout) & 0xFFFF
    code, held = found & 0xFF, found >> 8
    if code in (0, 0xFF) or held > 7:  # this keyboard hasn't got it
        return combo
    there = tuple(name for bit, name in ((2, "ctrl"), (4, "alt"), (1, "shift")) if held & bit) + (code,)
    return combo if there == tuple(combo[:-1]) + (keys.VK[combo[-1]],) else there


def parse_keys(text):
    """'ctrl+s, enter' -> [('ctrl', 's'), ('enter',)]. Unknown keys raise ValueError."""
    combos = []
    for part in re.split(r",\s*|\s+then\s+|\s+", text.strip().casefold()):
        if not part:
            continue
        plain = re.sub(r"[_-]", "", part)  # AudioVolumeUp, media_play_pause, volume-up
        if SOUND_NAMES.get(plain, plain) in SOUND_KEYS:
            combos.append((SOUND_NAMES.get(plain, plain),))
            continue
        if part in SHIFTED:  # "+", "@", "*": typed with shift
            combos.append(Sign.of(part))
            continue
        if part not in keys.VK and ("+" not in part or not any(c.isalpha() for c in part)) and all(
                c in keys.VK or c in SHIFTED for c in part):
            # "144" or "12+144=": one key after another
            combos.extend(Sign.of(c) for c in part)
            continue
        names = tuple(n.strip().replace("control", "ctrl").replace("return", "enter")
                      for n in part.split("+"))
        unknown = [n for n in names if n not in keys.VK]
        if unknown or "win" in names:
            raise ValueError("Unknown key: " + ", ".join(unknown or ["win"]))
        combos.append(Sign.of(part) if len(part) == 1 else names)
    if not combos:
        raise ValueError("No keys given.")
    return combos


HOLD_TIME = re.compile(r"(?i)(?<![\w.+-])(?:for\s+)?(\d+(?:\.\d+)?)(s|\s*secs?|\s*seconds?|\s*ms|\s*milliseconds?)(?![\w+])")


def timed_keys(text):
    """'w 2s, space, d+space 1.5s' -> ('w, space, d+space', [2.0, 0, 1.5]): the keys, and how many seconds each of them is held down; no list when no time is given. A number without
    its unit is a key, and so is what stands at the very start."""
    parts, times, at = [], [], 0
    for given in HOLD_TIME.finditer(text):
        part = re.sub(r"(?i)^[\s,:]*(?:then\s+)?", "", text[at:given.start()]).strip(" ,:")
        if part:
            parts.append((part, float(given[1]) / (1000 if "m" in given[2].casefold() else 1)))
            at = given.end()
    if not parts:
        return text, []
    parts.append((re.sub(r"(?i)^[\s,]*(?:then\s+)?", "", text[at:]).strip(" ,"), 0))
    plain = ", ".join(part for part, _ in parts if part)
    try:
        for part, seconds in parts:
            times += [0] * (len(parse_keys(part)) - 1) + [seconds] if part else []
    except ValueError:
        times = []  # an unknown key: whoever presses them says so
    return plain, times


def screen_locked():
    """Windows is on its lock screen: nothing can be seen, clicked or typed until the user unlocks it. Asks Windows
    for this session's lock state (WTSSessionInfoEx); if it can't say, assumes unlocked so work goes on as before."""
    wts = ctypes.WinDLL("wtsapi32")
    buffer, size = ctypes.c_void_p(), w.DWORD()
    if not wts.WTSQuerySessionInformationW(None, w.DWORD(0xFFFFFFFF), 25, ctypes.byref(buffer), ctypes.byref(size)):
        return False
    try:
        if size.value < 20:
            return False
        # WTSINFOEXW: Level, then (8-byte aligned) SessionId, SessionState, SessionFlags.
        level, _pad, _session, _state, flags = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_long * 5)).contents
        return level == 1 and flags == 0  # WTS_SESSIONSTATE_LOCK (1 is unlocked)
    finally:
        wts.WTSFreeMemory(buffer)


FRONT_WAIT = 1.0  # seconds, at most, for Windows to bring a window to the front


def bring_to_front(hwnd):
    if user32.GetForegroundWindow() == hwnd:
        return True  # already in front: no focus change, so nothing to wait for (most clicks)
    if not keys.focus(hwnd):
        return False
    # Checked every 10 ms instead of a fixed 0.3 s wait: Windows usually switches at once.
    end = time.time() + FRONT_WAIT
    while user32.GetForegroundWindow() != hwnd and time.time() < end:
        time.sleep(0.01)
    return tell_in_front(hwnd)


def tell_in_front(hwnd):
    """Whether this window is in front, and if so every program is told once more. Chrome takes a window for covered until Windows reports a change, and that long its
    page is neither drawn nor to be read. A new window that urPal brings forward changes places a moment after that report. Real: the first page of 21 in 43 new
    windows stayed empty until it was opened again in another tab, 2 to 3 s each time; told once more, it was there in 0.05 to 0.09 s. Takes no time."""
    if user32.GetForegroundWindow() != hwnd:
        return False
    user32.NotifyWinEvent(3, hwnd, 0, 0)  # EVENT_SYSTEM_FOREGROUND, the window itself
    return True


PASSWORD_FIELD = ("That box is a password field, so urPal did not type into it. urPal never types passwords: "
                  "ask the user to type it in themselves, then carry on.")


PASTE_WAIT, PASTE_LOOK = 0.6, 0.02  # seconds: the longest a paste gets to land, and between looks
PASTE_SOON = 0.3  # seconds until a box that nobody can read out is asked for what it holds, by copying it
SILENT_WAIT = 0.25  # seconds a box gets to show typed letters before it's taken for one that never tells what it holds


def holds(box, text):
    """The box has the text, also when it writes it its own way: a phone box made "98765 43210" of 9876543210, and that was
    taken for text that hadn't landed."""
    plain = [" ".join((s or "").split()) for s in (box, text)]
    bare = [re.sub(r"[\W_]", "", s).casefold() for s in plain]
    return plain[1] in plain[0] or bool(bare[1]) and bare[1] in bare[0]


def wait_for_paste(hwnd, text, before, held=None):
    """Waits until the pasted text is in the box, at most PASTE_WAIT. Windows usually has it there in well under 0.1 s,
    and every typed text waited the whole 0.6. A box whose text can't be read (held: what it had, as ui_tree reads it),
    or that held the text already, gets the whole wait: the clipboard mustn't be put back before the app has read it.
    What's in the box once the text is there, else None."""
    read = control_text
    if before is None:  # a web page's box: Windows reads it out as well
        read = lambda _: ui_tree.focused_value()  # noqa: E731
        before = held
    end = time.time() + PASTE_WAIT
    # A classic box tells every change in it: one that comes after ctrl+v is the paste, also when it held these words before. "A" typed in a text with an a in it took 0.6 s.
    if before is None or not text.strip() or read is not control_text and holds(before, text):
        time.sleep(PASTE_WAIT)
        return
    while time.time() < end:
        now = read(hwnd)
        if now != before and holds(now, text):
            return now
        time.sleep(PASTE_LOOK)


def by_copy(text):
    """What a box that Windows can't read out holds after a paste: all of it selected and copied, and a second time when the text isn't in it yet. That one came after a fixed
    0.6 s, and with the user's clipboard put back already."""
    for wait in (PASTE_SOON, PASTE_WAIT - PASTE_SOON):
        time.sleep(wait)
        got = keys.focused_text()
        keys.tap("ctrl", "end")
        if got is None or holds(got, text):
            break
    return got


TYPE_TIME, TYPE_GAP, TYPE_MOST = 0.35, 0.03, 1000  # typing letter by letter: seconds at most, between two letters, characters at most
# Typed one by one, these make editors do things of their own: menus of names and commands, lists, links, closing brackets.
SPECIAL = re.compile(r"[@#/\\`*_~\[\]{}<>()=:|\t\n]")
LIST_LINE = re.compile(r"(?m)^\s*([-+*#>]|\d+[.)])\s|\t|```")


def type_letters(hwnd, text, seconds):
    """Types text letter by letter into hwnd within `seconds`: with many letters several go at once, so it always flows. False when
    hwnd stops being in front, and nothing more is typed."""
    began, sent = time.time(), 0
    while sent < len(text):
        if user32.GetForegroundWindow() != hwnd:
            return False
        due = min(len(text), max(sent + 1, int((time.time() - began) / max(seconds, 0.001) * len(text)) + 1))
        keys.send_letters(text[sent:due])
        sent = due
        if sent < len(text):
            time.sleep(0.01)
    return True


def flow_into(hwnd, box, text, seconds):
    """type_letters for a document box (Notepad's), without key presses: Notepad fell behind them and made "99999999" of a whole
    burst. Each piece is put at the cursor by the box itself (EM_REPLACESEL), which answers once it's in. False when hwnd stops
    being in front or the box doesn't answer."""
    began, sent = time.time(), 0
    while sent < len(text):
        if user32.GetForegroundWindow() != hwnd:
            return False
        due = min(len(text), max(sent + 1, int((time.time() - began) / max(seconds, 0.001) * len(text)) + 1))
        piece = ctypes.create_unicode_buffer(text[sent:due].replace("\n", "\r\n"))
        if not user32.SendMessageTimeoutW(box, 0x00C2, 1, piece, 2, 1000, ctypes.byref(ctypes.c_size_t())):
            return False
        sent = due
        if sent < len(text):
            time.sleep(0.01)
    return True


EM_SETLANGOPTIONS, EM_GETLANGOPTIONS, SPELLING = 0x0478, 0x0479, 0x0800  # IMF_SPELLCHECKING: the box's own spelling, corrections with it


def _box_number(box, message, value=0):
    """Asks a text box for a number, or gives it one; None without an answer."""
    out = ctypes.c_size_t()
    return out.value if user32.SendMessageTimeoutW(box, message, 0, ctypes.c_void_p(value), 2, 300, ctypes.byref(out)) else None


@contextlib.contextmanager
def as_written(box):
    """While this lasts, a Windows text box that corrects words by itself (Notepad's page: "charlie" became "Charlie" 0.2 s after its line's end) leaves them as
    they were written. That's the box's own switch, put back at once; what was written meanwhile stays. Gives whether there was one to put off."""
    was = (_box_number(box, EM_GETLANGOPTIONS) or 0) if box and class_name(box).casefold().startswith("richedit") else 0
    if was & SPELLING:
        _box_number(box, EM_SETLANGOPTIONS, was & ~SPELLING)
    try:
        yield bool(was & SPELLING)
    finally:
        if was & SPELLING:
            _box_number(box, EM_SETLANGOPTIONS, was)


def new_lines(hwnd, count):
    """Enter in a box of many lines that corrects the word before it, as a line's end written into it: True when done, False for any other box (press the
    key: in a box of one line Enter starts something)."""
    box = text_box(hwnd)
    if not box or not user32.GetWindowLongW(box, -16) & 0x0004 or user32.GetForegroundWindow() != hwnd:  # ES_MULTILINE
        return False
    with as_written(box) as corrects:
        return corrects and flow_into(hwnd, box, "\n" * count, 0)


def box_holds(hwnd):
    """What the box with the cursor holds now; None when Windows can't say."""
    have = control_text(hwnd)
    return ui_tree.focused_value() if have is None else have


def empty_box(hwnd):
    """Empties the box with the cursor and makes sure of it: an app that is behind can miss the first ctrl+a and backspace. False
    when it still holds what it did."""
    first = box_holds(hwnd)
    for _ in range(3):
        keys.tap("ctrl", "a")
        keys.tap("backspace")
        end = time.time() + 0.3
        while True:
            have = box_holds(hwnd)
            if have is None or not have.strip():
                return True
            if time.time() >= end:
                break
            time.sleep(PASTE_LOOK)
    return have != first  # a hint shown in the empty box


def same_as(box, text):
    """The box holds the text and nothing else, however it writes it."""
    bare = [re.sub(r"[\W_]", "", s or "").casefold() for s in (box, text)]
    return bare[0] == bare[1]


EM_SETSEL = 0xB1


def left_over(seen, text, old):
    """The old text still stands around the new one: the page put its draft back, or the ctrl+a went by unnoticed and the backspace took a single letter. What an address bar adds by itself
    is less than that."""
    whole, mine, was = [re.sub(r"[\s\u200b-\u200d\u2060]", "", s or "") for s in (seen, text, old)]
    for at in {whole.find(mine), whole.rfind(mine)} - {-1} if mine and was else ():
        rest = whole[:at] + whole[at + len(mine):]
        if was in rest or len(was) > 1 and rest == was[:at] + was[at + 1:]:
            return True
    return False


def by_letters(hwnd, text):
    """The text can go in letter by letter: not a long one, and nothing in it an editor would turn into something else. Of the
    documents only Notepad's: Word and code editors change what is typed into them. A new line elsewhere would send the message."""
    if not text.strip() or len(text) > TYPE_MOST:
        return False
    if focus_is_document(hwnd):
        return keys.program(hwnd) == "notepad.exe" and not LIST_LINE.search(text)
    return not SPECIAL.search(text)


NOT_EMPTIED = "The box still holds other text that couldn't be removed, so nothing more was typed. Look at the window before going on."


def letters_into(hwnd, text, name, replace, held, old=""):
    """type_into's letter by letter way, with the cursor in the box: its result, or None when the box was empty and holds something
    else than the text afterwards, or when the old text that had to go is still there."""
    if user32.GetForegroundWindow() != hwnd:
        return {"ok": False, "error": f"'{name}' lost focus before typing, so nothing was typed."}
    document = text_box(hwnd) if focus_is_document(hwnd) else None
    if replace and document:
        if not empty_box(hwnd):
            return {"ok": False, "error": NOT_EMPTIED}
    elif replace:
        keys.tap("ctrl", "a")
        keys.tap("backspace")
    plain = control_text(hwnd)
    before = plain if plain is not None else "" if replace else held
    seconds = min(TYPE_TIME, TYPE_GAP * len(text))
    with as_written(document):
        arrived = flow_into(hwnd, document, text, seconds) if document else type_letters(hwnd, text, seconds)
    if not arrived:
        return {"ok": False, "error": f"'{name}' lost the keyboard while typing, so only a part may be in the box. Look at it, then type the "
                "whole text again with over 'replace'."}
    typed, seen = time.time(), None
    while True:
        seen = control_text(hwnd) if plain is not None else ui_tree.focused_value()
        # Paint's text box and a document written online say they're empty with the letters in them as well. That was taken for text gone wrong: all the box
        # held was selected and deleted, the user's own page too, and the text pasted in its place.
        silent = seen is not None and plain is None and not seen.strip()
        if seen is None or holds(seen, text) or time.time() >= typed + (SILENT_WAIT if silent else PASTE_WAIT):
            break
        time.sleep(PASTE_LOOK)
    if silent:
        seen = None
    if document and seen is not None and not same_as(seen, text) or replace and left_over(seen, text, old):
        return None  # it was empty: anything more than the text is garbage
    if seen is None:  # a box Windows can't read out: select all and copy, as after a paste
        seen = keys.focused_text()
        keys.tap("ctrl", "end")
    result = {"window": keys.title(hwnd), "ok": True, "verified": seen is not None and holds(seen, text)}
    if seen is not None and not result["verified"]:
        import file_dialog
        # A Save window puts a name in its box itself, also a moment after it opened: nothing of the user's is in there, so it's done again like an empty one.
        if before is not None and not silent and (not before.strip() or text_box(hwnd) and text_box(hwnd) == file_dialog.save_name_box(hwnd)):
            return None
        return dict(result, ok=False, error="Typed, but the box doesn't show all of it. Look at the screenshot before going on.")
    if seen is None:
        image, blank = screenshot_png(hwnd)
        result.update(_png=image, note="Typed, but this app doesn't let urPal read its text back. " + (
            "It hides its content, so it couldn't be checked. Tell the user to check it." if blank else
            "Check the attached screenshot before telling the user it worked."))
    return result


def whole_name(hwnd):
    """In a Save or an Open window's File name box a name takes the place of the one in it: all of that is selected, as it is when the window opens. Under a millisecond. Real: its file type was set
    just before, which lets go of what's selected, and "plan marked.png" went in front of "plan.png", five times over."""
    import file_dialog
    if class_name(hwnd) != file_dialog.DIALOG:
        return False
    box = text_box(hwnd)
    if not box or box != file_dialog.save_name_box(hwnd) or not file_dialog.text(box):
        return False
    file_dialog.send(box, EM_SETSEL, 0, -1)
    return True


def type_into(hwnd, text, new_document=False, replace=False, decide=None):
    """Types text at the cursor in hwnd, letter by letter where that's safe and pasted otherwise, and confirms it arrived; with
    replace, what the box holds goes first (ctrl+a, backspace).
    decide(held, one_line): asked when the box holds something already; gives "replace", None (at the cursor) or a result to
    give back with nothing typed. It's asked with the cursor in the box, so it's always about the right one.
    Returns a result for Gemini."""
    name = keys.title(hwnd)
    if not bring_to_front(hwnd):
        return {"ok": False, "error": f"Windows wouldn't bring '{name}' to the front, so nothing was typed."}
    if new_document:
        keys.tap("ctrl", "n")
        time.sleep(1.2)
        hwnd = user32.GetForegroundWindow()
        name = keys.title(hwnd)
    import ui_focus
    if ui_focus.focus_is_password():  # Windows marks the box as a password field: never typed, never logged
        return {"ok": False, "password_field": True, "window": name, "error": PASSWORD_FIELD}
    in_box = True if new_document else ui_focus.focus_in_text_box()
    if in_box is False and cursor_in_document(hwnd):
        in_box = True  # the keys go there: what UI Automation says of the focus can lag behind a message that just closed
    if not new_document:
        if in_box is False:  # (None: Windows can't tell, so paste as before)
            return {"ok": False, "error": f"No text box has the cursor in '{name}', so nothing was typed. Give the "
                    "box's x and y so it's clicked first. An app with no text box (Calculator) takes typing as key "
                    "presses: use press_keys with the characters."}
    if not new_document:
        import chrome_agents
        # An agent's own Chrome window: no clipboard, no paste wait.
        typed = chrome_agents.type_in(hwnd, text, replace, look=True) if decide and not replace else chrome_agents.type_in(hwnd, text, replace)
        if typed and typed.get("held"):
            choice, decide = decide(typed["held"], typed.get("one_line")), None
            if isinstance(choice, dict):
                return choice
            replace = choice == "replace"
            typed = chrome_agents.type_in(hwnd, text, replace)
        if typed and typed.get("password_field"):
            return {"ok": False, "password_field": True, "window": name, "error": PASSWORD_FIELD}
        if typed:
            return {"window": name, "ok": True, "verified": typed["verified"], **({} if typed["verified"] else {
                "note": "Typed inside the page, but the box doesn't show all of it. Look at it before going on."})}
    if in_box and not new_document and not replace:
        whole_name(hwnd)
    # A web page's box, read through Windows: no fixed waits, and no select-all and copy to see what it holds (1.4 s).
    held = ui_tree.focused_value() if in_box and not new_document and control_text(hwnd) is None else None
    settle = 0.1 if held is None else 0.02
    if decide and in_box and not new_document and not replace:
        have = control_text(hwnd) if held is None else held
        choice = decide(have, None) if have and have.strip() else None
        if isinstance(choice, dict):
            return choice
        replace = choice == "replace"
    old = (control_text(hwnd) if held is None else held) if replace and in_box and not new_document else ""
    # In a document only when it's empty: after ctrl+n that means the new page is there, never the user's own. Otherwise pasted.
    fresh = not focus_is_document(hwnd) or replace or not (control_text(hwnd) or "").strip()
    cleaned = False
    if in_box and not new_document and fresh and by_letters(hwnd, text):
        typed = letters_into(hwnd, text, name, replace, held, old)
        if typed is not None:
            return typed
        if not empty_box(hwnd):
            return {"ok": False, "verified": False, "window": name, "error": NOT_EMPTIED}
        replace = cleaned = True  # the box made something else of it: that went, and the text is pasted
        import agent
        agent.log_line(f"TYPING letter by letter came out wrong in {name[:40]}: pasted instead")
    saved, count, asked = keys.keep_clipboard(), keys.clipboard_count(), False
    if saved is None or keys.set_clipboard(text) is False:  # another program has the clipboard open (a clipboard manager, a remote desktop)
        if keys.clipboard_count() != count:  # it was emptied before that went wrong
            keys.put_back(saved)
        # Never ctrl+v then: it would paste what the user copied last, a password maybe, and send it with the next Enter.
        return {"ok": False, "window": name, "error": "Another program is holding the clipboard, so nothing was typed. "
                "Try once more; if it happens again, press_keys can type short text."}
    try:
        time.sleep(settle)
        if user32.GetForegroundWindow() != hwnd:
            return {"ok": False, "error": f"'{name}' lost focus before typing, so nothing was typed."}
        if replace and not new_document:
            keys.tap("ctrl", "a")  # only ever inside the box: the check above made sure the cursor is in one
            time.sleep(settle)
            if in_box:
                keys.tap("backspace")
        before = control_text(hwnd)
        keys.tap("ctrl", "v")
        asked = bool(in_box) and before is None and held is None
        landed = by_copy(text) if asked else wait_for_paste(hwnd, text, before, held)
    finally:
        keys.put_back(saved)
    # Read the text back: the focused control's own text if it's a classic text box, otherwise select all + copy,
    # but only when Windows says the cursor is in a text box: anywhere else (a web page Windows can't see into)
    # Ctrl+A would select the whole page. Those get a screenshot for Gemini to check.
    seen = control_text(hwnd)
    seen = landed if seen is None else seen
    if in_box and not asked and (seen is None or not holds(seen, text)):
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
    elif cleaned and control_text(hwnd) is not None and not same_as(seen, text) or left_over(seen, text, old):
        result.update(ok=False, verified=False, error="The box holds more than the text: part of it came out wrong. Look at it, then type "
                                                      "the whole text again with over 'replace'.")
    elif holds(seen, text):
        result.update(ok=True, verified=True)
    else:
        result.update(ok=False, verified=False, error=(
            "Pasted, but the text isn't in the box, so it didn't land: the cursor wasn't in the box you meant. "
            "Look at the screenshot, then type again with the box's x and y so it's clicked first."))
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


DOCUMENT_CLASSES = ("richedit", "windowsforms10.richedit", "scintilla")


def _is_document(box):
    kind = class_name(box).casefold()
    if kind.startswith(DOCUMENT_CLASSES):
        return True
    return kind.startswith(TEXT_CLASSES) and bool(user32.GetWindowLongW(box, -16) & 0x0004)  # ES_MULTILINE


def text_box(hwnd):
    """The text box typing goes to in hwnd: the focused one if it's a classic text box, else (a window not in front
    yet reports no focus) its one visible document area. None if neither."""
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    thread = user32.GetWindowThreadProcessId(hwnd, None)
    if not thread:
        return None  # that window is gone: for 0 Windows tells of whatever is in front, and the words went in there
    if user32.GetGUIThreadInfo(thread, ctypes.byref(info)) and info.hwndFocus:
        if class_name(info.hwndFocus).casefold().startswith(TEXT_CLASSES):
            return info.hwndFocus
        if user32.GetAncestor(info.hwndFocus, 2) == user32.GetAncestor(hwnd, 2):  # GA_ROOT: focus is elsewhere in it
            return None
    return document_box(hwnd)


def document_box(hwnd):
    """The one document area to be seen in hwnd, wherever the cursor is; None when there's none, or more than one."""
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(child, _):
        if user32.IsWindowVisible(child) and _is_document(child):
            found.append(child)
        return True
    user32.EnumChildWindows(hwnd, each, 0)
    return found[0] if len(found) == 1 else None


def focused_in(hwnd):
    """The part of hwnd's program that gets the keys (a window handle), None when none does or it doesn't say."""
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    thread = user32.GetWindowThreadProcessId(hwnd, None)  # 0 for a window that's gone: see text_box
    return info.hwndFocus if thread and user32.GetGUIThreadInfo(thread, ctypes.byref(info)) else None


def cursor_in_document(hwnd):
    """The keys go to a document of hwnd that can be written in, by Windows' own account."""
    page = focused_in(hwnd)
    return bool(page) and _is_document(page) and user32.GetAncestor(page, 2) == hwnd and not user32.GetWindowLongW(page, -16) & 0x0800  # GA_ROOT, ES_READONLY


def page_without_cursor(hwnd):
    """The page of editor_page(), when the keys go to something else in the window or to nothing at all; None otherwise."""
    page = editor_page(hwnd)
    return page if page and focused_in(hwnd) != page else None


def editor_page(hwnd):
    """The one page to write in that a window is made of (Notepad's, WordPad's, an editor's: a third of it or more, not read only); None for any other
    window. Well under 1 ms."""
    page = document_box(hwnd)
    if not page or not user32.IsWindowEnabled(page) or user32.GetWindowLongW(page, -16) & 0x0800:  # ES_READONLY
        return None
    whole, part = w.RECT(), w.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(whole)) or not user32.GetWindowRect(page, ctypes.byref(part)):
        return None
    size = [max(0, r.right - r.left) * max(0, r.bottom - r.top) for r in (whole, part)]
    return page if size[1] * 3 >= size[0] > 0 else None


def give_cursor(box):
    """Puts the cursor in a box of the window in front, as a click in it would; True when the keys go there now."""
    me, its = ctypes.windll.kernel32.GetCurrentThreadId(), user32.GetWindowThreadProcessId(box, None)
    joined = its != me and bool(user32.AttachThreadInput(me, its, True))
    try:
        user32.SetFocus(ctypes.c_void_p(box))
    finally:
        if joined:
            user32.AttachThreadInput(me, its, False)
    return focused_in(box) == box


def control_text(hwnd):
    """Text of the box typing goes to in hwnd if it's a classic text box (Notepad, WinForms, many tools)."""
    return text_in(text_box(hwnd))


def text_in(box):
    """All the text a classic text box holds; None without one, or when it doesn't answer."""
    if not box:
        return None
    length = ctypes.c_size_t()
    if not user32.SendMessageTimeoutW(box, 0x000E, 0, None, 2, 1000, ctypes.byref(length)):  # WM_GETTEXTLENGTH
        return None
    buffer = ctypes.create_unicode_buffer(min(length.value, 2_000_000) + 1)
    copied = ctypes.c_size_t()
    if not user32.SendMessageTimeoutW(box, 0x000D, len(buffer), buffer, 2, 1000, ctypes.byref(copied)):  # WM_GETTEXT
        return None
    return buffer.value


def selection(hwnd):
    """(first, last) letter of what's selected in the box typing goes to in hwnd, the same twice when it's only the cursor; None when it doesn't say."""
    box, span = text_box(hwnd), ctypes.c_size_t()
    if not box or not user32.SendMessageTimeoutW(box, 0x00B0, 0, None, 2, 300, ctypes.byref(span)):  # EM_GETSEL
        return None
    first, last = span.value & 0xFFFF, span.value >> 16 & 0xFFFF
    return None if first == last == 0xFFFF else (first, last)  # that is its answer for a text too long to say it so


def selected_text(hwnd):
    """What's selected in the box typing goes to in hwnd, and the letter right before and after it: (before, text, after); None when nothing is, or it doesn't say."""
    box, span = text_box(hwnd), selection(hwnd)
    have = text_in(box) if span and span[0] < span[1] else None
    if not have:
        return None
    if "rich" in class_name(box).casefold():  # it counts a line's end as one letter
        have = have.replace("\r\n", "\n")
    first, last = span
    return have[first - 1:first] if first else "", have[first:last], have[last:last + 1]


def anything_selected(hwnd):
    """True when text is selected in the box typing goes to in hwnd (typing takes its place); False when none is, or it doesn't say."""
    span = selection(hwnd)
    return bool(span) and span[0] != span[1]


def focus_is_document(hwnd):
    """The cursor is in a document (a multi-line text area: Notepad, WordPad, a code editor), not a one-line box
    such as a file name being renamed."""
    box = text_box(hwnd)
    return bool(box) and _is_document(box)


KEY_GAP, KEY_SETTLE = 0.03, 0.15  # seconds
HOLD_MOST, HOLD_LOOK = 10.0, 0.02  # seconds: how long keys are held down at most, all together, and between two looks whether to let go
PROMPT = 3  # so many times: 22 presses of an arrow took 4.4 s, a third of it for standing still that was there already
HOLD_LEAST = 0.03  # seconds a tap lasts longer in a game: one that looks at the keys once for each picture it draws missed a tap of 0.02 s


COMES_TO_REST, RESTS = 1.5, .4  # seconds a drawing that was just moving gets to stand still, and how long it has to stand: a menu that closes and a title bar that lights up move once, a game that goes on by itself doesn't stop
MOVES_BY_ITSELF, ANSWERS_IN, STANDS, STANDS_MOST = .08, .35, .035, .7  # seconds: between two looks that tell whether a drawing moves with no key pressed; a drawing gets to show what a key does;
# with nothing new in it, it has come to rest; it gets at most for that


user32.GetWindowRgnBox.argtypes, user32.GetWindowRgnBox.restype = [w.HWND, ctypes.POINTER(RECT)], ctypes.c_int
user32.GetWindowDisplayAffinity.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
AROUND_IT = 3  # pixels round the island that its shadow and its edge are in


def without_urpal(look, left, top, wide, high):
    """look, which gives the pixels of this part of the screen, but with urPal's own island blacked out where it lies over it and copies of the screen show it. Real: with the island recorded, its moving text made a
    game that stands still look like one that moves by itself: no way through it was played, and each of 36 keys waited .7 s for it to come to rest."""
    try:
        own = [hwnd for hwnd in keys.windows(lambda _, program: is_urpal(program)) if user32.IsWindowVisible(hwnd) and shown_in_copies(hwnd) and (floats(hwnd) or in_sight(hwnd))]
    except (OSError, TypeError, ctypes.ArgumentError):
        own = []
    if not own:
        return look

    def seen():
        pixels = look()
        for hwnd in own:
            place, shape = RECT(), RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(place)) or not user32.IsWindowVisible(hwnd):
                continue
            box = (place.left, place.top, place.right, place.bottom)
            if user32.GetWindowRgnBox(hwnd, ctypes.byref(shape)) > 1:  # 0: it has no shape of its own, 1: nothing of it is there
                box = place.left + shape.left, place.top + shape.top, place.left + shape.right, place.top + shape.bottom
            x1, y1, x2, y2 = max(0, box[0] - left - AROUND_IT), max(0, box[1] - top - AROUND_IT), min(wide, box[2] - left + AROUND_IT), min(high, box[3] - top + AROUND_IT)
            if x1 < x2 and y1 < y2:
                pixels, black = bytearray(pixels), bytes(4 * (x2 - x1))
                for y in range(y1, y2):
                    pixels[4 * (y * wide + x1):4 * (y * wide + x2)] = black
        return bytes(pixels) if isinstance(pixels, bytearray) else pixels
    return seen


def in_sight(hwnd):
    """Whether nothing lies over the middle of a window: the main window behind the one that's looked at is no part of the picture."""
    place = RECT()
    return bool(user32.GetWindowRect(hwnd, ctypes.byref(place))) and urpal_at((place.left + place.right) // 2, (place.top + place.bottom) // 2) == hwnd


NOT_IN_THIS = user32.RegisterWindowMessageW("urPal not in this picture")  # the same name in MainWindow.cs
MAIN_TITLE, MAIN_AGAIN = "urPal", 2.0  # its title there; seconds until it's looked for again when it wasn't there
user32.FindWindowExW.argtypes, user32.FindWindowExW.restype = [w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR], w.HWND
main_found = [None, 0.0]


def main_window():
    """urPal's main window (MainWindow.cs), or None. A folder called urPal has the same title."""
    hwnd, looked = main_found
    if hwnd and user32.IsWindow(hwnd):
        return hwnd
    if not hwnd and time.monotonic() - looked < MAIN_AGAIN:
        return None
    hwnd = None
    while hwnd := user32.FindWindowExW(None, hwnd, None, MAIN_TITLE):
        if is_urpal(keys.program(hwnd)):
            break
    main_found[:] = hwnd, time.monotonic()
    return hwnd


def out_of_picture(left, top, right, bottom):
    """Before urPal takes a picture of this part of the screen: its main window goes out of it when it's to be seen there, for as long as pictures are taken. The user's own pictures show it otherwise.
    About 5 ms the first time and next to nothing after that, or when it isn't there."""
    try:
        hwnd, place = main_window(), RECT()
        if not hwnd or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) or not user32.GetWindowRect(hwnd, ctypes.byref(place)):
            return
        x1, y1, x2, y2 = max(left, place.left + AROUND_IT), max(top, place.top + AROUND_IT), min(right, place.right - AROUND_IT) - 1, min(bottom, place.bottom - AROUND_IT) - 1
        # One window over all four corners covers everything between them.
        if x1 <= x2 and y1 <= y2 and any(user32.GetAncestor(user32.WindowFromPoint(POINT(x, y)), 2) == hwnd for x, y in ((x1, y1), (x2, y1), (x1, y2), (x2, y2), ((x1 + x2) // 2, (y1 + y2) // 2))):
            leave_picture(hwnd)
    except (OSError, TypeError, ctypes.ArgumentError):
        pass


def leave_picture(hwnd):
    user32.SendMessageTimeoutW(hwnd, NOT_IN_THIS, 0, 0, 2, WAY_WAIT, ctypes.byref(ctypes.c_size_t()))


def shown_in_copies(hwnd):
    """Whether the copies that urPal makes of the screen show this window: one can ask Windows to leave it out, and the main window goes when it's asked."""
    if hwnd == main_window():
        leave_picture(hwnd)
    hidden = w.DWORD()
    return not (user32.GetWindowDisplayAffinity(hwnd, ctypes.byref(hidden)) and hidden.value)


def at_rest(look):
    """(the drawing's pixels, whether it stands still): one that changes between two looks gets a moment to stop."""
    shows = look()
    time.sleep(MOVES_BY_ITSELF)
    now = look()
    if now == shows:
        return now, True
    end, shows, since = time.time() + COMES_TO_REST, now, time.time()
    while time.time() < end:
        time.sleep(STANDS)
        now = look()
        if now != shows:
            shows, since = now, time.time()
        elif time.time() - since >= RESTS:
            return now, True
    return shows, False


AFTER_A_KEY, KEY_RESTS = 1.2, .12  # seconds what a key set off in a drawing gets to be over, and how long it has to stand still for that


def until_rest(look):
    """The drawing's pixels once they stand still, or as they are after AFTER_A_KEY."""
    last, since, end = look(), time.time(), time.time() + AFTER_A_KEY
    while time.time() < end:
        time.sleep(STANDS)
        now = look()
        if now != last:
            last, since = now, time.time()
        elif time.time() - since >= KEY_RESTS:
            break
    return last


def press_watched(hwnd, combos, look, least=0, over=None, seen=None):
    """Several keys, one after the other, in a window that's only a drawing (a game, a board): the next one goes out once the drawing shows what the one before did and has come to rest, and the first
    one that changes nothing ends it. look: gives the drawing's pixels. Real: a way through a maze, one step into a wall, and every key after it went somewhere else. {"moves": True} and nothing
    pressed when it moves by itself: there's nothing to wait for then. seen: told the drawing after every key; True from it ends the row too ("new_view")."""
    name = keys.title(hwnd)
    if not bring_to_front(hwnd):
        return {"ok": False, "error": f"Windows wouldn't bring '{name}' to the front, so no keys were pressed."}
    shows, still = at_rest(look)
    if not still:
        return {"moves": True}
    if seen:
        seen("", shows)
    told, prompt = ["+".join(map(str, combo)) for combo in combos], 0  # prompt: how often in a row this key's doing was all there at the first look
    for index, combo in enumerate(combos):
        prompt = prompt if index and combo == combos[index - 1] else 0
        if user32.GetForegroundWindow() != hwnd:
            return {"ok": index > 0, "window": keys.title(user32.GetForegroundWindow()), "pressed": told[:index], "left": ", ".join(told[index:]), **({} if index else {"error": f"'{name}' lost focus, so no keys were pressed."})}
        if index and over and over():
            return {"ok": True, "window": name, "pressed": told[:index], "left": ", ".join(told[index:])}
        keys.tap(*on_this_keyboard(combo, hwnd), **({"until": lambda: time.sleep(least)} if least else {}))
        end, now = time.time() + ANSWERS_IN, shows
        while now == shows and time.time() < end:
            time.sleep(.012)
            now = look()
        if now == shows:
            return {"ok": True, "window": name, "pressed": told[:index + 1], "stopped_at": told[index], "left": ", ".join(told[index + 1:])}
        end, last, looks = time.time() + STANDS_MOST, None, 0
        while now != last and time.time() < end and (prompt < PROMPT or index == len(combos) - 1 or combo != combos[index + 1]):  # the same key again and again, each time done at once: no wait for it to come to rest
            time.sleep(STANDS)
            last, now, looks = now, look(), looks + 1
        prompt, shows = prompt + 1 if looks < 2 else 0, now
        if seen and seen(told[index], shows) and index < len(combos) - 1:
            return {"ok": True, "window": name, "pressed": told[:index + 1], "new_view": True, "left": ", ".join(told[index + 1:])}
    return {"ok": True, "window": keys.title(user32.GetForegroundWindow()), "pressed": told}


def play(hwnd, look, begin, then, least=0, over=None, board=None):
    """Keys that are found out while they're pressed, in a window that's only a drawing (way.py). look: gives the drawing's pixels; begin(pixels) gives the first key by its name, then(key, pixels) the one after it;
    "" when there's none. The next one goes out once the drawing has come to rest, as in press_watched. {"moves": True} and nothing pressed when it moves by itself. board: what of the pixels says how the board
    stands; when something moves on and on beside it (a clock, a light, a cloud), only that is watched."""
    name = keys.title(hwnd)
    if not bring_to_front(hwnd):
        return {"ok": False, "error": f"Windows wouldn't bring '{name}' to the front, so no keys were pressed."}
    shows, still = at_rest(look)
    said = lambda pixels: pixels  # noqa: E731
    if not still and board:
        said, still = board, at_rest(lambda: board(look()))[1]
        shows = look()
    if not still:
        return {"moves": True}
    key, pressed = begin(shows), []
    while key and not (over and over()):
        if user32.GetForegroundWindow() != hwnd:
            front = keys.title(user32.GetForegroundWindow())
            return {"ok": bool(pressed), "window": front, "pressed": pressed, **({"cut": True} if pressed else {"error": f"'{name}' lost focus, so no keys were pressed."})}
        keys.tap(*on_this_keyboard(tuple(parse_keys(key)[0]), hwnd), **({"until": lambda: time.sleep(least)} if least else {}))
        now, before, last = shows, said(shows), None
        shown, end = before, time.time() + ANSWERS_IN
        while shown == before and time.time() < end:
            time.sleep(.012)
            now = look()
            shown = said(now)
        end = time.time() + STANDS_MOST
        while shown != before and shown != last and time.time() < end:
            time.sleep(STANDS)
            last, now = shown, look()
            shown = said(now)
        pressed.append(key)
        shows, key = now, then(key, now)
    return {"ok": True, "window": keys.title(user32.GetForegroundWindow()), "pressed": pressed, **({"cut": True} if key else {})}


def press(hwnd, combos, seconds=0, over=None, least=0, gap=0, still=None):
    """seconds: how long each of them is held down, as games want it to walk, pull or fly: one time for all, or a list with one for each. over: asked meanwhile; at True they come up, as
    when another window comes to the front, and the rest isn't pressed ("left" says which). least: how much longer than a plain tap (0.02 s) each one is down at the least. still: waits after the last one instead, for whoever watches the window from then on."""
    times = [*seconds, *[0] * len(combos)] if isinstance(seconds, list) else [min(seconds, HOLD_MOST / len(combos))] * len(combos)
    room = HOLD_MOST

    def hold(most):
        end = time.time() + most
        while time.time() < end and user32.GetForegroundWindow() == hwnd and not (over and over()):
            time.sleep(min(HOLD_LOOK, max(0, end - time.time())))
    name = keys.title(hwnd)
    if not bring_to_front(hwnd):
        return {"ok": False, "error": f"Windows wouldn't bring '{name}' to the front, so no keys were pressed."}
    for index, combo in enumerate(combos):
        if user32.GetForegroundWindow() != hwnd:
            return {"ok": False, "error": f"'{name}' lost focus, so the remaining keys weren't pressed."}
        if index and over and over():
            return {"ok": True, "window": name, "left": ", ".join("+".join(map(str, combo)) for combo in combos[index:])}
        held, room = max(min(times[index], room), least), room - min(times[index], room)
        keys.tap(*on_this_keyboard(combo, hwnd), **({"until": lambda held=held: hold(held)} if held else {}))
        # A short gap between keys, a longer one after the last so the app shows the result: 0.25 s after every key
        # made "1991-1956=" take 2.5 s.
        if still and index == len(combos) - 1:
            still()
        else:
            time.sleep((gap or KEY_GAP) if index < len(combos) - 1 else KEY_SETTLE)
    return {"ok": True, "window": keys.title(user32.GetForegroundWindow()),
            "note": "Keys pressed. Use look_at_window if you need to confirm the result."}


def visible_rect(hwnd):
    """The on-screen part of the window: what a screenshot shows and what click coordinates refer to."""
    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    screen_x, screen_y, screen_w, screen_h = (user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))  # all screens together, not only the main one
    left, top = max(rect.left, screen_x), max(rect.top, screen_y)
    width, height = min(rect.right, screen_x + screen_w) - left, min(rect.bottom, screen_y + screen_h) - top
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


user32.RegisterWindowMessageW.argtypes, user32.RegisterWindowMessageW.restype = [w.LPCWSTR], w.UINT
MAKE_WAY = user32.RegisterWindowMessageW("urPal make way")  # the same name in Launcher.cs
WAY_WAIT = 300  # milliseconds the island gets to answer: it takes about one


def urpal_at(px, py):
    """urPal's own window when that's what a click at screen pixel (px, py) would hit, else None."""
    top = user32.GetAncestor(user32.WindowFromPoint(POINT(px, py)), 2)  # GA_ROOT
    return top if top and is_urpal(keys.program(top)) else None


def floats(hwnd):
    """Whether a window stays on top of all others, as the island does. urPal's main window is an ordinary one: where it's in the way it goes behind the others, and it's never put on top."""
    return bool(user32.GetWindowLongW(hwnd, -20) & 0x8)  # WS_EX_TOPMOST


def make_way(px, py):
    """The island opens up at screen pixel (px, py) when it's over it, so what's under it gets the click, and then dives
    away to another place (Launcher.cs); the main window goes behind all others (MainWindow.cs). True once urPal isn't in the way there; False when it still is (an older urPal's
    island, or one that didn't answer in time). Next to nothing when it wasn't in the way."""
    try:
        island = urpal_at(px, py)
        if not island:
            return True
        opened = ctypes.c_size_t()
        user32.SendMessageTimeoutW(island, MAKE_WAY, 0, (py & 0xFFFF) << 16 | px & 0xFFFF, 2, WAY_WAIT, ctypes.byref(opened))
        return bool(opened.value) and not urpal_at(px, py)
    except (OSError, TypeError, ctypes.ArgumentError):
        return False


def spots_of(hwnd, *places):
    """The screen pixels of places given on the 0-1000 grid; none when the window can't be placed (it's minimised)."""
    try:
        return [screen_point(hwnd, x, y) for x, y in places]
    except (ValueError, OSError, TypeError, ctypes.ArgumentError):
        return []


@contextlib.contextmanager
def jarvis_hidden(spots=()):
    """Hide urPal's own windows for a moment so they don't cover what's being looked at or clicked. With the spots a click
    goes to (screen pixels), Fast urPal's island stays: it only makes way there. Taking it off the screen and putting it back cost
    0.15 s for each click, and the box that was just clicked in could lose the cursor by it."""
    own = keys.windows(lambda t, p: is_urpal(p))
    if spots and own and all((keys.program(hwnd) or "").casefold().startswith("fast") for hwnd in own) \
            and all(make_way(*spot) for spot in spots):
        yield
        return
    for hwnd in own:
        if not floats(hwnd) and not user32.IsIconic(hwnd):
            user32.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # HWND_BOTTOM: the main window stays there, until the user wants it again
    own = [hwnd for hwnd in own if floats(hwnd)]
    for hwnd in own:
        user32.ShowWindow(hwnd, 0)          # SW_HIDE
    try:
        if own:
            time.sleep(0.15)
        yield
    finally:
        for hwnd in own:
            user32.ShowWindow(hwnd, 8)      # SW_SHOWNA: show again without taking the focus
            # Back on top: shown again, the island can land under the window urPal just brought forward.
            # HWND_TOPMOST, without moving, resizing or taking the focus.
            user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)


SHELL = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW")
user32.GetWindow.argtypes, user32.GetWindow.restype = [w.HWND, w.UINT], w.HWND
user32.GetLastActivePopup.argtypes, user32.GetLastActivePopup.restype = [w.HWND], w.HWND
user32.GetDlgItem.argtypes, user32.GetDlgItem.restype = [w.HWND, ctypes.c_int], w.HWND
user32.GetWindowLongW.argtypes, user32.GetWindowLongW.restype = [w.HWND, ctypes.c_int], ctypes.c_long
user32.ShowWindow.argtypes = [w.HWND, ctypes.c_int]


def blockers(hwnd, point=None):
    """Always-on-top windows of other apps lying over hwnd (or over one point of it) after it was brought to the
    front: the only kind that can still cover it. Taskbar, desktop, tool popups, click-through overlays and
    windows that can't be minimised are left alone."""
    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    me, found = w.DWORD(), []
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(me))
    above = user32.GetWindow(hwnd, 3)  # GW_HWNDPREV: the next window up the z-order
    while above:
        other, theirs = RECT(), w.DWORD()
        user32.GetWindowRect(above, ctypes.byref(other))
        user32.GetWindowThreadProcessId(above, ctypes.byref(theirs))
        ex, style = user32.GetWindowLongW(above, -20), user32.GetWindowLongW(above, -16)
        if point:
            over = other.left <= point[0] < other.right and other.top <= point[1] < other.bottom
        else:
            over = other.left < rect.right and other.right > rect.left and other.top < rect.bottom and other.bottom > rect.top
        if (over and user32.IsWindowVisible(above) and not user32.IsIconic(above) and ex & 0x8
                and not ex & (0x20 | 0x80) and style & 0x20000 and theirs.value != me.value
                and not is_urpal(keys.program(above)) and class_name(above) not in SHELL):
            found.append(above)
        above = user32.GetWindow(above, 3)
    return found


@contextlib.contextmanager
def clear_view(hwnd, point=None):
    """Move always-on-top windows of other apps out of the way for a moment (minimised without taking the focus),
    so a screenshot or click reaches hwnd, then put each back exactly as it was, still on top."""
    moved = blockers(hwnd, point)
    for other in moved:
        user32.ShowWindow(other, 7)  # SW_SHOWMINNOACTIVE
    try:
        if moved:
            time.sleep(0.3)
            if user32.GetForegroundWindow() != hwnd:
                keys.focus(hwnd)
                time.sleep(0.2)
        yield moved
    finally:
        for other in reversed(moved):
            user32.ShowWindow(other, 4)  # SW_SHOWNOACTIVATE: back to its size and place, without the focus
            user32.SetWindowPos(other, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # and on top again


def _at_mouse(hwnd, x, y, action, quick=False, also=()):
    """also: more places it goes to with the button down (a drag's end)."""
    with jarvis_hidden(spots_of(hwnd, (x, y), *also)):
        return _mouse(hwnd, x, y, action, quick)


def own_popup(on_top, hwnd):
    """A menu or popup the app itself opened over its window (Paint's File menu is a separate "Pop-upHost" window):
    part of the app, so a click on it is fine. Never a window of another app, even one in the same host process."""
    if not on_top:
        return False
    if user32.GetAncestor(on_top, 3) == hwnd:  # GA_ROOTOWNER: owned by the window being worked in
        return True
    mine, theirs = w.DWORD(), w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(mine))
    user32.GetWindowThreadProcessId(on_top, ctypes.byref(theirs))
    name = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(on_top, name, 64)
    return mine.value == theirs.value and (keys.title(on_top).casefold() == "pop-uphost" or name.value == "#32768")


def covered_error(on_top):
    """What to tell Gemini when another window sits over the spot it wanted, so it aims elsewhere, not gives up."""
    name = keys.title(on_top) if on_top else ""
    return ("Another window" + (f" ('{name[:60]}')" if name else "") + " is covering that spot, so nothing was "
            "done. In the screenshot, click a part of the same button or box that isn't covered, or scroll the "
            "page so it moves into the clear, then try again.")


def _mouse(hwnd, x, y, action, quick=False):
    """Move the mouse to (x, y) in hwnd, act, then put the user's mouse back."""
    if not bring_to_front(hwnd):
        return {"ok": False, "error": f"Windows wouldn't bring '{keys.title(hwnd)}' to the front."}
    px, py = screen_point(hwnd, x, y)
    with clear_view(hwnd, (px, py)):
        return _mouse_at(hwnd, px, py, action, quick)


def _mouse_at(hwnd, px, py, action, quick=False):
    on_top = user32.GetAncestor(user32.WindowFromPoint(POINT(px, py)), 2)  # GA_ROOT
    if on_top != hwnd and not own_popup(on_top, hwnd):
        return {"ok": False, "error": covered_error(on_top)}
    saved = POINT()
    user32.GetCursorPos(ctypes.byref(saved))
    try:
        user32.SetCursorPos(px, py)
        # A few small real moves: an app can ignore a press from a mouse it hasn't seen move over the spot. Paint's
        # fill bucket and the first shape after picking a tool did nothing. Part of the 0.08 s it always waited here.
        for away in (3, 2, 1, 0):
            _move_mouse(px + away, py + away)
            time.sleep(0.02)
        if user32.GetForegroundWindow() != hwnd:
            return {"ok": False, "error": "The window lost focus, so nothing was done."}
        action()
    finally:
        let_it_land(hwnd) if quick else time.sleep(0.15)
        user32.SetCursorPos(saved.x, saved.y)
    return {"ok": True}


SNAP = [(0, 0), (0, 15), (0, -15), (0, 30), (0, -30), (0, 45), (0, -45)]  # out of 1000: just below, just above


def _left_click():
    user32.mouse_event(0x0002, 0, 0, 0, 0)   # left down
    user32.mouse_event(0x0004, 0, 0, 0, 0)   # left up


def click_text_box(hwnd, x, y, tries=SNAP):
    """Click the text box Gemini aimed at, even when the aim is a little off: try the spot, then just below and just
    above it, until Windows says a text box has the cursor. Spots on buttons, links and menus are skipped, so
    nothing gets set off. When Windows can't tell, the first click stands, as before."""
    import ui_focus
    with jarvis_hidden(spots_of(hwnd, (x, y))):
        if not bring_to_front(hwnd):
            return {"ok": False, "error": f"Windows wouldn't bring '{keys.title(hwnd)}' to the front."}
        with clear_view(hwnd):
            result = None
            for dx, dy in tries:
                tx, ty = min(1000, max(0, x + dx)), min(1000, max(0, y + dy))
                px, py = screen_point(hwnd, tx, ty)
                make_way(px, py)
                if ui_focus.what_is_at(px, py) == "control":
                    continue
                result = _mouse_at(hwnd, px, py, _left_click, quick=True)  # what has the cursor is looked at right after, every 20 ms
                if not result["ok"]:
                    return result
                # Checked every 20 ms up to 0.25 s (a fixed 0.25 s made each typing into a named box ~1 s slower).
                end = time.time() + 0.25
                while True:
                    inside = ui_focus.focus_in_text_box()
                    if inside or inside is None or time.time() >= end:
                        break
                    time.sleep(0.02)
                if inside is None:
                    time.sleep(0.1)  # nobody can say whether the box has it yet
                    return dict(result, checked=False)
                if inside:
                    return dict(result, x=tx, y=ty)
            return {"ok": False, "error": "Clicked there, but no text box near that spot took the cursor, so nothing "
                    "was typed. Look at the screenshot and give the x and y of the middle of the box itself."}


DRAWING_HOLD = 0.05  # seconds a click on a drawing, or on a button Windows knows nothing of, is held: after one of 0 to 20 ms Paint showed the words put down by it only a step later, after 30 ms at once


def click(hwnd, x, y, double=False, hold=0):
    def act():
        for again in range(2 if double else 1):
            if again:
                time.sleep(0.05)
            user32.mouse_event(0x0002, 0, 0, 0, 0)   # left down
            if hold:
                time.sleep(hold)
            user32.mouse_event(0x0004, 0, 0, 0, 0)   # left up
    if clear_at(hwnd, x, y):  # nothing to hide, so nothing to wait for
        return _mouse(hwnd, x, y, act, quick=True)
    return _at_mouse(hwnd, x, y, act, quick=True)


def clear_at(hwnd, x, y):
    """True when hwnd is in front and the spot shows hwnd itself, not urPal or another window over it."""
    try:
        if user32.GetForegroundWindow() != hwnd:
            return False
        on_top = user32.GetAncestor(user32.WindowFromPoint(POINT(*screen_point(hwnd, x, y))), 2)
        return on_top == hwnd or own_popup(on_top, hwnd)
    except (ValueError, OSError, TypeError, ctypes.ArgumentError):
        return False


def let_it_land(hwnd):
    """Waits after a click, before the user's mouse goes back: 0.05 s, and up to 0.15 s in all while the app is too
    busy to answer. A fixed 0.2 s made every mouse click slow."""
    time.sleep(0.05)
    user32.SendMessageTimeoutW(hwnd, 0, 0, None, 2, 100, ctypes.byref(ctypes.c_size_t()))


DRAG_MOVES, DRAG_GAP, DRAG_HOLD = 10, 0.01, 0.05  # steps on the way, seconds between, and at each end
DRAG_TURN = 0.02  # at each spot on the way: an app looks where the mouse is once for each picture it draws, and a corner passed between two of them is cut off


def _move_mouse(x, y):
    """Moves the mouse to a screen pixel as a real mouse does. SetCursorPos only puts the pointer there: Paint's shape
    tools took no notice of it and drew nothing."""
    left, top, width, height = (user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))  # all screens together
    user32.mouse_event(0xC001, ((x - left) * 65536 + 32768) // width & 0xFFFFFFFF,
                       ((y - top) * 65536 + 32768) // height & 0xFFFFFFFF, 0, 0)  # move, absolute, all screens


def drag(hwnd, start, end, through=()):
    """Presses the left button at start, moves to end in small steps and lets go there: draws a shape, moves a slider
    or a file, selects an area. start and end are (x, y) on the 0-1000 grid. The button is always let go.
    through: more spots it passes on the way there, in order, with the button down: a curve, a way round a corner."""
    why = []

    def act():
        (ax, ay), (bx, by) = screen_point(hwnd, *start), screen_point(hwnd, *end)
        on_top = user32.GetAncestor(user32.WindowFromPoint(POINT(bx, by)), 2)
        if on_top != hwnd and not own_popup(on_top, hwnd):
            why.append(covered_error(on_top))
            return
        user32.mouse_event(0x0002, 0, 0, 0, 0)   # left down
        try:
            time.sleep(DRAG_HOLD)
            for spot in through:
                (sx, sy) = screen_point(hwnd, *spot)
                moves = min(DRAG_MOVES, max(abs(sx - ax), abs(sy - ay)) // 12 + 1)  # the short pieces of a curve in a few steps
                for step in range(1, moves + 1):
                    _move_mouse(ax + round((sx - ax) * step / moves), ay + round((sy - ay) * step / moves))
                    time.sleep(DRAG_GAP)
                time.sleep(DRAG_TURN)
                ax, ay = sx, sy
            for step in range(1, DRAG_MOVES + 1):
                _move_mouse(ax + round((bx - ax) * step / DRAG_MOVES), ay + round((by - ay) * step / DRAG_MOVES))
                time.sleep(DRAG_GAP)
            time.sleep(DRAG_HOLD)  # a list or canvas takes the drop where the mouse has come to rest
        finally:
            user32.mouse_event(0x0004, 0, 0, 0, 0)   # left up
    result = _at_mouse(hwnd, *start, act, quick=True, also=[*through, end])  # it has rested at the end already, before letting go: 0.05 s and an answer from the app, not 0.15
    return {"ok": False, "error": why[0]} if why else result


def scroll(hwnd, direction, steps=5, x=500, y=500, gap=0.04, size=1):
    amount = 120 * size if direction == "up" else -120 * size
    def act():
        for _ in range(max(1, min(int(steps), 30))):
            user32.mouse_event(0x0800, 0, 0, amount & 0xFFFFFFFF, 0)   # wheel
            time.sleep(gap)
    return _at_mouse(hwnd, x, y, act)


def screenshot_png(hwnd, max_width=1600, region=None):
    """PNG of the window's area of the screen, after bringing it to the front. With region (x1, y1, x2, y2 from 0 to
    1000 across the window), only that part, at full detail: a zoom for small text."""
    with jarvis_hidden():
        return _screenshot(hwnd, max_width, region)


def _screenshot(hwnd, max_width, region=None):
    bring_to_front(hwnd)
    time.sleep(0.3)
    with clear_view(hwnd):
        return _capture(hwnd, max_width, region)


def _capture(hwnd, max_width, region=None):
    left, top, width, height = visible_rect(hwnd)
    if region:
        x1, y1, x2, y2 = (min(max(int(v), 0), 1000) for v in region)
        x1, x2, y1, y2 = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
        left, top = left + width * x1 // 1000, top + height * y1 // 1000
        width, height = max(8, width * (x2 - x1) // 1000), max(8, height * (y2 - y1) // 1000)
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

    raw = bytearray()
    data = pixels.raw
    blank = data == data[:4] * (len(data) // 4)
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
