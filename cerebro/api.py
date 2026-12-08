
from contextlib import closing, nullcontext
from datetime import datetime, timezone
import json
import logging
import os
import re
import sqlite3
import sys
import threading
import time
import uuid
from pathlib import Path

from flask import Flask, Response, request, jsonify, redirect, send_from_directory
from flask_cors import CORS

# Permitir imports estáveis tanto ao iniciar api.py quanto ao importar app.
RAIZ_PROJETO = Path(__file__).resolve().parent.parent
PASTA_CEREBRO = Path(__file__).resolve().parent
for caminho in (str(PASTA_CEREBRO), str(RAIZ_PROJETO)):
    if caminho in sys.path:
        sys.path.remove(caminho)
    sys.path.insert(0, caminho)

from config import MAX_CARACTERES_PERGUNTA, PORTA_API, PROTOCOLO_BIBOU, VERSAO_BIBOU, obter_chave_gemini
from conversa import ConversaBibo, ESTILOS_CONVERSA
from comandos import ACOES, interpretar_consulta_operacional, interpretar_intencao, referencia_valida
from identidade import CAPACIDADES, LEMA, NOME, PERSONALIDADES, PERSONALIDADE_PADRAO, consulta_identidade
from raciocinio import pedido_planejamento, pedido_reflexivo, refere_ao_robo
from aprendizado import analisar, declaracao_privada, normalizar as normalizar_aprendizado, SENSIVEL
from emojis import sem_emojis_bibou
from controlador import ControladorBibo
from esp32.esp32_virtual import ESP32Virtual
from cerebro.armazenamento import ArmazenamentoBibo, CAMINHO_BANCO, COLECOES, FONTES_CONFIGURACAO, texto_valido
from cerebro.contexto_memoria import consulta_memoria, historico_do_assunto, lembrancas_relevantes, metadados_validos
from cerebro.contas_memoria import (
    COOKIE, DURACAO_SESSAO, campos_perfil, criar_conta, encerrar_sessao, iniciar_sessao,
    perfil_autenticado, resumo_token, senha_valida, usuario_valido
)
from cerebro.consultas_perfil import campos_de_memorias
from cerebro.aprendizado_conta import decidir_proposta, id_registro, registrar_memoria_manual, registrar_propostas
from cerebro.ia_offline import modelo_local
from cerebro.operacao import EVENTOS, configurar_logs, integridade, modo_operacao
from cerebro.sintese_local import diagnostico_piper, modelo_configurado, sintetizar
from cerebro.migracao_memoria import identificador, ler_memoria_python, migrar, simular_migracao, validar_categorias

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
    resources={r"^/api/(?!(?:armazenamento|conta|voz|saude|diagnostico)(?:/|$)).*": {"origins": ORIGENS_PERMITIDAS}},
    methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"]
)

# Inicializar o cerebro
bibo = ConversaBibo()
banco = ArmazenamentoBibo()
controlador = ControladorBibo()
controle_lock = controlador.esp32.estado_lock
sessao_controle_ativa = None
geracao_controle = 0
sequencia_controle = 0
ciclo_sessao = None
DIRECOES_PERMITIDAS = ESP32Virtual.MOVIMENTOS_VALIDOS
conversa_lock = threading.Lock()
credenciais_lock = threading.Lock()
tentativas_credenciais = []
sessao_cerebro = uuid.uuid4().hex
INICIADO_EM = datetime.now(timezone.utc).isoformat(timespec="seconds")


def assinatura_codigo():
    arquivos = [RAIZ_PROJETO / "config.py"]
    for pasta in ("cerebro", "esp32"):
        arquivos.extend(sorted((RAIZ_PROJETO / pasta).glob("*.py")))
    return tuple((arquivo.name, info.st_mtime_ns, info.st_size)
                 for arquivo, info in ((caminho, caminho.stat()) for caminho in arquivos))


CODIGO_INICIAL = assinatura_codigo()


def servidor_atual():
    try:
        return assinatura_codigo() == CODIGO_INICIAL
    except OSError:
        return False


@app.before_request
def impedir_uso_de_codigo_antigo():
    if (request.path.startswith("/api/") and request.path not in (
        "/api/status", "/api/saude", "/api/diagnostico", "/api/controle/parar", "/api/conta/sair"
    ) and not servidor_atual()):
        return jsonify({
            "erro": "Os arquivos do BIBOU mudaram. Reinicie a API no terminal para continuar.",
            "codigo": "servidor_desatualizado"
        }), 503
PASTA_INTERFACE = RAIZ_PROJETO / "bibo-os"
NOME_BACKUP = re.compile(r"bibou-[0-9]{8}T[0-9]{12}Z\.sqlite3")


def acesso_ao_banco_local():
    hosts = {"localhost", "127.0.0.1", f"localhost:{PORTA_API}", f"127.0.0.1:{PORTA_API}"}
    origem = request.headers.get("Origin")
    return (request.remote_addr in ("127.0.0.1", "::1")
            and request.host in hosts
            and not any(campo in request.headers for campo in ("Forwarded", "X-Forwarded-For", "X-Forwarded-Host"))
            and request.headers.get("Sec-Fetch-Site") not in ("cross-site", "same-site")
            and (origem is None or origem == request.host_url.rstrip("/")))


def banco_ficticio_habilitado():
    return (app.testing and app.config.get("BIBOU_TESTAR_MEMORIAS_PRIVADAS") is True
            and Path(banco.caminho).resolve() != CAMINHO_BANCO.resolve())


@app.after_request
def evitar_cache_do_banco(resposta):
    if request.path.startswith(("/api/armazenamento/", "/api/conta/", "/api/voz/")) or request.path in ("/api/conversar", "/api/status", "/api/diagnostico", "/api/saude"):
        resposta.headers["Cache-Control"] = "no-store"
        resposta.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    return resposta


@app.post("/api/voz/sintetizar")
def voz_sintetizada():
    if not acesso_ao_banco_local():
        return jsonify({"erro": "A síntese local exige a mesma origem do BIBOU OS."}), 403
    if request.content_length is not None and request.content_length > 8192:
        return jsonify({"erro": "Mensagem longa demais para síntese local."}), 413
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or not texto_valido(dados.get("texto"), 600):
        return jsonify({"erro": "Informe um texto de até 600 caracteres."}), 400
    estilo = dados.get("estilo", "")
    velocidade, volume = dados.get("velocidade", 1), dados.get("volume", 1)
    if (estilo not in ("", "A", "B", "C") or type(velocidade) not in (int, float)
        or not 0.5 <= velocidade <= 2 or type(volume) not in (int, float) or not 0 <= volume <= 1):
        return jsonify({"erro": "Ajustes de voz inválidos."}), 400
    modelo = modelo_configurado()
    if modelo is None:
        return jsonify({"erro": "Piper local não configurado."}), 503
    try:
        audio = sintetizar(modelo, dados["texto"], estilo, velocidade, volume)
    except (ImportError, OSError, ValueError):
        return jsonify({"erro": "O Piper não conseguiu abrir o modelo pt-BR ou suas dependências.",
                        "codigo": diagnostico_piper()}), 503
    except Exception as erro:
        print("[PIPER] Falha na síntese:", type(erro).__name__)
        return jsonify({"erro": "O motor Piper local está indisponível."}), 503
    if audio is None:
        return jsonify({"erro": "O motor Piper está ocupado."}), 503
    return Response(audio, mimetype="audio/wav")


def id_da_conta():
    return perfil_autenticado(banco, request.cookies.get(COOKIE)) if acesso_ao_banco_local() else None


def limitar_credenciais():
    agora = time.monotonic()
    with credenciais_lock:
        tentativas_credenciais[:] = [anterior for anterior in tentativas_credenciais if agora - anterior < 60]
        if len(tentativas_credenciais) >= 15:
            return False
        tentativas_credenciais.append(agora)
    return True


