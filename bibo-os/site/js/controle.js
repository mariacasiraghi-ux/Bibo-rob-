
/* ==========================================
   BIBOU OS — CONTROLE PREMIUM
   Simulação de movimentos e gestos
========================================== */

document.addEventListener("DOMContentLoaded", () => {
  "use strict";

  const $ = id => document.getElementById(id);
  const api = window.BibouEstado?.url || (rota => "/api/" + rota);

  const sidebar = $("sidebar");
  const menuToggle = $("menuToggle");
  const overlay = $("overlay");

  const joystick = $("joystick");
  const handle = $("joystickHandle");
  const velocidadeInput = $("velocidade");
  const velocidadeValor = $("velocidadeValor");
  const movimentoAtual = $("movimentoAtual");
  const ultimoComando = $("ultimoComando");
  const horarioComando = $("horarioComando");
  const robo = document.querySelector(".control-robot");

  const nomes = {
    frente: "Avançando",
    tras: "Recuando",
    esquerda: "Virando à esquerda",
    direita: "Virando à direita",
    frente_esquerda: "Avançando à esquerda",
    frente_direita: "Avançando à direita",
    tras_esquerda: "Recuando à esquerda",
    tras_direita: "Recuando à direita",
    acenar: "Acenando",
    dancar: "Dançando",
    bracos: "Movimentando os braços",
    cabeca: "Movimentando a cabeça",
    cumprimentar: "Cumprimentando",
    feliz: "Expressão feliz",
    descansar: "Descansando",
    parar: "Em repouso"
  };

  const teclas = {
    w: "frente",
    arrowup: "frente",
    s: "tras",
    arrowdown: "tras",
    a: "esquerda",
    arrowleft: "esquerda",
    d: "direita",
    arrowright: "direita"
  };

  const direcoesJoystick = [
    "direita", "tras_direita", "tras", "tras_esquerda",
    "esquerda", "frente_esquerda", "frente", "frente_direita"
  ];
  const intervaloJoystick = 100;

  let velocidade = 50;
  let velocidadeSelecionada = false;
  let movimento = "parar";
  let fonteAtiva = null;
  let pointerAtivo = null;
  const teclasPressionadas = new Set();
  let timerAcao = null;
  let sessaoGesto = null;
  let botaoAcao = null;
  let sessaoControle = null;
  let movimentoRemoto = null;
  let movimentoEmAndamento = false;
  let ultimoEnvioMovimento = -Infinity;

  // MENU RESPONSIVO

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

  window.addEventListener("bibou:estado", () => {
    const estado = window.BibouEstado.obter();
    const motores = document.querySelector("[data-estado-motores]");
    const conexao = document.querySelector("[data-estado-conexao]");
    if (motores) motores.textContent = estado.velocidade ? `Movimento virtual ${estado.velocidade}%` : "Em repouso";
    if (conexao) conexao.textContent = estado.conexao === "conectado" ? "ESP32 virtual conectado" : "Desconectado";
  });

  function registrarComando(nome) {
    ultimoComando.textContent = nome;
    horarioComando.textContent =
      new Date().toLocaleTimeString("pt-BR", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit"
      });
  }

  function limparTimer() {
    botaoAcao?.botao.classList.remove("active");
    botaoAcao = null;
    if (timerAcao !== null) {
      clearTimeout(timerAcao);
      timerAcao = null;
    }
  }

  function atualizarVisual() {
    movimentoAtual.textContent = nomes[movimento];

    robo.classList.remove(
      "moving", "dancing", "waving", "happy", "nodding"
    );

    document.querySelectorAll(
      ".direction-button[data-direcao]"
    ).forEach(botao => {
      botao.classList.toggle(
        "pressed",
        movimento.split("_").includes(botao.dataset.direcao)
      );
    });

    if (direcoesJoystick.includes(movimento)) {
      robo.classList.add("moving");
    }

    if (movimento === "dancar" || movimento === "bracos") {
      robo.classList.add("dancing");
    }

    if (movimento === "acenar" || movimento === "cumprimentar") {
      robo.classList.add("waving");
    }

    if (movimento === "cabeca" || movimento === "cumprimentar") {
      robo.classList.add("nodding");
    }

    if (movimento === "feliz") {
      robo.classList.add("happy");
    }
  }

  function definirMovimento(novo, fonte = null, intensidade = velocidade) {
    if (!nomes[novo]) return;

    limparTimer();

    movimento = novo;
    fonteAtiva = fonte;

    atualizarVisual();
    registrarComando(nomes[novo]);

  }

  function centralizarJoystick() {
    handle.style.left = "50%";
    handle.style.top = "50%";
  }

  function pararMovimentoRemoto(explicita = false) {
    const remoto = movimentoRemoto;
    if (remoto) {
      clearTimeout(remoto.timer);
      movimentoRemoto = null;
      enviarParadaOrdenada(remoto.sessao, explicita);
    }
  }

  function pararTudo(explicita = false) {
    pararMovimentoRemoto(explicita === true);
    if (sessaoGesto) {
      enviarParadaOrdenada(sessaoGesto, explicita === true);
      sessaoGesto = null;
    }
    pointerAtivo = null;
    teclasPressionadas.clear();
    centralizarJoystick();
    definirMovimento("parar");
  }

  function abrirSessaoControle() {
    const anterior = sessaoControle;
    const sessao = {
      id: crypto.randomUUID(),
      geracao: null,
      sequencia: 0
    };
    sessao.pronta = (async () => {
      // Uma abertura atrasada não pode substituir uma sessão mais nova desta página.
      if (anterior) await anterior.pronta.catch(() => {});
      if (window.BibouEstado?.verificarServidor) await window.BibouEstado.verificarServidor();
      const resposta = await fetch(
        api("controle/sessao"),
        {
          method: "POST",
          signal: window.AbortSignal?.timeout(2500),
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sessao: sessao.id })
        }
      );
      const dados = await resposta.json();
      if (!resposta.ok || dados.sucesso !== true) {
        throw new Error(dados.erro || "Não foi possível abrir a sessão de controle.");
      }
      sessao.geracao = dados.geracao;
    })();
    sessaoControle = sessao;
    return sessao;
  }

  async function enviarComandoOrdenado(endpoint, comando, sessao, intensidade) {
    if (comando !== "parar" && window.BibouEstado?.obter?.()?.servidorDesatualizado) {
      throw new Error("Reinicie a API do BIBOU antes de enviar comandos.");
    }
    const sequencia = ++sessao.sequencia;
    const parada = comando === "parar";
    if (parada) await sessao.pronta;
    const resposta = await fetch(
      api(endpoint),
      {
        method: "POST",
        keepalive: parada,
        signal: window.AbortSignal?.timeout(2500),
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          comando,
          sessao: sessao.id,
          geracao: sessao.geracao,
          sequencia,
          velocidade: intensidade
        })
      }
    );
    const dados = await resposta.json();
    if (!resposta.ok || dados.sucesso !== true) {
      throw Object.assign(new Error(dados.erro || "Comando não confirmado pela API."), { status: resposta.status });
    }
    return dados;
  }

  function mostrarFalhaControle(erro) {
    console.error("Falha ao comunicar com o simulador:", erro);
    const toast = $("toast");
    if (toast) {
      toast.textContent = erro.message || "Comando não confirmado pelo simulador.";
      toast.classList.add("visivel");
      setTimeout(() => toast.classList.remove("visivel"), 4000);
    }
  }

  function enviarParadaOrdenada(sessao, explicita = false) {
    enviarComandoOrdenado("controle/parar", "parar", sessao)
      .catch(erro => {
        if (explicita && (erro.status === 409 || sessao.geracao === null)) return enviarParadaGeral();
        if (sessao === sessaoControle) mostrarFalhaControle(erro);
      });
  }

  function iniciarMovimentoRemoto(direcao, pointerId, intensidade) {
    if (sessaoGesto) {
      enviarParadaOrdenada(sessaoGesto);
      sessaoGesto = null;
    }
    const sessao = abrirSessaoControle();
    const remoto = {
      direcao,
      intensidade,
      intervalo: pointerId !== null && fonteAtiva === "botao" ? 400 : intervaloJoystick,
      pointerId,
      sessao,
      timer: null
    };
    movimentoRemoto = remoto;

    sessao.pronta.then(enviarMovimentoAtual, erro => {
      if (movimentoRemoto !== remoto) return;
      movimentoRemoto = null;
      pararTudo();
      mostrarFalhaControle(erro);
    });
  }

  async function enviarMovimentoAtual() {
    const remoto = movimentoRemoto;
    if (!remoto || remoto.sessao.geracao === null || movimentoEmAndamento) return;
    clearTimeout(remoto.timer);
    const espera = remoto.intervalo - (performance.now() - ultimoEnvioMovimento);
    if (espera > 0) {
      remoto.timer = setTimeout(enviarMovimentoAtual, Math.ceil(espera));
      return;
    }

    movimentoEmAndamento = true;
    ultimoEnvioMovimento = performance.now();
    try {
      // Ler a posição só no envio descarta todas as posições intermediárias.
      await enviarComandoOrdenado(
        "controle/movimento", remoto.direcao, remoto.sessao, remoto.intensidade
      );
    } catch (erro) {
      if (movimentoRemoto === remoto) {
        pararTudo();
        mostrarFalhaControle(erro);
      }
    } finally {
      movimentoEmAndamento = false;
      enviarMovimentoAtual();
    }
  }

  function solicitarParada() {
    const remoto = movimentoRemoto || sessaoGesto;
    pararTudo(true);
    if (remoto) return;
    if (sessaoControle) enviarParadaOrdenada(sessaoControle, true);
    else enviarParadaGeral();
  }

  async function enviarParadaGeral() {
    try {
      const resposta = await fetch(
        api("controle/parar"),
        {
          method: "POST",
          signal: window.AbortSignal?.timeout(2500),
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ comando: "parar" })
        }
      );
      const dados = await resposta.json();

      if (!resposta.ok || dados.sucesso !== true) {
        throw new Error(dados.erro || "Parada não confirmada pela API.");
      }

      console.info("Parada confirmada pelo ESP32 virtual.");
    } catch (erro) {
      console.error("Falha ao enviar PARAR para a API:", erro);
      const toast = $("toast");
      if (toast) {
        toast.textContent = "Parada visual realizada; API indisponível ou sem confirmação.";
        toast.classList.add("visivel");
        setTimeout(() => toast.classList.remove("visivel"), 4000);
      }
    }
  }

  // VELOCIDADE

  velocidadeInput.addEventListener("input", () => {
    velocidade = Number(velocidadeInput.value);
    velocidadeSelecionada = true;
    velocidadeValor.textContent = velocidade + "%";

    if (fonteAtiva === "teclado") {
      movimentoRemoto.intensidade = velocidade;
    } else if (fonteAtiva === "botao") {
      movimentoRemoto.intensidade = velocidade;
    }
  });

  // JOYSTICK COM MOUSE E TOQUE

  function moverJoystick(evento) {
    if (pointerAtivo !== evento.pointerId) return;

    const rect = joystick.getBoundingClientRect();
    const centroX = rect.left + rect.width / 2;
    const centroY = rect.top + rect.height / 2;

    let dx = evento.clientX - centroX;
    let dy = evento.clientY - centroY;

    const limite = rect.width * 0.29;
    const distancia = Math.hypot(dx, dy);

    if (distancia > limite) {
      dx = dx / distancia * limite;
      dy = dy / distancia * limite;
    }

    handle.style.left = `calc(50% + ${dx}px)`;
    handle.style.top = `calc(50% + ${dy}px)`;

    const zonaMorta = limite * 0.22;

    if (distancia <= zonaMorta) {
      if (fonteAtiva === "joystick") {
        pararMovimentoRemoto();
        definirMovimento("parar");
      }
      centralizarJoystick();
      return;
    }

    const setor = Math.round(Math.atan2(dy, dx) / (Math.PI / 4));
    const direcao = direcoesJoystick[(setor + 8) % 8];
    const intensidade = Math.round(100 * Math.min(distancia / limite, 1));

    if (movimento !== direcao || fonteAtiva !== "joystick") {
      definirMovimento(direcao, "joystick", intensidade);
    } else if (movimentoRemoto?.intensidade !== intensidade) {
    }

    if (movimentoRemoto) {
      movimentoRemoto.direcao = direcao;
      movimentoRemoto.intensidade = intensidade;
    } else {
      iniciarMovimentoRemoto(direcao, evento.pointerId, intensidade);
    }
  }

  joystick.addEventListener("pointerdown", evento => {
    if (pointerAtivo !== null || movimentoRemoto || teclasPressionadas.size) return;

    pointerAtivo = evento.pointerId;
    joystick.setPointerCapture(evento.pointerId);
    moverJoystick(evento);
  });

  joystick.addEventListener("pointermove", moverJoystick);

  function soltarJoystick(evento) {
    if (pointerAtivo !== evento.pointerId) return;
    pararTudo();
  }

  joystick.addEventListener("pointerup", soltarJoystick);
  joystick.addEventListener("pointercancel", soltarJoystick);
  joystick.addEventListener("lostpointercapture", soltarJoystick);

  // BOTÕES DIRECIONAIS

  document.querySelectorAll(
    "[data-direcao]"
  ).forEach(botao => {
    let idPointer = null;

    botao.addEventListener("pointerdown", evento => {
      if (idPointer !== null || pointerAtivo !== null ||
          movimentoRemoto || teclasPressionadas.size) return;

      idPointer = evento.pointerId;
      botao.setPointerCapture(evento.pointerId);

      definirMovimento(
        botao.dataset.direcao,
        "botao"
      );
      iniciarMovimentoRemoto(
        botao.dataset.direcao, evento.pointerId, velocidadeSelecionada ? velocidade : undefined
      );
    });

    function soltar(evento) {
      if (idPointer !== evento.pointerId) return;

      idPointer = null;

      if (movimentoRemoto?.pointerId === evento.pointerId) {
        pararTudo();
      }
    }

    botao.addEventListener("pointerup", soltar);
    botao.addEventListener("pointercancel", soltar);
    botao.addEventListener("lostpointercapture", soltar);
  });

  // TECLADO W/A/S/D E SETAS

  function campoDeEdicao(elemento) {
    return elemento?.isContentEditable ||
      elemento?.matches?.("textarea, select, input:not([type=range]), [role=textbox]");
  }

  function atualizarMovimentoTeclado() {
    const direcoes = new Set([...teclasPressionadas].map(tecla => teclas[tecla]));
    const dx = Number(direcoes.has("direita")) - Number(direcoes.has("esquerda"));
    const dy = Number(direcoes.has("tras")) - Number(direcoes.has("frente"));

    if (!dx && !dy) {
      if (fonteAtiva === "teclado") {
        pararMovimentoRemoto();
        centralizarJoystick();
        definirMovimento("parar");
      }
      return;
    }

    const setor = Math.round(Math.atan2(dy, dx) / (Math.PI / 4));
    const direcao = direcoesJoystick[(setor + 8) % 8];
    if (fonteAtiva === "teclado" && movimento === direcao) return;

    const alcance = joystick.getBoundingClientRect().width * 0.29;
    const deslocamento = alcance / Math.hypot(dx, dy);
    handle.style.left = `calc(50% + ${dx * deslocamento}px)`;
    handle.style.top = `calc(50% + ${dy * deslocamento}px)`;
    definirMovimento(direcao, "teclado");

    if (movimentoRemoto) {
      movimentoRemoto.direcao = direcao;
    } else {
      iniciarMovimentoRemoto(direcao, null, velocidade);
    }
  }

  document.addEventListener("keydown", evento => {
    if (evento.isComposing || campoDeEdicao(evento.target) ||
        campoDeEdicao(document.activeElement)) return;

    const tecla = evento.key.toLowerCase();
    if (tecla === " ") {
      evento.preventDefault();
      if (!evento.repeat) solicitarParada();
      return;
    }

    if (!Object.hasOwn(teclas, tecla) || evento.altKey ||
        evento.ctrlKey || evento.metaKey || document.hidden) return;

    evento.preventDefault();
    if (evento.repeat || pointerAtivo !== null || fonteAtiva === "botao") return;

    teclasPressionadas.add(tecla);
    atualizarMovimentoTeclado();
  });

  document.addEventListener("keyup", evento => {
    if (teclasPressionadas.delete(evento.key.toLowerCase())) {
      atualizarMovimentoTeclado();
    }
  });

  document.addEventListener("focusin", evento => {
    if (teclasPressionadas.size && campoDeEdicao(evento.target)) pararTudo();
  });

  // AÇÕES ESPECIAIS

  document.querySelectorAll(
    "[data-acao]"
  ).forEach(botao => {
    botao.addEventListener("click", async () => {
      pararTudo();

      const acao = botao.dataset.acao;
      definirMovimento(acao, "acao");
      const acaoAtual = { botao };
      botaoAcao = acaoAtual;
      botao.classList.add("active");

      try {
        let duracao = 2200;
        if (acao === "feliz" || acao === "descansar") {
          await window.BibouEstado?.verificarServidor?.();
          const resposta = await fetch(api("rosto"), {
            method: "POST",
            signal: window.AbortSignal?.timeout(2500),
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ expressao: acao === "feliz" ? "feliz" : "sonolento" })
          });
          if (!resposta.ok) throw new Error("Expressão recusada.");
        } else {
          const sessao = abrirSessaoControle();
          sessaoGesto = sessao;
          await sessao.pronta;
          if (sessaoGesto !== sessao) return;
          const resposta = await enviarComandoOrdenado("controle/gesto", acao, sessao);
          duracao = resposta.duracao_ms;
        }
        if (botaoAcao !== acaoAtual) return;
        timerAcao = setTimeout(() => {
          sessaoGesto = null;
          definirMovimento("parar");
        }, duracao);
      } catch (erro) {
        if (botaoAcao !== acaoAtual) return;
        pararTudo();
        mostrarFalhaControle(erro);
      }
    });
  });

  // PARADA

  $("pararMovimento").addEventListener(
    "click",
    solicitarParada
  );

  $("paradaGeral").addEventListener(
    "click",
    solicitarParada
  );

  // SEGURANÇA DA SIMULAÇÃO:
  // PARAR AO SAIR DA PÁGINA OU PERDER O FOCO

  window.addEventListener("blur", pararTudo);

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) pararTudo();
  });

  window.addEventListener("pagehide", pararTudo);

  // INICIALIZAÇÃO

  velocidadeValor.textContent = velocidade + "%";
  centralizarJoystick();
  atualizarVisual();

  // Não deixar movimento antigo ativo ao abrir a tela.

  console.log(
    "BIBOU OS — Controle Premium carregado!"
  );
});
