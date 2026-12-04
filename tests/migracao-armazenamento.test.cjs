const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const script = readFileSync(resolve(__dirname, "../bibo-os/site/js/migrar-armazenamento.js"), "utf8");

test("a prévia só mostra contagens e a migração só envia as categorias autorizadas", async () => {
  const chamadas = [];
  const leituras = [];
  const aviso = {};
  const botao = {};
  const avisoTeste = {};
  const linhas = [];
  const lista = { replaceChildren: () => { linhas.length = 0; }, append: linha => linhas.push(linha) };
  const grupo = {};
  let verPrevia;
  const previa = { addEventListener: (_, callback) => { verPrevia = callback; } };
  let executarTeste;
  const botaoTeste = { addEventListener: (_, callback) => { executarTeste = callback; } };
  let enviar;
  const formulario = {
    querySelector: () => botao,
    addEventListener: (_, callback) => { enviar = () => callback({ preventDefault() {} }); }
  };
  const window = {
    location: { origin: "http://127.0.0.1:5002" },
    BibouEstado: { url: rota => "http://127.0.0.1:5002/api/" + rota },
    localStorage: {
      getItem(chave) {
        leituras.push(chave);
        if (chave === "bibou_pessoas_v1") {
          return JSON.stringify({ pessoas: [{ nome: "NOME PRIVADO", memorias: [{ texto: "CONTEÚDO PRIVADO" }] }] });
        }
        return chave === "bibou_memoria_geral_v1" ? '[{"id":"g","texto":"Memória de teste"}]' : null;
      }
    }
  };
  runInNewContext(script, {
    window, URL,
    document: { createElement: () => ({
      checked: false, dataset: {}, addEventListener() {},
      append(opcao, texto) { Object.assign(this, { opcao, texto }); }
    }), getElementById: id => ({
      formMigrarArmazenamento: formulario, resultadoMigracao: aviso, testarMigracao: botaoTeste,
      resultadoTesteMigracao: avisoTeste, verPreviaMigracao: previa, categoriasMigracao: grupo,
      listaCategoriasMigracao: lista
    })[id] },
    async fetch(url, opcoes) {
      chamadas.push({ url, dados: opcoes ? JSON.parse(opcoes.body) : undefined });
      if (url.endsWith("/previa-migracao")) {
        return { ok: true, json: async () => ({ memoria_python: 2 }) };
      }
      if (url.endsWith("/testar-migracao")) {
        return { ok: true, json: async () => ({ persistiu: true, sem_duplicacao: true }) };
      }
      return { ok: true, json: async () => ({ inseridos: { memorias_gerais: 1 }, ja_existentes: 0 }) };
    }
  });
  assert.equal(leituras.length, 0);
  await enviar();
  assert.equal(chamadas.length, 0);
  await verPrevia();
  assert.equal(chamadas.length, 1);
  assert.equal(chamadas[0].dados, undefined);
  assert.equal(leituras.length, 7);
  assert.match(linhas[0].texto, /Perfis e dados cadastrais \(1\)/);
  assert.match(linhas[1].texto, /Memórias individuais \(1\)/);
  assert.equal(linhas[1].opcao.disabled, true);
  assert.match(linhas.at(-1).texto, /JSON \(2\)/);
  assert.doesNotMatch(JSON.stringify(linhas), /PRIVAD|Memória de teste/);
  assert.ok(linhas.every(linha => !linha.opcao.checked));
  await enviar();
  assert.equal(chamadas.length, 1);
  linhas[2].opcao.checked = true;
  botao.disabled = false;
  await enviar();
  assert.deepEqual(chamadas[1], {
    url: "http://127.0.0.1:5002/api/armazenamento/migrar",
    dados: {
      autorizado: true, categorias: ["memorias_gerais"],
      navegador: { bibou_memoria_geral_v1: [{ id: "g", texto: "Memória de teste" }] }
    }
  });
  assert.equal(leituras.length, 7);
  assert.match(aviso.textContent, /Registros copiados: 1/);
  assert.equal(botao.disabled, false);
  await executarTeste();
  assert.deepEqual(chamadas[2], { url: "http://127.0.0.1:5002/api/armazenamento/testar-migracao", dados: {} });
  assert.equal(leituras.length, 7);
  assert.match(avisoTeste.textContent, /Teste aprovado/);
});
