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

from ..core.podcasts import PodcastEngine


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

        self.setWindowTitle("Podcast abonnieren — Apple Podcast Verzeichnis & RSS")
        self.resize(780, 520)

        layout = QVBoxLayout(self)
        tabs = QTabWidget(self)
        layout.addWidget(tabs)

        # --- Tab 1: Apple Podcast Verzeichnis ---
        dir_tab = QWidget()
        dir_layout = QVBoxLayout(dir_tab)

        search_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Im offiziellen iTunes / Apple Podcast Katalog suchen (z. B. 'Zeit Verbrechen', 'Lanz & Precht', 'Linux')...")
        self.search_input.returnPressed.connect(self._start_search)
        self.search_btn = QPushButton("Suchen")
        self.search_btn.setObjectName("PrimaryBtn")
        self.search_btn.clicked.connect(self._start_search)
        search_row.addWidget(self.search_input, 1)
        search_row.addWidget(self.search_btn)
        dir_layout.addLayout(search_row)

        self.results_table = QTableWidget(0, 4)
        self.results_table.setHorizontalHeaderLabels(["Podcast-Titel", "Autor / Studio", "Kategorie", "Folgen"])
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
        self.auto_dl_chk = QCheckBox("Neue Folgen automatisch herunterladen (wie iTunes)")
        self.auto_dl_chk.setChecked(True)
        opts_row.addWidget(self.auto_dl_chk)
        opts_row.addStretch()
        opts_row.addWidget(QLabel("Folgen behalten:"))
        self.keep_combo = QComboBox()
        self.keep_combo.addItem("Alle ungespielten Folgen", "unplayed")
        self.keep_combo.addItem("Letzte 3 Folgen", "last_3")
        self.keep_combo.addItem("Letzte 5 Folgen", "last_5")
        self.keep_combo.addItem("Letzte 10 Folgen", "last_10")
        self.keep_combo.addItem("Alle Folgen behalten", "all")
        opts_row.addWidget(self.keep_combo)
        dir_layout.addLayout(opts_row)

        action_row = QHBoxLayout()
        self.status_lbl = QLabel("Tipp: Wähle einen Podcast aus der Liste und klicke auf 'Abonnieren'.")
        self.sub_selected_btn = QPushButton("Ausgewählten Podcast abonnieren")
        self.sub_selected_btn.setObjectName("AccentPurpleBtn")
        self.sub_selected_btn.clicked.connect(self._subscribe_selected)
        action_row.addWidget(self.status_lbl, 1)
        action_row.addWidget(self.sub_selected_btn)
        dir_layout.addLayout(action_row)

        tabs.addTab(dir_tab, "Apple Podcast Katalog")

        # --- Tab 2: Direkte RSS-Feed-URL oder OPML ---
        rss_tab = QWidget()
        rss_layout = QVBoxLayout(rss_tab)
        rss_layout.addWidget(QLabel("<b>Podcast per RSS-/Atom-Feed-URL abonnieren</b> (entspricht 'Erweitert → Podcast abonnieren...' in iTunes):"))
        url_row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://beispiel.de/podcast/feed.xml")
        self.sub_url_btn = QPushButton("Feed abonnieren")
        self.sub_url_btn.setObjectName("PrimaryBtn")
        self.sub_url_btn.clicked.connect(self._subscribe_by_url)
        url_row.addWidget(self.url_input, 1)
        url_row.addWidget(self.sub_url_btn)
        rss_layout.addLayout(url_row)

        rss_layout.addSpacing(18)
        rss_layout.addWidget(QLabel("<b>OPML-Abonnementliste aus iTunes / anderen Podcast-Apps importieren:</b>"))
        opml_btn = QPushButton("OPML-Datei importieren...")
        opml_btn.clicked.connect(self._import_opml)
        rss_layout.addWidget(opml_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        rss_layout.addStretch()

        tabs.addTab(rss_tab, "RSS-Feed URL / OPML")

    def _start_search(self) -> None:
        q = self.search_input.text().strip()
        if not q:
            return
        self.search_btn.setEnabled(False)
        self.status_lbl.setText(f"Durchsuche Apple Podcast Verzeichnis nach '{q}'...")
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
        self.status_lbl.setText(f"{len(results)} Podcasts gefunden.")

    def _subscribe_selected(self) -> None:
        row = self.results_table.currentRow()
        if row < 0 or row >= len(self._results):
            QMessageBox.information(self, "Auswahl fehlt", "Bitte wähle zuerst einen Podcast in der Tabelle aus.")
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
        self.status_lbl.setText("Lade Podcast-Feed und richte automatische Synchronisierung ein...")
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
        self.status_lbl.setText(
            f"Abonniert: '{info['title']}' ({info['total_episodes']} Folgen erkannt, {info['downloaded_now']} direkt geladen)."
        )
        self.podcast_subscribed.emit(info)
        QMessageBox.information(
            self,
            "Podcast abonniert",
            f"'{info['title']}' wurde erfolgreich abonniert!\n\n"
            f"Erkannte Episoden: {info['total_episodes']}\n"
            f"Sofort heruntergeladen: {info['downloaded_now']}",
        )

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
