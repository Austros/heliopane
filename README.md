# HelioPane

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Qt6](https://img.shields.io/badge/UI-PySide6%20%2F%20Qt6-41CD52?logo=qt&logoColor=white)
![KDE Plasma](https://img.shields.io/badge/Server-KDE%20Plasma%206%20Wayland-1D99F3?logo=kde&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-blue)

**HelioPane** es una aplicación nativa para **KDE Plasma 6 (Wayland)** que convierte un equipo Linux (**servidor**) en un gestor de pantallas virtuales independientes para conectar múltiples dispositivos (**clientes**: tablets, móviles, portátiles secundarios, mini-PCs, TVs, consolas portátiles o hardware antiguo desde **Android 5.0**) como **monitores extendidos de baja latencia**.

Orquesta de forma automática:
- **`krfb-virtualmonitor`** en el servidor (salidas virtuales nativas en KWin sin *dummy plugs* HDMI).
- **Múltiples instancias aisladas de [Sunshine](https://github.com/SunshineStream/Sunshine)** con captura nativa **`KWin ScreenCast`** (sin diálogos emergentes de permisos).
- **[Moonlight](https://moonlight-stream.org/)** en cada cliente, con descubrimiento mDNS dual-stack (IPv4 + IPv6) y modo solo H.264 para clientes antiguos.

![Vista principal de HelioPane](docs/preview.png)

---

## Características principales

- **CRUD completo de salidas virtuales:** crea, edita y elimina perfiles de clientes con presets de resolución (`2560×1440`, `2048×1536`, `2000×1200`, `1920×1080`, `1440×1080`, `1280×960`, etc.) o medidas personalizadas, escala y asignación automática de puertos sin colisiones.
- **Múltiples clientes simultáneos e independientes:** cada cliente dispone de su propio par de servicios `systemd --user` (`virtual-monitor-<id>.service` + `sunshine-<id>.service`) con carpetas de estado, credenciales y bloques de puertos aislados (`+100` puertos por instancia).
- **Autoalineación alrededor del servidor (`Izquierda` / `Derecha` / `Arriba` / `Abajo`):** guarda la posición relativa respecto a la pantalla principal del servidor y la aplica automáticamente con `kscreen-doctor` al iniciar sesión o al encender/editar salidas, evitando solapamientos o modo espejo accidental.
- **Detección automática de GPU y encoder (NVIDIA / Intel / AMD):** detecta automáticamente el hardware gráfico del servidor y configura `nvenc` en NVIDIA, `vaapi` (+ `iHD` si aplica) en Intel, `vaapi` nativo en AMD o `software` (CPU) como respaldo, con selector opcional por perfil (`Automático`, `NVENC`, `VA-API`, `Software`) para portátiles híbridos o pruebas.
- **Compatibilidad con clientes antiguos:** interruptor *Modo cliente antiguo (solo H.264)* que desactiva HEVC y AV1 (`hevc_mode = 1`, `av1_mode = 1`), ideal para dispositivos con decodificadores legacy (p. ej. Android 5.0+).
- **Control total desde GUI o bandeja del sistema:**
  - Activar, detener y reiniciar monitores de forma individual o global.
  - Configurar arranque automático con la sesión (`systemctl --user enable/disable`) por monitor y para el propio HelioPane minimizado en bandeja.
  - Abrir el Panel Web de cada instancia de Sunshine (`https://localhost:<puerto_web>`), copiar la dirección del servidor para el cliente y **resetear la contraseña web** sin perder clientes emparejados.
  - Visor integrado de logs (`sunshine.log` + `journalctl`) y acceso directo a **Pantallas KDE** (`kcmshell6 kcm_kscreen`).
- **CLI dinámico incluido (`heliopane-ctl`):** gestiona todas las salidas virtuales y servicios desde terminal o scripts.

---

## Requisitos en el servidor

En **Fedora KDE Plasma 6** (o distribuciones equivalentes con KDE Plasma 6 Wayland):

1. **Paquetes del sistema:**
   ```bash
   sudo dnf install krfb python3-pyside6
   ```
   *(En Arch Linux: `sudo pacman -S krfb pyside6`; asegúrate de tener `avahi` activo para el descubrimiento mDNS).*

2. **Sunshine nativo (fuera de Flatpak):**
   Para que KWin autorice `zkde_screencast_unstable_v1` sin diálogos emergentes, Sunshine debe ejecutarse de forma nativa (paquete del sistema o AppImage extraído, **no** en sandbox Flatpak).
   - **Opción A — AppImage oficial extraído (sin `sudo`):**
     ```bash
     mkdir -p ~/.local/share/sunshine && cd ~/.local/share/sunshine
     # Descarga el último Sunshine_*_x86_64.AppImage desde GitHub Releases y extráelo:
     chmod +x Sunshine_*_x86_64.AppImage
     ./Sunshine_*_x86_64.AppImage --appimage-extract
     ```
     HelioPane detecta automáticamente `~/.local/share/sunshine/squashfs-root/AppRun` o `/usr/bin/sunshine` si instalaste el paquete del sistema.
   - **Opción B — Paquete del sistema:** instala Sunshine desde COPR (`lizardbyte/stable` o `lizardbyte/beta` en Fedora) o AUR en Arch.

3. **Firewall del servidor:** permite los rangos de puertos TCP/UDP usados por Sunshine (en Fedora Workstation/KDE la zona `FedoraWorkstation` ya abre `1025-65535/tcp` y `1025-65535/udp` por defecto).

4. **Soporte de GPU y aceleración por hardware (NVIDIA / Intel / AMD):**
   HelioPane detecta automáticamente tu GPU al generar `sunshine.conf` y las unidades `systemd --user` (sin necesidad de editar archivos a mano):
   | GPU en el servidor | Encoder automático | Notas / requisitos |
   | --- | --- | --- |
   | **NVIDIA** (driver propietario `/dev/nvidiactl`) | `nvenc` (`h264_nvenc` / `hevc_nvenc`) | Usa DMA-BUF/CUDA directamente y evita forzar `LIBVA_DRIVER_NAME=iHD` (que rompe NVIDIA). Requiere driver propietario NVIDIA (ej. `akmod-nvidia` en Fedora). |
   | **Intel** (iGPU `0x8086`) | `vaapi` (+ `LIBVA_DRIVER_NAME=iHD`) | Usa el nodo `/dev/dri/renderD*` de Intel. En Fedora, para H.264 por hardware sustituye el driver libre por el de RPM Fusion (`intel-media-driver`). |
   | **AMD** (GPU `0x1002`) | `vaapi` (Mesa RadeonSI) | Usa el nodo `/dev/dri/renderD*` de AMD sin inyectar `iHD`. |
   | **Híbrido (Intel/AMD + NVIDIA)** | `nvenc` por defecto | Si prefieres codificar con la iGPU para ahorrar batería, puedes elegir **VA-API** en *Opciones avanzadas → Encoder de vídeo* al crear o editar un monitor. |
   | **Sin GPU / VM** | `software` (`libx264`) | Respaldo automático por CPU. |

---

## Instalación en el servidor

```bash
git clone https://github.com/Austros/heliopane.git
cd heliopane
./install.sh
```

El instalador configura todo a nivel de usuario (**sin `sudo`**):
- `~/.local/bin/heliopane` — lanzador de la interfaz gráfica.
- `~/.local/bin/heliopane-ctl` — herramienta CLI dinámica.
- `~/.local/share/applications/heliopane.desktop` — acceso directo en el menú de aplicaciones de KDE (**HelioPane**).
- `~/.config/systemd/user/heliopane-layout.service` — servicio *oneshot* que alinea automáticamente las salidas virtuales alrededor del servidor al iniciar sesión.

Al abrir HelioPane por primera vez, si ya existían unidades `virtual-monitor-*.service` y `~/.config/sunshine-*/sunshine.conf`, los **importa automáticamente** conservando credenciales y clientes emparejados.

### Desinstalación

```bash
./uninstall.sh
```
*(Conserva intactos tus perfiles en `~/.config/heliopane/` y tus configuraciones de Sunshine por seguridad).*

---

## Uso rápido

### 1. En el servidor
1. Abre **HelioPane** desde el menú de aplicaciones de KDE o ejecuta `heliopane`.
2. Pulsa **Nuevo monitor**, elige resolución, posición respecto al servidor (`← Izquierda`, `Derecha →`, etc.) y marca *Modo cliente antiguo* si el dispositivo cliente solo decodifica H.264.
3. Pulsa **Panel Web** en cada tarjeta (acepta el certificado autofirmado) para crear usuario y contraseña de esa instancia de Sunshine.

### 2. En cada cliente (Moonlight)
1. Instala **[Moonlight](https://moonlight-stream.org/)** en el dispositivo cliente (Android 5.0+, iOS, Linux, Windows, macOS, Steam Deck, Raspberry Pi, etc.).
2. En **⚙ Ajustes → Resolución de vídeo**, elige **`Nativa`** y desactiva *Estirar vídeo para llenar la pantalla*.
   - Clientes modernos: `20–30 Mbps`, `60 fps`.
   - Clientes con hardware antiguo (ej. decodificador H.264 legacy): `10–20 Mbps`, `30 fps` (o `60 fps` si el hardware lo soporta con fluidez).
3. Empareja el cliente introduciendo el PIN de 4 dígitos en el **Panel Web** de su instancia en el servidor (`:47990`, `:48090`…).
   - *Consejo:* en Moonlight puedes crear un acceso directo en pantalla de inicio hacia el monitor para conectar en 1 toque. Gracias a mDNS (`<hostname>.local`) y `address_family = both`, el cliente actualiza automáticamente la IP del servidor aunque cambie por DHCP en la LAN.

---

## Uso por terminal (CLI)

```bash
heliopane-ctl status          # Ver estado en vivo, hostname mDNS, IP y puertos
heliopane-ctl start           # Iniciar todas las salidas virtuales y alinear pantallas
heliopane-ctl stop            # Detener todas las salidas virtuales y Sunshine
heliopane-ctl restart         # Reiniciar servicios y realinear pantallas
heliopane-ctl layout          # Reaplicar la alineación guardada (kscreen-doctor)
heliopane-ctl enable          # Activar autostart en todos e iniciar
heliopane-ctl disable         # Desactivar autostart en todos y detener
```

---

## Estructura del proyecto

```text
heliopane/
├── heliopane/
│   ├── app.py                # Punto de entrada Qt6 + instancia única (QLocalServer)
│   ├── cli.py                # Interfaz de línea de comandos (heliopane-ctl)
│   ├── models.py             # MonitorProfile, validación y asignación de puertos
│   ├── store.py              # Persistencia JSON + migración/importador automático
│   ├── systemd_backend.py    # Generación de configs/units, systemd y layout KScreen
│   └── ui/
│       ├── main_window.py    # Ventana principal + QSystemTrayIcon + polling 3s
│       ├── monitor_card.py   # Tarjeta de estado y controles por cliente
│       ├── monitor_dialog.py # Diálogo modal CRUD (crear/editar)
│       └── log_dialog.py     # Visor de logs (sunshine.log + journalctl)
├── packaging/                # Plantillas .desktop y systemd user service
├── docs/                     # Arquitectura y capturas
├── tests/                    # Pruebas unitarias (unittest, sin dependencias externas)
├── install.sh / uninstall.sh
└── pyproject.toml
```

Para detalles técnicos sobre aislamiento de puertos, captura `KWin ScreenCast`, ciclo de vida de servicios y normalización de coordenadas, consulta [docs/architecture.md](docs/architecture.md).

---

## Pruebas

```bash
python3 -m unittest discover -s tests -v
```

---

## Solución de problemas

- **Los clientes muestran el servidor como «Desconectado» en redes con IPv6:** el backend escribe automáticamente `address_family = both` en `sunshine.conf` para escuchar en IPv4 e IPv6 simultáneamente (evitando rechazos cuando Avahi anuncia la dirección IPv6).
- **Aceleración por hardware NVIDIA vs Intel/AMD:**
  - En **NVIDIA** (driver propietario), HelioPane selecciona `encoder = nvenc` automáticamente y omite `LIBVA_DRIVER_NAME=iHD` (aunque el paquete Intel `iHD_drv_video.so` esté instalado en el sistema). Puedes comprobar el encoder detectado con `heliopane-ctl status`.
  - En **Intel** bajo Fedora, el paquete libre `libva-intel-media-driver` no incluye perfiles H.264 por hardware (Sunshine usará `libx264` automáticamente). Con RPM Fusion nonfree puedes activar VA-API por GPU:
    ```bash
    sudo dnf swap libva-intel-media-driver intel-media-driver --allowerasing
    heliopane-ctl restart
    ```
  - En **equipos híbridos (Intel/AMD + NVIDIA)** puedes cambiar entre `Automático`, `NVIDIA NVENC`, `VA-API` o `Software` por monitor desde *Editar monitor → Opciones avanzadas → Encoder de vídeo*.
- **Olvidaste la contraseña del Panel Web:** pulsa **Reset clave** en la tarjeta correspondiente y recarga la pestaña del panel web.

---

## Licencia

Distribuido bajo licencia [MIT](LICENSE).
*HelioPane es un proyecto independiente y no está afiliado oficialmente a Sunshine, Moonlight ni KDE.*
