// Hand MPRIS Tab Bridge v1.1.1 (Chrome & Firefox Manifest V3)
// 1. Supports explicit tabId closing driven by Python's authoritative FILO stack
//    (with backup stack in storage.session), never touching user tabs.
// 2. Controls open.spotify.com tabs directly (Play/Pause/Next/Previous) as a
//    fallback when Spotify Connect streams to another device and Chrome/Firefox
//    unregisters its D-Bus MPRIS2 / Windows media session.

const BRIDGE_BASE = "http://127.0.0.1:38471";
const EXT_VERSION = "1.1.1";
const STORAGE_KEY = "handMprisOpenedTabStack";
const INSTANCE_KEY = "handMprisInstanceId";
const SPOTIFY_URL_PATTERN = "https://open.spotify.com/*";
const api = globalThis.browser || globalThis.chrome;

let polling = false;
let fallbackStack = [];
let instanceId = "";

async function getInstanceId() {
  if (!instanceId) {
    const data = await api.storage.local.get(INSTANCE_KEY);
    instanceId = data[INSTANCE_KEY] || crypto.randomUUID();
    if (!data[INSTANCE_KEY]) await api.storage.local.set({ [INSTANCE_KEY]: instanceId });
  }
  return instanceId;
}

function detectBrowserName() {
  const ua = (navigator.userAgent || "").toLowerCase();
  if (ua.includes("firefox")) return "Firefox";
  if (ua.includes("edg/")) return "Edge";
  if (ua.includes("opr/") || ua.includes("opera")) return "Opera";
  if (ua.includes("vivaldi")) return "Vivaldi";
  if (ua.includes("chrome")) return "Chrome";
  return "Browser";
}

async function getTabStack() {
  try {
    if (api.storage && api.storage.session) {
      const data = await api.storage.session.get(STORAGE_KEY);
      if (Array.isArray(data[STORAGE_KEY])) {
        fallbackStack = data[STORAGE_KEY].filter((id) => typeof id === "number");
        return [...fallbackStack];
      }
      return [];
    }
  } catch (_err) {
    // Fallback to in-memory stack
  }
  return [...fallbackStack];
}

async function setTabStack(stack) {
  fallbackStack = stack.filter((id) => typeof id === "number");
  try {
    if (api.storage && api.storage.session) {
      await api.storage.session.set({ [STORAGE_KEY]: fallbackStack });
    }
  } catch (_err) {
    // Ignore storage errors
  }
}

async function findSpotifyWebTab() {
  try {
    const tabs = await api.tabs.query({ url: [SPOTIFY_URL_PATTERN] });
    if (!tabs || tabs.length === 0) return null;
    // Prefer an active tab, then an audible tab, else the first open Spotify tab
    return (
      tabs.find((t) => t.active) ||
      tabs.find((t) => t.audible) ||
      tabs[0]
    );
  } catch (_err) {
    return null;
  }
}

// Injected directly into an open.spotify.com tab on demand (works even during Spotify Connect)
function executeSpotifyWebControl(action) {
  const playPauseBtn = document.querySelector('button[data-testid="control-button-playpause"]');
  const nextBtn = document.querySelector('button[data-testid="control-button-skip-forward"]');
  const prevBtn = document.querySelector('button[data-testid="control-button-skip-back"]');

  const getLabel = (el) =>
    ((el && (el.getAttribute("aria-label") || el.getAttribute("title") || el.textContent)) || "")
      .trim()
      .toLowerCase();

  if (action === "play" || action === "pause") {
    if (!playPauseBtn) {
      return { ok: false, status: "no_controls", detail: "Spotify Web player controls not found" };
    }
    const label = getLabel(playPauseBtn);
    const isPlaying = /\b(pause|pausar|pausieren|mettre en pause|detener)\b|一時停止|暂停|пауза/i.test(label);
    const isPaused = /\b(play|tocar|reproduzir|reproducir|abspielen|lecture)\b|再生|播放|воспроизвести/i.test(label);

    if (action === "play") {
      if (isPlaying && !isPaused) {
        return { ok: true, status: "ok", detail: "Play → Spotify Web (already playing)" };
      }
      playPauseBtn.click();
      return { ok: true, status: "ok", detail: "Play → Spotify Web" };
    }

    if (action === "pause") {
      if (isPaused && !isPlaying) {
        return { ok: true, status: "ok", detail: "Pause → Spotify Web (already paused)" };
      }
      playPauseBtn.click();
      return { ok: true, status: "ok", detail: "Pause → Spotify Web" };
    }
  }

  if (action === "next") {
    if (!nextBtn) {
      return { ok: false, status: "no_controls", detail: "Spotify Web Next button not found" };
    }
    nextBtn.click();
    return { ok: true, status: "ok", detail: "Next → Spotify Web" };
  }

  if (action === "previous") {
    if (!prevBtn) {
      return { ok: false, status: "no_controls", detail: "Spotify Web Previous button not found" };
    }
    prevBtn.click();
    return { ok: true, status: "ok", detail: "Previous → Spotify Web" };
  }

  return { ok: false, status: "unsupported", detail: `Unsupported action: ${action}` };
}

async function handleSpotifyMediaCommand(cmd) {
  const action = String(cmd.command || "").toLowerCase();
  const tab = await findSpotifyWebTab();
  if (!tab || typeof tab.id !== "number") {
    await sendAck({
      id: cmd.id,
      ok: false,
      status: "no_tab",
      detail: "No Spotify Web tab open",
    });
    return;
  }

  try {
    const results = await api.scripting.executeScript({
      target: { tabId: tab.id },
      func: executeSpotifyWebControl,
      args: [action],
    });
    const outcome = results && results[0] && results[0].result;
    if (outcome && outcome.ok) {
      await sendAck({
        id: cmd.id,
        ok: true,
        status: outcome.status || "ok",
        detail: outcome.detail || `${action} → Spotify Web`,
      });
    } else {
      await sendAck({
        id: cmd.id,
        ok: false,
        status: (outcome && outcome.status) || "error",
        detail: (outcome && outcome.detail) || "Spotify Web control failed",
      });
    }
  } catch (err) {
    await sendAck({
      id: cmd.id,
      ok: false,
      status: "error",
      detail: `Spotify Web script error: ${String(err)}`,
    });
  }
}

