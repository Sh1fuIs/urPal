"""What the user has copied stays theirs: urPal needs the clipboard for a moment to paste, and puts all of it back, not only a text. Tried on a real clipboard, but one of its own:
Windows has one for each "window station", and the process that runs these gets a new one, so what the user copied is never touched."""
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import desktop_apps  # noqa: E402
import ui_focus  # noqa: E402

OWN = r'''
import ctypes, json, struct, sys, threading, time
from ctypes import wintypes as w
u = ctypes.WinDLL("user32", use_last_error=True)
u.CreateWindowStationW.restype = u.CreateDesktopW.restype = w.HANDLE
u.CreateWindowStationW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p]
u.CreateDesktopW.argtypes = [w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p]
u.SetProcessWindowStation.argtypes = u.SetThreadDesktop.argtypes = [w.HANDLE]
station = u.CreateWindowStationW(None, 0, 0x37F, None)
if not station or not u.SetProcessWindowStation(station) or not u.SetThreadDesktop(u.CreateDesktopW("urpaltest", None, None, 0, 0x1FF, None)):
    print(json.dumps({"none": True})); sys.exit()  # never on the user's own
sys.path.insert(0, sys.argv[1])
import desktop_keys as k
number = lambda kind: k.user32.RegisterClipboardFormatW(kind) if isinstance(kind, str) else kind

def lay(items):
    k.open_clipboard(); k.user32.EmptyClipboard()
    for kind, data in items: k.put(number(kind), ctypes.create_string_buffer(data, len(data)))
    k.user32.CloseClipboard()

def holds(items):
    k.open_clipboard(); same = {}
    for kind, data in items:
        handle = k.user32.GetClipboardData(number(kind)) if k.user32.IsClipboardFormatAvailable(number(kind)) else None
        same[str(kind)] = bool(handle) and ctypes.string_at(k.kernel32.GlobalLock(handle), len(data)) == data
    k.user32.CloseClipboard(); return same

FILES = [(15, struct.pack("<IiiII", 20, 0, 0, 0, 1) + "C:\\a.txt\0C:\\b.txt\0\0".encode("utf-16-le")), ("Preferred DropEffect", struct.pack("<I", 2)), ("Shell IDList Array", b"x" * 40)]
PICTURE = [(8, struct.pack("<IiiHHIIiiII", 40, 800, 600, 1, 32, 0, 1920000, 0, 0, 0, 0) + b"\x10\x20\x30\xff" * 480000), ("PNG", b"\x89PNG" * 1000)]
TABLE = [(13, "a\tb\0".encode("utf-16-le")), ("HTML Format", b"<table>"), ("Rich Text Format", b"{\\rtf1 a b}"), ("Some app's own cells", b"cells" * 100)]
out = {}
for name, items in (("files", FILES), ("picture", PICTURE), ("table", TABLE), ("nothing", [])):
    lay(items); kept = k.keep_clipboard()
    k.set_clipboard("urPal's words"); pasted = k.get_clipboard()
    began = time.time(); back = k.put_back(kept)
    k.open_clipboard(); noted = k.user32.IsClipboardFormatAvailable(number("CanIncludeInClipboardHistory")); k.user32.CloseClipboard()
    out[name] = {"pasted": pasted, "back": back, "same": holds(items), "text": k.get_clipboard(), "told": bool(noted)}

lay([(13, "x\0".encode("utf-16-le")), ("DataObject", b"\1" * 8)]); out["only the app"] = holds([("DataObject", b"\1")]) and number("DataObject") in k.keep_clipboard()
k.KEEP_SIZE = 1000; lay(PICTURE); out["too big"] = list(k.keep_clipboard()); k.KEEP_SIZE = 10 ** 8
k.KEEP_TIME = -1; lay(TABLE); out["no time"] = list(k.keep_clipboard()); k.KEEP_TIME = 0.15

def app(copies, after):
    """An app whose box holds `copies`: it puts that on the clipboard a moment after ctrl+c."""
    def tap(*keys):
        if keys == ("ctrl", "c") and copies:
            threading.Timer(after, lambda: lay([(13, (copies + "\0").encode("utf-16-le"))])).start()
    k.tap = tap
lay(FILES); app("what the box holds", 0.05); began = time.time(); got = k.focused_text()
out["read"] = {"got": got, "took": time.time() - began, "same": holds(FILES)}
count, k.COPY_MOST = k.clipboard_count(), 0.2; app("", 0); got = k.focused_text(); out["empty box"] = {"got": got, "untouched": k.clipboard_count() == count}
print(json.dumps(out))
'''


