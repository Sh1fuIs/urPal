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
[assembly: AssemblyVersion("0.4.2.0")]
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
    public const string Version = "0.4.2";
    public const string Exe = "Fast urPal.exe";
    public static readonly bool Fast = true;
#else
    public const string Version = "0.9.7";
    public const string Exe = "urPal.exe";
    public static readonly bool Fast = false;
#endif
#if TESTROOT
    const string UninstallKey = @"Software\urPal-installtest\Uninstall";
    const string RunKey = @"Software\urPal-installtest\Run";
#else
    const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\" + Name;
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
#endif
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
#if TESTROOT
    static readonly string StartMenu = Directory.CreateDirectory(Path.Combine(Path.GetTempPath(), "urpal-installtest", "Start menu")).FullName;
#else
    static readonly string StartMenu = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
#endif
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
            if (Install(null, AtStartup(true), (text, percent) => { })) Start();
            return 0;
        } catch (Exception) {
            return 1;
        }
    }

    /// Whether it starts with Windows: on a PC that has it, as it is there now; on a new one, `first`.
    public static bool AtStartup(bool first) {
        using (var installed = Registry.CurrentUser.OpenSubKey(UninstallKey)) if (installed == null) return first;
        using (var run = Registry.CurrentUser.OpenSubKey(RunKey)) return run != null && run.GetValue(Name) != null;
    }

    public static void Start() {
        Process.Start(new ProcessStartInfo(Path.Combine(InstallDir, Exe)) { WorkingDirectory = InstallDir });
    }

    // ---------- install ----------

    /// Closes urPal (and a copy installed under the old name) so its files can be replaced.
    public static void StopApp() {
        Stop(Process.GetProcessesByName(Path.GetFileNameWithoutExtension(Exe)));  // the island before its Python part, which it starts again when that stops
        Stop(Process.GetProcesses());
    }

    static void Stop(Process[] processes) {
        foreach (var process in processes) {
            try {
                string path = process.MainModule.FileName;
                if (new[] { InstallDir, OldInstallDir }.Any(dir => path.StartsWith(dir.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase)) &&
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

    /// Moves all that's in one folder into another on the same disk: a whole folder at once, or in pieces when something has it open (File
    /// Explorer showing the Chrome extension, say). A file that's in its way there is replaced.
    static void MoveAll(string from, string to) {
        Directory.CreateDirectory(to);
        foreach (string file in Directory.GetFiles(from)) {
            string target = Path.Combine(to, Path.GetFileName(file));
            Retry(() => {
                if (File.Exists(target)) {
                    File.SetAttributes(target, FileAttributes.Normal);
                    File.Delete(target);
                }
                File.Move(file, target);
            });
        }
        foreach (string folder in Directory.GetDirectories(from)) {
            string target = Path.Combine(to, Path.GetFileName(folder));
            if (!Directory.Exists(target)) {
                try {
                    Directory.Move(folder, target);
                    continue;
                } catch (IOException) {
                } catch (UnauthorizedAccessException) { }
            }
            MoveAll(folder, target);
        }
    }

    /// A folder beside the app's own that isn't there yet.
    static string Beside(string kind) {
        string dir = InstallDir + ".setup-" + kind;
        while (Directory.Exists(dir)) dir += "+";
        return dir;
    }

    /// Takes away the folders an install put beside the app's. One that something still has open goes with the next install.
    static void Tidy() {
        if (!Directory.Exists(Programs)) return;
        foreach (string dir in Directory.GetDirectories(Programs, Name + ".setup-*"))
            for (int attempt = 0; attempt < 8 && Directory.Exists(dir); attempt++) {
                try { Directory.Delete(dir, true); } catch (Exception) { Thread.Sleep(250); }
            }
    }

    /// The new version and the old one change places. When a file can't be moved they change back.
    static void Swap(string fresh, string old) {
        bool away = false;
        try {
            if (Directory.Exists(InstallDir)) MoveAll(InstallDir, old);
            away = true;
            MoveAll(fresh, InstallDir);
        } catch (Exception) {
            if (away) try { Empty(InstallDir); } catch (Exception) { }
            if (Directory.Exists(old)) MoveAll(old, InstallDir);
            throw;
        }
    }

    /// Installs or updates; true when urPal was running. The new version is unpacked beside the old one first, while urPal still works: a full
    /// disk or a PC that's switched off then leaves the old one as it was. Only then is it closed, and the two change places in a moment. When
    /// that can't be done, the old one is there and running again.
    public static bool Install(string key, bool startWithWindows, Action<string, int> report) {
        Tidy();
        string fresh = Beside("new"), old = Beside("old");
        try {
            Unpack(fresh, report);
            report("Closing " + Name + " if it's running…", 76);
            bool wasRunning = Running();
            StopApp();
            try {
                report("Putting the new version in place…", 80);
                Swap(fresh, old);
                Finish(key, startWithWindows, report);
            } catch (Exception) {
                if (wasRunning) try { Start(); } catch (Exception) { }
                throw;
            }
            return wasRunning;
        } finally {
            Tidy();
        }
    }

    static void Unpack(string dir, Action<string, int> report) {
        report("Copying " + Name + "…", 4);
        Directory.CreateDirectory(dir);
        using (var zip = new ZipArchive(Resource("payload.zip"), ZipArchiveMode.Read)) {
            string root = Path.GetFullPath(dir).TrimEnd('\\') + "\\";
            int done = 0, total = Math.Max(1, zip.Entries.Count);
            foreach (var entry in zip.Entries) {
                if (++done % 8 == 0) report("Copying " + Name + "…", 4 + 70 * done / total);
                string target = Path.GetFullPath(Path.Combine(dir, entry.FullName.Replace('/', '\\')));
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
        using (var file = File.Create(Path.Combine(dir, "uninstall.exe")))
            uninstaller.CopyTo(file);
    }

    /// The key, the Start menu, and Windows' list of apps.
    static void Finish(string key, bool startWithWindows, Action<string, int> report) {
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
            Tidy();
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
