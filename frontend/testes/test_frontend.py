from pathlib import Path
import re
import unittest

from frontend import AplicacaoWebFrontend, ConfiguracaoFrontend

RAIZ_FRONTEND = Path(__file__).resolve().parents[1]


class TestConfiguracaoFrontend(unittest.TestCase):
    def test_padrao_sem_flags_usa_localhost(self) -> None:
        cfg = ConfiguracaoFrontend.de_argumentos([])
        self.assertEqual(cfg.modo, "localhost")
        self.assertEqual(cfg.ws_host, "127.0.0.1")
        self.assertEqual(cfg.ws_porta, 8765)
        self.assertEqual(cfg.ws_url, "ws://127.0.0.1:8765")

    def test_flag_localhost_explicita(self) -> None:
        cfg = ConfiguracaoFrontend.de_argumentos(["--localhost"])
        self.assertEqual(cfg.modo, "localhost")
        self.assertEqual(cfg.ws_url, "ws://127.0.0.1:8765")

    def test_flag_remote_usa_ip_publico_padrao(self) -> None:
        cfg = ConfiguracaoFrontend.de_argumentos(["--remote"])
        self.assertEqual(cfg.modo, "remote")
        self.assertEqual(cfg.ws_host, "servidor-remoto.local")
        self.assertEqual(cfg.ws_url, "ws://servidor-remoto.local:8765")

    def test_sobrescrita_host_e_porta_em_remote(self) -> None:
        cfg = ConfiguracaoFrontend.de_argumentos(
            ["--remote", "--ws-host", "10.0.0.9", "--ws-porta", "9001", "--porta", "5050"]
        )
        self.assertEqual(cfg.modo, "remote")
        self.assertEqual(cfg.ws_url, "ws://10.0.0.9:9001")
        self.assertEqual(cfg.http_porta, 5050)

    def test_rejeita_localhost_e_remote_juntos(self) -> None:
        with self.assertRaises(SystemExit):
            ConfiguracaoFrontend.de_argumentos(["--localhost", "--remote"])

    def test_flag_same_host_usa_0000_e_ws_dinamico(self) -> None:
        cfg = ConfiguracaoFrontend.de_argumentos(["--same-host"])
        self.assertEqual(cfg.modo, "same_host")
        self.assertEqual(cfg.http_host, "0.0.0.0")
        self.assertTrue(cfg.ws_dinamico)
        self.assertTrue(cfg.usar_proxy_ws)
        self.assertEqual(cfg.ws_alvo_proxy, "ws://127.0.0.1:8765/")
        self.assertEqual(cfg.ws_url, "")
        self.assertEqual(cfg.ws_porta, 8765)

    def test_same_host_permite_sobrescrever_host_http(self) -> None:
        cfg = ConfiguracaoFrontend.de_argumentos(
            ["--same-host", "--host", "127.0.0.1", "--porta", "9080", "--ws-porta", "9765"]
        )
        self.assertEqual(cfg.modo, "same_host")
        self.assertEqual(cfg.http_host, "127.0.0.1")
        self.assertEqual(cfg.http_porta, 9080)
        self.assertEqual(cfg.ws_porta, 9765)
        self.assertTrue(cfg.ws_dinamico)
        self.assertTrue(cfg.usar_proxy_ws)
        self.assertEqual(cfg.ws_alvo_proxy, "ws://127.0.0.1:9765/")

    def test_rejeita_same_host_e_remote_juntos(self) -> None:
        with self.assertRaises(SystemExit):
            ConfiguracaoFrontend.de_argumentos(["--same-host", "--remote"])


