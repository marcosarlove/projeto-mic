from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_curve
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier

from dados.metricas import CalculadorMetricas

from .modelos import MetadadosModeloML
from .preprocessador import PreprocessadorML

CallbackProgresso = Callable[[int, str], None]


@dataclass
class ArtefatoTreinadoML:
    preprocessador: PreprocessadorML
    modelo: object
    metadados: MetadadosModeloML


class TreinadorML:
    """Treina o Motor ML (XGBoost) com calibracao interna de limiares."""

    MODELO_PRINCIPAL = "xgboost"

    def __init__(
        self,
        semente_aleatoria: int = 42,
        proporcao_validacao: float = 0.20,
        recall_alvo: float = 0.85,
        limiar_bloqueio_minimo: float = 0.85,
        n_estimadores_xgb: int = 200,
    ) -> None:
        if not 0.0 < proporcao_validacao < 0.5:
            raise ValueError("proporcao_validacao deve estar entre 0 e 0.5")
        if not 0.5 <= recall_alvo <= 0.99:
            raise ValueError("recall_alvo deve estar entre 0.5 e 0.99")
        if not 0.5 <= limiar_bloqueio_minimo < 1.0:
            raise ValueError("limiar_bloqueio_minimo deve estar em [0.5, 1.0)")
        if n_estimadores_xgb < 1:
            raise ValueError("n_estimadores_xgb deve ser maior ou igual a 1")

        self._semente_aleatoria = semente_aleatoria
        self._proporcao_validacao = proporcao_validacao
        self._recall_alvo = recall_alvo
        self._limiar_bloqueio_minimo = limiar_bloqueio_minimo
        self._n_estimadores_xgb = n_estimadores_xgb

    def _criar_xgboost(self, peso_positivo: float) -> XGBClassifier:
        return XGBClassifier(
            n_estimators=self._n_estimadores_xgb,
            max_depth=6,
            learning_rate=0.08,
            subsample=0.8,
            colsample_bytree=0.8,
            min_child_weight=5,
            scale_pos_weight=round(float(peso_positivo), 4),
            tree_method="hist",
            eval_metric="aucpr",
            random_state=self._semente_aleatoria,
            n_jobs=-1,
        )

    @staticmethod
    def _peso_positivo(y_arr: np.ndarray) -> float:
        fraudes = int((y_arr == 1).sum())
        legitimas = int((y_arr == 0).sum())
        return legitimas / fraudes if fraudes > 0 else 1.0

    @staticmethod
    def _calibrar_limiares(
        y_val: np.ndarray,
        probs_val: np.ndarray,
        recall_alvo: float,
        limiar_bloqueio_minimo: float,
    ) -> tuple[float, float]:
        precisoes, recalls, limiares = precision_recall_curve(y_val, probs_val)
        if len(limiares) == 0:
            limiar_alerta = 0.50
            limiar_bloqueio = min(0.995, max(limiar_bloqueio_minimo, 0.75))
            return limiar_alerta, limiar_bloqueio

        p = precisoes[:-1]
        r = recalls[:-1]
        denominador = p + r
        equilibrio = np.divide(
            2.0 * p * r,
            denominador,
            out=np.zeros_like(denominador, dtype=np.float64),
            where=denominador > 0.0,
        )
        mascara_eq = (limiares >= 0.01) & (limiares <= 0.995)
        if np.any(mascara_eq):
            cand_eq = equilibrio[mascara_eq]
            cand_lim_eq = limiares[mascara_eq]
        else:
            cand_eq = equilibrio
            cand_lim_eq = limiares
        melhor_eq = float(cand_eq.max())
        # Em caso de empate no equilibrio, prefere o corte mais alto para reduzir falsos positivos.
        limiar_eq = float(cand_lim_eq[cand_eq == melhor_eq].max())

        indices_recall = np.where((r >= recall_alvo) & (limiares >= 1e-4))[0]
        if len(indices_recall) == 0:
            indices_recall = np.where(r >= recall_alvo)[0]

        if len(indices_recall) > 0:
            p_cand = p[indices_recall]
            lim_cand = limiares[indices_recall]
            melhor_p = float(p_cand.max())
            limiar_alerta = float(lim_cand[p_cand == melhor_p].max())
        else:
            limiar_alerta = limiar_eq

        limiar_alerta = float(min(0.99, max(1e-4, limiar_alerta)))
        if limiar_eq > limiar_alerta:
            limiar_bloqueio = float(min(0.995, limiar_eq))
        else:
            limiar_bloqueio = float(
                min(
                    0.995,
                    max(
                        limiar_bloqueio_minimo,
                        limiar_alerta + 0.5 * (1.0 - limiar_alerta),
                    ),
                )
            )
        return limiar_alerta, limiar_bloqueio

    def treinar(
        self,
        X_treino: pd.DataFrame,
        y_treino: Sequence[int],
        ao_progredir: CallbackProgresso | None = None,
    ) -> ArtefatoTreinadoML:
        if not isinstance(X_treino, pd.DataFrame) or X_treino.empty:
            raise ValueError("X_treino deve ser um DataFrame nao vazio")
        y_arr = np.asarray([int(v) for v in y_treino], dtype=np.int8)
        if len(y_arr) != len(X_treino):
            raise ValueError("X_treino e y_treino devem ter o mesmo tamanho")

        total_fraudes = int((y_arr == 1).sum())
        total_legit = int((y_arr == 0).sum())
        if total_fraudes < 2 or total_legit < 2:
            raise ValueError(
                "Treino exige pelo menos 2 transacoes legitimas e 2 fraudes"
            )
        if not set(np.unique(y_arr)).issubset({0, 1}):
            raise ValueError("y_treino deve conter apenas rotulos 0 e 1")

        self._notificar(ao_progredir, 10, "Preparando validacao interna")
        X_ajuste, X_val, y_ajuste, y_val = train_test_split(
            X_treino,
            y_arr,
            test_size=self._proporcao_validacao,
            stratify=y_arr,
            random_state=self._semente_aleatoria,
        )

        # Escalonamento interno isolado para evitar vazamento na escolha do limiar.
        prep_val = PreprocessadorML()
        X_ajuste_mat = prep_val.ajustar_e_transformar(X_ajuste)
        X_val_mat = prep_val.transformar(X_val)

        self._notificar(
            ao_progredir, 30, "Calibrando faixas de alerta e bloqueio do XGBoost"
        )
        xgb_val = self._criar_xgboost(self._peso_positivo(y_ajuste))
        xgb_val.fit(X_ajuste_mat, y_ajuste)
        probs_xgb_val = xgb_val.predict_proba(X_val_mat)[:, 1]
        alerta_xgb, bloqueio_xgb = self._calibrar_limiares(
            y_val,
            probs_xgb_val,
            self._recall_alvo,
            self._limiar_bloqueio_minimo,
        )
        metricas_xgb_val = CalculadorMetricas.calcular(
            y_val.tolist(),
            (probs_xgb_val >= alerta_xgb).astype(int).tolist(),
        ).para_dicionario()
        metricas_xgb_bloq = CalculadorMetricas.calcular(
            y_val.tolist(),
            (probs_xgb_val >= bloqueio_xgb).astype(int).tolist(),
        ).para_dicionario()

        self._notificar(
            ao_progredir, 60, "Ajustando escala sobre todo o conjunto de treino"
        )
        prep_final = PreprocessadorML()
        X_treino_mat = prep_final.ajustar_e_transformar(X_treino)

        self._notificar(
            ao_progredir, 80, "Treinando Motor ML (XGBoost) definitivo"
        )
        xgb_final = self._criar_xgboost(self._peso_positivo(y_arr))
        xgb_final.fit(X_treino_mat, y_arr)

        agora = datetime.now(timezone.utc).isoformat()
        metadados = MetadadosModeloML(
            nome=self.MODELO_PRINCIPAL,
            algoritmo="XGBoost",
            treinado_em=agora,
            total_treino=len(y_arr),
            fraudes_treino=total_fraudes,
            total_validacao=len(y_val),
            fraudes_validacao=int((y_val == 1).sum()),
            limiar_alerta=alerta_xgb,
            limiar_bloqueio=bloqueio_xgb,
            metricas_validacao=metricas_xgb_val,
            metricas_bloqueio_validacao=metricas_xgb_bloq,
        )

        self._notificar(ao_progredir, 100, "Motor ML (XGBoost) treinado e calibrado")
        return ArtefatoTreinadoML(
            preprocessador=prep_final,
            modelo=xgb_final,
            metadados=metadados,
        )

    @staticmethod
    def _notificar(
        callback: CallbackProgresso | None, percentual: int, mensagem: str
    ) -> None:
        if callback is not None:
            callback(percentual, mensagem)
