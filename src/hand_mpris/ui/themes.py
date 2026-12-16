"""Theme definitions and Qt QSS generator for Hand MPRIS.

Provides 5 cohesive switchable themes:
  - lavender : Lavender (Default)
  - pink     : Soft Pink & White
  - blue     : Cozy Blue
  - olive    : Olive & Soft Purple
  - dark     : Twilight Dark
"""

from __future__ import annotations

from dataclasses import dataclass

THEME_OPTIONS: tuple[tuple[str, str], ...] = (
    ("lavender", "Lavender (Default)"),
    ("pink", "Soft Pink & White"),
    ("blue", "Cozy Blue"),
    ("olive", "Olive & Soft Purple"),
    ("dark", "Twilight Dark"),
)


@dataclass(frozen=True)
class ThemeSpec:
    key: str
    label: str
    description: str
    is_dark: bool
    window_bg: str
    header_bg: str
    header_border: str
    sidebar_bg: str
    sidebar_border: str
    nav_hover_bg: str
    nav_active_bg: str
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
    accent_alt: str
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
    log_bg: str
    log_border: str
    log_fg: str
    gauge_track: str
    pill_ok_bg: str
    pill_ok_fg: str
    pill_ok_border: str
    pill_voice_bg: str
    pill_voice_fg: str
    pill_voice_border: str
    pill_neutral_bg: str
    pill_neutral_fg: str
    pill_neutral_border: str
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
        description="Cozy pastel lavender workspace with violet accents",
        is_dark=False,
        window_bg="#F3EEFA",
        header_bg="#EAE1F8",
        header_border="#D4C4F0",
        sidebar_bg="#ECE4F8",
        sidebar_border="#D7C8F1",
        nav_hover_bg="#E2D5F7",
        nav_active_bg="#DAC8F7",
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
        accent_alt="#A78BFA",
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
        log_bg="#F7F3FD",
        log_border="#DDD1F5",
        log_fg="#3E2E61",
        gauge_track="#E6DCF7",
        pill_ok_bg="#E3F5EC",
        pill_ok_fg="#1B6B46",
        pill_ok_border="#B5E3CC",
        pill_voice_bg="#EFE4FB",
        pill_voice_fg="#6332A8",
        pill_voice_border="#D4BDF4",
        pill_neutral_bg="#F5F0FC",
        pill_neutral_fg="#5D4B82",
        pill_neutral_border="#D9C9F2",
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
        description="Warm blush rose surfaces with crisp white cards",
        is_dark=False,
        window_bg="#FDF2F6",
        header_bg="#F9E3EC",
        header_border="#F0C6D8",
        sidebar_bg="#FAE7EF",
        sidebar_border="#F1CADB",
        nav_hover_bg="#F5D7E5",
        nav_active_bg="#F2C8DC",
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
        accent_alt="#F472B6",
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
        log_bg="#FEF7FA",
        log_border="#F3D1E0",
        log_fg="#592840",
        gauge_track="#F7DCE9",
        pill_ok_bg="#E4F5EC",
        pill_ok_fg="#1D6A46",
        pill_ok_border="#B7E2CB",
        pill_voice_bg="#FDE6F1",
        pill_voice_fg="#A62463",
        pill_voice_border="#F2BDD6",
        pill_neutral_bg="#FCF1F6",
        pill_neutral_fg="#7D4A63",
        pill_neutral_border="#F0C7D9",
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
        description="Calm sky-blue workspace with clear ocean accents",
        is_dark=False,
        window_bg="#EEF4FC",
        header_bg="#DFEBFA",
        header_border="#BDD5F2",
        sidebar_bg="#E3EEFC",
        sidebar_border="#C1D7F3",
        nav_hover_bg="#D4E5FA",
        nav_active_bg="#C6DCF9",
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
        accent_alt="#38BDF8",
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
        log_bg="#F4F8FE",
        log_border="#CADDF5",
        log_fg="#223A61",
        gauge_track="#D8E7FA",
        pill_ok_bg="#E2F5ED",
        pill_ok_fg="#186A48",
        pill_ok_border="#B2E2CD",
        pill_voice_bg="#E5EEFE",
        pill_voice_fg="#1E40AF",
        pill_voice_border="#B7D0F9",
        pill_neutral_bg="#EDF4FD",
        pill_neutral_fg="#496187",
        pill_neutral_border="#C4D9F4",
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
    "olive": ThemeSpec(
        key="olive",
        label="Olive & Soft Purple",
        description="Earthy botanical olive surfaces paired with soft lavender-purple highlights",
        is_dark=False,
        window_bg="#EFF2E7",
        header_bg="#E2E8D6",
        header_border="#C4CEB2",
        sidebar_bg="#E6ECD9",
        sidebar_border="#C8D2B7",
        nav_hover_bg="#DAE2CB",
        nav_active_bg="#E8DFF7",
        card_bg="#FAFBF7",
        card_border="#CFD7BF",
        divider="#E6ECD9",
        hero_start="#E8EDDC",
        hero_end="#ECE5F7",
        hero_border="#C6CEB8",
        chip_bg="#F5F7EF",
        chip_border="#CDD6BC",
        text_primary="#252C1E",
        text_muted="#5D6750",
        accent="#8B6CC4",
        accent_hover="#7757B2",
        accent_alt="#769354",
        accent_soft="#EFE8FB",
        accent_fg="#FFFFFF",
        badge_bg="#EFE8FB",
        badge_fg="#56398C",
        btn_bg="#E4E9D7",
        btn_hover="#EBE3F8",
        btn_border="#C4CEB2",
        btn_fg="#4B357A",
        banner_bg="#EAE1F8",
        banner_border="#C5B3E6",
        banner_fg="#4B317D",
        legend_bg="#F2F5EA",
        legend_border="#D1DAC0",
        legend_fg="#313B27",
        switch_off="#C5CEB4",
        switch_on="#8B6CC4",
        switch_knob="#FFFFFF",
        slider_trough="#D7DFC7",
        input_bg="#FCFDF9",
        input_border="#C6D0B4",
        preview_bg="#1F241B",
        preview_border="#B39CD9",
        preview_placeholder="#DDD2F5",
        log_bg="#F4F6EE",
        log_border="#CFD7C0",
        log_fg="#363F2C",
        gauge_track="#DCE3CD",
        pill_ok_bg="#E4EFD9",
        pill_ok_fg="#3C5E22",
        pill_ok_border="#BDCEAA",
        pill_voice_bg="#EEE6FA",
        pill_voice_fg="#5C3B96",
        pill_voice_border="#CFC0EB",
        pill_neutral_bg="#EDF1E4",
        pill_neutral_fg="#56604A",
        pill_neutral_border="#C9D2B8",
        status_stopped_bg="#E2E8D6",
        status_stopped_fg="#56604A",
        status_starting_bg="#E5D9F8",
        status_starting_fg="#4C2F82",
        status_listening_bg="#8B6CC4",
        status_countdown_bg="#6C874C",
        status_error_bg="#F6D5DC",
        status_error_fg="#8E223D",
        overlay_skeleton_bgr=(224, 186, 206),
        overlay_joint_bgr=(140, 178, 134),
        overlay_trail_bgr=(215, 168, 198),
        overlay_badge_bgr=(50, 58, 42),
    ),
    "dark": ThemeSpec(
        key="dark",
        label="Twilight Dark",
        description="Deep midnight slate dashboard with luminous violet & cyan accents",
        is_dark=True,
        window_bg="#10131F",
        header_bg="#151929",
        header_border="#262D45",
        sidebar_bg="#141827",
        sidebar_border="#252C44",
        nav_hover_bg="#1E253B",
        nav_active_bg="#232B45",
        card_bg="#181E2F",
        card_border="#28314B",
        divider="#242C44",
        hero_start="#1E253B",
        hero_end="#171C2D",
        hero_border="#323D5E",
        chip_bg="#131826",
        chip_border="#2B3452",
        text_primary="#EEF2FF",
        text_muted="#94A0C2",
        accent="#9D7BF2",
        accent_hover="#B194F8",
        accent_alt="#38BDF8",
        accent_soft="#262B47",
        accent_fg="#0E1220",
        badge_bg="#252B46",
        badge_fg="#D8CCFF",
        btn_bg="#212840",
        btn_hover="#2B3454",
        btn_border="#384369",
        btn_fg="#E2E8FF",
        banner_bg="#252B4A",
        banner_border="#49568A",
        banner_fg="#E2D9FF",
        legend_bg="#1D2338",
        legend_border="#2E3856",
        legend_fg="#D9E1FA",
        switch_off="#313A58",
        switch_on="#38BDF8",
        switch_knob="#FFFFFF",
        slider_trough="#2C3552",
        input_bg="#131826",
        input_border="#323D5E",
        preview_bg="#0B0E17",
        preview_border="#354063",
        preview_placeholder="#96A3C7",
        log_bg="#111624",
        log_border="#27304A",
        log_fg="#C8D4F5",
        gauge_track="#262F4A",
        pill_ok_bg="#132D2B",
        pill_ok_fg="#5CE0B8",
        pill_ok_border="#1F4D47",
        pill_voice_bg="#271E42",
        pill_voice_fg="#C4A6FF",
        pill_voice_border="#42316E",
        pill_neutral_bg="#1B2135",
        pill_neutral_fg="#AAB7DB",
        pill_neutral_border="#2D3654",
        status_stopped_bg="#232A42",
        status_stopped_fg="#9EAAC9",
        status_starting_bg="#2B2F54",
        status_starting_fg="#D3CCFF",
        status_listening_bg="#8B5CF6",
        status_countdown_bg="#0EA5E9",
        status_error_bg="#471D2D",
        status_error_fg="#FFB0C4",
        overlay_skeleton_bgr=(248, 206, 118),
        overlay_joint_bgr=(245, 168, 86),
        overlay_trail_bgr=(238, 175, 198),
        overlay_badge_bgr=(36, 26, 20),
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

QLabel#headerVersion {{
    font-size: 11px;
    font-weight: 600;
    color: {t.text_muted};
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

/* Left Sidebar Navigation Rail */
QFrame#sidebarRail {{
    background-color: {t.sidebar_bg};
    border-right: 1px solid {t.sidebar_border};
}}

