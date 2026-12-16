// Fast urPal's setup window (csc -define:FAST): one flat Sunset card, as approved. A header with Pal's eyes and
// "Install Fast urPal", three short privacy lines, a progress bar, and pill buttons (Cancel, Install). The Gemini
// key page (Get a free key, How?, Continue) and the How? guide use the same card. Everything is painted here.
// Built with the C# 5 compiler that comes with Windows, so no newer language features.
#if FAST
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

static class Sunset {
    public static readonly Color Bg = Color.FromArgb(0xFF, 0x8A, 0x4C);                  // the card
    public static readonly Color Ink = Color.FromArgb(0x3A, 0x14, 0x06);                 // text, the eyes' face, filled pills
    public static readonly Color Acc = Color.FromArgb(0xFF, 0xB3, 0x8A);                 // Pal's eyes, text on filled pills
    public static readonly Color Soft = Color.FromArgb(255, 179, 139);                   // white at 35% on the card: bar track, key box
    public static readonly Color Faded = Color.FromArgb(0x8A, 0x3A, 0x1E);               // the ink at 80% on the card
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

/// A pill: filled (ink with peach text) or outlined in ink.
class SunsetPill : Control {
    readonly bool filled;
    bool hover;

    public SunsetPill(string text, bool filled) {
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
                 ControlStyles.ResizeRedraw | ControlStyles.SupportsTransparentBackColor, true);
        BackColor = Sunset.Bg;
        this.filled = filled;
        Text = text;
        Font = Ui.Semi(10f);
        Cursor = Cursors.Hand;
        Size = new Size(TextRenderer.MeasureText(text, Font).Width + Ui.S(36), Ui.S(38));
    }

    protected override void OnMouseEnter(EventArgs e) { hover = true; Invalidate(); base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { hover = false; Invalidate(); base.OnMouseLeave(e); }
    protected override void OnEnabledChanged(EventArgs e) { Cursor = Enabled ? Cursors.Hand : Cursors.Default; Invalidate(); base.OnEnabledChanged(e); }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        g.Clear(Sunset.Bg);
        Ui.Smooth(g);
        var r = new RectangleF(0.5f, 0.5f, Width - 1.5f, Height - 1.5f);
        using (var path = Ui.Round(r, r.Height / 2)) {
            Color text;
            if (filled) {
                Color fill = !Enabled ? Color.FromArgb(0xB0, 0x5C, 0x34) : hover ? Color.FromArgb(0x5A, 0x24, 0x10) : Sunset.Ink;
                using (var brush = new SolidBrush(fill)) g.FillPath(brush, path);
                text = Sunset.Acc;
            } else {
                if (hover) using (var brush = new SolidBrush(Sunset.Soft)) g.FillPath(brush, path);
                using (var pen = new Pen(Sunset.Ink, Math.Max(1f, Ui.K))) g.DrawPath(pen, path);
                text = Sunset.Ink;
            }
            TextRenderer.DrawText(g, Text, Font, Rectangle.Round(r), text,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine);
        }
    }
}

