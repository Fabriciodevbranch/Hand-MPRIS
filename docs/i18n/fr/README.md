<div align="center">

🌐 **Langues :** [English](../../../README.md) · [Português (BR)](../pt-br/README.md) · [Español](../es/README.md) · [Deutsch](../de/README.md) · **Français** · [日本語](../ja/README.md) · [中文](../zh/README.md) · [Русский](../ru/README.md)

# Hand MPRIS

### Contrôlez votre ordinateur sans même le toucher.

**v1.1.1 · Open source · Linux & Windows · Confidentialité d'abord & Accessible** *(macOS prévu)*

[![CI](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml/badge.svg)](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Fabriciodevbranch/Hand-MPRIS?color=7E57C2)](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-7E57C2.svg)](../../../LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3B82F6.svg)](https://www.python.org/)

<br />

<img src="../../screenshots/demo.gif" alt="Démonstration de Hand MPRIS : tableau de bord grand écran, carte État audio et médias en direct, jauge de volume circulaire, assistant vocal à 1 doigt, souris virtuelle à deux mains avec défilement X/Y et 5 thèmes interchangeables" width="800" />

</div>

---

### Tout ce que vous pouvez faire d'un simple geste de la main

- **Contrôle gestuel et état média en direct** — Fermez la main pour mettre en pause, ouvrez-la pour lancer la lecture, glissez vers la gauche ou la droite pour changer de piste et déplacez la main vers le haut ou le bas (ou tracez des cercles avec l'index) pour régler le volume sur Spotify, Chrome, Edge, Firefox, VLC et **Spotify Web Connect**. Suivez la lecture en cours directement dans la carte **Audio & Media Status** de l'application avec pochette d'album, barre de progression, commandes cliquables et jauge de volume circulaire lumineuse.
- **Commandes vocales** — Levez 1 doigt pour parler naturellement dans **8 langues** (portugais, anglais, espagnol, allemand, français, japonais, chinois, russe) avec détection automatique hors ligne grâce à Whisper en local. Lancez des artistes sur YouTube Music, ouvrez des vidéos YouTube ou n'importe quel site web, recherchez sur Google ou pilotez la lecture — puis levez **2 doigts** pour fermer uniquement les onglets ouverts par Hand MPRIS.
- **Souris virtuelle à deux mains et retardateur photo** *(modes expérimentaux optionnels)* — Choisissez votre **main principale (droite ou gauche)** pour un contrôle fluide de la souris virtuelle (cercle Pouce + Index = clic gauche / glisser-déposer, Pouce + Majeur = clic droit) et **pincez Pouce + Index de la main secondaire** pour transformer votre main principale en une **molette de défilement 2D X & Y** fluide. Ou passez en **Mode Capture Photo** pour un compte à rebours mains libres avec sauvegarde classée par date dans votre dossier Images.

---

## Confidentialité et accessibilité dès la conception

Une application qui utilise votre **webcam, votre microphone et les entrées système** doit mériter votre confiance dès la première ligne de code :

- **Vision 100 % locale et zéro télémétrie** — Chaque image de la webcam est traitée strictement en mémoire sur votre PC via MediaPipe. Aucune image, vidéo, donnée analytique ou télémétrie de plantage ne quitte jamais votre machine. Coupez l'interrupteur principal et le matériel de votre caméra est libéré immédiatement (la LED de la caméra s'éteint).
- **Reconnaissance vocale hors ligne** — Activez **Auto-Detect Language (Local Whisper)** pour transcrire votre voix dans 8 langues entièrement hors ligne sur votre processeur — aucun compte IA dans le cloud ni aucune clé API requis.
- **Pont navigateur localhost renforcé** — L'extension navigateur compagnon optionnelle communique strictement avec `127.0.0.1:38471`, avec vérification d'en-tête `Host` contre le DNS rebinding, validation d'`Origin` réservée aux extensions (aucun CORS générique `*`), contrôle strict des URL `http(s)` et fermeture limitée aux onglets suivis (vos propres onglets ne sont jamais touchés).
- **Confort mains libres et accessibilité** — Pensé pour un contrôle sans contact depuis un bureau, une cuisine, un canapé ou un usage d'assistance : gestes doux, souris virtuelle à deux mains pour gauchers ou droitiers avec défilement X/Y, pilotage vocal de la lecture, sensibilité/anti-rebond configurables et **5 thèmes reposants pour les yeux** (dont Olive & Soft Purple et Twilight Dark).

---

## Installation rapide

### Option 1 : Téléchargements autonomes *(Recommandé — sans installation de Python)*
Téléchargez la dernière archive précompilée sur **[GitHub Releases](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)** :
- **Windows (10 & 11)** : Téléchargez `hand-mpris-windows-x64.zip`, extrayez l'archive et lancez **`HandMPRIS.exe`**.
- **Linux (x64)** : Téléchargez `hand-mpris-linux-x64.tar.gz`, extrayez l'archive et exécutez **`./hand-mpris`**.

### Option 2 : Installation avec `pip`
```bash
pip install git+https://github.com/Fabriciodevbranch/Hand-MPRIS.git
hand-mpris
```

### Option 3 : Depuis les sources *(Pour le développement)*
<details>
<summary>Afficher les commandes d'installation depuis les sources (Linux &amp; Windows)</summary>

**Linux :**
```bash
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/hand-mpris
```

**Windows (PowerShell) :**
```powershell
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\hand-mpris
```

*(Sous Linux, assurez-vous que `wireplumber` / `pipewire-bin` et `libportaudio2` sont installés pour la gestion de secours du volume système et la capture vocale.)*

</details>

---

## Hors ligne vs en ligne & téléchargements au premier lancement

Nous tenons à une transparence totale sur ce qui reste sur votre PC et ce qui accède au réseau :

| Fonctionnalité | Exécution hors ligne (locale) | Utilisation réseau (en ligne) |
| :--- | :---: | :--- |
| **Suivi de la main, gestes médias, volume circulaire, souris virtuelle, retardateur photo** | ✅ 100 % | Jamais |
| **Reconnaissance vocale (Détection auto / Whisper local)** | ✅ 100 % | Jamais *(après le téléchargement optionnel du modèle)* |
| **Reconnaissance vocale (Mode langue manuelle)** | — | Envoie un court extrait audio à Google STT via `SpeechRecognition` |
| **Actions vocales de lecture** *(« pause », « suivant », « volume plus »)* | ✅ 100 % | Jamais *(avec Whisper local)* |
| **Recherche vocale média / web** *(« play The Killers », « open R7 », « search … »)* | — | Interroge YouTube Music, YouTube, Wikidata ou Google / DuckDuckGo pour ouvrir le lien demandé dans votre navigateur |
| **Extension navigateur compagnon** | ✅ 100 % | Localhost uniquement (`127.0.0.1:38471`) |

**Téléchargements de modèles au premier lancement et cycle de vie mémoire :**
- **Hand Landmarker (`~7,5 Mo`, requis une seule fois) :** Au premier démarrage (s'il n'est pas déjà inclus localement), Hand MPRIS télécharge `hand_landmarker.task` depuis le stockage Google MediaPipe dans votre dossier local de données applicatives et **impose une vérification de l'empreinte SHA-256 épinglée à chaque initialisation** (pour les fichiers en cache comme pour les fichiers fraîchement téléchargés).
- **Whisper local (`~145 Mo` `base` ou `~460 Mo` `small`, optionnel) :** Téléchargé depuis HuggingFace Hub **uniquement** si vous activez l'Assistant vocal avec **Auto-Detect Language (Local Whisper)**. Whisper se **décharge automatiquement de la RAM dès que le service est désactivé**, et changer la taille du modèle libère le modèle précédent avant de charger le nouveau.

Consultez **[SECURITY.md](SECURITY.md)** pour le hash SHA-256 épinglé et l'architecture de sécurité du pont navigateur.

---

## Fonctionnalités et captures d'écran

<p align="center">
  <img src="../../screenshots/themes_showcase.png" alt="Hand MPRIS v1.1.1 — Tableau de bord grand écran multi-onglets avec les thèmes Lavender, Olive &amp; Soft Purple, Twilight Dark (défilement Air-Mouse à deux mains) et la galerie des 5 thèmes" width="100%" />
</p>

- **Tableau de bord grand écran multi-onglets** : Barre latérale dédiée pour **Home**, **Gestures**, **Air-Mouse**, **Picture**, **Voice**, **Themes**, **Settings** et **About**, avec pastilles d'état en direct en haut (`Webcam`, `MPRIS / Mode`, `Voice`, `FPS`), jauges d'activité gestuelle en direct, journal d'actions horodaté à défilement automatique et télémétrie CPU/RAM.
- **Carte État audio et médias en direct** : Affiche la pochette du titre en cours, le titre et l'artiste, des boutons cliquables Précédent / Lecture-Pause / Suivant, la barre de progression et un anneau de volume circulaire synchronisé avec MPRIS2, PipeWire/PulseAudio ainsi que Windows GSMTC/WASAPI.
- **5 thèmes interchangeables à la volée** : **Lavender** (par défaut), **Soft Pink & White**, **Cozy Blue**, **Olive & Soft Purple** et **Twilight Dark** — propulsés par une interface unifiée **PySide6 (Qt 6)** au rendu identique sous Linux et Windows.
- **Négociation caméra intelligente orientée FPS** : Choisissez **Auto**, **MJPEG** ou **YUYV** (Linux V4L2) / **YUY2** (Windows DirectShow) juste à côté de la résolution — le mode `Auto` négocie directement avec le pilote de votre webcam, privilégiant MJPEG dès que le YUV non compressé bride la résolution ou la cadence d'images.
- **Défilement souris à deux mains** : Sélectionnez la main principale (**Droite** ou **Gauche**) dans les réglages Air-Mouse, puis maintenez un **pincement Pouce + Index de la main secondaire** pour faire défiler en douceur sur les deux axes X et Y avec votre main principale.
- **Extension navigateur intégrée** : Cliquez sur **Voice → Extension Folder** dans l'application pour charger l'extension Chrome/Edge/Firefox fournie afin de fermer des onglets en arrière-plan et contrôler **Spotify Web Connect**.

---

## Fonctionnement (Flux de l'application)

```mermaid
flowchart LR
    Cam["Entrée Webcam\nV4L2 / DirectShow\nAuto · MJPEG · YUYV/YUY2"] --> Track["Suivi MediaPipe 2 Mains\n21 Repères 3D\nSHA-256 Toujours Vérifié"]
    Track --> Router{"Mode Actif\n(GestureService)"}

    Router -->|"Mode Média"| MediaFSM["Reconnaissance Gestuelle\nOuvrir/Fermer · Glisser · Vol\nVolume Circulaire à l'Index"]
    Router -->|"Mode Air-Mouse"| MouseFSM["Souris à Deux Mains\nCurseur & Clics (Principale)\nPincement Secondaire → Scroll 2D"]
    Router -->|"Mode Photo"| PicFSM["Déclencheur Retardateur\nOuverte → Fermée (1–15s)"]

    MediaFSM -->|"Lecture · Pause · Piste · Vol"| OS_Media["Backend Média & Audio\nLinux MPRIS2 / PipeWire\nWindows GSMTC / WASAPI"]
    MediaFSM -->|"Voix 1 Doigt"| Voice["Whisper Local (8 Langues)\nAnalyse d'Intention & Résolveurs\n(Déchargé à l'Arrêt)"]
    MediaFSM -->|"Fermer 2 Doigts"| Bridge["Pont Localhost Durci\n127.0.0.1:38471 · Pile FILO\nExtension Navigateur MV3"]
    Voice -->|"Musique · Vidéo · Site · Recherche"| Bridge
    Voice -.->|"Commandes Vocales Média"| OS_Media
    OS_Media -.->|"Spotify Web Connect"| Bridge

    MouseFSM -->|"ΣΔ Sous-Pixel & Défilement"| OS_Mouse["Sortie Souris Virtuelle\nLinux uinput / xdotool\nWindows Win32 SendInput"]
    PicFSM -->|"Image Brute Propre"| OS_Pic["Dossier Images\nhand_mpris_date/*.jpg"]

    Router -.->|"HUD · Jauges · Journal"| UI["Tableau de Bord PySide6 (5 Thèmes)\nÉtat Média & Anneau Volume"]
    OS_Media -.->|"Lecture en Cours & Volume"| UI
```

*Pour le diagramme complet par threads, la carte des modules et la référence de configuration, consultez [ARCHITECTURE.md](ARCHITECTURE.md) ou ouvrez [docs/architecture.drawio](../../architecture.drawio).*

---

## Feuille de route de distribution

| Distribution | Statut |
| :--- | :--- |
| **GitHub Releases (`.exe` Windows et bundle Linux)** | Automatisé sur les branches `release/*` via [`.github/workflows/release.yml`](../../../.github/workflows/release.yml) |
| **Python Wheel / PyPI (`hand-mpris`)** | Prêt pour wheel (`icon.png` + `browser_extension/` inclus) |
| **Linux AppImage / Snap / AUR / Microsoft Store** | Prévu |
| **macOS** | Prévu pour une future version |

---

## Contribution et documentation

- **[Architecture et référence technique](ARCHITECTURE.md)** — Matrice de compatibilité des plateformes, tableaux complets des gestes (y compris le défilement Air-Mouse à deux mains), diagramme de pipeline Mermaid, architecture de cycle de vie et mémoire v1.1.1, options CLI et clés de configuration.
- **[Les maths de nerd derrière Hand MPRIS](NERD_MATH.md)** — Plongée en profondeur dans les tenseurs et couleurs OpenCV, la bande passante USB YUYV vs DCT MJPEG, la mise à l'échelle en unités de paume en perspective faible, l'accumulation angulaire `atan2(cross, dot)`, le filtrage EMA variable dans le temps et la quantification sous-pixel sigma-delta.
- **[Diagramme d'architecture éditable](../../architecture.drawio)** — À ouvrir directement dans draw.io / diagrams.net.
- **Documentation en 8 langues (`docs/i18n/`)** — Chaque document est disponible en English, Português (BR), Español, Deutsch, Français, 日本語, 中文 et Русский grâce à la barre de sélection `🌐` en haut de chaque page.
- **[Guide de contribution](CONTRIBUTING.md)** — Environnement de développement, tests et liste de contrôle pour les PR.
- **[Journal des modifications](CHANGELOG.md)** · **[Sécurité et confidentialité](SECURITY.md)** · **[Licence MIT](../../../LICENSE)**
