using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;

// Fast urPal's cursor turns into what's being done: an arrow goes and presses (a ring opens), a thin line types, a tile tumbles while
// nothing moves it (the model thinks, a page loads), and a tick says it's done. Nothing ever waits for it. The agents' cursors
// (cursors.py, Shifter) have the same shapes, times and sizes.
static class Shifter {
    const int Points = 72;
    const double Turns = 0.2, Rest = 1.0, Tumble = 0.62, Ring = 0.5, Dip = 0.28, TypesAtMost = 30;  // seconds
    public const double DoneStays = 1.6;
    const float Big = 1.12f, After = 33;
    public const float Before = 20;  // the room in its picture left of (above) its tip; After: right of (below) it
    static readonly float[] Shadow = { 5, 4.2f, 3.4f, 2.6f, 1.8f, 1, 0.2f };  // how far each layer of its soft shadow reaches
    static readonly Color Done = Color.FromArgb(0x1F, 0xA7, 0x9B);
    static readonly PointF[] Arrow = Spread(1.4, 1.4, 7.9, 19, 10.2, 10.2, 19, 7.9);
    static readonly PointF[] Line = Spread(-0.5, -9, 0.5, -9, 0.5, 9, -0.5, 9);
    static readonly PointF[] Tile = Spread(4.6, 4.6, 15.4, 4.6, 15.4, 15.4, 4.6, 15.4);
    static readonly PointF[] Tick = Spread(2.6, 10.2, 4, 8.8, 8.4, 13.2, 17.4, 3.4, 18.9, 4.7, 8.5, 16.2);

    static PointF[] shape = Arrow, points = Arrow, from = Arrow, to = Arrow;
    static double turned = 1;                       // 0..1: how far it has turned from one shape into the next
    static string act = "go", drawn = "";
    static DateTime since = DateTime.Now, began = DateTime.Now, tapped = DateTime.MinValue;
    static bool armed;                              // a press that shows once the cursor is there
    public static Bitmap Picture;

    // That many points, evenly along the outline through these corners: one shape can turn into another.
    static PointF[] Spread(params double[] corners) {
        int count = corners.Length / 2;
        double[] sides = new double[count];
        double whole = 0;
        for (int i = 0; i < count; i++) {
            int j = (i + 1) % count;
            double x = corners[j * 2] - corners[i * 2], y = corners[j * 2 + 1] - corners[i * 2 + 1];
            whole += sides[i] = Math.Sqrt(x * x + y * y);
        }
        PointF[] made = new PointF[Points];
        for (int n = 0; n < Points; n++) {
            double at = whole * n / Points;
            int side = 0;
            while (at > sides[side] && side < count - 1) at -= sides[side++];
            int end = (side + 1) % count;
            double part = at / sides[side];
            made[n] = new PointF((float)(corners[side * 2] + (corners[end * 2] - corners[side * 2]) * part),
                                 (float)(corners[side * 2 + 1] + (corners[end * 2 + 1] - corners[side * 2 + 1]) * part));
        }
        return made;
    }

    // The goal's points in the order that lets every point go the shortest way.
    static PointF[] Paired(PointF[] now, PointF[] goal) {
        int best = 0;
        double least = double.MaxValue;
        for (int turn = 0; turn < Points; turn++) {
            double far = 0;
            for (int n = 0; n < Points; n += 3) {
                PointF other = goal[(n + turn) % Points];
                double x = now[n].X - other.X, y = now[n].Y - other.Y;
                far += x * x + y * y;
            }
            if (far < least) { least = far; best = turn; }
        }
        PointF[] made = new PointF[Points];
        for (int n = 0; n < Points; n++) made[n] = goal[(n + best) % Points];
        return made;
    }

    static double Eased(double part) {
        part = Math.Min(1, Math.Max(0, part));
        return part < 0.5 ? 2 * part * part : 1 - (2 - 2 * part) * (2 - 2 * part) / 2;
    }

    // The next step: "go", "tap", "type" (until the next one), "typed" or "done". A press shows when the cursor is there (Next), or at
    // once when the step after it has come already.
    public static void Told(string what) {
        if (armed) tapped = DateTime.Now;
        act = what;
        since = DateTime.Now;
        armed = what == "tap";
    }

