"""Monochrome Vektor-Icons nach Apple Human Interface Guidelines (keine Emojis, klare Konturen)."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


def _new_canvas(size: int) -> tuple[QPixmap, QPainter]:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    return pix, p


def make_glyph_icon(kind: str, color: str = "#3a3a3c", size: int = 16) -> QIcon:
    """Zeichnet klare, monochrome System-Piktogramme (1.6 px Strichstärke) nach HIG-Vorbild."""
    pix, p = _new_canvas(size)
    col = QColor(color)
    pen = QPen(
        col,
        max(1.4, size * 0.095),
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    s = float(size)

    if kind == "music":
        # Doppelte Achtelnote
        p.drawLine(QPointF(s * 0.38, s * 0.72), QPointF(s * 0.38, s * 0.24))
        p.drawLine(QPointF(s * 0.80, s * 0.64), QPointF(s * 0.80, s * 0.18))
        p.drawLine(QPointF(s * 0.38, s * 0.24), QPointF(s * 0.80, s * 0.18))
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.16, s * 0.62, s * 0.24, s * 0.20))
        p.drawEllipse(QRectF(s * 0.58, s * 0.54, s * 0.24, s * 0.20))

    elif kind == "podcast":
        # Mikrofon / Sendewellen
        p.drawArc(QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72), 35 * 16, 110 * 16)
        p.drawArc(QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72), 215 * 16, 110 * 16)
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.39, s * 0.34, s * 0.22, s * 0.22))
        path = QPainterPath()
        path.addRoundedRect(QRectF(s * 0.43, s * 0.58, s * 0.14, s * 0.28), 2, 2)
        p.drawPath(path)

    elif kind == "audiobook":
        # Aufgeschlagenes Buch
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.22, s * 0.36, s * 0.58), 2, 2)
        p.drawRoundedRect(QRectF(s * 0.50, s * 0.22, s * 0.36, s * 0.58), 2, 2)

    elif kind == "video":
        # Filmrahmen mit Play-Dreieck
        p.drawRoundedRect(QRectF(s * 0.12, s * 0.22, s * 0.76, s * 0.56), 3, 3)
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        tri = QPolygonF([QPointF(s * 0.42, s * 0.36), QPointF(s * 0.42, s * 0.64), QPointF(s * 0.64, s * 0.50)])
        p.drawPolygon(tri)

    elif kind == "iphone":
        # Schlankes Smartphone-Gehäuse
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.12, s * 0.48, s * 0.76), 3.0, 3.0)
        p.drawLine(QPointF(s * 0.43, s * 0.20), QPointF(s * 0.57, s * 0.20))

    elif kind == "ipod":
        # Klassischer iPod mit Click-Wheel
        p.drawRoundedRect(QRectF(s * 0.24, s * 0.10, s * 0.52, s * 0.80), 3.0, 3.0)
        p.drawRect(QRectF(s * 0.31, s * 0.17, s * 0.38, s * 0.24))
        p.drawEllipse(QRectF(s * 0.36, s * 0.50, s * 0.28, s * 0.28))

    elif kind == "playlist":
        # Listenlinien mit kleiner Note
        p.drawLine(QPointF(s * 0.16, s * 0.28), QPointF(s * 0.62, s * 0.28))
        p.drawLine(QPointF(s * 0.16, s * 0.50), QPointF(s * 0.54, s * 0.50))
        p.drawLine(QPointF(s * 0.16, s * 0.72), QPointF(s * 0.48, s * 0.72))
        p.drawLine(QPointF(s * 0.74, s * 0.70), QPointF(s * 0.74, s * 0.28))
        p.drawLine(QPointF(s * 0.74, s * 0.28), QPointF(s * 0.88, s * 0.34))
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.58, s * 0.62, s * 0.18, s * 0.16))

    elif kind == "smart_playlist":
        # Zahnrad / Regel-Kreis
        p.drawEllipse(QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.44))
        for dx, dy in ((0.5, 0.12), (0.5, 0.88), (0.12, 0.5), (0.88, 0.5), (0.23, 0.23), (0.77, 0.77), (0.77, 0.23), (0.23, 0.77)):
            p.drawPoint(QPointF(s * dx, s * dy))

    elif kind == "play":
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        tri = QPolygonF([QPointF(s * 0.32, s * 0.22), QPointF(s * 0.32, s * 0.78), QPointF(s * 0.78, s * 0.50)])
        p.drawPolygon(tri)

    elif kind == "pause":
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.22, s * 0.16, s * 0.56), 1.5, 1.5)
        p.drawRoundedRect(QRectF(s * 0.58, s * 0.22, s * 0.16, s * 0.56), 1.5, 1.5)

    elif kind == "prev":
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(s * 0.20, s * 0.26, s * 0.10, s * 0.48), 1, 1)
        tri = QPolygonF([QPointF(s * 0.78, s * 0.26), QPointF(s * 0.78, s * 0.74), QPointF(s * 0.34, s * 0.50)])
        p.drawPolygon(tri)

    elif kind == "next":
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(s * 0.70, s * 0.26, s * 0.10, s * 0.48), 1, 1)
        tri = QPolygonF([QPointF(s * 0.22, s * 0.26), QPointF(s * 0.22, s * 0.74), QPointF(s * 0.66, s * 0.50)])
        p.drawPolygon(tri)

    elif kind == "volume":
        path = QPainterPath()
        path.moveTo(s * 0.18, s * 0.40)
        path.lineTo(s * 0.34, s * 0.40)
        path.lineTo(s * 0.54, s * 0.24)
        path.lineTo(s * 0.54, s * 0.76)
        path.lineTo(s * 0.34, s * 0.60)
        path.lineTo(s * 0.18, s * 0.60)
        path.closeSubpath()
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(path)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(s * 0.46, s * 0.30, s * 0.34, s * 0.40), -55 * 16, 110 * 16)

    elif kind == "sliders":
        for idx, x in enumerate((0.26, 0.50, 0.74)):
            p.drawLine(QPointF(s * x, s * 0.20), QPointF(s * x, s * 0.80))
            cy = (0.36, 0.62, 0.42)[idx]
            p.setBrush(QColor("#ffffff"))
            p.drawEllipse(QRectF(s * x - s * 0.09, s * cy - s * 0.09, s * 0.18, s * 0.18))
            p.setBrush(Qt.BrushStyle.NoBrush)

    elif kind == "download":
        p.drawLine(QPointF(s * 0.50, s * 0.18), QPointF(s * 0.50, s * 0.64))
        p.drawLine(QPointF(s * 0.32, s * 0.48), QPointF(s * 0.50, s * 0.66))
        p.drawLine(QPointF(s * 0.68, s * 0.48), QPointF(s * 0.50, s * 0.66))
        p.drawLine(QPointF(s * 0.22, s * 0.80), QPointF(s * 0.78, s * 0.80))

    elif kind == "disc":
        p.drawEllipse(QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72))
        p.drawEllipse(QRectF(s * 0.40, s * 0.40, s * 0.20, s * 0.20))

    elif kind == "dot_unread":
        p.setBrush(QColor("#007aff"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.44))

    p.end()
    return QIcon(pix)


def make_device_hero_pixmap(device_class: str, size: int = 44) -> QPixmap:
    """Zeichnet eine reduzierte Vektor-Gerätegrafik für den Geräte-Header (ohne Emoji)."""
    pix, p = _new_canvas(size)
    s = float(size)
    p.setBrush(QColor("#f2f3f7"))
    p.setPen(QPen(QColor("#d8d8df"), 1.0))
    p.drawRoundedRect(QRectF(1, 1, s - 2, s - 2), 10, 10)

    pen = QPen(
        QColor("#1d1d1f"),
        1.8,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if device_class == "ipod_classic":
        p.drawRoundedRect(QRectF(s * 0.30, s * 0.16, s * 0.40, s * 0.68), 4, 4)
        p.drawRect(QRectF(s * 0.35, s * 0.22, s * 0.30, s * 0.20))
        p.drawEllipse(QRectF(s * 0.39, s * 0.50, s * 0.22, s * 0.22))
    else:
        p.drawRoundedRect(QRectF(s * 0.31, s * 0.15, s * 0.38, s * 0.70), 4.5, 4.5)
        p.drawLine(QPointF(s * 0.44, s * 0.22), QPointF(s * 0.56, s * 0.22))
    p.end()
    return pix
