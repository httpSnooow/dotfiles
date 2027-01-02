using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Web.Script.Serialization;

namespace GlazeInactiveDim
{
    public sealed class InactiveDimConfig
    {
        public bool Enabled { get; set; }
        public bool HideNativeBorders { get; set; }
        public double InactiveOpacity { get; set; }
        public string IpcUri { get; set; }
        public bool SkipFullscreen { get; set; }
        public HashSet<string> SkipProcesses { get; set; }
        public List<string> SkipTitleKeywords { get; set; }

        internal InactiveDimConfig WithFocus(FocusOptions focus)
        {
            var result = (InactiveDimConfig)MemberwiseClone();
            result.Enabled = Enabled && focus.Dim > 0;
            result.HideNativeBorders = focus.Marker != "borders";
            result.InactiveOpacity = 1.0 - focus.Dim / 100.0;
            return result;
        }

        public byte TargetAlphaByte
        {
            get
            {
                double clamped = Math.Max(0.45, Math.Min(1.0, InactiveOpacity));
                return (byte)Math.Round(clamped * 255.0);
            }
        }

        public static InactiveDimConfig CreateDefault()
        {
            return new InactiveDimConfig
            {
                Enabled = true,
                InactiveOpacity = 0.90,
                IpcUri = "ws://127.0.0.1:6123",
                SkipFullscreen = true,
                SkipProcesses = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
                {
                    "wezterm-gui", "mpv", "vlc", "obs64", "obs",
                    "yasb", "tacky-borders", "Flow.Launcher", "copyq",
                    "flameshot", "QuickLook", "mousemaster", "AutoHideMouseCursor",
                    "glazewm-daemon", "glazewm-osd", "glazewm-power-menu",
                    "glazewm-palette-switcher", "glazewm-window-animations",
                    "glazewm-focus-trail", "glazewm-inactive-dim"
                },
                SkipTitleKeywords = new List<string>
                {
                    "YouTube", "Twitch", "Netflix", "Prime Video", "Disney+",
                    "HBO", "Crunchyroll", "Picture-in-Picture",
                    "Google Meet", "Zoom", "Microsoft Teams"
                }
            };
        }

        public static InactiveDimConfig LoadFromFile(string path)
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
                return CreateDefault();
            try
            {
                return LoadFromJson(File.ReadAllText(path));
            }
            catch
            {
                return CreateDefault();
            }
        }

        public static InactiveDimConfig LoadFromJson(string json)
        {
            InactiveDimConfig cfg = CreateDefault();
            if (string.IsNullOrWhiteSpace(json))
                return cfg;

            try
            {
                JavaScriptSerializer ser = new JavaScriptSerializer();
                Dictionary<string, object> root = ser.DeserializeObject(json) as Dictionary<string, object>;
                if (root == null)
                    return cfg;

                object val;
                if (TryGet(root, "enabled", out val) && val is bool)
                    cfg.Enabled = (bool)val;

                if (TryGet(root, "inactiveOpacity", out val))
                {
                    double op;
                    if (TryToDouble(val, out op))
                        cfg.InactiveOpacity = Math.Max(0.45, Math.Min(1.0, op));
                }

                if (TryGet(root, "ipcUri", out val) && val is string && !string.IsNullOrWhiteSpace((string)val))
                    cfg.IpcUri = ((string)val).Trim();

                if (TryGet(root, "skipFullscreen", out val) && val is bool)
                    cfg.SkipFullscreen = (bool)val;

                if (TryGet(root, "skipProcesses", out val) && val is IEnumerable && !(val is string))
                {
                    HashSet<string> set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    foreach (object item in (IEnumerable)val)
                    {
                        string s = item as string;
                        if (!string.IsNullOrWhiteSpace(s))
                            set.Add(s.Trim());
                    }
                    cfg.SkipProcesses = set;
                }

                if (TryGet(root, "skipTitleKeywords", out val) && val is IEnumerable && !(val is string))
                {
                    List<string> list = new List<string>();
                    foreach (object item in (IEnumerable)val)
                    {
                        string s = item as string;
                        if (!string.IsNullOrWhiteSpace(s))
                            list.Add(s.Trim());
                    }
                    cfg.SkipTitleKeywords = list;
                }
            }
            catch
            {
                return CreateDefault();
            }

            return cfg;
        }

        private static bool TryGet(Dictionary<string, object> dict, string key, out object value)
        {
            if (dict.TryGetValue(key, out value))
                return true;
            foreach (KeyValuePair<string, object> kv in dict)
            {
                if (string.Equals(kv.Key, key, StringComparison.OrdinalIgnoreCase))
                {
                    value = kv.Value;
                    return true;
                }
            }
            value = null;
            return false;
        }

