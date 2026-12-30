"""Validation tests for out-of-git runtime corner overlay (scripts/sync_corners.py)."""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import palette_lib as pl  # noqa: E402
import palette_targets as pt  # noqa: E402
import sync_corners as sc  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _setup_sandbox(tmp_path: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    """Create isolated repo copy + fake $HOME (with Flow Launcher, CopyQ & Zen runtime dirs)."""
    repo = tmp_path / "repo"
    fake_home = tmp_path / "home"
    for rel in [t.rel for t in sc.TARGETS]:
        src = REPO_ROOT / rel
        out = repo / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, out)

    # Pre-seed rendered GlazeWM config + Scoop/Zen runtime dirs in fake_home
    glaze_tmpl = (repo / "home/dot_glzr/glazewm/config.yaml.tmpl").read_text(encoding="utf-8")
    glaze_rendered = glaze_tmpl.replace("{{ .chezmoi.homeDir }}", str(fake_home).replace("\\", "/")).replace(
        "{{ .chezmoi.workingTree }}", str(repo).replace("\\", "/")
    )
    glaze_dst = fake_home / ".glzr/glazewm/config.yaml"
    glaze_dst.parent.mkdir(parents=True, exist_ok=True)
    glaze_dst.write_text(glaze_rendered, encoding="utf-8")

    (fake_home / "scoop/persist/flow-launcher/UserData/Themes").mkdir(parents=True, exist_ok=True)
    (fake_home / "scoop/apps/copyq/current/config/copyq/themes").mkdir(parents=True, exist_ok=True)
    (fake_home / "AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/chrome").mkdir(parents=True, exist_ok=True)
    return repo, fake_home


def test_repo_baseline_is_clean_rounded_and_no_tracked_state_file():
    assert not (REPO_ROOT / "home/dot_config/colors/corners.json").exists()
    assert sc.main(["--root", str(REPO_ROOT), "--check"]) == 0


