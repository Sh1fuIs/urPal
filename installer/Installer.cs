// Setup and uninstaller for urPal.
//
// Built twice from this file (see installer/build.ps1):
//   uninstall.exe  - no payload: removes urPal.
//   urPal-Setup.exe - embeds the app as "payload.zip" and uninstall.exe, and installs for the current
//                    user only (no admin): %LOCALAPPDATA%\Programs\urPal
// Both run without any window when given /S (also /silent, /quiet or /verysilent), for package managers
// like winget: "urPal-Setup.exe /S" installs or updates, keeping the key, history and settings, and
// "uninstall.exe /uninstall /S" removes the app but keeps them. The exit code is 0 on success, 1 on failure.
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
#if FAST
[assembly: AssemblyVersion("0.1.10.0")]
#else
[assembly: AssemblyVersion("0.9.7.0")]
#endif

static class Setup {
#if TESTROOT
    // A test build (csc -define:TESTROOT) installs under its own name in the temp folder, so testing the
    // installer never touches a real urPal install.
    public const string Name = "urPal-installtest";
#elif FAST
    // The Fast urPal app (csc -define:FAST): its own folder, Start-menu entry and exe; the exe's name makes it open in Fast mode.
    public const string Name = "Fast urPal";
#else
    public const string Name = "urPal";
#endif
#if FAST
    public const string Version = "0.1.10";
    public const string Exe = "Fast urPal.exe";
    public static readonly bool Fast = true;
#else
    public const string Version = "0.9.7";
    public const string Exe = "urPal.exe";
    public static readonly bool Fast = false;
#endif
    const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\" + Name;
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    // Installs from before the rename: moved over (and cleaned up) by the next install.
    const string OldName = "E.A.S.Y-J.A.R.V.I.S";

#if TESTROOT
    static readonly string Programs = Path.Combine(Path.GetTempPath(), "urpal-installtest", "Programs");
    public static readonly string DataDir = Path.Combine(Path.GetTempPath(), "urpal-installtest", "Jarvis");
#else
    static readonly string Programs = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs");
    public static readonly string DataDir = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Jarvis");
#endif
    public static readonly string InstallDir = Path.Combine(Programs, Name);
    // urPal and Fast urPal share the key, history and settings in DataDir: removing one never deletes them while the other stays.
    static readonly string OtherInstallDir = Path.Combine(Programs, Fast ? "urPal" : "Fast urPal");
    static readonly string OldInstallDir = Path.Combine(Programs, OldName);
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

    /// True when asked to run without any window (/S, /silent, /quiet or /verysilent, any case, - or /).
    static bool Silent(string[] args) {
        return args.Any(a => {
            string s = a.TrimStart('/', '-').ToLowerInvariant();
            return s == "s" || s == "silent" || s == "quiet" || s == "verysilent";
        });
    }

    [STAThread]
    static int Main(string[] args) {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool hasPayload = Resource("payload.zip") != null;
        bool silent = Silent(args);
        if (args.Length >= 2 && args[0] == "/remove") {         // second stage, running from %TEMP%
            bool removed = Remove(args.Length > 2 && args[2] == "all", silent);
            DeleteSelfLater();
            return removed ? 0 : 1;
        }
        if (!hasPayload || (args.Length > 0 && args[0] == "/uninstall"))
            return silent ? UninstallQuietly() : AskAndUninstall();
        if (silent) return InstallQuietly();
#if FAST
        Application.Run(new FastSetupForm());
#else
        Application.Run(new SetupForm());
#endif
        return 0;
    }

