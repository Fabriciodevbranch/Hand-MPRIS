🌐 **Langues :** [English](../../NERD_MATH.md) · [Português (BR)](../pt-br/NERD_MATH.md) · [Español](../es/NERD_MATH.md) · [Deutsch](../de/NERD_MATH.md) · **Français** · [日本語](../ja/NERD_MATH.md) · [中文](../zh/NERD_MATH.md) · [Русский](../ru/NERD_MATH.md)

# Les maths de nerd derrière Hand MPRIS

> *« Attends — vous avez convoqué l'algèbre linéaire, la géométrie projective, l'intégration angulaire, les filtres RII variables dans le temps et les modulateurs sigma-delta de DAC audio dans une appli Python juste pour éviter de bouger votre poignet de 30 cm jusqu'à la barre d'espace ? »*
> — **Exactement. La paresse est mère de la sur-ingénierie, et nous ne regrettons absolument rien.** ☕✋😈

Voici l'autopsie mathématique résolument nerd et légèrement dérangée de **Hand MPRIS**. Absolument chaque équation ci-dessous s'exécute réellement en production — zéro cosplay de manuel scolaire décoratif, zéro fausse lettre grecque pour impressionner les recruteurs, et chaque constante curieusement spécifique correspond directement à [`src/hand_mpris/`](../../../src/hand_mpris/).

---

## 0. Des photons jusqu'à Spotify : le pipeline numérique complet

Avant qu'un geste paresseux du poignet ne zappe un morceau que vous faites semblant de ne pas aimer, une simple image de webcam se fait braquer par six branches distinctes des mathématiques appliquées :

```mermaid
flowchart LR
    Cam["1. Optique & Codage\nYUYV 4:2:2 vs MJPEG DCT 8×8\ncamera.py"] --> CV["2. Algèbre linéaire\nPermutation BGR↔RGB · Miroir O(2)\ncamera.py · tracker.py"]
    CV --> MP["3. Vision projective\nBlazePalm + 21 points 3D\nPerspective faible P³ → P²"]
    MP --> Norm["4. Géométrie invariante d'échelle\nQuotient en unités de paume · Loi des cosinus\ngestures.py"]
    Norm --> Topo["5. Cônes & Suivi angulaire\nAncres d'élan · Accumulation angulaire\ngestures.py"]
    Norm --> DSP["6. Traitement du signal & Automatique\nEMA RII variable · Trigger de Schmitt\nQuantificateur ΣΔ · mouse_*.py"]
```

Prenez un espresso et disséquons le monstre.

---

## 1. OpenCV : images comme tenseurs, physique de bande passante USB et déterminants de réflexion

### 1.1 Votre flux webcam n'est qu'un gros tenseur 3D (avec une gueule de bois des années 90)
Quand `cv2.VideoCapture.read()` ([`camera.py`](../../../src/hand_mpris/camera.py)) capture une image, OpenCV tend à Python un tenseur NumPy contigu :

$$
\mathbf{I} \in \{0, 1, \dots, 255\}^{H \times W \times 3}
$$

Chaque pixel à la ligne $y \in [0, H-1]$, colonne $x \in [0, W-1]$ est un vecteur $\mathbf{p}_{y,x} \in \mathbb{R}^3$. Grâce à une gueule de bois bitmap héritée de Windows 3.1 qui refuse obstinément de décuver depuis 30 ans, OpenCV stocke toujours les pixels à l'envers sous la forme $(B, G, R)^\top$, alors que MediaPipe vit dans le millénaire actuel et exige $(R, G, B)^\top$.

À chaque image, [`tracker.py`](../../../src/hand_mpris/tracker.py) joue donc les conseillers conjugaux avec `cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)` — appliquant la **matrice de permutation orthogonale involutive** $3 \times 3$ :

$$
\mathbf{P} = \begin{pmatrix} 0 & 0 & 1 \\ 0 & 1 & 0 \\ 1 & 0 & 0 \end{pmatrix}, \qquad \mathbf{P}^\top = \mathbf{P}^{-1} = \mathbf{P}, \qquad \mathbf{P}^2 = \mathbf{I}_3, \qquad \det(\mathbf{P}) = -1
$$

Ses valeurs propres sont $\{+1, +1, -1\}$ : le vert reste béatement intact (vecteur propre $(0,1,0)^\top$), la diagonale des niveaux de gris s'en moque royalement (vecteur propre $(1,0,1)^\top$) et l'axe rouge-bleu subit un retournement brutal (vecteur propre $(1,0,-1)^\top$). Échanger BGR $\leftrightarrow$ RGB deux fois revient littéralement à l'opérateur identité — ce qui est rassurant, sachant que la moitié des bugs OpenCV de l'histoire de l'humanité consiste à oublier si on a inversé les canaux une fois ou deux et à transformer tout le monde en Schtroumpfs.

### 1.2 Pourquoi `YUYV` transforme votre webcam HD en caméra de vidéosurveillance de 1998
Vous êtes-vous déjà demandé pourquoi une webcam 720p parfaitement respectable tombe soudainement à un diaporama à 10 FPS à vous briser l'âme sous Linux si vous oubliez de négocier `MJPEG` ? Non, ce n'est pas Python qui est « lent ». C'est **l'arithmétique de bande passante** qui vous rit au nez.

Dans [`camera.py`](../../../src/hand_mpris/camera.py), Hand MPRIS interroge directement **V4L2** sous Linux (`VIDIOC_ENUM_FMT`, `VIDIOC_ENUM_FRAMESIZES`, `VIDIOC_ENUM_FRAMEINTERVALS`) et **DirectShow** sous Windows (`CAP_DSHOW`) pour empêcher votre pilote de vous refourguer en douce du **`YUYV`/`YUY2`** alors que **`MJPEG`** attend juste à côté :

**`YUYV` / `YUY2` (4:2:2 non compressé)** tasse deux pixels voisins dans 4 octets : $[Y_0,\; U,\; Y_1,\; V] \Rightarrow 16\text{ bits/pixel}$ ($2\text{ octets/pixel}$). Le débit brut réclamé sur le câble est :

