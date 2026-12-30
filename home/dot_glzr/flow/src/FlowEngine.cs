using System;
using System.Collections;
using System.Collections.Generic;
using System.Web.Script.Serialization;

namespace GlazeFlow
{
    public sealed class FlowWindow
    {
        public string Id;
        public string ProcessName;
        public string WorkspaceName;
        public bool HasFocus;
    }

    public sealed class StashedWindow
    {
        public string Id { get; set; }
        public string Workspace { get; set; }
    }

    public sealed class DeepWorkState
    {
        public bool Active { get; set; }
        public string PrevDndProfile { get; set; }
        public List<StashedWindow> Stashed { get; set; }

        public DeepWorkState()
        {
            Stashed = new List<StashedWindow>();
        }
    }

    public sealed class FocusOrSpawnPlan
    {
        public string FocusContainerId;
        public bool ShouldSpawn;
    }

    public sealed class DeepWorkPlan
    {
        public bool NextActive;
        public string TargetDndProfile;
        public List<string> Commands;
        public DeepWorkState NextState;

        public DeepWorkPlan()
        {
            Commands = new List<string>();
        }
    }

    public static class FlowEngine
    {
        public const string DndUnrestricted = "Microsoft.QuietHoursProfile.Unrestricted";
        public const string DndPriorityOnly = "Microsoft.QuietHoursProfile.PriorityOnly";

        public static readonly string[] DefaultDistractionProcesses = new[]
        {
            "Discord",
            "Vesktop",
            "WhatsApp",
            "Telegram",
            "Slack",
            "Teams",
            "ms-teams"
        };

        public static List<FlowWindow> ParseWindowsFromMonitorsJson(string json)
        {
            List<FlowWindow> result = new List<FlowWindow>();
            if (string.IsNullOrWhiteSpace(json))
                return result;

            JavaScriptSerializer serializer = new JavaScriptSerializer { MaxJsonLength = 16 * 1024 * 1024 };
            IDictionary<string, object> root = serializer.DeserializeObject(json) as IDictionary<string, object>;
            if (root == null)
                return result;

            IDictionary<string, object> data = GetDict(root, "data");
            if (data == null)
                return result;

            IEnumerable monitors = GetEnumerable(data, "monitors");
            if (monitors == null)
                return result;

            foreach (object monObj in monitors)
            {
                IDictionary<string, object> mon = monObj as IDictionary<string, object>;
                if (mon == null) continue;
                IEnumerable workspaces = GetEnumerable(mon, "children");
                if (workspaces == null) continue;
                foreach (object wsObj in workspaces)
                {
                    IDictionary<string, object> ws = wsObj as IDictionary<string, object>;
                    if (ws == null) continue;
                    string wsName = GetString(ws, "name") ?? "";
                    CollectWindowsRecursive(ws, wsName, result);
                }
            }

            return result;
        }

        private static void CollectWindowsRecursive(IDictionary<string, object> node, string wsName, List<FlowWindow> acc)
        {
            if (node == null) return;
            string type = GetString(node, "type");
            if (string.Equals(type, "window", StringComparison.OrdinalIgnoreCase))
            {
                string id = GetString(node, "id");
                if (!string.IsNullOrWhiteSpace(id))
                {
                    acc.Add(new FlowWindow
                    {
                        Id = id,
                        ProcessName = GetString(node, "processName") ?? "",
                        WorkspaceName = wsName,
                        HasFocus = GetBool(node, "hasFocus")
                    });
                }
                return;
            }

            IEnumerable children = GetEnumerable(node, "children");
            if (children == null) return;
            foreach (object childObj in children)
            {
                IDictionary<string, object> child = childObj as IDictionary<string, object>;
                if (child != null)
                {
                    CollectWindowsRecursive(child, wsName, acc);
                }
            }
        }

        public static FocusOrSpawnPlan PlanFocusOrSpawn(IList<FlowWindow> windows, IList<string> processNames)
        {
            List<FlowWindow> matches = new List<FlowWindow>();
            if (windows != null && processNames != null)
            {
                foreach (FlowWindow w in windows)
                {
                    if (w == null || string.IsNullOrWhiteSpace(w.Id)) continue;
                    if (MatchesAnyProcess(w.ProcessName, processNames))
                        matches.Add(w);
                }
            }

            if (matches.Count == 0)
            {
                return new FocusOrSpawnPlan { ShouldSpawn = true, FocusContainerId = null };
            }

            int focusedIndex = -1;
            for (int i = 0; i < matches.Count; i++)
            {
                if (matches[i].HasFocus)
                {
                    focusedIndex = i;
                    break;
                }
            }

            if (focusedIndex < 0)
            {
                return new FocusOrSpawnPlan { ShouldSpawn = false, FocusContainerId = matches[0].Id };
            }

            if (matches.Count == 1)
            {
                return new FocusOrSpawnPlan { ShouldSpawn = false, FocusContainerId = null };
            }

            int nextIdx = (focusedIndex + 1) % matches.Count;
            return new FocusOrSpawnPlan { ShouldSpawn = false, FocusContainerId = matches[nextIdx].Id };
        }

