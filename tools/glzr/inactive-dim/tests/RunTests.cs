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
            AssertEq(2, borders.SuppressedCount, "suppresses visible floating/tiling only");
            AssertEq(WindowBorderSuppressor.ColorNone, fake.Colors[hWez], "wezterm scratchpad border none");
            AssertEq(WindowBorderSuppressor.ColorNone, fake.Colors[hCode], "tiled Code border none");
            AssertEq(false, fake.Colors.ContainsKey(hFull), "fullscreen untouched");
            AssertEq(false, fake.Colors.ContainsKey(hMin), "minimized untouched");
            AssertEq(false, fake.Colors.ContainsKey(hHidden), "hidden untouched");

            // Re-applies on subsequent reconcile (recovers if DWM/WM resets attribute)
            int callsBefore = fake.SetCalls;
            borders.Reconcile(snap, true);
            AssertEq(callsBefore + 2, fake.SetCalls, "re-applies DWMWA_COLOR_NONE on reconcile");

            // Prunes dead window handles
            fake.Remove(hCode);
            borders.Reconcile(new List<DimWindowNode> { snap[0] }, true);
            AssertEq(1, borders.SuppressedCount, "dead handle pruned");

            // Restores DWMWA_COLOR_DEFAULT when switching back to borders mode
            borders.Reconcile(new List<DimWindowNode> { snap[0] }, false);
            AssertEq(0, borders.SuppressedCount, "cleared when disabled");
            AssertEq(WindowBorderSuppressor.ColorDefault, fake.Colors[hWez], "border color restored to default");

            // Dispose also restores
            borders.Reconcile(new List<DimWindowNode> { snap[0] }, true);
            AssertEq(WindowBorderSuppressor.ColorNone, fake.Colors[hWez], "re-suppressed before dispose");
        }
        AssertEq(WindowBorderSuppressor.ColorDefault, fake.Colors[hWez], "border color restored on dispose");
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

    public static int Main()
    {
        TestOverlay();
        TestBorderSuppressor();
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
