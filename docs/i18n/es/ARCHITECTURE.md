🌐 **Idiomas:** [English](../../ARCHITECTURE.md) · [Português (BR)](../pt-br/ARCHITECTURE.md) · **Español** · [Deutsch](../de/ARCHITECTURE.md) · [Français](../fr/ARCHITECTURE.md) · [日本語](../ja/ARCHITECTURE.md) · [中文](../zh/ARCHITECTURE.md) · [Русский](../ru/ARCHITECTURE.md)

# Hand MPRIS — Arquitectura y referencia técnica

Este documento contiene la referencia técnica completa para desarrolladores y usuarios avanzados: matriz de compatibilidad de plataformas, tablas de referencia de gestos, diagrama de hilos y arquitectura, estructura del proyecto, opciones de CLI y claves de configuración.

---

## Plataformas soportadas

| Plataforma | Estado | Pila de medios y volumen | Ratón virtual |
| :--- | :--- | :--- | :--- |
| **Linux** *(Wayland y X11)* | **Soportada** | D-Bus MPRIS2 directo (`dbus-next`) + PipeWire (`wpctl`) / PulseAudio (`pactl`) | `evdev.UInput` (`/dev/uinput`) / `xdotool` (X11) |
| **Windows** *(Windows 10 y 11)* | **Soportada** | Windows GSMTC (`winrt-Windows.Media.Control`) + Core Audio WASAPI (`pycaw`) / teclas Win32 | Win32 nativo `user32.SendInput` |
| **macOS** | **Planeada (Futuro)** | Planeada para una futura versión | Planeada para una futura versión |

---

## Referencia de gestos

### Modo Multimedia (Predeterminado)
| Gesto | Requisito | Acción |
| :--- | :--- | :--- |
| **Mano abierta → Puño cerrado** | Transición confirmada `OPEN → CLOSED` en menos de `1.0s` | `Pause()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Puño cerrado → Mano abierta** | Transición confirmada `CLOSED → OPEN` en menos de `1.0s` | `Play()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Deslizar a la izquierda** | Mano abierta, desplazamiento horizontal desde el ancla > umbral | `Next()` *(con enfriamiento contra rebote de retorno)* |
| **Deslizar a la derecha** | Mano abierta, desplazamiento horizontal desde el ancla > umbral | `Previous()` *(con enfriamiento contra rebote de retorno)* |
| **Mover arriba / abajo** | Mano abierta *(cuando Volumen circular está DESACTIVADO)* | Volumen `+step%` / `-step%` *(protegido en el 15 % inferior)* |
| **Apuntar con el índice y girar horario / antihorario** *(Exp.)* | Volumen circular con dedo índice activado | Volumen `+step%` (horario) / `-step%` (antihorario) |
| **1 dedo erguido** | Asistente de voz activado *(mantenido quieto)* | Abre el micrófono e inicia la grabación |
| **1 dedo → Cerrar** | Mientras se graba la voz | Transcribe, analiza la intención y ejecuta la acción |
| **2 dedos abiertos** | Asistente de voz activado | Extrae y cierra la pestaña/ventana superior abierta por la app (FILO) |

### Modo Control de Ratón *(Experimental — Bimanual)*
| Gesto | Acción |
| :--- | :--- |
| **Mover la mano principal** *(Derecha o Izquierda)* | Mueve el cursor (trackpad relativo o mapeo absoluto de pantalla) |
| **Círculo Pulgar + Índice (principal)** | Clic izquierdo *(mantener para arrastrar cuando está activado)* |
| **Círculo Pulgar + Medio (principal)** | Clic derecho |
| **Mantener pinza Pulgar + Índice (secundaria)** | Cambia suavemente la mano principal a **desplazamiento 2D en X e Y** hasta soltar *(finaliza con seguridad el arrastre activo y reinicia el ancla)* |

### Modo Captura de Fotos *(Experimental)*
| Gesto | Acción |
| :--- | :--- |
| **Abrir → Cerrar la mano** | Inicia un temporizador ajustable de cuenta regresiva (`1`–`15s`, `3s` por defecto) |
| **Bajar la mano y posar** | El temporizador continúa manos libres y guarda un JPEG limpio en `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` |

---

## Arquitectura del sistema