QPushButton#navBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    border-left: 3px solid transparent;
    border-radius: 10px;
    padding: 8px 4px;
    color: {t.text_muted};
    font-size: 11px;
    font-weight: 600;
    text-align: center;
}}

QPushButton#navBtn:hover {{
    background-color: {t.nav_hover_bg};
    color: {t.text_primary};
}}

QPushButton#navBtn[active="true"] {{
    background-color: {t.nav_active_bg};
    border-left: 3px solid {t.accent_alt};
    color: {t.text_primary};
    font-weight: 700;
}}

/* Top Bar Status Pills */
QLabel#topPill {{
    border-radius: 11px;
    padding: 4px 10px;
    font-weight: 600;
    font-size: 11px;
    border: 1px solid {t.pill_neutral_border};
    background-color: {t.pill_neutral_bg};
    color: {t.pill_neutral_fg};
}}

QLabel#topPill[tone="ok"] {{
    background-color: {t.pill_ok_bg};
    color: {t.pill_ok_fg};
    border-color: {t.pill_ok_border};
}}

QLabel#topPill[tone="voice"] {{
    background-color: {t.pill_voice_bg};
    color: {t.pill_voice_fg};
    border-color: {t.pill_voice_border};
}}

QLabel#topPill[tone="active"] {{
    background-color: {t.accent_soft};
    color: {t.badge_fg};
    border-color: {t.accent};
}}