@app.post("/api/conta/<acao>")
def credenciais_perfil(acao):
    if not acesso_ao_banco_local():
        return jsonify({"erro": "Abra o BIBOU pelo endereço da API local."}), 403
    if acao == "sair":
        if request.get_json(silent=True) != {}:
            return jsonify({"erro": "Envie a confirmação em JSON."}), 400
        encerrar_sessao(banco, request.cookies.get(COOKIE))
        resposta = jsonify({"sessao_encerrada": True})
        resposta.delete_cookie(COOKIE, path="/api", httponly=True, samesite="Strict")
        return resposta
    if acao not in ("criar", "entrar"):
        return jsonify({"erro": "Operação desconhecida."}), 404
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or not usuario_valido(dados.get("usuario")) or not senha_valida(dados.get("senha")):
        return jsonify({"erro": "Confira o usuário e use uma senha de 12 a 128 caracteres."}), 400
    if not limitar_credenciais():
        return jsonify({"erro": "Aguarde um minuto para tentar novamente."}), 429
    if acao == "criar":
        perfil = dados.get("perfil")
        if dados.get("autorizado") is not True or not isinstance(perfil, dict):
            return jsonify({"erro": "Autorize a criação do perfil."}), 400
        try:
            criado = criar_conta(banco, dados["usuario"], dados["senha"], perfil)
        except ValueError as erro:
            return jsonify({"erro": str(erro)}), 400
        if not criado:
            return jsonify({"erro": "Não foi possível cadastrar este usuário. Use outro nome de usuário ou entre com suas credenciais."}), 409
        return jsonify({"criado": True}), 201
    token = iniciar_sessao(banco, dados["usuario"], dados["senha"], request.cookies.get(COOKIE))
    if token is None:
        return jsonify({"erro": "Usuário ou senha inválidos."}), 401
    resposta = jsonify({"autenticado": True})
    resposta.set_cookie(COOKIE, token, max_age=DURACAO_SESSAO, path="/api",
                        httponly=True, samesite="Strict", secure=request.is_secure)
    return resposta


@app.route("/api/conta/perfil", methods=["GET", "PUT"])
def conta_perfil():
    perfil_id = id_da_conta()
    if perfil_id is None:
        return jsonify({"erro": "Entre na sua conta do BIBOU."}), 401
    if request.method == "PUT":
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return jsonify({"erro": "Informe os dados do perfil."}), 400
        if dados.get("conta_esperada") != perfil_id:
            return jsonify({"erro": "A conta ativa mudou. Abra novamente a página."}), 409
        try:
            perfil = campos_perfil(dados)
        except ValueError as erro:
            return jsonify({"erro": str(erro)}), 400
        with banco.transacao(escrita=True) as conexao:
            if not conexao.execute("SELECT 1 FROM contas WHERE perfil_id = ?", (perfil_id,)).fetchone():
                return jsonify({"erro": "Entre novamente na sua conta."}), 401
            atual = banco._registro(conexao.execute("SELECT dados FROM perfis WHERE id = ?", (perfil_id,)).fetchone())["dados"]
            if "avatar" not in dados and "avatar" in atual:
                perfil["avatar"] = atual["avatar"]
            perfil["ciclo_historico"] = atual.get("ciclo_historico", "")
            if perfil["historico_autorizado"] != atual.get("historico_autorizado", False):
                perfil["ciclo_historico"] = uuid.uuid4().hex
            banco.gravar(conexao, "perfis", perfil, id_registro=perfil_id)
        return jsonify(banco.obter("perfis", perfil_id))
    return jsonify(banco.obter("perfis", perfil_id))


@app.route("/api/conta/memorias", methods=["GET", "POST"])
@app.route("/api/conta/memorias/<registro_id>", methods=["PUT"])
def conta_memorias(registro_id=None):
    perfil_id = id_da_conta()
    if perfil_id is None:
        return jsonify({"erro": "Entre na sua conta do BIBOU."}), 401
    if request.method in ("GET", "HEAD"):
        if request.args.get("conta", perfil_id) != perfil_id:
            return jsonify({"erro": "A conta ativa mudou. Abra novamente a página."}), 409
        return jsonify({"registros": banco.listar("memorias_individuais", perfil_id)})
    dados = request.get_json(silent=True)
    if (not isinstance(dados, dict) or dados.get("autorizado") is not True or not texto_valido(dados.get("texto"), 4000)
        or declaracao_privada(dados["texto"]) or not metadados_validos(dados)):
        return jsonify({"erro": "Informe e autorize uma memória válida."}), 400
    if dados.get("conta_esperada") != perfil_id:
        return jsonify({"erro": "A conta ativa mudou. Abra novamente a página."}), 409
    if registro_id:
        atual = banco.obter("memorias_individuais", registro_id)
        if atual is None or atual["perfil_id"] != perfil_id:
            return jsonify({"erro": "Memória inexistente."}), 404
    memoria = {campo: dados[campo] for campo in ("texto", "chave", "assuntos", "estado", "valido_ate") if campo in dados}
    memoria.update(origem="manual", confirmada=True)
    try:
        registro = registrar_memoria_manual(banco, perfil_id, memoria, registro_id)
    except ValueError as erro:
        return jsonify({"erro": str(erro)}), 400
    if registro is None:
        return jsonify({"erro": "Memória inexistente."}), 404
    return jsonify(registro), 200 if registro_id else 201


@app.route("/api/conta/aprendizado", methods=["GET", "POST"])
def conta_aprendizado():
    perfil_id = id_da_conta()
    if perfil_id is None:
        return jsonify({"erro": "Entre na sua conta do BIBOU."}), 401
    if request.method in ("GET", "HEAD"):
        if request.args.get("conta", perfil_id) != perfil_id:
            return jsonify({"erro": "A conta ativa mudou. Abra novamente a página."}), 409
        propostas = [registro for registro in banco.listar("eventos", perfil_id, limite=-1)
                     if registro["dados"].get("tipo") == "proposta_memoria"
                     and registro["dados"].get("estado") == "pendente"]
        return jsonify({"propostas": propostas[:50]})
    dados = request.get_json(silent=True)
    if isinstance(dados, dict) and "autorizar" in dados:
        if type(dados["autorizar"]) is not bool or dados.get("conta_esperada") != perfil_id or dados.get("autorizado") is not True:
            return jsonify({"erro": "Confirme a alteração de aprendizado."}), 400
        registro = banco.obter("perfis", perfil_id)
        campos = registro["dados"]
        campos["aprendizado_autorizado"] = dados["autorizar"]
        banco.salvar("perfis", campos, id_registro=perfil_id)
        return jsonify({"aprendizado_autorizado": dados["autorizar"]})
    if (not isinstance(dados, dict) or not texto_valido(dados.get("id"), 100)
        or type(dados.get("aceitar")) is not bool):
        return jsonify({"erro": "Selecione uma proposta válida."}), 400
    if dados.get("conta_esperada") != perfil_id:
        return jsonify({"erro": "A conta ativa mudou. Abra novamente a página."}), 409
    declaracao = dados.get("declaracao")
    if declaracao is not None and (dados["aceitar"] is not True or not texto_valido(declaracao, 350)):
        return jsonify({"erro": "Informe uma declaração válida para editar a proposta."}), 400
    try:
        estado = decidir_proposta(banco, perfil_id, dados["id"], dados["aceitar"], declaracao)
    except ValueError as erro:
        return jsonify({"erro": str(erro)}), 400
    return jsonify({"estado": estado}) if estado else (jsonify({"erro": "Proposta inexistente."}), 404)


@app.get("/api/conta/historico")
def conta_historico():
    perfil_id = id_da_conta()
    if perfil_id is None:
        return jsonify({"erro": "Entre na sua conta do BIBOU."}), 401
    if request.args.get("conta", perfil_id) != perfil_id:
        return jsonify({"erro": "A conta ativa mudou. Abra novamente a página."}), 409
    perfil = banco.obter("perfis", perfil_id)
    registros = banco.listar("historicos", perfil_id, 60) if perfil["dados"].get("historico_autorizado") else []
    return jsonify({"registros": list(reversed(registros))})


