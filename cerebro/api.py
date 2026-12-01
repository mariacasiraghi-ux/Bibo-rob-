
import sys
import threading
import uuid
from pathlib import Path

from flask import Flask, request, jsonify, redirect, send_from_directory
from flask_cors import CORS

# Permitir imports estáveis tanto ao iniciar api.py quanto ao importar app.
RAIZ_PROJETO = Path(__file__).resolve().parent.parent
PASTA_CEREBRO = Path(__file__).resolve().parent
for caminho in (str(PASTA_CEREBRO), str(RAIZ_PROJETO)):
    if caminho in sys.path:
        sys.path.remove(caminho)
    sys.path.insert(0, caminho)

from config import MODO_IA, MODELO_GEMINI, PORTA_API, obter_chave_gemini
from conversa import ConversaBibo, ESTILOS_CONVERSA
from comandos import interpretar_comando
from aprendizado import analisar, declaracao_privada
from emojis import sem_emojis_bibou
from controlador import ControladorBibo
from esp32.esp32_virtual import ESP32Virtual

app = Flask(__name__)

# Enderecos autorizados durante o desenvolvimento
ORIGENS_PERMITIDAS = [
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "http://127.0.0.1:5501",
    "http://localhost:5501"
]

# Configurar CORS para a API
CORS(
    app,
    origins=ORIGENS_PERMITIDAS,
    methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"]
)

# Inicializar o cerebro
bibo = ConversaBibo()
controlador = ControladorBibo()
controle_lock = threading.RLock()
sessao_controle_ativa = None
geracao_controle = 0
sequencia_controle = 0
DIRECOES_PERMITIDAS = ESP32Virtual.MOVIMENTOS_VALIDOS
rosto = {"direcao": "centro", "piscada_id": 0}
conversa_lock = threading.Lock()
PASTA_INTERFACE = RAIZ_PROJETO / "bibo-os"


@app.get("/")
def inicio():
    return redirect("/site/html/index.html")


@app.get("/site/<path:arquivo>")
def arquivos_site(arquivo):
    pasta, _, nome = arquivo.partition("/")
    if pasta not in ("html", "js", "css") or not nome:
        return "", 404
    return send_from_directory(PASTA_INTERFACE / "site" / pasta, nome)


@app.get("/rosto/")
@app.get("/rosto/<path:arquivo>")
def arquivos_rosto(arquivo="index.html"):
    if arquivo not in ("index.html", "script.js", "style.css"):
        return "", 404
    return send_from_directory(PASTA_INTERFACE / "rosto", arquivo)


@app.route("/api/status", methods=["GET"])
def status():
    with controle_lock:
        estado = controlador.esp32.consultar_estado()
        gerenciador = controlador.seguranca.gerenciador
        leituras = estado["leituras"]
        return jsonify({
            "online": True,
            "nome": "BIBO",
            "sistema": "Cerebro Python",
            "gemini": {
                "configurado": MODO_IA == "gemini" and bool(obter_chave_gemini()),
                "modelo": MODELO_GEMINI
            },
            **controlador.comunicacao.verificar_conexao(),
            **estado,
            "analise": gerenciador.analisador.analisar(leituras),
            "energia": gerenciador.monitor_bateria.verificar(**leituras["bateria"])
        })


@app.post("/api/energia")
def energia():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or dados.get("comando") not in ("retornar_base", "sair_base"):
        return jsonify({"erro": "Comando de energia invalido."}), 400
    with controle_lock:
        resultado = controlador.enviar_comando(
            {"sistema": "energia", "acao": dados["comando"]}, sincronizar_estado=False
        )
        if not resultado["sucesso"]:
            return jsonify({"erro": resultado["mensagem"]}), 409
        invalidar_sessao()
        return status()


