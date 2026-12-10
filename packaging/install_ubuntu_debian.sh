#!/usr/bin/env bash
set -euo pipefail

echo "=== TuneSync für Ubuntu / Debian / Linux Mint installieren ==="

echo "[1/3] Installiere benötigte Systempakete (PyQt6, libimobiledevice, ifuse, libgpod, Audio-Codecs)..."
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

# Optional python3-gpod für klassische iPods (falls in den Paketquellen der Ubuntu-Version enthalten)
sudo apt-get install -y libgpod4 libgpod-common python3-gpod 2>/dev/null || \
  echo "Hinweis: libgpod4 installiert (oder optional). Klassische iPods und moderne iPhones sind bereit."

echo "[2/3] Installiere TuneSync-Anwendung nach /opt/tunesync ..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
sudo mkdir -p /opt/tunesync
sudo cp -r "${SCRIPT_DIR}/tunesync" "${SCRIPT_DIR}/assets" /opt/tunesync/

sudo tee /usr/local/bin/tunesync >/dev/null <<'EOF'
#!/usr/bin/env bash
export PYTHONPATH="/opt/tunesync:${PYTHONPATH:-}"
exec python3 -m tunesync.main "$@"
EOF
sudo chmod +x /usr/local/bin/tunesync

echo "[3/3] Erstelle Desktop-Starter im Anwendungsmenü..."
sudo cp /opt/tunesync/assets/tunesync.svg /usr/share/icons/hicolor/scalable/apps/tunesync.svg 2>/dev/null || true
sudo tee /usr/share/applications/tunesync.desktop >/dev/null <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=TuneSync
GenericName=Medien, Podcasts & Apple-Geräte-Sync
Comment=iTunes-ähnliche Medienverwaltung, Podcast-Client und Apple-Sync für Linux
Exec=/usr/local/bin/tunesync
Icon=/opt/tunesync/assets/tunesync.svg
Terminal=false
Categories=AudioVideo;Audio;Player;
Keywords=iTunes;iPhone;iPod;Podcast;Sync;Apple;Music;
EOF

echo ""
echo "✅ Installation abgeschlossen! Starte die Anwendung über dein App-Menü ('TuneSync') oder per Terminal mit: tunesync"
