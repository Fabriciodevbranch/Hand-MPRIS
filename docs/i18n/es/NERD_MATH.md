🌐 **Idiomas:** [English](../../NERD_MATH.md) · [Português (BR)](../pt-br/NERD_MATH.md) · **Español** · [Deutsch](../de/NERD_MATH.md) · [Français](../fr/NERD_MATH.md) · [日本語](../ja/NERD_MATH.md) · [中文](../zh/NERD_MATH.md) · [Русский](../ru/NERD_MATH.md)

# Las matemáticas nerd detrás de Hand MPRIS

> *«Espera… ¿me estás diciendo que arrastraste álgebra lineal, geometría proyectiva, integración angular, filtros IIR variantes en el tiempo y moduladores sigma-delta de DACs de audio a una app de Python solo para ahorrarte mover la muñeca 30 cm hasta la barra espaciadora?»*
> — **Exacto. La pereza es la madre de la sobreingeniería, y no nos arrepentimos de nada.** ☕✋😈

Esta es la autopsia matemática, orgullosamente nerd y ligeramente desquiciada, de **Hand MPRIS**. Cada una de las ecuaciones que verás abajo se ejecuta de verdad en producción: cero *cosplay* decorativo de libro de texto, cero letras griegas falsas para impresionar a reclutadores, y cada constante sospechosamente específica apunta directo a [`src/hand_mpris/`](../../../src/hand_mpris/).

---

## 0. De fotones a Spotify: el pipeline numérico completo

Antes de que un movimiento perezoso de tu muñeca salte esa canción que finges que no te gusta, un solo fotograma de tu cámara web es asaltado en callejón oscuro por seis ramas distintas de las matemáticas aplicadas:

```mermaid
flowchart LR
    Cam["1. Óptica y codificación\nYUYV 4:2:2 vs MJPEG DCT 8×8\ncamera.py"] --> CV["2. Álgebra lineal\nPermutación BGR↔RGB · Espejo O(2)\ncamera.py · tracker.py"]
    CV --> MP["3. Visión proyectiva\nBlazePalm + 21 puntos 3D\nPerspectiva débil P³ → P²"]
    MP --> Norm["4. Geometría invariante a escala\nCociente unidad-palma · Ley de cosenos\ngestures.py"]
    Norm --> Topo["5. Conos y rastreo angular\nAnclas de impulso · Acumulación angular\ngestures.py"]
    Norm --> DSP["6. DSP y teoría de control\nEMA IIR variante en tiempo · Schmitt Trigger\nCuantizador ΣΔ · mouse_*.py"]
```

Sírvete un espresso y diseccionemos al monstruo.

---

## 1. OpenCV: fotogramas como tensores, física del ancho de banda USB y determinantes de reflexión

### 1.1 El video de tu cámara web es solo un tensor 3D gigante (con resaca de los años 90)
Cuando `cv2.VideoCapture.read()` ([`camera.py`](../../../src/hand_mpris/camera.py)) captura un fotograma, OpenCV le entrega a Python un tensor NumPy contiguo:

$$
\mathbf{I} \in \{0, 1, \dots, 255\}^{H \times W \times 3}
$$

Cada píxel en la fila $y \in [0, H-1]$, columna $x \in [0, W-1]$ es un vector $\mathbf{p}_{y,x} \in \mathbb{R}^3$. Gracias a una resaca de mapas de bits de Windows 3.1 de hace 30 años que se niega a desaparecer, OpenCV sigue almacenando los píxeles al revés como $(B, G, R)^\top$, mientras que MediaPipe vive en el milenio actual y exige $(R, G, B)^\top$.

Así que en cada fotograma, [`tracker.py`](../../../src/hand_mpris/tracker.py) hace de terapeuta de parejas con `cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)` — aplicando la **matriz de permutación ortogonal involutiva** de $3 \times 3$:

$$
\mathbf{P} = \begin{pmatrix} 0 & 0 & 1 \\ 0 & 1 & 0 \\ 1 & 0 & 0 \end{pmatrix}, \qquad \mathbf{P}^\top = \mathbf{P}^{-1} = \mathbf{P}, \qquad \mathbf{P}^2 = \mathbf{I}_3, \qquad \det(\mathbf{P}) = -1
$$

Sus valores propios son $\{+1, +1, -1\}$: el verde permanece felizmente intacto (vector propio $(0,1,0)^\top$), la diagonal de escala de grises ni se inmuta (vector propio $(1,0,1)^\top$) y el eje rojo-azul sufre un volteo violento (vector propio $(1,0,-1)^\top$). Intercambiar BGR $\leftrightarrow$ RGB dos veces es literalmente el operador identidad — lo cual reconforta, porque la mitad de los bugs de OpenCV en la historia de la humanidad consisten en olvidar si ya hiciste el intercambio una o dos veces y convertir a todo el mundo en Pitufos.

### 1.2 Por qué `YUYV` convierte tu cámara HD en una cámara de seguridad de 1998
¿Alguna vez te has preguntado por qué una cámara 720p perfectamente decente cae de golpe a una presentación de diapositivas deprimente de 10 FPS en Linux si olvidas negociar `MJPEG`? No, no es porque Python sea «lento». Es la **aritmética de ancho de banda** riéndose en tu cara.

En [`camera.py`](../../../src/hand_mpris/camera.py), Hand MPRIS interroga directamente a **V4L2** en Linux (`VIDIOC_ENUM_FMT`, `VIDIOC_ENUM_FRAMESIZES`, `VIDIOC_ENUM_FRAMEINTERVALS`) y a **DirectShow** en Windows (`CAP_DSHOW`) para que tu controlador no te encaje a escondidas **`YUYV`/`YUY2`** cuando **`MJPEG`** está justo ahí:

