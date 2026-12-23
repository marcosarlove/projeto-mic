import asyncio

from dados import AcumuladorMetricas, CalculadorMetricas

from .coordenador import CallbackEventoAsync, CoordenadorMotores


class ControladorSimulacao:
    """Executa em paralelo Motor SAS, XGBoost e Random Forest sobre X_teste."""

    SISTEMAS = ("motor_sas", "xgboost", "random_forest")
    LIMITE_ALERTAS_AMOSTRA = 15

    def __init__(self, coordenador: CoordenadorMotores) -> None:
        self._coordenador = coordenador
        self._status = "ociosa"
        self._execucao_id: int | None = None
        self._posicao = 0
        self._total_teste = 0
        self._numero_lote = 0
        self._tamanho_lote = 500
        self._intervalo_ms = 200
        self._tarefa: asyncio.Task | None = None
        self._acumuladores = {nome: AcumuladorMetricas() for nome in self.SISTEMAS}
        self._acoes = {
            nome: {"APPROVE": 0, "ALERT": 0, "BLOCK": 0} for nome in self.SISTEMAS
        }
        self._soma_latencia = {nome: 0.0 for nome in self.SISTEMAS}
        self._disparos_sas: dict[str, int] = {}
        self._hist_reais: list[int] = []
        self._hist_decisoes: dict[str, list[int]] = {
            nome: [] for nome in self.SISTEMAS
        }
        self._hist_probs: dict[str, list[float]] = {
            "xgboost": [],
            "random_forest": [],
        }

    def _resetar_contadores(self) -> None:
        self._posicao = 0
        self._numero_lote = 0
        self._execucao_id = None
        for nome in self.SISTEMAS:
            self._acumuladores[nome].reiniciar()
            self._acoes[nome] = {"APPROVE": 0, "ALERT": 0, "BLOCK": 0}
            self._soma_latencia[nome] = 0.0
            self._hist_decisoes[nome].clear()
        self._disparos_sas.clear()
        self._hist_reais.clear()
        self._hist_probs["xgboost"].clear()
        self._hist_probs["random_forest"].clear()

    def _resumo_latencia(self) -> dict[str, float]:
        if self._posicao == 0:
            return {nome: 0.0 for nome in self.SISTEMAS}
        return {
            nome: round(self._soma_latencia[nome] / self._posicao, 4)
            for nome in self.SISTEMAS
        }

    def obter_estado(self) -> dict:
        percentual = (
            round((self._posicao / self._total_teste) * 100.0, 2)
            if self._total_teste > 0
            else 0.0
        )
        return {
            "status": self._status,
            "execucao_id": self._execucao_id,
            "processadas": self._posicao,
            "total_teste": self._total_teste,
            "percentual": percentual,
            "numero_lote": self._numero_lote,
            "tamanho_lote": self._tamanho_lote,
            "intervalo_ms": self._intervalo_ms,
            "metricas": {
                nome: self._acumuladores[nome].atual().para_dicionario()
                for nome in self.SISTEMAS
            },
            "acoes": {nome: dict(self._acoes[nome]) for nome in self.SISTEMAS},
            "latencia_media_ms": self._resumo_latencia(),
            "disparos_sas_por_regra": dict(sorted(self._disparos_sas.items())),
        }

    async def _cancelar_tarefa(self) -> None:
        if self._tarefa is not None and not self._tarefa.done():
            self._tarefa.cancel()
            try:
                await self._tarefa
            except asyncio.CancelledError:
                pass
        self._tarefa = None

    def _preparar_inicio(self, tamanho_lote: int, intervalo_ms: int) -> None:
        if not self._coordenador.pronto:
            raise RuntimeError("Motores ainda nao treinados")
        if self._coordenador.treinando:
            raise RuntimeError("Aguarde o fim do treinamento antes de simular")
        if not 1 <= tamanho_lote <= 5000:
            raise ValueError("tamanho_lote deve estar entre 1 e 5000")
        if not 0 <= intervalo_ms <= 10000:
            raise ValueError("intervalo_ms deve estar entre 0 e 10000")

    async def iniciar(
        self,
        ao_evento: CallbackEventoAsync,
        tamanho_lote: int = 500,
        intervalo_ms: int = 200,
    ) -> dict:
        self._preparar_inicio(tamanho_lote, intervalo_ms)
        await self._cancelar_tarefa()
        if self._execucao_id is not None and self._status in ("executando", "pausada"):
            self._coordenador.repositorio.finalizar_execucao(
                self._execucao_id,
                total_processadas=self._posicao,
                status="interrompida",
            )

        dividido = await asyncio.to_thread(
            self._coordenador.garantir_conjunto_dividido
        )
        self._resetar_contadores()
        self._total_teste = len(dividido.X_teste)
        self._tamanho_lote = int(tamanho_lote)
        self._intervalo_ms = int(intervalo_ms)
        self._execucao_id = self._coordenador.repositorio.criar_execucao(
            "simulacao_teste"
        )
        self._status = "executando"
        self._tarefa = asyncio.create_task(self._loop_execucao(ao_evento))
        return self.obter_estado()

    async def pausar(self) -> dict:
        if self._status != "executando":
            return self.obter_estado()
        self._status = "pausada"
        await self._cancelar_tarefa()
        return self.obter_estado()

    async def retomar(self, ao_evento: CallbackEventoAsync) -> dict:
        if self._status != "pausada":
            raise RuntimeError("A simulacao nao esta pausada")
        if self._coordenador.treinando:
            raise RuntimeError("Aguarde o fim do treinamento antes de retomar")
        self._status = "executando"
        self._tarefa = asyncio.create_task(self._loop_execucao(ao_evento))
        return self.obter_estado()

    async def avancar_lote(
        self,
        ao_evento: CallbackEventoAsync,
        tamanho_lote: int | None = None,
    ) -> dict:
        if self._status == "executando":
            raise RuntimeError("Pause a simulacao antes de avancar manualmente")
        if self._status == "concluida":
            raise RuntimeError("Simulacao concluida; reinicie para rodar novamente")
        if self._coordenador.treinando:
            raise RuntimeError("Aguarde o fim do treinamento antes de simular")

        if tamanho_lote is not None:
            if not 1 <= tamanho_lote <= 5000:
                raise ValueError("tamanho_lote deve estar entre 1 e 5000")
            self._tamanho_lote = int(tamanho_lote)

        if self._status == "ociosa":
            self._preparar_inicio(self._tamanho_lote, self._intervalo_ms)
            dividido = await asyncio.to_thread(
                self._coordenador.garantir_conjunto_dividido
            )
            self._resetar_contadores()
            self._total_teste = len(dividido.X_teste)
            self._execucao_id = self._coordenador.repositorio.criar_execucao(
                "simulacao_teste"
            )
            self._status = "pausada"

        lote, concluida = await asyncio.to_thread(self._processar_proximo_lote_sync)
        await ao_evento("lote_simulacao", lote)
        if concluida is not None:
            await ao_evento("simulacao_concluida", concluida)
        return self.obter_estado()

    async def reiniciar(self) -> dict:
        await self._cancelar_tarefa()
        if self._execucao_id is not None and self._status in ("executando", "pausada"):
            self._coordenador.repositorio.finalizar_execucao(
                self._execucao_id,
                total_processadas=self._posicao,
                status="interrompida",
            )
        self._resetar_contadores()
        self._total_teste = 0
        self._status = "ociosa"
        return self.obter_estado()

    async def _loop_execucao(self, ao_evento: CallbackEventoAsync) -> None:
        try:
            while self._status == "executando" and self._posicao < self._total_teste:
                lote, concluida = await asyncio.to_thread(
                    self._processar_proximo_lote_sync
                )
                await ao_evento("lote_simulacao", lote)
                if concluida is not None:
                    await ao_evento("simulacao_concluida", concluida)
                    return
                if self._intervalo_ms > 0:
                    await asyncio.sleep(self._intervalo_ms / 1000.0)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._status = "pausada"
            await ao_evento(
                "erro",
                {"mensagem": f"Falha na simulacao: {exc}", "acao": "simulacao"},
            )

    def _processar_proximo_lote_sync(self) -> tuple[dict, dict | None]:
        dividido = self._coordenador.garantir_conjunto_dividido()
        motor_sas = self._coordenador.motor_sas
        motor_ml = self._coordenador.motor_ml
        if motor_sas is None or motor_ml is None:
            raise RuntimeError("Motores indisponiveis para simulacao")

        ini = self._posicao
        fim = min(self._total_teste, ini + self._tamanho_lote)
        fatia_X = dividido.X_teste.iloc[ini:fim]
        reais = [int(v) for v in dividido.y_teste.iloc[ini:fim].tolist()]

        transacoes_dicts = fatia_X.to_dict(orient="records")
        decs_sas = motor_sas.avaliar_lote(transacoes_dicts)
        decs_ml = motor_ml.avaliar_lote_todos(fatia_X)
        decs_xgb = decs_ml["xgboost"]
        decs_rf = decs_ml["random_forest"]

        pred_sas = [d.decisao for d in decs_sas]
        pred_xgb = [d.decisao for d in decs_xgb]
        pred_rf = [d.decisao for d in decs_rf]
        probs_xgb = [d.probabilidade for d in decs_xgb]
        probs_rf = [d.probabilidade for d in decs_rf]

        self._acumuladores["motor_sas"].atualizar(reais, pred_sas)
        self._acumuladores["xgboost"].atualizar(reais, pred_xgb)
        self._acumuladores["random_forest"].atualizar(reais, pred_rf)

        self._hist_reais.extend(reais)
        self._hist_decisoes["motor_sas"].extend(pred_sas)
        self._hist_decisoes["xgboost"].extend(pred_xgb)
        self._hist_decisoes["random_forest"].extend(pred_rf)
        self._hist_probs["xgboost"].extend(probs_xgb)
        self._hist_probs["random_forest"].extend(probs_rf)

        registros_sql = []
        amostra_alertas = []
        for offset in range(len(reais)):
            tx = transacoes_dicts[offset]
            ds = decs_sas[offset]
            dx = decs_xgb[offset]
            dr = decs_rf[offset]
            classe_real = reais[offset]

            self._acoes["motor_sas"][ds.acao.value] += 1
            self._acoes["xgboost"][dx.acao.value] += 1
            self._acoes["random_forest"][dr.acao.value] += 1
            self._soma_latencia["motor_sas"] += ds.latencia_ms
            self._soma_latencia["xgboost"] += dx.latencia_ms
            self._soma_latencia["random_forest"] += dr.latencia_ms

            for codigo in ds.regras_disparadas:
                self._disparos_sas[codigo] = self._disparos_sas.get(codigo, 0) + 1

            indice_teste = ini + offset
            registros_sql.append(
                {
                    "indice_teste": indice_teste,
                    "tempo_transacao": float(tx["Time"]),
                    "montante": float(tx["Amount"]),
                    "classe_real": classe_real,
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
            if (
                len(amostra_alertas) < self.LIMITE_ALERTAS_AMOSTRA
                and (ds.decisao == 1 or dx.decisao == 1 or dr.decisao == 1 or classe_real == 1)
            ):
                amostra_alertas.append(
                    {
                        "indice_teste": indice_teste,
                        "montante": round(float(tx["Amount"]), 2),
                        "classe_real": classe_real,
                        "motor_sas": ds.acao.value,
                        "sas_regra_principal": ds.regra_principal,
                        "xgboost": dx.acao.value,
                        "xgb_prob": round(dx.probabilidade, 6),
                        "random_forest": dr.acao.value,
                        "rf_prob": round(dr.probabilidade, 6),
                    }
                )

        if self._execucao_id is not None:
            self._coordenador.repositorio.registrar_lote_avaliacoes(
                self._execucao_id, registros_sql
            )

        self._posicao = fim
        self._numero_lote += 1

        metricas_atuais = {
            nome: self._acumuladores[nome].atual().para_dicionario()
            for nome in self.SISTEMAS
        }
        latencias = self._resumo_latencia()
        percentual = round((self._posicao / self._total_teste) * 100.0, 2)

        lote_payload = {
            "status": self._status,
            "execucao_id": self._execucao_id,
            "numero_lote": self._numero_lote,
            "tamanho_lote": len(reais),
            "processadas": self._posicao,
            "total_teste": self._total_teste,
            "percentual": percentual,
            "metricas": metricas_atuais,
            "acoes": {nome: dict(self._acoes[nome]) for nome in self.SISTEMAS},
            "latencia_media_ms": latencias,
            "disparos_sas_por_regra": dict(sorted(self._disparos_sas.items())),
            "ponto_serie": {
                "processadas": self._posicao,
                "fpr_sas": metricas_atuais["motor_sas"]["fpr"],
                "fpr_xgboost": metricas_atuais["xgboost"]["fpr"],
                "fpr_random_forest": metricas_atuais["random_forest"]["fpr"],
                "precisao_sas": metricas_atuais["motor_sas"]["precisao"],
                "precisao_xgboost": metricas_atuais["xgboost"]["precisao"],
                "precisao_random_forest": metricas_atuais["random_forest"]["precisao"],
                "recall_sas": metricas_atuais["motor_sas"]["recall"],
                "recall_xgboost": metricas_atuais["xgboost"]["recall"],
                "recall_random_forest": metricas_atuais["random_forest"]["recall"],
            },
            "amostra_alertas": amostra_alertas,
        }

        concluida_payload = None
        if self._posicao >= self._total_teste:
            self._status = "concluida"
            lote_payload["status"] = "concluida"
            concluida_payload = self._finalizar_execucao_sync(latencias)

        return lote_payload, concluida_payload

    def _finalizar_execucao_sync(self, latencias: dict[str, float]) -> dict:
        metricas_finais = {}
        repo = self._coordenador.repositorio
        for nome in self.SISTEMAS:
            probs = self._hist_probs.get(nome)
            resultado = CalculadorMetricas.calcular(
                self._hist_reais,
                self._hist_decisoes[nome],
                probabilidades=probs,
            )
            metricas_finais[nome] = resultado.para_dicionario()
            if self._execucao_id is not None:
                repo.registrar_metricas(
                    self._execucao_id,
                    nome,
                    resultado,
                    latencia_media_ms=latencias[nome],
                )

        resumo_regras = (
            repo.resumo_disparos_por_regra(self._execucao_id)
            if self._execucao_id is not None
            else []
        )
        concluida = {
            "execucao_id": self._execucao_id,
            "total_processadas": self._posicao,
            "metricas": metricas_finais,
            "acoes": {nome: dict(self._acoes[nome]) for nome in self.SISTEMAS},
            "latencia_media_ms": latencias,
            "disparos_por_regra": resumo_regras,
        }
        if self._execucao_id is not None:
            repo.finalizar_execucao(
                self._execucao_id,
                total_processadas=self._posicao,
                status="concluida",
                resumo={
                    "acoes": concluida["acoes"],
                    "latencia_media_ms": latencias,
                },
            )
        return concluida
