#!/usr/bin/env bash
# Führt die PyQt6-Tests so aus, als würde es ein normaler Desktop (CI-Runner).
# Ohne Qt-Bibliotheken werden die Tests übersprungen statt zu scheitern.
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"

if python3 -c "from PyQt6.QtWidgets import QApplication" 2>/dev/null; then
  echo "Qt verfügbar – GUI-Tests laufen mit."
  python3 -m pytest tests -q "$@"
else
  echo "Qt NICHT verfügbar – GUI-Tests werden übersprungen:"
  python3 -c "from PyQt6.QtWidgets import QApplication" 2>&1 | tail -1
  python3 -m pytest tests -q "$@"
fi
