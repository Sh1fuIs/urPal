// The koi water of Fast urPal's setup window (FastSetupUi.cs): the look of the app's pond (koi-pond.ts, Sunset), painted without
// a graphics card. The light is worked out for a small picture that's drawn larger; the koi are drawn in full.
// Built with the C# 5 compiler that comes with Windows, so no newer language features.
#if FAST
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

/// Light through slowly moving water, in a small picture. Still and a little darker behind the words.
class KoiWater : IDisposable {
    public const int Step = 6;                       // logical px of the window for each px of the picture
    const double SeeThrough = 0.92;                  // a little of the desktop shows
    static readonly double[] Left = { 1, .55, .28 }, Right = { 1, .40, .42 }, Light = { 1, .95, .86 }, Shade = { .97, .88, .88 };
    public readonly Bitmap Picture;
    readonly int wide, tall;
    readonly int[] dots;

    public KoiWater(int width, int height) {
        wide = width / Step + 1;
        tall = height / Step + 1;
        dots = new int[wide * tall];
        Picture = new Bitmap(wide, tall, PixelFormat.Format32bppPArgb);
    }

    public void Dispose() { Picture.Dispose(); }

    static double Hash(double x, double y) { double v = Math.Sin(x * 127.1 + y * 311.7) * 43758.5453; return v - Math.Floor(v); }
    static double Noise(double x, double y) {
        double ix = Math.Floor(x), iy = Math.Floor(y), fx = x - ix, fy = y - iy;
        fx = fx * fx * (3 - 2 * fx);
        fy = fy * fy * (3 - 2 * fy);
        double a = Hash(ix, iy), b = Hash(ix + 1, iy), c = Hash(ix, iy + 1), d = Hash(ix + 1, iy + 1);
        return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
    }
    static double Clamp(double v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

    /// words: where they are, in logical px.
    public void Paint(double flow, RectangleF words) {
        double t = flow * .26 + 23, cx = words.X + words.Width / 2, cy = words.Y + words.Height / 2;
        for (int y = 0; y < tall; y++) for (int x = 0; x < wide; x++) {
            double qx = x * Step, qy = y * Step, px = qx * .0142 % 6.28318 - 250, py = qy * .0142 % 6.28318 - 250, sx = px, sy = py, k = 1;
            for (int j = 0; j < 4; j++) {
                double m = t * (1 - 3.5 / (j + 1)), nx = px + Math.Cos(m - sx) + Math.Sin(m + sy), ny = py + Math.Sin(m - sy) + Math.Cos(m + sx);
                sx = nx;
                sy = ny;
                double u = px * .005 / Math.Sin(sx + m), v = py * .005 / Math.Cos(sy + m);
                k += 1 / Math.Sqrt(u * u + v * v);
            }
            double shine = Math.Pow(Math.Abs(1.17 - Math.Pow(k / 4, 1.4)), 8);
            double dx = (qx - cx) / (words.Width / 2 + 66), dy = (qy - cy) / (words.Height / 2 + 34), far = Clamp((Math.Sqrt(dx * dx + dy * dy) - .32) / .68);
            double still = 1 - far * far * (3 - 2 * far), across = Clamp((qx - 35) / 420 * .8 + qy / (tall * Step) * .3);
            double dim = .93 + .10 * Noise(qx * .02 + flow * .05, qy * .02 + flow * .05), lit = Math.Min(.5, shine * .42 * (1 - still * .8));
            if (double.IsNaN(lit)) lit = 0;
            int argb = (int)(255 * SeeThrough) << 24;
            for (int i = 0; i < 3; i++) {
                double c = (Left[i] + (Right[i] - Left[i]) * across) * dim;
                c += (Light[i] - c) * lit;
                c *= 1 + (Shade[i] - 1) * still;
                argb |= (int)(255 * SeeThrough * Clamp(c)) << (16 - 8 * i);
            }
            dots[y * wide + x] = argb;
        }
        var data = Picture.LockBits(new Rectangle(0, 0, wide, tall), ImageLockMode.WriteOnly, PixelFormat.Format32bppPArgb);
        for (int y = 0; y < tall; y++) Marshal.Copy(dots, y * wide, new IntPtr(data.Scan0.ToInt64() + y * data.Stride), wide);
        Picture.UnlockBits(data);
    }
}

/// One koi, as in the app's pond: twelve joints that follow the nose.
class Koi {
    const int Joints = 12;
    static readonly double[] Thick = { .42, .78, .97, 1, .98, .9, .78, .64, .5, .37, .26, .18 };  // from nose to tail
    readonly double length;
    readonly Color body, red;
    readonly double[] spots = new double[12];        // four of them: along, side, size
    readonly double[] jx = new double[Joints], jy = new double[Joints];
    double turn, beat;
    bool placed;