@app.route("/api/conta/arquivo", methods=["GET", "POST", "DELETE"])
def conta_arquivo():
    perfil_id = id_da_conta()
    if perfil_id is None:
        return jsonify({"erro": "Entre na sua conta do BIBOU."}), 401
    if request.method == "GET":
        if request.args.get("conta", perfil_id) != perfil_id:
            return jsonify({"erro": "A conta ativa mudou."}), 409
        try:
            registros = banco.buscar_conta(perfil_id, request.args.get("q", "")[:120],
                                           request.args.get("categoria", "todas"), 200)
        except ValueError as erro:
            return jsonify({"erro": str(erro)}), 400
        return jsonify({"registros": registros, "total": len(registros)})
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or dados.get("conta_esperada") != perfil_id or dados.get("autorizado") is not True:
        return jsonify({"erro": "Confirme a operação para sua própria conta."}), 400
    if request.method == "DELETE":
        if dados.get("acao") == "apagar_tudo":
            conta = request.get_json(silent=True)
            usuario = None
            with banco.transacao() as conexao:
                usuario = conexao.execute("SELECT usuario, senha_hash FROM contas WHERE perfil_id = ?", (perfil_id,)).fetchone()
            from werkzeug.security import check_password_hash
            if (conta.get("confirmacao") != "APAGAR MINHA CONTA" or not usuario
                or not senha_valida(conta.get("senha")) or not check_password_hash(usuario["senha_hash"], conta["senha"])):
                return jsonify({"erro": "Confirme a exclusão da conta com sua senha."}), 400
            with banco.transacao(escrita=True) as conexao:
                for colecao in COLECOES:
                    conexao.execute(f"DELETE FROM {colecao} WHERE perfil_id = ?", (perfil_id,))
                conexao.execute("DELETE FROM sessoes_perfil WHERE perfil_id = ?", (perfil_id,))
                conexao.execute("DELETE FROM contas WHERE perfil_id = ?", (perfil_id,))
                conexao.execute("DELETE FROM perfis WHERE id = ?", (perfil_id,))
            resposta = jsonify({"apagada": True})
            resposta.delete_cookie(COOKIE, path="/api", httponly=True, samesite="Strict")
            return resposta
        if dados.get("acao") in ("apagar_memorias", "apagar_historico"):
            acao = dados["acao"]
            confirmacao = "APAGAR MEMÓRIAS" if acao == "apagar_memorias" else "APAGAR HISTÓRICO"
            if dados.get("confirmacao") != confirmacao:
                return jsonify({"erro": "Confirme a exclusão permanente."}), 400
            banco.excluir_conjunto(perfil_id, memorias=acao == "apagar_memorias")
            return jsonify({"apagado": True})
        colecao, registro_id = dados.get("colecao"), dados.get("id")
        if isinstance(colecao, str) and COLECOES.get(colecao) == "global":
            return jsonify({"erro": "Edite ou encerre a conta pela página Pessoas."}), 400
        if not isinstance(registro_id, str) or not isinstance(colecao, str) or colecao not in COLECOES:
            return jsonify({"erro": "Registro inválido."}), 400
        return jsonify({"excluido": banco.excluir(colecao, registro_id, perfil_id)})
    acao = dados.get("acao")
    if acao == "exportar":
        resultado = {"perfil": banco.obter("perfis", perfil_id)}
        for colecao in ("memorias_individuais", "aprendizados", "eventos", "historicos", "preferencias"):
            resultado[colecao] = banco.listar(colecao, perfil_id, limite=-1)
        return jsonify(resultado)
    if acao in ("backup", "restaurar"):
        return conta_backups()
    if acao == "revogar":
        if dados.get("permissao") not in ("historico", "aprendizado"):
            return jsonify({"erro": "Permissão inválida."}), 400
        registro = banco.obter("perfis", perfil_id)
        campos = registro["dados"]
        chave = "historico_autorizado" if dados["permissao"] == "historico" else "aprendizado_autorizado"
        campos[chave] = False
        if chave == "historico_autorizado":
            campos["ciclo_historico"] = uuid.uuid4().hex
        banco.salvar("perfis", campos, id_registro=perfil_id)
        return jsonify({"revogado": True})
    return jsonify({"erro": "Operação desconhecida."}), 400


@app.route("/api/conta/backups", methods=["GET", "POST", "PUT"])
def conta_backups():
    perfil_id = id_da_conta()
    if perfil_id is None:
        return jsonify({"erro": "Entre na sua conta do BIBOU."}), 401
    pasta = Path(banco.caminho).resolve().parent / "backups"
    if request.method == "GET":
        itens = []
        for arquivo in sorted(pasta.glob("bibou-*.sqlite3"), reverse=True):
            if arquivo.resolve().parent != pasta or not NOME_BACKUP.fullmatch(arquivo.name):
                continue
            try:
                with closing(sqlite3.connect(arquivo.as_uri() + "?mode=ro", uri=True)) as conexao:
                    if conexao.execute("SELECT 1 FROM perfis WHERE id = ?", (perfil_id,)).fetchone():
                        integridade = conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                        itens.append({"nome": arquivo.name, "integridade": integridade, "propria_conta": True})
            except sqlite3.Error:
                continue
        return jsonify({"backups": itens})
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or dados.get("conta_esperada") != perfil_id or dados.get("autorizado") is not True:
        return jsonify({"erro": "Confirme esta operação na sua conta."}), 400
    if request.method == "POST" and dados.get("acao") != "restaurar":
        return jsonify({"backup": banco.backup(pasta, perfil_id)}), 201
    nome = dados.get("backup")
    if dados.get("confirmacao") != "RESTAURAR" or not isinstance(nome, str) or not NOME_BACKUP.fullmatch(nome):
        return jsonify({"erro": "Confirme a restauração de um backup local."}), 400
    origem = (pasta / nome).resolve()
    if origem.parent != pasta or not origem.is_file():
        return jsonify({"erro": "Backup não encontrado."}), 404
    try:
        banco.restaurar_perfil(origem, perfil_id)
    except ValueError as erro:
        return jsonify({"erro": str(erro)}), 400
    return jsonify({"restaurado": True})


@app.route("/api/conta/eventos", methods=["GET", "POST"])
def conta_eventos():
    perfil_id = id_da_conta()
    if perfil_id is None:
        return jsonify({"erro": "Entre na sua conta do BIBOU."}), 401
    if request.method == "GET":
        query = request.args.get("q", "")[:120]
        return jsonify({"registros": banco.buscar_conta(perfil_id, query, "eventos", 100)})
    dados = request.get_json(silent=True)
    if (not isinstance(dados, dict) or dados.get("conta_esperada") != perfil_id
        or dados.get("autorizado") is not True or dados.get("confirmada") is not True
        or not texto_valido(dados.get("titulo"), 160) or not texto_valido(dados.get("descricao"), 2000)
        or dados.get("categoria") not in ("passado", "plano", "hipotese")):
        return jsonify({"erro": "Confirme título, descrição e categoria do acontecimento."}), 400
    if declaracao_privada(dados["descricao"]):
        return jsonify({"erro": "Este conteúdo não pode ser salvo como memória."}), 400
    evento = {"tipo": "evento_pessoal", "titulo": dados["titulo"], "descricao": dados["descricao"],
              "categoria": dados["categoria"], "origem": "conta_autenticada", "confirmada": True}
    registro = banco.salvar("eventos", evento, perfil_id)
    return jsonify(registro), 201


CHAVES_CONFIGURACAO = {"nome", "modo", "sons", "notificacoes", "animacoes", "intensidade"}


@app.route("/api/armazenamento/configuracao", methods=["GET", "PUT"])
def configuracao_persistente():
    if not acesso_ao_banco_local():
        return jsonify({"erro": "Use a API local do BIBOU."}), 403
    fonte = "bibou_os_configuracoes_v1"
    if request.method in ("GET", "HEAD"):
        if not Path(banco.caminho).is_file():
            return jsonify({"configuracao": {}})
        registros = banco.listar("preferencias", limite=-1, publicos=True)
        return jsonify({"configuracao": {item["dados"]["chave"]: item["dados"]["valor"] for item in reversed(registros)
                                         if item["dados"].get("fonte") == fonte
                                         and item["dados"]["chave"] in CHAVES_CONFIGURACAO}})
    if id_da_conta() is None:
        return jsonify({"erro": "Entre em uma conta local para gravar a configuração central."}), 401
    dados = request.get_json(silent=True)
    if (not isinstance(dados, dict) or dados.keys() != CHAVES_CONFIGURACAO
        or not texto_valido(dados["nome"], 60) or dados["modo"] not in ("wifi", "bluetooth", "automatico")
        or any(type(dados[chave]) is not bool for chave in ("sons", "notificacoes", "animacoes"))
        or type(dados["intensidade"]) is not int or not 0 <= dados["intensidade"] <= 100):
        return jsonify({"erro": "Confira os valores da configuração."}), 400
    with banco.transacao(escrita=True) as conexao:
        for chave, valor in dados.items():
            banco.gravar(conexao, "preferencias", {"chave": chave, "valor": valor, "fonte": fonte,
                                                  "origem": "configuracao_manual", "confirmada": True},
                         id_registro=identificador(fonte, chave))
    return jsonify({"configuracao": dados})


