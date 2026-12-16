"""Live Audio & Media Status card displaying Now Playing metadata, controls, progress, and circular volume gauge."""

from __future__ import annotations

import logging
import threading
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlparse

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from hand_mpris.mpris import MediaTrackStatus, sanitize_art_url
from hand_mpris.ui.dashboard_widgets import CircularVolumeGauge
from hand_mpris.ui.themes import ThemeSpec, get_theme
from hand_mpris.ui.widgets import _ElidedLabel

logger = logging.getLogger(__name__)

_MAX_ART_BYTES = 2 * 1024 * 1024
_MAX_ART_CACHE = 24


def format_media_time(seconds: float | None) -> str:
    """Format seconds as MM:SS (or H:MM:SS for long tracks)."""
    if seconds is None or seconds < 0:
        return "--:--"
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _make_rounded_pixmap(source: QPixmap, size: int = 74, radius: float = 10.0) -> QPixmap:
    """Crop-scale a QPixmap to a crisp rounded square."""
    scaled = source.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x_off = max(0, (scaled.width() - size) // 2)
    y_off = max(0, (scaled.height() - size) // 2)
    cropped = scaled.copy(x_off, y_off, size, size)

    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    p.setClipPath(path)
    p.drawPixmap(0, 0, cropped)
    p.end()
    return out


class MediaStatusCard(QFrame):
    """Dashboard card displaying live MPRIS / GSMTC media playback and volume."""

    previous_clicked = Signal()
    play_pause_clicked = Signal(bool)  # True -> Play requested, False -> Pause requested
    next_clicked = Signal()
    _art_fetched = Signal(str, bytes)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dashCard")
        self._theme: ThemeSpec = get_theme("lavender")
        self._is_playing: bool = False
        self._current_art_url: str = ""
        self._art_cache: dict[str, bytes] = {}
        self._art_inflight: set[str] = set()

        self._art_fetched.connect(self._on_art_fetched)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # Card Header
        header = QHBoxLayout()
        header.setSpacing(8)
        title_lbl = QLabel("♫  Audio & Media Status")
        title_lbl.setObjectName("cardTitle")
        self._player_badge = QLabel("No player active")
        self._player_badge.setObjectName("valueBadge")
        header.addWidget(title_lbl)
        header.addStretch(1)
        header.addWidget(self._player_badge)
        root.addLayout(header)

        # Main row: [Album Art] + [Title / Artist / Transport] + [Circular Volume Gauge]
        body = QHBoxLayout()
        body.setSpacing(14)

        self._art_label = QLabel("♫")
        self._art_label.setObjectName("albumArtBox")
        self._art_label.setFixedSize(76, 76)
        self._art_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(self._art_label, 0, Qt.AlignmentFlag.AlignVCenter)

        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(3)

        self._source_lbl = _ElidedLabel("Waiting for active media player")
        self._source_lbl.setObjectName("cardSubtle")
        self._source_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self._title_lbl = _ElidedLabel("Nothing Playing")
        self._title_lbl.setObjectName("mediaTitle")
        self._title_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self._artist_lbl = _ElidedLabel("Play audio in Spotify, Chrome, VLC, or YouTube Music")
        self._artist_lbl.setObjectName("mediaArtist")
        self._artist_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        # Transport controls row
        ctrl_row = QHBoxLayout()
        ctrl_row.setContentsMargins(0, 4, 0, 0)
        ctrl_row.setSpacing(6)

        self._prev_btn = QPushButton("⏮")
        self._prev_btn.setObjectName("mediaCtrlBtn")
        self._prev_btn.setToolTip("Previous track")
        self._prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._prev_btn.clicked.connect(self.previous_clicked.emit)

        self._play_btn = QPushButton("▶")
        self._play_btn.setObjectName("mediaPlayBtn")
        self._play_btn.setToolTip("Play / Pause")
        self._play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._play_btn.clicked.connect(self._on_play_pause_clicked)

        self._next_btn = QPushButton("⏭")
        self._next_btn.setObjectName("mediaCtrlBtn")
        self._next_btn.setToolTip("Next track")
        self._next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next_btn.clicked.connect(self.next_clicked.emit)

        ctrl_row.addWidget(self._prev_btn)
        ctrl_row.addWidget(self._play_btn)
        ctrl_row.addWidget(self._next_btn)
        ctrl_row.addStretch(1)

        info_col.addWidget(self._source_lbl)
        info_col.addWidget(self._title_lbl)
        info_col.addWidget(self._artist_lbl)
        info_col.addLayout(ctrl_row)
        body.addLayout(info_col, 1)

        self.volume_gauge = CircularVolumeGauge()
        body.addWidget(self.volume_gauge, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(body)

        # Bottom timeline bar
        progress_row = QHBoxLayout()
        progress_row.setSpacing(10)
        self._time_lbl = QLabel("--:-- / --:--")
        self._time_lbl.setObjectName("cardSubtle")
        self._time_lbl.setFixedWidth(84)

        self._progress = QProgressBar()
        self._progress.setObjectName("mediaProgress")
        self._progress.setTextVisible(False)
        self._progress.setRange(0, 1000)
        self._progress.setValue(0)

        progress_row.addWidget(self._time_lbl)
        progress_row.addWidget(self._progress, 1)
        root.addLayout(progress_row)

    def apply_theme(self, theme: ThemeSpec) -> None:
        self._theme = theme
        self.volume_gauge.apply_theme(theme)

    def _on_play_pause_clicked(self) -> None:
        # If currently playing, request Pause (False); otherwise request Play (True)
        self.play_pause_clicked.emit(not self._is_playing)

    def update_volume_only(self, level: float | None, backend: str = "") -> None:
        """Immediately reflect a gesture volume change without waiting for the next poll."""
        if level is not None:
            self.volume_gauge.set_volume(int(round(level * 100)), backend)

    def update_status(
        self,
        status: MediaTrackStatus,
        *,
        spotify_web_fallback: bool = False,
    ) -> None:
        """Refresh Now Playing metadata, progress bar, album art, and volume ring."""
        has_player = bool(status.player_name)
        self._is_playing = status.playback_status == "Playing"

        if has_player:
            self._player_badge.setText(f"{status.player_name} ({status.playback_status})")
            self._source_lbl.setFullText(f"{status.player_name} • {status.playback_status}")
            self._title_lbl.setFullText(status.title or status.player_name)
            sub_parts = [p for p in (status.artist, status.album) if p]
            self._artist_lbl.setFullText(" — ".join(sub_parts) if sub_parts else status.playback_status)
        elif spotify_web_fallback:
            self._player_badge.setText("Spotify Web (Connect)")
            self._source_lbl.setFullText("Spotify Web Tab • Browser Extension Bridge")
            self._title_lbl.setFullText("Spotify Connect Active")
            self._artist_lbl.setFullText("Controlling open.spotify.com via companion extension")
        else:
            self._player_badge.setText("No player active")
            self._source_lbl.setFullText("Waiting for active media player")
            self._title_lbl.setFullText("Nothing Playing")
            self._artist_lbl.setFullText("Play music in Spotify, Chrome, VLC, or YouTube Music")

        self._play_btn.setText("⏸" if self._is_playing else "▶")
        self._play_btn.setToolTip("Pause" if self._is_playing else "Play")

        # Update progress bar
        if (
            status.duration_sec is not None
            and status.duration_sec > 0
            and status.position_sec is not None
        ):
            frac = max(0.0, min(1.0, status.position_sec / status.duration_sec))
            self._progress.setValue(int(round(frac * 1000)))
            self._time_lbl.setText(
                f"{format_media_time(status.position_sec)} / {format_media_time(status.duration_sec)}"
            )
        else:
            self._progress.setValue(0)
            self._time_lbl.setText("--:-- / --:--")

        # Update circular volume ring
        if status.volume_percent is not None:
            self.volume_gauge.set_volume(status.volume_percent, status.volume_backend)

        # Update album artwork
        self._apply_artwork(status)

    def _apply_artwork(self, status: MediaTrackStatus) -> None:
        if status.art_bytes:
            self._current_art_url = ""
            if self._set_art_bytes(status.art_bytes):
                return

        safe_url = sanitize_art_url(status.art_url)
        if not safe_url:
            self._current_art_url = ""
            self._reset_art_placeholder()
            return

        if safe_url == self._current_art_url:
            return
        self._current_art_url = safe_url

        if safe_url in self._art_cache:
            if not self._set_art_bytes(self._art_cache[safe_url]):
                self._reset_art_placeholder()
            return

        if safe_url in self._art_inflight:
            return
        self._art_inflight.add(safe_url)
        threading.Thread(
            target=self._fetch_art_bg,
            args=(safe_url,),
            name="hand-mpris-art",
            daemon=True,
        ).start()

    def _fetch_art_bg(self, url: str) -> None:
        data = b""
        try:
            parsed = urlparse(url)
            if parsed.scheme.lower() == "file":
                local_path = Path(unquote(parsed.path))
                if local_path.is_file() and local_path.stat().st_size <= _MAX_ART_BYTES:
                    data = local_path.read_bytes()
            elif parsed.scheme.lower() in ("http", "https"):
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "Hand-MPRIS/1.0"},
                )
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    data = resp.read(_MAX_ART_BYTES + 1)
                    if len(data) > _MAX_ART_BYTES:
                        data = b""
        except Exception as exc:
            logger.debug("Album art fetch skipped for %s: %s", url, exc)
            data = b""
        self._art_fetched.emit(url, data)

    def _on_art_fetched(self, url: str, data: bytes) -> None:
        self._art_inflight.discard(url)
        if data:
            if len(self._art_cache) >= _MAX_ART_CACHE:
                oldest = next(iter(self._art_cache))
                self._art_cache.pop(oldest, None)
            self._art_cache[url] = data
        if url != self._current_art_url:
            return
        if not data or not self._set_art_bytes(data):
            self._reset_art_placeholder()

    def _set_art_bytes(self, data: bytes) -> bool:
        pix = QPixmap()
        if not pix.loadFromData(data) or pix.isNull():
            return False
        self._art_label.setText("")
        self._art_label.setPixmap(_make_rounded_pixmap(pix, size=74, radius=10.0))
        return True

    def _reset_art_placeholder(self) -> None:
        self._art_label.setPixmap(QPixmap())
        self._art_label.setText("♫")
