using System;
using System.Collections.Generic;

namespace GlazeScratchpad
{
    public static class ScratchpadEngine
    {
        public static ScratchpadPlan PlanStash(
            GlazeTreeSnapshot tree,
            ScratchpadState currentState,
            ScratchpadOptions options)
        {
            ScratchpadOptions opts = options ?? ScratchpadOptions.CreateDefault();
            ScratchpadState next = ReconcileState(tree, currentState, opts.ScratchWorkspace);

            if (tree == null)
                return new ScratchpadPlan(new List<string>(), next);

            WorkspaceSnapshot focusedWs = tree.FindFocusedWorkspace();
            if (focusedWs == null)
                return new ScratchpadPlan(new List<string>(), next);

            if (string.Equals(focusedWs.Name, opts.ScratchWorkspace, StringComparison.Ordinal))
                return new ScratchpadPlan(new List<string>(), next);

            WindowSnapshot focusedWin = tree.FindFocusedWindowIn(focusedWs);
            if (focusedWin == null || string.IsNullOrWhiteSpace(focusedWin.Id))
                return new ScratchpadPlan(new List<string>(), next);

            PromoteToTop(next.Stack, focusedWin.Id);
            if (string.Equals(next.ActiveWindowId, focusedWin.Id, StringComparison.Ordinal))
            {
                next.ActiveWindowId = null;
                next.PreviousFocusId = null;
            }

            List<string> commands = new List<string>
            {
                BuildMoveCommand(focusedWin.Id, opts.ScratchWorkspace)
            };

            return new ScratchpadPlan(commands, next);
        }

        public static ScratchpadPlan PlanToggle(
            GlazeTreeSnapshot tree,
            ScratchpadState currentState,
            ScratchpadOptions options)
        {
            ScratchpadOptions opts = options ?? ScratchpadOptions.CreateDefault();
            ScratchpadState next = ReconcileState(tree, currentState, opts.ScratchWorkspace);

            if (tree == null)
                return new ScratchpadPlan(new List<string>(), next);

            WorkspaceSnapshot focusedWs = tree.FindFocusedWorkspace();
            if (focusedWs == null)
                return new ScratchpadPlan(new List<string>(), next);

            // If user somehow landed on the scratch workspace itself, jump back cleanly
            if (string.Equals(focusedWs.Name, opts.ScratchWorkspace, StringComparison.Ordinal))
            {
                return new ScratchpadPlan(
                    new List<string> { "command focus --recent-workspace" },
                    next);
            }

            WindowSnapshot focusedWin = tree.FindFocusedWindowIn(focusedWs);

            // Case 1 & 2: We have an active popped-out scratchpad window somewhere
            WindowSnapshot activeWin = !string.IsNullOrEmpty(next.ActiveWindowId)
                ? tree.FindWindowById(next.ActiveWindowId)
                : null;

            if (activeWin != null && !string.Equals(activeWin.WorkspaceName, opts.ScratchWorkspace, StringComparison.Ordinal))
            {
                if (string.Equals(activeWin.WorkspaceName, focusedWs.Name, StringComparison.Ordinal))
                {
                    // Case 1: Active scratchpad is on current workspace -> hide back to scratch workspace
                    List<string> hideCmds = new List<string>
                    {
                        BuildMoveCommand(activeWin.Id, opts.ScratchWorkspace)
                    };

                    if (activeWin.HasFocus &&
                        !string.IsNullOrEmpty(next.PreviousFocusId) &&
                        !string.Equals(next.PreviousFocusId, activeWin.Id, StringComparison.Ordinal))
                    {
                        WindowSnapshot prevWin = tree.FindWindowById(next.PreviousFocusId);
                        if (prevWin != null && string.Equals(prevWin.WorkspaceName, focusedWs.Name, StringComparison.Ordinal))
                        {
                            hideCmds.Add(BuildFocusCommand(prevWin.Id));
                        }
                    }

                    PromoteToTop(next.Stack, activeWin.Id);
                    next.ActiveWindowId = null;
                    next.PreviousFocusId = null;
                    return new ScratchpadPlan(hideCmds, next);
                }

                // Case 2: Active scratchpad is on a different workspace -> summon to current workspace
                next.PreviousFocusId = (focusedWin != null && !string.Equals(focusedWin.Id, activeWin.Id, StringComparison.Ordinal))
                    ? focusedWin.Id
                    : null;
                PromoteToTop(next.Stack, activeWin.Id);
                next.ActiveWindowId = activeWin.Id;

                return new ScratchpadPlan(
                    BuildSummonCommands(activeWin.Id, focusedWs.Name, opts),
                    next);
            }

            // Case 3: Pick most-recently-used window waiting in scratch workspace (skip windows owned by named slots)
            WorkspaceSnapshot scratchWs = tree.FindWorkspaceByName(opts.ScratchWorkspace);
            WindowSnapshot candidate = PickCandidateFromScratch(scratchWs, next.Stack, next.NamedSlots);
            if (candidate != null)
            {
                next.PreviousFocusId = (focusedWin != null && !string.Equals(focusedWin.Id, candidate.Id, StringComparison.Ordinal))
                    ? focusedWin.Id
                    : null;
                PromoteToTop(next.Stack, candidate.Id);
                next.ActiveWindowId = candidate.Id;

                return new ScratchpadPlan(
                    BuildSummonCommands(candidate.Id, focusedWs.Name, opts),
                    next);
            }

            // Case 4: Scratchpad is empty -> spawn default terminal if configured
            next.ActiveWindowId = null;
            if (!string.IsNullOrWhiteSpace(opts.SpawnCommand))
            {
                next.PreviousFocusId = focusedWin != null ? focusedWin.Id : null;
                return new ScratchpadPlan(new List<string>(), next, true, opts.SpawnCommand);
            }

            next.PreviousFocusId = null;
            return new ScratchpadPlan(new List<string>(), next);
        }

