using System;
using System.Drawing;

namespace GlazeWallpaperTransition
{
    public enum TransitionMode
    {
        Grow,
        Fade,
        ScreenFade,
        SignalReveal
    }

    public enum TransitionOrigin
    {
        TopRight,
        Center,
        BottomLeft,
        Cursor
    }

    public sealed class TransitionOptions
    {
        public TransitionMode Mode = TransitionMode.Grow;
        public TransitionOrigin Origin = TransitionOrigin.TopRight;
        public string OldImagePath = string.Empty;
        public string NewImagePath = string.Empty;
        public int DurationMs = 320;
        public int HoldTimeoutMs = 2200;
        public bool DryRun = false;

        public static TransitionOptions Parse(string[] args)
        {
            TransitionOptions o = new TransitionOptions();
            if (args == null) return o;
            for (int i = 0; i < args.Length; i++)
            {
                string a = (args[i] ?? string.Empty).Trim().ToLowerInvariant();
                if (a == "--mode" && i + 1 < args.Length)
                {
                    string v = (args[++i] ?? string.Empty).Trim().ToLowerInvariant();
                    if (v == "fade") o.Mode = TransitionMode.Fade;
                    else if (v == "screen-fade" || v == "palette") o.Mode = TransitionMode.ScreenFade;
                    else if (v == "signal-reveal" || v == "reveal") o.Mode = TransitionMode.SignalReveal;
                    else o.Mode = TransitionMode.Grow;
                }
                else if (a == "--signal-reveal")
                {
                    o.Mode = TransitionMode.SignalReveal;
                }
                else if (a == "--origin" && i + 1 < args.Length)
                {
                    string v = (args[++i] ?? string.Empty).Trim().ToLowerInvariant();
                    if (v == "center") o.Origin = TransitionOrigin.Center;
                    else if (v == "bottom-left") o.Origin = TransitionOrigin.BottomLeft;
                    else if (v == "cursor") o.Origin = TransitionOrigin.Cursor;
                    else o.Origin = TransitionOrigin.TopRight;
                }
                else if (a == "--old" && i + 1 < args.Length)
                {
                    o.OldImagePath = args[++i] ?? string.Empty;
                }
                else if (a == "--new" && i + 1 < args.Length)
                {
                    o.NewImagePath = args[++i] ?? string.Empty;
                }
                else if (a == "--duration" && i + 1 < args.Length)
                {
                    int ms;
                    if (int.TryParse(args[++i], out ms))
                        o.DurationMs = ClampInt(ms, 80, 1500);
                }
                else if (a == "--hold-timeout" && i + 1 < args.Length)
                {
                    int ms;
                    if (int.TryParse(args[++i], out ms))
                        o.HoldTimeoutMs = ClampInt(ms, 200, 8000);
                }
                else if (a == "--dry-run")
                {
                    o.DryRun = true;
                }
            }
            return o;
        }

        private static int ClampInt(int v, int lo, int hi)
        {
            if (v < lo) return lo;
            if (v > hi) return hi;
            return v;
        }
    }

    public static class TransitionMath
    {
        /// <summary>
        /// Evaluates a 1D Cubic Bezier curve (x1, y1, x2, y2) at normalized progress t in [0, 1].
        /// Default swww/Hyprland smooth ease-out: (0.22, 1.0, 0.36, 1.0).
        /// </summary>
        public static double EvaluateCubicBezier(double x1, double y1, double x2, double y2, double x)
        {
            if (x <= 0.0) return 0.0;
            if (x >= 1.0) return 1.0;

            double u = x;
            for (int i = 0; i < 6; i++)
            {
                double cx = SampleBezier(x1, x2, u) - x;
                double dx = SampleBezierDerivative(x1, x2, u);
                if (Math.Abs(dx) < 1e-6) break;
                u -= cx / dx;
                if (u < 0.0) u = 0.0;
                if (u > 1.0) u = 1.0;
            }
            return SampleBezier(y1, y2, u);
        }

        private static double SampleBezier(double p1, double p2, double t)
        {
            double inv = 1.0 - t;
            return 3.0 * inv * inv * t * p1 + 3.0 * inv * t * t * p2 + t * t * t;
        }

        private static double SampleBezierDerivative(double p1, double p2, double t)
        {
            double inv = 1.0 - t;
            return 3.0 * inv * inv * p1 + 6.0 * inv * t * (p2 - p1) + 3.0 * t * t * (1.0 - p2);
        }

        /// <summary>
        /// Computes cover (aspect-fill) destination rectangle so wallpaper matches Windows Fill mode cleanly.
        /// </summary>
        public static Rectangle ComputeCoverCrop(int srcW, int srcH, int dstW, int dstH)
        {
            if (srcW <= 0 || srcH <= 0 || dstW <= 0 || dstH <= 0)
                return new Rectangle(0, 0, Math.Max(1, dstW), Math.Max(1, dstH));

            double srcAspect = (double)srcW / srcH;
            double dstAspect = (double)dstW / dstH;
            int drawW, drawH;
            if (srcAspect > dstAspect)
            {
                drawH = dstH;
                drawW = (int)Math.Round(dstH * srcAspect);
            }
            else
            {
                drawW = dstW;
                drawH = (int)Math.Round(dstW / srcAspect);
            }
            int x = (dstW - drawW) / 2;
            int y = (dstH - drawH) / 2;
            return new Rectangle(x, y, drawW, drawH);
        }

        /// <summary>
        /// Computes origin coordinates and maximum radius needed to cover the full viewport rectangle.
        /// </summary>
        public static void ComputeGrowGeometry(
            int width,
            int height,
            TransitionOrigin origin,
            Point localCursor,
            out float ox,
            out float oy,
            out float maxRadius)
        {
            if (origin == TransitionOrigin.Center)
            {
                ox = width * 0.5f;
                oy = height * 0.5f;
            }
            else if (origin == TransitionOrigin.BottomLeft)
            {
                ox = width * 0.12f;
                oy = height * 0.88f;
            }
            else if (origin == TransitionOrigin.Cursor)
            {
                ox = Math.Max(0f, Math.Min(width, localCursor.X));
                oy = Math.Max(0f, Math.Min(height, localCursor.Y));
            }
            else // TopRight (aligns with Control Center / palette trigger corner)
            {
                ox = width * 0.88f;
                oy = height * 0.12f;
            }

            float d1 = Dist(ox, oy, 0f, 0f);
            float d2 = Dist(ox, oy, width, 0f);
            float d3 = Dist(ox, oy, 0f, height);
            float d4 = Dist(ox, oy, width, height);
            maxRadius = Math.Max(Math.Max(d1, d2), Math.Max(d3, d4)) + 4f;
        }

        private static float Dist(float x1, float y1, float x2, float y2)
        {
            float dx = x2 - x1;
            float dy = y2 - y1;
            return (float)Math.Sqrt(dx * dx + dy * dy);
        }
    }
}
