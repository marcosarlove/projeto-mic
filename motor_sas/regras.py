from abc import ABC, abstractmethod
from collections.abc import Mapping

from .modelos import AcaoOperacional, DisparoRegra
from .politica import PoliticaSAS


class RegraBase(ABC):
    """Contrato base para regras deterministicas avaliadas pelo Motor SAS."""

    codigo: str
    nome: str
    acao: AcaoOperacional
    prioridade: int

    def __init__(self, politica: PoliticaSAS) -> None:
        self._politica = politica

    @abstractmethod
    def avaliar(self, transacao: Mapping[str, float]) -> DisparoRegra | None:
        raise NotImplementedError

    @abstractmethod
    def descrever(self) -> dict:
        raise NotImplementedError

    def _sensores_em_risco(
        self,
        transacao: Mapping[str, float],
        nomes_sensores: list[str],
        limite_desvios: float,
    ) -> list[tuple[str, float, float]]:
        acionados = []
        for nome in nomes_sensores:
            perfil = self._politica.perfil(nome)
            valor = float(transacao[nome])
            if perfil.indice_risco(valor) > limite_desvios:
                acionados.append((nome, valor, perfil.limiar_valor(limite_desvios)))
        return acionados

    def _formatar_sensores(self, acionados: list[tuple[str, float, float]]) -> str:
        partes = [
            f"{nome}={valor:.2f} (corte {corte:.2f})"
            for nome, valor, corte in acionados
        ]
        return ", ".join(partes)

    def _cortes_sensores(self, nomes_sensores: list[str], limite_desvios: float) -> dict:
        cortes = {}
        for nome in nomes_sensores:
            perfil = self._politica.perfil(nome)
            operador = "<" if perfil.direcao_risco < 0 else ">"
            cortes[nome] = {
                "operador": operador,
                "valor": round(perfil.limiar_valor(limite_desvios), 4),
            }
        return cortes

    def _criar_disparo(self, motivo: str) -> DisparoRegra:
        return DisparoRegra(
            codigo=self.codigo,
            nome=self.nome,
            acao=self.acao,
            prioridade=self.prioridade,
            motivo=motivo,
        )


class RegraMontanteAtipico(RegraBase):
    codigo = "SAS_R01"
    nome = "Montante Muito Alto"
    acao = AcaoOperacional.ALERTAR
    prioridade = 5

    def avaliar(self, transacao: Mapping[str, float]) -> DisparoRegra | None:
        montante = float(transacao["Amount"])
        corte = self._politica.limiar_montante_alto
        if montante > corte:
            return self._criar_disparo(
                f"Montante {montante:.2f} acima do corte P99 ({corte:.2f})"
            )
        return None

    def descrever(self) -> dict:
        corte = round(self._politica.limiar_montante_alto, 2)
        return {
            "codigo": self.codigo,
            "nome": self.nome,
            "acao": self.acao.value,
            "prioridade": self.prioridade,
            "condicao": f"SE Amount > {corte:.2f} (percentil 99 do treino)",
            "parametros": {"limiar_montante_alto": corte},
        }


class RegraSensorCritico(RegraBase):
    codigo = "SAS_R02"
    nome = "Alarme Critico em Sensor Principal"
    acao = AcaoOperacional.BLOQUEAR
    prioridade = 1

    def avaliar(self, transacao: Mapping[str, float]) -> DisparoRegra | None:
        acionados = self._sensores_em_risco(
            transacao,
            self._politica.sensores_criticos,
            self._politica.desvios_r02_critico,
        )
        if acionados:
            return self._criar_disparo(
                f"Desvio critico em {self._formatar_sensores(acionados)}"
            )
        return None

    def descrever(self) -> dict:
        desvios = self._politica.desvios_r02_critico
        sensores = self._politica.sensores_criticos
        return {
            "codigo": self.codigo,
            "nome": self.nome,
            "acao": self.acao.value,
            "prioridade": self.prioridade,
            "condicao": (
                f"SE qualquer sensor critico ({', '.join(sensores)}) "
                f"ultrapassar {desvios:.1f} desvios na direcao de fraude"
            ),
            "parametros": {
                "sensores": list(sensores),
                "desvios": desvios,
                "cortes": self._cortes_sensores(sensores, desvios),
            },
        }