        public static ScratchpadPlan PlanToggleNamed(
            GlazeTreeSnapshot tree,
            ScratchpadState currentState,
            ScratchpadOptions options)
        {
            ScratchpadOptions opts = options ?? ScratchpadOptions.CreateDefault();
            ScratchpadState next = ReconcileState(tree, currentState, opts.ScratchWorkspace);

            if (tree == null)
                return new ScratchpadPlan(new List<string>(), next);

            NamedSlotSpec spec = NamedSlotSpec.Resolve(opts.SlotName);
            if (spec == null)
                return new ScratchpadPlan(new List<string>(), next);

            WorkspaceSnapshot focusedWs = tree.FindFocusedWorkspace();
            if (focusedWs == null)
                return new ScratchpadPlan(new List<string>(), next);

            if (string.Equals(focusedWs.Name, opts.ScratchWorkspace, StringComparison.Ordinal))
            {
                return new ScratchpadPlan(new List<string> { "command focus --recent-workspace" }, next);
            }

            WindowSnapshot focusedWin = tree.FindFocusedWindowIn(focusedWs);
            WindowSnapshot slotWin = null;
            string trackedId;
            if (next.NamedSlots != null && next.NamedSlots.TryGetValue(spec.Name, out trackedId))
            {
                slotWin = tree.FindWindowById(trackedId);
            }
            if (slotWin == null)
            {
                slotWin = tree.FindWindowByTitleMarker(spec.TitleMarker);
                if (slotWin != null)
                    next.NamedSlots[spec.Name] = slotWin.Id;
            }

            ScratchpadOptions slotOpts = new ScratchpadOptions
            {
                Action = ScratchpadAction.ToggleNamed,
                SlotName = spec.Name,
                ScratchWorkspace = opts.ScratchWorkspace,
                Width = spec.Width,
                Height = spec.Height,
                SpawnCommand = spec.SpawnCommand,
                IpcUri = opts.IpcUri,
                StatePath = opts.StatePath,
                SpawnTimeoutMs = opts.SpawnTimeoutMs
            };

            if (slotWin != null)
            {
                if (string.Equals(slotWin.WorkspaceName, focusedWs.Name, StringComparison.Ordinal))
                {
                    List<string> hideCmds = new List<string>
                    {
                        BuildMoveCommand(slotWin.Id, opts.ScratchWorkspace)
                    };
                    if (slotWin.HasFocus &&
                        !string.IsNullOrEmpty(next.PreviousFocusId) &&
                        !string.Equals(next.PreviousFocusId, slotWin.Id, StringComparison.Ordinal))
                    {
                        WindowSnapshot prevWin = tree.FindWindowById(next.PreviousFocusId);
                        if (prevWin != null && string.Equals(prevWin.WorkspaceName, focusedWs.Name, StringComparison.Ordinal))
                            hideCmds.Add(BuildFocusCommand(prevWin.Id));
                    }
                    next.PreviousFocusId = null;
                    return new ScratchpadPlan(hideCmds, next);
                }

                next.PreviousFocusId = (focusedWin != null && !string.Equals(focusedWin.Id, slotWin.Id, StringComparison.Ordinal))
                    ? focusedWin.Id
                    : null;
                next.NamedSlots[spec.Name] = slotWin.Id;
                return new ScratchpadPlan(BuildSummonCommands(slotWin.Id, focusedWs.Name, slotOpts), next);
            }

            // Slot window does not exist yet -> spawn on demand
            next.PreviousFocusId = focusedWin != null ? focusedWin.Id : null;
            return new ScratchpadPlan(new List<string>(), next, true, spec.SpawnCommand);
        }

