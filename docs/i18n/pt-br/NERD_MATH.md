🌐 **Idiomas:** [English](../../NERD_MATH.md) · **Português (BR)** · [Español](../es/NERD_MATH.md) · [Deutsch](../de/NERD_MATH.md) · [Français](../fr/NERD_MATH.md) · [日本語](../ja/NERD_MATH.md) · [中文](../zh/NERD_MATH.md) · [Русский](../ru/NERD_MATH.md)

# A Matemática Nerd por Trás do Hand MPRIS

> *"Pera — você arrastou álgebra linear, geometria projetiva, integração angular, filtros IIR variantes no tempo e moduladores sigma-delta de DAC audiófilo para dentro de um app em Python só pra não ter que esticar o braço 30 cm até a barra de espaço?"*
> — **Exatamente. A preguiça é a mãe da superengenharia, e não nos arrependemos de nada.** ☕✋😈

Esta é a autópsia matemática assumidamente nerd — e levemente descontrolada — do **Hand MPRIS**. Cada equação abaixo roda de verdade em produção: zero cosplay de livro-texto, zero letra grega decorativa pra impressionar recrutador, e toda constante suspeitosamente específica aponta direto para [`src/hand_mpris/`](../../../src/hand_mpris/).

---

## 0. Dos Fótons ao Spotify: O Pipeline Numérico Completo

Antes de um aceno preguiçoso pular aquela música que você finge que não ouve, um único quadro da webcam é assaltado por seis ramos distintos da matemática aplicada:

```mermaid
flowchart LR
    Cam["1. Óptica & Codificação\nYUYV 4:2:2 vs MJPEG DCT 8×8\ncamera.py"] --> CV["2. Álgebra Linear\nPermutação BGR↔RGB · Espelho O(2)\ncamera.py · tracker.py"]
    CV --> MP["3. Visão Projetiva\nBlazePalm + 21 Pontos 3D\nP³ → P² Perspectiva Fraca"]
    MP --> Norm["4. Geometria Invariante à Escala\nQuociente da Palma · Lei dos Cossenos\ngestures.py"]
    Norm --> Topo["5. Cones & Rastreamento Angular\nÂncoras de Recuo · Acúmulo Angular\ngestures.py"]
    Norm --> DSP["6. DSP & Teoria de Controle\nEMA IIR Variante · Schmitt Trigger\nQuantizador ΣΔ · mouse_*.py"]
```

Passa um café forte e vamos dissecar o monstro.

---

## 1. OpenCV: Quadros como Tensores, Física de Banda USB e Determinantes de Reflexão

### 1.1 O Feed da Sua Webcam É Só um Tensor 3D Gigante (Com Ressaca dos Anos 90)
Quando `cv2.VideoCapture.read()` ([`camera.py`](../../../src/hand_mpris/camera.py)) captura um quadro, o OpenCV entrega ao Python um tensor NumPy contíguo:

$$
\mathbf{I} \in \{0, 1, \dots, 255\}^{H \times W \times 3}
$$

Cada pixel na linha $y \in [0, H-1]$, coluna $x \in [0, W-1]$ é um vetor $\mathbf{p}_{y,x} \in \mathbb{R}^3$. Graças a uma ressaca de 30 anos de bitmaps do Windows 3.1 que se recusa a passar, o OpenCV insiste em guardar os pixels ao contrário como $(B, G, R)^\top$, enquanto o MediaPipe vive no milênio atual e exige $(R, G, B)^\top$.

Por isso, em todo santo quadro, [`tracker.py`](../../../src/hand_mpris/tracker.py) faz terapia de casal com `cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)` — aplicando a **matriz de permutação ortogonal involutiva** $3 \times 3$:

$$
\mathbf{P} = \begin{pmatrix} 0 & 0 & 1 \\ 0 & 1 & 0 \\ 1 & 0 & 0 \end{pmatrix}, \qquad \mathbf{P}^\top = \mathbf{P}^{-1} = \mathbf{P}, \qquad \mathbf{P}^2 = \mathbf{I}_3, \qquad \det(\mathbf{P}) = -1
$$

Seus autovalores são $\{+1, +1, -1\}$: o verde fica na paz absoluta (autovetor $(0,1,0)^\top$), a diagonal de tons de cinza não está nem aí (autovetor $(1,0,1)^\top$), e o eixo vermelho-azul leva uma cambalhota violenta (autovetor $(1,0,-1)^\top$). Trocar BGR $\leftrightarrow$ RGB duas vezes é literalmente o operador identidade — o que é reconfortante, considerando que metade de todos os bugs de OpenCV na história da humanidade consiste em esquecer se você trocou uma ou duas vezes e transformar todo mundo em Smurf.

### 1.2 Por Que o `YUYV` Transforma Sua Webcam HD Numa Câmera de Segurança de 1998
Já se perguntou por que uma webcam 720p perfeitamente decente despenca do nada para um slideshow deprimente de 10 FPS no Linux se você esquecer de negociar `MJPEG`? Não, não é o Python sendo "lento". É **aritmética de largura de banda** rindo da sua cara.

Em [`camera.py`](../../../src/hand_mpris/camera.py), o Hand MPRIS interroga diretamente o **V4L2** no Linux (`VIDIOC_ENUM_FMT`, `VIDIOC_ENUM_FRAMESIZES`, `VIDIOC_ENUM_FRAMEINTERVALS`) e o **DirectShow** no Windows (`CAP_DSHOW`) para o driver não te empurrar **`YUYV`/`YUY2`** na surdina quando **`MJPEG`** está dando sopa logo ali:

