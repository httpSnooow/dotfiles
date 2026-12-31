using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Web.Script.Serialization;

namespace GlazeWorkspaceOverview
{
    internal static class OverviewPreview
    {
        internal static Rectangle FitAspectRect(Rectangle bounds, int srcW, int srcH)
        {
            if (bounds.Width <= 4 || bounds.Height <= 4 || srcW <= 0 || srcH <= 0)
                return bounds;
            double aspect = (double)srcW / srcH;
            int w = bounds.Width;
            int h = (int)Math.Round(w / aspect);
            if (h > bounds.Height)
            {
                h = bounds.Height;
                w = (int)Math.Round(h * aspect);
            }
            return new Rectangle(bounds.X + (bounds.Width - w) / 2, bounds.Y + (bounds.Height - h) / 2, Math.Max(8, w), Math.Max(8, h));
        }

        internal static RectangleF ComputeWindowPreviewRect(Rectangle canvas, OverviewWorkspace ws, OverviewWindow w)
        {
            float rx = (float)(w.X - ws.MonitorX) / Math.Max(1, ws.MonitorWidth);
            float ry = (float)(w.Y - ws.MonitorY) / Math.Max(1, ws.MonitorHeight);
            float rw = (float)w.Width / Math.Max(1, ws.MonitorWidth);
            float rh = (float)w.Height / Math.Max(1, ws.MonitorHeight);

            float left = canvas.Left + Math.Max(0f, Math.Min(0.95f, rx)) * canvas.Width + 1.5f;
            float top = canvas.Top + Math.Max(0f, Math.Min(0.95f, ry)) * canvas.Height + 1.5f;
            float width = Math.Max(10f, Math.Min(canvas.Right - left - 1.5f, rw * canvas.Width - 3f));
            float height = Math.Max(8f, Math.Min(canvas.Bottom - top - 1.5f, rh * canvas.Height - 3f));
            return new RectangleF(left, top, width, height);
        }

        internal static OverviewWindow HitTestWindow(Rectangle canvas, OverviewWorkspace ws, int x, int y)
        {
            // Check from topmost (floating/focused) to bottom
            for (int i = ws.Windows.Count - 1; i >= 0; i--)
            {
                OverviewWindow w = ws.Windows[i];
                if (ComputeWindowPreviewRect(canvas, ws, w).Contains(x, y))
                    return w;
            }
            return ws.Windows.Count > 0 ? ws.Windows[0] : null;
        }
    }

    public enum OverviewViewMode
    {
        Grid,
        List
    }

    public enum OverviewOutcomeKind
    {
        None,
        Updated,
        FocusWorkspace,
        ToggleScratchpad,
        FocusWindow,
        SummonWindow,
        StashWindow,
        CloseWindow,
        MoveWindowToWorkspace,
        Close
    }

    public sealed class OverviewOutcome
    {
        public OverviewOutcomeKind Kind { get; private set; }
        public OverviewWorkspace Workspace { get; private set; }
        public OverviewWindow Window { get; private set; }
        public string TargetWorkspaceName { get; private set; }

        public OverviewOutcome(
            OverviewOutcomeKind kind,
            OverviewWorkspace ws = null,
            OverviewWindow win = null,
            string targetWorkspaceName = null)
        {
            Kind = kind;
            Workspace = ws;
            Window = win;
            TargetWorkspaceName = targetWorkspaceName ?? (ws != null ? ws.Name : string.Empty);
        }
    }

    public sealed class OverviewMonitor
    {
        public int Index { get; private set; }
        public int X { get; private set; }
        public int Y { get; private set; }
        public int Width { get; private set; }
        public int Height { get; private set; }
        public double ScaleFactor { get; private set; }

        public OverviewMonitor(int index, int x, int y, int width, int height, double scaleFactor)
        {
            Index = index;
            X = x;
            Y = y;
            Width = Math.Max(1, width);
            Height = Math.Max(1, height);
            ScaleFactor = scaleFactor > 0.1 ? scaleFactor : 1.0;
        }
    }

    public sealed class OverviewWindow
    {
        public string Id { get; private set; }
        public IntPtr Handle { get; private set; }
        public string WorkspaceName { get; private set; }
        public string WorkspaceDisplay { get; private set; }
        public int MonitorIndex { get; private set; }
        public string ProcessName { get; private set; }
        public string Title { get; private set; }
        public string StateType { get; private set; }
        public bool HasFocus { get; private set; }
        public int X { get; private set; }
        public int Y { get; private set; }
        public int Width { get; private set; }
        public int Height { get; private set; }

        public bool IsScratchpad
        {
            get { return string.Equals(WorkspaceName, "S", StringComparison.OrdinalIgnoreCase); }
        }

        public bool IsFloating
        {
            get { return string.Equals(StateType, "floating", StringComparison.OrdinalIgnoreCase); }
        }

        public bool IsFullscreen
        {
            get { return string.Equals(StateType, "fullscreen", StringComparison.OrdinalIgnoreCase); }
        }

        public OverviewWindow(
            string id, IntPtr handle, string wsName, string wsDisplay, int monitorIndex,
            string processName, string title, string stateType, bool hasFocus,
            int x, int y, int width, int height)
        {
            Id = id ?? string.Empty;
            Handle = handle;
            WorkspaceName = wsName ?? string.Empty;
            WorkspaceDisplay = string.IsNullOrWhiteSpace(wsDisplay) ? WorkspaceName : wsDisplay;
            MonitorIndex = monitorIndex;
            ProcessName = processName ?? string.Empty;
            Title = title ?? string.Empty;
            StateType = stateType ?? string.Empty;
            HasFocus = hasFocus;
            X = x; Y = y; Width = width; Height = height;
        }
    }

