using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class Jarvis {
    // Runs in the page: hides the page background and reports the boxes of the island and of any
    // open dialog (in window pixels) as ""x,y,w,h,radius;..."".
    const string IslandScript = @"document.addEventListener('DOMContentLoaded', function () {
  var style = document.createElement('style');
  style.textContent = 'html,body,main{background:transparent!important}';
  document.head.appendChild(style);
  var last = '';
  function box(el) {
    var b = el.getBoundingClientRect(), k = window.devicePixelRatio || 1;
    var radius = parseFloat(getComputedStyle(el).borderTopLeftRadius) || 0;
    return [Math.floor(b.left * k), Math.floor(b.top * k), Math.ceil(b.width * k) + 1,
            Math.ceil(b.height * k) + 1, Math.round(radius * k)].join(',');
  }
  function send() {
    var el = document.querySelector('.jarvis-shell');
    if (!el || !window.chrome || !window.chrome.webview) return;
    var boxes = [box(el)];
    document.querySelectorAll('dialog[open]').forEach(function (d) { boxes.push(box(d)); });
    var all = boxes.join(';');
    if (all !== last) { last = all; window.chrome.webview.postMessage(all); }
  }
  function watch() {
    var el = document.querySelector('.jarvis-shell');
    if (!el) { requestAnimationFrame(watch); return; }
    new ResizeObserver(send).observe(el);
    el.addEventListener('transitionend', send);
    window.addEventListener('resize', send);
    new MutationObserver(send).observe(document.body, { subtree: true, attributes: true, attributeFilter: ['open'] });
    setInterval(send, 250);
    send();
  }
  watch();
});";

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
                // The window is cut to the island's shape (see WebMessageReceived below), so the
                // island takes clicks and everything around it passes through to the desktop.
                window.FormBorderStyle = FormBorderStyle.None;
                window.TopMost = true;
                window.ShowInTaskbar = false;
                window.BackColor = Color.Black;
                window.Region = new Region(Rectangle.Empty);
                window.StartPosition = FormStartPosition.Manual;
                Rectangle screen = Screen.PrimaryScreen.WorkingArea;
                window.ClientSize = new Size(920, 720);  // room for the library; clicks outside the island pass through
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
                        // The page reports the island's box (and any open dialog's); the window takes exactly that shape.
                        view.CoreWebView2.WebMessageReceived += (sender, message) => {
                            using (var path = new GraphicsPath()) {
                                foreach (string item in (message.TryGetWebMessageAsString() ?? "").Split(';')) {
                                    string[] part = item.Split(',');
                                    int x, y, w, h, r;
                                    if (part.Length != 5 || !int.TryParse(part[0], out x) || !int.TryParse(part[1], out y) ||
                                        !int.TryParse(part[2], out w) || !int.TryParse(part[3], out h) || !int.TryParse(part[4], out r) ||
                                        w <= 0 || h <= 0)
                                        continue;
                                    int d = Math.Min(2 * r, Math.Min(w, h));
                                    path.StartFigure();
                                    if (d <= 0) path.AddRectangle(new Rectangle(x, y, w, h));
                                    else {
                                        path.AddArc(x, y, d, d, 180, 90);
                                        path.AddArc(x + w - d, y, d, d, 270, 90);
                                        path.AddArc(x + w - d, y + h - d, d, d, 0, 90);
                                        path.AddArc(x, y + h - d, d, d, 90, 90);
                                        path.CloseFigure();
                                    }
                                }
                                if (path.PointCount == 0) return;
                                path.FillMode = FillMode.Winding;
                                Region old = window.Region;
                                window.Region = new Region(path);
                                if (old != null) old.Dispose();
                            }
                        };
                        await view.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(IslandScript);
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

