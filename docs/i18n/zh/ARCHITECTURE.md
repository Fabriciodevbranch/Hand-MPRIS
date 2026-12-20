🌐 **语言：** [English](../../ARCHITECTURE.md) · [Português (BR)](../pt-br/ARCHITECTURE.md) · [Español](../es/ARCHITECTURE.md) · [Deutsch](../de/ARCHITECTURE.md) · [Français](../fr/ARCHITECTURE.md) · [日本語](../ja/ARCHITECTURE.md) · **中文** · [Русский](../ru/ARCHITECTURE.md)

# Hand MPRIS — 架构与技术参考

本文档面向开发者与进阶用户，提供完整的技术参考：平台兼容性矩阵、全量手势对照表、线程与系统架构图、项目目录结构、CLI 命令行选项及配置项说明。

---

## 支持的平台

| 平台 | 状态 | 媒体与音量技术栈 | 虚拟鼠标 |
| :--- | :--- | :--- | :--- |
| **Linux** *（Wayland & X11）* | **已支持** | 原生 D-Bus MPRIS2（`dbus-next`）+ PipeWire（`wpctl`）/ PulseAudio（`pactl`） | `evdev.UInput`（`/dev/uinput`）/ `xdotool`（X11） |
| **Windows** *（Windows 10 & 11）* | **已支持** | Windows GSMTC（`winrt-Windows.Media.Control`）+ Core Audio WASAPI（`pycaw`）/ Win32 媒体键 | 原生 Win32 `user32.SendInput` |
| **macOS** | **计划中（未来版本）** | 计划于未来版本支持 | 计划于未来版本支持 |

---

## 手势参考对照表

### 媒体模式（默认）
| 手势 | 触发条件 | 执行动作 |
| :--- | :--- | :--- |
| **张手 → 握拳** | 在 `1.0s` 内确认完成 `OPEN → CLOSED` | `Pause()` *（Linux MPRIS2 / Windows GSMTC / Spotify Web Connect）* |
| **握拳 → 张手** | 在 `1.0s` 内确认完成 `CLOSED → OPEN` | `Play()` *（Linux MPRIS2 / Windows GSMTC / Spotify Web Connect）* |
| **向左滑动** | 张开手掌，水平锚点位移超过阈值 | `Next()` *（带回弹冷却防误触）* |
| **向右滑动** | 张开手掌，水平锚点位移超过阈值 | `Previous()` *（带回弹冷却防误触）* |
| **上下移动** | 张开手掌 *（当环形音量关闭时）* | 音量 `+step%` / `-step%` *（画面底部 15% 设有防误触保护）* |
| **食指指向并顺/逆时针画圈** *（实验性）* | 开启食指环形音量 | 音量 `+step%`（顺时针）/ `-step%`（逆时针） |
| **单指竖直举起** | 开启语音助手 *（保持静止）* | 打开麦克风并开始录音 |
| **单指 → 握拳** | 正在录制语音时 | 转录语音、解析意图并执行动作 |
| **双指张开** | 开启语音助手 | 弹出并关闭栈顶由应用打开的标签页/窗口（FILO） |

### 鼠标控制模式 *（实验性 — 双手操控）*
| 手势 | 执行动作 |
| :--- | :--- |
| **移动主手** *（右手或左手）* | 移动光标（相对触控板模式或绝对屏幕映射模式） |
| **主手拇指 + 食指捏合画圈** | 左键单击 *（开启拖拽时按住即可拖动）* |
| **主手拇指 + 中指捏合画圈** | 右键单击 |
| **按住副手拇指 + 食指捏合** | 平滑将主手切换为 **2D X & Y 滚动** 直至松开 *（安全结束当前拖拽并重置锚点）* |

### 拍照模式 *（实验性）*
| 手势 | 执行动作 |
| :--- | :--- |
| **张手 → 握拳** | 启动可调倒计时快门（`1`–`15s`，默认 `3s`） |
| **放下手摆好姿势** | 倒计时免提继续并将纯净 JPEG 保存至 `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` |

---

## 系统架构

可编辑的 draw.io 版本位于 [`docs/architecture.drawio`](../../architecture.drawio)。

