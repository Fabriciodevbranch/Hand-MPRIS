"""Targeted browser tab manager (FILO stack) & Spotify Web Connect bridge for Hand MPRIS.

Supports two seamless modes so the 2-finger gesture always closes ONLY the exact
YouTube tab opened by the last voice search (even if another tab is active, and
doing nothing if already closed):

1. Companion Browser Extension Bridge (http://127.0.0.1:38471):
   When the bundled `browser_extension/` is loaded in Chrome/Firefox, opens a
   real tab inside your existing browser window, tracks its exact tabId, and
   closes that exact background tab on demand via `tabs.remove(tabId)`.

2. Zero-Setup Managed Browser Fallback:
   When no extension is connected, launches a dedicated managed browser window
   for the configured browser and tracks its exact process handle so 2-finger
   close terminates ONLY that window (and does nothing if already closed).
"""

from __future__ import annotations

import json
import logging
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from hand_mpris.platform_info import detached_popen_kwargs, is_windows

logger = logging.getLogger(__name__)

DEFAULT_BRIDGE_HOST = "127.0.0.1"
DEFAULT_BRIDGE_PORT = 38471
_MAX_ACK_BODY_BYTES = 65_536
_ALLOWED_EXTENSION_ORIGIN_PREFIXES: tuple[str, ...] = (
    "chrome-extension://",
    "moz-extension://",
    "safari-web-extension://",
    "extension://",
)


def is_safe_http_url(url: str) -> bool:
    """Allow only explicit http:// or https:// URLs (blocks file:, javascript:, chrome:, data:)."""
    clean = (url or "").strip()
    low = clean.lower()
    return (low.startswith("https://") or low.startswith("http://")) and len(clean) > 8


def _is_allowed_bridge_host(host_header: str, bound_port: int) -> bool:
    """Block DNS rebinding by allowing only explicit loopback Host headers."""
    host = (host_header or "").strip().lower()
    if not host:
        return True
    allowed = {
        "127.0.0.1",
        f"127.0.0.1:{bound_port}",
        "localhost",
        f"localhost:{bound_port}",
    }
    return host in allowed


def _validate_bridge_origin(origin_header: str) -> tuple[bool, str]:
    """Allow only browser extension origins or non-browser local clients (no web origins)."""
    origin = (origin_header or "").strip()
    if not origin:
        return True, ""
    low = origin.lower()
    if any(low.startswith(prefix) for prefix in _ALLOWED_EXTENSION_ORIGIN_PREFIXES):
        return True, origin
    return False, ""

_CHROMIUM_BINARIES = {
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "brave-browser",
    "vivaldi",
    "opera",
    "microsoft-edge",
    "chrome",
    "chrome.exe",
    "msedge",
    "msedge.exe",
    "brave",
    "brave.exe",
    "vivaldi.exe",
    "opera.exe",
}
_FIREFOX_BINARIES = {"firefox", "firefox.exe", "zen-browser", "zen.exe"}


@dataclass(frozen=True)
class TabActionResult:
    ok: bool
    status: str  # "opened", "closed", "already_closed", "none", "error"
    mode: str  # "extension", "managed", "external"
    detail: str