@app.post("/api/conta/importar")
def importar_conta():
    perfil_id = id_da_conta()
    if perfil_id is None:
        return jsonify({"erro": "Entre na sua conta do BIBOU."}), 401
    request.max_content_length = 1024 * 1024
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or dados.get("autorizado") is not True:
        return jsonify({"erro": "Confirme a cópia para sua conta."}), 400
    if dados.get("conta_esperada") != perfil_id:
        return jsonify({"erro": "A conta ativa mudou. Abra novamente a página."}), 409
    fontes = dados.get("categorias")
    if not isinstance(fontes, dict) or not fontes or fontes.keys() - {"cadastro", "memorias", "historico"}:
        return jsonify({"erro": "Selecione as categorias que deseja copiar."}), 400
    try:
        inseridos = dict.fromkeys(fontes, 0)
        with banco.transacao(escrita=True) as conexao:
            for categoria, itens in fontes.items():
                if categoria == "cadastro":
                    campos = {"apelido", "cor", "preferencias", "avatar", "estilo"}
                    if not isinstance(itens, dict) or itens.keys() - campos:
                        raise ValueError()
                    linha = conexao.execute("SELECT dados FROM perfis WHERE id = ?", (perfil_id,)).fetchone()
                    anteriores = json.loads(linha["dados"])
                    perfil = campos_perfil({**anteriores, **itens})
                    if any(perfil.get(chave) != anteriores.get(chave) for chave in itens):
                        banco.gravar(conexao, "perfis", perfil, id_registro=perfil_id)
                        inseridos[categoria] = 1
                    continue
                if not isinstance(itens, list) or len(itens) > 1000:
                    raise ValueError()
                colecao = "historicos" if categoria == "historico" else "memorias_individuais"
                for posicao, item in enumerate(itens):
                    if not isinstance(item, dict) or not texto_valido(item.get("texto"), 4000):
                        raise ValueError()
                    if declaracao_privada(item["texto"]):
                        continue
                    registro = {"texto": item["texto"], "origem_registro": "copia_autorizada"}
                    if categoria == "historico":
                        registro["role"] = {"user": "user", "bot": "model"}.get(item.get("autor"))
                        registro["hora_original"] = item.get("hora") if isinstance(item.get("hora"), str) else None
                        chave = id_registro("importado", perfil_id, categoria, posicao, registro)
                    else:
                        registro["confirmada"] = True
                        chave = id_registro("importado", perfil_id, categoria, item["texto"])
                    _, novo = banco.gravar(conexao, colecao, registro, perfil_id, chave, somente_novo=True)
                    inseridos[categoria] += int(novo)
    except (ValueError, TypeError):
        return jsonify({"erro": "A cópia foi cancelada porque havia registros inválidos."}), 400
    return jsonify({"inseridos": inseridos})


@app.errorhandler(sqlite3.Error)
def erro_banco(erro):
    if isinstance(erro, sqlite3.IntegrityError):
        return jsonify({"erro": "Verifique o perfil associado ao registro."}), 400
    return jsonify({"erro": "Banco local indisponível."}), 503


@app.route("/api/armazenamento/<colecao>", methods=["GET", "POST"])
@app.route("/api/armazenamento/<colecao>/<id_registro>", methods=["GET", "PUT", "DELETE"])
def armazenamento(colecao, id_registro=None):
    if not acesso_ao_banco_local():
        return jsonify({"erro": "O banco só aceita acesso local."}), 403
    if colecao not in COLECOES:
        return jsonify({"erro": "Coleção desconhecida."}), 404
    publicos = not banco_ficticio_habilitado()
    if publicos and colecao not in ("memorias_gerais", "preferencias"):
        return jsonify({"erro": "Esta coleção exige autenticação individual."}), 403
    try:
        if request.method == "DELETE":
            perfil_id = id_da_conta()
            if perfil_id is None or colecao != "memorias_gerais":
                return jsonify({"erro": "Entre em uma conta para excluir esta memória."}), 401
            removido = banco.excluir(colecao, id_registro, perfil_id)
            return jsonify({"excluido": removido})
        if request.method in ("GET", "HEAD"):
            if id_registro is not None:
                registro = banco.obter(colecao, id_registro, publicos=publicos)
                return jsonify(registro) if registro else (jsonify({"erro": "Registro inexistente."}), 404)
            perfil_id = request.args.get("perfil_id")
            if COLECOES[colecao] == "individual" and not perfil_id:
                raise ValueError("Informe o perfil para listar memórias individuais.")
            limite = int(request.args.get("limite", 100))
            cursor = request.args.get("antes_de")
            if not 1 <= limite <= 500 or (cursor is not None and int(cursor) < 1):
                raise ValueError("Paginação inválida.")
            registros = banco.listar(colecao, perfil_id, limite + 1, int(cursor) if cursor else None, publicos=publicos)
            return jsonify({"registros": registros[:limite],
                            "antes_de": registros[limite - 1]["ordem"] if len(registros) > limite else None})

        dados = request.get_json(silent=True)
        if not isinstance(dados, dict) or dados.keys() - {"dados", "perfil_id"}:
            raise ValueError("Envie os dados do registro em JSON.")
        if publicos:
            campos = dados.get("dados")
            if (colecao != "memorias_gerais" or not isinstance(campos, dict)
                or campos.get("contexto_publico") is not True
                or campos.keys() - {"texto", "contexto_publico", "chave", "assuntos", "estado", "valido_ate"}
                or not texto_valido(campos.get("texto"), 4000)
                or SENSIVEL.search(normalizar_aprendizado(campos["texto"]))):
                return jsonify({"erro": "Autorize apenas uma memória geral sem dados privados."}), 403
            if not metadados_validos(campos):
                return jsonify({"erro": "Chave, assuntos, estado ou validade inválidos."}), 400
            if id_registro is not None and not banco.obter(colecao, id_registro, publicos=True):
                return jsonify({"erro": "Registre uma nova memória geral para autorizar o uso em conversa."}), 404
        registro = banco.salvar(colecao, dados.get("dados"), dados.get("perfil_id"), id_registro)
        return jsonify(registro), 201 if request.method == "POST" else 200
    except (ValueError, RecursionError):
        return jsonify({"erro": "Registro, escopo ou parâmetros inválidos."}), 400


@app.post("/api/armazenamento/migrar")
def migrar_armazenamento():
    if not acesso_ao_banco_local():
        return jsonify({"erro": "O banco só aceita acesso local."}), 403
    if request.content_length is not None and request.content_length > 8 * 1024 * 1024:
        return jsonify({"erro": "A cópia excede 8 MiB."}), 413
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or dados.get("autorizado") is not True:
        return jsonify({"erro": "Confirme a cópia antes de migrar os dados."}), 400
    incluir_python = dados.get("incluir_python", False)
    if type(incluir_python) is not bool:
        return jsonify({"erro": "Seleção de origem inválida."}), 400
    try:
        categorias = dados.get("categorias")
        if "categorias" in dados:
            selecao = validar_categorias(categorias)
            incluir_python = "memoria_python" in selecao
        if not banco_ficticio_habilitado():
            fontes = dados.get("navegador", {})
            if (categorias != ["preferencias_navegador"] or incluir_python
                or not isinstance(fontes, dict) or not fontes.keys() <= set(FONTES_CONFIGURACAO)):
                return jsonify({"erro": "A cópia de dados pessoais está bloqueada nesta etapa."}), 403
        resultado = migrar(banco, dados.get("navegador", {}), autorizado=True,
                           arquivo_python=PASTA_CEREBRO / "dados_memoria.json" if incluir_python else None,
                           categorias=categorias)
    except (ValueError, OSError, TypeError, RecursionError):
        return jsonify({"erro": "Não foi possível copiar as fontes. Revise o formato dos dados originais."}), 400
    return jsonify(resultado)


