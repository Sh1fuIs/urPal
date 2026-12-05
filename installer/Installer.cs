// Setup and uninstaller for E.A.S.Y-J.A.R.V.I.S.
//
// Built twice from this file (see installer/build.ps1):
//   uninstall.exe  - no payload: removes Jarvis.
//   Setup.exe      - embeds the app as "payload.zip" and uninstall.exe, and installs for the current
//                    user only (no admin): %LOCALAPPDATA%\Programs\E.A.S.Y-J.A.R.V.I.S
// The Gemini key is saved in %LOCALAPPDATA%\Jarvis, so updates and reinstalls keep it.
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

static class Setup {
    public const string Name = "E.A.S.Y-J.A.R.V.I.S";
    public const string Version = "0.3.0";
    public const string Exe = "E.A.S.Y-J.A.R.V.I.S.exe";
    const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\" + Name;
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";

    public static readonly string InstallDir = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", Name);
    public static readonly string DataDir = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Jarvis");
    public static readonly string KeyFile = Path.Combine(DataDir, "api_key.txt");
    static readonly string Shortcut = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.Programs), Name + ".lnk");

    public static Stream Resource(string name) {
        return Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
    }

    public static Icon Logo() {
        using (var stream = Resource("jarvis.ico"))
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

    public static void StopJarvis() {
        string dir = InstallDir.TrimEnd('\\') + "\\";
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

    static void Retry(Action action) {
        for (int attempt = 0; ; attempt++) {
            try { action(); return; }
            catch (IOException) { if (attempt >= 20) throw; }
            catch (UnauthorizedAccessException) { if (attempt >= 20) throw; }
            Thread.Sleep(250);
        }
    }

    public static void Install(string key, bool startWithWindows, Action<string> report) {
        report("Closing Jarvis if it's running…");
        StopJarvis();
        if (Directory.Exists(InstallDir)) {
            report("Removing the old version…");
            Retry(() => Directory.Delete(InstallDir, true));
        }
        report("Copying Jarvis…");
        Directory.CreateDirectory(InstallDir);
        using (var zip = new ZipArchive(Resource("payload.zip"), ZipArchiveMode.Read)) {
            string root = Path.GetFullPath(InstallDir).TrimEnd('\\') + "\\";
            foreach (var entry in zip.Entries) {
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
            report("Saving your key…");
            Directory.CreateDirectory(DataDir);
            File.WriteAllText(KeyFile, key);
        }

        report("Adding Jarvis to the Start menu…");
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
            entry.SetValue("URLInfoAbout", "https://github.com/Sh1fuIs/E.A.S.Y-J.A.R.V.I.S");
            entry.SetValue("UninstallString", "\"" + Path.Combine(InstallDir, "uninstall.exe") + "\" /uninstall");
            entry.SetValue("NoModify", 1, RegistryValueKind.DWord);
            entry.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            entry.SetValue("EstimatedSize", (int)(FolderSize(InstallDir) / 1024), RegistryValueKind.DWord);
        }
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
            "Choose No to keep them for next time you install Jarvis.",
            Name + " uninstall", MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes;
        // Windows can't delete a running program, so finish from a copy in the temp folder.
        string copy = Path.Combine(Path.GetTempPath(), "jarvis-uninstall-" + Guid.NewGuid().ToString("N") + ".exe");
        File.Copy(Assembly.GetExecutingAssembly().Location, copy);
        Process.Start(new ProcessStartInfo(copy, "/remove \"" + InstallDir + "\" " + (everything ? "all" : "keep")) {
            UseShellExecute = false
        });
    }

    static void Remove(bool everything) {
        try {
            StopJarvis();
            using (var run = Registry.CurrentUser.OpenSubKey(RunKey, true))
                if (run != null) run.DeleteValue(Name, false);
            Registry.CurrentUser.DeleteSubKeyTree(UninstallKey, false);
            if (File.Exists(Shortcut)) File.Delete(Shortcut);
            if (Directory.Exists(InstallDir)) Retry(() => Directory.Delete(InstallDir, true));
            if (everything && Directory.Exists(DataDir)) Retry(() => Directory.Delete(DataDir, true));
            MessageBox.Show(Name + " was removed." + (everything ? "" : "\nYour key and history are kept for next time."),
                            Name, MessageBoxButtons.OK, MessageBoxIcon.Information);
        } catch (Exception e) {
            MessageBox.Show("Jarvis couldn't be fully removed: " + e.Message, Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    static void DeleteSelfLater() {
        string self = Assembly.GetExecutingAssembly().Location;
        Process.Start(new ProcessStartInfo("cmd.exe", "/c ping 127.0.0.1 -n 3 > nul & del \"" + self + "\"") {
            CreateNoWindow = true, UseShellExecute = false
        });
    }
}

class SetupForm : Form {
    readonly TextBox key = new TextBox();
    readonly CheckBox show = new CheckBox();
    readonly CheckBox startup = new CheckBox();
    readonly CheckBox launch = new CheckBox();
    readonly Button install = new Button();
    readonly Label status = new Label();
    readonly bool haveKey = File.Exists(Setup.KeyFile) && File.ReadAllText(Setup.KeyFile).Trim().Length > 0;

    static readonly Color Back = Color.FromArgb(14, 14, 18);
    static readonly Color Text2 = Color.FromArgb(170, 175, 190);
    static readonly Color Accent = Color.FromArgb(125, 211, 252);

    public SetupForm() {
        Text = "Install " + Setup.Name;
        Icon = Setup.Logo();
        Font = new Font("Segoe UI", 10f);
        AutoScaleMode = AutoScaleMode.Dpi;
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Back;
        ForeColor = Color.White;
        AutoSize = true;
        AutoSizeMode = AutoSizeMode.GrowAndShrink;

        // One column that sizes itself to its contents, so nothing overlaps at any display scale.
        var page = new TableLayoutPanel { ColumnCount = 1, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink,
                                          Padding = new Padding(24, 20, 24, 20) };
        page.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 460));

        var header = new FlowLayoutPanel { AutoSize = true, WrapContents = false, Margin = new Padding(0, 0, 0, 16) };
        header.Controls.Add(new PictureBox { Image = new Icon(Setup.Logo(), 64, 64).ToBitmap(),
                                             SizeMode = PictureBoxSizeMode.Zoom, Size = new Size(56, 56),
                                             Margin = new Padding(0, 0, 12, 0) });
        var names = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.TopDown, WrapContents = false };
        names.Controls.Add(new Label { Text = "E.A.S.Y-J.A.R.V.I.S", Font = new Font("Segoe UI Semibold", 16f), AutoSize = true });
        names.Controls.Add(new Label { Text = "Your personal assistant · version " + Setup.Version,
                                       ForeColor = Text2, AutoSize = true });
        header.Controls.Add(names);

        var keyRow = new TableLayoutPanel { ColumnCount = 2, AutoSize = true, Dock = DockStyle.Fill, Margin = new Padding(0) };
        keyRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        keyRow.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        keyRow.Controls.Add(new Label { Text = "Gemini API key", Font = new Font("Segoe UI Semibold", 10f), AutoSize = true });
        var getKey = new LinkLabel { Text = "Get a free key", AutoSize = true, LinkColor = Accent, ActiveLinkColor = Color.White,
                                     Anchor = AnchorStyles.Right };
        getKey.LinkClicked += delegate { Process.Start("https://aistudio.google.com/apikey"); };
        keyRow.Controls.Add(getKey);

        key.Dock = DockStyle.Fill;
        key.UseSystemPasswordChar = true;
        key.BackColor = Color.FromArgb(32, 32, 40);
        key.ForeColor = Color.White;
        key.BorderStyle = BorderStyle.FixedSingle;
        key.Margin = new Padding(0, 6, 0, 4);
        key.TextChanged += delegate { UpdateButton(); };
        var keyHint = Wrapped(haveKey ? "A key is already saved on this PC. Leave the box empty to keep it."
                                      : "Paste the key from Google AI Studio. It stays on this PC.");
        show.Text = "Show key";
        show.ForeColor = Text2;
        show.AutoSize = true;
        show.CheckedChanged += delegate { key.UseSystemPasswordChar = !show.Checked; };

        startup.Text = "Start Jarvis when Windows starts";
        startup.Checked = true;
        startup.AutoSize = true;
        startup.Margin = new Padding(0, 16, 0, 2);
        launch.Text = "Open Jarvis when setup finishes";
        launch.Checked = true;
        launch.AutoSize = true;

        var where = Wrapped("Installs for you only, no admin needed, in " + Setup.InstallDir);
        where.Font = new Font("Segoe UI", 8.5f);
        where.Margin = new Padding(0, 14, 0, 0);

        var footer = new TableLayoutPanel { ColumnCount = 2, AutoSize = true, Dock = DockStyle.Fill, Margin = new Padding(0, 18, 0, 0) };
        footer.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        footer.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        status.ForeColor = Text2;
        status.AutoSize = true;
        status.Anchor = AnchorStyles.Left;
        install.Text = "Install";
        install.AutoSize = true;
        install.Padding = new Padding(22, 6, 22, 6);
        install.FlatStyle = FlatStyle.Flat;
        install.FlatAppearance.BorderSize = 0;
        install.ForeColor = Color.FromArgb(10, 10, 14);
        install.Font = new Font("Segoe UI Semibold", 10f);
        install.Anchor = AnchorStyles.Right;
        install.Click += delegate { Run(); };
        AcceptButton = install;
        footer.Controls.Add(status);
        footer.Controls.Add(install);

        foreach (Control control in new Control[] { header, keyRow, key, keyHint, show, startup, launch, where, footer })
            page.Controls.Add(control);
        Controls.Add(page);
        UpdateButton();
    }

    static Label Wrapped(string text) {
        return new Label { Text = text, ForeColor = Text2, AutoSize = true, MaximumSize = new Size(460, 0),
                           Margin = new Padding(0, 2, 0, 2) };
    }

    void UpdateButton() {
        install.Enabled = haveKey || key.Text.Trim().Length >= 20;
        install.BackColor = install.Enabled ? Accent : Color.FromArgb(60, 60, 70);
    }

    void SetInputs(bool on) {
        foreach (Control control in new Control[] { key, show, startup, launch }) control.Enabled = on;
        if (on) UpdateButton();
        else { install.Enabled = false; install.BackColor = Color.FromArgb(60, 60, 70); }
    }

    void Run() {
        string newKey = key.Text.Trim();
        bool atStartup = startup.Checked, open = launch.Checked;
        SetInputs(false);
        var worker = new Thread(() => {
            try {
                Setup.Install(newKey, atStartup, text => BeginInvoke(new Action(() => status.Text = text)));
                BeginInvoke(new Action(() => Finish(open)));
            } catch (Exception e) {
                BeginInvoke(new Action(() => {
                    MessageBox.Show(this, "Setup couldn't finish: " + e.Message, Setup.Name,
                                    MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    SetInputs(true);
                    status.Text = "";
                }));
            }
        });
        worker.IsBackground = true;
        worker.Start();
    }

    void Finish(bool open) {
        status.Text = "Installed";
        string exe = Path.Combine(Setup.InstallDir, Setup.Exe);
        if (open) Process.Start(new ProcessStartInfo(exe) { WorkingDirectory = Setup.InstallDir });
        MessageBox.Show(this, "Jarvis is installed." +
                        (open ? " Look for the island at the top of your screen." : " Open it from the Start menu.") +
                        "\n\nTo quit it, right-click the EJ icon by the clock.",
                        Setup.Name, MessageBoxButtons.OK, MessageBoxIcon.Information);
        Close();
    }
}
