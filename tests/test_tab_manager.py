"""Unit and loopback HTTP tests for ManagedTabManager FILO stack and BrowserTabBridge."""

from __future__ import annotations

import http.client
import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from hand_mpris.tab_manager import BrowserTabBridge, ManagedTabManager, is_safe_http_url


class _FakeProc:
    def __init__(self, already_exited: bool = False) -> None:
        self._rc = 0 if already_exited else None
        self.terminated = False

    def poll(self):
        return self._rc

    def terminate(self) -> None:
        self.terminated = True
        self._rc = 0

    def kill(self) -> None:
        self.terminated = True
        self._rc = -9

    def wait(self, timeout: float | None = None) -> int:
        return 0 if self._rc is None else self._rc


def test_close_last_tab_does_nothing_when_none_opened() -> None:
    mgr = ManagedTabManager(bridge=BrowserTabBridge(port=0))
    res = mgr.close_last_tab()
    assert res.ok is True
    assert res.status == "none"


def test_managed_fallback_filo_stack_skips_manually_closed_and_stops_when_empty() -> None:
    procs: list[_FakeProc] = []

    def fake_popen(_argv, **_kwargs):
        p = _FakeProc(already_exited=False)
        procs.append(p)
        return p

    mgr = ManagedTabManager(
        bridge=BrowserTabBridge(port=0),
        which=lambda name: f"/usr/bin/{name}" if name == "google-chrome" else None,
        popen=fake_popen,
    )
    # Open 3 windows: A (0), B (1), C (2)
    mgr.open_url("https://g1.globo.com", "google-chrome")
    mgr.open_url("https://www.r7.com", "google-chrome")
    mgr.open_url("https://music.youtube.com/watch?v=abc", "google-chrome")
    assert mgr.stack_size == 3

    # User manually closes B (middle window)
    procs[1]._rc = 0

    # 1st 2-finger close -> closes C (FILO top)
    r1 = mgr.close_last_tab()
    assert r1.status == "closed"
    assert procs[2].terminated is True
    assert procs[1].terminated is False
    assert procs[0].terminated is False

    # 2nd 2-finger close -> skips manually closed B and closes A!
    r2 = mgr.close_last_tab()
    assert r2.status == "closed"
    assert procs[1].terminated is False
    assert procs[0].terminated is True

    # 3rd 2-finger close -> stack empty, does nothing
    r3 = mgr.close_last_tab()
    assert r3.status == "none"


def test_managed_fallback_does_nothing_if_user_already_closed_window() -> None:
    proc = _FakeProc(already_exited=True)

    mgr = ManagedTabManager(
        bridge=BrowserTabBridge(port=0),
        which=lambda name: f"/usr/bin/{name}" if name == "firefox" else None,
        popen=lambda _argv, **_kw: proc,
    )
    mgr.open_url("https://www.youtube.com/watch?v=abc12345678", "firefox")
    res = mgr.close_last_tab()
    assert res.ok is True
    assert res.status == "already_closed"
    assert proc.terminated is False


