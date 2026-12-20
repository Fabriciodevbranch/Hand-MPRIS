🌐 **言語:** [English](../../NERD_MATH.md) · [Português (BR)](../pt-br/NERD_MATH.md) · [Español](../es/NERD_MATH.md) · [Deutsch](../de/NERD_MATH.md) · [Français](../fr/NERD_MATH.md) · **日本語** · [中文](../zh/NERD_MATH.md) · [Русский](../ru/NERD_MATH.md)

# Hand MPRIS を支えるガチ数学（The Nerd Math Behind Hand MPRIS）

> *「ちょっと待って——手首を 30 cm 伸ばしてスペースキーを叩くのが面倒なだけなのに、線形代数、射影幾何、角度積分、時変 IIR フィルタ、挙句の果てにはオーディオ DAC のシグマデルタ変調器まで Python アプリに引きずり込んだってマジ？」*
> —— **大正解。怠惰こそオーバーエンジニアリングの母。そして後悔は微塵もない。** ☕✋😈

これは **Hand MPRIS** に対する、一切の弁解なし・ちょっとタガが外れたガチ数学解剖レポートです。以下に登場する数式は**すべて本番コードで実際に動いています**——教科書ごっこの飾りもなければ、採用担当者をビビらせるための偽ギリシャ文字もゼロ。怪しいくらいピンポイントな定数のひとつひとつが、そのまま [`src/hand_mpris/`](../../../src/hand_mpris/) のコードに直結しています。

---

## 0. 光子から Spotify へ：完全数値パイプライン

「別に好きじゃないフリしてる曲」をだるそうに手首ひと振りでスキップするその一瞬、たった 1 枚の Webカメラフレームは応用数学の 6 つの分野に袋叩きにされています：

```mermaid
flowchart LR
    Cam["1. 光学＆符号化\nYUYV 4:2:2 vs 8×8 DCT MJPEG\ncamera.py"] --> CV["2. 線形代数\nBGR↔RGB 置換 · O(2) 鏡像反転\ncamera.py · tracker.py"]
    CV --> MP["3. 射影ビジョン\nBlazePalm + 21点 3D 推定\nP³ → P² 弱透視投影"]
    MP --> Norm["4. スケール不変幾何\n掌単位商空間 · 余弦定理\ngestures.py"]
    Norm --> Topo["5. 受容錐＆角度トラッキング\n予備動作アンカー · 角度累積\ngestures.py"]
    Norm --> DSP["6. DSP＆制御理論\n時変 IIR EMA · シュミットトリガ\nΣΔ 量子化器 · mouse_*.py"]
```

エスプレッソを片手に、この怪物を解剖していきましょう。

---

## 1. OpenCV：テンソルとしてのフレーム、USB 帯域の物理、そして鏡映の行列式

### 1.1 Webカメラ映像はただの巨大 3 次元テンソル（ただし 1990 年代の二日酔い付き）
`cv2.VideoCapture.read()`（[`camera.py`](../../../src/hand_mpris/camera.py)）がフレームを掴んでくると、OpenCV は Python に連続メモリ上の NumPy テンソルを手渡します：

$$
\mathbf{I} \in \{0, 1, \dots, 255\}^{H \times W \times 3}
$$

行 $y \in [0, H-1]$、列 $x \in [0, W-1]$ の各ピクセルはベクトル $\mathbf{p}_{y,x} \in \mathbb{R}^3$ です。ところが 30 年前の Windows 3.1 ビットマップ時代の二日酔いが未だに抜けないせいで、OpenCV は頑なにピクセルを逆順の $(B, G, R)^\top$ で格納します。一方、現代の 21 世紀を生きる MediaPipe は当然 $(R, G, B)^\top$ を要求します。

というわけで毎フレームごとに、[`tracker.py`](../../../src/hand_mpris/tracker.py) が `cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)` で夫婦喧嘩の仲裁に入り、次の $3 \times 3$ **対合直交置換行列（involutory orthogonal permutation matrix）**を叩き込みます：

$$
\mathbf{P} = \begin{pmatrix} 0 & 0 & 1 \\ 0 & 1 & 0 \\ 1 & 0 & 0 \end{pmatrix}, \qquad \mathbf{P}^\top = \mathbf{P}^{-1} = \mathbf{P}, \qquad \mathbf{P}^2 = \mathbf{I}_3, \qquad \det(\mathbf{P}) = -1
$$

固有値は $\{+1, +1, -1\}$：緑は幸せそうに無傷のまま（固有ベクトル $(0,1,0)^\top$）、グレースケールの対角線も我関せず（固有ベクトル $(1,0,1)^\top$）、そして赤と青の軸だけが容赦なくひっくり返されます（固有ベクトル $(1,0,-1)^\top$）。BGR $\leftrightarrow$ RGB を 2 回入れ替えれば文字通り恒等写像に戻る——これは心の安らぎになります。なにせ人類史における OpenCV バグの半分は「1 回入れ替えたか 2 回入れ替えたか忘れて画面の全員をスマーフ（真っ青）にしてしまう」事件なのですから。

### 1.2 なぜ `YUYV` はあなたの HD Webカメラを 1998 年の防犯カメラに変えてしまうのか
Linux で `MJPEG` のネゴシエーションを忘れた途端、まともな 720p Webカメラが突然、魂がすり減るような 10 FPS の紙芝居に落ちぶれるのはなぜか不思議に思ったことはありませんか？ いえ、「Python が遅い」せいじゃありません。**帯域幅の算数**があなたの顔面で爆笑しているのです。

[`camera.py`](../../../src/hand_mpris/camera.py) では、Hand MPRIS が Linux の **V4L2**（`VIDIOC_ENUM_FMT`、`VIDIOC_ENUM_FRAMESIZES`、`VIDIOC_ENUM_FRAMEINTERVALS`）や Windows の **DirectShow**（`CAP_DSHOW`）を直接尋問し、目の前に **`MJPEG`** があるのにドライバがこっそり **`YUYV`/`YUY2`** を押し付けてくるのを阻止します：

