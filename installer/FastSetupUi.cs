// The setup window: one card of koi water floating on the desktop, like the app's own cards
// (pond-card.tsx), with nothing behind it. "Install Fast urPal", three short privacy lines, a progress bar, and pill buttons
// (Cancel, Install). The Gemini key page (Get a free key, How?, Continue) and the How? guide use the same card.
// The window is a picture with see-through parts (UpdateLayeredWindow), and Windows shows no controls on such a window: the
// buttons and the key box are real ones, for the mouse, the keyboard and screen readers, but what's seen of them is painted here.
// Built with the C# 5 compiler that comes with Windows, so no newer language features.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Net;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

/// The display's scale, Windows' newer fonts where it has them, and round corners.
static class Ui {
    public static float K = 1f;                                   // display scale (1 = 100%)
    public static int S(float value) { return (int)Math.Round(value * K); }

    static string Pick(string want, string fallback) {
        using (var font = new Font(want, 10f)) return font.Name == want ? want : fallback;
    }
    static readonly string BodyFace = Pick("Segoe UI Variable Text", "Segoe UI");
    static readonly string SemiFace = Pick("Segoe UI Variable Text Semibold", "Segoe UI Semibold");
    static readonly string TitleFace = Pick("Segoe UI Variable Display", "Segoe UI");
    public static Font Body(float size) { return new Font(BodyFace, size); }
    public static Font Semi(float size) { return new Font(SemiFace, size); }
    public static Font Title(float size) { return new Font(TitleFace, size, FontStyle.Bold); }

    public static GraphicsPath Round(RectangleF r, float radius) {
        float d = Math.Min(radius * 2, Math.Min(r.Width, r.Height));
        var path = new GraphicsPath();
        if (d <= 0) { path.AddRectangle(r); return path; }
        path.AddArc(r.X, r.Y, d, d, 180, 90);
        path.AddArc(r.Right - d, r.Y, d, d, 270, 90);
        path.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
        path.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
        path.CloseFigure();
        return path;
    }

    public static void Smooth(Graphics g) {
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
        g.InterpolationMode = InterpolationMode.HighQualityBicubic;
    }
}

static class Sunset {
    public static readonly Color Ink = Color.FromArgb(0x34, 0x11, 0x0A);                 // words and filled pills
    public static readonly Color On = Color.FromArgb(0xFF, 0xD9, 0xB8);                  // on filled pills
    public static readonly Color Veil = Color.FromArgb(34, 70, 20, 0);                   // the other pills, the key box, the bar's track
    static string icons;
    /// Windows' own icon font (Segoe Fluent Icons on Windows 11, Segoe MDL2 Assets on Windows 10).
    public static string IconFace {
        get {
            if (icons == null) {
                icons = "";
                using (var fonts = new InstalledFontCollection())
                    foreach (var family in fonts.Families)
                        if (family.Name == "Segoe Fluent Icons" || (family.Name == "Segoe MDL2 Assets" && icons == "")) icons = family.Name;
            }
            return icons;
        }
    }
}

/// A pill: filled (ink with peach text) or a soft veil. The window paints it (DrawOn).
class SunsetPill : Control {
    readonly bool filled;
    protected bool hover;

