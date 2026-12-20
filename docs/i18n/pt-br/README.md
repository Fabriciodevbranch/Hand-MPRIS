<div align="center">

🌐 **Idiomas:** [English](../../../README.md) · **Português (BR)** · [Español](../es/README.md) · [Deutsch](../de/README.md) · [Français](../fr/README.md) · [日本語](../ja/README.md) · [中文](../zh/README.md) · [Русский](../ru/README.md)

# Hand MPRIS

### Controle seu computador sem encostar nele.

**v1.1.1 · Código aberto · Linux & Windows · Privacidade em primeiro lugar & Acessível** *(macOS planejado)*

[![CI](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml/badge.svg)](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Fabriciodevbranch/Hand-MPRIS?color=7E57C2)](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-7E57C2.svg)](../../../LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3B82F6.svg)](https://www.python.org/)

<br />

<img src="../../screenshots/demo.gif" alt="Demonstração do Hand MPRIS: painel widescreen, cartão de Status de Áudio e Mídia em tempo real, dial circular de volume, assistente de voz com 1 dedo, mouse virtual de duas mãos com rolagem X/Y e 5 temas alternáveis" width="800" />

</div>

---

### O Que Você Pode Fazer com um Aceno de Mão

- **Controle por gestos & status de mídia ao vivo** — Feche a mão para pausar, abra para reproduzir, deslize para a esquerda/direita para avançar/voltar faixas e mova para cima/baixo (ou desenhe círculos com o indicador) para ajustar o volume no Spotify, Chrome, Edge, Firefox, VLC e **Spotify Web Connect**. Veja o que está tocando direto no cartão **Status de Áudio & Mídia** do app, com capa do álbum, barra de progresso, controles clicáveis e um indicador circular brilhante de volume.
- **Comandos de voz** — Levante 1 dedo para falar naturalmente em **8 idiomas** (português, inglês, espanhol, alemão, francês, japonês, chinês e russo) com detecção automática offline via Whisper local. Toque artistas no YouTube Music, abra vídeos do YouTube ou qualquer site, pesquise no Google ou controle a reprodução — e levante **2 dedos** para fechar apenas as abas que o Hand MPRIS abriu.
- **Mouse virtual de duas mãos & temporizador de foto** *(Modos Experimentais opcionais)* — Escolha **mão principal Direita ou Esquerda** para controlar o mouse virtual com suavidade (círculo Polegar + Indicador = Clique Esquerdo / Arrastar, Polegar + Médio = Clique Direito) e **faça uma pinça de Polegar + Indicador com a mão secundária** para transformar a mão principal em uma **roda de rolagem 2D suave nos eixos X e Y**. Ou mude para o **Modo Captura de Foto** para uma contagem regressiva sem usar as mãos, salvando por data na sua pasta Imagens.

---

## Privacidade e Acessibilidade desde a Concepção

Um aplicativo que usa sua **webcam, microfone e entrada do sistema** deve conquistar sua confiança desde a primeira linha:

- **Visão 100% Local e Zero Telemetria** — Cada quadro da webcam é processado estritamente na memória do seu PC via MediaPipe. Nenhuma imagem, vídeo, métrica ou relatório de erro sai da sua máquina. Desligue a chave geral e o hardware da câmera é liberado imediatamente (o LED da câmera apaga).
- **Reconhecimento de Voz Offline** — Ative **Detecção Automática de Idioma (Whisper Local)** para transcrever fala em 8 idiomas de forma 100% offline na sua CPU — sem conta de IA na nuvem nem chave de API.
- **Ponte de Navegador Localhost Blindada** — A extensão complementar opcional comunica-se exclusivamente com `127.0.0.1:38471`, com verificação de cabeçalho `Host` contra *DNS rebinding*, validação de `Origin` restrita a extensões (sem CORS curinga `*`), verificação estrita de URLs `http(s)` e fechamento apenas de abas rastreadas (suas próprias abas nunca são tocadas).
- **Conforto Acessível e Sem Toque** — Projetado para controle sem toque na mesa, na cozinha, no sofá ou em fluxos assistivos: gestos suaves, mouse virtual de duas mãos para destros ou canhotos com rolagem X/Y, controle de mídia por voz, sensibilidade/debounce configuráveis e **5 temas confortáveis para os olhos** (incluindo Oliva & Roxo Suave e Crepúsculo Escuro).

---

## Instalação Rápida

### Opção 1: Downloads Prontos *(Recomendado — Sem Configurar Python)*
Baixe o pacote pré-compilado mais recente em **[GitHub Releases](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)**:
- **Windows (10 e 11)**: Baixe `hand-mpris-windows-x64.zip`, extraia e execute **`HandMPRIS.exe`**.
- **Linux (x64)**: Baixe `hand-mpris-linux-x64.tar.gz`, extraia e execute **`./hand-mpris`**.

### Opção 2: Instalar com `pip`
```bash
pip install git+https://github.com/Fabriciodevbranch/Hand-MPRIS.git
hand-mpris
```

### Opção 3: A partir do Código-Fonte *(Para Desenvolvimento)*
<details>
<summary>Mostrar comandos de instalação pelo código-fonte (Linux e Windows)</summary>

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

*(No Linux, certifique-se de ter `wireplumber` / `pipewire-bin` e `libportaudio2` instalados para o fallback de volume do sistema e captura de voz.)*

</details>

---

## Offline vs. Online e Downloads na Primeira Execução

Acreditamos em transparência total sobre o que permanece no seu PC e o que acessa a rede:

| Recurso | Roda Offline (Local) | Usa Rede (Online) |
| :--- | :---: | :--- |
| **Rastreamento de mão, gestos de mídia, volume circular, mouse virtual, timer de foto** | ✅ 100% | Nunca |
| **Transcrição de voz (Detecção Automática / Whisper Local)** | ✅ 100% | Nunca *(após o download opcional do modelo)* |
| **Transcrição de voz (Modo Idioma Manual)** | — | Envia um clipe curto de áudio para o Google STT via `SpeechRecognition` |
| **Ações de mídia por voz** *(“pausar”, “próxima”, “aumentar volume”)* | ✅ 100% | Nunca *(usando Whisper Local)* |
| **Busca de mídia / web por voz** *(“tocar The Killers”, “abrir R7”, “pesquisar …”)* | — | Consulta YouTube Music, YouTube, Wikidata ou Google / DuckDuckGo para abrir o link solicitado no seu navegador |
| **Extensão complementar de navegador** | ✅ 100% | Apenas localhost (`127.0.0.1:38471`) |

**Downloads de Modelos na Primeira Execução e Ciclo de Vida de Memória:**
- **Hand Landmarker (`~7.5 MB`, obrigatório uma vez):** Na primeira execução (se não estiver empacotado localmente), o Hand MPRIS baixa `hand_landmarker.task` do armazenamento do Google MediaPipe para sua pasta local de dados do app e **impõe a verificação do checksum SHA-256 fixado em toda inicialização** (tanto para arquivos em cache quanto recém-baixados).
- **Whisper Local (`~145 MB` `base` ou `~460 MB` `small`, opcional):** Baixado do HuggingFace Hub **apenas** se você ativar o Assistente de Voz com **Detecção Automática de Idioma (Whisper Local)**. O Whisper **descarrega automaticamente da RAM sempre que o serviço é desligado**, e trocar o tamanho do modelo libera o modelo anterior antes de carregar o novo.

Consulte **[SECURITY.md](SECURITY.md)** para o hash SHA-256 fixado e a arquitetura de segurança da ponte de navegador.

---

## Recursos e Capturas de Tela

<p align="center">
  <img src="../../screenshots/themes_showcase.png" alt="Hand MPRIS v1.1.1 — Painel widescreen com várias abas nos temas Lavanda, Oliva &amp; Roxo Suave, Crepúsculo Escuro (Air-Mouse de Duas Mãos com Rolagem) e a Galeria de 5 Temas" width="100%" />
</p>

- **Painel Widescreen com Várias Abas**: Seções dedicadas na barra lateral para **Início**, **Gestos**, **Air-Mouse**, **Foto**, **Voz**, **Temas**, **Configurações** e **Sobre**, com pílulas de status ao vivo no topo (`Webcam`, `MPRIS / Mode`, `Voice`, `FPS`), medidores de gestos em tempo real, log de ações com carimbo de data/hora e rolagem automática, e telemetria de CPU/RAM.
- **Cartão de Status de Áudio e Mídia ao Vivo**: Exibe a capa do álbum em reprodução, título e artista, botões clicáveis Anterior / Reproduzir-Pausar / Próxima, barra de progresso e um anel circular de volume sincronizado com MPRIS2, PipeWire/PulseAudio e Windows GSMTC/WASAPI.
- **5 Temas Alternáveis ao Vivo**: **Lavanda** (padrão), **Rosa Suave & Branco**, **Azul Aconchegante**, **Oliva & Roxo Suave** e **Crepúsculo Escuro** — construídos sobre uma interface unificada em **PySide6 (Qt 6)** com aparência idêntica no Linux e no Windows.
- **Negociação Inteligente de Câmera Priorizando FPS**: Escolha **Auto**, **MJPEG** ou **YUYV** (Linux V4L2) / **YUY2** (Windows DirectShow) logo ao lado da Resolução — `Auto` negocia diretamente com o driver da webcam, preferindo MJPEG sempre que o YUV sem compressão limitar a resolução ou a taxa de quadros.
- **Rolagem de Mouse com Duas Mãos**: Escolha **Direita** ou **Esquerda** como mão principal nas configurações do Air-Mouse e mantenha uma **pinça de Polegar + Indicador na mão secundária** para rolar suavemente nos eixos X e Y com a mão principal.
- **Extensão de Navegador Empacotada**: Clique em **Voz → Pasta da Extensão** dentro do app para carregar a extensão incluída para Chrome/Edge/Firefox, habilitando o fechamento de abas em segundo plano e o controle do **Spotify Web Connect**.

---

## Como Funciona (Fluxo do App)

```mermaid
flowchart LR
    Cam["Entrada da Webcam\nV4L2 / DirectShow\nAuto · MJPEG · YUYV/YUY2"] --> Track["MediaPipe 2 Mãos\n21 Marcos 3D\nSHA-256 Sempre Verificado"]
    Track --> Router{"Modo Ativo\n(GestureService)"}

    Router -->|"Modo Mídia"| MediaFSM["Reconhecedor de Gestos\nAbrir/Fechar · Swipes · Vol\nVolume Circular c/ Indicador"]
    Router -->|"Modo Air-Mouse"| MouseFSM["Mouse Duas Mãos\nCursor/Pinças na Principal\nPinça Secundária → Rolagem 2D"]
    Router -->|"Modo Foto"| PicFSM["Disparador c/ Contagem\nAbrir → Fechar (1–15s)"]

    MediaFSM -->|"Play · Pause · Pular · Vol"| OS_Media["Backend de Mídia & Áudio\nLinux MPRIS2 / PipeWire\nWindows GSMTC / WASAPI"]
    MediaFSM -->|"Voz c/ 1 Dedo"| Voice["Whisper Local (8 Idiomas)\nIntenções & Resolvedores\n(Descarrega ao Parar)"]
    MediaFSM -->|"Fechar c/ 2 Dedos"| Bridge["Ponte Localhost Reforçada\n127.0.0.1:38471 · Pilha FILO\nExtensão MV3 do Navegador"]
    Voice -->|"Música · Vídeo · Site · Busca"| Bridge
    Voice -.->|"Comandos de Voz de Mídia"| OS_Media
    OS_Media -.->|"Spotify Web Connect"| Bridge

    MouseFSM -->|"ΣΔ Sub-Pixel & Rolagem"| OS_Mouse["Saída Mouse Virtual\nLinux uinput / xdotool\nWindows Win32 SendInput"]
    PicFSM -->|"Quadro Limpo"| OS_Pic["Pasta Imagens\nhand_mpris_data/*.jpg"]

    Router -.->|"HUD · Medidores · Log"| UI["Painel PySide6 (5 Temas)\nStatus de Mídia & Anel de Vol"]
    OS_Media -.->|"Tocando Agora & Volume"| UI
```

*Para o diagrama completo por threads, mapa de módulos e referência de configuração, veja [ARCHITECTURE.md](ARCHITECTURE.md) ou abra [docs/architecture.drawio](../../architecture.drawio).*

---

## Roteiro de Distribuição

| Distribuição | Status |
| :--- | :--- |
| **GitHub Releases (`.exe` para Windows e pacote Linux)** | Automatizado em branches `release/*` via [`.github/workflows/release.yml`](../../../.github/workflows/release.yml) |
| **Python Wheel / PyPI (`hand-mpris`)** | Pronto para wheel (`icon.png` + `browser_extension/` empacotados) |
| **Linux AppImage / Snap / AUR / Microsoft Store** | Planejado |
| **macOS** | Planejado para uma versão futura |

---

## Contribuição e Documentação

- **[Arquitetura e Referência Técnica](ARCHITECTURE.md)** — Matriz de compatibilidade de plataformas, tabelas completas de gestos (incluindo Rolagem com Air-Mouse de Duas Mãos), diagrama Mermaid do pipeline, arquitetura de ciclo de vida e memória da v1.1.1, opções de CLI e chaves de configuração.
- **[A Matemática Nerd por Trás do Hand MPRIS](NERD_MATH.md)** — Mergulho profundo na matemática de tensores e cores do OpenCV, largura de banda USB YUYV vs. MJPEG DCT, escala por unidade-palma sob perspectiva fraca, acúmulo angular via `atan2(cross, dot)`, filtragem EMA variante no tempo e quantização sub-pixel sigma-delta.
- **[Diagrama de Arquitetura Editável](../../architecture.drawio)** — Abra diretamente no draw.io / diagrams.net.
- **Documentação em 8 Idiomas (`docs/i18n/`)** — Todos os arquivos de documentação estão disponíveis em English, Português (BR), Español, Deutsch, Français, 日本語, 中文 e Русский pela barra de idiomas `🌐` no topo de cada página.
- **[Guia de Contribuição](CONTRIBUTING.md)** — Configuração de desenvolvimento, testes e checklist de PR.
- **[Histórico de Alterações](CHANGELOG.md)** · **[Segurança e Privacidade](SECURITY.md)** · **[Licença MIT](../../../LICENSE)**
