🌐 **语言：** [English](../../NERD_MATH.md) · [Português (BR)](../pt-br/NERD_MATH.md) · [Español](../es/NERD_MATH.md) · [Deutsch](../de/NERD_MATH.md) · [Français](../fr/NERD_MATH.md) · [日本語](../ja/NERD_MATH.md) · **中文** · [Русский](../ru/NERD_MATH.md)

# Hand MPRIS 背后的硬核数学

> *“等等——你把线性代数、射影几何、角积分、时变 IIR 滤波器，还有 Hi-Fi 音频 DAC 里的 Sigma-Delta 调制器全都拖进一个 Python 应用里，就为了省得把手腕挪过去 30 厘米按一下空格键？”*
> —— **没错。偷懒是过度工程化之母，而我们对此毫无悔意。** ☕✋😈

这是一份毫不掩饰的极客向、带点轻微精神失常气质的 **Hand MPRIS** 数学解剖报告。下面出现的每一条公式都在生产环境里真刀真枪地运行着——绝无装点门面的教科书 Cosplay，绝无用来糊弄面试官的假希腊字母，每一个可疑到离谱的魔数都能直接对应到 [`src/hand_mpris/`](../../../src/hand_mpris/) 里的代码。

---

## 0. 从光子到 Spotify：完整的数值流水线

在你懒洋洋地一甩手腕、切掉那首你假装自己不喜欢的歌之前，一帧普通的摄像头画面要先惨遭六个不同应用数学分支的轮番“洗劫”：

```mermaid
flowchart LR
    Cam["1. 光学与编码\nYUYV 4:2:2 vs 8×8 DCT MJPEG\ncamera.py"] --> CV["2. 线性代数\nBGR↔RGB 置换 · O(2) 镜像反射\ncamera.py · tracker.py"]
    CV --> MP["3. 射影视觉\nBlazePalm + 21 点 3D 关键点\nP³ → P² 弱透视投影"]
    MP --> Norm["4. 尺度不变几何\n手掌单位商归一化 · 余弦定理\ngestures.py"]
    Norm --> Topo["5. 方向锥与角追踪\n蓄力回摆锚点 · 离散角累积\ngestures.py"]
    Norm --> DSP["6. DSP 与控制理论\n时变 IIR EMA · 施密特触发器\nΣΔ 量化器 · mouse_*.py"]
```

端起一杯浓缩咖啡，让我们开始解剖这头数学怪兽。

---

## 1. OpenCV：作为张量的视频帧、USB 带宽物理学与反射行列式

### 1.1 你的摄像头画面不过是一个背负着 90 年代宿醉的巨型三维张量
当 `cv2.VideoCapture.read()`（[`camera.py`](../../../src/hand_mpris/camera.py)）抓到一帧图像时，OpenCV 会递给 Python 一个连续内存布局的 NumPy 张量：

$$
\mathbf{I} \in \{0, 1, \dots, 255\}^{H \times W \times 3}
$$

位于第 $y \in [0, H-1]$ 行、第 $x \in [0, W-1]$ 列的每个像素都是一个向量 $\mathbf{p}_{y,x} \in \mathbb{R}^3$。拜一段三十年前 Windows 3.1 位图时代死活不肯醒酒的历史宿醉所赐，OpenCV 至今倔强地把像素倒着存成 $(B, G, R)^\top$，而活在当代千禧年的 MediaPipe 则坚持要 $(R, G, B)^\top$。

于是每一帧里，[`tracker.py`](../../../src/hand_mpris/tracker.py) 都得客串婚姻调解员，调用 `cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)`——本质上是乘以一个 $3 \times 3$ 的 **对合正交置换矩阵（involutory orthogonal permutation matrix）**：

$$
\mathbf{P} = \begin{pmatrix} 0 & 0 & 1 \\ 0 & 1 & 0 \\ 1 & 0 & 0 \end{pmatrix}, \qquad \mathbf{P}^\top = \mathbf{P}^{-1} = \mathbf{P}, \qquad \mathbf{P}^2 = \mathbf{I}_3, \qquad \det(\mathbf{P}) = -1
$$

它的特征值是 $\{+1, +1, -1\}$：绿色通道岁月静好、丝毫未动（特征向量 $(0,1,0)^\top$），灰度对角线无动于衷（特征向量 $(1,0,1)^\top$），而红蓝轴则被粗暴地对调翻转（特征向量 $(1,0,-1)^\top$）。把 BGR $\leftrightarrow$ RGB 连换两次就是如假包换的恒等算子——这多少让人有点安慰，毕竟人类历史上有一半的 OpenCV Bug 都是忘了自己到底换了一次还是两次，然后把屏幕里所有人都活生生变成了蓝精灵。

### 1.2 为什么 `YUYV` 会把你的高清摄像头打回 1998 年超市监控画质
你有没有纳闷过，为什么一个好端端的 720p 摄像头在 Linux 上忘了协商 `MJPEG`，就会瞬间掉进令人绝望的 10 FPS 幻灯片模式？不，这可不是 Python “太慢”，这是 **带宽算术** 正贴着你的脸发出嘲笑。

在 [`camera.py`](../../../src/hand_mpris/camera.py) 中，Hand MPRIS 会直接拷问 Linux **V4L2**（`VIDIOC_ENUM_FMT`、`VIDIOC_ENUM_FRAMESIZES`、`VIDIOC_ENUM_FRAMEINTERVALS`）与 Windows **DirectShow**（`CAP_DSHOW`），绝不让驱动在明明摆着 **`MJPEG`** 的情况下偷偷把 **`YUYV`/`YUY2`** 塞给你：

