// The setup window, in ur~Pal's glassy look: a dark window lit from behind by soft periwinkle, pink and blue
// glows (the island's rim colours), frosted glass cards, Pal's eyes, and one step at a time (welcome, key,
// choices, installing, done). Everything is painted here; nothing behind the window is captured or blurred.
// Built with the C# 5 compiler that comes with Windows, so no newer language features.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

static class Ui {
    public static float K = 1f;                                   // display scale (1 = 100%)
    public static int S(float value) { return (int)Math.Round(value * K); }

#if FAST
    // Fast urPal's Sunset look: orange to pink, white text (fast-mode.tsx's default look).
    public static readonly Color Accent = Color.FromArgb(255, 122, 48);       // #ff7a30: Pal's eyes
    public static readonly Color AccentHover = Color.FromArgb(255, 146, 84);
    public static readonly Color AccentDown = Color.FromArgb(236, 100, 34);
    public static readonly Color Ink = Color.White;                           // text on the accent
    public static readonly Color Blue = Color.FromArgb(255, 150, 60);         // the glows: orange and pink
    public static readonly Color Pink = Color.FromArgb(255, 84, 120);
#else
    public static readonly Color Accent = Color.FromArgb(165, 173, 255);      // #a5adff: Pal's eyes
    public static readonly Color AccentHover = Color.FromArgb(196, 201, 255);
    public static readonly Color AccentDown = Color.FromArgb(140, 149, 245);
    public static readonly Color Ink = Color.FromArgb(17, 19, 42);            // text on the accent
    public static readonly Color Blue = Color.FromArgb(86, 176, 255);         // the wave and the rim
    public static readonly Color Pink = Color.FromArgb(255, 86, 128);
#endif
    public static readonly Color Muted = Color.FromArgb(166, 170, 186);
    public static readonly Color Dim = Color.FromArgb(112, 116, 134);
    public static readonly Color Field = Color.FromArgb(27, 28, 39);          // the key box: solid, so its text box matches
    public static readonly Color Problem = Color.FromArgb(255, 168, 182);

    // The island's fonts where Windows has them (Windows 11), plain Segoe UI otherwise.
    static string Pick(string want, string fallback) {
        using (var font = new Font(want, 10f)) return font.Name == want ? want : fallback;
    }
    static readonly string BodyFace = Pick("Segoe UI Variable Text", "Segoe UI");
    static readonly string SemiFace = Pick("Segoe UI Variable Text Semibold", "Segoe UI Semibold");
    static readonly string TitleFace = Pick("Segoe UI Variable Display", "Segoe UI");
    public static Font Body(float size) { return new Font(BodyFace, size); }
    public static Font Semi(float size) { return new Font(SemiFace, size); }
    public static Font Title(float size) { return new Font(TitleFace, size, FontStyle.Bold); }

    const TextFormatFlags Tight = TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine;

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

    /// A soft round light: brightest in the middle, fading to nothing at the edge.
    public static void Glow(Graphics g, float cx, float cy, float rx, float ry, Color color, int alpha) {
        if (rx <= 0 || ry <= 0 || alpha <= 0) return;
        using (var path = new GraphicsPath()) {
            path.AddEllipse(cx - rx, cy - ry, rx * 2, ry * 2);
            using (var brush = new PathGradientBrush(path)) {
                brush.CenterPoint = new PointF(cx, cy);
                brush.CenterColor = Color.FromArgb(Math.Min(255, alpha), color);
                brush.SurroundColors = new[] { Color.FromArgb(0, color) };
                brush.Blend = new Blend { Factors = new[] { 0f, 0.12f, 0.38f, 0.72f, 1f }, Positions = new[] { 0f, 0.3f, 0.55f, 0.8f, 1f } };
                g.FillPath(brush, path);
            }
        }
    }

    // ---------- the backdrop: drawn once, then every control paints its own slice of it ----------

    public static Bitmap Backdrop;

    public static Bitmap MakeBackdrop(int w, int h) {
        var bitmap = new Bitmap(w, h, PixelFormat.Format32bppPArgb);
        using (var g = Graphics.FromImage(bitmap)) {
            Smooth(g);
            using (var brush = new LinearGradientBrush(new Rectangle(0, 0, w, h), Color.FromArgb(6, 7, 12), Color.FromArgb(12, 13, 22), 90f))
                g.FillRectangle(brush, 0, 0, w, h);
            // Light from behind: Pal's periwinkle up top, the rim's pink and blue in the lower corners.
            Glow(g, w / 2f, S(150), S(230), S(190), Accent, 64);
            Glow(g, -S(30), h + S(10), S(250), S(230), Pink, 52);
            Glow(g, w + S(30), h + S(10), S(250), S(230), Blue, 52);
            Glow(g, w / 2f, h + S(60), S(260), S(120), Accent, 26);
            // A few faint stars in the upper half.
            var random = new Random(11);
            for (int i = 0; i < 46; i++) {
                float x = (float)random.NextDouble() * w, y = (float)random.NextDouble() * h * 0.62f;
                float size = (0.8f + (float)random.NextDouble() * 1.1f) * K;
                using (var star = new SolidBrush(Color.FromArgb(25 + random.Next(80), 255, 255, 255)))
                    g.FillEllipse(star, x, y, size, size);
            }
            // The bottom edge is lit like the open island's rim: white in the middle, pink and blue at the ends.
            using (var lift = new LinearGradientBrush(new Rectangle(0, h - S(90), w, S(90)), Color.FromArgb(0, 255, 255, 255), Color.FromArgb(18, 255, 255, 255), 90f))
                g.FillRectangle(lift, 0, h - S(90), w, S(90));
            using (var rim = new LinearGradientBrush(new Rectangle(0, 0, w, 2), Color.White, Color.White, 0f)) {
                rim.InterpolationColors = new ColorBlend {
                    Colors = new[] { Color.FromArgb(0, Pink), Color.FromArgb(150, Pink), Color.FromArgb(150, 255, 255, 255),
                                     Color.FromArgb(150, Blue), Color.FromArgb(0, Blue) },
                    Positions = new[] { 0f, 0.12f, 0.5f, 0.88f, 1f }
                };
                using (var pen = new Pen(rim, 1.3f * K)) g.DrawLine(pen, 0, h - 1.2f * K, w, h - 1.2f * K);
            }
        }
        return bitmap;
    }

