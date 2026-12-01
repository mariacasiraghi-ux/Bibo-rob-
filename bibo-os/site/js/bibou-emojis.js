(() => {
  "use strict";

  const olhos = window.BibouExpressoes;
  const ids = [
    "feliz", "triste", "bravo", "surpreso", "curioso", "sonolento",
    "carinhoso", "confuso", "assustado", "rindo", "neutro"
  ];
  const variantes = { sonolento: "sono", carinhoso: "carinho" };
  const nomes = { sonolento: "Sonolento", carinhoso: "Carinhoso" };
  const codigo = /\[\[bibou:([\w-]*)\]\]/g;
  const namespace = "http://www.w3.org/2000/svg";

  function criar(id, decorativo = false) {
    if (!ids.includes(id)) return null;
    const expressao = olhos[variantes[id] || id];
    const svg = document.createElementNS(namespace, "svg");
    svg.setAttribute("viewBox", "35 35 250 175");
    svg.setAttribute("class", "bibou-emoji bibou-emoji-" + id);
    svg.setAttribute("focusable", "false");
    if (decorativo) {
      svg.setAttribute("aria-hidden", "true");
    } else {
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", nomes[id] || expressao.nome);
    }
    const formas = [...expressao.olhos];
    if (id === "rindo") formas.push("M143 157 Q160 175 177 157 Q175 179 160 179 Q145 179 143 157 Z");
    for (const forma of formas) {
      const caminho = document.createElementNS(namespace, "path");
      caminho.setAttribute("d", forma);
      svg.append(caminho);
    }
    return svg;
  }

  function renderizar(destino, texto) {
    destino.replaceChildren();
    let inicio = 0;
    for (const trecho of texto.matchAll(codigo)) {
      destino.append(texto.slice(inicio, trecho.index));
      destino.append(criar(trecho[1]) || trecho[0]);
      inicio = trecho.index + trecho[0].length;
    }
    destino.append(texto.slice(inicio));
  }

  function conectar({ entrada, controle, botao, seletor, previa, ajustar }) {
    const atualizarPrevia = () => {
      previa.hidden = ![...entrada.value.matchAll(codigo)].some(trecho => ids.includes(trecho[1]));
      if (!previa.hidden) renderizar(previa, entrada.value);
    };
    function abrir(ativo) {
      seletor.hidden = !ativo;
      botao.setAttribute("aria-expanded", String(ativo));
      if (ativo) seletor.firstElementChild.focus();
    }

    botao.append(criar("feliz", true));
    for (const id of ids) {
      const opcao = document.createElement("button");
      opcao.type = "button";
      opcao.title = nomes[id] || olhos[id].nome;
      opcao.setAttribute("aria-label", opcao.title);
      opcao.append(criar(id, true));
      opcao.addEventListener("click", () => {
        const token = `[[bibou:${id}]]`;
        const { selectionStart, selectionEnd, maxLength, value } = entrada;
        if (value.length - (selectionEnd - selectionStart) + token.length > maxLength) return;
        entrada.setRangeText(token, selectionStart, selectionEnd, "end");
        atualizarPrevia();
        ajustar();
      });
      seletor.append(opcao);
    }
    botao.addEventListener("click", () => abrir(seletor.hidden));
    entrada.addEventListener("input", atualizarPrevia);
    document.addEventListener("click", evento => {
      if (!seletor.hidden && !controle.contains(evento.target)) abrir(false);
    });
    controle.addEventListener("keydown", evento => {
      if (evento.key === "Escape" && !seletor.hidden) {
        abrir(false);
        botao.focus();
      }
    });
    return () => {
      abrir(false);
      atualizarPrevia();
    };
  }

  window.BibouEmojis = {
    renderizar,
    conectar,
    paraFala: texto => texto.replace(codigo, " ").replace(/\s+/g, " ").trim()
  };
})();
