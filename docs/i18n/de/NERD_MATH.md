🌐 **Sprachen:** [English](../../NERD_MATH.md) · [Português (BR)](../pt-br/NERD_MATH.md) · [Español](../es/NERD_MATH.md) · **Deutsch** · [Français](../fr/NERD_MATH.md) · [日本語](../ja/NERD_MATH.md) · [中文](../zh/NERD_MATH.md) · [Русский](../ru/NERD_MATH.md)

# Die Nerd-Mathematik hinter Hand MPRIS

> *„Moment mal — ihr habt lineare Algebra, projektive Geometrie, Winkelintegration, zeitvariante IIR-Filter und Sigma-Delta-Modulatoren aus Audio-DACs in eine Python-App geschleift, nur damit ihr euer Handgelenk nicht 30 cm zur Leertaste bewegen müsst?“*
> — **Korrekt. Faulheit ist die Mutter allen Over-Engineerings, und wir bereuen absolut nichts.** ☕✋😈

Dies ist die schamlos nerdige, leicht entgleiste mathematische Autopsie von **Hand MPRIS**. Jede einzelne Gleichung unten läuft tatsächlich in Produktion — null dekoratives Lehrbuch-Cosplay, null gefälschte griechische Buchstaben zum Beeindrucken von Recruitern, und jede verdächtig spezifische Konstante führt schnurstracks in [`src/hand_mpris/`](../../../src/hand_mpris/).

---

## 0. Von Photonen zu Spotify: Die vollständige numerische Pipeline

Bevor ein faules Zucken deines Handgelenks einen Song überspringt, bei dem du so tust, als würdest du ihn nicht mögen, wird ein einzelner Webcam-Frame von sechs verschiedenen Disziplinen der angewandten Mathematik ausgeraubt:

```mermaid
flowchart LR
    Cam["1. Optik & Codierung\nYUYV 4:2:2 vs. 8×8-DCT-MJPEG\ncamera.py"] --> CV["2. Lineare Algebra\nBGR↔RGB-Permutation · O(2)-Spiegelung\ncamera.py · tracker.py"]
    CV --> MP["3. Projektive Vision\nBlazePalm + 21-Punkte-3D\nP³ → P² Schwache Perspektive"]
    MP --> Norm["4. Skaleninvariante Geometrie\nHandflächen-Quotient · Kosinussatz\ngestures.py"]
    Norm --> Topo["5. Kegel & Winkeltracking\nAushol-Anker · Winkelakkumulation\ngestures.py"]
    Norm --> DSP["6. DSP & Regelungstechnik\nZeitvarianter IIR-EMA · Schmitt-Trigger\nΣΔ-Quantisierer · mouse_*.py"]
```

Schnapp dir einen Espresso, und lass uns das Monster sezieren.

---

## 1. OpenCV: Frames als Tensoren, USB-Bandbreitenphysik & Spiegelungsdeterminanten

### 1.1 Dein Webcam-Feed ist nur ein riesiger 3D-Tensor (mit einem Kater aus den 1990ern)
Wenn `cv2.VideoCapture.read()` ([`camera.py`](../../../src/hand_mpris/camera.py)) einen Frame abgreift, drückt OpenCV Python einen zusammenhängenden NumPy-Tensor in die Hand:

$$
\mathbf{I} \in \{0, 1, \dots, 255\}^{H \times W \times 3}
$$

Jedes Pixel in Zeile $y \in [0, H-1]$ und Spalte $x \in [0, W-1]$ ist ein Vektor $\mathbf{p}_{y,x} \in \mathbb{R}^3$. Dank eines 30 Jahre alten Windows-3.1-Bitmap-Katers, der sich weigert, jemals auszunüchtern, speichert OpenCV Pixel stur rückwärts als $(B, G, R)^\top$, während MediaPipe im aktuellen Jahrtausend lebt und $(R, G, B)^\top$ verlangt.

Deshalb spielt [`tracker.py`](../../../src/hand_mpris/tracker.py) bei jedem einzelnen Frame mit `cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)` den Eheberater — und wendet die $3 \times 3$ **involutorische orthogonale Permutationsmatrix** an:

$$
\mathbf{P} = \begin{pmatrix} 0 & 0 & 1 \\ 0 & 1 & 0 \\ 1 & 0 & 0 \end{pmatrix}, \qquad \mathbf{P}^\top = \mathbf{P}^{-1} = \mathbf{P}, \qquad \mathbf{P}^2 = \mathbf{I}_3, \qquad \det(\mathbf{P}) = -1
$$

Ihre Eigenwerte sind $\{+1, +1, -1\}$: Grün bleibt selig unberührt (Eigenvektor $(0,1,0)^\top$), Graustufen-Diagonalen ist alles egal (Eigenvektor $(1,0,1)^\top$), und die Rot-Blau-Achse wird brutal umgedreht (Eigenvektor $(1,0,-1)^\top$). Zweimal BGR $\leftrightarrow$ RGB zu tauschen ist buchstäblich die Identitätsabbildung — was beruhigend ist, denn die Hälfte aller OpenCV-Bugs der Menschheitsgeschichte besteht darin, zu vergessen, ob man einmal oder zweimal getauscht hat, und alle in Schlümpfe zu verwandeln.

### 1.2 Warum `YUYV` deine HD-Webcam in eine Überwachungskamera von 1998 verwandelt
Hast du dich jemals gefragt, warum eine völlig ordentliche 720p-Webcam unter Linux plötzlich in eine seelenzerfressende 10-FPS-Diashow abstürzt, wenn man vergisst, `MJPEG` auszuhandeln? Nein, es liegt nicht daran, dass Python „langsam“ wäre. Es ist **Bandbreiten-Arithmetik**, die dir frech ins Gesicht lacht.

In [`camera.py`](../../../src/hand_mpris/camera.py) verhört Hand MPRIS Linux **V4L2** (`VIDIOC_ENUM_FMT`, `VIDIOC_ENUM_FRAMESIZES`, `VIDIOC_ENUM_FRAMEINTERVALS`) und Windows **DirectShow** (`CAP_DSHOW`) direkt, damit dein Treiber dir nicht klammheimlich **`YUYV`/`YUY2`** unterjubelt, während **`MJPEG`** direkt daneben sitzt:

**`YUYV` / `YUY2` (Unkomprimiertes 4:2:2)** stopft zwei benachbarte Pixel in 4 Bytes: $[Y_0,\; U,\; Y_1,\; V] \Rightarrow 16\text{ Bits/Pixel}$ ($2\text{ Bytes/Pixel}$). Der rohe Datenstrom, der über das Kabel gepeitscht werden muss, beträgt:

$$
B_{\text{YUYV}} = W \cdot H \cdot 2 \cdot f_{\text{fps}} \cdot 8 \text{ Bits/s}
$$

Setz $1280 \times 720$ bei $30\text{ FPS}$ ein:

$$
B_{\text{YUYV}} = 1280 \times 720 \times 2 \times 30 \times 8 = 442{,}368{,}000\text{ Bits/s} \approx 442.4\text{ Mbps}
$$

Jetzt wirf einen Blick auf die Decke eines **einzelnen High-Bandwidth-USB-2.0-isochronen Endpoints** — genau die Streaming-Spur, in der Standard-UVC-Webcams zur Miete wohnen müssen (nicht zu verwechseln mit jedem USB-2.0-Übertragungsmodus; Bulk-Transfers und Multi-Endpoint-Schedules spielen nach anderen Regeln). Ein einzelner High-Bandwidth-isochroner Endpoint verschickt maximal $3 \times 1024 = 3072\text{ Bytes}$ pro $125\;\mu\text{s}$-Microframe ($8000\text{ Microframes/s}$):

$$
B_{\text{USB 2.0 1-EP iso}} = 3072 \times 8000 \times 8 = 196.6\text{ Mbps} \quad (\approx 24.58\text{ MB/s})
$$

Ein einziger $1280\times720$-`YUYV`-Frame wiegt $1.843\text{ MB}$, sodass eine einzelne isochrone UVC-Leitung `YUYV` knallhart bei $\lfloor 24.576 / 1.843 \rfloor \approx 13\text{ FPS}$ abriegelt — was die Kamera-Firmware gnädigerweise auf **10 FPS** abrundet (und auf filmreife **5 FPS** bei 1080p!). Du könntest die App in handgeklöppeltem Assembler neu schreiben, und dieser isochrone USB-2.0-Endpoint würde trotzdem süffisant grinsen und dir 10 Bilder pro Sekunde hinwerfen.

**`MJPEG` (2D-Kompression per Diskreter Kosinustransformation)** zerhackt jeden Kanal in $8 \times 8$-Kacheln und projiziert sie auf die **orthonormale 2D-DCT-II-Kosinusbasis**:

$$
F(u, v) = \frac{1}{4}\,C(u)\,C(v)\sum_{x=0}^{7}\sum_{y=0}^{7} f(x, y)\cos\!\left[\frac{(2x+1)u\pi}{16}\right]\cos\!\left[\frac{(2y+1)v\pi}{16}\right]
$$

mit $C(0) = 1/\sqrt{2}$ und $C(k) = 1$ für $k \in \{1,\dots,7\}$. Die Quantisierung $\hat{F}(u,v) = \mathrm{round}(F(u,v)/Q(u,v))$ äschert hochfrequentes Sensorrauschen (und deine Poren-Details, gern geschehen) gnadenlos ein, während Handsilhouetten messerscharf bleiben — was eine **Kompression von 10:1 bis 15:1** ($\sim 30\text{–}45\text{ Mbps}$ bei 720p30) herausholt und butterweiche **30 FPS** wiederherstellt.

Sobald OpenCV `YUYV` oder `MJPEG` in YCbCr decodiert hat, schleppt es Helligkeit/Farbdifferenz über die **affine BT.601-Transformation** zurück nach RGB:

$$
\begin{pmatrix} R \\ G \\ B \end{pmatrix} = \begin{pmatrix} 1 & 0 & 1.402 \\ 1 & -0.344136 & -0.714136 \\ 1 & 1.772 & 0 \end{pmatrix} \begin{pmatrix} Y \\ C_b - 128 \\ C_r - 128 \end{pmatrix}
$$

### 1.3 Spiegelung, Gruppentheorie & das kleinlichste Minuszeichen der Codebasis
Wenn `mirror_video = True` gesetzt ist, spiegelt [`camera.py`](../../../src/hand_mpris/camera.py) das Bild horizontal mit `cv2.flip(frame, 1)`:

$$
\begin{pmatrix} x' \\ y' \\ 1 \end{pmatrix} = \underbrace{\begin{pmatrix} -1 & 0 & W - 1 \\ 0 & 1 & 0 \\ 0 & 0 & 1 \end{pmatrix}}_{\mathbf{T}_{\text{mirror}}} \begin{pmatrix} x \\ y \\ 1 \end{pmatrix}
$$

Starr auf die $2 \times 2$-Linear-Untermatrix $\mathbf{M} = \mathrm{diag}(-1, 1)$. Ihre Determinante ist:

$$
\det(\mathbf{M}) = -1 \implies \mathbf{M} \in O(2) \setminus SO(2)
$$

Es handelt sich um eine **orientierungsumkehrende Spiegelung** — das mathematische Äquivalent dazu, deinen linken Schuh an den rechten Fuß zu ziehen und so zu tun, als wäre nichts passiert. Jeder Fan der linearen Algebra weiß, was eine orientierungsumkehrende Abbildung mit einem 2D-Kreuzprodukt anstellt:

$$
(\mathbf{M}\mathbf{u}) \times (\mathbf{M}\mathbf{v}) = \det(\mathbf{M})\,(\mathbf{u} \times \mathbf{v}) = -(\mathbf{u} \times \mathbf{v})
$$

Dieses **eine kleinliche Minuszeichen** hat aktiv zwei separate Features gegängelt, bis wir es auf frischer Tat ertappten:
1. **Links- vs. Rechtshändigkeit** ([`tracker.py`](../../../src/hand_mpris/tracker.py)): MediaPipes `HandLandmarker` geht fest davon aus, dass du Selfie-Spiegel liebst ($\mathbf{M}$ angewendet). Schaltest du `mirror_video` aus, kippt die Chiralität — deshalb multipliziert `normalize_handedness()` die Chiralität mit $-1$ (tauscht `"Left"` $\leftrightarrow$ `"Right"`), damit dir die Zweihand-Air-Mouse nicht plötzlich einredet, du hättest vergessen, mit welcher Hand du schreibst.
2. **Drehvorzeichen der Kreis-Lautstärke** ([`gestures.py`](../../../src/hand_mpris/gestures.py)): Die Spiegelung verwandelt physischen Uhrzeigersinn in einen negativen Winkelverlauf im Bildraum — weshalb v0.3.0 kurzzeitig deinen imaginären Lautstärkeregler rückwärts gedreht hat, nur um das Leben spannend zu halten (mehr dazu in Abschnitt 5!).