class BrowserTabBridge:
    """Localhost-only HTTP long-poll bridge for the companion browser extension."""

    _POLL_HOLD_SEC = 20.0
    _CONNECTED_TTL_SEC = 32.0

    def __init__(
        self,
        host: str = DEFAULT_BRIDGE_HOST,
        port: int = DEFAULT_BRIDGE_PORT,
    ) -> None:
        self.host = host
        self.port = port
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._cmd_queues: dict[str, queue.Queue[dict[str, Any]]] = {}
        self._instance_polls: dict[str, float] = {}
        self._extension_instance: str = ""
        self._lock = threading.Lock()
        self._cmd_seq = 0
        self._pending_acks: dict[int, tuple[threading.Event, dict[str, Any], str]] = {}
        self._last_poll_ts: float = 0.0
        self._extension_browser: str = ""
        self._extension_version: str = ""
        self._has_spotify_web_tab: bool = False
        self._stopping = False

    @property
    def is_running(self) -> bool:
        return self._server is not None

    @property
    def is_extension_connected(self) -> bool:
        with self._lock:
            return (
                self._last_poll_ts > 0.0
                and (time.monotonic() - self._last_poll_ts) < self._CONNECTED_TTL_SEC
            )

    @property
    def extension_browser(self) -> str:
        with self._lock:
            return self._extension_browser

    @property
    def extension_version(self) -> str:
        with self._lock:
            return self._extension_version

    @property
    def has_spotify_web_tab(self) -> bool:
        if not self.is_extension_connected:
            return False
        with self._lock:
            return self._has_spotify_web_tab

    def start(self) -> bool:
        if self._server is not None:
            return True
        self._stopping = False
        bridge = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, _fmt: str, *_args: Any) -> None:
                return

            def _check_security(self) -> tuple[bool, str]:
                if not _is_allowed_bridge_host(self.headers.get("Host", ""), bridge.port):
                    self._send_json(403, {"error": "forbidden_host"})
                    return False, ""
                ok_origin, ext_origin = _validate_bridge_origin(self.headers.get("Origin", ""))
                if not ok_origin:
                    self._send_json(403, {"error": "forbidden_origin"})
                    return False, ""
                return True, ext_origin

            def _send_json(
                self, code: int, payload: dict[str, Any], ext_origin: str = ""
            ) -> None:
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                if ext_origin:
                    self.send_header("Access-Control-Allow-Origin", ext_origin)
                    self.send_header("Vary", "Origin")
                self.end_headers()
                self.wfile.write(raw)

            def do_OPTIONS(self) -> None:  # noqa: N802
                ok, ext_origin = self._check_security()
                if not ok:
                    return
                self.send_response(204)
                if ext_origin:
                    self.send_header("Access-Control-Allow-Origin", ext_origin)
                    self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header(
                    "Access-Control-Allow-Headers",
                    "Content-Type, X-Browser, X-Ext-Version, X-Spotify-Web, X-Instance-ID",
                )
                self.end_headers()

            def do_GET(self) -> None:  # noqa: N802
                ok, ext_origin = self._check_security()
                if not ok:
                    return
                if self.path.startswith("/health"):
                    self._send_json(200, {"ok": True, "service": "hand-mpris"}, ext_origin)
                    return
                if not self.path.startswith("/poll"):
                    self._send_json(404, {"error": "not_found"}, ext_origin)
                    return

                browser_hdr = self.headers.get("X-Browser", "").strip()
                ext_ver_hdr = self.headers.get("X-Ext-Version", "").strip()
                spotify_hdr = self.headers.get("X-Spotify-Web", "").strip()
                instance = self.headers.get("X-Instance-ID", "").strip()
                if not instance:
                    self._send_json(200, {"action": "noop"}, ext_origin)
                    return
                with bridge._lock:
                    bridge._last_poll_ts = time.monotonic()
                    bridge._instance_polls[instance] = bridge._last_poll_ts
                    bridge._extension_instance = instance
                    cmd_queue = bridge._cmd_queues.setdefault(instance, queue.Queue())
                    if browser_hdr:
                        bridge._extension_browser = browser_hdr
                    bridge._extension_version = ext_ver_hdr
                    bridge._has_spotify_web_tab = spotify_hdr == "1"

                deadline = time.monotonic() + bridge._POLL_HOLD_SEC
                while not bridge._stopping:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    try:
                        cmd = cmd_queue.get(timeout=min(0.5, remaining))
                        with bridge._lock:
                            bridge._last_poll_ts = time.monotonic()
                            bridge._instance_polls[instance] = bridge._last_poll_ts
                            if cmd["id"] not in bridge._pending_acks:
                                continue
                        self._send_json(200, cmd, ext_origin)
                        return
                    except queue.Empty:
                        continue

                self._send_json(200, {"action": "noop"}, ext_origin)

            def do_POST(self) -> None:  # noqa: N802
                ok, ext_origin = self._check_security()
                if not ok:
                    return
                if not self.path.startswith("/ack"):
                    self._send_json(404, {"error": "not_found"}, ext_origin)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send_json(400, {"error": "invalid_content_length"}, ext_origin)
                    return
                if length < 0 or length > _MAX_ACK_BODY_BYTES:
                    self._send_json(413, {"error": "payload_too_large"}, ext_origin)
                    return
                try:
                    raw = self.rfile.read(length) if length > 0 else b"{}"
                    data = json.loads(raw.decode("utf-8"))
                    if not isinstance(data, dict):
                        raise ValueError("JSON body must be an object")
                except Exception:
                    self._send_json(400, {"error": "invalid_json"}, ext_origin)
                    return

                cmd_id = data.get("id")
                instance = self.headers.get("X-Instance-ID", "").strip()
                with bridge._lock:
                    bridge._last_poll_ts = time.monotonic()
                    entry = bridge._pending_acks.get(cmd_id)
                if entry is not None and entry[2] == instance:
                    ev, holder, _ = entry
                    holder.update(data)
                    holder["instanceId"] = instance
                    ev.set()
                self._send_json(200, {"ok": True}, ext_origin)

        try:
            ThreadingHTTPServer.allow_reuse_address = True
            server = ThreadingHTTPServer((self.host, self.port), _Handler)
            server.daemon_threads = True
            self.port = int(server.server_address[1])
            self._server = server
            self._thread = threading.Thread(
                target=server.serve_forever,
                name="hand-mpris-tab-bridge",
                daemon=True,
            )
            self._thread.start()
            logger.info("Browser tab bridge listening on http://%s:%d", self.host, self.port)
            return True
        except OSError as exc:
            logger.warning("Could not start browser tab bridge on port %d: %s", self.port, exc)
            return False

    def send_command(
        self,
        action: str,
        payload: dict[str, Any] | None = None,
        timeout: float = 2.5,
        instance_id: str | None = None,
    ) -> dict[str, Any] | None:
        if not self.is_extension_connected:
            return None

        with self._lock:
            instance = instance_id or self._extension_instance
            if (
                not instance
                or time.monotonic() - self._instance_polls.get(instance, 0.0)
                >= self._CONNECTED_TTL_SEC
            ):
                return None
            self._cmd_seq += 1
            cmd_id = self._cmd_seq
            ev = threading.Event()
            holder: dict[str, Any] = {}
            self._pending_acks[cmd_id] = (ev, holder, instance)
            cmd_queue = self._cmd_queues.setdefault(instance, queue.Queue())

        msg = {"id": cmd_id, "action": action}
        if payload:
            msg.update(payload)
        cmd_queue.put(msg)

        try:
            if ev.wait(timeout=timeout):
                return holder
            return None
        finally:
            with self._lock:
                self._pending_acks.pop(cmd_id, None)

    def stop(self) -> None:
        self._stopping = True
        server = self._server
        self._server = None
        if server is not None:
            try:
                server.shutdown()
                server.server_close()
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None


