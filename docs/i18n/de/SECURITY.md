🌐 **Sprachen:** [English](../../../SECURITY.md) · [Português (BR)](../pt-br/SECURITY.md) · [Español](../es/SECURITY.md) · **Deutsch** · [Français](../fr/SECURITY.md) · [日本語](../ja/SECURITY.md) · [中文](../zh/SECURITY.md) · [Русский](../ru/SECURITY.md)

# Sicherheits- & Datenschutzrichtlinie

## Local-First-Datenschutzarchitektur

Hand MPRIS nutzt deine Webcam, (optional) dein Mikrofon und Desktop-Eingabesteuerungen — deshalb sind Datenschutz und gestaffelte Verteidigung (Defense-in-Depth) direkt in die Architektur eingebaut:

- **100 % lokale Videoverarbeitung**: Webcam-Frames werden ausschließlich im Arbeitsspeicher über MediaPipe auf deinem Computer verarbeitet. Kein Video und kein Bild verlässt jemals dein Gerät (abgesehen von Fotos, die du im Foto-Modus ausdrücklich in deinem lokalen Bilder-Ordner speicherst). Beim Ausschalten des Hauptschalters wird das Kameragerät sofort freigegeben.
- **Null Telemetrie oder Analyse-Tracking**: Hand MPRIS erhebt keinerlei Nutzungsmetriken, Absturzberichte, Werbe-IDs oder Tracking-Daten.
- **Klare Trennung zwischen Offline-Erkennung und Online-Abfragen**: Die lokale Erkennung (Handtracking, Gestenerkennung, virtuelle Maus und Local-Whisper-Sprache-zu-Text) ist sauber von optionalen Online-Diensten getrennt, die Medien oder Websites auflösen, die du ausdrücklich öffnen möchtest.

---

## Offline- vs. Online-Datenfluss

| Komponente | Offline / Lokal | Netzwerk- / Online-Verhalten |
| :--- | :---: | :--- |
| **Webcam & Handtracking (`MediaPipe`)** | ✅ 100 % lokal | Keines (nach einmaligem, verifiziertem Modell-Download) |
| **MPRIS / Windows-Medien / Lautstärke / Virtuelle Maus / Foto-Timer** | ✅ 100 % lokal | Keines |
| **Sprache-zu-Text (STT) — Automatische Spracherkennung (`faster-whisper`)** | ✅ 100 % lokale CPU | Keines (nach optionalem HuggingFace-Modell-Download) |
| **Sprache-zu-Text (STT) — Manuelle Sprache (`SpeechRecognition`)** | — | Sendet einen kurzen aufgenommenen Audioclip an die Google Speech Recognition API, wenn der Nutzer manuell den Nicht-Whisper-Modus wählt |
| **Sprach-Intent-Auflösung** *(nur wenn der Nutzer Online-Inhalte anfordert)* | — | Ruft YouTube Music (`ytmusicapi`), YouTube-Suche oder Wikidata (`P856` offizielle Website) auf oder öffnet Google / DuckDuckGo im Browser |
| **Bridge der Browser-Begleiterweiterung** | ✅ Nur Loopback | Localhost-HTTP strikt an `127.0.0.1:38471` gebunden |

---

## Modell-Downloads beim ersten Start & Prüfsummenverifizierung

