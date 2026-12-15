"""Reusable cozy Qt6 widgets mirroring our card-based Libadwaita design."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from hand_mpris.ui.themes import ThemeSpec, get_theme


class ToggleSwitch(QAbstractButton):
    """Smooth animated pill toggle switch styled for the active Hand MPRIS theme."""

    def __init__(self, parent: QWidget | None = None, checked: bool = False) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 26)

        self._theme: ThemeSpec = get_theme("lavender")
        self._knob_pos: float = 1.0 if checked else 0.0

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)

        self.toggled.connect(self._start_anim)

    def apply_theme(self, theme: ThemeSpec) -> None:
        self._theme = theme
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(46, 26)

    def setChecked(self, checked: bool) -> None:  # noqa: N802
        super().setChecked(checked)
        self._knob_pos = 1.0 if checked else 0.0
        self.update()

    def _start_anim(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._knob_pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def _on_anim_value(self, value: float) -> None:
        self._knob_pos = float(value)
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        radius = h / 2.0

        track_color = QColor(self._theme.switch_on if self.isChecked() else self._theme.switch_off)
        if not self.isEnabled():
            track_color.setAlpha(120)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_color)
        p.drawRoundedRect(QRectF(0, 0, w, h), radius, radius)

        margin = 3.0
        knob_d = h - 2.0 * margin
        x = margin + self._knob_pos * (w - knob_d - 2.0 * margin)
        knob_color = QColor(self._theme.switch_knob)
        if not self.isEnabled():
            knob_color.setAlpha(190)

        p.setBrush(knob_color)
        p.drawEllipse(QRectF(x, margin, knob_d, knob_d))
        p.end()


class _ElidedLabel(QLabel):
    """Single-line label that cleanly elides overflowing text with an ellipsis."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._full_text = text

    def setFullText(self, text: str) -> None:
        self._full_text = text
        self.setToolTip(text)
        self._update_elided()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_elided()

    def _update_elided(self) -> None:
        w = max(24, self.width() - 2)
        elided = QFontMetrics(self.font()).elidedText(
            self._full_text, Qt.TextElideMode.ElideRight, w
        )
        super().setText(elided)


class TelemetryChip(QFrame):
    """Compact telemetry card displayed inside the Hero Service Card."""

    def __init__(self, label_text: str, initial_value: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("telemetryChip")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(11, 8, 11, 8)
        layout.setSpacing(2)

        self._label = QLabel(label_text)
        self._label.setObjectName("telemetryLabel")
        self._value = _ElidedLabel(initial_value)
        self._value.setObjectName("telemetryValue")
        self._value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        layout.addWidget(self._label)
        layout.addWidget(self._value)

    def set_title(self, text: str) -> None:
        self._label.setText(text)

    def set_value(self, text: str) -> None:
        self._value.setFullText(text)


class SettingRow(QWidget):
    """Base horizontal preference row with title, subtitle, and right-aligned control."""

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(14, 11, 14, 11)
        self._layout.setSpacing(12)

        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(2)

        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName("rowTitle")
        self._title_lbl.setWordWrap(True)

        self._subtitle_lbl = QLabel(subtitle)
        self._subtitle_lbl.setObjectName("rowSubtitle")
        self._subtitle_lbl.setWordWrap(True)
        self._subtitle_lbl.setVisible(bool(subtitle))

        text_box.addWidget(self._title_lbl)
        text_box.addWidget(self._subtitle_lbl)
        self._layout.addLayout(text_box, 1)

        self._right_box = QHBoxLayout()
        self._right_box.setContentsMargins(0, 0, 0, 0)
        self._right_box.setSpacing(8)
        self._layout.addLayout(self._right_box, 0)

    def set_title(self, text: str) -> None:
        self._title_lbl.setText(text)

    def set_subtitle(self, text: str) -> None:
        self._subtitle_lbl.setText(text)
        self._subtitle_lbl.setVisible(bool(text))

    def add_control(self, widget: QWidget) -> None:
        self._right_box.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)


class SwitchRow(SettingRow):
    """Preference row with an animated ToggleSwitch."""

    toggled = Signal(bool)

    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(title, subtitle, parent)
        self.switch = ToggleSwitch()
        self.switch.toggled.connect(self.toggled.emit)
        self.add_control(self.switch)

    def is_active(self) -> bool:
        return self.switch.isChecked()

    def set_active(self, active: bool) -> None:
        self.switch.setChecked(bool(active))


