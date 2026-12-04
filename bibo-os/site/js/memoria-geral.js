document.addEventListener("DOMContentLoaded", () => {
  "use strict";

  const $ = id => document.getElementById(id);
  const memoria = window.BibouMemoria;
  const pessoas = window.BibouPessoas;
  const texto = $("textoMemoriaGeral");
  const aviso = $("avisoMemoriaGeral");
  const destino = $("destinoImportarMemoria");
  const fontes = $("origensImportarMemoria");
  let selecionado = "";

  function botao(rotulo, acao) {
    const item = document.createElement("button");
    item.type = "button";
    item.textContent = rotulo;
    item.addEventListener("click", acao);
    return item;
  }

  function limpar() {
    selecionado = "";
    texto.value = "";
    $("salvarMemoriaGeral").textContent = "Adicionar à memória geral";
    $("cancelarMemoriaGeral").hidden = true;
  }

  function renderizar() {
    const lista = $("itensMemoriaGeral");
    lista.replaceChildren();
    for (const item of memoria.geral()) {
      const linha = document.createElement("article");
      const conteudo = document.createElement("p");
      conteudo.textContent = item.texto;
      linha.append(conteudo, botao("Editar", () => {
        selecionado = item.id;
        texto.value = item.texto;
        $("salvarMemoriaGeral").textContent = "Salvar alterações";
        $("cancelarMemoriaGeral").hidden = false;
        texto.focus();
      }), botao("Excluir", () => {
        if (!window.confirm("Excluir esta informação da memória geral?")) return;
        try {
          if (!memoria.apagarGeral(item.id)) throw new Error();
          if (selecionado === item.id) limpar();
          renderizar();
          aviso.textContent = "Informação excluída.";
        } catch {
          aviso.textContent = "Não foi possível confirmar a exclusão.";
        }
      }));
      lista.append(linha);
    }
    if (!lista.children.length) lista.textContent = "Nenhuma memória geral salva.";
  }

  $("formMemoriaGeral").addEventListener("submit", evento => {
    evento.preventDefault();
    try {
      if (!memoria.salvarGeral(texto.value, selecionado)) throw new Error();
      limpar();
      renderizar();
      aviso.textContent = "Informação salva na memória geral.";
    } catch {
      aviso.textContent = "Não foi possível confirmar a gravação.";
    }
  });
  $("cancelarMemoriaGeral").addEventListener("click", limpar);

  $("formMemoriaDuradoura").addEventListener("submit", async evento => {
    evento.preventDefault();
    const formulario = evento.currentTarget;
    const botaoSalvar = formulario.querySelector("button");
    const avisoDuradouro = $("avisoMemoriaDuradoura");
    const chave = $("chaveMemoriaDuradoura").value.trim();
    const textoGeral = $("textoMemoriaDuradoura").value.trim();
    const validade = $("validadeMemoriaDuradoura").value;
    const url = window.BibouEstado.url("armazenamento/memorias_gerais");
    if (!chave || !textoGeral) {
      avisoDuradouro.textContent = "Preencha a chave e a informação geral.";
      return;
    }
    if (new URL(url).origin !== window.location.origin) {
      avisoDuradouro.textContent = "Abra a página Memória pelo endereço da API local.";
      return;
    }
    botaoSalvar.disabled = true;
    try {
      const resposta = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dados: {
          chave, texto: textoGeral, contexto_publico: true, ...(validade && { valido_ate: validade })
        } })
      });
      if (!resposta.ok) throw new Error();
      formulario.reset();
      avisoDuradouro.textContent = "Memória geral autorizada e salva no SQLite.";
    } catch {
      avisoDuradouro.textContent = "A gravação não foi confirmada. Confira a API local e use apenas informações gerais.";
    } finally {
      botaoSalvar.disabled = false;
    }
  });

  $("confirmarCriadoras").addEventListener("click", () => {
    const registro = texto.value.trim();
    if (!registro || /^criadoras\s*:\s*$/i.test(registro)) {
      aviso.textContent = "Digite os nomes confirmados no campo de informa\u00e7\u00e3o geral.";
      texto.value = "Criadoras: ";
      texto.focus();
      return;
    }
    if (!window.confirm("Confirmar as criadoras para todos os perfis? As mem\u00f3rias anteriores ser\u00e3o preservadas.")) return;
    try {
      if (!memoria.confirmarCriadoras(registro)) {
        aviso.textContent = "Informe os nomes confirmados, sem dados privados.";
        return;
      }
      limpar();
      renderizar();
      aviso.textContent = "Criadoras confirmadas na mem\u00f3ria geral.";
    } catch {
      aviso.textContent = "N\u00e3o foi poss\u00edvel confirmar a grava\u00e7\u00e3o.";
    }
  });

  const anteriores = memoria.fontesAnteriores();
  for (const [indice, item] of anteriores.entries()) {
    const rotulo = document.createElement("label");
    const caixa = document.createElement("input");
    const conteudo = document.createElement("span");
    caixa.type = "checkbox";
    caixa.value = String(indice);
    caixa.disabled = item.texto.length > 4000;
    conteudo.textContent = `${item.origem} · ${item.texto}${caixa.disabled ? " (mais de 4000 caracteres)" : ""}`;
    rotulo.append(caixa, conteudo);
    fontes.append(rotulo);
  }
  if (!anteriores.length) fontes.textContent = "Nenhuma mensagem ou memória anterior neste navegador.";

  function listarDestinos() {
    const atual = destino.value;
    destino.replaceChildren(new Option("Selecione um destino", ""), new Option("Memória geral", "geral"),
      ...pessoas.perfis().map(perfil => new Option(perfil.nome, perfil.id)));
    if ([...destino.options].some(opcao => opcao.value === atual)) destino.value = atual;
  }

  $("formImportarMemoria").addEventListener("submit", evento => {
    evento.preventDefault();
    const aviso = $("avisoImportarMemoria");
    const caixas = [...fontes.querySelectorAll("input:checked")];
    if (!caixas.length) {
      aviso.textContent = "Selecione ao menos um item.";
      return;
    }
    const id = destino.value;
    const titulo = destino.selectedOptions[0]?.textContent;
    if (!id || !window.confirm(`Copiar ${caixas.length} item(ns) para “${titulo}”? O histórico original será preservado.`)) return;
    try {
      if (!memoria.importar(id, caixas.map(caixa => anteriores[Number(caixa.value)].texto))) throw new Error();
      caixas.forEach(caixa => { caixa.checked = false; });
      renderizar();
      aviso.textContent = "Seleção copiada para o destino escolhido.";
    } catch {
      aviso.textContent = "Não foi possível confirmar a importação.";
    }
  });

  const perfilAprendizado = $("perfilAprendizado");
  const autorizacao = $("autorizarAprendizado");
  const painelMemorias = $("memoriasAprendidas");
  const avisoAprendizado = $("avisoAprendizado");
  const sugestoes = $("sugestoesMemoria");
  const analisar = $("analisarHistoricoMemoria");
  const aprovar = $("aprovarSugestoesMemoria");
  const avisoSugestoes = $("avisoSugestoesMemoria");
  let fatosSugeridos = [];

  function renderizarPerfil() {
    const perfil = pessoas.obter(perfilAprendizado.value);
    autorizacao.disabled = !perfil;
    autorizacao.checked = perfil?.aprendizado === true;
    $("editarAprendidas").href = perfil ? `pessoas.html?perfil=${encodeURIComponent(perfil.id)}` : "pessoas.html";
    painelMemorias.replaceChildren();
    const registros = perfil ? [
      ...(perfil.cor ? [`Cor favorita: ${perfil.cor}`] : []),
      ...perfil.memorias.map(item => item.texto)
    ] : [];
    for (const registro of registros) {
      const linha = document.createElement("article");
      linha.textContent = registro;
      painelMemorias.append(linha);
    }
    if (!registros.length) painelMemorias.textContent = perfil ? "Nenhuma lembrança salva." : "Selecione um perfil cadastrado.";
  }

  function listarPerfis() {
    const atual = perfilAprendizado.value || pessoas.ativo();
    perfilAprendizado.replaceChildren(new Option("Selecione um perfil", ""),
      ...pessoas.perfis().map(perfil => new Option(perfil.nome, perfil.id)));
    if (pessoas.obter(atual)) perfilAprendizado.value = atual;
    renderizarPerfil();
  }
  perfilAprendizado.addEventListener("change", renderizarPerfil);
  autorizacao.addEventListener("change", () => {
    try {
      if (!pessoas.autorizarAprendizado(perfilAprendizado.value, autorizacao.checked)) throw new Error();
      avisoAprendizado.textContent = autorizacao.checked ? "Aprendizado autorizado." : "Aprendizado desativado.";
    } catch {
      avisoAprendizado.textContent = "Não foi possível salvar a autorização.";
      renderizarPerfil();
    }
  });

  analisar.addEventListener("click", async () => {
    analisar.disabled = true;
    sugestoes.replaceChildren();
    aprovar.hidden = true;
    fatosSugeridos = [];
    try {
      const mensagens = memoria.fontesAnteriores().filter(item => item.autor === "user")
        .slice(-60).map(item => item.texto.slice(0, 4000));
      const resposta = await fetch(window.BibouEstado.url("memoria/analisar"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mensagens }), signal: AbortSignal.timeout(10000)
      });
      if (!resposta.ok) throw new Error();
      const dados = await resposta.json();
      fatosSugeridos = dados.fatos;
      for (const [indice, item] of fatosSugeridos.entries()) {
        const linha = document.createElement("label");
        const caixa = document.createElement("input");
        caixa.type = "checkbox";
        caixa.value = String(indice);
        linha.append(caixa, item.texto);
        sugestoes.append(linha);
      }
      for (const proposta of dados.propostas) {
        const linha = document.createElement("article");
        linha.append(proposta.texto, botao("Revisar memória geral", () => {
          if (!window.confirm(`Atualizar a memória geral para todos os perfis?\n\n${proposta.texto}`)) return;
          try {
            if (!memoria.confirmarProposta(proposta)) throw new Error();
            linha.remove();
            renderizar();
            avisoSugestoes.textContent = "Informação compartilhada atualizada.";
          } catch {
            avisoSugestoes.textContent = "Não foi possível salvar a memória geral.";
          }
        }));
        sugestoes.append(linha);
      }
      aprovar.hidden = !fatosSugeridos.length;
      avisoSugestoes.textContent = sugestoes.children.length ? "Sugestões prontas para revisão." : "Nenhuma sugestão encontrada.";
    } catch {
      avisoSugestoes.textContent = "Não foi possível analisar o histórico.";
    } finally {
      analisar.disabled = false;
    }
  });
  aprovar.addEventListener("click", () => {
    const perfil = pessoas.obter(perfilAprendizado.value);
    const caixas = [...sugestoes.querySelectorAll("input:checked")];
    if (!perfil || !caixas.length) {
      avisoSugestoes.textContent = "Selecione um perfil e pelo menos uma sugestão.";
      return;
    }
    if (!window.confirm(`Aplicar as sugestões selecionadas ao perfil de ${perfil.nome}?`)) return;
    try {
      const total = pessoas.aplicarAprendizado(perfil.id,
        caixas.map(caixa => fatosSugeridos[Number(caixa.value)]), true);
      caixas.forEach(caixa => caixa.closest("label").remove());
      aprovar.hidden = !sugestoes.querySelector("input");
      avisoSugestoes.textContent = total ? "Memórias atualizadas no perfil escolhido." : "Nenhuma mudança necessária.";
    } catch {
      avisoSugestoes.textContent = "Não foi possível salvar as sugestões.";
    }
  });

  window.addEventListener("bibou:pessoas", () => {
    listarDestinos();
    listarPerfis();
  });
  listarDestinos();
  listarPerfis();
  renderizar();
});
