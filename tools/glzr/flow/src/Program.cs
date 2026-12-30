using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net.WebSockets;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace GlazeFlow
{
    internal static class QuietHoursBridge
    {
        private static readonly Guid ClsidQuietHoursSettings = new Guid("F53321FA-34F8-4B7F-B9A3-361877CB94CF");

        [ComImport]
        [Guid("6BFF4732-81EC-4FFB-AE67-B6C1BC29631F")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IQuietHoursSettings
        {
            [PreserveSig]
            int get_UserSelectedProfile([MarshalAs(UnmanagedType.LPWStr)] out string profileId);

            [PreserveSig]
            int put_UserSelectedProfile([MarshalAs(UnmanagedType.LPWStr)] string profileId);
        }

        public static string GetProfile()
        {
            object comObj = null;
            try
            {
                Type t = Type.GetTypeFromCLSID(ClsidQuietHoursSettings);
                if (t == null) return FlowEngine.DndUnrestricted;
                comObj = Activator.CreateInstance(t);
                IQuietHoursSettings s = comObj as IQuietHoursSettings;
                string cur;
                if (s != null && s.get_UserSelectedProfile(out cur) == 0 && !string.IsNullOrWhiteSpace(cur))
                    return cur.Trim();
            }
            catch { }
            finally
            {
                if (comObj != null) { try { Marshal.FinalReleaseComObject(comObj); } catch { } }
            }
            return FlowEngine.DndUnrestricted;
        }

        public static void SetProfile(string profileId)
        {
            if (string.IsNullOrWhiteSpace(profileId)) return;
            object comObj = null;
            try
            {
                Type t = Type.GetTypeFromCLSID(ClsidQuietHoursSettings);
                if (t == null) return;
                comObj = Activator.CreateInstance(t);
                IQuietHoursSettings s = comObj as IQuietHoursSettings;
                if (s != null) s.put_UserSelectedProfile(profileId);
            }
            catch { }
            finally
            {
                if (comObj != null) { try { Marshal.FinalReleaseComObject(comObj); } catch { } }
            }
        }
    }

    internal static class Program
    {
        private const string IpcUri = "ws://127.0.0.1:6123";

        [DllImport("user32.dll")]
        private static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);

        [DllImport("user32.dll")]
        private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr value);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        private sealed class AppTarget
        {
            public string[] Processes;
            public Func<Tuple<string, string>> ResolveSpawn;
        }

        private static readonly Dictionary<string, AppTarget> Targets = new Dictionary<string, AppTarget>(StringComparer.OrdinalIgnoreCase)
        {
            {
                "zen",
                new AppTarget
                {
                    Processes = new[] { "zen" },
                    ResolveSpawn = () => FirstExisting(
                        Tuple.Create(@"C:\Program Files\Zen Browser\zen.exe", ""),
                        Tuple.Create(Path.Combine(LocalApp(), @"Zen Browser\zen.exe"), ""),
                        Tuple.Create("zen.exe", ""))
                }
            },
            {
                "code",
                new AppTarget
                {
                    Processes = new[] { "Code", "Antigravity", "Cursor" },
                    ResolveSpawn = () => FirstExisting(
                        Tuple.Create(@"C:\Program Files\Microsoft VS Code\Code.exe", ""),
                        Tuple.Create(Path.Combine(LocalApp(), @"Programs\Microsoft VS Code\Code.exe"), ""),
                        Tuple.Create(Path.Combine(LocalApp(), @"Programs\Antigravity IDE\Antigravity.exe"), ""),
                        Tuple.Create("code.cmd", ""))
                }
            },
            {
                "discord",
                new AppTarget
                {
                    Processes = new[] { "Discord", "Vesktop" },
                    ResolveSpawn = () => FirstExisting(
                        Tuple.Create(Path.Combine(LocalApp(), @"Discord\Update.exe"), "--processStart Discord.exe"),
                        Tuple.Create(Path.Combine(LocalApp(), @"Programs\Vesktop\Vesktop.exe"), ""))
                }
            },
            {
                "term",
                new AppTarget
                {
                    Processes = new[] { "wezterm-gui" },
                    ResolveSpawn = () => FirstExisting(
                        Tuple.Create(Path.Combine(LocalApp(), @"Programs\WezTerm\wezterm-gui.exe"), "start --always-new-process"),
                        Tuple.Create(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), @"scoop\apps\wezterm\current\wezterm-gui.exe"), "start --always-new-process"))
                }
            },
            {
                "sioyek",
                new AppTarget
                {
                    Processes = new[] { "sioyek" },
                    ResolveSpawn = () => FirstExisting(
                        Tuple.Create(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), @"scoop\apps\sioyek\current\sioyek.exe"), ""),
                        Tuple.Create("sioyek.exe", ""))
                }
            }
        };

        private static string LocalApp()
        {
            return Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        }

        private static Tuple<string, string> FirstExisting(params Tuple<string, string>[] candidates)
        {
            foreach (Tuple<string, string> c in candidates)
            {
                if (File.Exists(c.Item1))
                    return c;
            }
            return candidates.Length > 0 ? candidates[candidates.Length - 1] : null;
        }

        [STAThread]
        public static int Main(string[] args)
        {
            if (args == null || args.Length == 0)
                return 1;

            string cmd = args[0].Trim().ToLowerInvariant();
            try
            {
                if (cmd == "focus-or-spawn" && args.Length >= 2)
                {
                    return RunFocusOrSpawn(args[1].Trim()).GetAwaiter().GetResult();
                }
                if (cmd == "deep-work")
                {
                    return RunDeepWork().GetAwaiter().GetResult();
                }
                if (cmd == "capture")
                {
                    return RunQuickCapture(args);
                }
                if (cmd == "scene" && args.Length >= 2)
                {
                    return RunScene(args[1].Trim()).GetAwaiter().GetResult();
                }
                if (cmd == "pomo")
                {
                    return RunPomodoro(args);
                }
                return 1;
            }
            catch
            {
                return 1;
            }
        }

        private static async Task<int> RunFocusOrSpawn(string targetKey)
        {
            AppTarget target;
            if (!Targets.TryGetValue(targetKey, out target))
                return 1;

            using (ClientWebSocket ws = await ConnectAsync())
            {
                string monitorsJson = await SendAndReceiveAsync(ws, "query monitors");
                List<FlowWindow> windows = FlowEngine.ParseWindowsFromMonitorsJson(monitorsJson);
                FocusOrSpawnPlan plan = FlowEngine.PlanFocusOrSpawn(windows, target.Processes);

                if (plan.ShouldSpawn)
                {
                    Tuple<string, string> spawn = target.ResolveSpawn();
                    if (spawn != null && !string.IsNullOrWhiteSpace(spawn.Item1))
                    {
                        ProcessStartInfo psi = new ProcessStartInfo
                        {
                            FileName = spawn.Item1,
                            Arguments = spawn.Item2 ?? "",
                            UseShellExecute = true
                        };
                        Process.Start(psi);
                    }
                    return 0;
                }

                if (!string.IsNullOrWhiteSpace(plan.FocusContainerId))
                {
                    await SendAndReceiveAsync(ws, "command focus --container-id " + plan.FocusContainerId);
                }
                return 0;
            }
        }

        private static async Task<int> RunDeepWork()
        {
            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)
                ?? AppDomain.CurrentDomain.BaseDirectory;
            string statePath = Path.Combine(exeDir, "deep-work-state.json");
            DeepWorkState currentState = LoadState(statePath);
            string currentDnd = QuietHoursBridge.GetProfile();

            using (ClientWebSocket ws = await ConnectAsync())
            {
                string monitorsJson = await SendAndReceiveAsync(ws, "query monitors");
                List<FlowWindow> windows = FlowEngine.ParseWindowsFromMonitorsJson(monitorsJson);

                DeepWorkPlan plan = FlowEngine.PlanDeepWorkToggle(windows, currentState, currentDnd);
                QuietHoursBridge.SetProfile(plan.TargetDndProfile);

                foreach (string ipcCmd in plan.Commands)
                {
                    await SendAndReceiveAsync(ws, ipcCmd);
                }

                SaveState(statePath, plan.NextState);
                return 0;
            }
        }

        private static string GetForegroundContextLabel()
        {
            try
            {
                IntPtr fg = GetForegroundWindow();
                if (fg == IntPtr.Zero) return string.Empty;
                uint pid;
                GetWindowThreadProcessId(fg, out pid);
                string proc = string.Empty;
                if (pid > 0)
                {
                    try { using (Process p = Process.GetProcessById((int)pid)) { proc = p.ProcessName; } } catch { }
                }
                StringBuilder sb = new StringBuilder(256);
                GetWindowText(fg, sb, sb.Capacity);
                string title = sb.ToString().Trim();
                if (!string.IsNullOrEmpty(proc) && !string.IsNullOrEmpty(title))
                {
                    if (title.Length > 28) title = title.Substring(0, 27) + "…";
                    return proc + " · " + title;
                }
                return !string.IsNullOrEmpty(proc) ? proc : title;
            }
            catch { return string.Empty; }
        }

        private static int RunQuickCapture(string[] args)
        {
            try
            {
                if (!SetProcessDpiAwarenessContext(new IntPtr(-4)))
                    SetProcessDPIAware();
            }
            catch { try { SetProcessDPIAware(); } catch { } }

            string prefill = string.Empty;
            bool demoMode = false;
            string contextOverride = null;
            for (int i = 1; i < args.Length; i++)
            {
                if (string.Equals(args[i], "--prefill", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
                    prefill = args[++i];
                else if (string.Equals(args[i], "--context", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
                    contextOverride = args[++i];
                else if (string.Equals(args[i], "--demo", StringComparison.OrdinalIgnoreCase))
                    demoMode = true;
            }

            string ctx = contextOverride ?? GetForegroundContextLabel();
            string homeDir = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            CaptureTheme theme = CaptureTheme.Load(homeDir);

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            using (QuickCaptureForm form = new QuickCaptureForm(theme, ctx, prefill, demoMode))
            {
                if (form.ShowDialog() == DialogResult.OK && !string.IsNullOrWhiteSpace(form.CapturedNote))
                {
                    string entry = FlowEngine.FormatQuickCaptureEntry(form.CapturedNote, ctx, DateTime.Now);
                    if (!string.IsNullOrEmpty(entry))
                    {
                        string docsDir = Path.Combine(homeDir, "Documents");
                        Directory.CreateDirectory(docsDir);
                        string padPath = Path.Combine(docsDir, "scratchpad.md");
                        AppendCaptureEntry(padPath, entry);
                    }
                }
            }
            return 0;
        }

        private static void AppendCaptureEntry(string padPath, string entry)
        {
            UTF8Encoding utf8NoBom = new UTF8Encoding(false);
            if (!File.Exists(padPath))
            {
                File.WriteAllText(padPath, "# Scratchpad\n\n## Inbox\n" + entry + "\n", utf8NoBom);
                return;
            }
            string existing = File.ReadAllText(padPath, Encoding.UTF8);
            string sep = (existing.Length > 0 && !existing.EndsWith("\n")) ? "\n" : "";
            File.AppendAllText(padPath, sep + entry + "\n", utf8NoBom);
        }

        private static async Task<int> RunScene(string sceneName)
        {
            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)
                ?? AppDomain.CurrentDomain.BaseDirectory;
            string scenesPath = Path.Combine(exeDir, "scenes.json");
            if (!File.Exists(scenesPath))
                return 1;

            JavaScriptSerializer ser = new JavaScriptSerializer();
            Dictionary<string, SceneDef> scenes = ser.Deserialize<Dictionary<string, SceneDef>>(File.ReadAllText(scenesPath, Encoding.UTF8));
            if (scenes == null) return 1;

            SceneDef selected = null;
            foreach (KeyValuePair<string, SceneDef> kv in scenes)
            {
                if (string.Equals(kv.Key, sceneName, StringComparison.OrdinalIgnoreCase))
                {
                    selected = kv.Value;
                    if (selected != null && string.IsNullOrEmpty(selected.Name))
                        selected.Name = kv.Key;
                    break;
                }
            }
            if (selected == null) return 1;

            if (selected.EnableDeepWork)
            {
                string dwPath = Path.Combine(exeDir, "deep-work-state.json");
                DeepWorkState dw = LoadState(dwPath);
                if (!dw.Active)
                    await RunDeepWork();
            }

            Dictionary<string, string[]> procMap = new Dictionary<string, string[]>(StringComparer.OrdinalIgnoreCase);
            foreach (KeyValuePair<string, AppTarget> kv in Targets)
                procMap[kv.Key] = kv.Value.Processes;

            using (ClientWebSocket ws = await ConnectAsync())
            {
                string monitorsJson = await SendAndReceiveAsync(ws, "query monitors");
                List<FlowWindow> windows = FlowEngine.ParseWindowsFromMonitorsJson(monitorsJson);
                ScenePlan plan = FlowEngine.PlanScene(selected, windows, procMap);

                foreach (string targetKey in plan.SpawnTargets)
                {
                    AppTarget t;
                    if (Targets.TryGetValue(targetKey, out t))
                    {
                        Tuple<string, string> spawn = t.ResolveSpawn();
                        if (spawn != null && !string.IsNullOrWhiteSpace(spawn.Item1))
                        {
                            try
                            {
                                Process.Start(new ProcessStartInfo
                                {
                                    FileName = spawn.Item1,
                                    Arguments = spawn.Item2 ?? "",
                                    UseShellExecute = true
                                });
                            }
                            catch { }
                        }
                    }
                }

                foreach (string ipcCmd in plan.Commands)
                {
                    await SendAndReceiveAsync(ws, ipcCmd);
                }
            }
            return 0;
        }

        private static int RunPomodoro(string[] args)
        {
            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)
                ?? AppDomain.CurrentDomain.BaseDirectory;
            string pomoPath = Path.Combine(exeDir, "pomodoro-state.json");
            string sub = args.Length >= 2 ? args[1].Trim().ToLowerInvariant() : "25";

            JavaScriptSerializer ser = new JavaScriptSerializer();
            UTF8Encoding utf8NoBom = new UTF8Encoding(false);

            if (sub == "stop" || sub == "off" || sub == "clear")
            {
                if (File.Exists(pomoPath)) File.Delete(pomoPath);
                // Also clear any active Pomodoro timer inside deep-work-state.json without disabling Deep Work
                string dwPath = Path.Combine(exeDir, "deep-work-state.json");
                if (File.Exists(dwPath))
                {
                    DeepWorkState dw = LoadState(dwPath);
                    if (dw.Active && !string.IsNullOrEmpty(dw.PomodoroEndUtc))
                    {
                        dw.PomodoroEndUtc = null;
                        SaveState(dwPath, dw);
                    }
                }
                return 0;
            }

            int mins = 25;
            if (!int.TryParse(sub, out mins) || mins < 1 || mins > 240)
                mins = 25;

            PomodoroState st = new PomodoroState
            {
                Active = true,
                DurationMinutes = mins,
                EndUtc = DateTime.UtcNow.AddMinutes(mins).ToString("o"),
                Label = "POMO",
                Notified = false
            };
            File.WriteAllText(pomoPath, ser.Serialize(st), utf8NoBom);
            return 0;
        }

        private static DeepWorkState LoadState(string path)
        {
            try
            {
                if (File.Exists(path))
                {
                    JavaScriptSerializer ser = new JavaScriptSerializer();
                    DeepWorkState loaded = ser.Deserialize<DeepWorkState>(File.ReadAllText(path, Encoding.UTF8));
                    if (loaded != null) return loaded;
                }
            }
            catch { }
            return new DeepWorkState();
        }

        private static void SaveState(string path, DeepWorkState state)
        {
            try
            {
                JavaScriptSerializer ser = new JavaScriptSerializer();
                string json = ser.Serialize(state);
                string tmp = path + ".tmp";
                File.WriteAllText(tmp, json, new UTF8Encoding(false));
                if (File.Exists(path)) File.Delete(path);
                File.Move(tmp, path);
            }
            catch { }
        }

        private static async Task<ClientWebSocket> ConnectAsync()
        {
            ClientWebSocket ws = new ClientWebSocket();
            using (CancellationTokenSource cts = new CancellationTokenSource(3000))
            {
                await ws.ConnectAsync(new Uri(IpcUri), cts.Token);
            }
            return ws;
        }

        private static async Task<string> SendAndReceiveAsync(ClientWebSocket ws, string message)
        {
            byte[] payload = Encoding.UTF8.GetBytes(message);
            using (CancellationTokenSource cts = new CancellationTokenSource(3000))
            {
                await ws.SendAsync(new ArraySegment<byte>(payload), WebSocketMessageType.Text, true, cts.Token);
                byte[] buf = new byte[16384];
                using (MemoryStream ms = new MemoryStream())
                {
                    WebSocketReceiveResult res;
                    do
                    {
                        res = await ws.ReceiveAsync(new ArraySegment<byte>(buf), cts.Token);
                        if (res.Count > 0) ms.Write(buf, 0, res.Count);
                    } while (!res.EndOfMessage);
                    return Encoding.UTF8.GetString(ms.ToArray());
                }
            }
        }
    }
}
