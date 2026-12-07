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

function montar({ estado = "prompt", erro, memoria = new Map(), pendente, disponivel = true, piper, vozes = [{ voiceURI: "voz-br", lang: "pt-BR", name: "Voz brasileira" }] } = {}) {
  const painel = Object.fromEntries(
    "permissao diagnostico ajuda solicitar entrada testar nivel voz volume velocidade tonalidade demonstrar automatico escuta palavra estado saida parar restaurar estiloVoz piper"
      .split(" ").map(chave => [chave, elemento()])
  );
  const chamadas = [];
  const recebidos = [];
  const timers = new Map();
  let sequencia = 0;
  let faixaParada = 0;
  let ultimoAudio;
  let cancelamentos = 0;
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
      cancel() { cancelamentos++; },
      getVoices: () => vozes,
      speak: fala => { ultimoAudio = fala; }
    }
  });
  const botao = elemento();
  const aviso = { textContent: "" };
  if (piper) Object.assign(window, piper.window);
  runInNewContext(script, { window, document, AbortController, AbortSignal, fetch: piper?.fetch });
  window.BibouVoz.conectar({ botao, aviso, painel, receber: texto => recebidos.push(texto) });
  return { painel, aviso, botao, permissao, document, chamadas, timers, recebidos, get reconhecimento() { return reconhecimento; },
    voz: window.BibouVoz, cancelamentos: () => cancelamentos, faixa, paradas: () => faixaParada, audio: () => ultimoAudio };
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
  assert.equal(tela.reconhecimento, undefined);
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
  assert.equal(tela.reconhecimento, undefined);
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
  assert.deepEqual(tela.recebidos, []);
  const aguardando = tela.reconhecimento;
  aguardando.onend();
  assert.notEqual(tela.reconhecimento, aguardando);
  assert.equal(tela.chamadas.length, 1);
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

test("fala suspende captura, ignora áudio antigo e requer nova ativação manual", async () => {
  const tela = montar();
  await aguardar();
  tela.botao.emitir("click");
  await aguardar();
  const escuta = tela.reconhecimento;
  tela.voz.falar("Primeira resposta.");
  const antiga = tela.audio();
  antiga.onstart();
  assert.match(tela.painel.saida.textContent, /falando/);
  assert.equal(tela.paradas(), 1);
  assert.equal(tela.botao.disabled, true);
  tela.botao.emitir("click");
  escuta.onresult({ resultIndex: 0, results: [[{ transcript: "Minha própria voz" }]] });
  assert.deepEqual(tela.recebidos, []);
  assert.equal(tela.chamadas.length, 1);
  const antes = tela.cancelamentos();
  tela.voz.falar("Segunda resposta.");
  const atual = tela.audio();
  antiga.onerror();
  antiga.onend();
  assert.match(tela.painel.saida.textContent, /Preparando/);
  assert.ok(tela.cancelamentos() > antes);
  tela.painel.parar.emitir("click");
  atual.onerror();
  assert.equal(tela.painel.saida.textContent, "Pronto para falar");
  assert.equal(tela.botao.disabled, false);
  assert.equal(tela.chamadas.length, 1);
  tela.voz.falar("Falha de síntese.");
  tela.audio().onerror();
  assert.match(tela.painel.saida.textContent, /Não foi possível/);
});

test("preferências de voz ficam isoladas por conta e a restauração é por perfil", async () => {
  const memoria = new Map();
  const tela = montar({ memoria });
  await aguardar();
  tela.voz.selecionarPerfil("conta:alfa");
  assert.equal(tela.painel.velocidade.value, 1.05);
  assert.equal(tela.painel.tonalidade.value, 1.30);
  assert.equal(tela.painel.volume.value, 1);
  tela.painel.volume.value = ".4";
  tela.painel.volume.emitir("input");
  tela.painel.automatico.checked = true;
  tela.painel.automatico.emitir("change");
  tela.voz.falar("Resposta de Alfa.");
  const antiga = tela.audio();
  tela.voz.selecionarPerfil("conta:beta");
  antiga.onstart();
  assert.equal(tela.painel.saida.textContent, "Pronto para falar");
  assert.equal(tela.painel.volume.value, 1);
  assert.equal(tela.painel.automatico.checked, false);
  tela.painel.tonalidade.value = "1.5";
  tela.painel.tonalidade.emitir("input");
  const reaberta = montar({ memoria });
  reaberta.voz.selecionarPerfil("conta:alfa");
  assert.equal(reaberta.painel.volume.value, .4);
  assert.equal(reaberta.painel.automatico.checked, true);
  reaberta.painel.restaurar.emitir("click");
  assert.equal(reaberta.painel.volume.value, 1);
  assert.equal(reaberta.painel.automatico.checked, false);
  reaberta.voz.selecionarPerfil("conta:beta");
  assert.equal(reaberta.painel.tonalidade.value, 1.5);
});

