🌐 **Languages:** **English** · [Português (BR)](i18n/pt-br/NERD_MATH.md) · [Español](i18n/es/NERD_MATH.md) · [Deutsch](i18n/de/NERD_MATH.md) · [Français](i18n/fr/NERD_MATH.md) · [日本語](i18n/ja/NERD_MATH.md) · [中文](i18n/zh/NERD_MATH.md) · [Русский](i18n/ru/NERD_MATH.md)

# The Nerd Math Behind Hand MPRIS

> *"Wait — you dragged linear algebra, projective geometry, angular integration, time-varying IIR filters, and audio-DAC sigma-delta modulators into a Python app just to avoid moving your wrist 30 cm to hit the spacebar?"*
> — **Correct. Laziness is the mother of over-engineering, and we regret nothing.** ☕✋😈

This is the unapologetically nerdy, slightly unhinged mathematical autopsy of **Hand MPRIS**. Every single equation below actually executes in production — zero decorative textbook cosplay, zero fake Greek letters to impress recruiters, and every suspiciously specific constant maps straight to [`src/hand_mpris/`](../src/hand_mpris/).

---

## 0. From Photons to Spotify: The Full Numerical Pipeline

Before a lazy flick of your wrist skips a song you're pretending not to like, a single webcam frame gets mugged by six distinct branches of applied mathematics:

```mermaid
flowchart LR
    Cam["1. Optics & Coding\nYUYV 4:2:2 vs 8×8 DCT MJPEG\ncamera.py"] --> CV["2. Linear Algebra\nBGR↔RGB Permutation · O(2) Mirror\ncamera.py · tracker.py"]
    CV --> MP["3. Projective Vision\nBlazePalm + 21-Point 3D\nP³ → P² Weak Perspective"]
    MP --> Norm["4. Scale-Invariant Geometry\nPalm-Unit Quotient · Cosine Law\ngestures.py"]
    Norm --> Topo["5. Cones & Angular Tracking\nWind-Up Anchors · Angular Accumulation\ngestures.py"]
    Norm --> DSP["6. DSP & Control Theory\nTime-Varying IIR EMA · Schmitt Trigger\nΣΔ Quantizer · mouse_*.py"]
```

Grab an espresso and let's dissect the monster.

---

## 1. OpenCV: Frames as Tensors, USB Bandwidth Physics & Reflection Determinants

### 1.1 Your Webcam Feed Is Just a Giant 3D Tensor (With a 1990s Hangover)
When `cv2.VideoCapture.read()` ([`camera.py`](../src/hand_mpris/camera.py)) grabs a frame, OpenCV hands Python a contiguous NumPy tensor:

$$
\mathbf{I} \in \{0, 1, \dots, 255\}^{H \times W \times 3}
$$

Each pixel at row $y \in [0, H-1]$, column $x \in [0, W-1]$ is a vector $\mathbf{p}_{y,x} \in \mathbb{R}^3$. Thanks to a 30-year-old Windows 3.1 bitmap hangover that refuses to sober up, OpenCV stubbornly stores pixels backwards as $(B, G, R)^\top$, while MediaPipe lives in the current millennium and demands $(R, G, B)^\top$.

So on every single frame, [`tracker.py`](../src/hand_mpris/tracker.py) plays marriage counselor with `cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)` — applying the $3 \times 3$ **involutory orthogonal permutation matrix**:

$$
\mathbf{P} = \begin{pmatrix} 0 & 0 & 1 \\ 0 & 1 & 0 \\ 1 & 0 & 0 \end{pmatrix}, \qquad \mathbf{P}^\top = \mathbf{P}^{-1} = \mathbf{P}, \qquad \mathbf{P}^2 = \mathbf{I}_3, \qquad \det(\mathbf{P}) = -1
$$

Its eigenvalues are $\{+1, +1, -1\}$: green stays blissfully untouched (eigenvector $(0,1,0)^\top$), grayscale diagonals don't care (eigenvector $(1,0,1)^\top$), and the red-blue axis gets violently flipped (eigenvector $(1,0,-1)^\top$). Swapping BGR $\leftrightarrow$ RGB twice is literally the identity operator — which is comforting, because half of all OpenCV bugs in human history are forgetting whether you swapped it once or twice and turning everyone into Smurfs.

### 1.2 Why `YUYV` Turns Your HD Webcam Into a 1998 Security Camera
Ever wondered why a perfectly decent 720p webcam suddenly drops to a soul-crushing 10 FPS slideshow on Linux if you forget to negotiate `MJPEG`? No, it's not Python being "slow." It's **bandwidth arithmetic** laughing in your face.

In [`camera.py`](../src/hand_mpris/camera.py), Hand MPRIS interrogates Linux **V4L2** (`VIDIOC_ENUM_FMT`, `VIDIOC_ENUM_FRAMESIZES`, `VIDIOC_ENUM_FRAMEINTERVALS`) and Windows **DirectShow** (`CAP_DSHOW`) directly so your driver can't quietly stick you with **`YUYV`/`YUY2`** when **`MJPEG`** is sitting right there:

**`YUYV` / `YUY2` (Uncompressed 4:2:2)** stuffs two neighboring pixels into 4 bytes: $[Y_0,\; U,\; Y_1,\; V] \Rightarrow 16\text{ bits/pixel}$ ($2\text{ bytes/pixel}$). The raw firehose demanded across the cable is:

$$
B_{\text{YUYV}} = W \cdot H \cdot 2 \cdot f_{\text{fps}} \cdot 8 \text{ bits/s}
$$

Plug in $1280 \times 720$ at $30\text{ FPS}$:

$$
B_{\text{YUYV}} = 1280 \times 720 \times 2 \times 30 \times 8 = 442{,}368{,}000\text{ bits/s} \approx 442.4\text{ Mbps}
$$

Now look at the ceiling of a **single high-bandwidth USB 2.0 isochronous endpoint** — the specific streaming lane standard UVC webcams are stuck paying rent in (don't confuse this with every USB 2.0 transfer mode; bulk transfers and multi-endpoint schedules play by different rules). One high-bandwidth isochronous endpoint ships at most $3 \times 1024 = 3072\text{ bytes}$ per $125\;\mu\text{s}$ microframe ($8000\text{ microframes/s}$):

$$
B_{\text{USB 2.0 1-EP iso}} = 3072 \times 8000 \times 8 = 196.6\text{ Mbps} \quad (\approx 24.58\text{ MB/s})
$$

One $1280\times720$ `YUYV` frame weighs $1.843\text{ MB}$, so a single UVC isochronous pipe hard-caps `YUYV` at $\lfloor 24.576 / 1.843 \rfloor \approx 13\text{ FPS}$ — which camera firmware mercifully rounds down to **10 FPS** (and a cinematic **5 FPS** at 1080p!). You could rewrite the app in hand-tuned Assembly and that USB 2.0 isochronous endpoint would still smirk and hand you 10 frames a second.

**`MJPEG` (2D Discrete Cosine Transform Compression)** chops each channel into $8 \times 8$ tiles and projects them onto the **orthonormal 2D DCT-II cosine basis**:

$$
F(u, v) = \frac{1}{4}\,C(u)\,C(v)\sum_{x=0}^{7}\sum_{y=0}^{7} f(x, y)\cos\!\left[\frac{(2x+1)u\pi}{16}\right]\cos\!\left[\frac{(2y+1)v\pi}{16}\right]
$$

where $C(0) = 1/\sqrt{2}$ and $C(k) = 1$ for $k \in \{1,\dots,7\}$. Quantizing $\hat{F}(u,v) = \mathrm{round}(F(u,v)/Q(u,v))$ ruthlessly incinerates high-frequency sensor grain (and your pore details, you're welcome) while keeping hand silhouettes crisp — pulling **10:1 to 15:1 compression** ($\sim 30\text{–}45\text{ Mbps}$ at 720p30) and restoring buttery **30 FPS**.

Once OpenCV decodes `YUYV` or `MJPEG` into YCbCr, it hauls luma/chroma back to RGB via the **BT.601 affine transform**:

$$
\begin{pmatrix} R \\ G \\ B \end{pmatrix} = \begin{pmatrix} 1 & 0 & 1.402 \\ 1 & -0.344136 & -0.714136 \\ 1 & 1.772 & 0 \end{pmatrix} \begin{pmatrix} Y \\ C_b - 128 \\ C_r - 128 \end{pmatrix}
$$

### 1.3 Mirroring, Group Theory & The Pettiest Minus Sign in the Codebase
When `mirror_video = True`, [`camera.py`](../src/hand_mpris/camera.py) flips the image horizontally with `cv2.flip(frame, 1)`:

$$
\begin{pmatrix} x' \\ y' \\ 1 \end{pmatrix} = \underbrace{\begin{pmatrix} -1 & 0 & W - 1 \\ 0 & 1 & 0 \\ 0 & 0 & 1 \end{pmatrix}}_{\mathbf{T}_{\text{mirror}}} \begin{pmatrix} x \\ y \\ 1 \end{pmatrix}
$$

Stare at the $2 \times 2$ linear submatrix $\mathbf{M} = \mathrm{diag}(-1, 1)$. Its determinant is:

$$
\det(\mathbf{M}) = -1 \implies \mathbf{M} \in O(2) \setminus SO(2)
$$

It is an **orientation-reversing reflection** — the mathematical equivalent of swapping your left shoe onto your right foot and acting like nothing happened. Any linear algebraist knows what an orientation-reversing map does to a 2D cross product:

$$
(\mathbf{M}\mathbf{u}) \times (\mathbf{M}\mathbf{v}) = \det(\mathbf{M})\,(\mathbf{u} \times \mathbf{v}) = -(\mathbf{u} \times \mathbf{v})
$$

That **one petty minus sign** actively gaslit two separate features until we caught it red-handed:
1. **Left vs. Right Handedness** ([`tracker.py`](../src/hand_mpris/tracker.py)): MediaPipe's `HandLandmarker` assumes you love selfie mirrors ($\mathbf{M}$ applied). Turn `mirror_video` off and chirality flips — so `normalize_handedness()` multiplies chirality by $-1$ (swapping `"Left"` $\leftrightarrow$ `"Right"`) so dual-hand Air-Mouse doesn't suddenly convince you that you forgot which hand you write with.
2. **Circular Volume Spin Sign** ([`gestures.py`](../src/hand_mpris/gestures.py)): Mirroring flips physical clockwise into negative image-space angular sweep — which is how v0.3.0 briefly turned your imaginary volume knob backwards just to keep life exciting (more in Section 5!).

### 1.4 Translucent Overlays via Convex Blending
Those tasteful translucent HUD badges and Picture Mode's countdown ring in [`overlay.py`](../src/hand_mpris/ui/overlay.py) use `cv2.addWeighted`, which is just a fancy convex combination so a floating lavender pill can look smugly modern over your face:

$$
\mathbf{I}_{\text{out}} = \alpha\,\mathbf{I}_{\text{overlay}} + (1 - \alpha)\,\mathbf{I}_{\text{canvas}}, \qquad \alpha \in [0, 1]
$$

---

## 2. Projective Geometry ($\mathbb{P}^3 \to \mathbb{P}^2$) & The Palm-Unit Alibi

### 2.1 How MediaPipe Flattens Your 3D Hand Onto a 2D Sensor
Your webcam obeys the classic **pinhole camera projection** $\mathbb{P}^3 \to \mathbb{P}^2$. A 3D joint $\mathbf{X}_i = (X_i, Y_i, Z_i)^\top$ in camera coordinates gets squashed through the intrinsic matrix $\mathbf{K}$ onto pixels $(u_i, v_i)$:

$$
\tilde{\mathbf{u}}_i = \begin{pmatrix} f_x & 0 & c_x \\ 0 & f_y & c_y \\ 0 & 0 & 1 \end{pmatrix} \begin{pmatrix} X_i \\ Y_i \\ Z_i \end{pmatrix} \implies u_i = f_x \frac{X_i}{Z_i} + c_x, \quad v_i = f_y \frac{Y_i}{Z_i} + c_y
$$

MediaPipe's neural network (BlazePalm ROI detector + 21-keypoint 3D regression CNN) hands back normalized coordinates for up to 2 hands:

$$
p_i = (x_i, y_i, z_i), \qquad x_i = \frac{u_i}{W} \in [0, 1], \quad y_i = \frac{v_i}{H} \in [0, 1] \text{ (pointing DOWN, because graphics engineers hate Cartesian sanity)}, \quad z_i \text{ relative to wrist } (z_0 \approx 0)
$$

```text
          8   12  16  20      ← Fingertips (Index, Middle, Ring, Pinky)
          |   |   |   |
          7   11  15  19      ← DIP joints
          |   |   |   |
      4   6   10  14  18      ← PIP joints (4 = Thumb Tip)
       \  |   |   |   |
        3 5---9---13--17      ← MCP knuckles (rigid palm bridge!)
         \ \  |  /   /
          2 \ | /   /
           1 \|/   /
              0               ← Wrist origin
```

### 2.2 Approximately Canceling Camera Distance $Z_0$ (Before a Geometer Kicks Down the Door)
Suppose your hand hovers at mean depth $Z_0$ from the webcam, and its thickness $\Delta Z \ll Z_0$ (**weak-perspective / scaled-orthographic regime**). In pixel space (assuming roughly square pixels $f_x \approx f_y = f$), the projected 2D distance between two landmarks shrinks inversely with depth up to perspective error:

$$
\lVert \mathbf{u}_a - \mathbf{u}_b\rVert_2 = \frac{f}{Z_0}\,\lVert \mathbf{X}_a - \mathbf{X}_b\rVert_{2,xy} + \mathcal{O}\!\left(\frac{\Delta Z}{Z_0^2}\right)
$$

If we thresholded gestures in raw pixels, leaning in for a snack would double every distance and make the app panic like a haunted Theremin. Instead, [`compute_palm_metrics()`](../src/hand_mpris/gestures.py) measures your hand using **its own skeleton as a ruler**:

**1. Rigid Palm Barycenter** (immune to finger curling):

$$
\mathbf{c}_{\text{palm}} = \frac{1}{5} \sum_{i \in \{0, 5, 9, 13, 17\}} (x_i, y_i)
$$

**2. Palm Reference Ruler** ($L_2$ norm from Wrist $p_0$ to Middle MCP $p_9$ in normalized coordinates):

$$
S_{\text{palm}} = \max\!\left(\lVert p_9 - p_0\rVert_2,\; 10^{-4}\right)
$$

**3. Weak-Perspective Quotient Normalization** (every gesture threshold in Hand MPRIS lives here!):

$$
\hat{d}(a, b) = \frac{\lVert p_a - p_b \rVert_2}{S_{\text{palm}}} \approx \frac{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}} = \frac{\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}}
$$

