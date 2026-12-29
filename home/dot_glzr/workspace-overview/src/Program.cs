using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace GlazeWorkspaceOverview
{
    internal static class Program
    {
        private const string InstanceMutexName = "Local\\GlazeWMWorkspaceOverview_Instance";
        private const string CloseEventName = "Local\\GlazeWMWorkspaceOverview_CloseEvent";

        [DllImport("user32.dll")] private static extern bool SetProcessDpiAwarenessContext(IntPtr value);
        [DllImport("user32.dll")] private static extern bool SetProcessDPIAware();

        [STAThread]
        public static int Main(string[] args)
        {
            EnablePerMonitorDpiV2();

            bool createdNew;
            using (Mutex mutex = new Mutex(true, InstanceMutexName, out createdNew))
            using (EventWaitHandle closeEvt = new EventWaitHandle(false, EventResetMode.ManualReset, CloseEventName))
            {
                if (!createdNew)
                {
                    // Second Alt+W press acts as toggle-close
                    try { closeEvt.Set(); } catch { }
                    return 0;
                }

                closeEvt.Reset();

                string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? AppDomain.CurrentDomain.BaseDirectory;
                string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                OverviewTheme theme = OverviewTheme.LoadFromFile(Path.Combine(exeDir, "theme.json"));
                bool square = OverviewTheme.LoadIsSquareCorners(Path.Combine(home, ".config", "colors", "corners.local.json"));

                string json = GlazeIpc.QueryMonitors(1500);
                OverviewSnapshot snap = OverviewParser.ParseMonitors(json);
                Dictionary<string, Bitmap> liveCaptures = CaptureDisplayedWorkspaces(snap);

                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                OverviewController ctrl = new OverviewController(snap);
                using (OverviewForm form = new OverviewForm(ctrl, theme, square, liveCaptures, closeEvt))
                {
                    Application.Run(form);
                }
            }
            return 0;
        }

        private static Dictionary<string, Bitmap> CaptureDisplayedWorkspaces(OverviewSnapshot snap)
        {
            Dictionary<string, Bitmap> map = new Dictionary<string, Bitmap>(StringComparer.OrdinalIgnoreCase);
            if (snap == null) return map;

            for (int i = 0; i < snap.Workspaces.Count; i++)
            {
                OverviewWorkspace ws = snap.Workspaces[i];
                if (!ws.IsDisplayed || ws.MonitorWidth < 100 || ws.MonitorHeight < 100) continue;
                try
                {
                    using (Bitmap full = new Bitmap(ws.MonitorWidth, ws.MonitorHeight, PixelFormat.Format24bppRgb))
                    {
                        using (Graphics g = Graphics.FromImage(full))
                            g.CopyFromScreen(ws.MonitorX, ws.MonitorY, 0, 0, new Size(ws.MonitorWidth, ws.MonitorHeight), CopyPixelOperation.SourceCopy);

                        int tw = 480;
                        int th = Math.Max(180, (int)Math.Round(tw * ((double)ws.MonitorHeight / ws.MonitorWidth)));
                        Bitmap scaled = new Bitmap(tw, th, PixelFormat.Format24bppRgb);
                        using (Graphics sg = Graphics.FromImage(scaled))
                        {
                            sg.InterpolationMode = InterpolationMode.HighQualityBilinear;
                            sg.DrawImage(full, 0, 0, tw, th);
                        }
                        map[ws.Name] = scaled;
                    }
                }
                catch { }
            }
            return map;
        }

        private static void EnablePerMonitorDpiV2()
        {
            try { if (!SetProcessDpiAwarenessContext(new IntPtr(-4))) SetProcessDPIAware(); }
            catch { try { SetProcessDPIAware(); } catch { } }
        }
    }
}
