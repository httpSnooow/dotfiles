using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Management;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Windows.Foundation;
using Windows.Media.Control;
using Windows.Storage.Streams;

namespace GlazeControlCenter
{
    public sealed class MediaSnapshot : IDisposable
    {
        public bool HasSession;
        public bool IsPlaying;
        public string Title = string.Empty;
        public string Artist = string.Empty;
        public string SourceApp = string.Empty;
        public double PositionSec;
        public double DurationSec;
        public Bitmap AlbumArt;

        public void Dispose()
        {
            if (AlbumArt != null)
            {
                try { AlbumArt.Dispose(); } catch { }
                AlbumArt = null;
            }
        }
    }

    internal static class SystemBridge
    {
        private static readonly Guid IidAudioEndpointVolume = new Guid("5CDF2C82-841E-4546-9722-0CF74078229A");
        private static readonly Guid SelfEventContext = new Guid("B2E4F1A0-7C8D-4E5F-9A1B-3C4D5E6F7A8B");
        private static readonly Guid ClsidQuietHoursSettings = new Guid("F53321FA-34F8-4B7F-B9A3-361877CB94CF");
        private const string DndUnrestricted = "Microsoft.QuietHoursProfile.Unrestricted";
        private const string DndPriority = "Microsoft.QuietHoursProfile.PriorityOnly";