**`YUYV` / `YUY2`（非圧縮 4:2:2）** は隣り合う 2 ピクセルを 4 バイトに詰め込みます：$[Y_0,\; U,\; Y_1,\; V] \Rightarrow 16\text{ bits/pixel}$（$2\text{ bytes/pixel}$）。ケーブルに流し込む生データの奔流は次の通り：

$$
B_{\text{YUYV}} = W \cdot H \cdot 2 \cdot f_{\text{fps}} \cdot 8 \text{ bits/s}
$$

ここに $1280 \times 720$、$30\text{ FPS}$ を突っ込んでみましょう：

$$
B_{\text{YUYV}} = 1280 \times 720 \times 2 \times 30 \times 8 = 442{,}368{,}000\text{ bits/s} \approx 442.4\text{ Mbps}
$$

ここで**単一の高速帯域 USB 2.0 アイソクロナス・エンドポイント**の上限を見てみましょう——標準的な UVC Webカメラが家賃を払って間借りしている専用ストリーミング車線です（※USB 2.0 のすべての転送モードと混同しないこと。バルク転送や複数エンドポイントのスケジュールは別ルールで動きます）。1 つの高速帯域アイソクロナス・エンドポイントが $125\;\mu\text{s}$ のマイクロフレームあたりに運べるのは最大 $3 \times 1024 = 3072\text{ bytes}$（$8000\text{ microframes/s}$）：

$$
B_{\text{USB 2.0 1-EP iso}} = 3072 \times 8000 \times 8 = 196.6\text{ Mbps} \quad (\approx 24.58\text{ MB/s})
$$

$1280\times720$ の `YUYV` フレーム 1 枚は $1.843\text{ MB}$ もあるため、単一 UVC アイソクロナス管は物理的に `YUYV` を $\lfloor 24.576 / 1.843 \rfloor \approx 13\text{ FPS}$ で頭打ちにします——そしてカメラのファームウェアが慈悲深く（？）それを **10 FPS** に切り捨てるのです（1080p ともなればシネマティックな **5 FPS**！）。たとえこのアプリを手書きアセンブリで書き直したとしても、その USB 2.0 アイソクロナス・エンドポイントはニヤリと笑って毎秒 10 フレームしか渡してくれません。

**`MJPEG`（2 次元離散コサイン変換圧縮）** は各チャンネルを $8 \times 8$ のタイルに切り刻み、**正規直交 2D DCT-II コサイン基底**へと射影します：

$$
F(u, v) = \frac{1}{4}\,C(u)\,C(v)\sum_{x=0}^{7}\sum_{y=0}^{7} f(x, y)\cos\!\left[\frac{(2x+1)u\pi}{16}\right]\cos\!\left[\frac{(2y+1)v\pi}{16}\right]
$$

ここで $C(0) = 1/\sqrt{2}$、$k \in \{1,\dots,7\}$ に対して $C(k) = 1$ です。量子化 $\hat{F}(u,v) = \mathrm{round}(F(u,v)/Q(u,v))$ は高周波のセンサーノイズ（と、あなたの毛穴のディテール——どういたしまして）を容赦なく焼却しつつ手のシルエットをくっきり残し、**10:1〜15:1 の圧縮率**（720p30 で約 $30\text{–}45\text{ Mbps}$）を達成してヌルヌルの **30 FPS** を蘇らせます。

OpenCV が `YUYV` または `MJPEG` を YCbCr にデコードしたら、**BT.601 アフィン変換**で輝度・色差を RGB へ引き戻します：

$$
\begin{pmatrix} R \\ G \\ B \end{pmatrix} = \begin{pmatrix} 1 & 0 & 1.402 \\ 1 & -0.344136 & -0.714136 \\ 1 & 1.772 & 0 \end{pmatrix} \begin{pmatrix} Y \\ C_b - 128 \\ C_r - 128 \end{pmatrix}
$$

### 1.3 鏡像反転、群論、そしてコードベース史上もっとも性格の悪いマイナス符号
`mirror_video = True` のとき、[`camera.py`](../../../src/hand_mpris/camera.py) は `cv2.flip(frame, 1)` で画像を左右反転します：

$$
\begin{pmatrix} x' \\ y' \\ 1 \end{pmatrix} = \underbrace{\begin{pmatrix} -1 & 0 & W - 1 \\ 0 & 1 & 0 \\ 0 & 0 & 1 \end{pmatrix}}_{\mathbf{T}_{\text{mirror}}} \begin{pmatrix} x \\ y \\ 1 \end{pmatrix}
$$

$2 \times 2$ の線形部分行列 $\mathbf{M} = \mathrm{diag}(-1, 1)$ をじっくり睨みつけてください。その行列式は：

$$
\det(\mathbf{M}) = -1 \implies \mathbf{M} \in O(2) \setminus SO(2)
$$

これは**向きを反転させる鏡映（orientation-reversing reflection）**——数学界における「左足の靴を右足に履き替えて何食わぬ顔をする」行為です。線形代数に覚えがある人なら、向きを反転させる写像が 2 次元外積に何をしでかすかお見通しでしょう：

$$
(\mathbf{M}\mathbf{u}) \times (\mathbf{M}\mathbf{v}) = \det(\mathbf{M})\,(\mathbf{u} \times \mathbf{v}) = -(\mathbf{u} \times \mathbf{v})
$$

