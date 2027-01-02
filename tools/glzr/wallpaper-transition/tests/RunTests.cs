using System;
using System.Drawing;
using GlazeWallpaperTransition;

internal static class RunTests
{
    private static int _failed;

    private static void Assert(bool cond, string msg)
    {
        if (!cond)
        {
            Console.Error.WriteLine("FAIL: " + msg);
            _failed++;
        }
    }

    public static int Main()
    {
        // 1. Cubic Bezier bounds and monotonicity
        double e0 = TransitionMath.EvaluateCubicBezier(0.22, 1.0, 0.36, 1.0, 0.0);
        double eMid = TransitionMath.EvaluateCubicBezier(0.22, 1.0, 0.36, 1.0, 0.5);
        double e1 = TransitionMath.EvaluateCubicBezier(0.22, 1.0, 0.36, 1.0, 1.0);
        Assert(Math.Abs(e0) < 1e-6, "Bezier at 0 is 0");
        Assert(eMid > 0.7 && eMid < 1.0, "Ease-out Bezier at 0.5 is fast > 0.7");
        Assert(Math.Abs(e1 - 1.0) < 1e-6, "Bezier at 1 is 1");

        // 2. Aspect-fill cover crop math
        Rectangle rWide = TransitionMath.ComputeCoverCrop(3840, 1080, 1920, 1200);
        Assert(rWide.Height == 1200 && rWide.Width > 1920 && rWide.X < 0, "Ultrawide cropped horizontally");
        Rectangle rTall = TransitionMath.ComputeCoverCrop(1080, 1920, 1920, 1200);
        Assert(rTall.Width == 1920 && rTall.Height > 1200 && rTall.Y < 0, "Portrait cropped vertically");

        // 3. Grow geometry covers farthest corner
        float ox, oy, maxR;
        TransitionMath.ComputeGrowGeometry(1920, 1200, TransitionOrigin.TopRight, Point.Empty, out ox, out oy, out maxR);
        double distBL = Math.Sqrt(ox * ox + (1200 - oy) * (1200 - oy));
        Assert(maxR > distBL, "Max radius exceeds farthest corner distance");

        // 4. Multi-monitor radial reveal max radius spans second monitor farthest corner
        Rectangle[] dual = new Rectangle[] { new Rectangle(0, 0, 1920, 1200), new Rectangle(1920, 0, 1920, 1080) };
        float dualMax = TransitionMath.ComputeMultiMonitorMaxRadius(dual, 960f, 600f, 40f);
        double farCorner = Math.Sqrt(Math.Pow(3840 - 960, 2) + Math.Pow(1080 - 600, 2));
        Assert(dualMax > farCorner + 40.0, "Dual-monitor max radius exceeds farthest corner plus feather");

        // 5. CLI argument parsing (screen-fade, screen-reveal, accent, origin-xy, approve-windhawk, wintheme-native)
        TransitionOptions o = TransitionOptions.Parse(new[] { "--mode", "screen-fade", "--duration", "260", "--origin", "center", "--dry-run" });
        Assert(o.Mode == TransitionMode.ScreenFade, "Mode screen-fade parsed");
        Assert(o.DurationMs == 260, "Duration 260 parsed");
        Assert(o.Origin == TransitionOrigin.Center, "Origin center parsed");
        Assert(o.DryRun, "DryRun flag parsed");

        TransitionOptions rev = TransitionOptions.Parse(new[] { "--mode", "screen-reveal", "--accent", "#fe8019", "--feather", "48", "--origin-xy", "960,600", "--hold-timeout", "6000" });
        Assert(rev.Mode == TransitionMode.ScreenReveal, "Mode screen-reveal parsed");
        Assert(rev.AccentColor.R == 0xFE && rev.AccentColor.G == 0x80 && rev.AccentColor.B == 0x19, "Accent hex parsed");
        Assert(Math.Abs(rev.FeatherPx - 48f) < 0.01f, "Feather parsed");
        Assert(rev.HasExplicitOrigin && rev.OriginX == 960 && rev.OriginY == 600, "OriginXY parsed");
        Assert(rev.HoldTimeoutMs == 6000, "HoldTimeout 6000 parsed");

        TransitionOptions app = TransitionOptions.Parse(new[] { "--mode", "approve-windhawk", "--timeout", "15", "--poll", "20" });
        Assert(app.Mode == TransitionMode.ApproveWindhawk && app.TimeoutSeconds == 15 && app.PollMs == 20, "ApproveWindhawk parsed");

        TransitionOptions wt = TransitionOptions.Parse(new[] { "--mode", "wintheme-native", "--broadcast-timeout", "200", "--skip-wallpaper" });
        Assert(wt.Mode == TransitionMode.WinThemeNative && wt.BroadcastTimeoutMs == 200 && wt.SkipWallpaper, "WinThemeNative parsed");

        TransitionOptions sig = TransitionOptions.Parse(new[] { "--signal-reveal" });
        Assert(sig.Mode == TransitionMode.SignalReveal, "SignalReveal parsed");

        if (_failed > 0)
        {
            Console.Error.WriteLine("FAILED: " + _failed);
            return 1;
        }
        Console.WriteLine("GlazeWallpaperTransition tests passed (5 groups).");
        return 0;
    }
}
