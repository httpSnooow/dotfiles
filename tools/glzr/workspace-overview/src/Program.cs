using System;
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
        private const string DaemonMutexName = "Local\\GlazeWMWorkspaceOverview_Daemon";
        private const string CloseEventName = "Local\\GlazeWMWorkspaceOverview_CloseEvent";
        private const string IpcWindowTitle = "GlazeWMWorkspaceOverview_IPC_Window";
        private static readonly IntPtr HWND_MESSAGE = new IntPtr(-3);
        private const int WM_OVERVIEW_CMD = 0x8003; // WM_APP + 3
        private const int WM_CLOSE = 0x0010;
        private const uint MSGFLT_ALLOW = 1;

        private const int CMD_TOGGLE = 1;
        private const int CMD_GRID = 2;
        private const int CMD_LIST = 3;
        private const int CMD_CLOSE = 4;

        [DllImport("user32.dll")] private static extern bool SetProcessDpiAwarenessContext(IntPtr value);
        [DllImport("user32.dll")] private static extern bool SetProcessDPIAware();
        [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr FindWindowEx(IntPtr hwndParent, IntPtr hwndChildAfter, string lpszClass, string lpszWindow);
        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool PostMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);
        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool ChangeWindowMessageFilterEx(IntPtr hWnd, uint msg, uint action, IntPtr pChangeFilterStruct);

        public static void RunHosted(string moduleDir, CancellationToken stopToken)
        {
            bool createdNew;
            using (Mutex daemonMutex = new Mutex(true, DaemonMutexName, out createdNew))
            {
                if (!createdNew)
                    return;

                RunResidentLoop(moduleDir, stopToken);
            }
        }

        [STAThread]
        public static int Main(string[] args)
        {
            EnablePerMonitorDpiV2();

            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)
                ?? AppDomain.CurrentDomain.BaseDirectory;

            bool daemonMode = false;
            int cmd = CMD_TOGGLE;
            if (args != null)
            {
                for (int i = 0; i < args.Length; i++)
                {
                    string a = (args[i] ?? string.Empty).Trim().ToLowerInvariant();
                    if (a == "--daemon") daemonMode = true;
                    else if (a == "grid" || a == "--grid") cmd = CMD_GRID;
                    else if (a == "list" || a == "--list") cmd = CMD_LIST;
                    else if (a == "close" || a == "--close") cmd = CMD_CLOSE;
                    else if (a == "toggle" || a == "--toggle") cmd = CMD_TOGGLE;
                }
            }

            if (daemonMode)
            {
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                bool createdNew;
                using (Mutex daemonMutex = new Mutex(true, DaemonMutexName, out createdNew))
                {
                    if (!createdNew) return 0;
                    RunResidentLoop(exeDir, CancellationToken.None);
                }
                return 0;
            }

            // Fast-path: forward directly to resident glazewm-daemon module if active
            IntPtr ipcHwnd = FindWindowEx(HWND_MESSAGE, IntPtr.Zero, null, IpcWindowTitle);
            if (ipcHwnd != IntPtr.Zero && PostMessage(ipcHwnd, WM_OVERVIEW_CMD, new IntPtr(cmd), IntPtr.Zero))
                return 0;

            if (cmd == CMD_CLOSE)
                return 0;

            // Standalone fallback (when glazewm-daemon is not running)
            bool standaloneNew;
            using (Mutex mutex = new Mutex(true, InstanceMutexName, out standaloneNew))
            using (EventWaitHandle closeEvt = new EventWaitHandle(false, EventResetMode.ManualReset, CloseEventName))
            {
                if (!standaloneNew)
                {
                    try { closeEvt.Set(); } catch { }
                    return 0;
                }

                closeEvt.Reset();
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                using (OverviewForm form = new OverviewForm(exeDir, false, closeEvt))
                {
                    form.ShowOverview(cmd == CMD_LIST ? OverviewViewMode.List : OverviewViewMode.Grid);
                    Application.Run(form);
                }
            }
            return 0;
        }

        private static void RunResidentLoop(string moduleDir, CancellationToken stopToken)
        {
            using (OverviewForm form = new OverviewForm(moduleDir, true, null))
            using (OverviewIpcWindow ipc = new OverviewIpcWindow(form))
            using (System.Windows.Forms.Timer warmTimer = new System.Windows.Forms.Timer { Interval = 350 })
            {
                warmTimer.Tick += delegate
                {
                    warmTimer.Stop();
                    form.PrewarmAssets();
                };
                warmTimer.Start();

                using (stopToken.Register(delegate
                {
                    try
                    {
                        if (ipc.Handle != IntPtr.Zero)
                            PostMessage(ipc.Handle, WM_CLOSE, IntPtr.Zero, IntPtr.Zero);
                    }
                    catch { }
                }))
                {
                    if (!stopToken.IsCancellationRequested)
                        Application.Run();
                }
            }
        }

        private sealed class OverviewIpcWindow : NativeWindow, IDisposable
        {
            private readonly OverviewForm _form;

            public OverviewIpcWindow(OverviewForm form)
            {
                _form = form;
                CreateParams cp = new CreateParams
                {
                    Caption = IpcWindowTitle,
                    Parent = HWND_MESSAGE
                };
                CreateHandle(cp);
                try
                {
                    ChangeWindowMessageFilterEx(Handle, WM_OVERVIEW_CMD, MSGFLT_ALLOW, IntPtr.Zero);
                    ChangeWindowMessageFilterEx(Handle, WM_CLOSE, MSGFLT_ALLOW, IntPtr.Zero);
                }
                catch { }
            }

            protected override void WndProc(ref Message m)
            {
                if (m.Msg == WM_OVERVIEW_CMD)
                {
                    int cmd = m.WParam.ToInt32();
                    if (cmd == CMD_TOGGLE)
                    {
                        if (_form.IsOpen) _form.DismissOverview();
                        else _form.ShowOverview(OverviewViewMode.Grid);
                    }
                    else if (cmd == CMD_GRID)
                    {
                        _form.ShowOverview(OverviewViewMode.Grid);
                    }
                    else if (cmd == CMD_LIST)
                    {
                        _form.ShowOverview(OverviewViewMode.List);
                    }
                    else if (cmd == CMD_CLOSE)
                    {
                        _form.DismissOverview();
                    }
                    return;
                }
                if (m.Msg == WM_CLOSE)
                {
                    _form.ShutdownResident();
                    Application.ExitThread();
                    return;
                }
                base.WndProc(ref m);
            }

            public void Dispose()
            {
                if (Handle != IntPtr.Zero)
                    DestroyHandle();
            }
        }

        private static void EnablePerMonitorDpiV2()
        {
            try { if (!SetProcessDpiAwarenessContext(new IntPtr(-4))) SetProcessDPIAware(); }
            catch { try { SetProcessDPIAware(); } catch { } }
        }
    }
}