Hay una versión editable en draw.io disponible en [`docs/architecture.drawio`](../../architecture.drawio).

```mermaid
flowchart LR
    subgraph UI["Hilo principal PySide6 (Qt 6) · Linux y Windows"]
        Win["HandMprisWindow\n(Panel panorámico multipestaña)"]
        Dash["dashboard_widgets.py + media_card.py\n(Barra telemetría · Medidores · En reproducción · Anillo vol · Registro auto-scroll)"]
        Themes["themes.py\n(Lavender · Soft Pink · Blue · Olive & Soft Purple · Dark)"]
        About["AboutDialog\n(SO detectado · Créditos · Legal)"]
        Prev["Vista previa QLabel\n(HUD según tema · Ranura último fotograma)"]
        Cfg["AppConfig\n(~/.config o %APPDATA%)"]
    end

    subgraph Vision["Hilo trabajador persistente de visión (HandTracker reutilizable)"]
        Cam["CameraCapture\n(V4L2 / DirectShow · Auto/MJPEG/YUYV/YUY2 prioridad FPS)"]
        Track["HandTracker\n(MediaPipe 2 manos · SHA-256 siempre activo vía resources.py)"]
        Router["GestureService\n(Enrutador app_mode + trim_process_memory al detener)"]
        FSM["GestureRecognizer\n(Media + Volumen circular)"]
        MouseT["MouseGestureTracker\n(Cursor principal bimanual + pinza secundaria scroll X/Y)"]
        PicT["PictureCaptureController\n(Cuenta regresiva Abrir->Cerrar)"]
        Cam --> Track --> Router
        Router --> FSM
        Router --> MouseT
        Router --> PicT
    end

    subgraph Media["Medios y audio multiplataforma (asyncio)"]
        LinuxM["Linux: MprisController\n(dbus-next + wpctl / pactl)"]
        WinM["Windows: WindowsMediaController\n(GSMTC + pycaw WASAPI)"]
    end

    subgraph ExpOut["Salidas experimentales"]
        MouseOut["MouseInputController\n(Linux uinput/xdotool · Win32 SendInput · ΣΔ subpíxel y scroll)"]
        PicOut["save_picture()\n(XDG / Win32 Pictures/hand_mpris_date/)"]
    end

    subgraph Voice["Hilos de Asistente de Voz y puente de pestañas"]
        Mic["MicrophoneRecorder\n(pw-record / sounddevice)"]
        STT["SpeechRecognition manual o WhisperAutoSTT\n(8 idiomas INT8 · Cargador persistente · Autodescarga al detener)"]
        Intent["voice_intents.py\n(Analizador de intenciones multilingüe)"]
        Res["resolvers.py\n(ytmusicapi · YouTube · Wikidata P856 · Google)"]
        Tab["ManagedTabManager\n(Pila FILO · Puente endurecido 127.0.0.1:38471)"]
        Mic --> STT --> Intent --> Res --> Tab
    end

    Win -->|"Iniciar / Detener / Config y modo en vivo"| Router
    Router -->|"Señal Qt"| Prev
    Media -->|"En reproducción + Volumen"| Dash
    FSM --> Media
    MouseT --> MouseOut
    PicT -->|"Fotograma BGR limpio sin procesar"| PicOut
    Intent -.->|"Control multimedia solo por voz"| Media
    FSM -->|"1 dedo Voz / 2 dedos Cierre FILO"| Voice
    Media -.->|"Spotify Web Connect"| Tab
    Tab <-->|"Long-Poll / Ack (Host/Origin validados)"| Ext["browser_extension/ (MV3 v1.1.1)\nPestañas FILO y open.spotify.com"]
```

---

## Ciclo de vida, memoria y endurecimiento de seguridad (v1.1.1)

