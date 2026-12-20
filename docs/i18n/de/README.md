<div align="center">

🌐 **Sprachen:** [English](../../../README.md) · [Português (BR)](../pt-br/README.md) · [Español](../es/README.md) · **Deutsch** · [Français](../fr/README.md) · [日本語](../ja/README.md) · [中文](../zh/README.md) · [Русский](../ru/README.md)

# Hand MPRIS

### Steuere deinen Computer, ohne ihn anzufassen.

**v1.1.1 · Open Source · Linux & Windows · Datenschutz zuerst & Barrierefrei** *(macOS geplant)*

[![CI](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml/badge.svg)](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Fabriciodevbranch/Hand-MPRIS?color=7E57C2)](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-7E57C2.svg)](../../../LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3B82F6.svg)](https://www.python.org/)

<br />

<img src="../../screenshots/demo.gif" alt="Hand-MPRIS-Demonstration: Widescreen-Dashboard, Live-Karte Audio- & Medienstatus, kreisförmiger Lautstärkeregler, 1-Finger-Sprachassistent, Zweihand-Air-Mouse mit X/Y-Scrollen und 5 umschaltbare Themes" width="800" />

</div>

---

### Was du mit einer Handbewegung steuern kannst

- **Gestensteuerung & Live-Medienstatus** — Schließe deine Hand zum Pausieren, öffne sie zum Abspielen, wische nach links/rechts zum Titelwechsel und bewege sie auf/ab (oder zeichne Kreise mit dem Zeigefinger), um die Lautstärke in Spotify, Chrome, Edge, Firefox, VLC und **Spotify Web Connect** anzupassen. In der **Audio- & Medienstatus**-Karte der App siehst du direkt, was gerade läuft — inklusive Albumcover, Fortschrittsbalken, klickbaren Steuerelementen und einem leuchtenden kreisförmigen Lautstärkeregler.
- **Sprachbefehle** — Hebe 1 Finger, um natürlich in **8 Sprachen** zu sprechen (Portugiesisch, Englisch, Spanisch, Deutsch, Französisch, Japanisch, Chinesisch, Russisch) mit automatischer Offline-Spracherkennung über lokales Whisper. Spiele Künstler auf YouTube Music ab, öffne YouTube-Videos oder beliebige Websites, suche bei Google oder steuere die Wiedergabe — und hebe anschließend **2 Finger**, um ausschließlich die von Hand MPRIS geöffneten Tabs wieder zu schließen.
- **Zweihand-Virtuelle-Maus & Foto-Timer** *(optionale experimentelle Modi)* — Wähle die **rechte oder linke Haupthand** für eine flüssige Steuerung per virtueller Maus (Daumen + Zeigefinger als Kreis = Linksklick / Ziehen, Daumen + Mittelfinger = Rechtsklick) und **kneife Daumen + Zeigefinger der Zweithand zusammen**, um deine Haupthand in ein geschmeidiges **2D-X-&-Y-Scrollrad** zu verwandeln. Oder wechsle in den **Fotoaufnahme-Modus** für einen freihändigen Foto-Countdown, der deine Aufnahmen nach Datum sortiert im Bilder-Ordner speichert.

---

## Datenschutz & Barrierefreiheit von Grund auf

Eine App, die deine **Webcam, dein Mikrofon und Systemeingaben** nutzt, sollte sich dein Vertrauen ab der ersten Zeile verdienen:

- **100 % lokale Bildverarbeitung & null Telemetrie** — Jeder einzelne Webcam-Frame wird ausschließlich im Arbeitsspeicher deines PCs über MediaPipe verarbeitet. Weder Bilder noch Videos, Analysedaten oder Absturzberichte verlassen jemals dein Gerät. Schaltest du den Hauptschalter aus, wird deine Kamera-Hardware sofort freigegeben (die Kamera-LED erlischt).
- **Offline-Spracherkennung** — Aktiviere **Auto-Detect Language (Local Whisper)**, um Sprache in 8 Sprachen vollständig offline auf deiner CPU zu transkribieren — ganz ohne Cloud-KI-Konto oder API-Schlüssel.
- **Abgehärtete Localhost-Browser-Bridge** — Die optionale Begleiterweiterung kommuniziert strikt über `127.0.0.1:38471` mit `Host`-Prüfung gegen DNS-Rebinding, `Origin`-Validierung ausschließlich für Browser-Erweiterungen (kein Wildcard-`*`-CORS), strengen `http(s)`-URL-Prüfungen und dem Schließen ausschließlich selbst geöffneter Tabs (deine eigenen Tabs bleiben unberührt).
- **Barrierefrei & komfortabel ohne Berührung** — Entwickelt für berührungslose Steuerung am Schreibtisch, in der Küche, auf der Couch oder in assistiven Workflows: sanfte Gesten, links- oder rechtshändige Zweihand-Air-Mouse mit X/Y-Scrollen, Wiedergabesteuerung per Sprache, konfigurierbare Empfindlichkeit/Entprellung und **5 augenfreundliche Themes** (darunter Olive & Soft Purple sowie Twilight Dark).

---

## Schnellinstallation

### Option 1: Eigenständige Downloads *(Empfohlen — ohne Python-Einrichtung)*
Lade das neueste vorgefertigte Archiv von **[GitHub Releases](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)** herunter:
- **Windows (10 & 11)**: Lade `hand-mpris-windows-x64.zip` herunter, entpacke es und starte **`HandMPRIS.exe`**.
- **Linux (x64)**: Lade `hand-mpris-linux-x64.tar.gz` herunter, entpacke es und führe **`./hand-mpris`** aus.

### Option 2: Installation mit `pip`
```bash
pip install git+https://github.com/Fabriciodevbranch/Hand-MPRIS.git
hand-mpris
```

### Option 3: Aus dem Quellcode *(Für die Entwicklung)*
<details>
<summary>Quellcode-Befehle für Linux &amp; Windows anzeigen</summary>

**Linux:**
```bash
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/hand-mpris
```

**Windows (PowerShell):**
```powershell
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\hand-mpris
```

*(Stelle unter Linux sicher, dass `wireplumber` / `pipewire-bin` und `libportaudio2` für den Systemlautstärke-Fallback und die Sprachaufnahme installiert sind.)*

</details>

---

## Offline vs. Online & Downloads beim ersten Start

Wir möchten völlig transparent zeigen, was auf deinem PC bleibt und was das Netzwerk nutzt:

| Funktion | Läuft offline (Lokal) | Nutzt das Netzwerk (Online) |
| :--- | :---: | :--- |
| **Handtracking, Mediengesten, Kreis-Lautstärke, virtuelle Maus, Foto-Timer** | ✅ 100 % | Niemals |
| **Sprache-zu-Text (Auto-Detect / Local Whisper)** | ✅ 100 % | Niemals *(nach optionalem Modell-Download)* |
| **Sprache-zu-Text (Manueller Sprachmodus)** | — | Sendet einen kurzen Sprachclip über `SpeechRecognition` an Google STT |
| **Sprach-Wiedergabeaktionen** *(„Pause“, „Weiter“, „Lauter“)* | ✅ 100 % | Niemals *(bei Verwendung von Local Whisper)* |
| **Medien-/Web-Suche per Sprache** *(„Spiel The Killers“, „Öffne R7“, „Suche …“)* | — | Fragt YouTube Music, YouTube, Wikidata oder Google / DuckDuckGo ab, um den gewünschten Link im Browser zu öffnen |
| **Begleiterweiterung für den Browser** | ✅ 100 % | Nur Localhost (`127.0.0.1:38471`) |

**Modell-Downloads beim ersten Start & Speicher-Lebenszyklus:**
- **Hand Landmarker (`~7,5 MB`, einmalig erforderlich):** Beim ersten Start (sofern nicht lokal gebündelt) lädt Hand MPRIS `hand_landmarker.task` vom Google-MediaPipe-Speicher in deinen lokalen Anwendungsdaten-Ordner herunter und **erzwingt bei jeder Initialisierung die Verifizierung gegen die fest verankerte SHA-256-Prüfsumme** (sowohl für zwischengespeicherte als auch für neu heruntergeladene Dateien).
- **Local Whisper (`~145 MB` `base` oder `~460 MB` `small`, optional):** Wird **nur** dann vom HuggingFace Hub heruntergeladen, wenn du den Sprachassistenten mit **Auto-Detect Language (Local Whisper)** aktivierst. Whisper **entlädt sich automatisch aus dem RAM, sobald der Dienst ausgeschaltet wird**, und beim Wechseln der Modellgröße wird das vorherige Modell freigegeben, bevor das neue geladen wird.

In **[SECURITY.md](SECURITY.md)** findest du den fest verankerten SHA-256-Hash und die Sicherheitsarchitektur der Browser-Bridge.

---

## Funktionen & Screenshots

<p align="center">
  <img src="../../screenshots/themes_showcase.png" alt="Hand MPRIS v1.1.1 — Widescreen-Dashboard mit mehreren Tabs in Lavender, Olive &amp; Soft Purple, Twilight Dark (Zweihand-Air-Mouse-Scroll) und der 5-Themes-Galerie" width="100%" />
</p>

- **Widescreen-Dashboard mit mehreren Tabs**: Eigene Seitenleisten-Ansichten für **Home**, **Gestures**, **Air-Mouse**, **Picture**, **Voice**, **Themes**, **Settings** und **About**, ergänzt durch Live-Status-Pills in der Kopfleiste (`Webcam`, `MPRIS / Mode`, `Voice`, `FPS`), Live-Gestenanzeigen, ein automatisch scrollendes Aktionsprotokoll mit Zeitstempeln sowie CPU-/RAM-Telemetrie.
- **Live-Karte „Audio & Media Status“**: Zeigt das aktuelle Albumcover, Titel & Künstler, klickbare Steuerungstasten für Zurück / Wiedergabe-Pause / Weiter, den Wiedergabefortschritt sowie einen kreisförmigen Lautstärkering synchronisiert mit MPRIS2, PipeWire/PulseAudio und Windows GSMTC/WASAPI.
- **5 im laufenden Betrieb umschaltbare Themes**: **Lavender** (Standard), **Soft Pink & White**, **Cozy Blue**, **Olive & Soft Purple** und **Twilight Dark** — basierend auf einer einheitlichen **PySide6 (Qt 6)**-Oberfläche, die unter Linux und Windows identisch aussieht.
- **Intelligente FPS-First-Kamera-Aushandlung**: Wähle direkt neben der Auflösung zwischen **Auto**, **MJPEG** oder **YUYV** (Linux V4L2) / **YUY2** (Windows DirectShow) — `Auto` verhandelt direkt mit deinem Webcam-Treiber und bevorzugt MJPEG, sobald unkomprimiertes YUV die Auflösung oder Bildrate ausbremst.
- **Zweihand-Scrollen mit der Air-Mouse**: Wähle in den Air-Mouse-Einstellungen die **rechte** oder **linke** Haupthand und halte anschließend einen **Daumen+Zeigefinger-Pinch mit der Zweithand**, um mit deiner Haupthand flüssig auf der X- und Y-Achse zu scrollen.
- **Gebündelte Browser-Erweiterung**: Klicke in der App auf **Voice → Extension Folder**, um die mitgelieferte Chrome-/Edge-/Firefox-Erweiterung für das Schließen von Tabs im Hintergrund und die Wiedergabesteuerung über **Spotify Web Connect** zu laden.

---

## Funktionsweise (App-Ablauf)

```mermaid
flowchart LR
    Cam["Webcam-Eingang\nV4L2 / DirectShow\nAuto · MJPEG · YUYV/YUY2"] --> Track["MediaPipe 2-Hand-Tracker\n21 3D-Landmarks\nImmer SHA-256-geprüft"]
    Track --> Router{"Aktiver App-Modus\n(GestureService)"}

    Router -->|"Medienmodus"| MediaFSM["Gestenerkennung\nÖffnen/Schließen · Wischen · Vol\nKreis-Lautstärke (Zeigefinger)"]
    Router -->|"Air-Mouse-Modus"| MouseFSM["Zweihand-Maus-Tracker\nHaupthand: Cursor & Klicks\nZweithand-Pinch → 2D-Scroll"]
    Router -->|"Fotomodus"| PicFSM["Foto-Countdown-Auslöser\nOffen → Geschlossen (1–15s)"]

    MediaFSM -->|"Play · Pause · Skip · Vol"| OS_Media["Medien- & Audio-Backend\nLinux MPRIS2 / PipeWire\nWindows GSMTC / WASAPI"]
    MediaFSM -->|"1-Finger-Sprache"| Voice["Lokales Whisper (8 Sprachen)\nIntent-Parser & Resolver\n(Entlädt beim Stoppen)"]
    MediaFSM -->|"2-Finger-Schließen"| Bridge["Gehärtete Localhost-Bridge\n127.0.0.1:38471 · FILO-Stack\nMV3-Browser-Erweiterung"]
    Voice -->|"Musik · Video · Website · Suche"| Bridge
    Voice -.->|"Sprach-Medienbefehle"| OS_Media
    OS_Media -.->|"Spotify Web Connect"| Bridge

    MouseFSM -->|"ΣΔ Subpixel & Scroll"| OS_Mouse["Virtuelle Maus-Ausgabe\nLinux uinput / xdotool\nWindows Win32 SendInput"]
    PicFSM -->|"Sauberes Rohbild"| OS_Pic["Bilder-Ordner\nhand_mpris_datum/*.jpg"]

    Router -.->|"HUD-Vorschau · Anzeigen · Log"| UI["PySide6-Dashboard (5 Themes)\nLive-Medienstatus & Vol-Ring"]
    OS_Media -.->|"Aktueller Titel & Lautstärke"| UI
```

*Das vollständige Thread-Diagramm, die Modulübersicht und die Konfigurationsreferenz findest du in [ARCHITECTURE.md](ARCHITECTURE.md) oder direkt in [docs/architecture.drawio](../../architecture.drawio).*

---

## Distributions-Roadmap

| Distribution | Status |
| :--- | :--- |
| **GitHub Releases (Windows-`.exe` & Linux-Paket)** | Automatisiert auf `release/*`-Branches über [`.github/workflows/release.yml`](../../../.github/workflows/release.yml) |
| **Python Wheel / PyPI (`hand-mpris`)** | Wheel-fertig (`icon.png` + `browser_extension/` gebündelt) |
| **Linux AppImage / Snap / AUR / Microsoft Store** | Geplant |
| **macOS** | Für eine zukünftige Version geplant |

---

## Mitwirken & Dokumentation

- **[Architektur & Technische Referenz](ARCHITECTURE.md)** — Plattform-Kompatibilitätsmatrix, vollständige Gestentabellen (einschließlich Zweihand-Air-Mouse-Scroll), Mermaid-Pipeline-Diagramm, Lebenszyklus- & Speicherarchitektur von v1.1.1, CLI-Optionen und Konfigurationsschlüssel.
- **[Die Nerd-Mathematik hinter Hand MPRIS](NERD_MATH.md)** — Tiefer Einblick in OpenCV-Tensor-/Farbmathematik, USB-YUYV- vs. MJPEG-DCT-Bandbreite, Handflächen-Skalierung unter schwacher Perspektive, Winkelakkumulation via `atan2(cross, dot)`, zeitvariante EMA-Filterung und Sigma-Delta-Subpixel-Quantisierung.
- **[Bearbeitbares Architekturdiagramm](../../architecture.drawio)** — Direkt in draw.io / diagrams.net öffnen.
- **Dokumentation in 8 Sprachen (`docs/i18n/`)** — Jede Dokumentationsdatei steht über die `🌐`-Sprachleiste am oberen Rand jeder Seite auf English, Português (BR), Español, Deutsch, Français, 日本語, 中文 und Русский zur Verfügung.
- **[Leitfaden zum Mitwirken](CONTRIBUTING.md)** — Entwicklungsumgebung, Tests und PR-Checkliste.
- **[Changelog](CHANGELOG.md)** · **[Sicherheit & Datenschutz](SECURITY.md)** · **[MIT-Lizenz](../../../LICENSE)**
