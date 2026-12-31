"""Tests for out-of-git palette runtime overlay (scripts/palette_runtime.py & sync_palette.py)."""

from __future__ import annotations

import json
import pathlib
import shutil
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import palette_lib as pl  # noqa: E402
import palette_runtime as pr  # noqa: E402
import palette_targets as pt  # noqa: E402
import sync_corners as sc  # noqa: E402
import sync_palette as sp  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("overlay", ["palette", "corners"])
def test_work_overlays_leave_vencord_untouched(tmp_path, overlay):
    cfg = tmp_path / ".config/chezmoi/chezmoi.toml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text('[data]\nprofile = "work"\n', encoding="utf-8")
    rel = "AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css"
    theme = tmp_path / rel
    theme.parent.mkdir(parents=True)
    theme.write_bytes(b"local")
    if overlay == "palette":
        targets = [t for t in pt.TARGETS if t.rel == f"home/{rel}"]
        assert targets
        assert pr.apply_runtime(REPO_ROOT, "gruvbox-dark", home_dir=tmp_path, files_only=True, targets=targets) == 0
    else:
        targets = tuple(t for t in sc.TARGETS if t.rel == f"home/{rel}")
        assert targets
        assert sc.apply_runtime(REPO_ROOT, "square", home_dir=tmp_path, files_only=True, targets=targets) == 0
    assert theme.read_bytes() == b"local"
    assert rel not in pr.load_runtime_hashes(tmp_path)


def _setup_sandbox(tmp_path: pathlib.Path, *, full_optional_dirs: bool = True) -> tuple[pathlib.Path, pathlib.Path]:
    """Create an isolated repo pinned to gruvbox-dark baseline + fake $HOME."""
    repo = tmp_path / "repo"
    fake_home = tmp_path / "home"
    fake_home.mkdir(parents=True, exist_ok=True)

    # Copy palettes dir + active palette.yaml
    palettes_src = REPO_ROOT / "home" / "dot_config" / "colors" / "palettes"
    palettes_dst = repo / "home" / "dot_config" / "colors" / "palettes"
    shutil.copytree(palettes_src, palettes_dst)
    shutil.copy2(palettes_src / "gruvbox-dark.yaml", repo / "home" / "dot_config" / "colors" / "palette.yaml")

    # Copy fastfetch ghost.png for ghost-halfblock.txt renderer
    ghost_png = REPO_ROOT / "home" / "dot_config" / "fastfetch" / "images" / "ghost.png"
    if ghost_png.is_file():
        dst_ghost = repo / "home" / "dot_config" / "fastfetch" / "images" / "ghost.png"
        dst_ghost.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ghost_png, dst_ghost)

    # Copy all palette targets + IDE/PowerShell templates + yasb/config.yaml (corner-only target)
    ps_modules = [
        p.relative_to(REPO_ROOT).as_posix()
        for p in sorted((REPO_ROOT / "home" / ".chezmoitemplates" / "powershell").glob("*.ps1"))
    ]
    rels = (
        [t.rel for t in pt.TARGETS]
        + list(pr.IDE_SETTINGS_TMPL_RELS)
        + list(pr.PS_PROFILE_TMPL_RELS)
        + ps_modules
        + [
            "home/readonly_Documents/WindowsPowerShell/profile.ps1",
            "home/dot_config/yasb/config.yaml",
        ]
    )
    for rel in rels:
        src = REPO_ROOT / rel
        if src.is_file():
            out = repo / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, out)

    # Normalize sandbox repo deterministically to gruvbox-dark + rounded baseline
    assert sp.main(["--root", str(repo), "--use", "gruvbox-dark"]) == 0
    assert sc.main(["--root", str(repo), "--check"]) == 0

    if full_optional_dirs:
        (fake_home / "scoop/apps/btop/current/themes").mkdir(parents=True, exist_ok=True)
        (fake_home / "scoop/persist/flow-launcher/UserData/Themes").mkdir(parents=True, exist_ok=True)
        (fake_home / "scoop/apps/copyq/current/config/copyq/themes").mkdir(parents=True, exist_ok=True)
        (fake_home / "scoop/persist/mpv/portable_config").mkdir(parents=True, exist_ok=True)
        (fake_home / "scoop/persist/sioyek").mkdir(parents=True, exist_ok=True)
        (fake_home / "AppData/Local/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState").mkdir(parents=True, exist_ok=True)
        (fake_home / "AppData/Local/Packages/Microsoft.CommandPalette_8wekyb3d8bbwe/LocalState").mkdir(parents=True, exist_ok=True)
        (fake_home / "AppData/Roaming/zen/Profiles/primary.Default (release)/chrome").mkdir(parents=True, exist_ok=True)
        (fake_home / "AppData/Roaming/zen/Profiles/secondary.Default (test)/chrome").mkdir(parents=True, exist_ok=True)
        codex_dir = fake_home / ".codex"
        codex_dir.mkdir(parents=True, exist_ok=True)
        (codex_dir / "config.toml").write_text(
            '[desktop.appearanceDarkChromeTheme]\n'
            'accent = "#fe8019"\n'
            'ink = "#ebdbb2"\n'
            'surface = "#1d2021"\n\n'
            '[desktop.appearanceDarkChromeTheme.semanticColors]\n'
            'diffAdded = "#b8bb26"\n'
            'diffRemoved = "#fb4934"\n'
            'skill = "#d3869b"\n',
            encoding="utf-8",
        )

    return repo, fake_home


