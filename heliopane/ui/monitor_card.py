from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from ..models import MonitorProfile, MonitorStatus


class MonitorCard(QFrame):
    """Card widget displaying status and actions for a single virtual monitor + Sunshine pair."""

    toggle_requested = Signal(str, bool)  # (profile_id, should_start)
    restart_requested = Signal(str)
    open_web_requested = Signal(str)
    reset_creds_requested = Signal(str)
    logs_requested = Signal(str)
    edit_requested = Signal(str)
    delete_requested = Signal(str)
    autostart_toggled = Signal(str, bool)
    copy_address_requested = Signal(str)

    def __init__(self, profile: MonitorProfile, local_ip: str, parent=None) -> None:
        super().__init__(parent)
        self.profile = profile
        self.local_ip = local_ip
        self.status = MonitorStatus()

        self.setObjectName("monitorCard")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            """
            #monitorCard {
                border: 1px solid rgba(128, 128, 128, 0.35);
                border-radius: 10px;
                background-color: rgba(128, 128, 128, 0.06);
            }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # --- Top row: Title + output + status pill ---
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        self.title_label = QLabel()
        title_font = QFont()
        title_font.setPointSize(11)
        title_font.setBold(True)
        self.title_label.setFont(title_font)

        self.output_badge = QLabel()
        self.output_badge.setStyleSheet(
            "padding: 2px 8px; border-radius: 6px; "
            "background-color: rgba(128, 128, 128, 0.16); font-size: 9pt;"
        )

        self.pos_badge = QLabel()
        self.pos_badge.setStyleSheet(
            "padding: 2px 8px; border-radius: 6px; "
            "background-color: rgba(52, 152, 219, 0.16); font-size: 9pt;"
        )

        self.status_badge = QLabel()
        self.status_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        top_row.addWidget(self.title_label)
        top_row.addWidget(self.output_badge)
        top_row.addWidget(self.pos_badge)
        top_row.addStretch(1)
        top_row.addWidget(self.status_badge)
        root.addLayout(top_row)

        # --- Middle row: Metadata & Moonlight address ---
        info_row = QHBoxLayout()
        info_row.setSpacing(14)

        self.res_label = QLabel()
        self.codec_label = QLabel()
        self.moonlight_label = QLabel()
        self.moonlight_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        self.copy_btn = QPushButton("Copiar IP")
        self.copy_btn.setIcon(QIcon.fromTheme("edit-copy"))
        self.copy_btn.setToolTip("Copiar dirección del servidor para añadir en el cliente Moonlight")
        self.copy_btn.clicked.connect(
            lambda: self.copy_address_requested.emit(
                self.profile.moonlight_address(self.local_ip)
            )
        )

        info_row.addWidget(self.res_label)
        info_row.addWidget(self.codec_label)
        info_row.addWidget(self.moonlight_label)
        info_row.addWidget(self.copy_btn)
        info_row.addStretch(1)
        root.addLayout(info_row)

        # --- Bottom row: Actions + autostart ---
        actions_row = QHBoxLayout()
        actions_row.setSpacing(6)

        self.toggle_btn = QPushButton("Activar")
        self.toggle_btn.setMinimumWidth(92)
        self.toggle_btn.clicked.connect(self._on_toggle_clicked)

        self.restart_btn = QPushButton("Reiniciar")
        self.restart_btn.setIcon(QIcon.fromTheme("view-refresh"))
        self.restart_btn.clicked.connect(
            lambda: self.restart_requested.emit(self.profile.id)
        )

        self.web_btn = QPushButton("Panel Web")
        self.web_btn.setIcon(QIcon.fromTheme("internet-web-browser"))
        self.web_btn.clicked.connect(
            lambda: self.open_web_requested.emit(self.profile.id)
        )

        self.reset_btn = QPushButton("Reset clave")
        self.reset_btn.setIcon(QIcon.fromTheme("dialog-password"))
        self.reset_btn.setToolTip("Borrar contraseña del panel web y reiniciar Sunshine")
        self.reset_btn.clicked.connect(
            lambda: self.reset_creds_requested.emit(self.profile.id)
        )

        self.logs_btn = QPushButton("Logs")
        self.logs_btn.setIcon(QIcon.fromTheme("text-x-log"))
        self.logs_btn.clicked.connect(lambda: self.logs_requested.emit(self.profile.id))

        self.edit_btn = QPushButton("Editar")
        self.edit_btn.setIcon(QIcon.fromTheme("document-edit"))
        self.edit_btn.clicked.connect(lambda: self.edit_requested.emit(self.profile.id))

        self.delete_btn = QPushButton("Eliminar")
        self.delete_btn.setIcon(QIcon.fromTheme("edit-delete"))
        self.delete_btn.clicked.connect(
            lambda: self.delete_requested.emit(self.profile.id)
        )

        self.autostart_cb = QCheckBox("Iniciar con el sistema")
        self.autostart_cb.setToolTip(
            "Activa o desactiva el arranque automático con tu sesión de KDE"
        )
        self.autostart_cb.toggled.connect(self._on_autostart_toggled)

        for btn in (
            self.toggle_btn,
            self.restart_btn,
            self.web_btn,
            self.reset_btn,
            self.logs_btn,
            self.edit_btn,
            self.delete_btn,
        ):
            btn.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
            actions_row.addWidget(btn)

        actions_row.addStretch(1)
        actions_row.addWidget(self.autostart_cb)
        root.addLayout(actions_row)

        self.update_view(profile, self.status, local_ip)

    def _on_toggle_clicked(self) -> None:
        should_start = not self.status.is_any_active
        self.toggle_requested.emit(self.profile.id, should_start)

    def _on_autostart_toggled(self, checked: bool) -> None:
        self.autostart_toggled.emit(self.profile.id, checked)

    def update_view(
        self,
        profile: MonitorProfile,
        status: MonitorStatus,
        local_ip: str,
    ) -> None:
        self.profile = profile
        self.status = status
        self.local_ip = local_ip

        self.title_label.setText(profile.name)
        self.output_badge.setText(profile.output_name)

        pos_labels = {
            "left": "← Izquierda",
            "right": "Derecha →",
            "top": "↑ Arriba",
            "bottom": "↓ Abajo",
            "auto": "Auto",
        }
        self.pos_badge.setText(pos_labels.get(profile.position, profile.position))

        scale_str = f"{profile.scale:g}x"
        self.res_label.setText(f"🖥 {profile.width}×{profile.height} ({scale_str})")
        codec_txt = (
            "Solo H.264 (cliente antiguo)"
            if profile.legacy_h264_only
            else "H.264 / Auto"
        )
        self.codec_label.setText(f"🎞 {codec_txt}")
        addr = profile.moonlight_address(local_ip)
        self.moonlight_label.setText(
            f"📡 Cliente Moonlight: <b>{addr}</b>  ·  Web: :{profile.web_ui_port}"
        )

        # Status badge styling
        if status.is_running:
            bg, fg, label = "rgba(46, 204, 113, 0.22)", "#2ecc71", "● Activo"
        elif status.is_failed:
            bg, fg, label = "rgba(231, 76, 60, 0.22)", "#e74c3c", "● Error"
        elif status.is_any_active:
            bg, fg, label = "rgba(241, 196, 15, 0.22)", "#f1c40f", "● Parcial"
        else:
            bg, fg, label = "rgba(149, 165, 166, 0.22)", "#95a5a6", "● Detenido"

        self.status_badge.setText(label)
        self.status_badge.setStyleSheet(
            f"padding: 3px 10px; border-radius: 10px; font-weight: bold; "
            f"background-color: {bg}; color: {fg};"
        )
        self.status_badge.setToolTip(
            f"Monitor virtual ({profile.vm_service_name}): {status.vm_state}\n"
            f"Sunshine ({profile.sunshine_service_name}): {status.sunshine_state}"
        )

        if status.is_any_active:
            self.toggle_btn.setText("Detener")
            self.toggle_btn.setIcon(QIcon.fromTheme("media-playback-stop"))
        else:
            self.toggle_btn.setText("Activar")
            self.toggle_btn.setIcon(QIcon.fromTheme("media-playback-start"))

        self.web_btn.setToolTip(f"Abrir {profile.web_ui_url}")

        self.autostart_cb.blockSignals(True)
        self.autostart_cb.setChecked(status.is_enabled)
        self.autostart_cb.blockSignals(False)
