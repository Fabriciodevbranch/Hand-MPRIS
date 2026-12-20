🌐 **言語:** [English](../../../CONTRIBUTING.md) · [Português (BR)](../pt-br/CONTRIBUTING.md) · [Español](../es/CONTRIBUTING.md) · [Deutsch](../de/CONTRIBUTING.md) · [Français](../fr/CONTRIBUTING.md) · **日本語** · [中文](../zh/CONTRIBUTING.md) · [Русский](../ru/CONTRIBUTING.md)

# Hand MPRIS へのコントリビューション

**Hand MPRIS** へのコントリビューションをご検討いただきありがとうございます！バグ報告、ジェスチャー操作感の改善、テーマのアイデア、Windows/macOS プラットフォーム向けバックエンド、そしてプルリクエストなど、あらゆる貢献を歓迎します。

## 開発環境のセットアップ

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

> MediaPipe の `hand_landmarker.task` モデルは、`assets/` にまだ存在しない場合、初回起動時に自動でダウンロードされます。

## テストの実行

```bash
# 全テストスイートの実行
.venv/bin/pytest -v           # Linux
.\.venv\Scripts\pytest -v     # Windows

# クイック・バイトコード構文チェック
.venv/bin/python -m compileall -q src
```

## コントリビューションガイドライン

1. **`master` からブランチを作成する**：内容がわかりやすいブランチ名を使用してください（例：`fix/mouse-smoothing`、`feat/macos-media`）。
2. **コアロジックをオフラインでテスト可能に保つ**：ジェスチャー状態機械、音声インテント解析、リゾルバ、プラットフォームアダプタは、物理的な Webカメラやライブネットワークなしにクリーンに単体テストできる設計を維持してください。
3. **クロスプラットフォーム互換性を維持する**：OS 固有のインポート（`dbus_next`、`evdev`、`fcntl`、`pycaw`、`winrt`）を適切にガードし、Linux と Windows の両方でパッケージが問題なくインポートできるようにしてください。
4. **挙動変更時はドキュメントを更新する**：モード、ジェスチャー、設定を追加・変更した場合は、`README.md` と `docs/architecture.drawio` を最新の状態に保ってください。
5. **`master` 宛てにプルリクエストを作成する**：GitHub Actions CI が `ubuntu-latest` と `windows-latest` の両方でパスすることを確認してください。

## アイデア＆ロードマップ
- **macOS サポート**（CoreAudio、メディア再生制御、バーチャルマウス、AVFoundation カメラ検出）
- 心地よい追加テーマおよびアクセシビリティの改善
- 多様な照明環境や Webカメラ構成におけるジェスチャー認識精度のチューニング
