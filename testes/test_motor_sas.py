from pathlib import Path
import tempfile
import unittest

from motor_sas import (
    AcaoOperacional,
    CalibradorSAS,
    MotorSAS,
    PerfilSensor,
    PoliticaSAS,
)


def criar_politica_base() -> PoliticaSAS:
    sensores_neg = ["V17", "V14", "V12", "V10", "V16", "V3", "V7"]
    sensores_pos = ["V11", "V4"]
    monitorados = sensores_neg + sensores_pos
    perfis = {}
    for nome in sensores_neg:
        perfis[nome] = PerfilSensor(
            nome=nome, media=0.0, desvio_padrao=1.0, direcao_risco=-1, separacao=5.0
        )
    for nome in sensores_pos:
        perfis[nome] = PerfilSensor(
            nome=nome, media=0.0, desvio_padrao=1.0, direcao_risco=1, separacao=4.0
        )
    return PoliticaSAS(
        versao="1.0",
        calibrada_em="2026-12-20T00:00:00+00:00",
        total_treino=1000,
        fraudes_treino=10,
        limiar_montante_alto=1000.0,
        limiar_montante_combinado=80.0,
        limiar_micro_transacao=1.0,
        sensores_criticos=monitorados[:6],
        sensores_monitorados=monitorados,
        perfis_sensores=perfis,
    )


def criar_transacao_normal(**ajustes: float) -> dict[str, float]:
    base = {f"V{i}": 0.0 for i in range(1, 29)}
    base["Amount"] = 25.0
    base["Time"] = 1200.0
    base.update(ajustes)
    return base


class TesteCalibradorSAS(unittest.TestCase):
    def _gerar_treino_sintetico(self) -> tuple[dict[str, list[float]], list[int]]:
        total_legit = 100
        total_fraude = 10
        rotulos = [0] * total_legit + [1] * total_fraude
        dados = {"Amount": [float(i) for i in range(1, total_legit + 1)] + [50.0] * total_fraude}

        for i in range(1, 29):
            nome = f"V{i}"
            serie = [(-1.0 if idx % 2 == 0 else 1.0) for idx in range(total_legit)]
            if i <= 7:
                # Fortes na direcao negativa
                serie += [-(10.0 - i * 0.5)] * total_fraude
            elif i in (8, 9):
                # Fortes na direcao positiva
                serie += [6.0 - (i - 8) * 0.5] * total_fraude
            else:
                serie += [0.1] * total_fraude
            dados[nome] = serie
        return dados, rotulos

    def test_calibra_limiares_ranking_e_direcoes(self) -> None:
        dados, rotulos = self._gerar_treino_sintetico()
        eventos = []
        politica = CalibradorSAS().calibrar(
            dados, rotulos, ao_progredir=lambda pct, msg: eventos.append((pct, msg))
        )

        self.assertEqual(politica.total_treino, 110)
        self.assertEqual(politica.fraudes_treino, 10)
        self.assertEqual(len(politica.sensores_criticos), 6)
        self.assertEqual(len(politica.sensores_monitorados), 9)
        self.assertEqual(politica.sensores_criticos[0], "V1")
        self.assertEqual(politica.perfil("V1").direcao_risco, -1)
        self.assertEqual(politica.perfil("V8").direcao_risco, 1)
        self.assertGreater(politica.limiar_montante_alto, politica.limiar_montante_combinado)
        self.assertEqual(eventos[-1][0], 100)

    def test_rejeita_dados_invalidos(self) -> None:
        dados, rotulos = self._gerar_treino_sintetico()
        calibrador = CalibradorSAS()

        sem_amount = dict(dados)
        del sem_amount["Amount"]
        with self.assertRaises(ValueError):
            calibrador.calibrar(sem_amount, rotulos)

        with self.assertRaises(ValueError):
            calibrador.calibrar(dados, [])

        with self.assertRaises(ValueError):
            calibrador.calibrar(dados, [0] * len(rotulos))

        dados_desalinhados = dict(dados)
        dados_desalinhados["V1"] = dados["V1"][:-1]
        with self.assertRaises(ValueError):
            calibrador.calibrar(dados_desalinhados, rotulos)


