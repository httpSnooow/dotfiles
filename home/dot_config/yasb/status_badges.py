#!/usr/bin/env python3
"""Ultra-fast YASB conditional status badges (Deep Work + Pomodoro, Caffeine, Night Light).

Reads local JSON/flag state files in <5ms with stdlib only.
Prints empty output when all states are inactive so YASB `hide_empty: true`
hides the pill completely (zero visual clutter).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import pathlib
import subprocess
import sys
from typing import Any


def _read_json(path: pathlib.Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _parse_utc(iso_str: str | None) -> dt.datetime | None:
    if not iso_str or not isinstance(iso_str, str):
        return None
    s = iso_str.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def _notify_pomodoro_done() -> None:
    try:
        ps = (
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null; "
            "$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
            "$nodes = $xml.GetElementsByTagName('text'); "
            "$nodes.Item(0).AppendChild($xml.CreateTextNode('Pomodoro concluído')) > $null; "
            "$nodes.Item(1).AppendChild($xml.CreateTextNode('Bloco de foco encerrado. Faça uma pausa curta ou reinicie com pomo.')) > $null; "
            "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml); "
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('GlazeWM Focus').Show($toast)"
        )
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        pass


def collect_state(home: pathlib.Path, now_utc: dt.datetime | None = None, notify: bool = False) -> dict[str, Any]:
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    dw_path = home / ".glzr" / "flow" / "deep-work-state.json"
    dw = _read_json(dw_path)
    deep_work = bool(dw.get("Active") or dw.get("active"))

    pomo_path = home / ".glzr" / "flow" / "pomodoro-state.json"
    pomo = _read_json(pomo_path)

    pomo_active = False
    pomo_done = False
    pomo_remaining_min = 0

    # Standalone pomodoro takes precedence over Deep Work embedded timer
    if pomo.get("Active") or pomo.get("active"):
        end_dt = _parse_utc(pomo.get("EndUtc") or pomo.get("endUtc"))
        if end_dt is not None:
            pomo_active = True
            rem_sec = (end_dt - now).total_seconds()
            if rem_sec <= 0:
                pomo_done = True
                if notify and not pomo.get("Notified"):
                    pomo["Notified"] = True
                    try:
                        pomo_path.write_text(json.dumps(pomo), encoding="utf-8")
                    except OSError:
                        pass
                    _notify_pomodoro_done()
            else:
                pomo_remaining_min = max(1, int(math.ceil(rem_sec / 60.0)))
    elif deep_work:
        end_dt = _parse_utc(dw.get("PomodoroEndUtc") or dw.get("pomodoroEndUtc"))
        if end_dt is not None:
            pomo_active = True
            rem_sec = (end_dt - now).total_seconds()
            if rem_sec <= 0:
                pomo_done = True
                if notify and not dw.get("PomodoroNotified"):
                    dw["PomodoroNotified"] = True
                    try:
                        dw_path.write_text(json.dumps(dw), encoding="utf-8")
                    except OSError:
                        pass
                    _notify_pomodoro_done()
            else:
                pomo_remaining_min = max(1, int(math.ceil(rem_sec / 60.0)))

    caffeine_flag = home / ".glzr" / "idle-daemon" / "caffeine.enabled"
    caffeine = caffeine_flag.is_file()

    nl = _read_json(home / ".config" / "colors" / "nightlight.local.json")
    night_enabled = bool(nl.get("enabled"))
    kelvin_raw = nl.get("kelvin", 4200)
    try:
        night_kelvin = int(kelvin_raw)
    except (TypeError, ValueError):
        night_kelvin = 4200

    return {
        "deep_work": deep_work,
        "pomo_active": pomo_active,
        "pomo_done": pomo_done,
        "pomo_remaining_min": pomo_remaining_min,
        "caffeine": caffeine,
        "night_light": night_enabled,
        "night_kelvin": night_kelvin,
    }


def format_badges(state: dict[str, Any]) -> str:
    parts: list[str] = []
    if state.get("deep_work"):
        if state.get("pomo_active"):
            if state.get("pomo_done"):
                parts.append("\U000f04b2 FOCUS \u00b7 \U000f051f DONE")
            else:
                parts.append(f"\U000f04b2 FOCUS {state.get('pomo_remaining_min', 0)}m")
        else:
            parts.append("\U000f04b2 FOCUS")
    elif state.get("pomo_active"):
        if state.get("pomo_done"):
            parts.append("\U000f051f DONE")
        else:
            parts.append(f"\U000f051f {state.get('pomo_remaining_min', 0)}m")

    if state.get("caffeine"):
        parts.append("\U000f0176 CAFF")
    if state.get("night_light"):
        parts.append(f"\U000f0594 {state.get('night_kelvin', 4200)}K")
    return " \u00b7 ".join(parts)


def toggle_caffeine(home: pathlib.Path) -> bool:
    flag = home / ".glzr" / "idle-daemon" / "caffeine.enabled"
    flag.parent.mkdir(parents=True, exist_ok=True)
    if flag.is_file():
        flag.unlink()
        return False
    flag.write_text("on\n", encoding="utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="YASB conditional status badges")
    parser.add_argument("--home", default=str(pathlib.Path.home()), help="Override home directory")
    parser.add_argument("--toggle-caffeine", action="store_true", help="Toggle Caffeine idle-daemon inhibit")
    parser.add_argument("--status-json", action="store_true", help="Print JSON state")
    args = parser.parse_args(argv)

    home = pathlib.Path(args.home)
    if args.toggle_caffeine:
        active = toggle_caffeine(home)
        print("caffeine: ON" if active else "caffeine: OFF")
        return 0

    state = collect_state(home, notify=not args.status_json)
    if args.status_json:
        print(json.dumps(state))
        return 0

    out = format_badges(state)
    if out:
        sys.stdout.buffer.write((out + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
