// =============================================================================
// Zen Browser user.js — Rosé Pine × Nebula + Betterfox (Fast / Smooth 144Hz / Clean)
// Managed via chezmoi | Source palette: ~/.config/colors/palette.yaml
// =============================================================================

// -----------------------------------------------------------------------------
// 1. Custom Stylesheets, Transparency, Theme & Hybrid Fonts
// -----------------------------------------------------------------------------
user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);
user_pref("browser.tabs.allow_transparent_browser", true);
user_pref("widget.windows.mica", true);
user_pref("widget.windows.mica.toplevel-backdrop", 2);
user_pref("layout.css.prefers-color-scheme.content-override", 0);

// Ensure built-in auto/dark theme is active instead of opaque third-party "Black"
user_pref("extensions.activeThemeID", "default-theme@mozilla.org");

// Hybrid typography defaults (Inter / Windows Variable sans + JetBrainsMono NF mono)
user_pref("font.default.x-western", "sans-serif");
user_pref("font.name.sans-serif.x-western", "Segoe UI Variable Text");
user_pref("font.name.monospace.x-western", "JetBrainsMono NF");

// Minimalist VS Code-style thin overlay scrollbars
user_pref("widget.non-native-theme.scrollbar.style", 5);
user_pref("widget.windows.overlay-scrollbars.enabled", true);
user_pref("ui.useOverlayScrollbars", 1);

// -----------------------------------------------------------------------------
// 2. Zen Browser Core Preferences & Startpage
// -----------------------------------------------------------------------------
user_pref("zen.view.compact.enable-at-startup", true);
user_pref("zen.view.compact.hide-toolbar", true);
user_pref("zen.view.use-single-toolbar", false);
user_pref("zen.urlbar.behavior", "float");
user_pref("zen.tabs.ctrl-tab.ignore-pending-tabs", true);
user_pref("zen.glance.activation-modifiers", "alt");
user_pref("zen.theme.accent-color", "#38c4e5");
user_pref("zen.theme.acrylic-sidebar", true);
user_pref("browser.ctrlTab.sortByRecentlyUsed", true);

// Local Terminal Dossier startpage for Home / Alt+Home / clean window
user_pref("browser.startup.homepage", "file:///C:/Users/forro/.config/zen/startpage/index.html");

// Active Zen Mod (No Top Sites)
user_pref("mod.ivaon.urlbar.hide_results", "0");

// -----------------------------------------------------------------------------
// 3. Nebula Theme Preferences (Minimalist Smoked Glass + Snappy Ctrl+P URL Bar)
// -----------------------------------------------------------------------------
user_pref("nebula-active-tab-glow", 0);          // Minimalist: no colored glow under active tab
user_pref("nebula-glow-gradient", 0);            // Minimalist: no animated hover gradient
user_pref("nebula-urlbar-animation", 0);         // Handled cleanly in rose-pine-nebula.css (0.14s dim+blur, no bounce)
user_pref("nebula-tab-loading-animation", 2);    // Subtle tab loading effect
user_pref("nebula-tab-switch-animation", 2);     // Smooth tab transition
user_pref("nebula-folder-styling", true);
user_pref("nebula-pinned-extensions-mod", false); // Disabled: breaks vertical tab full-width without Sine JS
user_pref("nebula.pip.rounded", true);
user_pref("nebula.pip.tinted-haze", true);
user_pref("nebula.theme.force-dark-shadows", true);

// -----------------------------------------------------------------------------
// 4. DevTools — Dark Rosé Pine Parity & Editor Settings
// -----------------------------------------------------------------------------
user_pref("devtools.theme", "dark");
user_pref("devtools.editor.tabsize", 2);
user_pref("devtools.editor.expandtab", true);
user_pref("devtools.editor.autoclosebrackets", true);

// -----------------------------------------------------------------------------
// 5. Fastfox — Rendering, GPU Cache & Network Performance
// -----------------------------------------------------------------------------
user_pref("content.notify.interval", 100000);
user_pref("gfx.canvas.accelerated.cache-size", 512);
user_pref("gfx.content.skia-font-cache-size", 20);
user_pref("browser.cache.jsbc_compression_level", 3);
user_pref("media.memory_cache_max_size", 65536);
user_pref("media.cache_readahead_limit", 7200);
user_pref("media.cache_resume_threshold", 3600);
user_pref("image.mem.decode_bytes_at_a_time", 32768);
user_pref("network.http.max-connections", 1800);
user_pref("network.http.max-persistent-connections-per-server", 10);
user_pref("network.http.max-urgent-start-excessive-connections-per-host", 5);
user_pref("network.http.pacing.requests.enabled", false);
user_pref("network.dnsCacheExpiration", 3600);
user_pref("network.ssl_tokens_cache_capacity", 10240);
user_pref("network.dns.disablePrefetch", true);
user_pref("network.prefetch-next", false);
user_pref("network.http.speculative-parallel-limit", 0);

