"""Validation tests for the Zen Browser Rose Pine x Nebula setup."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
import generate_assets as ga  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
ZEN_PROFILE = REPO_ROOT / "extras" / "zen" / "profile"
ZEN_CHROME = ZEN_PROFILE / "chrome"
ZEN_CONFIG = REPO_ROOT / "home" / "dot_config" / "zen"
SPACES_SCRIPT_PATH = REPO_ROOT / "extras" / "zen" / "apply-zen-spaces.py"


def _strip_css_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _assert_balanced_css(path: pathlib.Path) -> str:
    css = path.read_text(encoding="utf-8")
    stripped = _strip_css_comments(css)
    opens = stripped.count("{")
    closes = stripped.count("}")
    assert opens == closes and opens > 0, f"Unbalanced braces in {path.name}: {{={opens}, }}={closes}"
    assert stripped.count("(") == stripped.count(")"), f"Unbalanced parentheses in {path.name}"
    return css


GRAY_TRAFFIC_LIGHTS = {"#82878f", "#aab0b8", "#787d84"}


def test_zen_css_files_syntax_and_palette(allowed_hexes):
    css_files = (
        ZEN_CHROME / "userChrome.css",
        ZEN_CHROME / "rose-pine-nebula.css",
        ZEN_CHROME / "userContent.css",
        ZEN_CHROME / "rose-pine-devtools.css",
        ZEN_CHROME / "rose-pine-web.css",
    )

    for path in css_files:
        css = _assert_balanced_css(path)
        used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", css)}
        allowed = allowed_hexes | GRAY_TRAFFIC_LIGHTS if path.name == "userChrome.css" else allowed_hexes
        unexpected = used - allowed
        assert not unexpected, f"{path.name} uses non-palette hex colors: {unexpected}"


def test_zen_chrome_traffic_lights_right_and_ctrl_p_urlbar(palette):
    user_chrome = (ZEN_CHROME / "userChrome.css").read_text(encoding="utf-8")
    rpn = (ZEN_CHROME / "rose-pine-nebula.css").read_text(encoding="utf-8")

    # Traffic lights kept on right, matte flat neutral gray, inactive dim to overlay
    assert "margin-right: 12px !important;" in user_chrome
    assert ":root:-moz-window-inactive .titlebar-button" in user_chrome
    assert palette["base"]["overlay"] in user_chrome.lower()
    for hex_code in GRAY_TRAFFIC_LIGHTS:
        assert hex_code in user_chrome.lower()

    # Hybrid typography + snappy floating URL bar + Glance + Split View
    for marker in (
        "--rpn-font-sans:",
        "--rpn-font-mono:",
        '"JetBrainsMono NF"',
        "#browser:has(#urlbar[open]) .browserStack",
        "filter: brightness(0.72)",
        ".zen-glance-background",
        '.browserSidebarContainer.deck-selected[zen-split="true"]',
        "#zen-media-controls-toolbar",
        "findbar[hidden]",
    ):
        assert marker in rpn, f"Missing marker in rose-pine-nebula.css: {marker}"

    # Regression: Gecko uses boolean hidden="" on <findbar>; Nebula must match [hidden], not only [hidden="true"]
    sidebar_css = _assert_balanced_css(ZEN_CHROME / "Nebula" / "modules" / "Sidebar.css")
    assert 'findbar[hidden="true"]' not in sidebar_css
    assert 'findbar:not([hidden="true"])' not in sidebar_css
    assert "findbar[hidden]" in sidebar_css
    assert "display: none !important;" in sidebar_css


def test_zen_user_content_devtools_and_web_modules(palette):
    user_content = (ZEN_CHROME / "userContent.css").read_text(encoding="utf-8")
    devtools = (ZEN_CHROME / "rose-pine-devtools.css").read_text(encoding="utf-8")
    web = (ZEN_CHROME / "rose-pine-web.css").read_text(encoding="utf-8")

    for imp in (
        '@import "Nebula/Nebula-content.css";',
        '@import "rose-pine-devtools.css";',
        '@import "rose-pine-web.css";',
    ):
        assert imp in user_content

    for marker in (
        'url("about:devtools-toolbox")',
        f'--theme-body-background: {palette["base"]["background"]}',
        "--monospace-font-family:",
        "body.json-viewer",
        'url-prefix("view-source:")',
    ):
        assert marker in devtools, f"Missing DevTools marker: {marker}"

    for domain in (
        "github.com",
        "leetcode.com",
        "youtube.com",
        "twitch.tv",
        "developer.mozilla.org",
        "chatgpt.com",
        "claude.ai",
        "gemini.google.com",
        "perplexity.ai",
        "reddit.com",
        "stackoverflow.com",
        "devdocs.io",
    ):
        assert domain in web, f"Missing curated site domain in rose-pine-web.css: {domain}"


def test_zen_user_js_fixes_bugs_and_sets_floating_urlbar(palette):
    text = (ZEN_PROFILE / "user.js.tmpl").read_text(encoding="utf-8")

    # Regression: serif must NOT be forced to monospace
    assert 'font.name.serif.x-western", "JetBrainsMono NF"' not in text

    expected_devtools = "light" if palette.get("appearance") == "light" else "dark"
    for expected in (
        'user_pref("extensions.activeThemeID", "default-theme@mozilla.org");',
        'user_pref("font.name.sans-serif.x-western", "Inter");',
        'user_pref("font.name.monospace.x-western", "JetBrainsMono NF");',
        'user_pref("zen.urlbar.behavior", "float");',
        'user_pref("nebula-urlbar-animation", 0);',
        'user_pref("nebula-tab-loading-animation", 0);',
        'user_pref("gfx.canvas.accelerated.cache-size", 256);',
        'user_pref("browser.cache.disk.smart_size.enabled", false);',
        'user_pref("browser.cache.disk.capacity", 2097152);',
        'user_pref("network.dnsCacheEntries", 4000);',
        'user_pref("network.dns.disablePrefetch", false);',
        'user_pref("network.dns.disablePrefetchFromHTTPS", false);',
        'user_pref("network.prefetch-next", true);',
        'user_pref("network.http.speculative-parallel-limit", 6);',
        'user_pref("network.trr.mode", 2);',
        'user_pref("widget.non-native-theme.scrollbar.style", 5);',
        f'user_pref("devtools.theme", "{expected_devtools}");',
        'user_pref("browser.link.open_newwindow", 3);',
        'user_pref("browser.link.open_newwindow.override.external", 3);',
        'user_pref("widget.prefer_windows_on_current_virtual_desktop", false);',
        'user_pref("findbar.entireword", false);',
        'user_pref("browser.startup.homepage", "file:///{{ .chezmoi.homeDir }}/.config/zen/startpage/index.html");',
    ):
        assert expected in text, f"Missing expected pref in user.js.tmpl: {expected}"


def test_zen_better_pdf_css_is_scoped_and_balanced():
    better_pdf = _assert_balanced_css(ZEN_CHROME / "Nebula" / "content" / "Better-pdf.css")
    assert "--natsumi-colors-primary:" in better_pdf
    # Regression: no top-level universal '*' rules evaluated on every web DOM node
    assert not re.search(r"^\*\s*\{", better_pdf, flags=re.M)


def test_zen_custom_keys_and_vimium_stack_engines():
    keys = json.loads((ZEN_PROFILE / "customKeys.json").read_text(encoding="utf-8"))
    for idx in range(1, 6):
        binding = keys[f"zen-workspace-switch-{idx}"]
        assert binding == {"modifiers": "accel,alt", "key": str(idx)}
    assert keys["focusURLBar"] == {"modifiers": "accel", "key": "L"}
    assert "goForwardKb" not in keys and "goBackKb" not in keys

    vimium = json.loads((ZEN_CONFIG / "vimium-options.json").read_text(encoding="utf-8"))
    engines = vimium["searchEngines"]
    for prefix in ("ghs:", "lc:", "cf:", "kt:", "sb:", "pg:", "n4j:", "cve:", "htb:", "dd:"):
        assert prefix in engines, f"Missing Vimium search engine prefix: {prefix}"
    assert vimium["filterLinkHints"] is True
    assert vimium["waitForEnterForFilteredHints"] is True
    assert "unmap '" in vimium["keyMappings"]
    assert "map , visitPreviousTab" in vimium["keyMappings"]
    assert "background: var(--rpn-gold);" in vimium["userDefinedLinkHintCss"]
    assert "vimiumActiveHintMarker" in vimium["userDefinedLinkHintCss"]
    patterns = {r["pattern"] for r in vimium["exclusionRules"]}
    assert "https?://www.youtube.com/watch*" in patterns
    assert "https?://github.com/*" in patterns

    vimium_c = json.loads((ZEN_CONFIG / "vimium-c-options.json").read_text(encoding="utf-8"))
    assert vimium_c["name"] == "Vimium C"
    assert vimium_c["filterLinkHints"] is True
    assert vimium_c["waitForEnter"] is False
    assert vimium_c["mouseReachable"] is False
    assert vimium_c["linkHintCharacters"] == "fjdkslagh"
    assert "map f LinkHints.activate useFilter=true evenIf=17" in vimium_c["keyMappings"]
    assert "excludeOnHost=" in vimium_c["keyMappings"]
    assert "map s LinkHints.activate useFilter=false evenIf=17" in vimium_c["keyMappings"]
    assert "map , visitPreviousTab" in vimium_c["keyMappings"]
    assert "unmap '" in vimium_c["keyMappings"]
    assert "/* #omni */" in vimium_c["userDefinedCss"]
    assert "/* #find */" in vimium_c["userDefinedCss"]
    for prefix in ("ghs:", "lc:", "cf:", "kt:", "sb:", "pg:", "n4j:", "cve:", "htb:", "dd:"):
        assert prefix in vimium_c["searchEngines"], f"Missing Vimium C search engine prefix: {prefix}"
    c_patterns = {r["pattern"] for r in vimium_c["exclusionRules"]}
    assert ":https://www.youtube.com/watch" in c_patterns
    assert ":https://github.com/" in c_patterns


def test_zen_startpage_offline_palette_and_no_emojis(palette, allowed_hexes):
    html = (ZEN_CONFIG / "startpage" / "index.html.tmpl").read_text(encoding="utf-8")

    # Zero external stylesheet/script CDN imports
    assert "https://cdn." not in html
    assert "fonts.googleapis.com" not in html

    # Palette strictness
    used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", html)}
    assert used and used.issubset(allowed_hexes), f"Startpage uses non-palette hex colors: {used - allowed_hexes}"

    # Terminal Dossier markers, active palette badge, Spaces & bare shortcut support (e.g. "tw", "yt", "vite")
    _, expected_badge, _ = ga._palette_identity(palette)
    for marker in (
        "~/zen/startpage",
        f'<span id="palette-label">{expected_badge}</span>',
        "github_user",
        "prompt_user",
        "Dev",
        "Work",
        "Study",
        "Personal",
        "Gemini",
        "DIRECT_LINKS",
        "engine-home",
        "--sp-radius-scale:",
        'data-surface="',
        'data-appearance="',
        "focusSpaceLink",
        'id="ac-menu"',
        "FRECENCY_KEY",
        "buildSuggestions",
        "renderTopSitesOutput",
    ):
        assert marker in html, f"Missing Startpage marker: {marker}"

    # Zero emoji characters (U+1F300..U+1FAFF)
    assert not re.search(r"[\U0001F300-\U0001FAFF]", html), "Startpage must contain zero emojis"


def test_zen_spaces_script_lz4_roundtrip_and_idempotency(tmp_path: pathlib.Path):
    spec = importlib.util.spec_from_file_location("apply_zen_spaces", SPACES_SCRIPT_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    sample = {
        "spaces": [
            {
                "uuid": "{8b103cb8-ccbc-413e-8e5d-0c3a5ab8d2f5}",
                "name": "Space",
                "theme": mod.SMOKED_THEME,
                "containerTabId": 0,
                "hasCollapsedPinnedTabs": False,
            }
        ],
        "tabs": [{"entries": [{"url": "https://github.com/httpSnooow"}]}],
    }

    session_file = tmp_path / "zen-sessions.jsonlz4"
    mod.write_mozlz4(session_file, sample)
    assert mod.read_mozlz4(session_file) == sample

    merged, changes = mod.merge_spaces(sample)
    assert len(merged["spaces"]) == 4
    assert [s["name"] for s in merged["spaces"]] == ["Dev", "Work", "Study", "Personal"]
    assert [s["containerTabId"] for s in merged["spaces"]] == [0, 0, 0, 0]
    assert merged["spaces"][0]["uuid"] == "{8b103cb8-ccbc-413e-8e5d-0c3a5ab8d2f5}"
    assert changes

    # Migrating previously isolated spaces (1..4) back to shared default container (0)
    isolated = json.loads(json.dumps(merged))
    for idx, space in enumerate(isolated["spaces"], start=1):
        space["containerTabId"] = idx
    reset_merged, reset_changes = mod.merge_spaces(isolated)
    assert [s["containerTabId"] for s in reset_merged["spaces"]] == [0, 0, 0, 0]
    assert len(reset_changes) == 4

    # Second pass must be idempotent
    merged_again, changes_again = mod.merge_spaces(merged)
    assert changes_again == []
    assert merged_again == merged


def test_zen_search_engines_merge_schema_and_idempotency(tmp_path: pathlib.Path):
    spec = importlib.util.spec_from_file_location("apply_zen_spaces", SPACES_SCRIPT_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    base_search = {
        "version": 14,
        "engines": [
            {"id": "google", "_name": "Google", "_isConfigEngine": True, "_metaData": {}},
        ],
        "metaData": {"appDefaultEngineId": "google"},
    }

    merged, changes = mod.merge_search_engines(base_search)
    assert changes
    aliases = {e.get("_metaData", {}).get("alias"): e for e in merged["engines"]}
    for required in ("g", "gh", "ghs", "lc", "cf", "kt", "sb", "pg", "n4j", "cve", "htb", "dd", "mdn", "yt", "tw", "r", "tr"):
        assert required in aliases, f"Missing native URL bar shortcut: {required}"

    # Verify UserSearchEngine deserialization schema for Zen 1.26b
    yt = aliases["yt"]
    assert yt["_loadPath"] == "[user]"
    assert "{searchTerms}" in yt["_urls"][0]["template"]

    # Round-trip mozLz40 file write/read
    search_file = tmp_path / "search.json.mozlz4"
    mod.write_mozlz4(search_file, merged)
    assert mod.read_mozlz4(search_file) == merged

    # Second pass must be idempotent
    merged_again, changes_again = mod.merge_search_engines(merged)
    assert changes_again == []
    assert merged_again == merged


def test_zen_space_routing_external_links_idempotency(tmp_path: pathlib.Path):
    spec = importlib.util.spec_from_file_location("apply_zen_spaces", SPACES_SCRIPT_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # Fresh profile (no zen-space-routing.jsonlz4 yet)
    merged, changes = mod.merge_space_routing(None)
    assert merged == {"routes": [], "defaultRouteExternal": "most-recent-space"}
    assert len(changes) == 1

    # Existing custom routes are preserved when overriding little-window default
    existing = {
        "routes": [{"id": "r1", "reference": "github.com", "openIn": "{8b103cb8}", "matchType": "contains"}],
        "defaultRouteExternal": "little-window",
    }
    updated, update_changes = mod.merge_space_routing(existing)
    assert updated["routes"] == existing["routes"]
    assert updated["defaultRouteExternal"] == "most-recent-space"
    assert len(update_changes) == 1

    # Second pass must be idempotent
    again, again_changes = mod.merge_space_routing(updated)
    assert again == updated
    assert again_changes == []

    # End-to-end --routing-only CLI roundtrip (creates mozLz40 file without needing zen-sessions.jsonlz4)
    rc = mod.main(["--routing-only", "--profile", str(tmp_path)])
    assert rc == 0
    routing_file = tmp_path / "zen-space-routing.jsonlz4"
    assert routing_file.exists()
    assert mod.read_mozlz4(routing_file) == {"routes": [], "defaultRouteExternal": "most-recent-space"}
    assert mod.main(["--routing-only", "--profile", str(tmp_path)]) == 0
