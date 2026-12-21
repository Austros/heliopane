# Arquitectura Técnica

## Visión general

```mermaid
flowchart TD
    GUI["PySide6 GUI (MainWindow, MonitorCard, Dialogs, SystemTray)"]
    CLI["CLI (tablets-monitors)"]
    Store["MonitorStore (~/.config/tablet-monitors-manager/monitors.json)"]
    Backend["SystemdSunshineBackend"]
    Files["Config & Units (~/.config/sunshine-<id>/ + ~/.config/systemd/user/)"]
    Systemd["systemd --user"]
    KWin["KDE Plasma 6 / KWin (krfb-virtualmonitor + KWin ScreenCast + kscreen-doctor)"]
    Clients["Moonlight Clients (Android 5.0+ / iOS / Desktop)"]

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

## Aislamiento multi-instancia de Sunshine

Una instancia de Sunshine sirve una única salida de pantalla por sesión activa. Para soportar **N tablets independientes de forma simultánea**, `SystemdSunshineBackend` genera un entorno aislado por cada `MonitorProfile`:

| Recurso | Instancia 1 (`id=tablet1`) | Instancia 2 (`id=tablet2`) | Regla general |
| --- | --- | --- | --- |
| Monitor virtual | `Virtual-Tablet1` | `Virtual-Tablet2` | `Virtual-<virtual_name>` |
| Unidad virtual | `virtual-monitor-tablet1.service` | `virtual-monitor-tablet2.service` | `virtual-monitor-<id>.service` |
| Unidad Sunshine | `sunshine-tablet1.service` | `sunshine-tablet2.service` | `sunshine-<id>.service` |
| Configuración | `~/.config/sunshine-tablet1/` | `~/.config/sunshine-tablet2/` | `~/.config/sunshine-<id>/` |
| Puerto base Sunshine | `47989` | `48089` | Saltos de `+100` (mín. separación `30`) |
| Panel Web (HTTPS) | `47990` | `48090` | `sunshine_port + 1` |
| Rango usado por Sunshine | `47984–48010` | `48084–48110` | `[port - 5, port + 21]` |
| Puerto interno `krfb` | `5911` | `5912` | Secuencial desde `5911` con clave aleatoria de 20 chars |

Al editar un perfil existente, `apply_profile()` reescribe únicamente `sunshine.conf`, `apps.json` y las unidades `.service`, **preservando siempre `credentials.json` y `sunshine_state.json`** para no perder ni la contraseña del panel web ni las tablets ya emparejadas.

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

## Motor de autoalineación (`kscreen-doctor`)

Cuando varias unidades `virtual-monitor-*.service` arrancan en paralelo al iniciar sesión, KWin puede colocarlas en las mismas coordenadas (produciendo un efecto espejo entre pantallas virtuales).

`SystemdSunshineBackend.compute_layout_positions()`:
1. Parsea `kscreen-doctor -o` (limpiando secuencias ANSI) para detectar el monitor físico principal (primer monitor cuyo nombre no empieza por `Virtual-`) y los monitores virtuales activos junto con sus dimensiones lógicas.
2. Distribuye los monitores `left`, `right`, `top` y `bottom` alrededor del monitor principal centrando vertical/horizontalmente cada grupo sin solapamiento.
3. Normaliza el plano de coordenadas para garantizar `x >= 0` e `y >= 0`.
4. Aplica todas las posiciones en una única invocación atómica de `kscreen-doctor`.

Al iniciar sesión, `tablet-monitors-layout.service` ejecuta `tablets-monitors layout --wait`, esperando brevemente hasta que los monitores virtuales activos estén registrados en KWin antes de posicionarlos.

---

## Red y descubrimiento automático (mDNS + Dual Stack)

- `address_family = both` en `sunshine.conf` habilita sockets dual-stack (`IPv4` + `IPv6`), imprescindible cuando Avahi anuncia `_nvstream._tcp` por IPv6 en redes con IPv6 habilitado.
- Moonlight Android integra descubrimiento mDNS (`JmDNS`) y empareja por `uniqueid` persistido en `sunshine_state.json`, actualizando automáticamente la IP del servidor cuando cambia por DHCP en la LAN.