class OnAClipboardOfItsOwn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", OWN, str(Path(__file__).resolve().parents[1])], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if done.returncode:
            raise AssertionError(done.stderr[-2000:])
        cls.found = json.loads(done.stdout)

    def setUp(self):
        if self.found.get("none"):
            self.skipTest("this Windows gives no window station of its own")

    def test_all_of_it_is_there_again(self):
        for name in ("files", "picture", "table"):
            got = self.found[name]
            self.assertEqual((got["pasted"], got["back"], set(got["same"].values())), ("urPal's words", True, {True}), name)
            self.assertTrue(got["told"], name)  # not a second time in Win+V
        self.assertIsNone(self.found["files"]["text"])
        self.assertEqual((self.found["nothing"]["text"], self.found["nothing"]["back"]), (None, True))

    def test_what_costs_too_much_or_means_nothing_is_left(self):
        self.assertFalse(self.found["only the app"])
        self.assertNotIn(8, self.found["too big"])
        self.assertEqual(self.found["no time"], [13])  # the first is always kept

    def test_reading_a_box_by_copying_it(self):
        read = self.found["read"]
        self.assertEqual((read["got"], set(read["same"].values())), ("what the box holds", {True}))
        self.assertLess(read["took"], 0.5)
        self.assertEqual(self.found["empty box"], {"got": None, "untouched": True})


class ABoxNobodyCanReadOut(unittest.TestCase):
    """The text is pasted, then all of the box is copied to see it: after 0.3 s, and once more when it isn't there yet. The user's own copy comes back after that, not before."""

    def paste(self, *shows, in_box=True):
        did, clock, looks = [], [0.0], list(shows)
        keys = desktop_apps.keys
        with patch.object(desktop_apps, "bring_to_front", return_value=True), patch.object(keys, "title", return_value="App"), patch.object(ui_focus, "focus_is_password", return_value=False), \
             patch.object(ui_focus, "focus_in_text_box", return_value=in_box), patch.object(desktop_apps, "by_letters", return_value=False), patch.object(desktop_apps.ui_tree, "focused_value", return_value=None), \
             patch.object(keys, "keep_clipboard", side_effect=lambda: did.append("keep") or {15: b"files"}), patch.object(keys, "put_back", side_effect=lambda kept: did.append(("back", kept))), \
             patch.object(keys, "set_clipboard", side_effect=lambda text: did.append("text") or True), patch.object(keys, "tap", side_effect=lambda *k: did.append("+".join(k))), \
             patch.object(keys, "focused_text", side_effect=lambda: did.append("read") or looks.pop(0)), patch.object(desktop_apps.user32, "GetForegroundWindow", return_value=5), \
             patch.object(desktop_apps, "screenshot_png", return_value=(b"png", False)), patch.object(desktop_apps.time, "time", side_effect=lambda: clock[0]), \
             patch.object(desktop_apps.time, "sleep", side_effect=lambda s: clock.__setitem__(0, clock[0] + s)):
            return desktop_apps.type_into(5, "me@home.test"), did, clock[0]

    def test_it_is_seen_soon(self):
        result, did, took = self.paste("me@home.test")
        self.assertTrue(result["verified"])
        self.assertEqual(did, ["keep", "text", "ctrl+v", "read", "ctrl+end", ("back", {15: b"files"})])
        self.assertLess(took, 0.45)  # it was 0.7 s and the copying's 0.2

    def test_a_slow_app_gets_its_time(self):
        result, did, took = self.paste("", "me@home.test")
        self.assertEqual((result["verified"], did.count("read"), did[-1][0]), (True, 2, "back"))
        self.assertGreaterEqual(took, desktop_apps.PASTE_WAIT)

    def test_what_never_came_is_said(self):
        result, did, _ = self.paste("other words", "other words")
        self.assertEqual((result["ok"], did.count("read")), (False, 2))
        self.assertIn("didn't land", result["error"])

    def test_where_the_cursor_may_be_anywhere_nothing_is_selected(self):
        result, did, took = self.paste(in_box=None)
        self.assertEqual((did, result["verified"]), (["keep", "text", "ctrl+v", ("back", {15: b"files"})], False))
        self.assertGreaterEqual(took, desktop_apps.PASTE_WAIT)

    def test_a_clipboard_somebody_holds_is_left_alone(self):
        did = []
        with patch.object(desktop_apps, "bring_to_front", return_value=True), patch.object(desktop_apps.keys, "title", return_value="App"), patch.object(ui_focus, "focus_is_password", return_value=False), \
             patch.object(ui_focus, "focus_in_text_box", return_value=True), patch.object(desktop_apps, "by_letters", return_value=False), patch.object(desktop_apps.keys, "keep_clipboard", return_value=None), \
             patch.object(desktop_apps.keys, "set_clipboard", side_effect=did.append), patch.object(desktop_apps.keys, "tap", side_effect=lambda *k: did.append(k)):
            result = desktop_apps.type_into(5, "me@home.test")
        self.assertEqual((result["ok"], did), (False, []))


if __name__ == "__main__":
    unittest.main()