QLabel#topPill[tone="error"] {{
    background-color: {t.status_error_bg};
    color: {t.status_error_fg};
    border-color: {t.status_error_fg};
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

/* Dashboard Cards */
QFrame#dashCard {{
    background-color: {t.card_bg};
    border: 1px solid {t.card_border};
    border-radius: 14px;
}}

QLabel#cardTitle {{
    font-size: 14px;
    font-weight: 700;
    color: {t.text_primary};
}}

QLabel#cardSubtle {{
    font-size: 11px;
    font-weight: 600;
    color: {t.text_muted};
}}

QLabel#metricValue {{
    font-size: 15px;
    font-weight: 800;
    color: {t.text_primary};
}}

QLabel#metricLabel {{
    font-size: 11px;
    font-weight: 600;
    color: {t.text_muted};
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

/* Experimental Mode Banner */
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
    border: 1px solid {t.preview_border};
    border-radius: 12px;
}}

QLabel#previewPlaceholder {{
    color: {t.preview_placeholder};
    font-weight: 600;
    font-size: 13px;
    padding: 16px;
}}

/* Action Log & Phrase Box */
QPlainTextEdit#actionLogBox {{
    background-color: {t.log_bg};
    color: {t.log_fg};
    border: 1px solid {t.log_border};
    border-radius: 9px;
    font-family: "JetBrains Mono", "Consolas", "Fira Code", monospace;
    font-size: 11px;
    padding: 6px 8px;
}}

