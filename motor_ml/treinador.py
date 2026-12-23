from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

from imblearn.over_sampling import SMOTE
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import precision_recall_curve
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier

from dados.metricas import CalculadorMetricas

from .modelos import ImportanciaAtributo, MetadadosModeloML
from .preprocessador import PreprocessadorML

CallbackProgresso = Callable[[int, str], None]


@dataclass
class ArtefatoTreinadoML:
    preprocessador: PreprocessadorML
    modelos: dict[str, object]
    metadados: dict[str, MetadadosModeloML]


class TreinadorML:
    """Treina XGBoost e Random Forest com calibracao interna de limiares."""

    MODELO_PRINCIPAL = "xgboost"
    MODELO_SECUNDARIO = "random_forest"
    MODELOS_SUPORTADOS = ("xgboost", "random_forest")
    ESTRATEGIAS_SUPORTADAS = ("pesos_classe", "smote")
    CRITERIOS_CALIBRACAO = ("recall_minimo", "f1_maximo")

    def __init__(
        self,
        semente_aleatoria: int = 42,
        proporcao_validacao: float = 0.20,
        estrategia_desbalanceamento: str = "pesos_classe",
        criterio_calibracao: str = "recall_minimo",
        recall_alvo: float = 0.85,
        limiar_bloqueio_minimo: float = 0.85,
        n_estimadores_xgb: int = 200,
        n_estimadores_rf: int = 100,
        profundidade_max_rf: int = 12,
        proporcao_amostra_rf: float = 0.50,
    ) -> None:
        if not 0.0 < proporcao_validacao < 0.5:
            raise ValueError("proporcao_validacao deve estar entre 0 e 0.5")
        if estrategia_desbalanceamento not in self.ESTRATEGIAS_SUPORTADAS:
            raise ValueError(
                f"estrategia_desbalanceamento invalida: {estrategia_desbalanceamento}"
            )
        if criterio_calibracao not in self.CRITERIOS_CALIBRACAO:
            raise ValueError(
                f"criterio_calibracao invalido: {criterio_calibracao}"
            )
        if not 0.5 <= recall_alvo <= 0.99:
            raise ValueError("recall_alvo deve estar entre 0.5 e 0.99")
        if not 0.5 <= limiar_bloqueio_minimo < 1.0:
            raise ValueError("limiar_bloqueio_minimo deve estar em [0.5, 1.0)")
        if not 0.1 <= proporcao_amostra_rf <= 1.0:
            raise ValueError("proporcao_amostra_rf deve estar entre 0.1 e 1.0")

        self._semente_aleatoria = semente_aleatoria
        self._proporcao_validacao = proporcao_validacao
        self._estrategia = estrategia_desbalanceamento
        self._criterio_calibracao = criterio_calibracao
        self._recall_alvo = recall_alvo
        self._limiar_bloqueio_minimo = limiar_bloqueio_minimo
        self._n_estimadores_xgb = n_estimadores_xgb
        self._n_estimadores_rf = n_estimadores_rf
        self._profundidade_max_rf = profundidade_max_rf
        self._proporcao_amostra_rf = proporcao_amostra_rf

    def _criar_xgboost(self, peso_positivo: float) -> tuple[XGBClassifier, dict]:
        params = {
            "n_estimators": self._n_estimadores_xgb,
            "max_depth": 6,
            "learning_rate": 0.08,
            "subsample": 0.8,
            "colsample_bytree": 0.8,
            "min_child_weight": 5,
            "scale_pos_weight": round(float(peso_positivo), 4),
            "tree_method": "hist",
            "eval_metric": "aucpr",
            "random_state": self._semente_aleatoria,
            "n_jobs": -1,
        }
        modelo = XGBClassifier(**params)
        return modelo, params

    def _criar_random_forest(self) -> tuple[RandomForestClassifier, dict]:
        peso_classe = (
            "balanced_subsample" if self._estrategia == "pesos_classe" else None
        )
        params = {
            "n_estimators": self._n_estimadores_rf,
            "max_depth": self._profundidade_max_rf,
            "max_samples": self._proporcao_amostra_rf,
            "min_samples_leaf": 2,
            "class_weight": peso_classe,
            "random_state": self._semente_aleatoria,
            "n_jobs": -1,
        }
        modelo = RandomForestClassifier(**params)
        return modelo, params

    def _aplicar_smote_se_necessario(
        self, X_mat: np.ndarray, y_arr: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        if self._estrategia != "smote":
            return X_mat, y_arr

        total_fraudes = int((y_arr == 1).sum())
        total_legit = int((y_arr == 0).sum())
        if total_fraudes < 2 or total_legit == 0:
            return X_mat, y_arr

        razao_atual = total_fraudes / total_legit
        alvo_smote = 0.10
        if razao_atual >= alvo_smote:
            return X_mat, y_arr

        k_vizinhos = min(5, total_fraudes - 1)
        amostrador = SMOTE(
            sampling_strategy=alvo_smote,
            k_neighbors=k_vizinhos,
            random_state=self._semente_aleatoria,
        )
        return amostrador.fit_resample(X_mat, y_arr)

    def _peso_positivo(self, y_arr: np.ndarray) -> float:
        if self._estrategia != "pesos_classe":
            return 1.0
        fraudes = int((y_arr == 1).sum())
        legitimas = int((y_arr == 0).sum())
        return legitimas / fraudes if fraudes > 0 else 1.0

    @staticmethod
    def _calibrar_limiares(
        y_val: np.ndarray,
        probs_val: np.ndarray,
        criterio: str,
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
        f1 = np.divide(
            2.0 * p * r,
            denominador,
            out=np.zeros_like(denominador, dtype=np.float64),
            where=denominador > 0.0,
        )
        mascara_f1 = (limiares >= 0.01) & (limiares <= 0.995)
        if np.any(mascara_f1):
            cand_f1 = f1[mascara_f1]
            cand_lim_f1 = limiares[mascara_f1]
        else:
            cand_f1 = f1
            cand_lim_f1 = limiares
        melhor_f1 = float(cand_f1.max())
        # Em caso de empate no F1, prefere o corte mais alto para reduzir falsos positivos.
        limiar_f1 = float(cand_lim_f1[cand_f1 == melhor_f1].max())

        if criterio == "f1_maximo":
            limiar_alerta = float(min(0.99, max(1e-4, limiar_f1)))
            limiar_bloqueio = min(
                0.995,
                max(limiar_bloqueio_minimo, limiar_alerta + 0.5 * (1.0 - limiar_alerta)),
            )
            return limiar_alerta, limiar_bloqueio

        indices_recall = np.where((r >= recall_alvo) & (limiares >= 1e-4))[0]
        if len(indices_recall) == 0:
            indices_recall = np.where(r >= recall_alvo)[0]

        if len(indices_recall) > 0:
            p_cand = p[indices_recall]
            lim_cand = limiares[indices_recall]
            melhor_p = float(p_cand.max())
            limiar_alerta = float(lim_cand[p_cand == melhor_p].max())
        else:
            limiar_alerta = limiar_f1

        limiar_alerta = float(min(0.99, max(1e-4, limiar_alerta)))
        if limiar_f1 > limiar_alerta:
            limiar_bloqueio = float(min(0.995, limiar_f1))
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

    @staticmethod
    def _extrair_importancias_top(
        modelo, topo: int = 10
    ) -> tuple[ImportanciaAtributo, ...]:
        valores = np.asarray(modelo.feature_importances_, dtype=np.float64)
        pares = sorted(
            zip(PreprocessadorML.COLUNAS_ENTRADA, valores),
            key=lambda item: item[1],
            reverse=True,
        )[:topo]
        return tuple(
            ImportanciaAtributo(atributo=nome, importancia=float(imp))
            for nome, imp in pares
        )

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

        self._notificar(ao_progredir, 5, "Preparando validacao interna estratificada")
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
        X_ajuste_fit, y_ajuste_fit = self._aplicar_smote_se_necessario(
            X_ajuste_mat, y_ajuste
        )

        self._notificar(ao_progredir, 15, "Treinando XGBoost para calibracao de limiar")
        xgb_val, _ = self._criar_xgboost(self._peso_positivo(y_ajuste_fit))
        xgb_val.fit(X_ajuste_fit, y_ajuste_fit)
        probs_xgb_val = xgb_val.predict_proba(X_val_mat)[:, 1]
        alerta_xgb, bloqueio_xgb = self._calibrar_limiares(
            y_val,
            probs_xgb_val,
            self._criterio_calibracao,
            self._recall_alvo,
            self._limiar_bloqueio_minimo,
        )
        metricas_xgb_val = CalculadorMetricas.calcular(
            y_val.tolist(),
            (probs_xgb_val >= alerta_xgb).astype(int).tolist(),
            probabilidades=probs_xgb_val.tolist(),
        ).para_dicionario()
        metricas_xgb_bloq = CalculadorMetricas.calcular(
            y_val.tolist(),
            (probs_xgb_val >= bloqueio_xgb).astype(int).tolist(),
            probabilidades=probs_xgb_val.tolist(),
        ).para_dicionario()

        self._notificar(
            ao_progredir, 40, "Treinando Random Forest para calibracao de limiar"
        )
        rf_val, _ = self._criar_random_forest()
        rf_val.fit(X_ajuste_fit, y_ajuste_fit)
        probs_rf_val = rf_val.predict_proba(X_val_mat)[:, 1]
        alerta_rf, bloqueio_rf = self._calibrar_limiares(
            y_val,
            probs_rf_val,
            self._criterio_calibracao,
            self._recall_alvo,
            self._limiar_bloqueio_minimo,
        )
        metricas_rf_val = CalculadorMetricas.calcular(
            y_val.tolist(),
            (probs_rf_val >= alerta_rf).astype(int).tolist(),
            probabilidades=probs_rf_val.tolist(),
        ).para_dicionario()
        metricas_rf_bloq = CalculadorMetricas.calcular(
            y_val.tolist(),
            (probs_rf_val >= bloqueio_rf).astype(int).tolist(),
            probabilidades=probs_rf_val.tolist(),
        ).para_dicionario()

        self._notificar(
            ao_progredir, 65, "Ajustando preprocessador final sobre todo o treino"
        )
        prep_final = PreprocessadorML()
        X_treino_mat = prep_final.ajustar_e_transformar(X_treino)
        X_treino_fit, y_treino_fit = self._aplicar_smote_se_necessario(
            X_treino_mat, y_arr
        )

        self._notificar(
            ao_progredir, 75, "Treinando XGBoost definitivo sobre 100% do treino"
        )
        xgb_final, params_xgb = self._criar_xgboost(self._peso_positivo(y_treino_fit))
        xgb_final.fit(X_treino_fit, y_treino_fit)

        self._notificar(
            ao_progredir, 90, "Treinando Random Forest definitivo sobre 100% do treino"
        )
        rf_final, params_rf = self._criar_random_forest()
        rf_final.fit(X_treino_fit, y_treino_fit)

        agora = datetime.now(timezone.utc).isoformat()
        total_val = len(y_val)
        fraudes_val = int((y_val == 1).sum())

        metadados = {
            self.MODELO_PRINCIPAL: MetadadosModeloML(
                nome=self.MODELO_PRINCIPAL,
                algoritmo="XGBoost (Extreme Gradient Boosting)",
                treinado_em=agora,
                total_treino=len(y_arr),
                fraudes_treino=total_fraudes,
                total_validacao=total_val,
                fraudes_validacao=fraudes_val,
                estrategia_desbalanceamento=self._estrategia,
                criterio_calibracao=self._criterio_calibracao,
                limiar_alerta=alerta_xgb,
                limiar_bloqueio=bloqueio_xgb,
                hiperparametros=params_xgb,
                metricas_validacao=metricas_xgb_val,
                metricas_bloqueio_validacao=metricas_xgb_bloq,
                importancias_top=self._extrair_importancias_top(xgb_final),
            ),
            self.MODELO_SECUNDARIO: MetadadosModeloML(
                nome=self.MODELO_SECUNDARIO,
                algoritmo="Random Forest",
                treinado_em=agora,
                total_treino=len(y_arr),
                fraudes_treino=total_fraudes,
                total_validacao=total_val,
                fraudes_validacao=fraudes_val,
                estrategia_desbalanceamento=self._estrategia,
                criterio_calibracao=self._criterio_calibracao,
                limiar_alerta=alerta_rf,
                limiar_bloqueio=bloqueio_rf,
                hiperparametros=params_rf,
                metricas_validacao=metricas_rf_val,
                metricas_bloqueio_validacao=metricas_rf_bloq,
                importancias_top=self._extrair_importancias_top(rf_final),
            ),
        }

        self._notificar(ao_progredir, 100, "Modelos ML treinados e calibrados")
        return ArtefatoTreinadoML(
            preprocessador=prep_final,
            modelos={
                self.MODELO_PRINCIPAL: xgb_final,
                self.MODELO_SECUNDARIO: rf_final,
            },
            metadados=metadados,
        )

    @staticmethod
    def _notificar(
        callback: CallbackProgresso | None, percentual: int, mensagem: str
    ) -> None:
        if callback is not None:
            callback(percentual, mensagem)