@app.get("/api/armazenamento/previa-migracao")
def previa_migracao():
    if not acesso_ao_banco_local():
        return jsonify({"erro": "A prévia só aceita acesso local."}), 403
    try:
        total = len(ler_memoria_python(PASTA_CEREBRO / "dados_memoria.json"))
    except (ValueError, OSError, RecursionError):
        return jsonify({"erro": "Não foi possível contar os registros do JSON do cérebro."}), 400
    return jsonify({"memoria_python": total, **({} if banco_ficticio_habilitado()
                    else {"categorias_permitidas": ["preferencias_navegador"]})})


@app.post("/api/armazenamento/testar-migracao")
def testar_migracao():
    if not acesso_ao_banco_local():
        return jsonify({"erro": "Abra a página pelo endereço da API local para executar o teste."}), 403
    if not request.is_json or request.get_json(silent=True) != {}:
        return jsonify({"erro": "O teste só usa os dados fictícios incluídos no programa."}), 400
    return jsonify(simular_migracao(PASTA_CEREBRO))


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


@app.get("/api/saude")
def saude():
    if not acesso_ao_banco_local():
        return jsonify({"erro": "Diagnóstico local."}), 403
    ativo = controlador.esp32.watchdog_ativo and controlador.comunicacao.modo == "virtual"
    atual = servidor_atual()
    return jsonify({"saudavel": ativo and atual, "pid": os.getpid()}), 200 if ativo and atual else 503


@app.get("/api/diagnostico")
def diagnostico():
    if not acesso_ao_banco_local():
        return jsonify({"erro": "Diagnóstico local."}), 403
    modo = modo_operacao()
    completo = request.args.get("integridade") == "completa"
    if completo and modo != "desenvolvedor":
        return jsonify({"erro": "Verificação completa disponível em modo desenvolvedor."}), 403
    ia = bibo.inteligencia.ia_gemini
    pasta_backups = Path(banco.caminho).parent / "backups"
    dados = {
        "versao": VERSAO_BIBOU, "iniciado_em": INICIADO_EM, "instancia": sessao_cerebro,
        "codigo_atual": servidor_atual(), "modo": modo,
        "simulador": controlador.comunicacao.verificar_conexao(),
        "watchdog": controlador.esp32.watchdog_ativo,
        "sqlite": integridade(banco.caminho, completa=completo),
        "backups_locais": sum(1 for _ in pasta_backups.glob("bibou-*.sqlite3")),
        "ollama_configurado": bool(modelo_local()), "piper_configurado": modelo_configurado() is not None,
        "piper_estado": diagnostico_piper(),
        "gemini": ia.estado(bool(obter_chave_gemini())) if ia else {"estado": "local"}
    }
    if modo == "desenvolvedor":
        dados["pid"] = os.getpid()
        pasta = Path(banco.caminho).parent / ".privado"
        dados["logs_ativos"] = any(isinstance(handler, logging.FileHandler) for handler in EVENTOS.handlers)
        registros = {}
        for nome in ("api", "supervisor"):
            try:
                with (pasta / f"{nome}.log").open("rb") as arquivo:
                    arquivo.seek(max(0, arquivo.seek(0, 2) - 4096))
                    registros[nome] = arquivo.read(4096).decode("utf-8", errors="replace").splitlines()[-15:]
            except OSError:
                registros[nome] = []
        dados["registros"] = registros
    return jsonify(dados)


@app.after_request
def registrar_falha_operacional(resposta):
    if resposta.status_code >= 500 and request.url_rule and request.path != "/api/saude":
        EVENTOS.warning("resposta_http rota=%s codigo=%d", request.url_rule.rule, resposta.status_code)
    return resposta


@app.route("/api/status", methods=["GET"])
def status():
    with controle_lock:
        estado = controlador.esp32.consultar_estado()
        gerenciador = controlador.seguranca.gerenciador
        leituras = estado["leituras"]
        ia = bibo.inteligencia.ia_gemini
        return jsonify({
            "online": True,
            "nome": NOME,
            "lema": LEMA,
            "sistema": "Cerebro Python",
            "instancia": sessao_cerebro,
            "versao": VERSAO_BIBOU,
            "protocolo": PROTOCOLO_BIBOU,
            "iniciado_em": INICIADO_EM,
            "codigo_atual": servidor_atual(),
            "gemini": ia.estado(bool(obter_chave_gemini())) if ia else {
                "configurado": False, "modelo": None, "estado": "local", "espera_segundos": 0
            },
            **controlador.comunicacao.verificar_conexao(),
            **estado,
            "analise": gerenciador.analisador.analisar(leituras)
        })


