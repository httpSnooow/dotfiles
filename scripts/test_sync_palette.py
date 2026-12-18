"""Sync tests: patch primitives and CLI of scripts/sync_palette.py."""

from __future__ import annotations

import pathlib
import shutil
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import palette_lib as pl  # noqa: E402
import palette_targets as pt  # noqa: E402
import sync_palette as sp  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


# --- replace_fenced ---------------------------------------------------------

def test_replace_fenced_happy_path():
    text = "a\n# @palette:start\nold\n# @palette:end\nb\n"
    out = pt.replace_fenced(text, "@palette:start", "@palette:end", "new1\nnew2")
    assert out == "a\n# @palette:start\nnew1\nnew2\n# @palette:end\nb\n"


def test_replace_fenced_missing_marker():
    with pytest.raises(pl.PaletteError):
        pt.replace_fenced("a\nb\n", "@palette:start", "@palette:end", "x")
    with pytest.raises(pl.PaletteError):
        pt.replace_fenced("# @palette:start\nx\n", "@palette:start", "@palette:end", "x")


def test_replace_fenced_duplicate_and_reversed():
    dup = "# @palette:start\n# @palette:end\n# @palette:start\n# @palette:end\n"
    with pytest.raises(pl.PaletteError):
        pt.replace_fenced(dup, "@palette:start", "@palette:end", "x")
    rev = "# @palette:end\n# @palette:start\n"
    with pytest.raises(pl.PaletteError):
        pt.replace_fenced(rev, "@palette:start", "@palette:end", "x")


# --- replace_jsonc_value ----------------------------------------------------

JSONC = """{
  // "a": "decoy in comment"
  "url": "http://x//y \\" \\"a\\": 1",
  /* "a": block decoy */
  "a": {
    "b": "old", // trailing
    "c": [1, {"b": "nested decoy"}]
  },
  "z": 1
}
"""


def test_replace_jsonc_value_nested_key_and_comments():
    out = pt.replace_jsonc_value(JSONC, ["a", "b"], '"new"')
    assert '"b": "new", // trailing' in out
    assert "nested decoy" in out and '"decoy in comment"' in out
    assert out.count("//") == JSONC.count("//")


def test_replace_jsonc_value_object_value():
    out = pt.replace_jsonc_value(JSONC, ["a"], '{"q": 1}')
    assert '"a": {"q": 1},' in out
    assert '"z": 1' in out


def test_replace_jsonc_value_missing_key():
    with pytest.raises(pt.JsonSpanError):
        pt.replace_jsonc_value(JSONC, ["nope"], "1")
    with pytest.raises(pt.JsonSpanError):
        pt.replace_jsonc_value(JSONC, ["a", "nope"], "1")


def test_jsonc_string_key_with_url_not_confused():
    out = pt.replace_jsonc_value(JSONC, ["z"], "2")
    assert out.endswith('"z": 2\n}\n')


# --- preserve bom/eol --------------------------------------------------------

@pytest.mark.parametrize("bom", [False, True])
@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_read_write_preserve_roundtrip(tmp_path, bom, eol):
    raw = ("\ufeff" if bom else "") + "line1" + eol + "línea2" + eol
    f = tmp_path / "f.txt"
    f.write_bytes(raw.encode("utf-8"))
    text, e, b = pt.read_text_preserve(f)
    assert "\r" not in text and e == eol and b == bom
    pt.write_text_preserve(f, text, e, b)
    assert f.read_bytes() == raw.encode("utf-8")


# --- CLI ----------------------------------------------------------------------

@pytest.fixture()
def mini_repo(tmp_path):
    (tmp_path / "dot_config" / "colors").mkdir(parents=True)
    shutil.copy(REPO_ROOT / "dot_config" / "colors" / "palette.yaml", tmp_path / "dot_config" / "colors" / "palette.yaml")
    (tmp_path / "t.txt").write_text("x\n# @palette:start\nold\n# @palette:end\ny\n", encoding="utf-8")
    return tmp_path


def _render(text, p):
    return pt.replace_fenced(text, "@palette:start", "@palette:end", "rose=" + p["accent"]["rose"])


def _targets():
    return [pt.Target("t.txt", _render)]


def test_check_write_idempotent(mini_repo):
    assert sp.main(["--root", str(mini_repo), "--check"], targets=_targets()) == 1
    assert sp.main(["--root", str(mini_repo)], targets=_targets()) == 0
    assert "rose=#bea3c7" in (mini_repo / "t.txt").read_text(encoding="utf-8")
    before = (mini_repo / "t.txt").read_bytes()
    assert sp.main(["--root", str(mini_repo), "--check"], targets=_targets()) == 0
    assert sp.main(["--root", str(mini_repo)], targets=_targets()) == 0
    assert (mini_repo / "t.txt").read_bytes() == before


def test_diff_does_not_write(mini_repo, capsys):
    before = (mini_repo / "t.txt").read_bytes()
    assert sp.main(["--root", str(mini_repo), "--diff"], targets=_targets()) == 0
    assert (mini_repo / "t.txt").read_bytes() == before
    assert "rose=#bea3c7" in capsys.readouterr().out


def test_auto_derived_requires_diff(mini_repo):
    assert sp.main(["--root", str(mini_repo), "--auto-derived"], targets=_targets()) == 2
    assert sp.main(["--root", str(mini_repo), "--check", "--auto-derived"], targets=_targets()) == 2
    assert sp.main(["--root", str(mini_repo), "--diff", "--auto-derived"], targets=_targets()) == 0


def test_missing_target_file_is_clear_error(mini_repo, capsys):
    t = [pt.Target("missing/nope.txt", _render)]
    assert sp.main(["--root", str(mini_repo), "--check"], targets=t) == 1
    assert "missing/nope.txt" in capsys.readouterr().out


def test_new_target_file_is_created_on_write(mini_repo):
    t = [pt.Target("gen/out.txt", lambda text, p: "rose=" + p["accent"]["rose"] + "\n", create=True)]
    assert sp.main(["--root", str(mini_repo), "--check"], targets=t) == 1
    assert sp.main(["--root", str(mini_repo)], targets=t) == 0
    assert (mini_repo / "gen" / "out.txt").read_text(encoding="utf-8") == "rose=#bea3c7\n"
    assert sp.main(["--root", str(mini_repo), "--check"], targets=t) == 0
