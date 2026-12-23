import argparse
import asyncio
from pathlib import Path
import signal
import sys

from configuracao import CONFIG
from servidor import ControladorSimulacao, CoordenadorMotores, ServidorWebSocket


class AplicacaoBackend:
    """Ponto de entrada do backend coordenando Motor SAS, Motor ML e WebSocket."""

    def __init__(
        self,
        host: str,
        porta: int,
        treinar_ao_iniciar: bool = False,
        com_frontend: bool = False,
        porta_frontend: int = 8080,
        python_frontend: str | None = None,
    ) -> None:
        self._host = host
        self._porta = porta
        self._treinar_ao_iniciar = treinar_ao_iniciar
        self._com_frontend = com_frontend
        self._porta_frontend = porta_frontend
        self._python_frontend = python_frontend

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
        parser.add_argument(
            "--com-frontend",
            action="store_true",
            help="Inicia tambem o painel web Flask no mesmo host junto com o backend",
        )
        parser.add_argument(
            "--porta-frontend",
            type=int,
            default=8080,
            help="Porta HTTP do painel web quando --com-frontend estiver ativo (padrao: 8080)",
        )
        parser.add_argument(
            "--python-frontend",
            default=None,
            help="Executavel Python com Flask para iniciar o frontend (auto-detecta frontend/.venv ou frontend/venv)",
        )
        return parser

    def resolver_python_frontend(self, raiz_projeto: Path = CONFIG.raiz_projeto) -> str:
        if self._python_frontend:
            return self._python_frontend
        for candidato in (
            raiz_projeto / "frontend" / ".venv" / "bin" / "python",
            raiz_projeto / "frontend" / "venv" / "bin" / "python",
        ):
            if candidato.exists():
                return str(candidato)
        return sys.executable

    def montar_comando_frontend(
        self, porta_ws_ativa: int, raiz_projeto: Path = CONFIG.raiz_projeto
    ) -> list[str]:
        executavel = self.resolver_python_frontend(raiz_projeto)
        script = raiz_projeto / "frontend" / "servidor_web.py"
        return [
            executavel,
            str(script),
            "--same-host",
            "--host",
            self._host,
            "--porta",
            str(self._porta_frontend),
            "--ws-porta",
            str(porta_ws_ativa),
        ]

    async def _iniciar_frontend(
        self, porta_ws_ativa: int
    ) -> asyncio.subprocess.Process:
        comando = self.montar_comando_frontend(porta_ws_ativa)
        print(
            f"Iniciando painel web em http://{self._host}:{self._porta_frontend} "
            f"(WebSocket dinamico na porta {porta_ws_ativa})..."
        )
        return await asyncio.create_subprocess_exec(*comando)

    @staticmethod
    async def _encerrar_frontend(
        proc: asyncio.subprocess.Process | None,
    ) -> None:
        if proc is None or proc.returncode is not None:
            return
        proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()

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

        proc_frontend: asyncio.subprocess.Process | None = None
        try:
            if self._com_frontend:
                proc_frontend = await self._iniciar_frontend(porta_ativa)
            await parada.wait()
        finally:
            await self._encerrar_frontend(proc_frontend)
            print("Encerrando servidor WebSocket...")
            await servidor.encerrar()


def main() -> None:
    args = AplicacaoBackend.construir_parser().parse_args()
    app = AplicacaoBackend(
        host=args.host,
        porta=args.porta,
        treinar_ao_iniciar=args.treinar_ao_iniciar,
        com_frontend=args.com_frontend,
        porta_frontend=args.porta_frontend,
        python_frontend=args.python_frontend,
    )
    asyncio.run(app.executar())


if __name__ == "__main__":
    main()
