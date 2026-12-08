(() => {
  "use strict";

  const chave = "bibou_pessoas_v1";
  const tipos = Object.freeze({ proprietario: "Proprietário", conhecida: "Pessoa conhecida", visitante: "Visitante" });
  const visitante = "visitante";
  const anterior = "anterior";

  function ler() {
    try {
      const dados = JSON.parse(window.localStorage.getItem(chave));
      return dados && Array.isArray(dados.pessoas) ? dados : { pessoas: [], ativa: visitante };
    } catch {
      return { pessoas: [], ativa: visitante };
    }
  }

  function alterar(operacao) {
    const dados = ler();
    const resultado = operacao(dados);
    window.localStorage.setItem(chave, JSON.stringify(dados));
    window.dispatchEvent(new Event("bibou:pessoas"));
    return resultado;
  }

  const buscar = (dados, id) => dados.pessoas.find(pessoa => pessoa.id === id);
  const perfis = () => ler().pessoas;
  const obter = id => buscar(ler(), id);
  const ativo = () => {
    const dados = ler();
    return dados.ativa === anterior || buscar(dados, dados.ativa) ? dados.ativa : visitante;
  };

  function selecionar(id) {
    return alterar(dados => {
      if (id !== visitante && id !== anterior && !buscar(dados, id)) return false;
      dados.ativa = id;
      return true;
    });
  }

  function salvar(dados, id = "") {
    const nome = dados.nome.trim().slice(0, 60);
    if (!nome || !Object.hasOwn(tipos, dados.tipo)) return null;
    return alterar(estado => {
      const existente = id ? buscar(estado, id) : null;
      if (id && !existente) return null;
      const pessoa = existente || { id: window.crypto.randomUUID(), memorias: [], historico: [] };
      Object.assign(pessoa, {
        nome, apelido: dados.apelido.trim().slice(0, 60),
        avatar: dados.avatar.trim().slice(0, 12), tipo: dados.tipo,
        cor: dados.cor.trim().slice(0, 60),
        preferencias: dados.preferencias.trim().slice(0, 350),
        estilo: ["fofo", "animado", "objetivo", "calmo"].includes(dados.estilo) ? dados.estilo : "fofo"
      });
      if (!existente) estado.pessoas.push(pessoa);
      return pessoa;
    });
  }

  function excluir(id) {
    alterar(dados => {
      dados.pessoas = dados.pessoas.filter(pessoa => pessoa.id !== id);
      if (dados.ativa === id) dados.ativa = visitante;
    });
  }

  function editarMemoria(id, texto, idMemoria = "") {
    const salvo = alterar(dados => {
      const pessoa = buscar(dados, id);
      if (!pessoa || !texto.trim() || texto.length > 4000) return false;
      const memoria = pessoa.memorias.find(item => item.id === idMemoria);
      if (idMemoria && !memoria) return false;
      const registro = memoria || { id: window.crypto.randomUUID() };
      registro.texto = texto;
      if (!memoria) pessoa.memorias.push(registro);
      return registro.id;
    });
    return Boolean(salvo && obter(id)?.memorias.some(item => item.id === salvo && item.texto === texto));
  }

  function importarMemorias(id, textos) {
    const registros = textos.map(texto => ({ id: window.crypto.randomUUID(), texto }));
    return alterar(dados => {
      const pessoa = buscar(dados, id);
      if (!pessoa) return false;
      pessoa.memorias.push(...registros);
      return true;
    }) && registros.every(registro =>
      obter(id)?.memorias.some(item => item.id === registro.id && item.texto === registro.texto));
  }

  function salvarCor(id, cor) {
    return alterar(dados => {
      const perfil = buscar(dados, id);
      if (!perfil || !cor || cor.length > 60) return false;
      perfil.cor = cor;
      return true;
    }) && obter(id)?.cor === cor;
  }

  function autorizarAprendizado(id, autorizado) {
    return alterar(dados => {
      const perfil = buscar(dados, id);
      if (!perfil) return false;
      perfil.aprendizado = autorizado === true;
      return true;
    });
  }

  function aplicarAprendizado(id, fatos, aprovado = false) {
    if (!Array.isArray(fatos) || !fatos.length) return 0;
    return alterar(dados => {
      const perfil = buscar(dados, id);
      if (!perfil || (!aprovado && perfil.aprendizado !== true)) return 0;
      let alteradas = 0;
      for (const fato of fatos) {
        if (typeof fato?.chave !== "string" || typeof fato.texto !== "string" ||
            !/^(?:(?:favorito|gosto|evento|atividade|experiencia):[a-z :\-]{1,85}|projeto:nome|pet:nome|pessoal:(?:apelido|hobby))$/.test(fato.chave) ||
            !fato.texto || fato.texto.length > 160) continue;
        if (fato.chave === "favorito:cor") {
          if (typeof fato.valor === "string" && fato.valor.length <= 60 &&
              (perfil.cor || "").toLowerCase() !== fato.valor.toLowerCase()) {
            perfil.cor = fato.valor;
            alteradas++;
          }
          continue;
        }
        const anterior = perfil.memorias.find(item => item.chave === fato.chave);
        if (anterior?.texto === fato.texto) continue;
        if (!aprovado && !anterior && fato.relevante === false) continue;
        if (anterior) anterior.texto = fato.texto;
        else perfil.memorias.push({ id: window.crypto.randomUUID(), chave: fato.chave, texto: fato.texto });
        alteradas++;
      }
      return alteradas;
    });
  }

  function apagarMemoria(id, idMemoria) {
    alterar(dados => {
      const pessoa = buscar(dados, id);
      if (pessoa) pessoa.memorias = pessoa.memorias.filter(item => item.id !== idMemoria);
    });
  }

  function alterarHistorico(id, atualizar) {
    alterar(dados => {
      const pessoa = buscar(dados, id);
      if (pessoa) pessoa.historico = atualizar(pessoa.historico || []).slice(-60);
    });
  }

  function preencherSeletor(select) {
    const opcoes = [[visitante, "Visitante sem cadastro"], [anterior, "Histórico sem perfil"],
      ...perfis().map(pessoa => [pessoa.id, `${pessoa.avatar || "◉"} ${pessoa.apelido || pessoa.nome} · ${tipos[pessoa.tipo]}`]),
      ["cadastrar", "+ Cadastrar pessoa"]];
    select.replaceChildren(...opcoes.map(([valor, texto]) => {
      const opcao = document.createElement("option");
      opcao.value = valor;
      opcao.textContent = texto;
      return opcao;
    }));
    select.value = ativo();
  }

  function confirmarIdentidade(id) {
    // Uma sugestão futura de locutor só pode ser aplicada por uma ação explícita da interface.
    return selecionar(id);
  }

  window.BibouPessoas = {
    tipos, visitante, anterior, perfis, obter, ativo, salvar, excluir,
    editarMemoria, apagarMemoria, importarMemorias, salvarCor, autorizarAprendizado, aplicarAprendizado,
    alterarHistorico, preencherSeletor, confirmarIdentidade
  };
  window.addEventListener("storage", evento => {
    if (evento.key === chave || evento.key === null) window.dispatchEvent(new Event("bibou:pessoas"));
  });
})();