@app.post("/api/energia")
def energia():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or dados.get("comando") not in ("retornar_base", "sair_base"):
        return jsonify({"erro": "Comando de energia invalido."}), 400
    with controle_lock:
        resultado = controlador.enviar_comando(
            {"sistema": "energia", "acao": dados["comando"]}
        )
        if not resultado["sucesso"]:
            return jsonify({"erro": resultado["mensagem"]}), 502 if resultado.get("falha") else 409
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
            parada = controlador.enviar_comando({"sistema": "motores", "acao": "parar"})
            invalidar_sessao()
            if not parada["sucesso"]:
                return jsonify({"erro": parada["mensagem"]}), 502
        if "motor" in dados:
            if sessao_controle_ativa is not None and controlador.estado in ("MOVIMENTANDO", "GESTICULANDO"):
                return jsonify({"erro": "Solte o controle ativo antes de testar os motores."}), 409
            velocidade = dados["motor"]
            resultado = controlador.enviar_comando({
                "sistema": "motores",
                "acao": "frente" if velocidade else "parar",
                "parametros": {"velocidade": velocidade}
            })
            if not resultado["sucesso"]:
                return jsonify({"erro": resultado["mensagem"]}), 502 if resultado.get("falha") else 409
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

    if len(mensagem) > MAX_CARACTERES_PERGUNTA:
        return jsonify({
            "erro": "Mensagem muito longa."
        }), 400

    if declaracao_privada(mensagem):
        return jsonify({
            "texto": "Essa mensagem parece conter dados privados. Envie uma versão sem esses dados.",
            "expressao": "calmo", "origem": "privacidade"
        })

    perfil_real = None
    token = None
    conversa = sessao_cerebro
    usar_conta = dados.get("usar_perfil_autenticado", False)
    if type(usar_conta) is not bool:
        return jsonify({"erro": "Seleção de conta inválida."}), 400
    if usar_conta:
        perfil_real = id_da_conta()
        if perfil_real is None:
            return jsonify({"erro": "Entre na sua conta para acessar a memória."}), 401
        if {"perfil", "perfil_id", "aprendizado"}.intersection(dados):
            return jsonify({"erro": "O perfil da conta é definido pela autenticação."}), 400
        if dados.get("conta_esperada") != perfil_real:
            return jsonify({"erro": "A conta ativa mudou. Abra novamente a conversa da conta."}), 409

        token = resumo_token(request.cookies.get(COOKIE))
        identificador = dados.get("conversa", "")
        if not isinstance(identificador, str) or not re.fullmatch(r"[a-f0-9]{0,32}", identificador):
            return jsonify({"erro": "Identificador de conversa inválido."}), 400
        conversa = f"{sessao_cerebro}:{token}:{identificador}"

    if perfil_real is not None:
        perfil_inicial = banco.obter("perfis", perfil_real)
        if perfil_inicial is None:
            return jsonify({"erro": "Entre novamente na sua conta."}), 401
        ciclo_historico = perfil_inicial["dados"].get("ciclo_historico", "")
        conversa = f"{conversa}:{ciclo_historico}"

    def responder_turno(resposta):
        if perfil_real is not None:
            try:
                banco.registrar_conversa(perfil_real, mensagem, resposta, sessao=conversa,
                                         exigir_autorizacao=True, token_hash=token, ciclo_historico=ciclo_historico)
            except sqlite3.Error:
                resposta["aviso_historico"] = "O cérebro respondeu, mas o histórico não pôde ser salvo no SQLite."
            if id_da_conta() != perfil_real:
                return jsonify({"erro": "A sessão da conversa foi encerrada."}), 409
        if resposta.get("origem") == "contingencia":
            motivo = resposta.get("motivo_ia")
            if isinstance(motivo, str) and re.fullmatch(r"[a-z_]{1,40}", motivo):
                EVENTOS.info("contingencia motivo=%s", motivo)
        return jsonify(resposta)
    perfil_central = perfil_real
    if "perfil_id" in dados:
        if not acesso_ao_banco_local():
            return jsonify({"erro": "O banco só aceita acesso local."}), 403
        if not banco_ficticio_habilitado():
            return jsonify({"erro": "Memórias por perfil exigem autenticação individual."}), 403
        perfil_central = dados["perfil_id"]
        contexto_manual = {"perfil", "historico", "memoria_geral", "aprendizado", "referencia_comando"}
        if not texto_valido(perfil_central, 100) or contexto_manual.intersection(dados):
            return jsonify({"erro": "Informe somente o identificador para selecionar o contexto armazenado."}), 400

    texto_comando = sem_emojis_bibou(mensagem)
    consulta_operacional = interpretar_consulta_operacional(texto_comando)
    reflexivo = not consulta_operacional and pedido_reflexivo(texto_comando)
    identidade = consulta_identidade(texto_comando)
    if consulta_operacional or identidade == "capacidades":
        tipo, acoes = consulta_operacional or identidade, []
    elif reflexivo or identidade:
        tipo, acoes = "conversa", []
    else:
        tipo, acoes = interpretar_intencao(texto_comando, dados.get("referencia_comando"))
    if (tipo, acoes) == ("executar", ["parar"]):
        return responder_turno(executar_acoes(["parar"], "local"))
    if dados.get("somente_parada") is True:
        return jsonify({
            "erro": "Há uma resposta em andamento. Para interromper o movimento, envie Pare.",
            "codigo": "aguardando_parada"
        }), 409

    historico = dados.get("historico")
    perfil = dados.get("perfil")
    contexto_local = dados.get("contexto_local", False)
    if type(contexto_local) is not bool:
        return jsonify({"erro": "Modo de contexto inválido."}), 400
    rosto_no_cliente = dados.get("rosto_no_cliente", False)
    if type(rosto_no_cliente) is not bool:
        return jsonify({"erro": "Preferência de expressão inválida."}), 400
    consultar_sqlite = contexto_local or perfil_central is not None
    teste_contexto_online = app.testing and app.config.get("BIBOU_TESTAR_CONTEXTO_ONLINE") is True
    contexto_local = (not teste_contexto_online or contexto_local or perfil_central is not None
                      or "Origin" in request.headers or "Sec-Fetch-Site" in request.headers)
    navegador_offline = dados.get("navegador_offline", False)
    if type(navegador_offline) is not bool:
        return jsonify({"erro": "Estado do navegador invalido."}), 400
    if perfil_real is not None and SENSIVEL.search(normalizar_aprendizado(mensagem)):
        navegador_offline = True
    compartilhar_preferencias = dados.get("compartilhar_preferencias_gemini", False)
    if type(compartilhar_preferencias) is not bool:
        return jsonify({"erro": "Consentimento de preferências inválido."}), 400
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
    origem_entrada = dados.get("origem_entrada", "texto")
    if origem_entrada not in ("texto", "microfone"):
        return jsonify({"erro": "Origem de entrada invalida."}), 400
    personalidade = dados.get("personalidade", PERSONALIDADE_PADRAO)
    if not isinstance(personalidade, str) or personalidade not in PERSONALIDADES:
        return jsonify({"erro": "Personalidade invalida."}), 400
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

    origem_interpretacao = "local"
    geracao_consulta = None
    if tipo == "complexo" and not navegador_offline:
        ia = bibo.inteligencia.ia_gemini
        if ia and os.getenv("BIBOU_GEMINI_COMANDOS", "").strip() == "1":
            with controle_lock:
                geracao_consulta = geracao_controle, controlador.esp32.ciclo_movimento
            catalogo = [acao for acao, comando in ACOES.items()
                        if comando["sistema"] in ("gestos", "rosto")]
            proposta = ia.interpretar_acoes(texto_comando, catalogo)
            if referencia_valida(proposta) and all(acao in catalogo for acao in proposta):
                tipo, acoes, origem_interpretacao = "executar", proposta, "gemini"
    if tipo == "executar":
        return responder_turno(executar_acoes(acoes, origem_interpretacao, geracao_consulta))
    if tipo != "conversa":
        return responder_turno(responder_intencao_local(tipo))

    # Filtrar apenas o contexto enviado, sem alterar as lembrancas salvas.
    memoria_geral = [item for item in memoria_geral if not declaracao_privada(item)]
    if perfil is not None:
        perfil = {campo: valor for campo, valor in perfil.items()
                  if campo != "memorias" and not declaracao_privada(valor)}
        if "memorias" in dados["perfil"]:
            perfil["memorias"] = [item for item in dados["perfil"]["memorias"]
                                  if not declaracao_privada(item)]

    with conversa_lock if perfil_central is not None else nullcontext():
        memorias_locais = (perfil or {}).get("memorias", [])
        lembrancas = []
        if consultar_sqlite and acesso_ao_banco_local() and Path(banco.caminho).is_file():
            try:
                publicas = banco.listar("memorias_gerais", publicos=True, limite=-1)
            except sqlite3.Error:
                publicas = []
            lembrancas = lembrancas_relevantes(mensagem, [
                item for item in publicas if not declaracao_privada(item["dados"]["texto"])
            ])
        if perfil_central is not None:
            registro = banco.obter("perfis", perfil_central)
            if registro is None:
                return jsonify({"erro": "Perfil inexistente no banco local."}), 404
            campos = registro["dados"]
            perfil = {campo: campos[campo] for campo in ("nome", "apelido", "cor", "preferencias")
                      if texto_valido(campos.get(campo), 350 if campo == "preferencias" else 60)
                      and not declaracao_privada(campos[campo])}
            individuais = (banco.listar("memorias_individuais", perfil_central, limite=-1)
                           + banco.listar("aprendizados", perfil_central, limite=-1))
            memorias_locais = [item["dados"]["texto"] for item in individuais
                               if item["dados"].get("estado", "ativo") == "ativo"
                               and item["dados"].get("chave", "").startswith("gosto:")
                               and not declaracao_privada(item["dados"]["texto"])]
            if perfil_real is not None:
                chaves_perfil = {"favorito:cor": "cor", "favorito:animal": "animal", "pessoal:apelido": "apelido",
                                 "favorito:comida": "comida", "projeto:nome": "projeto",
                                 "pet:nome": "pet", "pessoal:hobby": "hobby"}
                for item in sorted(individuais, key=lambda registro: registro["atualizado_em"], reverse=True):
                    fato = item["dados"]
                    campo = chaves_perfil.get(fato.get("chave"))
                    valor = fato.get("valor")
                    if (campo and fato.get("origem") == "aprendizado_confirmado"
                        and fato.get("estado", "ativo") == "ativo" and texto_valido(valor, 100)
                        and not declaracao_privada(valor)):
                        perfil.setdefault(campo, valor)
            lembrancas = lembrancas_relevantes(mensagem, [
                item for item in individuais if not declaracao_privada(item["dados"]["texto"])
            ]) or lembrancas
            if perfil_real is None:
                historico = [registro["dados"] for registro in reversed(banco.listar("historicos", perfil_central, 12))
                             if registro["dados"].get("sessao") == sessao_cerebro
                             and not declaracao_privada(registro["dados"]["texto"])]
            else:
                aprender = campos.get("aprendizado_autorizado") is True
                if (campos.get("historico_autorizado") is True
                    and campos.get("ciclo_historico", "") == ciclo_historico):
                    historico = [
                        {"role": item["dados"]["role"],
                         "texto": item["dados"]["texto"], "origem": item["dados"].get("origem")}
                        for item in reversed(
                            banco.listar("historicos", perfil_central, 12, sessao=conversa)
                        )
                        if item["dados"].get("role") in ("user", "model")
                        and isinstance(item["dados"].get("texto"), str)
                        and not declaracao_privada(item["dados"]["texto"])
                    ] or historico
            preferencias = {item["dados"]["chave"]: item["dados"]["valor"]
                            for item in reversed(banco.listar("preferencias", perfil_central))}
            estilo_salvo = preferencias.get("estilo", campos.get("estilo"))
            personalidade_salva = preferencias.get("personalidade")
            if "estilo" not in dados and isinstance(estilo_salvo, str) and estilo_salvo in ESTILOS_CONVERSA:
                estilo = estilo_salvo
            if ("personalidade" not in dados and isinstance(personalidade_salva, str)
                and personalidade_salva in PERSONALIDADES):
                personalidade = personalidade_salva
        if perfil is not None:
            for campo, valor in campos_de_memorias(memorias_locais).items():
                perfil.setdefault(campo, valor)
            if memorias_locais:
                perfil["memorias"] = memorias_locais
            if perfil_central is None:
                lembrancas = lembrancas_relevantes(mensagem, [
                    {"dados": {"texto": item, "origem": "aprendizado_confirmado"}, "atualizado_em": 0} for item in memorias_locais
                ]) or lembrancas
        preferencias_online = {}
        preferencia = (perfil or {}).get("preferencias")
        if compartilhar_preferencias and preferencia and not SENSIVEL.search(normalizar_aprendizado(preferencia)):
            preferencias_online["preferencias"] = preferencia
        descoberta = analisar(mensagem)
        fatos = descoberta["fatos"] if aprender else []
        if perfil_real is not None:
            registrar_propostas(banco, perfil_real, fatos, token)
        fatos_locais = fatos if perfil_real is None else []
        declaracao_perfil_local = (contexto_local and perfil_central is None and perfil is not None
                                  and "aprendizado" in dados and descoberta["fatos"])
        if declaracao_perfil_local:
            texto = ("Entendi! Use “Salvar memória” para guardar essa informação neste perfil."
                     if aprender else "Entendi! O aprendizado está desativado neste perfil. "
                     "Você pode ativá-lo em Pessoas para receber sugestões de memória.")
            resposta = {"texto": texto, "origem": "memoria_local", "expressao": "feliz"}
        else:
            observacao = (estado_para_raciocinio()
                          if refere_ao_robo(texto_comando) or pedido_planejamento(texto_comando) else None)
            historico = historico or []
            resposta = bibo.responder(
                mensagem, historico=historico, estilo=estilo, perfil=perfil,
                memoria_geral=memoria_geral, fatos=fatos_locais if not contexto_local else [], estado=observacao,
                tom_personalidade=personalidade, origem_entrada=origem_entrada,
                navegador_offline=navegador_offline or bool((perfil_real or contexto_local) and descoberta["fatos"]),
                preferencias_online=preferencias_online, contexto_local=contexto_local,
                contexto_assunto=historico_do_assunto(mensagem, historico) if contexto_local else None,
                lembrancas=lembrancas, consulta_lembrancas=consulta_memoria(mensagem),
            )
        if fatos and resposta.get("origem") in ("contingencia", "ia_offline"):
            destino = "Pessoas" if perfil_real else "Conversar"
            resposta.update(texto=f"Entendi! Você pode revisar a sugestão de memória em {destino}.",
                            origem="memoria_local", expressao="feliz")
        if fatos_locais:
            resposta.setdefault("aprendizado", fatos_locais)
        if descoberta["propostas"] and (perfil_real is None or aprender):
            resposta["propostas_memoria"] = descoberta["propostas"]
        expressao = resposta.get("expressao")
        pode_expressar = not reflexivo and resposta.get("origem") != "raciocinio_local" and expressao in ESP32Virtual.EXPRESSOES
        if rosto_no_cliente and pode_expressar:
            resposta["expressao_conversa"] = expressao
        if (not rosto_no_cliente and pode_expressar and
            (perfil_real is None or id_da_conta() == perfil_real)):
            with controle_lock:
                controlador.enviar_comando({
                    "sistema": "rosto", "acao": expressao, "parametros": {"origem": "conversa"}
                })
                resposta["expressao"] = controlador.esp32.consultar_estado()["expressao"]
        if perfil_central is not None and perfil_real is None:
            banco.registrar_conversa(perfil_central, mensagem, resposta, sessao=sessao_cerebro)
    return responder_turno(resposta)