```mermaid
flowchart LR
    subgraph UI["PySide6 (Qt 6) 主线程 · Linux & Windows"]
        Win["HandMprisWindow\n(多标签宽屏仪表盘)"]
        Dash["dashboard_widgets.py + media_card.py\n(遥测栏 · 实时仪表 · 正在播放 · 音量环 · 自动滚动日志)"]
        Themes["themes.py\n(薰衣草 · 柔粉 · 蓝调 · 橄榄绿与柔紫 · 深色)"]
        About["AboutDialog\n(系统检测 · 致谢 · 法律信息)"]
        Prev["QLabel 预览\n(主题自适应 HUD · 最新帧槽)"]
        Cfg["AppConfig\n(~/.config 或 %APPDATA%)"]
    end

    subgraph Vision["常驻视觉工作线程（可复用 HandTracker）"]
        Cam["CameraCapture\n(V4L2 / DirectShow · Auto/MJPEG/YUYV/YUY2 帧率优先)"]
        Track["HandTracker\n(MediaPipe 双手追踪 · 经 resources.py 全程 SHA-256 校验)"]
        Router["GestureService\n(app_mode 路由器 + 停止时调用 trim_process_memory)"]
        FSM["GestureRecognizer\n(媒体手势 + 环形音量)"]
        MouseT["MouseGestureTracker\n(双手主手光标 + 副手捏合 X/Y 滚动)"]
        PicT["PictureCaptureController\n(张手->握拳倒计时)"]
        Cam --> Track --> Router
        Router --> FSM
        Router --> MouseT
        Router --> PicT
    end

    subgraph Media["跨平台媒体与音频 (asyncio)"]
        LinuxM["Linux: MprisController\n(dbus-next + wpctl / pactl)"]
        WinM["Windows: WindowsMediaController\n(GSMTC + pycaw WASAPI)"]
    end

    subgraph ExpOut["实验性输出模块"]
        MouseOut["MouseInputController\n(Linux uinput/xdotool · Win32 SendInput · ΣΔ 亚像素与滚动)"]
        PicOut["save_picture()\n(XDG / Win32 Pictures/hand_mpris_date/)"]
    end

    subgraph Voice["语音助手与标签页桥接线程"]
        Mic["MicrophoneRecorder\n(pw-record / sounddevice)"]
        STT["手动 SpeechRecognition 或 WhisperAutoSTT\n(8 语种 INT8 · 常驻加载线程 · 停止时自动卸载)"]
        Intent["voice_intents.py\n(多语言意图解析器)"]
        Res["resolvers.py\n(ytmusicapi · YouTube · Wikidata P856 · Google)"]
        Tab["ManagedTabManager\n(FILO 栈 · 加固的 127.0.0.1:38471 桥接)"]
        Mic --> STT --> Intent --> Res --> Tab
    end

    Win -->|"启动 / 停止 / 实时配置与模式切换"| Router
    Router -->|"Qt 信号"| Prev
    Media -->|"正在播放 + 音量"| Dash
    FSM --> Media
    MouseT --> MouseOut
    PicT -->|"原始纯净 BGR 帧"| PicOut
    Intent -.->|"纯语音媒体控制"| Media
    FSM -->|"单指语音 / 双指 FILO 关闭"| Voice
    Media -.->|"Spotify Web Connect"| Tab
    Tab <-->|"长轮询 / Ack（校验 Host/Origin）"| Ext["browser_extension/ (MV3 v1.1.1)\nFILO 标签页 & open.spotify.com"]
```

---

## 生命周期、内存管理与安全加固（v1.1.1）

