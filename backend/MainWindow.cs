using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// urPal's main window: what it did, with Undo, and every setting (frontend/project/app/window). An ordinary window with a button in the taskbar, next to the
// island and no part of it. It's there from the start, minimized, so it never takes the keyboard from the app somebody types in. Closing it only puts it away:
// the icon by the clock brings it back, and urPal goes on.
class MainWindow : Form {
    [DllImport("user32.dll")]
    static extern bool ShowWindow(IntPtr window, int command);
    [DllImport("user32.dll")]
    static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")]
    static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint flags);
    [DllImport("user32.dll")]
    static extern bool SetWindowDisplayAffinity(IntPtr window, uint affinity);
    [DllImport("dwmapi.dll")]
    static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);
    [StructLayout(LayoutKind.Sequential)]
    struct Caption { public uint Flags, Mask; }
    [DllImport("uxtheme.dll")]
    static extern int SetWindowThemeAttribute(IntPtr window, int part, ref Caption what, int size);

    readonly WebView2 view = new WebView2();
    readonly Timer later = new Timer();
    CoreWebView2Environment browser;
    Uri address;
    readonly Timer back = new Timer();
    bool began, asked, seen, leaves, gone;
    static readonly uint NotInThis = IslandWindow.RegisterWindowMessage("urPal not in this picture");  // the same name in desktop_apps.py
    public bool Allowed;            // the user agreed to what's shared with Gemini: nothing of urPal opens before that
    public bool WantsKeys;          // its page waits for a new shortcut: the one that works now is an answer too, and doesn't start voice mode
    public Action<string> Said;     // what its page asks the launcher for

    public MainWindow(string name, Icon icon, float scale) {
        Text = name;
        if (icon != null) Icon = icon;
        BackColor = Color.Black;
        StartPosition = FormStartPosition.Manual;
        Rectangle screen = Screen.PrimaryScreen.WorkingArea;
        ClientSize = new Size(Math.Min((int)(860 * scale), screen.Width * 9 / 10), Math.Min((int)(600 * scale), screen.Height * 9 / 10));
        MinimumSize = new Size((int)(500 * scale), (int)(420 * scale));
        Location = new Point(screen.Left + (screen.Width - Width) / 2, screen.Top + (screen.Height - Height) / 2);
        view.DefaultBackgroundColor = Color.Black;
        view.AllowExternalDrop = false;
        view.Dock = DockStyle.Fill;
        view.Visible = false;
        Controls.Add(view);
        later.Interval = 4000;
        later.Tick += delegate { later.Stop(); Page(); };
        back.Interval = 400;
        back.Tick += delegate { Gone(false); };
    }

    // Black up to the edge, with nothing written in the title bar. What an older Windows doesn't know of this it leaves out.
    protected override void OnHandleCreated(EventArgs e) {
        base.OnHandleCreated(e);
        int dark = 1, black = 0, edge = 0x282424;  // blue, green, red
        DwmSetWindowAttribute(Handle, 20, ref dark, 4);   // DWMWA_USE_IMMERSIVE_DARK_MODE
        DwmSetWindowAttribute(Handle, 35, ref black, 4);  // DWMWA_CAPTION_COLOR
        DwmSetWindowAttribute(Handle, 34, ref edge, 4);   // DWMWA_BORDER_COLOR
        var nothing = new Caption { Flags = 3, Mask = 3 };  // neither text nor icon
        SetWindowThemeAttribute(Handle, 1, ref nothing, 8);
        Gone(false);
    }

    // While a task runs it isn't in the pictures urPal takes of the screen, but in the user's own ones it is: it goes out of a picture when urPal asks for that (WndProc),
    // and is back a moment after the last one. Real: it was gone from Win+Shift+S for as long as urPal worked.
    public void Unseen(bool now) {
        leaves = now;
        if (!now) Gone(false);
    }

    void Gone(bool now) {
        back.Stop();
        if (now) back.Start();
        if (!IsHandleCreated || now && gone) return;
        gone = now;
        SetWindowDisplayAffinity(Handle, now ? 0x11u : 0u);  // WDA_EXCLUDEFROMCAPTURE: it holds for the next picture already
    }

    public void Ready(CoreWebView2Environment environment) { browser = environment; }

    // The address of its page, a new one each time the backend starts.
    public void Home(Uri to) {
        address = to;
        if (view.CoreWebView2 != null) view.CoreWebView2.Navigate(new Uri(address, "window.html").AbsoluteUri);
    }

    // With urPal's start: minimized, and its page once the PC has had time for the rest.
    public void Begin() {
        if (began) return;
        began = true;
        ShowWindow(Handle, 7);  // SW_SHOWMINNOACTIVE: a minimized form's own Show() takes the keyboard
        later.Start();
    }

    public void Open() {
        began = true;
        later.Stop();
        Page();
        if (!Visible) Show();
        if (WindowState == FormWindowState.Minimized) ShowWindow(Handle, 9);  // SW_RESTORE: to the size it had
        BringToFront();  // one that made way (WndProc) can still have the keyboard: Activate alone left it behind the others
        Activate();
    }

    // A request was given here: what was in front before comes back, and urPal works there.
    public void Away() { ShowWindow(Handle, 6); }  // SW_MINIMIZE

    async void Page() {
        if (asked || browser == null || address == null) return;
        asked = true;
        try {
            await view.EnsureCoreWebView2Async(browser);
            CoreWebView2 page = view.CoreWebView2;
            page.Settings.AreDefaultContextMenusEnabled = false;
            page.Settings.AreBrowserAcceleratorKeysEnabled = false;  // F5, Ctrl+P, zoom; Ctrl+C and Ctrl+V go on working
            page.Settings.IsZoomControlEnabled = false;
            page.Settings.IsStatusBarEnabled = false;
            page.NewWindowRequested += (sender, asks) => { asks.Handled = true; };
            page.NavigationStarting += (sender, goes) => { if (!Ours(goes.Uri)) goes.Cancel = true; };
            page.WebMessageReceived += (sender, message) => { if (Ours(message.Source) && Said != null) Said(message.TryGetWebMessageAsString() ?? ""); };
            page.ProcessFailed += (sender, failed) => { if (failed.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) Home(address); };
            page.NavigationCompleted += delegate { Sleep(); };
            Home(address);
        } catch (Exception) { asked = false; }  // the island says what's wrong with the browser; the next Open tries again
    }

    bool Ours(string page) {
        return page != null && page.StartsWith(address.GetLeftPart(UriPartial.Authority) + "/", StringComparison.OrdinalIgnoreCase);
    }

    // An event for its page.
    public void Tell(string what) {
        if (view.CoreWebView2 != null) view.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new CustomEvent('urpal-window',{detail:'" + what + "'}))");
    }

    // Out of sight its page sleeps: no work for the PC, and little memory.
    void Look() {
        bool now = Visible && WindowState != FormWindowState.Minimized;
        if (now == seen) return;
        seen = view.Visible = now;  // one that sleeps wakes up by being shown
        Sleep();
    }

    async void Sleep() {
        if (seen || view.CoreWebView2 == null) return;
        try { await view.CoreWebView2.TrySuspendAsync(); } catch (Exception) { }  // shown again meanwhile
    }

    protected override void OnDeactivate(EventArgs e) { base.OnDeactivate(e); WantsKeys = false; }
    protected override void OnVisibleChanged(EventArgs e) { base.OnVisibleChanged(e); Look(); }
    protected override void OnResize(EventArgs e) {
        base.OnResize(e);
        Look();
        if (Opened()) BeginInvoke(new Action(delegate { if (Opened()) Open(); }));
    }

    // Opened with its button in the taskbar for the first time. Begin showed it past the form, which still takes itself for hidden then, and so its page too: the window was empty.
    bool Opened() { return began && !Visible && WindowState != FormWindowState.Minimized && IsWindowVisible(Handle); }

    protected override void OnFormClosing(FormClosingEventArgs e) {
        if (e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; Hide(); }
        base.OnFormClosing(e);
    }

    // urPal is about to click what's under it (desktop_apps.make_way): it goes behind all the others.
    protected override void WndProc(ref Message message) {
        if (message.Msg == NotInThis) {
            if (leaves) Gone(true);
            message.Result = new IntPtr(leaves ? 1 : 0);
            return;
        }
        if (message.Msg != IslandWindow.MakeWay) { base.WndProc(ref message); return; }
        SetWindowPos(Handle, new IntPtr(1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010);  // HWND_BOTTOM, without the keyboard
        message.Result = new IntPtr(1);
    }
}
