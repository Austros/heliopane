#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
APP_DIR="${HOME}/.local/share/applications"
SYSTEMD_DIR="${HOME}/.config/systemd/user"

mkdir -p "$BIN_DIR" "$APP_DIR" "$SYSTEMD_DIR"

# 1. GUI launcher
cat > "${BIN_DIR}/tablet-monitors-manager" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="${REPO_DIR}\${PYTHONPATH:+:\$PYTHONPATH}"
exec /usr/bin/python3 -m tablet_monitors.app "\$@"
EOF
chmod +x "${BIN_DIR}/tablet-monitors-manager"

# 2. CLI launcher
cat > "${BIN_DIR}/tablets-monitors" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="${REPO_DIR}\${PYTHONPATH:+:\$PYTHONPATH}"
exec /usr/bin/python3 -m tablet_monitors.cli "\$@"
EOF
chmod +x "${BIN_DIR}/tablets-monitors"

# 3. Desktop entry for KDE Application Menu
sed "s|@BIN_DIR@|${BIN_DIR}|g" "${REPO_DIR}/packaging/tablet-monitors-manager.desktop.in" \
  > "${APP_DIR}/tablet-monitors-manager.desktop"
update-desktop-database "$APP_DIR" 2>/dev/null || true

# 4. Auto-alignment systemd user service on login
sed "s|@BIN_DIR@|${BIN_DIR}|g" "${REPO_DIR}/packaging/tablet-monitors-layout.service.in" \
  > "${SYSTEMD_DIR}/tablet-monitors-layout.service"
systemctl --user daemon-reload 2>/dev/null || true
systemctl --user enable tablet-monitors-layout.service 2>/dev/null || true

echo "✅ Virtual Monitors Manager instalado correctamente."
echo "   • GUI: ${BIN_DIR}/tablet-monitors-manager (o desde el menú de aplicaciones KDE)"
echo "   • CLI: ${BIN_DIR}/tablets-monitors {start|stop|restart|layout|enable|disable|status}"