- **全程强制 MediaPipe SHA-256 校验**：`HandTracker` 在 **每一次** 初始化时都会通过 `resources.py` 强制执行固定的 SHA-256 完整性校验（同时覆盖本地已缓存与新下载的 `hand_landmarker.task` 文件），拒绝加载任何被篡改或损坏的模型。
- **常驻工作线程与开关循环下的平稳内存占用（Flat RSS）**：`GestureService` 在多次 `start()`/`stop()` 循环中复用单个常驻守护视觉线程与延迟初始化的 `HandTracker`（在 `stop()` 时立即释放 `CameraCapture`，仅在 `shutdown()` 时关闭 `HandTracker`），清理预览缓冲区与 `QPixmapCache`，并调用 `platform_info.trim_process_memory()`（Linux 下执行 `malloc_trim(0)` / Windows 下执行 `EmptyWorkingSet`）。
- **Whisper 自动卸载与无竞态模型切换**：`WhisperAutoSTT` 采用单个常驻加载线程、单调递增的代际令牌（generation token）以及严格的加锁顺序（`_load_lock` → `_state_lock`），在服务关闭时自动卸载 Whisper，并在切换模型尺寸（`base` ↔ `small`）时先释放并回收旧模型再分配新模型。
- **加固的本地回环浏览器桥接**：强制仅绑定本地回环地址（`127.0.0.1:38471`）、执行防 DNS 重绑定 `Host` 校验、实施仅限浏览器扩展的 `Origin` 验证（无通配符 CORS）、限制 `64 KB` 请求体上限并进行严格的 `http(s)` URL 协议校验。

---

## 项目结构

```text
Hand-MPRIS/
├── LICENSE                          # MIT 许可证
├── pyproject.toml                   # 跨平台打包配置、PyPI 元数据与 OS 环境标记
├── README.md                        # 访客优先的项目总览与快速安装指南
├── CONTRIBUTING.md                  # 开发环境搭建与 PR 指南
├── CHANGELOG.md                     # 版本发布历史
├── SECURITY.md                      # 隐私保护与漏洞报告政策
├── .github/
│   ├── workflows/ci.yml             # 跨平台 CI (ubuntu-latest & windows-latest)
│   ├── workflows/release.yml        # GitHub Release 二进制与 PyPI 自动化构建
│   └── ISSUE_TEMPLATE/              # Bug 报告与功能请求模板
├── docs/
│   ├── ARCHITECTURE.md              # 本技术参考文档
│   ├── NERD_MATH.md                 # 硬核数学深度解析 (EN)
│   ├── NERD_MATH_pt-br.md           # 硬核数学深度解析 (PT-BR)
│   ├── i18n/                        # 7 种语言本地化文档 (pt-br, es, de, fr, ja, zh, ru)
│   ├── architecture.drawio          # 可编辑的 draw.io 系统架构图
│   └── screenshots/                 # README 演示 GIF 与 5 主题展示图
├── browser_extension/               # Manifest V3 配套浏览器扩展源码副本
├── src/
│   └── hand_mpris/
│       ├── __init__.py              # 包版本号 (__version__ = "1.1.1")
│       ├── main.py                  # CLI 与 GUI 入口点
│       ├── resources.py             # Wheel 内置资源查找与全程 SHA-256 模型校验
│       ├── platform_info.py         # 操作系统检测与原生内存回收 (malloc_trim / EmptyWorkingSet)
│       ├── config.py                # 强类型 AppConfig 与 JSON 持久化
│       ├── camera.py                # Linux V4L2 / Windows DirectShow 多摄像头采集与 Auto/MJPEG/YUYV/YUY2 协商
│       ├── tracker.py               # MediaPipe 双手 HandLandmarker 封装 -> HandFrame（强制 SHA-256 校验）
│       ├── gestures.py              # 尺度不变媒体有限状态机 + 环形音量
│       ├── mouse_gestures.py        # 双手主手光标锚点 + 副手捏合 X/Y 滚动追踪器
│       ├── mouse_controller.py      # 带 ΣΔ 亚像素与滚动累加器的 Linux uinput/xdotool + Win32 SendInput 后端
│       ├── picture_mode.py          # 倒计时快门 + XDG/Win32 图片目录写入
│       ├── mpris.py                 # Linux D-Bus MPRIS2 + wpctl/pactl + 控制器工厂
│       ├── windows_media.py         # Windows GSMTC + WASAPI (pycaw) + 按键回退
│       ├── voice_intents.py         # 8 语言无 LLM 意图解析器
│       ├── resolvers.py             # YouTube Music、YouTube、Wikidata P856、搜索引擎解析
│       ├── voice_search.py          # 跨平台麦克风采集与语音流水线
│       ├── whisper_stt.py           # 离线 8 语言 faster-whisper INT8（常驻加载线程 + 停止自动卸载）
│       ├── tab_manager.py           # 加固的本地回环 HTTP 桥接 (FILO 栈 + Spotify Web Connect)
│       ├── service.py               # 多模式生命周期协调器（常驻工作线程 + 可复用 HandTracker）
│       ├── data/                    # 打包进 Wheel 的静态资源 (icon.png & browser_extension/)
│       └── ui/
│           ├── app.py               # PySide6 QApplication 启动引导
│           ├── themes.py            # 5 款可切换 QSS 主题 (Lavender, Soft Pink, Blue, Olive & Soft Purple, Dark)
│           ├── widgets.py           # 动效开关 ToggleSwitch 与卡片配置行
│           ├── dashboard_widgets.py # 顶部遥测栏、侧边导航栏、实时仪表、自动滚动日志与主题画廊卡片
│           ├── media_card.py        # 实时音频与媒体状态卡片 + 发光环形音量表盘
│           ├── window.py            # 宽屏多标签 PySide6 QMainWindow 主窗口
│           ├── about_dialog.py      # OS 感知的关于对话框 (关于、致谢、法律信息)
│           └── overlay.py           # 主题与模式自适应的 OpenCV HUD 叠加渲染器
└── tests/                           # 覆盖 18 个测试套件的 112 项单元测试
```

