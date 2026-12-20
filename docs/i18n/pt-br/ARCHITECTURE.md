🌐 **Idiomas:** [English](../../ARCHITECTURE.md) · **Português (BR)** · [Español](../es/ARCHITECTURE.md) · [Deutsch](../de/ARCHITECTURE.md) · [Français](../fr/ARCHITECTURE.md) · [日本語](../ja/ARCHITECTURE.md) · [中文](../zh/ARCHITECTURE.md) · [Русский](../ru/ARCHITECTURE.md)

# Hand MPRIS — Arquitetura e Referência Técnica

Este documento reúne a referência técnica completa para desenvolvedores e usuários avançados: compatibilidade de plataformas, tabelas de referência de gestos, diagrama de arquitetura e threads, estrutura do projeto, opções de CLI e chaves de configuração.

---

## Plataformas Suportadas

| Plataforma | Status | Pilha de Mídia e Volume | Mouse Virtual |
| :--- | :--- | :--- | :--- |
| **Linux** *(Wayland e X11)* | **Suportado** | D-Bus MPRIS2 direto (`dbus-next`) + PipeWire (`wpctl`) / PulseAudio (`pactl`) | `evdev.UInput` (`/dev/uinput`) / `xdotool` (X11) |
| **Windows** *(Windows 10 e 11)* | **Suportado** | Windows GSMTC (`winrt-Windows.Media.Control`) + Core Audio WASAPI (`pycaw`) / teclas Win32 | Win32 nativo `user32.SendInput` |
| **macOS** | **Planejado (Futuro)** | Planejado para uma versão futura | Planejado para uma versão futura |

---

## Referência de Gestos

### Modo Mídia (Padrão)
| Gesto | Requisito | Ação |
| :--- | :--- | :--- |
| **Mão aberta → Fechar punho** | Transição confirmada `OPEN → CLOSED` em até `1.0s` | `Pause()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Punho fechado → Abrir mão** | Transição confirmada `CLOSED → OPEN` em até `1.0s` | `Play()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Deslizar para a Esquerda** | Mão aberta, deslocamento horizontal a partir da âncora > limiar | `Next()` *(com cooldown anti-rebote de retorno)* |
| **Deslizar para a Direita** | Mão aberta, deslocamento horizontal a partir da âncora > limiar | `Previous()` *(com cooldown anti-rebote de retorno)* |
| **Mover para Cima / Baixo** | Mão aberta *(quando o Volume Circular estiver DESLIGADO)* | Volume `+step%` / `-step%` *(protegido nos 15% inferiores)* |
| **Apontar Indicador e Girar Horário / Anti-horário** *(Exp.)* | Volume Circular com Indicador ativado | Volume `+step%` (Horário) / `-step%` (Anti-horário) |
| **1 Dedo Erguido** | Assistente de Voz ativado *(mantido parado)* | Abrir microfone e iniciar gravação |
| **1 Dedo → Fechar** | Durante a gravação de voz | Transcrever, interpretar intenção e executar ação |
| **2 Dedos Abertos** | Assistente de Voz ativado | Desempilhar e fechar a última aba/janela aberta pelo app (FILO) |

### Modo Controle de Mouse *(Experimental — Duas Mãos)*
| Gesto | Ação |
| :--- | :--- |
| **Mover a Mão Principal** *(Direita ou Esquerda)* | Mover cursor (Trackpad relativo ou mapeamento absoluto da tela) |
| **Círculo Polegar + Indicador (Mão Principal)** | Clique Esquerdo *(segurar para arrastar quando ativado)* |
| **Círculo Polegar + Médio (Mão Principal)** | Clique Direito |
| **Segurar Pinça Polegar + Indicador (Mão Secundária)** | Alterna suavemente a Mão Principal para **Rolagem 2D X & Y** até soltar *(encerra com segurança qualquer arrasto ativo e zera a âncora)* |

### Modo Captura de Foto *(Experimental)*
| Gesto | Ação |
| :--- | :--- |
| **Abrir → Fechar a Mão** | Iniciar temporizador regressivo ajustável (`1`–`15s`, padrão `3s`) |
| **Abaixar a Mão e Posar** | A contagem continua sem usar as mãos e salva um JPEG limpo em `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` |

---

## Arquitetura do Sistema

