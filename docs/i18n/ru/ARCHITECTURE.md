🌐 **Языки:** [English](../../ARCHITECTURE.md) · [Português (BR)](../pt-br/ARCHITECTURE.md) · [Español](../es/ARCHITECTURE.md) · [Deutsch](../de/ARCHITECTURE.md) · [Français](../fr/ARCHITECTURE.md) · [日本語](../ja/ARCHITECTURE.md) · [中文](../zh/ARCHITECTURE.md) · **Русский**

# Hand MPRIS — Архитектура и технический справочник

Этот документ представляет собой полный технический справочник для разработчиков и продвинутых пользователей: матрицу совместимости платформ, справочные таблицы жестов, диаграмму потоков и архитектуры, структуру проекта, параметры CLI и ключи конфигурации.

---

## Поддерживаемые платформы

| Платформа | Статус | Стек медиа и громкости | Виртуальная мышь |
| :--- | :--- | :--- | :--- |
| **Linux** *(Wayland и X11)* | **Поддерживается** | Прямой D-Bus MPRIS2 (`dbus-next`) + PipeWire (`wpctl`) / PulseAudio (`pactl`) | `evdev.UInput` (`/dev/uinput`) / `xdotool` (X11) |
| **Windows** *(Windows 10 и 11)* | **Поддерживается** | Windows GSMTC (`winrt-Windows.Media.Control`) + Core Audio WASAPI (`pycaw`) / клавиши Win32 | Нативный Win32 `user32.SendInput` |
| **macOS** | **В планах (будущее)** | Запланировано для будущих релизов | Запланировано для будущих релизов |

---

## Справочник жестов

### Режим медиа (по умолчанию)
| Жест | Условие | Действие |
| :--- | :--- | :--- |
| **Открытая ладонь → Сжать кулак** | Подтверждённый переход `OPEN → CLOSED` в пределах `1.0s` | `Pause()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Сжатый кулак → Открыть ладонь** | Подтверждённый переход `CLOSED → OPEN` в пределах `1.0s` | `Play()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Свайп влево** | Открытая ладонь, горизонтальное смещение от якоря > порога | `Next()` *(с защитой от обратного отскока)* |
| **Свайп вправо** | Открытая ладонь, горизонтальное смещение от якоря > порога | `Previous()` *(с защитой от обратного отскока)* |
| **Движение вверх / вниз** | Открытая ладонь *(когда круговая громкость выключена)* | Громкость `+step%` / `-step%` *(с защитой нижних 15% кадра)* |
| **Указательный палец: круг по / против часовой** *(эксп.)* | Включена круговая регулировка громкости указательным пальцем | Громкость `+step%` (по часовой) / `-step%` (против часовой) |
| **1 палец вертикально вверх** | Включён голосовой ассистент *(удержание без движения)* | Открыть микрофон и начать запись |
| **1 палец → Закрыть ладонь** | Во время записи голоса | Распознать речь, разобрать намерение и выполнить действие |
| **2 пальца открыты** | Включён голосовой ассистент | Снять со стека и закрыть последнюю открытую приложением вкладку/окно (FILO) |

### Режим управления мышью *(экспериментальный — двуручный)*
| Жест | Действие |
| :--- | :--- |
| **Движение основной руки** *(правой или левой)* | Перемещение курсора (относительный тачпад или абсолютная карта экрана) |
| **Кольцо Большой + Указательный (основная рука)** | Левый клик *(удержание для перетаскивания, если включено)* |
| **Кольцо Большой + Средний (основная рука)** | Правый клик |
| **Удержание щипка Большой + Указательный (вторая рука)** | Плавно переключает основную руку в режим **2D-прокрутки по X и Y** до отпускания *(безопасно завершает активное перетаскивание и сбрасывает якорь)* |

### Режим фотосъёмки *(экспериментальный)*
| Жест | Действие |
| :--- | :--- |
| **Открыть → Закрыть ладонь** | Запуск настраиваемого таймера обратного отсчёта (`1`–`15s`, по умолчанию `3s`) |
| **Опустить руку и позировать** | Таймер продолжает отсчёт без рук и сохраняет чистый JPEG в `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` |

---

## Архитектура системы

Редактируемая версия в формате draw.io доступна по адресу [`docs/architecture.drawio`](../../architecture.drawio).

