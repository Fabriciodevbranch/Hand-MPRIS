"""Dashboard widgets: sidebar navigation, status pills, circular volume gauge, gesture meters, theme cards, and process metrics."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from hand_mpris.ui.themes import ThemeSpec, get_theme


class SidebarNavButton(QPushButton):
    """Vertical icon + label navigation button for the left sidebar rail."""

    def __init__(self, icon_glyph: str, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("navBtn")
        self.setText(f"{icon_glyph}\n{label}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(78, 54)
        self.setProperty("active", False)

    def set_active(self, active: bool) -> None:
        self.setProperty("active", bool(active))
        self.style().unpolish(self)
        self.style().polish(self)


class TopStatusPill(QLabel):
    """Compact live telemetry pill displayed in the top header bar."""

    def __init__(self, text: str, tone: str = "neutral", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("topPill")
        self.setFixedHeight(28)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.set_pill(text, tone)

    def set_pill(self, text: str, tone: str = "neutral") -> None:
        self.setText(text)
        if self.property("tone") != tone:
            self.setProperty("tone", tone)
            self.style().unpolish(self)
            self.style().polish(self)
        needed_w = self.fontMetrics().horizontalAdvance(text) + 28
        self.setMinimumWidth(needed_w)
        self.updateGeometry()
        parent = self.parentWidget()
        if parent is not None and parent.layout() is not None:
            parent.layout().invalidate()
            parent.layout().activate()


class CircularVolumeGauge(QWidget):
    """Custom-painted circular arc volume gauge with vector speaker icon."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme: ThemeSpec = get_theme("lavender")
        self._volume_percent: int | None = None
        self._backend: str = ""
        self.setFixedSize(108, 114)
        self.setToolTip("Current audio output volume")

    def apply_theme(self, theme: ThemeSpec) -> None:
        self._theme = theme
        self.update()

    def set_volume(self, percent: int | None, backend: str = "") -> None:
        clamped = None if percent is None else max(0, min(100, int(round(percent))))
        if clamped != self._volume_percent or backend != self._backend:
            self._volume_percent = clamped
            self._backend = backend
            tip = (
                f"Volume: {clamped}% ({backend})"
                if clamped is not None and backend
                else (f"Volume: {clamped}%" if clamped is not None else "Volume unavailable")
            )
            self.setToolTip(tip)
            self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        ring_size = 82.0
        cx = self.width() / 2.0
        cy = 46.0
        rect = QRectF(cx - ring_size / 2.0, cy - ring_size / 2.0, ring_size, ring_size)

        # Open-bottom 270-degree arc: starts at bottom-left (225 deg) and sweeps clockwise (-270 deg)
        start_angle = 225 * 16
        full_span = -270 * 16

        # Background track arc
        track_pen = QPen(QColor(self._theme.gauge_track), 8.5)
        track_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(track_pen)
        p.drawArc(rect, start_angle, full_span)

        # Active volume sweep arc with theme dual-accent gradient
        if self._volume_percent is not None and self._volume_percent > 0:
            frac = self._volume_percent / 100.0
            sweep = int(round(full_span * frac))
            grad = QConicalGradient(QPointF(cx, cy), 225.0)
            c1 = QColor(self._theme.accent)
            c2 = QColor(self._theme.accent_alt)
            grad.setColorAt(0.0, c2)
            grad.setColorAt(0.35, c2)
            grad.setColorAt(0.75, c1)
            grad.setColorAt(1.0, c2)

            active_pen = QPen(grad, 8.5)
            active_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(active_pen)
            p.drawArc(rect, start_angle, sweep)

        # Centered vector speaker icon
        icon_color = QColor(self._theme.accent_alt if self._theme.is_dark else self._theme.accent)
        p.setPen(QPen(icon_color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)

        # Speaker body polygon
        sx = cx - 9.0
        sy = cy
        speaker = QPolygonF(
            [
                QPointF(sx - 4.0, sy - 4.5),
                QPointF(sx + 1.5, sy - 4.5),
                QPointF(sx + 7.5, sy - 9.5),
                QPointF(sx + 7.5, sy + 9.5),
                QPointF(sx + 1.5, sy + 4.5),
                QPointF(sx - 4.0, sy + 4.5),
            ]
        )
        p.drawPolygon(speaker)

        # Sound waves (1 wave for low, 2 waves for medium/high, X for 0%)
        if self._volume_percent == 0:
            p.drawLine(QPointF(sx + 11.0, sy - 4.0), QPointF(sx + 17.5, sy + 4.0))
            p.drawLine(QPointF(sx + 17.5, sy - 4.0), QPointF(sx + 11.0, sy + 4.0))
        else:
            p.drawArc(QRectF(sx + 7.0, sy - 6.0, 8.0, 12.0), -45 * 16, 90 * 16)
            if self._volume_percent is None or self._volume_percent >= 45:
                p.drawArc(QRectF(sx + 9.0, sy - 10.0, 13.0, 20.0), -45 * 16, 90 * 16)

        # Bottom label: "Volume: 78%"
        label_text = (
            f"Volume: {self._volume_percent}%"
            if self._volume_percent is not None
            else "Volume: —"
        )
        font = QFont(self.font())
        font.setPointSize(9)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor(self._theme.text_muted))
        p.drawText(
            QRectF(0, 91, self.width(), 20),
            Qt.AlignmentFlag.AlignCenter,
            label_text,
        )
        p.end()


