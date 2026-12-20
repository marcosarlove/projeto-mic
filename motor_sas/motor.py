from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
import time

from .calibrador import CallbackProgresso, CalibradorSAS
from .modelos import AcaoOperacional, DecisaoSAS
from .politica import PoliticaSAS
from .regras import (
    RegraAcumuloSensores,
    RegraAltoRiscoCombinado,
    RegraBase,
    RegraMontanteAtipico,
    RegraSensorCritico,
    RegraTesteCartao,
)


class MotorSAS:
    """Motor deterministico de regras inspirado no paradigma SAS Fraud Management."""

    def __init__(self, politica: PoliticaSAS) -> None:
        self._politica = politica
        self._regras: tuple[RegraBase, ...] = (
            RegraMontanteAtipico(politica),
            RegraSensorCritico(politica),
            RegraAltoRiscoCombinado(politica),
            RegraAcumuloSensores(politica),
            RegraTesteCartao(politica),
        )
        self._campos_obrigatorios = frozenset(
            {"Amount", *politica.sensores_monitorados}
        )

    @classmethod
    def de_arquivo(cls, caminho: str | Path) -> "MotorSAS":
        return cls(PoliticaSAS.carregar(caminho))

    @classmethod
    def calibrar_e_criar(
        cls,
        dados_treino: Mapping[str, Sequence[float]],
        rotulos_treino: Sequence[int],
        ao_progredir: CallbackProgresso | None = None,
    ) -> "MotorSAS":
        politica = CalibradorSAS().calibrar(
            dados_treino, rotulos_treino, ao_progredir=ao_progredir
        )
        return cls(politica)

    @property
    def politica(self) -> PoliticaSAS:
        return self._politica

    @property
    def regras(self) -> tuple[RegraBase, ...]:
        return self._regras

    def listar_politicas(self) -> dict:
        return {
            "versao": self._politica.versao,
            "calibrada_em": self._politica.calibrada_em,
            "total_treino": self._politica.total_treino,
            "fraudes_treino": self._politica.fraudes_treino,
            "regras": [regra.descrever() for regra in self._regras],
        }

    def avaliar(self, transacao: Mapping[str, float]) -> DecisaoSAS:
        faltando = sorted(
            campo for campo in self._campos_obrigatorios if campo not in transacao
        )
        if faltando:
            raise ValueError(f"Campos obrigatorios ausentes na transacao: {faltando}")

        inicio = time.perf_counter()
        # Todas as regras rodam sempre para preservar estatistica completa de disparos.
        disparos = []
        for regra in self._regras:
            resultado = regra.avaliar(transacao)
            if resultado is not None:
                disparos.append(resultado)

        latencia_ms = (time.perf_counter() - inicio) * 1000.0
        if not disparos:
            return DecisaoSAS(
                decisao=0,
                acao=AcaoOperacional.APROVAR,
                regra_principal=None,
                regras_disparadas=(),
                detalhes=(),
                latencia_ms=latencia_ms,
            )

        disparos.sort(key=lambda item: item.prioridade)
        acao_final = (
            AcaoOperacional.BLOQUEAR
            if any(item.acao == AcaoOperacional.BLOQUEAR for item in disparos)
            else AcaoOperacional.ALERTAR
        )
        return DecisaoSAS(
            decisao=1,
            acao=acao_final,
            regra_principal=disparos[0].codigo,
            regras_disparadas=tuple(item.codigo for item in disparos),
            detalhes=tuple(disparos),
            latencia_ms=latencia_ms,
        )

    def avaliar_lote(
        self, transacoes: Iterable[Mapping[str, float]]
    ) -> list[DecisaoSAS]:
        return [self.avaliar(transacao) for transacao in transacoes]

    def salvar_politica(self, caminho: str | Path) -> Path:
        return self._politica.salvar(caminho)