class TestAplicacaoWebFrontend(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg_local = ConfiguracaoFrontend.de_argumentos([])
        self.cliente_local = AplicacaoWebFrontend(self.cfg_local).app.test_client()
        self.cfg_remoto = ConfiguracaoFrontend.de_argumentos(["--remote"])
        self.cliente_remoto = AplicacaoWebFrontend(self.cfg_remoto).app.test_client()

    def test_pagina_inicial_e_ausencia_de_cdn(self) -> None:
        resp = self.cliente_local.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("CONFIG_FRONTEND", html)
        self.assertIn("/static/vendor/echarts.min.js", html)
        self.assertIn("ws://127.0.0.1:8765", html)
        for aba in (
            "aba-visao-geral",
            "aba-simulacao",
            "aba-politicas",
            "aba-teste-manual",
            "aba-auditoria",
        ):
            self.assertIn(aba, html)
        self.assertNotIn("https://", html)
        self.assertNotIn("http://", html)
        self.assertIn("Motor ML (XGBoost)", html)
        for termo in (
            "Random Forest",
            "SMOTE",
            "ROC-AUC",
            "PR-AUC",
            "grafico-importancias",
            "select-estrategia",
            "select-criterio",
        ):
            self.assertNotIn(termo, html)

    def test_api_config_e_saude_localhost_e_remote(self) -> None:
        r_cfg_loc = self.cliente_local.get("/api/config")
        self.assertEqual(r_cfg_loc.status_code, 200)
        self.assertEqual(r_cfg_loc.get_json()["ws_url"], "ws://127.0.0.1:8765")

        r_cfg_rem = self.cliente_remoto.get("/api/config")
        self.assertEqual(r_cfg_rem.status_code, 200)
        self.assertEqual(r_cfg_rem.get_json()["modo"], "remote")
        self.assertEqual(r_cfg_rem.get_json()["ws_url"], "ws://servidor-remoto.local:8765")

        r_saude = self.cliente_remoto.get("/api/saude")
        self.assertEqual(r_saude.status_code, 200)
        self.assertEqual(r_saude.get_json()["status"], "ok")
        self.assertFalse(r_saude.get_json()["ws_dinamico"])

        cfg_same = ConfiguracaoFrontend.de_argumentos(["--same-host"])
        cli_same = AplicacaoWebFrontend(cfg_same).app.test_client()
        r_cfg_same = cli_same.get("/api/config")
        self.assertEqual(r_cfg_same.status_code, 200)
        self.assertEqual(r_cfg_same.get_json()["modo"], "same_host")
        self.assertTrue(r_cfg_same.get_json()["ws_dinamico"])
        self.assertTrue(r_cfg_same.get_json()["usar_proxy_ws"])
        self.assertEqual(r_cfg_same.get_json()["ws_url"], "")
        r_saude_same = cli_same.get("/api/saude")
        self.assertEqual(r_saude_same.status_code, 200)
        self.assertTrue(r_saude_same.get_json()["ws_dinamico"])
        self.assertTrue(r_saude_same.get_json()["usar_proxy_ws"])

    def test_assets_estaticos_locais_servidos_com_200(self) -> None:
        rotas = [
            "/static/vendor/echarts.min.js",
            "/static/css/workspace.css",
            "/static/js/ws_cliente.js",
            "/static/js/graficos.js",
            "/static/js/painel.js",
            "/static/fonts/google-sans-text-400.woff2",
            "/static/fonts/google-sans-text-500.woff2",
            "/static/fonts/google-sans-text-700.woff2",
            "/static/fonts/material-icons.woff2",
        ]
        for rota in rotas:
            with self.subTest(rota=rota):
                resp = self.cliente_local.get(rota)
                self.assertEqual(resp.status_code, 200)
                self.assertGreater(len(resp.get_data()), 100)
                resp.close()

    def test_todos_os_ids_dom_referenciados_existem_no_html(self) -> None:
        html = (RAIZ_FRONTEND / "templates" / "index.html").read_text(encoding="utf-8")
        ids_html = set(re.findall(r'id="([^"]+)"', html))
        for nome_js in ("painel.js", "graficos.js"):
            codigo = (RAIZ_FRONTEND / "static" / "js" / nome_js).read_text(
                encoding="utf-8"
            )
            ids_js = set(re.findall(r'getElementById\("([^"]+)"\)', codigo))
            faltando = sorted(ids_js - ids_html)
            self.assertEqual(
                faltando,
                [],
                f"IDs referenciados em {nome_js} ausentes no index.html: {faltando}",
            )


if __name__ == "__main__":
    unittest.main()