        public static DeepWorkPlan PlanDeepWorkToggle(
            IList<FlowWindow> windows,
            DeepWorkState currentState,
            string currentDndProfile,
            string scratchWorkspace = "S",
            IList<string> distractionProcesses = null)
        {
            IList<string> distractions = distractionProcesses ?? DefaultDistractionProcesses;
            DeepWorkState prev = currentState ?? new DeepWorkState();

            if (!prev.Active)
            {
                DeepWorkState nextState = new DeepWorkState
                {
                    Active = true,
                    PrevDndProfile = string.IsNullOrWhiteSpace(currentDndProfile) ? DndUnrestricted : currentDndProfile
                };
                DeepWorkPlan plan = new DeepWorkPlan
                {
                    NextActive = true,
                    TargetDndProfile = DndPriorityOnly,
                    NextState = nextState
                };

                if (windows != null)
                {
                    foreach (FlowWindow w in windows)
                    {
                        if (w == null || string.IsNullOrWhiteSpace(w.Id)) continue;
                        if (string.Equals(w.WorkspaceName, scratchWorkspace, StringComparison.Ordinal)) continue;
                        if (!MatchesAnyProcess(w.ProcessName, distractions)) continue;

                        nextState.Stashed.Add(new StashedWindow
                        {
                            Id = w.Id,
                            Workspace = string.IsNullOrWhiteSpace(w.WorkspaceName) ? "7" : w.WorkspaceName
                        });
                        plan.Commands.Add(string.Format("command move --container-id {0} --workspace {1}", w.Id, scratchWorkspace));
                    }
                }
                return plan;
            }
            else
            {
                DeepWorkState nextState = new DeepWorkState
                {
                    Active = false,
                    PrevDndProfile = null
                };
                DeepWorkPlan plan = new DeepWorkPlan
                {
                    NextActive = false,
                    TargetDndProfile = string.IsNullOrWhiteSpace(prev.PrevDndProfile) ? DndUnrestricted : prev.PrevDndProfile,
                    NextState = nextState
                };

                Dictionary<string, FlowWindow> liveById = new Dictionary<string, FlowWindow>(StringComparer.Ordinal);
                if (windows != null)
                {
                    foreach (FlowWindow w in windows)
                    {
                        if (w != null && !string.IsNullOrWhiteSpace(w.Id))
                            liveById[w.Id] = w;
                    }
                }

                if (prev.Stashed != null)
                {
                    foreach (StashedWindow sw in prev.Stashed)
                    {
                        if (sw == null || string.IsNullOrWhiteSpace(sw.Id) || string.IsNullOrWhiteSpace(sw.Workspace))
                            continue;
                        FlowWindow live;
                        if (liveById.TryGetValue(sw.Id, out live) &&
                            string.Equals(live.WorkspaceName, scratchWorkspace, StringComparison.Ordinal))
                        {
                            plan.Commands.Add(string.Format("command move --container-id {0} --workspace {1}", sw.Id, sw.Workspace));
                        }
                    }
                }

                return plan;
            }
        }

        private static bool MatchesAnyProcess(string processName, IList<string> targets)
        {
            if (string.IsNullOrWhiteSpace(processName) || targets == null)
                return false;
            string clean = processName.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)
                ? processName.Substring(0, processName.Length - 4)
                : processName;
            foreach (string t in targets)
            {
                if (string.Equals(clean, t, StringComparison.OrdinalIgnoreCase))
                    return true;
            }
            return false;
        }

        private static IDictionary<string, object> GetDict(IDictionary<string, object> d, string key)
        {
            object v;
            return (d != null && d.TryGetValue(key, out v)) ? v as IDictionary<string, object> : null;
        }

        private static IEnumerable GetEnumerable(IDictionary<string, object> d, string key)
        {
            object v;
            return (d != null && d.TryGetValue(key, out v)) ? v as IEnumerable : null;
        }

        private static string GetString(IDictionary<string, object> d, string key)
        {
            object v;
            return (d != null && d.TryGetValue(key, out v) && v != null) ? v.ToString() : null;
        }

        private static bool GetBool(IDictionary<string, object> d, string key)
        {
            object v;
            if (d != null && d.TryGetValue(key, out v) && v is bool)
                return (bool)v;
            return false;
        }
    }
}