def test_extension_bridge_filo_stack_closes_only_app_tabs_in_lifo_order() -> None:
    bridge = BrowserTabBridge(host="127.0.0.1", port=0)
    assert bridge.start() is True
    mgr = ManagedTabManager(bridge=bridge)

    # Tab 1 belongs to the user; app will open tabs 10, 20, 30
    state: dict[str, object] = {
        "next_id": 10,
        "stack": [],
        "open_tabs": {1},
        "closed_ids": [],
    }
    stop_sim = threading.Event()

    def simulated_extension() -> None:
        base = f"http://127.0.0.1:{bridge.port}"
        while not stop_sim.is_set():
            try:
                req = urllib.request.Request(
                    f"{base}/poll",
                    headers={"X-Browser": "Chrome", "X-Ext-Version": "0.2.0", "X-Instance-ID": "chrome"},
                )
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    cmd = json.loads(resp.read().decode("utf-8"))
            except Exception:
                continue

            action = cmd.get("action")
            stack: list[int] = state["stack"]  # type: ignore[assignment]
            open_tabs: set[int] = state["open_tabs"]  # type: ignore[assignment]
            closed_ids: list[int] = state["closed_ids"]  # type: ignore[assignment]

            if action == "open":
                tid = int(state["next_id"])
                state["next_id"] = tid + 10
                open_tabs.add(tid)
                stack.append(tid)
                ack = {
                    "id": cmd["id"],
                    "ok": True,
                    "status": "opened",
                    "tabId": tid,
                    "remaining": len(stack),
                }
            elif action == "close":
                explicit_id = cmd.get("tabId")
                assert isinstance(explicit_id, int), "Python should send explicit tabId from FILO stack"
                if explicit_id in open_tabs:
                    open_tabs.remove(explicit_id)
                    closed_ids.append(explicit_id)
                    ack = {
                        "id": cmd["id"],
                        "ok": True,
                        "status": "closed",
                        "tabId": explicit_id,
                    }
                else:
                    ack = {
                        "id": cmd["id"],
                        "ok": True,
                        "status": "already_closed",
                        "tabId": explicit_id,
                    }
            else:
                continue

            post_req = urllib.request.Request(
                f"{base}/ack",
                data=json.dumps(ack).encode("utf-8"),
                headers={"Content-Type": "application/json", "X-Instance-ID": "chrome"},
                method="POST",
            )
            urllib.request.urlopen(post_req, timeout=2.0).read()

    t = threading.Thread(target=simulated_extension, daemon=True)
    t.start()
    try:
        for _ in range(30):
            if bridge.is_extension_connected:
                break
            time.sleep(0.05)
        assert bridge.is_extension_connected is True

        # App opens tabs 10, 20, 30
        assert mgr.open_url("https://g1.globo.com", "google-chrome").status == "opened"
        assert mgr.open_url("https://www.r7.com", "google-chrome").status == "opened"
        assert mgr.open_url("https://music.youtube.com/watch?v=x", "google-chrome").status == "opened"

        # User manually closes tab 20
        state["open_tabs"].remove(20)  # type: ignore[union-attr]

        # 1st close -> closes 30 (FILO top)
        r1 = mgr.close_last_tab()
        assert r1.status == "closed"
        assert state["closed_ids"] == [30]

        # 2nd close -> skips manually closed 20 and closes 10
        r2 = mgr.close_last_tab()
        assert r2.status == "closed"
        assert state["closed_ids"] == [30, 10]

        # 3rd close -> no app tabs left; does NOT touch user's tab 1!
        r3 = mgr.close_last_tab()
        assert r3.status in ("already_closed", "none")
        assert 1 in state["open_tabs"]  # type: ignore[operator]
        assert state["closed_ids"] == [30, 10]
    finally:
        stop_sim.set()
        mgr.stop()
        t.join(timeout=2.0)


