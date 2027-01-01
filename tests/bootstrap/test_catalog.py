"""Contract tests for the installation catalog."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "home/.chezmoitemplates/components.json"


def test_catalog_owns_every_package_once():
    assert CATALOG.is_file()
    components = json.loads(CATALOG.read_text(encoding="utf-8"))["components"]
    config = ROOT / "home/dot_config"
    scoop = json.loads((config / "scoop/packages.json").read_text(encoding="utf-8"))
    winget = json.loads((config / "packages/winget.json").read_text(encoding="utf-8"))
    assert sorted(app for c in components.values() for app in c["scoop"]) == sorted(a["Name"] for a in scoop["apps"])
    assert sorted(app for c in components.values() for app in c["winget"]) == sorted(
        pkg["PackageIdentifier"] for src in winget["Sources"] for pkg in src["Packages"]
    )


def check_catalog(root):
    script = root / "scripts/generate_catalog.py"
    return subprocess.run([sys.executable, script, "--check"], capture_output=True, text=True, timeout=10)


def test_catalog_is_current():
    result = check_catalog(ROOT)
    assert result.returncode == 0, result.stderr


@pytest.fixture
def checkout(tmp_path):
    for path in (
        "scripts/generate_catalog.py",
        "scripts/bootstrap/generate_catalog.py",
        "docs/applications.md",
        "home/.chezmoitemplates/components.json",
        "home/dot_config/packages/windows.lock.json",
        "home/dot_config/packages/winget.json",
        "home/dot_config/scoop/packages.json",
    ):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, tmp_path / path)
    return tmp_path


def test_check_reports_drift_without_overwriting(checkout):
    page = checkout / "docs/applications.md"
    page.write_text("stale", encoding="utf-8")
    result = check_catalog(checkout)
    assert result.returncode != 0 and "applications.md" in result.stderr
    assert page.read_text(encoding="utf-8") == "stale"


def test_refresh_includes_changed_lock_version(checkout):
    lock = checkout / "home/dot_config/packages/windows.lock.json"
    versions = json.loads(lock.read_text(encoding="utf-8"))
    versions["scoop"]["main/7zip"] = "99.01"
    lock.write_text(json.dumps(versions), encoding="utf-8")
    assert check_catalog(checkout).returncode != 0
    subprocess.run([sys.executable, checkout / "scripts/generate_catalog.py"], check=True, timeout=10)
    assert "| `main/7zip` | Scoop | `99.01` | `core` |" in (checkout / "docs/applications.md").read_text(encoding="utf-8")
    assert check_catalog(checkout).returncode == 0


@pytest.mark.parametrize(("field", "value"), [
    ("scoop", ["git"]), ("requires", ["missing"]), ("requires", ["glazewm"]),
    ("targets", ["AppData"]), ("targets", [".config/bat/themes"]), ("targets", ["../outside"]),
])
def test_rejects_inconsistent_components(checkout, field, value):
    manifest = checkout / CATALOG.relative_to(ROOT)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["components"]["zen"][field] = value
    manifest.write_text(json.dumps(data), encoding="utf-8")
    result = check_catalog(checkout)
    assert result.returncode != 0 and field in result.stderr


def destination_name(part):
    for prefix in ("private_", "readonly_", "executable_", "empty_"):
        part = part.removeprefix(prefix)
    return "." + part[4:] if part.startswith("dot_") else part


def test_each_managed_file_has_a_single_owner():
    components = json.loads(CATALOG.read_text(encoding="utf-8"))["components"]
    targets = {target for component in components.values() for target in component["targets"]}
    home = ROOT / "home"
    externals = (home / ".chezmoiexternal.toml.tmpl").read_text(encoding="utf-8")
    destinations = set(re.findall(r'^\["([^"]+)"\]', externals, re.MULTILINE))
    for path in home.rglob("*"):
        relative = path.relative_to(home)
        if relative.parts[0].startswith(".chezmoi") or "__pycache__" in relative.parts or not path.is_file():
            continue
        destinations.add("/".join(map(destination_name, relative.parts)).removesuffix(".tmpl"))
    owned = set()
    for target in destinations:
        owners = [prefix for prefix in targets if target == prefix or target.startswith(prefix + "/")]
        assert len(owners) == 1, (target, owners)
        owned.update(owners)
    assert targets == owned
