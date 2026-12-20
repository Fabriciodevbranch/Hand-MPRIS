🌐 **言語:** [English](../../ARCHITECTURE.md) · [Português (BR)](../pt-br/ARCHITECTURE.md) · [Español](../es/ARCHITECTURE.md) · [Deutsch](../de/ARCHITECTURE.md) · [Français](../fr/ARCHITECTURE.md) · **日本語** · [中文](../zh/ARCHITECTURE.md) · [Русский](../ru/ARCHITECTURE.md)

# Hand MPRIS — アーキテクチャ＆技術リファレンス

本ドキュメントでは、開発者およびパワーユーザー向けの包括的な技術リファレンスを提供します：プラットフォーム互換性、ジェスチャーリファレンス表、スレッド構成およびシステムアーキテクチャ図、プロジェクト構造、CLI オプション、設定キー一覧を網羅しています。

---

## 対応プラットフォーム

| プラットフォーム | ステータス | メディア＆音量スタック | バーチャルマウス |
| :--- | :--- | :--- | :--- |
| **Linux** *(Wayland & X11)* | **対応済み** | Direct D-Bus MPRIS2（`dbus-next`）+ PipeWire（`wpctl`）／PulseAudio（`pactl`） | `evdev.UInput`（`/dev/uinput`）／`xdotool`（X11） |
| **Windows** *(Windows 10 & 11)* | **対応済み** | Windows GSMTC（`winrt-Windows.Media.Control`）+ Core Audio WASAPI（`pycaw`）／Win32 キー | ネイティブ Win32 `user32.SendInput` |
| **macOS** | **計画中（将来対応）** | 将来のリリースで対応予定 | 将来のリリースで対応予定 |

---

## ジェスチャーリファレンス

### メディアモード（デフォルト）
| ジェスチャー | 条件 | アクション |
| :--- | :--- | :--- |
| **開いた手 → 拳を握る** | `1.0s` 以内に `OPEN → CLOSED` を確定 | `Pause()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **握った拳 → 手を開く** | `1.0s` 以内に `CLOSED → OPEN` を確定 | `Play()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **左スライド** | 開いた手で水平アンカー変位 > しきい値 | `Next()` *(戻りバウンス抑制クールダウン付き)* |
| **右スライド** | 開いた手で水平アンカー変位 > しきい値 | `Previous()` *(戻りバウンス抑制クールダウン付き)* |
| **上下移動** | 開いた手 *(円形ボリュームが OFF のとき)* | 音量 `+step%` / `-step%` *(画面下部 15% ガード付き)* |
| **人差し指を向けて時計回り／反時計回り** *(実験的)* | 円形人差し指ボリュームが有効 | 音量 `+step%`（時計回り）／`-step%`（反時計回り） |
| **指 1 本を直立** | 音声アシスタント有効 *(静止保持)* | マイクを開き録音開始 |
| **指 1 本 → 閉じる** | 音声録音中 | 文字起こし・インテント解析・アクション実行 |
| **指 2 本を開く** | 音声アシスタント有効 | アプリが開いた最上位タブ／ウィンドウをポップして閉じる（FILO） |

### マウス操作モード *(実験的 — 両手対応)*
| ジェスチャー | アクション |
| :--- | :--- |
| **メインハンドを動かす** *(右手または左手)* | カーソル移動（相対トラックパッドまたは絶対画面マップ） |
| **メインの親指＋人差し指の輪** | 左クリック *(ドラッグ有効時は長押しドラッグ)* |
| **メインの親指＋中指の輪** | 右クリック |
| **サブの親指＋人差し指をピンチ保持** | 離すまでメインハンドの動きを滑らかな **2D X & Y スクロール**へ切り替え *(実行中のドラッグを安全に終了し、アンカーをリセット)* |

### 写真撮影モード *(実験的)*
| ジェスチャー | アクション |
| :--- | :--- |
| **手を開く → 閉じる** | 調整可能なカウントダウンタイマー開始（`1`–`15s`、デフォルト `3s`） |
| **手を下ろしてポーズ** | タイマーはハンズフリーで進行し、クリーンな JPEG を `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` に保存 |

---

## システムアーキテクチャ

編集可能な draw.io 版は [`docs/architecture.drawio`](../../architecture.drawio) にあります。

