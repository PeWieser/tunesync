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

    elif kind == "shuffle":
        p.drawLine(QPointF(s * 0.20, s * 0.25), QPointF(s * 0.80, s * 0.75))
        p.drawLine(QPointF(s * 0.20, s * 0.75), QPointF(s * 0.52, s * 0.48))
        p.drawLine(QPointF(s * 0.60, s * 0.40), QPointF(s * 0.80, s * 0.25))
        p.drawLine(QPointF(s * 0.66, s * 0.25), QPointF(s * 0.80, s * 0.25))
        p.drawLine(QPointF(s * 0.80, s * 0.25), QPointF(s * 0.80, s * 0.39))
        p.drawLine(QPointF(s * 0.66, s * 0.75), QPointF(s * 0.80, s * 0.75))
        p.drawLine(QPointF(s * 0.80, s * 0.61), QPointF(s * 0.80, s * 0.75))

    elif kind in ("repeat", "repeat_one"):
        p.drawArc(QRectF(s * 0.18, s * 0.22, s * 0.64, s * 0.56), 25 * 16, 150 * 16)
        p.drawArc(QRectF(s * 0.18, s * 0.22, s * 0.64, s * 0.56), 205 * 16, 150 * 16)
        p.drawLine(QPointF(s * 0.72, s * 0.20), QPointF(s * 0.82, s * 0.35))
        p.drawLine(QPointF(s * 0.65, s * 0.34), QPointF(s * 0.82, s * 0.35))
        p.drawLine(QPointF(s * 0.28, s * 0.80), QPointF(s * 0.18, s * 0.65))
        p.drawLine(QPointF(s * 0.35, s * 0.66), QPointF(s * 0.18, s * 0.65))
        if kind == "repeat_one":
            f = p.font()
            f.setBold(True)
            f.setPixelSize(max(7, int(size * 0.45)))
            p.setFont(f)
            p.setPen(col)
            p.drawText(QRectF(s * 0.31, s * 0.30, s * 0.38, s * 0.40), Qt.AlignmentFlag.AlignCenter, "1")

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


_DYNAMIC_ISLAND_IPHONE_TYPES = {
    "iphone15,2", "iphone15,3", "iphone15,4", "iphone15,5",
    "iphone16,1", "iphone16,2", "iphone17,1", "iphone17,2", "iphone17,3", "iphone17,4",
}
_HOME_BUTTON_IPHONE_TYPES = {"iphone10,1", "iphone10,2", "iphone10,4", "iphone10,5", "iphone12,8", "iphone14,6"}


def _device_illustration_variant(device_class: str, model_name: str = "") -> str:
    """Mappt Apple-ProductType auf eine vorsichtige, passende Frontansicht."""
    model = "".join(model_name.casefold().split())
    if device_class == "ipod_classic":
        return "ipod_classic"
    if device_class == "ios_legacy" or model == "ipod1,1":
        return "ipod_touch_1g"
    if model.startswith("ipad"):
        return "ipad"
    if model.startswith("ipod"):
        return "ipod_touch"
    if model in _DYNAMIC_ISLAND_IPHONE_TYPES:
        return "iphone_dynamic_island"
    if model.startswith("iphone"):
        generation = model[len("iphone"):].split(",", 1)[0]
        if model in _HOME_BUTTON_IPHONE_TYPES or (generation.isdigit() and int(generation) <= 9):
            return "iphone_home"
        if generation.isdigit():
            return "iphone_notch"
    if device_class == "ios_unknown":
        return "ios_unknown"
    return "iphone_generic"


def make_device_hero_pixmap(device_class: str, size: int = 44, model_name: str = "") -> QPixmap:
    """Zeichnet ein kleines, zur erkannten Gerätefamilie passendes Piktogramm."""
    pix, p = _new_canvas(size)
    s = float(size)
    p.setBrush(QColor("#f2f3f7"))
    p.setPen(QPen(QColor("#d8d8df"), 1.0))
    p.drawRoundedRect(QRectF(1, 1, s - 2, s - 2), 10, 10)

    pen = QPen(
        QColor("#1d1d1f"),
        max(1.0, s * 0.055),
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    variant = _device_illustration_variant(device_class, model_name)
    if variant == "ipod_classic":
        p.drawRoundedRect(QRectF(s * 0.30, s * 0.16, s * 0.40, s * 0.68), 4, 4)
        p.drawRect(QRectF(s * 0.35, s * 0.22, s * 0.30, s * 0.20))
        p.drawEllipse(QRectF(s * 0.39, s * 0.50, s * 0.22, s * 0.22))
    elif variant in {"ipod_touch_1g", "ipod_touch"}:
        p.drawRoundedRect(QRectF(s * 0.32, s * 0.13, s * 0.36, s * 0.74), 4, 4)
        p.drawRoundedRect(QRectF(s * 0.36, s * 0.20, s * 0.28, s * 0.48), 1, 1)
        p.drawEllipse(QRectF(s * 0.46, s * 0.73, s * 0.08, s * 0.08))
    elif variant == "ipad":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.25, s * 0.68, s * 0.50), 5, 5)
        p.drawRect(QRectF(s * 0.23, s * 0.31, s * 0.54, s * 0.38))
    else:
        p.drawRoundedRect(QRectF(s * 0.31, s * 0.13, s * 0.38, s * 0.74), 4.5, 4.5)
        p.drawLine(QPointF(s * 0.44, s * 0.21), QPointF(s * 0.56, s * 0.21))
    p.end()
    return pix


