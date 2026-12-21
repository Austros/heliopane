from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QCloseEvent, QDesktopServices, QFont, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSystemTrayIcon,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..models import MonitorProfile, MonitorStatus
from ..store import MonitorStore
from ..systemd_backend import SystemdSunshineBackend
from .log_dialog import LogDialog
from .monitor_card import MonitorCard
from .monitor_dialog import MonitorDialog


class MainWindow(QMainWindow):
    """Main window for Virtual Monitors Manager."""

    def __init__(
        self,
        store: MonitorStore,
        backend: SystemdSunshineBackend,
        exec_path: str | None = None,
    ) -> None:
        super().__init__()
        self.store = store
        self.backend = backend
        self.exec_path = exec_path or str(Path.home() / ".local" / "bin" / "tablet-monitors-manager")
        self._force_quit = False
        self._cards: dict[str, MonitorCard] = {}
        self._local_ip = "127.0.0.1"

        self.setWindowTitle("Virtual Monitors Manager")
        self.setWindowIcon(QIcon.fromTheme("video-display"))
        self.resize(920, 620)

        self._build_ui()
        self._build_tray()

        self.store.load()
        self._rebuild_cards()
        self.refresh_status()

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(3000)
        self._poll_timer.timeout.connect(self._on_poll_tick)
        self._poll_timer.start()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(16, 14, 16, 10)
        main_layout.setSpacing(12)

        # --- Header row ---
        header = QHBoxLayout()
        header.setSpacing(10)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Servidor de Monitores Virtuales & Sunshine")
        tfont = QFont()
        tfont.setPointSize(14)
        tfont.setBold(True)
        title.setFont(tfont)

        ip_row = QHBoxLayout()
        ip_row.setSpacing(6)
        self.ip_label = QLabel("IP local: detectando…")
        self.copy_ip_btn = QPushButton("Copiar")
        self.copy_ip_btn.setMaximumHeight(24)
        self.copy_ip_btn.clicked.connect(
            lambda: self._copy_text(self._local_ip, f"IP {self._local_ip} copiada")
        )
        ip_row.addWidget(self.ip_label)
        ip_row.addWidget(self.copy_ip_btn)
        ip_row.addStretch(1)

        title_col.addWidget(title)
        title_col.addLayout(ip_row)
        header.addLayout(title_col, 1)

        # Global action buttons
        self.start_all_btn = QPushButton("Iniciar todos")
        self.start_all_btn.setIcon(QIcon.fromTheme("media-playback-start"))
        self.start_all_btn.clicked.connect(self._start_all)

        self.stop_all_btn = QPushButton("Detener todos")
        self.stop_all_btn.setIcon(QIcon.fromTheme("media-playback-stop"))
        self.stop_all_btn.clicked.connect(self._stop_all)

        self.new_btn = QPushButton("Nuevo monitor")
        self.new_btn.setIcon(QIcon.fromTheme("list-add"))
        self.new_btn.clicked.connect(self._create_monitor)

        self.align_btn = QPushButton("Alinear")
        self.align_btn.setIcon(QIcon.fromTheme("view-grid"))
        self.align_btn.setToolTip(
            "Colocar automáticamente los monitores activos según su posición (Izquierda / Derecha)"
        )
        self.align_btn.clicked.connect(self._align_displays)

        self.kde_screen_btn = QPushButton("Pantallas KDE")
        self.kde_screen_btn.setIcon(QIcon.fromTheme("preferences-desktop-display"))
        self.kde_screen_btn.setToolTip(
            "Abrir Preferencias de Pantalla de KDE para organizar el servidor y los clientes"
        )
        self.kde_screen_btn.clicked.connect(self._open_kde_displays)

        self.settings_btn = QToolButton()
        self.settings_btn.setText("Opciones")
        self.settings_btn.setIcon(QIcon.fromTheme("configure"))
        self.settings_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.settings_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._build_settings_menu()

        for widget in (
            self.start_all_btn,
            self.stop_all_btn,
            self.new_btn,
            self.align_btn,
            self.kde_screen_btn,
            self.settings_btn,
        ):
            header.addWidget(widget)

        main_layout.addLayout(header)

        # --- Scrollable cards container ---
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        self.cards_container = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_container)
        self.cards_layout.setContentsMargins(0, 4, 0, 4)
        self.cards_layout.setSpacing(10)
        self.cards_layout.addStretch(1)

        self.empty_label = QLabel(
            "No hay monitores virtuales configurados.\nPulsa «Nuevo monitor» para crear tu primera salida para un cliente."
        )
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setStyleSheet("color: gray; padding: 40px; font-size: 11pt;")
        self.cards_layout.insertWidget(0, self.empty_label)

        self.scroll.setWidget(self.cards_container)
        main_layout.addWidget(self.scroll, 1)

        self.statusBar().showMessage("Listo.")

    def _build_settings_menu(self) -> None:
        menu = QMenu(self)

        self.minimize_tray_action = QAction("Minimizar a bandeja al cerrar", self)
        self.minimize_tray_action.setCheckable(True)
        self.minimize_tray_action.toggled.connect(self._on_minimize_tray_toggled)
        menu.addAction(self.minimize_tray_action)

        self.app_autostart_action = QAction(
            "Iniciar esta app en bandeja con el sistema", self
        )
        self.app_autostart_action.setCheckable(True)
        self.app_autostart_action.toggled.connect(self._on_app_autostart_toggled)
        menu.addAction(self.app_autostart_action)

        menu.addSeparator()

        refresh_action = QAction("Actualizar ahora", self)
        refresh_action.setIcon(QIcon.fromTheme("view-refresh"))
        refresh_action.triggered.connect(self.refresh_status)
        menu.addAction(refresh_action)

        quit_action = QAction("Salir de la aplicación", self)
        quit_action.setIcon(QIcon.fromTheme("application-exit"))
        quit_action.triggered.connect(self.quit_app)
        menu.addAction(quit_action)

        self.settings_btn.setMenu(menu)

    def _sync_settings_menu(self) -> None:
        self.minimize_tray_action.blockSignals(True)
        self.minimize_tray_action.setChecked(self.store.settings.minimize_to_tray)
        self.minimize_tray_action.blockSignals(False)

        self.app_autostart_action.blockSignals(True)
        self.app_autostart_action.setChecked(self.store.settings.app_autostart)
        self.app_autostart_action.blockSignals(False)

    def _build_tray(self) -> None:
        self.tray_icon: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        tray = QSystemTrayIcon(QIcon.fromTheme("video-display"), self)
        tray.setToolTip("Virtual Monitors Manager")
        tray.activated.connect(self._on_tray_activated)
        self.tray_icon = tray
        self._rebuild_tray_menu()
        tray.show()

    def _rebuild_tray_menu(self) -> None:
        if self.tray_icon is None:
            return
        menu = QMenu(self)

        show_action = QAction("Mostrar ventana", self)
        show_action.triggered.connect(self.show_and_raise)
        menu.addAction(show_action)

        menu.addSeparator()

        start_all = QAction("Iniciar todos", self)
        start_all.setIcon(QIcon.fromTheme("media-playback-start"))
        start_all.triggered.connect(self._start_all)
        menu.addAction(start_all)

        stop_all = QAction("Detener todos", self)
        stop_all.setIcon(QIcon.fromTheme("media-playback-stop"))
        stop_all.triggered.connect(self._stop_all)
        menu.addAction(stop_all)

        if self.store.profiles:
            web_menu = menu.addMenu("Abrir panel web")
            for p in self.store.profiles:
                act = QAction(f"{p.name} (:{p.web_ui_port})", self)
                act.triggered.connect(
                    lambda _checked=False, pid=p.id: self._open_web_ui(pid)
                )
                web_menu.addAction(act)

        kde_act = QAction("Ajustes de pantalla KDE", self)
        kde_act.triggered.connect(self._open_kde_displays)
        menu.addAction(kde_act)

        menu.addSeparator()

        quit_act = QAction("Salir", self)
        quit_act.setIcon(QIcon.fromTheme("application-exit"))
        quit_act.triggered.connect(self.quit_app)
        menu.addAction(quit_act)

        self.tray_icon.setContextMenu(menu)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            if self.isVisible() and not self.isMinimized():
                self.hide()
            else:
                self.show_and_raise()

    def show_and_raise(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.refresh_status()

    def quit_app(self) -> None:
        self._force_quit = True
        if self.tray_icon is not None:
            self.tray_icon.hide()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        if (
            not self._force_quit
            and self.store.settings.minimize_to_tray
            and self.tray_icon is not None
            and self.tray_icon.isVisible()
        ):
            event.ignore()
            self.hide()
            return
        event.accept()
        if not self._force_quit:
            self.quit_app()

    # --- Cards & Status ---

    def _rebuild_cards(self) -> None:
        for card in self._cards.values():
            self.cards_layout.removeWidget(card)
            card.deleteLater()
        self._cards.clear()

        self._sync_settings_menu()
        self.empty_label.setVisible(len(self.store.profiles) == 0)

        for idx, profile in enumerate(self.store.profiles):
            card = MonitorCard(profile, self._local_ip, self.cards_container)
            card.toggle_requested.connect(self._toggle_monitor)
            card.restart_requested.connect(self._restart_monitor)
            card.open_web_requested.connect(self._open_web_ui)
            card.reset_creds_requested.connect(self._reset_credentials)
            card.logs_requested.connect(self._show_logs)
            card.edit_requested.connect(self._edit_monitor)
            card.delete_requested.connect(self._delete_monitor)
            card.autostart_toggled.connect(self._set_monitor_autostart)
            card.copy_address_requested.connect(
                lambda addr: self._copy_text(addr, f"Dirección '{addr}' copiada para Moonlight")
            )
            self.cards_layout.insertWidget(idx, card)
            self._cards[profile.id] = card

        self._rebuild_tray_menu()

    def _on_poll_tick(self) -> None:
        if self.isVisible():
            self.refresh_status()

    def refresh_status(self) -> None:
        ips = self.backend.get_local_ips()
        self._local_ip = ips[0] if ips else "127.0.0.1"
        host_local = self.backend.get_hostname_local()
        self.ip_label.setText(
            f"Servidor: <b>{host_local}</b> · IP: <b>{self._local_ip}</b>"
        )

        statuses = self.backend.get_all_statuses(self.store.profiles)
        running_count = 0
        for profile in self.store.profiles:
            st = statuses.get(profile.id, MonitorStatus())
            if st.is_running:
                running_count += 1
            card = self._cards.get(profile.id)
            if card is not None:
                card.update_view(profile, st, self._local_ip)

        if self.tray_icon is not None:
            total = len(self.store.profiles)
            self.tray_icon.setToolTip(
                f"Virtual Monitors Manager ({running_count}/{total} activos)"
            )

    # --- Monitor CRUD & Service Actions ---

    def _toggle_monitor(self, profile_id: str, should_start: bool) -> None:
        profile = self.store.get(profile_id)
        if not profile:
            return
        if should_start:
            self.backend.start_monitor(profile)
            self.statusBar().showMessage(f"Iniciando {profile.name}…", 4000)
            QTimer.singleShot(1800, self._align_displays_silent)
        else:
            self.backend.stop_monitor(profile)
            self.statusBar().showMessage(f"{profile.name} detenido.", 4000)
            QTimer.singleShot(1000, self._align_displays_silent)
        QTimer.singleShot(800, self.refresh_status)

    def _restart_monitor(self, profile_id: str) -> None:
        profile = self.store.get(profile_id)
        if not profile:
            return
        self.backend.restart_monitor(profile)
        self.statusBar().showMessage(f"Reiniciando {profile.name}…", 4000)
        QTimer.singleShot(1200, self.refresh_status)
        QTimer.singleShot(2000, self._align_displays_silent)

    def _start_all(self) -> None:
        self.backend.start_all(self.store.profiles)
        self.statusBar().showMessage("Iniciando todos los monitores…", 4000)
        QTimer.singleShot(1000, self.refresh_status)
        QTimer.singleShot(2200, self._align_displays_silent)

    def _stop_all(self) -> None:
        self.backend.stop_all(self.store.profiles)
        self.statusBar().showMessage("Todos los monitores detenidos.", 4000)
        QTimer.singleShot(800, self.refresh_status)

    def _set_monitor_autostart(self, profile_id: str, enabled: bool) -> None:
        profile = self.store.get(profile_id)
        if not profile:
            return
        profile.autostart = enabled
        self.store.upsert(profile)
        self.backend.set_autostart(profile, enabled)
        state_txt = "activado" if enabled else "desactivado"
        self.statusBar().showMessage(
            f"Inicio automático {state_txt} para {profile.name}.", 4000
        )
        self.refresh_status()

    def _open_web_ui(self, profile_id: str) -> None:
        profile = self.store.get(profile_id)
        if not profile:
            return
        QDesktopServices.openUrl(QUrl(profile.web_ui_url))
        self.statusBar().showMessage(f"Abriendo {profile.web_ui_url}…", 3000)

    def _reset_credentials(self, profile_id: str) -> None:
        profile = self.store.get(profile_id)
        if not profile:
            return

        msg = QMessageBox(self)
        msg.setWindowTitle("Resetear contraseña web")
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setText(
            f"¿Quieres resetear el usuario y contraseña del panel web de «{profile.name}» "
            f"({profile.web_ui_url})?"
        )
        msg.setInformativeText(
            "Después podrás crear unas credenciales nuevas recargando el panel web."
        )
        also_pairings = QCheckBox("Borrar también clientes emparejados (sunshine_state.json)")
        msg.setCheckBox(also_pairings)
        msg.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
        )
        msg.button(QMessageBox.StandardButton.Yes).setText("Resetear")
        msg.button(QMessageBox.StandardButton.Cancel).setText("Cancelar")

        if msg.exec() == QMessageBox.StandardButton.Yes:
            self.backend.reset_web_credentials(
                profile, reset_pairings=also_pairings.isChecked()
            )
            self.statusBar().showMessage(
                f"Credenciales de {profile.name} reseteadas. Recarga {profile.web_ui_url}.",
                6000,
            )
            QTimer.singleShot(1200, self.refresh_status)

    def _show_logs(self, profile_id: str) -> None:
        profile = self.store.get(profile_id)
        if not profile:
            return
        dlg = LogDialog(profile, self.backend, self)
        dlg.exec()

    def _create_monitor(self) -> None:
        dlg = MonitorDialog(self.store.profiles, profile=None, parent=self)
        if dlg.exec() == MonitorDialog.DialogCode.Accepted:
            profile = dlg.build_profile()
            self.store.upsert(profile)
            self.backend.apply_profile(
                profile, restart_if_running=False, start_now=dlg.should_start_now
            )
            self._rebuild_cards()
            self.statusBar().showMessage(
                f"Monitor «{profile.name}» creado (puerto {profile.sunshine_port}).", 5000
            )
            QTimer.singleShot(1200, self.refresh_status)
            if dlg.should_start_now:
                QTimer.singleShot(2200, self._align_displays_silent)

    def _edit_monitor(self, profile_id: str) -> None:
        existing = self.store.get(profile_id)
        if not existing:
            return
        dlg = MonitorDialog(self.store.profiles, profile=existing, parent=self)
        if dlg.exec() == MonitorDialog.DialogCode.Accepted:
            updated = dlg.build_profile()
            self.store.upsert(updated)
            self.backend.apply_profile(updated, restart_if_running=True)
            self._rebuild_cards()
            self.statusBar().showMessage(f"Monitor «{updated.name}» actualizado.", 5000)
            QTimer.singleShot(1200, self.refresh_status)
            QTimer.singleShot(2200, self._align_displays_silent)

    def _delete_monitor(self, profile_id: str) -> None:
        profile = self.store.get(profile_id)
        if not profile:
            return
        reply = QMessageBox.warning(
            self,
            "Eliminar monitor",
            f"¿Seguro que quieres eliminar «{profile.name}» ({profile.output_name})?\n\n"
            "Se detendrán y borrarán sus servicios systemd y su configuración de Sunshine.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.backend.delete_profile(profile)
            self.store.remove(profile.id)
            self._rebuild_cards()
            self.statusBar().showMessage(f"Monitor «{profile.name}» eliminado.", 5000)
            self.refresh_status()

    # --- Settings & Utilities ---

    def _on_minimize_tray_toggled(self, checked: bool) -> None:
        self.store.settings.minimize_to_tray = checked
        self.store.save()

    def _on_app_autostart_toggled(self, checked: bool) -> None:
        self.store.settings.app_autostart = checked
        self.store.save()
        self.backend.set_app_autostart(checked, self.exec_path)
        msg = (
            "La mini-app se iniciará en la bandeja al arrancar sesión."
            if checked
            else "Inicio automático de la mini-app desactivado."
        )
        self.statusBar().showMessage(msg, 4000)

    def _align_displays_silent(self) -> None:
        self.backend.apply_display_layout(self.store.profiles)

    def _align_displays(self) -> None:
        positions = self.backend.apply_display_layout(self.store.profiles)
        if positions:
            summary = " · ".join(f"{k}@({x},{y})" for k, (x, y) in positions.items())
            self.statusBar().showMessage(f"Pantallas alineadas: {summary}", 5000)
        else:
            self.statusBar().showMessage("No hay monitores virtuales activos para alinear.", 4000)

    def _open_kde_displays(self) -> None:
        if self.backend.open_kde_display_settings():
            self.statusBar().showMessage("Abriendo Preferencias de Pantalla de KDE…", 3000)
        else:
            QMessageBox.information(
                self,
                "Pantallas KDE",
                "No se pudo lanzar kcmshell6. Abre Preferencias del sistema → Pantalla y monitor.",
            )

    def _copy_text(self, text: str, feedback: str) -> None:
        QGuiApplication.clipboard().setText(text)
        self.statusBar().showMessage(feedback, 3500)
