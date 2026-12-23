from collections.abc import Callable
from dataclasses import dataclass
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

CallbackProgresso = Callable[[int, str], None]


@dataclass(frozen=True)
class ResumoBase:
    """Indicadores de integridade e perfil geral da base carregada."""

    caminho_origem: str
    total_registros: int
    total_colunas: int
    total_legitimas: int
    total_fraudes: int
    percentual_fraudes: float
    total_nulos: int
    total_infinitos: int
    duracao_horas: float
    montante_min: float
    montante_mediana: float
    montante_max: float

    def para_dicionario(self) -> dict:
        return {
            "caminho_origem": self.caminho_origem,
            "total_registros": self.total_registros,
            "total_colunas": self.total_colunas,
            "total_legitimas": self.total_legitimas,
            "total_fraudes": self.total_fraudes,
            "percentual_fraudes": round(self.percentual_fraudes, 4),
            "total_nulos": self.total_nulos,
            "total_infinitos": self.total_infinitos,
            "duracao_horas": round(self.duracao_horas, 2),
            "montante_min": round(self.montante_min, 2),
            "montante_mediana": round(self.montante_mediana, 2),
            "montante_max": round(self.montante_max, 2),
        }


@dataclass(frozen=True)
class ResumoEstratificacao:
    """Resumo auditavel da divisao estratificada entre treino e teste."""

    proporcao_treino: float
    proporcao_teste: float
    semente_aleatoria: int
    treino_total: int
    treino_legitimas: int
    treino_fraudes: int
    treino_percentual_fraudes: float
    teste_total: int
    teste_legitimas: int
    teste_fraudes: int
    teste_percentual_fraudes: float

    def para_dicionario(self) -> dict:
        return {
            "proporcao_treino": round(self.proporcao_treino, 4),
            "proporcao_teste": round(self.proporcao_teste, 4),
            "semente_aleatoria": self.semente_aleatoria,
            "treino": {
                "total": self.treino_total,
                "legitimas": self.treino_legitimas,
                "fraudes": self.treino_fraudes,
                "percentual_fraudes": round(self.treino_percentual_fraudes, 4),
            },
            "teste": {
                "total": self.teste_total,
                "legitimas": self.teste_legitimas,
                "fraudes": self.teste_fraudes,
                "percentual_fraudes": round(self.teste_percentual_fraudes, 4),
            },
        }

    @classmethod
    def de_dicionario(cls, dados: dict) -> "ResumoEstratificacao":
        treino = dados["treino"]
        teste = dados["teste"]
        return cls(
            proporcao_treino=float(dados["proporcao_treino"]),
            proporcao_teste=float(dados["proporcao_teste"]),
            semente_aleatoria=int(dados["semente_aleatoria"]),
            treino_total=int(treino["total"]),
            treino_legitimas=int(treino["legitimas"]),
            treino_fraudes=int(treino["fraudes"]),
            treino_percentual_fraudes=float(treino["percentual_fraudes"]),
            teste_total=int(teste["total"]),
            teste_legitimas=int(teste["legitimas"]),
            teste_fraudes=int(teste["fraudes"]),
            teste_percentual_fraudes=float(teste["percentual_fraudes"]),
        )

    def salvar(self, caminho: str | Path) -> Path:
        destino = Path(caminho)
        destino.parent.mkdir(parents=True, exist_ok=True)
        conteudo = json.dumps(self.para_dicionario(), indent=2, ensure_ascii=False)
        destino.write_text(conteudo, encoding="utf-8")
        return destino

    @classmethod
    def carregar(cls, caminho: str | Path) -> "ResumoEstratificacao":
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
        return cls.de_dicionario(dados)


@dataclass
class ConjuntoDividido:
    X_treino: pd.DataFrame
    y_treino: pd.Series
    X_teste: pd.DataFrame
    y_teste: pd.Series
    resumo_base: ResumoBase
    resumo_estratificacao: ResumoEstratificacao


