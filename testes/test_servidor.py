import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from websockets.asyncio.client import connect

from configuracao import ConfiguracaoProjeto
from main import AplicacaoBackend
from motor_ml import TreinadorML
from servidor import (
    ComandoWS,
    ConstrutorEventos,
    ControladorSimulacao,
    CoordenadorMotores,
    MensagemEntrada,
    ServidorWebSocket,
)


def gerar_arff_sintetico(
    destino: Path, total_legit: int = 200, total_fraude: int = 30
) -> None:
    rng = np.random.default_rng(42)
    colunas = ["Time"] + [f"V{i}" for i in range(1, 29)] + ["Amount", "Class"]
    linhas = ["@relation teste_servidor"]
    for col in colunas:
        if col == "Class":
            linhas.append("@attribute Class {'0','1'}")
        else:
            linhas.append(f"@attribute {col} numeric")
    linhas.append("@data")

    for i in range(total_legit + total_fraude):
        fraude = i >= total_legit
        tempo = float(i * 15)
        sensores = rng.normal(0.0, 1.0, size=28)
        if fraude:
            sensores[13] = float(rng.normal(-6.5, 0.5))
            sensores[16] = float(rng.normal(-6.0, 0.5))
            sensores[10] = float(rng.normal(4.8, 0.5))
            montante = float(rng.uniform(0.2, 1200.0))
            classe = "'1'"
        else:
            montante = float(rng.uniform(5.0, 150.0))
            classe = "'0'"
        valores = [f"{tempo:.2f}"] + [f"{v:.4f}" for v in sensores] + [f"{montante:.2f}", classe]
        linhas.append(",".join(valores))

    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")


class TesteProtocolo(unittest.TestCase):
    def test_parsing_valido_e_erros(self) -> None:
        msg = MensagemEntrada.de_json(
            json.dumps(
                {
                    "acao": "obter_estado",
                    "dados": {"detalhe": True},
                    "requisicao_id": "req-1",
                }
            )
        )
        self.assertEqual(msg.acao, ComandoWS.OBTER_ESTADO)
        self.assertEqual(msg.dados, {"detalhe": True})
        self.assertEqual(msg.requisicao_id, "req-1")

        with self.assertRaises(ValueError):
            MensagemEntrada.de_json("{json_invalido")

        with self.assertRaises(ValueError):
            MensagemEntrada.de_json(json.dumps(["lista"]))

        with self.assertRaises(ValueError):
            MensagemEntrada.de_json(json.dumps({"acao": "inexistente"}))

        evento = json.loads(
            ConstrutorEventos.erro("Falha teste", acao="obter_estado", requisicao_id="r2")
        )
        self.assertEqual(evento["evento"], "erro")
        self.assertEqual(evento["requisicao_id"], "r2")
        self.assertEqual(evento["dados"]["mensagem"], "Falha teste")


