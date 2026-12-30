using System;
using System.Collections.Generic;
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

    public static int Main()
    {
        InactiveDimConfig cfg = InactiveDimConfig.CreateDefault();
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
