
/* ==========================================
   BIBOU OS — CONFIGURAÇÕES PREMIUM
========================================== */

document.addEventListener("DOMContentLoaded", () => {
  "use strict";

  const $ = id => document.getElementById(id);
  const CHAVE = "bibou_os_configuracoes_v1";
  let versaoPerfilVoz = 0;
  const cancelarEscutaVoz = window.BibouVoz?.conectarPainel($);

  async function atualizarPerfilVoz() {
    const versao = ++versaoPerfilVoz;
    cancelarEscutaVoz?.();
    window.BibouVoz?.pararFala();
    $("controlesVoz").inert = true;
    $("perfilVoz").textContent = "Carregando preferências de voz…";
    let conta;
    try {
      conta = await window.BibouConta.requisicao("conta/perfil");
    } catch (erro) {
      if (versao !== versaoPerfilVoz) return;
      if (erro.status !== 401) {
        $("perfilVoz").textContent = "Conta indisponível. Abra Configurações pelo servidor local do BIBOU.";
        return;
      }
    }
    if (versao !== versaoPerfilVoz) return;
    const pessoas = window.BibouPessoas;
    const perfil = pessoas?.obter(pessoas.ativo());
    window.BibouVoz?.selecionarPerfil(conta ? `conta:${conta.id}` : perfil ? `navegador:${perfil.id}` : null);
    $("perfilVoz").textContent = conta ? `Preferências de voz de ${conta.dados.nome}`
      : perfil ? `Preferências de voz de ${perfil.nome}` : "Preferências de voz deste navegador";
    $("avisoMicrofone").textContent = "";
    $("controlesVoz").inert = false;
  }

  window.addEventListener("storage", evento => {
    if (evento.key === "bibou_sessao_alterada") atualizarPerfilVoz();
  });
  atualizarPerfilVoz();

  const consultarDiagnostico = $("consultarDiagnostico");
  const verificarIntegridade = $("verificarIntegridade");
  async function carregarDiagnostico(completo = false) {
    consultarDiagnostico.disabled = verificarIntegridade.disabled = true;
    $("avisoDiagnostico").textContent = "Consultando a API local…";
    try {
      const rota = completo ? "/api/diagnostico?integridade=completa" : "/api/diagnostico";
      const resposta = await fetch(rota, { cache: "no-store", signal: AbortSignal.timeout(4000) });
      const dados = await window.BibouConta.lerResposta(resposta);
      const simNao = valor => valor ? "Sim" : "Não";
      const linhas = [
        ["Versão", dados.versao],
        ["Início da API", new Date(dados.iniciado_em).toLocaleString("pt-BR")],
        ["Instância", dados.instancia],
        ["Código em dia", simNao(dados.codigo_atual)],
        ["Modo", dados.modo],
        ["Simulador conectado", simNao(dados.simulador.conectado)],
        ["Watchdog virtual", simNao(dados.watchdog)],
        ["Banco local", ({ integro: "Íntegro", ausente: "Ainda ausente",
          inconsistente: "Inconsistente", indisponivel: "Indisponível" })[dados.sqlite.estado]],
        ["Backups locais", dados.backups_locais],
        ["Gemini", dados.gemini.estado],
        ["Piper", ({
          dependencia_ausente: "Dependência ausente", sem_configuracao: "Modelo não configurado",
          modelo_ausente: "Modelo ou ficha ausente", modelo_invalido: "Arquivo de modelo vazio",
          modelo_inacessivel: "Arquivo inacessível", arquivos_disponiveis: "Arquivos disponíveis para síntese"
        })[dados.piper_estado] || (dados.piper_configurado ? "Configurado" : "Não configurado")],
        ["IA generativa offline configurada", simNao(dados.ollama_configurado)]
      ];
      const elementos = linhas.map(([rotulo, valor]) => {
        const linha = document.createElement("div");
        const termo = document.createElement("dt");
        const descricao = document.createElement("dd");
        termo.textContent = rotulo;
        descricao.textContent = valor;
        linha.append(termo, descricao);
        return linha;
      });
      $("resultadoDiagnostico").replaceChildren(...elementos);
      verificarIntegridade.hidden = dados.modo !== "desenvolvedor";
      $("painelLogs").hidden = !dados.logs_ativos;
      $("eventosDiagnostico").textContent = Object.values(dados.registros || {}).flat().join("\n");
      $("avisoDiagnostico").textContent = completo ? "Verificação completa finalizada." : "Diagnóstico atualizado.";
    } catch {
      $("resultadoDiagnostico").replaceChildren();
      $("painelLogs").hidden = verificarIntegridade.hidden = true;
      $("avisoDiagnostico").textContent = "Diagnóstico indisponível. Confira se a API atual está em execução.";
    } finally {
      consultarDiagnostico.disabled = verificarIntegridade.disabled = false;
    }
  }
  consultarDiagnostico.addEventListener("click", () => carregarDiagnostico());
  verificarIntegridade.addEventListener("click", () => carregarDiagnostico(true));

  const sidebar = $("sidebar");
  const menuToggle = $("menuToggle");
  const overlay = $("overlay");
  const toast = $("toast");

  const buscar = $("buscarDispositivos");
  const conectar = $("conectar");
  const desconectar = $("desconectar");
  const resultadoBusca = $("resultadoBusca");

  let tentativaConexao = 0;
  let timerToast = null;
  let conexao = "desconectado";

  const padrao = () => ({
    nome: "BIBOU",
    modo: "wifi",
    sons: true,
    notificacoes: true,
    animacoes: true,
    intensidade: 70
  });

  function carregar() {
    try {
      const salvo = JSON.parse(localStorage.getItem(CHAVE));

      if (!salvo || typeof salvo !== "object" ||
          Array.isArray(salvo)) {
        return padrao();
      }

      return {
        ...padrao(),
        ...salvo,
        nome: typeof salvo.nome === "string"
          ? salvo.nome : "BIBOU",
        modo: ["wifi", "bluetooth", "automatico"].includes(salvo.modo)
          ? salvo.modo : "wifi",
        sons: typeof salvo.sons === "boolean"
          ? salvo.sons : true,
        notificacoes: typeof salvo.notificacoes === "boolean"
          ? salvo.notificacoes : true,
        animacoes: typeof salvo.animacoes === "boolean"
          ? salvo.animacoes : true,
        intensidade: Number.isFinite(Number(salvo.intensidade))
          ? Math.max(0, Math.min(100, Number(salvo.intensidade)))
          : 70
      };
    } catch {
      return padrao();
    }
  }

  let dados = carregar();

  function salvar() {
    try {
      localStorage.setItem(CHAVE, JSON.stringify(dados));

      window.dispatchEvent(
        new CustomEvent("bibou:preferencias", {
          detail: { origem: "configuracoes" }
        })
      );

      window.BibouPreferencias?.atualizarElementos?.();

      return true;
    } catch {
      mostrarToast("Não foi possível salvar neste navegador.", true);
      return false;
    }
  }

  // MENU

  function fecharMenu() {
    sidebar?.classList.remove("aberto");

    if (overlay) overlay.hidden = true;

    menuToggle?.setAttribute("aria-expanded", "false");
  }

  menuToggle?.addEventListener("click", () => {
    const aberto = sidebar.classList.toggle("aberto");

    if (overlay) overlay.hidden = !aberto;

    menuToggle.setAttribute("aria-expanded", String(aberto));
  });

  overlay?.addEventListener("click", fecharMenu);

  document.addEventListener("keydown", evento => {
    if (evento.key === "Escape") fecharMenu();
  });

  // NOTIFICAÇÕES

  function mostrarToast(mensagem, forcar = false) {
    if (!dados.notificacoes && !forcar) return;

    clearTimeout(timerToast);

    toast.textContent = mensagem;
    toast.classList.add("visivel");

    timerToast = setTimeout(() => {
      toast.classList.remove("visivel");
    }, 3000);
  }

  // SOM LOCAL OPCIONAL

  function tocarSom() {
    if (!dados.sons) return;

    try {
      const AudioContextClass =
        window.AudioContext || window.webkitAudioContext;

      if (!AudioContextClass) return;

      const contexto = new AudioContextClass();
      const oscilador = contexto.createOscillator();
      const ganho = contexto.createGain();

      oscilador.type = "sine";

      oscilador.frequency.setValueAtTime(
        620, contexto.currentTime
      );

      oscilador.frequency.exponentialRampToValueAtTime(
        840, contexto.currentTime + 0.12
      );

      ganho.gain.setValueAtTime(
        0.0001, contexto.currentTime
      );

      ganho.gain.exponentialRampToValueAtTime(
        0.035, contexto.currentTime + 0.02
      );

      ganho.gain.exponentialRampToValueAtTime(
        0.0001, contexto.currentTime + 0.16
      );

      oscilador.connect(ganho);
      ganho.connect(contexto.destination);

      oscilador.start();
      oscilador.stop(contexto.currentTime + 0.17);

      oscilador.onended = () => {
        contexto.close().catch(() => {});
      };
    } catch {
      // O aplicativo continua sem áudio.
    }
  }

  // APLICAR PREFERÊNCIAS

  function aplicarConfiguracoes() {
    $("nomeRobo").value = dados.nome;
    $("modoConexao").value = dados.modo;
    $("sonsAtivos").checked = dados.sons;
    $("notificacoesAtivas").checked = dados.notificacoes;
    $("animacoesAtivas").checked = dados.animacoes;
    $("intensidadeEfeitos").value = dados.intensidade;

    $("intensidadeValor").textContent =
      `${dados.intensidade}%`;

    $("nomeDispositivo").textContent = dados.nome;
    $("nomeEncontrado").textContent = dados.nome;

    document.querySelectorAll("[data-bibou-nome]")
      .forEach(elemento => {
        elemento.textContent = dados.nome;
      });

    document.body.classList.toggle(
      "cfg-no-animation",
      !dados.animacoes
    );

    const intensidade = dados.intensidade / 100;
    const robo = document.querySelector(".cfg-robot");

    if (robo) {
      robo.style.filter =
        `drop-shadow(0 0 ${intensidade * 25}px rgba(169,120,255,${intensidade * 0.7}))`;
    }
  }

  $("intensidadeEfeitos").addEventListener("input", () => {
    $("intensidadeValor").textContent =
      `${$("intensidadeEfeitos").value}%`;
  });

  $("formConfiguracoes").addEventListener("submit", async evento => {
    evento.preventDefault();

    const nome = $("nomeRobo").value.trim();

    if (!nome) {
      mostrarToast("Digite um nome para o BIBOU.", true);
      return;
    }

    const anteriores = { ...dados };

    dados.nome = nome;
    dados.modo = $("modoConexao").value;
    dados.sons = $("sonsAtivos").checked;
    dados.notificacoes = $("notificacoesAtivas").checked;
    dados.animacoes = $("animacoesAtivas").checked;
    dados.intensidade = Number(
      $("intensidadeEfeitos").value
    );

    if ($("salvarConfiguracaoCentral").checked) {
      try {
        await window.BibouConta.requisicao("armazenamento/configuracao", "PUT", {
          nome: dados.nome, modo: dados.modo, sons: dados.sons, notificacoes: dados.notificacoes,
          animacoes: dados.animacoes, intensidade: dados.intensidade
        });
      } catch (erro) {
        dados = anteriores;
        aplicarConfiguracoes();
        mostrarToast(erro.message || "Falha ao salvar no SQLite.", true);
        return;
      }
    }
    if (salvar()) {
      aplicarConfiguracoes();
      tocarSom();
      mostrarToast("Configurações salvas!", true);
    } else {
      dados = anteriores;
      aplicarConfiguracoes();
    }
  });

  // CONEXÃO COM O SIMULADOR

  function definirConexao(status, descricao) {
    conexao = status;

    const elemento = $("statusConexao");
    elemento.className = "cfg-status";

    const textos = {
      desconectado: "● Desconectado",
      buscando: "◌ Procurando...",
      encontrado: "● Dispositivo encontrado",
      conectando: "◌ Conectando...",
      conectado: "● Conectado (simulação)"
    };

    elemento.textContent = textos[status];

    if (status === "conectado") {
      elemento.classList.add("connected");
    } else if (
      status === "buscando" ||
      status === "conectando" ||
      status === "encontrado"
    ) {
      elemento.classList.add("searching");
    } else {
      elemento.classList.add("disconnected");
    }

    $("descricaoConexao").textContent = descricao;

    buscar.disabled = status !== "desconectado";
    conectar.disabled = status !== "encontrado";
    desconectar.disabled = status === "desconectado";

    if (status === "conectado") {
      resultadoBusca.hidden = true;
    }

  }

  async function verificarSimulador(status, sucesso) {
    const tentativa = ++tentativaConexao;
    definirConexao(status, "Consultando o cérebro Python…");
    const leitura = await window.BibouEstado.consultar();
    if (tentativa !== tentativaConexao) return;
    if (!leitura) {
      definirConexao("desconectado", "Não foi possível acessar o ESP32 virtual.");
      return;
    }
    definirConexao(sucesso, sucesso === "conectado"
      ? "A API Python confirmou a conexão com o ESP32 virtual."
      : "Um ESP32 virtual está disponível.");
    resultadoBusca.hidden = sucesso === "conectado";
    tocarSom();
  }

  buscar.addEventListener("click", () => verificarSimulador("buscando", "encontrado"));
  conectar.addEventListener("click", () => verificarSimulador("conectando", "conectado"));
  desconectar.addEventListener("click", () => {
    tentativaConexao++;
    resultadoBusca.hidden = true;
    definirConexao("desconectado", "Sessão de diagnóstico encerrada nesta página.");
    tocarSom();
  });

  window.addEventListener("bibou:estado", () => {
    if ((conexao === "conectado" || conexao === "encontrado") && !window.BibouEstado.ultimaLeitura()) {
      resultadoBusca.hidden = true;
      definirConexao("desconectado", "Conexão com o simulador perdida.");
    }
  });

  // TESTE DE NOTIFICAÇÃO

  $("testarNotificacao").addEventListener("click", () => {
    tocarSom();

    mostrarToast(
      "Esta é uma notificação de teste do BIBOU OS!",
      true
    );
  });

  // RESTAURAR CONFIGURAÇÕES

  $("restaurarConfiguracoes").addEventListener("click", () => {
    const confirmar = window.confirm(
      "Restaurar as configurações iniciais desta tela?"
    );

    if (!confirmar) return;

    const anteriores = { ...dados };

    dados = padrao();

    if (!salvar()) {
      dados = anteriores;
      return;
    }

    aplicarConfiguracoes();

    tentativaConexao++;


    resultadoBusca.hidden = true;
    buscar.textContent = "⌕ Buscar dispositivo";

    definirConexao(
      "desconectado",
      "Nenhuma sessão de diagnóstico ativa."
    );

    mostrarToast("Configurações restauradas!", true);
  });

  // ATUALIZAÇÕES ENTRE ABAS

  window.addEventListener("storage", evento => {
    if (evento.key !== CHAVE) return;

    dados = carregar();
    aplicarConfiguracoes();
  });

  // LIMPEZA

  window.addEventListener("pagehide", () => {
    tentativaConexao++;
    clearTimeout(timerToast);
  });

  // INICIALIZAÇÃO

  aplicarConfiguracoes();
  window.BibouConta?.requisicao("armazenamento/configuracao").then(({ configuracao }) => {
    if (Object.keys(configuracao).length) {
      dados = { ...dados, ...configuracao };
      aplicarConfiguracoes();
    }
  }).catch(() => {});

  // O pareamento virtual é temporário.
  // Não é restaurado automaticamente ao abrir a página.
  definirConexao(
    "desconectado",
    "Nenhuma sessão de diagnóstico ativa."
  );

  console.log(
    "BIBOU OS — Configurações Premium carregadas!"
  );
});
