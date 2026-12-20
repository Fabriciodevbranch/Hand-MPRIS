🌐 **Langues :** [English](../../../CHANGELOG.md) · [Português (BR)](../pt-br/CHANGELOG.md) · [Español](../es/CHANGELOG.md) · [Deutsch](../de/CHANGELOG.md) · **Français** · [日本語](../ja/CHANGELOG.md) · [中文](../zh/CHANGELOG.md) · [Русский](../ru/CHANGELOG.md)

# Journal des modifications

Toutes les modifications notables apportées à **Hand MPRIS** sont documentées dans ce fichier.

## [1.1.1] - 2026-12-16
### Sécurité
- **Vérification SHA-256 MediaPipe toujours active** : `HandTracker` impose désormais la vérification SHA-256 via `resources.py` à **chaque** initialisation (aussi bien pour les fichiers `hand_landmarker.task` en cache que nouvellement téléchargés) au lieu de la limiter au cas où le fichier est absent, mettant ainsi le chargement à l'exécution en conformité totale avec `SECURITY.md`.
### Corrections
- **Cycle de vie Whisper et accès concurrents** :
  - Décharge immédiatement Whisper local dès que le service de suivi est désactivé (`stop()`, fin du worker ou mise à jour de configuration pendant l'arrêt).
  - Sérialisation du chargement de modèle avec jetons de génération afin que `unload()` annule/ignore les préchargements obsolètes en cours, que les changements de modèle (`base` ↔ `small`) libèrent et passent au ramasse-miettes le modèle précédent **avant** d'allouer le nouveau (sans jamais conserver les deux en RAM), et que les chargements dupliqués/concurrents réutilisent une unique instance du modèle.
- **Croissance mémoire au fil des cycles ON/OFF du service** :
  - Réutilisation d'un unique thread worker de vision démon persistant + `HandTracker` initialisé paresseusement (fermé uniquement lors du `shutdown()` de l'application, tout en libérant immédiatement la webcam sur `stop()`), évitant les fuites de démontage MediaPipe LiteRT/XNNPACK et la prolifération des arènes malloc par thread de la glibc sous Linux.
  - Réutilisation d'un unique thread chargeur démon persistant dans `WhisperAutoSTT`, purge des tampons d'aperçu Qt / `QPixmapCache` à l'arrêt et compactage des arènes d'allocateur natif libérées (`malloc_trim(0)` sous Linux / `EmptyWorkingSet` sous Windows).

## [1.1.0] - 2026-12-16
### Ajouts
- **Interface tableau de bord grand écran multi-onglets** : Interface PySide6 repensée avec barre de télémétrie supérieure en direct (`Webcam`, `MPRIS / Mode`, `Voice`, `FPS`, interrupteur global du service), rail de navigation gauche icône+libellé (`Home`, `Gestures`, `Air-Mouse`, `Picture`, `Voice`, `Themes`, `Settings`, `About`), jauges d'activité gestuelle en direct adaptées au mode, journal d'actions horodaté à défilement automatique et bandeau de télémétrie CPU/RAM.
- **Carte État audio et médias en direct** : Affiche la pochette d'album en cours de lecture, le titre et l'artiste, les boutons cliquables `Previous` / `Play-Pause` / `Next`, la ligne de progression de lecture et une **Jauge de volume circulaire** lumineuse personnalisée synchronisée avec Linux MPRIS2 / PipeWire / PulseAudio et Windows GSMTC / WASAPI.
- **5e thème — Olive & Soft Purple** : Ajout de surfaces olive chaleureuses et terreuses associées à des accents lavande-violet doux aux côtés de Lavender (par défaut), Soft Pink & White, Cozy Blue et Twilight Dark, avec un onglet interactif galerie visuelle **Themes**.
- **Négociation de format pixel caméra orientée FPS** : Ajout d'une liste déroulante `Auto` / `MJPEG` / `YUYV` (Linux V4L2) et `Auto` / `MJPEG` / `YUY2` (Windows DirectShow) à côté de la résolution. Le mode `Auto` négocie directement avec le pilote de la caméra, privilégiant MJPEG lorsque le YUV non compressé limite la résolution ou les FPS et donnant la priorité aux FPS sur la qualité.
- **Mode Air-Mouse à deux mains (main principale + pincement secondaire pour défilement X/Y)** : Choisissez la main principale (**Droite** ou **Gauche**) dans les réglages Air-Mouse ; pincer Pouce + Index de votre main secondaire bascule en douceur votre main principale en défilement 2D X/Y sous Linux (`evdev.UInput` / `xdotool`) et Windows (`Win32 SendInput`) jusqu'au relâchement.
### Modifications
- Le journal d'actions ajoute désormais les entrées chronologiquement en bas et défile automatiquement jusqu'à l'entrée la plus récente.
- Le HUD d'aperçu caméra normalise proprement les flèches/tirets pour les polices OpenCV et conserve des largeurs de colonnes stables d'un mode à l'autre.