この**たったひとつの性格の悪いマイナス符号**は、現行犯で捕まえるまで 2 つもの別々の機能を盛大にガスライティングしていました：
1. **左右の利き手判定（キラリティ）**（[`tracker.py`](../../../src/hand_mpris/tracker.py)）：MediaPipe の `HandLandmarker` は「どうせみんな自撮りミラー（$\mathbf{M}$ 適用済み）が好きなんでしょ」と決めつけています。そこで `mirror_video` をオフにするとキラリティが反転してしまうため、`normalize_handedness()` がキラリティに $-1$ を掛ける（`"Left"` $\leftrightarrow$ `"Right"` を入れ替える）ことで、両手 Air-Mouse が突然「自分の利き手ど忘れした？」と疑心暗鬼に陥るのを防いでいます。
2. **円形ボリュームの回転符号**（[`gestures.py`](../../../src/hand_mpris/gestures.py)）：鏡像反転は物理的な時計回りを画像空間での負の角度掃引に変えてしまいます——おかげで v0.3.0 では一時、空間の仮想ボリュームつまみが逆回しになるスリリングな仕様になっていました（詳しくは第 5 節！）。

### 1.4 凸結合による半透明オーバーレイ
[`overlay.py`](../../../src/hand_mpris/ui/overlay.py) の小洒落た半透明 HUD バッジや Picture Mode のカウントダウンリングは `cv2.addWeighted` を使っています。要は、あなたの顔の上にラベンダー色のピルがドヤ顔で浮かべるようにするための凸結合にすぎません：

$$
\mathbf{I}_{\text{out}} = \alpha\,\mathbf{I}_{\text{overlay}} + (1 - \alpha)\,\mathbf{I}_{\text{canvas}}, \qquad \alpha \in [0, 1]
$$

---

## 2. 射影幾何（$\mathbb{P}^3 \to \mathbb{P}^2$）と「掌単位」のアリバイ

### 2.1 MediaPipe はいかにしてあなたの 3D の手を 2D センサーに押し潰すか
Webカメラは古典的な**ピンホールカメラ射影** $\mathbb{P}^3 \to \mathbb{P}^2$ に従います。カメラ座標系の 3D 関節 $\mathbf{X}_i = (X_i, Y_i, Z_i)^\top$ は内部パラメータ行列 $\mathbf{K}$ を通じてピクセル座標 $(u_i, v_i)$ にぺしゃんこにされます：

$$
\tilde{\mathbf{u}}_i = \begin{pmatrix} f_x & 0 & c_x \\ 0 & f_y & c_y \\ 0 & 0 & 1 \end{pmatrix} \begin{pmatrix} X_i \\ Y_i \\ Z_i \end{pmatrix} \implies u_i = f_x \frac{X_i}{Z_i} + c_x, \quad v_i = f_y \frac{Y_i}{Z_i} + c_y
$$

MediaPipe のニューラルネットワーク（BlazePalm ROI 検出器 + 21 キーポイント 3D 回帰 CNN）は、最大 2 本の手について正規化座標を返します：

$$
p_i = (x_i, y_i, z_i), \qquad x_i = \frac{u_i}{W} \in [0, 1], \quad y_i = \frac{v_i}{H} \in [0, 1] \text{ （グラフィックス技術者がデカルト座標の正気を憎んでいるため下向きが正）}, \quad z_i \text{ は手首基準 } (z_0 \approx 0)
$$

```text
          8   12  16  20      ← 指先（人差し指、中指、薬指、小指）
          |   |   |   |
          7   11  15  19      ← DIP 関節
          |   |   |   |
      4   6   10  14  18      ← PIP 関節（4 = 親指の先端）
       \  |   |   |   |
        3 5---9---13--17      ← MCP 関節（剛体に近い掌の橋！）
         \ \  |  /   /
          2 \ | /   /
           1 \|/   /
              0               ← 手首の原点
```

### 2.2 カメラ距離 $Z_0$ の近似的な相殺（射影幾何学者にドアを蹴破られる前に）
手がカメラから平均奥行き $Z_0$ の位置に浮かんでいて、手の厚み $\Delta Z \ll Z_0$ だとしましょう（**弱透視投影／スケール付き正射影の領域**）。ピクセル空間で（ほぼ正方形ピクセル $f_x \approx f_y = f$ を仮定すると）、2 つのランドマーク間の射影された 2D 距離は、透視誤差の範囲内で奥行きに反比例して縮みます：

$$
\lVert \mathbf{u}_a - \mathbf{u}_b\rVert_2 = \frac{f}{Z_0}\,\lVert \mathbf{X}_a - \mathbf{X}_b\rVert_{2,xy} + \mathcal{O}\!\left(\frac{\Delta Z}{Z_0^2}\right)
$$

もし生ピクセルでジェスチャーのしきい値を決めてしまったら、おやつを取ろうと少し前に乗り出しただけで全距離が 2 倍になり、アプリが呪われたテルミンのように発狂してしまいます。そこで [`compute_palm_metrics()`](../../../src/hand_mpris/gestures.py) は、あなたの**手自身の骨格を定規にして**手を測ります：

**1. 剛体掌の重心（Rigid Palm Barycenter）**（指の曲げ伸ばしの影響を受けない）：

$$
\mathbf{c}_{\text{palm}} = \frac{1}{5} \sum_{i \in \{0, 5, 9, 13, 17\}} (x_i, y_i)
$$

**2. 掌の基準定規（Palm Reference Ruler）**（正規化座標における手首 $p_0$ から中指 MCP $p_9$ までの $L_2$ ノルム）：

$$
S_{\text{palm}} = \max\!\left(\lVert p_9 - p_0\rVert_2,\; 10^{-4}\right)
$$

**3. 弱透視・商空間正規化（Weak-Perspective Quotient Normalization）**（Hand MPRIS のすべてのジェスチャーしきい値はこの空間に棲んでいます！）：

$$
\hat{d}(a, b) = \frac{\lVert p_a - p_b \rVert_2}{S_{\text{palm}}} \approx \frac{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}} = \frac{\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}}
$$