def test_runtime_overlay_never_dirties_repo_and_roundtrips_byte_for_byte(tmp_path: pathlib.Path):
    repo, fake_home = _setup_sandbox(tmp_path)
    repo_snapshot = {t.rel: (repo / t.rel).read_bytes() for t in sc.TARGETS}

    # Establish rounded baseline in fake_home first
    assert sc.main(["--root", str(repo), "--home", str(fake_home), "--set", "rounded", "--apply", "--files-only"]) == 0
    assert sc.load_corner_style(fake_home) == "rounded"

    # Snapshot runtime files in rounded mode
    runtime_paths = {
        "glaze": fake_home / ".glzr/glazewm/config.yaml",
        "tacky": fake_home / ".config/tacky-borders/config.yaml",
        "yasb_css": fake_home / ".config/yasb/styles.css",
        "yasb_cfg": fake_home / ".config/yasb/config.yaml",
        "winanim": fake_home / ".glzr/window-animations/config.json",
        "flow": fake_home / "scoop/persist/flow-launcher/UserData/Themes/Rose Pine Nebula.xaml",
        "copyq_css": fake_home / ".config/copyq/nebula-items.css",
        "copyq_scoop_css": fake_home / "scoop/apps/copyq/current/config/copyq/themes/nebula-items.css",
        "copyq_ini": fake_home / ".config/copyq/rose-pine-nebula.ini",
        "windhawk": sc.windhawk_runtime_path(fake_home),
        "vencord": fake_home / "AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css",
        "vscode": fake_home / ".config/vscode/custom.css",
        "zen": fake_home / "AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/chrome/rose-pine-nebula.css",
        "startpage": fake_home / ".config/zen/startpage/index.html",
    }
    rounded_runtime = {k: p.read_bytes() for k, p in runtime_paths.items()}

    # Toggle to square (runtime-only!)
    assert sc.main(["--root", str(repo), "--home", str(fake_home), "--toggle", "--apply", "--files-only"]) == 0
    assert sc.load_corner_style(fake_home) == "square"
    assert (fake_home / ".config/colors/corners.local.json").is_file()

    # CRITICAL: Repo files MUST remain 100% untouched (zero git dirt!)
    for target in sc.TARGETS:
        assert (repo / target.rel).read_bytes() == repo_snapshot[target.rel], (
            f"Repo file {target.rel} was modified during runtime corner toggle!"
        )

    # Assert every runtime file switched to square cleanly
    glaze = runtime_paths["glaze"].read_text(encoding="utf-8")
    assert glaze.count('style: "square"') == 2 and "{{ .chezmoi" not in glaze

    tacky = runtime_paths["tacky"].read_text(encoding="utf-8")
    assert "\n  border_radius: Square\n" in tacky
    assert tacky.count("\n    border_radius: Square\n") == 2

    yasb_css = runtime_paths["yasb_css"].read_text(encoding="utf-8")
    assert "border-radius: 10px;" not in yasb_css and yasb_css.count("border-radius: 0px;") == 8

    yasb_cfg = runtime_paths["yasb_cfg"].read_text(encoding="utf-8")
    assert "round_corners: true" not in yasb_cfg and yasb_cfg.count("        round_corners: false") == 8

    winanim = json.loads(runtime_paths["winanim"].read_text(encoding="utf-8"))
    assert winanim["roundedCorners"] is False

    flow_text = runtime_paths["flow"].read_text(encoding="utf-8")
    assert ET.fromstring(flow_text).tag.endswith("ResourceDictionary")
    assert '<CornerRadius x:Key="ItemRadius">0</CornerRadius>' in flow_text

    copyq_ini = runtime_paths["copyq_ini"].read_text(encoding="utf-8")
    assert "border-radius: 6px" not in copyq_ini
    main_win = re.search(r"QMainWindow#MainWindow\s*\{([^}]*)\}", copyq_ini)
    assert main_win and "border-radius" not in main_win.group(1)
    assert runtime_paths["copyq_css"].read_bytes() == runtime_paths["copyq_scoop_css"].read_bytes()

    wh = json.loads(runtime_paths["windhawk"].read_text(encoding="utf-8"))
    assert "Radius=0" in wh["mods"]["windows-11-notification-center-styler"]["styleConstants"]
    assert "CornerRadius=0" in wh["mods"]["windows-11-start-menu-styler"]["controlStyles"][0]["styles"]
    assert "CornerRadius=0" in wh["mods"]["windows-11-file-explorer-styler"]["controlStyles"][1]["styles"]
    assert "CornerRadius=0" in wh["mods"]["windows-11-taskbar-styler"]["styleConstants"]
    assert "ElementCornerRadius=0" in wh["mods"]["windows-11-taskbar-styler"]["styleConstants"]
    assert wh["mods"]["taskbar-elastic-pill"]["strings"]["Pill.PillRadius"] == "0"
    assert wh["mods"]["winui-context-menu-animation"]["dwords"]["cornerRadius.radius"] == 0
    assert wh["mods"]["winui-context-menu-animation"]["dwords"]["cornerRadius.smallRadius"] == 0
    assert wh["mods"]["modern-run-dialog-ui"]["dwords"]["appearanceGroup.customCornerRadius"] == 0
    assert wh["mods"]["modern-run-dialog-ui"]["strings"]["appearanceGroup.innerCornerRadius"] == "0"

    assert "--rp-radius-scale: 0;" in runtime_paths["vencord"].read_text(encoding="utf-8")
    assert "--rp-radius-scale: 0;" in runtime_paths["vscode"].read_text(encoding="utf-8")
    assert "--rpn-radius-scale: 0;" in runtime_paths["zen"].read_text(encoding="utf-8")
    assert "--sp-radius-scale: 0;" in runtime_paths["startpage"].read_text(encoding="utf-8")

    # Toggle back to rounded -> exact byte-for-byte restoration on every runtime file
    assert sc.main(["--root", str(repo), "--home", str(fake_home), "--toggle", "--apply", "--files-only"]) == 0
    assert sc.load_corner_style(fake_home) == "rounded"
    for k, p in runtime_paths.items():
        assert p.read_bytes() == rounded_runtime[k], f"Runtime roundtrip byte drift on {k}"


def test_filter_non_corner_drift_ignores_pure_corner_diffs_and_blocks_real_edits(tmp_path: pathlib.Path):
    repo, fake_home = _setup_sandbox(tmp_path)
    assert sc.main(["--root", str(repo), "--home", str(fake_home), "--set", "square", "--apply", "--files-only"]) == 0

    # All corner-managed $HOME files in square mode must filter down to EMPTY (no genuine drift)
    corner_home_rels = [
        ".glzr/glazewm/config.yaml",
        ".config/tacky-borders/config.yaml",
        ".config/yasb/styles.css",
        ".config/yasb/config.yaml",
        ".glzr/window-animations/config.json",
        ".config/copyq/nebula-items.css",
        ".config/copyq/rose-pine-nebula.ini",
        ".config/vscode/custom.css",
        "AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css",
        "AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/chrome/rose-pine-nebula.css",
        ".config/zen/startpage/index.html",
    ]
    assert sc.filter_non_corner_drift(repo, fake_home, corner_home_rels) == []

    # Now make a genuine manual edit in yasb/styles.css + include an unrelated drifted file
    yasb_css = fake_home / ".config/yasb/styles.css"
    yasb_css.write_text(yasb_css.read_text(encoding="utf-8") + "\n/* manual edit */\n", encoding="utf-8")
    genuine = sc.filter_non_corner_drift(repo, fake_home, [".config/yasb/styles.css", ".wezterm.lua", ".config/yasb/config.yaml"])
    assert genuine == [".config/yasb/styles.css", ".wezterm.lua"]


