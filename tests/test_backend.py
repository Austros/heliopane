from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile
import unittest

from heliopane.models import MonitorProfile
from heliopane.systemd_backend import SystemdSunshineBackend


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
                    "virtual-monitor-client2.service": "active",
                    "sunshine-client2.service": "active",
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
                id="client2",
                name="Cliente 4:3",
                virtual_name="Client2",
                width=1280,
                height=960,
                scale=1.0,
                sunshine_port=48089,
                vnc_port=5912,
                vnc_password="pass1234567890123456",
                legacy_h264_only=True,
                autostart=True,
            )

            cfg_dir = profile.config_dir(root / "config")
            cfg_dir.mkdir(parents=True)
            (cfg_dir / "credentials.json").write_text('{"user":"keepme"}', encoding="utf-8")
            (cfg_dir / "sunshine_state.json").write_text('{"paired":true}', encoding="utf-8")

            backend.apply_profile(profile, restart_if_running=True)

            self.assertEqual((cfg_dir / "credentials.json").read_text(encoding="utf-8"), '{"user":"keepme"}')
            self.assertEqual((cfg_dir / "sunshine_state.json").read_text(encoding="utf-8"), '{"paired":true}')

            conf = (cfg_dir / "sunshine.conf").read_text(encoding="utf-8")
            self.assertIn("port = 48089", conf)
            self.assertIn("address_family = both", conf)
            self.assertIn("output_name = Virtual-Client2", conf)
            self.assertIn("hevc_mode = 1", conf)
            self.assertIn("av1_mode = 1", conf)

            vm_unit = (root / "config" / "systemd" / "user" / "virtual-monitor-client2.service").read_text(
                encoding="utf-8"
            )
            self.assertIn("--resolution 1280x960", vm_unit)
            self.assertIn("--port 5912", vm_unit)

            self.assertIn(["systemctl", "--user", "daemon-reload"], runner.calls)
            self.assertIn(
                ["systemctl", "--user", "enable", "virtual-monitor-client2.service", "sunshine-client2.service"],
                runner.calls,
            )
            self.assertIn(["systemctl", "--user", "restart", "sunshine-client2.service"], runner.calls)

    def test_reset_credentials_and_delete_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = FakeRunner(
                active_map={"sunshine-client3.service": "active"},
            )
            backend = SystemdSunshineBackend(
                user_config_root=root / "config",
                systemd_dir=root / "config" / "systemd" / "user",
                applications_dir=root / "applications",
                autostart_dir=root / "config" / "autostart",
                run_cmd=runner,
            )
            profile = MonitorProfile(
                id="client3", name="Cliente 3", virtual_name="Client3", sunshine_port=48189, vnc_port=5913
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
            self.assertFalse((root / "config" / "systemd" / "user" / "sunshine-client3.service").exists())
            self.assertFalse((root / "config" / "systemd" / "user" / "virtual-monitor-client3.service").exists())

    def test_local_ip_and_app_autostart(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = FakeRunner()
            backend = SystemdSunshineBackend(
                autostart_dir=root / "autostart",
                run_cmd=runner,
            )
            self.assertEqual(backend.get_local_ips(), ["192.168.1.50"])
            backend.set_app_autostart(True, "/usr/local/bin/heliopane")
            desktop = root / "autostart" / "heliopane.desktop"
            self.assertTrue(desktop.exists())
            self.assertIn("--minimized", desktop.read_text(encoding="utf-8"))
            backend.set_app_autostart(False, "/usr/local/bin/heliopane")
            self.assertFalse(desktop.exists())

    def test_layout_computation_left_center_right(self) -> None:
        backend = SystemdSunshineBackend(run_cmd=FakeRunner())
        raw = (
            "\x1b[01;32mOutput: \x1b[0;0m1 Virtual-Client2 uuid\n"
            "\tGeometry: 1600,0 2048x1536\n"
            "\x1b[01;32mOutput: \x1b[0;0m2 Virtual-Client1 uuid\n"
            "\tGeometry: 1600,0 2000x1200\n"
            "\x1b[01;32mOutput: \x1b[0;0m3 eDP-1 uuid\n"
            "\tGeometry: 0,0 1600x1067\n"
        )
        connected = backend.parse_kscreen_outputs(raw)
        self.assertEqual(
            connected,
            {
                "Virtual-Client2": (2048, 1536),
                "Virtual-Client1": (2000, 1200),
                "eDP-1": (1600, 1067),
            },
        )
        p_left = MonitorProfile(
            id="client1", name="Cliente Izquierdo", virtual_name="Client1", width=2000, height=1200, position="left"
        )
        p_right = MonitorProfile(
            id="client2", name="Cliente Derecho", virtual_name="Client2", width=2048, height=1536, position="right"
        )
        positions = backend.compute_layout_positions(connected, [p_left, p_right])
        self.assertEqual(positions["Virtual-Client1"][0], 0)
        self.assertEqual(positions["eDP-1"][0], 2000)
        self.assertEqual(positions["Virtual-Client2"][0], 3600)
        self.assertTrue(all(x >= 0 and y >= 0 for x, y in positions.values()))

    def test_gpu_auto_detection_nvidia_intel_amd_hybrid_and_software(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ihd = root / "iHD_drv_video.so"
            ihd.write_text("", encoding="utf-8")

            def make_drm(name: str, nodes: dict[str, str]) -> Path:
                drm = root / name
                for node, vendor in nodes.items():
                    dev = drm / node / "device"
                    dev.mkdir(parents=True)
                    (dev / "vendor").write_text(vendor + "\n", encoding="utf-8")
                return drm

            profile = MonitorProfile(id="t1", name="Test", virtual_name="Test")

            # 1. Pure NVIDIA (even when iHD_drv_video.so exists on system)
            nv_ctl = root / "nvidiactl"
            nv_ctl.write_text("", encoding="utf-8")
            be_nv = SystemdSunshineBackend(
                user_config_root=root / "cfg_nv",
                drm_sysfs_dir=make_drm("drm_nv", {"renderD128": "0x10de"}),
                nvidia_ctl_path=nv_ctl,
                ihd_driver_path=ihd,
                run_cmd=FakeRunner(),
            )
            conf_nv = be_nv.render_sunshine_conf(profile)
            unit_nv = be_nv.render_sunshine_unit(profile)
            self.assertIn("encoder = nvenc", conf_nv)
            self.assertNotIn("adapter_name =", conf_nv)
            self.assertNotIn("LIBVA_DRIVER_NAME=iHD", unit_nv)

            # 2. Intel iGPU
            no_nv = root / "missing_nvidiactl"
            be_intel = SystemdSunshineBackend(
                user_config_root=root / "cfg_intel",
                drm_sysfs_dir=make_drm("drm_intel", {"renderD128": "0x8086"}),
                nvidia_ctl_path=no_nv,
                ihd_driver_path=ihd,
                run_cmd=FakeRunner(),
            )
            conf_intel = be_intel.render_sunshine_conf(profile)
            unit_intel = be_intel.render_sunshine_unit(profile)
            self.assertIn("encoder = vaapi", conf_intel)
            self.assertIn("adapter_name = /dev/dri/renderD128", conf_intel)
            self.assertIn("LIBVA_DRIVER_NAME=iHD", unit_intel)

            # 3. AMD GPU (must NOT inject Intel iHD)
            be_amd = SystemdSunshineBackend(
                user_config_root=root / "cfg_amd",
                drm_sysfs_dir=make_drm("drm_amd", {"renderD128": "0x1002"}),
                nvidia_ctl_path=no_nv,
                ihd_driver_path=ihd,
                run_cmd=FakeRunner(),
            )
            conf_amd = be_amd.render_sunshine_conf(profile)
            unit_amd = be_amd.render_sunshine_unit(profile)
            self.assertIn("encoder = vaapi", conf_amd)
            self.assertIn("adapter_name = /dev/dri/renderD128", conf_amd)
            self.assertNotIn("LIBVA_DRIVER_NAME=iHD", unit_amd)

            # 4. Hybrid Intel + NVIDIA: auto -> nvenc; explicit vaapi -> Intel renderD128 + iHD
            be_hybrid = SystemdSunshineBackend(
                user_config_root=root / "cfg_hybrid",
                drm_sysfs_dir=make_drm(
                    "drm_hybrid", {"renderD128": "0x8086", "renderD129": "0x10de"}
                ),
                nvidia_ctl_path=nv_ctl,
                ihd_driver_path=ihd,
                run_cmd=FakeRunner(),
            )
            self.assertIn("encoder = nvenc", be_hybrid.render_sunshine_conf(profile))
            vaapi_override = MonitorProfile(
                id="t2", name="Test VAAPI", virtual_name="Test2", encoder="vaapi"
            )
            conf_hyb_vaapi = be_hybrid.render_sunshine_conf(vaapi_override)
            unit_hyb_vaapi = be_hybrid.render_sunshine_unit(vaapi_override)
            self.assertIn("encoder = vaapi", conf_hyb_vaapi)
            self.assertIn("adapter_name = /dev/dri/renderD128", conf_hyb_vaapi)
            self.assertIn("LIBVA_DRIVER_NAME=iHD", unit_hyb_vaapi)

            # 5. No GPU / VM -> software fallback
            be_sw = SystemdSunshineBackend(
                user_config_root=root / "cfg_sw",
                drm_sysfs_dir=root / "missing_drm",
                nvidia_ctl_path=no_nv,
                ihd_driver_path=ihd,
                run_cmd=FakeRunner(),
            )
            conf_sw = be_sw.render_sunshine_conf(profile)
            self.assertIn("encoder = software", conf_sw)
            self.assertNotIn("adapter_name =", conf_sw)


if __name__ == "__main__":
    unittest.main()