        // --- Core Audio COM ---
        [ComImport]
        [Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
        private class MMDeviceEnumeratorComObject { }

        [Guid("A95664D2-9614-4F35-A746-DE8DB63617E6")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDeviceEnumerator
        {
            void EnumAudioEndpoints(int dataFlow, int dwStateMask, out IntPtr ppDevices);
            void GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice ppEndpoint);
            void GetDevice(string pwstrId, out IMMDevice ppDevice);
            void RegisterEndpointNotificationCallback(IntPtr pClient);
            void UnregisterEndpointNotificationCallback(IntPtr pClient);
        }

        [Guid("D666063F-1587-4E43-81F1-B948E807363F")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDevice
        {
            void Activate(ref Guid iid, int dwClsCtx, IntPtr pActivationParams, [MarshalAs(UnmanagedType.IUnknown)] out object ppInterface);
        }

        [Guid("5CDF2C82-841E-4546-9722-0CF74078229A")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IAudioEndpointVolume
        {
            void RegisterControlChangeNotify(IntPtr pNotify);
            void UnregisterControlChangeNotify(IntPtr pNotify);
            void GetChannelCount(out uint pnChannelCount);
            void SetMasterVolumeLevel(float fLevelDB, ref Guid pguidEventContext);
            void SetMasterVolumeLevelScalar(float fLevel, ref Guid pguidEventContext);
            void GetMasterVolumeLevel(out float pfLevelDB);
            void GetMasterVolumeLevelScalar(out float pfLevel);
            void SetChannelVolumeLevel(uint nChannel, float fLevelDB, ref Guid pguidEventContext);
            void SetChannelVolumeLevelScalar(uint nChannel, float fLevel, ref Guid pguidEventContext);
            void GetChannelVolumeLevel(uint nChannel, out float pfLevelDB);
            void GetChannelVolumeLevelScalar(uint nChannel, out float pfLevel);
            void SetMute([MarshalAs(UnmanagedType.Bool)] bool bMute, ref Guid pguidEventContext);
            void GetMute([MarshalAs(UnmanagedType.Bool)] out bool pbMute);
        }

        // --- Quiet Hours COM ---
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

        // --- DDC/CI ---
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
        private struct PhysicalMonitor
        {
            public IntPtr hPhysicalMonitor;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
            public string szPhysicalMonitorDescription;
        }

        [DllImport("user32.dll")]
        private static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll")]
        private static extern IntPtr MonitorFromWindow(IntPtr hwnd, uint dwFlags);

        [DllImport("dxva2.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetNumberOfPhysicalMonitorsFromHMONITOR(IntPtr hMonitor, out uint pdwCount);

        [DllImport("dxva2.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetPhysicalMonitorsFromHMONITOR(IntPtr hMonitor, uint size, [Out] PhysicalMonitor[] arr);

        [DllImport("dxva2.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool DestroyPhysicalMonitors(uint size, [In] PhysicalMonitor[] arr);

        [DllImport("dxva2.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetMonitorBrightness(IntPtr hMon, out uint minB, out uint curB, out uint maxB);

        [DllImport("dxva2.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool SetMonitorBrightness(IntPtr hMon, uint newB);

        // --- Gamma Ramp (Night Light) ---
        [DllImport("gdi32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr CreateDCW(string lpszDriver, string lpszDevice, string lpszOutput, IntPtr lpInitData);

        [DllImport("gdi32.dll")]
        private static extern bool DeleteDC(IntPtr hdc);

        [DllImport("gdi32.dll")]
        private static extern bool SetDeviceGammaRamp(IntPtr hdc, [In] ushort[] lpRamp);

        private static IAudioEndpointVolume OpenDefaultAudioEndpoint(out IMMDeviceEnumerator enumerator, out IMMDevice dev)
        {
            enumerator = null;
            dev = null;
            try
            {
                enumerator = (IMMDeviceEnumerator)new MMDeviceEnumeratorComObject();
                enumerator.GetDefaultAudioEndpoint(0, 1, out dev);
                if (dev == null) return null;
                object obj;
                Guid iid = IidAudioEndpointVolume;
                dev.Activate(ref iid, 23, IntPtr.Zero, out obj);
                return obj as IAudioEndpointVolume;
            }
            catch
            {
                return null;
            }
        }

        private static void ReleaseAudio(IMMDeviceEnumerator en, IMMDevice dev, IAudioEndpointVolume ep)
        {
            if (ep != null) { try { Marshal.ReleaseComObject(ep); } catch { } }
            if (dev != null) { try { Marshal.ReleaseComObject(dev); } catch { } }
            if (en != null) { try { Marshal.ReleaseComObject(en); } catch { } }
        }

        public static bool GetVolume(out int percent, out bool muted)
        {
            percent = 50;
            muted = false;
            IMMDeviceEnumerator en = null;
            IMMDevice dev = null;
            IAudioEndpointVolume ep = null;
            try
            {
                ep = OpenDefaultAudioEndpoint(out en, out dev);
                if (ep == null) return false;
                float scalar;
                ep.GetMasterVolumeLevelScalar(out scalar);
                ep.GetMute(out muted);
                percent = ControlCenterModel.ClampPercent((int)Math.Round(scalar * 100.0));
                return true;
            }
            catch { return false; }
            finally { ReleaseAudio(en, dev, ep); }
        }

        public static bool SetVolume(int percent, bool unmuteIfPositive)
        {
            int p = ControlCenterModel.ClampPercent(percent);
            IMMDeviceEnumerator en = null;
            IMMDevice dev = null;
            IAudioEndpointVolume ep = null;
            try
            {
                ep = OpenDefaultAudioEndpoint(out en, out dev);
                if (ep == null) return false;
                Guid ctx = SelfEventContext;
                ep.SetMasterVolumeLevelScalar(p / 100.0f, ref ctx);
                if (unmuteIfPositive && p > 0)
                    ep.SetMute(false, ref ctx);
                return true;
            }
            catch { return false; }
            finally { ReleaseAudio(en, dev, ep); }
        }

        public static bool ToggleMute(out bool muted)
        {
            muted = false;
            IMMDeviceEnumerator en = null;
            IMMDevice dev = null;
            IAudioEndpointVolume ep = null;
            try
            {
                ep = OpenDefaultAudioEndpoint(out en, out dev);
                if (ep == null) return false;
                bool cur;
                ep.GetMute(out cur);
                muted = !cur;
                Guid ctx = SelfEventContext;
                ep.SetMute(muted, ref ctx);
                return true;
            }
            catch { return false; }
            finally { ReleaseAudio(en, dev, ep); }
        }

        public static bool GetDnd()
        {
            object comObj = null;
            try
            {
                Type t = Type.GetTypeFromCLSID(ClsidQuietHoursSettings);
                if (t == null) return false;
                comObj = Activator.CreateInstance(t);
                IQuietHoursSettings s = comObj as IQuietHoursSettings;
                string cur;
                if (s != null && s.get_UserSelectedProfile(out cur) == 0 && !string.IsNullOrWhiteSpace(cur))
                    return !string.Equals(cur.Trim(), DndUnrestricted, StringComparison.OrdinalIgnoreCase);
            }
            catch { }
            finally
            {
                if (comObj != null) { try { Marshal.FinalReleaseComObject(comObj); } catch { } }
            }
            return false;
        }

        public static bool ToggleDnd(out bool enabled)
        {
            enabled = false;
            object comObj = null;
            try
            {
                Type t = Type.GetTypeFromCLSID(ClsidQuietHoursSettings);
                if (t == null) return false;
                comObj = Activator.CreateInstance(t);
                IQuietHoursSettings s = comObj as IQuietHoursSettings;
                if (s == null) return false;
                string cur;
                if (s.get_UserSelectedProfile(out cur) != 0) return false;
                bool isOn = !string.IsNullOrWhiteSpace(cur) && !string.Equals(cur.Trim(), DndUnrestricted, StringComparison.OrdinalIgnoreCase);
                string next = isOn ? DndUnrestricted : DndPriority;
                if (s.put_UserSelectedProfile(next) != 0) return false;
                enabled = !isOn;
                return true;
            }
            catch { return false; }
            finally
            {
                if (comObj != null) { try { Marshal.FinalReleaseComObject(comObj); } catch { } }
            }
        }

        public static bool GetBrightness(IntPtr hwnd, out int percent)
        {
            percent = 70;
            if (TryGetDdcBrightness(hwnd, out percent))
                return true;
            return TryGetWmiBrightness(out percent);
        }

        public static bool SetBrightness(IntPtr hwnd, int percent)
        {
            int p = ControlCenterModel.ClampPercent(percent);
            if (TrySetDdcBrightness(hwnd, p))
                return true;
            return TrySetWmiBrightness(p);
        }

        private static bool TryGetDdcBrightness(IntPtr hwnd, out int percent)
        {
            percent = 70;
            try
            {
                IntPtr hMon = MonitorFromWindow(hwnd != IntPtr.Zero ? hwnd : GetForegroundWindow(), 2);
                if (hMon == IntPtr.Zero) return false;
                uint count;
                if (!GetNumberOfPhysicalMonitorsFromHMONITOR(hMon, out count) || count == 0) return false;
                PhysicalMonitor[] mons = new PhysicalMonitor[count];
                if (!GetPhysicalMonitorsFromHMONITOR(hMon, count, mons)) return false;
                try
                {
                    for (int i = 0; i < mons.Length; i++)
                    {
                        uint minB, curB, maxB;
                        if (GetMonitorBrightness(mons[i].hPhysicalMonitor, out minB, out curB, out maxB) && maxB > minB)
                        {
                            percent = ControlCenterModel.ClampPercent((int)Math.Round(((curB - minB) / (double)(maxB - minB)) * 100.0));
                            return true;
                        }
                    }
                }
                finally { DestroyPhysicalMonitors(count, mons); }
            }
            catch { }
            return false;
        }

        private static bool TrySetDdcBrightness(IntPtr hwnd, int percent)
        {
            try
            {
                IntPtr hMon = MonitorFromWindow(hwnd != IntPtr.Zero ? hwnd : GetForegroundWindow(), 2);
                if (hMon == IntPtr.Zero) return false;
                uint count;
                if (!GetNumberOfPhysicalMonitorsFromHMONITOR(hMon, out count) || count == 0) return false;
                PhysicalMonitor[] mons = new PhysicalMonitor[count];
                if (!GetPhysicalMonitorsFromHMONITOR(hMon, count, mons)) return false;
                try
                {
                    bool any = false;
                    for (int i = 0; i < mons.Length; i++)
                    {
                        uint minB, curB, maxB;
                        if (!GetMonitorBrightness(mons[i].hPhysicalMonitor, out minB, out curB, out maxB) || maxB <= minB)
                            continue;
                        uint raw = minB + (uint)Math.Round((percent / 100.0) * (maxB - minB));
                        if (raw < minB) raw = minB;
                        if (raw > maxB) raw = maxB;
                        if (SetMonitorBrightness(mons[i].hPhysicalMonitor, raw))
                            any = true;
                    }
                    return any;
                }
                finally { DestroyPhysicalMonitors(count, mons); }
            }
            catch { return false; }
        }

        private static bool TryGetWmiBrightness(out int percent)
        {
            percent = 70;
            try
            {
                using (ManagementObjectSearcher s = new ManagementObjectSearcher(@"\\.\root\wmi", "SELECT CurrentBrightness FROM WmiMonitorBrightness"))
                using (ManagementObjectCollection res = s.Get())
                {
                    foreach (ManagementObject obj in res)
                    {
                        percent = ControlCenterModel.ClampPercent(Convert.ToInt32(obj["CurrentBrightness"]));
                        return true;
                    }
                }
            }
            catch { }
            return false;
        }

        private static bool TrySetWmiBrightness(int percent)
        {
            try
            {
                using (ManagementObjectSearcher m = new ManagementObjectSearcher(@"\\.\root\wmi", "SELECT * FROM WmiMonitorBrightnessMethods"))
                using (ManagementObjectCollection methods = m.Get())
                {
                    foreach (ManagementObject obj in methods)
                    {
                        obj.InvokeMethod("WmiSetBrightness", new object[] { (uint)1, (byte)percent });
                        return true;
                    }
                }
            }
            catch { }
            return false;
        }

        // --- Night Light ---
        public static void LoadNightLight(string homeDir, out bool enabled, out int kelvin)
        {
            enabled = false;
            kelvin = 4200;
            try
            {
                string path = Path.Combine(homeDir, @".config\colors\nightlight.local.json");
                if (!File.Exists(path)) return;
                JavaScriptSerializer ser = new JavaScriptSerializer();
                IDictionary<string, object> map = ser.DeserializeObject(File.ReadAllText(path, Encoding.UTF8)) as IDictionary<string, object>;
                if (map == null) return;
                object en;
                if (map.TryGetValue("enabled", out en) && en is bool)
                    enabled = (bool)en;
                object kv;
                if (map.TryGetValue("kelvin", out kv) && kv != null)
                {
                    int k = Convert.ToInt32(kv);
                    if (k >= ControlCenterModel.MinKelvin && k < ControlCenterModel.MaxKelvin)
                        kelvin = k;
                }
            }
            catch { }
        }

        public static bool ApplyNightLight(string homeDir, bool enabled, int warmKelvin)
        {
            int k = ControlCenterModel.ClampKelvin(warmKelvin);
            int target = enabled ? k : ControlCenterModel.MaxKelvin;
            bool ok = ApplyGammaToAllScreens(target);
            try
            {
                string path = Path.Combine(homeDir, @".config\colors\nightlight.local.json");
                string dir = Path.GetDirectoryName(path);
                if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir))
                    Directory.CreateDirectory(dir);
                int savedK = k < ControlCenterModel.MaxKelvin ? k : 4200;
                string json = string.Format("{{\"enabled\":{0},\"kelvin\":{1}}}", enabled ? "true" : "false", savedK);
                File.WriteAllText(path, json, new UTF8Encoding(false));
            }
            catch { }
            return ok;
        }

        private static bool ApplyGammaToAllScreens(int kelvin)
        {
            ushort[] ramp = BuildGammaRamp(kelvin);
            bool anyOk = false;
            try
            {
                Screen[] screens = Screen.AllScreens;
                for (int i = 0; i < screens.Length; i++)
                {
                    string dev = screens[i].DeviceName;
                    if (string.IsNullOrWhiteSpace(dev)) continue;
                    IntPtr dc = CreateDCW("DISPLAY", dev, null, IntPtr.Zero);
                    if (dc == IntPtr.Zero) continue;
                    try { if (SetDeviceGammaRamp(dc, ramp)) anyOk = true; }
                    finally { DeleteDC(dc); }
                }
            }
            catch { }
            return anyOk;
        }

        private static ushort[] BuildGammaRamp(int kelvin)
        {
            int k = ControlCenterModel.ClampKelvin(kelvin);
            double mr = 1.0, mg = 1.0, mb = 1.0;
            if (k < ControlCenterModel.MaxKelvin)
            {
                double temp = k / 100.0;
                double green = 99.4708025861 * Math.Log(temp) - 161.1195681661;
                double blue = temp <= 19.0 ? 0.0 : (138.5177312231 * Math.Log(temp - 10.0) - 305.0447927307);
                mr = 1.0;
                mg = Math.Max(0.25, Math.Min(1.0, green / 255.0));
                mb = Math.Max(0.20, Math.Min(1.0, blue / 255.0));
            }
            ushort[] ramp = new ushort[768];
            for (int i = 0; i < 256; i++)
            {
                double baseVal = (i == 255) ? 65535.0 : (i * 256.0);
                ramp[i] = (ushort)Math.Max(0, Math.Min(65535, (int)Math.Round(baseVal * mr)));
                ramp[256 + i] = (ushort)Math.Max(0, Math.Min(65535, (int)Math.Round(baseVal * mg)));
                ramp[512 + i] = (ushort)Math.Max(0, Math.Min(65535, (int)Math.Round(baseVal * mb)));
            }
            return ramp;
        }

        // --- Deep Work & Caffeine ---
        public static void LoadDeepWork(string homeDir, out bool active, out string badge)
        {
            active = false;
            badge = string.Empty;
            try
            {
                string path = Path.Combine(homeDir, @".glzr\flow\deep-work-state.json");
                if (!File.Exists(path)) return;
                JavaScriptSerializer ser = new JavaScriptSerializer();
                IDictionary<string, object> map = ser.DeserializeObject(File.ReadAllText(path, Encoding.UTF8)) as IDictionary<string, object>;
                if (map == null) return;
                object act;
                if (map.TryGetValue("Active", out act) && act is bool)
                    active = (bool)act;
                object endObj;
                if (active && map.TryGetValue("PomodoroEndUtc", out endObj) && endObj != null)
                {
                    DateTime endUtc;
                    if (DateTime.TryParse(endObj.ToString(), null, System.Globalization.DateTimeStyles.RoundtripKind, out endUtc))
                    {
                        TimeSpan rem = endUtc.ToUniversalTime() - DateTime.UtcNow;
                        if (rem.TotalSeconds > 0)
                            badge = string.Format("Foco {0}m", Math.Max(1, (int)Math.Ceiling(rem.TotalMinutes)));
                        else
                            badge = "Concluído";
                    }
                }
            }
            catch { }
        }

        public static void ToggleDeepWork(string homeDir)
        {
            string exe = Path.Combine(homeDir, @".glzr\flow\glazewm-flow.exe");
            if (File.Exists(exe))
            {
                try
                {
                    Process.Start(new ProcessStartInfo
                    {
                        FileName = exe,
                        Arguments = "deep-work",
                        UseShellExecute = false,
                        CreateNoWindow = true
                    });
                }
                catch { }
            }
        }

        public static bool GetCaffeine(string homeDir)
        {
            return File.Exists(Path.Combine(homeDir, @".glzr\idle-daemon\caffeine.enabled"));
        }

        public static bool ToggleCaffeine(string homeDir)
        {
            string flag = Path.Combine(homeDir, @".glzr\idle-daemon\caffeine.enabled");
            try
            {
                if (File.Exists(flag))
                {
                    File.Delete(flag);
                    return false;
                }
                string dir = Path.GetDirectoryName(flag);
                if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir))
                    Directory.CreateDirectory(dir);
                File.WriteAllText(flag, DateTime.UtcNow.ToString("o"), new UTF8Encoding(false));
                return true;
            }
            catch { return GetCaffeine(homeDir); }
        }

        public static string ResolveRepoRoot(string homeDir)
        {
            string cand = Path.Combine(homeDir, @".local\share\chezmoi");
            return Directory.Exists(cand) ? cand : string.Empty;
        }

        public static void LaunchProcessHidden(string fileName, string arguments)
        {
            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = fileName,
                    Arguments = arguments ?? string.Empty,
                    UseShellExecute = false,
                    CreateNoWindow = true
                });
            }
            catch { }
        }

        // --- WinRT SMTC Media (Zero third-party deps) ---
        private static TResult AwaitOp<TResult>(IAsyncOperation<TResult> op, int timeoutMs)
        {
            if (op == null) return default(TResult);
            using (ManualResetEventSlim ev = new ManualResetEventSlim(false))
            {
                op.Completed = delegate { ev.Set(); };
                if (op.Status == AsyncStatus.Started)
                    ev.Wait(timeoutMs);
                return op.Status == AsyncStatus.Completed ? op.GetResults() : default(TResult);
            }
        }

        public static MediaSnapshot QueryMedia()
        {
            MediaSnapshot snap = new MediaSnapshot();
            try
            {
                GlobalSystemMediaTransportControlsSessionManager mgr = AwaitOp(
                    GlobalSystemMediaTransportControlsSessionManager.RequestAsync(), 1500);
                if (mgr == null) return snap;

                GlobalSystemMediaTransportControlsSession session = mgr.GetCurrentSession();
                if (session == null) return snap;

                snap.HasSession = true;
                try
                {
                    GlobalSystemMediaTransportControlsSessionPlaybackInfo pb = session.GetPlaybackInfo();
                    if (pb != null)
                        snap.IsPlaying = pb.PlaybackStatus == GlobalSystemMediaTransportControlsSessionPlaybackStatus.Playing;
                }
                catch { }

                try
                {
                    string appId = session.SourceAppUserModelId ?? string.Empty;
                    snap.SourceApp = CleanAppSourceName(appId);
                }
                catch { }

                try
                {
                    GlobalSystemMediaTransportControlsSessionTimelineProperties tl = session.GetTimelineProperties();
                    if (tl != null)
                    {
                        snap.DurationSec = Math.Max(0.0, (tl.EndTime - tl.StartTime).TotalSeconds);
                        snap.PositionSec = Math.Max(0.0, Math.Min(snap.DurationSec, (tl.Position - tl.StartTime).TotalSeconds));
                    }
                }
                catch { }

                GlobalSystemMediaTransportControlsSessionMediaProperties props = AwaitOp(session.TryGetMediaPropertiesAsync(), 1500);
                if (props != null)
                {
                    snap.Title = (props.Title ?? string.Empty).Trim();
                    snap.Artist = (props.Artist ?? string.Empty).Trim();
                    if (props.Thumbnail != null)
                    {
                        snap.AlbumArt = LoadThumbnailBitmap(props.Thumbnail);
                    }
                }

                if (string.IsNullOrEmpty(snap.Title) && string.IsNullOrEmpty(snap.Artist))
                    snap.HasSession = false;
            }
            catch { }
            return snap;
        }

        public static void SendMediaCommand(string action)
        {
            try
            {
                GlobalSystemMediaTransportControlsSessionManager mgr = AwaitOp(
                    GlobalSystemMediaTransportControlsSessionManager.RequestAsync(), 1200);
                if (mgr == null) return;
                GlobalSystemMediaTransportControlsSession session = mgr.GetCurrentSession();
                if (session == null) return;

                if (action == "prev")
                    AwaitOp(session.TrySkipPreviousAsync(), 1000);
                else if (action == "next")
                    AwaitOp(session.TrySkipNextAsync(), 1000);
                else if (action == "toggle")
                    AwaitOp(session.TryTogglePlayPauseAsync(), 1000);
            }
            catch { }
        }

        private static Bitmap LoadThumbnailBitmap(IRandomAccessStreamReference thumbRef)
        {
            try
            {
                IRandomAccessStreamWithContentType stream = AwaitOp(thumbRef.OpenReadAsync(), 1200);
                if (stream == null || stream.Size == 0 || stream.Size > 8 * 1024 * 1024)
                    return null;
                uint size = (uint)stream.Size;
                using (DataReader reader = new DataReader(stream.GetInputStreamAt(0)))
                {
                    DataReaderLoadOperation loadOp = reader.LoadAsync(size);
                    using (ManualResetEventSlim ev = new ManualResetEventSlim(false))
                    {
                        loadOp.Completed = delegate { ev.Set(); };
                        if (loadOp.Status == AsyncStatus.Started)
                            ev.Wait(1200);
                    }
                    if (loadOp.Status != AsyncStatus.Completed)
                        return null;
                    uint loaded = loadOp.GetResults();
                    if (loaded == 0) return null;
                    byte[] bytes = new byte[loaded];
                    reader.ReadBytes(bytes);
                    using (MemoryStream ms = new MemoryStream(bytes))
                    using (Image img = Image.FromStream(ms))
                    {
                        return new Bitmap(img);
                    }
                }
            }
            catch { return null; }
        }

        public static string CleanAppSourceName(string appId)
        {
            if (string.IsNullOrWhiteSpace(appId)) return "MEDIA";
            string s = appId.Trim();
            int bang = s.IndexOf('!');
            if (bang > 0) s = s.Substring(0, bang);
            int slash = Math.Max(s.LastIndexOf('\\'), s.LastIndexOf('/'));
            if (slash >= 0 && slash + 1 < s.Length) s = s.Substring(slash + 1);
            if (s.EndsWith(".exe", StringComparison.OrdinalIgnoreCase))
                s = s.Substring(0, s.Length - 4);
            string low = s.ToLowerInvariant();
            if (low.Contains("spotify")) return "SPOTIFY";
            if (low.Contains("zen")) return "ZEN";
            if (low.Contains("firefox")) return "FIREFOX";
            if (low.Contains("chrome")) return "CHROME";
            if (low.Contains("msedge")) return "EDGE";
            if (low.Contains("mpv")) return "MPV";
            if (low.Contains("vlc")) return "VLC";
            if (low.Contains("discord")) return "DISCORD";
            if (s.Length > 12) s = s.Substring(0, 12);
            return s.ToUpperInvariant();
        }
    }
}