class ManagedTabManager:
    """Opens URLs and maintains a FILO (LIFO) stack of ONLY app-opened tabs/windows."""

    def __init__(
        self,
        bridge: BrowserTabBridge | None = None,
        which: Callable[[str], str | None] = shutil.which,
        popen: Callable[..., Any] = subprocess.Popen,
    ) -> None:
        self._bridge = bridge if bridge is not None else BrowserTabBridge()
        self._which = which
        self._popen = popen
        self._lock = threading.Lock()
        self._close_lock = threading.Lock()
        # FILO stack entries: (mode, tab_id_or_proc, profile_dir_or_none)
        self._tab_stack: list[tuple[str, Any, Path | None]] = []
        self._stale_profile_dirs: list[Path] = []

    @property
    def bridge(self) -> BrowserTabBridge:
        return self._bridge

    @property
    def is_extension_connected(self) -> bool:
        return self._bridge.is_extension_connected

    @property
    def extension_version(self) -> str:
        return self._bridge.extension_version

    @property
    def has_spotify_web_tab(self) -> bool:
        return self._bridge.has_spotify_web_tab

    def send_media_command(self, command: str) -> TabActionResult:
        """Control an open Spotify Web tab via the companion extension (Spotify Connect fallback)."""
        if not self._bridge.is_extension_connected:
            return TabActionResult(
                ok=False,
                status="error",
                mode="extension",
                detail="Browser extension not connected",
            )
        ack = self._bridge.send_command("media", {"command": command}, timeout=2.5)
        if not ack:
            return TabActionResult(
                ok=False,
                status="error",
                mode="extension",
                detail="Browser extension did not respond",
            )
        ok = bool(ack.get("ok"))
        status = str(ack.get("status", "ok" if ok else "error"))
        detail = str(ack.get("detail") or f"{command.capitalize()} → Spotify Web")
        return TabActionResult(
            ok=ok,
            status=status,
            mode="extension",
            detail=detail,
        )

    @property
    def stack_size(self) -> int:
        with self._lock:
            return len(self._tab_stack)

    def start_bridge(self) -> bool:
        return self._bridge.start()

    def stop(self) -> None:
        self._bridge.stop()
        self._cleanup_stale_profiles()

    def open_url(self, url: str, browser_cmd: str = "") -> TabActionResult:
        """Open an http(s) URL via connected extension (exact tab) or managed browser fallback."""
        if not is_safe_http_url(url):
            return TabActionResult(
                ok=False,
                status="error",
                mode="external",
                detail="Refused non-HTTP(S) URL",
            )
        # Tier 1: Companion browser extension (opens real tab in existing browser window)
        if self._bridge.is_extension_connected:
            ack = self._bridge.send_command("open", {"url": url}, timeout=2.5)
            if ack and ack.get("ok"):
                tab_id = ack.get("tabId")
                instance_id = ack.get("instanceId")
                if not isinstance(tab_id, int) or not isinstance(instance_id, str) or not instance_id:
                    return TabActionResult(False, "error", "extension", "Invalid extension acknowledgement")
                tab_id_int = int(tab_id)
                with self._lock:
                    # Deduplicate same tab_id if ever reused, then push to FILO top
                    if tab_id_int is not None:
                        self._tab_stack = [
                            e
                            for e in self._tab_stack
                            if not (e[0] == "extension" and e[1] == (instance_id, tab_id_int))
                        ]
                    self._tab_stack.append(("extension", (instance_id, tab_id_int), None))
                browser_name = self._bridge.extension_browser or "Browser Extension"
                return TabActionResult(
                    ok=True,
                    status="opened",
                    mode="extension",
                    detail=browser_name,
                )

        # Tier 2: Managed isolated browser window so 2-finger close targets ONLY app windows
        cmd = browser_cmd.strip()
        resolved = None
        if cmd:
            resolved = cmd if Path(cmd).is_file() else self._which(cmd)

        # If "System Default" was selected, try detecting Chrome/Edge/Firefox for managed control
        if not resolved and not cmd:
            candidates = (
                ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe")
                if is_windows()
                else ("google-chrome", "chromium", "firefox", "brave-browser")
            )
            for candidate in candidates:
                found = self._which(candidate)
                if found:
                    cmd = candidate
                    resolved = found
                    break

        bin_name = Path(resolved).name.lower() if resolved else cmd.lower()
        if resolved and bin_name in _CHROMIUM_BINARIES:
            return self._launch_managed_chromium(resolved, Path(cmd).name or bin_name, url)
        if resolved and bin_name in _FIREFOX_BINARIES:
            return self._launch_managed_firefox(resolved, Path(cmd).name or bin_name, url)

        # Tier 3: Generic fallback (OS default browser / xdg-open)
        if resolved:
            launch_argv = [resolved, url]
            used_name = Path(cmd).name or cmd
        elif is_windows():
            try:
                webbrowser.open(url, new=2)
                return TabActionResult(
                    ok=True,
                    status="opened",
                    mode="external",
                    detail="System Default",
                )
            except Exception as exc:
                return TabActionResult(
                    ok=False,
                    status="error",
                    mode="external",
                    detail=f"Failed to open browser: {exc}",
                )
        else:
            xdg = self._which("xdg-open")
            if not xdg:
                return TabActionResult(
                    ok=False,
                    status="error",
                    mode="external",
                    detail="No browser or xdg-open available",
                )
            launch_argv = [xdg, url]
            used_name = "System Default"

        try:
            self._popen(
                launch_argv,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **detached_popen_kwargs(),
            )
            return TabActionResult(
                ok=True,
                status="opened",
                mode="external",
                detail=used_name,
            )
        except Exception as exc:
            return TabActionResult(
                ok=False,
                status="error",
                mode="external",
                detail=f"Failed to open {used_name}: {exc}",
            )

    def _launch_managed_chromium(
        self, resolved: str, name: str, url: str
    ) -> TabActionResult:
        profile_dir = Path(tempfile.mkdtemp(prefix="hand-mpris-yt-"))
        argv = [
            resolved,
            f"--user-data-dir={profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--new-window",
            url,
        ]
        try:
            proc = self._popen(
                argv,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **detached_popen_kwargs(),
            )
            self._record_managed_proc(proc, profile_dir)
            return TabActionResult(
                ok=True,
                status="opened",
                mode="managed",
                detail=f"{name} (managed)",
            )
        except Exception as exc:
            shutil.rmtree(profile_dir, ignore_errors=True)
            return TabActionResult(
                ok=False,
                status="error",
                mode="managed",
                detail=f"Failed to launch {name}: {exc}",
            )

    def _launch_managed_firefox(
        self, resolved: str, name: str, url: str
    ) -> TabActionResult:
        profile_dir = Path(tempfile.mkdtemp(prefix="hand-mpris-yt-"))
        argv = [
            resolved,
            "--no-remote",
            "-profile",
            str(profile_dir),
            url,
        ]
        try:
            proc = self._popen(
                argv,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **detached_popen_kwargs(),
            )
            self._record_managed_proc(proc, profile_dir)
            return TabActionResult(
                ok=True,
                status="opened",
                mode="managed",
                detail=f"{name} (managed)",
            )
        except Exception as exc:
            shutil.rmtree(profile_dir, ignore_errors=True)
            return TabActionResult(
                ok=False,
                status="error",
                mode="managed",
                detail=f"Failed to launch {name}: {exc}",
            )

    def _record_managed_proc(
        self, proc: subprocess.Popen[Any], profile_dir: Path
    ) -> None:
        with self._lock:
            self._tab_stack.append(("managed", proc, profile_dir))

    def close_last_tab(self) -> TabActionResult:
        """Close the most recently opened live app tab/window following FILO order.

        Skips tabs/windows already closed manually and never touches tabs
        opened outside this application.
        """
        with self._close_lock:
            return self._close_last_tab()

    def _close_last_tab(self) -> TabActionResult:
        had_entries = False
        last_mode = "none"

        while True:
            with self._lock:
                if not self._tab_stack:
                    break
                had_entries = True
                entry = self._tab_stack[-1]
                mode, proc, profile_dir = entry
                if mode != "extension":
                    self._tab_stack.pop()
                last_mode = mode

            if mode == "extension":
                if not self._bridge.is_extension_connected:
                    return TabActionResult(
                        ok=False,
                        status="error",
                        mode="extension",
                        detail="Browser extension disconnected",
                    )
                # Send explicit tabId from Python's authoritative FILO stack when available
                instance_id, tab_id = proc
                ack = self._bridge.send_command(
                    "close", payload={"tabId": tab_id}, timeout=2.5, instance_id=instance_id
                )
                if not ack:
                    return TabActionResult(
                        ok=False,
                        status="error",
                        mode="extension",
                        detail="Browser extension did not respond",
                    )
                status = str(ack.get("status", "error"))
                if not ack.get("ok") or status not in ("closed", "already_closed"):
                    return TabActionResult(
                        False, "error", "extension",
                        str(ack.get("detail") or ack.get("error") or "Browser extension could not close tab"),
                    )
                with self._lock:
                    if entry in self._tab_stack:
                        self._tab_stack.remove(entry)
                if status == "closed":
                    remaining = self.stack_size
                    rem_suffix = f" ({remaining} left)" if remaining > 0 else ""
                    return TabActionResult(
                        ok=True,
                        status="closed",
                        mode="extension",
                        detail=f"Closed app tab{rem_suffix}",
                    )
                continue

            if mode == "managed":
                if proc is None or proc.poll() is not None:
                    # User already closed this managed window manually; clean up and pop next FILO entry
                    if profile_dir is not None:
                        shutil.rmtree(profile_dir, ignore_errors=True)
                    continue

                try:
                    proc.terminate()
                    try:
                        proc.wait(timeout=2.0)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=1.0)
                except Exception as exc:
                    logger.warning("Failed to close managed browser window: %s", exc)
                finally:
                    if profile_dir is not None:
                        shutil.rmtree(profile_dir, ignore_errors=True)

                remaining = self.stack_size
                rem_suffix = f" ({remaining} left)" if remaining > 0 else ""
                return TabActionResult(
                    ok=True,
                    status="closed",
                    mode="managed",
                    detail=f"Closed app window{rem_suffix}",
                )

        if had_entries:
            return TabActionResult(
                ok=True,
                status="already_closed",
                mode=last_mode,
                detail="All app tabs already closed",
            )
        return TabActionResult(
            ok=True,
            status="none",
            mode="none",
            detail="No app tabs to close",
        )

    def _cleanup_stale_profiles(self) -> None:
        with self._lock:
            dirs = list(self._stale_profile_dirs)
            self._stale_profile_dirs.clear()
            for mode, proc, pdir in self._tab_stack:
                if mode == "managed" and pdir is not None and (proc is None or proc.poll() is not None):
                    dirs.append(pdir)
        for path in dirs:
            shutil.rmtree(path, ignore_errors=True)
