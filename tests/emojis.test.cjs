const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

function elemento(tag) {
  const listeners = new Map();
  return {
    tag, children: [], atributos: {},
    append(...filhos) { this.children.push(...filhos); },
    replaceChildren() { this.children.length = 0; },
    setAttribute(nome, valor) { this.atributos[nome] = valor; },
    get firstElementChild() { return this.children[0]; },
    addEventListener: (nome, callback) => listeners.set(nome, callback),
    emitir: nome => listeners.get(nome)(),
    focus() {}
  };
}

function montar() {
  const window = {};
  const document = {
    createElement: elemento,
    createElementNS: (_, tag) => elemento(tag),
    addEventListener() {}
  };
  for (const arquivo of ["bibou-expressoes", "bibou-emojis"]) {
    runInNewContext(readFileSync(resolve(__dirname, "../bibo-os/site/js", arquivo + ".js"), "utf8"),
      { window, document });
  }
  return window.BibouEmojis;
}

test("renderiza SVGs locais no meio do texto e mantém HTML e IDs desconhecidos como texto", () => {
  const emojis = montar();
  const destino = elemento("div");
  emojis.renderizar(destino, "Oi [[bibou:feliz]] <img src=x> [[bibou:constructor]] [[bibou:rindo]]");
  const svgs = destino.children.filter(filho => filho.tag === "svg");
  assert.deepEqual(svgs.map(svg => svg.atributos["aria-label"]), ["Feliz", "Rindo"]);
  assert.ok(svgs.every(svg => svg.children.every(caminho => caminho.tag === "path")));
  assert.ok(destino.children.includes(" <img src=x> "));
  assert.ok(destino.children.includes("[[bibou:constructor]]"));
});

test("o seletor oferece 11 opções e insere vários emojis em uma mensagem sem texto", () => {
  const emojis = montar();
  const entrada = Object.assign(elemento("textarea"), {
    value: "", selectionStart: 0, selectionEnd: 0, maxLength: 1000,
    setRangeText(texto, inicio, fim) {
      this.value = this.value.slice(0, inicio) + texto + this.value.slice(fim);
      this.selectionStart = this.selectionEnd = inicio + texto.length;
    }
  });
  const seletor = Object.assign(elemento("div"), { hidden: true });
  const botao = elemento("button");
  const previa = elemento("div");
  const limpar = emojis.conectar({
    entrada, controle: elemento("div"), botao, seletor, previa, ajustar() {}
  });
  assert.equal(seletor.children.length, 11);
  botao.emitir("click");
  assert.equal(seletor.hidden, false);
  seletor.children[0].emitir("click");
  seletor.children[10].emitir("click");
  assert.equal(entrada.value, "[[bibou:feliz]][[bibou:neutro]]");
  assert.equal(previa.children.filter(filho => filho.tag === "svg").length, 2);
  const salvo = JSON.parse(JSON.stringify({ texto: entrada.value }));
  const historico = elemento("div");
  emojis.renderizar(historico, salvo.texto);
  assert.equal(historico.children.filter(filho => filho.tag === "svg").length, 2);
  entrada.value = "";
  limpar();
  assert.equal(seletor.hidden, true);
  assert.equal(previa.hidden, true);
});

test("síntese remove códigos em respostas mistas ou compostas só de emojis", () => {
  const emojis = montar();
  assert.equal(emojis.paraFala("Oi [[bibou:feliz]] BIBOU! [[bibou:rindo]]"), "Oi BIBOU!");
  assert.equal(emojis.paraFala("[[bibou:neutro]][[bibou:desconhecido]]"), "");
});

test("formata asteriscos do bot com DOM seguro e preserva multiplicacao e emojis", () => {
  const emojis = montar();
  const bot = elemento("div");
  emojis.renderizar(bot, "**Conclusao [[bibou:feliz]]** e *hipotese*.\n* 2 * 3\n" +
    "`**literal**` e **<img src=x>**", true);
  const destaques = bot.children.filter(filho => filho.tag === "strong");
  assert.equal(destaques.length, 2);
  assert.ok(destaques[0].children.some(filho => filho.tag === "svg"));
  assert.ok(destaques[1].children.includes("<img src=x>"));
  assert.deepEqual(bot.children.find(filho => filho.tag === "em").children, ["hipotese"]);
  assert.equal(bot.children.find(filho => filho.tag === "code").textContent, "**literal**");
  assert.ok(bot.children.join("").includes("\u2022 2 * 3"));

  const usuario = elemento("div");
  emojis.renderizar(usuario, "**texto do usuario**");
  assert.ok(usuario.children.includes("**texto do usuario**"));
});
