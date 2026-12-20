🌐 **言語:** [English](../../../CHANGELOG.md) · [Português (BR)](../pt-br/CHANGELOG.md) · [Español](../es/CHANGELOG.md) · [Deutsch](../de/CHANGELOG.md) · [Français](../fr/CHANGELOG.md) · **日本語** · [中文](../zh/CHANGELOG.md) · [Русский](../ru/CHANGELOG.md)

# 変更履歴（Changelog）

**Hand MPRIS** における注目すべき変更はすべてこのファイルに記録されます。

## [1.1.1] - 2026-12-16
### セキュリティ
- **MediaPipe モデルの常時 SHA-256 検証**：`HandTracker` がファイルの欠損時だけでなく**毎回**の初期化時に `resources.py` 経由で SHA-256 検証（キャッシュ済みおよび新規ダウンロードの `hand_landmarker.task` 双方）を強制するようにし、ランタイム読み込みを `SECURITY.md` のポリシーに完全準拠させました。
### 修正
- **Whisper のライフサイクルと並行性競合（レースコンディション）**：
  - トラッキングサービスがオフになった際（`stop()`、ワーカー終了、停止中の設定変更時）にローカル Whisper を即座にアンロードするよう修正。
  - 世代トークン（generation tokens）を用いてモデル読み込みを直列化。`unload()` が古い進行中プリロードをキャンセル・破棄し、モデル切り替え（`base` ↔ `small`）時には新モデルの確保**前**に旧モデルを破棄して GC 実行（両方が同時に RAM 上に残らないように）し、重複・並行ロード時は単一のモデルインスタンスを再利用します。
- **サービス ON/OFF サイクルに伴うメモリ増加の解消**：
  - 常駐する単一のデーモン映像ワーカースレッドと遅延初期化された `HandTracker` を再利用するように変更（`stop()` 時には Webカメラを即座に解放しつつ、トラッカー自体のクローズはアプリ `shutdown()` 時のみ実行）。これにより MediaPipe LiteRT/XNNPACK の破棄時リークおよび Linux glibc のスレッドごとの malloc アリーナ増殖を防止します。
  - `WhisperAutoSTT` でも単一の常駐デーモンローダースレッドを再利用し、停止時に Qt プレビューバッファ／`QPixmapCache` をクリア、解放されたネイティブアロケータ領域をトリム（Linux では `malloc_trim(0)`、Windows では `EmptyWorkingSet`）するようにしました。

## [1.1.0] - 2026-12-16
### 追加
- **ワイドスクリーン・マルチタブダッシュボード UI**：PySide6 インターフェースを刷新。上部のリアルタイムテレメトリバー（`Webcam`、`MPRIS / Mode`、`Voice`、`FPS`、グローバル Service スイッチ）、左側のアイコン＋ラベル付きナビゲーションレール（`Home`、`Gestures`、`Air-Mouse`、`Picture`、`Voice`、`Themes`、`Settings`、`About`）、モード連動リアルタイムジェスチャー活動メーター、自動スクロールするタイムスタンプ付きアクションログ、CPU/RAM テレメトリバーを搭載しました。
- **リアルタイム Audio & Media Status カード**：再生中のアルバムアート、曲名・アーティスト名、クリック可能な `Previous` / `Play-Pause` / `Next` ボタン、再生進捗タイムライン、そして Linux の MPRIS2 / PipeWire / PulseAudio および Windows の GSMTC / WASAPI と同期する発光デザイン仕様の **Circular Volume Gauge** を表示します。
- **第 5 のテーマ — Olive & Soft Purple**：温かみのあるアースカラーのオリーブ地と柔らかなラベンダーパープルのアクセントを組み合わせた新テーマを、Lavender（デフォルト）、Soft Pink & White、Cozy Blue、Twilight Dark に追加。インタラクティブなビジュアル **Themes** ギャラリータブも実装しました。
- **FPS 優先カメラピクセルフォーマット・ネゴシエーション**：解像度設定の横に `Auto` / `MJPEG` / `YUYV`（Linux V4L2）および `Auto` / `MJPEG` / `YUY2`（Windows DirectShow）コンボボックスを追加。`Auto` はカメラドライバと直接交渉し、非圧縮 YUV が解像度や FPS を制限する場合は MJPEG を選択し、画質よりも FPS を優先します。
- **両手 Air-Mouse モード（メインハンド＋サブハンドピンチによる X/Y スクロール）**：Air-Mouse 設定で **Right** または **Left** のメインハンドを選択可能。サブハンドで親指＋人差し指をピンチしている間、メインハンドの動きが Linux（`evdev.UInput` / `xdotool`）および Windows（`Win32 SendInput`）上で滑らかな 2D X/Y スクロールへシームレスに切り替わります。
### 変更
- アクションログが時系列順に末尾へ追記され、最新エントリへ自動スクロールするようになりました。
- カメラプレビュー HUD の矢印・ダッシュ記号を OpenCV フォント向けに正規化し、モード間で列幅が安定するよう改善しました。

