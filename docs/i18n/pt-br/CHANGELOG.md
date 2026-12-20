🌐 **Idiomas:** [English](../../../CHANGELOG.md) · **Português (BR)** · [Español](../es/CHANGELOG.md) · [Deutsch](../de/CHANGELOG.md) · [Français](../fr/CHANGELOG.md) · [日本語](../ja/CHANGELOG.md) · [中文](../zh/CHANGELOG.md) · [Русский](../ru/CHANGELOG.md)

# Histórico de Alterações (Changelog)

Todas as mudanças notáveis no **Hand MPRIS** são documentadas neste arquivo.

## [1.1.1] - 2026-12-16
### Segurança
- **Verificação SHA-256 Sempre Ativa para o MediaPipe**: `HandTracker` agora impõe a verificação SHA-256 via `resources.py` em **toda** inicialização (tanto para arquivos `hand_landmarker.task` em cache quanto recém-baixados), em vez de apenas quando o arquivo está ausente, colocando o carregamento em tempo de execução em total conformidade com `SECURITY.md`.
### Corrigido
- **Ciclo de Vida do Whisper e Condições de Corrida**:
  - Descarrega o Whisper local imediatamente sempre que o serviço de rastreamento é desligado (`stop()`, encerramento do worker ou atualizações de configuração enquanto parado).
  - Carregamento de modelos serializado com tokens de geração para que `unload()` cancele/descarte pré-carregamentos obsoletos em andamento, trocas de modelo (`base` ↔ `small`) liberem e coletem o lixo do modelo anterior **antes** de alocar o novo (nunca mantendo ambos na RAM) e carregamentos duplicados/concorrentes reutilizem uma única instância do modelo.
- **Crescimento de Memória em Ciclos de Liga/Desliga do Serviço**:
  - Reutiliza uma única thread daemon persistente de visão + `HandTracker` inicializado sob demanda (fechando apenas no `shutdown()` do aplicativo, enquanto ainda libera a webcam imediatamente no `stop()`), evitando vazamentos de encerramento do MediaPipe LiteRT/XNNPACK e proliferação de arenas malloc por thread da glibc no Linux.
  - Reutiliza uma única thread daemon carregadora persistente em `WhisperAutoSTT`, limpa buffers de pré-visualização do Qt / `QPixmapCache` ao parar e devolve arenas livres do alocador nativo (`malloc_trim(0)` no Linux / `EmptyWorkingSet` no Windows).

## [1.1.0] - 2026-12-16
### Adicionado
- **Interface Painel Widescreen com Várias Abas**: Interface PySide6 redesenhada com barra superior de telemetria em tempo real (`Webcam`, `MPRIS / Mode`, `Voice`, `FPS`, chave global de Serviço), trilho lateral de navegação com ícones e rótulos (`Home`, `Gestures`, `Air-Mouse`, `Picture`, `Voice`, `Themes`, `Settings`, `About`), medidores de atividade de gestos sensíveis ao modo, log de ações com rolagem automática e carimbo de data/hora, e faixa de telemetria de CPU/RAM.
- **Cartão de Status de Áudio e Mídia ao Vivo**: Exibe capa do álbum em reprodução, título e artista, botões clicáveis `Previous` / `Play-Pause` / `Next`, linha do tempo de progresso e um **Indicador Circular de Volume** brilhante personalizado sincronizado com Linux MPRIS2 / PipeWire / PulseAudio e Windows GSMTC / WASAPI.
- **5º Tema — Oliva & Roxo Suave**: Adicionadas superfícies oliva terrosas e acolhedoras combinadas com destaques em roxo-lavanda suave ao lado de Lavanda (Padrão), Rosa Suave & Branco, Azul Aconchegante e Crepúsculo Escuro, com uma aba visual interativa de galeria de **Temas**.
- **Negociação de Formato de Pixel da Câmera Priorizando FPS**: Adicionada caixa de seleção `Auto` / `MJPEG` / `YUYV` (Linux V4L2) e `Auto` / `MJPEG` / `YUY2` (Windows DirectShow) ao lado da Resolução. `Auto` negocia diretamente com o driver da câmera, preferindo MJPEG quando o YUV sem compressão limita a resolução ou o FPS e priorizando FPS sobre qualidade.
- **Modo Air-Mouse de Duas Mãos (Mão Principal + Pinça Secundária para Rolagem X/Y)**: Escolha **Direita** ou **Esquerda** como mão principal nas configurações do Air-Mouse; fazer a pinça de Polegar + Indicador na mão secundária alterna suavemente a mão principal para rolagem 2D X/Y no Linux (`evdev.UInput` / `xdotool`) e no Windows (`Win32 SendInput`) até soltar.
### Alterado
- O log de ações agora adiciona entradas cronologicamente na parte inferior e rola automaticamente até o registro mais recente.
- O HUD da pré-visualização da câmera normaliza setas/traços de forma limpa para fontes do OpenCV e mantém larguras de coluna estáveis entre os modos.

