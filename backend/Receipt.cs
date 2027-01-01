using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Runtime.InteropServices;
using System.Windows.Forms;

// The receipt: while Fast urPal works, a paper slip at the bottom edge of the screen prints a line for each step it finishes. When the task is done it's torn off, comes to the
// middle with how many things that were and how long they took, and is stamped; it has an Undo button when the task can be taken back. One step alone isn't worth that: the slip
// just goes down again, as after a task that wasn't done. Every click goes through it but one on that button, it's in no picture of the screen, and nothing ever waits for it.
static class Receipt {
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] static extern bool SystemParametersInfo(uint what, uint of, out bool value, uint change);

    // Sizes at 100 %: the paper's width, its head, a line, what comes under the last line; where the words begin, and the room at the right.
    const float W = 264, Head = 70, Row = 24, Foot = 82, Left = 20, Side = 16;
    const float Tooth = 8, Deep = 5, Near = 10, Far = 24;  // where it was torn; how soft its shadow is at the edge of the screen, and in the middle
    const float Across = 0.742f, Turn = -2;                // how far across the screen the slip stands; degrees it's turned by once it's torn off
    const float Largest = 1.5f, Least = 1.1f, Smallest = 0.8f;  // its size in the middle: as large as there's room, and before it gets small it leaves out the oldest lines
    const int Rows = 7;                                    // lines on the slip while it works: the older ones roll on under its head
    const double Fly = 0.34, Wait = 0.06, Print = 0.3, Feed = 0.3, Move = 0.5, Stamp = 0.75, Hit = 0.16, Reads = 1.2, Stays = 6, Longest = 10, Fade = 0.28, Strike = 0.35;  // seconds
    const float Springs = 0.07f, Behind = 0.15f;           // Behind: how much of it is left while the pointer or urPal's cursor is under it
    static readonly Color Ink = Color.FromArgb(0x1D, 0x1D, 0x1F), Soft = Color.FromArgb(0x57, 0x57, 0x5C), Dots = Color.FromArgb(0x9A, 0x9A, 0x9E), Cream = Color.FromArgb(0xEF, 0xE6, 0xDD);
    static readonly string Mono = Has("Cascadia Mono") ? "Cascadia Mono" : "Consolas", Heavy = Has("Segoe UI Black") ? "Segoe UI Black" : "Segoe UI";

    class Line {
        public string Words, Shown;  // Shown: as much as fits, with how many times it was done
        public int Times = 1;
        public Color Agent;          // of two agents: its colour
        public double When;          // seconds since the request
        public DateTime At;          // when it begins to be printed
    }

    enum Phase { Gone, Slip, Torn, Leaving }
    static Phase phase;
    static readonly List<Line> lines = new List<Line>();
    static string asked = "";                              // the request, in its head
    static DateTime began = DateTime.Now, over, torn, leaves, left, undone;  // MinValue: not yet
    static bool wanted = true, moves = true, full, done, down;  // moves: not with "Animation effects" turned off in Windows
    static int rows;                                       // lines on it once it's torn off
    static float size, up, upSpeed, rolled, rolledSpeed, fromX, fromY, endY, wantY, endSpeed, clear = 1;  // up: how much of it is over the edge of the screen; rolled: how far the older lines are gone

    static Buddy.Layer paper, dot;
    static Press button;
    static Bitmap image, spark;
    static string drawn = "";                              // what image shows
    static int atX, atY, tall;                             // where it is on the screen, and how much of it
    static byte seen;

    public static void Start() { paper = new Buddy.Layer(); dot = new Buddy.Layer(); button = new Press(); }
    public static void Close() { paper.Close(); dot.Close(); button.Close(); }

    // ---- what the page tells it (Buddy.Message) ----

    // "buddy receipt on|off": the user's choice.
    public static void Wanted(bool on) { wanted = on; if (!on) Away(); }

    // A full-screen app is in front (Launcher.cs): a game or a video stays free.
    public static void Full(bool now) { full = now; if (now) Away(); }

    // A new request: what was asked, and how long ago.
    public static void Asked(string words, double seconds) {
        Away();
        lines.Clear();
        asked = Fit(words, 11, W - Side * 2);
        began = DateTime.Now.AddSeconds(-seconds);
        over = undone = DateTime.MinValue;
        size = rows = 0;
        button.Gone();
        bool on;
        moves = !SystemParametersInfo(0x1042, 0, out on, 0) || on;  // SPI_GETCLIENTAREAANIMATION
        if (image != null || !wanted) return;
        // The first picture of all takes some 15 ms more, for its letters: made when the first request begins, while nothing is clicked yet.
        Anew(8, 8);
        using (Graphics g = Graphics.FromImage(image)) Paint(g, 1, Head, Near, began, Ink);
    }

    // One more step is finished. agent: its colour, or "-"; from: urPal's cursor, when it's there. A dot flies from it to the new line.
    public static void Did(string agent, string words, bool there, PointF from) {
        if (words.Length == 0 || !wanted || over != DateTime.MinValue) return;
        there = there && moves;
        DateTime now = DateTime.Now;
        Color who = agent.Length == 6 ? ColorTranslator.FromHtml("#" + agent) : Color.Empty;
        Line line = lines.Count > 0 ? lines[lines.Count - 1] : null;
        if (line != null && line.Words == words && line.Agent == who) line.Times++;  // the same once more
        else {
            line = new Line { Words = words, Agent = who, At = there ? now.AddSeconds(Fly) : now };
            lines.Add(line);
            if (there) { flies = from; flew = now; flyTo = lines.Count - 1; }
        }
        line.When = (now - began).TotalSeconds;
        string times = line.Times > 1 ? " \u00D7" + line.Times : "";
        line.Shown = Fit(line.Words, 11.5f, W - Left - Side - 8 - (Clock(line.When).Length + times.Length) * 6.75f) + times;
    }

    // The task is over. Only one that was done, in more than one step, is torn off and stamped.
    public static void Over(bool well) {
        if (over != DateTime.MinValue || lines.Count == 0) return;
        over = DateTime.Now;
        done = well && Things() > 1;  // what it can't show now (a full-screen game) isn't shown later either
    }

    // It can be taken back: the button for it.
    public static void Undo() { if (done && (phase == Phase.Slip || phase == Phase.Torn)) button.Offered(); }

    // What came of it.
    public static void Undone(bool well) {
        button.Gone();
        if (!well || phase != Phase.Torn) return;
        undone = DateTime.Now;
        leaves = undone.AddSeconds(3);
    }

    // Out of the way, at once. hushed: they're talking, or a question is up. While the task goes on the slip stays then.
    public static void Away(bool hushed = false) {
        if (phase == Phase.Gone || phase == Phase.Leaving || hushed && over == DateTime.MinValue) return;
        phase = Phase.Leaving;
        left = DateTime.Now;
        if (over != DateTime.MinValue) lines.Clear();
        button.Gone();
    }

    // How many steps those first lines are, or all of them.
    static int Things(int first = int.MaxValue) { int all = 0; for (int i = 0; i < lines.Count && i < first; i++) all += lines[i].Times; return all; }

    static string Clock(double seconds) { int all = (int)Math.Round(Math.Max(0, seconds)); return all / 60 + ":" + (all % 60).ToString("00"); }

    static float High(int count) { return Head + count * Row + Foot; }

    // Where the slip's left edge is.
    static float Stands(Rectangle area, float scale) { return Math.Min(area.Left + area.Width * Across, area.Right - (W + 24) * scale); }

    static double Part(double t, double whole) { return Math.Min(1, Math.Max(0, t / whole)); }

    // ---- on the screen ----

    // One moment further. cursor: urPal's own, when it's there.
    public static void Tick(DateTime now, float dt, float scale, Color main, bool there, PointF cursor) {
        Flight(now, scale, main);
        if (phase == Phase.Leaving) {
            float gone = (float)Part((now - left).TotalSeconds, Fade);
            if (gone >= 1) { paper.Hide(); phase = Phase.Gone; drawn = ""; }
            else paper.Draw(image, atX, atY + (int)(14 * scale * gone * gone), (byte)(seen * (1 - gone)), tall);
            return;
        }
        if (phase == Phase.Gone) {
            if (lines.Count == 0) return;
            if (over != DateTime.MinValue || !wanted || full) { if (over != DateTime.MinValue) lines.Clear(); return; }
            phase = Phase.Slip;
            up = upSpeed = rolled = rolledSpeed = 0;
            clear = 1;
        }
        if (phase == Phase.Slip) Slip(now, dt, scale, main, there, cursor); else Torn(now, dt, scale, main);
    }

    // At the edge of the screen, a little further over it with each line.
    static void Slip(DateTime now, float dt, float scale, Color main, bool there, PointF cursor) {
        bool ends = over != DateTime.MinValue;
        if (ends && done && size == 0) Largely(scale);
        int shown = ends && done ? rows : Math.Min(lines.Count, Rows);
        Line last = lines[lines.Count - 1];
        float want = ends && !done && (now - last.At).TotalSeconds > Reads ? 0 : Head + shown * Row + (ends && done ? Foot : 0);
        up = Buddy.Glide(up, want, ref upSpeed, dt, Springs);
        rolled = Buddy.Glide(rolled, (lines.Count - shown) * Row, ref rolledSpeed, dt, Springs);
        if (want == 0 && up < 1) { paper.Hide(); phase = Phase.Gone; drawn = ""; lines.Clear(); return; }
        Rectangle area = Screen.PrimaryScreen.WorkingArea;
        int edge = (int)Math.Ceiling(Near * 1.3f * scale);
        float x = Stands(area, scale), high = up * scale;
        // What's under it can be seen: where the pointer is, and where urPal's own cursor goes.
        RectangleF mine = new RectangleF(x - 10 * scale, area.Bottom - high - 10 * scale, (W + 20) * scale, high + 10 * scale);
        bool hides = !ends && (mine.Contains(Cursor.Position) || there && mine.Contains(cursor));
        clear = Math.Min(1, Math.Max(Behind, clear + (hides ? -dt : dt) / 0.15f));
        string look = string.Join("|", Letters(now), Math.Round(rolled, 1), ends, scale, main.ToArgb());
        bool fresh = look != drawn;
        if (fresh) {
            drawn = look;
            Anew((int)Math.Ceiling(W * scale) + edge * 2, (int)Math.Ceiling(High(Math.Max(Rows, rows)) * scale) + edge);
            using (Graphics g = Graphics.FromImage(image)) {
                g.Clear(Color.Transparent);
                g.TranslateTransform(edge, edge);
                Paint(g, scale, Math.Max(up, want), Near, now, main);
            }
        }
        Put((int)Math.Round(x) - edge, area.Bottom - (int)Math.Round(high) - edge, (int)Math.Round(high) + edge, clear, fresh);
        if (ends && done && (now - over).TotalSeconds > Feed && (now - last.At).TotalSeconds > Wait + Print && Math.Abs(want - up) < 1) {
            phase = Phase.Torn;
            torn = now;
            leaves = now.AddSeconds(Move + Stays);
            fromX = x;
            fromY = area.Bottom - high;
            endY = endSpeed = 0;
            down = true;
        }
    }

    // How large it gets, and how many lines there's room for.
    static void Largely(float scale) {
        float room = Buddy.Free(true).Height / scale;
        int all = lines.Count;
        rows = all;
        size = Math.Min(Largest, room / High(rows));
        if (size < Least) { size = Least; rows = (int)((room / size - Head - Foot) / Row); }
        if (rows < Math.Min(all, 5)) { size = Math.Max(Smallest, Math.Min(Least, room / High(Math.Min(all, 5)))); rows = (int)((room / size - Head - Foot) / Row); }
        rows = Math.Max(1, Math.Min(all, rows));
    }

    // In the middle: it gets there large and a little askew, then the stamp comes down on it.
    static void Torn(DateTime now, float dt, float scale, Color main) {
        double t = (now - torn).TotalSeconds;
        float part = moves ? (float)Part(t, Move) : 1, high = High(rows), lean = (float)Math.Sin(-Turn * Math.PI / 180), whole = size * scale;
        part = part * part * (3 - 2 * part);
        RectangleF room = Buddy.Free(false);
        if (endY == 0 || now < Buddy.AnswersUntil) wantY = room.Top + lean * W * whole + Math.Max(0, (room.Height - (high + lean * W) * whole) / 2);
        endY = endY == 0 ? wantY : Buddy.Glide(endY, wantY, ref endSpeed, dt, 0.1f);  // what urPal says under it came later, and has more lines than thought
        float endX = room.Left + (room.Width - (W + lean * high) * whole) / 2;
        float x = fromX + (endX - fromX) * part, y = fromY + (endY - fromY) * part, k = scale * (1 + (size - 1) * part), turn = Turn * part;
        int edge = (int)Math.Ceiling(Far * whole), top = edge + (int)Math.Ceiling(lean * W * whole);

        bool off = undone != DateTime.MinValue;
        double since = off ? (now - undone).TotalSeconds : 0;
        string look = string.Join("|", "torn", part, Part(t - Stamp, Hit), Math.Min(since, 2 * Strike + Hit), off, scale);
        bool fresh = look != drawn;
        if (fresh) {
            drawn = look;
            Anew((int)Math.Ceiling((W + lean * high) * whole) + edge * 2, top + (int)Math.Ceiling(high * whole) + edge);
            using (Graphics g = Graphics.FromImage(image)) {
                g.Clear(Color.Transparent);
                g.TranslateTransform(edge, top);
                g.RotateTransform(turn);
                Paint(g, k, high, Near + (Far - Near) * part, now, main);
            }
        }
        Put((int)Math.Round(x) - edge, (int)Math.Round(y) - top, image.Height, 1, fresh);

        // Its button, where the paper has room for it beside the stamp.
        double turned = turn * Math.PI / 180, bx = (W - Side - Press.Wide / 2) * k, by = (high - 30) * k;
        button.Tick(now, t > Stamp + Hit + 0.1 && !off, x + (float)(bx * Math.Cos(turned) - by * Math.Sin(turned)), y + (float)(bx * Math.Sin(turned) + by * Math.Cos(turned)), k, turn);

        // It stays as long as urPal's answer does, and longer while it's pointed at. A click anywhere else, and it's out of the way.
        bool pressed = GetAsyncKeyState(1) < 0;
        if (pressed && !down && !button.Hot) { Away(); return; }
        down = pressed;
        if (new RectangleF(x, y - lean * W * k, (W + lean * high) * k, (high + lean * W) * k).Contains(Cursor.Position)) { if (leaves < now.AddSeconds(1.5)) leaves = now.AddSeconds(1.5); }
        if (now >= leaves && (now >= Buddy.AnswersUntil || t > Longest)) Away();
    }

    static void Anew(int width, int height) {
        if (image != null && image.Width == width && image.Height == height) return;
        if (image != null) image.Dispose();
        image = new Bitmap(width, height, PixelFormat.Format32bppPArgb);
    }

    static void Put(int x, int y, int much, float there, bool fresh) {
        byte now = (byte)(255 * there);
        bool appearing = !paper.Visible;
        if (appearing) { paper.Show(); paper.KeepOnTop(); }  // once: a message of Windows that comes up later stays in front of it
        if (appearing || fresh || x != atX || y != atY || much != tall || now != seen) paper.Draw(image, x, y, now, much);
        atX = x; atY = y; tall = much; seen = now;
    }

    // ---- the paper ----

    static bool Has(string family) { try { using (FontFamily one = new FontFamily(family)) return one.Name == family; } catch (ArgumentException) { return false; } }

    static Font Face(float pixels, bool bold) { return new Font(Mono, pixels, bold ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel); }

    // As much of it as there's room for.
    static string Fit(string words, float pixels, float room) {
        using (Font font = Face(pixels * 4, false)) using (Bitmap probe = new Bitmap(1, 1)) using (Graphics g = Graphics.FromImage(probe)) {
            g.TextRenderingHint = TextRenderingHint.AntiAlias;
            if (Buddy.Wide(g, font, words) <= room * 4) return words;
            int keep = words.Length - 1;
            while (keep > 1 && Buddy.Wide(g, font, words.Substring(0, keep) + "\u2026") > room * 4) keep--;
            if (char.IsHighSurrogate(words[keep - 1]) && keep > 1) keep--;
            return words.Substring(0, keep).TrimEnd(' ', ',', '.', ';', ':') + "\u2026";
        }
    }

    // How many letters of a line are printed by now.
    static int Printed(Line line, DateTime now) {
        int count = (int)Math.Ceiling(line.Shown.Length * Part((now - line.At).TotalSeconds - Wait, Print));
        return count > 0 && count < line.Shown.Length && char.IsHighSurrogate(line.Shown[count - 1]) ? count + 1 : count;
    }

    static int Letters(DateTime now) {
        int all = 0;
        foreach (Line line in lines) all += Printed(line, now) + 100 * line.Times + (int)Math.Round(line.When);
        return all;
    }

    // side: -1 from there on, 0 in the middle of it, 1 up to there. y: the line the letters stand on.
    static void Write(Graphics g, string words, Font font, Color ink, float x, float y, int side) {
        float wide = side < 0 ? 0 : Buddy.Wide(g, font, words), rise = font.Size * font.FontFamily.GetCellAscent(font.Style) / font.FontFamily.GetEmHeight(font.Style);
        using (SolidBrush brush = new SolidBrush(ink)) g.DrawString(words, font, brush, side < 0 ? x : side == 0 ? x - wide / 2 : x - wide, y - rise, StringFormat.GenericTypographic);
    }

    static void Dotted(Graphics g, float y, float k) {
        using (Pen pen = new Pen(Dots, k)) { pen.DashPattern = new float[] { 3, 3 }; g.DrawLine(pen, Side * k, y * k, (W - Side) * k, y * k); }
    }

    static void Paint(Graphics g, float k, float high, float soft, DateTime now, Color main) {
        bool whole = phase == Phase.Torn;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = whole ? TextRenderingHint.AntiAlias : TextRenderingHint.AntiAliasGridFit;
        for (int ring = 1; ring <= 12; ring++) {  // its shadow: thin near the paper's edge, wider and wider rims around it
            float far = ring / 12f;
            using (Pen shade = new Pen(Color.FromArgb(3, 0, 0, 0), 2 * soft * k * (0.55f * far + 0.47f * (float)Math.Pow(far, 6)))) { shade.LineJoin = LineJoin.Round; g.DrawRectangle(shade, 0, soft * 0.25f * k, W * k, high * k); }
        }
        using (GraphicsPath sheet = new GraphicsPath()) {
            List<PointF> rim = new List<PointF> { new PointF(0, 0), new PointF(W * k, 0), new PointF(W * k, high * k) };
            if (whole) for (float x = W; x > 0; x -= Tooth) { rim.Add(new PointF((x - Tooth / 2) * k, (high - Deep) * k)); rim.Add(new PointF((x - Tooth) * k, high * k)); }
            else rim.Add(new PointF(0, high * k));
            sheet.AddPolygon(rim.ToArray());
            g.FillPath(Brushes.White, sheet);
        }
        using (Font name = Face(15 * k, true)) using (Font small = Face(11 * k, false)) using (Font plain = Face(11.5f * k, false)) using (Font bold = Face(12 * k, true)) {
            Write(g, "urPal", name, Ink, W / 2 * k, 26 * k, 0);
            Write(g, asked, small, Soft, W / 2 * k, 44 * k, 0);
            Dotted(g, 56, k);
            bool ends = over != DateTime.MinValue && done;
            int first = ends ? lines.Count - rows : 0;  // the older ones aren't on it any more
            Region all = g.Clip;
            g.SetClip(new RectangleF(0, 58 * k, W * k, (high - 58) * k), CombineMode.Intersect);
            for (int i = first; i < lines.Count; i++) {
                Line line = lines[i];
                float y = 78 + i * Row - (whole ? first * Row : rolled);
                int count = Printed(line, now);
                if (count == 0 || y < 50) continue;
                double off = undone == DateTime.MinValue ? 0 : Part((now - undone).TotalSeconds - (i - first) * 0.03, Strike);
                int much = (int)(255 * (1 - off * 0.55));
                bool before = first > 0 && i == first;
                string words = before ? "\u2026 " + Things(first + 1) + " more before" : line.Shown.Substring(0, count);
                if (!line.Agent.IsEmpty && !before) using (SolidBrush brush = new SolidBrush(Color.FromArgb(much, line.Agent))) g.FillEllipse(brush, 10.4f * k, (y - 6.6f) * k, 5.2f * k, 5.2f * k);
                Write(g, words, plain, Color.FromArgb(much, before ? Soft : Ink), Left * k, y * k, -1);
                if (!before) Write(g, Clock(line.When), plain, Color.FromArgb(much, Soft), (W - Side) * k, y * k, 1);
                if (off > 0) using (Pen pen = new Pen(Ink, 1.2f * k)) g.DrawLine(pen, (Left - 1) * k, (y - 3.9f) * k, (Left - 1 + (float)off * (2 + Buddy.Wide(g, plain, words) / k)) * k, (y - 3.9f) * k);
            }
            g.Clip = all;
            if (!ends) return;
            int things = Things();
            Dotted(g, high - Foot - 2, k);
            Write(g, things + (things == 1 ? " thing" : " things"), bold, Ink, Left * k, (high - Foot + 18) * k, -1);
            Write(g, Clock((over - began).TotalSeconds), bold, Ink, (W - Side) * k, (high - Foot + 18) * k, 1);
        }
        if (!whole) return;
        double since = undone == DateTime.MinValue ? -1 : (now - undone).TotalSeconds;
        Stamped(g, "DONE", main, high, k, Part((now - torn).TotalSeconds - Stamp, Hit), since < 0 ? 1 : 1 - Part(since, Strike));
        if (since >= 0) Stamped(g, "UNDONE", Soft, high, k, Part(since - Strike, Hit), 1);
    }

    // It comes down from nearer and stays a little askew.
    static void Stamped(Graphics g, string word, Color ink, float high, float k, double hit, double there) {
        if (hit <= 0 || there <= 0) return;
        float near = k * (float)(1.7 - 0.7 * hit * hit), half = word.Length > 4 ? 52 : 40;
        GraphicsState before = g.Save();
        g.TranslateTransform(W / 2 * k, (high - 30) * k);
        g.RotateTransform(-7.5f);
        ink = Color.FromArgb((int)(235 * hit * there), ink);
        using (Font font = new Font(Heavy, 17 * near, Heavy == "Segoe UI" ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel)) using (Pen pen = new Pen(ink, 2.4f * near))
        using (GraphicsPath box = Buddy.Rounded(new RectangleF(-half * near, -14 * near, half * 2 * near, 28 * near), 6 * near)) {
            g.DrawPath(pen, box);
            Write(g, word, font, ink, 0, 6.3f * near, 0);
        }
        g.Restore(before);
    }

    // ---- the dot that brings a finished step to its line ----
    static PointF flies;
    static DateTime flew = DateTime.MinValue;
    static int flyTo;
    static Color sparkOf;

    static void Flight(DateTime now, float scale, Color main) {
        double t = (now - flew).TotalSeconds / Fly;
        if (t >= 1 || phase != Phase.Slip) { if (dot.Visible) dot.Hide(); return; }
        int across = (int)Math.Ceiling(9 * scale) + 2;
        if (spark == null || spark.Width != across || sparkOf != main) {
            if (spark != null) spark.Dispose();
            spark = new Bitmap(across, across, PixelFormat.Format32bppPArgb);
            sparkOf = main;
            using (Graphics g = Graphics.FromImage(spark)) using (SolidBrush brush = new SolidBrush(main)) using (Pen rim = new Pen(Color.White, 1.3f * scale)) {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                RectangleF round = new RectangleF(1 + 0.7f * scale, 1 + 0.7f * scale, 7.6f * scale, 7.6f * scale);
                g.FillEllipse(brush, round);
                g.DrawEllipse(rim, round);
            }
        }
        // It sets off slowly and rises on the way, as something thrown does.
        Rectangle area = Screen.PrimaryScreen.WorkingArea;
        float part = (float)(t * t * (3 - 2 * t)), toX = Stands(area, scale) + (Left - 7) * scale, toY = area.Bottom - (Head - 50 + (lines.Count - flyTo) * Row - Row) * scale;
        float x = flies.X + (toX - flies.X) * part, y = flies.Y + (toY - flies.Y) * part - (float)Math.Sin(part * Math.PI) * 40 * scale;
        if (!dot.Visible) { dot.Show(); dot.KeepOnTop(); }
        dot.Draw(spark, (int)Math.Round(x) - across / 2, (int)Math.Round(y) - across / 2);
    }

    // ---- its button, the only thing of it that takes a click. The keyboard stays with the app it's in ----
    class Press : Buddy.Layer {
        public const float Wide = 60, High = 24;
        public bool Hot;              // the pointer is on it
        bool offered, pressed;
        float there;                  // 0 gone .. 1 fully there
        DateTime last = DateTime.MinValue, since;
        string drawn = "";

        public Press() { Cursor = Cursors.Hand; }
        protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; p.ExStyle &= ~0x20; return p; } }  // not TRANSPARENT
        protected override void WndProc(ref Message m) {
            if (m.Msg == 0x21) { m.Result = (IntPtr)3; return; }  // WM_MOUSEACTIVATE: MA_NOACTIVATE
            base.WndProc(ref m);
        }
        protected override void OnMouseEnter(EventArgs e) { base.OnMouseEnter(e); Hot = true; }
        protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); Hot = false; }
        protected override void OnMouseUp(MouseEventArgs e) {
            base.OnMouseUp(e);
            if (e.Button != MouseButtons.Left || pressed || !offered || !Hot) return;
            pressed = true;
            since = DateTime.Now;
            Buddy.Tell("urpal-undo");
        }

        public void Offered() { offered = true; pressed = false; }

        public void Gone() {
            offered = Hot = false;
            there = 0;
            if (Visible) Hide();
        }

        // x, y: its middle on the screen.
        public void Tick(DateTime now, bool time, float x, float y, float k, float turn) {
            float dt = (float)Math.Min(0.05, Math.Max(0, (now - last).TotalSeconds));
            last = now;
            if (!offered || !time) return;
            if (pressed && (now - since).TotalSeconds > 6) { Gone(); return; }  // the page never said what came of it
            there = Math.Min(1, there + dt / 0.2f);
            int width = (int)Math.Ceiling((Wide + 8) * k), height = (int)Math.Ceiling((High + 8) * k);
            Point at = new Point((int)Math.Round(x) - width / 2, (int)Math.Round(y) - height / 2);
            string look = string.Join("|", there, at, Hot, pressed, k);
            if (look == drawn && Visible) return;
            drawn = look;
            using (Bitmap image = new Bitmap(width, height, PixelFormat.Format32bppPArgb)) {
                using (Graphics g = Graphics.FromImage(image)) using (GraphicsPath pill = Buddy.Stadium(new RectangleF(-Wide / 2 * k, -High / 2 * k, Wide * k, High * k)))
                using (SolidBrush fill = new SolidBrush(Hot && !pressed ? Ink : Cream)) using (Font font = new Font("Segoe UI Semibold", 12 * k, FontStyle.Regular, GraphicsUnit.Pixel)) {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    g.TextRenderingHint = TextRenderingHint.AntiAlias;
                    g.TranslateTransform(width / 2f, height / 2f);
                    g.RotateTransform(turn);
                    g.FillPath(fill, pill);
                    Write(g, "Undo", font, Hot && !pressed ? Color.White : pressed ? Soft : Ink, 0, 4.2f * k, 0);
                }
                if (!Visible) { Show(); KeepOnTop(); }
                Draw(image, at.X, at.Y, (byte)(255 * there));
            }
        }
    }
}
