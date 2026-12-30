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
        AssertEq(0, cfg.LockTimeoutSec, "default lock disabled (0s)");
        AssertEq(0, cfg.DpmsOffTimeoutSec, "default dpms disabled (0s)");

        // Dim overlay opacity & probe threshold math
        AssertEq(0.80, IdleDimMath.ComputeOverlayOpacity(20), "20% brightness -> 0.80 dark veil");
        AssertEq(0.50, IdleDimMath.ComputeOverlayOpacity(50), "50% brightness -> 0.50 dark veil");
        AssertEq(0.85, IdleDimMath.ComputeOverlayOpacity(5), "5% brightness clamped to 0.85 max veil");
        AssertEq(0.20, IdleDimMath.ComputeOverlayOpacity(80), "80% brightness -> 0.20 min veil");
        AssertEq(235, IdleDimMath.ComputeProbeThresholdSec(cfg), "probe threshold 5s before dim");

        // QUNS overlay self-inhibit guard
        AssertEq(true, InhibitPolicy.IsSystemBusyFromQuns(2, false), "QUNS_BUSY inhibits when overlay inactive");
        AssertEq(false, InhibitPolicy.IsSystemBusyFromQuns(2, true), "QUNS_BUSY ignored when dim overlay active");
        AssertEq(true, InhibitPolicy.IsSystemBusyFromQuns(3, true), "QUNS_RUNNING_D3D_FULL_SCREEN still inhibits when overlay active");
        AssertEq(true, InhibitPolicy.IsSystemBusyFromQuns(4, true), "QUNS_PRESENTATION_MODE still inhibits when overlay active");
        AssertEq(false, InhibitPolicy.IsSystemBusyFromQuns(5, false), "QUNS_ACCEPTS_NOTIFICATIONS does not inhibit");

        // Default dim-only progression: never locks or triggers DPMS off
        IdleStateMachine dimOnly = new IdleStateMachine();
        AssertEq(IdleAction.None, dimOnly.Evaluate(100, false, cfg), "dim-only below dim -> None");
        AssertEq(IdleAction.Dim, dimOnly.Evaluate(250, false, cfg), "dim-only at 250s -> Dim");
        AssertEq(IdleStage.Dimmed, dimOnly.Stage, "dim-only stage Dimmed");
        AssertEq(true, dimOnly.BrightnessDimmed, "dim-only BrightnessDimmed true");
        AssertEq(IdleAction.None, dimOnly.Evaluate(430, false, cfg), "dim-only at 430s -> never Lock");
        AssertEq(IdleStage.Dimmed, dimOnly.Stage, "dim-only stays Dimmed at 430s");
        AssertEq(IdleAction.None, dimOnly.Evaluate(900, false, cfg), "dim-only at 900s -> never DpmsOff");
        AssertEq(IdleStage.Dimmed, dimOnly.Stage, "dim-only stays Dimmed at 900s");
        AssertEq(IdleAction.RestoreBrightness, dimOnly.Evaluate(1, false, cfg), "dim-only activity restores brightness");
        AssertEq(IdleStage.Active, dimOnly.Stage, "dim-only returns to Active");

        // Explicit full-stage config for state machine coverage
        IdleConfig fullCfg = IdleConfig.CreateDefault();
        fullCfg.LockTimeoutSec = 420;
        fullCfg.DpmsOffTimeoutSec = 540;
        IdleConfig noDimCfg = IdleConfig.CreateDefault();
        noDimCfg.DimTimeoutSec = 0;
        noDimCfg.LockTimeoutSec = 420;
        noDimCfg.DpmsOffTimeoutSec = 540;
        AssertEq(415, IdleDimMath.ComputeProbeThresholdSec(noDimCfg), "probe threshold falls back to lock when dim=0");

        // Inhibit policy + reasons
        AssertEq(false, InhibitPolicy.ShouldInhibit(false, false, false, "Code", "main.py", cfg), "normal coding not inhibited");
        AssertEq("", InhibitPolicy.GetInhibitReason(false, false, false, "Code", "main.py", cfg), "normal coding empty reason");
        AssertEq(true, InhibitPolicy.ShouldInhibit(true, false, false, "Code", "main.py", cfg), "system busy inhibits");
        AssertEq("system-busy", InhibitPolicy.GetInhibitReason(true, false, false, "Code", "main.py", cfg), "system-busy reason");
        AssertEq("fullscreen", InhibitPolicy.GetInhibitReason(false, true, false, "Code", "main.py", cfg), "fullscreen reason");
        AssertEq("audio", InhibitPolicy.GetInhibitReason(false, false, true, "Code", "main.py", cfg), "audio reason");
        AssertEq("process:mpv", InhibitPolicy.GetInhibitReason(false, false, false, "mpv", "video.mkv", cfg), "process reason");
        AssertEq("title:YouTube", InhibitPolicy.GetInhibitReason(false, false, false, "zen", "Lofi Radio - YouTube", cfg), "title reason");

        // State machine progression when lock/dpms explicitly enabled: Active -> Dim -> Lock -> DpmsOff -> Activity Restore
        IdleStateMachine sm = new IdleStateMachine();
        AssertEq(IdleAction.None, sm.Evaluate(100, false, fullCfg), "below dim -> None");
        AssertEq(IdleAction.None, sm.Evaluate(300, true, fullCfg), "inhibited above dim -> None");
        AssertEq(IdleAction.Dim, sm.Evaluate(250, false, fullCfg), "at 250s -> Dim");
        AssertEq(IdleStage.Dimmed, sm.Stage, "stage Dimmed");
        AssertEq(true, sm.BrightnessDimmed, "BrightnessDimmed true after Dim");
        AssertEq(IdleAction.None, sm.Evaluate(300, false, fullCfg), "still dimmed at 300s -> None");
        AssertEq(IdleAction.Lock, sm.Evaluate(430, false, fullCfg), "at 430s -> Lock");
        AssertEq(IdleStage.Locked, sm.Stage, "stage Locked");
        AssertEq(false, sm.BrightnessDimmed, "BrightnessDimmed cleared on Lock");
        // Audio notification while Locked must NOT reset stage back to Active or re-trigger Lock
        AssertEq(IdleAction.None, sm.Evaluate(440, true, fullCfg), "inhibit while Locked -> None");
        AssertEq(IdleStage.Locked, sm.Stage, "stage stays Locked on inhibit");
        AssertEq(IdleAction.None, sm.Evaluate(445, false, fullCfg), "inhibit cleared while Locked -> does not re-lock");
        AssertEq(IdleAction.DpmsOff, sm.Evaluate(550, false, fullCfg), "at 550s -> DpmsOff");
        AssertEq(IdleStage.DpmsOff, sm.Stage, "stage DpmsOff");
        AssertEq(IdleAction.None, sm.Evaluate(1, false, fullCfg), "activity after Lock/DpmsOff resets without redundant restore");
        AssertEq(IdleStage.Active, sm.Stage, "stage back to Active");

        // Activity while dimmed restores brightness
        AssertEq(IdleAction.Dim, sm.Evaluate(250, false, fullCfg), "dim again");
        AssertEq(IdleAction.RestoreBrightness, sm.Evaluate(1, false, fullCfg), "user activity restores brightness");
        AssertEq(IdleStage.Active, sm.Stage, "stage back to Active after undim");

        // Audio starts while dimmed -> restores brightness
        AssertEq(IdleAction.Dim, sm.Evaluate(260, false, fullCfg), "re-dim");
        AssertEq(IdleAction.RestoreBrightness, sm.Evaluate(265, true, fullCfg), "inhibit while dimmed restores");
        AssertEq(IdleStage.Active, sm.Stage, "inhibit resets stage to Active");

        // External lock (Win+L) prevents Dim/re-Lock and allows DPMS off at dpmsTimeoutSec
        IdleStateMachine ext = new IdleStateMachine();
        ext.NotifySessionLocked();
        AssertEq(IdleStage.Locked, ext.Stage, "external lock sets stage Locked");
        AssertEq(IdleAction.None, ext.Evaluate(5, false, fullCfg, true), "locked at 5s stays Locked");
        AssertEq(IdleStage.Locked, ext.Stage, "locked at 5s does not reset to Active");
        AssertEq(IdleAction.None, ext.Evaluate(250, false, fullCfg, true), "locked at 250s does not Dim");
        AssertEq(IdleAction.None, ext.Evaluate(430, false, fullCfg, true), "locked at 430s does not re-Lock");
        AssertEq(IdleAction.DpmsOff, ext.Evaluate(545, false, fullCfg, true), "locked at 545s triggers DpmsOff");
        AssertEq(IdleStage.DpmsOff, ext.Stage, "locked stage DpmsOff");
        AssertEq(IdleAction.None, ext.Evaluate(2, false, fullCfg, true), "key tap on lock screen wakes DpmsOff back to Locked");
        AssertEq(IdleStage.Locked, ext.Stage, "stage returns to Locked when lock screen woken");
        AssertEq(IdleAction.DpmsOff, ext.Evaluate(545, false, fullCfg, true), "can trigger DpmsOff again after lock screen idle");
        ext.Reset();
        AssertEq(IdleStage.Active, ext.Stage, "unlock resets stage to Active");

        if (_failed > 0)
        {
            Console.Error.WriteLine("{0} test(s) failed.", _failed);
            return 1;
        }
        Console.WriteLine("OK: all GlazeIdleDaemon tests passed.");
        return 0;
    }
}
