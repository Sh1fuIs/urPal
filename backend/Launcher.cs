using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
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

    // The island is on top of everything, so urPal's own clicks hit it instead of the box under it. Before each one the backend
    // says where it goes (desktop_apps.make_way): a spot under the island is cut out of it at once, so the click reaches the app
    // below, and the page is told, which dives away to a free place. The user's own clicks work everywhere else on it meanwhile.
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern uint RegisterWindowMessage(string name);
    static readonly uint MakeWay = RegisterWindowMessage("urPal make way");
    const int HoleTime = 1200;  // milliseconds a spot stays open: the island has dived away by then
    public Action<Point> InTheWay;  // Fast urPal: tells the page. Null in classic urPal, whose island is hidden for a click
    public int HoleSize = 26;       // from its middle to its edge
    Region shape = new Region(Rectangle.Empty);
    readonly List<KeyValuePair<Point, DateTime>> holes = new List<KeyValuePair<Point, DateTime>>();
    System.Windows.Forms.Timer closing;

    // The island's shape as the page last gave it; the spots that are open stay open in it.
    public void Shape(Region next) {
        Region before = shape;
        shape = next;
        Cut();
        before.Dispose();
    }

    void Cut() {
        Region now = shape.Clone();
        foreach (var hole in holes)
            using (var round = new GraphicsPath()) {
                round.AddEllipse(hole.Key.X - HoleSize, hole.Key.Y - HoleSize, 2 * HoleSize, 2 * HoleSize);
                now.Exclude(round);
            }
        Region old = Region;
        Region = now;
        if (old != null) old.Dispose();
    }

    void OpenAt(Point spot) {
        holes.RemoveAll(hole => hole.Key == spot);
        holes.Add(new KeyValuePair<Point, DateTime>(spot, DateTime.UtcNow.AddMilliseconds(HoleTime)));
        Cut();
        if (closing == null) {
            closing = new System.Windows.Forms.Timer();
            closing.Interval = 100;
            closing.Tick += delegate {
                if (holes.RemoveAll(hole => hole.Value <= DateTime.UtcNow) > 0) Cut();
                if (holes.Count == 0) closing.Stop();
            };
        }
        closing.Start();
    }

    protected override void WndProc(ref Message message) {
        if (message.Msg != MakeWay || InTheWay == null) { base.WndProc(ref message); return; }
        long at = message.LParam.ToInt64();
        Point spot = PointToClient(new Point((short)(at & 0xFFFF), (short)(at >> 16 & 0xFFFF)));
        if (shape.IsVisible(spot)) {
            OpenAt(spot);
            BeginInvoke(InTheWay, spot);  // after the answer: the click doesn't wait for the page
        }
        message.Result = new IntPtr(1);
    }
}

// urPal's Python part (backend/server.py), which does all the work: it prints its address when it's up. When it stops by itself (a crash, no
// memory left) it's started again: the island stayed on the screen, looked as always and did nothing any more.
class Backend {
    const int Tries = 3;                      // that often in a row it may stop before it has been up for a while
    static readonly TimeSpan While = TimeSpan.FromMinutes(2);
    readonly ProcessStartInfo how;
    readonly object turn = new object();
    Process running;
    bool over;
    public readonly ManualResetEvent Heard = new ManualResetEvent(false);  // the window is there and can be told
    public Action<Uri> Up;                    // its address, a new one each time
    public Action GaveUp;

    public Backend(string root) {
        how = new ProcessStartInfo(Path.Combine(root, @"backend\runtime\python.exe"), "-u \"backend/server.py\"");
        how.WorkingDirectory = root;
        how.UseShellExecute = false;
        how.RedirectStandardOutput = true;
        how.CreateNoWindow = true;
    }

    public void Start() {
        new Thread(Watch) { IsBackground = true }.Start();
    }

