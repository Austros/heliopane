from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time

from .models import MonitorProfile, MonitorStatus

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")

PCI_VENDOR_NVIDIA = "0x10de"
PCI_VENDOR_INTEL = "0x8086"
PCI_VENDOR_AMD = "0x1002"

CommandRunner = Callable[[list[str]], subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class GpuEncoderConfig:
    """Resolved hardware/software encoder configuration for Sunshine."""

    vendor: str  # "nvidia", "intel", "amd", "unknown"
    encoder: str  # "nvenc", "vaapi", "software"
    adapter_name: str | None = None
    use_intel_ihd: bool = False


def _default_run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if not env.get("XDG_RUNTIME_DIR"):
        env["XDG_RUNTIME_DIR"] = f"/run/user/{os.getuid()}"
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


class SystemdSunshineBackend:
    """Manages krfb-virtualmonitor + Sunshine config files and systemd user units."""

    def __init__(
        self,
        user_config_root: Path | None = None,
        systemd_dir: Path | None = None,
        applications_dir: Path | None = None,
        autostart_dir: Path | None = None,
        sunshine_apprun: Path | None = None,
        sunshine_bin: Path | None = None,
        run_cmd: CommandRunner | None = None,
        drm_sysfs_dir: Path | None = None,
        nvidia_ctl_path: Path | None = None,
        ihd_driver_path: Path | None = None,
    ) -> None:
        home = Path.home()
        self.user_config_root = user_config_root or (home / ".config")
        self.systemd_dir = systemd_dir or (self.user_config_root / "systemd" / "user")
        self.applications_dir = applications_dir or (home / ".local" / "share" / "applications")
        self.autostart_dir = autostart_dir or (self.user_config_root / "autostart")
        self.drm_sysfs_dir = drm_sysfs_dir or Path("/sys/class/drm")
        self.nvidia_ctl_path = nvidia_ctl_path or Path("/dev/nvidiactl")
        self.ihd_driver_path = ihd_driver_path or Path("/usr/lib64/dri/iHD_drv_video.so")

        default_apprun = home / ".local" / "share" / "sunshine" / "squashfs-root" / "AppRun"
        default_appimage_bin = (
            home / ".local" / "share" / "sunshine" / "squashfs-root" / "usr" / "bin" / "sunshine"
        )
        system_sunshine = shutil.which("sunshine")
        if sunshine_apprun is not None:
            self.sunshine_apprun = sunshine_apprun
        elif default_apprun.exists():
            self.sunshine_apprun = default_apprun
        elif system_sunshine:
            self.sunshine_apprun = Path(system_sunshine)
        else:
            self.sunshine_apprun = default_apprun

        if sunshine_bin is not None:
            self.sunshine_bin = sunshine_bin
        elif default_appimage_bin.exists():
            self.sunshine_bin = default_appimage_bin
        elif system_sunshine:
            self.sunshine_bin = Path(system_sunshine).resolve()
        else:
            self.sunshine_bin = default_appimage_bin

        self.run_cmd: CommandRunner = run_cmd or _default_run_cmd

    # --- GPU & encoder detection ---

    def _scan_drm_render_nodes(self) -> list[tuple[str, str]]:
        """Return sorted [(render_node_name, pci_vendor_hex)] from DRM sysfs."""
        nodes: list[tuple[str, str]] = []
        if not self.drm_sysfs_dir.exists():
            return nodes
        for entry in sorted(self.drm_sysfs_dir.glob("renderD*")):
            vendor_file = entry / "device" / "vendor"
            if not vendor_file.exists():
                continue
            try:
                vendor = vendor_file.read_text(encoding="utf-8").strip().lower()
            except OSError:
                continue
            nodes.append((entry.name, vendor))
        return nodes

    def resolve_gpu_encoder(self, requested: str = "auto") -> GpuEncoderConfig:
        """Detect host GPU and resolve the optimal Sunshine encoder & VA-API settings."""
        req = (requested or "auto").strip().lower()
        nodes = self._scan_drm_render_nodes()
        intel_node = next((n for n, v in nodes if v == PCI_VENDOR_INTEL), None)
        amd_node = next((n for n, v in nodes if v == PCI_VENDOR_AMD), None)
        has_nvidia = self.nvidia_ctl_path.exists() or any(
            v == PCI_VENDOR_NVIDIA for _, v in nodes
        )
        has_ihd = self.ihd_driver_path.exists()

        if req == "nvenc":
            return GpuEncoderConfig(vendor="nvidia", encoder="nvenc")

        if req == "software":
            return GpuEncoderConfig(vendor="cpu", encoder="software")

        if req == "vaapi":
            if intel_node:
                return GpuEncoderConfig(
                    vendor="intel",
                    encoder="vaapi",
                    adapter_name=f"/dev/dri/{intel_node}",
                    use_intel_ihd=has_ihd,
                )
            if amd_node:
                return GpuEncoderConfig(
                    vendor="amd",
                    encoder="vaapi",
                    adapter_name=f"/dev/dri/{amd_node}",
                    use_intel_ihd=False,
                )
            return GpuEncoderConfig(
                vendor="unknown",
                encoder="vaapi",
                adapter_name="/dev/dri/renderD128",
                use_intel_ihd=False,
            )

        # Auto-detection order: NVIDIA NVENC -> Intel VA-API -> AMD VA-API -> Software
        if has_nvidia and self.nvidia_ctl_path.exists():
            return GpuEncoderConfig(vendor="nvidia", encoder="nvenc")
        if intel_node:
            return GpuEncoderConfig(
                vendor="intel",
                encoder="vaapi",
                adapter_name=f"/dev/dri/{intel_node}",
                use_intel_ihd=has_ihd,
            )
        if amd_node:
            return GpuEncoderConfig(
                vendor="amd",
                encoder="vaapi",
                adapter_name=f"/dev/dri/{amd_node}",
                use_intel_ihd=False,
            )
        return GpuEncoderConfig(vendor="unknown", encoder="software")

    # --- Rendering helpers ---

    def render_sunshine_conf(self, profile: MonitorProfile) -> str:
        cfg_dir = profile.config_dir(self.user_config_root)
        gpu = self.resolve_gpu_encoder(profile.encoder)
        lines = [
            f"sunshine_name = {profile.sunshine_name}",
            f"port = {profile.sunshine_port}",
            "address_family = both",
            "capture = kwin",
            f"encoder = {gpu.encoder}",
            f"output_name = {profile.output_name}",
        ]
        if profile.legacy_h264_only:
            lines.extend(["hevc_mode = 1", "av1_mode = 1"])
        lines.extend(
            [
                f"file_state = {cfg_dir / 'sunshine_state.json'}",
                f"credentials_file = {cfg_dir / 'credentials.json'}",
                f"file_apps = {cfg_dir / 'apps.json'}",
                f"log_path = {cfg_dir / 'sunshine.log'}",
                "min_log_level = info",
            ]
        )
        if gpu.adapter_name:
            lines.append(f"adapter_name = {gpu.adapter_name}")
        return "\n".join(lines) + "\n"

    def render_apps_json(self, profile: MonitorProfile) -> str:
        payload = {
            "env": {
                "PATH": "$(PATH):$(HOME)/.local/bin",
            },
            "apps": [
                {
                    "name": profile.app_name or f"Monitor {profile.name}",
                    "image-path": "desktop.png",
                }
            ],
        }
        return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

    def render_vm_unit(self, profile: MonitorProfile) -> str:
        scale_str = f"{profile.scale:g}"
        return (
            "[Unit]\n"
            f"Description=Virtual Monitor for {profile.name} ({profile.resolution_str})\n"
            "PartOf=graphical-session.target\n"
            "After=graphical-session.target\n\n"
            "[Service]\n"
            "Type=simple\n"
            "Environment=QT_QPA_PLATFORM=wayland\n"
            f"ExecStart=/usr/bin/krfb-virtualmonitor --name {profile.virtual_name} "
            f"--resolution {profile.resolution_str} --scale {scale_str} "
            f"--port {profile.vnc_port} --password {profile.vnc_password}\n"
            "Restart=on-failure\n"
            "RestartSec=3\n\n"
            "[Install]\n"
            "WantedBy=graphical-session.target\n"
        )

    def render_sunshine_unit(self, profile: MonitorProfile) -> str:
        cfg_file = profile.config_dir(self.user_config_root) / "sunshine.conf"
        gpu = self.resolve_gpu_encoder(profile.encoder)
        vaapi_env = ""
        if gpu.use_intel_ihd:
            vaapi_env = (
                "Environment=LIBVA_DRIVERS_PATH=/usr/lib64/dri\n"
                "Environment=LIBVA_DRIVER_NAME=iHD\n"
            )
        return (
            "[Unit]\n"
            f"Description=Sunshine Server for {profile.name} ({profile.output_name}, port {profile.sunshine_port})\n"
            "PartOf=graphical-session.target\n"
            f"After=graphical-session.target {profile.vm_service_name}\n"
            f"Wants={profile.vm_service_name}\n\n"
            "[Service]\n"
            "Type=simple\n"
            f"{vaapi_env}"
            "ExecStartPre=/usr/bin/sleep 1\n"
            f"ExecStart={self.sunshine_apprun} {cfg_file}\n"
            "Restart=on-failure\n"
            "RestartSec=5\n\n"
            "[Install]\n"
            "WantedBy=graphical-session.target\n"
        )

    def ensure_kwin_permission_desktop(self) -> None:
        self.applications_dir.mkdir(parents=True, exist_ok=True)
        desktop_path = self.applications_dir / "sunshine-kwin-permission.desktop"
        content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Sunshine KWin Permission\n"
            "Comment=Allows Sunshine native KWin screencast capture\n"
            f"Exec={self.sunshine_bin}\n"
            "NoDisplay=true\n"
            "X-KDE-Wayland-Interfaces=zkde_screencast_unstable_v1,org_kde_kwin_fake_input\n"
        )
        if not desktop_path.exists() or desktop_path.read_text(encoding="utf-8") != content:
            desktop_path.write_text(content, encoding="utf-8")

    # --- File & lifecycle operations ---

    def _systemctl(self, *args: str) -> subprocess.CompletedProcess[str]:
        return self.run_cmd(["systemctl", "--user", *args])

    def apply_profile(
        self,
        profile: MonitorProfile,
        restart_if_running: bool = True,
        start_now: bool = False,
    ) -> None:
        """Write config/units without deleting credentials/state, reload systemd, sync autostart."""
        was_active = self.get_status(profile).is_any_active

        self.ensure_kwin_permission_desktop()
        cfg_dir = profile.config_dir(self.user_config_root)
        cfg_dir.mkdir(parents=True, exist_ok=True)
        self.systemd_dir.mkdir(parents=True, exist_ok=True)

        (cfg_dir / "sunshine.conf").write_text(
            self.render_sunshine_conf(profile), encoding="utf-8"
        )
        (cfg_dir / "apps.json").write_text(
            self.render_apps_json(profile), encoding="utf-8"
        )
        (self.systemd_dir / profile.vm_service_name).write_text(
            self.render_vm_unit(profile), encoding="utf-8"
        )
        (self.systemd_dir / profile.sunshine_service_name).write_text(
            self.render_sunshine_unit(profile), encoding="utf-8"
        )

        self._systemctl("daemon-reload")
        self.set_autostart(profile, profile.autostart)

        if start_now:
            self.start_monitor(profile)
        elif restart_if_running and was_active:
            self.restart_monitor(profile)

    def delete_profile(self, profile: MonitorProfile) -> None:
        self._systemctl("stop", profile.sunshine_service_name, profile.vm_service_name)
        self._systemctl("disable", profile.sunshine_service_name, profile.vm_service_name)

        for unit_name in (profile.sunshine_service_name, profile.vm_service_name):
            unit_path = self.systemd_dir / unit_name
            if unit_path.exists():
                unit_path.unlink()

        cfg_dir = profile.config_dir(self.user_config_root)
        if cfg_dir.exists():
            shutil.rmtree(cfg_dir, ignore_errors=True)

        self._systemctl("daemon-reload")

    def start_monitor(self, profile: MonitorProfile) -> subprocess.CompletedProcess[str]:
        return self._systemctl("start", profile.vm_service_name, profile.sunshine_service_name)

    def stop_monitor(self, profile: MonitorProfile) -> subprocess.CompletedProcess[str]:
        return self._systemctl("stop", profile.sunshine_service_name, profile.vm_service_name)

    def restart_monitor(self, profile: MonitorProfile) -> subprocess.CompletedProcess[str]:
        self._systemctl("restart", profile.vm_service_name)
        return self._systemctl("restart", profile.sunshine_service_name)

    def start_all(self, profiles: list[MonitorProfile]) -> None:
        if not profiles:
            return
        units = [p.vm_service_name for p in profiles] + [
            p.sunshine_service_name for p in profiles
        ]
        self._systemctl("start", *units)

    def stop_all(self, profiles: list[MonitorProfile]) -> None:
        if not profiles:
            return
        units = [p.sunshine_service_name for p in profiles] + [
            p.vm_service_name for p in profiles
        ]
        self._systemctl("stop", *units)

    def restart_all(self, profiles: list[MonitorProfile]) -> None:
        if not profiles:
            return
        vm_units = [p.vm_service_name for p in profiles]
        sun_units = [p.sunshine_service_name for p in profiles]
        self._systemctl("restart", *vm_units)
        self._systemctl("restart", *sun_units)

    def set_autostart(self, profile: MonitorProfile, enabled: bool) -> subprocess.CompletedProcess[str]:
        action = "enable" if enabled else "disable"
        return self._systemctl(action, profile.vm_service_name, profile.sunshine_service_name)

    def get_status(self, profile: MonitorProfile) -> MonitorStatus:
        return self.get_all_statuses([profile]).get(profile.id, MonitorStatus())

    def get_all_statuses(self, profiles: list[MonitorProfile]) -> dict[str, MonitorStatus]:
        if not profiles:
            return {}
        units: list[str] = []
        for p in profiles:
            units.append(p.vm_service_name)
            units.append(p.sunshine_service_name)

        active_res = self._systemctl("is-active", *units)
        enabled_res = self._systemctl("is-enabled", *units)

        active_lines = [ln.strip() for ln in active_res.stdout.splitlines() if ln.strip()]
        enabled_lines = [ln.strip() for ln in enabled_res.stdout.splitlines() if ln.strip()]

        statuses: dict[str, MonitorStatus] = {}
        for idx, p in enumerate(profiles):
            vm_i = idx * 2
            sun_i = idx * 2 + 1
            vm_state = active_lines[vm_i] if vm_i < len(active_lines) else "unknown"
            sun_state = active_lines[sun_i] if sun_i < len(active_lines) else "unknown"
            vm_en = (
                enabled_lines[vm_i] == "enabled" if vm_i < len(enabled_lines) else False
            )
            sun_en = (
                enabled_lines[sun_i] == "enabled"
                if sun_i < len(enabled_lines)
                else False
            )
            statuses[p.id] = MonitorStatus(
                vm_state=vm_state,
                sunshine_state=sun_state,
                vm_enabled=vm_en,
                sunshine_enabled=sun_en,
            )
        return statuses

    def reset_web_credentials(
        self, profile: MonitorProfile, reset_pairings: bool = False
    ) -> None:
        cfg_dir = profile.config_dir(self.user_config_root)
        cred_file = cfg_dir / "credentials.json"
        if cred_file.exists():
            cred_file.unlink()
        if reset_pairings:
            state_file = cfg_dir / "sunshine_state.json"
            if state_file.exists():
                state_file.unlink()
        if self.get_status(profile).sunshine_state == "active":
            self._systemctl("restart", profile.sunshine_service_name)

    def read_logs(self, profile: MonitorProfile, tail_lines: int = 150) -> tuple[str, str]:
        log_file = profile.config_dir(self.user_config_root) / "sunshine.log"
        if log_file.exists():
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            sunshine_log = "\n".join(lines[-tail_lines:])
        else:
            sunshine_log = "(No existe todavía sunshine.log para este monitor)"

        vm_res = self.run_cmd(
            [
                "journalctl",
                "--user",
                "-u",
                profile.vm_service_name,
                "-n",
                str(tail_lines),
                "--no-pager",
            ]
        )
        vm_log = (vm_res.stdout or vm_res.stderr or "(Sin entradas en journalctl)").strip()
        return sunshine_log, vm_log

    def get_local_ips(self) -> list[str]:
        res = self.run_cmd(["ip", "-4", "-o", "addr", "show", "scope", "global"])
        ips: list[str] = []
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                m = re.search(r"inet\s+(\d+\.\d+\.\d+\.\d+)/", line)
                if m:
                    ip = m.group(1)
                    if ip not in ips:
                        ips.append(ip)
        if not ips:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.connect(("8.8.8.8", 80))
                    ips.append(s.getsockname()[0])
            except OSError:
                ips.append("127.0.0.1")
        return ips

    def get_hostname_local(self) -> str:
        host = socket.gethostname().split(".")[0] or "localhost"
        return f"{host}.local"

    def parse_kscreen_outputs(self, raw_text: str) -> dict[str, tuple[int, int]]:
        """Parse `kscreen-doctor -o` output into {output_name: (logical_width, logical_height)}."""
        clean = ANSI_ESCAPE_RE.sub("", raw_text)
        outputs: dict[str, tuple[int, int]] = {}
        current_name: str | None = None
        for line in clean.splitlines():
            m_out = re.match(r"^\s*Output:\s+\d+\s+(\S+)", line)
            if m_out:
                current_name = m_out.group(1)
                continue
            if current_name is not None:
                m_geom = re.search(r"Geometry:\s+-?\d+,-?\d+\s+(\d+)x(\d+)", line)
                if m_geom:
                    outputs[current_name] = (int(m_geom.group(1)), int(m_geom.group(2)))
        return outputs

    def compute_layout_positions(
        self,
        connected_outputs: dict[str, tuple[int, int]],
        profiles: list[MonitorProfile],
    ) -> dict[str, tuple[int, int]]:
        """Compute non-overlapping (x, y) positions for primary display and active virtual monitors."""
        primary_name: str | None = None
        for name in connected_outputs:
            if not name.startswith("Virtual-"):
                primary_name = name
                break
        if primary_name is None:
            return {}

        primary_w, primary_h = connected_outputs[primary_name]

        left_items: list[tuple[str, int, int]] = []
        right_items: list[tuple[str, int, int]] = []
        top_items: list[tuple[str, int, int]] = []
        bottom_items: list[tuple[str, int, int]] = []

        for p in profiles:
            if p.output_name not in connected_outputs or p.position == "auto":
                continue
            w, h = connected_outputs[p.output_name]
            if p.position == "left":
                left_items.append((p.output_name, w, h))
            elif p.position == "right":
                right_items.append((p.output_name, w, h))
            elif p.position == "top":
                top_items.append((p.output_name, w, h))
            elif p.position == "bottom":
                bottom_items.append((p.output_name, w, h))

        if not (left_items or right_items or top_items or bottom_items):
            return {}

        total_left_w = sum(w for _, w, _ in left_items)
        total_top_h = sum(h for _, _, h in top_items)
        max_side_h = max([primary_h] + [h for _, _, h in left_items + right_items])

        primary_x = total_left_w
        primary_y = total_top_h + max(0, (max_side_h - primary_h) // 2) if not top_items else total_top_h

        positions: dict[str, tuple[int, int]] = {primary_name: (primary_x, primary_y)}

        cur_x = 0
        for name, w, h in left_items:
            y = primary_y + (primary_h - h) // 2
            positions[name] = (cur_x, max(0, y))
            cur_x += w

        cur_x = primary_x + primary_w
        for name, w, h in right_items:
            y = primary_y + (primary_h - h) // 2
            positions[name] = (cur_x, max(0, y))
            cur_x += w

        cur_y = 0
        for name, w, h in top_items:
            x = primary_x + (primary_w - w) // 2
            positions[name] = (max(0, x), cur_y)
            cur_y += h

        cur_y = primary_y + primary_h
        for name, w, h in bottom_items:
            x = primary_x + (primary_w - w) // 2
            positions[name] = (max(0, x), cur_y)
            cur_y += h

        # Normalize so minimum x and y are 0
        min_x = min(x for x, _ in positions.values())
        min_y = min(y for _, y in positions.values())
        if min_x != 0 or min_y != 0:
            positions = {k: (x - min_x, y - min_y) for k, (x, y) in positions.items()}

        return positions

    def apply_display_layout(
        self,
        profiles: list[MonitorProfile],
        wait_seconds: float = 0.0,
    ) -> dict[str, tuple[int, int]]:
        """Query kscreen-doctor and position all active configured virtual monitors."""
        expected = {
            p.output_name
            for p in profiles
            if p.position != "auto" and self.get_status(p).vm_state == "active"
        }
        deadline = time.monotonic() + max(0.0, wait_seconds)
        connected: dict[str, tuple[int, int]] = {}

        while True:
            res = self.run_cmd(["kscreen-doctor", "-o"])
            connected = self.parse_kscreen_outputs(res.stdout) if res.returncode == 0 else {}
            if not expected or expected.issubset(connected.keys()) or time.monotonic() >= deadline:
                break
            time.sleep(0.5)

        positions = self.compute_layout_positions(connected, profiles)
        if not positions:
            return {}

        args = [
            f"output.{name}.position.{x},{y}" for name, (x, y) in positions.items()
        ]
        self.run_cmd(["kscreen-doctor", *args])
        return positions

    def open_kde_display_settings(self) -> bool:
        try:
            subprocess.Popen(
                ["kcmshell6", "kcm_kscreen"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return True
        except OSError:
            return False

    def set_app_autostart(self, enabled: bool, exec_path: str) -> None:
        desktop_file = self.autostart_dir / "heliopane.desktop"
        legacy_file = self.autostart_dir / "tablet-monitors-manager.desktop"
        if legacy_file.exists():
            legacy_file.unlink()
        if enabled:
            self.autostart_dir.mkdir(parents=True, exist_ok=True)
            desktop_file.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=HelioPane\n"
                "Comment=Gestor de monitores virtuales y servidor Sunshine para clientes Moonlight\n"
                f"Exec={exec_path} --minimized\n"
                "Icon=video-display\n"
                "Terminal=false\n"
                "X-GNOME-Autostart-enabled=true\n",
                encoding="utf-8",
            )
        else:
            if desktop_file.exists():
                desktop_file.unlink()