        private static bool TryToDouble(object raw, out double val)
        {
            val = 0.90;
            if (raw == null) return false;
            try
            {
                val = Convert.ToDouble(raw, CultureInfo.InvariantCulture);
                return !double.IsNaN(val) && !double.IsInfinity(val);
            }
            catch
            {
                return false;
            }
        }
    }

    public sealed class DimWindowNode
    {
        public IntPtr Handle { get; private set; }
        public string ProcessName { get; private set; }
        public string Title { get; private set; }
        public string StateType { get; private set; }
        public string DisplayState { get; private set; }
        public bool HasFocus { get; private set; }

        public bool IsShown
        {
            get
            {
                return string.Equals(DisplayState, "shown", StringComparison.OrdinalIgnoreCase) ||
                       string.Equals(DisplayState, "showing", StringComparison.OrdinalIgnoreCase);
            }
        }

        public bool IsFullscreen
        {
            get { return string.Equals(StateType, "fullscreen", StringComparison.OrdinalIgnoreCase); }
        }

        public bool IsMinimized
        {
            get { return string.Equals(StateType, "minimized", StringComparison.OrdinalIgnoreCase); }
        }

        public DimWindowNode(IntPtr handle, string processName, string title, string stateType, string displayState, bool hasFocus)
        {
            Handle = handle;
            ProcessName = processName ?? string.Empty;
            Title = title ?? string.Empty;
            StateType = stateType ?? string.Empty;
            DisplayState = displayState ?? string.Empty;
            HasFocus = hasFocus;
        }
    }

    public static class DimPolicy
    {
        public static bool ShouldDim(DimWindowNode window, InactiveDimConfig config)
        {
            if (window == null || config == null || !config.Enabled)
                return false;
            if (window.Handle == IntPtr.Zero || config.TargetAlphaByte >= 254)
                return false;
            if (window.HasFocus || !window.IsShown || window.IsMinimized)
                return false;
            if (config.SkipFullscreen && window.IsFullscreen)
                return false;

            if (config.SkipProcesses != null && config.SkipProcesses.Contains(window.ProcessName))
                return false;

            if (config.SkipTitleKeywords != null && !string.IsNullOrEmpty(window.Title))
            {
                for (int i = 0; i < config.SkipTitleKeywords.Count; i++)
                {
                    string kw = config.SkipTitleKeywords[i];
                    if (!string.IsNullOrEmpty(kw) &&
                        window.Title.IndexOf(kw, StringComparison.OrdinalIgnoreCase) >= 0)
                        return false;
                }
            }

            return true;
        }
    }

    public static class GlazeDimParser
    {
        public static List<DimWindowNode> ParseVisibleWindows(string monitorsJson)
        {
            return ParseWindows(monitorsJson, true);
        }

        public static List<DimWindowNode> ParseAllWindows(string monitorsJson)
        {
            return ParseWindows(monitorsJson, false);
        }

        private static List<DimWindowNode> ParseWindows(string monitorsJson, bool onlyDisplayed)
        {
            List<DimWindowNode> result = new List<DimWindowNode>();
            if (string.IsNullOrWhiteSpace(monitorsJson))
                return result;

            try
            {
                JavaScriptSerializer ser = new JavaScriptSerializer();
                ser.MaxJsonLength = 16 * 1024 * 1024;
                Dictionary<string, object> root = ser.DeserializeObject(monitorsJson) as Dictionary<string, object>;
                if (root == null) return result;
                Dictionary<string, object> data = GetDict(root, "data") ?? root;
                IEnumerable monitors = GetArray(data, "monitors");
                if (monitors == null) return result;

                foreach (object monObj in monitors)
                {
                    Dictionary<string, object> mon = monObj as Dictionary<string, object>;
                    if (mon == null) continue;
                    IEnumerable workspaces = GetArray(mon, "children");
                    if (workspaces == null) continue;
                    foreach (object wsObj in workspaces)
                    {
                        Dictionary<string, object> ws = wsObj as Dictionary<string, object>;
                        if (ws == null || (onlyDisplayed && !GetBool(ws, "isDisplayed"))) continue;
                        CollectWindows(ws, result);
                    }
                }
            }
            catch
            {
            }

            return result;
        }

        private static void CollectWindows(Dictionary<string, object> container, List<DimWindowNode> output)
        {
            IEnumerable children = GetArray(container, "children");
            if (children == null) return;
            foreach (object childObj in children)
            {
                Dictionary<string, object> child = childObj as Dictionary<string, object>;
                if (child == null) continue;
                string type = GetString(child, "type");
                if (string.Equals(type, "window", StringComparison.OrdinalIgnoreCase))
                {
                    long h = GetLong(child, "handle");
                    IntPtr hwnd = h != 0 ? new IntPtr(h) : IntPtr.Zero;
                    string proc = GetString(child, "processName");
                    string title = GetString(child, "title");
                    string displayState = GetString(child, "displayState");
                    bool hasFocus = GetBool(child, "hasFocus");
                    string stateType = string.Empty;
                    Dictionary<string, object> st = GetDict(child, "state");
                    if (st != null) stateType = GetString(st, "type");
                    output.Add(new DimWindowNode(hwnd, proc, title, stateType, displayState, hasFocus));
                }
                else
                {
                    CollectWindows(child, output);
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
        private static long GetLong(Dictionary<string, object> d, string k)
        {
            object v;
            if (d == null || !d.TryGetValue(k, out v) || v == null) return 0;
            if (v is int) return (int)v;
            if (v is long) return (long)v;
            long parsed;
            return long.TryParse(Convert.ToString(v, CultureInfo.InvariantCulture), NumberStyles.Integer, CultureInfo.InvariantCulture, out parsed) ? parsed : 0;
        }
    }
}
