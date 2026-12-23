(function (global) {
  "use strict";

  class ClienteWebSocket {
    constructor(urlInicial) {
      this._url = urlInicial;
      this._socket = null;
      this._ouvintes = new Map();
      this._ouvinteStatus = null;
      this._tentativas = 0;
      this._timerReconexao = null;
      this._fechamentoManual = false;
      this._contadorReq = 0;
    }

    get url() {
      return this._url;
    }

    get conectado() {
      return this._socket !== null && this._socket.readyState === WebSocket.OPEN;
    }

    aoMudarStatus(callback) {
      this._ouvinteStatus = callback;
    }

    aoEvento(nomeEvento, callback) {
      if (!this._ouvintes.has(nomeEvento)) {
        this._ouvintes.set(nomeEvento, []);
      }
      this._ouvintes.get(nomeEvento).push(callback);
    }

    _notificarStatus(estado, detalhe) {
      if (typeof this._ouvinteStatus === "function") {
        this._ouvinteStatus(estado, detalhe || "");
      }
    }

    _emitir(nomeEvento, dados, envelope) {
      const lista = this._ouvintes.get(nomeEvento) || [];
      for (const fn of lista) {
        fn(dados, envelope);
      }
    }

    conectar(novaUrl) {
      if (novaUrl) {
        this._url = novaUrl.trim();
      }
      this._fechamentoManual = false;
      if (this._timerReconexao !== null) {
        clearTimeout(this._timerReconexao);
        this._timerReconexao = null;
      }
      if (this._socket !== null) {
        const antigo = this._socket;
        this._socket = null;
        try {
          antigo.onclose = null;
          antigo.close();
        } catch (_err) {
          /* ignora erro ao fechar ligacao anterior */
        }
      }

      this._notificarStatus("conectando", this._url);
      let socket;
      try {
        socket = new WebSocket(this._url);
      } catch (err) {
        this._notificarStatus("erro", err.message || "URL invalida");
        this._agendarReconexao();
        return;
      }

      this._socket = socket;

      socket.onopen = () => {
        if (this._socket !== socket) return;
        this._tentativas = 0;
        this._notificarStatus("conectado", this._url);
      };

      socket.onmessage = (evt) => {
        if (this._socket !== socket) return;
        let payload;
        try {
          payload = JSON.parse(evt.data);
        } catch (_err) {
          return;
        }
        if (!payload || typeof payload.evento !== "string") {
          return;
        }
        this._emitir(payload.evento, payload.dados || {}, payload);
      };

      socket.onerror = () => {
        if (this._socket !== socket) return;
        this._notificarStatus("erro", this._url);
      };

      socket.onclose = () => {
        if (this._socket !== socket) return;
        this._socket = null;
        if (!this._fechamentoManual) {
          this._notificarStatus("desconectado", this._url);
          this._agendarReconexao();
        }
      };
    }

    desconectar() {
      this._fechamentoManual = true;
      if (this._timerReconexao !== null) {
        clearTimeout(this._timerReconexao);
        this._timerReconexao = null;
      }
      if (this._socket !== null) {
        const antigo = this._socket;
        this._socket = null;
        antigo.close();
      }
      this._notificarStatus("desconectado", this._url);
    }

    _agendarReconexao() {
      if (this._fechamentoManual) return;
      const atrasoMs = Math.min(10000, 1000 * Math.pow(1.6, this._tentativas));
      this._tentativas += 1;
      this._timerReconexao = setTimeout(() => {
        this._timerReconexao = null;
        this.conectar();
      }, atrasoMs);
    }

    enviar(acao, dados) {
      if (!this.conectado) {
        return false;
      }
      this._contadorReq += 1;
      const reqId = "req_" + this._contadorReq;
      const mensagem = {
        acao: acao,
        dados: dados || {},
        requisicao_id: reqId,
      };
      this._socket.send(JSON.stringify(mensagem));
      return reqId;
    }
  }

  global.ClienteWebSocket = ClienteWebSocket;
})(window);
