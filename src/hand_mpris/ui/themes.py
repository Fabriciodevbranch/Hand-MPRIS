"""Theme definitions and Qt QSS generator for Hand MPRIS v1.0.0.

Provides 4 cohesive switchable themes:
  - lavender : Cozy Lavender (Default)
  - pink     : Soft Pink & White
  - blue     : Cozy Blue
  - dark     : Twilight Dark
"""

from __future__ import annotations

from dataclasses import dataclass

THEME_OPTIONS: tuple[tuple[str, str], ...] = (
    ("lavender", "Lavender (Default)"),
    ("pink", "Soft Pink & White"),
    ("blue", "Cozy Blue"),
    ("dark", "Twilight Dark"),
)


@dataclass(frozen=True)
class ThemeSpec:
    key: str
    label: str
    is_dark: bool
    window_bg: str
    header_bg: str
    header_border: str
    card_bg: str
    card_border: str
    divider: str
    hero_start: str
    hero_end: str
    hero_border: str
    chip_bg: str
    chip_border: str
    text_primary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    accent_fg: str
    badge_bg: str
    badge_fg: str
    btn_bg: str
    btn_hover: str
    btn_border: str
    btn_fg: str
    banner_bg: str
    banner_border: str
    banner_fg: str
    legend_bg: str
    legend_border: str
    legend_fg: str
    switch_off: str
    switch_on: str
    switch_knob: str
    slider_trough: str
    input_bg: str
    input_border: str
    preview_bg: str
    preview_border: str
    preview_placeholder: str
    status_stopped_bg: str
    status_stopped_fg: str
    status_starting_bg: str
    status_starting_fg: str
    status_listening_bg: str
    status_countdown_bg: str
    status_error_bg: str
    status_error_fg: str
    # OpenCV BGR overlay accent tones matching this theme
    overlay_skeleton_bgr: tuple[int, int, int]
    overlay_joint_bgr: tuple[int, int, int]
    overlay_trail_bgr: tuple[int, int, int]
    overlay_badge_bgr: tuple[int, int, int]