    public static void PaintBackdrop(Graphics g, Control control) {
        Form form = control as Form ?? control.FindForm();
        if (form == null || Backdrop == null) { g.Clear(Color.Black); return; }
        Point at = control == form ? Point.Empty : form.PointToClient(control.PointToScreen(Point.Empty));
        g.Clear(Color.Black);
        var state = g.Save();
        g.CompositingMode = CompositingMode.SourceCopy;
        g.InterpolationMode = InterpolationMode.NearestNeighbor;
        g.PixelOffsetMode = PixelOffsetMode.Half;
        g.DrawImage(Backdrop, new Rectangle(0, 0, control.Width, control.Height),
                    new Rectangle(at.X, at.Y, control.Width, control.Height), GraphicsUnit.Pixel);
        g.Restore(state);
    }

    /// A frosted card: a faint white fill with a lit top edge that fades towards the bottom.
    public static void GlassCard(Graphics g, RectangleF r, float radius, int fill) {
        using (var path = Round(r, radius)) {
            using (var brush = new SolidBrush(Color.FromArgb(fill, 255, 255, 255))) g.FillPath(brush, path);
            using (var sheen = new LinearGradientBrush(new RectangleF(r.X, r.Y - 1, r.Width, r.Height + 2),
                                                       Color.FromArgb(70, 255, 255, 255), Color.FromArgb(12, 255, 255, 255), 90f))
            using (var pen = new Pen(sheen, Math.Max(1f, K)))
                g.DrawPath(pen, path);
        }
    }

    /// One of Pal's eyes: a rounded bar with a soft glow around it.
    public static void Eye(Graphics g, RectangleF r, Color color, bool glow) {
        if (glow) Glow(g, r.X + r.Width / 2, r.Y + r.Height / 2, r.Width * 1.9f, r.Height * 1.15f, color, 95);
        using (var path = Round(r, Math.Min(r.Width, r.Height) / 2))
        using (var brush = new SolidBrush(color))
            g.FillPath(brush, path);
    }

    // ---------- the name: "ur", the wave, "Pal" (as wordmark.tsx draws it in the app) ----------

    public static int TextWidth(string text, Font font) {
        return text.Length == 0 ? 0 : TextRenderer.MeasureText(text, font, Size.Empty, Tight).Width;
    }

    static float Em(Font font) { return font.SizeInPoints * K * 96f / 72f; }

    // The wordmark is laid out with exact (typographic) widths, so the wave sits snugly between "ur" and "Pal".
    static StringFormat Exact() {
        var format = (StringFormat)StringFormat.GenericTypographic.Clone();
        format.FormatFlags |= StringFormatFlags.MeasureTrailingSpaces | StringFormatFlags.NoWrap;
        return format;
    }

    static float Measure(string text, Font font) {
        if (text.Length == 0) return 0;
        using (var bitmap = new Bitmap(1, 1)) {
            bitmap.SetResolution(96f * K, 96f * K);                 // measure at the screen's scale
            using (var g = Graphics.FromImage(bitmap))
            using (var format = Exact())
                return g.MeasureString(text, font, PointF.Empty, format).Width;
        }
    }

    /// Width of before + ur~Pal + after.
    public static float BrandWidth(string before, string after, Font font) {
        return Measure(before + "ur", font) + 0.88f * Em(font) + Measure("Pal" + after, font);
    }

    public static void DrawBrand(Graphics g, string before, string after, Font font, float x, float y, Color color) {
        float em = Em(font);
        string left = before + "ur";
        float leftWidth = Measure(left, font);
        var state = g.Save();
        g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
        using (var format = Exact())
        using (var brush = new SolidBrush(color)) {
            g.DrawString(left, font, brush, x, y, format);
            g.DrawString("Pal" + after, font, brush, x + leftWidth + 0.88f * em, y, format);
        }
        g.Restore(state);
        var family = font.FontFamily;
        float baseline = y + family.GetCellAscent(font.Style) * em / family.GetEmHeight(font.Style);
        // The wave: 0.82em wide, 0.42em tall, sitting 0.17em above the baseline (the app's .urpal-tilde).
        Wave(g, new RectangleF(x + leftWidth + 0.03f * em, baseline - 0.59f * em, 0.82f * em, 0.42f * em));
    }

    public static void Wave(Graphics g, RectangleF box) {
        float sx = box.Width / 26f, sy = box.Height / 12f;
        Func<float, float, PointF> at = (px, py) => new PointF(box.X + px * sx, box.Y + py * sy);
        var state = g.Save();
        Smooth(g);
        using (var path = new GraphicsPath()) {
            // M2.5 8.2 C5.2 3.4 8.6 3 12.4 5.8 s7.6 3.1 11.1-1.9
            path.AddBezier(at(2.5f, 8.2f), at(5.2f, 3.4f), at(8.6f, 3f), at(12.4f, 5.8f));
            path.AddBezier(at(12.4f, 5.8f), at(16.2f, 8.6f), at(20f, 8.9f), at(23.5f, 3.9f));
            using (var brush = new LinearGradientBrush(new RectangleF(box.X, box.Y, Math.Max(1, box.Width), Math.Max(1, box.Height)), Blue, Pink, 0f))
            using (var pen = new Pen(brush, 3.1f * sx) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                g.DrawPath(pen, path);
        }
        g.Restore(state);
    }
}

/// A control that shows the window's backdrop behind whatever it draws, so glass and glows line up.
class Surface : Control {
    public Surface() {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
                 ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
        BackColor = Color.Black;
        ForeColor = Color.White;
    }
    protected override void OnPaintBackground(PaintEventArgs e) { Ui.PaintBackdrop(e.Graphics, this); }
}

/// Plain text that wraps to its width.
class Words : Surface {
    readonly TextFormatFlags flags;

