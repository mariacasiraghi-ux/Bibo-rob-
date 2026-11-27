const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const script = readFileSync(resolve(__dirname, "../bibo-os/site/js/controle.js"), "utf8");
const flush = () => new Promise(setImmediate);

function elemento() {
  const listeners = new Map();
  return {
    style: {},
    classList: { add() {}, remove() {}, toggle() {} },
    addEventListener: (nome, listener) => listeners.set(nome, listener),
    emitir: (nome, evento = {}) => listeners.get(nome)(evento),
    setPointerCapture() {},
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 200, height: 200 })
  };
}

function montar() {
  const elementos = new Map();
  const botao = Object.assign(elemento(), { dataset: { direcao: "frente" } });
  const document = Object.assign(elemento(), {
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, elemento());
      return elementos.get(id);
    },
    querySelector: () => elemento(),
    querySelectorAll: seletor => seletor.includes("data-direcao") ? [botao] : []
  });
  const velocidades = [];
  const window = Object.assign(elemento(), {
    BibouEstado: { atualizar: estado => velocidades.push(estado.velocidade) }
  });
  const joystick = document.getElementById("joystick");
  const handle = document.getElementById("joystickHandle");
  const movimentos = [];
  const paradas = [];
  const sessoes = [];
  const erros = [];
  const timers = new Map();
  let tempo = 0;
  let idTimer = 0;
  let geracao = 0;
  let segurarMovimento = false;
  let segurarSessao = false;
  runInNewContext(script, {
    document, window, console: { log() {}, info() {}, error: erro => erros.push(erro) },
    crypto: { randomUUID: () => "sessao-" + (geracao + 1) },
    performance: { now: () => tempo },
    setTimeout(fn, espera) {
      timers.set(++idTimer, { fn, prazo: tempo + espera });
      return idTimer;
    },
    clearTimeout: id => timers.delete(id),
    fetch: (url, opcoes) => {
      const dados = JSON.parse(opcoes.body);
      const responder = (sucesso = true, extras = {}) => ({
        ok: sucesso, json: async () => ({ sucesso, ...extras })
      });
      if (url.endsWith("/sessao")) {
        const resposta = responder(true, { geracao: ++geracao });
        if (!segurarSessao) return Promise.resolve(resposta);
        return new Promise(resolve => sessoes.push(() => resolve(resposta)));
      }
      if (url.endsWith("/parar")) {
        paradas.push({ ...dados, keepalive: opcoes.keepalive });
        return Promise.resolve(responder());
      }
      const envio = { ...dados, tempo };
      movimentos.push(envio);
      if (!segurarMovimento) return Promise.resolve(responder());
      return new Promise(resolve => { envio.confirmar = sucesso => resolve(responder(sucesso)); });
    }
  });
  document.emitir("DOMContentLoaded");

  return {
    document, window, botao, handle, movimentos, paradas, sessoes, velocidades, erros,
    segurarMovimento: () => { segurarMovimento = true; },
    segurarSessao: () => { segurarSessao = true; },
    emitir: (evento, dx = 0, dy = 0) => joystick.emitir(evento, {
      pointerId: 1, clientX: 100 + dx, clientY: 100 + dy
    }),
    async avancar(duracao) {
      const fim = tempo + duracao;
      while (true) {
        const proximo = [...timers].sort((a, b) => a[1].prazo - b[1].prazo)[0];
        if (!proximo || proximo[1].prazo > fim) break;
        const [id, { fn, prazo }] = proximo;
        timers.delete(id);
        tempo = prazo;
        fn();
        await flush();
      }
      tempo = fim;
    }
  };
}

test("oito direções enviadas pela API com saturação na borda", async () => {
  const direcoes = [
    [70, 0, "direita"], [70, 70, "tras_direita"], [0, 70, "tras"],
    [-70, 70, "tras_esquerda"], [-70, 0, "esquerda"],
    [-70, -70, "frente_esquerda"], [0, -70, "frente"], [70, -70, "frente_direita"]
  ];
  for (const [dx, dy, direcao] of direcoes) {
    const tela = montar();
    tela.emitir("pointerdown", dx, dy);
    await flush();
    assert.equal(tela.movimentos[0].comando, direcao);
    assert.equal(tela.movimentos[0].velocidade, 100);
  }
});

