using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.WinForms;

// The buddy: while urPal works, a purple cursor with a label ("Clicking Send") shows where it's about to click, type
// or scroll, on any app. With Fast urPal on, it's the cursor that turns into what's being done (Shifter.cs), or the older orange one
// with Pal's eyes and spinning sparks, whichever the user picked, and what it's doing stands beside it on a small dark tag (Tag.cs). It only moves when urPal acts, never with your mouse, and what urPal has to say (each update, its answer) is typed into a small
// bubble in the island's colours, with Pal's face, a little below the middle of the screen, in the cursor's colour, and goes away by itself. The cursor only appears when urPal acts and hides when the task ends. Both are a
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
    // Fast urPal's cursor has the first colour of the island's look ("buddy style fast LOOK"): the arrow and the pill's lower
    // shade, the pill's upper shade, its rim, and the bubble's left and right shade, deep enough for white words (cursors.py, filled).
    static readonly Dictionary<string, Color[]> Themes = new Dictionary<string, Color[]> {
        { "sunset", new[] { Color.FromArgb(0xFF, 0x7A, 0x30), Color.FromArgb(0xFF, 0x8F, 0x51), Color.FromArgb(0xFF, 0xCA, 0xAC), Color.FromArgb(0xF0, 0x67, 0x22), Color.FromArgb(0xFF, 0x47, 0x6B) } },
        { "citrus", new[] { Color.FromArgb(0xFF, 0x8C, 0x00), Color.FromArgb(0xFF, 0x9E, 0x29), Color.FromArgb(0xFF, 0xD1, 0x99), Color.FromArgb(0xE1, 0x72, 0x00), Color.FromArgb(0xD4, 0x6B, 0x00) } },
        { "tangerine", new[] { Color.FromArgb(0xFF, 0x8C, 0x00), Color.FromArgb(0xFF, 0x9E, 0x29), Color.FromArgb(0xFF, 0xD1, 0x99), Color.FromArgb(0xE1, 0x72, 0x00), Color.FromArgb(0xFF, 0x51, 0x55) } },
        { "peach", new[] { Color.FromArgb(0xFF, 0x96, 0x28), Color.FromArgb(0xFF, 0xA7, 0x4A), Color.FromArgb(0xFF, 0xD5, 0xA9), Color.FromArgb(0xDC, 0x78, 0x18), Color.FromArgb(0xF0, 0x5D, 0x78) } },
    };
    static readonly Color Ink = Color.FromArgb(0x2A, 0x12, 0x00);
    static Color Peel = Themes["sunset"][0], Zest = Themes["sunset"][1], Rim = Themes["sunset"][2], Words = Themes["sunset"][3], WordsEnd = Themes["sunset"][4];
    static void Theme(string look) {
        Color[] mine;
        if (!Themes.TryGetValue(look, out mine)) return;
        Peel = mine[0]; Zest = mine[1]; Rim = mine[2]; Words = mine[3]; WordsEnd = mine[4];
    }
    const double SparkTurn = 1400;  // ms for the sparks to go once round

    // A see-through, click-through window drawn with per-pixel alpha: never activated, always on top, not in screenshots.
    internal class Layer : Form {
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
        // tall: only as much of it, from its top.
        public void Draw(Bitmap image, int x, int y, byte alpha = 255, int tall = 0) {
            IntPtr screen = GetDC(IntPtr.Zero), memory = CreateCompatibleDC(screen);
            IntPtr bits = image.GetHbitmap(Color.FromArgb(0)), old = SelectObject(memory, bits);
            try {
                Pt at = new Pt { X = x, Y = y }, from = new Pt();
                Sz size = new Sz { W = image.Width, H = tall > 0 ? Math.Min(tall, image.Height) : image.Height };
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

    [DllImport("gdi32.dll")] static extern int SetStretchBltMode(IntPtr dc, int mode);
    [DllImport("gdi32.dll")] static extern bool StretchBlt(IntPtr to, int x, int y, int w, int h, IntPtr from, int fx, int fy, int fw, int fh, uint how);

    static Layer ghost;
    static Timer clock;
    static float scale = 1;
    static bool working, shown;
    static PointF ghostAt, ghostTo, drawnAt;
    static float speedX, speedY;                // the cursor's speed, pixels a second, for its glide
    static DateTime lastTick = DateTime.Now;
    const float GlideTime = 0.06f;              // seconds: about 0.2 s to settle on a far spot, a smooth ease both ends

    // One step of a critically damped spring from `at` toward `to` (smooth start and stop, no overshoot).
    internal static float Glide(float at, float to, ref float speed, float dt, float time = GlideTime) {
        float omega = 2f / time, x = omega * dt;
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
    static bool shifts = true;   // its cursor turns into what's being done (Shifter.cs); false: the older one with Pal's eyes
    static string act;           // "buddy act": what it does at the next spot
    static DateTime tickUntil = DateTime.MinValue;  // the task is done: until then the cursor shows a tick
    static float seen, drawnSeen;  // 0 gone .. 1 fully there
    static RectangleF pillBox;   // where the label pill sits in ghostImage (the sparks run round its edge)
    static Bitmap frame;         // ghostImage plus this moment's sparks and eyes
    const double Linger = 8;  // seconds the cursor stays after urPal's last click, type or scroll

    public static void Start(Form owner, WebView2 page) {
        using (Graphics g = Graphics.FromHwnd(IntPtr.Zero)) scale = g.DpiX / 96f;
        ghost = new Layer();
        bubble = new Layer();
        tag = new Layer();
        Receipt.Start();
        island = owner;
        site = page;
        clock = new Timer();
        clock.Interval = 15;
        clock.Tick += delegate { Tick(); };
        clock.Start();
        owner.FormClosed += delegate { clock.Stop(); ghost.Close(); bubble.Close(); tag.Close(); Receipt.Close(); };
    }

    static WebView2 site;
    // To urPal's page: that something of these windows was pressed.
    internal static void Tell(string what) { if (site != null && site.CoreWebView2 != null) site.CoreWebView2.ExecuteScriptAsync("window.dispatchEvent(new Event('" + what + "'))"); }

    // ---- Fast urPal's bubble: what urPal says, typed in a little below the middle of the screen, for as long as it takes to read ----
    static Layer bubble;
    static string said = "";
    static string next = null;                  // something to know that came while an answer was up: said after it
    static bool answer;                         // the bubble holds an answer, not an update: it outlives the task
    static string[] lines = new string[0];      // what it says, line by line
    static bool cut;                            // there's more than fits
    static int letters;
    static float lineWidth;
    static Bitmap paper;                        // the bubble without its words and eyes
    static DateTime popped = DateTime.MinValue;  // when it last bounced, and how far (px)
    static float hop;
    static bool blink;
    static bool high, highNext;                 // "buddy place top": agents work side by side below, so it's right under the island;
                                                // from the next thing it says on, so nothing jumps while it's being read
    static int drawnTop;
    static bool drawn;                          // what it says now has been drawn once
    static Form island;
    static readonly Graphics ruler = Graphics.FromImage(new Bitmap(1, 1));
    static DateTime sayAt = DateTime.MinValue, sayUntil = DateTime.MinValue, told = DateTime.MinValue, bubbleTick = DateTime.Now;
    static double typing = 1, pace = 1.8;       // seconds to type this one; seconds between updates lately
    static float bubbleSeen;                    // 0 gone .. 1 fully there
    const double FadeIn = 0.14, FadeOut = 0.28, StepStays = 2.6;  // seconds
    const int StepLines = 2, AnswerLines = 4;
    const float Low = 0.74f, Letter = 17, LineStep = 1.33f, HintStep = 1.5f;  // Low: how far down the screen its bottom edge is
    const string ReadAll = "Point at urPal to read it all";

    static Font WordFont(float k) { return new Font("Segoe UI", Letter * k, FontStyle.Bold, GraphicsUnit.Pixel); }
    static Font HintFont(float k) { return new Font("Segoe UI", 12 * k, FontStyle.Regular, GraphicsUnit.Pixel); }

    static void Say(string text, bool isAnswer) {
        text = string.Join(" ", text.Split(new[] { ' ', '\r', '\n', '\t' }, StringSplitOptions.RemoveEmptyEntries));
        if (text.Length == 0) return;
        DateTime now = DateTime.Now;
        if (!isAnswer) {
            // An answer isn't wiped by an update that comes in right after it (voice mode goes on listening).
            if (answer && now < sayUntil) return;
            double gap = (now - told).TotalSeconds;
            if (gap > 0.15) {  // less: the same step, told twice
                told = now;
                if (gap < 8) pace = pace * 0.6 + gap * 0.4;
            }
            if (text == said && now < sayUntil) {
                if (now.AddSeconds(StepStays) > sayUntil) sayUntil = now.AddSeconds(StepStays);
                return;
            }
        }
        Type(text, isAnswer);
    }

    // Every update comes up the moment it's told. The quicker they come, the quicker they're typed: in under half the time an update has been staying up lately.
    internal static double TypingTime(int count, bool isAnswer, double lately) {
        return isAnswer ? Math.Min(count / 30.0, 4) : Math.Min(count / 28.0, Math.Max(0.3, Math.Min(1.2, lately * 0.45)));
    }

    static void Type(string text, bool isAnswer) {
        said = text;
        answer = isAnswer;
        lines = Wrap(text, isAnswer ? AnswerLines : StepLines, scale, out cut, out lineWidth);
        letters = 0;
        foreach (string line in lines) letters += line.Length;
        typing = TypingTime(letters, isAnswer, pace);
        sayAt = DateTime.Now.AddSeconds(bubbleSeen > 0 ? 0 : FadeIn);
        sayUntil = sayAt.AddSeconds(typing + (isAnswer ? Math.Min(10, 3.5 + letters * 0.04) : StepStays));
        if (paper != null) { paper.Dispose(); paper = null; }
        black = isAnswer && BrightBehind();
        DrawWords(scale);
        high = highNext;
        drawn = false;
        reach = hinted = 0;
        if (bubbleSeen <= 0) { boxW = boxWSpeed = boxHSpeed = 0; boxH = Letter * LineStep * scale; }  // opens from Pal's face
        popped = DateTime.Now;
        hop = bubbleSeen > 0 ? 7 : 18;
    }

    // From 0 to 1, a little past it and back.
    static float Bounce(double part) {
        double back = Math.Min(1, Math.Max(0, part)) - 1;
        return (float)(1 + 2.7 * back * back * back + 1.7 * back * back);
    }

    static void Hush() { sayUntil = DateTime.MinValue; answer = false; next = null; }

    // What the user has to know in the middle of a task (a slow connection): it never wipes an answer that's still being read.
    static void Note(string text) {
        if (answer && DateTime.Now < sayUntil) next = text; else Say(text, true);
    }

    // Right under the island, whatever its size is now (the window is cut to the island's shape: Launcher.cs).
    static int UnderIsland(Rectangle area) {
        RectangleF shape = island.Region == null ? RectangleF.Empty : island.Region.GetBounds(ruler);
        // While it comes up, an approval card that's just closing can still be part of the shape.
        bool known = shape.Height > 0 && shape.Bottom < (bubbleSeen < 1 ? 180 * scale : area.Height / 2);
        return (int)((known ? island.Top + shape.Bottom : area.Top + 64 * scale) + (10 - Around * 0.6f) * scale);
    }

    internal static DateTime AnswersUntil { get { return answer ? sayUntil : DateTime.MinValue; } }

    // Where the receipt (Receipt.cs) has room in the middle: from the island down to what urPal says, or under that when it's said up by the island. most: for the longest answer there is.
    internal static RectangleF Free(bool most) {
        Rectangle area = Screen.PrimaryScreen.WorkingArea;
        bool above = DateTime.Now < AnswersUntil ? high : highNext;
        float says = (PadY * 2 + Letter * LineStep * (most ? AnswerLines : answer ? lines.Length : 2) + (most || answer && cut ? 12 * HintStep : 0)) * scale, gap = 24 * scale, top = UnderIsland(area) + 14 * scale;
        return above ? RectangleF.FromLTRB(area.Left, top + says + gap, area.Right, area.Bottom - gap) : RectangleF.FromLTRB(area.Left, top, area.Right, area.Top + area.Height * Low - says - gap);
    }

    static void BubbleTick() {
        DateTime now = DateTime.Now;
        double dt = Math.Min(0.05, (now - bubbleTick).TotalSeconds);
        bubbleTick = now;
        if (now >= sayUntil && next != null) { string waited = next; next = null; Say(waited, true); }
        bool on = now < sayUntil;
        if (!on && bubbleSeen <= 0) { if (bubble.Visible) bubble.Hide(); return; }
        float was = bubbleSeen;
        bubbleSeen = (float)Math.Max(0, Math.Min(1, bubbleSeen + (on ? dt / FadeIn : -dt / FadeOut)));
        bool grew = on && Grow((now - sayAt).TotalSeconds, (float)Math.Max(0.001, dt), scale) || !drawn;
        bool appearing = !bubble.Visible;
        if (appearing) bubble.Show();
        double sincePop = (now - popped).TotalSeconds;
        bool shut = now.TimeOfDay.TotalMilliseconds % 4000 > 3860;
        Rectangle area = Screen.PrimaryScreen.WorkingArea;
        int under = !high ? 0 : on || drawnTop == 0 ? UnderIsland(area) : drawnTop;  // going away: it stays where it is
        if (appearing || under != drawnTop || bubbleSeen != was || grew || shut != blink || on && sincePop < Pop + 0.05) {
            blink = shut;
            drawnTop = under;
            float ease = bubbleSeen * bubbleSeen * (3 - 2 * bubbleSeen);
            float lower = on ? (1 - Bounce(sincePop / Pop)) * hop : (1 - ease) * 6;
            // Its bottom edge is always at the same height.
            float whole = (PadY * 2 + Letter * LineStep * AnswerLines + 12 * HintStep + Around * 0.6f) * scale;
            using (Bitmap image = Picture(scale, high))
                bubble.Draw(image, area.Left + (area.Width - image.Width) / 2, (int)(high ? under - lower * scale : area.Top + area.Height * Low - whole + lower * scale), (byte)(255 * ease));
            drawn = true;
        }
        if (ticks % 30 == 0) bubble.KeepOnTop();
    }

    // The words in lines of at most 340 px (as narrow as the same number of lines allows, so the last isn't one lonely
    // word). Worked out for the whole text, so no word jumps to the next line while it's being typed.
    internal static string[] Wrap(string text, int most, float k, out bool tooLong, out float width) {
        using (Font font = WordFont(k)) using (Bitmap probe = new Bitmap(1, 1)) using (Graphics g = Graphics.FromImage(probe)) {
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            float room = 340 * k;
            List<string> best = Lines(g, font, text, room);
            tooLong = best.Count > most;
            if (tooLong) {
                string last = best[most - 1];
                while (last.Length > 1 && Wide(g, font, last + "\u2026") > room) last = last.Substring(0, last.Length - 1);
                best = best.GetRange(0, most);
                best[most - 1] = last.TrimEnd(' ', ',', '.', ';', ':') + "\u2026";
            } else {
                for (float narrower = room - 12 * k; best.Count > 1 && narrower > 120 * k; narrower -= 12 * k) {
                    List<string> tried = Lines(g, font, text, narrower);
                    if (tried.Count != best.Count) break;
                    best = tried;
                }
            }
            width = 0;
            foreach (string line in best) width = Math.Max(width, Wide(g, font, line));
            return best.ToArray();
        }
    }

    internal static float Wide(Graphics g, Font font, string text) { return g.MeasureString(text, font, PointF.Empty, StringFormat.GenericTypographic).Width; }

    internal static List<string> Lines(Graphics g, Font font, string text, float room) {
        List<string> made = new List<string>();
        string line = "";
        foreach (string one in text.Split(' ')) {
            string word = one;
            if (line.Length > 0 && Wide(g, font, line + " " + word) <= room) { line += " " + word; continue; }
            if (line.Length > 0) made.Add(line);
            while (word.Length > 1 && Wide(g, font, word) > room) {  // a long address: cut where the line ends
                int fits = 1;
                while (fits < word.Length - 1 && Wide(g, font, word.Substring(0, fits + 1)) <= room) fits++;
                made.Add(word.Substring(0, fits));
                word = word.Substring(fits);
            }
            line = word;
            if (made.Count > AnswerLines) break;  // more than it shows
        }
        if (line.Length > 0) made.Add(line);
        return made;
    }

    const float PadX = 16, PadY = 12, Around = 16, Face = 30, Gap = 11;  // Around: room for the glow; Face: Pal's, beside the words
    const double Pop = 0.35;  // seconds of its little bounce

    static readonly Color Dark = Color.FromArgb(0x1C, 0x1C, 0x1E);
    static bool black;                          // the answer's box is black with white words: the screen behind it is bright
    static Color Fill { get { return black ? Dark : Color.White; } }
    static Color Text { get { return black ? Color.White : Dark; } }
    const int Bright = 150;                     // average brightness behind it, 0 to 255

    // Whether the screen is bright where the answer comes up: that spot shrunk to a few pixels, averaged and forgotten at once
    // (nothing is saved or sent). The bubble itself is left out of it, as of every screenshot.
    static bool BrightBehind() {
        try {
            Rectangle area = Screen.PrimaryScreen.WorkingArea;
            int wide = (int)((Room + PadX * 2 + Face + Gap) * scale), tall = (int)((Letter * LineStep * lines.Length + PadY * 2) * scale);
            int top = highNext ? UnderIsland(area) : (int)(area.Top + area.Height * Low) - tall;
            using (Bitmap few = new Bitmap(24, 8, PixelFormat.Format32bppRgb)) {
                using (Graphics g = Graphics.FromImage(few)) {
                    IntPtr screen = GetDC(IntPtr.Zero), to = g.GetHdc();
                    SetStretchBltMode(to, 4);  // HALFTONE: every pixel counts
                    StretchBlt(to, 0, 0, few.Width, few.Height, screen, area.Left + (area.Width - wide) / 2, top, wide, tall, 0x00CC0020);
                    g.ReleaseHdc(to);
                    ReleaseDC(IntPtr.Zero, screen);
                }
                return Brightness(few) > Bright;
            }
        } catch (Exception) { return false; }  // a locked screen: white, as always
    }

    internal static double Brightness(Bitmap few) {
        double sum = 0;
        for (int x = 0; x < few.Width; x++) for (int y = 0; y < few.Height; y++) {
            Color c = few.GetPixel(x, y);
            sum += c.R * 0.299 + c.G * 0.587 + c.B * 0.114;
        }
        return sum / (few.Width * few.Height);
    }

    // ---- Its size and its words move with time, a little further every frame: the box opens as the words reach its edge ----
    const float BoxGlide = 0.08f, Room = 340;   // seconds its size takes to follow the words; the widest a line gets
    static float boxW, boxH, boxWSpeed, boxHSpeed;  // the size of the words' part of the box now
    static float reach, total;                  // how far the words have come, in pixels along all the lines; all of it
    static float hinted;                        // 0..1: how much of "read it all" is there
    static float[] widths = new float[0];       // how wide each line is
    static int[] inked;                         // all the words, drawn once
    static int inkedW, inkedH;

    static float Soft(float k) { return 26 * k; }  // the words come up out of nothing over this many pixels

    // The whole text, once: while it's typed only how much of it shows changes, so no letter moves or changes shape.
    static void DrawWords(float k) {
        bool hint = cut && answer;
        using (Font font = WordFont(k)) using (Font small = HintFont(k)) {
            float step = font.Size * LineStep;
            inkedW = (int)Math.Ceiling(Room * k + 6 * k);
            inkedH = (int)Math.Ceiling(step * lines.Length + (hint ? small.Size * HintStep : 0) + 5 * k);
            widths = new float[lines.Length];
            total = 0;
            using (Bitmap image = new Bitmap(inkedW, inkedH, PixelFormat.Format32bppPArgb)) {
                using (Graphics g = Graphics.FromImage(image)) using (SolidBrush ink = new SolidBrush(answer ? Text : Color.White)) {
                    g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
                    for (int i = 0; i < lines.Length; i++) {
                        widths[i] = Wide(g, font, lines[i]);
                        total += widths[i];
                        g.DrawString(lines[i], font, ink, 0, step * i, StringFormat.GenericTypographic);
                    }
                    if (hint) g.DrawString(ReadAll, small, ink, 0, step * lines.Length + 2 * k, StringFormat.GenericTypographic);
                }
                BitmapData data = image.LockBits(new Rectangle(0, 0, inkedW, inkedH), ImageLockMode.ReadOnly, PixelFormat.Format32bppPArgb);
                inked = new int[inkedW * inkedH];
                Marshal.Copy(data.Scan0, inked, 0, inked.Length);
                image.UnlockBits(data);
            }
        }
        total += Soft(k);
    }

    // The words as far as they've come, the last of them still coming up.
    static Bitmap Shown(float k) {
        int[] now = new int[inked.Length];
        float step = Letter * k * LineStep, before = 0, soft = Soft(k);
        for (int i = 0; i <= lines.Length; i++) {  // the last round is the hint's line
            // A line's g and y reach a little into the next one's space.
            int below = (int)(Letter * k * 0.2f), top = i == 0 ? 0 : (int)(step * i) + below, end = i == lines.Length ? inkedH : Math.Min(inkedH, (int)(step * (i + 1)) + below);
            float edge = i == lines.Length ? 0 : reach - before;
            if (i < lines.Length) before += widths[i];
            for (int x = 0; x < inkedW; x++) {
                int much = i == lines.Length ? (int)(256 * hinted) : (int)(256 * Math.Min(1, (edge - x) / soft));
                if (much <= 0) break;
                for (int y = top, at = top * inkedW + x; y < end; y++, at += inkedW) {
                    uint c = (uint)inked[at];
                    if (c == 0) continue;
                    now[at] = much >= 256 ? (int)c : (int)(((c >> 8 & 0xFF00FF) * (uint)much & 0xFF00FF00) | ((c & 0xFF00FF) * (uint)much >> 8 & 0xFF00FF));
                }
            }
        }
        Bitmap image = new Bitmap(inkedW, inkedH, PixelFormat.Format32bppPArgb);
        BitmapData data = image.LockBits(new Rectangle(0, 0, inkedW, inkedH), ImageLockMode.WriteOnly, PixelFormat.Format32bppPArgb);
        Marshal.Copy(now, 0, data.Scan0, now.Length);
        image.UnlockBits(data);
        return image;
    }

    // One moment further. t: seconds since the first letter. True when something changed.
    internal static bool Grow(double t, float dt, float k) {
        float wasW = boxW, wasH = boxH, wasReach = reach, wasHint = hinted;
        float step = Letter * k * LineStep, pace = typing <= 0 ? 0 : (float)(total / typing);  // pixels a second
        reach = typing <= 0 ? total : (float)(total * Math.Max(0, Math.Min(1, t / typing)));
        bool hint = cut && answer;
        float widest = 0, wide = 0, least = 0, before = 0;
        int open = 1;
        for (int i = 0; i < widths.Length; i++) {
            float edge = reach - before;
            widest = Math.Max(widest, widths[i]);
            if (edge > 0) {
                wide = Math.Max(wide, Math.Min(widths[i], edge + pace * BoxGlide + 8 * k));  // a little ahead of the words
                least = Math.Max(least, Math.Min(widths[i], edge - Soft(k) / 2));
            }
            if (i > 0 && edge > -pace * 0.15f) open = i + 1;  // the next line's room is there when its first word is
            before += widths[i];
        }
        float all = step * widths.Length + (hint ? 12 * k * HintStep : 0);
        float tall = step * open + (hint && reach >= total ? 12 * k * HintStep : 0);
        // The next update: from the size it has, or a quick run of them would make it open and close all the time. The
        // answer draws it in and opens it anew with its words.
        if (!answer) {
            wide = Math.Max(wide, Math.Min(boxW, widest));
            tall = Math.Max(tall, Math.Min(boxH, all));
        }
        boxW = Math.Max(least, Glide(boxW, wide, ref boxWSpeed, dt, wide < boxW ? BoxGlide * 2 : BoxGlide));
        boxH = Glide(boxH, tall, ref boxHSpeed, dt, BoxGlide);
        if (Math.Abs(boxW - wide) < 0.2f) boxW = wide;
        if (Math.Abs(boxH - tall) < 0.2f) boxH = tall;
        hinted = hint && typing > 0 ? (float)Math.Max(0, Math.Min(1, (t - typing - 0.12) / 0.25)) : hint ? 1 : 0;
        return boxW != wasW || boxH != wasH || reach != wasReach || hinted != wasHint;
    }

    static float paperW, paperH;
    static bool paperTop;

    // Where the box is in its picture. The picture always has the same size, so nothing shakes while the box opens: from its
    // middle to both sides, and up (down when it hangs under the island).
    static RectangleF Body(float k, bool fromTop, out Size picture) {
        float edge = Around * k, most = (Letter * LineStep * AnswerLines + 12 * HintStep + PadY * 2) * k;
        picture = new Size((int)Math.Ceiling((Room + PadX * 2 + Face + Gap + Around * 2 + 4) * k), (int)Math.Ceiling(most + edge * 2));
        float wide = boxW + (PadX * 2 + Face + Gap) * k, tall = boxH + PadY * 2 * k;
        return new RectangleF((picture.Width - wide) / 2, edge * 0.6f + (fromTop ? 0 : most - tall), wide, tall);
    }

    // The bubble as it is at this moment: Pal's face and the words.
    internal static Bitmap Picture(float k, bool fromTop) {
        Size size;
        RectangleF body = Body(k, fromTop, out size);
        if (paper == null || paperW != boxW || paperH != boxH || paperTop != fromTop) {
            if (paper != null) paper.Dispose();
            paper = Paper(body, size, k);
            paperW = boxW; paperH = boxH; paperTop = fromTop;
        }
        Bitmap image = (Bitmap)paper.Clone();
        using (Graphics g = Graphics.FromImage(image)) using (SolidBrush eye = new SolidBrush(answer ? Text : Words)) {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            float x = body.Left + PadX * k, tall = (blink ? 1.4f : 8f) * k, wide = 3.4f * k;
            for (int i = 0; i < 2; i++) {
                RectangleF one = new RectangleF(x + (Face / 2 - 4.9f + i * 6.4f) * k, body.Top + (body.Height - tall) / 2, wide, tall);
                using (GraphicsPath path = Rounded(one, Math.Min(wide, tall) / 2)) g.FillPath(eye, path);
            }
            x += (Face + Gap) * k;
            float y = body.Top + PadY * k;
            bool still = reach >= total && boxWSpeed * boxWSpeed + boxHSpeed * boxHSpeed < 4;
            using (Bitmap words = Shown(k)) using (GraphicsPath inside = Rounded(body, Math.Min(22 * k, body.Height / 2))) {
                g.SetClip(inside);
                if (still) g.DrawImageUnscaled(words, (int)Math.Round(x), (int)Math.Round(y));
                else g.DrawImage(words, x, y, words.Width, words.Height);
            }
        }
        return image;
    }

    // The final answer is plain white with dark words, or black with white ones on a bright screen, and has a soft shadow. An update is filled with the island's colours, with a
    // glow, a thin light rim (so it stands out on a screen of the same colour) and Pal's white face.
    static Bitmap Paper(RectangleF body, Size size, float k) {
        float edge = Around * k, round = Math.Min(22 * k, body.Height / 2);
        Bitmap image = new Bitmap(size.Width, size.Height, PixelFormat.Format32bppPArgb);
        using (Graphics g = Graphics.FromImage(image)) {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            for (int ring = 10; ring > 0; ring--) {
                float far = edge * 0.95f * ring * ring / 100;
                RectangleF shade = RectangleF.Inflate(body, far, far);
                shade.Height = Math.Min(shade.Height, image.Height - shade.Top);
                if (shade.Top < 0) { shade.Height += shade.Top; shade.Y = 0; }
                using (GraphicsPath path = Rounded(shade, round + far)) using (SolidBrush paint = new SolidBrush(answer ? Color.FromArgb(5, 0, 0, 0) : Color.FromArgb(20, Peel)))
                    g.FillPath(paint, path);
            }
            using (GraphicsPath path = Rounded(body, round))
            using (LinearGradientBrush paint = new LinearGradientBrush(new PointF(body.Left - 1, 0), new PointF(body.Right + 1, 0), answer ? Fill : Words, answer ? Fill : WordsEnd))
            using (Pen rim = new Pen(answer ? black ? Color.FromArgb(0x30, 255, 255, 255) : Color.FromArgb(0x1E, 0, 0, 0) : Color.FromArgb(0x73, 255, 255, 255), (answer ? 1 : 1.5f) * k)) {
                g.FillPath(paint, path);
                g.DrawPath(rim, path);
            }
            using (SolidBrush face = new SolidBrush(answer ? Fill : Color.White)) g.FillEllipse(face, body.Left + PadX * k, body.Top + (body.Height - Face * k) / 2, Face * k, Face * k);
        }
        return image;
    }

    internal static GraphicsPath Rounded(RectangleF box, float r) {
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
    // when only the label changes), before it "buddy act tap|type|typed" (what it does there), at a task's end "buddy act done|over",
    // "buddy doing WORDS" (what it does without a spot: a wait), "buddy words on|off" (whether the cursor tells it),
    // "buddy style fast LOOK CURSOR", and for Fast urPal's bubble "buddy say step WORDS", "buddy say answer WORDS", "buddy say note WORDS",
    // "buddy place top|middle" (agents at work or not) and "buddy hush" (a question is up, or the user is talking). For the receipt (Receipt.cs): "buddy asked MS WORDS" (the request, and
    // how long ago that was), "buddy did AGENT WORDS" (one more step is finished; AGENT: its colour, or "-"), "buddy undo" (it can be taken back), "buddy undone yes|no", "buddy receipt on|off|away".
    public static void Message(string text) {
        string[] part = text.Split(new[] { ' ' }, 5);
        if (part.Length < 2 || ghost == null) return;
        heard = DateTime.Now;
        if (part[1] == "work") { working = true; highNext = false; Hush(); act = null; Receipt.Asked("", 0); }
        else if (part[1] == "place" && part.Length >= 3) {
            highNext = part[2] == "top";
            // The agents have cursors of their own (cursors.py): urPal's own goes away, so there are never two in its colour.
            // It comes back where urPal next acts itself (a step after the agents, or one agent after all).
            if (highNext) shown = false;
        }
        else if (part[1] == "say" && part.Length >= 4) {
            string words = part[3] + (part.Length > 4 ? " " + part[4] : "");
            if (fast && part[2] == "note") Note(words); else if (fast) Say(words, part[2] == "answer");
        }
        else if (part[1] == "hush") { Hush(); Receipt.Away(true); }
        else if (part[1] == "receipt" && part.Length >= 3) { if (part[2] == "away") Receipt.Away(true); else Receipt.Wanted(part[2] != "off"); }
        else if ((part[1] == "asked" || part[1] == "did") && part.Length >= 4) {
            string words = part[3] + (part.Length > 4 ? " " + part[4] : "");
            double ago;
            if (part[1] == "did") Receipt.Did(part[2], words, shown && fast, ghostAt); else if (double.TryParse(part[2], out ago)) Receipt.Asked(words, ago / 1000);
        }
        else if (part[1] == "undo") Receipt.Undo();
        else if (part[1] == "undone" && part.Length >= 3) Receipt.Undone(part[2] == "yes");
        else if (part[1] == "words" && part.Length >= 3) tells = part[2] != "off";
        else if (part[1] == "doing" && part.Length >= 3) Tag.Told(text.Substring("buddy doing ".Length), scale);
        else if (part[1] == "style" && part.Length >= 3) {
            fast = part[2] == "fast";
            if (part.Length > 3) Theme(part[3]);
            shifts = part.Length < 5 || part[4] != "pal";
            drawnLabel = null;
        }
        else if (part[1] == "act" && part.Length >= 3) {
            if (part[2] == "done" && shown && fast && shifts) { Shifter.Told("done"); tickUntil = DateTime.Now.AddSeconds(Shifter.DoneStays); }
            if (part[2] == "done" || part[2] == "over") { shown = false; Tag.Over(); Receipt.Over(part[2] == "done"); }  // it comes back where urPal next acts
            else act = part[2];
        }
        else if (part[1] == "idle") { working = false; shown = false; if (!answer) Hush(); Receipt.Over(false); }
        else if (part[1] == "point" && part.Length == 5) {
            working = true;
            tickUntil = DateTime.MinValue;
            Shifter.Told(act ?? "go");
            label = part[4].Length > 60 ? part[4].Substring(0, 60) + "\u2026" : part[4];
            Tag.Told(label, scale);
            if (act != "type") Tag.Acted();
            act = null;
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
        if (working && (DateTime.Now - heard).TotalSeconds > 120) { working = false; shown = false; Receipt.Over(false); }
        // The cursor stays on screen for the whole task, where it last acted, so it never blinks out between steps (typing, keys, a
        // slow page). Before the page has said how it looks it hides a while after a click.
        if (shown && !fast && (DateTime.Now - pointed).TotalSeconds > Linger) shown = false;
        DateTime now = DateTime.Now;
        float dt = (float)Math.Min(0.05, Math.Max(0.001, (now - lastTick).TotalSeconds));
        lastTick = now;
        Receipt.Tick(now, dt, scale, Peel, shown && fast, ghostAt);
        bool on = working && shown || now < tickUntil;
        seen = Math.Max(0, Math.Min(1, seen + (on ? dt / 0.1f : -dt / 0.2f)));
        if (!on && seen <= 0) {
            if (ghost.Visible) { ghost.Hide(); Shifter.Anew(); }
            if (tag.Visible) tag.Hide();
            Tag.Anew();
            drawnLabel = null;
            return;
        }
        // A spring that eases out and in and keeps its speed when the spot changes mid-move, so a run of stops
        // (the buttons a run of keys presses) reads as one smooth path. It moves as urPal acts and never holds it up.
        ghostAt.X = Glide(ghostAt.X, ghostTo.X, ref speedX, dt);
        ghostAt.Y = Glide(ghostAt.Y, ghostTo.Y, ref speedY, dt);
        if (Math.Abs(ghostTo.X - ghostAt.X) < 0.5f && Math.Abs(ghostTo.Y - ghostAt.Y) < 0.5f && Math.Abs(speedX) + Math.Abs(speedY) < 20f) {
            ghostAt = ghostTo;
            speedX = speedY = 0;
        }
        string wanted = fast ? "" : label;  // Fast urPal's cursor has its words beside it (TagTick)
        bool shifter = fast && shifts, relabel = wanted != drawnLabel || !shifter && ghostImage == null;
        if (shifter) {
            bool there = Math.Abs(ghostTo.X - ghostAt.X) < 3 * scale && Math.Abs(ghostTo.Y - ghostAt.Y) < 3 * scale;
            if (Shifter.Next(now, dt, there, scale, Peel)) relabel = true;
            drawnLabel = wanted;
        } else if (relabel) {
            if (ghostImage != null) ghostImage.Dispose();
            ghostImage = fast ? Orange() : Ghost(label);
            drawnLabel = wanted;
            if (frame != null) { frame.Dispose(); frame = null; }
        }
        bool appearing = !ghost.Visible;
        if (appearing) ghost.Show();  // Show moves the window to the form's own spot: draw (and place) it after
        bool spin = fast && !shifter && ticks % 2 == 0;  // the sparks move at about 30 frames a second
        PointF at = fast && !shifter ? Drift(now) : ghostAt;
        if (relabel || appearing || spin || at != drawnAt || seen != drawnSeen) {
            int tip = (int)((shifter ? Shifter.Before : 3) * scale);
            ghost.Draw(shifter ? Shifter.Picture : fast ? Sparks() : ghostImage, (int)Math.Round(at.X) - tip, (int)Math.Round(at.Y) - tip, (byte)(255 * seen));
            drawnAt = at;
            drawnSeen = seen;
        }
        if (ticks % 30 == 0) ghost.KeepOnTop();
        if (fast) TagTick(now, dt, at, shifter);
    }

    // ---- what Fast urPal is doing, beside its cursor (Tag.cs) ----
    static Layer tag;
    static bool tells = true;                   // "buddy words off": the user wants none there
    static Point tagAt;
    static byte tagSeen;
    const float PillEnds = 60, PillTop = 20;    // beside the older cursor's pill, from its tip

    // It goes along with the cursor, below it on the right: on its left where the screen ends there, and above it where it ends below.
    static void TagTick(DateTime now, float dt, PointF at, bool shifter) {
        bool fresh = tells && Tag.Next(now, dt, scale);
        byte much = (byte)(255 * Tag.Seen * seen);
        if (!tells || much == 0) { if (tag.Visible) tag.Hide(); return; }
        Rectangle area = Screen.FromPoint(new Point((int)at.X, (int)at.Y)).Bounds;
        float x = at.X + (shifter ? Tag.Right : PillEnds) * scale, y = at.Y + (shifter ? Tag.Below : PillTop) * scale, high = Tag.High * scale, edge = Tag.Edge * scale;
        if (x + Tag.Wide > area.Right - edge) x = at.X - Tag.Left * scale - Tag.Wide;
        if (y + high > area.Bottom - edge) y = at.Y - Tag.Above * scale - high;
        Point where = new Point((int)Math.Round(Math.Max(area.Left + edge, x)) - 1, (int)Math.Round(Math.Max(area.Top + edge, y)) - 1);
        bool appearing = !tag.Visible;
        if (appearing) tag.Show();
        if (appearing || fresh || where != tagAt || much != tagSeen) tag.Draw(Tag.Picture, where.X, where.Y, much);
        tagAt = where;
        tagSeen = much;
        if (ticks % 30 == 0) tag.KeepOnTop();
    }

    // While nothing has moved it for a moment (urPal is thinking, a page loads) it floats softly round its spot, so it always looks
    // alive; it starts from the spot itself, and the next step takes it from there.
    static PointF Drift(DateTime now) {
        double still = (now - pointed).TotalSeconds - 1.0;
        if (still <= 0) return ghostAt;
        double much = Math.Min(1, still / 1.5) * scale;
        return new PointF(ghostAt.X + (float)(Math.Sin(still * 1.7) * 12 * much), ghostAt.Y + (float)(Math.Sin(still * 2.6) * 6 * much));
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
                using (Pen track = new Pen(Color.FromArgb(110, Rim), 2.2f * scale)) g.DrawPath(track, pill);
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

    internal static GraphicsPath Stadium(RectangleF box) {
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
