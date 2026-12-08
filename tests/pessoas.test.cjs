const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const script = readFileSync(resolve(__dirname, "../bibo-os/site/js/bibou-pessoas.js"), "utf8");
const scriptMemoria = readFileSync(resolve(__dirname, "../bibo-os/site/js/bibou-memoria.js"), "utf8");

function montar() {
  const armazenamento = new Map([["bibou_os_chat_premium_v1", '[{"texto":"Histórico antigo"}]']]);
  let ultimoId = 0;
  const window = {
    localStorage: { getItem: chave => armazenamento.get(chave) ?? null, setItem: (chave, valor) => armazenamento.set(chave, valor) },
    crypto: { randomUUID: () => String(++ultimoId) },
    addEventListener() {},
    dispatchEvent() {}
  };
  runInNewContext(script, { window, Event });
  runInNewContext(scriptMemoria, { window });
  const pessoas = window.BibouPessoas;
  return { pessoas, memoria: window.BibouMemoria, window, armazenamento, criar: nome => pessoas.salvar({
    nome, apelido: "", tipo: "conhecida", avatar: "🌙", cor: "", preferencias: "", estilo: "calmo"
  }) };
}

test("perfis isolam conversas e o histórico anterior permanece sem perfil", () => {
  const { pessoas, criar, armazenamento } = montar();
  const ana = criar("Ana");
  const bia = criar("Bia");
  assert.equal(pessoas.ativo(), pessoas.visitante);
  assert.equal(pessoas.confirmarIdentidade("perfil-inexistente"), false);
  pessoas.confirmarIdentidade(ana.id);
  pessoas.alterarHistorico(ana.id, itens => [...itens, { texto: "Mensagem da Ana" }]);
  pessoas.confirmarIdentidade(bia.id);
  pessoas.alterarHistorico(bia.id, itens => [...itens, { texto: "Mensagem da Bia" }]);
  assert.equal(pessoas.ativo(), bia.id);
  assert.equal(pessoas.obter(ana.id).historico[0].texto, "Mensagem da Ana");
  assert.equal(pessoas.obter(bia.id).historico[0].texto, "Mensagem da Bia");
  assert.match(armazenamento.get("bibou_os_chat_premium_v1"), /Histórico antigo/);
});

test("cor declarada e frase literal sobrevivem à troca de perfil e recarga", () => {
  const { criar, pessoas, memoria, window } = montar();
  const ana = criar("Ana");
  const bia = criar("Bia");
  const literal = "Lua  & estrelas!\n  Brilham?  ";
  assert.equal(memoria.comando("Minha cor favorita é Roxo.", [], ana), null);
  pessoas.autorizarAprendizado(ana.id, true);
  assert.equal(pessoas.aplicarAprendizado(ana.id, [
    { chave: "favorito:cor", valor: "Roxo", texto: "Cor favorita: Roxo." }
  ]), 1);
  assert.match(memoria.comando("Quero que você lembre desta frase: " + literal, [], ana), /exatamente/);
  pessoas.confirmarIdentidade(bia.id);
  assert.match(memoria.comando("Qual é minha cor favorita?", [], pessoas.obter(bia.id)), /não há/);
  runInNewContext(script, { window, Event });
  runInNewContext(scriptMemoria, { window });
  const perfil = window.BibouPessoas.obter(ana.id);
  assert.equal(window.BibouMemoria.comando("Qual a minha cor favorita?", [], perfil), "Sua cor favorita é Roxo.");
  assert.equal(window.BibouMemoria.comando("Qual foi a frase que pedi para você memorizar?", [], perfil), literal);
});

test("comando por referência só confirma após gravar e não salva sem perfil", () => {
  const { memoria, criar, pessoas, window } = montar();
  const perfil = criar("Ana");
  const historico = [{ autor: "user", texto: "  Frase Exata.  " }];
  assert.match(memoria.comando("Guarde essa informação.", historico, null), /Selecione um perfil/);
  assert.match(memoria.comando("Lembre-se disso.", historico, perfil), /Frase salva/);
  assert.equal(pessoas.obter(perfil.id).memorias[0].texto, historico[0].texto);
  window.localStorage.setItem = () => {};
  assert.match(memoria.comando("Memorize: diferente", [], perfil), /Não consegui confirmar/);
});

test("memória geral e importação selecionada preservam o histórico original e o destino", () => {
  const { memoria, criar, pessoas, armazenamento, window } = montar();
  const ana = criar("Ana");
  const bia = criar("Bia");
  assert.ok(memoria.salvarGeral("Criadoras: nomes de teste.", "criadoras"));
  const fonte = memoria.fontesAnteriores()[0];
  assert.ok(memoria.importar(ana.id, [fonte.texto]));
  assert.ok(memoria.importar("geral", ["Informação compartilhada."]));
  runInNewContext(scriptMemoria, { window });
  assert.ok(window.BibouMemoria.contextoGeral().includes("Criadoras: nomes de teste."));
  assert.ok(window.BibouMemoria.contextoGeral().includes("Informação compartilhada."));
  assert.equal(pessoas.obter(ana.id).memorias[0].texto, "Histórico antigo");
  assert.equal(pessoas.obter(bia.id).memorias.length, 0);
  assert.match(armazenamento.get("bibou_os_chat_premium_v1"), /Histórico antigo/);
  assert.ok(window.BibouMemoria.apagarGeral("criadoras"));
  assert.ok(!window.BibouMemoria.contextoGeral().some(item => item.startsWith("Criadoras:")));
});

