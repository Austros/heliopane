from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from heliopane.models import (
    MonitorProfile,
    allocate_next_ports,
    make_virtual_name,
    slugify,
    validate_profile,
)
from heliopane.store import MonitorStore


class TestModelsAndStore(unittest.TestCase):
    def test_slugify_and_virtual_name(self) -> None:
        self.assertEqual(slugify("Cliente Secundario 4:3!"), "cliente-secundario-4-3")
        self.assertEqual(make_virtual_name("Cliente Auxiliar"), "ClienteAuxiliar")
        self.assertEqual(slugify("   "), "monitor")

    def test_allocate_next_ports_avoids_collisions(self) -> None:
        p1 = MonitorProfile(
            id="client1", name="Cliente 1", virtual_name="Client1", sunshine_port=47989, vnc_port=5911
        )
        p2 = MonitorProfile(
            id="client2", name="Cliente 2", virtual_name="Client2", sunshine_port=48089, vnc_port=5912
        )
        sun_port, vnc_port = allocate_next_ports([p1, p2])
        self.assertEqual(sun_port, 48189)
        self.assertEqual(vnc_port, 5913)

    def test_validate_profile_detects_conflicts(self) -> None:
        existing = [
            MonitorProfile(
                id="client1",
                name="Cliente 1",
                virtual_name="Client1",
                width=2000,
                height=1200,
                sunshine_port=47989,
                vnc_port=5911,
            )
        ]
        bad = MonitorProfile(
            id="client2",
            name="Otro cliente",
            virtual_name="client1",
            width=500,
            height=1000,
            sunshine_port=48000,
            vnc_port=5911,
        )
        errors = validate_profile(bad, existing)
        self.assertTrue(any("ancho" in e.lower() for e in errors))
        self.assertTrue(any("salida virtual" in e.lower() for e in errors))
        self.assertTrue(any("colisiona" in e.lower() for e in errors))
        self.assertTrue(any("puerto interno" in e.lower() for e in errors))

        self.assertEqual(validate_profile(existing[0], existing, editing_id="client1"), [])

    def test_bootstrap_imports_existing_systemd_and_sunshine_configs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            systemd_dir = root / "systemd" / "user"
            wants_dir = systemd_dir / "graphical-session.target.wants"
            wants_dir.mkdir(parents=True)

            (systemd_dir / "virtual-monitor-client1.service").write_text(
                "[Service]\n"
                "ExecStart=/usr/bin/krfb-virtualmonitor --name Client1 --resolution 2000x1200 --scale 1 --port 5911 --password secret123\n",
                encoding="utf-8",
            )
            (wants_dir / "virtual-monitor-client1.service").symlink_to(
                systemd_dir / "virtual-monitor-client1.service"
            )

            s1_dir = root / "sunshine-client1"
            s1_dir.mkdir()
            (s1_dir / "sunshine.conf").write_text(
                "sunshine_name = Sunshine-Client1\nport = 47989\noutput_name = Virtual-Client1\n",
                encoding="utf-8",
            )
            (s1_dir / "apps.json").write_text(
                '{"apps": [{"name": "Monitor Cliente 1"}]}', encoding="utf-8"
            )

            (systemd_dir / "virtual-monitor-client2.service").write_text(
                "[Service]\n"
                "ExecStart=/usr/bin/krfb-virtualmonitor --name Client2 --resolution 1280x960 --scale 1 --port 5912 --password secret456\n",
                encoding="utf-8",
            )
            s2_dir = root / "sunshine-client2"
            s2_dir.mkdir()
            (s2_dir / "sunshine.conf").write_text(
                "sunshine_name = Sunshine-LegacyClient\nport = 48089\nhevc_mode = 1\nav1_mode = 1\n",
                encoding="utf-8",
            )

            store = MonitorStore(
                store_dir=root / "heliopane",
                systemd_dir=systemd_dir,
                user_config_root=root,
            )
            loaded = store.load()
            self.assertEqual(len(loaded), 2)
            self.assertEqual(loaded[0].id, "client1")
            self.assertEqual(loaded[0].width, 2000)
            self.assertEqual(loaded[0].vnc_password, "secret123")
            self.assertTrue(loaded[0].autostart)
            self.assertFalse(loaded[0].legacy_h264_only)

            self.assertEqual(loaded[1].id, "client2")
            self.assertEqual(loaded[1].sunshine_port, 48089)
            self.assertTrue(loaded[1].legacy_h264_only)
            self.assertFalse(loaded[1].autostart)
            self.assertTrue(store.store_file.exists())

            store2 = MonitorStore(
                store_dir=root / "heliopane",
                systemd_dir=systemd_dir,
                user_config_root=root,
            )
            reloaded = store2.load()
            self.assertEqual([p.id for p in reloaded], ["client1", "client2"])

    def test_migrates_legacy_store_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy_dir = root / "tablet-monitors-manager"
            legacy_dir.mkdir(parents=True)
            (legacy_dir / "monitors.json").write_text(
                json.dumps(
                    {
                        "version": 1,
                        "settings": {"minimize_to_tray": False, "app_autostart": True},
                        "monitors": [
                            {
                                "id": "client1",
                                "name": "Cliente Migrado",
                                "virtual_name": "Client1",
                                "width": 1920,
                                "height": 1080,
                                "position": "left",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            store = MonitorStore(user_config_root=root)
            loaded = store.load()
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].name, "Cliente Migrado")
            self.assertEqual(loaded[0].position, "left")
            self.assertFalse(store.settings.minimize_to_tray)
            self.assertTrue((root / "heliopane" / "monitors.json").exists())


if __name__ == "__main__":
    unittest.main()
