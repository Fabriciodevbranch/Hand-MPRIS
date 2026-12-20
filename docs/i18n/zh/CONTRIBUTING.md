🌐 **语言：** [English](../../../CONTRIBUTING.md) · [Português (BR)](../pt-br/CONTRIBUTING.md) · [Español](../es/CONTRIBUTING.md) · [Deutsch](../de/CONTRIBUTING.md) · [Français](../fr/CONTRIBUTING.md) · [日本語](../ja/CONTRIBUTING.md) · **中文** · [Русский](../ru/CONTRIBUTING.md)

# 为 Hand MPRIS 做出贡献

感谢你考虑为 **Hand MPRIS** 贡献力量！无论是提交 Bug 报告、优化手势交互手感、提出新主题创意、实现 Windows/macOS 平台后端，还是直接提交 Pull Request，我们都热烈欢迎。

## 开发环境搭建

### Linux
```bash
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e ".[dev]"
```

### Windows (PowerShell)
```powershell
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python -m venv .venv
.\.venv\Scripts\pip install --upgrade pip
.\.venv\Scripts\pip install -e ".[dev]"
```

> 若 `assets/` 目录中尚未包含 MediaPipe `hand_landmarker.task` 模型，应用将在首次运行时自动下载。

## 运行测试

```bash
# 运行完整测试套件
.venv/bin/pytest -v           # Linux
.\.venv\Scripts\pytest -v     # Windows

# 快速字节码语法检查
.venv/bin/python -m compileall -q src
```

## 贡献指南

1. **从 `master` 分支切出新分支**：使用具有明确语义的分支名（例如 `fix/mouse-smoothing` 或 `feat/macos-media`）。
2. **保持核心逻辑可离线测试**：手势状态机、语音意图解析、内容解析器与平台适配器都应能够在不连接实体摄像头和实时网络的情况下干净利落地完成单元测试。
3. **维护跨平台兼容性**：对特定操作系统依赖的导入（如 `dbus_next`、`evdev`、`fcntl`、`pycaw`、`winrt`）做好平台隔离，确保软件包在 Linux 和 Windows 上都能顺利导入。
4. **行为变更时同步更新文档**：在新增模式、手势或配置项时，请同步更新 `README.md` 与 `docs/architecture.drawio`。
5. **向 `master` 提交 Pull Request**：请确保 GitHub Actions CI 在 `ubuntu-latest` 和 `windows-latest` 上均顺利通过。

## 创意与路线图
- **macOS 支持**（CoreAudio、媒体播放控制、虚拟鼠标、AVFoundation 摄像头发现）
- 更多护眼温馨主题与无障碍功能改进
- 针对多样化光照条件与摄像头硬件的手势识别精度调优