Uma versão editável no draw.io está disponível em [`docs/architecture.drawio`](../../architecture.drawio).

```mermaid
flowchart LR
    subgraph UI["Thread Principal PySide6 (Qt 6) · Linux & Windows"]
        Win["HandMprisWindow\n(Painel Widescreen com Várias Abas)"]
        Dash["dashboard_widgets.py + media_card.py\n(Barra de Telemetria · Medidores · Tocando Agora · Anel de Vol · Log Auto-Scroll)"]
        Themes["themes.py\n(Lavanda · Rosa Suave · Azul · Oliva & Roxo Suave · Escuro)"]
        About["AboutDialog\n(SO Detectado · Créditos · Legal)"]
        Prev["QLabel Preview\n(HUD Sensível ao Tema · Slot Último Quadro)"]
        Cfg["AppConfig\n(~/.config ou %APPDATA%)"]
    end

    subgraph Vision["Thread Worker de Visão Persistente (HandTracker Reutilizável)"]
        Cam["CameraCapture\n(V4L2 / DirectShow · Auto/MJPEG/YUYV/YUY2 Priorizando FPS)"]
        Track["HandTracker\n(MediaPipe 2 Mãos · SHA-256 Sempre Ativo via resources.py)"]
        Router["GestureService\n(Roteador app_mode + trim_process_memory no stop)"]
        FSM["GestureRecognizer\n(Mídia + Vol Circular)"]
        MouseT["MouseGestureTracker\n(Cursor Mão Principal + Pinça Secundária Rolagem X/Y)"]
        PicT["PictureCaptureController\n(Contagem Abrir->Fechar)"]
        Cam --> Track --> Router
        Router --> FSM
        Router --> MouseT
        Router --> PicT
    end

    subgraph Media["Mídia & Áudio Multiplataforma (asyncio)"]
        LinuxM["Linux: MprisController\n(dbus-next + wpctl / pactl)"]
        WinM["Windows: WindowsMediaController\n(GSMTC + pycaw WASAPI)"]
    end

    subgraph ExpOut["Saídas Experimentais"]
        MouseOut["MouseInputController\n(Linux uinput/xdotool · Win32 SendInput · ΣΔ Sub-Pixel & Rolagem)"]
        PicOut["save_picture()\n(XDG / Win32 Pictures/hand_mpris_date/)"]
    end

    subgraph Voice["Threads do Assistente de Voz & Ponte de Abas"]
        Mic["MicrophoneRecorder\n(pw-record / sounddevice)"]
        STT["SpeechRecognition Manual ou WhisperAutoSTT\n(8 Idiomas INT8 · Loader Persistente · Auto-Unload no Stop)"]
        Intent["voice_intents.py\n(Parser Multilíngue de Intenções)"]
        Res["resolvers.py\n(ytmusicapi · YouTube · Wikidata P856 · Google)"]
        Tab["ManagedTabManager\n(Pilha FILO · Ponte Blindada 127.0.0.1:38471)"]
        Mic --> STT --> Intent --> Res --> Tab
    end

    Win -->|"Iniciar / Parar / Config & Modo ao Vivo"| Router
    Router -->|"Sinal Qt"| Prev
    Media -->|"Tocando Agora + Volume"| Dash
    FSM --> Media
    MouseT --> MouseOut
    PicT -->|"Quadro BGR Bruto e Limpo"| PicOut
    Intent -.->|"Mídia Apenas por Voz"| Media
    FSM -->|"Voz 1 Dedo / Fechar FILO 2 Dedos"| Voice
    Media -.->|"Spotify Web Connect"| Tab
    Tab <-->|"Long-Poll / Ack (Host/Origin Verificados)"| Ext["browser_extension/ (MV3 v1.1.1)\nAbas FILO & open.spotify.com"]
```

---

## Ciclo de Vida, Memória e Endurecimento de Segurança (v1.1.1)