        public static ScratchpadPlan PlanPostSpawn(
            string spawnedWindowId,
            ScratchpadState preSpawnState,
            ScratchpadOptions options)
        {
            ScratchpadOptions opts = options ?? ScratchpadOptions.CreateDefault();
            ScratchpadState next = (preSpawnState ?? new ScratchpadState()).Clone();

            if (string.IsNullOrWhiteSpace(spawnedWindowId))
                return new ScratchpadPlan(new List<string>(), next);

            ScratchpadOptions effOpts = opts;
            if (opts.Action == ScratchpadAction.ToggleNamed && !string.IsNullOrWhiteSpace(opts.SlotName))
            {
                NamedSlotSpec spec = NamedSlotSpec.Resolve(opts.SlotName);
                next.NamedSlots[opts.SlotName.Trim().ToLowerInvariant()] = spawnedWindowId;
                if (spec != null)
                {
                    effOpts = new ScratchpadOptions
                    {
                        Action = opts.Action,
                        SlotName = spec.Name,
                        ScratchWorkspace = opts.ScratchWorkspace,
                        Width = spec.Width,
                        Height = spec.Height,
                        SpawnCommand = spec.SpawnCommand,
                        IpcUri = opts.IpcUri
                    };
                }
            }
            else
            {
                PromoteToTop(next.Stack, spawnedWindowId);
                next.ActiveWindowId = spawnedWindowId;
            }

            List<string> commands = new List<string>
            {
                BuildFloatCommand(spawnedWindowId, effOpts),
                BuildFocusCommand(spawnedWindowId)
            };

            return new ScratchpadPlan(commands, next);
        }