def test_windhawk_renderer_respects_square_and_rounded():
    p = pl.load_palette(REPO_ROOT / "home" / "dot_config" / "colors" / "palette.yaml")
    sq = json.loads(pt.render_windhawk_theme_json("", p, corner_style="square"))
    rd = json.loads(pt.render_windhawk_theme_json("", p, corner_style="rounded"))
    assert "Radius=0" in sq["mods"]["windows-11-notification-center-styler"]["styleConstants"]
    assert "Radius=10" in rd["mods"]["windows-11-notification-center-styler"]["styleConstants"]
    assert "CornerRadius=0" in sq["mods"]["windows-11-file-explorer-styler"]["controlStyles"][1]["styles"]
    assert "CornerRadius=8" in rd["mods"]["windows-11-file-explorer-styler"]["controlStyles"][1]["styles"]
    assert "CornerRadius=0" in sq["mods"]["windows-11-taskbar-styler"]["styleConstants"]
    assert "CornerRadius=12" in rd["mods"]["windows-11-taskbar-styler"]["styleConstants"]
    assert "ElementCornerRadius=0" in sq["mods"]["windows-11-taskbar-styler"]["styleConstants"]
    assert "ElementCornerRadius=8" in rd["mods"]["windows-11-taskbar-styler"]["styleConstants"]
    assert sq["mods"]["taskbar-elastic-pill"]["strings"]["Pill.PillRadius"] == "0"
    assert rd["mods"]["taskbar-elastic-pill"]["strings"]["Pill.PillRadius"] == "2"
    assert sq["mods"]["winui-context-menu-animation"]["dwords"]["cornerRadius.radius"] == 0
    assert rd["mods"]["winui-context-menu-animation"]["dwords"]["cornerRadius.radius"] == 8
    assert sq["mods"]["modern-run-dialog-ui"]["dwords"]["appearanceGroup.customCornerRadius"] == 0
    assert rd["mods"]["modern-run-dialog-ui"]["dwords"]["appearanceGroup.customCornerRadius"] == 10
    assert sq["mods"]["modern-run-dialog-ui"]["strings"]["appearanceGroup.innerCornerRadius"] == "0"
    assert rd["mods"]["modern-run-dialog-ui"]["strings"]["appearanceGroup.innerCornerRadius"] == "6"


def test_palette_switcher_and_native_helpers_wired_to_local_state():
    glaze = (REPO_ROOT / "home/dot_glzr/glazewm/config.yaml.tmpl").read_text(encoding="utf-8")
    assert 'bindings: ["alt+ctrl+t"]' not in glaze
    assert "glazewm-palette-switcher.exe" in glaze

    switcher = (REPO_ROOT / "tools/glzr/palette-switcher/src/SwitcherForm.cs").read_text(encoding="utf-8")
    for marker in ("sync_corners.py", "ToggleCornersAsync", "_cornerToggleRect", "Keys.B"):
        assert marker in switcher, f"SwitcherForm.cs missing corner toggle wiring: {marker}"

    for helper_rel in (
        "tools/glzr/power-menu/src/PowerMenuForm.cs",
        "tools/glzr/palette-switcher/src/SwitcherForm.cs",
        "home/dot_config/copyq/copyq-geom.c",
    ):
        src = (REPO_ROOT / helper_rel).read_text(encoding="utf-8")
        assert "corners.local.json" in src, f"{helper_rel} missing corners.local.json corner preference hook"

    hook = (REPO_ROOT / "home/.chezmoiscripts/run_after_zz99_apply-corners.ps1.tmpl").read_text(encoding="utf-8")
    assert "corners.local.json" in hook and "DOTFILES_SKIP_CORNERS" in hook