Now, before an angry projective geometer kicks down the door waving a piece of chalk, let's confess two honest caveats:
- **Weak-perspective approximation**: Depth cancellation ($1/Z_0$) is **approximate**, not a divine law of nature — shove your hand 8 cm from a wide-angle lens or tilt it dramatically in $Z$, and perspective foreshortening slaps you with an $\mathcal{O}(\Delta Z / Z_0)$ residual error.
- **Aspect-ratio funhouse mirror**: Because MediaPipe divides $x_i = u_i / W$ and $y_i = v_i / H$ separately, a non-square $16\text{:}9$ frame quietly stretches normalized $y$ by $W/H$ relative to $x$ (assuming square pixels $f_x \approx f_y$). So $f$ only cancels cleanly into pure Euclidean $\lVert \Delta\mathbf{X}_{ab}\rVert_{2,xy} / \lVert \Delta\mathbf{X}_{90}\rVert_{2,xy}$ on square frames or along matching axes — spinning your hand from vertical to horizontal sneaks in a mild aspect-ratio warp. Where real 2D physical isotropy *actually* matters (Relative Air-Mouse movement), Section 6.4 explicitly multiplies $\Delta y$ by $H/W$ to un-warp reality.

---

## 3. Finger Kinematics: Law of Cosines, 2 AM Magic Numbers & 3D Rescue

