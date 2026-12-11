"""Dialog zum Suchen im offiziellen Apple Podcast Verzeichnis und direkten Abonnieren per RSS/OPML."""

from __future__ import annotations

from typing import Any, Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.i18n import tr
from ..core.podcasts import PodcastEngine
from .icons import make_glyph_icon


class DirectorySearchWorker(QThread):
    results_ready = pyqtSignal(list)
    error_occurred = pyqtSignal(str)

    def __init__(self, engine: PodcastEngine, query: str) -> None:
        super().__init__()
        self.engine = engine
        self.query = query

    def run(self) -> None:
        try:
            res = self.engine.search_apple_directory(self.query)
            self.results_ready.emit(res)
        except Exception as exc:
            self.error_occurred.emit(str(exc))


class SubscribeWorker(QThread):
    subscribed = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def __init__(self, engine: PodcastEngine, feed_url: str, auto_dl: bool, keep_rule: str) -> None:
        super().__init__()
        self.engine = engine
        self.feed_url = feed_url
        self.auto_dl = auto_dl
        self.keep_rule = keep_rule

    def run(self) -> None:
        try:
            # Nur Feed + Metadaten holen; eigentlicher Episoden-Download läuft über die Hintergrund-Queue!
            res = self.engine.subscribe(
                self.feed_url,
                auto_download=self.auto_dl,
                keep_rule=self.keep_rule,
                download_latest_count=1 if self.auto_dl else 0,
                enqueue_downloads_cb=lambda _ids: None,
            )
            self.subscribed.emit(res)
        except Exception as exc:
            self.error_occurred.emit(str(exc))


