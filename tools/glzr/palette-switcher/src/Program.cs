using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace GlazePaletteSwitcher
{
    internal sealed class SwitcherOptions
    {
        public SettingsPage Page = SettingsPage.Palettes;
        public bool DryRun;
        public bool SkipWallpaper;
        public bool SkipFlowRestart;
        public int AutoCloseMs;
        public string RepoRoot;

        public static SwitcherOptions ParseArgs(string[] args)
        {
            SwitcherOptions opt = new SwitcherOptions();
            if (args == null)
                return opt;

            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i] ?? string.Empty;
                if (a == "--settings") opt.Page = SettingsPage.Home;
                else if (a == "--prompt") opt.Page = SettingsPage.Prompt;
                else if (a == "--focus") opt.Page = SettingsPage.Focus;
                else if (a == "--bar") opt.Page = SettingsPage.Bar;
                else if (string.Equals(a, "--dry-run", StringComparison.OrdinalIgnoreCase))
                {
                    opt.DryRun = true;
                }
                else if (string.Equals(a, "--skip-wallpaper", StringComparison.OrdinalIgnoreCase))
                {
                    opt.SkipWallpaper = true;
                }
                else if (string.Equals(a, "--skip-flow-restart", StringComparison.OrdinalIgnoreCase))
                {
                    opt.SkipFlowRestart = true;
                }
                else if (string.Equals(a, "--auto-close-ms", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
                {
                    int ms;
                    if (int.TryParse(args[++i], out ms) && ms > 0)
                        opt.AutoCloseMs = ms;
                }
                else if (string.Equals(a, "--repo-root", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
                {
                    opt.RepoRoot = args[++i];
                }
            }
            return opt;
        }
    }

    internal static class Program
    {
        private const string InstanceMutexName = "Local\\GlazeWMPaletteSwitcher_Instance";
        private const string CloseSignalName = "Local\\GlazeWMPaletteSwitcher_CloseSignal";
        private static string _logPath;

        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr value);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [STAThread]
        public static int Main(string[] args)
        {
            EnablePerMonitorDpiV2();

            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)
                ?? AppDomain.CurrentDomain.BaseDirectory;
            _logPath = Path.Combine(exeDir, "palette-switcher.log");

            SwitcherOptions options = SwitcherOptions.ParseArgs(args);

            bool createdNew;
            using (Mutex mutex = new Mutex(true, InstanceMutexName, out createdNew))
            using (EventWaitHandle closeSignal = new EventWaitHandle(false, EventResetMode.AutoReset, CloseSignalName))
            {
                if (!createdNew)
                {
                    // Toggle behavior: pressing Alt+Shift+T while open closes existing instance
                    try { closeSignal.Set(); } catch { }
                    return 0;
                }

                closeSignal.Reset();

                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
                Application.ThreadException += delegate(object sender, ThreadExceptionEventArgs e)
                {
                    Log("Unhandled UI exception: " + e.Exception);
                };
                AppDomain.CurrentDomain.UnhandledException += delegate(object sender, UnhandledExceptionEventArgs e)
                {
                    Log("Unhandled domain exception: " + e.ExceptionObject);
                };

                string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                string repoRoot = ResolveRepoRoot(options.RepoRoot, home);
                string localOverrides = Path.Combine(home, ".config", "colors", "wallpapers.local.json");
                string tackyExe = Path.Combine(home, ".glzr", "tacky-borders", "tacky-borders.exe");

                IList<PalettePreset> presets = PaletteCatalogLoader.LoadCatalog(repoRoot, localOverrides);
                SwitcherController controller = new SwitcherController(presets);

                using (BorderPreviewClient borderClient = new BorderPreviewClient(tackyExe, null, 80))
                {
                    try
                    {
                        using (SwitcherForm form = new SwitcherForm(controller, borderClient, repoRoot, options, closeSignal, Log))
                        {
                            Application.Run(form);
                        }
                    }
                    finally
                    {
                        borderClient.RestoreIfDirty();
                    }
                }

                return 0;
            }
        }

        private static string ResolveRepoRoot(string explicitRoot, string home)
        {
            if (!string.IsNullOrWhiteSpace(explicitRoot) && Directory.Exists(explicitRoot))
                return explicitRoot;

            string defRepo = Path.Combine(home, ".local", "share", "chezmoi");
            if (File.Exists(Path.Combine(defRepo, "scripts", "switch_palette.ps1")))
                return defRepo;

            try
            {
                ProcessStartInfo psi = new ProcessStartInfo
                {
                    FileName = "chezmoi",
                    Arguments = "source-path",
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    CreateNoWindow = true
                };
                using (Process p = Process.Start(psi))
                {
                    if (p != null)
                    {
                        string output = p.StandardOutput.ReadToEnd().Trim();
                        if (p.WaitForExit(1500) && p.ExitCode == 0 && !string.IsNullOrEmpty(output))
                        {
                            string parent = Path.GetDirectoryName(output);
                            if (!string.IsNullOrEmpty(parent) && Directory.Exists(parent))
                                return parent;
                        }
                    }
                }
            }
            catch
            {
            }

            return defRepo;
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

        internal static void Log(string message)
        {
            if (string.IsNullOrEmpty(_logPath))
                return;

            try
            {
                string line = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + " " + message + Environment.NewLine;
                File.AppendAllText(_logPath, line);
            }
            catch
            {
            }
        }
    }
}