    public Koi(double length, Color body, Color red, int seed) {
        this.length = length;
        this.body = body;
        this.red = red;
        beat = seed * 3;
        for (int j = 0; j < 4; j++) {
            spots[j * 3] = .12 + j * .22 + Chance(seed * 9 + j) * .1;
            spots[j * 3 + 1] = (Chance(seed * 5 + j) - .5) * .9;
            spots[j * 3 + 2] = .35 + Chance(seed * 3 + j) * .55;
        }
    }

    static double Chance(int i) { double v = Math.Sin(i * 127.1) * 43758.5453; return v - Math.Floor(v); }

    /// Its nose goes here, the rest of it follows. seconds: since the last time.
    public void Swim(double x, double y, double seconds) {
        double gap = length / Joints, speed = placed && seconds > 0 ? Math.Sqrt((x - jx[0]) * (x - jx[0]) + (y - jy[0]) * (y - jy[0])) / seconds : 0;
        if (!placed) for (int j = 0; j < Joints; j++) { jx[j] = x - j * gap; jy[j] = y; }
        placed = true;
        beat += seconds * (3 + Math.Min(90, speed) * .13);
        jx[0] = x;
        jy[0] = y;
        for (int j = 1; j < Joints; j++) {
            double dx = jx[j] - jx[j - 1], dy = jy[j] - jy[j - 1], far = Math.Sqrt(dx * dx + dy * dy);
            if (far < .001) { dx = -1; dy = 0; far = 1; }
            jx[j] = jx[j - 1] + dx / far * gap;
            jy[j] = jy[j - 1] + dy / far * gap;
        }
        turn = Math.Atan2(jy[0] - jy[2], jx[0] - jx[2]);
    }

    /// A point on the body: joint j, side -1 (left) to 1 (right).
    PointF At(int j, double side) {
        int a = Math.Max(0, j - 1), b = Math.Min(Joints - 1, j + 1);
        double dx = jx[a] - jx[b], dy = jy[a] - jy[b], far = Math.Max(.001, Math.Sqrt(dx * dx + dy * dy));
        double off = Thick[j] * length * .098 * side + Math.Sin(beat - j * .55) * j * j * .022 * (length / 80);
        return new PointF((float)(jx[j] - dy / far * off), (float)(jy[j] + dx / far * off));
    }
    static PointF From(PointF root, double angle, double far) { return new PointF((float)(root.X + Math.Cos(angle) * far), (float)(root.Y + Math.Sin(angle) * far)); }

    static void Curve(GraphicsPath path, ref PointF at, PointF bend, PointF to) {
        path.AddBezier(at, new PointF(at.X + (bend.X - at.X) * 2 / 3, at.Y + (bend.Y - at.Y) * 2 / 3),
                       new PointF(to.X + (bend.X - to.X) * 2 / 3, to.Y + (bend.Y - to.Y) * 2 / 3), to);
        at = to;
    }

