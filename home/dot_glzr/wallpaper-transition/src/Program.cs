using System;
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

            if (opts.DryRun)
            {
                Console.WriteLine("DRY-RUN mode=" + opts.Mode + " duration=" + opts.DurationMs + "ms new=" + opts.NewImagePath);
                return 0;
            }

            try
            {
                if (opts.Mode == TransitionMode.ScreenFade)
                    return RunScreenFade(opts);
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

        private static int RunScreenFade(TransitionOptions opts)
        {
            Screen scr = Screen.PrimaryScreen;
            Rectangle bounds = scr.Bounds;
            int[] snap = DCompTransitionStage.CaptureScreenToPremulPixels(bounds);

            using (EventWaitHandle readyEv = new EventWaitHandle(false, EventResetMode.ManualReset, ReadyEventName))
            using (EventWaitHandle revealEv = new EventWaitHandle(false, EventResetMode.ManualReset, RevealEventName))
            using (EventWaitHandle cancelEv = new EventWaitHandle(false, EventResetMode.ManualReset, CancelEventName))
            using (DCompTransitionStage stage = new DCompTransitionStage())
            {
                revealEv.Reset();
                cancelEv.Reset();

                if (!stage.Initialize(bounds, true, false))
                {
                    readyEv.Set();
                    return 0;
                }

                stage.UploadTop(snap, bounds.Width, bounds.Height);
                stage.SetTopOpacity(1.0f);
                stage.Commit(true);
                readyEv.Set();

                // Wait for switch_palette.ps1 to signal reveal (or safety timeout)
                WaitHandle.WaitAny(new WaitHandle[] { revealEv, cancelEv }, opts.HoldTimeoutMs);

                Stopwatch sw = Stopwatch.StartNew();
                while (true)
                {
                    double raw = sw.Elapsed.TotalMilliseconds / opts.DurationMs;
                    if (raw >= 1.0) break;
                    double eased = TransitionMath.EvaluateCubicBezier(0.22, 1.0, 0.36, 1.0, raw);
                    stage.SetTopOpacity((float)(1.0 - eased));
                    stage.Commit(false);
                    DCompTransitionStage.WaitVSync();
                }

                stage.SetTopOpacity(0.0f);
                stage.Commit(true);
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
