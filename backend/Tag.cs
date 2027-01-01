using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;

// The words at Fast urPal's cursor: what it's doing ("Clicking Bold"), on a small dark tag that goes along with it. New words come up from
// below while the last ones go up. A step at a spot is told for a moment, then the tag goes (urPal is thinking); what goes on, a wait, stays
// until the next thing. Nothing ever waits for it. The agents' cursors (cursors.py, Tag) have the same one, with the same times and sizes.
static class Tag {
    const double Delay = 0.08, Slide = 0.34, Up = 0.22, Widen = 0.35, FadeIn = 0.14, FadeOut = 0.28, Stays = 2.6, GoesOn = 30;  // seconds
    const float Letter = 12, Pad = 10, Most = 260, Way = 15;  // Most: as wide as it gets; Way: how far the words slide
    // Its height; where it is from the cursor's tip (Left: on the other side, where the screen ends; Above: where it ends below); the room it leaves to the edge.
    public const float High = 24, Right = 20, Below = 24, Left = 12, Above = 6, Edge = 10;
    static readonly Color Dark = Color.FromArgb(0x07, 0x07, 0x08), Rim = Color.FromArgb(0x17, 0xFF, 0xFF, 0xFF);

    static string told = "", words = "", was = "", drawn = "";
    static float from, to, wasThere;               // the width it came from and goes to; how much of the last words was there when new ones came
    static DateTime since = DateTime.MinValue, until = DateTime.MinValue;
    public static float Seen, Wide;                // 0 gone .. 1 fully there; its width now, in pixels
    public static Bitmap Picture;

    static Font Face(float scale) { return new Font("Segoe UI Semibold", Letter * scale, FontStyle.Regular, GraphicsUnit.Pixel); }

    static double Eased(double part) {
        part = 1 - Math.Min(1, Math.Max(0, part));
        return 1 - part * part * part;
    }

    // What it's doing now; until the next thing, unless it's over with one act (Acted).
    public static void Told(string text, float scale) {
        text = string.Join(" ", text.Split(new[] { ' ', '\r', '\n', '\t' }, StringSplitOptions.RemoveEmptyEntries));
        if (text.Length == 0) return;
        DateTime now = DateTime.Now;
        until = now.AddSeconds(GoesOn);
        if (text == told && Seen > 0) return;
        told = text;
        float wide;
        string line = Fit(text, scale, out wide);
        if (Seen <= 0) { was = ""; from = wide; since = DateTime.MinValue; }
        else if ((now - since).TotalSeconds > Delay) { was = words; wasThere = (float)Eased(((now - since).TotalSeconds - Delay) / Slide); from = Wide; since = now; }
        // else: the last words hadn't come up yet, the same step told twice. These take their place.
        words = line;
        to = wide;
    }

    // That was one act at a spot: its words stay long enough to read them.
    public static void Acted() { until = DateTime.Now.AddSeconds(Stays); }

    public static void Over() { until = DateTime.MinValue; }

    // The cursor is gone, and this with it.
    public static void Anew() { Over(); Seen = 0; }

    // On one line, cut where it gets too long.
    static string Fit(string text, float scale, out float wide) {
        using (Font font = Face(scale)) using (Bitmap probe = new Bitmap(1, 1)) using (Graphics g = Graphics.FromImage(probe)) {
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            float room = (Most - Pad * 2) * scale;
            List<string> lines = Buddy.Lines(g, font, text, room);
            string line = lines[0];
            if (lines.Count > 1) {
                while (line.Length > 1 && Buddy.Wide(g, font, line + "\u2026") > room) line = line.Substring(0, line.Length - 1);
                line = line.TrimEnd(' ', ',', '.', ';', ':') + "\u2026";
            }
            wide = (float)Math.Ceiling(Buddy.Wide(g, font, line) + Pad * 2 * scale);
            return line;
        }
    }

    // One moment further. True when it looks different: then Picture is new.
    public static bool Next(DateTime now, double dt, float scale) {
        Seen = (float)Math.Max(0, Math.Min(1, Seen + (now < until ? dt / FadeIn : -dt / FadeOut)));
        if (Seen <= 0) return false;
        double t = Math.Min(1, (now - since).TotalSeconds);
        Wide = from + (to - from) * (float)Eased(t / Widen);
        string look = string.Join("|", words, was, Math.Min(t, Delay + Slide), Wide, scale);
        if (look == drawn) return false;
        drawn = look;
        Draw(t, scale);
        return true;
    }

    static void Draw(double t, float scale) {
        int width = (int)Math.Ceiling(Most * scale) + 2, height = (int)Math.Ceiling(High * scale) + 2;
        if (Picture == null || Picture.Width != width) {
            if (Picture != null) Picture.Dispose();
            Picture = new Bitmap(width, height, PixelFormat.Format32bppPArgb);
        }
        RectangleF box = new RectangleF(1, 1, Wide - 1, High * scale - 1);
        using (Graphics g = Graphics.FromImage(Picture)) using (Font font = Face(scale)) using (GraphicsPath path = Buddy.Stadium(box)) using (SolidBrush fill = new SolidBrush(Dark)) using (Pen rim = new Pen(Rim, scale)) {
            g.Clear(Color.Transparent);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            g.FillPath(fill, path);
            g.DrawPath(rim, path);
            g.SetClip(RectangleF.Inflate(box, -5 * scale, -1));
            float middle = box.Top + (box.Height - font.GetHeight(g)) / 2 - font.Size * 0.06f;  // its letters stand a little low in their line
            if (was.Length > 0 && t < Up) Line(g, font, was, middle - Way * scale * (float)Eased(t / Up), wasThere * (1 - t / Up), scale);
            double come = Eased((t - Delay) / Slide);
            Line(g, font, words, middle + Way * scale * (float)(1 - come), come, scale);
        }
    }

    // At whole pixels, so no letter changes its shape on the way.
    static void Line(Graphics g, Font font, string text, float y, double much, float scale) {
        using (SolidBrush ink = new SolidBrush(Color.FromArgb((int)(255 * Math.Min(1, Math.Max(0, much))), 255, 255, 255)))
            g.DrawString(text, font, ink, (float)Math.Round(Pad * scale) + 1, (float)Math.Round(y), StringFormat.GenericTypographic);
    }
}
