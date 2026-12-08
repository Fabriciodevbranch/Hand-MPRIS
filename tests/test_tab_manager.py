"""Unit and loopback HTTP tests for ManagedTabManager and BrowserTabBridge."""

from __future__ import annotations

import json
import threading
import time
import urllib.request

from hand_mpris.tab_manager import BrowserTabBridge, ManagedTabManager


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


def test_managed_fallback_opens_closes_and_ignores_already_closed() -> None:
    procs: list[_FakeProc] = []
    launched_argvs: list[list[str]] = []

    def fake_popen(argv, **_kwargs):
        launched_argvs.append(argv)
        p = _FakeProc(already_exited=False)
        procs.append(p)
        return p

    mgr = ManagedTabManager(
        bridge=BrowserTabBridge(port=0),
        which=lambda name: f"/usr/bin/{name}" if name == "google-chrome" else None,
        popen=fake_popen,
    )
    open_res = mgr.open_url("https://www.youtube.com/watch?v=abc12345678", "google-chrome")
    assert open_res.ok is True
    assert open_res.mode == "managed"
    assert any("--user-data-dir=" in a for a in launched_argvs[0])

    # Close while running -> terminates ONLY that managed process
    close_res = mgr.close_last_tab()
    assert close_res.ok is True
    assert close_res.status == "closed"
    assert procs[0].terminated is True

    # Calling close again -> does nothing (already_closed)
    close_again = mgr.close_last_tab()
    assert close_again.ok is True
    assert close_again.status == "already_closed"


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


def test_extension_bridge_opens_and_closes_specific_background_tab() -> None:
    bridge = BrowserTabBridge(host="127.0.0.1", port=0)
    assert bridge.start() is True
    mgr = ManagedTabManager(bridge=bridge)

    state: dict[str, object] = {"last_tab_id": None, "active_tab_id": 1, "closed_ids": []}
    stop_sim = threading.Event()

    def simulated_extension() -> None:
        base = f"http://127.0.0.1:{bridge.port}"
        while not stop_sim.is_set():
            try:
                req = urllib.request.Request(f"{base}/poll", headers={"X-Browser": "Chrome"})
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    cmd = json.loads(resp.read().decode("utf-8"))
            except Exception:
                continue

            action = cmd.get("action")
            if action == "open":
                # Open tab 42, then user switches back to tab 1
                state["last_tab_id"] = 42
                state["active_tab_id"] = 1
                ack = {"id": cmd["id"], "ok": True, "status": "opened", "tabId": 42}
            elif action == "close":
                if state["last_tab_id"] is not None:
                    state["closed_ids"].append(state["last_tab_id"])  # type: ignore[union-attr]
                    state["last_tab_id"] = None
                    ack = {"id": cmd["id"], "ok": True, "status": "closed"}
                else:
                    ack = {"id": cmd["id"], "ok": True, "status": "already_closed"}
            else:
                continue

            post_req = urllib.request.Request(
                f"{base}/ack",
                data=json.dumps(ack).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(post_req, timeout=2.0).read()

    t = threading.Thread(target=simulated_extension, daemon=True)
    t.start()
    try:
        # Wait briefly for simulated extension to connect
        for _ in range(30):
            if bridge.is_extension_connected:
                break
            time.sleep(0.05)
        assert bridge.is_extension_connected is True

        open_res = mgr.open_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "google-chrome")
        assert open_res.ok is True
        assert open_res.mode == "extension"
        assert state["last_tab_id"] == 42

        # Even while user is on tab 1, close_last_tab closes ONLY tab 42
        close_res = mgr.close_last_tab()
        assert close_res.ok is True
        assert close_res.status == "closed"
        assert state["closed_ids"] == [42]
        assert state["active_tab_id"] == 1

        # Calling close again does nothing (already_closed)
        close_again = mgr.close_last_tab()
        assert close_again.ok is True
        assert close_again.status == "already_closed"
        assert state["closed_ids"] == [42]
    finally:
        stop_sim.set()
        mgr.stop()
        t.join(timeout=2.0)