def test_local_state_roundtrip_and_corrupt_json(tmp_path: pathlib.Path):
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    assert pr.load_local_preset(fake_home) is None

    state_file = pr.write_local_preset("everforest-dark", fake_home)
    assert state_file == fake_home / ".config" / "colors" / "palette.local.json"
    assert json.loads(state_file.read_text(encoding="utf-8")) == {"preset": "everforest-dark"}
    assert pr.load_local_preset(fake_home) == "everforest-dark"

    # Corrupt JSON raises PaletteError
    state_file.write_text("{bad json", encoding="utf-8")
    with pytest.raises(pl.PaletteError):
        pr.load_local_preset(fake_home)

    # Empty/invalid preset name raises PaletteError
    state_file.write_text('{"preset": "../escape"}', encoding="utf-8")
    with pytest.raises(pl.PaletteError):
        pr.load_local_preset(fake_home)


def test_apply_runtime_zero_repo_dirt_and_deploys_home_extras_codex(tmp_path: pathlib.Path):
    repo, fake_home = _setup_sandbox(tmp_path, full_optional_dirs=True)
    repo_files = [p for p in repo.rglob("*") if p.is_file()]
    repo_snapshot = {p.relative_to(repo): p.read_bytes() for p in repo_files}

    everforest = pl.load_palette(repo / "home/dot_config/colors/palettes/everforest-dark.yaml")

    rc = sp.main([
        "--root", str(repo),
        "--home", str(fake_home),
        "--set", "everforest-dark",
        "--apply-runtime",
        "--files-only",
    ])
    assert rc == 0

    # CRITICAL: zero files inside repo were modified or added
    repo_files_after = [p for p in repo.rglob("*") if p.is_file()]
    assert {p.relative_to(repo) for p in repo_files_after} == set(repo_snapshot.keys())
    for rel_path, before_bytes in repo_snapshot.items():
        assert (repo / rel_path).read_bytes() == before_bytes, f"Repo file {rel_path} was mutated!"

    # Local state + deployed palette.yaml
    assert pr.load_local_preset(fake_home) == "everforest-dark"
    deployed_pal = pl.load_palette(fake_home / ".config/colors/palette.yaml")
    assert deployed_pal["accent"]["rose"] == everforest["accent"]["rose"]

    # Every home/ target deployed (excluding .chezmoitemplates/ partials which expand into IDEs & PowerShell profiles)
    home_targets = [t for t in pt.TARGETS if t.rel.startswith("home/")]
    assert len(home_targets) == 40
    for t in home_targets:
        if t.rel == pr.IDE_SHARED_TEMPLATE_REL:
            for ide_rel in pr.IDE_SETTINGS_TMPL_RELS:
                dst = pr._home_target_path(ide_rel, fake_home)
                assert dst is not None and dst.is_file(), f"Missing runtime IDE target for {ide_rel}: {dst}"
                txt = dst.read_text(encoding="utf-8")
                assert "{{" not in txt and "}}" not in txt, f"Unexpanded template tag in {dst}"
            continue
        if t.rel == pr.PS_THEME_TEMPLATE_REL:
            for ps_rel in pr.PS_PROFILE_TMPL_RELS:
                dst = pr._home_target_path(ps_rel, fake_home)
                assert dst is not None and dst.is_file(), f"Missing runtime PS profile for {ps_rel}: {dst}"
                txt = dst.read_text(encoding="utf-8")
                assert "{{" not in txt and "}}" not in txt, f"Unexpanded template tag in {dst}"
                assert everforest["accent"]["rose"] in txt
            continue
        dst = pr._home_target_path(t.rel, fake_home)
        assert dst is not None and dst.is_file(), f"Missing runtime target for {t.rel}: {dst}"
        if t.rel.endswith(".tmpl"):
            txt = dst.read_text(encoding="utf-8")
            assert "{{" not in txt and "}}" not in txt, f"Unexpanded template tag in {dst}"

    # Verify JSON/YAML/config content has Everforest accent and valid template paths
    code_settings = (fake_home / "AppData/Roaming/Code/User/settings.json").read_text(encoding="utf-8")
    assert everforest["accent"]["rose"] in code_settings
    glaze_cfg = (fake_home / ".glzr/glazewm/config.yaml").read_text(encoding="utf-8")
    assert everforest["extra"]["border_inactive"] in glaze_cfg
    assert str(fake_home).replace("\\", "/") in glaze_cfg

    # Verify extras/ targets deployed
    btop_theme = (fake_home / "scoop/apps/btop/current/themes/rose-pine-nebula.theme").read_text(encoding="utf-8")
    assert everforest["accent"]["rose"] in btop_theme
    flow_xaml = (fake_home / "scoop/persist/flow-launcher/UserData/Themes/Rose Pine Nebula.xaml").read_text(encoding="utf-8")
    assert everforest["accent"]["rose"].lower() in flow_xaml.lower()
    wt_text = (fake_home / "AppData/Local/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json").read_text(encoding="utf-8")
    assert json.loads(pt.extract_jsonc_value(wt_text, ["profiles", "defaults", "cursorColor"])).lower() == everforest["extra"]["cursor"].lower()
    cmdpal_json = json.loads((fake_home / "AppData/Local/Packages/Microsoft.CommandPalette_8wekyb3d8bbwe/LocalState/settings.json").read_text(encoding="utf-8"))
    assert isinstance(cmdpal_json["CustomThemeColor"], dict)
    assert (cmdpal_json["CustomThemeColor"]["R"], cmdpal_json["CustomThemeColor"]["G"], cmdpal_json["CustomThemeColor"]["B"]) == pl.parse_hex(everforest["base"]["surface"])
    mpv_conf = (fake_home / "scoop/persist/mpv/portable_config/mpv.conf").read_text(encoding="utf-8")
    assert everforest["base"]["background"] in mpv_conf
    sioyek_cfg = (fake_home / "scoop/persist/sioyek/prefs_user.config").read_text(encoding="utf-8")
    assert "@palette:start" in sioyek_cfg

    # Runtime Windows/Windhawk artifacts in AppData/Local/chezmoi-theme-sync
    sync_dir = pr.runtime_sync_dir(fake_home)
    win_rt = json.loads((sync_dir / "windows-theme.runtime.json").read_text(encoding="utf-8"))
    assert win_rt["palette_name"] == "Everforest Dark"
    assert win_rt["msstyles_recolor"]["palette"]["accent"]["rose"].lower() == everforest["accent"]["rose"].lower()
    assert (sync_dir / "Custom.runtime.theme").is_file()
    wh_rt = json.loads((sync_dir / "windhawk-theme.runtime.json").read_text(encoding="utf-8"))
    assert wh_rt["palette_name"] == "Everforest Dark"

    # Mirrors & Codex Desktop
    assert (fake_home / "scoop/apps/copyq/current/config/copyq/themes/nebula-items.css").read_bytes() == (
        fake_home / ".config/copyq/nebula-items.css"
    ).read_bytes()
    assert (fake_home / "AppData/Roaming/zen/Profiles/secondary.Default (test)/chrome/rose-pine-nebula.css").read_bytes() == (
        fake_home / "AppData/Roaming/zen/Profiles/primary.Default (release)/chrome/rose-pine-nebula.css"
    ).read_bytes()
    assert (fake_home / "AppData/Roaming/zen/Profiles/secondary.Default (test)/user.js").read_bytes() == (
        fake_home / "AppData/Roaming/zen/Profiles/primary.Default (release)/user.js"
    ).read_bytes()
    codex_toml = (fake_home / ".codex/config.toml").read_text(encoding="utf-8")
    assert f'accent = "{everforest["accent"]["rose"]}"' in codex_toml
    assert f'surface = "{everforest["base"]["background"]}"' in codex_toml