    public sealed class OverviewWorkspace
    {
        public string Name { get; private set; }
        public string DisplayName { get; private set; }
        public int MonitorIndex { get; private set; }
        public int MonitorX { get; private set; }
        public int MonitorY { get; private set; }
        public int MonitorWidth { get; private set; }
        public int MonitorHeight { get; private set; }
        public bool HasFocus { get; private set; }
        public bool IsDisplayed { get; private set; }
        public bool IsScratchpad { get; private set; }
        public bool IsEmpty { get { return Windows.Count == 0; } }
        public List<OverviewWindow> Windows { get; private set; }

        public OverviewWorkspace(
            string name, string displayName, int monitorIndex,
            int monX, int monY, int monW, int monH,
            bool hasFocus, bool isDisplayed, List<OverviewWindow> windows,
            bool isScratchpad = false)
        {
            Name = name ?? string.Empty;
            DisplayName = string.IsNullOrWhiteSpace(displayName) ? Name : displayName;
            MonitorIndex = monitorIndex;
            MonitorX = monX; MonitorY = monY;
            MonitorWidth = Math.Max(1, monW);
            MonitorHeight = Math.Max(1, monH);
            HasFocus = hasFocus;
            IsDisplayed = isDisplayed;
            IsScratchpad = isScratchpad || string.Equals(Name, "S", StringComparison.OrdinalIgnoreCase);
            Windows = windows ?? new List<OverviewWindow>();
        }
    }

    public sealed class WorkspaceTopologySlot
    {
        public string Name { get; private set; }
        public string DisplayName { get; private set; }
        public int MonitorIndex { get; private set; }
        public bool IsScratchpad { get; private set; }

        public WorkspaceTopologySlot(string name, string displayName, int monitorIndex, bool isScratchpad = false)
        {
            Name = name ?? string.Empty;
            DisplayName = string.IsNullOrWhiteSpace(displayName) ? Name : displayName;
            MonitorIndex = monitorIndex;
            IsScratchpad = isScratchpad || string.Equals(Name, "S", StringComparison.OrdinalIgnoreCase);
        }
    }

    public sealed class OverviewSnapshot
    {
        public List<OverviewMonitor> Monitors { get; private set; }
        public List<OverviewWorkspace> Workspaces { get; private set; }
        public List<OverviewWindow> AllWindows { get; private set; }
        public string FocusedWorkspaceName { get; private set; }
        public int FocusedMonitorIndex { get; private set; }

        public OverviewSnapshot(
            List<OverviewWorkspace> workspaces,
            List<OverviewWindow> allWindows,
            string focusedWs,
            List<OverviewMonitor> monitors = null,
            int focusedMonitorIndex = 0)
        {
            Monitors = monitors ?? new List<OverviewMonitor>();
            Workspaces = workspaces ?? new List<OverviewWorkspace>();
            AllWindows = allWindows ?? new List<OverviewWindow>();
            FocusedWorkspaceName = focusedWs ?? string.Empty;
            FocusedMonitorIndex = focusedMonitorIndex;
        }

        public OverviewWorkspace FindWorkspace(string name)
        {
            if (string.IsNullOrWhiteSpace(name)) return null;
            for (int i = 0; i < Workspaces.Count; i++)
            {
                if (string.Equals(Workspaces[i].Name, name, StringComparison.OrdinalIgnoreCase))
                    return Workspaces[i];
            }
            return null;
        }

        public OverviewMonitor FindMonitor(int index)
        {
            for (int i = 0; i < Monitors.Count; i++)
            {
                if (Monitors[i].Index == index)
                    return Monitors[i];
            }
            return Monitors.Count > 0 ? Monitors[0] : null;
        }
    }

    public sealed class FuzzyMatchResult
    {
        public bool Matched { get; private set; }
        public int Score { get; private set; }
        public int[] MatchIndices { get; private set; }

        public FuzzyMatchResult(bool matched, int score, int[] matchIndices)
        {
            Matched = matched;
            Score = score;
            MatchIndices = matchIndices ?? new int[0];
        }
    }

    public sealed class FilteredWindowEntry
    {
        public OverviewWindow Window { get; private set; }
        public int Score { get; private set; }
        public int[] ProcessMatchIndices { get; private set; }
        public int[] TitleMatchIndices { get; private set; }

        public FilteredWindowEntry(OverviewWindow window, int score, int[] procIndices, int[] titleIndices)
        {
            Window = window;
            Score = score;
            ProcessMatchIndices = procIndices ?? new int[0];
            TitleMatchIndices = titleIndices ?? new int[0];
        }
    }

