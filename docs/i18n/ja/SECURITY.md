🌐 **言語:** [English](../../../SECURITY.md) · [Português (BR)](../pt-br/SECURITY.md) · [Español](../es/SECURITY.md) · [Deutsch](../de/SECURITY.md) · [Français](../fr/SECURITY.md) · **日本語** · [中文](../zh/SECURITY.md) · [Русский](../ru/SECURITY.md)

# セキュリティ＆プライバシーポリシー

## ローカルファーストのプライバシー設計

Hand MPRIS は Webカメラ、（オプションで）マイク、およびデスクトップ入力制御を使用するため、プライバシー保護と多層防御（defense-in-depth）をアーキテクチャの根幹に組み込んでいます：

- **100% ローカル映像処理**：Webカメラのフレームはすべて MediaPipe を介してお使いのコンピュータのメモリ内だけで処理されます。映像や画像が端末外へ送信されることは一切ありません（Picture Mode でご自身がローカルのピクチャフォルダへ明示的に保存した写真を除く）。マスタースイッチをオフにすると、カメラデバイスは即座に解放されます。
- **テレメトリおよび分析データの完全非収集**：Hand MPRIS は利用統計、クラッシュレポート、広告 ID、トラッキングデータを一切収集しません。
- **オフライン認識とオンライン検索の明確な分離**：ローカル認識処理（ハンドトラッキング、ジェスチャー認識、バーチャルマウス、ローカル Whisper による音声文字起こし）と、ユーザーが明示的に開くよう指示したメディアや Web サイトを解決するためのオプションのオンラインサービスとは明確に分離されています。

---

## オフライン vs. オンラインのデータフロー

| コンポーネント | オフライン / ローカル | ネットワーク / オンライン挙動 |
| :--- | :---: | :--- |
| **Webカメラ＆ハンドトラッキング（`MediaPipe`）** | ✅ 100% ローカル | なし（初回限定の検証済みモデルダウンロード後） |
| **MPRIS / Windows メディア / 音量 / バーチャルマウス / 写真タイマー** | ✅ 100% ローカル | なし |
| **音声 STT — 自動言語判定（`faster-whisper`）** | ✅ 100% ローカル CPU | なし（オプションの HuggingFace モデルダウンロード後） |
| **音声 STT — 手動言語選択（`SpeechRecognition`）** | — | ユーザーが手動で非 Whisper モードを選択した場合のみ、録音された短い音声クリップを Google Speech Recognition API へ送信 |
| **音声インテント解決** *(ユーザーがオンラインコンテンツを要求した場合のみ)* | — | YouTube Music（`ytmusicapi`）、YouTube 検索、Wikidata（`P856` 公式 Web サイト）を呼び出すか、ブラウザで Google / DuckDuckGo を開く |
| **連携ブラウザ拡張機能ブリッジ** | ✅ ループバック限定 | `127.0.0.1:38471` に厳格バインドされたローカルホスト HTTP |

---

## 初回起動時のモデルダウンロードとチェックサム検証

1. **MediaPipe Hand Landmarker（`hand_landmarker.task`、約 7.5 MB）**
   - **タイミング**：初回起動時にローカル（`assets/hand_landmarker.task` またはユーザーアプリデータディレクトリ）に存在しない場合のみ自動ダウンロードされます。
   - **取得元**：`https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
   - **整合性チェック**：トラッカーの初期化ごとに毎回（`src/hand_mpris/tracker.py` → `src/hand_mpris/resources.py`）、新規ダウンロードされたファイルと既存のローカル／キャッシュ済みファイルの双方について、固定された **SHA-256** ダイジェストと照合検証されます：
     ```text
     fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1
     ```
     ダウンロード済みまたはキャッシュ済みファイルが SHA-256 検証に失敗した場合、一時ファイルは直ちに削除され、Hand MPRIS は未検証モデルの読み込みを拒否します（自動ダウンロードが有効な場合は検証済みコピーを再取得し、無効な場合は安全側へフェイルクローズします）。
2. **オプションのローカル Whisper モデル（`base` 約 145 MB または `small` 約 460 MB）**
   - **タイミング**：ユーザーが **Auto-Detect Language (Local Whisper)** を有効にして音声アシスタントをオンにした場合のみダウンロードされます。
   - **取得元**：`faster-whisper` / HuggingFace Hub 経由でローカルにダウンロード・キャッシュされます（`huggingface_hub` が LFS SHA-256 ハッシュによりファイル整合性を管理します）。

---

## ローカルホスト・ブラウザブリッジのセキュリティ制御

連携ブラウザ拡張機能は `http://127.0.0.1:38471` を介して Hand MPRIS と通信します。独立したセキュリティ強化レビューに基づき、`src/hand_mpris/tab_manager.py` および `browser_extension/background.js` に以下の制御を強制実装しています：

1. **ループバック限定バインド**：HTTP サーバーは厳格に `127.0.0.1` のみにバインドされ、LAN やインターネットからは一切到達できません。
2. **DNS リバインディング対策（`Host` 検証）**：すべてのリクエストは `127.0.0.1` または `localhost`（任意のポート番号付き可）に一致する `Host` ヘッダを持つ必要があります。それ以外の `Host` ヘッダを含むリクエストは `403 Forbidden` で拒否されます。
3. **拡張機能限定の `Origin` ポリシー（ワイルドカード CORS 禁止）**：ワイルドカード `Access-Control-Allow-Origin: *` は**決して**返しません。一般の Web ページの `Origin`（例：`https://evil.example`）を持つリクエストは `403 Forbidden` で拒否されます。ブラウザ拡張機能のオリジン（`chrome-extension://`、`moz-extension://`、`safari-web-extension://`、`extension://`）のみを受け入れ、`Vary: Origin` および `Cache-Control: no-store` とともに反射します。
4. **リクエストサイズ上限とスキーマ検証**：`POST /ack` は厳格な `64 KB`（`65,536` バイト）の `Content-Length` 上限を課し（超過時は `413 Payload Too Large` を返却）、JSON オブジェクトペイロードを必須とします。
5. **URL スキーム検証と所有権分離**：
   - `ManagedTabManager.open_url()` と `browser_extension/background.js` の両方で `http://` および `https://` URL のみを受け入れます（`file://`、`javascript:`、`chrome://`、`data:` 等は拒否）。
   - コマンドは `X-Instance-ID` によってブラウザインスタンス単位でルーティングされ、`close` は Hand MPRIS が明示的に開いて追跡しているタブのみを閉じます。ユーザーが開いたタブは決して閉じません。

---

## サポート対象バージョン

| バージョン | サポート状況 |
| :--- | :--- |
| `1.1.x` *(現行：`v1.1.1`)* | サポート対象 |
| `1.0.x` | セキュリティ修正のみ |
| `< 1.0.0` | 非サポート（`1.1.x` へアップグレードしてください） |

## 脆弱性の報告方法

セキュリティ上の脆弱性（例：ローカルホスト・ブラウザブリッジ、拡張機能メッセージ処理、モデルダウンロード検証、パス処理など）を発見された場合は、悪用詳細を含む公開 Issue を作成**しないでください**。

代わりに、リポジトリの **GitHub Security Advisories**（`Security → Advisories → Report a vulnerability`）経由で非公開に報告するか、メンテナーへ直接ご連絡ください。報告を受け次第速やかに確認し、修正の調整を行います。
