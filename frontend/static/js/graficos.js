(function (global) {
  "use strict";

  const CORES = {
    sas: "#d93025",
    xgb: "#0b57d0",
    ok: "#188038",
    alerta: "#e37400",
    texto: "#1f1f1f",
    secundario: "#5f6368",
    grade: "#edf0f3",
  };

  class GerenciadorGraficos {
    constructor() {
      this._instancias = new Map();
      this._observer = null;
      if (typeof ResizeObserver !== "undefined") {
        this._observer = new ResizeObserver(() => this.redimensionarTodos());
      }
    }

    _obter(id) {
      const el = document.getElementById(id);
      if (!el || typeof global.echarts === "undefined") {
        return null;
      }
      if (!this._instancias.has(id)) {
        const chart = global.echarts.init(el);
        this._instancias.set(id, chart);
        if (this._observer) {
          this._observer.observe(el);
        }
      }
      return this._instancias.get(id);
    }

    redimensionarTodos() {
      for (const chart of this._instancias.values()) {
        try {
          chart.resize();
        } catch (_err) {
          /* ignora se estiver oculto */
        }
      }
    }

    _opcaoVazia(mensagem) {
      return {
        title: {
          text: mensagem,
          left: "center",
          top: "center",
          textStyle: {
            color: CORES.secundario,
            fontSize: 13,
            fontWeight: 400,
            fontFamily: "Google Sans Text, Arial, sans-serif",
          },
        },
        xAxis: { show: false },
        yAxis: { show: false },
        series: [],
      };
    }

    atualizarEstratificacao(resumo) {
      const chart = this._obter("grafico-estratificacao");
      if (!chart) return;
      if (!resumo || !resumo.treino || !resumo.teste) {
        chart.setOption(this._opcaoVazia("Sem dados"), true);
        return;
      }
      const tr = resumo.treino;
      const te = resumo.teste;
      chart.setOption(
        {
          color: [CORES.xgb, CORES.sas],
          tooltip: {
            trigger: "axis",
            axisPointer: { type: "shadow" },
          },
          legend: {
            top: 4,
            textStyle: { color: CORES.secundario, fontSize: 12 },
          },
          grid: { left: 56, right: 20, top: 38, bottom: 32 },
          xAxis: {
            type: "category",
            data: [
              `Treino (${Math.round((resumo.proporcao_treino || 0.8) * 100)}%)`,
              `Teste (${Math.round((resumo.proporcao_teste || 0.2) * 100)}%)`,
            ],
            axisLine: { lineStyle: { color: CORES.grade } },
            axisLabel: { color: CORES.texto, fontWeight: 500 },
          },
          yAxis: {
            type: "value",
            splitLine: { lineStyle: { color: CORES.grade } },
            axisLabel: { color: CORES.secundario },
          },
          series: [
            {
              name: "Legítimas",
              type: "bar",
              barMaxWidth: 54,
              data: [tr.legitimas, te.legitimas],
              itemStyle: { borderRadius: [6, 6, 0, 0] },
            },
            {
              name: "Fraudes (escala real)",
              type: "bar",
              barMaxWidth: 54,
              data: [tr.fraudes, te.fraudes],
              itemStyle: { borderRadius: [6, 6, 0, 0] },
            },
          ],
        },
        true
      );
    }

    atualizarSeriesSimulacao(serie) {
      this._atualizarFpr(serie);
      this._atualizarPrecisaoRecall(serie);
    }

    _atualizarFpr(serie) {
      const chart = this._obter("grafico-fpr-tempo-real");
      if (!chart) return;
      if (!serie || serie.length === 0) {
        chart.setOption(this._opcaoVazia("Aguardando simulação"), true);
        return;
      }
      const eixoX = serie.map((p) => p.processadas);
      chart.setOption(
        {
          color: [CORES.sas, CORES.xgb],
          tooltip: {
            trigger: "axis",
            valueFormatter: (v) => `${Number(v).toFixed(3)}%`,
          },
          legend: {
            top: 2,
            textStyle: { color: CORES.secundario, fontSize: 12 },
          },
          grid: { left: 52, right: 18, top: 38, bottom: 32 },
          xAxis: {
            type: "category",
            data: eixoX,
            axisLine: { lineStyle: { color: CORES.grade } },
            axisLabel: { color: CORES.secundario },
          },
          yAxis: {
            type: "value",
            name: "FPR (%)",
            nameTextStyle: { color: CORES.secundario, fontSize: 11 },
            splitLine: { lineStyle: { color: CORES.grade } },
            axisLabel: {
              color: CORES.secundario,
              formatter: (v) => `${v}%`,
            },
          },
          series: [
            {
              name: "Motor SAS",
              type: "line",
              smooth: true,
              showSymbol: false,
              lineStyle: { width: 2.5 },
              data: serie.map((p) => Number((p.fpr_sas * 100).toFixed(4))),
            },
            {
              name: "Motor ML (XGBoost)",
              type: "line",
              smooth: true,
              showSymbol: false,
              lineStyle: { width: 2.5 },
              data: serie.map((p) => Number((p.fpr_xgboost * 100).toFixed(4))),
            },
          ],
        },
        true
      );
    }

    _atualizarPrecisaoRecall(serie) {
      const chart = this._obter("grafico-precisao-recall");
      if (!chart) return;
      if (!serie || serie.length === 0) {
        chart.setOption(this._opcaoVazia("Aguardando simulação"), true);
        return;
      }
      const eixoX = serie.map((p) => p.processadas);
      chart.setOption(
        {
          color: [CORES.sas, CORES.xgb, CORES.sas, CORES.xgb],
          tooltip: {
            trigger: "axis",
            valueFormatter: (v) => `${Number(v).toFixed(2)}%`,
          },
          legend: {
            top: 0,
            type: "scroll",
            textStyle: { color: CORES.secundario, fontSize: 11 },
          },
          grid: { left: 52, right: 18, top: 42, bottom: 32 },
          xAxis: {
            type: "category",
            data: eixoX,
            axisLine: { lineStyle: { color: CORES.grade } },
            axisLabel: { color: CORES.secundario },
          },
          yAxis: {
            type: "value",
            min: 0,
            max: 100,
            splitLine: { lineStyle: { color: CORES.grade } },
            axisLabel: {
              color: CORES.secundario,
              formatter: (v) => `${v}%`,
            },
          },
          series: [
            {
              name: "Precisão — Motor SAS",
              type: "line",
              smooth: true,
              showSymbol: false,
              data: serie.map((p) => Number((p.precisao_sas * 100).toFixed(2))),
            },
            {
              name: "Precisão — Motor ML (XGBoost)",
              type: "line",
              smooth: true,
              showSymbol: false,
              data: serie.map((p) =>
                Number((p.precisao_xgboost * 100).toFixed(2))
              ),
            },
            {
              name: "Deteção — Motor SAS",
              type: "line",
              smooth: true,
              showSymbol: false,
              lineStyle: { type: "dashed", width: 2 },
              data: serie.map((p) => Number((p.recall_sas * 100).toFixed(2))),
            },
            {
              name: "Deteção — Motor ML (XGBoost)",
              type: "line",
              smooth: true,
              showSymbol: false,
              lineStyle: { type: "dashed", width: 2 },
              data: serie.map((p) => Number((p.recall_xgboost * 100).toFixed(2))),
            },
          ],
        },
        true
      );
    }

    atualizarAcoesComparativo(acoes) {
      const chart = this._obter("grafico-acoes-comparativo");
      if (!chart) return;
      if (!acoes || !acoes.motor_sas) {
        chart.setOption(this._opcaoVazia("Sem ações acumuladas ainda"), true);
        return;
      }
      const chaves = ["motor_sas", "xgboost"];
      const nomes = ["Motor SAS", "Motor ML (XGBoost)"];
      chart.setOption(
        {
          color: [CORES.ok, CORES.alerta, CORES.sas],
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
          legend: {
            top: 4,
            textStyle: { color: CORES.secundario, fontSize: 12 },
          },
          grid: { left: 56, right: 18, top: 38, bottom: 32 },
          xAxis: {
            type: "category",
            data: nomes,
            axisLine: { lineStyle: { color: CORES.grade } },
            axisLabel: { color: CORES.texto, fontWeight: 500 },
          },
          yAxis: {
            type: "value",
            splitLine: { lineStyle: { color: CORES.grade } },
            axisLabel: { color: CORES.secundario },
          },
          series: [
            {
              name: "Aprovar (APPROVE)",
              type: "bar",
              barMaxWidth: 42,
              data: chaves.map((k) => (acoes[k] ? acoes[k].APPROVE : 0)),
              itemStyle: { borderRadius: [5, 5, 0, 0] },
            },
            {
              name: "Alertar (ALERT)",
              type: "bar",
              barMaxWidth: 42,
              data: chaves.map((k) => (acoes[k] ? acoes[k].ALERT : 0)),
              itemStyle: { borderRadius: [5, 5, 0, 0] },
            },
            {
              name: "Bloquear (BLOCK)",
              type: "bar",
              barMaxWidth: 42,
              data: chaves.map((k) => (acoes[k] ? acoes[k].BLOCK : 0)),
              itemStyle: { borderRadius: [5, 5, 0, 0] },
            },
          ],
        },
        true
      );
    }

    atualizarDisparosSas(disparosMapa) {
      const chart = this._obter("grafico-disparos-sas");
      if (!chart) return;
      const entradas = Object.entries(disparosMapa || {});
      if (entradas.length === 0) {
        chart.setOption(this._opcaoVazia("Nenhum disparo SAS ainda"), true);
        return;
      }
      chart.setOption(
        {
          color: [CORES.sas],
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
          grid: { left: 56, right: 18, top: 24, bottom: 32 },
          xAxis: {
            type: "category",
            data: entradas.map(([k]) => k),
            axisLine: { lineStyle: { color: CORES.grade } },
            axisLabel: { color: CORES.texto, fontWeight: 500 },
          },
          yAxis: {
            type: "value",
            splitLine: { lineStyle: { color: CORES.grade } },
            axisLabel: { color: CORES.secundario },
          },
          series: [
            {
              name: "Disparos",
              type: "bar",
              barMaxWidth: 48,
              data: entradas.map(([, v]) => v),
              itemStyle: { borderRadius: [6, 6, 0, 0] },
            },
          ],
        },
        true
      );
    }

    atualizarAuditoriaRegras(lista) {
      const chart = this._obter("grafico-auditoria-regras");
      if (!chart) return;
      if (!lista || lista.length === 0) {
        chart.setOption(
          this._opcaoVazia("Sem disparos registados nesta execução"),
          true
        );
        return;
      }
      chart.setOption(
        {
          color: [CORES.ok, CORES.sas],
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
          legend: {
            top: 2,
            textStyle: { color: CORES.secundario, fontSize: 12 },
          },
          grid: { left: 52, right: 16, top: 36, bottom: 28 },
          xAxis: {
            type: "category",
            data: lista.map((r) => r.codigo_regra),
            axisLine: { lineStyle: { color: CORES.grade } },
            axisLabel: { color: CORES.texto, fontWeight: 500 },
          },
          yAxis: {
            type: "value",
            splitLine: { lineStyle: { color: CORES.grade } },
            axisLabel: { color: CORES.secundario },
          },
          series: [
            {
              name: "Fraudes Detetadas (TP)",
              type: "bar",
              stack: "total",
              barMaxWidth: 42,
              data: lista.map((r) => r.verdadeiros_positivos),
            },
            {
              name: "Falsos Positivos (FP)",
              type: "bar",
              stack: "total",
              barMaxWidth: 42,
              data: lista.map((r) => r.falsos_positivos),
              itemStyle: { borderRadius: [5, 5, 0, 0] },
            },
          ],
        },
        true
      );
    }
  }

  global.GerenciadorGraficos = GerenciadorGraficos;
})(window);