さて、激怒した射影幾何学者がチョークを振り回しながらドアを蹴破ってくる前に、誠実なただし書きを 2 つ白状しておきましょう：
- **弱透視近似**：奥行き $1/Z_0$ の相殺はあくまで**近似**であり、神の法則ではありません。広角レンズの 8 cm 先まで手を突き出したり、$Z$ 方向に派手に傾けたりすれば、遠近短縮（foreshortening）による $\mathcal{O}(\Delta Z / Z_0)$ の残留誤差に平手打ちされます。
- **アスペクト比のびっくりハウス鏡**：MediaPipe は $x_i = u_i / W$ と $y_i = v_i / H$ を別々に割るため、正方形でない $16\text{:}9$ フレームでは（正方形ピクセル $f_x \approx f_y$ のとき）正規化座標の $y$ が $x$ に対して $W/H$ 倍だけこっそり引き伸ばされます。つまり $f$ が綺麗に約分されて純粋なユークリッド比 $\lVert \Delta\mathbf{X}_{ab}\rVert_{2,xy} / \lVert \Delta\mathbf{X}_{90}\rVert_{2,xy}$ になるのは正方形フレーム上か同じ軸に沿った方向だけで、手を縦から横に回すと軽いアスペクト比歪みが忍び込みます。真の 2D 物理等方性が*本当に*重要になる場面（相対 Air-Mouse 移動）では、第 6.4 節で明示的に $\Delta y$ に $H/W$ を掛けて現実の歪みを直しています。

---

## 3. 指の運動学：余弦定理、午前 2 時のマジックナンバー、そして 3D 救出作戦

### 3.1 なぜ距離比は生の関節角度に勝るのか（そして数学が終わりブードゥー教が始まる境界線）
手首（$p_0$）、PIP 関節（$p_{\text{pip}}$）、指先（$p_{\text{tip}}$）が作る三角形を考えます。PIP 関節の内角を $\phi$、指セグメント長を $\ell = \lVert p_{\text{tip}} - p_{\text{pip}}\rVert_2$ とすると、**余弦定理（Law of Cosines）**より：

$$
d_{\text{tip}}^2 = d_{\text{pip}}^2 + \ell^2 - 2\,d_{\text{pip}}\,\ell\cos\phi
$$

- **伸びた指**（$\phi \to \pi \implies \cos\phi \to -1$）：$d_{\text{tip}} \to d_{\text{pip}} + \ell$ となり、$d_{\text{tip}} / d_{\text{pip}}$ は余裕で $1$ を超えます。
- **曲げた指**（$\phi \lesssim \pi/2 \implies \cos\phi > 0$）：$d_{\text{tip}}$ は $d_{\text{pip}}$ に近づくかその内側へ引っ込み、$d_{\text{tip}} / d_{\text{pip}}$ は $1$ 付近（あるいは $1$ 未満）へ落ち込みます。

ここからが残酷なまでに正直なパートです：余弦定理が与えてくれるのは「この比が開いた指と曲げた指を単調に分離する」という**幾何学的アリバイ**まで——以下の具体的なカットオフ値を魔法のように証明してくれるわけでは**ありません**！ [`classify_hand_pose()`](../../../src/hand_mpris/gestures.py) に登場するしきい値（`1.12`、`1.02`、`0.45`、`0.35`、`1.15`）は**純粋な経験的ヒューリスティック**であり、「午前 2 時に Webカメラに向かって気まずく手を振り続け、嘘をつかなくなるまで追い込む」という由緒正しい科学のるつぼで鍛造されたものです。これらが組み合わさって、半開きの遷移フレームがストロボのようにパカパカ暴れないための **「`"mid"` 煉獄」付き 3 値分類器**を構成しています：

$$
\text{state}(k) = \begin{cases} \text{extended} & \text{if } d_{\text{tip}} > 1.12\,d_{\text{pip}} \;\wedge\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) > 0.45 \\[4pt] \text{curled} & \text{if } d_{\text{tip}} < 1.02\,d_{\text{pip}} \;\vee\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) < 0.35 \;\vee\; d_{\text{tip}} < 1.15\,d_{\text{mcp}} \\[4pt] \text{mid} & \text{otherwise} \end{cases}
$$

4 本の指（人差し指、中指、薬指、小指）にわたる $E = \#\{\text{extended}\}$ と $C = \#\{\text{curled}\}$ から以下を判定します：
`OPEN`（$E \ge 3, C = 0$） · `CLOSED`（$C \ge 3, E = 0$） · `ONE_FINGER`（$E = 1, C = 3$） · `TWO_FINGERS`（$E = 2, C = 2$）。

### 3.2 射影崩壊から「指差し」を救出する
あなたが果敢にも**円形人差し指ボリューム**と**1 本指音声アシスタント**を両方同時にオンにしたとしましょう。どちらも使うのは孤高の人差し指 1 本——片方は**真上**を指し（音声）、もう片方はノート PC に罪を問い詰めるかのように**レンズ真正面**を指します（ボリュームダイヤル）。

長さ $L$ の人差し指を画像平面からカメラに向かって仰角 $\beta \in [0, \pi/2]$ だけ傾けると：

$$
\lVert p_8 - p_5\rVert_{2,xy} = L\cos\beta, \qquad z_5 - z_8 = L\sin\beta
$$

画面を真正面から指差すと（$\beta \to \pi/2$）、$\cos\beta \to 0$：2D 上の指の長さは**完全な射影崩壊（perspective implosion）**を起こし、2D しか見ない検出器は真顔で「あなたはグーを握っています」と断言してしまいます。ところがその裏で $\sin\beta \to 1$ となり、3D 奥行き突出比が信号弾のように真っ赤に点灯します：

$$
r_z = \frac{z_5 - z_8}{S_{\text{palm}}} > 0.25 \qquad \text{or} \qquad \left(\text{extended} \;\wedge\; r_{\text{up}} = \frac{y_5 - y_8}{S_{\text{palm}}} < 0.45\right)
$$

こうして Hand MPRIS は、*「画面に向かって見えないボリュームつまみを回している」*のと*「指を 1 本ピンと立てて The Killers をかけろと要求している」*のを涼しい顔で見分けるのです。

---

