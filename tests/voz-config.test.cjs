const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const script = readFileSync(resolve(__dirname, "../bibo-os/site/js/bibou-voz.js"), "utf8");
const aguardar = () => new Promise(setImmediate);

function elemento() {
  const eventos = new Map();
  return {
    dataset: {}, value: "", setAttribute() {},
    replaceChildren(...opcoes) { this.opcoes = opcoes; },
    addEventListener: (nome, callback) => eventos.set(nome, callback),
    emitir: nome => eventos.get(nome)?.()
  };
}

function montar({ estado = "prompt", erro, memoria = new Map(), pendente, disponivel = true } = {}) {
  const painel = Object.fromEntries(
    "permissao diagnostico ajuda solicitar entrada testar nivel voz volume velocidade tonalidade demonstrar automatico escuta palavra estado"
      .split(" ").map(chave => [chave, elemento()])
  );
  const chamadas = [];
  const recebidos = [];
  const timers = new Map();
  let sequencia = 0;
  let faixaParada = 0;
  let ultimoAudio;
  let reconhecimento;
  const faixa = { stop() { faixaParada++; } };
  const fluxo = { getTracks: () => [faixa], getAudioTracks: () => [faixa] };
  const permissao = Object.assign(elemento(), { state: estado });
  const document = Object.assign(elemento(), { createElement: elemento, hidden: false });
  const window = Object.assign(elemento(), {
    navigator: {
      permissions: { query: async () => permissao },
      mediaDevices: disponivel ? {
        getUserMedia: async opcoes => {
          chamadas.push(opcoes);
          if (pendente) await pendente;
          if (erro) throw { name: erro };
          return fluxo;
        },
        enumerateDevices: async () => [{ kind: "audioinput", deviceId: "usb", label: "USB" }]
      } : undefined
    },
    localStorage: { getItem: chave => memoria.get(chave), setItem: (chave, valor) => memoria.set(chave, valor) },
    SpeechRecognition: class {
      constructor() { reconhecimento = this; }
      start(entrada) { this.faixa = entrada; this.inicios = (this.inicios || 0) + 1; }
      abort() { this.onend(); }
    },
    AudioContext: class {
      createAnalyser() { return { fftSize: 4, getFloatTimeDomainData: amostras => amostras.fill(.2) }; }
      createMediaStreamSource() { return { connect() {} }; }
      close() { return Promise.resolve(); }
    },
    setInterval: callback => { timers.set(++sequencia, callback); return sequencia; },
    setTimeout: () => ++sequencia,
    clearInterval: id => timers.delete(id),
    clearTimeout() {},
    SpeechSynthesisUtterance: class { constructor(texto) { this.texto = texto; } },
    speechSynthesis: {
      cancel() {},
      getVoices: () => [{ voiceURI: "voz-br", lang: "pt-BR", name: "Voz brasileira" }],
      speak: fala => { ultimoAudio = fala; }
    }
  });
  const botao = elemento();
  const aviso = { textContent: "" };
  runInNewContext(script, { window, document });
  window.BibouVoz.conectar({ botao, aviso, painel, receber: texto => recebidos.push(texto) });
  return { painel, aviso, botao, permissao, document, chamadas, timers, recebidos, reconhecimento,
    faixa, paradas: () => faixaParada, audio: () => ultimoAudio };
}

test("status consultado sem capturar e permissão solicitada só pelo botão", async () => {
  const tela = montar();
  await aguardar();
  assert.equal(tela.painel.permissao.textContent, "Não solicitado");
  assert.equal(tela.chamadas.length, 0);
  tela.painel.solicitar.emitir("click");
  await aguardar();
  assert.equal(tela.painel.permissao.textContent, "Permitido");
  assert.equal(tela.paradas(), 1);
  assert.equal(tela.reconhecimento.inicios, undefined);
});

