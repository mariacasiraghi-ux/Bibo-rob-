
/* ==========================================
   BIBOU OS — SENSORES PREMIUM
   Simulação de sensores e energia
========================================== */

document.addEventListener("DOMContentLoaded", () => {
  "use strict";

  const $ = id => document.getElementById(id);

  const estado = {
    bateria: 78,
    simulacaoAtiva: true,
    recarga: "fora",
    velocidade: 0,
    inclinacao: 0,
    distancias: {
      frente: 85,
      esquerda: 120,
      direita: 65
    }
  };

  let enviando = false;
  let bateriaBaixa = false;
  let obstaculoProximo = false;
  let timerToast = null;

  const sidebar = $("sidebar");
  const menuToggle = $("menuToggle");
  const overlay = $("overlay");
  const toast = $("toast");

  const ajusteBateria = $("ajusteBateria");
  const ajusteMotores = $("ajusteMotores");
  const ajusteInclinacao = $("ajusteInclinacao");
  const bibouRecarga = $("bibouRecarga");
  const historico = $("historicoSensores");

  const limitar = (valor, minimo, maximo) =>
    Math.min(maximo, Math.max(minimo, valor));

  async function enviarAjuste(recurso, dados) {
    if (enviando) return;
    enviando = true;
    try {
      await window.BibouEstado.verificarServidor?.();
      const resposta = await fetch(window.BibouEstado.url(recurso), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(dados),
        signal: AbortSignal.timeout(2500)
      });
      const leitura = await resposta.json();
      if (!resposta.ok) throw new Error(leitura.erro);
      window.BibouEstado.aplicarLeitura(leitura);
      if (dados.distancias) {
        registrar("Sensores virtuais atualizados", "↻");
        notificar("Novas leituras virtuais.");
      }
    } catch (erro) {
      notificar(erro.message || "Não foi possível consultar o simulador.");
      await window.BibouEstado.consultar();
    } finally {
      enviando = false;
      atualizarLeituras(true);
    }
  }

  // MENU RESPONSIVO

  function fecharMenu() {
    sidebar?.classList.remove("aberto");

    if (overlay) overlay.hidden = true;

    menuToggle?.setAttribute("aria-expanded", "false");
  }

  menuToggle?.addEventListener("click", () => {
    const aberto = sidebar.classList.toggle("aberto");

    if (overlay) overlay.hidden = !aberto;

    menuToggle.setAttribute(
      "aria-expanded",
      String(aberto)
    );
  });

  overlay?.addEventListener("click", fecharMenu);
  sidebar?.querySelector('a[href="#energia"]')?.addEventListener("click", fecharMenu);

  document.addEventListener("keydown", evento => {
    if (evento.key === "Escape") fecharMenu();
  });

  // NOTIFICAÇÕES

  function notificar(mensagem) {
    if (!toast) return;

    clearTimeout(timerToast);
    toast.textContent = mensagem;
    toast.classList.add("visivel");

    timerToast = setTimeout(() => {
      toast.classList.remove("visivel");
    }, 2800);
  }

  // HISTÓRICO DE EVENTOS

  function registrar(titulo, icone = "✦") {
    historico.querySelector(
      ".sensors-history-empty"
    )?.remove();

    const item = document.createElement("div");
    item.className = "sensors-history-item";

    const simbolo = document.createElement("span");
    simbolo.className = "sensors-history-icon";
    simbolo.textContent = icone;

    const info = document.createElement("div");
    info.className = "sensors-history-info";

    const nome = document.createElement("strong");
    nome.textContent = titulo;

    const descricao = document.createElement("small");
    descricao.textContent = "Evento demonstrativo";

    info.append(nome, descricao);

    const hora = document.createElement("span");
    hora.className = "sensors-history-time";
    hora.textContent = new Date().toLocaleTimeString(
      "pt-BR",
      { hour: "2-digit", minute: "2-digit" }
    );

    item.append(simbolo, info, hora);
    historico.prepend(item);

    while (historico.children.length > 7) {
      historico.lastElementChild.remove();
    }
  }

  $("limparHistorico").addEventListener("click", () => {
    historico.replaceChildren();

    const vazio = document.createElement("div");
    vazio.className = "sensors-history-empty";
    vazio.textContent =
      "Nenhum evento registrado nesta sessão.";

    historico.appendChild(vazio);
    notificar("Histórico demonstrativo limpo.");
  });

  // BATERIA

  function atualizarBateria() {
    const nivel = Math.round(estado.bateria);
    const carregando = estado.recarga === "carregando";

    $("bateriaValor").textContent = `${nivel}%`;
    ajusteBateria.value = nivel;

    const cor = nivel <= 20
      ? "#e7a1a1"
      : nivel <= 40
        ? "#e7bf83"
        : "#aa8bdc";

    const anel = $("anelBateria");
    anel.style.setProperty("--battery", `${nivel}%`);
    anel.style.setProperty("--battery-color", cor);

    const status = $("bateriaStatus");

    if (carregando) {
      status.textContent = "ϟ Carregando";
      status.style.color = "#80d8b0";
    } else if (nivel <= 10) {
      status.textContent = "Bateria crítica";
      status.style.color = "#e7a1a1";
    } else if (nivel <= 20) {
      status.textContent = "● Bateria baixa";
      status.style.color = "#e7a1a1";
    } else if (estado.recarga === "completa") {
      status.textContent = "● Carga completa";
      status.style.color = "#80d8b0";
    } else {
      status.textContent = "● Em uso";
      status.style.color = "#aa8bdc";
    }

    // Estimativa apenas ilustrativa:
    // cinco minutos por ponto percentual.
    const minutos = nivel * 5;
    const horas = Math.floor(minutos / 60);
    const restantes = minutos % 60;

    $("autonomiaValor").textContent = carregando
      ? "Em recarga"
      : `${horas}h ${String(restantes).padStart(2, "0")}min`;

    $("tensaoValor").textContent =
      (6.5 + nivel * 0.017)
        .toFixed(2)
        .replace(".", ",") + " V";

    $("consumoValor").textContent = carregando
      ? "0,0 W"
      : (1.4 + estado.velocidade * 0.025)
          .toFixed(1)
          .replace(".", ",") + " W";
  }

  ajusteBateria.addEventListener("change", () =>
    enviarAjuste("sensores", { bateria: Number(ajusteBateria.value) })
  );

  // DISTÂNCIAS E RADAR

  const direcoes = [
    ["frente", "distFrente", "barraFrente", "pontoFrente"],
    ["esquerda", "distEsquerda", "barraEsquerda", "pontoEsquerda"],
    ["direita", "distDireita", "barraDireita", "pontoDireita"]
  ];

  function atualizarDistancias() {
    direcoes.forEach(([chave, textoId, barraId, pontoId]) => {
      const distancia = estado.distancias[chave];

      $(textoId).textContent = `${distancia} cm`;

      const barra = $(barraId);
      barra.style.width =
        `${limitar(distancia / 200 * 100, 0, 100)}%`;

      const cor = distancia < 30
        ? "#e7a1a1"
        : distancia < 60
          ? "#e7bf83"
          : "#aa8bdc";

      barra.style.background = cor;

      const ponto = $(pontoId);
      if (ponto) {
        ponto.style.background = cor;
        ponto.style.boxShadow = `0 0 12px ${cor}80`;
      }
    });

    const menor = Math.min(
      ...Object.values(estado.distancias)
    );

    const alerta = $("alertaObstaculo");

    if (menor < 30) {
      alerta.textContent =
        "Atenção: obstáculo próximo na simulação.";
      alerta.classList.add("atencao");
    } else {
      alerta.textContent =
        "Nenhum obstáculo próximo.";
      alerta.classList.remove("atencao");
    }
  }

  // INCLINAÇÃO

  function atualizarInclinacao() {
    const angulo = estado.inclinacao;

    $("inclinacaoLateral").textContent = `${angulo}°`;
    $("inclinacaoFrontal").textContent = "0°";

    $("roboInclinacao").style.transform =
      `rotate(${angulo}deg)`;
  }

  ajusteInclinacao.addEventListener("change", () =>
    enviarAjuste("sensores", { inclinacao: Number(ajusteInclinacao.value) })
  );

  // MOTORES

  function atualizarMotores() {
    const velocidade = estado.velocidade;

    $("motorPercentual").textContent = `${velocidade}%`;
    $("rpmEsquerda").textContent = `${Math.round(Math.abs(estado.rodas?.esquerda || 0) * 1.8)} RPM`;
    $("rpmDireita").textContent = `${Math.round(Math.abs(estado.rodas?.direita || 0) * 1.8)} RPM`;

    $("motorEstado").textContent =
      velocidade === 0
        ? "Em repouso"
        : "Movimento simulado";

    const roda = $("motorIcone");
    roda.classList.toggle("girando", velocidade > 0);
    roda.style.animationDuration =
      `${Math.max(.25, 1.8 - velocidade * .014)}s`;

    ajusteMotores.value = velocidade;

    atualizarBateria();
  }

  ajusteMotores.addEventListener("change", () =>
    enviarAjuste("sensores", { motor: Number(ajusteMotores.value) })
  );

  // RECARGA

  function atualizarEstadoRecarga(titulo, descricao) {
    $("estadoRecarga").textContent = titulo;
    $("descricaoRecarga").textContent = descricao;
  }

  function atualizarBotoesRecarga() {
    $("iniciarRecarga").disabled =
      estado.recarga !== "fora";

    $("sairBase").disabled =
      estado.recarga === "fora";

    ajusteMotores.disabled =
      estado.recarga !== "fora" || estado.bateria <= 10;
  }

  for (const [id, comando] of [["iniciarRecarga", "retornar_base"], ["sairBase", "sair_base"]]) {
    $(id).addEventListener("click", () => enviarAjuste("energia", { comando }));
  }

  function atualizarLeituras(forcar = false) {
    const dados = window.BibouEstado.ultimaLeitura();
    if (!dados) {
      $("estadoSimulacao").textContent = "Simulador desconectado";
      for (const controle of [ajusteBateria, ajusteMotores, ajusteInclinacao,
        $("iniciarRecarga"), $("sairBase"), $("novasLeituras")]) controle.disabled = true;
      return;
    }
    if ((!estado.simulacaoAtiva || enviando || document.activeElement?.matches("input[type=range]:active"))
        && forcar !== true) return;

    const anterior = estado.recarga;
    const { bateria, distancias, movimento } = dados.leituras;
    Object.assign(estado, {
      bateria: bateria.nivel, distancias, recarga: dados.recarga,
      inclinacao: movimento.inclinacao, velocidade: movimento.velocidade,
      rodas: { esquerda: dados.roda_esquerda, direita: dados.roda_direita }
    });
    const etapas = {
      fora: ["Fora da base", "BIBOU está aguardando um comando."],
      procurando: ["Procurando a base…", "BIBOU está se aproximando da base virtual."],
      encaixando: ["Encaixando na base", "BIBOU está conectando ao carregador virtual."],
      carregando: ["Carregando…", "A bateria virtual está sendo recarregada."],
      completa: ["Carga completa!", "BIBOU está com 100% de bateria virtual."]
    };
    if (dados.falha_recarga) atualizarEstadoRecarga("Falha na recarga", dados.falha_recarga);
    else atualizarEstadoRecarga(...etapas[estado.recarga]);
    bibouRecarga.classList.toggle("na-base", estado.recarga !== "fora");
    ajusteInclinacao.value = estado.inclinacao;
    ajusteBateria.disabled = estado.recarga !== "fora";
    ajusteInclinacao.disabled = false;
    $("novasLeituras").disabled = false;
    $("estadoSimulacao").textContent = estado.simulacaoAtiva ? "Simulação ativa" : "Leituras pausadas";
    atualizarDistancias();
    atualizarInclinacao();
    atualizarMotores();
    atualizarBotoesRecarga();
    if (anterior !== estado.recarga) registrar(etapas[estado.recarga][0], "ϟ");
    const baixa = ["BAIXO", "CRITICO"].includes(dados.energia.estado);
    if (baixa && !bateriaBaixa) registrar("Bateria virtual baixa", "!");
    bateriaBaixa = baixa;
    const proximo = Math.min(...Object.values(distancias)) < 30;
    if (proximo && !obstaculoProximo) registrar("Obstáculo virtual detectado", "!");
    obstaculoProximo = proximo;
  }

  window.addEventListener("bibou:estado", atualizarLeituras);

  $("alternarSimulacao").addEventListener("click", () => {
    estado.simulacaoAtiva = !estado.simulacaoAtiva;

    const ativa = estado.simulacaoAtiva;
    atualizarLeituras(true);


    $("alternarSimulacao").textContent =
      ativa ? "Pausar leituras" : "Retomar leituras";

    $("indicadorSimulacao").classList.toggle(
      "pausado", !ativa
    );

    document.body.classList.toggle(
      "leituras-pausadas", !ativa
    );

    registrar(
      ativa ? "Leituras retomadas" : "Leituras pausadas",
      ativa ? "▶" : "Ⅱ"
    );
  });

  $("novasLeituras").addEventListener("click", () => {
    const distancias = Object.fromEntries(direcoes.map(([direcao]) =>
      [direcao, Math.floor(15 + Math.random() * 186)]
    ));
    enviarAjuste("sensores", { distancias });
  });

  window.addEventListener("pagehide", () => clearTimeout(timerToast));
  atualizarLeituras(true);

  console.log(
    "BIBOU OS — Sensores Premium carregados!"
  );
});