## 4. 連長ストリーク・デバウンス、方向受容錐、そして「振りかぶり」の物理

### 4.1 連長ストリークフィルタで幻覚を殲滅する
気まぐれな Webカメラのフレームが $p = 0.05$（5%）の確率で一瞬だけ手のポーズを誤分類するとしましょう。30 FPS ではデバウンスなしだと**毎秒 1.5 回の幻の一時停止**が発生し、Spotify が意図せぬダブステップ・リミックスと化します。

[`config.py`](../../../src/hand_mpris/config.py) は、何かアクションを起こす前に $N$ フレーム連続で同じポーズを宣誓するよう分類器に強制します：

$$
N(r) = \mathrm{clamp}\!\left(\mathrm{round}\!\left(6 - \frac{r - 0.1}{0.9}\cdot 4\right),\; 2,\; 6\right)
$$

フレーム誤りが**独立同分布（i.i.d.）**であるという都合のいい教科書の宇宙では、デフォルト応答性（$N = 4$ フレーム $\approx 133\text{ ms}$）によって誤ストリーク確率は $p^N$ まで粉砕されます：

$$
P_{\text{i.i.d.}}(\text{false streak}) = (0.05)^4 = 6.25 \times 10^{-6}
$$

机上では、これで **1.5 回/秒の誤発火**が **約 1.5 時間に 1 回**まで激減します。**現実チェック：** 実際の Webカメラや MediaPipe の幻覚は行儀よく独立してなどくれません——やつらは**時間相関**を持ち、アライグマの群れのように徒党を組んで押し寄せます（モーションブラー、安物オート露出のチラつき、部分的な遮蔽、3〜5 フレーム居座る中途半端なポーズ）。$P(\text{error}_t \mid \text{error}_{t-1}) \gg p$ であるため、実戦でのバースト誤発火率は $p^N$ より高くなります。つまり $p^N$ は法廷の宣誓供述書ではなく楽観的な下界として受け止めてください。それでも 4 フレームの連続一致フィルタは、人間の反射神経には瞬時に感じられつつ、孤立した 1〜2 フレームのグリッチを綺麗さっぱり蒸発させます。

### 4.2 受容錐と $16.9^\circ$ の斜め無人地帯（No-Man's-Land）
開いた手のアンカー $\mathbf{a} = (a_x, a_y)$ に対する正規化変位を $(\Delta\hat{x}, \Delta\hat{y}) = (\mathbf{c}_{\text{palm}} - \mathbf{a}) / S_{\text{palm}}$ とします。スワイプと上下ボリュームは $\mathbb{R}^2$ 上で**厳密に互いに素な 2 つの錐（cones）**に隔離されています：

$$
\mathcal{C}_{\text{swipe}} = \left\{|\Delta\hat{x}| > 1.3\,|\Delta\hat{y}|\right\} \;\;(\theta \in [-37.6^\circ, +37.6^\circ])
$$

$$
\mathcal{C}_{\text{volume}} = \left\{|\Delta\hat{y}| > 1.4\,|\Delta\hat{x}|\right\} \;\;(\theta \in [54.5^\circ, 125.5^\circ])
$$

$37.6^\circ$ と $54.5^\circ$ の間には **$16.9^\circ$ の斜め緩衝地帯**が横たわっており、優柔不断でグニャグニャした腕振りはここで静かに葬られます——だから音量を上げようとしてお気に入りの曲をうっかりスキップしてしまう悲劇が起きません！

```text
                +y (画像上で下方向)
                    ▲  ボリューム錐 (±35.5°)
                 \  │  /
      無人地帯     \ │ /   無人地帯 (16.9° のくさび)
                   \│/
   ◀────────────────┼────────────────▶  スワイプ錐 (±37.6°)
   次へ (-x)       /│\       前へ (+x)
                  / │ \
```

- **スワイプしきい値**：$\tau_{\text{swipe}}(s) = 1.35 - \frac{s - 0.1}{0.9}\cdot 0.95 \in [0.40, 1.35]$ 掌単位。
- **振りかぶり折り返し再アンカー（Wind-up turnaround re-anchoring）**：人間という予測可能な霊長類は、*左*へスワイプする前に本能的に一瞬だけ手を*右*へ引いて振りかぶります。符号付きピーク変位 $\Delta\hat{x}_{\text{peak}}$ を追跡し、$|\Delta\hat{x}_{\text{peak}} - \Delta\hat{x}| > 0.14$ になった瞬間にアンカーを折り返し点へスナップさせることで、ドラマチックな振りかぶりが肝心のスワイプ距離を食いつぶすのを防いでいます。
- **下端ガード**：$c_y \ge 0.85$ における下方向の音量ステップは即座に拒否権発動。疲れた腕を机にダランと下ろしただけで音量が 0% に爆散する惨事を回避します。

---

## 5. 円形ボリューム：角度累積と、`acos` が地雷原である理由