$$
B_{\text{YUYV}} = W \cdot H \cdot 2 \cdot f_{\text{fps}} \cdot 8 \text{ bits/s}
$$

Injectez $1280 \times 720$ à $30\text{ FPS}$ :

$$
B_{\text{YUYV}} = 1280 \times 720 \times 2 \times 30 \times 8 = 442{,}368{,}000\text{ bits/s} \approx 442.4\text{ Mbps}
$$

Regardez maintenant le plafond d'un **unique point de terminaison isochrone haute bande passante USB 2.0** — la voie de streaming spécifique dans laquelle les webcams UVC standard sont condamnées à payer leur loyer (à ne pas confondre avec tous les modes de transfert USB 2.0 ; les transferts bulk et l'ordonnancement multi-endpoints suivent d'autres règles). Un point de terminaison isochrone haute bande passante transporte au maximum $3 \times 1024 = 3072\text{ octets}$ par microtrame de $125\;\mu\text{s}$ ($8000\text{ microtrames/s}$) :

$$
B_{\text{USB 2.0 1-EP iso}} = 3072 \times 8000 \times 8 = 196.6\text{ Mbps} \quad (\approx 24.58\text{ MB/s})
$$

Une seule image `YUYV` en $1280\times720$ pèse $1.843\text{ MB}$, donc un unique canal isochrone UVC bride physiquement le `YUYV` à $\lfloor 24.576 / 1.843 \rfloor \approx 13\text{ FPS}$ — que le firmware de la caméra arrondit charitablement vers le bas à **10 FPS** (et à un très cinématographique **5 FPS** en 1080p !). Vous pourriez réécrire l'application en assembleur ciselé à la main que ce point de terminaison isochrone USB 2.0 continuerait de sourire narquoisement en vous servant 10 images par seconde.

**`MJPEG` (compression par Transformée en Cosinus Discrète 2D)** découpe chaque canal en blocs $8 \times 8$ et les projette sur la **base orthonormée cosinus DCT-II 2D** :

$$
F(u, v) = \frac{1}{4}\,C(u)\,C(v)\sum_{x=0}^{7}\sum_{y=0}^{7} f(x, y)\cos\!\left[\frac{(2x+1)u\pi}{16}\right]\cos\!\left[\frac{(2y+1)v\pi}{16}\right]
$$

où $C(0) = 1/\sqrt{2}$ et $C(k) = 1$ pour $k \in \{1,\dots,7\}$. La quantification $\hat{F}(u,v) = \mathrm{round}(F(u,v)/Q(u,v))$ incinère impitoyablement le grain haute fréquence du capteur (et les détails de vos pores, de rien) tout en préservant des silhouettes de mains bien nettes — offrant une **compression de 10:1 à 15:1** ($\sim 30\text{–}45\text{ Mbps}$ en 720p30) et restituant un **30 FPS** bien soyeux.

Une fois que OpenCV a décodé `YUYV` ou `MJPEG` en YCbCr, il reconvertit luminance/chrominance en RGB par la **transformation affine BT.601** :

$$
\begin{pmatrix} R \\ G \\ B \end{pmatrix} = \begin{pmatrix} 1 & 0 & 1.402 \\ 1 & -0.344136 & -0.714136 \\ 1 & 1.772 & 0 \end{pmatrix} \begin{pmatrix} Y \\ C_b - 128 \\ C_r - 128 \end{pmatrix}
$$

### 1.3 Effet miroir, théorie des groupes et le signe moins le plus mesquin de toute la base de code
Lorsque `mirror_video = True`, [`camera.py`](../../../src/hand_mpris/camera.py) retourne l'image horizontalement via `cv2.flip(frame, 1)` :

$$
\begin{pmatrix} x' \\ y' \\ 1 \end{pmatrix} = \underbrace{\begin{pmatrix} -1 & 0 & W - 1 \\ 0 & 1 & 0 \\ 0 & 0 & 1 \end{pmatrix}}_{\mathbf{T}_{\text{mirror}}} \begin{pmatrix} x \\ y \\ 1 \end{pmatrix}
$$

Fixez bien la sous-matrice linéaire $2 \times 2$, $\mathbf{M} = \mathrm{diag}(-1, 1)$. Son déterminant vaut :

$$
\det(\mathbf{M}) = -1 \implies \mathbf{M} \in O(2) \setminus SO(2)
$$

C'est une **réflexion inversant l'orientation** — l'équivalent mathématique d'enfiler votre chaussure gauche au pied droit en faisant comme si de rien n'était. N'importe quel algébriste sait ce qu'une application inversant l'orientation inflige à un produit vectoriel 2D :

$$
(\mathbf{M}\mathbf{u}) \times (\mathbf{M}\mathbf{v}) = \det(\mathbf{M})\,(\mathbf{u} \times \mathbf{v}) = -(\mathbf{u} \times \mathbf{v})
$$

Ce **seul signe moins mesquin** a activement fait du gaslighting à deux fonctionnalités distinctes jusqu'à ce qu'on le prenne la main dans le sac :
1. **Latéralité Gauche vs Droite** ([`tracker.py`](../../../src/hand_mpris/tracker.py)) : `HandLandmarker` de MediaPipe suppose que vous adorez les miroirs à selfies ($\mathbf{M}$ appliqué). Désactivez `mirror_video` et la chiralité s'inverse — `normalize_handedness()` multiplie donc la chiralité par $-1$ (en échangeant `"Left"` $\leftrightarrow$ `"Right"`) pour éviter que le mode Air-Mouse à deux mains ne vous persuade soudain que vous avez oublié de quelle main vous écrivez.
2. **Sens de rotation du Volume circulaire** ([`gestures.py`](../../../src/hand_mpris/gestures.py)) : L'effet miroir transforme un sens horaire physique en balayage angulaire négatif dans l'espace image — c'est ainsi que la v0.3.0 a brièvement fait tourner votre bouton de volume imaginaire à l'envers, histoire de pimenter un peu la vie (suite en Section 5 !).