**`YUYV` / `YUY2`（未压缩 4:2:2）** 把相邻两个像素塞进 4 个字节：$[Y_0,\; U,\; Y_1,\; V] \Rightarrow 16\text{ bits/pixel}$（$2\text{ bytes/pixel}$）。数据线上奔涌的原始带宽洪流为：

$$
B_{\text{YUYV}} = W \cdot H \cdot 2 \cdot f_{\text{fps}} \cdot 8 \text{ bits/s}
$$

代入 $1280 \times 720$ 与 $30\text{ FPS}$：

$$
B_{\text{YUYV}} = 1280 \times 720 \times 2 \times 30 \times 8 = 442{,}368{,}000\text{ bits/s} \approx 442.4\text{ Mbps}
$$

现在回头看看 **单个高带宽 USB 2.0 等时传输端点（isochronous endpoint）** 的天花板——这正是标准 UVC 摄像头被迫租住的那条专属流媒体车道（别拿它和 USB 2.0 的其他传输模式混为一谈；批量传输和多端点调度另有游戏规则）。单个高带宽等时端点在每个 $125\;\mu\text{s}$ 微帧（$8000\text{ microframes/s}$）里最多搬运 $3 \times 1024 = 3072\text{ bytes}$：

$$
B_{\text{USB 2.0 1-EP iso}} = 3072 \times 8000 \times 8 = 196.6\text{ Mbps} \quad (\approx 24.58\text{ MB/s})
$$

一帧 $1280\times720$ 的 `YUYV` 重达 $1.843\text{ MB}$，所以单条 UVC 等时管道直接把 `YUYV` 死死按在 $\lfloor 24.576 / 1.843 \rfloor \approx 13\text{ FPS}$——摄像头固件便慈悲地向下取整成了 **10 FPS**（到了 1080p 更是堪比电影胶片感的 **5 FPS**！）。就算你把手写汇编搓出火星子来重写整个应用，那条 USB 2.0 等时端点照样会冷笑一声，每秒只赏你 10 帧。

**`MJPEG`（二维离散余弦变换压缩）** 把每个通道切成 $8 \times 8$ 的小块，并投影到 **标准正交二维 DCT-II 余弦基** 上：

$$
F(u, v) = \frac{1}{4}\,C(u)\,C(v)\sum_{x=0}^{7}\sum_{y=0}^{7} f(x, y)\cos\!\left[\frac{(2x+1)u\pi}{16}\right]\cos\!\left[\frac{(2y+1)v\pi}{16}\right]
$$

其中 $C(0) = 1/\sqrt{2}$，对于 $k \in \{1,\dots,7\}$ 则有 $C(k) = 1$。通过量化 $\hat{F}(u,v) = \mathrm{round}(F(u,v)/Q(u,v))$，高频传感器噪点（顺便还有你的毛孔细节，不客气）被无情焚毁，而手部轮廓依然锐利清晰——轻松实现 **10:1 到 15:1 的压缩比**（720p30 下仅约 $\sim 30\text{–}45\text{ Mbps}$），把丝滑的 **30 FPS** 完好无损地还给你。

一旦 OpenCV 把 `YUYV` 或 `MJPEG` 解码成 YCbCr，便通过 **BT.601 仿射变换** 把亮度/色度搬回 RGB：

$$
\begin{pmatrix} R \\ G \\ B \end{pmatrix} = \begin{pmatrix} 1 & 0 & 1.402 \\ 1 & -0.344136 & -0.714136 \\ 1 & 1.772 & 0 \end{pmatrix} \begin{pmatrix} Y \\ C_b - 128 \\ C_r - 128 \end{pmatrix}
$$

### 1.3 镜像翻转、群论与整个代码库里最记仇的负号
当 `mirror_video = True` 时，[`camera.py`](../../../src/hand_mpris/camera.py) 会用 `cv2.flip(frame, 1)` 将画面水平翻转：

$$
\begin{pmatrix} x' \\ y' \\ 1 \end{pmatrix} = \underbrace{\begin{pmatrix} -1 & 0 & W - 1 \\ 0 & 1 & 0 \\ 0 & 0 & 1 \end{pmatrix}}_{\mathbf{T}_{\text{mirror}}} \begin{pmatrix} x \\ y \\ 1 \end{pmatrix}
$$

盯紧那个 $2 \times 2$ 的线性子矩阵 $\mathbf{M} = \mathrm{diag}(-1, 1)$。它的行列式是：

$$
\det(\mathbf{M}) = -1 \implies \mathbf{M} \in O(2) \setminus SO(2)
$$

这是一个 **反定向反射（orientation-reversing reflection）**——在数学上约等于把左脚鞋套到右脚上，还一脸淡定地假装无事发生。稍微懂点线性代数的人都知道，反定向映射会对二维叉积下什么黑手：

$$
(\mathbf{M}\mathbf{u}) \times (\mathbf{M}\mathbf{v}) = \det(\mathbf{M})\,(\mathbf{u} \times \mathbf{v}) = -(\mathbf{u} \times \mathbf{v})
$$

就是这 **一个心眼极小的负号**，在我们把它抓现行之前，明目张胆地 PUA 了两个完全不同的功能：
1. **左右手手性判定**（[`tracker.py`](../../../src/hand_mpris/tracker.py)）：MediaPipe 的 `HandLandmarker` 默认你热衷于自拍镜像（已施加 $\mathbf{M}$）。一旦你关掉 `mirror_video`，手性就会反转——因此 `normalize_handedness()` 必须给手性乘以 $-1$（互换 `"Left"` $\leftrightarrow$ `"Right"`），免得双手隔空鼠标突然让你怀疑自己是不是忘了平时用哪只手写字。
2. **环形音量旋转方向**（[`gestures.py`](../../../src/hand_mpris/gestures.py)）：镜像翻转会把物理世界里的顺时针旋转变成图像空间里的负角度扫描——这也是 v0.3.0 曾经短暂地把你空气里的虚拟音量旋钮拧反了的原因，纯属给生活增添点刺激（详见第 5 节！）。

