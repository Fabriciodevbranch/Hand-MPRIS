🌐 **Idiomas:** [English](../../../SECURITY.md) · [Português (BR)](../pt-br/SECURITY.md) · **Español** · [Deutsch](../de/SECURITY.md) · [Français](../fr/SECURITY.md) · [日本語](../ja/SECURITY.md) · [中文](../zh/SECURITY.md) · [Русский](../ru/SECURITY.md)

# Política de seguridad y privacidad

## Arquitectura de privacidad local ante todo

Hand MPRIS utiliza tu cámara web, (opcionalmente) tu micrófono y los controles de entrada del escritorio, por lo que la privacidad y la defensa en profundidad están integradas directamente en su arquitectura:

- **Procesamiento de video 100 % local**: Los fotogramas de la cámara web se procesan estrictamente en memoria mediante MediaPipe en tu computadora. Ningún video ni imagen sale jamás de tu máquina (salvo las fotos que guardes explícitamente en tu carpeta local Imágenes en el Modo Foto). Apagar el interruptor principal libera inmediatamente el dispositivo de cámara.
- **Cero telemetría ni analíticas**: Hand MPRIS no recopila métricas de uso, reportes de fallos, identificadores publicitarios ni datos de seguimiento.
- **Separación clara entre reconocimiento sin conexión y búsqueda en línea**: El reconocimiento local (seguimiento de manos, reconocimiento de gestos, ratón virtual y voz a texto con Whisper local) está claramente separado de los servicios en línea opcionales que resuelven contenido multimedia o sitios web que tú solicitas abrir explícitamente.

---

## Flujo de datos sin conexión vs. en línea

| Componente | Sin conexión / Local | Comportamiento en red / En línea |
| :--- | :---: | :--- |
| **Cámara web y seguimiento de manos (`MediaPipe`)** | ✅ 100% local | Ninguno (tras la descarga única y verificada del modelo) |
| **MPRIS / Windows Media / Volumen / Ratón virtual / Temporizador de fotos** | ✅ 100% local | Ninguno |
| **STT de voz — Detección automática de idioma (`faster-whisper`)** | ✅ 100% CPU local | Ninguno (tras la descarga opcional del modelo de HuggingFace) |
| **STT de voz — Idioma manual (`SpeechRecognition`)** | — | Envía un breve clip de audio grabado a la API de Google Speech Recognition cuando el usuario selecciona manualmente un modo sin Whisper |
| **Resolución de intenciones de voz** *(solo cuando el usuario solicita contenido en línea)* | — | Consulta YouTube Music (`ytmusicapi`), búsqueda de YouTube, Wikidata (`P856` sitio web oficial) o abre Google / DuckDuckGo en tu navegador |
| **Puente de extensión complementaria del navegador** | ✅ Solo loopback | HTTP en localhost vinculado estrictamente a `127.0.0.1:38471` |

---

## Descargas de modelos en el primer inicio y verificación de suma de comprobación

1. **MediaPipe Hand Landmarker (`hand_landmarker.task`, ~7.5 MB)**
   - **Cuándo**: Se descarga automáticamente en la primera ejecución únicamente si no existe ya localmente (`assets/hand_landmarker.task` o en tu directorio de datos de usuario de la aplicación).
   - **Origen**: `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
   - **Verificación de integridad**: Se comprueba contra el resumen **SHA-256** fijado en cada inicialización del rastreador (`src/hand_mpris/tracker.py` → `src/hand_mpris/resources.py`), tanto para archivos recién descargados como para archivos locales/en caché existentes:
     ```text
     fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1
     ```
     Si un archivo descargado o en caché falla la verificación SHA-256, cualquier archivo temporal se elimina de inmediato y Hand MPRIS se niega a cargar el modelo no verificado (volviendo a descargar una copia verificada si la descarga automática está habilitada, o fallando de forma segura si está deshabilitada).
2. **Modelos locales opcionales de Whisper (`base` ~145 MB o `small` ~460 MB)**
   - **Cuándo**: Se descargan solo si el usuario activa el Asistente de Voz con **Detección automática de idioma (Whisper local)**.
   - **Origen**: Descargados y almacenados localmente en caché mediante `faster-whisper` / HuggingFace Hub (`huggingface_hub` gestiona la integridad de archivos mediante hashes SHA-256 de LFS).

---

## Controles de seguridad del puente del navegador en localhost

La extensión complementaria del navegador se comunica con Hand MPRIS a través de `http://127.0.0.1:38471`. Una auditoría independiente de endurecimiento de seguridad aplica los siguientes controles en `src/hand_mpris/tab_manager.py` y `browser_extension/background.js`:

1. **Enlace exclusivo a loopback**: El servidor HTTP se enlaza estrictamente a `127.0.0.1`; nunca es accesible desde tu red local ni desde internet.
2. **Protección contra DNS Rebinding (validación de `Host`)**: Cada solicitud debe llevar un encabezado `Host` que coincida con `127.0.0.1` o `localhost` (con puerto opcional). Las solicitudes con cualquier otro encabezado `Host` se rechazan con `403 Forbidden`.
3. **Política de `Origin` exclusiva para extensiones (sin CORS comodín)**: Nunca se envía el comodín `Access-Control-Allow-Origin: *`. Las solicitudes que llevan un `Origin` de página web (p. ej., `https://evil.example`) se rechazan con `403 Forbidden`. Solo se aceptan orígenes de extensiones de navegador (`chrome-extension://`, `moz-extension://`, `safari-web-extension://`, `extension://`) y se reflejan con `Vary: Origin` y `Cache-Control: no-store`.
4. **Límite de tamaño de solicitud y validación de esquema**: `POST /ack` exige un límite estricto de `Content-Length` de `64 KB` (`65,536` bytes), devolviendo `413 Payload Too Large` en cuerpos excedidos, y requiere una carga útil en formato objeto JSON.
5. **Validación de esquema de URL y aislamiento de propiedad**:
   - Tanto `ManagedTabManager.open_url()` como `browser_extension/background.js` aceptan únicamente URLs `http://` y `https://` (rechazando `file://`, `javascript:`, `chrome://`, `data:`, etc.).
   - Los comandos se enrutan por instancia de navegador mediante `X-Instance-ID`, y `close` solo cierra pestañas abiertas y rastreadas explícitamente por Hand MPRIS — nunca pestañas abiertas por el usuario.

---

## Versiones soportadas

| Versión | Soportada |
| :--- | :--- |
| `1.1.x` *(actual: `v1.1.1`)* | Sí |
| `1.0.x` | Solo correcciones de seguridad |
| `< 1.0.0` | No (por favor actualiza a `1.1.x`) |

## Reportar una vulnerabilidad

Si descubres una vulnerabilidad de seguridad (por ejemplo, en el puente de navegador en localhost, el manejo de mensajes de la extensión, la verificación de descargas de modelos o el manejo de rutas), por favor **no** abras un issue público con detalles del exploit.

En su lugar, repórtala de forma privada mediante **GitHub Security Advisories** en el repositorio (`Security → Advisories → Report a vulnerability`) o contacta directamente con el mantenedor. Acusaremos recibo con prontitud y coordinaremos una corrección.
