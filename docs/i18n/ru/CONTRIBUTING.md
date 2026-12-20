🌐 **Языки:** [English](../../../CONTRIBUTING.md) · [Português (BR)](../pt-br/CONTRIBUTING.md) · [Español](../es/CONTRIBUTING.md) · [Deutsch](../de/CONTRIBUTING.md) · [Français](../fr/CONTRIBUTING.md) · [日本語](../ja/CONTRIBUTING.md) · [中文](../zh/CONTRIBUTING.md) · **Русский**

# Участие в разработке Hand MPRIS

Спасибо за интерес к развитию **Hand MPRIS**! Мы рады баг-репортам, улучшениям отзывчивости жестов, идеям новых тем оформления, платформенным бэкендам для Windows/macOS и вашим pull request’ам.

## Настройка среды разработки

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

> Модель MediaPipe `hand_landmarker.task` загружается автоматически при первом запуске, если её ещё нет в каталоге `assets/`.

## Запуск тестов

```bash
# Полный набор тестов
.venv/bin/pytest -v           # Linux
.\.venv\Scripts\pytest -v     # Windows

# Быстрая проверка синтаксиса байт-кода
.venv/bin/python -m compileall -q src
```

## Правила внесения изменений

1. **Ответвляйтесь от `master`**: Используйте понятное имя ветки (например, `fix/mouse-smoothing` или `feat/macos-media`).
2. **Сохраняйте возможность офлайн-тестирования ядра**: Конечные автоматы жестов, парсинг голосовых намерений, резолверы и платформенные адаптеры должны легко покрываться модульными тестами без физической веб-камеры и активного подключения к сети.
3. **Поддерживайте кроссплатформенность**: Защищайте специфичные для ОС импорты (`dbus_next`, `evdev`, `fcntl`, `pycaw`, `winrt`), чтобы пакет чисто импортировался и в Linux, и в Windows.
4. **Обновляйте документацию при изменении поведения**: Поддерживайте `README.md` и `docs/architecture.drawio` в актуальном состоянии при добавлении новых режимов, жестов или настроек.
5. **Открывайте Pull Request в ветку `master`**: Убедитесь, что GitHub Actions CI успешно проходит как на `ubuntu-latest`, так и на `windows-latest`.

## Идеи и дорожная карта
- **Поддержка macOS** (CoreAudio, управление медиа, виртуальная мышь, обнаружение камер через AVFoundation)
- Новые уютные темы оформления и улучшения доступности
- Тонкая настройка точности распознавания жестов при разном освещении и на разных веб-камерах
