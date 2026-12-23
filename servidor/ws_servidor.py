import asyncio
from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from .coordenador import CoordenadorMotores
from .protocolo import ComandoWS, ConstrutorEventos, MensagemEntrada
from .simulador import ControladorSimulacao


class ServidorWebSocket:
    """Expoe um unico endpoint WebSocket para coordenar treino, simulacao e auditoria."""

    def __init__(
        self,
        coordenador: CoordenadorMotores,
        simulador: ControladorSimulacao,
        host: str | None = None,
        porta: int | None = None,
    ) -> None:
        self._coordenador = coordenador
        self._simulador = simulador
        self._host = host if host is not None else coordenador.config.host_ws
        self._porta = porta if porta is not None else coordenador.config.porta_ws
        self._clientes: set[ServerConnection] = set()
        self._servidor: Server | None = None
        self._porta_efetiva: int = self._porta
        self._tarefa_treino: asyncio.Task | None = None

    @property
    def porta(self) -> int:
        return self._porta_efetiva

    @property
    def host(self) -> str:
        return self._host

    async def iniciar(self) -> int:
        self._servidor = await serve(
            self._atender_cliente,
            self._host,
            self._porta,
            max_size=10 * 1024 * 1024,
            ping_interval=20,
            ping_timeout=20,
        )
        sockets = self._servidor.sockets
        if sockets:
            self._porta_efetiva = int(sockets[0].getsockname()[1])
        return self._porta_efetiva

    async def encerrar(self) -> None:
        await self._simulador.reiniciar()
        if self._tarefa_treino is not None and not self._tarefa_treino.done():
            self._tarefa_treino.cancel()
            try:
                await self._tarefa_treino
            except asyncio.CancelledError:
                pass
        if self._servidor is not None:
            self._servidor.close()
            await self._servidor.wait_closed()
            self._servidor = None

    async def transmitir(self, evento: str, dados: dict) -> None:
        if not self._clientes:
            return
        mensagem = ConstrutorEventos.montar(evento, dados)
        fechados = []
        for cliente in list(self._clientes):
            try:
                await cliente.send(mensagem)
            except ConnectionClosed:
                fechados.append(cliente)
        for cliente in fechados:
            self._clientes.discard(cliente)

    async def _enviar(
        self,
        conexao: ServerConnection,
        evento: str,
        dados: dict,
        requisicao_id: str | None = None,
    ) -> None:
        mensagem = ConstrutorEventos.montar(evento, dados, requisicao_id=requisicao_id)
        await conexao.send(mensagem)

    async def _atender_cliente(self, conexao: ServerConnection) -> None:
        self._clientes.add(conexao)
        try:
            estado = self._coordenador.obter_estado(
                estado_simulacao=self._simulador.obter_estado()
            )
            await self._enviar(conexao, "estado_inicial", estado)

            async for bruto in conexao:
                if not isinstance(bruto, str):
                    await conexao.send(
                        ConstrutorEventos.erro("Apenas mensagens JSON em texto sao aceites")
                    )
                    continue

                try:
                    msg = MensagemEntrada.de_json(bruto)
                except ValueError as exc:
                    await conexao.send(ConstrutorEventos.erro(str(exc)))
                    continue

                await self._despachar(conexao, msg)
        except ConnectionClosed:
            pass
        finally:
            self._clientes.discard(conexao)

    async def _executar_treino_em_fundo(
        self, estrategia: str, criterio: str
    ) -> None:
        try:
            resultado = await self._coordenador.treinar_motores(
                self.transmitir,
                estrategia_desbalanceamento=estrategia,
                criterio_calibracao=criterio,
            )
            await self.transmitir("treino_concluido", resultado)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            await self.transmitir(
                "erro",
                {"mensagem": str(exc), "acao": ComandoWS.TREINAR_MOTORES.value},
            )

    async def _despachar(
        self, conexao: ServerConnection, msg: MensagemEntrada
    ) -> None:
        acao = msg.acao
        dados = msg.dados
        req_id = msg.requisicao_id

        try:
            if acao == ComandoWS.OBTER_ESTADO:
                estado = self._coordenador.obter_estado(
                    estado_simulacao=self._simulador.obter_estado()
                )
                await self._enviar(conexao, "estado_inicial", estado, req_id)
                return

            if acao == ComandoWS.TREINAR_MOTORES:
                if self._coordenador.treinando:
                    raise RuntimeError("Um treinamento ja esta em andamento")
                if self._simulador.obter_estado()["status"] == "executando":
                    raise RuntimeError(
                        "Pause ou reinicie a simulacao antes de retreinar"
                    )
                estrategia = str(
                    dados.get("estrategia_desbalanceamento", "pesos_classe")
                )
                criterio = str(dados.get("criterio_calibracao", "recall_minimo"))
                await self._enviar(
                    conexao,
                    "treino_iniciado",
                    {
                        "estrategia_desbalanceamento": estrategia,
                        "criterio_calibracao": criterio,
                    },
                    req_id,
                )
                self._tarefa_treino = asyncio.create_task(
                    self._executar_treino_em_fundo(estrategia, criterio)
                )
                return

            if acao == ComandoWS.INICIAR_SIMULACAO:
                tamanho = int(dados.get("tamanho_lote", 500))
                intervalo = int(dados.get("intervalo_ms", 200))
                estado = await self._simulador.iniciar(
                    self.transmitir,
                    tamanho_lote=tamanho,
                    intervalo_ms=intervalo,
                )
                await self.transmitir("estado_simulacao", estado)
                return

            if acao == ComandoWS.PAUSAR_SIMULACAO:
                estado = await self._simulador.pausar()
                await self.transmitir("estado_simulacao", estado)
                return

            if acao == ComandoWS.RETOMAR_SIMULACAO:
                estado = await self._simulador.retomar(self.transmitir)
                await self.transmitir("estado_simulacao", estado)
                return

            if acao == ComandoWS.AVANCAR_LOTE:
                tamanho_bruto = dados.get("tamanho_lote")
                tamanho = int(tamanho_bruto) if tamanho_bruto is not None else None
                estado = await self._simulador.avancar_lote(
                    self.transmitir, tamanho_lote=tamanho
                )
                await self.transmitir("estado_simulacao", estado)
                return

            if acao == ComandoWS.REINICIAR_SIMULACAO:
                estado = await self._simulador.reiniciar()
                await self.transmitir("estado_simulacao", estado)
                return

            if acao == ComandoWS.AVALIAR_TRANSACAO:
                transacao = dados.get("transacao")
                if not isinstance(transacao, dict):
                    raise ValueError("Campo 'transacao' obrigatorio")
                registrar = bool(dados.get("registrar_auditoria", False))
                resultado = self._coordenador.avaliar_transacao(
                    transacao, registrar_auditoria=registrar
                )
                await self._enviar(conexao, "resultado_transacao", resultado, req_id)
                return

            if acao == ComandoWS.AVALIAR_LOTE:
                transacoes = dados.get("transacoes")
                if not isinstance(transacoes, list):
                    raise ValueError("Campo 'transacoes' deve ser uma lista")
                registrar = bool(dados.get("registrar_auditoria", False))
                resultado = self._coordenador.avaliar_lote(
                    transacoes, registrar_auditoria=registrar
                )
                await self._enviar(conexao, "resultado_lote", resultado, req_id)
                return

            if acao == ComandoWS.SORTEAR_TRANSACAO_TESTE:
                tipo = str(dados.get("tipo", "aleatoria"))
                revelar = bool(dados.get("revelar_classe", False))
                sorteada = await asyncio.to_thread(
                    self._coordenador.sortear_transacao_teste, tipo, revelar
                )
                await self._enviar(conexao, "transacao_sorteada", sorteada, req_id)
                return

            if acao == ComandoWS.OBTER_AUDITORIA:
                exec_bruto = dados.get("execucao_id")
                exec_id = int(exec_bruto) if exec_bruto is not None else None
                pagina = int(dados.get("pagina", 1))
                tamanho_pagina = int(dados.get("tamanho_pagina", 50))
                apenas_alertas = bool(dados.get("apenas_alertas", False))
                auditoria = self._coordenador.obter_auditoria(
                    execucao_id=exec_id,
                    pagina=pagina,
                    tamanho_pagina=tamanho_pagina,
                    apenas_alertas=apenas_alertas,
                )
                await self._enviar(conexao, "auditoria_dados", auditoria, req_id)
                return
        except Exception as exc:
            await conexao.send(
                ConstrutorEventos.erro(str(exc), acao=acao.value, requisicao_id=req_id)
            )
