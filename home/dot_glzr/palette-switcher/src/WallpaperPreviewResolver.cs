using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using Microsoft.Win32;

namespace GlazePaletteSwitcher
{
    public static class WallpaperPreviewResolver
    {
        private static readonly Regex DigitsOnly = new Regex("^\\d+$", RegexOptions.Compiled);
        private static readonly string[] ImageExtensions = { ".jpg", ".jpeg", ".png", ".bmp", ".gif" };

        public static string DefaultWorkshopDir()
        {
            List<string> libs = FindSteamLibraries();
            for (int i = 0; i < libs.Count; i++)
            {
                string cand = Path.Combine(libs[i], "steamapps", "workshop", "content", "431960");
                if (Directory.Exists(cand))
                    return cand;
            }
            return @"C:\Program Files (x86)\Steam\steamapps\workshop\content\431960";
        }

        public static string DefaultWallpaperEngineConfigPath()
        {
            List<string> libs = FindSteamLibraries();
            for (int i = 0; i < libs.Count; i++)
            {
                string cand = Path.Combine(libs[i], "steamapps", "common", "wallpaper_engine", "config.json");
                if (File.Exists(cand))
                    return cand;
            }
            return @"C:\Program Files (x86)\Steam\steamapps\common\wallpaper_engine\config.json";
        }

        public static string ResolvePreviewPath(WallpaperBinding binding, string workshopDir, string weConfigPath)
        {
            if (binding == null)
                return null;

            // 1. Explicit preview path
            string p = TryExistingImage(binding.Preview);
            if (p != null)
                return p;

            // 2. Profile lookup in Wallpaper Engine config.json
            if (!string.IsNullOrWhiteSpace(binding.Profile))
            {
                string profTarget = FindProfileWallpaperFile(binding.Profile, weConfigPath);
                string resolved = ResolveTargetToPreview(profTarget, workshopDir);
                if (resolved != null)
                    return resolved;
            }

            // 3. Monitors (prefer monitor "0", then sorted order)
            if (binding.Monitors != null && binding.Monitors.Count > 0)
            {
                List<string> keys = new List<string>(binding.Monitors.Keys);
                keys.Sort(WallpaperBinding.CompareMonitorKeys);
                for (int i = 0; i < keys.Count; i++)
                {
                    string resolved = ResolveTargetToPreview(binding.Monitors[keys[i]], workshopDir);
                    if (resolved != null)
                        return resolved;
                }
            }

            // 4. Single file / Workshop ID
            if (!string.IsNullOrWhiteSpace(binding.File))
            {
                string resolved = ResolveTargetToPreview(binding.File, workshopDir);
                if (resolved != null)
                    return resolved;
            }

            return null;
        }

        private static string ResolveTargetToPreview(string rawTarget, string workshopDir)
        {
            if (string.IsNullOrWhiteSpace(rawTarget))
                return null;

            string target = rawTarget.Trim().Replace('/', Path.DirectorySeparatorChar);

            // Numeric Workshop ID
            if (DigitsOnly.IsMatch(target) && !string.IsNullOrWhiteSpace(workshopDir))
            {
                string projPath = Path.Combine(Path.Combine(workshopDir, target), "project.json");
                return ResolveProjectJsonPreview(projPath);
            }

            // Direct project.json path
            if (target.EndsWith("project.json", StringComparison.OrdinalIgnoreCase))
                return ResolveProjectJsonPreview(target);

            // Directory containing project.json
            if (Directory.Exists(target))
            {
                string projPath = Path.Combine(target, "project.json");
                if (File.Exists(projPath))
                    return ResolveProjectJsonPreview(projPath);
            }

            // Local image file
            return TryExistingImage(target);
        }

        private static string ResolveProjectJsonPreview(string projectJsonPath)
        {
            if (string.IsNullOrWhiteSpace(projectJsonPath) || !File.Exists(projectJsonPath))
                return null;

            try
            {
                string dir = Path.GetDirectoryName(projectJsonPath);
                if (string.IsNullOrEmpty(dir))
                    return null;

                string json = File.ReadAllText(projectJsonPath, Encoding.UTF8);
                JavaScriptSerializer ser = new JavaScriptSerializer();
                Dictionary<string, object> map = ser.Deserialize<Dictionary<string, object>>(json);
                if (map != null && map.ContainsKey("preview") && map["preview"] is string)
                {
                    string rel = ((string)map["preview"]).Trim();
                    if (!string.IsNullOrEmpty(rel))
                    {
                        string cand = Path.Combine(dir, rel);
                        if (File.Exists(cand))
                            return cand;
                    }
                }

                // Fallback to standard preview.jpg / preview.gif / preview.png
                string[] fallbacks = { "preview.jpg", "preview.png", "preview.gif" };
                for (int i = 0; i < fallbacks.Length; i++)
                {
                    string cand = Path.Combine(dir, fallbacks[i]);
                    if (File.Exists(cand))
                        return cand;
                }
            }
            catch
            {
            }
            return null;
        }