class RegraAltoRiscoCombinado(RegraBase):
    codigo = "SAS_R03"
    nome = "Alto Risco Combinado (Valor + Sensores)"
    acao = AcaoOperacional.BLOQUEAR
    prioridade = 3

    def avaliar(self, transacao: Mapping[str, float]) -> DisparoRegra | None:
        montante = float(transacao["Amount"])
        corte = self._politica.limiar_montante_combinado
        if montante <= corte:
            return None

        acionados = self._sensores_em_risco(
            transacao,
            self._politica.sensores_monitorados,
            self._politica.desvios_r03_moderado,
        )
        if len(acionados) >= self._politica.min_sensores_r03:
            return self._criar_disparo(
                f"Montante {montante:.2f} > {corte:.2f} com {len(acionados)} "
                f"sensores alterados: {self._formatar_sensores(acionados)}"
            )
        return None

    def descrever(self) -> dict:
        corte = round(self._politica.limiar_montante_combinado, 2)
        min_sensores = self._politica.min_sensores_r03
        desvios = self._politica.desvios_r03_moderado
        sensores = self._politica.sensores_monitorados
        return {
            "codigo": self.codigo,
            "nome": self.nome,
            "acao": self.acao.value,
            "prioridade": self.prioridade,
            "condicao": (
                f"SE Amount > {corte:.2f} (percentil 75) E pelo menos "
                f"{min_sensores} sensores monitorados ultrapassarem {desvios:.1f} desvios"
            ),
            "parametros": {
                "limiar_montante_combinado": corte,
                "min_sensores": min_sensores,
                "desvios": desvios,
                "sensores": list(sensores),
                "cortes": self._cortes_sensores(sensores, desvios),
            },
        }


class RegraAcumuloSensores(RegraBase):
    codigo = "SAS_R04"
    nome = "Acumulo de Multiplos Sensores"
    acao = AcaoOperacional.BLOQUEAR
    prioridade = 2

    def avaliar(self, transacao: Mapping[str, float]) -> DisparoRegra | None:
        acionados = self._sensores_em_risco(
            transacao,
            self._politica.sensores_monitorados,
            self._politica.desvios_r04_acumulo,
        )
        if len(acionados) >= self._politica.min_sensores_r04:
            return self._criar_disparo(
                f"{len(acionados)} sensores alterados em conjunto: "
                f"{self._formatar_sensores(acionados)}"
            )
        return None

    def descrever(self) -> dict:
        min_sensores = self._politica.min_sensores_r04
        desvios = self._politica.desvios_r04_acumulo
        sensores = self._politica.sensores_monitorados
        return {
            "codigo": self.codigo,
            "nome": self.nome,
            "acao": self.acao.value,
            "prioridade": self.prioridade,
            "condicao": (
                f"SE pelo menos {min_sensores} sensores monitorados "
                f"ultrapassarem {desvios:.1f} desvios simultaneamente"
            ),
            "parametros": {
                "min_sensores": min_sensores,
                "desvios": desvios,
                "sensores": list(sensores),
                "cortes": self._cortes_sensores(sensores, desvios),
            },
        }


class RegraTesteCartao(RegraBase):
    codigo = "SAS_R05"
    nome = "Suspeita de Teste de Cartao"
    acao = AcaoOperacional.ALERTAR
    prioridade = 4

    def avaliar(self, transacao: Mapping[str, float]) -> DisparoRegra | None:
        montante = float(transacao["Amount"])
        corte = self._politica.limiar_micro_transacao
        if montante > corte:
            return None

        acionados = self._sensores_em_risco(
            transacao,
            self._politica.sensores_monitorados,
            self._politica.desvios_r05_micro,
        )
        if len(acionados) >= self._politica.min_sensores_r05:
            return self._criar_disparo(
                f"Micro-transacao ({montante:.2f} <= {corte:.2f}) com {len(acionados)} "
                f"sensores alterados: {self._formatar_sensores(acionados)}"
            )
        return None

    def descrever(self) -> dict:
        corte = round(self._politica.limiar_micro_transacao, 2)
        min_sensores = self._politica.min_sensores_r05
        desvios = self._politica.desvios_r05_micro
        sensores = self._politica.sensores_monitorados
        return {
            "codigo": self.codigo,
            "nome": self.nome,
            "acao": self.acao.value,
            "prioridade": self.prioridade,
            "condicao": (
                f"SE Amount <= {corte:.2f} E pelo menos {min_sensores} sensores "
                f"monitorados ultrapassarem {desvios:.1f} desvios"
            ),
            "parametros": {
                "limiar_micro_transacao": corte,
                "min_sensores": min_sensores,
                "desvios": desvios,
                "sensores": list(sensores),
                "cortes": self._cortes_sensores(sensores, desvios),
            },
        }
