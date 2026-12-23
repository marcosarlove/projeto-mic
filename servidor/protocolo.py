from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import json


class ComandoWS(str, Enum):
    OBTER_ESTADO = "obter_estado"
    TREINAR_MOTORES = "treinar_motores"
    INICIAR_SIMULACAO = "iniciar_simulacao"
    PAUSAR_SIMULACAO = "pausar_simulacao"
    RETOMAR_SIMULACAO = "retomar_simulacao"
    AVANCAR_LOTE = "avancar_lote"
    REINICIAR_SIMULACAO = "reiniciar_simulacao"
    AVALIAR_TRANSACAO = "avaliar_transacao"
    AVALIAR_LOTE = "avaliar_lote"
    SORTEAR_TRANSACAO_TESTE = "sortear_transacao_teste"
    OBTER_AUDITORIA = "obter_auditoria"


@dataclass(frozen=True)
class MensagemEntrada:
    acao: ComandoWS
    dados: dict
    requisicao_id: str | None = None

    @classmethod
    def de_json(cls, texto: str) -> "MensagemEntrada":
        try:
            bruto = json.loads(texto)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON invalido: {exc.msg}") from exc

        if not isinstance(bruto, dict):
            raise ValueError("A mensagem deve ser um objeto JSON")

        acao_bruta = bruto.get("acao")
        if not isinstance(acao_bruta, str):
            raise ValueError("Campo obrigatorio 'acao' ausente ou invalido")

        try:
            acao = ComandoWS(acao_bruta)
        except ValueError as exc:
            permitidas = ", ".join(cmd.value for cmd in ComandoWS)
            raise ValueError(
                f"Acao desconhecida: '{acao_bruta}'. Permitidas: {permitidas}"
            ) from exc

        dados = bruto.get("dados", {})
        if not isinstance(dados, dict):
            raise ValueError("Campo 'dados' deve ser um objeto JSON")

        requisicao_id = bruto.get("requisicao_id")
        if requisicao_id is not None and not isinstance(requisicao_id, str):
            raise ValueError("Campo 'requisicao_id' deve ser texto")

        return cls(acao=acao, dados=dados, requisicao_id=requisicao_id)


class ConstrutorEventos:
    @staticmethod
    def montar(
        evento: str, dados: dict, requisicao_id: str | None = None
    ) -> str:
        payload = {
            "evento": evento,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "dados": dados,
        }
        if requisicao_id is not None:
            payload["requisicao_id"] = requisicao_id
        return json.dumps(payload, ensure_ascii=False)

    @classmethod
    def erro(
        cls,
        mensagem: str,
        acao: str | None = None,
        requisicao_id: str | None = None,
    ) -> str:
        return cls.montar(
            "erro",
            {"mensagem": mensagem, "acao": acao},
            requisicao_id=requisicao_id,
        )
