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
                window.StartPosition = FormStartPosition.CenterScreen;
                window.ClientSize = new Size(580, 540);
                window.MinimumSize = new Size(390, 380);
                view.Dock = DockStyle.Fill;
                window.Controls.Add(view);
                window.Shown += async delegate {
                    try {
                        string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Jarvis\WebView");
                        var env = await CoreWebView2Environment.CreateAsync(null, profile);
                        await view.EnsureCoreWebView2Async(env);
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