### 1.4 Transluzente Overlays per Konvexkombination
Diese geschmackvollen halbtransparenten HUD-Badges und der Countdown-Ring des Foto-Modus in [`overlay.py`](../../../src/hand_mpris/ui/overlay.py) nutzen `cv2.addWeighted`, was nichts weiter ist als eine schicke Konvexkombination, damit eine schwebende Lavendel-Pille über deinem Gesicht selbstgefällig modern aussieht:

$$
\mathbf{I}_{\text{out}} = \alpha\,\mathbf{I}_{\text{overlay}} + (1 - \alpha)\,\mathbf{I}_{\text{canvas}}, \qquad \alpha \in [0, 1]
$$

---

## 2. Projektive Geometrie ($\mathbb{P}^3 \to \mathbb{P}^2$) & das Handflächen-Alibi

### 2.1 Wie MediaPipe deine 3D-Hand auf einen 2D-Sensor plattdrückt
Deine Webcam gehorcht der klassischen **Lochkamera-Projektion** $\mathbb{P}^3 \to \mathbb{P}^2$. Ein 3D-Gelenk $\mathbf{X}_i = (X_i, Y_i, Z_i)^\top$ in Kamerakoordinaten wird durch die intrinsische Matrix $\mathbf{K}$ auf Pixel $(u_i, v_i)$ gequetscht:

$$
\tilde{\mathbf{u}}_i = \begin{pmatrix} f_x & 0 & c_x \\ 0 & f_y & c_y \\ 0 & 0 & 1 \end{pmatrix} \begin{pmatrix} X_i \\ Y_i \\ Z_i \end{pmatrix} \implies u_i = f_x \frac{X_i}{Z_i} + c_x, \quad v_i = f_y \frac{Y_i}{Z_i} + c_y
$$

MediaPipes neuronales Netz (BlazePalm-ROI-Detektor + 21-Keypoint-3D-Regressions-CNN) liefert normalisierte Koordinaten für bis zu 2 Hände zurück:

$$
p_i = (x_i, y_i, z_i), \qquad x_i = \frac{u_i}{W} \in [0, 1], \quad y_i = \frac{v_i}{H} \in [0, 1] \text{ (zeigt NACH UNTEN, weil Grafikingenieure kartesische Vernunft hassen)}, \quad z_i \text{ relativ zum Handgelenk } (z_0 \approx 0)
$$

```text
          8   12  16  20      ← Fingerspitzen (Zeige-, Mittel-, Ring-, Kleinfinger)
          |   |   |   |
          7   11  15  19      ← DIP-Gelenke
          |   |   |   |
      4   6   10  14  18      ← PIP-Gelenke (4 = Daumenspitze)
       \  |   |   |   |
        3 5---9---13--17      ← MCP-Knöchel (starre Handflächen-Brücke!)
         \ \  |  /   /
          2 \ | /   /
           1 \|/   /
              0               ← Handgelenk-Ursprung
```

### 2.2 Kameraabstand $Z_0$ näherungsweise wegkürzen (bevor ein Geometer die Tür eintritt)
Angenommen, deine Hand schwebt in mittlerer Tiefe $Z_0$ vor der Webcam und ihre Dicke erfüllt $\Delta Z \ll Z_0$ (**schwache Perspektive / skalierte Orthografie**). Im Pixelraum (bei annähernd quadratischen Pixeln $f_x \approx f_y = f$) schrumpft der projizierte 2D-Abstand zwischen zwei Landmarks bis auf einen Perspektivfehler umgekehrt proportional zur Tiefe:

$$
\lVert \mathbf{u}_a - \mathbf{u}_b\rVert_2 = \frac{f}{Z_0}\,\lVert \mathbf{X}_a - \mathbf{X}_b\rVert_{2,xy} + \mathcal{O}\!\left(\frac{\Delta Z}{Z_0^2}\right)
$$

Würden wir Gesten über rohe Pixel-Schwellenwerte auslösen, würde ein Vorbeugen für einen Snack jede Distanz verdoppeln und die App in Panik versetzen wie ein verfluchtes Theremin. Stattdessen vermisst [`compute_palm_metrics()`](../../../src/hand_mpris/gestures.py) deine Hand mit **ihrem eigenen Skelett als Lineal**:

**1. Starrer Handflächen-Schwerpunkt** (immun gegen das Krümmen der Finger):

$$
\mathbf{c}_{\text{palm}} = \frac{1}{5} \sum_{i \in \{0, 5, 9, 13, 17\}} (x_i, y_i)
$$

**2. Handflächen-Referenzlineal** ($L_2$-Norm vom Handgelenk $p_0$ zum Mittelfinger-MCP $p_9$ in normalisierten Koordinaten):

$$
S_{\text{palm}} = \max\!\left(\lVert p_9 - p_0\rVert_2,\; 10^{-4}\right)
$$

**3. Quotienten-Normalisierung unter schwacher Perspektive** (hier lebt jeder einzelne Gesten-Schwellenwert in Hand MPRIS!):

$$
\hat{d}(a, b) = \frac{\lVert p_a - p_b \rVert_2}{S_{\text{palm}}} \approx \frac{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}} = \frac{\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}}
$$

Bevor nun ein wütender projektiver Geometer kreideschwingend die Tür eintritt, legen wir zwei ehrliche Geständnisse ab:
- **Näherung der schwachen Perspektive**: Das Wegkürzen der Tiefe ($1/Z_0$) ist **approximativ**, kein göttliches Naturgesetz — drück deine Hand 8 cm vor eine Weitwinkellinse oder kippe sie dramatisch in $Z$, und perspektivische Verkürzung klatscht dir einen Restfehler der Ordnung $\mathcal{O}(\Delta Z / Z_0)$ ins Gesicht.
- **Seitenverhältnis-Zerrspiegel**: Da MediaPipe $x_i = u_i / W$ und $y_i = v_i / H$ getrennt dividiert, streckt ein nicht-quadratisches $16\text{:}9$-Bild das normalisierte $y$ still und heimlich um den Faktor $W/H$ gegenüber $x$ (quadratische Pixel $f_x \approx f_y$ vorausgesetzt). Folglich kürzt sich $f$ nur bei quadratischen Frames oder entlang übereinstimmender Achsen sauber zu reinem euklidischem $\lVert \Delta\mathbf{X}_{ab}\rVert_{2,xy} / \lVert \Delta\mathbf{X}_{90}\rVert_{2,xy}$ heraus — drehst du deine Hand von vertikal nach horizontal, schleicht sich eine leichte Seitenverhältnis-Verzerrung ein. Wo echte physische 2D-Isotropie *wirklich* zählt (relative Air-Mouse-Bewegung), multipliziert Abschnitt 6.4 $\Delta y$ ausdrücklich mit $H/W$, um die Realität wieder geradezubiegen.