test("distingue permissão negada, captura bloqueada no sistema e navegador indisponível", async () => {
  const tela = montar({ estado: "denied", erro: "NotAllowedError" });
  const captura = montar({ estado: "granted", erro: "NotAllowedError" });
  const semApi = montar({ disponivel: false });
  await aguardar();
  assert.equal(tela.painel.permissao.textContent, "Negado");
  assert.equal(tela.painel.ajuda.hidden, false);
  assert.equal(captura.painel.permissao.textContent, "Permitido");
  captura.painel.testar.emitir("click");
  await aguardar();
  assert.equal(captura.painel.permissao.textContent, "Permitido");
  assert.match(captura.painel.diagnostico.textContent, /bloqueado/);
  assert.equal(semApi.painel.permissao.textContent, "Indisponível");
  assert.equal(semApi.botao.disabled, true);
});

test("testa entrada USB, mede o áudio e desativar escuta libera o fluxo", async () => {
  const tela = montar();
  await aguardar();
  tela.painel.entrada.value = "usb";
  tela.painel.entrada.emitir("change");
  tela.painel.testar.emitir("click");
  await aguardar();
  assert.equal(tela.chamadas[0].audio.deviceId.exact, "usb");
  for (const medir of tela.timers.values()) medir();
  assert.ok(tela.painel.nivel.value > 0);
  tela.painel.escuta.checked = false;
  tela.painel.escuta.emitir("change");
  assert.equal(tela.paradas(), 1);
  assert.equal(tela.painel.nivel.value, 0);
  assert.equal(tela.botao.disabled, true);
  assert.equal(tela.painel.estado.textContent, "Escuta desativada");
});

test("desativar escuta enquanto a autorização está pendente libera a faixa tardia", async () => {
  let resolver;
  const tela = montar({ pendente: new Promise(resolve => { resolver = resolve; }) });
  await aguardar();
  tela.botao.emitir("click");
  tela.painel.escuta.checked = false;
  tela.painel.escuta.emitir("change");
  resolver();
  await aguardar();
  assert.equal(tela.paradas(), 1);
  assert.equal(tela.reconhecimento.inicios, undefined);
});

test("reconhecimento usa a faixa autorizada e requer BIBOU quando configurado", async () => {
  const tela = montar();
  await aguardar();
  tela.painel.palavra.checked = true;
  tela.painel.palavra.emitir("change");
  tela.botao.emitir("click");
  await aguardar();
  assert.equal(tela.reconhecimento.lang, "pt-BR");
  assert.equal(tela.reconhecimento.faixa, tela.faixa);
  assert.equal(tela.painel.estado.dataset.ativo, "true");
  const resultado = transcript => tela.reconhecimento.onresult({ resultIndex: 0, results: [[{ transcript }]] });
  resultado("Oi");
  resultado("BIBOU, oi");
  assert.deepEqual(tela.recebidos, ["oi"]);
  tela.reconhecimento.onend();
  assert.equal(tela.paradas(), 1);
});

test("preferências de voz sobrevivem ao recarregar e são usadas na demonstração", async () => {
  const memoria = new Map();
  const original = montar({ memoria });
  for (const [campo, valor] of Object.entries({ volume: ".6", velocidade: "1.25", tonalidade: "1.3" })) {
    original.painel[campo].value = valor;
    original.painel[campo].emitir("input");
  }
  original.painel.voz.value = "voz-br";
  original.painel.voz.emitir("change");
  original.painel.automatico.checked = true;
  original.painel.automatico.emitir("change");
  const recarregada = montar({ memoria });
  await aguardar();
  assert.equal(recarregada.painel.automatico.checked, true);
  recarregada.painel.demonstrar.emitir("click");
  const audio = recarregada.audio();
  assert.equal(audio.voice.voiceURI, "voz-br");
  assert.equal(audio.volume, .6);
  assert.equal(audio.rate, 1.25);
  assert.equal(audio.pitch, 1.3);
  assert.equal(recarregada.chamadas.length, 0);
});
