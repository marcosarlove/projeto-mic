from collections.abc import Sequence
from pathlib import Path
import sys
import threading

from flask import Flask, jsonify, render_template
from flask_sock import Sock
from simple_websocket import Client as WSClient
from simple_websocket import ConnectionClosed

if __package__ in (None, ""):
    _DIR_ATUAL = str(Path(__file__).resolve().parent)
    if _DIR_ATUAL not in sys.path:
        sys.path.insert(0, _DIR_ATUAL)
    from configuracao import ConfiguracaoFrontend
else:
    from .configuracao import ConfiguracaoFrontend


class AplicacaoWebFrontend:
    """Servidor Flask com proxy WebSocket opcional (/ws) para uso em host unico."""

    LIMITE_MENSAGEM_WS = 10 * 1024 * 1024

    def __init__(self, config: ConfiguracaoFrontend) -> None:
        self._config = config
        base_dir = Path(__file__).resolve().parent
        self._app = Flask(
            __name__,
            template_folder=str(base_dir / "templates"),
            static_folder=str(base_dir / "static"),
            static_url_path="/static",
        )
        self._app.config["SOCK_SERVER_OPTIONS"] = {
            "max_message_size": self.LIMITE_MENSAGEM_WS,
            "ping_interval": 20,
        }
        self._sock = Sock(self._app)
        self._registrar_rotas()
        self._registrar_proxy_ws()

    @property
    def app(self) -> Flask:
        return self._app

    @property
    def config(self) -> ConfiguracaoFrontend:
        return self._config

    def _registrar_rotas(self) -> None:
        @self._app.get("/")
        def pagina_inicial():
            return render_template(
                "index.html",
                config_frontend=self._config.para_dicionario(),
            )

        @self._app.get("/api/config")
        def obter_config():
            return jsonify(self._config.para_dicionario())

        @self._app.get("/api/saude")
        def saude():
            return jsonify(
                {
                    "status": "ok",
                    "modo": self._config.modo,
                    "ws_url": self._config.ws_url,
                    "ws_dinamico": self._config.ws_dinamico,
                    "usar_proxy_ws": self._config.usar_proxy_ws,
                }
            )

    def _registrar_proxy_ws(self) -> None:
        @self._sock.route("/ws")
        def proxy_ws(cliente):
            alvo = self._config.ws_alvo_proxy
            try:
                backend = WSClient.connect(
                    alvo,
                    max_message_size=self.LIMITE_MENSAGEM_WS,
                    ping_interval=20,
                )
            except Exception as exc:
                try:
                    cliente.close(1011, f"Backend indisponivel: {exc}")
                except Exception:
                    pass
                return

            encerrado = threading.Event()

            def encaminhar_backend_para_cliente() -> None:
                try:
                    while not encerrado.is_set():
                        mensagem = backend.receive(timeout=1.0)
                        if mensagem is None:
                            if not backend.connected:
                                break
                            continue
                        cliente.send(mensagem)
                except (ConnectionClosed, OSError):
                    pass
                finally:
                    encerrado.set()
                    try:
                        cliente.close()
                    except Exception:
                        pass

            thread_retorno = threading.Thread(
                target=encaminhar_backend_para_cliente, daemon=True
            )
            thread_retorno.start()

            try:
                while not encerrado.is_set():
                    mensagem = cliente.receive(timeout=1.0)
                    if mensagem is None:
                        if not cliente.connected:
                            break
                        continue
                    backend.send(mensagem)
            except (ConnectionClosed, OSError):
                pass
            finally:
                encerrado.set()
                try:
                    backend.close()
                except Exception:
                    pass
                try:
                    cliente.close()
                except Exception:
                    pass
                thread_retorno.join(timeout=2.0)

    def executar(self) -> None:
        url_http = f"http://{self._config.http_host}:{self._config.http_porta}"
        print(f"Painel web MIC disponivel em {url_http}")
        if self._config.usar_proxy_ws:
            print(f"Proxy WebSocket (/ws) -> {self._config.ws_alvo_proxy}")
        else:
            print(
                f"Destino WebSocket ({self._config.modo}): {self._config.ws_url}"
            )
        self._app.run(
            host=self._config.http_host,
            port=self._config.http_porta,
            debug=False,
            use_reloader=False,
            threaded=True,
        )


def main(argv: Sequence[str] | None = None) -> None:
    config = ConfiguracaoFrontend.de_argumentos(argv)
    AplicacaoWebFrontend(config).executar()


if __name__ == "__main__":
    main()
