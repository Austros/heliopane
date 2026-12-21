#!/usr/bin/env bash
set -euo pipefail

BIN_DIR="${HOME}/.local/bin"
APP_DIR="${HOME}/.local/share/applications"
SYSTEMD_DIR="${HOME}/.config/systemd/user"
AUTOSTART_DIR="${HOME}/.config/autostart"

systemctl --user disable --now tablet-monitors-layout.service 2>/dev/null || true
rm -f \
  "${BIN_DIR}/tablet-monitors-manager" \
  "${BIN_DIR}/tablets-monitors" \
  "${APP_DIR}/tablet-monitors-manager.desktop" \
  "${AUTOSTART_DIR}/tablet-monitors-manager.desktop" \
  "${SYSTEMD_DIR}/tablet-monitors-layout.service"

systemctl --user daemon-reload 2>/dev/null || true
update-desktop-database "$APP_DIR" 2>/dev/null || true

echo "🗑️  Lanzadores y servicio de autoalineación eliminados."
echo "   Nota: Tus perfiles en ~/.config/tablet-monitors-manager y tus instancias de Sunshine se conservaron."
