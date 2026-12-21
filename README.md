# Virtual Monitors Manager (`tablet-monitors-manager`)

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Qt6](https://img.shields.io/badge/UI-PySide6%20%2F%20Qt6-41CD52?logo=qt&logoColor=white)
![KDE Plasma](https://img.shields.io/badge/Server-KDE%20Plasma%206%20Wayland-1D99F3?logo=kde&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-blue)

Aplicación nativa para **KDE Plasma 6 (Wayland)** que convierte un equipo Linux (**servidor**) en un host multimonitor virtual para conectar múltiples dispositivos (**clientes**: tablets, móviles, portátiles secundarios, mini-PCs, TVs, consolas portátiles o hardware antiguo desde **Android 5.0 / Lollipop**) como **pantallas extendidas independientes y de baja latencia**.

Combina:
- **`krfb-virtualmonitor`** en el servidor (salidas virtuales nativas en KWin sin necesidad de *dummy plugs* HDMI).
- **Múltiples instancias aisladas de [Sunshine](https://github.com/LizardByte/Sunshine)** con captura nativa **`KWin ScreenCast`** (sin diálogos emergentes de permisos).
- **[Moonlight](https://moonlight-stream.org/)** en cada cliente, con descubrimiento mDNS dual-stack (IPv4 + IPv6) y modo solo H.264 para clientes antiguos.

![Vista principal de Virtual Monitors Manager](docs/preview.png)

---

## Características principales

- **CRUD completo de salidas virtuales:** crea, edita y elimina perfiles de clientes con presets de resolución (`2560×1440`, `2048×1536`, `2000×1200`, `1920×1080`, `1440×1080`, `1280×960`, etc.) o medidas personalizadas, escala y asignación automática de puertos sin colisiones.
- **Múltiples clientes simultáneos e independientes:** cada cliente dispone de su propio par de servicios `systemd --user` (`virtual-monitor-<id>.service` + `sunshine-<id>.service`) con carpetas de estado, credenciales y bloques de puertos aislados (`+100` puertos por instancia).
- **Autoalineación alrededor del servidor (`Izquierda` / `Derecha` / `Arriba` / `Abajo`):** guarda la posición relativa respecto a la pantalla principal del servidor y la aplica automáticamente con `kscreen-doctor` al iniciar sesión o al encender/editar salidas, evitando solapamientos o modo espejo accidental.
- **Compatibilidad con clientes antiguos:** interruptor *Modo cliente antiguo (solo H.264)* que desactiva HEVC y AV1 (`hevc_mode = 1`, `av1_mode = 1`), ideal para dispositivos con decodificadores legacy (p. ej. Android 5.0+).
- **Control total desde GUI o bandeja del sistema:**
  - Activar, detener y reiniciar monitores de forma individual o global.
  - Configurar arranque automático con la sesión (`systemctl --user enable/disable`) por monitor y para la propia app minimizada en bandeja.
  - Abrir el Panel Web de cada instancia de Sunshine (`https://localhost:<puerto_web>`), copiar la dirección del servidor para el cliente y **resetear la contraseña web** sin perder clientes emparejados.
  - Visor integrado de logs (`sunshine.log` + `journalctl`) y acceso directo a **Pantallas KDE** (`kcmshell6 kcm_kscreen`).
- **CLI dinámico incluido (`tablets-monitors`):** gestiona todas las salidas virtuales y servicios desde terminal o scripts.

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
     La aplicación detecta automáticamente `~/.local/share/sunshine/squashfs-root/AppRun` o `/usr/bin/sunshine` si instalaste el paquete del sistema.
   - **Opción B — Paquete del sistema:** instala Sunshine desde COPR (`lizardbyte/stable` o `lizardbyte/beta` en Fedora) o AUR en Arch.

3. **Firewall del servidor:** permite los rangos de puertos TCP/UDP usados por Sunshine (en Fedora Workstation/KDE la zona `FedoraWorkstation` ya abre `1025-65535/tcp` y `1025-65535/udp` por defecto).

---

## Instalación en el servidor

```bash
git clone https://github.com/Austros/tablet-monitors-manager.git
cd tablet-monitors-manager
./install.sh
```

El instalador configura todo a nivel de usuario (**sin `sudo`**):
- `~/.local/bin/tablet-monitors-manager` — lanzador de la interfaz gráfica.
- `~/.local/bin/tablets-monitors` — herramienta CLI dinámica.
- `~/.local/share/applications/tablet-monitors-manager.desktop` — acceso directo en el menú de aplicaciones de KDE (**Virtual Monitors Manager**).
- `~/.config/systemd/user/tablet-monitors-layout.service` — servicio *oneshot* que alinea automáticamente las salidas virtuales alrededor del servidor al iniciar sesión.

Al abrir la app por primera vez, si ya existían unidades `virtual-monitor-*.service` y `~/.config/sunshine-*/sunshine.conf`, los **importa automáticamente** conservando credenciales y clientes emparejados.

### Desinstalación

```bash
./uninstall.sh
```
*(Conserva intactos tus perfiles en `~/.config/tablet-monitors-manager/` y tus configuraciones de Sunshine por seguridad).*

---

## Uso rápido

### 1. En el servidor
1. Abre **Virtual Monitors Manager** desde el menú de aplicaciones de KDE o ejecuta `tablet-monitors-manager`.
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
tablets-monitors status          # Ver estado en vivo, hostname mDNS, IP y puertos
tablets-monitors start           # Iniciar todas las salidas virtuales y alinear pantallas
tablets-monitors stop            # Detener todas las salidas virtuales y Sunshine
tablets-monitors restart         # Reiniciar servicios y realinear pantallas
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
- **Aceleración por hardware Intel VA-API en Fedora:** el paquete libre `libva-intel-media-driver` de Fedora no incluye perfiles H.264 por hardware (Sunshine usará `libx264` automáticamente). Con RPM Fusion nonfree puedes activar VA-API por GPU:
  ```bash
  sudo dnf swap libva-intel-media-driver intel-media-driver --allowerasing
  tablets-monitors restart
  ```
- **Olvidaste la contraseña del Panel Web:** pulsa **Reset clave** en la tarjeta correspondiente y recarga la pestaña del panel web.

---

## Licencia

Distribuido bajo licencia [MIT](LICENSE).
