"""PySide6 Plugin Manager interface integrated into the Hand-MPRIS dashboard."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hand_mpris import __version__
from hand_mpris.plugin_runtime.installer import PluginInstallError
from hand_mpris.plugin_runtime.manager import PluginManager
from hand_mpris.plugin_runtime.registry import PluginRecord
from hand_mpris.ui.themes import ThemeSpec, get_theme
from hand_mpris.ui.widgets import ToggleSwitch
from hand_mpris_sdk.capabilities import CAPABILITY_DESCRIPTIONS
from hand_mpris_sdk.events import TOPIC_PLUGIN_STATE_CHANGED
from hand_mpris_sdk.models import PluginState

logger = logging.getLogger(__name__)


class _BridgeSignals(QObject):
    """Marshals background plugin-runtime state events onto the Qt main thread."""

    refresh_requested = Signal()


class PluginInfoDialog(QDialog):
    """Detailed manifest, capability, compatibility, and health inspector for a plugin."""

    def __init__(self, record: PluginRecord, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        m = record.manifest
        self.setWindowTitle(f"Plugin Info — {m.name}")
        self.resize(540, 440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        title = QLabel(f"{m.name}  v{m.version}")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        source_lbl = "Bundled First-Party Plugin" if record.is_bundled else "External Third-Party Plugin"
        meta = QLabel(f"{m.id}  •  {source_lbl}  •  Author: {m.author}")
        meta.setObjectName("cardSubtle")
        meta.setWordWrap(True)
        layout.addWidget(meta)

        lines = [
            f"Description: {m.description}",
            f"State: {record.state.value}",
            f"SDK API Version: {m.api_version}",
            f"Supported Platforms: {', '.join(m.platforms)}",
            f"Compatibility: {'Compatible' if record.compatibility.compatible else 'Incompatible (' + '; '.join(record.compatibility.reasons) + ')'}",
            f"Dependencies: {', '.join(m.dependencies) if m.dependencies else 'None'}",
            f"Health: {record.last_health.status.value} — {record.last_health.message}",
            f"Manifest SHA-256: {m.manifest_sha256 or 'N/A'}",
        ]
        if m.publisher:
            lines.append(f"Publisher: {m.publisher}")
        if record.error:
            lines.append(f"Last Error: {record.error}")

        lines.append("")
        lines.append("Declared Capabilities:")
        if not m.capabilities:
            lines.append("  • None")
        else:
            for cap in m.capabilities:
                granted = "granted" if cap in record.granted_capabilities else "not granted"
                desc = CAPABILITY_DESCRIPTIONS.get(cap, "")
                lines.append(f"  • {cap.value} [{granted}] — {desc}")

        lines.append("")
        lines.append(
            "Security Notice: Capability grants govern access at the Hand-MPRIS plugin API "
            "boundary. In v2.0, local third-party plugins execute in-process under an explicitly "
            "trusted installation model (not an OS-enforced sandbox)."
        )

        details = QPlainTextEdit()
        details.setObjectName("actionLogBox")
        details.setReadOnly(True)
        details.setPlainText("\n".join(lines))
        layout.addWidget(details, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        close_btn = QPushButton("Close")
        close_btn.setObjectName("pillBtn")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)


class PluginCard(QFrame):
    """Themed card presenting a single plugin's metadata, permissions, state, and controls."""

    toggle_requested = Signal(str, bool)
    info_requested = Signal(str)
    recover_requested = Signal(str)
    remove_requested = Signal(str)

    def __init__(
        self,
        record: PluginRecord,
        theme_spec: ThemeSpec,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("dashCard")
        self.plugin_id = record.plugin_id
        self._record = record

        m = record.manifest
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        # Row 1: Title + badges + enable toggle
        top = QHBoxLayout()
        top.setSpacing(8)

        name_lbl = QLabel(f"{m.name}  v{m.version}")
        name_lbl.setObjectName("cardTitle")
        top.addWidget(name_lbl)

        src_badge = QLabel("Bundled" if record.is_bundled else "Third-Party")
        src_badge.setObjectName("valueBadge")
        top.addWidget(src_badge)

        state_badge = QLabel(record.state.value.upper())
        state_badge.setObjectName("valueBadge")
        top.addWidget(state_badge)

        compat_text = "Compatible" if record.compatibility.compatible else "Incompatible"
        compat_badge = QLabel(compat_text)
        compat_badge.setObjectName("valueBadge")
        top.addWidget(compat_badge)

        top.addStretch(1)

        self.toggle = ToggleSwitch()
        self.toggle.apply_theme(theme_spec)
        is_on = record.state in (PluginState.ENABLED, PluginState.ACTIVE)
        self.toggle.setChecked(is_on)
        self.toggle.setEnabled(record.compatibility.compatible)
        self.toggle.setToolTip(
            "Enable or disable this plugin"
            if record.compatibility.compatible
            else "Plugin is incompatible with this platform or SDK version"
        )
        self.toggle.toggled.connect(
            lambda checked: self.toggle_requested.emit(self.plugin_id, bool(checked))
        )
        top.addWidget(self.toggle)
        layout.addLayout(top)

        # Row 2: Description & Author
        desc_lbl = QLabel(m.description)
        desc_lbl.setObjectName("rowSubtitle")
        desc_lbl.setWordWrap(True)
        layout.addWidget(desc_lbl)

        meta_lbl = QLabel(
            f"ID: {m.id}  •  Author: {m.author}  •  API: v{m.api_version}  •  "
            f"Platforms: {', '.join(m.platforms)}"
        )
        meta_lbl.setObjectName("cardSubtle")
        meta_lbl.setWordWrap(True)
        layout.addWidget(meta_lbl)

        # Row 3: Permissions summary
        caps_text = (
            ", ".join(c.value for c in m.capabilities) if m.capabilities else "None"
        )
        perm_lbl = QLabel(f"Permissions: {caps_text}")
        perm_lbl.setObjectName("cardSubtle")
        perm_lbl.setWordWrap(True)
        layout.addWidget(perm_lbl)

        # Optional error banner
        if record.error:
            err_lbl = QLabel(f"Error: {record.error}")
            err_lbl.setObjectName("modeBannerLabel")
            err_lbl.setWordWrap(True)
            layout.addWidget(err_lbl)

        # Row 4: Action buttons
        actions = QHBoxLayout()
        actions.setSpacing(8)

        info_btn = QPushButton("Details")
        info_btn.setObjectName("pillBtn")
        info_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        info_btn.clicked.connect(lambda: self.info_requested.emit(self.plugin_id))
        actions.addWidget(info_btn)

        if record.state == PluginState.FAILED:
            rec_btn = QPushButton("Recover")
            rec_btn.setObjectName("pillBtn")
            rec_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rec_btn.clicked.connect(lambda: self.recover_requested.emit(self.plugin_id))
            actions.addWidget(rec_btn)

        actions.addStretch(1)

        if record.is_bundled:
            bundled_note = QLabel("Bundled plugin (can be disabled, not uninstalled)")
            bundled_note.setObjectName("cardSubtle")
            actions.addWidget(bundled_note)
        else:
            rem_btn = QPushButton("Remove")
            rem_btn.setObjectName("pillBtn")
            rem_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rem_btn.clicked.connect(lambda: self.remove_requested.emit(self.plugin_id))
            actions.addWidget(rem_btn)

        layout.addLayout(actions)


class PluginManagerWidget(QWidget):
    """Dedicated Plugin Manager page displaying mandatory core, bundled, and third-party plugins."""

    plugin_toggled = Signal(str, bool)
    plugins_changed = Signal()

    def __init__(
        self,
        plugin_manager: PluginManager,
        theme_key: str = "lavender",
        on_toggle_override: Callable[[str, bool], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._pm = plugin_manager
        self._theme_spec = get_theme(theme_key)
        self._on_toggle_override = on_toggle_override
        self._cards: dict[str, PluginCard] = {}

        self._signals = _BridgeSignals(self)
        self._signals.refresh_requested.connect(self.refresh)
        self._event_sub = self._pm.event_bus.subscribe(
            TOPIC_PLUGIN_STATE_CHANGED,
            lambda _ev: self._signals.refresh_requested.emit(),
            owner_id="ui.plugin_manager",
        )

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        # Toolbar card: Install / Update / Rescan + Trust note
        toolbar = QFrame()
        toolbar.setObjectName("dashCard")
        tb_v = QVBoxLayout(toolbar)
        tb_v.setContentsMargins(14, 12, 14, 12)
        tb_v.setSpacing(8)

        tb_row = QHBoxLayout()
        tb_row.setSpacing(8)
        tb_title = QLabel("❖  Local Plugin Management")
        tb_title.setObjectName("cardTitle")
        tb_row.addWidget(tb_title)
        tb_row.addStretch(1)

        self.install_btn = QPushButton("Install Local Plugin…")
        self.install_btn.setObjectName("pillBtn")
        self.install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.install_btn.clicked.connect(self._on_install_clicked)

        self.update_btn = QPushButton("Update Plugin…")
        self.update_btn.setObjectName("pillBtn")
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.clicked.connect(self._on_update_clicked)

        self.rescan_btn = QPushButton("Rescan")
        self.rescan_btn.setObjectName("pillBtn")
        self.rescan_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rescan_btn.clicked.connect(self._on_rescan_clicked)

        tb_row.addWidget(self.install_btn)
        tb_row.addWidget(self.update_btn)
        tb_row.addWidget(self.rescan_btn)
        tb_v.addLayout(tb_row)

        trust_note = QLabel(
            "Install trusted local .zip packages or plugin folders only. "
            "No remote dependencies are downloaded automatically; local plugins execute in-process."
        )
        trust_note.setObjectName("cardSubtle")
        trust_note.setWordWrap(True)
        tb_v.addWidget(trust_note)

        self._status_lbl = QLabel("")
        self._status_lbl.setObjectName("cardSubtle")
        self._status_lbl.setVisible(False)
        self._status_lbl.setWordWrap(True)
        tb_v.addWidget(self._status_lbl)

        root.addWidget(toolbar)

        # Mandatory Core card (always active, cannot be disabled)
        core_card = QFrame()
        core_card.setObjectName("dashCard")
        c_l = QVBoxLayout(core_card)
        c_l.setContentsMargins(14, 12, 14, 12)
        c_l.setSpacing(4)
        c_top = QHBoxLayout()
        c_title = QLabel(f"Hand-MPRIS Core Media Controller  v{__version__}")
        c_title.setObjectName("cardTitle")
        c_badge = QLabel("MANDATORY CORE")
        c_badge.setObjectName("valueBadge")
        c_state = QLabel("ALWAYS ACTIVE")
        c_state.setObjectName("valueBadge")
        c_top.addWidget(c_title)
        c_top.addWidget(c_badge)
        c_top.addStretch(1)
        c_top.addWidget(c_state)
        c_l.addLayout(c_top)
        c_desc = QLabel(
            "Shared webcam pipeline, MediaPipe hand tracking, core playback & volume gestures, "
            "Linux MPRIS2/PipeWire & Windows GSMTC/WASAPI backends, and core Spotify Web Connect bridge. "
            "Cannot be disabled."
        )
        c_desc.setObjectName("rowSubtitle")
        c_desc.setWordWrap(True)
        c_l.addWidget(c_desc)
        self.core_card = core_card
        root.addWidget(core_card)

        # Bundled section
        bundled_hdr = QLabel("Bundled First-Party Plugins")
        bundled_hdr.setObjectName("sectionTitle")
        root.addWidget(bundled_hdr)

        self._bundled_container = QWidget()
        self._bundled_layout = QVBoxLayout(self._bundled_container)
        self._bundled_layout.setContentsMargins(0, 0, 0, 0)
        self._bundled_layout.setSpacing(10)
        root.addWidget(self._bundled_container)

        # Third-party section
        ext_hdr = QLabel("Third-Party Local Plugins")
        ext_hdr.setObjectName("sectionTitle")
        root.addWidget(ext_hdr)

        self._external_container = QWidget()
        self._external_layout = QVBoxLayout(self._external_container)
        self._external_layout.setContentsMargins(0, 0, 0, 0)
        self._external_layout.setSpacing(10)
        root.addWidget(self._external_container)

        # Discovery issues section
        self._issues_card = QFrame()
        self._issues_card.setObjectName("dashCard")
        il = QVBoxLayout(self._issues_card)
        il.setContentsMargins(14, 10, 14, 10)
        self._issues_label = QLabel("")
        self._issues_label.setObjectName("cardSubtle")
        self._issues_label.setWordWrap(True)
        il.addWidget(self._issues_label)
        self._issues_card.setVisible(False)
        root.addWidget(self._issues_card)

        root.addStretch(1)

    def apply_theme(self, spec: ThemeSpec) -> None:
        self._theme_spec = spec
        for card in self._cards.values():
            card.toggle.apply_theme(spec)

    def _clear_layout(self, layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _set_status(self, message: str) -> None:
        self._status_lbl.setText(message)
        self._status_lbl.setVisible(bool(message))

    def refresh(self) -> None:
        """Rebuild plugin cards on the Qt main thread from PluginManager state."""
        self._clear_layout(self._bundled_layout)
        self._clear_layout(self._external_layout)
        self._cards.clear()

        records = self._pm.list_plugins()
        bundled = [r for r in records if r.is_bundled]
        external = [r for r in records if not r.is_bundled]

        for rec in bundled:
            card = self._make_card(rec)
            self._bundled_layout.addWidget(card)

        if not external:
            empty = QLabel(
                "No third-party plugins installed yet. Use 'Install Local Plugin…' to add a local .zip package."
            )
            empty.setObjectName("cardSubtle")
            empty.setWordWrap(True)
            self._external_layout.addWidget(empty)
        else:
            for rec in external:
                card = self._make_card(rec)
                self._external_layout.addWidget(card)

        issues = self._pm.discovery_issues
        if issues:
            lines = ["Skipped invalid plugin packages:"] + [
                f"• {iss.path.name}: {iss.reason}" for iss in issues
            ]
            self._issues_label.setText("\n".join(lines))
            self._issues_card.setVisible(True)
        else:
            self._issues_card.setVisible(False)

    def _make_card(self, rec: PluginRecord) -> PluginCard:
        card = PluginCard(rec, self._theme_spec, parent=self)
        card.toggle_requested.connect(self.set_plugin_enabled)
        card.info_requested.connect(self._show_plugin_info)
        card.recover_requested.connect(self.recover_plugin)
        card.remove_requested.connect(self._confirm_and_remove)
        self._cards[rec.plugin_id] = card
        return card

    def set_plugin_enabled(self, plugin_id: str, enabled: bool) -> None:
        """Enable/activate or disable a plugin cleanly, delegating bundled sync if provided."""
        try:
            if self._on_toggle_override is not None and self._on_toggle_override(plugin_id, enabled):
                self._set_status(
                    f"{'Enabled' if enabled else 'Disabled'} plugin '{plugin_id}'."
                )
            elif enabled:
                rec = self._pm.get_plugin(plugin_id)
                if rec is not None and not rec.is_bundled and not rec.granted_capabilities:
                    self._pm.grant_capabilities(plugin_id, rec.manifest.capabilities)
                res = self._pm.activate(plugin_id)
                if res.state == PluginState.FAILED:
                    self._set_status(f"Failed to activate '{plugin_id}': {res.error}")
                else:
                    self._set_status(f"Activated '{res.manifest.name}'.")
            else:
                self._pm.disable(plugin_id)
                self._set_status(f"Disabled plugin '{plugin_id}'.")
        except Exception as exc:
            self._set_status(f"Plugin operation failed: {exc}")
        self.plugin_toggled.emit(plugin_id, enabled)
        self.plugins_changed.emit()
        self.refresh()

    def recover_plugin(self, plugin_id: str) -> None:
        try:
            rec = self._pm.recover(plugin_id, reactivate=True)
            if rec.state == PluginState.ACTIVE:
                self._set_status(f"Recovered '{rec.manifest.name}'.")
            else:
                self._set_status(f"Recovery failed for '{plugin_id}': {rec.error}")
        except Exception as exc:
            self._set_status(f"Recovery error: {exc}")
        self.plugins_changed.emit()
        self.refresh()

    def install_from_path(self, path: Path, *, replace: bool = False) -> PluginRecord | None:
        try:
            rec = self._pm.install_plugin_package(
                path,
                replace=replace,
                grant_declared_capabilities=True,
            )
            verb = "Updated" if replace else "Installed"
            self._set_status(f"{verb} '{rec.manifest.name}' v{rec.manifest.version}.")
            self.plugins_changed.emit()
            self.refresh()
            return rec
        except (PluginInstallError, PermissionError, ValueError) as exc:
            self._set_status(f"Install failed: {exc}")
            return None

    def remove_plugin(self, plugin_id: str) -> bool:
        try:
            self._pm.remove_plugin(plugin_id)
            self._set_status(f"Removed third-party plugin '{plugin_id}'.")
            self.plugins_changed.emit()
            self.refresh()
            return True
        except Exception as exc:
            self._set_status(f"Remove failed: {exc}")
            return False

    def _show_plugin_info(self, plugin_id: str) -> None:
        rec = self._pm.get_plugin(plugin_id)
        if rec is None:
            return
        dlg = PluginInfoDialog(rec, parent=self)
        dlg.exec()

    def _on_install_clicked(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Local Plugin Package (.zip)",
            str(Path.home()),
            "Plugin Archives (*.zip);;All Files (*)",
        )
        if not file_path:
            return
        reply = QMessageBox.question(
            self,
            "Install Trusted Local Plugin",
            f"Install local plugin package '{Path(file_path).name}'?\n\n"
            "Only install plugins from authors you trust. In Hand-MPRIS v2.0, "
            "local plugins run in-process without an OS sandbox.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.install_from_path(Path(file_path), replace=False)

    def _on_update_clicked(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Updated Plugin Package (.zip)",
            str(Path.home()),
            "Plugin Archives (*.zip);;All Files (*)",
        )
        if not file_path:
            return
        self.install_from_path(Path(file_path), replace=True)

    def _on_rescan_clicked(self) -> None:
        self._pm.discover()
        self._set_status("Rescanned plugin directories.")
        self.plugins_changed.emit()
        self.refresh()

    def _confirm_and_remove(self, plugin_id: str) -> None:
        reply = QMessageBox.question(
            self,
            "Remove Third-Party Plugin",
            f"Permanently remove third-party plugin '{plugin_id}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.remove_plugin(plugin_id)

    def cleanup(self) -> None:
        self._event_sub.unsubscribe()