@app.post("/api/sensores")
def ajustar_sensores():
    dados = request.get_json(silent=True)
    limites = {"bateria": (0, 100), "inclinacao": (-30, 30), "motor": (0, 100)}
    if not isinstance(dados, dict) or not dados or set(dados) - (limites.keys() | {"distancias"}):
        return jsonify({"erro": "Ajustes virtuais invalidos."}), 400
    for campo, (minimo, maximo) in limites.items():
        if campo in dados and (type(dados[campo]) is not int or not minimo <= dados[campo] <= maximo):
            return jsonify({"erro": f"Valor invalido para {campo}."}), 400
    if "distancias" in dados:
        distancias = dados["distancias"]
        if (not isinstance(distancias, dict) or set(distancias) != {"frente", "esquerda", "direita"}
            or any(type(valor) is not int or not 0 <= valor <= 400 for valor in distancias.values())):
            return jsonify({"erro": "Distancias invalidas."}), 400
    with controle_lock:
        if controlador.comunicacao.modo != "virtual":
            return jsonify({"erro": "Simulador indisponivel."}), 503
        if "bateria" in dados and controlador.esp32.recarga != "fora":
            return jsonify({"erro": "Saia da base para ajustar a bateria."}), 409
        controlador.esp32.ajustar_sensores(dados)
        seguro = controlador.seguranca.gerenciador.consultar()["analise"]["seguro_para_mover"]
        if not seguro and controlador.estado == "MOVIMENTANDO":
            controlador.enviar_comando({"sistema": "motores", "acao": "parar"}, sincronizar_estado=False)
            invalidar_sessao()
        if "motor" in dados:
            if sessao_controle_ativa is not None and controlador.estado in ("MOVIMENTANDO", "GESTICULANDO"):
                return jsonify({"erro": "Solte o controle ativo antes de testar os motores."}), 409
            velocidade = dados["motor"]
            resultado = controlador.enviar_comando({
                "sistema": "motores",
                "acao": "frente" if velocidade else "parar",
                "parametros": {"velocidade": velocidade}
            }, sincronizar_estado=False)
            if not resultado["sucesso"]:
                return jsonify({"erro": resultado["mensagem"]}), 409
        return status()


@app.route("/api/conversar", methods=["POST"])
def conversar():
    dados = request.get_json(silent=True)

    if not isinstance(dados, dict):
        return jsonify({
            "erro": "Envie um JSON valido."
        }), 400

    mensagem = dados.get("mensagem")

    if not isinstance(mensagem, str):
        return jsonify({
            "erro": "A mensagem precisa ser um texto."
        }), 400

    if len(mensagem) > 2000:
        return jsonify({
            "erro": "Mensagem muito longa."
        }), 400

    if declaracao_privada(mensagem):
        return jsonify({
            "texto": "Essa mensagem parece conter dados privados. Envie uma versão sem esses dados.",
            "expressao": "calmo", "origem": "privacidade"
        })

    historico = dados.get("historico")
    perfil = dados.get("perfil")
    memoria_geral = dados.get("memoria_geral", [])
    aprender = dados.get("aprendizado", False)
    if type(aprender) is not bool or (aprender and not isinstance(perfil, dict)):
        return jsonify({"erro": "Autorizacao de aprendizado invalida."}), 400
    def memorias_validas(itens, limite):
        return isinstance(itens, list) and len(itens) <= limite and all(
            isinstance(item, str) and len(item) <= 4000 for item in itens
        )
    if not memorias_validas(memoria_geral, 20):
        return jsonify({"erro": "Memoria geral invalida."}), 400
    if "perfil" in dados and (
        not isinstance(perfil, dict) or set(perfil) - {"nome", "apelido", "cor", "preferencias", "memorias"} or any(
            not isinstance(valor, str) or len(valor) > (350 if campo == "preferencias" else 60)
            for campo, valor in perfil.items() if campo != "memorias"
        ) or not memorias_validas(perfil.get("memorias", []), 12)
    ):
        return jsonify({"erro": "Perfil invalido."}), 400
    if perfil is not None and historico is None:
        return jsonify({"erro": "Envie o historico do perfil."}), 400
    estilo = dados.get("estilo", "fofo")
    if not isinstance(estilo, str) or estilo not in ESTILOS_CONVERSA:
        return jsonify({"erro": "Estilo de conversa invalido."}), 400
    if "historico" in dados and (
        not isinstance(historico, list) or len(historico) > 12 or any(
            not isinstance(item, dict) or item.get("role") not in ("user", "model")
            or not isinstance(item.get("texto"), str) or len(item["texto"]) > 4000
            for item in historico
        )
    ):
        return jsonify({"erro": "Historico invalido."}), 400
    if historico is not None:
        historico = [item for item in historico if not declaracao_privada(item["texto"])]

    comando = interpretar_comando(sem_emojis_bibou(mensagem))
    if comando:
        with controle_lock:
            if comando["sistema"] in ("motores", "gestos", "bracos", "corpo", "energia"):
                invalidar_sessao()
            resultado = controlador.enviar_comando(comando, sincronizar_estado=False)
            expressao = controlador.esp32.consultar_estado()["expressao"]
        return jsonify({
            "texto": "Comando executado no simulador!" if resultado["sucesso"]
            else resultado["mensagem"],
            "expressao": expressao,
            "comando": resultado
        })

    with conversa_lock:
        descoberta = analisar(mensagem)
        fatos = descoberta["fatos"] if aprender else []
        resposta = bibo.responder(mensagem, historico=historico, estilo=estilo, perfil=perfil,
                                  memoria_geral=memoria_geral, fatos=fatos)
        if fatos:
            resposta.setdefault("aprendizado", fatos)
        if descoberta["propostas"]:
            resposta["propostas_memoria"] = descoberta["propostas"]
        expressao = resposta.get("expressao")
        if expressao in ESP32Virtual.EXPRESSOES:
            with controle_lock:
                controlador.enviar_comando(
                    {"sistema": "rosto", "acao": expressao}, sincronizar_estado=False
                )
    return jsonify(resposta)