def estado_para_raciocinio():
    try:
        with controle_lock:
            conexao = controlador.comunicacao.verificar_conexao()
            if conexao["modo"] != "virtual" or conexao["conectado"] is not True:
                return None
            simulador = controlador.esp32
            estado = simulador.consultar_estado()
            leituras = estado["leituras"]
            nivel = leituras["bateria"]["nivel"]
            if type(nivel) is not int or not 0 <= nivel <= 100:
                return None
            analise = controlador.seguranca.gerenciador.analisador.analisar(leituras)
            return {
                "bateria": nivel, "recarga": estado["recarga"], "estado": estado["estado"],
                "seguro": analise["seguro_para_mover"],
                "obstaculo": "Obstaculo proximo" in analise["alertas"],
                "limite_baixo": simulador.monitor_bateria.limite_baixo,
                "limite_critico": simulador.monitor_bateria.limite_critico
            }
    except Exception as erro:
        print("[BIBOU] Estado para raciocinio indisponivel:", type(erro).__name__)
        return None


def responder_intencao_local(tipo):
    avisos = {
        "negado": "Entendi. Esse pedido ficou sem execução. Se quiser interromper algo em andamento, diga pare.",
        "referencia": "Qual ação você quer que eu repita? Diga o comando novamente.",
        "ambiguo": "Qual ação você quer que eu faça? Por exemplo, virar à direita ou acenar.",
        "complexo": "Pode descrever os passos? Por exemplo, dance e depois acene."
    }
    if tipo in avisos:
        return {"texto": avisos[tipo], "expressao": controlador.esp32.expressao, "origem": "local"}

    resposta = {"expressao": "calmo", "origem": "estado_local"}
    try:
        with controle_lock:
            conexao = controlador.comunicacao.verificar_conexao()
            if conexao["modo"] != "virtual" or type(conexao["conectado"]) is not bool:
                raise ValueError("Estado de conexao invalido")
            if tipo == "conexao":
                texto = ("Estou conectado ao ESP32 virtual." if conexao["conectado"]
                         else "O ESP32 virtual está desconectado.")
            elif tipo == "internet":
                texto = "A conexão com o ESP32 virtual não informa se a internet está disponível."
            elif not conexao["conectado"]:
                texto = "O ESP32 virtual está desconectado. Não consigo confirmar essa informação agora."
            else:
                estado = controlador.esp32.consultar_estado()
                resposta["expressao"] = estado["expressao"]
                texto = descrever_estado_virtual(tipo, estado)
    except Exception as erro:
        print("[BIBOU] Leitura do estado virtual indisponivel:", type(erro).__name__)
        texto = "Não consegui confirmar essa informação no ESP32 virtual agora."
    return {**resposta, "texto": texto}


