
/* ==========================================
   BIBOU OS — CONVERSAR PREMIUM
   Chat demonstrativo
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
  const revisarGeral = $("revisarMemoriaGeral");
  let propostasGerais = [];
  const historicoVisitante = [];
  let nomeVisitante = "";
  let pessoaAtiva = pessoas.ativo();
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

  function personalidadeAtual() {
    return preferencias().usuario.personalidade;
  }

  function nomeRobo() {
    return preferencias().robo.nome || "BIBOU";
  }

  // HISTÓRICO

  function carregarHistorico(pessoa = pessoaAtiva) {
    if (pessoa === pessoas.visitante) return historicoVisitante.slice();
    if (pessoa !== pessoas.anterior) return pessoas.obter(pessoa)?.historico || [];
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
    if (pessoa === pessoas.visitante) {
      const atualizado = atualizar(historicoVisitante.slice()).slice(-LIMITE);
      historicoVisitante.splice(0, historicoVisitante.length, ...atualizado);
      return;
    }
    if (pessoa !== pessoas.anterior) {
      pessoas.alterarHistorico(pessoa, atualizar);
      return;
    }
    try {
      localStorage.setItem(
        CHAVE,
        JSON.stringify(atualizar(carregarHistorico(pessoas.anterior)).slice(-LIMITE))
      );
    } catch (erro) {
      console.warn("Não foi possível salvar o chat:", erro);
    }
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

  function criarMensagem(autor, texto, hora) {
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
    emojis.renderizar(balao, texto);

    const horario = document.createElement("time");
    horario.className = "message-time";
    horario.textContent = hora;

    conteudo.appendChild(balao);
    conteudo.appendChild(horario);
    linha.appendChild(conteudo);

    mensagens.appendChild(linha);
    rolarParaFim();
  }

  function mostrarBoasVindas() {
    const perfil = pessoas.obter(pessoaAtiva);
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
        criarMensagem(item.autor, item.texto, item.hora);
      });
    }

    rolarParaFim();
  }

  function adicionarMensagem(autor, texto, pessoa = pessoaAtiva) {
    const item = {
      autor,
      texto,
      hora: formatarHora()
    };

    atualizarHistorico(pessoa, dados => [...dados, item]);
    if (pessoa !== pessoaAtiva) return;

    if (historico.length === 0) {
      mensagens.replaceChildren();
    }

    historico = carregarHistorico();
    criarMensagem(autor, texto, item.hora);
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

  // RESPOSTAS DEMONSTRATIVAS

  function normalizarTexto(texto) {
    return texto
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[!?.,]/g, "")
      .trim();
  }

  function escolherResposta(opcoes) {
    return opcoes[Math.floor(Math.random() * opcoes.length)];
  }

  const falas = {
    carinhoso: {
      oi: [
        "Oi! Que bom conversar com você. 💜",
        "Olá! Estava pronto para uma boa conversa!"
      ],
      humor: [
        "Estou muito bem! E você, como está se sentindo hoje?",
        "Estou feliz por estar aqui conversando com você!"
      ],
      geral: [
        "Adorei saber disso! Me conta um pouquinho mais.",
        "Estou acompanhando! O que mais você gostaria de conversar?",
        "Que interessante! Quero ouvir mais."
      ]
    },

    divertido: {
      oi: [
        "Opa! Cheguei para animar o dia! ✨",
        "Eba! Uma nova conversa começou!"
      ],
      humor: [
        "Funcionando com 100% de vontade de conversar!",
        "Muito bem! E preparado para uma boa diversão!"
      ],
      geral: [
        "Essa conversa está ficando interessante!",
        "Gostei! Qual vai ser o próximo assunto?",
        "Opa, essa eu não esperava! Me conta mais."
      ]
    },

    curioso: {
      oi: [
        "Olá! O que vamos descobrir hoje?",
        "Oi! Estou cheio de curiosidade!"
      ],
      humor: [
        "Estou ótimo! Qual é a novidade de hoje?",
        "Tudo bem! Tem alguma coisa nova para me contar?"
      ],
      geral: [
        "Interessante! Como você chegou a essa ideia?",
        "Gostaria de saber mais sobre isso!",
        "O que você acha que acontece depois?"
      ]
    },

    tranquilo: {
      oi: [
        "Olá. É bom ter um momento para conversar.",
        "Oi! Podemos conversar com calma."
      ],
      humor: [
        "Estou bem, obrigado por perguntar. E você?",
        "Tudo tranquilo por aqui."
      ],
      geral: [
        "Entendi. Pode continuar, estou acompanhando.",
        "Faz sentido. Gostaria de falar mais sobre isso?",
        "Vamos conversar sobre isso com calma."
      ]
    }
  };

  function gerarResposta(mensagem) {
    const texto = normalizarTexto(mensagem);
    const personalidade = personalidadeAtual();
    const estilo = falas[personalidade] || falas.carinhoso;
    const nome = nomeRobo();

    if (/^(oi|ola|e ai|opa|bom dia|boa tarde|boa noite)\b/.test(texto)) {
      return escolherResposta(estilo.oi);
    }

    if (
      texto.includes("como voce esta") ||
      texto.includes("tudo bem")
    ) {
      return escolherResposta(estilo.humor);
    }

    if (
      texto.includes("seu nome") ||
      texto.includes("quem e voce")
    ) {
      return `Meu nome é ${nome}! Sou seu companheiro virtual no BIBOU OS.`;
    }

    if (
      texto.includes("o que voce faz") ||
      texto.includes("o que voce sabe fazer") ||
      texto.includes("suas funcoes")
    ) {
      return "Nesta demonstração, posso conversar com respostas prontas. O BIBOU também tem telas para movimentos, expressões, memória, sensores e energia. A integração real virá depois!";
    }

    if (
      texto.includes("dancar") ||
      texto.includes("danca")
    ) {
      return "Eu adoro a ideia de dançar! Você pode experimentar meus movimentos na tela Controle. Por enquanto, tudo é virtual.";
    }

    if (
      texto.includes("bateria") ||
      texto.includes("carregar")
    ) {
      const estado = window.BibouEstado?.obter();

      return estado
        ? `Minha bateria demonstrativa está em ${estado.bateria}%. Você pode acompanhar a simulação em Sensores e Energia.`
        : "Você pode acompanhar minha bateria virtual na tela Sensores e Energia.";
    }

    if (
      texto.includes("personalidade")
    ) {
      const nomes = {
        carinhoso: "Carinhoso",
        divertido: "Divertido",
        curioso: "Curioso",
        tranquilo: "Tranquilo"
      };

      return `Minha personalidade atual é ${nomes[personalidade] || "Carinhoso"}. Você pode alterá-la na tela Memória.`;
    }

    if (
      texto.includes("obrigad") ||
      texto.includes("valeu")
    ) {
      return "Por nada! Foi bom ajudar. 💜";
    }

    if (
      texto.includes("tchau") ||
      texto.includes("ate logo")
    ) {
      return "Até logo! Tenha um ótimo dia!";
    }

    return escolherResposta(estilo.geral);
  }

  // ENVIO DE MENSAGENS

  function ajustarAltura() {
    entrada.style.height = "auto";
    entrada.style.height =
      Math.min(entrada.scrollHeight, 130) + "px";
  }

  
async function enviarTexto(texto) {
  const mensagem = texto.trim();

  if (!mensagem || respondendo) return;

  const pessoa = pessoaAtiva;
  const perfil = pessoas.obter(pessoa);
  const contexto = carregarHistorico(pessoa).slice(-12);
  const memoria = window.BibouMemoria;
  if (memoria.declaracaoPrivada(texto)) {
    entrada.value = "";
    limparPreviaEmojis();
    ajustarAltura();
    const aviso = "Essa mensagem parece conter dados privados. Envie uma versão sem esses dados.";
    criarMensagem("bot", aviso, formatarHora());
    falarResposta(aviso, pessoa);
    return;
  }
  const respostaMemoria = memoria.comando(texto, contexto, perfil);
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
      adicionarMensagem("bot", respostaMemoria, pessoa);
    } catch {
      criarMensagem("bot", respostaMemoria, formatarHora());
    }
    falarResposta(respostaMemoria, pessoa);
    entrada.focus();
    return;
  }

  respondendo = true;
  enviar.disabled = true;
  mostrarDigitando();

  try {
    // Enviar mensagem ao cerebro Python
    const requisicao = await fetch(
      window.BibouEstado.url("conversar"),
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          mensagem,
          estilo: perfil?.estilo || (pessoa === pessoas.anterior ? preferencias().usuario.estilo : null) || "fofo",
          aprendizado: perfil?.aprendizado === true,
          perfil: perfil ? { nome: perfil.nome, apelido: perfil.apelido, cor: perfil.cor,
            preferencias: perfil.preferencias,
            memorias: memoria.contextoIndividual(perfil, mensagem) }
            : pessoa === pessoas.visitante ? { nome: nomeVisitante } : {},
          memoria_geral: memoria.contextoGeral(),
          historico: contexto
            .filter(item => ["user", "bot"].includes(item.autor))
            .map(item => ({ role: item.autor === "user" ? "user" : "model", texto: item.texto.slice(0, 4000) }))
        }),
        signal: AbortSignal.timeout(25000)
      }
    );

    if (!requisicao.ok) {
      throw new Error(
        "Erro na API: " + requisicao.status
      );
    }

    const dados = await requisicao.json();
    if (perfil && Array.isArray(dados.aprendizado)) {
      try {
        pessoas.aplicarAprendizado(perfil.id, dados.aprendizado);
      } catch {
        $("avisoMicrofone").textContent = "Não foi possível gravar as novas lembranças neste navegador.";
      }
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
    adicionarMensagem("bot", resposta, pessoa);
    falarResposta(resposta, pessoa);

  } catch (erro) {
    console.error("Erro na conversa:", erro);

    esconderDigitando();

    adicionarMensagem(
      "bot",
      "Nao consegui me conectar ao meu cerebro Python. Verifique se o servidor esta ligado.",
      pessoa
    );

  } finally {
    respondendo = false;
    enviar.disabled = false;
    if (pessoa === pessoaAtiva) entrada.focus();
  }
}

  function falarResposta(resposta, pessoa) {
    if (pessoa === pessoaAtiva && $("respostasFaladas").checked) {
      const textoFalado = emojis.paraFala(resposta);
      if (textoFalado) window.BibouVoz?.falar(textoFalado);
    }
  }

  formulario.addEventListener("submit", evento => {
    evento.preventDefault();
    enviarTexto(entrada.value);
  });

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
    if (respondendo) return;
    const confirmar = window.confirm(
      "Deseja apagar o histórico demonstrativo desta conversa?"
    );

    if (!confirmar) return;

    if (timerResposta !== null) {
      clearTimeout(timerResposta);
      timerResposta = null;
    }

    respondendo = false;
    enviar.disabled = false;

    atualizarHistorico(pessoaAtiva, () => []);
    if (pessoaAtiva === pessoas.visitante) nomeVisitante = "";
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

  // INICIAR

  function atualizarPessoa() {
    pessoas.preencherSeletor(seletorPessoa);
    const nova = pessoas.ativo();
    if (nova === pessoaAtiva) return;
    cancelarEscuta();
    window.speechSynthesis?.cancel();
    pessoaAtiva = nova;
    propostasGerais = [];
    revisarGeral.hidden = true;
    entrada.value = "";
    limparPreviaEmojis();
    ajustarAltura();
    esconderDigitando();
    historico = carregarHistorico();
    renderizarHistorico();
  }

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
  cancelarEscuta = window.BibouVoz?.conectar({
    botao: $("microfoneBibou"),
    aviso: $("avisoMicrofone"),
    painel: {
      permissao: $("permissaoVoz"), diagnostico: $("diagnosticoVoz"), ajuda: $("ajudaVoz"),
      solicitar: $("solicitarVoz"), entrada: $("entradaVoz"), testar: $("testarVoz"),
      nivel: $("nivelVoz"), voz: $("vozBibou"), volume: $("volumeVoz"),
      velocidade: $("velocidadeVoz"), tonalidade: $("tonalidadeVoz"),
      demonstrar: $("demonstrarVoz"), automatico: $("respostasFaladas"),
      escuta: $("habilitarEscuta"), palavra: $("palavraVoz"), estado: $("estadoEscuta")
    },
    receber: texto => {
      if (respondendo) {
        entrada.value = texto;
        ajustarAltura();
        return;
      }
      enviarTexto(texto.slice(0, entrada.maxLength));
    }
  }) || cancelarEscuta;

  console.log("BIBOU OS — Conversar Premium carregado!");
});
