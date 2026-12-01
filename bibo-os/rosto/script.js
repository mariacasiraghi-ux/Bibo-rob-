
const olhos = document.getElementById("olhos");
const statusTexto = document.getElementById("status");

const API_ROSTO = location.protocol === "file:" || ["5500", "5501"].includes(location.port)
    ? "http://127.0.0.1:5002" : location.origin;
const SERVIDOR = API_ROSTO + "/api/rosto";

let expressaoAtual = "normal";
let direcaoAtual = "centro";
let piscando = false;

let ultimaDirecaoServidor = 0;
let direcaoServidor = null;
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
        if (!resposta.ok) return;
        const estado = await resposta.json();
        if (dados.piscar) ultimaPiscadaServidor = estado.piscada_id;
        if (dados.direcao) {
            direcaoServidor = estado.direcao;
            ultimaDirecaoServidor = Date.now();
        }
    } catch {
        // Os controles continuam disponíveis como prévia local.
    }
}

document.querySelectorAll("[data-expressao]").forEach(botao => {
    botao.addEventListener("click", () => {
        const expressao = botao.dataset.expressao;
        mudarExpressao(expressao);
        publicarRosto({ expressao });
    });
});
document.querySelectorAll("[data-olhar]").forEach(botao => {
    botao.addEventListener("click", () => {
        const direcao = botao.dataset.olhar;
        olhar(direcao);
        publicarRosto({ direcao });
    });
});
document.getElementById("piscarManual").addEventListener("click", () => {
    piscar();
    publicarRosto({ piscar: true });
});

// Movimento automatico dos olhos
function movimentarOlhos() {
    // Prioriza comandos recentes do servidor
    if (Date.now() - ultimaDirecaoServidor < 3000) {
        return;
    }

    const direcaoAleatoria =
        direcoes[Math.floor(Math.random() * direcoes.length)];

    olhar(direcaoAleatoria);
}

// Consultar o cerebro do BIBO
async function consultarServidor() {
    try {
        const resposta = await fetch(SERVIDOR);

        if (!resposta.ok) {
            throw new Error("Servidor indisponivel");
        }

        const dados = await resposta.json();

        if (expressoes.includes(dados.expressao)) {
            mudarExpressao(dados.expressao);
        }

        if (
            direcoes.includes(dados.direcao) &&
            dados.direcao !== direcaoServidor
        ) {
            direcaoServidor = dados.direcao;
            ultimaDirecaoServidor = Date.now();
            olhar(dados.direcao);
        }
        if (Number.isInteger(dados.piscada_id)) {
            if (ultimaPiscadaServidor !== null && ultimaPiscadaServidor !== dados.piscada_id) piscar();
            ultimaPiscadaServidor = dados.piscada_id;
        }

    } catch (erro) {
        console.log("[BIBO] Aguardando servidor...");
    }
}

// Piscar automaticamente
setInterval(piscar, 4000);

// Movimentar olhos automaticamente
setInterval(movimentarOlhos, 2500);

// Consultar servidor a cada segundo
setInterval(consultarServidor, 1000);

atualizarRosto();
consultarServidor();
