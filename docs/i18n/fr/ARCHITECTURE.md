🌐 **Langues :** [English](../../ARCHITECTURE.md) · [Português (BR)](../pt-br/ARCHITECTURE.md) · [Español](../es/ARCHITECTURE.md) · [Deutsch](../de/ARCHITECTURE.md) · **Français** · [日本語](../ja/ARCHITECTURE.md) · [中文](../zh/ARCHITECTURE.md) · [Русский](../ru/ARCHITECTURE.md)

# Hand MPRIS — Architecture et référence technique

Ce document rassemble la référence technique complète pour les développeurs et utilisateurs avancés : compatibilité des plateformes, tableaux de référence des gestes, diagramme d'architecture et de threads, structure du projet, options CLI et clés de configuration.

---

## Plateformes prises en charge

| Plateforme | Statut | Pile média et volume | Souris virtuelle |
| :--- | :--- | :--- | :--- |
| **Linux** *(Wayland & X11)* | **Pris en charge** | D-Bus MPRIS2 direct (`dbus-next`) + PipeWire (`wpctl`) / PulseAudio (`pactl`) | `evdev.UInput` (`/dev/uinput`) / `xdotool` (X11) |
| **Windows** *(Windows 10 & 11)* | **Pris en charge** | Windows GSMTC (`winrt-Windows.Media.Control`) + Core Audio WASAPI (`pycaw`) / touches Win32 | Win32 natif `user32.SendInput` |
| **macOS** | **Prévu (futur)** | Prévu pour une future version | Prévu pour une future version |

---

## Référence des gestes

### Mode Média (par défaut)
| Geste | Condition | Action |
| :--- | :--- | :--- |
| **Main ouverte → Poing fermé** | Transition `OPEN → CLOSED` confirmée en `1.0s` | `Pause()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Poing fermé → Main ouverte** | Transition `CLOSED → OPEN` confirmée en `1.0s` | `Play()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Glissement vers la gauche** | Main ouverte, déplacement horizontal depuis l'ancre > seuil | `Next()` *(avec temps de recharge anti-rebond de retour)* |
| **Glissement vers la droite** | Main ouverte, déplacement horizontal depuis l'ancre > seuil | `Previous()` *(avec temps de recharge anti-rebond de retour)* |
| **Mouvement Haut / Bas** | Main ouverte *(quand le Volume circulaire est désactivé)* | Volume `+step%` / `-step%` *(protégé dans les 15 % inférieurs)* |
| **Pointer l'index et tourner horaire / antihoraire** *(Exp.)* | Volume circulaire à l'index activé | Volume `+step%` (horaire) / `-step%` (antihoraire) |
| **1 doigt levé** | Assistant vocal activé *(maintenu immobile)* | Ouvre le micro et démarre l'enregistrement |
| **1 doigt → Fermer** | Pendant l'enregistrement vocal | Transcrit, analyse l'intention et exécute l'action |
| **2 doigts ouverts** | Assistant vocal activé | Dépile et ferme le dernier onglet/fenêtre ouvert par l'application (FILO) |

### Mode Contrôle Souris *(Expérimental — Deux mains)*
| Geste | Action |
| :--- | :--- |
| **Déplacer la main principale** *(Droite ou Gauche)* | Déplace le curseur (pavé tactile Relatif ou mappage écran Absolu) |
| **Cercle Pouce + Index (main principale)** | Clic gauche *(maintenir pour glisser-déposer si activé)* |
| **Cercle Pouce + Majeur (main principale)** | Clic droit |
| **Maintenir pincement Pouce + Index (main secondaire)** | Bascule en douceur la main principale en **défilement 2D X & Y** jusqu'au relâchement *(termine proprement tout glisser-déposer actif et réinitialise l'ancre)* |

### Mode Capture Photo *(Expérimental)*
| Geste | Action |
| :--- | :--- |
| **Main ouverte → fermée** | Démarre le compte à rebours réglable (`1`–`15s`, `3s` par défaut) |
| **Baisser la main et poser** | Le compte à rebours continue mains libres et enregistre un JPEG propre dans `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` |

---

## Architecture système

Une version éditable draw.io est disponible dans [`docs/architecture.drawio`](../../architecture.drawio).

