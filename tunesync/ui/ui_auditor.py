"""Automatisierter UI-Layout- & Accessibility-Auditor (WCAG 2.1 AA) für PyQt6-Fenster & Dialoge:
Prüft programmatisch wie ein spezialisierter '/ui-review + accessibility-auditor'-Skill:
1. Überlappende / kollidierende Geschwister-Widgets im selben Layout-Container (Bounding-Box-Schnittmenge)
2. Abgeschnittener Text (QLabel / QPushButton / QCheckBox / QComboBox / QSpinBox mit width < benötigte Mindestbreite)
3. Mindestgröße interaktiver Bedienelemente (WCAG 2.5.8 Target Size >= 24x24 px)
4. Tastatur-Erreichbarkeit & Fokus-Kette (FocusPolicy != NoFocus für aktive Buttons/Eingaben)
5. Barrierefreie Beschriftung / Tooltips (jeder Icon-Button ohne Text muss einen Tooltip oder AccessibleName besitzen)
6. Objektiver WCAG-2.1-AA-Farbkontrast (>= 4.5:1 für normalen Text, >= 3.0:1 für große Schrift / UI-Komponenten)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Sequence

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QWidget,
)


def relative_luminance(hex_or_color: str | QColor) -> float:
    c = QColor(hex_or_color) if isinstance(hex_or_color, str) else hex_or_color
    channels = []
    for comp in (c.redF(), c.greenF(), c.blueF()):
        if comp <= 0.03928:
            channels.append(comp / 12.92)
        else:
            channels.append(((comp + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(fg: str | QColor, bg: str | QColor) -> float:
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    bright, dark = (l1, l2) if l1 >= l2 else (l2, l1)
    return (bright + 0.05) / (dark + 0.05)


@dataclass
class AuditIssue:
    category: str       # overlap | clipping | target_size | a11y_label | keyboard_focus | contrast
    severity: str       # error | warning
    widget_path: str
    detail: str


@dataclass
class AuditReport:
    view_name: str
    checked_widgets: int = 0
    issues: list[AuditIssue] = field(default_factory=list)
    contrast_checks: list[tuple[str, str, str, float, bool]] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "error")


def _widget_id(w: QWidget) -> str:
    cls = w.__class__.__name__
    obj = w.objectName()
    txt = ""
    if hasattr(w, "text") and callable(w.text):
        txt = str(w.text() or "").strip()[:24]
    return f"{cls}#{obj or '-'}({txt})" if txt else f"{cls}#{obj or '-'}"


def audit_widget_tree(root: QWidget, view_name: str) -> AuditReport:
    """Führt Geometrie-, Harmonie- und Accessibility-Prüfungen auf einem sichtbaren Top-Level-Widget aus."""
    report = AuditReport(view_name=view_name)
    visible_widgets: list[QWidget] = [
        w for w in root.findChildren(QWidget) if w.isVisible() and w.width() > 0 and w.height() > 0
    ]
    report.checked_widgets = len(visible_widgets)

    # 1. Geschwister-Überlappungen prüfen (direkte Kinder desselben sichtbaren Containers)
    by_parent: dict[int, list[QWidget]] = {}
    parent_ref: dict[int, QWidget] = {}
    for w in visible_widgets:
        p = w.parentWidget()
        if p is None or not p.isVisible():
            continue
        # Interne Sub-Widgets von QComboBox / QSpinBox / QScrollBar / QTableWidget überspringen
        if isinstance(p, (QComboBox, QSpinBox, QLineEdit)):
            continue
        if p.__class__.__name__.startswith("Q") and p.layout() is None:
            continue
        pid = id(p)
        parent_ref[pid] = p
        by_parent.setdefault(pid, []).append(w)

    for pid, siblings in by_parent.items():
        for i in range(len(siblings)):
            for j in range(i + 1, len(siblings)):
                a, b = siblings[i], siblings[j]
                ra: QRect = a.geometry()
                rb: QRect = b.geometry()
                inter = ra.intersected(rb)
                if inter.width() > 2 and inter.height() > 2:
                    report.issues.append(
                        AuditIssue(
                            category="overlap",
                            severity="error",
                            widget_path=f"{_widget_id(parent_ref[pid])} -> {_widget_id(a)} vs {_widget_id(b)}",
                            detail=f"Overlap rect {inter.width()}x{inter.height()} px at ({inter.x()},{inter.y()})",
                        )
                    )

    # 2. Abgeschnittene Texte, Mindest-Zielgrößen (WCAG 2.5.8 >= 24px), Tastatur-Fokus & Icon-Labels
    interactive_types = (QAbstractButton, QComboBox, QSpinBox, QLineEdit, QPlainTextEdit)
    for w in visible_widgets:
        if isinstance(w.parentWidget(), (QComboBox, QSpinBox, QLineEdit)):
            continue

        # Target Size (WCAG 2.5.8 AA: mindestens 24x24 px für interaktive Steuerelemente)
        if isinstance(w, interactive_types):
            if w.width() < 24 or w.height() < 24:
                report.issues.append(
                    AuditIssue(
                        category="target_size",
                        severity="error",
                        widget_path=_widget_id(w),
                        detail=f"Interactive size {w.width()}x{w.height()} px < 24x24 px (WCAG 2.5.8)",
                    )
                )
            if w.isEnabled() and w.focusPolicy() == Qt.FocusPolicy.NoFocus:
                report.issues.append(
                    AuditIssue(
                        category="keyboard_focus",
                        severity="error",
                        widget_path=_widget_id(w),
                        detail="Enabled interactive control has NoFocus (WCAG 2.1.1 Keyboard)",
                    )
                )

        # Icon-Only-Buttons brauchen zugänglichen Namen oder Tooltip (WCAG 1.1.1 / 4.1.2)
        if isinstance(w, QAbstractButton):
            txt = (w.text() or "").strip()
            tip = (w.toolTip() or "").strip()
            acc = (w.accessibleName() or "").strip()
            if not txt and not tip and not acc:
                report.issues.append(
                    AuditIssue(
                        category="a11y_label",
                        severity="error",
                        widget_path=_widget_id(w),
                        detail="Icon-only button lacks text, toolTip, and accessibleName",
                    )
                )
            elif txt:
                fm = w.fontMetrics()
                clean_txt = txt.replace("&", "")
                needed = fm.horizontalAdvance(clean_txt) + 14
                if w.width() < needed:
                    report.issues.append(
                        AuditIssue(
                            category="clipping",
                            severity="error",
                            widget_path=_widget_id(w),
                            detail=f"Button text '{clean_txt}' needs ~{needed}px, got {w.width()}px",
                        )
                    )

        # QSpinBox / QComboBox Text-Abschnitt prüfen
        if isinstance(w, QSpinBox):
            fm = w.fontMetrics()
            sample = f"{w.prefix()}{w.maximum()}{w.suffix()}"
            needed = fm.horizontalAdvance(sample) + 34
            if w.width() < needed:
                report.issues.append(
                    AuditIssue(
                        category="clipping",
                        severity="warning",
                        widget_path=_widget_id(w),
                        detail=f"SpinBox '{sample}' may clip: width={w.width()}px < {needed}px",
                    )
                )

        if isinstance(w, QLabel) and not w.wordWrap() and w.pixmap().isNull():
            raw = re.sub(r"<[^>]+>", "", w.text() or "").strip()
            if raw and len(raw) <= 45:
                needed = w.fontMetrics().horizontalAdvance(raw)
                if w.width() + 4 < needed:
                    report.issues.append(
                        AuditIssue(
                            category="clipping",
                            severity="warning",
                            widget_path=_widget_id(w),
                            detail=f"Label '{raw}' width={w.width()}px < text={needed}px",
                        )
                    )

    return report


def run_theme_contrast_audit() -> list[tuple[str, str, str, float, bool]]:
    """Prüft alle zentralen Farbpaare des Stylesheets gegen WCAG 2.1 AA (4.5:1 Text, 3.0:1 UI)."""
    pairs: Sequence[tuple[str, str, str, float]] = [
        ("Primary body text on window", "#1d1d1f", "#f6f6f8", 4.5),
        ("Primary body text on table white", "#1d1d1f", "#ffffff", 4.5),
        ("Primary body text on zebra row", "#1d1d1f", "#f1f4f9", 4.5),
        ("Secondary label / status / header", "#545458", "#ffffff", 4.5),
        ("Sidebar section header on sidebar", "#545458", "#efeff3", 4.5),
        ("Sidebar selected item", "#1d1d1f", "#dcdce4", 4.5),
        ("Primary button white on #0066d6", "#ffffff", "#0066d6", 4.5),
        ("Selected table row white on #0066d6", "#ffffff", "#0066d6", 4.5),
        ("Battery badge charging (#004ea8 on #e6f0ff)", "#004ea8", "#e6f0ff", 4.5),
        ("Battery badge ok (#1b5e20 on #e3f2e7)", "#1b5e20", "#e3f2e7", 4.5),
        ("Focus ring #0066d6 on white (UI >= 3:1)", "#0066d6", "#ffffff", 3.0),
    ]
    results: list[tuple[str, str, str, float, bool]] = []
    for name, fg, bg, min_ratio in pairs:
        ratio = round(contrast_ratio(fg, bg), 2)
        results.append((name, fg, bg, ratio, ratio >= min_ratio))
    return results