    public Words(string text, Font font, Color color, int x, int y, int width, bool center) {
        SetStyle(ControlStyles.Selectable, false);
        flags = TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix | TextFormatFlags.NoPadding |
                (center ? TextFormatFlags.HorizontalCenter : TextFormatFlags.Left);
        Font = font;
        ForeColor = color;
        Location = new Point(x, y);
        Width = width;
        Text = text;
    }

    protected override void OnTextChanged(EventArgs e) {
        Size need = TextRenderer.MeasureText(Text, Font, new Size(Width, 0), flags);
        Height = Math.Max(Height, need.Height + Ui.S(3));
        Invalidate();
        base.OnTextChanged(e);
    }

    protected override void OnPaint(PaintEventArgs e) {
        TextRenderer.DrawText(e.Graphics, Text, Font, ClientRectangle, ForeColor, flags);
    }
}

/// A title with the ur~Pal wordmark in it: before + ur~Pal + after.
class Heading : Surface {
    readonly string before, after;
    readonly bool center;

    public Heading(string before, string after, Font font, int x, int y, int width, bool center) {
        SetStyle(ControlStyles.Selectable, false);
        this.before = before;
        this.after = after;
        this.center = center;
        Font = font;
        Location = new Point(x, y);
        Size = new Size(width, TextRenderer.MeasureText("Ag", font, Size.Empty, TextFormatFlags.NoPadding).Height + Ui.S(4));
    }

    protected override void OnPaint(PaintEventArgs e) {
        float width = Ui.BrandWidth(before, after, Font);
        Ui.DrawBrand(e.Graphics, before, after, Font, center ? (Width - width) / 2f : 0, Ui.S(1), ForeColor);
    }
}

enum Mood { Rest, Think, Happy, Sad }

/// Pal's face: the app icon's dark tile with two glowing eyes that blink and look around, think while
/// installing, smile when done and droop if something went wrong (the app's pal-eyes moods).
class Face : Surface {
    readonly Stopwatch clock = Stopwatch.StartNew();
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer { Interval = 30 };
    public Mood Mood;

    public Face(int size, Mood mood) {
        SetStyle(ControlStyles.Selectable, false);
        Size = new Size(size, size);
        Mood = mood;
        timer.Tick += delegate { Invalidate(); };
        timer.Start();
    }

    protected override void Dispose(bool disposing) {
        if (disposing) timer.Dispose();
        base.Dispose(disposing);
    }

    static float Ease(float t) { t = Math.Max(0, Math.Min(1, t)); return t * t * (3 - 2 * t); }

    // Rest: glance right, back, left, back, on a slow loop.
    static float Look(double t) {
        float p = (float)(t % 9.0);
        if (p < 3f) return 0;
        if (p < 3.4f) return Ease((p - 3f) / 0.4f);
        if (p < 5f) return 1;
        if (p < 5.4f) return 1 - Ease((p - 5f) / 0.4f);
        if (p < 6.5f) return 0;
        if (p < 6.9f) return -Ease((p - 6.5f) / 0.4f);
        if (p < 7.8f) return -1;
        if (p < 8.2f) return -1 + Ease((p - 7.8f) / 0.4f);
        return 0;
    }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        double t = clock.Elapsed.TotalSeconds;
        float tile = Width * 0.6f;
        // Pops in when the page appears.
        float pop = (float)Math.Min(1, t / 0.5), back = 1.7f;
        float grow = 1 + (back + 1) * (float)Math.Pow(pop - 1, 3) + back * (float)Math.Pow(pop - 1, 2);
        float scale = 0.82f + 0.18f * grow;
        g.TranslateTransform(Width / 2f, Height / 2f);
        g.ScaleTransform(scale, scale);

        float pulse = (float)(0.5 + 0.5 * Math.Sin(t * (Mood == Mood.Think ? 3.4 : 1.2)));
        Color halo = Mood == Mood.Sad ? Ui.Pink : Mood == Mood.Happy ? Color.FromArgb(110, 231, 168) : Ui.Accent;
        Ui.Glow(g, 0, 0, tile * 0.78f, tile * 0.78f, halo, (int)(42 + 38 * pulse));

        var box = new RectangleF(-tile / 2, -tile / 2, tile, tile);
        using (var path = Ui.Round(box, tile * 0.28f)) {
            using (var fill = new LinearGradientBrush(box, Color.FromArgb(36, 38, 74), Color.FromArgb(12, 13, 28), 90f))
                g.FillPath(fill, path);
            var top = new RectangleF(box.X, box.Y - 1, box.Width, box.Height * 0.55f + 2);
            using (var sheen = new LinearGradientBrush(top, Color.FromArgb(26, 255, 255, 255), Color.FromArgb(0, 255, 255, 255), 90f)) {
                g.SetClip(path);
                g.FillRectangle(sheen, top.X, top.Y + 1, top.Width, top.Height - 3);
                g.ResetClip();
            }
            using (var rim = new LinearGradientBrush(new RectangleF(box.X, box.Y - 1, box.Width, box.Height + 2), Color.White, Color.White, 90f)) {
                rim.InterpolationColors = new ColorBlend {
                    Colors = new[] { Color.FromArgb(90, 255, 255, 255), Color.FromArgb(14, 255, 255, 255), Color.FromArgb(60, 255, 255, 255) },
                    Positions = new[] { 0f, 0.55f, 1f }
                };
                using (var pen = new Pen(rim, 1.2f * Ui.K)) g.DrawPath(pen, path);
            }
        }