---

## 3. Finger-Kinematik: Kosinussatz, Magische Zahlen von 2 Uhr nachts & 3D-Rettung

### 3.1 Warum Distanzverhältnisse rohe Gelenkwinkel schlagen (und wo die Mathe endet & Voodoo beginnt)
Betrachte das Dreieck aus Handgelenk ($p_0$), PIP-Gelenk ($p_{\text{pip}}$) und Fingerspitze ($p_{\text{tip}}$), mit dem inneren Beugewinkel $\phi$ am PIP-Gelenk und der Fingersegmentlänge $\ell = \lVert p_{\text{tip}} - p_{\text{pip}}\rVert_2$. Nach dem **Kosinussatz** gilt:

$$
d_{\text{tip}}^2 = d_{\text{pip}}^2 + \ell^2 - 2\,d_{\text{pip}}\,\ell\cos\phi
$$

- **Gestreckter Finger** ($\phi \to \pi \implies \cos\phi \to -1$): $d_{\text{tip}} \to d_{\text{pip}} + \ell$, wodurch $d_{\text{tip}} / d_{\text{pip}}$ bequem über $1$ gedrückt wird.
- **Gekrümmter Finger** ($\phi \lesssim \pi/2 \implies \cos\phi > 0$): $d_{\text{tip}}$ zieht sich Richtung oder innerhalb von $d_{\text{pip}}$ zurück und zieht $d_{\text{tip}} / d_{\text{pip}}$ Richtung (oder unter) $1$.

Jetzt kommt der brutal ehrliche Teil: Der Kosinussatz liefert uns das **monotone geometrische Alibi** dafür, warum dieses Verhältnis offene von gekrümmten Fingern trennt — er beweist **nicht** auf magische Weise auch nur eine der exakten Grenzwerte unten! Die konkreten Schwellenwerte (`1.12`, `1.02`, `0.45`, `0.35`, `1.15`) in [`classify_hand_pose()`](../../../src/hand_mpris/gestures.py) sind **reine empirische Heuristiken**, geschmiedet im uralten wissenschaftlichen Schmelztiegel des um-2-Uhr-nachts-unbeholfen-vor-einer-Webcam-Herumwedelns, bis sie aufhörte zu lügen. Zusammen bilden sie einen **ternären Klassifikator mit einem `"mid"`-Fegefeuer**, damit halb gebeugte Übergangsframes nicht wie ein Stroboskop zwischen Zuständen flackern:

$$
\text{state}(k) = \begin{cases} \text{extended} & \text{if } d_{\text{tip}} > 1.12\,d_{\text{pip}} \;\wedge\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) > 0.45 \\[4pt] \text{curled} & \text{if } d_{\text{tip}} < 1.02\,d_{\text{pip}} \;\vee\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) < 0.35 \;\vee\; d_{\text{tip}} < 1.15\,d_{\text{mcp}} \\[4pt] \text{mid} & \text{otherwise} \end{cases}
$$

Aus $E = \#\{\text{extended}\}$ und $C = \#\{\text{curled}\}$ über die 4 Finger (Zeige-, Mittel-, Ring-, Kleinfinger):
`OPEN` ($E \ge 3, C = 0$) · `CLOSED` ($C \ge 3, E = 0$) · `ONE_FINGER` ($E = 1, C = 3$) · `TWO_FINGERS` ($E = 2, C = 2$).

### 3.2 Zeigende Finger vor der Perspektiv-Implosion retten
Angenommen, du bist mutig genug, **kreisförmige Zeigefinger-Lautstärke** UND **1-Finger-Sprachassistent** gleichzeitig einzuschalten. Beide nutzen genau einen einsamen Zeigefinger — der eine zeigt **kerzengerade nach oben** (Sprache), der andere zeigt **direkt auf das Objektiv**, als würdest du deinen Laptop eines Verbrechens bezichtigen (Lautstärkeregler).

Neige einen Zeigefinger der Länge $L$ um den Höhenwinkel $\beta \in [0, \pi/2]$ aus der Bildebene heraus Richtung Kamera:

$$
\lVert p_8 - p_5\rVert_{2,xy} = L\cos\beta, \qquad z_5 - z_8 = L\sin\beta
$$

Zeigst du frontal auf den Bildschirm ($\beta \to \pi/2$), gilt $\cos\beta \to 0$: Deine 2D-Fingerlänge erleidet eine **totale Perspektiv-Implosion**, und jeder reine 2D-Detektor wird feierlich schwören, du würdest eine Faust ballen. Gleichzeitig geht $\sin\beta \to 1$ und zündet das 3D-Tiefenvorsprung-Verhältnis wie eine Leuchtpistole:

$$
r_z = \frac{z_5 - z_8}{S_{\text{palm}}} > 0.25 \qquad \text{oder} \qquad \left(\text{extended} \;\wedge\; r_{\text{up}} = \frac{y_5 - y_8}{S_{\text{palm}}} < 0.45\right)
$$

So unterscheidet Hand MPRIS mühelos zwischen *„Ich drehe am Bildschirm an einem unsichtbaren Lautstärkeknopf“* und *„Ich hebe feierlich einen Finger, um The Killers einzufordern“*.

---

## 4. Run-Length-Streak-Entprellung, Richtungskegel & Aushol-Physik

### 4.1 Halluzinationen mit einem Run-Length-Streak-Filter killen
Angenommen, ein zuckender Webcam-Frame hat eine Wahrscheinlichkeit von $p = 0.05$ (5 %), deine Handpose kurzzeitig falsch zu klassifizieren. Bei 30 FPS würdest du ohne Entprellung **1,5 Phantom-Pausen pro Sekunde** kassieren — was Spotify im Grunde in einen unfreiwilligen Dubstep-Remix verwandelt.

