(function (global) {
  "use strict";

  const ORDEM_ETAPAS = ["dados", "motor_sas", "motor_ml", "persistencia", "concluido"];
  const NOMES_SISTEMAS = {
    motor_sas: "Motor SAS",
    xgboost: "XGBoost",
    random_forest: "Random Forest",
  };
  const CLASSES_SISTEMAS = {
    motor_sas: "sas",
    xgboost: "xgb",
    random_forest: "rf",
  };

  function escaparHtml(valor) {
    return String(valor === null || valor === undefined ? "" : valor)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtInt(n) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
    return Number(n).toLocaleString("pt-PT");
  }

  function fmtPct(frac, casas = 2) {
    if (frac === null || frac === undefined || Number.isNaN(Number(frac))) return "—";
    return `${(Number(frac) * 100).toFixed(casas)}%`;
  }

  function fmtNum(n, casas = 4) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
    return Number(n).toFixed(casas);
  }

  function badgeAcao(acao) {
    const val = String(acao || "APPROVE").toUpperCase();
    const cls =
      val === "BLOCK"
        ? "badge-block"
        : val === "ALERT"
          ? "badge-alert"
          : "badge-approve";
    return `<span class="badge ${cls}">${escaparHtml(val)}</span>`;
  }

  class ControladorPainel {
    constructor(config) {
      this._config = config;
      this._wsUrlInicial = this._resolverUrlInicial();
      this._cliente = new global.ClienteWebSocket(this._wsUrlInicial);
      this._graficos = new global.GerenciadorGraficos();
      this._modelosMl = null;
      this._modeloImportanciaAtivo = "xgboost";
      this._seriesSimulacao = [];
      this._paginaAuditoria = 1;
      this._totalAuditoria = 0;
      this._tamanhoPaginaAuditoria = 50;
      this._execucaoAuditoriaAtual = null;
    }

    _urlProxyAtual() {
      const proto =
        global.location && global.location.protocol === "https:" ? "wss" : "ws";
      const host =
        (global.location && global.location.host) ||
        `${this._config.host_local_padrao || "127.0.0.1"}:8080`;
      return `${proto}://${host}/ws`;
    }

    _resolverUrlInicial() {
      if (this._config.usar_proxy_ws) {
        return this._urlProxyAtual();
      }
      if (this._config.ws_dinamico || !this._config.ws_url) {
        const proto =
          global.location && global.location.protocol === "https:" ? "wss" : "ws";
        const host =
          (global.location && global.location.hostname) ||
          this._config.host_local_padrao ||
          "127.0.0.1";
        const porta = this._config.ws_porta || this._config.porta_ws_padrao || 8765;
        return `${proto}://${host}:${porta}`;
      }
      return this._config.ws_url;
    }

    iniciar() {
      this._montarCamposSensores();
      this._ligarEventosUI();
      this._ligarEventosWS();
      this._atualizarPopoverInicial();
      this._graficos.atualizarEstratificacao(null);
      this._graficos.atualizarSeriesSimulacao([]);
      this._graficos.atualizarAcoesComparativo(null);
      this._graficos.atualizarDisparosSas({});
      this._graficos.atualizarImportancias("xgboost", []);
      this._graficos.atualizarAuditoriaRegras([]);
      this._cliente.conectar(this._wsUrlInicial);
    }

    _atualizarPopoverInicial() {
      const inputUrl = document.getElementById("input-ws-url");
      const badgeModo = document.getElementById("ws-modo-badge");
      if (inputUrl) inputUrl.value = this._wsUrlInicial;
      if (badgeModo) {
        if (this._config.usar_proxy_ws) {
          badgeModo.textContent = "Proxy (/ws)";
        } else if (this._config.modo === "remote") {
          badgeModo.textContent = "Remoto";
        } else if (this._config.modo === "same_host") {
          badgeModo.textContent = "Mesmo host";
        } else {
          badgeModo.textContent = "Localhost";
        }
      }
    }

    _montarCamposSensores() {
      const container = document.getElementById("grade-sensores-v");
      if (!container) return;
      let html = "";
      for (let i = 1; i <= 28; i += 1) {
        html += `
          <div class="field">
            <label for="input-tx-V${i}">V${i}</label>
            <input type="number" step="any" id="input-tx-V${i}" value="0">
          </div>
        `;
      }
      container.innerHTML = html;
    }

    _toast(mensagem, tipo = "info") {
      const wrap = document.getElementById("toasts-container");
      if (!wrap) return;
      const el = document.createElement("div");
      el.className = `toast ${tipo}`;
      el.textContent = mensagem;
      wrap.appendChild(el);
      setTimeout(() => {
        el.remove();
      }, 3800);
    }

    _ativarAba(idAba) {
      document.querySelectorAll("#nav-abas .nav-item").forEach((btn) => {
        btn.classList.toggle("ativa", btn.dataset.aba === idAba);
      });
      document.querySelectorAll(".app-canvas > .aba-painel").forEach((sec) => {
        sec.classList.toggle("ativa", sec.id === idAba);
      });
      if (idAba === "aba-auditoria" && this._cliente.conectado) {
        this._solicitarAuditoria();
      }
      requestAnimationFrame(() => this._graficos.redimensionarTodos());
    }

    _alternarModoTeste(modo) {
      const ehUnitario = modo === "unitario";
      document.getElementById("btn-modo-unitario").classList.toggle("ativo", ehUnitario);
      document.getElementById("btn-modo-lote").classList.toggle("ativo", !ehUnitario);
      document.getElementById("painel-tx-unitario").classList.toggle("oculto", !ehUnitario);
      document.getElementById("painel-tx-unitario").classList.toggle("ativa", ehUnitario);
      document.getElementById("painel-tx-lote").classList.toggle("oculto", ehUnitario);
      document.getElementById("painel-tx-lote").classList.toggle("ativa", !ehUnitario);
    }

    _ligarEventosUI() {
      document.querySelectorAll("#nav-abas .nav-item").forEach((btn) => {
        btn.addEventListener("click", () => this._ativarAba(btn.dataset.aba));
      });

      document.getElementById("btn-nav-treinar").addEventListener("click", () => {
        this._ativarAba("aba-visao-geral");
        const el = document.getElementById("btn-treinar");
        if (el) el.focus();
      });

      document.getElementById("btn-topo-atualizar").addEventListener("click", () => {
        if (!this._cliente.enviar("obter_estado", {})) {
          this._cliente.conectar();
        }
      });

      document.getElementById("btn-modo-unitario").addEventListener("click", () => {
        this._alternarModoTeste("unitario");
      });
      document.getElementById("btn-modo-lote").addEventListener("click", () => {
        this._alternarModoTeste("lote");
      });

      const btnPop = document.getElementById("btn-popover-ws");
      const popover = document.getElementById("popover-ws");
      const btnFecharPop = document.getElementById("btn-fechar-popover");
      btnPop.addEventListener("click", () => {
        const oculto = popover.classList.toggle("oculto");
        btnPop.setAttribute("aria-expanded", String(!oculto));
      });
      btnFecharPop.addEventListener("click", () => {
        popover.classList.add("oculto");
        btnPop.setAttribute("aria-expanded", "false");
      });

      const inputUrl = document.getElementById("input-ws-url");
      const badgeModo = document.getElementById("ws-modo-badge");
      document.getElementById("btn-usar-proxy").addEventListener("click", () => {
        const url = this._urlProxyAtual();
        inputUrl.value = url;
        badgeModo.textContent = "Proxy (/ws)";
        this._cliente.conectar(url);
      });
      document.getElementById("btn-usar-local").addEventListener("click", () => {
        const url = `ws://${this._config.host_local_padrao}:${this._config.porta_ws_padrao}`;
        inputUrl.value = url;
        badgeModo.textContent = "Localhost";
        this._cliente.conectar(url);
      });
      document.getElementById("btn-usar-remoto").addEventListener("click", () => {
        const url = `ws://${this._config.ip_remoto_padrao}:${this._config.porta_ws_padrao}`;
        inputUrl.value = url;
        badgeModo.textContent = "Remoto";
        this._cliente.conectar(url);
      });
      document.getElementById("btn-reconectar-ws").addEventListener("click", () => {
        const url = inputUrl.value.trim();
        if (!url.startsWith("ws://") && !url.startsWith("wss://")) {
          this._toast("URL inválida (use ws:// ou wss://).", "erro");
          return;
        }
        badgeModo.textContent = url.endsWith("/ws")
          ? "Proxy (/ws)"
          : url.includes("127.0.0.1") || url.includes("localhost")
            ? "Localhost"
            : "Remoto";
        this._cliente.conectar(url);
        popover.classList.add("oculto");
        btnPop.setAttribute("aria-expanded", "false");
      });

      document.getElementById("btn-treinar").addEventListener("click", () => {
        const estrategia = document.getElementById("select-estrategia").value;
        const criterio = document.getElementById("select-criterio").value;
        if (
          !this._cliente.enviar("treinar_motores", {
            estrategia_desbalanceamento: estrategia,
            criterio_calibracao: criterio,
          })
        ) {
          this._toast("Sem ligação WebSocket.", "erro");
        }
      });

      document.getElementById("btn-sim-iniciar").addEventListener("click", () => {
        const tamanho = Number(document.getElementById("input-tamanho-lote").value) || 500;
        const intervalo = Number(document.getElementById("input-intervalo-ms").value);
        this._seriesSimulacao = [];
        this._cliente.enviar("iniciar_simulacao", {
          tamanho_lote: tamanho,
          intervalo_ms: Number.isNaN(intervalo) ? 200 : intervalo,
        });
      });
      document.getElementById("btn-sim-pausar").addEventListener("click", () => {
        this._cliente.enviar("pausar_simulacao", {});
      });
      document.getElementById("btn-sim-retomar").addEventListener("click", () => {
        this._cliente.enviar("retomar_simulacao", {});
      });
      document.getElementById("btn-sim-avancar").addEventListener("click", () => {
        const tamanho = Number(document.getElementById("input-tamanho-lote").value) || 500;
        this._cliente.enviar("avancar_lote", { tamanho_lote: tamanho });
      });
      document.getElementById("btn-sim-reiniciar").addEventListener("click", () => {
        this._seriesSimulacao = [];
        this._cliente.enviar("reiniciar_simulacao", {});
        this._graficos.atualizarSeriesSimulacao([]);
        this._graficos.atualizarAcoesComparativo(null);
        this._graficos.atualizarDisparosSas({});
        this._renderizarAmostraAlertas([]);
      });

      document.getElementById("btn-imp-xgb").addEventListener("click", () => {
        this._selecionarModeloImportancia("xgboost");
      });
      document.getElementById("btn-imp-rf").addEventListener("click", () => {
        this._selecionarModeloImportancia("random_forest");
      });

      document.getElementById("btn-sortear-aleatoria").addEventListener("click", () => {
        this._solicitarSorteio("aleatoria");
      });
      document.getElementById("btn-sortear-legitima").addEventListener("click", () => {
        this._solicitarSorteio("legitima");
      });
      document.getElementById("btn-sortear-fraude").addEventListener("click", () => {
        this._solicitarSorteio("fraude");
      });

      document.getElementById("form-avaliar-tx").addEventListener("submit", (e) => {
        e.preventDefault();
        const transacao = this._lerFormularioTransacao();
        const registrar = document.getElementById("chk-auditoria-unitaria").checked;
        if (!this._cliente.enviar("avaliar_transacao", { transacao, registrar_auditoria: registrar })) {
          this._toast("Sem ligação WebSocket.", "erro");
        }
      });

      document.getElementById("btn-limpar-tx").addEventListener("click", () => {
        document.getElementById("input-tx-Time").value = "0";
        document.getElementById("input-tx-Amount").value = "0";
        for (let i = 1; i <= 28; i += 1) {
          document.getElementById(`input-tx-V${i}`).value = "0";
        }
        document.getElementById("banner-sorteio").classList.add("oculto");
        document.getElementById("grid-vereditos-unitario").innerHTML = "";
      });

      document.getElementById("input-arquivo-lote").addEventListener("change", (e) => {
        this._carregarArquivoLote(e.target.files[0]);
      });

      document.getElementById("btn-avaliar-lote").addEventListener("click", () => {
        this._submeterLoteManual();
      });

      document.getElementById("btn-limpar-lote").addEventListener("click", () => {
        document.getElementById("input-arquivo-lote").value = "";
        document.getElementById("textarea-lote-json").value = "";
        document.getElementById("painel-resultado-lote").classList.add("oculto");
      });

      document.getElementById("btn-atualizar-auditoria").addEventListener("click", () => {
        this._paginaAuditoria = 1;
        this._solicitarAuditoria();
      });
      document.getElementById("select-execucao-id").addEventListener("change", (e) => {
        this._execucaoAuditoriaAtual = e.target.value ? Number(e.target.value) : null;
        this._paginaAuditoria = 1;
        this._solicitarAuditoria();
      });
      document.getElementById("select-tamanho-pagina").addEventListener("change", (e) => {
        this._tamanhoPaginaAuditoria = Number(e.target.value) || 50;
        this._paginaAuditoria = 1;
        this._solicitarAuditoria();
      });
      document.getElementById("chk-apenas-alertas").addEventListener("change", () => {
        this._paginaAuditoria = 1;
        this._solicitarAuditoria();
      });
      document.getElementById("btn-pagina-anterior").addEventListener("click", () => {
        if (this._paginaAuditoria > 1) {
          this._paginaAuditoria -= 1;
          this._solicitarAuditoria();
        }
      });
      document.getElementById("btn-pagina-proxima").addEventListener("click", () => {
        const totalPags = Math.max(1, Math.ceil(this._totalAuditoria / this._tamanhoPaginaAuditoria));
        if (this._paginaAuditoria < totalPags) {
          this._paginaAuditoria += 1;
          this._solicitarAuditoria();
        }
      });
    }

    _ligarEventosWS() {
      this._cliente.aoMudarStatus((estado) => {
        const ponto = document.getElementById("indicador-ws-ponto");
        const texto = document.getElementById("texto-ws-status");
        ponto.className = "ws-dot";
        if (estado === "conectado") {
          ponto.classList.add("conectado");
          texto.textContent = "Conectado";
        } else if (estado === "conectando") {
          ponto.classList.add("conectando");
          texto.textContent = "Conectando...";
        } else if (estado === "erro") {
          ponto.classList.add("erro");
          texto.textContent = "Sem ligação";
        } else {
          texto.textContent = "Desconectado";
        }
      });

      this._cliente.aoEvento("estado_inicial", (dados) => {
        this._aplicarEstadoInicial(dados);
      });

      this._cliente.aoEvento("treino_iniciado", () => {
        this._atualizarStatusMotores("treinando");
        this._atualizarProgressoTreino({
          etapa: "dados",
          percentual: 0,
          mensagem: "Iniciando...",
        });
      });

      this._cliente.aoEvento("progresso_treino", (dados) => {
        this._atualizarProgressoTreino(dados);
      });

      this._cliente.aoEvento("treino_concluido", (dados) => {
        this._atualizarStatusMotores("pronto");
        this._atualizarProgressoTreino({
          etapa: "concluido",
          percentual: 100,
          mensagem: `Concluído em ${dados.duracao_segundos}s`,
        });
        document.getElementById("detalhe-ultimo-treino").textContent =
          `Último treino: ${dados.duracao_segundos}s`;
        this._renderizarResumoBase(dados.resumo_base);
        this._renderizarEstratificacao(dados.resumo_estratificacao);
        this._renderizarPoliticasSas(dados.politicas_sas);
        this._renderizarModelosMl(dados.modelos_ml);
        this._toast(`Treino concluído (${dados.duracao_segundos}s)`, "sucesso");
      });

      this._cliente.aoEvento("estado_simulacao", (dados) => {
        this._renderizarEstadoSimulacao(dados);
      });

      this._cliente.aoEvento("lote_simulacao", (dados) => {
        if (dados.ponto_serie) {
          this._seriesSimulacao.push(dados.ponto_serie);
          this._graficos.atualizarSeriesSimulacao(this._seriesSimulacao);
        }
        this._renderizarEstadoSimulacao(dados);
        this._renderizarAmostraAlertas(dados.amostra_alertas || []);
      });

      this._cliente.aoEvento("simulacao_concluida", (dados) => {
        this._toast(`Simulação concluída (${fmtInt(dados.total_processadas)})`, "sucesso");
        this._renderizarComparativoSistemas(dados.metricas, dados.latencia_media_ms, dados.acoes);
        this._renderizarMatrizes(dados.metricas);
        this._renderizarStatusSimBadge("concluida");
      });

      this._cliente.aoEvento("transacao_sorteada", (dados) => {
        this._preencherTransacaoSorteada(dados);
      });

      this._cliente.aoEvento("resultado_transacao", (dados) => {
        this._renderizarVereditosUnitarios(dados);
        if (dados.execucao_id) {
          this._toast(`Registado (#${dados.execucao_id})`, "sucesso");
        }
      });

      this._cliente.aoEvento("resultado_lote", (dados) => {
        this._renderizarResultadoLote(dados);
        if (dados.execucao_id) {
          this._toast(`Lote registado (#${dados.execucao_id})`, "sucesso");
        }
      });

      this._cliente.aoEvento("auditoria_dados", (dados) => {
        this._renderizarAuditoria(dados);
      });

      this._cliente.aoEvento("erro", (dados) => {
        this._toast(dados.mensagem || "Erro no backend.", "erro");
      });
    }

    _aplicarEstadoInicial(dados) {
      this._atualizarStatusMotores(dados.status || "aguardando_treino");
      this._renderizarResumoBase(dados.resumo_base);
      this._renderizarEstratificacao(dados.resumo_estratificacao);
      this._renderizarPoliticasSas(dados.politicas_sas);
      this._renderizarModelosMl(dados.modelos_ml);
      if (dados.progresso_treino) {
        this._atualizarProgressoTreino(dados.progresso_treino);
      } else if (dados.status === "pronto") {
        document.getElementById("detalhe-ultimo-treino").textContent = "Cache carregado.";
      }
      if (dados.simulacao) {
        this._renderizarEstadoSimulacao(dados.simulacao);
      }
      this._atualizarSelectExecucoes(dados.execucoes_recentes || [], this._execucaoAuditoriaAtual);
    }

    _atualizarStatusMotores(status) {
      const badge = document.getElementById("badge-status-motores");
      const btnTreinar = document.getElementById("btn-treinar");
      const railDot = document.getElementById("rail-status-ponto");
      const railTxt = document.getElementById("rail-status-texto");

      badge.className = "badge";
      railDot.className = "ws-dot";
      if (status === "pronto") {
        badge.classList.add("badge-approve");
        badge.textContent = "Prontos";
        railDot.classList.add("conectado");
        railTxt.textContent = "Motores prontos";
        btnTreinar.disabled = false;
      } else if (status === "treinando") {
        badge.classList.add("badge-blue");
        badge.textContent = "Treinando";
        railDot.classList.add("conectando");
        railTxt.textContent = "Treinando...";
        btnTreinar.disabled = true;
      } else {
        badge.classList.add("badge-alert");
        badge.textContent = "Aguardando treino";
        railDot.classList.add("conectando");
        railTxt.textContent = "Aguardando treino";
        btnTreinar.disabled = false;
      }
    }

    _renderizarResumoBase(resumo) {
      if (!resumo) return;
      document.getElementById("kpi-total-base").textContent = fmtInt(resumo.total_registros);
      document.getElementById("kpi-fraudes-base").textContent = fmtInt(resumo.total_fraudes);
      document.getElementById("kpi-pct-fraudes").textContent =
        `${Number(resumo.percentual_fraudes).toFixed(4)}%`;
      document.getElementById("kpi-integridade-base").textContent =
        `${resumo.total_nulos} / ${resumo.total_infinitos}`;
      document.getElementById("kpi-duracao-base").textContent =
        `${Number(resumo.duracao_horas).toFixed(1)} h`;
    }

    _renderizarEstratificacao(resumo) {
      this._graficos.atualizarEstratificacao(resumo);
      const box = document.getElementById("resumo-estratificacao-texto");
      if (!resumo || !resumo.treino || !resumo.teste) {
        box.textContent = "";
        return;
      }
      box.textContent =
        `Treino: ${fmtInt(resumo.treino.total)} (${fmtInt(resumo.treino.fraudes)} fraudes) · ` +
        `Teste: ${fmtInt(resumo.teste.total)} (${fmtInt(resumo.teste.fraudes)} fraudes) · ` +
        `Semente ${resumo.semente_aleatoria}`;
    }

    _atualizarProgressoTreino(prog) {
      const pct = Math.max(0, Math.min(100, Number(prog.percentual) || 0));
      document.getElementById("status-treino-texto").textContent = prog.mensagem || "";
      document.getElementById("pct-treino-texto").textContent = `${pct}%`;
      const barra = document.getElementById("barra-treino-progresso");
      barra.style.width = `${pct}%`;
      barra.classList.toggle("concluida", pct >= 100);

      const idxAtual = ORDEM_ETAPAS.indexOf(prog.etapa);
      document.querySelectorAll("#etapas-treino .step-chip").forEach((chip) => {
        const idxChip = ORDEM_ETAPAS.indexOf(chip.dataset.etapa);
        chip.classList.remove("ativa", "concluida");
        if (prog.etapa === "concluido" || (idxAtual >= 0 && idxChip < idxAtual)) {
          chip.classList.add("concluida");
        } else if (idxAtual === idxChip) {
          chip.classList.add("ativa");
        }
      });
    }

    _renderizarStatusSimBadge(status) {
      const badge = document.getElementById("badge-sim-status");
      const rotulos = {
        ociosa: ["Ociosa", "badge-neutral"],
        executando: ["Em execução", "badge-blue"],
        pausada: ["Pausada", "badge-alert"],
        concluida: ["Concluída", "badge-approve"],
      };
      const [txt, cls] = rotulos[status] || [status || "Ociosa", "badge-neutral"];
      badge.className = `badge ${cls}`;
      badge.textContent = txt;

      document.getElementById("btn-sim-pausar").disabled = status !== "executando";
      document.getElementById("btn-sim-retomar").disabled = status !== "pausada";
      document.getElementById("btn-sim-avancar").disabled =
        status === "executando" || status === "concluida";
    }

    _renderizarEstadoSimulacao(dados) {
      this._renderizarStatusSimBadge(dados.status);
      const proc = dados.processadas || 0;
      const tot = dados.total_teste || 0;
      const pct = Number(dados.percentual || 0);
      document.getElementById("texto-sim-lote").textContent =
        `Lote ${fmtInt(dados.numero_lote || 0)}`;
      document.getElementById("texto-sim-progresso").textContent =
        `${fmtInt(proc)} / ${fmtInt(tot)} (${pct.toFixed(2)}%)`;
      const barra = document.getElementById("barra-sim-progresso");
      barra.style.width = `${Math.max(0, Math.min(100, pct))}%`;
      barra.classList.toggle("concluida", dados.status === "concluida");

      if (dados.metricas) {
        this._renderizarComparativoSistemas(
          dados.metricas,
          dados.latencia_media_ms,
          dados.acoes
        );
        this._renderizarMatrizes(dados.metricas);
      }
      if (dados.acoes) {
        this._graficos.atualizarAcoesComparativo(dados.acoes);
      }
      if (dados.disparos_sas_por_regra) {
        this._graficos.atualizarDisparosSas(dados.disparos_sas_por_regra);
      }
    }

    _renderizarComparativoSistemas(metricas, latencias, acoes) {
      const container = document.getElementById("faixa-comparativa-sistemas");
      if (!metricas || !metricas.motor_sas) return;
      const fpSas = metricas.motor_sas.matriz_confusao
        ? metricas.motor_sas.matriz_confusao.fp
        : 0;

      container.innerHTML = ["motor_sas", "xgboost", "random_forest"]
        .map((chave) => {
          const m = metricas[chave];
          if (!m) return "";
          const fp = m.matriz_confusao ? m.matriz_confusao.fp : 0;
          const lat =
            latencias && latencias[chave] !== undefined
              ? `${Number(latencias[chave]).toFixed(3)} ms`
              : "—";
          const totalAlertas =
            acoes && acoes[chave] ? acoes[chave].ALERT + acoes[chave].BLOCK : 0;
          let deltaHtml = "";
          if (chave !== "motor_sas" && fpSas > 0) {
            const pctRed = ((fpSas - fp) / fpSas) * 100;
            const sinal =
              pctRed >= 0
                ? `-${pctRed.toFixed(1)}%`
                : `+${Math.abs(pctRed).toFixed(1)}%`;
            deltaHtml = `<div class="fp-delta">FP vs. SAS: <strong>${sinal}</strong> (${fmtInt(fp)} / ${fmtInt(fpSas)})</div>`;
          }
          return `
            <div class="system-panel">
              <div class="system-head">
                <span class="system-title"><span class="legend-dot ${CLASSES_SISTEMAS[chave]}"></span>${NOMES_SISTEMAS[chave]}</span>
                <span class="meta-inline">${fmtInt(totalAlertas)} · ${lat}</span>
              </div>
              <div class="system-kpis">
                <div><span>FPR</span><strong>${fmtPct(m.fpr, 3)}</strong></div>
                <div><span>Precisão</span><strong>${fmtPct(m.precisao, 2)}</strong></div>
                <div><span>Recall</span><strong>${fmtPct(m.recall, 2)}</strong></div>
              </div>
              ${deltaHtml}
            </div>
          `;
        })
        .join("");
    }

    _renderizarMatrizes(metricas) {
      const container = document.getElementById("grid-matrizes-confusao");
      if (!metricas) return;
      container.innerHTML = ["motor_sas", "xgboost", "random_forest"]
        .map((chave) => {
          const m = metricas[chave];
          if (!m || !m.matriz_confusao) return "";
          const mc = m.matriz_confusao;
          return `
            <div class="panel">
              <div class="panel-head">
                <span class="system-title"><span class="legend-dot ${CLASSES_SISTEMAS[chave]}"></span>${NOMES_SISTEMAS[chave]}</span>
                <span class="meta-inline">F1 ${fmtPct(m.f1_score, 2)}</span>
              </div>
              <div class="matrix-grid">
                <div class="matrix-cell matrix-tp"><span>TP</span><strong>${fmtInt(mc.tp)}</strong></div>
                <div class="matrix-cell matrix-fp"><span>FP</span><strong>${fmtInt(mc.fp)}</strong></div>
                <div class="matrix-cell matrix-fn"><span>FN</span><strong>${fmtInt(mc.fn)}</strong></div>
                <div class="matrix-cell matrix-tn"><span>TN</span><strong>${fmtInt(mc.tn)}</strong></div>
              </div>
              <div class="matrix-foot">
                <span>ROC-AUC ${m.roc_auc !== null ? fmtNum(m.roc_auc, 4) : "—"}</span>
                <span>PR-AUC ${m.pr_auc !== null ? fmtNum(m.pr_auc, 4) : "—"}</span>
              </div>
            </div>
          `;
        })
        .join("");
    }

    _renderizarAmostraAlertas(lista) {
      const tbody = document.getElementById("tbody-amostra-alertas");
      if (!lista || lista.length === 0) {
        tbody.innerHTML = `<tr><td colspan="9" class="table-empty">Sem alertas.</td></tr>`;
        return;
      }
      tbody.innerHTML = lista
        .map(
          (a) => `
          <tr>
            <td class="mono">${fmtInt(a.indice_teste)}</td>
            <td>${Number(a.montante).toFixed(2)}</td>
            <td>${a.classe_real === 1 ? '<span class="badge badge-block">1</span>' : '<span class="badge badge-neutral">0</span>'}</td>
            <td>${badgeAcao(a.motor_sas)}</td>
            <td class="mono">${escaparHtml(a.sas_regra_principal || "—")}</td>
            <td>${badgeAcao(a.xgboost)}</td>
            <td class="mono">${fmtPct(a.xgb_prob, 2)}</td>
            <td>${badgeAcao(a.random_forest)}</td>
            <td class="mono">${fmtPct(a.rf_prob, 2)}</td>
          </tr>
        `
        )
        .join("");
    }

    _renderizarPoliticasSas(politica) {
      const meta = document.getElementById("meta-politica-sas");
      const tbody = document.getElementById("tbody-regras-sas");
      if (!politica || !politica.regras) {
        meta.textContent = "—";
        tbody.innerHTML = `<tr><td colspan="5" class="table-empty">Sem política carregada.</td></tr>`;
        return;
      }
      meta.textContent = `v${politica.versao} · ${fmtInt(politica.total_treino)} treino (${fmtInt(politica.fraudes_treino)} fraudes)`;
      tbody.innerHTML = politica.regras
        .map(
          (r) => `
          <tr>
            <td class="mono">${escaparHtml(r.codigo)}</td>
            <td><strong>${escaparHtml(r.nome)}</strong></td>
            <td>${badgeAcao(r.acao)}</td>
            <td>P${escaparHtml(r.prioridade)}</td>
            <td>${escaparHtml(r.condicao)}</td>
          </tr>
        `
        )
        .join("");
    }

    _renderizarModelosMl(modelosMl) {
      this._modelosMl = modelosMl;
      const grid = document.getElementById("grid-modelos-ml");
      if (!modelosMl || !modelosMl.modelos) {
        grid.innerHTML = `<div class="empty-state" style="grid-column: 1 / -1;">Sem modelos carregados.</div>`;
        this._graficos.atualizarImportancias(this._modeloImportanciaAtivo, []);
        return;
      }
      const ordem = ["xgboost", "random_forest"].filter((k) => modelosMl.modelos[k]);
      grid.innerHTML = ordem
        .map((nome) => {
          const m = modelosMl.modelos[nome];
          const mv = m.metricas_validacao || {};
          const mb = m.metricas_bloqueio_validacao || {};
          return `
            <div class="panel">
              <div class="panel-head">
                <span class="system-title"><span class="legend-dot ${CLASSES_SISTEMAS[nome] || "xgb"}"></span>${NOMES_SISTEMAS[nome] || escaparHtml(nome)}</span>
                ${nome === modelosMl.modelo_principal ? '<span class="badge badge-blue">Principal</span>' : '<span class="badge badge-neutral">Comparador</span>'}
              </div>
              <div class="kv-table">
                <div class="kv-row"><span>Limiar ALERT</span><strong class="mono">${fmtNum(m.limiar_alerta, 6)}</strong></div>
                <div class="kv-row"><span>Limiar BLOCK</span><strong class="mono">${fmtNum(m.limiar_bloqueio, 6)}</strong></div>
                <div class="kv-row"><span>FPR validação</span><strong>${fmtPct(mv.fpr, 3)}</strong></div>
                <div class="kv-row"><span>Recall / Precisão</span><strong>${fmtPct(mv.recall, 1)} / ${fmtPct(mv.precisao, 1)}</strong></div>
                <div class="kv-row"><span>ROC-AUC / PR-AUC</span><strong>${fmtNum(mv.roc_auc, 4)} / ${fmtNum(mv.pr_auc, 4)}</strong></div>
                <div class="kv-row"><span>BLOCK (Prec. / F1)</span><strong>${fmtPct(mb.precisao, 1)} / ${fmtPct(mb.f1_score, 1)}</strong></div>
                <div class="kv-row"><span>Desbalanceamento</span><strong>${escaparHtml(m.estrategia_desbalanceamento)}</strong></div>
                <div class="kv-row"><span>Calibração</span><strong>${escaparHtml(m.criterio_calibracao)}</strong></div>
              </div>
              <details class="details-clean">
                <summary>Hiperparâmetros</summary>
                <pre class="hyper-pre">${escaparHtml(JSON.stringify(m.hiperparametros || {}, null, 2))}</pre>
              </details>
            </div>
          `;
        })
        .join("");

      this._selecionarModeloImportancia(this._modeloImportanciaAtivo);
    }

    _selecionarModeloImportancia(nome) {
      this._modeloImportanciaAtivo = nome;
      document.getElementById("btn-imp-xgb").classList.toggle("ativo", nome === "xgboost");
      document.getElementById("btn-imp-rf").classList.toggle("ativo", nome === "random_forest");
      const meta =
        this._modelosMl && this._modelosMl.modelos
          ? this._modelosMl.modelos[nome]
          : null;
      this._graficos.atualizarImportancias(nome, meta ? meta.importancias_top : []);
    }

    _solicitarSorteio(tipo) {
      const revelar = document.getElementById("chk-revelar-classe").checked;
      if (!this._cliente.enviar("sortear_transacao_teste", { tipo, revelar_classe: revelar })) {
        this._toast("Sem ligação WebSocket.", "erro");
      }
    }

    _preencherTransacaoSorteada(dados) {
      const tx = dados.transacao || {};
      if (tx.Time !== undefined) document.getElementById("input-tx-Time").value = tx.Time;
      if (tx.Amount !== undefined) document.getElementById("input-tx-Amount").value = tx.Amount;
      for (let i = 1; i <= 28; i += 1) {
        const chave = `V${i}`;
        if (tx[chave] !== undefined) {
          document.getElementById(`input-tx-${chave}`).value = tx[chave];
        }
      }
      const banner = document.getElementById("banner-sorteio");
      banner.classList.remove("oculto");
      const classeTxt =
        dados.classe_real === 1
          ? "Fraude (1)"
          : dados.classe_real === 0
            ? "Legítima (0)"
            : "oculta";
      banner.textContent = `#${fmtInt(dados.indice_teste)} · Montante ${Number(tx.Amount || 0).toFixed(2)} · Classe real: ${classeTxt}`;
    }

    _lerFormularioTransacao() {
      const tx = {
        Time: Number(document.getElementById("input-tx-Time").value) || 0,
        Amount: Number(document.getElementById("input-tx-Amount").value) || 0,
      };
      for (let i = 1; i <= 28; i += 1) {
        const chave = `V${i}`;
        tx[chave] = Number(document.getElementById(`input-tx-${chave}`).value) || 0;
      }
      return tx;
    }

    _renderizarVereditosUnitarios(dados) {
      const grid = document.getElementById("grid-vereditos-unitario");
      const sas = dados.motor_sas;
      const xgb = dados.xgboost;
      const rf = dados.random_forest;

      const cardSas = `
        <div class="system-panel">
          <div class="system-head">
            <span class="system-title"><span class="legend-dot sas"></span>Motor SAS</span>
            ${badgeAcao(sas.acao)}
          </div>
          <div class="meta-inline">${Number(sas.latencia_ms).toFixed(4)} ms · ${escaparHtml(sas.regra_principal || "sem disparo")}</div>
          ${
            sas.detalhes && sas.detalhes.length > 0
              ? `<ul class="reasons-list">${sas.detalhes
                  .map((d) => `<li><span class="mono">${escaparHtml(d.codigo)}</span>: ${escaparHtml(d.motivo)}</li>`)
                  .join("")}</ul>`
              : ""
          }
        </div>
      `;

      const cardMl = (titulo, cls, cor, item) => {
        const pctProb = Math.max(0, Math.min(100, Number(item.probabilidade) * 100));
        const pctAlerta = Math.max(0, Math.min(100, Number(item.limiar_alerta) * 100));
        const pctBlock = Math.max(0, Math.min(100, Number(item.limiar_bloqueio) * 100));
        return `
          <div class="system-panel">
            <div class="system-head">
              <span class="system-title"><span class="legend-dot ${cls}"></span>${titulo}</span>
              ${badgeAcao(item.acao)}
            </div>
            <div style="font-size:20px;font-weight:400;">${fmtPct(item.probabilidade, 4)}</div>
            <div class="prob-bar">
              <div class="prob-bar-fill" style="width:${pctProb}%;background:${cor};"></div>
              <div class="prob-bar-mark" style="left:${pctAlerta}%;" title="ALERT ${item.limiar_alerta}"></div>
              <div class="prob-bar-mark" style="left:${pctBlock}%;background:#d93025;" title="BLOCK ${item.limiar_bloqueio}"></div>
            </div>
            <div class="meta-inline">ALERT ${fmtNum(item.limiar_alerta, 4)} · BLOCK ${fmtNum(item.limiar_bloqueio, 4)} · ${Number(item.latencia_ms).toFixed(4)} ms</div>
          </div>
        `;
      };

      grid.innerHTML =
        cardSas +
        cardMl("XGBoost", "xgb", "#0b57d0", xgb) +
        cardMl("Random Forest", "rf", "#188038", rf);
    }

    _carregarArquivoLote(arquivo) {
      if (!arquivo) return;
      const reader = new FileReader();
      reader.onload = () => {
        const texto = String(reader.result || "").trim();
        if (arquivo.name.toLowerCase().endsWith(".csv")) {
          try {
            const lista = this._parseCsvTransacoes(texto);
            document.getElementById("textarea-lote-json").value = JSON.stringify(lista, null, 2);
            this._toast(`${lista.length} linhas carregadas.`, "sucesso");
          } catch (err) {
            this._toast(err.message, "erro");
          }
        } else {
          document.getElementById("textarea-lote-json").value = texto;
        }
      };
      reader.readAsText(arquivo, "utf-8");
    }

    _parseCsvTransacoes(texto) {
      const linhas = texto.split(/\r?\n/).filter((l) => l.trim().length > 0);
      if (linhas.length < 2) throw new Error("CSV inválido.");
      const sep = linhas[0].includes(";") ? ";" : ",";
      const cab = linhas[0].split(sep).map((c) => c.trim().replace(/^"|"$/g, ""));
      const itens = [];
      for (let i = 1; i < linhas.length; i += 1) {
        const vals = linhas[i].split(sep);
        if (vals.length !== cab.length) continue;
        const obj = {};
        cab.forEach((col, idx) => {
          if (col === "Class") return;
          obj[col] = Number(vals[idx].trim());
        });
        itens.push(obj);
      }
      if (itens.length === 0) throw new Error("CSV sem linhas válidas.");
      return itens;
    }

    _submeterLoteManual() {
      const bruto = document.getElementById("textarea-lote-json").value.trim();
      if (!bruto) {
        this._toast("Informe JSON ou carregue um ficheiro.", "erro");
        return;
      }
      let transacoes;
      try {
        transacoes = JSON.parse(bruto);
      } catch (_err) {
        this._toast("JSON inválido.", "erro");
        return;
      }
      if (!Array.isArray(transacoes) || transacoes.length === 0) {
        this._toast("Informe uma lista não vazia.", "erro");
        return;
      }
      const registrar = document.getElementById("chk-auditoria-lote").checked;
      if (!this._cliente.enviar("avaliar_lote", { transacoes, registrar_auditoria: registrar })) {
        this._toast("Sem ligação WebSocket.", "erro");
      }
    }

    _renderizarResultadoLote(dados) {
      document.getElementById("painel-resultado-lote").classList.remove("oculto");
      const resumo = document.getElementById("resumo-lote-sistemas");
      resumo.innerHTML = ["motor_sas", "xgboost", "random_forest"]
        .map((chave) => {
          const item = dados.resumo[chave];
          if (!item) return "";
          const ac = item.acoes || {};
          return `
            <div class="system-panel">
              <div class="system-head">
                <span class="system-title"><span class="legend-dot ${CLASSES_SISTEMAS[chave]}"></span>${NOMES_SISTEMAS[chave]}</span>
                <span class="meta-inline">${Number(item.latencia_media_ms).toFixed(4)} ms</span>
              </div>
              <div class="system-kpis">
                <div><span>APPROVE</span><strong>${fmtInt(ac.APPROVE)}</strong></div>
                <div><span>ALERT</span><strong>${fmtInt(ac.ALERT)}</strong></div>
                <div><span>BLOCK</span><strong>${fmtInt(ac.BLOCK)}</strong></div>
              </div>
            </div>
          `;
        })
        .join("");

      const aviso = document.getElementById("aviso-lote-truncado");
      if (dados.itens_truncados) {
        aviso.classList.remove("oculto");
        aviso.textContent = `Total ${fmtInt(dados.total)} · exibindo ${(dados.itens || []).length} primeiros registos.`;
      } else {
        aviso.classList.add("oculto");
      }

      document.getElementById("tbody-resultado-lote").innerHTML = (dados.itens || [])
        .map(
          (item) => `
          <tr>
            <td class="mono">${fmtInt(item.indice)}</td>
            <td>${Number(item.montante).toFixed(2)}</td>
            <td>${badgeAcao(item.motor_sas.acao)}</td>
            <td class="mono">${escaparHtml(item.motor_sas.regra_principal || "—")}</td>
            <td>${badgeAcao(item.xgboost.acao)}</td>
            <td class="mono">${fmtPct(item.xgboost.probabilidade, 2)}</td>
            <td>${badgeAcao(item.random_forest.acao)}</td>
            <td class="mono">${fmtPct(item.random_forest.probabilidade, 2)}</td>
          </tr>
        `
        )
        .join("");
    }

    _solicitarAuditoria() {
      const apenasAlertas = document.getElementById("chk-apenas-alertas").checked;
      this._cliente.enviar("obter_auditoria", {
        execucao_id: this._execucaoAuditoriaAtual,
        pagina: this._paginaAuditoria,
        tamanho_pagina: this._tamanhoPaginaAuditoria,
        apenas_alertas: apenasAlertas,
      });
    }

    _atualizarSelectExecucoes(execucoes, selecionada) {
      const sel = document.getElementById("select-execucao-id");
      if (!sel) return;
      if (!execucoes || execucoes.length === 0) {
        sel.innerHTML = '<option value="">Nenhuma execução</option>';
        return;
      }
      sel.innerHTML = execucoes
        .map((ex) => {
          const mark = selecionada && Number(ex.id) === Number(selecionada) ? " selected" : "";
          return `<option value="${ex.id}"${mark}>#${ex.id} · ${escaparHtml(ex.tipo)} (${escaparHtml(ex.status)}, ${fmtInt(ex.total_processadas)})</option>`;
        })
        .join("");
    }

    _renderizarAuditoria(dados) {
      this._execucaoAuditoriaAtual = dados.execucao_id;
      this._atualizarSelectExecucoes(dados.execucoes || [], dados.execucao_id);

      const tbodyMet = document.getElementById("tbody-metricas-auditoria");
      const mets = dados.metricas_motores || [];
      if (mets.length === 0) {
        tbodyMet.innerHTML = `<tr><td colspan="9" class="table-empty">Sem métricas.</td></tr>`;
      } else {
        tbodyMet.innerHTML = mets
          .map(
            (m) => `
            <tr>
              <td>${NOMES_SISTEMAS[m.motor] || escaparHtml(m.motor)}</td>
              <td>${fmtInt(m.tp)}</td>
              <td>${fmtInt(m.fp)}</td>
              <td>${fmtPct(m.fpr, 3)}</td>
              <td>${fmtPct(m.precisao, 2)}</td>
              <td>${fmtPct(m.recall, 2)}</td>
              <td>${fmtPct(m.f1_score, 2)}</td>
              <td>${m.roc_auc !== null ? fmtNum(m.roc_auc, 4) : "—"}</td>
              <td>${m.pr_auc !== null ? fmtNum(m.pr_auc, 4) : "—"}</td>
            </tr>
          `
          )
          .join("");
      }

      this._graficos.atualizarAuditoriaRegras(dados.disparos_por_regra || []);

      const av = dados.avaliacoes || { pagina: 1, tamanho_pagina: 50, total: 0, itens: [] };
      this._paginaAuditoria = av.pagina || 1;
      this._tamanhoPaginaAuditoria = av.tamanho_pagina || 50;
      this._totalAuditoria = av.total || 0;

      document.getElementById("texto-auditoria-total").textContent =
        `${fmtInt(this._totalAuditoria)} registos`;
      const totalPags = Math.max(1, Math.ceil(this._totalAuditoria / this._tamanhoPaginaAuditoria));
      document.getElementById("texto-pagina-atual").textContent =
        `Página ${this._paginaAuditoria} de ${totalPags}`;
      document.getElementById("btn-pagina-anterior").disabled = this._paginaAuditoria <= 1;
      document.getElementById("btn-pagina-proxima").disabled = this._paginaAuditoria >= totalPags;

      const tbodyAv = document.getElementById("tbody-auditoria-avaliacoes");
      if (!av.itens || av.itens.length === 0) {
        tbodyAv.innerHTML = `<tr><td colspan="10" class="table-empty">Sem registos.</td></tr>`;
        return;
      }
      tbodyAv.innerHTML = av.itens
        .map(
          (row) => `
          <tr>
            <td class="mono">${row.id}</td>
            <td class="mono">${row.indice_teste !== null ? fmtInt(row.indice_teste) : "—"}</td>
            <td>${Number(row.montante).toFixed(2)}</td>
            <td>${row.classe_real === 1 ? '<span class="badge badge-block">1</span>' : row.classe_real === 0 ? '<span class="badge badge-neutral">0</span>' : "—"}</td>
            <td>${badgeAcao(row.sas_acao)}</td>
            <td class="mono">${escaparHtml(row.sas_regra_principal || "—")}</td>
            <td>${row.ml_decisao === 1 ? '<span class="badge badge-alert">ALERT/BLOCK</span>' : '<span class="badge badge-approve">APPROVE</span>'}</td>
            <td class="mono">${fmtPct(row.ml_probabilidade, 2)}</td>
            <td class="mono">${Number(row.sas_latencia_ms).toFixed(4)} ms</td>
            <td class="mono">${Number(row.ml_latencia_ms).toFixed(4)} ms</td>
          </tr>
        `
        )
        .join("");
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const config = global.CONFIG_FRONTEND || {
      modo: "localhost",
      ws_url: "ws://127.0.0.1:8765",
      usar_proxy_ws: false,
      host_local_padrao: "127.0.0.1",
      ip_remoto_padrao: "185.183.54.206",
      porta_ws_padrao: 8765,
    };
    global.painelMIC = new ControladorPainel(config);
    global.painelMIC.iniciar();
  });
})(window);
