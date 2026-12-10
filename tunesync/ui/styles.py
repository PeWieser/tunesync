"""Reduziertes Desktop-Stylesheet nach Apple Human Interface Guidelines (Clarity, Deference, Depth)."""

ITUNES_QSS = """
QMainWindow, QDialog {
    background-color: #f6f6f8;
    color: #1d1d1f;
    font-family: "Inter", "Ubuntu", "Cantarell", "Segoe UI", sans-serif;
    font-size: 13px;
}

/* Obere Toolbar: Flache, ruhige Oberfläche statt 2000er Farbverlauf */
QFrame#TopToolbar {
    background-color: #f2f2f5;
    border-bottom: 1px solid #dcdce2;
}

QFrame#LcdDisplay {
    background-color: #ffffff;
    border: 1px solid #dcdce2;
    border-radius: 8px;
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
    border: none;
    border-radius: 15px;
    min-width: 30px;
    min-height: 30px;
    padding: 0px;
}

QPushButton#TransportBtn:hover {
    background-color: rgba(0, 0, 0, 0.06);
}

QPushButton#PlayPauseBtn {
    background-color: #007aff;
    border: none;
    border-radius: 17px;
    min-width: 34px;
    min-height: 34px;
    padding: 0px;
}

QPushButton#PlayPauseBtn:hover {
    background-color: #0066d6;
}

QPushButton#SkipBtn {
    background-color: transparent;
    border: 1px solid #d4d4dc;
    border-radius: 6px;
    font-size: 11px;
    font-weight: 600;
    padding: 3px 7px;
    color: #3a3a3c;
    min-height: 24px;
}

QPushButton#SkipBtn:hover {
    background-color: #ffffff;
    border-color: #a8a8b3;
}

/* Suchfeld */
QLineEdit#SearchBox {
    background-color: #ffffff;
    border: 1px solid #d4d4dc;
    border-radius: 7px;
    padding: 5px 10px;
    font-size: 12px;
    color: #1d1d1f;
}

QLineEdit#SearchBox:focus {
    border: 1px solid #007aff;
}

QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background-color: #ffffff;
    border: 1px solid #d4d4dc;
    border-radius: 6px;
    padding: 4px 8px;
    color: #1d1d1f;
}

QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #007aff;
}

/* Linke Seitenleiste (Source List nach HIG) */
QTreeWidget#SourceSidebar {
    background-color: #efeff3;
    border: none;
    border-right: 1px solid #dcdce2;
    outline: 0;
    padding-top: 8px;
    font-size: 13px;
    selection-background-color: transparent;
    show-decoration-selected: 0;
}

QTreeWidget#SourceSidebar::branch {
    background-color: transparent;
}

QTreeWidget#SourceSidebar::branch:selected {
    background-color: transparent;
}

QTreeWidget#SourceSidebar::item {
    height: 28px;
    padding-left: 6px;
    border-radius: 6px;
    margin: 1px 8px;
    color: #1d1d1f;
}

QTreeWidget#SourceSidebar::item:disabled {
    color: #86868b;
    font-size: 11px;
    font-weight: 600;
    height: 24px;
    margin-top: 6px;
}

QTreeWidget#SourceSidebar::item:selected {
    background-color: #dcdce4;
    color: #1d1d1f;
    font-weight: 600;
}

QTreeWidget#SourceSidebar::item:hover:!selected:!disabled {
    background-color: rgba(0, 0, 0, 0.04);
}

QFrame#SidebarFooter {
    background-color: #efeff3;
    border-top: 1px solid #dcdce2;
    border-right: 1px solid #dcdce2;
}

/* Tabellen: Klassische iTunes-Zebrastreifen (jede 2. Zeile dezent kühler abgesetzt) */
QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #f3f5f8;
    gridline-color: transparent;
    border: none;
    selection-background-color: #007aff;
    selection-color: #ffffff;
    outline: 0;
}

QHeaderView::section {
    background-color: #ffffff;
    color: #86868b;
    font-weight: 600;
    font-size: 11px;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #e5e5ea;
}

/* Buttons: Ein einziger Primär-Akzent (#007aff), Sekundär-Buttons ruhig */
QPushButton {
    background-color: #ffffff;
    border: 1px solid #d4d4dc;
    border-radius: 6px;
    padding: 5px 11px;
    color: #1d1d1f;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #f2f2f7;
}

QPushButton#PrimaryBtn {
    background-color: #007aff;
    border: 1px solid #0070eb;
    color: #ffffff;
    font-weight: 600;
    padding: 5px 13px;
}

QPushButton#PrimaryBtn:hover {
    background-color: #0066d6;
}

/* Reine Icon-Buttons (selbsterklärend, kein Text) */
QPushButton#IconBtn {
    background-color: #ffffff;
    border: 1px solid #d4d4dc;
    border-radius: 7px;
    min-width: 30px;
    max-width: 30px;
    min-height: 28px;
    max-height: 28px;
    padding: 0px;
}

QPushButton#IconBtn:hover {
    background-color: #f2f2f7;
    border-color: #b8b8c4;
}

QPushButton#IconPrimaryBtn {
    background-color: #007aff;
    border: 1px solid #0070eb;
    border-radius: 7px;
    min-width: 32px;
    max-width: 32px;
    min-height: 28px;
    max-height: 28px;
    padding: 0px;
}

QPushButton#IconPrimaryBtn:hover {
    background-color: #0066d6;
}

/* Reine Icon-Segment-Umschalter */
QPushButton#SegBtn {
    background-color: #ececf1;
    border: 1px solid #d4d4dc;
    border-radius: 7px;
    padding: 0px;
    min-width: 32px;
    max-width: 32px;
    min-height: 28px;
    max-height: 28px;
    color: #3a3a3c;
}

QPushButton#SegBtn:checked {
    background-color: #ffffff;
    border-color: #a8a8b5;
    color: #007aff;
}

/* Karten & Container */
QFrame#Card {
    background-color: #ffffff;
    border: 1px solid #e2e2e8;
    border-radius: 10px;
}

QFrame#HeaderBar {
    background-color: #ffffff;
    border-bottom: 1px solid #e5e5ea;
}

QFrame#PodSettingsBar {
    background-color: #f8f8fa;
    border-bottom: 1px solid #e5e5ea;
}

QTabWidget::pane {
    border: 1px solid #e2e2e8;
    border-radius: 8px;
    background: #ffffff;
}

QTabBar::tab {
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 7px 14px;
    margin-right: 4px;
    color: #6e6e73;
    font-weight: 500;
}

QTabBar::tab:selected {
    color: #1d1d1f;
    font-weight: 600;
    border-bottom: 2px solid #007aff;
}

/* Cover-Grid */
QListWidget#CoverGrid {
    background-color: #ffffff;
    border: none;
    outline: 0;
    padding: 16px;
}

QListWidget#CoverGrid::item {
    background-color: transparent;
    border-radius: 8px;
    padding: 8px;
    color: #1d1d1f;
}

QListWidget#CoverGrid::item:hover {
    background-color: #f4f4f8;
}

QListWidget#CoverGrid::item:selected {
    background-color: #e8f1ff;
    color: #0055cc;
    font-weight: 600;
}

/* 3-Spalten-Browser */
QFrame#ColumnBrowser {
    background-color: #f8f8fa;
    border-bottom: 1px solid #e5e5ea;
}

QFrame#ColumnBrowser QListWidget {
    background-color: #ffffff;
    border: 1px solid #e2e2e8;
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

/* Untere Statusleiste */
QFrame#BottomStatusBar {
    background-color: #f2f2f5;
    border-top: 1px solid #dcdce2;
}

QProgressBar {
    background-color: #e5e5ea;
    border: none;
    border-radius: 4px;
}

QProgressBar::chunk {
    background-color: #007aff;
    border-radius: 4px;
}

QSlider::groove:horizontal {
    height: 4px;
    background: #d8d8de;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #007aff;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #ffffff;
    border: 1px solid #98989f;
    width: 12px;
    height: 12px;
    margin: -5px 0;
    border-radius: 6px;
}

QSlider::groove:vertical {
    width: 4px;
    background: #d8d8de;
    border-radius: 2px;
}

QSlider::add-page:vertical {
    background: #007aff;
    border-radius: 2px;
}

QSlider::handle:vertical {
    background: #ffffff;
    border: 1px solid #98989f;
    width: 12px;
    height: 12px;
    margin: 0 -5px;
    border-radius: 6px;
}
"""