**`YUYV` / `YUY2` (4:2:2 Sem Compressão)** soca dois pixels vizinhos em 4 bytes: $[Y_0,\; U,\; Y_1,\; V] \Rightarrow 16\text{ bits/pixel}$ ($2\text{ bytes/pixel}$). A mangueira bruta de bits exigida pelo cabo é:

$$
B_{\text{YUYV}} = W \cdot H \cdot 2 \cdot f_{\text{fps}} \cdot 8 \text{ bits/s}
$$

Jogue $1280 \times 720$ a $30\text{ FPS}$ nessa conta:

$$
B_{\text{YUYV}} = 1280 \times 720 \times 2 \times 30 \times 8 = 442{,}368{,}000\text{ bits/s} \approx 442.4\text{ Mbps}
$$

Agora olhe o teto de um **único endpoint isócrono de alta largura de banda USB 2.0** — a faixa específica de streaming onde webcams UVC padrão pagam aluguel (não confunda isso com todo modo de transferência USB 2.0; transferências *bulk* e agendamentos com múltiplos endpoints jogam com outras regras). Um único endpoint isócrono de alta banda trafega no máximo $3 \times 1024 = 3072\text{ bytes}$ por microframe de $125\;\mu\text{s}$ ($8000\text{ microframes/s}$):

$$
B_{\text{USB 2.0 1-EP iso}} = 3072 \times 8000 \times 8 = 196.6\text{ Mbps} \quad (\approx 24.58\text{ MB/s})
$$

Um único quadro `YUYV` de $1280\times720$ pesa $1.843\text{ MB}$, então um único duto isócrono UVC trava o `YUYV` em $\lfloor 24.576 / 1.843 \rfloor \approx 13\text{ FPS}$ — que o firmware da câmera arredonda piedosamente para baixo para **10 FPS** (e cinematográficos **5 FPS** em 1080p!). Você pode reescrever o app em Assembly artesanal que aquele endpoint isócrono USB 2.0 ainda vai sorrir de canto e te entregar 10 quadros por segundo.

**`MJPEG` (Compressão por Transformada Discreta de Cosseno 2D)** fatia cada canal em blocos $8 \times 8$ e projeta cada bloco na **base ortonormal 2D DCT-II de cossenos**:

$$
F(u, v) = \frac{1}{4}\,C(u)\,C(v)\sum_{x=0}^{7}\sum_{y=0}^{7} f(x, y)\cos\!\left[\frac{(2x+1)u\pi}{16}\right]\cos\!\left[\frac{(2y+1)v\pi}{16}\right]
$$

com $C(0) = 1/\sqrt{2}$ e $C(k) = 1$ para $k \in \{1,\dots,7\}$. Quantizar $\hat{F}(u,v) = \mathrm{round}(F(u,v)/Q(u,v))$ incinera impiedosamente o ruído de alta frequência do sensor (e os detalhes dos seus poros — de nada!) mantendo a silhueta da mão nítida, atingindo **compressão de 10:1 a 15:1** ($\sim 30\text{–}45\text{ Mbps}$ em 720p30) e trazendo de volta os lisíssimos **30 FPS**.

Depois que o OpenCV decodifica `YUYV` ou `MJPEG` para YCbCr, ele arrasta luminância/crominância de volta para RGB via **transformação afim BT.601**:

$$
\begin{pmatrix} R \\ G \\ B \end{pmatrix} = \begin{pmatrix} 1 & 0 & 1.402 \\ 1 & -0.344136 & -0.714136 \\ 1 & 1.772 & 0 \end{pmatrix} \begin{pmatrix} Y \\ C_b - 128 \\ C_r - 128 \end{pmatrix}
$$

### 1.3 Espelhamento, Teoria de Grupos e o Sinal de Menos Mais Mesquinho do Código
Quando `mirror_video = True`, [`camera.py`](../../../src/hand_mpris/camera.py) inverte a imagem horizontalmente com `cv2.flip(frame, 1)`:

$$
\begin{pmatrix} x' \\ y' \\ 1 \end{pmatrix} = \underbrace{\begin{pmatrix} -1 & 0 & W - 1 \\ 0 & 1 & 0 \\ 0 & 0 & 1 \end{pmatrix}}_{\mathbf{T}_{\text{mirror}}} \begin{pmatrix} x \\ y \\ 1 \end{pmatrix}
$$

Encare a submatriz linear $2 \times 2$ dada por $\mathbf{M} = \mathrm{diag}(-1, 1)$. Seu determinante é:

$$
\det(\mathbf{M}) = -1 \implies \mathbf{M} \in O(2) \setminus SO(2)
$$

Trata-se de uma **reflexão que inverte orientação** — o equivalente matemático de calçar o pé esquerdo do tênis no pé direito e agir com naturalidade. Qualquer pessoa que já sobreviveu à álgebra linear sabe o que uma transformação que inverte orientação faz com um produto vetorial 2D:

$$
(\mathbf{M}\mathbf{u}) \times (\mathbf{M}\mathbf{v}) = \det(\mathbf{M})\,(\mathbf{u} \times \mathbf{v}) = -(\mathbf{u} \times \mathbf{v})
$$

Esse **único sinal de menos mesquinho** fez *gaslighting* em duas funcionalidades distintas até ser pego no flagra:
1. **Lateralidade Esquerda vs. Direita** ([`tracker.py`](../../../src/hand_mpris/tracker.py)): o `HandLandmarker` do MediaPipe parte do princípio de que você ama selfies espelhadas ($\mathbf{M}$ aplicada). Desligue `mirror_video` e a quiralidade inverte — por isso `normalize_handedness()` multiplica a quiralidade por $-1$ (trocando `"Left"` $\leftrightarrow$ `"Right"`) para o Air-Mouse de duas mãos não te convencer de que você esqueceu com qual mão escreve.
2. **Sinal do Volume Circular** ([`gestures.py`](../../../src/hand_mpris/gestures.py)): o espelhamento transforma um giro físico horário em varredura angular negativa no espaço da imagem — que foi exatamente como a v0.3.0 girou seu botão de volume imaginário ao contrário só pra dar emoção à vida (mais detalhes na Seção 5!).