```mermaid
flowchart LR
    subgraph UI["PySide6 (Qt 6) メインスレッド · Linux & Windows"]
        Win["HandMprisWindow\n(マルチタブ・ワイドスクリーンダッシュボード)"]
        Dash["dashboard_widgets.py + media_card.py\n(テレメトリバー · メーター · Now Playing · 音量リング · 自動スクロールログ)"]
        Themes["themes.py\n(Lavender · Soft Pink · Blue · Olive & Soft Purple · Dark)"]
        About["AboutDialog\n(OS 検出 · クレジット · 法的情報)"]
        Prev["QLabel プレビュー\n(テーマ対応 HUD · 最新フレームスロット)"]
        Cfg["AppConfig\n(~/.config または %APPDATA%)"]
    end

    subgraph Vision["常駐映像ワーカースレッド (再利用可能 HandTracker)"]
        Cam["CameraCapture\n(V4L2 / DirectShow · Auto/MJPEG/YUYV/YUY2 FPS 優先)"]
        Track["HandTracker\n(MediaPipe 両手検出 · resources.py 経由の常時 SHA-256 検証)"]
        Router["GestureService\n(app_mode ルーター + 停止時 trim_process_memory)"]
        FSM["GestureRecognizer\n(メディア + 円形ボリューム)"]
        MouseT["MouseGestureTracker\n(両手メインカーソル + サブピンチ X/Y スクロール)"]
        PicT["PictureCaptureController\n(Open->Close カウントダウン)"]
        Cam --> Track --> Router
        Router --> FSM
        Router --> MouseT
        Router --> PicT
    end

    subgraph Media["クロスプラットフォーム・メディア＆音声 (asyncio)"]
        LinuxM["Linux: MprisController\n(dbus-next + wpctl / pactl)"]
        WinM["Windows: WindowsMediaController\n(GSMTC + pycaw WASAPI)"]
    end

    subgraph ExpOut["実験的出力"]
        MouseOut["MouseInputController\n(Linux uinput/xdotool · Win32 SendInput · ΣΔ サブピクセル＆スクロール)"]
        PicOut["save_picture()\n(XDG / Win32 Pictures/hand_mpris_date/)"]
    end

    subgraph Voice["音声アシスタント＆タブブリッジ・スレッド"]
        Mic["MicrophoneRecorder\n(pw-record / sounddevice)"]
        STT["手動 SpeechRecognition または WhisperAutoSTT\n(8言語 INT8 · 常駐ローダー · 停止時自動アンロード)"]
        Intent["voice_intents.py\n(多言語インテントパーサー)"]
        Res["resolvers.py\n(ytmusicapi · YouTube · Wikidata P856 · Google)"]
        Tab["ManagedTabManager\n(FILO スタック · 堅牢化 127.0.0.1:38471 ブリッジ)"]
        Mic --> STT --> Intent --> Res --> Tab
    end

    Win -->|"開始 / 停止 / ライブ設定＆モード"| Router
    Router -->|"Qt シグナル"| Prev
    Media -->|"Now Playing + 音量"| Dash
    FSM --> Media
    MouseT --> MouseOut
    PicT -->|"未加工クリーン BGR フレーム"| PicOut
    Intent -.->|"単独音声メディア操作"| Media
    FSM -->|"1本指音声 / 2本指 FILO クローズ"| Voice
    Media -.->|"Spotify Web Connect"| Tab
    Tab <-->|"ロングポール / Ack (Host/Origin 検証済み)"| Ext["browser_extension/ (MV3 v1.1.1)\nFILO タブ & open.spotify.com"]
```

---

## ライフサイクル、メモリ管理＆セキュリティ強化（v1.1.1）

