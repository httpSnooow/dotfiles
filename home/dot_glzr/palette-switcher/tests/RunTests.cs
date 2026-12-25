using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using GlazePaletteSwitcher;

namespace GlazePaletteSwitcher.Tests
{
    internal static class RunTests
    {
        private static int _passed;
        private static int _failed;

        private static void Run(string name, Action test)
        {
            try
            {
                test();
                _passed++;
                Console.WriteLine("PASS: " + name);
            }
            catch (Exception ex)
            {
                _failed++;
                Console.WriteLine("FAIL: " + name + " -> " + ex.Message);
            }
        }

        private static void AssertTrue(bool condition, string message)
        {
            if (!condition)
                throw new Exception(message);
        }

        private static void AssertFalse(bool condition, string message)
        {
            if (condition)
                throw new Exception(message);
        }

        private static void AssertNull(object actual, string label)
        {
            if (actual != null)
                throw new Exception(string.Format("{0}: expected <null>, actual <{1}>", label, actual));
        }

        private static void AssertEqual<T>(T expected, T actual, string label)
        {
            if (!object.Equals(expected, actual))
                throw new Exception(string.Format("{0}: expected <{1}>, actual <{2}>", label, expected, actual));
        }

        private static string FindRepoRoot()
        {
            string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            return Path.Combine(home, ".local", "share", "chezmoi");
        }

        private static void Test_ShiftLightness_MatchesPythonPaletteLib()
        {
            AssertEqual("#733401", PaletteColorMath.ShiftLightness("#fe8019", -0.32), "gruvbox rose_dark");
            AssertEqual("#672638", PaletteColorMath.ShiftLightness("#d3869b", -0.40), "gruvbox iris_dark");
            AssertEqual("#908caa", PaletteColorMath.ShiftLightness("#908caa", 0.0), "zero delta preserves hex");
        }

        private static void Test_LoadCatalog_LoadsRealRepoPresetsAndMarksActive()
        {
            string repo = FindRepoRoot();
            IList<PalettePreset> catalog = PaletteCatalogLoader.LoadCatalog(repo, null);
            AssertTrue(catalog.Count >= 3, "Expected at least 3 presets");

            int activeCount = 0;
            PalettePreset gruv = null;
            PalettePreset rose = null;
            for (int i = 0; i < catalog.Count; i++)
            {
                if (catalog[i].IsActive) activeCount++;
                if (catalog[i].Id == "gruvbox-dark") gruv = catalog[i];
                if (catalog[i].Id == "rose-pine-nebula") rose = catalog[i];
            }

            AssertEqual(1, activeCount, "Exactly one active preset");
            AssertTrue(gruv != null, "gruvbox-dark found");
            AssertEqual("Gruvbox Dark", gruv.Name, "gruvbox display name");
            AssertEqual("#1d2021", gruv.BackgroundHex, "gruvbox bg");
            AssertEqual("#fe8019", gruv.RoseHex, "gruvbox rose");
            AssertEqual("#733401", gruv.RoseDarkHex, "gruvbox auto rose_dark");
            AssertEqual("#672638", gruv.IrisDarkHex, "gruvbox auto iris_dark");

            AssertTrue(rose != null, "rose-pine-nebula found");
            AssertEqual("#6f4b7c", rose.RoseDarkHex, "rose-pine explicit rose_dark");
            AssertEqual("#5c2a98", rose.IrisDarkHex, "rose-pine explicit iris_dark");
        }