def test_extension_bridge_spotify_web_connect_media_fallback() -> None:
    """When D-Bus MPRIS has no active player, GestureService falls back to Spotify Web via extension."""
    from hand_mpris.config import AppConfig
    from hand_mpris.mpris import ActionResult
    from hand_mpris.service import GestureService

    bridge = BrowserTabBridge(host="127.0.0.1", port=0)
    assert bridge.start() is True
    mgr = ManagedTabManager(bridge=bridge)

    received_media: list[str] = []
    stop_sim = threading.Event()

    def simulated_extension() -> None:
        base = f"http://127.0.0.1:{bridge.port}"
        while not stop_sim.is_set():
            try:
                req = urllib.request.Request(
                    f"{base}/poll",
                    headers={
                        "X-Browser": "Chrome",
                        "X-Ext-Version": "0.2.1",
                        "X-Spotify-Web": "1",
                        "X-Instance-ID": "chrome",
                    },
                )
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    cmd = json.loads(resp.read().decode("utf-8"))
            except Exception:
                continue

            if cmd.get("action") == "media":
                media_cmd = str(cmd.get("command", ""))
                received_media.append(media_cmd)
                ack = {
                    "id": cmd["id"],
                    "ok": True,
                    "status": "ok",
                    "detail": f"{media_cmd.capitalize()} → Spotify Web",
                }
                post_req = urllib.request.Request(
                    f"{base}/ack",
                    data=json.dumps(ack).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Instance-ID": "chrome"},
                    method="POST",
                )
                urllib.request.urlopen(post_req, timeout=2.0).read()

    t = threading.Thread(target=simulated_extension, daemon=True)
    t.start()
    try:
        for _ in range(30):
            if mgr.has_spotify_web_tab:
                break
            time.sleep(0.05)
        assert mgr.has_spotify_web_tab is True

        class _NoMprisController:
            def play(self, _pref=""):
                return ActionResult(False, "Play", "", "No active MPRIS media player found")

            def pause(self, _pref=""):
                return ActionResult(False, "Pause", "", "No active MPRIS media player found")

            def next_track(self, _pref=""):
                return ActionResult(False, "Next", "", "No active MPRIS media player found")

            def previous_track(self, _pref=""):
                return ActionResult(False, "Previous", "", "No active MPRIS media player found")

        svc = GestureService(config=AppConfig(), mpris=_NoMprisController())  # type: ignore[arg-type]
        svc._voice._tab_manager = mgr

        r_pause = svc._dispatch_playback_action("pause", AppConfig())
        r_next = svc._dispatch_playback_action("next", AppConfig())

        assert r_pause.ok is True
        assert r_pause.player_name == "Spotify Web"
        assert r_next.ok is True
        assert r_next.player_name == "Spotify Web"
        assert received_media == ["pause", "next"]
    finally:
        stop_sim.set()
        mgr.stop()
        t.join(timeout=2.0)


def test_extension_close_retains_entry_on_disconnect_timeout_and_error() -> None:
    bridge = BrowserTabBridge(port=0)
    mgr = ManagedTabManager(bridge=bridge)
    mgr._tab_stack.append(("extension", ("chrome", 42), None))

    assert not mgr.close_last_tab().ok
    assert mgr.stack_size == 1

    bridge._last_poll_ts = time.monotonic()
    bridge.send_command = lambda *args, **kwargs: None  # type: ignore[method-assign]
    assert not mgr.close_last_tab().ok
    assert mgr.stack_size == 1

    bridge.send_command = lambda *args, **kwargs: {"ok": False, "status": "error"}  # type: ignore[method-assign]
    assert not mgr.close_last_tab().ok
    assert mgr.stack_size == 1

    bridge.send_command = lambda *args, **kwargs: {"ok": True, "status": "closed"}  # type: ignore[method-assign]
    assert mgr.close_last_tab().status == "closed"
    assert mgr.stack_size == 0


def test_bridge_routes_commands_to_owning_extension() -> None:
    bridge = BrowserTabBridge(port=0)
    bridge._POLL_HOLD_SEC = 0.3
    assert bridge.start()
    base = f"http://127.0.0.1:{bridge.port}"

    def poll(instance: str) -> dict:
        req = urllib.request.Request(f"{base}/poll", headers={"X-Instance-ID": instance})
        with urllib.request.urlopen(req, timeout=2) as response:
            return json.load(response)

    try:
        poll("chrome")
        poll("firefox")
        result: list[dict | None] = []
        sender = threading.Thread(
            target=lambda: result.append(bridge.send_command("close", {"tabId": 10}, timeout=2, instance_id="chrome"))
        )
        sender.start()
        assert poll("firefox")["action"] == "noop"
        cmd = poll("chrome")
        assert cmd["action"] == "close"
        assert cmd["tabId"] == 10
        ack = json.dumps({"id": cmd["id"], "ok": True, "status": "closed"}).encode()
        wrong = urllib.request.Request(
            f"{base}/ack", data=ack,
            headers={"Content-Type": "application/json", "X-Instance-ID": "firefox"},
        )
        urllib.request.urlopen(wrong, timeout=2).close()
        assert sender.is_alive()
        right = urllib.request.Request(
            f"{base}/ack", data=ack,
            headers={"Content-Type": "application/json", "X-Instance-ID": "chrome"},
        )
        urllib.request.urlopen(right, timeout=2).close()
        sender.join(timeout=2)
        assert result[0]["instanceId"] == "chrome"
    finally:
        bridge.stop()


