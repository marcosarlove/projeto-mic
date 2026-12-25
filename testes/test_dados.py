import gzip
from pathlib import Path
import tempfile
import unittest

from dados import (
    AcumuladorMetricas,
    CalculadorMetricas,
    CarregadorDados,
    RepositorioSQLite,
    ResumoEstratificacao,
)


def gerar_conteudo_arff(
    total_legit: int = 80,
    total_fraude: int = 20,
    coluna_faltante: str | None = None,
    inserir_nulo: bool = False,
    inserir_inf: bool = False,
    classe_invalida: bool = False,
) -> str:
    colunas = ["Time"] + [f"V{i}" for i in range(1, 29)] + ["Amount", "Class"]
    linhas = ["@relation teste"]
    for col in colunas:
        if col == coluna_faltante:
            continue
        if col == "Class":
            linhas.append("@attribute Class {'0','1'}")
        else:
            linhas.append(f"@attribute {col} numeric")
    linhas.append("@data")

    total = total_legit + total_fraude
    for idx in range(total):
        y = "0" if idx < total_legit else "1"
        if classe_invalida and idx == 0:
            y = "2"
        vals = [f"{idx * 10.0:.2f}"]
        for v_idx in range(1, 29):
            v = 0.1 * v_idx if idx < total_legit else -2.5 - 0.1 * v_idx
            if inserir_nulo and idx == 1 and v_idx == 1:
                vals.append("?")
            elif inserir_inf and idx == 2 and v_idx == 1:
                vals.append("inf")
            else:
                vals.append(f"{v:.4f}")
        montante = f"{25.0 + idx:.2f}"
        campos = []
        pos_val = 0
        for col in colunas:
            if col == coluna_faltante:
                if col != "Class":
                    pos_val += 1
                continue
            if col == "Class":
                campos.append(f"'{y}'")
            elif col == "Amount":
                campos.append(montante)
            else:
                campos.append(vals[pos_val])
                pos_val += 1
        linhas.append(",".join(campos))
    return "\n".join(linhas) + "\n"


