const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const script = readFileSync(resolve(__dirname, "../bibo-os/site/js/bibou-estado.js"), "utf8");

test("Conversar resolve a API na porta 5002 ao abrir pelo Flask ou Live Server", () => {
  for (const pagina of [5002, 5500, 5501]) {
    const window = {
      location: new URL(`http://127.0.0.1:${pagina}/site/html/conversar.html`),
      addEventListener() {}
    };
    const document = { hidden: true, addEventListener() {} };
    runInNewContext(script, { window, document, setInterval() {} });
    assert.equal(window.BibouEstado.url("conversar"), "http://127.0.0.1:5002/api/conversar");
  }
});

test("conta usa a mesma origem e traduz erros HTTP HTML e JSON", async () => {
  const window = {};
  const scriptConta = readFileSync(resolve(__dirname, "../bibo-os/site/js/bibou-conta.js"), "utf8");
  const respostas = [
    new Response('<html>Not Found</html>', { status: 404 }),
    Response.json({ erro: "A conta ativa mudou." }, { status: 409 }),
    Response.json({ id: "perfil-ficticio" })
  ];
  runInNewContext(scriptConta, { window, fetch: async (rota, opcoes) => {
    assert.equal(rota, "/api/conta/perfil");
    assert.equal(opcoes.cache, "no-store");
    return respostas.shift();
  } });
  await assert.rejects(window.BibouConta.requisicao("conta/perfil"), { status: 404, message: /resposta inválida/ });
  await assert.rejects(window.BibouConta.requisicao("conta/perfil"), { status: 409, message: "A conta ativa mudou." });
  assert.equal((await window.BibouConta.requisicao("conta/perfil")).id, "perfil-ficticio");
});

test("rosto externo usa a API da mesma origem e descarta consulta anterior ao comando", async () => {
  const externo = readFileSync(resolve(__dirname, "../bibo-os/rosto/script.js"), "utf8");
  const eventos = new Map();
  const elemento = () => ({ dataset: {}, classList: { add() {} }, textContent: "" });
  const olhos = elemento();
  const status = elemento();
  const botao = { dataset: { expressao: "feliz" }, addEventListener: (nome, cb) => eventos.set(nome, cb) };
  let finalizarConsulta;
  let consultas = 0;
  const document = {
    hidden: false, getElementById: id => ({ olhos, status }[id] || botao),
    querySelectorAll: seletor => seletor === "[data-expressao]" ? [botao] : []
  };
  botao.addEventListener = (nome, cb) => {
    if (!eventos.has(nome)) eventos.set(nome, cb);
  };
  const poll = [];
  runInNewContext(externo, {
    document, AbortSignal, setInterval: cb => poll.push(cb), setTimeout,
    fetch: async (rota, opcoes) => {
      assert.equal(rota, "/api/rosto");
      if (opcoes.method === "POST") return Response.json({ expressao: "feliz", direcao: "centro", piscada_id: 0 });
      consultas += 1;
      return new Promise(resolve => { finalizarConsulta = resolve; });
    }
  });
  poll[1]();
  assert.equal(consultas, 1);
  eventos.get("click")();
  await new Promise(setImmediate);
  assert.match(status.textContent, /Simulador conectado.*feliz/);
  finalizarConsulta(Response.json({ expressao: "triste", direcao: "centro" }));
  await new Promise(setImmediate);
  assert.match(status.textContent, /feliz/);
  poll[1]();
  finalizarConsulta(new Response("<html>", { status: 503 }));
  await new Promise(setImmediate);
  assert.match(status.textContent, /Prévia local/);
});

test("BIBOU OS rejeita API antiga e aceita uma instância atual após reinício", async () => {
  const document = { hidden: true, addEventListener() {} };
  const window = { location: new URL("http://127.0.0.1:5002/"), dispatchEvent() {} };
  const leitura = { conectado: true, modo: "virtual",
    leituras: { bateria: { nivel: 80 }, movimento: { velocidade: 0 } } };
  let dados = leitura;
  runInNewContext(script, { window, document, AbortSignal, setInterval() {}, CustomEvent: Event,
    fetch: async () => Response.json(dados) });
  await assert.rejects(window.BibouEstado.verificarServidor(), /desatualizada/);
  assert.equal(window.BibouEstado.obter().servidorDesatualizado, true);
  dados = { ...leitura, protocolo: 1, versao: "7.1.0", codigo_atual: false,
    instancia: "anterior", iniciado_em: "2026-12-07T18:00:00Z" };
  await assert.rejects(window.BibouEstado.verificarServidor(), /desatualizada/);
  dados = { ...dados, codigo_atual: true, instancia: "nova" };
  await window.BibouEstado.verificarServidor();
  assert.equal(window.BibouEstado.obter().conexao, "conectado");
  assert.equal(window.BibouEstado.ultimaLeitura().instancia, "nova");
});
