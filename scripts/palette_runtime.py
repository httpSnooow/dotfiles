"""Out-of-git runtime palette deployment and local drift filtering.

Active local palette preference lives outside Git in
``~/.config/colors/palette.local.json`` (mirroring ``corners.local.json`` and
``wallpapers.local.json``). The Git working tree remains clean on its canonical
baseline palette (including ``README.md`` and the 14 showcase SVGs).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import palette_lib as pl
import palette_targets as pt

LOCAL_STATE_REL = Path(".config") / "colors" / "palette.local.json"
PRESET_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
CREATE_NO_WINDOW = 0x08000000

_CHEZMOI_ATTR_PREFIXES = ("private_", "readonly_", "empty_", "executable_")
_TMPL_HOMEDIR_ESC = '{{ .chezmoi.homeDir | replace `/` `\\\\` }}'
_TMPL_HOMEDIR = "{{ .chezmoi.homeDir }}"
_TMPL_WORKING_TREE = "{{ .chezmoi.workingTree }}"


# ---------------------------------------------------------------------------
# Paths & local state (~/.config/colors/palette.local.json)
# ---------------------------------------------------------------------------

def presets_dir(root: Path) -> Path:
    return root / "home" / "dot_config" / "colors" / "palettes"


def list_presets(root: Path) -> list[Path]:
    d = presets_dir(root)
    if not d.is_dir():
        return []
    return sorted(p for p in d.glob("*.yaml") if p.is_file())


def resolve_preset_path(root: Path, name: str) -> Path:
    stem = name[:-5] if name.endswith(".yaml") else name
    if not PRESET_NAME_RE.match(stem):
        raise pl.PaletteError(f"invalid preset name: {name!r}")
    path = presets_dir(root) / f"{stem}.yaml"
    if not path.is_file():
        avail = ", ".join(p.stem for p in list_presets(root)) or "(none)"
        raise pl.PaletteError(f"unknown preset {name!r} (available: {avail})")
    return path


def local_state_path(home_dir: Path | None = None) -> Path:
    return (home_dir or Path.home()) / LOCAL_STATE_REL


def runtime_sync_dir(home_dir: Path | None = None) -> Path:
    if home_dir is None:
        local_app = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    else:
        local_app = home_dir / "AppData" / "Local"
    return local_app / "chezmoi-theme-sync"


def _scoop_dir(home_dir: Path | None) -> Path:
    if home_dir is None:
        return Path(os.environ.get("SCOOP", str(Path.home() / "scoop")))
    return home_dir / "scoop"


def _local_appdata_dir(home_dir: Path | None) -> Path:
    if home_dir is None:
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    return home_dir / "AppData" / "Local"


def load_local_preset(home_dir: Path | None = None) -> str | None:
    state_path = local_state_path(home_dir)
    if not state_path.is_file():
        return None
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise pl.PaletteError(f"invalid {state_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise pl.PaletteError(f"invalid {state_path}: expected JSON object")
    raw = data.get("preset")
    if not isinstance(raw, str) or not raw.strip():
        raise pl.PaletteError(f"invalid {state_path}: missing non-empty 'preset' field")
    stem = raw.strip()
    if stem.endswith(".yaml"):
        stem = stem[:-5]
    if not PRESET_NAME_RE.match(stem):
        raise pl.PaletteError(f"invalid preset name {raw!r} in {state_path}")
    return stem


def write_local_preset(preset: str, home_dir: Path | None = None) -> Path:
    stem = preset[:-5] if preset.endswith(".yaml") else preset
    if not PRESET_NAME_RE.match(stem):
        raise pl.PaletteError(f"invalid preset name: {preset!r}")
    state_path = local_state_path(home_dir)
    eol, bom = "\n", False
    if state_path.is_file():
        _, eol, bom = pt.read_text_preserve(state_path)
    payload = json.dumps({"preset": stem}, indent=2) + "\n"
    pt.write_text_preserve(state_path, payload, eol, bom)
    return state_path


def detect_baseline_preset_stem(root: Path) -> str | None:
    palette_path = root / "home" / "dot_config" / "colors" / "palette.yaml"
    try:
        base_p = pl.load_palette(palette_path)
        base_core = (base_p["base"], base_p["accent"])
    except (OSError, pl.PaletteError):
        return None
    for preset in list_presets(root):
        try:
            p = pl.load_palette(preset)
            if base_core == (p["base"], p["accent"]):
                return preset.stem
        except (OSError, pl.PaletteError):
            continue
    return None


def resolve_active_preset_path(root: Path, home_dir: Path | None = None) -> tuple[Path, str | None]:
    local_stem = load_local_preset(home_dir)
    if local_stem is not None:
        return resolve_preset_path(root, local_stem), local_stem
    return root / "home" / "dot_config" / "colors" / "palette.yaml", detect_baseline_preset_stem(root)


# ---------------------------------------------------------------------------
# Chezmoi path mapping & template expansion
# ---------------------------------------------------------------------------

def _home_relative_path(rel: str) -> str | None:
    if not rel.startswith("home/"):
        return None
    parts = list(Path(rel).parts[1:])
    mapped: list[str] = []
    for part in parts:
        changed = True
        while changed:
            changed = False
            for prefix in _CHEZMOI_ATTR_PREFIXES:
                if part.startswith(prefix):
                    part = part[len(prefix):]
                    changed = True
        if part.startswith("dot_"):
            part = "." + part[4:]
        if part.endswith(".tmpl"):
            part = part[:-5]
        mapped.append(part)
    return "/".join(mapped)


def _home_target_path(rel: str, home_dir: Path) -> Path | None:
    rel_home = _home_relative_path(rel)
    if rel_home is None:
        return None
    return home_dir.joinpath(*rel_home.split("/"))


def _expand_chezmoi_template(text: str, root: Path, home_dir: Path) -> str:
    home_fwd = str(home_dir).replace("\\", "/")
    home_esc = home_fwd.replace("/", "\\\\")
    repo_fwd = str(root).replace("\\", "/")
    rendered = (
        text.replace(_TMPL_HOMEDIR_ESC, home_esc)
        .replace(_TMPL_HOMEDIR, home_fwd)
        .replace(_TMPL_WORKING_TREE, repo_fwd)
    )
    if "{{" in rendered:
        chezmoi_exe = shutil.which("chezmoi")
        if chezmoi_exe:
            res = subprocess.run(
                [chezmoi_exe, "execute-template"],
                input=rendered.encode("utf-8"),
                capture_output=True,
                creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
                check=False,
            )
            if res.returncode == 0 and res.stdout:
                return res.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return rendered


# ---------------------------------------------------------------------------
# Shared active-palette source rendering (used by sync_corners.py too)
# ---------------------------------------------------------------------------

def _targets_by_rel(targets: list[pt.Target] | None = None) -> dict[str, pt.Target]:
    return {t.rel: t for t in (pt.TARGETS if targets is None else targets)}


def render_active_palette_source(
    root: Path,
    rel: str,
    home_dir: Path | None = None,
) -> tuple[str, str, bool]:
    """Read ``root / rel`` and render it with the active local palette (or repo baseline)."""
    src = root / rel
    text, eol, bom = pt.read_text_preserve(src)
    target = _targets_by_rel().get(rel)
    if target is None:
        return text, eol, bom
    active_path, _ = resolve_active_preset_path(root, home_dir)
    palette = pl.load_palette(active_path)
    rendered = target.render_root(root, text, palette) if target.render_root else target.render(text, palette)
    return rendered, eol, bom


# ---------------------------------------------------------------------------
# Runtime deployment helpers (home/, extras/, Codex, bat)
# ---------------------------------------------------------------------------

def _write_if_changed(dst: Path, text: str, eol: str, bom: bool) -> bool:
    cur = pt.read_text_preserve(dst)[0] if dst.is_file() else None
    if cur == text:
        return False
    pt.write_text_preserve(dst, text, eol, bom)
    return True


def _deploy_palette_yaml(preset_path: Path, home_dir: Path) -> bool:
    dst = home_dir / ".config" / "colors" / "palette.yaml"
    preset_text, eol, bom = pt.read_text_preserve(preset_path)
    changed = _write_if_changed(dst, preset_text, eol, bom)
    pl.write_metadata(dst)
    return changed


def _expected_palette_yaml_text(preset_path: Path, home_dir: Path) -> str:
    """Compute the exact normalized text that ``_deploy_palette_yaml`` writes."""
    raw, _, _ = pt.read_text_preserve(preset_path)
    palette = pl.load_palette(preset_path)
    out_lines: list[str] = []
    section: str | None = None
    token: str | None = None
    for line in raw.splitlines():
        sec_m = re.match(r"^([a-z_]+):\s*$", line)
        tok_m = re.match(r"^\s{2}([a-z_]+):\s*$", line)
        rgb_m = pl.RGB_LINE_RE.match(line)
        if sec_m:
            section, token = sec_m.group(1), None
        elif tok_m:
            token = tok_m.group(1)
        elif rgb_m and section and token and section in palette and token in palette[section]:
            r, g, b = pl.parse_hex(palette[section][token])
            line = f'{rgb_m.group(1)}rgb: "rgb({r}, {g}, {b})"'
        out_lines.append(line)
    return "\n".join(out_lines) + ("\n" if raw.endswith("\n") else "")


def _deploy_extras_target(
    rel: str,
    rendered: str,
    eol: str,
    bom: bool,
    home_dir: Path | None,
) -> bool:
    home = home_dir or Path.home()
    scoop = _scoop_dir(home_dir)
    local_app = _local_appdata_dir(home_dir)
    sync_dir = runtime_sync_dir(home_dir)
    changed = False

    if rel == "extras/btop/themes/rose-pine-nebula.theme":
        btop_roots: list[Path] = []
        scoop_btop = scoop / "apps" / "btop" / "current"
        if scoop_btop.is_dir():
            btop_roots.append(scoop_btop)
        winget_pkgs = local_app / "Microsoft" / "WinGet" / "Packages"
        if winget_pkgs.is_dir():
            for p in winget_pkgs.glob("*btop*/btop4win"):
                if p.is_dir():
                    btop_roots.append(p)
        winget_links = local_app / "Microsoft" / "WinGet" / "Links"
        if (winget_links / "btop.exe").is_file():
            btop_roots.append(winget_links)
        for root_dir in dict.fromkeys(btop_roots):
            dst = root_dir / "themes" / "rose-pine-nebula.theme"
            if _write_if_changed(dst, rendered, eol, bom):
                changed = True
        return changed

    if rel == "extras/flow-launcher/Themes/Rose Pine Nebula.xaml":
        dst = scoop / "persist" / "flow-launcher" / "UserData" / "Themes" / "Rose Pine Nebula.xaml"
        if dst.parent.is_dir():
            return _write_if_changed(dst, rendered, eol, bom)
        return False

    if rel == "extras/windows-terminal/settings.json":
        pkgs = local_app / "Packages"
        if pkgs.is_dir():
            for pkg in sorted(pkgs.glob("Microsoft.WindowsTerminal*")):
                ls = pkg / "LocalState"
                if ls.is_dir():
                    return _write_if_changed(ls / "settings.json", rendered, eol, bom)
        return False

    if rel == "extras/powertoys/CmdPal/settings.json":
        pkgs = local_app / "Packages"
        if pkgs.is_dir():
            for pkg in sorted(pkgs.glob("Microsoft.CommandPalette*")):
                ls = pkg / "LocalState"
                if ls.is_dir():
                    return _write_if_changed(ls / "settings.json", rendered, eol, bom)
        return False

    if rel == "extras/mpv/mpv.conf":
        dst = scoop / "persist" / "mpv" / "portable_config" / "mpv.conf"
        if dst.parent.is_dir():
            return _write_if_changed(dst, rendered, eol, bom)
        return False

    if rel == "extras/sioyek/prefs_user.config":
        dst = scoop / "persist" / "sioyek" / "prefs_user.config"
        if dst.parent.is_dir():
            return _write_if_changed(dst, rendered, eol, bom)
        return False

    if rel == "extras/windows-themes/windows-theme.json":
        return _write_if_changed(sync_dir / "windows-theme.runtime.json", rendered, eol, bom)

    if rel == "extras/windows-themes/Custom.theme":
        return _write_if_changed(sync_dir / "Custom.runtime.theme", rendered, eol, bom)

    if rel == "extras/windhawk/windhawk-theme.json":
        return _write_if_changed(sync_dir / "windhawk-theme.runtime.json", rendered, eol, bom)

    if rel == "extras/nilesoft-shell/imports/theme.nss":
        if home_dir is None:
            ns_dst = Path(r"C:\Program Files\Nilesoft Shell\imports\theme.nss")
            if ns_dst.parent.is_dir():
                try:
                    return _write_if_changed(ns_dst, rendered, eol, bom)
                except PermissionError:
                    return False
        return False

    return False


def _sync_codex_desktop_theme(home_dir: Path, palette: dict[str, Any]) -> bool:
    codex_cfg = home_dir / ".codex" / "config.toml"
    if not codex_cfg.is_file():
        return False
    raw, eol, bom = pt.read_text_preserve(codex_cfg)
    chrome_map = {
        "accent": palette["accent"]["rose"].lower(),
        "ink": palette["base"]["text"].lower(),
        "surface": palette["base"]["background"].lower(),
    }
    sem_map = {
        "diffAdded": palette["accent"]["pine"].lower(),
        "diffRemoved": palette["accent"]["love"].lower(),
        "skill": palette["accent"]["iris"].lower(),
    }
    lines = raw.split("\n")
    cur_section = ""
    changed = False
    for i, line in enumerate(lines):
        sec_m = re.match(r"^\s*\[([^\]]+)\]\s*$", line)
        if sec_m:
            cur_section = sec_m.group(1).strip()
            continue
        if cur_section == "desktop.appearanceDarkChromeTheme":
            m = re.match(r'^(\s*)(accent|ink|surface)(\s*=\s*)"#[0-9a-fA-F]{6}"(.*)$', line)
            if m:
                new_line = f'{m.group(1)}{m.group(2)}{m.group(3)}"{chrome_map[m.group(2)]}"{m.group(4)}'
                if new_line != line:
                    lines[i] = new_line
                    changed = True
        elif cur_section == "desktop.appearanceDarkChromeTheme.semanticColors":
            m = re.match(r'^(\s*)(diffAdded|diffRemoved|skill)(\s*=\s*)"#[0-9a-fA-F]{6}"(.*)$', line)
            if m:
                new_line = f'{m.group(1)}{m.group(2)}{m.group(3)}"{sem_map[m.group(2)]}"{m.group(4)}'
                if new_line != line:
                    lines[i] = new_line
                    changed = True
    if changed:
        pt.write_text_preserve(codex_cfg, "\n".join(lines), eol, bom)
    return changed


def _rebuild_bat_cache(home_dir: Path) -> None:
    bat_exe = shutil.which("bat")
    bat_cfg = home_dir / ".config" / "bat"
    if not bat_exe or not bat_cfg.is_dir():
        return
    env = os.environ.copy()
    env["BAT_CONFIG_DIR"] = str(bat_cfg)
    subprocess.run(
        [bat_exe, "cache", "--build"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
        check=False,
    )


def apply_runtime(
    root: Path,
    preset: str | None = None,
    *,
    home_dir: Path | None = None,
    files_only: bool = False,
    write_state: bool = False,
    only_if_override: bool = False,
    targets: list[pt.Target] | None = None,
) -> int:
    """Render and deploy all runtime palette targets (single-pass composed with corners) without touching ``root``."""
    import sync_corners as sc

    home = home_dir or Path.home()

    if preset is not None:
        preset_path = resolve_preset_path(root, preset)
        palette = pl.load_palette(preset_path)
        active_stem: str | None = preset_path.stem
    else:
        local_stem = load_local_preset(home_dir)
        if only_if_override:
            baseline_stem = detect_baseline_preset_stem(root)
            if local_stem is None or (baseline_stem is not None and local_stem.lower() == baseline_stem.lower()):
                return 0
        preset_path, active_stem = resolve_active_preset_path(root, home_dir)
        palette = pl.load_palette(preset_path)

    # Validate peer corner state BEFORE mutating palette.local.json (atomic cross-overlay validation)
    corner_style = sc.load_corner_style(home_dir)
    if preset is not None and write_state and active_stem is not None:
        write_local_preset(active_stem, home_dir)
    corner_by_rel = {t.rel: t for t in sc.TARGETS}

    errors = 0
    bat_changed = False

    try:
        _deploy_palette_yaml(preset_path, home)
    except (OSError, pl.PaletteError) as exc:
        print(f"ERROR    home/dot_config/colors/palette.yaml: {exc}", file=sys.stderr)
        errors += 1

    zen_primary_rel_prefix = "home/AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/"
    zen_profiles_dir = home / "AppData" / "Roaming" / "zen" / "Profiles"
    other_zen_profiles = [
        p for p in zen_profiles_dir.glob("*.Default*")
        if p.is_dir() and p.name != "6lejpm5c.Default (release)"
    ] if zen_profiles_dir.is_dir() else []

    scoop = _scoop_dir(home_dir)

    for target in pt.TARGETS if targets is None else targets:
        if not (target.rel.startswith("home/") or target.rel.startswith("extras/")):
            # Docs & showcase SVGs belong strictly to the Git repository baseline
            continue

        src = root / target.rel
        if src.is_file():
            src_text, eol, bom = pt.read_text_preserve(src)
        elif target.create:
            src_text, eol, bom = "", "\n", False
        else:
            print(f"MISSING  {target.rel}", file=sys.stderr)
            errors += 1
            continue

        try:
            rendered = (
                target.render_root(root, src_text, palette)
                if target.render_root
                else target.render(src_text, palette)
            )
            if target.rel.endswith(".tmpl"):
                rendered = _expand_chezmoi_template(rendered, root, home)
            if corner_style == "square" and target.rel in corner_by_rel:
                rendered = corner_by_rel[target.rel].render(rendered, "square")
        except (pl.PaletteError, sc.CornerSyncError, ValueError, json.JSONDecodeError) as exc:
            print(f"ERROR    {target.rel}: {exc}", file=sys.stderr)
            errors += 1
            continue

        try:
            if target.rel.startswith("home/"):
                dst = _home_target_path(target.rel, home)
                if dst is not None and _write_if_changed(dst, rendered, eol, bom):
                    print(f"RUNTIME  {target.rel}")
                    if target.rel == "home/dot_config/bat/themes/Rose-Pine-Nebula.tmTheme":
                        bat_changed = True

                # CopyQ Scoop theme stylesheet mirror
                if target.rel == "home/dot_config/copyq/nebula-items.css":
                    copyq_themes = scoop / "apps" / "copyq" / "current" / "config" / "copyq" / "themes"
                    if copyq_themes.is_dir():
                        _write_if_changed(copyq_themes / "nebula-items.css", rendered, eol, bom)

                # Zen Browser secondary profiles mirror
                if target.rel.startswith(zen_primary_rel_prefix) and other_zen_profiles:
                    sub_rel = target.rel[len(zen_primary_rel_prefix):]
                    if sub_rel.endswith(".tmpl"):
                        sub_rel = sub_rel[:-5]
                    for prof in other_zen_profiles:
                        prof_dst = prof.joinpath(*sub_rel.split("/"))
                        if prof_dst.parent.is_dir():
                            _write_if_changed(prof_dst, rendered, eol, bom)
            else:
                if _deploy_extras_target(target.rel, rendered, eol, bom, home_dir):
                    print(f"RUNTIME  {target.rel}")
        except OSError as exc:
            print(f"ERROR    {target.rel}: {exc}", file=sys.stderr)
            errors += 1

    try:
        _sync_codex_desktop_theme(home, palette)
    except OSError as exc:
        print(f"ERROR    .codex/config.toml: {exc}", file=sys.stderr)
        errors += 1

    if bat_changed and not files_only and home_dir is None:
        _rebuild_bat_cache(home)

    return 1 if errors else 0


# ---------------------------------------------------------------------------
# Unified safe-mode drift filter (ignores pure palette + corner diffs)
# ---------------------------------------------------------------------------

def filter_non_local_drift(root: Path, home_dir: Path, drifted_paths: list[str]) -> list[str]:
    """Return only paths whose diff from repo source is NOT solely explained by local palette/corner overlays."""
    import sync_corners as sc

    # Let PaletteError propagate so callers distinguish corrupt palette.local.json from manual $HOME drift
    preset_path, _ = resolve_active_preset_path(root, home_dir)
    palette = pl.load_palette(preset_path)

    try:
        corner_style = sc.load_corner_style(home_dir)
    except sc.CornerSyncError:
        corner_style = "rounded"

    palette_by_home_rel: dict[str, pt.Target] = {}
    for t in pt.TARGETS:
        hr = _home_relative_path(t.rel)
        if hr is not None:
            palette_by_home_rel[hr.lower()] = t

    corner_by_rel = {t.rel: t for t in sc.TARGETS}
    corner_by_home_rel: dict[str, sc.CornerTarget] = {}
    for ct in sc.TARGETS:
        hr = _home_relative_path(ct.rel)
        if hr is not None:
            corner_by_home_rel[hr.lower()] = ct

    genuine: list[str] = []
    for raw in drifted_paths:
        norm = raw.strip().replace("\\", "/")
        if norm.startswith("./"):
            norm = norm[2:]
        norm = norm.lstrip("/")
        if not norm:
            continue

        disk_path = home_dir.joinpath(*norm.split("/"))
        if not disk_path.is_file():
            genuine.append(raw.strip())
            continue

        norm_low = norm.lower()
        try:
            disk_text, _, _ = pt.read_text_preserve(disk_path)
        except OSError:
            genuine.append(raw.strip())
            continue

        if norm_low == ".config/colors/palette.yaml":
            expected_pal = _expected_palette_yaml_text(preset_path, home_dir)
            if disk_text != expected_pal:
                genuine.append(raw.strip())
            continue

        pal_target = palette_by_home_rel.get(norm_low)
        cor_target = corner_by_home_rel.get(norm_low)
        if pal_target is None and cor_target is None:
            genuine.append(raw.strip())
            continue

        rel = pal_target.rel if pal_target is not None else cor_target.rel  # type: ignore[union-attr]
        src = root / rel
        if src.is_file():
            src_text, _, _ = pt.read_text_preserve(src)
        elif pal_target is not None and pal_target.create:
            src_text = ""
        else:
            genuine.append(raw.strip())
            continue

        try:
            expected = src_text
            if pal_target is not None:
                expected = (
                    pal_target.render_root(root, expected, palette)
                    if pal_target.render_root
                    else pal_target.render(expected, palette)
                )
            if rel.endswith(".tmpl"):
                expected = _expand_chezmoi_template(expected, root, home_dir)
            if corner_style == "square" and rel in corner_by_rel:
                expected = corner_by_rel[rel].render(expected, "square")
        except (pl.PaletteError, sc.CornerSyncError, ValueError, json.JSONDecodeError):
            genuine.append(raw.strip())
            continue

        if disk_text != expected:
            genuine.append(raw.strip())

    return genuine