    public static class FuzzyMatcher
    {
        public static FuzzyMatchResult Match(string query, string target)
        {
            if (string.IsNullOrEmpty(query))
                return new FuzzyMatchResult(true, 0, new int[0]);
            if (string.IsNullOrEmpty(target))
                return new FuzzyMatchResult(false, int.MinValue, new int[0]);

            string q = query.ToLowerInvariant();
            string t = target.ToLowerInvariant();

            // Exact substring match gets strong priority and clean highlight spans
            int exactIdx = t.IndexOf(q, StringComparison.Ordinal);
            if (exactIdx >= 0)
            {
                int[] exactIndices = new int[q.Length];
                for (int i = 0; i < q.Length; i++) exactIndices[i] = exactIdx + i;
                int bonus = 220 - Math.Min(80, exactIdx * 2);
                if (exactIdx == 0) bonus += 120;
                else if (IsWordBoundary(target, exactIdx)) bonus += 70;
                if (q.Length == t.Length) bonus += 100;
                return new FuzzyMatchResult(true, bonus, exactIndices);
            }

            // Subsequence fuzzy match with greedy word-boundary preference
            int qLen = q.Length;
            int tLen = t.Length;
            if (qLen > tLen)
                return new FuzzyMatchResult(false, int.MinValue, new int[0]);

            int[] indices = new int[qLen];
            int score = 0;
            int lastPos = -1;
            int searchFrom = 0;

            for (int qi = 0; qi < qLen; qi++)
            {
                char qc = q[qi];
                int bestPos = -1;
                int bestCharScore = int.MinValue;

                for (int ti = searchFrom; ti < tLen; ti++)
                {
                    if (t[ti] != qc) continue;

                    // Verify remaining query chars can still fit
                    int charScore = 10;
                    if (ti == 0) charScore += 40;
                    else if (IsWordBoundary(target, ti)) charScore += 32;
                    if (lastPos >= 0 && ti == lastPos + 1) charScore += 38; // consecutive bonus
                    else if (lastPos >= 0) charScore -= Math.Min(20, (ti - lastPos - 1) * 2); // gap penalty

                    // Prefer first occurrence unless a later word boundary is much stronger and still leaves room
                    if (bestPos < 0 || charScore > bestCharScore)
                    {
                        if (CanFinishSubsequence(q, qi + 1, t, ti + 1))
                        {
                            bestPos = ti;
                            bestCharScore = charScore;
                            if (lastPos >= 0 && ti == lastPos + 1)
                                break;
                        }
                    }
                }

                if (bestPos < 0)
                    return new FuzzyMatchResult(false, int.MinValue, new int[0]);

                indices[qi] = bestPos;
                score += bestCharScore;
                lastPos = bestPos;
                searchFrom = bestPos + 1;
            }

            // Slightly reward tighter span and shorter targets
            int span = indices[qLen - 1] - indices[0] + 1;
            score -= Math.Min(40, Math.Max(0, span - qLen));
            score -= Math.Min(25, tLen / 4);
            return new FuzzyMatchResult(true, score, indices);
        }

        private static bool CanFinishSubsequence(string q, int qi, string t, int ti)
        {
            while (qi < q.Length && ti < t.Length)
            {
                if (q[qi] == t[ti]) qi++;
                ti++;
            }
            return qi == q.Length;
        }

        private static bool IsWordBoundary(string text, int idx)
        {
            if (idx <= 0) return true;
            char prev = text[idx - 1];
            char curr = text[idx];
            if (prev == ' ' || prev == '-' || prev == '_' || prev == '.' || prev == '/' || prev == '\\' || prev == ':' || prev == '|')
                return true;
            if (char.IsLower(prev) && char.IsUpper(curr))
                return true;
            return false;
        }
    }

    public static class OverviewParser
    {
        public static List<WorkspaceTopologySlot> LoadTopologyFromGlazeConfig(string configPath)
        {
            List<WorkspaceTopologySlot> slots = new List<WorkspaceTopologySlot>();
            if (string.IsNullOrWhiteSpace(configPath) || !File.Exists(configPath))
                return slots;

            try
            {
                string[] lines = File.ReadAllLines(configPath);
                bool inWorkspaces = false;
                string curName = null;
                string curDisplay = null;
                int curMon = -1;

                Action flush = delegate
                {
                    if (!string.IsNullOrEmpty(curName))
                    {
                        bool isS = string.Equals(curName, "S", StringComparison.OrdinalIgnoreCase);
                        slots.Add(new WorkspaceTopologySlot(curName, curDisplay, curMon, isS));
                    }
                    curName = null;
                    curDisplay = null;
                    curMon = -1;
                };

                for (int i = 0; i < lines.Length; i++)
                {
                    string raw = lines[i];
                    string trim = raw.Trim();
                    if (trim.Length == 0 || trim.StartsWith("#")) continue;

                    if (!raw.StartsWith(" ") && !raw.StartsWith("\t"))
                    {
                        if (inWorkspaces) { flush(); break; }
                        if (trim == "workspaces:") inWorkspaces = true;
                        continue;
                    }

                    if (!inWorkspaces) continue;

                    if (trim.StartsWith("- name:"))
                    {
                        flush();
                        curName = Unquote(trim.Substring("- name:".Length));
                    }
                    else if (trim.StartsWith("display_name:"))
                    {
                        curDisplay = Unquote(trim.Substring("display_name:".Length));
                    }
                    else if (trim.StartsWith("bind_to_monitor:"))
                    {
                        int m;
                        if (int.TryParse(Unquote(trim.Substring("bind_to_monitor:".Length)), out m))
                            curMon = m;
                    }
                }
                if (inWorkspaces) flush();
            }
            catch
            {
            }

            return slots;
        }

        private static string Unquote(string s)
        {
            if (string.IsNullOrWhiteSpace(s)) return string.Empty;
            string t = s.Trim();
            int hash = t.IndexOf('#');
            if (hash > 0 && !t.StartsWith("\"") && !t.StartsWith("'"))
                t = t.Substring(0, hash).Trim();
            if ((t.StartsWith("\"") && t.EndsWith("\"")) || (t.StartsWith("'") && t.EndsWith("'")))
            {
                if (t.Length >= 2) t = t.Substring(1, t.Length - 2);
            }
            return t.Trim();
        }