        private static string FindProfileWallpaperFile(string profileName, string weConfigPath)
        {
            if (string.IsNullOrWhiteSpace(profileName) || string.IsNullOrWhiteSpace(weConfigPath) || !File.Exists(weConfigPath))
                return null;

            try
            {
                string json = File.ReadAllText(weConfigPath, Encoding.UTF8);
                JavaScriptSerializer ser = new JavaScriptSerializer();
                ser.MaxJsonLength = 32 * 1024 * 1024;
                Dictionary<string, object> root = ser.Deserialize<Dictionary<string, object>>(json);
                if (root == null)
                    return null;

                foreach (KeyValuePair<string, object> userKv in root)
                {
                    Dictionary<string, object> userMap = userKv.Value as Dictionary<string, object>;
                    if (userMap == null) continue;
                    Dictionary<string, object> gen = GetMap(userMap, "general");
                    if (gen == null) continue;

                    ArrayList profiles = GetList(gen, "profiles");
                    if (profiles == null) continue;

                    for (int i = 0; i < profiles.Count; i++)
                    {
                        Dictionary<string, object> prof = profiles[i] as Dictionary<string, object>;
                        if (prof == null) continue;
                        string name = GetString(prof, "name");
                        if (!string.Equals(name, profileName, StringComparison.OrdinalIgnoreCase))
                            continue;

                        Dictionary<string, object> selected = GetMap(prof, "selectedwallpapers");
                        if (selected == null)
                        {
                            Dictionary<string, object> wc = GetMap(prof, "wallpaperconfig");
                            selected = GetMap(wc, "selectedwallpapers");
                        }
                        if (selected == null) continue;

                        // Prefer Monitor0, otherwise first entry with a "file" field
                        Dictionary<string, object> mon0 = GetMap(selected, "Monitor0");
                        string f0 = GetString(mon0, "file");
                        if (!string.IsNullOrWhiteSpace(f0))
                            return f0;

                        foreach (KeyValuePair<string, object> mkv in selected)
                        {
                            Dictionary<string, object> mon = mkv.Value as Dictionary<string, object>;
                            string f = GetString(mon, "file");
                            if (!string.IsNullOrWhiteSpace(f))
                                return f;
                        }
                    }
                }
            }
            catch
            {
            }
            return null;
        }

        private static string TryExistingImage(string rawPath)
        {
            if (string.IsNullOrWhiteSpace(rawPath))
                return null;
            string norm = rawPath.Trim().Replace('/', Path.DirectorySeparatorChar);
            if (!File.Exists(norm))
                return null;
            string ext = Path.GetExtension(norm);
            for (int i = 0; i < ImageExtensions.Length; i++)
            {
                if (string.Equals(ext, ImageExtensions[i], StringComparison.OrdinalIgnoreCase))
                    return norm;
            }
            return null;
        }

        private static List<string> FindSteamLibraries()
        {
            List<string> libs = new List<string>();
            string def = @"C:\Program Files (x86)\Steam";
            if (Directory.Exists(def))
                libs.Add(def);

            try
            {
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey(@"Software\Valve\Steam"))
                {
                    if (key != null)
                    {
                        string steamPath = key.GetValue("SteamPath") as string;
                        if (!string.IsNullOrEmpty(steamPath))
                        {
                            string norm = steamPath.Replace('/', '\\');
                            if (Directory.Exists(norm) && !ContainsIgnoreCase(libs, norm))
                                libs.Add(norm);

                            string vdf = Path.Combine(norm, "steamapps", "libraryfolders.vdf");
                            if (File.Exists(vdf))
                            {
                                Regex rx = new Regex("\"path\"\\s+\"([^\"]+)\"", RegexOptions.IgnoreCase);
                                string[] lines = File.ReadAllLines(vdf, Encoding.UTF8);
                                for (int i = 0; i < lines.Length; i++)
                                {
                                    Match m = rx.Match(lines[i]);
                                    if (m.Success)
                                    {
                                        string p = m.Groups[1].Value.Replace("\\\\", "\\");
                                        if (Directory.Exists(p) && !ContainsIgnoreCase(libs, p))
                                            libs.Add(p);
                                    }
                                }
                            }
                        }
                    }
                }
            }
            catch
            {
            }

            return libs;
        }

        private static bool ContainsIgnoreCase(List<string> list, string item)
        {
            for (int i = 0; i < list.Count; i++)
            {
                if (string.Equals(list[i], item, StringComparison.OrdinalIgnoreCase))
                    return true;
            }
            return false;
        }

        private static Dictionary<string, object> GetMap(Dictionary<string, object> map, string key)
        {
            object raw;
            if (map == null || !map.TryGetValue(key, out raw))
                return null;
            return raw as Dictionary<string, object>;
        }

        private static ArrayList GetList(Dictionary<string, object> map, string key)
        {
            object raw;
            if (map == null || !map.TryGetValue(key, out raw))
                return null;
            return raw as ArrayList;
        }

        private static string GetString(Dictionary<string, object> map, string key)
        {
            object raw;
            if (map == null || !map.TryGetValue(key, out raw) || raw == null)
                return null;
            return raw as string;
        }
    }
}
