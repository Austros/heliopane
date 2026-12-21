# Changelog

Todos los cambios relevantes de **HelioPane** se documentan en este archivo.

## [1.2.0] - 2026-12-21

### Cambiado
- Proyecto renombrado a **HelioPane** (`heliopane` GUI, `heliopane-ctl` CLI, paquete Python `heliopane`, servicio `heliopane-layout.service`).
- Migración automática transparente desde `~/.config/tablet-monitors-manager/monitors.json` a `~/.config/heliopane/monitors.json` conservando perfiles, posiciones y emparejamientos.

## [1.1.0] - 2026-12-21

### Cambiado
- Terminología generalizada en toda la interfaz gráfica, perfiles, documentación y pruebas a modelo **Servidor ↔ Cliente** (agnóstico del tipo de dispositivo cliente).
- Prefijo por defecto de `sunshine_name` generalizado a `Sunshine-`.
- Presets de resolución actualizados con nombres neutros y ampliados con `2560×1440`.

## [1.0.0] - 2026-12-21

### Añadido
- Interfaz gráfica nativa Qt6 / PySide6 integrada con el tema Breeze de KDE Plasma 6 y bandeja del sistema (`QSystemTrayIcon`).
- CRUD completo de salidas virtuales (`krfb-virtualmonitor`) y servidores Sunshine aislados multi-instancia con captura nativa `KWin ScreenCast`.
- Soporte dual-stack (`address_family = both`) para descubrimiento automático mDNS IPv4/IPv6.
- Modo de compatibilidad para clientes antiguos (`hevc_mode = 1`, `av1_mode = 1`, solo H.264).
- Selector de posición (`left`, `right`, `top`, `bottom`, `auto`) y motor de autoalineación con `kscreen-doctor` al inicio de sesión.
- Reseteo rápido de credenciales web de Sunshine, visor de logs integrado (`sunshine.log` y `journalctl`) y acceso directo a `kcmshell6 kcm_kscreen`.
- Scripts de instalación/desinstalación (`install.sh`, `uninstall.sh`), metadatos `pyproject.toml` y suite de pruebas unitarias (`tests/`).
