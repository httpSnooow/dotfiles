using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

namespace GlazeWallpaperTransition
{
    internal static class Program
    {
        private const string ReadyEventName = "Local\\GlazeWMWallpaperTransition_Ready";
        private const string RevealEventName = "Local\\GlazeWMWallpaperTransition_Reveal";
        private const string CancelEventName = "Local\\GlazeWMWallpaperTransition_Cancel";

        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr value);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [STAThread]
        public static int Main(string[] args)
        {
            EnableDpi();
            TransitionOptions opts = TransitionOptions.Parse(args);

            if (opts.Mode == TransitionMode.SignalReveal)
            {
                try
                {
                    using (EventWaitHandle ev = EventWaitHandle.OpenExisting(RevealEventName))
                        ev.Set();
                }
                catch { }
                return 0;
            }

            if (opts.Mode == TransitionMode.ApproveWindhawk)
            {
                return SystemHelpers.RunApproveWindhawk(opts);
            }

            if (opts.Mode == TransitionMode.WinThemeNative)
            {
                return SystemHelpers.RunWinThemeNative(opts);
            }

            if (opts.DryRun)
            {
                Console.WriteLine("DRY-RUN mode=" + opts.Mode + " duration=" + opts.DurationMs + "ms new=" + opts.NewImagePath);
                return 0;
            }

            try
            {
                if (opts.Mode == TransitionMode.ScreenReveal)
                    return RunScreenReveal(opts);
                if (opts.Mode == TransitionMode.ScreenFade)
                    return RunScreenFadeMultiMonitor(opts);
                return RunWallpaperTransition(opts);
            }
            catch
            {
                return 0;
            }
        }

        private static int RunWallpaperTransition(TransitionOptions opts)
        {
            if (string.IsNullOrWhiteSpace(opts.NewImagePath) || !File.Exists(opts.NewImagePath))
                return 0;

            string oldPath = opts.OldImagePath;
            if (string.IsNullOrWhiteSpace(oldPath) || !File.Exists(oldPath))
                oldPath = ReadCurrentDesktopWallpaper();

            Screen scr = Screen.PrimaryScreen;
            Rectangle bounds = scr.Bounds;

            int[] newPx = DCompTransitionStage.LoadImageToPremulPixels(opts.NewImagePath, bounds.Width, bounds.Height);
            int[] oldPx = (!string.IsNullOrWhiteSpace(oldPath) && File.Exists(oldPath))
                ? DCompTransitionStage.LoadImageToPremulPixels(oldPath, bounds.Width, bounds.Height)
                : DCompTransitionStage.CaptureScreenToPremulPixels(bounds);

            bool wantGrow = opts.Mode == TransitionMode.Grow;
            using (DCompTransitionStage stage = new DCompTransitionStage())
            {
                if (!stage.Initialize(bounds, false, wantGrow))
                    return 0;

                stage.UploadBase(oldPx, bounds.Width, bounds.Height);
                stage.UploadTop(newPx, bounds.Width, bounds.Height);

                float ox, oy, maxR;
                Point cur = Cursor.Position;
                Point localCur = new Point(cur.X - bounds.X, cur.Y - bounds.Y);
                TransitionMath.ComputeGrowGeometry(bounds.Width, bounds.Height, opts.Origin, localCur, out ox, out oy, out maxR);

                bool useGrow = wantGrow && stage.HasCircularClip;
                if (useGrow)
                {
                    stage.SetTopOpacity(1.0f);
                    stage.SetCircularClip(ox, oy, 1f);
                }
                else
                {
                    stage.SetTopOpacity(0.0f);
                }
                stage.Commit(true);

                Stopwatch sw = Stopwatch.StartNew();
                while (true)
                {
                    double raw = sw.Elapsed.TotalMilliseconds / opts.DurationMs;
                    if (raw >= 1.0) break;
                    double eased = TransitionMath.EvaluateCubicBezier(0.22, 1.0, 0.36, 1.0, raw);
                    if (useGrow)
                    {
                        stage.SetCircularClip(ox, oy, Math.Max(1f, (float)(maxR * eased)));
                    }
                    else
                    {
                        stage.SetTopOpacity((float)eased);
                    }
                    stage.Commit(false);
                    DCompTransitionStage.WaitVSync();
                }

                if (useGrow)
                    stage.SetCircularClip(ox, oy, maxR);
                stage.SetTopOpacity(1.0f);
                stage.Commit(true);
                Thread.Sleep(24);
            }
            return 0;
        }

