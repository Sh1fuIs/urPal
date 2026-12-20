using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.WinForms;

// The buddy: while urPal works, a purple cursor with a label ("Clicking Send") shows where it's about to click, type
// or scroll, on any app. With Fast urPal on, it's an orange cursor with Pal's eyes and spinning sparks, which only moves when
// urPal acts, never with your mouse, and what urPal has to say (each update, its answer) comes up in a small white bubble
// under the island and goes away by itself. The cursor only appears when urPal acts and hides when the task ends. Both are a
// window that lets every click through, never takes focus and is left out of screenshots, so they never get in the way.
static class Buddy {
    [DllImport("user32.dll")] static extern bool SetWindowDisplayAffinity(IntPtr window, uint affinity);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int w, int h, uint flags);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr window);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr window, IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr item);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr item);
    [StructLayout(LayoutKind.Sequential)] struct Pt { public int X, Y; }
    [StructLayout(LayoutKind.Sequential)] struct Sz { public int W, H; }
    [StructLayout(LayoutKind.Sequential, Pack = 1)] struct Blend { public byte Op, Flags, Alpha, Format; }
    [DllImport("user32.dll")]
    static extern bool UpdateLayeredWindow(IntPtr window, IntPtr screen, ref Pt at, ref Sz size, IntPtr source, ref Pt from, int key, ref Blend blend, int flags);

    static readonly Color Petal = Color.FromArgb(0x7F, 0x77, 0xDD), Deep = Color.FromArgb(0x53, 0x4A, 0xB7);
    // Fast urPal's look: an orange pill with Pal's eyes and two sparks chasing round its edge.
    static readonly Color Ink = Color.FromArgb(0x2A, 0x12, 0x00), Peel = Color.FromArgb(0xFF, 0x8C, 0x00),
        Zest = Color.FromArgb(0xFF, 0xA2, 0x28);
    const double SparkTurn = 1400;  // ms for the sparks to go once round

    // A see-through, click-through window drawn with per-pixel alpha: never activated, always on top, not in screenshots.
    class Layer : Form {
        public Layer() {
            FormBorderStyle = FormBorderStyle.None;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            Location = new Point(-32000, -32000);
            Size = new Size(1, 1);
        }
        protected override bool ShowWithoutActivation { get { return true; } }
        protected override CreateParams CreateParams {
            get {
                CreateParams p = base.CreateParams;
                p.ExStyle |= 0x80000 | 0x20 | 0x80 | 0x8000000 | 0x8;  // LAYERED, TRANSPARENT, TOOLWINDOW, NOACTIVATE, TOPMOST
                return p;
            }
        }
        protected override void OnHandleCreated(EventArgs e) {
            base.OnHandleCreated(e);
            SetWindowDisplayAffinity(Handle, 0x11);  // WDA_EXCLUDEFROMCAPTURE: Gemini's screenshots never show it
        }
        public void Draw(Bitmap image, int x, int y, byte alpha = 255) {
            IntPtr screen = GetDC(IntPtr.Zero), memory = CreateCompatibleDC(screen);
            IntPtr bits = image.GetHbitmap(Color.FromArgb(0)), old = SelectObject(memory, bits);
            try {
                Pt at = new Pt { X = x, Y = y }, from = new Pt();
                Sz size = new Sz { W = image.Width, H = image.Height };
                Blend blend = new Blend { Op = 0, Flags = 0, Alpha = alpha, Format = 1 };  // AC_SRC_ALPHA
                UpdateLayeredWindow(Handle, screen, ref at, ref size, memory, ref from, 0, ref blend, 2);  // ULW_ALPHA
            } finally {
                SelectObject(memory, old);
                DeleteObject(bits);
                DeleteDC(memory);
                ReleaseDC(IntPtr.Zero, screen);
            }
        }
        public void KeepOnTop() { SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010); }
    }

    static Layer ghost;
    static Timer clock;
    static float scale = 1;
    static bool working, shown;
    static PointF ghostAt, ghostTo, drawnAt;
    static float speedX, speedY;                // the cursor's speed, pixels a second, for its glide
    static DateTime lastTick = DateTime.Now;
    const float GlideTime = 0.06f;              // seconds: about 0.2 s to settle on a far spot, a smooth ease both ends

    // One step of a critically damped spring from `at` toward `to` (smooth start and stop, no overshoot).
    static float Glide(float at, float to, ref float speed, float dt) {
        float omega = 2f / GlideTime, x = omega * dt;
        float decay = 1f / (1f + x + 0.48f * x * x + 0.235f * x * x * x);
        float change = at - to, temp = (speed + omega * change) * dt;
        speed = (speed - omega * temp) * decay;
        return to + (change + temp) * decay;
    }
    static string label = "", drawnLabel = null;
    static Bitmap ghostImage;
    static DateTime heard = DateTime.Now, pointed = DateTime.MinValue;
    static int ticks;
    static bool fast;            // "buddy style fast": Fast urPal is on
    static RectangleF pillBox;   // where the label pill sits in ghostImage (the sparks run round its edge)
    static Bitmap frame;         // ghostImage plus this moment's sparks and eyes
    const double Linger = 8;  // seconds the cursor stays after urPal's last click, type or scroll

    public static void Start(Form owner, WebView2 page) {
        using (Graphics g = Graphics.FromHwnd(IntPtr.Zero)) scale = g.DpiX / 96f;
        ghost = new Layer();
        bubble = new Layer();
        clock = new Timer();
        clock.Interval = 15;
        clock.Tick += delegate { Tick(); };
        clock.Start();
        owner.FormClosed += delegate { clock.Stop(); ghost.Close(); bubble.Close(); };
    }

    // ---- Fast urPal's bubble: what urPal says, in a fixed place, for as long as it takes to read ----
    static Layer bubble;
    static Bitmap bubbleImage;
    static string said = "";
    static bool answer;                         // the bubble holds an answer, not an update: it outlives the task
    static DateTime sayUntil = DateTime.MinValue, bubbleTick = DateTime.Now;
    static float bubbleSeen;                    // 0 gone .. 1 fully there
    static int islandBottom;                    // how far down the island reaches now, in pixels
    const double FadeIn = 0.14, FadeOut = 0.28, StepStays = 2.6;  // seconds
    const int StepLines = 2, AnswerLines = 4;
    const string ReadAll = "Point at urPal to read it all";

    static void Say(string text, bool isAnswer) {
        text = string.Join(" ", text.Split(new[] { ' ', '\r', '\n', '\t' }, StringSplitOptions.RemoveEmptyEntries));
        if (text.Length == 0) return;
        // An answer isn't wiped by an update that comes in right after it (voice mode goes on listening).
        if (!isAnswer && answer && DateTime.Now < sayUntil) return;
        if (text != said || isAnswer != answer || bubbleImage == null) {
            if (bubbleImage != null) bubbleImage.Dispose();
            bubbleImage = Bubble(text, isAnswer ? AnswerLines : StepLines, isAnswer ? ReadAll : "", scale);
            said = text;
            answer = isAnswer;
            bubbleSeen = Math.Min(bubbleSeen, 0.99f);  // draws the new words
        }
        double stays = isAnswer ? Math.Min(14, Math.Max(5, 3.5 + text.Length * 0.045)) : StepStays;
        sayUntil = DateTime.Now.AddSeconds(stays);
    }

    static void Hush() { sayUntil = DateTime.MinValue; answer = false; }

    static void BubbleTick() {
        DateTime now = DateTime.Now;
        double dt = Math.Min(0.05, (now - bubbleTick).TotalSeconds);
        bubbleTick = now;
        bool on = now < sayUntil;
        if (!on && bubbleSeen <= 0) { if (bubble.Visible) bubble.Hide(); return; }
        float was = bubbleSeen;
        bubbleSeen = (float)Math.Max(0, Math.Min(1, bubbleSeen + (on ? dt / FadeIn : -dt / FadeOut)));
        bool appearing = !bubble.Visible;
        if (appearing) bubble.Show();
        int top = Math.Max((int)(64 * scale), islandBottom + (int)(6 * scale));
        if (appearing || bubbleSeen != was || top != bubbleTop) {
            Rectangle area = Screen.PrimaryScreen.WorkingArea;
            float ease = bubbleSeen * bubbleSeen * (3 - 2 * bubbleSeen);
            bubble.Draw(bubbleImage, area.Left + (area.Width - bubbleImage.Width) / 2,
                area.Top + top - (int)((1 - ease) * 6 * scale), (byte)(255 * ease));
            bubbleTop = top;
        }
        if (ticks % 30 == 0) bubble.KeepOnTop();
    }
    static int bubbleTop;

    // White, rounded, dark letters, with a soft shadow so it stands out on a white page. At most `lines` lines; more is
    // cut with "\u2026", and then `more` says where the rest is.
    internal static Bitmap Bubble(string text, int lines, string more, float k) {
        float padX = 16 * k, padY = 11 * k, room = 300 * k, edge = 10 * k, round = 18 * k;
        using (Font font = new Font("Segoe UI Semibold", 15 * k, FontStyle.Regular, GraphicsUnit.Pixel))
        using (Font small = new Font("Segoe UI", 12 * k, FontStyle.Regular, GraphicsUnit.Pixel))
        using (StringFormat format = new StringFormat(StringFormat.GenericTypographic)) {
            format.FormatFlags = StringFormatFlags.LineLimit;
            format.Trimming = StringTrimming.EllipsisWord;
            SizeF words, hint = SizeF.Empty;
            int fitted, filled;
            using (Bitmap probe = new Bitmap(1, 1)) using (Graphics g = Graphics.FromImage(probe)) {
                g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
                float line = font.GetHeight(g);
                SizeF most = new SizeF(room, line * lines + 2);
                words = g.MeasureString(text, font, most, format, out fitted, out filled);
                // As narrow as the same number of lines allows, so the last line isn't one lonely word.
                int count = filled, all = fitted;
                for (float narrower = room - 12 * k; filled > 1 && narrower > 120 * k; narrower -= 12 * k) {
                    int nowFitted, nowFilled;
                    SizeF tried = g.MeasureString(text, font, new SizeF(narrower, most.Height), format, out nowFitted, out nowFilled);
                    if (nowFilled != count || nowFitted < all) break;
                    words = tried;
                }
                if (fitted < text.Length && more.Length > 0) hint = g.MeasureString(more, small, PointF.Empty, StringFormat.GenericTypographic);
            }
            float wide = Math.Max(words.Width, hint.Width) + 2 * k, high = words.Height + (hint.Height > 0 ? hint.Height + 4 * k : 0);
            RectangleF body = new RectangleF(edge, edge * 0.6f, wide + padX * 2, high + padY * 2);
            Bitmap image = new Bitmap((int)Math.Ceiling(body.Right + edge), (int)Math.Ceiling(body.Bottom + edge * 1.4f), PixelFormat.Format32bppArgb);
            using (Graphics g = Graphics.FromImage(image)) {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
                g.Clear(Color.Transparent);
                for (int ring = 10; ring > 0; ring--) {
                    float out_ = edge * 0.95f * ring * ring / 100;
                    RectangleF shade = RectangleF.Inflate(body, out_, out_);
                    shade.Offset(0, 2 * k);
                    shade.Height = Math.Min(shade.Height, image.Height - shade.Top);
                    using (GraphicsPath path = Rounded(shade, round + out_)) using (SolidBrush paint = new SolidBrush(Color.FromArgb(6, 0, 0, 0)))
                        g.FillPath(paint, path);
                }
                using (GraphicsPath path = Rounded(body, Math.Min(round, body.Height / 2))) {
                    g.FillPath(Brushes.White, path);
                    using (Pen rim = new Pen(Color.FromArgb(26, 0, 0, 0), 1f)) g.DrawPath(rim, path);
                }
                using (SolidBrush ink = new SolidBrush(Color.FromArgb(0x0E, 0x0E, 0x10)))
                    g.DrawString(text, font, ink, new RectangleF(body.Left + padX, body.Top + padY, words.Width + 2 * k, words.Height + 2), format);
                if (hint.Height > 0)
                    using (SolidBrush grey = new SolidBrush(Color.FromArgb(0x6B, 0x6B, 0x72)))
                        g.DrawString(more, small, grey, body.Left + padX, body.Top + padY + words.Height + 4 * k, StringFormat.GenericTypographic);
            }
            return image;
        }
    }

    static GraphicsPath Rounded(RectangleF box, float r) {
        GraphicsPath path = new GraphicsPath();
        float d = r * 2;
        path.AddArc(box.Left, box.Top, d, d, 180, 90);
        path.AddArc(box.Right - d, box.Top, d, d, 270, 90);
        path.AddArc(box.Right - d, box.Bottom - d, d, d, 0, 90);
        path.AddArc(box.Left, box.Bottom - d, d, d, 90, 90);
        path.CloseFigure();
        return path;
    }

    // Messages from the page: "buddy work", "buddy idle", "buddy point X Y label" (X Y are screen pixels, or "- -"
    // when only the label changes), and for Fast urPal's bubble "buddy say step WORDS", "buddy say answer WORDS",
    // "buddy hush" (a question is up in its place) and "buddy under PIXELS" (how far down the island reaches).
    public static void Message(string text) {
        string[] part = text.Split(new[] { ' ' }, 5);
        if (part.Length < 2 || ghost == null) return;
        heard = DateTime.Now;
        if (part[1] == "work") { working = true; Hush(); }
        else if (part[1] == "say" && part.Length >= 4) { if (fast) Say(part[3] + (part.Length > 4 ? " " + part[4] : ""), part[2] == "answer"); }
        else if (part[1] == "hush") Hush();
        else if (part[1] == "under" && part.Length >= 3) int.TryParse(part[2], out islandBottom);
        else if (part[1] == "style" && part.Length >= 3) { fast = part[2] == "fast"; drawnLabel = null; }
        else if (part[1] == "idle") { working = false; shown = false; if (!answer) Hush(); }
        else if (part[1] == "point" && part.Length == 5) {
            working = true;
            label = part[4].Length > 60 ? part[4].Substring(0, 60) + "\u2026" : part[4];
            if (fast) Say(part[4], false);
            int x, y;
            if (int.TryParse(part[2], out x) && int.TryParse(part[3], out y)) {
                if (!shown) { ghostAt = new PointF(x, y); speedX = speedY = 0; }  // appears right where urPal acts
                ghostTo = new PointF(x, y);
                shown = true;
                pointed = DateTime.Now;
            }
        }
    }

    static void Tick() {
        ticks++;
        BubbleTick();
        // A page that went away mid-task never says "idle"; and between actions the cursor doesn't hang around.
        if (working && (DateTime.Now - heard).TotalSeconds > 120) { working = false; shown = false; }
        // Fast urPal keeps its cursor on screen for the whole task, where it last acted, so it never blinks out between
        // steps (typing, keys, a slow page); classic urPal's hides a while after its last click.
        if (shown && !fast && (DateTime.Now - pointed).TotalSeconds > Linger) shown = false;
        if (!working || !shown) {
            if (ghost.Visible) ghost.Hide();
            drawnLabel = null;
            return;
        }
        // A spring that eases out and in and keeps its speed when the spot changes mid-move, so a run of stops
        // (the buttons a run of keys presses) reads as one smooth path. It moves as urPal acts and never holds it up.
        DateTime now = DateTime.Now;
        float dt = (float)Math.Min(0.05, Math.Max(0.001, (now - lastTick).TotalSeconds));
        lastTick = now;
        ghostAt.X = Glide(ghostAt.X, ghostTo.X, ref speedX, dt);
        ghostAt.Y = Glide(ghostAt.Y, ghostTo.Y, ref speedY, dt);
        if (Math.Abs(ghostTo.X - ghostAt.X) < 0.5f && Math.Abs(ghostTo.Y - ghostAt.Y) < 0.5f && Math.Abs(speedX) + Math.Abs(speedY) < 20f) {
            ghostAt = ghostTo;
            speedX = speedY = 0;
        }
        string wanted = fast ? "" : label;  // Fast urPal's cursor has no words: they're in the bubble
        bool relabel = wanted != drawnLabel || ghostImage == null;
        if (relabel) {
            if (ghostImage != null) ghostImage.Dispose();
            ghostImage = fast ? Orange() : Ghost(label);
            drawnLabel = wanted;
            if (frame != null) { frame.Dispose(); frame = null; }
        }
        bool appearing = !ghost.Visible;
        if (appearing) ghost.Show();  // Show moves the window to the form's own spot: draw (and place) it after
        bool spin = fast && ticks % 2 == 0;  // the sparks move at about 30 frames a second
        if (relabel || appearing || spin || ghostAt != drawnAt) {
            int tip = (int)(3 * scale);
            ghost.Draw(fast ? Sparks() : ghostImage, (int)Math.Round(ghostAt.X) - tip, (int)Math.Round(ghostAt.Y) - tip);
            drawnAt = ghostAt;
        }
        if (ticks % 30 == 0) ghost.KeepOnTop();
    }

    // Fast urPal: an orange cursor and a small orange pill with Pal's eyes (drawn each frame, they blink).
    static Bitmap Orange() {
        float k = scale * 1.35f, left = 16 * k, top = 15 * k, pillW = 32 * scale, pillH = 30 * scale;
        int width = (int)Math.Ceiling(left + pillW + 5 * scale), height = (int)Math.Ceiling(top + pillH + 5 * scale);
        pillBox = new RectangleF(left, top, pillW, pillH);
        Bitmap image = new Bitmap(width, height, PixelFormat.Format32bppArgb);
        using (Graphics g = Graphics.FromImage(image)) {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Color.Transparent);
            using (GraphicsPath pill = Stadium(pillBox)) {
                using (LinearGradientBrush paint = new LinearGradientBrush(new PointF(0, top), new PointF(0, top + pillH), Zest, Peel))
                    g.FillPath(paint, pill);
                using (Pen track = new Pen(Color.FromArgb(110, 255, 214, 160), 2.2f * scale)) g.DrawPath(track, pill);
            }
            // The arrow is drawn each frame (Sparks), so it can wobble.
        }
        return image;
    }

    // Fast urPal's cursor: a soft, rounded arrow with a dark edge, its tip at (0, 0).
    static GraphicsPath BlobArrow(float f) {
        GraphicsPath p = new GraphicsPath();
        p.AddBezier(1 * f, 0, 0, 0, -1 * f, 1 * f, -0.5f * f, 2 * f);
        p.AddLine(-0.5f * f, 2 * f, 6 * f, 24 * f);
        p.AddBezier(6 * f, 24 * f, 6.5f * f, 25.5f * f, 8.5f * f, 25.5f * f, 9 * f, 24 * f);
        p.AddLine(9 * f, 24 * f, 11.5f * f, 16 * f);
        p.AddLine(11.5f * f, 16 * f, 19.5f * f, 13.5f * f);
        p.AddBezier(19.5f * f, 13.5f * f, 21 * f, 13 * f, 21 * f, 11 * f, 19.5f * f, 10.5f * f);
        p.CloseFigure();
        return p;
    }

    static GraphicsPath Stadium(RectangleF box) {
        GraphicsPath path = new GraphicsPath();
        float d = box.Height;
        path.AddArc(box.Left, box.Top, d, d, 90, 180);
        path.AddArc(box.Right - d, box.Top, d, d, 270, 180);
        path.CloseFigure();
        return path;
    }

    // A point on the pill's edge, `along` pixels clockwise from the start of its top straight.
    static PointF Edge(float along) {
        float r = pillBox.Height / 2, flat = Math.Max(0, pillBox.Width - pillBox.Height), arc = (float)Math.PI * r;
        float round = 2 * flat + 2 * arc;
        along = ((along % round) + round) % round;
        float cy = pillBox.Top + r, leftX = pillBox.Left + r, rightX = pillBox.Right - r;
        if (along < flat) return new PointF(leftX + along, pillBox.Top);
        along -= flat;
        if (along < arc) { double a = -Math.PI / 2 + along / r; return new PointF(rightX + r * (float)Math.Cos(a), cy + r * (float)Math.Sin(a)); }
        along -= arc;
        if (along < flat) return new PointF(rightX - along, pillBox.Bottom);
        along -= flat;
        double b = Math.PI / 2 + along / r;
        return new PointF(leftX + r * (float)Math.Cos(b), cy + r * (float)Math.Sin(b));
    }

    // This moment of the orange pill: two sparks with fading tails on opposite sides of the edge, and Pal's eyes.
    const double ArrowSway = 1600;  // ms for one sway of the arrow

    static Bitmap Sparks() {
        if (frame == null) frame = new Bitmap(ghostImage.Width, ghostImage.Height, PixelFormat.Format32bppArgb);
        double now = DateTime.Now.TimeOfDay.TotalMilliseconds;
        float r = pillBox.Height / 2, round = 2 * Math.Max(0, pillBox.Width - pillBox.Height) + 2 * (float)Math.PI * r;
        float head = (float)(now % SparkTurn / SparkTurn) * round, tail = round * 0.22f;
        using (Graphics g = Graphics.FromImage(frame)) {
            g.CompositingMode = CompositingMode.SourceCopy;
            g.DrawImageUnscaled(ghostImage, 0, 0);
            g.CompositingMode = CompositingMode.SourceOver;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            const int Steps = 18;
            for (int spark = 0; spark < 2; spark++) {
                float at = head + spark * round / 2;
                for (int i = 0; i < Steps; i++) {
                    int alpha = (int)(255 * Math.Pow(1 - i / (double)Steps, 1.6));
                    using (Pen pen = new Pen(Color.FromArgb(alpha, 255, 255, 255), 2.4f * scale)) {
                        pen.StartCap = pen.EndCap = LineCap.Round;
                        g.DrawLine(pen, Edge(at - tail * i / Steps), Edge(at - tail * (i + 1) / Steps));
                    }
                }
            }
            bool blink = now % 4000 > 3860;
            float eyeW = 3.4f * scale, eyeH = (blink ? 1.4f : 8f) * scale, eyeY = pillBox.Top + r - eyeH / 2;
            using (SolidBrush ink = new SolidBrush(Ink))
                for (int eye = 0; eye < 2; eye++) {
                    float x = pillBox.Left + 11 * scale + eye * 6.4f * scale;
                    using (GraphicsPath bar = new GraphicsPath()) {
                        bar.AddArc(x, eyeY, eyeW, eyeW, 180, 180);
                        bar.AddArc(x, eyeY + eyeH - eyeW, eyeW, eyeW, 0, 180);
                        bar.CloseFigure();
                        g.FillPath(ink, bar);
                    }
                }
            // The arrow, swaying a few degrees round its tip (which stays on the spot urPal acts on).
            float sway = (float)(Math.Sin(now / ArrowSway * 2 * Math.PI) * -5);
            GraphicsState before = g.Save();
            g.TranslateTransform(3 * scale, 3 * scale);
            g.RotateTransform(sway);
            using (GraphicsPath arrow = BlobArrow(1.05f * scale)) {
                using (SolidBrush fill = new SolidBrush(Peel)) g.FillPath(fill, arrow);
                using (Pen edge = new Pen(Ink, 2f * scale)) { edge.LineJoin = LineJoin.Round; g.DrawPath(edge, arrow); }
            }
            g.Restore(before);
        }
        return frame;
    }

    // The purple cursor and its label pill. The arrow's tip is 3 px in from the top-left corner.
    static Bitmap Ghost(string text) {
        float k = scale * 1.35f;
        using (Font font = new Font("Segoe UI Semibold", 12.5f * scale, FontStyle.Regular, GraphicsUnit.Pixel)) {
            SizeF words;
            using (Bitmap probe = new Bitmap(1, 1)) using (Graphics g = Graphics.FromImage(probe))
                words = g.MeasureString(text, font, PointF.Empty, StringFormat.GenericTypographic);
            float padX = 10 * scale, padY = 5 * scale, left = 16 * k, top = 15 * k;
            float pillW = words.Width + padX * 2, pillH = words.Height + padY * 2;
            int width = (int)Math.Ceiling(left + pillW + 4 * scale), height = (int)Math.Ceiling(top + pillH + 4 * scale);
            Bitmap image = new Bitmap(width, height, PixelFormat.Format32bppArgb);
            using (Graphics g = Graphics.FromImage(image)) {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
                g.Clear(Color.Transparent);
                using (GraphicsPath pill = new GraphicsPath()) {
                    float d = pillH;
                    pill.AddArc(left, top, d, d, 90, 180);
                    pill.AddArc(left + pillW - d, top, d, d, 270, 180);
                    pill.CloseFigure();
                    using (LinearGradientBrush paint = new LinearGradientBrush(new PointF(left, 0), new PointF(left + pillW, 0), Deep, Petal))
                        g.FillPath(paint, pill);
                    using (Pen rim = new Pen(Color.FromArgb(90, 255, 255, 255), 1f)) g.DrawPath(rim, pill);
                }
                using (SolidBrush ink = new SolidBrush(Color.White))
                    g.DrawString(text, font, ink, left + padX, top + padY, StringFormat.GenericTypographic);
                float o = 3 * scale - k;  // puts the tip at (3, 3) * scale
                PointF[] arrow = {
                    new PointF(o + 1 * k, o + 1 * k), new PointF(o + 1 * k, o + 16 * k), new PointF(o + 5 * k, o + 12 * k),
                    new PointF(o + 8 * k, o + 19 * k), new PointF(o + 11 * k, o + 18 * k), new PointF(o + 8 * k, o + 11 * k),
                    new PointF(o + 14 * k, o + 11 * k) };
                using (SolidBrush fill = new SolidBrush(Petal)) g.FillPolygon(fill, arrow);
                using (Pen edge = new Pen(Color.White, 1.4f * scale)) { edge.LineJoin = LineJoin.Round; g.DrawPolygon(edge, arrow); }
            }
            return image;
        }
    }
}
