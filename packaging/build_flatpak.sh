#!/usr/bin/env bash
set -euo pipefail

# Baut das plattformübergreifende Flatpak-Bundle (io.github.PeWieser.TuneSync.flatpak)
# für Ubuntu, Debian, Fedora, Arch, openSUSE, Linux Mint, SteamOS usw.
#
# Aufruf:  ./packaging/build_flatpak.sh [ausgabe.flatpak]

APP_ID="io.github.PeWieser.TuneSync"
MANIFEST="io.github.PeWieser.TuneSync.json"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$(dirname "${BASH_SOURCE[0]}")/../pyproject.toml" | head -1)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORK_DIR="${FLATPAK_WORK_DIR:-/tmp/tunesync-flatpak-build}"
BUILD_DIR="${WORK_DIR}/build-dir"
REPO_DIR="${WORK_DIR}/repo"
OUT_BUNDLE="${1:-${PROJECT_ROOT}/TuneSync-${VERSION}.flatpak}"

if ! command -v flatpak >/dev/null 2>&1 || ! command -v flatpak-builder >/dev/null 2>&1; then
  echo "Fehler: 'flatpak' und 'flatpak-builder' werden benötigt."
  echo "  Ubuntu/Debian : sudo apt install flatpak flatpak-builder"
  echo "  Fedora        : sudo dnf install flatpak flatpak-builder"
  echo "  Arch Linux    : sudo pacman -S flatpak flatpak-builder"
  echo "  openSUSE      : sudo zypper install flatpak flatpak-builder"
  exit 1
fi

echo "[1/4] Prüfe Flathub-Repository..."
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo

echo "[2/4] Installiere KDE/PyQt6 Flatpak-Runtime (6.11)..."
flatpak install --user -y flathub \
  org.kde.Platform//6.11 \
  org.kde.Sdk//6.11 \
  com.riverbankcomputing.PyQt.BaseApp//6.11

echo "[3/4] Baue Flatpak aus ${MANIFEST}..."
mkdir -p "${WORK_DIR}"
cd "${PROJECT_ROOT}"
flatpak-builder \
  --user \
  --force-clean \
  --install-deps-from=flathub \
  --repo="${REPO_DIR}" \
  "${BUILD_DIR}" \
  "${MANIFEST}"

echo "[4/4] Erzeuge Einzeldatei-Bundle: ${OUT_BUNDLE}"
flatpak build-bundle "${REPO_DIR}" "${OUT_BUNDLE}" "${APP_ID}"

echo ""
echo "Fertig: ${OUT_BUNDLE}"
echo "Installation : flatpak install --user ${OUT_BUNDLE}"
echo "Starten      : flatpak run ${APP_ID}"
