"""Cover-Generator & Artwork-Helfer für die iTunes Cover-Grid-Ansicht und den MiniPlayer:
Lädt echtes Artwork (falls vorhanden) oder rendert ein stilvolles Apple-Music-/iTunes-inspiriertes
Verlaufscover mit abgerundeten Ecken, Schatten-Anmutung und Monogramm."""

from __future__ import annotations

import hashlib
from pathlib import Path

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
)

PALETTE_PAIRS = [
    ("#ff5e7e", "#6a11cb"),
    ("#007aff", "#00c6ff"),
    ("#f857a6", "#ff5858"),
    ("#8e2de2", "#4a00e0"),
    ("#11998e", "#38ef7d"),
    ("#fc4a1a", "#f7b733"),
    ("#3a7bd5", "#3a6073"),
    ("#bc4e9c", "#f80759"),
]


def _pick_colors(seed_text: str) -> tuple[str, str]:
    h = int(hashlib.md5((seed_text or "TuneSync").encode("utf-8")).hexdigest()[:8], 16)
    return PALETTE_PAIRS[h % len(PALETTE_PAIRS)]


def make_cover_pixmap(
    title: str,
    subtitle: str = "",
    artwork_path: str = "",
    size: int = 152,
    radius: int = 12,
    badge_text: str = "",
) -> QPixmap:
    """Erstellt ein quadratisches Cover-QPixmap mit abgerundeten Ecken und optionalem Ungespielt-Badge."""
    canvas = QPixmap(size, size)
    canvas.fill(Qt.GlobalColor.transparent)

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    clip = QPainterPath()
    clip.addRoundedRect(QRectF(2, 2, size - 4, size - 4), radius, radius)
    painter.setClipPath(clip)

    loaded = False
    if artwork_path and Path(artwork_path).is_file():
        src = QPixmap(artwork_path)
        if not src.isNull():
            scaled = src.scaled(
                size - 4,
                size - 4,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            sx = max(0, (scaled.width() - (size - 4)) // 2)
            sy = max(0, (scaled.height() - (size - 4)) // 2)
            painter.drawPixmap(2, 2, scaled, sx, sy, size - 4, size - 4)
            loaded = True

    if not loaded:
        c1, c2 = _pick_colors(f"{title}::{subtitle}")
        grad = QLinearGradient(0, 0, size, size)
        grad.setColorAt(0.0, QColor(c1))
        grad.setColorAt(1.0, QColor(c2))
        painter.fillRect(QRectF(2, 2, size - 4, size - 4), grad)

        # Dezenter Glanzkreis oben links
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 32))
        painter.drawEllipse(QRectF(-size * 0.2, -size * 0.2, size * 0.85, size * 0.85))

        # Initialen / Note in der Mitte
        initials = "".join(w[0].upper() for w in (title or "♪").split()[:2] if w.isalnum()) or "♪"
        font_big = QFont("Inter", max(14, int(size * 0.24)), QFont.Weight.Bold)
        painter.setFont(font_big)
        painter.setPen(QColor(255, 255, 255, 235))
        painter.drawText(QRectF(8, 8, size - 16, size * 0.62), Qt.AlignmentFlag.AlignCenter, initials)

        if size >= 100:
            font_sub = QFont("Inter", max(8, int(size * 0.075)), QFont.Weight.DemiBold)
            painter.setFont(font_sub)
            painter.setPen(QColor(255, 255, 255, 210))
            short_t = (title[:22] + "…") if len(title) > 23 else title
            painter.drawText(
                QRectF(10, size * 0.66, size - 20, size * 0.26),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                short_t,
            )

    # Dezenter Rahmen
    painter.setClipping(False)
    painter.setPen(QColor(0, 0, 0, 28))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(QRectF(2, 2, size - 4, size - 4), radius, radius)

    # Optionales iTunes-Badge oben rechts (z. B. Anzahl ungespielter Podcast-Folgen)
    if badge_text:
        bw = max(24, 10 + len(badge_text) * 8)
        bh = 22
        bx = size - bw - 6
        by = 6
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#007aff"))
        painter.drawRoundedRect(QRectF(bx, by, bw, bh), 11, 11)
        painter.setPen(QColor("#ffffff"))
        f_badge = QFont("Inter", 9, QFont.Weight.Bold)
        painter.setFont(f_badge)
        painter.drawText(QRectF(bx, by, bw, bh), Qt.AlignmentFlag.AlignCenter, badge_text)

    painter.end()
    return canvas


def make_cover_icon(
    title: str,
    subtitle: str = "",
    artwork_path: str = "",
    size: int = 152,
    badge_text: str = "",
) -> QIcon:
    return QIcon(make_cover_pixmap(title, subtitle, artwork_path, size=size, badge_text=badge_text))
