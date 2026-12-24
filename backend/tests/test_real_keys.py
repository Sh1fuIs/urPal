"""The keys urPal presses reach the app as the keys a person would press."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import desktop_apps  # noqa: E402  (adds the names of the keys)
import desktop_keys  # noqa: E402

SHIFT, UP = 0x10, 2


def on_windows(events):
    """What an app gets with NumLock on, as Windows does it: a key of the number pad pressed while shift is down has shift let go
    around it. Gives (key, was shift down) for each press."""
    held, got = set(), []
    for key, flags in events:
        if flags & UP:
            held.discard(key)
            continue
        number_pad = (key in range(0x21, 0x29) or key in (0x2D, 0x2E)) and not flags & 1
        got.append((key, SHIFT in held and not number_pad))
        held.add(key)
    return got


def pressed(*keys):
    events = []
    with patch.object(desktop_keys.user32, "keybd_event", lambda code, scan, flags, extra: events.append((code, flags))), \
         patch.object(desktop_keys.time, "sleep"):
        desktop_keys.tap(*keys)
    return events


class ShiftAndAnArrow(unittest.TestCase):
    def test_they_select(self):
        for name in ("left", "right", "up", "down", "home", "end", "pageup", "pagedown", "delete", "insert"):
            with self.subTest(name):
                self.assertEqual(on_windows(pressed("shift", name))[-1], (desktop_keys.VK[name], True))

    def test_every_key_pressed_is_let_go_as_the_same_key(self):
        for keys in (("ctrl", "shift", "end"), ("ctrl", "a"), ("shift", "delete")):
            events = pressed(*keys)
            down = sorted((k, f & 1) for k, f in events if not f & UP)
            up = sorted((k, f & 1) for k, f in events if f & UP)
            self.assertEqual(down, up)

    def test_other_keys_are_as_they_were(self):
        self.assertEqual(pressed("ctrl", "enter"), [(0x11, 0), (0x0D, 0), (0x0D, UP), (0x11, UP)])


class WhatUrpalPutsOnTheClipboard(unittest.TestCase):
    """It's only there for a moment, for the app to paste. Windows keeps every copied text in Win+V unless it's told not to."""

    def test_windows_is_told_not_to_keep_it(self):
        put, names = [], {}
        with patch.object(desktop_keys, "open_clipboard", return_value=True), \
             patch.object(desktop_keys.user32, "EmptyClipboard"), patch.object(desktop_keys.user32, "CloseClipboard"), \
             patch.object(desktop_keys.user32, "RegisterClipboardFormatW", lambda name: names.setdefault(name, 0xC000 + len(names)), create=True), \
             patch.object(desktop_keys, "put", lambda kind, data: put.append((kind, data.value)) or True, create=True):
            self.assertTrue(desktop_keys.set_clipboard("a password"))
        self.assertEqual(put[0], (desktop_keys.CF_UNICODETEXT, "a password"))
        for name in ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard", "ExcludeClipboardContentFromMonitorProcessing"):
            self.assertIn((names[name], 0), put)


if __name__ == "__main__":
    unittest.main()