test("zona morta de 22%, velocidade proporcional e retomada após o centro", async () => {
  const tela = montar();
  tela.emitir("pointerdown", 12.75);
  await flush();
  assert.equal(tela.movimentos.length, 0);
  tela.emitir("pointermove", 14);
  await flush();
  assert.equal(tela.movimentos[0].velocidade, 24);
  tela.emitir("pointermove", 29);
  await tela.avancar(100);
  assert.equal(tela.movimentos[1].velocidade, 50);
  assert.equal(tela.velocidades.at(-1), 50);
  tela.emitir("pointermove", 12.75);
  await flush();
  assert.equal(tela.paradas.length, 1);
  assert.equal(tela.handle.style.left, "50%");
  assert.equal(tela.velocidades.at(-1), 0);
  await tela.avancar(300);
  assert.equal(tela.movimentos.length, 2);
  tela.emitir("pointermove", 0, -58);
  await flush();
  assert.equal(tela.movimentos[2].comando, "frente");
  assert.notEqual(tela.movimentos[2].geracao, tela.movimentos[1].geracao);
});

test("10 movimentos por segundo com o joystick mantido na posição", async () => {
  const tela = montar();
  tela.emitir("pointerdown", 58);
  await flush();
  await tela.avancar(999);
  assert.deepEqual(tela.movimentos.map(envio => envio.tempo),
    [0, 100, 200, 300, 400, 500, 600, 700, 800, 900]);
});

test("uma requisição de movimento por vez e descarte de posições intermediárias", async () => {
  const tela = montar();
  tela.segurarMovimento();
  tela.emitir("pointerdown", 58);
  await flush();
  tela.emitir("pointermove", -58);
  tela.emitir("pointermove", 0, -29);
  await tela.avancar(350);
  assert.equal(tela.movimentos.length, 1);
  tela.movimentos[0].confirmar();
  await flush();
  assert.equal(tela.movimentos.length, 2);
  assert.equal(tela.movimentos[1].comando, "frente");
  assert.equal(tela.movimentos[1].velocidade, 50);
});

test("parada no centro tem prioridade e a retomada espera a requisição anterior", async () => {
  const tela = montar();
  tela.segurarMovimento();
  tela.emitir("pointerdown", 58);
  await flush();
  tela.emitir("pointermove");
  await flush();
  assert.equal(tela.paradas.length, 1);
  assert.equal(tela.handle.style.top, "50%");
  tela.emitir("pointermove", 0, -58);
  await flush();
  await tela.avancar(150);
  assert.equal(tela.movimentos.length, 1);
  tela.movimentos[0].confirmar(false);
  await flush();
  assert.equal(tela.movimentos.length, 2);
  assert.equal(tela.movimentos[1].comando, "frente");
  assert.notEqual(tela.movimentos[1].geracao, tela.movimentos[0].geracao);
  assert.equal(tela.erros.length, 0);
});

const gatilhos = {
  pointerup: tela => tela.emitir("pointerup"),
  pointercancel: tela => tela.emitir("pointercancel"),
  lostpointercapture: tela => tela.emitir("lostpointercapture"),
  blur: tela => tela.window.emitir("blur"),
  visibilitychange: tela => {
    tela.document.hidden = true;
    tela.document.emitir("visibilitychange");
  },
  pagehide: tela => tela.window.emitir("pagehide"),
  pararMovimento: tela => tela.document.getElementById("pararMovimento").emitir("click"),
  paradaGeral: tela => tela.document.getElementById("paradaGeral").emitir("click")
};

for (const [nome, parar] of Object.entries(gatilhos)) {
  test(nome + " centraliza e envia PARAR antes da resposta de movimento", async () => {
    const tela = montar();
    tela.segurarMovimento();
    tela.emitir("pointerdown", 40, 30);
    await flush();
    parar(tela);
    await flush();
    assert.equal(tela.handle.style.left, "50%");
    assert.equal(tela.handle.style.top, "50%");
    assert.equal(tela.paradas.length, 1);
    assert.equal(tela.paradas[0].keepalive, true);
    assert.equal(tela.paradas[0].comando, "parar");
    assert.ok(tela.paradas[0].sequencia > tela.movimentos[0].sequencia);
    tela.movimentos[0].confirmar(false);
    tela.emitir("pointermove", -58);
    await flush();
    await tela.avancar(500);
    assert.equal(tela.movimentos.length, 1);
    assert.equal(tela.erros.length, 0);
  });
}

test("soltar antes de abrir a sessão impede o primeiro movimento", async () => {
  const tela = montar();
  tela.segurarSessao();
  tela.emitir("pointerdown", 58);
  tela.emitir("pointerup");
  tela.sessoes[0]();
  await flush();
  assert.equal(tela.movimentos.length, 0);
  assert.equal(tela.paradas.length, 1);
});

test("botões direcionais preservam o comando legado e a parada ao soltar", async () => {
  const tela = montar();
  tela.botao.emitir("pointerdown", { pointerId: 2 });
  await flush();
  await tela.avancar(400);
  assert.deepEqual(tela.movimentos.map(envio => envio.comando), ["frente", "frente"]);
  assert.equal("velocidade" in tela.movimentos[0], false);
  tela.botao.emitir("pointerup", { pointerId: 2 });
  await flush();
  assert.equal(tela.paradas.length, 1);
});
