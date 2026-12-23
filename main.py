import argparse
import asyncio
import signal

from configuracao import CONFIG
from servidor import ControladorSimulacao, CoordenadorMotores, ServidorWebSocket


class AplicacaoBackend:
    """Ponto de entrada do backend coordenando Motor SAS, Motor ML e WebSocket."""

    def __init__(
        self, host: str, porta: int, treinar_ao_iniciar: bool = False
    ) -> None:
        self._host = host
        self._porta = porta
        self._treinar_ao_iniciar = treinar_ao_iniciar

    @staticmethod
    def construir_parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            description="Servidor WebSocket do Projeto MIC (SAS vs. XGBoost vs. Random Forest)"
        )
        parser.add_argument(
            "--host",
            default=CONFIG.host_ws,
            help=f"Endereco de escuta WebSocket (padrao: {CONFIG.host_ws})",
        )
        parser.add_argument(
            "--porta",
            type=int,
            default=CONFIG.porta_ws,
            help=f"Porta TCP do servidor WebSocket (padrao: {CONFIG.porta_ws})",
        )
        parser.add_argument(
            "--treinar-ao-iniciar",
            action="store_true",
            help="Executa treino completo no arranque caso nao haja cache em artefactos/",
        )
        return parser

    async def executar(self) -> None:
        coordenador = CoordenadorMotores(CONFIG)
        simulador = ControladorSimulacao(coordenador)
        servidor = ServidorWebSocket(
            coordenador=coordenador,
            simulador=simulador,
            host=self._host,
            porta=self._porta,
        )

        if self._treinar_ao_iniciar and not coordenador.pronto:
            print("Cache ausente; iniciando treino completo dos motores...")

            async def imprimir_progresso(evento: str, dados: dict) -> None:
                if evento == "progresso_treino":
                    print(
                        f"  [{dados['percentual']:3d}%] ({dados['etapa']}) "
                        f"{dados['mensagem']}"
                    )

            resumo = await coordenador.treinar_motores(imprimir_progresso)
            print(f"Treino concluido em {resumo['duracao_segundos']:.2f}s.")

        porta_ativa = await servidor.iniciar()
        estado_txt = "pronto (cache carregado)" if coordenador.pronto else "aguardando_treino"
        print(f"Servidor WebSocket ativo em ws://{self._host}:{porta_ativa}")
        print(f"Estado inicial dos motores: {estado_txt}")

        parada = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sinal in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sinal, parada.set)
            except NotImplementedError:
                pass

        try:
            await parada.wait()
        finally:
            print("Encerrando servidor WebSocket...")
            await servidor.encerrar()


def main() -> None:
    args = AplicacaoBackend.construir_parser().parse_args()
    app = AplicacaoBackend(
        host=args.host,
        porta=args.porta,
        treinar_ao_iniciar=args.treinar_ao_iniciar,
    )
    asyncio.run(app.executar())


if __name__ == "__main__":
    main()