**`YUYV` / `YUY2` (4:2:2 sin comprimir)** embute dos píxeles vecinos en 4 bytes: $[Y_0,\; U,\; Y_1,\; V] \Rightarrow 16\text{ bits/píxel}$ ($2\text{ bytes/píxel}$). La manguera de datos en bruto exigida al cable es:

$$
B_{\text{YUYV}} = W \cdot H \cdot 2 \cdot f_{\text{fps}} \cdot 8 \text{ bits/s}
$$

Sustituye $1280 \times 720$ a $30\text{ FPS}$:

$$
B_{\text{YUYV}} = 1280 \times 720 \times 2 \times 30 \times 8 = 442{,}368{,}000\text{ bits/s} \approx 442.4\text{ Mbps}
$$

Ahora mira el techo de un **único endpoint isócrono de alto ancho de banda en USB 2.0** — el carril de transmisión específico en el que las cámaras UVC estándar están condenadas a pagar alquiler (no confundir con todos los modos de transferencia USB 2.0; las transferencias *bulk* y los esquemas multi-endpoint juegan con otras reglas). Un único endpoint isócrono de alto ancho de banda transporta como máximo $3 \times 1024 = 3072\text{ bytes}$ por microfotograma de $125\;\mu\text{s}$ ($8000\text{ microfotogramas/s}$):

$$
B_{\text{USB 2.0 1-EP iso}} = 3072 \times 8000 \times 8 = 196.6\text{ Mbps} \quad (\approx 24.58\text{ MB/s})
$$

Un solo fotograma `YUYV` de $1280\times720$ pesa $1.843\text{ MB}$, así que un único conducto isócrono UVC clava un límite duro a `YUYV` de $\lfloor 24.576 / 1.843 \rfloor \approx 13\text{ FPS}$ — que el firmware de la cámara redondea piadosamente hacia abajo a **10 FPS** (¡y unos cinematográficos **5 FPS** en 1080p!). Podrías reescribir la app en Ensamblador afinado a mano y ese endpoint isócrono USB 2.0 seguiría sonriendo con sorna mientras te entrega 10 fotogramas por segundo.

**`MJPEG` (compresión por Transformada Discreta del Coseno 2D)** corta cada canal en bloques de $8 \times 8$ y los proyecta sobre la **base ortonormal 2D DCT-II de cosenos**:

$$
F(u, v) = \frac{1}{4}\,C(u)\,C(v)\sum_{x=0}^{7}\sum_{y=0}^{7} f(x, y)\cos\!\left[\frac{(2x+1)u\pi}{16}\right]\cos\!\left[\frac{(2y+1)v\pi}{16}\right]
$$

donde $C(0) = 1/\sqrt{2}$ y $C(k) = 1$ para $k \in \{1,\dots,7\}$. Cuantizar $\hat{F}(u,v) = \mathrm{round}(F(u,v)/Q(u,v))$ incinera sin piedad el grano de alta frecuencia del sensor (y los detalles de tus poros, de nada) mientras mantiene nítida la silueta de tu mano, logrando una **compresión de 10:1 a 15:1** ($\sim 30\text{–}45\text{ Mbps}$ a 720p30) y devolviéndote unos sedosos **30 FPS**.

Una vez que OpenCV decodifica `YUYV` o `MJPEG` a YCbCr, arrastra luminancia y crominancia de vuelta a RGB mediante la **transformación afín BT.601**:

$$
\begin{pmatrix} R \\ G \\ B \end{pmatrix} = \begin{pmatrix} 1 & 0 & 1.402 \\ 1 & -0.344136 & -0.714136 \\ 1 & 1.772 & 0 \end{pmatrix} \begin{pmatrix} Y \\ C_b - 128 \\ C_r - 128 \end{pmatrix}
$$

### 1.3 Espejado, teoría de grupos y el signo menos más rencoroso del código base
Cuando `mirror_video = True`, [`camera.py`](../../../src/hand_mpris/camera.py) voltea horizontalmente la imagen con `cv2.flip(frame, 1)`:

$$
\begin{pmatrix} x' \\ y' \\ 1 \end{pmatrix} = \underbrace{\begin{pmatrix} -1 & 0 & W - 1 \\ 0 & 1 & 0 \\ 0 & 0 & 1 \end{pmatrix}}_{\mathbf{T}_{\text{mirror}}} \begin{pmatrix} x \\ y \\ 1 \end{pmatrix}
$$

Observa fijamente la submatriz lineal $2 \times 2$, $\mathbf{M} = \mathrm{diag}(-1, 1)$. Su determinante es:

$$
\det(\mathbf{M}) = -1 \implies \mathbf{M} \in O(2) \setminus SO(2)
$$

Es una **reflexión que invierte la orientación**: el equivalente matemático de ponerte el zapato izquierdo en el pie derecho y actuar como si nada hubiera pasado. Cualquier algebrista lineal sabe lo que una aplicación que invierte la orientación le hace a un producto vectorial 2D:

$$
(\mathbf{M}\mathbf{u}) \times (\mathbf{M}\mathbf{v}) = \det(\mathbf{M})\,(\mathbf{u} \times \mathbf{v}) = -(\mathbf{u} \times \mathbf{v})
$$

Ese **único signo menos rencoroso** le hizo *gaslighting* activamente a dos funciones distintas hasta que lo pillamos con las manos en la masa:
1. **Lateralidad izquierda vs. derecha** ([`tracker.py`](../../../src/hand_mpris/tracker.py)): `HandLandmarker` de MediaPipe asume que amas los espejos de selfie ($\mathbf{M}$ aplicada). Desactiva `mirror_video` y la quiralidad se invierte; por eso `normalize_handedness()` multiplica la quiralidad por $-1$ (intercambiando `"Left"` $\leftrightarrow$ `"Right"`) para que el Air-Mouse bimanual no te convenza de repente de que olvidaste con qué mano escribes.
2. **Signo de giro del volumen circular** ([`gestures.py`](../../../src/hand_mpris/gestures.py)): El espejado convierte el giro horario físico en un barrido angular negativo en el espacio de imagen — razón por la cual la v0.3.0 hizo girar brevemente tu perilla imaginaria de volumen al revés solo para darle emoción a la vida (¡más detalles en la Sección 5!).