### 1.4 基于凸组合的半透明叠加层
[`overlay.py`](../../../src/hand_mpris/ui/overlay.py) 里那些颇具品味的半透明 HUD 徽章和拍照模式倒计时光环，底层调用的是 `cv2.addWeighted`——说穿了就是个听起来高大上的凸组合，好让一枚漂浮在你脸上的薰衣草色胶囊显得时髦又得意：

$$
\mathbf{I}_{\text{out}} = \alpha\,\mathbf{I}_{\text{overlay}} + (1 - \alpha)\,\mathbf{I}_{\text{canvas}}, \qquad \alpha \in [0, 1]
$$

---

## 2. 射影几何（$\mathbb{P}^3 \to \mathbb{P}^2$）与手掌单位的“不在场证明”

### 2.1 MediaPipe 是如何把你的 3D 手拍扁到 2D 传感器上的
你的摄像头恪守经典的 **针孔相机投影** $\mathbb{P}^3 \to \mathbb{P}^2$。相机坐标系下的三维关节点 $\mathbf{X}_i = (X_i, Y_i, Z_i)^\top$ 穿过内参矩阵 $\mathbf{K}$，被压扁到像素坐标 $(u_i, v_i)$ 上：

$$
\tilde{\mathbf{u}}_i = \begin{pmatrix} f_x & 0 & c_x \\ 0 & f_y & c_y \\ 0 & 0 & 1 \end{pmatrix} \begin{pmatrix} X_i \\ Y_i \\ Z_i \end{pmatrix} \implies u_i = f_x \frac{X_i}{Z_i} + c_x, \quad v_i = f_y \frac{Y_i}{Z_i} + c_y
$$

MediaPipe 的神经网络（BlazePalm ROI 检测器 + 21 关键点 3D 回归 CNN）会吐出最多两只手的归一化坐标：

$$
p_i = (x_i, y_i, z_i), \qquad x_i = \frac{u_i}{W} \in [0, 1], \quad y_i = \frac{v_i}{H} \in [0, 1], \quad z_i \text{ relative to wrist } (z_0 \approx 0)
$$

其中 $y_i$ 方向朝**下**（因为图形学工程师天生痛恨笛卡尔坐标系的理智与体面），$z_i$ 为相对于手腕的深度坐标（$z_0 \approx 0$）。

```text
          8   12  16  20      ← 指尖（食指、中指、无名指、小指）
          |   |   |   |
          7   11  15  19      ← DIP 远端指间关节
          |   |   |   |
      4   6   10  14  18      ← PIP 近端指间关节（4 = 拇指指尖）
       \  |   |   |   |
        3 5---9---13--17      ← MCP 掌指关节（刚性掌骨桥！）
         \ \  |  /   /
          2 \ | /   /
           1 \|/   /
              0               ← 手腕原点
```

### 2.2 近似消去相机距离 $Z_0$（趁射影几何学家还没踹门而入）
假设你的手悬停在距离摄像头平均深度 $Z_0$ 处，且手掌自身厚度满足 $\Delta Z \ll Z_0$（**弱透视 / 缩放正交投影区间**）。在像素空间里（假设像素近似正方形 $f_x \approx f_y = f$），任意两个关键点投影后的二维距离会随深度成反比缩放，并附带一个透视误差项：

$$
\lVert \mathbf{u}_a - \mathbf{u}_b\rVert_2 = \frac{f}{Z_0}\,\lVert \mathbf{X}_a - \mathbf{X}_b\rVert_{2,xy} + \mathcal{O}\!\left(\frac{\Delta Z}{Z_0^2}\right)
$$

如果我们傻乎乎地直接用原始像素设阈值，那你稍微往前凑近抓一把零食，所有距离就会翻倍，应用立马像一台闹鬼的泰勒明琴一样陷入恐慌。相反，[`compute_palm_metrics()`](../../../src/hand_mpris/gestures.py) 选择拿你 **手掌自己的骨架当尺子** 来量你的手：

**1. 刚性手掌重心**（完全不受手指弯曲影响）：

$$
\mathbf{c}_{\text{palm}} = \frac{1}{5} \sum_{i \in \{0, 5, 9, 13, 17\}} (x_i, y_i)
$$

**2. 手掌基准尺**（归一化坐标下从手腕 $p_0$ 到中指掌指关节 $p_9$ 的 $L_2$ 范数）：

$$
S_{\text{palm}} = \max\!\left(\lVert p_9 - p_0\rVert_2,\; 10^{-4}\right)
$$

**3. 弱透视商归一化**（Hand MPRIS 里几乎所有手势阈值都住在这里！）：

$$
\hat{d}(a, b) = \frac{\lVert p_a - p_b \rVert_2}{S_{\text{palm}}} \approx \frac{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}} = \frac{\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}}
$$