        private static void Test_LoadCatalog_AppliesLocalWallpaperOverrideAndSurvivesCorruptJson()
        {
            string repo = FindRepoRoot();
            string tmpDir = Path.Combine(Path.GetTempPath(), "ps-test-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tmpDir);
            try
            {
                string corruptPath = Path.Combine(tmpDir, "corrupt.json");
                File.WriteAllText(corruptPath, "{ invalid json !!!", Encoding.UTF8);
                IList<PalettePreset> c1 = PaletteCatalogLoader.LoadCatalog(repo, corruptPath);
                AssertTrue(c1.Count >= 3, "Corrupt override must not crash catalog load");

                string validPath = Path.Combine(tmpDir, "wallpapers.local.json");
                string unicodeImg = "C:/Users/forro/Downloads/\u3010\u54f2\u98ce\u58c1\u7eb8\u3011\u5c0f\u5c4b-\u6674\u7a7a-\u6d77\u6d0b.jpg";
                string json = "{\"gruvbox-dark\":{\"monitors\":{\"0\":\"" + unicodeImg + "\",\"1\":\"3575762846\"}}}";
                File.WriteAllText(validPath, json, Encoding.UTF8);

                IList<PalettePreset> c2 = PaletteCatalogLoader.LoadCatalog(repo, validPath);
                PalettePreset gruv = null;
                for (int i = 0; i < c2.Count; i++)
                {
                    if (c2[i].Id == "gruvbox-dark") gruv = c2[i];
                }
                AssertTrue(gruv != null, "gruvbox found");
                AssertTrue(gruv.Wallpaper.HasBinding, "gruvbox has wallpaper binding");
                AssertEqual(unicodeImg, gruv.Wallpaper.Monitors["0"], "unicode monitor 0 preserved");
                AssertEqual("3575762846", gruv.Wallpaper.Monitors["1"], "monitor 1 workshop id");
            }
            finally
            {
                try { Directory.Delete(tmpDir, true); } catch { }
            }
        }

        private static void Test_WallpaperPreviewResolver_HandlesExplicitLocalWorkshopAndProfile()
        {
            string tmpDir = Path.Combine(Path.GetTempPath(), "wp-res-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tmpDir);
            try
            {
                string explicitImg = Path.Combine(tmpDir, "explicit.png");
                string localImg = Path.Combine(tmpDir, "\u5c0f\u5c4b preview.jpg");
                File.WriteAllBytes(explicitImg, new byte[] { 1, 2, 3 });
                File.WriteAllBytes(localImg, new byte[] { 4, 5, 6 });

                string wsDir = Path.Combine(tmpDir, "workshop");
                string itemDir = Path.Combine(wsDir, "3575762846");
                Directory.CreateDirectory(itemDir);
                string wsPreview = Path.Combine(itemDir, "preview.jpg");
                File.WriteAllBytes(wsPreview, new byte[] { 7, 8, 9 });
                File.WriteAllText(Path.Combine(itemDir, "project.json"), "{\"title\":\"Ocean\",\"preview\":\"preview.jpg\"}", Encoding.UTF8);

                string weCfg = Path.Combine(tmpDir, "config.json");
                string projJsonEsc = Path.Combine(itemDir, "project.json").Replace("\\", "/");
                File.WriteAllText(
                    weCfg,
                    "{\"forro\":{\"general\":{\"profiles\":[{\"name\":\"my-theme\",\"selectedwallpapers\":{\"Monitor0\":{\"file\":\"" + projJsonEsc + "\"}}}]}}}",
                    Encoding.UTF8);

                // 1. Explicit preview takes priority
                WallpaperBinding b1 = new WallpaperBinding { Preview = explicitImg, File = localImg };
                AssertEqual(explicitImg, WallpaperPreviewResolver.ResolvePreviewPath(b1, wsDir, weCfg), "explicit preview");

                // 2. Local image path (with Unicode + spaces)
                WallpaperBinding b2 = new WallpaperBinding { File = localImg };
                AssertEqual(localImg, WallpaperPreviewResolver.ResolvePreviewPath(b2, wsDir, weCfg), "local image preview");

                // 3. Numeric Workshop ID resolves project.json preview
                WallpaperBinding b3 = new WallpaperBinding();
                b3.Monitors["0"] = "3575762846";
                AssertEqual(wsPreview, WallpaperPreviewResolver.ResolvePreviewPath(b3, wsDir, weCfg), "workshop preview");

                // 4. Profile resolves from Wallpaper Engine config.json
                WallpaperBinding b4 = new WallpaperBinding { Profile = "my-theme" };
                AssertEqual(wsPreview, WallpaperPreviewResolver.ResolvePreviewPath(b4, wsDir, weCfg), "profile preview");

                // 5. Missing target returns null without throwing
                WallpaperBinding b5 = new WallpaperBinding { File = Path.Combine(tmpDir, "missing.jpg") };
                AssertNull(WallpaperPreviewResolver.ResolvePreviewPath(b5, wsDir, weCfg), "missing returns null");
            }
            finally
            {
                try { Directory.Delete(tmpDir, true); } catch { }
            }
        }

        public static int Main(string[] args)
        {
            Run("Test_ShiftLightness_MatchesPythonPaletteLib", Test_ShiftLightness_MatchesPythonPaletteLib);
            Run("Test_LoadCatalog_LoadsRealRepoPresetsAndMarksActive", Test_LoadCatalog_LoadsRealRepoPresetsAndMarksActive);
            Run("Test_LoadCatalog_AppliesLocalWallpaperOverrideAndSurvivesCorruptJson", Test_LoadCatalog_AppliesLocalWallpaperOverrideAndSurvivesCorruptJson);
            Run("Test_WallpaperPreviewResolver_HandlesExplicitLocalWorkshopAndProfile", Test_WallpaperPreviewResolver_HandlesExplicitLocalWorkshopAndProfile);

            Console.WriteLine(string.Format("TOTAL: {0} passed, {1} failed", _passed, _failed));
            return _failed == 0 ? 0 : 1;
        }
    }
}