def test_apply_runtime_composes_square_corners_single_pass(tmp_path: pathlib.Path):
    repo, fake_home = _setup_sandbox(tmp_path, full_optional_dirs=True)
    sc.write_corner_style("square", fake_home)

    tokyo = pl.load_palette(repo / "home/dot_config/colors/palettes/tokyo-night.yaml")
    rc = sp.main([
        "--root", str(repo),
        "--home", str(fake_home),
        "--set", "tokyo-night",
        "--apply-runtime",
        "--files-only",
    ])
    assert rc == 0

    yasb_css = (fake_home / ".config/yasb/styles.css").read_text(encoding="utf-8")
    assert tokyo["accent"]["rose"] in yasb_css
    assert yasb_css.count("border-radius: 0px;") == 8

    tacky = (fake_home / ".config/tacky-borders/config.yaml").read_text(encoding="utf-8")
    assert tokyo["accent"]["rose"] in tacky
    assert "\n  border_radius: Square\n" in tacky

    glaze = (fake_home / ".glzr/glazewm/config.yaml").read_text(encoding="utf-8")
    assert glaze.count('style: "square"') == 2
    assert tokyo["extra"]["border_inactive"] in glaze

    wh = json.loads((pr.runtime_sync_dir(fake_home) / "windhawk-theme.runtime.json").read_text(encoding="utf-8"))
    assert wh["palette_name"] == "Tokyo Night"
    assert "Radius=0" in wh["mods"]["windows-11-notification-center-styler"]["styleConstants"]
    assert "CornerRadius=0" in wh["mods"]["windows-11-taskbar-styler"]["styleConstants"]


