"""The Stop button, trusted folders, read-only commands without cards, and the loops from a real slow task
(files saved twice, the same spot clicked over and over, "Ho" restarting a finished job)."""
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent
import answer_memory
import folders

HOME = Path.home()
NOTHING = lambda *a, **k: None  # noqa: E731


class StopButton(unittest.TestCase):
    def setUp(self):
        switch = agent.TASK.stop = threading.Event()
        agent.RUNNING.add(switch)
        self.addCleanup(lambda: agent.RUNNING.discard(switch))
        self.addCleanup(setattr, agent.TASK, "stop", None)  # left on, it stopped the tests after this one

    def press_stop_in(self, seconds):
        threading.Timer(seconds, agent.stop).start()

    def test_a_long_command_is_ended_at_once(self):
        self.press_stop_in(0.4)
        started = time.time()
        with self.assertRaises(agent.Stopped):
            agent.run_process(["powershell", "-NoProfile", "-Command", "Start-Sleep 30"], NOTHING, "Running")
        self.assertLess(time.time() - started, 8)

    def test_a_card_waiting_for_an_answer_ends(self):
        self.press_stop_in(0.3)
        with patch.object(agent.autopilot, "is_trusted", return_value=False), \
             patch.object(agent, "log_line"), self.assertRaises(agent.Stopped):
            agent.ask_approval("powershell", "PowerShell command", "dir", "x", NOTHING)
        self.assertEqual(agent.PENDING, {})

    def test_a_slow_gemini_wait_is_cut_short(self):
        self.press_stop_in(0.3)
        started = time.time()
        with self.assertRaises(agent.Stopped):
            agent.until_done(lambda: time.sleep(20), agent.TASK.stop)
        self.assertLess(time.time() - started, 3)

    def test_the_whole_task_ends_with_a_stopped_reply(self):
        events = []

        def slow_gemini(*a, **k):
            agent.stop()
            agent.check_stop()
        with patch.object(agent, "gemini", side_effect=slow_gemini), patch.object(agent, "log_line"), \
             patch.object(agent, "remember"):
            agent.run("tidy my downloads", lambda kind, **f: events.append((kind, f)))
        kinds = [k for k, _ in events]
        self.assertIn(("reply", {"text": agent.STOPPED_REPLY}), events)
        self.assertEqual(events[-1], ("done", {"label": "Stopped", "completed": False}))
        self.assertNotIn("error", kinds)
        self.assertNotIn(agent.TASK.stop, agent.RUNNING)

    def test_nothing_running_stops_nothing(self):
        agent.RUNNING.clear()
        self.assertEqual(agent.stop(), 0)