def make_itunes_device_illustration(
    device_class: str,
    width: int = 86,
    height: int = 136,
    model_name: str = "",
) -> QPixmap:
    """Draws a model-aware, front-facing device illustration for the device summary."""
    from PyQt6.QtGui import QLinearGradient

    pix = QPixmap(width, height)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    w, h = float(width), float(height)
    variant = _device_illustration_variant(device_class, model_name)

    def wallpaper(rect: QRectF) -> QLinearGradient:
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor("#54b6ec"))
        gradient.setColorAt(0.48, QColor("#4569c9"))
        gradient.setColorAt(1.0, QColor("#222d59"))
        return gradient

    def draw_app_grid(screen: QRectF, *, columns: int = 3, rows: int = 3, classic: bool = False) -> None:
        p.save()
        p.setClipRect(screen.adjusted(1, 1, -1, -1))
        icon_size = screen.width() * (0.145 if classic else 0.14)
        step_x = screen.width() * (0.225 if classic else 0.235)
        step_y = screen.height() * (0.20 if classic else 0.235)
        top = screen.top() + screen.height() * (0.20 if classic else 0.25)
        left = screen.left() + screen.width() * 0.06
        colors = ("#47a4ec", "#f1b84b", "#58bd78", "#f06b61", "#9a78d4", "#44b7c1")
        p.setPen(Qt.PenStyle.NoPen)
        for row in range(rows):
            for col in range(columns):
                rect = QRectF(left + col * step_x, top + row * step_y, icon_size, icon_size)
                p.setBrush(QColor(colors[(row * columns + col) % len(colors)]))
                p.drawRoundedRect(rect, max(1.2, icon_size * 0.22), max(1.2, icon_size * 0.22))
                p.setBrush(QColor(255, 255, 255, 115))
                p.drawRoundedRect(rect.adjusted(icon_size * 0.28, icon_size * 0.18, -icon_size * 0.28, -icon_size * 0.48), 1, 1)
        p.restore()

    if variant == "ipod_classic":
        body = QRectF(w * 0.12, h * 0.05, w * 0.76, h * 0.90)
        grad = QLinearGradient(body.topLeft(), body.bottomRight())
        grad.setColorAt(0.0, QColor("#e9eaee"))
        grad.setColorAt(0.5, QColor("#d6d8df"))
        grad.setColorAt(1.0, QColor("#b8bbc4"))
        p.setPen(QPen(QColor("#8e919a"), 1.4))
        p.setBrush(grad)
        p.drawRoundedRect(body, 11, 11)
        screen = QRectF(w * 0.20, h * 0.11, w * 0.60, h * 0.31)
        p.setPen(QPen(QColor("#484a52"), 1.0))
        p.setBrush(wallpaper(screen))
        p.drawRoundedRect(screen, 3.5, 3.5)
        wheel = QRectF(w * 0.23, h * 0.49, w * 0.54, w * 0.54)
        p.setPen(QPen(QColor("#a8abb5"), 1.1))
        p.setBrush(QColor("#fcfcfd"))
        p.drawEllipse(wheel)
        center = QRectF(w * 0.40, h * 0.49 + w * 0.17, w * 0.20, w * 0.20)
        p.setBrush(grad)
        p.drawEllipse(center)

    elif variant in {"ipod_touch_1g", "ipod_touch", "iphone_home"}:
        # 1st-gen iPod touch: brushed-metal rim, black glass, no speaker/notch/island, round Home button.
        is_ipod_touch = variant in {"ipod_touch_1g", "ipod_touch"}
        outer = QRectF(w * 0.12, h * 0.035, w * 0.76, h * 0.93)
        frame = QLinearGradient(outer.topLeft(), outer.bottomRight())
        frame.setColorAt(0.0, QColor("#dfe2e7") if is_ipod_touch else QColor("#45474e"))
        frame.setColorAt(0.52, QColor("#969ba4") if is_ipod_touch else QColor("#292b30"))
        frame.setColorAt(1.0, QColor("#c8cbd1") if is_ipod_touch else QColor("#17191d"))
        p.setPen(QPen(QColor("#777c85"), 1.1))
        p.setBrush(frame)
        p.drawRoundedRect(outer, 13, 13)
        face = QRectF(w * 0.16, h * 0.06, w * 0.68, h * 0.84)
        p.setPen(QPen(QColor("#090a0c"), 0.8))
        p.setBrush(QColor("#111317"))
        p.drawRoundedRect(face, 9, 9)
        screen = QRectF(w * 0.195, h * 0.105, w * 0.61, h * 0.64)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(wallpaper(screen))
        p.drawRoundedRect(screen, 2.5, 2.5)
        draw_app_grid(screen, columns=4, rows=3, classic=True)
        dock = QRectF(screen.left(), screen.bottom() - h * 0.09, screen.width(), h * 0.075)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(24, 35, 57, 155))
        p.drawRoundedRect(dock, 2.5, 2.5)
        dock_size = min(dock.height() * 0.62, dock.width() * 0.13)
        p.setBrush(QColor("#64b579"))
        for index in range(4):
            x = dock.left() + dock.width() * 0.08 + index * dock.width() * 0.225
            p.drawRoundedRect(QRectF(x, dock.center().y() - dock_size / 2, dock_size, dock_size), 1.3, 1.3)
        if variant == "iphone_home":
            p.setBrush(QColor("#090a0c"))
            p.drawRoundedRect(QRectF(w * 0.42, h * 0.075, w * 0.16, h * 0.012), 1.5, 1.5)
        elif variant == "ipod_touch":
            # Later iPod touch models have a small front camera; the 1G does not.
            p.setBrush(QColor("#25282d"))
            p.drawEllipse(QRectF(w * 0.49, h * 0.075, w * 0.025, w * 0.025))
        home = QRectF(w * 0.415, h * 0.805, w * 0.17, w * 0.17)
        p.setPen(QPen(QColor("#c6c9cf"), 1.0) if is_ipod_touch else QPen(QColor("#73767d"), 1.0))
        p.setBrush(QColor("#202227"))
        p.drawEllipse(home)

    elif variant == "ipad":
        body = QRectF(w * 0.06, h * 0.07, w * 0.88, h * 0.86)
        p.setPen(QPen(QColor("#777c85"), 1.2))
        p.setBrush(QColor("#26282d"))
        p.drawRoundedRect(body, 11, 11)
        screen = QRectF(w * 0.12, h * 0.13, w * 0.76, h * 0.74)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(wallpaper(screen))
        p.drawRoundedRect(screen, 5, 5)
        draw_app_grid(screen, columns=4, rows=4)
        p.setBrush(QColor("#15171a"))
        p.drawEllipse(QRectF(w * 0.48, h * 0.095, w * 0.04, w * 0.04))

    else:
        # Only product types known to have Dynamic Island get that cutout; unknown devices stay neutral.
        outer = QRectF(w * 0.13, h * 0.04, w * 0.74, h * 0.92)
        frame = QLinearGradient(outer.topLeft(), outer.bottomRight())
        frame.setColorAt(0.0, QColor("#43454c"))
        frame.setColorAt(1.0, QColor("#1f2024"))
        p.setPen(QPen(QColor("#6d7079"), 1.3))
        p.setBrush(frame)
        p.drawRoundedRect(outer, 13, 13)
        screen = QRectF(w * 0.175, h * 0.072, w * 0.65, h * 0.856)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(wallpaper(screen))
        p.drawRoundedRect(screen, 10, 10)
        draw_app_grid(screen)
        if variant == "iphone_dynamic_island":
            island = QRectF(w * 0.37, h * 0.095, w * 0.26, h * 0.032)
            p.setBrush(QColor("#0b0c0f"))
            p.drawRoundedRect(island, 2.5, 2.5)
        elif variant == "iphone_notch":
            notch = QRectF(w * 0.34, h * 0.072, w * 0.32, h * 0.052)
            p.setBrush(QColor("#0b0c0f"))
            p.drawRoundedRect(notch, 4, 4)
        else:
            speaker = QRectF(w * 0.43, h * 0.088, w * 0.14, h * 0.012)
            p.setBrush(QColor("#0b0c0f"))
            p.drawRoundedRect(speaker, 1.5, 1.5)
        p.setBrush(QColor(255, 255, 255, 165))
        p.drawRoundedRect(QRectF(w * 0.36, h * 0.895, w * 0.28, 2.2), 1.1, 1.1)

    p.end()
    return pix

