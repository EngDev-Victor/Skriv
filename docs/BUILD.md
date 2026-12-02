# Como gerar o instalador do Skriv

Este guia produz `installer\SkrivSetup.exe` (assistente de instalação) a partir
do código-fonte.

## Pré-requisitos do computador de build

- Windows 10/11 de 64 bits
- Python 3.12+ com **Add Python to PATH**
- [Inno Setup 6](https://jrsoftware.org/isinfo.php) (para o `setup.exe`). Se estiver faltando, o `build.bat` oferece instalar automaticamente com `winget install --id JRSoftware.InnoSetup --exact` — basta aceitar quando perguntado. Ele também procura o `ISCC.exe` no PATH, em `Program Files`, `Program Files (x86)` e `%LOCALAPPDATA%\Programs`.
- Ícone: `assets/skriv-logo.svg` é a fonte vetorial. O `build.bat` chama
  `gerar_ico.py` e cria `assets/Skriv.ico` + `assets/Skriv_logo.png`
  automaticamente. Para isso é necessário Pillow apenas no build:
  `.venv\Scripts\python.exe -m pip install pillow`. Sem Pillow, o build segue
  com o ícone padrão do Windows — nada quebra. Se você já tiver um PNG próprio,
  coloque-o em `assets\Skriv_logo.png` e ele tem prioridade sobre o vetor.
- Opcional: `installer\vc_redist.x64.exe` ( baixe
  https://aka.ms/vs/17/release/vc_redist.x64.exe ) para o instalador instalar o
  VC++ automaticamente. Sem ele, o instalador só avisa o usuário.

## Passo a passo

```cmd
cd /d "C:\Users\912757\Documents\Projeto Padrão"

rem 1. Remove a interface legada (somente arquivos não usados)
limpar_legado.bat

rem 2. Cria/atualiza o ambiente virtual e instala dependências
instalar.bat

rem 3. Validação rápida
validar.bat

rem 4. Gera dist\Skriv\Skriv.exe e installer\SkrivSetup.exe
build.bat
```

Saídas:

| Arquivo | O que é |
|---|---|
| `dist\Skriv\Skriv.exe` | executável portátil; pode ser copiado junto da pasta |
| `installer\SkrivSetup.exe` | instalador com atalhos, licença MIT e desinstalador |

## Por que `onedir` e não `--onefile`

O app carrega DLLs nativas (CTranslate2, ONNX Runtime, PyAV, PortAudio e
WebView2). Em `--onefile` elas são extraídas para `%TEMP%` a cada inicialização,
o que é lento e mais frágil. Com `--onedir`, o instalador copia a pasta inteira
para `Program Files\Skriv` — comportamento igual a um app Windows normal.

O `build.bat` usa `--collect-all` para `faster_whisper`, `ctranslate2`, `av`,
`onnxruntime`, `tokenizers`, `huggingface_hub`, `sounddevice`, `webview` e
`pythonnet`. Se você adicionar uma dependência nativa nova, adicione o
`--collect-all` correspondente.

## Pré-requisitos no computador do usuário

O `setup.exe` verifica e avisa se faltarem:

- **Microsoft Edge WebView2 Runtime** — necessário para a janela. Link:
  https://developer.microsoft.com/microsoft-edge/webview2/
- **Visual C++ 2015-2022 Redistributable x64** — necessário para CTranslate2 e
  ONNX Runtime. Link: https://aka.ms/vs/17/release/vc_redist.x64.exe

O modelo Whisper selecionado **não** vai no instalador (o padrão `small` tem ~500 MB;
modelos maiores podem passar de 1 GB). Ele é baixado do Hugging Face na primeira
transcrição com aquele modelo e fica em `~/.cache/huggingface`. Para instalação
offline, baixe o modelo antes nessa máquina ou aponte `RAKTARKS_WHISPER_MODEL`
para um modelo já em cache.

## Assinatura e SmartScreen

O `setup.exe` **não é assinado** com certificado de código. No Windows, o
primeiro download pela internet pode mostrar o aviso do SmartScreen. Para
eliminar o aviso é necessário um certificado de assinatura de código (EV é o
recomendado). A inclusão abaixo é apenas informativa e não altera o binário.

## Publicar no GitHub

O projeto ainda não era um repositório Git. Rode `publicar.bat` no `cmd`: ele
faz `git init`, cria o commit inicial com o `.gitignore` já configurado e pergunta
a URL do remote (branch `main`). Antes disso, rode `validar.bat` para não
versionar um build quebrado.

## Testes de aceitação do instalador

Instale em máquina/pasta limpa e confirme:

1. O assistente instala, cria atalho no Menu Iniciar (e opcional na área de
   trabalho) e o desinstalador remove tudo.
2. A janela abre no tema salvo e aceita reduzir até 520×400.
3. Minimizar durante a gravação mantém a captura ativa; o X salva o estado.
4. Parar uma aula gera transcrição com VAD local (sem erro de DLL/ONNX).
5. Tema escuro persiste após fechar e reabrir.
6. Exportar PDF funciona (valida o ReportLab no pacote).
7. Erros eventualmente aparecem em `%USERPROFILE%\RakTarks\erro.txt`.
