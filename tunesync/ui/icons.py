"""Monochrome Vektor-Icons für eine selbsterklärende Oberfläche ohne Emojis und ohne überflüssigen Text."""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


def _new_canvas(size: int) -> tuple[QPixmap, QPainter]:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    return pix, p


def make_glyph_icon(kind: str, color: str = "#3a3a3c", size: int = 16) -> QIcon:
    """Zeichnet klare, monochrome Vektor-Piktogramme (SF-Symbols-Stil)."""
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
        p.drawLine(QPointF(s * 0.38, s * 0.72), QPointF(s * 0.38, s * 0.24))
        p.drawLine(QPointF(s * 0.80, s * 0.64), QPointF(s * 0.80, s * 0.18))
        p.drawLine(QPointF(s * 0.38, s * 0.24), QPointF(s * 0.80, s * 0.18))
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.16, s * 0.62, s * 0.24, s * 0.20))
        p.drawEllipse(QRectF(s * 0.58, s * 0.54, s * 0.24, s * 0.20))

    elif kind == "podcast":
        # Authentisches Apple-SF-Symbols-"antenna.radiowaves.left.and.right"-Piktogramm:
        # zwei konzentrische Radiowellen links & rechts + zentraler Sendekopf + konischer Standfuß
        wave_pen = QPen(
            col,
            max(1.3, size * 0.088),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        p.setPen(wave_pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Äußere Radiowellen (links & rechts symmetrisch um cx=0.50, cy=0.40)
        p.drawArc(QRectF(s * 0.08, s * 0.08, s * 0.84, s * 0.68), 140 * 16, 80 * 16)
        p.drawArc(QRectF(s * 0.08, s * 0.08, s * 0.84, s * 0.68), -40 * 16, 80 * 16)
        # Innere Radiowellen
        p.drawArc(QRectF(s * 0.23, s * 0.20, s * 0.54, s * 0.44), 138 * 16, 84 * 16)
        p.drawArc(QRectF(s * 0.23, s * 0.20, s * 0.54, s * 0.44), -42 * 16, 84 * 16)
        # Gefüllter Mikrofon-/Antennen-Kopf + schlanker, unten abgerundeter Kegel-Körper
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawEllipse(QRectF(s * 0.39, s * 0.30, s * 0.22, s * 0.22))
        stand = QPainterPath()
        stand.moveTo(s * 0.44, s * 0.56)
        stand.lineTo(s * 0.56, s * 0.56)
        stand.lineTo(s * 0.60, s * 0.86)
        stand.quadTo(s * 0.50, s * 0.91, s * 0.40, s * 0.86)
        stand.closeSubpath()
        p.drawPath(stand)

    elif kind == "podcast_shows_list":
        # Icon für die iTunes-Podcast-Sendungsliste (Cover links + 2 Textzeilen rechts, zweimal untereinander)
        for y0 in (0.17, 0.55):
            p.drawRoundedRect(QRectF(s * 0.14, s * y0, s * 0.25, s * 0.25), 1.6, 1.6)
            p.drawLine(QPointF(s * 0.48, s * (y0 + 0.07)), QPointF(s * 0.86, s * (y0 + 0.07)))
            p.drawLine(QPointF(s * 0.48, s * (y0 + 0.19)), QPointF(s * 0.74, s * (y0 + 0.19)))

    elif kind == "audiobook":
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.22, s * 0.36, s * 0.58), 2, 2)
        p.drawRoundedRect(QRectF(s * 0.50, s * 0.22, s * 0.36, s * 0.58), 2, 2)

    elif kind == "video":
        p.drawRoundedRect(QRectF(s * 0.12, s * 0.22, s * 0.76, s * 0.56), 3, 3)
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        tri = QPolygonF([QPointF(s * 0.42, s * 0.36), QPointF(s * 0.42, s * 0.64), QPointF(s * 0.64, s * 0.50)])
        p.drawPolygon(tri)

    elif kind == "iphone":
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.12, s * 0.48, s * 0.76), 3.0, 3.0)
        p.drawLine(QPointF(s * 0.43, s * 0.20), QPointF(s * 0.57, s * 0.20))

    elif kind == "ipod":
        p.drawRoundedRect(QRectF(s * 0.24, s * 0.10, s * 0.52, s * 0.80), 3.0, 3.0)
        p.drawRect(QRectF(s * 0.31, s * 0.17, s * 0.38, s * 0.24))
        p.drawEllipse(QRectF(s * 0.36, s * 0.50, s * 0.28, s * 0.28))

    elif kind == "playlist":
        p.drawLine(QPointF(s * 0.16, s * 0.28), QPointF(s * 0.62, s * 0.28))
        p.drawLine(QPointF(s * 0.16, s * 0.50), QPointF(s * 0.54, s * 0.50))
        p.drawLine(QPointF(s * 0.16, s * 0.72), QPointF(s * 0.48, s * 0.72))
        p.drawLine(QPointF(s * 0.74, s * 0.70), QPointF(s * 0.74, s * 0.28))
        p.drawLine(QPointF(s * 0.74, s * 0.28), QPointF(s * 0.88, s * 0.34))
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.58, s * 0.62, s * 0.18, s * 0.16))

    elif kind == "smart_playlist":
        p.drawEllipse(QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.44))
        for ang_deg in range(0, 360, 45):
            rad = math.radians(ang_deg)
            x1 = 0.5 + 0.24 * math.cos(rad)
            y1 = 0.5 + 0.24 * math.sin(rad)
            x2 = 0.5 + 0.38 * math.cos(rad)
            y2 = 0.5 + 0.38 * math.sin(rad)
            p.drawLine(QPointF(s * x1, s * y1), QPointF(s * x2, s * y2))

    elif kind == "play":
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        tri = QPolygonF([QPointF(s * 0.33, s * 0.22), QPointF(s * 0.33, s * 0.78), QPointF(s * 0.78, s * 0.50)])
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

    elif kind == "skip_back":
        p.drawArc(QRectF(s * 0.18, s * 0.20, s * 0.64, s * 0.64), -130 * 16, 285 * 16)
        p.drawLine(QPointF(s * 0.34, s * 0.14), QPointF(s * 0.22, s * 0.26))
        p.drawLine(QPointF(s * 0.38, s * 0.30), QPointF(s * 0.22, s * 0.26))

    elif kind == "skip_fwd":
        p.drawArc(QRectF(s * 0.18, s * 0.20, s * 0.64, s * 0.64), -55 * 16, -285 * 16)
        p.drawLine(QPointF(s * 0.66, s * 0.14), QPointF(s * 0.78, s * 0.26))
        p.drawLine(QPointF(s * 0.62, s * 0.30), QPointF(s * 0.78, s * 0.26))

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
            p.drawLine(QPointF(s * x, s * 0.18), QPointF(s * x, s * 0.82))
            cy = (0.36, 0.64, 0.40)[idx]
            p.setBrush(QColor("#ffffff"))
            p.drawEllipse(QRectF(s * x - s * 0.10, s * cy - s * 0.10, s * 0.20, s * 0.20))
            p.setBrush(Qt.BrushStyle.NoBrush)

    elif kind == "mini_player":
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.20, s * 0.72, s * 0.60), 2.5, 2.5)
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(s * 0.48, s * 0.46, s * 0.32, s * 0.26), 1.8, 1.8)

    elif kind == "expand":
        p.drawLine(QPointF(s * 0.56, s * 0.18), QPointF(s * 0.82, s * 0.18))
        p.drawLine(QPointF(s * 0.82, s * 0.18), QPointF(s * 0.82, s * 0.44))
        p.drawLine(QPointF(s * 0.82, s * 0.18), QPointF(s * 0.54, s * 0.46))
        p.drawLine(QPointF(s * 0.44, s * 0.82), QPointF(s * 0.18, s * 0.82))
        p.drawLine(QPointF(s * 0.18, s * 0.82), QPointF(s * 0.18, s * 0.56))
        p.drawLine(QPointF(s * 0.18, s * 0.82), QPointF(s * 0.46, s * 0.54))

    elif kind == "download":
        p.drawLine(QPointF(s * 0.50, s * 0.18), QPointF(s * 0.50, s * 0.64))
        p.drawLine(QPointF(s * 0.32, s * 0.48), QPointF(s * 0.50, s * 0.66))
        p.drawLine(QPointF(s * 0.68, s * 0.48), QPointF(s * 0.50, s * 0.66))
        p.drawLine(QPointF(s * 0.22, s * 0.80), QPointF(s * 0.78, s * 0.80))

    elif kind == "cloud":
        path = QPainterPath()
        path.moveTo(s * 0.28, s * 0.72)
        path.lineTo(s * 0.72, s * 0.72)
        path.arcTo(QRectF(s * 0.56, s * 0.42, s * 0.28, s * 0.30), -90, 180)
        path.arcTo(QRectF(s * 0.32, s * 0.24, s * 0.36, s * 0.36), 10, 155)
        path.arcTo(QRectF(s * 0.14, s * 0.42, s * 0.28, s * 0.30), 90, 180)
        p.drawPath(path)

    elif kind == "check_circle":
        p.drawEllipse(QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68))
        p.drawLine(QPointF(s * 0.33, s * 0.52), QPointF(s * 0.46, s * 0.64))
        p.drawLine(QPointF(s * 0.46, s * 0.64), QPointF(s * 0.68, s * 0.38))

    elif kind == "disc":
        p.drawEllipse(QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72))
        p.drawEllipse(QRectF(s * 0.40, s * 0.40, s * 0.20, s * 0.20))

    elif kind == "folder":
        path = QPainterPath()
        path.moveTo(s * 0.14, s * 0.28)
        path.lineTo(s * 0.38, s * 0.28)
        path.lineTo(s * 0.46, s * 0.36)
        path.lineTo(s * 0.86, s * 0.36)
        path.lineTo(s * 0.86, s * 0.76)
        path.lineTo(s * 0.14, s * 0.76)
        path.closeSubpath()
        p.drawPath(path)

    elif kind == "plus":
        p.drawLine(QPointF(s * 0.50, s * 0.22), QPointF(s * 0.50, s * 0.78))
        p.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.78, s * 0.50))

    elif kind == "minus":
        p.drawLine(QPointF(s * 0.24, s * 0.50), QPointF(s * 0.76, s * 0.50))

    elif kind == "refresh" or kind == "sync":
        p.drawArc(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64), 35 * 16, 130 * 16)
        p.drawArc(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64), 215 * 16, 130 * 16)
        p.drawLine(QPointF(s * 0.76, s * 0.18), QPointF(s * 0.80, s * 0.35))
        p.drawLine(QPointF(s * 0.63, s * 0.32), QPointF(s * 0.80, s * 0.35))
        p.drawLine(QPointF(s * 0.24, s * 0.82), QPointF(s * 0.20, s * 0.65))
        p.drawLine(QPointF(s * 0.37, s * 0.68), QPointF(s * 0.20, s * 0.65))

    elif kind == "list_view":
        for y in (0.28, 0.50, 0.72):
            p.drawPoint(QPointF(s * 0.20, s * y))
            p.drawLine(QPointF(s * 0.34, s * y), QPointF(s * 0.82, s * y))

    elif kind == "grid_view":
        for x in (0.18, 0.54):
            for y in (0.18, 0.54):
                p.drawRoundedRect(QRectF(s * x, s * y, s * 0.28, s * 0.28), 1.8, 1.8)

    elif kind == "columns":
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.20, s * 0.72, s * 0.60), 2.2, 2.2)
        p.drawLine(QPointF(s * 0.38, s * 0.20), QPointF(s * 0.38, s * 0.80))
        p.drawLine(QPointF(s * 0.62, s * 0.20), QPointF(s * 0.62, s * 0.80))

    elif kind == "back":
        p.drawLine(QPointF(s * 0.64, s * 0.22), QPointF(s * 0.34, s * 0.50))
        p.drawLine(QPointF(s * 0.34, s * 0.50), QPointF(s * 0.64, s * 0.78))

    elif kind == "search":
        p.drawEllipse(QRectF(s * 0.18, s * 0.18, s * 0.48, s * 0.48))
        p.drawLine(QPointF(s * 0.60, s * 0.60), QPointF(s * 0.82, s * 0.82))

    elif kind == "link":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.36, s * 0.40, s * 0.28), 4, 4)
        p.drawRoundedRect(QRectF(s * 0.44, s * 0.36, s * 0.40, s * 0.28), 4, 4)

    elif kind == "backup":
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.22, s * 0.64, s * 0.56), 3, 3)
        p.drawLine(QPointF(s * 0.18, s * 0.56), QPointF(s * 0.82, s * 0.56))
        p.drawPoint(QPointF(s * 0.68, s * 0.67))

    elif kind == "restore":
        p.drawArc(QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60), 40 * 16, 280 * 16)
        p.drawLine(QPointF(s * 0.22, s * 0.18), QPointF(s * 0.20, s * 0.38))
        p.drawLine(QPointF(s * 0.40, s * 0.36), QPointF(s * 0.20, s * 0.38))

    elif kind == "camera":
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.30, s * 0.72, s * 0.48), 3, 3)
        p.drawLine(QPointF(s * 0.36, s * 0.22), QPointF(s * 0.64, s * 0.22))
        p.drawEllipse(QRectF(s * 0.36, s * 0.40, s * 0.28, s * 0.28))

    elif kind == "trash":
        p.drawLine(QPointF(s * 0.22, s * 0.28), QPointF(s * 0.78, s * 0.28))
        p.drawRoundedRect(QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.52), 2, 2)
        p.drawLine(QPointF(s * 0.40, s * 0.20), QPointF(s * 0.60, s * 0.20))

    elif kind == "dot_unread":
        p.setBrush(QColor("#007aff"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.44))

    elif kind == "check":
        p.drawLine(QPointF(s * 0.22, s * 0.54), QPointF(s * 0.42, s * 0.74))
        p.drawLine(QPointF(s * 0.42, s * 0.74), QPointF(s * 0.78, s * 0.28))

    elif kind == "close":
        p.drawLine(QPointF(s * 0.26, s * 0.26), QPointF(s * 0.74, s * 0.74))
        p.drawLine(QPointF(s * 0.74, s * 0.26), QPointF(s * 0.26, s * 0.74))

    elif kind == "sliders":
        for x, knob_y in ((0.28, 0.36), (0.50, 0.64), (0.72, 0.42)):
            p.drawLine(QPointF(s * x, s * 0.20), QPointF(s * x, s * 0.80))
            p.setBrush(QColor("#ffffff"))
            p.drawEllipse(QRectF(s * x - 2.6, s * knob_y - 2.6, 5.2, 5.2))
            p.setBrush(Qt.BrushStyle.NoBrush)

    elif kind == "info":
        p.drawEllipse(QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68))
        p.drawLine(QPointF(s * 0.50, s * 0.46), QPointF(s * 0.50, s * 0.70))
        p.drawPoint(QPointF(s * 0.50, s * 0.32))

    elif kind == "image":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.22, s * 0.68, s * 0.56), 3, 3)
        p.drawEllipse(QRectF(s * 0.28, s * 0.32, s * 0.14, s * 0.14))
        p.drawLine(QPointF(s * 0.20, s * 0.72), QPointF(s * 0.44, s * 0.50))
        p.drawLine(QPointF(s * 0.44, s * 0.50), QPointF(s * 0.60, s * 0.64))
        p.drawLine(QPointF(s * 0.60, s * 0.64), QPointF(s * 0.78, s * 0.44))

    elif kind == "text":
        for y, w in ((0.30, 0.64), (0.50, 0.64), (0.70, 0.42)):
            p.drawLine(QPointF(s * 0.18, s * y), QPointF(s * (0.18 + w), s * y))

    elif kind == "settings":
        p.drawEllipse(QRectF(s * 0.34, s * 0.34, s * 0.32, s * 0.32))
        p.drawEllipse(QRectF(s * 0.24, s * 0.24, s * 0.52, s * 0.52))
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            p.drawLine(
                QPointF(s * (0.50 + 0.26 * math.cos(rad)), s * (0.50 + 0.26 * math.sin(rad))),
                QPointF(s * (0.50 + 0.38 * math.cos(rad)), s * (0.50 + 0.38 * math.sin(rad))),
            )

    elif kind == "globe":
        p.drawEllipse(QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68))
        p.drawEllipse(QRectF(s * 0.34, s * 0.16, s * 0.32, s * 0.68))
        p.drawLine(QPointF(s * 0.16, s * 0.50), QPointF(s * 0.84, s * 0.50))

    elif kind == "wand":
        p.drawLine(QPointF(s * 0.20, s * 0.80), QPointF(s * 0.68, s * 0.32))
        p.drawLine(QPointF(s * 0.72, s * 0.18), QPointF(s * 0.72, s * 0.32))
        p.drawLine(QPointF(s * 0.65, s * 0.25), QPointF(s * 0.79, s * 0.25))
        p.drawPoint(QPointF(s * 0.46, s * 0.24))
        p.drawPoint(QPointF(s * 0.80, s * 0.48))

    p.end()
    return QIcon(pix)