THEMES: dict[str, ThemeSpec] = {
    "lavender": ThemeSpec(
        key="lavender",
        label="Lavender (Default)",
        is_dark=False,
        window_bg="#F4EFFB",
        header_bg="#EAE0FA",
        header_border="#D4C4F0",
        card_bg="#FFFFFF",
        card_border="#DFD3F6",
        divider="#EFE8FA",
        hero_start="#EFE7FC",
        hero_end="#E4D7FA",
        hero_border="#CDBAEF",
        chip_bg="#FAF7FF",
        chip_border="#D8C9F2",
        text_primary="#281E3B",
        text_muted="#6B5891",
        accent="#7E57C2",
        accent_hover="#6E4BB8",
        accent_soft="#EFE7FC",
        accent_fg="#FFFFFF",
        badge_bg="#EFE7FC",
        badge_fg="#53348E",
        btn_bg="#EAE0FA",
        btn_hover="#DFD0F8",
        btn_border="#CEBBEF",
        btn_fg="#4D3087",
        banner_bg="#E2D3FA",
        banner_border="#BFA6EB",
        banner_fg="#4D2E8A",
        legend_bg="#F2EBFC",
        legend_border="#DDD0F5",
        legend_fg="#3A2A59",
        switch_off="#D6C9EE",
        switch_on="#7E57C2",
        switch_knob="#FFFFFF",
        slider_trough="#E3D8F7",
        input_bg="#FBF9FF",
        input_border="#D4C4F0",
        preview_bg="#241B35",
        preview_border="#C8B4EC",
        preview_placeholder="#D6C7F5",
        status_stopped_bg="#E7DFF5",
        status_stopped_fg="#5E4E7D",
        status_starting_bg="#D8C7F7",
        status_starting_fg="#3D246C",
        status_listening_bg="#B83280",
        status_countdown_bg="#9C36B5",
        status_error_bg="#F6D2DC",
        status_error_fg="#8C1D40",
        overlay_skeleton_bgr=(232, 185, 206),
        overlay_joint_bgr=(205, 115, 155),
        overlay_trail_bgr=(238, 165, 200),
        overlay_badge_bgr=(88, 40, 65),
    ),
    "pink": ThemeSpec(
        key="pink",
        label="Soft Pink & White",
        is_dark=False,
        window_bg="#FDF2F6",
        header_bg="#F9E3EC",
        header_border="#F0C6D8",
        card_bg="#FFFFFF",
        card_border="#F4D3E1",
        divider="#FAE8F0",
        hero_start="#FBEAF1",
        hero_end="#F6DCE8",
        hero_border="#EAB9CE",
        chip_bg="#FFF9FB",
        chip_border="#F2C8DA",
        text_primary="#351C29",
        text_muted="#85526B",
        accent="#D84A8B",
        accent_hover="#C23577",
        accent_soft="#FCE8F1",
        accent_fg="#FFFFFF",
        badge_bg="#FCE8F1",
        badge_fg="#A62A64",
        btn_bg="#F8DFEA",
        btn_hover="#F3CCE0",
        btn_border="#EAB8CE",
        btn_fg="#99265C",
        banner_bg="#F7D6E6",
        banner_border="#E6A9C5",
        banner_fg="#8C1F52",
        legend_bg="#FDF0F6",
        legend_border="#F2CCE0",
        legend_fg="#4E253A",
        switch_off="#ECC7D8",
        switch_on="#D84A8B",
        switch_knob="#FFFFFF",
        slider_trough="#F6D7E5",
        input_bg="#FFFBFC",
        input_border="#EFC2D6",
        preview_bg="#311A26",
        preview_border="#EAB5CD",
        preview_placeholder="#F8D2E3",
        status_stopped_bg="#F5DFE9",
        status_stopped_fg="#7D4A63",
        status_starting_bg="#F6C9DE",
        status_starting_fg="#6E1E44",
        status_listening_bg="#C2185B",
        status_countdown_bg="#AD2E78",
        status_error_bg="#FAD2D6",
        status_error_fg="#9B1C2E",
        overlay_skeleton_bgr=(218, 185, 245),
        overlay_joint_bgr=(165, 105, 232),
        overlay_trail_bgr=(205, 160, 248),
        overlay_badge_bgr=(64, 34, 92),
    ),
    "blue": ThemeSpec(
        key="blue",
        label="Cozy Blue",
        is_dark=False,
        window_bg="#EEF4FC",
        header_bg="#DFEBFA",
        header_border="#BDD5F2",
        card_bg="#FFFFFF",
        card_border="#CFE0F5",
        divider="#E7F0FA",
        hero_start="#E4EEFB",
        hero_end="#D5E5FA",
        hero_border="#B3CEF2",
        chip_bg="#F8FBFF",
        chip_border="#C7DBF4",
        text_primary="#1B2840",
        text_muted="#4F688F",
        accent="#3B82F6",
        accent_hover="#2563EB",
        accent_soft="#E6F0FE",
        accent_fg="#FFFFFF",
        badge_bg="#E6F0FE",
        badge_fg="#1D4ED8",
        btn_bg="#DCEAFB",
        btn_hover="#CBE0F9",
        btn_border="#B5D0F3",
        btn_fg="#1E40AF",
        banner_bg="#D6E6FC",
        banner_border="#9CC1F5",
        banner_fg="#1E3A8A",
        legend_bg="#EDF4FD",
        legend_border="#C8DDF6",
        legend_fg="#23385C",
        switch_off="#C0D5F0",
        switch_on="#3B82F6",
        switch_knob="#FFFFFF",
        slider_trough="#D4E4F8",
        input_bg="#FAFCFF",
        input_border="#BDD5F2",
        preview_bg="#162236",
        preview_border="#A6C4EE",
        preview_placeholder="#C5DCFA",
        status_stopped_bg="#DCE7F5",
        status_stopped_fg="#4A6285",
        status_starting_bg="#C4DCFA",
        status_starting_fg="#1E3A8A",
        status_listening_bg="#0EA5E9",
        status_countdown_bg="#2563EB",
        status_error_bg="#FAD4DC",
        status_error_fg="#9B1C34",
        overlay_skeleton_bgr=(245, 208, 175),
        overlay_joint_bgr=(238, 155, 88),
        overlay_trail_bgr=(248, 196, 145),
        overlay_badge_bgr=(82, 46, 26),
    ),
    "dark": ThemeSpec(
        key="dark",
        label="Twilight Dark",
        is_dark=True,
        window_bg="#14111F",
        header_bg="#1A1628",
        header_border="#2E2746",
        card_bg="#1F1B2E",
        card_border="#322B4B",
        divider="#2B2442",
        hero_start="#27213B",
        hero_end="#1F1A31",
        hero_border="#403563",
        chip_bg="#171424",
        chip_border="#342C4E",
        text_primary="#F2EEFA",
        text_muted="#A99BC4",
        accent="#A685E6",
        accent_hover="#B99CF0",
        accent_soft="#2D2547",
        accent_fg="#14111F",
        badge_bg="#2D2547",
        badge_fg="#D9C8FA",
        btn_bg="#2B2442",
        btn_hover="#372E54",
        btn_border="#473C6B",
        btn_fg="#E4D9FA",
        banner_bg="#31274E",
        banner_border="#554482",
        banner_fg="#E5D9FF",
        legend_bg="#251F38",
        legend_border="#3B3259",
        legend_fg="#DDD3F2",
        switch_off="#3A3254",
        switch_on="#9B77E2",
        switch_knob="#FFFFFF",
        slider_trough="#342C4F",
        input_bg="#171424",
        input_border="#423866",
        preview_bg="#0E0B16",
        preview_border="#493D70",
        preview_placeholder="#9D8EC0",
        status_stopped_bg="#2B2540",
        status_stopped_fg="#B3A5CE",
        status_starting_bg="#3A2F5C",
        status_starting_fg="#DECFFE",
        status_listening_bg="#C93B8B",
        status_countdown_bg="#A845C9",
        status_error_bg="#4D1F30",
        status_error_fg="#FFB3C6",
        overlay_skeleton_bgr=(232, 185, 206),
        overlay_joint_bgr=(215, 130, 175),
        overlay_trail_bgr=(240, 175, 210),
        overlay_badge_bgr=(72, 34, 56),
    ),
}


