const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const script = readFileSync(resolve(__dirname, "../bibo-os/site/js/controle.js"), "utf8");
const flush = () => new Promise(setImmediate);

function elemento() {
  const listeners = new Map();
  const classes = new Set();
  return {
    style: {},
    classList: {
      add: nome => classes.add(nome),
      remove: (...nomes) => nomes.forEach(nome => classes.delete(nome)),
      toggle: (nome, ativo) => ativo ? classes.add(nome) : classes.delete(nome),
      contains: nome => classes.has(nome)
    },
    addEventListener: (nome, listener) => listeners.set(nome, listener),
    emitir: (nome, evento = {}) => listeners.get(nome)(evento),
    setPointerCapture() {},
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 200, height: 200 })
  };
}

function montar() {
  const elementos = new Map();
  const botao = Object.assign(elemento(), { dataset: { direcao: "frente" } });
  const botaoDireita = Object.assign(elemento(), { dataset: { direcao: "direita" } });
  const document = Object.assign(elemento(), {
    getElementById(id) {
      if (!elementos.has(id)) elementos.set(id, elemento());
      return elementos.get(id);
    },
    querySelector: () => elemento(),
    querySelectorAll: seletor => seletor.includes("data-direcao") ? [botao, botaoDireita] : []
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
  let sessaoObsoleta = false;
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
        if (sessaoObsoleta && dados.sessao) {
          return Promise.resolve({ ...responder(false, { erro: "Sessao antiga" }), status: 409 });
        }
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
    document, window, botao, botaoDireita, handle, movimentos, paradas, sessoes, velocidades, erros,
    tecla(tipo, key, extras = {}) {
      let prevenido = false;
      document.emitir(tipo, { key, preventDefault: () => { prevenido = true; }, ...extras });
      return prevenido;
    },
    segurarMovimento: () => { segurarMovimento = true; },
    segurarSessao: () => { segurarSessao = true; },
    tornarSessaoObsoleta: () => { sessaoObsoleta = true; },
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
  assert.deepEqual(tela.velocidades, []);
  tela.emitir("pointermove", 12.75);
  await flush();
  assert.equal(tela.paradas.length, 1);
  assert.equal(tela.handle.style.left, "50%");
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

test("botão direcional envia velocidade selecionada e acompanha ajuste durante uso", async () => {
  const tela = montar();
  const seletor = tela.document.getElementById("velocidade");
  seletor.value = "65";
  seletor.emitir("input");
  tela.botao.emitir("pointerdown", { pointerId: 2 });
  await flush();
  assert.equal(tela.movimentos[0].velocidade, 65);

  seletor.value = "30";
  seletor.emitir("input");
  await tela.avancar(400);
  assert.equal(tela.movimentos[1].velocidade, 30);
  tela.botao.emitir("pointerup", { pointerId: 2 });
  await flush();
  assert.equal(tela.paradas.length, 1);
});

test("teclado envia as oito direções com WASD, setas e combinações mistas", async () => {
  for (const [comando, ...teclas] of [
    ["frente", "W"], ["tras", "ArrowDown"], ["esquerda", "a"], ["direita", "ArrowRight"],
    ["frente_esquerda", "w", "ArrowLeft"], ["frente_direita", "ArrowUp", "d"],
    ["tras_esquerda", "s", "a"], ["tras_direita", "ArrowDown", "ArrowRight"]
  ]) {
    const tela = montar();
    for (const tecla of teclas) assert.equal(tela.tecla("keydown", tecla), true);
    await flush();
    assert.equal(tela.movimentos[0].comando, comando);
    assert.equal(tela.movimentos[0].velocidade, 50);
  }
});

test("velocidade selecionada e indicação visual acompanham teclado e soltura parcial", async () => {
  const tela = montar();
  const seletor = tela.document.getElementById("velocidade");
  seletor.value = "70";
  seletor.emitir("input");
  tela.tecla("keydown", "w");
  tela.tecla("keydown", "d");
  await flush();
  assert.equal(tela.movimentos[0].velocidade, 70);
  assert.equal(tela.botao.classList.contains("pressed"), true);
  assert.equal(tela.botaoDireita.classList.contains("pressed"), true);
  assert.notEqual(tela.handle.style.left, "50%");
  seletor.value = "35";
  seletor.emitir("input");
  tela.tecla("keyup", "d");
  await tela.avancar(100);
  assert.equal(tela.movimentos[1].comando, "frente");
  assert.equal(tela.movimentos[1].velocidade, 35);
  assert.equal(tela.botaoDireita.classList.contains("pressed"), false);
  tela.tecla("keyup", "w");
  await flush();
  assert.equal(tela.handle.style.left, "50%");
  assert.equal(tela.handle.style.top, "50%");
  assert.equal(tela.paradas.length, 1);
});

test("teclas opostas se anulam e atalhos equivalentes mantêm a direção", async () => {
  const tela = montar();
  tela.tecla("keydown", "w");
  tela.tecla("keydown", "ArrowUp");
  await flush();
  tela.tecla("keyup", "w");
  await tela.avancar(100);
  assert.equal(tela.movimentos.at(-1).comando, "frente");
  tela.tecla("keydown", "s");
  await flush();
  assert.equal(tela.paradas.length, 1);
  tela.emitir("pointerdown", 58);
  tela.tecla("keyup", "ArrowUp");
  await flush();
  await tela.avancar(100);
  assert.equal(tela.movimentos.at(-1).comando, "tras");
});

for (const [nome, acao] of Object.entries({
  espaço: tela => tela.tecla("keydown", " "),
  soltura: tela => tela.tecla("keyup", "w"),
  blur: gatilhos.blur,
  visibilitychange: gatilhos.visibilitychange,
  pagehide: gatilhos.pagehide
})) {
  test("teclado para por " + nome + " com movimento em trânsito", async () => {
    const tela = montar();
    tela.segurarMovimento();
    tela.tecla("keydown", "w");
    await flush();
    acao(tela);
    await flush();
    assert.equal(tela.paradas[0].keepalive, true);
    assert.ok(tela.paradas[0].sequencia > tela.movimentos[0].sequencia);
    tela.movimentos[0].confirmar(false);
    tela.tecla("keydown", "w", { repeat: true });
    await tela.avancar(500);
    assert.equal(tela.movimentos.length, 1);
    assert.equal(tela.erros.length, 0);
  });
}

test("teclado, joystick e botões mantêm controle exclusivo e Espaço para o joystick", async () => {
  const tela = montar();
  tela.tecla("keydown", "w");
  tela.emitir("pointerdown", 58);
  tela.botao.emitir("pointerdown", { pointerId: 2 });
  await flush();
  assert.equal(tela.movimentos[0].comando, "frente");
  tela.tecla("keyup", "w");
  tela.emitir("pointerdown", 58);
  tela.tecla("keydown", "a");
  await flush();
  await tela.avancar(100);
  assert.equal(tela.movimentos.at(-1).comando, "direita");
  assert.equal(tela.tecla("keydown", " "), true);
  await flush();
  assert.equal(tela.paradas.length, 2);
  tela.botao.emitir("pointerdown", { pointerId: 2 });
  tela.tecla("keydown", "a");
  await flush();
  await tela.avancar(400);
  assert.equal(tela.movimentos.at(-1).comando, "frente");
  assert.equal(tela.movimentos.at(-1).velocidade, undefined);
});

test("campos editáveis preservam digitação e recebem foco com parada", async () => {
  const tela = montar();
  const campo = { matches: seletor => seletor.includes("textarea") };
  tela.document.activeElement = campo;
  for (const tecla of ["w", "ArrowUp", " "]) {
    assert.equal(tela.tecla("keydown", tecla, { target: campo }), false);
  }
  tela.document.activeElement = null;
  tela.tecla("keydown", "w");
  await flush();
  const editavel = { isContentEditable: true };
  tela.document.emitir("focusin", { target: editavel });
  assert.equal(tela.tecla("keydown", "a", { target: editavel }), false);
  await flush();
  assert.equal(tela.movimentos.length, 1);
  assert.equal(tela.paradas.length, 1);
});

test("teclado mantém o limite de 10 envios por segundo com tecla repetida", async () => {
  const tela = montar();
  tela.tecla("keydown", "w");
  await flush();
  for (let i = 0; i < 9; i++) {
    tela.tecla("keydown", "w", { repeat: true });
    await tela.avancar(100);
  }
  await tela.avancar(99);
  assert.deepEqual(tela.movimentos.map(envio => envio.tempo),
    [0, 100, 200, 300, 400, 500, 600, 700, 800, 900]);
  assert.ok(tela.movimentos.every(envio => envio.geracao === tela.movimentos[0].geracao));
});


test("a parada explicita continua valendo quando outra interface assumiu o controle", async () => {
  const tela = montar();
  tela.emitir("pointerdown", 25);
  await flush();
  tela.tornarSessaoObsoleta();
  tela.document.getElementById("paradaGeral").emitir("click");
  await flush();
  assert.equal(tela.paradas.length, 2);
  assert.ok(tela.paradas[0].sessao);
  assert.equal(tela.paradas[1].comando, "parar");
  assert.equal(tela.paradas[1].sessao, undefined);
});
