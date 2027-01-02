import palette_runtime as pr
from desktop import settings_styles, starprompt, yasb_bar


def test_catalog_lists_each_selector_in_order_without_writing(tmp_path, capsys):
    settings_styles.catalog(tmp_path)
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        *(f"prompt\t{k}\t{label}\t{int(k == 'classic')}" for k, label in starprompt.PRESETS.items()),
        *(f"bar\t{k}\t{label}\t{int(k == 'accelerator')}" for k, label in yasb_bar.PRESETS.items()),
    ]
    assert not list(tmp_path.iterdir())


def test_catalog_follows_palette_defaults_and_local_choices(tmp_path, capsys):
    pr.write_local_preset("paper-minimal", tmp_path)
    settings_styles.catalog(tmp_path)
    assert "prompt\tminimal\tMinimal\t1" in capsys.readouterr().out.splitlines()
    starprompt.switch("islands", tmp_path)
    (tmp_path / ".config/yasb").mkdir()
    yasb_bar.switch("classic", tmp_path)
    settings_styles.catalog(tmp_path)
    selected = [line for line in capsys.readouterr().out.splitlines() if line.endswith("\t1")]
    assert selected == ["prompt\tislands\tRounded Islands\t1", "bar\tclassic\tNebula Classic\t1"]
    yasb_bar.switch("macos", tmp_path)
    settings_styles.catalog(tmp_path)
    selected = [line for line in capsys.readouterr().out.splitlines() if line.endswith("\t1")]
    assert selected == ["prompt\tislands\tRounded Islands\t1", "bar\tmacos\tmacOS Menu Bar\t1"]