```mermaid
flowchart LR
    subgraph UI["Thread principal PySide6 (Qt 6) · Linux & Windows"]
        Win["HandMprisWindow\n(Tableau de bord grand écran multi-onglets)"]
        Dash["dashboard_widgets.py + media_card.py\n(Barre télémétrie · Jauges · Lecture · Anneau vol. · Journal auto)"]
        Themes["themes.py\n(Lavender · Soft Pink · Blue · Olive & Soft Purple · Dark)"]
        About["AboutDialog\n(OS détecté · Crédits · Mentions légales)"]
        Prev["QLabel Preview\n(HUD adapté au thème · Slot dernière image)"]
        Cfg["AppConfig\n(~/.config ou %APPDATA%)"]
    end

    subgraph Vision["Thread worker Vision persistant (HandTracker réutilisable)"]
        Cam["CameraCapture\n(V4L2 / DirectShow · Auto/MJPEG/YUYV/YUY2 priorité FPS)"]
        Track["HandTracker\n(MediaPipe 2 mains · SHA-256 toujours actif via resources.py)"]
        Router["GestureService\n(Routeur app_mode + trim_process_memory à l'arrêt)"]
        FSM["GestureRecognizer\n(Média + Volume circulaire)"]
        MouseT["MouseGestureTracker\n(Curseur main principale + Pincement secondaire défilement X/Y)"]
        PicT["PictureCaptureController\n(Compte à rebours Ouvert->Fermé)"]
        Cam --> Track --> Router
        Router --> FSM
        Router --> MouseT
        Router --> PicT
    end

    subgraph Media["Médias et audio multiplateformes (asyncio)"]
        LinuxM["Linux : MprisController\n(dbus-next + wpctl / pactl)"]
        WinM["Windows : WindowsMediaController\n(GSMTC + pycaw WASAPI)"]
    end

    subgraph ExpOut["Sorties expérimentales"]
        MouseOut["MouseInputController\n(Linux uinput/xdotool · Win32 SendInput · ΣΔ sous-pixel & scroll)"]
        PicOut["save_picture()\n(XDG / Win32 Pictures/hand_mpris_date/)"]
    end

    subgraph Voice["Threads Assistant vocal & Pont onglets"]
        Mic["MicrophoneRecorder\n(pw-record / sounddevice)"]
        STT["SpeechRecognition manuel ou WhisperAutoSTT\n(8 langues INT8 · Chargeur persistant · Déchargement auto)"]
        Intent["voice_intents.py\n(Analyseur d'intentions multilingue)"]
        Res["resolvers.py\n(ytmusicapi · YouTube · Wikidata P856 · Google)"]
        Tab["ManagedTabManager\n(Pile FILO · Pont durci 127.0.0.1:38471)"]
        Mic --> STT --> Intent --> Res --> Tab
    end

    Win -->|"Démarrer / Arrêter / Config & mode en direct"| Router
    Router -->|"Signal Qt"| Prev
    Media -->|"Lecture en cours + Volume"| Dash
    FSM --> Media
    MouseT --> MouseOut
    PicT -->|"Image BGR brute propre"| PicOut
    Intent -.->|"Commandes média vocales"| Media
    FSM -->|"Voix 1 doigt / Fermeture FILO 2 doigts"| Voice
    Media -.->|"Spotify Web Connect"| Tab
    Tab <-->|"Long-Poll / Ack (Host/Origin vérifiés)"| Ext["browser_extension/ (MV3 v1.1.1)\nOnglets FILO & open.spotify.com"]
```

---

## Cycle de vie, mémoire et durcissement de sécurité (v1.1.1)

