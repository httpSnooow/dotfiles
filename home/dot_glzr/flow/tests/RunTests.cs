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
}
