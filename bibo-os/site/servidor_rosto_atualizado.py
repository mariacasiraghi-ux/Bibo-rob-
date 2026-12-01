from flask import Flask, jsonify, request
from flask_cors import CORS
from threading import Lock

app = Flask(__name__)
ORIGENS_PERMITIDAS = {
    "http://127.0.0.1:5500", "http://127.0.0.1:5501",
    "http://localhost:5500", "http://localhost:5501"
}

CORS(
    app,
    resources={r"^/estado$": {
        "origins": ORIGENS_PERMITIDAS,
        "methods": ["GET", "POST", "OPTIONS"],
        "allow_headers": ["Content-Type"],
        "always_send": False
    }}
)

estado_bibo = {
    "expressao": "calmo", "direcao": "centro",
    "status": "DISPONIVEL", "piscada_id": 0
}
bloqueio = Lock()

@app.get("/estado")
def consultar_estado():
    with bloqueio:
        return jsonify(estado_bibo.copy())

@app.post("/estado")
def atualizar_estado():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"erro": "JSON invalido"}), 400
    with bloqueio:
        for campo in ("expressao", "direcao", "status"):
            if campo in dados:
                estado_bibo[campo] = dados[campo]
        if dados.get("piscar") is True:
            estado_bibo["piscada_id"] += 1
        return jsonify(estado_bibo.copy())

if __name__ == "__main__":
    print("Servidor do BIBOU iniciado!")
    app.run(host="127.0.0.1", port=5000, debug=False)
