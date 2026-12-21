from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile
import unittest

from tablet_monitors.models import MonitorProfile
from tablet_monitors.systemd_backend import SystemdSunshineBackend


class FakeRunner:
    def __init__(self, active_map: dict[str, str] | None = None, enabled_map: dict[str, str] | None = None) -> None:
        self.calls: list[list[str]] = []
        self.active_map = active_map or {}
        self.enabled_map = enabled_map or {}

    def __call__(self, cmd: list[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(cmd)
        if cmd[:3] == ["systemctl", "--user", "is-active"]:
            units = cmd[3:]
            out = "\n".join(self.active_map.get(u, "inactive") for u in units) + "\n"
            return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
        if cmd[:3] == ["systemctl", "--user", "is-enabled"]:
            units = cmd[3:]
            out = "\n".join(self.enabled_map.get(u, "disabled") for u in units) + "\n"
            return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
        if cmd[:2] == ["ip", "-4"]:
            return subprocess.CompletedProcess(
                cmd, 0, stdout="2: wlan0    inet 192.168.1.50/24 brd 192.168.1.255 scope global wlan0\n", stderr=""
            )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")


class TestSystemdBackend(unittest.TestCase):
    def test_apply_preserves_credentials_and_renders_units(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = FakeRunner(
                active_map={
                    "virtual-monitor-mitab.service": "active",
                    "sunshine-mitab.service": "active",
                }
            )
            backend = SystemdSunshineBackend(
                user_config_root=root / "config",
                systemd_dir=root / "config" / "systemd" / "user",
                applications_dir=root / "applications",
                autostart_dir=root / "config" / "autostart",
                sunshine_apprun=Path("/opt/sunshine/AppRun"),
                sunshine_bin=Path("/opt/sunshine/usr/bin/sunshine"),
                run_cmd=runner,
            )
            profile = MonitorProfile(
                id="mitab",
                name="miTab New York",
                virtual_name="MiTab",
                width=1280,
                height=960,
                scale=1.0,
                sunshine_port=48089,
                vnc_port=5912,
                vnc_password="pass1234567890123456",
                legacy_h264_only=True,
                autostart=True,
            )

            # Seed existing credentials & state before editing
            cfg_dir = profile.config_dir(root / "config")
            cfg_dir.mkdir(parents=True)
            (cfg_dir / "credentials.json").write_text('{"user":"keepme"}', encoding="utf-8")
            (cfg_dir / "sunshine_state.json").write_text('{"paired":true}', encoding="utf-8")

            backend.apply_profile(profile, restart_if_running=True)

            # Credentials & pairings must be untouched
            self.assertEqual((cfg_dir / "credentials.json").read_text(encoding="utf-8"), '{"user":"keepme"}')
            self.assertEqual((cfg_dir / "sunshine_state.json").read_text(encoding="utf-8"), '{"paired":true}')

            conf = (cfg_dir / "sunshine.conf").read_text(encoding="utf-8")
            self.assertIn("port = 48089", conf)
            self.assertIn("output_name = Virtual-MiTab", conf)
            self.assertIn("hevc_mode = 1", conf)
            self.assertIn("av1_mode = 1", conf)

            vm_unit = (root / "config" / "systemd" / "user" / "virtual-monitor-mitab.service").read_text(
                encoding="utf-8"
            )
            self.assertIn("--resolution 1280x960", vm_unit)
            self.assertIn("--port 5912", vm_unit)

            self.assertIn(["systemctl", "--user", "daemon-reload"], runner.calls)
            self.assertIn(
                ["systemctl", "--user", "enable", "virtual-monitor-mitab.service", "sunshine-mitab.service"],
                runner.calls,
            )
            self.assertIn(["systemctl", "--user", "restart", "sunshine-mitab.service"], runner.calls)

    def test_reset_credentials_and_delete_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = FakeRunner(
                active_map={"sunshine-t3.service": "active"},
            )
            backend = SystemdSunshineBackend(
                user_config_root=root / "config",
                systemd_dir=root / "config" / "systemd" / "user",
                applications_dir=root / "applications",
                autostart_dir=root / "config" / "autostart",
                run_cmd=runner,
            )
            profile = MonitorProfile(
                id="t3", name="T3", virtual_name="T3", sunshine_port=48189, vnc_port=5913
            )
            backend.apply_profile(profile, restart_if_running=False)

            cfg_dir = profile.config_dir(root / "config")
            (cfg_dir / "credentials.json").write_text("{}", encoding="utf-8")
            (cfg_dir / "sunshine_state.json").write_text("{}", encoding="utf-8")

            backend.reset_web_credentials(profile, reset_pairings=False)
            self.assertFalse((cfg_dir / "credentials.json").exists())
            self.assertTrue((cfg_dir / "sunshine_state.json").exists())

            backend.delete_profile(profile)
            self.assertFalse(cfg_dir.exists())
            self.assertFalse((root / "config" / "systemd" / "user" / "sunshine-t3.service").exists())
            self.assertFalse((root / "config" / "systemd" / "user" / "virtual-monitor-t3.service").exists())

    def test_local_ip_and_app_autostart(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = FakeRunner()
            backend = SystemdSunshineBackend(
                autostart_dir=root / "autostart",
                run_cmd=runner,
            )
            self.assertEqual(backend.get_local_ips(), ["192.168.1.50"])
            backend.set_app_autostart(True, "/usr/local/bin/tablet-monitors-manager")
            desktop = root / "autostart" / "tablet-monitors-manager.desktop"
            self.assertTrue(desktop.exists())
            self.assertIn("--minimized", desktop.read_text(encoding="utf-8"))
            backend.set_app_autostart(False, "/usr/local/bin/tablet-monitors-manager")
            self.assertFalse(desktop.exists())

    def test_layout_computation_left_center_right(self) -> None:
        backend = SystemdSunshineBackend(run_cmd=FakeRunner())
        raw = (
            "\x1b[01;32mOutput: \x1b[0;0m1 Virtual-Tablet2 uuid\n"
            "\tGeometry: 1600,0 2048x1536\n"
            "\x1b[01;32mOutput: \x1b[0;0m2 Virtual-Lenovo uuid\n"
            "\tGeometry: 1600,0 2000x1200\n"
            "\x1b[01;32mOutput: \x1b[0;0m3 eDP-1 uuid\n"
            "\tGeometry: 0,0 1600x1067\n"
        )
        connected = backend.parse_kscreen_outputs(raw)
        self.assertEqual(
            connected,
            {
                "Virtual-Tablet2": (2048, 1536),
                "Virtual-Lenovo": (2000, 1200),
                "eDP-1": (1600, 1067),
            },
        )
        p_left = MonitorProfile(
            id="tablet1", name="Lenovo", virtual_name="Lenovo", width=2000, height=1200, position="left"
        )
        p_right = MonitorProfile(
            id="tablet2", name="miTab", virtual_name="Tablet2", width=2048, height=1536, position="right"
        )
        positions = backend.compute_layout_positions(connected, [p_left, p_right])
        self.assertEqual(positions["Virtual-Lenovo"][0], 0)
        self.assertEqual(positions["eDP-1"][0], 2000)
        self.assertEqual(positions["Virtual-Tablet2"][0], 3600)
        # Ensure non-negative normalized coordinates
        self.assertTrue(all(x >= 0 and y >= 0 for x, y in positions.values()))


if __name__ == "__main__":
    unittest.main()
