using System;
using GlazeWorkspaceOverview;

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
        string json = "{"
            + "\"data\":{\"monitors\":["
            + "  {\"x\":0,\"y\":0,\"width\":1920,\"height\":1200,\"children\":["
            + "    {\"type\":\"workspace\",\"name\":\"1\",\"hasFocus\":true,\"isDisplayed\":true,\"children\":["
            + "      {\"type\":\"window\",\"id\":\"w1\",\"handle\":101,\"processName\":\"wezterm-gui\",\"title\":\"pwsh\",\"hasFocus\":true,\"state\":{\"type\":\"tiling\"},\"x\":10,\"y\":40,\"width\":940,\"height\":1150},"
            + "      {\"type\":\"window\",\"id\":\"w2\",\"handle\":102,\"processName\":\"zen\",\"title\":\"GitHub - Zen\",\"hasFocus\":false,\"state\":{\"type\":\"tiling\"},\"x\":960,\"y\":40,\"width\":950,\"height\":1150}"
            + "    ]},"
            + "    {\"type\":\"workspace\",\"name\":\"3\",\"hasFocus\":false,\"isDisplayed\":false,\"children\":["
            + "      {\"type\":\"window\",\"id\":\"w3\",\"handle\":103,\"processName\":\"Code\",\"title\":\"Overview.cs - VS Code\",\"hasFocus\":false,\"state\":{\"type\":\"tiling\"},\"x\":10,\"y\":40,\"width\":1900,\"height\":1150}"
            + "    ]},"
            + "    {\"type\":\"workspace\",\"name\":\"S\",\"displayName\":\"✦\",\"hasFocus\":false,\"isDisplayed\":false,\"children\":["
            + "      {\"type\":\"window\",\"id\":\"w4\",\"handle\":104,\"processName\":\"wezterm-gui\",\"title\":\"[scratch:pad]\",\"hasFocus\":false,\"state\":{\"type\":\"floating\"},\"x\":300,\"y\":150,\"width\":1200,\"height\":800}"
            + "    ]}"
            + "  ]}"
            + "]}}";

        OverviewSnapshot snap = OverviewParser.ParseMonitors(json);
        AssertEq(3, snap.Workspaces.Count, "3 populated workspaces parsed");
        AssertEq(4, snap.AllWindows.Count, "4 windows parsed");
        AssertEq("1", snap.FocusedWorkspaceName, "focused ws is 1");
        AssertEq("S", snap.Workspaces[2].Name, "scratchpad sorted last");

        OverviewController ctrl = new OverviewController(snap);
        AssertEq(OverviewViewMode.Grid, ctrl.ViewMode, "starts in hyprexpo Grid mode");
        AssertEq(0, ctrl.SelectedWorkspaceIndex, "pre-selects focused workspace");

        // Grid navigation + direct 1-9 jump
        ctrl.HandleChar('l');
        AssertEq(1, ctrl.SelectedWorkspaceIndex, "l moves right to ws 3");
        OverviewOutcome jump3 = ctrl.HandleChar('3');
        AssertEq(OverviewOutcomeKind.FocusWorkspace, jump3.Kind, "pressing 3 jumps directly");
        AssertEq("3", jump3.Workspace.Name, "jump target is ws 3");

        // Typing search letters transitions cleanly to Fuzzy List mode
        ctrl.HandleChar('c');
        AssertEq(OverviewViewMode.List, ctrl.ViewMode, "typing switches to List mode");
        ctrl.HandleChar('o');
        ctrl.HandleChar('d');
        AssertEq(1, ctrl.FilteredWindows.Count, "filters to VS Code");
        AssertEq("w3", ctrl.SelectedWindow.Id, "matches VS Code window");

        OverviewOutcome summon = ctrl.HandleKey("CtrlM");
        AssertEq(OverviewOutcomeKind.SummonWindow, summon.Kind, "CtrlM summons selected window");
        AssertEq("w3", summon.Window.Id, "summon target w3");

        // Esc 1 clears query, Esc 2 returns to Grid, Esc 3 closes
        ctrl.HandleKey("Escape");
        AssertEq("", ctrl.Query, "first Esc clears query");
        AssertEq(OverviewViewMode.List, ctrl.ViewMode, "stays in List after clearing query");
        ctrl.HandleKey("Escape");
        AssertEq(OverviewViewMode.Grid, ctrl.ViewMode, "second Esc returns to Grid");
        AssertEq(OverviewOutcomeKind.Close, ctrl.HandleKey("Escape").Kind, "Esc in Grid closes");

        if (_failed > 0)
        {
            Console.Error.WriteLine("{0} test(s) failed.", _failed);
            return 1;
        }
        Console.WriteLine("OK: all GlazeWorkspaceOverview tests passed.");
        return 0;
    }
}