def get_theme(key: str) -> ThemeSpec:
    """Return a ThemeSpec by key, defaulting safely to 'lavender'."""
    return THEMES.get((key or "").strip().lower(), THEMES["lavender"])


def build_stylesheet(theme_key: str) -> str:
    """Generate the complete Qt QSS stylesheet for the chosen theme."""
    t = get_theme(theme_key)
    return f"""
QMainWindow, QDialog {{
    background-color: {t.window_bg};
    color: {t.text_primary};
    font-family: "Inter", "Segoe UI", "Ubuntu", "Cantarell", sans-serif;
    font-size: 13px;
}}

QWidget {{
    color: {t.text_primary};
}}

/* Top Header Bar */
QFrame#headerBar {{
    background-color: {t.header_bg};
    border-bottom: 1px solid {t.header_border};
}}

QLabel#headerTitle {{
    font-size: 15px;
    font-weight: 800;
    color: {t.text_primary};
}}

QLabel#headerSubtitle {{
    font-size: 11px;
    font-weight: 500;
    color: {t.text_muted};
}}

QToolButton#headerIconBtn, QPushButton#headerIconBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 5px 9px;
    color: {t.text_primary};
    font-weight: 600;
    font-size: 13px;
}}

QToolButton#headerIconBtn:hover, QPushButton#headerIconBtn:hover {{
    background-color: {t.btn_bg};
    border-color: {t.btn_border};
}}

QToolButton#headerIconBtn:checked, QPushButton#headerIconBtn:checked {{
    background-color: {t.btn_bg};
    border-color: {t.accent};
    color: {t.btn_fg};
}}

/* Status Pill */
QLabel#statusPill {{
    border-radius: 12px;
    padding: 4px 12px;
    font-weight: 700;
    font-size: 12px;
}}

QLabel#statusPill[state="stopped"] {{
    background-color: {t.status_stopped_bg};
    color: {t.status_stopped_fg};
}}

QLabel#statusPill[state="starting"] {{
    background-color: {t.status_starting_bg};
    color: {t.status_starting_fg};
}}

QLabel#statusPill[state="active"] {{
    background-color: {t.accent};
    color: {t.accent_fg};
}}

QLabel#statusPill[state="listening"] {{
    background-color: {t.status_listening_bg};
    color: #FFFFFF;
}}

QLabel#statusPill[state="countdown"] {{
    background-color: {t.status_countdown_bg};
    color: #FFFFFF;
}}

QLabel#statusPill[state="error"] {{
    background-color: {t.status_error_bg};
    color: {t.status_error_fg};
}}

/* Scroll Area */
QScrollArea#mainScroll {{
    background: transparent;
    border: none;
}}

QWidget#scrollContent {{
    background: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 2px 4px 2px;
}}

QScrollBar::handle:vertical {{
    background: {t.card_border};
    border-radius: 4px;
    min-height: 28px;
}}

QScrollBar::handle:vertical:hover {{
    background: {t.accent};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0px;
}}

/* Hero Service Card */
QFrame#heroCard {{
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 {t.hero_start}, stop:1 {t.hero_end}
    );
    border: 1px solid {t.hero_border};
    border-radius: 16px;
}}

QLabel#heroHeading {{
    font-size: 17px;
    font-weight: 800;
    color: {t.text_primary};
}}

QLabel#heroSubtitle {{
    font-size: 12px;
    color: {t.text_muted};
}}

/* Experimental Mode Banner inside Hero Card */
QFrame#modeBanner {{
    background-color: {t.banner_bg};
    border: 1px solid {t.banner_border};
    border-radius: 11px;
}}

QLabel#modeBannerLabel {{
    font-size: 12px;
    font-weight: 700;
    color: {t.banner_fg};
}}

/* Telemetry Chips */
QFrame#telemetryChip {{
    background-color: {t.chip_bg};
    border: 1px solid {t.chip_border};
    border-radius: 12px;
}}

QLabel#telemetryLabel {{
    font-size: 10px;
    font-weight: 700;
    color: {t.text_muted};
    letter-spacing: 0.5px;
}}

QLabel#telemetryValue {{
    font-size: 13px;
    font-weight: 700;
    color: {t.text_primary};
}}

/* Preview Frame */
QFrame#previewFrame {{
    background-color: {t.preview_bg};
    border: 2px solid {t.preview_border};
    border-radius: 14px;
}}

QLabel#previewPlaceholder {{
    color: {t.preview_placeholder};
    font-weight: 600;
    font-size: 13px;
    padding: 16px;
}}

/* Section Headers & Cards */
QLabel#sectionTitle {{
    font-size: 14px;
    font-weight: 800;
    color: {t.text_primary};
}}

QLabel#sectionDescription {{
    font-size: 12px;
    color: {t.text_muted};
}}

QFrame#prefCard, QFrame#legendCard {{
    background-color: {t.card_bg};
    border: 1px solid {t.card_border};
    border-radius: 14px;
}}

QFrame#rowDivider {{
    background-color: {t.divider};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

QLabel#rowTitle {{
    font-size: 13px;
    font-weight: 600;
    color: {t.text_primary};
}}

QLabel#rowSubtitle {{
    font-size: 11px;
    color: {t.text_muted};
}}

QLabel#rowTitle:disabled, QLabel#rowSubtitle:disabled {{
    color: {t.text_muted};
}}

/* Pill Buttons */
QPushButton#pillBtn {{
    background-color: {t.btn_bg};
    color: {t.btn_fg};
    border: 1px solid {t.btn_border};
    border-radius: 14px;
    padding: 5px 13px;
    font-weight: 600;
    font-size: 12px;
}}

QPushButton#pillBtn:hover {{
    background-color: {t.btn_hover};
    border-color: {t.accent};
}}

QPushButton#pillBtn:disabled {{
    opacity: 0.5;
}}

QPushButton#primaryBtn {{
    background-color: {t.accent};
    color: {t.accent_fg};
    border: 1px solid {t.accent};
    border-radius: 12px;
    padding: 7px 16px;
    font-weight: 700;
    font-size: 12px;
}}

QPushButton#primaryBtn:hover {{
    background-color: {t.accent_hover};
}}

QPushButton#smallIconBtn {{
    background-color: {t.btn_bg};
    color: {t.btn_fg};
    border: 1px solid {t.btn_border};
    border-radius: 8px;
    padding: 4px 8px;
    font-weight: 700;
    font-size: 13px;
}}

QPushButton#smallIconBtn:hover {{
    background-color: {t.btn_hover};
    border-color: {t.accent};
}}

/* ComboBox & LineEdit */
QComboBox {{
    background-color: {t.input_bg};
    color: {t.text_primary};
    border: 1px solid {t.input_border};
    border-radius: 9px;
    padding: 5px 28px 5px 10px;
    min-width: 155px;
    font-size: 12px;
    font-weight: 600;
}}

QComboBox:hover {{
    border-color: {t.accent};
}}

QComboBox:disabled {{
    color: {t.text_muted};
    border-color: {t.divider};
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox::down-arrow {{
    width: 10px;
    height: 10px;
}}

QComboBox QAbstractItemView {{
    background-color: {t.card_bg};
    color: {t.text_primary};
    border: 1px solid {t.card_border};
    border-radius: 8px;
    selection-background-color: {t.accent_soft};
    selection-color: {t.text_primary};
    padding: 4px;
    outline: none;
}}

QLineEdit {{
    background-color: {t.input_bg};
    color: {t.text_primary};
    border: 1px solid {t.input_border};
    border-radius: 9px;
    padding: 6px 10px;
    min-width: 150px;
    font-size: 12px;
    font-weight: 600;
}}

QLineEdit:focus {{
    border: 1.5px solid {t.accent};
}}

/* Sliders & Value Badges */
QSlider::groove:horizontal {{
    background: {t.slider_trough};
    height: 6px;
    border-radius: 3px;
}}

QSlider::sub-page:horizontal {{
    background: {t.accent};
    height: 6px;
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    background: {t.accent_hover};
    border: 2px solid #FFFFFF;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}}

QSlider::handle:horizontal:hover {{
    background: {t.accent};
}}

QLabel#valueBadge {{
    background-color: {t.badge_bg};
    color: {t.badge_fg};
    border-radius: 8px;
    padding: 3px 8px;
    font-weight: 700;
    font-size: 12px;
    min-width: 44px;
}}

/* Gesture Legend Chips */
QLabel#legendChip {{
    background-color: {t.legend_bg};
    border: 1px solid {t.legend_border};
    border-radius: 10px;
    padding: 7px 10px;
    font-size: 12px;
    font-weight: 500;
    color: {t.legend_fg};
}}

/* About Dialog Tabs & Debug Box */
QTabWidget::pane {{
    border: 1px solid {t.card_border};
    background-color: {t.card_bg};
    border-radius: 12px;
    top: -1px;
}}

QTabBar::tab {{
    background-color: {t.btn_bg};
    color: {t.text_muted};
    border: 1px solid {t.card_border};
    border-bottom: none;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
    padding: 7px 16px;
    margin-right: 4px;
    font-weight: 600;
}}

QTabBar::tab:selected {{
    background-color: {t.card_bg};
    color: {t.text_primary};
    border-color: {t.accent};
}}

QPlainTextEdit#debugBox {{
    background-color: {t.input_bg};
    color: {t.text_primary};
    border: 1px solid {t.card_border};
    border-radius: 10px;
    font-family: "JetBrains Mono", "Consolas", monospace;
    font-size: 11px;
    padding: 8px;
}}

QLabel#osBadge {{
    background-color: {t.accent_soft};
    color: {t.badge_fg};
    border: 1px solid {t.hero_border};
    border-radius: 10px;
    padding: 6px 12px;
    font-weight: 700;
    font-size: 12px;
}}
"""
