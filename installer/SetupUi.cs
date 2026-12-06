// The setup window, styled like the Jarvis island: a borderless black window with rounded corners,
// a glowing orb and one step at a time (welcome, key, choices, installing, done).
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

static class Ui {
    public static float K = 1f;                                   // display scale (1 = 100%)
    public static int S(float value) { return (int)Math.Round(value * K); }

    public static readonly Color Back = Color.Black;
    public static readonly Color Field = Color.FromArgb(22, 22, 26);
    public static readonly Color Ring = Color.FromArgb(44, 44, 50);
    public static readonly Color Muted = Color.FromArgb(150, 150, 160);
    public static readonly Color Accent = Color.FromArgb(125, 211, 252);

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
        g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
    }

    public static Label Text(string text, float size, bool bold, Color color, int x, int y, int width,
                             ContentAlignment align) {
        var label = new Label {
            Text = text, ForeColor = color, BackColor = Back, AutoSize = false,
            Font = new Font(bold ? "Segoe UI Semibold" : "Segoe UI", size), TextAlign = align,
            Location = new Point(x, y)
        };
        // Height that fits the wrapped text at this width.
        Size need = TextRenderer.MeasureText(text, label.Font, new Size(width, 0), TextFormatFlags.WordBreak);
        label.Size = new Size(width, need.Height + S(4));
        return label;
    }
}

class PillButton : Control, IButtonControl {
    readonly bool primary;
    bool hover, down;

    public PillButton(string text, bool primary, int width) {
        this.primary = primary;
        Text = text;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
                 ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
        Cursor = Cursors.Hand;
        Font = new Font("Segoe UI Semibold", 10.5f);
        BackColor = Ui.Back;
        Size = new Size(width, Ui.S(44));
    }

    public DialogResult DialogResult { get; set; }
    public void NotifyDefault(bool value) { }
    public void PerformClick() { if (Enabled && Visible) OnClick(EventArgs.Empty); }

    protected override void OnMouseEnter(EventArgs e) { hover = true; Invalidate(); base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { hover = down = false; Invalidate(); base.OnMouseLeave(e); }
    protected override void OnMouseDown(MouseEventArgs e) { down = true; Invalidate(); base.OnMouseDown(e); }
    protected override void OnMouseUp(MouseEventArgs e) { down = false; Invalidate(); base.OnMouseUp(e); }
    protected override void OnEnabledChanged(EventArgs e) { Invalidate(); base.OnEnabledChanged(e); }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        g.Clear(BackColor);
        Color fill, fore;
        if (primary) {
            fill = !Enabled ? Color.FromArgb(52, 52, 58) : down ? Color.FromArgb(205, 205, 212)
                 : hover ? Color.FromArgb(232, 232, 238) : Color.White;
            fore = Enabled ? Color.Black : Color.FromArgb(120, 120, 128);
        } else {
            fill = down ? Color.FromArgb(54, 54, 60) : hover ? Color.FromArgb(42, 42, 48) : Color.FromArgb(28, 28, 32);
            fore = Color.White;
        }
        var r = new RectangleF(0.5f, 0.5f, Width - 1.5f, Height - 1.5f);
        using (var path = Ui.Round(r, r.Height / 2))
        using (var brush = new SolidBrush(fill))
            g.FillPath(brush, path);
        TextRenderer.DrawText(g, Text, Font, ClientRectangle, fore,
                              TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
    }
}

class Toggle : Control {
    bool on;
    readonly string hint;

    public Toggle(string text, string hint, bool on, int width) {
        Text = text;
        this.hint = hint;
        this.on = on;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
                 ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
        Cursor = Cursors.Hand;
        BackColor = Ui.Back;
        Size = new Size(width, Ui.S(62));
    }

    public bool Checked { get { return on; } set { on = value; Invalidate(); } }

    protected override void OnClick(EventArgs e) { Checked = !Checked; base.OnClick(e); }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        g.Clear(BackColor);
        using (var card = Ui.Round(new RectangleF(0.5f, 0.5f, Width - 1.5f, Height - 1.5f), Ui.S(16)))
        using (var fill = new SolidBrush(Ui.Field))
            g.FillPath(fill, card);

