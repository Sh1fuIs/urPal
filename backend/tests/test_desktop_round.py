"""From a live run on a real desktop: Settings was invisible to urPal, Paint's own File menu blocked its clicks,
harmless looking needed cards (a registry value, opening a folder, a Python script that only lists files), and the
final check called correct work "Not confirmed"."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import desktop_apps

HOME = Path.home()
NOTHING = lambda *a, **k: None  # noqa: E731


class Windows(unittest.TestCase):
    def test_the_real_settings_app_is_listed_and_hidden_frames_are_not(self):
        titles = {1: "Settings", 2: "Settings", 3: "Calculator"}
        with patch.object(desktop_apps.keys, "windows", side_effect=lambda match: [h for h in titles if match(titles[h], "applicationframehost.exe")]), \
             patch.object(desktop_apps, "cloaked", side_effect=lambda h: h == 2), \
             patch.object(desktop_apps.user32, "GetWindowRect", side_effect=lambda h, r: setattr(r._obj, "right", 900) or setattr(r._obj, "bottom", 700)):
            self.assertEqual(desktop_apps.all_windows(), [1, 3])

    def test_an_apps_own_menu_is_part_of_it_another_app_is_not(self):
        def pid(h, out):
            out._obj.value = {10: 1, 11: 1, 12: 1, 20: 2}[h]
        def title(h):
            return {11: "Pop-upHost", 12: "Settings", 20: "Pop-upHost"}.get(h, "Paint")
        with patch.object(desktop_apps.user32, "GetAncestor", return_value=0), \
             patch.object(desktop_apps.user32, "GetWindowThreadProcessId", side_effect=pid), \
             patch.object(desktop_apps.user32, "GetClassNameW", side_effect=lambda h, b, n: None), \
             patch.object(desktop_apps.keys, "title", side_effect=title):
            self.assertTrue(desktop_apps.own_popup(11, 10))   # Paint's File menu
            self.assertFalse(desktop_apps.own_popup(12, 10))  # another window in the same host process
            self.assertFalse(desktop_apps.own_popup(20, 10))  # another app's popup
            self.assertFalse(desktop_apps.own_popup(0, 10))


class NoCardForLooking(unittest.TestCase):
    def test_reading_a_registry_value(self):
        self.assertTrue(agent.reads_only(r'Get-ItemProperty -Path "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize"'))
        self.assertFalse(agent.reads_only(r"Set-ItemProperty HKCU:\x -Name a -Value 1"))
        self.assertFalse(agent.reads_only(r"Remove-Item HKCU:\Software\x"))

    def test_opening_a_folder_or_settings_page(self):
        downloads = HOME / "Downloads"
        downloads.mkdir(exist_ok=True)
        for command, place in [(f'start explorer "{downloads}"', str(downloads)), ("Start-Process ms-settings:colors", "ms-settings:colors"),
                               ('Start-Process "ms-settings:"', "ms-settings:"), (f"explorer.exe {downloads}", str(downloads)),
                               (r'start explorer "$env:USERPROFILE\Downloads"', str(downloads))]:
            self.assertEqual(agent.opens_place(command), place, command)
        for command in [f'ii "{downloads}\\setup.exe"', r"start explorer C:\Windows\System32", f'start explorer "{downloads}"; Remove-Item y',
                        "Start-Process ms-settings:colors; calc", "Start-Process notepad", f"Start-Process {downloads}\\x.bat"]:
            self.assertIsNone(agent.opens_place(command), command)
        with patch.object(agent.os, "startfile") as opened, patch.object(agent, "ask_approval") as card, \
             patch.object(agent, "log_line"), patch.object(agent.answer_memory, "record_action"):
            result = agent.dispatch("run_powershell", {"command": "Start-Process ms-settings:colors"}, NOTHING, "p")
        opened.assert_called_once_with("ms-settings:colors")
        card.assert_not_called()
        self.assertTrue(result["ok"])

    # The scripts Gemini really wrote in the live runs.
    LOOKING = [
        'import os\ndownloads = r"C:\\Users\\me\\Downloads"\nfiles = [os.path.join(downloads, f) for f in os.listdir(downloads)]\n'
        'files = [f for f in files if os.path.isfile(f)]\nnewest = max(files, key=os.path.getmtime)\nprint(os.path.basename(newest))',
        'import os\ndownloads_path = os.path.expanduser("~/Downloads")\nprint("Contents of Downloads:", os.listdir(downloads_path))',
        'import csv\nfrom collections import defaultdict\nt = defaultdict(int)\nwith open(r"C:\\Users\\me\\Documents\\sales.csv") as f:\n'
        '    for row in csv.DictReader(f):\n        t[row["region"]] += int(row["amount"])\nprint(dict(t))',
        'from pathlib import Path\nfor p in sorted(Path.home().joinpath("Pictures").rglob("*.jpg"), key=lambda p: p.stat().st_mtime):\n    print(p.name)',
        'import platform\nprint(platform.system(), platform.release())',
    ]
    CHANGING = [
        'import os\nos.remove("x")', 'import os\nos.system("del x")', 'import shutil\nshutil.rmtree("x")',
        'from pathlib import Path\nPath("x").unlink()', 'open("x", "w").write("y")', 'open("x", mode)', 'open("x", **kw)',
        'import os\nr = os.remove\nr("x")', 'getattr(__import__("os"), "remove")("x")', 'import subprocess\nsubprocess.run("x")',
        'import ctypes', 'import os\nos.rename("a", "b")', 'from pathlib import Path\nPath("a").replace("b")',
        'import os\nf = [os.remove][0]\nf("x")', 'print(().__class__)', 'import os\nos.startfile("x.exe")',
        'from os import remove\nremove("x")', 'from pathlib import Path\nPath("x").write_text("y")', 'import urllib.request',
        'open(r"C:\\Users\\me\\.ssh\\id_rsa").read()', 'import zipfile\nzipfile.ZipFile("a.zip", "w")',
        'import os\nsorted(["a"], key=os.remove)', 'import os\nlist(map(os.unlink, ["a"]))', 'import os\nprint(os.environ)',
        'from pathlib import Path\nlist(map(Path.unlink, [Path("a")]))', 'class A:\n    pass', 'exec("x")',
        'import os\nos.system("x") if 0 else None', 'import zipfile\nzipfile.ZipFile("a.zip").extractall()',
        'import os\nprint(os.listdir(r"C:\\Windows\\System32\\config"))',
    ]

    def test_a_python_script_that_only_looks(self):
        for code in self.LOOKING:
            code = code.replace("C:\\Users\\me", str(HOME))  # the user's own folder on this PC
            self.assertTrue(agent.python_reads_only(code), code)
        for code in self.CHANGING:
            self.assertFalse(agent.python_reads_only(code), code)

    def test_it_runs_without_a_card(self):
        with patch.object(agent, "ask_approval") as card, patch.object(agent, "log_line"), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "run_process", return_value={"ok": True, "output": "a.docx"}) as ran:
            result = agent.dispatch("run_python", {"code": self.LOOKING[1], "explanation": "x"}, NOTHING, "p")
        card.assert_not_called()
        ran.assert_called_once()
        self.assertTrue(result["ok"])
        with patch.object(agent, "ask_approval", return_value=False) as card, patch.object(agent, "log_line"):
            agent.dispatch("run_python", {"code": self.CHANGING[0], "explanation": "x"}, NOTHING, "p")
        card.assert_called_once()


class FinalCheck(unittest.TestCase):
    def test_the_check_knows_newer_results_win_and_digit_grouping(self):
        self.assertIn("newer and wins over an older screenshot", agent.CHECK_SYSTEM)
        self.assertIn("70,06,652", agent.CHECK_SYSTEM)


if __name__ == "__main__":
    unittest.main()