- **Vérification SHA-256 MediaPipe toujours active** : `HandTracker` impose la vérification de l'empreinte SHA-256 épinglée via `resources.py` à **chaque** initialisation (aussi bien pour les fichiers `hand_landmarker.task` en cache que fraîchement téléchargés), refusant de charger tout modèle altéré ou corrompu.
- **Worker persistant et RSS stable au fil des cycles ON/OFF** : `GestureService` réutilise un unique thread worker de vision démon persistant et un `HandTracker` initialisé paresseusement entre les cycles `start()`/`stop()` (libérant `CameraCapture` immédiatement sur `stop()`, et ne fermant `HandTracker` que lors du `shutdown()`), purge les tampons d'aperçu ainsi que `QPixmapCache`, et appelle `platform_info.trim_process_memory()` (`malloc_trim(0)` sous Linux / `EmptyWorkingSet` sous Windows).
- **Déchargement automatique de Whisper et changement de modèle sans concurrence** : `WhisperAutoSTT` s'appuie sur un unique thread chargeur persistant avec jetons de génération monotones et ordre strict des verrous (`_load_lock` → `_state_lock`), déchargeant Whisper dès que le service est arrêté et libérant/collectant le modèle précédent avant d'allouer une nouvelle taille (`base` ↔ `small`).
- **Pont navigateur localhost durci** : Impose une écoute strictement sur la boucle locale (`127.0.0.1:38471`), la vérification de l'en-tête `Host` contre le DNS rebinding, la validation d'`Origin` réservée aux extensions (aucun CORS générique), un plafond de corps de requête de `64 Ko` et une validation stricte des URL `http(s)`.

---

## Structure du projet

```text
Hand-MPRIS/
├── LICENSE                          # Licence MIT
├── pyproject.toml                   # Empaquetage multiplateforme, métadonnées PyPI & marqueurs OS
├── README.md                        # Présentation orientée visiteur & installation rapide
├── CONTRIBUTING.md                  # Environnement de dev & consignes de PR
├── CHANGELOG.md                     # Historique des versions
├── SECURITY.md                      # Politique de confidentialité & signalement de vulnérabilités
├── .github/
│   ├── workflows/ci.yml             # CI multiplateforme (ubuntu-latest & windows-latest)
│   ├── workflows/release.yml        # Binaires GitHub Release automatisés & build PyPI
│   └── ISSUE_TEMPLATE/              # Formulaires de rapport de bogue & demande de fonctionnalité
├── docs/
│   ├── ARCHITECTURE.md              # Cette référence technique
│   ├── NERD_MATH.md                 # Plongée mathématique (EN)
│   ├── NERD_MATH_pt-br.md           # Plongée mathématique (PT-BR)
│   ├── i18n/                        # Documentation localisée en 7 langues (pt-br, es, de, fr, ja, zh, ru)
│   ├── architecture.drawio          # Diagramme d'architecture système éditable draw.io
│   └── screenshots/                 # GIF de démo README & vitrine des 5 thèmes
├── browser_extension/               # Copie source de l'extension compagnon Manifest V3
├── src/
│   └── hand_mpris/
│       ├── __init__.py              # Version du paquet (__version__ = "1.1.1")
│       ├── main.py                  # Point d'entrée CLI & GUI
│       ├── resources.py             # Résolution des ressources du wheel & vérification SHA-256 permanente du modèle
│       ├── platform_info.py         # Détection de l'OS & compactage mémoire natif (malloc_trim / EmptyWorkingSet)
│       ├── config.py                # AppConfig typé & persistance JSON
│       ├── camera.py                # Capture multi-caméras Linux V4L2 / Windows DirectShow & négociation Auto/MJPEG/YUYV/YUY2
│       ├── tracker.py               # Wrapper MediaPipe HandLandmarker 2 mains -> HandFrame (SHA-256 imposé)
│       ├── gestures.py              # FSM Média invariante à l'échelle + Volume circulaire
│       ├── mouse_gestures.py        # Ancre curseur main principale + suivi de défilement X/Y par pincement secondaire
│       ├── mouse_controller.py      # Backend Linux uinput/xdotool + Win32 SendInput avec accumulateurs ΣΔ sous-pixel & scroll
│       ├── picture_mode.py          # Déclencheur à compte à rebours + enregistrement XDG/Win32 Pictures
│       ├── mpris.py                 # Linux D-Bus MPRIS2 + wpctl/pactl + fabrique
│       ├── windows_media.py         # Windows GSMTC + WASAPI (pycaw) + secours par touches
│       ├── voice_intents.py         # Analyseur d'intentions sans LLM en 8 langues
│       ├── resolvers.py             # YouTube Music, YouTube, Wikidata P856, Recherche
│       ├── voice_search.py          # Capture micro multiplateforme & pipeline vocal
│       ├── whisper_stt.py           # faster-whisper INT8 hors ligne 8 langues (chargeur persistant + déchargement auto à l'arrêt)
│       ├── tab_manager.py           # Pont HTTP localhost durci (pile FILO + Spotify Web Connect)
│       ├── service.py               # Coordinateur de cycle de vie multi-modes (worker persistant + HandTracker réutilisable)
│       ├── data/                    # Embarqué dans le wheel (icon.png & browser_extension/)
│       └── ui/
│           ├── app.py               # Amorçage QApplication PySide6
│           ├── themes.py            # 5 thèmes QSS interchangeables (Lavender, Soft Pink, Blue, Olive & Soft Purple, Dark)
│           ├── widgets.py           # ToggleSwitch animé & lignes de préférences en cartes
│           ├── dashboard_widgets.py # Barre de télémétrie, rail latéral, jauges en direct, journal auto & cartes galerie de thèmes
│           ├── media_card.py        # Carte État audio et médias en direct + Jauge de volume circulaire lumineuse
│           ├── window.py            # QMainWindow PySide6 grand écran multi-onglets
│           ├── about_dialog.py      # Fenêtre À propos consciente de l'OS (À propos, Crédits, Légal)
│           └── overlay.py           # Moteur de rendu HUD OpenCV adapté au thème & au mode
└── tests/                           # 112 tests unitaires répartis sur 18 suites de tests
```