        int trackW = Ui.S(44), trackH = Ui.S(24);
        var track = new RectangleF(Width - trackW - Ui.S(16), (Height - trackH) / 2f, trackW, trackH);
        using (var path = Ui.Round(track, trackH / 2f))
        using (var brush = new SolidBrush(Enabled && on ? Ui.Accent : Color.FromArgb(58, 58, 66)))
            g.FillPath(brush, path);
        float knob = trackH - Ui.S(6);
        float knobX = on ? track.Right - knob - Ui.S(3) : track.X + Ui.S(3);
        using (var brush = new SolidBrush(on ? Color.Black : Color.White))
            g.FillEllipse(brush, knobX, track.Y + Ui.S(3), knob, knob);

        int textW = (int)track.X - Ui.S(28);
        using (var title = new Font("Segoe UI Semibold", 10.5f))
        using (var small = new Font("Segoe UI", 9f)) {
            TextRenderer.DrawText(g, Text, title, new Rectangle(Ui.S(16), Ui.S(10), textW, Ui.S(22)), Color.White,
                                  TextFormatFlags.Left | TextFormatFlags.EndEllipsis);
            TextRenderer.DrawText(g, hint, small, new Rectangle(Ui.S(16), Ui.S(32), textW, Ui.S(20)), Ui.Muted,
                                  TextFormatFlags.Left | TextFormatFlags.EndEllipsis);
        }
    }
}

class KeyBox : Control {
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr SendMessage(IntPtr hwnd, int message, IntPtr wParam, string lParam);

    public readonly TextBox Box = new TextBox();
    readonly Label show = new Label();

    public KeyBox(int width) {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
                 ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
        BackColor = Ui.Back;
        Size = new Size(width, Ui.S(52));
        Cursor = Cursors.IBeam;

        show.Text = "Show";
        show.ForeColor = Ui.Accent;
        show.BackColor = Ui.Field;
        show.Font = new Font("Segoe UI Semibold", 9f);
        show.AutoSize = true;
        show.Cursor = Cursors.Hand;
        show.Click += delegate {
            Box.UseSystemPasswordChar = !Box.UseSystemPasswordChar;
            show.Text = Box.UseSystemPasswordChar ? "Show" : "Hide";
            Layout2();
        };

        Box.BorderStyle = BorderStyle.None;
        Box.BackColor = Ui.Field;
        Box.ForeColor = Color.White;
        Box.Font = new Font("Segoe UI", 11f);
        Box.UseSystemPasswordChar = true;
        Box.HandleCreated += delegate {                            // grey "Paste your key here" hint
            SendMessage(Box.Handle, 0x1501, (IntPtr)1, "Paste your key here");
        };
        Box.GotFocus += delegate { Invalidate(); };
        Box.LostFocus += delegate { Invalidate(); };
        Controls.Add(Box);
        Controls.Add(show);
        Click += delegate { Box.Focus(); };
        Layout2();
    }

    void Layout2() {
        show.Location = new Point(Width - show.PreferredWidth - Ui.S(16), (Height - show.PreferredHeight) / 2);
        Box.Location = new Point(Ui.S(18), (Height - Box.PreferredHeight) / 2);
        Box.Width = show.Left - Box.Left - Ui.S(12);
    }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        g.Clear(BackColor);
        var r = new RectangleF(1, 1, Width - 2.5f, Height - 2.5f);
        using (var path = Ui.Round(r, Ui.S(16))) {
            using (var fill = new SolidBrush(Ui.Field)) g.FillPath(fill, path);
            using (var pen = new Pen(Box.Focused ? Ui.Accent : Ui.Ring, Box.Focused ? 2f : 1f)) g.DrawPath(pen, path);
        }
    }
}

/// The glowing orb with the EJ logo; it breathes slowly, or pulses while installing.
class Orb : Control {
    readonly Bitmap logo;
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer { Interval = 33 };
    double phase;
    public bool Busy;

    public Orb(int size) {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
                 ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
        BackColor = Ui.Back;
        Size = new Size(size, size);
        using (var icon = new Icon(Setup.Logo(), 256, 256)) logo = icon.ToBitmap();
        timer.Tick += delegate { phase += Busy ? 0.16 : 0.05; Invalidate(); };
        timer.Start();
    }

