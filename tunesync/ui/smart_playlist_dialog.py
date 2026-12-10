"""Dialog zum Erstellen und Bearbeiten intelligenter Wiedergabelisten (Smart Playlists, Strg+Alt+N) wie in iTunes."""

from __future__ import annotations

import json
from typing import Any, Optional

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..core.database import Database

SMART_FIELDS: list[tuple[str, str]] = [
    ("genre", "Genre"),
    ("artist", "Künstler"),
    ("album", "Album"),
    ("title", "Titel"),
    ("rating", "Wertung (Sterne 0–5)"),
    ("play_count", "Wiedergaben (Zähler)"),
    ("year", "Jahr"),
    ("bitrate_kbps", "Bitrate (kbps)"),
    ("media_kind", "Medienart (music / audiobook / video)"),
]

SMART_OPERATORS: list[tuple[str, str]] = [
    ("contains", "enthält"),
    ("not_contains", "enthält nicht"),
    ("is", "ist"),
    ("is_not", "ist nicht"),
    ("starts_with", "beginnt mit"),
    ("gte", "ist größer oder gleich (>=)"),
    ("lte", "ist kleiner oder gleich (<=)"),
    ("gt", "ist größer als (>)"),
    ("lt", "ist kleiner als (<)"),
]

SORT_OPTIONS: list[tuple[str, str]] = [
    ("recently_added", "Zuletzt hinzugefügt"),
    ("most_played", "Am häufigsten gespielt"),
    ("highest_rated", "Höchste Wertung"),
    ("artist", "Künstler (A–Z)"),
    ("title", "Titel (A–Z)"),
    ("year_desc", "Neuestes Jahr zuerst"),
    ("random", "Zufällig"),
]


class _RuleRowWidget(QWidget):
    def __init__(
        self,
        parent: QWidget,
        on_remove: Any,
        initial: Optional[dict[str, Any]] = None,
    ) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(6)

        self.field_combo = QComboBox(self)
        for key, lbl in SMART_FIELDS:
            self.field_combo.addItem(lbl, key)

        self.op_combo = QComboBox(self)
        for key, lbl in SMART_OPERATORS:
            self.op_combo.addItem(lbl, key)

        self.val_edit = QLineEdit(self)
        self.val_edit.setPlaceholderText("Wert (z. B. Rock, 4, 2020 …)")

        self.rem_btn = QPushButton("−", self)
        self.rem_btn.setFixedWidth(30)
        self.rem_btn.setToolTip("Regel entfernen")
        self.rem_btn.clicked.connect(lambda: on_remove(self))

        lay.addWidget(self.field_combo, 2)
        lay.addWidget(self.op_combo, 2)
        lay.addWidget(self.val_edit, 3)
        lay.addWidget(self.rem_btn)

        if initial:
            idx_f = self.field_combo.findData(initial.get("field"))
            if idx_f >= 0:
                self.field_combo.setCurrentIndex(idx_f)
            idx_o = self.op_combo.findData(initial.get("op"))
            if idx_o >= 0:
                self.op_combo.setCurrentIndex(idx_o)
            self.val_edit.setText(str(initial.get("value", "")))

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": str(self.field_combo.currentData()),
            "op": str(self.op_combo.currentData()),
            "value": self.val_edit.text().strip(),
        }


