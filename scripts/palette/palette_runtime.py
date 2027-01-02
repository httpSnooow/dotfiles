"""Out-of-git runtime palette deployment and local drift filtering.

Active local palette preference lives outside Git in
``~/.config/colors/palette.local.json`` (mirroring ``corners.local.json`` and
``wallpapers.local.json``). The Git working tree remains clean on its canonical
baseline palette (including ``README.md`` and the 14 showcase SVGs).
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import palette_lib as pl
import palette_targets as pt
from desktop import focus_yasb
from palette import prompt_styles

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


def resolve_preset_path(root: Path, name: str, home_dir: Path | None = None) -> Path:
    stem = name[:-5] if name.endswith(".yaml") else name
    if not PRESET_NAME_RE.match(stem):
        raise pl.PaletteError(f"invalid preset name: {name!r}")
    path = presets_dir(root) / f"{stem}.yaml"
    if path.is_file():
        return path
    local_path = (home_dir or Path.home()) / ".config" / "colors" / "palettes" / f"{stem}.yaml"
    if local_path.is_file():
        return local_path
    avail = ", ".join(p.stem for p in list_presets(root)) or "(none)"
    raise pl.PaletteError(f"unknown preset {name!r} (available: {avail})")


def local_state_path(home_dir: Path | None = None) -> Path:
    return (home_dir or Path.home()) / LOCAL_STATE_REL


def runtime_sync_dir(home_dir: Path | None = None) -> Path:
    if home_dir is None:
        local_app = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    else:
        local_app = home_dir / "AppData" / "Local"
    return local_app / "chezmoi-theme-sync"


def runtime_hashes_path(home_dir: Path | None = None) -> Path:
    return runtime_sync_dir(home_dir) / "runtime-hashes.json"


def _hash_normalized_text(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def load_runtime_hashes(home_dir: Path | None = None) -> dict[str, str]:
    path = runtime_hashes_path(home_dir)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k).lower(): str(v) for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}
    except (OSError, json.JSONDecodeError):
        pass
    return {}


def record_runtime_hashes(home_dir: Path | None, updates: dict[str, str]) -> None:
    if not updates:
        return
    current = load_runtime_hashes(home_dir)
    changed = False
    for rel, digest in updates.items():
        key = rel.strip().replace("\\", "/").lstrip("/").lower()
        if current.get(key) != digest:
            current[key] = digest
            changed = True
    if not changed and runtime_hashes_path(home_dir).is_file():
        return
    path = runtime_hashes_path(home_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sorted(current.items())), indent=2) + "\n", encoding="utf-8")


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


def load_local_variant(home_dir: Path | None = None) -> str:
    state_path = local_state_path(home_dir)
    if not state_path.is_file():
        return "dark"
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise pl.PaletteError(f"invalid {state_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise pl.PaletteError(f"invalid {state_path}: expected JSON object")
    raw = data.get("variant")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return "dark"
    if not isinstance(raw, str) or raw.strip().lower() not in pl.APPEARANCES:
        raise pl.PaletteError(f"invalid variant {raw!r} in {state_path}")
    return raw.strip().lower()


def write_local_preset(preset: str, home_dir: Path | None = None, variant: str | None = None) -> Path:
    stem = preset[:-5] if preset.endswith(".yaml") else preset
    if not PRESET_NAME_RE.match(stem):
        raise pl.PaletteError(f"invalid preset name: {preset!r}")
    norm_variant: str | None = None
    if variant is not None:
        v = variant.strip().lower()
        if v and v not in pl.APPEARANCES:
            raise pl.PaletteError(f"invalid variant: {variant!r}")
        if v == "light":
            norm_variant = "light"
    state_path = local_state_path(home_dir)
    eol, bom = "\n", False
    if state_path.is_file():
        _, eol, bom = pt.read_text_preserve(state_path)
    obj: dict[str, Any] = {"preset": stem}
    if norm_variant == "light":
        obj["variant"] = "light"
    payload = json.dumps(obj, indent=2) + "\n"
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

IDE_SHARED_TEMPLATE_REL = "home/.chezmoitemplates/ide-shared-settings.json.tmpl"
IDE_SETTINGS_TMPL_RELS = tuple(
    f"home/AppData/Roaming/{ide}/User/settings.json.tmpl" for ide in ("Code", "Antigravity IDE", "Cursor")
)
PS_THEME_TEMPLATE_REL = "home/.chezmoitemplates/powershell/10-env-and-theme.ps1"
PS_PROFILE_TMPL_RELS = (
    "home/readonly_Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1.tmpl",
    "home/readonly_Documents/PowerShell/Microsoft.PowerShell_profile.ps1.tmpl",
)
_INCLUDE_TRIM_RE = re.compile(
    r'\{\{-?\s*includeTemplate\s+"([^"]+)"\s+\.\s*\|\s*trim\s*\|\s*trimPrefix\s+"\{"\s*\|\s*trimSuffix\s+"\}"\s*\|\s*trimSuffix\s+"\\n"\s*-?\}\}'
)
_INCLUDE_TEMPLATE_RE = re.compile(
    r'\{\{-?\s*includeTemplate\s+"([^"]+)"\s+\.\s*(?:\|\s*trimPrefix\s+"\\ufeff"\s*)?-?\}\}'
)
_INCLUDE_FILE_RE = re.compile(r'\{\{-?\s*include\s+"([^"]+)"(?:\s*\|\s*trimPrefix\s+"\\ufeff")?\s*-?\}\}')


def allows_vencord(home: Path) -> bool:
    """Respect the same personal profile opt-in as the installer."""
    config = home / ".config/chezmoi/chezmoi.toml"
    try:
        data = tomllib.loads(config.read_text(encoding="utf-8-sig")).get("data", {})
    except FileNotFoundError:
        data = {}
    except (OSError, tomllib.TOMLDecodeError):
        print("WARNING  Cannot read chezmoi profile. Skipping Vencord.", file=sys.stderr)
        return False
    return data.get("profile", os.environ.get("DOTFILES_PROFILE") or "personal") == "personal"


def _home_relative_path(rel: str) -> str | None:
    if not rel.startswith("home/") or rel.startswith("home/.chezmoitemplates/"):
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


def _expand_chezmoi_template(
    text: str,
    root: Path,
    home_dir: Path,
    template_overrides: dict[str, str] | None = None,
) -> str:
    def _replace_include_trim(match: re.Match[str]) -> str:
        name = match.group(1)
        if template_overrides and name in template_overrides:
            body = template_overrides[name]
        else:
            tmpl_path = root / "home" / ".chezmoitemplates" / name
            body = pt.read_text_preserve(tmpl_path)[0] if tmpl_path.is_file() else ""
        body = body.strip()
        if body.startswith("{"):
            body = body[1:]
        if body.endswith("}"):
            body = body[:-1]
        return body.rstrip("\n")

    def _replace_include_template(match: re.Match[str]) -> str:
        name = match.group(1)
        if template_overrides and name in template_overrides:
            return template_overrides[name]
        tmpl_path = root / "home" / ".chezmoitemplates" / name
        return pt.read_text_preserve(tmpl_path)[0] if tmpl_path.is_file() else ""

    def _replace_include_file(match: re.Match[str]) -> str:
        rel_home = match.group(1)
        file_path = root / "home" / rel_home
        return pt.read_text_preserve(file_path)[0].lstrip("\ufeff") if file_path.is_file() else ""

    expanded = _INCLUDE_TRIM_RE.sub(_replace_include_trim, text)
    expanded = _INCLUDE_TEMPLATE_RE.sub(_replace_include_template, expanded)
    expanded = _INCLUDE_FILE_RE.sub(_replace_include_file, expanded)
    home_fwd = str(home_dir).replace("\\", "/")
    home_esc = home_fwd.replace("/", "\\\\")
    repo_fwd = str(root).replace("\\", "/")
    rendered = (
        expanded.replace(_TMPL_HOMEDIR_ESC, home_esc)
        .replace(_TMPL_HOMEDIR, home_fwd)
        .replace(_TMPL_WORKING_TREE, repo_fwd)
    )
    if "{{" in rendered:
        chezmoi_exe = shutil.which("chezmoi")
        if chezmoi_exe:
            res = subprocess.run(
                [chezmoi_exe, "execute-template", "--source", str(root), "--working-tree", str(root)],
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


def active_bar(home: Path) -> str:
    state = home / ".config/yasb/bar.local"
    return "classic" if state.is_file() and state.read_text(encoding="utf-8").strip() == "classic" else "accelerator"


def render_bar(root: Path, home: Path, rel: str, text: str, preset: str | None = None) -> str:
    if rel not in ("home/dot_config/yasb/config.yaml", "home/dot_config/yasb/styles.css"):
        return text
    if (preset or active_bar(home)) == "classic":
        source = root / "extras/yasb/classic" / Path(rel).name
        classic = source.read_text(encoding="utf-8")
        if rel.endswith(".css"):
            classic += text[text.index(":root {"):]
        text = classic
    if rel.endswith(".yaml") and focus_yasb.enabled(home):
        return focus_yasb.render(text, True)
    return text


def render_active_palette_source(
    root: Path,
    rel: str,
    home_dir: Path | None = None,
    *,
    bar: str | None = None,
    prompt: str | None = None,
) -> tuple[str, str, bool]:
    """Read ``root / rel`` and render it with the active local palette (or repo baseline)."""
    src = root / rel
    text, eol, bom = pt.read_text_preserve(src)
    target = _targets_by_rel().get(rel)
    if target is None:
        return text, eol, bom
    active_path, _ = resolve_active_preset_path(root, home_dir)
    variant = load_local_variant(home_dir)
    palette = pl.load_palette(active_path, variant=variant)
    rendered = target.render_root(root, text, palette) if target.render_root else target.render(text, palette)
    rendered = render_bar(root, home_dir or Path.home(), rel, rendered, bar)
    rendered = prompt_styles.render(home_dir or Path.home(), rel, rendered, prompt)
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

    zen_prefix = "extras/zen/profile/"
    if rel.startswith(zen_prefix):
        sub_rel = rel[len(zen_prefix):]
        if sub_rel.endswith(".tmpl"):
            sub_rel = sub_rel[:-5]
        zen_profiles_dir = (home_dir if home_dir is not None else Path.home()) / "AppData" / "Roaming" / "zen" / "Profiles"
        if zen_profiles_dir.is_dir():
            for prof in sorted(zen_profiles_dir.glob("*.Default*")):
                if not prof.is_dir():
                    continue
                prof_dst = prof.joinpath(*sub_rel.split("/"))
                if prof_dst.parent.is_dir() and _write_if_changed(prof_dst, rendered, eol, bom):
                    changed = True
        return changed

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
    variant: str | None = None,
    home_dir: Path | None = None,
    files_only: bool = False,
    write_state: bool = False,
    only_if_override: bool = False,
    targets: list[pt.Target] | None = None,
) -> int:
    """Render and deploy all runtime palette targets (single-pass composed with corners) without touching ``root``."""
    import sync_corners as sc

    home = home_dir or Path.home()
    effective_variant = variant.strip().lower() if isinstance(variant, str) and variant.strip() else load_local_variant(home_dir)
    if effective_variant not in pl.APPEARANCES:
        raise pl.PaletteError(f"invalid variant: {variant!r}")

    if preset is not None:
        preset_path = resolve_preset_path(root, preset)
        palette = pl.load_palette(preset_path, variant=effective_variant)
        active_stem: str | None = preset_path.stem
    else:
        local_stem = load_local_preset(home_dir)
        if only_if_override:
            baseline_stem = detect_baseline_preset_stem(root)
            if (
                effective_variant != "light"
                and (local_stem is None or (baseline_stem is not None and local_stem.lower() == baseline_stem.lower()))
            ):
                return 0
        preset_path, active_stem = resolve_active_preset_path(root, home_dir)
        palette = pl.load_palette(preset_path, variant=effective_variant)

    # Validate peer corner state BEFORE mutating palette.local.json (atomic cross-overlay validation)
    corner_style = sc.load_corner_style(home_dir)
    if write_state and active_stem is not None:
        write_local_preset(active_stem, home_dir, variant=effective_variant)
    corner_by_rel = {t.rel: t for t in sc.TARGETS}

    errors = 0
    bat_changed = False
    recorded_hashes: dict[str, str] = {}

    try:
        _deploy_palette_yaml(preset_path, home)
        pal_dst = home / ".config" / "colors" / "palette.yaml"
        if pal_dst.is_file():
            recorded_hashes[".config/colors/palette.yaml"] = _hash_normalized_text(pt.read_text_preserve(pal_dst)[0])
    except (OSError, pl.PaletteError) as exc:
        print(f"ERROR    home/dot_config/colors/palette.yaml: {exc}", file=sys.stderr)
        errors += 1

    scoop = _scoop_dir(home_dir)

    include_vencord = allows_vencord(home)
    # Pre-expand any templates that require `chezmoi execute-template` in parallel
    # so serial subprocess startup does not stall the palette transition.
    rendered_items: list[tuple[pt.Target, str, str, bool]] = []
    pending_chezmoi_indices: list[int] = []

    for target in pt.TARGETS if targets is None else targets:
        if not include_vencord and target.rel.startswith("home/AppData/Roaming/Vencord/"):
            continue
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
            rendered = render_bar(root, home, target.rel, rendered)
            rendered = prompt_styles.render(home, target.rel, rendered)
            if target.rel.endswith(".tmpl"):
                # Fast inline expansion first; defer remaining `{{` chezmoi subprocesses to parallel pool
                home_fwd = str(home).replace("\\", "/")
                home_esc = home_fwd.replace("/", "\\\\")
                repo_fwd = str(root).replace("\\", "/")
                pre = (
                    rendered.replace(_TMPL_HOMEDIR_ESC, home_esc)
                    .replace(_TMPL_HOMEDIR, home_fwd)
                    .replace(_TMPL_WORKING_TREE, repo_fwd)
                )
                rendered = pre
                if "{{" in rendered:
                    pending_chezmoi_indices.append(len(rendered_items))
            rendered_items.append((target, rendered, eol, bom))
        except (pl.PaletteError, sc.CornerSyncError, ValueError, json.JSONDecodeError) as exc:
            print(f"ERROR    {target.rel}: {exc}", file=sys.stderr)
            errors += 1
            continue

    if pending_chezmoi_indices:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(pending_chezmoi_indices))) as pool:
            futs = {
                pool.submit(_expand_chezmoi_template, rendered_items[idx][1], root, home): idx
                for idx in pending_chezmoi_indices
            }
            for fut, idx in futs.items():
                t_obj, _, eol_i, bom_i = rendered_items[idx]
                try:
                    expanded = fut.result()
                    rendered_items[idx] = (t_obj, expanded, eol_i, bom_i)
                except (pl.PaletteError, OSError, ValueError) as exc:
                    print(f"ERROR    {t_obj.rel}: {exc}", file=sys.stderr)
                    errors += 1

    for target, rendered, eol, bom in rendered_items:
        try:
            if corner_style == "square" and target.rel in corner_by_rel:
                rendered = corner_by_rel[target.rel].render(rendered, "square")
        except (pl.PaletteError, sc.CornerSyncError, ValueError, json.JSONDecodeError) as exc:
            print(f"ERROR    {target.rel}: {exc}", file=sys.stderr)
            errors += 1
            continue

        try:
            if target.rel == IDE_SHARED_TEMPLATE_REL:
                for ide_rel in IDE_SETTINGS_TMPL_RELS:
                    ide_src_path = root / ide_rel
                    if not ide_src_path.is_file():
                        continue
                    ide_src, ide_eol, ide_bom = pt.read_text_preserve(ide_src_path)
                    ide_rendered = _expand_chezmoi_template(
                        ide_src,
                        root,
                        home,
                        template_overrides={"ide-shared-settings.json.tmpl": rendered},
                    )
                    ide_dst = _home_target_path(ide_rel, home)
                    ide_home_rel = _home_relative_path(ide_rel)
                    if ide_dst is not None and _write_if_changed(ide_dst, ide_rendered, ide_eol, ide_bom):
                        print(f"RUNTIME  {ide_rel}")
                    if ide_home_rel is not None and ide_dst is not None and ide_dst.is_file():
                        recorded_hashes[ide_home_rel] = _hash_normalized_text(ide_rendered)
            elif target.rel == PS_THEME_TEMPLATE_REL:
                for ps_rel in PS_PROFILE_TMPL_RELS:
                    ps_src_path = root / ps_rel
                    if not ps_src_path.is_file():
                        continue
                    ps_src, ps_eol, ps_bom = pt.read_text_preserve(ps_src_path)
                    ps_rendered = _expand_chezmoi_template(
                        ps_src,
                        root,
                        home,
                        template_overrides={"powershell/10-env-and-theme.ps1": rendered},
                    )
                    ps_dst = _home_target_path(ps_rel, home)
                    ps_home_rel = _home_relative_path(ps_rel)
                    if ps_dst is not None and _write_if_changed(ps_dst, ps_rendered, ps_eol, ps_bom):
                        print(f"RUNTIME  {ps_rel}")
                    if ps_home_rel is not None and ps_dst is not None and ps_dst.is_file():
                        recorded_hashes[ps_home_rel] = _hash_normalized_text(ps_rendered)
            elif target.rel.startswith("home/"):
                dst = _home_target_path(target.rel, home)
                home_rel = _home_relative_path(target.rel)
                if dst is not None and _write_if_changed(dst, rendered, eol, bom):
                    print(f"RUNTIME  {target.rel}")
                    if target.rel == "home/dot_config/bat/themes/Rose-Pine-Nebula.tmTheme":
                        bat_changed = True
                if home_rel is not None and dst is not None and dst.is_file():
                    recorded_hashes[home_rel] = _hash_normalized_text(rendered)

                # CopyQ Scoop theme stylesheet mirror
                if target.rel == "home/dot_config/copyq/nebula-items.css":
                    copyq_themes = scoop / "apps" / "copyq" / "current" / "config" / "copyq" / "themes"
                    if copyq_themes.is_dir():
                        _write_if_changed(copyq_themes / "nebula-items.css", rendered, eol, bom)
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

    try:
        record_runtime_hashes(home_dir, recorded_hashes)
    except OSError:
        pass

    if bat_changed and not files_only and home_dir is None:
        _rebuild_bat_cache(home)

    return 1 if errors else 0


# ---------------------------------------------------------------------------
# Unified safe-mode drift filter & 3-way chezmoi status classifier
# ---------------------------------------------------------------------------

def _normalize_home_rel(raw: str) -> str:
    norm = raw.strip().replace("\\", "/")
    if norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def _render_expected_home_file(
    root: Path,
    home_dir: Path,
    norm_low: str,
    preset_path: Path,
    palette: dict[str, Any],
    corner_style: str,
    palette_by_home_rel: dict[str, pt.Target],
    corner_by_home_rel: dict[str, Any],
    corner_by_rel: dict[str, Any],
) -> str | None:
    if norm_low == ".config/colors/palette.yaml":
        return _expected_palette_yaml_text(preset_path, home_dir)

    ide_home_map = {
        (_home_relative_path(r) or "").lower(): r for r in IDE_SETTINGS_TMPL_RELS
    }
    if norm_low in ide_home_map:
        ide_rel = ide_home_map[norm_low]
        ide_src = root / ide_rel
        shared_src = root / IDE_SHARED_TEMPLATE_REL
        if ide_src.is_file() and shared_src.is_file():
            shared_text, _, _ = pt.read_text_preserve(shared_src)
            shared_rendered = pt.render_ide_settings(shared_text, palette)
            ide_text, _, _ = pt.read_text_preserve(ide_src)
            return _expand_chezmoi_template(
                ide_text,
                root,
                home_dir,
                template_overrides={"ide-shared-settings.json.tmpl": shared_rendered},
            )
        return None

    ps_home_map = {
        (_home_relative_path(r) or "").lower(): r for r in PS_PROFILE_TMPL_RELS
    }
    if norm_low in ps_home_map:
        ps_rel = ps_home_map[norm_low]
        ps_src = root / ps_rel
        ps_theme_src = root / PS_THEME_TEMPLATE_REL
        ps_target = _targets_by_rel().get(PS_THEME_TEMPLATE_REL)
        if ps_src.is_file() and ps_theme_src.is_file() and ps_target is not None:
            theme_text, _, _ = pt.read_text_preserve(ps_theme_src)
            theme_rendered = ps_target.render(theme_text, palette)
            ps_text, _, _ = pt.read_text_preserve(ps_src)
            return _expand_chezmoi_template(
                ps_text,
                root,
                home_dir,
                template_overrides={"powershell/10-env-and-theme.ps1": theme_rendered},
            )
        return None

    pal_target = palette_by_home_rel.get(norm_low)
    cor_target = corner_by_home_rel.get(norm_low)
    if pal_target is None and cor_target is None:
        return None

    rel = pal_target.rel if pal_target is not None else cor_target.rel
    src = root / rel
    if src.is_file():
        src_text, _, _ = pt.read_text_preserve(src)
    elif pal_target is not None and pal_target.create:
        src_text = ""
    else:
        return None

    expected = src_text
    if pal_target is not None:
        expected = (
            pal_target.render_root(root, expected, palette)
            if pal_target.render_root
            else pal_target.render(expected, palette)
        )
    expected = render_bar(root, home_dir, rel, expected)
    expected = prompt_styles.render(home_dir, rel, expected)
    if rel.endswith(".tmpl"):
        expected = _expand_chezmoi_template(expected, root, home_dir)
    if corner_style == "square" and rel in corner_by_rel:
        expected = corner_by_rel[rel].render(expected, "square")
    return expected


def filter_non_local_drift(
    root: Path,
    home_dir: Path,
    drifted_paths: list[str],
    *,
    palette_only: bool = False,
) -> list[str]:
    """Return genuine local edits, optionally limited to managed files written by a palette switch."""
    import sync_corners as sc

    # Let PaletteError propagate so callers distinguish corrupt palette.local.json from manual $HOME drift
    preset_path, _ = resolve_active_preset_path(root, home_dir)
    variant = load_local_variant(home_dir)
    palette = pl.load_palette(preset_path, variant=variant)

    try:
        corner_style = sc.load_corner_style(home_dir)
    except sc.CornerSyncError:
        corner_style = "rounded"

    recorded_hashes = load_runtime_hashes(home_dir)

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
    ide_home_rels = {(_home_relative_path(r) or "").lower() for r in IDE_SETTINGS_TMPL_RELS}
    for raw in drifted_paths:
        norm = _normalize_home_rel(raw)
        if not norm:
            continue
        norm_low = norm.lower()
        if (
            palette_only
            and norm_low != ".config/colors/palette.yaml"
            and norm_low not in palette_by_home_rel
            and norm_low not in ide_home_rels
        ):
            continue

        disk_path = home_dir.joinpath(*norm.split("/"))
        if not disk_path.is_file():
            genuine.append(raw.strip())
            continue

        try:
            disk_text, _, _ = pt.read_text_preserve(disk_path)
        except OSError:
            genuine.append(raw.strip())
            continue

        # Fast-path: if $HOME still matches the exact SHA-256 written by our last runtime overlay,
        # skip expensive template rendering — the diff came from a repo edit, not a manual $HOME edit.
        recorded_digest = recorded_hashes.get(norm_low)
        if recorded_digest is not None and _hash_normalized_text(disk_text) == recorded_digest:
            continue

        try:
            expected = _render_expected_home_file(
                root, home_dir, norm_low, preset_path, palette, corner_style,
                palette_by_home_rel, corner_by_home_rel, corner_by_rel,
            )
        except (pl.PaletteError, sc.CornerSyncError, ValueError, json.JSONDecodeError):
            genuine.append(raw.strip())
            continue

        if expected is None:
            genuine.append(raw.strip())
            continue

        if disk_text == expected:
            continue

        genuine.append(raw.strip())

    return genuine


def prepare_switch(
    root: Path,
    home_dir: Path,
    target_preset: str,
    *,
    variant: str | None = None,
    local_overrides_path: Path | None = None,
    check_drift: bool = True,
) -> dict[str, Any]:
    """Single-process fast pre-flight + metadata resolver for live palette switches (~30-60ms).

    Avoids scanning the entire $HOME via `chezmoi status` when runtime-hashes.json is present,
    while still verifying every palette-managed file against its recorded SHA-256 (falling back
    to exact expected render only if a file's hash differs).
    """
    target_path = resolve_preset_path(root, target_preset, home_dir=home_dir)
    effective_variant = variant.strip().lower() if isinstance(variant, str) and variant.strip() else load_local_variant(home_dir)
    if effective_variant not in pl.APPEARANCES:
        raise pl.PaletteError(f"invalid variant: {variant!r}")
    target_palette = pl.load_palette(target_path, variant=effective_variant)
    wp_meta = pl.load_preset_metadata(
        target_path,
        local_overrides_path=str(local_overrides_path) if local_overrides_path else None,
    )["wallpaper"]

    conflicts: list[str] = []
    if check_drift:
        # Validate current local state (raises PaletteError if palette.local.json is corrupt)
        active_preset_path, _ = resolve_active_preset_path(root, home_dir)
        active_variant = load_local_variant(home_dir)
        recorded_hashes = load_runtime_hashes(home_dir)

        managed_rels: list[str] = [".config/colors/palette.yaml"]
        include_vencord = allows_vencord(home_dir)
        for t in pt.TARGETS:
            if not include_vencord and t.rel.startswith("home/AppData/Roaming/Vencord/"):
                continue
            hr = _home_relative_path(t.rel)
            if hr is not None:
                managed_rels.append(hr)
        for ide_rel in IDE_SETTINGS_TMPL_RELS:
            hr = _home_relative_path(ide_rel)
            if hr is not None:
                managed_rels.append(hr)

        suspect: list[str] = []
        for rel in dict.fromkeys(managed_rels):
            norm_low = rel.lower()
            disk_path = home_dir.joinpath(*rel.split("/"))
            if not disk_path.is_file():
                continue
            rec = recorded_hashes.get(norm_low)
            if rec is not None:
                try:
                    disk_text, _, _ = pt.read_text_preserve(disk_path)
                    if _hash_normalized_text(disk_text) == rec:
                        continue
                except OSError:
                    pass
            suspect.append(rel)

        if suspect:
            # Verify only suspect files via full expected render
            _ = (active_preset_path, active_variant)
            conflicts = filter_non_local_drift(root, home_dir, suspect, palette_only=True)

    return {
        "conflicts": conflicts,
        "accent_rose": target_palette["accent"]["rose"],
        "appearance": target_palette.get("appearance", "dark"),
        "wallpaper": wp_meta,
    }


def classify_chezmoi_status(root: Path, home_dir: Path, status_lines: list[str]) -> dict[str, list[str]]:
    """Classify local conflicts, pending repo updates and conditional hooks."""
    import sync_corners as sc

    preset_path, _ = resolve_active_preset_path(root, home_dir)
    variant = load_local_variant(home_dir)
    palette = pl.load_palette(preset_path, variant=variant)

    try:
        corner_style = sc.load_corner_style(home_dir)
    except sc.CornerSyncError:
        corner_style = "rounded"

    recorded_hashes = load_runtime_hashes(home_dir)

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

    conflicts: list[str] = []
    pending: list[str] = []

    for raw_line in status_lines:
        line = raw_line.lstrip("\ufeff")
        if len(line) < 3:
            continue
        col0 = line[0]
        col1 = line[1]
        raw_path = line[2:].strip()
        norm = _normalize_home_rel(raw_path)
        if not norm:
            continue
        norm_low = norm.lower()

        if col1 == "R" and norm_low in {
            ".chezmoiscripts/zz96_restore-focus.ps1",
            ".chezmoiscripts/zz97_restore-starprompt.ps1",
            ".chezmoiscripts/zz98_apply-palette.ps1",
            ".chezmoiscripts/zz99_apply-corners.ps1",
        }:
            continue

        # Column 0 == ' ': pure repo -> $HOME pending update (no local $HOME edit)
        if col0 == " ":
            if col1 != " ":
                pending.append(raw_path)
            continue

        # Column 0 != ' ': check whether $HOME matches expected runtime overlay or last recorded runtime hash
        disk_path = home_dir.joinpath(*norm.split("/"))
        if not disk_path.is_file():
            conflicts.append(raw_path)
            continue

        try:
            disk_text, _, _ = pt.read_text_preserve(disk_path)
            expected = _render_expected_home_file(
                root, home_dir, norm_low, preset_path, palette, corner_style,
                palette_by_home_rel, corner_by_home_rel, corner_by_rel,
            )
        except (OSError, pl.PaletteError, sc.CornerSyncError, ValueError, json.JSONDecodeError):
            conflicts.append(raw_path)
            continue

        if expected is None:
            conflicts.append(raw_path)
            continue

        if disk_text == expected:
            # Pure local palette/corner overlay in sync with current repo -> silent
            continue

        recorded_digest = recorded_hashes.get(norm_low)
        if recorded_digest is not None and _hash_normalized_text(disk_text) == recorded_digest:
            # $HOME untouched since our overlay wrote it; repo source changed -> pending apply
            pending.append(raw_path)
        else:
            conflicts.append(raw_path)

    return {"conflicts": conflicts, "pending": pending}
