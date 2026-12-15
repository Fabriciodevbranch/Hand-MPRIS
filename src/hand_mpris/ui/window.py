"""Main cross-platform PySide6 (Qt 6) control window for Hand MPRIS v1.0.0."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from hand_mpris import __version__
from hand_mpris.camera import CameraDevice, list_cameras
from hand_mpris.config import AppConfig
from hand_mpris.gestures import GestureEvent
from hand_mpris.mouse_controller import probe_mouse_backend
from hand_mpris.mpris import (
    ActionResult,
    PlayerInfo,
    create_media_controller,
    select_target_player,
)
from hand_mpris.picture_mode import build_picture_folder, build_picture_path
from hand_mpris.platform_info import (
    detect_system_info,
    is_windows,
    open_path_in_file_manager,
)
from hand_mpris.resolvers import DEFAULT_MUSIC_PLATFORMS, SEARCH_ENGINES
from hand_mpris.resources import get_app_icon_path, get_extension_dir
from hand_mpris.service import AnySnapshot, GestureService, ServiceStatus
from hand_mpris.tracker import HandFrame
from hand_mpris.ui.about_dialog import AboutDialog
from hand_mpris.ui.overlay import render_preview_overlay
from hand_mpris.ui.themes import THEME_OPTIONS, build_stylesheet, get_theme
from hand_mpris.ui.widgets import (
    ActionRow,
    ComboRow,
    EntryRow,
    PreferenceSection,
    SliderRow,
    SwitchRow,
    TelemetryChip,
    ToggleSwitch,
)
from hand_mpris.voice_search import VOICE_LANGUAGES, BrowserOption, list_browsers
from hand_mpris.whisper_stt import WHISPER_MODELS

logger = logging.getLogger(__name__)

_MOUSE_TRACKING_MODES: tuple[tuple[str, str], ...] = (
    ("relative", "Relative (Trackpad)"),
    ("absolute", "Absolute (Screen Map)"),
)


class _UiSignals(QObject):
    """Thread-safe signal bridge from background worker threads to Qt main thread."""

    status_updated = Signal(object)
    action_updated = Signal(object, object)
    frame_ready = Signal()
    players_updated = Signal(list)


class HandMprisWindow(QMainWindow):
    """Cross-platform PySide6 window adapting dynamically to MPRIS, Mouse, and Picture modes."""

    def __init__(
        self,
        config: AppConfig,
        config_path: Path | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Hand MPRIS")
        self.resize(580, 820)
        self.setMinimumSize(480, 580)

        icon_path = get_app_icon_path()
        if icon_path is not None:
            self.setWindowIcon(QIcon(str(icon_path)))

        self._config = config.clamp()
        self._config_path = config_path
        self._sys_info = detect_system_info()
        self._media = create_media_controller()
        self._cameras: list[CameraDevice] = []
        self._players: list[PlayerInfo] = []
        self._browsers: list[BrowserOption] = list_browsers()
        self._updating_ui = False

        # Latest-frame slot to prevent flooding the Qt event loop
        self._frame_lock = threading.Lock()
        self._pending_rgb: np.ndarray | None = None
        self._frame_scheduled = False
        self._last_action_text: str = ""
        self._last_action_ts: float = 0.0

        self._signals = _UiSignals(self)
        self._signals.status_updated.connect(self._apply_status_ui)
        self._signals.action_updated.connect(self._apply_action_ui)
        self._signals.frame_ready.connect(self._paint_pending_frame)
        self._signals.players_updated.connect(self._apply_players_update)

        self._service = GestureService(
            config=self._config,
            mpris=self._media,
            on_status=self._on_service_status,
            on_frame=self._on_service_frame,
            on_action=self._on_service_action,
        )

        self._build_ui()
        self._apply_theme(self._config.ui_theme)
        self._service.ensure_bridge_started()
        self._refresh_cameras(initial=True)
        self._refresh_players()
        self._sync_widgets_from_config()

        # Poll active media players every 3 seconds without blocking UI
        self._player_timer = QTimer(self)
        self._player_timer.setInterval(3000)
        self._player_timer.timeout.connect(self._schedule_player_poll)
        self._player_timer.start()

        if self._config.service_enabled:
            self._service.start()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_header_bar())

        # Centered scrollable content column (mirrors Adw.Clamp max-width ~620px)
        scroll = QScrollArea()
        scroll.setObjectName("mainScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        scroll_outer = QWidget()
        scroll_outer.setObjectName("scrollContent")
        outer_h = QHBoxLayout(scroll_outer)
        outer_h.setContentsMargins(16, 16, 16, 22)
        outer_h.addStretch(1)

        column = QWidget()
        column.setMaximumWidth(620)
        column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._main_col = QVBoxLayout(column)
        self._main_col.setContentsMargins(0, 0, 0, 0)
        self._main_col.setSpacing(16)

        # Shared Hero + Preview + Appearance & Video Source
        self._main_col.addWidget(self._build_service_hero_card())
        self._main_col.addWidget(self._build_preview_section())
        self._main_col.addWidget(self._build_appearance_and_video_section())

        # MPRIS Mode sections
        self._mpris_sensitivity_section = self._build_sensitivity_section()
        self._voice_section = self._build_voice_assistant_section()
        self._main_col.addWidget(self._mpris_sensitivity_section)
        self._main_col.addWidget(self._voice_section)

        # Mouse Mode section (Experimental)
        self._mouse_section = self._build_mouse_section()
        self._main_col.addWidget(self._mouse_section)

        # Picture Mode section (Experimental)
        self._picture_section = self._build_picture_section()
        self._main_col.addWidget(self._picture_section)

        # Experimental Features (always visible)
        self._main_col.addWidget(self._build_experimental_section())

        # Mode-specific Gesture Guides
        self._mpris_legend = self._build_mpris_gesture_legend()
        self._mouse_legend = self._build_mouse_gesture_legend()
        self._picture_legend = self._build_picture_gesture_legend()
        self._main_col.addWidget(self._mpris_legend)
        self._main_col.addWidget(self._mouse_legend)
        self._main_col.addWidget(self._picture_legend)
        self._main_col.addStretch(1)

        outer_h.addWidget(column, 10)
        outer_h.addStretch(1)
        scroll.setWidget(scroll_outer)
        root_layout.addWidget(scroll, 1)

        self.setCentralWidget(central)

    def _build_header_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("headerBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(10)

        self._preview_toggle_btn = QToolButton()
        self._preview_toggle_btn.setObjectName("headerIconBtn")
        self._preview_toggle_btn.setText("Preview")
        self._preview_toggle_btn.setCheckable(True)
        self._preview_toggle_btn.setChecked(self._config.show_preview)
        self._preview_toggle_btn.setToolTip("Show / Hide Live Camera Preview")
        self._preview_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._preview_toggle_btn.toggled.connect(self._on_preview_toggled)
        layout.addWidget(self._preview_toggle_btn)

        layout.addStretch(1)

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(0)
        self._header_title = QLabel("Hand MPRIS")
        self._header_title.setObjectName("headerTitle")
        self._header_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._header_subtitle = QLabel("Gesture Media Controller")
        self._header_subtitle.setObjectName("headerSubtitle")
        self._header_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_box.addWidget(self._header_title)
        title_box.addWidget(self._header_subtitle)
        layout.addLayout(title_box)

        layout.addStretch(1)

        self._status_pill = QLabel("Stopped")
        self._status_pill.setObjectName("statusPill")
        self._status_pill.setProperty("state", "stopped")
        layout.addWidget(self._status_pill)

        self._about_btn = QPushButton("About")
        self._about_btn.setObjectName("headerIconBtn")
        self._about_btn.setToolTip("About Hand MPRIS")
        self._about_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._about_btn.clicked.connect(self._on_about_clicked)
        layout.addWidget(self._about_btn)

        return bar

    def _build_service_hero_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("heroCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self._hero_heading = QLabel("Gesture Control Service")
        self._hero_heading.setObjectName("heroHeading")
        self._service_subtitle = QLabel("Disabled — webcam is released")
        self._service_subtitle.setObjectName("heroSubtitle")
        title_box.addWidget(self._hero_heading)
        title_box.addWidget(self._service_subtitle)

        self._service_switch = ToggleSwitch()
        self._service_switch.toggled.connect(self._on_service_switch_changed)

        top_row.addLayout(title_box, 1)
        top_row.addWidget(self._service_switch, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(top_row)

        # Experimental mode quick banner (hidden in default MPRIS mode)
        self._mode_banner = QFrame()
        self._mode_banner.setObjectName("modeBanner")
        banner_l = QHBoxLayout(self._mode_banner)
        banner_l.setContentsMargins(12, 7, 10, 7)
        banner_l.setSpacing(10)

        self._mode_banner_label = QLabel("")
        self._mode_banner_label.setObjectName("modeBannerLabel")
        return_btn = QPushButton("Return to MPRIS")
        return_btn.setObjectName("pillBtn")
        return_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return_btn.clicked.connect(self._on_return_to_mpris)

        banner_l.addWidget(self._mode_banner_label, 1)
        banner_l.addWidget(return_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self._mode_banner.setVisible(False)
        layout.addWidget(self._mode_banner)

        # 3 Telemetry Chips
        chips_row = QHBoxLayout()
        chips_row.setSpacing(8)
        self._chip1 = TelemetryChip("MEDIA PLAYER", "None")
        self._chip2 = TelemetryChip("HAND POSE", "Idle")
        self._chip3 = TelemetryChip("LAST ACTION", "—")
        chips_row.addWidget(self._chip1, 1)
        chips_row.addWidget(self._chip2, 1)
        chips_row.addWidget(self._chip3, 1)
        layout.addLayout(chips_row)

        return card

    def _build_preview_section(self) -> QFrame:
        self._preview_frame = QFrame()
        self._preview_frame.setObjectName("previewFrame")
        self._preview_frame.setFixedHeight(264)

        layout = QVBoxLayout(self._preview_frame)
        layout.setContentsMargins(4, 4, 4, 4)

        self._preview_label = QLabel(
            "Enable the service above to start live hand tracking preview"
        )
        self._preview_label.setObjectName("previewPlaceholder")
        self._preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_label.setWordWrap(True)
        layout.addWidget(self._preview_label)

        self._preview_frame.setVisible(self._config.show_preview)
        return self._preview_frame

    def _build_appearance_and_video_section(self) -> PreferenceSection:
        self._video_section = PreferenceSection(
            title="Appearance, Video Source & Media",
            description="Choose your theme, webcam, and how media volume is controlled",
        )

        # App Theme Selector (Lavender default, Soft Pink & White, Cozy Blue, Twilight Dark)
        self._theme_row = ComboRow(
            title="App Theme",
            subtitle="Switch between Lavender, Soft Pink & White, Cozy Blue, and Twilight Dark live",
            items=[label for _k, label in THEME_OPTIONS],
        )
        self._theme_row.selection_changed.connect(self._on_theme_selected)
        self._video_section.add_row(self._theme_row)

        # Camera Source ComboRow + Refresh Button
        self._camera_row = ComboRow(
            title="Video Source",
            subtitle="Switch between installed webcams live",
        )
        self._camera_row.selection_changed.connect(self._on_camera_selected)

        refresh_btn = QPushButton("↻")
        refresh_btn.setObjectName("smallIconBtn")
        refresh_btn.setToolTip("Rescan connected cameras")
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.clicked.connect(lambda: self._refresh_cameras(initial=False))
        self._camera_row.add_control(refresh_btn)
        self._video_section.add_row(self._camera_row)

        # Mirror toggle
        self._mirror_row = SwitchRow(
            title="Mirror Camera Horizontally",
            subtitle="Matches physical left/right hand direction to screen preview",
        )
        self._mirror_row.toggled.connect(lambda _v: self._on_setting_changed())
        self._video_section.add_row(self._mirror_row)

        # Target Media Player (MPRIS mode only)
        self._player_row = ComboRow(
            title="Target Media Player",
            subtitle="Auto selects whichever active media player is currently playing",
            items=["Auto (Active Player)"],
        )
        self._player_row.selection_changed.connect(self._on_player_selected)
        self._video_section.add_row(self._player_row)

        # System Volume Fallback (MPRIS mode only)
        vol_title = (
            "System Volume Control (Windows WASAPI)"
            if is_windows()
            else "System Volume Fallback (PipeWire)"
        )
        vol_sub = (
            "Adjusts Windows master audio volume in smooth percentage steps"
            if is_windows()
            else "Adjusts system audio if the active player does not support MPRIS volume"
        )
        self._fallback_vol_row = SwitchRow(title=vol_title, subtitle=vol_sub)
        self._fallback_vol_row.toggled.connect(lambda _v: self._on_setting_changed())
        self._video_section.add_row(self._fallback_vol_row)

        return self._video_section

    def _build_sensitivity_section(self) -> PreferenceSection:
        section = PreferenceSection(
            title="Gesture Sensitivity",
            description="Fine-tune thresholds live while testing gestures",
            header_button=("Reset Defaults", self._on_reset_defaults),
        )

        self._swipe_sens_row = SliderRow(
            title="Swipe Sensitivity (Left / Right)",
            subtitle="Higher = triggers Next/Previous with shorter hand motion",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )
        self._swipe_sens_row.value_changed.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._swipe_sens_row)

        self._vol_sens_row = SliderRow(
            title="Volume Sensitivity (Up / Down)",
            subtitle="Higher = faster continuous stepwise volume response",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )
        self._vol_sens_row.value_changed.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._vol_sens_row)

        self._vol_step_row = SliderRow(
            title="Volume Step Size",
            subtitle="Percentage raised or lowered per volume step",
            min_val=2,
            max_val=15,
            step=1,
            fmt=lambda v: f"{int(round(v))}%",
        )
        self._vol_step_row.value_changed.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._vol_step_row)

        self._pose_resp_row = SliderRow(
            title="Open / Close Responsiveness",
            subtitle="Higher = faster Play/Pause trigger; lower = stricter against jitter",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )
        self._pose_resp_row.value_changed.connect(
            lambda _v: self._on_setting_changed(self._pose_resp_row)
        )
        section.add_row(self._pose_resp_row)

        self._cooldown_row = SliderRow(
            title="Swipe Cooldown",
            subtitle="Pause after Left/Right swipe so returning your hand doesn't re-trigger",
            min_val=0.3,
            max_val=2.0,
            step=0.1,
            fmt=lambda v: f"{v:.1f}s",
        )
        self._cooldown_row.value_changed.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._cooldown_row)

        self._require_open_row = SwitchRow(
            title="Require Open Hand for Swipes & Volume",
            subtitle="Prevents moving a closed fist from skipping tracks or changing volume",
        )
        self._require_open_row.toggled.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._require_open_row)

        return section

    def _build_voice_assistant_section(self) -> PreferenceSection:
        section = PreferenceSection(
            title="Voice Assistant",
            description="Multilingual voice commands for music, video, websites, search & media control",
        )

        self._voice_enable_row = SwitchRow(
            title="One-Finger Voice Assistant",
            subtitle="Raise 1 finger upright to speak, close to play music/videos, open sites, or control media",
        )
        self._voice_enable_row.toggled.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._voice_enable_row)

        self._music_platform_row = ComboRow(
            title='Default "Play" Platform',
            subtitle='Say "at/on/no YouTube" anytime to switch explicitly to YouTube Video',
            items=[label for _k, label in DEFAULT_MUSIC_PLATFORMS],
        )
        self._music_platform_row.selection_changed.connect(self._on_music_platform_selected)
        section.add_row(self._music_platform_row)

        self._search_engine_row = ComboRow(
            title="Web Search Engine",
            subtitle='Used for "search / pesquisar ..." and fallback site queries',
            items=[label for _k, label in SEARCH_ENGINES],
        )
        self._search_engine_row.selection_changed.connect(self._on_search_engine_selected)
        section.add_row(self._search_engine_row)

        self._browser_row = ComboRow(
            title="Browser for Voice Actions",
            subtitle="Browser used for YouTube Music, YouTube, websites, and web searches",
            items=[opt.label for opt in self._browsers],
        )
        self._browser_row.selection_changed.connect(self._on_browser_selected)
        section.add_row(self._browser_row)

        self._auto_lang_row = SwitchRow(
            title="Auto-Detect Language (Local Whisper)",
            subtitle="Offline language ID for PT, EN, ES, DE, FR, JA, ZH, RU — no manual switching",
        )
        self._auto_lang_row.toggled.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._auto_lang_row)

        self._whisper_model_row = ComboRow(
            title="Whisper Model Size",
            subtitle="Choose speed (base) or higher multilingual accuracy (small)",
            items=[label for _s, label in WHISPER_MODELS],
        )
        self._whisper_model_row.selection_changed.connect(self._on_whisper_model_selected)
        section.add_row(self._whisper_model_row)

        self._lang_row = ComboRow(
            title="Speech Language (Manual)",
            subtitle="Used when Auto-Detect Language is disabled",
            items=[label for _c, label in VOICE_LANGUAGES],
        )
        self._lang_row.selection_changed.connect(self._on_language_selected)
        section.add_row(self._lang_row)

        self._tab_bridge_row = ActionRow(
            title="Background Tab Control",
            subtitle="Managed window mode — load browser_extension/ in Chrome/Firefox for in-browser tabs",
            button_label="Extension Folder",
            button_tooltip="Open browser_extension/ folder to load in chrome://extensions or about:debugging",
        )
        self._tab_bridge_row.clicked.connect(self._on_open_extension_folder)
        section.add_row(self._tab_bridge_row)

        return section

    def _build_mouse_section(self) -> PreferenceSection:
        section = PreferenceSection(
            title="Mouse Control Settings",
            description="Tune virtual pointer motion and thumb-finger circle clicks",
            header_button=("Reset Mouse Defaults", self._on_reset_mouse_defaults),
        )

        self._mouse_mode_row = ComboRow(
            title="Pointer Tracking Style",
            subtitle="Relative moves like a smooth trackpad; Absolute maps frame corners to screen",
            items=[label for _k, label in _MOUSE_TRACKING_MODES],
        )
        self._mouse_mode_row.selection_changed.connect(self._on_mouse_tracking_mode_selected)
        section.add_row(self._mouse_mode_row)

        self._mouse_sens_row = SliderRow(
            title="Cursor Sensitivity",
            subtitle="Pointer travel speed in Relative trackpad mode",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )
        self._mouse_sens_row.value_changed.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._mouse_sens_row)

        self._mouse_smooth_row = SliderRow(
            title="Cursor Smoothing",
            subtitle="Higher = steadier cursor on small buttons; lower = snappier response",
            min_val=0,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )
        self._mouse_smooth_row.value_changed.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._mouse_smooth_row)

        self._mouse_pinch_row = SliderRow(
            title="Pinch Click Sensitivity",
            subtitle="Higher = triggers Left (Thumb+Index) & Right (Thumb+Middle) circles more easily",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )
        self._mouse_pinch_row.value_changed.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._mouse_pinch_row)

        self._mouse_margin_row = SliderRow(
            title="Active Zone Margin",
            subtitle="Frame inset in Absolute mode so screen corners stay comfortably reachable",
            min_val=5,
            max_val=30,
            step=1,
            fmt=lambda v: f"{int(round(v))}%",
        )
        self._mouse_margin_row.value_changed.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._mouse_margin_row)

        self._mouse_drag_row = SwitchRow(
            title="Hold Pinch to Drag",
            subtitle="Keep Thumb + Index circle closed to drag windows or sliders; release to drop",
        )
        self._mouse_drag_row.toggled.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._mouse_drag_row)

        ok, backend_msg = probe_mouse_backend()
        self._mouse_backend_row = ActionRow(
            title="Virtual Mouse Backend",
            subtitle=backend_msg if ok else f"Unavailable: {backend_msg}",
        )
        section.add_row(self._mouse_backend_row)

        return section

    def _build_picture_section(self) -> PreferenceSection:
        section = PreferenceSection(
            title="Picture Capture Settings",
            description="Close an open hand in front of the camera to start a hands-free photo timer",
        )

        self._pic_countdown_row = SliderRow(
            title="Countdown Timer",
            subtitle="Seconds to wait after Open → Closed hand before taking the photo",
            min_val=1,
            max_val=15,
            step=1,
            fmt=lambda v: f"{int(round(v))}s",
        )
        self._pic_countdown_row.value_changed.connect(lambda _v: self._on_setting_changed())
        section.add_row(self._pic_countdown_row)

        self._pic_date_row = EntryRow(
            title="Date Format (dd, MM, yyyy, yy)",
            subtitle="Used in folder hand_mpris_<date> and photo filename",
            initial_text=self._config.picture_date_format,
        )
        self._pic_date_row.text_changed.connect(self._on_picture_date_format_changed)
        section.add_row(self._pic_date_row)

        self._pic_path_preview_row = ActionRow(
            title="Output Path Preview",
            subtitle="",
            button_label="Open Folder",
            button_tooltip="Open today's Hand MPRIS capture folder in your file manager",
        )
        self._pic_path_preview_row.clicked.connect(self._on_open_pictures_folder)
        section.add_row(self._pic_path_preview_row)

        self._pic_resp_row = SliderRow(
            title="Shutter Trigger Responsiveness",
            subtitle="Higher = faster Open → Closed detection; lower = stricter against accidental snaps",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )
        self._pic_resp_row.value_changed.connect(
            lambda _v: self._on_setting_changed(self._pic_resp_row)
        )
        section.add_row(self._pic_resp_row)

        return section

    def _build_experimental_section(self) -> PreferenceSection:
        self._exp_section = PreferenceSection(
            title="Experimental Features",
            description="Disabled by default — opt in to try Mouse Mode, Picture Mode, or Circular Volume",
        )

        self._exp_mouse_mode_row = SwitchRow(
            title="Mouse Control Mode",
            subtitle="Switch the entire app into a virtual hand-tracked mouse controller (pinch circles to click)",
        )
        self._exp_mouse_mode_row.toggled.connect(self._on_mouse_mode_toggled)
        self._exp_section.add_row(self._exp_mouse_mode_row)

        self._exp_picture_mode_row = SwitchRow(
            title="Picture Capture Mode",
            subtitle="Hands-free camera timer triggered by Open → Closed hand, saved to your Pictures folder",
        )
        self._exp_picture_mode_row.toggled.connect(self._on_picture_mode_toggled)
        self._exp_section.add_row(self._exp_picture_mode_row)

        self._exp_circular_vol_row = SwitchRow(
            title="Circular Index-Finger Volume",
            subtitle="Replaces Up/Down volume in MPRIS mode: point index finger at screen and circle CW (+) / CCW (−)",
        )
        self._exp_circular_vol_row.toggled.connect(lambda _v: self._on_setting_changed())
        self._exp_section.add_row(self._exp_circular_vol_row)

        return self._exp_section

    def _make_legend_card(
        self, title: str, items: list[tuple[str, str]]
    ) -> tuple[QFrame, list[QLabel]]:
        card = QFrame()
        card.setObjectName("legendCard")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(8)

        lbl = QLabel(title)
        lbl.setObjectName("sectionTitle")
        outer.addWidget(lbl)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        chips: list[QLabel] = []
        for idx, (gesture, action) in enumerate(items):
            chip = QLabel(f"{gesture}  →  {action}")
            chip.setObjectName("legendChip")
            chip.setWordWrap(True)
            grid.addWidget(chip, idx // 2, idx % 2)
            chips.append(chip)
        outer.addLayout(grid)
        return card, chips

    def _build_mpris_gesture_legend(self) -> QFrame:
        card, chips = self._make_legend_card(
            "MPRIS Gesture Guide",
            [
                ("Open → Close", "Pause"),
                ("Closed → Open", "Play"),
                ("Slide Left", "Next Track"),
                ("Slide Right", "Previous Track"),
                ("Move Up", "Volume + (Stepwise)"),
                ("Move Down", "Volume − (Stepwise)"),
                ("1 Finger Upright", "Voice Listen"),
                ("1 Finger → Close", "Run Voice Command"),
                ("2 Fingers Open", "Close App Tab"),
            ],
        )
        self._mpris_vol_up_chip = chips[4]
        self._mpris_vol_down_chip = chips[5]
        return card

    def _build_mouse_gesture_legend(self) -> QFrame:
        card, _ = self._make_legend_card(
            "Mouse Gesture Guide",
            [
                ("Move Hand", "Move Cursor"),
                ("Thumb + Index Circle", "Left Click (Hold to Drag)"),
                ("Thumb + Middle Circle", "Right Click"),
                ("Steady Palm", "Hover Precisely"),
            ],
        )
        return card

    def _build_picture_gesture_legend(self) -> QFrame:
        card, _ = self._make_legend_card(
            "Picture Capture Guide",
            [
                ("Open → Close Hand", "Start Countdown Timer"),
                ("Drop Hand & Pose", "Timer Captures Hands-Free"),
            ],
        )
        return card

    # ------------------------------------------------------------------
    # Theme Application & Dynamic Mode Layout Switching
    # ------------------------------------------------------------------

    def _apply_theme(self, theme_key: str) -> None:
        spec = get_theme(theme_key)
        qss = build_stylesheet(spec.key)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(qss)
        else:
            self.setStyleSheet(qss)

        for sw in self.findChildren(ToggleSwitch):
            sw.apply_theme(spec)

    def _set_status_pill(self, label: str, state_prop: str) -> None:
        self._status_pill.setText(label)
        self._status_pill.setProperty("state", state_prop)
        self._status_pill.style().unpolish(self._status_pill)
        self._status_pill.style().polish(self._status_pill)

    def _apply_mode_layout(self) -> None:
        mode = self._config.app_mode
        is_mpris = mode == "mpris"
        is_mouse = mode == "mouse"
        is_picture = mode == "picture"

        if is_mouse:
            self._header_subtitle.setText("Mouse Control Mode (Experimental)")
            self._hero_heading.setText("Mouse Control Service")
            self._mode_banner_label.setText("Experimental Mode: Virtual Mouse Controller")
            self._mode_banner.setVisible(True)
            self._chip1.set_title("INPUT BACKEND")
            self._chip2.set_title("CURSOR STATE")
            self._chip3.set_title("LAST ACTION")
            ok, backend_msg = probe_mouse_backend()
            if self._service.is_running:
                self._chip1.set_value(self._service.mouse_backend_label)
            else:
                self._chip1.set_value(backend_msg if ok else "Unavailable")
        elif is_picture:
            self._header_subtitle.setText("Picture Capture Mode (Experimental)")
            self._hero_heading.setText("Picture Capture Service")
            self._mode_banner_label.setText("Experimental Mode: Hands-Free Picture Timer")
            self._mode_banner.setVisible(True)
            self._chip1.set_title("SAVE FOLDER")
            self._chip2.set_title("HAND POSE")
            self._chip3.set_title("LAST CAPTURE")
            folder = build_picture_folder(date_format=self._config.picture_date_format)
            self._chip1.set_value(folder.name)
        else:
            self._header_subtitle.setText("Gesture Media Controller")
            self._hero_heading.setText("Gesture Control Service")
            self._mode_banner.setVisible(False)
            self._chip1.set_title("MEDIA PLAYER")
            self._chip2.set_title("HAND POSE")
            self._chip3.set_title("LAST ACTION")

        if is_mpris:
            self._video_section.set_title("Appearance, Video Source & Media")
            self._video_section.set_description(
                "Choose your theme, webcam, and how media volume is controlled"
            )
        else:
            self._video_section.set_title("Appearance & Video Source")
            self._video_section.set_description(
                "Choose your theme, webcam, and mirror orientation"
            )

        self._player_row.setVisible(is_mpris)
        self._fallback_vol_row.setVisible(is_mpris)
        self._video_section.refresh_dividers()

        self._mpris_sensitivity_section.setVisible(is_mpris)
        self._voice_section.setVisible(is_mpris)
        self._mpris_legend.setVisible(is_mpris)

        self._mouse_section.setVisible(is_mouse)
        self._mouse_legend.setVisible(is_mouse)

        self._picture_section.setVisible(is_picture)
        self._picture_legend.setVisible(is_picture)

        self._exp_circular_vol_row.setVisible(is_mpris)
        self._exp_section.refresh_dividers()

        if self._config.experimental_circular_volume:
            self._vol_sens_row.set_title("Volume Sensitivity (Circular Dial)")
            self._vol_sens_row.set_subtitle(
                "Higher = smaller clockwise/counterclockwise finger circle per volume step"
            )
            self._mpris_vol_up_chip.setText("Point & Circle CW  →  Volume + (Exp.)")
            self._mpris_vol_down_chip.setText("Point & Circle CCW  →  Volume − (Exp.)")
        else:
            self._vol_sens_row.set_title("Volume Sensitivity (Up / Down)")
            self._vol_sens_row.set_subtitle(
                "Higher = faster continuous stepwise volume response"
            )
            self._mpris_vol_up_chip.setText("Move Up  →  Volume + (Stepwise)")
            self._mpris_vol_down_chip.setText("Move Down  →  Volume − (Stepwise)")

        is_abs = self._config.mouse_tracking_mode == "absolute"
        self._mouse_sens_row.setEnabled(not is_abs)
        self._mouse_margin_row.setEnabled(is_abs)

        self._update_picture_path_preview()

    # ------------------------------------------------------------------
    # Config <-> Widget Synchronization
    # ------------------------------------------------------------------

    def _sync_widgets_from_config(self) -> None:
        self._updating_ui = True
        try:
            self._service_switch.setChecked(self._config.service_enabled)
            self._preview_toggle_btn.setChecked(self._config.show_preview)
            self._preview_frame.setVisible(self._config.show_preview)
            self._mirror_row.set_active(self._config.mirror_video)
            self._fallback_vol_row.set_active(self._config.fallback_system_volume)
            self._require_open_row.set_active(self._config.require_open_for_motion)

            theme_idx = 0
            for idx, (k, _lbl) in enumerate(THEME_OPTIONS):
                if k == self._config.ui_theme:
                    theme_idx = idx
                    break
            self._theme_row.set_selected(theme_idx)

            self._swipe_sens_row.set_value(self._config.swipe_sensitivity * 100.0)
            self._vol_sens_row.set_value(self._config.volume_sensitivity * 100.0)
            self._vol_step_row.set_value(float(self._config.volume_step_percent))
            self._pose_resp_row.set_value(self._config.pose_responsiveness * 100.0)
            self._cooldown_row.set_value(self._config.swipe_cooldown_sec)

            # Voice Assistant controls
            voice_on = self._config.experimental_voice_search
            auto_on = self._config.voice_auto_language
            self._voice_enable_row.set_active(voice_on)
            self._auto_lang_row.set_active(auto_on)
            self._music_platform_row.setEnabled(voice_on)
            self._search_engine_row.setEnabled(voice_on)
            self._browser_row.setEnabled(voice_on)
            self._auto_lang_row.setEnabled(voice_on)
            self._whisper_model_row.setEnabled(voice_on and auto_on)
            self._lang_row.setEnabled(voice_on and not auto_on)
            self._tab_bridge_row.setEnabled(voice_on)

            plat_idx = next(
                (i for i, (k, _) in enumerate(DEFAULT_MUSIC_PLATFORMS) if k == self._config.voice_default_music_service),
                0,
            )
            self._music_platform_row.set_selected(plat_idx)

            eng_idx = next(
                (i for i, (k, _) in enumerate(SEARCH_ENGINES) if k == self._config.voice_search_engine),
                0,
            )
            self._search_engine_row.set_selected(eng_idx)

            whisper_idx = next(
                (i for i, (s, _) in enumerate(WHISPER_MODELS) if s == self._config.voice_whisper_model),
                0,
            )
            self._whisper_model_row.set_selected(whisper_idx)

            browser_idx = next(
                (i for i, opt in enumerate(self._browsers) if opt.command == self._config.voice_browser),
                0,
            )
            self._browser_row.set_selected(browser_idx)

            lang_idx = next(
                (i for i, (c, _) in enumerate(VOICE_LANGUAGES) if c == self._config.voice_language),
                0,
            )
            self._lang_row.set_selected(lang_idx)

            # Experimental controls
            self._exp_mouse_mode_row.set_active(self._config.app_mode == "mouse")
            self._exp_picture_mode_row.set_active(self._config.app_mode == "picture")
            self._exp_circular_vol_row.set_active(self._config.experimental_circular_volume)

            # Mouse controls
            m_idx = next(
                (i for i, (k, _) in enumerate(_MOUSE_TRACKING_MODES) if k == self._config.mouse_tracking_mode),
                0,
            )
            self._mouse_mode_row.set_selected(m_idx)
            self._mouse_sens_row.set_value(self._config.mouse_sensitivity * 100.0)
            self._mouse_smooth_row.set_value(self._config.mouse_smoothing * 100.0)
            self._mouse_pinch_row.set_value(self._config.mouse_pinch_sensitivity * 100.0)
            self._mouse_margin_row.set_value(self._config.mouse_active_margin * 100.0)
            self._mouse_drag_row.set_active(self._config.mouse_drag_enabled)

            # Picture controls
            self._pic_countdown_row.set_value(float(self._config.picture_countdown_sec))
            self._pic_date_row.set_text(self._config.picture_date_format)
            self._pic_resp_row.set_value(self._config.pose_responsiveness * 100.0)

            self._apply_mode_layout()
            self._update_voice_subtitles()
        finally:
            self._updating_ui = False

        if self._config.experimental_voice_search or self._config.app_mode != "mpris":
            self._service.update_config(self._config)

    def _apply_and_save_config(self) -> None:
        self._config.clamp()
        self._service.update_config(self._config)
        try:
            self._config.save(self._config_path)
        except OSError as exc:
            logger.warning("Failed to save config: %s", exc)

    def _update_picture_path_preview(self) -> None:
        sample = build_picture_path(
            dt=datetime.now(),
            date_format=self._config.picture_date_format,
        )
        home = str(Path.home())
        display = str(sample)
        if display.startswith(home):
            display = "~" + display[len(home) :]
        self._pic_path_preview_row.set_subtitle(display)
        if self._config.app_mode == "picture":
            self._chip1.set_value(sample.parent.name)

    # ------------------------------------------------------------------
    # Camera & Player Discovery
    # ------------------------------------------------------------------

    def _refresh_cameras(self, initial: bool = False) -> None:
        self._cameras = list_cameras()
        self._updating_ui = True
        try:
            if not self._cameras:
                self._camera_row.set_items(["No webcam detected"], 0)
                self._camera_row.setEnabled(False)
                return

            self._camera_row.setEnabled(True)
            labels = [c.label for c in self._cameras]
            selected_idx = next(
                (i for i, c in enumerate(self._cameras) if c.path == self._config.camera_device),
                0,
            )
            self._camera_row.set_items(labels, selected_idx)
            if not self._config.camera_device or not any(
                c.path == self._config.camera_device for c in self._cameras
            ):
                self._config.camera_device = self._cameras[selected_idx].path
                if not initial:
                    self._apply_and_save_config()
        finally:
            self._updating_ui = False

    def _schedule_player_poll(self) -> None:
        threading.Thread(target=self._poll_players_bg, daemon=True).start()

    def _poll_players_bg(self) -> None:
        players = self._media.list_players()
        self._signals.players_updated.emit(players)

    def _refresh_players(self) -> None:
        self._apply_players_update(self._media.list_players())

    def _apply_players_update(self, players: list[PlayerInfo]) -> None:
        self._players = players
        self._update_voice_subtitles()

        if self._config.app_mode == "mpris":
            active = select_target_player(players, self._config.preferred_player) if players else None
            if active is not None:
                self._chip1.set_value(f"{active.short_name} ({active.playback_status})")
            elif self._service.has_spotify_web_tab:
                self._chip1.set_value("Spotify Web (Connect)")
            else:
                self._chip1.set_value("No player active")

        new_labels = ["Auto (Active Player)"] + [p.short_name for p in players]
        cur_labels = [
            self._player_row.combo.itemText(i) for i in range(self._player_row.combo.count())
        ]
        if new_labels != cur_labels:
            self._updating_ui = True
            try:
                selected = 0
                if self._config.preferred_player:
                    for idx, p in enumerate(players, start=1):
                        if (
                            p.bus_name == self._config.preferred_player
                            or p.short_name == self._config.preferred_player
                        ):
                            selected = idx
                            break
                self._player_row.set_items(new_labels, selected)
            finally:
                self._updating_ui = False

    # ------------------------------------------------------------------
    # User Interaction Handlers
    # ------------------------------------------------------------------

    def _on_theme_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(THEME_OPTIONS)):
            return
        self._config.ui_theme = THEME_OPTIONS[idx][0]
        self._apply_theme(self._config.ui_theme)
        self._apply_and_save_config()

    def _on_service_switch_changed(self, state: bool) -> None:
        if self._updating_ui:
            return
        self._config.service_enabled = state
        self._apply_and_save_config()
        self._service.set_enabled(state)
        if not state:
            self._reset_preview_placeholder()

    def _on_preview_toggled(self, show: bool) -> None:
        if self._updating_ui:
            return
        self._preview_frame.setVisible(show)
        self._config.show_preview = show
        self._service.set_preview_enabled(show)
        self._apply_and_save_config()

    def _on_camera_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(self._cameras)):
            return
        self._config.camera_device = self._cameras[idx].path
        self._apply_and_save_config()

    def _on_player_selected(self, idx: int) -> None:
        if self._updating_ui:
            return
        if idx <= 0 or idx > len(self._players):
            self._config.preferred_player = ""
        else:
            self._config.preferred_player = self._players[idx - 1].bus_name
        self._apply_and_save_config()

    def _on_music_platform_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(DEFAULT_MUSIC_PLATFORMS)):
            return
        self._config.voice_default_music_service = DEFAULT_MUSIC_PLATFORMS[idx][0]
        self._apply_and_save_config()

    def _on_search_engine_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(SEARCH_ENGINES)):
            return
        self._config.voice_search_engine = SEARCH_ENGINES[idx][0]
        self._apply_and_save_config()

    def _on_browser_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(self._browsers)):
            return
        self._config.voice_browser = self._browsers[idx].command
        self._apply_and_save_config()

    def _on_whisper_model_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(WHISPER_MODELS)):
            return
        self._config.voice_whisper_model = WHISPER_MODELS[idx][0]
        self._apply_and_save_config()
        self._update_voice_subtitles()

    def _on_language_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(VOICE_LANGUAGES)):
            return
        self._config.voice_language = VOICE_LANGUAGES[idx][0]
        self._apply_and_save_config()

    def _on_mouse_tracking_mode_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(_MOUSE_TRACKING_MODES)):
            return
        self._config.mouse_tracking_mode = _MOUSE_TRACKING_MODES[idx][0]
        self._apply_mode_layout()
        self._apply_and_save_config()

    def _on_mouse_mode_toggled(self, active: bool) -> None:
        if self._updating_ui:
            return
        self._updating_ui = True
        try:
            if active:
                self._config.app_mode = "mouse"
                self._exp_picture_mode_row.set_active(False)
            elif self._config.app_mode == "mouse":
                self._config.app_mode = "mpris"
        finally:
            self._updating_ui = False

        self._last_action_text = ""
        self._chip3.set_value("—")
        self._apply_mode_layout()
        self._apply_and_save_config()
        if self._config.app_mode == "mpris":
            self._apply_players_update(self._players)

    def _on_picture_mode_toggled(self, active: bool) -> None:
        if self._updating_ui:
            return
        self._updating_ui = True
        try:
            if active:
                self._config.app_mode = "picture"
                self._exp_mouse_mode_row.set_active(False)
            elif self._config.app_mode == "picture":
                self._config.app_mode = "mpris"
        finally:
            self._updating_ui = False

        self._last_action_text = ""
        self._chip3.set_value("—")
        self._apply_mode_layout()
        self._apply_and_save_config()
        if self._config.app_mode == "mpris":
            self._apply_players_update(self._players)

    def _on_return_to_mpris(self) -> None:
        self._updating_ui = True
        try:
            self._config.app_mode = "mpris"
            self._exp_mouse_mode_row.set_active(False)
            self._exp_picture_mode_row.set_active(False)
        finally:
            self._updating_ui = False

        self._last_action_text = ""
        self._chip3.set_value("—")
        self._apply_mode_layout()
        self._apply_and_save_config()
        self._apply_players_update(self._players)

    def _on_picture_date_format_changed(self, text: str) -> None:
        if self._updating_ui:
            return
        self._config.picture_date_format = text.strip() or "dd-MM-yy"
        self._update_picture_path_preview()
        self._apply_and_save_config()

    def _on_open_pictures_folder(self) -> None:
        folder = build_picture_folder(date_format=self._config.picture_date_format)
        folder.mkdir(parents=True, exist_ok=True)
        open_path_in_file_manager(folder)

    def _on_open_extension_folder(self) -> None:
        ext_dir = get_extension_dir()
        if ext_dir is not None:
            open_path_in_file_manager(ext_dir)
        else:
            logger.warning("browser_extension/ folder not found alongside package")

    def _update_voice_subtitles(self) -> None:
        if self._service.is_extension_connected:
            ext_ver = self._service.extension_version
            if ext_ver and ext_ver >= "0.2.1":
                self._tab_bridge_row.set_subtitle(
                    f"Extension v{ext_ver} connected — FILO tab stack & Spotify Web Connect ready"
                )
            else:
                self._tab_bridge_row.set_subtitle(
                    "Extension connected (outdated — click Reload in chrome://extensions)"
                )
        else:
            self._tab_bridge_row.set_subtitle(
                "Managed window mode — load browser_extension/ in Chrome/Firefox for in-browser tabs"
            )

        if self._config.experimental_voice_search and self._config.voice_auto_language:
            self._whisper_model_row.set_subtitle(f"Status: {self._service.whisper_status}")
        else:
            self._whisper_model_row.set_subtitle(
                "Choose speed (base) or higher multilingual accuracy (small)"
            )

    def _on_about_clicked(self) -> None:
        cam_list = ", ".join(c.label for c in self._cameras) or "None detected"
        ext_state = (
            "Connected" if self._service.is_extension_connected else "Managed Window Fallback"
        )
        ok_mouse, mouse_msg = probe_mouse_backend()
        debug_lines = [
            f"Hand MPRIS: {__version__}",
            f"Operating System: {self._sys_info.os_badge} ({self._sys_info.arch})",
            f"Display Session: {self._sys_info.display_session}",
            f"Python: {self._sys_info.python_version}",
            f"UI Toolkit: {self._sys_info.qt_version}",
            f"Theme: {get_theme(self._config.ui_theme).label}",
            f"Active Mode: {self._config.app_mode}",
            f"Media Stack: {self._sys_info.media_backend_hint}",
            f"Cameras: {cam_list}",
            f"Voice Assistant: {'Enabled' if self._config.experimental_voice_search else 'Disabled'}",
            f"Auto-Detect Language (Whisper): {'Enabled (' + self._config.voice_whisper_model + ')' if self._config.voice_auto_language else 'Disabled'}",
            f"Default Play Platform: {self._config.voice_default_music_service}",
            f"Web Search Engine: {self._config.voice_search_engine}",
            f"Circular Index Volume (Exp): {'Enabled' if self._config.experimental_circular_volume else 'Disabled'}",
            f"Mouse Backend: {mouse_msg if ok_mouse else 'Unavailable (' + mouse_msg + ')'}",
            f"Picture Countdown: {self._config.picture_countdown_sec}s ({self._config.picture_date_format})",
            f"Tab Control: {ext_state}"
            + (f" (v{self._service.extension_version})" if self._service.extension_version else ""),
            f"Spotify Web Connect Tab: {'Detected' if self._service.has_spotify_web_tab else 'Not detected'}",
        ]
        dlg = AboutDialog(self._sys_info, debug_lines, parent=self)
        dlg.exec()

    def _on_setting_changed(self, source: object = None) -> None:
        if self._updating_ui:
            return

        self._config.mirror_video = self._mirror_row.is_active()
        self._config.fallback_system_volume = self._fallback_vol_row.is_active()
        self._config.require_open_for_motion = self._require_open_row.is_active()
        self._config.experimental_voice_search = self._voice_enable_row.is_active()
        self._config.voice_auto_language = self._auto_lang_row.is_active()
        self._config.experimental_circular_volume = self._exp_circular_vol_row.is_active()

        voice_on = self._config.experimental_voice_search
        auto_on = self._config.voice_auto_language
        self._music_platform_row.setEnabled(voice_on)
        self._search_engine_row.setEnabled(voice_on)
        self._browser_row.setEnabled(voice_on)
        self._auto_lang_row.setEnabled(voice_on)
        self._whisper_model_row.setEnabled(voice_on and auto_on)
        self._lang_row.setEnabled(voice_on and not auto_on)
        self._tab_bridge_row.setEnabled(voice_on)

        self._config.swipe_sensitivity = self._swipe_sens_row.value() / 100.0
        self._config.volume_sensitivity = self._vol_sens_row.value() / 100.0
        self._config.volume_step_percent = int(round(self._vol_step_row.value()))
        self._config.swipe_cooldown_sec = round(self._cooldown_row.value(), 2)

        if source is self._pic_resp_row:
            resp = self._pic_resp_row.value() / 100.0
            self._config.pose_responsiveness = resp
            self._updating_ui = True
            try:
                self._pose_resp_row.set_value(resp * 100.0)
            finally:
                self._updating_ui = False
        else:
            resp = self._pose_resp_row.value() / 100.0
            self._config.pose_responsiveness = resp
            self._updating_ui = True
            try:
                self._pic_resp_row.set_value(resp * 100.0)
            finally:
                self._updating_ui = False

        self._config.mouse_sensitivity = self._mouse_sens_row.value() / 100.0
        self._config.mouse_smoothing = self._mouse_smooth_row.value() / 100.0
        self._config.mouse_pinch_sensitivity = self._mouse_pinch_row.value() / 100.0
        self._config.mouse_active_margin = self._mouse_margin_row.value() / 100.0
        self._config.mouse_drag_enabled = self._mouse_drag_row.is_active()
        self._config.picture_countdown_sec = int(round(self._pic_countdown_row.value()))

        self._apply_mode_layout()
        self._apply_and_save_config()
        self._update_voice_subtitles()

    def _on_reset_defaults(self) -> None:
        defaults = AppConfig()
        defaults.ui_theme = self._config.ui_theme
        defaults.service_enabled = self._config.service_enabled
        defaults.camera_device = self._config.camera_device
        defaults.show_preview = self._config.show_preview
        defaults.app_mode = self._config.app_mode
        self._config = defaults.clamp()
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    def _on_reset_mouse_defaults(self) -> None:
        defaults = AppConfig()
        self._config.mouse_tracking_mode = defaults.mouse_tracking_mode
        self._config.mouse_sensitivity = defaults.mouse_sensitivity
        self._config.mouse_smoothing = defaults.mouse_smoothing
        self._config.mouse_pinch_sensitivity = defaults.mouse_pinch_sensitivity
        self._config.mouse_active_margin = defaults.mouse_active_margin
        self._config.mouse_drag_enabled = defaults.mouse_drag_enabled
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    # ------------------------------------------------------------------
    # Worker Thread Callbacks -> Qt Main Thread Updates
    # ------------------------------------------------------------------

    def _on_service_status(self, status: ServiceStatus) -> None:
        self._signals.status_updated.emit(status)

    def _apply_status_ui(self, status: ServiceStatus) -> None:
        pose_text = status.pose_label or status.hand_pose.value

        if status.state == "Listening":
            self._set_status_pill("Listening…", "listening")
            self._service_subtitle.setText(
                "Microphone open — speak your command & close finger"
            )
            self._chip2.set_value(pose_text)
        elif status.state == "Countdown":
            secs = max(1, int(round(status.countdown_sec + 0.49)))
            self._set_status_pill(f"Snap in {secs}s…", "countdown")
            self._service_subtitle.setText("Strike your pose — capturing automatically!")
            self._chip2.set_value(pose_text)
        elif status.state == "Active":
            self._set_status_pill("Active", "active")
            cam_text = status.camera_path or "camera"
            fps_str = f" • {status.fps:.0f} FPS" if status.fps > 0 else ""
            if status.app_mode == "mouse":
                self._service_subtitle.setText(f"Mouse tracking on {cam_text}{fps_str}")
                if status.mouse_backend:
                    self._chip1.set_value(status.mouse_backend)
                    self._mouse_backend_row.set_subtitle(f"Active: {status.mouse_backend}")
            elif status.app_mode == "picture":
                self._service_subtitle.setText(
                    f"Ready on {cam_text}{fps_str} — close open hand to snap"
                )
            else:
                self._service_subtitle.setText(f"Tracking on {cam_text}{fps_str}")
            self._chip2.set_value(pose_text)
        elif status.state == "Starting":
            self._set_status_pill("Starting…", "starting")
            self._service_subtitle.setText("Initializing webcam and MediaPipe model…")
        elif status.state == "Error":
            self._set_status_pill("Error", "error")
            self._service_subtitle.setText(status.error or "Camera error")
            self._updating_ui = True
            self._service_switch.setChecked(False)
            self._updating_ui = False
            self._reset_preview_placeholder()
        else:
            self._set_status_pill("Stopped", "stopped")
            self._service_subtitle.setText("Disabled — webcam is released")
            self._chip2.set_value("Idle")
            self._reset_preview_placeholder()

    def _on_service_action(self, event: GestureEvent | None, result: ActionResult) -> None:
        self._last_action_text = result.detail
        self._last_action_ts = time.monotonic()
        self._signals.action_updated.emit(event, result)

    def _apply_action_ui(self, _event: GestureEvent | None, result: ActionResult) -> None:
        self._chip3.set_value(result.detail)
        if result.action == "picture_capture":
            self._update_picture_path_preview()

    def _on_service_frame(
        self,
        bgr_frame: np.ndarray,
        hand_frame: HandFrame,
        snapshot: AnySnapshot,
    ) -> None:
        action_caption = (
            self._last_action_text
            if (time.monotonic() - self._last_action_ts) < 2.2
            else ""
        )
        rgb = render_preview_overlay(
            bgr_frame,
            hand_frame,
            snapshot,
            bottom_edge_guard=self._config.bottom_edge_guard,
            last_action_text=action_caption,
            is_listening=self._service.is_listening,
            circular_volume=self._config.experimental_circular_volume,
            mouse_tracking_mode=self._config.mouse_tracking_mode,
            mouse_active_margin=self._config.mouse_active_margin,
            theme_key=self._config.ui_theme,
        )
        with self._frame_lock:
            self._pending_rgb = rgb
            if not self._frame_scheduled:
                self._frame_scheduled = True
                self._signals.frame_ready.emit()

    def _paint_pending_frame(self) -> None:
        with self._frame_lock:
            rgb = self._pending_rgb
            self._pending_rgb = None
            self._frame_scheduled = False

        if rgb is None or not self._service.is_running:
            return

        h, w, _ = rgb.shape
        qimg = QImage(rgb.data, w, h, w * 3, QImage.Format.Format_RGB888).copy()
        pix = QPixmap.fromImage(qimg).scaled(
            self._preview_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._preview_label.setText("")
        self._preview_label.setPixmap(pix)

    def _reset_preview_placeholder(self) -> None:
        self._preview_label.setPixmap(QPixmap())
        self._preview_label.setText(
            "Enable the service above to start live hand tracking preview"
        )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self._player_timer.stop()
        self._service.shutdown()
        try:
            self._config.save(self._config_path)
        except OSError:
            pass
        self._media.close()
        event.accept()
