"""Validation tests for Hyprland-parity GlazeWM, tacky-borders, and scratchpad setup."""

from __future__ import annotations

import pathlib
import re

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_tacky_borders_uses_rose_pine_gradient_glow_and_no_log_spam(palette, allowed_hexes):
    tb_path = REPO_ROOT / "home" / "dot_config" / "tacky-borders" / "config.yaml"
    tb_text = tb_path.read_text(encoding="utf-8")

    # Logging disabled in production to avoid per-frame disk I/O from focus-trail overlay
    assert "enable_logging: False" in tb_text

    # Active border colors strictly come from palette.yaml (gradient or mono solid + border_inactive)
    start_hex = palette["extra"]["border_active_start"]
    end_hex = palette["extra"]["border_active_end"]
    inactive = palette["extra"]["border_inactive"]
    assert f'colors: ["{start_hex}", "{end_hex}"]' in tb_text
    assert f'inactive_color: "{inactive}44"' in tb_text
    for base_hex in (start_hex, end_hex, inactive):
        assert base_hex in allowed_hexes

    # Subtle glow enabled on active window
    assert "type: Glow" in tb_text
    assert "opacity: 0.45" in tb_text

    # Overlays & launchers ignored (zebar removed; glazewm-daemon, watchdog & glazewm-osd covered)
    for ignored in ('"glazewm-daemon"', '"glazewm-daemon-watch"', '"glazewm-focus-trail"', '"glazewm-osd"', '"glazewm-power-menu"', '"yasb"', '"Flow.Launcher"', '"copyq"', '"AutoHideMouseCursor"', '"mousemaster"'):
        assert ignored in tb_text, f"tacky-borders missing ignore rule for {ignored}"
    assert 'name: "zebar"' not in tb_text, "stale zebar rule should be removed from tacky-borders"


