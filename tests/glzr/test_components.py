"""Cross-check the catalog against native projects and the rendered chezmoi hook."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
GLZR = ROOT / "tools/glzr"


@pytest.fixture(scope="module")
def components():
    return json.loads((GLZR / "components.json").read_text(encoding="utf-8"))


def test_catalog_covers_each_build_and_suite_once(components):
    names = [item["dir"] for item in components]
    keys = [item["key"] for item in components]
    assert len(keys) == len(set(keys))
    assert all(re.fullmatch("[a-z][a-z0-9]*", key) for key in keys)
    assert sorted(names) == sorted(path.parent.name for path in GLZR.glob("*/build.ps1"))
    for item in components:
        project = GLZR / item["dir"]
        assert (project / "tests/RunTests.cs").is_file()
        build = (project / "build.ps1").read_text(encoding="utf-8")
        outputs = set(re.findall(r'"(glazewm-[a-z-]+(?<!-tests)\.exe)"', build))
        assert sorted(item["outputs"]) == sorted(outputs)
        assert item["outputs"][0] == f"glazewm-{project.name}.exe"
        for process in [item.get("process"), *item.get("stop", [])]:
            if process:
                assert f"{process}.exe" in item["outputs"]
        if item.get("launch"):
            assert item["launch"] in item["outputs"]


def test_native_runner_rejects_missing_or_duplicate_projects(tmp_path, monkeypatch):
    import run_csharp_tests

    monkeypatch.setattr(run_csharp_tests, "REPO_ROOT", tmp_path)
    root = tmp_path / "tools/glzr"
    project = root / "sample"
    (project / "tests").mkdir(parents=True)
    (project / "build.ps1").touch()
    catalog = root / "components.json"
    catalog.write_text("[]")
    with pytest.raises(ValueError, match="catalog and build"):
        run_csharp_tests.discover_test_projects()
    catalog.write_text('[{"dir":"sample"}]')
    with pytest.raises(ValueError, match="RunTests.cs"):
        run_csharp_tests.discover_test_projects()
    (project / "tests/RunTests.cs").touch()
    assert run_csharp_tests.discover_test_projects() == [project]
    catalog.write_text('[{"dir":"sample"},{"dir":"sample"}]')
    with pytest.raises(ValueError, match="catalog and build"):
        run_csharp_tests.discover_test_projects()


def test_hosted_modules_match_native_registration(components):
    hosted = [entry["dir"] for entry in components if entry.get("hosted")]
    assert hosted
    supervisor = (GLZR / "daemon/src/DaemonSupervisor.cs").read_text(encoding="utf-8")
    names = supervisor.split("string[] AllModules =", 1)[1].split("};", 1)[0]
    assert hosted == re.findall(r'"([a-z-]+)"', names)
    program = (GLZR / "daemon/src/Program.cs").read_text(encoding="utf-8")
    assert hosted == re.findall(r'new ModuleSpec\("([^"]+)"', program)
    assert hosted == re.findall(r'opts.IsModuleEnabled\("([^"]+)"', program)


def test_rendered_build_hook_preserves_projects_and_daemon_dependencies(components):
    template = ROOT / "home/.chezmoiscripts/run_onchange_after_20_build-glzr.ps1.tmpl"
    hook = subprocess.run(
        ["chezmoi", "execute-template", "--source", ROOT, "--working-tree", ROOT],
        input=template.read_text(encoding="utf-8"),
        capture_output=True, text=True, encoding="utf-8", check=True, timeout=10,
    ).stdout
    calls = re.findall(r'Build-GlazeHelperViaScript -Key "(\w+)"\s+-DirName "([\w-]+)"\s+-Outputs @\((.*?)\)(.*)', hook)
    assert [(key, name) for key, name, _, _ in calls] == [(item["key"], item["dir"]) for item in components]
    hashes = dict(re.findall(r'^\s+(\w+) = "([a-f0-9-]+)"', hook, re.M))
    assert hashes.keys() == {item["key"] for item in components}
    assert not next(item for item in components if item["dir"] == "workspace-overview").get("process")
    for item, (key, name, outputs, options) in zip(components, calls, strict=True):
        project = GLZR / name
        assert len(hashes[key].split("-")) == 1 + len(list((project / "src").glob("*")))
        assert re.findall(r'"([^"]+)"', outputs) == item["outputs"]
        if item.get("process"):
            assert f'-DaemonProcessName "{item["process"]}"' in options
        else:
            assert "-DaemonProcessName" not in options
        if name == "scratchpad":
            assert '-DaemonArgs "--daemon"' in options
        if name == "daemon":
            assert '-ExtraStopProcessNames @("glazewm-daemon-watch")' in options
            assert '-LaunchExeName "glazewm-daemon-watch.exe"' in options
    combined = next(line for line in hook.splitlines() if '$hashes["glazedaemon"] =' in line)
    expected = ["glazedaemon", *(item["key"] for item in components if item.get("hosted"))]
    assert re.findall(r"\$hashes\['(\w+)'\]", combined) == expected