        public static OverviewSnapshot ParseMonitors(string json, IList<WorkspaceTopologySlot> topology = null)
        {
            List<OverviewMonitor> monitors = new List<OverviewMonitor>();
            List<OverviewWorkspace> workspaces = new List<OverviewWorkspace>();
            List<OverviewWindow> allWindows = new List<OverviewWindow>();
            Dictionary<string, OverviewWorkspace> byName = new Dictionary<string, OverviewWorkspace>(StringComparer.OrdinalIgnoreCase);
            string focusedWs = string.Empty;
            int focusedMonIdx = 0;

            if (string.IsNullOrWhiteSpace(json))
                return new OverviewSnapshot(workspaces, allWindows, focusedWs, monitors, focusedMonIdx);

            try
            {
                JavaScriptSerializer ser = new JavaScriptSerializer();
                ser.MaxJsonLength = 16 * 1024 * 1024;
                Dictionary<string, object> root = ser.DeserializeObject(json) as Dictionary<string, object>;
                if (root == null) return new OverviewSnapshot(workspaces, allWindows, focusedWs, monitors, focusedMonIdx);
                Dictionary<string, object> data = GetDict(root, "data") ?? root;
                IEnumerable monList = GetArray(data, "monitors");
                if (monList == null) return new OverviewSnapshot(workspaces, allWindows, focusedWs, monitors, focusedMonIdx);

                int monIdx = 0;
                foreach (object monObj in monList)
                {
                    Dictionary<string, object> mon = monObj as Dictionary<string, object>;
                    if (mon == null) continue;

                    int monX = GetInt(mon, "x");
                    int monY = GetInt(mon, "y");
                    int monW = Math.Max(1, GetInt(mon, "width"));
                    int monH = Math.Max(1, GetInt(mon, "height"));
                    double scale = GetDouble(mon, "scaleFactor", 1.0);
                    monitors.Add(new OverviewMonitor(monIdx, monX, monY, monW, monH, scale));

                    IEnumerable children = GetArray(mon, "children");
                    if (children != null)
                    {
                        foreach (object childObj in children)
                        {
                            Dictionary<string, object> wsDict = childObj as Dictionary<string, object>;
                            if (wsDict == null) continue;
                            if (!string.Equals(GetString(wsDict, "type"), "workspace", StringComparison.OrdinalIgnoreCase))
                                continue;

                            string name = GetString(wsDict, "name");
                            string displayName = GetString(wsDict, "displayName");
                            bool hasFocus = GetBool(wsDict, "hasFocus");
                            bool isDisplayed = GetBool(wsDict, "isDisplayed");
                            List<OverviewWindow> wins = new List<OverviewWindow>();
                            CollectWindows(wsDict, name, string.IsNullOrWhiteSpace(displayName) ? name : displayName, monIdx, wins);

                            if (hasFocus)
                            {
                                focusedWs = name;
                                focusedMonIdx = monIdx;
                            }

                            bool isScratch = string.Equals(name, "S", StringComparison.OrdinalIgnoreCase);
                            if (wins.Count > 0 || isDisplayed || hasFocus)
                            {
                                OverviewWorkspace ws = new OverviewWorkspace(
                                    name, displayName, monIdx, monX, monY, monW, monH,
                                    hasFocus, isDisplayed, wins, isScratch);
                                workspaces.Add(ws);
                                byName[name] = ws;
                            }
                            allWindows.AddRange(wins);
                        }
                    }
                    monIdx++;
                }

                // Synthesize empty slots from configured topology (Hyprland hyprexpo parity: all 1-9 + S visible & jumpable)
                if (monitors.Count > 0 && topology != null && topology.Count > 0)
                {
                    for (int i = 0; i < topology.Count; i++)
                    {
                        WorkspaceTopologySlot slot = topology[i];
                        if (string.IsNullOrEmpty(slot.Name) || byName.ContainsKey(slot.Name))
                            continue;
                        int mIdx = slot.MonitorIndex >= 0 && slot.MonitorIndex < monitors.Count
                            ? slot.MonitorIndex
                            : (slot.IsScratchpad ? focusedMonIdx : 0);
                        OverviewMonitor m = monitors[mIdx];
                        OverviewWorkspace emptyWs = new OverviewWorkspace(
                            slot.Name, slot.DisplayName, m.Index,
                            m.X, m.Y, m.Width, m.Height,
                            false, false, new List<OverviewWindow>(), slot.IsScratchpad);
                        workspaces.Add(emptyWs);
                        byName[slot.Name] = emptyWs;
                    }
                }

                workspaces.Sort(CompareWorkspaces);
            }
            catch
            {
            }

            return new OverviewSnapshot(workspaces, allWindows, focusedWs, monitors, focusedMonIdx);
        }

        public static List<WorkspaceTopologySlot> BuildDefaultTopology(int monitorCount)
        {
            List<WorkspaceTopologySlot> list = new List<WorkspaceTopologySlot>();
            if (monitorCount >= 2)
            {
                for (int i = 1; i <= 5; i++)
                    list.Add(new WorkspaceTopologySlot(i.ToString(), i.ToString(), 0));
                for (int i = 6; i <= 9; i++)
                    list.Add(new WorkspaceTopologySlot(i.ToString(), i.ToString(), 1));
            }
            else
            {
                for (int i = 1; i <= 5; i++)
                    list.Add(new WorkspaceTopologySlot(i.ToString(), i.ToString(), 0));
            }
            list.Add(new WorkspaceTopologySlot("S", "\u2726", 0, true));
            return list;
        }

        private static int CompareWorkspaces(OverviewWorkspace a, OverviewWorkspace b)
        {
            if (a.IsScratchpad != b.IsScratchpad) return a.IsScratchpad ? 1 : -1;
            if (a.MonitorIndex != b.MonitorIndex) return a.MonitorIndex.CompareTo(b.MonitorIndex);
            int oa = WorkspaceSortRank(a.Name);
            int ob = WorkspaceSortRank(b.Name);
            if (oa != ob) return oa.CompareTo(ob);
            return string.Compare(a.Name, b.Name, StringComparison.OrdinalIgnoreCase);
        }

        private static int WorkspaceSortRank(string name)
        {
            int n;
            if (int.TryParse(name, out n)) return n;
            if (string.Equals(name, "S", StringComparison.OrdinalIgnoreCase)) return 999;
            return 500;
        }