### 3.1 Why Distance Ratios Beat Raw Joint Angles (and Where the Math Ends & Voodoo Begins)
Take the triangle formed by Wrist ($p_0$), PIP joint ($p_{\text{pip}}$), and Fingertip ($p_{\text{tip}}$), with internal bend angle $\phi$ at the PIP joint and finger segment length $\ell = \lVert p_{\text{tip}} - p_{\text{pip}}\rVert_2$. By the **Law of Cosines**:

$$
d_{\text{tip}}^2 = d_{\text{pip}}^2 + \ell^2 - 2\,d_{\text{pip}}\,\ell\cos\phi
$$

- **Extended finger** ($\phi \to \pi \implies \cos\phi \to -1$): $d_{\text{tip}} \to d_{\text{pip}} + \ell$, pushing $d_{\text{tip}} / d_{\text{pip}}$ comfortably above $1$.
- **Curled finger** ($\phi \lesssim \pi/2 \implies \cos\phi > 0$): $d_{\text{tip}}$ retreats toward or inside $d_{\text{pip}}$, dragging $d_{\text{tip}} / d_{\text{pip}}$ down toward (or below) $1$.

Now for the brutally honest part: the Law of Cosines gives us the **monotonic geometric alibi** for why this ratio separates open fingers from curled ones — it does **not** magically prove any of the exact cutoffs below! The specific thresholds (`1.12`, `1.02`, `0.45`, `0.35`, `1.15`) in [`classify_hand_pose()`](../src/hand_mpris/gestures.py) are **pure empirical heuristics**, forged in the ancient scientific crucible of waving awkwardly at a webcam at 2 AM until it stopped lying. Together they build a **ternary classifier with a `"mid"` purgatory** so half-curled transition frames don't strobe between states:

$$
\text{state}(k) = \begin{cases} \text{extended} & \text{if } d_{\text{tip}} > 1.12\,d_{\text{pip}} \;\wedge\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) > 0.45 \\[4pt] \text{curled} & \text{if } d_{\text{tip}} < 1.02\,d_{\text{pip}} \;\vee\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) < 0.35 \;\vee\; d_{\text{tip}} < 1.15\,d_{\text{mcp}} \\[4pt] \text{mid} & \text{otherwise} \end{cases}
$$

From $E = \#\{\text{extended}\}$ and $C = \#\{\text{curled}\}$ across the 4 fingers (Index, Middle, Ring, Pinky):
`OPEN` ($E \ge 3, C = 0$) · `CLOSED` ($C \ge 3, E = 0$) · `ONE_FINGER` ($E = 1, C = 3$) · `TWO_FINGERS` ($E = 2, C = 2$).

### 3.2 Rescuing Pointing Fingers From Perspective Implosion
Suppose you boldly turn on **Circular Index-Finger Volume** AND **1-Finger Voice Assistant** at the same time. Both use one lone index finger — one pointing **straight up** (Voice), the other pointing **straight at the lens** like you're accusing your laptop of something (Volume dial).

Tilt an index finger of length $L$ toward the camera by elevation angle $\beta \in [0, \pi/2]$ out of the image plane:

$$
\lVert p_8 - p_5\rVert_{2,xy} = L\cos\beta, \qquad z_5 - z_8 = L\sin\beta
$$

Point dead-on at the screen ($\beta \to \pi/2$) and $\cos\beta \to 0$: your 2D finger length suffers **total perspective implosion**, and any 2D-only detector will solemnly swear you're making a fist. Meanwhile $\sin\beta \to 1$, lighting up the 3D depth protrusion ratio like a flare gun:

$$
r_z = \frac{z_5 - z_8}{S_{\text{palm}}} > 0.25 \qquad \text{or} \qquad \left(\text{extended} \;\wedge\; r_{\text{up}} = \frac{y_5 - y_8}{S_{\text{palm}}} < 0.45\right)
$$

That's how Hand MPRIS effortlessly distinguishes *"I'm spinning an invisible volume knob at the screen"* from *"I'm raising one finger upright to demand The Killers"*.

---

## 4. Run-Length Streak Debouncing, Directional Cones & Wind-Up Physics

### 4.1 Killing Hallucinations With a Run-Length Streak Filter
Suppose a twitchy webcam frame has a $p = 0.05$ (5%) chance of momentarily misclassifying your hand pose. At 30 FPS, without debouncing you'd get **1.5 phantom pauses every single second** — basically turning Spotify into an unintentional dubstep remix.

[`config.py`](../src/hand_mpris/config.py) forces the classifier to swear to the same pose for $N$ consecutive frames before anything happens:

$$
N(r) = \mathrm{clamp}\!\left(\mathrm{round}\!\left(6 - \frac{r - 0.1}{0.9}\cdot 4\right),\; 2,\; 6\right)
$$

