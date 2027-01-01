using System;
using System.Collections.Generic;
using System.Drawing;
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
            string[] starts = new string[] {
                Directory.GetCurrentDirectory(),
                AppDomain.CurrentDomain.BaseDirectory
            };
            for (int i = 0; i < starts.Length; i++)
            {
                DirectoryInfo dir = new DirectoryInfo(starts[i]);
                while (dir != null)
                {
                    if (Directory.Exists(Path.Combine(dir.FullName, "home", "dot_config", "colors", "palettes")))
                        return dir.FullName;
                    dir = dir.Parent;
                }
            }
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
            AssertEqual("mono", gruv.ChromeStyle, "gruvbox mono chrome_style");
            AssertEqual("#fe8019", gruv.BorderActiveStartHex, "gruvbox solid border start");
            AssertEqual("#fe8019", gruv.BorderActiveEndHex, "gruvbox solid border end");
            AssertEqual("#733401", gruv.RoseDarkHex, "gruvbox auto rose_dark");
            AssertEqual("#672638", gruv.IrisDarkHex, "gruvbox auto iris_dark");

            AssertTrue(rose != null, "rose-pine-nebula found");
            AssertEqual("gradient", rose.ChromeStyle, "rose-pine gradient chrome_style");
            AssertEqual("#bea3c7", rose.BorderActiveStartHex, "rose-pine border start");
            AssertEqual("#c4a7e7", rose.BorderActiveEndHex, "rose-pine border end");
            AssertEqual("#6f4b7c", rose.RoseDarkHex, "rose-pine explicit rose_dark");
            AssertEqual("#5c2a98", rose.IrisDarkHex, "rose-pine explicit iris_dark");
        }

        private static void Test_LoadCatalog_PrefersLocalPaletteStateAndSurvivesCorruptJson()
        {
            string repo = FindRepoRoot();
            string tmpDir = Path.Combine(Path.GetTempPath(), "ps-local-state-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tmpDir);
            try
            {
                // 1. Valid palette.local.json overrides repo palette.yaml
                string validState = Path.Combine(tmpDir, "palette.local.json");
                File.WriteAllText(validState, "{\"preset\": \"everforest-dark\"}", Encoding.UTF8);
                IList<PalettePreset> c1 = PaletteCatalogLoader.LoadCatalog(repo, null, validState);
                int active1 = 0;
                string activeId1 = null;
                for (int i = 0; i < c1.Count; i++)
                {
                    if (c1[i].IsActive) { active1++; activeId1 = c1[i].Id; }
                }
                AssertEqual(1, active1, "Exactly one active preset with valid palette.local.json");
                AssertEqual("everforest-dark", activeId1, "Active preset matches palette.local.json");

                // 2. Corrupt JSON falls back gracefully to palette.yaml without crashing
                string corruptState = Path.Combine(tmpDir, "corrupt.json");
                File.WriteAllText(corruptState, "{ invalid json !!!", Encoding.UTF8);
                IList<PalettePreset> c2 = PaletteCatalogLoader.LoadCatalog(repo, null, corruptState);
                int active2 = 0;
                for (int i = 0; i < c2.Count; i++) { if (c2[i].IsActive) active2++; }
                AssertEqual(1, active2, "Corrupt palette.local.json falls back cleanly to 1 active preset");

                // 3. Unknown preset ID falls back gracefully to palette.yaml
                string unknownState = Path.Combine(tmpDir, "unknown.json");
                File.WriteAllText(unknownState, "{\"preset\": \"nonexistent-preset-xyz\"}", Encoding.UTF8);
                IList<PalettePreset> c3 = PaletteCatalogLoader.LoadCatalog(repo, null, unknownState);
                int active3 = 0;
                for (int i = 0; i < c3.Count; i++) { if (c3[i].IsActive) active3++; }
                AssertEqual(1, active3, "Unknown preset in palette.local.json falls back cleanly to 1 active preset");
            }
            finally
            {
                try { Directory.Delete(tmpDir, true); } catch { }
            }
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
                string unicodeImg = "C:/Users/dev/Downloads/\u3010\u54f2\u98ce\u58c1\u7eb8\u3011\u5c0f\u5c4b-\u6674\u7a7a-\u6d77\u6d0b.jpg";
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
                    "{\"dev\":{\"general\":{\"profiles\":[{\"name\":\"my-theme\",\"selectedwallpapers\":{\"Monitor0\":{\"file\":\"" + projJsonEsc + "\"}}}]}}}",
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

        private sealed class FakeBorderRunner : IBorderCommandRunner
        {
            public readonly List<string> Calls = new List<string>();
            public readonly List<string> SyncCalls = new List<string>();
            public void RunAsync(string exePath, string arguments)
            {
                lock (Calls)
                {
                    Calls.Add(arguments);
                }
            }
            public void RunSync(string exePath, string arguments, int timeoutMs)
            {
                lock (Calls)
                {
                    Calls.Add(arguments);
                    SyncCalls.Add(arguments);
                }
            }
        }

        private static List<PalettePreset> MakeSamplePresets()
        {
            return new List<PalettePreset>
            {
                new PalettePreset { Id = "coastal-meadow", Name = "Coastal Meadow", Description = "Oceano profundo", RoseHex = "#38c4e5", IrisHex = "#93a8f4", RoseDarkHex = "#005577", IrisDarkHex = "#114422", BorderInactiveHex = "#4b6975", IsActive = false },
                new PalettePreset { Id = "gruvbox-dark", Name = "Gruvbox Dark", Description = "Acento laranja", RoseHex = "#fe8019", IrisHex = "#d3869b", RoseDarkHex = "#733401", IrisDarkHex = "#672638", BorderInactiveHex = "#665c54", IsActive = true },
                new PalettePreset { Id = "rose-pine-nebula", Name = "Ros\u00e9 Pine Nebula", Description = "Vidro Nebula", RoseHex = "#bea3c7", IrisHex = "#c4a7e7", RoseDarkHex = "#6f4b7c", IrisDarkHex = "#5c2a98", BorderInactiveHex = "#403d52", IsActive = false }
            };
        }

        private static void Test_SwitcherController_FuzzySearchRanking()
        {
            SwitcherController ctrl = new SwitcherController(MakeSamplePresets());
            AssertEqual("gruvbox-dark", ctrl.SelectedPreset.Id, "Initially selects active preset");

            // Subsequence "gd" matches "gruvbox-dark"
            ctrl.HandleChar('g');
            ctrl.HandleChar('d');
            AssertEqual(1, ctrl.FilteredPresets.Count, "Subsequence gd filters to 1");
            AssertEqual("gruvbox-dark", ctrl.SelectedPreset.Id, "gd selects gruvbox-dark");

            // Prefix > substring ranking
            List<PalettePreset> rankItems = new List<PalettePreset>
            {
                new PalettePreset { Id = "alpha-rose", Name = "Alpha Rose", Description = "x" },
                new PalettePreset { Id = "rose-pine", Name = "Rose Pine", Description = "x" }
            };
            SwitcherController rCtrl = new SwitcherController(rankItems);
            rCtrl.HandleChar('r');
            rCtrl.HandleChar('o');
            rCtrl.HandleChar('s');
            rCtrl.HandleChar('e');
            AssertEqual(2, rCtrl.FilteredPresets.Count, "Both match rose");
            AssertEqual("rose-pine", rCtrl.FilteredPresets[0].Id, "Prefix ranks above substring");
        }

        private static void Test_SwitcherController_NavigationWrapAroundAndEscTwoStep()
        {
            SwitcherController ctrl = new SwitcherController(MakeSamplePresets());
            AssertEqual(1, ctrl.SelectedIndex, "Starts at index 1 (gruvbox-dark)");

            SwitcherOutcome o1 = ctrl.HandleKey("CtrlJ");
            AssertEqual(SwitcherOutcomeKind.SelectionChanged, o1.Kind, "CtrlJ moves down");
            AssertEqual(2, ctrl.SelectedIndex, "Index 2");

            SwitcherOutcome o2 = ctrl.HandleKey("Down");
            AssertEqual(0, ctrl.SelectedIndex, "Wraps around to 0");

            SwitcherOutcome o3 = ctrl.HandleKey("CtrlK");
            AssertEqual(2, ctrl.SelectedIndex, "CtrlK wraps back to 2");

            // Typing narrows, first Esc clears query, second Esc closes
            ctrl.HandleChar('c');
            ctrl.HandleChar('o');
            AssertEqual("co", ctrl.Query, "Query recorded");
            AssertEqual(1, ctrl.FilteredPresets.Count, "Filtered to coastal");

            SwitcherOutcome esc1 = ctrl.HandleKey("Escape");
            AssertEqual(SwitcherOutcomeKind.SelectionChanged, esc1.Kind, "First Esc clears query");
            AssertEqual("", ctrl.Query, "Query cleared");
            AssertEqual(3, ctrl.FilteredPresets.Count, "All 3 restored");

            SwitcherOutcome esc2 = ctrl.HandleKey("Escape");
            AssertEqual(SwitcherOutcomeKind.Close, esc2.Kind, "Second Esc closes modal");
        }

        private static void Test_SwitcherController_ApplyingLocksInputAndErrorAllowsRetryOrClose()
        {
            SwitcherController ctrl = new SwitcherController(MakeSamplePresets());
            SwitcherOutcome req = ctrl.HandleKey("Enter");
            AssertEqual(SwitcherOutcomeKind.ApplyRequested, req.Kind, "Enter requests apply");
            ctrl.BeginApply(req.Preset);
            AssertEqual(SwitcherMode.Applying, ctrl.Mode, "Mode is Applying");

            // All inputs locked while applying
            AssertEqual(SwitcherOutcomeKind.None, ctrl.HandleKey("Down").Kind, "Down ignored while applying");
            AssertEqual(SwitcherOutcomeKind.None, ctrl.HandleKey("Escape").Kind, "Escape ignored while applying");
            AssertEqual(SwitcherOutcomeKind.None, ctrl.HandleKey("Enter").Kind, "Enter ignored while applying");
            AssertEqual(SwitcherOutcomeKind.None, ctrl.HandleChar('a').Kind, "Typing ignored while applying");

            // Error state allows retry or close
            ctrl.CompleteApplyFailure("Conflito local no $HOME");
            AssertEqual(SwitcherMode.Error, ctrl.Mode, "Mode is Error");
            AssertTrue(ctrl.ErrorMessage.Contains("Conflito"), "Error message stored");

            SwitcherOutcome retry = ctrl.HandleKey("Enter");
            AssertEqual(SwitcherOutcomeKind.ApplyRequested, retry.Kind, "Enter in error retries");

            SwitcherOutcome closeOnEsc = ctrl.HandleKey("Escape");
            AssertEqual(SwitcherOutcomeKind.Close, closeOnEsc.Kind, "Esc in error closes");
        }

        private static void Test_BorderPreviewClient_DebounceCoalescesAndRestoreIsIdempotent()
        {
            FakeBorderRunner runner = new FakeBorderRunner();
            List<PalettePreset> presets = MakeSamplePresets();
            using (BorderPreviewClient client = new BorderPreviewClient("tacky-borders.exe", runner, 5000))
            {
                // Restore when clean does nothing
                client.RestoreIfDirty();
                AssertEqual(0, runner.Calls.Count, "Clean restore emits no command");

                // Rapid requests coalesce to latest preset only
                client.RequestPreview(presets[0]);
                client.RequestPreview(presets[1]);
                client.RequestPreview(presets[2]);
                client.FlushPending();

                AssertEqual(1, runner.Calls.Count, "Coalesced to 1 set-color call");
                AssertTrue(runner.Calls[0].Contains("--active"), "Contains --active");
                AssertTrue(runner.Calls[0].Contains("--inactive"), "Contains --inactive");
                AssertTrue(runner.Calls[0].Contains("#bea3c7") && runner.Calls[0].Contains("#c4a7e7"), "Uses latest preset gradient");
                AssertTrue(client.IsDirty, "Marked dirty");

                // Restore is idempotent (fires reload exactly once)
                client.RestoreIfDirty();
                client.RestoreIfDirty();
                AssertEqual(2, runner.Calls.Count, "Reload fired once");
                AssertEqual("reload", runner.Calls[1], "Second call is reload");
                AssertFalse(client.IsDirty, "Clean after restore");
            }

            // Confirmed apply suppresses restore
            FakeBorderRunner runner2 = new FakeBorderRunner();
            using (BorderPreviewClient client2 = new BorderPreviewClient("tacky-borders.exe", runner2, 5000))
            {
                client2.RequestPreview(presets[0]);
                client2.FlushPending();
                client2.MarkConfirmed();
                client2.RestoreIfDirty();
                AssertEqual(1, runner2.Calls.Count, "Confirmed apply does not trigger reload restore");
            }
        }

        private static void Test_BorderPreviewClient_CancelPendingAndSyncRestore()
        {
            FakeBorderRunner runner = new FakeBorderRunner();
            List<PalettePreset> presets = MakeSamplePresets();
            using (BorderPreviewClient client = new BorderPreviewClient("tacky-borders.exe", runner, 5000))
            {
                // Make dirty first
                client.RequestPreview(presets[0]);
                client.FlushPending();
                AssertTrue(client.IsDirty, "Dirty after first preview");

                // Queue another preview, then cancel before Enter apply starts
                client.RequestPreview(presets[2]);
                client.CancelPending();
                client.FlushPending();
                AssertEqual(1, runner.Calls.Count, "Cancelled pending preview must not fire");
                AssertTrue(client.IsDirty, "CancelPending preserves IsDirty in case apply fails");

                // RestoreIfDirty must run synchronously via RunSync so Main() exit cannot drop reload
                client.RestoreIfDirty();
                AssertEqual(1, runner.SyncCalls.Count, "RestoreIfDirty invokes RunSync");
                AssertEqual("reload", runner.SyncCalls[0], "Sync call is reload");
            }
        }

        private static void Test_SwitcherController_FormatInlineErrorIncludesDetailLine()
        {
            string multi = "sync_palette.py failed:\nERROR: invalid hex in gruvbox\nextra line";
            AssertEqual(
                "sync_palette.py failed \u2014 ERROR: invalid hex in gruvbox",
                SwitcherController.FormatInlineError(multi),
                "Combines header and first detail line");
            AssertEqual(
                "Conflito local no $HOME: settings.json",
                SwitcherController.FormatInlineError("Conflito local no $HOME: settings.json\n"),
                "Single-line error kept as-is");
        }

        private static void Test_WallpaperPickerController_DiscoverFilterAndOverride()
        {
            string tmpDir = Path.Combine(Path.GetTempPath(), "wp-picker-test-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tmpDir);
            try
            {
                string wpA = Path.Combine(tmpDir, "gruvbox-dark.jpg");
                string wpB = Path.Combine(tmpDir, "tokyo-night.png");
                string txt = Path.Combine(tmpDir, "notes.txt");
                File.WriteAllBytes(wpA, new byte[2048]);
                File.WriteAllBytes(wpB, new byte[4096]);
                File.WriteAllText(txt, "ignore me");

                string localJson = Path.Combine(tmpDir, "wallpapers.local.json");
                File.WriteAllText(localJson, "{\"catppuccin-mocha\":{\"file\":\"" + wpB.Replace("\\", "\\\\") + "\"}}");
                string ov = WallpaperPickerController.ReadActiveOverridePath(localJson, "catppuccin-mocha");
                AssertEqual(wpB, ov, "Reads override path for active preset");

                List<WallpaperEntry> found = WallpaperPickerController.Discover(tmpDir, ov);
                AssertEqual(2, found.Count, "Finds only image files");
                AssertEqual("Gruvbox Dark", found[0].DisplayName, "Formats display name");
                AssertEqual(true, found[1].IsActive, "Marks active override");

                WallpaperPickerController ctrl = new WallpaperPickerController(found);
                AssertEqual(1, ctrl.SelectedIndex, "Pre-selects active wallpaper");
                AssertEqual(SwitcherOutcomeKind.SelectionChanged, ctrl.HandleChar('g'), "Filter by 'g'");
                AssertEqual(SwitcherOutcomeKind.SelectionChanged, ctrl.HandleChar('r'), "Filter by 'gr'");
                AssertEqual(1, ctrl.FilteredEntries.Count, "Filters to Gruvbox Dark");
                AssertEqual(SwitcherOutcomeKind.ApplyRequested, ctrl.HandleKey("Enter"), "Enter requests apply");
                AssertEqual(SwitcherOutcomeKind.SelectionChanged, ctrl.HandleKey("Escape"), "First Esc clears query");
                AssertEqual(2, ctrl.FilteredEntries.Count, "Restores all entries");
                AssertEqual(SwitcherOutcomeKind.Close, ctrl.HandleKey("Escape"), "Second Esc closes wallpaper mode");
            }
            finally
            {
                try { Directory.Delete(tmpDir, true); } catch { }
            }
        }

        private static void Test_WallpaperThumbnail_CropsCenterAndReleasesSource()
        {
            string path = Path.GetTempFileName();
            try
            {
                using (Bitmap source = new Bitmap(120, 40))
                using (Graphics graphics = Graphics.FromImage(source))
                {
                    graphics.Clear(Color.Blue);
                    graphics.FillRectangle(Brushes.Red, 40, 0, 40, 40);
                    source.Save(path, System.Drawing.Imaging.ImageFormat.Png);
                }
                using (Bitmap thumb = WallpaperThumbnail.Load(path, 20, 20))
                {
                    File.Delete(path);
                    AssertTrue(thumb.Size == new Size(20, 20), "thumbnail size");
                    AssertTrue(thumb.GetPixel(3, 10).ToArgb() == Color.Red.ToArgb(), "center crop");
                }
                AssertTrue(WallpaperThumbnail.Load(path, 20, 20) == null, "missing wallpaper");
            }
            finally
            {
                File.Delete(path);
            }
        }

        private static void TestSettingsNavigation()
        {
            AssertEqual(SettingsPage.Palettes, SwitcherOptions.ParseArgs(null).Page, "legacy");
            AssertEqual(SettingsPage.Home, SwitcherOptions.ParseArgs(new[] { "--settings" }).Page, "home");
            AssertEqual(SettingsPage.Bar, SwitcherOptions.ParseArgs(new[] { "--bar" }).Page, "bar");
            AssertEqual(SettingsPage.Prompt, SwitcherOptions.ParseArgs(new[] { "--prompt" }).Page, "prompt");
            var palette = PaletteCatalogLoader.ParsePresetFile(Path.Combine(FindRepoRoot(), "home", "dot_config", "colors", "palettes", "kanagawa-wave.yaml"));
            AssertTrue(palette.Dawn != null && palette.Dawn.Background.GetBrightness() > palette.Background.GetBrightness(), "light preview");
            SettingsMenu menu = new SettingsMenu();
            menu.Move(-1);
            AssertEqual(SettingsPage.Padding, menu.Selected.Page, "wrap");
            menu.Filter("wezterm");
            AssertEqual(SettingsPage.Padding, menu.Selected.Page, "spacing alias");
            menu.Filter("YASB");
            AssertEqual(SettingsPage.Bar, menu.Selected.Page, "alias");
            menu.Filter("missing");
            menu.Move(1);
            AssertNull(menu.Selected, "empty");
            menu.Filter("dinamica");
            AssertEqual(SettingsPage.Extract, menu.Selected.Page, "accent");
            menu.Open(SettingsPage.Prompt, new Dictionary<string, string> { { "one", "First" }, { "two", "Second" } }, "two");
            AssertEqual("two", menu.Selected.Key, "active");
            menu.Home();
            AssertEqual(SettingsPage.Prompt, menu.Selected.Page, "restore selection");
        }

        private static void TestFocusSettings()
        {
            SettingsMenu menu = new SettingsMenu();
            menu.Filter("foco");
            AssertEqual(SettingsPage.Focus, menu.Selected.Page, "focus search");
            AssertEqual(SettingsPage.Focus, SwitcherOptions.ParseArgs(new[] { "--focus" }).Page, "direct focus menu");
            AssertFalse(FocusEditor.Fields.ContainsKey("trail"), "trail independent of indicators");
            foreach (var key in FocusEditor.Presets.Keys)
            {
                if (key == "custom") continue;
                var option = GlazeInactiveDim.FocusOptions.Preset(key);
                AssertEqual(key, option.PresetKey, "focus preset");
                menu.Open(SettingsPage.Focus, FocusEditor.Presets, option.PresetKey);
                AssertEqual(key, menu.Selected.Key, "focus selection");
            }
            var current = GlazeInactiveDim.FocusOptions.Preset("balanced");
            var draft = current.Copy();
            foreach (var key in FocusEditor.Fields.Keys)
            {
                var before = FocusEditor.Label(draft, key);
                FocusEditor.Adjust(draft, key, 1);
                AssertFalse(before == FocusEditor.Label(draft, key), "editable " + key);
                FocusEditor.Adjust(draft, key, -1);
                AssertEqual(before, FocusEditor.Label(draft, key), "reversible " + key);
            }
            for (int i = 0; i < 100; i++)
                foreach (var key in new[] { "width", "thickness", "dim", "duration" })
                    FocusEditor.Adjust(draft, key, 4);
            AssertEqual(80, draft.Width, "maximum width");
            AssertEqual(8, draft.Thickness, "maximum thickness");
            AssertEqual(25, draft.Dim, "maximum dim");
            AssertEqual(400, draft.Duration, "maximum duration");
            for (int i = 0; i < 100; i++)
                foreach (var key in new[] { "width", "thickness", "dim", "duration" })
                    FocusEditor.Adjust(draft, key, -4);
            AssertEqual(16, draft.Width, "minimum width");
            AssertEqual(2, draft.Thickness, "minimum thickness");
            AssertEqual(0, draft.Dim, "minimum dim");
            AssertEqual(0, draft.Duration, "minimum duration");
            AssertEqual("custom", draft.PresetKey, "custom after adjustment");
            AssertEqual("balanced", current.PresetKey, "does not change saved settings");
        }

        private static void TestTerminalPadding()
        {
            string file = Path.Combine(Path.GetTempPath(), Guid.NewGuid().ToString("N") + ".local");
            try
            {
                AssertEqual("default", TerminalPadding.Load(file).Key, "missing");
                var spacious = TerminalPadding.Preset("spacious");
                AssertEqual("32 32 28 28", spacious.ToString(), "spacious");
                var edited = spacious.Adjust(0, 3).Adjust(3, -10);
                AssertEqual("32 32 28 28", spacious.ToString(), "editing isolated");
                edited.Save(file);
                AssertEqual("35 32 28 18", TerminalPadding.Load(file).ToString(), "round trip");
                AssertEqual("custom", edited.Key, "custom");
                spacious.Save(file);
                AssertEqual("spacious", TerminalPadding.Load(file).Key, "replace");
                foreach (string invalid in new[] { "", "0 1 2", "-1 0 3 2", "0 1 2 999", "x 0 1 2" })
                {
                    File.WriteAllText(file, invalid);
                    AssertEqual("default", TerminalPadding.Load(file).Key, "invalid");
                }
            }
            finally { if (File.Exists(file)) File.Delete(file); }
        }

        public static int Main(string[] args)
        {
            Run("TestFocusSettings", TestFocusSettings);
            Run("TestTerminalPadding", TestTerminalPadding);
            Run("TestSettingsNavigation", TestSettingsNavigation);
            Run("Test_WallpaperThumbnail_CropsCenterAndReleasesSource", Test_WallpaperThumbnail_CropsCenterAndReleasesSource);
            Run("Test_ShiftLightness_MatchesPythonPaletteLib", Test_ShiftLightness_MatchesPythonPaletteLib);
            Run("Test_LoadCatalog_LoadsRealRepoPresetsAndMarksActive", Test_LoadCatalog_LoadsRealRepoPresetsAndMarksActive);
            Run("Test_LoadCatalog_PrefersLocalPaletteStateAndSurvivesCorruptJson", Test_LoadCatalog_PrefersLocalPaletteStateAndSurvivesCorruptJson);
            Run("Test_LoadCatalog_AppliesLocalWallpaperOverrideAndSurvivesCorruptJson", Test_LoadCatalog_AppliesLocalWallpaperOverrideAndSurvivesCorruptJson);
            Run("Test_WallpaperPreviewResolver_HandlesExplicitLocalWorkshopAndProfile", Test_WallpaperPreviewResolver_HandlesExplicitLocalWorkshopAndProfile);
            Run("Test_SwitcherController_FuzzySearchRanking", Test_SwitcherController_FuzzySearchRanking);
            Run("Test_SwitcherController_NavigationWrapAroundAndEscTwoStep", Test_SwitcherController_NavigationWrapAroundAndEscTwoStep);
            Run("Test_SwitcherController_ApplyingLocksInputAndErrorAllowsRetryOrClose", Test_SwitcherController_ApplyingLocksInputAndErrorAllowsRetryOrClose);
            Run("Test_BorderPreviewClient_DebounceCoalescesAndRestoreIsIdempotent", Test_BorderPreviewClient_DebounceCoalescesAndRestoreIsIdempotent);
            Run("Test_BorderPreviewClient_CancelPendingAndSyncRestore", Test_BorderPreviewClient_CancelPendingAndSyncRestore);
            Run("Test_SwitcherController_FormatInlineErrorIncludesDetailLine", Test_SwitcherController_FormatInlineErrorIncludesDetailLine);
            Run("Test_WallpaperPickerController_DiscoverFilterAndOverride", Test_WallpaperPickerController_DiscoverFilterAndOverride);

            Console.WriteLine(string.Format("TOTAL: {0} passed, {1} failed", _passed, _failed));
            return _failed == 0 ? 0 : 1;
        }
    }
}
