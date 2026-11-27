
/* ==========================================
   BIBOU OS — CONTROLE PREMIUM
   Simulação de movimentos e gestos
========================================== */

document.addEventListener("DOMContentLoaded", () => {
  "use strict";

  const $ = id => document.getElementById(id);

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
  let movimento = "parar";
  let fonteAtiva = null;
  let pointerAtivo = null;
  let teclaAtiva = null;
  let timerAcao = null;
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

  // ESTADO COMPARTILHADO

  function compartilharVelocidade(valor) {
    if (!window.BibouEstado) return;

    window.BibouEstado.atualizar({
      velocidade: valor
    });
  }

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
    if (timerAcao !== null) {
      clearTimeout(timerAcao);
      timerAcao = null;
    }
  }

  function atualizarVisual() {
    movimentoAtual.textContent = nomes[movimento];

    robo.classList.remove(
      "moving", "dancing", "waving", "happy"
    );

    document.querySelectorAll(
      ".direction-button[data-direcao]"
    ).forEach(botao => {
      botao.classList.toggle(
        "pressed",
        botao.dataset.direcao === movimento
      );
    });

    if (direcoesJoystick.includes(movimento)) {
      robo.classList.add("moving");
    }

    if (movimento === "dancar") {
      robo.classList.add("dancing");
    }

    if (movimento === "acenar") {
      robo.classList.add("waving");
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

    compartilharVelocidade(direcoesJoystick.includes(novo) ? intensidade : 0);
  }

  function centralizarJoystick() {
    handle.style.left = "50%";
    handle.style.top = "50%";
  }

  function pararMovimentoRemoto() {
    const remoto = movimentoRemoto;
    if (remoto) {
      clearTimeout(remoto.timer);
      movimentoRemoto = null;
      enviarParadaOrdenada(remoto.sessao);
    }
  }

  function pararTudo() {
    pararMovimentoRemoto();
    pointerAtivo = null;
    teclaAtiva = null;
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
      const resposta = await fetch(
        "http://127.0.0.1:5001/api/controle/sessao",
        {
          method: "POST",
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
    const sequencia = ++sessao.sequencia;
    const parada = comando === "parar";
    if (parada) await sessao.pronta;
    const resposta = await fetch(
      "http://127.0.0.1:5001" + endpoint,
      {
        method: "POST",
        keepalive: parada,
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
      throw new Error(dados.erro || "Comando não confirmado pela API.");
    }
    return dados;
  }

  function mostrarFalhaControle(erro) {
    console.error("Falha ao comunicar com o simulador:", erro);
    const toast = $("toast");
    if (toast) {
      toast.textContent = "Comunicação indisponível; o watchdog virtual interromperá o movimento.";
      toast.classList.add("visivel");
      setTimeout(() => toast.classList.remove("visivel"), 4000);
    }
  }

  function enviarParadaOrdenada(sessao) {
    enviarComandoOrdenado("/api/controle/parar", "parar", sessao)
      .catch(erro => {
        if (sessao === sessaoControle) mostrarFalhaControle(erro);
      });
  }

  function iniciarMovimentoRemoto(direcao, pointerId, intensidade) {
    const sessao = abrirSessaoControle();
    const remoto = {
      direcao,
      intensidade,
      intervalo: intensidade === undefined ? 400 : intervaloJoystick,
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
        "/api/controle/movimento", remoto.direcao, remoto.sessao, remoto.intensidade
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

  async function solicitarParada() {
    // A resposta visual local não espera pela rede.
    const remoto = movimentoRemoto;
    pararTudo();

    if (remoto) return;

    if (sessaoControle) {
      enviarParadaOrdenada(sessaoControle);
      return;
    }

    try {
      const resposta = await fetch(
        "http://127.0.0.1:5001/api/controle/parar",
        {
          method: "POST",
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
    velocidadeValor.textContent = velocidade + "%";

    if (fonteAtiva !== "joystick" && ["frente", "tras", "esquerda", "direita"]
        .includes(movimento)) {
      compartilharVelocidade(velocidade);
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
      compartilharVelocidade(intensidade);
    }

    if (movimentoRemoto) {
      movimentoRemoto.direcao = direcao;
      movimentoRemoto.intensidade = intensidade;
    } else {
      iniciarMovimentoRemoto(direcao, evento.pointerId, intensidade);
    }
  }

  joystick.addEventListener("pointerdown", evento => {
    if (pointerAtivo !== null || movimentoRemoto) return;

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
      if (idPointer !== null || pointerAtivo !== null || movimentoRemoto) return;

      idPointer = evento.pointerId;
      botao.setPointerCapture(evento.pointerId);

      definirMovimento(
        botao.dataset.direcao,
        "botao"
      );
      iniciarMovimentoRemoto(botao.dataset.direcao, evento.pointerId);
    });

    function soltar(evento) {
      if (idPointer !== evento.pointerId) return;

      idPointer = null;

      if (movimentoRemoto?.pointerId === evento.pointerId) {
        pararTudo();
      } else if (fonteAtiva === "botao") {
        definirMovimento("parar");
      }
    }

    botao.addEventListener("pointerup", soltar);
    botao.addEventListener("pointercancel", soltar);
    botao.addEventListener("lostpointercapture", soltar);
  });

  // TECLADO W/A/S/D E SETAS

  document.addEventListener("keydown", evento => {
    const elemento = document.activeElement;

    if (
      elemento &&
      ["INPUT", "TEXTAREA", "SELECT"].includes(elemento.tagName)
    ) {
      return;
    }

    const tecla = evento.key.toLowerCase();
    const direcao = teclas[tecla];

    if (!direcao || pointerAtivo !== null) return;

    evento.preventDefault();

    if (teclaAtiva === tecla && evento.repeat) return;

    teclaAtiva = tecla;
    definirMovimento(direcao, "teclado");
  });

  document.addEventListener("keyup", evento => {
    const tecla = evento.key.toLowerCase();

    if (tecla !== teclaAtiva) return;

    teclaAtiva = null;

    if (fonteAtiva === "teclado") {
      definirMovimento("parar");
    }
  });

  // AÇÕES ESPECIAIS

  document.querySelectorAll(
    "[data-acao]"
  ).forEach(botao => {
    botao.addEventListener("click", () => {
      pararTudo();

      const acao = botao.dataset.acao;

      definirMovimento(acao, "acao");

      botao.classList.add("active");

      timerAcao = setTimeout(() => {
        botao.classList.remove("active");
        timerAcao = null;

        if (fonteAtiva === "acao") {
          definirMovimento("parar");
        }
      }, 2200);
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
  compartilharVelocidade(0);

  console.log(
    "BIBOU OS — Controle Premium carregado!"
  );
});
