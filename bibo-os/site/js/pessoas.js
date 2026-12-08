document.addEventListener("DOMContentLoaded", () => {
  "use strict";

  const $ = id => document.getElementById(id);
  const pessoas = window.BibouPessoas;
  const form = $("formPessoa");
  const formMemoria = $("formMemoriaPessoa");
  const textoMemoria = $("textoMemoriaPessoa");
  const aviso = $("avisoPessoas");
  let idPerfil = "";
  let idMemoria = "";

  function botao(texto, acao) {
    const elemento = document.createElement("button");
    elemento.type = "button";
    elemento.textContent = texto;
    elemento.addEventListener("click", acao);
    return elemento;
  }

  function executar(acao) {
    try {
      acao();
    } catch {
      aviso.textContent = "Não foi possível salvar no navegador.";
    }
  }

  function editar(perfil) {
    idPerfil = perfil?.id || "";
    form.reset();
    if (perfil) {
      for (const campo of form.elements) {
        if (campo.type === "checkbox") campo.checked = perfil[campo.name] === true;
        else if (campo.name) campo.value = perfil[campo.name];
      }
    }
    $("tituloPerfil").textContent = perfil ? "Editar perfil" : "Cadastrar pessoa";
    limparMemoria();
    renderizar();
  }

  function limparMemoria() {
    idMemoria = "";
    formMemoria.reset();
    $("salvarMemoriaPessoa").textContent = "Adicionar memória";
    $("cancelarMemoriaPessoa").hidden = true;
  }

  function renderizar() {
    const lista = $("listaPessoas");
    lista.replaceChildren();
    for (const perfil of pessoas.perfis()) {
      const linha = document.createElement("article");
      const etiqueta = document.createElement("strong");
      etiqueta.textContent = `${perfil.avatar || "◉"} ${perfil.nome}${perfil.apelido ? ` (${perfil.apelido})` : ""} · ${pessoas.tipos[perfil.tipo]}`;
      const usar = botao("Usar no chat", () => executar(() => {
        pessoas.confirmarIdentidade(perfil.id);
        aviso.textContent = `${perfil.nome} está ativo no chat.`;
      }));
      usar.disabled = pessoas.ativo() === perfil.id;
      linha.append(etiqueta, botao("Editar / Memórias", () => editar(perfil)), usar,
        botao("Excluir perfil", () => executar(() => {
          if (!window.confirm(`Excluir o perfil de ${perfil.nome} e seu histórico e memórias?`)) return;
          pessoas.excluir(perfil.id);
          if (idPerfil === perfil.id) editar(null);
          aviso.textContent = "Perfil excluído.";
        })));
      lista.append(linha);
    }
    if (!lista.children.length) lista.textContent = "Nenhuma pessoa cadastrada.";

    const perfil = pessoas.obter(idPerfil);
    const memorias = $("listaMemoriasPessoa");
    memorias.replaceChildren();
    formMemoria.hidden = !perfil;
    $("tituloMemoriasPessoa").textContent = perfil ? `Memórias de ${perfil.nome}` : "Memórias individuais";
    for (const item of perfil?.memorias || []) {
      const linha = document.createElement("article");
      const texto = document.createElement("p");
      texto.textContent = item.texto;
      linha.append(texto, botao("Editar memória", () => {
        idMemoria = item.id;
        textoMemoria.value = item.texto;
        $("salvarMemoriaPessoa").textContent = "Salvar memória";
        $("cancelarMemoriaPessoa").hidden = false;
        textoMemoria.focus();
      }), botao("Apagar memória", () => executar(() => {
        if (!window.confirm("Apagar esta memória?")) return;
        pessoas.apagarMemoria(perfil.id, item.id);
        if (idMemoria === item.id) limparMemoria();
      })));
      memorias.append(linha);
    }
    if (perfil && !memorias.children.length) memorias.textContent = "Nenhuma memória neste perfil.";
  }

  form.addEventListener("submit", evento => {
    evento.preventDefault();
    executar(() => {
      const perfil = pessoas.salvar(Object.fromEntries(new FormData(form)), idPerfil);
      if (perfil) {
        pessoas.autorizarAprendizado(perfil.id, form.elements.aprendizado.checked);
        editar(pessoas.obter(perfil.id));
      }
      aviso.textContent = perfil ? "Perfil salvo." : "Confira o nome e o tipo de perfil.";
    });
  });
  formMemoria.addEventListener("submit", evento => {
    evento.preventDefault();
    executar(() => {
      if (pessoas.editarMemoria(idPerfil, textoMemoria.value, idMemoria)) limparMemoria();
    });
  });
  $("novaPessoa").addEventListener("click", () => {
    editar(null);
    $("nomePessoa").focus();
  });
  $("cancelarMemoriaPessoa").addEventListener("click", limparMemoria);
  window.addEventListener("bibou:pessoas", renderizar);

  const sidebar = $("sidebar");
  const menu = $("menuToggle");
  const overlay = $("overlay");
  function menuAberto(aberto) {
    sidebar.classList.toggle("aberto", aberto);
    overlay.hidden = !aberto;
    menu.setAttribute("aria-expanded", String(aberto));
  }
  menu.addEventListener("click", () => menuAberto(overlay.hidden));
  overlay.addEventListener("click", () => menuAberto(false));
  document.addEventListener("keydown", evento => {
    if (evento.key === "Escape") menuAberto(false);
  });
  renderizar();
  const parametros = new URLSearchParams(window.location.search);
  if (parametros.has("novo")) {
    $("nomePessoa").focus();
  } else if (parametros.has("perfil")) {
    editar(pessoas.obter(parametros.get("perfil")));
  }
});
