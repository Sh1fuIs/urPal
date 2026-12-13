// Setup and uninstaller for urPal.
//
// Built twice from this file (see installer/build.ps1):
//   uninstall.exe  - no payload: removes urPal.
//   urPal-Setup.exe - embeds the app as "payload.zip" and uninstall.exe, and installs for the current
//                    user only (no admin): %LOCALAPPDATA%\Programs\urPal
// On Windows the app is plain "urPal" (Start menu, Apps list, file names), so it's easy to search for;
// the ur~Pal wordmark with its wave is only drawn inside the app and this setup window.
// The Gemini key, history and settings stay in %LOCALAPPDATA%\Jarvis (the name from before the rename),
// so updates and reinstalls keep them.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("urPal Setup")]
[assembly: AssemblyProduct("urPal")]
[assembly: AssemblyCompany("Sh1fuIs")]
[assembly: AssemblyVersion("0.8.10.0")]

static class Setup {
    public const string Name = "urPal";
    public const string Version = "0.8.10";
    public const string Exe = "urPal.exe";
    const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\" + Name;
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    // Installs from before the rename: moved over (and cleaned up) by the next install.
    const string OldName = "E.A.S.Y-J.A.R.V.I.S";

    static readonly string Programs = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs");
    public static readonly string InstallDir = Path.Combine(Programs, Name);
    static readonly string OldInstallDir = Path.Combine(Programs, OldName);
    public static readonly string DataDir = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Jarvis");
    public static readonly string KeyFile = Path.Combine(DataDir, "api_key.txt");
    static readonly string StartMenu = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
    static readonly string Shortcut = Path.Combine(StartMenu, Name + ".lnk");
    static readonly string OldShortcut = Path.Combine(StartMenu, OldName + ".lnk");

    public static Stream Resource(string name) {
        return Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
    }

    public static Icon Logo() {
        using (var stream = Resource("urpal.ico"))
            return stream != null ? new Icon(stream) : SystemIcons.Application;
    }

    [STAThread]
    static void Main(string[] args) {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool hasPayload = Resource("payload.zip") != null;
        if (args.Length >= 2 && args[0] == "/remove") {         // second stage, running from %TEMP%
            Remove(args.Length > 2 && args[2] == "all");
            DeleteSelfLater();
            return;
        }
        if (!hasPayload || (args.Length > 0 && args[0] == "/uninstall")) {
            AskAndUninstall();
            return;
        }
        Application.Run(new SetupForm());
    }

    // ---------- install ----------

    /// Closes urPal (and a copy installed under the old name) so its files can be replaced.
    public static void StopApp() {
        foreach (string folder in new[] { InstallDir, OldInstallDir }) {
            string dir = folder.TrimEnd('\\') + "\\";
            foreach (var process in Process.GetProcesses()) {
                try {
                    string path = process.MainModule.FileName;
                    if (path.StartsWith(dir, StringComparison.OrdinalIgnoreCase) &&
                        !path.EndsWith("uninstall.exe", StringComparison.OrdinalIgnoreCase)) {
                        process.Kill();
                        process.WaitForExit(5000);
                    }
                } catch (Exception) {
                    // other users' or protected processes: not ours
                } finally {
                    process.Dispose();
                }
            }
        }
    }

    static void Retry(Action action) {
        for (int attempt = 0; ; attempt++) {
            try { action(); return; }
            catch (IOException) { if (attempt >= 20) throw; }
            catch (UnauthorizedAccessException) { if (attempt >= 20) throw; }
            Thread.Sleep(250);
        }
    }

    /// Empties a folder rather than deleting it: an app urPal opened may still be using it as its working
    /// folder, which stops the folder itself (but not its files) from being deleted.
    static void Empty(string dir) {
        Retry(() => {
            foreach (string file in Directory.GetFiles(dir)) {
                File.SetAttributes(file, FileAttributes.Normal);
                File.Delete(file);
            }
            foreach (string folder in Directory.GetDirectories(dir)) Directory.Delete(folder, true);
        });
    }