def test_apply_runtime_skips_missing_optional_dirs_gracefully(tmp_path: pathlib.Path):
    repo, fake_home = _setup_sandbox(tmp_path, full_optional_dirs=False)
    rc = sp.main([
        "--root", str(repo),
        "--home", str(fake_home),
        "--set", "nord",
        "--apply-runtime",
        "--files-only",
    ])
    assert rc == 0
    assert (fake_home / ".wezterm.lua").is_file()
    assert (pr.runtime_sync_dir(fake_home) / "windows-theme.runtime.json").is_file()
    assert (pr.runtime_sync_dir(fake_home) / "windhawk-theme.runtime.json").is_file()


def test_filter_non_local_drift_handles_palette_corners_and_genuine_edits(tmp_path: pathlib.Path):
    repo, fake_home = _setup_sandbox(tmp_path, full_optional_dirs=True)
    # Deploy corner-only yasb/config.yaml in square mode first, then apply everforest-dark + square
    assert sc.main(["--root", str(repo), "--home", str(fake_home), "--set", "square", "--apply", "--files-only"]) == 0
    assert sp.main([
        "--root", str(repo),
        "--home", str(fake_home),
        "--set", "everforest-dark",
        "--apply-runtime",
        "--files-only",
    ]) == 0

    all_managed_home = [
        pr._home_relative_path(t.rel) for t in pt.TARGETS if t.rel.startswith("home/")
    ] + [".config/colors/palette.yaml", ".config/yasb/config.yaml"]
    all_managed_home = [p for p in all_managed_home if p is not None]
    assert pr.filter_non_local_drift(repo, fake_home, all_managed_home) == []

    # Hand-edit one managed file + include an unrelated drifted file
    yasb_css = fake_home / ".config/yasb/styles.css"
    yasb_css.write_text(yasb_css.read_text(encoding="utf-8") + "\n/* hand edit */\n", encoding="utf-8")
    genuine = pr.filter_non_local_drift(
        repo,
        fake_home,
        [".config/yasb/styles.css", ".wezterm.lua", ".bashrc", ".config/yasb/config.yaml"],
    )
    assert genuine == [".config/yasb/styles.css", ".bashrc"]

    # First-run (absent palette.local.json): falls back to repo baseline
    (fake_home / ".config/colors/palette.local.json").unlink()
    sc.write_corner_style("rounded", fake_home)
    assert sp.main(["--root", str(repo), "--home", str(fake_home), "--apply-runtime", "--files-only"]) == 0
    assert pr.filter_non_local_drift(repo, fake_home, [".wezterm.lua"]) == []
    wez = fake_home / ".wezterm.lua"
    wez.write_text(wez.read_text(encoding="utf-8") + "\n-- manual edit\n", encoding="utf-8")
    assert pr.filter_non_local_drift(repo, fake_home, [".wezterm.lua"]) == [".wezterm.lua"]


