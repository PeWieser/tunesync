"""Reduziertes Desktop-Stylesheet nach Apple Human Interface Guidelines (Clarity, Deference, Depth)
mit harmonisch abgerundeten QComboBox- und QSpinBox-Bedienelementen (SVG-Pfeile per Data-URI)
und WCAG-2.1-AA-geprüften Kontrastwerten."""

from pathlib import Path
from typing import Optional
import tempfile

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF


def _ensure_widget_icons() -> dict[str, str]:
    """Erzeugt gestochen scharfe PNG-Icons per QImage (funktioniert schon beim Modul-Import vor QApplication!)."""
    icon_dir = Path(tempfile.gettempdir()) / "tunesync_qss_icons"
    icon_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, str] = {}

    def _save(name: str, w: int, h: int, draw_fn) -> None:
        out = icon_dir / f"{name}.png"
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        draw_fn(p)
        p.end()
        img.save(str(out), "PNG")
        paths[name] = str(out).replace("\\", "/")

    # 1. Dropdown-Chevron (QComboBox)
    def _draw_combo_chev(p: QPainter) -> None:
        pen = QPen(QColor("#3a3a3c"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawLine(QPointF(3.5, 5.5), QPointF(8.0, 10.0))
        p.drawLine(QPointF(8.0, 10.0), QPointF(12.5, 5.5))

    _save("combo_down", 16, 16, _draw_combo_chev)

    # 2. SpinBox Up-Arrow
    def _draw_spin_up(p: QPainter) -> None:
        pen = QPen(QColor("#3a3a3c"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawLine(QPointF(2.8, 7.2), QPointF(6.0, 3.8))
        p.drawLine(QPointF(6.0, 3.8), QPointF(9.2, 7.2))

    _save("spin_up", 12, 10, _draw_spin_up)

    # 3. SpinBox Down-Arrow
    def _draw_spin_down(p: QPainter) -> None:
        pen = QPen(QColor("#3a3a3c"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawLine(QPointF(2.8, 2.8), QPointF(6.0, 6.2))
        p.drawLine(QPointF(6.0, 6.2), QPointF(9.2, 2.8))

    _save("spin_down", 12, 10, _draw_spin_down)

    # 4. Weißes Häkchen für QCheckBox
    def _draw_check(p: QPainter) -> None:
        pen = QPen(QColor("#ffffff"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawLine(QPointF(3.0, 8.2), QPointF(6.3, 11.5))
        p.drawLine(QPointF(6.3, 11.5), QPointF(13.0, 4.3))

    _save("check_white", 16, 16, _draw_check)

    # 5. Blauer Radio-Punkt für QRadioButton
    def _draw_radio(p: QPainter) -> None:
        p.setPen(QPen(QColor("#0066d6"), 1.5))
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(8.0, 8.0), 6.8, 6.8)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#0066d6"))
        p.drawEllipse(QPointF(8.0, 8.0), 4.0, 4.0)

    _save("radio_checked", 16, 16, _draw_radio)
    return paths


_ICONS = _ensure_widget_icons()
_CHEVRON_DOWN_URI = _ICONS["combo_down"]
_CHEVRON_UP_SM_URI = _ICONS["spin_up"]
_CHEVRON_DOWN_SM_URI = _ICONS["spin_down"]
_CHECK_WHITE_URI = _ICONS["check_white"]
_RADIO_CHECKED_URI = _ICONS["radio_checked"]

ITUNES_QSS = f"""
QMainWindow, QDialog {{
    background-color: #f6f6f8;
    color: #1d1d1f;
    font-family: "Inter", "Ubuntu", "Cantarell", "Segoe UI", sans-serif;
    font-size: 13px;
}}

/* Obere Toolbar: Flache, ruhige Oberfläche */
QFrame#TopToolbar {{
    background-color: #f2f2f5;
    border-bottom: 1px solid #dcdce2;
}}

QFrame#LcdDisplay {{
    background-color: #ffffff;
    border: 1px solid #dcdce2;
    border-radius: 8px;
}}

QLabel#LcdTitle {{
    color: #1d1d1f;
    font-weight: 600;
    font-size: 13px;
}}

QLabel#LcdSub {{
    color: #545458;
    font-size: 11px;
}}

QPushButton#TransportBtn {{
    background-color: transparent;
    border: none;
    border-radius: 15px;
    min-width: 30px;
    min-height: 30px;
    padding: 0px;
}}

QPushButton#TransportBtn:hover {{
    background-color: rgba(0, 0, 0, 0.06);
}}

QPushButton#TransportBtn:focus {{
    border: 2px solid #005ecb;
}}

QPushButton#PlayPauseBtn {{
    background-color: #0066d6;
    border: none;
    border-radius: 17px;
    min-width: 34px;
    min-height: 34px;
    padding: 0px;
}}

QPushButton#PlayPauseBtn:hover {{
    background-color: #0055b8;
}}

QPushButton#PlayPauseBtn:focus {{
    border: 2px solid #003e8a;
}}

QPushButton#SkipBtn {{
    background-color: #ffffff;
    border: 1px solid #c8c8d2;
    border-radius: 7px;
    font-size: 11px;
    font-weight: 600;
    padding: 3px 8px;
    color: #2c2c2e;
    min-height: 26px;
}}

QPushButton#SkipBtn:hover {{
    background-color: #f2f2f7;
    border-color: #9e9eaa;
}}

QPushButton#SkipBtn:focus {{
    border: 1.5px solid #0066d6;
}}

/* Suchfeld */
QLineEdit#SearchBox {{
    background-color: #ffffff;
    border: 1px solid #c8c8d2;
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 12px;
    color: #1d1d1f;
    min-height: 18px;
}}

QLineEdit#SearchBox:focus {{
    border: 1.5px solid #0066d6;
}}

/* Texteingaben */
QLineEdit, QPlainTextEdit {{
    background-color: #ffffff;
    border: 1px solid #c8c8d2;
    border-radius: 7px;
    padding: 5px 10px;
    color: #1d1d1f;
    min-height: 18px;
}}

QLineEdit:hover, QPlainTextEdit:hover {{
    border-color: #a4a4b2;
}}

QLineEdit:focus, QPlainTextEdit:focus {{
    border: 1.5px solid #0066d6;
}}

/* Harmonische, weich abgerundete Dropdown-Menüs (QComboBox) */
QComboBox {{
    background-color: #ffffff;
    border: 1px solid #c8c8d2;
    border-radius: 7px;
    padding: 4px 28px 4px 10px;
    min-height: 20px;
    color: #1d1d1f;
    font-weight: 500;
}}

QComboBox:hover {{
    background-color: #fafafc;
    border-color: #a0a0ae;
}}

QComboBox:focus, QComboBox:on {{
    border: 1.5px solid #0066d6;
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border: none;
    background: transparent;
    border-top-right-radius: 7px;
    border-bottom-right-radius: 7px;
}}

QComboBox::down-arrow {{
    image: url("{_CHEVRON_DOWN_URI}");
    width: 12px;
    height: 12px;
}}

QComboBox QAbstractItemView {{
    background-color: #ffffff;
    border: 1px solid #cfcfe0;
    border-radius: 8px;
    padding: 4px;
    selection-background-color: #0066d6;
    selection-color: #ffffff;
    outline: 0;
}}

QComboBox QAbstractItemView::item {{
    min-height: 26px;
    padding: 3px 10px;
    border-radius: 5px;
}}

/* Harmonische, abgerundete Zahlenfelder (QSpinBox) ohne eckige 90er-Buttons */
QSpinBox {{
    background-color: #ffffff;
    border: 1px solid #c8c8d2;
    border-radius: 7px;
    padding: 4px 24px 4px 9px;
    min-height: 20px;
    color: #1d1d1f;
    font-weight: 500;
}}

QSpinBox:hover {{
    border-color: #a0a0ae;
}}

QSpinBox:focus {{
    border: 1.5px solid #0066d6;
}}

QSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 20px;
    border: none;
    border-left: 1px solid #e6e6ee;
    border-top-right-radius: 6px;
    background-color: #f7f7fa;
    margin-top: 1px;
    margin-right: 1px;
}}

QSpinBox::up-button:hover {{
    background-color: #eaeaf2;
}}

QSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 20px;
    border: none;
    border-left: 1px solid #e6e6ee;
    border-top: 1px solid #e6e6ee;
    border-bottom-right-radius: 6px;
    background-color: #f7f7fa;
    margin-bottom: 1px;
    margin-right: 1px;
}}

QSpinBox::down-button:hover {{
    background-color: #eaeaf2;
}}

QSpinBox::up-arrow {{
    image: url("{_CHEVRON_UP_SM_URI}");
    width: 9px;
    height: 7px;
}}

QSpinBox::down-arrow {{
    image: url("{_CHEVRON_DOWN_SM_URI}");
    width: 9px;
    height: 7px;
}}

/* Moderne Checkboxen & Radiobuttons (WCAG 2.5.8 Target Size >= 24px) */
QCheckBox, QRadioButton {{
    spacing: 8px;
    color: #1d1d1f;
    min-height: 25px;
    padding: 2px 0px;
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4.5px;
    border: 1px solid #b5b5c2;
    background-color: #ffffff;
}}

QCheckBox::indicator:hover {{
    border-color: #0066d6;
}}

QCheckBox::indicator:checked {{
    background-color: #0066d6;
    border-color: #0066d6;
    image: url("{_CHECK_WHITE_URI}");
}}

QRadioButton::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 8px;
    border: 1px solid #b5b5c2;
    background-color: #ffffff;
}}

QRadioButton::indicator:checked {{
    border: none;
    background-color: transparent;
    image: url("{_RADIO_CHECKED_URI}");
}}

QLabel#ToggleState {{
    min-width: 38px;
    min-height: 19px;
    padding: 1px 6px;
    border: 1px solid #b8b8c2;
    border-radius: 9px;
    background-color: #ececf1;
    color: #3a3a3c;
    font-size: 10px;
    font-weight: 700;
}}

QLabel#ToggleState[toggleState="on"] {{
    border-color: #78a68a;
    background-color: #e4f1e8;
    color: #14532d;
}}

QLabel#ToggleState[toggleState="off"] {{
    border-color: #b8b8c2;
    background-color: #ececf1;
    color: #3a3a3c;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: #c8c8d4;
    min-height: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: #9e9eae;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: #c8c8d4;
    min-width: 28px;
    border-radius: 4px;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

/* Linke Seitenleiste (Source List nach HIG + WCAG AA Kontrast) */
QTreeWidget#SourceSidebar {{
    background-color: #efeff3;
    border: none;
    border-right: 1px solid #dcdce2;
    outline: 0;
    padding-top: 8px;
    font-size: 13px;
    selection-background-color: transparent;
    show-decoration-selected: 0;
}}

QTreeWidget#SourceSidebar::branch {{
    background-color: transparent;
}}

QTreeWidget#SourceSidebar::branch:selected {{
    background-color: transparent;
}}

QTreeWidget#SourceSidebar::item {{
    height: 28px;
    padding-left: 6px;
    border-radius: 6px;
    margin: 1px 8px;
    color: #1d1d1f;
}}

QTreeWidget#SourceSidebar::item:disabled {{
    color: #545458;
    font-size: 11px;
    font-weight: 700;
    height: 24px;
    margin-top: 6px;
}}

QTreeWidget#SourceSidebar::item:selected {{
    background-color: #dcdce4;
    color: #1d1d1f;
    font-weight: 600;
}}

QTreeWidget#SourceSidebar::item:hover:!selected:!disabled {{
    background-color: rgba(0, 0, 0, 0.04);
}}

QFrame#SidebarFooter {{
    background-color: #efeff3;
    border-top: 1px solid #dcdce2;
    border-right: 1px solid #dcdce2;
}}

/* Tabellen: Klassische iTunes-Zebrastreifen */
QTableWidget {{
    background-color: #ffffff;
    alternate-background-color: #f1f4f9;
    gridline-color: transparent;
    border: none;
    selection-background-color: #0066d6;
    selection-color: #ffffff;
    outline: 0;
}}

QHeaderView::section {{
    background-color: #ffffff;
    color: #545458;
    font-weight: 600;
    font-size: 11px;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #e5e5ea;
}}

/* Buttons (WCAG AA: #0066d6 mit #ffffff -> Kontrast 5.4:1) */
QPushButton {{
    background-color: #ffffff;
    border: 1px solid #c8c8d2;
    border-radius: 7px;
    padding: 5px 13px;
    min-height: 20px;
    color: #1d1d1f;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: #f2f2f7;
    border-color: #a4a4b2;
}}

QPushButton:focus {{
    border: 1.5px solid #0066d6;
}}

/* All disabled actions should read as unavailable, not merely ignore clicks. */
QPushButton:disabled {{
    background-color: #f1f2f5;
    border-color: #d8dbe2;
    color: #858a94;
}}

QPushButton:disabled:hover {{
    background-color: #f1f2f5;
    border-color: #d8dbe2;
}}

QPushButton#PrimaryBtn {{
    background-color: #0066d6;
    border: 1px solid #0058ba;
    color: #ffffff;
    font-weight: 600;
    padding: 5px 15px;
}}

QPushButton#PrimaryBtn:hover {{
    background-color: #0055b8;
}}

/* Disabled sync controls must not retain the strong primary-action color. */
QPushButton#PrimaryBtn:disabled {{
    background-color: #d8dce3;
    border: 1px solid #c5cad3;
    color: #565d68;
}}

QPushButton#PrimaryBtn:disabled:hover {{
    background-color: #d8dce3;
    border-color: #c5cad3;
}}

QPushButton#IconBtn {{
    background-color: #ffffff;
    border: 1px solid #c8c8d2;
    border-radius: 7px;
    min-width: 30px;
    max-width: 30px;
    min-height: 28px;
    max-height: 28px;
    padding: 0px;
}}

QPushButton#IconBtn:hover {{
    background-color: #f2f2f7;
    border-color: #a0a0ae;
}}

QPushButton#IconBtn:focus {{
    border: 1.5px solid #0066d6;
}}

QPushButton#IconPrimaryBtn {{
    background-color: #0066d6;
    border: 1px solid #0058ba;
    border-radius: 7px;
    min-width: 32px;
    max-width: 32px;
    min-height: 28px;
    max-height: 28px;
    padding: 0px;
}}

QPushButton#IconPrimaryBtn:hover {{
    background-color: #0055b8;
}}

QPushButton#SegBtn {{
    background-color: #ececf1;
    border: 1px solid #c8c8d2;
    border-radius: 7px;
    padding: 0px;
    min-width: 32px;
    max-width: 32px;
    min-height: 28px;
    max-height: 28px;
    color: #2c2c2e;
}}

QPushButton#SegBtn:checked {{
    background-color: #dcecff;
    border: 2px solid #0066d6;
    color: #003f86;
}}

/* Karten & Container */
QFrame#Card {{
    background-color: #ffffff;
    border: 1px solid #dcdce4;
    border-radius: 10px;
}}

QFrame#ItunesDeviceSubBar {{
    background-color: #ebebf0;
    border-bottom: 1px solid #d5d5de;
}}

QFrame#ItunesCapacityBarFrame {{
    background-color: #f2f2f6;
    border-top: 1px solid #dcdce4;
}}

QFrame#HeaderBar {{
    background-color: #ffffff;
    border-bottom: 1px solid #e5e5ea;
}}

QFrame#PodSettingsBar {{
    background-color: #f8f8fa;
    border-bottom: 1px solid #e5e5ea;
}}

QTabWidget::pane {{
    border: 1px solid #dcdce4;
    border-radius: 8px;
    background: #ffffff;
}}

QTabBar::tab {{
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 7px 14px;
    margin-right: 4px;
    color: #545458;
    font-weight: 500;
}}

QTabBar::tab:selected {{
    color: #1d1d1f;
    font-weight: 600;
    border-bottom: 2px solid #0066d6;
}}

/* Cover-Grid */
QListWidget#CoverGrid {{
    background-color: #ffffff;
    border: none;
    outline: 0;
    padding: 16px;
}}

QListWidget#CoverGrid::item {{
    background-color: transparent;
    border-radius: 8px;
    padding: 8px;
    color: #1d1d1f;
}}

QListWidget#CoverGrid::item:hover {{
    background-color: #f4f4f8;
}}

QListWidget#CoverGrid::item:selected {{
    background-color: #e8f1ff;
    color: #004ea8;
    font-weight: 600;
}}

/* 3-Spalten-Browser */
QFrame#ColumnBrowser {{
    background-color: #f8f8fa;
    border-bottom: 1px solid #e5e5ea;
}}

QFrame#ColumnBrowser QListWidget {{
    background-color: #ffffff;
    border: 1px solid #dcdce4;
    border-radius: 7px;
    font-size: 12px;
    outline: 0;
}}

QFrame#ColumnBrowser QListWidget::item {{
    padding: 4px 8px;
}}

QFrame#ColumnBrowser QListWidget::item:selected {{
    background-color: #0066d6;
    color: #ffffff;
    font-weight: 600;
}}

/* Untere Statusleiste */
QFrame#BottomStatusBar {{
    background-color: #f2f2f5;
    border-top: 1px solid #dcdce2;
}}

QProgressBar {{
    background-color: #e5e5ea;
    border: none;
    border-radius: 4px;
}}

QProgressBar::chunk {{
    background-color: #0066d6;
    border-radius: 4px;
}}

QSlider::groove:horizontal {{
    height: 4px;
    background: #d0d0d8;
    border-radius: 2px;
}}

QSlider::sub-page:horizontal {{
    background: #0066d6;
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: #ffffff;
    border: 1px solid #787880;
    width: 12px;
    height: 12px;
    margin: -5px 0;
    border-radius: 6px;
}}

QSlider::groove:vertical {{
    width: 4px;
    background: #d0d0d8;
    border-radius: 2px;
}}

QSlider::add-page:vertical {{
    background: #0066d6;
    border-radius: 2px;
}}

QSlider::handle:vertical {{
    background: #ffffff;
    border: 1px solid #787880;
    width: 12px;
    height: 12px;
    margin: 0 -5px;
    border-radius: 6px;
}}
"""