- **MediaPipe モデルの常時 SHA-256 検証**：`HandTracker` は**毎回**の初期化時（キャッシュ済みおよび新規ダウンロードの `hand_landmarker.task` 双方）に `resources.py` 経由で固定 SHA-256 検証を強制し、改ざんまたは破損したモデルの読み込みを拒否します。
- **常駐ワーカー＆ON/OFF サイクルを通じたフラットな RSS**：`GestureService` は `start()`/`stop()` サイクル間で単一の常駐デーモン映像スレッドと遅延初期化された `HandTracker` を再利用します（`stop()` 時に `CameraCapture` を即座に解放し、`HandTracker` のクローズは `shutdown()` 時のみ実行）。さらにプレビューバッファ＆`QPixmapCache` をクリアし、`platform_info.trim_process_memory()`（Linux の `malloc_trim(0)`／Windows の `EmptyWorkingSet`）を呼び出します。
- **Whisper 自動アンロード＆競合のないモデル切り替え**：`WhisperAutoSTT` は単一の常駐ローダースレッド、単調増加する世代トークン、厳格なロック順序（`_load_lock` → `_state_lock`）を採用。サービスがオフになるたびに Whisper をアンロードし、サイズ切り替え（`base` ↔ `small`）時には新モデルを確保する前に旧モデルを破棄・回収します。
- **堅牢化されたローカルホスト・ブラウザブリッジ**：ループバック限定バインド（`127.0.0.1:38471`）、DNS リバインディング対策の `Host` チェック、拡張機能限定の `Origin` 検証（ワイルドカード CORS 禁止）、`64 KB` ボディサイズ上限、厳格な `http(s)` URL 検証を強制します。

---

## プロジェクト構造

```text
Hand-MPRIS/
├── LICENSE                          # MIT ライセンス
├── pyproject.toml                   # クロスプラットフォーム・パッケージ設定、PyPI メタデータ＆OS マーカー
├── README.md                        # 訪問者向け概要＆クイックインストール
├── CONTRIBUTING.md                  # 開発環境構築＆PR ガイドライン
├── CHANGELOG.md                     # リリース履歴
├── SECURITY.md                      # プライバシー＆脆弱性報告ポリシー
├── .github/
│   ├── workflows/ci.yml             # クロスプラットフォーム CI (ubuntu-latest & windows-latest)
│   ├── workflows/release.yml        # GitHub Release バイナリ自動ビルド＆PyPI ビルド
│   └── ISSUE_TEMPLATE/              # バグ報告＆機能要望フォーム
├── docs/
│   ├── ARCHITECTURE.md              # 本技術リファレンス
│   ├── NERD_MATH.md                 # ガチ数学徹底解説 (英語)
│   ├── NERD_MATH_pt-br.md           # ガチ数学徹底解説 (ブラジルポルトガル語)
│   ├── i18n/                        # 7 言語向けローカライズドキュメント (pt-br, es, de, fr, ja, zh, ru)
│   ├── architecture.drawio          # 編集可能な draw.io システムアーキテクチャ図
│   └── screenshots/                 # README デモ GIF＆5 テーマショーケース画像
├── browser_extension/               # Manifest V3 連携拡張機能のソースコピー
├── src/
│   └── hand_mpris/
│       ├── __init__.py              # パッケージバージョン (__version__ = "1.1.1")
│       ├── main.py                  # CLI＆GUI エントリポイント
│       ├── resources.py             # Wheel 同梱アセット探索＆モデルの常時 SHA-256 検証
│       ├── platform_info.py         # OS 検出＆ネイティブメモリトリム (malloc_trim / EmptyWorkingSet)
│       ├── config.py                # 型付き AppConfig＆JSON 永続化
│       ├── camera.py                # Linux V4L2 / Windows DirectShow マルチカメラキャプチャ＆Auto/MJPEG/YUYV/YUY2 ネゴシエーション
│       ├── tracker.py               # MediaPipe 両手 HandLandmarker ラッパー -> HandFrame (SHA-256 強制検証)
│       ├── gestures.py              # スケール不変メディア FSM + 円形ボリューム
│       ├── mouse_gestures.py        # 両手メインカーソルアンカー + サブピンチ X/Y スクロールトラッカー
│       ├── mouse_controller.py      # ΣΔ サブピクセル＆スクロール累積器付き Linux uinput/xdotool + Win32 SendInput バックエンド
│       ├── picture_mode.py          # カウントダウンシャッター + XDG/Win32 Pictures 保存
│       ├── mpris.py                 # Linux D-Bus MPRIS2 + wpctl/pactl + ファクトリ
│       ├── windows_media.py         # Windows GSMTC + WASAPI (pycaw) + キーフォールバック
│       ├── voice_intents.py         # 8言語 LLM 不要インテントパーサー
│       ├── resolvers.py             # YouTube Music、YouTube、Wikidata P856、検索リゾルバ
│       ├── voice_search.py          # クロスプラットフォーム・マイク収録＆音声パイプライン
│       ├── whisper_stt.py           # オフライン 8言語 faster-whisper INT8 (常駐ローダー + 停止時自動アンロード)
│       ├── tab_manager.py           # 堅牢化ローカルホスト HTTP ブリッジ (FILO スタック + Spotify Web Connect)
│       ├── service.py               # マルチモード・ライフサイクルコーディネーター (常駐ワーカー + 再利用可能 HandTracker)
│       ├── data/                    # Wheel 同梱アセット (icon.png & browser_extension/)
│       └── ui/
│           ├── app.py               # PySide6 QApplication ブートストラップ
│           ├── themes.py            # 切替可能な 5 種類の QSS テーマ (Lavender, Soft Pink, Blue, Olive & Soft Purple, Dark)
│           ├── widgets.py           # アニメーション ToggleSwitch＆カード設定行
│           ├── dashboard_widgets.py # 上部テレメトリバー、サイドバーレール、ライブメーター、自動スクロールログ＆テーマギャラリーカード
│           ├── media_card.py        # リアルタイム Audio & Media Status カード + 発光円形ボリュームゲージ
│           ├── window.py            # ワイドスクリーン・マルチタブ PySide6 QMainWindow
│           ├── about_dialog.py      # OS 自動認識 About ダイアログ (About, Credits, Legal)
│           └── overlay.py           # テーマ＆モード対応 OpenCV HUD オーバーレイ描画
└── tests/                           # 18 テストスイートにわたる 112 件の単体テスト
```

