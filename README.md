# Tablet Monitors Manager

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Qt6](https://img.shields.io/badge/UI-PySide6%20%2F%20Qt6-41CD52?logo=qt&logoColor=white)
![KDE Plasma](https://img.shields.io/badge/Desktop-KDE%20Plasma%206%20Wayland-1D99F3?logo=kde&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-blue)

Mini-aplicación nativa para **KDE Plasma 6 (Wayland)** que permite gestionar múltiples **tablets Android** (incluidos dispositivos antiguos desde **Android 5.0 / Lollipop**) como **monitores extendidos independientes y de baja latencia**, combinando:

- **`krfb-virtualmonitor`** (monitores virtuales nativos en KWin sin *dummy plugs* HDMI).
- **Múltiples instancias aisladas de [Sunshine](https://github.com/LizardByte/Sunshine)** con captura nativa **`KWin ScreenCast`** (sin ventanas emergentes de permisos).
- **[Moonlight](https://moonlight-stream.org/)** en cada tablet, con soporte mDNS (IPv4 + IPv6) y modo solo H.264 para tablets antiguas.

![Vista principal de Tablet Monitors Manager](docs/preview.png)

---

## Características principales

- **CRUD completo de monitores virtuales:** crea, edita y elimina perfiles con presets de resolución (`2048×1536`, `2000×1200`, `1920×1080`, `1440×1080`, `1280×960`, etc.) o dimensiones personalizadas, escala y asignación automática de puertos sin colisiones.
- **Múltiples tablets simultáneas e independientes:** cada monitor ejecuta su propio par de servicios `systemd --user` (`virtual-monitor-<id>.service` + `sunshine-<id>.service`) con carpetas de estado, credenciales y bloques de puertos aislados (`+100` puertos por instancia).
- **Autoalineación de pantallas (`Izquierda` / `Derecha` / `Arriba` / `Abajo`):** guarda la posición relativa respecto a la pantalla principal y la aplica automáticamente con `kscreen-doctor` al iniciar sesión o al activar/editar monitores, evitando solapamientos o modo espejo accidental.
- **Compatibilidad con tablets antiguas (Android 5.0+):** interruptor *Modo tablet antigua (solo H.264)* que desactiva HEVC y AV1 (`hevc_mode = 1`, `av1_mode = 1`).
- **Control total desde la GUI o bandeja del sistema:**
  - Activar, detener y reiniciar monitores de forma individual o global.
  - Configurar inicio automático con el sistema (`systemctl --user enable/disable`) por monitor y para la propia app (minimizada en bandeja).
  - Abrir el Panel Web de Sunshine (`https://localhost:<puerto_web>`), copiar la dirección para Moonlight y **resetear la contraseña web** sin perder emparejamientos.
  - Visor integrado de logs (`sunshine.log` + `journalctl`) y acceso directo a **Pantallas KDE** (`kcmshell6 kcm_kscreen`).
- **CLI dinámico incluido (`tablets-monitors`):** controla todos los monitores registrados desde terminal o scripts.

---

## Requisitos previos

En **Fedora KDE Plasma 6** (o distribuciones equivalentes con KDE Plasma 6 Wayland):

1. **Paquetes del sistema:**
   ```bash
   sudo dnf install krfb python3-pyside6
   ```
   *(En Arch Linux: `sudo pacman -S krfb pyside6`; asegúrate de tener también `avahi` activo para descubrimiento mDNS).*

2. **Sunshine nativo (fuera de Flatpak):**
   Para que KWin autorice `zkde_screencast_unstable_v1` sin diálogos emergentes, Sunshine debe ejecutarse de forma nativa (RPM/paquete del sistema o AppImage extraído, **no** en sandbox Flatpak).
   - **Opción A — AppImage oficial extraído (sin `sudo`):**
     ```bash
     mkdir -p ~/.local/share/sunshine && cd ~/.local/share/sunshine
     # Descarga el último Sunshine_*_x86_64.AppImage desde GitHub Releases y extráelo:
     chmod +x Sunshine_*_x86_64.AppImage
     ./Sunshine_*_x86_64.AppImage --appimage-extract
     ```
     La aplicación detecta automáticamente `~/.local/share/sunshine/squashfs-root/AppRun` o `/usr/bin/sunshine` si instalaste el paquete del sistema.
   - **Opción B — Paquete del sistema:** instala Sunshine desde COPR (`lizardbyte/stable` o `lizardbyte/beta` en Fedora) o AUR en Arch.

3. **Firewall:** asegúrate de permitir los rangos de puertos TCP/UDP usados por Sunshine (en Fedora Workstation/KDE la zona `FedoraWorkstation` ya permite `1025-65535/tcp` y `1025-65535/udp` por defecto).

---

## Instalación

```bash
git clone https://github.com/Austros/tablet-monitors-manager.git
cd tablet-monitors-manager
./install.sh
```

El instalador configura (a nivel de usuario, **sin necesidad de `sudo`**):
- `~/.local/bin/tablet-monitors-manager` — lanzador de la interfaz gráfica.
- `~/.local/bin/tablets-monitors` — herramienta CLI dinámica.
- `~/.local/share/applications/tablet-monitors-manager.desktop` — acceso directo en el menú de aplicaciones de KDE.
- `~/.config/systemd/user/tablet-monitors-layout.service` — servicio *oneshot* que alinea automáticamente las pantallas virtuales al iniciar sesión.

Al abrir la app por primera vez, si ya tenías unidades `virtual-monitor-*.service` y `~/.config/sunshine-*/sunshine.conf`, los **importa automáticamente** conservando credenciales y emparejamientos.

### Desinstalación

```bash
./uninstall.sh
```
*(Conserva intactos tus perfiles en `~/.config/tablet-monitors-manager/` y tus configuraciones de Sunshine por seguridad).*

---

## Uso rápido

### 1. En el PC
1. Abre **Tablet Monitors Manager** desde el menú de aplicaciones de KDE o ejecuta `tablet-monitors-manager`.
2. Pulsa **Nuevo monitor**, elige resolución, posición (`← Izquierda`, `Derecha →`, etc.) y marca *Modo tablet antigua* si es Android 5/6/7.
3. Pulsa **Panel Web** en cada tarjeta (acepta el certificado autofirmado) para crear usuario y contraseña de Sunshine.

### 2. En cada tablet (Moonlight)
1. Instala **Moonlight** (compatible desde Android 5.0 / `minSdk 21`; en Android antiguo descarga el APK oficial desde GitHub Releases).
2. En **⚙ Ajustes → Resolución de vídeo**, elige **`Nativa`** y desactiva *Estirar vídeo para llenar la pantalla*.
   - Tablets modernas (ej. `2000×1200`): `20–30 Mbps`, `60 fps`.
   - Tablets antiguas (ej. `2048×1536` con Android 5.1): `15–20 Mbps`, `30 fps` (o `60 fps` si decodifica fluido).
3. Empareja cada tablet introduciendo el PIN de 4 dígitos en su **Panel Web** correspondiente (`:47990`, `:48090`…).
   - *Consejo:* mantén pulsado sobre el monitor dentro de Moonlight → **Crear acceso directo en pantalla de inicio** para conectar con 1 toque. Gracias a mDNS (`<hostname>.local`) y `address_family = both`, Moonlight actualiza la IP automáticamente aunque cambie en tu LAN.

---

## Uso por terminal (CLI)

```bash
tablets-monitors status          # Ver estado en vivo, IP/mDNS y puertos
tablets-monitors start           # Iniciar todos los monitores y alinear pantallas
tablets-monitors stop            # Detener todos los monitores virtuales y Sunshine
tablets-monitors restart         # Reiniciar y realinear
tablets-monitors layout          # Reaplicar la alineación guardada (kscreen-doctor)
tablets-monitors enable          # Activar autostart en todos e iniciar
tablets-monitors disable         # Desactivar autostart en todos y detener
```

---

## Estructura del proyecto

```text
tablet-monitors-manager/
├── tablet_monitors/
│   ├── app.py                # Punto de entrada Qt6 + instancia única (QLocalServer)
│   ├── cli.py                # Interfaz de línea de comandos (tablets-monitors)
│   ├── models.py             # MonitorProfile, validación y asignación de puertos
│   ├── store.py              # Persistencia JSON + importador automático inicial
│   ├── systemd_backend.py    # Generación de configs/units, systemd y layout KScreen
│   └── ui/
│       ├── main_window.py    # Ventana principal + QSystemTrayIcon + polling 3s
│       ├── monitor_card.py   # Tarjeta de estado y controles por monitor
│       ├── monitor_dialog.py # Diálogo modal CRUD (crear/editar)
│       └── log_dialog.py     # Visor de logs (sunshine.log + journalctl)
├── packaging/                # Plantillas .desktop y systemd user service
├── docs/                     # Arquitectura y capturas
├── tests/                    # Pruebas unitarias (unittest, sin dependencias externas)
├── install.sh / uninstall.sh
└── pyproject.toml
```

Para detalles técnicos sobre puertos, captura `KWin ScreenCast`, ciclo de vida de servicios y normalización de coordenadas, consulta [docs/architecture.md](docs/architecture.md).

---

## Pruebas

```bash
python3 -m unittest discover -s tests -v
```

---

## Solución de problemas

- **Las tablets muestran el PC como "Desconectado" en redes con IPv6:** el backend configura automáticamente `address_family = both` en `sunshine.conf` para que Sunshine escuche tanto en IPv4 como en IPv6 (evitando rechazos cuando Avahi anuncia la dirección IPv6).
- **Aceleración por hardware Intel VA-API en Fedora:** el paquete libre `libva-intel-media-driver` de Fedora no incluye perfiles H.264 por hardware (Sunshine usará `libx264` automáticamente). Si tienes RPM Fusion nonfree habilitado, puedes activar VA-API por GPU con:
  ```bash
  sudo dnf swap libva-intel-media-driver intel-media-driver --allowerasing
  tablets-monitors restart
  ```
- **Olvidaste la contraseña del Panel Web:** pulsa **Reset clave** en la tarjeta del monitor correspondiente y recarga la página web del panel.

---

## Licencia

Distribuido bajo licencia [MIT](LICENSE).
