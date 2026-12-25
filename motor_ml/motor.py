from collections.abc import Iterable, Mapping, Sequence
import json
from pathlib import Path
import time

import joblib
import numpy as np
import pandas as pd

from .modelos import AcaoML, DecisaoML, MetadadosModeloML
from .preprocessador import PreprocessadorML
from .treinador import CallbackProgresso, TreinadorML


class MotorML:
    """Orquestra inferencia e persistencia do Motor ML (XGBoost)."""

    def __init__(
        self,
        preprocessador: PreprocessadorML,
        modelo: object,
        metadados: MetadadosModeloML,
    ) -> None:
        self._preprocessador = preprocessador
        self._modelo = modelo
        self._metadados = metadados

    @classmethod
    def treinar_e_criar(
        cls,
        X_treino: pd.DataFrame,
        y_treino: Sequence[int],
        ao_progredir: CallbackProgresso | None = None,
        treinador: TreinadorML | None = None,
    ) -> "MotorML":
        executor = treinador if treinador is not None else TreinadorML()
        artefato = executor.treinar(X_treino, y_treino, ao_progredir=ao_progredir)
        return cls(
            preprocessador=artefato.preprocessador,
            modelo=artefato.modelo,
            metadados=artefato.metadados,
        )

    @property
    def nome_modelo(self) -> str:
        return self._metadados.nome

    @property
    def metadados(self) -> MetadadosModeloML:
        return self._metadados

    def _classificar_probabilidade(
        self, probabilidade: float, latencia_ms: float
    ) -> DecisaoML:
        meta = self._metadados
        prob = float(probabilidade)
        if prob >= meta.limiar_bloqueio:
            decisao = 1
            acao = AcaoML.BLOQUEAR
        elif prob >= meta.limiar_alerta:
            decisao = 1
            acao = AcaoML.ALERTAR
        else:
            decisao = 0
            acao = AcaoML.APROVAR
        return DecisaoML(
            modelo=meta.nome,
            decisao=decisao,
            acao=acao,
            probabilidade=prob,
            limiar_alerta=meta.limiar_alerta,
            limiar_bloqueio=meta.limiar_bloqueio,
            latencia_ms=latencia_ms,
        )

    def avaliar(self, transacao: Mapping[str, float]) -> DecisaoML:
        inicio = time.perf_counter()
        matriz = self._preprocessador.transformar(transacao)
        prob = float(self._modelo.predict_proba(matriz)[0, 1])
        latencia_ms = (time.perf_counter() - inicio) * 1000.0
        return self._classificar_probabilidade(prob, latencia_ms)

    def avaliar_lote(
        self, transacoes: pd.DataFrame | Iterable[Mapping[str, float]]
    ) -> list[DecisaoML]:
        inicio = time.perf_counter()
        matriz = self._preprocessador.transformar(transacoes)
        probs = np.asarray(self._modelo.predict_proba(matriz)[:, 1], dtype=np.float64)
        total_ms = (time.perf_counter() - inicio) * 1000.0
        latencia_unit = total_ms / len(probs)
        return [
            self._classificar_probabilidade(float(prob), latencia_unit)
            for prob in probs
        ]

    def descrever_modelo(self) -> dict:
        return self._metadados.para_dicionario()

    def salvar(self, diretorio: str | Path) -> Path:
        destino = Path(diretorio)
        destino.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            self._preprocessador, destino / "preprocessador.joblib", compress=3
        )
        joblib.dump(self._modelo, destino / f"{self.nome_modelo}.joblib", compress=3)

        conteudo = json.dumps(self.descrever_modelo(), indent=2, ensure_ascii=False)
        (destino / "metadados_ml.json").write_text(conteudo, encoding="utf-8")
        return destino

    @classmethod
    def de_diretorio(cls, diretorio: str | Path) -> "MotorML":
        origem = Path(diretorio)
        arquivo_meta = origem / "metadados_ml.json"
        if not arquivo_meta.exists():
            raise FileNotFoundError(
                f"Metadados do Motor ML nao encontrados em {arquivo_meta}"
            )
        dados = json.loads(arquivo_meta.read_text(encoding="utf-8"))
        # Compatibilidade com metadados gerados antes da simplificacao para modelo unico.
        if "modelos" in dados and isinstance(dados["modelos"], dict):
            principal = str(dados.get("modelo_principal", TreinadorML.MODELO_PRINCIPAL))
            bruto_meta = dados["modelos"][principal]
        else:
            bruto_meta = dados

        metadados = MetadadosModeloML.de_dicionario(bruto_meta)
        preprocessador = joblib.load(origem / "preprocessador.joblib")
        modelo = joblib.load(origem / f"{metadados.nome}.joblib")

        return cls(
            preprocessador=preprocessador,
            modelo=modelo,
            metadados=metadados,
        )