### 1.4 Superposiciones translúcidas mediante mezcla convexa
Esas elegantes insignias HUD translúcidas y el anillo de cuenta regresiva del Modo Foto en [`overlay.py`](../../../src/hand_mpris/ui/overlay.py) usan `cv2.addWeighted`, que no es más que una combinación convexa sofisticada para que una píldora lavanda flotante luzca presuntuosamente moderna sobre tu rostro:

$$
\mathbf{I}_{\text{out}} = \alpha\,\mathbf{I}_{\text{overlay}} + (1 - \alpha)\,\mathbf{I}_{\text{canvas}}, \qquad \alpha \in [0, 1]
$$

---

## 2. Geometría proyectiva ($\mathbb{P}^3 \to \mathbb{P}^2$) y la coartada de la unidad-palma

### 2.1 Cómo MediaPipe aplasta tu mano 3D sobre un sensor 2D
Tu cámara web obedece la clásica **proyección de cámara estenopeica (*pinhole*)** $\mathbb{P}^3 \to \mathbb{P}^2$. Una articulación 3D $\mathbf{X}_i = (X_i, Y_i, Z_i)^\top$ en coordenadas de cámara queda aplastada a través de la matriz intrínseca $\mathbf{K}$ sobre píxeles $(u_i, v_i)$:

$$
\tilde{\mathbf{u}}_i = \begin{pmatrix} f_x & 0 & c_x \\ 0 & f_y & c_y \\ 0 & 0 & 1 \end{pmatrix} \begin{pmatrix} X_i \\ Y_i \\ Z_i \end{pmatrix} \implies u_i = f_x \frac{X_i}{Z_i} + c_x, \quad v_i = f_y \frac{Y_i}{Z_i} + c_y
$$

La red neuronal de MediaPipe (detector ROI BlazePalm + CNN de regresión 3D de 21 puntos clave) devuelve coordenadas normalizadas para hasta 2 manos:

$$
p_i = (x_i, y_i, z_i), \qquad x_i = \frac{u_i}{W} \in [0, 1], \quad y_i = \frac{v_i}{H} \in [0, 1] \text{ (apuntando hacia ABAJO, porque los ingenieros de gráficos odian la cordura cartesiana)}, \quad z_i \text{ relativo a la muñeca } (z_0 \approx 0)
$$

```text
          8   12  16  20      ← Puntas de los dedos (Índice, Medio, Anular, Meñique)
          |   |   |   |
          7   11  15  19      ← Articulaciones DIP
          |   |   |   |
      4   6   10  14  18      ← Articulaciones PIP (4 = Punta del pulgar)
       \  |   |   |   |
        3 5---9---13--17      ← Nudillos MCP (¡puente rígido de la palma!)
         \ \  |  /   /
          2 \ | /   /
           1 \|/   /
              0               ← Origen de la muñeca
```

### 2.2 Cancelando aproximadamente la distancia a la cámara $Z_0$ (antes de que un geómetra tire la puerta abajo)
Supón que tu mano flota a una profundidad media $Z_0$ de la cámara web y que su grosor cumple $\Delta Z \ll Z_0$ (**régimen de perspectiva débil / ortográfico escalado**). En el espacio de píxeles (asumiendo píxeles aproximadamente cuadrados $f_x \approx f_y = f$), la distancia 2D proyectada entre dos puntos de referencia se encoge inversamente con la profundidad salvo el error de perspectiva:

$$
\lVert \mathbf{u}_a - \mathbf{u}_b\rVert_2 = \frac{f}{Z_0}\,\lVert \mathbf{X}_a - \mathbf{X}_b\rVert_{2,xy} + \mathcal{O}\!\left(\frac{\Delta Z}{Z_0^2}\right)
$$

Si pusiéramos los umbrales de gestos en píxeles crudos, inclinarte hacia adelante para agarrar un snack duplicaría todas las distancias y haría que la app entrara en pánico como un teremín poseído. En su lugar, [`compute_palm_metrics()`](../../../src/hand_mpris/gestures.py) mide tu mano usando **su propio esqueleto como regla**:

**1. Baricentro rígido de la palma** (inmune a doblar los dedos):

$$
\mathbf{c}_{\text{palm}} = \frac{1}{5} \sum_{i \in \{0, 5, 9, 13, 17\}} (x_i, y_i)
$$

**2. Regla de referencia de la palma** (norma $L_2$ de la muñeca $p_0$ al nudillo medio MCP $p_9$ en coordenadas normalizadas):

$$
S_{\text{palm}} = \max\!\left(\lVert p_9 - p_0\rVert_2,\; 10^{-4}\right)
$$

**3. Normalización por cociente de perspectiva débil** (¡aquí vive cada umbral de gesto en Hand MPRIS!):

$$
\hat{d}(a, b) = \frac{\lVert p_a - p_b \rVert_2}{S_{\text{palm}}} \approx \frac{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}} = \frac{\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}}
$$

