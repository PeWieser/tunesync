"""Create/edit dialog for local iTunes-style Podcast Stations."""

from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..core.database import Database
from ..core.i18n import tr
from .icons import make_glyph_icon


class PodcastStationDialog(QDialog):
    """A station is a named, ordered group of podcast subscriptions plus simple filters."""

    def __init__(
        self,
        db: Database,
        station_id: Optional[int] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.station_id = station_id
        self.setWindowTitle(tr("station.edit_title" if station_id else "station.new_title"))
        self.resize(520, 560)
        self.setMinimumSize(440, 420)

        station = db.get_podcast_station(station_id) if station_id is not None else None
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        root.addWidget(QLabel(tr("station.name"), self))
        self.name_edit = QLineEdit(self)
        self.name_edit.setText((station or {}).get("name", ""))
        root.addWidget(self.name_edit)

        self.only_unplayed_chk = QCheckBox(tr("station.only_unplayed"), self)
        self.only_unplayed_chk.setChecked(bool((station or {}).get("only_unplayed", 0)))
        root.addWidget(self.only_unplayed_chk)

        limit_row = QHBoxLayout()
        self.limit_lbl = QLabel(tr("station.limit"), self)
        self.limit_spin = QSpinBox(self)
        self.limit_spin.setRange(0, 9999)
        self.limit_spin.setSpecialValueText(tr("station.all_episodes"))
        self.limit_spin.setValue(int((station or {}).get("max_episodes", 0) or 0))
        limit_row.addWidget(self.limit_lbl)
        limit_row.addWidget(self.limit_spin)
        limit_row.addStretch()
        root.addLayout(limit_row)

        row = QHBoxLayout()
        row.addWidget(QLabel(tr("station.include_shows"), self), 1)
        self.select_all_btn = QPushButton(tr("station.select_all"), self)
        self.select_none_btn = QPushButton(tr("station.select_none"), self)
        self.select_all_btn.clicked.connect(lambda: self._set_all(True))
        self.select_none_btn.clicked.connect(lambda: self._set_all(False))
        row.addWidget(self.select_all_btn)
        row.addWidget(self.select_none_btn)
        root.addLayout(row)

        self.podcast_list = QListWidget(self)
        self.podcast_list.setAlternatingRowColors(True)
        selected = set((station or {}).get("podcast_ids", []))
        for podcast in db.list_podcasts():
            item = QListWidgetItem(podcast.get("title") or tr("station.untitled"), self.podcast_list)
            item.setData(Qt.ItemDataRole.UserRole, int(podcast["id"]))
            item.setIcon(make_glyph_icon("podcast", "#515154", 15))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if (station is None or int(podcast["id"]) in selected) else Qt.CheckState.Unchecked
            )
        root.addWidget(self.podcast_list, 1)

        self.hint_lbl = QLabel(tr("station.hint"), self)
        self.hint_lbl.setWordWrap(True)
        self.hint_lbl.setStyleSheet("color: #545458; font-size: 11px;")
        root.addWidget(self.hint_lbl)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Save,
            parent=self,
        )
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self._accept_if_valid)
        root.addWidget(buttons)

    def _set_all(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for idx in range(self.podcast_list.count()):
            self.podcast_list.item(idx).setCheckState(state)

    def _accept_if_valid(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, tr("station.name"), tr("station.name_required"))
            self.name_edit.setFocus()
            return
        if not any(
            self.podcast_list.item(idx).checkState() == Qt.CheckState.Checked
            for idx in range(self.podcast_list.count())
        ):
            QMessageBox.warning(self, tr("station.include_shows"), tr("station.choose_show"))
            return
        self.accept()

    def values(self) -> tuple[str, list[int], bool, int]:
        ids = [
            int(self.podcast_list.item(idx).data(Qt.ItemDataRole.UserRole))
            for idx in range(self.podcast_list.count())
            if self.podcast_list.item(idx).checkState() == Qt.CheckState.Checked
        ]
        return (
            self.name_edit.text().strip(),
            ids,
            self.only_unplayed_chk.isChecked(),
            int(self.limit_spin.value()),
        )
