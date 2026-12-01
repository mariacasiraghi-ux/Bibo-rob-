const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const script = readFileSync(resolve(__dirname, "../bibo-os/site/js/bibou-voz.js"), "utf8");

function montar(suportado = true) {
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
    SpeechRecognition: suportado ? class {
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
  return { window, document, reconhecimento, botao, escutas, atributos, avisos,
    recebidos, fala: () => fala };
}

test("microfone pt-BR reconhece mensagem com ou sem o prefixo BIBOU", () => {
  const tela = montar();
  tela.escutas.get("click")();
  assert.equal(tela.reconhecimento.lang, "pt-BR");
  assert.equal(tela.reconhecimento.iniciado, 1);
  assert.equal(tela.atributos.get("aria-pressed"), "true");
  for (const transcript of ["BIBOU, acenar", "Olá", "Bibou!"]) {
    tela.reconhecimento.onresult({ resultIndex: 0, results: [[{ transcript }]] });
  }
  assert.deepEqual(tela.recebidos, ["acenar", "Olá"]);
  tela.reconhecimento.onend();
  assert.equal(tela.reconhecimento.iniciado, 2);
  tela.reconhecimento.onresult({ resultIndex: 0, results: [[{ transcript: "dançar" }]] });
  assert.deepEqual(tela.recebidos, ["acenar", "Olá", "dançar"]);
});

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
