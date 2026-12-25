from collections.abc import Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from .metricas import ResultadoMetricas


class RepositorioSQLite:
    """Persistencia local em SQLite para execucoes, avaliacoes, disparos e metricas."""

    def __init__(self, caminho_banco: str | Path) -> None:
        self._caminho = Path(caminho_banco)
        self._caminho.parent.mkdir(parents=True, exist_ok=True)
        with self._conectar() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
        self.inicializar_esquema()

    @property
    def caminho(self) -> Path:
        return self._caminho

    @contextmanager
    def _conectar(self):
        conn = sqlite3.connect(self._caminho)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def inicializar_esquema(self) -> None:
        with self._conectar() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS execucoes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    iniciada_em TEXT NOT NULL,
                    finalizada_em TEXT,
                    tipo TEXT NOT NULL,
                    total_processadas INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    resumo_json TEXT
                );

                CREATE TABLE IF NOT EXISTS avaliacoes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    execucao_id INTEGER NOT NULL,
                    indice_teste INTEGER,
                    tempo_transacao REAL,
                    montante REAL NOT NULL,
                    classe_real INTEGER,
                    sas_decisao INTEGER,
                    sas_acao TEXT,
                    sas_regra_principal TEXT,
                    sas_regras_disparadas TEXT,
                    sas_latencia_ms REAL,
                    ml_modelo TEXT,
                    ml_decisao INTEGER,
                    ml_probabilidade REAL,
                    ml_latencia_ms REAL,
                    criada_em TEXT NOT NULL,
                    FOREIGN KEY (execucao_id) REFERENCES execucoes(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS disparos_regras (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    execucao_id INTEGER NOT NULL,
                    avaliacao_id INTEGER NOT NULL,
                    codigo_regra TEXT NOT NULL,
                    acao TEXT NOT NULL,
                    classe_real INTEGER,
                    motivo TEXT,
                    FOREIGN KEY (execucao_id) REFERENCES execucoes(id) ON DELETE CASCADE,
                    FOREIGN KEY (avaliacao_id) REFERENCES avaliacoes(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS metricas_motores (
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
                    latencia_media_ms REAL NOT NULL DEFAULT 0.0,
                    registrada_em TEXT NOT NULL,
                    FOREIGN KEY (execucao_id) REFERENCES execucoes(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_avaliacoes_execucao
                    ON avaliacoes(execucao_id);
                CREATE INDEX IF NOT EXISTS idx_avaliacoes_execucao_acao
                    ON avaliacoes(execucao_id, sas_acao);
                CREATE INDEX IF NOT EXISTS idx_disparos_execucao_regra
                    ON disparos_regras(execucao_id, codigo_regra);
                CREATE INDEX IF NOT EXISTS idx_metricas_execucao
                    ON metricas_motores(execucao_id);
                """
            )
            self._migrar_metricas_se_necessario(conn)

    def _migrar_metricas_se_necessario(self, conn: sqlite3.Connection) -> None:
        colunas = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(metricas_motores)").fetchall()
        }
        legadas = {"f1_score", "acuracia", "roc_auc", "pr_auc"}
        if not (colunas & legadas):
            return

        conn.executescript(
            """
            CREATE TABLE metricas_motores_nova (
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
                latencia_media_ms REAL NOT NULL DEFAULT 0.0,
                registrada_em TEXT NOT NULL,
                FOREIGN KEY (execucao_id) REFERENCES execucoes(id) ON DELETE CASCADE
            );

            INSERT INTO metricas_motores_nova (
                id, execucao_id, motor, tp, fp, tn, fn, fpr, precisao, recall,
                latencia_media_ms, registrada_em
            )
            SELECT
                id, execucao_id, motor, tp, fp, tn, fn, fpr, precisao, recall,
                latencia_media_ms, registrada_em
            FROM metricas_motores
            WHERE motor != 'random_forest';

            DROP TABLE metricas_motores;
            ALTER TABLE metricas_motores_nova RENAME TO metricas_motores;
            CREATE INDEX IF NOT EXISTS idx_metricas_execucao
                ON metricas_motores(execucao_id);
            """
        )

    def criar_execucao(self, tipo: str) -> int:
        agora = datetime.now(timezone.utc).isoformat()
        with self._conectar() as conn:
            cursor = conn.execute(
                """
                INSERT INTO execucoes (iniciada_em, tipo, total_processadas, status)
                VALUES (?, ?, 0, 'em_andamento')
                """,
                (agora, tipo),
            )
            return int(cursor.lastrowid)

    def finalizar_execucao(
        self,
        execucao_id: int,
        total_processadas: int,
        status: str = "concluida",
        resumo: dict | None = None,
    ) -> None:
        agora = datetime.now(timezone.utc).isoformat()
        resumo_json = (
            json.dumps(resumo, ensure_ascii=False) if resumo is not None else None
        )
        with self._conectar() as conn:
            conn.execute(
                """
                UPDATE execucoes
                SET finalizada_em = ?, total_processadas = ?, status = ?, resumo_json = ?
                WHERE id = ?
                """,
                (agora, int(total_processadas), status, resumo_json, int(execucao_id)),
            )

    def registrar_lote_avaliacoes(
        self, execucao_id: int, registros: Sequence[dict]
    ) -> int:
        if not registros:
            return 0
        agora = datetime.now(timezone.utc).isoformat()
        linhas_disparos = []

        with self._conectar() as conn:
            for item in registros:
                regras = item.get("sas_regras_disparadas") or []
                regras_json = json.dumps(list(regras), ensure_ascii=False)
                cursor = conn.execute(
                    """
                    INSERT INTO avaliacoes (
                        execucao_id, indice_teste, tempo_transacao, montante,
                        classe_real, sas_decisao, sas_acao, sas_regra_principal,
                        sas_regras_disparadas, sas_latencia_ms, ml_modelo,
                        ml_decisao, ml_probabilidade, ml_latencia_ms, criada_em
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(execucao_id),
                        item.get("indice_teste"),
                        item.get("tempo_transacao"),
                        float(item["montante"]),
                        item.get("classe_real"),
                        item.get("sas_decisao"),
                        item.get("sas_acao"),
                        item.get("sas_regra_principal"),
                        regras_json,
                        item.get("sas_latencia_ms"),
                        item.get("ml_modelo"),
                        item.get("ml_decisao"),
                        item.get("ml_probabilidade"),
                        item.get("ml_latencia_ms"),
                        agora,
                    ),
                )
                avaliacao_id = int(cursor.lastrowid)
                for detalhe in item.get("sas_detalhes") or ():
                    linhas_disparos.append(
                        (
                            int(execucao_id),
                            avaliacao_id,
                            str(detalhe["codigo"]),
                            str(detalhe["acao"]),
                            item.get("classe_real"),
                            detalhe.get("motivo"),
                        )
                    )

            if linhas_disparos:
                conn.executemany(
                    """
                    INSERT INTO disparos_regras (
                        execucao_id, avaliacao_id, codigo_regra, acao, classe_real, motivo
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    linhas_disparos,
                )

            conn.execute(
                """
                UPDATE execucoes
                SET total_processadas = total_processadas + ?
                WHERE id = ?
                """,
                (len(registros), int(execucao_id)),
            )

        return len(registros)

    def registrar_metricas(
        self,
        execucao_id: int,
        motor: str,
        metricas: ResultadoMetricas,
        latencia_media_ms: float = 0.0,
    ) -> None:
        agora = datetime.now(timezone.utc).isoformat()
        with self._conectar() as conn:
            conn.execute(
                """
                INSERT INTO metricas_motores (
                    execucao_id, motor, tp, fp, tn, fn, fpr, precisao, recall,
                    latencia_media_ms, registrada_em
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(execucao_id),
                    motor,
                    metricas.tp,
                    metricas.fp,
                    metricas.tn,
                    metricas.fn,
                    metricas.fpr,
                    metricas.precisao,
                    metricas.recall,
                    float(latencia_media_ms),
                    agora,
                ),
            )

    def listar_execucoes(self, limite: int = 20) -> list[dict]:
        with self._conectar() as conn:
            linhas = conn.execute(
                """
                SELECT id, iniciada_em, finalizada_em, tipo, total_processadas,
                       status, resumo_json
                FROM execucoes
                ORDER BY id DESC
                LIMIT ?
                """,
                (int(limite),),
            ).fetchall()

        resultado = []
        for row in linhas:
            item = dict(row)
            bruto = item.pop("resumo_json")
            item["resumo"] = json.loads(bruto) if bruto else None
            resultado.append(item)
        return resultado

    def consultar_avaliacoes(
        self,
        execucao_id: int,
        pagina: int = 1,
        tamanho_pagina: int = 50,
        apenas_alertas: bool = False,
    ) -> dict:
        pagina = max(1, int(pagina))
        tamanho_pagina = max(1, min(500, int(tamanho_pagina)))
        offset = (pagina - 1) * tamanho_pagina

        filtro = "execucao_id = ?"
        params: list = [int(execucao_id)]
        if apenas_alertas:
            filtro += " AND (sas_decisao = 1 OR ml_decisao = 1)"

        with self._conectar() as conn:
            total = int(
                conn.execute(
                    f"SELECT COUNT(*) FROM avaliacoes WHERE {filtro}", params
                ).fetchone()[0]
            )
            linhas = conn.execute(
                f"""
                SELECT id, execucao_id, indice_teste, tempo_transacao, montante,
                       classe_real, sas_decisao, sas_acao, sas_regra_principal,
                       sas_regras_disparadas, sas_latencia_ms, ml_modelo,
                       ml_decisao, ml_probabilidade, ml_latencia_ms, criada_em
                FROM avaliacoes
                WHERE {filtro}
                ORDER BY id ASC
                LIMIT ? OFFSET ?
                """,
                [*params, tamanho_pagina, offset],
            ).fetchall()

        itens = []
        for row in linhas:
            item = dict(row)
            bruto = item["sas_regras_disparadas"]
            item["sas_regras_disparadas"] = json.loads(bruto) if bruto else []
            itens.append(item)

        return {
            "pagina": pagina,
            "tamanho_pagina": tamanho_pagina,
            "total": total,
            "itens": itens,
        }

    def resumo_disparos_por_regra(self, execucao_id: int) -> list[dict]:
        with self._conectar() as conn:
            linhas = conn.execute(
                """
                SELECT
                    codigo_regra,
                    COUNT(*) AS total_disparos,
                    SUM(CASE WHEN classe_real = 1 THEN 1 ELSE 0 END) AS verdadeiros_positivos,
                    SUM(CASE WHEN classe_real = 0 THEN 1 ELSE 0 END) AS falsos_positivos
                FROM disparos_regras
                WHERE execucao_id = ?
                GROUP BY codigo_regra
                ORDER BY codigo_regra ASC
                """,
                (int(execucao_id),),
            ).fetchall()

        resumo = []
        for row in linhas:
            total = int(row["total_disparos"])
            tp = int(row["verdadeiros_positivos"] or 0)
            fp = int(row["falsos_positivos"] or 0)
            resumo.append(
                {
                    "codigo_regra": row["codigo_regra"],
                    "total_disparos": total,
                    "verdadeiros_positivos": tp,
                    "falsos_positivos": fp,
                    "precisao": round(tp / total, 6) if total > 0 else 0.0,
                }
            )
        return resumo

    def obter_metricas_execucao(self, execucao_id: int) -> list[dict]:
        with self._conectar() as conn:
            linhas = conn.execute(
                """
                SELECT id, execucao_id, motor, tp, fp, tn, fn, fpr, precisao,
                       recall, latencia_media_ms, registrada_em
                FROM metricas_motores
                WHERE execucao_id = ?
                ORDER BY id ASC
                """,
                (int(execucao_id),),
            ).fetchall()
        return [dict(row) for row in linhas]
