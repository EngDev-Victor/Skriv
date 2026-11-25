# Avisos de terceiros

O Skriv é distribuído sob a licença MIT (ver `LICENSE`). Os componentes abaixo
têm licenças próprias e não são relicenciados por este projeto.

## Bibliotecas Python incluídas no executável

| Componente | Uso | Licença |
|---|---|---|
| faster-whisper | transcrição local | MIT |
| CTranslate2 | inferência do modelo | MIT |
| ONNX Runtime | filtro VAD Silero | MIT |
| PyAV (`av`) | leitura/decodificação de áudio | LGPL-2.1-or-later |
| tokenizers | tokenização do Whisper | Apache-2.0 |
| huggingface-hub | download/cache do modelo | Apache-2.0 |
| sounddevice / PortAudio | captura do microfone | MIT |
| NumPy | processamento de áudio | BSD-3-Clause |
| ReportLab | exportação PDF | BSD-3-Clause (com ressalvas comerciais) |
| pywebview | janela desktop | BSD-3-Clause |
| pythonnet / CLR | ponte .NET do WebView2 | MIT |

## Modelos e runtime

- **Whisper `small`**: modelo da OpenAI, licença MIT. É baixado do Hugging Face
  na primeira execução e armazenado em `~/.cache/huggingface` — **não** faz
  parte do instalador.
- **Silero VAD**: modelo incluído no pacote `faster_whisper`, licença MIT.
- **Microsoft Edge WebView2 Runtime**: componente do sistema, sujeito aos
  termos da Microsoft. Não é redistribuído dentro do `setup.exe`; o instalador
  apenas verifica sua presença e abre a página oficial se faltar.
- **Visual C++ 2015-2022 Redistributable**: redistribuível pela Microsoft,
  instalado separadamente quando o usuário fornece `vc_redist.x64.exe`.

## Interface

O layout visual foi criado para este projeto. Ícones SVG usados na interface
são desenhos simples em traço, sem fontes de terceiros incorporadas.

Para detalhes completos, consulte os arquivos de licença dentro das próprias
bibliotecas instaladas em `.venv\Lib\site-packages`.
