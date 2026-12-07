(() => {
  "use strict";

  const api = window.location.protocol === "file:" || ["5500", "5501"].includes(window.location.port)
    ? "http://127.0.0.1:5002" : window.location.origin;
  const url = rota => api + "/api/" + rota;
  const protocolo = 1;
  const avisoAtualizacao = "A API do BIBOU está desatualizada. Encerre a instância anterior, inicie python -B -m cerebro.api e recarregue esta página.";
  let aviso = null;
  let verificadoEm = 0;

  function compatibilidade(dados) {
    return dados?.protocolo === protocolo && dados.codigo_atual === true
      && typeof dados.versao === "string" && typeof dados.instancia === "string"
      && Number.isFinite(Date.parse(dados.iniciado_em));
  }

  function indicarAtualizacao(exibir) {
    if (!aviso && exibir && document.body) {
      aviso = document.createElement("p");
      aviso.className = "aviso-api-desatualizada";
      aviso.setAttribute("role", "alert");
      aviso.textContent = avisoAtualizacao;
      document.body.prepend(aviso);
    }
    if (aviso) aviso.hidden = !exibir;
  }

  const padrao = {
    bateria: 78,
    velocidade: 0,
    recarga: "fora",
    conexao: "desconectado",
    servidorDesatualizado: false
  };

  let estado = { ...padrao };
  let consultaAtual = null;
  let ultimaLeitura = null;
  let versao = 0;

  function aplicarEstado(dados) {
    estado = { ...estado, ...dados };
    window.dispatchEvent(new CustomEvent("bibou:estado"));
  }

  function aplicarLeitura(dados) {
    versao += 1;
    ultimaLeitura = dados;
    aplicarEstado({
      bateria: dados.leituras.bateria.nivel,
      velocidade: dados.leituras.movimento.velocidade,
      recarga: dados.recarga,
      falhaRecarga: dados.falha_recarga,
      conexao: "conectado",
      servidorDesatualizado: false
    });
    return dados;
  }

  function aplicarExpressao(expressao) {
    if (!ultimaLeitura || typeof expressao !== "string") return;
    versao += 1;
    ultimaLeitura = { ...ultimaLeitura, expressao };
    window.dispatchEvent(new CustomEvent("bibou:estado"));
  }

  function consultar() {
    if (!consultaAtual) {
      const versaoConsultada = versao;
      consultaAtual = (async () => {
        try {
          const resposta = await fetch(url("status"), {
            cache: "no-store", signal: AbortSignal.timeout(2000)
          });
          if (!resposta.ok) throw new Error("Cérebro indisponível.");
          const dados = await resposta.json();
          if (versaoConsultada !== versao) return ultimaLeitura;
          if (!compatibilidade(dados)) {
            ultimaLeitura = null;
            indicarAtualizacao(true);
            aplicarEstado({ conexao: "desconectado", velocidade: 0, servidorDesatualizado: true });
            return null;
          }
          indicarAtualizacao(false);
          verificadoEm = Date.now();
          if (!dados.conectado || dados.modo !== "virtual") throw new Error("Simulador indisponível.");
          return versaoConsultada === versao ? aplicarLeitura(dados) : ultimaLeitura;
        } catch {
          if (versaoConsultada !== versao) return ultimaLeitura;
          ultimaLeitura = null;
          aplicarEstado({ conexao: "desconectado", velocidade: 0 });
          return null;
        } finally {
          consultaAtual = null;
        }
      })();
    }
    return consultaAtual;
  }

  async function verificarServidor() {
    if (!ultimaLeitura || Date.now() - verificadoEm >= 1000) await consultar();
    if (estado.servidorDesatualizado) throw new Error(avisoAtualizacao);
    if (!ultimaLeitura) throw new Error("C?rebro do BIBOU indispon?vel.");
  }

  window.BibouEstado = { verificarServidor, obter: () => ({ ...estado }), consultar, aplicarLeitura, aplicarExpressao, url, ultimaLeitura: () => ultimaLeitura };

  const consultarSeVisivel = () => {
    if (!document.hidden) consultar();
  };
  document.addEventListener("visibilitychange", consultarSeVisivel);
  setInterval(consultarSeVisivel, 1000);
  consultarSeVisivel();

})();
