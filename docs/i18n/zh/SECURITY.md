🌐 **语言：** [English](../../../SECURITY.md) · [Português (BR)](../pt-br/SECURITY.md) · [Español](../es/SECURITY.md) · [Deutsch](../de/SECURITY.md) · [Français](../fr/SECURITY.md) · [日本語](../ja/SECURITY.md) · **中文** · [Русский](../ru/SECURITY.md)

# 安全与隐私政策

## 本地优先的隐私架构

Hand MPRIS 会使用你的摄像头、（可选的）麦克风以及桌面输入控制，因此隐私保护与纵深防御从一开始便深植于架构设计之中：

- **100% 本地视频处理**：摄像头帧严格通过 MediaPipe 在你本机内存中完成处理。绝没有任何视频或图像会离开你的电脑（除非你在拍照模式下主动保存至本地“图片”文件夹）。关闭总开关后会立即释放摄像头设备。
- **零遥测与零分析**：Hand MPRIS 不收集任何使用统计、崩溃报告、广告标识符或追踪数据。
- **离线识别与在线查询清晰隔离**：本地识别能力（手部追踪、手势识别、虚拟鼠标与本地 Whisper 语音转文字）与用于解析你明确要求打开的媒体或网站的可选在线服务严格分离。

---

## 离线与在线数据流

| 组件 | 离线 / 本地 | 网络 / 在线行为 |
| :--- | :---: | :--- |
| **摄像头与手部追踪（`MediaPipe`）** | ✅ 100% 本地 | 无（完成一次性带校验的模型下载后） |
| **MPRIS / Windows 媒体 / 音量 / 虚拟鼠标 / 定时拍照** | ✅ 100% 本地 | 无 |
| **语音转文字 — 自动检测语言（`faster-whisper`）** | ✅ 100% 本地 CPU | 无（完成可选的 HuggingFace 模型下载后） |
| **语音转文字 — 手动语言（`SpeechRecognition`）** | — | 当用户手动选择非 Whisper 模式时，将简短录音片段发送至 Google Speech Recognition API |
| **语音意图解析** *（仅当用户请求在线内容时）* | — | 调用 YouTube Music（`ytmusicapi`）、YouTube 搜索、Wikidata（`P856` 官方网站），或在浏览器中打开 Google / DuckDuckGo |
| **配套浏览器扩展桥接** | ✅ 仅限本机回环 | Localhost HTTP 严格绑定至 `127.0.0.1:38471` |

---

## 首次运行模型下载与校验和验证

1. **MediaPipe Hand Landmarker（`hand_landmarker.task`，约 7.5 MB）**
   - **触发时机**：仅在首次运行且本地尚不存在该文件（`assets/hand_landmarker.task` 或用户应用数据目录）时自动下载。
   - **下载地址**：`https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
   - **完整性校验**：在每次追踪器初始化时（`src/hand_mpris/tracker.py` → `src/hand_mpris/resources.py`），无论是新下载的文件还是本地已缓存的文件，都会严格比对固定的 **SHA-256** 摘要值：
     ```text
     fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1
     ```
     若下载或缓存的文件未能通过 SHA-256 校验，系统会立即删除任何临时文件并拒绝加载未验证的模型（若开启自动下载则重新拉取已校验副本，否则直接安全失败）。
2. **可选本地 Whisper 模型（`base` 约 145 MB 或 `small` 约 460 MB）**
   - **触发时机**：仅当用户启用语音助手并勾选 **自动检测语言（本地 Whisper）** 时下载。
   - **下载地址**：通过 `faster-whisper` / HuggingFace Hub 下载并缓存于本地（`huggingface_hub` 通过 LFS SHA-256 哈希保障文件完整性）。

---

## 本地回环浏览器桥接安全控制

配套浏览器扩展通过 `http://127.0.0.1:38471` 与 Hand MPRIS 通信。经独立安全加固审查后，`src/hand_mpris/tab_manager.py` 与 `browser_extension/background.js` 强制执行以下控制措施：

1. **仅绑定本机回环**：HTTP 服务器严格绑定在 `127.0.0.1`，绝不向局域网或互联网暴露。
2. **防 DNS 重绑定保护（`Host` 头校验）**：每个请求都必须携带匹配 `127.0.0.1` 或 `localhost`（可带端口）的 `Host` 请求头。携带其他任意 `Host` 头的请求均返回 `403 Forbidden` 拒绝。
3. **仅限扩展的 `Origin` 策略（禁用通配符 CORS）**：**绝不**返回通配符 `Access-Control-Allow-Origin: *`。任何携带普通网页 `Origin`（如 `https://evil.example`）的请求都会被以 `403 Forbidden` 拒绝。仅接受浏览器扩展来源（`chrome-extension://`、`moz-extension://`、`safari-web-extension://`、`extension://`），并回显该来源同时附带 `Vary: Origin` 与 `Cache-Control: no-store`。
4. **请求体大小上限与结构校验**：`POST /ack` 严格限制 `Content-Length` 不超过 `64 KB`（`65,536` 字节，超限返回 `413 Payload Too Large`），且载荷必须是合法的 JSON 对象。
5. **URL 协议白名单与归属隔离**：
   - `ManagedTabManager.open_url()` 与 `browser_extension/background.js` 均仅接受 `http://` 和 `https://` 协议的 URL（拒绝 `file://`、`javascript:`、`chrome://`、`data:` 等危险协议）。
   - 指令按浏览器实例通过 `X-Instance-ID` 精准路由，且 `close` 指令只会关闭由 Hand MPRIS 明确打开并追踪的标签页——绝不关闭用户自行打开的标签页。

---

## 支持的版本

| 版本 | 是否受支持 |
| :--- | :--- |
| `1.1.x` *（当前版本：`v1.1.1`）* | 是 |
| `1.0.x` | 仅提供安全修复 |
| `< 1.0.0` | 否（请升级至 `1.1.x`） |

## 报告安全漏洞

如果你发现了安全漏洞（例如在本地回环浏览器桥接、扩展消息处理、模型下载校验或路径处理等方面），请**不要**在公开 Issue 中披露漏洞利用细节。

请改为通过本仓库的 **GitHub Security Advisories**（`Security → Advisories → Report a vulnerability`）私密报告，或直接联系维护者。我们将及时确认回复并协调修复。