        private static Rectangle[] GetAllMonitorBounds()
        {
            Screen[] screens = Screen.AllScreens;
            if (screens == null || screens.Length == 0)
                return new Rectangle[] { Screen.PrimaryScreen.Bounds };
            Rectangle[] rects = new Rectangle[screens.Length];
            for (int i = 0; i < screens.Length; i++)
                rects[i] = screens[i].Bounds;
            return rects;
        }

        private static void ResolveVirtualOrigin(TransitionOptions opts, Rectangle[] monitors, out float ox, out float oy)
        {
            if (opts.HasExplicitOrigin)
            {
                ox = opts.OriginX;
                oy = opts.OriginY;
                return;
            }
            if (opts.Origin == TransitionOrigin.Cursor)
            {
                Point cur = Cursor.Position;
                ox = cur.X;
                oy = cur.Y;
                return;
            }
            Rectangle primary = Screen.PrimaryScreen.Bounds;
            if (opts.Origin == TransitionOrigin.TopRight)
            {
                ox = primary.X + primary.Width * 0.88f;
                oy = primary.Y + primary.Height * 0.12f;
            }
            else if (opts.Origin == TransitionOrigin.BottomLeft)
            {
                ox = primary.X + primary.Width * 0.12f;
                oy = primary.Y + primary.Height * 0.88f;
            }
            else
            {
                ox = primary.X + primary.Width * 0.5f;
                oy = primary.Y + primary.Height * 0.5f;
            }
        }

        private static int RunScreenReveal(TransitionOptions opts)
        {
            Rectangle[] monitors = GetAllMonitorBounds();
            int[][] snaps = new int[monitors.Length][];
            for (int i = 0; i < monitors.Length; i++)
                snaps[i] = DCompTransitionStage.CaptureScreenToPremulPixels(monitors[i]);

            using (EventWaitHandle readyEv = new EventWaitHandle(false, EventResetMode.ManualReset, ReadyEventName))
            using (EventWaitHandle revealEv = new EventWaitHandle(false, EventResetMode.ManualReset, RevealEventName))
            using (EventWaitHandle cancelEv = new EventWaitHandle(false, EventResetMode.ManualReset, CancelEventName))
            {
                readyEv.Reset();
                revealEv.Reset();
                cancelEv.Reset();

                using (DCompRadialStage radial = new DCompRadialStage())
                {
                    if (!radial.Initialize(monitors, snaps))
                    {
                        LogTransition("screen-reveal fallback -> screen-fade (" + monitors.Length + " monitors, err=" + radial.LastError + ")");
                        // Graceful fallback to multi-monitor opacity crossfade
                        return RunScreenFadeWithSnaps(opts, monitors, snaps, readyEv, revealEv, cancelEv);
                    }
                    LogTransition("screen-reveal GPU active (" + monitors.Length + " monitors, duration=" + opts.DurationMs + "ms)");

                    float ox, oy;
                    ResolveVirtualOrigin(opts, monitors, out ox, out oy);
                    float feather = Math.Max(8f, opts.FeatherPx);
                    float maxR = TransitionMath.ComputeMultiMonitorMaxRadius(monitors, ox, oy, feather);

                    // Frame 0: completely opaque OLD screen across every monitor
                    radial.RenderFrame(ox, oy, -feather - 4f, feather, opts.AccentColor, 0f, true);
                    readyEv.Set();

                    // Hold frozen OLD desktop until switch-palette.ps1 signals Reveal
                    WaitHandle.WaitAny(new WaitHandle[] { revealEv, cancelEv }, opts.HoldTimeoutMs);

                    // Smooth Hyprland circular reveal sweeping across all monitors in lockstep
                    // Ease-in-out curve (0.35, 0.0, 0.2, 1.0) ensures Monitor 1 gets ~15 visible frames
                    // before the wavefront flows seamlessly across the bezel onto Monitor 2.
                    Stopwatch sw = Stopwatch.StartNew();
                    while (true)
                    {
                        double raw = sw.Elapsed.TotalMilliseconds / opts.DurationMs;
                        if (raw >= 1.0) break;
                        double eased = TransitionMath.EvaluateCubicBezier(0.35, 0.0, 0.2, 1.0, raw);
                        float r = (float)(-feather + (maxR + feather) * eased);
                        // Soft accent-color glow peaks smoothly mid-wave and dissolves cleanly at ends
                        float rimAlpha = (float)(Math.Sin(Math.PI * raw) * 0.55);
                        radial.RenderFrame(ox, oy, r, feather, opts.AccentColor, rimAlpha, false);
                        DCompTransitionStage.WaitVSync();
                    }

                    radial.RenderFrame(ox, oy, maxR + feather + 16f, feather, opts.AccentColor, 0f, true);
                }
            }
            return 0;
        }

