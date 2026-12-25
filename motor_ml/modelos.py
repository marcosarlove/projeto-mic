from dataclasses import dataclass
from enum import Enum


class AcaoML(str, Enum):
    APROVAR = "APPROVE"
    ALERTAR = "ALERT"
    BLOQUEAR = "BLOCK"


@dataclass(frozen=True)
class DecisaoML:
    """Resultado probabilistico e operacional do Motor ML para uma transacao."""

    modelo: str
    decisao: int
    acao: AcaoML
    probabilidade: float
    limiar_alerta: float
    limiar_bloqueio: float
    latencia_ms: float

    def para_dicionario(self) -> dict:
        return {
            "modelo": self.modelo,
            "decisao": self.decisao,
            "acao": self.acao.value,
            "probabilidade": round(self.probabilidade, 6),
            "limiar_alerta": round(self.limiar_alerta, 6),
            "limiar_bloqueio": round(self.limiar_bloqueio, 6),
            "latencia_ms": round(self.latencia_ms, 4),
        }


@dataclass(frozen=True)
class MetadadosModeloML:
    """Resumo auditavel do treino, limiares calibrados e validacao interna."""

    nome: str
    algoritmo: str
    treinado_em: str
    total_treino: int
    fraudes_treino: int
    total_validacao: int
    fraudes_validacao: int
    limiar_alerta: float
    limiar_bloqueio: float
    metricas_validacao: dict
    metricas_bloqueio_validacao: dict

    def para_dicionario(self) -> dict:
        return {
            "nome": self.nome,
            "algoritmo": self.algoritmo,
            "treinado_em": self.treinado_em,
            "total_treino": self.total_treino,
            "fraudes_treino": self.fraudes_treino,
            "total_validacao": self.total_validacao,
            "fraudes_validacao": self.fraudes_validacao,
            "limiar_alerta": round(self.limiar_alerta, 6),
            "limiar_bloqueio": round(self.limiar_bloqueio, 6),
            "metricas_validacao": dict(self.metricas_validacao),
            "metricas_bloqueio_validacao": dict(self.metricas_bloqueio_validacao),
        }

    @classmethod
    def de_dicionario(cls, dados: dict) -> "MetadadosModeloML":
        return cls(
            nome=str(dados["nome"]),
            algoritmo=str(dados["algoritmo"]),
            treinado_em=str(dados["treinado_em"]),
            total_treino=int(dados["total_treino"]),
            fraudes_treino=int(dados["fraudes_treino"]),
            total_validacao=int(dados["total_validacao"]),
            fraudes_validacao=int(dados["fraudes_validacao"]),
            limiar_alerta=float(dados["limiar_alerta"]),
            limiar_bloqueio=float(dados["limiar_bloqueio"]),
            metricas_validacao=dict(dados["metricas_validacao"]),
            metricas_bloqueio_validacao=dict(dados["metricas_bloqueio_validacao"]),
        )
