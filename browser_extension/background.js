// Hand MPRIS Tab Bridge (Chrome & Firefox Manifest V3)
// Tracks ONLY the exact tabId opened by Hand MPRIS voice search so raising
// 2 fingers closes that specific tab even if you switched to another tab,
// and does nothing if you already closed it.

const BRIDGE_BASE = "http://127.0.0.1:38471";
const STORAGE_KEY = "handMprisLastTabId";
const api = globalThis.browser || globalThis.chrome;

let polling = false;
let fallbackTabId = null;

function detectBrowserName() {
  const ua = (navigator.userAgent || "").toLowerCase();
  if (ua.includes("firefox")) return "Firefox";
  if (ua.includes("edg/")) return "Edge";
  if (ua.includes("opr/") || ua.includes("opera")) return "Opera";
  if (ua.includes("vivaldi")) return "Vivaldi";
  if (ua.includes("chrome")) return "Chrome";
  return "Browser";
}

async function getLastTabId() {
  try {
    if (api.storage && api.storage.session) {
      const data = await api.storage.session.get(STORAGE_KEY);
      if (typeof data[STORAGE_KEY] === "number") {
        return data[STORAGE_KEY];
      }
      return null;
    }
  } catch (_err) {
    // Fallback to in-memory variable
  }
  return fallbackTabId;
}

async function setLastTabId(tabId) {
  fallbackTabId = typeof tabId === "number" ? tabId : null;
  try {
    if (api.storage && api.storage.session) {
      if (fallbackTabId === null) {
        await api.storage.session.remove(STORAGE_KEY);
      } else {
        await api.storage.session.set({ [STORAGE_KEY]: fallbackTabId });
      }
    }
  } catch (_err) {
    // Ignore storage errors
  }
}

// Clear tracked tabId immediately if the user manually closes that tab
api.tabs.onRemoved.addListener(async (removedTabId) => {
  const lastId = await getLastTabId();
  if (lastId !== null && removedTabId === lastId) {
    await setLastTabId(null);
  }
});

async function sendAck(payload) {
  try {
    await fetch(`${BRIDGE_BASE}/ack`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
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

  if (cmd.action === "open" && typeof cmd.url === "string") {
    try {
      const tab = await api.tabs.create({ url: cmd.url, active: true });
      if (tab && typeof tab.id === "number") {
        await setLastTabId(tab.id);
        await sendAck({ id: cmd.id, ok: true, status: "opened", tabId: tab.id });
      } else {
        await sendAck({ id: cmd.id, ok: false, status: "error" });
      }
    } catch (err) {
      await sendAck({ id: cmd.id, ok: false, status: "error", error: String(err) });
    }
    return;
  }

  if (cmd.action === "close") {
    const lastId = await getLastTabId();
    if (lastId === null) {
      await sendAck({ id: cmd.id, ok: true, status: "already_closed" });
      return;
    }
    try {
      // Verify tab still exists, then close ONLY that exact tabId (even in background)
      await api.tabs.get(lastId);
      await api.tabs.remove(lastId);
      await setLastTabId(null);
      await sendAck({ id: cmd.id, ok: true, status: "closed", tabId: lastId });
    } catch (_err) {
      // Tab was already closed manually -> do nothing!
      await setLastTabId(null);
      await sendAck({ id: cmd.id, ok: true, status: "already_closed" });
    }
  }
}

async function pollLoop() {
  if (polling) return;
  polling = true;
  const browserName = detectBrowserName();

  try {
    while (true) {
      try {
        const resp = await fetch(`${BRIDGE_BASE}/poll`, {
          method: "GET",
          headers: { "X-Browser": browserName },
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