// -----------------------------------------------------------------------------
// 6. Smoothfox — Natural Smooth Scrolling V3 (144Hz Display)
// -----------------------------------------------------------------------------
user_pref("apz.overscroll.enabled", true);
user_pref("general.smoothScroll", true);
user_pref("general.smoothScroll.msdPhysics.enabled", true);
user_pref("general.smoothScroll.msdPhysics.continuousMotionMaxDeltaMS", 12);
user_pref("general.smoothScroll.msdPhysics.motionBeginSpringConstant", 600);
user_pref("general.smoothScroll.msdPhysics.regularSpringConstant", 650);
user_pref("general.smoothScroll.msdPhysics.slowdownMinDeltaMS", 25);
user_pref("general.smoothScroll.msdPhysics.slowdownMinDeltaRatio", "2");
user_pref("general.smoothScroll.msdPhysics.slowdownSpringConstant", 250);
user_pref("general.smoothScroll.currentVelocityWeighting", "1");
user_pref("general.smoothScroll.stopDecelerationWeighting", "1");
user_pref("mousewheel.default.delta_multiplier_y", 300);

// -----------------------------------------------------------------------------
// 7. Peskyfox & Clean Privacy (Zero telemetry/bloat, dev-friendly)
// -----------------------------------------------------------------------------
user_pref("browser.aboutConfig.showWarning", false);
user_pref("browser.compactmode.show", true);
user_pref("browser.privatebrowsing.vpnpromourl", "");
user_pref("extensions.getAddons.showPane", false);
user_pref("extensions.htmlaboutaddons.recommendations.enabled", false);
user_pref("browser.discovery.enabled", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.newtabpage.activity-stream.asrouter.userprefs.cfr.addons", false);
user_pref("browser.newtabpage.activity-stream.asrouter.userprefs.cfr.features", false);
user_pref("browser.newtabpage.activity-stream.feeds.section.topstories", false);
user_pref("browser.newtabpage.activity-stream.showSponsored", false);
user_pref("browser.newtabpage.activity-stream.showSponsoredTopSites", false);
user_pref("browser.urlbar.suggest.quicksuggest.sponsored", false);
user_pref("browser.urlbar.suggest.quicksuggest.nonsponsored", false);
user_pref("browser.urlbar.trending.featureGate", false);

// Instant fullscreen without warning banner (YouTube / Twitch / Stremio)
user_pref("full-screen-api.transition-duration.enter", "0 0");
user_pref("full-screen-api.transition-duration.leave", "0 0");
user_pref("full-screen-api.warning.delay", -1);
user_pref("full-screen-api.warning.timeout", 0);

// HTTPS-First (upgrades web traffic without breaking localhost dev servers)
user_pref("dom.security.https_first", true);
user_pref("privacy.trackingprotection.enabled", true);
user_pref("privacy.globalprivacycontrol.enabled", true);

// Disable telemetry & studies
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("datareporting.healthreport.uploadEnabled", false);
user_pref("toolkit.telemetry.unified", false);
user_pref("toolkit.telemetry.enabled", false);
user_pref("toolkit.telemetry.server", "data:,");
user_pref("toolkit.telemetry.archive.enabled", false);
user_pref("toolkit.telemetry.newProfilePing.enabled", false);
user_pref("toolkit.telemetry.shutdownPingSender.enabled", false);
user_pref("toolkit.telemetry.updatePing.enabled", false);
user_pref("toolkit.telemetry.bhrPing.enabled", false);
user_pref("toolkit.telemetry.firstShutdownPing.enabled", false);
user_pref("toolkit.telemetry.coverage.opt-out", true);
user_pref("toolkit.coverage.opt-out", true);
user_pref("browser.newtabpage.activity-stream.feeds.telemetry", false);
user_pref("browser.newtabpage.activity-stream.telemetry", false);
user_pref("app.shield.optoutstudies.enabled", false);
user_pref("app.normandy.enabled", false);
user_pref("breakpad.reportURL", "");
user_pref("browser.tabs.crashReporting.sendReport", false);
