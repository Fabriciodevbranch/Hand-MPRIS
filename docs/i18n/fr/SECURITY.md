🌐 **Langues :** [English](../../../SECURITY.md) · [Português (BR)](../pt-br/SECURITY.md) · [Español](../es/SECURITY.md) · [Deutsch](../de/SECURITY.md) · **Français** · [日本語](../ja/SECURITY.md) · [中文](../zh/SECURITY.md) · [Русский](../ru/SECURITY.md)

# Politique de sécurité et de confidentialité

## Architecture de confidentialité locale avant tout

Hand MPRIS utilise votre webcam, (en option) votre microphone et les contrôles d'entrée du bureau ; c'est pourquoi la confidentialité et la défense en profondeur sont intégrées directement dans son architecture :

- **Traitement vidéo 100 % local** : Les images de la webcam sont traitées strictement en mémoire via MediaPipe sur votre ordinateur. Aucune vidéo ni image ne quitte jamais votre machine (hormis les photos que vous choisissez explicitement d'enregistrer dans votre dossier Images local en Mode Photo). Couper l'interrupteur principal libère immédiatement le périphérique caméra.
- **Zéro télémétrie ni analytique** : Hand MPRIS ne collecte aucune métrique d'utilisation, aucun rapport de plantage, aucun identifiant publicitaire ni aucune donnée de suivi.
- **Séparation claire entre reconnaissance hors ligne et requêtes en ligne** : La reconnaissance locale (suivi de la main, détection de gestes, souris virtuelle et transcription vocale Whisper local) est nettement séparée des services en ligne optionnels qui résolvent les médias ou sites web que vous demandez explicitement d'ouvrir.

---

## Flux de données hors ligne vs en ligne

| Composant | Hors ligne / Local | Comportement réseau / En ligne |
| :--- | :---: | :--- |
| **Webcam & suivi de la main (`MediaPipe`)** | ✅ 100 % local | Aucun (après le téléchargement unique et vérifié du modèle) |
| **MPRIS / Windows Media / Volume / Souris virtuelle / Retardateur photo** | ✅ 100 % local | Aucun |
| **Reconnaissance vocale — Détection auto de la langue (`faster-whisper`)** | ✅ 100 % CPU local | Aucun (après le téléchargement optionnel du modèle HuggingFace) |
| **Reconnaissance vocale — Langue manuelle (`SpeechRecognition`)** | — | Envoie un court extrait audio enregistré à l'API Google Speech Recognition lorsque l'utilisateur sélectionne manuellement le mode hors-Whisper |
| **Résolution d'intentions vocales** *(uniquement lorsque l'utilisateur demande un contenu en ligne)* | — | Appelle YouTube Music (`ytmusicapi`), la recherche YouTube, Wikidata (`P856` site officiel), ou ouvre Google / DuckDuckGo dans votre navigateur |
| **Pont de l'extension navigateur compagnon** | ✅ Boucle locale uniquement | Serveur HTTP localhost lié strictement à `127.0.0.1:38471` |

---

## Téléchargements de modèles au premier lancement et vérification d'intégrité

1. **MediaPipe Hand Landmarker (`hand_landmarker.task`, ~7,5 Mo)**
   - **Quand** : Téléchargé automatiquement au premier démarrage uniquement s'il n'est pas déjà présent localement (`assets/hand_landmarker.task` ou votre dossier utilisateur de données applicatives).
   - **Source** : `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
   - **Contrôle d'intégrité** : Vérifié par rapport à l'empreinte **SHA-256** épinglée à chaque initialisation du tracker (`src/hand_mpris/tracker.py` → `src/hand_mpris/resources.py`), aussi bien pour les fichiers fraîchement téléchargés que pour les fichiers locaux ou en cache existants :
     ```text
     fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1
     ```
     Si un fichier téléchargé ou en cache échoue à la vérification SHA-256, tout fichier temporaire est supprimé immédiatement et Hand MPRIS refuse de charger le modèle non vérifié (en retéléchargeant une copie vérifiée si le téléchargement automatique est activé, ou en échouant de manière sûre sinon).
2. **Modèles Whisper locaux optionnels (`base` ~145 Mo ou `small` ~460 Mo)**
   - **Quand** : Téléchargés uniquement si l'utilisateur active l'Assistant vocal avec **Auto-Detect Language (Local Whisper)**.
   - **Source** : Téléchargés et mis en cache localement via `faster-whisper` / HuggingFace Hub (`huggingface_hub` gère l'intégrité des fichiers au moyen des empreintes SHA-256 LFS).

---

## Contrôles de sécurité du pont navigateur localhost

L'extension navigateur compagnon communique avec Hand MPRIS via `http://127.0.0.1:38471`. Une passe indépendante de durcissement de sécurité applique les contrôles suivants dans `src/hand_mpris/tab_manager.py` et `browser_extension/background.js` :

1. **Écoute strictement sur la boucle locale (Loopback)** : Le serveur HTTP s'attache exclusivement à `127.0.0.1` — il n'est jamais accessible depuis votre réseau local ni depuis Internet.
2. **Protection contre le DNS Rebinding (validation `Host`)** : Chaque requête doit inclure un en-tête `Host` correspondant à `127.0.0.1` ou `localhost` (avec port optionnel). Toute requête comportant un autre en-tête `Host` est rejetée avec `403 Forbidden`.
3. **Politique `Origin` réservée aux extensions (aucun CORS générique)** : L'en-tête générique `Access-Control-Allow-Origin: *` n'est **jamais** renvoyé. Les requêtes portant un en-tête `Origin` de page web (par ex. `https://evil.example`) sont rejetées avec `403 Forbidden`. Seules les origines d'extensions navigateur (`chrome-extension://`, `moz-extension://`, `safari-web-extension://`, `extension://`) sont acceptées et reflétées avec `Vary: Origin` et `Cache-Control: no-store`.
4. **Plafond de taille des requêtes et validation de schéma** : `POST /ack` impose une limite stricte de `Content-Length` à `64 Ko` (`65 536` octets, renvoyant `413 Payload Too Large` en cas de dépassement) et exige une charge utile JSON de type objet.
5. **Validation du schéma d'URL et isolation de propriété** :
   - `ManagedTabManager.open_url()` et `browser_extension/background.js` n'acceptent que les URL `http://` et `https://` (rejetant `file://`, `javascript:`, `chrome://`, `data:`, etc.).
   - Les commandes sont routées par instance de navigateur via `X-Instance-ID`, et `close` ne ferme que les onglets explicitement ouverts et suivis par Hand MPRIS — jamais ceux ouverts par l'utilisateur.

---

## Versions prises en charge

| Version | Prise en charge |
| :--- | :--- |
| `1.1.x` *(actuelle : `v1.1.1`)* | Oui |
| `1.0.x` | Correctifs de sécurité uniquement |
| `< 1.0.0` | Non (veuillez mettre à niveau vers `1.1.x`) |

## Signaler une vulnérabilité

Si vous découvrez une vulnérabilité de sécurité (par exemple dans le pont navigateur localhost, le traitement des messages de l'extension, la vérification des téléchargements de modèles ou la gestion des chemins), merci de **ne pas** ouvrir d'issue publique contenant des détails d'exploitation.

Signalez-la plutôt en privé via **GitHub Security Advisories** sur le dépôt (`Security → Advisories → Report a vulnerability`) ou contactez directement le mainteneur. Nous accuserons réception rapidement et coordonnerons un correctif.
