import json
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
                    break
                resposta = self.cliente.open(chamada["rota"], method=chamada["metodo"],
                                              json=chamada.get("dados"), headers={"Origin": "http://localhost"})
                if chamada["rota"] == "/api/conversar":
                    self.assertEqual(chamada["dados"]["conta_esperada"], alfa)
                    self.assertNotIn("perfil", chamada["dados"])
                    respostas.append(resposta.json)
                navegador.stdin.write(json.dumps({"status": resposta.status_code, "resposta": resposta.json}) + "\n")
                navegador.stdin.flush()
            self.assertEqual(navegador.wait(timeout=5), 0)
        self.assertEqual(len(respostas), 3)
        self.assertIn("azul", respostas[0]["texto"])
        self.assertEqual(respostas[2]["origem"], "memoria_local")
        self.assertIn("quatro janelas", respostas[2]["texto"])
        self.assertEqual(len(self.cliente.get("/api/conta/historico").json["registros"]), 6)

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
        original = self.banco.salvar("memorias_gerais", {"texto": "Maquete antiga"})
        with self.banco.transacao(escrita=True) as conexao:
            conexao.execute("DROP TABLE sessoes_perfil")
            conexao.execute("DROP TABLE contas")
            conexao.execute("PRAGMA user_version = 1")
        with patch.object(api, "banco", ArmazenamentoBibo(self.caminho)):
            self.entrar(self.cliente, "Alfa")
        self.assertEqual(self.banco.obter("memorias_gerais", original["id"]), original)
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
