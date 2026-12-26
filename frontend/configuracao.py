import argparse
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class ConfiguracaoFrontend:
    """Parametros de execucao do servidor web Flask e do destino WebSocket."""

    HOST_LOCAL_PADRAO = "127.0.0.1"
    IP_REMOTO_PADRAO = "servidor-remoto.local"
    PORTA_WS_PADRAO = 8765
    HOST_HTTP_PADRAO = "127.0.0.1"
    PORTA_HTTP_PADRAO = 8080

    modo: str = "localhost"
    ws_host: str = HOST_LOCAL_PADRAO
    ws_porta: int = PORTA_WS_PADRAO
    http_host: str = HOST_HTTP_PADRAO
    http_porta: int = PORTA_HTTP_PADRAO

    @property
    def ws_dinamico(self) -> bool:
        return not bool(self.ws_host)

    @property
    def usar_proxy_ws(self) -> bool:
        return self.modo == "same_host" and self.ws_dinamico

    @property
    def ws_alvo_proxy(self) -> str:
        host = self.ws_host or self.HOST_LOCAL_PADRAO
        return f"ws://{host}:{self.ws_porta}/"

    @property
    def ws_url(self) -> str:
        if self.ws_dinamico:
            return ""
        return f"ws://{self.ws_host}:{self.ws_porta}"

    def para_dicionario(self) -> dict:
        return {
            "modo": self.modo,
            "ws_url": self.ws_url,
            "ws_dinamico": self.ws_dinamico,
            "usar_proxy_ws": self.usar_proxy_ws,
            "ws_host": self.ws_host,
            "ws_porta": self.ws_porta,
            "ip_remoto_padrao": self.IP_REMOTO_PADRAO,
            "host_local_padrao": self.HOST_LOCAL_PADRAO,
            "porta_ws_padrao": self.PORTA_WS_PADRAO,
        }

    @classmethod
    def criar_parser(cls) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            description="Painel web local do Projeto MIC (Motor SAS vs. Motor ML (XGBoost))"
        )
        grupo_modo = parser.add_mutually_exclusive_group()
        grupo_modo.add_argument(
            "--localhost",
            action="store_true",
            help=f"Conecta ao backend local ({cls.HOST_LOCAL_PADRAO}:{cls.PORTA_WS_PADRAO}) [padrao]",
        )
        grupo_modo.add_argument(
            "--remote",
            action="store_true",
            help=f"Conecta ao backend remoto pre-definido ({cls.IP_REMOTO_PADRAO}:{cls.PORTA_WS_PADRAO})",
        )
        grupo_modo.add_argument(
            "--same-host",
            action="store_true",
            help="Serve em 0.0.0.0 e encaminha /ws ao backend local na mesma maquina",
        )
        parser.add_argument(
            "--ws-host",
            default=None,
            help="Sobrescreve o host ou IP do servidor WebSocket",
        )
        parser.add_argument(
            "--ws-porta",
            type=int,
            default=cls.PORTA_WS_PADRAO,
            help=f"Porta TCP do servidor WebSocket (padrao: {cls.PORTA_WS_PADRAO})",
        )
        parser.add_argument(
            "--host",
            default=None,
            help=(
                "Endereco do servidor HTTP Flask "
                f"(padrao: 0.0.0.0 em --same-host ou {cls.HOST_HTTP_PADRAO} nos demais modos)"
            ),
        )
        parser.add_argument(
            "--porta",
            type=int,
            default=cls.PORTA_HTTP_PADRAO,
            help=f"Porta local do servidor HTTP Flask (padrao: {cls.PORTA_HTTP_PADRAO})",
        )
        return parser

    @classmethod
    def de_argumentos(
        cls, args: Sequence[str] | None = None
    ) -> "ConfiguracaoFrontend":
        opcoes = cls.criar_parser().parse_args(args)
        if opcoes.remote:
            modo = "remote"
            host_padrao = cls.IP_REMOTO_PADRAO
            http_padrao = cls.HOST_HTTP_PADRAO
        elif opcoes.same_host:
            modo = "same_host"
            host_padrao = ""
            http_padrao = "0.0.0.0"
        else:
            modo = "localhost"
            host_padrao = cls.HOST_LOCAL_PADRAO
            http_padrao = cls.HOST_HTTP_PADRAO

        ws_host = opcoes.ws_host.strip() if opcoes.ws_host else host_padrao
        http_host = opcoes.host.strip() if opcoes.host else http_padrao
        if not http_host:
            raise ValueError("host HTTP nao pode estar vazio")
        if not 1 <= opcoes.ws_porta <= 65535:
            raise ValueError("ws-porta deve estar entre 1 e 65535")
        if not 1 <= opcoes.porta <= 65535:
            raise ValueError("porta HTTP deve estar entre 1 e 65535")

        return cls(
            modo=modo,
            ws_host=ws_host,
            ws_porta=int(opcoes.ws_porta),
            http_host=http_host,
            http_porta=int(opcoes.porta),
        )
