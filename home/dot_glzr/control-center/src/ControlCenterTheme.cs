using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

namespace GlazeControlCenter
{
    public sealed class ControlCenterTheme
    {
        public Color Base { get; set; }
        public Color Surface { get; set; }
        public Color Overlay { get; set; }
        public Color Muted { get; set; }
        public Color Subtle { get; set; }
        public Color Text { get; set; }
        public Color Rose { get; set; }
        public Color Love { get; set; }
        public Color Gold { get; set; }
        public Color Pine { get; set; }
        public Color Iris { get; set; }
        public string SurfaceStyle { get; set; }
        public bool IsSquare { get; set; }
        public bool IsLight { get; set; }
        public string PresetSlug { get; set; }
        public string PresetDisplayName { get; set; }

        public bool IsSolid
        {
            get { return string.Equals(SurfaceStyle, "solid", StringComparison.OrdinalIgnoreCase); }
        }

        public static ControlCenterTheme Default()
        {
            return new ControlCenterTheme
            {
                Base = Color.FromArgb(12, 11, 15),
                Surface = Color.FromArgb(26, 23, 32),
                Overlay = Color.FromArgb(38, 34, 47),
                Muted = Color.FromArgb(110, 106, 134),
                Subtle = Color.FromArgb(144, 140, 170),
                Text = Color.FromArgb(248, 242, 245),
                Rose = Color.FromArgb(190, 163, 199),
                Love = Color.FromArgb(235, 111, 146),
                Gold = Color.FromArgb(246, 193, 119),
                Pine = Color.FromArgb(49, 116, 143),
                Iris = Color.FromArgb(196, 167, 231),
                SurfaceStyle = "glass",
                IsSquare = false,
                IsLight = false,
                PresetSlug = "rose-pine-nebula",
                PresetDisplayName = "Rosé Pine Nebula"
            };
        }

        public static ControlCenterTheme Load(string homeDir)
        {
            ControlCenterTheme t = Default();
            if (string.IsNullOrWhiteSpace(homeDir))
                return t;

            JavaScriptSerializer ser = new JavaScriptSerializer();

            string osdThemePath = Path.Combine(homeDir, @".glzr\osd\theme.json");
            if (File.Exists(osdThemePath))
            {
                try
                {
                    IDictionary<string, object> map = ser.DeserializeObject(File.ReadAllText(osdThemePath, Encoding.UTF8)) as IDictionary<string, object>;
                    if (map != null)
                    {
                        t.Base = ParseHex(map, "base", t.Base);
                        t.Surface = ParseHex(map, "surface", t.Surface);
                        t.Overlay = ParseHex(map, "overlay", t.Overlay);
                        t.Muted = ParseHex(map, "muted", t.Muted);
                        t.Subtle = ParseHex(map, "subtle", t.Subtle);
                        t.Text = ParseHex(map, "text", t.Text);
                        t.Rose = ParseHex(map, "rose", t.Rose);
                        t.Love = ParseHex(map, "love", t.Love);
                        t.Gold = ParseHex(map, "gold", t.Gold);
                        t.Pine = ParseHex(map, "pine", t.Pine);
                        t.Iris = ParseHex(map, "iris", t.Iris);
                        object ss;
                        if (map.TryGetValue("surfaceStyle", out ss) && ss != null)
                        {
                            string s = ss.ToString().Trim().ToLowerInvariant();
                            if (s == "glass" || s == "solid")
                                t.SurfaceStyle = s;
                        }
                    }
                }
                catch { }
            }

            string cornersPath = Path.Combine(homeDir, @".config\colors\corners.local.json");
            if (File.Exists(cornersPath))
            {
                try
                {
                    IDictionary<string, object> map = ser.DeserializeObject(File.ReadAllText(cornersPath, Encoding.UTF8)) as IDictionary<string, object>;
                    object st;
                    if (map != null && map.TryGetValue("style", out st) && st != null)
                    {
                        t.IsSquare = string.Equals(st.ToString().Trim(), "square", StringComparison.OrdinalIgnoreCase);
                    }
                }
                catch { }
            }

            string localPalPath = Path.Combine(homeDir, @".config\colors\palette.local.json");
            if (File.Exists(localPalPath))
            {
                try
                {
                    IDictionary<string, object> map = ser.DeserializeObject(File.ReadAllText(localPalPath, Encoding.UTF8)) as IDictionary<string, object>;
                    if (map != null)
                    {
                        object presetObj;
                        if (map.TryGetValue("preset", out presetObj) && presetObj != null && !string.IsNullOrWhiteSpace(presetObj.ToString()))
                        {
                            t.PresetSlug = presetObj.ToString().Trim();
                            t.PresetDisplayName = FormatPresetSlug(t.PresetSlug);
                        }
                        object variantObj;
                        if (map.TryGetValue("variant", out variantObj) && variantObj != null)
                        {
                            t.IsLight = string.Equals(variantObj.ToString().Trim(), "light", StringComparison.OrdinalIgnoreCase);
                        }
                    }
                }
                catch { }
            }

            // Infer light mode from Base luminance if palette.local.json did not explicitly specify variant
            if (!t.IsLight && RelativeLuminance(t.Base) > 0.45)
                t.IsLight = true;

            return t;
        }