QLabel#phraseBox {{
    background-color: {t.log_bg};
    color: {t.log_fg};
    border: 1px solid {t.log_border};
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 11px;
    font-weight: 600;
}}

/* Media Status Card Controls */
QLabel#albumArtBox {{
    background-color: {t.chip_bg};
    border: 1px solid {t.chip_border};
    border-radius: 10px;
    color: {t.accent};
    font-size: 26px;
    font-weight: 700;
}}

QLabel#mediaTitle {{
    font-size: 15px;
    font-weight: 800;
    color: {t.text_primary};
}}

QLabel#mediaArtist {{
    font-size: 12px;
    font-weight: 500;
    color: {t.text_muted};
}}

QPushButton#mediaCtrlBtn {{
    background-color: {t.btn_bg};
    color: {t.btn_fg};
    border: 1px solid {t.btn_border};
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 13px;
    font-weight: 700;
    min-width: 30px;
    min-height: 28px;
}}

QPushButton#mediaCtrlBtn:hover {{
    background-color: {t.btn_hover};
    border-color: {t.accent};
}}

QPushButton#mediaPlayBtn {{
    background-color: {t.accent};
    color: {t.accent_fg};
    border: 1px solid {t.accent};
    border-radius: 8px;
    padding: 4px 12px;
    font-size: 13px;
    font-weight: 700;
    min-width: 34px;
    min-height: 28px;
}}

QPushButton#mediaPlayBtn:hover {{
    background-color: {t.accent_hover};
}}

QProgressBar#mediaProgress {{
    background-color: {t.slider_trough};
    border: none;
    border-radius: 3px;
    max-height: 6px;
    min-height: 6px;
}}

QProgressBar#mediaProgress::chunk {{
    border-radius: 3px;
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 {t.accent}, stop:1 {t.accent_alt}
    );
}}

/* Theme Preview Gallery Cards */
QFrame#themeCard {{
    background-color: {t.card_bg};
    border: 1.5px solid {t.card_border};
    border-radius: 14px;
}}

QFrame#themeCard[selected="true"] {{
    border: 2px solid {t.accent};
    background-color: {t.accent_soft};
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

QLabel#pageTitle {{
    font-size: 20px;
    font-weight: 800;
    color: {t.text_primary};
}}

QLabel#pageSubtitle {{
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
    border-radius: 12px;
    padding: 5px 12px;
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
    padding: 5px 24px 5px 10px;
    min-width: 120px;
    font-size: 12px;
    font-weight: 600;
}}

QComboBox#compactCombo {{
    min-width: 78px;
    padding: 5px 20px 5px 8px;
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
    width: 22px;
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
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 {t.accent}, stop:1 {t.accent_alt}
    );
    height: 6px;
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    background: {t.accent_hover};
    border: 2px solid #FFFFFF;
    width: 15px;
    height: 15px;
    margin: -5px 0;
    border-radius: 8px;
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

QLabel#gestureActionPill {{
    background-color: {t.badge_bg};
    color: {t.badge_fg};
    border-radius: 8px;
    padding: 3px 6px;
    font-weight: 700;
    font-size: 11px;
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