class TesteMotorSAS(unittest.TestCase):
    def setUp(self) -> None:
        self.politica = criar_politica_base()
        self.motor = MotorSAS(self.politica)

    def test_transacao_normal_aprovada_e_ignora_coluna_class(self) -> None:
        tx = criar_transacao_normal(Class=1)
        decisao = self.motor.avaliar(tx)

        self.assertEqual(decisao.decisao, 0)
        self.assertEqual(decisao.acao, AcaoOperacional.APROVAR)
        self.assertIsNone(decisao.regra_principal)
        self.assertEqual(decisao.regras_disparadas, ())
        self.assertEqual(decisao.total_regras, 0)

    def test_r01_montante_muito_alto(self) -> None:
        decisao = self.motor.avaliar(criar_transacao_normal(Amount=1500.0))

        self.assertEqual(decisao.decisao, 1)
        self.assertEqual(decisao.acao, AcaoOperacional.ALERTAR)
        self.assertEqual(decisao.regra_principal, "SAS_R01")
        self.assertEqual(decisao.regras_disparadas, ("SAS_R01",))

    def test_r02_sensor_critico_e_direcao_oposta(self) -> None:
        alerta = self.motor.avaliar(criar_transacao_normal(V14=-4.5))
        self.assertEqual(alerta.acao, AcaoOperacional.BLOQUEAR)
        self.assertEqual(alerta.regra_principal, "SAS_R02")

        oposto = self.motor.avaliar(criar_transacao_normal(V14=10.0))
        self.assertEqual(oposto.decisao, 0)
        self.assertEqual(oposto.acao, AcaoOperacional.APROVAR)

    def test_r03_alto_risco_combinado(self) -> None:
        decisao = self.motor.avaliar(criar_transacao_normal(Amount=120.0, V14=-2.2, V11=2.2))

        self.assertEqual(decisao.decisao, 1)
        self.assertEqual(decisao.acao, AcaoOperacional.BLOQUEAR)
        self.assertEqual(decisao.regras_disparadas, ("SAS_R03",))

    def test_r04_acumulo_multiplos_sensores(self) -> None:
        decisao = self.motor.avaliar(
            criar_transacao_normal(Amount=20.0, V17=-2.8, V14=-2.8, V4=2.8)
        )

        self.assertEqual(decisao.decisao, 1)
        self.assertEqual(decisao.acao, AcaoOperacional.BLOQUEAR)
        self.assertEqual(decisao.regras_disparadas, ("SAS_R04",))

    def test_r05_suspeita_teste_cartao(self) -> None:
        decisao = self.motor.avaliar(
            criar_transacao_normal(Amount=0.50, V12=-2.2, V4=2.2)
        )

        self.assertEqual(decisao.decisao, 1)
        self.assertEqual(decisao.acao, AcaoOperacional.ALERTAR)
        self.assertEqual(decisao.regra_principal, "SAS_R05")

        micro_limpa = self.motor.avaliar(criar_transacao_normal(Amount=0.50))
        self.assertEqual(micro_limpa.decisao, 0)

    def test_prioridade_e_escalacao_com_multiplas_regras(self) -> None:
        tx = criar_transacao_normal(Amount=1500.0, V17=-4.5, V14=-3.0, V12=-3.0)
        decisao = self.motor.avaliar(tx)

        self.assertEqual(decisao.acao, AcaoOperacional.BLOQUEAR)
        self.assertEqual(decisao.regra_principal, "SAS_R02")
        self.assertEqual(
            decisao.regras_disparadas,
            ("SAS_R02", "SAS_R04", "SAS_R03", "SAS_R01"),
        )
        dados = decisao.para_dicionario()
        self.assertEqual(dados["acao"], "BLOCK")
        self.assertEqual(dados["total_regras"], 4)

    def test_erro_quando_falta_campo_obrigatorio(self) -> None:
        tx = criar_transacao_normal()
        del tx["V14"]
        with self.assertRaises(ValueError):
            self.motor.avaliar(tx)

    def test_persistencia_json_e_listagem_de_politicas(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "politica_sas.json"
            self.motor.salvar_politica(caminho)
            recarregado = MotorSAS.de_arquivo(caminho)

            self.assertEqual(
                self.motor.listar_politicas(),
                recarregado.listar_politicas(),
            )
            tx = criar_transacao_normal(Amount=150.0, V14=-4.2, V4=2.6, V11=2.6)
            self.assertEqual(
                self.motor.avaliar(tx).regras_disparadas,
                recarregado.avaliar(tx).regras_disparadas,
            )

    def test_avaliacao_em_lote(self) -> None:
        lote = [
            criar_transacao_normal(),
            criar_transacao_normal(Amount=1500.0),
            criar_transacao_normal(V17=-5.0),
        ]
        decisoes = self.motor.avaliar_lote(lote)
        self.assertEqual([d.acao for d in decisoes], [
            AcaoOperacional.APROVAR,
            AcaoOperacional.ALERTAR,
            AcaoOperacional.BLOQUEAR,
        ])


if __name__ == "__main__":
    unittest.main()
