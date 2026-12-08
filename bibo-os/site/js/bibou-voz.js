(() => {
  "use strict";

  const chaveBase = "bibou_voz_v1";
  let chave = chaveBase;
  let falaAtual = null;
  let motorAlternativo = null;
  const estilosVoz = Object.freeze({
    A: { velocidade: 1.10, tonalidade: 1.22, preferencia: "natural" },
    B: { velocidade: 1.00, tonalidade: 1.13, preferencia: "masculina" },
    C: { velocidade: 1.04, tonalidade: 1.05, preferencia: "natural" }
  });
  let limiteFala = null;
  let interromperCaptura = () => {};
  let atualizarSaida = () => {};
  let atualizarAjustes = () => {};
  const padrao = {
    voz: "", entrada: "", estiloVoz: "", piper: false, volume: 1, velocidade: 1.05, tonalidade: 1.30,
    automatico: false, escuta: true, palavra: false
  };

  function preferencias() {
    try {
      const dados = JSON.parse(window.localStorage?.getItem(chave)) || {};
      const numero = (valor, base, min, max) =>
        Number.isFinite(valor) ? Math.max(min, Math.min(max, valor)) : base;
      return {
        piper: dados.piper === true,
        estiloVoz: Object.hasOwn(estilosVoz, dados.estiloVoz) ? dados.estiloVoz : "",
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

  function sinalizarVoz(estado) {
    if (typeof CustomEvent === "function") window.dispatchEvent(new CustomEvent("bibou:voz", { detail: estado }));
  }

  function selecionarPerfil(perfil) {
    const destino = perfil ? `${chaveBase}:${encodeURIComponent(perfil)}` : chaveBase;
    if (destino === chave) return;
    interromperCaptura();
    pararFala();
    chave = destino;
    ajustes = preferencias();
    atualizarAjustes();
  }

  function conectar({ botao, aviso, receber, painel }) {
    const Reconhecimento = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Reconhecimento && !painel) {
      botao.disabled = true;
      aviso.textContent = "Reconhecimento de fala indisponível neste navegador.";
      return;
    }

    let reconhecimento = null;
    let escutando = false;
    let processando = false;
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
      painel.solicitar.disabled = !disponivel || !ajustes.escuta || !!operacao || !!falaAtual;
      painel.testar.disabled = !disponivel || !ajustes.escuta || !!falaAtual ||
        (!!operacao && operacao.tipo !== "teste");
      painel.palavra.disabled = !ajustes.escuta || !Reconhecimento;
      botao.disabled = !!falaAtual || processando || !disponivel || !Reconhecimento || !ajustes.escuta ||
        (operacao?.tipo === "permissao" || operacao?.tipo === "teste");
    }

    function statusEscuta(texto, ativo = false) {
      if (!painel) return;
      painel.estado.textContent = texto;
      painel.estado.dataset.ativo = String(ativo);
      if (!falaAtual) sinalizarVoz(processando ? "processando" : ativo ? "escuta" : "espera");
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
      const anterior = reconhecimento;
      reconhecimento = null;
      aguardandoPalavra = false;
      atualizar(false);
      anterior?.abort();
      liberar();
    }

    interromperCaptura = cancelar;
    atualizarSaida = (estado, mensagem) => {
      sinalizarVoz(estado === "espera" && processando ? "processando" : estado);
      if (painel) {
        mostrarPermissao(permissao);
        if (painel.saida) painel.saida.textContent = mensagem;
        if (painel.parar) painel.parar.disabled = !falaAtual;
      } else {
        botao.disabled = Boolean(falaAtual) || processando;
        if (estado === "erro") aviso.textContent = mensagem;
      }
    };

    botao.addEventListener("click", () => {
      if (escutando || operacao?.tipo === "reconhecimento") {
        cancelar();
        aviso.textContent = "";
        return;
      }
      if (falaAtual || processando || !ajustes.escuta || document.hidden) return;
      aguardandoPalavra = ajustes.palavra;
      if (painel) obterAudio("reconhecimento", () => {
        medir();
        iniciar();
      });
      else iniciar();
    });

    function iniciar(ativado = false) {
      const mensagem = aguardandoPalavra ? "Ouvindo… Diga “BIBOU” para ativar."
        : ativado ? "Ouvindo… Pode falar, BIBOU está ouvindo."
          : "Ouvindo… Diga uma mensagem ou comece com “BIBOU”.";
      try {
        const atual = new Reconhecimento();
        reconhecimento = atual;
        atual.lang = "pt-BR";
        atual.interimResults = false;
        let repetir = false;
        let ativacao = false;
        atual.onresult = evento => {
          if (reconhecimento !== atual) return;
          const resultado = evento.results[evento.resultIndex];
          if (!resultado?.[0] || resultado.isFinal === false) return;
          const transcrito = resultado[0].transcript.trim();
          const prefixo = /^bibou?(?:[\s,.:!?-]+|$)/iu;
          if (aguardandoPalavra && !prefixo.test(transcrito)) {
            repetir = true;
            aviso.textContent = "Ouvindo… Diga “BIBOU” para ativar.";
            return;
          }
          const texto = transcrito.replace(prefixo, "").trim();
          aguardandoPalavra = false;
          repetir = !texto && prefixo.test(transcrito);
          ativacao = repetir;
          if (!texto) return;

          processando = true;
          cancelar();
          const exibido = `Reconhecido: ${texto}`;
          aviso.textContent = exibido;
          statusEscuta("Processando mensagem");
          botao.disabled = true;
          (async () => {
            try {
              await receber(texto);
            } catch {
              aviso.textContent = "Não foi possível enviar a mensagem reconhecida. Você pode digitá-la.";
            } finally {
              processando = false;
              if (painel) mostrarPermissao(permissao);
              else botao.disabled = Boolean(falaAtual);
              statusEscuta(ajustes.escuta ? "Microfone desligado" : "Escuta desativada");
            }
          })();
        };
        atual.onerror = evento => {
          if (reconhecimento !== atual) return;
          const mensagens = {
            "not-allowed": "Permissão negada para o reconhecimento de fala.",
            "service-not-allowed": "O navegador bloqueou o serviço de reconhecimento de fala.",
            "audio-capture": "Nenhum microfone disponível para reconhecimento.",
            "no-speech": "Nenhuma fala detectada. Ative o microfone para tentar novamente.",
            network: "O serviço de reconhecimento está indisponível. Você pode digitar a mensagem."
          };
          repetir = false;
          if (evento.error === "aborted") return;
          aviso.textContent = mensagens[evento.error] || "Não foi possível reconhecer a fala. Você pode digitar a mensagem.";
          if (painel && ["not-allowed", "service-not-allowed"].includes(evento.error)) {
            bloqueioDetectado = true;
            painel.diagnostico.textContent = aviso.textContent;
            painel.ajuda.hidden = false;
          }
        };
        atual.onend = () => {
          if (reconhecimento !== atual) return;
          reconhecimento = null;
          atualizar(false);
          if (repetir && !document.hidden && ajustes.escuta) {
            iniciar(ativacao);
            return;
          }
          liberar();
          if (aviso.textContent.startsWith("Ouvindo")) aviso.textContent = "";
        };
        const faixa = fluxo?.getAudioTracks()[0];
        if (faixa) atual.start(faixa);
        else atual.start();
        atualizar(true);
        statusEscuta(aguardandoPalavra ? "Aguardando BIBOU" : "Ouvindo", true);
        aviso.textContent = mensagem;
      } catch {
        cancelar();
        aviso.textContent = "Não foi possível iniciar o microfone.";
      }
    }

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
      if (falaAtual || !disponivel || !ajustes.escuta || operacao || escutando || document.hidden) return;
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
          const politica = document.permissionsPolicy || document.featurePolicy;
          painel.diagnostico.textContent = erro.name === "SecurityError" || politica?.allowsFeature("microphone") === false
            ? "O microfone foi bloqueado por uma política do navegador ou do computador. Consulte o administrador."
            : permissaoNavegador?.state === "granted"
              ? "O acesso foi bloqueado pelo sistema ou por uma política do computador, embora o site tenha permissão."
              : "Permissão de microfone negada. Confira a permissão do site e as configurações do sistema.";
        } else {
          if (permissao !== "granted" && ["NotFoundError", "NotReadableError"].includes(erro.name)) {
            mostrarPermissao("unavailable");
          }
          const mensagens = {
            NotFoundError: "Nenhum microfone disponível foi encontrado.",
            NotReadableError: "O microfone está ocupado ou o sistema não conseguiu iniciá-lo. Feche outros apps de áudio e tente novamente.",
            OverconstrainedError: "O microfone selecionado não está disponível. Selecione outro.",
            AbortError: "O navegador interrompeu a captura. Tente ligar o microfone novamente.",
            InvalidStateError: "A página não está ativa. Volte a esta aba e tente novamente."
          };
          painel.diagnostico.textContent = mensagens[erro.name] || "O navegador falhou ao iniciar a captura de áudio.";
        }
        if (tipo === "reconhecimento") aviso.textContent = painel.diagnostico.textContent;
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
          pararFala();
        }
        if ((campo === "escuta" && !ajustes.escuta) || campo === "palavra") {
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
      const vozes = vozesBrasileiras();
      preencher(painel.voz, vozes.map(voz => [voz.voiceURI, `${voz.name}${voz.localService === false ? " · online" : ""}`]),
        "Automática (pt-BR)", ajustes.voz);
      painel.voz.disabled = !vozes.length;
      painel.demonstrar.disabled = !window.speechSynthesis || !window.SpeechSynthesisUtterance;
    }

    painel.voz.addEventListener("change", () => salvar("voz", painel.voz.value));
    painel.piper?.addEventListener("change", () => {
      pararFala();
      salvar("piper", painel.piper.checked);
    });
    painel.estiloVoz?.addEventListener("change", () => {
      const estilo = painel.estiloVoz.value;
      salvar("estiloVoz", estilo);
      if (Object.hasOwn(estilosVoz, estilo)) {
        const { velocidade, tonalidade } = estilosVoz[estilo];
        salvar("velocidade", velocidade);
        salvar("tonalidade", tonalidade);
      }
      atualizarAjustes();
    });
    painel.demonstrar.addEventListener("click", () => {
      falar("Oi, eu sou o Bibou! Que tal uma ideia nova? Podemos começar agora.");
    });
    window.speechSynthesis?.addEventListener?.("voiceschanged", listarVozes);
    atualizarAjustes = () => {
      for (const campo of ["automatico", "escuta", "palavra"]) painel[campo].checked = ajustes[campo];
      for (const campo of ["volume", "velocidade", "tonalidade"]) painel[campo].value = ajustes[campo];
      if (painel.estiloVoz) painel.estiloVoz.value = ajustes.estiloVoz;
      if (painel.piper) painel.piper.checked = ajustes.piper;
      listarVozes();
      listarEntradas();
      mostrarPermissao(permissao);
      statusEscuta(ajustes.escuta ? "Microfone desligado" : "Escuta desativada");
    };
    painel.restaurar?.addEventListener("click", () => {
      cancelar();
      pararFala();
      ajustes = { ...padrao };
      try {
        window.localStorage?.setItem(chave, JSON.stringify(ajustes));
      } catch {
        aviso.textContent = "Padrões restaurados nesta sessão. O navegador bloqueou o armazenamento.";
      }
      atualizarAjustes();
    });
    painel.parar?.addEventListener("click", pararFala);
    atualizarAjustes();
    atualizarSaida("espera", "Pronto para falar");
    if (window.isSecureContext === false) {
      painel.diagnostico.textContent = "O navegador exige uma página segura. Abra o BIBOU pelo servidor local.";
    } else if ((document.permissionsPolicy || document.featurePolicy)?.allowsFeature("microphone") === false) {
      mostrarPermissao("denied");
      painel.diagnostico.textContent = "A política desta página bloqueia o microfone.";
    } else if (!disponivel) {
      aviso.textContent = "O navegador não oferece acesso ao microfone neste ambiente. Você pode digitar normalmente.";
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

  function conectarPainel(obter, receber = () => {}) {
    const ids = {
      permissao: "permissaoVoz", diagnostico: "diagnosticoVoz", ajuda: "ajudaVoz",
      solicitar: "solicitarVoz", entrada: "entradaVoz", testar: "testarVoz",
      nivel: "nivelVoz", voz: "vozBibou", volume: "volumeVoz", velocidade: "velocidadeVoz",
      tonalidade: "tonalidadeVoz", demonstrar: "demonstrarVoz", automatico: "respostasFaladas",
      escuta: "habilitarEscuta", palavra: "palavraVoz", estado: "estadoEscuta",
      piper: "preferirPiperBibou", estiloVoz: "estiloVozBibou", saida: "estadoFala", parar: "pararFalaBibou", restaurar: "restaurarVoz"
    };
    return conectar({
      botao: obter("microfoneBibou"), aviso: obter("avisoMicrofone"), receber,
      painel: Object.fromEntries(Object.entries(ids).map(([campo, id]) => [campo, obter(id)]))
    });
  }

  function textoParaVoz(texto) {
    return texto.normalize("NFC").replace(/\[\[\s*(?:bibou:)?[\w-]+\s*\]\]/gi, " ")
      .replace(/\bBIBOU\b/gi, "Bibo")
      .replace(/!?(?:\[([^\]]+)\])\([^)]+\)/g, "$1")
      .replace(/https?:\/\/\S+/gi, " ")
      .replace(/<\/?[a-z][^>]*>/gi, " ")
      .replace(/[\p{Extended_Pictographic}\p{Regional_Indicator}\u200d\ufe0e\ufe0f]/gu, "")
      .replace(/^[ \t]*(?:[-*>#]+|\d+\.)\s+/gm, "")
      .replace(/[*_`~#|•]+/g, " ")
      .replace(/\s+/g, " ").trim();
  }

  const motorNavegador = {
    iniciar({ texto, ajustes, iniciou, terminou, falhou }) {
      const sintetizador = window.speechSynthesis;
      if (!sintetizador || !window.SpeechSynthesisUtterance) {
        falhou("A síntese de fala está indisponível neste navegador.");
        return;
      }
      const brasileiras = vozesBrasileiras();
      const locais = brasileiras.filter(voz => voz.localService !== false);
      const masculina = locais.find(voz => /masculin[oa]|\bmale\b|\bantonio\b/i.test(voz.name));
      const natural = locais.find(voz => /natural|neural/i.test(voz.name));
      const voz = brasileiras.find(voz => voz.voiceURI && voz.voiceURI === ajustes.voz)
        || (estilosVoz[ajustes.estiloVoz]?.preferencia === "natural" ? natural || masculina : masculina || natural)
        || locais[0];
      if (!voz) {
        falhou("Nenhuma voz local em português brasileiro. Confira as vozes nas configurações.");
        return;
      }
      const fala = new window.SpeechSynthesisUtterance(texto);
      Object.assign(fala, { lang: "pt-BR", pitch: ajustes.tonalidade, rate: ajustes.velocidade,
        volume: ajustes.volume, voice: voz, onstart: iniciou, onend: terminou,
        onerror: () => falhou() });
      sintetizador.speak(fala);
    },
    cancelar() { window.speechSynthesis?.cancel(); }
  };

  let reproducaoPiper = null;
  const motorPiper = {
    async iniciar({ texto, ajustes, iniciou, terminou, falhou }) {
      if (!window.Audio || !window.URL?.createObjectURL || texto.length > 600) {
        falhou();
        return;
      }
      const controle = new AbortController();
      const pendente = { controle, audio: null, url: null };
      reproducaoPiper = pendente;
      await window.BibouEstado?.verificarServidor?.();
      if (reproducaoPiper !== pendente) return;
      const resposta = await fetch("/api/voz/sintetizar", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ texto, estilo: ajustes.estiloVoz, velocidade: ajustes.velocidade, volume: ajustes.volume }),
        signal: AbortSignal.any([controle.signal, AbortSignal.timeout(5000)])
      });
      if (!resposta.ok || resposta.headers.get("Content-Type")?.split(";")[0] !== "audio/wav") {
        falhou();
        return;
      }
      const wav = await resposta.blob();
      if (reproducaoPiper !== pendente) return;
      pendente.url = window.URL.createObjectURL(wav);
      const audio = pendente.audio = new window.Audio(pendente.url);
      audio.onplaying = () => {
        if (reproducaoPiper === pendente) iniciou();
      };
      audio.onended = () => {
        if (reproducaoPiper !== pendente) return;
        motorPiper.cancelar();
        terminou();
      };
      audio.onerror = () => {
        if (reproducaoPiper !== pendente) return;
        motorPiper.cancelar();
        falhou();
      };
      await audio.play();
    },
    cancelar() {
      const anterior = reproducaoPiper;
      reproducaoPiper = null;
      if (!anterior) return;
      anterior.controle.abort();
      anterior.audio?.pause();
      if (anterior.url) window.URL.revokeObjectURL(anterior.url);
    }
  };

  function configurarMotorSintese(motor) {
    if (!motor || typeof motor.iniciar !== "function" || typeof motor.cancelar !== "function") {
      throw new TypeError("O motor de voz precisa implementar iniciar e cancelar.");
    }
    pararFala();
    motorAlternativo = motor;
  }

  function falar(conteudo) {
    const texto = textoParaVoz(conteudo || "");
    if (!texto || document.hidden) return;
    interromperCaptura();
    pararFala();
    const fala = { motor: motorAlternativo || (ajustes.piper ? motorPiper : motorNavegador), iniciou: false };
    falaAtual = fala;
    atualizarSaida("fila", "Preparando fala…");

    function concluir(mensagem, estado = "espera") {
      if (falaAtual !== fala) return;
      falaAtual = null;
      window.clearTimeout?.(limiteFala);
      atualizarSaida(estado, mensagem);
    }

    function iniciar(motor) {
      const falhou = mensagem => {
        if (falaAtual !== fala || fala.motor !== motor) return;
        if (motor !== motorNavegador && !fala.iniciou) {
          fala.motor = motorNavegador;
          motor.cancelar();
          iniciar(motorNavegador);
        } else {
          concluir(mensagem || "Não foi possível reproduzir a fala. A resposta continua no chat.", "erro");
        }
      };
      try {
        Promise.resolve(motor.iniciar({
          texto, ajustes: { ...ajustes },
          iniciou: () => {
            if (falaAtual !== fala || fala.motor !== motor) return;
            fala.iniciou = true;
            atualizarSaida("fala", "BIBOU está falando…");
          },
          terminou: () => {
            if (fala.motor === motor) concluir("Pronto para falar");
          },
          falhou
        })).catch(() => falhou());
      } catch {
        falhou();
      }
    }

    limiteFala = window.setTimeout?.(() => {
      if (falaAtual !== fala) return;
      concluir("O navegador não concluiu a fala. Tente reproduzir novamente.", "erro");
      fala.motor.cancelar();
    }, Math.max(30000, texto.length * 160));
    iniciar(fala.motor);
  }

  function vozesBrasileiras() {
    return (window.speechSynthesis?.getVoices() || []).filter(voz => /^pt[-_]br$/i.test(voz.lang));
  }

  function pararFala() {
    const anterior = falaAtual;
    falaAtual = null;
    window.clearTimeout?.(limiteFala);
    (anterior?.motor || motorNavegador).cancelar();
    atualizarSaida("espera", "Pronto para falar");
  }

  window.addEventListener("storage", evento => {
    if (evento.key !== chave) return;
    interromperCaptura();
    pararFala();
    ajustes = preferencias();
    atualizarAjustes();
  });

  window.addEventListener("pagehide", pararFala);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) pararFala();
  });

  window.BibouVoz = { conectar, conectarPainel, falar, pararFala, selecionarPerfil, configurarMotorSintese };
})();
