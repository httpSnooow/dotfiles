using System;
using GlazeIdleDaemon;

internal static class RunTests
{
    private static int _failed;

    private static void AssertEq<T>(T expected, T actual, string label)
    {
        if (!Equals(expected, actual))
        {
            Console.Error.WriteLine("FAIL [{0}]: expected={1}, actual={2}", label, expected, actual);
            _failed++;
        }
    }

    public static int Main()
    {
        IdleConfig cfg = IdleConfig.CreateDefault();
        AssertEq(240, cfg.DimTimeoutSec, "default dim 240s");
        AssertEq(420, cfg.LockTimeoutSec, "default lock 420s");
        AssertEq(540, cfg.DpmsOffTimeoutSec, "default dpms 540s");

        // Inhibit policy tests
        AssertEq(false, InhibitPolicy.ShouldInhibit(false, false, false, "Code", "main.py", cfg), "normal coding not inhibited");
        AssertEq(true, InhibitPolicy.ShouldInhibit(true, false, false, "Code", "main.py", cfg), "system busy inhibits");
        AssertEq(true, InhibitPolicy.ShouldInhibit(false, true, false, "Code", "main.py", cfg), "fullscreen inhibits");
        AssertEq(true, InhibitPolicy.ShouldInhibit(false, false, true, "Code", "main.py", cfg), "audio playback inhibits");
        AssertEq(true, InhibitPolicy.ShouldInhibit(false, false, false, "mpv", "video.mkv", cfg), "mpv inhibits");
        AssertEq(true, InhibitPolicy.ShouldInhibit(false, false, false, "zen", "Lofi Radio - YouTube", cfg), "YouTube inhibits");

        // State machine progression: Active -> Dim -> Lock -> DpmsOff -> Activity Restore
        IdleStateMachine sm = new IdleStateMachine();
        AssertEq(IdleAction.None, sm.Evaluate(100, false, cfg), "below dim -> None");
        AssertEq(IdleAction.None, sm.Evaluate(300, true, cfg), "inhibited above dim -> None");
        AssertEq(IdleAction.Dim, sm.Evaluate(250, false, cfg), "at 250s -> Dim");
        AssertEq(IdleStage.Dimmed, sm.Stage, "stage Dimmed");
        AssertEq(IdleAction.None, sm.Evaluate(300, false, cfg), "still dimmed at 300s -> None");
        AssertEq(IdleAction.Lock, sm.Evaluate(430, false, cfg), "at 430s -> Lock");
        AssertEq(IdleStage.Locked, sm.Stage, "stage Locked");
        AssertEq(IdleAction.DpmsOff, sm.Evaluate(550, false, cfg), "at 550s -> DpmsOff");
        AssertEq(IdleStage.DpmsOff, sm.Stage, "stage DpmsOff");
        AssertEq(IdleAction.RestoreBrightness, sm.Evaluate(1, false, cfg), "user activity restores brightness");
        AssertEq(IdleStage.Active, sm.Stage, "stage back to Active");

        // Audio starts while dimmed -> restores brightness
        AssertEq(IdleAction.Dim, sm.Evaluate(260, false, cfg), "re-dim");
        AssertEq(IdleAction.RestoreBrightness, sm.Evaluate(265, true, cfg), "inhibit while dimmed restores");
        AssertEq(IdleStage.Active, sm.Stage, "inhibit resets stage to Active");

        if (_failed > 0)
        {
            Console.Error.WriteLine("{0} test(s) failed.", _failed);
            return 1;
        }
        Console.WriteLine("OK: all GlazeIdleDaemon tests passed.");
        return 0;
    }
}