    void Watch() {
        for (int tries = 1; ; tries++) {
            DateTime began = DateTime.UtcNow;
            try {
                lock (turn) {
                    if (over) return;
                    running = Process.Start(how);
                }
                Uri address;
                if (Uri.TryCreate(running.StandardOutput.ReadLine(), UriKind.Absolute, out address) && address.Host == "127.0.0.1") {
                    Heard.WaitOne();
                    Up(address);
                }
                while (running.StandardOutput.ReadLine() != null) { }  // what else it prints: nobody reads it, and a full pipe would stop it
                running.WaitForExit();
            } catch (Exception) { }           // it can't be started (a virus scanner has it, say): tried again
            if (over) return;
            if (DateTime.UtcNow - began > While) tries = 1;
            if (tries >= Tries) {
                Heard.WaitOne();
                try { GaveUp(); } catch (InvalidOperationException) { }  // the window is closed
                return;
            }
            Thread.Sleep(1000);               // for an update setup stops both, and this one may be the first
        }
    }

    public void Stop() {
        lock (turn) over = true;
        try { if (running != null && !running.HasExited) running.Kill(); } catch (Exception) { }
    }
}

class Jarvis {
    [DllImport("user32.dll")]
    static extern short GetAsyncKeyState(int key);
#if TESTROOT  // a build to try the launcher with: it never touches the real urPal's data
    static readonly string Data = Path.Combine(Path.GetTempPath(), "urpal-launchertest");
#else
    static readonly string Data = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
#endif
    const string WebViewPage = "https://developer.microsoft.com/microsoft-edge/webview2/consumer/";
    [StructLayout(LayoutKind.Sequential)]
    struct Margins { public int Left, Right, Top, Bottom; }
    [DllImport("dwmapi.dll")]
    static extern int DwmExtendFrameIntoClientArea(IntPtr window, ref Margins margins);
    [DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")]
    static extern bool SetWindowDisplayAffinity(IntPtr window, uint affinity);
    [DllImport("user32.dll")]
    static extern bool IsWindowVisible(IntPtr window);
    [DllImport("shell32.dll")]
    static extern int SHQueryUserNotificationState(out int state);
    [DllImport("user32.dll")]
    static extern bool ShowWindow(IntPtr window, int command);
    [DllImport("user32.dll")]
    static extern IntPtr GetWindow(IntPtr window, uint relation);
    [DllImport("user32.dll")]
    static extern int GetWindowLong(IntPtr window, int index);
    [DllImport("user32.dll")]
    static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint flags);

    [DllImport("user32.dll")]
    static extern IntPtr GetTopWindow(IntPtr parent);
    [DllImport("user32.dll")]
    static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")]
    static extern uint GetWindowThreadProcessId(IntPtr window, out uint process);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int GetClassName(IntPtr window, System.Text.StringBuilder name, int size);
    [StructLayout(LayoutKind.Sequential)]
    struct Box { public int Left, Top, Right, Bottom; }
    [DllImport("dwmapi.dll")]
    static extern int DwmGetWindowAttribute(IntPtr window, int attribute, out Box value, int size);
    [DllImport("dwmapi.dll")]
    static extern int DwmGetWindowAttribute(IntPtr window, int attribute, out int value, int size);
    static readonly uint Me = (uint)Process.GetCurrentProcess().Id;

