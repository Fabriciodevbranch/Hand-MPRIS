"""Tabbed About Dialog displaying detected OS, Credits, Third-Party Legal & Debug Info."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from hand_mpris import __version__
from hand_mpris.platform_info import SystemInfo

_THIRD_PARTY_LIBS: tuple[tuple[str, str, str], ...] = (
    ("MediaPipe (HandLandmarker)", "Google LLC", "Apache-2.0 License"),
    ("OpenCV (opencv-python-headless)", "OpenCV Team", "Apache-2.0 License"),
    ("PySide6 / Qt 6", "The Qt Company & Contributors", "LGPL-3.0 / GPL-3.0"),
    ("dbus-next (Linux)", "Tony Crisci & Contributors", "MIT License"),
    ("python-evdev (Linux)", "Georgi Valkov & Contributors", "BSD-3-Clause License"),
    ("pycaw & WinRT (Windows)", "AndreMiras / PyWinRT Contributors", "MIT License"),
    ("faster-whisper & CTranslate2", "SYSTRAN & OpenNMT Contributors", "MIT License"),
    ("SpeechRecognition & sounddevice", "Anthony Zhang / Matthias Geier", "BSD-3-Clause License"),
    ("ytmusicapi", "sigma67 & Contributors", "MIT License"),
)


def _icon_png_path() -> Path:
    return Path(__file__).resolve().parents[3] / "assets" / "icon.png"


class AboutDialog(QDialog):
    """Cross-platform About dialog with OS detection, Credits, and Third-Party Legal tabs."""

    def __init__(
        self,
        sys_info: SystemInfo,
        debug_lines: list[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("About Hand MPRIS")
        self.setModal(True)
        self.resize(520, 640)
        self.setMinimumSize(460, 540)

        self._debug_text = "\n".join(debug_lines)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 16)
        root.setSpacing(14)

        # Header with app icon, title, version & detected OS badge
        header = QVBoxLayout()
        header.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        header.setSpacing(6)

        icon_lbl = QLabel()
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_path = _icon_png_path()
        if icon_path.exists():
            pix = QPixmap(str(icon_path)).scaled(
                76,
                76,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            icon_lbl.setPixmap(pix)
        header.addWidget(icon_lbl)

        title_lbl = QLabel(f"Hand MPRIS  v{__version__}")
        title_lbl.setObjectName("heroHeading")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(title_lbl)

        os_badge = QLabel(f"Running on: {sys_info.os_badge}")
        os_badge.setObjectName("osBadge")
        os_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(os_badge, 0, Qt.AlignmentFlag.AlignHCenter)

        root.addLayout(header)

        # Tabs: About | Credits | Third-Party Software
        tabs = QTabWidget()
        tabs.addTab(self._build_about_tab(sys_info), "About")
        tabs.addTab(self._build_credits_tab(), "Credits")
        tabs.addTab(self._build_legal_tab(), "Third-Party Software")
        root.addWidget(tabs, 1)

        # Bottom Close button
        footer = QHBoxLayout()
        footer.addStretch(1)
        close_btn = QPushButton("Close")
        close_btn.setObjectName("primaryBtn")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)
        root.addLayout(footer)

    def _build_about_tab(self, sys_info: SystemInfo) -> QWidget:
        scroll = QScrollArea()
        scroll.setObjectName("mainScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        page = QWidget()
        page.setObjectName("scrollContent")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        desc = QLabel(
            "Control your media players on Linux and Windows using real-time webcam hand gestures.\n\n"
            "Includes Open/Close Play & Pause, anchor-based Left/Right track slides, stepwise or "
            "circular index-finger volume, Spotify Web Connect control, a multilingual Voice "
            "Assistant (YouTube Music, YouTube, Wikidata websites, Google/DuckDuckGo search, voice "
            "media commands, offline 8-language Whisper auto-detection) with a FILO tab stack, plus "
            "experimental Mouse Control and Picture Capture modes."
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        meta = QLabel(
            f"<b>System:</b> {sys_info.os_name} ({sys_info.arch})<br>"
            f"<b>Media Stack:</b> {sys_info.media_backend_hint}<br>"
            f"<b>License:</b> MIT License  ·  © 2026 Fabricio Henrique<br>"
            '<b>Links:</b> <a href="https://github.com/Fabriciodevbranch/Hand-MPRIS">GitHub Repository</a>'
            '  ·  <a href="https://github.com/Fabriciodevbranch/Hand-MPRIS/issues">Report an Issue</a>'
        )
        meta.setOpenExternalLinks(True)
        meta.setWordWrap(True)
        layout.addWidget(meta)

        dbg_hdr = QHBoxLayout()
        dbg_lbl = QLabel("System & Debug Info")
        dbg_lbl.setObjectName("rowTitle")
        self._copy_btn = QPushButton("Copy Debug Info")
        self._copy_btn.setObjectName("pillBtn")
        self._copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_btn.clicked.connect(self._on_copy_debug)
        dbg_hdr.addWidget(dbg_lbl)
        dbg_hdr.addStretch(1)
        dbg_hdr.addWidget(self._copy_btn)
        layout.addLayout(dbg_hdr)

        dbg_box = QPlainTextEdit()
        dbg_box.setObjectName("debugBox")
        dbg_box.setReadOnly(True)
        dbg_box.setMinimumHeight(110)
        dbg_box.setPlainText(self._debug_text)
        layout.addWidget(dbg_box, 1)

        scroll.setWidget(page)
        return scroll

    def _build_credits_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 18, 16, 18)
        layout.setSpacing(12)

        heading = QLabel("Created & Architected By")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)

        card = QFrame()
        card.setObjectName("heroCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(6)

        credit_lbl = QLabel(
            "Fabricio Henrique — Architect of questionable ideas, fueled by caffeine, chaos, and an alarming amount of free time"
        )
        credit_lbl.setObjectName("rowTitle")
        credit_lbl.setWordWrap(True)
        card_layout.addWidget(credit_lbl)

        sub = QLabel(
            "Open-source project released under the MIT License.\n"
            "Contributions, ideas, and bug reports are always welcome on GitHub!"
        )
        sub.setObjectName("rowSubtitle")
        sub.setWordWrap(True)
        card_layout.addWidget(sub)

        layout.addWidget(card)
        layout.addStretch(1)
        return page

    def _build_legal_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setObjectName("mainScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content.setObjectName("scrollContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        intro = QLabel("Hand MPRIS builds upon the following open-source libraries:")
        intro.setObjectName("rowSubtitle")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        for name, copyright_owner, lic in _THIRD_PARTY_LIBS:
            card = QFrame()
            card.setObjectName("telemetryChip")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 8, 12, 8)
            cl.setSpacing(2)

            lbl_name = QLabel(name)
            lbl_name.setObjectName("rowTitle")
            lbl_meta = QLabel(f"{copyright_owner}  ·  {lic}")
            lbl_meta.setObjectName("rowSubtitle")
            lbl_meta.setWordWrap(True)

            cl.addWidget(lbl_name)
            cl.addWidget(lbl_meta)
            layout.addWidget(card)

        layout.addStretch(1)
        scroll.setWidget(content)
        return scroll

    def _on_copy_debug(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._debug_text)
            self._copy_btn.setText("Copied!")
