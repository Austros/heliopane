from __future__ import annotations

import json
from pathlib import Path
import re
import shlex

from .models import (
    AppSettings,
    MonitorProfile,
    SUNSHINE_DEFAULT_PORT,
    VNC_DEFAULT_PORT,
    generate_password,
    make_virtual_name,
)


def _parse_kv_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip()
    return values


def _parse_krfb_exec(service_text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in service_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("ExecStart="):
            cmd = stripped[len("ExecStart=") :]
            try:
                tokens = shlex.split(cmd)
            except ValueError:
                tokens = cmd.split()
            i = 0
            while i < len(tokens):
                tok = tokens[i]
                if tok.startswith("--") and i + 1 < len(tokens):
                    result[tok[2:]] = tokens[i + 1]
                    i += 2
                else:
                    i += 1
        elif stripped.startswith("Description="):
            result["description"] = stripped[len("Description=") :]
    return result


class MonitorStore:
    """Persists monitor profiles and app settings in monitors.json."""

    def __init__(
        self,
        store_dir: Path | None = None,
        systemd_dir: Path | None = None,
        user_config_root: Path | None = None,
    ) -> None:
        self.user_config_root = user_config_root or (Path.home() / ".config")
        self.store_dir = store_dir or (self.user_config_root / "heliopane")
        self.legacy_store_file = (
            self.user_config_root / "tablet-monitors-manager" / "monitors.json"
        )
        self.systemd_dir = systemd_dir or (self.user_config_root / "systemd" / "user")
        self.store_file = self.store_dir / "monitors.json"
        self.profiles: list[MonitorProfile] = []
        self.settings: AppSettings = AppSettings()

    def load(self) -> list[MonitorProfile]:
        if not self.store_file.exists():
            if self.legacy_store_file.exists():
                raw = json.loads(self.legacy_store_file.read_text(encoding="utf-8"))
                self.settings = AppSettings.from_dict(raw.get("settings"))
                self.profiles = [
                    MonitorProfile.from_dict(item) for item in raw.get("monitors", [])
                ]
                self.save()
                return list(self.profiles)
            self.profiles = self.bootstrap_from_existing()
            self.settings = AppSettings()
            if self.profiles:
                self.save()
            return list(self.profiles)

        raw = json.loads(self.store_file.read_text(encoding="utf-8"))
        self.settings = AppSettings.from_dict(raw.get("settings"))
        self.profiles = [
            MonitorProfile.from_dict(item) for item in raw.get("monitors", [])
        ]
        return list(self.profiles)

    def save(self) -> None:
        self.store_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "settings": self.settings.to_dict(),
            "monitors": [p.to_dict() for p in self.profiles],
        }
        tmp = self.store_file.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        tmp.replace(self.store_file)

    def get(self, profile_id: str) -> MonitorProfile | None:
        for p in self.profiles:
            if p.id == profile_id:
                return p
        return None

    def upsert(self, profile: MonitorProfile) -> None:
        for idx, existing in enumerate(self.profiles):
            if existing.id == profile.id:
                self.profiles[idx] = profile
                self.save()
                return
        self.profiles.append(profile)
        self.save()

    def remove(self, profile_id: str) -> bool:
        before = len(self.profiles)
        self.profiles = [p for p in self.profiles if p.id != profile_id]
        if len(self.profiles) != before:
            self.save()
            return True
        return False

    def bootstrap_from_existing(self) -> list[MonitorProfile]:
        """Discover already-configured virtual-monitor-*.service + sunshine-*/sunshine.conf."""
        discovered: list[MonitorProfile] = []
        if not self.systemd_dir.exists():
            return discovered

        wants_dir = self.systemd_dir / "graphical-session.target.wants"
        vm_files = sorted(self.systemd_dir.glob("virtual-monitor-*.service"))

        for idx, vm_file in enumerate(vm_files):
            match = re.match(r"^virtual-monitor-(.+)\.service$", vm_file.name)
            if not match:
                continue
            mon_id = match.group(1)
            vm_info = _parse_krfb_exec(vm_file.read_text(encoding="utf-8", errors="replace"))

            res_raw = vm_info.get("resolution", "1920x1080")
            try:
                w_str, h_str = res_raw.lower().split("x", 1)
                width, height = int(w_str), int(h_str)
            except ValueError:
                width, height = 1920, 1080

            try:
                scale = float(vm_info.get("scale", "1"))
            except ValueError:
                scale = 1.0

            try:
                vnc_port = int(vm_info.get("port", str(VNC_DEFAULT_PORT + idx)))
            except ValueError:
                vnc_port = VNC_DEFAULT_PORT + idx

            virtual_name = vm_info.get("name") or make_virtual_name(mon_id)
            vnc_password = vm_info.get("password") or generate_password()

            sunshine_dir = self.user_config_root / f"sunshine-{mon_id}"
            conf = _parse_kv_file(sunshine_dir / "sunshine.conf")

            try:
                sunshine_port = int(conf.get("port", str(SUNSHINE_DEFAULT_PORT + idx * 100)))
            except ValueError:
                sunshine_port = SUNSHINE_DEFAULT_PORT + idx * 100

            legacy_h264 = conf.get("hevc_mode") == "1" or conf.get("av1_mode") == "1"

            app_name = ""
            apps_path = sunshine_dir / "apps.json"
            if apps_path.exists():
                try:
                    apps_data = json.loads(apps_path.read_text(encoding="utf-8"))
                    if apps_data.get("apps"):
                        app_name = str(apps_data["apps"][0].get("name", ""))
                except (ValueError, KeyError, TypeError):
                    pass

            raw_name = conf.get("sunshine_name", "")
            display_name = (
                raw_name.removeprefix("Sunshine-").removeprefix("Fedora-").strip()
            )
            if not display_name:
                display_name = virtual_name

            autostart = (wants_dir / vm_file.name).exists() or (
                wants_dir / f"sunshine-{mon_id}.service"
            ).exists()

            discovered.append(
                MonitorProfile(
                    id=mon_id,
                    name=display_name,
                    virtual_name=virtual_name,
                    width=width,
                    height=height,
                    scale=scale,
                    sunshine_port=sunshine_port,
                    vnc_port=vnc_port,
                    vnc_password=vnc_password,
                    legacy_h264_only=legacy_h264,
                    autostart=autostart,
                    app_name=app_name or f"Monitor {display_name}",
                )
            )

        return discovered