Ahora, antes de que un geómetra proyectivo furioso tire la puerta abajo blandiendo una tiza, confesemos dos salvedades honestas:
- **Aproximación de perspectiva débil**: La cancelación de profundidad ($1/Z_0$) es **aproximada**, no una ley divina de la naturaleza — acerca tu mano a 8 cm de un lente gran angular o inclínala drásticamente en $Z$, y el escorzo de perspectiva te abofeteará con un error residual de $\mathcal{O}(\Delta Z / Z_0)$.
- **Espejo deformante de relación de aspecto**: Como MediaPipe divide $x_i = u_i / W$ e $y_i = v_i / H$ por separado, un fotograma no cuadrado de $16\text{:}9$ estira silenciosamente la $y$ normalizada por $W/H$ respecto a $x$ (asumiendo píxeles cuadrados $f_x \approx f_y$). Así que $f$ solo se cancela limpiamente hacia el cociente euclidiano puro $\lVert \Delta\mathbf{X}_{ab}\rVert_{2,xy} / \lVert \Delta\mathbf{X}_{90}\rVert_{2,xy}$ en fotogramas cuadrados o a lo largo de ejes coincidentes — rotar tu mano de vertical a horizontal cuela una leve deformación por relación de aspecto. Donde la isotropía física 2D real *sí* importa (movimiento relativo del Air-Mouse), la Sección 6.4 multiplica explícitamente $\Delta y$ por $H/W$ para deshacer la distorsión de la realidad.

---

## 3. Cinemática de dedos: ley de cosenos, números mágicos de las 2 a. m. y rescate 3D

### 3.1 Por qué las razones de distancia vencen a los ángulos brutos (y dónde terminan las matemáticas y empieza el vudú)
Toma el triángulo formado por la muñeca ($p_0$), la articulación PIP ($p_{\text{pip}}$) y la punta del dedo ($p_{\text{tip}}$), con ángulo interno de flexión $\phi$ en la articulación PIP y longitud del segmento del dedo $\ell = \lVert p_{\text{tip}} - p_{\text{pip}}\rVert_2$. Por la **ley de los cosenos**:

$$
d_{\text{tip}}^2 = d_{\text{pip}}^2 + \ell^2 - 2\,d_{\text{pip}}\,\ell\cos\phi
$$

- **Dedo extendido** ($\phi \to \pi \implies \cos\phi \to -1$): $d_{\text{tip}} \to d_{\text{pip}} + \ell$, empujando $d_{\text{tip}} / d_{\text{pip}}$ cómodamente por encima de $1$.
- **Dedo doblado** ($\phi \lesssim \pi/2 \implies \cos\phi > 0$): $d_{\text{tip}}$ retrocede hacia o por dentro de $d_{\text{pip}}$, arrastrando $d_{\text{tip}} / d_{\text{pip}}$ hacia (o por debajo de) $1$.

Ahora viene la parte brutalmente honesta: la ley de los cosenos nos da la **coartada geométrica monótona** de por qué esta razón separa dedos abiertos de doblados — ¡**no** demuestra mágicamente ninguno de los cortes exactos que verás abajo! Los umbrales concretos (`1.12`, `1.02`, `0.45`, `0.35`, `1.15`) en [`classify_hand_pose()`](../../../src/hand_mpris/gestures.py) son **puras heurísticas empíricas**, forjadas en el ancestral crisol científico de agitar la mano torpemente frente a una cámara web a las 2 de la madrugada hasta que dejó de mentir. Juntos construyen un **clasificador ternario con un purgatorio `"mid"`** para que los fotogramas de transición medio doblados no parpadeen como luz estroboscópica entre estados:

$$
\text{state}(k) = \begin{cases} \text{extended} & \text{if } d_{\text{tip}} > 1.12\,d_{\text{pip}} \;\wedge\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) > 0.45 \\[4pt] \text{curled} & \text{if } d_{\text{tip}} < 1.02\,d_{\text{pip}} \;\vee\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) < 0.35 \;\vee\; d_{\text{tip}} < 1.15\,d_{\text{mcp}} \\[4pt] \text{mid} & \text{otherwise} \end{cases}
$$

A partir de $E = \#\{\text{extended}\}$ y $C = \#\{\text{curled}\}$ en los 4 dedos (Índice, Medio, Anular, Meñique):
`OPEN` ($E \ge 3, C = 0$) · `CLOSED` ($C \ge 3, E = 0$) · `ONE_FINGER` ($E = 1, C = 3$) · `TWO_FINGERS` ($E = 2, C = 2$).

### 3.2 Rescatando dedos que apuntan de la implosión por perspectiva
Supón que, con total valentía, activas **Volumen circular con dedo índice** Y **Asistente de voz con 1 dedo** al mismo tiempo. Ambos usan un solitario dedo índice: uno apuntando **recto hacia arriba** (Voz), el otro apuntando **directamente al lente** como si acusaras a tu portátil de algún crimen (Dial de volumen).

Inclina un dedo índice de longitud $L$ hacia la cámara con un ángulo de elevación $\beta \in [0, \pi/2]$ fuera del plano de imagen:

$$
\lVert p_8 - p_5\rVert_{2,xy} = L\cos\beta, \qquad z_5 - z_8 = L\sin\beta
$$

Apunta de frente a la pantalla ($\beta \to \pi/2$) y $\cos\beta \to 0$: la longitud 2D de tu dedo sufre una **implosión total por perspectiva**, y cualquier detector puramente 2D jurará solemnemente que estás cerrando el puño. Mientras tanto, $\sin\beta \to 1$, encendiendo la razón de protrusión en profundidad 3D como una bengala:

$$
r_z = \frac{z_5 - z_8}{S_{\text{palm}}} > 0.25 \qquad \text{or} \qquad \left(\text{extended} \;\wedge\; r_{\text{up}} = \frac{y_5 - y_8}{S_{\text{palm}}} < 0.45\right)
$$

Así es como Hand MPRIS distingue sin esfuerzo entre *«estoy girando una perilla de volumen invisible frente a la pantalla»* y *«estoy levantando un dedo erguido para exigir a The Killers»*.

---

## 4. Antirrebote por rachas, conos direccionales y física del impulso previo

### 4.1 Matando alucinaciones con un filtro de rachas consecutivas
Supón que una cámara web nerviosa tiene una probabilidad $p = 0.05$ (5 %) de clasificar mal tu postura de mano en un fotograma. A 30 FPS, sin antirrebote tendrías **1.5 pausas fantasma cada segundo**, convirtiendo a Spotify básicamente en un remix involuntario de dubstep.

