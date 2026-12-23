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
    """Orquestra inferencia, comparacao e persistencia de XGBoost e Random Forest."""

    def __init__(
        self,
        preprocessador: PreprocessadorML,
        modelos: Mapping[str, object],
        metadados: Mapping[str, MetadadosModeloML],
        modelo_principal: str = TreinadorML.MODELO_PRINCIPAL,
    ) -> None:
        if not modelos:
            raise ValueError("MotorML exige ao menos um modelo treinado")
        if set(modelos.keys()) != set(metadados.keys()):
            raise ValueError("Os nomes em modelos e metadados devem coincidir")
        if modelo_principal not in modelos:
            raise ValueError(f"Modelo principal inexistente: {modelo_principal}")

        self._preprocessador = preprocessador
        self._modelos = dict(modelos)
        self._metadados = dict(metadados)
        self._modelo_principal = modelo_principal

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
            modelos=artefato.modelos,
            metadados=artefato.metadados,
            modelo_principal=executor.MODELO_PRINCIPAL,
        )

    @property
    def modelo_principal(self) -> str:
        return self._modelo_principal

    @property
    def nomes_modelos(self) -> tuple[str, ...]:
        return tuple(self._modelos.keys())

    @property
    def metadados(self) -> dict[str, MetadadosModeloML]:
        return dict(self._metadados)

    def _obter_modelo(self, nome: str | None) -> tuple[str, object]:
        escolhido = nome if nome is not None else self._modelo_principal
        if escolhido not in self._modelos:
            raise ValueError(f"Modelo desconhecido: {escolhido}")
        return escolhido, self._modelos[escolhido]

    def _classificar_probabilidade(
        self, nome_modelo: str, probabilidade: float, latencia_ms: float
    ) -> DecisaoML:
        meta = self._metadados[nome_modelo]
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
            modelo=nome_modelo,
            decisao=decisao,
            acao=acao,
            probabilidade=prob,
            limiar_alerta=meta.limiar_alerta,
            limiar_bloqueio=meta.limiar_bloqueio,
            latencia_ms=latencia_ms,
        )

    def avaliar(
        self, transacao: Mapping[str, float], modelo: str | None = None
    ) -> DecisaoML:
        nome, estimador = self._obter_modelo(modelo)
        inicio = time.perf_counter()
        matriz = self._preprocessador.transformar(transacao)
        prob = float(estimador.predict_proba(matriz)[0, 1])
        latencia_ms = (time.perf_counter() - inicio) * 1000.0
        return self._classificar_probabilidade(nome, prob, latencia_ms)

    def avaliar_todos(
        self, transacao: Mapping[str, float]
    ) -> dict[str, DecisaoML]:
        inicio_prep = time.perf_counter()
        matriz = self._preprocessador.transformar(transacao)
        prep_ms = (time.perf_counter() - inicio_prep) * 1000.0

        resultados = {}
        for nome, estimador in self._modelos.items():
            inicio = time.perf_counter()
            prob = float(estimador.predict_proba(matriz)[0, 1])
            latencia_ms = prep_ms + (time.perf_counter() - inicio) * 1000.0
            resultados[nome] = self._classificar_probabilidade(nome, prob, latencia_ms)
        return resultados

    def avaliar_lote(
        self,
        transacoes: pd.DataFrame | Iterable[Mapping[str, float]],
        modelo: str | None = None,
    ) -> list[DecisaoML]:
        nome, estimador = self._obter_modelo(modelo)
        inicio = time.perf_counter()
        matriz = self._preprocessador.transformar(transacoes)
        probs = np.asarray(estimador.predict_proba(matriz)[:, 1], dtype=np.float64)
        total_ms = (time.perf_counter() - inicio) * 1000.0
        latencia_unit = total_ms / len(probs)
        return [
            self._classificar_probabilidade(nome, float(prob), latencia_unit)
            for prob in probs
        ]

    def avaliar_lote_todos(
        self, transacoes: pd.DataFrame | Iterable[Mapping[str, float]]
    ) -> dict[str, list[DecisaoML]]:
        inicio_prep = time.perf_counter()
        matriz = self._preprocessador.transformar(transacoes)
        prep_ms = (time.perf_counter() - inicio_prep) * 1000.0

        resultados = {}
        for nome, estimador in self._modelos.items():
            inicio = time.perf_counter()
            probs = np.asarray(estimador.predict_proba(matriz)[:, 1], dtype=np.float64)
            total_ms = prep_ms + (time.perf_counter() - inicio) * 1000.0
            latencia_unit = total_ms / len(probs)
            resultados[nome] = [
                self._classificar_probabilidade(nome, float(prob), latencia_unit)
                for prob in probs
            ]
        return resultados

    def descrever_modelos(self) -> dict:
        return {
            "modelo_principal": self._modelo_principal,
            "modelos": {
                nome: meta.para_dicionario() for nome, meta in self._metadados.items()
            },
        }

    def salvar(self, diretorio: str | Path) -> Path:
        destino = Path(diretorio)
        destino.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            self._preprocessador, destino / "preprocessador.joblib", compress=3
        )
        for nome, estimador in self._modelos.items():
            joblib.dump(estimador, destino / f"{nome}.joblib", compress=3)

        conteudo = json.dumps(self.descrever_modelos(), indent=2, ensure_ascii=False)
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
        preprocessador = joblib.load(origem / "preprocessador.joblib")

        modelos = {}
        metadados = {}
        for nome, bruto in dados["modelos"].items():
            modelos[nome] = joblib.load(origem / f"{nome}.joblib")
            metadados[nome] = MetadadosModeloML.de_dicionario(bruto)

        return cls(
            preprocessador=preprocessador,
            modelos=modelos,
            metadados=metadados,
            modelo_principal=str(dados["modelo_principal"]),
        )
