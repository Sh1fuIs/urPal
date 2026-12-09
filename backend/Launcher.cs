using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// Windows shows the program as plain "urPal" (Task Manager, file details); the wordmark with its wave is drawn only in the page.
[assembly: System.Reflection.AssemblyTitle("urPal")]
[assembly: System.Reflection.AssemblyProduct("urPal")]
[assembly: System.Reflection.AssemblyCompany("Sh1fuIs")]

// The island is an overlay, like a notch: a tool window, so it stays out of Alt+Tab and Task View.
class IslandWindow : Form {
    protected override CreateParams CreateParams {
        get {
            CreateParams settings = base.CreateParams;
            settings.ExStyle |= 0x80;  // WS_EX_TOOLWINDOW
            return settings;
        }
    }
}

class Jarvis {
    [StructLayout(LayoutKind.Sequential)]
    struct Margins { public int Left, Right, Top, Bottom; }
    [DllImport("dwmapi.dll")]
    static extern int DwmExtendFrameIntoClientArea(IntPtr window, ref Margins margins);
    [DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")]
    static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")]
    static extern bool ShowWindow(IntPtr window, int command);
    [DllImport("user32.dll")]
    static extern IntPtr GetWindow(IntPtr window, uint relation);
    [DllImport("user32.dll")]
    static extern int GetWindowLong(IntPtr window, int index);
    [DllImport("user32.dll")]
    static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint flags);