1. **MediaPipe Hand Landmarker (`hand_landmarker.task`, ~7,5 MB)**
   - **Wann**: Wird beim ersten Start nur dann automatisch heruntergeladen, wenn es noch nicht lokal vorhanden ist (`assets/hand_landmarker.task` oder im Benutzer-Anwendungsdatenverzeichnis).
   - **Quelle**: `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
   - **Integritätsprüfung**: Wird bei jeder Tracker-Initialisierung (`src/hand_mpris/tracker.py` → `src/hand_mpris/resources.py`) gegen den fest verankerten **SHA-256**-Digest verifiziert — sowohl für neu heruntergeladene als auch für bereits vorhandene lokale/zwischengespeicherte Dateien:
     ```text
     fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1
     ```
     Schlägt die SHA-256-Prüfung einer heruntergeladenen oder zwischengespeicherten Datei fehl, wird jede temporäre Datei sofort gelöscht und Hand MPRIS verweigert das Laden des unverifizierten Modells (lädt eine verifizierte Kopie erneut herunter, wenn Auto-Download aktiviert ist, oder bricht sicher ab — Fail-Closed — wenn dieser deaktiviert ist).
2. **Optionale lokale Whisper-Modelle (`base` ~145 MB oder `small` ~460 MB)**
   - **Wann**: Werden nur heruntergeladen, wenn der Nutzer den Sprachassistenten mit **Auto-Detect Language (Local Whisper)** aktiviert.
   - **Quelle**: Über `faster-whisper` / HuggingFace Hub heruntergeladen und lokal zwischengespeichert (`huggingface_hub` verwaltet die Dateiintegrität über LFS-SHA-256-Hashes).

---

## Sicherheitskontrollen der Localhost-Browser-Bridge

Die begleitende Browser-Erweiterung kommuniziert mit Hand MPRIS über `http://127.0.0.1:38471`. Eine unabhängige Sicherheitshärtung setzt in `src/hand_mpris/tab_manager.py` und `browser_extension/background.js` folgende Schutzmaßnahmen durch:

1. **Reine Loopback-Bindung**: Der HTTP-Server bindet sich strikt an `127.0.0.1` — er ist niemals aus dem LAN oder dem Internet erreichbar.
2. **DNS-Rebinding-Schutz (`Host`-Validierung)**: Jede Anfrage muss einen `Host`-Header mit `127.0.0.1` oder `localhost` (mit optionalem Port) tragen. Anfragen mit jedem anderen `Host`-Header werden mit `403 Forbidden` abgewiesen.
3. **Reine Erweiterungs-`Origin`-Richtlinie (kein Wildcard-CORS)**: Ein Wildcard-Header `Access-Control-Allow-Origin: *` wird **niemals** gesendet. Anfragen mit einer Website-`Origin` (z. B. `https://evil.example`) werden mit `403 Forbidden` abgewiesen. Nur Origins von Browser-Erweiterungen (`chrome-extension://`, `moz-extension://`, `safari-web-extension://`, `extension://`) werden akzeptiert und mit `Vary: Origin` sowie `Cache-Control: no-store` gespiegelt.
4. **Anfragegrößen-Limit & Schemaprüfung**: `POST /ack` erzwingt ein striktes `Content-Length`-Limit von `64 KB` (`65.536` Bytes, antwortet bei zu großen Nutzdaten mit `413 Payload Too Large`) und verlangt ein JSON-Objekt als Payload.
5. **URL-Schema-Validierung & Eigentumsisolation**:
   - Sowohl `ManagedTabManager.open_url()` als auch `browser_extension/background.js` akzeptieren ausschließlich `http://`- und `https://`-URLs (`file://`, `javascript:`, `chrome://`, `data:` usw. werden abgelehnt).
   - Befehle werden pro Browser-Instanz über `X-Instance-ID` geroutet, und `close` schließt ausschließlich Tabs, die ausdrücklich von Hand MPRIS geöffnet und verfolgt wurden — niemals vom Nutzer selbst geöffnete Tabs.

---

## Unterstützte Versionen

| Version | Unterstützt |
| :--- | :--- |
| `1.1.x` *(aktuell: `v1.1.1`)* | Ja |
| `1.0.x` | Nur Sicherheitskorrekturen |
| `< 1.0.0` | Nein (bitte auf `1.1.x` aktualisieren) |

## Eine Sicherheitslücke melden

Wenn du eine Sicherheitslücke entdeckst (zum Beispiel in der Localhost-Browser-Bridge, in der Nachrichtenverarbeitung der Erweiterung, bei der Verifizierung von Modell-Downloads oder bei der Pfadverarbeitung), öffne bitte **kein** öffentliches Issue mit Exploit-Details.

Melde sie stattdessen vertraulich über **GitHub Security Advisories** im Repository (`Security → Advisories → Report a vulnerability`) oder kontaktiere den Maintainer direkt. Wir bestätigen Meldungen zeitnah und koordinieren eine Behebung.