def test_glazewm_hyprland_parity_config():
    glaze_path = REPO_ROOT / "home" / "dot_glzr" / "glazewm" / "config.yaml.tmpl"
    glaze_text = glaze_path.read_text(encoding="utf-8")

    # No window-movement animations section (explicitly excluded for 60Hz stability)
    assert "\nanimations:" not in glaze_text

    # Ergonomics & dual-monitor focus (focus_follows_cursor + cursor_jump disabled for keyboard-first nav)
    assert "focus_follows_cursor: false" in glaze_text
    assert re.search(r"cursor_jump:\s*\n\s*enabled:\s*false", glaze_text), "cursor_jump must stay disabled"
    assert 'hide_method: "cloak"' in glaze_text
    assert "mousemaster.exe" in glaze_text
    assert 'window_process: {equals: "mousemaster"}' in glaze_text

    # Unified daemon host + pure-C watchdog + ultra-fast C triggers wired on directional & scratchpad bindings
    assert "glazewm-daemon-watch.exe" in glaze_text
    assert "glazewm-daemon.exe" in glaze_text
    assert "glazewm-daemon.exe --stop" in glaze_text
    assert 'window_process: {equals: "glazewm-daemon"}' in glaze_text
    assert 'window_process: {equals: "glazewm-daemon-watch"}' in glaze_text
    assert "glazewm-smart-focus-send.exe left" in glaze_text
    assert "glazewm-smart-focus-send.exe right" in glaze_text
    assert "glazewm-smart-focus-send.exe up" in glaze_text
    assert "glazewm-smart-focus-send.exe down" in glaze_text
    assert 'window_process: {equals: "glazewm-smart-focus"}' in glaze_text
    assert 'window_process: {equals: "glazewm-smart-focus-send"}' in glaze_text

    # Deterministic dual-monitor workspaces + scratchpad workspace S
    assert "bind_to_monitor: 0" in glaze_text
    assert "bind_to_monitor: 1" in glaze_text
    assert "keep_alive: true" in glaze_text
    assert '- name: "S"' in glaze_text
    assert 'display_name: "✦"' in glaze_text

    # On-monitor workspace cycling (slidefade) + silent move + visual power menu + scratchpad & named slots
    assert "glazewm-window-animations-send.exe next" in glaze_text
    assert "glazewm-window-animations-send.exe prev" in glaze_text
    assert "glazewm-window-animations-send.exe ws1" in glaze_text
    assert "glazewm-power-menu.exe" in glaze_text
    assert 'bindings: ["alt+x"]' in glaze_text
    assert 'window_process: {equals: "glazewm-osd"}' in glaze_text
    assert 'window_process: {equals: "glazewm-inactive-dim"}' in glaze_text
    assert 'window_process: {equals: "glazewm-idle-daemon"}' in glaze_text
    assert 'window_process: {equals: "glazewm-workspace-overview"}' in glaze_text
    assert 'window_process: {equals: "glazewm-workspace-overview-send"}' in glaze_text
    assert "glazewm-workspace-overview-send.exe toggle" in glaze_text
    assert 'bindings: ["alt+w"]' in glaze_text
    assert "glazewm-flow.exe focus-or-spawn zen" in glaze_text
    assert "glazewm-flow.exe focus-or-spawn code" in glaze_text
    assert "glazewm-flow.exe focus-or-spawn discord" in glaze_text
    assert "glazewm-flow.exe deep-work" in glaze_text
    assert "glazewm-flow.exe capture" in glaze_text
    assert 'bindings: ["alt+shift+z"]' in glaze_text
    assert 'bindings: ["alt+shift+c"]' in glaze_text
    assert 'bindings: ["alt+shift+m"]' in glaze_text
    assert 'bindings: ["alt+shift+x"]' in glaze_text
    assert 'bindings: ["alt+shift+g"]' in glaze_text
    assert 'commands: ["move --workspace 2"]' in glaze_text
    assert 'window_process: {equals: "Code"}' in glaze_text
    assert 'commands: ["move --workspace 6"]' in glaze_text
    assert 'window_process: {equals: "zen"}' in glaze_text
    assert 'window_class: {equals: "MozillaWindowClass"}' in glaze_text
    assert 'commands: ["move --workspace 7"]' in glaze_text
    assert 'commands: ["move --workspace 9"]' in glaze_text
    assert 'window_process: {equals: "obs64"}' not in glaze_text
    assert "espansod.exe service start --unmanaged" in glaze_text
    assert 'window_process: {equals: "espansod"}' in glaze_text
    assert 'window_process: {equals: "glazewm-flow"}' in glaze_text
    assert 'window_process: {equals: "glazewm-power-menu"}' in glaze_text
    assert 'window_process: {equals: "zebar"}' not in glaze_text
    assert "glazewm-scratchpad-send.exe toggle" in glaze_text
    assert "glazewm-scratchpad-send.exe stash" in glaze_text
    assert "glazewm-scratchpad-send.exe term" in glaze_text
    assert "glazewm-scratchpad-send.exe pad" in glaze_text
    assert "glazewm-scratchpad-send.exe btop" in glaze_text
    assert 'bindings: ["alt+oem_tilde"]' in glaze_text
    assert 'bindings: ["alt+shift+oem_tilde"]' in glaze_text
    assert 'bindings: ["alt+shift+enter"]' in glaze_text
    assert 'bindings: ["alt+g"]' in glaze_text
    assert 'bindings: ["alt+b"]' in glaze_text
    assert 'bindings: ["alt+ctrl+1"]' in glaze_text
    assert 'bindings: ["alt+ctrl+9"]' in glaze_text
    assert "wezterm-gui.exe start --always-new-process --position=-32000,-32000" in glaze_text

    # Floating utility rules
    assert 'commands: ["set-floating --centered=true"]' in glaze_text
    for util_proc in ('"CalculatorApp"', '"Taskmgr"', '"SnippingTool"', '"windhawk"'):
        assert util_proc in glaze_text, f"Missing floating rule for {util_proc}"