[`_check_circular_volume()`](../../../src/hand_mpris/gestures.py#L597-L676) では、指差した人差し指の先端が $0.90\text{ s}$ のローリングウィンドウ上で軌跡 $\gamma = \{\mathbf{p}_1, \mathbf{p}_2, \dots, \mathbf{p}_m\}$ を描きます。

### 5.1 カフェイン過多の 1 次元ブルブル振動を却下する
まず、軌跡の軸平行バウンディングボックスが「ちゃんと 2 次元で回っている（3 杯目のエスプレッソで手が横に震えているだけではない）」ことを証明しなければなりません：

$$
\min(\text{span}_x, \text{span}_y) \ge 0.08\,S_{\text{palm}} \quad\wedge\quad \max(\text{span}_x, \text{span}_y) \ge 0.20\,S_{\text{palm}}
$$

その中点 $\mathbf{c}_{\text{dial}} = \left(\frac{x_{\min}+x_{\max}}{2}, \frac{y_{\min}+y_{\max}}{2}\right)$ が、宙に浮かぶ見えないボリュームつまみの動的原点となります。

### 5.2 `atan2(cross, dot)` による離散角度累積
トポロジストの皆さん、熊手を下ろしてください——ここでフィールズ賞を狙っているわけではありません！ ええ、着想のノリは定点の周りを閉曲線が何回巻くかを数える**回転数（winding number）** $\frac{1}{2\pi}\oint_{\gamma} d\theta \in \mathbb{Z}$ から堂々と拝借しています。しかし現実では、あなたの指先は**開いた軌跡**を描き、浮動中心 $\mathbf{c}_{\text{dial}}$ もローリングウィンドウの移動に合わせて**動的にドリフト**します。したがって Hand MPRIS が実際に計算しているのは、厳密な位相的回転数ではなく**離散符号付き角度累積**です：

$$
\Theta = \sum_{t} \Delta\theta_t
$$

連続する動径ベクトル $\mathbf{v}_1 = \mathbf{p}_{t-1} - \mathbf{c}_{\text{dial}}$ と $\mathbf{v}_2 = \mathbf{p}_t - \mathbf{c}_{\text{dial}}$ に対し、2 次元**スカラー外積**（符号付き平行四辺形の面積）と**内積**をペアにします：

$$
\mathbf{v}_1 \times \mathbf{v}_2 = v_{1x}v_{2y} - v_{1y}v_{2x} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\sin(\Delta\theta_t)
$$

$$
\mathbf{v}_1 \cdot \mathbf{v}_2 = v_{1x}v_{2x} + v_{1y}v_{2y} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\cos(\Delta\theta_t)
$$

$$
\Delta\theta_t = \mathrm{atan2}\!\left(\mathbf{v}_1 \times \mathbf{v}_2,\;\; \mathbf{v}_1 \cdot \mathbf{v}_2\right) \in (-\pi, \pi]
$$

**数値解析学者が `acos(dot / (r1 * r2))` を見ると蕁麻疹を起こす理由：**

**1.** `acos` は回転の**符号**をゴミ箱へ直行させます——時計回りと反時計回りが区別のつかない双子になってしまいます。

**2.** フレーム間の微小角度（$\Delta\theta \to 0 \implies u = \cos\Delta\theta \to 1^-$）における $\arccos(u)$ の導関数を見てください：

$$
\left|\frac{d}{du}\arccos(u)\right| = \frac{1}{\sqrt{1 - u^2}} = \frac{1}{|\sin\Delta\theta|} \approx \frac{1}{|\Delta\theta|} \xrightarrow{\Delta\theta \to 0} \infty
$$

まさに 30 FPS の動きが実際に起きるその場所で**条件数が無限大へ爆発**します！ おまけに $u = 1.0000000000000002$ のような無邪気な IEEE-754 丸め誤差のしゃっくり一発で、最悪のタイミングで Python が `ValueError: math domain error` を起爆します。

**3.** 一方 $\mathrm{atan2}(y, x)$ は、内側ガード半径（$r_1, r_2 \ge 0.05\,S_{\text{palm}}$）の外側ならどこでも勾配 $\lVert \nabla\mathrm{atan2}\rVert_2 = 1/r$ と穏やかな顔をしています。

### 5.3 グリッチ除去、逆回転ダンピング、感度スケーリング
- 単一フレームのテレポート $|\Delta\theta_t| > 1.35\text{ rad}$（33 ms で約 $77^\circ$）はトラッキング幻覚として却下します。
- 回転方向を逆転させると直ちにアキュムレータを減衰（$\Theta \leftarrow 0.45\,\Theta$）させるので、うっかり人間の鼓膜の限界を超えて音量を爆上げしかけたときに急ブレーキが効きます。
- 1 音量ステップあたりに必要な掃引角は $\Delta\theta_{\text{step}}(s) = 4.70 - \frac{s - 0.1}{0.9}\cdot 3.45 \in [72^\circ, 270^\circ]$。
- 第 1.3 節の性格の悪い鏡映行列式（$\det = -1$）と下向き $+y$ 軸のタッグのおかげで、物理的な時計回り回転は**負の** $\Delta\theta_t$ を累積します：
  - $\Theta \le -\Delta\theta_{\text{step}} \implies$ **音量アップ**（時計回り ↻）
  - $\Theta \ge +\Delta\theta_{\text{step}} \implies$ **音量ダウン**（反時計回り ↺）

---

## 6. Air-Mouse DSP：時変 IIR フィルタ、シュミットトリガ、そして盗んできた $\Sigma\Delta$ DAC の数学

### 6.1 ピンチ不変の重心アンカー
インターネット中の「×」閉じるボタンをすべて 40 ピクセル外す爆笑モノの方法を知りたいですか？ バーチャルカーソルに指先 $p_8$ を追跡させてからピンチクリックしてみてください——人差し指が親指に向かって真下へダイブした瞬間、クリックのまさにそのミリ秒にカーソルがボタンから引き剥がされます。定番の初心者悲劇です。

代わりに [`compute_cursor_anchor()`](../../../src/hand_mpris/mouse_gestures.py) は、指先が何をしようが一切関心を持たない 3 つの骨の**凸重心結合（convex barycentric combination）**にポインタを釘付けにします：

$$
\mathbf{a}_t = 0.45\,p_5 + 0.35\,p_9 + 0.20\,p_0, \qquad (0.45 + 0.35 + 0.20 = 1)
$$

$p_5$（人差し指の付け根）、$p_9$（中指の付け根）、$p_0$（手首）はほぼ剛体の平面三角形を成しているため、その下で指先が忍者のようにピンチを繰り返してもカーソルは標的の上で微動だにしません。

### 6.2 速度適応型 IIR ローパスフィルタ（係数凍結 Z 領域の懺悔付き！）
もし平滑化ゲイン $\alpha \in (0, 1)$ が**定数**なら、指数移動平均 $\hat{\mathbf{p}}_n = \alpha\,\mathbf{a}_n + (1 - \alpha)\,\hat{\mathbf{p}}_{n-1}$ はお行儀の良い線形時不変（LTI）の**1 次無限インパルス応答（IIR）ローパスフィルタ**であり、Z 変換による伝達関数は次の通り：

$$
H(z) = \frac{\hat{P}(z)}{A(z)} = \frac{\alpha}{1 - (1 - \alpha)z^{-1}}
$$

サンプリング周波数 $f_s = 30\text{ Hz}$ で $|H(e^{j\omega_c})|^2 = \frac{1}{2}$ を解くと、厳密な $-3\text{ dB}$ カットオフ周波数が得られます：

$$
f_c(\alpha) = \frac{f_s}{2\pi}\arccos\!\left(1 - \frac{\alpha^2}{2(1 - \alpha)}\right), \qquad \text{有効範囲 } 0 < \alpha \le 2\sqrt{2} - 2 \approx 0.8284
$$

> **DSP の巧妙な罠（無料の `NaN` 生成器！）：** この式に $\alpha > 2\sqrt{2} - 2 \approx 0.8284$ を突っ込んでみてください。$1 - \frac{\alpha^2}{2(1-\alpha)}$ が $-1$ をぶち抜き、複素平面から `NaN` を直接召喚してしまいます！ 物理的には、フィルタのゲイン $|H(e^{j\omega})|$ がナイキスト周波数（$f_s/2 = 15\text{ Hz}$）までずっと $1/\sqrt{2}$（$-3\text{ dB}$）を上回ったままなので、ナイキスト未満に厳密な $-3\text{ dB}$ カットオフが**そもそも存在しない**のです。

もちろん固定の $\alpha$ では、**エスプレッソ 3 杯分のカーソル震え**か**水飴レベルの遅延**かという地獄の二択を迫られます。そこで [`MouseGestureTracker`](../../../src/hand_mpris/mouse_gestures.py) は、瞬間の手の速度 $v_t = \lVert \mathbf{a}_t - \hat{\mathbf{p}}_{t-1}\rVert_2$ に応じて毎フレーム $\alpha$ をズルして適応させます：

$$
\alpha_{\text{base}}(\sigma) = 0.85 - 0.71\,\sigma, \qquad \alpha(v_t) = \mathrm{clamp}\!\left(\alpha_{\text{base}}(\sigma) + \min(0.55,\; 9.0\,v_t),\;\; 0.10,\;\; 0.95\right)
$$

正直に開示します：$\alpha(v_t)$ が毎フレーム変化するため、稼働中のフィルタは**時変**（しかも $\mathbf{a}_t$ に関して非線形）です。したがって上の $H(z)$ は**係数を凍結した瞬間スナップショット**——極が単位円の中を全力疾走し始めたときに DSP 技術者が正気を保つために使うお行儀の良いフィクションです。それでも 3 つの速度で $\alpha$ を凍結して見れば全貌は一目瞭然です（$f_s = 30\text{ Hz}$）：
- **極小の閉じるボタンを狙撃中**（$\sigma = 1.0, v_t \approx 0 \implies \alpha = 0.14$）：$f_c \approx 0.72\text{ Hz}$ —— **8–15 Hz の手の震えを約 $20\text{–}22.5\text{ dB}$ 叩き潰します！**
- **のんびりホバリング**（$\sigma = 0.55, v_t \approx 0 \implies \alpha = 0.46$）：$f_c \approx 3.04\text{ Hz}$ —— 穏やかで紳士的。
- **デュアルモニターを横断する全力フリック**（$v_t \ge 0.06 \implies \alpha \to 0.95 > 0.8284$）：ナイキスト未満に $-3\text{ dB}$ カットオフは皆無（$15\text{ Hz}$ ですら減衰 $< 0.9\text{ dB}$！）、極 $z = 1 - \alpha = 0.05$ が原点にへばりつき——**実質ゼロ遅延**。

### 6.3 シュミットトリガ・ヒステリシス＆両手 X/Y スクロール
ピンチ距離は掌正規化されます：$r_{\text{left}} = \hat{d}(p_4, p_8)$、$r_{\text{right}} = \hat{d}(p_4, p_{12})$。単一しきい値だと指先が触れそうで触れない距離で呪われた電信機のように連打ダブルクリックしてしまうため、優柔不断な指先をアナログ電子回路の**シュミットトリガ**（$38\%$ のヒステリシス堀＋2 フレームデバウンス）に閉じ込めます：

$$
\tau_{\text{engage}}(s_p) = 0.24 + \frac{s_p - 0.1}{0.9}\cdot 0.24 \in [0.24,\; 0.48], \qquad \tau_{\text{release}} = 1.38\,\tau_{\text{engage}}
$$

```text
  ピンチ比 r
      │    解放状態 (0)
τ_rel ┼ ─ ─ ─ ─ ─ ─ ─ ─ ┐  ← 脱出するには 1.38× 超まで開く必要あり！
      │   ヒステリシス  │
τ_eng ┼ ─ ─ ─ ─ ┐  の堀 │  ← クリックするには 1.00× 未満まで閉じる必要あり！
      │         └───────┴── クリック／ドラッグ中 (1)
```

さらに片手だけではまだ演劇性が足りないということで、**両手スクロールモード**では、設定したメインハンド（`Right` または `Left`）でポインタを操りつつ、**サブハンド**を召喚して親指＋人差し指のシュミットトリガを閉じる（$r_{\text{sec}} \le \tau_{\text{engage}}$）ことができます。その遷移の瞬間に：
1. 実行中のメイン側ドラッグがあれば綺麗に `LEFT_UP` を発火（ブラウザウィンドウが永遠にカーソルへ貼り付いたままにならないように）。
2. 移動アンカーをリセット（遷移フレームでは $\Delta = 0$ —— テレポートゼロ）。
3. メインハンドの動きが滑らかな 2D スクロールノッチへと変身します：

$$
\Delta s_x = +(\hat{x}_t - \hat{x}_{t-1})\,g_{\text{scroll}}, \qquad \Delta s_y = -(\hat{y}_t - \hat{y}_{t-1})\,g_{\text{scroll}}
$$

### 6.4 アスペクト比等方性とアフィン画面マッピング
**相対トラックパッドモード**：第 2.2 節の $16\text{:}9$ びっくりハウス鏡を覚えていますか？ $\Delta y$ に $H/W$ を掛けることで**等方的な物理運動**を取り戻し、空中で円を描けば潰れたジャガイモではなくちゃんと円が描けるようにします：

$$
\Delta x_{\text{px}} = \Delta\hat{x}\cdot G(s), \qquad \Delta y_{\text{px}} = \Delta\hat{y}\cdot G(s)\cdot\frac{H}{W}
$$

**絶対画面マップ**：画面端のタスクバーに届かせるために肩を脱臼しないよう、快適な内側領域 $[m, 1-m]^2$（$m \in [0.05, 0.30]$）を 16 ビット仮想デスクトップ $[0, 65535]^2$ へアフィン引き伸ばしします：

$$
A_x = \mathrm{round}\!\left(65535\cdot\mathrm{clamp}\!\left(\frac{\hat{x} - m}{1 - 2m},\; 0,\; 1\right)\right)
$$

### 6.5 マウスのためにハイファイ・オーディオ DAC の数学を拝借：1 次 $\Sigma\Delta$ 量子化
私たちのお気に入りの恥ずかしげもない過剰設計は [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py) に住んでいます。OS のバーチャルマウス（`evdev.UInput`、Win32 `SendInput`）は**整数**（$\mathbb{Z}$）しか喋れません。そっと手を $+0.4\text{ px/frame}$ で動かしたとき、素朴な四捨五入が返すのは：

$$
\mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0 \dots \quad (\text{カーソルは永遠の禅の境地へ})
$$

そこで `MouseInputController` は、オーディオマニア向け DAC から**1 次誤差帰還シグマデルタ（$\Sigma\Delta$）量子化器**を丸パクリしてきて、4 軸すべて（`_rem_dx`、`_rem_dy`、`_rem_scroll_x`、`_rem_scroll_y`）に投入します。$e_0 = 0$ からスタートし、毎フレーム量子化前の総和 $u_t$ を累積して整数 $n_t$ へ丸め、量子化後の残差 $e_t \in [-0.5, 0.5]$ を次回のためにこっそり取っておきます：

$$
u_t = e_{t-1} + \delta_t, \qquad n_t = \mathrm{round}(u_t), \qquad e_t = u_t - n_t
$$

式を整理すると $n_t = \delta_t + e_{t-1} - e_t$。両辺に Z 変換をぶつけると（$e_0 = 0$）、残差 $e_t$ に作用する厳密な**ノイズ伝達関数（NTF：Noise Transfer Function）**が丸裸になります：

$$
N(z) = \Delta(z) + \underbrace{(z^{-1} - 1)}_{\text{NTF}(z)}\,E(z)
$$

$\text{NTF}(z)$ を直流成分 DC（$z = 1$、すなわち**累積ポインタ位置**）で評価してみましょう：

$$
\text{NTF}(1) = 1^{-1} - 1 = 0 \implies \left|\sum_{t=1}^{K} n_t - \sum_{t=1}^{K} \delta_t\right| = |e_0 - e_K| = |e_K| \le 0.5\text{ px FOREVER!}
$$

量子化ノイズは DC から追い出され、ナイキスト周波数へと丸投げされます——そう、私たちはフレームあたり $0.4$ ピクセルでミームをヌルヌルスクロールするためだけに、文字通りハイファイオーディオのノイズシェーピング数学を実戦配備したのです。

---

## 7. 数学オタク仲間（および細かいツッコミ好きのレビュアー）向けチートシート

| サブシステム | 中核となる数学ギミック | 実装場所 |
| :--- | :--- | :--- |
| **色空間＆帯域** | 直交置換行列 $\mathbf{P}^2=\mathbf{I}_3$；BT.601 アフィン変換；USB 2.0 1-EP iso 上限 vs. $8\times8$ DCT-II | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **鏡像＆キラリティ** | 向き反転直交鏡映 $\mathbf{M}\in O(2)\setminus SO(2)$、$\det(\mathbf{M}) = -1$ | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **スケール不変性** | 弱透視商空間 $\hat{d} = \lVert p_a - p_b\rVert_2 / \lVert p_9 - p_0\rVert_2$（近似 $1 / Z_0$ 相殺；アスペクト比考慮） | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **指＆3D 奥行き** | 余弦定理アリバイ + 午前 2 時の経験的デッドバンド + $\cos\beta$ 崩壊に対抗する $z$ 比 $r_z = (z_5 - z_8)/S_{\text{palm}}$ | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **デバウンス＆錐** | 連長ストリークフィルタ（$p^N$ i.i.d. 下界）+ 互いに素な受容錐（$\pm 37.6^\circ$、$\pm 35.5^\circ$、$16.9^\circ$ の隙間） | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **円形ボリューム** | 良条件な $\mathrm{atan2}(\mathbf{v}_1 \times \mathbf{v}_2,\; \mathbf{v}_1 \cdot \mathbf{v}_2)$ による離散角度累積 | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **カーソル＆ピンチ** | 重心アンカー；時変 IIR（凍結 $\alpha$ の $H(z)$、$\alpha \le 0.828$ で $-3\text{ dB}$）；シュミットトリガ（$1.38\times$） | [`mouse_gestures.py`](../../../src/hand_mpris/mouse_gestures.py) |
| **サブピクセル／スクロール** | $\text{NTF}(z) = z^{-1} - 1$ を持つ 1 次 $\Sigma\Delta$ 量子化器（DC ドリフトゼロ！） | [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py) |

*これら全部、ソファから Spotify を一時停止するためだけに。どういたしまして。* 🛋️✨
