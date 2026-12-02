"""Ponte entre o HTML do Skriv e a fachada `SkrivAPI`.

O JavaScript chama estes métodos através de `JSApi` (allowlist em `js_api.py`),
não diretamente: o pywebview percorre atributos públicos do objeto exposto.
Aqui só há tradução de tipos (Lesson/dict) e tratamento de erros amigáveis;
toda a lógica de gravação, banco e transcrição continua na API.
"""

from __future__ import annotations

import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from ..audio.vad import vad_disponivel
from ..audio.wav_utils import ler_pcm_wav
from ..core.api import SkrivAPI
from ..database.repository import FiltroHistorico
from ..models.enums import Importancia, TipoAula
from ..models.lesson import Lesson, Segmento
from ..utils import preferencias
from ..utils.paths import obter_diretorio_app
from ..utils.time_utils import data_para_texto, formatar_tempo

CONTEXTO_PADRAO: dict[str, str] = {
    "periodo": "1º Semestre",
    "materia": "",
    "assunto": "",
    "professor": "",
    "tags": "",
    "categoria": TipoAula.AULA.value,
    "importancia": Importancia.NORMAL.value,
}
TRANSCRICAO_PADRAO: dict[str, str] = {
    "modelo": "small",
    "dispositivo": "cpu",
    "compute_type": "int8",
    "hotwords": "",
}
MODELOS_WHISPER = ["tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"]
ESTADOS_ATIVOS = {"gravando", "pausado", "transcrevendo"}
REGEX_TIMESTAMP = re.compile(r"^\[?(\d{2}):(\d{2}):(\d{2})\]?\s*(.*)$")


def _formatar_tempo(segundos: float) -> str:
    return formatar_tempo(segundos)