def test_scratchpad_plugin_sources_tracked_without_runtime_artifacts():
    sp_root = REPO_ROOT / "tools" / "glzr" / "scratchpad"
    for rel in (
        "build.ps1",
        "src/Program.cs",
        "src/IpcRunner.cs",
        "src/ScratchpadEngine.cs",
        "src/ScratchpadModels.cs",
        "src/send.c",
        "tests/RunTests.cs",
    ):
        assert (sp_root / rel).is_file(), f"Missing tracked scratchpad file: {rel}"

    # Ensure compiled binaries and runtime state/logs are not tracked inside chezmoi source
    for bad in sp_root.rglob("*.exe"):
        raise AssertionError(f"Compiled binary should not be in chezmoi source: {bad}")
    for bad in sp_root.rglob("*.log"):
        raise AssertionError(f"Log file should not be in chezmoi source: {bad}")
    assert not (sp_root / "scratchpad-state.json").exists()


def test_power_menu_plugin_sources_tracked_without_runtime_artifacts():
    pm_root = REPO_ROOT / "tools" / "glzr" / "power-menu"
    for rel in (
        "build.ps1",
        "src/Program.cs",
        "src/PowerMenuModel.cs",
        "src/PowerMenuForm.cs",
        "tests/RunTests.cs",
    ):
        assert (pm_root / rel).is_file(), f"Missing tracked power-menu file: {rel}"

    for bad in pm_root.rglob("*.exe"):
        raise AssertionError(f"Compiled binary should not be in chezmoi source: {bad}")
    for bad in pm_root.rglob("*.log"):
        raise AssertionError(f"Log file should not be in chezmoi source: {bad}")


def test_smart_focus_plugin_sources_tracked_without_runtime_artifacts():
    sf_root = REPO_ROOT / "tools" / "glzr" / "smart-focus"
    for rel in (
        "build.ps1",
        "src/Program.cs",
        "src/IpcClient.cs",
        "src/SmartFocusEngine.cs",
        "src/SmartFocusModels.cs",
        "src/send.c",
        "tests/RunTests.cs",
    ):
        assert (sf_root / rel).is_file(), f"Missing tracked smart-focus file: {rel}"

    for pattern in ("*.exe", "*.pdb", "*.log"):
        for bad in sf_root.rglob(pattern):
            raise AssertionError(f"Build/runtime artifact should not be in chezmoi source: {bad}")


def test_window_animations_plugin_sources_tracked_without_runtime_artifacts():
    wa_root = REPO_ROOT / "tools" / "glzr" / "window-animations"
    assert (REPO_ROOT / "home" / "dot_glzr" / "window-animations" / "config.json").is_file()
    for rel in (
        "build.ps1",
        "src/Program.cs",
        "src/AnimationEngine.cs",
        "src/send.c",
        "tests/RunTests.cs",
    ):
        assert (wa_root / rel).is_file(), f"Missing tracked window-animations file: {rel}"

    for pattern in ("*.exe", "*.pdb", "*.log"):
        for bad in wa_root.rglob(pattern):
            raise AssertionError(f"Build/runtime artifact should not be in chezmoi source: {bad}")


def test_palette_switcher_plugin_sources_tracked_without_runtime_artifacts():
    ps_root = REPO_ROOT / "tools" / "glzr" / "palette-switcher"
    for rel in (
        "build.ps1",
        "src/Program.cs",
        "src/PalettePreset.cs",
        "src/WallpaperPreviewResolver.cs",
        "src/SwitcherModel.cs",
        "src/BorderPreviewClient.cs",
        "src/SwitcherForm.cs",
        "tests/RunTests.cs",
    ):
        assert (ps_root / rel).is_file(), f"Missing tracked palette-switcher file: {rel}"

    for pattern in ("*.exe", "*.pdb", "*.log"):
        for bad in ps_root.rglob(pattern):
            raise AssertionError(f"Build/runtime artifact should not be in chezmoi source: {bad}")


def test_unified_daemon_sources_tracked_without_runtime_artifacts():
    dm_root = REPO_ROOT / "tools" / "glzr" / "daemon"
    for rel in (
        "build.ps1",
        "src/Program.cs",
        "src/DaemonSupervisor.cs",
        "src/watch.c",
        "tests/RunTests.cs",
    ):
        assert (dm_root / rel).is_file(), f"Missing tracked daemon file: {rel}"

    for pattern in ("*.exe", "*.pdb", "*.log", "status.json"):
        for bad in dm_root.rglob(pattern):
            raise AssertionError(f"Build/runtime artifact should not be in chezmoi source: {bad}")


