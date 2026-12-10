"""Authentisches iTunes / Apple Music inspiriertes Stylesheet für PyQt6 unter Linux."""

ITUNES_QSS = """
QMainWindow, QDialog {
    background-color: #f5f5f7;
    color: #1d1d1f;
    font-family: "Inter", "Ubuntu", "Cantarell", "Segoe UI", sans-serif;
    font-size: 13px;
}

/* Obere iTunes Transport- & LCD-Leiste */
QFrame#TopToolbar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #ededf0, stop:0.5 #e2e2e6, stop:1 #d5d5da);
    border-bottom: 1px solid #b8b8bf;
}

QFrame#LcdDisplay {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #fbfbfd, stop:1 #ececf0);
    border: 1px solid #c4c4cb;
    border-radius: 7px;
}

QLabel#LcdTitle {
    color: #1d1d1f;
    font-weight: 600;
    font-size: 13px;
}

QLabel#LcdSub {
    color: #6e6e73;
    font-size: 11px;
}

QPushButton#TransportBtn {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 15px;
    font-size: 15px;
    font-weight: bold;
    color: #2c2c2e;
    min-width: 30px;
    min-height: 30px;
}

QPushButton#TransportBtn:hover {
    background-color: rgba(0, 0, 0, 0.07);
}

QPushButton#PlayPauseBtn {
    background-color: #007aff;
    border: none;
    border-radius: 18px;
    font-size: 16px;
    font-weight: bold;
    color: #ffffff;
    min-width: 36px;
    min-height: 36px;
}

QPushButton#PlayPauseBtn:hover {
    background-color: #0062cc;
}

/* Suchfeld oben rechts */
QLineEdit#SearchBox {
    background-color: #ffffff;
    border: 1px solid #c6c6cc;
    border-radius: 13px;
    padding: 4px 12px;
    font-size: 12px;
    color: #1d1d1f;
}

QLineEdit#SearchBox:focus {
    border: 1px solid #007aff;
}

/* Linke iTunes Quellen-Seitenleiste */
QTreeWidget#SourceSidebar {
    background-color: #e8e9ed;
    border: none;
    border-right: 1px solid #cbcbd0;
    outline: 0;
    padding-top: 6px;
    font-size: 13px;
}

QTreeWidget#SourceSidebar::item {
    height: 28px;
    padding-left: 6px;
    border-radius: 6px;
    margin: 1px 6px;
    color: #1d1d1f;
}

QTreeWidget#SourceSidebar::item:selected {
    background-color: #007aff;
    color: #ffffff;
    font-weight: 600;
}

QTreeWidget#SourceSidebar::item:hover:!selected {
    background-color: rgba(0, 0, 0, 0.05);
}

/* Tabellen wie in iTunes (alternierende Zeilen, klare Header) */
QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #f7f8fa;
    gridline-color: #ededf0;
    border: none;
    selection-background-color: #007aff;
    selection-color: #ffffff;
    outline: 0;
}

QHeaderView::section {
    background-color: #f2f2f5;
    color: #515154;
    font-weight: 600;
    font-size: 11px;
    padding: 5px 8px;
    border: none;
    border-right: 1px solid #e0e0e5;
    border-bottom: 1px solid #d1d1d6;
}

/* Standard-Buttons & Primär-Aktionen */
QPushButton {
    background-color: #ffffff;
    border: 1px solid #c7c7cc;
    border-radius: 6px;
    padding: 5px 12px;
    color: #1d1d1f;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #f0f0f5;
}

QPushButton#PrimaryBtn {
    background-color: #007aff;
    border: 1px solid #006ae6;
    color: #ffffff;
    font-weight: 600;
    padding: 6px 15px;
}

QPushButton#PrimaryBtn:hover {
    background-color: #0062cc;
}

QPushButton#AccentPurpleBtn {
    background-color: #8e44ad;
    border: 1px solid #7d3c98;
    color: #ffffff;
    font-weight: 600;
    padding: 6px 14px;
}

QPushButton#AccentPurpleBtn:hover {
    background-color: #732d91;
}

/* Karten für Geräte-Übersicht & Podcast-Details */
QFrame#Card {
    background-color: #ffffff;
    border: 1px solid #dcdce2;
    border-radius: 10px;
}

QFrame#HeaderBar {
    background-color: #ffffff;
    border-bottom: 1px solid #e0e0e6;
}

QFrame#PodSettingsBar {
    background-color: #f5f3f9;
    border-bottom: 1px solid #dcd6e8;
}

QFrame#SidebarFooter {
    background-color: #dfe0e5;
    border-top: 1px solid #c5c5cc;
    border-right: 1px solid #cbcbd0;
}

QTabWidget::pane {
    border: 1px solid #d6d6dc;
    border-radius: 8px;
    background: #ffffff;
}

QTabBar::tab {
    background: #e9e9ee;
    border: 1px solid #d1d1d6;
    padding: 6px 16px;
    margin-right: 2px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    color: #3a3a3c;
}

QTabBar::tab:selected {
    background: #ffffff;
    color: #007aff;
    font-weight: 600;
    border-bottom-color: #ffffff;
}

/* iTunes Cover-Grid-Ansicht (QListWidget IconMode) */
QListWidget#CoverGrid {
    background-color: #ffffff;
    border: none;
    outline: 0;
    padding: 14px;
}

QListWidget#CoverGrid::item {
    background-color: transparent;
    border-radius: 10px;
    padding: 8px;
    color: #1d1d1f;
}

QListWidget#CoverGrid::item:hover {
    background-color: #f2f4f9;
}

QListWidget#CoverGrid::item:selected {
    background-color: #e5f0ff;
    color: #0055cc;
    font-weight: 600;
}

/* Segment-Umschalter (Liste / Cover-Grid) */
QPushButton#SegBtn {
    background-color: #efeff4;
    border: 1px solid #c7c7cc;
    padding: 5px 14px;
    min-width: 86px;
    font-size: 12px;
    color: #3a3a3c;
}

QPushButton#SegBtn:checked {
    background-color: #007aff;
    border-color: #006ae6;
    color: #ffffff;
    font-weight: 600;
}

/* Untere Status- & Speicherbalken-Leiste */
QFrame#BottomStatusBar {
    background-color: #ebebf0;
    border-top: 1px solid #c8c8ce;
}

QSlider::groove:horizontal {
    height: 4px;
    background: #d1d1d6;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #007aff;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #ffffff;
    border: 1px solid #8e8e93;
    width: 12px;
    height: 12px;
    margin: -5px 0;
    border-radius: 6px;
}

/* Klassischer 3-Spalten-Browser (Strg+B: Genres | Künstler | Alben) */
QFrame#ColumnBrowser {
    background-color: #f4f5f8;
    border-bottom: 1px solid #cfd0d6;
}

QFrame#ColumnBrowser QListWidget {
    background-color: #ffffff;
    border: 1px solid #dcdce2;
    border-radius: 6px;
    font-size: 12px;
    outline: 0;
}

QFrame#ColumnBrowser QListWidget::item {
    padding: 4px 8px;
}

QFrame#ColumnBrowser QListWidget::item:selected {
    background-color: #007aff;
    color: #ffffff;
    font-weight: 600;
}

/* Kompakte Podcast-Skip- & Tempo-Buttons in der oberen Transportleiste */
QPushButton#SkipBtn {
    background-color: rgba(255, 255, 255, 0.72);
    border: 1px solid #c4c4cc;
    border-radius: 12px;
    font-size: 11px;
    font-weight: 600;
    padding: 3px 8px;
    color: #2c2c2e;
    min-height: 24px;
}

QPushButton#SkipBtn:hover {
    background-color: #ffffff;
    border-color: #007aff;
}
"""