class TesteServidorWebSocketPontaAPonta(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)
        self.config = ConfiguracaoProjeto(
            raiz_projeto=self.raiz, host_ws="127.0.0.1", porta_ws=0
        )
        gerar_arff_sintetico(self.config.caminho_arff)

        self._fabrica_ml = lambda **kwargs: TreinadorML(
            n_estimadores_xgb=15,
            n_estimadores_rf=15,
            **kwargs,
        )
        self.coordenador = CoordenadorMotores(
            self.config, fabrica_treinador_ml=self._fabrica_ml
        )
        self.simulador = ControladorSimulacao(self.coordenador)
        self.servidor = ServidorWebSocket(
            self.coordenador, self.simulador, host="127.0.0.1", porta=0
        )
        self.porta = await self.servidor.iniciar()
        self.url = f"ws://127.0.0.1:{self.porta}"

    async def asyncTearDown(self) -> None:
        await self.servidor.encerrar()
        self._tmp.cleanup()

    async def _aguardar_evento(self, ws, nome_evento: str) -> list[dict]:
        recebidos = []
        while True:
            bruto = await asyncio.wait_for(ws.recv(), timeout=20)
            msg = json.loads(bruto)
            recebidos.append(msg)
            if msg["evento"] == nome_evento:
                return recebidos

    async def test_fluxo_completo_treino_cache_avaliacao_simulacao_e_auditoria(
        self,
    ) -> None:
        async with connect(self.url) as ws:
            inicial = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
            self.assertEqual(inicial["evento"], "estado_inicial")
            self.assertEqual(inicial["dados"]["status"], "aguardando_treino")

            # Mensagem invalida deve devolver erro sem derrubar a conexao.
            await ws.send("{invalido")
            erro_json = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
            self.assertEqual(erro_json["evento"], "erro")

            await ws.send(json.dumps({"acao": "comando_falso"}))
            erro_cmd = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
            self.assertEqual(erro_cmd["evento"], "erro")

            # Treino completo em background com progresso ate 100%.
            await ws.send(
                json.dumps({"acao": "treinar_motores", "requisicao_id": "t1"})
            )
            eventos_treino = await self._aguardar_evento(ws, "treino_concluido")
            nomes_ev = [e["evento"] for e in eventos_treino]
            self.assertIn("treino_iniciado", nomes_ev)
            self.assertIn("progresso_treino", nomes_ev)
            progressos = [
                e["dados"]["percentual"]
                for e in eventos_treino
                if e["evento"] == "progresso_treino"
            ]
            self.assertEqual(progressos[-1], 100)

            concluido = eventos_treino[-1]["dados"]
            self.assertEqual(len(concluido["politicas_sas"]["regras"]), 5)
            self.assertEqual(
                set(concluido["modelos_ml"]["modelos"].keys()),
                {"xgboost", "random_forest"},
            )
            self.assertEqual(concluido["resumo_estratificacao"]["teste"]["total"], 46)

            # Nova instancia sobre o mesmo diretorio temporario deve carregar cache.
            coord_cache = CoordenadorMotores(self.config)
            self.assertTrue(coord_cache.pronto)
            self.assertEqual(coord_cache.obter_estado()["status"], "pronto")

            # Sorteio de transacao de teste sem expor Class dentro de transacao.
            await ws.send(
                json.dumps(
                    {
                        "acao": "sortear_transacao_teste",
                        "dados": {"tipo": "fraude", "revelar_classe": True},
                        "requisicao_id": "s1",
                    }
                )
            )
            sorteada = (await self._aguardar_evento(ws, "transacao_sorteada"))[-1]
            self.assertEqual(sorteada["requisicao_id"], "s1")
            self.assertNotIn("Class", sorteada["dados"]["transacao"])
            self.assertEqual(len(sorteada["dados"]["transacao"]), 30)
            self.assertEqual(sorteada["dados"]["classe_real"], 1)

            tx = sorteada["dados"]["transacao"]
            await ws.send(
                json.dumps(
                    {
                        "acao": "avaliar_transacao",
                        "dados": {"transacao": tx, "registrar_auditoria": True},
                        "requisicao_id": "a1",
                    }
                )
            )
            res_tx = (await self._aguardar_evento(ws, "resultado_transacao"))[-1]["dados"]
            self.assertIsNotNone(res_tx["execucao_id"])
            for sistema in ("motor_sas", "xgboost", "random_forest"):
                self.assertIn(res_tx[sistema]["acao"], ("APPROVE", "ALERT", "BLOCK"))

            await ws.send(
                json.dumps(
                    {
                        "acao": "avaliar_lote",
                        "dados": {"transacoes": [tx, tx], "registrar_auditoria": True},
                        "requisicao_id": "l1",
                    }
                )
            )
            res_lote = (await self._aguardar_evento(ws, "resultado_lote"))[-1]["dados"]
            self.assertEqual(res_lote["total"], 2)
            self.assertEqual(len(res_lote["itens"]), 2)
            self.assertIsNotNone(res_lote["execucao_id"])

            # Simulacao completa com pausa, avanco manual e retomada ate o fim (46 tx).
            await ws.send(
                json.dumps(
                    {
                        "acao": "iniciar_simulacao",
                        "dados": {"tamanho_lote": 15, "intervalo_ms": 50},
                    }
                )
            )
            ev_sim = await self._aguardar_evento(ws, "lote_simulacao")
            primeiro_lote = ev_sim[-1]["dados"]
            self.assertEqual(primeiro_lote["processadas"], 15)
            exec_sim_id = primeiro_lote["execucao_id"]

            await ws.send(json.dumps({"acao": "pausar_simulacao"}))
            ev_pausa = await self._aguardar_evento(ws, "estado_simulacao")
            self.assertEqual(ev_pausa[-1]["dados"]["status"], "pausada")

            await ws.send(json.dumps({"acao": "avancar_lote"}))
            ev_av = await self._aguardar_evento(ws, "lote_simulacao")
            self.assertGreaterEqual(ev_av[-1]["dados"]["processadas"], 30)

            await ws.send(json.dumps({"acao": "retomar_simulacao"}))
            ev_fim = await self._aguardar_evento(ws, "simulacao_concluida")
            final = ev_fim[-1]["dados"]
            self.assertEqual(final["total_processadas"], 46)
            self.assertEqual(
                set(final["metricas"].keys()),
                {"motor_sas", "xgboost", "random_forest"},
            )
            self.assertIsNotNone(final["metricas"]["xgboost"]["roc_auc"])
            self.assertIsNotNone(final["metricas"]["random_forest"]["pr_auc"])

            # Auditoria paginada e metricas dos 3 sistemas gravadas no SQLite.
            await ws.send(
                json.dumps(
                    {
                        "acao": "obter_auditoria",
                        "dados": {
                            "execucao_id": exec_sim_id,
                            "pagina": 1,
                            "tamanho_pagina": 20,
                        },
                        "requisicao_id": "aud1",
                    }
                )
            )
            aud = (await self._aguardar_evento(ws, "auditoria_dados"))[-1]["dados"]
            self.assertEqual(aud["execucao_id"], exec_sim_id)
            self.assertEqual(aud["avaliacoes"]["total"], 46)
            self.assertEqual(len(aud["avaliacoes"]["itens"]), 20)
            motores_gravados = {m["motor"] for m in aud["metricas_motores"]}
            self.assertEqual(
                motores_gravados, {"motor_sas", "xgboost", "random_forest"}
            )