好了，趁愤怒的射影几何学家还没挥着粉笔踹开大门，我们先老实交代两个严谨性免责声明：
- **弱透视近似**：深度消去（$1/Z_0$）是 **近似成立** 的，不是神圣不可侵犯的自然法则——你要是把整只手怼到广角镜头前 8 厘米，或者在 $Z$ 方向剧烈前倾后仰，透视缩短效应照样会甩你一脸 $\mathcal{O}(\Delta Z / Z_0)$ 的残余误差。
- **宽高比哈哈镜效应**：由于 MediaPipe 分别计算 $x_i = u_i / W$ 与 $y_i = v_i / H$，在非正方形的 $16\text{:}9$ 画面里，归一化坐标 $y$ 实际上相对于 $x$ 被悄悄拉长了 $W/H$ 倍（假设像素为正方形 $f_x \approx f_y$）。因此只有在正方形画面或者同轴方向上，$f$ 才能干干净净地约分掉、还原为纯粹的欧氏比值 $\lVert \Delta\mathbf{X}_{ab}\rVert_{2,xy} / \lVert \Delta\mathbf{X}_{90}\rVert_{2,xy}$——把手从竖直转到水平，难免会混入一点轻微的宽高比畸变。而在真正讲究二维物理各向同性的地方（相对模式隔空鼠标移动），第 6.4 节会明明白白给 $\Delta y$ 乘上 $H/W$，把被扭曲的现实掰回来。

---

## 3. 手指运动学：余弦定理、凌晨两点的魔数与 3D 深度救援

### 3.1 为什么距离比值吊打原始关节角（以及数学在哪儿结束、玄学在哪儿开始）
考虑由手腕（$p_0$）、PIP 关节（$p_{\text{pip}}$）和指尖（$p_{\text{tip}}$）构成的三角形，PIP 处的内弯角为 $\phi$，指节段长度为 $\ell = \lVert p_{\text{tip}} - p_{\text{pip}}\rVert_2$。由 **余弦定理**：

$$
d_{\text{tip}}^2 = d_{\text{pip}}^2 + \ell^2 - 2\,d_{\text{pip}}\,\ell\cos\phi
$$

- **伸直的手指**（$\phi \to \pi \implies \cos\phi \to -1$）：$d_{\text{tip}} \to d_{\text{pip}} + \ell$，把比值 $d_{\text{tip}} / d_{\text{pip}}$ 舒舒服服地推到远高于 $1$。
- **弯曲的手指**（$\phi \lesssim \pi/2 \implies \cos\phi > 0$）：$d_{\text{tip}}$ 向 $d_{\text{pip}}$ 甚至其内侧回缩，把 $d_{\text{tip}} / d_{\text{pip}}$ 一路拽向（或跌破）$1$。

现在到了残酷而诚实的坦白时刻：余弦定理只给了我们 **单调几何不在场证明**，解释为什么这个比值能把伸直和弯曲分开——它可 **没有** 神奇地证明下面任何一组精确截断值！[`classify_hand_pose()`](../../../src/hand_mpris/gestures.py) 里的这些具体阈值（`1.12`、`1.02`、`0.45`、`0.35`、`1.15`）是 **纯血统的经验启发式魔数**，是在凌晨两点对着摄像头尴尬挥手直到它不再撒谎的古老科学坩埚里千锤百炼出来的。它们合力构建了一个 **带 `"mid"` 炼狱缓冲区的三元分类器**，防止半弯不直的过渡帧在两个状态间疯狂频闪：

$$
\text{state}(k) = \begin{cases} \text{extended} & \text{if } d_{\text{tip}} > 1.12\,d_{\text{pip}} \;\wedge\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) > 0.45 \\[4pt] \text{curled} & \text{if } d_{\text{tip}} < 1.02\,d_{\text{pip}} \;\vee\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) < 0.35 \;\vee\; d_{\text{tip}} < 1.15\,d_{\text{mcp}} \\[4pt] \text{mid} & \text{otherwise} \end{cases}
$$

统计四根手指（食指、中指、无名指、小指）中的 $E = \#\{\text{extended}\}$ 与 $C = \#\{\text{curled}\}$：
`OPEN`（$E \ge 3, C = 0$）· `CLOSED`（$C \ge 3, E = 0$）· `ONE_FINGER`（$E = 1, C = 3$）· `TWO_FINGERS`（$E = 2, C = 2$）。

### 3.2 把指向镜头的手指从透视坍缩中抢救出来
假设你胆大包天地同时开启了 **食指环形音量** 和 **单指语音助手**。两者都只伸出一根孤独的食指——一个 **笔直指天**（语音助手），另一个 **直戳镜头**，活像在指控你的笔记本电脑犯了什么罪（音量旋钮）。

将一根长度为 $L$ 的食指朝向摄像头抬离像平面一个仰角 $\beta \in [0, \pi/2]$：

$$
\lVert p_8 - p_5\rVert_{2,xy} = L\cos\beta, \qquad z_5 - z_8 = L\sin\beta
$$

当你迎面直指屏幕（$\beta \to \pi/2$），$\cos\beta \to 0$：你的二维手指长度遭遇 **彻底的透视坍缩**，任何纯 2D 检测器都会一本正经地发誓你正攥着拳头。与此同时，$\sin\beta \to 1$，把 3D 深度突出比像信号弹一样点亮在夜空里：

$$
r_z = \frac{z_5 - z_8}{S_{\text{palm}}} > 0.25 \qquad \text{or} \qquad \left(\text{extended} \;\wedge\; r_{\text{up}} = \frac{y_5 - y_8}{S_{\text{palm}}} < 0.45\right)
$$

Hand MPRIS 就这样轻而易举地区分开了 *“我正冲着屏幕拧一个隐形音量旋钮”* 和 *“我竖起一根手指正经点播 The Killers”*。

---

## 4. 连续帧游程防抖、方向锥与蓄力回摆物理学

### 4.1 用连续帧游程滤波器消灭幻觉
假设某个神经质的摄像头每一帧有 $p = 0.05$（5%）的概率把你的手势认错。在 30 FPS 下，如果不做防抖，你每秒就会喜提 **1.5 次幽灵暂停**——基本等于强行把 Spotify 变成了一场非自愿的 Dubstep 鬼畜混音。

