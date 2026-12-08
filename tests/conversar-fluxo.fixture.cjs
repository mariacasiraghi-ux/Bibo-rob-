// Executa o JavaScript do chat e delega cada fetch ao cliente Flask do teste.
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { createInterface } = require("node:readline");
const { runInNewContext } = require("node:vm");
const { randomUUID } = require("node:crypto");

const entradaAPI = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
const avisar = dados => process.stdout.write(JSON.stringify(dados) + "\n");
const elementos = new Map();
const eventosJanela = new Map();
const armazenamento = new Map();
let iniciarChat;
let liberarResposta;
let receberVoz;
const falas = [];
let pararFala = 0;
let leituraSimulada;
function elemento() {
  const eventos = new Map();
  return {
    children: [], style: {}, dataset: {}, classList: { toggle() {}, add() {}, remove() {} },
    value: "", maxLength: 2000, checked: false, setAttribute() {}, focus() {}, remove() {},
    append(...filhos) { this.children.push(...filhos); },
    appendChild(filho) { this.append(filho); },
    replaceChildren(...filhos) { this.children = filhos; },
    addEventListener(nome, acao) { eventos.set(nome, acao); },
    emitir(nome, evento) { return eventos.get(nome)(evento); }
  };
}
const document = {
  getElementById(id) {
    if (!elementos.has(id)) elementos.set(id, elemento());
    return elementos.get(id);
  },
  createElement: elemento,
  querySelectorAll: () => [],
  addEventListener(nome, acao) { if (nome === "DOMContentLoaded") iniciarChat = acao; }
};
const localStorage = {
  getItem: chave => armazenamento.get(chave) ?? null,
  setItem: (chave, valor) => armazenamento.set(chave, valor)
};
const window = {
  confirm: () => true,
  localStorage, crypto: { randomUUID }, navigator: { onLine: true },
  addEventListener: (nome, acao) => eventosJanela.set(nome, acao),
  dispatchEvent: evento => eventosJanela.get(evento.type)?.(evento),
  matchMedia: () => ({ addEventListener() {} }),
  BibouVoz: {
    conectarPainel: (_, receber) => { receberVoz = receber; return () => {}; },
    falar: texto => falas.push(texto),
    pararFala: () => { pararFala += 1; }
  },
  BibouEstado: {
    url: rota => "/api/" + rota,
    consultar: () => window.dispatchEvent({ type: "bibou:estado" }),
    ultimaLeitura: () => leituraSimulada
  },
  BibouEmojis: {
    conectar: () => () => {},
    paraFala: texto => texto,
    criarRosto: expressao => ({ expressao }),
    renderizar: (balao, texto) => { balao.textContent = texto; }
  }
};
const ambiente = {
  window, document, localStorage, Event, AbortSignal,
  console: { log() {}, error: console.error },
  async fetch(rota, opcoes = {}) {
    avisar({ rota, metodo: opcoes.method || "GET", dados: opcoes.body ? JSON.parse(opcoes.body) : undefined });
    const { value } = await entradaAPI.next();
    const { status, resposta } = JSON.parse(value);
    if (opcoes.body && JSON.parse(opcoes.body).mensagem === "Mensagem atrasada fictícia") {
      await new Promise(resolve => { liberarResposta = resolve; });
    }
    if (rota === "/api/conversar" && resposta?.expressao) {
      leituraSimulada = { expressao: resposta.expressao };
    }
    return { ok: status === 200, json: async () => resposta };
  }
};
for (const arquivo of ["bibou-pessoas", "bibou-memoria", "bibou-conta", "conversar"]) {
  runInNewContext(readFileSync(resolve(__dirname, "../bibo-os/site/js", arquivo + ".js"), "utf8"), ambiente);
}

