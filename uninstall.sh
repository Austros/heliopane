#!/usr/bin/env bash
set -euo pipefail

BIN_DIR="${HOME}/.local/bin"
APP_DIR="${HOME}/.local/share/applications"
SYSTEMD_DIR="${HOME}/.config/systemd/user"
AUTOSTART_DIR="${HOME}/.config/autostart"

systemctl --user disable --now heliopane-layout.service 2>/dev/null || true
rm -f \
  "${BIN_DIR}/heliopane" \
  "${BIN_DIR}/heliopane-ctl" \
  "${APP_DIR}/heliopane.desktop" \
  "${AUTOSTART_DIR}/heliopane.desktop" \
  "${SYSTEMD_DIR}/heliopane-layout.service"

systemctl --user daemon-reload 2>/dev/null || true
update-desktop-database "$APP_DIR" 2>/dev/null || true

echo "🗑️  Lanzadores y servicio de autoalineación de HelioPane eliminados."
echo "   Nota: Tus perfiles en ~/.config/heliopane y tus instancias de Sunshine se conservaron."
