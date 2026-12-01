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
