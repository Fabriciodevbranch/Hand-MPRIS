<div align="center">

🌐 **言語:** [English](../../../README.md) · [Português (BR)](../pt-br/README.md) · [Español](../es/README.md) · [Deutsch](../de/README.md) · [Français](../fr/README.md) · **日本語** · [中文](../zh/README.md) · [Русский](../ru/README.md)

# Hand MPRIS

### 画面に触れずに、パソコンを自在に操る。

**v1.1.1 · オープンソース · Linux & Windows · プライバシー最優先 & アクセシブル** *(macOS 対応予定)*

[![CI](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml/badge.svg)](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Fabriciodevbranch/Hand-MPRIS?color=7E57C2)](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-7E57C2.svg)](../../../LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3B82F6.svg)](https://www.python.org/)

<br />

<img src="../../screenshots/demo.gif" alt="Hand MPRIS のデモ：ワイドスクリーンダッシュボード、リアルタイムの Audio & Media Status カード、円形ボリュームダイヤル、1本指音声アシスタント、両手バーチャルマウスの X/Y スクロール、切り替え可能な5種類のテーマ" width="800" />

</div>

---

### 手をひと振りするだけでできること

- **ジェスチャー操作＆リアルタイムメディア表示** — 手を握って一時停止、開いて再生、左右にスライドして曲送り・曲戻し、上下の動き（または人差し指で円を描く操作）で Spotify、Chrome、Edge、Firefox、VLC、そして **Spotify Web Connect** の音量を調整できます。アプリ内の **Audio & Media Status** カードには、再生中のアルバムアート、シークバー、クリック可能な操作ボタン、発光する円形ボリュームゲージが表示されます。
- **音声コマンド** — 指を1本立てて話しかけるだけで、オフラインのローカル Whisper 自動判定により**8言語**（ポルトガル語、英語、スペイン語、ドイツ語、フランス語、日本語、中国語、ロシア語）を自然に認識。YouTube Music でのアーティスト再生、YouTube 動画や任意の Web サイトを開く操作、Google 検索、再生コントロールなどが可能で、**指を2本**立てれば Hand MPRIS が開いたタブだけを閉じられます。
- **両手バーチャルマウス＆写真タイマー** *(オプトインの実験的モード)* — **右手または左手をメインハンド**に選び、滑らかなバーチャルマウス操作（親指＋人差し指の輪＝左クリック／ドラッグ、親指＋中指＝右クリック）を実現。さらに**サブハンドで親指＋人差し指をつまむ（ピンチ）**ことで、メインハンドが滑らかな **2D X/Y スクロールホイール**に切り替わります。**Picture Capture Mode** に切り替えれば、ハンズフリーのカウントダウン撮影で日付別フォルダに写真を保存できます。

---

## 設計段階からのプライバシーとアクセシビリティ

**Webカメラ、マイク、システム入力**を扱うアプリだからこそ、最初から信頼に足る設計を徹底しています：

- **100% ローカル映像処理＆テレメトリゼロ** — Webカメラのフレームはすべて MediaPipe を通じてお使いの PC のメモリ上だけで処理されます。画像・映像・分析データ・クラッシュレポートが外部に送信されることは一切ありません。マスタースイッチをオフにすれば、カメラデバイスは即座に解放されます（カメラ LED も消灯）。
- **オフライン音声認識** — **Auto-Detect Language (Local Whisper)** を有効にすれば、8言語の音声文字起こしが CPU 上の完全オフラインで動作します。クラウド AI アカウントや API キーは不要です。
- **堅牢化されたローカルホスト・ブラウザブリッジ** — オプションの連携ブラウザ拡張機能は `127.0.0.1:38471` とのみ通信し、DNS リバインディングを防ぐ `Host` チェック、拡張機能限定の `Origin` 検証（ワイルドカード `*` の CORS は一切不使用）、厳格な `http(s)` URL 検証、追跡済みタブのみのクローズ（ご自身で開いたタブには一切触れません）を徹底しています。
- **アクセシブルで快適なハンズフリー体験** — デスク、キッチン、ソファ、あるいは支援技術ワークフローまで、あらゆる場面で非接触操作ができるよう設計。無理のないジェスチャー、左右どちらの利き手にも対応した X/Y スクロール付き両手バーチャルマウス、音声再生コントロール、細かく調整できる感度／デバウンス設定、目に優しい **5種類のテーマ**（Olive & Soft Purple や Twilight Dark を含む）を備えています。

---

## クイックインストール

### 方法 1：スタンドアロン版をダウンロード *(推奨 — Python 環境不要)*
**[GitHub Releases](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)** から最新のビルド済みアーカイブをダウンロードしてください：
- **Windows (10 & 11)**：`hand-mpris-windows-x64.zip` をダウンロード・展開し、**`HandMPRIS.exe`** を起動します。
- **Linux (x64)**：`hand-mpris-linux-x64.tar.gz` をダウンロード・展開し、**`./hand-mpris`** を実行します。

### 方法 2：`pip` でインストール
```bash
pip install git+https://github.com/Fabriciodevbranch/Hand-MPRIS.git
hand-mpris
```

### 方法 3：ソースコードから構築 *(開発者向け)*
<details>
<summary>Linux &amp; Windows のビルド手順を表示</summary>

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

*(Linux では、システム音量のフォールバックと音声収録のために `wireplumber` / `pipewire-bin` および `libportaudio2` がインストールされていることを確認してください。)*

</details>

---

## オフライン動作 vs. オンライン動作と初回起動時のダウンロード

PC 内で完結する処理とネットワークを使用する処理について、完全に透明性を持って公開しています：

| 機能 | オフライン（ローカル）実行 | ネットワーク（オンライン）利用 |
| :--- | :---: | :--- |
| **ハンドトラッキング、メディアジェスチャー、円形ボリューム、バーチャルマウス、写真タイマー** | ✅ 100% | 一切なし |
| **音声文字起こし（自動言語判定 / ローカル Whisper）** | ✅ 100% | 一切なし *(オプションのモデル初回ダウンロード後)* |
| **音声文字起こし（手動言語モード）** | — | `SpeechRecognition` 経由で短い音声クリップを Google STT に送信 |
| **音声による再生コントロール** *(「一時停止」「次」「音量上げて」など)* | ✅ 100% | 一切なし *(ローカル Whisper 使用時)* |
| **音声によるメディア／Web 検索** *(「The Killers を再生」「R7 を開いて」「…を検索」など)* | — | YouTube Music、YouTube、Wikidata、または Google / DuckDuckGo に問い合わせ、指定のリンクをブラウザで開く |
| **連携ブラウザ拡張機能** | ✅ 100% | ローカルホスト通信のみ（`127.0.0.1:38471`） |

**初回起動時のモデルダウンロード＆メモリライフサイクル：**
- **Hand Landmarker（約 7.5 MB、初回のみ必須）：** 初回起動時（ローカルに同梱されていない場合）、Hand MPRIS は Google MediaPipe ストレージから `hand_landmarker.task` をローカルのアプリデータフォルダにダウンロードし、**毎回の初期化時に固定 SHA-256 チェックサム検証を強制実行**します（キャッシュ済みファイル・新規ダウンロードファイル双方）。
- **ローカル Whisper（`base` 約 145 MB または `small` 約 460 MB、任意）：** **Auto-Detect Language (Local Whisper)** を有効にして音声アシスタントをオンにした場合に**のみ** HuggingFace Hub からダウンロードされます。Whisper は**サービスをオフにするたびに自動で RAM からアンロード**され、モデルサイズを切り替える際も新しいモデルを読み込む前に旧モデルを解放します。

固定された SHA-256 ハッシュおよびブラウザブリッジのセキュリティ設計の詳細は **[SECURITY.md](SECURITY.md)** をご覧ください。

---

## 主な機能＆スクリーンショット

<p align="center">
  <img src="../../screenshots/themes_showcase.png" alt="Hand MPRIS v1.1.1 — Lavender、Olive &amp; Soft Purple、Twilight Dark（両手 Air-Mouse スクロール）の各画面および 5 テーマギャラリーを表示するマルチタブ・ワイドスクリーンダッシュボード" width="100%" />
</p>

- **ワイドスクリーン・マルチタブダッシュボード**：**Home**、**Gestures**、**Air-Mouse**、**Picture**、**Voice**、**Themes**、**Settings**、**About** の各専用ビューをサイドバーから切り替え可能。上部のリアルタイムステータスピル（`Webcam`、`MPRIS / Mode`、`Voice`、`FPS`）、ジェスチャー活動メーター、自動スクロールするタイムスタンプ付きアクションログ、CPU/RAM テレメトリを備えています。
- **リアルタイム Audio & Media Status カード**：再生中のアルバムアート、曲名＆アーティスト名、クリック可能な 前へ／再生・一時停止／次へ ボタン、再生進捗バー、そして MPRIS2、PipeWire/PulseAudio、Windows GSMTC/WASAPI と同期する円形ボリュームリングを表示します。
- **リアルタイム切り替え可能な 5 種類のテーマ**：**Lavender**（デフォルト）、**Soft Pink & White**、**Cozy Blue**、**Olive & Soft Purple**、**Twilight Dark** を収録。統一された **PySide6 (Qt 6)** インターフェースにより、Linux と Windows で同一の美しい外観を提供します。
- **FPS 優先のスマートなカメラ形式ネゴシエーション**：解像度設定のすぐ隣で **Auto**、**MJPEG**、**YUYV**（Linux V4L2）／**YUY2**（Windows DirectShow）を選択可能。`Auto` は Webカメラドライバと直接交渉し、非圧縮 YUV が解像度やフレームレートを制限する場合は自動的に MJPEG を優先します。
- **両手マウススクロール**：Air-Mouse 設定で **Right（右）** または **Left（左）** のメインハンドを選択し、**サブハンドで親指＋人差し指をピンチしたまま**にすると、メインハンドの動きで X 軸・Y 軸ともに滑らかにスクロールできます。
- **同梱ブラウザ拡張機能**：アプリ内の **Voice → Extension Folder** をクリックするだけで同梱の Chrome/Edge/Firefox 拡張機能フォルダを開け、バックグラウンドでのタブクローズや **Spotify Web Connect** の再生制御を利用できます。

---

## 動作の仕組み（アプリの処理フロー）

```mermaid
flowchart LR
    Cam["Webカメラ入力\nV4L2 / DirectShow\nAuto · MJPEG · YUYV/YUY2"] --> Track["MediaPipe 両手トラッカー\n21個の3Dランドマーク\n常時SHA-256検証済み"]
    Track --> Router{"動作モード切替\n(GestureService)"}

    Router -->|"メディアモード"| MediaFSM["ジェスチャー認識\n開閉 · スワイプ · 音量\n人差し指の円形音量"]
    Router -->|"Air-Mouse モード"| MouseFSM["両手マウストラッカー\nメイン手: カーソル＆クリック\nサブ手ピンチ → 2Dスクロール"]
    Router -->|"写真モード"| PicFSM["カウントダウン撮影\n開く → 握るタイマー (1–15秒)"]

    MediaFSM -->|"再生 · 一時停止 · 曲送り · 音量"| OS_Media["メディア＆音声バックエンド\nLinux MPRIS2 / PipeWire\nWindows GSMTC / WASAPI"]
    MediaFSM -->|"1本指音声"| Voice["ローカル Whisper (8言語)\n意図解析＆リゾルバー\n(停止時に自動アンロード)"]
    MediaFSM -->|"2本指タブ終了"| Bridge["強化済みローカルブリッジ\n127.0.0.1:38471 · FILOスタック\nMV3ブラウザ拡張機能"]
    Voice -->|"音楽 · 動画 · サイト · 検索"| Bridge
    Voice -.->|"音声再生コマンド"| OS_Media
    OS_Media -.->|"Spotify Web Connect"| Bridge

    MouseFSM -->|"ΣΔサブピクセル＆スクロール"| OS_Mouse["仮想マウス出力\nLinux uinput / xdotool\nWindows Win32 SendInput"]
    PicFSM -->|"クリーンな生フレーム"| OS_Pic["ピクチャフォルダ\nhand_mpris_date/*.jpg"]

    Router -.->|"HUDプレビュー · メーター · ログ"| UI["PySide6 ダッシュボード (5テーマ)\n再生ステータス＆音量リング"]
    OS_Media -.->|"再生中の曲＆音量"| UI
```

*スレッド単位の詳細図・モジュール構成・設定リファレンスは [ARCHITECTURE.md](ARCHITECTURE.md) または [docs/architecture.drawio](../../architecture.drawio) をご覧ください。*

---

## 配布ロードマップ

| 配布形態 | ステータス |
| :--- | :--- |
| **GitHub Releases（Windows `.exe` & Linux バンドル）** | [`.github/workflows/release.yml`](../../../.github/workflows/release.yml) により `release/*` ブランチで自動ビルド |
| **Python Wheel / PyPI（`hand-mpris`）** | Wheel 配布対応済み（`icon.png` + `browser_extension/` 同梱） |
| **Linux AppImage / Snap / AUR / Microsoft Store** | 計画中 |
| **macOS** | 将来のリリースで対応予定 |

---

## コントリビューション＆ドキュメント

- **[アーキテクチャ＆技術リファレンス](ARCHITECTURE.md)** — 対応プラットフォーム一覧、全ジェスチャーリファレンス表（両手 Air-Mouse スクロールを含む）、Mermaid パイプライン図、v1.1.1 ライフサイクル＆メモリ設計、CLI オプション、設定キー一覧。
- **[Hand MPRIS を支えるガチ数学（Nerd Math）](NERD_MATH.md)** — OpenCV のテンソル・色空間変換、USB YUYV vs. MJPEG DCT の帯域計算、弱透視による掌単位スケーリング、`atan2(cross, dot)` による角度累積、時変 EMA フィルタ、ΣΔ サブピクセル量子化の徹底解剖。
- **[編集可能なアーキテクチャ図](../../architecture.drawio)** — draw.io / diagrams.net で直接開いて編集できます。
- **8言語ドキュメント（`docs/i18n/`）** — すべてのドキュメントファイルが English、Português (BR)、Español、Deutsch、Français、日本語、中文、Русский の 8 言語に対応しており、各ページ上部の `🌐` 切り替えバーから移動できます。
- **[コントリビューションガイド](CONTRIBUTING.md)** — 開発環境構築、テスト実行、PR チェックリスト。
- **[変更履歴](CHANGELOG.md)** · **[セキュリティ＆プライバシー](SECURITY.md)** · **[MIT ライセンス](../../../LICENSE)**
