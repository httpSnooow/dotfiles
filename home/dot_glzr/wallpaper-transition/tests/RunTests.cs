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

        // 4. CLI argument parsing
        TransitionOptions o = TransitionOptions.Parse(new[] { "--mode", "screen-fade", "--duration", "260", "--origin", "center", "--dry-run" });
        Assert(o.Mode == TransitionMode.ScreenFade, "Mode screen-fade parsed");
        Assert(o.DurationMs == 260, "Duration 260 parsed");
        Assert(o.Origin == TransitionOrigin.Center, "Origin center parsed");
        Assert(o.DryRun, "DryRun flag parsed");

        TransitionOptions sig = TransitionOptions.Parse(new[] { "--signal-reveal" });
        Assert(sig.Mode == TransitionMode.SignalReveal, "SignalReveal parsed");

        if (_failed > 0)
        {
            Console.Error.WriteLine("FAILED: " + _failed);
            return 1;
        }
        Console.WriteLine("GlazeWallpaperTransition tests passed (4 groups).");
        return 0;
    }
}