[`config.py`](../../../src/hand_mpris/config.py) obliga al clasificador a jurar la misma postura durante $N$ fotogramas consecutivos antes de que ocurra nada:

$$
N(r) = \mathrm{clamp}\!\left(\mathrm{round}\!\left(6 - \frac{r - 0.1}{0.9}\cdot 4\right),\; 2,\; 6\right)
$$

En un universo mágico de libro de texto donde los errores entre fotogramas son **independientes e idénticamente distribuidos (i.i.d.)**, la sensibilidad por defecto ($N = 4$ fotogramas $\approx 133\text{ ms}$) aplasta las rachas falsas hasta $p^N$:

$$
P_{\text{i.i.d.}}(\text{false streak}) = (0.05)^4 = 6.25 \times 10^{-6}
$$

En el papel, eso transforma **1.5 disparos falsos/segundo** en **~1 cada 1.5 horas**. **Dosis de realidad:** las alucinaciones reales de una cámara web y de MediaPipe *no* son cortésmente independientes — están **correlacionadas en el tiempo** y viajan en manada como mapaches (desenfoque por movimiento, parpadeo de autoexposición barata, oclusión parcial o una postura a medias que se queda 3–5 fotogramas). Como $P(\text{error}_t \mid \text{error}_{t-1}) \gg p$, las tasas reales de ráfagas en campo son mayores que $p^N$; trata $p^N$ como una cota inferior optimista, no como una declaración jurada ante un tribunal. Aun así, una racha de 4 fotogramas vaporiza fallos aislados de 1–2 fotogramas mientras se siente instantánea para los reflejos humanos.

### 4.2 Conos de aceptación y la tierra de nadie diagonal de $16.9^\circ$
Respecto a un ancla de mano abierta $\mathbf{a} = (a_x, a_y)$, el desplazamiento normalizado es $(\Delta\hat{x}, \Delta\hat{y}) = (\mathbf{c}_{\text{palm}} - \mathbf{a}) / S_{\text{palm}}$. Los deslizamientos y el volumen vertical quedan cercados en dos **conos estrictamente disjuntos** en $\mathbb{R}^2$:

$$
\mathcal{C}_{\text{swipe}} = \left\{|\Delta\hat{x}| > 1.3\,|\Delta\hat{y}|\right\} \;\;(\theta \in [-37.6^\circ, +37.6^\circ])
$$

$$
\mathcal{C}_{\text{volume}} = \left\{|\Delta\hat{y}| > 1.4\,|\Delta\hat{x}|\right\} \;\;(\theta \in [54.5^\circ, 125.5^\circ])
$$

Entre $37.6^\circ$ y $54.5^\circ$ yace una **zona de amortiguación diagonal de $16.9^\circ$** adonde van a morir los ademanes descuidados e indecisos de brazo fideo — ¡para que nunca saltes por accidente tu canción favorita mientras intentabas subirle el volumen!

```text
                +y (ABAJO en la imagen)
                    ▲  Cono de volumen (±35.5°)
                 \  │  /
  Tierra de nadie \ │ /  Tierra de nadie (cuña de 16.9°)
                   \│/
   ◀────────────────┼────────────────▶  Cono de deslizamiento (±37.6°)
   Siguiente (-x)  /│\  Anterior (+x)
                  / │ \
```

- **Umbral de deslizamiento**: $\tau_{\text{swipe}}(s) = 1.35 - \frac{s - 0.1}{0.9}\cdot 0.95 \in [0.40, 1.35]$ unidades de palma.
- **Reanclaje en giro de impulso previo**: Los humanos somos primates predecibles que instintivamente echamos la mano un poco a la *derecha* antes de deslizar hacia la *izquierda*. Rastrear la excursión pico con signo $\Delta\hat{x}_{\text{peak}}$ y reajustar el ancla al pico del cambio de sentido siempre que $|\Delta\hat{x}_{\text{peak}} - \Delta\hat{x}| > 0.14$ garantiza que tu dramático impulso previo nunca le robe distancia a tu deslizamiento real.
- **Guarda del borde inferior**: Cualquier paso de bajada de volumen con $c_y \ge 0.85$ queda vetado en el acto, para que dejar caer tu brazo cansado de vuelta al escritorio no aniquile el audio al 0 %.

---

## 5. Volumen circular: acumulación angular y por qué `acos` es una trampa explosiva