def test_inactive_dim_plugin_sources_tracked_without_runtime_artifacts():
    id_root = REPO_ROOT / "tools" / "glzr" / "inactive-dim"
    assert (REPO_ROOT / "home" / "dot_glzr" / "inactive-dim" / "config.json").is_file()
    for rel in (
        "build.ps1",
        "src/InactiveDimModels.cs",
        "src/WindowDimmer.cs",
        "src/Program.cs",
        "tests/RunTests.cs",
    ):
        assert (id_root / rel).is_file(), f"Missing tracked inactive-dim file: {rel}"

    for pattern in ("*.exe", "*.pdb", "*.log"):
        for bad in id_root.rglob(pattern):
            raise AssertionError(f"Build/runtime artifact should not be in chezmoi source: {bad}")


def test_idle_daemon_plugin_sources_tracked_without_runtime_artifacts():
    idle_root = REPO_ROOT / "tools" / "glzr" / "idle-daemon"
    assert (REPO_ROOT / "home" / "dot_glzr" / "idle-daemon" / "config.json").is_file()
    for rel in (
        "build.ps1",
        "src/IdleModels.cs",
        "src/IdleSystemBridge.cs",
        "src/Program.cs",
        "tests/RunTests.cs",
    ):
        assert (idle_root / rel).is_file(), f"Missing tracked idle-daemon file: {rel}"

    for pattern in ("*.exe", "*.pdb", "*.log"):
        for bad in idle_root.rglob(pattern):
            raise AssertionError(f"Build/runtime artifact should not be in chezmoi source: {bad}")


def test_workspace_overview_plugin_sources_tracked_without_runtime_artifacts():
    ov_root = REPO_ROOT / "tools" / "glzr" / "workspace-overview"
    assert (REPO_ROOT / "home" / "dot_glzr" / "workspace-overview" / "theme.json").is_file()
    for rel in (
        "build.ps1",
        "src/OverviewTheme.cs",
        "src/OverviewModels.cs",
        "src/OverviewCapture.cs",
        "src/GlazeIpcClient.cs",
        "src/OverviewForm.cs",
        "src/Program.cs",
        "src/send.c",
        "tests/RunTests.cs",
    ):
        assert (ov_root / rel).is_file(), f"Missing tracked workspace-overview file: {rel}"

    for pattern in ("*.exe", "*.pdb", "*.log"):
        for bad in ov_root.rglob(pattern):
            raise AssertionError(f"Build/runtime artifact should not be in chezmoi source: {bad}")


