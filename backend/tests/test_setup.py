"""Fast urPal's setup: an update never leaves a PC without urPal, keeps what was chosen, and a key with a piece missing is noticed there.

The setup is built with the C# compiler that's in Windows, as a library with -define:TESTROOT (its own folder and its own place in the registry), and
called from PowerShell."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401,E402  (first: tests never touch the real urPal data)

ROOT = Path(__file__).resolve().parents[2]
CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / r"Microsoft.NET\Framework64\v4.0.30319\csc.exe"
NEW = {"Fast urPal.exe": "new", "backend/server.py": "new", "backend/lib/more.py": "new", "extension/manifest.json": "new"}
OLD = {"Fast urPal.exe": "old", "uninstall.exe": "old", "backend/server.py": "old", "backend/gone.py": "old", "extension/manifest.json": "old"}
CALL = r"""
$ErrorActionPreference = 'Stop'
$setup = [Reflection.Assembly]::LoadFrom($env:SETUP_DLL)
$any = [Reflection.BindingFlags]'Static,Public,NonPublic'
function Setup-Call($type, $name, $with) { try { ,($setup.GetType($type).GetMethod($name, $any).Invoke($null, $with)) } catch { throw $_.Exception.GetBaseException() } }
$said = New-Object Collections.ArrayList
$report = [Action[string,int]] { param($text, $percent) [void]$said.Add("$percent $text") }
$out = @{}
"""


def written(folder, files):
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")


@unittest.skipUnless(CSC.exists() and shutil.which("powershell"), "needs Windows' own C# compiler")
class Setup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = Path(tempfile.mkdtemp(prefix="urpal-setup-"))
        cls.addClassCleanup(shutil.rmtree, cls.work, True)
        (cls.work / "uninstall.exe").write_text("new", encoding="utf-8")
        with zipfile.ZipFile(cls.work / "whole.zip", "w") as pack:
            for name, text in NEW.items():
                pack.writestr(name, text)
        # The same with its third file broken: unpacking stops in the middle, as it does when the disk is full.
        parts = (cls.work / "whole.zip").read_bytes().split(b"PK\3\4")
        (cls.work / "broken.zip").write_bytes(b"PK\3\4".join(parts[:3]) + b"PK\0\0" + b"PK\3\4".join(parts[3:]))
        for kind in ("whole", "broken"):
            built = subprocess.run([str(CSC), "-nologo", "-target:library", "-define:TESTROOT", f"-out:{cls.work / kind}.dll", f"-resource:{cls.work / kind}.zip,payload.zip",
                                    f"-resource:{cls.work / 'uninstall.exe'},uninstall.exe", f"-resource:{ROOT / 'backend/urpal.ico'},urpal.ico", "-r:System.Windows.Forms.dll", "-r:System.Drawing.dll",
                                    "-r:System.IO.Compression.dll", "-r:System.IO.Compression.FileSystem.dll", "-r:System.Core.dll",
                                    *(str(ROOT / "installer" / name) for name in ("Installer.cs", "FastSetupUi.cs", "KoiWater.cs"))], capture_output=True, text=True)
            assert built.returncode == 0, built.stdout

    def setUp(self):
        self.temp = Path(tempfile.mkdtemp(dir=self.work))
        self.programs = self.temp / "urpal-installtest/Programs"
        self.app = self.programs / "urPal-installtest"
        self.addCleanup(self.run_it, "Setup-Call Setup Remove @($true, $true, $null); [Microsoft.Win32.Registry]::CurrentUser.DeleteSubKeyTree('Software\\urPal-installtest', $false)")

    def run_it(self, code, kind="whole", **more):
        env = {**os.environ, "TEMP": str(self.temp), "TMP": str(self.temp), "SETUP_DLL": str(self.work / f"{kind}.dll"), **more}
        ran = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", CALL + code + "\n$out.said = $said; 'RESULT' + ($out | ConvertTo-Json -Compress)"],
                             capture_output=True, text=True, env=env, timeout=90)
        self.assertIn("RESULT", ran.stdout, ran.stderr[-900:])
        return json.loads(ran.stdout.rsplit("RESULT", 1)[1])

    def install(self, kind="whole", key="$null", startup="$false", before="", after=""):
        return self.run_it(f"{before}\ntry {{ $out.running = Setup-Call Setup Install @({key}, {startup}, $report) }} catch {{ $out.error = $_.Exception.Message }}\n{after}", kind)

    def there(self):
        return {str(p.relative_to(self.app)).replace("\\", "/"): p.read_text(encoding="utf-8") for p in self.app.rglob("*") if p.is_file()}

    def beside(self):
        return [p.name for p in self.programs.iterdir()]

    def test_a_new_pc(self):
        got = self.install(startup="(Setup-Call Setup AtStartup @($true))", after="$out.startup = Setup-Call Setup AtStartup @($false)")
        self.assertNotIn("error", got)
        self.assertEqual(self.there(), {**NEW, "uninstall.exe": "new"})
        self.assertEqual((self.beside(), got["running"], got["startup"]), (["urPal-installtest"], False, True))
        percents = [int(line.split()[0]) for line in got["said"]]
        self.assertEqual(percents, sorted(percents))  # the bar never goes back
        self.assertTrue((self.temp / "urpal-installtest/Start menu/urPal-installtest.lnk").exists())

    def test_an_update_leaves_nothing_of_the_old_one(self):
        written(self.app, OLD)
        written(self.programs / "urPal-installtest.setup-old", {"left/behind.txt": "by an update that was cut off"})
        self.assertNotIn("error", self.install())
        self.assertEqual(self.there(), {**NEW, "uninstall.exe": "new"})
        self.assertEqual(self.beside(), ["urPal-installtest"])

    def test_an_update_that_breaks_off_leaves_the_old_one(self):
        # It emptied the folder first: a full disk or a download with a mistake in it left the PC without urPal, and /S says nothing.
        written(self.app, OLD)
        got = self.install("broken")
        self.assertIn("error", got)
        self.assertEqual((self.there(), self.beside()), (OLD, ["urPal-installtest"]))
        self.assertFalse(any("Closing" in line for line in got["said"]))  # urPal wasn't even closed for it

    def test_a_file_that_is_in_use_puts_the_old_one_back(self):
        written(self.app, OLD)
        with_it_open = f"$held = [IO.File]::Open('{self.app / 'extension/manifest.json'}', 'Open', 'Read', 'Read')"
        self.assertIn("error", self.install(before=with_it_open, after="$held.Close()"))
        self.assertEqual((self.there(), self.beside()), (OLD, ["urPal-installtest"]))

    def test_a_folder_that_is_open_somewhere_doesnt_stop_it(self):
        # The Connect Chrome card has people open the extension's folder: File Explorer, or a program that was started in it.
        written(self.app, OLD)
        inside = subprocess.Popen(["ping", "-n", "60", "127.0.0.1"], cwd=self.app / "extension", stdout=subprocess.DEVNULL, creationflags=0x08000000)
        self.addCleanup(inside.wait)
        self.addCleanup(inside.kill)
        self.assertNotIn("error", self.install())
        self.assertEqual(self.there(), {**NEW, "uninstall.exe": "new"})

    def test_it_is_closed_only_when_the_new_one_is_ready(self):
        written(self.app, OLD)
        shutil.copy(Path(os.environ["WINDIR"]) / "System32/PING.EXE", self.app / "Fast urPal.exe")
        urpal = subprocess.Popen([str(self.app / "Fast urPal.exe"), "-n", "60", "127.0.0.1"], cwd=self.app, stdout=subprocess.DEVNULL, creationflags=0x08000000)
        self.addCleanup(urpal.kill)
        got = self.install()
        self.assertEqual((got.get("error"), got["running"]), (None, True))  # so the quiet setup starts it again
        self.assertIsNotNone(urpal.wait(5))
        self.assertGreater([n for n, line in enumerate(got["said"]) if "Closing" in line][0], 0)

    def test_an_update_from_urpal_asks_nothing(self):
        """urPal starts the new setup with /S: no window comes, wherever it was saved."""
        code = (Path(__file__).resolve().parents[2] / "installer" / "Installer.cs").read_text(encoding="utf-8")
        main = code[code.index("static int Main("):]
        self.assertIn("if (silent) return InstallQuietly();", main[:main.index("new FastSetupForm(")])

    def test_starting_with_windows_stays_as_it_was(self):
        # The setup window switched it off with each update.
        ask = "$out.new = Setup-Call Setup AtStartup @($false)\n"
        for chosen in ("$true", "$false"):
            got = self.install(startup=chosen, before=ask, after="$out.now = @((Setup-Call Setup AtStartup @($true)), (Setup-Call Setup AtStartup @($false)))")
            self.assertEqual(got["now"], [chosen == "$true"] * 2)

    def test_who_was_never_asked_gets_it_with_the_update(self):
        # Until 0.8.0 the setup window left it off and didn't ask.
        got = self.install(startup="$false", after="""$key = 'HKCU:\\Software\\urPal-installtest\\Uninstall'