- **Verificación SHA-256 de MediaPipe siempre activa**: `HandTracker` exige la verificación SHA-256 fijada mediante `resources.py` en **cada** inicialización (tanto para archivos `hand_landmarker.task` en caché como recién descargados), negándose a cargar modelos manipulados o corruptos.
- **Trabajador persistente y RSS plano en ciclos ON/OFF**: `GestureService` reutiliza un único hilo demonio persistente de visión y un `HandTracker` inicializado de forma diferida a lo largo de ciclos `start()`/`stop()` (liberando `CameraCapture` de inmediato en `stop()` y cerrando `HandTracker` únicamente en `shutdown()`), limpia los búferes de vista previa y `QPixmapCache`, e invoca `platform_info.trim_process_memory()` (`malloc_trim(0)` en Linux / `EmptyWorkingSet` en Windows).
- **Autodescarga de Whisper y cambio de modelo sin condiciones de carrera**: `WhisperAutoSTT` emplea un único hilo cargador persistente con tokens de generación monótonos y orden estricto de bloqueos (`_load_lock` → `_state_lock`), descargando Whisper de memoria cada vez que se apaga el servicio y liberando/recolectando el modelo anterior antes de asignar un nuevo tamaño (`base` ↔ `small`).
- **Puente de navegador en localhost endurecido**: Exige enlace exclusivo a loopback (`127.0.0.1:38471`), verificación de `Host` contra *DNS rebinding*, validación de `Origin` exclusiva para extensiones (sin CORS comodín), límite de cuerpo de `64 KB` y validación estricta de URLs `http(s)`.

---

## Estructura del proyecto

```text
Hand-MPRIS/
├── LICENSE                          # Licencia MIT
├── pyproject.toml                   # Empaquetado multiplataforma, metadatos PyPI y marcadores de SO
├── README.md                        # Vista general para visitantes e instalación rápida
├── CONTRIBUTING.md                  # Configuración de desarrollo y pautas de PR
├── CHANGELOG.md                     # Historial de versiones
├── SECURITY.md                      # Política de privacidad y reporte de vulnerabilidades
├── .github/
│   ├── workflows/ci.yml             # CI multiplataforma (ubuntu-latest y windows-latest)
│   ├── workflows/release.yml        # Binarios automatizados de GitHub Release y compilación PyPI
│   └── ISSUE_TEMPLATE/              # Formularios de reporte de errores y solicitud de funciones
├── docs/
│   ├── ARCHITECTURE.md              # Esta referencia técnica
│   ├── NERD_MATH.md                 # Inmersión matemática profunda (EN)
│   ├── NERD_MATH_pt-br.md           # Inmersión matemática profunda (PT-BR)
│   ├── i18n/                        # Documentación localizada en 7 idiomas (pt-br, es, de, fr, ja, zh, ru)
│   ├── architecture.drawio          # Diagrama editable de arquitectura del sistema en draw.io
│   └── screenshots/                 # GIF de demostración del README y galería de 5 temas
├── browser_extension/               # Copia fuente de la extensión complementaria Manifest V3
├── src/
│   └── hand_mpris/
│       ├── __init__.py              # Versión del paquete (__version__ = "1.1.1")
│       ├── main.py                  # Punto de entrada CLI y GUI
│       ├── resources.py             # Búsqueda de recursos en el wheel y verificación SHA-256 siempre activa
│       ├── platform_info.py         # Detección de SO y recorte nativo de memoria (malloc_trim / EmptyWorkingSet)
│       ├── config.py                # AppConfig tipado y persistencia JSON
│       ├── camera.py                # Captura multicámara Linux V4L2 / Windows DirectShow y negociación Auto/MJPEG/YUYV/YUY2
│       ├── tracker.py               # Envoltorio MediaPipe HandLandmarker 2 manos -> HandFrame (SHA-256 obligatorio)
│       ├── gestures.py              # FSM multimedia invariante a escala + Volumen circular
│       ├── mouse_gestures.py        # Ancla de cursor principal bimanual + rastreador de scroll X/Y con pinza secundaria
│       ├── mouse_controller.py      # Backend Linux uinput/xdotool + Win32 SendInput con acumuladores ΣΔ subpíxel y scroll
│       ├── picture_mode.py          # Obturador con cuenta regresiva + escritor XDG/Win32 Pictures
│       ├── mpris.py                 # Linux D-Bus MPRIS2 + wpctl/pactl + fábrica
│       ├── windows_media.py         # Windows GSMTC + WASAPI (pycaw) + respaldo de teclas
│       ├── voice_intents.py         # Analizador de intenciones en 8 idiomas sin LLM
│       ├── resolvers.py             # YouTube Music, YouTube, Wikidata P856, Búsqueda
│       ├── voice_search.py          # Captura de micrófono multiplataforma y pipeline de voz
│       ├── whisper_stt.py           # faster-whisper INT8 sin conexión en 8 idiomas (cargador persistente + autodescarga al detener)
│       ├── tab_manager.py           # Puente HTTP endurecido en localhost (pila FILO + Spotify Web Connect)
│       ├── service.py               # Coordinador del ciclo de vida multimodo (trabajador persistente + HandTracker reutilizable)
│       ├── data/                    # Incluido dentro del wheel (icon.png y browser_extension/)
│       └── ui/
│           ├── app.py               # Arranque de QApplication en PySide6
│           ├── themes.py            # 5 temas QSS intercambiables (Lavender, Soft Pink, Blue, Olive & Soft Purple, Dark)
│           ├── widgets.py           # ToggleSwitch animado y filas de preferencias en tarjetas
│           ├── dashboard_widgets.py # Barra superior de telemetría, carril lateral, medidores en vivo, registro auto-scroll y tarjetas de galería de temas
│           ├── media_card.py        # Tarjeta de Estado de Audio y Multimedia en vivo + Indicador circular de volumen luminoso
│           ├── window.py            # QMainWindow panorámica multipestaña en PySide6
│           ├── about_dialog.py      # Diálogo Acerca de consciente del SO (Acerca de, Créditos, Legal)
│           └── overlay.py           # Renderizador HUD en OpenCV consciente del tema y del modo
└── tests/                           # 112 pruebas unitarias en 18 suites de pruebas
```

