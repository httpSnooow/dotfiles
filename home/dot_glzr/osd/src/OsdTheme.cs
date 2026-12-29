using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Web.Script.Serialization;

namespace GlazeOsd
{
    public sealed class OsdTheme
    {
        public string BaseHex { get; private set; }
        public string SurfaceHex { get; private set; }
        public string OverlayHex { get; private set; }
        public string MutedHex { get; private set; }
        public string SubtleHex { get; private set; }
        public string TextHex { get; private set; }
        public string RoseHex { get; private set; }
        public string LoveHex { get; private set; }
        public string GoldHex { get; private set; }
        public string PineHex { get; private set; }
        public string IrisHex { get; private set; }
        public string SurfaceStyle { get; private set; }

        public Color Base { get; private set; }
        public Color Surface { get; private set; }
        public Color Overlay { get; private set; }
        public Color Muted { get; private set; }
        public Color Subtle { get; private set; }
        public Color Text { get; private set; }
        public Color Rose { get; private set; }
        public Color Love { get; private set; }
        public Color Gold { get; private set; }
        public Color Pine { get; private set; }
        public Color Iris { get; private set; }

        public bool IsSolid
        {
            get { return string.Equals(SurfaceStyle, "solid", StringComparison.OrdinalIgnoreCase); }
        }

        public static OsdTheme Default()
        {
            OsdTheme t = new OsdTheme();
            t.BaseHex = "#1d2021";
            t.SurfaceHex = "#282828";
            t.OverlayHex = "#3c3836";
            t.MutedHex = "#928374";
            t.SubtleHex = "#bdae93";
            t.TextHex = "#ebdbb2";
            t.RoseHex = "#fe8019";
            t.LoveHex = "#fb4934";
            t.GoldHex = "#fabd2f";
            t.PineHex = "#b8bb26";
            t.IrisHex = "#d3869b";
            t.SurfaceStyle = "glass";
            t.RefreshColors();
            return t;
        }

        public static OsdTheme LoadFromFile(string path)
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
                return Default();
            try
            {
                return LoadFromJson(File.ReadAllText(path));
            }
            catch
            {
                return Default();
            }
        }

        public static OsdTheme LoadFromJson(string json)
        {
            OsdTheme t = Default();
            if (string.IsNullOrWhiteSpace(json))
                return t;
            try
            {
                JavaScriptSerializer serializer = new JavaScriptSerializer();
                Dictionary<string, object> map = serializer.Deserialize<Dictionary<string, object>>(json);
                if (map == null)
                    return t;

                t.BaseHex = PickHex(map, "base", t.BaseHex);
                t.SurfaceHex = PickHex(map, "surface", t.SurfaceHex);
                t.OverlayHex = PickHex(map, "overlay", t.OverlayHex);
                t.MutedHex = PickHex(map, "muted", t.MutedHex);
                t.SubtleHex = PickHex(map, "subtle", t.SubtleHex);
                t.TextHex = PickHex(map, "text", t.TextHex);
                t.RoseHex = PickHex(map, "rose", t.RoseHex);
                t.LoveHex = PickHex(map, "love", t.LoveHex);
                t.GoldHex = PickHex(map, "gold", t.GoldHex);
                t.PineHex = PickHex(map, "pine", t.PineHex);
                t.IrisHex = PickHex(map, "iris", t.IrisHex);

                object styleRaw;
                if (map.TryGetValue("surfaceStyle", out styleRaw) && styleRaw is string)
                {
                    string s = ((string)styleRaw).Trim().ToLowerInvariant();
                    if (s == "glass" || s == "solid")
                        t.SurfaceStyle = s;
                }

                t.RefreshColors();
                return t;
            }
            catch
            {
                return Default();
            }
        }

        public static bool LoadIsSquareCorners(string cornersJsonPath)
        {
            if (string.IsNullOrWhiteSpace(cornersJsonPath) || !File.Exists(cornersJsonPath))
                return false;
            try
            {
                string json = File.ReadAllText(cornersJsonPath);
                JavaScriptSerializer serializer = new JavaScriptSerializer();
                Dictionary<string, object> map = serializer.Deserialize<Dictionary<string, object>>(json);
                if (map == null)
                    return false;
                object raw;
                if (map.TryGetValue("style", out raw) && raw is string)
                {
                    return string.Equals(((string)raw).Trim(), "square", StringComparison.OrdinalIgnoreCase);
                }
            }
            catch
            {
            }
            return false;
        }

        public static int ClampPercent(int value)
        {
            if (value < 0) return 0;
            if (value > 100) return 100;
            return value;
        }

        public static float ClampVolume(float value)
        {
            if (float.IsNaN(value) || value < 0f) return 0f;
            if (value > 1f) return 1f;
            return value;
        }

        public static float StepVolume(float current, float delta)
        {
            float next = ClampVolume(current + delta);
            return (float)(Math.Round(next * 100.0) / 100.0);
        }

        private void RefreshColors()
        {
            Base = ColorTranslator.FromHtml(BaseHex);
            Surface = ColorTranslator.FromHtml(SurfaceHex);
            Overlay = ColorTranslator.FromHtml(OverlayHex);
            Muted = ColorTranslator.FromHtml(MutedHex);
            Subtle = ColorTranslator.FromHtml(SubtleHex);
            Text = ColorTranslator.FromHtml(TextHex);
            Rose = ColorTranslator.FromHtml(RoseHex);
            Love = ColorTranslator.FromHtml(LoveHex);
            Gold = ColorTranslator.FromHtml(GoldHex);
            Pine = ColorTranslator.FromHtml(PineHex);
            Iris = ColorTranslator.FromHtml(IrisHex);
        }

        private static string PickHex(Dictionary<string, object> map, string key, string fallback)
        {
            object raw;
            if (!map.TryGetValue(key, out raw) || !(raw is string))
                return fallback;
            string s = ((string)raw).Trim();
            if (s.Length != 7 || s[0] != '#')
                return fallback;
            for (int i = 1; i < 7; i++)
            {
                char c = s[i];
                bool isHex = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
                if (!isHex)
                    return fallback;
            }
            return s.ToLowerInvariant();
        }
    }
}
