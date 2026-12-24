"""urPal on a PC that isn't in English, or has another keyboard."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent  # noqa: E402
import desktop_apps  # noqa: E402

APPS = {"English": (["Notepad", "Paint"], "cp437", "cp1252"), "French": (["Éditeur de caractères", "Réseau"], "cp850", "cp1252"),
        "German": (["Spiele für dich", "Notepad"], "cp850", "cp1252"), "Russian": (["Калькулятор", "Ножницы"], "cp866", "cp1251"),
        "Polish": (["Narzędzie Wycinanie"], "cp852", "cp1250"), "Turkish": (["Hesap Makinesi", "Yapışkan Notlar"], "cp857", "cp1254"),
        "Japanese": (["電卓"], "cp932", "cp932")}


def windows(names, console, ansi):
    """subprocess.run as on such a PC: PowerShell writes the console's letters unless it's told to write UTF-8, and Python
    reads them as the PC's other old letters unless it's told how."""
    def run(command, **how):
        text = json.dumps([{"Name": n, "AppID": f"id{i}"} for i, n in enumerate(names)], ensure_ascii=False)
        written = text.encode("utf-8" if "OutputEncoding" in command[-1] else console, "replace")
        return SimpleNamespace(stdout=written.decode(how.get("encoding") or ansi, how.get("errors") or "strict"))
    return run


class TheListOfApps(unittest.TestCase):
    def test_every_app_has_its_own_name_in_every_language(self):
        for language, (names, console, ansi) in APPS.items():
            with self.subTest(language), patch.object(agent.subprocess, "run", side_effect=windows(names, console, ansi)):
                self.assertEqual([a["Name"] for a in agent._read_start_apps()], names)

    def test_letters_that_cant_be_read_never_lose_the_whole_list(self):
        def run(command, **how):  # PowerShell couldn't switch
            return SimpleNamespace(stdout=b'[{"Name":"Spiele f\x81r dich","AppID":"1"},{"Name":"Notepad","AppID":"2"}]'.decode(
                how.get("encoding") or "cp1252", how.get("errors") or "strict"))
        with patch.object(agent.subprocess, "run", side_effect=run):
            self.assertIn("Notepad", [a["Name"] for a in agent._read_start_apps()])


# Where three keyboards have their signs: the key's number, and what is held with it (1 shift, 6 AltGr).
US = {**{str(i): (0x30 + i, 0) for i in range(10)}, "+": (0xBB, 1), "=": (0xBB, 0), "-": (0xBD, 0), "/": (0xBF, 0), "*": (0x38, 1),
      "(": (0x39, 1), ")": (0x30, 1), "@": (0x32, 1), ".": (0xBE, 0), "?": (0xBF, 1)}
GERMAN = {**{str(i): (0x30 + i, 0) for i in range(10)}, "+": (0xBB, 0), "*": (0xBB, 1), "=": (0x30, 1), "-": (0xBD, 0), "/": (0x37, 1),
          "(": (0x38, 1), ")": (0x39, 1), "@": (0x51, 6), ".": (0xBE, 0), "?": (0xDB, 1), "#": (0xBF, 0), "\"": (0x32, 1)}
FRENCH = {**{str(i): (0x30 + i, 1) for i in range(10)}, "=": (0xBB, 0), "+": (0xBB, 1), "-": (0x36, 0), "/": (0xBF, 1), "*": (0xDC, 0),
          "(": (0x35, 0), ")": (0xDB, 0), "@": (0x30, 6), ".": (0xBE, 1), "&": (0x31, 0), "é": (0x32, 0), "'": (0x34, 0), ";": (0xBE, 0),
          "à": (0x30, 0), "8": (0x38, 1), "_": (0x38, 0), "ç": (0x39, 0), "?": (0xBC, 1)}
HELD = {"shift": 1, "ctrl": 2, "alt": 4}


def typed(keyboard, text):
    """What an app with this keyboard gets when urPal presses these keys."""
    signs, got = {v: k for k, v in keyboard.items()}, []

    def tap(*names):
        held = sum(HELD.get(name, 0) for name in names[:-1])
        code = names[-1] if isinstance(names[-1], int) else desktop_apps.keys.VK[names[-1]]
        got.append(signs.get((code, held), "?!"))

    def scan(sign, layout):
        code, held = keyboard.get(sign, (0xFF, 0xFF))
        return code | held << 8
    user32 = desktop_apps.user32
    with patch.object(desktop_apps, "bring_to_front", return_value=True), patch.object(desktop_apps.keys, "title", return_value="Calculator"), \
         patch.object(user32, "GetForegroundWindow", return_value=5), patch.object(user32, "VkKeyScanExW", side_effect=scan), \
         patch.object(user32, "GetKeyboardLayout", return_value=0x4070407), patch.object(desktop_apps.keys, "tap", side_effect=tap), \
         patch.object(desktop_apps.time, "sleep"):
        desktop_apps.press(5, desktop_apps.parse_keys(text))
    return "".join(got)


class OtherKeyboards(unittest.TestCase):
    def test_a_sum_is_the_same_sum_on_every_keyboard(self):
        for name, keyboard in {"US": US, "German": GERMAN, "French": FRENCH}.items():
            for text, sign in (("12+144=", "12+144="), ("1 2 * 3 =", "12*3="), ("(8-2)/3=", "(8-2)/3="), ("0.5 @", "0.5@")):
                with self.subTest(f"{name}: {text}"):
                    self.assertEqual(typed(keyboard, text), sign)

    def test_the_question_mark_opens_the_shortcuts_page(self):
        self.assertEqual(typed(GERMAN, "?"), "?")

    def test_shortcuts_stay_as_they_were(self):
        for text in ("ctrl+s", "ctrl+=", "shift+2", "k", "enter", "ctrl+shift+t", "f5"):
            combo, = desktop_apps.parse_keys(text)
            with patch.object(desktop_apps.user32, "VkKeyScanExW", side_effect=AssertionError("not looked up")):
                self.assertIs(desktop_apps.on_this_keyboard(combo, 5), combo)

    def test_a_sign_this_keyboard_hasnt_got_is_pressed_as_before(self):
        with patch.object(desktop_apps.user32, "VkKeyScanExW", return_value=-1):
            self.assertEqual(desktop_apps.on_this_keyboard(desktop_apps.parse_keys("+")[0], 5), ("shift", "="))


if __name__ == "__main__":
    unittest.main()
