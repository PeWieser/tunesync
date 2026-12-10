#!/usr/bin/env bash
set -euo pipefail

# Installiert TuneSync direkt aus dem Quellbaum auf Ubuntu / Debian / Linux Mint.
# Empfohlen ist das Flatpak (siehe README) – dieses Skript ist der klassische Weg.

APP_ID="io.github.PeWieser.TuneSync"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== TuneSync für Ubuntu / Debian / Linux Mint installieren ==="

echo "[1/3] Installiere benötigte Systempakete (PyQt6, libimobiledevice, ifuse, Audio-Codecs)..."
sudo apt-get update
sudo apt-get install -y \
  python3 \
  python3-pyqt6 \
  python3-pyqt6.qtmultimedia \
  libqt6multimedia6 \
  gstreamer1.0-plugins-base \
  gstreamer1.0-plugins-good \
  gstreamer1.0-plugins-ugly \
  python3-feedparser \
  python3-mutagen \
  python3-requests \
  usbmuxd \
  libimobiledevice-utils \
  ifuse \
  fuse3 \
  rsync \
  ffmpeg \
  cdparanoia

# Optional libgpod für klassische iPods (nicht in jeder Ubuntu-Version enthalten)
sudo apt-get install -y libgpod4 libgpod-common python3-gpod 2>/dev/null || \
  echo "Hinweis: libgpod ist optional und für klassische iPods gedacht."

echo "[2/3] Installiere TuneSync-Anwendung nach /opt/tunesync ..."
sudo mkdir -p /opt/tunesync
sudo cp -r "${SCRIPT_DIR}/tunesync" "${SCRIPT_DIR}/assets" /opt/tunesync/

sudo tee /usr/local/bin/tunesync >/dev/null <<'EOF'
#!/usr/bin/env bash
export PYTHONPATH="/opt/tunesync:${PYTHONPATH:-}"
exec python3 -m tunesync.main "$@"
EOF
sudo chmod +x /usr/local/bin/tunesync

echo "[3/3] Erstelle Desktop-Starter im Anwendungsmenü..."
sudo install -Dm644 "${SCRIPT_DIR}/flatpak/${APP_ID}.svg" \
  "/usr/share/icons/hicolor/scalable/apps/${APP_ID}.svg"
sudo install -Dm644 "${SCRIPT_DIR}/flatpak/${APP_ID}.desktop" \
  "/usr/share/applications/${APP_ID}.desktop"
sudo install -Dm644 "${SCRIPT_DIR}/flatpak/${APP_ID}.metainfo.xml" \
  "/usr/share/metainfo/${APP_ID}.metainfo.xml"
sudo update-desktop-database 2>/dev/null || true

echo ""
echo "Installation abgeschlossen. Starte TuneSync über das App-Menü oder mit: tunesync"
