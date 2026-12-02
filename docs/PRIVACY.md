# Privacidade e proteção de dados

O Skriv foi desenhado para funcionar **sem servidor próprio**. Áudio e
transcrições não são enviados para lugar nenhum.

## O que sai do computador

Nada durante o uso normal. A única conexão de saída é o **download do modelo
Whisper selecionado** (por padrão `small`) do Hugging Face na primeira execução
desse modelo, feito pela biblioteca `faster_whisper`. Depois disso, a transcrição
é 100% local, inclusive o filtro VAD (Silero).

Não há telemetria, analytics, chaves de API, login ou sincronização em nuvem.

## Onde os dados ficam

Tudo em `%USERPROFILE%\RakTarks\` (o nome antigo é mantido por compatibilidade):

| Arquivo/pasta | Conteúdo | Proteção |
|---|---|---|
| `preferencias.json` | tema, contexto, tamanho da janela, configuração de transcrição | DPAPI |
| `.autosave\sessao.json` | estado da sessão interrompida | DPAPI |
| `.autosave\transcricao_parcial.txt` | texto parcial | DPAPI |
| `.autosave\audio_parcial.wav` | áudio parcial | DPAPI |
| `raktarks.db` | histórico e segmentos | texto claro (SQLite) |
| `Dados\...` | aulas finalizadas (WAV, TXT, JSON) | texto claro |
| `Exportados\` | TXT/PDF exportados | texto claro |

## Como funciona o DPAPI

`src/utils/crypto.py` chama `CryptProtectData`/`CryptUnprotectData` do Windows
com entropia própria do app e o sinalizador `CRYPTPROTECT_UI_FORBIDDEN`. Arquivos
protegidos começam com o cabeçalho `SKRV1`. Não há senha para o usuário digitar:
a chave deriva do login do Windows.

Isso protege contra:

- leitura casual do arquivo em outro usuário do Windows;
- cópia do perfil para backup/OneDrive ser lida em outra máquina.

Isso **não** protege contra:

- malware executando como o **mesmo usuário** do Windows (ele pode chamar DPAPI
  para descriptografar);
- acesso físico com a senha do usuário;
- processo administrador no mesmo perfil.

Para esse nível de ameaça, use **BitLocker** ou **EFS** no perfil do Windows.

## Compatibilidade e fallback

- Arquivos sem o cabeçalho `SKRV1` (versões anteriores) continuam legíveis e
  são convertidos na próxima gravação.
- Em sistemas sem DPAPI, o app grava em texto claro para não perder o AutoSave.
- Um arquivo cifrado por **outro usuário do Windows** não é oferecido para
  recuperação: `sessao_pendente()` retorna `False` nesse caso.

## Exclusão

- **Remover do histórico**: apaga só o registro do banco; `Dados/` fica intacto.
- **Excluir definitivamente**: exige a digitação de `EXCLUIR` e apaga a pasta da
  aula. A remoção é confinada a `Dados/` — um registro com caminho fora dessa
  pasta não é apagado em disco. Não há desfazer.

## Resíduos temporários

Janelas de áudio para transcrição são passadas como `numpy.ndarray` direto ao
Faster-Whisper. Não há mais arquivos de PCM em `%TEMP%`. O AutoSave monta o WAV
em memória antes de cifrar, então também não existe cópia em claro em disco.

## Limitações conhecidas

`raktarks.db` e `Dados/` ainda são gravados em texto claro. Se precisar de
confidencialidade nesse nível, use criptografia de disco/perfil.