def test_corner_toggle_preserves_active_local_palette(tmp_path: pathlib.Path):
    import palette_runtime as pr
    import sync_palette as sp

    repo, fake_home = _setup_sandbox(tmp_path)
    # Copy palettes dir + baseline palette.yaml and pin sandbox repo to gruvbox-dark
    palettes_src = REPO_ROOT / "home/dot_config/colors/palettes"
    shutil.copytree(palettes_src, repo / "home/dot_config/colors/palettes")
    shutil.copy2(palettes_src / "gruvbox-dark.yaml", repo / "home/dot_config/colors/palette.yaml")
    # Re-render the sandbox's corner targets to gruvbox-dark baseline
    corner_rels = {t.rel for t in sc.TARGETS}
    sub_targets = [t for t in pt.TARGETS if t.rel in corner_rels]
    assert sp.main(["--root", str(repo), "--use", "gruvbox-dark"], targets=sub_targets) == 0
    # Re-seed rendered GlazeWM config from gruvbox-dark baseline
    glaze_tmpl = (repo / "home/dot_glzr/glazewm/config.yaml.tmpl").read_text(encoding="utf-8")
    glaze_rendered = glaze_tmpl.replace("{{ .chezmoi.homeDir }}", str(fake_home).replace("\\", "/"))
    (fake_home / ".glzr/glazewm/config.yaml").write_text(glaze_rendered, encoding="utf-8")

    everforest = pl.load_palette(repo / "home/dot_config/colors/palettes/everforest-dark.yaml")
    gruvbox = pl.load_palette(repo / "home/dot_config/colors/palettes/gruvbox-dark.yaml")
    repo_snapshot = {t.rel: (repo / t.rel).read_bytes() for t in sc.TARGETS}

    # Activate everforest-dark at runtime (rounded)
    assert pr.apply_runtime(repo, "everforest-dark", home_dir=fake_home, files_only=True, write_state=True, targets=sub_targets) == 0

    # Toggle corners to square -> MUST preserve everforest-dark colors, NEVER revert to gruvbox-dark!
    assert sc.main(["--root", str(repo), "--home", str(fake_home), "--toggle", "--apply", "--files-only"]) == 0
    assert sc.load_corner_style(fake_home) == "square"

    yasb_css = (fake_home / ".config/yasb/styles.css").read_text(encoding="utf-8")
    assert everforest["accent"]["rose"] in yasb_css
    assert gruvbox["accent"]["rose"] not in yasb_css
    assert yasb_css.count("border-radius: 0px;") == 8

    tacky = (fake_home / ".config/tacky-borders/config.yaml").read_text(encoding="utf-8")
    assert everforest["accent"]["rose"] in tacky
    assert gruvbox["accent"]["rose"] not in tacky
    assert "\n  border_radius: Square\n" in tacky

    flow = (fake_home / "scoop/persist/flow-launcher/UserData/Themes/Rose Pine Nebula.xaml").read_text(encoding="utf-8")
    assert everforest["accent"]["rose"].lower() in flow.lower()
    assert '<CornerRadius x:Key="ItemRadius">0</CornerRadius>' in flow

    wh = json.loads(sc.windhawk_runtime_path(fake_home).read_text(encoding="utf-8"))
    assert wh["palette_name"] == "Everforest Dark"
    assert "Radius=0" in wh["mods"]["windows-11-notification-center-styler"]["styleConstants"]

    # Toggle back to rounded -> STILL preserves everforest-dark and repo stays untouched
    assert sc.main(["--root", str(repo), "--home", str(fake_home), "--toggle", "--apply", "--files-only"]) == 0
    assert sc.load_corner_style(fake_home) == "rounded"
    assert everforest["accent"]["rose"] in (fake_home / ".config/yasb/styles.css").read_text(encoding="utf-8")
    assert gruvbox["accent"]["rose"] not in (fake_home / ".config/yasb/styles.css").read_text(encoding="utf-8")
    for target in sc.TARGETS:
        assert (repo / target.rel).read_bytes() == repo_snapshot[target.rel]


def test_corner_toggle_atomic_when_palette_json_corrupt(tmp_path: pathlib.Path, capsys):
    repo, fake_home = _setup_sandbox(tmp_path)
    sc.write_corner_style("rounded", fake_home)
    pal_state = fake_home / ".config/colors/palette.local.json"
    pal_state.parent.mkdir(parents=True, exist_ok=True)
    pal_state.write_text("{corrupt palette json", encoding="utf-8")

    rc = sc.main(["--root", str(repo), "--home", str(fake_home), "--toggle", "--apply", "--files-only"])
    err = capsys.readouterr().err
    assert rc == 1
    assert "palette" in err.lower()
    # corners.local.json must NOT have been mutated to square on failure
    assert sc.load_corner_style(fake_home) == "rounded"
