import json
import sqlite3
import threading
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

from werkzeug.serving import make_server
from concurrent.futures import ThreadPoolExecutor
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from cerebro import api
from cerebro.armazenamento import ArmazenamentoBibo


class ContasMemoria(unittest.TestCase):
    def setUp(self):
        pasta = Path(__file__).resolve().parent / f".teste-contas-{uuid4()}"
        pasta.mkdir()
        self.caminho = pasta / "teste.sqlite3"
        self.addCleanup(pasta.rmdir)
        self.addCleanup(self.caminho.unlink, missing_ok=True)
        self.banco = ArmazenamentoBibo(self.caminho)
        self.enterContext(patch.object(api, "banco", self.banco))
        self.enterContext(patch.object(api, "tentativas_credenciais", []))
        self.enterContext(patch.object(api.bibo.inteligencia, "responder", side_effect=AssertionError("Rede externa")))
        self.cliente = api.app.test_client()

    def entrar(self, cliente, nome, **dados):
        usuario = nome.lower()
        senha = "senha-de-teste-42"
        self.assertEqual(cliente.post("/api/conta/criar", json={
            "usuario": usuario, "senha": senha, "autorizado": True, "perfil": {"nome": nome, **dados}
        }).status_code, 201)
        resposta = cliente.post("/api/conta/entrar", json={"usuario": usuario, "senha": senha})
        self.assertEqual(resposta.status_code, 200)
        cookie = resposta.headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        return cliente.get("/api/conta/perfil").json["id"]

    def falar(self, cliente, perfil, texto, **dados):
        return cliente.post("/api/conversar", json={
            "usar_perfil_autenticado": True, "conta_esperada": perfil, "mensagem": texto,
            "navegador_offline": True, **dados
        })

    def test_http_real_porta_vinculada_sessao_e_salvamento_de_perfil(self):
        servidor = make_server("127.0.0.1", 0, api.app, threaded=True)
        self.addCleanup(servidor.server_close)
        thread = threading.Thread(target=servidor.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(servidor.shutdown)
        self.enterContext(patch.object(api, "PORTA_API", servidor.server_port))
        origem = f"http://127.0.0.1:{servidor.server_port}"
        cookies = CookieJar()
        navegador = build_opener(HTTPCookieProcessor(cookies))

        def requisicao(rota, metodo="GET", dados=None, origem_req=origem):
            corpo = None if dados is None else json.dumps(dados).encode()
            req = Request(origem + rota, data=corpo, method=metodo,
                          headers={"Origin": origem_req, "Content-Type": "application/json"})
            try:
                resposta = navegador.open(req, timeout=5)
            except HTTPError as erro:
                resposta = erro
            with resposta:
                return resposta.status, resposta.read(), resposta.headers

        self.assertEqual(requisicao("/site/html/pessoas.html")[0], 200)
        credenciais = {"usuario": "teste.ficticio", "senha": "senha-apenas-de-teste"}
        criar = {**credenciais, "autorizado": True, "perfil": {"nome": "Pessoa fictícia"}}
        self.assertEqual(requisicao("/api/conta/criar", "POST", criar)[0], 201)
        self.assertEqual(requisicao("/api/conta/criar", "POST", criar)[0], 409)
        codigo, corpo, _ = requisicao("/api/conta/entrar", "POST", {**credenciais, "senha": "credencial-incorreta"})
        self.assertEqual(codigo, 401)
        self.assertEqual(requisicao("/api/conta/entrar", "POST", {**credenciais, "usuario": "nao.cadastrado"})[:2],
                         (codigo, corpo))
        codigo, _, cabecalhos = requisicao("/api/conta/entrar", "POST", credenciais)
        self.assertEqual(codigo, 200)
        self.assertIn("HttpOnly", cabecalhos["Set-Cookie"])
        self.assertIn("SameSite=Strict", cabecalhos["Set-Cookie"])
        rota = "/api/conta/perfil"
        registro = json.loads(requisicao(rota)[1])
        dados = {"conta_esperada": registro["id"], "nome": "Pessoa fictícia", "apelido": "Perfil salvo",
                 "estilo": "calmo", "historico_autorizado": True}
        self.assertEqual(requisicao(rota, "PUT", dados)[0], 200)
        self.assertEqual(requisicao(rota, "PUT", dados, origem_req="http://localhost:5500")[0], 401)
        with patch.object(api, "banco", ArmazenamentoBibo(self.caminho)):
            perfil = json.loads(requisicao(rota)[1])["dados"]
            self.assertEqual(perfil["apelido"], "Perfil salvo")
            self.assertTrue(perfil["historico_autorizado"])
        self.assertEqual(requisicao("/api/conta/sair", "POST", {})[0], 200)
        self.assertEqual(requisicao(rota)[0], 401)

    def test_cor_cadastrada_funciona_em_variacoes_e_ausencia_e_local(self):
        for pergunta in ("BIBOU, você se lembra qual é a minha cor favorita?", "Qual cor eu prefiro?",
                         "Qual é a cor que eu mais gosto?"):
            dados = self.cliente.post("/api/conversar", json={
                "mensagem": pergunta, "perfil": {"nome": "Alfa", "cor": "azul"},
                "historico": [], "navegador_offline": False
            }).json
            self.assertEqual(dados["origem"], "personalidade_local")
            self.assertIn("azul", dados["texto"])
        dados = self.cliente.post("/api/conversar", json={
            "mensagem": "Qual é meu apelido?", "perfil": {"nome": "Beta"}, "historico": []
        }).json
        self.assertIn("Ainda não há", dados["texto"])

    def test_autenticacao_isola_contas_e_reabre_perfil_em_novo_cliente(self):
        alfa = self.entrar(self.cliente, "Alfa", cor="azul")
        beta_cliente = api.app.test_client()
        beta = self.entrar(beta_cliente, "Beta", cor="lilás")
        self.assertIn("azul", self.falar(self.cliente, alfa, "Qual cor eu prefiro?").json["texto"])
        self.assertIn("lilás", self.falar(beta_cliente, beta, "Qual cor eu prefiro?").json["texto"])
        self.assertEqual(self.falar(beta_cliente, alfa, "Qual é meu nome?").status_code, 409)
        anonimo = api.app.test_client()
        self.assertEqual(self.falar(anonimo, alfa, "Qual é meu nome?").status_code, 401)
        self.assertEqual(anonimo.get("/api/conta/perfil").status_code, 401)
        with patch.object(api, "banco", ArmazenamentoBibo(self.caminho)):
            resposta = anonimo.post("/api/conta/entrar", json={"usuario": "alfa", "senha": "senha-de-teste-42"})
            self.assertEqual(resposta.status_code, 200)
            self.assertIn("azul", self.falar(anonimo, alfa, "Qual cor eu prefiro?").json["texto"])
        self.assertEqual(self.cliente.post("/api/conta/sair", json={}).status_code, 200)
        self.assertEqual(self.cliente.get("/api/conta/perfil").status_code, 401)

    def test_memorias_individuais_sao_autorizadas_deduplicadas_e_isoladas(self):
        alfa = self.entrar(self.cliente, "Alfa")
        rota = "/api/conta/memorias"
        dados = {"conta_esperada": alfa, "texto": "A maquete tem duas torres.", "chave": "maquete"}
        self.assertEqual(self.cliente.post(rota, json=dados).status_code, 400)
        dados["autorizado"] = True
        primeira = self.cliente.post(rota, json=dados)
        segunda = self.cliente.post(rota, json=dados)
        self.assertEqual(primeira.status_code, 201)
        self.assertEqual(primeira.json["id"], segunda.json["id"])
        self.assertIn("duas torres", self.falar(self.cliente, alfa, "O que você lembra sobre a maquete?").json["texto"])
        outro = api.app.test_client()
        beta = self.entrar(outro, "Beta")
        self.assertEqual(outro.get(rota).json["registros"], [])
        self.assertEqual(outro.put(rota + "/" + primeira.json["id"],
                                   json={**dados, "conta_esperada": beta}).status_code, 404)
        self.assertEqual(self.falar(outro, beta, "O que você lembra sobre a maquete?").json["origem"], "memoria_ausente")

    def test_animal_e_projeto_confirmados_sobrevivem_reabertura_do_banco_e_isolam_contas(self):
        perfil = self.entrar(self.cliente, "Sofia", preferencias="Dançar", aprendizado_autorizado=True)
        rota = "/api/conta/aprendizado"
        for frase in ("Meu animal favorito é um pinguim.", "O nome do meu projeto é Saturno."):
            self.falar(self.cliente, perfil, frase)
        self.assertEqual(self.cliente.get("/api/conta/memorias").json["registros"], [])
        propostas = self.cliente.get(rota).json["propostas"]
        self.assertEqual(len(propostas), 2)
        for proposta in propostas:
            dados = {"id": proposta["id"], "conta_esperada": perfil, "aceitar": True}
            self.assertEqual(self.cliente.post(rota, json=dados).json["estado"], "confirmada")
        with patch.object(api, "banco", ArmazenamentoBibo(self.caminho)):
            self.assertIn("pinguim", self.falar(self.cliente, perfil, "Qual é meu animal favorito?").json["texto"])
            self.assertIn("Saturno", self.falar(self.cliente, perfil, "Como se chama meu projeto?").json["texto"])
            self.assertIn("Dançar", self.falar(self.cliente, perfil, "Eu gosto de dançar?").json["texto"])
            self.falar(self.cliente, perfil, "Corrigindo, meu projeto se chama Netuno.")
            nova, = self.cliente.get(rota).json["propostas"]
            self.cliente.post(rota, json={"id": nova["id"], "conta_esperada": perfil, "aceitar": True})
            self.assertIn("Netuno", self.falar(self.cliente, perfil, "Como se chama meu projeto?").json["texto"])
            outro = api.app.test_client()
            id_outro = self.entrar(outro, "Milo")
            self.assertNotIn("Netuno", self.falar(outro, id_outro, "Como se chama meu projeto?").json["texto"])
            self.assertEqual(outro.get("/api/conta/memorias").json["registros"], [])

    def test_proposta_so_vira_memoria_apos_confirmar_e_historico_exige_consentimento(self):
        alfa = self.entrar(self.cliente, "Alfa", aprendizado_autorizado=True)
        self.falar(self.cliente, alfa, "Minha cor favorita é verde.")
        self.assertEqual(self.cliente.get("/api/conta/historico").json["registros"], [])
        self.assertEqual(self.cliente.get("/api/conta/memorias").json["registros"], [])
        rota = "/api/conta/aprendizado"
        propostas = self.cliente.get(rota).json["propostas"]
        self.assertEqual(len(propostas), 1)
        self.assertEqual(self.cliente.post(rota, json={
            "id": propostas[0]["id"], "conta_esperada": alfa, "aceitar": True
        }).json["estado"], "confirmada")
        self.assertIn("verde", self.falar(self.cliente, alfa, "Qual cor eu prefiro?").json["texto"])
        self.assertEqual(len(self.cliente.get("/api/conta/memorias").json["registros"]), 1)
        self.cliente.put("/api/conta/perfil", json={
            "conta_esperada": alfa, "nome": "Alfa", "cor": "verde", "historico_autorizado": True
        })
        self.falar(self.cliente, alfa, "Qual cor eu prefiro?")
        self.assertEqual(len(self.cliente.get("/api/conta/historico").json["registros"]), 2)

    def test_copia_seletiva_da_conta_repete_sem_duplicar_e_sem_copiar_historico(self):
        alfa = self.entrar(self.cliente, "Alfa")
        rota = "/api/conta/importar"
        dados = {"conta_esperada": alfa, "categorias": {
            "cadastro": {"cor": "azul"}, "memorias": [{"texto": "Memória fictícia"}]
        }}
        self.assertEqual(self.cliente.post(rota, json=dados).status_code, 400)
        dados["autorizado"] = True
        primeira = self.cliente.post(rota, json=dados)
        self.assertEqual(primeira.json["inseridos"], {"cadastro": 1, "memorias": 1})
        self.assertEqual(self.cliente.post(rota, json=dados).json["inseridos"], {"cadastro": 0, "memorias": 0})
        self.assertIn("azul", self.falar(self.cliente, alfa, "Qual cor eu prefiro?").json["texto"])
        self.assertEqual(self.cliente.get("/api/conta/historico").json["registros"], [])

    def test_chat_real_usa_conta_autenticada_e_recupera_quantidade_na_sessao(self):
        alfa = self.entrar(self.cliente, "Alfa", cor="azul", historico_autorizado=True)
        fixture = Path(__file__).with_name("conversar-fluxo.fixture.cjs")
        respostas = []
        with subprocess.Popen(["node", str(fixture), "conta"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True, encoding="utf-8") as navegador:
            for linha in navegador.stdout:
                chamada = json.loads(linha)
                if chamada.get("concluido"):
                    self.assertFalse(chamada["persistiuNoNavegador"])
                    self.assertEqual(chamada["falas"], [respostas[0]["texto"]] * 2 +
                                     [resposta["texto"] for resposta in respostas[1:]])
                    self.assertEqual(chamada["expressao"], respostas[-1]["expressao"])
                    self.assertTrue(chamada["cancelouNoLogout"])
                    break
                resposta = self.cliente.open(chamada["rota"], method=chamada["metodo"],
                                              json=chamada.get("dados"), headers={"Origin": "http://localhost"})
                if chamada["rota"] == "/api/conversar":
                    self.assertEqual(chamada["dados"]["conta_esperada"], alfa)
                    self.assertNotIn("perfil", chamada["dados"])
                    if chamada["dados"]["mensagem"] == "A maquete terá quatro janelas.":
                        self.assertEqual(chamada["dados"]["origem_entrada"], "microfone")
                    respostas.append(resposta.json)
                navegador.stdin.write(json.dumps({"status": resposta.status_code, "resposta": resposta.json}) + "\n")
                navegador.stdin.flush()
            self.assertEqual(navegador.wait(timeout=5), 0)
        self.assertEqual(len(respostas), 3)
        self.assertIn("azul", respostas[0]["texto"])
        self.assertEqual(respostas[2]["origem"], "memoria_local")
        self.assertIn("quatro janelas", respostas[2]["texto"])
        self.assertEqual(len(self.cliente.get("/api/conta/historico").json["registros"]), 6)

    def test_chat_descarta_respostas_atrasadas_apos_limpar_ou_trocar_conta(self):
        alfa = self.entrar(self.cliente, "Alfa", historico_autorizado=True)
        beta = api.app.test_client()
        beta_id = self.entrar(beta, "Beta", historico_autorizado=True)
        fixture = Path(__file__).with_name("conversar-fluxo.fixture.cjs")
        for modo in ("limpar-conta", "trocar-conta"):
            cliente, ids, respostas = self.cliente, [], []
            with subprocess.Popen(["node", str(fixture), modo], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, encoding="utf-8") as navegador:
                for linha in navegador.stdout:
                    chamada = json.loads(linha)
                    if chamada.get("concluido"):
                        self.assertFalse(chamada["exibiuAtrasada"])
                        self.assertTrue(chamada["falouApenasRespostaAtual"])
                        self.assertTrue(chamada["cancelouFala"])
                        break
                    dados = chamada.get("dados")
                    resposta = cliente.open(chamada["rota"], method=chamada["metodo"], json=dados)
                    if chamada["rota"] == "/api/conversar":
                        ids.append(dados["conversa"])
                        respostas.append(resposta.json["texto"])
                        if modo == "trocar-conta":
                            cliente = beta
                    navegador.stdin.write(json.dumps({"status": resposta.status_code, "resposta": resposta.json}) + "\n")
                    navegador.stdin.flush()
                self.assertEqual(navegador.wait(timeout=5), 0)
            self.assertEqual(len(ids), 2)
            self.assertNotEqual(*ids)
            self.assertIn("Ainda não tenho mensagens anteriores", respostas[-1])
        self.assertTrue(self.banco.listar("historicos", alfa))
        self.assertTrue(self.banco.listar("historicos", beta_id))

    def test_configuracao_central_exige_conta_para_gravar_e_persiste_sem_duplicar(self):
        rota = "/api/armazenamento/configuracao"
        configuracao = {"nome": "BIBOU de teste", "modo": "wifi", "sons": False, "notificacoes": True,
                        "animacoes": False, "intensidade": 36}
        self.assertEqual(self.cliente.put(rota, json=configuracao).status_code, 401)
        self.entrar(self.cliente, "Alfa")
        self.assertEqual(self.cliente.put(rota, json=configuracao).status_code, 200)
        self.assertEqual(self.cliente.put(rota, json=configuracao).status_code, 200)
        with patch.object(api, "banco", ArmazenamentoBibo(self.caminho)):
            self.assertEqual(api.app.test_client().get(rota).json["configuracao"], configuracao)
        self.assertEqual(len(self.banco.listar("preferencias")), 6)

    def test_abre_esquema_1_e_preserva_registros_durante_atualizacao(self):
        self.criar_banco_legado(1)
        with patch.object(api, "banco", ArmazenamentoBibo(self.caminho)):
            self.entrar(self.cliente, "Alfa")
        self.assertEqual(self.banco.obter("memorias_gerais", "legado")["dados"], {"texto": "Maquete antiga"})
        with self.banco.transacao() as conexao:
            self.assertEqual(conexao.execute("PRAGMA user_version").fetchone()[0], 3)
            tabelas = {
                linha[0] for linha in conexao.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            self.assertTrue(
                {"contas", "sessoes_perfil", "aprendizados", "configuracoes"}.issubset(tabelas)
            )
            conta = conexao.execute("SELECT senha_hash FROM contas").fetchone()
            self.assertNotIn("senha-de-teste-42", conta["senha_hash"])

    def criar_banco_legado(self, versao):
        # Esquema anterior a aprendizados/configurações, criado sem código de migração atual.
        with sqlite3.connect(self.caminho) as conexao:
            for tabela in ("perfis", "memorias_gerais", "memorias_legadas", "memorias_individuais",
                           "preferencias", "historicos", "eventos"):
                referencia = ("CHECK (perfil_id IS NULL)" if tabela in ("perfis", "memorias_gerais", "memorias_legadas")
                              else "NOT NULL REFERENCES perfis(id)" if tabela == "memorias_individuais"
                              else "REFERENCES perfis(id)")
                conexao.execute(f"""CREATE TABLE {tabela} (
                    id TEXT PRIMARY KEY NOT NULL, perfil_id TEXT {referencia},
                    dados TEXT NOT NULL, criado_em TEXT NOT NULL, atualizado_em TEXT NOT NULL
                )""")
                conexao.execute(f"CREATE INDEX {tabela}_perfil ON {tabela}(perfil_id)")
            conexao.execute("INSERT INTO memorias_gerais VALUES (?, NULL, ?, 'antes', 'antes')",
                            ("legado", json.dumps({"texto": "Maquete antiga"})))
            if versao == 2:
                conexao.executescript("""
                    CREATE TABLE contas (usuario TEXT PRIMARY KEY, perfil_id TEXT NOT NULL UNIQUE REFERENCES perfis(id),
                                         senha_hash TEXT NOT NULL, criado_em TEXT NOT NULL);
                    CREATE TABLE sessoes_perfil (token_hash TEXT PRIMARY KEY, perfil_id TEXT NOT NULL REFERENCES perfis(id),
                                                expira_em INTEGER NOT NULL);
                """)
                conexao.execute("INSERT INTO perfis VALUES (?, NULL, ?, 'antes', 'antes')",
                                ("alfa-legado", json.dumps({"nome": "Alfa legado"})))
                conexao.execute("INSERT INTO contas VALUES ('alfa', 'alfa-legado', 'hash-ficticio', 'antes')")
                conexao.execute("INSERT INTO sessoes_perfil VALUES ('digest', 'alfa-legado', 4102444800)")
            conexao.execute(f"PRAGMA user_version = {versao}")
        conexao.close()

    def test_migracao_2_para_3_preserva_contas_sessoes_e_timestamps(self):
        self.criar_banco_legado(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            registros = list(executor.map(lambda _: self.banco.obter("memorias_gerais", "legado"), range(2)))
        self.assertEqual([r["criado_em"] for r in registros], ["antes", "antes"])
        with self.banco.transacao() as conexao:
            self.assertEqual(conexao.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(conexao.execute("SELECT perfil_id FROM contas").fetchone()[0], "alfa-legado")
            self.assertEqual(conexao.execute("SELECT token_hash FROM sessoes_perfil").fetchone()[0], "digest")
            self.assertEqual(conexao.execute("PRAGMA foreign_key_check").fetchall(), [])
            for tabela in ("configuracoes", "aprendizados"):
                self.assertEqual(conexao.execute(f"SELECT count(*) FROM {tabela}").fetchone()[0], 0)

    def test_conversa_social_projeto_e_piadas_online_e_offline_sem_vazar_historico(self):
        perfil = self.entrar(self.cliente, "Alfa")
        turnos = (
            ("Oiii, BIBOU!", None),
            ("Quem te criou?", "Duda, Gabi, Maria, Naty e Bernardo"),
            ("Estou bem, e você?", None),
            ("Tenho uma notícia!", "conta"),
            ("Finalmente terminamos sua programação!", "marco"),
            ("Foram várias semanas trabalhando nisso.", "programação"),
            ("Você sabe sobre qual projeto estou falando?", "programação do BIBOU"),
            ("Me conte uma piada.", "vírgula"),
            ("Não entendi a piada, pode explicar?", "pausa na frase"),
            ("Qual foi a última pergunta que eu fiz?", "Não entendi a piada, pode explicar?"),
            ("Sobre o que estávamos conversando antes da piada?", "programação do BIBOU"),
        )
        for offline in (False, True):
            for autenticado in (False, True):
                historico = []
                cliente = self.cliente if autenticado else api.app.test_client()
                conta = {"usar_perfil_autenticado": True, "conta_esperada": perfil,
                         "conversa": uuid4().hex} if autenticado else {}
                for mensagem, esperado in turnos:
                    with self.subTest(offline=offline, autenticado=autenticado, mensagem=mensagem):
                        resposta = cliente.post("/api/conversar", json={
                            "mensagem": mensagem, "historico": historico[-12:],
                            "navegador_offline": offline, "rosto_no_cliente": True, **conta
                        }).json
                        self.assertIn(resposta["origem"], ("personalidade_local", "memoria_local"))
                        if esperado:
                            self.assertIn(esperado, resposta["texto"])
                        if mensagem == "Tenho uma notícia!":
                            self.assertEqual(resposta["expressao"], "curioso")
                        historico.extend([{"role": "user", "texto": mensagem},
                                          {"role": "model", "texto": resposta["texto"]}])
        self.assertEqual(self.banco.listar("historicos", perfil), [])
        self.assertEqual(self.banco.listar("memorias_individuais", perfil), [])

    def test_fluxo_integrado_aprende_corrige_esquece_e_reabre(self):
        alfa = self.entrar(self.cliente, "Alfa", historico_autorizado=True, aprendizado_autorizado=True)
        rota = "/api/conta/aprendizado"
        conversa = uuid4().hex

        def falar(texto):
            resposta = self.falar(self.cliente, alfa, texto, conversa=conversa)
            self.assertEqual(resposta.status_code, 200, resposta.json)
            return resposta.json["texto"]

        def propostas():
            return self.cliente.get(rota).json["propostas"]

        def decidir(item, aceitar=True, **dados):
            resposta = self.cliente.post(rota, json={"id": item["id"], "conta_esperada": alfa,
                                                     "aceitar": aceitar, **dados})
            self.assertEqual(resposta.status_code, 200, resposta.json)

        for frase in ("Minha cor favorita é azul.", "Meu animal favorito é o pinguim.",
                      "Estou desenvolvendo um projeto chamado Saturno."):
            falar(frase)
        self.assertEqual(len(propostas()), 3)
        self.assertEqual(self.banco.listar("memorias_individuais", alfa), [])
        for item in propostas():
            decidir(item)
        for pergunta, valor in (("Qual é a minha cor favorita?", "azul"),
                                ("Qual é o meu animal favorito?", "pinguim"),
                                ("Qual é o nome do meu projeto?", "Saturno"),
                                ("O que acabei de perguntar?", "Qual é o nome do meu projeto?")):
            self.assertIn(valor, falar(pergunta))
        falar("Na verdade, minha cor favorita é verde.")
        self.assertIn("azul", falar("Qual é a minha cor favorita agora?"))
        decidir(propostas()[0])
        self.assertIn("verde", falar("Qual é a minha cor favorita agora?"))
        self.assertIn("Saturno", falar("O que você aprendeu sobre mim?"))
        falar("Meu animal favorito é o gato.")
        decidir(propostas()[0], declaracao="Meu animal favorito é a raposa.")
        self.assertIn("raposa", falar("Qual é o meu animal favorito?"))
        falar("Minha comida favorita é pizza.")
        decidir(propostas()[0], aceitar=False)
        falar("Minha comida favorita é pizza.")
        self.assertEqual(propostas(), [])
        conversa = uuid4().hex
        self.assertIn("Ainda não encontrei", falar("O que acabei de perguntar?"))
        self.assertGreater(len(self.cliente.get("/api/conta/historico").json["registros"]), 2)
        with patch.object(api, "banco", ArmazenamentoBibo(self.caminho)), patch.object(api, "sessao_cerebro", uuid4().hex):
            self.assertEqual(self.cliente.get("/api/conta/perfil").json["id"], alfa)
            self.assertIn("Saturno", falar("Qual é o nome do meu projeto?"))
        beta = api.app.test_client()
        beta_id = self.entrar(beta, "Beta")
        self.assertIn("Ainda não há", self.falar(beta, beta_id, "Qual é o nome do meu projeto?").json["texto"])
        memoria = next(item for item in self.banco.listar("memorias_individuais", alfa)
                       if item["dados"]["chave"] == "projeto:nome")
        dados = {"conta_esperada": alfa, "colecao": "memorias_individuais", "id": memoria["id"], "autorizado": True}
        self.assertTrue(self.cliente.delete("/api/conta/arquivo", json=dados).json["excluido"])
        self.assertIn("Ainda não há", falar("Qual é o nome do meu projeto?"))
        self.assertEqual(self.cliente.put("/api/conta/perfil", json={"conta_esperada": alfa, "nome": "Alfa"}).status_code, 200)
        falar("Minha cor favorita é rosa.")
        self.assertEqual(propostas(), [])
        self.assertEqual(self.cliente.get("/api/conta/historico").json["registros"], [])
        self.assertFalse(any(i["dados"]["texto"] == "Minha cor favorita é rosa."
                             for i in self.banco.listar("historicos", alfa)))
        self.assertEqual(self.cliente.post("/api/conta/sair", json={}).status_code, 200)
        self.assertEqual(self.cliente.post("/api/conta/entrar", json={
            "usuario": "alfa", "senha": "senha-de-teste-42"
        }).status_code, 200)
        self.assertIn("verde", falar("Qual é a minha cor favorita agora?"))

    def test_backup_e_restauracao_restritos_a_conta(self):
        pasta = self.caminho.parent / "copia"
        pasta.mkdir()
        self.addCleanup(pasta.rmdir)
        self.addCleanup((pasta / "fixture.sqlite3").unlink, missing_ok=True)
        with patch.object(api, "banco", ArmazenamentoBibo(pasta / "fixture.sqlite3")):
            alfa = self.entrar(self.cliente, "Alfa", apelido="Original")
            outro = api.app.test_client()
            beta = self.entrar(outro, "Beta")
            rota = "/api/conta/backups"
            dados = {"conta_esperada": alfa, "autorizado": True}
            nome = self.cliente.post(rota, json=dados).json["backup"]
            self.addCleanup((pasta / "backups").rmdir)
            self.addCleanup((pasta / "backups" / nome).unlink)
            with sqlite3.connect(pasta / "backups" / nome) as copia:
                self.assertEqual(copia.execute("SELECT id FROM perfis").fetchall(), [(alfa,)])
                self.assertEqual(copia.execute("SELECT count(*) FROM contas").fetchone()[0], 0)
            copia.close()
            self.assertEqual(outro.get(rota).json["backups"], [])
            self.cliente.put("/api/conta/perfil", json={**dados, "nome": "Alfa", "apelido": "Alterado"})
            outro.put("/api/conta/perfil", json={"conta_esperada": beta, "nome": "Beta", "apelido": "Privado"})
            restaurar = {**dados, "backup": nome, "confirmacao": "RESTAURAR"}
            self.assertEqual(outro.put(rota, json={**restaurar, "conta_esperada": beta}).status_code, 400)
            self.assertEqual(self.cliente.put(rota, json=restaurar).status_code, 200)
            self.assertEqual(self.cliente.get("/api/conta/perfil").json["dados"]["apelido"], "Original")
            self.assertEqual(outro.get("/api/conta/perfil").json["dados"]["apelido"], "Privado")

    def test_exclusao_confirmada_de_memoria_historico_e_conta(self):
        perfil = self.entrar(self.cliente, "Alfa", historico_autorizado=True, aprendizado_autorizado=True)
        rota = "/api/conta/arquivo"
        base = {"conta_esperada": perfil, "autorizado": True}
        memoria = self.cliente.post("/api/conta/memorias", json={**base, "texto": "Memória temporária"}).json
        self.assertEqual(self.cliente.put("/api/conta/memorias/" + memoria["id"],
                                        json={**base, "texto": "Memória corrigida"}).json["dados"]["texto"],
                         "Memória corrigida")
        self.falar(self.cliente, perfil, "Minha cor favorita é verde.")
        self.assertEqual(self.cliente.delete(rota, json={**base, "acao": "apagar_memorias"}).status_code, 400)
        self.assertEqual(self.cliente.delete(rota, json={**base, "acao": "apagar_memorias",
                                                       "confirmacao": "APAGAR MEMÓRIAS"}).status_code, 200)
        self.assertEqual(self.banco.listar("memorias_individuais", perfil), [])
        self.assertEqual(self.banco.listar("eventos", perfil), [])
        self.assertTrue(self.banco.listar("historicos", perfil))
        self.assertEqual(self.cliente.delete(rota, json={**base, "acao": "apagar_historico",
                                                       "confirmacao": "APAGAR HISTÓRICO"}).status_code, 200)
        self.assertEqual(self.banco.listar("historicos", perfil), [])
        apagar = {**base, "acao": "apagar_tudo", "confirmacao": "APAGAR MINHA CONTA"}
        self.assertEqual(self.cliente.delete(rota, json={**apagar, "senha": "senha-incorreta"}).status_code, 400)
        self.assertEqual(self.cliente.delete(rota, json={**apagar, "senha": "senha-de-teste-42"}).status_code, 200)
        self.assertIsNone(self.banco.obter("perfis", perfil))
        self.assertEqual(self.cliente.get("/api/conta/perfil").status_code, 401)

    def test_resposta_em_andamento_nao_grava_apos_encerrar_sessao(self):
        perfil = self.entrar(self.cliente, "Alfa", historico_autorizado=True)
        cookie = self.cliente.get_cookie("bibou_perfil", path="/api").value
        outro = api.app.test_client()
        outro.set_cookie("bibou_perfil", cookie, path="/api")
        iniciou, concluir = threading.Event(), threading.Event()

        def responder(*args, **kwargs):
            iniciou.set()
            if not concluir.wait(5):
                raise RuntimeError("O teste não liberou o turno")
            return {"texto": "Resposta atrasada", "origem": "local"}

        with patch.object(api.bibo, "responder", side_effect=responder), ThreadPoolExecutor(max_workers=1) as executor:
            pendente = executor.submit(self.falar, outro, perfil, "Mensagem fictícia")
            try:
                self.assertTrue(iniciou.wait(5))
                self.assertEqual(self.cliente.post("/api/conta/sair", json={}).status_code, 200)
            finally:
                concluir.set()
            self.assertEqual(pendente.result(timeout=5).status_code, 409)
        self.assertEqual(self.banco.listar("historicos", perfil), [])
