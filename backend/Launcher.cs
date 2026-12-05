using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class Jarvis {
    [STAThread]
    static void Main() {
        Application.EnableVisualStyles();
        string root = AppDomain.CurrentDomain.BaseDirectory;
        var info = new ProcessStartInfo(Path.Combine(root, @"backend\runtime\python.exe"), "-u \"backend/server.py\"");
        info.WorkingDirectory = root;
        info.UseShellExecute = false;
        info.RedirectStandardOutput = true;
        info.CreateNoWindow = true;
        Process server = null;
        try {
            server = Process.Start(info);
            Uri address;
            if (!Uri.TryCreate(server.StandardOutput.ReadLine(), UriKind.Absolute, out address) || address.Host != "127.0.0.1")
                throw new Exception("Jarvis could not start its local backend.");
            using (var window = new Form())
            using (var view = new WebView2()) {
                window.Text = "E.A.S.Y-J.A.R.V.I.S";
                // Float the island at the top of the screen, above other windows, with no frame.
                var key = Color.FromArgb(1, 1, 1);
                window.FormBorderStyle = FormBorderStyle.None;
                window.TopMost = true;
                window.ShowInTaskbar = false;
                window.BackColor = key;
                window.TransparencyKey = key;
                window.StartPosition = FormStartPosition.Manual;
                Rectangle screen = Screen.PrimaryScreen.WorkingArea;
                window.ClientSize = new Size(400, 540);
                window.Location = new Point(screen.Left + (screen.Width - window.Width) / 2, screen.Top);
                view.DefaultBackgroundColor = Color.Transparent;
                view.Dock = DockStyle.Fill;
                window.Controls.Add(view);
                // No taskbar button: Jarvis lives in the system tray, where it can be quit.
                var tray = new NotifyIcon();
                tray.Text = "E.A.S.Y-J.A.R.V.I.S";
                using (var logo = typeof(Jarvis).Assembly.GetManifestResourceStream("jarvis.ico"))
                    tray.Icon = logo != null ? new Icon(logo, SystemInformation.SmallIconSize) : SystemIcons.Application;
                window.Icon = tray.Icon;
                tray.ContextMenuStrip = new ContextMenuStrip();
                tray.ContextMenuStrip.Items.Add("Quit Jarvis", null, delegate { window.Close(); });
                tray.Visible = true;
                window.FormClosed += delegate { tray.Visible = false; tray.Dispose(); };
                window.Shown += async delegate {
                    try {
                        string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Jarvis\WebView");
                        var env = await CoreWebView2Environment.CreateAsync(null, profile);
                        await view.EnsureCoreWebView2Async(env);
                        // Let the page background show through so only the island is visible.
                        await view.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(
                            "document.addEventListener('DOMContentLoaded',function(){var s=document.createElement('style');" +
                            "s.textContent='html,body,main{background:transparent!important}';document.head.appendChild(s);});");
                        view.Source = address;
                    } catch (Exception e) {
                        if (!window.IsDisposed) {
                            MessageBox.Show(window, e.Message, "Jarvis startup");
                            window.Close();
                        }
                    }
                };
                Application.Run(window);
            }
        } catch (Exception e) {
            MessageBox.Show(e.Message, "Jarvis");
        } finally {
            if (server != null) {
                if (!server.HasExited) server.Kill();
                server.Dispose();
            }
        }
    }
}

