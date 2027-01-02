using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GlazeWindowAnimations
{
    public sealed class AnimationEngine : IDisposable
    {
        private const int IpcTimeoutMs = 1500;
        private const uint PM_REMOVE = 0x0001;
        private const int MaxCachedWorkspaces = 4;

        private sealed class CachedWorkspaceSnapshot
        {
            public string Signature;
            public List<RenderedSpriteLayer> Layers;
            public long TimestampTicks;
        }

        private readonly AnimationConfig _config;
        private readonly GlazeIpcClient _ipc;
        private readonly WindowHider _hider;
        private readonly SpritePool _sprites;
        private readonly DCompWorkspaceStage _wsStage;
        private readonly Action<string> _onLog;

        private EventAbortWatcher _abortWatcher;
        private readonly Dictionary<IntPtr, SpriteWindow> _activeSprites = new Dictionary<IntPtr, SpriteWindow>();
        private readonly Dictionary<IntPtr, ActiveWindowAnimation> _activeAnims = new Dictionary<IntPtr, ActiveWindowAnimation>();
        private readonly Queue<MoveDirection> _queuedRetargets = new Queue<MoveDirection>();
        private readonly Dictionary<string, CachedWorkspaceSnapshot> _wsCache = new Dictionary<string, CachedWorkspaceSnapshot>(StringComparer.OrdinalIgnoreCase);
        private readonly WorkspaceFocusHistory _wsHistory = new WorkspaceFocusHistory();
        private readonly System.Windows.Forms.Timer _idleTrimTimer;

        public WorkspaceFocusHistory FocusHistory
        {
            get { return _wsHistory; }
        }

        private bool _inLoop;
        private bool _inWorkspaceLoop;
        private int? _pendingWorkspaceTarget;
        private bool _abortRequested;
        private bool _disposed;

        [DllImport("kernel32.dll")]
        private static extern bool SetProcessWorkingSetSize(IntPtr hProcess, IntPtr dwMinimumWorkingSetSize, IntPtr dwMaximumWorkingSetSize);

        [StructLayout(LayoutKind.Sequential)]
        private struct MSG
        {
            public IntPtr hwnd;
            public uint message;
            public IntPtr wParam;
            public IntPtr lParam;
            public uint time;
            public int ptX;
            public int ptY;
        }

        [DllImport("dwmapi.dll")]
        private static extern int DwmFlush();

        [DllImport("user32.dll")]
        private static extern bool PeekMessageW(out MSG lpMsg, IntPtr hWnd, uint wMsgFilterMin, uint wMsgFilterMax, uint wRemoveMsg);

        [DllImport("user32.dll")]
        private static extern bool TranslateMessage(ref MSG lpMsg);

        [DllImport("user32.dll")]
        private static extern IntPtr DispatchMessageW(ref MSG lpMsg);

        public AnimationEngine(
            AnimationConfig config,
            GlazeIpcClient ipc,
            WindowHider hider,
            SpritePool sprites,
            Action<string> onLog)
        {
            _config = config ?? AnimationConfig.CreateDefault();
            _ipc = ipc;
            _hider = hider;
            _sprites = sprites;
            _onLog = onLog;
            _wsStage = new DCompWorkspaceStage(onLog);
            _idleTrimTimer = new System.Windows.Forms.Timer();
            _idleTrimTimer.Interval = 4000;
            _idleTrimTimer.Tick += OnIdleTrimTick;
        }

        private void OnIdleTrimTick(object sender, EventArgs e)
        {
            _idleTrimTimer.Stop();
            if (_disposed || _inLoop || _inWorkspaceLoop || _activeAnims.Count > 0 || _activeSprites.Count > 0)
                return;

            try
            {
                _sprites.TrimIdleSurfaces();
                _wsCache.Clear();
                GC.Collect(2, GCCollectionMode.Optimized);
                GC.WaitForPendingFinalizers();
                using (Process proc = Process.GetCurrentProcess())
                {
                    SetProcessWorkingSetSize(proc.Handle, new IntPtr(-1), new IntPtr(-1));
                }
            }
            catch
            {
            }
        }

        public void AttachAbortWatcher(EventAbortWatcher watcher)
        {
            _abortWatcher = watcher;
        }

        public void RequestAbort()
        {
            _abortRequested = true;
        }

        public static int ComputeWorkspaceSlideDirection(string fromWsName, string toWsName, int targetCode)
        {
            int fromNum, toNum;
            if (int.TryParse(fromWsName, out fromNum) && int.TryParse(toWsName, out toNum) && fromNum != toNum)
                return toNum > fromNum ? 1 : -1;

            if (targetCode == CliOptions.WsTargetPrev)
                return -1;
            if (targetCode == CliOptions.WsTargetNext)
                return 1;

            int cmp = string.Compare(toWsName ?? string.Empty, fromWsName ?? string.Empty, StringComparison.OrdinalIgnoreCase);
            return cmp >= 0 ? 1 : -1;
        }

        private string ResolveWorkspaceCommand(int targetCode, string fromWsName, out string resolvedTargetName)
        {
            resolvedTargetName = null;
            if (targetCode >= 1 && targetCode <= 9)
            {
                resolvedTargetName = targetCode.ToString(System.Globalization.CultureInfo.InvariantCulture);
                return CliOptions.WorkspaceTargetToGlazeCommand(targetCode);
            }

            if (targetCode == CliOptions.WsTargetRecent)
            {
                string recentTarget = _wsHistory.ResolveRecentTarget(fromWsName);
                if (!string.IsNullOrEmpty(recentTarget))
                {
                    resolvedTargetName = recentTarget;
                    return WorkspaceFocusHistory.BuildFocusWorkspaceCommand(recentTarget);
                }
            }

            return CliOptions.WorkspaceTargetToGlazeCommand(targetCode);
        }

        private static bool IsWorkspaceOnOtherMonitor(GlazeTree tree, MonitorNode preMon, string targetWsName)
        {
            if (tree == null || preMon == null || string.IsNullOrEmpty(targetWsName))
                return false;

            for (int m = 0; m < tree.Monitors.Count; m++)
            {
                MonitorNode mon = tree.Monitors[m];
                if (string.Equals(mon.Id, preMon.Id, StringComparison.Ordinal))
                    continue;
                for (int w = 0; w < mon.Workspaces.Count; w++)
                {
                    if (string.Equals(mon.Workspaces[w].Name, targetWsName, StringComparison.OrdinalIgnoreCase))
                        return true;
                }
            }

            return false;
        }

        private void SendWorkspaceFallbackCommand(int targetCode, string defaultCmd)
        {
            string targetWsName;
            string cmd = ResolveWorkspaceCommand(targetCode, null, out targetWsName);
            if (string.IsNullOrEmpty(cmd))
                cmd = defaultCmd;
            if (_ipc.SendCommandSync(cmd, IpcTimeoutMs) && !string.IsNullOrEmpty(targetWsName))
                _wsHistory.RecordFocusedWorkspace(targetWsName);
        }

        public void HandleWorkspaceTrigger(int targetCode)
        {
            if (_disposed)
                return;

            string initialCmd = CliOptions.WorkspaceTargetToGlazeCommand(targetCode);
            if (string.IsNullOrEmpty(initialCmd))
                return;

            if (!_config.WorkspaceAnimEnabled)
            {
                SendWorkspaceFallbackCommand(targetCode, initialCmd);
                return;
            }

            // If a workspace transition is already mid-flight, retarget continuously instead of dropping the animation.
            if (_inWorkspaceLoop)
            {
                _pendingWorkspaceTarget = targetCode;
                _abortRequested = true;
                return;
            }

            if (_inLoop)
            {
                SendWorkspaceFallbackCommand(targetCode, initialCmd);
                return;
            }

            if (!_wsStage.EnsureInitialized())
            {
                SendWorkspaceFallbackCommand(targetCode, initialCmd);
                return;
            }

            _idleTrimTimer.Stop();
            _inWorkspaceLoop = true;
            _pendingWorkspaceTarget = null;
            _abortRequested = false;

            int? nextTarget = targetCode;
            bool stageActive = false;
            float carryOffsetX = 0f;
            float carryOpacity = 1f;
            MonitorNode activeMon = null;
            WorkspaceNode activeFromWs = null;
            List<RenderedSpriteLayer> activeEnteringLayers = null;
            bool lastEnterHasTranslucent = false;

            try
            {
                while (nextTarget.HasValue && !_disposed)
                {
                    int currentCode = nextTarget.Value;
                    nextTarget = null;
                    _abortRequested = false;

                    GlazeTree preTree = _ipc.QueryMonitorsSync(IpcTimeoutMs);
                    MonitorNode preMon = preTree != null ? preTree.FindFocusedMonitor() : null;
                    WorkspaceNode fromWs = preMon != null ? preMon.FindDisplayedWorkspace() : null;
                    if (preMon == null || fromWs == null)
                    {
                        SendWorkspaceFallbackCommand(currentCode, CliOptions.WorkspaceTargetToGlazeCommand(currentCode));
                        break;
                    }

                    _wsHistory.RecordFocusedWorkspace(fromWs.Name);

                    string targetStr;
                    string cmd = ResolveWorkspaceCommand(currentCode, fromWs.Name, out targetStr);
                    if (string.IsNullOrEmpty(cmd))
                        break;

                    // Direct switch to same workspace or another monitor -> no same-monitor slide.
                    if (!string.IsNullOrEmpty(targetStr))
                    {
                        if (string.Equals(fromWs.Name, targetStr, StringComparison.OrdinalIgnoreCase))
                        {
                            if (!stageActive)
                                break;
                            continue;
                        }

                        if (IsWorkspaceOnOtherMonitor(preTree, preMon, targetStr))
                        {
                            if (_ipc.SendCommandSync(cmd, IpcTimeoutMs))
                                _wsHistory.RecordFocusedWorkspace(targetStr);
                            break;
                        }
                    }

                    List<RenderedSpriteLayer> leavingLayers = null;
                    bool usedEmptyBackdrop = false;
                    bool isRetarget = stageActive && activeMon != null && string.Equals(activeMon.Id, preMon.Id, StringComparison.Ordinal);

                    if (isRetarget)
                    {
                        // Continuous rapid retarget: promote the in-flight entering workspace directly to leaving
                        // at its exact mid-flight offset & opacity without dropping the TOPMOST stage.
                        _wsStage.PromoteEnteringToLeaving(carryOffsetX, Math.Max(0.35f, carryOpacity));
                        leavingLayers = activeEnteringLayers;
                        if (leavingLayers == null || leavingLayers.Count == 0)
                        {
                            int[] bgPx = ScreenCapture.CaptureScreenRectOpaque(_wsStage.Viewport);
                            if (bgPx != null)
                            {
                                _wsStage.SetBackdropPixels(bgPx, _wsStage.Viewport.Width, _wsStage.Viewport.Height);
                                usedEmptyBackdrop = true;
                            }
                        }
                        _wsStage.Commit();
                    }
                    else
                    {
                        // Fresh transition start: capture departing workspace cleanly BEFORE raising TOPMOST stage.
                        List<CaptureTarget> leaveTargets = CollectWorkspaceCaptureTargets(fromWs);
                        HashSet<IntPtr> preFocused = CollectFocusedHandles(fromWs);
                        List<IntRect> preRects = CollectRects(leaveTargets);
                        IntRect viewport = DCompWorkspaceStage.ComputeViewportBounds(preMon.Bounds, preMon.WorkingBounds, preRects);

                        int[] emptyBgPx = null;
                        if (leaveTargets.Count > 0)
                        {
                            leavingLayers = CaptureAndRenderWorkspaceLayers(leaveTargets, preFocused, false);
                            SaveWorkspaceCache(fromWs.Name, leaveTargets, preFocused, leavingLayers);
                        }
                        else
                        {
                            // Departing an empty workspace: freeze wallpaper (~1.5ms BitBlt) before raising TOPMOST stage
                            // so destination windows never flash on screen while uncloaking & capturing.
                            emptyBgPx = ScreenCapture.CaptureScreenRectOpaque(viewport);
                        }

                        if (!_wsStage.BeginViewport(viewport))
                        {
                            _ipc.SendCommandSync(cmd, IpcTimeoutMs);
                            break;
                        }

                        if (leavingLayers != null && leavingLayers.Count > 0)
                        {
                            _wsStage.SetLeavingSprites(leavingLayers);
                            _wsStage.UpdateAndCommit(0f, 1f, 0f, 0f);
                        }
                        else
                        {
                            if (emptyBgPx != null)
                            {
                                _wsStage.SetBackdropPixels(emptyBgPx, viewport.Width, viewport.Height);
                                usedEmptyBackdrop = true;
                            }
                            _wsStage.SetLeavingSprites(null);
                            _wsStage.UpdateAndCommit(0f, 1f, 0f, 0f);
                        }

                        // Ensure DWM has processed the host window placement AND presented the frozen
                        // TOPMOST leaving/backdrop frame BEFORE hiding real windows or switching workspaces!
                        PumpMessages();
                        _wsStage.WaitForCommitCompletion();
                        if (_config.UseVsync)
                        {
                            try { DwmFlush(); } catch { }
                        }

                        stageActive = true;
                        activeMon = preMon;
                        activeFromWs = fromWs;

                        // Hide tacky-borders UNCONDITIONALLY (even when leaving empty WS) + hide departing real windows
                        // so translucent windows (e.g. WezTerm) never double-stack underneath the leaving stage.
                        _hider.BeginBatch();
                        try
                        {
                            HideVisibleTackyBorders();
                            for (int i = 0; i < leaveTargets.Count; i++)
                                _hider.TryHide(leaveTargets[i].Handle);
                        }
                        finally
                        {
                            _hider.EndBatch();
                        }

                        // Save overview thumbnail off the UI thread from already-captured layers (zero CopyFromScreen stall).
                        SaveWorkspaceThumbnailFromLayersAsync(fromWs.Name, preMon.Bounds, leavingLayers);
                    }

                    // 2. Switch workspace via GlazeWM cleanly BEHIND the TOPMOST GPU stage (zero spoiler flash!).
                    SetWatcherArmed(false);
                    if (!_ipc.SendCommandSync(cmd, IpcTimeoutMs))
                        break;

                    // On rapid retarget, restore previously hidden windows AFTER GlazeWM has cloaked the intermediate
                    // workspace so real windows never ghost behind the translucent promoted leaving layer.
                    if (isRetarget)
                        _hider.RestoreAll();

                    GlazeTree postTree = _ipc.QueryMonitorsSync(IpcTimeoutMs);
                    MonitorNode postMon = postTree != null ? postTree.FindFocusedMonitor() : null;
                    WorkspaceNode toWs = postMon != null ? postMon.FindDisplayedWorkspace() : null;
                    if (toWs != null)
                        _wsHistory.RecordFocusedWorkspace(toWs.Name);
                    if (postMon == null || toWs == null ||
                        !string.Equals(postMon.Id, preMon.Id, StringComparison.Ordinal) ||
                        string.Equals(toWs.Name, fromWs.Name, StringComparison.OrdinalIgnoreCase))
                    {
                        break;
                    }

                    // 3. Hydrate destination workspace (0ms on warm cache, else parallel PrintWindow behind TOPMOST stage).
                    List<CaptureTarget> enterTargets = CollectWorkspaceCaptureTargets(toWs);
                    HashSet<IntPtr> postFocused = CollectFocusedHandles(toWs);
                    List<RenderedSpriteLayer> enteringLayers = null;
                    if (enterTargets.Count > 0)
                    {
                        enteringLayers = TryGetCachedWorkspaceLayers(toWs.Name, enterTargets, postFocused);
                        if (enteringLayers == null)
                        {
                            enteringLayers = CaptureAndRenderWorkspaceLayers(enterTargets, postFocused, true);
                            SaveWorkspaceCache(toWs.Name, enterTargets, postFocused, enteringLayers);
                        }
                    }

                    // Expand viewport if destination workspace contains a fullscreen window covering the top bar.
                    List<IntRect> enterRects = CollectRects(enterTargets);
                    IntRect neededViewport = DCompWorkspaceStage.ComputeViewportBounds(postMon.Bounds, postMon.WorkingBounds, enterRects);
                    if (neededViewport.Y < _wsStage.Viewport.Y)
                    {
                        _wsStage.BeginViewport(neededViewport);
                    }

                    // Atomic batch hide of all destination real windows + any newly created tacky-borders BEFORE Frame 0.
                    _hider.BeginBatch();
                    try
                    {
                        HideVisibleTackyBorders();
                        for (int i = 0; i < enterTargets.Count; i++)
                            _hider.TryHide(enterTargets[i].Handle);
                    }
                    finally
                    {
                        _hider.EndBatch();
                    }

                    // Clear temporary empty-workspace wallpaper cover now that real destination windows are hidden.
                    if (usedEmptyBackdrop)
                        _wsStage.ClearBackdrop();

                    bool hasLeaving = leavingLayers != null && leavingLayers.Count > 0;
                    bool hasEntering = enteringLayers != null && enteringLayers.Count > 0;
                    activeEnteringLayers = enteringLayers;
                    lastEnterHasTranslucent = HasTranslucentLayer(enteringLayers);

                    if (!hasLeaving && !hasEntering)
                        break;

                    int slideDir = ComputeWorkspaceSlideDirection(fromWs.Name, toWs.Name, currentCode);
                    int slidePx = Math.Max(48, (int)Math.Round(postMon.Bounds.Width * _config.WorkspaceSlideFraction));

                    _wsStage.SetEnteringSprites(enteringLayers);

                    // Frame 0: initial displaced state committed atomically (~0.06ms).
                    float startLeaveOffset = isRetarget ? carryOffsetX : 0f;
                    float startLeaveOpacity = isRetarget ? Math.Max(0.35f, carryOpacity) : 1f;
                    float initEnterOffset = slideDir * slidePx;
                    float initEnterOpacity = _config.WorkspaceFade ? 0f : 1f;
                    _wsStage.UpdateAndCommit(startLeaveOffset, startLeaveOpacity, initEnterOffset, initEnterOpacity);

                    carryOffsetX = initEnterOffset;
                    carryOpacity = initEnterOpacity;
                    activeFromWs = toWs;

                    // 4. Locked VSync DirectComposition slidefade loop (~0.06ms CPU per frame!).
                    Stopwatch clock = Stopwatch.StartNew();
                    int durationMs = Math.Max(40, _config.WorkspaceAnimDurationMs);
                    int fallbackIntervalMs = Math.Max(4, (int)Math.Round(1000.0 / Math.Max(30, _config.FallbackFps)));

                    while (!_abortRequested)
                    {
                        WaitNextFrame(clock, _config.UseVsync, fallbackIntervalMs);
                        PumpMessages();
                        if (_abortRequested)
                            break;

                        double raw = Math.Min(1.0, clock.Elapsed.TotalMilliseconds / durationMs);
                        WorkspaceFrameState fs = DCompWorkspaceStage.ComputeFrameState(
                            raw,
                            _config.WorkspaceBezierX1,
                            _config.WorkspaceBezierY1,
                            _config.WorkspaceBezierX2,
                            _config.WorkspaceBezierY2,
                            slideDir,
                            slidePx,
                            _config.WorkspaceFade);

                        float curLeaveX = startLeaveOffset + fs.LeaveOffsetX;
                        float curLeaveA = startLeaveOpacity * fs.LeaveOpacity;
                        _wsStage.UpdateAndCommit(curLeaveX, curLeaveA, fs.EnterOffsetX, fs.EnterOpacity);

                        carryOffsetX = fs.EnterOffsetX;
                        carryOpacity = fs.EnterOpacity;

                        if (raw >= 1.0)
                            break;
                    }

                    // Check if another workspace key was pressed mid-flight.
                    PumpMessages();
                    if (_pendingWorkspaceTarget.HasValue)
                    {
                        nextTarget = _pendingWorkspaceTarget.Value;
                        _pendingWorkspaceTarget = null;
                        // Keep TOPMOST stage active and current hidden handles hidden until after next focus command.
                        continue;
                    }

                    // Clean VSync-aligned handoff (zero translucent double-stack flash).
                    if (!_abortRequested && hasEntering)
                    {
                        _wsStage.UpdateAndCommit(-slideDir * slidePx, 0f, 0f, 1f);
                        WaitNextFrame(clock, _config.UseVsync, fallbackIntervalMs);
                    }
                }
            }
            catch (Exception ex)
            {
                Log("Workspace slide error: " + ex.Message);
            }
            finally
            {
                _inWorkspaceLoop = false;
                _pendingWorkspaceTarget = null;
                _abortRequested = false;
                SetWatcherArmed(false);

                // Reveal real windows + tacky-borders first; for opaque destinations wait 1 VSync before hiding stage
                // so DWM has composited the real windows underneath (zero flicker). For translucent destinations
                // (e.g. WezTerm), hide stage immediately in the same frame so translucent layers never double-stack.
                _hider.RestoreAll();
                if (stageActive && !lastEnterHasTranslucent && _config.UseVsync)
                {
                    try { DwmFlush(); } catch { }
                }
                _wsStage.ClearAndHide();

                _activeAnims.Clear();
                _activeSprites.Clear();
                _sprites.ReleaseAll();
                if (!_disposed)
                {
                    _idleTrimTimer.Stop();
                    _idleTrimTimer.Start();
                }
            }
        }

        private void HideVisibleTackyBorders()
        {
            if (!_config.HideTackyBorders)
                return;
            List<IntPtr> borderHwnds = WindowHider.FindVisibleTackyBorderHandles();
            for (int i = 0; i < borderHwnds.Count; i++)
                _hider.TryHide(borderHwnds[i]);
        }

        private List<RenderedSpriteLayer> CaptureAndRenderWorkspaceLayers(
            List<CaptureTarget> targets,
            HashSet<IntPtr> focusedHandles,
            bool forceDirectPrintWindow)
        {
            List<RenderedSpriteLayer> layers = new List<RenderedSpriteLayer>();
            if (targets == null || targets.Count == 0)
                return layers;

            Dictionary<IntPtr, CapturedSpriteBitmap> captured = ScreenCapture.CaptureWindows(targets, forceDirectPrintWindow);
            if (captured.Count == 0)
                return layers;

            int radius = _config.RoundedCorners ? _config.CornerRadiusPx : 0;
            bool borderEnabled = _config.BorderEnabled && _config.BorderWidthPx > 0;
            int borderWidth = _config.BorderWidthPx;

            List<CaptureTarget> validTargets = new List<CaptureTarget>(captured.Count);
            for (int i = 0; i < targets.Count; i++)
            {
                if (captured.ContainsKey(targets[i].Handle))
                    validTargets.Add(targets[i]);
            }

            // Order non-focused first, focused last so focused window renders on top.
            validTargets.Sort(delegate(CaptureTarget a, CaptureTarget b)
            {
                bool af = focusedHandles != null && focusedHandles.Contains(a.Handle);
                bool bf = focusedHandles != null && focusedHandles.Contains(b.Handle);
                if (af == bf) return 0;
                return af ? 1 : -1;
            });

            RenderedSpriteLayer[] rendered = new RenderedSpriteLayer[validTargets.Count];
            Action<int> renderOne = delegate(int idx)
            {
                CaptureTarget t = validTargets[idx];
                CapturedSpriteBitmap bmp = captured[t.Handle];
                int w = bmp.Width;
                int h = bmp.Height;
                int[] pixels = bmp.Pixels;
                bool isFoc = focusedHandles != null && focusedHandles.Contains(t.Handle);

                if (borderEnabled)
                {
                    uint bStart = isFoc ? _config.ActiveBorderStartArgb : _config.InactiveBorderArgb;
                    uint bEnd = isFoc ? _config.ActiveBorderEndArgb : _config.InactiveBorderArgb;
                    PixelSurfaceOps.DrawRoundedBorderStrided(pixels, w, h, w, radius, borderWidth, bStart, bEnd);
                }

                if (radius > 0)
                {
                    PixelSurfaceOps.ApplyRoundedCornerMaskStrided(pixels, w, h, w, radius);
                }

                rendered[idx] = new RenderedSpriteLayer(
                    t.Handle,
                    bmp.VisualRect,
                    w,
                    h,
                    pixels,
                    bmp.Opacity < 0.995,
                    isFoc);
            };

            if (validTargets.Count == 1)
                renderOne(0);
            else
                Parallel.For(0, validTargets.Count, renderOne);

            for (int i = 0; i < rendered.Length; i++)
            {
                if (rendered[i] != null)
                    layers.Add(rendered[i]);
            }

            return layers;
        }

        private static string BuildWorkspaceCacheSignature(List<CaptureTarget> targets, HashSet<IntPtr> focused)
        {
            if (targets == null || targets.Count == 0)
                return string.Empty;
            System.Text.StringBuilder sb = new System.Text.StringBuilder(targets.Count * 40);
            for (int i = 0; i < targets.Count; i++)
            {
                CaptureTarget t = targets[i];
                bool f = focused != null && focused.Contains(t.Handle);
                sb.Append(t.Handle.ToInt64()).Append(':')
                  .Append(t.VisualRect.X).Append(',').Append(t.VisualRect.Y).Append(',')
                  .Append(t.VisualRect.Width).Append('x').Append(t.VisualRect.Height).Append(':')
                  .Append(f ? '1' : '0').Append(';');
            }
            return sb.ToString();
        }

        private List<RenderedSpriteLayer> TryGetCachedWorkspaceLayers(string wsName, List<CaptureTarget> targets, HashSet<IntPtr> focused)
        {
            if (string.IsNullOrWhiteSpace(wsName))
                return null;
            CachedWorkspaceSnapshot snap;
            if (!_wsCache.TryGetValue(wsName, out snap) || snap == null || snap.Layers == null)
                return null;
            string sig = BuildWorkspaceCacheSignature(targets, focused);
            if (!string.Equals(snap.Signature, sig, StringComparison.Ordinal))
                return null;
            snap.TimestampTicks = Stopwatch.GetTimestamp();
            return snap.Layers;
        }

        private void SaveWorkspaceCache(string wsName, List<CaptureTarget> targets, HashSet<IntPtr> focused, List<RenderedSpriteLayer> layers)
        {
            if (string.IsNullOrWhiteSpace(wsName) || layers == null || layers.Count == 0)
                return;

            string sig = BuildWorkspaceCacheSignature(targets, focused);
            _wsCache[wsName] = new CachedWorkspaceSnapshot
            {
                Signature = sig,
                Layers = layers,
                TimestampTicks = Stopwatch.GetTimestamp()
            };

            if (_wsCache.Count > MaxCachedWorkspaces)
            {
                string oldestKey = null;
                long oldestTicks = long.MaxValue;
                foreach (KeyValuePair<string, CachedWorkspaceSnapshot> kv in _wsCache)
                {
                    if (!string.Equals(kv.Key, wsName, StringComparison.OrdinalIgnoreCase) && kv.Value.TimestampTicks < oldestTicks)
                    {
                        oldestTicks = kv.Value.TimestampTicks;
                        oldestKey = kv.Key;
                    }
                }
                if (oldestKey != null)
                    _wsCache.Remove(oldestKey);
            }
        }

        private static List<IntRect> CollectRects(List<CaptureTarget> targets)
        {
            List<IntRect> rects = new List<IntRect>(targets != null ? targets.Count : 0);
            if (targets != null)
            {
                for (int i = 0; i < targets.Count; i++)
                    rects.Add(targets[i].VisualRect);
            }
            return rects;
        }

        private static bool HasTranslucentLayer(List<RenderedSpriteLayer> layers)
        {
            if (layers == null)
                return false;
            for (int i = 0; i < layers.Count; i++)
            {
                if (layers[i] != null && layers[i].IsTranslucent)
                    return true;
            }
            return false;
        }

        private static void SaveWorkspaceThumbnailFromLayersAsync(string wsName, IntRect monBounds, List<RenderedSpriteLayer> layers)
        {
            if (string.IsNullOrWhiteSpace(wsName) || monBounds.Width < 100 || monBounds.Height < 100 || layers == null || layers.Count == 0)
                return;

            string safeName = wsName.Trim();
            List<RenderedSpriteLayer> snapshotLayers = new List<RenderedSpriteLayer>(layers);
            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    string dir = Path.Combine(
                        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                        "chezmoi-theme-sync",
                        "ws-thumbs");
                    Directory.CreateDirectory(dir);
                    int tw = 960;
                    int th = Math.Max(300, (int)Math.Round(tw * ((double)monBounds.Height / Math.Max(1, monBounds.Width))));
                    double sx = (double)tw / monBounds.Width;
                    double sy = (double)th / monBounds.Height;
                    Color thumbBg = ResolveOverviewThumbBackground();

                    using (Bitmap scaled = new Bitmap(tw, th, PixelFormat.Format24bppRgb))
                    {
                        using (Graphics sg = Graphics.FromImage(scaled))
                        {
                            sg.Clear(thumbBg);
                            sg.InterpolationMode = InterpolationMode.HighQualityBilinear;
                            for (int i = 0; i < snapshotLayers.Count; i++)
                            {
                                RenderedSpriteLayer layer = snapshotLayers[i];
                                if (layer == null || layer.Pixels == null || layer.Width <= 0 || layer.Height <= 0)
                                    continue;
                                using (Bitmap winBmp = new Bitmap(layer.Width, layer.Height, PixelFormat.Format32bppPArgb))
                                {
                                    BitmapData bd = winBmp.LockBits(new Rectangle(0, 0, layer.Width, layer.Height), ImageLockMode.WriteOnly, PixelFormat.Format32bppPArgb);
                                    try { Marshal.Copy(layer.Pixels, 0, bd.Scan0, layer.Width * layer.Height); }
                                    finally { winBmp.UnlockBits(bd); }

                                    float dx = (float)((layer.VisualRect.X - monBounds.X) * sx);
                                    float dy = (float)((layer.VisualRect.Y - monBounds.Y) * sy);
                                    float dw = (float)(layer.VisualRect.Width * sx);
                                    float dh = (float)(layer.VisualRect.Height * sy);
                                    sg.DrawImage(winBmp, dx, dy, dw, dh);
                                }
                            }
                        }
                        string dst = Path.Combine(dir, "ws-" + safeName + ".jpg");
                        string tmp = dst + "." + Guid.NewGuid().ToString("N").Substring(0, 6) + ".tmp";
                        ImageCodecInfo jpegCodec = null;
                        ImageCodecInfo[] encoders = ImageCodecInfo.GetImageEncoders();
                        for (int ci = 0; ci < encoders.Length; ci++)
                        {
                            if (encoders[ci].FormatID == ImageFormat.Jpeg.Guid) { jpegCodec = encoders[ci]; break; }
                        }
                        if (jpegCodec != null)
                        {
                            using (EncoderParameters ep = new EncoderParameters(1))
                            {
                                ep.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, 88L);
                                scaled.Save(tmp, jpegCodec, ep);
                            }
                        }
                        else
                        {
                            scaled.Save(tmp, ImageFormat.Jpeg);
                        }
                        if (File.Exists(dst)) File.Delete(dst);
                        File.Move(tmp, dst);
                    }
                }
                catch
                {
                }
            });
        }

        private static Color ResolveOverviewThumbBackground()
        {
            try
            {
                string themePath = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                    ".glzr", "workspace-overview", "theme.json");
                if (File.Exists(themePath))
                {
                    string txt = File.ReadAllText(themePath);
                    int idx = txt.IndexOf("\"base\"", StringComparison.OrdinalIgnoreCase);
                    if (idx >= 0)
                    {
                        int hash = txt.IndexOf('#', idx);
                        if (hash >= 0 && hash + 7 <= txt.Length)
                            return ColorTranslator.FromHtml(txt.Substring(hash, 7));
                    }
                }
            }
            catch
            {
            }
            return Color.FromArgb(24, 24, 34);
        }

        private List<CaptureTarget> CollectWorkspaceCaptureTargets(WorkspaceNode ws)
        {
            List<CaptureTarget> targets = new List<CaptureTarget>();
            if (ws == null)
                return targets;
            for (int i = 0; i < ws.Windows.Count; i++)
            {
                WindowNode w = ws.Windows[i];
                if (w.Handle == IntPtr.Zero || w.IsMinimized || !w.IsShown)
                    continue;
                if (_config.SkipProcesses != null && _config.SkipProcesses.Contains(w.ProcessName))
                    continue;
                IntRect visual = ScreenCapture.GetVisualRect(w.Handle, w.Bounds);
                if (visual.IsEmpty)
                    continue;
                targets.Add(new CaptureTarget(w.Handle, visual, _config.GetProcessOpacity(w.ProcessName)));
            }
            return targets;
        }

        private static HashSet<IntPtr> CollectFocusedHandles(WorkspaceNode ws)
        {
            HashSet<IntPtr> set = new HashSet<IntPtr>();
            if (ws == null)
                return set;
            for (int i = 0; i < ws.Windows.Count; i++)
            {
                if (ws.Windows[i].HasFocus && ws.Windows[i].Handle != IntPtr.Zero)
                    set.Add(ws.Windows[i].Handle);
            }
            return set;
        }

        public void HandleMoveTrigger(MoveDirection direction)
        {
            if (_disposed)
                return;

            if (_inLoop)
            {
                if (_queuedRetargets.Count < 4)
                    _queuedRetargets.Enqueue(direction);
                return;
            }

            _idleTrimTimer.Stop();
            _abortRequested = false;
            _queuedRetargets.Clear();
            MoveDirection? nextDirection = direction;

            while (nextDirection.HasValue && !_disposed)
            {
                MoveDirection currentDir = nextDirection.Value;
                nextDirection = null;

                Stopwatch clock = Stopwatch.StartNew();
                try
                {
                    if (BeginOrRetargetMove(currentDir, clock, false))
                    {
                        RunAnimationLoop(clock);
                    }
                }
                catch (Exception ex)
                {
                    Log("AnimationEngine error: " + ex.Message);
                }
                finally
                {
                    SetWatcherArmed(false);
                    _inLoop = false;
                    CleanupAllImmediate();
                }

                if (!_abortRequested && _queuedRetargets.Count > 0)
                {
                    nextDirection = _queuedRetargets.Dequeue();
                }
                else
                {
                    _queuedRetargets.Clear();
                }

                _abortRequested = false;
            }
        }

        private bool BeginOrRetargetMove(MoveDirection direction, Stopwatch clock, bool isMidFlight)
        {
            GlazeTree preTree = _ipc.QueryMonitorsSync(IpcTimeoutMs);
            if (preTree == null)
            {
                ForwardMoveOnly(direction);
                return false;
            }

            CaptureScope scope = AnimationPlanner.SelectCaptureScope(preTree, direction, _config);
            if (scope.ShouldBypass)
            {
                if (isMidFlight)
                {
                    CleanupAllImmediate();
                }
                ForwardMoveOnly(direction);
                return false;
            }

            // Capture any candidate windows not already held in active sprites.
            List<CaptureTarget> toCapture = new List<CaptureTarget>();
            Dictionary<IntPtr, IntRect> preVisualRects = new Dictionary<IntPtr, IntRect>();

            for (int i = 0; i < scope.Candidates.Count; i++)
            {
                WindowNode cand = scope.Candidates[i];
                if (_activeSprites.ContainsKey(cand.Handle))
                    continue;

                IntRect visual = ScreenCapture.GetVisualRect(cand.Handle, cand.Bounds);
                preVisualRects[cand.Handle] = visual;
                double opacity = _config.GetProcessOpacity(cand.ProcessName);
                toCapture.Add(new CaptureTarget(cand.Handle, visual, opacity));
            }

            if (toCapture.Count > 0)
            {
                Dictionary<IntPtr, CapturedSpriteBitmap> captured = ScreenCapture.CaptureWindows(toCapture);
                List<KeyValuePair<SpriteWindow, IntRect>> initialBatch = new List<KeyValuePair<SpriteWindow, IntRect>>();
                List<IntPtr> newlyCapturedHandles = new List<IntPtr>();
                int radius = _config.RoundedCorners ? _config.CornerRadiusPx : 0;

                // Map handles to focus state so initial sprite surface carries the exact active/inactive border.
                HashSet<IntPtr> preFocusedHandles = new HashSet<IntPtr>();
                for (int i = 0; i < scope.Candidates.Count; i++)
                {
                    if (scope.Candidates[i].HasFocus)
                        preFocusedHandles.Add(scope.Candidates[i].Handle);
                }

                foreach (KeyValuePair<IntPtr, CapturedSpriteBitmap> kv in captured)
                {
                    SpriteWindow sprite = _sprites.Acquire();
                    if (sprite == null)
                    {
                        kv.Value.Dispose();
                        continue;
                    }

                    bool isFoc = preFocusedHandles.Contains(kv.Key);
                    uint bStart = isFoc ? _config.ActiveBorderStartArgb : _config.InactiveBorderArgb;
                    uint bEnd = isFoc ? _config.ActiveBorderEndArgb : _config.InactiveBorderArgb;
                    sprite.AttachBitmap(kv.Value, _config.ResizeMode, radius, _config.BorderEnabled, _config.BorderWidthPx, bStart, bEnd);
                    // Pre-upload DIB surface while hidden so Show + Hide happen back-to-back in <0.3ms (zero double-stack flash).
                    sprite.PresentSurface(kv.Value.VisualRect);

                    _activeSprites[kv.Key] = sprite;
                    newlyCapturedHandles.Add(kv.Key);
                    initialBatch.Add(new KeyValuePair<SpriteWindow, IntRect>(sprite, kv.Value.VisualRect));
                }

                // Order initialBatch focused-last so Z-order is focused-on-top from t=0.
                initialBatch.Sort(delegate(KeyValuePair<SpriteWindow, IntRect> a, KeyValuePair<SpriteWindow, IntRect> b)
                {
                    bool af = false, bf = false;
                    foreach (KeyValuePair<IntPtr, SpriteWindow> kv in _activeSprites)
                    {
                        if (kv.Value == a.Key) af = preFocusedHandles.Contains(kv.Key);
                        if (kv.Value == b.Key) bf = preFocusedHandles.Contains(kv.Key);
                    }
                    if (af == bf) return 0;
                    return af ? 1 : -1;
                });

                // Batch hide of tacky-borders + real windows so the crash-recovery journal flushes ONCE (~2ms vs ~200ms).
                _hider.BeginBatch();
                try
                {
                    if (_config.HideTackyBorders && !isMidFlight)
                    {
                        List<IntPtr> borderHwnds = WindowHider.FindVisibleTackyBorderHandles();
                        for (int i = 0; i < borderHwnds.Count; i++)
                        {
                            _hider.TryHide(borderHwnds[i]);
                        }
                    }

                    // Show pre-rendered sprites and immediately hide real windows in the same DWM frame.
                    if (initialBatch.Count > 0)
                    {
                        SpritePool.CommitBatch(initialBatch, false);
                    }

                    for (int i = 0; i < newlyCapturedHandles.Count; i++)
                    {
                        IntPtr h = newlyCapturedHandles[i];
                        if (!_hider.TryHide(h))
                        {
                            // Elevated (UIPI) or UpdateLayeredWindow: exclude cleanly without blocking swap.
                            ReleaseSpriteForHandle(h);
                        }
                    }
                }
                finally
                {
                    _hider.EndBatch();
                }
            }

            // Freeze mid-flight evaluation timestamp BEFORE blocking IPC round-trip so sprites never jump forward.
            long evalNowMs = clock.ElapsedMilliseconds;

            // Pause abort watcher while our own IPC move runs so our command never self-aborts.
            SetWatcherArmed(false);
            string moveCmd = "command move --direction " + CliOptions.DirectionToCliArg(direction);
            bool moved = _ipc.SendCommandSync(moveCmd, IpcTimeoutMs);
            if (!moved)
            {
                return false;
            }

            // Guard against GlazeWM window_effects.transparency resetting alpha during move.
            _hider.ReassertHidden();

            GlazeTree postTree = _ipc.QueryMonitorsSync(IpcTimeoutMs);
            if (postTree == null)
            {
                return false;
            }

            long startNowMs = clock.ElapsedMilliseconds;
            List<WindowNode> trackedCandidates = new List<WindowNode>();
            for (int i = 0; i < scope.Candidates.Count; i++)
            {
                if (_activeSprites.ContainsKey(scope.Candidates[i].Handle))
                    trackedCandidates.Add(scope.Candidates[i]);
            }

            DiffPlan plan = AnimationPlanner.BuildDiffPlan(
                trackedCandidates,
                preVisualRects,
                _activeAnims,
                postTree,
                evalNowMs,
                startNowMs,
                _config);

            if (plan.UnchangedHandles.Count > 0)
            {
                _hider.BeginBatch();
                try
                {
                    for (int i = 0; i < plan.UnchangedHandles.Count; i++)
                    {
                        IntPtr h = plan.UnchangedHandles[i];
                        _hider.Restore(h);
                        ReleaseSpriteForHandle(h);
                        _activeAnims.Remove(h);
                    }
                }
                finally
                {
                    _hider.EndBatch();
                }
            }

            _activeAnims.Clear();
            for (int i = 0; i < plan.Animations.Count; i++)
            {
                ActiveWindowAnimation anim = plan.Animations[i];
                SpriteWindow sprite;
                if (_activeSprites.TryGetValue(anim.Handle, out sprite))
                {
                    _activeAnims[anim.Handle] = anim;
                    // Pre-allocate DIB surface ONLY when resizing so equal-size GPU moves stay zero-allocation.
                    if (anim.StartRect.Width != anim.TargetRect.Width || anim.StartRect.Height != anim.TargetRect.Height)
                    {
                        int maxW = Math.Max(anim.StartRect.Width, anim.TargetRect.Width) + 96;
                        int maxH = Math.Max(anim.StartRect.Height, anim.TargetRect.Height) + 96;
                        sprite.ReserveSurface(maxW, maxH);
                    }
                }
                else
                {
                    _hider.Restore(anim.Handle);
                }
            }

            // Rebase StartTimeMs AFTER unchanged restores & ReserveSurface so Frame 1 never jumps straight to 85%!
            if (_activeAnims.Count > 0)
            {
                long rebasedNowMs = clock.ElapsedMilliseconds;
                List<IntPtr> keys = new List<IntPtr>(_activeAnims.Keys);
                for (int i = 0; i < keys.Count; i++)
                {
                    IntPtr h = keys[i];
                    _activeAnims[h] = _activeAnims[h].WithStartTime(rebasedNowMs);
                }
            }

            return _activeAnims.Count > 0;
        }

        private void RunAnimationLoop(Stopwatch clock)
        {
            _inLoop = true;
            SetWatcherArmed(true);

            int fallbackIntervalMs = Math.Max(4, (int)Math.Round(1000.0 / Math.Max(30, _config.FallbackFps)));
            long deadlineMs = clock.ElapsedMilliseconds + _config.DurationMs + 500;
            List<KeyValuePair<SpriteWindow, IntRect>> frameBatch = new List<KeyValuePair<SpriteWindow, IntRect>>();

            while (!_abortRequested && _activeAnims.Count > 0)
            {
                // Align every frame cleanly right after VSync (also avoids wasting Frame 1 motionless at StartRect).
                WaitNextFrame(clock, _config.UseVsync, fallbackIntervalMs);

                PumpMessages();
                if (_abortRequested)
                    return;

                if (_queuedRetargets.Count > 0)
                {
                    MoveDirection nextDir = _queuedRetargets.Dequeue();
                    if (!BeginOrRetargetMove(nextDir, clock, true))
                        return;

                    deadlineMs = clock.ElapsedMilliseconds + _config.DurationMs + 500;
                    SetWatcherArmed(true);
                    continue;
                }

                long nowMs = clock.ElapsedMilliseconds;
                if (nowMs >= deadlineMs)
                {
                    Log("Animation watchdog deadline reached; restoring windows.");
                    return;
                }

                frameBatch.Clear();
                bool allDone = true;
                List<ActiveWindowAnimation> ordered = BuildOrderedActiveList();

                for (int i = 0; i < ordered.Count; i++)
                {
                    ActiveWindowAnimation anim = ordered[i];
                    SpriteWindow sprite;
                    if (!_activeSprites.TryGetValue(anim.Handle, out sprite))
                        continue;

                    if (!anim.IsComplete(nowMs, _config))
                        allDone = false;

                    IntRect rect = anim.EvaluateRect(nowMs, _config);
                    frameBatch.Add(new KeyValuePair<SpriteWindow, IntRect>(sprite, rect));
                }

                SpritePool.CommitBatch(frameBatch, false);

                if (allDone)
                    break;
            }

            if (_abortRequested)
                return;

            // Flicker-free handoff: snap to exact target, align to VSync, and reveal real windows.
            // For translucent sprites (e.g. WezTerm 0.7), reveal real windows and hide sprites in the SAME VSync frame
            // so two 70% surfaces never stack into a 91% dark flash during handoffDelayFrames.
            SetWatcherArmed(false);
            frameBatch.Clear();
            bool hasTranslucent = false;
            List<ActiveWindowAnimation> finalOrdered = BuildOrderedActiveList();
            for (int i = 0; i < finalOrdered.Count; i++)
            {
                SpriteWindow sprite;
                if (_activeSprites.TryGetValue(finalOrdered[i].Handle, out sprite))
                {
                    if (sprite.IsTranslucent)
                        hasTranslucent = true;
                    frameBatch.Add(new KeyValuePair<SpriteWindow, IntRect>(sprite, finalOrdered[i].TargetRect));
                }
            }
            SpritePool.CommitBatch(frameBatch, false);

            if (hasTranslucent)
            {
                WaitNextFrame(clock, _config.UseVsync, fallbackIntervalMs);
                _hider.RestoreAll();
                _sprites.ReleaseAll();
                _activeSprites.Clear();
                return;
            }

            _hider.RestoreAll();

            for (int f = 0; f < _config.HandoffDelayFrames; f++)
            {
                PumpMessages();
                if (_abortRequested || _queuedRetargets.Count > 0)
                    break;
                WaitNextFrame(clock, _config.UseVsync, fallbackIntervalMs);
            }
            // Any late keypress queued during handoff is drained iteratively by HandleMoveTrigger after cleanup.
        }

        private List<ActiveWindowAnimation> BuildOrderedActiveList()
        {
            List<ActiveWindowAnimation> list = new List<ActiveWindowAnimation>(_activeAnims.Values);
            if (_config.FocusedOnTop)
            {
                list.Sort(delegate(ActiveWindowAnimation a, ActiveWindowAnimation b)
                {
                    if (a.IsFocused == b.IsFocused)
                        return 0;
                    return a.IsFocused ? 1 : -1;
                });
            }
            return list;
        }

        private void ReleaseSpriteForHandle(IntPtr hwnd)
        {
            SpriteWindow sprite;
            if (_activeSprites.TryGetValue(hwnd, out sprite))
            {
                _activeSprites.Remove(hwnd);
                _sprites.Release(sprite);
            }
        }

        private void CleanupAllImmediate()
        {
            _activeAnims.Clear();
            _hider.RestoreAll();
            _activeSprites.Clear();
            _sprites.ReleaseAll();
            if (!_disposed)
            {
                _idleTrimTimer.Stop();
                _idleTrimTimer.Start();
            }
        }

        private void ForwardMoveOnly(MoveDirection direction)
        {
            _ipc.SendCommandSync("command move --direction " + CliOptions.DirectionToCliArg(direction), IpcTimeoutMs);
        }

        private void SetWatcherArmed(bool armed)
        {
            if (_abortWatcher != null)
                _abortWatcher.SetArmed(armed);
        }

        private static void PumpMessages()
        {
            MSG msg;
            while (PeekMessageW(out msg, IntPtr.Zero, 0, 0, PM_REMOVE))
            {
                TranslateMessage(ref msg);
                DispatchMessageW(ref msg);
            }
        }

        private static void WaitNextFrame(Stopwatch clock, bool useVsync, int fallbackIntervalMs)
        {
            long before = clock.ElapsedMilliseconds;
            if (useVsync)
            {
                try
                {
                    int hr = DwmFlush();
                    long elapsed = clock.ElapsedMilliseconds - before;
                    if (hr == 0 && elapsed >= 2)
                        return;
                }
                catch
                {
                }
            }

            int sleepMs = fallbackIntervalMs - (int)(clock.ElapsedMilliseconds - before);
            if (sleepMs > 0)
                Thread.Sleep(sleepMs);
        }

        public static void RunDemo(AnimationConfig config)
        {
            AnimationConfig cfg = config ?? AnimationConfig.CreateDefault();
            Rectangle area = Screen.PrimaryScreen.WorkingArea;
            int pad = 80;
            int gap = 16;
            int totalW = Math.Max(400, area.Width - pad * 2);
            int totalH = Math.Max(300, area.Height - pad * 2);
            int halfW = (totalW - gap) / 2;

            IntRect left50 = new IntRect(area.X + pad, area.Y + pad, halfW, totalH);
            IntRect right50 = new IntRect(area.X + pad + halfW + gap, area.Y + pad, totalW - halfW - gap, totalH);

            int wideW = (int)(totalW * 0.64);
            int narrowW = totalW - wideW - gap;
            IntRect leftWide = new IntRect(area.X + pad, area.Y + pad, wideW, totalH);
            IntRect rightNarrow = new IntRect(area.X + pad + wideW + gap, area.Y + pad, narrowW, totalH);

            using (SpritePool pool = new SpritePool())
            {
                SpriteWindow s1 = pool.Acquire();
                SpriteWindow s2 = pool.Acquire();
                int radius = cfg.RoundedCorners ? cfg.CornerRadiusPx : 0;

                s1.AttachBitmap(
                    ScreenCapture.CreateSyntheticCard(left50, Color.FromArgb(9, 19, 24), Color.FromArgb(56, 196, 229), "Focused Window (WezTerm 70%)", 0.70),
                    cfg.ResizeMode,
                    radius,
                    cfg.BorderEnabled,
                    cfg.BorderWidthPx,
                    cfg.ActiveBorderStartArgb,
                    cfg.ActiveBorderEndArgb);
                s2.AttachBitmap(
                    ScreenCapture.CreateSyntheticCard(right50, Color.FromArgb(31, 29, 46), Color.FromArgb(156, 207, 216), "Sibling Window (Code 100%)", 1.0),
                    cfg.ResizeMode,
                    radius,
                    cfg.BorderEnabled,
                    cfg.BorderWidthPx,
                    cfg.InactiveBorderArgb,
                    cfg.InactiveBorderArgb);

                List<KeyValuePair<SpriteWindow, IntRect>> init = new List<KeyValuePair<SpriteWindow, IntRect>>
                {
                    new KeyValuePair<SpriteWindow, IntRect>(s2, right50),
                    new KeyValuePair<SpriteWindow, IntRect>(s1, left50)
                };
                SpritePool.CommitBatch(init, true);
                Thread.Sleep(220);

                // Phase 1: Equal-size GPU swap (SWP_NOSIZE)
                AnimateDemoStep(cfg, s1, left50, right50, s2, right50, left50);
                Thread.Sleep(240);

                // Phase 2: Dwindle resize swap (focused returns left and expands, sibling narrows)
                AnimateDemoStep(cfg, s1, right50, leftWide, s2, left50, rightNarrow);
                Thread.Sleep(260);

                pool.ReleaseAll();
            }
        }

        private static void AnimateDemoStep(
            AnimationConfig cfg,
            SpriteWindow focusedSprite,
            IntRect focusedStart,
            IntRect focusedEnd,
            SpriteWindow siblingSprite,
            IntRect siblingStart,
            IntRect siblingEnd)
        {
            Stopwatch clock = Stopwatch.StartNew();
            int fallbackMs = Math.Max(4, (int)Math.Round(1000.0 / Math.Max(30, cfg.FallbackFps)));
            List<KeyValuePair<SpriteWindow, IntRect>> batch = new List<KeyValuePair<SpriteWindow, IntRect>>(2);

            while (true)
            {
                PumpMessages();
                double raw = Math.Min(1.0, (double)clock.ElapsedMilliseconds / Math.Max(40, cfg.DurationMs));
                double eased = AnimationMath.EvaluateCubicBezier(cfg.BezierX1, cfg.BezierY1, cfg.BezierX2, cfg.BezierY2, raw);

                IntRect r1 = AnimationMath.LerpRect(focusedStart, focusedEnd, eased);
                IntRect r2 = AnimationMath.LerpRect(siblingStart, siblingEnd, eased);

                batch.Clear();
                batch.Add(new KeyValuePair<SpriteWindow, IntRect>(siblingSprite, r2));
                batch.Add(new KeyValuePair<SpriteWindow, IntRect>(focusedSprite, r1));
                SpritePool.CommitBatch(batch, false);

                if (raw >= 1.0)
                    break;

                WaitNextFrame(clock, cfg.UseVsync, fallbackMs);
            }
        }

        private void Log(string msg)
        {
            if (_onLog != null)
            {
                try { _onLog(msg); } catch { }
            }
        }

        public void Dispose()
        {
            if (_disposed)
                return;
            _disposed = true;
            _idleTrimTimer.Stop();
            _idleTrimTimer.Dispose();
            SetWatcherArmed(false);
            CleanupAllImmediate();
            _wsCache.Clear();
            try { _wsStage.Dispose(); } catch { }
        }
    }
}
