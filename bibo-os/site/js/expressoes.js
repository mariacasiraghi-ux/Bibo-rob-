
/* ==========================================
   BIBOU OS — OLHOS DIGITAIS
   Prévia SVG para futura integração ESP32
========================================== */

document.addEventListener("DOMContentLoaded", () => {
  "use strict";

  const $ = id => document.getElementById(id);
  const CHAVE = "bibou_os_olhos_v1";
  const SERVIDOR_ROSTO = window.BibouEstado.url("rosto");
  let ultimaPiscadaRemota = null;
  let ultimaExpressaoRemota = null;
  let ultimaDirecaoRemota = null;

  const svg = $("bibouEyes");
  const grupo = $("eyesGroup");
  const esquerdo = $("leftEye");
  const direito = $("rightEye");

  const nome = $("expressaoNome");
  const descricao = $("expressaoDescricao");
  const resumo = $("expressaoResumo");
  const animacoesInput = $("animacoesExpressao");

  const sidebar = $("sidebar");
  const menuToggle = $("menuToggle");
  const overlay = $("overlay");

  const expressoes = window.BibouExpressoes;

  let atual = "feliz";
  let olhar = "centro";
  let animacoes = true;
  let piscando = false;
  let timerPiscar = null;
  let timerFimPiscar = null;

  const movimentoReduzido = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  );

  // MENU

  function fecharMenu() {
    sidebar.classList.remove("aberto");
    overlay.hidden = true;
    menuToggle.setAttribute("aria-expanded", "false");
  }

  menuToggle.addEventListener("click", () => {
    const aberto = sidebar.classList.toggle("aberto");
    overlay.hidden = !aberto;
    menuToggle.setAttribute("aria-expanded", String(aberto));
  });

  overlay.addEventListener("click", fecharMenu);

  document.addEventListener("keydown", evento => {
    if (evento.key === "Escape") fecharMenu();
  });

  // ARMAZENAMENTO

  function carregar() {
    try {
      const salvo = JSON.parse(localStorage.getItem(CHAVE));

      if (salvo && expressoes[salvo.expressao]) {
        atual = salvo.expressao;
      }

      if (["centro", "esquerda", "direita"].includes(salvo?.olhar)) {
        olhar = salvo.olhar;
      }

      if (typeof salvo?.animacoes === "boolean") {
        animacoes = salvo.animacoes;
      }
    } catch {
      // Usa os padrões.
    }

    const configuracoes =
      window.BibouPreferencias?.obterConfiguracoes?.();

    if (configuracoes?.animacoes === false || movimentoReduzido.matches) {
      animacoes = false;
    }
  }

  function salvar() {
    try {
      localStorage.setItem(CHAVE, JSON.stringify({
        expressao: atual,
        olhar,
        animacoes
      }));
    } catch (erro) {
      console.warn("Não foi possível salvar os olhos:", erro);
    }
  }

  // DESENHO

  function atualizarTransformacao() {
    const deslocamento = {
      esquerda: -13,
      centro: 0,
      direita: 13
    }[olhar];

    // A piscada comprime verticalmente os olhos,
    // mantendo o centro da animação em Y = 120.
    const escala = piscando ? 0.08 : 1;

    grupo.setAttribute(
      "transform",
      `translate(${deslocamento} 120) scale(1 ${escala}) translate(0 -120)`
    );
  }

  function renderizar() {
    const dados = expressoes[atual];

    esquerdo.setAttribute("d", dados.olhos[0]);
    direito.setAttribute("d", dados.olhos[1]);

    nome.textContent = dados.nome;
    descricao.textContent = dados.descricao;
    resumo.textContent = dados.nome;

    svg.setAttribute(
      "aria-label",
      `Olhos do BIBOU: ${dados.nome}`
    );

    animacoesInput.checked = animacoes;

    document.querySelectorAll("[data-expressao]").forEach(botao => {
      const selecionado = botao.dataset.expressao === atual;
      botao.classList.toggle("ativo", selecionado);
      botao.setAttribute("aria-pressed", String(selecionado));
    });

    document.querySelectorAll("[data-olhar]").forEach(botao => {
      const selecionado = botao.dataset.olhar === olhar;
      botao.classList.toggle("ativo", selecionado);
      botao.setAttribute("aria-pressed", String(selecionado));
    });

    atualizarTransformacao();
  }

  // PISCADAS

  function cancelarPiscadas() {
    clearTimeout(timerPiscar);
    clearTimeout(timerFimPiscar);
    timerPiscar = null;
    timerFimPiscar = null;
    piscando = false;
    atualizarTransformacao();
  }

  function piscar() {
    if (piscando || document.hidden) return;

    piscando = true;
    atualizarTransformacao();

    clearTimeout(timerFimPiscar);

    timerFimPiscar = setTimeout(() => {
      piscando = false;
      atualizarTransformacao();
      timerFimPiscar = null;
    }, 160);
  }

  function agendarPiscada() {
    clearTimeout(timerPiscar);
    timerPiscar = null;

    if (!animacoes || movimentoReduzido.matches || document.hidden) {
      return;
    }

    const intervalo = 2600 + Math.random() * 2400;

    timerPiscar = setTimeout(() => {
      piscar();
      agendarPiscada();
    }, intervalo);
  }

  // ESCOLHER EXPRESSÃO

  document.querySelectorAll("[data-expressao]").forEach(botao => {
    botao.addEventListener("click", () => {
      atual = botao.dataset.expressao;
      renderizar();
      salvar();
      publicarRosto({ expressao: atual === "sono" ? "sonolento" : atual });
    });
  });

  // DIREÇÃO DO OLHAR

  document.querySelectorAll("[data-olhar]").forEach(botao => {
    botao.addEventListener("click", () => {
      olhar = botao.dataset.olhar;
      renderizar();
      salvar();
      publicarRosto({ direcao: olhar });
    });
  });

  // PISCAR MANUALMENTE

  $("piscarAgora").addEventListener("click", () => {
    piscar();
    publicarRosto({ piscar: true });
  });

  // ANIMAÇÕES AUTOMÁTICAS

  animacoesInput.addEventListener("change", () => {
    animacoes = animacoesInput.checked && !movimentoReduzido.matches;
    renderizar();
    salvar();

    if (animacoes) {
      agendarPiscada();
    } else {
      cancelarPiscadas();
    }
  });

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      cancelarPiscadas();
    } else {
      agendarPiscada();
    }
  });

  // SINCRONIZAÇÃO COM PREFERÊNCIAS GERAIS

  window.addEventListener("bibou:preferencias", () => {
    const configuracoes =
      window.BibouPreferencias?.obterConfiguracoes?.();

    if (configuracoes?.animacoes === false) {
      animacoes = false;
      cancelarPiscadas();
      renderizar();
      salvar();
    }
  });

  // INTERFACE FUTURA PARA O ESP32
  // Retorna dados estruturados, sem enviar comandos.

  window.BibouOlhos = {
    obterEstado() {
      return {
        expressao: atual,
        olhar,
        animacoes
      };
    },

    selecionar(expressao) {
      if (!expressoes[expressao]) return false;

      atual = expressao;
      renderizar();
      salvar();
      return true;
    },

    olharPara(direcao) {
      if (!["esquerda", "centro", "direita"].includes(direcao)) {
        return false;
      }

      olhar = direcao;
      renderizar();
      salvar();
      return true;
    }
  };

  // SINCRONIZACAO COM O CEREBRO PYTHON (SEM ALTERAR O SVG ORIGINAL)
  async function publicarRosto(dados) {
    const versao = ++versaoRosto;
    try {
      await window.BibouEstado.verificarServidor?.();
      const resposta = await fetch(SERVIDOR_ROSTO, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(dados), signal: AbortSignal.timeout(2000)
      });
      if (!resposta.ok) throw new Error("O cérebro recusou o comando.");
      if (dados.piscar) {
        const estado = await resposta.json();
        if (versao === versaoRosto) ultimaPiscadaRemota = estado.piscada_id;
      }
    } catch {
      console.warn("Prévia local ativa. Não foi possível sincronizar o rosto.");
    }
  }

  let consultaRostoAtiva = false;
  let versaoRosto = 0;
  async function sincronizarComCerebro() {
    if (document.hidden || consultaRostoAtiva) return;
    consultaRostoAtiva = true;
    const versao = versaoRosto;
    try {
      const resposta = await fetch(SERVIDOR_ROSTO, { cache: "no-store", signal: AbortSignal.timeout(1500) });
      if (!resposta.ok) return;
      const dados = await resposta.json();
      if (versao !== versaoRosto) return;

      const exp = { normal: "neutro", sonolento: "sono" }[dados.expressao] || dados.expressao;
      if (expressoes[exp] && exp !== ultimaExpressaoRemota) {
        atual = exp;
        ultimaExpressaoRemota = exp;
        renderizar();
      }

      if (["esquerda", "centro", "direita"].includes(dados.direcao)
          && dados.direcao !== ultimaDirecaoRemota) {
        olhar = dados.direcao;
        ultimaDirecaoRemota = olhar;
        renderizar();
      }

      if (typeof dados.piscada_id === "number") {
        if (ultimaPiscadaRemota === null) {
          ultimaPiscadaRemota = dados.piscada_id;
        } else if (dados.piscada_id !== ultimaPiscadaRemota) {
          ultimaPiscadaRemota = dados.piscada_id;
          piscar();
        }
      }
    } catch {
      // A prévia local continua disponível sem o cérebro.
    } finally {
      consultaRostoAtiva = false;
    }
  }

  // INICIALIZAÇÃO

  carregar();
  renderizar();
  agendarPiscada();
  sincronizarComCerebro();
  setInterval(sincronizarComCerebro, 500);

  console.log("BIBOU OS — Olhos digitais iniciados!");
});