    protected override void Dispose(bool disposing) {
        if (disposing) { timer.Dispose(); logo.Dispose(); }
        base.Dispose(disposing);
    }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        g.InterpolationMode = InterpolationMode.HighQualityBicubic;
        g.Clear(BackColor);
        double wave = (Math.Sin(phase) + 1) / 2;                  // 0..1
        float glow = Width * (0.80f + 0.12f * (float)wave);
        var glowRect = new RectangleF((Width - glow) / 2, (Height - glow) / 2, glow, glow);
        using (var path = new GraphicsPath()) {
            path.AddEllipse(glowRect);
            using (var brush = new PathGradientBrush(path)) {
                brush.CenterColor = Color.FromArgb((int)(90 + 70 * wave), Ui.Accent);
                brush.SurroundColors = new[] { Color.FromArgb(0, Ui.Accent) };
                g.FillEllipse(brush, glowRect);
            }
        }
        float size = Width * 0.46f;
        g.DrawImage(logo, (Width - size) / 2, (Height - size) / 2, size, size);
    }
}

class Bar : Control {
    float shown, target;
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer { Interval = 16 };

    public Bar(int width) {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
                 ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
        BackColor = Ui.Back;
        Size = new Size(width, Ui.S(8));
        timer.Tick += delegate {
            shown += (target - shown) * 0.15f;
            if (Math.Abs(target - shown) < 0.2f) shown = target;
            Invalidate();
        };
        timer.Start();
    }

    public int Value { set { target = Math.Max(0, Math.Min(100, value)); } }

    protected override void Dispose(bool disposing) {
        if (disposing) timer.Dispose();
        base.Dispose(disposing);
    }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        g.Clear(BackColor);
        var r = new RectangleF(0, 0, Width - 1, Height - 1);
        using (var path = Ui.Round(r, r.Height / 2))
        using (var brush = new SolidBrush(Color.FromArgb(34, 34, 40)))
            g.FillPath(brush, path);
        float w = Math.Max(r.Height, r.Width * shown / 100f);
        if (shown <= 0) return;
        var fill = new RectangleF(0, 0, w, r.Height);
        using (var path = Ui.Round(fill, r.Height / 2))
        using (var brush = new LinearGradientBrush(new RectangleF(0, 0, r.Width, r.Height),
                                                   Color.FromArgb(56, 189, 248), Color.FromArgb(186, 230, 253), 0f))
            g.FillPath(brush, path);
    }
}