        public static string FormatPresetSlug(string slug)
        {
            if (string.IsNullOrWhiteSpace(slug))
                return "Theme";
            string[] parts = slug.Trim().Split(new[] { '-', '_' }, StringSplitOptions.RemoveEmptyEntries);
            for (int i = 0; i < parts.Length; i++)
            {
                string p = parts[i];
                if (p.Length > 0)
                    parts[i] = char.ToUpperInvariant(p[0]) + (p.Length > 1 ? p.Substring(1) : string.Empty);
            }
            return string.Join(" ", parts);
        }

        public static double RelativeLuminance(Color c)
        {
            double r = SrgbToLinear(c.R / 255.0);
            double g = SrgbToLinear(c.G / 255.0);
            double b = SrgbToLinear(c.B / 255.0);
            return 0.2126 * r + 0.7152 * g + 0.0722 * b;
        }

        private static double SrgbToLinear(double v)
        {
            return v <= 0.03928 ? (v / 12.92) : Math.Pow((v + 0.055) / 1.055, 2.4);
        }

        public Color ContrastOn(Color accent)
        {
            double lum = RelativeLuminance(accent);
            return lum > 0.34 ? Base : Text;
        }

        public static Color Blend(Color bg, Color fg, double alpha)
        {
            double a = alpha < 0.0 ? 0.0 : (alpha > 1.0 ? 1.0 : alpha);
            int r = (int)Math.Round(bg.R * (1.0 - a) + fg.R * a);
            int g = (int)Math.Round(bg.G * (1.0 - a) + fg.G * a);
            int b = (int)Math.Round(bg.B * (1.0 - a) + fg.B * a);
            return Color.FromArgb(255, ClampByte(r), ClampByte(g), ClampByte(b));
        }

        private static int ClampByte(int v)
        {
            if (v < 0) return 0;
            if (v > 255) return 255;
            return v;
        }

        private static Color ParseHex(IDictionary<string, object> map, string key, Color fallback)
        {
            object v;
            if (!map.TryGetValue(key, out v) || v == null)
                return fallback;
            string s = v.ToString().Trim().TrimStart('#');
            if (s.Length != 6)
                return fallback;
            try
            {
                int r = Convert.ToInt32(s.Substring(0, 2), 16);
                int g = Convert.ToInt32(s.Substring(2, 2), 16);
                int b = Convert.ToInt32(s.Substring(4, 2), 16);
                return Color.FromArgb(r, g, b);
            }
            catch
            {
                return fallback;
            }
        }
    }
}