[`config.py`](../../../src/hand_mpris/config.py) zwingt den Klassifikator, dieselbe Pose für $N$ aufeinanderfolgende Frames zu beschwören, bevor irgendetwas passiert:

$$
N(r) = \mathrm{clamp}\!\left(\mathrm{round}\!\left(6 - \frac{r - 0.1}{0.9}\cdot 4\right),\; 2,\; 6\right)
$$

In einem magischen Lehrbuch-Universum, in dem Frame-Fehler **unabhängig und identisch verteilt (i.i.d.)** sind, drückt die Standard-Reaktionsfreudigkeit ($N = 4$ Frames $\approx 133\text{ ms}$) Fehlserien auf $p^N$ hinunter:

$$
P_{\text{i.i.d.}}(\text{false streak}) = (0.05)^4 = 6.25 \times 10^{-6}
$$

Auf dem Papier macht das aus **1,5 Fehlauslösungen/Sekunde** ungefähr **1 alle 1,5 Stunden**. **Realitätscheck:** Echte Webcam- und MediaPipe-Halluzinationen sind *nicht* höflich unabhängig — sie sind **zeitlich korreliert** und reisen in Rudeln wie Waschbären (Bewegungsunschärfe, billiges Auto-Belichtungsflackern, Teilverdeckung oder eine unbeholfene Halbpose, die 3–5 Frames lang herumlungert). Weil $P(\text{error}_t \mid \text{error}_{t-1}) \gg p$ gilt, liegen reale Fehlerraten im Feld höher als $p^N$; betrachte $p^N$ als optimistische untere Schranke, nicht als eidesstattliche Versicherung vor Gericht. Trotzdem verdampft eine 4-Frame-Serie isolierte 1–2-Frame-Glitches und fühlt sich für menschliche Reflexe augenblicklich an.

### 4.2 Akzeptanzkegel & das $16.9^\circ$-Diagonal-Niemandsland
Relativ zu einem Offenhand-Anker $\mathbf{a} = (a_x, a_y)$ beträgt die normalisierte Verschiebung $(\Delta\hat{x}, \Delta\hat{y}) = (\mathbf{c}_{\text{palm}} - \mathbf{a}) / S_{\text{palm}}$. Wischgesten und vertikale Lautstärke sind in zwei **strikt disjunkte Kegel** in $\mathbb{R}^2$ eingezäunt:

$$
\mathcal{C}_{\text{swipe}} = \left\{|\Delta\hat{x}| > 1.3\,|\Delta\hat{y}|\right\} \;\;(\theta \in [-37.6^\circ, +37.6^\circ])
$$

$$
\mathcal{C}_{\text{volume}} = \left\{|\Delta\hat{y}| > 1.4\,|\Delta\hat{x}|\right\} \;\;(\theta \in [54.5^\circ, 125.5^\circ])
$$

Zwischen $37.6^\circ$ und $54.5^\circ$ liegt eine **$16.9^\circ$-diagonale Pufferzone**, in der schlampiges, unentschlossenes Nudelarm-Gewedel zum Sterben hingeht — damit du nie aus Versehen deinen Lieblingstrack überspringst, während du ihn eigentlich lauter drehen wolltest!

```text
                +y (NACH UNTEN im Bild)
                    ▲  Lautstärke-Kegel (±35.5°)
                 \  │  /
     Niemandsland \ │ /  Niemandsland (16.9°-Keil)
                   \│/
   ◀────────────────┼────────────────▶  Wisch-Kegel (±37.6°)
   Weiter (-x)     /│\     Zurück (+x)
                  / │ \
```

- **Wisch-Schwellenwert**: $\tau_{\text{swipe}}(s) = 1.35 - \frac{s - 0.1}{0.9}\cdot 0.95 \in [0.40, 1.35]$ Handflächeneinheiten.
- **Umkehr-Neuverankerung beim Ausholen**: Menschen sind vorhersehbare Primaten, die ihre Hand instinktiv erst kurz nach *rechts* ausholen lassen, bevor sie nach *links* wischen. Indem wir die vorzeichenbehaftete Spitzenauslenkung $\Delta\hat{x}_{\text{peak}}$ verfolgen und den Anker auf den Umkehrpunkt einrasten, sobald $|\Delta\hat{x}_{\text{peak}} - \Delta\hat{x}| > 0.14$ gilt, stiehlt dein dramatisches Ausholen deinem eigentlichen Wisch niemals Strecke.
- **Unterkanten-Schutz**: Jeder Lautstärkeschritt nach unten bei $c_y \ge 0.85$ wird auf der Stelle kassiert, damit das müde Absenken deines Arms auf den Schreibtisch dein Audio nicht auf 0 % pulverisiert.

---

## 5. Kreis-Lautstärke: Winkelakkumulation & warum `acos` eine Sprengfalle ist

