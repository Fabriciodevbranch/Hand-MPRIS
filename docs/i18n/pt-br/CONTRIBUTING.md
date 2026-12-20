🌐 **Idiomas:** [English](../../../CONTRIBUTING.md) · **Português (BR)** · [Español](../es/CONTRIBUTING.md) · [Deutsch](../de/CONTRIBUTING.md) · [Français](../fr/CONTRIBUTING.md) · [日本語](../ja/CONTRIBUTING.md) · [中文](../zh/CONTRIBUTING.md) · [Русский](../ru/CONTRIBUTING.md)

# Contribuindo com o Hand MPRIS

Obrigado por considerar contribuir com o **Hand MPRIS**! Relatórios de bugs, melhorias na sensibilidade dos gestos, ideias de temas, backends para plataformas Windows/macOS e pull requests são todos muito bem-vindos.

## Configuração do Ambiente de Desenvolvimento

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

> O modelo MediaPipe `hand_landmarker.task` é baixado automaticamente na primeira execução caso ainda não esteja presente em `assets/`.

## Executando os Testes

```bash
# Suíte completa de testes
.venv/bin/pytest -v           # Linux
.\.venv\Scripts\pytest -v     # Windows

# Verificação rápida de sintaxe/bytecode
.venv/bin/python -m compileall -q src
```

## Diretrizes de Contribuição

1. **Crie uma branch a partir de `master`**: Use um nome descritivo para a branch (ex.: `fix/mouse-smoothing` ou `feat/macos-media`).
2. **Mantenha a lógica central testável offline**: Máquinas de estados de gestos, interpretação de intenções de voz, resolvedores e adaptadores de plataforma devem continuar sendo facilmente testáveis em testes unitários sem exigir webcam física ou rede ativa.
3. **Preserve a compatibilidade multiplataforma**: Proteja importações específicas de cada SO (`dbus_next`, `evdev`, `fcntl`, `pycaw`, `winrt`) para que o pacote seja importado sem erros tanto no Linux quanto no Windows.
4. **Atualize a documentação quando o comportamento mudar**: Mantenha `README.md` e `docs/architecture.drawio` sincronizados ao adicionar modos, gestos ou configurações.
5. **Abra um Pull Request contra `master`**: Certifique-se de que o CI do GitHub Actions passe tanto em `ubuntu-latest` quanto em `windows-latest`.

## Ideias e Roteiro
- **Suporte ao macOS** (CoreAudio, controle de reprodução de mídia, mouse virtual, descoberta de câmeras via AVFoundation)
- Mais temas aconchegantes e melhorias de acessibilidade
- Ajuste fino de precisão dos gestos em diferentes condições de iluminação e webcams