        private static void CollectWindows(Dictionary<string, object> container, string wsName, string wsDisp, int monIdx, List<OverviewWindow> output)
        {
            IEnumerable children = GetArray(container, "children");
            if (children == null) return;
            foreach (object childObj in children)
            {
                Dictionary<string, object> child = childObj as Dictionary<string, object>;
                if (child == null) continue;
                if (string.Equals(GetString(child, "type"), "window", StringComparison.OrdinalIgnoreCase))
                {
                    string id = GetString(child, "id");
                    long h = GetLong(child, "handle");
                    string proc = GetString(child, "processName");
                    string title = GetString(child, "title");
                    bool hasFocus = GetBool(child, "hasFocus");
                    string stateType = string.Empty;
                    Dictionary<string, object> st = GetDict(child, "state");
                    if (st != null) stateType = GetString(st, "type");

                    output.Add(new OverviewWindow(
                        id, h != 0 ? new IntPtr(h) : IntPtr.Zero,
                        wsName, wsDisp, monIdx, proc, title, stateType, hasFocus,
                        GetInt(child, "x"), GetInt(child, "y"), GetInt(child, "width"), GetInt(child, "height")));
                }
                else
                {
                    CollectWindows(child, wsName, wsDisp, monIdx, output);
                }
            }
        }

        private static Dictionary<string, object> GetDict(Dictionary<string, object> d, string k)
        {
            object v; return (d != null && d.TryGetValue(k, out v)) ? v as Dictionary<string, object> : null;
        }
        private static IEnumerable GetArray(Dictionary<string, object> d, string k)
        {
            object v; return (d != null && d.TryGetValue(k, out v) && !(v is string)) ? v as IEnumerable : null;
        }
        private static string GetString(Dictionary<string, object> d, string k)
        {
            object v; return (d != null && d.TryGetValue(k, out v) && v != null) ? Convert.ToString(v, CultureInfo.InvariantCulture) : string.Empty;
        }
        private static bool GetBool(Dictionary<string, object> d, string k)
        {
            object v; return (d != null && d.TryGetValue(k, out v) && v is bool) && (bool)v;
        }
        private static int GetInt(Dictionary<string, object> d, string k) { return (int)GetLong(d, k); }
        private static long GetLong(Dictionary<string, object> d, string k)
        {
            object v;
            if (d == null || !d.TryGetValue(k, out v) || v == null) return 0;
            if (v is int) return (int)v;
            if (v is long) return (long)v;
            long p;
            return long.TryParse(Convert.ToString(v, CultureInfo.InvariantCulture), NumberStyles.Integer, CultureInfo.InvariantCulture, out p) ? p : 0;
        }
        private static double GetDouble(Dictionary<string, object> d, string k, double fallback)
        {
            object v;
            if (d == null || !d.TryGetValue(k, out v) || v == null) return fallback;
            if (v is double) return (double)v;
            if (v is float) return (float)v;
            if (v is decimal) return (double)(decimal)v;
            if (v is int) return (int)v;
            double p;
            return double.TryParse(Convert.ToString(v, CultureInfo.InvariantCulture), NumberStyles.Float, CultureInfo.InvariantCulture, out p) ? p : fallback;
        }
    }

    public sealed class OverviewGridRow
    {
        public string Label { get; private set; }
        public string Subtitle { get; private set; }
        public int MonitorIndex { get; private set; }
        public List<int> WorkspaceIndices { get; private set; }

        public OverviewGridRow(string label, string subtitle, int monitorIndex, List<int> workspaceIndices)
        {
            Label = label ?? string.Empty;
            Subtitle = subtitle ?? string.Empty;
            MonitorIndex = monitorIndex;
            WorkspaceIndices = workspaceIndices ?? new List<int>();
        }
    }

    public sealed class OverviewController
    {
        private OverviewSnapshot _snapshot;
        private readonly List<FilteredWindowEntry> _filteredEntries = new List<FilteredWindowEntry>();
        private readonly List<OverviewWindow> _filteredWindows = new List<OverviewWindow>();
        private readonly List<OverviewGridRow> _gridRows = new List<OverviewGridRow>();
        private OverviewViewMode _viewMode = OverviewViewMode.Grid;
        private int _selectedWsIndex;
        private int _selectedWinIndex;
        private string _query = string.Empty;

        public OverviewSnapshot Snapshot { get { return _snapshot; } }
        public IList<OverviewWorkspace> Workspaces { get { return _snapshot.Workspaces; } }
        public IList<OverviewWindow> FilteredWindows { get { return _filteredWindows; } }
        public IList<FilteredWindowEntry> FilteredEntries { get { return _filteredEntries; } }
        public IList<OverviewGridRow> GridRows { get { return _gridRows; } }
        public OverviewViewMode ViewMode { get { return _viewMode; } }
        public int SelectedWorkspaceIndex { get { return _selectedWsIndex; } }
        public int SelectedWindowIndex { get { return _selectedWinIndex; } }
        public string Query { get { return _query; } }

        public OverviewWorkspace SelectedWorkspace
        {
            get
            {
                if (_selectedWsIndex < 0 || _selectedWsIndex >= _snapshot.Workspaces.Count) return null;
                return _snapshot.Workspaces[_selectedWsIndex];
            }
        }

        public OverviewWindow SelectedWindow
        {
            get
            {
                if (_selectedWinIndex < 0 || _selectedWinIndex >= _filteredWindows.Count) return null;
                return _filteredWindows[_selectedWinIndex];
            }
        }

        public FilteredWindowEntry SelectedEntry
        {
            get
            {
                if (_selectedWinIndex < 0 || _selectedWinIndex >= _filteredEntries.Count) return null;
                return _filteredEntries[_selectedWinIndex];
            }
        }

        public OverviewController(OverviewSnapshot snapshot)
        {
            LoadSnapshot(snapshot);
        }

