# Changelog

Todas as mudanças relevantes são documentadas aqui. Formato baseado em
[Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [1.0.0] - 2026-11-25

### Adicionado
- Interface HTML/CSS em `pywebview`, com tema claro/escuro persistente.
- Gravação contínua ao minimizar; janela redutível até 520×400.
- Transcrição ao vivo com VAD local e timestamps.
- AutoSave cifrado a cada 30 s com recuperação na inicialização.
- Histórico com busca, filtros, **Remover do histórico** e **Excluir
  definitivamente** (confirmação digitando `EXCLUIR`).
- Exportação TXT e PDF, marcadores, divisão e continuação de aulas.
- `JSApi` como allowlist entre o webview e a API Python.
- Build `onedir`, instalador Inno Setup (`setup.exe`), documentação em `docs/`.

### Segurança / privacidade
- DPAPI do Windows para `preferencias.json` e arquivos de AutoSave, com
  fallback legado e compatibilidade com versões anteriores.
- Fim dos arquivos temporários de PCM em `%TEMP%`: janelas de áudio são
  transcritas diretamente da memória.
- Escape de curingas `%`, `_` e `\` na busca do histórico.
- `erro.txt` acumula mensagens com timestamp.

### Removido
- Interface antiga CustomTkinter (`views/`, `widgets/`, `theme.py`,
  `layout.py`), `pystray`, bandeja de sistema e atalho `Ctrl+Alt+S`.