    // True when an app's window (not the desktop, the taskbar or an overlay) is the top one at this point.
    // Only window boxes and class names are read: nothing on screen is captured.
    static bool AppWindowAt(int x, int y) {
        for (IntPtr w = GetTopWindow(IntPtr.Zero); w != IntPtr.Zero; w = GetWindow(w, 2)) {  // GW_HWNDNEXT
            if (!IsWindowVisible(w) || IsIconic(w)) continue;
            uint process;
            GetWindowThreadProcessId(w, out process);
            if (process == Me) continue;
            if ((GetWindowLong(w, -20) & (0x20 | 0x80 | 0x08000000)) != 0) continue;  // click-through, tool or no-activate overlays
            int cloaked;
            if (DwmGetWindowAttribute(w, 14, out cloaked, 4) == 0 && cloaked != 0) continue;  // DWMWA_CLOAKED: on another desktop
            Box b;
            if (DwmGetWindowAttribute(w, 9, out b, 16) != 0) continue;  // DWMWA_EXTENDED_FRAME_BOUNDS
            if (x < b.Left || x >= b.Right || y < b.Top || y >= b.Bottom) continue;
            var name = new System.Text.StringBuilder(64);
            GetClassName(w, name, 64);
            string kind = name.ToString();
            return kind != "Progman" && kind != "WorkerW" && kind != "Shell_TrayWnd" && kind != "Shell_SecondaryTrayWnd";
        }
        return false;
    }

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
    const string IslandScript = @"window.__urpalScreen = function (full, edge) {
  window.__urpalFull = full;
  window.__urpalEdge = edge;
  window.dispatchEvent(new CustomEvent('urpal-screen', { detail: { full: full, edge: edge } }));
};
window.__urpalSide = function (side) {
  window.__urpalWantSide = side;
  window.dispatchEvent(new CustomEvent('urpal-side', { detail: side }));
};
document.addEventListener('DOMContentLoaded', function () {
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
    // Each corner on its own: at the top the island's top corners are square, on the left side its left ones.
    var corners = [css.borderTopLeftRadius, css.borderTopRightRadius, css.borderBottomRightRadius, css.borderBottomLeftRadius]
      .map(function (v) { return Math.round((parseFloat(v) || 0) * k); });
    return [Math.floor(b.left * k), Math.floor(b.top * k), Math.ceil(b.width * k) + 1,
            Math.ceil(b.height * k) + 1].concat(corners).join(',');
  }
  function send() {
    pin();
    var el = document.querySelector('.urpal-region');
    if (!el || !window.chrome || !window.chrome.webview) return;
    var boxes = [box(el)];
    // Open dialogs, and the water the island leaves behind as it dives away.
    document.querySelectorAll('dialog[open], .dive-water').forEach(function (d) { boxes.push(box(d)); });
    // A hidden island (over a full-screen app, or until it's needed) has no shape at all.
    var all = el.getAttribute('data-away') === 'true' ? 'none' : boxes.join(';');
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
    // While the island slides between the top and the left side, its shape follows it every frame.
    var until = 0, looping = false, root = document.documentElement;
    function frame() {
      send();
      if (root.hasAttribute('data-urpal-moving')) until = Date.now() + 700;
      if (Date.now() < until) requestAnimationFrame(frame); else looping = false;
    }
    new MutationObserver(function () {
      if (root.hasAttribute('data-urpal-moving') && !looping) { looping = true; until = Date.now() + 700; requestAnimationFrame(frame); }
    }).observe(root, { attributes: true, attributeFilter: ['data-urpal-moving'] });
    send();
  }
  watch();
});";

    [STAThread]
    static void Main(string[] args) {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        // One at a time: Chrome's extension talks to the urPal that was there first, so a second island never got Chrome. Opening urPal
        // again opens the island of the one that runs.
        string mine = "urPal in " + root.ToLowerInvariant().Replace('\\', '/');
        bool first, again = false;
        using (var opened = new EventWaitHandle(false, EventResetMode.AutoReset, mine + " again"))
        using (new Mutex(true, mine, out first)) {
            if (first) again = Run(root, opened, args.Length > 0 && args[0] == "again");
            else opened.Set();
        }
        if (again) Process.Start(Application.ExecutablePath, "again");
    }

    // Runs urPal until it's quit. True when it has to start again: the browser its page is in stopped. `second`: it did that just before.
    // `opened`: set when somebody opened urPal once more.
    static bool Run(string root, WaitHandle opened, bool second) {
        // Draw at the screen's real resolution so text stays sharp on scaled displays.
        SetProcessDPIAware();
        Application.EnableVisualStyles();
        DateTime began = DateTime.UtcNow;
        bool startAgain = false;
        // The same program installed as "Fast urPal.exe" is the Fast urPal app: its own name, and it opens in Fast mode.
        bool fastApp = Path.GetFileNameWithoutExtension(Application.ExecutablePath).StartsWith("Fast", StringComparison.OrdinalIgnoreCase);
        string appName = fastApp ? "Fast urPal" : "urPal";
        var backend = new Backend(root);
        backend.Start();  // it gets up while the window and its browser do
        try {
            Uri address = null;
            using (var window = new IslandWindow())
            using (var view = new WebView2()) {
                window.Text = appName;
                // Float the island at the top of the screen, above other windows, with no frame.
                // The window is cut to the island's shape (see WebMessageReceived below), so the
                // island takes clicks and everything around it passes through to the desktop.
                window.FormBorderStyle = FormBorderStyle.None;
                window.TopMost = true;
                window.ShowInTaskbar = false;
                window.BackColor = Color.Black;
                window.Shape(new Region(Rectangle.Empty));
                window.StartPosition = FormStartPosition.Manual;
                Rectangle screen = Screen.PrimaryScreen.WorkingArea;
                float scale;
                using (var screenGraphics = Graphics.FromHwnd(IntPtr.Zero)) scale = screenGraphics.DpiX / 96f;
                // The whole work area, so the island can sit at the top or slide to the left side;
                // clicks outside the island pass through.
                window.ClientSize = new Size(screen.Width, screen.Height);
                window.Location = new Point(screen.Left, screen.Top);
                window.HoleSize = (int)(26 * scale);
                if (fastApp) window.InTheWay = spot => {
                    if (view.CoreWebView2 != null)
                        view.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new CustomEvent('urpal-in-the-way',{detail:{x:" + spot.X + ",y:" + spot.Y + "}}))");
                };
                view.DefaultBackgroundColor = Color.Transparent;
                view.Dock = DockStyle.Fill;
                window.Controls.Add(view);
                // No taskbar button: urPal lives in the system tray, where it can be quit.
                var tray = new NotifyIcon();
                tray.Text = appName;
                using (var logo = typeof(Jarvis).Assembly.GetManifestResourceStream("urpal.ico"))
                    tray.Icon = logo != null ? new Icon(logo, SystemInformation.SmallIconSize) : SystemIcons.Application;
                window.Icon = tray.Icon;
                tray.ContextMenuStrip = new ContextMenuStrip();
                bool quitting = false;
                // Report a problem: opens the island's report panel (the island itself may be what's stuck).
                tray.ContextMenuStrip.Items.Add("Report a problem", null, delegate {
                    if (view.CoreWebView2 != null) view.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new CustomEvent('urpal-report'))");
                });
                // While a task runs, the island isn't in any picture of the screen: Gemini sees the whole page under it, and the
                // moving water isn't taken for a page that still changes. For a screen recording of urPal it can be left in.
                bool unseen = false;
                var recorded = new ToolStripMenuItem("Show in screen recordings");
                recorded.CheckOnClick = true;
                Action pictures = delegate { SetWindowDisplayAffinity(window.Handle, unseen && !recorded.Checked ? 0x11u : 0u); };  // WDA_EXCLUDEFROMCAPTURE
                recorded.CheckedChanged += delegate { pictures(); };
                if (fastApp) tray.ContextMenuStrip.Items.Add(recorded);
                tray.ContextMenuStrip.Items.Add("Quit " + appName, null, delegate { quitting = true; window.Close(); });
                // Only the tray's Quit and the red close button quit urPal: Alt+F4 meant for another app
                // (WhatsApp, say) must not close the island. Windows shutting down still closes it.
                window.FormClosing += (sender, e) => { if (!quitting && e.CloseReason == CloseReason.UserClosing) e.Cancel = true; };
                // urPal hides its island for a moment while it looks at or clicks another window. If that
                // step never finishes (the window closed under it), show the island again after a few seconds.
                var guard = new System.Windows.Forms.Timer();
                guard.Interval = 1000;
                int hiddenFor = 0;
                guard.Tick += delegate {
                    if (screen != Screen.PrimaryScreen.WorkingArea) window.Bounds = screen = Screen.PrimaryScreen.WorkingArea;  // another screen, size or taskbar
                    if (IsWindowVisible(window.Handle)) {
                        hiddenFor = 0;
                        // Keep the island above ordinary windows (HWND_TOPMOST; no move, no resize, no focus).
                        if (Covered(window.Handle)) SetWindowPos(window.Handle, new IntPtr(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010);
                        return;
                    }
                    if (++hiddenFor >= 4) { ShowWindow(window.Handle, 8); hiddenFor = 0; }  // SW_SHOWNA
                };
                window.Shown += delegate { guard.Start(); };
                // An app's window under the top of the screen (tabs, a title bar): the island moves to the left
                // side; clear again: back to the top. The page decides when (never while it's open or hovered).
                var sides = new System.Windows.Forms.Timer();
                sides.Interval = 300;
                string sideSent = null, sideSeen = null;
                int sideSame = 0;
                sides.Tick += delegate {
                    if (view.CoreWebView2 == null) return;
                    Rectangle area = Screen.PrimaryScreen.WorkingArea;
                    int middle = area.Left + area.Width / 2, probe = area.Top + (int)(10 * scale), reach = (int)(140 * scale);
                    string want = AppWindowAt(middle - reach, probe) || AppWindowAt(middle, probe) || AppWindowAt(middle + reach, probe) ? "left" : "top";
                    if (want == sideSeen) sideSame++; else { sideSeen = want; sideSame = 1; }
                    if (sideSame >= 2 && want != sideSent) {  // the same for 0.6 s: not a window being dragged past
                        sideSent = want;
                        view.CoreWebView2.ExecuteScriptAsync("window.__urpalSide && window.__urpalSide('" + want + "')");
                    }
                };
                window.Shown += delegate { sides.Start(); };
                // A click anywhere outside the island hides it. That click goes through to the app under it (the
                // window is cut to the island's shape), so the page never sees it: watch the mouse buttons instead.
                // Only which button is down and where the pointer is are read.
                var clicks = new System.Windows.Forms.Timer();
                clicks.Interval = 25;
                bool buttonWasDown = false;
                clicks.Tick += delegate {
                    bool down = (GetAsyncKeyState(0x01) & 0x8000) != 0 || (GetAsyncKeyState(0x02) & 0x8000) != 0;
                    if (down && !buttonWasDown && view.CoreWebView2 != null && window.Visible && window.Region != null) {
                        bool inside = false;
                        try { inside = window.Region.IsVisible(window.PointToClient(Cursor.Position)); } catch (Exception) { }
                        if (!inside) view.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new Event('urpal-outside'))");
                    }
                    buttonWasDown = down;
                };
                window.Shown += delegate { clicks.Start(); };
                // A full-screen app in front (a game, a video, a presentation), and the pointer pushed against the top
                // or left edge of the screen: the page hides the island over full-screen apps, and "Hide until I need
                // it" brings the island back at the edge. Only Windows' own full-screen state and where the pointer is are read.
                var screens = new System.Windows.Forms.Timer();
                screens.Interval = 100;
                string screenSent = null;
                screens.Tick += delegate {
                    if (view.CoreWebView2 == null) return;
                    int state;
                    bool full = SHQueryUserNotificationState(out state) == 0 && (state == 2 || state == 3 || state == 4);
                    Rectangle whole = Screen.PrimaryScreen.Bounds;
                    Point at = Cursor.Position;
                    bool edge = whole.Contains(at) && (at.Y <= whole.Top + 1 || at.X <= whole.Left + 1);
                    string now = (full ? "true" : "false") + "," + (edge ? "true" : "false");
                    if (now == screenSent) return;
                    screenSent = now;
                    view.CoreWebView2.ExecuteScriptAsync("window.__urpalScreen && window.__urpalScreen(" + now + ")");
                };
                window.Shown += delegate { screens.Start(); };
                window.FormClosed += delegate { screens.Stop(); };
                window.FormClosed += delegate { clicks.Stop(); };
                window.FormClosed += delegate { sides.Stop(); };
                tray.Visible = true;
                window.FormClosed += delegate { guard.Stop(); tray.Visible = false; tray.Dispose(); };
                window.Load += delegate { Glass(window.Handle); };
                Action quit = delegate { quitting = true; window.Close(); };
                // The page, once its browser and the backend are both there: at the start, and when one of them had to start again.
                bool ready = false;
                Action show = delegate {
                    if (!ready || address == null) return;
                    unseen = false;
                    pictures();
                    ApprovalKeys.Message("keys approval off");
                    Buddy.Message("buddy idle");
                    view.CoreWebView2.Navigate((fastApp ? new UriBuilder(address) { Query = "fast=1" }.Uri : address).AbsoluteUri);
                };
                backend.Up = up => window.BeginInvoke(new Action(delegate {
                    bool before = address != null;
                    address = up;
                    show();
                    if (before) tray.ShowBalloonTip(8000, appName, "A part of urPal stopped by itself, so it started again. Please ask once more.", ToolTipIcon.Info);
                }));
                backend.GaveUp = () => window.BeginInvoke(new Action(delegate {
                    MessageBox.Show(window, "A part of urPal doesn't start on this PC, or keeps stopping. Install urPal again from github.com/Sh1fuIs/urPal: your key, history and settings stay.", appName);
                    quit();
                }));
                window.Load += delegate { backend.Heard.Set(); };
                Action open = delegate { if (ready) view.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new CustomEvent('urpal-open-page',{detail:'home'}))"); };
                RegisteredWaitHandle waits = null;
                window.Load += delegate { waits = ThreadPool.RegisterWaitForSingleObject(opened, delegate { window.BeginInvoke(open); }, null, -1, false); };
                window.FormClosing += (sender, e) => { if (!e.Cancel && waits != null) waits.Unregister(null); };
                window.Shown += async delegate {
                    try {
                        string profile = Path.Combine(Data, @"Jarvis\WebView");
                        var env = await CoreWebView2Environment.CreateAsync(null, profile);
                        await view.EnsureCoreWebView2Async(env);
                        // The page reports the island's box (and any open dialog's); the window takes exactly that shape.
                        view.CoreWebView2.WebMessageReceived += (sender, message) => {
                            string text = message.TryGetWebMessageAsString() ?? "";
                            // The red close button: quits urPal, but only when urPal's own page asks.
                            // The buddy (Buddy.cs): the flower by your pointer and the purple cursor while urPal works.
                            if (text.StartsWith("buddy ")) {
                                if (message.Source.StartsWith(address.GetLeftPart(UriPartial.Authority) + "/", StringComparison.OrdinalIgnoreCase)) Buddy.Message(text);
                                return;
                            }
                            // Ctrl+Alt+Enter / Ctrl+Alt+Backspace for the waiting approval card (ApprovalKeys.cs).
                            if (text.StartsWith("keys approval ")) {
                                if (message.Source.StartsWith(address.GetLeftPart(UriPartial.Authority) + "/", StringComparison.OrdinalIgnoreCase)) {
                                    string got = ApprovalKeys.Message(text);
                                    view.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new CustomEvent('urpal-approval-keys',{detail:'" + got + "'}))");
                                }
                                return;
                            }
                            if (text.StartsWith("pictures ")) {
                                if (message.Source.StartsWith(address.GetLeftPart(UriPartial.Authority) + "/", StringComparison.OrdinalIgnoreCase)) { unseen = text == "pictures without island"; pictures(); }
                                return;
                            }
                            if (text == "quit") {
                                if (message.Source.StartsWith(address.GetLeftPart(UriPartial.Authority) + "/", StringComparison.OrdinalIgnoreCase)) { quitting = true; window.Close(); }
                                return;
                            }
                            if (text == "none") {
                                window.Shape(new Region(Rectangle.Empty));
                                return;
                            }
                            using (var path = new GraphicsPath()) {
                                foreach (string item in text.Split(';')) {
                                    string[] part = item.Split(',');
                                    // x,y,w,h then the corners: top-left, top-right, bottom-right, bottom-left.
                                    // (Older pages sent one bottom radius and maybe one top radius.)
                                    int x, y, w, h;
                                    int[] c = new int[4];
                                    if (part.Length < 5 || part.Length > 8 || part.Length == 7 || !int.TryParse(part[0], out x) || !int.TryParse(part[1], out y) ||
                                        !int.TryParse(part[2], out w) || !int.TryParse(part[3], out h) || w <= 0 || h <= 0)
                                        continue;
                                    bool good = true;
                                    if (part.Length == 8) { for (int i = 0; i < 4; i++) good &= int.TryParse(part[4 + i], out c[i]); }
                                    else {
                                        int r, t;
                                        good = int.TryParse(part[4], out r);
                                        if (part.Length == 6) good &= int.TryParse(part[5], out t); else t = r;
                                        c[0] = c[1] = t; c[2] = c[3] = r;
                                    }
                                    if (!good) continue;
                                    int[] d = new int[4];
                                    for (int i = 0; i < 4; i++) d[i] = Math.Max(0, Math.Min(2 * c[i], Math.Min(w, h)));
                                    path.StartFigure();
                                    if (d[0] + d[1] + d[2] + d[3] == 0) path.AddRectangle(new Rectangle(x, y, w, h));
                                    else {
                                        if (d[0] > 0) path.AddArc(x, y, d[0], d[0], 180, 90); else path.AddLine(x, y, x, y);
                                        if (d[1] > 0) path.AddArc(x + w - d[1], y, d[1], d[1], 270, 90); else path.AddLine(x + w, y, x + w, y);
                                        if (d[2] > 0) path.AddArc(x + w - d[2], y + h - d[2], d[2], d[2], 0, 90); else path.AddLine(x + w, y + h, x + w, y + h);
                                        if (d[3] > 0) path.AddArc(x, y + h - d[3], d[3], d[3], 90, 90); else path.AddLine(x, y + h, x, y + h);
                                        path.CloseFigure();
                                    }
                                }
                                if (path.PointCount == 0) return;
                                path.FillMode = FillMode.Winding;
                                window.Shape(new Region(path));
                            }
                        };
                        await view.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(IslandScript);
                        view.CoreWebView2.NavigationCompleted += delegate { sideSent = null; screenSent = null; };  // tell a reloaded page again
                        view.CoreWebView2.ProcessFailed += (sender, failed) => {
                            if (failed.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) show();  // the page is empty then
                            else if (failed.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited) {
                                startAgain = !second || DateTime.UtcNow - began > TimeSpan.FromMinutes(2);  // not over and over
                                quit();
                            }
                        };
                        Buddy.Start(window, view);
                        ready = true;
                        show();
                        ApprovalKeys.Pressed = which => {
                            if (view.CoreWebView2 != null)
                                view.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new CustomEvent('urpal-approval-key',{detail:'" + which + "'}))");
                        };
                    } catch (WebView2RuntimeNotFoundException) {
                        if (MessageBox.Show(window, "urPal needs Microsoft Edge WebView2, a free part of Windows that isn't on this PC.\n\nPress OK for Microsoft's page, install it from there, then open urPal again.",
                                            appName, MessageBoxButtons.OKCancel) == DialogResult.OK) Process.Start(WebViewPage);
                        quit();
                    } catch (Exception e) {
                        if (!window.IsDisposed) {
                            MessageBox.Show(window, e.Message, "urPal startup");
                            quit();
                        }
                    }
                };
                Application.Run(window);
            }
        } catch (Exception e) {
            MessageBox.Show(e.Message, "urPal");
        } finally {
            backend.Stop();
        }
        return startAgain;
    }
}

