(() => {
  "use strict";

  async function lerResposta(resposta) {
    let resultado;
    try {
      resultado = await resposta.json();
    } catch {
      throw Object.assign(new Error("A API do BIBOU retornou uma resposta inválida. Abra a interface pelo servidor local."),
        { status: resposta.status, respostaApi: true });
    }
    if (!resposta.ok || !resultado || typeof resultado !== "object" || Array.isArray(resultado)) {
      const mensagem = typeof resultado?.erro === "string" ? resultado.erro : "A API local recusou a operação.";
      throw Object.assign(new Error(mensagem), { status: resposta.status, respostaApi: true });
    }
    return resultado;
  }

  async function requisicao(rota, metodo = "GET", dados) {
    if (rota !== "conta/sair") await window.BibouEstado?.verificarServidor?.();
    const resposta = await fetch(`/api/${rota}`, {
      method: metodo, cache: "no-store",
      ...(dados !== undefined && {
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(dados)
      })
    });
    const resultado = await lerResposta(resposta);
    if (["conta/entrar", "conta/sair"].includes(rota) || resultado.apagada === true) {
      try {
        window.localStorage.setItem("bibou_sessao_alterada", window.crypto.randomUUID());
      } catch {
        // A sessão HTTP continua válida quando o navegador bloqueia o armazenamento.
      }
    }
    return resultado;
  }

  window.BibouConta = { requisicao, lerResposta };
})();