class TesteCarregadorDados(unittest.TestCase):
    def test_carrega_arff_e_estratifica_reprodutivelmente(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            arff = Path(tmp) / "base.arff"
            arff.write_text(gerar_conteudo_arff(80, 20), encoding="utf-8")

            eventos = []
            carregador = CarregadorDados(arff, proporcao_teste=0.20, semente_aleatoria=42)
            div1 = carregador.carregar_e_estratificar(
                ao_progredir=lambda pct, msg: eventos.append((pct, msg))
            )
            div2 = carregador.carregar_e_estratificar()

            self.assertEqual(div1.resumo_base.total_registros, 100)
            self.assertEqual(div1.resumo_base.total_fraudes, 20)
            self.assertEqual(div1.resumo_base.total_nulos, 0)
            self.assertEqual(div1.resumo_estratificacao.treino_total, 80)
            self.assertEqual(div1.resumo_estratificacao.treino_fraudes, 16)
            self.assertEqual(div1.resumo_estratificacao.teste_total, 20)
            self.assertEqual(div1.resumo_estratificacao.teste_fraudes, 4)
            self.assertEqual(list(div1.X_teste.index), list(range(20)))
            self.assertEqual(list(div1.y_teste.index), list(range(20)))
            self.assertTrue(div1.X_teste.equals(div2.X_teste))
            self.assertEqual(eventos[-1][0], 100)

            resumo_path = Path(tmp) / "resumo_estratificacao.json"
            div1.resumo_estratificacao.salvar(resumo_path)
            carregado = ResumoEstratificacao.carregar(resumo_path)
            self.assertEqual(carregado, div1.resumo_estratificacao)

    def test_fallback_para_arff_gz(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            arff_ausente = Path(tmp) / "nao_existe.arff"
            arff_gz = Path(tmp) / "base.arff.gz"
            with gzip.open(arff_gz, "wt", encoding="utf-8") as arq:
                arq.write(gerar_conteudo_arff(40, 10))

            div = CarregadorDados(arff_ausente, caminho_arff_gz=arff_gz).carregar_e_estratificar()
            self.assertEqual(div.resumo_base.total_registros, 50)
            self.assertEqual(div.resumo_estratificacao.teste_fraudes, 2)

    def test_validacoes_de_integridade(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            casos = [
                ("faltante", gerar_conteudo_arff(coluna_faltante="V14")),
                ("nulo", gerar_conteudo_arff(inserir_nulo=True)),
                ("infinito", gerar_conteudo_arff(inserir_inf=True)),
                ("classe_invalida", gerar_conteudo_arff(classe_invalida=True)),
                ("classe_unica", gerar_conteudo_arff(total_legit=50, total_fraude=0)),
            ]
            for nome, conteudo in casos:
                with self.subTest(caso=nome):
                    caminho = Path(tmp) / f"{nome}.arff"
                    caminho.write_text(conteudo, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        CarregadorDados(caminho).carregar_e_estratificar()


class TesteMetricas(unittest.TestCase):
    def test_calculo_completo(self) -> None:
        y_real = [0, 0, 0, 1, 1]
        y_pred = [0, 1, 0, 1, 0]

        m = CalculadorMetricas.calcular(y_real, y_pred)
        self.assertEqual((m.tp, m.fp, m.tn, m.fn), (1, 1, 2, 1))
        self.assertAlmostEqual(m.fpr, 1 / 3)
        self.assertAlmostEqual(m.precisao, 0.5)
        self.assertAlmostEqual(m.recall, 0.5)
        self.assertEqual(
            set(m.para_dicionario().keys()),
            {"matriz_confusao", "total", "fpr", "precisao", "recall"},
        )

    def test_acumulador_incremental(self) -> None:
        acum = AcumuladorMetricas()
        acum.atualizar([0, 0, 1], [0, 1, 1])
        acum.atualizar([0, 1], [0, 0])

        direto = CalculadorMetricas.calcular([0, 0, 1, 0, 1], [0, 1, 1, 0, 0])
        self.assertEqual(acum.atual(), direto)

        acum.reiniciar()
        zerado = acum.atual()
        self.assertEqual((zerado.total, zerado.fpr, zerado.precisao, zerado.recall), (0, 0.0, 0.0, 0.0))


class TesteRepositorioSQLite(unittest.TestCase):
    def test_fluxo_completo_de_auditoria(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = RepositorioSQLite(Path(tmp) / "auditoria.db")
            exec_id = repo.criar_execucao("simulacao_teste")

            lote = [
                {
                    "indice_teste": 0,
                    "tempo_transacao": 10.0,
                    "montante": 25.0,
                    "classe_real": 0,
                    "sas_decisao": 0,
                    "sas_acao": "APPROVE",
                    "sas_regra_principal": None,
                    "sas_regras_disparadas": [],
                    "sas_detalhes": [],
                    "sas_latencia_ms": 0.01,
                    "ml_modelo": "xgboost",
                    "ml_decisao": 0,
                    "ml_probabilidade": 0.02,
                    "ml_latencia_ms": 0.05,
                },
                {
                    "indice_teste": 1,
                    "tempo_transacao": 20.0,
                    "montante": 1500.0,
                    "classe_real": 0,
                    "sas_decisao": 1,
                    "sas_acao": "ALERT",
                    "sas_regra_principal": "SAS_R01",
                    "sas_regras_disparadas": ["SAS_R01"],
                    "sas_detalhes": [
                        {"codigo": "SAS_R01", "acao": "ALERT", "motivo": "Acima P99"}
                    ],
                    "sas_latencia_ms": 0.02,
                    "ml_modelo": "xgboost",
                    "ml_decisao": 0,
                    "ml_probabilidade": 0.12,
                    "ml_latencia_ms": 0.06,
                },
                {
                    "indice_teste": 2,
                    "tempo_transacao": 30.0,
                    "montante": 50.0,
                    "classe_real": 1,
                    "sas_decisao": 1,
                    "sas_acao": "BLOCK",
                    "sas_regra_principal": "SAS_R02",
                    "sas_regras_disparadas": ["SAS_R02", "SAS_R04"],
                    "sas_detalhes": [
                        {"codigo": "SAS_R02", "acao": "BLOCK", "motivo": "V14 critico"},
                        {"codigo": "SAS_R04", "acao": "BLOCK", "motivo": "3 sensores"},
                    ],
                    "sas_latencia_ms": 0.03,
                    "ml_modelo": "xgboost",
                    "ml_decisao": 1,
                    "ml_probabilidade": 0.96,
                    "ml_latencia_ms": 0.06,
                },
            ]
            inseridas = repo.registrar_lote_avaliacoes(exec_id, lote)
            self.assertEqual(inseridas, 3)

            metricas_sas = CalculadorMetricas.calcular([0, 0, 1], [0, 1, 1])
            repo.registrar_metricas(exec_id, "motor_sas", metricas_sas, latencia_media_ms=0.02)
            repo.finalizar_execucao(exec_id, total_processadas=3, resumo={"origem": "teste"})

            execucoes = repo.listar_execucoes()
            self.assertEqual(len(execucoes), 1)
            self.assertEqual(execucoes[0]["status"], "concluida")
            self.assertEqual(execucoes[0]["total_processadas"], 3)

            todas = repo.consultar_avaliacoes(exec_id, pagina=1, tamanho_pagina=10)
            self.assertEqual(todas["total"], 3)
            self.assertEqual(todas["itens"][2]["sas_regras_disparadas"], ["SAS_R02", "SAS_R04"])

            alertas = repo.consultar_avaliacoes(exec_id, apenas_alertas=True)
            self.assertEqual(alertas["total"], 2)

            por_regra = repo.resumo_disparos_por_regra(exec_id)
            mapa = {item["codigo_regra"]: item for item in por_regra}
            self.assertEqual(mapa["SAS_R01"]["falsos_positivos"], 1)
            self.assertEqual(mapa["SAS_R02"]["verdadeiros_positivos"], 1)
            self.assertEqual(mapa["SAS_R04"]["precisao"], 1.0)

            metricas_salvas = repo.obter_metricas_execucao(exec_id)
            self.assertEqual(len(metricas_salvas), 1)
            self.assertEqual(metricas_salvas[0]["motor"], "motor_sas")
            self.assertNotIn("f1_score", metricas_salvas[0])
            self.assertNotIn("roc_auc", metricas_salvas[0])

    def test_migracao_esquema_legado_metricas_motores(self) -> None:
        import sqlite3

        with tempfile.TemporaryDirectory() as tmp:
            caminho_db = Path(tmp) / "auditoria_legada.db"
            conn = sqlite3.connect(caminho_db)
            conn.executescript(
                """
                CREATE TABLE execucoes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    iniciada_em TEXT NOT NULL,
                    finalizada_em TEXT,
                    tipo TEXT NOT NULL,
                    total_processadas INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    resumo_json TEXT
                );
                CREATE TABLE metricas_motores (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    execucao_id INTEGER NOT NULL,
                    motor TEXT NOT NULL,
                    tp INTEGER NOT NULL,
                    fp INTEGER NOT NULL,
                    tn INTEGER NOT NULL,
                    fn INTEGER NOT NULL,
                    fpr REAL NOT NULL,
                    precisao REAL NOT NULL,
                    recall REAL NOT NULL,
                    f1_score REAL NOT NULL,
                    acuracia REAL NOT NULL,
                    roc_auc REAL,
                    pr_auc REAL,
                    latencia_media_ms REAL NOT NULL DEFAULT 0.0,
                    registrada_em TEXT NOT NULL
                );
                INSERT INTO execucoes (id, iniciada_em, tipo, total_processadas, status)
                VALUES (1, '2026-12-23T00:00:00+00:00', 'simulacao_teste', 10, 'concluida');
                INSERT INTO metricas_motores VALUES
                    (1, 1, 'motor_sas', 8, 2, 80, 2, 0.024, 0.8, 0.8, 0.8, 0.96, NULL, NULL, 0.02, '2026-12-23T00:00:01+00:00'),
                    (2, 1, 'xgboost', 8, 1, 81, 2, 0.012, 0.89, 0.8, 0.84, 0.97, 0.98, 0.88, 0.05, '2026-12-23T00:00:01+00:00'),
                    (3, 1, 'random_forest', 8, 1, 81, 2, 0.012, 0.89, 0.8, 0.84, 0.97, 0.96, 0.84, 0.25, '2026-12-23T00:00:01+00:00');
                """
            )
            conn.commit()
            conn.close()

            repo = RepositorioSQLite(caminho_db)
            salvas = repo.obter_metricas_execucao(1)
            self.assertEqual([m["motor"] for m in salvas], ["motor_sas", "xgboost"])
            for m in salvas:
                self.assertNotIn("f1_score", m)
                self.assertNotIn("roc_auc", m)
                self.assertNotIn("pr_auc", m)

            novo_id = repo.criar_execucao("simulacao_teste")
            repo.registrar_metricas(
                novo_id,
                "xgboost",
                CalculadorMetricas.calcular([0, 1], [0, 1]),
                latencia_media_ms=0.04,
            )
            self.assertEqual(len(repo.obter_metricas_execucao(novo_id)), 1)


if __name__ == "__main__":
    unittest.main()