### 1.4 Incrustations translucides par combinaison convexe
Ces élégants badges HUD translucides et l'anneau de compte à rebours du Mode Photo dans [`overlay.py`](../../../src/hand_mpris/ui/overlay.py) utilisent `cv2.addWeighted`, qui n'est qu'une combinaison convexe toute simple pour qu'une pastille lavande flottante ait l'air délicieusement moderne par-dessus votre visage :

$$
\mathbf{I}_{\text{out}} = \alpha\,\mathbf{I}_{\text{overlay}} + (1 - \alpha)\,\mathbf{I}_{\text{canvas}}, \qquad \alpha \in [0, 1]
$$

---

## 2. Géométrie projective ($\mathbb{P}^3 \to \mathbb{P}^2$) et l'alibi de l'unité de paume

### 2.1 Comment MediaPipe aplatit votre main 3D sur un capteur 2D
Votre webcam obéit à la classique **projection du modèle sténopé** $\mathbb{P}^3 \to \mathbb{P}^2$. Une articulation 3D $\mathbf{X}_i = (X_i, Y_i, Z_i)^\top$ en coordonnées caméra est écrasée à travers la matrice intrinsèque $\mathbf{K}$ sur des pixels $(u_i, v_i)$ :

$$
\tilde{\mathbf{u}}_i = \begin{pmatrix} f_x & 0 & c_x \\ 0 & f_y & c_y \\ 0 & 0 & 1 \end{pmatrix} \begin{pmatrix} X_i \\ Y_i \\ Z_i \end{pmatrix} \implies u_i = f_x \frac{X_i}{Z_i} + c_x, \quad v_i = f_y \frac{Y_i}{Z_i} + c_y
$$

Le réseau de neurones de MediaPipe (détecteur de région d'intérêt BlazePalm + CNN de régression 3D à 21 points clés) renvoie des coordonnées normalisées pour un maximum de 2 mains :

$$
p_i = (x_i, y_i, z_i), \qquad x_i = \frac{u_i}{W} \in [0, 1], \quad y_i = \frac{v_i}{H} \in [0, 1] \text{ (pointant vers le BAS, car les ingénieurs graphiques haïssent la santé mentale cartésienne)}, \quad z_i \text{ relatif au poignet } (z_0 \approx 0)
$$

```text
          8   12  16  20      ← Bouts des doigts (Index, Majeur, Annulaire, Auriculaire)
          |   |   |   |
          7   11  15  19      ← Articulations DIP
          |   |   |   |
      4   6   10  14  18      ← Articulations PIP (4 = Bout du pouce)
       \  |   |   |   |
        3 5---9---13--17      ← Phalanges MCP (pont rigide de la paume !)
         \ \  |  /   /
          2 \ | /   /
           1 \|/   /
              0               ← Origine du poignet
```

### 2.2 Annuler approximativement la distance caméra $Z_0$ (avant qu'un géomètre ne défonce la porte)
Supposons que votre main plane à une profondeur moyenne $Z_0$ de la webcam, et que son épaisseur $\Delta Z \ll Z_0$ (**régime de perspective faible / orthographique mis à l'échelle**). En espace pixel (en supposant des pixels à peu près carrés $f_x \approx f_y = f$), la distance 2D projetée entre deux points repères décroît de façon inversement proportionnelle à la profondeur, à l'erreur de perspective près :

$$
\lVert \mathbf{u}_a - \mathbf{u}_b\rVert_2 = \frac{f}{Z_0}\,\lVert \mathbf{X}_a - \mathbf{X}_b\rVert_{2,xy} + \mathcal{O}\!\left(\frac{\Delta Z}{Z_0^2}\right)
$$

Si nous fixions nos seuils gestuels en pixels bruts, vous pencher pour attraper un biscuit doublerait toutes les distances et ferait paniquer l'appli comme un thérémine hanté. À la place, [`compute_palm_metrics()`](../../../src/hand_mpris/gestures.py) mesure votre main en utilisant **son propre squelette comme règle graduée** :

**1. Barycentre rigide de la paume** (insensible à la flexion des doigts) :

$$
\mathbf{c}_{\text{palm}} = \frac{1}{5} \sum_{i \in \{0, 5, 9, 13, 17\}} (x_i, y_i)
$$

**2. Règle de référence de la paume** (norme $L_2$ du poignet $p_0$ à la phalange MCP du majeur $p_9$ en coordonnées normalisées) :

$$
S_{\text{palm}} = \max\!\left(\lVert p_9 - p_0\rVert_2,\; 10^{-4}\right)
$$

**3. Normalisation par quotient en perspective faible** (tous les seuils gestuels de Hand MPRIS vivent ici !) :

$$
\hat{d}(a, b) = \frac{\lVert p_a - p_b \rVert_2}{S_{\text{palm}}} \approx \frac{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\frac{1}{Z_0}\,\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}} = \frac{\sqrt{\left(\frac{f_x}{W}\Delta X_{ab}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{ab}\right)^2}}{\sqrt{\left(\frac{f_x}{W}\Delta X_{90}\right)^2 + \left(\frac{f_y}{H}\Delta Y_{90}\right)^2}}
$$

Maintenant, avant qu'un géomètre projectif furieux ne défonce la porte en brandissant une craie, confessons deux réserves honnêtes :
- **Approximation en perspective faible** : L'annulation de la profondeur ($1/Z_0$) est **approximative**, pas une loi divine de la nature — collez votre main à 8 cm d'un objectif grand-angle ou inclinez-la fortement en $Z$, et le raccourci perspectif vous infligera une erreur résiduelle en $\mathcal{O}(\Delta Z / Z_0)$.
- **Palais des glaces du ratio d'aspect** : Comme MediaPipe divise séparément $x_i = u_i / W$ et $y_i = v_i / H$, une image non carrée en $16\text{:}9$ étire discrètement le $y$ normalisé d'un facteur $W/H$ par rapport à $x$ (à pixels carrés $f_x \approx f_y$). Ainsi, $f$ ne se simplifie proprement en rapport purement euclidien $\lVert \Delta\mathbf{X}_{ab}\rVert_{2,xy} / \lVert \Delta\mathbf{X}_{90}\rVert_{2,xy}$ que sur des images carrées ou le long d'axes identiques — faire pivoter votre main de la verticale à l'horizontale introduit une légère distorsion de ratio d'aspect. Là où une vraie isotropie physique 2D compte *réellement* (le mouvement relatif de l'Air-Mouse), la Section 6.4 multiplie explicitement $\Delta y$ par $H/W$ pour redresser la réalité.