        float ew = tile * 0.15f, eh = tile * 0.24f, gap = tile * 0.12f;
        for (int i = 0; i < 2; i++) {
            float cx = (i == 0 ? -1 : 1) * (gap / 2 + ew / 2), cy = 0;
            if (Mood == Mood.Rest) {
                float p = (float)((t + 1.2) % 4.2 / 4.2);
                float open = p > 0.44f && p < 0.5f ? 0.17f + 0.83f * Math.Abs(p - 0.47f) / 0.03f : 1f;
                cx += Look(t) * tile * 0.05f;
                float h = eh * open;
                Ui.Eye(g, new RectangleF(cx - ew / 2, cy - h / 2, ew, h), Ui.Accent, true);
            } else if (Mood == Mood.Think) {
                double phase = (t - i * 0.15) / 1.6 * Math.PI * 2;
                cx += (float)(-Math.Cos(phase)) * tile * 0.045f;
                cy += (float)(-0.7 - 0.3 * (1 - Math.Cos(phase)) / 2) * tile * 0.035f;
                Ui.Eye(g, new RectangleF(cx - ew / 2, cy - eh / 2, ew, eh), Ui.Accent, true);
            } else if (Mood == Mood.Happy) {
                float bounce = (float)Math.Abs(Math.Sin(t * 2.6)) * tile * 0.02f;
                float w = ew * 1.35f, h = ew * 1.15f;
                var arc = new RectangleF(cx - w / 2, cy - h / 2 - bounce, w, h);
                using (var glow = new Pen(Color.FromArgb(46, Ui.Accent), ew * 0.9f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                    g.DrawArc(glow, arc, 200, 140);
                using (var pen = new Pen(Ui.Accent, ew * 0.42f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                    g.DrawArc(pen, arc, 200, 140);
            } else {
                var state = g.Save();
                g.TranslateTransform(cx, cy + eh * 0.15f);
                g.RotateTransform(i == 0 ? -14 : 14);
                Ui.Eye(g, new RectangleF(-ew * 0.6f, -ew * 0.22f, ew * 1.2f, ew * 0.44f), Ui.Accent, true);
                g.Restore(state);
            }
        }
    }
}

class PillButton : Surface, IButtonControl {
    readonly bool primary;
    bool hover, down;

    public PillButton(string text, bool primary, int width) {
        this.primary = primary;
        Text = text;
        Cursor = Cursors.Hand;
        Font = Ui.Semi(10.5f);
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
    protected override void OnGotFocus(EventArgs e) { Invalidate(); base.OnGotFocus(e); }
    protected override void OnLostFocus(EventArgs e) { Invalidate(); base.OnLostFocus(e); }
    protected override void OnKeyDown(KeyEventArgs e) {
        if (e.KeyCode == Keys.Space) PerformClick();
        base.OnKeyDown(e);
    }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        float inset = Ui.S(2);
        var r = new RectangleF(inset, inset, Width - inset * 2 - 0.5f, Height - inset * 2 - 0.5f);
        Color fore;
        if (primary && Enabled) {
            Color fill = down ? Ui.AccentDown : hover ? Ui.AccentHover : Ui.Accent;
            using (var path = Ui.Round(r, r.Height / 2)) {
                using (var brush = new LinearGradientBrush(r, ControlPaint.Light(fill, 0.25f), fill, 90f)) g.FillPath(brush, path);
                using (var pen = new Pen(Color.FromArgb(120, 255, 255, 255), Ui.K)) g.DrawPath(pen, path);
            }
            fore = Ui.Ink;
        } else {
            Ui.GlassCard(g, r, r.Height / 2, !Enabled ? 10 : down ? 46 : hover ? 34 : 20);
            fore = Enabled ? Color.White : Color.FromArgb(105, 108, 122);
        }
        if (Focused && ShowFocusCues) {
            var ring = new RectangleF(0.5f, 0.5f, Width - 1.5f, Height - 1.5f);
            using (var path = Ui.Round(ring, ring.Height / 2))
            using (var pen = new Pen(Color.FromArgb(170, Ui.Accent), 1.5f * Ui.K))
                g.DrawPath(pen, path);
        }
        TextRenderer.DrawText(g, Text, Font, Rectangle.Round(r), fore,
                              TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix);
    }
}

/// A frosted card with a title, a hint and an on/off switch.
class Toggle : Surface {
    bool on, hover;
    float knob;                                                   // 0 = off, 1 = on (animated)
    readonly string hint;
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer { Interval = 15 };

    public Toggle(string text, string hint, bool on, int width) {
        Text = text;
        this.hint = hint;
        this.on = on;
        knob = on ? 1 : 0;
        Cursor = Cursors.Hand;
        Size = new Size(width, Ui.S(66));
        timer.Tick += delegate {
            float goal = this.on ? 1 : 0;
            knob += (goal - knob) * 0.3f;
            if (Math.Abs(goal - knob) < 0.01f) { knob = goal; timer.Stop(); }
            Invalidate();
        };
    }

    public bool Checked { get { return on; } set { on = value; timer.Start(); } }

    protected override void Dispose(bool disposing) {
        if (disposing) timer.Dispose();
        base.Dispose(disposing);
    }

    protected override void OnClick(EventArgs e) { Checked = !Checked; base.OnClick(e); }
    protected override void OnMouseEnter(EventArgs e) { hover = true; Invalidate(); base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { hover = false; Invalidate(); base.OnMouseLeave(e); }
    protected override void OnKeyDown(KeyEventArgs e) {
        if (e.KeyCode == Keys.Space) { Checked = !Checked; e.Handled = true; }
        base.OnKeyDown(e);
    }
    protected override void OnGotFocus(EventArgs e) { Invalidate(); base.OnGotFocus(e); }
    protected override void OnLostFocus(EventArgs e) { Invalidate(); base.OnLostFocus(e); }

    static Color Mix(Color a, Color b, float k) {
        return Color.FromArgb((int)(a.A + (b.A - a.A) * k), (int)(a.R + (b.R - a.R) * k), (int)(a.G + (b.G - a.G) * k), (int)(a.B + (b.B - a.B) * k));
    }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        var card = new RectangleF(0.5f, 0.5f, Width - 1.5f, Height - 1.5f);
        Ui.GlassCard(g, card, Ui.S(20), hover ? 26 : 17);
        if (Focused && ShowFocusCues)
            using (var path = Ui.Round(card, Ui.S(20)))
            using (var pen = new Pen(Color.FromArgb(150, Ui.Accent), 1.5f * Ui.K))
                g.DrawPath(pen, path);

        int trackW = Ui.S(46), trackH = Ui.S(26);
        var track = new RectangleF(Width - trackW - Ui.S(18), (Height - trackH) / 2f, trackW, trackH);
        using (var path = Ui.Round(track, trackH / 2f))
        using (var brush = new SolidBrush(Mix(Color.FromArgb(46, 255, 255, 255), Ui.Accent, knob)))
            g.FillPath(brush, path);
        float size = trackH - Ui.S(6);
        float x = track.X + Ui.S(3) + (track.Width - size - Ui.S(6)) * knob;
        using (var brush = new SolidBrush(Mix(Color.White, Ui.Ink, knob)))
            g.FillEllipse(brush, x, track.Y + Ui.S(3), size, size);

        int textW = (int)track.X - Ui.S(30);
        using (var title = Ui.Semi(10.5f))
        using (var small = Ui.Body(9f)) {
            TextRenderer.DrawText(g, Text, title, new Rectangle(Ui.S(18), Ui.S(12), textW, Ui.S(22)), Color.White,
                                  TextFormatFlags.Left | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix);
            TextRenderer.DrawText(g, hint, small, new Rectangle(Ui.S(18), Ui.S(35), textW, Ui.S(20)), Ui.Muted,
                                  TextFormatFlags.Left | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix);
        }
    }
}

/// The key field: a glass-edged box with a hidden-by-default text box and a Show/Hide switch.
class KeyBox : Surface {
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr SendMessage(IntPtr hwnd, int message, IntPtr wParam, string lParam);

    public readonly TextBox Box = new TextBox();
    readonly Label show = new Label();

    public KeyBox(int width) {
        Size = new Size(width, Ui.S(54));
        Cursor = Cursors.IBeam;
        SetStyle(ControlStyles.Selectable, false);

        show.Text = "Show";
        show.ForeColor = Ui.Accent;
        show.BackColor = Ui.Field;
        show.Font = Ui.Semi(9f);
        show.AutoSize = true;
        show.Cursor = Cursors.Hand;
        show.Click += delegate {
            Box.UseSystemPasswordChar = !Box.UseSystemPasswordChar;
            show.Text = Box.UseSystemPasswordChar ? "Show" : "Hide";
            Arrange();
        };

        Box.BorderStyle = BorderStyle.None;
        Box.BackColor = Ui.Field;
        Box.ForeColor = Color.White;
        Box.Font = Ui.Body(11f);
        Box.UseSystemPasswordChar = true;
        Box.HandleCreated += delegate {                            // grey "Paste your key here" hint
            SendMessage(Box.Handle, 0x1501, (IntPtr)1, "Paste your key here");
        };
        Box.GotFocus += delegate { Invalidate(); };
        Box.LostFocus += delegate { Invalidate(); };
        Controls.Add(Box);
        Controls.Add(show);
        Click += delegate { Box.Focus(); };
        Arrange();
    }

    void Arrange() {
        show.Location = new Point(Width - show.PreferredWidth - Ui.S(18), (Height - show.PreferredHeight) / 2);
        Box.Location = new Point(Ui.S(20), (Height - Box.PreferredHeight) / 2);
        Box.Width = show.Left - Box.Left - Ui.S(12);
    }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        var r = new RectangleF(1, 1, Width - 2.5f, Height - 2.5f);
        using (var path = Ui.Round(r, Ui.S(18))) {
            using (var fill = new SolidBrush(Ui.Field)) g.FillPath(fill, path);
            if (Box.Focused) {
                using (var pen = new Pen(Ui.Accent, 1.6f * Ui.K)) g.DrawPath(pen, path);
            } else {
                using (var sheen = new LinearGradientBrush(new RectangleF(r.X, r.Y - 1, r.Width, r.Height + 2),
                                                           Color.FromArgb(64, 255, 255, 255), Color.FromArgb(18, 255, 255, 255), 90f))
                using (var pen = new Pen(sheen, Ui.K))
                    g.DrawPath(pen, path);
            }
        }
    }
}

/// A small frosted label with a coloured dot (the welcome page's "what it does" row).
class Chip : Surface {
    readonly Color dot;

    public Chip(string text, Color dot) {
        SetStyle(ControlStyles.Selectable, false);
        this.dot = dot;
        Text = text;
        Font = Ui.Semi(9f);
        Size = new Size(Ui.TextWidth(text, Font) + Ui.S(38), Ui.S(32));
    }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        var r = new RectangleF(0.5f, 0.5f, Width - 1.5f, Height - 1.5f);
        Ui.GlassCard(g, r, r.Height / 2, 16);
        float d = Ui.S(7);
        Ui.Glow(g, Ui.S(15) + d / 2, Height / 2f, d * 1.6f, d * 1.6f, dot, 90);
        using (var brush = new SolidBrush(dot)) g.FillEllipse(brush, Ui.S(15), (Height - d) / 2f, d, d);
        TextRenderer.DrawText(g, Text, Font, new Rectangle(Ui.S(28), 0, Width - Ui.S(28), Height), Color.FromArgb(225, 228, 240),
                              TextFormatFlags.Left | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix);
    }
}

/// The progress bar: a glass track filling with the wave's blue-to-pink, with a light sweeping along it.
class Bar : Surface {
    float shown, target;
    readonly Stopwatch clock = Stopwatch.StartNew();
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer { Interval = 16 };