class SmartPlaylistDialog(QDialog):
    """iTunes-inspirierter Regel-Baukasten für Intelligente Wiedergabelisten."""

    def __init__(
        self,
        db: Database,
        playlist_id: Optional[int] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.playlist_id = playlist_id
        self.created_or_updated_id: Optional[int] = None
        self.setWindowTitle(
            "Intelligente Wiedergabeliste bearbeiten" if playlist_id else "Neue intelligente Wiedergabeliste"
        )
        self.resize(650, 440)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("<b>Name der Liste:</b>"))
        self.name_edit = QLineEdit(self)
        self.name_edit.setPlaceholderText("z. B. 5-Sterne Favoriten, Ungespielte Klassiker, 90er Rock …")
        name_row.addWidget(self.name_edit, 1)
        root.addLayout(name_row)

        match_row = QHBoxLayout()
        match_row.addWidget(QLabel("Entspricht"))
        self.match_combo = QComboBox(self)
        self.match_combo.addItem("allen (UND)", "all")
        self.match_combo.addItem("einer beliebigen (ODER)", "any")
        match_row.addWidget(self.match_combo)
        match_row.addWidget(QLabel("der folgenden Regeln:"))
        match_row.addStretch()
        add_rule_btn = QPushButton("+ Regel hinzufügen", self)
        add_rule_btn.clicked.connect(lambda: self._add_rule_row())
        match_row.addWidget(add_rule_btn)
        root.addLayout(match_row)

        self.rules_container = QWidget(self)
        self.rules_layout = QVBoxLayout(self.rules_container)
        self.rules_layout.setContentsMargins(4, 4, 4, 4)
        self.rules_layout.setSpacing(4)
        self._rule_rows: list[_RuleRowWidget] = []
        root.addWidget(self.rules_container, 1)

        # Limit & Sortierung
        lim_row = QHBoxLayout()
        self.limit_chk = QCheckBox("Maximal", self)
        self.limit_spin = QSpinBox(self)
        self.limit_spin.setRange(1, 10000)
        self.limit_spin.setValue(25)
        self.sort_combo = QComboBox(self)
        for k, lbl in SORT_OPTIONS:
            self.sort_combo.addItem(lbl, k)
        lim_row.addWidget(self.limit_chk)
        lim_row.addWidget(self.limit_spin)
        lim_row.addWidget(QLabel("Titel, ausgewählt nach:"))
        lim_row.addWidget(self.sort_combo, 1)
        root.addLayout(lim_row)

        self.only_checked_chk = QCheckBox("Nur markierte Titel einbeziehen", self)
        root.addWidget(self.only_checked_chk)

        self.preview_lbl = QLabel("", self)
        self.preview_lbl.setStyleSheet("color: #007aff; font-weight: 600;")
        root.addWidget(self.preview_lbl)

        btn_row = QHBoxLayout()
        preview_btn = QPushButton("Treffer testen", self)
        preview_btn.clicked.connect(self._update_preview)
        btn_row.addWidget(preview_btn)
        btn_row.addStretch()
        cancel_btn = QPushButton("Abbrechen", self)
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Intelligente Liste speichern", self)
        save_btn.setObjectName("PrimaryBtn")
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)

        if playlist_id is not None:
            self._load_existing(playlist_id)
        else:
            self.name_edit.setText("Top-Bewertet (4+ Sterne)")
            self._add_rule_row({"field": "rating", "op": "gte", "value": "4"})
        self._update_preview()

    def _add_rule_row(self, initial: Optional[dict[str, Any]] = None) -> None:
        row = _RuleRowWidget(self.rules_container, self._remove_rule_row, initial=initial)
        self._rule_rows.append(row)
        self.rules_layout.addWidget(row)

    def _remove_rule_row(self, row: _RuleRowWidget) -> None:
        if len(self._rule_rows) <= 1:
            return
        self._rule_rows.remove(row)
        row.setParent(None)
        row.deleteLater()

    def _load_existing(self, pid: int) -> None:
        pl = self.db.get_playlist(pid)
        if not pl:
            return
        self.name_edit.setText(pl.get("name", ""))
        try:
            spec = json.loads(pl.get("smart_rules_json") or "{}")
        except Exception:
            spec = {}
        idx_m = self.match_combo.findData(spec.get("match", "all"))
        if idx_m >= 0:
            self.match_combo.setCurrentIndex(idx_m)
        lim = int(spec.get("limit") or 0)
        self.limit_chk.setChecked(lim > 0)
        if lim > 0:
            self.limit_spin.setValue(lim)
        idx_s = self.sort_combo.findData(spec.get("sort_by", "recently_added"))
        if idx_s >= 0:
            self.sort_combo.setCurrentIndex(idx_s)
        self.only_checked_chk.setChecked(bool(spec.get("only_checked", False)))
        rules = spec.get("rules") or []
        if rules:
            for r in rules:
                self._add_rule_row(r)
        else:
            self._add_rule_row()

    def build_spec(self) -> dict[str, Any]:
        return {
            "match": str(self.match_combo.currentData()),
            "rules": [r.to_dict() for r in self._rule_rows],
            "limit": int(self.limit_spin.value()) if self.limit_chk.isChecked() else 0,
            "sort_by": str(self.sort_combo.currentData()),
            "only_checked": self.only_checked_chk.isChecked(),
        }

    def _update_preview(self) -> None:
        matched = self.db.evaluate_smart_playlist(self.build_spec())
        self.preview_lbl.setText(f"⚡ Live-Vorschau: {len(matched)} passende Titel in deiner Mediathek")

    def _save(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Name fehlt", "Bitte gib einen Namen für die intelligente Wiedergabeliste ein.")
            return
        spec = self.build_spec()
        if self.playlist_id is not None:
            self.db.update_smart_playlist(self.playlist_id, name, spec)
            self.created_or_updated_id = self.playlist_id
        else:
            self.created_or_updated_id = self.db.create_smart_playlist(name, spec)
        self.accept()