        private static ScratchpadState ReconcileState(
            GlazeTreeSnapshot tree,
            ScratchpadState rawState,
            string scratchWorkspaceName)
        {
            ScratchpadState state = (rawState ?? new ScratchpadState()).Clone();
            if (tree == null)
                return state;

            HashSet<string> liveIds = tree.CollectAllWindowIds();

            if (!string.IsNullOrEmpty(state.ActiveWindowId) && !liveIds.Contains(state.ActiveWindowId))
                state.ActiveWindowId = null;

            if (!string.IsNullOrEmpty(state.PreviousFocusId) && !liveIds.Contains(state.PreviousFocusId))
                state.PreviousFocusId = null;

            Dictionary<string, string> cleanedNamed = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            if (state.NamedSlots != null)
            {
                foreach (KeyValuePair<string, string> kv in state.NamedSlots)
                {
                    if (!string.IsNullOrWhiteSpace(kv.Key) && !string.IsNullOrWhiteSpace(kv.Value) && liveIds.Contains(kv.Value))
                        cleanedNamed[kv.Key] = kv.Value;
                }
            }
            state.NamedSlots = cleanedNamed;

            List<string> cleanedStack = new List<string>();
            for (int i = 0; i < state.Stack.Count; i++)
            {
                string id = state.Stack[i];
                if (!string.IsNullOrWhiteSpace(id) && liveIds.Contains(id) && !cleanedStack.Contains(id))
                    cleanedStack.Add(id);
            }

            WorkspaceSnapshot scratchWs = tree.FindWorkspaceByName(scratchWorkspaceName);
            if (scratchWs != null)
            {
                for (int i = 0; i < scratchWs.Windows.Count; i++)
                {
                    string id = scratchWs.Windows[i].Id;
                    if (!string.IsNullOrWhiteSpace(id) && !cleanedStack.Contains(id))
                        cleanedStack.Add(id);
                }

                if (!string.IsNullOrEmpty(state.ActiveWindowId))
                {
                    WindowSnapshot active = tree.FindWindowById(state.ActiveWindowId);
                    if (active != null && string.Equals(active.WorkspaceName, scratchWorkspaceName, StringComparison.Ordinal))
                        state.ActiveWindowId = null;
                }
            }

            state.Stack = cleanedStack;
            return state;
        }

        private static WindowSnapshot PickCandidateFromScratch(
            WorkspaceSnapshot scratchWs,
            List<string> mruStack,
            Dictionary<string, string> namedSlots)
        {
            if (scratchWs == null || scratchWs.Windows.Count == 0)
                return null;

            HashSet<string> reserved = new HashSet<string>(StringComparer.Ordinal);
            if (namedSlots != null)
            {
                foreach (string val in namedSlots.Values)
                {
                    if (!string.IsNullOrWhiteSpace(val))
                        reserved.Add(val);
                }
            }

            if (mruStack != null)
            {
                for (int i = 0; i < mruStack.Count; i++)
                {
                    string id = mruStack[i];
                    if (reserved.Contains(id))
                        continue;
                    for (int j = 0; j < scratchWs.Windows.Count; j++)
                    {
                        if (string.Equals(scratchWs.Windows[j].Id, id, StringComparison.Ordinal))
                            return scratchWs.Windows[j];
                    }
                }
            }

            for (int j = 0; j < scratchWs.Windows.Count; j++)
            {
                if (!reserved.Contains(scratchWs.Windows[j].Id))
                    return scratchWs.Windows[j];
            }

            return null;
        }

        private static void PromoteToTop(List<string> stack, string id)
        {
            if (stack == null || string.IsNullOrWhiteSpace(id))
                return;

            for (int i = stack.Count - 1; i >= 0; i--)
            {
                if (string.Equals(stack[i], id, StringComparison.Ordinal))
                    stack.RemoveAt(i);
            }
            stack.Insert(0, id);
        }

        private static List<string> BuildSummonCommands(string windowId, string targetWorkspace, ScratchpadOptions opts)
        {
            return new List<string>
            {
                BuildMoveCommand(windowId, targetWorkspace),
                BuildFloatCommand(windowId, opts),
                BuildFocusCommand(windowId)
            };
        }

        private static string BuildMoveCommand(string windowId, string workspaceName)
        {
            return "command --id " + windowId + " move --workspace " + workspaceName;
        }

        private static string BuildFloatCommand(string windowId, ScratchpadOptions opts)
        {
            return string.Format(
                "command --id {0} set-floating --centered=true --shown-on-top=true --width {1} --height {2}",
                windowId,
                opts.Width,
                opts.Height);
        }

        private static string BuildFocusCommand(string windowId)
        {
            return "command focus --container-id " + windowId;
        }
    }
}
