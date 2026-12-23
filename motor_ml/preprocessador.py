from collections.abc import Iterable, Mapping

import numpy as np
import pandas as pd
from sklearn.preprocessing import RobustScaler


class PreprocessadorML:
    """Valida as 30 colunas de entrada e escalona apenas Time e Amount."""

    COLUNAS_ENTRADA = ("Time",) + tuple(f"V{i}" for i in range(1, 29)) + ("Amount",)
    COLUNAS_ESCALONADAS = ("Time", "Amount")
    INDICES_ESCALONADAS = (0, 29)

    def __init__(self) -> None:
        self._escalonador = RobustScaler()
        self._ajustado = False

    @property
    def ajustado(self) -> bool:
        return self._ajustado

    def _validar_chaves(self, colunas: Iterable[str]) -> None:
        presentes = set(colunas)
        faltando = [col for col in self.COLUNAS_ENTRADA if col not in presentes]
        if faltando:
            raise ValueError(f"Colunas obrigatorias ausentes para ML: {faltando}")

    def _para_matriz(
        self,
        dados: pd.DataFrame | Mapping[str, float] | Iterable[Mapping[str, float]],
    ) -> np.ndarray:
        if isinstance(dados, pd.DataFrame):
            self._validar_chaves(dados.columns)
            if dados.empty:
                raise ValueError("Conjunto de entrada vazio para preprocessamento")
            matriz = dados[list(self.COLUNAS_ENTRADA)].to_numpy(
                dtype=np.float64, copy=True
            )
        elif isinstance(dados, Mapping):
            self._validar_chaves(dados.keys())
            try:
                linha = [float(dados[col]) for col in self.COLUNAS_ENTRADA]
            except (TypeError, ValueError) as exc:
                raise ValueError("Valores nao numericos na transacao") from exc
            matriz = np.asarray([linha], dtype=np.float64)
        else:
            registros = list(dados)
            if not registros:
                raise ValueError("Lote vazio para preprocessamento")
            linhas = []
            for item in registros:
                self._validar_chaves(item.keys())
                try:
                    linhas.append([float(item[col]) for col in self.COLUNAS_ENTRADA])
                except (TypeError, ValueError) as exc:
                    raise ValueError("Valores nao numericos no lote") from exc
            matriz = np.asarray(linhas, dtype=np.float64)

        if np.isnan(matriz).any():
            raise ValueError("Entrada para ML contem valores nulos (NaN)")
        if np.isinf(matriz).any():
            raise ValueError("Entrada para ML contem valores infinitos")
        return matriz

    def ajustar(
        self, X_treino: pd.DataFrame | Iterable[Mapping[str, float]]
    ) -> "PreprocessadorML":
        matriz = self._para_matriz(X_treino)
        self._escalonador.fit(matriz[:, list(self.INDICES_ESCALONADAS)])
        self._ajustado = True
        return self

    def transformar(
        self,
        dados: pd.DataFrame | Mapping[str, float] | Iterable[Mapping[str, float]],
    ) -> np.ndarray:
        if not self._ajustado:
            raise RuntimeError(
                "PreprocessadorML precisa ser ajustado antes de transformar dados"
            )
        matriz = self._para_matriz(dados)
        cols = list(self.INDICES_ESCALONADAS)
        # Apenas Time e Amount precisam de escala; V1-V28 ja vem padronizados pelo PCA.
        matriz[:, cols] = self._escalonador.transform(matriz[:, cols])
        return matriz

    def ajustar_e_transformar(
        self, X_treino: pd.DataFrame | Iterable[Mapping[str, float]]
    ) -> np.ndarray:
        self.ajustar(X_treino)
        return self.transformar(X_treino)
