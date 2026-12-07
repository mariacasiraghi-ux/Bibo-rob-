document.addEventListener("DOMContentLoaded", () => {
  "use strict";
  const $ = id => document.getElementById(id);
  const requisicao = window.BibouConta.requisicao;
  const formulario = $("formAcessoMemoria");
  const painel = $("painelCentralMemoria");
  const lista = $("listaCentralMemoria");
  const aviso = $("avisoCentralMemoria");
  let conta;
  let modoCriacao = false;
  const nomes = { memorias_individuais: "Memória", aprendizados: "Aprendizado", eventos: "Evento", historicos: "Histórico", preferencias: "Preferência" };

  async function executar(fn) {
    try { await fn(); }
    catch (erro) { aviso.textContent = erro.message || "A API local não confirmou a operação."; }
  }
  function botao(rotulo, acao) {
    const item = document.createElement("button"); item.type = "button"; item.textContent = rotulo;
    item.addEventListener("click", () => executar(acao)); return item;
  }
  async function renderizar() {
    const filtro = $("filtroCentralMemoria").value;
    const q = $("buscaCentralMemoria").value.trim();
    const resultado = await requisicao(`conta/arquivo?conta=${encodeURIComponent(conta.id)}&categoria=${encodeURIComponent(filtro)}&q=${encodeURIComponent(q)}`);
    $("contagemCentralMemoria").textContent = `${resultado.total} registro(s) encontrado(s).`;
    lista.replaceChildren();
    for (const item of resultado.registros) {
      const linha = document.createElement("article");
      const titulo = document.createElement("strong"); titulo.textContent = nomes[item.colecao] || item.colecao;
      const corpo = document.createElement("p");
      const d = item.dados;
      corpo.textContent = d.texto || d.titulo || d.chave || d.fato?.texto || `${d.role || ""}: ${d.valor ?? ""}`;
      const meta = document.createElement("small");
      meta.textContent = `Criado: ${item.criado_em} · Atualizado: ${item.atualizado_em} · Origem: ${d.origem || d.origem_registro || "registro local"} · ${d.confirmada ? "confirmado" : "não confirmado"}`;
      linha.append(titulo, corpo, meta);
      const editavel = ["memorias_individuais", "aprendizados"].includes(item.colecao) && typeof d.texto === "string";
      if (editavel) linha.append(botao("Corrigir", async () => {
        const aprendido = d.origem === "aprendizado_confirmado";
        const texto = window.prompt(
          aprendido ? "Reescreva a informação corrigida como uma declaração completa." : "Corrigir informação",
          aprendido ? "" : d.texto
        );
        if (texto === null || !texto.trim()) return;
        await requisicao(`conta/memorias/${encodeURIComponent(item.id)}`, "PUT", {
          texto: texto.trim(), chave: d.chave || `corrigida:${item.id}`, conta_esperada: conta.id, autorizado: true
        });
        await renderizar();
      }));
      if (item.colecao !== "perfis") linha.append(botao("Excluir", async () => {
        if (!window.confirm("Excluir permanentemente este registro da sua conta?")) return;
        await requisicao("conta/arquivo", "DELETE", { colecao: item.colecao, id: item.id, conta_esperada: conta.id, autorizado: true });
        await renderizar();
      }));
      lista.append(linha);
    }
    if (!resultado.total) lista.textContent = "Nenhum registro encontrado nesta categoria.";
  }
  async function abrir() {
    conta = await requisicao("conta/perfil");
    formulario.hidden = true; painel.hidden = false;
    $("identidadeCentralMemoria").textContent = `Conta autenticada: ${conta.dados.apelido || conta.dados.nome}.`;
    await renderizar();
  }
  formulario.addEventListener("submit", evento => {
    evento.preventDefault(); executar(async () => {
      const usuario = $("usuarioMemoria").value.trim(); const senha = $("senhaMemoria").value;
      if (modoCriacao) await requisicao("conta/criar", "POST", { usuario, senha, autorizado: true, perfil: { nome: $("nomeContaMemoria").value.trim() } });
      await requisicao("conta/entrar", "POST", { usuario, senha }); formulario.reset(); await abrir();
    });
  });
  $("criarContaMemoria").addEventListener("click", () => {
    modoCriacao = !modoCriacao; $("campoNomeMemoria").hidden = !modoCriacao;
    $("criarContaMemoria").textContent = modoCriacao ? "Cancelar criação" : "Criar conta local";
    formulario.querySelector('[type="submit"]').textContent = modoCriacao ? "Criar e entrar" : "Entrar";
    $("nomeContaMemoria").required = modoCriacao;
  });
  $("buscaCentralMemoria").addEventListener("input", () => { if (conta) renderizar().catch(() => {}); });
  $("filtroCentralMemoria").addEventListener("change", () => { if (conta) executar(renderizar); });
  $("formEventoCentral").addEventListener("submit", evento => {
    evento.preventDefault(); executar(async () => {
      const formEvento = evento.currentTarget;
      const dados = Object.fromEntries(new FormData(formEvento));
      dados.confirmada = dados.confirmada === "on"; dados.autorizado = true; dados.conta_esperada = conta.id;
      await requisicao("conta/eventos", "POST", dados); formEvento.reset(); await renderizar();
      aviso.textContent = "Acontecimento confirmado e salvo no SQLite.";
    });
  });
  $("exportarMemoriaCentral").addEventListener("click", () => executar(async () => {
    const dados = await requisicao("conta/arquivo", "POST", { acao: "exportar", conta_esperada: conta.id, autorizado: true });
    const arquivo = new Blob([JSON.stringify(dados, null, 2)], { type: "application/json" });
    const link = document.createElement("a"); link.href = URL.createObjectURL(arquivo); link.download = "bibou-meus-dados.json"; link.click(); URL.revokeObjectURL(link.href);
    aviso.textContent = "Exportação dos dados da conta concluída neste navegador.";
  }));
  $("criarBackupMemoriaCentral").addEventListener("click", () => executar(async () => {
    const resultado = await requisicao("conta/backups", "POST", { autorizado: true, conta_esperada: conta.id });
    aviso.textContent = `Backup local criado e verificado: ${resultado.backup}`;
  }));
  $("listarBackupMemoriaCentral").addEventListener("click", () => executar(async () => {
    const resultado = await requisicao("conta/backups"); const destino = $("listaBackupMemoriaCentral"); destino.replaceChildren();
    for (const item of resultado.backups) {
      const linha = document.createElement("article");
      linha.textContent = `${item.nome} · ${item.integridade ? "íntegro" : "corrompido"} · ${item.propria_conta ? "conta presente" : "conta ausente"}`;
      if (item.integridade && item.propria_conta) linha.append(botao("Restaurar…", async () => {
        if (!window.confirm(`A restauração substituirá os registros da sua conta. Restaurar ${item.nome}?`)) return;
        await requisicao("conta/backups", "PUT", { backup: item.nome, confirmacao: "RESTAURAR", autorizado: true, conta_esperada: conta.id });
        await abrir();
        aviso.textContent = "Registros da conta restaurados.";
      }));
      destino.append(linha);
    }
    if (!resultado.backups.length) destino.textContent = "Nenhum backup local encontrado.";
  }));
  for (const [id, acao, confirmacao] of [
    ["apagarMemoriasCentrais", "apagar_memorias", "APAGAR MEMÓRIAS"],
    ["apagarHistoricoCentral", "apagar_historico", "APAGAR HISTÓRICO"]
  ]) {
    $(id).addEventListener("click", () => executar(async () => {
      if (window.prompt(`Para excluir permanentemente, digite ${confirmacao}.`) !== confirmacao) return;
      await requisicao("conta/arquivo", "DELETE", { acao, confirmacao, autorizado: true, conta_esperada: conta.id });
      await renderizar();
      aviso.textContent = "Registros excluídos.";
    }));
  }
  $("sairMemoriaCentral").addEventListener("click", () => executar(async () => {
    await requisicao("conta/sair", "POST", {}); conta = null; painel.hidden = true; formulario.hidden = false;
    lista.replaceChildren(); aviso.textContent = "Sessão encerrada.";
  }));
  abrir().catch(erro => { if (erro.status !== 401) aviso.textContent = "Conta local indisponível."; });
});