    public SunsetPill(string text, bool filled) {
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.Selectable, true);
        this.filled = filled;
        Text = text;
        AccessibleRole = AccessibleRole.PushButton;
        Font = Ui.Semi(10f);
        Cursor = Cursors.Hand;
        Size = new Size(TextRenderer.MeasureText(text, Font).Width + Ui.S(36), Ui.S(40));
    }

    protected void Changed() { if (Parent != null) Parent.Invalidate(); }
    protected override void OnMouseEnter(EventArgs e) { hover = true; Changed(); base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { hover = false; Changed(); base.OnMouseLeave(e); }
    protected override void OnGotFocus(EventArgs e) { Changed(); base.OnGotFocus(e); }
    protected override void OnLostFocus(EventArgs e) { Changed(); base.OnLostFocus(e); }
    protected override void OnEnabledChanged(EventArgs e) { Cursor = Enabled ? Cursors.Hand : Cursors.Default; Changed(); base.OnEnabledChanged(e); }
    protected override bool IsInputKey(Keys key) { return key == Keys.Enter || base.IsInputKey(key); }
    protected override void OnKeyDown(KeyEventArgs e) {
        if (e.KeyCode == Keys.Enter || e.KeyCode == Keys.Space) { e.Handled = true; OnClick(EventArgs.Empty); } else base.OnKeyDown(e);
    }
    protected override void OnPaintBackground(PaintEventArgs e) { }

    /// keys: the keyboard is in use, so the pill it's on shows a line round it.
    public virtual void DrawOn(Graphics g, StringFormat middle, bool keys) {
        var r = new RectangleF(Left + .5f, Top + .5f, Width - 1, Height - 1);
        using (var path = Ui.Round(r, r.Height / 2))
        using (var fill = new SolidBrush(!filled ? Color.FromArgb(hover ? 62 : 34, 70, 20, 0) : !Enabled ? Color.FromArgb(120, Sunset.Ink) : hover ? Color.FromArgb(0x54, 0x21, 0x0F) : Sunset.Ink))
        using (var ink = new SolidBrush(filled ? Sunset.On : Enabled ? Sunset.Ink : Color.FromArgb(130, Sunset.Ink))) {
            g.FillPath(fill, path);
            g.DrawString(Text, Font, ink, r, middle);
            if (!keys || !Focused) return;
            r.Inflate(Ui.S(3), Ui.S(3));
            using (var ring = Ui.Round(r, r.Height / 2)) using (var pen = new Pen(Sunset.Ink, Ui.K * 1.5f)) g.DrawPath(pen, ring);
        }
    }
}

/// A box to tick, with its words beside it. All of it takes the click.
class SunsetTick : SunsetPill {
    public bool Ticked;

    public SunsetTick(string text, bool ticked) : base(text, false) {
        Ticked = ticked;
        AccessibleRole = AccessibleRole.CheckButton;
        Font = Ui.Body(10f);
        Width = TextRenderer.MeasureText(text, Font).Width + Ui.S(32);
    }

    protected override void OnClick(EventArgs e) {
        Ticked = !Ticked;
        Changed();
        AccessibilityNotifyClients(AccessibleEvents.StateChange, -1);
        base.OnClick(e);
    }

    protected override AccessibleObject CreateAccessibilityInstance() { return new Spoken(this); }
    class Spoken : ControlAccessibleObject {
        readonly SunsetTick tick;
        public Spoken(SunsetTick tick) : base(tick) { this.tick = tick; }
        public override AccessibleStates State { get { return base.State | (tick.Ticked ? AccessibleStates.Checked : AccessibleStates.None); } }
    }