---

## 3. Cinématique des doigts : loi des cosinus, nombres magiques de 2 h du matin et sauvetage 3D

### 3.1 Pourquoi les rapports de distances battent les angles articulaires bruts (et où les maths s'arrêtent pour laisser place au vaudou)
Considérez le triangle formé par le poignet ($p_0$), l'articulation PIP ($p_{\text{pip}}$) et le bout du doigt ($p_{\text{tip}}$), avec un angle interne de flexion $\phi$ à l'articulation PIP et une longueur de segment $\ell = \lVert p_{\text{tip}} - p_{\text{pip}}\rVert_2$. D'après la **loi des cosinus** (théorème d'Al-Kashi) :

$$
d_{\text{tip}}^2 = d_{\text{pip}}^2 + \ell^2 - 2\,d_{\text{pip}}\,\ell\cos\phi
$$

- **Doigt tendu** ($\phi \to \pi \implies \cos\phi \to -1$) : $d_{\text{tip}} \to d_{\text{pip}} + \ell$, ce qui pousse confortablement $d_{\text{tip}} / d_{\text{pip}}$ au-dessus de $1$.
- **Doigt replié** ($\phi \lesssim \pi/2 \implies \cos\phi > 0$) : $d_{\text{tip}}$ se replie vers ou en deçà de $d_{\text{pip}}$, tirant $d_{\text{tip}} / d_{\text{pip}}$ vers (ou sous) $1$.

Place maintenant à la vérité brutale : la loi des cosinus nous fournit **l'alibi géométrique monotone** expliquant pourquoi ce rapport sépare les doigts tendus des doigts repliés — elle ne prouve **absolument pas** par magie les seuils exacts ci-dessous ! Les constantes précises (`1.12`, `1.02`, `0.45`, `0.35`, `1.15`) dans [`classify_hand_pose()`](../../../src/hand_mpris/gestures.py) sont de **pures heuristiques empiriques**, forgées dans l'antique creuset scientifique consistant à agiter maladroitement la main devant une webcam à 2 heures du matin jusqu'à ce qu'elle arrête de mentir. Ensemble, elles forment un **classifieur ternaire doté d'un purgatoire `"mid"`** pour éviter que les images de transition mi-repliées ne clignotent frénétiquement entre deux états :

$$
\text{state}(k) = \begin{cases} \text{extended} & \text{if } d_{\text{tip}} > 1.12\,d_{\text{pip}} \;\wedge\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) > 0.45 \\[4pt] \text{curled} & \text{if } d_{\text{tip}} < 1.02\,d_{\text{pip}} \;\vee\; \hat{d}(p_{\text{tip}}, p_{\text{mcp}}) < 0.35 \;\vee\; d_{\text{tip}} < 1.15\,d_{\text{mcp}} \\[4pt] \text{mid} & \text{otherwise} \end{cases}
$$

À partir de $E = \#\{\text{extended}\}$ et $C = \#\{\text{curled}\}$ sur les 4 doigts (Index, Majeur, Annulaire, Auriculaire) :
`OPEN` ($E \ge 3, C = 0$) · `CLOSED` ($C \ge 3, E = 0$) · `ONE_FINGER` ($E = 1, C = 3$) · `TWO_FINGERS` ($E = 2, C = 2$).

### 3.2 Sauver l'index pointé d'une implosion projective
Supposons que vous activiez courageusement le **Volume circulaire à l'index** ET l'**Assistant vocal à 1 doigt** en même temps. Les deux utilisent un unique index — l'un pointé **droit vers le haut** (Voix), l'autre pointé **droit vers l'objectif** comme si vous accusiez votre ordinateur portable d'un crime (molette de volume).

Inclinez un index de longueur $L$ vers la caméra d'un angle d'élévation $\beta \in [0, \pi/2]$ hors du plan image :

$$
\lVert p_8 - p_5\rVert_{2,xy} = L\cos\beta, \qquad z_5 - z_8 = L\sin\beta
$$

Pointez droit sur l'écran ($\beta \to \pi/2$) et $\cos\beta \to 0$ : la longueur 2D de votre doigt subit une **implosion projective totale**, et tout détecteur purement 2D jurera solennellement que vous fermez le poing. Pendant ce temps, $\sin\beta \to 1$, allumant le ratio de protubérance en profondeur 3D comme une fusée de détresse :

$$
r_z = \frac{z_5 - z_8}{S_{\text{palm}}} > 0.25 \qquad \text{or} \qquad \left(\text{extended} \;\wedge\; r_{\text{up}} = \frac{y_5 - y_8}{S_{\text{palm}}} < 0.45\right)
$$

C'est ainsi que Hand MPRIS distingue sans effort *« je tourne un bouton de volume invisible face à l'écran »* de *« je lève un doigt bien droit pour réclamer The Killers »*.

---

## 4. Anti-rebond par séries consécutives, cônes directionnels et physique de l'élan

### 4.1 Tuer les hallucinations avec un filtre de séries consécutives (Run-Length Streak)
Supposons qu'une image de webcam nerveuse ait une probabilité $p = 0.05$ (5 %) de mal classer momentanément la pose de votre main. À 30 FPS, sans anti-rebond, vous subiriez **1,5 pause fantôme chaque seconde** — transformant Spotify en remix dubstep involontaire.