class ComboRow(SettingRow):
    """Preference row with a QComboBox and optional suffix button."""

    selection_changed = Signal(int)

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        items: list[str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(title, subtitle, parent)
        self.combo = QComboBox()
        if items:
            self.combo.addItems(items)
        self.combo.currentIndexChanged.connect(self.selection_changed.emit)
        self.add_control(self.combo)

    def set_items(self, items: list[str], selected: int = 0) -> None:
        self.combo.blockSignals(True)
        try:
            self.combo.clear()
            self.combo.addItems(items)
            if items:
                self.combo.setCurrentIndex(max(0, min(len(items) - 1, selected)))
        finally:
            self.combo.blockSignals(False)

    def selected_index(self) -> int:
        return self.combo.currentIndex()

    def set_selected(self, idx: int) -> None:
        self.combo.blockSignals(True)
        try:
            if 0 <= idx < self.combo.count():
                self.combo.setCurrentIndex(idx)
        finally:
            self.combo.blockSignals(False)


class SliderRow(SettingRow):
    """Preference row with a horizontal slider and pill value badge."""

    value_changed = Signal(float)

    def __init__(
        self,
        title: str,
        subtitle: str,
        min_val: float,
        max_val: float,
        step: float,
        fmt: Callable[[float], str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(title, subtitle, parent)
        self._min = float(min_val)
        self._step = float(step)
        self._fmt = fmt
        steps = max(1, int(round((max_val - min_val) / step)))

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, steps)
        self.slider.setFixedWidth(138)

        self.badge = QLabel(fmt(min_val))
        self.badge.setObjectName("valueBadge")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.slider.valueChanged.connect(self._on_raw_changed)
        self.add_control(self.slider)
        self.add_control(self.badge)

    def _on_raw_changed(self, idx: int) -> None:
        val = self._min + idx * self._step
        self.badge.setText(self._fmt(val))
        self.value_changed.emit(val)

    def value(self) -> float:
        return self._min + self.slider.value() * self._step

    def set_value(self, val: float) -> None:
        idx = int(round((val - self._min) / self._step))
        idx = max(self.slider.minimum(), min(self.slider.maximum(), idx))
        self.slider.blockSignals(True)
        try:
            self.slider.setValue(idx)
            self.badge.setText(self._fmt(self._min + idx * self._step))
        finally:
            self.slider.blockSignals(False)


class EntryRow(SettingRow):
    """Preference row with an editable QLineEdit."""

    text_changed = Signal(str)

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        initial_text: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(title, subtitle, parent)
        self.entry = QLineEdit(initial_text)
        self.entry.textChanged.connect(self.text_changed.emit)
        self.add_control(self.entry)

    def text(self) -> str:
        return self.entry.text()

    def set_text(self, value: str) -> None:
        if self.entry.text() != value:
            self.entry.blockSignals(True)
            try:
                self.entry.setText(value)
            finally:
                self.entry.blockSignals(False)


class ActionRow(SettingRow):
    """Preference row with an optional pill action button."""

    clicked = Signal()

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        button_label: str = "",
        button_tooltip: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(title, subtitle, parent)
        self.button: QPushButton | None = None
        if button_label:
            btn = QPushButton(button_label)
            btn.setObjectName("pillBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if button_tooltip:
                btn.setToolTip(button_tooltip)
            btn.clicked.connect(self.clicked.emit)
            self.add_control(btn)
            self.button = btn


class PreferenceSection(QWidget):
    """Titled rounded card section with hairline dividers between rows."""

    def __init__(
        self,
        title: str,
        description: str = "",
        header_button: tuple[str, Callable[[], None]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)

        header_row = QHBoxLayout()
        header_row.setContentsMargins(4, 0, 4, 0)
        header_row.setSpacing(8)

        titles = QVBoxLayout()
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(1)

        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName("sectionTitle")
        self._desc_lbl = QLabel(description)
        self._desc_lbl.setObjectName("sectionDescription")
        self._desc_lbl.setWordWrap(True)
        self._desc_lbl.setVisible(bool(description))

        titles.addWidget(self._title_lbl)
        titles.addWidget(self._desc_lbl)
        header_row.addLayout(titles, 1)

        if header_button is not None:
            btn_text, btn_cb = header_button
            btn = QPushButton(btn_text)
            btn.setObjectName("pillBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(btn_cb)
            header_row.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)

        outer.addLayout(header_row)

        self._card = QFrame()
        self._card.setObjectName("prefCard")
        self._card_layout = QVBoxLayout(self._card)
        self._card_layout.setContentsMargins(0, 2, 0, 2)
        self._card_layout.setSpacing(0)
        outer.addWidget(self._card)

        self._rows: list[tuple[QWidget, QFrame | None]] = []

    def set_title(self, title: str) -> None:
        self._title_lbl.setText(title)

    def set_description(self, description: str) -> None:
        self._desc_lbl.setText(description)
        self._desc_lbl.setVisible(bool(description))

    def add_row(self, row: QWidget) -> None:
        divider: QFrame | None = None
        if self._rows:
            divider = QFrame()
            divider.setObjectName("rowDivider")
            divider.setFrameShape(QFrame.Shape.HLine)
            self._card_layout.addWidget(divider)
        self._card_layout.addWidget(row)
        self._rows.append((row, divider))

    def refresh_dividers(self) -> None:
        """Show dividers only between currently visible rows."""
        seen_visible = False
        for row, divider in self._rows:
            vis = not row.isHidden()
            if divider is not None:
                divider.setVisible(vis and seen_visible)
            if vis:
                seen_visible = True
