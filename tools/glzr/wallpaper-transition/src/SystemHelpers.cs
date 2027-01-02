using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

namespace GlazeWallpaperTransition
{
    /// <summary>
    /// Precompiled native helpers hosted inside glazewm-wallpaper-transition.exe (zero Add-Type compile cost):
    ///   1. --mode approve-windhawk : <15ms startup, 20ms poll Windhawk dialog auto-approver
    ///      (exact title whitelist + shell process allowlist + shared Mutex/deadline with PS1 version).
    ///   2. --mode wintheme-native  : precompiled Win32 P/Invokes for apply-windows-theme.ps1
    ///      (SetSystemVisualStyle, SetUserColorPreference, short-timeout Broadcast, SetSysColors, Wallpaper).
    /// </summary>
    internal static class SystemHelpers
    {
        private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

        [StructLayout(LayoutKind.Sequential)]
        private struct IMMERSIVE_COLOR_PREFERENCE
        {
            public uint dwColor1;
            public uint dwColor2;
        }

        [DllImport("uxtheme.dll", EntryPoint = "#122", ExactSpelling = true)]
        private static extern int SetUserColorPreference(ref IMMERSIVE_COLOR_PREFERENCE pcpPreference, bool fForceCommitInRegistry);

        [DllImport("uxtheme.dll", EntryPoint = "#65", CharSet = CharSet.Unicode)]
        private static extern int SetSystemVisualStyle(string pszFilename, string pszColor, string pszSize, int dwReserved);

