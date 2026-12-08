(() => {
  "use strict";

  const chave = "bibou_memoria_geral_v1";
  const inicial = [
    { id: "identidade", texto: "Identidade: BIBOU é o robô companheiro do BIBOU OS." },
    { id: "criadoras", texto: "Criadores oficiais: Duda, Gabi, Maria, Naty e Bernardo. Projeto desenvolvido no SENAI Mecatrônica de Caxias do Sul." },
    { id: "personalidade", texto: "Personalidade: simpática, curiosa e acolhedora." },
    { id: "projeto", texto: "Projeto: o BIBOU OS conecta a interface ao cérebro Python e ao ESP32 virtual." }
  ];

  function geral() {
    const salvo = window.localStorage.getItem(chave);
    return salvo === null ? inicial.map(item => ({ ...item })) : JSON.parse(salvo).map(item =>
      item.id === "criadoras" && item.texto === "Criadoras: os nomes ainda não foram informados."
        ? { ...item, texto: inicial[1].texto } : item);
  }

  function gravarGeral(itens) {
    window.localStorage.setItem(chave, JSON.stringify(itens));
    return JSON.stringify(geral()) === JSON.stringify(itens);
  }

  function salvarGeral(texto, id = "") {
    if (!texto.trim() || texto.length > 4000) return false;
    const itens = geral();
    const atual = id && itens.find(item => item.id === id);
    if (id && !atual) return false;
    if (atual) atual.texto = texto;
    else itens.push({ id: window.crypto.randomUUID(), texto });
    return gravarGeral(itens);
  }

  function apagarGeral(id) {
    return gravarGeral(geral().filter(item => item.id !== id));
  }

  function fontesAnteriores() {
    function ler(chave) {
      try { return JSON.parse(window.localStorage.getItem(chave)); } catch { return null; }
    }
    const chat = ler("bibou_os_chat_premium_v1");
    const antigo = ler("bibou_os_memoria_v1");
    return [
      ...(Array.isArray(chat) ? chat.map(item => ({ origem: "Mensagem", autor: item?.autor, texto: item?.texto })) : []),
      ...(Array.isArray(antigo?.memorias) ? antigo.memorias.map(item => ({
        origem: "Memória anterior", texto: typeof item === "string" ? item : item?.texto
      })) : [])
    ].filter(item => typeof item.texto === "string" && item.texto.trim());
  }

  function importar(destino, textos) {
    if (!textos.length || textos.some(texto => !texto.trim() || texto.length > 4000)) return false;
    if (destino === "geral") {
      return gravarGeral([...geral(), ...textos.map(texto => ({ id: window.crypto.randomUUID(), texto }))]);
    }
    return window.BibouPessoas.importarMemorias(destino, textos);
  }

  const registroCriadoras = /^(?:criadoras\s*:|(?:as )?criadoras d[oe] (?:bibou|bibo|rob[o\u00f4]) s[a\u00e3]o\s+|(?:o )?(?:bibou|bibo|rob[o\u00f4]) foi criado por\s+)\s*(.+)$/iu;

  function criadorasDoRegistro(texto) {
    const nomes = texto.trim().match(registroCriadoras)?.[1]?.trim();
    return nomes && !/\b(?:nao|desconhecid[oa]s?|a confirmar|pendente)\b/.test(normalizar(nomes)) ? nomes : null;
  }

  function confirmarCriadoras(texto) {
    const valor = texto.trim();
    const nomes = criadorasDoRegistro("Criadoras: " + valor.replace(registroCriadoras, "$1"));
    if (!nomes || nomes.length > 120 || declaracaoPrivada(nomes) || !/\p{L}/u.test(nomes)) return false;
    const itens = geral();
    const ultimo = itens.findLast(item => criadorasDoRegistro(item.texto));
    if (ultimo && normalizar(criadorasDoRegistro(ultimo.texto)) === normalizar(nomes)) return true;
    return salvarGeral("Criadoras: " + nomes);
  }

  function contextoGeral() {
    const itens = geral();
    const criadoras = itens.findLast(item => criadorasDoRegistro(item.texto));
    const base = itens.filter(item => item !== criadoras && inicial.some(original => original.id === item.id));
    const recentes = itens.filter(item => item !== criadoras && !base.includes(item));
    const limiteRecentes = 20 - base.length - (criadoras ? 1 : 0);
    return [...base, ...recentes.slice(-limiteRecentes),
      ...(criadoras ? [criadoras] : [])].map(item => item.texto);
  }

  const pedido = /^(?:por favor[,]?\s+)?(?:lembre[ -]se disso|guarde essa informa(?:ç|c)(?:ã|a)o|quero que voc(?:ê|e) lembre desta frase|lembre[ -]se|memorize|guarde)(?:[.!?]+)?(?:\s*:\s?([\s\S]*))?\s*$/iu;
  const normalizar = texto => texto.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "")
    .replace(/[!?.,]+/g, " ").trim().replace(/\s+/g, " ");

  function contextoIndividual(perfil, mensagem) {
    const comuns = new Set(["sobre", "quero", "voce", "vamos", "conversar", "gosto", "minha", "favorita", "lembranca"]);
    const equivalentes = { desenvolvendo: "projeto", desenvolvo: "projeto", projetos: "projeto",
      pet: "estimacao", pets: "estimacao", passatempo: "hobby", dancar: "danca",
      pratico: "pratica", praticar: "pratica", visitei: "visita", conheci: "visita" };
    const palavras = texto => normalizar(texto).split(/\W+/)
      .map(termo => equivalentes[termo] || termo);
    const termos = new Set(palavras(mensagem).filter(termo => termo.length >= 4 && !comuns.has(termo)));
    const itens = perfil?.memorias || [];
    return itens.map((item, indice) => ({
      item, indice, relevancia: [...new Set(palavras(item.texto + " " + (item.chave || "")))]
        .filter(termo => termos.has(termo)).length
    })).sort((a, b) => b.relevancia - a.relevancia || b.indice - a.indice)
      .slice(0, 12).map(({ item }) => item.texto);
  }

  function confirmarProposta(proposta) {
    if (!["identidade", "criadoras", "projeto"].includes(proposta?.chave) ||
        typeof proposta.texto !== "string") return false;
    if (!proposta.texto.trim() || proposta.texto.length > 4000) return false;
    if (proposta.chave === "criadoras") return confirmarCriadoras(proposta.texto);
    const dados = geral();
    const atual = dados.find(item => item.id === proposta.chave);
    if (atual) atual.texto = proposta.texto;
    else dados.push({ id: proposta.chave, texto: proposta.texto });
    return gravarGeral(dados);
  }

  function declaracaoPrivada(texto) {
    return /\b(?:minh[ao] (?:senha|cpf|rg|telefone|endereco|diagnostico|chave (?:pix|privada|de api)|token)|(?:api[_ -]?key|password|secret|token[_ -]?de[_ -]?acesso))\s*(?:e\s+|[:=]\s*)\S/.test(normalizar(texto));
  }

  function comando(texto, historico, perfil) {
    const guardar = texto.trimStart().match(pedido);
    const consulta = normalizar(texto);
    if (guardar) {
      if (!perfil) return "Selecione um perfil cadastrado para salvar uma memória individual.";
      const literal = guardar[1] ?? [...historico].reverse().find(
        item => item.autor === "user" && !pedido.test(item.texto.trimStart())
      )?.texto;
      if (!literal?.trim()) return "Qual frase você quer que eu guarde? Use “Memorize: ” seguido da frase.";
      if (literal.length > 4000) return "A memória comporta até 4000 caracteres. Envie a frase em partes.";
      try {
        const pessoas = window.BibouPessoas;
        if (pessoas.editarMemoria(perfil.id, literal)) {
          return "Frase salva exatamente como você escreveu.";
        }
      } catch {
        return "Não consegui salvar a informação neste navegador.";
      }
      return "Não consegui confirmar que a informação foi salva.";
    }

    if (/^(?:(?:qual (?:e )?(?:(?:a|eh a) )?|voce (?:sabe|lembra) )?(?:da )?minha cor (?:favorita|preferida))$/.test(consulta)) {
      return perfil?.cor ? `Sua cor favorita é ${perfil.cor}.`
        : "Ainda não há uma cor favorita salva neste perfil.";
    }
    if (/^(?:qual (?:foi|e) a (?:ultima )?frase|repita a (?:ultima )?frase|voce (?:se )?lembra da frase)(?: (?:salva|memorizada|que (?:(?:eu )?pedi para (?:voce )?(?:memorizar|guardar)|(?:voce )?(?:memorizou|guardou))))?$/.test(consulta)) {
      return perfil?.memorias?.at(-1)?.texto ?? "Ainda não há uma frase salva neste perfil.";
    }
    return null;
  }

  window.BibouMemoria = { geral, salvarGeral, apagarGeral, contextoGeral, contextoIndividual,
    fontesAnteriores, importar, comando, confirmarProposta, confirmarCriadoras, declaracaoPrivada };
})();
