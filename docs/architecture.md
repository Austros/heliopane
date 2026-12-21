# Arquitectura Técnica — HelioPane

## Visión general (Servidor ↔ Clientes)

```mermaid
flowchart TD
    GUI["HelioPane GUI (PySide6: MainWindow, MonitorCard, Dialogs, SystemTray)"]
    CLI["CLI (heliopane-ctl)"]
    Store["MonitorStore (~/.config/heliopane/monitors.json)"]
    Backend["SystemdSunshineBackend"]
    Files["Config & Units (~/.config/sunshine-<id>/ + ~/.config/systemd/user/)"]
    Systemd["systemd --user"]
    KWin["Servidor KDE Plasma 6 / KWin (krfb-virtualmonitor + KWin ScreenCast + kscreen-doctor)"]
    Clients["Clientes Moonlight (Android, iOS, Linux, Windows, macOS, etc.)"]

    GUI --> Store
    GUI --> Backend
    CLI --> Store
    CLI --> Backend
    Backend --> Files
    Backend --> Systemd
    Backend -->|"kscreen-doctor"| KWin
    Systemd -->|"virtual-monitor-<id> + sunshine-<id>"| KWin
    KWin -->|"H.264 / PipeWire / RTSP"| Clients
```

---

## Aislamiento multi-instancia en el servidor

Una instancia de Sunshine sirve una única salida de pantalla por sesión activa. Para dar servicio a **N clientes independientes de forma simultánea**, `SystemdSunshineBackend` genera un entorno aislado por cada `MonitorProfile`:

| Recurso | Instancia 1 (`id=cliente1`) | Instancia 2 (`id=cliente2`) | Regla general |
| --- | --- | --- | --- |
| Salida virtual | `Virtual-Cliente1` | `Virtual-Cliente2` | `Virtual-<virtual_name>` |
| Unidad virtual | `virtual-monitor-cliente1.service` | `virtual-monitor-cliente2.service` | `virtual-monitor-<id>.service` |
| Unidad Sunshine | `sunshine-cliente1.service` | `sunshine-cliente2.service` | `sunshine-<id>.service` |
| Configuración | `~/.config/sunshine-cliente1/` | `~/.config/sunshine-cliente2/` | `~/.config/sunshine-<id>/` |
| Puerto base Sunshine | `47989` | `48089` | Saltos de `+100` (mín. separación `30`) |
| Panel Web (HTTPS) | `47990` | `48090` | `sunshine_port + 1` |
| Rango usado por Sunshine | `47984–48010` | `48084–48110` | `[port - 5, port + 21]` |
| Puerto interno `krfb` | `5911` | `5912` | Secuencial desde `5911` con clave aleatoria de 20 chars |

Al editar un perfil existente, `apply_profile()` reescribe únicamente `sunshine.conf`, `apps.json` y las unidades `.service`, **preservando siempre `credentials.json` y `sunshine_state.json`** para no perder ni la contraseña del panel web ni los clientes ya emparejados.

---

## Captura nativa en KDE Plasma 6 (`KWin ScreenCast`)

En Wayland bajo KWin, `krfb-virtualmonitor` crea salidas virtuales a nivel de compositor (no conectores DRM/KMS), por lo que el backend `kms` no puede verlas.

`SystemdSunshineBackend` configura:
- `capture = kwin` y `output_name = Virtual-<virtual_name>` en `sunshine.conf`.
- Permiso Wayland en `~/.local/share/applications/sunshine-kwin-permission.desktop`:
  ```ini
  X-KDE-Wayland-Interfaces=zkde_screencast_unstable_v1,org_kde_kwin_fake_input
  ```
- Al ejecutarse Sunshine fuera de sandbox Flatpak, KWin valida la ruta del ejecutable y concede captura directa por PipeWire sin diálogos emergentes de XDG Desktop Portal.

---

## Detección automática de GPU y encoder (`NVENC` / `VA-API` / `Software`)

`SystemdSunshineBackend.resolve_gpu_encoder()` inspecciona `/dev/nvidiactl` y los nodos DRM `/sys/class/drm/renderD*/device/vendor` (`0x10de` NVIDIA, `0x8086` Intel, `0x1002` AMD) para generar la configuración óptima sin intervención manual:

| Escenario detectado (`encoder = "auto"`) | `encoder` en `sunshine.conf` | `adapter_name` | Variables `LIBVA_*` en la unidad `systemd` |
| --- | --- | --- | --- |
| **NVIDIA** (puro o híbrido con `/dev/nvidiactl`) | `nvenc` | *(omitido — CUDA selecciona la GPU)* | *(ninguna)* |
| **Intel** (`0x8086`, sin NVIDIA) | `vaapi` | `/dev/dri/<renderD*>` de Intel | `LIBVA_DRIVER_NAME=iHD` si existe `iHD_drv_video.so` |
| **AMD** (`0x1002`, sin NVIDIA) | `vaapi` | `/dev/dri/<renderD*>` de AMD | *(ninguna — usa Mesa nativo)* |
| **Sin GPU / VM** | `software` | *(omitido)* | *(ninguna)* |

Además, cada `MonitorProfile` acepta un campo opcional `encoder` (`auto` | `nvenc` | `vaapi` | `software`) editable desde el diálogo de configuración del monitor, permitiendo forzar VA-API en la iGPU o NVENC en portátiles con gráficos híbridos.

---

## Motor de autoalineación (`kscreen-doctor`)

Cuando varias unidades `virtual-monitor-*.service` arrancan en paralelo al iniciar sesión en el servidor, KWin puede ubicarlas en las mismas coordenadas (produciendo un efecto espejo entre salidas virtuales).

`SystemdSunshineBackend.compute_layout_positions()`:
1. Parsea `kscreen-doctor -o` (limpiando secuencias ANSI) para detectar la pantalla física principal del servidor (primer monitor cuyo nombre no empieza por `Virtual-`) y las salidas virtuales activas con sus dimensiones lógicas.
2. Distribuye las salidas `left`, `right`, `top` y `bottom` alrededor de la pantalla principal del servidor centrando vertical/horizontalmente cada grupo sin solapamiento.
3. Normaliza el plano de coordenadas para garantizar `x >= 0` e `y >= 0`.
4. Aplica todas las posiciones en una única invocación atómica de `kscreen-doctor`.

Al iniciar sesión, `heliopane-layout.service` ejecuta `heliopane-ctl layout --wait`, esperando brevemente hasta que las salidas virtuales activas estén registradas en KWin antes de posicionarlas.

---

## Red y descubrimiento automático (mDNS + Dual Stack)

- `address_family = both` en `sunshine.conf` habilita sockets dual-stack (`IPv4` + `IPv6`), imprescindible cuando Avahi anuncia `_nvstream._tcp` por IPv6 en redes con IPv6 habilitado.
- Los clientes Moonlight integran descubrimiento mDNS y emparejan por `uniqueid` persistido en `sunshine_state.json`, actualizando automáticamente la IP del servidor cuando cambia por DHCP en la LAN.