async function executar() {
  const pessoas = window.BibouPessoas;
  const criar = nome => pessoas.salvar({
    nome, tipo: "conhecida", apelido: "", avatar: "", cor: "", preferencias: "", estilo: "calmo"
  });
  const alfa = criar("Alfa");
  const beta = criar("Beta");
  pessoas.confirmarIdentidade(alfa.id);
  iniciarChat();
  async function enviar(texto) {
    document.getElementById("entradaMensagem").value = texto;
    document.getElementById("formConversa").emitir("submit", { preventDefault() {} });
    await new Promise(resolve => setTimeout(resolve, 0));
    // O teste devolve a resposta pela entrada padrão. A próxima mensagem só segue após a renderização.
    const area = document.getElementById("mensagens");
    const ultima = () => area.children.at(-1);
    const limite = Date.now() + 5000;
    while (ultima()?.className !== "chat-message bot" || ultima()?.id === "digitando") {
      if (Date.now() > limite) throw new Error("Resposta do chat não renderizada.");
      await new Promise(resolve => setTimeout(resolve, 5));
    }
  }
  if (["limpar-conta", "trocar-conta"].includes(process.argv[2])) {
    window.navigator.onLine = false;
    const botaoConta = document.getElementById("usarContaBibou");
    await botaoConta.emitir("click");
    document.getElementById("respostasFaladas").checked = true;
    document.getElementById("entradaMensagem").value = "Mensagem atrasada fictícia";
    document.getElementById("formConversa").emitir("submit", { preventDefault() {} });
    const limite = Date.now() + 5000;
    while (!liberarResposta) {
      if (Date.now() > limite) throw new Error("A resposta atrasada não chegou ao teste.");
      await new Promise(resolve => setTimeout(resolve, 5));
    }
    const cancelamentosAnteriores = pararFala;
    if (process.argv[2] === "limpar-conta") {
      document.getElementById("limparConversa").emitir("click");
    } else {
      await botaoConta.emitir("click");
      await botaoConta.emitir("click");
    }
    liberarResposta();
    await new Promise(resolve => setTimeout(resolve, 0));
    function contemAtrasada(e) {
      return e.textContent?.includes("atrasada") || e.children.some(contemAtrasada);
    }
    const exibiuAtrasada = contemAtrasada(document.getElementById("mensagens"));
    await enviar("O que acabei de dizer?");
    avisar({ concluido: true, exibiuAtrasada, falouApenasRespostaAtual: falas.length === 1,
      cancelouFala: pararFala > cancelamentosAnteriores });
    return;
  }
  if (process.argv[2] === "conta") {
    window.navigator.onLine = false;
    await document.getElementById("usarContaBibou").emitir("click");
    await enviar("BIBOU, você se lembra qual é a minha cor favorita?");
    const botaoOuvir = document.getElementById("mensagens").children.at(-1).children.at(-1).children.at(-1).children.at(-1);
    botaoOuvir.emitir("click");
    document.getElementById("repetirRespostaBibou").emitir("click");
    document.getElementById("respostasFaladas").checked = true;
    await receberVoz("A maquete terá quatro janelas.");
    await enviar("Quantas janelas eu disse que a maquete teria?");
    const expressao = document.getElementById("rostoChat").dataset.expressao;
    const antesDoLogout = pararFala;
    window.dispatchEvent({ type: "storage", key: "bibou_sessao_alterada" });
    botaoOuvir.emitir("click");
    avisar({ concluido: true, falas, expressao, cancelouNoLogout: pararFala > antesDoLogout,
      persistiuNoNavegador: [...armazenamento.values()].some(valor => valor.includes("quatro janelas")) });
    return;
  }
  if (process.argv[2] === "confirmar-memoria") {
    const assert = require("node:assert/strict");
    window.navigator.onLine = false;
    pessoas.autorizarAprendizado(alfa.id, true);
    const painel = document.getElementById("propostasMemoriaIndividual");
    await enviar("Estou desenvolvendo um projeto chamado Saturno.");
    assert.equal(pessoas.obter(alfa.id).memorias.length, 0);
    painel.children.at(-1).children[1].emitir("click");
    assert.equal(pessoas.obter(alfa.id).memorias[0].texto, "Projeto: Saturno.");
    await enviar("Minha gata se chama Lua.");
    painel.children.at(-1).children[2].emitir("click");
    assert.equal(pessoas.obter(alfa.id).memorias.length, 1);
    await enviar("Meu projeto agora se chama Netuno.");
    const salvarAtrasado = painel.children.at(-1).children[1];
    pessoas.confirmarIdentidade(beta.id);
    salvarAtrasado.emitir("click");
    assert.equal(pessoas.obter(alfa.id).memorias[0].texto, "Projeto: Saturno.");
    assert.equal(pessoas.obter(beta.id).memorias.length, 0);
    avisar({ concluido: true });
    return;
  }
  if (process.argv[2] === "ultima-pergunta") {
    await enviar("Estou montando um projeto fictício chamado Aurora.");
    await enviar("Qual é a sua bateria?");
    await enviar("O que acabei de perguntar?");
    window.navigator.onLine = false;
    await enviar("Onde fica a base virtual");
    await enviar("A maquete terá duas janelas.");
    await enviar("Qual foi minha última pergunta?");
    await enviar("Qual foi minha última mensagem?");
    pessoas.confirmarIdentidade(beta.id);
    await enviar("Você lembra a minha última pergunta?");
    pessoas.confirmarIdentidade(pessoas.visitante);
    await enviar("Estou desenhando uma estrela.");
    await enviar("O que eu perguntei por último?");
    pessoas.confirmarIdentidade(alfa.id);
    pessoas.confirmarIdentidade(pessoas.visitante);
    await enviar("O que acabei de perguntar?");
    avisar({ concluido: true });
    return;
  }
  await enviar("BIBOU, estou montando um projeto fictício chamado Aurora.");
  await enviar("Qual é o nome do projeto que acabei de mencionar?");
  pessoas.confirmarIdentidade(beta.id);
  window.navigator.onLine = false;
  await enviar("Qual é o nome do projeto que acabei de mencionar?");
  await enviar("Modelei uma maquete batizada Estação Boreal.");
  await enviar("Qual é o nome da maquete que eu citei?");
  await enviar("O cartaz terá três estrelas.");
  await enviar("Quantas estrelas eu mencionei?");
  pessoas.confirmarIdentidade(pessoas.visitante);
  await enviar("Desenhei um barco chamado Brisa.");
  pessoas.confirmarIdentidade(alfa.id);
  pessoas.confirmarIdentidade(pessoas.visitante);
  await enviar("Qual é o nome do barco que acabei de mencionar?");
  avisar({ concluido: true });
}

executar().then(() => process.exit(0)).catch(erro => {
  console.error(erro);
  process.exit(1);
});
