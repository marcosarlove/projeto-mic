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
class ImportanciaAtributo:
    atributo: str
    importancia: float

    def para_dicionario(self) -> dict:
        return {
            "atributo": self.atributo,
            "importancia": round(self.importancia, 6),
        }

    @classmethod
    def de_dicionario(cls, dados: dict) -> "ImportanciaAtributo":
        return cls(
            atributo=str(dados["atributo"]),
            importancia=float(dados["importancia"]),
        )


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
    estrategia_desbalanceamento: str
    criterio_calibracao: str
    limiar_alerta: float
    limiar_bloqueio: float
    hiperparametros: dict
    metricas_validacao: dict
    metricas_bloqueio_validacao: dict
    importancias_top: tuple[ImportanciaAtributo, ...]

    def para_dicionario(self) -> dict:
        return {
            "nome": self.nome,
            "algoritmo": self.algoritmo,
            "treinado_em": self.treinado_em,
            "total_treino": self.total_treino,
            "fraudes_treino": self.fraudes_treino,
            "total_validacao": self.total_validacao,
            "fraudes_validacao": self.fraudes_validacao,
            "estrategia_desbalanceamento": self.estrategia_desbalanceamento,
            "criterio_calibracao": self.criterio_calibracao,
            "limiar_alerta": round(self.limiar_alerta, 6),
            "limiar_bloqueio": round(self.limiar_bloqueio, 6),
            "hiperparametros": dict(self.hiperparametros),
            "metricas_validacao": dict(self.metricas_validacao),
            "metricas_bloqueio_validacao": dict(self.metricas_bloqueio_validacao),
            "importancias_top": [item.para_dicionario() for item in self.importancias_top],
        }

    @classmethod
    def de_dicionario(cls, dados: dict) -> "MetadadosModeloML":
        importancias = tuple(
            ImportanciaAtributo.de_dicionario(item)
            for item in dados.get("importancias_top", ())
        )
        return cls(
            nome=str(dados["nome"]),
            algoritmo=str(dados["algoritmo"]),
            treinado_em=str(dados["treinado_em"]),
            total_treino=int(dados["total_treino"]),
            fraudes_treino=int(dados["fraudes_treino"]),
            total_validacao=int(dados["total_validacao"]),
            fraudes_validacao=int(dados["fraudes_validacao"]),
            estrategia_desbalanceamento=str(dados["estrategia_desbalanceamento"]),
            criterio_calibracao=str(dados["criterio_calibracao"]),
            limiar_alerta=float(dados["limiar_alerta"]),
            limiar_bloqueio=float(dados["limiar_bloqueio"]),
            hiperparametros=dict(dados["hiperparametros"]),
            metricas_validacao=dict(dados["metricas_validacao"]),
            metricas_bloqueio_validacao=dict(dados["metricas_bloqueio_validacao"]),
            importancias_top=importancias,
        )
