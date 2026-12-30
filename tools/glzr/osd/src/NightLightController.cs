using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using System.Windows.Forms;

namespace GlazeOsd
{
    internal sealed class NightLightController
    {
        public const int MinKelvin = 2700;
        public const int MaxKelvin = 6500;
        public const int DefaultWarmKelvin = 4200;
        public const int StepKelvin = 300;

        private readonly string _statePath;
        private bool _enabled;
        private int _warmKelvin = DefaultWarmKelvin;

        [DllImport("gdi32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr CreateDCW(string lpszDriver, string lpszDevice, string lpszOutput, IntPtr lpInitData);

        [DllImport("gdi32.dll")]
        private static extern bool DeleteDC(IntPtr hdc);

        [DllImport("gdi32.dll")]
        private static extern bool SetDeviceGammaRamp(IntPtr hdc, [In] ushort[] lpRamp);

        public bool Enabled { get { return _enabled; } }
        public int ActiveKelvin { get { return _enabled ? _warmKelvin : MaxKelvin; } }

        public NightLightController(string statePath)
        {
            _statePath = statePath;
            LoadState();
        }

        public void ApplyPersistedIfEnabled()
        {
            if (_enabled)
            {
                ApplyKelvinToAllScreens(_warmKelvin);
            }
        }

        public bool Toggle(out bool enabled, out int kelvin)
        {
            _enabled = !_enabled;
            int target = _enabled ? _warmKelvin : MaxKelvin;
            bool ok = ApplyKelvinToAllScreens(target);
            if (!ok)
            {
                _enabled = !_enabled;
                enabled = _enabled;
                kelvin = ActiveKelvin;
                return false;
            }
            SaveState();
            enabled = _enabled;
            kelvin = target;
            return true;
        }

        public bool Step(int deltaKelvin, out bool enabled, out int kelvin)
        {
            int baseK = _enabled ? _warmKelvin : MaxKelvin;
            int nextK = ClampKelvin(baseK + deltaKelvin);
            bool nextEnabled = nextK < MaxKelvin;
            bool ok = ApplyKelvinToAllScreens(nextK);
            if (!ok)
            {
                enabled = _enabled;
                kelvin = ActiveKelvin;
                return false;
            }

            _enabled = nextEnabled;
            if (nextEnabled)
                _warmKelvin = nextK;
            SaveState();
            enabled = _enabled;
            kelvin = nextK;
            return true;
        }

        public static int ClampKelvin(int kelvin)
        {
            if (kelvin < MinKelvin) return MinKelvin;
            if (kelvin > MaxKelvin) return MaxKelvin;
            return kelvin;
        }

        public static int KelvinToWarmthPercent(int kelvin)
        {
            int k = ClampKelvin(kelvin);
            double ratio = (double)(MaxKelvin - k) / (double)(MaxKelvin - MinKelvin);
            return Math.Max(0, Math.Min(100, (int)Math.Round(ratio * 100.0)));
        }

        public static void KelvinToRgbMultipliers(int kelvin, out double r, out double g, out double b)
        {
            int k = ClampKelvin(kelvin);
            if (k >= MaxKelvin)
            {
                r = 1.0;
                g = 1.0;
                b = 1.0;
                return;
            }

            // Tanner Helland approximation normalized to [0..1]
            double temp = k / 100.0;
            double red = 255.0;
            double green = 99.4708025861 * Math.Log(temp) - 161.1195681661;
            double blue = temp <= 19.0
                ? 0.0
                : 138.5177312231 * Math.Log(temp - 10.0) - 305.0447927307;

            r = Math.Max(0.25, Math.Min(1.0, red / 255.0));
            g = Math.Max(0.25, Math.Min(1.0, green / 255.0));
            b = Math.Max(0.20, Math.Min(1.0, blue / 255.0));
        }

        public static ushort[] BuildGammaRamp(int kelvin)
        {
            double mr, mg, mb;
            KelvinToRgbMultipliers(kelvin, out mr, out mg, out mb);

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

        private static bool ApplyKelvinToAllScreens(int kelvin)
        {
            ushort[] ramp = BuildGammaRamp(kelvin);
            bool anyOk = false;
            try
            {
                Screen[] screens = Screen.AllScreens;
                for (int i = 0; i < screens.Length; i++)
                {
                    string dev = screens[i].DeviceName;
                    if (string.IsNullOrWhiteSpace(dev))
                        continue;
                    IntPtr dc = CreateDCW("DISPLAY", dev, null, IntPtr.Zero);
                    if (dc == IntPtr.Zero)
                        continue;
                    try
                    {
                        if (SetDeviceGammaRamp(dc, ramp))
                            anyOk = true;
                    }
                    finally
                    {
                        DeleteDC(dc);
                    }
                }
            }
            catch
            {
            }
            return anyOk;
        }

        private void LoadState()
        {
            if (string.IsNullOrWhiteSpace(_statePath) || !File.Exists(_statePath))
                return;
            try
            {
                JavaScriptSerializer ser = new JavaScriptSerializer();
                Dictionary<string, object> map = ser.Deserialize<Dictionary<string, object>>(File.ReadAllText(_statePath));
                if (map == null) return;
                object enObj;
                if (map.TryGetValue("enabled", out enObj) && enObj is bool)
                    _enabled = (bool)enObj;
                object kObj;
                if (map.TryGetValue("kelvin", out kObj) && kObj != null)
                {
                    int k = Convert.ToInt32(kObj);
                    if (k >= MinKelvin && k < MaxKelvin)
                        _warmKelvin = k;
                }
            }
            catch
            {
            }
        }

        private void SaveState()
        {
            if (string.IsNullOrWhiteSpace(_statePath))
                return;
            try
            {
                string dir = Path.GetDirectoryName(_statePath);
                if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir))
                    Directory.CreateDirectory(dir);
                string json = string.Format("{{\"enabled\":{0},\"kelvin\":{1}}}", _enabled ? "true" : "false", _warmKelvin);
                File.WriteAllText(_statePath, json, Encoding.UTF8);
            }
            catch
            {
            }
        }
    }
}
