from dataclasses import dataclass, field
import json
from pathlib import Path

from .modelos import PerfilSensor


@dataclass
class PoliticaSAS:
    """Parametros calibrados no treino que governam as cinco regras do Motor SAS."""

    versao: str = "1.0"
    calibrada_em: str = ""
    total_treino: int = 0
    fraudes_treino: int = 0
    limiar_montante_alto: float = 0.0
    limiar_montante_combinado: float = 0.0
    limiar_micro_transacao: float = 1.0
    sensores_criticos: list[str] = field(default_factory=list)
    sensores_monitorados: list[str] = field(default_factory=list)
    perfis_sensores: dict[str, PerfilSensor] = field(default_factory=dict)
    desvios_r02_critico: float = 4.0
    desvios_r03_moderado: float = 2.0
    min_sensores_r03: int = 2
    desvios_r04_acumulo: float = 2.5
    min_sensores_r04: int = 3
    desvios_r05_micro: float = 2.0
    min_sensores_r05: int = 2

    def perfil(self, nome_sensor: str) -> PerfilSensor:
        if nome_sensor not in self.perfis_sensores:
            raise KeyError(f"Perfil nao encontrado para o sensor: {nome_sensor}")
        return self.perfis_sensores[nome_sensor]

    def para_dicionario(self) -> dict:
        return {
            "versao": self.versao,
            "calibrada_em": self.calibrada_em,
            "total_treino": self.total_treino,
            "fraudes_treino": self.fraudes_treino,
            "limiar_montante_alto": self.limiar_montante_alto,
            "limiar_montante_combinado": self.limiar_montante_combinado,
            "limiar_micro_transacao": self.limiar_micro_transacao,
            "sensores_criticos": list(self.sensores_criticos),
            "sensores_monitorados": list(self.sensores_monitorados),
            "perfis_sensores": {
                nome: perfil.para_dicionario()
                for nome, perfil in self.perfis_sensores.items()
            },
            "desvios_r02_critico": self.desvios_r02_critico,
            "desvios_r03_moderado": self.desvios_r03_moderado,
            "min_sensores_r03": self.min_sensores_r03,
            "desvios_r04_acumulo": self.desvios_r04_acumulo,
            "min_sensores_r04": self.min_sensores_r04,
            "desvios_r05_micro": self.desvios_r05_micro,
            "min_sensores_r05": self.min_sensores_r05,
        }

    @classmethod
    def de_dicionario(cls, dados: dict) -> "PoliticaSAS":
        perfis = {
            nome: PerfilSensor.de_dicionario(item)
            for nome, item in dados["perfis_sensores"].items()
        }
        return cls(
            versao=str(dados.get("versao", "1.0")),
            calibrada_em=str(dados.get("calibrada_em", "")),
            total_treino=int(dados.get("total_treino", 0)),
            fraudes_treino=int(dados.get("fraudes_treino", 0)),
            limiar_montante_alto=float(dados["limiar_montante_alto"]),
            limiar_montante_combinado=float(dados["limiar_montante_combinado"]),
            limiar_micro_transacao=float(dados.get("limiar_micro_transacao", 1.0)),
            sensores_criticos=[str(s) for s in dados["sensores_criticos"]],
            sensores_monitorados=[str(s) for s in dados["sensores_monitorados"]],
            perfis_sensores=perfis,
            desvios_r02_critico=float(dados.get("desvios_r02_critico", 4.0)),
            desvios_r03_moderado=float(dados.get("desvios_r03_moderado", 2.0)),
            min_sensores_r03=int(dados.get("min_sensores_r03", 2)),
            desvios_r04_acumulo=float(dados.get("desvios_r04_acumulo", 2.5)),
            min_sensores_r04=int(dados.get("min_sensores_r04", 3)),
            desvios_r05_micro=float(dados.get("desvios_r05_micro", 2.0)),
            min_sensores_r05=int(dados.get("min_sensores_r05", 2)),
        )

    def salvar(self, caminho: str | Path) -> Path:
        destino = Path(caminho)
        destino.parent.mkdir(parents=True, exist_ok=True)
        conteudo = json.dumps(self.para_dicionario(), indent=2, ensure_ascii=False)
        destino.write_text(conteudo, encoding="utf-8")
        return destino

    @classmethod
    def carregar(cls, caminho: str | Path) -> "PoliticaSAS":
        origem = Path(caminho)
        dados = json.loads(origem.read_text(encoding="utf-8"))
        return cls.de_dicionario(dados)