def test_list_presets_and_status_reflect_local_override(tmp_path: pathlib.Path, capsys):
    repo, fake_home = _setup_sandbox(tmp_path, full_optional_dirs=False)
    capsys.readouterr()  # clear sandbox setup output
    pr.write_local_preset("everforest-dark", fake_home)

    assert sp.main(["--root", str(repo), "--home", str(fake_home), "--status"]) == 0
    assert capsys.readouterr().out.strip() == "everforest-dark"

    assert sp.main(["--root", str(repo), "--home", str(fake_home), "--list-presets"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "* everforest-dark" in lines
    assert "  gruvbox-dark" in lines


def test_chezmoi_after_hooks_ordering_and_syntax():
    import subprocess

    scripts_dir = REPO_ROOT / "home" / ".chezmoiscripts"
    assert not (REPO_ROOT / "home" / "run_after_99_apply-corners.ps1.tmpl").exists(), (
        "Old run_after_99_apply-corners.ps1.tmpl must be replaced by home/.chezmoiscripts/run_after_zz99_apply-corners.ps1.tmpl"
    )
    pal_hook = scripts_dir / "run_after_zz98_apply-palette.ps1.tmpl"
    cor_hook = scripts_dir / "run_after_zz99_apply-corners.ps1.tmpl"
    extras_hook = scripts_dir / "run_onchange_after_10_deploy-extras.ps1.tmpl"
    glzr_hook = scripts_dir / "run_onchange_after_20_build-glzr.ps1.tmpl"
    os_hook = scripts_dir / "run_onchange_after_30_sync-os-themes.ps1.tmpl"
    for h in (pal_hook, cor_hook, extras_hook, glzr_hook, os_hook):
        assert h.is_file(), f"Missing modular chezmoi hook: {h}"

    # Chezmoi strips run_after_ / run_onchange_after_ and .tmpl, then sorts alphabetically
    order = sorted([
        "10_deploy-extras.ps1",
        "20_build-glzr.ps1",
        "30_sync-os-themes.ps1",
        "zz98_apply-palette.ps1",
        "zz99_apply-corners.ps1",
    ])
    assert order == [
        "10_deploy-extras.ps1",
        "20_build-glzr.ps1",
        "30_sync-os-themes.ps1",
        "zz98_apply-palette.ps1",
        "zz99_apply-corners.ps1",
    ]

    pal_text = pal_hook.read_text(encoding="utf-8")
    assert "DOTFILES_SKIP_PALETTE" in pal_text
    assert "palette.local.json" in pal_text
    assert "--apply-runtime" in pal_text and "--only-if-override" in pal_text
    assert "--files-only" not in pal_text
    assert "$LASTEXITCODE" in pal_text and "Write-Warning" in pal_text

    cor_text = cor_hook.read_text(encoding="utf-8")
    assert "DOTFILES_SKIP_CORNERS" in cor_text
    assert "corners.local.json" in cor_text

    os_text = os_hook.read_text(encoding="utf-8")
    assert "palette.local.json" in os_text
    assert "windows-theme.runtime.json" in os_text
    assert "windhawk-theme.runtime.json" in os_text
    ensure_block = os_text[os_text.index("function Ensure-LocalRuntimeThemeConfigs") : os_text.index("# 1. Native Windows Theme")]
    assert ".ExitCode -ne 0" in ensure_block and "return $false" in ensure_block and "Write-Warning" in ensure_block

    pwsh = shutil.which("pwsh") or shutil.which("powershell")
    if pwsh:
        ps_check = (
            "$errs = $null; "
            "$raw = [Console]::In.ReadToEnd(); "
            "[void][System.Management.Automation.Language.Parser]::ParseInput($raw, [ref]$null, [ref]$errs); "
            "if ($errs.Count -gt 0) { $errs | ForEach-Object { Write-Error $_.Message }; exit 1 }"
        )
        from verify_templates import render_template

        for hook_path in (pal_hook, cor_hook):
            code, rendered, err = render_template(
                "chezmoi", hook_path, ["--override-data", json.dumps({"components": "full"})],
            )
            assert code == 0, err
            res = subprocess.run([pwsh, "-NoProfile", "-Command", ps_check], input=rendered, capture_output=True, text=True, check=False)
            assert res.returncode == 0, f"PS AST error in {hook_path.name}:\n{res.stderr}"


def test_apply_runtime_atomic_when_corners_json_corrupt(tmp_path: pathlib.Path, capsys):
    repo, fake_home = _setup_sandbox(tmp_path, full_optional_dirs=False)
    pr.write_local_preset("gruvbox-dark", fake_home)
    corners_path = fake_home / ".config/colors/corners.local.json"
    corners_path.write_text("{corrupt corners json", encoding="utf-8")
    capsys.readouterr()

    rc = sp.main([
        "--root", str(repo),
        "--home", str(fake_home),
        "--set", "everforest-dark",
        "--apply-runtime",
        "--files-only",
    ])
    err = capsys.readouterr().err
    assert rc == 1
    assert "corners.local.json" in err or "corner" in err.lower()
    # palette.local.json must NOT have been mutated to everforest-dark on failure
    assert pr.load_local_preset(fake_home) == "gruvbox-dark"


def test_filter_and_list_presets_fail_nonzero_on_corrupt_local_state(tmp_path: pathlib.Path, capsys):
    repo, fake_home = _setup_sandbox(tmp_path, full_optional_dirs=False)
    state_path = fake_home / ".config/colors/palette.local.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text("{corrupt palette json", encoding="utf-8")
    capsys.readouterr()

    rc_filter = sp.main([
        "--root", str(repo),
        "--home", str(fake_home),
        "--filter-non-local-drift",
        ".wezterm.lua",
    ])
    err_filter = capsys.readouterr().err
    assert rc_filter == 1
    assert "palette error:" in err_filter

    rc_list = sp.main(["--root", str(repo), "--home", str(fake_home), "--list-presets"])
    err_list = capsys.readouterr().err
    assert rc_list == 1
    assert "palette error:" in err_list


def test_synthesize_light_variant_works_for_all_presets():
    palettes_dir = REPO_ROOT / "home" / "dot_config" / "colors" / "palettes"
    for preset in sorted(palettes_dir.glob("*.yaml")):
        p_dark = pl.load_palette(preset)
        p_light = pl.load_palette(preset, variant="light")
        assert p_light["appearance"] == "light"
        if p_dark["appearance"] == "light":
            assert p_light["base"] == p_dark["base"]
        else:
            assert p_light["base"]["background"] == p_dark["dawn"]["background"]
            assert p_light["base"]["text"] == p_dark["dawn"]["text"]
            assert p_light["accent"]["rose"] == p_dark["dawn"]["rose"]
            assert "(Light)" in p_light["meta"]["name"]
            assert p_light["visual"]["ide_color_theme"] == "Default Light Modern"
            assert p_light["visual"]["icon_theme"] is None
            wh = json.loads(pt.render_windhawk_theme_json("", p_light))
            assert wh["appearance"] == "light"
            assert wh["mods"]["translucent-windows"]["dwords"]["ImmersiveDarkTitle"] == 0
            assert wh["mods"]["alt-tab-flip-3d"]["dwords"]["dimOpacity"] == 12
            assert wh["mods"]["modern-run-dialog-ui"]["strings"]["appearanceGroup.colorMode"] == "light"
            wt = json.loads(pt.render_windows_theme_json("", p_light))
            assert wt["appearance"] == "light"
            assert wt["apps_use_light_theme"] == 1


def test_runtime_light_variant_roundtrip_corners_and_drift_filter(tmp_path: pathlib.Path):
    repo, fake_home = _setup_sandbox(tmp_path, full_optional_dirs=True)
    rc = sp.main([
        "--root", str(repo),
        "--home", str(fake_home),
        "--set", "rose-pine-nebula",
        "--variant", "light",
        "--apply-runtime",
        "--files-only",
    ])
    assert rc == 0
    assert pr.load_local_preset(fake_home) == "rose-pine-nebula"
    assert pr.load_local_variant(fake_home) == "light"

    p_light = pl.load_palette(repo / "home/dot_config/colors/palettes/rose-pine-nebula.yaml", variant="light")
    wez = (fake_home / ".wezterm.lua").read_text(encoding="utf-8")
    assert p_light["base"]["background"] in wez.lower()

    wh = json.loads((pr.runtime_sync_dir(fake_home) / "windhawk-theme.runtime.json").read_text(encoding="utf-8"))
    assert wh["appearance"] == "light"

    # Toggle corners to square -> MUST preserve light variant
    assert sc.main(["--root", str(repo), "--home", str(fake_home), "--set", "square", "--apply", "--files-only"]) == 0
    wh_sq = json.loads((pr.runtime_sync_dir(fake_home) / "windhawk-theme.runtime.json").read_text(encoding="utf-8"))
    assert wh_sq["appearance"] == "light"
    assert wh_sq["mods"]["modern-run-dialog-ui"]["dwords"]["appearanceGroup.customCornerRadius"] == 0

    all_managed_home = [
        pr._home_relative_path(t.rel) for t in pt.TARGETS if t.rel.startswith("home/")
    ] + [".config/colors/palette.yaml", ".config/yasb/config.yaml"]
    all_managed_home = [p for p in all_managed_home if p is not None]
    assert pr.filter_non_local_drift(repo, fake_home, all_managed_home) == []

    # Toggle variant back to dark -> palette.local.json omits variant key cleanly
    assert sp.main([
        "--root", str(repo),
        "--home", str(fake_home),
        "--toggle-variant",
        "--apply-runtime",
        "--files-only",
    ]) == 0
    assert pr.load_local_variant(fake_home) == "dark"
    raw_state = json.loads((fake_home / ".config/colors/palette.local.json").read_text(encoding="utf-8"))
    assert raw_state == {"preset": "rose-pine-nebula"}