## [1.0.1] - 2026-12-15
### Adicionado
- **Download Automático do Modelo MediaPipe**: Baixa automaticamente `hand_landmarker.task` na primeira execução se estiver ausente (sem necessidade de download manual).
- **Empacotamento Seguro para Wheel**: `icon.png` empacotado dentro de `hand_mpris/data/` com metadados completos e classificadores do PyPI em `pyproject.toml`.
- **Infraestrutura Comunitária Open-Source**: CI multiplataforma no GitHub Actions (`ubuntu-latest` e `windows-latest`), modelos de Issue/PR, `CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md`, vitrine de temas e seção de Privacidade no README.
### Removido
- Removido o arquivo legado obsoleto `assets/lavender.css` do GTK4.

## [1.0.0] - 2026-12-15
### Adicionado
- **Suporte Multiplataforma para Linux e Windows** *(macOS marcado como recurso futuro planejado)*:
  - Controle nativo de mídia no Windows via GSMTC (`winrt-Windows.Media.Control`) e volume principal WASAPI via `pycaw` (com fallback por teclas Win32 de mídia/volume).
  - Backend nativo de mouse virtual Win32 `user32.SendInput` (Relativo e Absoluto em área de trabalho virtual).
  - Descoberta de webcams Windows DirectShow / Media Foundation, Known Folders (`FOLDERID_Pictures`), armazenamento de configuração em `%APPDATA%` e descoberta de navegadores no Windows.
- **Interface Desktop Unificada em PySide6 (Qt 6)**:
  - Interface aconchegante baseada em cartões consistente no Linux e no Windows (sem depender de bindings de sistema GTK4 no Linux).
  - **4 Temas Alternáveis ao Vivo**: **Lavanda (Padrão)**, **Rosa Suave & Branco**, **Azul Aconchegante** e **Crepúsculo Escuro**, com sobreposições da câmera harmonizadas com o tema.
  - **Diálogo Sobre Ciente do SO**: Detecta e exibe automaticamente o sistema operacional anfitrião (ex.: `Linux · Ubuntu ... (Wayland)` ou `Windows · Windows 11`), Informações de Depuração copiáveis, aba **Créditos** separada e aba **Software de Terceiros**.

## [0.3.0] - 2026-12-12
### Alterado
- Promovido o **Assistente de Voz** (comandos de voz com um dedo, plataforma de reprodução padrão, mecanismo de busca, seletor de navegador, detecção automática local em 8 idiomas com Whisper, tamanho do modelo Whisper, idioma manual de fala e controle de abas em segundo plano FILO) da área Experimental para sua própria seção dedicada.
### Adicionado
- **Modo Experimental de Controle de Mouse**: Ponteiro virtual rastreado pela mão (`evdev.UInput` / `xdotool`), modos alternáveis Relativo (trackpad) e Absoluto (mapeamento de tela), Polegar+Indicador para Clique Esquerdo / segurar para arrastar, Polegar+Médio para Clique Direito e UI dinâmica adaptada ao modo.
- **Modo Experimental de Captura de Foto**: Disparador com contagem regressiva sem usar as mãos via gesto Mão Aberta → Fechada (`1–15s`), anel de contagem regressiva Lavanda e flash do obturador na pré-visualização, salvando JPEGs limpos em `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` com formato de data configurável (`dd-MM-yy` por padrão).
- **Volume Circular Experimental com o Indicador**: Aponte o dedo indicador para a tela e gire no sentido horário (Volume +) / anti-horário (Volume −) no modo MPRIS, coexistindo sem conflito com o Assistente de Voz de 1 dedo erguido.

## [0.2.1] - 2026-12-12
### Adicionado
- **Fallback para Spotify Web Connect**: Extensão MV3 (`browser_extension/`) detecta abas `open.spotify.com` e controla Play/Pause/Next/Previous quando o Spotify Connect transmite para outro dispositivo e o navegador desregistra o D-Bus MPRIS2.
- Roteamento multi-instância da extensão de navegador via `X-Instance-ID` e verificação de propriedade das abas.

## [0.2.0] - 2026-12-08
### Adicionado
- **Roteador de Intenções de Voz** multilíngue sem LLM com suporte a playlists/músicas do YouTube Music (`ytmusicapi`), sobrescrita para vídeos do YouTube, busca uniforme de sites via API pública Wikidata `P856`, pesquisa Google/DuckDuckGo e comandos de voz diretos ao MPRIS.
- **Pilha de Abas FILO (LIFO)** autoritativa em Python para fechamento de abas com dois dedos.

## [0.1.0] - 2026-12-06
### Adicionado
- Lançamento inicial: controle MPRIS2 por gestos da mão na webcam (Abrir/Fechar para Play & Pause, deslizamento Esquerda/Direita baseado em âncora para trocar faixas, volume contínuo em passos Cima/Baixo com fallback PipeWire), seletor multi-câmera V4L2, interface desktop GTK4 Lavanda, busca por voz offline opcional em 8 idiomas via `faster-whisper` e licença MIT.
