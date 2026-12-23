from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd

from motor_ml import (
    AcaoML,
    MetadadosModeloML,
    MotorML,
    PreprocessadorML,
    TreinadorML,
)


def gerar_dados_sinteticos(
    total_legit: int = 240, total_fraude: int = 24, semente: int = 42
) -> tuple[pd.DataFrame, pd.Series]:
    rng = np.random.default_rng(semente)
    colunas = list(PreprocessadorML.COLUNAS_ENTRADA)

    legit = np.zeros((total_legit, len(colunas)), dtype=np.float64)
    legit[:, 0] = rng.uniform(0.0, 100000.0, size=total_legit)
    legit[:, 1:29] = rng.normal(0.0, 1.0, size=(total_legit, 28))
    legit[:, 29] = rng.uniform(1.0, 200.0, size=total_legit)

    fraude = np.zeros((total_fraude, len(colunas)), dtype=np.float64)
    fraude[:, 0] = rng.uniform(0.0, 100000.0, size=total_fraude)
    fraude[:, 1:29] = rng.normal(0.0, 1.0, size=(total_fraude, 28))
    # Cria assinatura forte em V14, V17 e V11 para separacao estavel.
    fraude[:, 14] = rng.normal(-6.0, 0.8, size=total_fraude)
    fraude[:, 17] = rng.normal(-6.5, 0.8, size=total_fraude)
    fraude[:, 11] = rng.normal(4.5, 0.7, size=total_fraude)
    fraude[:, 29] = rng.uniform(0.1, 1500.0, size=total_fraude)

    X = pd.DataFrame(np.vstack([legit, fraude]), columns=colunas)
    y = pd.Series([0] * total_legit + [1] * total_fraude, name="Class")
    return X, y


class _EstimadorFixo:
    def __init__(self, probabilidades: list[float]) -> None:
        self._probs = np.asarray(probabilidades, dtype=np.float64)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        probs = self._probs[: len(X)]
        return np.column_stack([1.0 - probs, probs])


class TestePreprocessadorML(unittest.TestCase):
    def test_escalona_apenas_time_e_amount_e_ignora_class(self) -> None:
        X, _ = gerar_dados_sinteticos(total_legit=40, total_fraude=5)
        X_com_class = X.copy()
        X_com_class["Class"] = 1

        prep = PreprocessadorML()
        with self.assertRaises(RuntimeError):
            prep.transformar(X)

        matriz = prep.ajustar_e_transformar(X_com_class)
        self.assertEqual(matriz.shape, (45, 30))
        np.testing.assert_allclose(matriz[:, 1:29], X.iloc[:, 1:29].to_numpy())
        self.assertFalse(np.allclose(matriz[:, 0], X["Time"].to_numpy()))
        self.assertFalse(np.allclose(matriz[:, 29], X["Amount"].to_numpy()))

    def test_validacoes_de_entrada(self) -> None:
        X, _ = gerar_dados_sinteticos(total_legit=20, total_fraude=5)
        prep = PreprocessadorML().ajustar(X)

        sem_v14 = X.drop(columns=["V14"])
        with self.assertRaises(ValueError):
            prep.transformar(sem_v14)

        com_nulo = X.copy()
        com_nulo.loc[0, "V1"] = np.nan
        with self.assertRaises(ValueError):
            prep.transformar(com_nulo)

        com_inf = X.copy()
        com_inf.loc[0, "Amount"] = np.inf
        with self.assertRaises(ValueError):
            prep.transformar(com_inf)


