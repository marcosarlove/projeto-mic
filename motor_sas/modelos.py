from dataclasses import dataclass
from enum import Enum


class AcaoOperacional(str, Enum):
    APROVAR = "APPROVE"
    ALERTAR = "ALERT"
    BLOQUEAR = "BLOCK"


@dataclass(frozen=True)
class PerfilSensor:
    """Estatisticas de referencia de um sensor anonimizado (V1-V28) calculadas no treino."""

    nome: str
    media: float
    desvio_padrao: float
    direcao_risco: int
    separacao: float

    def indice_risco(self, valor: float) -> float:
        if self.desvio_padrao == 0.0:
            return 0.0
        # A direcao orienta o desvio para a cauda onde as fraudes se concentram.
        return self.direcao_risco * (valor - self.media) / self.desvio_padrao

    def limiar_valor(self, desvios: float) -> float:
        return self.media + self.direcao_risco * desvios * self.desvio_padrao

    def para_dicionario(self) -> dict:
        return {
            "nome": self.nome,
            "media": self.media,
            "desvio_padrao": self.desvio_padrao,
            "direcao_risco": self.direcao_risco,
            "separacao": self.separacao,
        }

    @classmethod
    def de_dicionario(cls, dados: dict) -> "PerfilSensor":
        return cls(
            nome=str(dados["nome"]),
            media=float(dados["media"]),
            desvio_padrao=float(dados["desvio_padrao"]),
            direcao_risco=int(dados["direcao_risco"]),
            separacao=float(dados["separacao"]),
        )


@dataclass(frozen=True)
class DisparoRegra:
    codigo: str
    nome: str
    acao: AcaoOperacional
    prioridade: int
    motivo: str

    def para_dicionario(self) -> dict:
        return {
            "codigo": self.codigo,
            "nome": self.nome,
            "acao": self.acao.value,
            "motivo": self.motivo,
        }


@dataclass(frozen=True)
class DecisaoSAS:
    """Resultado consolidado e auditavel do Motor SAS para uma transacao."""

    decisao: int
    acao: AcaoOperacional
    regra_principal: str | None
    regras_disparadas: tuple[str, ...]
    detalhes: tuple[DisparoRegra, ...]
    latencia_ms: float

    @property
    def total_regras(self) -> int:
        return len(self.regras_disparadas)

    def para_dicionario(self) -> dict:
        return {
            "decisao": self.decisao,
            "acao": self.acao.value,
            "regra_principal": self.regra_principal,
            "regras_disparadas": list(self.regras_disparadas),
            "total_regras": self.total_regras,
            "detalhes": [item.para_dicionario() for item in self.detalhes],
            "latencia_ms": round(self.latencia_ms, 4),
        }
