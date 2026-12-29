using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Web.Script.Serialization;

namespace GlazeWorkspaceOverview
{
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
        FocusWindow,
        SummonWindow,
        StashWindow,
        CloseWindow,
        Close
    }

    public sealed class OverviewOutcome
    {
        public OverviewOutcomeKind Kind { get; private set; }
        public OverviewWorkspace Workspace { get; private set; }
        public OverviewWindow Window { get; private set; }

        public OverviewOutcome(OverviewOutcomeKind kind, OverviewWorkspace ws = null, OverviewWindow win = null)
        {
            Kind = kind;
            Workspace = ws;
            Window = win;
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
        public List<OverviewWindow> Windows { get; private set; }

        public OverviewWorkspace(
            string name, string displayName, int monitorIndex,
            int monX, int monY, int monW, int monH,
            bool hasFocus, bool isDisplayed, List<OverviewWindow> windows)
        {
            Name = name ?? string.Empty;
            DisplayName = string.IsNullOrWhiteSpace(displayName) ? Name : displayName;
            MonitorIndex = monitorIndex;
            MonitorX = monX; MonitorY = monY;
            MonitorWidth = Math.Max(1, monW);
            MonitorHeight = Math.Max(1, monH);
            HasFocus = hasFocus;
            IsDisplayed = isDisplayed;
            Windows = windows ?? new List<OverviewWindow>();
        }
    }

    public sealed class OverviewSnapshot
    {
        public List<OverviewWorkspace> Workspaces { get; private set; }
        public List<OverviewWindow> AllWindows { get; private set; }
        public string FocusedWorkspaceName { get; private set; }

        public OverviewSnapshot(List<OverviewWorkspace> workspaces, List<OverviewWindow> allWindows, string focusedWs)
        {
            Workspaces = workspaces ?? new List<OverviewWorkspace>();
            AllWindows = allWindows ?? new List<OverviewWindow>();
            FocusedWorkspaceName = focusedWs ?? string.Empty;
        }

        public OverviewWorkspace FindWorkspace(string name)
        {
            for (int i = 0; i < Workspaces.Count; i++)
            {
                if (string.Equals(Workspaces[i].Name, name, StringComparison.OrdinalIgnoreCase))
                    return Workspaces[i];
            }
            return null;
        }
    }

    public static class OverviewParser
    {
        public static OverviewSnapshot ParseMonitors(string json)
        {
            List<OverviewWorkspace> workspaces = new List<OverviewWorkspace>();
            List<OverviewWindow> allWindows = new List<OverviewWindow>();
            string focusedWs = string.Empty;

            if (string.IsNullOrWhiteSpace(json))
                return new OverviewSnapshot(workspaces, allWindows, focusedWs);

            try
            {
                JavaScriptSerializer ser = new JavaScriptSerializer();
                ser.MaxJsonLength = 16 * 1024 * 1024;
                Dictionary<string, object> root = ser.DeserializeObject(json) as Dictionary<string, object>;
                if (root == null) return new OverviewSnapshot(workspaces, allWindows, focusedWs);
                Dictionary<string, object> data = GetDict(root, "data") ?? root;
                IEnumerable monitors = GetArray(data, "monitors");
                if (monitors == null) return new OverviewSnapshot(workspaces, allWindows, focusedWs);

                int monIdx = 0;
                foreach (object monObj in monitors)
                {
                    Dictionary<string, object> mon = monObj as Dictionary<string, object>;
                    if (mon == null) continue;

                    int monX = GetInt(mon, "x");
                    int monY = GetInt(mon, "y");
                    int monW = Math.Max(1, GetInt(mon, "width"));
                    int monH = Math.Max(1, GetInt(mon, "height"));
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
                                focusedWs = name;

                            // Show workspaces that are populated OR currently displayed/focused
                            if (wins.Count > 0 || isDisplayed || hasFocus)
                            {
                                workspaces.Add(new OverviewWorkspace(name, displayName, monIdx, monX, monY, monW, monH, hasFocus, isDisplayed, wins));
                            }
                            allWindows.AddRange(wins);
                        }
                    }
                    monIdx++;
                }

                workspaces.Sort(CompareWorkspaces);
            }
            catch
            {
            }

            return new OverviewSnapshot(workspaces, allWindows, focusedWs);
        }

        private static int CompareWorkspaces(OverviewWorkspace a, OverviewWorkspace b)
        {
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
    }

    public sealed class OverviewController
    {
        private OverviewSnapshot _snapshot;
        private readonly List<OverviewWindow> _filteredWindows = new List<OverviewWindow>();
        private OverviewViewMode _viewMode = OverviewViewMode.Grid;
        private int _selectedWsIndex;
        private int _selectedWinIndex;
        private string _query = string.Empty;

        public OverviewSnapshot Snapshot { get { return _snapshot; } }
        public IList<OverviewWorkspace> Workspaces { get { return _snapshot.Workspaces; } }
        public IList<OverviewWindow> FilteredWindows { get { return _filteredWindows; } }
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

        public OverviewController(OverviewSnapshot snapshot)
        {
            LoadSnapshot(snapshot);
        }

        public void LoadSnapshot(OverviewSnapshot snapshot)
        {
            _snapshot = snapshot ?? new OverviewSnapshot(new List<OverviewWorkspace>(), new List<OverviewWindow>(), string.Empty);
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

        public int ComputeGridColumns()
        {
            int n = _snapshot.Workspaces.Count;
            if (n <= 1) return 1;
            if (n <= 4) return 2;
            if (n <= 6) return 3;
            return 4;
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
                // Hyprland hyprexpo quick-jump: 1-9 jumps directly to workspace; h/j/k/l navigates grid; '/' switches to fuzzy list
                if (ch >= '1' && ch <= '9')
                {
                    OverviewWorkspace ws = _snapshot.FindWorkspace(ch.ToString());
                    if (ws != null)
                        return new OverviewOutcome(OverviewOutcomeKind.FocusWorkspace, ws);
                    return new OverviewOutcome(OverviewOutcomeKind.None);
                }
                char low = char.ToLowerInvariant(ch);
                if (low == 'h') return HandleGridKey("Left");
                if (low == 'l') return HandleGridKey("Right");
                if (low == 'k') return HandleGridKey("Up");
                if (low == 'j') return HandleGridKey("Down");

                // Typing '/' or any other search letter jumps smoothly into Fuzzy Window Jumper mode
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

            int cols = ComputeGridColumns();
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
            if (key == "Down")
            {
                int next = _selectedWsIndex + cols;
                if (next < n) _selectedWsIndex = next;
                return new OverviewOutcome(OverviewOutcomeKind.Updated);
            }
            if (key == "Up")
            {
                int prev = _selectedWsIndex - cols;
                if (prev >= 0) _selectedWsIndex = prev;
                return new OverviewOutcome(OverviewOutcomeKind.Updated);
            }
            if (key == "Enter" && SelectedWorkspace != null)
            {
                return new OverviewOutcome(OverviewOutcomeKind.FocusWorkspace, SelectedWorkspace);
            }
            return new OverviewOutcome(OverviewOutcomeKind.None);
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
            }
            return new OverviewOutcome(OverviewOutcomeKind.None);
        }

        private void RefilterWindows()
        {
            _filteredWindows.Clear();
            string q = _query.Trim().ToLowerInvariant();
            if (q.Length == 0)
            {
                _filteredWindows.AddRange(_snapshot.AllWindows);
            }
            else
            {
                string[] terms = q.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
                for (int i = 0; i < _snapshot.AllWindows.Count; i++)
                {
                    OverviewWindow w = _snapshot.AllWindows[i];
                    string hay = (w.WorkspaceName + " " + w.WorkspaceDisplay + " " + w.ProcessName + " " + w.Title + " " + w.StateType).ToLowerInvariant();
                    bool match = true;
                    for (int t = 0; t < terms.Length; t++)
                    {
                        if (hay.IndexOf(terms[t], StringComparison.Ordinal) < 0)
                        {
                            match = false;
                            break;
                        }
                    }
                    if (match)
                        _filteredWindows.Add(w);
                }
            }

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
    }
}