    GraphicsPath Body() {
        var edge = new PointF[Joints * 2];
        for (int j = 0; j < Joints; j++) { edge[j] = At(j, 1); edge[Joints * 2 - 1 - j] = At(j, -1); }
        PointF nose = From(new PointF((float)jx[0], (float)jy[0]), turn, length * .05), at = nose;
        var path = new GraphicsPath();
        for (int j = 0; j < edge.Length - 1; j++) Curve(path, ref at, edge[j], new PointF((edge[j].X + edge[j + 1].X) / 2, (edge[j].Y + edge[j + 1].Y) / 2));
        Curve(path, ref at, edge[edge.Length - 1], nose);
        path.CloseFigure();
        return path;
    }

    GraphicsPath Tail() {
        PointF end = At(11, 0), before = At(9, 0), at = At(10, 0);
        double a = Math.Atan2(end.Y - before.Y, end.X - before.X) + Math.Sin(beat - 6.4) * .35, reach = length * .27;
        var path = new GraphicsPath(FillMode.Winding);
        for (int side = -1; side <= 1; side += 2) {
            Curve(path, ref at, From(end, a + side * .75, reach * .5), From(end, a + side * .42, reach));
            Curve(path, ref at, From(end, a, reach * .62), From(end, a, reach * .5));
        }
        path.CloseFigure();
        return path;
    }

    GraphicsPath Fins() {
        var path = new GraphicsPath(FillMode.Winding);
        foreach (int j in new[] { 3, 7 }) for (int side = -1; side <= 1; side += 2) {
            PointF root = At(j, side * .85), at = root;
            double a = turn + Math.PI - side * (.9 + .25 * Math.Sin(beat * .7 + j)), reach = length * (j == 3 ? .17 : .09);
            path.StartFigure();
            Curve(path, ref at, From(root, a - side * .55, reach * .9), From(root, a, reach));
            Curve(path, ref at, From(root, a + side * .6, reach * .7), At(j + 1, side * .8));
            path.CloseFigure();
        }
        return path;
    }

    public void Draw(Graphics g) {
        float size = (float)(length / 80);
        using (var shape = Body()) using (var tail = Tail()) using (var fins = Fins()) {
            var was = g.Save();
            g.TranslateTransform(5 * size, 8 * size);                                       // its shadow on the ground
            using (var shadow = new SolidBrush(Color.FromArgb(44, 140, 35, 10))) { g.FillPath(shadow, shape); g.FillPath(shadow, tail); }
            g.Restore(was);
            using (var thin = new SolidBrush(Color.FromArgb(158, 255, 246, 232))) { g.FillPath(thin, fins); g.FillPath(thin, tail); }
            using (var fill = new SolidBrush(body)) g.FillPath(fill, shape);
            was = g.Save();
            g.SetClip(shape, CombineMode.Intersect);
            using (var fill = new SolidBrush(red)) for (int i = 0; i < 4; i++) {
                PointF at = At((int)Math.Round(spots[i * 3] * 11), spots[i * 3 + 1] * .7);
                float rx = (float)(length * .144 * spots[i * 3 + 2]), ry = (float)(length * .102 * spots[i * 3 + 2]);
                var inner = g.Save();
                g.TranslateTransform(at.X, at.Y);
                g.RotateTransform((float)((turn + spots[i * 3 + 1]) * 180 / Math.PI));
                g.FillEllipse(fill, -rx, -ry, rx * 2, ry * 2);
                g.Restore(inner);
            }
            g.Restore(was);
            using (var rim = new Pen(Color.FromArgb(70, 170, 50, 25), 1.2f * size)) g.DrawPath(rim, shape);
            using (var ink = new SolidBrush(Color.FromArgb(0x3D, 0x12, 0x0E))) for (int side = -1; side <= 1; side += 2) {
                PointF eye = At(1, side * .72);
                float r = (float)(length * .013) + .35f * size;
                g.FillEllipse(ink, eye.X - r, eye.Y - r, r * 2, r * 2);
            }
        }
    }
}
#endif
