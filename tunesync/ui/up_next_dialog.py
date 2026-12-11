"""Small editable "Up Next" queue window inspired by iTunes' Up Next panel."""

from __future__ import annotations

from typing import Any, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.i18n import tr
from .icons import make_glyph_icon


class UpNextDialog(QDialog):
    order_changed = pyqtSignal(list)
    remove_requested = pyqtSignal(int)
    play_requested = pyqtSignal(int)
    clear_requested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("queue.title"))
        self.resize(420, 500)
        self.setMinimumSize(340, 300)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)
        self.now_lbl = QLabel(tr("queue.now_playing_none"), self)
        self.now_lbl.setObjectName("QueueNowPlaying")
        self.now_lbl.setStyleSheet("font-weight: 700; color: #1d1d1f; padding: 4px 2px;")
        root.addWidget(self.now_lbl)

        self.up_next_lbl = QLabel(tr("queue.up_next"), self)
        self.up_next_lbl.setStyleSheet("color: #6e6e73; font-size: 11px; font-weight: 600;")
        root.addWidget(self.up_next_lbl)

        self.list_widget = QListWidget(self)
        self.list_widget.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.list_widget.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list_widget.setToolTip(tr("queue.reorder_hint"))
        self.list_widget.model().rowsMoved.connect(self._emit_order)
        self.list_widget.itemDoubleClicked.connect(self._play_selected)
        root.addWidget(self.list_widget, 1)

        actions = QHBoxLayout()
        self.remove_btn = QPushButton(self)
        self.remove_btn.setObjectName("IconBtn")
        self.remove_btn.setIcon(make_glyph_icon("minus", "#3a3a3c", 14))
        self.remove_btn.setToolTip(tr("queue.remove"))
        self.remove_btn.setAccessibleName(tr("queue.remove"))
        self.remove_btn.clicked.connect(self._remove_selected)
        self.clear_btn = QPushButton(tr("queue.clear"), self)
        self.clear_btn.setObjectName("TextBtn")
        self.clear_btn.clicked.connect(self.clear_requested.emit)
        self.close_btn = QPushButton(tr("queue.close"), self)
        self.close_btn.setObjectName("PrimaryBtn")
        self.close_btn.clicked.connect(self.hide)
        actions.addWidget(self.remove_btn)
        actions.addWidget(self.clear_btn)
        actions.addStretch()
        actions.addWidget(self.close_btn)
        root.addLayout(actions)

    def update_items(self, current: Optional[dict[str, Any]], upcoming: list[dict[str, Any]]) -> None:
        if current:
            source = current.get("subtitle") or current.get("kind_label") or ""
            self.now_lbl.setText(f"{tr('queue.now_playing')}: {current.get('title', '')}" + (f" · {source}" if source else ""))
        else:
            self.now_lbl.setText(tr("queue.now_playing_none"))
        self.list_widget.clear()
        for index, entry in enumerate(upcoming):
            title = str(entry.get("title") or tr("queue.untitled"))
            subtitle = str(entry.get("subtitle") or entry.get("kind_label") or "")
            label = f"{index + 1}.  {title}" + (f"\n     {subtitle}" if subtitle else "")
            item = QListWidgetItem(label, self.list_widget)
            item.setData(Qt.ItemDataRole.UserRole, int(entry["queue_token"]))
            item.setIcon(make_glyph_icon("podcast" if entry.get("kind") == "episode" else "music", "#515154", 15))
            item.setToolTip(tr("queue.reorder_hint"))
        self.up_next_lbl.setText(f"{tr('queue.up_next')} · {len(upcoming)}")

    def _emit_order(self, *_args) -> None:
        tokens = [
            int(self.list_widget.item(row).data(Qt.ItemDataRole.UserRole))
            for row in range(self.list_widget.count())
        ]
        self.order_changed.emit(tokens)

    def _remove_selected(self) -> None:
        row = self.list_widget.currentRow()
        item = self.list_widget.takeItem(row) if row >= 0 else None
        if item is None:
            return
        token = int(item.data(Qt.ItemDataRole.UserRole))
        self.remove_requested.emit(token)
        self._emit_order()

    def _play_selected(self, item: QListWidgetItem) -> None:
        self.play_requested.emit(int(item.data(Qt.ItemDataRole.UserRole)))
