from __future__ import annotations

from PySide6.QtGui import QFontDatabase, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
)

from ..models import MonitorProfile
from ..systemd_backend import SystemdSunshineBackend


class LogDialog(QDialog):
    """Displays Sunshine and krfb-virtualmonitor logs for a monitor."""

    def __init__(
        self,
        profile: MonitorProfile,
        backend: SystemdSunshineBackend,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.profile = profile
        self.backend = backend

        self.setWindowTitle(f"Logs — {profile.name} ({profile.output_name})")
        self.resize(780, 480)

        layout = QVBoxLayout(self)

        self.tabs = QTabWidget()
        mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)

        self.sunshine_view = QPlainTextEdit()
        self.sunshine_view.setReadOnly(True)
        self.sunshine_view.setFont(mono)

        self.vm_view = QPlainTextEdit()
        self.vm_view.setReadOnly(True)
        self.vm_view.setFont(mono)

        self.tabs.addTab(self.sunshine_view, "Sunshine (sunshine.log)")
        self.tabs.addTab(self.vm_view, f"Monitor Virtual ({profile.vm_service_name})")
        layout.addWidget(self.tabs)

        btn_row = QHBoxLayout()
        refresh_btn = QPushButton("Actualizar")
        refresh_btn.setIcon(QIcon.fromTheme("view-refresh"))
        refresh_btn.clicked.connect(self.refresh)

        copy_btn = QPushButton("Copiar pestaña actual")
        copy_btn.setIcon(QIcon.fromTheme("edit-copy"))
        copy_btn.clicked.connect(self._copy_current)

        close_btn = QPushButton("Cerrar")
        close_btn.clicked.connect(self.accept)

        btn_row.addWidget(refresh_btn)
        btn_row.addWidget(copy_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        self.refresh()

    def refresh(self) -> None:
        sun_log, vm_log = self.backend.read_logs(self.profile)
        self.sunshine_view.setPlainText(sun_log)
        self.vm_view.setPlainText(vm_log)
        self.sunshine_view.verticalScrollBar().setValue(
            self.sunshine_view.verticalScrollBar().maximum()
        )
        self.vm_view.verticalScrollBar().setValue(
            self.vm_view.verticalScrollBar().maximum()
        )

    def _copy_current(self) -> None:
        widget = self.tabs.currentWidget()
        if isinstance(widget, QPlainTextEdit):
            QGuiApplication.clipboard().setText(widget.toPlainText())