    public Bar(int width) {
        SetStyle(ControlStyles.Selectable, false);
        Size = new Size(width, Ui.S(10));
        timer.Tick += delegate {
            shown += (target - shown) * 0.12f;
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
        var r = new RectangleF(0, 0, Width - 1, Height - 1);
        using (var path = Ui.Round(r, r.Height / 2))
        using (var brush = new SolidBrush(Color.FromArgb(26, 255, 255, 255)))
            g.FillPath(brush, path);
        if (shown <= 0) return;
        var fill = new RectangleF(0, 0, Math.Max(r.Height, r.Width * shown / 100f), r.Height);
        using (var path = Ui.Round(fill, r.Height / 2)) {
            using (var brush = new LinearGradientBrush(new RectangleF(0, 0, r.Width, r.Height), Ui.Blue, Ui.Pink, 0f)) {
                brush.InterpolationColors = new ColorBlend { Colors = new[] { Ui.Blue, Ui.Accent, Ui.Pink }, Positions = new[] { 0f, 0.55f, 1f } };
                g.FillPath(brush, path);
            }
            if (shown < 100) {
                float sweep = (float)(clock.Elapsed.TotalSeconds % 1.6 / 1.6) * (fill.Width + Ui.S(80)) - Ui.S(80);
                var band = new RectangleF(sweep, 0, Ui.S(80), r.Height);
                using (var light = new LinearGradientBrush(band, Color.FromArgb(0, 255, 255, 255), Color.FromArgb(0, 255, 255, 255), 0f)) {
                    light.InterpolationColors = new ColorBlend {
                        Colors = new[] { Color.FromArgb(0, 255, 255, 255), Color.FromArgb(120, 255, 255, 255), Color.FromArgb(0, 255, 255, 255) },
                        Positions = new[] { 0f, 0.5f, 1f }
                    };
                    g.SetClip(path);
                    g.FillRectangle(light, band);
                    g.ResetClip();
                }
            }
        }
    }
}

/// The ✕ in the corner: a faint glyph that gets a glass circle on hover.
class CloseButton : Surface {
    bool hover;