---

## Utilisation CLI et configuration

```bash
# Lancer l'interface graphique
hand-mpris

# Lancer directement dans un mode expérimental
hand-mpris --mode mouse
hand-mpris --mode picture

# Lister les webcams utilisables ou lancer en mode sans tête (headless)
hand-mpris --list-cameras
hand-mpris --headless --camera /dev/video2 --player chrome --debug
```

Les paramètres sont enregistrés automatiquement dans `~/.config/hand-mpris/config.json` (Linux) ou `%APPDATA%\hand-mpris\config.json` (Windows) :
- **Apparence** : `ui_theme` (`"lavender"`, `"pink"`, `"blue"`, `"olive"`, `"dark"`)
- **Mode et caméra** : `app_mode` (`"mpris"`, `"mouse"`, `"picture"`), `service_enabled`, `camera_device`, `camera_format` (`"auto"`, `"mjpeg"`, `"yuyv"`), `mirror_video`, `show_preview`, `show_tracking_overlay`, `frame_width`, `frame_height`, `target_fps`
- **Sensibilité média** : `swipe_sensitivity`, `volume_sensitivity`, `volume_step_percent`, `pose_responsiveness`, `swipe_cooldown_sec`, `entry_grace_sec`, `open_close_window_sec`, `bottom_edge_guard`, `require_open_for_motion`, `preferred_player`, `fallback_system_volume`
- **Assistant vocal** : `experimental_voice_search`, `voice_browser`, `voice_language`, `voice_auto_language`, `voice_whisper_model` (`"base"` / `"small"`), `voice_default_music_service` (`"ytmusic"` / `"youtube"`), `voice_search_engine` (`"google"` / `"duckduckgo"`), `voice_site_shortcuts`
- **Modes expérimentaux** : `experimental_circular_volume`, `mouse_primary_hand` (`"right"` / `"left"`), `mouse_tracking_mode` (`"relative"` / `"absolute"`), `mouse_sensitivity`, `mouse_smoothing`, `mouse_pinch_sensitivity`, `mouse_active_margin`, `mouse_drag_enabled`, `picture_countdown_sec` (`1`–`15`), `picture_date_format` (`"dd-MM-yy"` par défaut)

---

## Extension navigateur compagnon (onglets FILO en arrière-plan & Spotify Web Connect)

Directement intégrée au paquet (`hand_mpris/data/browser_extension/`) et accessible en un clic via **Voice Assistant → Extension Folder** :
- **Chrome / Edge / Brave** : Ouvrez `chrome://extensions` (ou `edge://extensions`) → activez le **Mode développeur** → cliquez sur **Charger l'extension non empaquetée** → sélectionnez le dossier de l'extension.
- **Firefox** : Ouvrez `about:debugging#/runtime/this-firefox` → cliquez sur **Charger un module complémentaire temporaire…** → sélectionnez `manifest.json`.