    // True when a visible window that isn't always-on-top sits above `window` (it slipped under one).
    static bool Covered(IntPtr window) {
        for (IntPtr above = GetWindow(window, 3); above != IntPtr.Zero; above = GetWindow(above, 3))  // GW_HWNDPREV
            if (IsWindowVisible(above) && (GetWindowLong(above, -20) & 0x8) == 0) return true;      // not WS_EX_TOPMOST
        return false;
    }
    [DllImport("dwmapi.dll")]
    static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);
    // Lets the desktop show through wherever the page is see-through (per-pixel transparency), so
    // the island can fade out and the tab bar can float as glass. Clicks still only land on the
    // island's own shape (see Region).
    static void Glass(IntPtr window) {
        int noBorder = unchecked((int)0xFFFFFFFE), square = 1;
        DwmSetWindowAttribute(window, 34, ref noBorder, 4);  // DWMWA_BORDER_COLOR: none
        DwmSetWindowAttribute(window, 33, ref square, 4);    // DWMWA_WINDOW_CORNER_PREFERENCE: don't round
        var margins = new Margins { Left = -1, Right = -1, Top = -1, Bottom = -1 };
        DwmExtendFrameIntoClientArea(window, ref margins);
    }

    // Runs in the page: hides the page background and reports the boxes of the island and of any
    // open dialog (in window pixels) as ""x,y,w,h,radius,topRadius;..."". The island hangs from the top
    // edge of the screen, so its top corners are square and only its bottom corners are round.
    const string IslandScript = @"document.addEventListener('DOMContentLoaded', function () {
  var style = document.createElement('style');
  // The island is pinned to the top of the screen: the page must never scroll, or the island slides off it.
  style.textContent = 'html,body,main{background:transparent!important}' +
    'html,body{overflow:hidden!important;overscroll-behavior:none!important}';
  document.head.appendChild(style);
  function pin() {
    if (window.scrollX || window.scrollY) window.scrollTo(0, 0);
    var root = document.scrollingElement || document.documentElement;
    if (root.scrollTop || root.scrollLeft) { root.scrollTop = 0; root.scrollLeft = 0; }
    if (document.body.scrollTop || document.body.scrollLeft) { document.body.scrollTop = 0; document.body.scrollLeft = 0; }
  }
  window.addEventListener('scroll', pin, true);
  var last = '';
  function box(el) {
    var b = el.getBoundingClientRect(), k = window.devicePixelRatio || 1;
    var css = getComputedStyle(el);
    var radius = parseFloat(css.borderBottomLeftRadius) || 0, top = parseFloat(css.borderTopLeftRadius) || 0;
    return [Math.floor(b.left * k), Math.floor(b.top * k), Math.ceil(b.width * k) + 1,
            Math.ceil(b.height * k) + 1, Math.round(radius * k), Math.round(top * k)].join(',');
  }
  function send() {
    pin();
    var el = document.querySelector('.urpal-region');
    if (!el || !window.chrome || !window.chrome.webview) return;
    var boxes = [box(el)];
    document.querySelectorAll('dialog[open]').forEach(function (d) { boxes.push(box(d)); });
    var all = boxes.join(';');
    if (all !== last) { last = all; window.chrome.webview.postMessage(all); }
  }
  function watch() {
    var el = document.querySelector('.urpal-region');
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
        // Draw at the screen's real resolution so text stays sharp on scaled displays.
        SetProcessDPIAware();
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
                throw new Exception("urPal could not start its local backend.");
            using (var window = new IslandWindow())
            using (var view = new WebView2()) {
                window.Text = "urPal";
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
                float scale;
                using (var screenGraphics = Graphics.FromHwnd(IntPtr.Zero)) scale = screenGraphics.DpiX / 96f;
                // Room for the widest page and the tab bar; clicks outside the island pass through.
                window.ClientSize = new Size((int)(1000 * scale), (int)(860 * scale));
                window.Location = new Point(screen.Left + (screen.Width - window.Width) / 2, screen.Top);
                view.DefaultBackgroundColor = Color.Transparent;
                view.Dock = DockStyle.Fill;
                window.Controls.Add(view);
                // No taskbar button: urPal lives in the system tray, where it can be quit.
                var tray = new NotifyIcon();
                tray.Text = "urPal";
                using (var logo = typeof(Jarvis).Assembly.GetManifestResourceStream("urpal.ico"))
                    tray.Icon = logo != null ? new Icon(logo, SystemInformation.SmallIconSize) : SystemIcons.Application;
                window.Icon = tray.Icon;
                tray.ContextMenuStrip = new ContextMenuStrip();
                bool quitting = false;
                tray.ContextMenuStrip.Items.Add("Quit urPal", null, delegate { quitting = true; window.Close(); });
                // Only the tray's Quit and the red close button quit urPal: Alt+F4 meant for another app
                // (WhatsApp, say) must not close the island. Windows shutting down still closes it.
                window.FormClosing += (sender, e) => { if (!quitting && e.CloseReason == CloseReason.UserClosing) e.Cancel = true; };
                // urPal hides its island for a moment while it looks at or clicks another window. If that
                // step never finishes (the window closed under it), show the island again after a few seconds.
                var guard = new System.Windows.Forms.Timer();
                guard.Interval = 1000;
                int hiddenFor = 0;
                guard.Tick += delegate {
                    if (IsWindowVisible(window.Handle)) {
                        hiddenFor = 0;
                        // Keep the island above ordinary windows (HWND_TOPMOST; no move, no resize, no focus).
                        if (Covered(window.Handle)) SetWindowPos(window.Handle, new IntPtr(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010);
                        return;
                    }
                    if (++hiddenFor >= 4) { ShowWindow(window.Handle, 8); hiddenFor = 0; }  // SW_SHOWNA
                };
                window.Shown += delegate { guard.Start(); };
                tray.Visible = true;
                window.FormClosed += delegate { guard.Stop(); tray.Visible = false; tray.Dispose(); };
                window.Load += delegate { Glass(window.Handle); };
                window.Shown += async delegate {
                    try {
                        string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Jarvis\WebView");
                        var env = await CoreWebView2Environment.CreateAsync(null, profile);
                        await view.EnsureCoreWebView2Async(env);
                        // The page reports the island's box (and any open dialog's); the window takes exactly that shape.
                        view.CoreWebView2.WebMessageReceived += (sender, message) => {
                            string text = message.TryGetWebMessageAsString() ?? "";
                            // The red close button: quits urPal, but only when urPal's own page asks.
                            if (text == "quit") {
                                if (message.Source.StartsWith(address.GetLeftPart(UriPartial.Authority) + "/", StringComparison.OrdinalIgnoreCase)) { quitting = true; window.Close(); }
                                return;
                            }
                            using (var path = new GraphicsPath()) {
                                foreach (string item in text.Split(';')) {
                                    string[] part = item.Split(',');
                                    int x, y, w, h, r, t = -1;
                                    if (part.Length < 5 || part.Length > 6 || (part.Length == 6 && !int.TryParse(part[5], out t)) || !int.TryParse(part[0], out x) || !int.TryParse(part[1], out y) ||
                                        !int.TryParse(part[2], out w) || !int.TryParse(part[3], out h) || !int.TryParse(part[4], out r) ||
                                        w <= 0 || h <= 0)
                                        continue;
                                    int d = Math.Min(2 * r, Math.Min(w, h));
                                    int dt = t < 0 ? d : Math.Min(2 * t, Math.Min(w, h));
                                    path.StartFigure();
                                    if (d <= 0 && dt <= 0) path.AddRectangle(new Rectangle(x, y, w, h));
                                    else {
                                        if (dt > 0) path.AddArc(x, y, dt, dt, 180, 90); else path.AddLine(x, y, x, y);
                                        if (dt > 0) path.AddArc(x + w - dt, y, dt, dt, 270, 90); else path.AddLine(x + w, y, x + w, y);
                                        if (d > 0) path.AddArc(x + w - d, y + h - d, d, d, 0, 90); else path.AddLine(x + w, y + h, x + w, y + h);
                                        if (d > 0) path.AddArc(x, y + h - d, d, d, 90, 90); else path.AddLine(x, y + h, x, y + h);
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
                            MessageBox.Show(window, e.Message, "urPal startup");
                            window.Close();
                        }
                    }
                };
                Application.Run(window);
            }
        } catch (Exception e) {
            MessageBox.Show(e.Message, "urPal");
        } finally {
            if (server != null) {
                if (!server.HasExited) server.Kill();
                server.Dispose();
            }
        }
    }
}

