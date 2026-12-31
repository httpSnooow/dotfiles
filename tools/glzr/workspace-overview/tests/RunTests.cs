using System;
using System.Collections.Generic;
using System.Drawing;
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

    private static void AssertTrue(bool cond, string label)
    {
        if (!cond)
        {
            Console.Error.WriteLine("FAIL [{0}]: condition was false", label);
            _failed++;
        }
    }

    public static int Main()
    {
        string json = "{"
            + "\"data\":{\"monitors\":["
            + "  {\"x\":0,\"y\":0,\"width\":1920,\"height\":1200,\"scaleFactor\":1.25,\"children\":["
            + "    {\"type\":\"workspace\",\"name\":\"1\",\"hasFocus\":true,\"isDisplayed\":true,\"children\":["
            + "      {\"type\":\"window\",\"id\":\"w1\",\"handle\":101,\"processName\":\"wezterm-gui\",\"title\":\"pwsh\",\"hasFocus\":true,\"state\":{\"type\":\"tiling\"},\"x\":10,\"y\":40,\"width\":940,\"height\":1150},"
            + "      {\"type\":\"window\",\"id\":\"w2\",\"handle\":102,\"processName\":\"zen\",\"title\":\"GitHub - Zen\",\"hasFocus\":false,\"state\":{\"type\":\"tiling\"},\"x\":960,\"y\":40,\"width\":950,\"height\":1150}"
            + "    ]},"
            + "    {\"type\":\"workspace\",\"name\":\"3\",\"hasFocus\":false,\"isDisplayed\":false,\"children\":["
            + "      {\"type\":\"window\",\"id\":\"w3\",\"handle\":103,\"processName\":\"Code\",\"title\":\"Overview.cs - VS Code\",\"hasFocus\":false,\"state\":{\"type\":\"tiling\"},\"x\":10,\"y\":40,\"width\":1900,\"height\":1150}"
            + "    ]},"
            + "    {\"type\":\"workspace\",\"name\":\"S\",\"displayName\":\"\u2726\",\"hasFocus\":false,\"isDisplayed\":false,\"children\":["
            + "      {\"type\":\"window\",\"id\":\"w4\",\"handle\":104,\"processName\":\"wezterm-gui\",\"title\":\"[scratch:pad]\",\"hasFocus\":false,\"state\":{\"type\":\"floating\"},\"x\":300,\"y\":150,\"width\":1200,\"height\":800}"
            + "    ]}"
            + "  ]},"
            + "  {\"x\":1920,\"y\":0,\"width\":1920,\"height\":1080,\"scaleFactor\":1.25,\"children\":["
            + "    {\"type\":\"workspace\",\"name\":\"6\",\"hasFocus\":false,\"isDisplayed\":true,\"children\":["
            + "      {\"type\":\"window\",\"id\":\"w5\",\"handle\":105,\"processName\":\"zen\",\"title\":\"Watch Live on KICK\",\"hasFocus\":false,\"state\":{\"type\":\"tiling\"},\"x\":1932,\"y\":62,\"width\":1896,\"height\":1006}"
            + "    ]}"
            + "  ]}"
            + "]}}";

        // 1. Full dual-monitor topology synthesis (1-5 Mon1, 6-9 Mon2, S Scratchpad -> symmetric 5x2 grid!)
        List<WorkspaceTopologySlot> topo = OverviewParser.BuildDefaultTopology(2);
        OverviewSnapshot snap = OverviewParser.ParseMonitors(json, topo);
        AssertEq(2, snap.Monitors.Count, "2 monitors parsed");
        AssertEq(10, snap.Workspaces.Count, "10 total workspaces synthesized (1-9 + S)");
        AssertEq(5, snap.AllWindows.Count, "5 windows parsed across both monitors");
        AssertEq("1", snap.FocusedWorkspaceName, "focused ws is 1");
        AssertEq("S", snap.Workspaces[9].Name, "scratchpad sorted last");
        AssertTrue(snap.FindWorkspace("2").IsEmpty, "empty workspace 2 synthesized");
        AssertEq(1920, snap.FindWorkspace("7").MonitorWidth, "empty ws 7 inherits Mon2 width");
        AssertEq(1080, snap.FindWorkspace("7").MonitorHeight, "empty ws 7 inherits Mon2 height");

        Rectangle bounds = new Rectangle(20, 10, 200, 200);
        AssertEq(new Rectangle(20, 60, 200, 100), OverviewPreview.FitAspectRect(bounds, 200, 100), "wide monitor centered");
        AssertEq(bounds, OverviewPreview.FitAspectRect(bounds, 0, 100), "invalid source keeps bounds");
        OverviewWorkspace secondary = snap.FindWorkspace("6");
        Rectangle canvas = new Rectangle(0, 0, 192, 108);
        RectangleF preview = OverviewPreview.ComputeWindowPreviewRect(canvas, secondary, secondary.Windows[0]);
        AssertTrue(Math.Abs(preview.X - 2.7f) < 0.001f && Math.Abs(preview.Y - 7.7f) < 0.001f, "secondary monitor offset");
        AssertTrue(Math.Abs(preview.Width - 186.6f) < 0.001f && Math.Abs(preview.Height - 97.6f) < 0.001f, "secondary monitor scale");
        OverviewWorkspace first = snap.FindWorkspace("1");
        AssertEq("w2", OverviewPreview.HitTestWindow(canvas, first, 130, 40).Id, "second preview selected");
        AssertEq("w1", OverviewPreview.HitTestWindow(canvas, first, 0, 0).Id, "canvas gap falls back to first");
        AssertTrue(OverviewPreview.HitTestWindow(canvas, snap.FindWorkspace("2"), 10, 10) == null, "empty card");

        OverviewController ctrl = new OverviewController(snap);
        AssertEq(OverviewViewMode.Grid, ctrl.ViewMode, "starts in hyprexpo Grid mode");
        AssertEq(2, ctrl.GridRows.Count, "symmetric 2 monitor rows");
        AssertEq(5, ctrl.GridRows[0].WorkspaceIndices.Count, "row 0 has 5 workspaces (1-5)");
        AssertEq(5, ctrl.GridRows[1].WorkspaceIndices.Count, "row 1 has 5 workspaces (6-9 + S)");
        AssertEq(0, ctrl.SelectedWorkspaceIndex, "pre-selects focused workspace 1");

        // 2. Grid navigation (2D row/col) + direct 1-9 jump even on EMPTY workspaces!
        ctrl.HandleChar('l');
        AssertEq("2", ctrl.SelectedWorkspace.Name, "l moves right to empty ws 2");
        ctrl.HandleChar('j');
        AssertEq("7", ctrl.SelectedWorkspace.Name, "j moves down to col 1 of Mon2 (ws 7)");
        ctrl.HandleChar('k');
        AssertEq("2", ctrl.SelectedWorkspace.Name, "k moves back up to ws 2");

        OverviewOutcome jumpEmpty = ctrl.HandleChar('4');
        AssertEq(OverviewOutcomeKind.FocusWorkspace, jumpEmpty.Kind, "pressing 4 jumps directly even when empty");
        AssertEq("4", jumpEmpty.TargetWorkspaceName, "jump target is empty ws 4");

        OverviewOutcome scratchKey = ctrl.HandleChar('~');
        AssertEq(OverviewOutcomeKind.ToggleScratchpad, scratchKey.Kind, "pressing ~ toggles scratchpad");

        // Enter on Scratchpad card triggers ToggleScratchpad (not FocusWorkspace S)
        ctrl.SelectWorkspaceIndex(9);
        AssertEq(OverviewOutcomeKind.ToggleScratchpad, ctrl.HandleKey("Enter").Kind, "Enter on WS S toggles scratchpad");

        // 3. True Fuzzy subsequence matching + scoring + match indices!
        FuzzyMatchResult sub = FuzzyMatcher.Match("wzt", "wezterm-gui");
        AssertTrue(sub.Matched, "subsequence 'wzt' matches 'wezterm-gui'");
        AssertEq(3, sub.MatchIndices.Length, "3 matched character indices");

        ctrl.HandleChar('w');
        AssertEq(OverviewViewMode.List, ctrl.ViewMode, "typing switches smoothly to Fuzzy List mode");
        ctrl.HandleChar('z');
        ctrl.HandleChar('t');
        AssertEq(2, ctrl.FilteredWindows.Count, "fuzzy 'wzt' matches both wezterm-gui windows");
        AssertEq("w1", ctrl.SelectedWindow.Id, "focused wezterm ranks first");
        AssertTrue(ctrl.SelectedEntry.ProcessMatchIndices.Length == 3, "process match indices populated");

        // Clear query and test multi-token fuzzy across process + title
        ctrl.HandleKey("CtrlBackspace");
        ctrl.HandleChar('z'); ctrl.HandleChar('n'); ctrl.HandleChar(' '); ctrl.HandleChar('k'); ctrl.HandleChar('c');
        AssertEq(1, ctrl.FilteredWindows.Count, "fuzzy 'zn kc' matches Zen KICK window");
        AssertEq("w5", ctrl.SelectedWindow.Id, "matches w5 on Monitor 2");

        // Ctrl+1..9 moves selected window directly to workspace
        OverviewOutcome moveWs3 = ctrl.HandleKey("Ctrl3");
        AssertEq(OverviewOutcomeKind.MoveWindowToWorkspace, moveWs3.Kind, "Ctrl3 moves selected window");
        AssertEq("3", moveWs3.TargetWorkspaceName, "move target is ws 3");
        AssertEq("w5", moveWs3.Window.Id, "moved window is w5");

        OverviewOutcome summon = ctrl.HandleKey("CtrlM");
        AssertEq(OverviewOutcomeKind.SummonWindow, summon.Kind, "CtrlM summons selected window");
        AssertEq("w5", summon.Window.Id, "summon target w5");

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