    // It went away: it comes back as an arrow.
    public static void Anew() { shape = points = from = to = Arrow; turned = 1; armed = false; drawn = ""; }

    static PointF[] Wanted(DateTime now) {
        double still = (now - since).TotalSeconds;
        if (act == "done") return Tick;
        if (still < (act == "type" ? TypesAtMost : act == "typed" ? Rest : 0)) return Line;
        return still >= Rest ? Tile : Arrow;
    }

    // One moment further; there: the cursor has reached its spot. True when it looks different: then Picture is new.
    public static bool Next(DateTime now, double dt, bool there, float scale, Color colour) {
        if (armed && there) { armed = false; tapped = now; }
        PointF[] want = Wanted(now);
        if (want != shape) {
            from = points;
            to = Paired(points, want);
            shape = want;
            turned = 0;
            began = now;
        }
        turned = Math.Min(1, turned + dt / Turns);
        double part = Eased(turned), turn = 0;
        if (want == Tile) {
            double rounds = (now - began).TotalSeconds / Tumble;
            turn = ((int)rounds % 4 + Eased((rounds - (int)rounds) * 1.5)) * Math.PI / 2 * part;
        }
        double pressed = (now - tapped).TotalSeconds / Dip, ring = (now - tapped).TotalSeconds / Ring;
        double dip = pressed >= 0 && pressed < 1 ? Math.Sin(pressed * Math.PI) : 0;
        if (ring < 0 || ring > 1) ring = 1;
        if (want == Tick) colour = Done;
        string look = string.Join(" ", Array.IndexOf(new[] { Arrow, Line, Tile, Tick }, want), turned, Math.Round(turn, 3), Math.Round(dip, 3), ring, scale, colour.ToArgb());
        if (look == drawn) return false;
        drawn = look;
        float cos = (float)Math.Cos(turn), sin = (float)Math.Sin(turn), much = (float)part;
        points = new PointF[Points];
        for (int n = 0; n < Points; n++) {
            float x = from[n].X + (to[n].X - from[n].X) * much - 10, y = from[n].Y + (to[n].Y - from[n].Y) * much - 10;
            points[n] = new PointF(10 + x * cos - y * sin, 10 + x * sin + y * cos);
        }
        Draw((float)dip, (float)ring, scale, colour);
        return true;
    }

    static void Draw(float dip, float ring, float scale, Color colour) {
        int size = (int)Math.Ceiling((Before + After) * scale);
        if (Picture == null || Picture.Width != size) {
            if (Picture != null) Picture.Dispose();
            Picture = new Bitmap(size, size, PixelFormat.Format32bppPArgb);
        }
        float k = scale * Big * (1 - dip * 0.16f), tip = Before * scale;
        PointF[] spots = new PointF[Points];
        for (int n = 0; n < Points; n++) spots[n] = new PointF(tip + points[n].X * k, tip + points[n].Y * k);
        using (Graphics g = Graphics.FromImage(Picture)) using (GraphicsPath path = new GraphicsPath()) {
            g.Clear(Color.Transparent);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            path.AddPolygon(spots);
            g.TranslateTransform(0, 2 * scale);
            foreach (float far in Shadow) Edge(g, path, Color.FromArgb(0x0D, 0, 0, 0), 6.4f * k + far * 2 * scale);
            g.ResetTransform();
            if (ring < 1) {
                float round = (2 + 15 * (1 - (1 - ring) * (1 - ring) * (1 - ring))) * scale;
                using (Pen pen = new Pen(Color.FromArgb((int)(255 * (1 - ring)), colour), 2.2f * (1 - ring * 0.6f) * scale)) g.DrawEllipse(pen, tip - round, tip - round, round * 2, round * 2);
            }
            Edge(g, path, Color.White, 6.4f * k);
            Edge(g, path, colour, 3 * k);
            using (SolidBrush fill = new SolidBrush(colour)) g.FillPath(fill, path);
        }
    }

    static void Edge(Graphics g, GraphicsPath path, Color colour, float width) {
        using (Pen pen = new Pen(colour, width)) { pen.LineJoin = LineJoin.Round; g.DrawPath(pen, path); }
    }
}
