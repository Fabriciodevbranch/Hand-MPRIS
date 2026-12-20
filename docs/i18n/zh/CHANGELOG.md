🌐 **语言：** [English](../../../CHANGELOG.md) · [Português (BR)](../pt-br/CHANGELOG.md) · [Español](../es/CHANGELOG.md) · [Deutsch](../de/CHANGELOG.md) · [Français](../fr/CHANGELOG.md) · [日本語](../ja/CHANGELOG.md) · **中文** · [Русский](../ru/CHANGELOG.md)

# 更新日志

本文件记录 **Hand MPRIS** 的所有重要变更。

## [1.1.1] - 2026-12-16
### 安全
- **全程强制 MediaPipe SHA-256 校验**：`HandTracker` 现在在 **每一次** 初始化时都会通过 `resources.py` 强制执行 SHA-256 完整性校验（同时覆盖本地已缓存文件与新下载的 `hand_landmarker.task` 文件），不再仅在文件缺失时校验，使运行时加载完全符合 `SECURITY.md` 规范。
### 修复
- **Whisper 生命周期与并发竞态问题**：
  - 只要追踪服务关闭（调用 `stop()`、工作线程退出或在停止状态下更新配置），立即卸载本地 Whisper 模型。
  - 通过代际令牌（generation token）串行化模型加载，使 `unload()` 能够取消/丢弃正在进行的过时预加载；在切换模型（`base` ↔ `small`）时会 **先** 释放并垃圾回收旧模型再分配新模型（绝不同时在内存中保留两个模型）；重复或并发加载请求会复用同一个模型实例。
- **服务反复开关导致的内存增长**：
  - 复用单个常驻守护视觉工作线程与延迟初始化的 `HandTracker`（仅在应用 `shutdown()` 时关闭，同时在 `stop()` 时仍立即释放摄像头硬件），避免 MediaPipe LiteRT/XNNPACK 反复销毁带来的内存泄漏以及 Linux glibc 每线程 malloc arena 膨胀。
  - 在 `WhisperAutoSTT` 中复用单个常驻守护加载线程，在停止时清理 Qt 预览缓冲区 / `QPixmapCache`，并主动归还已释放的原生分配器内存池（Linux 下调用 `malloc_trim(0)` / Windows 下调用 `EmptyWorkingSet`）。

## [1.1.0] - 2026-12-16
### 新增
- **宽屏多标签仪表盘 UI**：重新设计 PySide6 界面，新增顶部实时遥测栏（`Webcam`、`MPRIS / Mode`、`Voice`、`FPS` 以及全局服务总开关）、左侧图标+文字导航栏（`Home`、`Gestures`、`Air-Mouse`、`Picture`、`Voice`、`Themes`、`Settings`、`About`）、模式感知实时手势活跃度指示器、带时间戳且自动滚动的操作日志以及 CPU/内存遥测条。
- **实时音频与媒体状态卡片**：展示正在播放的专辑封面、歌曲标题与歌手、可点击的 `Previous` / `Play-Pause` / `Next` 按钮、播放进度时间轴，以及与 Linux MPRIS2 / PipeWire / PulseAudio 和 Windows GSMTC / WASAPI 同步的定制发光 **环形音量表盘（Circular Volume Gauge）**。
- **第 5 款主题 — 橄榄绿与柔紫（Olive & Soft Purple）**：新增温润大地橄榄绿背景搭配柔和薰衣草紫点缀的配色方案，与 Lavender（默认）、Soft Pink & White、Cozy Blue、Twilight Dark 并列，并新增可交互的可视化 **Themes** 主题画廊标签页。
- **帧率优先的摄像头像素格式协商**：在分辨率下拉框旁新增 `Auto` / `MJPEG` / `YUYV`（Linux V4L2）与 `Auto` / `MJPEG` / `YUY2`（Windows DirectShow）选项。`Auto` 模式直接与摄像头驱动协商，当未压缩 YUV 限制分辨率或帧率时优先选择 MJPEG，并将高 FPS 置于画质之上。
- **双手隔空鼠标模式（主手控制 + 副手捏合 X/Y 滚动）**：在隔空鼠标设置中可自由选择 **右手** 或 **左手** 为主手；用副手捏合拇指 + 食指即可在 Linux（`evdev.UInput` / `xdotool`）与 Windows（`Win32 SendInput`）上将主手平滑切换为 2D X/Y 滚动，松开即恢复光标移动。
### 变更
- 操作日志现按时间顺序追加在底部，并自动滚动至最新条目。
- 摄像头预览 HUD 对箭头与破折号做了面向 OpenCV 字体的规范化处理，并在切换模式时保持列宽稳定。

