#!/usr/bin/env python3
"""Custom Codex CLI MCP statusline with palette-synced pills.

Reads ~/.config/colors/palette.yaml dynamically (with mtime caching) so
switching palettes via sync_palette.py updates the Codex footer live without
restarting the CLI.

Protocol: newline-delimited JSON-RPC 2.0 (MCP over stdio).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

URI = "ui://codex-statusline/footer"
TOOL = {
    "name": "statusline",
    "title": "Palette Sync Pills",
    "description": (
        "Hyprland/Zebar-style rounded pill footer synced live with "
        "~/.config/colors/palette.yaml (state, model, gradient context bar, "
        "remaining 5h/7d quotas, git branch/status, workspace)."
    ),
    "inputSchema": {"type": "object", "properties": {}},
    "_meta": {
        "openai/ui": {"entrypoints": [{"type": "statusline", "resourceUri": URI}]}
    },
}

CAP_L = "\uE0B6"  # 
CAP_R = "\uE0B4"  # 
GIT_ICON = "\uF418"  # 

# Coastal Meadow fallback (used if palette.yaml is unavailable)
DEFAULT_PALETTE: dict[str, str] = {
    "background": "#091318",
    "surface": "#112028",
    "overlay": "#1b313c",
    "muted": "#6a8f9c",
    "subtle": "#8fb5c2",
    "text": "#e8f6f7",
    "love": "#ef7a68",
    "gold": "#f2cc7e",
    "rose": "#38c4e5",
    "pine": "#459e50",
    "foam": "#a6e6ee",
    "iris": "#93a8f4",
}

_PALETTE_CACHE: dict[str, Any] = {"path": None, "mtime": None, "colors": dict(DEFAULT_PALETTE)}
_GIT_CACHE: dict[str, tuple[float, dict[str, Any] | None]] = {}
_GIT_TTL_SEC = 2.5
_HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b")


def _palette_path() -> Path:
    override = os.environ.get("CODEX_PALETTE_PATH")
    if override:
        return Path(override)
    return Path.home() / ".config" / "colors" / "palette.yaml"


def load_palette() -> dict[str, str]:
    """Load base + accent hex colors from palette.yaml with mtime caching."""
    path = _palette_path()
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return dict(DEFAULT_PALETTE)

    if _PALETTE_CACHE["path"] == path and _PALETTE_CACHE["mtime"] == mtime:
        return _PALETTE_CACHE["colors"]

    colors = dict(DEFAULT_PALETTE)
    try:
        text = path.read_text(encoding="utf-8")
        section = ""
        key = ""
        for raw_line in text.splitlines():
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            indent = len(raw_line) - len(raw_line.lstrip(" "))
            if indent == 0 and stripped.endswith(":"):
                section = stripped[:-1].strip()
                key = ""
            elif indent == 2 and section in ("base", "accent") and ":" in stripped:
                key = stripped.split(":", 1)[0].strip()
                m = _HEX_RE.search(stripped)
                if m and key in colors:
                    colors[key] = m.group(0).lower()
            elif indent >= 4 and section in ("base", "accent") and key in colors and stripped.startswith("hex:"):
                m = _HEX_RE.search(stripped)
                if m:
                    colors[key] = m.group(0).lower()
    except OSError:
        pass

    colors["muted"] = _lerp_hex(colors["muted"], colors["text"], 0.55)
    _PALETTE_CACHE["path"] = path
    _PALETTE_CACHE["mtime"] = mtime
    _PALETTE_CACHE["colors"] = colors
    return colors


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _lerp_hex(a: str, b: str, t: float) -> str:
    k = max(0.0, min(1.0, t))
    ar, ag, ab = _hex_to_rgb(a)
    br, bg, bb = _hex_to_rgb(b)
    return _rgb_to_hex(
        (
            round(ar + (br - ar) * k),
            round(ag + (bg - ag) * k),
            round(ab + (bb - ab) * k),
        )
    )


def _gradient_hex(t: float, pal: dict[str, str]) -> str:
    """3-stop gradient matching agy statusline: rose -> gold -> love."""
    k = max(0.0, min(1.0, t))
    if k <= 0.5:
        return _lerp_hex(pal["rose"], pal["gold"], k * 2.0)
    return _lerp_hex(pal["gold"], pal["love"], (k - 0.5) * 2.0)


def _txt(
    content: str,
    color: str | None = None,
    *,
    bold: bool = False,
    italic: bool = False,
    preserve: bool = False,
) -> dict[str, Any]:
    props: dict[str, Any] = {}
    if color:
        props["color"] = color
    if bold:
        props["weight"] = "bold"
    if italic:
        props["italic"] = True
    if preserve:
        props["preserveWhitespace"] = True
    node: dict[str, Any] = {"type": "text", "children": [content]}
    if props:
        node["props"] = props
    return node


def _make_pill(
    segments: list[list[dict[str, Any]]],
    bg_hex: str,
    pal: dict[str, str],
) -> dict[str, Any] | None:
    """Build a rounded Nerd Font pill ( ... ) using native row background."""
    active = [seg for seg in segments if seg]
    if not active:
        return None

    inner: list[dict[str, Any]] = [_txt(" ", preserve=True)]
    for idx, seg in enumerate(active):
        if idx > 0:
            inner.append(_txt(" · ", pal["muted"], preserve=True))
        inner.extend(seg)
    inner.append(_txt(" ", preserve=True))

    return {
        "type": "row",
        "props": {"gap": 0},
        "children": [
            _txt(CAP_L, bg_hex),
            {
                "type": "row",
                "props": {"gap": 0, "background": bg_hex},
                "children": inner,
            },
            _txt(CAP_R, bg_hex),
        ],
    }


def _git_info(cwd: str) -> dict[str, Any] | None:
    if not cwd:
        return None
    now = time.monotonic()
    cached = _GIT_CACHE.get(cwd)
    if cached and (now - cached[0]) < _GIT_TTL_SEC:
        return cached[1]

    info: dict[str, Any] | None = None
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            ["git", "-C", cwd, "status", "--porcelain=v2", "--branch"],
            capture_output=True,
            text=True,
            timeout=0.35,
            check=False,
            creationflags=creationflags,
        )
        if proc.returncode == 0:
            branch = ""
            oid = ""
            ahead = 0
            behind = 0
            staged = 0
            modified = 0
            untracked = 0
            conflicted = 0
            for line in proc.stdout.splitlines():
                if line.startswith("# branch.head "):
                    branch = line[14:].strip()
                elif line.startswith("# branch.oid "):
                    oid = line[13:].strip()
                elif line.startswith("# branch.ab "):
                    parts = line[12:].split()
                    if len(parts) >= 2:
                        ahead = abs(int(parts[0]))
                        behind = abs(int(parts[1]))
                elif line.startswith("u "):
                    conflicted += 1
                elif line.startswith("? "):
                    untracked += 1
                elif line.startswith(("1 ", "2 ")):
                    xy = line[2:4]
                    if xy[0] != ".":
                        staged += 1
                    if xy[1] != ".":
                        modified += 1

            if branch == "(detached)":
                branch = f"@{oid[:7]}" if oid else "detached"
            if branch:
                info = {
                    "branch": branch,
                    "ahead": ahead,
                    "behind": behind,
                    "staged": staged,
                    "modified": modified,
                    "untracked": untracked,
                    "conflicted": conflicted,
                }
    except (OSError, subprocess.SubprocessError, ValueError):
        info = None

    _GIT_CACHE[cwd] = (now, info)
    return info


def _state_segment(thread: dict[str, Any], pal: dict[str, str]) -> list[dict[str, Any]]:
    state = (thread.get("agent") or {}).get("state") or "ready"
    if state == "working":
        return [_txt("λ ◌", pal["iris"], bold=True)]
    if state == "thinking":
        return [_txt("λ ◈", pal["iris"], bold=True)]
    if state == "waiting":
        return [_txt("λ ◆", pal["gold"], bold=True)]
    if state == "starting":
        return [_txt("λ ○", pal["muted"], bold=True)]
    return [_txt("λ", pal["rose"], bold=True)]


def _permissions_segment(thread: dict[str, Any], pal: dict[str, str]) -> list[dict[str, Any]]:
    approval = thread.get("approval") or {}
    perms = thread.get("permissions") or {}
    parts: list[dict[str, Any]] = []

    if approval.get("reviewer") == "auto-review":
        parts.append(_txt("auto", pal["foam"]))
    elif approval.get("policy") == "never":
        parts.append(_txt("yolo", pal["gold"]))

    ptype = perms.get("type")
    fs_type = (perms.get("file_system") or {}).get("type") if isinstance(perms.get("file_system"), dict) else None
    if ptype == "disabled" or fs_type == "unrestricted":
        if parts:
            parts.append(_txt(" ", preserve=True))
        parts.append(_txt("full", pal["love"]))
    elif ptype == "managed" and fs_type == "restricted":
        if parts:
            parts.append(_txt(" ", preserve=True))
        parts.append(_txt("sbx", pal["pine"]))

    return parts


def _model_segment(thread: dict[str, Any], config: dict[str, Any], pal: dict[str, str]) -> list[dict[str, Any]]:
    model = thread.get("model") or {}
    name = (model.get("display_name") or model.get("id") or "codex").strip()
    reasoning = (model.get("reasoning_level") or "").strip().lower()
    effort_short = {"medium": "med", "minimal": "min"}.get(reasoning, reasoning)

    parts = [_txt(" ", pal["iris"], preserve=True), _txt(name, pal["text"], bold=True)]
    if effort_short and effort_short not in name.lower():
        parts.append(_txt(" ", preserve=True))
        parts.append(_txt(effort_short, pal["subtle"]))

    profile = (config.get("profile") or "").strip()
    if profile:
        parts.append(_txt(" ", preserve=True))
        parts.append(_txt(f"[{profile}]", pal["iris"]))

    return parts


def _context_segment(thread: dict[str, Any], pal: dict[str, str], bar_width: int = 6) -> list[dict[str, Any]]:
    ctx = ((thread.get("usage") or {}).get("context")) or {}
    pct = ctx.get("used_percentage")
    if pct is None:
        used = ctx.get("used_tokens")
        win = ctx.get("context_window_size")
        if isinstance(used, (int, float)) and isinstance(win, (int, float)) and win > 0:
            pct = (used / win) * 100.0
    if not isinstance(pct, (int, float)):
        return []

    pct = max(0.0, min(100.0, float(pct)))
    exact = (pct / 100.0) * bar_width
    full = int(exact)
    has_half = (exact - full) >= 0.4 and full < bar_width

    nodes = [_txt("ctx ", pal["muted"], preserve=True)]
    for i in range(full):
        pos = i / (bar_width - 1) if bar_width > 1 else pct / 100.0
        nodes.append(_txt("━", _gradient_hex(pos, pal)))
    if has_half:
        pos = full / (bar_width - 1) if bar_width > 1 else pct / 100.0
        nodes.append(_txt("╸", _gradient_hex(pos, pal)))
        empty_count = bar_width - full - 1
    else:
        empty_count = bar_width - full
    if empty_count > 0:
        nodes.append(_txt("─" * empty_count, pal["muted"]))

    tip_color = _gradient_hex(pct / 100.0, pal)
    nodes.append(_txt(" ", preserve=True))
    nodes.append(_txt(f"{round(pct)}%", tip_color, bold=pct >= 80))
    return nodes


def _format_countdown(resets_at: int | float | None) -> str:
    if not isinstance(resets_at, (int, float)):
        return ""
    remaining = int(resets_at - time.time())
    if remaining <= 0:
        return ""
    days, rem = divmod(remaining, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    if days > 0:
        return f"{days}d{hours}h"
    if hours > 0:
        return f"{hours}h{mins:02d}m"
    return f"{max(1, mins)}m"


def _quota_color(used_pct: float, pal: dict[str, str]) -> str:
    if used_pct >= 90:
        return pal["love"]
    if used_pct >= 70:
        return pal["gold"]
    if used_pct < 45:
        return pal["foam"]
    return pal["subtle"]


def _format_limit(label: str, window: dict[str, Any] | None, pal: dict[str, str], show_reset: bool) -> list[dict[str, Any]]:
    if not isinstance(window, dict):
        return []
    used = window.get("used_percent")
    if not isinstance(used, (int, float)):
        return []
    used_val = min(100.0, max(0.0, float(used)))
    remaining = 100 - round(used_val)
    color = _quota_color(used_val, pal)
    filled = round(remaining / 25)
    nodes = [_txt(f"{label} ", pal["muted"], preserve=True)]
    if filled:
        nodes.append(_txt("━" * filled, color))
    if filled < 4:
        nodes.append(_txt("─" * (4 - filled), pal["muted"]))
    nodes.append(_txt(f" {remaining}%", color, bold=used_val >= 85, preserve=True))
    if show_reset:
        cd = _format_countdown(window.get("resets_at"))
        if cd:
            nodes.append(_txt(f" {cd}", pal["muted"], preserve=True))
    return nodes


def _rate_limits_segments(account: dict[str, Any], pal: dict[str, str]) -> list[list[dict[str, Any]]]:
    limits = account.get("rate_limits")
    if not isinstance(limits, list) or not limits:
        return []

    snap = limits[0] if isinstance(limits[0], dict) else {}
    primary = snap.get("primary_limit")
    secondary = snap.get("secondary_limit")

    segs: list[list[dict[str, Any]]] = []
    if primary:
        mins = primary.get("window_minutes") if isinstance(primary, dict) else None
        lbl = f"{mins // 60}h" if isinstance(mins, int) and mins >= 60 and mins < 1440 else "5h"
        s = _format_limit(lbl, primary, pal, show_reset=True)
        if s:
            segs.append(s)
    if secondary:
        mins = secondary.get("window_minutes") if isinstance(secondary, dict) else None
        lbl = f"{mins // 1440}d" if isinstance(mins, int) and mins >= 1440 else "7d"
        s = _format_limit(lbl, secondary, pal, show_reset=False)
        if s:
            segs.append(s)
    return segs


def _workspace_git_segments(thread: dict[str, Any], pal: dict[str, str]) -> list[list[dict[str, Any]]]:
    cwd = (thread.get("workspace") or {}).get("cwd") or ""
    segs: list[list[dict[str, Any]]] = []

    git = _git_info(cwd)
    if git:
        branch_nodes = [_txt(f"{GIT_ICON} {git['branch']}", pal["rose"], bold=True)]
        flags = []
        if git["conflicted"]:
            flags.append(f"={git['conflicted']}")
        if git["staged"]:
            flags.append(f"+{git['staged']}")
        if git["modified"]:
            flags.append(f"!{git['modified']}")
        if git["untracked"]:
            flags.append(f"?{git['untracked']}")
        if git["ahead"]:
            flags.append(f"⇡{git['ahead']}")
        if git["behind"]:
            flags.append(f"⇣{git['behind']}")
        if flags:
            branch_nodes.append(_txt(" ", preserve=True))
            branch_nodes.append(_txt(" ".join(flags), pal["gold"]))
        segs.append(branch_nodes)

    if cwd:
        folder = Path(cwd).name or cwd
        segs.append([_txt(f" {folder}", pal["subtle"])])

    return segs


def render(state: dict[str, Any]) -> dict[str, Any]:
    """Return the Codex statusline UI tree for this thread snapshot."""
    pal = load_palette()
    thread = state.get("thread") or {}
    account = state.get("account") or {}
    config = state.get("config") or {}

    left_children: list[dict[str, Any]] = []

    state_pill = _make_pill(
        [_state_segment(thread, pal), _permissions_segment(thread, pal)],
        pal["overlay"],
        pal,
    )
    if state_pill:
        left_children.append(state_pill)

    model_pill = _make_pill(
        [_model_segment(thread, config, pal)],
        pal["surface"],
        pal,
    )
    if model_pill:
        left_children.append(model_pill)

    right_children: list[dict[str, Any]] = []

    context_pill = _make_pill([_context_segment(thread, pal)], pal["surface"], pal)
    if context_pill:
        right_children.append(context_pill)

    limits = _rate_limits_segments(account, pal)
    usage_pill = _make_pill(limits, pal["surface"], pal)
    if usage_pill:
        right_children.append(usage_pill)

    ws_pill = _make_pill(_workspace_git_segments(thread, pal), pal["surface"], pal)
    if ws_pill:
        right_children.append(ws_pill)

    root_children: list[dict[str, Any]] = list(left_children)
    if right_children:
        root_children.append({"type": "spacer"})
        root_children.extend(right_children)

    return {
        "type": "row",
        "props": {"gap": 1, "rowGap": 0, "wrap": "wrap"},
        "children": root_children,
    }


def respond(method: str, params: dict[str, Any]) -> dict[str, Any]:
    if method == "initialize":
        return {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": "codex-statusline", "version": "1.0.0"},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method == "tools/call":
        if params.get("name") != TOOL["name"]:
            raise ValueError("Unknown tool name")
        return {
            "content": [{"type": "text", "text": f"The statusline resource is {URI}."}]
        }
    if method == "resources/list":
        return {
            "resources": [
                {"name": "footer", "uri": URI, "mimeType": "application/json"}
            ]
        }
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != URI:
            raise ValueError("Unknown resource URI")
        meta = params.get("_meta") or {}
        state = meta.get("com.openai/codex-statusline-state") or {}
        return {
            "contents": [
                {
                    "uri": URI,
                    "mimeType": "application/json",
                    "text": json.dumps(render(state), ensure_ascii=False),
                }
            ]
        }
    raise KeyError(method)


def main() -> None:
    out = sys.stdout.buffer
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        reply: dict[str, Any] = {"jsonrpc": "2.0", "id": None}
        try:
            request = json.loads(line.decode("utf-8"))
            if not isinstance(request, dict) or not isinstance(request.get("method"), str):
                reply["error"] = {"code": -32600, "message": "Invalid request"}
            elif "id" not in request:
                continue
            else:
                reply["id"] = request["id"]
                reply["result"] = respond(request["method"], request.get("params") or {})
        except (json.JSONDecodeError, UnicodeDecodeError):
            reply["error"] = {"code": -32700, "message": "Parse error"}
        except KeyError:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        except (TypeError, ValueError, AttributeError):
            reply["error"] = {"code": -32602, "message": "Invalid parameters"}
        out.write((json.dumps(reply, ensure_ascii=True) + "\n").encode("utf-8"))
        out.flush()


if __name__ == "__main__":
    main()
