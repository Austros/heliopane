from __future__ import annotations

import argparse
import sys

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from .store import MonitorStore
from .systemd_backend import SystemdSunshineBackend
from .ui.main_window import MainWindow

IPC_SERVER_NAME = "tablet-monitors-manager-ipc"


def _notify_running_instance() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(IPC_SERVER_NAME)
    if sock.waitForConnected(250):
        sock.write(b"RAISE")
        sock.flush()
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Virtual Monitors Manager")
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="Iniciar minimizada en la bandeja del sistema",
    )
    args = parser.parse_args(argv)

    app = QApplication(sys.argv)
    app.setApplicationName("Virtual Monitors Manager")
    app.setDesktopFileName("tablet-monitors-manager")
    app.setQuitOnLastWindowClosed(False)

    if _notify_running_instance():
        return 0

    QLocalServer.removeServer(IPC_SERVER_NAME)
    ipc_server = QLocalServer()
    ipc_server.listen(IPC_SERVER_NAME)

    store = MonitorStore()
    backend = SystemdSunshineBackend()
    window = MainWindow(store=store, backend=backend)

    def _on_new_connection() -> None:
        client = ipc_server.nextPendingConnection()
        if client is not None:
            client.waitForReadyRead(200)
            client.readAll()
            client.disconnectFromServer()
            window.show_and_raise()

    ipc_server.newConnection.connect(_on_new_connection)

    if not args.minimized or window.tray_icon is None:
        window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
