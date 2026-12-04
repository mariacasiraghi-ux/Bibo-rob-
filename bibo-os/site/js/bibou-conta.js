(() => {
  "use strict";

  async function requisicao(rota, metodo = "GET", dados) {
    const resposta = await fetch(`/api/${rota}`, {
      method: metodo, cache: "no-store",
      ...(dados !== undefined && {
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(dados)
      })
    });
    const resultado = await resposta.json();
    if (!resposta.ok) throw Object.assign(new Error(resultado.erro || "Falha na API local."), { status: resposta.status });
    return resultado;
  }

  window.BibouConta = { requisicao };
})();
