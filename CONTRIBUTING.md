# Contribuindo

Obrigado por querer ajudar! O projeto é pequeno e a regra principal é
**não redesignar a interface em Python**: o visual vive em
`src/ui/web/mockup.html` + `app.js`.

## Como começar

```cmd
git clone <seu-fork>
cd "Projeto Padrão"
call instalar.bat
call testar.bat
```

Use `cmd`, não PowerShell, se a política do Windows bloquear scripts.

## Estrutura que importa

- `src/core/api.py` — fachada `SkrivAPI`; toda ação da interface passa por ela.
- `src/ui/bridge.py` — traduz chamadas/estado para o JavaScript.
- `src/ui/js_api.py` — **allowlist**: só o que está aqui pode ser chamado pelo
  webview. Nunca exponha `ApiBridge` diretamente nem objetos com `api`,
  `storage` etc.
- `src/ui/web/app.js` — usa `window.pywebview.api`; novos botões precisam de
  `data-action` no HTML e handler no JS.
- `src/services/`, `src/audio/`, `src/transcription/` — nunca tocam o DOM.

## Regras práticas

1. Todo dado do usuário fica em `%USERPROFILE%\RakTarks\`; nada é enviado para
   servidores próprios.
2. Dados sensíveis em repouso devem passar por `src/utils/crypto.py`.
3. SQL sempre parametrizado. Caminhos de exclusão precisam ser confinados a
   `Dados/` (`StorageService.remover_pasta_aula`).
4. Novas dependências nativas precisam de `--collect-all` correspondente no
   `build.bat`, senão o exe funciona no seu PC e quebra em máquina limpa.
5. Não reintroduza bandeja, `pystray` nem chamadas de API externa.

## Antes de abrir um PR

```cmd
python -m py_compile main.py src\ui\app.py src\ui\bridge.py src\ui\js_api.py
python -m pip check
```

Descreva o que testou (minimizar gravando, X durante transcrição, tema,
520×400, AutoSave). Mudanças visuais merecem screenshot.
