document.addEventListener("DOMContentLoaded", () => {
  "use strict";
  const $ = id => document.getElementById(id);
  const requisicao = window.BibouConta.requisicao;
  const entrada = $("formEntrarBibou");
  const painel = $("painelContaBibou");
  const perfil = $("formPerfilBibou");
  const memoria = $("formMemoriaBibou");
  const copiar = $("formCopiarContaBibou");
  const origem = $("origemCopiarContaBibou");
  const aviso = $("avisoContaBibou");
  const apagar = $("formApagarContaBibou");
  let idConta;
  const camposCadastro = ["apelido", "cor", "preferencias", "avatar", "estilo"];

  function categoriasCopia() {
    const anterior = window.BibouPessoas.obter(origem.value);
    $("categoriasCopiarContaBibou").replaceChildren(...[
      ["cadastro", "Dados do cadastro (apelido, cor, preferências, avatar e estilo)",
        Number(Boolean(anterior && camposCadastro.some(campo => anterior[campo])))],
      ["memorias", "Memórias", anterior?.memorias?.length || 0],
      ["historico", "Mensagens", anterior?.historico?.length || 0]
    ].map(([nome, rotulo, total]) => {
      const linha = document.createElement("label");
      const caixa = document.createElement("input");
      caixa.type = "checkbox";
      caixa.name = nome;
      caixa.disabled = !total;
      linha.append(caixa, ` ${rotulo} (${total})`);
      return linha;
    }));
  }

  async function executar(acao) {
    try {
      await acao();
    } catch (erro) {
      aviso.textContent = erro.message || "Não foi possível acessar o cérebro local.";
    }
  }

  async function atualizar() {
    const registro = await requisicao("conta/perfil");
    idConta = registro.id;
    origem.replaceChildren(new Option("Selecione seu perfil anterior", ""),
      ...window.BibouPessoas.perfis().map(pessoa => new Option(pessoa.nome, pessoa.id)));
    categoriasCopia();
    const { registros } = await requisicao(`conta/memorias?conta=${encodeURIComponent(idConta)}`);
    const { propostas } = await requisicao(`conta/aprendizado?conta=${encodeURIComponent(idConta)}`);
    perfil.reset();
    for (const campo of perfil.elements) {
      if (!campo.name) continue;
      if (campo.type === "checkbox") campo.checked = registro.dados[campo.name] === true;
      else if (Object.hasOwn(registro.dados, campo.name)) campo.value = registro.dados[campo.name];
    }
    $("listaMemoriasBibou").replaceChildren(...registros.map(item => {
      const linha = document.createElement("p");
      linha.textContent = item.dados.texto;
      return linha;
    }));
    $("propostasContaBibou").replaceChildren(...propostas.map(item => {
      const linha = document.createElement("article");
      const texto = document.createElement("p");
      texto.textContent = item.dados.fato.texto;
      linha.append(texto);
      for (const aceitar of [true, false]) {
        const botao = document.createElement("button");
        botao.type = "button";
        botao.textContent = aceitar ? "Confirmar memória" : "Recusar";
        botao.addEventListener("click", () => executar(async () => {
          await requisicao("conta/aprendizado", "POST", { id: item.id, aceitar, conta_esperada: idConta });
          await atualizar();
        }));
        linha.append(botao);
      }
      const corrigir = document.createElement("button");
      corrigir.type = "button";
      corrigir.textContent = "Editar e confirmar";
      corrigir.addEventListener("click", () => executar(async () => {
        const declaracao = window.prompt("Escreva a declaração corrigida em uma frase.", "");
        if (!declaracao?.trim()) return;
        await requisicao("conta/aprendizado", "POST", {
          id: item.id, aceitar: true, declaracao: declaracao.trim(), conta_esperada: idConta
        });
        await atualizar();
      }));
      linha.append(corrigir);
      return linha;
    }));
    entrada.hidden = true;
    painel.hidden = false;
    aviso.textContent = "Conta autenticada.";
  }

  entrada.addEventListener("submit", evento => {
    evento.preventDefault();
    executar(async () => {
      const { usuario, senha, nome } = Object.fromEntries(new FormData(entrada));
      if (evento.submitter?.value === "criar") {
        await requisicao("conta/criar", "POST", { usuario, senha, autorizado: true, perfil: { nome } });
      }
      await requisicao("conta/entrar", "POST", { usuario, senha });
      entrada.reset();
      await atualizar();
    });
  });
  perfil.addEventListener("submit", evento => {
    evento.preventDefault();
    executar(async () => {
      const dados = Object.fromEntries(new FormData(perfil));
      await requisicao("conta/perfil", "PUT", {
        ...dados, conta_esperada: idConta, historico_autorizado: dados.historico_autorizado === "on",
        aprendizado_autorizado: dados.aprendizado_autorizado === "on"
      });
      aviso.textContent = "Perfil salvo no SQLite.";
    });
  });
  memoria.addEventListener("submit", evento => {
    evento.preventDefault();
    executar(async () => {
      const { texto, chave } = Object.fromEntries(new FormData(memoria));
      await requisicao("conta/memorias", "POST", {
        texto, ...(chave.trim() && { chave: chave.trim() }), conta_esperada: idConta, autorizado: true
      });
      memoria.reset();
      await atualizar();
      aviso.textContent = "Memória autorizada e salva no SQLite.";
    });
  });
  origem.addEventListener("change", categoriasCopia);
  copiar.addEventListener("submit", evento => {
    evento.preventDefault();
    executar(async () => {
      const anterior = window.BibouPessoas.obter(origem.value);
      const categorias = {};
      for (const categoria of new FormData(copiar).keys()) {
        categorias[categoria] = categoria === "cadastro"
          ? Object.fromEntries(camposCadastro.filter(campo => anterior?.[campo]).map(campo => [campo, anterior[campo]]))
          : anterior?.[categoria] || [];
      }
      if (!anterior || !Object.keys(categorias).length) {
        aviso.textContent = "Selecione seu perfil anterior e ao menos uma categoria.";
        return;
      }
      const resultado = await requisicao("conta/importar", "POST", {
        conta_esperada: idConta, autorizado: true, categorias
      });
      await atualizar();
      const total = Object.values(resultado.inseridos).reduce((soma, valor) => soma + valor, 0);
      aviso.textContent = `Registros novos copiados: ${total}. Os originais foram preservados.`;
    });
  });
  function fecharConta(mensagem) {
    idConta = undefined;
    painel.hidden = true;
    perfil.reset();
    memoria.reset();
    $("listaMemoriasBibou").replaceChildren();
    $("propostasContaBibou").replaceChildren();
    entrada.hidden = false;
    apagar.reset();
    aviso.textContent = mensagem;
  }
  $("sairContaBibou").addEventListener("click", () => executar(async () => {
    await requisicao("conta/sair", "POST", {});
    fecharConta("Sessão encerrada.");
  }));
  apagar.addEventListener("submit", evento => {
    evento.preventDefault();
    if (!window.confirm("Excluir permanentemente sua conta e os registros ativos?")) return;
    executar(async () => {
      const dados = Object.fromEntries(new FormData(apagar));
      await requisicao("conta/arquivo", "DELETE", {
        ...dados, acao: "apagar_tudo", autorizado: true, conta_esperada: idConta
      });
      fecharConta("Conta excluída.");
    });
  });
  atualizar().catch(erro => {
    if (erro.status !== 401) aviso.textContent = "A conta local está indisponível.";
  });
});
