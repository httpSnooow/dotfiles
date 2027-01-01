import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import palette_runtime as pr
from desktop import starprompt, yasb_bar


def catalog(home):
    for kind, presets, active in (
        ("prompt", starprompt.PRESETS, starprompt.active(home)),
        ("bar", yasb_bar.PRESETS, pr.active_bar(home)),
    ):
        for key, label in presets.items():
            print(kind, key, label, int(key == active), sep="\t")


if __name__ == "__main__":
    catalog(Path.home())
