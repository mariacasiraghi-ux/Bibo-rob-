
/* ==========================================
   BIBOU OS — CONVERSAR PREMIUM
   Chat do BIBOU
========================================== */

document.addEventListener("DOMContentLoaded", () => {
  "use strict";

  const CHAVE = "bibou_os_chat_premium_v1";
  const LIMITE = 60;

  const $ = id => document.getElementById(id);

  const mensagens = $("mensagens");
  const formulario = $("formConversa");
  const entrada = $("entradaMensagem");
  const enviar = $("enviarMensagem");
  const limpar = $("limparConversa");
  const sidebar = $("sidebar");
  const menuToggle = $("menuToggle");
  const overlay = $("overlay");
  const painelConversa = $("painelConversa");
  const abrirPainel = $("abrirPainelConversa");
  const fecharPainel = $("fecharPainelConversa");
  const fundoPainel = $("fundoPainelConversa");
  const pessoas = window.BibouPessoas;
  const seletorPessoa = $("pessoaAtiva");
  const usarConta = $("usarContaBibou");
  const avisoConta = $("avisoContaChat");
  const compartilharPreferencias = $("compartilharPreferenciasGemini");
  const revisarGeral = $("revisarMemoriaGeral");
  let propostasGerais = [];
  const painelMemorias = $("propostasMemoriaIndividual");
  const resultadoMemoria = $("resultadoMemoriaIndividual");
  const historicoVisitante = [];
  const contextoPorPessoa = new Map();
  let sessaoVisitante = 0;
  let nomeVisitante = "";
  let pessoaAtiva = pessoas.ativo();
  let conta = null;
  let historicoConta = [];
  let historicoAnteriorTemporario;
  let geracaoConversa = 0;
  let instanciaObservada = null;
  let publicacaoRosto = null;
  let conversaConta = null;
  let versaoConta = 0;

  function invalidarTurno() {
    geracaoConversa += 1;
    painelMemorias?.replaceChildren();
    if (painelMemorias) painelMemorias.hidden = true;
    if (resultadoMemoria) resultadoMemoria.textContent = "";
    estadoVozRosto = "espera";
    publicacaoRosto?.abort();
    publicacaoRosto = null;
    respondendo = false;
    enviar.disabled = false;
    esconderDigitando();
  }
  const chaveConta = id => `conta:${id}`;
  let cancelarEscuta = () => {};
  const emojis = window.BibouEmojis;
  const limparPreviaEmojis = emojis.conectar({
    entrada,
    controle: $("controleEmojis"),
    botao: $("abrirEmojis"),
    seletor: $("seletorEmojis"),
    previa: $("previaEmojis"),
    ajustar: ajustarAltura
  });

  let historico = [];
  let respondendo = false;
  let timerResposta = null;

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

  function alternarPainel(aberto, devolverFoco = true) {
    if (aberto) fecharMenu();
    painelConversa.classList.toggle("painel-aberto", aberto);
    fundoPainel.hidden = !aberto;
    abrirPainel.setAttribute("aria-expanded", String(aberto));
    if (aberto) fecharPainel.focus();
    else if (devolverFoco) abrirPainel.focus();
  }

  abrirPainel.addEventListener("click", () => alternarPainel(true));
  fecharPainel.addEventListener("click", () => alternarPainel(false));
  fundoPainel.addEventListener("click", () => alternarPainel(false));
  window.matchMedia("(max-width: 900px)").addEventListener("change", () => alternarPainel(false, false));

  document.addEventListener("keydown", evento => {
    if (evento.key !== "Escape") return;
    if (!fundoPainel.hidden) alternarPainel(false);
    else fecharMenu();
  });

  // PREFERÊNCIAS

  function preferencias() {
    if (!window.BibouPreferencias) {
      return {
        usuario: { nome: "", personalidade: "carinhoso" },
        robo: { nome: "BIBOU" }
      };
    }

    return window.BibouPreferencias.obterTudo();
  }

  function nomeRobo() {
    return preferencias().robo.nome || "BIBOU";
  }

  // HISTÓRICO

  function carregarHistorico(pessoa = pessoaAtiva) {
    if (conta && pessoa === chaveConta(conta.id)) return historicoConta.slice();
    if (pessoa === pessoas.visitante) return historicoVisitante.slice();
    if (pessoa !== pessoas.anterior) return pessoas.obter(pessoa)?.historico || [];
    if (historicoAnteriorTemporario) return historicoAnteriorTemporario.slice();
    try {
      const dados = JSON.parse(localStorage.getItem(CHAVE));

      if (!Array.isArray(dados)) return [];

      return dados.filter(item =>
        item &&
        (item.autor === "user" || item.autor === "bot") &&
        typeof item.texto === "string" &&
        typeof item.hora === "string"
      ).slice(-LIMITE);
    } catch {
      return [];
    }
  }

  function atualizarHistorico(pessoa, atualizar) {
    if (conta && pessoa === chaveConta(conta.id)) {
      historicoConta = atualizar(historicoConta).slice(-LIMITE);
      return;
    }
    if (pessoa === pessoas.visitante) {
      const atualizado = atualizar(historicoVisitante.slice()).slice(-LIMITE);
      historicoVisitante.splice(0, historicoVisitante.length, ...atualizado);
      return;
    }
    if (pessoa !== pessoas.anterior) {
      pessoas.alterarHistorico(pessoa, atualizar);
      return;
    }
    historicoAnteriorTemporario = atualizar(carregarHistorico(pessoas.anterior)).slice(-LIMITE);
  }

  function formatarHora(data = new Date()) {
    return data.toLocaleTimeString("pt-BR", {
      hour: "2-digit",
      minute: "2-digit"
    });
  }

  // INTERFACE

  function rolarParaFim() {
    mensagens.scrollTop = mensagens.scrollHeight;
  }

  const rotulosOrigem = {
    gemini: "Gemini", local: "Local", ia_offline: "IA offline", contingencia: "Contingência"
  };

  function criarMensagem(autor, texto, hora, origem) {
    const linha = document.createElement("div");
    linha.className = `chat-message ${autor}`;

    if (autor === "bot") {
      const avatar = document.createElement("div");
      avatar.className = "message-avatar";
      avatar.textContent = "b.";
      linha.appendChild(avatar);
    }

    const conteudo = document.createElement("div");
    conteudo.className = "message-content";

    const balao = document.createElement("div");
    balao.className = "message-bubble";
    emojis.renderizar(balao, texto, autor === "bot");

    const horario = document.createElement("time");
    horario.className = "message-time";
    horario.textContent = origem && rotulosOrigem[origem] ? `${hora} · ${rotulosOrigem[origem]}` : hora;

    conteudo.appendChild(balao);
    const meta = document.createElement("div");
    meta.className = "message-meta";
    meta.appendChild(horario);
    conteudo.appendChild(meta);
    if (autor === "bot" && window.BibouVoz?.falar) {
      const ouvir = document.createElement("button");
      ouvir.type = "button";
      ouvir.className = "chat-audio-icon";
      ouvir.textContent = "🔊︎";
      ouvir.title = "Ouvir esta resposta";
      ouvir.setAttribute("aria-label", "Ouvir esta resposta");
      const geracao = geracaoConversa;
      ouvir.addEventListener("click", () => {
        if (geracao === geracaoConversa) reproduzirResposta(texto);
      });
      meta.appendChild(ouvir);
    }
    linha.appendChild(conteudo);

    mensagens.appendChild(linha);
    rolarParaFim();
  }

  function mostrarBoasVindas() {
    const perfil = conta?.dados || pessoas.obter(pessoaAtiva);
    const usuario = perfil?.apelido || perfil?.nome;
    const nome = nomeRobo();

    const bloco = document.createElement("div");
    bloco.className = "chat-welcome";

    const icone = document.createElement("div");
    icone.className = "chat-welcome-icon";
    icone.textContent = "b.";

    const titulo = document.createElement("h3");
    titulo.textContent = `Converse com ${nome}`;

    const descricao = document.createElement("p");
    descricao.textContent = usuario
      ? `Olá, ${usuario}! Estou aqui para conversar com você.`
      : pessoaAtiva === pessoas.visitante
        ? "Olá! Como você gostaria que eu chamasse você?"
        : "Este é o histórico anterior, salvo sem perfil.";

    bloco.append(icone, titulo, descricao);
    mensagens.appendChild(bloco);
  }

  function renderizarHistorico() {
    mensagens.replaceChildren();

    if (historico.length === 0) {
      mostrarBoasVindas();
    } else {
      historico.forEach(item => {
        criarMensagem(item.autor, item.texto, item.hora, item.origem);
      });
    }

    rolarParaFim();
  }

  function adicionarMensagem(autor, texto, pessoa = pessoaAtiva, origem, acoes) {
    const item = {
      autor,
      texto,
      hora: formatarHora(),
      ...(origem ? { origem } : {}),
      ...(Array.isArray(acoes) ? { acoes } : {})
    };

    atualizarHistorico(pessoa, dados => [...dados, item]);
    contextoPorPessoa.set(pessoa, [...(contextoPorPessoa.get(pessoa) || []), item].slice(-12));
    if (pessoa !== pessoaAtiva) return;

    if (historico.length === 0) {
      mensagens.replaceChildren();
    }

    historico = carregarHistorico();
    criarMensagem(autor, texto, item.hora, origem);
  }

  function mostrarDigitando() {
    const linha = document.createElement("div");
    linha.className = "chat-message bot";
    linha.id = "digitando";

    const avatar = document.createElement("div");
    avatar.className = "message-avatar";
    avatar.textContent = "b.";

    const conteudo = document.createElement("div");
    conteudo.className = "message-bubble";

    const pontos = document.createElement("div");
    pontos.className = "typing-dots";

    for (let i = 0; i < 3; i++) {
      pontos.appendChild(document.createElement("span"));
    }

    conteudo.appendChild(pontos);
    linha.append(avatar, conteudo);
    mensagens.appendChild(linha);

    rolarParaFim();
  }

  function esconderDigitando() {
    $("digitando")?.remove();
  }

  // ENVIO DE MENSAGENS

  function ajustarAltura() {
    entrada.style.height = "auto";
    entrada.style.height =
      Math.min(entrada.scrollHeight, 130) + "px";
  }

  
let timerAvisoParada = null;
function avisarParada(texto) {
  const toast = $("toast");
  if (!toast) return;
  clearTimeout(timerAvisoParada);
  toast.textContent = texto;
  toast.classList.add("visivel");
  timerAvisoParada = setTimeout(() => toast.classList.remove("visivel"), 3500);
}

async function tentarParada(mensagem, pessoa) {
  const visita = sessaoVisitante;
  const geracao = geracaoConversa;
  try {
    const resposta = await fetch(window.BibouEstado.url("conversar"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mensagem, somente_parada: true }),
      signal: AbortSignal.timeout(4000)
    });
    const dados = await resposta.json();
    if (pessoa === pessoas.visitante && visita !== sessaoVisitante) return;
    if (!resposta.ok || !dados.comando) {
      if (pessoa === pessoaAtiva && (respondendo || dados.codigo !== "aguardando_parada")) {
        avisarParada(dados.erro || "Parada não confirmada.");
      }
      return;
    }
    adicionarMensagem("user", mensagem, pessoa);
    adicionarMensagem("bot", dados.texto, pessoa, dados.origem,
      dados.comando.sucesso ? dados.comando.acoes_confirmadas : undefined);
    if (pessoa === pessoaAtiva && entrada.value.trim() === mensagem) {
      entrada.value = "";
      limparPreviaEmojis();
      ajustarAltura();
    }
  } catch {
    if (pessoa === pessoaAtiva && (pessoa !== pessoas.visitante || visita === sessaoVisitante)) {
      avisarParada("Não foi possível confirmar a parada.");
    }
  }
}

