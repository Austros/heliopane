from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
import secrets
import string

ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
VIRTUAL_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,32}$")

SUNSHINE_DEFAULT_PORT = 47989
SUNSHINE_PORT_STEP = 100
SUNSHINE_PORT_BLOCK_RADIUS = 30
VNC_DEFAULT_PORT = 5911

POSITION_CHOICES: list[tuple[str, str]] = [
    ("left", "← Izquierda del servidor"),
    ("right", "Derecha del servidor →"),
    ("top", "↑ Arriba del servidor"),
    ("bottom", "↓ Abajo del servidor"),
    ("auto", "Automática (KDE)"),
]
VALID_POSITIONS = {code for code, _ in POSITION_CHOICES}

ENCODER_CHOICES: list[tuple[str, str]] = [
    ("auto", "Automático (NVIDIA NVENC / Intel-AMD VA-API)"),
    ("nvenc", "NVIDIA NVENC (GPU NVIDIA)"),
    ("vaapi", "VA-API (GPU Intel / AMD)"),
    ("software", "Software (CPU libx264)"),
]
VALID_ENCODERS = {code for code, _ in ENCODER_CHOICES}

RESOLUTION_PRESETS: list[tuple[str, int, int]] = [
    ("2560×1440 (16:9 QHD)", 2560, 1440),
    ("2048×1536 (4:3 Alta densidad)", 2048, 1536),
    ("2000×1200 (5:3 / 2K compacto)", 2000, 1200),
    ("1920×1200 (16:10 WUXGA)", 1920, 1200),
    ("1920×1080 (16:9 Full HD)", 1920, 1080),
    ("1440×1080 (4:3 Full HD)", 1440, 1080),
    ("1280×960 (4:3 Ligero)", 1280, 960),
    ("1280×800 (16:10 HD)", 1280, 800),
    ("1024×768 (4:3 Muy ligero)", 1024, 768),
]


def generate_password(length: int = 20) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower().strip()).strip("-")
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    if not cleaned or not cleaned[0].isalnum():
        cleaned = f"monitor-{cleaned}" if cleaned else "monitor"
    return cleaned[:32]


def make_virtual_name(text: str) -> str:
    parts = re.findall(r"[A-Za-z0-9]+", text)
    joined = "".join(p[:1].upper() + p[1:] for p in parts)
    return (joined or "Client")[:32]


@dataclass
class MonitorProfile:
    id: str
    name: str
    virtual_name: str
    width: int = 1920
    height: int = 1080
    scale: float = 1.0
    sunshine_port: int = SUNSHINE_DEFAULT_PORT
    vnc_port: int = VNC_DEFAULT_PORT
    vnc_password: str = field(default_factory=generate_password)
    legacy_h264_only: bool = False
    autostart: bool = True
    app_name: str = ""
    position: str = "right"
    encoder: str = "auto"

    def __post_init__(self) -> None:
        self.id = self.id.strip().lower()
        self.name = self.name.strip()
        self.virtual_name = self.virtual_name.strip()
        if self.position not in VALID_POSITIONS:
            self.position = "right"
        self.encoder = self.encoder.strip().lower()
        if self.encoder not in VALID_ENCODERS:
            self.encoder = "auto"
        if not self.vnc_password:
            self.vnc_password = generate_password()
        if not self.app_name:
            self.app_name = f"Monitor {self.name or self.id}"

    @property
    def output_name(self) -> str:
        return f"Virtual-{self.virtual_name}"

    @property
    def web_ui_port(self) -> int:
        return self.sunshine_port + 1

    @property
    def web_ui_url(self) -> str:
        return f"https://localhost:{self.web_ui_port}"

    @property
    def sunshine_name(self) -> str:
        return f"Sunshine-{self.virtual_name}"

    @property
    def vm_service_name(self) -> str:
        return f"virtual-monitor-{self.id}.service"

    @property
    def sunshine_service_name(self) -> str:
        return f"sunshine-{self.id}.service"

    def config_dir(self, user_config_root: Path | None = None) -> Path:
        root = user_config_root or (Path.home() / ".config")
        return root / f"sunshine-{self.id}"

    def moonlight_address(self, ip: str) -> str:
        if self.sunshine_port == SUNSHINE_DEFAULT_PORT:
            return ip
        return f"{ip}:{self.sunshine_port}"

    @property
    def resolution_str(self) -> str:
        return f"{self.width}x{self.height}"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> MonitorProfile:
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", data["id"])),
            virtual_name=str(data.get("virtual_name", make_virtual_name(data["id"]))),
            width=int(data.get("width", 1920)),
            height=int(data.get("height", 1080)),
            scale=float(data.get("scale", 1.0)),
            sunshine_port=int(data.get("sunshine_port", SUNSHINE_DEFAULT_PORT)),
            vnc_port=int(data.get("vnc_port", VNC_DEFAULT_PORT)),
            vnc_password=str(data.get("vnc_password", "")) or generate_password(),
            legacy_h264_only=bool(data.get("legacy_h264_only", False)),
            autostart=bool(data.get("autostart", True)),
            app_name=str(data.get("app_name", "")),
            position=str(data.get("position", "right")),
            encoder=str(data.get("encoder", "auto")),
        )


