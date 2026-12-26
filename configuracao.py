from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ConfiguracaoProjeto:
    """Caminhos e parametros globais partilhados entre os modulos do backend."""

    raiz_projeto: Path = Path(__file__).resolve().parent
    proporcao_teste: float = 0.20
    semente_aleatoria: int = 42
    host_ws: str = "0.0.0.0"
    porta_ws: int = 8765

    @property
    def caminho_arff(self) -> Path:
        return self.raiz_projeto / "dataset" / "Credit Card Fraud Detection.arff"

    @property
    def caminho_arff_gz(self) -> Path:
        return self.raiz_projeto / "dataset" / "Credit Card Fraud Detection.arff.gz"

    @property
    def dir_artefactos(self) -> Path:
        return self.raiz_projeto / "artefactos"

    @property
    def caminho_politica_sas(self) -> Path:
        return self.dir_artefactos / "politica_sas.json"

    @property
    def caminho_resumo_estratificacao(self) -> Path:
        return self.dir_artefactos / "resumo_estratificacao.json"

    @property
    def caminho_banco_sqlite(self) -> Path:
        return self.dir_artefactos / "auditoria.db"


CONFIG = ConfiguracaoProjeto()