---

## CLI の使い方＆設定キー

```bash
# デスクトップ UI を起動
hand-mpris

# 実験的モードで直接起動
hand-mpris --mode mouse
hand-mpris --mode picture

# 利用可能な Webカメラ一覧を表示、またはヘッドレス実行
hand-mpris --list-cameras
hand-mpris --headless --camera /dev/video2 --player chrome --debug
```

設定は `~/.config/hand-mpris/config.json`（Linux）または `%APPDATA%\hand-mpris\config.json`（Windows）に自動保存されます：
- **外観（Appearance）**：`ui_theme`（`"lavender"`、`"pink"`、`"blue"`、`"olive"`、`"dark"`）
- **モード＆カメラ（Mode & Camera）**：`app_mode`（`"mpris"`、`"mouse"`、`"picture"`）、`service_enabled`、`camera_device`、`camera_format`（`"auto"`、`"mjpeg"`、`"yuyv"`）、`mirror_video`、`show_preview`、`show_tracking_overlay`、`frame_width`、`frame_height`、`target_fps`
- **メディア感度（Media Sensitivity）**：`swipe_sensitivity`、`volume_sensitivity`、`volume_step_percent`、`pose_responsiveness`、`swipe_cooldown_sec`、`entry_grace_sec`、`open_close_window_sec`、`bottom_edge_guard`、`require_open_for_motion`、`preferred_player`、`fallback_system_volume`
- **音声アシスタント（Voice Assistant）**：`experimental_voice_search`、`voice_browser`、`voice_language`、`voice_auto_language`、`voice_whisper_model`（`"base"` / `"small"`）、`voice_default_music_service`（`"ytmusic"` / `"youtube"`）、`voice_search_engine`（`"google"` / `"duckduckgo"`）、`voice_site_shortcuts`
- **実験的モード（Experimental Modes）**：`experimental_circular_volume`、`mouse_primary_hand`（`"right"` / `"left"`）、`mouse_tracking_mode`（`"relative"` / `"absolute"`）、`mouse_sensitivity`、`mouse_smoothing`、`mouse_pinch_sensitivity`、`mouse_active_margin`、`mouse_drag_enabled`、`picture_countdown_sec`（`1`–`15`）、`picture_date_format`（デフォルト `"dd-MM-yy"`）

---

## 連携ブラウザ拡張機能（バックグラウンド FILO タブ＆Spotify Web Connect）

パッケージ内に直接同梱されており（`hand_mpris/data/browser_extension/`）、アプリ内の **Voice Assistant → Extension Folder** からワンクリックで開けます：
- **Chrome / Edge / Brave**：`chrome://extensions`（または `edge://extensions`）を開く → **デベロッパーモード** をオン → **パッケージ化されていない拡張機能を読み込む** をクリック → 拡張機能フォルダを選択。
- **Firefox**：`about:debugging#/runtime/this-firefox` を開く → **一時的なアドオンを読み込む…** をクリック → `manifest.json` を選択。
