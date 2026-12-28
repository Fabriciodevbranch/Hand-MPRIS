"""Main cross-platform PySide6 (Qt 6) widescreen dashboard window for Hand MPRIS."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QIcon, QImage, QPixmap, QPixmapCache, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hand_mpris import __version__
from hand_mpris.camera import CameraDevice, camera_format_options, list_cameras
from hand_mpris.config import AppConfig
from hand_mpris.gestures import GestureEvent, GestureType, HandPose
from hand_mpris.mouse_controller import probe_mouse_backend
from hand_mpris.mpris import (
    ActionResult,
    MediaTrackStatus,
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
from hand_mpris.plugin_runtime.config_migration import (
    BUNDLED_AIR_MOUSE_ID,
    BUNDLED_PICTURE_CAPTURE_ID,
    BUNDLED_VOICE_ASSISTANT_ID,
)
from hand_mpris.resolvers import DEFAULT_MUSIC_PLATFORMS, SEARCH_ENGINES
from hand_mpris.resources import get_app_icon_path, get_extension_dir
from hand_mpris.service import AnySnapshot, GestureService, ServiceStatus
from hand_mpris.tracker import HandFrame
from hand_mpris.ui.about_dialog import AboutDialog
from hand_mpris.ui.dashboard_widgets import (
    CircularVolumeGauge,
    GestureActivityBar,
    GestureMeterRow,
    ProcessMetrics,
    SidebarNavButton,
    ThemePreviewCard,
    TopStatusPill,
)
from hand_mpris.ui.media_card import MediaStatusCard
from hand_mpris.ui.overlay import render_preview_overlay
from hand_mpris.ui.plugin_manager import PluginManagerWidget
from hand_mpris.ui.themes import THEME_OPTIONS, THEMES, build_stylesheet, get_theme
from hand_mpris_sdk.models import PluginState
from hand_mpris.ui.widgets import (
    ActionRow,
    ComboRow,
    EntryRow,
    PreferenceSection,
    SliderRow,
    SwitchRow,
    ToggleSwitch,
)
from hand_mpris.voice_search import VOICE_LANGUAGES, BrowserOption, list_browsers
from hand_mpris.whisper_stt import WHISPER_MODELS

logger = logging.getLogger(__name__)

_MOUSE_PRIMARY_HANDS: tuple[tuple[str, str], ...] = (
    ("right", "Right Hand (Default)"),
    ("left", "Left Hand"),
)

_MOUSE_TRACKING_MODES: tuple[tuple[str, str], ...] = (
    ("relative", "Relative (Trackpad)"),
    ("absolute", "Absolute (Screen Map)"),
)

_RESOLUTION_PRESETS: tuple[tuple[int, int, str], ...] = (
    (640, 480, "640×480"),
    (960, 540, "960×540"),
    (1280, 720, "1280×720"),
)

_TAB_ORDER: tuple[str, ...] = (
    "home",
    "gestures",
    "mouse",
    "picture",
    "voice",
    "plugins",
    "themes",
    "settings",
)

_BUNDLED_TAB_PLUGIN_MAP: dict[str, str] = {
    "mouse": BUNDLED_AIR_MOUSE_ID,
    "picture": BUNDLED_PICTURE_CAPTURE_ID,
    "voice": BUNDLED_VOICE_ASSISTANT_ID,
}


class _UiSignals(QObject):
    """Thread-safe signal bridge from background worker threads to Qt main thread."""

    status_updated = Signal(object)
    action_updated = Signal(object, object)
    frame_ready = Signal()
    media_updated = Signal(list, object)


class HandMprisWindow(QMainWindow):
    """Cross-platform PySide6 multi-tab dashboard for MPRIS, Voice, Mouse, and Picture modes."""

    def __init__(
        self,
        config: AppConfig,
        config_path: Path | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Hand MPRIS")
        self.resize(1160, 750)
        self.setMinimumSize(940, 640)

        icon_path = get_app_icon_path()
        if icon_path is not None:
            self.setWindowIcon(QIcon(str(icon_path)))

        self._config = config.clamp()
        self._config_path = config_path
        self._sys_info = detect_system_info()
        self._media = create_media_controller()
        self._cameras: list[CameraDevice] = []
        self._format_options: tuple[tuple[str, str], ...] = camera_format_options()
        self._players: list[PlayerInfo] = []
        self._media_status: MediaTrackStatus = MediaTrackStatus()
        self._browsers: list[BrowserOption] = list_browsers()
        self._updating_ui = False
        self._active_tab = "home"
        self._metrics = ProcessMetrics()

        # Latest-frame slot to prevent flooding the Qt event loop
        self._frame_lock = threading.Lock()
        self._pending_rgb: np.ndarray | None = None
        self._frame_scheduled = False
        self._last_action_text: str = ""
        self._last_action_ts: float = 0.0
        self._last_gesture_key: str = ""
        self._last_gesture_ts: float = 0.0
        self._action_log_lines: deque[str] = deque(maxlen=40)
        self._last_voice_phrase: str = "Waiting for 1-finger voice command"
        self._media_poll_inflight = False

        self._signals = _UiSignals(self)
        self._signals.status_updated.connect(self._apply_status_ui)
        self._signals.action_updated.connect(self._apply_action_ui)
        self._signals.frame_ready.connect(self._paint_pending_frame)
        self._signals.media_updated.connect(self._apply_media_poll)

        self._service = GestureService(
            config=self._config,
            mpris=self._media,
            on_status=self._on_service_status,
            on_frame=self._on_service_frame,
            on_action=self._on_service_action,
        )

        self._nav_buttons: dict[str, SidebarNavButton] = {}
        self._dynamic_tab_buttons: dict[str, SidebarNavButton] = {}
        self._dynamic_tab_pages: dict[str, QWidget] = {}
        self._dynamic_dashboard_cards: dict[str, QWidget] = {}
        self._theme_cards: dict[str, ThemePreviewCard] = {}
        self._mpris_meter_rows: dict[str, GestureMeterRow] = {}
        self._mouse_meter_rows: dict[str, GestureMeterRow] = {}
        self._picture_meter_rows: dict[str, GestureMeterRow] = {}

        self._build_ui()
        self._apply_theme(self._config.ui_theme)
        self._service.ensure_bridge_started()
        self._refresh_cameras(initial=True)
        self._schedule_media_poll()
        self._sync_widgets_from_config()
        self._sync_plugin_ui_contributions()
        self._select_tab("home")

        # Poll active media players, track status, and process metrics every 2s without blocking UI
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2000)
        self._poll_timer.timeout.connect(self._on_periodic_poll)
        self._poll_timer.start()
        self._update_process_metrics()

        if self._config.service_enabled:
            self._service.start()

    # ------------------------------------------------------------------
    # Top-Level Layout: Header Bar + Left Rail + Stacked Tab Pages
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_header_bar())

        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)

        body_row.addWidget(self._build_sidebar_rail())

        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_home_page())
        self._pages.addWidget(self._build_gestures_page())
        self._pages.addWidget(self._build_mouse_page())
        self._pages.addWidget(self._build_picture_page())
        self._pages.addWidget(self._build_voice_page())
        self._pages.addWidget(self._build_plugins_page())
        self._pages.addWidget(self._build_themes_page())
        self._pages.addWidget(self._build_settings_page())
        body_row.addWidget(self._pages, 1)

        root_layout.addLayout(body_row, 1)
        self.setCentralWidget(central)

    def _build_header_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("headerBar")
        bar.setFixedHeight(52)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 6, 14, 6)
        layout.setSpacing(10)

        # Left: App icon + Title + Version
        icon_lbl = QLabel()
        icon_path = get_app_icon_path()
        if icon_path is not None:
            pix = QPixmap(str(icon_path)).scaled(
                24,
                24,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            icon_lbl.setPixmap(pix)
        else:
            icon_lbl.setText("✋")
        layout.addWidget(icon_lbl)

        self._header_title = QLabel("Hand-MPRIS")
        self._header_title.setObjectName("headerTitle")
        layout.addWidget(self._header_title)

        ver_lbl = QLabel(f"•  v{__version__}")
        ver_lbl.setObjectName("headerVersion")
        layout.addWidget(ver_lbl)

        layout.addStretch(1)

        # Center: 4 Live Status Pills (matching mockup)
        self._pill_cam = TopStatusPill("Webcam: Stopped", "neutral")
        self._pill_mode = TopStatusPill("MPRIS: Idle", "neutral")
        self._pill_voice = TopStatusPill("Voice: Off", "neutral")
        self._pill_fps = TopStatusPill("FPS: —", "neutral")

        layout.addWidget(self._pill_cam)
        layout.addWidget(self._pill_mode)
        layout.addWidget(self._pill_voice)
        layout.addWidget(self._pill_fps)

        layout.addStretch(1)

        # Right: Global Service Switch + Quick Theme + Settings
        svc_lbl = QLabel("Service")
        svc_lbl.setObjectName("cardSubtle")
        self._service_switch = ToggleSwitch()
        self._service_switch.setToolTip("Enable or disable webcam hand tracking")
        self._service_switch.toggled.connect(self._on_service_switch_changed)

        self._theme_cycle_btn = QPushButton("◐")
        self._theme_cycle_btn.setObjectName("headerIconBtn")
        self._theme_cycle_btn.setToolTip("Cycle app theme")
        self._theme_cycle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._theme_cycle_btn.clicked.connect(self._on_cycle_theme)

        self._header_settings_btn = QPushButton("⚙")
        self._header_settings_btn.setObjectName("headerIconBtn")
        self._header_settings_btn.setToolTip("Open Settings")
        self._header_settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._header_settings_btn.clicked.connect(lambda: self._select_tab("settings"))

        layout.addWidget(svc_lbl)
        layout.addWidget(self._service_switch)
        layout.addWidget(self._theme_cycle_btn)
        layout.addWidget(self._header_settings_btn)

        return bar

    def _build_sidebar_rail(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("sidebarRail")
        rail.setFixedWidth(92)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(7, 12, 7, 12)
        layout.setSpacing(6)

        top_items = [
            ("home", "⌂", "Home"),
            ("gestures", "✦", "Gestures"),
            ("mouse", "◎", "Air-Mouse"),
            ("picture", "▣", "Picture"),
            ("voice", "♪", "Voice"),
            ("plugins", "❖", "Plugins"),
            ("themes", "◐", "Themes"),
        ]
        for key, glyph, label in top_items:
            btn = SidebarNavButton(glyph, label)
            btn.clicked.connect(lambda _checked=False, k=key: self._select_tab(k))
            layout.addWidget(btn)
            self._nav_buttons[key] = btn

        # Dynamic container for third-party plugin sidebar_tab contributions
        self._dynamic_nav_layout = QVBoxLayout()
        self._dynamic_nav_layout.setContentsMargins(0, 0, 0, 0)
        self._dynamic_nav_layout.setSpacing(6)
        layout.addLayout(self._dynamic_nav_layout)

        layout.addStretch(1)

        settings_btn = SidebarNavButton("⚙", "Settings")
        settings_btn.clicked.connect(lambda _checked=False: self._select_tab("settings"))
        layout.addWidget(settings_btn)
        self._nav_buttons["settings"] = settings_btn

        about_btn = SidebarNavButton("ⓘ", "About")
        about_btn.setToolTip("About Hand MPRIS")
        about_btn.clicked.connect(self._on_about_clicked)
        layout.addWidget(about_btn)

        return rail

    def _wrap_scroll_page(self, content: QWidget, max_width: int | None = 860) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setObjectName("mainScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        outer = QWidget()
        outer.setObjectName("scrollContent")
        h = QHBoxLayout(outer)
        h.setContentsMargins(20, 18, 20, 24)
        if max_width is not None:
            content.setMaximumWidth(max_width)
            content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            h.addStretch(1)
            h.addWidget(content, 12)
            h.addStretch(1)
        else:
            h.addWidget(content, 1)

        scroll.setWidget(outer)
        return scroll

    def _make_page_header(self, title: str, subtitle: str) -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(2, 0, 2, 6)
        v.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("pageTitle")
        s = QLabel(subtitle)
        s.setObjectName("pageSubtitle")
        s.setWordWrap(True)
        v.addWidget(t)
        v.addWidget(s)
        return box

    # ------------------------------------------------------------------
    # Tab 1: Home Dashboard (2-Column Layout Mirroring Mockup)
    # ------------------------------------------------------------------

    def _build_home_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setObjectName("mainScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        container.setObjectName("scrollContent")
        grid = QHBoxLayout(container)
        grid.setContentsMargins(16, 14, 16, 16)
        grid.setSpacing(14)

        # ---- Left Column (~54%): Live Camera + Audio & Media Status ----
        left_col = QVBoxLayout()
        left_col.setSpacing(14)
        left_col.addWidget(self._build_camera_card(), 3)
        self._media_card = MediaStatusCard()
        self._media_card.previous_clicked.connect(lambda: self._trigger_media_btn("previous"))
        self._media_card.play_pause_clicked.connect(
            lambda want_play: self._trigger_media_btn("play" if want_play else "pause")
        )
        self._media_card.next_clicked.connect(lambda: self._trigger_media_btn("next"))
        left_col.addWidget(self._media_card, 0)

        # ---- Right Column (~46%): Gesture Activity & Log + Quick Modes + System ----
        right_col = QVBoxLayout()
        right_col.setSpacing(14)
        right_col.addWidget(self._build_gesture_activity_card(), 3)
        right_col.addWidget(self._build_multimodal_card(), 0)
        right_col.addWidget(self._build_system_card(), 0)
        self._dynamic_cards_layout = QVBoxLayout()
        self._dynamic_cards_layout.setContentsMargins(0, 0, 0, 0)
        self._dynamic_cards_layout.setSpacing(10)
        right_col.addLayout(self._dynamic_cards_layout, 0)

        grid.addLayout(left_col, 54)
        grid.addLayout(right_col, 46)

        scroll.setWidget(container)
        return scroll

    def _build_camera_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("dashCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        # Header row
        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("◉  Live Camera & Hand Tracking")
        title.setObjectName("cardTitle")
        header.addWidget(title)
        header.addStretch(1)

        self._preview_vis_btn = QPushButton("Hide Preview")
        self._preview_vis_btn.setObjectName("pillBtn")
        self._preview_vis_btn.setCheckable(True)
        self._preview_vis_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._preview_vis_btn.toggled.connect(self._on_preview_btn_toggled)
        header.addWidget(self._preview_vis_btn)
        layout.addLayout(header)

        # Experimental mode quick banner (sits cleanly on its own row so column widths never shift)
        self._home_mode_banner = QFrame()
        self._home_mode_banner.setObjectName("modeBanner")
        mb_l = QHBoxLayout(self._home_mode_banner)
        mb_l.setContentsMargins(10, 5, 8, 5)
        mb_l.setSpacing(8)
        self._mode_banner_label = QLabel("")
        self._mode_banner_label.setObjectName("modeBannerLabel")
        ret_btn = QPushButton("Return to MPRIS")
        ret_btn.setObjectName("pillBtn")
        ret_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ret_btn.clicked.connect(self._on_return_to_mpris)
        mb_l.addWidget(self._mode_banner_label, 1)
        mb_l.addWidget(ret_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self._home_mode_banner.setVisible(False)
        layout.addWidget(self._home_mode_banner)

        # Preview canvas
        self._preview_frame = QFrame()
        self._preview_frame.setObjectName("previewFrame")
        self._preview_frame.setMinimumHeight(285)
        self._preview_frame.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        pf_l = QVBoxLayout(self._preview_frame)
        pf_l.setContentsMargins(4, 4, 4, 4)

        self._preview_label = QLabel(
            "Enable the Service switch in the top bar to start live hand tracking"
        )
        self._preview_label.setObjectName("previewPlaceholder")
        self._preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_label.setWordWrap(True)
        self._preview_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored
        )
        pf_l.addWidget(self._preview_label)
        layout.addWidget(self._preview_frame, 1)

        # Bottom controls strip: Camera | Resolution | Format | Toggle Tracking Overlay
        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)

        cam_box = QVBoxLayout()
        cam_box.setSpacing(2)
        cam_lbl = QLabel("Camera")
        cam_lbl.setObjectName("cardSubtle")
        cam_row = QHBoxLayout()
        cam_row.setSpacing(4)
        self._home_cam_combo = QComboBox()
        self._home_cam_combo.setMinimumWidth(124)
        self._home_cam_combo.currentIndexChanged.connect(self._on_camera_selected)
        cam_refresh = QPushButton("↻")
        cam_refresh.setObjectName("smallIconBtn")
        cam_refresh.setToolTip("Rescan connected cameras")
        cam_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        cam_refresh.clicked.connect(lambda: self._refresh_cameras(initial=False))
        cam_row.addWidget(self._home_cam_combo, 1)
        cam_row.addWidget(cam_refresh)
        cam_box.addWidget(cam_lbl)
        cam_box.addLayout(cam_row)

        res_box = QVBoxLayout()
        res_box.setSpacing(2)
        res_lbl = QLabel("Resolution")
        res_lbl.setObjectName("cardSubtle")
        self._home_res_combo = QComboBox()
        self._home_res_combo.setObjectName("compactCombo")
        self._home_res_combo.addItems([label for _w, _h, label in _RESOLUTION_PRESETS])
        self._home_res_combo.currentIndexChanged.connect(self._on_resolution_selected)
        res_box.addWidget(res_lbl)
        res_box.addWidget(self._home_res_combo)

        fmt_box = QVBoxLayout()
        fmt_box.setSpacing(2)
        fmt_lbl = QLabel("Format")
        fmt_lbl.setObjectName("cardSubtle")
        self._home_fmt_combo = QComboBox()
        self._home_fmt_combo.setObjectName("compactCombo")
        self._home_fmt_combo.addItems([label for _k, label in self._format_options])
        self._home_fmt_combo.setToolTip(
            "Auto negotiates via DirectShow (Windows) or V4L2 (Linux), preferring MJPEG and higher FPS"
            if is_windows()
            else "Auto negotiates via V4L2, preferring MJPEG when YUYV limits resolution and prioritizing FPS"
        )
        self._home_fmt_combo.currentIndexChanged.connect(self._on_camera_format_selected)
        fmt_box.addWidget(fmt_lbl)
        fmt_box.addWidget(self._home_fmt_combo)

        overlay_box = QVBoxLayout()
        overlay_box.setSpacing(2)
        overlay_lbl = QLabel("Overlay")
        overlay_lbl.setObjectName("cardSubtle")
        overlay_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._home_overlay_switch = ToggleSwitch()
        self._home_overlay_switch.setToolTip("Toggle hand tracking skeleton & HUD overlay")
        self._home_overlay_switch.toggled.connect(self._on_overlay_toggled)
        overlay_box.addWidget(overlay_lbl)
        overlay_box.addWidget(self._home_overlay_switch, 0, Qt.AlignmentFlag.AlignCenter)

        ctrl.addLayout(cam_box, 3)
        ctrl.addLayout(res_box, 1)
        ctrl.addLayout(fmt_box, 1)
        ctrl.addLayout(overlay_box, 0)
        layout.addLayout(ctrl)

        return card

    def _build_gesture_activity_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("dashCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("✦  Gesture Recognizer & Action Log")
        title.setObjectName("cardTitle")
        self._live_pose_badge = QLabel("Pose: Idle")
        self._live_pose_badge.setObjectName("valueBadge")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self._live_pose_badge)
        layout.addLayout(header)

        # Mode-specific real gesture meter lists (swapped dynamically by app_mode)
        self._gesture_meters_stack = QStackedWidget()

        # Page 0: MPRIS real gestures
        mpris_box = QWidget()
        mpris_l = QVBoxLayout(mpris_box)
        mpris_l.setContentsMargins(0, 2, 0, 2)
        mpris_l.setSpacing(4)
        mpris_specs = [
            ("pause", "Open → Close", "Pause"),
            ("play", "Closed → Open", "Play"),
            ("next", "Slide Left", "Next Track"),
            ("previous", "Slide Right", "Previous Track"),
            ("volume", "Up / Down", "Volume Step"),
            ("voice", "1 Finger Up", "Voice Assistant"),
            ("close_tab", "2 Fingers Up", "Close App Tab"),
        ]
        for key, g_lbl, a_lbl in mpris_specs:
            row = GestureMeterRow(g_lbl, a_lbl)
            mpris_l.addWidget(row)
            self._mpris_meter_rows[key] = row
        self._gesture_meters_stack.addWidget(mpris_box)

        # Page 1: Mouse Mode real gestures
        mouse_box = QWidget()
        mouse_l = QVBoxLayout(mouse_box)
        mouse_l.setContentsMargins(0, 2, 0, 2)
        mouse_l.setSpacing(6)
        for key, g_lbl, a_lbl in [
            ("move", "Primary Hand", "Move Cursor"),
            ("left_pinch", "Thumb + Index", "Left Click / Drag"),
            ("right_pinch", "Thumb + Middle", "Right Click"),
            ("scroll", "2nd Hand Pinch", "Scroll (X & Y)"),
        ]:
            row = GestureMeterRow(g_lbl, a_lbl)
            mouse_l.addWidget(row)
            self._mouse_meter_rows[key] = row
        mouse_l.addStretch(1)
        self._gesture_meters_stack.addWidget(mouse_box)

        # Page 2: Picture Mode real gestures
        pic_box = QWidget()
        pic_l = QVBoxLayout(pic_box)
        pic_l.setContentsMargins(0, 2, 0, 2)
        pic_l.setSpacing(6)
        for key, g_lbl, a_lbl in [
            ("shutter", "Open → Close", "Start Timer"),
            ("capture", "Countdown", "Save Photo"),
        ]:
            row = GestureMeterRow(g_lbl, a_lbl)
            pic_l.addWidget(row)
            self._picture_meter_rows[key] = row
        pic_l.addStretch(1)
        self._gesture_meters_stack.addWidget(pic_box)

        layout.addWidget(self._gesture_meters_stack)

        # Timestamped Action Log box
        self._action_log = QPlainTextEdit()
        self._action_log.setObjectName("actionLogBox")
        self._action_log.setReadOnly(True)
        self._action_log.setFixedHeight(84)
        self._action_log.setPlaceholderText("Live gesture and voice actions will appear here…")
        layout.addWidget(self._action_log)

        return card

    def _build_multimodal_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("dashCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        title = QLabel("◎  Multimodal & Experimental Controls")
        title.setObjectName("cardTitle")
        layout.addWidget(title)

        # Row 1: Air-Mouse Mode (Exp.) + Picture Mode (Exp.)
        modes_row = QHBoxLayout()
        modes_row.setSpacing(12)

        # Mouse sub-box
        mouse_col = QVBoxLayout()
        mouse_col.setSpacing(3)
        m_lbl = QLabel("Air-Mouse Mode (Exp.)")
        m_lbl.setObjectName("rowTitle")
        m_ctrl = QHBoxLayout()
        m_ctrl.setSpacing(8)
        self._home_mouse_switch = ToggleSwitch()
        self._home_mouse_switch.toggled.connect(self._on_mouse_mode_toggled)
        self._home_mouse_state = QLabel("OFF")
        self._home_mouse_state.setObjectName("cardSubtle")
        m_cfg = QPushButton("Tune")
        m_cfg.setObjectName("pillBtn")
        m_cfg.setCursor(Qt.CursorShape.PointingHandCursor)
        m_cfg.clicked.connect(lambda: self._select_tab("mouse"))
        m_ctrl.addWidget(self._home_mouse_switch)
        m_ctrl.addWidget(self._home_mouse_state)
        m_ctrl.addStretch(1)
        m_ctrl.addWidget(m_cfg)
        mouse_col.addWidget(m_lbl)
        mouse_col.addLayout(m_ctrl)

        # Picture sub-box
        pic_col = QVBoxLayout()
        pic_col.setSpacing(3)
        p_lbl = QLabel("Picture Timer Mode (Exp.)")
        p_lbl.setObjectName("rowTitle")
        p_ctrl = QHBoxLayout()
        p_ctrl.setSpacing(8)
        self._home_pic_switch = ToggleSwitch()
        self._home_pic_switch.toggled.connect(self._on_picture_mode_toggled)
        self._home_pic_state = QLabel("OFF")
        self._home_pic_state.setObjectName("cardSubtle")
        p_cfg = QPushButton("Tune")
        p_cfg.setObjectName("pillBtn")
        p_cfg.setCursor(Qt.CursorShape.PointingHandCursor)
        p_cfg.clicked.connect(lambda: self._select_tab("picture"))
        p_ctrl.addWidget(self._home_pic_switch)
        p_ctrl.addWidget(self._home_pic_state)
        p_ctrl.addStretch(1)
        p_ctrl.addWidget(p_cfg)
        pic_col.addWidget(p_lbl)
        pic_col.addLayout(p_ctrl)

        modes_row.addLayout(mouse_col, 1)
        modes_row.addLayout(pic_col, 1)
        layout.addLayout(modes_row)

        # Divider
        div = QFrame()
        div.setObjectName("rowDivider")
        div.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(div)

        # Row 2: Voice Assistant Toggle + Last Voice Phrase
        voice_row = QHBoxLayout()
        voice_row.setSpacing(12)

        v_left = QVBoxLayout()
        v_left.setSpacing(3)
        v_lbl = QLabel("Voice Assistant (1-Finger)")
        v_lbl.setObjectName("rowTitle")
        v_ctrl = QHBoxLayout()
        v_ctrl.setSpacing(8)
        self._home_voice_switch = ToggleSwitch()
        self._home_voice_switch.toggled.connect(self._on_home_voice_toggled)
        self._home_voice_state = QLabel("OFF")
        self._home_voice_state.setObjectName("cardSubtle")
        v_ctrl.addWidget(self._home_voice_switch)
        v_ctrl.addWidget(self._home_voice_state)
        v_ctrl.addStretch(1)
        v_left.addWidget(v_lbl)
        v_left.addLayout(v_ctrl)

        v_right = QVBoxLayout()
        v_right.setSpacing(3)
        p_title = QLabel("Last Voice Result")
        p_title.setObjectName("cardSubtle")
        self._home_phrase_lbl = QLabel(self._last_voice_phrase)
        self._home_phrase_lbl.setObjectName("phraseBox")
        self._home_phrase_lbl.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        v_right.addWidget(p_title)
        v_right.addWidget(self._home_phrase_lbl)

        voice_row.addLayout(v_left, 4)
        voice_row.addLayout(v_right, 6)
        layout.addLayout(voice_row)

        return card

    def _build_system_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("dashCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        title = QLabel("⚙  System Integration & Cooldown")
        title.setObjectName("cardTitle")
        layout.addWidget(title)

        row = QHBoxLayout()
        row.setSpacing(12)

        def _metric(label_text: str, initial: str) -> tuple[QVBoxLayout, QLabel]:
            box = QVBoxLayout()
            box.setSpacing(2)
            lbl = QLabel(label_text)
            lbl.setObjectName("metricLabel")
            val = QLabel(initial)
            val.setObjectName("metricValue")
            box.addWidget(lbl)
            box.addWidget(val)
            return box, val

        b_cool, self._metric_cooldown = _metric("Swipe cooldown", "900ms")
        b_cpu, self._metric_cpu = _metric("CPU usage", "0.0%")
        b_mem, self._metric_mem = _metric("Memory", "— MB")

        player_box = QVBoxLayout()
        player_box.setSpacing(2)
        p_lbl = QLabel("Target Media Player")
        p_lbl.setObjectName("metricLabel")
        self._home_player_combo = QComboBox()
        self._home_player_combo.setMinimumWidth(150)
        self._home_player_combo.addItems(["Auto (Active)"])
        self._home_player_combo.currentIndexChanged.connect(self._on_player_selected)
        player_box.addWidget(p_lbl)
        player_box.addWidget(self._home_player_combo)

        row.addLayout(b_cool, 2)
        row.addLayout(b_cpu, 2)
        row.addLayout(b_mem, 2)
        row.addLayout(player_box, 5)
        layout.addLayout(row)

        return card

    # ------------------------------------------------------------------
    # Tab 2: Gestures (MPRIS Sensitivity + Circular Volume + Guide)
    # ------------------------------------------------------------------

    def _build_gestures_page(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(16)

        col.addWidget(
            self._make_page_header(
                "Gesture Studio & Sensitivity",
                "Fine-tune MPRIS gesture thresholds live and opt into Circular Index-Finger Volume",
            )
        )
        col.addWidget(self._build_sensitivity_section())

        circ_sec = PreferenceSection(
            title="Experimental Volume Mode",
            description="Optional circular index-finger volume dial for MPRIS mode",
        )
        self._gestures_circular_vol_row = SwitchRow(
            title="Circular Index-Finger Volume",
            subtitle="Replaces Up/Down volume: point index finger at screen and circle CW (+) / CCW (−)",
        )
        self._gestures_circular_vol_row.toggled.connect(self._on_circular_vol_toggled)
        circ_sec.add_row(self._gestures_circular_vol_row)
        col.addWidget(circ_sec)

        self._mpris_legend = self._build_mpris_gesture_legend()
        col.addWidget(self._mpris_legend)
        col.addStretch(1)
        return self._wrap_scroll_page(page)

    # ------------------------------------------------------------------
    # Tab 3: Mouse Control Mode (Experimental)
    # ------------------------------------------------------------------

    def _build_mouse_page(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(16)

        col.addWidget(
            self._make_page_header(
                "Air-Mouse Control (Experimental)",
                "Turn hand tracking into a virtual desktop mouse with Thumb+Index / Thumb+Middle pinch clicks",
            )
        )

        enable_sec = PreferenceSection(
            title="Mode Activation",
            description="When enabled, Hand MPRIS switches from media gestures to virtual mouse input",
        )
        self._mouse_page_enable_row = SwitchRow(
            title="Enable Mouse Control Mode",
            subtitle="Switch the entire app into a virtual hand-tracked mouse controller",
        )
        self._mouse_page_enable_row.toggled.connect(self._on_mouse_mode_toggled)
        enable_sec.add_row(self._mouse_page_enable_row)
        col.addWidget(enable_sec)

        self._mouse_section = self._build_mouse_section()
        col.addWidget(self._mouse_section)

        self._mouse_legend = self._build_mouse_gesture_legend()
        col.addWidget(self._mouse_legend)
        col.addStretch(1)
        return self._wrap_scroll_page(page)

    # ------------------------------------------------------------------
    # Tab 4: Picture Capture Mode (Experimental)
    # ------------------------------------------------------------------

    def _build_picture_page(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(16)

        col.addWidget(
            self._make_page_header(
                "Picture Capture Timer (Experimental)",
                "Close an open hand in front of your webcam to trigger a hands-free photo countdown",
            )
        )

        enable_sec = PreferenceSection(
            title="Mode Activation",
            description="Photos save cleanly to your Pictures folder with customizable date formatting",
        )
        self._picture_page_enable_row = SwitchRow(
            title="Enable Picture Capture Mode",
            subtitle="Hands-free camera timer triggered by Open → Closed hand",
        )
        self._picture_page_enable_row.toggled.connect(self._on_picture_mode_toggled)
        enable_sec.add_row(self._picture_page_enable_row)
        col.addWidget(enable_sec)

        self._picture_section = self._build_picture_section()
        col.addWidget(self._picture_section)

        self._picture_legend = self._build_picture_gesture_legend()
        col.addWidget(self._picture_legend)
        col.addStretch(1)
        return self._wrap_scroll_page(page)

    # ------------------------------------------------------------------
    # Tab 5: Voice Assistant
    # ------------------------------------------------------------------

    def _build_voice_page(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(16)

        col.addWidget(
            self._make_page_header(
                "Voice Assistant",
                "Multilingual voice commands for music, video, websites, search, and media control",
            )
        )

        self._voice_section = self._build_voice_assistant_section()
        col.addWidget(self._voice_section)

        voice_guide, _ = self._make_legend_card(
            "Voice & Tab Gesture Reference",
            [
                ("1 Finger Upright", "Open Microphone & Listen"),
                ("Close 1 Finger", "Run Voice Command"),
                ("2 Fingers Open", "Close Last App-Opened Tab (FILO)"),
                ('Say "play ..."', "Play on Default Platform (YT Music / YouTube)"),
                ('Say "open <site>"', "Open Official Website or Search"),
                ('Say "pause / next"', "Direct MPRIS Media Control"),
            ],
        )
        col.addWidget(voice_guide)
        col.addStretch(1)
        return self._wrap_scroll_page(page)

    # ------------------------------------------------------------------
    # Tab 6: Plugin Manager (Bundled & Third-Party Local Plugins)
    # ------------------------------------------------------------------

    def _build_plugins_page(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)

        col.addWidget(
            self._make_page_header(
                "Plugin Manager",
                "Manage bundled first-party modules and trusted local third-party plugins without restarting",
            )
        )

        self._plugin_manager_widget = PluginManagerWidget(
            plugin_manager=self._service.plugin_manager,
            theme_key=self._config.ui_theme,
            on_toggle_override=self._handle_plugin_manager_toggle,
            parent=page,
        )
        self._plugin_manager_widget.plugins_changed.connect(
            self._sync_plugin_ui_contributions
        )
        col.addWidget(self._plugin_manager_widget)
        col.addStretch(1)
        return self._wrap_scroll_page(page)

    def _handle_plugin_manager_toggle(self, plugin_id: str, enabled: bool) -> bool:
        """Synchronize bundled plugin enable/disable with AppConfig & mode state."""
        if plugin_id == BUNDLED_VOICE_ASSISTANT_ID:
            self._config.experimental_voice_search = bool(enabled)
            self._sync_widgets_from_config()
            self._apply_and_save_config()
            return True
        if plugin_id == BUNDLED_AIR_MOUSE_ID:
            if enabled:
                self._config.app_mode = "mouse"
            elif self._config.app_mode == "mouse":
                self._config.app_mode = "mpris"
            self._sync_widgets_from_config()
            self._apply_and_save_config()
            if not enabled:
                self._service.plugin_manager.disable(BUNDLED_AIR_MOUSE_ID)
            return True
        if plugin_id == BUNDLED_PICTURE_CAPTURE_ID:
            if enabled:
                self._config.app_mode = "picture"
            elif self._config.app_mode == "picture":
                self._config.app_mode = "mpris"
            self._sync_widgets_from_config()
            self._apply_and_save_config()
            if not enabled:
                self._service.plugin_manager.disable(BUNDLED_PICTURE_CAPTURE_ID)
            return True
        return False

    def _sync_plugin_ui_contributions(self) -> None:
        """Dynamically mount/unmount plugin UI contributions on the Qt main thread."""
        pm = self._service.plugin_manager

        # 1. Hide sidebar tabs for explicitly DISABLED or INCOMPATIBLE bundled plugins
        for tab_key, pid in _BUNDLED_TAB_PLUGIN_MAP.items():
            btn = self._nav_buttons.get(tab_key)
            rec = pm.get_plugin(pid)
            if btn is not None and rec is not None:
                visible = rec.state not in (PluginState.DISABLED, PluginState.INCOMPATIBLE)
                btn.setVisible(visible)
                if not visible and self._active_tab == tab_key:
                    self._select_tab("home")

        # 2. Dynamically mount/unmount third-party sidebar_tab contributions
        bundled_ids = set(_BUNDLED_TAB_PLUGIN_MAP.values())
        active_ext_tabs = {
            c.contribution_id: c
            for c in pm.get_ui_contributions("sidebar_tab")
            if c.plugin_id not in bundled_ids
        }
        for cid in list(self._dynamic_tab_buttons.keys()):
            if cid not in active_ext_tabs:
                btn = self._dynamic_tab_buttons.pop(cid)
                self._dynamic_nav_layout.removeWidget(btn)
                btn.deleteLater()
                page = self._dynamic_tab_pages.pop(cid, None)
                if page is not None:
                    self._pages.removeWidget(page)
                    page.deleteLater()
                if self._active_tab == cid:
                    self._select_tab("home")

        for cid, spec in active_ext_tabs.items():
            if cid in self._dynamic_tab_buttons:
                continue
            page = QWidget()
            pl = QVBoxLayout(page)
            pl.setContentsMargins(0, 0, 0, 0)
            pl.setSpacing(12)
            pl.addWidget(self._make_page_header(spec.title, f"Contributed by {spec.plugin_id}"))
            if callable(spec.factory):
                try:
                    built = spec.factory(page)
                    if isinstance(built, QWidget):
                        pl.addWidget(built)
                    else:
                        lbl = QLabel(str(built))
                        lbl.setObjectName("rowSubtitle")
                        lbl.setWordWrap(True)
                        pl.addWidget(lbl)
                except Exception as exc:
                    err = QLabel(f"UI contribution error: {exc}")
                    err.setObjectName("modeBannerLabel")
                    pl.addWidget(err)
            pl.addStretch(1)
            wrapped = self._wrap_scroll_page(page)
            self._pages.addWidget(wrapped)
            self._dynamic_tab_pages[cid] = wrapped

            btn = SidebarNavButton(spec.icon or "❖", spec.title)
            btn.clicked.connect(lambda _checked=False, k=cid: self._select_tab(k))
            self._dynamic_nav_layout.addWidget(btn)
            self._dynamic_tab_buttons[cid] = btn

        # 3. Dynamically mount/unmount third-party dashboard_card contributions on Home
        active_cards = {
            c.contribution_id: c
            for c in pm.get_ui_contributions("dashboard_card")
            if c.plugin_id not in bundled_ids
        }
        for cid in list(self._dynamic_dashboard_cards.keys()):
            if cid not in active_cards:
                card = self._dynamic_dashboard_cards.pop(cid)
                self._dynamic_cards_layout.removeWidget(card)
                card.deleteLater()

        for cid, spec in active_cards.items():
            if cid in self._dynamic_dashboard_cards:
                continue
            card = QFrame()
            card.setObjectName("dashCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 10, 14, 10)
            cl.setSpacing(4)
            t = QLabel(f"{spec.icon or '❖'}  {spec.title}")
            t.setObjectName("cardTitle")
            cl.addWidget(t)
            if callable(spec.factory):
                try:
                    built = spec.factory(card)
                    if isinstance(built, QWidget):
                        cl.addWidget(built)
                    else:
                        body = QLabel(str(built))
                        body.setObjectName("cardSubtle")
                        body.setWordWrap(True)
                        cl.addWidget(body)
                except Exception as exc:
                    body = QLabel(f"Widget error: {exc}")
                    body.setObjectName("cardSubtle")
                    cl.addWidget(body)
            self._dynamic_cards_layout.addWidget(card)
            self._dynamic_dashboard_cards[cid] = card

    # ------------------------------------------------------------------
    # Tab 7: Themes Gallery (5 Live Switchable Themes incl. Olive & Soft Purple)
    # ------------------------------------------------------------------

    def _build_themes_page(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(16)

        col.addWidget(
            self._make_page_header(
                "Appearance & Themes",
                "Switch live between all 5 curated palettes — including Lavender, Olive & Soft Purple, and Twilight Dark",
            )
        )

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)

        for idx, (key, _label) in enumerate(THEME_OPTIONS):
            spec = THEMES[key]
            card = ThemePreviewCard(spec)
            card.selected.connect(self._on_theme_card_clicked)
            grid.addWidget(card, idx // 2, idx % 2)
            self._theme_cards[key] = card

        col.addLayout(grid)
        col.addStretch(1)
        return self._wrap_scroll_page(page)

    # ------------------------------------------------------------------
    # Tab 7: Settings (Camera, Media, Volume Fallback & Experimental Overview)
    # ------------------------------------------------------------------

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(16)

        col.addWidget(
            self._make_page_header(
                "Settings & System Preferences",
                "Configure webcam hardware, media integration, volume fallback, and experimental features",
            )
        )

        col.addWidget(self._build_appearance_and_video_section())
        col.addWidget(self._build_experimental_section())
        col.addStretch(1)
        return self._wrap_scroll_page(page)

    # ------------------------------------------------------------------
    # Reusable Preference Sections (100% Existing Options Preserved)
    # ------------------------------------------------------------------

    def _build_appearance_and_video_section(self) -> PreferenceSection:
        self._video_section = PreferenceSection(
            title="Appearance, Video Source & Media",
            description="Choose your theme, webcam, preview options, and how media volume is controlled",
        )

        self._theme_row = ComboRow(
            title="App Theme",
            subtitle="Switch between Lavender, Soft Pink & White, Cozy Blue, Olive & Soft Purple, and Twilight Dark",
            items=[label for _k, label in THEME_OPTIONS],
        )
        self._theme_row.selection_changed.connect(self._on_theme_selected)
        self._video_section.add_row(self._theme_row)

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

        self._res_row = ComboRow(
            title="Camera Resolution",
            subtitle="Higher resolution gives crisper preview; 640×480 keeps CPU usage minimal",
            items=[label for _w, _h, label in _RESOLUTION_PRESETS],
        )
        self._res_row.selection_changed.connect(self._on_resolution_selected)
        self._video_section.add_row(self._res_row)

        fmt_sub = (
            "Auto negotiates via DirectShow, preferring MJPEG when available and prioritizing FPS over quality"
            if is_windows()
            else "Auto negotiates via V4L2, preferring MJPEG when YUYV limits resolution and prioritizing FPS over quality"
        )
        self._fmt_row = ComboRow(
            title="Camera Pixel Format",
            subtitle=fmt_sub,
            items=[label for _k, label in self._format_options],
        )
        self._fmt_row.selection_changed.connect(self._on_camera_format_selected)
        self._video_section.add_row(self._fmt_row)

        self._mirror_row = SwitchRow(
            title="Mirror Camera Horizontally",
            subtitle="Matches physical left/right hand direction to screen preview",
        )
        self._mirror_row.toggled.connect(lambda _v: self._on_setting_changed())
        self._video_section.add_row(self._mirror_row)

        self._show_preview_row = SwitchRow(
            title="Show Live Camera Preview",
            subtitle="Disable to save extra CPU/GPU cycles while gestures keep running in the background",
        )
        self._show_preview_row.toggled.connect(self._on_preview_switch_toggled)
        self._video_section.add_row(self._show_preview_row)

        self._overlay_row = SwitchRow(
            title="Show Tracking Overlay",
            subtitle="Draw MediaPipe 21-point hand skeleton, motion trails, and HUD badge on preview",
        )
        self._overlay_row.toggled.connect(self._on_overlay_toggled)
        self._video_section.add_row(self._overlay_row)

        self._player_row = ComboRow(
            title="Target Media Player",
            subtitle="Auto selects whichever active media player is currently playing",
            items=["Auto (Active Player)"],
        )
        self._player_row.selection_changed.connect(self._on_player_selected)
        self._video_section.add_row(self._player_row)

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
            title="Voice Configuration",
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

        self._mouse_primary_hand_row = ComboRow(
            title="Primary Hand",
            subtitle="Controls cursor & clicks; pinching Thumb + Index on your other hand switches primary hand to X/Y Scroll",
            items=[label for _k, label in _MOUSE_PRIMARY_HANDS],
        )
        self._mouse_primary_hand_row.selection_changed.connect(self._on_mouse_primary_hand_selected)
        section.add_row(self._mouse_primary_hand_row)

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
        self._exp_circular_vol_row.toggled.connect(self._on_circular_vol_toggled)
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
                ("Move Primary Hand", "Move Cursor"),
                ("Primary Thumb + Index", "Left Click (Hold to Drag)"),
                ("Primary Thumb + Middle", "Right Click"),
                ("Secondary Thumb + Index", "Hold to Scroll (X & Y with Primary Hand)"),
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
    # Tab Navigation, Theme Application & Mode Adaptation
    # ------------------------------------------------------------------

    def _select_tab(self, tab_key: str) -> None:
        if tab_key in _TAB_ORDER:
            self._active_tab = tab_key
            self._pages.setCurrentIndex(_TAB_ORDER.index(tab_key))
        elif tab_key in self._dynamic_tab_pages:
            self._active_tab = tab_key
            self._pages.setCurrentWidget(self._dynamic_tab_pages[tab_key])
        else:
            return
        for key, btn in self._nav_buttons.items():
            btn.set_active(key == tab_key)
        for key, btn in self._dynamic_tab_buttons.items():
            btn.set_active(key == tab_key)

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
        for gauge in self.findChildren(CircularVolumeGauge):
            gauge.apply_theme(spec)
        for bar in self.findChildren(GestureActivityBar):
            bar.apply_theme(spec)
        self._media_card.apply_theme(spec)
        if hasattr(self, "_plugin_manager_widget"):
            self._plugin_manager_widget.apply_theme(spec)

        for key, card in self._theme_cards.items():
            card.set_selected(key == spec.key)

    def _apply_mode_layout(self) -> None:
        mode = self._config.app_mode
        is_mpris = mode == "mpris"
        is_mouse = mode == "mouse"
        is_picture = mode == "picture"

        if is_mouse:
            self._gesture_meters_stack.setCurrentIndex(1)
            self._mode_banner_label.setText("Air-Mouse Mode (Exp.)")
            self._home_mode_banner.setVisible(True)
            self._pill_mode.set_pill("Mouse Mode (Exp.)", "active")
        elif is_picture:
            self._gesture_meters_stack.setCurrentIndex(2)
            self._mode_banner_label.setText("Picture Timer Mode (Exp.)")
            self._home_mode_banner.setVisible(True)
            self._pill_mode.set_pill("Picture Mode (Exp.)", "active")
        else:
            self._gesture_meters_stack.setCurrentIndex(0)
            self._home_mode_banner.setVisible(False)
            self._update_mpris_mode_pill()

        # Circular volume labels & gesture row text
        if self._config.experimental_circular_volume:
            self._vol_sens_row.set_title("Volume Sensitivity (Circular Dial)")
            self._vol_sens_row.set_subtitle(
                "Higher = smaller clockwise/counterclockwise finger circle per volume step"
            )
            self._mpris_vol_up_chip.setText("Point & Circle CW  →  Volume + (Exp.)")
            self._mpris_vol_down_chip.setText("Point & Circle CCW  →  Volume − (Exp.)")
            self._mpris_meter_rows["volume"].set_labels("Index Circle", "Volume CW / CCW")
        else:
            self._vol_sens_row.set_title("Volume Sensitivity (Up / Down)")
            self._vol_sens_row.set_subtitle(
                "Higher = faster continuous stepwise volume response"
            )
            self._mpris_vol_up_chip.setText("Move Up  →  Volume + (Stepwise)")
            self._mpris_vol_down_chip.setText("Move Down  →  Volume − (Stepwise)")
            self._mpris_meter_rows["volume"].set_labels("Up / Down", "Volume Step")

        # Mouse tracking style enables Relative sensitivity vs Absolute margin
        is_abs = self._config.mouse_tracking_mode == "absolute"
        self._mouse_sens_row.setEnabled(not is_abs)
        self._mouse_margin_row.setEnabled(is_abs)

        # Quick status texts on Home multimodal card
        self._home_mouse_state.setText("ENABLED" if is_mouse else "OFF")
        self._home_pic_state.setText(
            f"{self._config.picture_countdown_sec}s TIMER" if is_picture else "OFF"
        )
        if not self._config.experimental_voice_search:
            self._home_voice_state.setText("OFF")
            self._pill_voice.set_pill("Voice: Off", "neutral")
        elif self._service.is_listening:
            self._home_voice_state.setText("LISTENING")
            self._pill_voice.set_pill("Voice: Listening", "voice")
        else:
            stt = "Whisper" if self._config.voice_auto_language else "Ready"
            self._home_voice_state.setText(stt.upper())
            self._pill_voice.set_pill(f"Voice: {stt}", "voice")

        self._metric_cooldown.setText(f"{int(round(self._config.swipe_cooldown_sec * 1000))}ms")
        self._update_picture_path_preview()

    def _update_mpris_mode_pill(self) -> None:
        if self._config.app_mode != "mpris":
            return
        if self._media_status.player_name:
            self._pill_mode.set_pill(f"MPRIS: {self._media_status.player_name}", "ok")
        elif self._service.has_spotify_web_tab:
            self._pill_mode.set_pill("MPRIS: Spotify Web", "ok")
        else:
            self._pill_mode.set_pill("MPRIS: Idle", "neutral")

    # ------------------------------------------------------------------
    # Config <-> Widget Synchronization
    # ------------------------------------------------------------------

    def _sync_widgets_from_config(self) -> None:
        self._updating_ui = True
        try:
            self._service_switch.setChecked(self._config.service_enabled)
            self._preview_frame.setVisible(self._config.show_preview)
            self._preview_vis_btn.setChecked(not self._config.show_preview)
            self._preview_vis_btn.setText(
                "Show Preview" if not self._config.show_preview else "Hide Preview"
            )
            self._show_preview_row.set_active(self._config.show_preview)
            self._home_overlay_switch.setChecked(self._config.show_tracking_overlay)
            self._overlay_row.set_active(self._config.show_tracking_overlay)
            self._mirror_row.set_active(self._config.mirror_video)
            self._fallback_vol_row.set_active(self._config.fallback_system_volume)
            self._require_open_row.set_active(self._config.require_open_for_motion)

            # Resolution & Pixel Format combos
            res_idx = self._find_resolution_index(
                self._config.frame_width, self._config.frame_height
            )
            self._home_res_combo.setCurrentIndex(res_idx)
            self._res_row.set_selected(res_idx)

            fmt_idx = next(
                (i for i, (k, _lbl) in enumerate(self._format_options) if k == self._config.camera_format),
                0,
            )
            self._home_fmt_combo.setCurrentIndex(fmt_idx)
            self._fmt_row.set_selected(fmt_idx)

            # Theme selector
            theme_idx = next(
                (i for i, (k, _lbl) in enumerate(THEME_OPTIONS) if k == self._config.ui_theme),
                0,
            )
            self._theme_row.set_selected(theme_idx)
            for key, card in self._theme_cards.items():
                card.set_selected(key == self._config.ui_theme)

            # Sensitivity sliders
            self._swipe_sens_row.set_value(self._config.swipe_sensitivity * 100.0)
            self._vol_sens_row.set_value(self._config.volume_sensitivity * 100.0)
            self._vol_step_row.set_value(float(self._config.volume_step_percent))
            self._pose_resp_row.set_value(self._config.pose_responsiveness * 100.0)
            self._cooldown_row.set_value(self._config.swipe_cooldown_sec)

            # Voice Assistant controls
            voice_on = self._config.experimental_voice_search
            auto_on = self._config.voice_auto_language
            self._voice_enable_row.set_active(voice_on)
            self._home_voice_switch.setChecked(voice_on)
            self._auto_lang_row.set_active(auto_on)
            self._music_platform_row.setEnabled(voice_on)
            self._search_engine_row.setEnabled(voice_on)
            self._browser_row.setEnabled(voice_on)
            self._auto_lang_row.setEnabled(voice_on)
            self._whisper_model_row.setEnabled(voice_on and auto_on)
            self._lang_row.setEnabled(voice_on and not auto_on)
            self._tab_bridge_row.setEnabled(voice_on)

            plat_idx = next(
                (
                    i
                    for i, (k, _) in enumerate(DEFAULT_MUSIC_PLATFORMS)
                    if k == self._config.voice_default_music_service
                ),
                0,
            )
            self._music_platform_row.set_selected(plat_idx)

            eng_idx = next(
                (
                    i
                    for i, (k, _) in enumerate(SEARCH_ENGINES)
                    if k == self._config.voice_search_engine
                ),
                0,
            )
            self._search_engine_row.set_selected(eng_idx)

            whisper_idx = next(
                (
                    i
                    for i, (s, _) in enumerate(WHISPER_MODELS)
                    if s == self._config.voice_whisper_model
                ),
                0,
            )
            self._whisper_model_row.set_selected(whisper_idx)

            browser_idx = next(
                (
                    i
                    for i, opt in enumerate(self._browsers)
                    if opt.command == self._config.voice_browser
                ),
                0,
            )
            self._browser_row.set_selected(browser_idx)

            lang_idx = next(
                (
                    i
                    for i, (c, _) in enumerate(VOICE_LANGUAGES)
                    if c == self._config.voice_language
                ),
                0,
            )
            self._lang_row.set_selected(lang_idx)

            # Experimental & Mode switches (synced across Home, Mode Tabs, and Settings)
            is_mouse = self._config.app_mode == "mouse"
            is_picture = self._config.app_mode == "picture"
            self._exp_mouse_mode_row.set_active(is_mouse)
            self._mouse_page_enable_row.set_active(is_mouse)
            self._home_mouse_switch.setChecked(is_mouse)

            self._exp_picture_mode_row.set_active(is_picture)
            self._picture_page_enable_row.set_active(is_picture)
            self._home_pic_switch.setChecked(is_picture)

            self._exp_circular_vol_row.set_active(self._config.experimental_circular_volume)
            self._gestures_circular_vol_row.set_active(self._config.experimental_circular_volume)

            # Mouse controls
            mh_idx = next(
                (i for i, (k, _) in enumerate(_MOUSE_PRIMARY_HANDS) if k == self._config.mouse_primary_hand),
                0,
            )
            self._mouse_primary_hand_row.set_selected(mh_idx)
            m_idx = next(
                (
                    i
                    for i, (k, _) in enumerate(_MOUSE_TRACKING_MODES)
                    if k == self._config.mouse_tracking_mode
                ),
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

    @staticmethod
    def _find_resolution_index(width: int, height: int) -> int:
        for idx, (w, h, _lbl) in enumerate(_RESOLUTION_PRESETS):
            if w == width and h == height:
                return idx
        return 0

    def _apply_and_save_config(self) -> None:
        self._config.clamp()
        self._service.update_config(self._config)
        self._sync_plugin_ui_contributions()
        if hasattr(self, "_plugin_manager_widget"):
            self._plugin_manager_widget.refresh()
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

    # ------------------------------------------------------------------
    # Camera Discovery, Periodic Media Status & Process Metrics Polling
    # ------------------------------------------------------------------

    def _refresh_cameras(self, initial: bool = False) -> None:
        self._cameras = list_cameras()
        self._updating_ui = True
        try:
            if not self._cameras:
                self._camera_row.set_items(["No webcam detected"], 0)
                self._camera_row.setEnabled(False)
                self._home_cam_combo.blockSignals(True)
                self._home_cam_combo.clear()
                self._home_cam_combo.addItems(["No webcam detected"])
                self._home_cam_combo.setEnabled(False)
                self._home_cam_combo.blockSignals(False)
                return

            self._camera_row.setEnabled(True)
            self._home_cam_combo.setEnabled(True)
            labels = [c.label for c in self._cameras]
            selected_idx = next(
                (i for i, c in enumerate(self._cameras) if c.path == self._config.camera_device),
                0,
            )
            self._camera_row.set_items(labels, selected_idx)
            self._home_cam_combo.blockSignals(True)
            self._home_cam_combo.clear()
            self._home_cam_combo.addItems(labels)
            self._home_cam_combo.setCurrentIndex(selected_idx)
            self._home_cam_combo.blockSignals(False)

            if not self._config.camera_device or not any(
                c.path == self._config.camera_device for c in self._cameras
            ):
                self._config.camera_device = self._cameras[selected_idx].path
                if not initial:
                    self._apply_and_save_config()
        finally:
            self._updating_ui = False

    def _on_periodic_poll(self) -> None:
        self._update_process_metrics()
        self._schedule_media_poll()

    def _update_process_metrics(self) -> None:
        cpu_pct, mem_mb = self._metrics.sample()
        self._metric_cpu.setText(f"{cpu_pct:.1f}%")
        self._metric_mem.setText(f"{mem_mb} MB" if mem_mb > 0 else "—")

    def _schedule_media_poll(self) -> None:
        if self._media_poll_inflight:
            return
        self._media_poll_inflight = True
        pref = self._config.preferred_player
        fallback_vol = self._config.fallback_system_volume
        threading.Thread(
            target=self._poll_media_bg,
            args=(pref, fallback_vol),
            name="hand-mpris-poll",
            daemon=True,
        ).start()

    def _poll_media_bg(self, preferred_player: str, fallback_system: bool) -> None:
        try:
            players = self._media.list_players()
            status = self._media.get_media_status(preferred_player, fallback_system)
        except Exception:
            players = []
            status = MediaTrackStatus()
        self._signals.media_updated.emit(players, status)

    def _apply_media_poll(self, players: list[PlayerInfo], status: MediaTrackStatus) -> None:
        self._media_poll_inflight = False
        self._players = players
        self._media_status = status
        self._update_voice_subtitles()

        self._media_card.update_status(
            status,
            spotify_web_fallback=self._service.has_spotify_web_tab,
        )
        self._update_mpris_mode_pill()

        # Sync player dropdowns on both Home & Settings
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
                home_labels = ["Auto (Active)"] + [p.short_name for p in players]
                self._home_player_combo.blockSignals(True)
                self._home_player_combo.clear()
                self._home_player_combo.addItems(home_labels)
                self._home_player_combo.setCurrentIndex(selected)
                self._home_player_combo.blockSignals(False)
            finally:
                self._updating_ui = False

    def _trigger_media_btn(self, action: str) -> None:
        def _worker() -> None:
            self._service.trigger_media_action(action)
            time.sleep(0.25)
            self._schedule_media_poll()

        threading.Thread(target=_worker, name="hand-mpris-ui-media", daemon=True).start()

    # ------------------------------------------------------------------
    # User Interaction Handlers
    # ------------------------------------------------------------------

    def _set_theme_key(self, theme_key: str) -> None:
        self._config.ui_theme = theme_key
        self._apply_theme(self._config.ui_theme)
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    def _on_theme_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(THEME_OPTIONS)):
            return
        self._set_theme_key(THEME_OPTIONS[idx][0])

    def _on_theme_card_clicked(self, theme_key: str) -> None:
        if theme_key != self._config.ui_theme:
            self._set_theme_key(theme_key)

    def _on_cycle_theme(self) -> None:
        keys = [k for k, _lbl in THEME_OPTIONS]
        try:
            next_idx = (keys.index(self._config.ui_theme) + 1) % len(keys)
        except ValueError:
            next_idx = 0
        self._set_theme_key(keys[next_idx])

    def _on_service_switch_changed(self, state: bool) -> None:
        if self._updating_ui:
            return
        self._config.service_enabled = state
        self._apply_and_save_config()
        self._service.set_enabled(state)
        if not state:
            self._reset_preview_placeholder()

    def _on_preview_btn_toggled(self, hidden: bool) -> None:
        if self._updating_ui:
            return
        show = not hidden
        self._set_preview_visible(show)

    def _on_preview_switch_toggled(self, show: bool) -> None:
        if self._updating_ui:
            return
        self._set_preview_visible(show)

    def _set_preview_visible(self, show: bool) -> None:
        self._config.show_preview = bool(show)
        self._service.set_preview_enabled(self._config.show_preview)
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    def _on_overlay_toggled(self, show: bool) -> None:
        if self._updating_ui:
            return
        self._config.show_tracking_overlay = bool(show)
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    def _on_camera_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(self._cameras)):
            return
        self._config.camera_device = self._cameras[idx].path
        self._updating_ui = True
        try:
            self._camera_row.set_selected(idx)
            self._home_cam_combo.setCurrentIndex(idx)
        finally:
            self._updating_ui = False
        self._apply_and_save_config()

    def _on_resolution_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(_RESOLUTION_PRESETS)):
            return
        w, h, _lbl = _RESOLUTION_PRESETS[idx]
        self._config.frame_width = w
        self._config.frame_height = h
        self._updating_ui = True
        try:
            self._home_res_combo.setCurrentIndex(idx)
            self._res_row.set_selected(idx)
        finally:
            self._updating_ui = False
        self._apply_and_save_config()

    def _on_camera_format_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(self._format_options)):
            return
        self._config.camera_format = self._format_options[idx][0]
        self._updating_ui = True
        try:
            self._home_fmt_combo.setCurrentIndex(idx)
            self._fmt_row.set_selected(idx)
        finally:
            self._updating_ui = False
        self._apply_and_save_config()

    def _on_player_selected(self, idx: int) -> None:
        if self._updating_ui:
            return
        if idx <= 0 or idx > len(self._players):
            self._config.preferred_player = ""
        else:
            self._config.preferred_player = self._players[idx - 1].bus_name
        self._updating_ui = True
        try:
            self._player_row.set_selected(idx)
            self._home_player_combo.setCurrentIndex(idx)
        finally:
            self._updating_ui = False
        self._apply_and_save_config()
        self._schedule_media_poll()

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

    def _on_mouse_primary_hand_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(_MOUSE_PRIMARY_HANDS)):
            return
        self._config.mouse_primary_hand = _MOUSE_PRIMARY_HANDS[idx][0]
        self._apply_and_save_config()

    def _on_mouse_tracking_mode_selected(self, idx: int) -> None:
        if self._updating_ui or not (0 <= idx < len(_MOUSE_TRACKING_MODES)):
            return
        self._config.mouse_tracking_mode = _MOUSE_TRACKING_MODES[idx][0]
        self._apply_mode_layout()
        self._apply_and_save_config()

    def _on_home_voice_toggled(self, active: bool) -> None:
        if self._updating_ui:
            return
        self._config.experimental_voice_search = bool(active)
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    def _on_circular_vol_toggled(self, active: bool) -> None:
        if self._updating_ui:
            return
        self._config.experimental_circular_volume = bool(active)
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    def _on_mouse_mode_toggled(self, active: bool) -> None:
        if self._updating_ui:
            return
        if active:
            self._config.app_mode = "mouse"
        elif self._config.app_mode == "mouse":
            self._config.app_mode = "mpris"
        self._last_action_text = ""
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    def _on_picture_mode_toggled(self, active: bool) -> None:
        if self._updating_ui:
            return
        if active:
            self._config.app_mode = "picture"
        elif self._config.app_mode == "picture":
            self._config.app_mode = "mpris"
        self._last_action_text = ""
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    def _on_return_to_mpris(self) -> None:
        self._config.app_mode = "mpris"
        self._last_action_text = ""
        self._sync_widgets_from_config()
        self._apply_and_save_config()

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
            if not self._service.is_running:
                self._whisper_model_row.set_subtitle(
                    "Unloaded (service stopped — loads automatically when service starts)"
                )
            else:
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
            f"Resolution: {self._config.frame_width}x{self._config.frame_height}",
            f"Camera Format: {self._config.camera_format}",
            f"Voice Assistant: {'Enabled' if self._config.experimental_voice_search else 'Disabled'}",
            f"Auto-Detect Language (Whisper): {'Enabled (' + self._config.voice_whisper_model + ')' if self._config.voice_auto_language else 'Disabled'}",
            f"Default Play Platform: {self._config.voice_default_music_service}",
            f"Web Search Engine: {self._config.voice_search_engine}",
            f"Circular Index Volume (Exp): {'Enabled' if self._config.experimental_circular_volume else 'Disabled'}",
            f"Mouse Backend: {mouse_msg if ok_mouse else 'Unavailable (' + mouse_msg + ')'}",
            f"Mouse Primary Hand: {self._config.mouse_primary_hand}",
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

        self._config.swipe_sensitivity = self._swipe_sens_row.value() / 100.0
        self._config.volume_sensitivity = self._vol_sens_row.value() / 100.0
        self._config.volume_step_percent = int(round(self._vol_step_row.value()))
        self._config.swipe_cooldown_sec = round(self._cooldown_row.value(), 2)

        if source is self._pic_resp_row:
            self._config.pose_responsiveness = self._pic_resp_row.value() / 100.0
        else:
            self._config.pose_responsiveness = self._pose_resp_row.value() / 100.0

        self._config.mouse_sensitivity = self._mouse_sens_row.value() / 100.0
        self._config.mouse_smoothing = self._mouse_smooth_row.value() / 100.0
        self._config.mouse_pinch_sensitivity = self._mouse_pinch_row.value() / 100.0
        self._config.mouse_active_margin = self._mouse_margin_row.value() / 100.0
        self._config.mouse_drag_enabled = self._mouse_drag_row.is_active()
        self._config.picture_countdown_sec = int(round(self._pic_countdown_row.value()))

        self._sync_widgets_from_config()
        self._apply_and_save_config()

    def _on_reset_defaults(self) -> None:
        defaults = AppConfig()
        defaults.ui_theme = self._config.ui_theme
        defaults.service_enabled = self._config.service_enabled
        defaults.camera_device = self._config.camera_device
        defaults.show_preview = self._config.show_preview
        defaults.show_tracking_overlay = self._config.show_tracking_overlay
        defaults.app_mode = self._config.app_mode
        self._config = defaults.clamp()
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    def _on_reset_mouse_defaults(self) -> None:
        defaults = AppConfig()
        self._config.mouse_primary_hand = defaults.mouse_primary_hand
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
        self._live_pose_badge.setText(f"Pose: {pose_text}")

        cam_label = status.camera_path or "Connected"
        if status.camera_format:
            cam_label = f"{cam_label} ({status.camera_format})"

        if status.state == "Listening":
            self._pill_cam.set_pill(f"Webcam: {cam_label}", "ok")
            self._pill_voice.set_pill("Voice: Listening", "voice")
            self._home_voice_state.setText("LISTENING")
            self._pill_fps.set_pill(f"FPS: {status.fps:.0f}" if status.fps > 0 else "FPS: —", "neutral")
        elif status.state == "Countdown":
            secs = max(1, int(round(status.countdown_sec + 0.49)))
            self._pill_cam.set_pill(f"Webcam: {cam_label}", "ok")
            self._pill_mode.set_pill(f"Snap in {secs}s…", "active")
            self._pill_fps.set_pill(f"FPS: {status.fps:.0f}" if status.fps > 0 else "FPS: —", "neutral")
        elif status.state == "Active":
            self._pill_cam.set_pill(f"Webcam: {cam_label}", "ok")
            self._pill_fps.set_pill(f"FPS: {status.fps:.0f}" if status.fps > 0 else "FPS: —", "neutral")
            if status.app_mode == "mouse" and status.mouse_backend:
                self._mouse_backend_row.set_subtitle(f"Active: {status.mouse_backend}")
            if self._config.experimental_voice_search:
                stt = "Whisper" if self._config.voice_auto_language else "Ready"
                self._pill_voice.set_pill(f"Voice: {stt}", "voice")
                self._home_voice_state.setText(stt.upper())
        elif status.state == "Starting":
            self._pill_cam.set_pill("Webcam: Starting…", "active")
            self._pill_fps.set_pill("FPS: —", "neutral")
        elif status.state == "Error":
            self._pill_cam.set_pill("Webcam: Error", "error")
            self._pill_fps.set_pill("FPS: —", "neutral")
            self._append_action_log(f"Error: {status.error or 'Camera error'}")
            self._updating_ui = True
            self._service_switch.setChecked(False)
            self._updating_ui = False
            self._reset_preview_placeholder()
        else:
            self._pill_cam.set_pill("Webcam: Stopped", "neutral")
            self._pill_fps.set_pill("FPS: —", "neutral")
            self._live_pose_badge.setText("Pose: Idle")
            self._reset_preview_placeholder()

        self._update_gesture_meters(status)

    def _update_gesture_meters(self, status: ServiceStatus) -> None:
        now = time.monotonic()
        recent_key = self._last_gesture_key if (now - self._last_gesture_ts) < 1.8 else ""
        conf = status.hand_confidence if status.running else 0.0
        base_conf = conf if conf > 0.05 else (0.72 if status.running and status.hand_pose != HandPose.NONE else 0.0)

        if status.app_mode == "mouse":
            lbl = (status.pose_label or "").lower()
            for key, row in self._mouse_meter_rows.items():
                if key == "scroll":
                    active = "scroll" in lbl
                elif key == "left_pinch":
                    active = "left" in lbl or recent_key == "left_pinch"
                elif key == "right_pinch":
                    active = "right" in lbl or recent_key == "right_pinch"
                else:
                    active = status.running and bool(lbl) and "idle" not in lbl and "scroll" not in lbl
                lvl = max(0.88, base_conf) if active else (0.18 if status.running else 0.0)
                row.set_activity(lvl, active=active)
            return

        if status.app_mode == "picture":
            counting = status.state == "Countdown"
            self._picture_meter_rows["shutter"].set_activity(
                0.92 if (counting or recent_key == "picture_capture") else (base_conf if status.running else 0.0),
                active=counting,
            )
            self._picture_meter_rows["capture"].set_activity(
                1.0 if recent_key == "picture_capture" else (0.65 if counting else 0.0),
                active=(recent_key == "picture_capture"),
                status_text=f"{status.countdown_sec:.1f}s" if counting else "",
            )
            return

        # MPRIS mode live meters
        pose = status.hand_pose
        for key, row in self._mpris_meter_rows.items():
            fired = key == recent_key
            pose_match = (
                (key == "pause" and pose == HandPose.CLOSED)
                or (key == "play" and pose == HandPose.OPEN)
                or (key == "voice" and (pose == HandPose.ONE_FINGER or status.listening))
                or (key == "close_tab" and pose == HandPose.TWO_FINGERS)
                or (key == "volume" and pose == HandPose.OPEN and status.running)
            )
            if fired:
                row.set_activity(max(0.95, base_conf), active=True)
            elif pose_match and status.running:
                row.set_activity(max(0.65, base_conf), active=(key == "voice" and status.listening))
            else:
                row.set_activity(0.15 if status.running else 0.0, active=False)

    def _on_service_action(self, event: GestureEvent | None, result: ActionResult) -> None:
        self._last_action_text = result.detail
        self._last_action_ts = time.monotonic()
        self._signals.action_updated.emit(event, result)

    def _apply_action_ui(self, event: GestureEvent | None, result: ActionResult) -> None:
        self._append_action_log(result.detail)

        # Highlight matching gesture row
        self._last_gesture_ts = time.monotonic()
        if event is not None:
            g = event.gesture
            if g == GestureType.PAUSE:
                self._last_gesture_key = "pause"
            elif g == GestureType.PLAY:
                self._last_gesture_key = "play"
            elif g == GestureType.NEXT:
                self._last_gesture_key = "next"
            elif g == GestureType.PREVIOUS:
                self._last_gesture_key = "previous"
            elif g in (GestureType.VOLUME_UP, GestureType.VOLUME_DOWN):
                self._last_gesture_key = "volume"
            elif g in (GestureType.VOICE_START, GestureType.VOICE_STOP):
                self._last_gesture_key = "voice"
            elif g == GestureType.VOICE_CLOSE_TAB:
                self._last_gesture_key = "close_tab"
        elif result.action == "picture_capture":
            self._last_gesture_key = "picture_capture"
            self._update_picture_path_preview()
        elif "left" in result.action.lower():
            self._last_gesture_key = "left_pinch"
        elif "right" in result.action.lower():
            self._last_gesture_key = "right_pinch"

        # Immediately update Circular Volume Gauge if this action changed volume
        if result.volume_level is not None:
            self._media_card.update_volume_only(result.volume_level, result.volume_backend)

        # Immediately update Last Voice Phrase box for voice actions
        if result.action in ("voice_search", "voice_start", "voice_stop"):
            self._last_voice_phrase = result.detail
            self._home_phrase_lbl.setText(result.detail)
            self._home_phrase_lbl.setToolTip(result.detail)

        # Trigger quick media refresh after playback actions
        if result.action.lower() in ("play", "pause", "next", "previous"):
            QTimer.singleShot(300, self._schedule_media_poll)

    def _append_action_log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self._action_log_lines.append(f"{stamp} - {message}")
        self._action_log.setPlainText("\n".join(self._action_log_lines))
        self._action_log.moveCursor(QTextCursor.MoveOperation.End)
        sb = self._action_log.verticalScrollBar()
        sb.setValue(sb.maximum())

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
            show_overlay=self._config.show_tracking_overlay,
            plugin_manager=self._service.plugin_manager,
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
        with self._frame_lock:
            self._pending_rgb = None
            self._frame_scheduled = False
        self._preview_label.setPixmap(QPixmap())
        QPixmapCache.clear()
        self._preview_label.setText(
            "Enable the Service switch in the top bar to start live hand tracking"
        )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self._poll_timer.stop()
        if hasattr(self, "_plugin_manager_widget"):
            self._plugin_manager_widget.cleanup()
        self._service.shutdown()
        try:
            self._config.save(self._config_path)
        except OSError:
            pass
        self._media.close()
        event.accept()