class ApiBridge:
    """Tradução entre a `SkrivAPI` e o webview (ver `JSApi` para a allowlist)."""

    def __init__(self, api: SkrivAPI | None = None) -> None:
        self._api = api or SkrivAPI()
        salvo = preferencias.obter("contexto", {})
        salvo = salvo if isinstance(salvo, dict) else {}
        self._contexto: dict[str, str] = {
            chave: str(salvo.get(chave, valor) or valor)
            for chave, valor in CONTEXTO_PADRAO.items()
        }
        trans = preferencias.obter("transcricao", {})
        trans = trans if isinstance(trans, dict) else {}
        self._transcricao: dict[str, str] = {
            chave: str(trans.get(chave, valor) or valor)
            for chave, valor in TRANSCRICAO_PADRAO.items()
        }
        if self._transcricao["modelo"] not in MODELOS_WHISPER:
            self._transcricao["modelo"] = TRANSCRICAO_PADRAO["modelo"]
        self._aula_atual: Lesson | None = None
        self._resultado: dict[str, Any] | None = None
        self._erro_msg = ""
        self._lock = threading.RLock()
        self._aplicar_transcricao()

    # -------------------------------------------------------------- helpers
    def _erro(self, mensagem: str) -> dict[str, Any]:
        self._erro_msg = mensagem
        return {"ok": False, "erro": mensagem}

    @staticmethod
    def _destino_unico(caminho: Path) -> Path:
        """Evita sobrescrever exportações anteriores com o mesmo nome."""
        if not caminho.exists():
            return caminho
        for indice in range(2, 1000):
            candidato = caminho.with_name(
                f"{caminho.stem}-{indice}{caminho.suffix}"
            )
            if not candidato.exists():
                return candidato
        return caminho

    @staticmethod
    def _aula_dict(aula: Lesson) -> dict[str, Any]:
        linhas = [
            f"[{_formatar_tempo(s.inicio)}] {s.texto}"
            for s in aula.segmentos
            if s.texto.strip()
        ]
        if not linhas and aula.conteudo.strip():
            linhas = [aula.conteudo.strip()]
        return {
            "id": aula.id,
            "titulo": aula.assunto or aula.titulo,
            "periodo": aula.periodo,
            "materia": aula.materia,
            "assunto": aula.assunto,
            "professor": aula.professor,
            "tags": aula.tags,
            "tipo": aula.tipo,
            "importancia": aula.importancia,
            "data": data_para_texto(aula.data_inicio.isoformat()),
            "duracao": _formatar_tempo(aula.duracao_segundos),
            "linhas": linhas,
            "texto": "\n".join(linhas),
            "marcadores": [m.rotulo for m in aula.marcadores],
            "caminho_audio": aula.caminho_audio,
        }

    def _segmentos_do_texto(self, texto: str) -> list[Segmento]:
        segmentos: list[Segmento] = []
        for linha in texto.splitlines():
            if not linha.strip():
                continue
            encontrado = REGEX_TIMESTAMP.match(linha.strip())
            if encontrado:
                horas, minutos, segundos, conteudo = encontrado.groups()
                inicio = int(horas) * 3600 + int(minutos) * 60 + int(segundos)
                segmentos.append(Segmento(inicio, inicio, conteudo.strip()))
            else:
                inicio = segmentos[-1].inicio if segmentos else 0.0
                segmentos.append(Segmento(inicio, inicio, linha.strip()))
        return segmentos

    # --------------------------------------------------------------- startup
    def _aplicar_transcricao(self) -> None:
        self._api.engine.configurar_modelo(
            tamanho=self._transcricao["modelo"],
            dispositivo=self._transcricao["dispositivo"],
            tipo_calculo=self._transcricao["compute_type"],
        )
        hotwords = self._transcricao.get("hotwords", "")
        aula = self._aula_atual
        if aula is not None:
            self._api.recording.definir_contexto_transcricao(aula, hotwords=hotwords)
        elif self._api.snapshot.estado in ("gravando", "pausado"):
            # Sem aula aberta no bridge, usa contexto salvo.
            aula_ctx = Lesson(
                periodo=self._contexto.get("periodo", ""),
                materia=self._contexto.get("materia", ""),
                assunto=self._contexto.get("assunto", ""),
                professor=self._contexto.get("professor", ""),
                tags=self._contexto.get("tags", ""),
                tipo=self._contexto.get("categoria", TipoAula.AULA.value),
            )
            self._api.recording.definir_contexto_transcricao(aula_ctx, hotwords=hotwords)

    def inicializar(self) -> dict[str, Any]:
        """Carrega tema, contexto, microfones e eventual sessão pendente."""
        tema = preferencias.obter("tema", "light")
        try:
            materias = self._api.listar_valores("materia")
        except Exception:
            materias = []
        return {
            "tema": tema if tema in ("light", "dark") else "light",
            "contexto": dict(self._contexto),
            "transcricao": dict(self._transcricao),
            "modelos": list(MODELOS_WHISPER),
            "recuperar": bool(self._api.sessao_pendente()),
            "dispositivos": self.dispositivos(),
            "categorias": TipoAula.valores(),
            "materias": materias,
        }

    def tema(self, valor: str) -> dict[str, Any]:
        tema = "dark" if valor == "dark" else "light"
        preferencias.salvar(tema=tema)
        return {"ok": True, "tema": tema}

    def dispositivos(self) -> list[dict[str, Any]]:
        try:
            import sounddevice as sd

            dispositivos = sd.query_devices()
            return [
                {"indice": indice, "nome": f"{indice}: {item['name']}"}
                for indice, item in enumerate(dispositivos)
                if item.get("max_input_channels", 0) > 0
            ]
        except Exception:
            return []

    def dispositivo(self, indice: Any) -> dict[str, Any]:
        try:
            numero = int(indice)
        except (TypeError, ValueError):
            numero = -1
        self._api.definir_dispositivo(numero)
        return {"ok": True}

    # -------------------------------------------------------------- snapshot
    def snapshot(self) -> dict[str, Any]:
        """Estado atual, chamado pelo polling do navegador (a cada 250 ms)."""
        self._api.verificar_autosave()
        snap = self._api.snapshot
        estado = snap.estado
        visivel = {
            "parado": "idle",
            "gravando": "rec",
            "pausado": "paused",
            "transcrevendo": "busy",
        }.get(estado, "idle")
        interino = snap.texto.strip().split(" ")
        return {
            "estado": visivel,
            "estadoBruto": estado,
            "tempo": round(snap.tempo_segundos, 2),
            "nivel": round(max(0.0, min(1.0, snap.nivel)), 3),
            "voz": (
                None
                if snap.voz_detectada is None
                else bool(snap.voz_detectada)
            ),
            "vad": vad_disponivel(),
            "mensagem": snap.mensagem or self._erro_msg,
            "interino": " ".join(interino[-6:]) if interino and estado != "parado" else "",
            "segmentos": [s.to_dict() for s in snap.segmentos],
            "marcadores": [m.rotulo for m in snap.marcadores],
            "trechos": [t.to_dict() for t in snap.trechos],
            "resultado": self._resultado,
            "reproduzindo": self._api.player.em_reproducao,
            "pausado": self._api.player.pausado,
            "posicao": round(self._api.player.posicao_segundos, 2),
            "duracaoAudio": round(self._api.player.duracao_segundos, 2),
        }

    def config(self) -> dict[str, Any]:
        return {"contexto": dict(self._contexto), "transcricao": dict(self._transcricao)}

    def salvar_config(self, dados: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            contexto = dados.get("contexto", dados)
            contexto = contexto if isinstance(contexto, dict) else {}
            for chave in CONTEXTO_PADRAO:
                if chave in contexto:
                    self._contexto[chave] = str(contexto[chave]).strip()
            if self._contexto["categoria"] not in TipoAula.valores():
                self._contexto["categoria"] = TipoAula.AULA.value
            if self._contexto["importancia"] not in Importancia.valores():
                self._contexto["importancia"] = Importancia.NORMAL.value
            if not self._contexto["periodo"]:
                self._contexto["periodo"] = "1º Semestre"

            trans = dados.get("transcricao", {})
            trans = trans if isinstance(trans, dict) else {}
            modelo_anterior = self._transcricao.get("modelo", TRANSCRICAO_PADRAO["modelo"])
            for chave in TRANSCRICAO_PADRAO:
                if chave in trans:
                    self._transcricao[chave] = str(trans[chave]).strip()
            if self._transcricao["modelo"] not in MODELOS_WHISPER:
                self._transcricao["modelo"] = TRANSCRICAO_PADRAO["modelo"]
            self._transcricao["dispositivo"] = "cpu"
            self._transcricao["compute_type"] = "int8"

            estado = self._api.snapshot.estado
            if self._transcricao["modelo"] != modelo_anterior and estado in ESTADOS_ATIVOS:
                self._transcricao["modelo"] = modelo_anterior
                return self._erro("Pare a gravação antes de trocar o modelo de transcrição.")

            preferencias.salvar(contexto=dict(self._contexto), transcricao=dict(self._transcricao))
            self._aplicar_transcricao()
            if self._api.snapshot.estado in ("gravando", "pausado"):
                self._api.definir_contexto_trecho(dict(self._contexto))
            return {"contexto": dict(self._contexto), "transcricao": dict(self._transcricao)}

    # ------------------------------------------------------------- gravação
    def record(self) -> dict[str, Any]:
        estado = self._api.snapshot.estado
        if estado == "parado":
            return self.iniciar()
        if estado == "gravando":
            self._api.pausar()
            return {"ok": True, "estado": "paused"}
        if estado == "pausado":
            self._api.retomar()
            return {"ok": True, "estado": "rec"}
        return self._erro("A transcrição final ainda está sendo processada.")

    def pause(self) -> dict[str, Any]:
        if self._api.snapshot.estado == "gravando":
            self._api.pausar()
        return {"ok": True}

    def iniciar(self) -> dict[str, Any]:
        if not self._contexto["materia"].strip() or not self._contexto["assunto"].strip():
            return self._erro("Defina matéria e assunto em Contexto (⚙) antes de gravar.")
        aula = Lesson(
            periodo=self._contexto["periodo"].strip() or "1º Semestre",
            materia=self._contexto["materia"].strip(),
            assunto=self._contexto["assunto"].strip(),
            professor=self._contexto["professor"].strip(),
            tags=self._contexto["tags"].strip(),
            tipo=self._contexto["categoria"],
            importancia=self._contexto["importancia"],
        )
        self._erro_msg = ""
        self._resultado = None
        self._aula_atual = aula
        try:
            self._api.iniciar_gravacao(aula)
        except Exception as erro:
            self._aula_atual = None
            return self._erro(f"Não foi possível iniciar a gravação: {erro}")
        return {"ok": True, "estado": "rec"}

    def stop(self) -> dict[str, Any]:
        if self._api.snapshot.estado not in ("gravando", "pausado"):
            return self._erro("Não há gravação ativa para parar.")

        def ao_concluir(resultado: Any, erro: str | None) -> None:
            with self._lock:
                if erro or resultado is None:
                    self._resultado = {"ok": False, "erro": str(erro or "Falha ao finalizar")}
                    return
                aulas = getattr(resultado, "aulas", None) or [resultado.aula]
                self._aula_atual = aulas[-1]
                self._resultado = {
                    "ok": True,
                    "aviso": resultado.aviso or "",
                    "aulas": [self._aula_dict(aula) for aula in aulas],
                }

        self._api.finalizar_async(ao_concluir=ao_concluir)
        return {"ok": True, "estado": "busy"}

    def novo(self) -> dict[str, Any]:
        if self._api.snapshot.estado in ESTADOS_ATIVOS:
            return self._erro("Pare a gravação antes de começar outra.")
        with self._lock:
            self._api.player.parar()
            self._aula_atual = None
            self._resultado = None
            self._erro_msg = ""
        return {"ok": True}

    def mark(self, tipo: str = "Importante") -> dict[str, Any]:
        marcador = self._api.adicionar_marcador(tipo or "Importante")
        if marcador is None:
            return self._erro("Inicie a captura antes de marcar.")
        return {"ok": True, "marcador": marcador.rotulo}

    def dividir(self) -> dict[str, Any]:
        if self._api.snapshot.estado not in ("gravando", "pausado"):
            return self._erro("Inicie a captura antes de dividir.")
        trecho = self._api.dividir_trecho(dict(self._contexto))
        if trecho is None:
            return self._erro(self._api.snapshot.mensagem or "Não foi possível dividir o trecho.")
        return {"ok": True, "trecho": trecho.to_dict()}

    def continuar(self, aula_id: Any) -> dict[str, Any]:
        if self._api.snapshot.estado in ESTADOS_ATIVOS:
            return self._erro("Há uma gravação ativa. Pare antes de continuar.")
        aula = self._api.obter_aula(int(aula_id))
        if aula is None:
            return self._erro("Aula não encontrada.")
        try:
            self._api.preparar_continuacao(aula)
        except Exception as erro:
            return self._erro(f"Não foi possível continuar a aula: {erro}")
        self._contexto.update(
            {
                "periodo": aula.periodo,
                "materia": aula.materia,
                "assunto": aula.assunto,
                "professor": aula.professor,
                "tags": aula.tags,
                "categoria": aula.tipo,
            }
        )
        preferencias.salvar(contexto=dict(self._contexto))
        self._aula_atual = aula
        self._api.recording.definir_contexto_transcricao(aula, hotwords=self._transcricao.get("hotwords", ""))
        self._resultado = None
        return {"ok": True, "contexto": dict(self._contexto), "aula": self._aula_dict(aula)}

    # ---------------------------------------------------------- transcrição
    def abrir(self, aula_id: Any) -> dict[str, Any]:
        if self._api.snapshot.estado in ESTADOS_ATIVOS:
            return self._erro("Pare a gravação antes de abrir outra aula.")
        aula = self._api.obter_aula(int(aula_id))
        if aula is None:
            return self._erro("Aula não encontrada.")
        with self._lock:
            self._aula_atual = aula
            self._api.player.parar()
            self._api.recording.definir_contexto_transcricao(aula, hotwords=self._transcricao.get("hotwords", ""))
            if aula.caminho_audio and Path(aula.caminho_audio).exists():
                try:
                    self._api.player.carregar(ler_pcm_wav(aula.caminho_audio))
                except Exception:
                    pass
        return {"ok": True, "aula": self._aula_dict(aula)}

    def save(self, texto: str) -> dict[str, Any]:
        with self._lock:
            aula = self._aula_atual
            if aula is None or aula.id is None:
                return self._erro("Abra uma aula salva ou finalize uma gravação antes de salvar.")
            try:
                self._api.salvar_transcricao(aula, self._segmentos_do_texto(texto or ""))
            except Exception as erro:
                return self._erro(f"Não foi possível salvar: {erro}")
            return {"ok": True, "aula": self._aula_dict(aula)}

    def review(self) -> dict[str, Any]:
        if self._api.snapshot.estado in ESTADOS_ATIVOS:
            return self._erro("Pare a gravação antes de ouvir o áudio.")
        with self._lock:
            aula = self._aula_atual
            if aula is None or not aula.caminho_audio:
                return self._erro("Abra uma aula salva para ouvir o áudio.")
            if not self._api.player.em_reproducao and self._api.player.duracao_segundos <= 0:
                try:
                    self._api.player.carregar(ler_pcm_wav(aula.caminho_audio))
                except Exception as erro:
                    return self._erro(f"Não foi possível ler o áudio: {erro}")
            try:
                self._api.player.alternar()
            except Exception as erro:
                return self._erro(str(erro))
            return {"ok": True, "reproduzindo": self._api.player.em_reproducao}

    def exportar(self, formato: str = "txt") -> dict[str, Any]:
        aula = self._aula_atual
        if aula is None or aula.id is None:
            return self._erro("Abra uma aula salva ou finalize uma gravação antes de exportar.")
        extensao = "pdf" if str(formato).lower() == "pdf" else "txt"
        destino = (
            obter_diretorio_app()
            / "Exportados"
            / f"{self._api.nome_sugerido(aula)}.{extensao}"
        )
        destino = self._destino_unico(destino)
        try:
            caminho = self._api.exportar(aula, destino, extensao)
        except Exception as erro:
            return self._erro(f"Não foi possível exportar: {erro}")
        return {"ok": True, "caminho": str(caminho)}

    # --------------------------------------------------------------- dados
    def recentes(self, tipo: str = "", limite: int = 12) -> list[dict[str, Any]]:
        try:
            return [self._aula_dict(a) for a in self._api.listar_recentes(int(limite), tipo or "")]
        except Exception:
            return []

    def historico(self, filtros: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        dados = filtros or {}
        filtro = FiltroHistorico(
            periodo=str(dados.get("periodo", "")),
            materia=str(dados.get("materia", "")),
            assunto=str(dados.get("assunto", "")),
            tipo=str(dados.get("tipo", "")),
            data_inicio=str(dados.get("data_inicio", "")),
            data_fim=str(dados.get("data_fim", "")),
            apenas_importantes=bool(dados.get("apenas_importantes", False)),
        )
        try:
            return [self._aula_dict(a) for a in self._api.listar_aulas(filtro)]
        except Exception as erro:
            self._erro_msg = str(erro)
            return []

    def excluir(self, aula_id: Any) -> dict[str, Any]:
        if self._api.snapshot.estado in ESTADOS_ATIVOS:
            return self._erro("Pare a gravação antes de excluir uma aula.")
        try:
            alvo = int(aula_id)
            self._api.excluir_aula(alvo)
            if self._aula_atual is not None and self._aula_atual.id == alvo:
                with self._lock:
                    self._api.player.parar()
                    self._aula_atual = None
                    self._resultado = None
            return {"ok": True}
        except Exception as erro:
            return self._erro(f"Não foi possível excluir o registro: {erro}")

    def excluir_definitivamente(self, aula_id: Any) -> dict[str, Any]:
        """Apaga registro e arquivos; chamado só após confirmação explícita no JS."""
        if self._api.snapshot.estado in ESTADOS_ATIVOS:
            return self._erro("Pare a gravação antes de excluir uma aula.")
        try:
            alvo = int(aula_id)
            self._api.excluir_definitivamente(alvo)
            if self._aula_atual is not None and self._aula_atual.id == alvo:
                with self._lock:
                    self._api.player.parar()
                    self._aula_atual = None
                    self._resultado = None
            return {"ok": True}
        except Exception as erro:
            return self._erro(f"Não foi possível excluir a aula e seus arquivos: {erro}")

    def buscar(self, termo: str) -> list[dict[str, Any]]:
        try:
            return [
                {
                    "aula_id": r.aula_id,
                    "titulo": f"{r.materia} — {r.assunto}",
                    "data": r.data_inicio,
                    "timestamp": round(r.timestamp, 2),
                    "horario": _formatar_tempo(r.timestamp),
                    "trecho": r.trecho,
                }
                for r in self._api.buscar(str(termo))
            ]
        except Exception:
            return []

    def estatisticas(self) -> dict[str, Any]:
        try:
            return self._api.estatisticas()
        except Exception:
            return {}

    # ---------------------------------------------------------- recuperação
    def recuperar(self) -> dict[str, Any]:
        try:
            if not self._api.recuperar_sessao():
                return self._erro("Não foi possível recuperar a sessão salva.")
            trechos = self._api.snapshot.trechos
            if trechos:
                for chave in ("periodo", "materia", "assunto", "professor", "tags"):
                    valor = getattr(trechos[0], chave, "")
                    if valor:
                        self._contexto[chave] = valor
                preferencias.salvar(contexto=dict(self._contexto))
            self._resultado = None
            self._erro_msg = ""
            return {"ok": True, "contexto": dict(self._contexto)}
        except Exception as erro:
            return self._erro(str(erro))

    def descartar(self) -> dict[str, Any]:
        try:
            self._api.descartar_sessao()
        except Exception:
            pass
        return {"ok": True}

    def fechar(self) -> dict[str, Any]:
        """Salva o estado e encerra sem prender a thread da interface.

        O AutoSave é forçado antes de qualquer espera: se a finalização não
        terminar no curto intervalo, o áudio parcial continua disponível para
        recuperação na próxima abertura.
        """
        estado = self._api.snapshot.estado
        if estado in ESTADOS_ATIVOS:
            try:
                self._api.salvar_autosave(forcar=True)
            except Exception:
                pass
        if estado == "transcrevendo" or self._api.finalizacao_em_andamento:
            self._api.aguardar_finalizacao(timeout=1.0)
        try:
            self._api.player.parar()
        except Exception:
            pass
        return {"ok": True}


__all__ = ["ApiBridge", "CONTEXTO_PADRAO"]