---

## Uso de CLI y configuración

```bash
# Iniciar la interfaz de escritorio
hand-mpris

# Iniciar directamente en un modo experimental
hand-mpris --mode mouse
hand-mpris --mode picture

# Listar cámaras web utilizables o ejecutar sin interfaz gráfica
hand-mpris --list-cameras
hand-mpris --headless --camera /dev/video2 --player chrome --debug
```

Los ajustes se guardan automáticamente en `~/.config/hand-mpris/config.json` (Linux) o `%APPDATA%\hand-mpris\config.json` (Windows):
- **Apariencia**: `ui_theme` (`"lavender"`, `"pink"`, `"blue"`, `"olive"`, `"dark"`)
- **Modo y cámara**: `app_mode` (`"mpris"`, `"mouse"`, `"picture"`), `service_enabled`, `camera_device`, `camera_format` (`"auto"`, `"mjpeg"`, `"yuyv"`), `mirror_video`, `show_preview`, `show_tracking_overlay`, `frame_width`, `frame_height`, `target_fps`
- **Sensibilidad multimedia**: `swipe_sensitivity`, `volume_sensitivity`, `volume_step_percent`, `pose_responsiveness`, `swipe_cooldown_sec`, `entry_grace_sec`, `open_close_window_sec`, `bottom_edge_guard`, `require_open_for_motion`, `preferred_player`, `fallback_system_volume`
- **Asistente de voz**: `experimental_voice_search`, `voice_browser`, `voice_language`, `voice_auto_language`, `voice_whisper_model` (`"base"` / `"small"`), `voice_default_music_service` (`"ytmusic"` / `"youtube"`), `voice_search_engine` (`"google"` / `"duckduckgo"`), `voice_site_shortcuts`
- **Modos experimentales**: `experimental_circular_volume`, `mouse_primary_hand` (`"right"` / `"left"`), `mouse_tracking_mode` (`"relative"` / `"absolute"`), `mouse_sensitivity`, `mouse_smoothing`, `mouse_pinch_sensitivity`, `mouse_active_margin`, `mouse_drag_enabled`, `picture_countdown_sec` (`1`–`15`), `picture_date_format` (`"dd-MM-yy"` por defecto)

---

## Extensión complementaria del navegador (Pestañas FILO en segundo plano y Spotify Web Connect)

Incluida directamente dentro del paquete (`hand_mpris/data/browser_extension/`) y accesible con un clic mediante **Voice Assistant → Extension Folder**:
- **Chrome / Edge / Brave**: Abre `chrome://extensions` (o `edge://extensions`) → activa el **Modo de desarrollador** → haz clic en **Cargar descomprimida** → selecciona la carpeta de la extensión.
- **Firefox**: Abre `about:debugging#/runtime/this-firefox` → haz clic en **Cargar complemento temporal…** → selecciona `manifest.json`.