async function enviarTexto(texto, origemEntrada = "texto") {
  const mensagem = texto.trim();

  if (!mensagem) return;
  if (origemEntrada !== "microfone") cancelarEscuta();
  window.BibouVoz?.pararFala?.();
  if (respondendo) {
    await tentarParada(mensagem, pessoaAtiva);
    return;
  }

  const pessoa = pessoaAtiva;
  const visita = sessaoVisitante;
  const geracao = geracaoConversa;
  const contaEnvio = conta;
  const perfil = pessoas.obter(pessoa);
  const contexto = contextoPorPessoa.get(pessoa) || [];
  const referencia = contexto.slice(-12).reverse().find(item => item.autor === "bot" && item.acoes)?.acoes;
  const memoria = window.BibouMemoria;
  if (memoria.declaracaoPrivada(texto)) {
    entrada.value = "";
    limparPreviaEmojis();
    ajustarAltura();
    const aviso = "Essa mensagem parece conter dados privados. Envie uma versão sem esses dados.";
    criarMensagem("bot", aviso, formatarHora(), "local");
    falarResposta(aviso, pessoa);
    return;
  }
  const respostaMemoria = contaEnvio ? null : memoria.comando(texto, contexto, perfil);
  try {
    adicionarMensagem("user", texto, pessoa);
  } catch {
    criarMensagem("user", texto, formatarHora());
    criarMensagem("bot", respostaMemoria || "O navegador não conseguiu salvar o histórico.", formatarHora());
    entrada.value = "";
    limparPreviaEmojis();
    ajustarAltura();
    return;
  }

  entrada.value = "";
  limparPreviaEmojis();
  ajustarAltura();
  if (respostaMemoria !== null) {
    try {
      adicionarMensagem("bot", respostaMemoria, pessoa, "local");
    } catch {
      criarMensagem("bot", respostaMemoria, formatarHora(), "local");
    }
    falarResposta(respostaMemoria, pessoa);
    entrada.focus();
    return;
  }

  respondendo = true;
  mostrarDigitando();
  const estilo = perfil?.estilo || (pessoa === pessoas.anterior ? preferencias().usuario.estilo : null);

  try {
    await window.BibouEstado.verificarServidor?.();
    if (geracao !== geracaoConversa) return;
    // Enviar mensagem ao cerebro Python
    const requisicao = await fetch(
      contaEnvio ? "/api/conversar" : window.BibouEstado.url("conversar"),
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          mensagem,
          contexto_local: true,
          compartilhar_preferencias_gemini: compartilharPreferencias?.checked === true,
          rosto_no_cliente: true,
          origem_entrada: origemEntrada,
          navegador_offline: window.navigator?.onLine === false,
          referencia_comando: referencia,
          ...(contaEnvio ? { usar_perfil_autenticado: true, conta_esperada: contaEnvio.id, conversa: conversaConta }
            : {
              personalidade: preferencias().usuario.personalidade || "carinhoso",
              estilo: ["fofo", "animado", "objetivo", "calmo"].includes(estilo) ? estilo : "fofo",
              ...(perfil && { aprendizado: perfil.aprendizado === true }),
              perfil: perfil ? { nome: perfil.nome, apelido: perfil.apelido, cor: perfil.cor,
                preferencias: perfil.preferencias, memorias: memoria.contextoIndividual(perfil, texto) }
                : pessoa === pessoas.visitante ? { nome: nomeVisitante } : {}
            }),
          memoria_geral: memoria.contextoGeral(),
          historico: contexto
            .filter(item => ["user", "bot"].includes(item.autor))
            .slice(-12)
            .map(item => ({
              role: item.autor === "user" ? "user" : "model",
              texto: item.texto.slice(0, 4000),
              origem: item.origem
            }))
        }),
        signal: AbortSignal.timeout(32000)
      }
    );

    const dados = await window.BibouConta.lerResposta(requisicao);
    if (geracao !== geracaoConversa) return;
    if (contaEnvio && conta?.id !== contaEnvio.id) return;
    if (contaEnvio && dados.aviso_historico) avisoConta.textContent = dados.aviso_historico;
    if (pessoa === pessoas.visitante && visita !== sessaoVisitante) return;
    if (perfil && Array.isArray(dados.aprendizado)) {
      mostrarPropostasIndividuais(perfil.id, dados.aprendizado, geracao);
    }
    if (pessoa === pessoaAtiva && Array.isArray(dados.propostas_memoria)) {
      propostasGerais = dados.propostas_memoria;
      revisarGeral.hidden = !propostasGerais.length;
    }
    if (pessoa === pessoas.visitante && typeof dados.nome_informado === "string") {
      nomeVisitante = dados.nome_informado.slice(0, 60);
    }

    esconderDigitando();

    const resposta = dados.texto || "Não consegui responder agora.";
    const origensLocais = ["local", "estado_local", "raciocinio_local", "personalidade_local", "memoria_local", "memoria_ausente", "privacidade"];
    const origem = origensLocais.includes(dados.origem) ? "local" : dados.origem;
    adicionarMensagem("bot", resposta, pessoa, origem,
      dados.comando?.sucesso ? dados.comando.acoes_confirmadas : undefined);
    if (dados.expressao_conversa && window.BibouEstado.aplicarExpressao) {
      publicarExpressao(dados.expressao_conversa, contaEnvio);
    } else {
      window.BibouEstado.consultar?.();
    }
    falarResposta(resposta, pessoa);

  } catch (erro) {
    if (geracao !== geracaoConversa) return;
    if (contaEnvio && conta?.id !== contaEnvio.id) return;
    if (pessoa === pessoas.visitante && visita !== sessaoVisitante) return;
    if (contaEnvio && [401, 409].includes(erro.status)) {
      desativarConta("A sessão mudou. Selecione a conta novamente.");
      return;
    }
    esconderDigitando();

    adicionarMensagem(
      "bot",
      erro.respostaApi ? erro.message : "Não consegui me comunicar com o cérebro. Confira se a API local está rodando.",
      pessoa, "contingencia"
    );

  } finally {
    if (geracao === geracaoConversa) {
      respondendo = false;
      enviar.disabled = false;
      if (pessoa === pessoaAtiva) entrada.focus();
    }
  }
}

  function publicarExpressao(expressao, contaEnvio) {
    publicacaoRosto?.abort();
    const controle = new AbortController();
    publicacaoRosto = controle;
    fetch(window.BibouEstado.url("rosto"), {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ expressao, conversa: true, ...(contaEnvio && { conta_esperada: contaEnvio.id }) }),
      signal: AbortSignal.any([controle.signal, AbortSignal.timeout(2500)])
    }).then(async resposta => {
      if (!resposta.ok) return;
      const estado = await resposta.json();
      if (publicacaoRosto === controle) window.BibouEstado.aplicarExpressao(estado.expressao);
    }).catch(() => {}).finally(() => {
      if (publicacaoRosto === controle) publicacaoRosto = null;
    });
  }

  window.addEventListener("pagehide", () => publicacaoRosto?.abort());

  function reproduzirResposta(resposta) {
    const textoFalado = emojis.paraFala(resposta);
    if (textoFalado) window.BibouVoz?.falar(textoFalado);
  }

  function falarResposta(resposta, pessoa) {
    if (pessoa === pessoaAtiva && $("respostasFaladas").checked) reproduzirResposta(resposta);
  }

  $("repetirRespostaBibou").addEventListener("click", () => {
    const ultima = carregarHistorico().findLast(item => item.autor === "bot");
    if (ultima) reproduzirResposta(ultima.texto);
    else $("avisoMicrofone").textContent = "Ainda não há uma resposta para repetir.";
  });

  formulario.addEventListener("submit", evento => {
    evento.preventDefault();
    enviarTexto(entrada.value);
  });

  function mostrarPropostasIndividuais(id, fatos, geracao) {
    const perfil = pessoas.obter(id);
    if (!painelMemorias || !perfil?.aprendizado) return;
    for (const fato of fatos) {
      if (fato.relevante === false || (fato.chave === "favorito:cor"
        ? perfil.cor === fato.valor
        : perfil.memorias.some(item => item.chave === fato.chave && item.texto === fato.texto))) continue;
      const existentes = Array.from(painelMemorias.children);
      const anterior = existentes.find(item => item.dataset.chave === fato.chave);
      if (anterior?.dataset.texto === fato.texto) continue;
      anterior?.remove();
      const linha = document.createElement("article");
      linha.dataset.chave = fato.chave;
      linha.dataset.texto = fato.texto;
      const texto = document.createElement("p");
      texto.textContent = `Sugestão para ${perfil.nome}: ${fato.texto}`;
      linha.append(texto);
      for (const salvar of [true, false]) {
        const botao = document.createElement("button");
        botao.type = "button";
        botao.className = "conversation-reset";
        botao.textContent = salvar ? "Salvar memória" : "Dispensar";
        botao.addEventListener("click", () => {
          if (geracao !== geracaoConversa || id !== pessoaAtiva) return;
          if (!salvar) resultadoMemoria.textContent = "Sugestão dispensada.";
          else {
            try {
              resultadoMemoria.textContent = pessoas.aplicarAprendizado(id, [fato])
                ? "Memória confirmada e salva." : "Nenhuma alteração salva. Confira a permissão de aprendizado.";
            } catch {
              resultadoMemoria.textContent = "Não foi possível salvar a memória neste navegador.";
              return;
            }
          }
          linha.remove();
          painelMemorias.hidden = !painelMemorias.children.length;
        });
        linha.append(botao);
      }
      painelMemorias.append(linha);
    }
    painelMemorias.hidden = !painelMemorias.children.length;
  }

  revisarGeral.addEventListener("click", () => {
    const proposta = propostasGerais.shift();
    revisarGeral.hidden = !propostasGerais.length;
    if (!proposta || !window.confirm(`Atualizar a memória compartilhada com esta informação?\n\n${proposta.texto}`)) return;
    try {
      const salva = window.BibouMemoria.confirmarProposta(proposta);
      adicionarMensagem("bot", salva ? "Informação confirmada e salva na memória geral."
        : "Não consegui confirmar a atualização da memória geral.");
    } catch {
      adicionarMensagem("bot", "Não consegui salvar a sugestão de memória geral.");
    }
  });

  entrada.addEventListener("keydown", evento => {
    if (
      evento.key === "Enter" &&
      !evento.shiftKey &&
      !evento.isComposing
    ) {
      evento.preventDefault();
      enviarTexto(entrada.value);
    }
  });

  entrada.addEventListener("input", ajustarAltura);

  document.querySelectorAll(
    "[data-mensagem]"
  ).forEach(botao => {
    botao.addEventListener("click", () => {
      enviarTexto(botao.dataset.mensagem);
    });
  });

  // LIMPAR CONVERSA

  limpar.addEventListener("click", () => {
    const confirmar = window.confirm(
      conta ? "Limpar a conversa atual? O histórico salvo pode ser excluído na página Memória."
        : "Deseja limpar esta conversa?"
    );

    if (!confirmar) return;

    if (timerResposta !== null) {
      clearTimeout(timerResposta);
      timerResposta = null;
    }

    invalidarTurno();
    cancelarEscuta();
    window.BibouVoz?.pararFala?.();
    $("avisoMicrofone").textContent = "";
    if (conta) conversaConta = window.crypto.randomUUID().replaceAll("-", "");

    atualizarHistorico(pessoaAtiva, () => []);
    contextoPorPessoa.delete(pessoaAtiva);
    if (pessoaAtiva === pessoas.visitante) encerrarVisita();
    historico = carregarHistorico();
    renderizarHistorico();
    entrada.focus();
  });

  // ATUALIZAR PREFERÊNCIAS

  window.addEventListener("bibou:preferencias", () => {
    if (historico.length === 0) {
      renderizarHistorico();
    }
  });

  let estadoVozRosto = "espera";
  window.addEventListener("bibou:voz", evento => {
    const encerrouFala = estadoVozRosto === "fala" && ["espera", "erro"].includes(evento.detail);
    estadoVozRosto = evento.detail;
    if (encerrouFala && !document.hidden) {
      publicarExpressao("neutro", conta);
    }
    atualizarEstadoIA();
  });

  function atualizarEstadoIA() {
    const leitura = window.BibouEstado?.ultimaLeitura?.();
    const instancia = leitura?.instancia;
    if (instancia && instanciaObservada && instancia !== instanciaObservada) {
      invalidarTurno();
      cancelarEscuta();
      window.BibouVoz?.pararFala?.();
      $("avisoMicrofone").textContent = "A API reiniciou. Você pode continuar a conversa.";
    }
    if (instancia) instanciaObservada = instancia;
    const indicador = $("estadoIA");
    if (!indicador) return;
    const rosto = $("rostoChat");
    const expressao = estadoVozRosto === "escuta" ? "curioso"
      : estadoVozRosto === "processando" ? "calmo" : leitura?.expressao;
    if (rosto) rosto.dataset.voz = estadoVozRosto;
    if (rosto && expressao && rosto.dataset.expressao !== expressao) {
      const desenho = emojis.criarRosto(expressao);
      if (desenho) {
        rosto.replaceChildren(desenho);
        rosto.dataset.expressao = expressao;
      }
    }
    const lema = $("lemaBibou");
    if (lema && leitura?.lema) lema.textContent = leitura.lema;
    const ia = leitura?.gemini;
    const rotulos = {
      disponivel: "Última resposta do Gemini recebida",
      aguardando: "Gemini configurado",
      pronto_para_tentar: "Gemini pronto para nova tentativa",
      sem_configuracao: "IA local",
      local: "IA local",
      limite_atingido: "Gemini com limite de uso",
      modelo_indisponivel: "Modelo Gemini indisponível",
      acesso_recusado: "Acesso ao Gemini recusado",
      solicitacao_recusada: "Gemini recusou a consulta",
      sem_resposta: "Gemini sem resposta válida",
      falha_conexao: "Falha de conexão com Gemini",
      tempo_esgotado: "O Gemini excedeu o tempo de resposta",
      falha_integracao: "Falha na integração com o Gemini",
      servico_indisponivel: "Gemini temporariamente indisponível"
    };
    if (window.navigator?.onLine === false) {
      indicador.textContent = "Navegador offline";
      return;
    }
    const ultimo = ia?.estado === "pronto_para_tentar" && rotulos[ia.ultimo_resultado];
    indicador.textContent = ia
      ? (rotulos[ia.estado] || "Gemini em contingência")
        + (ia.espera_segundos > 0 ? ` (${ia.espera_segundos}s)` : "")
        + (ultimo ? ` · Último resultado: ${ultimo}` : "")
      : "Cérebro indisponível";
  }

  window.addEventListener("bibou:estado", atualizarEstadoIA);
  window.addEventListener("offline", atualizarEstadoIA);
  window.addEventListener("online", () => {
    atualizarEstadoIA();
    window.BibouEstado?.consultar();
  });
  atualizarEstadoIA();

  // INICIAR

  function encerrarVisita() {
    sessaoVisitante += 1;
    nomeVisitante = "";
    historicoVisitante.length = 0;
    contextoPorPessoa.delete(pessoas.visitante);
  }

  function atualizarPessoa() {
    pessoas.preencherSeletor(seletorPessoa);
    seletorPessoa.disabled = Boolean(conta);
    const nova = conta ? chaveConta(conta.id) : pessoas.ativo();
    if (nova === pessoaAtiva) return;
    if (pessoaAtiva === pessoas.visitante) encerrarVisita();
    invalidarTurno();
    cancelarEscuta();
    window.BibouVoz?.pararFala?.();
    pessoaAtiva = nova;
    if (compartilharPreferencias) compartilharPreferencias.checked = false;
    selecionarAjustesVoz();
    $("avisoMicrofone").textContent = "";
    propostasGerais = [];
    revisarGeral.hidden = true;
    entrada.value = "";
    limparPreviaEmojis();
    ajustarAltura();
    historico = carregarHistorico();
    renderizarHistorico();
  }

  function desativarConta(mensagem = "") {
    if (!conta) return;
    contextoPorPessoa.delete(chaveConta(conta.id));
    conta = null;
    conversaConta = null;
    historicoConta = [];
    usarConta.textContent = "Usar conta local";
    avisoConta.textContent = mensagem;
    atualizarPessoa();
  }

  window.addEventListener("storage", evento => {
    if (evento.key !== "bibou_sessao_alterada") return;
    versaoConta += 1;
    desativarConta("A sessão mudou. Selecione a conta novamente.");
  });

  usarConta.addEventListener("click", async () => {
    if (conta) {
      desativarConta();
      return;
    }
    usarConta.disabled = true;
    const versao = ++versaoConta;
    try {
      const registro = await window.BibouConta.requisicao("conta/perfil");
      if (versao !== versaoConta) return;
      conversaConta = window.crypto.randomUUID().replaceAll("-", "");
      conta = registro;
      usarConta.textContent = "Voltar ao chat do navegador";
      avisoConta.textContent = `Conta ativa: ${conta.dados.nome}`;
      atualizarPessoa();
    } catch (erro) {
      if (versao !== versaoConta) return;
      avisoConta.textContent = erro.status === 401 ? "Entre na sua conta local pela página Pessoas." : "A conta local está indisponível.";
    } finally {
      usarConta.disabled = false;
    }
  });

  pessoas.preencherSeletor(seletorPessoa);
  seletorPessoa.addEventListener("change", () => {
    if (seletorPessoa.value === "cadastrar") {
      seletorPessoa.value = pessoas.ativo();
      window.location.assign("pessoas.html?novo=1");
    } else {
      pessoas.confirmarIdentidade(seletorPessoa.value);
    }
  });
  window.addEventListener("bibou:pessoas", atualizarPessoa);
  historico = carregarHistorico();
  renderizarHistorico();
  ajustarAltura();
  function selecionarAjustesVoz() {
    const perfil = conta ? `conta:${conta.id}`
      : pessoas.obter(pessoaAtiva) ? `navegador:${pessoaAtiva}` : null;
    window.BibouVoz?.selecionarPerfil?.(perfil);
  }

  selecionarAjustesVoz();
  cancelarEscuta = window.BibouVoz?.conectarPainel?.($, async texto => {
    if (respondendo) {
      entrada.value = texto;
      ajustarAltura();
      await tentarParada(texto, pessoaAtiva);
      return;
    }
    await enviarTexto(texto.slice(0, entrada.maxLength), "microfone");
  }) || cancelarEscuta;

  console.log("BIBOU OS — Conversar Premium carregado!");
});