class FastSetupForm : Form {
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd, int message, IntPtr wParam, IntPtr lParam);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr SendMessage(IntPtr hwnd, int message, IntPtr wParam, string lParam);

    const int W = 470, H = 330, Pad = 26;   // logical px
    readonly bool haveKey = File.Exists(Setup.KeyFile) && File.ReadAllText(Setup.KeyFile).Trim().Length > 0;
    readonly TextBox keyBox = new TextBox();
    readonly Font title, subtitle, body, small, icon;

    enum Page { Welcome, Key, How, Installing, Done, Problem }
    Page page = Page.Welcome;
    string heading, sub;
    string[] lines = new string[0], glyphs = new string[0];
    string progress;
    int percent = -1;
    bool busy;

    public FastSetupForm() {
        using (var g = CreateGraphics()) Ui.K = g.DpiX / 96f;
        Text = Setup.Name + " Setup";
        Icon = Setup.Logo();
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Sunset.Bg;
        ForeColor = Sunset.Ink;
        DoubleBuffered = true;
        ClientSize = new Size(Ui.S(W), Ui.S(H));
        title = Ui.Semi(13.5f);
        subtitle = Ui.Body(10f);
        body = Ui.Body(10f);
        small = Ui.Body(9f);
        icon = Sunset.IconFace != "" ? new Font(Sunset.IconFace, 11f) : null;

        keyBox.BorderStyle = BorderStyle.None;
        keyBox.BackColor = Sunset.Soft;
        keyBox.ForeColor = Sunset.Ink;
        keyBox.Font = Ui.Body(11f);
        keyBox.UseSystemPasswordChar = true;

        MouseDown += Drag;
        KeyPreview = true;
        KeyDown += (sender, e) => { if (e.KeyCode == Keys.Escape && !busy) Close(); };
        ShowWelcome();
    }

    protected override CreateParams CreateParams {
        get { var p = base.CreateParams; p.ClassStyle |= 0x20000; return p; }  // CS_DROPSHADOW
    }

    protected override void OnHandleCreated(EventArgs e) {
        base.OnHandleCreated(e);
        int round = 2;                                                   // Windows 11 rounded corners
        if (DwmSetWindowAttribute(Handle, 33, ref round, 4) != 0)
            Region = new Region(Ui.Round(new RectangleF(0, 0, Width, Height), Ui.S(18)));
    }

    void Drag(object sender, MouseEventArgs e) {
        if (e.Button != MouseButtons.Left) return;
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
        int y = ClientSize.Height - Ui.S(Pad) - Ui.S(38), x = Ui.S(Pad);
        foreach (var pill in left) { pill.Location = new Point(x, y); Controls.Add(pill); x += pill.Width + Ui.S(8); }
        x = ClientSize.Width - Ui.S(Pad);
        for (int i = right.Length - 1; i >= 0; i--) {
            x -= right[i].Width;
            right[i].Location = new Point(x, y);
            Controls.Add(right[i]);
            x -= Ui.S(8);
        }
        if (right.Length > 0) AcceptButton = null;
        Invalidate();
    }

    void ShowWelcome() {
        Reset(Page.Welcome, "Install Fast urPal", "Works on your screen while you watch, live");
        lines = new[] { "Shares only the window it works in, only during a task",
                        "Asks before anything that can't be undone",
                        "Uses your own free Gemini key, kept on this PC" };
        glyphs = new[] { "", "", "" };              // view, shield, key
        var cancel = new SunsetPill("Cancel", false);
        cancel.Click += delegate { Close(); };
        var install = new SunsetPill("Install", true);
        install.Click += delegate { ShowKey(); };
        Buttons(new SunsetPill[0], new[] { cancel, install });
        install.Select();
    }

    void ShowKey() {
        Reset(Page.Key, "Add your free Gemini key", "Fast urPal thinks with Google's Gemini");
        int y = Ui.S(Pad + 40 + 26);
        keyBox.Location = new Point(Ui.S(Pad + 14), y + Ui.S(11));
        keyBox.Width = ClientSize.Width - Ui.S(2 * Pad + 28);
        Controls.Add(keyBox);
        SendMessage(keyBox.Handle, 0x1501, new IntPtr(1), "Paste your key here");   // EM_SETCUEBANNER, shown even while focused
        var get = new SunsetPill("Get a free key  ↗", false);
        get.Click += delegate { Process.Start("https://aistudio.google.com/apikey"); };
        var how = new SunsetPill("How?", false);
        how.Click += delegate { ShowHow(); };
        var next = new SunsetPill("Continue", true);
        EventHandler check = delegate { next.Enabled = haveKey || keyBox.Text.Trim().Length >= 20; };
        keyBox.TextChanged -= KeyChanged;
        keyBox.TextChanged += KeyChanged;
        keyChanged = check;
        check(null, null);
        next.Click += delegate { if (next.Enabled) StartInstall(); };
        Buttons(new[] { get, how }, new[] { next });
        keyBox.Select();
    }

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
        lines = new[] { "Shares only the window it works in, only during a task",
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
                Setup.Install(key, false, (text, value) => BeginInvoke(new Action(() => {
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
            Process.Start(new ProcessStartInfo(Path.Combine(Setup.InstallDir, Setup.Exe)) { WorkingDirectory = Setup.InstallDir });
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

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
        int x = Ui.S(Pad), y = Ui.S(Pad), right = ClientSize.Width - Ui.S(Pad);

        // Pal's eyes: a dark circle with two peach bars, as on the app's orb.
        int d = Ui.S(44);
        using (var face = new SolidBrush(Sunset.Ink)) g.FillEllipse(face, x, y, d, d);
        float ew = Ui.S(7.5f), eh = Ui.S(12), gap = Ui.S(6.5f);
        float ex = x + (d - 2 * ew - gap) / 2f, ey = y + (d - eh) / 2f;
        using (var eye = new SolidBrush(Sunset.Acc))
        for (int i = 0; i < 2; i++)
            using (var path = Ui.Round(new RectangleF(ex + i * (ew + gap), ey, ew, eh), ew / 2)) g.FillPath(eye, path);

        int tx = x + d + Ui.S(14);
        TextRenderer.DrawText(g, heading, title, new Point(tx, y + Ui.S(1)), Sunset.Ink, TextFormatFlags.NoPrefix | TextFormatFlags.NoPadding);
        TextRenderer.DrawText(g, sub, subtitle, new Point(tx, y + Ui.S(25)), Sunset.Faded, TextFormatFlags.NoPrefix | TextFormatFlags.NoPadding);

        int top = y + d + Ui.S(20);
        if (page == Page.Key) {
            // The key box: a soft rounded field holding the text box, and a hint under it.
            var field = new RectangleF(x, top - Ui.S(2), right - x, Ui.S(40));
            using (var path = Ui.Round(field, Ui.S(12)))
            using (var brush = new SolidBrush(Sunset.Soft)) g.FillPath(brush, path);
            string hint = haveKey ? "A key is already saved on this PC. Leave this empty to keep it."
                                  : "It starts with AIza or AQ. It's saved only on this PC.";
            TextRenderer.DrawText(g, hint, small, new Rectangle(x + Ui.S(4), top + Ui.S(48), right - x, Ui.S(40)), Sunset.Faded,
                                  TextFormatFlags.NoPrefix | TextFormatFlags.WordBreak);
        }

        // The short lines, each with its icon (or a step number in a small circle).
        int line = top;
        for (int i = 0; i < lines.Length; i++) {
            string glyph = i < glyphs.Length ? glyphs[i] : "";
            bool number = glyph.Length == 1 && char.IsDigit(glyph[0]);
            if (number) {
                int c = Ui.S(20);
                using (var dot = new SolidBrush(Sunset.Ink)) g.FillEllipse(dot, x, line, c, c);
                TextRenderer.DrawText(g, glyph, small, new Rectangle(x, line, c, c), Sunset.Acc,
                                      TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding);
            } else if (icon != null && glyph != "") {
                TextRenderer.DrawText(g, glyph, icon, new Rectangle(x, line, Ui.S(20), Ui.S(20)), Sunset.Ink,
                                      TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding);
            }
            var box = new Rectangle(x + Ui.S(30), line + Ui.S(1), right - x - Ui.S(30), Ui.S(44));
            var size = TextRenderer.MeasureText(g, lines[i], body, box.Size, TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix);
            TextRenderer.DrawText(g, lines[i], body, box, Sunset.Ink, TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix);
            line += Math.Max(Ui.S(30), size.Height + Ui.S(10));
        }

        // The progress bar: a soft track with an ink fill.
        if (percent >= 0) {
            int by = ClientSize.Height - Ui.S(Pad) - Ui.S(38) - Ui.S(26);
            TextRenderer.DrawText(g, progress, small, new Point(x, by - Ui.S(22)), Sunset.Ink, TextFormatFlags.NoPrefix | TextFormatFlags.NoPadding);
            var track = new RectangleF(x, by, right - x, Ui.S(8));
            using (var path = Ui.Round(track, track.Height / 2))
            using (var brush = new SolidBrush(Sunset.Soft)) g.FillPath(brush, path);
            if (percent > 0) {
                var fill = new RectangleF(x, by, Math.Max(track.Height, track.Width * Math.Min(100, percent) / 100f), track.Height);
                using (var path = Ui.Round(fill, fill.Height / 2))
                using (var brush = new SolidBrush(Sunset.Ink)) g.FillPath(brush, path);
            }
        }
    }
}
#endif