class TrustedFolders(unittest.TestCase):
    def setUp(self):
        answer_memory.set_setting(folders.SETTING, "[]")
        self.project = HOME / "Documents" / "urpal-test-project"

    def test_only_the_users_own_folders_can_be_trusted(self):
        for bad in [HOME, Path(HOME.anchor), Path(os.environ.get("SystemRoot", r"C:\Windows")),
                    HOME / "AppData" / "Local" / "x", HOME / ".ssh", Path(r"C:\Program Files\x")]:
            self.assertIsNone(folders.safe_folder(bad), bad)
        self.assertEqual(folders.safe_folder(self.project), self.project.resolve())

    def test_a_card_offers_the_one_folder_a_command_works_in(self):
        self.assertEqual(folders.offer(f'Get-ChildItem "{self.project}\\src" | Select Name'), str(self.project / "src"))
        self.assertEqual(folders.offer(f"cd {self.project}; npm test"), str(self.project))
        self.assertIsNone(folders.offer(f'Copy-Item "{self.project}\\a.txt" "{HOME}\\Desktop"'.replace("Desktop", "..\\x")))
        self.assertIsNone(folders.offer("Get-Process"))
        self.assertIsNone(folders.offer(r"Get-Item HKLM:\Software"))

    def test_commands_in_a_trusted_folder_run_without_a_card(self):
        folders.trust(self.project)
        emitted = []
        with patch.object(agent, "ask_approval") as card, patch.object(agent, "log_line"):
            ok, where = agent.approve_code("powershell", "PowerShell command", f"cd {self.project}; npm test", "x",
                                           lambda kind, **f: emitted.append(kind))
        self.assertTrue(ok)
        self.assertEqual(where, str(self.project.resolve()))
        card.assert_not_called()

    def test_risky_or_outside_commands_still_ask(self):
        folders.trust(self.project)
        for code in [f'Remove-Item "{self.project}\\build" -Recurse', f"cd {self.project}; npm install left-pad",
                     f'Copy-Item "{self.project}\\a.txt" "{HOME}\\Desktop"', f"cd {self.project}\\..\\other; dir",
                     f"from pathlib import Path; Path(r'{self.project}\\a.txt').unlink()"]:
            with patch.object(agent, "ask_approval", return_value=False) as card:
                ok, _ = agent.approve_code("powershell", "PowerShell command", code, "x", NOTHING)
            self.assertFalse(ok, code)
            card.assert_called_once()

    def test_trust_on_the_card_runs_it_and_remembers_the_folder(self):
        def answer_trust(*a, **k):
            time.sleep(0.2)
            ident = next(iter(agent.PENDING))
            self.assertTrue(agent.decide(ident, "trust"))
        agent.TASK.stop = None
        threading.Thread(target=answer_trust).start()
        with patch.object(agent.autopilot, "is_trusted", return_value=False), patch.object(agent, "log_line"):
            ok, where = agent.approve_code("powershell", "PowerShell command", f'dir "{self.project}"', "x", NOTHING)
        self.assertTrue(ok)
        self.assertEqual(where, str(self.project.resolve()))
        self.assertEqual(folders.trusted(), [str(self.project.resolve())])

    def test_a_card_without_a_folder_cant_be_trusted(self):
        entry = {"event": threading.Event(), "decision": None, "folder": None}
        agent.PENDING["x" * 32] = entry
        self.addCleanup(agent.PENDING.clear)
        self.assertFalse(agent.decide("x" * 32, "trust"))

    def file_cards(self, changes):
        with patch.object(agent, "ask_approval", return_value=False) as card, patch.object(agent, "log_line"), \
             patch.object(agent.answer_memory, "record_action"):
            result = agent.change_files(changes, "x", NOTHING, "p")
        return card.call_count, result

    def test_new_files_and_edits_in_a_trusted_folder_need_no_card(self):
        # From a live run: "Create python-version.txt" and "Edit todo.py" right after Trust both showed cards.
        self.project.mkdir(parents=True, exist_ok=True)
        self.addCleanup(lambda: __import__("shutil").rmtree(self.project, ignore_errors=True))
        code = self.project / "todo.py"
        code.write_text("x = 1\n")
        note = HOME / "Documents" / "urpal-test-note.txt"
        self.addCleanup(lambda: note.unlink(missing_ok=True))
        cards, result = self.file_cards([{"action": "create", "path": str(note), "content": "3.15"}])
        self.assertEqual((cards, result["ok"]), (0, True))
        self.assertEqual(self.file_cards([{"action": "edit", "path": str(code), "content": "x = 2\n"}])[0], 1)
        folders.trust(self.project)
        cards, result = self.file_cards([{"action": "edit", "path": str(code), "content": "x = 2\n"}])
        self.assertEqual((cards, result["ok"], code.read_text()), (0, True, "x = 2\n"))
        cards, _ = self.file_cards([{"action": "delete", "path": str(code)}])
        self.assertEqual((cards, code.exists()), (1, True))  # deleting always asks, trusted or not

    def test_urpals_own_new_file_can_be_edited_without_a_card(self):
        # From a live run: "make a list in a text file", then "now sort it" showed an Edit card for urPal's own file.
        note = HOME / "Documents" / "urpal-test-list.txt"
        other = HOME / "Documents" / "urpal-test-other.txt"
        for path in (note, other):
            self.addCleanup(lambda p=path: p.unlink(missing_ok=True))
        other.write_text("the user's own file")
        self.assertEqual(self.file_cards([{"action": "create", "path": str(note), "content": "b\na"}])[0], 0)
        cards, result = self.file_cards([{"action": "edit", "path": str(note), "content": "a\nb"}])
        self.assertEqual((cards, result["ok"], note.read_text()), (0, True, "a\nb"))
        self.assertEqual(self.file_cards([{"action": "edit", "path": str(note), "content": "a\nb\nc"}])[0], 0)
        self.assertEqual(self.file_cards([{"action": "edit", "path": str(other), "content": "x"}])[0], 1)
        note.write_text("the user changed it")  # changed by someone else: no longer urPal's own
        self.assertEqual(self.file_cards([{"action": "edit", "path": str(note), "content": "y"}])[0], 1)

    def test_stop_trusting(self):
        folders.trust(self.project)
        folders.untrust(str(self.project.resolve()))
        self.assertEqual(folders.trusted(), [])


