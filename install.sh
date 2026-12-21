#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
APP_DIR="${HOME}/.local/share/applications"
SYSTEMD_DIR="${HOME}/.config/systemd/user"

mkdir -p "$BIN_DIR" "$APP_DIR" "$SYSTEMD_DIR"

# Clean up legacy launchers from pre-HelioPane versions if present
systemctl --user disable --now tablet-monitors-layout.service 2>/dev/null || true
rm -f \
  "${BIN_DIR}/tablet-monitors-manager" \
  "${BIN_DIR}/tablets-monitors" \
  "${APP_DIR}/tablet-monitors-manager.desktop" \
  "${SYSTEMD_DIR}/tablet-monitors-layout.service"

# 1. GUI launcher
cat > "${BIN_DIR}/heliopane" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="${REPO_DIR}\${PYTHONPATH:+:\$PYTHONPATH}"
exec /usr/bin/python3 -m heliopane.app "\$@"
EOF
chmod +x "${BIN_DIR}/heliopane"

# 2. CLI launcher
cat > "${BIN_DIR}/heliopane-ctl" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="${REPO_DIR}\${PYTHONPATH:+:\$PYTHONPATH}"
exec /usr/bin/python3 -m heliopane.cli "\$@"
EOF
chmod +x "${BIN_DIR}/heliopane-ctl"

# 3. Desktop entry for KDE Application Menu
sed "s|@BIN_DIR@|${BIN_DIR}|g" "${REPO_DIR}/packaging/heliopane.desktop.in" \
  > "${APP_DIR}/heliopane.desktop"
update-desktop-database "$APP_DIR" 2>/dev/null || true

# 4. Auto-alignment systemd user service on login
sed "s|@BIN_DIR@|${BIN_DIR}|g" "${REPO_DIR}/packaging/heliopane-layout.service.in" \
  > "${SYSTEMD_DIR}/heliopane-layout.service"
systemctl --user daemon-reload 2>/dev/null || true
systemctl --user enable heliopane-layout.service 2>/dev/null || true

echo "✅ HelioPane instalado correctamente."
echo "   • GUI: ${BIN_DIR}/heliopane (o busca «HelioPane» en el menú de aplicaciones KDE)"
echo "   • CLI: ${BIN_DIR}/heliopane-ctl {start|stop|restart|layout|enable|disable|status}"