test("seleção automática prefere timbre masculino local e identifica voz online", () => {
  const tela = montar({ vozes: [
    { voiceURI: "online", lang: "pt-BR", name: "Masculina neural", localService: false },
    { voiceURI: "local", lang: "pt-BR", name: "Masculina suave", localService: true },
    { voiceURI: "outra", lang: "pt-PT", name: "Outra voz", localService: true }
  ] });
  tela.voz.falar("Olá.");
  assert.equal(tela.audio().voice.voiceURI, "local");
  assert.match(tela.painel.voz.opcoes.find(opcao => opcao.value === "online").textContent, /online/);
  tela.painel.voz.value = "online";
  tela.painel.voz.emitir("change");
  tela.voz.falar("Voz selecionada.");
  assert.equal(tela.audio().voice.voiceURI, "online");
});

test("presets persistem e usam a mesma demonstração com prosódia distinta", async () => {
  const memoria = new Map();
  const tela = montar({ memoria });
  await aguardar();
  const frases = [], parametros = [];
  for (const estilo of ["A", "B", "C"]) {
    tela.painel.estiloVoz.value = estilo;
    tela.painel.estiloVoz.emitir("change");
    tela.painel.demonstrar.emitir("click");
    frases.push(tela.audio().texto);
    parametros.push([tela.audio().rate, tela.audio().pitch].join(","));
  }
  assert.equal(new Set(frases).size, 1);
  assert.equal(new Set(parametros).size, 3);
  assert.equal(montar({ memoria }).painel.estiloVoz.value, "C");
});

test("motor modular recebe texto limpo e recorre ao navegador quando indisponível", () => {
  const tela = montar();
  let entrada, cancelou = false;
  tela.voz.configurarMotorSintese({
    iniciar: dados => { entrada = dados; dados.falhou(); },
    cancelar: () => { cancelou = true; }
  });
  tela.voz.falar("**Olá!** [[bibou:feliz]] ✨ [Teste](https://example.test)");
  assert.equal(entrada.texto, "Olá! Teste");
  assert.equal(tela.audio().texto, "Olá! Teste");
  assert.equal(cancelou, true);
  entrada.iniciou();
  assert.match(tela.painel.saida.textContent, /Preparando/);
});

test("diagnóstico distingue microfone ausente, ocupado e bloqueado por política", async () => {
  for (const [erro, esperado] of [["NotFoundError", /Nenhum microfone/],
    ["NotReadableError", /ocupado/], ["SecurityError", /política/], ["AbortError", /interrompeu/]]) {
    const tela = montar({ erro });
    await aguardar();
    tela.botao.emitir("click");
    await aguardar();
    assert.match(tela.aviso.textContent, esperado);
  }
});

test("Piper local recebe o estilo selecionado e a indisponibilidade recorre à síntese do navegador", async () => {
  const chamadas = [];
  const tela = montar({ piper: {
    window: { Audio: class {}, URL: { createObjectURL() {} } },
    fetch: async (rota, opcoes) => {
      chamadas.push([rota, JSON.parse(opcoes.body)]);
      return { ok: false };
    }
  } });
  tela.painel.piper.checked = true;
  tela.painel.piper.emitir("change");
  tela.painel.estiloVoz.value = "B";
  tela.painel.estiloVoz.emitir("change");
  tela.voz.falar("**Frase de teste.**");
  await aguardar();
  assert.deepEqual(chamadas, [["/api/voz/sintetizar",
    { texto: "Frase de teste.", estilo: "B", velocidade: 1, volume: 1 }]]);
  assert.equal(tela.audio().texto, "Frase de teste.");
});