@app.post("/api/memoria/analisar")
def analisar_memoria():
    dados = request.get_json(silent=True)
    mensagens = dados.get("mensagens") if isinstance(dados, dict) else None
    if not isinstance(mensagens, list) or len(mensagens) > 60 or any(
        not isinstance(item, str) or len(item) > 4000 for item in mensagens
    ):
        return jsonify({"erro": "Mensagens de memoria invalidas."}), 400
    fatos, propostas = {}, {}
    for mensagem in mensagens:
        descoberta = analisar(mensagem)
        fatos.update((item["chave"], item) for item in descoberta["fatos"])
        propostas.update((item["chave"], item) for item in descoberta["propostas"])
    return jsonify({"fatos": list(fatos.values()), "propostas": list(propostas.values())})


def invalidar_sessao():
    global sessao_controle_ativa, geracao_controle, sequencia_controle
    sessao_controle_ativa = None
    geracao_controle += 1
    sequencia_controle = 0


@app.route("/api/rosto", methods=["GET", "POST"])
def estado_rosto():
    with controle_lock:
        if request.method == "POST":
            dados = request.get_json(silent=True)
            if (not isinstance(dados, dict) or not dados
                or set(dados) - {"expressao", "direcao", "piscar"}
                or ("expressao" in dados and (
                    not isinstance(dados["expressao"], str)
                    or dados["expressao"] not in ESP32Virtual.EXPRESSOES
                ))
                or ("direcao" in dados and dados["direcao"] not in (
                    "esquerda", "centro", "direita", "cima", "baixo"
                ))
                or ("piscar" in dados and dados["piscar"] is not True)):
                return jsonify({"erro": "Dados faciais invalidos."}), 400
            if controlador.comunicacao.modo != "virtual":
                return jsonify({"erro": "Simulador indisponivel."}), 503
            if "expressao" in dados:
                resultado = controlador.enviar_comando(
                    {"sistema": "rosto", "acao": dados["expressao"]},
                    sincronizar_estado=False
                )
                if not resultado["sucesso"]:
                    return jsonify({"erro": resultado["mensagem"]}), 502
            if "direcao" in dados:
                rosto["direcao"] = dados["direcao"]
            if dados.get("piscar"):
                rosto["piscada_id"] += 1
        estado = controlador.esp32.consultar_estado()
        return jsonify({**rosto, "expressao": estado["expressao"], "status": estado["estado"]})

@app.route("/api/controle/parar", methods=["POST"])
def parar():
    dados = request.get_json(silent=True)

    if not isinstance(dados, dict):
        return jsonify({"erro": "Envie um JSON valido."}), 400

    if dados.get("comando") != "parar":
        return jsonify({"erro": "Comando invalido. Envie comando=parar."}), 400

    ordenado = set(dados) == {
        "comando", "sessao", "geracao", "sequencia"
    }
    legado = set(dados) == {"comando"}
    if not ordenado and not legado:
        return jsonify({"erro": "Dados de parada invalidos."}), 400

    global sessao_controle_ativa, geracao_controle, sequencia_controle

    with controle_lock:
        if ordenado:
            if not isinstance(dados["sessao"], str):
                return jsonify({"erro": "Sessao invalida."}), 400
            if type(dados["geracao"]) is not int or type(dados["sequencia"]) is not int:
                return jsonify({"erro": "Geracao ou sequencia invalida."}), 400
            if (
                dados["sessao"] != sessao_controle_ativa
                or dados["geracao"] != geracao_controle
                or dados["sequencia"] <= sequencia_controle
            ):
                return jsonify({"erro": "Comando antigo ou fora de ordem."}), 409
            sequencia_controle = dados["sequencia"]
        else:
            # Compatibilidade com clientes antigos; invalida movimentos pendentes.
            invalidar_sessao()

        try:
            resultado = controlador.enviar_comando(
                {"sistema": "motores", "acao": "parar"},
                sincronizar_estado=legado
            )
        except Exception as erro:
            print("[API] Falha ao parar no ESP32 virtual:", type(erro).__name__)
            return jsonify({"erro": "Nao foi possivel confirmar a parada."}), 502

        if not isinstance(resultado, dict) or not resultado.get("sucesso"):
            mensagem = (
                resultado.get("mensagem", "Nao foi possivel confirmar a parada.")
                if isinstance(resultado, dict)
                else "Nao foi possivel confirmar a parada."
            )
            return jsonify({"erro": mensagem}), 502

        return jsonify({
            "sucesso": True,
            "estado": resultado["estado"],
            "rodas": resultado["rodas"]
        })


