using System;
using System.Collections.Generic;
using System.Threading;
using GlazeDaemon;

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
        // 1. Options parsing
        AssertEq(9, DaemonOptions.AllModules.Length, "all modules count");
        DaemonOptions def = DaemonOptions.Parse(new string[0], @"C:\glzr");
        AssertEq(false, def.StopOnly, "default stop");
        AssertEq(false, def.StatusOnly, "default status");
        AssertEq(true, def.IsModuleEnabled("osd"), "default osd enabled");
        AssertEq(true, def.IsModuleEnabled("focus-trail"), "default focus-trail enabled");
        AssertEq(true, def.IsModuleEnabled("workspace-overview"), "default workspace-overview enabled");

        DaemonOptions only = DaemonOptions.Parse(new[] { "--only=osd,focus-trail", "--glzr-dir=D:\\x" }, @"C:\glzr");
        AssertEq(@"D:\x", only.GlzrRoot, "glzr-dir override");
        AssertEq(true, only.IsModuleEnabled("osd"), "only osd");
        AssertEq(true, only.IsModuleEnabled("focus-trail"), "only focus-trail");
        AssertEq(false, only.IsModuleEnabled("auto-tiling"), "only excludes auto-tiling");

        DaemonOptions excl = DaemonOptions.Parse(new[] { "--exclude", "window-animations", "--stop" }, @"C:\glzr");
        AssertEq(true, excl.StopOnly, "stop flag");
        AssertEq(false, excl.IsModuleEnabled("window-animations"), "excluded winanim");
        AssertEq(true, excl.IsModuleEnabled("scratchpad"), "non-excluded scratchpad");

        // 2. Supervisor crash recovery + clean cancellation
        int crashCount = 0;
        ManualResetEventSlim recoveredEvt = new ManualResetEventSlim(false);
        ManualResetEventSlim steadyEvt = new ManualResetEventSlim(false);
        List<string> logs = new List<string>();

        List<ModuleSpec> specs = new List<ModuleSpec>
        {
            new ModuleSpec("flaky", delegate(CancellationToken ct)
            {
                int n = Interlocked.Increment(ref crashCount);
                if (n == 1)
                    throw new InvalidOperationException("simulated transient failure");
                recoveredEvt.Set();
                ct.WaitHandle.WaitOne();
            }),
            new ModuleSpec("steady", delegate(CancellationToken ct)
            {
                steadyEvt.Set();
                ct.WaitHandle.WaitOne();
            })
        };

        using (ModuleSupervisor sup = new ModuleSupervisor(specs, msg => { lock (logs) { logs.Add(msg); } }, null, 20, 80))
        {
            sup.Start();
            AssertEq(true, steadyEvt.Wait(2000), "steady started");
            AssertEq(true, recoveredEvt.Wait(2000), "flaky recovered after crash");

            Dictionary<string, ModuleRuntimeState> snap = sup.SnapshotStates();
            AssertEq("running", snap["steady"].Status, "steady running");
            AssertEq("running", snap["flaky"].Status, "flaky running after restart");
            AssertEq(1, snap["flaky"].Restarts, "flaky restart count");

            sup.Stop(2000);
            Dictionary<string, ModuleRuntimeState> stopped = sup.SnapshotStates();
            AssertEq("stopped", stopped["steady"].Status, "steady stopped");
            AssertEq("stopped", stopped["flaky"].Status, "flaky stopped");
        }

        if (_failed > 0)
        {
            Console.Error.WriteLine("{0} test(s) failed.", _failed);
            return 1;
        }
        Console.WriteLine("OK: all GlazeDaemon tests passed.");
        return 0;
    }
}