@dataclass
class AppSettings:
    minimize_to_tray: bool = True
    app_autostart: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> AppSettings:
        if not isinstance(data, dict):
            return cls()
        return cls(
            minimize_to_tray=bool(data.get("minimize_to_tray", True)),
            app_autostart=bool(data.get("app_autostart", False)),
        )


@dataclass
class MonitorStatus:
    vm_state: str = "inactive"
    sunshine_state: str = "inactive"
    vm_enabled: bool = False
    sunshine_enabled: bool = False

    @property
    def is_running(self) -> bool:
        return self.vm_state == "active" and self.sunshine_state == "active"

    @property
    def is_any_active(self) -> bool:
        return self.vm_state in ("active", "activating") or self.sunshine_state in (
            "active",
            "activating",
        )

    @property
    def is_failed(self) -> bool:
        return self.vm_state == "failed" or self.sunshine_state == "failed"

    @property
    def is_enabled(self) -> bool:
        return self.vm_enabled and self.sunshine_enabled

    @property
    def summary_label(self) -> str:
        if self.is_running:
            return "Activo"
        if self.is_failed:
            return "Error"
        if self.is_any_active:
            return "Parcial"
        return "Detenido"


def allocate_next_ports(existing: list[MonitorProfile]) -> tuple[int, int]:
    """Return the next non-overlapping (sunshine_port, vnc_port) pair."""
    sunshine_port = SUNSHINE_DEFAULT_PORT
    while any(
        abs(sunshine_port - p.sunshine_port) < SUNSHINE_PORT_BLOCK_RADIUS
        for p in existing
    ):
        sunshine_port += SUNSHINE_PORT_STEP

    used_vnc = {p.vnc_port for p in existing}
    vnc_port = VNC_DEFAULT_PORT
    while vnc_port in used_vnc:
        vnc_port += 1

    return sunshine_port, vnc_port


def validate_profile(
    profile: MonitorProfile,
    existing: list[MonitorProfile],
    editing_id: str | None = None,
) -> list[str]:
    """Validate profile fields and uniqueness against existing profiles."""
    errors: list[str] = []

    if not profile.name:
        errors.append("El nombre visible no puede estar vacío.")

    if not ID_PATTERN.match(profile.id):
        errors.append(
            "El identificador (slug) debe empezar por letra/número y contener solo a-z, 0-9, '-' o '_' (máx. 32)."
        )

    if not VIRTUAL_NAME_PATTERN.match(profile.virtual_name):
        errors.append(
            "El nombre de salida virtual debe contener solo letras, números, '-' o '_' (sin espacios, máx. 32)."
        )

    if not (640 <= profile.width <= 4096):
        errors.append("El ancho debe estar entre 640 y 4096 píxeles.")
    if not (480 <= profile.height <= 2160):
        errors.append("El alto debe estar entre 480 y 2160 píxeles.")
    if not (0.5 <= profile.scale <= 3.0):
        errors.append("La escala debe estar entre 0.5 y 3.0.")

    if not (1030 <= profile.sunshine_port <= 65400):
        errors.append("El puerto base de Sunshine debe estar entre 1030 y 65400.")
    if not (1025 <= profile.vnc_port <= 65500):
        errors.append("El puerto interno de krfb debe estar entre 1025 y 65500.")

    for other in existing:
        if editing_id is not None and other.id == editing_id:
            continue
        if other.id == profile.id:
            errors.append(f"Ya existe un monitor con el ID '{profile.id}'.")
        if other.virtual_name.lower() == profile.virtual_name.lower():
            errors.append(
                f"Ya existe un monitor con la salida virtual '{other.output_name}'."
            )
        if abs(other.sunshine_port - profile.sunshine_port) < SUNSHINE_PORT_BLOCK_RADIUS:
            errors.append(
                f"El puerto Sunshine {profile.sunshine_port} colisiona con '{other.name}' "
                f"(puerto {other.sunshine_port}; deben separarse al menos {SUNSHINE_PORT_BLOCK_RADIUS} puertos)."
            )
        if other.vnc_port == profile.vnc_port:
            errors.append(
                f"El puerto interno {profile.vnc_port} ya lo usa '{other.name}'."
            )

    return errors