class TesteAplicacaoBackendCLI(unittest.TestCase):
    def test_parser_com_frontend_e_opcoes(self) -> None:
        parser = AplicacaoBackend.construir_parser()
        padrao = parser.parse_args([])
        self.assertFalse(padrao.com_frontend)
        self.assertEqual(padrao.porta_frontend, 8080)
        self.assertIsNone(padrao.python_frontend)

        args = parser.parse_args(
            [
                "--host",
                "0.0.0.0",
                "--porta",
                "9000",
                "--com-frontend",
                "--porta-frontend",
                "8181",
                "--python-frontend",
                "/opt/fe/bin/python",
            ]
        )
        self.assertTrue(args.com_frontend)
        self.assertEqual(args.porta, 9000)
        self.assertEqual(args.porta_frontend, 8181)
        self.assertEqual(args.python_frontend, "/opt/fe/bin/python")

    def test_resolver_python_frontend_e_comando(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            app = AplicacaoBackend(
                host="127.0.0.1",
                porta=8765,
                com_frontend=True,
                porta_frontend=8090,
            )
            self.assertEqual(app.resolver_python_frontend(raiz), sys.executable)

            venv_py = raiz / "frontend" / ".venv" / "bin" / "python"
            venv_py.parent.mkdir(parents=True, exist_ok=True)
            venv_py.write_text("", encoding="utf-8")
            self.assertEqual(app.resolver_python_frontend(raiz), str(venv_py))

            cmd = app.montar_comando_frontend(porta_ws_ativa=18765, raiz_projeto=raiz)
            self.assertEqual(
                cmd,
                [
                    str(venv_py),
                    str(raiz / "frontend" / "servidor_web.py"),
                    "--same-host",
                    "--host",
                    "127.0.0.1",
                    "--porta",
                    "8090",
                    "--ws-porta",
                    "18765",
                ],
            )


if __name__ == "__main__":
    unittest.main()
