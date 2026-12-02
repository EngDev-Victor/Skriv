/* Skriv — ligação entre o HTML do mockup e a SkrivAPI (via pywebview). */
(() => {
  'use strict';

  const $ = (seletor) => document.querySelector(seletor);
  const $$ = (seletor) => Array.from(document.querySelectorAll(seletor));
  const app = $('#app');
  const transcricao = $('#transcricao');
  const overlay = $('#overlay');
  const modal = $('#modal');
  const toastEl = $('#toast');

  let pronto = false;
  let editando = false;
  let categoria = '';
  let categorias = ['Aula', 'Reunião', 'Anotação'];
  let materias = [];
  let configuracao = {};
  let configTranscricao = { modelo: 'small', hotwords: '' };
  let modelosWhisper = ['tiny', 'base', 'small', 'medium', 'large-v3', 'large-v3-turbo'];
  let aulaAberta = null;
  let resultadoVisto = '';
  let textoAntesEdicao = '';
  let ultimoEstado = '';
  let modoEscolhido = app.dataset.mode || 'capture';
  let sidebarManual = false;

  const ROTULOS_ESTADO = {
    idle: ['Pronto', 'Pronto para gravar', 'Iniciar'],
    rec: ['Gravando', 'Gravando…', 'Pausar'],
    paused: ['Pausado', 'Pausado', 'Retomar'],
    busy: ['Processando', 'Transcrevendo…', 'Aguardar'],
  };

  function escapeHtml(valor) {
    return String(valor ?? '').replace(/[&<>"']/g, (caractere) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[caractere]);
  }

  function formatarTempo(segundos) {
    const total = Math.max(0, Math.floor(Number(segundos) || 0));
    const horas = String(Math.floor(total / 3600)).padStart(2, '0');
    const minutos = String(Math.floor((total % 3600) / 60)).padStart(2, '0');
    const segs = String(total % 60).padStart(2, '0');
    return `${horas}:${minutos}:${segs}`;
  }

  /* Mostra MM:SS enquanto cabe em uma hora, como no mockup. */
  function formatarPlayer(segundos) {
    const valor = formatarTempo(segundos);
    return valor.startsWith('00:') ? valor.slice(3) : valor;
  }

  function dataLocal(data) {
    const ano = data.getFullYear();
    const mes = String(data.getMonth() + 1).padStart(2, '0');
    const dia = String(data.getDate()).padStart(2, '0');
    return `${ano}-${mes}-${dia}`;
  }

  /* Converte os atalhos de período do filtro para datas reais no SQLite. */
  function intervaloDoPeriodo(valor) {
    const hoje = new Date();
    if (valor === 'hoje') return { data_inicio: dataLocal(hoje), data_fim: dataLocal(hoje) };
    if (valor === '7dias') {
      const inicio = new Date(hoje);
      inicio.setDate(hoje.getDate() - 6);
      return { data_inicio: dataLocal(inicio), data_fim: dataLocal(hoje) };
    }
    if (valor === 'mes') {
      const inicio = new Date(hoje.getFullYear(), hoje.getMonth(), 1);
      const fim = new Date(hoje.getFullYear(), hoje.getMonth() + 1, 0);
      return { data_inicio: dataLocal(inicio), data_fim: dataLocal(fim) };
    }
    return {};
  }

  function toast(mensagem) {
    if (!mensagem) return;
    toastEl.textContent = String(mensagem);
    toastEl.classList.add('visivel');
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => toastEl.classList.remove('visivel'), 3800);
  }

  async function chamar(nome, ...argumentos) {
    if (!pronto || !window.pywebview || !window.pywebview.api) return null;
    try {
      return await window.pywebview.api[nome](...argumentos);
    } catch (erro) {
      toast(`Falha ao chamar ${nome}: ${erro.message || erro}`);
      return null;
    }
  }

  function abrirModal(conteudo) {
    modal.innerHTML = conteudo;
    overlay.classList.remove('hidden');
  }

  function fecharModal() {
    overlay.classList.add('hidden');
    modal.innerHTML = '';
  }

  function textoTranscricao() {
    const bruto = (transcricao.innerText || '').trim();
    return bruto.startsWith('A transcrição aparece aqui') ? '' : bruto;
  }

  function atualizarInfo() {
    const qtd = textoTranscricao().split(/\s+/).filter(Boolean).length;
    $('#info').textContent = `${qtd} palavra${qtd === 1 ? '' : 's'} · pt-BR`;
  }

  /* Volta a tela ao estado "pronto para gravar" (novo e exclusão definitiva). */
  function limparTela() {
    aulaAberta = null;
    editando = false;
    resultadoVisto = '';
    transcricao.contentEditable = 'false';
    transcricao.classList.remove('editando');
    transcricao.textContent = 'A transcrição aparece aqui enquanto você fala.';
    const rotulo = $('[data-action="edit"] .rotulo-edit');
    if (rotulo) rotulo.textContent = 'Corrigir';
    $('#titulo-aula').value = configuracao.assunto || '';
    $('#chips').innerHTML = '';
    $('#marcadores').textContent = '';
    $('#interino').textContent = '';
    atualizarInfo();
  }

  /* ------------------------------------------------------------- snapshot */

  function criarBarras() {
    const caixa = $('#nivel');
    if (caixa.children.length) return;
    for (let i = 0; i < 11; i += 1) caixa.appendChild(document.createElement('i'));
  }

  function aplicarNivel(nivel, estado) {
    const barras = $$('#nivel i');
    barras.forEach((barra, indice) => {
      const fator = 0.35 + 0.65 * Math.abs(Math.sin((indice + 1) * 0.82 + Date.now() / 750));
      const altura = estado === 'rec' ? 3 + Math.max(0, Math.min(1, nivel)) * 23 * fator : 3;
      barra.style.height = `${altura.toFixed(1)}px`;
    });
  }

  function aplicarSnapshot(snap) {
    if (!snap) return;
    const estado = snap.estado || 'idle';
    if (estado !== ultimoEstado) {
      app.dataset.state = estado;
      const [status, mensagem, rotulo] = ROTULOS_ESTADO[estado] || ROTULOS_ESTADO.idle;
      $('#statusText').textContent = status;
      $('#estado-mic').textContent = mensagem;
      /* Os rótulos do botão principal já são trocados pelo CSS via data-state. */
      void rotulo;
      ultimoEstado = estado;
    }

    if (estado === 'rec') {
      const mic = $('#estado-mic');
      if (snap.vad === false) mic.textContent = 'Filtro VAD indisponível';
      else if (typeof snap.voz !== 'boolean') mic.textContent = 'Analisando voz…';
      else mic.textContent = snap.voz ? 'Falando' : 'Silêncio ignorado';
    }

    $('#timer').textContent = formatarPlayer(snap.tempo);
    $('#mensagem').textContent = snap.mensagem || '';
    $('#interino').textContent = snap.interino || '';
    aplicarNivel(snap.nivel, estado === 'rec' && snap.voz === true ? 'rec' : 'idle');

    const resultado = snap.resultado;
    if (resultado && JSON.stringify(resultado) !== resultadoVisto) {
      resultadoVisto = JSON.stringify(resultado);
      if (!resultado.ok) {
        toast(resultado.erro || 'Falha ao finalizar a gravação.');
      } else {
        const aulas = resultado.aulas || [];
        if (aulas.length) {
          aulaAberta = aulas[aulas.length - 1];
          if (!editando) transcricao.textContent = aulaAberta.texto || '';
          $('#titulo-aula').value = aulaAberta.assunto || aulaAberta.titulo || '';
          $('#categoria-aula').value = aulaAberta.tipo || 'Aula';
          toast(resultado.aviso || `aula salva: ${aulaAberta.titulo} · ${aulaAberta.duracao}`);
        }
        carregarRecentes(categoria);
        if ($('#view-historico').classList.contains('hidden') === false) carregarHistorico();
      }
    }

    if (!editando) {
      const aoVivo = estado === 'rec' || estado === 'paused' || estado === 'busy';
      if (aoVivo) {
        const segmentos = snap.segmentos || [];
        const linhas = segmentos
          .filter((s) => (s.texto || '').trim())
          .map((s) => `[${formatarTempo(s.inicio)}] ${s.texto}`);
        if (linhas.length) transcricao.textContent = linhas.join('\n');
      } else if (!textoTranscricao() && aulaAberta) {
        transcricao.textContent = aulaAberta.texto || '';
      }
    }
    atualizarInfo();

    const chips = $('#chips');
    chips.innerHTML = (snap.trechos || [])
      .map((trecho, indice) => {
        const rotulo = trecho.assunto || `Trecho ${indice + 1}`;
        return `<span class="chip ${trecho.fim === null ? 'ativo' : ''}">${escapeHtml(rotulo)} · ${formatarTempo(trecho.inicio)}</span>`;
      })
      .join('');
    $('#marcadores').textContent = (snap.marcadores || []).join('  ·  ');

    const duracao = snap.duracaoAudio || 0;
    $('#tempo-player').textContent = `${formatarPlayer(snap.posicao)} / ${formatarPlayer(duracao)}`;
    const rotuloReview = $('.rodape-painel .rotulo-review');
    if (rotuloReview) {
      rotuloReview.textContent = snap.reproduzindo && !snap.pausado ? '❚❚' : '▶';
    }
  }

  /* ------------------------------------------------------------- interface */

  function aplicarCompactacao() {
    const largura = window.innerWidth;
    const altura = window.innerHeight;
    app.dataset.compact = largura <= 1000 || altura <= 620 ? '1' : '0';
    app.dataset.tiny = largura <= 760 || altura <= 520 ? '1' : '0';
    if (app.dataset.compact === '0') {
      sidebarManual = false;
      app.classList.remove('sidebar-closed');
    } else if (!sidebarManual) {
      app.classList.add('sidebar-closed');
    }
  }

  function mostrarView(nome) {
    $$('.view').forEach((vista) => vista.classList.add('hidden'));
    const vista = $(`#view-${nome}`);
    if (vista) vista.classList.remove('hidden');
    $$('.item-nav').forEach((botao) => {
      botao.classList.toggle('ativo', botao.dataset.view === nome);
    });
    const titulos = {
      capture: 'Nova gravação', historico: 'Histórico', busca: 'Buscar', dashboard: 'Dashboard',
    };
    $('#titulo-topbar').textContent = titulos[nome] || nome;
    if (nome === 'historico') carregarHistorico();
    if (nome === 'dashboard') carregarDashboard();
  }

  function definirModo(modo) {
    modoEscolhido = modo;
    app.dataset.mode = modo;
    app.classList.remove('mode-focus', 'mode-expanded');
    if (modo === 'focus' || modo === 'expanded') app.classList.add(`mode-${modo}`);
    $$('[data-mode]').forEach((botao) => botao.classList.toggle('ativo', botao.dataset.mode === modo));
    if (modo !== 'capture') mostrarView('capture');
  }

  function aplicarConfig(config) {
    const contexto = config && config.contexto ? config.contexto : config || {};
    const trans = config && config.transcricao ? config.transcricao : configTranscricao;
    configuracao = { ...contexto };
    configTranscricao = { ...configTranscricao, ...trans };
    $('#titulo-aula').value = configuracao.assunto || '';
    $('#categoria-aula').value = configuracao.categoria || 'Aula';
  }

  async function carregarRecentes(tipo) {
    const lista = await chamar('recentes', tipo || '', 12);
    const caixa = $('#recentes');
    if (!lista || !lista.length) {
      caixa.innerHTML = '<div class="vazio">Nenhuma gravação ainda.</div>';
      return;
    }
    caixa.innerHTML = lista.map((aula) => `
      <button class="item-lista" data-action="open" data-id="${aula.id}">
        <span class="titulo">${escapeHtml(aula.titulo)}</span>
        <span class="meta">${escapeHtml(aula.data)} · ${escapeHtml(aula.duracao)}</span>
      </button>`).join('');
  }

  function abrirConfig() {
    const c = configuracao;
    const t = configTranscricao;
    const opcoesCategoria = categorias
      .map((valor) => `<option ${c.categoria === valor ? 'selected' : ''}>${escapeHtml(valor)}</option>`).join('');
    const opcoesImportancia = ['Normal', 'Importante', 'Cai na Prova']
      .map((valor) => `<option ${c.importancia === valor ? 'selected' : ''}>${valor}</option>`).join('');
    const opcoesModelo = modelosWhisper
      .map((valor) => `<option value="${escapeHtml(valor)}" ${t.modelo === valor ? 'selected' : ''}>${escapeHtml(valor)}</option>`).join('');
    abrirModal(`
      <h2>Contexto e transcrição</h2>
      <div class="campo"><label>Período</label><input id="c-periodo" value="${escapeHtml(c.periodo || '')}" /></div>
      <div class="campo"><label>Matéria</label><input id="c-materia" value="${escapeHtml(c.materia || '')}" /></div>
      <div class="campo"><label>Assunto (título)</label><input id="c-assunto" value="${escapeHtml(c.assunto || '')}" /></div>
      <div class="campo"><label>Professor</label><input id="c-professor" value="${escapeHtml(c.professor || '')}" /></div>
      <div class="campo"><label>Tags</label><input id="c-tags" value="${escapeHtml(c.tags || '')}" /></div>
      <div class="campo"><label>Categoria</label><select id="c-categoria">${opcoesCategoria}</select></div>
      <div class="campo"><label>Importância</label><select id="c-importancia">${opcoesImportancia}</select></div>
      <hr style="border:none;border-top:1px solid var(--border);margin:10px 0;">
      <div class="campo"><label>Modelo Whisper</label><select id="c-modelo">${opcoesModelo}</select></div>
      <div class="campo"><label>Palavras-chave (opcional)</label><input id="c-hotwords" value="${escapeHtml(t.hotwords || '')}" placeholder="ex.: mitochondria, FastAPI, RNA" /></div>
      <p class="subtitulo">Modelo maior melhora precisão, mas usa mais CPU/RAM e pode baixar arquivos na primeira execução. Palavras-chave ajudam com nomes técnicos.</p>
      <div class="acoes-modal">
        <button class="btn" data-action="modal-fechar">Cancelar</button>
        <button class="btn primario" data-action="config-salvar">Aplicar</button>
      </div>`);
  }

  async function salvarConfig() {
    const dados = {
      contexto: {
        periodo: $('#c-periodo').value,
        materia: $('#c-materia').value,
        assunto: $('#c-assunto').value,
        professor: $('#c-professor').value,
        tags: $('#c-tags').value,
        categoria: $('#c-categoria').value,
        importancia: $('#c-importancia').value,
      },
      transcricao: {
        modelo: $('#c-modelo').value,
        hotwords: $('#c-hotwords').value,
        dispositivo: 'cpu',
        compute_type: 'int8',
      },
    };
    const salvo = await chamar('salvar_config', dados);
    if (salvo) {
      aplicarConfig(salvo);
      toast('configurações atualizadas');
    }
    fecharModal();
  }

  async function abrirAula(id) {
    const resposta = await chamar('abrir', id);
    if (!resposta || !resposta.ok) return;
    aulaAberta = resposta.aula;
    transcricao.textContent = aulaAberta.texto || '';
    $('#titulo-aula').value = aulaAberta.assunto || aulaAberta.titulo;
    $('#categoria-aula').value = aulaAberta.tipo || 'Aula';
    mostrarView('capture');
    atualizarInfo();
    toast(`aula aberta: ${aulaAberta.titulo}`);
  }

  function abrirContinuar() {
    chamar('recentes', '', 30).then((lista) => {
      if (!lista || !lista.length) {
        toast('nenhuma aula encontrada para continuar');
        return;
      }
      abrirModal(`
        <h2>Continuar aula</h2>
        <p class="subtitulo">A original permanece salva; a continuação começa com o áudio anterior como base.</p>
        <div class="lista">${lista.map((aula) => `
          <button class="item-lista cartao" data-action="continuar-id" data-id="${aula.id}">
            <span class="titulo">${escapeHtml(aula.titulo)}</span>
            <span class="meta">${escapeHtml(aula.data)} · ${escapeHtml(aula.duracao)}</span>
          </button>`).join('')}</div>
        <div class="acoes-modal"><button class="btn" data-action="modal-fechar">Fechar</button></div>`);
    });
  }

  function abrirExportar() {
    abrirModal(`
      <h2>Exportar transcrição</h2>
      <p class="subtitulo">O arquivo é salvo em %USERPROFILE%\\RakTarks\\Exportados.</p>
      <div class="acoes-modal">
        <button class="btn" data-action="modal-fechar">Cancelar</button>
        <button class="btn" data-action="exportar-txt">TXT</button>
        <button class="btn primario" data-action="exportar-pdf">PDF</button>
      </div>`);
  }

  async function exportar(formato) {
    const resposta = await chamar('exportar', formato);
    fecharModal();
    if (resposta && resposta.ok) toast(`exportado: ${resposta.caminho}`);
  }

  /* ------------------------------------------------------------ historico */

  async function carregarHistorico() {
    const periodo = $('#h-periodo').value.trim();
    const inicioManual = $('#h-inicio').value.trim();
    const fimManual = $('#h-fim').value.trim();
    const filtros = {
      periodo: ['hoje', '7dias', 'mes'].includes(periodo) ? '' : periodo,
      materia: $('#h-materia').value.trim(),
      assunto: $('#h-assunto').value.trim(),
      tipo: $('#h-tipo').value.trim(),
      apenas_importantes: $('#h-importantes').checked,
      ...intervaloDoPeriodo(periodo),
      /* Datas digitadas manualmente têm prioridade sobre o atalho. */
      ...(inicioManual ? { data_inicio: inicioManual } : {}),
      ...(fimManual ? { data_fim: fimManual } : {}),
    };
    const lista = await chamar('historico', filtros);
    const caixa = $('#lista-historico');
    if (!lista || !lista.length) {
      caixa.innerHTML = '<div class="vazio">Nenhuma aula encontrada.</div>';
      return;
    }
    caixa.innerHTML = lista.map((aula) => `
      <div class="registro cartao">
        <div class="corpo">
          <h3>${escapeHtml(aula.titulo)}</h3>
          <p>${escapeHtml(aula.tipo)} · ${escapeHtml(aula.periodo)} · ${escapeHtml(aula.professor || '—')} · ${escapeHtml(aula.duracao)}<br>${escapeHtml(aula.data)}</p>
        </div>
        <button class="btn pequeno" data-action="open" data-id="${aula.id}">Abrir</button>
        <button class="btn pequeno perigo" data-action="excluir-id" data-id="${aula.id}">Excluir</button>
      </div>`).join('');
  }

  async function buscar() {
    const termo = $('#termo-busca').value.trim();
    if (!termo) return;
    const lista = await chamar('buscar', termo);
    const caixa = $('#resultados-busca');
    if (!lista || !lista.length) {
      caixa.innerHTML = '<div class="vazio">Nenhum resultado para este termo.</div>';
      return;
    }
    caixa.innerHTML = lista.map((item) => `
      <button class="registro cartao item-lista" data-action="open" data-id="${item.aula_id}">
        <div class="corpo">
          <h3>${escapeHtml(item.titulo)}</h3>
          <p>${escapeHtml(item.trecho)}</p>
        </div>
        <span class="horario">${escapeHtml(item.horario)}</span>
      </button>`).join('');
  }

  async function carregarDashboard() {
    const dados = await chamar('estatisticas');
    if (!dados) return;
    const cartoes = [
      ['Aulas', dados.aulas ?? 0],
      ['Tempo total', formatarTempo(dados.segundos || 0)],
      ['Matérias', dados.materias ?? 0],
      ['Períodos', dados.periodos ?? 0],
    ];
    $('#metricas').innerHTML = cartoes.map(([rotulo, valor]) => `
      <div class="cartao-metrica cartao"><div class="valor">${escapeHtml(valor)}</div><div class="rotulo">${rotulo}</div></div>`).join('');
    const materias = dados.por_materia || [];
    const max = Math.max(1, ...materias.map((item) => item[1]));
    $('#materias').innerHTML = materias.length ? materias.map(([nome, segundos, quantidade]) => `
      <div class="registro cartao"><div class="corpo">
        <h3>${escapeHtml(nome)}</h3>
        <div class="barra-progresso"><i style="width:${(segundos / max) * 100}%"></i></div>
        <p>${formatarTempo(segundos)} em ${quantidade} aula${quantidade === 1 ? '' : 's'}</p>
      </div></div>`).join('') : '<div class="vazio">Nenhum dado ainda.</div>';
  }

  async function copiar() {
    const texto = transcricao.innerText || '';
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(texto);
      } else {
        const auxiliar = document.createElement('textarea');
        auxiliar.value = texto;
        auxiliar.style.position = 'fixed';
        auxiliar.style.opacity = '0';
        document.body.appendChild(auxiliar);
        auxiliar.select();
        document.execCommand('copy');
        auxiliar.remove();
      }
      toast('transcrição copiada');
    } catch (erro) {
      toast('não foi possível copiar o texto');
    }
  }

  /* ---------------------------------------------------------------- ações */

  async function executarAcao(acao, alvo) {
    switch (acao) {
      case 'record': {
        const resposta = await chamar('record');
        if (resposta && !resposta.ok) {
          toast(resposta.erro);
          if (/matéria|assunto/i.test(resposta.erro)) abrirConfig();
        }
        break;
      }
      case 'pause':
        await chamar('pause');
        break;
      case 'stop': {
        const resposta = await chamar('stop');
        if (resposta && !resposta.ok) toast(resposta.erro);
        else toast('transcrevendo em segundo plano…');
        break;
      }
      case 'novo':
      case 'new': {
        const resposta = await chamar('novo');
        if (resposta && resposta.ok) {
          limparTela();
          toast('pronto para uma nova gravação');
        } else if (resposta) toast(resposta.erro);
        break;
      }
      case 'mark': {
        const resposta = await chamar('mark');
        if (resposta) toast(resposta.ok ? `marcador: ${resposta.marcador}` : resposta.erro);
        break;
      }
      case 'dividir': {
        const resposta = await chamar('dividir');
        if (resposta) toast(resposta.ok ? `trecho iniciado em ${formatarTempo(resposta.trecho.inicio)}` : resposta.erro);
        break;
      }
      case 'continuar':
        abrirContinuar();
        break;
      case 'continuar-id': {
        const resposta = await chamar('continuar', alvo.dataset.id);
        fecharModal();
        if (resposta) {
          if (!resposta.ok) toast(resposta.erro);
          else {
            aplicarConfig(resposta.contexto);
            mostrarView('capture');
            toast('continuação iniciada');
          }
        }
        break;
      }
      case 'contexto':
        abrirConfig();
        break;
      case 'config-salvar':
        await salvarConfig();
        break;
      case 'modal-fechar':
        fecharModal();
        break;
      case 'edit': {
        if (!editando && !(aulaAberta && aulaAberta.id)) {
          toast('Aula ainda não salva — corrija o texto após parar a gravação.');
          break;
        }
        editando = !editando;
        transcricao.contentEditable = String(editando);
        transcricao.classList.toggle('editando', editando);
        const rotuloEdit = alvo.querySelector('.rotulo-edit');
        const textoBotao = editando ? 'Concluir' : 'Corrigir';
        if (rotuloEdit) rotuloEdit.textContent = textoBotao;
        else alvo.textContent = textoBotao;
        if (editando) {
          textoAntesEdicao = transcricao.innerText;
          transcricao.focus();
          toast('edite o texto e clique em Concluir para salvar');
        } else {
          const salvo = await chamar('save', transcricao.innerText);
          toast(salvo && salvo.ok ? 'correções salvas' : (salvo && salvo.erro) || 'não foi possível salvar');
          atualizarInfo();
        }
        break;
      }
      case 'save': {
        const resposta = await chamar('save', transcricao.innerText);
        if (resposta) toast(resposta.ok ? 'transcrição salva' : resposta.erro);
        break;
      }
      case 'review': {
        const resposta = await chamar('review');
        if (resposta && !resposta.ok) toast(resposta.erro);
        break;
      }
      case 'copy':
        await copiar();
        break;
      case 'export':
        abrirExportar();
        break;
      case 'exportar-txt':
        await exportar('txt');
        break;
      case 'exportar-pdf':
        await exportar('pdf');
        break;
      case 'theme': {
        const novo = document.body.dataset.theme === 'dark' ? 'light' : 'dark';
        document.body.dataset.theme = novo;
        alvo.innerHTML = novo === 'dark' ? '☀&nbsp; Tema claro' : '☾&nbsp; Tema escuro';
        await chamar('tema', novo);
        break;
      }
      case 'toggle-sidebar':
        sidebarManual = true;
        app.classList.toggle('sidebar-closed');
        break;
      case 'open':
        await abrirAula(alvo.dataset.id);
        break;
      case 'buscar':
        await buscar();
        break;
      case 'filtrar-historico':
        await carregarHistorico();
        break;
      case 'limpar-historico':
        ['#h-periodo', '#h-materia', '#h-assunto', '#h-inicio', '#h-fim'].forEach((id) => { $(id).value = ''; });
        $('#h-tipo').value = '';
        $('#h-importantes').checked = false;
        await carregarHistorico();
        break;
      case 'excluir-id': {
        const id = escapeHtml(alvo.dataset.id);
        abrirModal(`
          <h2>Excluir aula</h2>
          <p class="subtitulo">Escolha o que deve ser removido.</p>
          <div class="acoes-modal">
            <button class="btn" data-action="modal-fechar">Cancelar</button>
            <button class="btn" data-action="confirmar-exclusao" data-id="${id}">Remover do histórico</button>
            <button class="btn perigo" data-action="confirmar-exclusao-definitiva" data-id="${id}">Excluir definitivamente</button>
          </div>`);
        break;
      }
      case 'confirmar-exclusao': {
        const resposta = await chamar('excluir', alvo.dataset.id);
        fecharModal();
        if (resposta && !resposta.ok) toast(resposta.erro);
        else {
          toast('registro removido do histórico; arquivos preservados');
          await carregarHistorico();
          carregarRecentes(categoria);
        }
        break;
      }
      case 'confirmar-exclusao-definitiva': {
        const id = escapeHtml(alvo.dataset.id);
        abrirModal(`
          <h2>Excluir definitivamente?</h2>
          <p class="subtitulo">Áudio, transcrição e metadados serão apagados de Dados/. Não é possível desfazer.</p>
          <label class="campo">Digite EXCLUIR para confirmar
            <input type="text" id="confirmar-exclusao-texto" autocomplete="off" />
          </label>
          <div class="acoes-modal">
            <button class="btn" data-action="excluir-id" data-id="${id}">Voltar</button>
            <button class="btn perigo" data-action="confirmar-exclusao-definitiva-sim" data-id="${id}">Apagar permanentemente</button>
          </div>`);
        const campo = $('#confirmar-exclusao-texto');
        if (campo) campo.focus();
        break;
      }
      case 'confirmar-exclusao-definitiva-sim': {
        const campo = $('#confirmar-exclusao-texto');
        if (!campo || campo.value.trim().toUpperCase() !== 'EXCLUIR') {
          toast('Digite EXCLUIR para confirmar a exclusão.');
          if (campo) campo.focus();
          break;
        }
        const resposta = await chamar('excluir_definitivamente', alvo.dataset.id);
        fecharModal();
        if (resposta && !resposta.ok) toast(resposta.erro);
        else {
          limparTela();
          toast('aula e arquivos excluídos definitivamente');
          await carregarHistorico();
          carregarRecentes(categoria);
        }
        break;
      }
      case 'recuperar-sim': {
        const resposta = await chamar('recuperar');
        fecharModal();
        if (resposta && !resposta.ok) toast(resposta.erro);
        else toast('sessão recuperada — continuando a gravação');
        break;
      }
      case 'recuperar-nao':
        await chamar('descartar');
        fecharModal();
        break;
      case 'font-more':
      case 'font-less': {
        const atual = parseFloat(getComputedStyle(transcricao).fontSize) || 14;
        const tamanho = acao === 'font-more' ? Math.min(22, atual + 1) : Math.max(10, atual - 1);
        transcricao.style.fontSize = `${tamanho}px`;
        break;
      }
      default:
        break;
    }
  }

  /* ------------------------------------------------------------- eventos */

  document.addEventListener('click', (evento) => {
    const botao = evento.target.closest('[data-action], [data-view], [data-categoria], [data-mode]');
    if (!botao) return;
    if (botao.dataset.action) {
      executarAcao(botao.dataset.action, botao);
    } else if (botao.dataset.view) {
      mostrarView(botao.dataset.view);
      if (app.dataset.compact === '1') {
        sidebarManual = false;
        app.classList.add('sidebar-closed');
      }
    } else if (botao.dataset.mode) {
      definirModo(botao.dataset.mode);
    } else if (botao.dataset.categoria !== undefined) {
      categoria = botao.dataset.categoria;
      $$('[data-categoria]').forEach((item) => item.classList.toggle('ativo', item === botao));
      carregarRecentes(categoria);
    }
  });

  overlay.addEventListener('click', (evento) => {
    if (evento.target === overlay) fecharModal();
  });

  $('#microfone').addEventListener('keydown', (evento) => {
    if (evento.key === 'Enter' || evento.key === ' ') {
      evento.preventDefault();
      executarAcao('record', $('#microfone'));
    }
  });

  $('#busca-lateral').addEventListener('keydown', (evento) => {
    if (evento.key === 'Enter') {
      $('#termo-busca').value = evento.target.value;
      mostrarView('busca');
      buscar();
    }
  });

  $('#titulo-aula').addEventListener('change', async () => {
    const assunto = $('#titulo-aula').value.trim();
    if (!assunto || assunto === configuracao.assunto) return;
    const salvo = await chamar('salvar_config', { contexto: { ...configuracao, assunto }, transcricao: configTranscricao });
    if (salvo) aplicarConfig(salvo);
  });

  $('#categoria-aula').addEventListener('change', async () => {
    const salvo = await chamar('salvar_config', { contexto: { ...configuracao, categoria: $('#categoria-aula').value }, transcricao: configTranscricao });
    if (salvo) aplicarConfig(salvo);
  });

  $('#dispositivo').addEventListener('change', (evento) => chamar('dispositivo', evento.target.value));

  document.addEventListener('keydown', (evento) => {
    const alvo = evento.target;
    const digitando = alvo && (alvo.matches('input, textarea, select') || alvo.isContentEditable);
    if ((evento.ctrlKey || evento.metaKey) && evento.key.toLowerCase() === 's') {
      evento.preventDefault();
      executarAcao('save', $('[data-action="save"]'));
      return;
    }
    if (
      digitando ||
      (alvo && alvo.closest('button, [role="button"]')) ||
      evento.ctrlKey || evento.altKey || !pronto
    ) return;
    if (evento.code === 'Space') {
      evento.preventDefault();
      executarAcao('record', $('[data-action="record"].primario'));
    } else if (evento.key.toLowerCase() === 'm') {
      evento.preventDefault();
      executarAcao('mark', $('[data-action="mark"]'));
    }
  });

  /* --------------------------------------------------------------- bootstrap */

  function preencherListas() {
    const cores = {
      Aula: 'var(--green)',
      Reunião: 'var(--blue)',
      Anotação: 'var(--sand)',
      Seminário: 'var(--accent)',
      'Trabalho em grupo': 'var(--danger)',
      Orientação: 'var(--muted)',
    };
    const seletorMateria = $('#h-materia');
    if (seletorMateria) {
      seletorMateria.innerHTML = '<option value="">Todas</option>' +
        materias.map((nome) => `<option>${escapeHtml(nome)}</option>`).join('');
    }
    const seletorCategoria = $('#categoria-aula');
    if (seletorCategoria) {
      seletorCategoria.innerHTML = categorias
        .map((nome) => `<option>${escapeHtml(nome)}</option>`).join('');
      if (configuracao.categoria) seletorCategoria.value = configuracao.categoria;
    }
    const caixaCategorias = $('.cats');
    if (caixaCategorias) {
      caixaCategorias.innerHTML =
        '<button class="ativo" data-categoria=""><span class="chip-cat" style="background:var(--muted)"></span>Todas</button>' +
        categorias.map((nome) =>
          `<button data-categoria="${escapeHtml(nome)}"><span class="chip-cat" style="background:${cores[nome] || 'var(--accent)'}"></span>${escapeHtml(nome)}</button>`
        ).join('');
    }
  }

  function preencherDispositivos(lista) {
    const seletor = $('#dispositivo');
    seletor.innerHTML = '<option value="-1">Padrão do sistema</option>';
    (lista || []).forEach((item) => {
      const opcao = document.createElement('option');
      opcao.value = String(item.indice);
      opcao.textContent = item.nome;
      seletor.appendChild(opcao);
    });
  }

  function pronta() {
    const api = window.pywebview && window.pywebview.api;
    if (!api || pronto) return;
    pronto = true;
    criarBarras();
    chamar('inicializar').then((dados) => {
      if (!dados) return;
      document.body.dataset.theme = dados.tema || 'light';
      $('[data-action="theme"]').innerHTML = dados.tema === 'dark'
        ? '☀&nbsp; Tema claro' : '☾&nbsp; Tema escuro';
      categorias = Array.isArray(dados.categorias) && dados.categorias.length
        ? dados.categorias : categorias;
      materias = Array.isArray(dados.materias) ? dados.materias : [];
      modelosWhisper = Array.isArray(dados.modelos) && dados.modelos.length ? dados.modelos : modelosWhisper;
      aplicarConfig({ contexto: dados.contexto || {}, transcricao: dados.transcricao || {} });
      preencherListas();
      preencherDispositivos(dados.dispositivos);
      carregarRecentes(categoria);
      if (dados.recuperar) {
        abrirModal(`
          <h2>Sessão não finalizada</h2>
          <p class="subtitulo">Foi encontrada uma gravação interrompida. Deseja recuperá-la e continuar de onde parou?</p>
          <div class="acoes-modal">
            <button class="btn" data-action="recuperar-nao">Descartar</button>
            <button class="btn primario" data-action="recuperar-sim">Recuperar</button>
          </div>`);
      }
    });
    setInterval(async () => aplicarSnapshot(await chamar('snapshot')), 250);
  }

  window.addEventListener('resize', aplicarCompactacao);
  aplicarCompactacao();
  window.addEventListener('pywebviewready', pronta);
  if (window.pywebview && window.pywebview.api) pronta();
})();
