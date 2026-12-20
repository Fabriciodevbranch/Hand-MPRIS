🌐 **Idiomas:** [English](../../../CHANGELOG.md) · [Português (BR)](../pt-br/CHANGELOG.md) · **Español** · [Deutsch](../de/CHANGELOG.md) · [Français](../fr/CHANGELOG.md) · [日本語](../ja/CHANGELOG.md) · [中文](../zh/CHANGELOG.md) · [Русский](../ru/CHANGELOG.md)

# Registro de cambios

Todos los cambios notables en **Hand MPRIS** se documentan en este archivo.

## [1.1.1] - 2026-12-16
### Seguridad
- **Verificación SHA-256 de MediaPipe siempre activa**: `HandTracker` ahora exige la verificación SHA-256 mediante `resources.py` en **cada** inicialización (tanto para archivos `hand_landmarker.task` en caché como recién descargados) en lugar de hacerlo solo cuando falta el archivo, poniendo la carga en tiempo de ejecución en total conformidad con `SECURITY.md`.
### Corregido
- **Ciclo de vida de Whisper y condiciones de carrera**:
  - Descarga Whisper local de la memoria inmediatamente cada vez que se apaga el servicio de seguimiento (`stop()`, salida del hilo trabajador o actualizaciones de configuración mientras está detenido).
  - Se serializó la carga del modelo mediante tokens de generación para que `unload()` cancele/descarte precargas obsoletas en curso, los cambios de modelo (`base` ↔ `small`) liberen y recojan la basura del modelo anterior **antes** de asignar el nuevo (sin mantener nunca ambos en RAM), y las cargas duplicadas o concurrentes reutilicen una única instancia del modelo.
- **Crecimiento de memoria a lo largo de ciclos de encendido/apagado del servicio**:
  - Reutiliza un único hilo demonio persistente de visión + un `HandTracker` inicializado de forma diferida (que solo se cierra al llamar a `shutdown()` de la app, manteniendo la liberación inmediata de la cámara web en `stop()`), evitando fugas al desmontar MediaPipe LiteRT/XNNPACK y la proliferación de arenas `malloc` por hilo de glibc en Linux.
  - Reutiliza un único hilo demonio cargador persistente en `WhisperAutoSTT`, limpia los búferes de vista previa de Qt / `QPixmapCache` al detenerse y recorta las arenas liberadas del asignador nativo (`malloc_trim(0)` en Linux / `EmptyWorkingSet` en Windows).

## [1.1.0] - 2026-12-16
### Añadido
- **Interfaz de panel panorámico multipestaña**: Interfaz PySide6 rediseñada con una barra superior de telemetría en vivo (`Webcam`, `MPRIS / Mode`, `Voice`, `FPS`, interruptor global del servicio), carril de navegación izquierdo con icono y etiqueta (`Home`, `Gestures`, `Air-Mouse`, `Picture`, `Voice`, `Themes`, `Settings`, `About`), medidores en vivo de actividad gestual adaptados al modo, registro de acciones con marcas de tiempo y desplazamiento automático, y franja de telemetría de CPU/RAM.
- **Tarjeta de Estado de Audio y Multimedia en vivo**: Muestra la carátula del álbum en reproducción, título de la pista y artista, botones clicables de `Previous` / `Play-Pause` / `Next`, línea de tiempo de progreso de reproducción y un **Indicador circular de volumen** luminoso personalizado sincronizado con Linux MPRIS2 / PipeWire / PulseAudio y Windows GSMTC / WASAPI.
- **5.º tema — Olive & Soft Purple**: Se añadieron superficies cálidas en tono oliva terroso combinadas con suaves acentos púrpura lavanda junto a Lavender (predeterminado), Soft Pink & White, Cozy Blue y Twilight Dark, con una pestaña visual interactiva de galería de **Themes**.
- **Negociación de formato de píxeles de cámara priorizando FPS**: Se añadió un selector `Auto` / `MJPEG` / `YUYV` (Linux V4L2) y `Auto` / `MJPEG` / `YUY2` (Windows DirectShow) junto a Resolución. `Auto` negocia directamente con el controlador de la cámara, prefiriendo MJPEG cuando YUV sin comprimir limita la resolución o los FPS y priorizando FPS sobre calidad.
- **Modo Air-Mouse bimanual (Mano principal + pinza secundaria para desplazamiento X/Y)**: Elige la mano principal **Derecha** o **Izquierda** en los ajustes de Air-Mouse; hacer pinza de Pulgar + Índice con la mano secundaria cambia suavemente la mano principal a desplazamiento 2D en X/Y en Linux (`evdev.UInput` / `xdotool`) y Windows (`Win32 SendInput`) hasta soltarla.
### Cambiado
- El registro de acciones ahora añade las entradas cronológicamente al final y se desplaza automáticamente hasta la más reciente.
- El HUD de la vista previa de cámara normaliza flechas y guiones limpiamente para las fuentes de OpenCV y mantiene estables los anchos de columna entre modos.

