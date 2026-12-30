using System;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace GlazeControlCenter
{
    internal static class Program
    {
        private const string InstanceMutexName = "Local\\GlazeWMControlCenter_Instance";
        private const string CloseSignalName = "Local\\GlazeWMControlCenter_CloseSignal";

        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr value);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [STAThread]
        public static int Main(string[] args)
        {
            EnablePerMonitorDpiV2();

            bool demoMode = false;
            int autoCloseMs = 0;
            for (int i = 0; args != null && i < args.Length; i++)
            {
                if (string.Equals(args[i], "--demo", StringComparison.OrdinalIgnoreCase))
                    demoMode = true;
                else if (string.Equals(args[i], "--auto-close-ms", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
                    int.TryParse(args[++i], out autoCloseMs);
            }

            bool createdNew;
            using (Mutex mutex = new Mutex(true, InstanceMutexName, out createdNew))
            using (EventWaitHandle closeSignal = new EventWaitHandle(false, EventResetMode.AutoReset, CloseSignalName))
            {
                if (!createdNew)
                {
                    try { closeSignal.Set(); } catch { }
                    return 0;
                }

                closeSignal.Reset();
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);

                string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                using (ControlCenterForm form = new ControlCenterForm(home, closeSignal, demoMode, autoCloseMs))
                {
                    Application.Run(form);
                }
                return 0;
            }
        }

        private static void EnablePerMonitorDpiV2()
        {
            try
            {
                if (!SetProcessDpiAwarenessContext(new IntPtr(-4)))
                    SetProcessDPIAware();
            }
            catch
            {
                try { SetProcessDPIAware(); } catch { }
            }
        }
    }
}
