using System;
using System.Collections.Generic;
using System.Drawing;
using GlazeInactiveDim;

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

    private sealed class FakeOpacityBackend : IWindowOpacityBackend
    {
        public Dictionary<IntPtr, long> ExStyles = new Dictionary<IntPtr, long>();
        public Dictionary<IntPtr, bool> HasLwa = new Dictionary<IntPtr, bool>();
        public Dictionary<IntPtr, byte> Alphas = new Dictionary<IntPtr, byte>();

        public void Add(IntPtr h, long exStyle = 0, bool hasLwa = false, byte alpha = 255)
        {
            ExStyles[h] = exStyle;
            HasLwa[h] = hasLwa;
            Alphas[h] = alpha;
        }

        public bool IsWindow(IntPtr hwnd) { return ExStyles.ContainsKey(hwnd); }
        public long GetExStyle(IntPtr hwnd) { return ExStyles.ContainsKey(hwnd) ? ExStyles[hwnd] : 0; }
        public bool SetExStyle(IntPtr hwnd, long exStyle) { if (!ExStyles.ContainsKey(hwnd)) return false; ExStyles[hwnd] = exStyle; return true; }
        public bool TryGetLayeredAttributes(IntPtr hwnd, out uint ck, out byte a, out uint f)
        {
            ck = 0; f = 2; a = 255;
            if (!HasLwa.ContainsKey(hwnd) || !HasLwa[hwnd]) return false;
            a = Alphas[hwnd];
            return true;
        }
        public bool TrySetLayeredAttributes(IntPtr hwnd, uint ck, byte a, uint f)
        {
            if (!ExStyles.ContainsKey(hwnd)) return false;
            HasLwa[hwnd] = true;
            Alphas[hwnd] = a;
            return true;
        }
    }

    private sealed class FakeBorderBackend : IWindowBorderBackend
    {
        public HashSet<IntPtr> Alive = new HashSet<IntPtr>();
        public Dictionary<IntPtr, uint> Colors = new Dictionary<IntPtr, uint>();
        public int SetCalls;

        public void Add(IntPtr h) { Alive.Add(h); }
        public void Remove(IntPtr h) { Alive.Remove(h); }
        public bool IsWindow(IntPtr hwnd) { return Alive.Contains(hwnd); }
        public bool SetBorderColor(IntPtr hwnd, uint color)
        {
            if (!Alive.Contains(hwnd)) return false;
            SetCalls++;
            Colors[hwnd] = color;
            return true;
        }
    }

    private static void TestBorderSuppressor()
    {
        InactiveDimConfig baseCfg = InactiveDimConfig.CreateDefault();
        AssertEq(true, baseCfg.WithFocus(FocusOptions.Preset("balanced")).HideNativeBorders, "pill hides native borders");
        AssertEq(true, baseCfg.WithFocus(FocusOptions.Preset("off")).HideNativeBorders, "off hides native borders");
        AssertEq(false, baseCfg.WithFocus(FocusOptions.Preset("classic")).HideNativeBorders, "borders preset keeps native borders");

        FakeBorderBackend fake = new FakeBorderBackend();
        IntPtr hWez = new IntPtr(201);
        IntPtr hCode = new IntPtr(202);
        IntPtr hFull = new IntPtr(203);
        IntPtr hMin = new IntPtr(204);
        IntPtr hHidden = new IntPtr(205);
        fake.Add(hWez);
        fake.Add(hCode);
        fake.Add(hFull);
        fake.Add(hMin);
        fake.Add(hHidden);

        using (WindowBorderSuppressor borders = new WindowBorderSuppressor(fake))
        {
            var snap = new List<DimWindowNode>
            {
                new DimWindowNode(hWez, "wezterm-gui", "scratchpad", "floating", "shown", true),
                new DimWindowNode(hCode, "Code", "main.cs", "tiling", "shown", false),
                new DimWindowNode(hFull, "cs2", "CS2", "fullscreen", "shown", true),
                new DimWindowNode(hMin, "zen", "Zen", "minimized", "shown", false),
                new DimWindowNode(hHidden, "wezterm-gui", "S", "floating", "hidden", false),
            };
            borders.Reconcile(snap, true);
            AssertEq(3, borders.SuppressedCount, "suppresses visible and cloaked floating/tiling windows");
            AssertEq(WindowBorderSuppressor.ColorNone, fake.Colors[hWez], "wezterm scratchpad border none");
            AssertEq(WindowBorderSuppressor.ColorNone, fake.Colors[hCode], "tiled Code border none");
            AssertEq(WindowBorderSuppressor.ColorNone, fake.Colors[hHidden], "cloaked/hidden workspace window border none");
            AssertEq(false, fake.Colors.ContainsKey(hFull), "fullscreen untouched");
            AssertEq(false, fake.Colors.ContainsKey(hMin), "minimized untouched");

            // Re-applies on subsequent reconcile (recovers if DWM/WM resets attribute)
            int callsBefore = fake.SetCalls;
            borders.Reconcile(snap, true);
            AssertEq(callsBefore + 3, fake.SetCalls, "re-applies DWMWA_COLOR_NONE on reconcile");

            // Prunes dead window handles
            fake.Remove(hCode);
            borders.Reconcile(new List<DimWindowNode> { snap[0] }, true);
            AssertEq(2, borders.SuppressedCount, "dead handle pruned");

            // Restores DWMWA_COLOR_DEFAULT when switching back to borders mode
            borders.Reconcile(new List<DimWindowNode> { snap[0] }, false);
            AssertEq(0, borders.SuppressedCount, "cleared when disabled");
            AssertEq(WindowBorderSuppressor.ColorDefault, fake.Colors[hWez], "border color restored to default");
            AssertEq(WindowBorderSuppressor.ColorDefault, fake.Colors[hHidden], "hidden window border color restored to default");

            // Dispose also restores
            borders.Reconcile(new List<DimWindowNode> { snap[0] }, true);
            AssertEq(WindowBorderSuppressor.ColorNone, fake.Colors[hWez], "re-suppressed before dispose");
        }
        AssertEq(WindowBorderSuppressor.ColorDefault, fake.Colors[hWez], "border color restored on dispose");

        string monitorsJson =
            "{\"data\":{\"monitors\":[{\"children\":[" +
            "{\"type\":\"workspace\",\"name\":\"1\",\"isDisplayed\":true,\"children\":[" +
            "{\"type\":\"window\",\"handle\":501,\"processName\":\"wezterm-gui\",\"title\":\"term\",\"displayState\":\"shown\",\"hasFocus\":true,\"state\":{\"type\":\"tiling\"}}" +
            "]}," +
            "{\"type\":\"workspace\",\"name\":\"2\",\"isDisplayed\":false,\"children\":[" +
            "{\"type\":\"window\",\"handle\":502,\"processName\":\"Code\",\"title\":\"app\",\"displayState\":\"hidden\",\"hasFocus\":false,\"state\":{\"type\":\"tiling\"}}" +
            "]}" +
            "]}]}}";
        AssertEq(1, GlazeDimParser.ParseVisibleWindows(monitorsJson).Count, "ParseVisibleWindows keeps displayed workspaces only");
        AssertEq(2, GlazeDimParser.ParseAllWindows(monitorsJson).Count, "ParseAllWindows includes hidden workspaces for border suppression");
    }

    private static void TestOverlay()
    {
        var monitor = new Rectangle(-1920, 0, 1920, 1080);
        var work = new Rectangle(-1920, 36, 1920, 1044);
        var window = new Rectangle(-1910, 46, 900, 500);
        AssertEq(false, FocusOverlayLayout.Eligible("WorkerW", monitor, window), "ignore desktop");
        AssertEq(false, FocusOverlayLayout.Eligible("Chrome_WidgetWin_1", monitor, monitor), "ignore fullscreen");
        AssertEq(true, FocusOverlayLayout.Eligible("Chrome_WidgetWin_1", monitor, window), "visible monitor");
        AssertEq(new Rectangle(-1480, 39, 40, 4),
            FocusOverlayLayout.Marker(window, work, 96, false, false, 40, 4), "center upper gap");
        AssertEq(new Rectangle(-1466, 550, 12, 12),
            FocusOverlayLayout.Marker(window, monitor, 192, true, true, 40, 4), "dot lower gap high DPI");
        AssertEq(true, work.Contains(FocusOverlayLayout.Marker(work, work, 96, false, false, 40, 4)),
            "maximized marker avoids status bar");
        AssertEq(1.0, FocusOverlayLayout.Progress(0, 0), "instant motion");
        AssertEq(1.0, FocusOverlayLayout.Progress(201, 200), "finished motion");
        AssertEq(true, FocusOverlayLayout.Progress(100, 200) > 0.5, "ease out");
        string palette = "base:\n  rose:\n    hex: \"#000000\"\naccent:\n  rose:\n    hex: \"#456789\"\n";
        AssertEq(Color.FromArgb(0x45, 0x67, 0x89), FocusOverlayLayout.Accent(palette, "auto"), "palette primary");
        AssertEq(SystemColors.Highlight, FocusOverlayLayout.Accent(palette, "iris"), "missing accent");
        AssertEq(Color.FromArgb(0x45, 0x67, 0x89), FocusOverlayLayout.Accent(palette.TrimEnd(), "rose"), "final entry");
        AssertEq(SystemColors.Highlight, FocusOverlayLayout.Accent("accent:\n  rose:\n  iris:\n    hex: \"#345678\"\n", "rose"), "no accent bleed");
    }

    private sealed class FakeAcrylicBackend : IAcrylicBackdropBackend
    {
        public sealed class WinState
        {
            public bool Visible = true;
            public bool Cloaked;
            public string ClassName = AcrylicBackdropRestorer.WezTermClassName;
            public bool HasBackdrop = true;
            public int Backdrop = AcrylicBackdropRestorer.BackdropAcrylic;
            public bool FailDisable;
        }

        public Dictionary<IntPtr, WinState> Windows = new Dictionary<IntPtr, WinState>();
        public IntPtr Foreground = IntPtr.Zero;
        public List<string> Trace = new List<string>();

        public void Add(IntPtr h, WinState state) { Windows[h] = state; }
        public bool IsWindow(IntPtr hwnd) { return Windows.ContainsKey(hwnd); }
        public bool IsWindowVisible(IntPtr hwnd) { return Windows.ContainsKey(hwnd) && Windows[hwnd].Visible; }
        public bool IsWindowCloaked(IntPtr hwnd) { return Windows.ContainsKey(hwnd) && Windows[hwnd].Cloaked; }
        public string GetClassName(IntPtr hwnd) { return Windows.ContainsKey(hwnd) ? Windows[hwnd].ClassName : string.Empty; }
        public bool TryGetSystemBackdropType(IntPtr hwnd, out int backdropType)
        {
            backdropType = 0;
            WinState s;
            if (!Windows.TryGetValue(hwnd, out s) || !s.HasBackdrop) return false;
            backdropType = s.Backdrop;
            return true;
        }
        public bool SetSystemBackdropType(IntPtr hwnd, int backdropType)
        {
            WinState s;
            if (!Windows.TryGetValue(hwnd, out s)) return false;
            Trace.Add("bd:" + hwnd.ToInt64() + ":" + backdropType);
            if (backdropType == AcrylicBackdropRestorer.BackdropNone && s.FailDisable)
                return false;
            s.Backdrop = backdropType;
            return true;
        }
        public bool IsForegroundWindow(IntPtr hwnd) { return hwnd != IntPtr.Zero && Foreground == hwnd; }
        public void SendNcActivate(IntPtr hwnd, bool active)
        {
            Trace.Add("nc:" + hwnd.ToInt64() + ":" + (active ? "1" : "0"));
        }
    }

    private static void TestAcrylicRestorer()
    {
        FakeAcrylicBackend fake = new FakeAcrylicBackend();
        IntPtr hFocusedWez = new IntPtr(301);
        IntPtr hUnfocusedWez = new IntPtr(302);
        IntPtr hManualClean = new IntPtr(303);
        IntPtr hCloakedWez = new IntPtr(304);
        IntPtr hHiddenWez = new IntPtr(305);
        IntPtr hZen = new IntPtr(306);
        IntPtr hFailDisable = new IntPtr(307);

        fake.Add(hFocusedWez, new FakeAcrylicBackend.WinState());
        fake.Add(hUnfocusedWez, new FakeAcrylicBackend.WinState());
        fake.Add(hManualClean, new FakeAcrylicBackend.WinState { Backdrop = AcrylicBackdropRestorer.BackdropNone });
        fake.Add(hCloakedWez, new FakeAcrylicBackend.WinState { Cloaked = true });
        fake.Add(hHiddenWez, new FakeAcrylicBackend.WinState { Visible = false });
        fake.Add(hZen, new FakeAcrylicBackend.WinState { ClassName = "MozillaWindowClass" });
        fake.Add(hFailDisable, new FakeAcrylicBackend.WinState { FailDisable = true });
        fake.Foreground = hFocusedWez;

        AcrylicBackdropRestorer restorer = new AcrylicBackdropRestorer(fake);

        // 1. Focused WezTerm cycles backdrop 1 -> 3 without touching WM_NCACTIVATE
        AssertEq(true, restorer.TryRestore(hFocusedWez), "focused WezTerm restored");
        AssertEq("bd:301:1,bd:301:3", string.Join(",", fake.Trace.ToArray()), "focused WezTerm exact sequence");
        AssertEq(AcrylicBackdropRestorer.BackdropAcrylic, fake.Windows[hFocusedWez].Backdrop, "focused backdrop stays Acrylic");

        // 2. Unfocused WezTerm brackets backdrop cycle with WM_NCACTIVATE(1) ... WM_NCACTIVATE(0)
        fake.Trace.Clear();
        AssertEq(true, restorer.TryRestore(hUnfocusedWez), "unfocused WezTerm restored");
        AssertEq("nc:302:1,bd:302:1,bd:302:3,nc:302:0", string.Join(",", fake.Trace.ToArray()), "unfocused WezTerm exact sequence");
        AssertEq(AcrylicBackdropRestorer.BackdropAcrylic, fake.Windows[hUnfocusedWez].Backdrop, "unfocused backdrop stays Acrylic");

        // 3. Manual Disable / cloaked / hidden / non-WezTerm windows are ignored
        fake.Trace.Clear();
        AssertEq(false, restorer.TryRestore(hManualClean), "manual Disable preserved");
        AssertEq(false, restorer.TryRestore(hCloakedWez), "cloaked WezTerm skipped");
        AssertEq(false, restorer.TryRestore(hHiddenWez), "hidden WezTerm skipped");
        AssertEq(false, restorer.TryRestore(hZen), "non-WezTerm window skipped");
        AssertEq(false, restorer.TryRestore(IntPtr.Zero), "zero hwnd skipped");
        AssertEq(0, fake.Trace.Count, "no calls on skipped windows");

        // 4. Failed disable on unfocused window still resets WM_NCACTIVATE(0)
        fake.Trace.Clear();
        AssertEq(false, restorer.TryRestore(hFailDisable), "failed disable returns false");
        AssertEq("nc:307:1,bd:307:1,nc:307:0", string.Join(",", fake.Trace.ToArray()), "failed disable resets WM_NCACTIVATE");

        // 5. RestoreAll counts only eligible WezTerm Acrylic windows
        fake.Trace.Clear();
        int count = restorer.RestoreAll(new[] { hFocusedWez, hUnfocusedWez, hManualClean, hCloakedWez, hHiddenWez, hZen });
        AssertEq(2, count, "RestoreAll restores both visible Acrylic WezTerm windows");
        // 6. Theme broadcast debounce policy coalesces burst into single restore pass
        AcrylicThemeRefreshPolicy policy = new AcrylicThemeRefreshPolicy(180);
        AssertEq(false, policy.IsPending, "policy starts idle");
        AssertEq(false, policy.OnBroadcast(0x000F, 100), "WM_PAINT ignored");
        AssertEq(true, policy.OnBroadcast(AcrylicThemeRefreshPolicy.WM_THEMECHANGED, 100), "WM_THEMECHANGED arms refresh");
        AssertEq(true, policy.IsPending, "pending after WM_THEMECHANGED");
        AssertEq(false, policy.ShouldFlush(250), "does not flush before debounce");
        // Second broadcast in burst extends debounce window
        AssertEq(true, policy.OnBroadcast(AcrylicThemeRefreshPolicy.WM_DWMCOLORIZATIONCOLORCHANGED, 250), "colorization extends debounce");
        AssertEq(false, policy.ShouldFlush(350), "still debouncing after extension");
        AssertEq(true, policy.ShouldFlush(430), "flushes once debounce expires");
        AssertEq(false, policy.IsPending, "idle after flush");
        AssertEq(false, policy.ShouldFlush(500), "does not double-flush");
        AssertEq(true, policy.OnBroadcast(AcrylicThemeRefreshPolicy.WM_SETTINGCHANGE, 600), "WM_SETTINGCHANGE arms refresh");
        AssertEq(true, policy.OnBroadcast(AcrylicThemeRefreshPolicy.WM_DWMCOMPOSITIONCHANGED, 620), "WM_DWMCOMPOSITIONCHANGED arms refresh");
        AssertEq(true, policy.OnBroadcast(AcrylicThemeRefreshPolicy.WM_SYSCOLORCHANGE, 650), "WM_SYSCOLORCHANGE arms refresh");
        AssertEq(false, policy.ShouldFlush(800), "debounce extended by WM_SYSCOLORCHANGE");
        AssertEq(true, policy.ShouldFlush(830), "flushes after setting+dwm+syscolor burst");
    }

    private sealed class FakeStartupShieldBackend : IStartupShieldBackend
    {
        public sealed class WinState
        {
            public bool Visible;
            public string ClassName = AcrylicBackdropRestorer.WezTermClassName;
            public WindowRect Rect;
            public long ExStyle = 0x10;
            public byte Alpha = 255;
        }

        public Dictionary<IntPtr, WinState> Windows = new Dictionary<IntPtr, WinState>();
        public void Add(IntPtr h, WinState s) { Windows[h] = s; }
        public void Remove(IntPtr h) { Windows.Remove(h); }
        public bool IsWindow(IntPtr hwnd) { return Windows.ContainsKey(hwnd); }
        public bool IsWindowVisible(IntPtr hwnd) { return Windows.ContainsKey(hwnd) && Windows[hwnd].Visible; }
        public string GetClassName(IntPtr hwnd) { return Windows.ContainsKey(hwnd) ? Windows[hwnd].ClassName : string.Empty; }
        public bool TryGetWindowRect(IntPtr hwnd, out WindowRect rect)
        {
            WinState s;
            if (!Windows.TryGetValue(hwnd, out s)) { rect = new WindowRect(); return false; }
            rect = s.Rect;
            return true;
        }
        public long GetExStyle(IntPtr hwnd) { return Windows.ContainsKey(hwnd) ? Windows[hwnd].ExStyle : 0; }
        public bool SetExStyle(IntPtr hwnd, long exStyle) { if (!Windows.ContainsKey(hwnd)) return false; Windows[hwnd].ExStyle = exStyle; return true; }
        public bool TrySetLayeredAlpha(IntPtr hwnd, byte alpha) { if (!Windows.ContainsKey(hwnd)) return false; Windows[hwnd].Alpha = alpha; return true; }
    }

    private static void TestStartupShield()
    {
        FakeStartupShieldBackend fake = new FakeStartupShieldBackend();
        IntPtr hWez = new IntPtr(401);
        IntPtr hOther = new IntPtr(402);
        IntPtr hAlreadyLayered = new IntPtr(403);
        IntPtr hFailsafe = new IntPtr(404);

        fake.Add(hWez, new FakeStartupShieldBackend.WinState
        {
            Visible = false,
            ExStyle = 0x0,
            Rect = new WindowRect { Left = -32000, Top = -32000, Right = -31136, Bottom = -31416 }
        });
        fake.Add(hOther, new FakeStartupShieldBackend.WinState
        {
            Visible = true,
            ClassName = "Notepad",
            Rect = new WindowRect { Left = 100, Top = 100, Right = 800, Bottom = 600 }
        });
        fake.Add(hAlreadyLayered, new FakeStartupShieldBackend.WinState
        {
            Visible = false,
            ExStyle = 0x10 | WezTermStartupShield.WS_EX_LAYERED
        });
        fake.Add(hFailsafe, new FakeStartupShieldBackend.WinState
        {
            Visible = false,
            ExStyle = 0x10,
            Rect = new WindowRect { Left = -32000, Top = -32000, Right = -31136, Bottom = -31416 }
        });

        using (WezTermStartupShield shield = new WezTermStartupShield(fake, 110, 600))
        {
            AssertEq(false, shield.OnWindowCreated(hOther, 0), "non-WezTerm ignored");
            AssertEq(false, shield.OnWindowCreated(hAlreadyLayered, 0), "already layered deferred check");
            AssertEq(false, shield.OnWindowShown(hAlreadyLayered, 10), "already layered skipped on show");

            // CREATE records window without mutating ExStyle yet (preserves DragAcceptFiles 0x10 set before SHOW)
            AssertEq(false, shield.OnWindowCreated(hWez, 100), "hidden CREATE defers shielding until SHOW");
            AssertEq(0, shield.ActiveCount, "not armed until SHOW");
            fake.Windows[hWez].ExStyle = 0x10; // DragAcceptFiles runs between CREATE and SHOW

            // Shown off-screen: armed with WS_EX_LAYERED | WS_EX_ACCEPTFILES and alpha=0
            fake.Windows[hWez].Visible = true;
            AssertEq(true, shield.OnWindowShown(hWez, 300), "shield armed on SHOW");
            AssertEq(1, shield.ActiveCount, "1 active shield");
            AssertEq((byte)0, fake.Windows[hWez].Alpha, "shielded alpha=0");
            AssertEq(0x10L | WezTermStartupShield.WS_EX_LAYERED, fake.Windows[hWez].ExStyle, "WS_EX_ACCEPTFILES preserved while shielded");
            AssertEq(0, shield.Tick(350), "stays hidden while off-screen");

            // GlazeWM tiles it on-screen at t=380 -> arms settle timer (380 + 110 = 490)
            fake.Windows[hWez].Rect = new WindowRect { Left = 966, Top = 57, Right = 1908, Bottom = 1188 };
            AssertEq(0, shield.Tick(380), "armed on first on-screen frame");
            AssertEq(0, shield.Tick(480), "still shielded before settle completes");
            AssertEq((byte)0, fake.Windows[hWez].Alpha, "still alpha=0 during settle");

            // At t=490 -> revealed cleanly & WS_EX_LAYERED stripped while keeping WS_EX_ACCEPTFILES (0x10)
            AssertEq(1, shield.Tick(490), "revealed after settle");
            AssertEq(0, shield.ActiveCount, "shield cleared");
            AssertEq((byte)255, fake.Windows[hWez].Alpha, "alpha restored 255");
            AssertEq(0x10L, fake.Windows[hWez].ExStyle, "WS_EX_LAYERED stripped and WS_EX_ACCEPTFILES preserved");

            // Unrelated SHOW on existing WezTerm window (no prior CREATE) is ignored
            AssertEq(false, shield.OnWindowShown(hWez, 550), "existing window SHOW ignored");
            AssertEq(0, shield.ActiveCount, "no re-shield on existing window");

            // Failsafe: a window that never moves on-screen still reveals at hard deadline
            shield.OnWindowCreated(hFailsafe, 1000);
            fake.Windows[hFailsafe].Visible = true;
            AssertEq(true, shield.OnWindowShown(hFailsafe, 1000), "failsafe window shielded on SHOW");
            AssertEq(0, shield.Tick(1500), "still shielded before deadline");
            AssertEq(1, shield.Tick(1600), "hard failsafe reveals window");
            AssertEq((byte)255, fake.Windows[hFailsafe].Alpha, "failsafe alpha restored");
            AssertEq(0x10L, fake.Windows[hFailsafe].ExStyle, "failsafe strips layered and preserves 0x10");
        }
    }

    public static int Main()
    {
        TestOverlay();
        TestBorderSuppressor();
        TestAcrylicRestorer();
        TestStartupShield();
        foreach (string key in new[] { "balanced", "minimal", "ambient", "dynamic", "clean", "classic", "off" })
            AssertEq(key, FocusOptions.Preset(key).PresetKey, "preset " + key);
        AssertEq(6, FocusOptions.Preset("balanced").Dim, "balanced opacity");
        string path = System.IO.Path.GetTempFileName();
        try
        {
            AssertEq("balanced", FocusOptions.Load(path).PresetKey, "bad settings fallback");
            System.IO.File.WriteAllText(path, @"{""Trail"":false,""Marker"":""none"",""Dim"":0}");
            var legacy = FocusOptions.Load(path);
            AssertEq("off", legacy.PresetKey, "legacy off preset");
            legacy.Save(path);
            AssertEq(false, System.IO.File.ReadAllText(path).Contains("Trail"), "trail independent of presets");
            var options = FocusOptions.Preset("minimal");
            options.Marker = "dot";
            options.Width = 1000;
            options.Dim = -2;
            options.Save(path);
            var saved = FocusOptions.Load(path);
            AssertEq("custom", saved.PresetKey, "custom dot");
            AssertEq(80, saved.Width, "bounded width");
            AssertEq(0, saved.Dim, "bounded dim");
            saved.Save(path);
            AssertEq("dot", FocusOptions.Load(path).Marker, "atomic update");
        }
        finally { System.IO.File.Delete(path); }

        InactiveDimConfig cfg = InactiveDimConfig.CreateDefault();
        var balanced = cfg.WithFocus(FocusOptions.Preset("balanced"));
        AssertEq((byte)240, balanced.TargetAlphaByte, "balanced inactive alpha");
        AssertEq(false, cfg.WithFocus(FocusOptions.Preset("off")).Enabled, "disable inactive alpha");
        AssertEq(true, cfg.Enabled, "default enabled");
        AssertEq((byte)230, cfg.TargetAlphaByte, "0.90 -> 230");

        // Policy checks
        AssertEq(false, DimPolicy.ShouldDim(new DimWindowNode(new IntPtr(1), "Code", "App.cs", "tiling", "shown", true), cfg), "focused never dimmed");
        AssertEq(true, DimPolicy.ShouldDim(new DimWindowNode(new IntPtr(2), "Code", "App.cs", "tiling", "shown", false), cfg), "unfocused Code dimmed");
        AssertEq(false, DimPolicy.ShouldDim(new DimWindowNode(new IntPtr(3), "wezterm-gui", "pwsh", "tiling", "shown", false), cfg), "wezterm skipped");
        AssertEq(false, DimPolicy.ShouldDim(new DimWindowNode(new IntPtr(4), "mpv", "movie.mkv", "tiling", "shown", false), cfg), "mpv skipped");
        AssertEq(false, DimPolicy.ShouldDim(new DimWindowNode(new IntPtr(5), "zen", "Lofi Hip Hop - YouTube - Zen", "tiling", "shown", false), cfg), "YouTube title skipped");
        AssertEq(false, DimPolicy.ShouldDim(new DimWindowNode(new IntPtr(6), "Code", "App.cs", "fullscreen", "shown", false), cfg), "fullscreen skipped");
        AssertEq(false, DimPolicy.ShouldDim(new DimWindowNode(new IntPtr(7), "Code", "App.cs", "tiling", "hidden", false), cfg), "hidden skipped");

        // Dimmer lifecycle + ULW/WindowHider safety guards
        FakeOpacityBackend fake = new FakeOpacityBackend();
        IntPtr hCode = new IntPtr(101);
        IntPtr hUlw = new IntPtr(102);
        IntPtr hAnimHidden = new IntPtr(103);
        fake.Add(hCode, 0L, false, 255);
        fake.Add(hUlw, 0x00080000L, false, 255);       // WS_EX_LAYERED without LWA -> ULW!
        fake.Add(hAnimHidden, 0x00080000L, true, 0);   // Hidden by WindowHider (alpha==0)

        using (WindowDimmer dimmer = new WindowDimmer(fake))
        {
            List<DimWindowNode> snap1 = new List<DimWindowNode>
            {
                new DimWindowNode(hCode, "Code", "main.py", "tiling", "shown", false),
                new DimWindowNode(hUlw, "Overlay", "HUD", "floating", "shown", false),
                new DimWindowNode(hAnimHidden, "Code", "other.py", "tiling", "shown", false),
            };
            dimmer.Reconcile(snap1, cfg);
            AssertEq(1, dimmer.DimmedCount, "only normal unfocused window dimmed");
            AssertEq((byte)230, fake.Alphas[hCode], "Code alpha dimmed");
            AssertEq(true, (fake.ExStyles[hCode] & 0x00080000L) != 0, "layered added to Code");
            AssertEq(false, fake.HasLwa[hUlw], "ULW window untouched");
            AssertEq((byte)0, fake.Alphas[hAnimHidden], "WindowHider alpha=0 untouched");

            // Focus returns to Code -> restored cleanly & WS_EX_LAYERED removed
            List<DimWindowNode> snap2 = new List<DimWindowNode>
            {
                new DimWindowNode(hCode, "Code", "main.py", "tiling", "shown", true),
            };
            dimmer.Reconcile(snap2, cfg);
            AssertEq(0, dimmer.DimmedCount, "restored on focus");
            AssertEq((byte)255, fake.Alphas[hCode], "alpha restored 255");
            AssertEq(0L, fake.ExStyles[hCode] & 0x00080000L, "WS_EX_LAYERED stripped on restore");
        }

        if (_failed > 0)
        {
            Console.Error.WriteLine("{0} test(s) failed.", _failed);
            return 1;
        }
        Console.WriteLine("OK: all GlazeInactiveDim tests passed.");
        return 0;
    }
}