### 1.4 Overlays Translúcidos via Combinação Convexa
Aquelas etiquetas translúcidas estilosas do HUD e o anel de contagem regressiva do Modo Foto em [`overlay.py`](../../../src/hand_mpris/ui/overlay.py) usam `cv2.addWeighted`, que nada mais é que uma combinação convexa metida a chique para uma pílula lavanda flutuante posar de moderna em cima da sua cara:

$$
\mathbf{I}_{\text{out}} = \alpha\,\mathbf{I}_{\text{overlay}} + (1 - \alpha)\,\mathbf{I}_{\text{canvas}}, \qquad \alpha \in [0, 1]
$$

---

## 2. Geometria Projetiva ($\mathbb{P}^3 \to \mathbb{P}^2$) e o Álibi da Unidade-Palma

### 2.1 Como o MediaPipe Achata Sua Mão 3D Num Sensor 2D
Sua webcam obedece à clássica **projeção de câmera pinhole** $\mathbb{P}^3 \to \mathbb{P}^2$. Uma articulação 3D $\mathbf{X}_i = (X_i, Y_i, Z_i)^\top$ em coordenadas da câmera é esmagada pela matriz intrínseca $\mathbf{K}$ até virar pixels $(u_i, v_i)$:

$$
\tilde{\mathbf{u}}_i = \begin{pmatrix} f_x & 0 & c_x \\ 0 & f_y & c_y \\ 0 & 0 & 1 \end{pmatrix} \begin{pmatrix} X_i \\ Y_i \\ Z_i \end{pmatrix} \implies u_i = f_x \frac{X_i}{Z_i} + c_x, \quad v_i = f_y \frac{Y_i}{Z_i} + c_y
$$

A rede neural do MediaPipe (detector de ROI BlazePalm + CNN de regressão 3D de 21 pontos-chave) devolve coordenadas normalizadas para até 2 mãos:

$$
p_i = (x_i, y_i, z_i), \qquad x_i = \frac{u_i}{W} \in [0, 1], \quad y_i = \frac{v_i}{H} \in [0, 1] \text{ (apontando pra BAIXO, porque engenheiros gráficos odeiam sanidade cartesiana)}, \quad z_i \text{ relativo ao pulso } (z_0 \approx 0)
$$

```text
          8   12  16  20      ← Pontas dos dedos (Indicador, Médio, Anelar, Mindinho)
          |   |   |   |
          7   11  15  19      ← Articulações DIP
          |   |   |   |
      4   6   10  14  18      ← Articulações PIP (4 = Ponta do Polegar)
       \  |   |   |   |
        3 5---9---13--17      ← Nós MCP (ponte rígida da palma!)
         \ \  |  /   /
          2 \ | /   /
           1 \|/   /
              0               ← Origem no pulso
```

### 2.2 Cancelando Aproximadamente a Distância $Z_0$ (Antes Que um Geômetra Chute a Porta)
Suponha que sua mão flutue a uma profundidade média $Z_0$ da webcam e que sua espessura satisfaça $\Delta Z \ll Z_0$ (**regime de perspectiva fraca / ortográfica escalada**). Em espaço de pixels (assumindo pixels aproximadamente quadrados $f_x \approx f_y = f$), a distância 2D projetada entre dois pontos encolhe inversamente com a profundidade, a menos do erro de perspectiva:

$$
\lVert \mathbf{u}_a - \mathbf{u}_b\rVert_2 = \frac{f}{Z_0}\,\lVert \mathbf{X}_a - \mathbf{X}_b\rVert_{2,xy} + \mathcal{O}\!\left(\frac{\Delta Z}{Z_0^2}\right)
$$

Se colocássemos limiares em pixels brutos, chegar mais perto pra pegar um salgadinho dobraria todas as distâncias e faria o app surtar feito um teremim assombrado. Em vez disso, [`compute_palm_metrics()`](../../../src/hand_mpris/gestures.py) mede a sua mão usando **o próprio esqueleto dela como régua**:

**1. Baricentro Rígido da Palma** (imune ao dobramento dos dedos):

$$
\mathbf{c}_{\text{palm}} = \frac{1}{5} \sum_{i \in \{0, 5, 9, 13, 17\}} (x_i, y_i)
$$

**2. Régua de Referência da Palma** (norma $L_2$ do Pulso $p_0$ ao MCP Médio $p_9$ em coordenadas normalizadas):

$$
S_{\text{palm}} = \max\!\left(\lVert p_9 - p_0\rVert_2,\; 10^{-4}\right)
$$

**3. Normalização por Quociente sob Perspectiva Fraca** (é aqui que vivem todos os limiares do Hand MPRIS!):

$$
\hat{d}(a, b) = \frac{\lVert p_a - p_b \rVert_2}{S_{\text{palm}}} \approx \frac{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}} = \frac{\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}}
$$