def descrever_estado_virtual(tipo, estado):
    if tipo == "movimentos":
        movimento = estado["leituras"]["movimento"]
        velocidade = movimento["velocidade"]
        if type(velocidade) is not int or not 0 <= velocidade <= 100:
            raise ValueError("Velocidade virtual inválida")
        gesto = estado.get("gesto")
        atividade = f"Gesto virtual: {gesto}." if isinstance(gesto, str) and gesto else ""
        return f"Minha velocidade virtual está em {velocidade}%. {atividade}".strip()
    if tipo == "estado":
        operacional = estado["estado"]
        if not isinstance(operacional, str) or not operacional:
            raise ValueError("Estado operacional ausente")
        return f"Estado atual: {operacional} (ESP32 virtual)."

    leituras = estado["leituras"]
    if tipo in ("bateria", "recarga"):
        nivel = leituras["bateria"]["nivel"]
        if type(nivel) is not int or not 0 <= nivel <= 100:
            raise ValueError("Nivel de bateria invalido")
        if tipo == "bateria":
            return f"Minha bateria virtual está em {nivel}%."

        etapa = {
            "procurando": "Estou procurando a base virtual.",
            "encaixando": "Estou encaixando na base virtual.",
            "carregando": "Estou recarregando na base virtual.",
            "completa": "A recarga virtual foi concluída."
        }.get(estado["recarga"])
        if etapa is None:
            if estado["recarga"] != "fora":
                raise ValueError("Estado de recarga desconhecido")
            energia = estado["energia"]["estado"]
            etapa = {
                "NORMAL": "Estou fora da base e não preciso recarregar agora.",
                "BAIXO": "Minha carga está baixa e preciso recarregar.",
                "CRITICO": "Minha bateria está crítica e preciso recarregar."
            }[energia]
            if estado.get("falha_recarga"):
                etapa += f" Falha na recarga: {estado['falha_recarga']}"
        return f"Minha bateria virtual está em {nivel}%. {etapa}"

    analise = controlador.seguranca.gerenciador.analisador.analisar(leituras)
    if tipo == "sensores":
        distancias = leituras["distancias"]
        movimento = leituras["movimento"]
        frente, esquerda, direita = (distancias[chave] for chave in ("frente", "esquerda", "direita"))
        inclinacao, velocidade = movimento["inclinacao"], movimento["velocidade"]
        if (any(type(d) is not int or not 0 <= d <= 400 for d in (frente, esquerda, direita))
            or type(inclinacao) is not int or not -30 <= inclinacao <= 30
            or type(velocidade) is not int or not 0 <= velocidade <= 100):
            raise ValueError("Leitura de sensor invalida")
        obstaculo = ("Detectei um obstáculo próximo." if "Obstaculo proximo" in analise["alertas"]
                     else "Os sensores virtuais não indicam obstáculo próximo.")
        return (
            f"Distâncias virtuais: {frente} cm à frente, {esquerda} cm à esquerda e {direita} cm à direita. "
            f"Inclinação: {inclinacao}°. Velocidade: {velocidade}%. {obstaculo}"
        )

    restricao = ""
    if estado["recarga"] != "fora":
        restricao = " O movimento está bloqueado enquanto estou indo para a base ou conectado a ela."
    elif estado["energia"]["estado"] == "CRITICO":
        restricao = " O movimento está bloqueado por bateria crítica."
    elif not analise["seguro_para_mover"]:
        restricao = " A locomoção está bloqueada pelas leituras dos sensores."
    return CAPACIDADES + restricao


def executar_acoes(acoes, interpretacao, geracao_consulta=None):
    esp32 = controlador.esp32
    confirmadas = []
    erro = None
    resultado = None
    with controle_lock:
        if geracao_consulta is not None and geracao_consulta != (geracao_controle, esp32.ciclo_movimento):
            erro = "O controle mudou enquanto o pedido era interpretado. Envie o comando novamente."
        elif len(acoes) > 1 and "retornar_base" in acoes[:-1]:
            erro = "Coloque o retorno à base como último passo da sequência."
        else:
            if len(acoes) > 1 or ACOES[acoes[0]]["sistema"] in ("motores", "gestos", "energia"):
                invalidar_sessao()
            geracao = geracao_controle
            for acao in acoes:
                comando = ACOES[acao]
                resultado = controlador.enviar_comando(comando)
                if not resultado["sucesso"]:
                    erro = resultado["mensagem"]
                    break
                ciclo = esp32.ciclo_movimento
                if len(acoes) > 1 and not esp32.aguardar_acao(
                    comando, lambda: geracao != geracao_controle or ciclo != esp32.ciclo_movimento
                ):
                    erro = "Sequência interrompida antes de confirmar o fim da ação."
                    break
                confirmadas.append(acao)
        expressao = esp32.consultar_estado()["expressao"]
    if erro:
        resposta = {"sucesso": False, "mensagem": erro, "acoes_confirmadas": confirmadas}
    else:
        resposta = {**resultado, "acoes_confirmadas": confirmadas}
    return {
        "texto": erro or ("Comandos confirmados pelo simulador." if len(acoes) > 1
                         else "Comando confirmado pelo simulador."),
        "expressao": expressao, "origem": "contingencia" if erro else "local",
        "interpretacao": interpretacao, "comando": resposta
    }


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
                or set(dados) - {"expressao", "direcao", "piscar", "conta_esperada", "conversa"}
                or type(dados.get("conversa", False)) is not bool
                or not {"expressao", "direcao", "piscar"}.intersection(dados)
                or ("expressao" in dados and (
                    not isinstance(dados["expressao"], str)
                    or dados["expressao"] not in ESP32Virtual.EXPRESSOES
                ))
                or ("direcao" in dados and dados["direcao"] not in (
                    "esquerda", "centro", "direita", "cima", "baixo"
                ))
                or ("piscar" in dados and dados["piscar"] is not True)):
                return jsonify({"erro": "Dados faciais invalidos."}), 400
            if "conta_esperada" in dados and (not texto_valido(dados["conta_esperada"], 100)
                                              or id_da_conta() != dados["conta_esperada"]):
                return jsonify({"erro": "A sessão mudou."}), 409
            if controlador.comunicacao.modo != "virtual":
                return jsonify({"erro": "Simulador indisponível."}), 503
            simulador = controlador.esp32
            protege_autonomia = dados.get("conversa") and (
                simulador.recarga != "fora" or simulador.estado == "BATERIA_CRITICA"
            )
            if not protege_autonomia:
                resultado = controlador.enviar_comando({
                    "sistema": "rosto", "acao": dados.get("expressao", "atualizar"),
                    "parametros": {campo: dados[campo] for campo in ("direcao", "piscar") if campo in dados}
                })
                if not resultado["sucesso"]:
                    return jsonify({"erro": resultado["mensagem"]}), 502
        estado = controlador.esp32.consultar_estado()
        return jsonify({
            "expressao": estado["expressao"], "status": estado["estado"],
            "direcao": estado["direcao"], "piscada_id": estado["piscada_id"]
        })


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
                {"sistema": "motores", "acao": "parar"}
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

    global sessao_controle_ativa, geracao_controle, sequencia_controle, ciclo_sessao
    with controle_lock:
        if controlador.estado in ("MOVIMENTANDO", "GESTICULANDO"):
            try:
                parada = controlador.enviar_comando(
                    {"sistema": "motores", "acao": "parar"}
                )
            except Exception as erro:
                print("[API] Falha ao preparar nova sessao:", type(erro).__name__)
                return jsonify({"erro": "Nao foi possivel parar a sessao anterior."}), 502
            if not isinstance(parada, dict) or not parada.get("sucesso"):
                return jsonify({"erro": "Nao foi possivel confirmar a parada anterior."}), 502

        geracao_controle += 1
        sessao_controle_ativa = sessao
        ciclo_sessao = controlador.esp32.ciclo_movimento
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

        if ciclo_sessao != controlador.esp32.ciclo_movimento:
            return jsonify({"erro": "Controle interrompido pela autonomia de energia."}), 409

        sequencia_controle = dados["sequencia"]
        try:
            resultado = controlador.enviar_comando(
                comando_motor
            )
        except Exception as erro:
            print("[API] Falha no movimento virtual:", type(erro).__name__)
            return jsonify({"erro": "Falha de comunicacao com o simulador."}), 502

        if not isinstance(resultado, dict) or not resultado.get("sucesso"):
            return jsonify({
                "erro": (resultado or {}).get(
                    "mensagem", "Movimento nao confirmado pelo simulador."
                ) if isinstance(resultado, dict) else "Movimento nao confirmado pelo simulador."
            }), 502 if not isinstance(resultado, dict) or resultado.get("falha") else 409

        resposta = {"sucesso": True, "estado": resultado["estado"]}
        if gesto:
            resposta["duracao_ms"] = round(
                len(ESP32Virtual.GESTOS[comando]) * controlador.esp32.DURACAO_POSE * 1000
            )
        return jsonify(resposta)


if __name__ == "__main__":
    Path(banco.caminho).parent.mkdir(parents=True, exist_ok=True)
    configurar_logs("api")
    with banco.transacao():
        pass
    print("=" * 40)
    print("BIBO - API DO CEREBRO")
    print("=" * 40)
    print("Servidor iniciado!")
    print(f"BIBOU {VERSAO_BIBOU} | iniciado em {INICIADO_EM} | instância {sessao_cerebro}")
    print(f"Porta: {PORTA_API}")
    print("CORS configurado para desenvolvimento local")

    EVENTOS.info("servidor_iniciado versao=%s instancia=%s", VERSAO_BIBOU, sessao_cerebro)
    try:
        app.run(host="127.0.0.1", port=PORTA_API, debug=False)
    finally:
        controlador.esp32.fechar()
        EVENTOS.info("servidor_encerrado")