In [`_check_circular_volume()`](../../../src/hand_mpris/gestures.py#L597-L676) zeichnet deine zeigende Zeigefingerspitze über ein gleitendes Zeitfenster von $0.90\text{ s}$ einen Pfad $\gamma = \{\mathbf{p}_1, \mathbf{p}_2, \dots, \mathbf{p}_m\}$.

### 5.1 Koffeindurchtränktes 1D-Zittern aussortieren
Zuerst muss die achsenparallele Bounding-Box der Spur beweisen, dass sie wirklich 2D ist (und nicht bloß dein dritter Espresso, der deine Hand seitwärts vibrieren lässt):

$$
\min(\text{span}_x, \text{span}_y) \ge 0.08\,S_{\text{palm}} \quad\wedge\quad \max(\text{span}_x, \text{span}_y) \ge 0.20\,S_{\text{palm}}
$$

Ihr Mittelpunkt $\mathbf{c}_{\text{dial}} = \left(\frac{x_{\min}+x_{\max}}{2}, \frac{y_{\min}+y_{\max}}{2}\right)$ wird zum schwebenden Ursprung eines unsichtbaren Lautstärkereglers mitten in der Luft.

### 5.2 Diskrete Winkelakkumulation per `atan2(cross, dot)`
Topologen, legt die Mistgabeln wieder weg — wir beanspruchen hier keine Fields-Medaille! Ja, das Lebensgefühl ist schamlos von der **Umlaufzahl** $\frac{1}{2\pi}\oint_{\gamma} d\theta \in \mathbb{Z}$ geborgt, die Schleifen einer geschlossenen Kurve um einen festen Punkt zählt. Im echten Leben beschreibt deine Fingerspitze eine **offene Trajektorie**, und der schwebende Mittelpunkt $\mathbf{c}_{\text{dial}}$ **wandert dynamisch mit**, während das Zeitfenster weitergleitet — was Hand MPRIS also tatsächlich berechnet, ist **diskrete vorzeichenbehaftete Winkelakkumulation**, keine streng topologische Umlaufzahl:

$$
\Theta = \sum_{t} \Delta\theta_t
$$

Für aufeinanderfolgende Radialvektoren $\mathbf{v}_1 = \mathbf{p}_{t-1} - \mathbf{c}_{\text{dial}}$ und $\mathbf{v}_2 = \mathbf{p}_t - \mathbf{c}_{\text{dial}}$ paaren wir das 2D-**Skalar-Kreuzprodukt** (vorzeichenbehaftete Parallelogrammfläche) mit dem **Skalarprodukt**:

$$
\mathbf{v}_1 \times \mathbf{v}_2 = v_{1x}v_{2y} - v_{1y}v_{2x} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\sin(\Delta\theta_t)
$$

$$
\mathbf{v}_1 \cdot \mathbf{v}_2 = v_{1x}v_{2x} + v_{1y}v_{2y} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\cos(\Delta\theta_t)
$$

$$
\Delta\theta_t = \mathrm{atan2}\!\left(\mathbf{v}_1 \times \mathbf{v}_2,\;\; \mathbf{v}_1 \cdot \mathbf{v}_2\right) \in (-\pi, \pi]
$$

**Warum Numeriker Ausschlag bekommen, wenn sie `acos(dot / (r1 * r2))` sehen:**

**1.** `acos` wirft das **Vorzeichen** der Drehung direkt in den Müll — Uhrzeigersinn und Gegenuhrzeigersinn werden ununterscheidbare Zwillinge.

**2.** Schau dir die Ableitung von $\arccos(u)$ für kleine Winkel zwischen zwei Frames an ($\Delta\theta \to 0 \implies u = \cos\Delta\theta \to 1^-$):

$$
\left|\frac{d}{du}\arccos(u)\right| = \frac{1}{\sqrt{1 - u^2}} = \frac{1}{|\sin\Delta\theta|} \approx \frac{1}{|\Delta\theta|} \xrightarrow{\Delta\theta \to 0} \infty
$$

Ihre **Konditionszahl explodiert gegen unendlich** — genau dort, wo 30-FPS-Bewegung tatsächlich stattfindet! Noch besser: Ein einziger unschuldiger IEEE-754-Rundungsschluckauf wie $u = 1.0000000000000002$ sprengt Python im ungünstigsten Moment mit `ValueError: math domain error` in die Luft.

**3.** Währenddessen bleibt $\mathrm{atan2}(y, x)$ tiefenentspannt mit Gradient $\lVert \nabla\mathrm{atan2}\rVert_2 = 1/r$ überall außerhalb des inneren Schutzradius ($r_1, r_2 \ge 0.05\,S_{\text{palm}}$).

### 5.3 Glitch-Unterdrückung, Richtungsumkehr-Dämpfung & Empfindlichkeitsskalierung
- Jeder Einzel-Frame-Teleport $|\Delta\theta_t| > 1.35\text{ rad}$ ($\approx 77^\circ$ in 33 ms) wird als Tracking-Halluzination abgewiesen.
- Eine Umkehr der Drehrichtung dämpft den Akkumulator sofort ($\Theta \leftarrow 0.45\,\Theta$), damit du voll in die Eisen gehen kannst, wenn du die Lautstärke versehentlich über menschenwürdige Grenzen gedreht hast.
- Jeder Lautstärkeschritt erfordert $\Delta\theta_{\text{step}}(s) = 4.70 - \frac{s - 0.1}{0.9}\cdot 3.45 \in [72^\circ, 270^\circ]$ überstrichenen Bogen.
- Dank der kleinlichen Spiegelungsdeterminante aus Abschnitt 1.3 ($\det = -1$) im Schulterschluss mit nach unten zeigendem $+y$ sammelt physisches Drehen im Uhrzeigersinn **negative** $\Delta\theta_t$ an:
  - $\Theta \le -\Delta\theta_{\text{step}} \implies$ **Lauter** (Uhrzeigersinn ↻)
  - $\Theta \ge +\Delta\theta_{\text{step}} \implies$ **Leiser** (Gegenuhrzeigersinn ↺)

---

## 6. Air-Mouse-DSP: Zeitvariante IIR-Filter, Schmitt-Trigger & geklaute $\Sigma\Delta$-DAC-Mathe

### 6.1 Der pinch-invariante baryzentrische Anker
Willst du eine urkomische Methode, um jeden „X“-Schließen-Button im Internet um 40 Pixel zu verfehlen? Tracke die Fingerspitze $p_8$ als virtuellen Mauszeiger und versuche dann, per Pinch zu klicken — dein Zeigefinger taucht schnurstracks nach unten zum Daumen ab und reißt den Cursor in exakt der Millisekunde vom Button, in der du klickst. Klassische Anfängertragödie.

Stattdessen nagelt [`compute_cursor_anchor()`](../../../src/hand_mpris/mouse_gestures.py) den Zeiger auf eine **konvexe baryzentrische Kombination** dreier Knochen fest, denen völlig schnuppe ist, was deine Fingerspitzen gerade veranstalten:

$$
\mathbf{a}_t = 0.45\,p_5 + 0.35\,p_9 + 0.20\,p_0, \qquad (0.45 + 0.35 + 0.20 = 1)
$$

Da $p_5$ (Zeigefingerknöchel), $p_9$ (Mittelfingerknöchel) und $p_0$ (Handgelenk) ein nahezu starres ebenes Dreieck bilden, bleibt dein Mauszeiger totenstill auf dem Ziel sitzen, während deine Fingerspitzen unten drunter sauber wie Schatten-Ninjas pinchen.

### 6.2 Geschwindigkeitsadaptives IIR-Tiefpassfilter (Z-Bereich-Geständnisse mit eingefrorenen Koeffizienten!)
Wäre der Glättungsfaktor $\alpha \in (0, 1)$ **konstant**, so wäre ein exponentieller gleitender Durchschnitt $\hat{\mathbf{p}}_n = \alpha\,\mathbf{a}_n + (1 - \alpha)\,\hat{\mathbf{p}}_{n-1}$ ein artiges lineares zeitinvariantes (LTI) **Infinite-Impulse-Response-(IIR-)Tiefpassfilter erster Ordnung** mit der Z-Übertragungsfunktion:

$$
H(z) = \frac{\hat{P}(z)}{A(z)} = \frac{\alpha}{1 - (1 - \alpha)z^{-1}}
$$

Bei einer Abtastrate von $f_s = 30\text{ Hz}$ liefert das Lösen von $|H(e^{j\omega_c})|^2 = \frac{1}{2}$ die exakte $-3\text{ dB}$-Grenzfrequenz:

$$
f_c(\alpha) = \frac{f_s}{2\pi}\arccos\!\left(1 - \frac{\alpha^2}{2(1 - \alpha)}\right), \qquad \text{gültig für } 0 < \alpha \le 2\sqrt{2} - 2 \approx 0.8284
$$

> **Subtile DSP-Falle (Gratis-`NaN`-Generator!):** Versuch mal, $\alpha > 2\sqrt{2} - 2 \approx 0.8284$ in diese Formel zu stopfen — dann stürzt $1 - \frac{\alpha^2}{2(1-\alpha)}$ unter $-1$ ab und beschwört `NaN` direkt aus der komplexen Zahlenebene! Physikalisch bleibt die Filterverstärkung $|H(e^{j\omega})|$ bis hinauf zur Nyquist-Frequenz ($f_s/2 = 15\text{ Hz}$) oberhalb von $1/\sqrt{2}$ ($-3\text{ dB}$), sodass unterhalb von Nyquist schlicht **keine exakte $-3\text{ dB}$-Grenzfrequenz existiert**.

Natürlich zwingt ein festes $\alpha$ dich zur elenden Wahl zwischen **Dreifach-Espresso-Cursor-Zittern** und **Melasse-Lag**. Deshalb schummelt [`MouseGestureTracker`](../../../src/hand_mpris/mouse_gestures.py), indem es $\alpha$ in jedem Frame an die momentane Handgeschwindigkeit $v_t = \lVert \mathbf{a}_t - \hat{\mathbf{p}}_{t-1}\rVert_2$ anpasst:

$$
\alpha_{\text{base}}(\sigma) = 0.85 - 0.71\,\sigma, \qquad \alpha(v_t) = \mathrm{clamp}\!\left(\alpha_{\text{base}}(\sigma) + \min(0.55,\; 9.0\,v_t),\;\; 0.10,\;\; 0.95\right)
$$

Volle Offenlegung: Da $\alpha(v_t)$ in jedem Frame mutiert, ist das laufende Filter **zeitvariant** (und nichtlinear in $\mathbf{a}_t$). Das obige $H(z)$ ist also eine **Momentaufnahme mit eingefrorenen Koeffizienten** — die höfliche Fiktion, zu der DSP-Ingenieure greifen, um ihren Verstand zu behalten, wenn Pole anfangen, über den Einheitskreis zu sprinten. Wenn wir $\alpha$ bei drei Geschwindigkeiten einfrieren ($f_s = 30\text{ Hz}$), erzählt das trotzdem die ganze Geschichte:
- **Scharfschützen-Zielen auf ein winziges Schließen-X** ($\sigma = 1.0, v_t \approx 0 \implies \alpha = 0.14$): $f_c \approx 0.72\text{ Hz}$ — **stampft 8–15-Hz-Handzittern um $\sim 20\text{–}22.5\text{ dB}$ in Grund und Boden**!
- **Entspanntes Schweben** ($\sigma = 0.55, v_t \approx 0 \implies \alpha = 0.46$): $f_c \approx 3.04\text{ Hz}$ — ruhig und zivilisiert.
- **Brutaler Schwung über zwei Monitore** ($v_t \ge 0.06 \implies \alpha \to 0.95 > 0.8284$): gar keine $-3\text{ dB}$-Grenzfrequenz unterhalb von Nyquist (selbst $15\text{ Hz}$ verlieren $< 0.9\text{ dB}$!), und der Pol $z = 1 - \alpha = 0.05$ schmiegt sich an den Ursprung — **praktisch null Verzögerung**.

### 6.3 Schmitt-Trigger-Hysterese & Zweihand-X/Y-Scrollen
Pinch-Abstände sind auf die Handfläche normiert: $r_{\text{left}} = \hat{d}(p_4, p_8)$ und $r_{\text{right}} = \hat{d}(p_4, p_{12})$. Ein einzelner Schwellenwert würde wie ein verhexter Telegraf doppelklicken, sobald deine Finger kurz vor der Berührung schweben — deshalb sperren wir unentschlossene Fingerspitzen in einen **Schmitt-Trigger** aus der Analogelektronik mit einem $38\%$-Hystereseburggraben plus 2-Frame-Entprellung ein:

$$
\tau_{\text{engage}}(s_p) = 0.24 + \frac{s_p - 0.1}{0.9}\cdot 0.24 \in [0.24,\; 0.48], \qquad \tau_{\text{release}} = 1.38\,\tau_{\text{engage}}
$$

```text
  Pinch-Verhältnis r
      │    losgelassen (0)
τ_rel ┼ ─ ─ ─ ─ ─ ─ ─ ─ ┐  ← muss über 1.38× öffnen, um zu entkommen!
      │    HYSTERESE-   │
τ_eng ┼ ─ ─ ─ ─ ┐GRABEN │  ← muss unter 1.00× schließen, um zu klicken!
      │         └───────┴── geklickt / ziehend (1)
```

Und weil eine Hand offensichtlich noch nicht theatralisch genug war, lässt der **Zweihand-Scroll-Modus** deine konfigurierte Haupthand (`Right` oder `Left`) den Zeiger steuern, bis du deine **Zweithand** herbeirufst und deren Daumen+Zeigefinger-Schmitt-Trigger schließt ($r_{\text{sec}} \le \tau_{\text{engage}}$). Bei diesem Übergang passiert Folgendes:
1. Jedes aktive Ziehen der Haupthand feuert sauber `LEFT_UP` (damit dein Browserfenster nicht auf ewig am Cursor kleben bleibt).
2. Der Bewegungsanker wird zurückgesetzt ($\Delta = 0$ im Übergangsframe — null Teleportation).
3. Die Bewegung der Haupthand verwandelt sich in geschmeidige 2D-Scroll-Rasterungen:

$$
\Delta s_x = +(\hat{x}_t - \hat{x}_{t-1})\,g_{\text{scroll}}, \qquad \Delta s_y = -(\hat{y}_t - \hat{y}_{t-1})\,g_{\text{scroll}}
$$

### 6.4 Seitenverhältnis-Isotropie & affine Bildschirmabbildung
**Relativer Trackpad-Modus**: Erinnerst du dich an den $16\text{:}9$-Zerrspiegel aus Abschnitt 2.2? Das Multiplizieren von $\Delta y$ mit $H/W$ stellt **isotrope physische Bewegung** wieder her, sodass das Zeichnen eines echten Kreises in der Luft tatsächlich einen Kreis ergibt statt einer zerquetschten Kartoffel:

$$
\Delta x_{\text{px}} = \Delta\hat{x}\cdot G(s), \qquad \Delta y_{\text{px}} = \Delta\hat{y}\cdot G(s)\cdot\frac{H}{W}
$$

**Absolute Bildschirmabbildung**: Streckt den bequemen inneren Rahmen $[m, 1-m]^2$ ($m \in [0.05, 0.30]$) affin auf den 16-Bit-virtuellen Desktop $[0, 65535]^2$, damit du dir beim Griff nach der Taskleiste nicht die Schulter auskugelst:

$$
A_x = \mathrm{round}\!\left(65535\cdot\mathrm{clamp}\!\left(\frac{\hat{x} - m}{1 - 2m},\; 0,\; 1\right)\right)
$$

### 6.5 Hi-Fi-Audio-DAC-Mathe für deine Maus klauen: $\Sigma\Delta$-Quantisierung 1. Ordnung
Unser Lieblingsstück schamlosen Overkills wohnt in [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py). Virtuelle Betriebssystem-Mäuse (`evdev.UInput`, Win32 `SendInput`) sprechen ausschließlich **ganze Zahlen** ($\mathbb{Z}$). Schubst du deine Hand sanft mit $+0.4\text{ px/Frame}$, schenkt dir naive Rundung:

$$
\mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0 \dots \quad (\text{der Cursor erreicht ewige Zen-Stille})
$$

Deshalb stiehlt `MouseInputController` einen **Error-Feedback-Sigma-Delta-($\Sigma\Delta$-)Quantisierer 1. Ordnung** direkt aus audiophilen DACs und lässt ihn auf allen vier Achsen laufen (`_rem_dx`, `_rem_dy`, `_rem_scroll_x`, `_rem_scroll_y`). Startend bei $e_0 = 0$ akkumuliert jeder Frame die Vor-Quantisierungs-Summe $u_t$, rundet auf eine ganze Zahl $n_t$ und bunkert den Nach-Quantisierungs-Rest $e_t \in [-0.5, 0.5]$ fürs nächste Mal:

$$
u_t = e_{t-1} + \delta_t, \qquad n_t = \mathrm{round}(u_t), \qquad e_t = u_t - n_t
$$

Umstellen liefert $n_t = \delta_t + e_{t-1} - e_t$. Jage die Z-Transformation auf beide Seiten (mit $e_0 = 0$), um die exakte **Noise Transfer Function (NTF)** freizulegen, die auf das Restsignal $e_t$ wirkt:

$$
N(z) = \Delta(z) + \underbrace{(z^{-1} - 1)}_{\text{NTF}(z)}\,E(z)
$$

Werte $\text{NTF}(z)$ bei Gleichanteil DC ($z = 1$, also **kumulierte Zeigerposition**) aus:

$$
\text{NTF}(1) = 1^{-1} - 1 = 0 \implies \left|\sum_{t=1}^{K} n_t - \sum_{t=1}^{K} \delta_t\right| = |e_0 - e_K| = |e_K| \le 0.5\text{ px FÜR IMMER!}
$$

Das Quantisierungsrauschen wird vom Gleichanteil weggeschoben und hoch zu Nyquist entsorgt — ja, wir haben buchstäblich Hi-Fi-Audio-Noise-Shaping-Mathematik aufgefahren, damit du Memes geschmeidig mit $0.4$ Pixeln pro Frame scrollen kannst.

---

## 7. Spickzettel für Mathe-Nerds (und pedantische Reviewer)

| Subsystem | Zentrale mathematische Maschinerie | Fundort |
| :--- | :--- | :--- |
| **Farbe & Bandbreite** | Orthogonale Permutation $\mathbf{P}^2=\mathbf{I}_3$; affines BT.601; USB-2.0-1-EP-iso-Limit vs. $8\times8$-DCT-II | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **Spiegelung & Chiralität** | Uneigentliche orthogonale Spiegelung $\mathbf{M}\in O(2)\setminus SO(2)$, $\det(\mathbf{M}) = -1$ | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **Skaleninvarianz** | Schwache-Perspektive-Quotient $\hat{d} = \lVert p_a - p_b\rVert_2 / \lVert p_9 - p_0\rVert_2$ (approx. $1 / Z_0$-Kürzung; seitenverhältnisbewusst) | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Finger & 3D-Tiefe** | Kosinussatz-Alibi + empirische 2-Uhr-nachts-Totzone + $z$-Verhältnis $r_z = (z_5 - z_8)/S_{\text{palm}}$ gegen $\cos\beta$-Kollaps | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Entpreller & Kegel** | Run-Length-Streak-Filter ($p^N$ i.i.d.-Untergrenze) + disjunkte Kegel ($\pm 37.6^\circ$, $\pm 35.5^\circ$, $16.9^\circ$-Lücke) | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Kreis-Lautstärke** | Diskrete Winkelakkumulation über gut konditioniertes $\mathrm{atan2}(\mathbf{v}_1 \times \mathbf{v}_2,\; \mathbf{v}_1 \cdot \mathbf{v}_2)$ | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Cursor-Filter & Pinch** | Baryzentrischer Anker; zeitvariantes IIR (eingefrorenes-$\alpha$ $H(z)$, $-3\text{ dB}$ für $\alpha \le 0.828$); Schmitt-Trigger ($1.38\times$) | [`mouse_gestures.py`](../../../src/hand_mpris/mouse_gestures.py) |
| **Subpixel / Scrollen** | $\Sigma\Delta$-Quantisierer 1. Ordnung mit $\text{NTF}(z) = z^{-1} - 1$ (null DC-Drift!) | [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py) |

*All das, nur um Spotify von der Couch aus zu pausieren. Gern geschehen.* 🛋️✨