class CarregadorDados:
    """Le, valida e estratifica o dataset ARFF usando train_test_split do scikit-learn."""

    COLUNAS_ATRIBUTOS = ("Time",) + tuple(f"V{i}" for i in range(1, 29)) + ("Amount",)
    COLUNA_ALVO = "Class"
    COLUNAS_ESPERADAS = COLUNAS_ATRIBUTOS + (COLUNA_ALVO,)

    def __init__(
        self,
        caminho_arff: str | Path,
        caminho_arff_gz: str | Path | None = None,
        proporcao_teste: float = 0.20,
        semente_aleatoria: int = 42,
    ) -> None:
        if not 0.0 < proporcao_teste < 1.0:
            raise ValueError("proporcao_teste deve estar entre 0 e 1")
        self._caminho_arff = Path(caminho_arff)
        self._caminho_arff_gz = (
            Path(caminho_arff_gz) if caminho_arff_gz is not None else None
        )
        self._proporcao_teste = proporcao_teste
        self._semente_aleatoria = semente_aleatoria

    def _resolver_caminho(self) -> Path:
        if self._caminho_arff.exists():
            return self._caminho_arff
        if self._caminho_arff_gz is not None and self._caminho_arff_gz.exists():
            return self._caminho_arff_gz
        raise FileNotFoundError(
            f"Ficheiro ARFF nao encontrado em {self._caminho_arff}"
        )

    def _ler_arff(self, caminho: Path) -> pd.DataFrame:
        abrir = gzip.open if caminho.suffix == ".gz" else open
        colunas: list[str] = []
        encontrou_dados = False

        with abrir(caminho, "rt", encoding="utf-8") as arquivo:
            for linha in arquivo:
                texto = linha.strip()
                if not texto or texto.startswith("%"):
                    continue
                minusculo = texto.lower()
                if minusculo.startswith("@attribute"):
                    partes = texto.split()
                    if len(partes) < 2:
                        raise ValueError(f"Definicao @attribute invalida: {texto}")
                    colunas.append(partes[1].strip("'\""))
                elif minusculo == "@data":
                    encontrou_dados = True
                    break

            if not encontrou_dados:
                raise ValueError(f"Secao @data ausente no ficheiro: {caminho}")
            if not colunas:
                raise ValueError(f"Nenhum @attribute encontrado em: {caminho}")

            return pd.read_csv(
                arquivo,
                names=colunas,
                header=None,
                na_values=["?"],
                skipinitialspace=True,
            )

    def _validar_e_normalizar(
        self, df: pd.DataFrame, caminho: Path
    ) -> tuple[pd.DataFrame, ResumoBase]:
        faltando = [col for col in self.COLUNAS_ESPERADAS if col not in df.columns]
        if faltando:
            raise ValueError(f"Colunas obrigatorias ausentes na base: {faltando}")

        extras = [col for col in df.columns if col not in self.COLUNAS_ESPERADAS]
        if extras:
            raise ValueError(f"Colunas inesperadas na base: {extras}")

        if df.empty:
            raise ValueError("A base carregada esta vazia")

        df = df[list(self.COLUNAS_ESPERADAS)].copy()

        for col in self.COLUNAS_ATRIBUTOS:
            try:
                df[col] = pd.to_numeric(df[col], errors="raise").astype(np.float64)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Valores nao numericos na coluna {col}") from exc

        total_nulos_atributos = int(df[list(self.COLUNAS_ATRIBUTOS)].isna().sum().sum())
        total_nulos_alvo = int(df[self.COLUNA_ALVO].isna().sum())
        total_nulos = total_nulos_atributos + total_nulos_alvo
        if total_nulos > 0:
            raise ValueError(f"Base contem {total_nulos} valores nulos")

        valores_atributos = df[list(self.COLUNAS_ATRIBUTOS)].to_numpy(dtype=np.float64)
        total_infinitos = int(np.isinf(valores_atributos).sum())
        if total_infinitos > 0:
            raise ValueError(f"Base contem {total_infinitos} valores infinitos")

        # O ARFF do OpenML 1597 grava o rotulo Class entre aspas simples ('0'/'1').
        rotulos_limpos = (
            df[self.COLUNA_ALVO].astype(str).str.strip().str.strip("'\"")
        )
        valores_distintos = set(rotulos_limpos.unique())
        permitidos = {"0", "1", "0.0", "1.0"}
        if not valores_distintos.issubset(permitidos):
            raise ValueError(
                f"Valores invalidos na coluna Class: {sorted(valores_distintos)}"
            )

        df[self.COLUNA_ALVO] = rotulos_limpos.astype(np.float64).astype(np.int8)
        total_fraudes = int((df[self.COLUNA_ALVO] == 1).sum())
        total_legitimas = int((df[self.COLUNA_ALVO] == 0).sum())
        if total_fraudes == 0 or total_legitimas == 0:
            raise ValueError(
                "A base precisa conter transacoes legitimas (0) e fraudes (1)"
            )

        total_registros = len(df)
        duracao_horas = float(df["Time"].max() - df["Time"].min()) / 3600.0
        resumo = ResumoBase(
            caminho_origem=str(caminho),
            total_registros=total_registros,
            total_colunas=len(df.columns),
            total_legitimas=total_legitimas,
            total_fraudes=total_fraudes,
            percentual_fraudes=(total_fraudes / total_registros) * 100.0,
            total_nulos=total_nulos,
            total_infinitos=total_infinitos,
            duracao_horas=duracao_horas,
            montante_min=float(df["Amount"].min()),
            montante_mediana=float(df["Amount"].median()),
            montante_max=float(df["Amount"].max()),
        )
        return df, resumo

    def carregar_dataframe(
        self, ao_progredir: CallbackProgresso | None = None
    ) -> tuple[pd.DataFrame, ResumoBase]:
        caminho = self._resolver_caminho()
        self._notificar(ao_progredir, 10, f"Lendo dataset ARFF ({caminho.name})")
        bruto = self._ler_arff(caminho)
        self._notificar(ao_progredir, 45, "Validando integridade, nulos e tipos")
        return self._validar_e_normalizar(bruto, caminho)

    def carregar_e_estratificar(
        self, ao_progredir: CallbackProgresso | None = None
    ) -> ConjuntoDividido:
        df, resumo_base = self.carregar_dataframe(ao_progredir=ao_progredir)

        self._notificar(
            ao_progredir, 75, "Aplicando divisao estratificada 80/20 (scikit-learn)"
        )
        X = df[list(self.COLUNAS_ATRIBUTOS)]
        y = df[self.COLUNA_ALVO]

        X_treino, X_teste, y_treino, y_teste = train_test_split(
            X,
            y,
            test_size=self._proporcao_teste,
            stratify=y,
            random_state=self._semente_aleatoria,
        )

        # Indices contiguos facilitam fatiamento por lotes e identificacao na auditoria.
        X_treino = X_treino.reset_index(drop=True)
        X_teste = X_teste.reset_index(drop=True)
        y_treino = y_treino.reset_index(drop=True)
        y_teste = y_teste.reset_index(drop=True)

        treino_total = len(y_treino)
        treino_fraudes = int((y_treino == 1).sum())
        treino_legitimas = treino_total - treino_fraudes

        teste_total = len(y_teste)
        teste_fraudes = int((y_teste == 1).sum())
        teste_legitimas = teste_total - teste_fraudes

        resumo_estrat = ResumoEstratificacao(
            proporcao_treino=1.0 - self._proporcao_teste,
            proporcao_teste=self._proporcao_teste,
            semente_aleatoria=self._semente_aleatoria,
            treino_total=treino_total,
            treino_legitimas=treino_legitimas,
            treino_fraudes=treino_fraudes,
            treino_percentual_fraudes=(treino_fraudes / treino_total) * 100.0,
            teste_total=teste_total,
            teste_legitimas=teste_legitimas,
            teste_fraudes=teste_fraudes,
            teste_percentual_fraudes=(teste_fraudes / teste_total) * 100.0,
        )

        self._notificar(ao_progredir, 100, "Dataset validado e estratificado")
        return ConjuntoDividido(
            X_treino=X_treino,
            y_treino=y_treino,
            X_teste=X_teste,
            y_teste=y_teste,
            resumo_base=resumo_base,
            resumo_estratificacao=resumo_estrat,
        )

    @staticmethod
    def _notificar(
        callback: CallbackProgresso | None, percentual: int, mensagem: str
    ) -> None:
        if callback is not None:
            callback(percentual, mensagem)
