const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const script = readFileSync(resolve(__dirname, "../bibo-os/site/js/bibou-voz.js"), "utf8");

function montar(suportado = true, prefixado = false) {
  const escutas = new Map();
  const atributos = new Map();
  const avisos = { textContent: "" };
  const recebidos = [];
  let reconhecimento;
  let fala;
  const ouvir = (nome, callback) => escutas.set(nome, callback);
  const document = { addEventListener: ouvir, hidden: false };
  const window = {
    addEventListener: ouvir,
    [prefixado ? "webkitSpeechRecognition" : "SpeechRecognition"]: suportado ? class {
      constructor() { reconhecimento = this; }
      start() { this.iniciado = (this.iniciado || 0) + 1; }
      abort() { this.abortado = true; this.onend(); }
    } : undefined,
    SpeechSynthesisUtterance: class {
      constructor(texto) { this.texto = texto; }
    },
    speechSynthesis: {
      cancel() {},
      getVoices: () => [
        { lang: "pt-PT", name: "Outra" },
        { lang: "pt-BR", name: "Padrão" },
        { lang: "pt-BR", name: "Natural" }
      ],
      speak: valor => { fala = valor; }
    }
  };
  const botao = { addEventListener: ouvir, setAttribute: (chave, valor) => atributos.set(chave, valor) };
  runInNewContext(script, { window, document });
  window.BibouVoz.conectar({ botao, aviso: avisos, receber: texto => recebidos.push(texto) });
  return { window, document, get reconhecimento() { return reconhecimento; }, botao, escutas, atributos, avisos,
    recebidos, fala: () => fala };
}

for (const prefixado of [false, true]) {
  test(`pt-BR envia um único resultado por escuta (${prefixado ? "webkit" : "padrão"})`, async () => {
    const tela = montar(true, prefixado);
    const resultado = transcript => ({ resultIndex: 0, results: [[{ transcript }]] });
    tela.escutas.get("click")();
    const anterior = tela.reconhecimento;
    assert.equal(anterior.lang, "pt-BR");
    assert.equal(tela.atributos.get("aria-pressed"), "true");
    anterior.onresult(resultado("BIBOU, acenar"));
    anterior.onresult(resultado("duplicado"));
    assert.deepEqual(tela.recebidos, ["acenar"]);
    assert.match(tela.avisos.textContent, /Reconhecido: acenar/);
    assert.equal(tela.botao.disabled, true);
    await Promise.resolve();
    tela.escutas.get("click")();
    const ativacao = tela.reconhecimento;
    anterior.onend();
    anterior.onresult(resultado("atrasado"));
    ativacao.onresult(resultado("Bibou!"));
    ativacao.onend();
    assert.notEqual(tela.reconhecimento, ativacao);
    tela.reconhecimento.onresult(resultado("dançar"));
    assert.deepEqual(tela.recebidos, ["acenar", "dançar"]);
  });
}

test("troca de aba cancela microfone e reconhecimento atrasado", () => {
  const tela = montar();
  tela.escutas.get("click")();
  tela.document.hidden = true;
  tela.escutas.get("visibilitychange")();
  assert.equal(tela.reconhecimento.abortado, true);
  assert.equal(tela.atributos.get("aria-pressed"), "false");
  tela.reconhecimento.onresult({ resultIndex: 0, results: [[{ transcript: "parar" }]] });
  assert.deepEqual(tela.recebidos, []);
});

test("microfone informa falta de suporte e permissão negada", () => {
  const semInterface = montar(false);
  assert.equal(semInterface.botao.disabled, true);
  assert.match(semInterface.avisos.textContent, /indisponível/);
  const tela = montar();
  tela.escutas.get("click")();
  tela.reconhecimento.onerror({ error: "not-allowed" });
  assert.match(tela.avisos.textContent, /negada/);
});

test("síntese escolhe voz natural brasileira quando disponível", () => {
  const tela = montar();
  tela.window.BibouVoz.falar("Olá!");
  assert.equal(tela.fala().texto, "Olá!");
  assert.equal(tela.fala().lang, "pt-BR");
  assert.equal(tela.fala().voice.name, "Natural");
});