## [1.0.1] - 2026-12-15
### Ajouts
- **Téléchargement automatique du modèle MediaPipe** : Récupère automatiquement `hand_landmarker.task` au premier lancement s'il est absent (aucune étape de téléchargement manuel nécessaire).
- **Empaquetage compatible wheel** : Inclusion d'`icon.png` dans `hand_mpris/data/` avec métadonnées PyPI complètes et classificateurs dans `pyproject.toml`.
- **Infrastructure communautaire open source** : CI GitHub Actions multiplateforme (`ubuntu-latest` & `windows-latest`), modèles d'Issues/PR, `CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md`, vitrine des thèmes dans le README et section Confidentialité.
### Suppressions
- Suppression de l'ancien fichier GTK4 obsolète `assets/lavender.css`.

## [1.0.0] - 2026-12-15
### Ajouts
- **Prise en charge multiplateforme Linux & Windows** *(macOS marqué comme fonctionnalité prévue ultérieurement)* :
  - Contrôle média Windows natif via GSMTC (`winrt-Windows.Media.Control`) et volume principal WASAPI via `pycaw` (avec secours par touches média/volume Win32).
  - Backend natif de souris virtuelle Win32 `user32.SendInput` (bureau virtuel relatif et absolu).
  - Découverte de webcams Windows DirectShow / Media Foundation, dossiers connus (`FOLDERID_Pictures`), stockage de configuration dans `%APPDATA%` et détection des navigateurs Windows.
- **Interface de bureau unifiée PySide6 (Qt 6)** :
  - Interface chaleureuse à cartes cohérente sous Linux comme sous Windows (aucune liaison système GTK4 requise sous Linux).
  - **4 thèmes interchangeables à la volée** : **Lavender (Default)**, **Soft Pink & White**, **Cozy Blue** et **Twilight Dark**, avec incrustations d'aperçu caméra harmonisées avec le thème.
  - **Fenêtre À propos consciente de l'OS** : Détecte et affiche automatiquement le système hôte (par ex. `Linux · Ubuntu ... (Wayland)` ou `Windows · Windows 11`), infos de débogage copiables, onglet **Credits** séparé et onglet **Third-Party Software**.

## [0.3.0] - 2026-12-12
### Modifications
- Promotion de l'**Assistant vocal** (commandes vocales à un doigt, plateforme de lecture par défaut, moteur de recherche, sélecteur de navigateur, détection automatique Whisper local en 8 langues, taille du modèle Whisper, langue vocale manuelle et contrôle d'onglets en arrière-plan FILO) hors de la section Expérimental vers sa propre section dédiée.
### Ajouts
- **Mode expérimental Contrôle Souris** : Pointeur virtuel suivi à la main (`evdev.UInput` / `xdotool`), bascule entre suivi Relatif (pavé tactile) et Absolu (mappage écran), clic gauche Pouce+Index / maintien pour glisser-déposer, clic droit Pouce+Majeur et interface adaptative dynamique selon le mode.
- **Mode expérimental Capture Photo** : Déclencheur mains libres à compte à rebours main ouverte → fermée (`1–15s`), anneau de compte à rebours Lavender et flash d'obturateur sur l'aperçu, enregistrant des JPEG propres dans `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` avec format de date configurable (`dd-MM-yy` par défaut).
- **Volume circulaire expérimental à l'index** : Pointez l'index vers l'écran et tracez des cercles dans le sens horaire (Volume +) / antihoraire (Volume −) en mode MPRIS, en coexistant proprement avec l'Assistant vocal à 1 doigt levé.

## [0.2.1] - 2026-12-12
### Ajouts
- **Secours Spotify Web Connect** : L'extension MV3 (`browser_extension/`) détecte les onglets `open.spotify.com` et pilote Play/Pause/Next/Previous lorsque Spotify Connect diffuse vers un autre appareil et que le navigateur désenregistre D-Bus MPRIS2.
- Routage multi-instances de l'extension navigateur via `X-Instance-ID` et vérification de propriété des onglets.

## [0.2.0] - 2026-12-08
### Ajouts
- **Routeur d'intentions vocales** multilingue sans LLM prenant en charge les playlists/titres YouTube Music (`ytmusicapi`), les bascules vers vidéos YouTube, la résolution uniforme de sites web via l'API publique Wikidata `P856`, la recherche Google/DuckDuckGo et les commandes vocales MPRIS directes.
- **Pile d'onglets FILO (LIFO)** Python faisant autorité pour la fermeture d'onglets à deux doigts.

## [0.1.0] - 2026-12-06
### Ajouts
- Première version : contrôle MPRIS2 par gestes de la main via webcam (Ouvrir/Fermer pour Lecture & Pause, glissements gauche/droite par ancre pour changer de piste, volume continu par paliers Haut/Bas avec secours PipeWire), sélecteur multi-caméras V4L2, interface de bureau Lavender GTK4, recherche vocale hors ligne optionnelle `faster-whisper` en 8 langues et licence MIT.
