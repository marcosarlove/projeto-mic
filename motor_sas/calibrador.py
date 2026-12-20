from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
import math

from .modelos import PerfilSensor
from .politica import PoliticaSAS

CallbackProgresso = Callable[[int, str], None]


class CalibradorSAS:
    """Calcula limiares e seleciona sensores do Motor SAS usando apenas o conjunto de treino."""

    COLUNAS_SENSORES = tuple(f"V{i}" for i in range(1, 29))

    def __init__(
        self,
        qtd_criticos: int = 6,
        qtd_monitorados: int = 9,
        limiar_micro_transacao: float = 1.0,
    ) -> None:
        if qtd_criticos < 1 or qtd_monitorados < qtd_criticos:
            raise ValueError(
                "qtd_criticos deve ser >= 1 e qtd_monitorados >= qtd_criticos"
            )
        self._qtd_criticos = qtd_criticos
        self._qtd_monitorados = qtd_monitorados
        self._limiar_micro_transacao = limiar_micro_transacao

    def calibrar(
        self,
        dados_treino: Mapping[str, Sequence[float]],
        rotulos_treino: Sequence[int],
        ao_progredir: CallbackProgresso | None = None,
    ) -> PoliticaSAS:
        self._notificar(ao_progredir, 10, "Validando dados de treino para o Motor SAS")
        rotulos, total_legit, total_fraude = self._validar_entradas(
            dados_treino, rotulos_treino
        )
        total_treino = total_legit + total_fraude

        self._notificar(ao_progredir, 30, "Calculando limiares de montante (P75 e P99)")
        montantes = [float(v) for v in dados_treino["Amount"]]
        limiar_p75 = self._percentil(montantes, 0.75)
        limiar_p99 = self._percentil(montantes, 0.99)

        self._notificar(ao_progredir, 55, "Avaliando separacao dos sensores V1 a V28")
        perfis = []
        for nome in self.COLUNAS_SENSORES:
            perfil = self._calcular_perfil(
                nome, dados_treino[nome], rotulos, total_legit, total_fraude
            )
            perfis.append(perfil)

        perfis.sort(key=lambda item: item.separacao, reverse=True)
        monitorados = perfis[: self._qtd_monitorados]
        criticos = monitorados[: self._qtd_criticos]

        self._notificar(ao_progredir, 85, "Consolidando politica calibrada do Motor SAS")
        politica = PoliticaSAS(
            calibrada_em=datetime.now(timezone.utc).isoformat(),
            total_treino=total_treino,
            fraudes_treino=total_fraude,
            limiar_montante_alto=limiar_p99,
            limiar_montante_combinado=limiar_p75,
            limiar_micro_transacao=self._limiar_micro_transacao,
            sensores_criticos=[item.nome for item in criticos],
            sensores_monitorados=[item.nome for item in monitorados],
            perfis_sensores={item.nome: item for item in monitorados},
        )
        self._notificar(ao_progredir, 100, "Calibracao do Motor SAS concluida")
        return politica

    def _validar_entradas(
        self,
        dados_treino: Mapping[str, Sequence[float]],
        rotulos_treino: Sequence[int],
    ) -> tuple[list[int], int, int]:
        colunas_obrigatorias = ("Amount",) + self.COLUNAS_SENSORES
        faltando = [col for col in colunas_obrigatorias if col not in dados_treino]
        if faltando:
            raise ValueError(f"Colunas obrigatorias ausentes no treino: {faltando}")

        rotulos = [int(r) for r in rotulos_treino]
        if not rotulos:
            raise ValueError("Conjunto de treino vazio")

        total = len(rotulos)
        for col in colunas_obrigatorias:
            if len(dados_treino[col]) != total:
                raise ValueError(
                    f"Coluna {col} possui tamanho diferente de rotulos_treino"
                )

        total_fraude = sum(1 for r in rotulos if r == 1)
        total_legit = sum(1 for r in rotulos if r == 0)
        if total_fraude == 0 or total_legit == 0:
            raise ValueError(
                "O treino precisa conter transacoes legitimas (0) e fraudes (1)"
            )
        return rotulos, total_legit, total_fraude

    def _calcular_perfil(
        self,
        nome: str,
        valores: Sequence[float],
        rotulos: list[int],
        total_legit: int,
        total_fraude: int,
    ) -> PerfilSensor:
        soma = 0.0
        soma_quadrados = 0.0
        soma_legit = 0.0
        soma_fraude = 0.0

        for bruto, rotulo in zip(valores, rotulos):
            v = float(bruto)
            soma += v
            soma_quadrados += v * v
            if rotulo == 1:
                soma_fraude += v
            else:
                soma_legit += v

        total = total_legit + total_fraude
        media = soma / total
        variancia = max(0.0, (soma_quadrados / total) - (media * media))
        desvio = math.sqrt(variancia)

        media_legit = soma_legit / total_legit
        media_fraude = soma_fraude / total_fraude
        direcao = -1 if media_fraude < media_legit else 1
        separacao = abs(media_fraude - media_legit) / desvio if desvio > 0.0 else 0.0

        return PerfilSensor(
            nome=nome,
            media=media,
            desvio_padrao=desvio,
            direcao_risco=direcao,
            separacao=separacao,
        )

    @staticmethod
    def _percentil(valores: list[float], fracao: float) -> float:
        ordenados = sorted(valores)
        indice = int(fracao * (len(ordenados) - 1))
        return ordenados[indice]

    @staticmethod
    def _notificar(
        callback: CallbackProgresso | None, percentual: int, mensagem: str
    ) -> None:
        if callback is not None:
            callback(percentual, mensagem)