Agora, antes que um geômetra projetivo furioso chute a porta empunhando um giz, vamos confessar duas ressalvas honestas:
- **Aproximação de perspectiva fraca**: o cancelamento de profundidade ($1/Z_0$) é **aproximado**, não uma lei divina imutável — enfie a mão a 8 cm de uma lente grande-angular ou incline-a dramaticamente em $Z$ e o escorço de perspectiva te dá um tapa de erro residual $\mathcal{O}(\Delta Z / Z_0)$.
- **Espelho de parque de diversões da razão de aspecto**: como o MediaPipe divide $x_i = u_i / W$ e $y_i = v_i / H$ separadamente, um quadro retangular $16\text{:}9$ estica silenciosamente o $y$ normalizado por um fator $W/H$ em relação a $x$ (assumindo pixels quadrados $f_x \approx f_y$). Assim, $f$ só cancela de forma limpa para a razão euclidiana pura $\lVert \Delta\mathbf{X}_{ab}\rVert_{2,xy} / \lVert \Delta\mathbf{X}_{90}\rVert_{2,xy}$ em quadros quadrados ou ao longo do mesmo eixo — girar a mão da vertical para a horizontal introduz uma leve distorção de razão de aspecto. Onde a isotropia física 2D *realmente* importa (movimento do Air-Mouse Relativo), a Seção 6.4 multiplica explicitamente $\Delta y$ por $H/W$ para desentortar a realidade.

---

## 3. Cinemática dos Dedos: Lei dos Cossenos, Números Mágicos das 2 da Manhã e Resgate 3D

### 3.1 Por Que Razões de Distância Batem Ângulos Brutos (e Onde Acaba a Matemática e Começa o Vodu)
Pegue o triângulo formado por Pulso ($p_0$), articulação PIP ($p_{\text{pip}}$) e Ponta do dedo ($p_{\text{tip}}$), com ângulo interno de dobra $\phi$ na PIP e comprimento de segmento $\ell = \lVert p_{\text{tip}} - p_{\text{pip}}\rVert_2$. Pela **Lei dos Cossenos**:

$$
d_{\text{tip}}^2 = d_{\text{pip}}^2 + \ell^2 - 2\,d_{\text{pip}}\,\ell\cos\phi
$$

- **Dedo estendido** ($\phi \to \pi \implies \cos\phi \to -1$): $d_{\text{tip}} \to d_{\text{pip}} + \ell$, empurrando $d_{\text{tip}} / d_{\text{pip}}$ confortavelmente acima de $1$.
- **Dedo dobrado** ($\phi \lesssim \pi/2 \implies \cos\phi > 0$): $d_{\text{tip}}$ recua para perto ou para dentro de $d_{\text{pip}}$, puxando $d_{\text{tip}} / d_{\text{pip}}$ para perto (ou abaixo) de $1$.

Agora a parte brutalmente honesta: a Lei dos Cossenos nos dá o **álibi geométrico monotônico** que explica por que essa razão separa dedos abertos de dedos fechados — ela **não** demonstra magicamente nenhum dos valores exatos abaixo! Os cortes específicos (`1.12`, `1.02`, `0.45`, `0.35`, `1.15`) em [`classify_hand_pose()`](../../../src/hand_mpris/gestures.py) são **puras heurísticas empíricas**, forjadas no cadinho científico ancestral de ficar abanando a mão pra webcam às 2 da manhã até ela parar de mentir. Juntos, eles montam um **classificador ternário com purgatório `"mid"`** para quadros meio dobrados não piscarem igual luz estroboscópica:

$$
\text{state}(k) = \begin{cases} \text{extended} & \text{se } d_{\text{tip}} > 1.12\,d_{\text{pip}} \;\wedge\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) > 0.45 \\[4pt] \text{curled} & \text{se } d_{\text{tip}} < 1.02\,d_{\text{pip}} \;\vee\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) < 0.35 \;\vee\; d_{\text{tip}} < 1.15\,d_{\text{mcp}} \\[4pt] \text{mid} & \text{caso contrário} \end{cases}
$$

A partir de $E = \#\{\text{extended}\}$ e $C = \#\{\text{curled}\}$ nos 4 dedos (Indicador, Médio, Anelar, Mindinho):
`OPEN` ($E \ge 3, C = 0$) · `CLOSED` ($C \ge 3, E = 0$) · `ONE_FINGER` ($E = 1, C = 3$) · `TWO_FINGERS` ($E = 2, C = 2$).

### 3.2 Salvando o Dedo Apontado de Uma Implosão em Perspectiva
Suponha que você ative corajosamente o **Volume Circular com o Indicador** E o **Assistente de Voz com 1 Dedo** ao mesmo tempo. Ambos usam só o indicador — um apontando **reto pra cima** (Voz), o outro apontando **direto pra lente** como se você estivesse acusando seu notebook de algum crime (Botão de volume).

Incline um dedo indicador de comprimento $L$ em direção à câmera por um ângulo de elevação $\beta \in [0, \pi/2]$ para fora do plano da imagem:

$$
\lVert p_8 - p_5\rVert_{2,xy} = L\cos\beta, \qquad z_5 - z_8 = L\sin\beta
$$

Aponte em cheio pra tela ($\beta \to \pi/2$) e $\cos\beta \to 0$: o comprimento 2D do seu dedo sofre uma **implosão total em perspectiva**, e qualquer detector puramente 2D vai jurar de pés juntos que você está de punho fechado. Enquanto isso $\sin\beta \to 1$, disparando a razão de protrusão 3D em profundidade feito um sinalizador:

$$
r_z = \frac{z_5 - z_8}{S_{\text{palm}}} > 0.25 \qquad \text{ou} \qquad \left(\text{extended} \;\wedge\; r_{\text{up}} = \frac{y_5 - y_8}{S_{\text{palm}}} < 0.45\right)
$$

É assim que o Hand MPRIS diferencia sem suar *"estou girando um botão de volume invisível na cara da câmera"* de *"estou levantando um dedo pra pedir The Killers"*.

---

## 4. Debouncing por Sequência, Cones Direcionais e Física do Recuo

### 4.1 Matando Alucinações com um Filtro de Sequência Consecutiva
Suponha que um quadro nervoso da webcam tenha $p = 0.05$ (5%) de chance de classificar errado a sua pose por um instante. A 30 FPS, sem debouncing você ganharia **1.5 pausas fantasma por segundo** — transformando o Spotify num remix de dubstep involuntário.