```mermaid
flowchart LR
    subgraph UI["Главный поток PySide6 (Qt 6) · Linux и Windows"]
        Win["HandMprisWindow\n(Широкоформатная многовкладочная панель)"]
        Dash["dashboard_widgets.py + media_card.py\n(Панель телеметрии · Индикаторы · Текущий трек · Кольцо громкости · Журнал с автопрокруткой)"]
        Themes["themes.py\n(Lavender · Soft Pink · Blue · Olive & Soft Purple · Dark)"]
        About["AboutDialog\n(Определение ОС · Авторы · Правовая инф.)"]
        Prev["QLabel Preview\n(HUD в стиле темы · Слот последнего кадра)"]
        Cfg["AppConfig\n(~/.config или %APPDATA%)"]
    end

    subgraph Vision["Постоянный поток компьютерного зрения (переиспользуемый HandTracker)"]
        Cam["CameraCapture\n(V4L2 / DirectShow · Auto/MJPEG/YUYV/YUY2 с приоритетом FPS)"]
        Track["HandTracker\n(MediaPipe 2 руки · Постоянная проверка SHA-256 через resources.py)"]
        Router["GestureService\n(Маршрутизатор app_mode + trim_process_memory при стопе)"]
        FSM["GestureRecognizer\n(Медиа + Круговая громкость)"]
        MouseT["MouseGestureTracker\n(Двуручный: основной курсор + щипок второй руки для X/Y-прокрутки)"]
        PicT["PictureCaptureController\n(Отсчёт Open->Close)"]
        Cam --> Track --> Router
        Router --> FSM
        Router --> MouseT
        Router --> PicT
    end

    subgraph Media["Кроссплатформенное медиа и аудио (asyncio)"]
        LinuxM["Linux: MprisController\n(dbus-next + wpctl / pactl)"]
        WinM["Windows: WindowsMediaController\n(GSMTC + pycaw WASAPI)"]
    end

    subgraph ExpOut["Экспериментальные выводы"]
        MouseOut["MouseInputController\n(Linux uinput/xdotool · Win32 SendInput · ΣΔ субпиксели и прокрутка)"]
        PicOut["save_picture()\n(XDG / Win32 Pictures/hand_mpris_date/)"]
    end

    subgraph Voice["Потоки голосового ассистента и моста вкладок"]
        Mic["MicrophoneRecorder\n(pw-record / sounddevice)"]
        STT["Ручной SpeechRecognition или WhisperAutoSTT\n(8 языков INT8 · Постоянный загрузчик · Автовыгрузка при стопе)"]
        Intent["voice_intents.py\n(Мультиязычный парсер намерений)"]
        Res["resolvers.py\n(ytmusicapi · YouTube · Wikidata P856 · Google)"]
        Tab["ManagedTabManager\n(Стек FILO · Защищённый мост 127.0.0.1:38471)"]
        Mic --> STT --> Intent --> Res --> Tab
    end

    Win -->|"Старт / Стоп / Живой конфиг и режим"| Router
    Router -->|"Сигнал Qt"| Prev
    Media -->|"Текущий трек + Громкость"| Dash
    FSM --> Media
    MouseT --> MouseOut
    PicT -->|"Чистый сырой BGR-кадр"| PicOut
    Intent -.->|"Голосовое управление медиа"| Media
    FSM -->|"1 палец: голос / 2 пальца: закрыть FILO"| Voice
    Media -.->|"Spotify Web Connect"| Tab
    Tab <-->|"Long-Poll / Ack (проверка Host/Origin)"| Ext["browser_extension/ (MV3 v1.1.1)\nВкладки FILO и open.spotify.com"]
```

---

## Жизненный цикл, память и усиление безопасности (v1.1.1)