    public CloseButton() {
        SetStyle(ControlStyles.Selectable, false);
        Size = new Size(Ui.S(32), Ui.S(32));
        Cursor = Cursors.Hand;
    }

    protected override void OnMouseEnter(EventArgs e) { hover = true; Invalidate(); base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { hover = false; Invalidate(); base.OnMouseLeave(e); }

    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        if (hover) using (var brush = new SolidBrush(Color.FromArgb(30, 255, 255, 255))) g.FillEllipse(brush, 0, 0, Width - 1, Height - 1);
        float c = Width / 2f, arm = Ui.S(5);
        using (var pen = new Pen(hover ? Color.White : Ui.Muted, 1.5f * Ui.K) { StartCap = LineCap.Round, EndCap = LineCap.Round }) {
            g.DrawLine(pen, c - arm, c - arm, c + arm, c + arm);
            g.DrawLine(pen, c - arm, c + arm, c + arm, c - arm);
        }
    }
}

class SetupForm : Form {
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd, int message, IntPtr wParam, IntPtr lParam);

    const int HeaderHeight = 56;                                            // height of the header strip (logical px)
    readonly bool haveKey = File.Exists(Setup.KeyFile) && File.ReadAllText(Setup.KeyFile).Trim().Length > 0;
    readonly CloseButton close = new CloseButton();
    readonly Font headerFont;
    Control page;
    string key = "";
    bool startWithWindows = true, openWhenDone = true, busy;

    public SetupForm() {
        using (var g = CreateGraphics()) Ui.K = g.DpiX / 96f;
        Text = Setup.Name + " Setup";
        Icon = Setup.Logo();
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.Black;
        ForeColor = Color.White;
        Font = Ui.Body(10f);
        DoubleBuffered = true;
        ClientSize = new Size(Ui.S(460), Ui.S(604));
        Ui.Backdrop = Ui.MakeBackdrop(ClientSize.Width, ClientSize.Height);
        headerFont = Ui.Semi(10.5f);

        close.Location = new Point(ClientSize.Width - Ui.S(46), Ui.S(12));
        close.Click += delegate { if (!busy) Close(); };
        Controls.Add(close);
        Draggable(this);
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
        int border = 0x00463C3A;                                   // a faint cool edge (BGR)
        DwmSetWindowAttribute(Handle, 34, ref border, 4);
        int dark = 1;                                              // dark window chrome (shadow, Alt+Tab)
        DwmSetWindowAttribute(Handle, 20, ref dark, 4);
    }

    protected override void OnPaintBackground(PaintEventArgs e) { Ui.PaintBackdrop(e.Graphics, this); }

    // The header: Pal's eyes, the wordmark and "Setup".
    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics;
        Ui.Smooth(g);
        float ew = Ui.S(5), eh = Ui.S(8), y = Ui.S(28) - eh / 2;
        Ui.Eye(g, new RectangleF(Ui.S(24), y, ew, eh), Ui.Accent, true);
        Ui.Eye(g, new RectangleF(Ui.S(24) + ew + Ui.S(4), y, ew, eh), Ui.Accent, true);
        int textY = Ui.S(28) - TextRenderer.MeasureText("Ag", headerFont, Size.Empty, TextFormatFlags.NoPadding).Height / 2;
        float x = Ui.S(46);
        Ui.DrawBrand(g, "", "", headerFont, x, textY, Color.White);
        float after = x + Ui.BrandWidth("", "", headerFont) + Ui.S(8);
        TextRenderer.DrawText(g, "Setup", headerFont, new Point((int)after, textY), Ui.Dim, TextFormatFlags.NoPadding);
    }

    void Draggable(Control control) {
        control.MouseDown += (sender, e) => {
            if (e.Button != MouseButtons.Left) return;
            ReleaseCapture();
            SendMessage(Handle, 0xA1, (IntPtr)2, IntPtr.Zero);   // drag the window by its body
        };
    }

    // ---------- pages ----------

    Surface NewPage() {
        var panel = new Surface { Location = new Point(0, Ui.S(HeaderHeight)), Size = new Size(ClientSize.Width, ClientSize.Height - Ui.S(HeaderHeight)) };
        panel.SetStyleSelectable();
        Draggable(panel);
        return panel;
    }

    int Inner { get { return ClientSize.Width - Ui.S(64); } }

    void Present(Control next, Control focus) {
        var old = page;
        page = next;
        int x = Ui.S(40);
        next.Left = x;
        Controls.Add(next);
        if (old != null) { Controls.Remove(old); old.Dispose(); }
        var slide = new System.Windows.Forms.Timer { Interval = 15 };
        slide.Tick += delegate {
            x = (int)(x * 0.6);
            next.Left = x;
            next.Invalidate(true);             // repaint the backdrop slices at the new spot
            if (x == 0) { slide.Stop(); slide.Dispose(); }
        };
        slide.Start();
        if (focus != null) focus.Select();
    }

