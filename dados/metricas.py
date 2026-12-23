from collections.abc import Sequence
from dataclasses import dataclass

from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    roc_auc_score,
)


@dataclass(frozen=True)
class ResultadoMetricas:
    """Indicadores consolidados a partir da matriz de confusao."""

    tp: int
    fp: int
    tn: int
    fn: int
    total: int
    fpr: float
    precisao: float
    recall: float
    f1_score: float
    acuracia: float
    roc_auc: float | None = None
    pr_auc: float | None = None

    def para_dicionario(self) -> dict:
        return {
            "matriz_confusao": {
                "tp": self.tp,
                "fp": self.fp,
                "tn": self.tn,
                "fn": self.fn,
            },
            "total": self.total,
            "fpr": round(self.fpr, 6),
            "precisao": round(self.precisao, 6),
            "recall": round(self.recall, 6),
            "f1_score": round(self.f1_score, 6),
            "acuracia": round(self.acuracia, 6),
            "roc_auc": round(self.roc_auc, 6) if self.roc_auc is not None else None,
            "pr_auc": round(self.pr_auc, 6) if self.pr_auc is not None else None,
        }


class CalculadorMetricas:
    """Calcula metricas de classificacao binaria para comparacao SAS vs. ML."""

    @staticmethod
    def de_contagens(
        tp: int,
        fp: int,
        tn: int,
        fn: int,
        roc_auc: float | None = None,
        pr_auc: float | None = None,
    ) -> ResultadoMetricas:
        total = tp + fp + tn + fn
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        precisao = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (
            (2.0 * precisao * recall) / (precisao + recall)
            if (precisao + recall) > 0.0
            else 0.0
        )
        acuracia = (tp + tn) / total if total > 0 else 0.0
        return ResultadoMetricas(
            tp=int(tp),
            fp=int(fp),
            tn=int(tn),
            fn=int(fn),
            total=int(total),
            fpr=float(fpr),
            precisao=float(precisao),
            recall=float(recall),
            f1_score=float(f1),
            acuracia=float(acuracia),
            roc_auc=roc_auc,
            pr_auc=pr_auc,
        )

    @classmethod
    def calcular(
        cls,
        y_real: Sequence[int],
        y_pred: Sequence[int],
        probabilidades: Sequence[float] | None = None,
    ) -> ResultadoMetricas:
        reais = [int(v) for v in y_real]
        preditos = [int(v) for v in y_pred]
        if not reais:
            raise ValueError("As listas de rotulos nao podem estar vazias")
        if len(reais) != len(preditos):
            raise ValueError("y_real e y_pred devem ter o mesmo tamanho")

        tn, fp, fn, tp = confusion_matrix(reais, preditos, labels=[0, 1]).ravel()

        roc_auc = None
        pr_auc = None
        if probabilidades is not None:
            probs = [float(p) for p in probabilidades]
            if len(probs) != len(reais):
                raise ValueError("probabilidades deve ter o mesmo tamanho de y_real")
            if len(set(reais)) == 2:
                roc_auc = float(roc_auc_score(reais, probs))
                pr_auc = float(average_precision_score(reais, probs))

        return cls.de_contagens(
            tp=int(tp),
            fp=int(fp),
            tn=int(tn),
            fn=int(fn),
            roc_auc=roc_auc,
            pr_auc=pr_auc,
        )


class AcumuladorMetricas:
    """Atualiza a matriz de confusao incrementalmente durante transmissao em lotes."""

    def __init__(self) -> None:
        self._tp = 0
        self._fp = 0
        self._tn = 0
        self._fn = 0

    def atualizar(
        self, y_real: Sequence[int], y_pred: Sequence[int]
    ) -> ResultadoMetricas:
        reais = [int(v) for v in y_real]
        preditos = [int(v) for v in y_pred]
        if len(reais) != len(preditos):
            raise ValueError("y_real e y_pred devem ter o mesmo tamanho")
        if reais:
            tn, fp, fn, tp = confusion_matrix(reais, preditos, labels=[0, 1]).ravel()
            self._tp += int(tp)
            self._fp += int(fp)
            self._tn += int(tn)
            self._fn += int(fn)
        return self.atual()

    def atual(self) -> ResultadoMetricas:
        return CalculadorMetricas.de_contagens(
            tp=self._tp, fp=self._fp, tn=self._tn, fn=self._fn
        )

    def reiniciar(self) -> None:
        self._tp = 0
        self._fp = 0
        self._tn = 0
        self._fn = 0