- **Постоянная проверка SHA-256 для MediaPipe**: `HandTracker` принудительно проверяет закреплённую контрольную сумму SHA-256 через `resources.py` при **каждой** инициализации (как для кэшированных, так и для свежескачанных файлов `hand_landmarker.task`), отказываясь загружать подменённые или повреждённые модели.
- **Постоянный рабочий поток и стабильный RSS в циклах ВКЛ/ВЫКЛ**: `GestureService` переиспользует единый постоянный фоновый поток компьютерного зрения и лениво инициализируемый `HandTracker` между циклами `start()`/`stop()` (немедленно освобождая `CameraCapture` при `stop()` и закрывая `HandTracker` только при `shutdown()`), очищает буферы предпросмотра и `QPixmapCache`, а также вызывает `platform_info.trim_process_memory()` (`malloc_trim(0)` в Linux / `EmptyWorkingSet` в Windows).
- **Автовыгрузка Whisper и переключение моделей без гонок**: `WhisperAutoSTT` использует единый постоянный поток загрузчика с монотонно растущими токенами поколений и строгим порядком блокировок (`_load_lock` → `_state_lock`), выгружая Whisper всякий раз, когда сервис выключен, и удаляя/освобождая предыдущую модель до выделения памяти под новый размер (`base` ↔ `small`).
- **Защищённый локальный мост для браузера**: Обеспечивает привязку строго к loopback (`127.0.0.1:38471`), проверку заголовка `Host` против DNS-rebinding, валидацию `Origin` только для расширений (без wildcard CORS), лимит тела запроса `64 KB` и строгую проверку URL-схем `http(s)`.

---

## Структура проекта

```text
Hand-MPRIS/
├── LICENSE                          # Лицензия MIT
├── pyproject.toml                   # Кроссплатформенная упаковка, метаданные PyPI и маркеры ОС
├── README.md                        # Обзор для пользователей и быстрая установка
├── CONTRIBUTING.md                  # Настройка окружения разработки и правила PR
├── CHANGELOG.md                     # История релизов
├── SECURITY.md                      # Политика приватности и сообщения об уязвимостях
├── .github/
│   ├── workflows/ci.yml             # Кроссплатформенный CI (ubuntu-latest и windows-latest)
│   ├── workflows/release.yml        # Автоматическая сборка бинарников GitHub Release и PyPI
│   └── ISSUE_TEMPLATE/              # Шаблоны баг-репортов и запросов функций
├── docs/
│   ├── ARCHITECTURE.md              # Этот технический справочник
│   ├── NERD_MATH.md                 # Глубокий математический разбор (EN)
│   ├── NERD_MATH_pt-br.md           # Глубокий математический разбор (PT-BR)
│   ├── i18n/                        # Локализованная документация на 7 языках (pt-br, es, de, fr, ja, zh, ru)
│   ├── architecture.drawio          # Редактируемая диаграмма архитектуры в draw.io
│   └── screenshots/                 # Демо-GIF для README и витрина 5 тем
├── browser_extension/               # Исходная копия расширения-компаньона Manifest V3
├── src/
│   └── hand_mpris/
│       ├── __init__.py              # Версия пакета (__version__ = "1.1.1")
│       ├── main.py                  # Точка входа CLI и GUI
│       ├── resources.py             # Поиск встроенных ассетов wheel и постоянная проверка SHA-256 модели
│       ├── platform_info.py         # Определение ОС и очистка нативной памяти (malloc_trim / EmptyWorkingSet)
│       ├── config.py                # Типизированный AppConfig и сохранение в JSON
│       ├── camera.py                # Захват с нескольких камер Linux V4L2 / Windows DirectShow и согласование Auto/MJPEG/YUYV/YUY2
│       ├── tracker.py               # Обёртка MediaPipe 2-hand HandLandmarker -> HandFrame (принудительный SHA-256)
│       ├── gestures.py              # Масштабно-инвариантный автомат медиа + круговая громкость
│       ├── mouse_gestures.py        # Двуручный трекер: якорь курсора основной руки + щипок второй руки для X/Y-прокрутки
│       ├── mouse_controller.py      # Бэкенд Linux uinput/xdotool + Win32 SendInput с ΣΔ-аккумуляторами субпикселей и прокрутки
│       ├── picture_mode.py          # Таймер затвора + сохранение в XDG/Win32 Pictures
│       ├── mpris.py                 # Linux D-Bus MPRIS2 + wpctl/pactl + фабрика
│       ├── windows_media.py         # Windows GSMTC + WASAPI (pycaw) + резерв через клавиши
│       ├── voice_intents.py         # Парсер намерений на 8 языках без LLM
│       ├── resolvers.py             # YouTube Music, YouTube, Wikidata P856, поиск
│       ├── voice_search.py          # Кроссплатформенный захват микрофона и голосовой конвейер
│       ├── whisper_stt.py           # Офлайн faster-whisper INT8 для 8 языков (постоянный загрузчик + автовыгрузка при стопе)
│       ├── tab_manager.py           # Защищённый локальный HTTP-мост (стек FILO + Spotify Web Connect)
│       ├── service.py               # Координатор жизненного цикла режимов (постоянный воркер + переиспользуемый HandTracker)
│       ├── data/                    # Встроено внутрь wheel (icon.png и browser_extension/)
│       └── ui/
│           ├── app.py               # Инициализация PySide6 QApplication
│           ├── themes.py            # 5 переключаемых QSS-тем (Lavender, Soft Pink, Blue, Olive & Soft Purple, Dark)
│           ├── widgets.py           # Анимированный ToggleSwitch и строки карточек настроек
│           ├── dashboard_widgets.py # Верхняя панель телеметрии, боковая навигация, живые индикаторы, журнал с автопрокруткой и карточки тем
│           ├── media_card.py        # Живая карточка Audio & Media Status + светящийся круговой индикатор громкости
│           ├── window.py            # Широкоформатное многовкладочное окно PySide6 QMainWindow
│           ├── about_dialog.py      # Диалог «О программе» с определением ОС (About, Credits, Legal)
│           └── overlay.py           # Рендерер OpenCV HUD-оверлея с учётом темы и режима
└── tests/                           # 112 модульных тестов в 18 наборах тестов
```