class SetupForm : Form {
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd, int message, IntPtr wParam, IntPtr lParam);

    readonly bool haveKey = File.Exists(Setup.KeyFile) && File.ReadAllText(Setup.KeyFile).Trim().Length > 0;
    readonly Label close = new Label();
    Control page;
    string key = "";
    bool startWithWindows = true, openWhenDone = true, busy;

    public SetupForm() {
        using (var g = CreateGraphics()) Ui.K = g.DpiX / 96f;
        Text = "Install " + Setup.Name;
        Icon = Setup.Logo();
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Ui.Back;
        ForeColor = Color.White;
        Font = new Font("Segoe UI", 10f);
        DoubleBuffered = true;
        ClientSize = new Size(Ui.S(440), Ui.S(580));

        var dot = new Orb(Ui.S(26)) { Location = new Point(Ui.S(14), Ui.S(13)) };
        var name = new Label { Text = Setup.Name, ForeColor = Ui.Muted, BackColor = Ui.Back, AutoSize = true,
                               Font = new Font("Segoe UI Semibold", 9f), Location = new Point(Ui.S(42), Ui.S(17)) };
        close.Text = "✕";
        close.ForeColor = Ui.Muted;
        close.BackColor = Ui.Back;
        close.Font = new Font("Segoe UI", 11f);
        close.AutoSize = true;
        close.Cursor = Cursors.Hand;
        close.Location = new Point(ClientSize.Width - Ui.S(38), Ui.S(13));
        close.MouseEnter += delegate { close.ForeColor = Color.White; };
        close.MouseLeave += delegate { close.ForeColor = Ui.Muted; };
        close.Click += delegate { if (!busy) Close(); };
        Controls.AddRange(new Control[] { dot, name, close });
        Draggable(this);
        Draggable(name);
        Draggable(dot);
        KeyPreview = true;
        KeyDown += (sender, e) => { if (e.KeyCode == Keys.Escape && !busy) Close(); };
        ShowWelcome();
    }

    protected override CreateParams CreateParams {
        get {
            var parameters = base.CreateParams;
            parameters.ClassStyle |= 0x20000;                      // CS_DROPSHADOW
            return parameters;
        }
    }

    protected override void OnLoad(EventArgs e) {
        base.OnLoad(e);
        CenterToScreen();
    }

    protected override void OnHandleCreated(EventArgs e) {
        base.OnHandleCreated(e);
        int round = 2;                                             // Windows 11 rounded corners
        if (DwmSetWindowAttribute(Handle, 33, ref round, 4) != 0)
            Region = new Region(Ui.Round(new RectangleF(0, 0, Width, Height), Ui.S(22)));
        int border = 0x00322D2D;                                   // a faint edge (BGR)
        DwmSetWindowAttribute(Handle, 34, ref border, 4);
    }

    void Draggable(Control control) {
        control.MouseDown += (sender, e) => {
            if (e.Button != MouseButtons.Left) return;
            ReleaseCapture();
            SendMessage(Handle, 0xA1, (IntPtr)2, IntPtr.Zero);   // drag the window by its body
        };
    }

    // ---------- pages ----------

    Panel NewPage() {
        var panel = new Panel { BackColor = Ui.Back, Location = new Point(0, Ui.S(52)),
                                Size = new Size(ClientSize.Width, ClientSize.Height - Ui.S(52)) };
        Draggable(panel);
        return panel;
    }

    int Inner { get { return ClientSize.Width - Ui.S(64); } }

    void Present(Panel next, Control focus) {
        var old = page;
        page = next;
        int x = Ui.S(36);
        next.Left = x;
        Controls.Add(next);
        if (old != null) { Controls.Remove(old); old.Dispose(); }
        var slide = new System.Windows.Forms.Timer { Interval = 15 };
        slide.Tick += delegate {
            x = (int)(x * 0.62);
            next.Left = x;
            if (x == 0) { slide.Stop(); slide.Dispose(); }
        };
        slide.Start();
        if (focus != null) focus.Select();
    }

    Label Add(Panel panel, Label label) {
        panel.Controls.Add(label);
        Draggable(label);
        return label;
    }

    void Footer(Panel panel, PillButton back, PillButton next) {
        int y = panel.Height - Ui.S(76);
        if (back != null) { back.Location = new Point(Ui.S(32), y); panel.Controls.Add(back); }
        next.Location = new Point(panel.Width - Ui.S(32) - next.Width, y);
        panel.Controls.Add(next);
        AcceptButton = next;
    }

    void ShowWelcome() {
        var panel = NewPage();
        int w = panel.Width;
        var orb = new Orb(Ui.S(168)) { Location = new Point((w - Ui.S(168)) / 2, Ui.S(18)) };
        panel.Controls.Add(orb);
        Draggable(orb);
        var title = Add(panel, Ui.Text("E.A.S.Y-J.A.R.V.I.S", 20f, true, Color.White, 0, Ui.S(200), w, ContentAlignment.TopCenter));
        var sub = Add(panel, Ui.Text("Your personal assistant that floats on top of your screen. Ask for anything: it researches, plans and gets it done.",
                                     10.5f, false, Ui.Muted, Ui.S(44), title.Bottom + Ui.S(6), w - Ui.S(88), ContentAlignment.TopCenter));
        Add(panel, Ui.Text("Version " + Setup.Version + " · free for personal use", 9f, false, Color.FromArgb(105, 105, 115),
                           0, sub.Bottom + Ui.S(10), w, ContentAlignment.TopCenter));
        var start = new PillButton("Get started", true, Ui.S(220));
        start.Location = new Point((w - start.Width) / 2, panel.Height - Ui.S(84));
        start.Click += delegate { ShowKey(); };
        panel.Controls.Add(start);
        AcceptButton = start;
        Present(panel, start);
    }

    void ShowKey() {
        var panel = NewPage();
        int x = Ui.S(32), w = Inner;
        var step = Add(panel, Ui.Text("STEP 1 OF 2", 8.5f, true, Ui.Accent, x, Ui.S(14), w, ContentAlignment.TopLeft));
        var title = Add(panel, Ui.Text("Add your Gemini key", 18f, true, Color.White, x - Ui.S(2), step.Bottom + Ui.S(2), w, ContentAlignment.TopLeft));
        var body = Add(panel, Ui.Text("Jarvis thinks with Google's Gemini. A free key from Google AI Studio is all it needs, and it stays on this PC.",
                                      10.5f, false, Ui.Muted, x, title.Bottom + Ui.S(8), w, ContentAlignment.TopLeft));
        var get = new PillButton("Get a free key  ↗", false, Ui.S(176));
        get.Location = new Point(x, body.Bottom + Ui.S(14));
        get.Click += delegate { Process.Start("https://aistudio.google.com/apikey"); };
        panel.Controls.Add(get);

        var box = new KeyBox(w) { Location = new Point(x, get.Bottom + Ui.S(22)) };
        box.Box.Text = key;
        panel.Controls.Add(box);
        Add(panel, Ui.Text(haveKey ? "A key is already saved on this PC. Leave this empty to keep it."
                                   : "Paste the whole key. It usually starts with AIza.",
                           9f, false, haveKey ? Ui.Accent : Color.FromArgb(105, 105, 115), x + Ui.S(4), box.Bottom + Ui.S(8), w, ContentAlignment.TopLeft));

        var back = new PillButton("Back", false, Ui.S(110));
        back.Click += delegate { key = box.Box.Text.Trim(); ShowWelcome(); };
        var next = new PillButton("Continue", true, Ui.S(150));
        Action check = () => next.Enabled = haveKey || box.Box.Text.Trim().Length >= 20;
        box.Box.TextChanged += delegate { check(); };
        check();
        next.Click += delegate { key = box.Box.Text.Trim(); ShowChoices(); };
        Footer(panel, back, next);
        Present(panel, box.Box);
    }

    void ShowChoices() {
        var panel = NewPage();
        int x = Ui.S(32), w = Inner;
        var step = Add(panel, Ui.Text("STEP 2 OF 2", 8.5f, true, Ui.Accent, x, Ui.S(14), w, ContentAlignment.TopLeft));
        var title = Add(panel, Ui.Text("A couple of choices", 18f, true, Color.White, x - Ui.S(2), step.Bottom + Ui.S(2), w, ContentAlignment.TopLeft));
        var startup = new Toggle("Start with Windows", "The island is there whenever your PC is on.", startWithWindows, w);
        startup.Location = new Point(x, title.Bottom + Ui.S(18));
        var open = new Toggle("Open Jarvis when done", "It appears at the top of your screen.", openWhenDone, w);
        open.Location = new Point(x, startup.Bottom + Ui.S(10));
        panel.Controls.Add(startup);
        panel.Controls.Add(open);
        Add(panel, Ui.Text("Installs just for you, no admin needed, in " + Setup.InstallDir,
                           8.5f, false, Color.FromArgb(105, 105, 115), x + Ui.S(4), open.Bottom + Ui.S(16), w, ContentAlignment.TopLeft));

        var back = new PillButton("Back", false, Ui.S(110));
        back.Click += delegate { startWithWindows = startup.Checked; openWhenDone = open.Checked; ShowKey(); };
        var install = new PillButton("Install", true, Ui.S(150));
        install.Click += delegate { startWithWindows = startup.Checked; openWhenDone = open.Checked; ShowInstalling(); };
        Footer(panel, back, install);
        Present(panel, install);
    }

    void ShowInstalling() {
        busy = true;
        close.Visible = false;
        AcceptButton = null;
        var panel = NewPage();
        int w = panel.Width;
        var orb = new Orb(Ui.S(168)) { Location = new Point((w - Ui.S(168)) / 2, Ui.S(34)), Busy = true };
        panel.Controls.Add(orb);
        var title = Add(panel, Ui.Text("Installing Jarvis", 18f, true, Color.White, 0, orb.Bottom + Ui.S(14), w, ContentAlignment.TopCenter));
        var status = Add(panel, Ui.Text("Getting ready…", 10f, false, Ui.Muted, 0, title.Bottom + Ui.S(6), w, ContentAlignment.TopCenter));
        var bar = new Bar(Ui.S(300)) { Location = new Point((w - Ui.S(300)) / 2, status.Bottom + Ui.S(22)) };
        panel.Controls.Add(bar);
        Present(panel, null);

        string newKey = key;
        bool atStartup = startWithWindows;
        var worker = new Thread(() => {
            var clock = Stopwatch.StartNew();
            try {
                Setup.Install(newKey, atStartup, (text, percent) => BeginInvoke(new Action(() => {
                    status.Text = text;
                    bar.Value = percent;
                })));
                BeginInvoke(new Action(() => { status.Text = "All done"; bar.Value = 100; }));
                // Fast PCs finish in a blink: hold the screen long enough to see the bar fill.
                Thread.Sleep((int)Math.Max(600, 2200 - clock.ElapsedMilliseconds));
                BeginInvoke(new Action(ShowDone));
            } catch (Exception e) {
                BeginInvoke(new Action(() => ShowError(e.Message)));
            }
        });
        worker.IsBackground = true;
        worker.Start();
    }

    void ShowDone() {
        busy = false;
        close.Visible = true;
        if (openWhenDone) {
            try {
                Process.Start(new ProcessStartInfo(Path.Combine(Setup.InstallDir, Setup.Exe)) { WorkingDirectory = Setup.InstallDir });
            } catch (Exception) { /* they can open it from the Start menu */ }
        }
        var panel = NewPage();
        int w = panel.Width;
        var orb = new Orb(Ui.S(168)) { Location = new Point((w - Ui.S(168)) / 2, Ui.S(34)) };
        panel.Controls.Add(orb);
        var title = Add(panel, Ui.Text("Jarvis is ready", 20f, true, Color.White, 0, orb.Bottom + Ui.S(14), w, ContentAlignment.TopCenter));
        var body = Add(panel, Ui.Text(openWhenDone ? "Look for the island at the top of your screen and ask it anything."
                                                   : "Open it any time from the Start menu.",
                                      10.5f, false, Ui.Muted, Ui.S(44), title.Bottom + Ui.S(6), w - Ui.S(88), ContentAlignment.TopCenter));
        Add(panel, Ui.Text("To quit, right-click the EJ icon by the clock.", 9f, false, Color.FromArgb(105, 105, 115),
                           0, body.Bottom + Ui.S(10), w, ContentAlignment.TopCenter));
        var finish = new PillButton("Finish", true, Ui.S(220));
        finish.Location = new Point((w - finish.Width) / 2, panel.Height - Ui.S(84));
        finish.Click += delegate { Close(); };
        panel.Controls.Add(finish);
        AcceptButton = finish;
        Present(panel, finish);
    }

    void ShowError(string message) {
        busy = false;
        close.Visible = true;
        var panel = NewPage();
        int x = Ui.S(32), w = Inner;
        var title = Add(panel, Ui.Text("Setup couldn't finish", 18f, true, Color.White, x - Ui.S(2), Ui.S(40), w, ContentAlignment.TopLeft));
        var body = Add(panel, Ui.Text(message, 10.5f, false, Color.FromArgb(253, 164, 175), x, title.Bottom + Ui.S(10), w, ContentAlignment.TopLeft));
        Add(panel, Ui.Text("Close any open Jarvis windows and try again.", 10f, false, Ui.Muted, x, body.Bottom + Ui.S(10), w, ContentAlignment.TopLeft));
        var quit = new PillButton("Close", false, Ui.S(110));
        quit.Click += delegate { Close(); };
        var retry = new PillButton("Try again", true, Ui.S(150));
        retry.Click += delegate { ShowChoices(); };
        Footer(panel, quit, retry);
        Present(panel, retry);
    }
}