[`config.py`](../../../src/hand_mpris/config.py) obriga o classificador a sustentar a mesma história por $N$ quadros consecutivos antes de disparar qualquer coisa:

$$
N(r) = \mathrm{clamp}\!\left(\mathrm{round}\!\left(6 - \frac{r - 0.1}{0.9}\cdot 4\right),\; 2,\; 6\right)
$$

Num universo mágico de livro-texto onde erros de quadro são **independentes e identicamente distribuídos (i.i.d.)**, a responsividade padrão ($N = 4$ quadros $\approx 133\text{ ms}$) esmaga sequências falsas para $p^N$:

$$
P_{\text{i.i.d.}}(\text{sequência falsa}) = (0.05)^4 = 6.25 \times 10^{-6}
$$

No papel, isso transforma **1.5 disparos falsos/segundo** em **~1 a cada 1.5 hora**. **Choque de realidade:** alucinações reais de webcam e MediaPipe *não* são educadamente independentes — elas são **temporalmente correlacionadas** e viajam em bando feito guaxinins (borrão de movimento, autoexposição barata piscando, oclusão parcial ou uma meia-pose estranha durando 3–5 quadros). Como $P(\text{erro}_t \mid \text{erro}_{t-1}) \gg p$, a taxa real em campo é maior que $p^N$; encare $p^N$ como um limite inferior otimista, não como garantia registrada em cartório. Ainda assim, exigir 4 quadros seguidos vaporiza engasgos isolados de 1–2 quadros mantendo uma latência quase imperceptível aos reflexos humanos.

### 4.2 Cones de Aceitação e a Terra de Ninguém Diagonal de $16.9^\circ$
Relativo a uma âncora de mão aberta $\mathbf{a} = (a_x, a_y)$, o deslocamento normalizado é $(\Delta\hat{x}, \Delta\hat{y}) = (\mathbf{c}_{\text{palm}} - \mathbf{a}) / S_{\text{palm}}$. Swipes e volume vertical ficam cercados em dois **cones estritamente disjuntos** em $\mathbb{R}^2$:

$$
\mathcal{C}_{\text{swipe}} = \left\{|\Delta\hat{x}| > 1.3\,|\Delta\hat{y}|\right\} \;\;(\theta \in [-37.6^\circ, +37.6^\circ])
$$

$$
\mathcal{C}_{\text{volume}} = \left\{|\Delta\hat{y}| > 1.4\,|\Delta\hat{x}|\right\} \;\;(\theta \in [54.5^\circ, 125.5^\circ])
$$

Entre $37.6^\circ$ e $54.5^\circ$ existe uma **zona-tampão diagonal de $16.9^\circ$** onde acenos indecisos de braço-miojo vão morrer — assim você nunca pula sua música favorita tentando só aumentar o volume!

```text
                +y (PARA BAIXO na imagem)
                    ▲  Cone de Volume (±35.5°)
                 \  │  /
  Terra de ninguém\ │ /  Terra de ninguém (cunha de 16.9°)
                   \│/
   ◀────────────────┼────────────────▶  Cone de Swipe (±37.6°)
   Próxima (-x)    /│\    Anterior (+x)
                  / │ \
```

- **Limiar de swipe**: $\tau_{\text{swipe}}(s) = 1.35 - \frac{s - 0.1}{0.9}\cdot 0.95 \in [0.40, 1.35]$ unidades de palma.
- **Reancoragem no pico de recuo (wind-up)**: humanos são primatas previsíveis que instintivamente puxam a mão um pouquinho pra *direita* antes de varrer pra *esquerda*. Rastrear a excursão máxima com sinal $\Delta\hat{x}_{\text{peak}}$ e puxar a âncora pro pico de inversão sempre que $|\Delta\hat{x}_{\text{peak}} - \Delta\hat{x}| > 0.14$ garante que seu recuo dramático nunca roube distância do swipe real.
- **Guarda da borda inferior**: qualquer passo de diminuir volume com $c_y \ge 0.85$ é vetado na hora, então largar o braço cansado de volta na mesa não zera o áudio da sua vida.

---

## 5. Volume Circular: Acúmulo Angular e Por Que `acos` É Uma Armadilha