def test_flow_helper_sources_tracked_and_csharp_tests_pass(tmp_path):
    import subprocess

    flow_root = REPO_ROOT / "tools" / "glzr" / "flow"
    assert (REPO_ROOT / "home" / "dot_glzr" / "flow" / "scenes.json").is_file()
    for rel in ("build.ps1", "src/FlowEngine.cs", "src/QuickCaptureForm.cs", "src/Program.cs", "tests/RunTests.cs"):
        assert (flow_root / rel).is_file(), f"Missing tracked flow helper file: {rel}"

    for pattern in ("*.exe", "*.pdb", "*.log", "deep-work-state.json"):
        for bad in flow_root.rglob(pattern):
            raise AssertionError(f"Build/runtime artifact should not be in chezmoi source: {bad}")

    csc = pathlib.Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
    if csc.is_file():
        out_exe = tmp_path / "flow_tests.exe"
        comp = subprocess.run(
            [
                str(csc),
                "/nologo",
                "/target:exe",
                f"/out:{out_exe}",
                "/r:System.dll",
                "/r:System.Core.dll",
                "/r:System.Web.Extensions.dll",
                str(flow_root / "src" / "FlowEngine.cs"),
                str(flow_root / "tests" / "RunTests.cs"),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert comp.returncode == 0, f"GlazeFlow C# test compile failed:\n{comp.stdout}\n{comp.stderr}"
        run = subprocess.run([str(out_exe)], capture_output=True, text=True, check=False)
        assert run.returncode == 0, f"GlazeFlow C# tests failed:\n{run.stdout}\n{run.stderr}"


def test_espanso_and_kanata_nav_layer_configured():
    import json

    pkg_data = json.loads((REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json").read_text(encoding="utf-8"))
    by_name = {app["Name"]: app["Source"] for app in pkg_data["apps"]}
    assert by_name.get("espanso") == "main"

    cfg_text = (REPO_ROOT / "extras" / "espanso" / "config" / "default.yml").read_text(encoding="utf-8")
    assert "toggle_key: OFF" in cfg_text
    assert "search_shortcut: ALT+CTRL+SPACE" in cfg_text

    match_text = (REPO_ROOT / "extras" / "espanso" / "match" / "base.yml").read_text(encoding="utf-8")
    for trig in ('":date"', '":email"', '":pr"', '":cb"', '":->"'):
        assert trig in match_text

    tb_text = (REPO_ROOT / "home" / "dot_config" / "tacky-borders" / "config.yaml").read_text(encoding="utf-8")
    assert '"espansod"' in tb_text
    assert '"glazewm-flow"' in tb_text

    kanata_path = REPO_ROOT / "home" / "AppData" / "Roaming" / "kanata" / "kanata.kbd"
    kanata_text = kanata_path.read_text(encoding="utf-8")
    assert "process-unmapped-keys no" in kanata_text
    # Regression guard: Kanata LLHOOK keystate sync clears PRESSED_KEYS without clearing
    # self.prev_keys whenever GlazeWM swallows a defsrc keydown (e.g. Alt+D/P/,), deadlocking
    # that key even for normal typing until another defsrc key is pressed (fixed in v1.13.0 via `none`).
    assert "windows-sync-keystates none" in kanata_text
    assert "windows-sync-keystates yes" not in kanata_text
    assert "(layer-while-held nav)" in kanata_text
    assert "(layer-while-held meh)" in kanata_text
    assert "(layer-while-held sym)" in kanata_text
    assert "(layer-while-held num)" in kanata_text
    assert "(one-shot-press 800 lsft)" in kanata_text
    for layer in ("(deflayer nav", "(deflayer sym", "(deflayer num", "(deflayer meh"):
        assert layer in kanata_text, f"Missing Kanata layer: {layer}"
    for token in ("left", "down", "up", "rght", "home", "end", "pgdn", "pgup", "C-bspc", "caps", "(unicode"):
        assert token in kanata_text

    # Validate syntax with the real Kanata TTY parser when installed
    import os
    import subprocess
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        matches = list(pathlib.Path(local_app).glob("Microsoft/WinGet/Packages/*kanata*/kanata_windows_tty_winIOv2_x64.exe"))
        if matches:
            chk = subprocess.run([str(matches[0]), "--check", "--cfg", str(kanata_path)], capture_output=True, text=True, check=False)
            assert chk.returncode == 0, f"Kanata --check failed:\n{chk.stdout}\n{chk.stderr}"


def test_control_center_sources_wiring_and_csharp_tests(tmp_path):
    import subprocess

    cc_root = REPO_ROOT / "tools" / "glzr" / "control-center"
    for rel in (
        "build.ps1",
        "src/ControlCenterTheme.cs",
        "src/ControlCenterModel.cs",
        "src/SystemBridge.cs",
        "src/ControlCenterForm.cs",
        "src/Program.cs",
        "tests/RunTests.cs",
    ):
        assert (cc_root / rel).is_file(), f"Missing tracked control-center file: {rel}"

    for pattern in ("*.exe", "*.pdb", "*.log"):
        for bad in cc_root.rglob(pattern):
            raise AssertionError(f"Build/runtime artifact should not be in chezmoi source: {bad}")

    glaze_cfg = (REPO_ROOT / "home" / "dot_glzr" / "glazewm" / "config.yaml.tmpl").read_text(encoding="utf-8")
    assert "glazewm-control-center.exe" in glaze_cfg
    assert 'bindings: ["alt+shift+o"]' in glaze_cfg
    assert '{equals: "glazewm-control-center"}' in glaze_cfg

    tb_cfg = (REPO_ROOT / "home" / "dot_config" / "tacky-borders" / "config.yaml").read_text(encoding="utf-8")
    assert '"glazewm-control-center"' in tb_cfg

    yasb_cfg = (REPO_ROOT / "home" / "dot_config" / "yasb" / "config.yaml").read_text(encoding="utf-8")
    assert "glazewm-control-center.exe" in yasb_cfg

    csc = pathlib.Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
    if csc.is_file():
        out_exe = tmp_path / "cc_tests.exe"
        comp = subprocess.run(
            [
                str(csc),
                "/nologo",
                "/target:exe",
                f"/out:{out_exe}",
                "/r:System.dll",
                "/r:System.Core.dll",
                "/r:System.Drawing.dll",
                "/r:System.Management.dll",
                "/r:System.Runtime.dll",
                "/r:System.Windows.Forms.dll",
                "/r:System.Web.Extensions.dll",
                r"/r:C:\Windows\System32\WinMetadata\Windows.Foundation.winmd",
                r"/r:C:\Windows\System32\WinMetadata\Windows.Media.winmd",
                r"/r:C:\Windows\System32\WinMetadata\Windows.Storage.winmd",
                str(cc_root / "src" / "ControlCenterTheme.cs"),
                str(cc_root / "src" / "ControlCenterModel.cs"),
                str(cc_root / "src" / "SystemBridge.cs"),
                str(cc_root / "tests" / "RunTests.cs"),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert comp.returncode == 0, f"GlazeControlCenter C# test compile failed:\n{comp.stdout}\n{comp.stderr}"
        run = subprocess.run([str(out_exe)], capture_output=True, text=True, check=False)
        assert run.returncode == 0, f"GlazeControlCenter C# tests failed:\n{run.stdout}\n{run.stderr}"


def test_wallpaper_transition_sources_wiring_and_csharp_tests(tmp_path):
    import subprocess

    wt_root = REPO_ROOT / "tools" / "glzr" / "wallpaper-transition"
    for rel in (
        "build.ps1",
        "src/TransitionMath.cs",
        "src/DCompTransitionStage.cs",
        "src/Program.cs",
        "tests/RunTests.cs",
    ):
        assert (wt_root / rel).is_file(), f"Missing tracked wallpaper-transition file: {rel}"

    for pattern in ("*.exe", "*.pdb", "*.log"):
        for bad in wt_root.rglob(pattern):
            raise AssertionError(f"Build/runtime artifact should not be in chezmoi source: {bad}")

    apply_wp = (REPO_ROOT / "scripts" / "desktop" / "apply-wallpaper.ps1").read_text(encoding="utf-8")
    assert "glazewm-wallpaper-transition.exe" in apply_wp
    assert "[switch]$NoTransition" in apply_wp

    sw_pal = (REPO_ROOT / "scripts" / "palette" / "switch-palette.ps1").read_text(encoding="utf-8")
    assert "glazewm-wallpaper-transition.exe" in sw_pal
    assert "--signal-reveal" in sw_pal

    csc = pathlib.Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
    if csc.is_file():
        out_exe = tmp_path / "wt_tests.exe"
        comp = subprocess.run(
            [
                str(csc),
                "/nologo",
                "/target:exe",
                f"/out:{out_exe}",
                "/r:System.dll",
                "/r:System.Core.dll",
                "/r:System.Drawing.dll",
                "/r:System.Windows.Forms.dll",
                str(wt_root / "src" / "TransitionMath.cs"),
                str(wt_root / "tests" / "RunTests.cs"),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert comp.returncode == 0, f"GlazeWallpaperTransition C# test compile failed:\n{comp.stdout}\n{comp.stderr}"
        run = subprocess.run([str(out_exe)], capture_output=True, text=True, check=False)
        assert run.returncode == 0, f"GlazeWallpaperTransition C# tests failed:\n{run.stdout}\n{run.stderr}"