In a magical textbook universe where frame errors are **independent and identically distributed (i.i.d.)**, default responsiveness ($N = 4$ frames $\approx 133\text{ ms}$) crushes false streaks down to $p^N$:

$$
P_{\text{i.i.d.}}(\text{false streak}) = (0.05)^4 = 6.25 \times 10^{-6}
$$

On paper, that turns **1.5 false triggers/second** into **~1 every 1.5 hours**. **Reality check:** real webcam and MediaPipe hallucinations are *not* politely independent — they are **temporally correlated** and travel in packs like raccoons (motion blur, cheap auto-exposure flickering, partial occlusion, or an awkward half-pose lingering across 3–5 frames). Because $P(\text{error}_t \mid \text{error}_{t-1}) \gg p$, real field burst rates are higher than $p^N$; treat $p^N$ as an optimistic lower bound, not a courtroom affidavit. Even so, a 4-frame streak vaporizes isolated 1–2 frame glitches while feeling instantaneous to human reflexes.

### 4.2 Acceptance Cones & The $16.9^\circ$ Diagonal No-Man's-Land
Relative to an open-hand anchor $\mathbf{a} = (a_x, a_y)$, normalized displacement is $(\Delta\hat{x}, \Delta\hat{y}) = (\mathbf{c}_{\text{palm}} - \mathbf{a}) / S_{\text{palm}}$. Swipes and vertical volume are fenced into two **strictly disjoint cones** in $\mathbb{R}^2$:

$$
\mathcal{C}_{\text{swipe}} = \left\{|\Delta\hat{x}| > 1.3\,|\Delta\hat{y}|\right\} \;\;(\theta \in [-37.6^\circ, +37.6^\circ])
$$

$$
\mathcal{C}_{\text{volume}} = \left\{|\Delta\hat{y}| > 1.4\,|\Delta\hat{x}|\right\} \;\;(\theta \in [54.5^\circ, 125.5^\circ])
$$

Between $37.6^\circ$ and $54.5^\circ$ lies a **$16.9^\circ$ diagonal buffer zone** where sloppy, indecisive noodle-arm waves go to die — so you never accidentally skip your favorite track while trying to turn it up!

```text
                +y (DOWN in image)
                    ▲  Volume Cone (±35.5°)
                 \  │  /
    No-man's-land \ │ /  No-man's-land (16.9° wedge)
                   \│/
   ◀────────────────┼────────────────▶  Swipe Cone (±37.6°)
   Next (-x)       /│\       Prev (+x)
                  / │ \
```

- **Swipe threshold**: $\tau_{\text{swipe}}(s) = 1.35 - \frac{s - 0.1}{0.9}\cdot 0.95 \in [0.40, 1.35]$ palm units.
- **Wind-up turnaround re-anchoring**: Humans are predictable primates who instinctively cock their hand slightly *right* before swiping *left*. Tracking signed peak excursion $\Delta\hat{x}_{\text{peak}}$ and snapping the anchor to the turnaround peak whenever $|\Delta\hat{x}_{\text{peak}} - \Delta\hat{x}| > 0.14$ ensures your dramatic wind-up never steals distance from your actual swipe.
- **Bottom-edge guard**: Any downward volume step with $c_y \ge 0.85$ gets vetoed on sight, so dropping your tired arm back to your desk doesn't nuke your audio to 0%.

---

## 5. Circular Volume: Angular Accumulation & Why `acos` Is a Booby Trap

