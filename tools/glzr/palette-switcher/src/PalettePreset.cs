using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace GlazePaletteSwitcher
{
    public sealed class WallpaperBinding
    {
        public string Profile { get; set; }
        public string Playlist { get; set; }
        public string File { get; set; }
        public string Preview { get; set; }
        public Dictionary<string, string> Monitors { get; private set; }

        public WallpaperBinding()
        {
            Monitors = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        }

        public bool HasBinding
        {
            get
            {
                return !string.IsNullOrWhiteSpace(Profile)
                    || !string.IsNullOrWhiteSpace(Playlist)
                    || !string.IsNullOrWhiteSpace(File)
                    || (Monitors != null && Monitors.Count > 0);
            }
        }

        public string SummaryLabel()
        {
            if (!string.IsNullOrWhiteSpace(Profile))
                return "WE Profile: " + Profile;
            if (!string.IsNullOrWhiteSpace(Playlist))
                return "WE Playlist: " + Playlist;
            if (Monitors != null && Monitors.Count > 0)
            {
                List<string> keys = new List<string>(Monitors.Keys);
                keys.Sort(CompareMonitorKeys);
                return "WE Monitores: " + string.Join(", ", keys.ToArray());
            }
            if (!string.IsNullOrWhiteSpace(File))
            {
                string f = File.Trim();
                if (Regex.IsMatch(f, "^\\d+$"))
                    return "WE Workshop #" + f;
                return "WE Arquivo: " + Path.GetFileName(f);
            }
            return "Sem wallpaper vinculado";
        }

        internal static int CompareMonitorKeys(string a, string b)
        {
            int ia, ib;
            bool pa = int.TryParse(a, out ia);
            bool pb = int.TryParse(b, out ib);
            if (pa && pb) return ia.CompareTo(ib);
            if (pa) return -1;
            if (pb) return 1;
            return string.Compare(a, b, StringComparison.OrdinalIgnoreCase);
        }
    }

    public sealed class PalettePreset
    {
        public string Id { get; set; }
        public string Name { get; set; }
        public string Description { get; set; }
        public string FilePath { get; set; }
        public PalettePreset Dawn { get; set; }
        public bool IsActive { get; set; }

        public string BackgroundHex { get; set; }
        public string SurfaceHex { get; set; }
        public string OverlayHex { get; set; }
        public string MutedHex { get; set; }
        public string SubtleHex { get; set; }
        public string TextHex { get; set; }

        public string LoveHex { get; set; }
        public string GoldHex { get; set; }
        public string RoseHex { get; set; }
        public string PineHex { get; set; }
        public string FoamHex { get; set; }
        public string IrisHex { get; set; }

        public string RoseDarkHex { get; set; }
        public string IrisDarkHex { get; set; }
        public string ChromeStyle { get; set; }
        public string BorderActiveStartHex { get; set; }
        public string BorderActiveEndHex { get; set; }
        public string BorderInactiveHex { get; set; }

        public Color Background { get { return ParseColor(BackgroundHex, "#1d2021"); } }
        public Color Surface { get { return ParseColor(SurfaceHex, "#282828"); } }
        public Color Overlay { get { return ParseColor(OverlayHex, "#3c3836"); } }
        public Color Muted { get { return ParseColor(MutedHex, "#928374"); } }
        public Color Subtle { get { return ParseColor(SubtleHex, "#bdae93"); } }
        public Color Text { get { return ParseColor(TextHex, "#ebdbb2"); } }

        public Color Love { get { return ParseColor(LoveHex, "#fb4934"); } }
        public Color Gold { get { return ParseColor(GoldHex, "#fabd2f"); } }
        public Color Rose { get { return ParseColor(RoseHex, "#fe8019"); } }
        public Color Pine { get { return ParseColor(PineHex, "#b8bb26"); } }
        public Color Foam { get { return ParseColor(FoamHex, "#83a598"); } }
        public Color Iris { get { return ParseColor(IrisHex, "#d3869b"); } }
        public Color RoseDark { get { return ParseColor(RoseDarkHex, "#733401"); } }
        public Color IrisDark { get { return ParseColor(IrisDarkHex, "#672638"); } }
        public Color BorderActiveStart { get { return ParseColor(BorderActiveStartHex, RoseHex ?? "#fe8019"); } }
        public Color BorderActiveEnd { get { return ParseColor(BorderActiveEndHex, (string.Equals(ChromeStyle, "mono", StringComparison.OrdinalIgnoreCase) ? RoseHex : IrisHex) ?? "#d3869b"); } }
        public Color BorderInactive { get { return ParseColor(BorderInactiveHex, OverlayHex ?? "#665c54"); } }

        public WallpaperBinding Wallpaper { get; set; }

        public PalettePreset()
        {
            Wallpaper = new WallpaperBinding();
        }

        public string CoreSignature()
        {
            return string.Join("|", new[]
            {
                BackgroundHex ?? "", SurfaceHex ?? "", OverlayHex ?? "",
                MutedHex ?? "", SubtleHex ?? "", TextHex ?? "",
                LoveHex ?? "", GoldHex ?? "", RoseHex ?? "",
                PineHex ?? "", FoamHex ?? "", IrisHex ?? ""
            }).ToLowerInvariant();
        }

        public Color[] AccentSwatches()
        {
            return new[] { Love, Gold, Rose, Pine, Foam, Iris };
        }

        private static Color ParseColor(string hex, string fallback)
        {
            try
            {
                if (!string.IsNullOrWhiteSpace(hex) && PaletteColorMath.IsHex6(hex))
                    return ColorTranslator.FromHtml(hex);
            }
            catch
            {
            }
            return ColorTranslator.FromHtml(fallback);
        }
    }

    public static class PaletteColorMath
    {
        private static readonly Regex HexRe = new Regex("^#[0-9a-fA-F]{6}$", RegexOptions.Compiled);

        public static bool IsHex6(string value)
        {
            return !string.IsNullOrEmpty(value) && HexRe.IsMatch(value.Trim());
        }

        public static string ShiftLightness(string hex, double delta)
        {
            if (!IsHex6(hex))
                return "#000000";

            int rInt = int.Parse(hex.Substring(1, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            int gInt = int.Parse(hex.Substring(3, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            int bInt = int.Parse(hex.Substring(5, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);

            double r = rInt / 255.0;
            double g = gInt / 255.0;
            double b = bInt / 255.0;

            double maxc = Math.Max(r, Math.Max(g, b));
            double minc = Math.Min(r, Math.Min(g, b));
            double l = (minc + maxc) / 2.0;
            double h = 0.0;
            double s = 0.0;

            if (minc != maxc)
            {
                double diff = maxc - minc;
                s = l <= 0.5 ? diff / (maxc + minc) : diff / (2.0 - maxc - minc);
                double rc = (maxc - r) / diff;
                double gc = (maxc - g) / diff;
                double bc = (maxc - b) / diff;
                if (r == maxc)
                    h = bc - gc;
                else if (g == maxc)
                    h = 2.0 + rc - bc;
                else
                    h = 4.0 + gc - rc;
                h = Mod1(h / 6.0);
            }

            l = Math.Max(0.05, Math.Min(0.95, l + delta));

            double nr, ng, nb;
            if (s == 0.0)
            {
                nr = l;
                ng = l;
                nb = l;
            }
            else
            {
                double m2 = l <= 0.5 ? l * (1.0 + s) : l + s - (l * s);
                double m1 = 2.0 * l - m2;
                nr = HlsValue(m1, m2, h + (1.0 / 3.0));
                ng = HlsValue(m1, m2, h);
                nb = HlsValue(m1, m2, h - (1.0 / 3.0));
            }

            int orv = ClampByte((int)Math.Floor(nr * 255.0 + 0.5));
            int ogv = ClampByte((int)Math.Floor(ng * 255.0 + 0.5));
            int obv = ClampByte((int)Math.Floor(nb * 255.0 + 0.5));
            return string.Format(CultureInfo.InvariantCulture, "#{0:x2}{1:x2}{2:x2}", orv, ogv, obv);
        }

        private static double HlsValue(double m1, double m2, double hue)
        {
            hue = Mod1(hue);
            if (hue < 1.0 / 6.0)
                return m1 + (m2 - m1) * hue * 6.0;
            if (hue < 0.5)
                return m2;
            if (hue < 2.0 / 3.0)
                return m1 + (m2 - m1) * ((2.0 / 3.0) - hue) * 6.0;
            return m1;
        }

        private static double Mod1(double x)
        {
            double r = x % 1.0;
            return r < 0.0 ? r + 1.0 : r;
        }

        private static int ClampByte(int v)
        {
            if (v < 0) return 0;
            if (v > 255) return 255;
            return v;
        }
    }

    public static class PaletteCatalogLoader
    {
        public static IList<PalettePreset> LoadCatalog(string repoRoot, string localOverridesPath, string localPaletteStatePath = null)
        {
            List<PalettePreset> result = new List<PalettePreset>();
            if (string.IsNullOrWhiteSpace(repoRoot))
                return result;

            string homeColors = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".config", "colors");
            string colorsDir = Path.Combine(repoRoot, "home", "dot_config", "colors");
            string palettesDir = Path.Combine(colorsDir, "palettes");
            string repoActiveYamlPath = Path.Combine(colorsDir, "palette.yaml");
            string homeActiveYamlPath = Path.Combine(homeColors, "palette.yaml");

            if (!Directory.Exists(palettesDir))
            {
                palettesDir = Path.Combine(homeColors, "palettes");
            }

            if (!Directory.Exists(palettesDir))
                return result;

            string statePath = string.IsNullOrWhiteSpace(localPaletteStatePath)
                ? Path.Combine(homeColors, "palette.local.json")
                : localPaletteStatePath;
            string localActiveId = LoadLocalActivePresetId(statePath);

            Dictionary<string, WallpaperBinding> overrides = LoadLocalWallpaperOverrides(localOverridesPath);

            string[] files = Directory.GetFiles(palettesDir, "*.yaml");
            if (localActiveId == "wallpaper-dynamic")
            {
                string dynamicPath = Path.Combine(Path.GetDirectoryName(statePath), "palettes", "wallpaper-dynamic.yaml");
                if (File.Exists(dynamicPath) && Array.IndexOf(files, dynamicPath) < 0)
                    files = new List<string>(files) { dynamicPath }.ToArray();
            }
            Array.Sort(files, StringComparer.OrdinalIgnoreCase);

            bool matchedByLocalId = false;
            for (int i = 0; i < files.Length; i++)
            {
                try
                {
                    PalettePreset preset = ParsePresetFile(files[i]);
                    if (preset == null)
                        continue;

                    if (localActiveId != null && string.Equals(preset.Id, localActiveId, StringComparison.OrdinalIgnoreCase))
                    {
                        preset.IsActive = true;
                        matchedByLocalId = true;
                    }

                    WallpaperBinding ov;
                    if (overrides.TryGetValue(preset.Id, out ov))
                        preset.Wallpaper = ov;

                    result.Add(preset);
                }
                catch
                {
                    // Skip broken preset YAML without crashing the modal
                }
            }

            if (!matchedByLocalId)
            {
                string activeSig = TryReadActiveSignature(homeActiveYamlPath)
                    ?? TryReadActiveSignature(repoActiveYamlPath);
                if (activeSig != null)
                {
                    for (int i = 0; i < result.Count; i++)
                    {
                        if (string.Equals(result[i].CoreSignature(), activeSig, StringComparison.OrdinalIgnoreCase))
                        {
                            result[i].IsActive = true;
                            break;
                        }
                    }
                }
            }

            return result;
        }

        private static string TryReadActiveSignature(string yamlPath)
        {
            if (string.IsNullOrWhiteSpace(yamlPath) || !File.Exists(yamlPath))
                return null;
            try
            {
                PalettePreset p = ParsePresetFile(yamlPath);
                return p != null ? p.CoreSignature() : null;
            }
            catch
            {
                return null;
            }
        }

        private static string LoadLocalActivePresetId(string path)
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
                return null;
            try
            {
                string json = File.ReadAllText(path, Encoding.UTF8);
                JavaScriptSerializer ser = new JavaScriptSerializer();
                Dictionary<string, object> root = ser.Deserialize<Dictionary<string, object>>(json);
                string preset = CleanOpt(GetString(root, "preset"));
                if (preset == null)
                    return null;
                if (preset.EndsWith(".yaml", StringComparison.OrdinalIgnoreCase))
                    preset = preset.Substring(0, preset.Length - 5);
                return string.IsNullOrWhiteSpace(preset) ? null : preset;
            }
            catch
            {
                // Corrupt palette.local.json must never crash the switcher
                return null;
            }
        }

        public static PalettePreset ParsePresetFile(string path)
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
                return null;

            string text = File.ReadAllText(path, Encoding.UTF8);
            Dictionary<string, object> root = ParseMinimalYaml(text);

            PalettePreset preset = ParseColors(path, root, false);
            if (preset != null) preset.Dawn = ParseColors(path, root, true);
            return preset;
        }

        private static PalettePreset ParseColors(string path, Dictionary<string, object> root, bool light)
        {
            Dictionary<string, object> baseSec = GetMap(root, light ? "dawn" : "base");
            Dictionary<string, object> accentSec = light ? baseSec : GetMap(root, "accent");
            if (baseSec == null || accentSec == null)
                return null;

            string bg = ExtractHex(baseSec, "background");
            string surface = ExtractHex(baseSec, "surface");
            string overlay = ExtractHex(baseSec, "overlay");
            string muted = ExtractHex(baseSec, "muted");
            string subtle = ExtractHex(baseSec, "subtle");
            string fg = ExtractHex(baseSec, "text");

            string love = ExtractHex(accentSec, "love");
            string gold = ExtractHex(accentSec, "gold");
            string rose = ExtractHex(accentSec, "rose");
            string pine = ExtractHex(accentSec, "pine");
            string foam = ExtractHex(accentSec, "foam");
            string iris = light ? ExtractHex(accentSec, "iris_text") ?? ExtractHex(accentSec, "iris_border") ?? ExtractHex(accentSec, "iris")
                : ExtractHex(accentSec, "iris");

            if (bg == null || surface == null || overlay == null || muted == null || subtle == null || fg == null
                || love == null || gold == null || rose == null || pine == null || foam == null || iris == null)
            {
                return null;
            }

            string mode = (GetString(root, "derived_mode") ?? "explicit").Trim().ToLowerInvariant();
            string chromeStyle = (GetString(root, "chrome_style") ?? "gradient").Trim().ToLowerInvariant();
            bool isMono = string.Equals(chromeStyle, "mono", StringComparison.OrdinalIgnoreCase);
            Dictionary<string, object> derivedSec = GetMap(root, "derived");
            Dictionary<string, object> extraSec = light ? null : GetMap(root, "extra");

            string roseDark = ResolveDerived(mode, derivedSec, "rose_dark", PaletteColorMath.ShiftLightness(rose, -0.32));
            string irisDark = ResolveDerived(mode, derivedSec, "iris_dark", PaletteColorMath.ShiftLightness(iris, -0.40));
            string borderActiveStart = ExtractHex(extraSec, "border_active_start") ?? rose;
            string borderActiveEnd = ExtractHex(extraSec, "border_active_end") ?? (isMono ? rose : iris);
            string borderInactive = ExtractHex(extraSec, "border_inactive") ?? overlay;

            string stem = Path.GetFileNameWithoutExtension(path);
            Dictionary<string, object> metaSec = GetMap(root, "meta");
            string displayName = GetString(metaSec, "name");
            if (string.IsNullOrWhiteSpace(displayName))
                displayName = HumanizeStem(stem);
            string desc = GetString(metaSec, "description") ?? string.Empty;

            WallpaperBinding wp = ParseWallpaperMap(GetMap(root, "wallpaper"));

            return new PalettePreset
            {
                Id = stem,
                Name = displayName,
                Description = desc,
                FilePath = path,
                BackgroundHex = bg,
                SurfaceHex = surface,
                OverlayHex = overlay,
                MutedHex = muted,
                SubtleHex = subtle,
                TextHex = fg,
                LoveHex = love,
                GoldHex = gold,
                RoseHex = rose,
                PineHex = pine,
                FoamHex = foam,
                IrisHex = iris,
                RoseDarkHex = roseDark,
                IrisDarkHex = irisDark,
                ChromeStyle = isMono ? "mono" : "gradient",
                BorderActiveStartHex = borderActiveStart,
                BorderActiveEndHex = borderActiveEnd,
                BorderInactiveHex = borderInactive,
                Wallpaper = wp
            };
        }

        private static string ResolveDerived(string mode, Dictionary<string, object> derivedSec, string token, string autoVal)
        {
            if (mode == "auto" || derivedSec == null)
                return autoVal;
            string explicitHex = ExtractHex(derivedSec, token);
            return explicitHex ?? autoVal;
        }

        private static string ExtractHex(Dictionary<string, object> section, string token)
        {
            Dictionary<string, object> entry = GetMap(section, token);
            if (entry == null)
                return null;
            string h = GetString(entry, "hex");
            if (string.IsNullOrWhiteSpace(h))
                return null;
            h = h.Trim();
            if (string.Equals(h, "auto", StringComparison.OrdinalIgnoreCase))
                return null;
            return PaletteColorMath.IsHex6(h) ? h.ToLowerInvariant() : null;
        }

        private static WallpaperBinding ParseWallpaperMap(Dictionary<string, object> map)
        {
            WallpaperBinding wp = new WallpaperBinding();
            if (map == null)
                return wp;
            wp.Profile = CleanOpt(GetString(map, "profile"));
            wp.Playlist = CleanOpt(GetString(map, "playlist"));
            wp.File = CleanOpt(GetString(map, "file"));
            wp.Preview = CleanOpt(GetString(map, "preview"));

            Dictionary<string, object> mons = GetMap(map, "monitors");
            if (mons != null)
            {
                foreach (KeyValuePair<string, object> kv in mons)
                {
                    string k = kv.Key != null ? kv.Key.Trim() : "";
                    string v = kv.Value != null ? CleanOpt(kv.Value.ToString()) : null;
                    if (!string.IsNullOrEmpty(k) && v != null)
                        wp.Monitors[k] = v;
                }
            }
            return wp;
        }

        private static Dictionary<string, WallpaperBinding> LoadLocalWallpaperOverrides(string path)
        {
            Dictionary<string, WallpaperBinding> map = new Dictionary<string, WallpaperBinding>(StringComparer.OrdinalIgnoreCase);
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
                return map;

            try
            {
                string json = File.ReadAllText(path, Encoding.UTF8);
                JavaScriptSerializer ser = new JavaScriptSerializer();
                Dictionary<string, object> root = ser.Deserialize<Dictionary<string, object>>(json);
                if (root == null)
                    return map;

                foreach (KeyValuePair<string, object> kv in root)
                {
                    Dictionary<string, object> entry = kv.Value as Dictionary<string, object>;
                    if (entry != null)
                        map[kv.Key] = ParseWallpaperMap(entry);
                }
            }
            catch
            {
                // Corrupt local override JSON must never crash the switcher
            }
            return map;
        }

        private static string HumanizeStem(string stem)
        {
            string[] parts = stem.Split(new[] { '-', '_', '.' }, StringSplitOptions.RemoveEmptyEntries);
            for (int i = 0; i < parts.Length; i++)
            {
                if (parts[i].Length > 0)
                    parts[i] = char.ToUpperInvariant(parts[i][0]) + parts[i].Substring(1);
            }
            return string.Join(" ", parts);
        }

        private static string CleanOpt(string s)
        {
            if (string.IsNullOrWhiteSpace(s))
                return null;
            return s.Trim();
        }

        private static Dictionary<string, object> GetMap(Dictionary<string, object> map, string key)
        {
            object raw;
            if (map == null || !map.TryGetValue(key, out raw))
                return null;
            return raw as Dictionary<string, object>;
        }

        private static string GetString(Dictionary<string, object> map, string key)
        {
            object raw;
            if (map == null || !map.TryGetValue(key, out raw) || raw == null)
                return null;
            return raw as string ?? raw.ToString();
        }

        private sealed class StackEntry
        {
            public int Indent;
            public Dictionary<string, object> Map;
        }

        internal static Dictionary<string, object> ParseMinimalYaml(string text)
        {
            Dictionary<string, object> root = new Dictionary<string, object>(StringComparer.OrdinalIgnoreCase);
            List<StackEntry> stack = new List<StackEntry>();
            stack.Add(new StackEntry { Indent = -1, Map = root });

            string[] lines = text.Replace("\r\n", "\n").Split('\n');
            for (int i = 0; i < lines.Length; i++)
            {
                string line = StripComment(lines[i]).TrimEnd();
                if (string.IsNullOrWhiteSpace(line))
                    continue;

                int indent = 0;
                while (indent < line.Length && line[indent] == ' ')
                    indent++;

                string trimmed = line.Substring(indent);
                int colon = trimmed.IndexOf(':');
                if (colon <= 0)
                    continue;

                string key = Unquote(trimmed.Substring(0, colon).Trim());
                string val = trimmed.Substring(colon + 1).Trim();

                while (stack.Count > 1 && indent <= stack[stack.Count - 1].Indent)
                    stack.RemoveAt(stack.Count - 1);

                Dictionary<string, object> parent = stack[stack.Count - 1].Map;
                if (val.Length == 0)
                {
                    Dictionary<string, object> child = new Dictionary<string, object>(StringComparer.OrdinalIgnoreCase);
                    parent[key] = child;
                    stack.Add(new StackEntry { Indent = indent, Map = child });
                }
                else if (val.StartsWith("{") && val.EndsWith("}"))
                {
                    parent[key] = ParseInlineMap(val);
                }
                else
                {
                    parent[key] = Unquote(val);
                }
            }
            return root;
        }

        private static Dictionary<string, object> ParseInlineMap(string raw)
        {
            Dictionary<string, object> map = new Dictionary<string, object>(StringComparer.OrdinalIgnoreCase);
            string inner = raw.Substring(1, raw.Length - 2);
            List<string> parts = SplitTop(inner, ',');
            for (int i = 0; i < parts.Count; i++)
            {
                string p = parts[i].Trim();
                if (p.Length == 0) continue;
                int colon = p.IndexOf(':');
                if (colon <= 0) continue;
                string k = Unquote(p.Substring(0, colon).Trim());
                string v = Unquote(p.Substring(colon + 1).Trim());
                map[k] = v;
            }
            return map;
        }

        private static List<string> SplitTop(string text, char sep)
        {
            List<string> list = new List<string>();
            StringBuilder buf = new StringBuilder();
            char quote = '\0';
            for (int i = 0; i < text.Length; i++)
            {
                char ch = text[i];
                if (quote != '\0')
                {
                    buf.Append(ch);
                    if (ch == quote) quote = '\0';
                }
                else if (ch == '"' || ch == '\'')
                {
                    quote = ch;
                    buf.Append(ch);
                }
                else if (ch == sep)
                {
                    list.Add(buf.ToString());
                    buf.Length = 0;
                }
                else
                {
                    buf.Append(ch);
                }
            }
            list.Add(buf.ToString());
            return list;
        }

        private static string StripComment(string line)
        {
            char quote = '\0';
            for (int i = 0; i < line.Length; i++)
            {
                char ch = line[i];
                if (quote != '\0')
                {
                    if (ch == quote) quote = '\0';
                }
                else if (ch == '"' || ch == '\'')
                {
                    quote = ch;
                }
                else if (ch == '#' && (i == 0 || line[i - 1] == ' ' || line[i - 1] == '\t'))
                {
                    return line.Substring(0, i);
                }
            }
            return line;
        }

        private static string Unquote(string s)
        {
            if (s.Length >= 2 && ((s[0] == '"' && s[s.Length - 1] == '"') || (s[0] == '\'' && s[s.Length - 1] == '\'')))
                return s.Substring(1, s.Length - 2);
            return s;
        }
    }
}