        public void ResetForOpen(OverviewSnapshot snapshot, OverviewViewMode initialMode = OverviewViewMode.Grid)
        {
            _viewMode = initialMode;
            _query = string.Empty;
            LoadSnapshot(snapshot);
        }

        public void LoadSnapshot(OverviewSnapshot snapshot)
        {
            _snapshot = snapshot ?? new OverviewSnapshot(new List<OverviewWorkspace>(), new List<OverviewWindow>(), string.Empty);
            RebuildGridRows();

            _selectedWsIndex = 0;
            for (int i = 0; i < _snapshot.Workspaces.Count; i++)
            {
                if (_snapshot.Workspaces[i].HasFocus)
                {
                    _selectedWsIndex = i;
                    break;
                }
            }
            RefilterWindows();
        }

        private void RebuildGridRows()
        {
            _gridRows.Clear();
            int n = _snapshot.Workspaces.Count;
            if (n == 0) return;

            // Group regular workspaces by monitor, keeping Scratchpad cleanly docked on the last row (symmetric 5x2 on dual monitor)
            List<int> monitorOrder = new List<int>();
            Dictionary<int, List<int>> byMon = new Dictionary<int, List<int>>();
            List<int> scratchIndices = new List<int>();

            for (int i = 0; i < n; i++)
            {
                OverviewWorkspace ws = _snapshot.Workspaces[i];
                if (ws.IsScratchpad)
                {
                    scratchIndices.Add(i);
                    continue;
                }
                List<int> bucket;
                if (!byMon.TryGetValue(ws.MonitorIndex, out bucket))
                {
                    bucket = new List<int>();
                    byMon[ws.MonitorIndex] = bucket;
                    monitorOrder.Add(ws.MonitorIndex);
                }
                bucket.Add(i);
            }
            monitorOrder.Sort();

            if (monitorOrder.Count >= 2)
            {
                for (int mi = 0; mi < monitorOrder.Count; mi++)
                {
                    int monIdx = monitorOrder[mi];
                    List<int> indices = new List<int>(byMon[monIdx]);
                    bool isLast = mi == monitorOrder.Count - 1;
                    string label = "Monitor " + (monIdx + 1);
                    OverviewMonitor mon = _snapshot.FindMonitor(monIdx);
                    string sub = mon != null ? string.Format("{0}\u00d7{1}", mon.Width, mon.Height) : string.Empty;

                    // Dock scratchpad at end of bottom monitor row when it balances the row (e.g. 6-9 + S = 5 cols matching 1-5)
                    if (isLast && scratchIndices.Count > 0 && indices.Count + scratchIndices.Count <= 5)
                    {
                        indices.AddRange(scratchIndices);
                        label += "  \u00b7  Scratchpad";
                        scratchIndices.Clear();
                    }

                    AddChunkedMonitorRows(label, sub, monIdx, indices, 5);
                }

                if (scratchIndices.Count > 0)
                    _gridRows.Add(new OverviewGridRow("Scratchpad", "Special Workspace", -1, scratchIndices));
            }
            else
            {
                // Single monitor: chunk nicely up to 5 per row (or 3 if 5-6 total)
                List<int> all = new List<int>();
                for (int mi = 0; mi < monitorOrder.Count; mi++)
                    all.AddRange(byMon[monitorOrder[mi]]);
                all.AddRange(scratchIndices);

                int perRow = all.Count <= 3 ? Math.Max(1, all.Count) : (all.Count <= 6 ? 3 : 5);
                int monIdx = monitorOrder.Count > 0 ? monitorOrder[0] : 0;
                OverviewMonitor mon = _snapshot.FindMonitor(monIdx);
                string sub = mon != null ? string.Format("{0}\u00d7{1}", mon.Width, mon.Height) : string.Empty;
                AddChunkedMonitorRows("Monitor " + (monIdx + 1), sub, monIdx, all, perRow);
            }
        }

        private void AddChunkedMonitorRows(string label, string sub, int monIdx, List<int> indices, int maxPerRow)
        {
            if (indices.Count == 0) return;
            for (int start = 0; start < indices.Count; start += maxPerRow)
            {
                int count = Math.Min(maxPerRow, indices.Count - start);
                List<int> chunk = indices.GetRange(start, count);
                _gridRows.Add(new OverviewGridRow(start == 0 ? label : string.Empty, start == 0 ? sub : string.Empty, monIdx, chunk));
            }
        }

        public int ComputeGridColumns()
        {
            int maxCols = 1;
            for (int i = 0; i < _gridRows.Count; i++)
            {
                if (_gridRows[i].WorkspaceIndices.Count > maxCols)
                    maxCols = _gridRows[i].WorkspaceIndices.Count;
            }
            return maxCols;
        }

        public OverviewOutcome ToggleViewMode()
        {
            _viewMode = _viewMode == OverviewViewMode.Grid ? OverviewViewMode.List : OverviewViewMode.Grid;
            if (_viewMode == OverviewViewMode.List)
                RefilterWindows();
            return new OverviewOutcome(OverviewOutcomeKind.Updated);
        }

        public OverviewOutcome SelectWorkspaceIndex(int idx)
        {
            if (idx < 0 || idx >= _snapshot.Workspaces.Count || idx == _selectedWsIndex)
                return new OverviewOutcome(OverviewOutcomeKind.None);
            _selectedWsIndex = idx;
            return new OverviewOutcome(OverviewOutcomeKind.Updated);
        }

        public OverviewOutcome SelectWindowIndex(int idx)
        {
            if (idx < 0 || idx >= _filteredWindows.Count || idx == _selectedWinIndex)
                return new OverviewOutcome(OverviewOutcomeKind.None);
            _selectedWinIndex = idx;
            return new OverviewOutcome(OverviewOutcomeKind.Updated);
        }

