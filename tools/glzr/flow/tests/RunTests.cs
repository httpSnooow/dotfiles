using System;
using System.Collections.Generic;
using GlazeFlow;

internal static class RunTests
{
    private static void Assert(bool cond, string msg)
    {
        if (!cond) throw new Exception("FAIL: " + msg);
    }

    public static int Main()
    {
        TestParseMonitorsJson();
        TestFocusOrSpawn();
        TestDeepWorkToggle();
        TestPlanScene();
        TestQuickCaptureFormat();
        TestBuildSpawnStartInfo();
        Console.WriteLine("All GlazeFlow C# unit tests passed!");
        return 0;
    }

    private static void TestParseMonitorsJson()
    {
        string sample = @"{
          ""data"": {
            ""monitors"": [
              {
                ""type"": ""monitor"",
                ""children"": [
                  {
                    ""type"": ""workspace"",
                    ""name"": ""6"",
                    ""children"": [
                      { ""type"": ""window"", ""id"": ""w-zen"", ""processName"": ""zen"", ""hasFocus"": false }
                    ]
                  },
                  {
                    ""type"": ""workspace"",
                    ""name"": ""7"",
                    ""children"": [
                      {
                        ""type"": ""split"",
                        ""children"": [
                          { ""type"": ""window"", ""id"": ""w-disc"", ""processName"": ""Discord"", ""hasFocus"": true }
                        ]
                      }
                    ]
                  }
                ]
              }
            ]
          }
        }";
        List<FlowWindow> wins = FlowEngine.ParseWindowsFromMonitorsJson(sample);
        Assert(wins.Count == 2, "expected 2 windows");
        Assert(wins[0].Id == "w-zen" && wins[0].WorkspaceName == "6", "zen parsed");
        Assert(wins[1].Id == "w-disc" && wins[1].WorkspaceName == "7" && wins[1].HasFocus, "nested discord parsed");
    }

    private static void TestFocusOrSpawn()
    {
        List<FlowWindow> wins = new List<FlowWindow>
        {
            new FlowWindow { Id = "c1", ProcessName = "Code", WorkspaceName = "1", HasFocus = false },
            new FlowWindow { Id = "c2", ProcessName = "Antigravity", WorkspaceName = "2", HasFocus = false }
        };

        // 1. None focused -> focus first match
        FocusOrSpawnPlan p1 = FlowEngine.PlanFocusOrSpawn(wins, new[] { "Code", "Antigravity" });
        Assert(!p1.ShouldSpawn && p1.FocusContainerId == "c1", "focus first match");

        // 2. First focused -> cycle to second
        wins[0].HasFocus = true;
        FocusOrSpawnPlan p2 = FlowEngine.PlanFocusOrSpawn(wins, new[] { "Code", "Antigravity" });
        Assert(!p2.ShouldSpawn && p2.FocusContainerId == "c2", "cycle to second match");

        // 3. Missing -> spawn
        FocusOrSpawnPlan p3 = FlowEngine.PlanFocusOrSpawn(wins, new[] { "zen" });
        Assert(p3.ShouldSpawn && p3.FocusContainerId == null, "spawn when missing");
    }

    private static void TestDeepWorkToggle()
    {
        List<FlowWindow> wins = new List<FlowWindow>
        {
            new FlowWindow { Id = "w-zen", ProcessName = "zen", WorkspaceName = "6", HasFocus = false },
            new FlowWindow { Id = "w-disc", ProcessName = "Discord", WorkspaceName = "7", HasFocus = false }
        };

        // Turn ON
        DeepWorkPlan onPlan = FlowEngine.PlanDeepWorkToggle(wins, new DeepWorkState(), FlowEngine.DndUnrestricted);
        Assert(onPlan.NextActive, "active ON");
        Assert(onPlan.NextState.PomodoroMinutes == 25 && !string.IsNullOrEmpty(onPlan.NextState.PomodoroEndUtc), "deep work starts 25m pomodoro");
        Assert(onPlan.TargetDndProfile == FlowEngine.DndPriorityOnly, "DND PriorityOnly");
        Assert(onPlan.Commands.Count == 1 && onPlan.Commands[0] == "command move --container-id w-disc --workspace S", "stash Discord to S");
        Assert(onPlan.NextState.Stashed.Count == 1 && onPlan.NextState.Stashed[0].Workspace == "7", "remember WS 7");

        // Turn OFF
        wins[1].WorkspaceName = "S";
        DeepWorkPlan offPlan = FlowEngine.PlanDeepWorkToggle(wins, onPlan.NextState, FlowEngine.DndPriorityOnly);
        Assert(!offPlan.NextActive, "active OFF");
        Assert(offPlan.TargetDndProfile == FlowEngine.DndUnrestricted, "restore DND Unrestricted");
        Assert(offPlan.Commands.Count == 1 && offPlan.Commands[0] == "command move --container-id w-disc --workspace 7", "restore Discord to WS 7");
    }

    private static void TestPlanScene()
    {
        SceneDef scene = new SceneDef
        {
            Name = "dev",
            FocusWorkspace = "1",
            EnableDeepWork = false,
            Slots = new List<SceneSlot>
            {
                new SceneSlot { Target = "term", Workspace = "1", SpawnIfMissing = true },
                new SceneSlot { Target = "code", Workspace = "2", SpawnIfMissing = true },
                new SceneSlot { Target = "zen",  Workspace = "3", SpawnIfMissing = false }
            }
        };
        List<FlowWindow> wins = new List<FlowWindow>
        {
            new FlowWindow { Id = "w-term", ProcessName = "wezterm-gui", WorkspaceName = "4", HasFocus = true }
        };
        Dictionary<string, string[]> map = new Dictionary<string, string[]>(StringComparer.OrdinalIgnoreCase)
        {
            { "term", new[] { "wezterm-gui" } },
            { "code", new[] { "Code", "Antigravity" } },
            { "zen",  new[] { "zen" } }
        };
        ScenePlan plan = FlowEngine.PlanScene(scene, wins, map);
        Assert(plan.Commands.Count == 2, "move term + focus ws 1");
        Assert(plan.Commands[0] == "command move --container-id w-term --workspace 1", "move term to WS 1");
        Assert(plan.Commands[1] == "command focus --workspace 1", "focus WS 1");
        Assert(plan.SpawnTargets.Count == 1 && plan.SpawnTargets[0] == "code", "spawn missing code only");
    }

    private static void TestQuickCaptureFormat()
    {
        DateTime dt = new DateTime(2026, 12, 30, 14, 30, 0);
        string line = FlowEngine.FormatQuickCaptureEntry("  revisar PR #42\n", "wezterm-gui · dotfiles", dt);
        Assert(line == "- [2026-12-30 14:30] (wezterm-gui · dotfiles) revisar PR #42", "formatted capture with context");
        Assert(FlowEngine.FormatQuickCaptureEntry("   ", "ctx", dt) == string.Empty, "empty note rejected");
    }

    private static void TestBuildSpawnStartInfo()
    {
        var zenPsi = FlowEngine.BuildSpawnStartInfo("zen", @"C:\Program Files\Zen Browser\zen.exe", "");
        Assert(!zenPsi.UseShellExecute, "zen spawns directly so env var is inherited");
        Assert(zenPsi.EnvironmentVariables["MOZ_DISABLE_SAFE_MODE_KEY"] == "1", "zen disables Shift troubleshoot mode");
        Assert(zenPsi.WorkingDirectory == @"C:\Program Files\Zen Browser", "zen working directory set");

        var codePsi = FlowEngine.BuildSpawnStartInfo("code", "code.cmd", "");
        Assert(codePsi.UseShellExecute, "non-zen target keeps UseShellExecute");
    }
}