// Immediately prune any tracked tab the user closes manually
api.tabs.onRemoved.addListener(async (removedTabId) => {
  const stack = await getTabStack();
  const next = stack.filter((id) => id !== removedTabId);
  if (next.length !== stack.length) {
    await setTabStack(next);
  }
});

async function sendAck(payload) {
  try {
    await fetch(`${BRIDGE_BASE}/ack`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Instance-ID": await getInstanceId() },
      body: JSON.stringify(payload),
    });
  } catch (_err) {
    // Bridge may have stopped
  }
}

async function handleCommand(cmd) {
  if (!cmd || !cmd.action || cmd.action === "noop") {
    return;
  }

  if (cmd.action === "media") {
    await handleSpotifyMediaCommand(cmd);
    return;
  }

  if (cmd.action === "open" && typeof cmd.url === "string") {
    const cleanUrl = cmd.url.trim();
    if (!/^https?:\/\//i.test(cleanUrl)) {
      await sendAck({ id: cmd.id, ok: false, status: "error", error: "blocked_url_scheme" });
      return;
    }
    try {
      const tab = await api.tabs.create({ url: cleanUrl, active: true });
      if (tab && typeof tab.id === "number") {
        const stack = await getTabStack();
        const deduped = stack.filter((id) => id !== tab.id);
        deduped.push(tab.id);
        await setTabStack(deduped);
        await sendAck({
          id: cmd.id,
          ok: true,
          status: "opened",
          tabId: tab.id,
          remaining: deduped.length,
        });
      } else {
        await sendAck({ id: cmd.id, ok: false, status: "error" });
      }
    } catch (err) {
      await sendAck({ id: cmd.id, ok: false, status: "error", error: String(err) });
    }
    return;
  }

  if (cmd.action === "close") {
    // Mode A: Explicit tabId provided by Python's authoritative FILO stack
    if (typeof cmd.tabId === "number") {
      const targetId = cmd.tabId;
      const stack = await getTabStack();
      if (!stack.includes(targetId)) {
        await sendAck({ id: cmd.id, ok: true, status: "already_closed", tabId: targetId });
        return;
      }
      const nextStack = stack.filter((id) => id !== targetId);
      try {
        await api.tabs.get(targetId);
      } catch (err) {
        try {
          const tabs = await api.tabs.query({});
          if (!tabs.some((tab) => tab.id === targetId)) {
            await setTabStack(nextStack);
            await sendAck({
              id: cmd.id,
              ok: true,
              status: "already_closed",
              tabId: targetId,
              remaining: nextStack.length,
            });
            return;
          }
        } catch (_queryErr) {
          // A failed lookup does not confirm that the tab was closed.
        }
        await sendAck({ id: cmd.id, ok: false, status: "error", error: String(err) });
        return;
      }
      try {
        await api.tabs.remove(targetId);
        await setTabStack(nextStack);
        await sendAck({
          id: cmd.id,
          ok: true,
          status: "closed",
          tabId: targetId,
          remaining: nextStack.length,
        });
      } catch (err) {
        await sendAck({ id: cmd.id, ok: false, status: "error", error: String(err) });
      }
      return;
    }

    // Mode B: Fallback pop from extension's own FILO stack
    const stack = await getTabStack();
    while (stack.length > 0) {
      const targetId = stack.pop();
      await setTabStack(stack);
      try {
        await api.tabs.get(targetId);
        await api.tabs.remove(targetId);
        await sendAck({
          id: cmd.id,
          ok: true,
          status: "closed",
          tabId: targetId,
          remaining: stack.length,
        });
        return;
      } catch (_err) {
        // Tab was already closed manually; keep popping next app-opened tab
      }
    }

    await setTabStack([]);
    await sendAck({
      id: cmd.id,
      ok: true,
      status: "already_closed",
      remaining: 0,
    });
  }
}

async function pollLoop() {
  if (polling) return;
  polling = true;
  const browserName = detectBrowserName();

  try {
    while (true) {
      try {
        const spotifyTab = await findSpotifyWebTab();
        const resp = await fetch(`${BRIDGE_BASE}/poll`, {
          method: "GET",
          headers: {
            "X-Browser": browserName,
            "X-Ext-Version": EXT_VERSION,
            "X-Spotify-Web": spotifyTab ? "1" : "0",
            "X-Instance-ID": await getInstanceId(),
          },
        });
        if (resp.ok) {
          const cmd = await resp.json();
          await handleCommand(cmd);
        } else {
          await new Promise((r) => setTimeout(r, 2000));
        }
      } catch (_err) {
        // Hand MPRIS is not running yet; retry gently every 2.5s
        await new Promise((r) => setTimeout(r, 2500));
      }
    }
  } finally {
    polling = false;
  }
}

// Keepalive alarm ensures Chrome MV3 service worker reconnects automatically
if (api.alarms) {
  api.alarms.create("hand-mpris-keepalive", { periodInMinutes: 0.5 });
  api.alarms.onAlarm.addListener((alarm) => {
    if (alarm.name === "hand-mpris-keepalive") {
      pollLoop();
    }
  });
}

api.runtime.onStartup.addListener(() => pollLoop());
api.runtime.onInstalled.addListener(() => pollLoop());
pollLoop();
