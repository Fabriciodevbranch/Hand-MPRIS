🌐 **Idiomas:** [English](../../../CONTRIBUTING.md) · [Português (BR)](../pt-br/CONTRIBUTING.md) · **Español** · [Deutsch](../de/CONTRIBUTING.md) · [Français](../fr/CONTRIBUTING.md) · [日本語](../ja/CONTRIBUTING.md) · [中文](../zh/CONTRIBUTING.md) · [Русский](../ru/CONTRIBUTING.md)

# Contribuir a Hand MPRIS

¡Gracias por considerar contribuir a **Hand MPRIS**! Los reportes de errores, mejoras en la fluidez de los gestos, ideas de temas, backends para plataformas Windows/macOS y pull requests son muy bienvenidos.

## Configuración del entorno de desarrollo

### Linux
```bash
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e ".[dev]"
```

### Windows (PowerShell)
```powershell
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python -m venv .venv
.\.venv\Scripts\pip install --upgrade pip
.\.venv\Scripts\pip install -e ".[dev]"
```

> El modelo de MediaPipe `hand_landmarker.task` se descarga automáticamente en el primer inicio si todavía no está presente en `assets/`.

## Ejecución de pruebas

```bash
# Suite completa de pruebas
.venv/bin/pytest -v           # Linux
.\.venv\Scripts\pytest -v     # Windows

# Verificación rápida de sintaxis mediante bytecode
.venv/bin/python -m compileall -q src
```

## Pautas de contribución

1. **Crea una rama desde `master`**: Usa un nombre descriptivo (p. ej., `fix/mouse-smoothing` o `feat/macos-media`).
2. **Mantén la lógica central comprobable sin conexión**: Las máquinas de estados de gestos, el analizador de intenciones de voz, los resolvedores y los adaptadores de plataforma deben poder probarse de forma unitaria sin requerir una cámara web física ni conexión a internet activa.
3. **Preserva la compatibilidad multiplataforma**: Protege las importaciones específicas de cada SO (`dbus_next`, `evdev`, `fcntl`, `pycaw`, `winrt`) para que el paquete se importe limpiamente tanto en Linux como en Windows.
4. **Actualiza la documentación cuando cambie el comportamiento**: Mantén sincronizados `README.md` y `docs/architecture.drawio` al añadir modos, gestos o configuraciones.
5. **Abre un Pull Request contra `master`**: Asegúrate de que GitHub Actions CI pase tanto en `ubuntu-latest` como en `windows-latest`.

## Ideas y hoja de ruta
- **Soporte para macOS** (CoreAudio, reproducción multimedia, ratón virtual, detección de cámaras con AVFoundation)
- Más temas acogedores y mejoras de accesibilidad
- Ajuste fino de la precisión de gestos en distintas condiciones de iluminación y configuraciones de cámara web