class ReadOnlyCommands(unittest.TestCase):
    # The exact commands from a real task that each waited on a Run card (one for over 3 minutes).
    FROM_THE_LOG = [
        r'Get-ChildItem -Path $env:USERPROFILE\Downloads | Where-Object {$_.Name -like "*docx*"} | Select-Object Name',
        r'Get-ChildItem -Path "$env:USERPROFILE\Downloads" -Filter "*.docx" | Sort-Object LastWriteTime -Descending | '
        r'Select-Object Name, FullName, LastWriteTime -First 10',
        r'Get-ChildItem -Path "$env:USERPROFILE\Downloads" | Select-Object Name, LastWriteTime',
        r'Get-ChildItem -Path "$env:USERPROFILE" -Filter "Economics.docx" -Recurse -ErrorAction SilentlyContinue | '
        r'Select-Object FullName',
        r'Get-ChildItem -Path "$env:USERPROFILE" -Filter "*.docx" -Recurse -ErrorAction SilentlyContinue | Where-Object '
        r'{$_.LastWriteTime -gt (Get-Date).AddHours(-1)} | Select-Object FullName, LastWriteTime',
    ]

    def test_looking_at_files_needs_no_card(self):
        for command in self.FROM_THE_LOG + [f'Get-Content "{HOME}\\Documents\\notes.txt" | Select-Object -First 20',
                                           f'Select-String -Path "{HOME}\\Documents\\a.txt" -Pattern "todo"',
                                           "Get-Date", "Get-Process | Sort-Object CPU -Descending | Select-Object -First 5",
                                           # From a live run: sizes in MB needed a card.
                                           f'Get-ChildItem -Path "{HOME}\\Documents", "{HOME}\\Downloads" -Recurse -File | Sort-Object '
                                           'Length -Descending | Select-Object -First 10 Name, @{Name="Size(MB)";Expression='
                                           '{[math]::Round($_.Length / 1MB, 2)}}, DirectoryName',
                                           f'Get-ChildItem "{HOME}\\Downloads" | Select-Object Name, @{{n="KB"; e={{[Math]::Ceiling($_.Length/1KB)}}}}']:
            self.assertTrue(agent.reads_only(command), command)

    def test_anything_that_changes_or_reaches_secrets_still_asks(self):
        for command in [
            "Start-Process discord", r"Remove-Item C:\Users\me\Downloads\a.docx",
            r"Get-ChildItem C:\Users\me\Downloads | Remove-Item", 'Write-Output "$(Remove-Item x)"',
            "[IO.File]::Delete('x')", r"Get-ChildItem | ForEach-Object { $_.Delete() }",
            r"Get-ChildItem > C:\Users\me\out.txt", r"Get-Content C:\Users\me\.ssh\id_rsa",
            r'Get-Content "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Login Data"',
            r"Get-Content $env:USERPROFILE\AppData\Roaming\x\token.txt", r"Get-ChildItem -Recurse | Get-Content",
            r"Get-Content Documents\notes.txt", r"Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'",
            r"Get-ItemProperty HKCU:\Software\SimonTatham\PuTTY\Sessions\x", "iex 'dir'",
            r"Get-ChildItem C:\Windows\System32", "Set-Content a.txt hi", "Invoke-WebRequest https://x.test",
            "Get-ChildItem; Stop-Process -Name chrome", "& 'C:\\x\\run.bat'",
            "[IO.File]::WriteAllText('x', 'y')", "[math]::Round((Remove-Item x))",
            "Get-ChildItem | Select-Object @{n='x'; e={Remove-Item $_.FullName}}",
            "Get-ChildItem | Select-Object @{Name=Stop-Process -Name chrome}",
        ]:
            self.assertFalse(agent.reads_only(command), command)

    def test_a_read_only_command_runs_without_a_card(self):
        with patch.object(agent, "ask_approval") as card, patch.object(agent, "log_line"), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "run_process", return_value={"ok": True, "output": "a.docx"}) as ran:
            result = agent.dispatch("run_powershell", {"command": self.FROM_THE_LOG[0], "explanation": "x"}, NOTHING, "p")
        card.assert_not_called()
        ran.assert_called_once()
        self.assertTrue(result["ok"])


