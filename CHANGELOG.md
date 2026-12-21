# Changelog

Todos los cambios relevantes de **HelioPane** se documentan en este archivo.

## [1.3.0] - 2026-12-21

### Añadido
- Detección automática de GPU y encoder en `SystemdSunshineBackend.resolve_gpu_encoder()` para servidores con **NVIDIA (`nvenc`)**, **Intel (`vaapi` + `iHD`)**, **AMD (`vaapi` Mesa)** o respaldo por **CPU (`software`)**.
- Selector opcional de **Encoder de vídeo** (`Automático`, `NVIDIA NVENC`, `VA-API`, `Software`) por perfil en el diálogo de monitor y persistencia en `monitors.json`.
- Indicador de GPU/encoder detectado y efectivo por monitor en `heliopane-ctl status`.
- Documentación detallada de aceleración por hardware NVIDIA / Intel / AMD en `README.md` y `docs/architecture.md`.

### Corregido
- Evita forzar `encoder = vaapi` y `LIBVA_DRIVER_NAME=iHD` en sistemas con GPU NVIDIA o AMD (incluso si `iHD_drv_video.so` está instalado en `/usr/lib64/dri`).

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