    public static void Install(string key, bool startWithWindows, Action<string, int> report) {
        report("Closing urPal if it's running…", 4);
        StopApp();
        if (Directory.Exists(InstallDir)) {
            report("Removing the old version…", 10);
            Empty(InstallDir);
        }
        report("Copying urPal…", 15);
        Directory.CreateDirectory(InstallDir);
        using (var zip = new ZipArchive(Resource("payload.zip"), ZipArchiveMode.Read)) {
            string root = Path.GetFullPath(InstallDir).TrimEnd('\\') + "\\";
            int done = 0, total = Math.Max(1, zip.Entries.Count);
            foreach (var entry in zip.Entries) {
                if (++done % 8 == 0) report("Copying urPal…", 15 + 70 * done / total);
                string target = Path.GetFullPath(Path.Combine(InstallDir, entry.FullName.Replace('/', '\\')));
                if (!target.StartsWith(root, StringComparison.OrdinalIgnoreCase))
                    continue;                                   // never write outside the install folder
                if (entry.FullName.EndsWith("/") || entry.FullName.EndsWith("\\")) {
                    Directory.CreateDirectory(target);
                    continue;
                }
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                entry.ExtractToFile(target, true);
            }
        }
        using (var uninstaller = Resource("uninstall.exe"))
        using (var file = File.Create(Path.Combine(InstallDir, "uninstall.exe")))
            uninstaller.CopyTo(file);

        if (!string.IsNullOrEmpty(key)) {
            report("Saving your key…", 88);
            Directory.CreateDirectory(DataDir);
            File.WriteAllText(KeyFile, key);
        }

        report("Tidying up the old name…", 91);
        RemoveOldName();

        report("Adding urPal to the Start menu…", 95);
        string exe = Path.Combine(InstallDir, Exe);
        MakeShortcut(Shortcut, exe);
        using (var run = Registry.CurrentUser.CreateSubKey(RunKey)) {
            if (startWithWindows) run.SetValue(Name, "\"" + exe + "\"");
            else run.DeleteValue(Name, false);
        }
        using (var entry = Registry.CurrentUser.CreateSubKey(UninstallKey)) {
            entry.SetValue("DisplayName", Name);
            entry.SetValue("DisplayVersion", Version);
            entry.SetValue("Publisher", "Sh1fuIs");
            entry.SetValue("DisplayIcon", exe);
            entry.SetValue("InstallLocation", InstallDir);
            entry.SetValue("URLInfoAbout", "https://github.com/Sh1fuIs/urPal");
            entry.SetValue("UninstallString", "\"" + Path.Combine(InstallDir, "uninstall.exe") + "\" /uninstall");
            entry.SetValue("NoModify", 1, RegistryValueKind.DWord);
            entry.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            entry.SetValue("EstimatedSize", (int)(FolderSize(InstallDir) / 1024), RegistryValueKind.DWord);
        }
    }

    /// Takes away what an install from before the rename left: its Start menu shortcut, its entry in
    /// Windows' app list, its start-with-Windows entry and its program folder. Keys, history and
    /// settings are shared (DataDir) and stay. Best effort: a file Windows keeps locked is left behind
    /// rather than failing the install.
    static void RemoveOldName() {
        try { if (File.Exists(OldShortcut)) File.Delete(OldShortcut); } catch (Exception) { }
        try { Registry.CurrentUser.DeleteSubKeyTree(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\" + OldName, false); } catch (Exception) { }
        try {
            using (var run = Registry.CurrentUser.OpenSubKey(RunKey, true))
                if (run != null) run.DeleteValue(OldName, false);
        } catch (Exception) { }
        try {
            if (Directory.Exists(OldInstallDir)) {
                Empty(OldInstallDir);
                Directory.Delete(OldInstallDir, false);
            }
        } catch (Exception) { }
    }

    static long FolderSize(string dir) {
        return new DirectoryInfo(dir).EnumerateFiles("*", SearchOption.AllDirectories).Sum(f => f.Length);
    }

    static void MakeShortcut(string path, string target) {
        Type shellType = Type.GetTypeFromProgID("WScript.Shell");
        object shell = Activator.CreateInstance(shellType);
        object link = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { path });
        Type linkType = link.GetType();
        linkType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, link, new object[] { target });
        linkType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, link, new object[] { Path.GetDirectoryName(target) });
        linkType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, link, new object[] { target + ",0" });
        linkType.InvokeMember("Description", BindingFlags.SetProperty, null, link, new object[] { "Your personal assistant" });
        linkType.InvokeMember("Save", BindingFlags.InvokeMethod, null, link, null);
    }

    // ---------- uninstall ----------

    static void AskAndUninstall() {
        if (MessageBox.Show("Remove " + Name + " from this PC?", Name + " uninstall",
                            MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
            return;
        var everything = MessageBox.Show(
            "Also delete your saved Gemini key, chat history and settings?\n\n" +
            "Choose No to keep them for next time you install urPal.",
            Name + " uninstall", MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes;
        // Windows can't delete a running program, so finish from a copy in the temp folder.
        string copy = Path.Combine(Path.GetTempPath(), "urpal-uninstall-" + Guid.NewGuid().ToString("N") + ".exe");
        File.Copy(Assembly.GetExecutingAssembly().Location, copy);
        Process.Start(new ProcessStartInfo(copy, "/remove \"" + InstallDir + "\" " + (everything ? "all" : "keep")) {
            UseShellExecute = false
        });
    }

    static void Remove(bool everything) {
        try {
            StopApp();
            using (var run = Registry.CurrentUser.OpenSubKey(RunKey, true))
                if (run != null) run.DeleteValue(Name, false);
            Registry.CurrentUser.DeleteSubKeyTree(UninstallKey, false);
            if (File.Exists(Shortcut)) File.Delete(Shortcut);
            if (Directory.Exists(InstallDir)) Retry(() => Directory.Delete(InstallDir, true));
            RemoveOldName();
            if (everything && Directory.Exists(DataDir)) Retry(() => Directory.Delete(DataDir, true));
            MessageBox.Show(Name + " was removed." + (everything ? "" : "\nYour key and history are kept for next time."),
                            Name, MessageBoxButtons.OK, MessageBoxIcon.Information);
        } catch (Exception e) {
            MessageBox.Show("urPal couldn't be fully removed: " + e.Message, Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    static void DeleteSelfLater() {
        string self = Assembly.GetExecutingAssembly().Location;
        Process.Start(new ProcessStartInfo("cmd.exe", "/c ping 127.0.0.1 -n 3 > nul & del \"" + self + "\"") {
            CreateNoWindow = true, UseShellExecute = false
        });
    }
}
