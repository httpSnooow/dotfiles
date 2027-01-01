import importlib.util
import json
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parents[2] / "home"
spec = importlib.util.spec_from_file_location("codex_statusline", HOME / "dot_codex/statusline/codex_statusline.py")
hud = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hud)


def flatten(node):
    if isinstance(node, str):
        return node
    return "".join(map(flatten, node["children"]))


def luminance(color):
    channels = [v / 255 for v in hud._hex_to_rgb(color)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
    return sum(a * b for a, b in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))


@pytest.mark.parametrize("path", sorted((HOME / "dot_config/colors/palettes").glob("*.yaml")), ids=lambda p: p.stem)
def test_quota_label_readable_on_pill(path, monkeypatch):
    monkeypatch.setenv("CODEX_PALETTE_PATH", str(path))
    pal = hud.load_palette()
    label = hud._format_limit("5h", {"used_percent": 76}, pal, True)[0]
    low, high = sorted(map(luminance, [label["props"]["color"], pal["surface"]]))
    assert (high + 0.05) / (low + 0.05) >= 4.5


@pytest.mark.parametrize(("used", "expected"), [(-1, "━━━━ 100%"), (76, "━─── 24%"), (110, "──── 0%")])
def test_remaining_limit(used, expected):
    nodes = hud._format_limit("5h", {"used_percent": used}, hud.DEFAULT_PALETTE, False)
    assert "".join(map(flatten, nodes)) == f"5h {expected}"


def test_footer_distinguishes_used_context_from_available_quota(monkeypatch):
    monkeypatch.setattr(hud.time, "time", lambda: 1000)
    monkeypatch.setattr(hud, "_git_info", lambda cwd: None)
    state = {
        "thread": {"workspace": {"cwd": "/repo"}, "usage": {"context": {"used_percentage": 32}}},
        "account": {"rate_limits": [{
            "primary_limit": {"used_percent": 76, "resets_at": 4600},
            "secondary_limit": {"used_percent": 55},
        }]},
    }
    params = {"uri": hud.URI, "_meta": {"com.openai/codex-statusline-state": state}}
    result = hud.respond("resources/read", params)
    tree = json.loads(result["contents"][0]["text"])
    pills = [flatten(n) for n in tree["children"] if n["type"] == "row"]
    assert any("ctx" in p and "32%" in p and "5h" not in p for p in pills)
    assert all("saldo" not in p for p in pills)
    assert any("5h ━─── 24% 1h00m" in p and "7d ━━── 45%" in p for p in pills)
    assert " repo" in pills[-1]


def test_no_quota_without_data():
    assert not hud._rate_limits_segments({"rate_limits": [{"primary_limit": {}}]}, hud.DEFAULT_PALETTE)
