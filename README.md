# Skriv

**Grave, transcreva e encontre o que foi dito nas suas aulas.**

Aplicativo desktop Windows em Python. A interface é o mockup do Claude em HTML/CSS, executado em uma janela local via **pywebview**; toda a lógica continua na fachada `SkrivAPI`. Organização por **Período → Matéria → Assunto → Aula**.

> Status: **Versão 1** — gravação com botões/atalhos, transcrição ao vivo com timestamp, divisão/continuação de aulas, AutoSave, histórico, busca, marcadores, dashboard e exportação TXT/PDF.
> Recursos de IA (resumo, flashcards, quiz, chat) **não estão implementados**.

---

## 1. Requisitos

- **Windows 10/11** com **WebView2 Runtime** e **Visual C++ 2015-2022 Redistributable (x64)** — o `setup.exe` verifica ambos e abre os links oficiais se faltarem
- Para rodar do código: **Python 3.12 ou superior** ([python.org](https://www.python.org/downloads/)), marcando **"Add Python to PATH"**
- Para gerar o instalador: **Inno Setup 6** ([download](https://jrsoftware.org/isinfo.php))
- **Microfone** conectado e permissão de acesso habilitada
- ~**700 MB livres** para o modelo de transcrição (baixado na primeira execução)
- **FFmpeg** apenas para conversão/importação futura — não é necessário para gravar em WAV

---

## 2. Instalação

**Para usar o app:** instale `SkrivSetup.exe` como qualquer programa Windows — assistente Próximo → Próximo → Instalar, atalho no Menu Iniciar e desinstalador. O instalador ainda não é assinado digitalmente, então o SmartScreen pode avisar na primeira execução.

**Para rodar a partir do código:** duplo clique em `instalar.bat`.

Manualmente, no **Prompt de Comando** (`cmd`):

```cmd
cd /d "C:\Users\912757\Documents\Projeto Padrão"
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> No `cmd`, use `cd /d` e `activate.bat`. No PowerShell, use `.\.venv\Scripts\Activate.ps1` (se bloqueado, rode uma vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`).

---

## 3. Configuração do FFmpeg (opcional)

O Skriv grava diretamente em **WAV mono 16 kHz**, aceito pelo Faster-Whisper. O FFmpeg só é usado por `src/audio/converter.py` em versões futuras.

```powershell
winget install --id Gyan.FFmpeg -E
ffmpeg -version
```

Se o comando não for reconhecido, adicione a pasta `bin` do FFmpeg ao **PATH do usuário** e reinicie o terminal.

---

## 4. Executando

Com o ambiente virtual ativo:

```cmd
python main.py
```

A janela abre com o layout do mockup: **lateral** (busca, navegação, categorias, recentes, tema e ⚙ de contexto), **barra superior** (status e modos), **microfone de estúdio** à esquerda e **painel de transcrição** à direita. O tema abre no **claro** e pode ser alternado na lateral.

Na primeira execução, o Faster-Whisper baixa o modelo configurado do Hugging Face para `~/.cache/huggingface`. É a **única** conexão de saída do app: nenhum áudio ou transcrição é enviado. A interface continua utilizável; a transcrição começa quando o download termina. Para funcionar sem internet, baixe o modelo antes (ou aponte `RAKTARKS_WHISPER_MODEL` para um modelo já presente em cache) — sem ele, a transcrição local não inicia.

### Modelos e qualidade

Você pode escolher o modelo no modal **Contexto** (⚙) ou pela variável `RAKTARKS_WHISPER_MODEL` antes da primeira configuração salva.

| Modelo | Perfil | Observação |
|---|---|---|
| `tiny` | muito rápido | menor precisão, útil para testes |
| `base` | rápido | leve, precisão limitada |
| `small` | **padrão** | bom equilíbrio inicial |
| `medium` | mais preciso | mais lento e pesado |
| `large-v3` | alta precisão | pesado; melhor com bom CPU/GPU |
| `large-v3-turbo` | alta precisão/velocidade | geralmente o melhor equilíbrio para PT-BR em máquinas capazes |

Outras variáveis: `RAKTARKS_WHISPER_DEVICE`, `RAKTARKS_WHISPER_COMPUTE`. No app atual, o padrão seguro é `cpu` + `int8`.

---

## 5. Como usar

1. Clique em **Contexto** (⚙ na lateral ou botão no painel) e preencha **matéria** e **assunto** (obrigatórios para gravar). Período, professor, tags, categoria e importância são opcionais. Você também pode escolher o **modelo Whisper** e informar **palavras-chave** (termos técnicos, siglas, nomes) para melhorar a transcrição.
2. Clique no microfone ou em **Iniciar** — ou pressione **Espaço**. O timer e as barras de nível acompanham o áudio capturado.
3. Use **Pausar/Parar**. **Espaço** inicia/para; **M** adiciona marcador; **Ctrl+S** salva a transcrição. Atalhos são ignorados enquanto você digita em campos.
4. Para trocar o assunto **sem parar**, ajuste em **Contexto** e clique em **Dividir trecho**: ao parar, cada trecho vira uma aula (`-p1`, `-p2`, …).
5. **Continuar aula** abre a lista de aulas salvas. A original permanece intacta; a continuação guarda `continuacao_de` e não retranscreve o áudio antigo.
6. Ao parar, a transcrição final roda em segundo plano. O resultado aparece no painel e nas gravações recentes.
7. **Histórico**, **Buscar** e **Dashboard** ficam na lateral. A busca ignora acentos e maiúsculas e mostra o horário exato.

### Botões do painel

| Botão | Ação |
|---|---|
| **Dividir trecho** | Fecha o trecho atual e abre outro na mesma gravação |
| **Continuar aula** | Cria uma continuação sem apagar a original |
| **Contexto** | Período, matéria, assunto, professor, tags, categoria e importância |
| **Marcar** | Marca o instante atual como Importante |
| **Rever** | Reproduz/pausa o `audio.wav` da aula aberta (sem seek) |
| **Corrigir** | Habilita a edição; clique em **Salvar** para persistir no banco e nos arquivos |
| **Copiar** | Copia a transcrição para a área de transferência |
| **Exportar** | Salva TXT ou PDF em `%USERPROFILE%\RakTarks\Exportados\` |
| **A− / A+** | Diminui/aumenta a fonte da transcrição |

A lateral também tem o seletor de **microfone**, o alternador de **tema** e os modos **Foco** (só o microfone), **Captura** (duas colunas) e **Expandido** (só o painel). O ícone ☰ mostra/esconde a lateral.

### Janela adaptável, segundo plano e VAD

O botão **minimizar** funciona normalmente (vai para a barra de tarefas) e **a gravação continua em segundo plano**: você pode usar outros aplicativos enquanto a aula é capturada. O **X** fecha o Skriv e salva o estado atual. A janela pode ser reduzida até **520×400**; o tamanho normal é lembrado na próxima abertura (maximizada, não é salva).

O áudio passa por um **detector de fala local** (VAD do Silero, embutido no Faster-Whisper) antes da transcrição: ruído e silêncio são descartados, e **nenhum áudio é enviado à nuvem** (o modelo é baixado uma única vez, como descrito acima). Durante a gravação, o status do microfone mostra **Analisando voz…**, **Falando** ou **Silêncio ignorado** — se o filtro local não carregar, aparece **Filtro VAD indisponível**. 

Para melhorar a precisão, o Skriv usa contexto da aula (matéria, assunto, professor, tags) como prompt inicial, aceita **palavras-chave** opcionais e aplica um perfil de **qualidade na finalização** (beam maior e limiares anti-alucinação). A transcrição em tempo real usa perfil leve para manter latência baixa. As janelas de áudio são transcritas diretamente da memória: não há mais arquivos temporários de PCM em `%TEMP%`.

### AutoSave e recuperação

A cada **30 segundos**, áudio e transcrição parciais são salvos em `%USERPROFILE%\RakTarks\.autosave\`, protegidos pelo DPAPI do Windows. Se o app fechar de forma inesperada, a próxima abertura pergunta se a sessão deve ser recuperada. Ao recusar, os arquivos parciais são descartados.

---

## 6. Onde os dados ficam

Tudo é **local**, em `%USERPROFILE%\RakTarks\` (nome mantido para preservar gravações antigas; o nome exibido é Skriv):

```text
RakTarks/
├── raktarks.db
├── preferencias.json
├── .autosave/
├── Exportados/
└── Dados/
    └── 1º Semestre/
        └── Estatística/
            └── Distribuição Normal/
                └── Aula_2026-11-19_09-30/
                    ├── audio.wav
                    ├── transcricao.txt
                    ├── transcricao_segmentos.json
                    ├── metadata.json
                    └── marcadores.json
```

No Histórico há duas opções: **Remover do histórico** apaga só o registro do banco e preserva os arquivos em `Dados/`; **Excluir definitivamente** pede a digitação de `EXCLUIR` e apaga também a pasta da aula (áudio, transcrição e metadados). A exclusão definitiva não pode ser desfeita.

### Privacidade e proteção dos dados

`preferencias.json` e os três arquivos de `.autosave` são cifrados com **DPAPI do Windows** (`CryptProtectData`, com entropia própria do app). Não há senha adicional: a chave vem do login do Windows. Isso protege contra leitura casual e cópias em backup/OneDrive, **mas não contra malware executando como o próprio usuário**. Para proteção nesse nível, use BitLocker ou EFS no perfil. Em sistemas sem DPAPI o app continua funcionando e grava no formato legado, para não perder o AutoSave. Arquivos criados por versões anteriores continuam legíveis e são convertidos na próxima gravação.

O banco `raktarks.db` e a pasta `Dados/` (aulas finalizadas) permanecem em texto claro por enquanto; o áudio transcrito em memória não deixa resíduos temporários. Não há telemetria, chaves de API, analytics nem provedores de nuvem no código do Skriv.

---

## 7. Arquitetura

```text
.
├── main.py                     # ponto de entrada
├── requirements.txt
├── instalar.bat / validar.bat / build.bat / limpar_legado.bat / publicar.bat
├── scripts/skriv.iss      # instalador Inno Setup
├── assets/                # logo vetorial + ícone gerado
├── gerar_ico.py           # SVG/PNG -> ICO (Pillow só no build)
├── docs/                  # BUILD.md e PRIVACY.md
├── LICENSE / THIRD_PARTY_NOTICES.md / CHANGELOG.md
└── src/
    ├── core/api.py             # SkrivAPI: fachada usada pela interface
    ├── models/                 # Lesson, Marcador, Segmento, enums
    ├── database/               # SQLite: conexão, schema, repositório, busca
    ├── audio/                  # gravador, WAV e conversão FFmpeg
    ├── transcription/          # Faster-Whisper + worker de tempo real
    ├── services/               # storage, gravação, exportação, player
    ├── utils/                  # caminhos, tempo, preferências, DPAPI (crypto.py)
    └── ui/
        ├── app.py              # janela pywebview
        ├── bridge.py           # SkrivAPI → dados do JavaScript
        ├── js_api.py           # allowlist do que o JavaScript pode chamar
        └── web/
            ├── mockup.html     # interface (HTML/CSS do mockup)
            └── app.js          # data-action, polling e renderização
```

**Decisões de design:**
- **HTML como fonte única do visual**: cores, fontes e arredondamento ficam nas variáveis CSS de `mockup.html`; nada é redesenhado em widgets Python.
- **Sem terminal**: os antigos comandos viraram botões (`data-action`) e um modal de Contexto. Atalhos: Espaço, M e Ctrl+S.
- **Fachada estável**: a ponte chama apenas `SkrivAPI`; um futuro front-end pode reaproveitar a mesma API.
- **Superfície mínima**: o webview recebe `JSApi`, não o bridge. O pywebview percorre atributos públicos do objeto exposto; sem a allowlist, o JavaScript conseguiria chamar `api.exportar(aula, destino, formato)` com qualquer destino gravável.
- **Threads isoladas**: áudio e transcrição nunca tocam o DOM. O JavaScript faz polling de `snapshot()` a cada 250 ms; a finalização roda em thread separada.
- **Sem dependências de UI mortas**: a antiga interface CustomTkinter foi aposentada; `customtkinter` e `Pillow` saíram de `requirements.txt` e do build. Se os arquivos antigos ainda estiverem no seu checkout, rode `limpar_legado.bat`.

---

## 8. Gerando o instalador (`setup.exe`)

No `cmd`:

```cmd
limpar_legado.bat
instalar.bat
validar.bat
build.bat
```

O `build.bat` gera dois resultados:

- `dist\Skriv\Skriv.exe` — pasta portátil (formato **onedir**, mais estável com DLLs nativas);
- `installer\SkrivSetup.exe` — instalador com assistente, atalhos e desinstalador (Inno Setup 6).

O PyInstaller coleta explicitamente `faster_whisper`, `ctranslate2`, `av`, `onnxruntime`, `tokenizers`, `huggingface_hub`, `sounddevice`, `webview` e `pythonnet`. O modelo Whisper **não** entra no pacote: é baixado uma vez na primeira transcrição.

Guia completo, pré-requisitos, ícone opcional e testes de aceitação: **[docs/BUILD.md](docs/BUILD.md)**.

---

## 9. Documentação

- [docs/BUILD.md](docs/BUILD.md) — como gerar o exe e o instalador
- [docs/PRIVACY.md](docs/PRIVACY.md) — DPAPI, download do modelo, limites de privacidade
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) — licenças de terceiros
- [CHANGELOG.md](CHANGELOG.md) — histórico de versões
- [CONTRIBUTING.md](CONTRIBUTING.md) — como contribuir
- [LICENSE](LICENSE) — MIT

---

## 10. Solução de problemas

| Sintoma | Causa provável / solução |
|---|---|
| Janela abre em branco | Instale o WebView2 Runtime; veja se `src\ui\web\mockup.html` existe |
| `sounddevice não está instalado` | `pip install sounddevice` |
| Nenhum áudio capturado | Verifique o microfone no seletor e a permissão do Windows |
| Download do modelo falha | Verifique internet e espaço em `~/.cache/huggingface` |
| Transcrição lenta | Use `RAKTARKS_WHISPER_MODEL=base` ou `tiny` |
| PDF falha | `pip install reportlab` (TXT funciona sem ele) |
| Sessão pendente toda hora | Recupere ou descarte no aviso inicial |
| `.exe` fecha sem mensagem | Veja `%USERPROFILE%\RakTarks\erro.txt` |
| Instalador avisa que falta WebView2 | Instale o [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) e rode o setup novamente |
| Instalador avisa que falta VC++ | Instale o [VC++ 2015-2022 x64](https://aka.ms/vs/17/release/vc_redist.x64.exe); para automatizar, coloque `vc_redist.x64.exe` em `installer\` antes de rodar `build.bat` |
| Janela em branco só no exe | Confira se `dist\Skriv\src\ui\web\mockup.html` existe (o `--add-data` é obrigatório) |
| `build.bat` não acha o Inno Setup | Aceite a instalação automática com winget quando perguntado, ou instale o [Inno Setup 6](https://jrsoftware.org/isinfo.php) e rode `build.bat` novamente |
| SmartScreen bloqueia o setup | Instalador não assinado; clique em **Mais informações → Executar assim mesmo** ou assine com certificado de código |

---

## 11. Preparado para o futuro (não implementado)

- Resumo, flashcards, quizzes e mapa mental
- Chat/pergunta sobre as transcrições e busca semântica
- Importação de áudios externos via FFmpeg (`src/audio/converter.py`)
- Exportação avançada com capa e sumário
- Interface para celular/web consumindo `SkrivAPI`