        private static int RunScreenFadeMultiMonitor(TransitionOptions opts)
        {
            Rectangle[] monitors = GetAllMonitorBounds();
            int[][] snaps = new int[monitors.Length][];
            for (int i = 0; i < monitors.Length; i++)
                snaps[i] = DCompTransitionStage.CaptureScreenToPremulPixels(monitors[i]);

            using (EventWaitHandle readyEv = new EventWaitHandle(false, EventResetMode.ManualReset, ReadyEventName))
            using (EventWaitHandle revealEv = new EventWaitHandle(false, EventResetMode.ManualReset, RevealEventName))
            using (EventWaitHandle cancelEv = new EventWaitHandle(false, EventResetMode.ManualReset, CancelEventName))
            {
                readyEv.Reset();
                revealEv.Reset();
                cancelEv.Reset();
                return RunScreenFadeWithSnaps(opts, monitors, snaps, readyEv, revealEv, cancelEv);
            }
        }

        private static int RunScreenFadeWithSnaps(
            TransitionOptions opts,
            Rectangle[] monitors,
            int[][] snaps,
            EventWaitHandle readyEv,
            EventWaitHandle revealEv,
            EventWaitHandle cancelEv)
        {
            List<DCompTransitionStage> stages = new List<DCompTransitionStage>();
            try
            {
                for (int i = 0; i < monitors.Length; i++)
                {
                    DCompTransitionStage st = new DCompTransitionStage();
                    if (st.Initialize(monitors[i], true, false))
                    {
                        st.UploadTop(snaps[i], monitors[i].Width, monitors[i].Height);
                        st.SetTopOpacity(1.0f);
                        st.Commit(true);
                        stages.Add(st);
                    }
                    else
                    {
                        st.Dispose();
                    }
                }

                readyEv.Set();
                if (stages.Count == 0) return 0;

                WaitHandle.WaitAny(new WaitHandle[] { revealEv, cancelEv }, opts.HoldTimeoutMs);

                Stopwatch sw = Stopwatch.StartNew();
                while (true)
                {
                    double raw = sw.Elapsed.TotalMilliseconds / opts.DurationMs;
                    if (raw >= 1.0) break;
                    double eased = TransitionMath.EvaluateCubicBezier(0.22, 1.0, 0.36, 1.0, raw);
                    float op = (float)(1.0 - eased);
                    for (int i = 0; i < stages.Count; i++)
                    {
                        stages[i].SetTopOpacity(op);
                        stages[i].Commit(false);
                    }
                    DCompTransitionStage.WaitVSync();
                }

                for (int i = 0; i < stages.Count; i++)
                {
                    stages[i].SetTopOpacity(0.0f);
                    stages[i].Commit(true);
                }
            }
            finally
            {
                for (int i = 0; i < stages.Count; i++)
                    stages[i].Dispose();
            }
            return 0;
        }

        private static string ReadCurrentDesktopWallpaper()
        {
            try
            {
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey(@"Control Panel\Desktop"))
                {
                    if (key != null)
                        return Convert.ToString(key.GetValue("WallPaper")) ?? string.Empty;
                }
            }
            catch { }
            return string.Empty;
        }

        private static void LogTransition(string msg)
        {
            try
            {
                string dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "chezmoi-theme-sync");
                Directory.CreateDirectory(dir);
                File.WriteAllText(Path.Combine(dir, "last-transition.log"),
                    DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + " " + msg + Environment.NewLine);
            }
            catch { }
        }

        private static void EnableDpi()
        {
            try
            {
                if (!SetProcessDpiAwarenessContext(new IntPtr(-4)))
                    SetProcessDPIAware();
            }
            catch { try { SetProcessDPIAware(); } catch { } }
        }
    }
}