- **Verificação SHA-256 Sempre Ativa para o MediaPipe**: `HandTracker` impõe a verificação do SHA-256 fixado via `resources.py` em **toda** inicialização (tanto para arquivos `hand_landmarker.task` em cache quanto recém-baixados), recusando carregar modelos adulterados ou corrompidos.
- **Worker Persistente e RSS Estável em Ciclos Liga/Desliga**: `GestureService` reutiliza uma única thread daemon persistente de visão e um `HandTracker` inicializado sob demanda entre ciclos de `start()`/`stop()` (liberando `CameraCapture` imediatamente no `stop()`, fechando `HandTracker` apenas no `shutdown()`), limpa buffers de pré-visualização e `QPixmapCache`, e chama `platform_info.trim_process_memory()` (`malloc_trim(0)` no Linux / `EmptyWorkingSet` no Windows).
- **Descarregamento Automático do Whisper e Troca de Modelo sem Condições de Corrida**: `WhisperAutoSTT` usa uma única thread carregadora persistente com tokens de geração monotônicos e ordenação estrita de travas (`_load_lock` → `_state_lock`), descarregando o Whisper sempre que o serviço é desligado e liberando/coletando o lixo do modelo anterior antes de alocar um novo tamanho (`base` ↔ `small`).
- **Ponte de Navegador Localhost Blindada**: Impõe vínculo exclusivo em loopback (`127.0.0.1:38471`), verificações de `Host` contra *DNS rebinding*, validação de `Origin` restrita a extensões (sem CORS curinga), limite de corpo de `64 KB` e validação estrita de URLs `http(s)`.

---

## Estrutura do Projeto

```text
Hand-MPRIS/
├── LICENSE                          # Licença MIT
├── pyproject.toml                   # Empacotamento multiplataforma, metadados PyPI e marcadores de SO
├── README.md                        # Visão geral orientada ao visitante e instalação rápida
├── CONTRIBUTING.md                  # Configuração de dev e diretrizes de PR
├── CHANGELOG.md                     # Histórico de lançamentos
├── SECURITY.md                      # Política de privacidade e reporte de vulnerabilidades
├── .github/
│   ├── workflows/ci.yml             # CI multiplataforma (ubuntu-latest & windows-latest)
│   ├── workflows/release.yml        # Binários automatizados do GitHub Release e build PyPI
│   └── ISSUE_TEMPLATE/              # Formulários de relatório de bug e pedido de recurso
├── docs/
│   ├── ARCHITECTURE.md              # Esta referência técnica
│   ├── NERD_MATH.md                 # Mergulho matemático profundo (EN)
│   ├── NERD_MATH_pt-br.md           # Mergulho matemático profundo (PT-BR)
│   ├── i18n/                        # Documentação localizada para 7 idiomas (pt-br, es, de, fr, ja, zh, ru)
│   ├── architecture.drawio          # Diagrama editável de arquitetura do sistema no draw.io
│   └── screenshots/                 # GIF de demonstração do README e vitrine de 5 temas
├── browser_extension/               # Cópia-fonte da extensão complementar Manifest V3
├── src/
│   └── hand_mpris/
│       ├── __init__.py              # Versão do pacote (__version__ = "1.1.1")
│       ├── main.py                  # Ponto de entrada de CLI e GUI
│       ├── resources.py             # Busca de assets empacotados no wheel e verificação SHA-256 sempre ativa
│       ├── platform_info.py         # Detecção de SO e devolução nativa de memória (malloc_trim / EmptyWorkingSet)
│       ├── config.py                # AppConfig tipado e persistência em JSON
│       ├── camera.py                # Captura multi-câmera Linux V4L2 / Windows DirectShow e negociação Auto/MJPEG/YUYV/YUY2
│       ├── tracker.py               # Wrapper MediaPipe 2 mãos HandLandmarker -> HandFrame (SHA-256 imposto)
│       ├── gestures.py              # FSM de Mídia invariante à escala + Volume Circular
│       ├── mouse_gestures.py        # Âncora do cursor na mão principal + rastreador de rolagem X/Y por pinça secundária
│       ├── mouse_controller.py      # Backend Linux uinput/xdotool + Win32 SendInput com acumuladores ΣΔ sub-pixel e rolagem
│       ├── picture_mode.py          # Obturador com contagem regressiva + gravador XDG/Win32 Pictures
│       ├── mpris.py                 # Linux D-Bus MPRIS2 + wpctl/pactl + factory
│       ├── windows_media.py         # Windows GSMTC + WASAPI (pycaw) + fallback por teclas
│       ├── voice_intents.py         # Parser de intenções sem LLM em 8 idiomas
│       ├── resolvers.py             # YouTube Music, YouTube, Wikidata P856, Busca
│       ├── voice_search.py          # Captura de microfone multiplataforma e pipeline de voz
│       ├── whisper_stt.py           # faster-whisper INT8 offline em 8 idiomas (loader persistente + auto-unload no stop)
│       ├── tab_manager.py           # Ponte HTTP localhost blindada (pilha FILO + Spotify Web Connect)
│       ├── service.py               # Coordenador de ciclo de vida multimodo (worker persistente + HandTracker reutilizável)
│       ├── data/                    # Empacotado no wheel (icon.png & browser_extension/)
│       └── ui/
│           ├── app.py               # Inicialização da QApplication PySide6
│           ├── themes.py            # 5 temas QSS alternáveis (Lavanda, Rosa Suave, Azul, Oliva & Roxo Suave, Escuro)
│           ├── widgets.py           # ToggleSwitch animado e linhas de preferência em cartão
│           ├── dashboard_widgets.py # Barra superior de telemetria, barra lateral, medidores ao vivo, log auto-scroll e cartões da galeria de temas
│           ├── media_card.py        # Cartão de Status de Áudio e Mídia ao vivo + Indicador Circular de Volume brilhante
│           ├── window.py            # QMainWindow PySide6 widescreen com várias abas
│           ├── about_dialog.py      # Diálogo Sobre ciente do SO (Sobre, Créditos, Legal)
│           └── overlay.py           # Renderizador HUD OpenCV sensível ao tema e ao modo
└── tests/                           # 112 testes unitários em 18 suítes de teste
```