[`config.py`](../../../src/hand_mpris/config.py) 强迫分类器必须连续 $N$ 帧咬死同一个手势，才允许触发任何动作：

$$
N(r) = \mathrm{clamp}\!\left(\mathrm{round}\!\left(6 - \frac{r - 0.1}{0.9}\cdot 4\right),\; 2,\; 6\right)
$$

在一个帧间误差满足 **独立同分布（i.i.d.）** 的完美教科书宇宙里，默认响应度（$N = 4$ 帧 $\approx 133\text{ ms}$）能把误触发连续帧的概率碾压至 $p^N$：

$$
P_{\text{i.i.d.}}(\text{false streak}) = (0.05)^4 = 6.25 \times 10^{-6}
$$

纸面算来，这能把 **每秒 1.5 次误触发** 压低到 **大约每 1.5 小时 1 次**。**回到现实：** 真实世界里摄像头和 MediaPipe 的幻觉可不会彬彬有礼地互相独立——它们具有 **时间相关性**，而且像干脆面君一样成群结队出没（运动模糊、廉价自动曝光闪烁、局部遮挡，或者一个尴尬的半吊子手势赖着 3–5 帧不走）。因为 $P(\text{error}_t \mid \text{error}_{t-1}) \gg p$，实际现场的突发误报率高于 $p^N$；请把 $p^N$ 当作一个乐观的下界，别拿它当法庭宣誓书。即便如此，4 帧连续确认依然能瞬间蒸发掉孤立的 1–2 帧毛刺，同时对人类反应速度来说几乎毫无延迟感。

### 4.2 接收锥与 $16.9^\circ$ 的对角线无人区
相对于张开手掌时的锚点 $\mathbf{a} = (a_x, a_y)$，归一化位移为 $(\Delta\hat{x}, \Delta\hat{y}) = (\mathbf{c}_{\text{palm}} - \mathbf{a}) / S_{\text{palm}}$。切歌滑动和竖直音量被关进 $\mathbb{R}^2$ 中两个 **严格不相交的锥体** 里：

$$
\mathcal{C}_{\text{swipe}} = \left\{|\Delta\hat{x}| > 1.3\,|\Delta\hat{y}|\right\} \;\;(\theta \in [-37.6^\circ, +37.6^\circ])
$$

$$
\mathcal{C}_{\text{volume}} = \left\{|\Delta\hat{y}| > 1.4\,|\Delta\hat{x}|\right\} \;\;(\theta \in [54.5^\circ, 125.5^\circ])
$$

在 $37.6^\circ$ 与 $54.5^\circ$ 之间夹着一片 **$16.9^\circ$ 的对角线缓冲无人区**，所有软绵绵、犹豫不决的面条式斜向挥手都会在这里悄无声息地阵亡——确保你绝不会在想把最爱的歌调大声时手滑把它切掉！

```text
                +y（图像中朝下）
                    ▲  音量锥 (±35.5°)
                 \  │  /
         无人区    \ │ /    无人区（16.9° 楔形区）
                   \│/
   ◀────────────────┼────────────────▶  切歌滑动锥 (±37.6°)
   下一首 (-x)      /│\       上一首 (+x)
                  / │ \
```

- **切歌阈值**：$\tau_{\text{swipe}}(s) = 1.35 - \frac{s - 0.1}{0.9}\cdot 0.95 \in [0.40, 1.35]$ 个手掌单位。
- **蓄力折返重锚定**：人类是相当好猜的灵长类动物，往 *左* 猛挥之前总会下意识先把手臂往 *右* 轻轻蓄个力。通过持续追踪带符号的峰值偏移 $\Delta\hat{x}_{\text{peak}}$，一旦满足 $|\Delta\hat{x}_{\text{peak}} - \Delta\hat{x}| > 0.14$ 就立刻把锚点吸附到折返拐点上，你那充满戏剧张力的蓄力动作就绝不会偷走真正滑动的距离。
- **底部边缘保护**：凡是 $c_y \ge 0.85$ 的向下音量步进一律当场否决，免得你胳膊酸了垂回桌面时顺手把系统音量干回 0%。

---

## 5. 环形音量：角累积与为什么 `acos` 是颗暗雷

