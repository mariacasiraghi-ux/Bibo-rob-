
const olhos = document.getElementById("olhos");
const statusTexto = document.getElementById("status");

const API_ROSTO = location.protocol === "file:" || ["5500", "5501"].includes(location.port)
    ? "http://127.0.0.1:5002" : location.origin;
const SERVIDOR = API_ROSTO + "/api/rosto";

let expressaoAtual = "normal";
let direcaoAtual = "centro";
let piscando = false;

let ultimaPiscadaServidor = null;

const expressoes = [
    "normal",
    "feliz",
    "triste",
    "surpreso", "neutro", "bravo", "assustado", "curioso",
    "sonolento", "sono", "calmo", "carinho", "animado"
];

const direcoes = [
    "esquerda",
    "direita",
    "cima",
    "baixo",
    "centro"
];

function atualizarRosto() {
    if (!olhos) return;

    olhos.className = "olhos";

    if (expressaoAtual !== "normal") {
        olhos.classList.add(expressaoAtual);
    }

    olhos.classList.add("olhar-" + direcaoAtual);

    if (piscando) {
        olhos.classList.add("piscando");
    }

    if (statusTexto) {
        statusTexto.textContent =
            "Expressão: " + expressaoAtual +
            " | Olhando: " + direcaoAtual;
    }
}

function mudarExpressao(expressao) {
    if (!expressoes.includes(expressao)) return;

    expressaoAtual = expressao;
    atualizarRosto();
}

function olhar(direcao) {
    if (!direcoes.includes(direcao)) return;

    direcaoAtual = direcao;
    atualizarRosto();
}

function piscar() {
    if (piscando) return;

    piscando = true;
    atualizarRosto();

    setTimeout(() => {
        piscando = false;
        atualizarRosto();
    }, 180);
}

async function publicarRosto(dados) {
    try {
        const resposta = await fetch(SERVIDOR, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(dados)
        });
        if (!resposta.ok) throw new Error("Comando facial nao confirmado.");
        const estado = await resposta.json();
        aplicarRosto(estado);
    } catch {
        console.log("[BIBOU] Comando facial nao confirmado.");
    }
}

document.querySelectorAll("[data-expressao]").forEach(botao => {
    botao.addEventListener("click", () => {
        const expressao = botao.dataset.expressao;
        publicarRosto({ expressao });
    });
});
document.querySelectorAll("[data-olhar]").forEach(botao => {
    botao.addEventListener("click", () => {
        const direcao = botao.dataset.olhar;
        publicarRosto({ direcao });
    });
});
document.getElementById("piscarManual").addEventListener("click", () => {
    publicarRosto({ piscar: true });
});

function aplicarRosto(dados) {
    mudarExpressao(dados.expressao);
    olhar(dados.direcao);
    if (Number.isInteger(dados.piscada_id)) {
        if (ultimaPiscadaServidor !== null && ultimaPiscadaServidor !== dados.piscada_id) piscar();
        ultimaPiscadaServidor = dados.piscada_id;
    }
}

// Consultar o cerebro do BIBO
async function consultarServidor() {
    try {
        const resposta = await fetch(SERVIDOR, { cache: "no-store" });

        if (!resposta.ok) {
            throw new Error("Servidor indisponivel");
        }

        const dados = await resposta.json();

        aplicarRosto(dados);
    } catch (erro) {
        console.log("[BIBO] Aguardando servidor...");
    }
}

// Piscar automaticamente
setInterval(piscar, 4000);

// Consultar servidor a cada segundo
setInterval(consultarServidor, 1000);

atualizarRosto();
consultarServidor();
