# Security & Privacy Policy

## Local-First Privacy Architecture

Hand MPRIS uses your webcam and (optionally) microphone, so privacy is built into the core design:

- **100% Local Video Processing**: Webcam frames are processed strictly in memory via MediaPipe on your computer. No video or image ever leaves your machine (except photos you explicitly save locally in Picture Mode).
- **Offline Speech Option**: When **Auto-Detect Language (Local Whisper)** is enabled, speech transcription runs 100% locally on your CPU via `faster-whisper`. Only the optional **Manual Speech Language** mode sends audio snippets to Google's speech endpoint via `SpeechRecognition`.
- **Loopback-Only Browser Bridge**: The companion extension HTTP bridge binds strictly to `127.0.0.1:38471` (localhost only — never exposed to your LAN or internet) and tracks only tabs explicitly opened by Hand MPRIS.
- **No Telemetry or Analytics**: Hand MPRIS collects zero usage metrics, crash reports, or tracking data.

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `1.0.x` | Yes |
| `< 1.0.0` | No (please upgrade to `1.0.0`) |

## Reporting a Vulnerability

If you discover a security vulnerability (for example in the localhost browser bridge, extension message handling, or path handling), please **do not** open a public issue with exploit details.

Instead, report it privately via **GitHub Security Advisories** on the repository (`Security → Advisories → Report a vulnerability`) or contact the maintainer directly. We will acknowledge reports promptly and coordinate a fix.