class PodcastDirectoryDialog(QDialog):
    """iTunes-Stil Dialog: Apple Podcast Katalog durchsuchen, Feed-URL eingeben oder OPML importieren."""

    podcast_subscribed = pyqtSignal(dict)

    def __init__(self, engine: PodcastEngine, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.engine = engine
        self._search_worker: Optional[DirectorySearchWorker] = None
        self._sub_worker: Optional[SubscribeWorker] = None
        self._results: list[dict[str, Any]] = []

        self.setWindowTitle(tr("pod_dlg.title"))
        self.resize(740, 480)

        layout = QVBoxLayout(self)
        tabs = QTabWidget(self)
        layout.addWidget(tabs)

        # --- Tab 1: Apple Podcast Verzeichnis ---
        dir_tab = QWidget()
        dir_layout = QVBoxLayout(dir_tab)

        search_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.addAction(make_glyph_icon("search", "#86868b", 14), QLineEdit.ActionPosition.LeadingPosition)
        self.search_input.setPlaceholderText("Podcast")
        self.search_input.returnPressed.connect(self._start_search)
        self.search_btn = QPushButton()
        self.search_btn.setObjectName("IconPrimaryBtn")
        self.search_btn.setIcon(make_glyph_icon("search", "#ffffff", 15))
        self.search_btn.setToolTip("Suchen")
        self.search_btn.clicked.connect(self._start_search)
        search_row.addWidget(self.search_input, 1)
        search_row.addWidget(self.search_btn)
        dir_layout.addLayout(search_row)

        self.results_table = QTableWidget(0, 4)
        self.results_table.setHorizontalHeaderLabels(["Titel", "Autor", "Kategorie", "Folgen"])
        self.results_table.setAlternatingRowColors(True)
        self.results_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.results_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.results_table.verticalHeader().setVisible(False)
        hdr = self.results_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        dir_layout.addWidget(self.results_table, 1)

        opts_row = QHBoxLayout()
        self.auto_dl_chk = QCheckBox("Auto-Download")
        self.auto_dl_chk.setChecked(True)
        opts_row.addWidget(self.auto_dl_chk)
        opts_row.addStretch()
        self.keep_combo = QComboBox()
        self.keep_combo.addItem("Ungespielte", "unplayed")
        self.keep_combo.addItem("Letzte 3", "last_3")
        self.keep_combo.addItem("Letzte 5", "last_5")
        self.keep_combo.addItem("Letzte 10", "last_10")
        self.keep_combo.addItem("Alle", "all")
        opts_row.addWidget(self.keep_combo)
        dir_layout.addLayout(opts_row)

        action_row = QHBoxLayout()
        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("color: #545458; font-size: 11px;")
        self.sub_selected_btn = QPushButton()
        self.sub_selected_btn.setObjectName("IconPrimaryBtn")
        self.sub_selected_btn.setIcon(make_glyph_icon("plus", "#ffffff", 15))
        self.sub_selected_btn.setToolTip("Ausgewählten Podcast abonnieren")
        self.sub_selected_btn.clicked.connect(self._subscribe_selected)
        action_row.addWidget(self.status_lbl, 1)
        action_row.addWidget(self.sub_selected_btn)
        dir_layout.addLayout(action_row)

        tabs.addTab(dir_tab, "Katalog")

        # --- Tab 2: Direkte RSS-Feed-URL oder OPML ---
        rss_tab = QWidget()
        rss_layout = QVBoxLayout(rss_tab)
        rss_layout.addWidget(QLabel("<b>RSS</b>"))
        url_row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://…/feed.xml")
        self.sub_url_btn = QPushButton()
        self.sub_url_btn.setObjectName("IconPrimaryBtn")
        self.sub_url_btn.setIcon(make_glyph_icon("plus", "#ffffff", 15))
        self.sub_url_btn.setToolTip("Feed abonnieren")
        self.sub_url_btn.clicked.connect(self._subscribe_by_url)
        url_row.addWidget(self.url_input, 1)
        url_row.addWidget(self.sub_url_btn)
        rss_layout.addLayout(url_row)

        rss_layout.addSpacing(18)
        opml_row = QHBoxLayout()
        opml_row.addWidget(QLabel("<b>OPML</b>"))
        opml_btn = QPushButton()
        opml_btn.setObjectName("IconBtn")
        opml_btn.setIcon(make_glyph_icon("folder", "#3a3a3c", 15))
        opml_btn.setToolTip("OPML-Datei importieren")
        opml_btn.clicked.connect(self._import_opml)
        opml_row.addWidget(opml_btn)
        opml_row.addStretch()
        rss_layout.addLayout(opml_row)
        rss_layout.addStretch()

        tabs.addTab(rss_tab, "RSS / OPML")

    def _start_search(self) -> None:
        q = self.search_input.text().strip()
        if not q:
            return
        self.search_btn.setEnabled(False)
        self.status_lbl.setText(f"{q}…")
        self._search_worker = DirectorySearchWorker(self.engine, q)
        self._search_worker.results_ready.connect(self._on_results)
        self._search_worker.error_occurred.connect(self._on_error)
        self._search_worker.start()

    def _on_results(self, results: list[dict[str, Any]]) -> None:
        self.search_btn.setEnabled(True)
        self._results = results
        self.results_table.setRowCount(len(results))
        for r, item in enumerate(results):
            self.results_table.setItem(r, 0, QTableWidgetItem(item["title"]))
            self.results_table.setItem(r, 1, QTableWidgetItem(item["author"]))
            self.results_table.setItem(r, 2, QTableWidgetItem(item["category"]))
            cnt_item = QTableWidgetItem(str(item["track_count"]))
            cnt_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.results_table.setItem(r, 3, cnt_item)
        self.status_lbl.setText(str(len(results)))

    def _subscribe_selected(self) -> None:
        row = self.results_table.currentRow()
        if row < 0 or row >= len(self._results):
            return
        feed_url = self._results[row]["feed_url"]
        self._run_subscribe(feed_url)

    def _subscribe_by_url(self) -> None:
        url = self.url_input.text().strip()
        if not url:
            return
        self._run_subscribe(url)

    def _run_subscribe(self, feed_url: str) -> None:
        self.sub_selected_btn.setEnabled(False)
        self.sub_url_btn.setEnabled(False)
        self.status_lbl.setText("…")
        self._sub_worker = SubscribeWorker(
            self.engine,
            feed_url,
            self.auto_dl_chk.isChecked(),
            str(self.keep_combo.currentData()),
        )
        self._sub_worker.subscribed.connect(self._on_subscribed)
        self._sub_worker.error_occurred.connect(self._on_error)
        self._sub_worker.start()

    def _on_subscribed(self, info: dict[str, Any]) -> None:
        self.sub_selected_btn.setEnabled(True)
        self.sub_url_btn.setEnabled(True)
        self.status_lbl.setText(f"{info['title']} · {info['total_episodes']}")
        self.podcast_subscribed.emit(info)
        self.accept()

    def _import_opml(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "OPML-Datei wählen", "", "OPML Dateien (*.opml *.xml)")
        if not path:
            return
        cnt = self.engine.import_opml(path)
        self.podcast_subscribed.emit({"title": "OPML-Import", "total_episodes": cnt, "downloaded_now": 0})
        QMessageBox.information(self, "OPML Import", f"{cnt} Podcast-Feeds wurden importiert.")

    def _on_error(self, msg: str) -> None:
        self.search_btn.setEnabled(True)
        self.sub_selected_btn.setEnabled(True)
        self.sub_url_btn.setEnabled(True)
        self.status_lbl.setText(f"Fehler: {msg}")
        QMessageBox.warning(self, "Hinweis", f"Aktion konnte nicht abgeschlossen werden:\n{msg}")