[`config.py`](../../../src/hand_mpris/config.py) oblige le classifieur à jurer la même pose pendant $N$ images consécutives avant que quoi que ce soit ne se déclenche :

$$
N(r) = \mathrm{clamp}\!\left(\mathrm{round}\!\left(6 - \frac{r - 0.1}{0.9}\cdot 4\right),\; 2,\; 6\right)
$$

Dans un univers magique de manuel scolaire où les erreurs par image seraient **indépendantes et identiquement distribuées (i.i.d.)**, la réactivité par défaut ($N = 4$ images $\approx 133\text{ ms}$) écrase la probabilité de fausse série à $p^N$ :

$$
P_{\text{i.i.d.}}(\text{false streak}) = (0.05)^4 = 6.25 \times 10^{-6}
$$

Sur le papier, cela transforme **1,5 faux déclenchement/seconde** en **~1 toutes les 1,5 heure**. **Retour à la réalité :** les vraies hallucinations de webcam et de MediaPipe ne sont *pas* poliment indépendantes — elles sont **corrélées dans le temps** et voyagent en meute comme des ratons laveurs (flou de mouvement, scintillement d'exposition automatique bon marché, occlusion partielle ou demi-pose bancale qui traîne sur 3 à 5 images). Comme $P(\text{error}_t \mid \text{error}_{t-1}) \gg p$, le taux réel de rafales d'erreurs sur le terrain dépasse $p^N$ ; considérez $p^N$ comme une borne inférieure optimiste, pas comme une déposition sous serment. Malgré tout, une série de 4 images vaporise les pépins isolés de 1 à 2 images tout en paraissant instantanée aux réflexes humains.

### 4.2 Cônes d'acceptation et le no man's land diagonal de $16.9^\circ$
Par rapport à une ancre main ouverte $\mathbf{a} = (a_x, a_y)$, le déplacement normalisé vaut $(\Delta\hat{x}, \Delta\hat{y}) = (\mathbf{c}_{\text{palm}} - \mathbf{a}) / S_{\text{palm}}$. Les glissements horizontaux et le volume vertical sont cloisonnés dans deux **cônes strictement disjoints** de $\mathbb{R}^2$ :

$$
\mathcal{C}_{\text{swipe}} = \left\{|\Delta\hat{x}| > 1.3\,|\Delta\hat{y}|\right\} \;\;(\theta \in [-37.6^\circ, +37.6^\circ])
$$

$$
\mathcal{C}_{\text{volume}} = \left\{|\Delta\hat{y}| > 1.4\,|\Delta\hat{x}|\right\} \;\;(\theta \in [54.5^\circ, 125.5^\circ])
$$

Entre $37.6^\circ$ et $54.5^\circ$ s'étend une **zone tampon diagonale de $16.9^\circ$** où les gestes mous et indécis vont mourir — afin que vous ne zappiez jamais accidentellement votre morceau préféré en essayant d'en monter le volume !

```text
                +y (VERS LE BAS dans l'image)
                    ▲  Cône Volume (±35.5°)
                 \  │  /
  No man's land   \ │ /  No man's land (secteur de 16.9°)
                   \│/
   ◀────────────────┼────────────────▶  Cône Glissement (±37.6°)
   Suivant (-x)    /│\   Précédent (+x)
                  / │ \
```

- **Seuil de glissement** : $\tau_{\text{swipe}}(s) = 1.35 - \frac{s - 0.1}{0.9}\cdot 0.95 \in [0.40, 1.35]$ unités de paume.
- **Ré-ancrage au demi-tour d'élan** : Les humains sont des primates prévisibles qui arment instinctivement la main légèrement vers la *droite* avant de balayer vers la *gauche*. En suivant l'excursion de crête signée $\Delta\hat{x}_{\text{peak}}$ et en recalant l'ancre sur ce pic de demi-tour dès que $|\Delta\hat{x}_{\text{peak}} - \Delta\hat{x}| > 0.14$, votre prise d'élan théâtrale ne vole jamais de distance à votre vrai balayage.
- **Garde du bord inférieur** : Tout palier de volume vers le bas avec $c_y \ge 0.85$ essuie un veto immédiat, pour que reposer votre bras fatigué sur le bureau ne pulvérise pas votre audio à 0 %.

---

## 5. Volume circulaire : accumulation angulaire et pourquoi `acos` est un piège à loups

Dans [`_check_circular_volume()`](../../../src/hand_mpris/gestures.py#L597-L676), le bout de votre index pointé trace une trajectoire $\gamma = \{\mathbf{p}_1, \mathbf{p}_2, \dots, \mathbf{p}_m\}$ sur une fenêtre glissante de $0.90\text{ s}$.

### 5.1 Rejeter les tremblements caféinés en 1D
D'abord, la boîte englobante alignée sur les axes doit prouver que la trace est authentiquement 2D (et pas seulement votre troisième espresso qui fait vibrer votre main latéralement) :

$$
\min(\text{span}_x, \text{span}_y) \ge 0.08\,S_{\text{palm}} \quad\wedge\quad \max(\text{span}_x, \text{span}_y) \ge 0.20\,S_{\text{palm}}
$$

Son point milieu $\mathbf{c}_{\text{dial}} = \left(\frac{x_{\min}+x_{\max}}{2}, \frac{y_{\min}+y_{\max}}{2}\right)$ devient l'origine flottante d'un bouton de volume invisible suspendu en plein air.

### 5.2 Accumulation angulaire discrète via `atan2(cross, dot)`
Topologues, posez les fourches — on ne réclame pas la médaille Fields ici ! Oui, l'inspiration est effrontément empruntée à l'**indice d'enroulement** (*winding number*) $\frac{1}{2\pi}\oint_{\gamma} d\theta \in \mathbb{Z}$, qui compte les tours d'une courbe fermée autour d'un point fixe. Dans la vraie vie, votre doigt décrit une **trajectoire ouverte** et le centre flottant $\mathbf{c}_{\text{dial}}$ **dérive dynamiquement** au fur et à mesure que la fenêtre avance — ce que Hand MPRIS calcule réellement est donc une **accumulation angulaire signée discrète**, et non un indice d'enroulement topologique au sens strict :

$$
\Theta = \sum_{t} \Delta\theta_t
$$

Pour deux vecteurs radiaux consécutifs $\mathbf{v}_1 = \mathbf{p}_{t-1} - \mathbf{c}_{\text{dial}}$ et $\mathbf{v}_2 = \mathbf{p}_t - \mathbf{c}_{\text{dial}}$, on associe le **produit vectoriel scalaire 2D** (aire signée du parallélogramme) au **produit scalaire** :

$$
\mathbf{v}_1 \times \mathbf{v}_2 = v_{1x}v_{2y} - v_{1y}v_{2x} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\sin(\Delta\theta_t)
$$

$$
\mathbf{v}_1 \cdot \mathbf{v}_2 = v_{1x}v_{2x} + v_{1y}v_{2y} = \lVert \mathbf{v}_1\rVert\lVert \mathbf{v}_2\rVert\cos(\Delta\theta_t)
$$

$$
\Delta\theta_t = \mathrm{atan2}\!\left(\mathbf{v}_1 \times \mathbf{v}_2,\;\; \mathbf{v}_1 \cdot \mathbf{v}_2\right) \in (-\pi, \pi]
$$

**Pourquoi les analystes numériques font de l'urticaire dès qu'ils voient `acos(dot / (r1 * r2))` :**

**1.** `acos` jette directement le **signe** de rotation à la poubelle — sens horaire et antihoraire deviennent des jumeaux indiscernables.

**2.** Regardez la dérivée de $\arccos(u)$ pour de petits angles entre deux images ($\Delta\theta \to 0 \implies u = \cos\Delta\theta \to 1^-$) :

$$
\left|\frac{d}{du}\arccos(u)\right| = \frac{1}{\sqrt{1 - u^2}} = \frac{1}{|\sin\Delta\theta|} \approx \frac{1}{|\Delta\theta|} \xrightarrow{\Delta\theta \to 0} \infty
$$

Son **conditionnement explose vers l'infini** pile là où le mouvement à 30 FPS se produit réellement ! Cerise sur le gâteau : un seul hoquet innocent d'arrondi IEEE-754 du genre $u = 1.0000000000000002$ fait exploser Python avec `ValueError: math domain error` au pire moment possible.

**3.** Pendant ce temps, $\mathrm{atan2}(y, x)$ reste parfaitement serein avec un gradient $\lVert \nabla\mathrm{atan2}\rVert_2 = 1/r$ partout en dehors du rayon de garde interne ($r_1, r_2 \ge 0.05\,S_{\text{palm}}$).

### 5.3 Rejet de parasites, amortissement d'inversion de sens et mise à l'échelle de sensibilité
- Toute téléportation sur une seule image $|\Delta\theta_t| > 1.35\text{ rad}$ ($\approx 77^\circ$ en 33 ms) est écartée comme hallucination de suivi.
- Inverser le sens de rotation amortit immédiatement l'accumulateur ($\Theta \leftarrow 0.45\,\Theta$) afin que vous puissiez piler sur les freins quand vous montez accidentellement le volume au-delà des limites supportables par l'oreille humaine.
- Chaque palier de volume exige $\Delta\theta_{\text{step}}(s) = 4.70 - \frac{s - 0.1}{0.9}\cdot 3.45 \in [72^\circ, 270^\circ]$ d'arc balayé.
- Grâce au déterminant de réflexion mesquin de la Section 1.3 ($\det = -1$) ligué avec l'axe $+y$ vers le bas, une rotation physique horaire accumule des $\Delta\theta_t$ **négatifs** :
  - $\Theta \le -\Delta\theta_{\text{step}} \implies$ **Volume +** (sens horaire ↻)
  - $\Theta \ge +\Delta\theta_{\text{step}} \implies$ **Volume −** (sens antihoraire ↺)

---

## 6. Traitement du signal Air-Mouse : filtres RII variables dans le temps, triggers de Schmitt et maths de DAC $\Sigma\Delta$ empruntées

### 6.1 L'ancre barycentrique invariante au pincement
Vous voulez une façon hilarante de rater tous les boutons « X » de fermeture sur Internet à 40 pixels près ? Suivez le bout de l'index $p_8$ pour le curseur virtuel, puis tentez un clic par pincement — votre index plonge tout droit vers votre pouce, arrachant le curseur du bouton à la milliseconde exacte où vous cliquez. Tragédie classique de débutant.

À la place, [`compute_cursor_anchor()`](../../../src/hand_mpris/mouse_gestures.py) cloue le pointeur sur une **combinaison barycentrique convexe** de trois os qui se fichent royalement de ce que font le bout de vos doigts :

$$
\mathbf{a}_t = 0.45\,p_5 + 0.35\,p_9 + 0.20\,p_0, \qquad (0.45 + 0.35 + 0.20 = 1)
$$

Parce que $p_5$ (articulation de l'index), $p_9$ (articulation du majeur) et $p_0$ (poignet) forment un triangle planaire quasi rigide, votre curseur reste figé sur la cible pendant que le bout de vos doigts pince proprement en dessous tels des ninjas furtifs.

### 6.2 Filtre passe-bas RII adaptatif en vitesse (confessions en domaine Z à coefficients figés !)
Si le gain de lissage $\alpha \in (0, 1)$ était **constant**, une moyenne mobile exponentielle $\hat{\mathbf{p}}_n = \alpha\,\mathbf{a}_n + (1 - \alpha)\,\hat{\mathbf{p}}_{n-1}$ serait un aimable **filtre passe-bas linéaire invariant dans le temps (LTI) à réponse impulsionnelle infinie (RII) du premier ordre**, de fonction de transfert en Z :

$$
H(z) = \frac{\hat{P}(z)}{A(z)} = \frac{\alpha}{1 - (1 - \alpha)z^{-1}}
$$

À la fréquence d'échantillonnage $f_s = 30\text{ Hz}$, résoudre $|H(e^{j\omega_c})|^2 = \frac{1}{2}$ donne la fréquence de coupure exacte à $-3\text{ dB}$ :

$$
f_c(\alpha) = \frac{f_s}{2\pi}\arccos\!\left(1 - \frac{\alpha^2}{2(1 - \alpha)}\right), \qquad \text{valide pour } 0 < \alpha \le 2\sqrt{2} - 2 \approx 0.8284
$$

> **Piège subtil de traitement du signal (générateur gratuit de `NaN` !) :** Essayez d'injecter $\alpha > 2\sqrt{2} - 2 \approx 0.8284$ dans cette formule et $1 - \frac{\alpha^2}{2(1-\alpha)}$ plonge sous $-1$, invoquant `NaN` tout droit depuis le plan complexe ! Physiquement, le gain $|H(e^{j\omega})|$ du filtre reste supérieur à $1/\sqrt{2}$ ($-3\text{ dB}$) jusqu'à Nyquist ($f_s/2 = 15\text{ Hz}$), donc une fréquence de coupure exacte à $-3\text{ dB}$ **n'existe tout simplement pas sous Nyquist**.

Bien entendu, un $\alpha$ fixe impose un choix misérable entre **tremblement de curseur sous triple espresso** et **latence façon mélasse**. [`MouseGestureTracker`](../../../src/hand_mpris/mouse_gestures.py) triche donc en adaptant $\alpha$ à chaque image à partir de la vitesse instantanée de la main $v_t = \lVert \mathbf{a}_t - \hat{\mathbf{p}}_{t-1}\rVert_2$ :

$$
\alpha_{\text{base}}(\sigma) = 0.85 - 0.71\,\sigma, \qquad \alpha(v_t) = \mathrm{clamp}\!\left(\alpha_{\text{base}}(\sigma) + \min(0.55,\; 9.0\,v_t),\;\; 0.10,\;\; 0.95\right)
$$

Transparence totale : puisque $\alpha(v_t)$ mute à chaque image, le filtre en fonctionnement est **variable dans le temps** (et non linéaire en $\mathbf{a}_t$), si bien que $H(z)$ ci-dessus constitue un **instantané à coefficients figés** — la fiction polie qu'utilisent les ingénieurs en traitement du signal pour garder leur santé mentale quand les pôles se mettent à sprinter dans le cercle unité. Figer $\alpha$ à trois vitesses ($f_s = 30\text{ Hz}$) raconte tout de même toute l'histoire :
- **Viser au sniper un minuscule bouton de fermeture** ($\sigma = 1.0, v_t \approx 0 \implies \alpha = 0.14$) : $f_c \approx 0.72\text{ Hz}$ — **écrase le tremblement manuel à 8–15 Hz de $\sim 20\text{–}22.5\text{ dB}$** !
- **Survol tranquille** ($\sigma = 0.55, v_t \approx 0 \implies \alpha = 0.46$) : $f_c \approx 3.04\text{ Hz}$ — calme et civilisé.
- **Coup de poignet brutal entre deux écrans** ($v_t \ge 0.06 \implies \alpha \to 0.95 > 0.8284$) : aucune coupure à $-3\text{ dB}$ sous Nyquist (même $15\text{ Hz}$ perd $< 0.9\text{ dB}$ !), et le pôle $z = 1 - \alpha = 0.05$ colle à l'origine — **latence pratiquement nulle**.

### 6.3 Hystérésis à trigger de Schmitt et défilement X/Y à deux mains
Les distances de pincement sont normalisées par la paume : $r_{\text{left}} = \hat{d}(p_4, p_8)$ et $r_{\text{right}} = \hat{d}(p_4, p_{12})$. Un seuil unique déclencherait des doubles-clics façon télégraphe hanté dès que vos doigts frôlent le contact ; on enferme donc les doigts indécis dans un **trigger de Schmitt** issu de l'électronique analogique, avec un fossé d'hystérésis de $38\%$ et un anti-rebond sur 2 images :

$$
\tau_{\text{engage}}(s_p) = 0.24 + \frac{s_p - 0.1}{0.9}\cdot 0.24 \in [0.24,\; 0.48], \qquad \tau_{\text{release}} = 1.38\,\tau_{\text{engage}}
$$

```text
  Ratio de pincement r
      │    relâché (0)
τ_rel ┼ ─ ─ ─ ─ ─ ─ ─ ─ ┐  ← doit dépasser 1.38× pour s'échapper !
      │   FOSSÉ         │
τ_eng ┼ ─ ─ ─ ─ ┐ D'HYST│  ← doit descendre sous 1.00× pour cliquer !
      │         └───────┴── cliqué / glisser (1)
```

Et parce qu'une seule main n'était manifestement pas assez théâtrale, le **Mode Défilement à deux mains** laisse votre main principale configurée (`Right` ou `Left`) diriger le pointeur jusqu'à ce que vous invoquiez votre **main secondaire** et fermiez son trigger de Schmitt Pouce + Index ($r_{\text{sec}} \le \tau_{\text{engage}}$). Lors de cette transition :
1. Tout glisser-déposer actif de la main principale émet proprement `LEFT_UP` (afin que la fenêtre de votre navigateur ne reste pas collée au curseur pour l'éternité).
2. L'ancre de mouvement se réinitialise ($\Delta = 0$ sur l'image de transition — zéro téléportation).
3. Le mouvement de la main principale se métamorphose en crans de défilement 2D fluides :

$$
\Delta s_x = +(\hat{x}_t - \hat{x}_{t-1})\,g_{\text{scroll}}, \qquad \Delta s_y = -(\hat{y}_t - \hat{y}_{t-1})\,g_{\text{scroll}}
$$

### 6.4 Isotropie du ratio d'aspect et mappage écran affine
**Mode Pavé tactile Relatif** : Vous vous souvenez du palais des glaces $16\text{:}9$ de la Section 2.2 ? Multiplier $\Delta y$ par $H/W$ rétablit un **mouvement physique isotrope**, pour que tracer un vrai cercle dans les airs dessine effectivement un cercle plutôt qu'une patate écrasée :

$$
\Delta x_{\text{px}} = \Delta\hat{x}\cdot G(s), \qquad \Delta y_{\text{px}} = \Delta\hat{y}\cdot G(s)\cdot\frac{H}{W}
$$

**Mappage écran Absolu** : Étire de manière affine le cadre intérieur confortable $[m, 1-m]^2$ ($m \in [0.05, 0.30]$) sur le bureau virtuel 16 bits $[0, 65535]^2$ pour que vous n'ayez pas à vous déboîter l'épaule en essayant d'atteindre la barre des tâches :

$$
A_x = \mathrm{round}\!\left(65535\cdot\mathrm{clamp}\!\left(\frac{\hat{x} - m}{1 - 2m},\; 0,\; 1\right)\right)
$$

### 6.5 Voler les maths des DAC audio hi-fi pour votre souris : quantification $\Sigma\Delta$ du 1er ordre
Notre morceau préféré de sur-ingénierie décomplexée réside dans [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py). Les souris virtuelles des OS (`evdev.UInput`, Win32 `SendInput`) ne parlent qu'en **entiers** ($\mathbb{Z}$). Effleurez votre main à $+0.4\text{ px/image}$ et un arrondi naïf vous donne :

$$
\mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0, \quad \mathrm{round}(0.4) = 0 \dots \quad (\text{le curseur atteint la sérénité zen pour l'éternité})
$$

`MouseInputController` vole donc un **quantificateur sigma-delta ($\Sigma\Delta$) du 1er ordre à rétroaction d'erreur** tout droit sorti des DAC audiophiles et le fait tourner sur les quatre axes (`_rem_dx`, `_rem_dy`, `_rem_scroll_x`, `_rem_scroll_y`). En partant de $e_0 = 0$, chaque image accumule la somme pré-quantification $u_t$, arrondit à un entier $n_t$, et met de côté le résidu post-quantification $e_t \in [-0.5, 0.5]$ pour la fois suivante :

$$
u_t = e_{t-1} + \delta_t, \qquad n_t = \mathrm{round}(u_t), \qquad e_t = u_t - n_t
$$

En réarrangeant, on obtient $n_t = \delta_t + e_{t-1} - e_t$. Passez les deux membres à la transformée en Z (avec $e_0 = 0$) pour exposer la **Fonction de Transfert du Bruit (NTF)** exacte agissant sur le résidu $e_t$ :

$$
N(z) = \Delta(z) + \underbrace{(z^{-1} - 1)}_{\text{NTF}(z)}\,E(z)
$$

Évaluez $\text{NTF}(z)$ en continu / DC ($z = 1$, c'est-à-dire la **position cumulée du pointeur**) :

$$
\text{NTF}(1) = 1^{-1} - 1 = 0 \implies \left|\sum_{t=1}^{K} n_t - \sum_{t=1}^{K} \delta_t\right| = |e_0 - e_K| = |e_K| \le 0.5\text{ px POUR TOUJOURS !}
$$

Le bruit de quantification est chassé loin du continu et balancé vers Nyquist — oui, nous avons littéralement déployé des mathématiques de mise en forme du bruit audio hi-fi pour que vous puissiez faire défiler des mèmes en douceur à $0.4$ pixel par image.

---

## 7. Antisèche pour camarades nerds des maths (et relecteurs tatillons)

| Sous-système | Machinerie mathématique centrale | Où ça vit |
| :--- | :--- | :--- |
| **Couleur & bande passante** | Permutation orthogonale $\mathbf{P}^2=\mathbf{I}_3$ ; affine BT.601 ; limite USB 2.0 1-EP iso vs DCT-II $8\times8$ | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **Miroir & chiralité** | Réflexion orthogonale impropre $\mathbf{M}\in O(2)\setminus SO(2)$, $\det(\mathbf{M}) = -1$ | [`camera.py`](../../../src/hand_mpris/camera.py), [`tracker.py`](../../../src/hand_mpris/tracker.py) |
| **Invariance d'échelle** | Quotient en perspective faible $\hat{d} = \lVert p_a - p_b\rVert_2 / \lVert p_9 - p_0\rVert_2$ (annulation approx. $1 / Z_0$ ; conscient du ratio d'aspect) | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Doigts & profondeur 3D** | Alibi de la loi des cosinus + zone morte empirique de 2 h du matin + ratio $z$ $r_z = (z_5 - z_8)/S_{\text{palm}}$ vs effondrement en $\cos\beta$ | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Anti-rebond & cônes** | Filtre de séries consécutives (borne inf. i.i.d. $p^N$) + cônes disjoints ($\pm 37.6^\circ$, $\pm 35.5^\circ$, tampon $16.9^\circ$) | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Volume circulaire** | Accumulation angulaire discrète via $\mathrm{atan2}(\mathbf{v}_1 \times \mathbf{v}_2,\; \mathbf{v}_1 \cdot \mathbf{v}_2)$ bien conditionné | [`gestures.py`](../../../src/hand_mpris/gestures.py) |
| **Filtre curseur & pincement** | Ancre barycentrique ; RII variable dans le temps ($H(z)$ à $\alpha$ figé, $-3\text{ dB}$ pour $\alpha \le 0.828$) ; trigger de Schmitt ($1.38\times$) | [`mouse_gestures.py`](../../../src/hand_mpris/mouse_gestures.py) |
| **Sous-pixel / Défilement** | Quantificateur $\Sigma\Delta$ du 1er ordre avec $\text{NTF}(z) = z^{-1} - 1$ (zéro dérive DC !) | [`mouse_controller.py`](../../../src/hand_mpris/mouse_controller.py) |

*Tout ça, juste pour mettre Spotify en pause depuis le canapé. De rien.* 🛋️✨