    T Add<T>(Control panel, T control) where T : Control {
        panel.Controls.Add(control);
        if (control is Words || control is Heading || control is Face || control is Chip) Draggable(control);
        return control;
    }

    void Footer(Control panel, PillButton back, PillButton next) {
        int y = panel.Height - Ui.S(80);
        if (back != null) { back.Location = new Point(Ui.S(30), y); panel.Controls.Add(back); }
        next.Location = new Point(panel.Width - Ui.S(30) - next.Width, y);
        panel.Controls.Add(next);
        AcceptButton = next;
    }

    Face CenteredFace(Control panel, int y, Mood mood) {
        int size = Ui.S(184);
        return Add(panel, new Face(size, mood) { Location = new Point((panel.Width - size) / 2, y) });
    }

    void ShowWelcome() {
        var panel = NewPage();
        int w = panel.Width;
        var face = CenteredFace(panel, 0, Mood.Rest);
        int below;
        if (Setup.Fast) {
            // Fast urPal: what it is, then three lines on privacy.
            var title = Add(panel, new Heading("Install Fast ", "", Ui.Title(23f), 0, face.Bottom + Ui.S(2), w, true));
            var sub = Add(panel, new Words("An AI that works your Windows apps while you watch. Free, with your own Gemini key.",
                                           Ui.Body(10.5f), Ui.Muted, Ui.S(46), title.Bottom + Ui.S(6), w - Ui.S(92), true));
            below = sub.Bottom + Ui.S(10);
            foreach (var line in new[] { "Your key stays on this PC.",
                                         "Only the window it works in is shared, and only during a task.",
                                         "Sending, buying and deleting always wait for your OK." }) {
                var words = Add(panel, new Words("•  " + line, Ui.Body(9.5f), Ui.Accent, Ui.S(46), below + Ui.S(4), w - Ui.S(92), true));
                below = words.Bottom;
            }
        } else {
            var title = Add(panel, new Heading("Meet ", "", Ui.Title(23f), 0, face.Bottom + Ui.S(2), w, true));
            var sub = Add(panel, new Words("Your assistant that lives at the top of your screen. Ask for anything: it finds, opens, tidies and gets it done.",
                                           Ui.Body(10.5f), Ui.Muted, Ui.S(46), title.Bottom + Ui.S(6), w - Ui.S(92), true));
            var chips = new[] { new Chip("Opens apps & sites", Ui.Blue), new Chip("Tidies your files", Ui.Accent), new Chip("Free Gemini key", Ui.Pink) };
            int gap = Ui.S(8), row = -gap;
            foreach (var chip in chips) row += chip.Width + gap;
            int cx = (w - row) / 2;
            foreach (var chip in chips) {
                chip.Location = new Point(cx, sub.Bottom + Ui.S(18));
                Add(panel, chip);
                cx += chip.Width + gap;
            }
            below = chips[0].Bottom;
        }
        Add(panel, new Words("Version " + Setup.Version + " · free for personal use", Ui.Body(8.5f), Ui.Dim,
                             0, below + Ui.S(16), w, true));
        var start = new PillButton("Get started", true, Ui.S(230));
        start.Location = new Point((w - start.Width) / 2, panel.Height - Ui.S(88));
        start.Click += delegate { ShowKey(); };
        panel.Controls.Add(start);
        AcceptButton = start;
        Present(panel, start);
    }

    Words Step(Control panel, string text) {
        return Add(panel, new Words(text, Ui.Semi(8.5f), Ui.Accent, Ui.S(32), Ui.S(16), Inner, false));
    }

    void ShowKey() {
        var panel = NewPage();
        int x = Ui.S(32), w = Inner;
        var step = Step(panel, "STEP 1 OF 2");
        var title = Add(panel, new Words("Add your Gemini key", Ui.Title(19f), Color.White, x - Ui.S(1), step.Bottom + Ui.S(4), w, false));
        var body = Add(panel, new Words(Setup.Name + " thinks with Google's Gemini. A free key from Google AI Studio is all it needs, and it stays on this PC.",
                                        Ui.Body(10.5f), Ui.Muted, x, title.Bottom + Ui.S(8), w, false));
        var get = new PillButton("Get a free key  ↗", false, Ui.S(184));
        get.Location = new Point(x - Ui.S(2), body.Bottom + Ui.S(16));
        get.Click += delegate { Process.Start("https://aistudio.google.com/apikey"); };
        panel.Controls.Add(get);
        // How?: the three steps to get a key, on their own page; back here with what was typed kept.
        var how = new PillButton("How?", false, Ui.S(96));
        how.Location = new Point(get.Right + Ui.S(10), get.Top);
        panel.Controls.Add(how);

        var box = new KeyBox(w) { Location = new Point(x, get.Bottom + Ui.S(22)) };
        box.Box.Text = key;
        panel.Controls.Add(box);
        Add(panel, new Words(haveKey ? "A key is already saved on this PC. Leave this empty to keep it."
                                     : "Paste the whole key. It starts with AIza or AQ.",
                             Ui.Body(9f), haveKey ? Ui.Accent : Ui.Dim, x + Ui.S(4), box.Bottom + Ui.S(10), w, false));

        var back = new PillButton("Back", false, Ui.S(112));
        back.Click += delegate { key = box.Box.Text.Trim(); ShowWelcome(); };
        var next = new PillButton("Continue", true, Ui.S(156));
        Action check = () => next.Enabled = haveKey || box.Box.Text.Trim().Length >= 20;
        box.Box.TextChanged += delegate { check(); };
        check();
        next.Click += delegate { if (next.Enabled) { key = box.Box.Text.Trim(); ShowChoices(); } };
        how.Click += delegate { key = box.Box.Text.Trim(); ShowHow(); };
        Footer(panel, back, next);
        Present(panel, box.Box);
    }

