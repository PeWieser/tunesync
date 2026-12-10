#!/usr/bin/env bash
set -euo pipefail

# Baut das Debian/Ubuntu .deb-Paket. Das Arbeitsverzeichnis liegt bewusst
# außerhalb des Repos, damit keine Build-Artefakte eingecheckt werden.
#
# Aufruf:  ./packaging/build_deb.sh

SRC_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_ROOT="${DEB_WORK_DIR:-/tmp/tunesync-deb-build}/deb_pkg"
OUT_DIR="${DEB_WORK_DIR:-/tmp/tunesync-deb-build}/dist"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "${SRC_ROOT}/pyproject.toml" | head -1)"
PKG_NAME="tunesync_${VERSION}_all"
APP_ID="io.github.PeWieser.TuneSync"

rm -rf "${BUILD_ROOT}"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/DEBIAN"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/opt/tunesync"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/usr/bin"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/usr/share/applications"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/usr/share/icons/hicolor/scalable/apps"
mkdir -p "${BUILD_ROOT}/${PKG_NAME}/usr/share/metainfo"
mkdir -p "${OUT_DIR}"

cp -r "${SRC_ROOT}/tunesync" "${SRC_ROOT}/assets" "${BUILD_ROOT}/${PKG_NAME}/opt/tunesync/"
cp "${SRC_ROOT}/flatpak/${APP_ID}.svg" "${BUILD_ROOT}/${PKG_NAME}/usr/share/icons/hicolor/scalable/apps/${APP_ID}.svg"
cp "${SRC_ROOT}/flatpak/${APP_ID}.metainfo.xml" "${BUILD_ROOT}/${PKG_NAME}/usr/share/metainfo/"
cp "${SRC_ROOT}/flatpak/${APP_ID}.desktop" "${BUILD_ROOT}/${PKG_NAME}/usr/share/applications/"

cat > "${BUILD_ROOT}/${PKG_NAME}/usr/bin/tunesync" <<'EOF'
#!/usr/bin/env bash
export PYTHONPATH="/opt/tunesync:${PYTHONPATH:-}"
exec python3 -m tunesync.main "$@"
EOF
chmod 0755 "${BUILD_ROOT}/${PKG_NAME}/usr/bin/tunesync"

cat > "${BUILD_ROOT}/${PKG_NAME}/DEBIAN/control" <<EOF
Package: tunesync
Version: ${VERSION}
Section: sound
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-pyqt6, python3-feedparser, python3-mutagen, python3-requests, usbmuxd, libimobiledevice-utils, ifuse, rsync
Recommends: python3-pyqt6.qtmultimedia, gstreamer1.0-plugins-good, ffmpeg, mpv, cdparanoia, libgpod4, python3-gpod
Maintainer: PeWieser <https://github.com/PeWieser>
Description: Native iTunes-style Media, Podcast & Apple Device Sync for Linux
 Grafische Medienverwaltung im iTunes-Stil unter Linux mit vollständigem
 Podcast-Client (Apple Podcast Katalog, RSS-Abos, Auto-Download, Behalten-Regeln)
 sowie automatischer USB-Synchronisierung für moderne iPhones/iPads (via
 libimobiledevice/ifuse) und klassische iPods (via libgpod).
EOF

dpkg-deb --build --root-owner-group "${BUILD_ROOT}/${PKG_NAME}" "${OUT_DIR}/${PKG_NAME}.deb"
tar -czf "${OUT_DIR}/tunesync_linux_v${VERSION}_source.tar.gz" \
  --exclude=.git --exclude=__pycache__ --exclude=build-dir \
  -C "$(dirname "${SRC_ROOT}")" "$(basename "${SRC_ROOT}")"

ls -lh "${OUT_DIR}"
