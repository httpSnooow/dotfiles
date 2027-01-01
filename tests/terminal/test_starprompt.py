import tomllib

import pytest

import palette_runtime as pr
import palette_targets as pt
from desktop import starprompt as sp


def test_restore_hook_is_not_a_pending_edit(tmp_path):
    status = pr.classify_chezmoi_status(sp.ROOT, tmp_path, [" R .chezmoiscripts/zz97_restore-starprompt.ps1"])
    assert status == {"pending": [], "conflicts": []}


def test_cycle_and_restore(tmp_path):
    assert len(sp.PRESETS) == 9
    assert sp.active(tmp_path) == "classic"
    for name in [*list(sp.PRESETS)[1:], "classic"]:
        sp.switch("next", tmp_path)
        assert sp.active(tmp_path) == name
        path = tmp_path / ".config/starship.toml"
        doc = tomllib.loads(path.read_text(encoding="utf-8"))
        assert "$directory" in doc["format"]
        if name == "tokyo":
            assert "$time" in doc["format"]
            assert doc["time"]["disabled"] is False
            assert doc["time"]["time_format"] == "%H:%M"
        assert not pr.filter_non_local_drift(sp.ROOT, tmp_path, [".config/starship.toml"])
        if name == "breeze":
            assert doc["format"] == "$directory\n$character"
            assert "❯" in doc["character"]["success_symbol"]
        path.unlink()
        sp.switch("restore", tmp_path)
        assert path.is_file()


def test_invalid_choice_preserves_state(tmp_path):
    sp.switch("pure", tmp_path)
    with pytest.raises(ValueError):
        sp.switch("unknown", tmp_path)
    assert sp.active(tmp_path) == "pure"


def test_manual_changes_still_detected(tmp_path):
    sp.switch("islands", tmp_path)
    rel = ".config/starship.toml"
    with (tmp_path / rel).open("a") as file:
        file.write("\n# manual\n")
    assert pr.filter_non_local_drift(sp.ROOT, tmp_path, [rel]) == [rel]


def test_palette_change_keeps_explicit_style(tmp_path):
    pr.write_local_preset("paper-minimal", tmp_path)
    assert sp.active(tmp_path) == "minimal"
    sp.switch("islands", tmp_path)
    config = tmp_path / ".config/starship.toml"
    before = tomllib.loads(config.read_text(encoding="utf-8"))
    targets = [target for target in pt.TARGETS if target.rel == sp.STARSHIP_REL]
    assert (
        pr.apply_runtime(
            sp.ROOT, "kanagawa-wave", home_dir=tmp_path, files_only=True, write_state=True, targets=targets
        )
        == 0
    )
    after = tomllib.loads(config.read_text(encoding="utf-8"))
    assert before["palettes"] != after["palettes"]
    assert "" in after["format"]
    assert sp.active(tmp_path) == "islands"
    assert not pr.filter_non_local_drift(sp.ROOT, tmp_path, [".config/starship.toml"])


def test_failed_preference_write_rolls_back(tmp_path):
    config = tmp_path / ".config/starship.toml"
    (tmp_path / sp.STATE).mkdir(parents=True)
    config.write_bytes(b"prior")
    with pytest.raises(OSError):
        sp.switch("pure", tmp_path)
    assert config.read_bytes() == b"prior"