In [`_check_circular_volume()`](../src/hand_mpris/gestures.py#L597-L676), your pointing index fingertip traces a path $\gamma = \{\mathbf{p}_1, \mathbf{p}_2, \dots, \mathbf{p}_m\}$ over a rolling $0.90\text{ s}$ window.

### 5.1 Rejecting 1D Caffeinated Shaking
First, the trail's axis-aligned bounding box has to prove it's genuinely 2D (and not just your third espresso vibrating your hand sideways):

$$
\min(\text{span}_x, \text{span}_y) \ge 0.08\,S_{\text{palm}} \quad\wedge\quad \max(\text{span}_x, \text{span}_y) \ge 0.20\,S_{\text{palm}}
$$

Its midpoint $\mathbf{c}_{\text{dial}} = \left(\frac{x_{\min}+x_{\max}}{2}, \frac{y_{\min}+y_{\max}}{2}\right)$ becomes the floating origin of an invisible volume knob suspended right in mid-air.

### 5.2 Discrete Angular Accumulation via `atan2(cross, dot)`
Topologists, put down the pitchforks — we're not claiming a Fields Medal here! Yes, the vibe is shamelessly borrowed from the **winding number** $\frac{1}{2\pi}\oint_{\gamma} d\theta \in \mathbb{Z}$, which counts loops of a closed curve around a fixed point. In real life, your fingertip traces an **open trajectory** and the floating center $\mathbf{c}_{\text{dial}}$ **drifts dynamically** as the rolling window slides — so what Hand MPRIS actually computes is **discrete signed angular accumulation**, not a strict topological winding number:

$$
\Theta = \sum_{t} \Delta\theta_t
$$

For consecutive radial vectors $\mathbf{v}_1 = \mathbf{p}_{t-1} - \mathbf{c}_{\text{dial}}$ and $\mathbf{v}_2 = \mathbf{p}_t - \mathbf{c}_{\text{dial}}$, we pair the 2D **scalar cross product** (signed parallelogram area) with the **dot product**:

$$
\mathbf{v}_1 \times \mathbf{v}_2 = v_{1x}v_{2y} - v_{1y}v_{2x} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\sin(\Delta\theta_t)
$$

$$
\mathbf{v}_1 \cdot \mathbf{v}_2 = v_{1x}v_{2x} + v_{1y}v_{2y} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\cos(\Delta\theta_t)
$$

$$
\Delta\theta_t = \mathrm{atan2}\!\left(\mathbf{v}_1 \times \mathbf{v}_2,\;\; \mathbf{v}_1 \cdot \mathbf{v}_2\right) \in (-\pi, \pi]
$$

**Why numerical analysts break out in hives when they see `acos(dot / (r1 * r2))`:**

**1.** `acos` throws the **sign** of rotation straight in the trash — clockwise and counterclockwise become indistinguishable twins.

**2.** Look at the derivative of $\arccos(u)$ for small inter-frame angles ($\Delta\theta \to 0 \implies u = \cos\Delta\theta \to 1^-$):

$$
\left|\frac{d}{du}\arccos(u)\right| = \frac{1}{\sqrt{1 - u^2}} = \frac{1}{|\sin\Delta\theta|} \approx \frac{1}{|\Delta\theta|} \xrightarrow{\Delta\theta \to 0} \infty
$$

Its **condition number explodes to infinity** right where 30 FPS motion actually happens! Even better, one innocent IEEE-754 rounding hiccup like $u = 1.0000000000000002$ detonates Python with `ValueError: math domain error` at the worst possible moment.

**3.** Meanwhile, $\mathrm{atan2}(y, x)$ stays serene with gradient $\lVert \nabla\mathrm{atan2}\rVert_2 = 1/r$ everywhere outside the inner guard radius ($r_1, r_2 \ge 0.05\,S_{\text{palm}}$).

### 5.3 Glitch Rejection, Direction-Reversal Damping & Sensitivity Scaling
- Any single-frame teleport $|\Delta\theta_t| > 1.35\text{ rad}$ ($\approx 77^\circ$ in 33 ms) is dismissed as a tracking hallucination.
- Reversing spin direction immediately damps the accumulator ($\Theta \leftarrow 0.45\,\Theta$) so you can slam the brakes when you accidentally crank volume past comfortable human limits.
- Each volume step requires $\Delta\theta_{\text{step}}(s) = 4.70 - \frac{s - 0.1}{0.9}\cdot 3.45 \in [72^\circ, 270^\circ]$ of swept arc.
- Courtesy of Section 1.3's petty reflection determinant ($\det = -1$) teaming up with downward $+y$, physical clockwise spin accumulates **negative** $\Delta\theta_t$:
  - $\Theta \le -\Delta\theta_{\text{step}} \implies$ **Volume Up** (clockwise ↻)
  - $\Theta \ge +\Delta\theta_{\text{step}} \implies$ **Volume Down** (counterclockwise ↺)

---

## 6. Air-Mouse DSP: Time-Varying IIR Filters, Schmitt Triggers & Stolen $\Sigma\Delta$ DAC Math

### 6.1 The Pinch-Invariant Barycentric Anchor
Want a hilarious way to miss every "X" close button on the internet by 40 pixels? Track fingertip $p_8$ for a virtual cursor, then try to pinch-click — your index finger dives straight down to meet your thumb, yanking the cursor off the button at the exact millisecond you click. Classic rookie tragedy.

Instead, [`compute_cursor_anchor()`](../src/hand_mpris/mouse_gestures.py) nails the pointer to a **convex barycentric combination** of three bones that couldn't care less what your fingertips are doing:

$$
\mathbf{a}_t = 0.45\,p_5 + 0.35\,p_9 + 0.20\,p_0, \qquad (0.45 + 0.35 + 0.20 = 1)
$$

Because $p_5$ (index knuckle), $p_9$ (middle knuckle), and $p_0$ (wrist) form a nearly rigid planar triangle, your cursor sits dead-still on the target while your fingertips pinch cleanly underneath like stealth ninjas.

### 6.2 Velocity-Adaptive IIR Low-Pass Filter (Frozen-Coefficient Z-Domain Confessions!)
If smoothing gain $\alpha \in (0, 1)$ were **constant**, an exponential moving average $\hat{\mathbf{p}}_n = \alpha\,\mathbf{a}_n + (1 - \alpha)\,\hat{\mathbf{p}}_{n-1}$ would be a polite linear time-invariant (LTI) **first-order Infinite Impulse Response (IIR) low-pass filter** with Z-transform transfer function:

$$
H(z) = \frac{\hat{P}(z)}{A(z)} = \frac{\alpha}{1 - (1 - \alpha)z^{-1}}
$$

At sample rate $f_s = 30\text{ Hz}$, solving $|H(e^{j\omega_c})|^2 = \frac{1}{2}$ yields the exact $-3\text{ dB}$ cutoff frequency:

$$
f_c(\alpha) = \frac{f_s}{2\pi}\arccos\!\left(1 - \frac{\alpha^2}{2(1 - \alpha)}\right), \qquad \text{valid for } 0 < \alpha \le 2\sqrt{2} - 2 \approx 0.8284
$$

> **Subtle DSP trap (free `NaN` generator!):** Try plugging $\alpha > 2\sqrt{2} - 2 \approx 0.8284$ into that formula and $1 - \frac{\alpha^2}{2(1-\alpha)}$ plunges below $-1$, summoning `NaN` straight from the complex plane! Physically, the filter's gain $|H(e^{j\omega})|$ stays above $1/\sqrt{2}$ ($-3\text{ dB}$) all the way up to Nyquist ($f_s/2 = 15\text{ Hz}$), so an exact $-3\text{ dB}$ cutoff simply **does not exist below Nyquist**.

Of course, a fixed $\alpha$ forces a miserable choice between **triple-espresso cursor jitter** and **molasses-grade lag**. So [`MouseGestureTracker`](../src/hand_mpris/mouse_gestures.py) cheats by adapting $\alpha$ on every frame from instantaneous hand speed $v_t = \lVert \mathbf{a}_t - \hat{\mathbf{p}}_{t-1}\rVert_2$:

$$
\alpha_{\text{base}}(\sigma) = 0.85 - 0.71\,\sigma, \qquad \alpha(v_t) = \mathrm{clamp}\!\left(\alpha_{\text{base}}(\sigma) + \min(0.55,\; 9.0\,v_t),\;\; 0.10,\;\; 0.95\right)
$$

Full disclosure: because $\alpha(v_t)$ mutates on every frame, the live filter is **time-varying** (and nonlinear in $\mathbf{a}_t$), so $H(z)$ above is a **frozen-coefficient instantaneous snapshot** — the polite fiction DSP engineers use to keep their sanity when poles start sprinting around the unit circle. Freezing $\alpha$ at three speeds ($f_s = 30\text{ Hz}$) still tells the whole story:
- **Sniping a tiny close button** ($\sigma = 1.0, v_t \approx 0 \implies \alpha = 0.14$): $f_c \approx 0.72\text{ Hz}$ — **crushes 8–15 Hz hand tremor by $\sim 20\text{–}22.5\text{ dB}$**!
- **Casual hovering** ($\sigma = 0.55, v_t \approx 0 \implies \alpha = 0.46$): $f_c \approx 3.04\text{ Hz}$ — calm and civil.
- **Violent flick across dual monitors** ($v_t \ge 0.06 \implies \alpha \to 0.95 > 0.8284$): no $-3\text{ dB}$ cutoff below Nyquist at all (even $15\text{ Hz}$ loses $< 0.9\text{ dB}$!), and the pole $z = 1 - \alpha = 0.05$ hugs the origin — **virtually zero lag**.

### 6.3 Schmitt-Trigger Hysteresis & Dual-Hand X/Y Scroll
Pinch distances are palm-normalized: $r_{\text{left}} = \hat{d}(p_4, p_8)$ and $r_{\text{right}} = \hat{d}(p_4, p_{12})$. A single threshold would double-click like a haunted telegraph whenever your fingers hover near contact, so we trap indecisive fingertips inside an analog-electronics **Schmitt trigger** with a $38\%$ hysteresis moat plus 2-frame debouncing:

$$
\tau_{\text{engage}}(s_p) = 0.24 + \frac{s_p - 0.1}{0.9}\cdot 0.24 \in [0.24,\; 0.48], \qquad \tau_{\text{release}} = 1.38\,\tau_{\text{engage}}
$$

```text
  Pinch Ratio r
      │    released (0)
τ_rel ┼ ─ ─ ─ ─ ─ ─ ─ ─ ┐  ← must open past 1.38× to escape!
      │   HYSTERESIS    │
τ_eng ┼ ─ ─ ─ ─ ┐  MOAT │  ← must close below 1.00× to click!
      │         └───────┴── clicked / dragging (1)
```

And because one hand clearly wasn't theatrical enough, **Dual-Hand Scroll Mode** lets your configured primary hand (`Right` or `Left`) steer the pointer until you summon your **secondary hand** and close its Thumb + Index Schmitt trigger ($r_{\text{sec}} \le \tau_{\text{engage}}$). On that transition:
1. Any active primary drag cleanly fires `LEFT_UP` (so your browser window doesn't stay glued to the cursor forever).
2. The motion anchor resets ($\Delta = 0$ on the transition frame — zero teleportation).
3. Primary hand motion morphs into smooth 2D scroll notches:

$$
\Delta s_x = +(\hat{x}_t - \hat{x}_{t-1})\,g_{\text{scroll}}, \qquad \Delta s_y = -(\hat{y}_t - \hat{y}_{t-1})\,g_{\text{scroll}}
$$

### 6.4 Aspect-Ratio Isotropy & Affine Screen Mapping
**Relative Trackpad Mode**: Remember Section 2.2's $16\text{:}9$ funhouse mirror? Multiplying $\Delta y$ by $H/W$ restores **isotropic physical motion**, so tracing a physical circle in the air actually draws a circle instead of a squashed potato:

$$
\Delta x_{\text{px}} = \Delta\hat{x}\cdot G(s), \qquad \Delta y_{\text{px}} = \Delta\hat{y}\cdot G(s)\cdot\frac{H}{W}
$$

**Absolute Screen Map**: Affinely stretches the comfortable inner frame $[m, 1-m]^2$ ($m \in [0.05, 0.30]$) onto the 16-bit virtual desktop $[0, 65535]^2$ so you don't dislocate your shoulder trying to reach the taskbar:

$$
A_x = \mathrm{round}\!\left(65535\cdot\mathrm{clamp}\!\left(\frac{\hat{x} - m}{1 - 2m},\; 0,\; 1\right)\right)
$$

### 6.5 Stealing Hi-Fi Audio DAC Math for Your Mouse: 1st-Order $\Sigma\Delta$ Quantization
Our favorite piece of shameless overkill lives in [`mouse_controller.py`](../src/hand_mpris/mouse_controller.py). OS virtual mice (`evdev.UInput`, Win32 `SendInput`) only speak **integers** ($\mathbb{Z}$). Nudge your hand gently at $+0.4\text{ px/frame}$ and naive rounding gives you:

$$
\mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0 \dots \quad (\text{cursor attains Zen stillness forever})
$$

So `MouseInputController` steals a **1st-order error-feedback sigma-delta ($\Sigma\Delta$) quantizer** straight out of audiophile DACs and runs it on all four axes (`_rem_dx`, `_rem_dy`, `_rem_scroll_x`, `_rem_scroll_y`). Starting from $e_0 = 0$, every frame accumulates the pre-quantization sum $u_t$, rounds to an integer $n_t$, and stashes the post-quantization residual $e_t \in [-0.5, 0.5]$ for next time:

$$
u_t = e_{t-1} + \delta_t, \qquad n_t = \mathrm{round}(u_t), \qquad e_t = u_t - n_t
$$

Rearranging gives $n_t = \delta_t + e_{t-1} - e_t$. Hit both sides with the Z-transform (with $e_0 = 0$) to expose the exact **Noise Transfer Function (NTF)** acting on the residual $e_t$:

$$
N(z) = \Delta(z) + \underbrace{(z^{-1} - 1)}_{\text{NTF}(z)}\,E(z)
$$

Evaluate $\text{NTF}(z)$ at DC ($z = 1$, i.e., **cumulative pointer position**):

$$
\text{NTF}(1) = 1^{-1} - 1 = 0 \implies \left|\sum_{t=1}^{K} n_t - \sum_{t=1}^{K} \delta_t\right| = |e_0 - e_K| = |e_K| \le 0.5\text{ px FOREVER!}
$$

Quantization noise gets shunted away from DC and dumped up at Nyquist — yes, we literally deployed hi-fi audio noise-shaping math so you can scroll memes smoothly at $0.4$ pixels per frame.

---

## 7. Cheat Sheet for Fellow Math Nerds (and Pedantic Reviewers)

| Subsystem | Core Mathematical Machinery | Where It Lives |
| :--- | :--- | :--- |
| **Color & Bandwidth** | Orthogonal permutation $\mathbf{P}^2=\mathbf{I}_3$; BT.601 affine; USB 2.0 1-EP iso limit vs. $8\times8$ DCT-II | [`camera.py`](../src/hand_mpris/camera.py), [`tracker.py`](../src/hand_mpris/tracker.py) |
| **Mirroring & Chirality** | Improper orthogonal reflection $\mathbf{M}\in O(2)\setminus SO(2)$, $\det(\mathbf{M}) = -1$ | [`camera.py`](../src/hand_mpris/camera.py), [`tracker.py`](../src/hand_mpris/tracker.py) |
| **Scale Invariance** | Weak-perspective quotient $\hat{d} = \lVert p_a - p_b\rVert_2 / \lVert p_9 - p_0\rVert_2$ (approx. $1 / Z_0$ cancellation; aspect-ratio aware) | [`gestures.py`](../src/hand_mpris/gestures.py) |
| **Finger & 3D Depth** | Law-of-Cosines alibi + empirical 2 AM deadband + $z$-ratio $r_z = (z_5 - z_8)/S_{\text{palm}}$ vs. $\cos\beta$ collapse | [`gestures.py`](../src/hand_mpris/gestures.py) |
| **Debouncer & Cones** | Run-length streak filter ($p^N$ i.i.d. lower bound) + disjoint cones ($\pm 37.6^\circ$, $\pm 35.5^\circ$, $16.9^\circ$ gap) | [`gestures.py`](../src/hand_mpris/gestures.py) |
| **Circular Volume** | Discrete angular accumulation via well-conditioned $\mathrm{atan2}(\mathbf{v}_1 \times \mathbf{v}_2,\; \mathbf{v}_1 \cdot \mathbf{v}_2)$ | [`gestures.py`](../src/hand_mpris/gestures.py) |
| **Cursor Filter & Pinch** | Barycentric anchor; time-varying IIR (frozen-$\alpha$ $H(z)$, $-3\text{ dB}$ for $\alpha \le 0.828$); Schmitt trigger ($1.38\times$) | [`mouse_gestures.py`](../src/hand_mpris/mouse_gestures.py) |
| **Sub-Pixel / Scroll** | 1st-order $\Sigma\Delta$ quantizer with $\text{NTF}(z) = z^{-1} - 1$ (zero DC drift!) | [`mouse_controller.py`](../src/hand_mpris/mouse_controller.py) |

*All of that, just to pause Spotify from the couch. You're welcome.* 🛋️✨