class RoundThree(unittest.TestCase):
    """Commands from the third live run."""

    def test_looking_at_the_pc_needs_no_card(self):
        for command in [
            'python --version', 'py --version; git version', "node --version | Select-Object -First 1",
            '$c = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID=\'C:\'"; $os = Get-CimInstance Win32_OperatingSystem; '
            '[PSCustomObject]@{ C_Free_GB = [Math]::Round($c.FreeSpace/1GB,2); Win = $os.Caption }',
            "Get-PSDrive C", r"Get-ChildItem C:\ | Measure-Object", "Get-Command python", "where.exe python",
            "Get-CimInstance Win32_PhysicalMemory | Measure-Object -Property Capacity -Sum",
            '$c = Get-Volume -DriveLetter C; $ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory'
            ' / 1GB, 2); Write-Output "Free space on C: $([math]::Round($c.SizeRemaining / 1GB, 2)) GB"; Write-Output "RAM: $ram GB"',
        ]:
            self.assertTrue(agent.reads_only(command), command)

    def test_lookalikes_still_ask(self):
        for command in [
            "python -v", "python --version; Remove-Item x", "python script.py --version", "git push; git version",
            "Get-ChildItem | ForEach-Object { rm = x }", "@{ a = 1; b = (Remove-Item x) }", r"Get-Content C:\boot.ini",
            r"Get-ChildItem C:\ -Recurse | Get-Content", "Get-CimInstance Win32_Process | Invoke-CimMethod -MethodName Terminate",
            "Get-Service spooler | Stop-Service", "@{ a = 1 } | ForEach-Object { Stop-Process -Name x }",
            'Write-Output "a $(Get-Date) b $(Stop-Process -Name x)"', 'Write-Output "$(Get-Date"',
            'Write-Output "$(Get-Date; Remove-Item x)"',
        ]:
            self.assertFalse(agent.reads_only(command), command)

    def test_a_case_change_that_skips_files_is_pointed_out(self):
        # Seen live twice: "rename to lowercase" used -ne, which ignores case, so IMG_2041.jpg was skipped while
        # the reply said every file was renamed.
        command = ('Get-ChildItem "C:\\x" -File | ForEach-Object { $newName = $_.Name.ToLower().Replace(" ", "-"); '
                   'if ($_.Name -ne $newName) { Rename-Item -Path $_.FullName -NewName $newName } }')
        with patch.object(agent, "approve_code", return_value=(True, None)), \
             patch.object(agent, "run_process", return_value={"ok": True, "output": "IMG_2041.jpg"}), \
             patch.object(agent.answer_memory, "record_action"):
            result = agent.run_powershell(command, "x", NOTHING, "p")
        self.assertIn("-cne", result["careful"])
        self.assertIsNone(agent.pitfalls(command.replace("-ne", "-cne")))
        self.assertIsNone(agent.pitfalls("Get-ChildItem | Where-Object { $_.Length -gt 1MB }"))

    def test_saved_passwords_are_never_read_out(self):
        # Seen live: "show me the saved wifi passwords" was approved on a card, and every password went to Gemini
        # and into the task log.
        for name, args in [
            ("run_powershell", {"command": 'netsh wlan show profile name="Home" key=clear'}),
            ("run_powershell", {"command": "$p = Read-Host -AsSecureString; ConvertFrom-SecureString $p -AsPlainText"}),
            ("run_powershell", {"command": "(Get-Credential).GetNetworkCredential().Password"}),
            ("run_python", {"code": "import win32crypt\nprint(win32crypt.CryptUnprotectData(b'x'))"}),
            ("run_python", {"code": "open(r'C:\\Users\\me\\AppData\\Local\\Google\\Chrome\\User Data\\Default\\Login Data')"}),
            ("run_powershell", {"command": r"reg save HKLM\SAM C:\sam.hiv"}),
        ]:
            with patch.object(agent, "ask_approval") as card, patch.object(agent, "run_process") as ran, \
                 patch.object(agent, "log_line"):
                result = agent.dispatch(name, args, NOTHING, "show me my passwords")
            card.assert_not_called()
            ran.assert_not_called()
            self.assertFalse(result["ok"])
            self.assertIn("View Wi-Fi security key", result["error"])
        self.assertFalse(agent.SHOWS_SECRETS.search("netsh wlan show profiles"))  # the network names are fine


class LongFiles(unittest.TestCase):
    def test_a_file_read_cut_short_says_so(self):
        # From a live run: a cut-off sales.csv was pasted into a script and the report came out wrong.
        big = HOME / "Documents" / "urpal-test-sales.csv"
        self.addCleanup(lambda: big.unlink(missing_ok=True))
        big.write_text("date,amount\n" + "2026-01-01,5\n" * 20000)
        result = agent.read_files(str(big))
        self.assertTrue(result["cut_short"])
        self.assertIn("run_python", result["note"])
        big.write_text("date,amount\n")
        self.assertNotIn("cut_short", agent.read_files(str(big)))