    /// Installs or updates with no window. An existing key, history and settings are kept, and so is an
    /// update's start-with-Windows choice (a new install starts with Windows, as the setup window's default).
    /// If urPal was running, it starts again once updated; a new install isn't started.
    static int InstallQuietly() {
        try {
            bool atStartup = true;
            if (Registry.CurrentUser.OpenSubKey(UninstallKey) != null)
                using (var run = Registry.CurrentUser.OpenSubKey(RunKey))
                    atStartup = run != null && run.GetValue(Name) != null;
            bool wasRunning = Running();
            Install(null, atStartup, (text, percent) => { });
            if (wasRunning)
                Process.Start(new ProcessStartInfo(Path.Combine(InstallDir, Exe)) { WorkingDirectory = InstallDir });
            return 0;
        } catch (Exception) {
            return 1;
        }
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

    /// True when urPal's own program is running from the install folder.
    static bool Running() {
        string exe = Path.Combine(InstallDir, Exe);
        foreach (var process in Process.GetProcessesByName(Path.GetFileNameWithoutExtension(Exe))) {
            try { if (string.Equals(process.MainModule.FileName, exe, StringComparison.OrdinalIgnoreCase)) return true; }
            catch (Exception) { }
            finally { process.Dispose(); }
        }
        return false;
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
        report("Closing " + Name + " if it's running…", 4);
        StopApp();
        if (Directory.Exists(InstallDir)) {
            report("Removing the old version…", 10);
            Empty(InstallDir);
        }
        report("Copying " + Name + "…", 15);
        Directory.CreateDirectory(InstallDir);
        using (var zip = new ZipArchive(Resource("payload.zip"), ZipArchiveMode.Read)) {
            string root = Path.GetFullPath(InstallDir).TrimEnd('\\') + "\\";
            int done = 0, total = Math.Max(1, zip.Entries.Count);
            foreach (var entry in zip.Entries) {
                if (++done % 8 == 0) report("Copying " + Name + "…", 15 + 70 * done / total);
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

        report("Adding " + Name + " to the Start menu…", 95);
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
            entry.SetValue("QuietUninstallString", "\"" + Path.Combine(InstallDir, "uninstall.exe") + "\" /uninstall /S");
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
        if (Fast) return;  // the old name was classic urPal's; Fast urPal leaves it to that app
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

    static int AskAndUninstall() {
        if (MessageBox.Show("Remove " + Name + " from this PC?", Name + " uninstall",
                            MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
            return 0;
        var everything = MessageBox.Show(
            "Also delete your saved Gemini key, chat history and settings?\n\n" +
            "Choose No to keep them for next time you install " + Name + ".",
            Name + " uninstall", MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes;
        // Windows can't delete a running program, so finish from a copy in the temp folder.
        string copy = Path.Combine(Path.GetTempPath(), "urpal-uninstall-" + Guid.NewGuid().ToString("N") + ".exe");
        File.Copy(Assembly.GetExecutingAssembly().Location, copy);
        Process.Start(new ProcessStartInfo(copy, "/remove \"" + InstallDir + "\" " + (everything ? "all" : "keep")) {
            UseShellExecute = false
        });
        return 0;
    }

    /// Removes urPal with no window, keeping the key, history and settings. Everything is gone before this
    /// returns (a package manager checks right after that the app left Windows' Apps list), except this
    /// running uninstaller itself and its folder, which a hidden command deletes a moment after it exits.
    static int UninstallQuietly() {
        string self = Assembly.GetExecutingAssembly().Location;
        bool removed = Remove(false, true, self);
        if (Directory.Exists(InstallDir))
            Process.Start(new ProcessStartInfo("cmd.exe", "/c ping 127.0.0.1 -n 3 > nul & rmdir /s /q \"" + InstallDir + "\"") {
                CreateNoWindow = true, UseShellExecute = false
            });
        return removed ? 0 : 1;
    }

    /// `keep`: a file to leave in place (the running uninstaller, when it removes urPal itself).
    static bool Remove(bool everything, bool silent, string keep = null) {
        try {
            StopApp();
            using (var run = Registry.CurrentUser.OpenSubKey(RunKey, true))
                if (run != null) run.DeleteValue(Name, false);
            Registry.CurrentUser.DeleteSubKeyTree(UninstallKey, false);
            if (File.Exists(Shortcut)) File.Delete(Shortcut);
            if (Directory.Exists(InstallDir)) {
                if (keep == null) Retry(() => Directory.Delete(InstallDir, true));
                else Retry(() => {
                    foreach (string file in Directory.GetFiles(InstallDir))
                        if (!string.Equals(Path.GetFullPath(file), Path.GetFullPath(keep), StringComparison.OrdinalIgnoreCase)) {
                            File.SetAttributes(file, FileAttributes.Normal);
                            File.Delete(file);
                        }
                    foreach (string folder in Directory.GetDirectories(InstallDir)) Directory.Delete(folder, true);
                });
            }
            RemoveOldName();
            if (everything && Directory.Exists(DataDir) && !Directory.Exists(OtherInstallDir)) Retry(() => Directory.Delete(DataDir, true));
            if (!silent)
                MessageBox.Show(Name + " was removed." + (everything ? "" : "\nYour key and history are kept for next time."),
                                Name, MessageBoxButtons.OK, MessageBoxIcon.Information);
            return true;
        } catch (Exception e) {
            if (!silent)
                MessageBox.Show("urPal couldn't be fully removed: " + e.Message, Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return false;
        }
    }

    static void DeleteSelfLater() {
        string self = Assembly.GetExecutingAssembly().Location;
        Process.Start(new ProcessStartInfo("cmd.exe", "/c ping 127.0.0.1 -n 3 > nul & del \"" + self + "\"") {
            CreateNoWindow = true, UseShellExecute = false
        });
    }
}