        public OverviewOutcome ActivateWorkspace(OverviewWorkspace ws)
        {
            if (ws == null)
                return new OverviewOutcome(OverviewOutcomeKind.None);
            if (ws.IsScratchpad)
                return new OverviewOutcome(OverviewOutcomeKind.ToggleScratchpad, ws);
            return new OverviewOutcome(OverviewOutcomeKind.FocusWorkspace, ws);
        }

        public OverviewOutcome HandleKey(string keyName)
        {
            if (string.IsNullOrEmpty(keyName))
                return new OverviewOutcome(OverviewOutcomeKind.None);

            if (keyName == "Tab" || keyName == "CtrlG")
                return ToggleViewMode();

            if (_viewMode == OverviewViewMode.Grid)
                return HandleGridKey(keyName);
            return HandleListKey(keyName);
        }

        public OverviewOutcome HandleChar(char ch)
        {
            if (char.IsControl(ch))
                return new OverviewOutcome(OverviewOutcomeKind.None);

            if (_viewMode == OverviewViewMode.Grid)
            {
                // Hyprland hyprexpo quick-jump: 1-9 ALWAYS jumps directly to workspace 1-9 (even if empty!)
                if (ch >= '1' && ch <= '9')
                {
                    string targetName = ch.ToString();
                    OverviewWorkspace ws = _snapshot.FindWorkspace(targetName);
                    return new OverviewOutcome(OverviewOutcomeKind.FocusWorkspace, ws, null, targetName);
                }
                if (ch == '`' || ch == '~' || ch == '0')
                {
                    OverviewWorkspace sws = _snapshot.FindWorkspace("S");
                    return new OverviewOutcome(OverviewOutcomeKind.ToggleScratchpad, sws, null, "S");
                }

                char low = char.ToLowerInvariant(ch);
                if (low == 'h') return HandleGridKey("Left");
                if (low == 'l') return HandleGridKey("Right");
                if (low == 'k') return HandleGridKey("Up");
                if (low == 'j') return HandleGridKey("Down");

                // Typing '/' or any other letter jumps seamlessly into Fuzzy Window Jumper mode
                _viewMode = OverviewViewMode.List;
                _query = (ch == '/') ? string.Empty : ch.ToString();
                RefilterWindows();
                return new OverviewOutcome(OverviewOutcomeKind.Updated);
            }

            if (_query.Length < 64)
            {
                _query += ch;
                RefilterWindows();
                return new OverviewOutcome(OverviewOutcomeKind.Updated);
            }
            return new OverviewOutcome(OverviewOutcomeKind.None);
        }

        private OverviewOutcome HandleGridKey(string key)
        {
            if (key == "Escape")
                return new OverviewOutcome(OverviewOutcomeKind.Close);

            int n = _snapshot.Workspaces.Count;
            if (n == 0)
                return new OverviewOutcome(OverviewOutcomeKind.None);

            int curRow, curCol;
            FindGridPosition(_selectedWsIndex, out curRow, out curCol);

            if (key == "Right" || key == "CtrlJ")
            {
                _selectedWsIndex = (_selectedWsIndex + 1) % n;
                return new OverviewOutcome(OverviewOutcomeKind.Updated);
            }
            if (key == "Left" || key == "CtrlK")
            {
                _selectedWsIndex = (_selectedWsIndex - 1 + n) % n;
                return new OverviewOutcome(OverviewOutcomeKind.Updated);
            }
            if (key == "Down" && _gridRows.Count > 1)
            {
                int nextRow = (curRow + 1) % _gridRows.Count;
                List<int> rowIndices = _gridRows[nextRow].WorkspaceIndices;
                _selectedWsIndex = rowIndices[Math.Min(curCol, rowIndices.Count - 1)];
                return new OverviewOutcome(OverviewOutcomeKind.Updated);
            }
            if (key == "Up" && _gridRows.Count > 1)
            {
                int prevRow = (curRow - 1 + _gridRows.Count) % _gridRows.Count;
                List<int> rowIndices = _gridRows[prevRow].WorkspaceIndices;
                _selectedWsIndex = rowIndices[Math.Min(curCol, rowIndices.Count - 1)];
                return new OverviewOutcome(OverviewOutcomeKind.Updated);
            }
            if (key == "Enter" && SelectedWorkspace != null)
            {
                return ActivateWorkspace(SelectedWorkspace);
            }
            return new OverviewOutcome(OverviewOutcomeKind.None);
        }

        private void FindGridPosition(int wsIdx, out int rowOut, out int colOut)
        {
            rowOut = 0;
            colOut = 0;
            for (int r = 0; r < _gridRows.Count; r++)
            {
                List<int> row = _gridRows[r].WorkspaceIndices;
                for (int c = 0; c < row.Count; c++)
                {
                    if (row[c] == wsIdx)
                    {
                        rowOut = r;
                        colOut = c;
                        return;
                    }
                }
            }
        }