test("consentimento individual, deduplicação, correção e persistência de fatos", () => {
  const { pessoas, criar, window } = montar();
  const ana = criar("Ana");
  const bia = criar("Bia");
  const fato = { chave: "gosto:cinema", valor: "sim", texto: "Gosta ou se interessa por cinema." };
  assert.equal(pessoas.aplicarAprendizado(ana.id, [fato]), 0);
  pessoas.autorizarAprendizado(ana.id, true);
  assert.equal(pessoas.aplicarAprendizado(ana.id, [fato]), 1);
  assert.equal(pessoas.aplicarAprendizado(ana.id, [fato]), 0);
  assert.equal(pessoas.aplicarAprendizado(ana.id, [
    { ...fato, valor: "nao", texto: "Não gosta por cinema.", relevante: false }
  ]), 1);
  assert.equal(pessoas.aplicarAprendizado(bia.id, [fato]), 0);
  runInNewContext(script, { window, Event });
  const recarregada = window.BibouPessoas;
  assert.equal(recarregada.obter(ana.id).memorias.length, 1);
  assert.match(recarregada.obter(ana.id).memorias[0].texto, /^Não gosta/);
  assert.equal(recarregada.obter(bia.id).memorias.length, 0);
  recarregada.autorizarAprendizado(ana.id, false);
  assert.equal(recarregada.aplicarAprendizado(ana.id, [fato]), 0);
});

test("busca recupera uma memória relevante mesmo depois de muitas outras", () => {
  const { pessoas, criar, memoria } = montar();
  const perfil = criar("Ana");
  pessoas.editarMemoria(perfil.id, "Gosta de astronomia.");
  for (let i = 0; i < 20; i++) pessoas.editarMemoria(perfil.id, "Lembrança sobre música " + i);
  assert.equal(memoria.contextoIndividual(pessoas.obter(perfil.id), "Vamos conversar sobre astronomia?")[0],
    "Gosta de astronomia.");
});

test("edição, exclusão e resposta tardia respeitam o dono do perfil", () => {
  const { pessoas, criar } = montar();
  const ana = criar("Ana");
  const bia = criar("Bia");
  assert.equal(pessoas.editarMemoria(ana.id, "Gosta de ciência"), true);
  const id = pessoas.obter(ana.id).memorias[0].id;
  assert.equal(pessoas.editarMemoria(bia.id, "Outro dado", id), false);
  assert.equal(pessoas.editarMemoria(ana.id, "Gosta de robótica", id), true);
  assert.equal(pessoas.obter(ana.id).memorias[0].texto, "Gosta de robótica");
  pessoas.apagarMemoria(ana.id, id);
  assert.equal(pessoas.obter(ana.id).memorias.length, 0);
  pessoas.confirmarIdentidade(ana.id);
  pessoas.excluir(ana.id);
  pessoas.alterarHistorico(ana.id, () => [{ texto: "Resposta tardia" }]);
  assert.equal(pessoas.ativo(), pessoas.visitante);
  assert.equal(pessoas.obter(ana.id), undefined);
  assert.equal(pessoas.obter(bia.id).historico.length, 0);
});

test("reutiliza criadoras confirmadas antigas e preserva registros anteriores ao confirmar", () => {
  const { memoria, pessoas, criar, armazenamento } = montar();
  const gabi = criar("Gabi");
  pessoas.editarMemoria(gabi.id, "Criadoras: candidato particular.");
  const antes = armazenamento.get("bibou_memoria_geral_v1");
  assert.equal(memoria.contextoGeral().some(item => item.includes("candidato particular")), false);
  assert.equal(memoria.confirmarCriadoras("os nomes ainda nao foram informados"), false);
  assert.equal(armazenamento.get("bibou_memoria_geral_v1"), antes);
  assert.ok(memoria.salvarGeral("As criadoras do BIBOU s\u00e3o os nomes ficticios A e B."));
  for (let i = 0; i < 25; i++) assert.ok(memoria.salvarGeral("Informacao " + i));
  assert.equal(memoria.contextoGeral().length, 20);
  assert.equal(memoria.contextoGeral().at(-1), "As criadoras do BIBOU s\u00e3o os nomes ficticios A e B.");
  const registros = memoria.geral();
  assert.ok(memoria.confirmarProposta({ chave: "criadoras", texto: "Criadoras: nomes ficticios C e D." }));
  assert.deepEqual(memoria.geral().slice(0, -1), registros);
  assert.equal(memoria.contextoGeral().at(-1), "Criadoras: nomes ficticios C e D.");
});

test("memória de projeto do perfil local aceita correção e sobrevive a uma recarga", () => {
  const { pessoas, memoria, window, criar } = montar();
  const sofia = criar("Sofia");
  const milo = criar("Milo");
  const fato = { chave: "projeto:nome", texto: "Projeto: Saturno.", valor: "Saturno" };
  assert.equal(pessoas.aplicarAprendizado(sofia.id, [fato]), 0);
  pessoas.autorizarAprendizado(sofia.id, true);
  assert.equal(pessoas.aplicarAprendizado(sofia.id, [fato]), 1);
  assert.equal(pessoas.aplicarAprendizado(sofia.id, [{ ...fato, texto: "Projeto: Netuno.", valor: "Netuno" }]), 1);
  runInNewContext(script, { window, Event });
  const recarregado = window.BibouPessoas;
  assert.equal(memoria.contextoIndividual(recarregado.obter(sofia.id), "Qual o projeto?").join(), "Projeto: Netuno.");
  assert.equal(recarregado.obter(milo.id).memorias.length, 0);
});