## [1.0.1] - 2026-12-15
### 追加
- **MediaPipe モデルの自動ダウンロード**：初回起動時に `hand_landmarker.task` が存在しない場合、自動で取得する機能を追加（手動ダウンロード不要）。
- **Wheel 対応パッケージング**：`icon.png` を `hand_mpris/data/` に同梱し、`pyproject.toml` に完全な PyPI メタデータおよび classifiers を整備。
- **オープンソースコミュニティ基盤**：クロスプラットフォーム GitHub Actions CI（`ubuntu-latest` & `windows-latest`）、Issue/PR テンプレート、`CONTRIBUTING.md`、`CHANGELOG.md`、`SECURITY.md`、README のテーマショーケース＆プライバシーセクションを追加。
### 削除
- 廃止された旧 GTK4 用 `assets/lavender.css` を削除しました。

## [1.0.0] - 2026-12-15
### 追加
- **クロスプラットフォーム Linux & Windows サポート** *(macOS は将来の予定機能として記載)*：
  - GSMTC（`winrt-Windows.Media.Control`）によるネイティブ Windows メディア操作と、`pycaw` による WASAPI マスター音量制御（Win32 メディア／音量キーへのフォールバック付き）。
  - ネイティブ Win32 `user32.SendInput` バーチャルマウスバックエンド（相対モードおよび絶対バーチャルデスクトップモード）。
  - Windows DirectShow / Media Foundation による Webカメラ検出、Known Folders（`FOLDERID_Pictures`）、`%APPDATA%` 設定保存、Windows ブラウザ検出。
- **統一された PySide6 (Qt 6) デスクトップインターフェース**：
  - Linux と Windows の両方で一貫した心地よいカードベース UI を提供（Linux 側のシステム GTK4 バインディング不要）。
  - **ライブ切り替え可能な 4 テーマ**：**Lavender (Default)**、**Soft Pink & White**、**Cozy Blue**、**Twilight Dark**、およびテーマに調和したカメラプレビューオーバーレイ。
  - **OS 自動認識 About ダイアログ**：ホスト OS（例：`Linux · Ubuntu ... (Wayland)` や `Windows · Windows 11`）を自動検出して表示。コピー可能なデバッグ情報、独立した **Credits** タブおよび **Third-Party Software** タブを搭載。

## [0.3.0] - 2026-12-12
### 変更
- **Voice Assistant**（1本指音声コマンド、デフォルト再生プラットフォーム、検索エンジン、ブラウザ選択、8言語ローカル Whisper 自動判定、Whisper モデルサイズ、手動音声言語、FILO バックグラウンドタブ管理）を実験的機能から昇格させ、独立した正式セクションとしました。
### 追加
- **実験的マウス操作モード（Experimental Mouse Control Mode）**：ハンドトラッキングによるバーチャルポインタ（`evdev.UInput` / `xdotool`）、相対（トラックパッド）と絶対（画面マップ）の切替、親指＋人差し指の左クリック／長押しドラッグ、親指＋中指の右クリック、モード適応型 UI を実装。
- **実験的写真撮影モード（Experimental Picture Capture Mode）**：手を開く→閉じるのハンズフリーカウントダウンシャッター（`1–15s`）、Lavender プレビューのカウントダウンリング＆シャッターフラッシュを搭載し、設定可能な日付フォーマット（デフォルト `dd-MM-yy`）で `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` にクリーンな JPEG を保存。
- **実験的・円形人差し指ボリューム（Experimental Circular Index-Finger Volume）**：MPRIS モードで人差し指を画面に向けて時計回り（音量＋）／反時計回り（音量−）に回す操作を追加。直立 1本指の音声アシスタントとクリーンに共存します。

## [0.2.1] - 2026-12-12
### 追加
- **Spotify Web Connect フォールバック**：MV3 拡張機能（`browser_extension/`）が `open.spotify.com` タブを検出し、Spotify Connect が別デバイスへストリーミングしてブラウザが D-Bus MPRIS2 登録を解除した場合でも再生／一時停止／次へ／前へを制御できるようにしました。
- マルチインスタンス向け `X-Instance-ID` ブラウザ拡張機能ルーティングと検証済みタブ所有権チェックを追加。

## [0.2.0] - 2026-12-08
### 追加
- LLM 不要の多言語 **Voice Intent Router** を実装。YouTube Music プレイリスト／楽曲（`ytmusicapi`）、YouTube 動画の明示指定、公開 Wikidata `P856` API を用いた統一 Web サイト検索、Google/DuckDuckGo 検索、音声による直接 MPRIS 操作に対応。
- 2本指タブクローズのための厳密な Python 側 **FILO (LIFO) タブスタック**を導入。

## [0.1.0] - 2026-12-06
### 追加
- 初回リリース：Webカメラによるハンドジェスチャー MPRIS2 制御（開閉による再生・一時停止、アンカー基準の左右スライド曲送り、PipeWire フォールバック付き連続ステップ上下音量調整）、マルチカメラ V4L2 セレクタ、Lavender GTK4 デスクトップ UI、オプションのオフライン 8言語 `faster-whisper` 音声検索、MIT ライセンス。
