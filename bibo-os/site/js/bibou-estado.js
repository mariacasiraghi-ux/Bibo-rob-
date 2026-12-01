(() => {
  "use strict";

  const chave = "bibou_os_estado_v1";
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
  let armazenamentoDisponivel = true;
  let consultaAtual = null;
  let ultimaLeitura = null;

  function normalizar(dados) {
    const percentual = (valor, inicial) =>
      Number.isFinite(valor) ? Math.min(100, Math.max(0, valor)) : inicial;

    return {
      bateria: percentual(dados?.bateria, padrao.bateria),
      velocidade: percentual(dados?.velocidade, padrao.velocidade),
      recarga: ["fora", "procurando", "carregando", "completa"].includes(dados?.recarga)
        ? dados.recarga : padrao.recarga,
      conexao: dados?.conexao === "conectado" ? "conectado" : padrao.conexao
    };
  }

  function obter() {
    if (armazenamentoDisponivel) {
      try {
        estado = normalizar(JSON.parse(localStorage.getItem(chave)));
      } catch {
        // Usa a copia em memoria se o armazenamento estiver indisponivel.
      }
    }

    return { ...estado };
  }

  function notificar() {
    window.dispatchEvent(new CustomEvent("bibou:estado"));
  }

  function atualizar(dados) {
    estado = normalizar({ ...obter(), ...dados });

    try {
      localStorage.setItem(chave, JSON.stringify(estado));
      armazenamentoDisponivel = true;
    } catch {
      armazenamentoDisponivel = false;
    }

    notificar();
  }

  function aplicarLeitura(dados) {
    ultimaLeitura = dados;
    atualizar({
      bateria: dados.leituras.bateria.nivel,
      velocidade: dados.leituras.movimento.velocidade,
      recarga: dados.recarga,
      conexao: "conectado"
    });
    return dados;
  }

  function consultar() {
    if (!consultaAtual) {
      consultaAtual = (async () => {
        try {
          const resposta = await fetch(url("status"), {
            cache: "no-store", signal: AbortSignal.timeout(2000)
          });
          if (!resposta.ok) throw new Error("Cérebro indisponível.");
          const dados = await resposta.json();
          if (!dados.conectado || dados.modo !== "virtual") throw new Error("Simulador indisponível.");
          return aplicarLeitura(dados);
        } catch {
          ultimaLeitura = null;
          atualizar({ conexao: "desconectado", velocidade: 0 });
          return null;
        } finally {
          consultaAtual = null;
        }
      })();
    }
    return consultaAtual;
  }

  window.BibouEstado = { obter, atualizar, consultar, aplicarLeitura, url, ultimaLeitura: () => ultimaLeitura };

  const consultarSeVisivel = () => {
    if (!document.hidden) consultar();
  };
  document.addEventListener("visibilitychange", consultarSeVisivel);
  setInterval(consultarSeVisivel, 1000);
  consultarSeVisivel();

  window.addEventListener("storage", evento => {
    if (evento.key === chave || evento.key === null) notificar();
  });
})();