---

## Uso via CLI e Configuração

```bash
# Abrir a interface desktop
hand-mpris

# Iniciar diretamente em um modo experimental
hand-mpris --mode mouse
hand-mpris --mode picture

# Listar webcams utilizáveis ou rodar em modo headless (sem janela)
hand-mpris --list-cameras
hand-mpris --headless --camera /dev/video2 --player chrome --debug
```

As configurações são salvas automaticamente em `~/.config/hand-mpris/config.json` (Linux) ou `%APPDATA%\hand-mpris\config.json` (Windows):
- **Aparência**: `ui_theme` (`"lavender"`, `"pink"`, `"blue"`, `"olive"`, `"dark"`)
- **Modo e Câmera**: `app_mode` (`"mpris"`, `"mouse"`, `"picture"`), `service_enabled`, `camera_device`, `camera_format` (`"auto"`, `"mjpeg"`, `"yuyv"`), `mirror_video`, `show_preview`, `show_tracking_overlay`, `frame_width`, `frame_height`, `target_fps`
- **Sensibilidade de Mídia**: `swipe_sensitivity`, `volume_sensitivity`, `volume_step_percent`, `pose_responsiveness`, `swipe_cooldown_sec`, `entry_grace_sec`, `open_close_window_sec`, `bottom_edge_guard`, `require_open_for_motion`, `preferred_player`, `fallback_system_volume`
- **Assistente de Voz**: `experimental_voice_search`, `voice_browser`, `voice_language`, `voice_auto_language`, `voice_whisper_model` (`"base"` / `"small"`), `voice_default_music_service` (`"ytmusic"` / `"youtube"`), `voice_search_engine` (`"google"` / `"duckduckgo"`), `voice_site_shortcuts`
- **Modos Experimentais**: `experimental_circular_volume`, `mouse_primary_hand` (`"right"` / `"left"`), `mouse_tracking_mode` (`"relative"` / `"absolute"`), `mouse_sensitivity`, `mouse_smoothing`, `mouse_pinch_sensitivity`, `mouse_active_margin`, `mouse_drag_enabled`, `picture_countdown_sec` (`1`–`15`), `picture_date_format` (padrão `"dd-MM-yy"`)

---

## Extensão Complementar de Navegador (Abas FILO em Segundo Plano e Spotify Web Connect)

Empacotada diretamente dentro do pacote (`hand_mpris/data/browser_extension/`) e acessível com um clique via **Assistente de Voz → Pasta da Extensão**:
- **Chrome / Edge / Brave**: Abra `chrome://extensions` (ou `edge://extensions`) → ative o **Modo do desenvolvedor** → clique em **Carregar sem compactação** → selecione a pasta da extensão.
- **Firefox**: Abra `about:debugging#/runtime/this-firefox` → clique em **Carregar extensão temporária…** → selecione `manifest.json`.
