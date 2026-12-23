import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
import json
from pathlib import Path
import threading
import time

import numpy as np

from configuracao import CONFIG, ConfiguracaoProjeto
from dados import (
    CarregadorDados,
    ConjuntoDividido,
    RepositorioSQLite,
    ResumoEstratificacao,
)
from motor_ml import MotorML, PreprocessadorML, TreinadorML
from motor_sas import MotorSAS

CallbackEventoAsync = Callable[[str, dict], Awaitable[None]]


class CoordenadorMotores:
    """Coordena dados, cache, treino em background, avaliacao manual e auditoria."""

    LIMITE_LOTE_MANUAL = 10000
    LIMITE_ITENS_RESPOSTA = 200

    def __init__(
        self,
        config: ConfiguracaoProjeto = CONFIG,
        repositorio: RepositorioSQLite | None = None,
        fabrica_treinador_ml: Callable[..., TreinadorML] | None = None,
    ) -> None:
        self._config = config
        self._repositorio = (
            repositorio
            if repositorio is not None
            else RepositorioSQLite(config.caminho_banco_sqlite)
        )
        self._fabrica_treinador_ml = fabrica_treinador_ml

        self._motor_sas: MotorSAS | None = None
        self._motor_ml: MotorML | None = None
        self._conjunto: ConjuntoDividido | None = None
        self._resumo_base: dict | None = None
        self._resumo_estratificacao: ResumoEstratificacao | None = None
        self._treinando = False
        self._progresso_treino: dict | None = None
        self._lock_dados = threading.Lock()
        self._rng = np.random.default_rng(config.semente_aleatoria)

        self.carregar_cache()

    @property
    def config(self) -> ConfiguracaoProjeto:
        return self._config

    @property
    def repositorio(self) -> RepositorioSQLite:
        return self._repositorio

    @property
    def dir_motor_ml(self) -> Path:
        return self._config.dir_artefactos / "motor_ml"

    @property
    def caminho_resumo_base(self) -> Path:
        return self._config.dir_artefactos / "resumo_base.json"

    @property
    def pronto(self) -> bool:
        return self._motor_sas is not None and self._motor_ml is not None

    @property
    def treinando(self) -> bool:
        return self._treinando

    @property
    def motor_sas(self) -> MotorSAS | None:
        return self._motor_sas

    @property
    def motor_ml(self) -> MotorML | None:
        return self._motor_ml

    def carregar_cache(self) -> bool:
        arq_sas = self._config.caminho_politica_sas
        arq_meta_ml = self.dir_motor_ml / "metadados_ml.json"
        if not arq_sas.exists() or not arq_meta_ml.exists():
            return False

        motor_sas = MotorSAS.de_arquivo(arq_sas)
        motor_ml = MotorML.de_diretorio(self.dir_motor_ml)

        resumo_estrat = None
        if self._config.caminho_resumo_estratificacao.exists():
            resumo_estrat = ResumoEstratificacao.carregar(
                self._config.caminho_resumo_estratificacao
            )

        resumo_base = None
        if self.caminho_resumo_base.exists():
            resumo_base = json.loads(
                self.caminho_resumo_base.read_text(encoding="utf-8")
            )

        self._motor_sas = motor_sas
        self._motor_ml = motor_ml
        self._resumo_estratificacao = resumo_estrat
        self._resumo_base = resumo_base
        return True

    def garantir_conjunto_dividido(self) -> ConjuntoDividido:
        with self._lock_dados:
            if self._conjunto is None:
                carregador = CarregadorDados(
                    self._config.caminho_arff,
                    self._config.caminho_arff_gz,
                    self._config.proporcao_teste,
                    self._config.semente_aleatoria,
                )
                dividido = carregador.carregar_e_estratificar()
                self._conjunto = dividido
                self._resumo_base = dividido.resumo_base.para_dicionario()
                self._resumo_estratificacao = dividido.resumo_estratificacao
            return self._conjunto

    def obter_estado(self, estado_simulacao: dict | None = None) -> dict:
        if self._treinando:
            status = "treinando"
        elif self.pronto:
            status = "pronto"
        else:
            status = "aguardando_treino"

        return {
            "status": status,
            "progresso_treino": self._progresso_treino,
            "resumo_base": self._resumo_base,
            "resumo_estratificacao": (
                self._resumo_estratificacao.para_dicionario()
                if self._resumo_estratificacao is not None
                else None
            ),
            "politicas_sas": (
                self._motor_sas.listar_politicas()
                if self._motor_sas is not None
                else None
            ),
            "modelos_ml": (
                self._motor_ml.descrever_modelos()
                if self._motor_ml is not None
                else None
            ),
            "simulacao": estado_simulacao,
            "execucoes_recentes": self._repositorio.listar_execucoes(limite=10),
        }

    def _emitir_de_thread(
        self,
        loop: asyncio.AbstractEventLoop,
        ao_evento: CallbackEventoAsync,
        etapa: str,
        percentual: int,
        mensagem: str,
    ) -> None:
        payload = {
            "etapa": etapa,
            "percentual": int(percentual),
            "mensagem": mensagem,
        }
        self._progresso_treino = payload
        futuro = asyncio.run_coroutine_threadsafe(
            ao_evento("progresso_treino", payload), loop
        )
        futuro.result(timeout=15)

    def _executar_treino_sync(
        self,
        loop: asyncio.AbstractEventLoop,
        ao_evento: CallbackEventoAsync,
        estrategia_desbalanceamento: str,
        criterio_calibracao: str,
    ) -> dict:
        inicio = time.perf_counter()

        def ao_dados(pct: int, msg: str) -> None:
            global_pct = int(round(pct * 0.20))
            self._emitir_de_thread(loop, ao_evento, "dados", global_pct, msg)

        def ao_sas(pct: int, msg: str) -> None:
            global_pct = 20 + int(round(pct * 0.10))
            self._emitir_de_thread(loop, ao_evento, "motor_sas", global_pct, msg)

        def ao_ml(pct: int, msg: str) -> None:
            global_pct = 30 + int(round(pct * 0.65))
            self._emitir_de_thread(loop, ao_evento, "motor_ml", global_pct, msg)

        carregador = CarregadorDados(
            self._config.caminho_arff,
            self._config.caminho_arff_gz,
            self._config.proporcao_teste,
            self._config.semente_aleatoria,
        )
        dividido = carregador.carregar_e_estratificar(ao_progredir=ao_dados)

        motor_sas = MotorSAS.calibrar_e_criar(
            dividido.X_treino, dividido.y_treino, ao_progredir=ao_sas
        )

        if self._fabrica_treinador_ml is not None:
            treinador = self._fabrica_treinador_ml(
                semente_aleatoria=self._config.semente_aleatoria,
                estrategia_desbalanceamento=estrategia_desbalanceamento,
                criterio_calibracao=criterio_calibracao,
            )
        else:
            treinador = TreinadorML(
                semente_aleatoria=self._config.semente_aleatoria,
                estrategia_desbalanceamento=estrategia_desbalanceamento,
                criterio_calibracao=criterio_calibracao,
            )

        motor_ml = MotorML.treinar_e_criar(
            dividido.X_treino,
            dividido.y_treino,
            ao_progredir=ao_ml,
            treinador=treinador,
        )

        self._emitir_de_thread(
            loop, ao_evento, "persistencia", 96, "Salvando artefactos em disco"
        )
        self._config.dir_artefactos.mkdir(parents=True, exist_ok=True)
        motor_sas.salvar_politica(self._config.caminho_politica_sas)
        motor_ml.salvar(self.dir_motor_ml)
        dividido.resumo_estratificacao.salvar(
            self._config.caminho_resumo_estratificacao
        )
        resumo_base_dict = dividido.resumo_base.para_dicionario()
        self.caminho_resumo_base.write_text(
            json.dumps(resumo_base_dict, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        with self._lock_dados:
            self._conjunto = dividido
            self._motor_sas = motor_sas
            self._motor_ml = motor_ml
            self._resumo_base = resumo_base_dict
            self._resumo_estratificacao = dividido.resumo_estratificacao

        self._emitir_de_thread(
            loop, ao_evento, "concluido", 100, "Treino dos motores concluido"
        )
        duracao = time.perf_counter() - inicio
        return {
            "duracao_segundos": round(duracao, 2),
            "resumo_base": resumo_base_dict,
            "resumo_estratificacao": dividido.resumo_estratificacao.para_dicionario(),
            "politicas_sas": motor_sas.listar_politicas(),
            "modelos_ml": motor_ml.descrever_modelos(),
        }

    async def treinar_motores(
        self,
        ao_evento: CallbackEventoAsync,
        estrategia_desbalanceamento: str = "pesos_classe",
        criterio_calibracao: str = "recall_minimo",
    ) -> dict:
        if self._treinando:
            raise RuntimeError("Um treinamento ja esta em andamento")
        self._treinando = True
        self._progresso_treino = {
            "etapa": "inicio",
            "percentual": 0,
            "mensagem": "Iniciando pipeline de treino",
        }
        loop = asyncio.get_running_loop()
        try:
            return await asyncio.to_thread(
                self._executar_treino_sync,
                loop,
                ao_evento,
                estrategia_desbalanceamento,
                criterio_calibracao,
            )
        finally:
            self._treinando = False

    def _exigir_pronto(self) -> tuple[MotorSAS, MotorML]:
        if not self.pronto:
            raise RuntimeError(
                "Motores ainda nao treinados; execute 'treinar_motores' primeiro"
            )
        return self._motor_sas, self._motor_ml

    def avaliar_transacao(
        self,
        transacao: Mapping[str, float],
        registrar_auditoria: bool = False,
    ) -> dict:
        motor_sas, motor_ml = self._exigir_pronto()
        dec_sas = motor_sas.avaliar(transacao)
        decs_ml = motor_ml.avaliar_todos(transacao)

        execucao_id = None
        if registrar_auditoria:
            execucao_id = self._repositorio.criar_execucao("avaliacao_unitaria")
            xgb = decs_ml["xgboost"]
            registro = {
                "indice_teste": None,
                "tempo_transacao": float(transacao.get("Time", 0.0)),
                "montante": float(transacao["Amount"]),
                "classe_real": None,
                "sas_decisao": dec_sas.decisao,
                "sas_acao": dec_sas.acao.value,
                "sas_regra_principal": dec_sas.regra_principal,
                "sas_regras_disparadas": list(dec_sas.regras_disparadas),
                "sas_detalhes": [item.para_dicionario() for item in dec_sas.detalhes],
                "sas_latencia_ms": dec_sas.latencia_ms,
                "ml_modelo": xgb.modelo,
                "ml_decisao": xgb.decisao,
                "ml_probabilidade": xgb.probabilidade,
                "ml_latencia_ms": xgb.latencia_ms,
            }
            self._repositorio.registrar_lote_avaliacoes(execucao_id, [registro])
            self._repositorio.finalizar_execucao(
                execucao_id,
                total_processadas=1,
                resumo={
                    "origem": "manual",
                    "xgboost": xgb.para_dicionario(),
                    "random_forest": decs_ml["random_forest"].para_dicionario(),
                },
            )

        return {
            "motor_sas": dec_sas.para_dicionario(),
            "xgboost": decs_ml["xgboost"].para_dicionario(),
            "random_forest": decs_ml["random_forest"].para_dicionario(),
            "execucao_id": execucao_id,
        }

    def avaliar_lote(
        self,
        transacoes: Sequence[Mapping[str, float]],
        registrar_auditoria: bool = False,
    ) -> dict:
        motor_sas, motor_ml = self._exigir_pronto()
        if not transacoes:
            raise ValueError("O lote de transacoes nao pode estar vazio")
        if len(transacoes) > self.LIMITE_LOTE_MANUAL:
            raise ValueError(
                f"Lote excede o limite de {self.LIMITE_LOTE_MANUAL} transacoes"
            )

        decs_sas = motor_sas.avaliar_lote(transacoes)
        decs_ml = motor_ml.avaliar_lote_todos(transacoes)
        decs_xgb = decs_ml["xgboost"]
        decs_rf = decs_ml["random_forest"]

        contagens = {
            sistema: {"APPROVE": 0, "ALERT": 0, "BLOCK": 0}
            for sistema in ("motor_sas", "xgboost", "random_forest")
        }
        soma_lat = {"motor_sas": 0.0, "xgboost": 0.0, "random_forest": 0.0}
        itens = []
        registros_sql = []

        for idx, tx in enumerate(transacoes):
            ds = decs_sas[idx]
            dx = decs_xgb[idx]
            dr = decs_rf[idx]

            contagens["motor_sas"][ds.acao.value] += 1
            contagens["xgboost"][dx.acao.value] += 1
            contagens["random_forest"][dr.acao.value] += 1
            soma_lat["motor_sas"] += ds.latencia_ms
            soma_lat["xgboost"] += dx.latencia_ms
            soma_lat["random_forest"] += dr.latencia_ms

            if len(itens) < self.LIMITE_ITENS_RESPOSTA:
                itens.append(
                    {
                        "indice": idx,
                        "montante": float(tx["Amount"]),
                        "motor_sas": ds.para_dicionario(),
                        "xgboost": dx.para_dicionario(),
                        "random_forest": dr.para_dicionario(),
                    }
                )

            if registrar_auditoria:
                registros_sql.append(
                    {
                        "indice_teste": None,
                        "tempo_transacao": float(tx.get("Time", 0.0)),
                        "montante": float(tx["Amount"]),
                        "classe_real": None,
                        "sas_decisao": ds.decisao,
                        "sas_acao": ds.acao.value,
                        "sas_regra_principal": ds.regra_principal,
                        "sas_regras_disparadas": list(ds.regras_disparadas),
                        "sas_detalhes": [d.para_dicionario() for d in ds.detalhes],
                        "sas_latencia_ms": ds.latencia_ms,
                        "ml_modelo": dx.modelo,
                        "ml_decisao": dx.decisao,
                        "ml_probabilidade": dx.probabilidade,
                        "ml_latencia_ms": dx.latencia_ms,
                    }
                )

        total = len(transacoes)
        resumo = {
            sistema: {
                "acoes": contagens[sistema],
                "latencia_media_ms": round(soma_lat[sistema] / total, 4),
            }
            for sistema in ("motor_sas", "xgboost", "random_forest")
        }

        execucao_id = None
        if registrar_auditoria:
            execucao_id = self._repositorio.criar_execucao("avaliacao_lote")
            self._repositorio.registrar_lote_avaliacoes(execucao_id, registros_sql)
            self._repositorio.finalizar_execucao(
                execucao_id, total_processadas=total, resumo=resumo
            )

        return {
            "total": total,
            "resumo": resumo,
            "itens": itens,
            "itens_truncados": total > self.LIMITE_ITENS_RESPOSTA,
            "execucao_id": execucao_id,
        }

    def sortear_transacao_teste(
        self, tipo: str = "aleatoria", revelar_classe: bool = False
    ) -> dict:
        if tipo not in ("aleatoria", "legitima", "fraude"):
            raise ValueError("tipo deve ser 'aleatoria', 'legitima' ou 'fraude'")

        dividido = self.garantir_conjunto_dividido()
        y_arr = dividido.y_teste.to_numpy()
        if tipo == "legitima":
            candidatos = np.where(y_arr == 0)[0]
        elif tipo == "fraude":
            candidatos = np.where(y_arr == 1)[0]
        else:
            candidatos = np.arange(len(y_arr))

        if len(candidatos) == 0:
            raise ValueError(f"Nenhuma transacao encontrada para o tipo '{tipo}'")

        idx = int(self._rng.choice(candidatos))
        linha = dividido.X_teste.iloc[idx]
        # Nunca inclui a coluna Class dentro dos atributos enviados aos motores.
        transacao = {
            col: float(linha[col]) for col in PreprocessadorML.COLUNAS_ENTRADA
        }
        resposta = {
            "indice_teste": idx,
            "tipo_solicitado": tipo,
            "transacao": transacao,
        }
        if revelar_classe:
            resposta["classe_real"] = int(y_arr[idx])
        return resposta

    def obter_auditoria(
        self,
        execucao_id: int | None = None,
        pagina: int = 1,
        tamanho_pagina: int = 50,
        apenas_alertas: bool = False,
    ) -> dict:
        execucoes = self._repositorio.listar_execucoes(limite=20)
        alvo_id = execucao_id
        if alvo_id is None and execucoes:
            alvo_id = int(execucoes[0]["id"])

        if alvo_id is None:
            return {
                "execucao_id": None,
                "execucoes": [],
                "avaliacoes": {
                    "pagina": max(1, int(pagina)),
                    "tamanho_pagina": max(1, min(500, int(tamanho_pagina))),
                    "total": 0,
                    "itens": [],
                },
                "disparos_por_regra": [],
                "metricas_motores": [],
            }

        return {
            "execucao_id": int(alvo_id),
            "execucoes": execucoes,
            "avaliacoes": self._repositorio.consultar_avaliacoes(
                int(alvo_id),
                pagina=pagina,
                tamanho_pagina=tamanho_pagina,
                apenas_alertas=apenas_alertas,
            ),
            "disparos_por_regra": self._repositorio.resumo_disparos_por_regra(
                int(alvo_id)
            ),
            "metricas_motores": self._repositorio.obter_metricas_execucao(int(alvo_id)),
        }