    public override void DrawOn(Graphics g, StringFormat middle, bool keys) {
        float side = Ui.S(20);
        var box = new RectangleF(Left + .5f, Top + (Height - side) / 2f, side, side);
        using (var path = Ui.Round(box, side * .32f)) using (var ink = new SolidBrush(Sunset.Ink))
        using (var fill = new SolidBrush(Ticked ? Sunset.Ink : Color.FromArgb(hover ? 62 : 34, 70, 20, 0))) using (var rim = new Pen(Sunset.Ink, Ui.K * 1.4f)) {
            g.FillPath(fill, path);
            g.DrawPath(rim, path);
            if (Ticked) using (var on = new Pen(Sunset.On, Ui.K * 2f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                g.DrawLines(on, new[] { new PointF(box.X + side * .27f, box.Y + side * .53f), new PointF(box.X + side * .44f, box.Y + side * .69f), new PointF(box.X + side * .74f, box.Y + side * .33f) });
            var words = new RectangleF(box.Right + Ui.S(8), Top, Width, Height);
            using (var line = new StringFormat(StringFormat.GenericTypographic) { LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap | StringFormatFlags.NoClip }) g.DrawString(Text, Font, ink, words, line);
            if (!keys || !Focused) return;
            box.Inflate(Ui.S(3), Ui.S(3));
            using (var ring = Ui.Round(box, box.Height * .32f)) g.DrawPath(rim, ring);
        }
    }
}

class FastSetupForm : Form {
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd, int message, IntPtr wParam, IntPtr lParam);

    [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr hwnd, IntPtr screen, IntPtr to, ref Size size, IntPtr picture, ref Point from, int key, ref Blend blend, int how);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr hwnd);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr hwnd, IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateDIBSection(IntPtr dc, ref BitmapHeader header, int usage, out IntPtr bits, IntPtr section, int offset);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr thing);
    [StructLayout(LayoutKind.Sequential, Pack = 1)] struct Blend { public byte Op, Flags, Alpha, Format; }
    [StructLayout(LayoutKind.Sequential)] struct BitmapHeader { public int Size, Width, Height; public short Planes, Bits; public int Compression, ImageSize, X, Y, Used, Important; }

    const int W = 470, H = 366, Pad = 26, Edge = 22;   // logical px; Edge: see-through room round the card, for its shadow
    const int StripTop = 22, StripLow = 54, Words = 78;   // the koi swim by between the first two; the words begin at the third
    const int RestAfter = 30000;                          // ms with nothing pressed or moved: the water stands still, until there is
    readonly bool haveKey = File.Exists(Setup.KeyFile) && File.ReadAllText(Setup.KeyFile).Trim().Length > 0;
    readonly TextBox keyBox = new TextBox();
    readonly Font title, subtitle, body, small, icon;
    readonly StringFormat line = new StringFormat(StringFormat.GenericTypographic) { FormatFlags = StringFormatFlags.NoClip };
    readonly StringFormat middle = new StringFormat(StringFormat.GenericTypographic) { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center };

    bool withWindows = Setup.AtStartup(true);          // the box on the first page: ticked on a new PC, and as it is now on one that has urPal

    enum Page { Welcome, Key, How, Installing, Done, Problem }
    Page page = Page.Welcome;
    string heading, sub;
    string[] lines = new string[0], glyphs = new string[0];
    string progress;
    string told, refused;                             // the key page: what Google said about a key, and the one it didn't take
    int percent = -1;
    bool busy, keys;

    // The picture of the window: memory Windows takes it from (canvas), and its parts.
    Bitmap canvas, words, ground;                     // ground: the water in full size
    IntPtr canvasDc, canvasBits;
    int[] shadow;                                     // the pixels under the card's round corners
    readonly KoiWater water = new KoiWater(W, H);
    readonly Koi[] koi = { new Koi(69, Color.White, Color.FromArgb(0xEA, 0x4A, 0x1F), 0), new Koi(58, Color.FromArgb(0xFF, 0xF4, 0xE4), Color.FromArgb(0xFF, 0xB0, 0x3A), 1),
                           new Koi(62, Color.FromArgb(0xFF, 0xF4, 0xE4), Color.FromArgb(0xD9, 0x2F, 0x1C), 2), new Koi(50, Color.FromArgb(0xFF, 0xD9, 0xA6), Color.FromArgb(0xEA, 0x4A, 0x1F), 3) };
    readonly Koi guide = new Koi(34, Color.White, Color.FromArgb(0xEA, 0x4A, 0x1F), 4);   // swims ahead of the progress bar
    readonly System.Windows.Forms.Timer clock = new System.Windows.Forms.Timer { Interval = 30 };
    readonly Stopwatch time = Stopwatch.StartNew();
    double last, watered = -1, touched, round = .6, filled;
    bool caret, stale = true;

    public FastSetupForm() {
        using (var g = CreateGraphics()) Ui.K = g.DpiX / 96f;
        Text = Setup.Name + " Setup";
        Icon = Setup.Logo();
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(Ui.S(W + 2 * Edge), Ui.S(H + 2 * Edge));
        title = Ui.Title(16f);
        subtitle = Ui.Body(10f);
        body = Ui.Body(10f);
        small = Ui.Body(9f);
        icon = Sunset.IconFace != "" ? new Font(Sunset.IconFace, 11f) : null;

        keyBox.BorderStyle = BorderStyle.None;
        keyBox.Font = Ui.Body(11f);
        keyBox.UseSystemPasswordChar = true;

        MouseDown += Drag;
        MouseMove += delegate { Wake(); };
        KeyPreview = true;
        KeyDown += (sender, e) => {
            if (e.KeyCode == Keys.Tab) { keys = true; Invalidate(); }
            Wake();
            if (e.KeyCode == Keys.Escape && !busy) Close();
        };
        keyBox.KeyUp += delegate { Invalidate(); };           // the caret moved, or some of it was selected
        keyBox.MouseUp += delegate { Invalidate(); };
        clock.Tick += delegate { Draw(); };
        FormClosed += delegate { clock.Stop(); };
        // Alt+F4 while it installs: closing the window ends the program, in the middle of it.
        FormClosing += (sender, e) => { if (busy && e.CloseReason == CloseReason.UserClosing) e.Cancel = true; };
        ShowWelcome();
    }

    protected override CreateParams CreateParams {
        get { var p = base.CreateParams; p.ExStyle |= 0x80000; return p; }  // WS_EX_LAYERED: only what's painted is there
    }

    protected override void OnShown(EventArgs e) { base.OnShown(e); Wake(); }
    protected override void OnPaintBackground(PaintEventArgs e) { }
    protected override void OnInvalidated(InvalidateEventArgs e) { base.OnInvalidated(e); stale = true; Wake(); }

    void Wake() {
        touched = time.ElapsedMilliseconds;
        if (Visible) clock.Start();
    }

    void Drag(object sender, MouseEventArgs e) {
        if (e.Button != MouseButtons.Left) return;
        foreach (Control control in Controls) if (control.Bounds.Contains(e.Location)) { control.Select(); return; }  // a control's own place is never the handle
        ReleaseCapture();
        SendMessage(Handle, 0xA1, new IntPtr(2), IntPtr.Zero);          // WM_NCLBUTTONDOWN on the caption
    }

    // ---------- pages ----------

    void Reset(Page next, string head, string under) {
        page = next;
        heading = head;
        sub = under;
        lines = new string[0];
        glyphs = new string[0];
        progress = null;
        percent = -1;
        AcceptButton = null;
        foreach (Control control in new System.Collections.ArrayList(Controls)) {
            Controls.Remove(control);
            if (control != keyBox) control.Dispose();
        }
    }

    /// Pills along the bottom: `left` from the left edge, `right` from the right edge (the last is the main one).
    void Buttons(SunsetPill[] left, SunsetPill[] right) {
        int y = Ui.S(Edge + H - Pad) - Ui.S(40), x = Ui.S(Edge + Pad);
        foreach (var pill in left) { pill.Location = new Point(x, y); Controls.Add(pill); x += pill.Width + Ui.S(8); }
        x = Ui.S(Edge + W - Pad);
        for (int i = right.Length - 1; i >= 0; i--) {
            x -= right[i].Width;
            right[i].Location = new Point(x, y);
            Controls.Add(right[i]);
            x -= Ui.S(8);
        }
        AccessibleDescription = heading + ". " + sub + ". " + string.Join(". ", lines);
        Invalidate();
    }

    void ShowWelcome() {
        Reset(Page.Welcome, "Install Fast urPal", "Works on your screen while you watch, live");
        lines = new[] { "Shares open windows with Gemini only during a task",
                        "Asks before anything that can't be undone",
                        "Uses your own free Gemini key, kept on this PC" };
        glyphs = new[] { "", "", "" };              // view, shield, key
        var cancel = new SunsetPill("Cancel", false);
        cancel.Click += delegate { Close(); };
        var install = new SunsetPill("Install", true);
        install.Click += delegate { ShowKey(); };
        var start = new SunsetTick("Start with Windows", withWindows);
        start.Click += delegate { withWindows = start.Ticked; };
        Buttons(new SunsetPill[] { start }, new[] { cancel, install });
        install.Select();
    }

    void ShowKey() {
        Reset(Page.Key, "Add your free Gemini key", "Fast urPal thinks with Google's Gemini");
        keyBox.Location = new Point(Ui.S(Edge + Pad + 14), Ui.S(Edge + Words + 66 + 11));
        keyBox.Width = Ui.S(W - 2 * Pad - 28);
        keyBox.AccessibleName = "Your Gemini key";
        Controls.Add(keyBox);
        var get = new SunsetPill("Get a free key  ↗", false);
        get.Click += delegate { Process.Start("https://aistudio.google.com/apikey"); };
        var how = new SunsetPill("How?", false);
        how.Click += delegate { ShowHow(); };
        var next = new SunsetPill("Continue", true);
        told = null;
        EventHandler check = delegate { told = null; next.Enabled = haveKey || keyBox.Text.Trim().Length >= 20; };
        keyBox.TextChanged -= KeyChanged;
        keyBox.TextChanged += KeyChanged;
        keyChanged = check;
        check(null, null);
        next.Click += delegate { if (next.Enabled) TryKey(next); };
        Buttons(new[] { get, how }, new[] { next });
        keyBox.Select();
    }

    /// On to the install, once Google took the key: one with a piece missing only showed at the first task. Never a dead end: without
    /// internet, or when it's pressed again with the same key, it goes on.
    void TryKey(SunsetPill next) {
        string key = keyBox.Text.Trim();
        if (key == "" || key == refused) { StartInstall(); return; }
        next.Enabled = false;
        Tell("Asking Google whether this key works…");
        var ask = new Thread(() => {
            string state = KeyState(key);
            try {
                BeginInvoke(new Action(() => {
                    if (page != Page.Key || keyBox.Text.Trim() != key) return;   // it was changed meanwhile, or they went back
                    if (state != "invalid") { StartInstall(); return; }
                    refused = key;
                    next.Enabled = true;
                    Tell("Google didn't take this key. Check that you copied all of it, or press Continue again to use it anyway.");
                }));
            } catch (InvalidOperationException) { /* the window was closed */ }
        });
        ask.IsBackground = true;
        ask.Start();
    }

    void Tell(string text) {
        told = keyBox.AccessibleDescription = text;
        Invalidate();
    }

    /// "ok", "invalid" or "offline", the way the app's own settings ask (library.check_key). Listing a model uses up none of the free requests.
    public static string KeyState(string key) {
        if (!Regex.IsMatch(key, @"^[A-Za-z0-9._\-]{20,200}$")) return "invalid";
        try {
            ServicePointManager.SecurityProtocol |= (SecurityProtocolType)3072;  // TLS 1.2, which .NET doesn't take by itself on every PC
            var request = (HttpWebRequest)WebRequest.Create(Models);
            request.Headers["x-goog-api-key"] = key;
            request.Timeout = request.ReadWriteTimeout = 8000;
            using (request.GetResponse()) return "ok";
        } catch (WebException e) {
            var answer = e.Response as HttpWebResponse;
            int code = answer == null ? 0 : (int)answer.StatusCode;
            return code == 400 || code == 401 || code == 403 ? "invalid" : "offline";
        } catch (Exception) {
            return "offline";
        }
    }
    static string Models = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1";

    EventHandler keyChanged;
    void KeyChanged(object sender, EventArgs e) { if (keyChanged != null) keyChanged(sender, e); Invalidate(); }

    void ShowHow() {
        Reset(Page.How, "Get a free key in 3 steps", "It's free and takes about a minute");
        lines = new[] { "Press \"Get a free key\" and sign in with Google",
                        "Press \"Create API key\", then copy the key",
                        "Paste it here and press Continue" };
        glyphs = new[] { "1", "2", "3" };
        var get = new SunsetPill("Get a free key  ↗", false);
        get.Click += delegate { Process.Start("https://aistudio.google.com/apikey"); };
        var ok = new SunsetPill("Got it", true);
        ok.Click += delegate { ShowKey(); };
        Buttons(new[] { get }, new[] { ok });
        ok.Select();
    }

    void StartInstall() {
        string key = keyBox.Text.Trim();
        Reset(Page.Installing, "Installing Fast urPal", "Works on your screen while you watch, live");
        lines = new[] { "Shares open windows with Gemini only during a task",
                        "Asks before anything that can't be undone",
                        "Uses your own free Gemini key, kept on this PC" };
        glyphs = new[] { "", "", "" };
        progress = "Getting ready…";
        percent = 0;
        busy = true;
        var cancel = new SunsetPill("Cancel", false) { Enabled = false };
        var install = new SunsetPill("Install", true) { Enabled = false };
        Buttons(new SunsetPill[0], new[] { cancel, install });
        var worker = new Thread(() => {
            var clock = Stopwatch.StartNew();
            try {
                Setup.Install(key, withWindows, (text, value) => BeginInvoke(new Action(() => {
                    progress = text.TrimEnd('.', '…') + "… " + value + "%";
                    percent = value;
                    Invalidate();
                })));
                // Fast PCs finish in a blink: hold the screen long enough to see the bar fill.
                Thread.Sleep((int)Math.Max(500, 2000 - clock.ElapsedMilliseconds));
                BeginInvoke(new Action(ShowDone));
            } catch (Exception e) {
                BeginInvoke(new Action(() => ShowProblem(e.Message)));
            }
        });
        worker.IsBackground = true;
        worker.Start();
    }

    void ShowDone() {
        busy = false;
        try {
            Setup.Start();
        } catch (Exception) { /* they can open it from the Start menu */ }
        Reset(Page.Done, "Fast urPal is ready", "Hover Pal's orb at the top of your screen and ask");
        lines = new[] { "Open it any time from the Start menu: Fast urPal",
                        "To quit, right-click Pal's eyes by the clock, then Quit" };
        glyphs = new[] { "", "" };                          // search, close
        progress = "Installed 100%";
        percent = 100;
        var done = new SunsetPill("Done", true);
        done.Click += delegate { Close(); };
        Buttons(new SunsetPill[0], new[] { done });
        done.Select();
    }

    void ShowProblem(string message) {
        busy = false;
        Reset(Page.Problem, "Setup couldn't finish", "Close Fast urPal if it's open, then try again");
        lines = new[] { message };
        glyphs = new[] { "" };                                    // error
        var close = new SunsetPill("Close", false);
        close.Click += delegate { Close(); };
        var retry = new SunsetPill("Try again", true);
        retry.Click += delegate { ShowKey(); };
        Buttons(new SunsetPill[0], new[] { close, retry });
    }

    // ---------- painting ----------

    static float P(float value) { return value * Ui.K; }

    /// The next picture of the window.
    void Draw() {
        double now = time.ElapsedMilliseconds, seconds = Math.Min(.1, (now - last) / 1000);
        last = now;
        if (canvas == null) Prepare();
        bool blink = keyBox.Focused && (now - touched) % 1060 < 530;
        if (blink != caret) { caret = blink; stale |= page == Page.Key; }
        bool all = stale || now - watered > 100;          // the whole card, or only where the koi swim
        if (stale) PaintWords();
        stale = false;
        if (now - watered > 100) { water.Paint(20 + now / 1000 * .6, new RectangleF(Pad, Words, W - 2 * Pad, H - Words - Pad)); watered = now; PaintGround(); }

        using (var g = Graphics.FromImage(canvas)) {
            var card = new Rectangle(Ui.S(Edge), Ui.S(Edge), Ui.S(W), Ui.S(H));
            g.SetClip(all ? card : new Rectangle(card.X, card.Y, card.Width, Ui.S(Words)));
            if (!all && percent >= 0) g.SetClip(new Rectangle(card.X, card.Y + Ui.S(H - Pad - 40 - 40), card.Width, Ui.S(36)), CombineMode.Union);
            g.CompositingMode = CompositingMode.SourceCopy;
            g.DrawImage(ground, card, 0, 0, card.Width, card.Height, GraphicsUnit.Pixel);
            g.CompositingMode = CompositingMode.SourceOver;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TranslateTransform(card.X, card.Y);
            g.ScaleTransform(Ui.K, Ui.K);
            // The same round as the app's koi: to the right above, back to the left below, each at its own place on it.
            round += seconds * .2;
            for (int i = 0; i < koi.Length; i++) {
                double a = round + i * Math.PI * 2 / koi.Length + .22 * Math.Sin(now / 4100 + i * 2), sway = Math.Sin(now / 700 + i * 2) * 1.6;
                koi[i].Swim(W * (.5 - .72 * Math.Cos(a)), (StripTop + StripLow) / 2.0 - (StripLow - StripTop) / 2.0 * Math.Max(-1, Math.Min(1, Math.Sin(a) * 1.5)) + sway, seconds);
                koi[i].Draw(g);
            }
            if (percent >= 0) {                       // the bar fills behind a small koi
                float bar = H - Pad - 40 - 26, wide = W - 2 * Pad;
                filled += (percent / 100.0 - filled) * (1 - Math.Exp(-seconds * 5));
                float nose = (float)Math.Max(8, wide * filled);
                using (var path = Ui.Round(new RectangleF(Pad, bar, nose, 8), 4)) using (var ink = new SolidBrush(Sunset.Ink)) g.FillPath(ink, path);
                if (busy) { guide.Swim(Pad + nose + 26, bar + 4 + Math.Sin(now / 260) * 1.2, seconds); guide.Draw(g); }
            }
            g.ResetTransform();
            g.DrawImage(words, new Rectangle(0, 0, words.Width, words.Height), 0, 0, words.Width, words.Height, GraphicsUnit.Pixel);
        }
        RoundCorners();
        Put((byte)(255 * Math.Min(1, now / 220)));
        if (now - touched > RestAfter && !busy) clock.Stop();
    }

    /// The water's small picture, drawn larger.
    void PaintGround() {
        using (var g = Graphics.FromImage(ground)) using (var smooth = new ImageAttributes()) {
            smooth.SetWrapMode(WrapMode.TileFlipXY);
            g.CompositingMode = CompositingMode.SourceCopy;
            g.InterpolationMode = InterpolationMode.Bilinear;
            g.PixelOffsetMode = PixelOffsetMode.Half;
            g.DrawImage(water.Picture, new Rectangle(0, 0, ground.Width, ground.Height), 0, 0, (float)W / KoiWater.Step, (float)H / KoiWater.Step, GraphicsUnit.Pixel, smooth);
        }
    }

    /// Memory for the picture, with the card's soft shadow in it.
    void Prepare() {
        var header = new BitmapHeader { Size = 40, Width = ClientSize.Width, Height = -ClientSize.Height, Planes = 1, Bits = 32 };
        canvasDc = CreateCompatibleDC(IntPtr.Zero);
        SelectObject(canvasDc, CreateDIBSection(canvasDc, ref header, 0, out canvasBits, IntPtr.Zero, 0));
        canvas = new Bitmap(header.Width, -header.Height, header.Width * 4, PixelFormat.Format32bppPArgb, canvasBits);
        words = new Bitmap(canvas.Width, canvas.Height, PixelFormat.Format32bppPArgb);
        ground = new Bitmap(Ui.S(W), Ui.S(H), PixelFormat.Format32bppPArgb);
        canvas.SetResolution(96 * Ui.K, 96 * Ui.K);
        words.SetResolution(96 * Ui.K, 96 * Ui.K);
        using (var g = Graphics.FromImage(canvas)) {
            Ui.Smooth(g);
            for (int i = 16; i > 0; i--) using (var path = Ui.Round(new RectangleF(P(Edge - i), P(Edge - i + 5), P(W + 2 * i), P(H + 2 * i)), P(28 + i)))
                using (var dark = new SolidBrush(Color.FromArgb(3 + (16 - i) / 5, 60, 15, 0))) g.FillPath(dark, path);
        }
        shadow = new int[canvas.Width * canvas.Height];
        Marshal.Copy(canvasBits, shadow, 0, shadow.Length);
    }

    /// The card's four corners: outside the round edge only the shadow is left.
    void RoundCorners() {
        int left = Ui.S(Edge), top = left, right = left + Ui.S(W), low = top + Ui.S(H), r = Ui.S(28);
        var row = new int[r];
        for (int y = 0; y < r; y++) foreach (int py in new[] { top + y, low - 1 - y }) foreach (bool far in new[] { false, true }) {
            int start = py * canvas.Width + (far ? right - r : left);
            var at = new IntPtr(canvasBits.ToInt64() + start * 4L);
            Marshal.Copy(at, row, 0, r);
            for (int x = 0; x < r; x++) {
                double dx = r - .5 - (far ? r - 1 - x : x), dy = r - .5 - y, inside = Math.Max(0, Math.Min(1, r - Math.Sqrt(dx * dx + dy * dy) + .5));
                if (inside < 1) row[x] = Mix(shadow[start + x], row[x], inside);
            }
            Marshal.Copy(row, 0, at, r);
        }
    }
    static int Mix(int a, int b, double much) {
        int mixed = 0;
        for (int shift = 0; shift < 32; shift += 8) mixed |= (int)(((a >> shift) & 255) * (1 - much) + ((b >> shift) & 255) * much + .5) << shift;
        return mixed;
    }

    /// Onto the screen.
    void Put(byte alpha) {
        var size = canvas.Size;
        var from = new Point(0, 0);
        var blend = new Blend { Alpha = alpha, Format = 1 };  // AC_SRC_ALPHA
        IntPtr screen = GetDC(IntPtr.Zero);
        UpdateLayeredWindow(Handle, screen, IntPtr.Zero, ref size, canvasDc, ref from, 0, ref blend, 2);  // ULW_ALPHA
        ReleaseDC(IntPtr.Zero, screen);
    }

    /// Everything on the water that only changes with a page, a press or a letter.
    void PaintWords() {
        using (var g = Graphics.FromImage(words))
        using (var ink = new SolidBrush(Sunset.Ink)) using (var on = new SolidBrush(Sunset.On)) using (var veil = new SolidBrush(Sunset.Veil)) {
            g.Clear(Color.Transparent);
            Ui.Smooth(g);
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            float x = P(Edge + Pad), wide = P(W - 2 * Pad), top = P(Edge + Words);
            using (var rim = Ui.Round(new RectangleF(P(Edge) + 1, P(Edge) + 1, Ui.S(W) - 2, Ui.S(H) - 2), P(27)))
            using (var cream = new Pen(Color.FromArgb(190, 255, 238, 220), P(1.5f))) g.DrawPath(cream, rim);
            g.DrawString(heading, title, ink, x, top, line);
            g.DrawString(sub, subtitle, ink, x, top + P(31), line);

            top += P(66);
            if (page == Page.Key) {
                // The key box: a soft rounded field; what's typed shows as dots, and a hint is under it.
                using (var path = Ui.Round(new RectangleF(x, top, wide, P(42)), P(14))) g.FillPath(veil, path);
                PaintKey(g, x + P(14), top, wide - P(28), ink);
                string hint = told != null ? told : haveKey ? "A key is already saved on this PC. Leave this empty to keep it."
                                      : "It starts with AIza or AQ. It's saved only on this PC.";
                g.DrawString(hint, small, ink, new RectangleF(x + P(4), top + P(51), wide - P(8), P(40)), line);
            }

            // The short lines, each with its icon (or a step number in a small circle).
            for (int i = 0; i < lines.Length; i++) {
                string glyph = i < glyphs.Length ? glyphs[i] : "";
                var mark = new RectangleF(x, top, P(20), P(20));
                if (glyph.Length == 1 && char.IsDigit(glyph[0])) {
                    g.FillEllipse(ink, mark);
                    g.DrawString(glyph, small, on, mark, middle);
                } else if (icon != null && glyph != "") g.DrawString(glyph, icon, ink, mark, middle);
                var box = new RectangleF(x + P(30), top + P(1), wide - P(30), P(74));
                g.DrawString(lines[i], body, ink, box, line);
                top += Math.Max(P(30), g.MeasureString(lines[i], body, box.Size, line).Height + P(12));
            }

            if (percent >= 0) {
                float bar = P(Edge + H - Pad - 40 - 26);
                g.DrawString(progress, small, ink, x, bar - P(23), line);
                using (var path = Ui.Round(new RectangleF(x, bar, wide, P(8)), P(4))) g.FillPath(veil, path);
            }
            foreach (Control control in Controls) { var pill = control as SunsetPill; if (pill != null) pill.DrawOn(g, middle, keys); }
        }
    }

    /// The key box's inside: a dot for each letter, what's selected, and the caret.
    void PaintKey(Graphics g, float x, float top, float wide, Brush ink) {
        int many = keyBox.TextLength;
        float step = many == 0 ? 0 : Math.Min(P(9), wide / many), dot = Math.Min(P(5.5f), step * .7f), mid = top + P(21);
        if (many == 0) using (var pale = new SolidBrush(Color.FromArgb(190, Sunset.Ink))) g.DrawString("Paste your key here", body, pale, x + P(3), top + P(12), line);
        if (keyBox.SelectionLength > 0) using (var marked = new SolidBrush(Color.FromArgb(70, Sunset.Ink))) g.FillRectangle(marked, x + keyBox.SelectionStart * step, mid - P(10), keyBox.SelectionLength * step, P(20));
        for (int i = 0; i < many; i++) g.FillEllipse(ink, x + i * step + (step - dot) / 2, mid - dot / 2, dot, dot);
        if (caret && keyBox.SelectionLength == 0) g.FillRectangle(ink, x + keyBox.SelectionStart * step - P(.5f), mid - P(9), P(1.4f), P(18));
    }
}
