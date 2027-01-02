using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Web.Script.Serialization;

namespace GlazeWindowAnimations
{
    public sealed class WorkspaceFocusHistory
    {
        private readonly object _gate = new object();
        private string _currentWorkspace;
        private string _previousWorkspace;

        public string CurrentWorkspace
        {
            get
            {
                lock (_gate)
                {
                    return _currentWorkspace;
                }
            }
        }

        public string PreviousWorkspace
        {
            get
            {
                lock (_gate)
                {
                    return _previousWorkspace;
                }
            }
        }

        public static bool IsIgnoredWorkspace(string workspaceName)
        {
            if (string.IsNullOrWhiteSpace(workspaceName))
                return true;

            // Dedicated scratchpad workspace ("S") should never become the Alt+D recent target.
            return string.Equals(workspaceName.Trim(), "S", StringComparison.OrdinalIgnoreCase);
        }

        public void RecordFocusedWorkspace(string workspaceName)
        {
            if (IsIgnoredWorkspace(workspaceName))
                return;

            string normalized = workspaceName.Trim();
            lock (_gate)
            {
                if (string.Equals(_currentWorkspace, normalized, StringComparison.OrdinalIgnoreCase))
                    return;

                if (!string.IsNullOrEmpty(_currentWorkspace))
                    _previousWorkspace = _currentWorkspace;

                _currentWorkspace = normalized;
            }
        }

        public string ResolveRecentTarget(string liveCurrentWorkspace)
        {
            if (!IsIgnoredWorkspace(liveCurrentWorkspace))
                RecordFocusedWorkspace(liveCurrentWorkspace);

            string liveNormalized = string.IsNullOrWhiteSpace(liveCurrentWorkspace)
                ? null
                : liveCurrentWorkspace.Trim();

            lock (_gate)
            {
                if (string.IsNullOrEmpty(_previousWorkspace))
                    return null;

                if (!string.IsNullOrEmpty(liveNormalized) &&
                    string.Equals(_previousWorkspace, liveNormalized, StringComparison.OrdinalIgnoreCase))
                {
                    return null;
                }

                return _previousWorkspace;
            }
        }

        public static string BuildFocusWorkspaceCommand(string workspaceName)
        {
            if (string.IsNullOrWhiteSpace(workspaceName))
                return null;

            string trimmed = workspaceName.Trim();
            if (trimmed.IndexOf(' ') >= 0)
                return "command focus --workspace \"" + trimmed.Replace("\"", "\\\"") + "\"";

            return "command focus --workspace " + trimmed;
        }

        public static bool TryParseFocusedWorkspaceFromFocusChangedEvent(
            string json,
            out string workspaceName,
            out bool needsWorkspaceQuery)
        {
            workspaceName = null;
            needsWorkspaceQuery = false;

            if (string.IsNullOrWhiteSpace(json) ||
                json.IndexOf("\"event_subscription\"", StringComparison.Ordinal) < 0 ||
                json.IndexOf("\"focus_changed\"", StringComparison.Ordinal) < 0)
            {
                return false;
            }

            try
            {
                JavaScriptSerializer serializer = new JavaScriptSerializer();
                serializer.MaxJsonLength = 8 * 1024 * 1024;
                Dictionary<string, object> root = serializer.DeserializeObject(json) as Dictionary<string, object>;
                if (root == null)
                    return false;

                Dictionary<string, object> data = GetDict(root, "data");
                if (data == null)
                    return false;

                if (!string.Equals(GetString(data, "eventType"), "focus_changed", StringComparison.Ordinal))
                    return false;

                Dictionary<string, object> focused = GetDict(data, "focusedContainer");
                if (focused == null)
                    return false;

                string containerType = GetString(focused, "type");
                if (string.Equals(containerType, "workspace", StringComparison.OrdinalIgnoreCase))
                {
                    string name = GetString(focused, "name");
                    if (!IsIgnoredWorkspace(name))
                    {
                        workspaceName = name.Trim();
                        return true;
                    }
                    return false;
                }

                if (string.Equals(containerType, "window", StringComparison.OrdinalIgnoreCase))
                {
                    needsWorkspaceQuery = true;
                    return true;
                }
            }
            catch
            {
            }

            return false;
        }

        public static bool TryParseFocusedWorkspaceFromQueryWorkspaces(string json, out string workspaceName)
        {
            workspaceName = null;

            if (string.IsNullOrWhiteSpace(json) ||
                json.IndexOf("\"workspaces\"", StringComparison.Ordinal) < 0)
            {
                return false;
            }

            try
            {
                JavaScriptSerializer serializer = new JavaScriptSerializer();
                serializer.MaxJsonLength = 8 * 1024 * 1024;
                Dictionary<string, object> root = serializer.DeserializeObject(json) as Dictionary<string, object>;
                if (root == null)
                    return false;

                Dictionary<string, object> data = GetDict(root, "data") ?? root;
                IEnumerable workspaces = GetArray(data, "workspaces");
                if (workspaces == null)
                    return false;

                foreach (object item in workspaces)
                {
                    Dictionary<string, object> ws = item as Dictionary<string, object>;
                    if (ws == null)
                        continue;

                    if (GetBool(ws, "hasFocus"))
                    {
                        string name = GetString(ws, "name");
                        if (!IsIgnoredWorkspace(name))
                        {
                            workspaceName = name.Trim();
                            return true;
                        }
                    }
                }
            }
            catch
            {
            }

            return false;
        }

        private static Dictionary<string, object> GetDict(Dictionary<string, object> dict, string key)
        {
            object val;
            if (dict != null && dict.TryGetValue(key, out val))
                return val as Dictionary<string, object>;
            return null;
        }

        private static IEnumerable GetArray(Dictionary<string, object> dict, string key)
        {
            object val;
            if (dict != null && dict.TryGetValue(key, out val) && !(val is string))
                return val as IEnumerable;
            return null;
        }

        private static string GetString(Dictionary<string, object> dict, string key)
        {
            object val;
            if (dict != null && dict.TryGetValue(key, out val) && val != null)
                return Convert.ToString(val, CultureInfo.InvariantCulture);
            return string.Empty;
        }

        private static bool GetBool(Dictionary<string, object> dict, string key)
        {
            object val;
            if (dict != null && dict.TryGetValue(key, out val) && val is bool)
                return (bool)val;
            return false;
        }
    }
}