$out.now = @(foreach ($was in '0.8.0', '0.7.0', '0.8.1', '0.10.0') { Set-ItemProperty $key DisplayVersion $was; Setup-Call Setup AtStartup @($true) })""")
        self.assertEqual(got["now"], [True, True, False, False])

    def test_the_first_page_asks_whether_it_starts_with_windows(self):
        """Real: it never started with Windows, and nothing had asked. Ticked on a new PC; on one that has urPal it shows how it is there now."""
        page = """$form = [Activator]::CreateInstance($setup.GetType('FastSetupForm'), $true)
$inside = [Reflection.BindingFlags]'Instance,NonPublic,Public'
function Chosen { $form.GetType().GetField('withWindows', $inside).GetValue($form) }
$tick = $form.Controls | Where-Object { $_.GetType().Name -eq 'SunsetTick' }
function Press { [void]$tick.GetType().GetMethod('OnClick', $inside).Invoke($tick, @([EventArgs]::Empty)) }
$seen = @($tick.Text, $tick.Ticked, (Chosen)); Press; $seen += $tick.Ticked, (Chosen), "$($tick.AccessibilityObject.State)"; Press; $seen += (Chosen), "$($tick.AccessibilityObject.State)"
$others = $form.Controls | Where-Object { $_ -ne $tick }
$seen += @($others | Where-Object { $_.Bounds.IntersectsWith($tick.Bounds) }).Count
$form.Dispose(); $out.seen = $seen
"""
        new = self.run_it(page)["seen"]
        self.assertEqual(new[:5] + [new[6], new[8]], ["Start with Windows", True, True, False, False, True, 0])
        self.assertEqual(("Checked" in new[5], "Checked" in new[7]), (False, True))  # said by a screen reader
        self.assertEqual(self.install(startup="$false", after=page)["seen"][1:3], [False, False])
        self.assertIn("Setup.Install(key, withWindows,", (ROOT / "installer/FastSetupUi.cs").read_text(encoding="utf-8"))


@unittest.skipUnless(CSC.exists() and shutil.which("powershell"), "needs Windows' own C# compiler")
class Key(Setup):
    """The key page asks Google about a key. Here a page of the test's own answers."""

    def setUp(self):
        super().setUp()
        test = self

        class Google(BaseHTTPRequestHandler):
            def do_GET(self):
                test.asked.append((self.path, self.headers.get("x-goog-api-key")))
                self.send_response(test.answer)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args):
                pass
        self.asked, self.answer = [], 200
        self.google = HTTPServer(("127.0.0.1", 0), Google)
        threading.Thread(target=self.google.serve_forever, daemon=True).start()
        self.addCleanup(self.google.server_close)
        self.addCleanup(self.google.shutdown)

    def state(self, key, answer=200, port=None):
        self.answer = answer
        at = f"http://127.0.0.1:{port or self.google.server_port}/v1beta/models?pageSize=1"
        return self.run_it(f"$setup.GetType('FastSetupForm').GetField('Models', $any).SetValue($null, '{at}')\n$out.state = Setup-Call FastSetupForm KeyState @('{key}')")["state"]

    def test_what_google_says(self):
        key = "made-up-key-for-the-test-0001"
        self.assertEqual([self.state(key, answer) for answer in (200, 400, 403, 500)], ["ok", "invalid", "invalid", "offline"])
        self.assertEqual(self.asked, [("/v1beta/models?pageSize=1", key)] * 4)  # in the request's header, never in the address

    def test_without_internet_it_goes_on(self):
        self.assertEqual(self.state("made-up-key-for-the-test-0001", port=9), "offline")

    def test_what_cant_be_a_key_isnt_even_sent(self):
        self.assertEqual(self.state("curl https://generativelanguage.googleapis.com and more"), "invalid")
        self.assertEqual(self.asked, [])


for name in [name for name in dir(Setup) if name.startswith("test_")]:
    setattr(Key, name, None)  # only its own

if __name__ == "__main__":
    unittest.main()