En [`_check_circular_volume()`](../../../src/hand_mpris/gestures.py#L597-L676), la punta de tu índice apuntando traza una trayectoria $\gamma = \{\mathbf{p}_1, \mathbf{p}_2, \dots, \mathbf{p}_m\}$ sobre una ventana deslizante de $0.90\text{ s}$.

### 5.1 Rechazando temblores cafeinados en 1D
Primero, la caja delimitadora alineada a los ejes del rastro tiene que demostrar que es genuinamente 2D (y no solo tu tercer espresso haciendo vibrar tu mano de lado a lado):

$$
\min(\text{span}_x, \text{span}_y) \ge 0.08\,S_{\text{palm}} \quad\wedge\quad \max(\text{span}_x, \text{span}_y) \ge 0.20\,S_{\text{palm}}
$$

Su punto medio $\mathbf{c}_{\text{dial}} = \left(\frac{x_{\min}+x_{\max}}{2}, \frac{y_{\min}+y_{\max}}{2}\right)$ se convierte en el origen flotante de una perilla de volumen invisible suspendida en el aire.

### 5.2 Acumulación angular discreta mediante `atan2(cross, dot)`
Topólogos, bajen las horcas — ¡aquí nadie está reclamando una Medalla Fields! Sí, la vibra está descaradamente tomada prestada del **número de vueltas (*winding number*)** $\frac{1}{2\pi}\oint_{\gamma} d\theta \in \mathbb{Z}$, que cuenta las vueltas de una curva cerrada alrededor de un punto fijo. En la vida real, la punta de tu dedo traza una **trayectoria abierta** y el centro flotante $\mathbf{c}_{\text{dial}}$ **deriva dinámicamente** conforme avanza la ventana deslizante — así que lo que Hand MPRIS calcula en realidad es una **acumulación angular discreta con signo**, no un número de vueltas topológico estricto:

$$
\Theta = \sum_{t} \Delta\theta_t
$$

Para vectores radiales consecutivos $\mathbf{v}_1 = \mathbf{p}_{t-1} - \mathbf{c}_{\text{dial}}$ y $\mathbf{v}_2 = \mathbf{p}_t - \mathbf{c}_{\text{dial}}$, emparejamos el **producto vectorial escalar** 2D (área con signo del paralelogramo) con el **producto escalar**:

$$
\mathbf{v}_1 \times \mathbf{v}_2 = v_{1x}v_{2y} - v_{1y}v_{2x} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\sin(\Delta\theta_t)
$$

$$
\mathbf{v}_1 \cdot \mathbf{v}_2 = v_{1x}v_{2x} + v_{1y}v_{2y} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\cos(\Delta\theta_t)
$$

$$
\Delta\theta_t = \mathrm{atan2}\!\left(\mathbf{v}_1 \times \mathbf{v}_2,\;\; \mathbf{v}_1 \cdot \mathbf{v}_2\right) \in (-\pi, \pi]
$$

**Por qué a los analistas numéricos les sale urticaria cuando ven `acos(dot / (r1 * r2))`:**

**1.** `acos` tira directamente a la basura el **signo** de la rotación: sentido horario y antihorario se vuelven gemelos indistinguibles.

**2.** Mira la derivada de $\arccos(u)$ para ángulos pequeños entre fotogramas ($\Delta\theta \to 0 \implies u = \cos\Delta\theta \to 1^-$):

$$
\left|\frac{d}{du}\arccos(u)\right| = \frac{1}{\sqrt{1 - u^2}} = \frac{1}{|\sin\Delta\theta|} \approx \frac{1}{|\Delta\theta|} \xrightarrow{\Delta\theta \to 0} \infty
$$

¡Su **número de condición explota a infinito** justo donde ocurre el movimiento real a 30 FPS! Mejor aún: un inocente hipo de redondeo IEEE-754 como $u = 1.0000000000000002$ detona Python con `ValueError: math domain error` en el peor momento posible.

**3.** Mientras tanto, $\mathrm{atan2}(y, x)$ permanece sereno con gradiente $\lVert \nabla\mathrm{atan2}\rVert_2 = 1/r$ en todas partes fuera del radio interno de guarda ($r_1, r_2 \ge 0.05\,S_{\text{palm}}$).

### 5.3 Rechazo de fallos, amortiguación al invertir sentido y escalado de sensibilidad
- Cualquier teletransporte de un solo fotograma $|\Delta\theta_t| > 1.35\text{ rad}$ ($\approx 77^\circ$ en 33 ms) se descarta como una alucinación de seguimiento.
- Invertir el sentido de giro amortigua de inmediato el acumulador ($\Theta \leftarrow 0.45\,\Theta$) para que puedas clavar los frenos cuando subes el volumen accidentalmente por encima de límites humanos cómodos.
- Cada paso de volumen requiere $\Delta\theta_{\text{step}}(s) = 4.70 - \frac{s - 0.1}{0.9}\cdot 3.45 \in [72^\circ, 270^\circ]$ de arco barrido.
- Cortesía del determinante rencoroso de reflexión de la Sección 1.3 ($\det = -1$) haciendo equipo con el $+y$ hacia abajo, el giro horario físico acumula $\Delta\theta_t$ **negativo**:
  - $\Theta \le -\Delta\theta_{\text{step}} \implies$ **Subir volumen** (horario ↻)
  - $\Theta \ge +\Delta\theta_{\text{step}} \implies$ **Bajar volumen** (antihorario ↺)

---

## 6. DSP del Air-Mouse: filtros IIR variantes en el tiempo, disparadores Schmitt y matemáticas robadas de DACs $\Sigma\Delta$

### 6.1 El ancla baricéntrica invariante a la pinza
¿Quieres una forma divertidísima de fallar cada botón «X» de cerrar en internet por 40 píxeles? Rastrea la punta del índice $p_8$ para el cursor virtual y luego intenta hacer clic con pinza: tu dedo índice se zambulle hacia abajo para encontrarse con el pulgar, arrancando el cursor del botón justo en el milisegundo en que haces clic. Clásica tragedia de novato.

En su lugar, [`compute_cursor_anchor()`](../../../src/hand_mpris/mouse_gestures.py) clava el puntero a una **combinación baricéntrica convexa** de tres huesos a los que les da exactamente igual lo que estén haciendo las puntas de tus dedos:

$$
\mathbf{a}_t = 0.45\,p_5 + 0.35\,p_9 + 0.20\,p_0, \qquad (0.45 + 0.35 + 0.20 = 1)
$$

Como $p_5$ (nudillo índice), $p_9$ (nudillo medio) y $p_0$ (muñeca) forman un triángulo plano casi rígido, tu cursor se queda quieto sobre el objetivo mientras las puntas de tus dedos hacen pinza limpiamente por debajo como ninjas sigilosos.

### 6.2 Filtro paso bajo IIR adaptativo a la velocidad (¡confesiones del dominio Z con coeficientes congelados!)
Si la ganancia de suavizado $\alpha \in (0, 1)$ fuera **constante**, una media móvil exponencial $\hat{\mathbf{p}}_n = \alpha\,\mathbf{a}_n + (1 - \alpha)\,\hat{\mathbf{p}}_{n-1}$ sería un educado **filtro paso bajo de respuesta al impulso infinita (IIR) de primer orden**, lineal e invariante en el tiempo (LTI), con función de transferencia en transformada Z:

$$
H(z) = \frac{\hat{P}(z)}{A(z)} = \frac{\alpha}{1 - (1 - \alpha)z^{-1}}
$$

A una frecuencia de muestreo $f_s = 30\text{ Hz}$, resolver $|H(e^{j\omega_c})|^2 = \frac{1}{2}$ arroja la frecuencia de corte exacta a $-3\text{ dB}$:

$$
f_c(\alpha) = \frac{f_s}{2\pi}\arccos\!\left(1 - \frac{\alpha^2}{2(1 - \alpha)}\right), \qquad \text{válida para } 0 < \alpha \le 2\sqrt{2} - 2 \approx 0.8284
$$

> **Trampa sutil de DSP (¡generador gratuito de `NaN`!):** Prueba a meter $\alpha > 2\sqrt{2} - 2 \approx 0.8284$ en esa fórmula y $1 - \frac{\alpha^2}{2(1-\alpha)}$ se precipita por debajo de $-1$, invocando un `NaN` directo desde el plano complejo. Físicamente, la ganancia del filtro $|H(e^{j\omega})|$ se mantiene por encima de $1/\sqrt{2}$ ($-3\text{ dB}$) durante todo el trayecto hasta Nyquist ($f_s/2 = 15\text{ Hz}$), así que simplemente **no existe** una frecuencia de corte exacta a $-3\text{ dB}$ por debajo de Nyquist.

Por supuesto, un $\alpha$ fijo impone una elección miserable entre **temblor de cursor de triple espresso** y **latencia con densidad de melaza**. Así que [`MouseGestureTracker`](../../../src/hand_mpris/mouse_gestures.py) hace trampa adaptando $\alpha$ en cada fotograma según la velocidad instantánea de la mano $v_t = \lVert \mathbf{a}_t - \hat{\mathbf{p}}_{t-1}\rVert_2$:

$$
\alpha_{\text{base}}(\sigma) = 0.85 - 0.71\,\sigma, \qquad \alpha(v_t) = \mathrm{clamp}\!\left(\alpha_{\text{base}}(\sigma) + \min(0.55,\; 9.0\,v_t),\;\; 0.10,\;\; 0.95\right)
$$

Transparencia total: como $\alpha(v_t)$ muta en cada fotograma, el filtro en vivo es **variante en el tiempo** (y no lineal en $\mathbf{a}_t$), de modo que la $H(z)$ anterior es una **instantánea de coeficientes congelados** — la ficción cortés que usamos los ingenieros de DSP para conservar la cordura cuando los polos empiezan a esprintar por el círculo unidad. Congelar $\alpha$ en tres velocidades ($f_s = 30\text{ Hz}$) sigue contando toda la historia:
- **Apuntando con precisión de francotirador a un diminuto botón de cerrar** ($\sigma = 1.0, v_t \approx 0 \implies \alpha = 0.14$): $f_c \approx 0.72\text{ Hz}$ — **¡aplasta el temblor de mano de 8–15 Hz en $\sim 20\text{–}22.5\text{ dB}$!**
- **Sobrevolando tranquilamente** ($\sigma = 0.55, v_t \approx 0 \implies \alpha = 0.46$): $f_c \approx 3.04\text{ Hz}$ — sereno y civilizado.
- **Latigazo violento cruzando dos monitores** ($v_t \ge 0.06 \implies \alpha \to 0.95 > 0.8284$): ningún corte a $-3\text{ dB}$ por debajo de Nyquist (¡incluso $15\text{ Hz}$ pierde $< 0.9\text{ dB}$!), y el polo $z = 1 - \alpha = 0.05$ abraza el origen — **latencia prácticamente nula**.

### 6.3 Histéresis de disparador Schmitt y desplazamiento X/Y bimanual
Las distancias de pinza están normalizadas a la palma: $r_{\text{left}} = \hat{d}(p_4, p_8)$ y $r_{\text{right}} = \hat{d}(p_4, p_{12})$. Un umbral único haría doble clic como un telégrafo embrujado cada vez que tus dedos rozaran el contacto, así que atrapamos los dedos indecisos dentro de un **disparador Schmitt** de electrónica analógica con un foso de histéresis del $38\%$ más un antirrebote de 2 fotogramas:

$$
\tau_{\text{engage}}(s_p) = 0.24 + \frac{s_p - 0.1}{0.9}\cdot 0.24 \in [0.24,\; 0.48], \qquad \tau_{\text{release}} = 1.38\,\tau_{\text{engage}}
$$

```text
  Razón de pinza r
      │    soltado (0)
τ_rel ┼ ─ ─ ─ ─ ─ ─ ─ ─ ┐  ← ¡debe abrir más allá de 1.38× para escapar!
      │  FOSO DE        │
τ_eng ┼ ─ ─ ─ ─ ┐ HIST. │  ← ¡debe cerrar por debajo de 1.00× para hacer clic!
      │         └───────┴── clic / arrastrando (1)
```

Y como una sola mano claramente no era lo bastante teatral, el **Modo de desplazamiento bimanual** deja que tu mano principal configurada (`Right` o `Left`) conduzca el puntero hasta que invocas tu **mano secundaria** y cierras su disparador Schmitt de Pulgar + Índice ($r_{\text{sec}} \le \tau_{\text{engage}}$). En esa transición:
1. Cualquier arrastre activo de la mano principal dispara limpiamente `LEFT_UP` (para que la ventana de tu navegador no quede pegada al cursor eternamente).
2. El ancla de movimiento se reinicia ($\Delta = 0$ en el fotograma de transición — cero teletransportación).
3. El movimiento de la mano principal se transforma en muescas suaves de desplazamiento 2D:

$$
\Delta s_x = +(\hat{x}_t - \hat{x}_{t-1})\,g_{\text{scroll}}, \qquad \Delta s_y = -(\hat{y}_t - \hat{y}_{t-1})\,g_{\text{scroll}}
$$

### 6.4 Isotropía de relación de aspecto y mapeo afín de pantalla
**Modo Trackpad relativo**: ¿Recuerdas el espejo deformante $16\text{:}9$ de la Sección 2.2? Multiplicar $\Delta y$ por $H/W$ restaura el **movimiento físico isotrópico**, para que trazar un círculo físico en el aire realmente dibuje un círculo y no una papa aplastada:

$$
\Delta x_{\text{px}} = \Delta\hat{x}\cdot G(s), \qquad \Delta y_{\text{px}} = \Delta\hat{y}\cdot G(s)\cdot\frac{H}{W}
$$

**Mapeo absoluto de pantalla**: Estira afínmente el marco interior cómodo $[m, 1-m]^2$ ($m \in [0.05, 0.30]$) sobre el escritorio virtual de 16 bits $[0, 65535]^2$ para que no te disloques el hombro intentando alcanzar la barra de tareas:

$$
A_x = \mathrm{round}\!\left(65535\cdot\mathrm{clamp}\!\left(\frac{\hat{x} - m}{1 - 2m},\; 0,\; 1\right)\right)
$$

### 6.5 Robando matemáticas de DACs de audio Hi-Fi para tu ratón: cuantización $\Sigma\Delta$ de 1.er orden
Nuestra pieza favorita de sobreingeniería desvergonzada vive en [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py). Los ratones virtuales del SO (`evdev.UInput`, Win32 `SendInput`) solo hablan en **enteros** ($\mathbb{Z}$). Empuja tu mano suavemente a $+0.4\text{ px/fotograma}$ y un redondeo ingenuo te regala:

$$
\mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0 \dots \quad (\text{el cursor alcanza la quietud Zen para siempre})
$$

Así que `MouseInputController` se roba un **cuantizador sigma-delta ($\Sigma\Delta$) de 1.er orden con realimentación de error** sacado directamente de DACs audiófilos y lo ejecuta en los cuatro ejes (`_rem_dx`, `_rem_dy`, `_rem_scroll_x`, `_rem_scroll_y`). Partiendo de $e_0 = 0$, cada fotograma acumula la suma previa a la cuantización $u_t$, redondea a un entero $n_t$ y guarda el residuo posterior $e_t \in [-0.5, 0.5]$ para la siguiente vez:

$$
u_t = e_{t-1} + \delta_t, \qquad n_t = \mathrm{round}(u_t), \qquad e_t = u_t - n_t
$$

Reordenando obtenemos $n_t = \delta_t + e_{t-1} - e_t$. Aplica la transformada Z a ambos lados (con $e_0 = 0$) para exponer la **Función de Transferencia de Ruido (NTF)** exacta que actúa sobre el residuo $e_t$:

$$
N(z) = \Delta(z) + \underbrace{(z^{-1} - 1)}_{\text{NTF}(z)}\,E(z)
$$

Evalúa $\text{NTF}(z)$ en CC ($z = 1$, es decir, la **posición acumulada del puntero**):

$$
\text{NTF}(1) = 1^{-1} - 1 = 0 \implies \left|\sum_{t=1}^{K} n_t - \sum_{t=1}^{K} \delta_t\right| = |e_0 - e_K| = |e_K| \le 0.5\text{ px ¡PARA SIEMPRE!}
$$

El ruido de cuantización queda expulsado de CC y arrojado allá arriba a Nyquist — sí, literalmente desplegamos matemáticas de conformación de ruido de audio Hi-Fi para que puedas hacer scroll de memes con suavidad a $0.4$ píxeles por fotograma.

---

## 7. Hoja de trucos para colegas nerds de las matemáticas (y revisores pedantes)

| Subsistema | Maquinaria matemática central | Dónde vive |
| :--- | :--- | :--- |
| **Color y ancho de banda** | Permutación ortogonal $\mathbf{P}^2=\mathbf{I}_3$; afín BT.601; límite iso USB 2.0 1-EP vs. DCT-II $8\times8$ | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **Espejado y quiralidad** | Reflexión ortogonal impropia $\mathbf{M}\in O(2)\setminus SO(2)$, $\det(\mathbf{M}) = -1$ | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **Invarianza de escala** | Cociente de perspectiva débil $\hat{d} = \lVert p_a - p_b\rVert_2 / \lVert p_9 - p_0\rVert_2$ (cancelación aprox. $1 / Z_0$; consciente de relación de aspecto) | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Dedos y profundidad 3D** | Coartada de ley de cosenos + banda muerta empírica de las 2 a. m. + razón $z$, $r_z = (z_5 - z_8)/S_{\text{palm}}$ vs. colapso $\cos\beta$ | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Antirrebote y conos** | Filtro de rachas (cota inferior i.i.d. $p^N$) + conos disjuntos ($\pm 37.6^\circ$, $\pm 35.5^\circ$, brecha de $16.9^\circ$) | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Volumen circular** | Acumulación angular discreta vía $\mathrm{atan2}(\mathbf{v}_1 \times \mathbf{v}_2,\; \mathbf{v}_1 \cdot \mathbf{v}_2)$ bien condicionada | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Filtro de cursor y pinza** | Ancla baricéntrica; IIR variante en el tiempo ($H(z)$ con $\alpha$ congelado, $-3\text{ dB}$ para $\alpha \le 0.828$); disparador Schmitt ($1.38\times$) | [`mouse_gestures.py`](../../../src/hand_mpris/mouse_gestures.py) |
| **Subpíxel / Scroll** | Cuantizador $\Sigma\Delta$ de 1.er orden con $\text{NTF}(z) = z^{-1} - 1$ (¡deriva CC nula!) | [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py) |

*Todo eso, solo para pausar Spotify desde el sofá. De nada.* 🛋️✨
