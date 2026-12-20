🌐 **Idiomas:** [English](../../../SECURITY.md) · **Português (BR)** · [Español](../es/SECURITY.md) · [Deutsch](../de/SECURITY.md) · [Français](../fr/SECURITY.md) · [日本語](../ja/SECURITY.md) · [中文](../zh/SECURITY.md) · [Русский](../ru/SECURITY.md)

# Política de Segurança e Privacidade

## Arquitetura de Privacidade Local em Primeiro Lugar

O Hand MPRIS utiliza sua webcam, (opcionalmente) microfone e controles de entrada do sistema; por isso, privacidade e defesa em profundidade são construídas diretamente em sua arquitetura:

- **Processamento de Vídeo 100% Local**: Os quadros da webcam são processados estritamente em memória via MediaPipe no seu computador. Nenhum vídeo ou imagem jamais sai da sua máquina (exceto fotos que você salvar explicitamente na sua pasta local de Imagens no Modo Foto). Desligar a chave geral libera imediatamente o dispositivo de câmera.
- **Zero Telemetria ou Analytics**: O Hand MPRIS não coleta métricas de uso, relatórios de falha, identificadores de publicidade nem dados de rastreamento.
- **Separação Clara entre Reconhecimento Offline e Busca Online**: O reconhecimento local (rastreamento de mãos, reconhecimento de gestos, mouse virtual e transcrição de voz com Whisper Local) é claramente separado dos serviços online opcionais que resolvem mídias ou sites que você pede explicitamente para abrir.

---

## Fluxo de Dados Offline vs. Online

| Componente | Offline / Local | Comportamento de Rede / Online |
| :--- | :---: | :--- |
| **Webcam e Rastreamento de Mão (`MediaPipe`)** | ✅ 100% local | Nenhum (após download único verificado do modelo) |
| **MPRIS / Mídia Windows / Volume / Mouse Virtual / Timer de Foto** | ✅ 100% local | Nenhum |
| **Voz STT — Detecção Automática de Idioma (`faster-whisper`)** | ✅ 100% local na CPU | Nenhum (após download opcional do modelo no HuggingFace) |
| **Voz STT — Idioma Manual (`SpeechRecognition`)** | — | Envia um clipe curto de áudio gravado para a API Google Speech Recognition quando o usuário seleciona manualmente o modo sem Whisper |
| **Resolução de Intenções de Voz** *(apenas quando o usuário solicita conteúdo online)* | — | Consulta YouTube Music (`ytmusicapi`), busca do YouTube, Wikidata (site oficial `P856`) ou abre Google / DuckDuckGo no navegador |
| **Ponte da Extensão Complementar de Navegador** | ✅ Apenas loopback | HTTP localhost estritamente vinculado a `127.0.0.1:38471` |

---

## Downloads de Modelos na Primeira Execução e Verificação de Checksum

1. **MediaPipe Hand Landmarker (`hand_landmarker.task`, ~7.5 MB)**
   - **Quando**: Baixado automaticamente na primeira execução apenas se ainda não estiver presente localmente (`assets/hand_landmarker.task` ou no diretório de dados do aplicativo do usuário).
   - **Origem**: `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
   - **Verificação de Integridade**: Conferido contra o resumo **SHA-256** fixado em toda inicialização do rastreador (`src/hand_mpris/tracker.py` → `src/hand_mpris/resources.py`), tanto para arquivos recém-baixados quanto para arquivos locais/em cache já existentes:
     ```text
     fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1
     ```
     Se um arquivo baixado ou em cache falhar na verificação SHA-256, qualquer arquivo temporário é excluído imediatamente e o Hand MPRIS recusa carregar o modelo não verificado (baixando novamente uma cópia verificada quando o download automático está ativado, ou falhando de forma segura quando desativado).
2. **Modelos Opcionais do Whisper Local (`base` ~145 MB ou `small` ~460 MB)**
   - **Quando**: Baixados apenas se o usuário ativar o Assistente de Voz com **Detecção Automática de Idioma (Whisper Local)**.
   - **Origem**: Baixados e mantidos em cache local via `faster-whisper` / HuggingFace Hub (`huggingface_hub` gerencia a integridade dos arquivos por hashes SHA-256 de LFS).

---

## Controles de Segurança da Ponte Localhost do Navegador

A extensão complementar de navegador comunica-se com o Hand MPRIS via `http://127.0.0.1:38471`. Uma revisão independente de endurecimento (*hardening*) aplica os seguintes controles em `src/hand_mpris/tab_manager.py` e `browser_extension/background.js`:

1. **Vínculo Exclusivo em Loopback**: O servidor HTTP escuta estritamente em `127.0.0.1` — nunca fica acessível pela rede local (LAN) nem pela internet.
2. **Proteção contra DNS Rebinding (Validação de `Host`)**: Toda requisição deve trazer um cabeçalho `Host` correspondente a `127.0.0.1` ou `localhost` (com porta opcional). Requisições com qualquer outro cabeçalho `Host` são rejeitadas com `403 Forbidden`.
3. **Política de `Origin` Restrita a Extensões (Sem CORS Curinga)**: O cabeçalho curinga `Access-Control-Allow-Origin: *` **nunca** é enviado. Requisições contendo um `Origin` de página web (ex.: `https://evil.example`) são rejeitadas com `403 Forbidden`. Apenas origens de extensões de navegador (`chrome-extension://`, `moz-extension://`, `safari-web-extension://`, `extension://`) são aceitas e refletidas com `Vary: Origin` e `Cache-Control: no-store`.
4. **Limite de Tamanho da Requisição e Verificação de Esquema**: `POST /ack` impõe um limite estrito de `Content-Length` de `64 KB` (`65,536` bytes), retornando `413 Payload Too Large` para corpos maiores, e exige um objeto JSON como payload.
5. **Validação de Esquema de URL e Isolamento de Propriedade**:
   - Tanto `ManagedTabManager.open_url()` quanto `browser_extension/background.js` aceitam apenas URLs `http://` e `https://` (rejeitando `file://`, `javascript:`, `chrome://`, `data:`, etc.).
   - Os comandos são roteados por instância do navegador via `X-Instance-ID`, e `close` fecha apenas abas explicitamente abertas e rastreadas pelo Hand MPRIS — nunca abas abertas pelo usuário.

---

## Versões Suportadas

| Versão | Suportada |
| :--- | :--- |
| `1.1.x` *(atual: `v1.1.1`)* | Sim |
| `1.0.x` | Apenas correções de segurança |
| `< 1.0.0` | Não (por favor, atualize para `1.1.x`) |

## Reportando uma Vulnerabilidade

Se você descobrir uma vulnerabilidade de segurança (por exemplo, na ponte localhost do navegador, no tratamento de mensagens da extensão, na verificação de download de modelos ou na manipulação de caminhos), por favor **não** abra uma issue pública com detalhes de exploração.

Em vez disso, reporte de forma privada pelo **GitHub Security Advisories** no repositório (`Security → Advisories → Report a vulnerability`) ou entre em contato diretamente com o mantenedor. Confirmaremos o recebimento rapidamente e coordenaremos a correção.