## [1.0.1] - 2026-12-15
### 新增
- **MediaPipe 模型自动下载**：首次运行时若缺少 `hand_landmarker.task` 会自动下载（无需手动下载配置）。
- **Wheel 友好打包**：将 `icon.png` 内置到 `hand_mpris/data/` 中，并在 `pyproject.toml` 中完善 PyPI 元数据与分类标签。
- **开源社区基础设施**：新增跨平台 GitHub Actions CI（`ubuntu-latest` 与 `windows-latest`）、Issue/PR 模板、`CONTRIBUTING.md`、`CHANGELOG.md`、`SECURITY.md`，以及 README 主题展示与隐私说明章节。
### 移除
- 移除已废弃的旧版 GTK4 `assets/lavender.css`。

## [1.0.0] - 2026-12-15
### 新增
- **跨平台 Linux 与 Windows 支持** *（macOS 标记为未来计划特性）*：
  - 基于 GSMTC（`winrt-Windows.Media.Control`）的原生 Windows 媒体控制与基于 `pycaw` 的 WASAPI 主音量控制（附带 Win32 媒体/音量键回退）。
  - 原生 Win32 `user32.SendInput` 虚拟鼠标后端（支持相对模式与虚拟桌面绝对映射）。
  - Windows DirectShow / Media Foundation 摄像头枚举、系统已知文件夹（`FOLDERID_Pictures`）、`%APPDATA%` 配置存储以及 Windows 浏览器自动发现。
- **统一的 PySide6 (Qt 6) 桌面界面**：
  - 在 Linux 与 Windows 上提供一致的温馨卡片式 UI（不再依赖 Linux 系统级 GTK4 绑定）。
  - **4 款实时可切换主题**：**Lavender（默认）**、**Soft Pink & White**、**Cozy Blue** 与 **Twilight Dark**，并配有与主题色调协调的摄像头预览叠加层。
  - **操作系统感知的关于对话框**：自动检测并展示宿主系统信息（例如 `Linux · Ubuntu ... (Wayland)` 或 `Windows · Windows 11`），提供可一键复制的调试信息，以及独立的 **Credits** 与 **Third-Party Software** 标签页。

## [0.3.0] - 2026-12-12
### 变更
- 将 **语音助手（Voice Assistant）**（单指语音指令、默认播放平台、搜索引擎、浏览器选择、8 语言本地 Whisper 自动检测、Whisper 模型尺寸、手动语音语言以及 FILO 后台标签页控制）从实验性功能毕业，独立为正式功能模块。
### 新增
- **实验性鼠标控制模式**：基于手部追踪的虚拟指针（`evdev.UInput` / `xdotool`），支持相对（触控板）与绝对（屏幕映射）模式切换、拇指 + 食指左键点击/按住拖拽、拇指 + 中指右键点击，以及动态模式自适应 UI。
- **实验性拍照模式**：张手 → 握拳触发免提倒计时快门（`1–15s`），预览画面显示薰衣草色倒计时光环与快门闪光效果，将纯净 JPEG 照片保存至 `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg`，支持自定义日期格式（默认 `dd-MM-yy`）。
- **实验性食指画圈调节音量**：在 MPRIS 模式下用食指指向屏幕，顺时针画圈（音量 +）/ 逆时针画圈（音量 −），并与竖直单指语音助手互不干扰地共存。

## [0.2.1] - 2026-12-12
### 新增
- **Spotify Web Connect 回退控制**：MV3 浏览器扩展（`browser_extension/`）可检测 `open.spotify.com` 标签页，在 Spotify Connect 投放到其他设备导致浏览器注销 D-Bus MPRIS2 时，仍能控制播放/暂停/下一首/上一首。
- 基于 `X-Instance-ID` 的多实例浏览器扩展路由与标签页归属校验机制。

## [0.2.0] - 2026-12-08
### 新增
- 无需大语言模型（LLM-free）的多语言 **语音意图路由器（Voice Intent Router）**，支持 YouTube Music 歌单/单曲（`ytmusicapi`）、YouTube 视频直达、通过公开 Wikidata `P856` API 统一解析官方网站、Google/DuckDuckGo 搜索以及语音直控 MPRIS 指令。
- 由 Python 权威维护的 **FILO（后进先出）标签页栈**，用于双指关闭标签页。

## [0.1.0] - 2026-12-06
### 新增
- 首个发布版本：基于摄像头的 MPRIS2 手势控制（张手/握拳播放与暂停、基于锚点的左右滑动切歌、带 PipeWire 回退的连续步进上下调节音量）、多摄像头 V4L2 选择器、Lavender GTK4 桌面界面、可选离线 8 语言 `faster-whisper` 语音搜索以及 MIT 开源许可证。