def test_identical_tab_ids_in_different_instances_are_tracked_separately() -> None:
    bridge = BrowserTabBridge(port=0)
    bridge._last_poll_ts = time.monotonic()
    mgr = ManagedTabManager(bridge=bridge)
    owners = iter(("chrome", "firefox"))
    closed: list[tuple[str, int]] = []

    def send(action, payload=None, timeout=2.5, instance_id=None):
        if action == "open":
            return {"ok": True, "tabId": 10, "instanceId": next(owners)}
        closed.append((instance_id, payload["tabId"]))
        return {"ok": True, "status": "closed"}

    bridge.send_command = send  # type: ignore[method-assign]
    assert mgr.open_url("https://example.com").ok
    assert mgr.open_url("https://example.org").ok
    assert mgr.stack_size == 2
    assert mgr.close_last_tab().ok
    assert mgr.close_last_tab().ok
    assert closed == [("firefox", 10), ("chrome", 10)]


def test_bridge_security_blocks_web_origins_dns_rebinding_and_oversized_ack() -> None:
    bridge = BrowserTabBridge(host="127.0.0.1", port=0)
    assert bridge.start() is True
    base = f"http://127.0.0.1:{bridge.port}"
    try:
        # 1. Arbitrary web page Origin must be rejected with 403
        req_web = urllib.request.Request(f"{base}/health", headers={"Origin": "https://evil.example"})
        with pytest.raises(urllib.error.HTTPError) as exc_web:
            urllib.request.urlopen(req_web, timeout=2)
        assert exc_web.value.code == 403

        # 2. DNS rebinding forged Host header must be rejected with 403
        conn = http.client.HTTPConnection("127.0.0.1", bridge.port, timeout=2)
        conn.putrequest("GET", "/health", skip_host=True)
        conn.putheader("Host", f"evil.example:{bridge.port}")
        conn.endheaders()
        resp = conn.getresponse()
        assert resp.status == 403
        conn.close()

        # 3. Valid browser extension Origin succeeds and echoes exact Origin (never "*")
        ext_origin = "chrome-extension://abcdefghijklmnop"
        req_ext = urllib.request.Request(f"{base}/health", headers={"Origin": ext_origin})
        with urllib.request.urlopen(req_ext, timeout=2) as ok_resp:
            assert ok_resp.status == 200
            assert ok_resp.headers.get("Access-Control-Allow-Origin") == ext_origin
            assert ok_resp.headers.get("Cache-Control") == "no-store"

        # 4. Oversized /ack POST (>64 KB) must be rejected with 413 Payload Too Large
        big_body = b"{" + b" " * 70_000 + b"}"
        req_big = urllib.request.Request(
            f"{base}/ack",
            data=big_body,
            headers={"Content-Type": "application/json", "X-Instance-ID": "chrome"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_big:
            urllib.request.urlopen(req_big, timeout=2)
        assert exc_big.value.code == 413
    finally:
        bridge.stop()


def test_open_url_rejects_unsafe_url_schemes() -> None:
    mgr = ManagedTabManager(bridge=BrowserTabBridge(port=0))
    assert is_safe_http_url("https://music.youtube.com") is True
    assert is_safe_http_url("http://example.com") is True
    for bad in ("javascript:alert(1)", "file:///etc/passwd", "chrome://settings", "data:text/html,hi", ""):
        assert is_safe_http_url(bad) is False
        res = mgr.open_url(bad)
        assert res.ok is False
        assert res.status == "error"
    assert mgr.stack_size == 0