Em [`_check_circular_volume()`](../../../src/hand_mpris/gestures.py#L597-L676), a ponta do seu indicador traça um caminho $\gamma = \{\mathbf{p}_1, \mathbf{p}_2, \dots, \mathbf{p}_m\}$ ao longo de uma janela deslizante de $0.90\text{ s}$.

### 5.1 Rejeitando Tremelique 1D de Cafeína
Primeiro, a caixa delimitadora do rastro precisa provar que o movimento é genuinamente 2D (e não só o seu terceiro espresso vibrando sua mão de lado):

$$
\min(\text{span}_x, \text{span}_y) \ge 0.08\,S_{\text{palm}} \quad\wedge\quad \max(\text{span}_x, \text{span}_y) \ge 0.20\,S_{\text{palm}}
$$

O ponto médio $\mathbf{c}_{\text{dial}} = \left(\frac{x_{\min}+x_{\max}}{2}, \frac{y_{\min}+y_{\max}}{2}\right)$ vira a origem flutuante de um botão de volume invisível suspenso no meio do ar.

### 5.2 Acúmulo Angular Discreto via `atan2(cross, dot)`
Topólogos, abaixem os forcados — ninguém está reivindicando uma Medalha Fields aqui! Sim, a inspiração foi descaradamente emprestada do **número de voltas (winding number)** $\frac{1}{2\pi}\oint_{\gamma} d\theta \in \mathbb{Z}$, que conta voltas completas de uma curva fechada em torno de um ponto fixo. Na vida real, a ponta do seu dedo traça uma **trajetória aberta** e o centro flutuante $\mathbf{c}_{\text{dial}}$ **se move dinamicamente** conforme a janela desliza — portanto, o que o Hand MPRIS realmente calcula é **acúmulo angular discreto com sinal**, não um número de voltas topológico estrito:

$$
\Theta = \sum_{t} \Delta\theta_t
$$

Para vetores radiais consecutivos $\mathbf{v}_1 = \mathbf{p}_{t-1} - \mathbf{c}_{\text{dial}}$ e $\mathbf{v}_2 = \mathbf{p}_t - \mathbf{c}_{\text{dial}}$, combinamos o **produto vetorial escalar 2D** (área orientada do paralelogramo) com o **produto escalar**:

$$
\mathbf{v}_1 \times \mathbf{v}_2 = v_{1x}v_{2y} - v_{1y}v_{2x} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\sin(\Delta\theta_t)
$$

$$
\mathbf{v}_1 \cdot \mathbf{v}_2 = v_{1x}v_{2x} + v_{1y}v_{2y} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\cos(\Delta\theta_t)
$$

$$
\Delta\theta_t = \mathrm{atan2}\!\left(\mathbf{v}_1 \times \mathbf{v}_2,\;\; \mathbf{v}_1 \cdot \mathbf{v}_2\right) \in (-\pi, \pi]
$$

**Por que analistas numéricos têm urticária ao ver `acos(dot / (r1 * r2))`:**

**1.** `acos` joga o **sinal** da rotação direto no lixo — sentido horário e anti-horário viram gêmeos indistinguíveis.

**2.** Olhe a derivada de $\arccos(u)$ para pequenos ângulos entre quadros ($\Delta\theta \to 0 \implies u = \cos\Delta\theta \to 1^-$):

$$
\left|\frac{d}{du}\arccos(u)\right| = \frac{1}{\sqrt{1 - u^2}} = \frac{1}{|\sin\Delta\theta|} \approx \frac{1}{|\Delta\theta|} \xrightarrow{\Delta\theta \to 0} \infty
$$

Seu **número de condição explode pro infinito** bem onde vive o movimento real a 30 FPS! E de brinde, um único soluço inocente de arredondamento IEEE-754 tipo $u = 1.0000000000000002$ explode o Python com `ValueError: math domain error` na pior hora possível.

**3.** Já o $\mathrm{atan2}(y, x)$ segue pleno com gradiente $\lVert \nabla\mathrm{atan2}\rVert_2 = 1/r$ em todo ponto fora do raio de guarda interno ($r_1, r_2 \ge 0.05\,S_{\text{palm}}$).

### 5.3 Rejeição de Glitch, Amortecimento de Reversão e Sensibilidade
- Qualquer teletransporte de um único quadro $|\Delta\theta_t| > 1.35\text{ rad}$ ($\approx 77^\circ$ em 33 ms) é descartado como alucinação do rastreador.
- Inverter o sentido do giro amortece o acumulador na hora ($\Theta \leftarrow 0.45\,\Theta$) pra você conseguir pisar no freio quando estourar o volume sem querer.
- Cada degrau de volume exige $\Delta\theta_{\text{step}}(s) = 4.70 - \frac{s - 0.1}{0.9}\cdot 3.45 \in [72^\circ, 270^\circ]$ de arco varrido.
- Cortesia do determinante mesquinho da Seção 1.3 ($\det = -1$) em conluio com o $+y$ para baixo, girar fisicamente no sentido horário acumula $\Delta\theta_t$ **negativo**:
  - $\Theta \le -\Delta\theta_{\text{step}} \implies$ **Aumentar Volume** (horário ↻)
  - $\Theta \ge +\Delta\theta_{\text{step}} \implies$ **Diminuir Volume** (anti-horário ↺)

---

## 6. DSP do Air-Mouse: Filtros IIR Variantes no Tempo, Schmitt Triggers e Matemática Roubada de DAC $\Sigma\Delta$

### 6.1 A Âncora Baricêntrica Imune à Pinça
Quer um jeito hilário de errar todo botão "X" de fechar janela da internet por 40 pixels? Rastreie a ponta do indicador $p_8$ como cursor virtual e tente dar um clique de pinça — seu indicador mergulha pra baixo pra encontrar o polegar, arrancando o cursor de cima do botão no milissegundo exato do clique. Tragédia clássica de iniciante.

Em vez disso, [`compute_cursor_anchor()`](../../../src/hand_mpris/mouse_gestures.py) prega o ponteiro numa **combinação baricêntrica convexa** de três ossos que estão pouco se lixando pro que as pontas dos seus dedos aprontam:

$$
\mathbf{a}_t = 0.45\,p_5 + 0.35\,p_9 + 0.20\,p_0, \qquad (0.45 + 0.35 + 0.20 = 1)
$$

Como $p_5$ (nó do indicador), $p_9$ (nó do dedo médio) e $p_0$ (pulso) formam um triângulo planar quase rígido, seu cursor fica cravado no alvo enquanto as pontas dos dedos fazem a pinça discretamente lá embaixo feito ninjas.

### 6.2 Filtro Passa-Baixas IIR Adaptativo à Velocidade (Confissões no Domínio Z!)
Se o ganho de suavização $\alpha \in (0, 1)$ fosse **constante**, uma média móvel exponencial $\hat{\mathbf{p}}_n = \alpha\,\mathbf{a}_n + (1 - \alpha)\,\hat{\mathbf{p}}_{n-1}$ seria um comportado **filtro passa-baixas IIR (Resposta ao Impulso Infinita) de 1ª ordem** linear e invariante no tempo (LIT), com função de transferência no domínio Z:

$$
H(z) = \frac{\hat{P}(z)}{A(z)} = \frac{\alpha}{1 - (1 - \alpha)z^{-1}}
$$

Na taxa de amostragem $f_s = 30\text{ Hz}$, resolver $|H(e^{j\omega_c})|^2 = \frac{1}{2}$ devolve a frequência de corte exata de $-3\text{ dB}$:

$$
f_c(\alpha) = \frac{f_s}{2\pi}\arccos\!\left(1 - \frac{\alpha^2}{2(1 - \alpha)}\right), \qquad \text{válida para } 0 < \alpha \le 2\sqrt{2} - 2 \approx 0.8284
$$

> **Pegadinha sutil de DSP (gerador grátis de `NaN`!):** Tente jogar $\alpha > 2\sqrt{2} - 2 \approx 0.8284$ nessa fórmula e $1 - \frac{\alpha^2}{2(1-\alpha)}$ despenca abaixo de $-1$, invocando um `NaN` direto do plano complexo! Fisicamente, o ganho do filtro $|H(e^{j\omega})|$ permanece acima de $1/\sqrt{2}$ ($-3\text{ dB}$) até a frequência de Nyquist ($f_s/2 = 15\text{ Hz}$), então um corte exato de $-3\text{ dB}$ simplesmente **não existe abaixo de Nyquist**.

Claro que um $\alpha$ fixo te obriga a escolher entre **tremelique de cursor movido a espresso triplo** ou **atraso em consistência de melado**. Então [`MouseGestureTracker`](../../../src/hand_mpris/mouse_gestures.py) trapaceia adaptando $\alpha$ a cada quadro pela velocidade instantânea da mão $v_t = \lVert \mathbf{a}_t - \hat{\mathbf{p}}_{t-1}\rVert_2$:

$$
\alpha_{\text{base}}(\sigma) = 0.85 - 0.71\,\sigma, \qquad \alpha(v_t) = \mathrm{clamp}\!\left(\alpha_{\text{base}}(\sigma) + \min(0.55,\; 9.0\,v_t),\;\; 0.10,\;\; 0.95\right)
$$

Transparência total: como $\alpha(v_t)$ muda em todo quadro, o filtro em execução é **variante no tempo** (e não linear em $\mathbf{a}_t$), então a $H(z)$ acima é um **retrato instantâneo de coeficiente congelado** — a ficção educada que engenheiros de DSP contam a si mesmos pra manter a sanidade quando os polos saem correndo pelo círculo unitário. Congelar $\alpha$ em três velocidades ($f_s = 30\text{ Hz}$) ainda resume bem a ópera:
- **Mirando num botãozinho de fechar minúsculo** ($\sigma = 1.0, v_t \approx 0 \implies \alpha = 0.14$): $f_c \approx 0.72\text{ Hz}$ — **esmaga tremor manual de 8–15 Hz em $\sim 20\text{–}22.5\text{ dB}$**!
- **Passeando casualmente pela tela** ($\sigma = 0.55, v_t \approx 0 \implies \alpha = 0.46$): $f_c \approx 3.04\text{ Hz}$ — calmo e civilizado.
- **Chicotada violenta cruzando dois monitores** ($v_t \ge 0.06 \implies \alpha \to 0.95 > 0.8284$): nenhum corte de $-3\text{ dB}$ abaixo de Nyquist (até $15\text{ Hz}$ perde $< 0.9\text{ dB}$!), e o polo $z = 1 - \alpha = 0.05$ abraça a origem — **praticamente zero lag**.

### 6.3 Histerese de Schmitt Trigger e Rolagem 2D com Duas Mãos
As distâncias de pinça são normalizadas pela palma: $r_{\text{left}} = \hat{d}(p_4, p_8)$ e $r_{\text{right}} = \hat{d}(p_4, p_{12})$. Um limiar único daria cliques duplos feito um telégrafo possuído sempre que seus dedos pairassem quase encostando, então prendemos pontas de dedos indecisas num **Schmitt trigger** de eletrônica analógica com um fosso de histerese de $38\%$ mais debouncing de 2 quadros:

$$
\tau_{\text{engage}}(s_p) = 0.24 + \frac{s_p - 0.1}{0.9}\cdot 0.24 \in [0.24,\; 0.48], \qquad \tau_{\text{release}} = 1.38\,\tau_{\text{engage}}
$$

```text
  Razão da Pinça r
      │    solto (0)
τ_rel ┼ ─ ─ ─ ─ ─ ─ ─ ─ ┐  ← precisa abrir além de 1.38× pra escapar!
      │   FOSSO DE      │
τ_eng ┼ ─ ─ ─ ─ ┐ HIST. │  ← precisa fechar abaixo de 1.00× pra clicar!
      │         └───────┴── clicado / arrastando (1)
```

E já que uma mão só claramente não era teatral o bastante, o **Modo Rolagem com Duas Mãos** deixa sua mão principal configurada (`Direita` ou `Esquerda`) guiar o ponteiro até você convocar a **mão secundária** e fechar o Schmitt trigger de Polegar + Indicador dela ($r_{\text{sec}} \le \tau_{\text{engage}}$). Nessa transição:
1. Qualquer arrasto ativo na mão principal dispara `LEFT_UP` na boa (pra sua janela do navegador não ficar grudada no cursor pela eternidade).
2. A âncora de movimento zera ($\Delta = 0$ no quadro de transição — zero teleporte).
3. O movimento da mão principal se transforma em passos suaves de rolagem 2D:

$$
\Delta s_x = +(\hat{x}_t - \hat{x}_{t-1})\,g_{\text{scroll}}, \qquad \Delta s_y = -(\hat{y}_t - \hat{y}_{t-1})\,g_{\text{scroll}}
$$

### 6.4 Isotropia de Razão de Aspecto e Mapeamento Afim de Tela
**Modo Trackpad Relativo**: lembra do espelho de parque de diversões $16\text{:}9$ da Seção 2.2? Multiplicar $\Delta y$ por $H/W$ restaura **movimento físico isotrópico**, para que desenhar um círculo no ar desenhe de fato um círculo na tela em vez de uma batata amassada:

$$
\Delta x_{\text{px}} = \Delta\hat{x}\cdot G(s), \qquad \Delta y_{\text{px}} = \Delta\hat{y}\cdot G(s)\cdot\frac{H}{W}
$$

**Mapeamento Absoluto de Tela**: estica afimmente o retângulo confortável interno $[m, 1-m]^2$ ($m \in [0.05, 0.30]$) sobre a área de trabalho virtual de 16 bits $[0, 65535]^2$ pra você não deslocar o ombro tentando alcançar a barra de tarefas:

$$
A_x = \mathrm{round}\!\left(65535\cdot\mathrm{clamp}\!\left(\frac{\hat{x} - m}{1 - 2m},\; 0,\; 1\right)\right)
$$

### 6.5 Roubando Matemática de DAC Audiófilo pro Seu Mouse: Quantização $\Sigma\Delta$ de 1ª Ordem
Nosso exagero descarado favorito mora em [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py). Mouses virtuais de sistema operacional (`evdev.UInput`, Win32 `SendInput`) só entendem **inteiros** ($\mathbb{Z}$). Empurre a mão devagarinho a $+0.4\text{ px/quadro}$ e o arredondamento ingênuo te entrega:

$$
\mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0 \dots \quad (\text{o cursor atinge quietude zen para sempre})
$$

Então o `MouseInputController` surrupia um **quantizador sigma-delta ($\Sigma\Delta$) de 1ª ordem com realimentação de erro** direto de DACs hi-fi e roda nos quatro eixos (`_rem_dx`, `_rem_dy`, `_rem_scroll_x`, `_rem_scroll_y`). Partindo de $e_0 = 0$, cada quadro acumula a soma pré-quantização $u_t$, arredonda para um inteiro $n_t$ e guarda o resíduo pós-quantização $e_t \in [-0.5, 0.5]$ para o próximo:

$$
u_t = e_{t-1} + \delta_t, \qquad n_t = \mathrm{round}(u_t), \qquad e_t = u_t - n_t
$$

Rearranjando, temos $n_t = \delta_t + e_{t-1} - e_t$. Aplicando a Transformada Z nos dois lados (com $e_0 = 0$), aparece a **Função de Transferência de Ruído (NTF)** exata atuando sobre o resíduo $e_t$:

$$
N(z) = \Delta(z) + \underbrace{(z^{-1} - 1)}_{\text{NTF}(z)}\,E(z)
$$

Avalie $\text{NTF}(z)$ em DC ($z = 1$, isto é, a **posição acumulada do ponteiro**):

$$
\text{NTF}(1) = 1^{-1} - 1 = 0 \implies \left|\sum_{t=1}^{K} n_t - \sum_{t=1}^{K} \delta_t\right| = |e_0 - e_K| = |e_K| \le 0.5\text{ px PARA SEMPRE!}
$$

O ruído de quantização é enxotado de DC e despejado lá em Nyquist — sim, nós literalmente implantamos modelagem espectral de ruído de áudio hi-fi para você rolar memes com maciez a $0.4$ pixels por quadro.

---

## 7. Cola Rápida para Outros Nerds de Matemática (e Revisores Pedantes)

| Subsistema | Maquinário Matemático Central | Onde Mora |
| :--- | :--- | :--- |
| **Cor & Banda** | Permutação ortogonal $\mathbf{P}^2=\mathbf{I}_3$; afim BT.601; limite iso 1-EP USB 2.0 vs. DCT-II $8\times8$ | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **Espelho & Quiralidade** | Reflexão ortogonal imprópria $\mathbf{M}\in O(2)\setminus SO(2)$, $\det(\mathbf{M}) = -1$ | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **Invariância à Escala** | Quociente sob perspectiva fraca $\hat{d} = \lVert p_a - p_b\rVert_2 / \lVert p_9 - p_0\rVert_2$ (cancelamento aprox. de $1 / Z_0$; atento à razão de aspecto) | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Dedos & Profundidade 3D** | Álibi da Lei dos Cossenos + banda morta empírica das 2h + razão $z$ $r_z = (z_5 - z_8)/S_{\text{palm}}$ contra colapso $\cos\beta$ | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Debouncer & Cones** | Filtro de sequência consecutiva (limite inferior i.i.d. $p^N$) + cones disjuntos ($\pm 37.6^\circ$, $\pm 35.5^\circ$, folga de $16.9^\circ$) | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Volume Circular** | Acúmulo angular discreto via $\mathrm{atan2}(\mathbf{v}_1 \times \mathbf{v}_2,\; \mathbf{v}_1 \cdot \mathbf{v}_2)$ bem-condicionado | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Filtro do Cursor & Pinça** | Âncora baricêntrica; IIR variante no tempo ($H(z)$ de $\alpha$ congelado, $-3\text{ dB}$ para $\alpha \le 0.828$); Schmitt trigger ($1.38\times$) | [`mouse_gestures.py`](../../../src/hand_mpris/mouse_gestures.py) |
| **Sub-Pixel / Rolagem** | Quantizador $\Sigma\Delta$ de 1ª ordem com $\text{NTF}(z) = z^{-1} - 1$ (zero deriva em DC!) | [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py) |

*Tudo isso só pra pausar o Spotify do sofá. De nada.* 🛋️✨