在 [`_check_circular_volume()`](../../../src/hand_mpris/gestures.py#L597-L676) 中，你伸出的食指指尖会在一个 $0.90\text{ s}$ 的滑动时间窗口内描出一条轨迹 $\gamma = \{\mathbf{p}_1, \mathbf{p}_2, \dots, \mathbf{p}_m\}$。

### 5.1 拒绝咖啡因过量式的一维手抖
首先，轨迹的轴对齐包围盒必须证明自己确实是二维的（而不是喝完第三杯浓缩咖啡后的左右高频帕金森）：

$$
\min(\text{span}_x, \text{span}_y) \ge 0.08\,S_{\text{palm}} \quad\wedge\quad \max(\text{span}_x, \text{span}_y) \ge 0.20\,S_{\text{palm}}
$$

包围盒的中点 $\mathbf{c}_{\text{dial}} = \left(\frac{x_{\min}+x_{\max}}{2}, \frac{y_{\min}+y_{\max}}{2}\right)$ 便成了悬停在半空中的那枚隐形音量旋钮的浮动圆心。

### 5.2 用 `atan2(cross, dot)` 做离散角累积
拓扑学家们，先把干草叉放下——我们没打算来抢菲尔兹奖！没错，这里的灵感确实厚颜无耻地借自 **卷绕数（winding number）** $\frac{1}{2\pi}\oint_{\gamma} d\theta \in \mathbb{Z}$（用于统计闭合曲线绕定点的圈数）。但在现实世界里，你的指尖画的是一条 **开放轨迹**，而且浮动圆心 $\mathbf{c}_{\text{dial}}$ 会随着滑动窗口推进而 **动态漂移**——所以 Hand MPRIS 实际计算的是 **离散有符号角累积（discrete signed angular accumulation）**，而非严格意义上的拓扑卷绕数：

$$
\Theta = \sum_{t} \Delta\theta_t
$$

对于相邻两帧的径向向量 $\mathbf{v}_1 = \mathbf{p}_{t-1} - \mathbf{c}_{\text{dial}}$ 与 $\mathbf{v}_2 = \mathbf{p}_t - \mathbf{c}_{\text{dial}}$，我们将二维 **标量叉积**（有符号平行四边形面积）与 **点积** 配对使用：

$$
\mathbf{v}_1 \times \mathbf{v}_2 = v_{1x}v_{2y} - v_{1y}v_{2x} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\sin(\Delta\theta_t)
$$

$$
\mathbf{v}_1 \cdot \mathbf{v}_2 = v_{1x}v_{2x} + v_{1y}v_{2y} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\cos(\Delta\theta_t)
$$

$$
\Delta\theta_t = \mathrm{atan2}\!\left(\mathbf{v}_1 \times \mathbf{v}_2,\;\; \mathbf{v}_1 \cdot \mathbf{v}_2\right) \in (-\pi, \pi]
$$

**为什么数值分析学家一看见 `acos(dot / (r1 * r2))` 就会浑身起荨麻疹：**

**1.** `acos` 直接把旋转的 **正负号** 扔进了垃圾桶——顺时针和逆时针瞬间变成无法分辨的双胞胎。

**2.** 看看 $\arccos(u)$ 在帧间小角度下的导数（$\Delta\theta \to 0 \implies u = \cos\Delta\theta \to 1^-$）：

$$
\left|\frac{d}{du}\arccos(u)\right| = \frac{1}{\sqrt{1 - u^2}} = \frac{1}{|\sin\Delta\theta|} \approx \frac{1}{|\Delta\theta|} \xrightarrow{\Delta\theta \to 0} \infty
$$

它的 **条件数恰恰在 30 FPS 日常运动最常发生的区间里爆炸到无穷大**！更妙的是，只要一次人畜无害的 IEEE-754 浮点舍入打个嗝算出 $u = 1.0000000000000002$，Python 就会在最尴尬的瞬间原地引爆 `ValueError: math domain error`。

**3.** 反观 $\mathrm{atan2}(y, x)$，只要落在内侧保护半径之外（$r_1, r_2 \ge 0.05\,S_{\text{palm}}$），其梯度 $\lVert \nabla\mathrm{atan2}\rVert_2 = 1/r$ 处处波澜不惊、优雅得体。

### 5.3 跳变剔除、反向阻尼与灵敏度缩放
- 任何单帧瞬移 $|\Delta\theta_t| > 1.35\text{ rad}$（在 33 ms 内猛甩约 $77^\circ$）一律按追踪幻觉当场打发。
- 一旦反向旋转，累积器立刻施加阻尼衰减（$\Theta \leftarrow 0.45\,\Theta$），方便你在不小心把音量拧超人类耳膜承受极限时一脚踩死刹车。
- 每触发一格音量步进需要扫过的弧度为 $\Delta\theta_{\text{step}}(s) = 4.70 - \frac{s - 0.1}{0.9}\cdot 3.45 \in [72^\circ, 270^\circ]$。
- 承蒙第 1.3 节那个记仇的反射行列式（$\det = -1$）与朝下的 $+y$ 轴狼狈为奸，物理世界里的顺时针画圈会累积出 **负的** $\Delta\theta_t$：
  - $\Theta \le -\Delta\theta_{\text{step}} \implies$ **音量增大**（顺时针 ↻）
  - $\Theta \ge +\Delta\theta_{\text{step}} \implies$ **音量减小**（逆时针 ↺）

---

## 6. 隔空鼠标 DSP：时变 IIR 滤波器、施密特触发器与顺手牵羊来的 $\Sigma\Delta$ DAC 数学

### 6.1 捏合不变的重心锚点
想看一个极其滑稽、能让你精准错过全互联网每一个关闭按钮 “X” 足足 40 像素的办法吗？直接追踪食指指尖 $p_8$ 当虚拟光标，然后再试着捏合点击——你的食指会垂直俯冲去够大拇指，在按下的那一毫秒精准地把光标从按钮上拽飞。教科书级新手惨案。

因此，[`compute_cursor_anchor()`](../../../src/hand_mpris/mouse_gestures.py) 把光标牢牢钉在三根完全不在乎指尖在干嘛的骨头的 **凸重心组合** 上：

$$
\mathbf{a}_t = 0.45\,p_5 + 0.35\,p_9 + 0.20\,p_0, \qquad (0.45 + 0.35 + 0.20 = 1)
$$

由于 $p_5$（食指掌指关节）、$p_9$（中指掌指关节）与 $p_0$（手腕）组成了一个近乎刚性的平面三角形，你的指尖在下方像隐身忍者一样利落捏合时，光标依然稳如泰山地死钉在目标上。

### 6.2 速度自适应 IIR 低通滤波器（冻结系数 Z 域忏悔录！）
假如平滑增益 $\alpha \in (0, 1)$ 是 **常数**，那么指数移动平均 $\hat{\mathbf{p}}_n = \alpha\,\mathbf{a}_n + (1 - \alpha)\,\hat{\mathbf{p}}_{n-1}$ 就是一个乖巧的线性时不变（LTI）**一阶无限冲激响应（IIR）低通滤波器**，其 Z 变换传递函数为：

$$
H(z) = \frac{\hat{P}(z)}{A(z)} = \frac{\alpha}{1 - (1 - \alpha)z^{-1}}
$$

在采样率 $f_s = 30\text{ Hz}$ 下，求解 $|H(e^{j\omega_c})|^2 = \frac{1}{2}$ 可得精确的 $-3\text{ dB}$ 截止频率：

$$
f_c(\alpha) = \frac{f_s}{2\pi}\arccos\!\left(1 - \frac{\alpha^2}{2(1 - \alpha)}\right), \qquad \text{valid for } 0 < \alpha \le 2\sqrt{2} - 2 \approx 0.8284
$$

> **暗藏的 DSP 陷阱（免费 `NaN` 发生器！）：** 试着把 $\alpha > 2\sqrt{2} - 2 \approx 0.8284$ 塞进上面那条公式，$1 - \frac{\alpha^2}{2(1-\alpha)}$ 就会一头扎穿 $-1$，直接从复平面里召唤出 `NaN`！从物理上讲，这是因为滤波器增益 $|H(e^{j\omega})|$ 一路飙到奈奎斯特频率（$f_s/2 = 15\text{ Hz}$）都始终高过 $1/\sqrt{2}$（$-3\text{ dB}$），所以在奈奎斯特频率之下根本 **不存在** 精确的 $-3\text{ dB}$ 截止点。

当然，固定 $\alpha$ 会逼你在 **三倍浓缩咖啡级光标抖动** 和 **糖浆糊脸级拖影延迟** 之间做二选一。于是 [`MouseGestureTracker`](../../../src/hand_mpris/mouse_gestures.py) 干脆耍起了滑头，根据瞬时手速 $v_t = \lVert \mathbf{a}_t - \hat{\mathbf{p}}_{t-1}\rVert_2$ 逐帧动态调整 $\alpha$：

$$
\alpha_{\text{base}}(\sigma) = 0.85 - 0.71\,\sigma, \qquad \alpha(v_t) = \mathrm{clamp}\!\left(\alpha_{\text{base}}(\sigma) + \min(0.55,\; 9.0\,v_t),\;\; 0.10,\;\; 0.95\right)
$$

坦白从宽：因为 $\alpha(v_t)$ 每一帧都在变，运行中的真实滤波器其实是 **时变的**（且对 $\mathbf{a}_t$ 非线性），所以上面的 $H(z)$ 只是一张 **冻结系数的瞬时快照**——这是 DSP 工程师在极点开始沿着单位圆狂奔时用来保住理智的体面虚构。不过在三个典型速度下把 $\alpha$ 冻住一看（$f_s = 30\text{ Hz}$），全貌依然一目了然：
- **狙击一颗微小的关闭按钮**（$\sigma = 1.0, v_t \approx 0 \implies \alpha = 0.14$）：$f_c \approx 0.72\text{ Hz}$ —— **把 8–15 Hz 的手部震颤暴捶衰减 $\sim 20\text{–}22.5\text{ dB}$**！
- **悠闲悬停浏览**（$\sigma = 0.55, v_t \approx 0 \implies \alpha = 0.46$）：$f_c \approx 3.04\text{ Hz}$ —— 从容而文明。
- **跨双屏暴力甩手**（$v_t \ge 0.06 \implies \alpha \to 0.95 > 0.8284$）：奈奎斯特频率以下压根没有 $-3\text{ dB}$ 截止点（连 $15\text{ Hz}$ 都衰减不到 $0.9\text{ dB}$！），极点 $z = 1 - \alpha = 0.05$ 紧贴原点——**几乎零延迟**。

### 6.3 施密特触发器迟滞与双手 X/Y 滚动
捏合距离同样以手掌为单位归一化：$r_{\text{left}} = \hat{d}(p_4, p_8)$，$r_{\text{right}} = \hat{d}(p_4, p_{12})$。如果只设单一阈值，只要手指在似碰非碰的临界点稍微晃一晃，点击就会像一台闹鬼的发报机一样疯狂连点，因此我们把犹豫不决的指尖关进了模拟电路里的 **施密特触发器（Schmitt trigger）**，配上 $38\%$ 的迟滞护城河以及 2 帧防抖：

$$
\tau_{\text{engage}}(s_p) = 0.24 + \frac{s_p - 0.1}{0.9}\cdot 0.24 \in [0.24,\; 0.48], \qquad \tau_{\text{release}} = 1.38\,\tau_{\text{engage}}
$$

```text
  捏合比 r
      │    已松开 (0)
τ_rel ┼ ─ ─ ─ ─ ─ ─ ─ ─ ┐  ← 必须张开超过 1.38× 才能逃离！
      │    迟滞护城河    │
τ_eng ┼ ─ ─ ─ ─ ┐       │  ← 必须捏紧低于 1.00× 才触发点击！
      │         └───────┴── 已点击 / 拖拽中 (1)
```

而且单靠一只手显然还不够有舞台感：**双手滚动模式（Dual-Hand Scroll Mode）** 让你用设定的主手（`Right` 或 `Left`）操控指针，直到你召唤出 **副手** 并闭合其拇指 + 食指施密特触发器（$r_{\text{sec}} \le \tau_{\text{engage}}$）。在切换的瞬间：
1. 主手若正在拖拽，立刻干净地发送 `LEFT_UP`（免得你的浏览器窗口从此死死粘在光标上）。
2. 运动锚点重置（过渡帧 $\Delta = 0$ —— 零瞬移）。
3. 主手移动立刻化身丝滑的二维滚动刻度：

$$
\Delta s_x = +(\hat{x}_t - \hat{x}_{t-1})\,g_{\text{scroll}}, \qquad \Delta s_y = -(\hat{y}_t - \hat{y}_{t-1})\,g_{\text{scroll}}
$$

### 6.4 宽高比各向同性与仿射屏幕映射
**相对触控板模式**：还记得第 2.2 节那个 $16\text{:}9$ 哈哈镜吗？给 $\Delta y$ 乘上 $H/W$ 即可恢复 **各向同性的物理运动**，让你在空中画一个圆时，光标画出来的也真的是圆，而不是一颗被压扁的土豆：

$$
\Delta x_{\text{px}} = \Delta\hat{x}\cdot G(s), \qquad \Delta y_{\text{px}} = \Delta\hat{y}\cdot G(s)\cdot\frac{H}{W}
$$

**绝对屏幕映射**：把舒适的画面内框 $[m, 1-m]^2$（$m \in [0.05, 0.30]$）仿射拉伸到 16 位虚拟桌面坐标 $[0, 65535]^2$，免得你为了够一下任务栏把手肘甩脱臼：

$$
A_x = \mathrm{round}\!\left(65535\cdot\mathrm{clamp}\!\left(\frac{\hat{x} - m}{1 - 2m},\; 0,\; 1\right)\right)
$$

### 6.5 把 Hi-Fi 音频 DAC 的数学偷来给鼠标用：一阶 $\Sigma\Delta$ 量化
整座代码库里我们最得意的“厚颜无耻式杀鸡用牛刀”藏在 [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py) 里。操作系统的虚拟鼠标接口（`evdev.UInput`、Win32 `SendInput`）只认 **整数**（$\mathbb{Z}$）。要是你轻轻以 $+0.4\text{ px/frame}$ 的速度挪动手掌，天真的四舍五入会给你演出一出：

$$
\mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0 \dots
$$

（光标从此修成正果，进入永恒的禅定状态。）

于是 `MouseInputController` 直接从发烧级音频 DAC 里顺来一套 **一阶误差反馈 Sigma-Delta（$\Sigma\Delta$）量化器**，并在全部四个轴（`_rem_dx`、`_rem_dy`、`_rem_scroll_x`、`_rem_scroll_y`）上全线铺开。从 $e_0 = 0$ 出发，每一帧先累加量化前总和 $u_t$，再取整输出 $n_t$，并把量化后残差 $e_t \in [-0.5, 0.5]$ 偷偷存进下一帧：

$$
u_t = e_{t-1} + \delta_t, \qquad n_t = \mathrm{round}(u_t), \qquad e_t = u_t - n_t
$$

移项可得 $n_t = \delta_t + e_{t-1} - e_t$。两边同时施加 Z 变换（取 $e_0 = 0$），作用在残差 $e_t$ 上的精确 **噪声传递函数（Noise Transfer Function, NTF）** 顿时原形毕露：

$$
N(z) = \Delta(z) + \underbrace{(z^{-1} - 1)}_{\text{NTF}(z)}\,E(z)
$$

在直流处（$z = 1$，也就是 **累积指针位置**）对 $\text{NTF}(z)$ 求值：

$$
\text{NTF}(1) = 1^{-1} - 1 = 0 \implies \left|\sum_{t=1}^{K} n_t - \sum_{t=1}^{K} \delta_t\right| = |e_0 - e_K| = |e_K| \le 0.5\text{ px}
$$

**永远不超过 0.5 像素！** 量化噪声被整整齐齐地从直流频段踹了出去，一股脑倾倒在奈奎斯特高频端——是的，我们货真价实地部署了 Hi-Fi 音频噪声整形数学，只为了让你能以每帧 $0.4$ 像素的速度丝滑刷梗图。

---

## 7. 给数学极客同行（以及吹毛求疵的评审员）的速查表

| 子系统 | 核心数学机械 | 代码位置 |
| :--- | :--- | :--- |
| **色彩与带宽** | 正交置换 $\mathbf{P}^2=\mathbf{I}_3$；BT.601 仿射变换；USB 2.0 单端点等时上限 vs. $8\times8$ DCT-II | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **镜像与手性** | 反定向正交反射 $\mathbf{M}\in O(2)\setminus SO(2)$，$\det(\mathbf{M}) = -1$ | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **尺度不变性** | 弱透视商归一化 $\hat{d} = \lVert p_a - p_b\rVert_2 / \lVert p_9 - p_0\rVert_2$（近似 $1 / Z_0$ 消去；附宽高比说明） | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **手指与 3D 深度** | 余弦定理不在场证明 + 凌晨两点经验死区 + $z$ 轴突出比 $r_z = (z_5 - z_8)/S_{\text{palm}}$ 对抗 $\cos\beta$ 坍缩 | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **防抖与方向锥** | 连续帧游程滤波器（$p^N$ i.i.d. 下界）+ 不相交锥体（$\pm 37.6^\circ$、$\pm 35.5^\circ$、$16.9^\circ$ 缓冲带） | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **环形音量** | 基于良态 $\mathrm{atan2}(\mathbf{v}_1 \times \mathbf{v}_2,\; \mathbf{v}_1 \cdot \mathbf{v}_2)$ 的离散有符号角累积 | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **光标滤波与捏合** | 重心锚点；时变 IIR（冻结 $\alpha$ 之 $H(z)$，$\alpha \le 0.828$ 时存在 $-3\text{ dB}$ 截止）；施密特触发器（$1.38\times$） | [`mouse_gestures.py`](../../../src/hand_mpris/mouse_gestures.py) |
| **亚像素 / 滚动** | 一阶 $\Sigma\Delta$ 量化器，$\text{NTF}(z) = z^{-1} - 1$（零直流漂移！） | [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py) |

*折腾了这么多，就为了窝在沙发上给 Spotify 按个暂停。不用谢。* 🛋️✨
