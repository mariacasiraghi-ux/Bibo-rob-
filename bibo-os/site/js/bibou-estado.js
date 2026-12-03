(() => {
  "use strict";

  const api = window.location.protocol === "file:" || ["5500", "5501"].includes(window.location.port)
    ? "http://127.0.0.1:5002" : window.location.origin;
  const url = rota => api + "/api/" + rota;
  const padrao = {
    bateria: 78,
    velocidade: 0,
    recarga: "fora",
    conexao: "desconectado"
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
      conexao: "conectado"
    });
    return dados;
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

  window.BibouEstado = { obter: () => ({ ...estado }), consultar, aplicarLeitura, url, ultimaLeitura: () => ultimaLeitura };

  const consultarSeVisivel = () => {
    if (!document.hidden) consultar();
  };
  document.addEventListener("visibilitychange", consultarSeVisivel);
  setInterval(consultarSeVisivel, 1000);
  consultarSeVisivel();

})();