---

## CLI 用法与配置项

```bash
# 启动桌面图形界面
hand-mpris

# 直接以指定实验性模式启动
hand-mpris --mode mouse
hand-mpris --mode picture

# 列出可用摄像头或以无界面模式运行
hand-mpris --list-cameras
hand-mpris --headless --camera /dev/video2 --player chrome --debug
```

配置会自动保存至 `~/.config/hand-mpris/config.json`（Linux）或 `%APPDATA%\hand-mpris\config.json`（Windows）：
- **外观（Appearance）**：`ui_theme`（`"lavender"`、`"pink"`、`"blue"`、`"olive"`、`"dark"`）
- **模式与摄像头（Mode & Camera）**：`app_mode`（`"mpris"`、`"mouse"`、`"picture"`）、`service_enabled`、`camera_device`、`camera_format`（`"auto"`、`"mjpeg"`、`"yuyv"`）、`mirror_video`、`show_preview`、`show_tracking_overlay`、`frame_width`、`frame_height`、`target_fps`
- **媒体灵敏度（Media Sensitivity）**：`swipe_sensitivity`、`volume_sensitivity`、`volume_step_percent`、`pose_responsiveness`、`swipe_cooldown_sec`、`entry_grace_sec`、`open_close_window_sec`、`bottom_edge_guard`、`require_open_for_motion`、`preferred_player`、`fallback_system_volume`
- **语音助手（Voice Assistant）**：`experimental_voice_search`、`voice_browser`、`voice_language`、`voice_auto_language`、`voice_whisper_model`（`"base"` / `"small"`）、`voice_default_music_service`（`"ytmusic"` / `"youtube"`）、`voice_search_engine`（`"google"` / `"duckduckgo"`）、`voice_site_shortcuts`
- **实验性模式（Experimental Modes）**：`experimental_circular_volume`、`mouse_primary_hand`（`"right"` / `"left"`）、`mouse_tracking_mode`（`"relative"` / `"absolute"`）、`mouse_sensitivity`、`mouse_smoothing`、`mouse_pinch_sensitivity`、`mouse_active_margin`、`mouse_drag_enabled`、`picture_countdown_sec`（`1`–`15`）、`picture_date_format`（默认 `"dd-MM-yy"`）

---

## 配套浏览器扩展（后台 FILO 标签页与 Spotify Web Connect）

扩展直接内置在软件包内（`hand_mpris/data/browser_extension/`），可在应用内点击 **Voice Assistant → Extension Folder** 一键打开所在目录：
- **Chrome / Edge / Brave**：打开 `chrome://extensions`（或 `edge://extensions`）→ 开启 **开发者模式（Developer mode）** → 点击 **加载已解压的扩展程序（Load unpacked）** → 选择该扩展文件夹。
- **Firefox**：打开 `about:debugging#/runtime/this-firefox` → 点击 **临时载入附加组件…（Load Temporary Add-on…）** → 选择 `manifest.json`。
