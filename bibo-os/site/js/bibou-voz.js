(() => {
  "use strict";

  const chave = "bibou_voz_v1";
  const padrao = {
    voz: "", entrada: "", volume: 1, velocidade: .96, tonalidade: 1.14,
    automatico: false, escuta: true, palavra: false
  };

  function preferencias() {
    try {
      const dados = JSON.parse(window.localStorage?.getItem(chave)) || {};
      const numero = (valor, base, min, max) =>
        Number.isFinite(valor) ? Math.max(min, Math.min(max, valor)) : base;
      return {
        voz: typeof dados.voz === "string" ? dados.voz : "",
        entrada: typeof dados.entrada === "string" ? dados.entrada : "",
        volume: numero(dados.volume, padrao.volume, 0, 1),
        velocidade: numero(dados.velocidade, padrao.velocidade, .5, 2),
        tonalidade: numero(dados.tonalidade, padrao.tonalidade, .5, 2),
        automatico: dados.automatico === true,
        escuta: dados.escuta !== false,
        palavra: dados.palavra === true
      };
    } catch {
      return { ...padrao };
    }
  }

  let ajustes = preferencias();

  function salvar(campo, valor) {
    ajustes[campo] = valor;
    try {
      window.localStorage?.setItem(chave, JSON.stringify(ajustes));
    } catch {
      // Mantém as preferências da sessão se o armazenamento estiver bloqueado.
    }
  }

  function conectar({ botao, aviso, receber, painel }) {
    const Reconhecimento = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Reconhecimento && !painel) {
      botao.disabled = true;
      aviso.textContent = "Reconhecimento de fala indisponível neste navegador.";
      return;
    }

    const reconhecimento = Reconhecimento ? new Reconhecimento() : {};
    reconhecimento.lang = "pt-BR";
    let escutando = false;
    let cancelado = false;
    let aguardarMensagem = false;
    let aguardandoPalavra = false;
    const midia = painel && window.navigator?.mediaDevices;
    const disponivel = Boolean(midia?.getUserMedia);
    let permissao = disponivel ? "prompt" : "unavailable";
    let permissaoNavegador = null;
    let bloqueioDetectado = false;
    let operacao = null;
    let fluxo = null;
    let contexto = null;
    let timerNivel = null;
    let timerTeste = null;

    function mostrarPermissao(estado) {
      permissao = estado;
      painel.permissao.textContent = {
        granted: "Permitido", denied: "Negado", prompt: "Não solicitado", unavailable: "Indisponível"
      }[estado];
      painel.ajuda.hidden = estado !== "denied" && !bloqueioDetectado;
      painel.solicitar.disabled = !disponivel || !ajustes.escuta || !!operacao;
      painel.testar.disabled = !disponivel || !ajustes.escuta ||
        (!!operacao && operacao.tipo !== "teste");
      painel.palavra.disabled = !ajustes.escuta || !Reconhecimento;
      botao.disabled = !disponivel || !Reconhecimento || !ajustes.escuta ||
        (operacao?.tipo === "permissao" || operacao?.tipo === "teste");
    }

    function statusEscuta(texto, ativo = false) {
      if (!painel) return;
      painel.estado.textContent = texto;
      painel.estado.dataset.ativo = String(ativo);
    }

    function liberar() {
      if (!painel) return;
      operacao = null;
      fluxo?.getTracks().forEach(faixa => faixa.stop());
      fluxo = null;
      window.clearInterval(timerNivel);
      window.clearTimeout(timerTeste);
      contexto?.close().catch(() => {});
      contexto = null;
      painel.nivel.value = 0;
      painel.testar.textContent = "Testar microfone";
      mostrarPermissao(permissao);
      statusEscuta(ajustes.escuta ? "Microfone desligado" : "Escuta desativada");
    }

    function atualizar(ativo) {
      escutando = ativo;
      botao.setAttribute("aria-pressed", String(ativo));
      if (ativo) statusEscuta("Ouvindo", true);
    }

    function cancelar() {
      cancelado = true;
      aguardarMensagem = false;
      if (escutando) reconhecimento.abort();
      liberar();
    }

    botao.addEventListener("click", () => {
      if (escutando || operacao?.tipo === "reconhecimento") {
        cancelar();
        aviso.textContent = "";
        return;
      }
      cancelado = false;
      aguardandoPalavra = Boolean(painel && ajustes.palavra);
      window.speechSynthesis?.cancel();
      const mensagem = aguardandoPalavra ? "Ouvindo… Diga “BIBOU” antes da mensagem."
        : "Ouvindo… Diga uma mensagem ou comece com “BIBOU”.";
      if (painel) obterAudio("reconhecimento", () => {
        medir();
        iniciar(mensagem);
      });
      else iniciar(mensagem);
    });

    function iniciar(mensagem) {
      try {
        const faixa = fluxo?.getAudioTracks()[0];
        if (faixa) reconhecimento.start(faixa);
        else reconhecimento.start();
        atualizar(true);
        aviso.textContent = mensagem;
      } catch {
        atualizar(false);
        liberar();
        aviso.textContent = "Não foi possível iniciar o microfone.";
      }
    }

    reconhecimento.onresult = evento => {
      if (cancelado) return;
      const transcrito = evento.results[evento.resultIndex][0].transcript.trim();
      const prefixo = /^bibou?(?:[\s,.:!?-]+|$)/iu;
      if (aguardandoPalavra && !prefixo.test(transcrito)) {
        aviso.textContent = "Palavra de ativação não reconhecida. Abra o microfone e diga “BIBOU”.";
        return;
      }
      aguardandoPalavra = false;
      const texto = transcrito.replace(prefixo, "").trim();
      aguardarMensagem = !texto && Boolean(transcrito);
      aviso.textContent = "";
      if (texto) receber(texto);
    };

    reconhecimento.onerror = evento => {
      if (evento.error === "aborted") return;
      aguardarMensagem = false;
      aviso.textContent = evento.error === "not-allowed"
        ? "Permissão negada para o reconhecimento de fala."
        : evento.error === "service-not-allowed"
          ? "O navegador bloqueou o serviço de reconhecimento de fala."
          : "Não foi possível reconhecer a fala. Você pode digitar a mensagem.";
      if (painel && ["not-allowed", "service-not-allowed"].includes(evento.error)) {
        bloqueioDetectado = true;
        painel.diagnostico.textContent = aviso.textContent;
        painel.ajuda.hidden = false;
      }
    };
    reconhecimento.onend = () => {
      atualizar(false);
      if (aguardarMensagem && !cancelado && !document.hidden && (!painel || ajustes.escuta)) {
        aguardarMensagem = false;
        iniciar("Ouvindo… Pode falar, BIBOU está ouvindo.");
        return;
      }
      if (operacao?.tipo === "reconhecimento") liberar();
      if (aviso.textContent.startsWith("Ouvindo")) aviso.textContent = "";
    };

    window.addEventListener("pagehide", cancelar);
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) cancelar();
    });

    if (!painel) return;

    function preencher(select, itens, padraoTexto, selecionado) {
      const opcoes = [["", padraoTexto], ...itens];
      select.replaceChildren(...opcoes.map(([valor, rotulo]) => {
        const opcao = document.createElement("option");
        opcao.value = valor;
        opcao.textContent = rotulo;
        return opcao;
      }));
      select.value = opcoes.some(([valor]) => valor === selecionado) ? selecionado : "";
    }

    async function listarEntradas() {
      let entradas = [];
      try {
        const dispositivos = await midia?.enumerateDevices?.() || [];
        entradas = dispositivos.filter(item => item.kind === "audioinput" && item.deviceId)
          .map((item, indice) => [item.deviceId, item.label || `Microfone ${indice + 1}`]);
      } catch {
        // A permissão ou o navegador pode limitar a lista.
      }
      preencher(painel.entrada, entradas, "Padrão do sistema", ajustes.entrada);
      painel.entrada.disabled = entradas.length === 0;
    }

    async function obterAudio(tipo, continuar) {
      if (!disponivel || !ajustes.escuta || operacao || escutando || document.hidden) return;
      const pedido = { tipo };
      operacao = pedido;
      mostrarPermissao(permissao);
      statusEscuta("Aguardando acesso ao microfone");
      painel.diagnostico.textContent = "";
      bloqueioDetectado = false;
      try {
        const audio = painel.entrada.value
          ? { deviceId: { exact: painel.entrada.value } } : true;
        const recebido = await midia.getUserMedia({ audio });
        if (operacao !== pedido) {
          recebido.getTracks().forEach(faixa => faixa.stop());
          return;
        }
        fluxo = recebido;
        mostrarPermissao("granted");
        listarEntradas();
        continuar();
      } catch (erro) {
        if (operacao !== pedido) return;
        if (erro.name === "NotAllowedError" || erro.name === "SecurityError") {
          bloqueioDetectado = true;
          mostrarPermissao(permissaoNavegador?.state === "granted" ? "granted" : "denied");
          painel.diagnostico.textContent = "O acesso foi bloqueado pelo navegador, pelo sistema ou por uma política.";
        } else {
          if (permissao !== "granted" && ["NotFoundError", "NotReadableError"].includes(erro.name)) {
            mostrarPermissao("unavailable");
          }
          painel.diagnostico.textContent = erro.name === "OverconstrainedError"
            ? "O microfone selecionado não está disponível. Selecione outro."
            : "Não foi possível acessar o dispositivo de áudio.";
        }
        liberar();
      }
    }

    function medir() {
      const AudioContext = window.AudioContext || window.webkitAudioContext;
      if (!AudioContext) return;
      try {
        contexto = new AudioContext();
        contexto.resume?.().catch(() => {});
        const analisador = contexto.createAnalyser();
        contexto.createMediaStreamSource(fluxo).connect(analisador);
        const amostras = new Float32Array(analisador.fftSize);
        timerNivel = window.setInterval(() => {
          analisador.getFloatTimeDomainData(amostras);
          const energia = amostras.reduce((soma, valor) => soma + valor * valor, 0);
          painel.nivel.value = Math.min(1, Math.sqrt(energia / amostras.length) * 3);
        }, 80);
      } catch {
        painel.diagnostico.textContent = "O medidor de áudio está indisponível.";
      }
    }

    painel.solicitar.addEventListener("click", () => obterAudio("permissao", liberar));
    painel.testar.addEventListener("click", () => {
      if (operacao?.tipo === "teste") return liberar();
      obterAudio("teste", () => {
        medir();
        statusEscuta("Teste de captação ativo", true);
        painel.testar.textContent = "Encerrar teste";
        timerTeste = window.setTimeout(liberar, 10000);
      });
    });
    painel.entrada.addEventListener("change", () => salvar("entrada", painel.entrada.value));
    midia?.addEventListener?.("devicechange", listarEntradas);

    for (const campo of ["automatico", "escuta", "palavra"]) {
      painel[campo].checked = ajustes[campo];
      painel[campo].addEventListener("change", () => {
        salvar(campo, painel[campo].checked);
        if (campo === "automatico" && !ajustes.automatico) {
          window.speechSynthesis?.cancel();
        }
        if (campo === "escuta" && !ajustes.escuta) {
          cancelar();
          aviso.textContent = "";
        }
        mostrarPermissao(permissao);
      });
    }
    for (const campo of ["volume", "velocidade", "tonalidade"]) {
      painel[campo].value = ajustes[campo];
      painel[campo].addEventListener("input", () => salvar(campo, Number(painel[campo].value)));
    }

    function listarVozes() {
      const vozes = window.speechSynthesis?.getVoices() || [];
      preencher(painel.voz, vozes.map(voz => [voz.voiceURI, `${voz.name} (${voz.lang})`]),
        "Automática (pt-BR)", ajustes.voz);
      painel.voz.disabled = !vozes.length;
      painel.demonstrar.disabled = !window.speechSynthesis || !window.SpeechSynthesisUtterance;
    }

    painel.voz.addEventListener("change", () => salvar("voz", painel.voz.value));
    painel.demonstrar.addEventListener("click", () => {
      cancelar();
      falar("Olá! Eu sou o BIBOU. Que bom conversar com você!");
    });
    window.speechSynthesis?.addEventListener?.("voiceschanged", listarVozes);
    listarVozes();
    listarEntradas();
    mostrarPermissao(permissao);
    statusEscuta(ajustes.escuta ? "Microfone desligado" : "Escuta desativada");
    if (window.isSecureContext === false) {
      painel.diagnostico.textContent = "O navegador exige uma página segura. Abra o BIBOU em http://127.0.0.1:5002.";
    } else if ((document.permissionsPolicy || document.featurePolicy)?.allowsFeature("microphone") === false) {
      mostrarPermissao("denied");
      painel.diagnostico.textContent = "A política desta página bloqueia o microfone.";
    } else if (!Reconhecimento) {
      aviso.textContent = "Reconhecimento de fala indisponível neste navegador.";
    }
    if (disponivel && window.navigator.permissions?.query) {
      window.navigator.permissions.query({ name: "microphone" }).then(resultado => {
        permissaoNavegador = resultado;
        const atualizarPermissao = () => {
          if (resultado.state === "denied") cancelar();
          mostrarPermissao(resultado.state);
        };
        atualizarPermissao();
        resultado.addEventListener("change", atualizarPermissao);
      }).catch(() => {});
    }
    return cancelar;
  }

  function falar(texto) {
    const sintetizador = window.speechSynthesis;
    if (!sintetizador || !window.SpeechSynthesisUtterance) return;

    const fala = new window.SpeechSynthesisUtterance(texto);
    fala.lang = "pt-BR";
    fala.pitch = ajustes.tonalidade;
    fala.rate = ajustes.velocidade;
    fala.volume = ajustes.volume;
    const vozes = sintetizador.getVoices();
    const brasileiras = vozes.filter(voz => /^pt[-_]br$/i.test(voz.lang));
    fala.voice = vozes.find(voz => voz.voiceURI && voz.voiceURI === ajustes.voz)
      || brasileiras.find(voz => /natural|neural/i.test(voz.name)) || brasileiras[0] || null;
    sintetizador.cancel();
    sintetizador.speak(fala);
  }

  function pararFala() {
    window.speechSynthesis?.cancel();
  }

  window.addEventListener("pagehide", pararFala);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) pararFala();
  });

  window.BibouVoz = { conectar, falar, pararFala };
})();