    void ShowHow() {
        var panel = NewPage();
        int x = Ui.S(32), w = Inner;
        var step = Step(panel, "GET A FREE KEY");
        var title = Add(panel, new Words("Three quick steps", Ui.Title(19f), Color.White, x - Ui.S(1), step.Bottom + Ui.S(4), w, false));
        int y = title.Bottom + Ui.S(14);
        foreach (var line in new[] { "1.  Press \"Get a free key\" and sign in with your Google account.",
                                     "2.  Press \"Create API key\", then copy the key it shows.",
                                     "3.  Come back here, paste it in the box and press Continue." }) {
            var words = Add(panel, new Words(line, Ui.Body(10.5f), Ui.Muted, x, y, w, false));
            y = words.Bottom + Ui.S(12);
        }
        Add(panel, new Words("It's free. The key is saved only on this PC.", Ui.Body(9f), Ui.Dim, x, y + Ui.S(4), w, false));
        var get = new PillButton("Get a free key  ↗", false, Ui.S(184));
        get.Click += delegate { Process.Start("https://aistudio.google.com/apikey"); };
        var ok = new PillButton("Got it", true, Ui.S(156));
        ok.Click += delegate { ShowKey(); };
        Footer(panel, get, ok);
        Present(panel, ok);
    }

    void ShowChoices() {
        var panel = NewPage();
        int x = Ui.S(32), w = Inner;
        var step = Step(panel, "STEP 2 OF 2");
        var title = Add(panel, new Words("A couple of choices", Ui.Title(19f), Color.White, x - Ui.S(1), step.Bottom + Ui.S(4), w, false));
        var startup = new Toggle("Start with Windows", "The island is there whenever your PC is on.", startWithWindows, w);
        startup.Location = new Point(x, title.Bottom + Ui.S(20));
        var open = new Toggle("Open " + Setup.Name + " when done", "It appears at the top of your screen.", openWhenDone, w);
        open.Location = new Point(x, startup.Bottom + Ui.S(12));
        panel.Controls.Add(startup);
        panel.Controls.Add(open);
        Add(panel, new Words("Installs just for you, no admin needed, in AppData\\Local\\Programs\\" + Setup.Name + ". Your key and history stay on this PC.",
                             Ui.Body(9f), Ui.Dim, x + Ui.S(4), open.Bottom + Ui.S(18), w - Ui.S(8), false));

        var back = new PillButton("Back", false, Ui.S(112));
        back.Click += delegate { startWithWindows = startup.Checked; openWhenDone = open.Checked; ShowKey(); };
        var install = new PillButton("Install", true, Ui.S(156));
        install.Click += delegate { startWithWindows = startup.Checked; openWhenDone = open.Checked; ShowInstalling(); };
        Footer(panel, back, install);
        Present(panel, install);
    }

    /// The installing page on its own (no work started), so it can also be previewed.
    Surface InstallingPage(out Words status, out Bar bar) {
        var panel = NewPage();
        int w = panel.Width;
        var face = CenteredFace(panel, Ui.S(12), Mood.Think);
        var title = Add(panel, new Heading(Setup.Fast ? "Installing Fast " : "Installing ", "", Ui.Title(19f), 0, face.Bottom + Ui.S(4), w, true));
        status = Add(panel, new Words("Getting ready…", Ui.Body(10f), Ui.Muted, 0, title.Bottom + Ui.S(6), w, true));
        bar = Add(panel, new Bar(Ui.S(300)) { Location = new Point((w - Ui.S(300)) / 2, status.Bottom + Ui.S(24)) });
        return panel;
    }

    void ShowInstalling() {
        busy = true;
        close.Visible = false;
        AcceptButton = null;
        Words status;
        Bar bar;
        var panel = InstallingPage(out status, out bar);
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
                Thread.Sleep((int)Math.Max(700, 2400 - clock.ElapsedMilliseconds));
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
        var face = CenteredFace(panel, Ui.S(12), Mood.Happy);
        var title = Add(panel, new Heading(Setup.Fast ? "Fast " : "", " is ready", Ui.Title(22f), 0, face.Bottom + Ui.S(4), w, true));
        var body = Add(panel, new Words(openWhenDone ? (Setup.Fast ? "Hover Pal's orb at the top of your screen and ask it anything." : "Look for the island at the top of your screen and ask it anything.")
                                                     : "Open it any time from the Start menu: search for " + Setup.Name + ".",
                                        Ui.Body(10.5f), Ui.Muted, Ui.S(46), title.Bottom + Ui.S(6), w - Ui.S(92), true));
        Add(panel, new Words("To quit, right-click Pal's eyes by the clock, then Quit.", Ui.Body(9f), Ui.Dim,
                             0, body.Bottom + Ui.S(12), w, true));
        var finish = new PillButton("Finish", true, Ui.S(230));
        finish.Location = new Point((w - finish.Width) / 2, panel.Height - Ui.S(88));
        finish.Click += delegate { Close(); };
        panel.Controls.Add(finish);
        AcceptButton = finish;
        Present(panel, finish);
    }

    void ShowError(string message) {
        busy = false;
        close.Visible = true;
        var panel = NewPage();
        int w = panel.Width;
        var face = CenteredFace(panel, Ui.S(4), Mood.Sad);
        var title = Add(panel, new Words("Setup couldn't finish", Ui.Title(19f), Color.White, 0, face.Bottom + Ui.S(2), w, true));
        var body = Add(panel, new Words(message, Ui.Body(10f), Ui.Problem, Ui.S(40), title.Bottom + Ui.S(8), w - Ui.S(80), true));
        Add(panel, new Words("Close " + Setup.Name + " if it's open, then try again.", Ui.Body(9.5f), Ui.Muted, 0, body.Bottom + Ui.S(10), w, true));
        var quit = new PillButton("Close", false, Ui.S(112));
        quit.Click += delegate { Close(); };
        var retry = new PillButton("Try again", true, Ui.S(156));
        retry.Click += delegate { ShowChoices(); };
        Footer(panel, quit, retry);
        Present(panel, retry);
    }
}

static class SurfaceExtensions {
    /// Pages hold the controls; they never take focus themselves.
    public static void SetStyleSelectable(this Surface surface) {
        surface.TabStop = false;
    }
}
