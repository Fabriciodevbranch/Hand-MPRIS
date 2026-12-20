🌐 **Languages:** **English** · [Português (BR)](docs/i18n/pt-br/SECURITY.md) · [Español](docs/i18n/es/SECURITY.md) · [Deutsch](docs/i18n/de/SECURITY.md) · [Français](docs/i18n/fr/SECURITY.md) · [日本語](docs/i18n/ja/SECURITY.md) · [中文](docs/i18n/zh/SECURITY.md) · [Русский](docs/i18n/ru/SECURITY.md)

# Security & Privacy Policy

## Local-First Privacy Architecture

Hand MPRIS uses your webcam, (optionally) microphone, and desktop input controls, so privacy and defense-in-depth are built directly into its architecture:

- **100% Local Video Processing**: Webcam frames are processed strictly in memory via MediaPipe on your computer. No video or image ever leaves your machine (except photos you explicitly save to your local Pictures folder in Picture Mode). Turning the master switch off immediately releases the camera device.
- **Zero Telemetry or Analytics**: Hand MPRIS collects zero usage metrics, crash reports, advertising IDs, or tracking data.
- **Clear Separation Between Offline Recognition and Online Lookup**: Local recognition (hand tracking, gesture recognition, virtual mouse, and Local Whisper speech-to-text) is cleanly separated from optional online services that resolve media or websites you explicitly ask to open.

---

## Offline vs. Online Data Flow

| Component | Offline / Local | Network / Online Behavior |
| :--- | :---: | :--- |
| **Webcam & Hand Tracking (`MediaPipe`)** | ✅ 100% local | None (after one-time verified model download) |
| **MPRIS / Windows Media / Volume / Virtual Mouse / Picture Timer** | ✅ 100% local | None |
| **Voice STT — Auto-Detect Language (`faster-whisper`)** | ✅ 100% local CPU | None (after optional HuggingFace model download) |
| **Voice STT — Manual Language (`SpeechRecognition`)** | — | Sends short recorded audio clip to Google Speech Recognition API when user manually selects non-Whisper mode |
| **Voice Intent Resolution** *(only when user requests online content)* | — | Calls YouTube Music (`ytmusicapi`), YouTube search, Wikidata (`P856` official website), or opens Google / DuckDuckGo in your browser |
| **Companion Browser Extension Bridge** | ✅ Loopback only | Localhost HTTP strictly bound to `127.0.0.1:38471` |

---

## First-Run Model Downloads & Checksum Verification

1. **MediaPipe Hand Landmarker (`hand_landmarker.task`, ~7.5 MB)**
   - **When**: Downloaded automatically on first run only if not already present locally (`assets/hand_landmarker.task` or your user app data directory).
   - **Source**: `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
   - **Integrity Check**: Verified against the pinned **SHA-256** digest on every tracker initialization (`src/hand_mpris/tracker.py` → `src/hand_mpris/resources.py`), for both newly downloaded and existing local/cached files:
     ```text
     fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1
     ```
     If a downloaded or cached file fails SHA-256 verification, any temporary file is deleted immediately and Hand MPRIS refuses to load the unverified model (re-downloading a verified copy when auto-download is enabled, or failing closed when disabled).
2. **Optional Local Whisper Models (`base` ~145 MB or `small` ~460 MB)**
   - **When**: Downloaded only if the user enables the Voice Assistant with **Auto-Detect Language (Local Whisper)**.
   - **Source**: Downloaded and cached locally via `faster-whisper` / HuggingFace Hub (`huggingface_hub` manages file integrity via LFS SHA-256 hashes).

---

## Localhost Browser Bridge Security Controls

The companion browser extension communicates with Hand MPRIS over `http://127.0.0.1:38471`. An independent security hardening pass enforces the following controls in `src/hand_mpris/tab_manager.py` and `browser_extension/background.js`:

1. **Loopback-Only Bind**: The HTTP server binds strictly to `127.0.0.1` — it is never reachable from your LAN or the internet.
2. **DNS Rebinding Protection (`Host` Validation)**: Every request must carry a `Host` header matching `127.0.0.1` or `localhost` (with optional port). Requests with any other `Host` header are rejected with `403 Forbidden`.
3. **Extension-Only `Origin` Policy (No Wildcard CORS)**: Wildcard `Access-Control-Allow-Origin: *` is **never** sent. Requests carrying a web page `Origin` (e.g., `https://evil.example`) are rejected with `403 Forbidden`. Only browser extension origins (`chrome-extension://`, `moz-extension://`, `safari-web-extension://`, `extension://`) are accepted and reflected with `Vary: Origin` and `Cache-Control: no-store`.
4. **Request Size Cap & Schema Check**: `POST /ack` enforces a strict `64 KB` (`65,536` bytes) `Content-Length` limit (returning `413 Payload Too Large` on oversized bodies) and requires a JSON object payload.
5. **URL Scheme Validation & Ownership Isolation**:
   - Both `ManagedTabManager.open_url()` and `browser_extension/background.js` accept only `http://` and `https://` URLs (rejecting `file://`, `javascript:`, `chrome://`, `data:`, etc.).
   - Commands are routed per browser instance via `X-Instance-ID`, and `close` only closes tabs explicitly opened and tracked by Hand MPRIS — never user-opened tabs.

---

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `1.1.x` *(current: `v1.1.1`)* | Yes |
| `1.0.x` | Security fixes only |
| `< 1.0.0` | No (please upgrade to `1.1.x`) |

## Reporting a Vulnerability

If you discover a security vulnerability (for example in the localhost browser bridge, extension message handling, model download verification, or path handling), please **do not** open a public issue with exploit details.

Instead, report it privately via **GitHub Security Advisories** on the repository (`Security → Advisories → Report a vulnerability`) or contact the maintainer directly. We will acknowledge reports promptly and coordinate a fix.