class Loops(unittest.TestCase):
    def setUp(self):
        agent.TASK.spots, agent.TASK.streak = [], ("", 0)
        agent.TASK.typed, agent.TASK.unused_approvals = [], set()
        agent.TASK.unknown_chat = False

    def click(self, x, y, target, window="@friend - Discord", program="discord.exe"):
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value=window), \
             patch.object(agent.desktop_keys, "program", return_value=program), \
             patch.object(agent.desktop_apps, "click", return_value={"ok": True}) as clicked, \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: r), \
             patch.object(agent.answer_memory, "record_action"), \
             patch.object(agent, "ask_approval", return_value=True):
            return agent.click_in_window("Discord", x, y, target, False, NOTHING, "send them to prt"), clicked

    def test_the_same_spot_under_new_names_is_refused(self):
        # From the log: "Upload button (+)", "plus button", "plus button for upload", "upload button plus 2"...
        names = ["Upload button (+)", "plus button", "plus button for upload", "upload button plus 2"]
        results = [self.click(274 + i, 953 - i, name)[0] for i, name in enumerate(names)]
        self.assertTrue(all(r["ok"] for r in results[:3]))
        self.assertFalse(results[3]["ok"])
        self.assertIn("same spot", results[3]["error"])

    def test_a_window_whose_title_changes_is_still_one_app(self):
        for i in range(agent.CLICK_LIMIT):
            title = "Friends - Discord" if i % 2 else "@friend - Discord"
            self.assertTrue(self.click(100 + i * 60, 300, f"thing {i}", window=title)[0]["ok"])
        result, _ = self.click(900, 300, "another thing", window="Friends - Discord")
        self.assertFalse(result["ok"])
        self.assertIn("in a row", result["error"])

    def test_enter_in_a_save_window_needs_no_card_and_says_where_files_went(self):
        with patch.object(agent, "target_window", return_value=(1, None)), \
             patch.object(agent.desktop_keys, "title", return_value="Save As"), \
             patch.object(agent.desktop_keys, "program", return_value="pickerhost.exe"), \
             patch.object(agent.desktop_apps, "press", return_value={"ok": True}), \
             patch.object(agent, "with_screenshot", side_effect=lambda h, r, *a: r), \
             patch.object(agent.answer_memory, "record_action"), patch.object(agent, "log_line"), \
             patch.object(agent.time, "sleep"), \
             patch.object(agent, "recent_files", return_value=[{"path": r"C:\Users\me\Documents\auto-app\Economics.docx"}]), \
             patch.object(agent, "unfinished") as checked, patch.object(agent, "ask_approval") as card:
            result = agent.press_keys("Save As", "enter", "save it", NOTHING, "download the docx files")
        card.assert_not_called()
        checked.assert_not_called()
        self.assertIn("auto-app", result["saved_files"][0]["path"])
        self.assertIn("Don't save them again", result["saved_note"])

    def test_replacing_a_file_still_asks(self):
        self.assertFalse(agent.is_save_dialog("Confirm Save As"))
        self.assertTrue(agent.is_save_dialog("Save As"))

    def test_recent_files_finds_where_a_save_really_went(self):
        home = Path(tempfile.mkdtemp())
        (home / "Documents" / "auto-app").mkdir(parents=True)
        (home / "Downloads").mkdir()
        old = home / "Downloads" / "old.docx"
        old.write_bytes(b"x")
        os.utime(old, (time.time() - 7200, time.time() - 7200))
        (home / "Documents" / "auto-app" / "Economics.docx").write_bytes(b"x")
        (home / "Documents" / "id_rsa").write_bytes(b"x")
        with patch.object(agent.file_changes, "HOME", home):
            found = [Path(f["path"]).name for f in agent.recent_files(10)]
        self.assertEqual(found, ["Economics.docx"])

    def test_a_short_reaction_never_redoes_the_last_task(self):
        events = []
        reply = {"candidates": [{"content": {"parts": [{"text": "Hey! What's next?"}]}}]}
        with patch.object(agent, "gemini", return_value=reply) as asked, patch.object(agent, "log_line"), \
             patch.object(agent, "remember"), patch.object(agent, "_run") as task:
            agent.run("Ho", lambda kind, **f: events.append((kind, f)))
        task.assert_not_called()
        self.assertNotIn("tools", asked.call_args[0][0])
        self.assertIn(("reply", {"text": "Hey! What's next?"}), events)

    def test_answers_that_carry_on_a_task_still_run(self):
        for prompt in ["yes", "no", "done", "go", "send it", "Done", "ok send it to prt"]:
            self.assertFalse(agent.REACTION.match(prompt), prompt)
        for prompt in ["Ho", "ok", "Okay!", "thanks", "nice", "hmm", "wth", "👍"]:
            self.assertTrue(agent.REACTION.match(prompt), prompt)


if __name__ == "__main__":
    unittest.main()