class GestureActivityBar(QWidget):
    """Sleek themed gradient bar highlighting gesture readiness or live activation."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme: ThemeSpec = get_theme("lavender")
        self._level: float = 0.0
        self._active: bool = False
        self.setFixedHeight(16)
        self.setMinimumWidth(90)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def apply_theme(self, theme: ThemeSpec) -> None:
        self._theme = theme
        self.update()

    def set_state(self, level: float, active: bool = False) -> None:
        clamped = max(0.0, min(1.0, float(level)))
        if abs(clamped - self._level) > 0.01 or active != self._active:
            self._level = clamped
            self._active = active
            self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        bar_h = 8.0
        y = (h - bar_h) / 2.0
        radius = bar_h / 2.0

        # Trough
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self._theme.slider_trough))
        p.drawRoundedRect(QRectF(0.0, y, w, bar_h), radius, radius)

        # Filled gradient bar
        fill_w = max(0.0, w * self._level)
        if fill_w > 3.0:
            grad = QLinearGradient(0.0, 0.0, w, 0.0)
            c1 = QColor(self._theme.accent)
            c2 = QColor(self._theme.accent_alt)
            if not self._active:
                c1.setAlpha(155)
                c2.setAlpha(155)
            grad.setColorAt(0.0, c1)
            grad.setColorAt(1.0, c2)
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(0.0, y, fill_w, bar_h), radius, radius)

        # Centered "ACTIVE" cutout badge when firing / held
        if self._active and w >= 72.0:
            badge_w = 48.0
            bx = (w - badge_w) / 2.0
            p.setBrush(QColor(self._theme.card_bg))
            p.drawRoundedRect(QRectF(bx, 1.0, badge_w, h - 2.0), 6.0, 6.0)
            font = QFont(self.font())
            font.setPointSize(7)
            font.setBold(True)
            p.setFont(font)
            p.setPen(QColor(self._theme.accent_alt if self._theme.is_dark else self._theme.accent))
            p.drawText(QRectF(bx, 0.0, badge_w, h), Qt.AlignmentFlag.AlignCenter, "ACTIVE")

        p.end()


class GestureMeterRow(QWidget):
    """Single row inside the Home Gesture Activity panel showing real gesture -> action & live meter."""

    def __init__(self, gesture_label: str, action_label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(8)

        self._gesture_lbl = QLabel(gesture_label)
        self._gesture_lbl.setObjectName("rowTitle")
        self._gesture_lbl.setFixedWidth(114)

        arrow = QLabel("→")
        arrow.setObjectName("cardSubtle")
        arrow.setFixedWidth(14)
        arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._action_lbl = QLabel(action_label)
        self._action_lbl.setObjectName("gestureActionPill")
        self._action_lbl.setFixedWidth(120)
        self._action_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.bar = GestureActivityBar()

        self._pct_lbl = QLabel("Ready")
        self._pct_lbl.setObjectName("cardSubtle")
        self._pct_lbl.setFixedWidth(44)
        self._pct_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(self._gesture_lbl)
        layout.addWidget(arrow)
        layout.addWidget(self._action_lbl)
        layout.addWidget(self.bar, 1)
        layout.addWidget(self._pct_lbl)

    def set_labels(self, gesture_label: str, action_label: str) -> None:
        self._gesture_lbl.setText(gesture_label)
        self._action_lbl.setText(action_label)

    def set_activity(self, level: float, active: bool = False, status_text: str = "") -> None:
        self.bar.set_state(level, active=active)
        if status_text:
            self._pct_lbl.setText(status_text)
        elif active:
            self._pct_lbl.setText("Live")
        elif level > 0.05:
            self._pct_lbl.setText(f"{int(round(level * 100))}%")
        else:
            self._pct_lbl.setText("Ready")


class _ThemeMiniSwatch(QWidget):
    """Painted mini-dashboard preview for a ThemeSpec inside ThemePreviewCard."""

    def __init__(self, spec: ThemeSpec, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._spec = spec
        self.setFixedHeight(78)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = self._spec
        w = float(self.width())
        h = float(self.height())

        # Outer window frame
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 10.0, 10.0)
        p.setClipPath(clip)

        p.fillRect(QRectF(0, 0, w, h), QColor(t.window_bg))
        # Header bar
        p.fillRect(QRectF(0, 0, w, 16), QColor(t.header_bg))
        # Sidebar rail
        p.fillRect(QRectF(0, 16, 26, h - 16), QColor(t.sidebar_bg))
        p.fillRect(QRectF(3, 22, 20, 11), QColor(t.nav_active_bg))
        p.fillRect(QRectF(2, 22, 2.5, 11), QColor(t.accent_alt))

        # Two mini dashboard cards
        p.setPen(QPen(QColor(t.card_border), 1.0))
        p.setBrush(QColor(t.card_bg))
        p.drawRoundedRect(QRectF(33, 22, (w - 46) * 0.55, h - 29), 6.0, 6.0)
        p.drawRoundedRect(QRectF(39 + (w - 46) * 0.55, 22, (w - 46) * 0.45, h - 29), 6.0, 6.0)

        # Mini dark camera preview inside left card
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t.preview_bg))
        p.drawRoundedRect(QRectF(38, 28, (w - 46) * 0.55 - 10, 24), 4.0, 4.0)

        # Mini gradient bar inside right card
        rx = 45 + (w - 46) * 0.55
        rw = max(16.0, (w - 46) * 0.45 - 12)
        grad = QLinearGradient(rx, 0, rx + rw, 0)
        grad.setColorAt(0.0, QColor(t.accent))
        grad.setColorAt(1.0, QColor(t.accent_alt))
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(rx, 31, rw, 7), 3.5, 3.5)

        p.setBrush(QColor(t.switch_on))
        p.drawRoundedRect(QRectF(rx, 45, 24, 10), 5.0, 5.0)
        p.setBrush(QColor(t.switch_knob))
        p.drawEllipse(QRectF(rx + 15, 46.5, 7, 7))

        # Subtle outer border
        p.setClipping(False)
        p.setPen(QPen(QColor(t.card_border), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 10.0, 10.0)
        p.end()


class ThemePreviewCard(QFrame):
    """Interactive visual theme selection card for the Themes tab."""

    selected = Signal(str)

    def __init__(self, spec: ThemeSpec, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._spec = spec
        self.setObjectName("themeCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("selected", False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        layout.addWidget(_ThemeMiniSwatch(spec))

        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        title = QLabel(spec.label)
        title.setObjectName("cardTitle")
        self._badge = QLabel("Apply")
        self._badge.setObjectName("valueBadge")
        self._badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top_row.addWidget(title, 1)
        top_row.addWidget(self._badge)
        layout.addLayout(top_row)

        desc = QLabel(spec.description)
        desc.setObjectName("rowSubtitle")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        # Color swatch dots
        dots = QHBoxLayout()
        dots.setSpacing(6)
        for hex_color in (spec.window_bg, spec.card_bg, spec.accent, spec.accent_alt, spec.header_bg):
            dot = QFrame()
            dot.setFixedSize(16, 16)
            dot.setStyleSheet(
                f"background-color: {hex_color}; border: 1px solid {spec.card_border}; border-radius: 8px;"
            )
            dots.addWidget(dot)
        dots.addStretch(1)
        layout.addLayout(dots)

    def set_selected(self, is_selected: bool) -> None:
        self.setProperty("selected", bool(is_selected))
        self._badge.setText("Active" if is_selected else "Apply")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self._spec.key)
        super().mousePressEvent(event)


class ProcessMetrics:
    """Lightweight stdlib-only sampler for current process CPU % and RSS memory (MB)."""

    def __init__(self) -> None:
        t = os.times()
        self._last_cpu = float(t.user + t.system)
        self._last_wall = time.monotonic()
        self._cpu_count = max(1, os.cpu_count() or 1)

    def sample(self) -> tuple[float, int]:
        """Return (cpu_percent, memory_mb) for the current Python process."""
        now = time.monotonic()
        t = os.times()
        cur_cpu = float(t.user + t.system)
        dt = max(0.05, now - self._last_wall)
        dcpu = max(0.0, cur_cpu - self._last_cpu)
        self._last_wall = now
        self._last_cpu = cur_cpu

        cpu_pct = min(100.0, (dcpu / (dt * self._cpu_count)) * 100.0)
        mem_mb = self._read_rss_mb()
        return round(cpu_pct, 1), mem_mb

    @staticmethod
    def _read_rss_mb() -> int:
        # Linux /proc/self/status -> VmRSS in kB
        proc_status = Path("/proc/self/status")
        if proc_status.exists():
            try:
                for line in proc_status.read_text(encoding="utf-8").splitlines():
                    if line.startswith("VmRSS:"):
                        parts = line.split()
                        if len(parts) >= 2 and parts[1].isdigit():
                            return max(1, int(round(int(parts[1]) / 1024.0)))
            except OSError:
                pass

        # Windows Win32 GetProcessMemoryInfo fallback
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes

                class _ProcessMemoryCounters(ctypes.Structure):
                    _fields_ = [
                        ("cb", wintypes.DWORD),
                        ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t),
                    ]

                counters = _ProcessMemoryCounters()
                counters.cb = ctypes.sizeof(counters)
                handle = ctypes.windll.kernel32.GetCurrentProcess()
                if ctypes.windll.psapi.GetProcessMemoryInfo(
                    handle, ctypes.byref(counters), counters.cb
                ):
                    return max(1, int(round(counters.WorkingSetSize / (1024 * 1024))))
            except Exception:
                pass

        return 0
