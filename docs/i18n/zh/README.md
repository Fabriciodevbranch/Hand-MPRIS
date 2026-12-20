<div align="center">

🌐 **语言：** [English](../../../README.md) · [Português (BR)](../pt-br/README.md) · [Español](../es/README.md) · [Deutsch](../de/README.md) · [Français](../fr/README.md) · [日本語](../ja/README.md) · **中文** · [Русский](../ru/README.md)

# Hand MPRIS

### 无需触碰，挥手掌控你的电脑。

**v1.1.1 · 开源 · 支持 Linux 与 Windows · 隐私优先 & 无障碍友好** *（macOS 计划支持中）*

[![CI](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml/badge.svg)](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Fabriciodevbranch/Hand-MPRIS?color=7E57C2)](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-7E57C2.svg)](../../../LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3B82F6.svg)](https://www.python.org/)

<br />

<img src="../../screenshots/demo.gif" alt="Hand MPRIS 演示：宽屏仪表盘、实时音频与媒体状态卡片、环形音量旋钮、单指语音助手、双手虚拟鼠标 X/Y 滚动以及 5 款可切换主题" width="800" />

</div>

---

### 挥一挥手，你能做到什么

- **手势控制与实时媒体状态** — 握拳暂停、张手播放、左右滑动切歌、上下移动（或用食指画圈）调节音量，支持 Spotify、Chrome、Edge、Firefox、VLC 及 **Spotify Web Connect**。应用内置的 **音频与媒体状态（Audio & Media Status）** 卡片实时展示正在播放的专辑封面、进度条、可点击播放控件以及发光的环形音量表盘。
- **语音指令** — 竖起 1 根手指，即可用 **8 种语言**（葡萄牙语、英语、西班牙语、德语、法语、日语、中文、俄语）自然说话，并支持本地离线 Whisper 自动语种识别。你可以直接在 YouTube Music 上点播歌手、打开 YouTube 视频或任意网站、使用 Google 搜索或控制媒体播放；随后竖起 **2 根手指**，即可仅关闭由 Hand MPRIS 打开的标签页。
- **双手虚拟鼠标与定时拍照** *（可选实验性模式）* — 自由选择 **右手或左手作为主手** 流畅控制虚拟鼠标（拇指 + 食指捏合画圈 = 左键单击/拖拽，拇指 + 中指捏合 = 右键单击），同时 **用副手捏合拇指 + 食指** 即可将主手切换为丝滑的 **2D X/Y 双向滚轮**。你也可以切换到 **拍照模式（Picture Capture Mode）**，享受免提倒计时拍照，并按日期自动保存到系统图片文件夹。

---

## 天生注重隐私与无障碍体验

一款调用你 **摄像头、麦克风与系统输入** 的软件，从第一行代码起就应该赢得你的信任：

- **100% 本地视觉处理 & 零遥测** — 每一帧摄像头画面都严格通过 MediaPipe 在你本机内存中处理。绝无任何图像、视频、分析数据或崩溃遥测离开你的设备。关闭总开关后，摄像头硬件会立即释放（摄像头指示灯随熄灭）。
- **离线语音识别** — 开启 **自动检测语言（本地 Whisper）** 即可完全在你本机 CPU 上离线转录 8 种语言，无需云端 AI 账号或任何 API 密钥。
- **加固的本机回环浏览器桥接** — 可选的配套浏览器扩展仅与 `127.0.0.1:38471` 通信，具备防 DNS 重绑定 `Host` 校验、仅限浏览器扩展的 `Origin` 验证（绝无通配符 `*` CORS）、严格的 `http(s)` URL 协议检查以及仅限受追踪标签页的关闭机制（绝不触碰你自己打开的标签页）。
- **无障碍与免提舒适体验** — 专为书桌、厨房、沙发或辅助交互场景下的无接触控制打造：温和自然的手势、支持左右手主手切换的双手虚拟鼠标与 X/Y 滚动、语音媒体控制、可自定义灵敏度与防抖参数，以及 **5 款护眼主题**（包括橄榄绿与柔紫、暮光深色等）。

---

## 快速安装

### 方式一：独立安装包 *（推荐 — 无需配置 Python 环境）*
从 **[GitHub Releases](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)** 下载最新预构建压缩包：
- **Windows (10 & 11)**：下载 `hand-mpris-windows-x64.zip`，解压后直接运行 **`HandMPRIS.exe`**。
- **Linux (x64)**：下载 `hand-mpris-linux-x64.tar.gz`，解压后运行 **`./hand-mpris`**。

### 方式二：使用 `pip` 安装
```bash
pip install git+https://github.com/Fabriciodevbranch/Hand-MPRIS.git
hand-mpris
```

### 方式三：从源码运行 *（适合开发者）*
<details>
<summary>展开 Linux 与 Windows 源码安装命令</summary>

**Linux：**
```bash
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/hand-mpris
```

**Windows (PowerShell)：**
```powershell
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\hand-mpris
```

*（在 Linux 上，请确保已安装 `wireplumber` / `pipewire-bin` 和 `libportaudio2`，以支持系统音量回退与语音采集。）*

</details>

---

## 离线与在线行为及首次运行下载说明

我们对哪些数据留在本地、哪些功能会访问网络保持完全透明：

| 功能模块 | 本地离线运行 | 网络访问行为（在线） |
| :--- | :---: | :--- |
| **手部追踪、媒体手势、环形音量、虚拟鼠标、定时拍照** | ✅ 100% | 从不联网 |
| **语音转文字（自动检测语言 / 本地 Whisper）** | ✅ 100% | 从不联网 *（完成可选模型下载后）* |
| **语音转文字（手动语言模式）** | — | 通过 `SpeechRecognition` 将简短语音片段发送至 Google STT |
| **语音播放控制** *（“暂停”、“下一首”、“调大音量”）* | ✅ 100% | 从不联网 *（使用本地 Whisper 时）* |
| **语音媒体 / 网页查找** *（“播放 The Killers”、“打开 R7”、“搜索……”）* | — | 查询 YouTube Music、YouTube、Wikidata 或 Google / DuckDuckGo，以在浏览器中打开目标链接 |
| **配套浏览器扩展** | ✅ 100% | 仅限本地回环（`127.0.0.1:38471`） |

**首次运行模型下载与内存生命周期：**
- **Hand Landmarker（约 `7.5 MB`，仅需下载一次）：** 首次启动时（若本地未打包），Hand MPRIS 会从 Google MediaPipe 存储服务器下载 `hand_landmarker.task` 至本地应用数据目录，并在 **每次初始化时强制执行固定的 SHA-256 校验和验证**（同时覆盖本地已缓存与新下载的文件）。
- **本地 Whisper（`base` 约 `145 MB` 或 `small` 约 `460 MB`，可选）：** **仅在** 你开启语音助手并启用 **自动检测语言（本地 Whisper）** 时，才会从 HuggingFace Hub 下载。只要关闭服务，Whisper 便会自动 **从内存中卸载**；切换模型尺寸时也会先释放旧模型，再加载新模型。

查看 **[SECURITY.md](SECURITY.md)** 以了解固定的 SHA-256 校验值与浏览器桥接安全架构。

---

## 功能特性与界面截图

<p align="center">
  <img src="../../screenshots/themes_showcase.png" alt="Hand MPRIS v1.1.1 — 宽屏多标签仪表盘，展示薰衣草、橄榄绿与柔紫、暮光深色（双手隔空鼠标滚动）以及 5 款主题画廊" width="100%" />
</p>

- **宽屏多标签仪表盘**：侧边导航栏划分 **主页（Home）**、**手势（Gestures）**、**隔空鼠标（Air-Mouse）**、**拍照（Picture）**、**语音（Voice）**、**主题（Themes）**、**设置（Settings）** 与 **关于（About）** 视图，顶部配有实时状态胶囊（`Webcam`、`MPRIS / Mode`、`Voice`、`FPS`）、实时手势活跃度指示器、带时间戳且自动滚动的操作日志以及 CPU/内存遥测条。
- **实时音频与媒体状态卡片**：展示正在播放的专辑封面、歌曲名与歌手、可点击的上一首 / 播放暂停 / 下一首控制按钮、播放进度条以及与 MPRIS2、PipeWire/PulseAudio 和 Windows GSMTC/WASAPI 同步的环形音量表盘。
- **5 款实时可切换主题**：**薰衣草（Lavender，默认）**、**柔粉白（Soft Pink & White）**、**惬意蓝（Cozy Blue）**、**橄榄绿与柔紫（Olive & Soft Purple）** 以及 **暮光深色（Twilight Dark）** — 基于统一的 **PySide6 (Qt 6)** 界面，在 Linux 和 Windows 上呈现完全一致的视觉体验。
- **智能帧率优先的摄像头格式协商**：在分辨率选项旁提供 **Auto**、**MJPEG** 或 **YUYV**（Linux V4L2）/ **YUY2**（Windows DirectShow）选择 — `Auto` 会直接与摄像头驱动协商，当未压缩的 YUV 限制分辨率或帧率时自动优先选用 MJPEG。
- **双手鼠标滚动**：在隔空鼠标设置中选择 **右手** 或 **左手** 作为主手，随后 **用副手按住拇指 + 食指捏合**，即可用主手沿 X 轴和 Y 轴丝滑滚动页面。
- **内置配套浏览器扩展**：在应用内点击 **Voice → Extension Folder** 即可加载附带的 Chrome/Edge/Firefox 扩展，实现后台标签页关闭及 **Spotify Web Connect** 播放控制。

---

## 工作原理（应用数据流图）

```mermaid
flowchart LR
    Cam["摄像头输入\nV4L2 / DirectShow\nAuto · MJPEG · YUYV/YUY2"] --> Track["MediaPipe 双手追踪器\n21 个 3D 关键点\n始终执行 SHA-256 校验"]
    Track --> Router{"当前应用模式\n(GestureService)"}

    Router -->|"媒体模式"| MediaFSM["手势识别器\n张开/握拳 · 滑动 · 音量\n食指画圈调节音量"]
    Router -->|"隔空鼠标模式"| MouseFSM["双手鼠标追踪器\n主手光标与捏合点击\n副手捏合 → 2D X/Y 滚动"]
    Router -->|"拍照模式"| PicFSM["倒计时快门\n张开 → 握拳定时 (1–15秒)"]

    MediaFSM -->|"播放 · 暂停 · 切歌 · 音量"| OS_Media["媒体与音频后端\nLinux MPRIS2 / PipeWire\nWindows GSMTC / WASAPI"]
    MediaFSM -->|"单指语音"| Voice["本地 Whisper (8种语言)\n意图解析与目标解析器\n(停止服务时自动卸载)"]
    MediaFSM -->|"双指关闭标签"| Bridge["加固本地回环桥接\n127.0.0.1:38471 · FILO 栈\nMV3 浏览器扩展"]
    Voice -->|"音乐 · 视频 · 网站 · 搜索"| Bridge
    Voice -.->|"语音播放控制"| OS_Media
    OS_Media -.->|"Spotify Web Connect"| Bridge

    MouseFSM -->|"ΣΔ 亚像素与滚动"| OS_Mouse["虚拟鼠标输出\nLinux uinput / xdotool\nWindows Win32 SendInput"]
    PicFSM -->|"纯净原始画面"| OS_Pic["图片文件夹\nhand_mpris_date/*.jpg"]

    Router -.->|"HUD 预览 · 仪表 · 日志"| UI["PySide6 仪表盘 (5套主题)\n实时媒体状态与环形音量"]
    OS_Media -.->|"正在播放与音量"| UI
```

*查看完整线程级架构图、模块清单及配置说明，请参阅 [ARCHITECTURE.md](ARCHITECTURE.md) 或直接打开 [docs/architecture.drawio](../../architecture.drawio)。*

---

## 分发路线图

| 分发渠道 | 当前状态 |
| :--- | :--- |
| **GitHub Releases（Windows `.exe` 与 Linux 压缩包）** | 已在 `release/*` 分支通过 [`.github/workflows/release.yml`](../../../.github/workflows/release.yml) 实现自动化构建 |
| **Python Wheel / PyPI（`hand-mpris`）** | Wheel 已就绪（已内置 `icon.png` 与 `browser_extension/`） |
| **Linux AppImage / Snap / AUR / Microsoft Store** | 计划中 |
| **macOS** | 计划于未来版本支持 |

---

## 参与贡献与技术文档

- **[架构与技术参考](ARCHITECTURE.md)** — 平台兼容性矩阵、完整手势对照表（含双手隔空鼠标滚动）、Mermaid 流水线架构图、v1.1.1 生命周期与内存架构、CLI 命令行选项与配置项说明。
- **[Hand MPRIS 背后的硬核数学](NERD_MATH.md)** — 深入剖析 OpenCV 张量与色彩矩阵、USB YUYV 与 MJPEG DCT 带宽物理学、弱透视手掌单位缩放、`atan2(cross, dot)` 角累积、时变 EMA 滤波以及 Sigma-Delta 亚像素量化。
- **[可编辑架构图](../../architecture.drawio)** — 可直接使用 draw.io / diagrams.net 打开编辑。
- **8 种语言文档（`docs/i18n/`）** — 每一份文档均通过页面顶部的 `🌐` 语言切换栏提供 English、Português (BR)、Español、Deutsch、Français、日本語、中文与 Русский 八种语言版本。
- **[贡献指南](CONTRIBUTING.md)** — 开发环境搭建、测试运行与 PR 检查清单。
- **[更新日志](CHANGELOG.md)** · **[安全与隐私政策](SECURITY.md)** · **[MIT 许可证](../../../LICENSE)**
