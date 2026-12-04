(() => {
  "use strict";

  const preferencias = ["bibou_os_configuracoes_v1", "bibou_voz_v1", "bibou_os_olhos_v1"];
  const chaves = ["bibou_pessoas_v1", "bibou_memoria_geral_v1", "bibou_os_memoria_v1",
    "bibou_os_chat_premium_v1", ...preferencias];
  const categorias = [
    ["perfis", "Perfis e dados cadastrais"],
    ["memorias_individuais", "Memórias individuais", true],
    ["memorias_gerais", "Memórias gerais"],
    ["memorias_legadas", "Memórias antigas sem perfil"],
    ["historicos_perfis", "Conversas de perfis", true],
    ["historicos_sem_perfil", "Conversas antigas sem perfil"],
    ["preferencias_perfis", "Estilos e seleção de perfil", true],
    ["preferencias_navegador", "Preferências do navegador"],
    ["memoria_python", "Memória do cérebro em JSON"]
  ];
  const formulario = document.getElementById("formMigrarArmazenamento");
  const resultado = document.getElementById("resultadoMigracao");
  const botao = formulario.querySelector('button[type="submit"]');
  const previa = document.getElementById("verPreviaMigracao");
  const grupo = document.getElementById("categoriasMigracao");
  const lista = document.getElementById("listaCategoriasMigracao");
  const opcoes = new Map();
  let fontes;
  const teste = document.getElementById("testarMigracao");
  const resultadoTeste = document.getElementById("resultadoTesteMigracao");

  function paginaDaApi() {
    return new URL(window.BibouEstado.url("armazenamento/perfis")).origin === window.location.origin;
  }

  function contagens(dados, memoriaPython) {
    const pessoas = dados.bibou_pessoas_v1 || {};
    const perfis = pessoas.pessoas || [];
    const { memorias = [], ...ajustes } = dados.bibou_os_memoria_v1 || {};
    return {
      perfis: perfis.length,
      memorias_individuais: perfis.reduce((total, perfil) => total + (perfil.memorias?.length || 0), 0),
      memorias_gerais: dados.bibou_memoria_geral_v1?.length || 0,
      memorias_legadas: memorias.length,
      historicos_perfis: perfis.reduce((total, perfil) => total + (perfil.historico?.length || 0), 0),
      historicos_sem_perfil: dados.bibou_os_chat_premium_v1?.length || 0,
      preferencias_perfis: perfis.filter(perfil => Object.hasOwn(perfil, "estilo")).length + Number(Object.hasOwn(pessoas, "ativa")),
      preferencias_navegador: Object.keys(ajustes).length
        + preferencias.reduce((total, chave) => total + Object.keys(dados[chave] || {}).length, 0),
      memoria_python: memoriaPython
    };
  }

  function fontesSelecionadas(selecao) {
    const inclui = categoria => selecao.includes(categoria);
    const dados = {};
    if (inclui("perfis") || inclui("preferencias_perfis")) {
      const { pessoas = [], ativa } = fontes.bibou_pessoas_v1 || {};
      dados.bibou_pessoas_v1 = {
        pessoas: pessoas.map(({ memorias, historico, estilo, ...perfil }) => ({
          ...perfil,
          ...(inclui("preferencias_perfis") && { estilo }),
          ...(inclui("memorias_individuais") && { memorias }),
          ...(inclui("historicos_perfis") && { historico })
        })),
        ...(inclui("preferencias_perfis") && { ativa })
      };
    }
    if (inclui("memorias_gerais")) dados.bibou_memoria_geral_v1 = fontes.bibou_memoria_geral_v1;
    if (inclui("historicos_sem_perfil")) dados.bibou_os_chat_premium_v1 = fontes.bibou_os_chat_premium_v1;
    const { memorias, ...ajustes } = fontes.bibou_os_memoria_v1 || {};
    if (fontes.bibou_os_memoria_v1 && (inclui("preferencias_navegador") || inclui("memorias_legadas"))) {
      dados.bibou_os_memoria_v1 = {
        ...(inclui("preferencias_navegador") && ajustes),
        ...(inclui("memorias_legadas") && { memorias })
      };
    }
    if (inclui("preferencias_navegador")) {
      for (const chave of preferencias) dados[chave] = fontes[chave];
    }
    return dados;
  }

  function atualizarSelecao() {
    for (const [id, , depende] of categorias) {
      const opcao = opcoes.get(id);
      opcao.disabled = opcao.dataset.bloqueada === "true" || opcao.dataset.vazia === "true"
        || (depende && !opcoes.get("perfis").checked);
      if (opcao.disabled) opcao.checked = false;
    }
    botao.disabled = ![...opcoes.values()].some(opcao => opcao.checked);
  }

  previa.addEventListener("click", async () => {
    if (!paginaDaApi()) {
      resultado.textContent = "Abra Memória pelo endereço da API local. Cada endereço tem seu próprio armazenamento no navegador.";
      return;
    }
    previa.disabled = true;
    botao.disabled = true;
    grupo.hidden = true;
    fontes = undefined;
    try {
      const dados = {};
      for (const chave of chaves) {
        const valor = window.localStorage.getItem(chave);
        if (valor !== null) dados[chave] = JSON.parse(valor);
      }
      const resposta = await fetch(window.BibouEstado.url("armazenamento/previa-migracao"));
      if (!resposta.ok) throw new Error("Prévia indisponível");
      const retorno = await resposta.json();
      const permitidas = retorno.categorias_permitidas;
      const totais = contagens(dados, retorno.memoria_python);
      if (permitidas && dados.bibou_os_memoria_v1) {
        const { memorias, ...ajustes } = dados.bibou_os_memoria_v1;
        totais.preferencias_navegador -= Object.keys(ajustes).length;
        delete dados.bibou_os_memoria_v1;
      }
      lista.replaceChildren();
      for (const [id, rotulo] of categorias) {
        const opcao = document.createElement("input");
        opcao.type = "checkbox";
        opcao.dataset.vazia = String(totais[id] === 0);
        opcao.dataset.bloqueada = String(Boolean(permitidas && !permitidas.includes(id)));
        opcao.addEventListener("change", atualizarSelecao);
        opcoes.set(id, opcao);
        const linha = document.createElement("label");
        const bloqueio = opcao.dataset.bloqueada === "true" ? " · cópia bloqueada nesta etapa" : "";
        linha.append(opcao, ` ${rotulo} (${totais[id]})${bloqueio}`);
        lista.append(linha);
      }
      fontes = dados;
      atualizarSelecao();
      grupo.hidden = false;
      resultado.textContent = "Selecione as categorias que deseja copiar.";
    } catch {
      resultado.textContent = "Não foi possível gerar a prévia. Revise as fontes locais.";
    } finally {
      previa.disabled = false;
    }
  });

  teste.addEventListener("click", async () => {
    if (!paginaDaApi()) {
      const pagina = new URL("/site/html/memoria.html", window.BibouEstado.url("armazenamento/testar-migracao"));
      window.location.assign(pagina.href);
      return;
    }
    teste.disabled = true;
    resultadoTeste.textContent = "Executando o teste com dados fictícios…";
    try {
      const resposta = await fetch(window.BibouEstado.url("armazenamento/testar-migracao"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}"
      });
      const dados = await resposta.json();
      resultadoTeste.textContent = resposta.ok && dados.persistiu && dados.sem_duplicacao
        ? "Teste aprovado. Os registros fictícios persistiram e a segunda cópia não criou duplicatas."
        : (dados.erro || "O teste não confirmou a persistência e a prevenção de duplicatas.");
    } catch {
      resultadoTeste.textContent = "Não foi possível executar o teste. Verifique se a API local está rodando.";
    } finally {
      teste.disabled = false;
    }
  });

  formulario.addEventListener("submit", async evento => {
    evento.preventDefault();
    if (!paginaDaApi()) {
      resultado.textContent = "Abra Memória pelo endereço da API local. Cada endereço tem seu próprio armazenamento no navegador.";
      return;
    }
    const selecao = [...opcoes].filter(([, opcao]) => opcao.checked && !opcao.disabled).map(([id]) => id);
    if (!fontes || !selecao.length || botao.disabled) {
      resultado.textContent = "Gere a prévia e selecione pelo menos uma categoria.";
      return;
    }
    botao.disabled = true;
    previa.disabled = true;
    grupo.disabled = true;
    resultado.textContent = "Copiando para o banco local…";
    try {
      const navegador = fontesSelecionadas(selecao);
      const resposta = await fetch(window.BibouEstado.url("armazenamento/migrar"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ autorizado: true, categorias: selecao, navegador })
      });
      const dados = await resposta.json();
      if (!resposta.ok) {
        resultado.textContent = dados.erro || "O banco local recusou a cópia.";
        return;
      }
      const novos = Object.values(dados.inseridos).reduce((total, contagem) => total + contagem, 0);
      resultado.textContent = `Registros copiados: ${novos}. Registros já existentes: ${dados.ja_existentes}.`;
    } catch {
      resultado.textContent = "Não foi possível confirmar a cópia. Verifique a API local e os dados do navegador.";
    } finally {
      grupo.disabled = false;
      previa.disabled = false;
      atualizarSelecao();
    }
  });
})();
