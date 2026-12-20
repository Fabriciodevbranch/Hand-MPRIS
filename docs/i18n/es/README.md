<div align="center">

🌐 **Idiomas:** [English](../../../README.md) · [Português (BR)](../pt-br/README.md) · **Español** · [Deutsch](../de/README.md) · [Français](../fr/README.md) · [日本語](../ja/README.md) · [中文](../zh/README.md) · [Русский](../ru/README.md)

# Hand MPRIS

### Controla tu computadora sin tocarla.

**v1.1.1 · Código abierto · Linux y Windows · Privacidad ante todo y accesibilidad** *(macOS planeado)*

[![CI](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml/badge.svg)](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Fabriciodevbranch/Hand-MPRIS?color=7E57C2)](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-7E57C2.svg)](../../../LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3B82F6.svg)](https://www.python.org/)

<br />

<img src="../../screenshots/demo.gif" alt="Demostración de Hand MPRIS: panel panorámico, tarjeta de Estado de Audio y Multimedia en vivo, dial circular de volumen, asistente de voz con 1 dedo, ratón virtual bimanual con desplazamiento X/Y y 5 temas intercambiables" width="800" />

</div>

---

### Todo lo que puedes hacer con un gesto de la mano

- **Control por gestos y estado multimedia en vivo** — Cierra la mano para pausar, ábrela para reproducir, desliza a izquierda/derecha para cambiar de pista y mueve arriba/abajo (o traza círculos con el dedo índice) para ajustar el volumen en Spotify, Chrome, Edge, Firefox, VLC y **Spotify Web Connect**. Mira lo que se está reproduciendo directamente en la tarjeta **Estado de Audio y Multimedia** de la aplicación, con carátula del álbum, barra de progreso, controles clicables y un indicador circular de volumen luminoso.
- **Comandos de voz** — Levanta 1 dedo para hablar de forma natural en **8 idiomas** (portugués, inglés, español, alemán, francés, japonés, chino y ruso) con autodetección local sin conexión mediante Whisper. Reproduce artistas en YouTube Music, abre videos de YouTube o cualquier sitio web, busca en Google o controla la reproducción — y luego levanta **2 dedos** para cerrar únicamente las pestañas abiertas por Hand MPRIS.
- **Ratón virtual bimanual y temporizador de fotos** *(Modos experimentales opcionales)* — Elige la **mano derecha o izquierda como mano principal** para controlar un ratón virtual fluido (círculo de Pulgar + Índice = clic izquierdo / arrastrar, Pulgar + Medio = clic derecho) y **haz pinza de Pulgar + Índice con la mano secundaria** para convertir tu mano principal en una fluida **rueda de desplazamiento 2D en X e Y**. O cambia al **Modo Captura de Fotos** para activar una cuenta regresiva manos libres que guarda tus fotos ordenadas por fecha en la carpeta Imágenes.

---

## Privacidad y accesibilidad por diseño

Una aplicación que usa tu **cámara web, micrófono y controles de entrada del sistema** debe ganarse tu confianza desde la primera línea:

- **Visión 100 % local y cero telemetría** — Cada fotograma de la cámara se procesa estrictamente en memoria en tu PC con MediaPipe. Ninguna imagen, video, analítica ni reporte de fallos sale jamás de tu equipo. Desactiva el interruptor principal y el hardware de tu cámara se libera de inmediato (el LED de la cámara se apaga).
- **Reconocimiento de voz sin conexión** — Activa **Detección automática de idioma (Whisper local)** para transcribir voz en 8 idiomas completamente sin conexión en tu CPU, sin cuentas de IA en la nube ni claves de API.
- **Puente de navegador en localhost endurecido** — La extensión complementaria opcional se comunica estrictamente con `127.0.0.1:38471`, con comprobación de encabezado `Host` contra *DNS rebinding*, validación de `Origin` solo para extensiones (sin CORS comodín `*`), verificación estricta de URLs `http(s)` y cierre exclusivo de pestañas rastreadas (tus propias pestañas nunca se tocan).
- **Accesible y cómodo sin contacto** — Diseñado para el control sin tocar el equipo desde el escritorio, la cocina, el sofá o flujos de trabajo asistivos: gestos suaves, ratón virtual bimanual para diestros o zurdos con desplazamiento X/Y, control multimedia por voz, sensibilidad y antirrebote configurables, y **5 temas agradables a la vista** (incluidos Olive & Soft Purple y Twilight Dark).

---

## Instalación rápida

### Opción 1: Descargas independientes *(Recomendado — Sin configurar Python)*
Descarga el último paquete precompilado desde **[GitHub Releases](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)**:
- **Windows (10 y 11)**: Descarga `hand-mpris-windows-x64.zip`, extráelo y ejecuta **`HandMPRIS.exe`**.
- **Linux (x64)**: Descarga `hand-mpris-linux-x64.tar.gz`, extráelo y ejecuta **`./hand-mpris`**.

### Opción 2: Instalar con `pip`
```bash
pip install git+https://github.com/Fabriciodevbranch/Hand-MPRIS.git
hand-mpris
```

### Opción 3: Desde el código fuente *(Para desarrollo)*
<details>
<summary>Mostrar comandos desde el código fuente para Linux y Windows</summary>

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

*(En Linux, asegúrate de tener instalados `wireplumber` / `pipewire-bin` y `libportaudio2` para el respaldo de volumen del sistema y la captura de voz.)*

</details>

---

## Sin conexión vs. en línea y descargas del primer inicio

Creemos en la transparencia total sobre qué permanece en tu PC y qué accede a la red:

| Capacidad | Se ejecuta sin conexión (Local) | Usa la red (En línea) |
| :--- | :---: | :--- |
| **Seguimiento de manos, gestos multimedia, volumen circular, ratón virtual, temporizador de fotos** | ✅ 100% | Nunca |
| **Voz a texto (Detección automática / Whisper local)** | ✅ 100% | Nunca *(tras la descarga opcional del modelo)* |
| **Voz a texto (Modo de idioma manual)** | — | Envía un breve clip de voz a Google STT mediante `SpeechRecognition` |
| **Acciones multimedia por voz** *(«pausa», «siguiente», «subir volumen»)* | ✅ 100% | Nunca *(cuando se usa Whisper local)* |
| **Búsqueda web / multimedia por voz** *(«reproduce The Killers», «abre R7», «busca …»)* | — | Consulta YouTube Music, YouTube, Wikidata o Google / DuckDuckGo para abrir el enlace solicitado en tu navegador |
| **Extensión complementaria del navegador** | ✅ 100% | Solo localhost (`127.0.0.1:38471`) |

**Descargas de modelos en el primer inicio y ciclo de vida de memoria:**
- **Hand Landmarker (`~7.5 MB`, requerido una vez):** En el primer lanzamiento (si no viene incluido localmente), Hand MPRIS descarga `hand_landmarker.task` desde el almacenamiento de Google MediaPipe en tu carpeta local de datos de la aplicación y **exige la verificación del hash SHA-256 fijado en cada inicialización** (tanto para archivos en caché como recién descargados).
- **Whisper local (`~145 MB` `base` o `~460 MB` `small`, opcional):** Se descarga desde HuggingFace Hub **únicamente** si activas el Asistente de Voz con **Detección automática de idioma (Whisper local)**. Whisper **se descarga automáticamente de la RAM cada vez que se apaga el servicio**, y al cambiar de tamaño de modelo se libera el anterior antes de cargar el nuevo.

Consulta **[SECURITY.md](SECURITY.md)** para ver el hash SHA-256 fijado y la arquitectura de seguridad del puente del navegador.

---

## Características y capturas de pantalla

<p align="center">
  <img src="../../screenshots/themes_showcase.png" alt="Hand MPRIS v1.1.1 — Panel panorámico multipestaña en Lavender, Olive &amp; Soft Purple, Twilight Dark (desplazamiento Air-Mouse bimanual) y la galería de 5 temas" width="100%" />
</p>

- **Panel panorámico con múltiples pestañas**: Vistas dedicadas en la barra lateral para **Home**, **Gestures**, **Air-Mouse**, **Picture**, **Voice**, **Themes**, **Settings** y **About**, junto con píldoras superiores de estado en tiempo real (`Webcam`, `MPRIS / Mode`, `Voice`, `FPS`), medidores de gestos en vivo, un registro de acciones con marcas de tiempo y desplazamiento automático, y telemetría de CPU/RAM.
- **Tarjeta de Estado de Audio y Multimedia en vivo**: Muestra la carátula de lo que está sonando, título de la pista y artista, botones clicables de Anterior / Reproducir-Pausar / Siguiente, progreso de reproducción y un anillo circular de volumen sincronizado con MPRIS2, PipeWire/PulseAudio y Windows GSMTC/WASAPI.
- **5 temas intercambiables en vivo**: **Lavender** (predeterminado), **Soft Pink & White**, **Cozy Blue**, **Olive & Soft Purple** y **Twilight Dark**, impulsados por una interfaz unificada en **PySide6 (Qt 6)** que luce idéntica en Linux y Windows.
- **Negociación inteligente de cámara priorizando FPS**: Elige **Auto**, **MJPEG** o **YUYV** (Linux V4L2) / **YUY2** (Windows DirectShow) justo al lado de Resolución; `Auto` negocia directamente con el controlador de tu cámara web, prefiriendo MJPEG siempre que YUV sin comprimir limite la resolución o la tasa de fotogramas.
- **Desplazamiento bimanual con el ratón**: Elige la mano principal **Derecha** o **Izquierda** en los ajustes de Air-Mouse y mantén una **pinza de Pulgar + Índice en tu mano secundaria** para desplazarte suavemente en ambos ejes X e Y con tu mano principal.
- **Extensión del navegador incluida**: Haz clic en **Voice → Extension Folder** dentro de la aplicación para cargar la extensión incluida para Chrome/Edge/Firefox, que habilita el cierre de pestañas en segundo plano y el control de reproducción de **Spotify Web Connect**.

---

## Cómo funciona (Flujo de la aplicación)

```mermaid
flowchart LR
    Cam["Entrada de Webcam\nV4L2 / DirectShow\nAuto · MJPEG · YUYV/YUY2"] --> Track["Rastreador MediaPipe 2 Manos\n21 Puntos 3D\nSHA-256 Siempre Verificado"]
    Track --> Router{"Modo Activo\n(GestureService)"}

    Router -->|"Modo Multimedia"| MediaFSM["Reconocedor de Gestos\nAbrir/Cerrar · Deslizar · Vol\nVolumen Circular con Índice"]
    Router -->|"Modo Air-Mouse"| MouseFSM["Ratón Bimanual\nCursor y Pinzas (Principal)\nPinza Secundaria → Scroll 2D"]
    Router -->|"Modo Foto"| PicFSM["Disparador con Temporizador\nAbrir → Cerrar (1–15s)"]

    MediaFSM -->|"Play · Pausa · Saltar · Vol"| OS_Media["Backend de Audio y Medios\nLinux MPRIS2 / PipeWire\nWindows GSMTC / WASAPI"]
    MediaFSM -->|"Voz con 1 Dedo"| Voice["Whisper Local (8 Idiomas)\nIntenciones y Resolvedores\n(Se Descarga al Detener)"]
    MediaFSM -->|"Cerrar con 2 Dedos"| Bridge["Puente Localhost Seguro\n127.0.0.1:38471 · Pila FILO\nExtensión MV3 del Navegador"]
    Voice -->|"Música · Vídeo · Sitio · Búsqueda"| Bridge
    Voice -.->|"Comandos de Voz Multimedia"| OS_Media
    OS_Media -.->|"Spotify Web Connect"| Bridge

    MouseFSM -->|"ΣΔ Subpíxel y Scroll"| OS_Mouse["Salida de Ratón Virtual\nLinux uinput / xdotool\nWindows Win32 SendInput"]
    PicFSM -->|"Fotograma Limpio"| OS_Pic["Carpeta Imágenes\nhand_mpris_fecha/*.jpg"]

    Router -.->|"HUD · Medidores · Registro"| UI["Panel PySide6 (5 Temas)\nEstado de Medios y Anillo Vol"]
    OS_Media -.->|"Sonando Ahora y Volumen"| UI
```

*Para ver el diagrama completo por hilos, el mapa de módulos y la referencia de configuración, consulta [ARCHITECTURE.md](ARCHITECTURE.md) o abre [docs/architecture.drawio](../../architecture.drawio).*

---

## Hoja de ruta de distribución

| Distribución | Estado |
| :--- | :--- |
| **GitHub Releases (`.exe` para Windows y paquete para Linux)** | Automatizado en ramas `release/*` mediante [`.github/workflows/release.yml`](../../../.github/workflows/release.yml) |
| **Python Wheel / PyPI (`hand-mpris`)** | Listo para wheel (`icon.png` + `browser_extension/` incluidos) |
| **Linux AppImage / Snap / AUR / Microsoft Store** | Planeado |
| **macOS** | Planeado para una futura versión |

---

## Contribución y documentación

- **[Arquitectura y referencia técnica](ARCHITECTURE.md)** — Matriz de compatibilidad de plataformas, tablas completas de gestos (incluido el desplazamiento bimanual Air-Mouse), diagrama de pipeline en Mermaid, arquitectura de ciclo de vida y memoria v1.1.1, opciones CLI y claves de configuración.
- **[Las matemáticas nerd detrás de Hand MPRIS](NERD_MATH.md)** — Inmersión profunda en las matemáticas de tensores y color de OpenCV, ancho de banda USB YUYV vs. DCT de MJPEG, escalado en unidades de palma bajo perspectiva débil, acumulación angular `atan2(cross, dot)`, filtrado EMA variante en el tiempo y cuantización subpíxel sigma-delta.
- **[Diagrama de arquitectura editable](../../architecture.drawio)** — Ábrelo directamente en draw.io / diagrams.net.
- **Documentación en 8 idiomas (`docs/i18n/`)** — Todos los archivos de documentación están disponibles en English, Português (BR), Español, Deutsch, Français, 日本語, 中文 y Русский mediante la barra selectora `🌐` en la parte superior de cada página.
- **[Guía de contribución](CONTRIBUTING.md)** — Configuración del entorno de desarrollo, pruebas y lista de verificación para PRs.
- **[Registro de cambios](CHANGELOG.md)** · **[Seguridad y privacidad](SECURITY.md)** · **[Licencia MIT](../../../LICENSE)**