@app.route("/api/controle/sessao", methods=["POST"])
def iniciar_sessao_controle():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or set(dados) != {"sessao"}:
        return jsonify({"erro": "Envie um identificador de sessao valido."}), 400

    if not isinstance(dados["sessao"], str):
        return jsonify({"erro": "Sessao invalida."}), 400
    try:
        sessao = str(uuid.UUID(dados["sessao"]))
    except (ValueError, TypeError, AttributeError):
        return jsonify({"erro": "Sessao invalida."}), 400

    if controlador.comunicacao.modo != "virtual" or not controlador.comunicacao.conectado:
        return jsonify({"erro": "Somente o ESP32 virtual esta habilitado."}), 503

    global sessao_controle_ativa, geracao_controle, sequencia_controle
    with controle_lock:
        if sessao_controle_ativa is not None or controlador.estado in ("MOVIMENTANDO", "GESTICULANDO"):
            try:
                parada = controlador.enviar_comando(
                    {"sistema": "motores", "acao": "parar"},
                    sincronizar_estado=False
                )
            except Exception as erro:
                print("[API] Falha ao preparar nova sessao:", type(erro).__name__)
                return jsonify({"erro": "Nao foi possivel parar a sessao anterior."}), 502
            if not isinstance(parada, dict) or not parada.get("sucesso"):
                return jsonify({"erro": "Nao foi possivel confirmar a parada anterior."}), 502

        geracao_controle += 1
        sessao_controle_ativa = sessao
        sequencia_controle = 0
        return jsonify({"sucesso": True, "sessao": sessao, "geracao": geracao_controle})


@app.route("/api/controle/movimento", methods=["POST"])
@app.route("/api/controle/gesto", methods=["POST"])
def movimento():
    dados = request.get_json(silent=True)
    campos = {"comando", "sessao", "geracao", "sequencia"}
    gesto = request.path.endswith("/gesto")
    campos_validos = (campos,) if gesto else (campos, campos | {"velocidade"})
    if not isinstance(dados, dict) or set(dados) not in campos_validos:
        return jsonify({"erro": "Dados de movimento invalidos."}), 400

    comando = dados["comando"]
    permitidos = ESP32Virtual.GESTOS if gesto else DIRECOES_PERMITIDAS
    if not isinstance(comando, str) or comando not in permitidos:
        return jsonify({"erro": "Direcao nao permitida."}), 400
    if (
        not isinstance(dados["sessao"], str)
        or type(dados["geracao"]) is not int
        or type(dados["sequencia"]) is not int
        or dados["sequencia"] <= 0
    ):
        return jsonify({"erro": "Sessao, geracao ou sequencia invalida."}), 400

    comando_motor = {"sistema": "gestos" if gesto else "motores", "acao": comando}
    if "velocidade" in dados:
        velocidade = dados["velocidade"]
        if type(velocidade) is not int or not 1 <= velocidade <= 100:
            return jsonify({"erro": "Velocidade deve ser um inteiro entre 1 e 100."}), 400
        comando_motor["parametros"] = {"velocidade": velocidade}

    global sequencia_controle
    with controle_lock:
        if (
            controlador.comunicacao.modo != "virtual"
            or dados["sessao"] != sessao_controle_ativa
            or dados["geracao"] != geracao_controle
        ):
            return jsonify({"erro": "Sessao inativa ou modo virtual indisponivel."}), 409
        if dados["sequencia"] <= sequencia_controle:
            return jsonify({"erro": "Comando antigo ou fora de ordem."}), 409

        sequencia_controle = dados["sequencia"]
        try:
            resultado = controlador.enviar_comando(
                comando_motor,
                sincronizar_estado=False
            )
        except Exception as erro:
            print("[API] Falha no movimento virtual:", type(erro).__name__)
            return jsonify({"erro": "Falha de comunicacao com o simulador."}), 502

        if not isinstance(resultado, dict) or not resultado.get("sucesso"):
            return jsonify({
                "erro": (resultado or {}).get(
                    "mensagem", "Movimento nao confirmado pelo simulador."
                ) if isinstance(resultado, dict) else "Movimento nao confirmado pelo simulador."
            }), 502

        resposta = {"sucesso": True, "estado": resultado["estado"]}
        if gesto:
            resposta["duracao_ms"] = round(
                len(ESP32Virtual.GESTOS[comando]) * controlador.esp32.DURACAO_POSE * 1000
            )
        return jsonify(resposta)


if __name__ == "__main__":
    print("=" * 40)
    print("BIBO - API DO CEREBRO")
    print("=" * 40)
    print("Servidor iniciado!")
    print(f"Porta: {PORTA_API}")
    print("CORS configurado para desenvolvimento local")

    app.run(
        host="127.0.0.1",
        port=PORTA_API,
        debug=False
    )


