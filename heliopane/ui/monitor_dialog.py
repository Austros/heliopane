from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
)

from ..models import (
    ENCODER_CHOICES,
    MonitorProfile,
    POSITION_CHOICES,
    RESOLUTION_PRESETS,
    allocate_next_ports,
    generate_password,
    make_virtual_name,
    slugify,
    validate_profile,
)


class MonitorDialog(QDialog):
    """Create or Edit dialog for a MonitorProfile."""

    def __init__(
        self,
        existing_profiles: list[MonitorProfile],
        profile: MonitorProfile | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.existing_profiles = existing_profiles
        self.editing_profile = profile
        self.is_edit = profile is not None
        self._id_manually_edited = self.is_edit
        self._vname_manually_edited = self.is_edit
        self._appname_manually_edited = self.is_edit

        self.setWindowTitle(
            f"Editar monitor — {profile.name}" if self.is_edit else "Nuevo monitor virtual"
        )
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # --- Basic section ---
        basic_group = QGroupBox("Configuración principal")
        basic_form = QFormLayout(basic_group)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Ej: Cliente Izquierdo, Pantalla Auxiliar, Cliente 4:3...")
        self.name_edit.textChanged.connect(self._on_name_changed)
        basic_form.addRow("Nombre del cliente:", self.name_edit)

        self.preset_combo = QComboBox()
        for label, w, h in RESOLUTION_PRESETS:
            self.preset_combo.addItem(label, (w, h))
        self.preset_combo.addItem("Personalizada", None)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        basic_form.addRow("Resolución rápida:", self.preset_combo)

        res_row = QHBoxLayout()
        self.width_spin = QSpinBox()
        self.width_spin.setRange(640, 4096)
        self.width_spin.setSingleStep(16)
        self.height_spin = QSpinBox()
        self.height_spin.setRange(480, 2160)
        self.height_spin.setSingleStep(16)
        self.scale_spin = QDoubleSpinBox()
        self.scale_spin.setRange(0.5, 3.0)
        self.scale_spin.setSingleStep(0.25)
        self.scale_spin.setDecimals(2)
        res_row.addWidget(self.width_spin)
        res_row.addWidget(QLabel("×"))
        res_row.addWidget(self.height_spin)
        res_row.addSpacing(12)
        res_row.addWidget(QLabel("Escala:"))
        res_row.addWidget(self.scale_spin)
        basic_form.addRow("Ancho × Alto:", res_row)

        self.position_combo = QComboBox()
        for code, label in POSITION_CHOICES:
            self.position_combo.addItem(label, code)
        basic_form.addRow("Posición (respecto al servidor):", self.position_combo)

        self.legacy_cb = QCheckBox(
            "Modo cliente antiguo (solo H.264 — desactiva HEVC y AV1)"
        )
        basic_form.addRow("", self.legacy_cb)

        self.autostart_cb = QCheckBox("Iniciar automáticamente con la sesión")
        basic_form.addRow("", self.autostart_cb)

        self.start_now_cb = QCheckBox("Activar monitor y servidor Sunshine al guardar")
        self.start_now_cb.setChecked(True)
        if not self.is_edit:
            basic_form.addRow("", self.start_now_cb)

        layout.addWidget(basic_group)

        # --- Advanced section ---
        adv_group = QGroupBox("Opciones avanzadas (identificadores y puertos)")
        adv_form = QFormLayout(adv_group)

        self.id_edit = QLineEdit()
        self.id_edit.setPlaceholderText("ej: cliente3")
        self.id_edit.textEdited.connect(self._mark_id_manual)
        if self.is_edit:
            self.id_edit.setEnabled(False)
            self.id_edit.setToolTip(
                "El ID no se modifica al editar para conservar emparejamientos y credenciales."
            )
        adv_form.addRow("ID interno (slug):", self.id_edit)

        self.vname_edit = QLineEdit()
        self.vname_edit.setPlaceholderText("ej: Cliente3 (creará Virtual-Cliente3)")
        self.vname_edit.textEdited.connect(self._mark_vname_manual)
        adv_form.addRow("Salida virtual KWin:", self.vname_edit)

        self.appname_edit = QLineEdit()
        self.appname_edit.setPlaceholderText("Nombre que aparece en el cliente Moonlight")
        self.appname_edit.textEdited.connect(self._mark_appname_manual)
        adv_form.addRow("Nombre en Moonlight:", self.appname_edit)

        port_row = QHBoxLayout()
        self.sunshine_port_spin = QSpinBox()
        self.sunshine_port_spin.setRange(1030, 65400)
        self.sunshine_port_spin.valueChanged.connect(self._update_web_port_hint)
        self.web_port_hint = QLabel()
        port_row.addWidget(self.sunshine_port_spin)
        port_row.addWidget(self.web_port_hint)
        port_row.addStretch(1)
        adv_form.addRow("Puerto base Sunshine:", port_row)

        self.vnc_port_spin = QSpinBox()
        self.vnc_port_spin.setRange(1025, 65500)
        adv_form.addRow("Puerto interno krfb:", self.vnc_port_spin)

        self.encoder_combo = QComboBox()
        for code, label in ENCODER_CHOICES:
            self.encoder_combo.addItem(label, code)
        adv_form.addRow("Encoder de vídeo:", self.encoder_combo)

        layout.addWidget(adv_group)

        # --- Error message ---
        self.error_label = QLabel()
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #e74c3c; font-weight: bold;")
        self.error_label.hide()
        layout.addWidget(self.error_label)

        # --- Buttons ---
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Guardar")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._populate_initial()

    def _populate_initial(self) -> None:
        if self.editing_profile is not None:
            p = self.editing_profile
            self.name_edit.setText(p.name)
            self.id_edit.setText(p.id)
            self.vname_edit.setText(p.virtual_name)
            self.appname_edit.setText(p.app_name)
            self.width_spin.setValue(p.width)
            self.height_spin.setValue(p.height)
            self.scale_spin.setValue(p.scale)
            self.legacy_cb.setChecked(p.legacy_h264_only)
            self.autostart_cb.setChecked(p.autostart)
            self.sunshine_port_spin.setValue(p.sunshine_port)
            self.vnc_port_spin.setValue(p.vnc_port)
            self._select_position(p.position)
            self._select_encoder(p.encoder)
            self._select_matching_preset(p.width, p.height)
        else:
            sun_port, vnc_port = allocate_next_ports(self.existing_profiles)
            next_num = len(self.existing_profiles) + 1
            self.name_edit.setText(f"Cliente {next_num}")
            self.width_spin.setValue(1920)
            self.height_spin.setValue(1080)
            self.scale_spin.setValue(1.0)
            self.legacy_cb.setChecked(False)
            self.autostart_cb.setChecked(True)
            self.sunshine_port_spin.setValue(sun_port)
            self.vnc_port_spin.setValue(vnc_port)
            self._select_position("right")
            self._select_encoder("auto")
            self._select_matching_preset(1920, 1080)

        self._update_web_port_hint(self.sunshine_port_spin.value())

    def _select_position(self, code: str) -> None:
        for i in range(self.position_combo.count()):
            if self.position_combo.itemData(i) == code:
                self.position_combo.setCurrentIndex(i)
                return

    def _select_encoder(self, code: str) -> None:
        for i in range(self.encoder_combo.count()):
            if self.encoder_combo.itemData(i) == code:
                self.encoder_combo.setCurrentIndex(i)
                return

    def _select_matching_preset(self, width: int, height: int) -> None:
        self.preset_combo.blockSignals(True)
        matched = False
        for i in range(self.preset_combo.count()):
            data = self.preset_combo.itemData(i)
            if data == (width, height):
                self.preset_combo.setCurrentIndex(i)
                matched = True
                break
        if not matched:
            self.preset_combo.setCurrentIndex(self.preset_combo.count() - 1)
        self.preset_combo.blockSignals(False)

    def _on_preset_changed(self, index: int) -> None:
        data = self.preset_combo.itemData(index)
        if data is not None:
            w, h = data
            self.width_spin.setValue(w)
            self.height_spin.setValue(h)

    def _on_name_changed(self, text: str) -> None:
        if not self._id_manually_edited:
            self.id_edit.setText(slugify(text))
        if not self._vname_manually_edited:
            self.vname_edit.setText(make_virtual_name(text))
        if not self._appname_manually_edited:
            clean = text.strip()
            self.appname_edit.setText(f"Monitor {clean}" if clean else "Desktop")

    def _mark_id_manual(self) -> None:
        self._id_manually_edited = True

    def _mark_vname_manual(self) -> None:
        self._vname_manually_edited = True

    def _mark_appname_manual(self) -> None:
        self._appname_manually_edited = True

    def _update_web_port_hint(self, port: int) -> None:
        self.web_port_hint.setText(f"(Panel Web: https://localhost:{port + 1})")

    def build_profile(self) -> MonitorProfile:
        password = (
            self.editing_profile.vnc_password
            if self.editing_profile is not None
            else generate_password()
        )
        return MonitorProfile(
            id=self.id_edit.text().strip().lower(),
            name=self.name_edit.text().strip(),
            virtual_name=self.vname_edit.text().strip(),
            width=self.width_spin.value(),
            height=self.height_spin.value(),
            scale=round(self.scale_spin.value(), 2),
            sunshine_port=self.sunshine_port_spin.value(),
            vnc_port=self.vnc_port_spin.value(),
            vnc_password=password,
            legacy_h264_only=self.legacy_cb.isChecked(),
            autostart=self.autostart_cb.isChecked(),
            app_name=self.appname_edit.text().strip(),
            position=str(self.position_combo.currentData() or "right"),
            encoder=str(self.encoder_combo.currentData() or "auto"),
        )

    @property
    def should_start_now(self) -> bool:
        return (not self.is_edit) and self.start_now_cb.isChecked()

    def _on_accept(self) -> None:
        candidate = self.build_profile()
        editing_id = self.editing_profile.id if self.editing_profile else None
        errors = validate_profile(candidate, self.existing_profiles, editing_id=editing_id)
        if errors:
            self.error_label.setText("\n".join(f"• {e}" for e in errors))
            self.error_label.show()
            return
        self.error_label.hide()
        self.accept()