def make_rating_icon(rating: int, max_stars: int = 5, width: int = 56, height: int = 12) -> QIcon:
    """Zeichnet eine ruhige 5-Punkte-Wertungsleiste (ohne Zahlen- oder Text-Rauschen)."""
    pix = QPixmap(width, height)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    r = max(0, min(max_stars, int(rating)))
    dot_d = 5.6
    gap = 4.5
    total_w = max_stars * dot_d + (max_stars - 1) * gap
    x0 = (width - total_w) / 2.0
    y0 = (height - dot_d) / 2.0

    p.setPen(Qt.PenStyle.NoPen)
    for idx in range(max_stars):
        p.setBrush(QColor("#007aff") if idx < r else QColor("#dedee6"))
        p.drawEllipse(QRectF(x0 + idx * (dot_d + gap), y0, dot_d, dot_d))

    p.end()
    return QIcon(pix)


def make_device_hero_pixmap(device_class: str, size: int = 44) -> QPixmap:
    """Zeichnet eine reduzierte Vektor-Gerätegrafik für den Geräte-Header."""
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


def make_itunes_device_illustration(device_class: str, width: int = 86, height: int = 136) -> QPixmap:
    """Zeichnet eine detaillierte, realistische iPhone-/iPod-Illustration wie in der originalen iTunes-Geräteübersicht."""
    from PyQt6.QtGui import QLinearGradient

    pix = QPixmap(width, height)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    w = float(width)
    h = float(height)

    if device_class == "ipod_classic":
        body = QRectF(w * 0.12, h * 0.05, w * 0.76, h * 0.90)
        grad = QLinearGradient(body.topLeft(), body.bottomRight())
        grad.setColorAt(0.0, QColor("#e9eaee"))
        grad.setColorAt(0.5, QColor("#d6d8df"))
        grad.setColorAt(1.0, QColor("#b8bbc4"))
        p.setPen(QPen(QColor("#8e919a"), 1.4))
        p.setBrush(grad)
        p.drawRoundedRect(body, 11, 11)

        scr = QRectF(w * 0.20, h * 0.11, w * 0.60, h * 0.31)
        sgrad = QLinearGradient(scr.topLeft(), scr.bottomLeft())
        sgrad.setColorAt(0.0, QColor("#2c3e58"))
        sgrad.setColorAt(1.0, QColor("#182232"))
        p.setPen(QPen(QColor("#484a52"), 1.0))
        p.setBrush(sgrad)
        p.drawRoundedRect(scr, 3.5, 3.5)

        wheel = QRectF(w * 0.23, h * 0.49, w * 0.54, w * 0.54)
        p.setPen(QPen(QColor("#a8abb5"), 1.1))
        p.setBrush(QColor("#fcfcfd"))
        p.drawEllipse(wheel)
        center = QRectF(w * 0.40, h * 0.49 + w * 0.17, w * 0.20, w * 0.20)
        p.setBrush(grad)
        p.drawEllipse(center)
    else:
        # Modernes iPhone / iPad im iTunes-Summary-Stil
        outer = QRectF(w * 0.13, h * 0.04, w * 0.74, h * 0.92)
        frame_grad = QLinearGradient(outer.topLeft(), outer.bottomRight())
        frame_grad.setColorAt(0.0, QColor("#43454c"))
        frame_grad.setColorAt(1.0, QColor("#1f2024"))
        p.setPen(QPen(QColor("#6d7079"), 1.3))
        p.setBrush(frame_grad)
        p.drawRoundedRect(outer, 13, 13)

        screen = QRectF(w * 0.175, h * 0.072, w * 0.65, h * 0.856)
        wall = QLinearGradient(screen.topLeft(), screen.bottomRight())
        wall.setColorAt(0.0, QColor("#1e6fff"))
        wall.setColorAt(0.55, QColor("#5856d6"))
        wall.setColorAt(1.0, QColor("#141a2e"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(wall)
        p.drawRoundedRect(screen, 10, 10)

        # Dynamic Island
        island = QRectF(w * 0.37, h * 0.095, w * 0.26, h * 0.032)
        p.setBrush(QColor("#0b0c0f"))
        p.drawRoundedRect(island, 2.5, 2.5)

        # Dezente App-Kacheln auf dem Homescreen
        p.setBrush(QColor(255, 255, 255, 58))
        for row_i in range(3):
            for col_i in range(3):
                rx = w * 0.235 + col_i * (w * 0.19)
                ry = h * 0.19 + row_i * (h * 0.125)
                p.drawRoundedRect(QRectF(rx, ry, w * 0.135, w * 0.135), 3, 3)

        # Home-Indikator unten
        p.setBrush(QColor(255, 255, 255, 165))
        p.drawRoundedRect(QRectF(w * 0.36, h * 0.895, w * 0.28, 2.2), 1.1, 1.1)

    p.end()
    return pix