        private OverviewOutcome HandleListKey(string key)
        {
            if (key == "Escape")
            {
                if (_query.Length > 0)
                {
                    _query = string.Empty;
                    RefilterWindows();
                    return new OverviewOutcome(OverviewOutcomeKind.Updated);
                }
                _viewMode = OverviewViewMode.Grid;
                return new OverviewOutcome(OverviewOutcomeKind.Updated);
            }
            if (key == "Backspace")
            {
                if (_query.Length > 0)
                {
                    _query = _query.Substring(0, _query.Length - 1);
                    RefilterWindows();
                    return new OverviewOutcome(OverviewOutcomeKind.Updated);
                }
                return new OverviewOutcome(OverviewOutcomeKind.None);
            }
            if (key == "CtrlBackspace")
            {
                if (_query.Length > 0)
                {
                    _query = string.Empty;
                    RefilterWindows();
                    return new OverviewOutcome(OverviewOutcomeKind.Updated);
                }
                return new OverviewOutcome(OverviewOutcomeKind.None);
            }

            int n = _filteredWindows.Count;
            if (n > 0)
            {
                if (key == "Down" || key == "CtrlJ")
                {
                    _selectedWinIndex = (_selectedWinIndex + 1) % n;
                    return new OverviewOutcome(OverviewOutcomeKind.Updated);
                }
                if (key == "Up" || key == "CtrlK")
                {
                    _selectedWinIndex = (_selectedWinIndex - 1 + n) % n;
                    return new OverviewOutcome(OverviewOutcomeKind.Updated);
                }
                if (key == "Enter" && SelectedWindow != null)
                    return new OverviewOutcome(OverviewOutcomeKind.FocusWindow, null, SelectedWindow);
                if (key == "CtrlM" && SelectedWindow != null)
                    return new OverviewOutcome(OverviewOutcomeKind.SummonWindow, null, SelectedWindow);
                if (key == "CtrlS" && SelectedWindow != null)
                    return new OverviewOutcome(OverviewOutcomeKind.StashWindow, null, SelectedWindow);
                if (key == "CtrlX" && SelectedWindow != null)
                    return new OverviewOutcome(OverviewOutcomeKind.CloseWindow, null, SelectedWindow);

                if (key.StartsWith("Ctrl") && key.Length == 5 && key[4] >= '1' && key[4] <= '9' && SelectedWindow != null)
                {
                    string wsTarget = key[4].ToString();
                    return new OverviewOutcome(OverviewOutcomeKind.MoveWindowToWorkspace, _snapshot.FindWorkspace(wsTarget), SelectedWindow, wsTarget);
                }
            }
            return new OverviewOutcome(OverviewOutcomeKind.None);
        }

        private void RefilterWindows()
        {
            _filteredEntries.Clear();
            _filteredWindows.Clear();

            string q = _query.Trim();
            if (q.Length == 0)
            {
                for (int i = 0; i < _snapshot.AllWindows.Count; i++)
                {
                    OverviewWindow w = _snapshot.AllWindows[i];
                    _filteredEntries.Add(new FilteredWindowEntry(w, w.HasFocus ? 10 : 0, null, null));
                }
            }
            else
            {
                string[] terms = q.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
                for (int i = 0; i < _snapshot.AllWindows.Count; i++)
                {
                    OverviewWindow w = _snapshot.AllWindows[i];
                    int totalScore = 0;
                    bool allMatched = true;
                    HashSet<int> procIdxSet = new HashSet<int>();
                    HashSet<int> titleIdxSet = new HashSet<int>();

                    for (int t = 0; t < terms.Length; t++)
                    {
                        string term = terms[t];
                        FuzzyMatchResult pm = FuzzyMatcher.Match(term, w.ProcessName);
                        FuzzyMatchResult tm = FuzzyMatcher.Match(term, w.Title);
                        FuzzyMatchResult wm = FuzzyMatcher.Match(term, w.WorkspaceName + " " + w.WorkspaceDisplay);
                        FuzzyMatchResult sm = FuzzyMatcher.Match(term, w.StateType);

                        int best = int.MinValue;
                        int source = 0; // 1=proc, 2=title, 3=ws, 4=state
                        if (pm.Matched && pm.Score + 45 > best) { best = pm.Score + 45; source = 1; }
                        if (tm.Matched && tm.Score + 25 > best) { best = tm.Score + 25; source = 2; }
                        if (wm.Matched && wm.Score > best) { best = wm.Score; source = 3; }
                        if (sm.Matched && sm.Score - 15 > best) { best = sm.Score - 15; source = 4; }

                        if (source == 0)
                        {
                            allMatched = false;
                            break;
                        }

                        totalScore += best;
                        if (pm.Matched)
                            for (int k = 0; k < pm.MatchIndices.Length; k++) procIdxSet.Add(pm.MatchIndices[k]);
                        if (tm.Matched)
                            for (int k = 0; k < tm.MatchIndices.Length; k++) titleIdxSet.Add(tm.MatchIndices[k]);
                    }

                    if (allMatched)
                    {
                        if (w.HasFocus) totalScore += 18;
                        if (string.Equals(w.WorkspaceName, _snapshot.FocusedWorkspaceName, StringComparison.OrdinalIgnoreCase))
                            totalScore += 8;

                        int[] pArr = ToSortedArray(procIdxSet);
                        int[] tArr = ToSortedArray(titleIdxSet);
                        _filteredEntries.Add(new FilteredWindowEntry(w, totalScore, pArr, tArr));
                    }
                }

                _filteredEntries.Sort(delegate(FilteredWindowEntry a, FilteredWindowEntry b)
                {
                    int cmp = b.Score.CompareTo(a.Score);
                    if (cmp != 0) return cmp;
                    return string.Compare(a.Window.ProcessName, b.Window.ProcessName, StringComparison.OrdinalIgnoreCase);
                });
            }

            for (int i = 0; i < _filteredEntries.Count; i++)
                _filteredWindows.Add(_filteredEntries[i].Window);

            if (_filteredWindows.Count == 0)
            {
                _selectedWinIndex = -1;
                return;
            }
            _selectedWinIndex = 0;
            if (q.Length == 0)
            {
                for (int i = 0; i < _filteredWindows.Count; i++)
                {
                    if (_filteredWindows[i].HasFocus)
                    {
                        _selectedWinIndex = i;
                        break;
                    }
                }
            }
        }

        private static int[] ToSortedArray(HashSet<int> set)
        {
            if (set == null || set.Count == 0) return new int[0];
            int[] arr = new int[set.Count];
            set.CopyTo(arr);
            Array.Sort(arr);
            return arr;
        }
    }
}