## [1.0.1] - 2026-12-15
### Añadido
- **Descarga automática del modelo de MediaPipe**: Obtiene automáticamente `hand_landmarker.task` en la primera ejecución si no existe (sin necesidad de descarga manual).
- **Empaquetado seguro para wheel**: Se incluyó `icon.png` dentro de `hand_mpris/data/` con metadatos y clasificadores completos de PyPI en `pyproject.toml`.
- **Infraestructura de comunidad de código abierto**: CI multiplataforma en GitHub Actions (`ubuntu-latest` y `windows-latest`), plantillas de Issues/PRs, `CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md`, y galería de temas y sección de privacidad en el README.
### Eliminado
- Se eliminó el archivo obsoleto de GTK4 heredado `assets/lavender.css`.

## [1.0.0] - 2026-12-15
### Añadido
- **Soporte multiplataforma para Linux y Windows** *(macOS marcado como característica futura planeada)*:
  - Control multimedia nativo en Windows mediante GSMTC (`winrt-Windows.Media.Control`) y volumen maestro WASAPI mediante `pycaw` (con respaldo de teclas multimedia/volumen Win32).
  - Backend nativo de ratón virtual Win32 `user32.SendInput` (escritorio virtual relativo y absoluto).
  - Descubrimiento de cámaras web en Windows DirectShow / Media Foundation, Known Folders (`FOLDERID_Pictures`), almacenamiento de configuración en `%APPDATA%` y detección de navegadores en Windows.
- **Interfaz de escritorio unificada en PySide6 (Qt 6)**:
  - Interfaz acogedora basada en tarjetas, coherente tanto en Linux como en Windows (sin requerir enlaces GTK4 del sistema en Linux).
  - **4 temas intercambiables en vivo**: **Lavender (Default)**, **Soft Pink & White**, **Cozy Blue** y **Twilight Dark**, con superposiciones en la vista previa de cámara armonizadas con el tema.
  - **Diálogo Acerca de consciente del SO**: Detecta y muestra automáticamente el SO anfitrión (p. ej., `Linux · Ubuntu ... (Wayland)` o `Windows · Windows 11`), información de depuración copiable, pestaña separada de **Credits** y pestaña de **Third-Party Software**.

## [0.3.0] - 2026-12-12
### Cambiado
- Se promovió el **Asistente de Voz** (comandos de voz con un dedo, plataforma de reproducción predeterminada, motor de búsqueda, selector de navegador, detección automática local en 8 idiomas con Whisper, tamaño de modelo Whisper, idioma manual de voz y control de pestañas en segundo plano FILO) fuera de Experimental a su propia sección establecida.
### Añadido
- **Modo experimental de control del ratón**: Puntero virtual guiado por la mano (`evdev.UInput` / `xdotool`), seguimiento conmutable entre Relativo (trackpad) y Absoluto (mapeo de pantalla), clic izquierdo con Pulgar+Índice / mantener para arrastrar, clic derecho con Pulgar+Medio e interfaz dinámica adaptada al modo.
- **Modo experimental de captura de fotos**: Disparador manos libres con cuenta regresiva al pasar de mano abierta a cerrada (`1–15s`), anillo de cuenta regresiva Lavender en vista previa y destello de obturador, guardando JPEGs limpios en `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` con formato de fecha configurable (`dd-MM-yy` por defecto).
- **Volumen circular experimental con el dedo índice**: Apunta con el índice hacia la pantalla y gira en sentido horario (Volumen +) / antihorario (Volumen −) en modo MPRIS, conviviendo limpiamente con el Asistente de Voz de 1 dedo erguido.

## [0.2.1] - 2026-12-12
### Añadido
- **Respaldo de Spotify Web Connect**: La extensión MV3 (`browser_extension/`) detecta pestañas de `open.spotify.com` y controla Reproducir/Pausar/Siguiente/Anterior cuando Spotify Connect transmite a otro dispositivo y el navegador da de baja MPRIS2 en D-Bus.
- Enrutamiento multiinstancia de la extensión de navegador mediante `X-Instance-ID` y comprobaciones verificadas de propiedad de pestañas.

## [0.2.0] - 2026-12-08
### Añadido
- **Enrutador de intenciones de voz** multilingüe sin LLM con soporte para listas/canciones de YouTube Music (`ytmusicapi`), anulación para videos de YouTube, resolución uniforme de sitios web mediante la API pública `P856` de Wikidata, búsqueda en Google/DuckDuckGo y comandos directos de MPRIS por voz.
- **Pila de pestañas FILO (LIFO)** autoritativa en Python para el cierre de pestañas con dos dedos.

## [0.1.0] - 2026-12-06
### Añadido
- Lanzamiento inicial: control MPRIS2 mediante gestos de mano por cámara web (Abrir/Cerrar para Reproducir y Pausar, deslizamientos izquierda/derecha basados en ancla para cambiar pista, volumen escalonado continuo arriba/abajo con respaldo en PipeWire), selector multicámara V4L2, interfaz de escritorio GTK4 Lavender, búsqueda por voz opcional sin conexión en 8 idiomas con `faster-whisper` y licencia MIT.