        [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        private static extern IntPtr SendMessageTimeout(
            IntPtr hWnd, uint Msg, UIntPtr wParam, string lParam, uint fuFlags, uint uTimeout, out UIntPtr lpdwResult);

        [DllImport("user32.dll", EntryPoint = "SendMessageTimeoutW", SetLastError = true)]
        private static extern IntPtr SendMessageTimeoutPtr(
            IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam, uint fuFlags, uint uTimeout, out IntPtr lpdwResult);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SetSysColors(int cElements, int[] lpaElements, uint[] lpaRgbValues);

        [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        private static extern bool SystemParametersInfoW(uint uiAction, uint uiParam, string pvParam, uint fWinIni);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SystemParametersInfo(uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni);

        [DllImport("user32.dll")]
        private static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

        [DllImport("user32.dll")]
        private static extern bool IsWindow(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern bool IsWindowVisible(IntPtr hWnd);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetClassName(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetWindowTextLength(IntPtr hWnd);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);

        [DllImport("user32.dll")]
        private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr FindWindowEx(IntPtr hwndParent, IntPtr hwndChildAfter, string lpszClass, string lpszWindow);

        [DllImport("user32.dll")]
        private static extern IntPtr GetDlgItem(IntPtr hDlg, int nIDDlgItem);

        private const uint TDM_CLICK_BUTTON = 0x0466;
        private const uint WM_COMMAND = 0x0111;
        private const uint WM_SETTINGCHANGE = 0x001A;
        private const uint WM_DWMCOLORIZATIONCOLORCHANGED = 0x0320;
        private const uint SMTO_ABORTIFHUNG = 0x0002;
        private const int IDYES = 6;
        private const int IDNO = 7;

        private static readonly string[] DefaultWindhawkTitles = new string[]
        {
            "Resource Redirect - Windhawk",
            "Windows 11 Taskbar Styler - Windhawk",
            "Windows 11 File Explorer Styler - Windhawk",
            "Windows 11 Start Menu Styler - Windhawk",
            "Windows 11 Notification Center Styler - Windhawk",
            "Windows 11 Settings Styler - Windhawk"
        };

        private static readonly HashSet<string> AllowedShellProcs = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "explorer",
            "StartMenuExperienceHost",
            "ShellExperienceHost",
            "SystemSettings"
        };

        private sealed class DialogInfo
        {
            public IntPtr Hwnd;
            public uint Pid;
            public string Title;
            public bool IsTaskDialog;
            public IntPtr YesBtn;
        }

        public static int RunApproveWindhawk(TransitionOptions opts)
        {
            string stateDir = string.IsNullOrWhiteSpace(opts.StateDir)
                ? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "chezmoi-theme-sync")
                : opts.StateDir;
            string deadlineFile = Path.Combine(stateDir, "windhawk-prompt-approver.deadline");
            string logFile = Path.Combine(stateDir, "windhawk-prompt-approver.log");

            string myGen = Guid.NewGuid().ToString("N");
            DateTime deadlineUtc = DateTime.UtcNow.AddSeconds(opts.TimeoutSeconds);
            WriteSharedDeadline(stateDir, deadlineFile, deadlineUtc, myGen);

            Mutex mutex = null;
            bool hasMutex = false;
            try
            {
                if (!string.IsNullOrWhiteSpace(opts.MutexName))
                {
                    mutex = new Mutex(false, opts.MutexName);
                    try { hasMutex = mutex.WaitOne(0); }
                    catch (AbandonedMutexException) { hasMutex = true; }
                    if (!hasMutex)
                    {
                        AppendLog(stateDir, logFile, "Native approver extended active watcher deadline (+" + opts.TimeoutSeconds + "s, gen=" + myGen + ")");
                        return 0;
                    }
                }

                HashSet<string> titleSet = new HashSet<string>(DefaultWindhawkTitles, StringComparer.OrdinalIgnoreCase);
                Dictionary<string, int> approvedByKey = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
                Dictionary<long, int> attemptsByHwnd = new Dictionary<long, int>();
                int totalApproved = 0;
                string activeGen = myGen;
                DateTime lastCheck = DateTime.UtcNow;

                AppendLog(stateDir, logFile, "Started native watcher (timeout=" + opts.TimeoutSeconds + "s, poll=" + opts.PollMs + "ms, gen=" + activeGen + ")");

                while (DateTime.UtcNow < deadlineUtc)
                {
                    if (!string.IsNullOrWhiteSpace(opts.MutexName) && (DateTime.UtcNow - lastCheck).TotalMilliseconds >= 300)
                    {
                        lastCheck = DateTime.UtcNow;
                        DateTime sharedDl;
                        string sharedGen;
                        if (TryReadSharedDeadline(deadlineFile, out sharedDl, out sharedGen))
                        {
                            if (sharedDl > deadlineUtc) deadlineUtc = sharedDl;
                            if (!string.Equals(sharedGen, activeGen, StringComparison.Ordinal))
                            {
                                activeGen = sharedGen;
                                approvedByKey.Clear();
                                AppendLog(stateDir, logFile, "Adopted new generation=" + activeGen);
                            }
                        }
                    }

                    List<DialogInfo> matches = FindMatchingDialogs(titleSet);
                    for (int i = 0; i < matches.Count; i++)
                    {
                        DialogInfo dlg = matches[i];
                        if (!IsAllowedProcess(dlg.Pid)) continue;

                        string kind = dlg.IsTaskDialog ? "TaskDialog" : "MessageBox";
                        string key = dlg.Title.ToLowerInvariant() + "|" + kind;
                        long hwndKey = dlg.Hwnd.ToInt64();

                        int curCount;
                        approvedByKey.TryGetValue(key, out curCount);
                        if (curCount >= opts.MaxApprovalsPerKey) continue;

                        int curAtt;
                        attemptsByHwnd.TryGetValue(hwndKey, out curAtt);
                        if (curAtt >= 3) continue;

                        attemptsByHwnd[hwndKey] = curAtt + 1;
                        // Resource Redirect already reloads icons and calls SHChangeNotify(SHCNE_ASSOCCHANGED)
                        // on Wh_ModSettingsChanged; clicking IDYES spawns a visible cmd.exe that kills explorer.exe.
                        // Clicking IDNO dismisses the modal silently without disrupting tiling or restarting Explorer.
                        bool dismissWithNo = string.Equals(dlg.Title, "Resource Redirect - Windhawk", StringComparison.OrdinalIgnoreCase);
                        int btnId = dismissWithNo ? IDNO : IDYES;
                        if (SendDialogButton(dlg, btnId))
                        {
                            Thread.Sleep(40);
                            bool closed = !IsWindow(dlg.Hwnd);
                            if (closed || attemptsByHwnd[hwndKey] >= 3)
                            {
                                approvedByKey[key] = curCount + 1;
                                totalApproved++;
                                string actionLabel = dismissWithNo ? "DISMISSED-NO (native)" : "APPROVED (native)";
                                AppendLog(stateDir, logFile, actionLabel + ": '" + dlg.Title + "' (kind=" + kind + " pid=" + dlg.Pid + " closed=" + closed + ")");
                            }
                        }
                    }

                    Thread.Sleep(opts.PollMs);
                }

                AppendLog(stateDir, logFile, "Finished native watcher (approved=" + totalApproved + " gen=" + activeGen + ")");
                return 0;
            }
            finally
            {
                if (hasMutex && mutex != null) { try { mutex.ReleaseMutex(); } catch { } }
                if (mutex != null) mutex.Dispose();
            }
        }

        private static List<DialogInfo> FindMatchingDialogs(HashSet<string> titleSet)
        {
            List<DialogInfo> result = new List<DialogInfo>();
            EnumWindows(delegate(IntPtr hWnd, IntPtr lParam)
            {
                if (!IsWindowVisible(hWnd)) return true;
                StringBuilder cls = new StringBuilder(64);
                if (GetClassName(hWnd, cls, cls.Capacity) <= 0 || cls.ToString() != "#32770") return true;
                int len = GetWindowTextLength(hWnd);
                if (len <= 0 || len > 512) return true;
                StringBuilder titleSb = new StringBuilder(len + 1);
                GetWindowText(hWnd, titleSb, titleSb.Capacity);
                string title = titleSb.ToString();
                if (!titleSet.Contains(title)) return true;

                uint pid;
                GetWindowThreadProcessId(hWnd, out pid);
                bool isTaskDialog = FindWindowEx(hWnd, IntPtr.Zero, "DirectUIHWND", null) != IntPtr.Zero;
                IntPtr yesBtn = isTaskDialog ? IntPtr.Zero : GetDlgItem(hWnd, IDYES);
                if (!isTaskDialog && yesBtn == IntPtr.Zero) return true;

                result.Add(new DialogInfo { Hwnd = hWnd, Pid = pid, Title = title, IsTaskDialog = isTaskDialog, YesBtn = yesBtn });
                return true;
            }, IntPtr.Zero);
            return result;
        }

        private static bool IsAllowedProcess(uint pid)
        {
            try
            {
                using (Process p = Process.GetProcessById((int)pid))
                    return AllowedShellProcs.Contains(p.ProcessName);
            }
            catch { return false; }
        }

        private static bool SendDialogButton(DialogInfo dlg, int buttonId)
        {
            if (dlg == null || !IsWindow(dlg.Hwnd)) return false;
            IntPtr ignored;
            if (dlg.IsTaskDialog)
                return SendMessageTimeoutPtr(dlg.Hwnd, TDM_CLICK_BUTTON, (IntPtr)buttonId, IntPtr.Zero, SMTO_ABORTIFHUNG, 1500, out ignored) != IntPtr.Zero;
            IntPtr btnHwnd = buttonId == IDYES ? dlg.YesBtn : GetDlgItem(dlg.Hwnd, buttonId);
            if (btnHwnd != IntPtr.Zero)
                return SendMessageTimeoutPtr(dlg.Hwnd, WM_COMMAND, (IntPtr)buttonId, btnHwnd, SMTO_ABORTIFHUNG, 1500, out ignored) != IntPtr.Zero;
            return false;
        }

        private static void WriteSharedDeadline(string dir, string path, DateTime deadlineUtc, string gen)
        {
            try
            {
                Directory.CreateDirectory(dir);
                File.WriteAllText(path, deadlineUtc.Ticks + "|" + gen, Encoding.ASCII);
            }
            catch { }
        }

        private static bool TryReadSharedDeadline(string path, out DateTime deadlineUtc, out string gen)
        {
            deadlineUtc = DateTime.MinValue;
            gen = string.Empty;
            try
            {
                if (!File.Exists(path)) return false;
                string raw = File.ReadAllText(path, Encoding.ASCII).Trim();
                string[] parts = raw.Split('|');
                long ticks;
                if (parts.Length < 2 || !long.TryParse(parts[0], out ticks)) return false;
                deadlineUtc = new DateTime(ticks, DateTimeKind.Utc);
                gen = parts[1];
                return true;
            }
            catch { return false; }
        }

        private static void AppendLog(string dir, string path, string msg)
        {
            try
            {
                Directory.CreateDirectory(dir);
                File.AppendAllText(path, "[" + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + "] " + msg + Environment.NewLine, Encoding.UTF8);
            }
            catch { }
        }

        // ---------------------------------------------------------------------
        // --mode wintheme-native: zero-Add-Type Win32 theme calls
        // ---------------------------------------------------------------------
        private static readonly KeyValuePair<string, int>[] SysColorMap = new KeyValuePair<string, int>[]
        {
            new KeyValuePair<string, int>("Scrollbar", 0),
            new KeyValuePair<string, int>("Background", 1),
            new KeyValuePair<string, int>("ActiveTitle", 2),
            new KeyValuePair<string, int>("InactiveTitle", 3),
            new KeyValuePair<string, int>("Menu", 4),
            new KeyValuePair<string, int>("Window", 5),
            new KeyValuePair<string, int>("WindowFrame", 6),
            new KeyValuePair<string, int>("MenuText", 7),
            new KeyValuePair<string, int>("WindowText", 8),
            new KeyValuePair<string, int>("TitleText", 9),
            new KeyValuePair<string, int>("ActiveBorder", 10),
            new KeyValuePair<string, int>("InactiveBorder", 11),
            new KeyValuePair<string, int>("AppWorkspace", 12),
            new KeyValuePair<string, int>("Hilight", 13),
            new KeyValuePair<string, int>("HilightText", 14),
            new KeyValuePair<string, int>("ButtonFace", 15),
            new KeyValuePair<string, int>("ButtonShadow", 16),
            new KeyValuePair<string, int>("GrayText", 17),
            new KeyValuePair<string, int>("ButtonText", 18),
            new KeyValuePair<string, int>("InactiveTitleText", 19),
            new KeyValuePair<string, int>("ButtonHilight", 20),
            new KeyValuePair<string, int>("ButtonDkShadow", 21),
            new KeyValuePair<string, int>("ButtonLight", 22),
            new KeyValuePair<string, int>("InfoText", 23),
            new KeyValuePair<string, int>("InfoWindow", 24),
            new KeyValuePair<string, int>("HotTrackingColor", 26),
            new KeyValuePair<string, int>("GradientActiveTitle", 27),
            new KeyValuePair<string, int>("GradientInactiveTitle", 28),
            new KeyValuePair<string, int>("MenuHilight", 29),
            new KeyValuePair<string, int>("MenuBar", 30)
        };

        public static int RunWinThemeNative(TransitionOptions opts)
        {
            if (!opts.SkipVisualStyle && !string.IsNullOrWhiteSpace(opts.VisualStylePath) && File.Exists(opts.VisualStylePath))
            {
                int hr = SetSystemVisualStyle(opts.VisualStylePath, "NormalColor", "NormalSize", 0);
                if (hr != 0)
                    Console.WriteLine("WARN: SetSystemVisualStyle returned 0x" + hr.ToString("X8") + " for " + opts.VisualStylePath);
            }

            if (!string.IsNullOrWhiteSpace(opts.ConfigPath) && File.Exists(opts.ConfigPath))
            {
                string json = File.ReadAllText(opts.ConfigPath, Encoding.UTF8);

                ulong startAbgr, accentAbgr, colorArgb;
                if (TryExtractJsonUlong(json, "start_color_menu_abgr", out startAbgr) &&
                    TryExtractJsonUlong(json, "dwm_accent_abgr", out accentAbgr))
                {
                    IMMERSIVE_COLOR_PREFERENCE pref = new IMMERSIVE_COLOR_PREFERENCE
                    {
                        dwColor1 = (uint)(startAbgr & 0xFFFFFFFFUL),
                        dwColor2 = (uint)(accentAbgr & 0xFFFFFFFFUL)
                    };
                    int hrPref = SetUserColorPreference(ref pref, true);
                    if (hrPref != 0)
                        Console.WriteLine("WARN: SetUserColorPreference returned 0x" + hrPref.ToString("X8"));
                }

                // Short-timeout broadcasts so a single slow/cloaked window never stalls the switch for 2s+
                uint timeout = (uint)opts.BroadcastTimeoutMs;
                UIntPtr res1;
                SendMessageTimeout(new IntPtr(0xFFFF), WM_SETTINGCHANGE, UIntPtr.Zero, "ImmersiveColorSet", SMTO_ABORTIFHUNG, timeout, out res1);
                if (TryExtractJsonUlong(json, "dwm_colorization_argb", out colorArgb))
                {
                    IntPtr res2;
                    SendMessageTimeoutPtr(new IntPtr(0xFFFF), WM_DWMCOLORIZATIONCOLORCHANGED, new IntPtr(unchecked((int)(uint)(colorArgb & 0xFFFFFFFFUL))), new IntPtr(1), SMTO_ABORTIFHUNG, timeout, out res2);
                }

                // Apply Win32 system colors
                List<int> indices = new List<int>();
                List<uint> colors = new List<uint>();
                for (int i = 0; i < SysColorMap.Length; i++)
                {
                    string rgb;
                    if (TryExtractJsonString(json, SysColorMap[i].Key, out rgb))
                    {
                        uint cref;
                        if (TryParseRgbTriplet(rgb, out cref))
                        {
                            indices.Add(SysColorMap[i].Value);
                            colors.Add(cref);
                        }
                    }
                }
                if (indices.Count > 0)
                {
                    if (!SetSysColors(indices.Count, indices.ToArray(), colors.ToArray()))
                        Console.WriteLine("WARN: SetSysColors returned false");
                }
            }

            if (!opts.SkipWallpaper && !string.IsNullOrWhiteSpace(opts.WallpaperPath) && File.Exists(opts.WallpaperPath))
            {
                if (!SystemParametersInfoW(0x0014, 0, opts.WallpaperPath, 0x03))
                    Console.WriteLine("WARN: SetStaticWallpaper returned false for " + opts.WallpaperPath);
            }

            if (opts.ApplyCursors)
            {
                SystemParametersInfo(0x0057, 0, IntPtr.Zero, 0x02);
            }

            return 0;
        }

        private static bool TryExtractJsonUlong(string json, string key, out ulong value)
        {
            value = 0;
            Match m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*(\\d+)");
            return m.Success && ulong.TryParse(m.Groups[1].Value, out value);
        }

        private static bool TryExtractJsonString(string json, string key, out string value)
        {
            value = string.Empty;
            Match m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*\"([^\"]+)\"");
            if (!m.Success) return false;
            value = m.Groups[1].Value;
            return true;
        }

        private static bool TryParseRgbTriplet(string rgb, out uint colorRef)
        {
            colorRef = 0;
            string[] p = rgb.Trim().Split(new char[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
            int r, g, b;
            if (p.Length != 3 || !int.TryParse(p[0], out r) || !int.TryParse(p[1], out g) || !int.TryParse(p[2], out b))
                return false;
            colorRef = (uint)((b << 16) | (g << 8) | r);
            return true;
        }
    }
}
