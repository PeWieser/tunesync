#!/usr/bin/env bash
set -euo pipefail

# Baut das Debian/Ubuntu .deb-Paket ausschließlich im temporären Ordner (/tmp/tunesync-build),
# damit das 128-MB-Workspace-Limit geschont wird!

SRC_ROOT="${PROJECT_ROOT}"
BUILD_ROOT="/tmp/tunesync-build/builds/deb_pkg"
OUT_DIR="/tmp/tunesync-build/builds/dist"
VERSION="2.0.0"
PKG_NAME="tunesync_${VERSION}_all"

rm -rf "${BUILD_ROOT}"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/DEBIAN"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/opt/tunesync"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/usr/bin"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/usr/share/applications"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/usr/share/icons/hicolor/scalable/apps"
mkdir -p "${OUT_DIR}"

cp -r "${SRC_ROOT}/tunesync" "${SRC_ROOT}/assets" "${BUILD_ROOT}/${PKG_NAME}/opt/tunesync/"
cp "${SRC_ROOT}/flatpak/io.github.tunesync.TuneSync.svg" "${BUILD_ROOT}/${PKG_NAME}/usr/share/icons/hicolor/scalable/apps/io.github.tunesync.TuneSync.svg"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/usr/share/metainfo"
cp "${SRC_ROOT}/flatpak/io.github.tunesync.TuneSync.metainfo.xml" "${BUILD_ROOT}/${PKG_NAME}/usr/share/metainfo/"

cat > "${BUILD_ROOT}/${PKG_NAME}/usr/bin/tunesync" <<'EOF'
#!/usr/bin/env bash
export PYTHONPATH="/opt/tunesync:${PYTHONPATH:-}"
exec python3 -m tunesync.main "$@"
EOF
chmod 0755 "${BUILD_ROOT}/${PKG_NAME}/usr/bin/tunesync"

cp "${SRC_ROOT}/flatpak/io.github.tunesync.TuneSync.desktop" "${BUILD_ROOT}/${PKG_NAME}/usr/share/applications/io.github.tunesync.TuneSync.desktop"

cat > "${BUILD_ROOT}/${PKG_NAME}/DEBIAN/control" <<EOF
Package: tunesync
Version: ${VERSION}
Section: sound
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-pyqt6, python3-feedparser, python3-mutagen, python3-requests, usbmuxd, libimobiledevice-utils, ifuse, rsync
Recommends: python3-pyqt6.qtmultimedia, gstreamer1.0-plugins-good, ffmpeg, mpv, cdparanoia, libgpod4, python3-gpod
Maintainer: TuneSync Linux Project <noreply@localhost>
Description: Native iTunes-style Media, Podcast & Apple Device Sync for Linux
 Grafische Medienverwaltung im iTunes-Stil unter Linux mit vollständigem
 Podcast-Client (Apple Podcast Katalog, RSS-Abos, Auto-Download, Behalten-Regeln)
 sowie automatischer USB-Synchronisierung für moderne iPhones/iPads (via
 libimobiledevice/ifuse) und klassische iPods (via libgpod).
EOF

dpkg-deb --build --root-owner-group "${BUILD_ROOT}/${PKG_NAME}" "${OUT_DIR}/${PKG_NAME}.deb"
tar -czf "${OUT_DIR}/tunesync_linux_v${VERSION}_source.tar.gz" -C /home/user tunesync_linux

ls -lh "${OUT_DIR}"
