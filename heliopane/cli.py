"""Dynamic CLI for managing all registered virtual monitors and Sunshine services."""
from __future__ import annotations

import sys

from .store import MonitorStore
from .systemd_backend import SystemdSunshineBackend


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    action = args[0] if args else "status"
    wait_flag = "--wait" in args[1:]

    store = MonitorStore()
    profiles = store.load()
    backend = SystemdSunshineBackend()

    if not profiles:
        print(
            "No hay monitores configurados. Abre 'heliopane' para añadir uno."
        )
        return 0

    if action == "start":
        backend.start_all(profiles)
        backend.apply_display_layout(profiles, wait_seconds=5.0)
        print(f"Iniciados y alineados {len(profiles)} monitor(es) virtual(es) y Sunshine.")
    elif action == "stop":
        backend.stop_all(profiles)
        print(f"Detenidos {len(profiles)} monitor(es) virtual(es) y Sunshine.")
    elif action == "restart":
        backend.restart_all(profiles)
        backend.apply_display_layout(profiles, wait_seconds=5.0)
        print(f"Reiniciados y alineados {len(profiles)} monitor(es).")
    elif action == "layout":
        positions = backend.apply_display_layout(
            profiles, wait_seconds=10.0 if wait_flag else 0.0
        )
        if positions:
            for name, (x, y) in positions.items():
                print(f"{name}: {x},{y}")
        else:
            print("No hay monitores virtuales activos para alinear.")
    elif action == "enable":
        for p in profiles:
            p.autostart = True
            backend.set_autostart(p, True)
        store.save()
        backend.start_all(profiles)
        backend.apply_display_layout(profiles, wait_seconds=5.0)
        print("Activados al inicio de sesión, iniciados y alineados.")
    elif action == "disable":
        for p in profiles:
            p.autostart = False
            backend.set_autostart(p, False)
        store.save()
        backend.stop_all(profiles)
        print("Desactivados al inicio de sesión y detenidos.")
    elif action == "status":
        statuses = backend.get_all_statuses(profiles)
        ips = backend.get_local_ips()
        ip = ips[0] if ips else "127.0.0.1"
        host_local = backend.get_hostname_local()
        gpu = backend.resolve_gpu_encoder("auto")
        print(
            f"Servidor mDNS: {host_local} (IP actual: {ip}) | "
            f"GPU/Encoder: {gpu.vendor} → {gpu.encoder}"
        )
        for p in profiles:
            st = statuses[p.id]
            auto = "autostart:ON" if st.is_enabled else "autostart:OFF"
            eff_gpu = backend.resolve_gpu_encoder(p.encoder)
            print(
                f"• {p.name} ({p.output_name}, {p.resolution_str}, pos={p.position}, enc={eff_gpu.encoder}) — "
                f"{st.summary_label} [vm={st.vm_state}, sunshine={st.sunshine_state}, {auto}] — "
                f"Moonlight: {p.moonlight_address(ip)} | Web: {p.web_ui_url}"
            )
    else:
        print("Uso: heliopane-ctl {start|stop|restart|layout|enable|disable|status}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
