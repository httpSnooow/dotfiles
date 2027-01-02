using System;
using System.Drawing;
using System.Globalization;

namespace GlazeWallpaperTransition
{
    public enum TransitionMode
    {
        Grow,
        Fade,
        ScreenFade,
        ScreenReveal,
        SignalReveal,
        ApproveWindhawk,
        WinThemeNative
    }

    public enum TransitionOrigin
    {
        TopRight,
        Center,
        BottomLeft,
        Cursor,
        Explicit
    }

    public sealed class TransitionOptions
    {
        public TransitionMode Mode = TransitionMode.Grow;
        public TransitionOrigin Origin = TransitionOrigin.TopRight;
        public string OldImagePath = string.Empty;
        public string NewImagePath = string.Empty;
        public int DurationMs = 320;
        public int HoldTimeoutMs = 2200;
        public float FeatherPx = 40f;
        public Color AccentColor = Color.FromArgb(0xBE, 0xA3, 0xC7);
        public bool HasExplicitOrigin = false;
        public int OriginX = 0;
        public int OriginY = 0;
        public bool DryRun = false;

        // ApproveWindhawk options
        public int TimeoutSeconds = 20;
        public int PollMs = 20;
        public int MaxApprovalsPerKey = 1;
        public string StateDir = string.Empty;
        public string MutexName = "Local\\ChezmoiWindhawkPromptApprover_Lock";

        // WinThemeNative options
        public string ConfigPath = string.Empty;
        public string VisualStylePath = string.Empty;
        public string WallpaperPath = string.Empty;
        public int BroadcastTimeoutMs = 250;
        public bool SkipVisualStyle = false;
        public bool SkipWallpaper = false;
        public bool ApplyCursors = false;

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
                    else if (v == "screen-reveal" || v == "hyprland" || v == "radial" || v == "circular-reveal") o.Mode = TransitionMode.ScreenReveal;
                    else if (v == "signal-reveal" || v == "reveal") o.Mode = TransitionMode.SignalReveal;
                    else if (v == "approve-windhawk") o.Mode = TransitionMode.ApproveWindhawk;
                    else if (v == "wintheme-native") o.Mode = TransitionMode.WinThemeNative;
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
                else if (a == "--origin-xy" && i + 1 < args.Length)
                {
                    string raw = args[++i] ?? string.Empty;
                    string[] parts = raw.Split(',');
                    int ox, oy;
                    if (parts.Length == 2 && int.TryParse(parts[0].Trim(), out ox) && int.TryParse(parts[1].Trim(), out oy))
                    {
                        o.HasExplicitOrigin = true;
                        o.Origin = TransitionOrigin.Explicit;
                        o.OriginX = ox;
                        o.OriginY = oy;
                    }
                }
                else if (a == "--accent" && i + 1 < args.Length)
                {
                    Color parsed;
                    if (TryParseHexColor(args[++i], out parsed))
                        o.AccentColor = parsed;
                }
                else if (a == "--feather" && i + 1 < args.Length)
                {
                    int px;
                    if (int.TryParse(args[++i], out px))
                        o.FeatherPx = ClampInt(px, 4, 160);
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
                        o.HoldTimeoutMs = ClampInt(ms, 200, 12000);
                }
                else if (a == "--timeout" && i + 1 < args.Length)
                {
                    int sec;
                    if (int.TryParse(args[++i], out sec))
                        o.TimeoutSeconds = ClampInt(sec, 1, 120);
                }
                else if (a == "--poll" && i + 1 < args.Length)
                {
                    int ms;
                    if (int.TryParse(args[++i], out ms))
                        o.PollMs = ClampInt(ms, 10, 500);
                }
                else if (a == "--max-per-key" && i + 1 < args.Length)
                {
                    int n;
                    if (int.TryParse(args[++i], out n))
                        o.MaxApprovalsPerKey = ClampInt(n, 1, 10);
                }
                else if (a == "--state-dir" && i + 1 < args.Length)
                {
                    o.StateDir = args[++i] ?? string.Empty;
                }
                else if (a == "--mutex" && i + 1 < args.Length)
                {
                    o.MutexName = args[++i] ?? string.Empty;
                }
                else if (a == "--config" && i + 1 < args.Length)
                {
                    o.ConfigPath = args[++i] ?? string.Empty;
                }
                else if (a == "--visual-style" && i + 1 < args.Length)
                {
                    o.VisualStylePath = args[++i] ?? string.Empty;
                }
                else if (a == "--wallpaper" && i + 1 < args.Length)
                {
                    o.WallpaperPath = args[++i] ?? string.Empty;
                }
                else if (a == "--broadcast-timeout" && i + 1 < args.Length)
                {
                    int ms;
                    if (int.TryParse(args[++i], out ms))
                        o.BroadcastTimeoutMs = ClampInt(ms, 50, 2000);
                }
                else if (a == "--skip-visual-style")
                {
                    o.SkipVisualStyle = true;
                }
                else if (a == "--skip-wallpaper")
                {
                    o.SkipWallpaper = true;
                }
                else if (a == "--apply-cursors")
                {
                    o.ApplyCursors = true;
                }
                else if (a == "--dry-run")
                {
                    o.DryRun = true;
                }
            }
            return o;
        }

        public static bool TryParseHexColor(string raw, out Color color)
        {
            color = Color.Empty;
            if (string.IsNullOrWhiteSpace(raw)) return false;
            string s = raw.Trim();
            if (s.StartsWith("#")) s = s.Substring(1);
            if (s.Length != 6) return false;
            int rgb;
            if (!int.TryParse(s, NumberStyles.HexNumber, CultureInfo.InvariantCulture, out rgb))
                return false;
            color = Color.FromArgb(255, (rgb >> 16) & 0xFF, (rgb >> 8) & 0xFF, rgb & 0xFF);
            return true;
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
            else if (origin == TransitionOrigin.Cursor || origin == TransitionOrigin.Explicit)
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

        /// <summary>
        /// Computes the maximum radial distance from a virtual-desktop origin to the farthest corner
        /// across all monitor rectangles, ensuring a unified multi-monitor circular wave finishes cleanly.
        /// </summary>
        public static float ComputeMultiMonitorMaxRadius(Rectangle[] monitors, float originX, float originY, float featherPx)
        {
            float maxR = 0f;
            if (monitors == null || monitors.Length == 0) return 100f;
            for (int i = 0; i < monitors.Length; i++)
            {
                Rectangle r = monitors[i];
                float d1 = Dist(originX, originY, r.Left, r.Top);
                float d2 = Dist(originX, originY, r.Right, r.Top);
                float d3 = Dist(originX, originY, r.Left, r.Bottom);
                float d4 = Dist(originX, originY, r.Right, r.Bottom);
                float m = Math.Max(Math.Max(d1, d2), Math.Max(d3, d4));
                if (m > maxR) maxR = m;
            }
            return maxR + Math.Max(4f, featherPx) + 8f;
        }

        private static float Dist(float x1, float y1, float x2, float y2)
        {
            float dx = x2 - x1;
            float dy = y2 - y1;
            return (float)Math.Sqrt(dx * dx + dy * dy);
        }
    }
}