class TesteMotorML(unittest.TestCase):
    def setUp(self) -> None:
        self.X, self.y = gerar_dados_sinteticos()
        self.eventos: list[tuple[int, str]] = []
        self.treinador = TreinadorML(
            n_estimadores_xgb=20,
            n_estimadores_rf=20,
        )
        self.motor = MotorML.treinar_e_criar(
            self.X,
            self.y,
            ao_progredir=lambda pct, msg: self.eventos.append((pct, msg)),
            treinador=self.treinador,
        )

    def test_treina_dois_modelos_com_metadados_e_progresso(self) -> None:
        self.assertEqual(self.motor.modelo_principal, "xgboost")
        self.assertEqual(self.motor.nomes_modelos, ("xgboost", "random_forest"))
        self.assertEqual(self.eventos[-1][0], 100)

        descricao = self.motor.descrever_modelos()
        for nome in ("xgboost", "random_forest"):
            meta = descricao["modelos"][nome]
            self.assertEqual(meta["estrategia_desbalanceamento"], "pesos_classe")
            self.assertEqual(meta["criterio_calibracao"], "recall_minimo")
            self.assertGreater(meta["limiar_alerta"], 0.0)
            self.assertGreater(meta["limiar_bloqueio"], meta["limiar_alerta"])
            self.assertLess(meta["limiar_bloqueio"], 1.0)
            self.assertIsNotNone(meta["metricas_validacao"]["roc_auc"])
            self.assertIsNotNone(meta["metricas_validacao"]["pr_auc"])
            self.assertIsNotNone(meta["metricas_bloqueio_validacao"]["f1_score"])
            self.assertEqual(len(meta["importancias_top"]), 10)

    def test_inferencia_unitaria_lote_e_ignorancia_de_class(self) -> None:
        legit = self.X.iloc[0].to_dict()
        legit["Class"] = 1
        fraude = self.X.iloc[-1].to_dict()
        fraude["Class"] = 0

        dec_legit = self.motor.avaliar(legit)
        dec_fraude = self.motor.avaliar(fraude)
        self.assertEqual(dec_legit.acao, AcaoML.APROVAR)
        self.assertEqual(dec_legit.decisao, 0)
        self.assertEqual(dec_fraude.decisao, 1)
        self.assertIn(dec_fraude.acao, (AcaoML.ALERTAR, AcaoML.BLOQUEAR))

        todos = self.motor.avaliar_todos(fraude)
        self.assertEqual(set(todos.keys()), {"xgboost", "random_forest"})
        self.assertAlmostEqual(
            todos["xgboost"].probabilidade, dec_fraude.probabilidade, places=6
        )

        fatia_df = self.X.iloc[[0, 1, -2, -1]]
        fatia_dicts = fatia_df.to_dict(orient="records")
        lote_df = self.motor.avaliar_lote(fatia_df)
        lote_dicts = self.motor.avaliar_lote(fatia_dicts)
        self.assertEqual(len(lote_df), 4)
        for a, b in zip(lote_df, lote_dicts):
            self.assertAlmostEqual(a.probabilidade, b.probabilidade, places=6)
            self.assertEqual(a.acao, b.acao)

        lote_todos = self.motor.avaliar_lote_todos(fatia_df)
        self.assertEqual(set(lote_todos.keys()), {"xgboost", "random_forest"})
        self.assertEqual(len(lote_todos["xgboost"]), 4)
        self.assertEqual(len(lote_todos["random_forest"]), 4)

    def test_tres_estados_operacionais_exatos(self) -> None:
        prep = PreprocessadorML().ajustar(self.X)
        meta = MetadadosModeloML(
            nome="xgboost",
            algoritmo="Teste",
            treinado_em="2026-12-23T00:00:00+00:00",
            total_treino=100,
            fraudes_treino=10,
            total_validacao=20,
            fraudes_validacao=2,
            estrategia_desbalanceamento="pesos_classe",
            criterio_calibracao="recall_minimo",
            limiar_alerta=0.40,
            limiar_bloqueio=0.85,
            hiperparametros={},
            metricas_validacao={},
            metricas_bloqueio_validacao={},
            importancias_top=(),
        )
        motor_fixo = MotorML(
            preprocessador=prep,
            modelos={"xgboost": _EstimadorFixo([0.20, 0.55, 0.90])},
            metadados={"xgboost": meta},
        )
        decisoes = motor_fixo.avaliar_lote(self.X.iloc[:3])
        self.assertEqual([d.acao for d in decisoes], [
            AcaoML.APROVAR,
            AcaoML.ALERTAR,
            AcaoML.BLOQUEAR,
        ])
        self.assertEqual([d.decisao for d in decisoes], [0, 1, 1])

    def test_persistencia_salvar_e_carregar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "artefactos_ml"
            self.motor.salvar(destino)
            recarregado = MotorML.de_diretorio(destino)

            self.assertEqual(
                self.motor.descrever_modelos(),
                recarregado.descrever_modelos(),
            )
            amostra = self.X.iloc[[0, -1]]
            orig = self.motor.avaliar_lote_todos(amostra)
            rec = recarregado.avaliar_lote_todos(amostra)
            for nome in ("xgboost", "random_forest"):
                for a, b in zip(orig[nome], rec[nome]):
                    self.assertAlmostEqual(a.probabilidade, b.probabilidade, places=6)
                    self.assertEqual(a.acao, b.acao)

    def test_estrategia_smote_opcional(self) -> None:
        treinador_smote = TreinadorML(
            estrategia_desbalanceamento="smote",
            n_estimadores_xgb=15,
            n_estimadores_rf=15,
        )
        X_desb, y_desb = gerar_dados_sinteticos(total_legit=300, total_fraude=12)
        motor = MotorML.treinar_e_criar(X_desb, y_desb, treinador=treinador_smote)
        desc = motor.descrever_modelos()
        self.assertEqual(
            desc["modelos"]["xgboost"]["estrategia_desbalanceamento"], "smote"
        )

    def test_criterio_f1_maximo_opcional(self) -> None:
        treinador_f1 = TreinadorML(
            criterio_calibracao="f1_maximo",
            n_estimadores_xgb=15,
            n_estimadores_rf=15,
        )
        motor = MotorML.treinar_e_criar(self.X, self.y, treinador=treinador_f1)
        desc = motor.descrever_modelos()
        for nome in ("xgboost", "random_forest"):
            meta = desc["modelos"][nome]
            self.assertEqual(meta["criterio_calibracao"], "f1_maximo")
            self.assertGreater(meta["limiar_bloqueio"], meta["limiar_alerta"])
            self.assertLess(meta["limiar_bloqueio"], 1.0)

    def test_validacoes_de_erro(self) -> None:
        with self.assertRaises(ValueError):
            TreinadorML(estrategia_desbalanceamento="invalida")

        with self.assertRaises(ValueError):
            TreinadorML(criterio_calibracao="invalido")

        with self.assertRaises(ValueError):
            TreinadorML().treinar(self.X, [0] * len(self.X))

        with self.assertRaises(ValueError):
            TreinadorML().treinar(self.X, [0] * 10)

        with self.assertRaises(ValueError):
            self.motor.avaliar(self.X.iloc[0].to_dict(), modelo="inexistente")


if __name__ == "__main__":
    unittest.main()
