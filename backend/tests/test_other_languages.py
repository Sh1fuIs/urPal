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


if __name__ == "__main__":
    unittest.main()