---

## Использование CLI и конфигурация

```bash
# Запуск графического интерфейса
hand-mpris

# Прямой запуск в экспериментальном режиме
hand-mpris --mode mouse
hand-mpris --mode picture

# Вывести список доступных веб-камер или запустить без GUI (headless)
hand-mpris --list-cameras
hand-mpris --headless --camera /dev/video2 --player chrome --debug
```

Настройки автоматически сохраняются в `~/.config/hand-mpris/config.json` (Linux) или `%APPDATA%\hand-mpris\config.json` (Windows):
- **Оформление**: `ui_theme` (`"lavender"`, `"pink"`, `"blue"`, `"olive"`, `"dark"`)
- **Режим и камера**: `app_mode` (`"mpris"`, `"mouse"`, `"picture"`), `service_enabled`, `camera_device`, `camera_format` (`"auto"`, `"mjpeg"`, `"yuyv"`), `mirror_video`, `show_preview`, `show_tracking_overlay`, `frame_width`, `frame_height`, `target_fps`
- **Чувствительность медиа**: `swipe_sensitivity`, `volume_sensitivity`, `volume_step_percent`, `pose_responsiveness`, `swipe_cooldown_sec`, `entry_grace_sec`, `open_close_window_sec`, `bottom_edge_guard`, `require_open_for_motion`, `preferred_player`, `fallback_system_volume`
- **Голосовой ассистент**: `experimental_voice_search`, `voice_browser`, `voice_language`, `voice_auto_language`, `voice_whisper_model` (`"base"` / `"small"`), `voice_default_music_service` (`"ytmusic"` / `"youtube"`), `voice_search_engine` (`"google"` / `"duckduckgo"`), `voice_site_shortcuts`
- **Экспериментальные режимы**: `experimental_circular_volume`, `mouse_primary_hand` (`"right"` / `"left"`), `mouse_tracking_mode` (`"relative"` / `"absolute"`), `mouse_sensitivity`, `mouse_smoothing`, `mouse_pinch_sensitivity`, `mouse_active_margin`, `mouse_drag_enabled`, `picture_countdown_sec` (`1`–`15`), `picture_date_format` (по умолчанию `"dd-MM-yy"`)

---

## Расширение-компаньон для браузера (фоновые вкладки FILO и Spotify Web Connect)

Встроено непосредственно внутрь пакета (`hand_mpris/data/browser_extension/`) и открывается в один клик через **Voice Assistant → Extension Folder**:
- **Chrome / Edge / Brave**: Откройте `chrome://extensions` (или `edge://extensions`) → включите **Режим разработчика (Developer mode)** → нажмите **Загрузить распакованное расширение (Load unpacked)** → выберите папку расширения.
- **Firefox**: Откройте `about:debugging#/runtime/this-firefox` → нажмите **Загрузить временное дополнение… (Load Temporary Add-on…)** → выберите `manifest.json`.
