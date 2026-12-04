import json
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from cerebro import api
from cerebro.armazenamento import ArmazenamentoBibo
from cerebro.migracao_memoria import migrar


class ArmazenamentoCentral(unittest.TestCase):
    def setUp(self):
        pasta = Path(__file__).resolve().parent / f".teste-banco-{uuid4()}"
        pasta.mkdir()
        self.caminho = pasta / "teste.sqlite3"
        self.legado = pasta / "dados_memoria.json"
        self.addCleanup(pasta.rmdir)
        self.addCleanup(self.caminho.unlink, missing_ok=True)
        self.addCleanup(self.legado.unlink, missing_ok=True)
        self.banco = ArmazenamentoBibo(self.caminho)
        self.enterContext(patch.object(api, "banco", self.banco))
        self.enterContext(patch.dict(api.app.config, {"TESTING": True, "BIBOU_TESTAR_MEMORIAS_PRIVADAS": True}))
        self.cliente = api.app.test_client()
        self.base = "/api/armazenamento"

    def criar(self, colecao, dados, perfil_id=None):
        resposta = self.cliente.post(f"{self.base}/{colecao}", json={"dados": dados, "perfil_id": perfil_id})
        self.assertEqual(resposta.status_code, 201, resposta.json)
        return resposta.json

    def test_persistencia_e_datas_de_todas_as_colecoes(self):
        perfil = self.criar("perfis", {"nome": "Ana"})
        registros = [
            self.criar("memorias_individuais", {"texto": "Gosta de céu."}, perfil["id"]),
            self.criar("memorias_gerais", {"texto": "Projeto BIBOU"}),
            self.criar("preferencias", {"chave": "estilo", "valor": "calmo"}, perfil["id"]),
            self.criar("eventos", {"tipo": "teste"}),
            self.criar("historicos", {"role": "user", "texto": "Oi"}, perfil["id"]),
        ]
        reaberto = ArmazenamentoBibo(self.caminho)
        colecoes = ("memorias_individuais", "memorias_gerais", "preferencias", "eventos", "historicos")
        for colecao, registro in zip(colecoes, registros):
            self.assertEqual(reaberto.obter(colecao, registro["id"]), registro)
            self.assertTrue(registro["criado_em"].endswith("+00:00"))
        atualizado = reaberto.salvar("perfis", {"nome": "Ana Clara"}, id_registro=perfil["id"])
        self.assertEqual(atualizado["criado_em"], perfil["criado_em"])
        self.assertGreaterEqual(atualizado["atualizado_em"], perfil["atualizado_em"])
        self.assertEqual(reaberto.obter("perfis", perfil["id"])["dados"]["nome"], "Ana Clara")
        self.assertEqual(len({item["id"] for item in [perfil, *registros]}), 6)

    def test_escopo_referencias_e_paginacao(self):
        ana = self.criar("perfis", {"nome": "Ana"})["id"]
        bia = self.criar("perfis", {"nome": "Bia"})["id"]
        primeira = self.criar("memorias_individuais", {"texto": "Primeira"}, ana)
        segunda = self.criar("memorias_individuais", {"texto": "Segunda"}, ana)
        rota = f"{self.base}/memorias_individuais"
        self.assertEqual(self.cliente.get(rota).status_code, 400)
        pagina = self.cliente.get(rota, query_string={"perfil_id": ana, "limite": 1}).json
        self.assertEqual(pagina["registros"][0]["id"], segunda["id"])
        pagina = self.cliente.get(rota, query_string={"perfil_id": ana, "antes_de": pagina["antes_de"]}).json
        self.assertEqual([item["id"] for item in pagina["registros"]], [primeira["id"]])
        self.assertEqual(self.cliente.get(rota, query_string={"perfil_id": bia}).json["registros"], [])
        dados = {"perfil_id": bia, "dados": {"texto": "Cópia indevida"}}
        self.assertEqual(self.cliente.put(f"{rota}/{primeira['id']}", json=dados).status_code, 400)
        dados["perfil_id"] = "ausente"
        self.assertEqual(self.cliente.post(rota, json=dados).status_code, 400)

    def test_migracao_exige_autorizacao_e_preserva_as_fontes(self):
        self.legado.write_text('{"nome":"Nome antigo","cor":"azul"}', encoding="utf-8")
        antes = self.legado.read_bytes()
        fontes = {
            "bibou_pessoas_v1": {"ativa": "a", "pessoas": [
                {"id": "a", "nome": "Ana", "estilo": "calmo",
                 "memorias": [{"id": "m", "texto": "Memória da Ana"}],
                 "historico": [{"autor": "user", "texto": "Oi", "hora": "12:00"}]},
                {"id": "b", "nome": "Bia"},
            ]},
            "bibou_memoria_geral_v1": [{"id": "g", "texto": "Memória geral"}],
            "bibou_os_memoria_v1": {"memorias": ["Memória sem perfil"], "estilo": "fofo"},
            "bibou_os_chat_premium_v1": [{"autor": "bot", "texto": "Conversa sem perfil", "hora": "11:00"}],
            "bibou_os_configuracoes_v1": {"sons": False},
            "bibou_voz_v1": {"voz": "Teste"},
            "bibou_os_olhos_v1": {"cor": "azul"},
        }
        copia = json.dumps(fontes)
        self.assertEqual(self.cliente.post(f"{self.base}/migrar", json={"navegador": fontes}).status_code, 400)
        self.assertFalse(self.caminho.exists())
        with patch.object(api, "PASTA_CEREBRO", self.legado.parent):
            pedido = {"autorizado": True, "navegador": fontes, "incluir_python": True}
            primeira = self.cliente.post(f"{self.base}/migrar", json=pedido)
            self.assertEqual(primeira.status_code, 200, primeira.json)
            self.assertEqual(primeira.json["inseridos"]["perfis"], 2)
            ana = next(item for item in self.banco.listar("perfis") if item["dados"]["nome"] == "Ana")
            memoria = self.banco.listar("memorias_individuais", ana["id"])[0]
            self.banco.salvar("memorias_individuais", {"texto": "Editada no banco"}, ana["id"], memoria["id"])
            repetida = self.cliente.post(f"{self.base}/migrar", json=pedido).json
            self.assertEqual(sum(repetida["inseridos"].values()), 0)
            self.assertGreater(repetida["ja_existentes"], 0)
            self.assertEqual(self.banco.obter("memorias_individuais", memoria["id"])["dados"]["texto"], "Editada no banco")
        self.assertEqual(self.banco.listar("historicos")[0]["dados"]["texto"], "Conversa sem perfil")
        self.assertEqual(self.banco.listar("historicos", ana["id"])[0]["dados"]["hora"], "12:00")
        self.assertEqual(self.banco.listar("memorias_legadas")[0]["dados"]["texto"], "Memória sem perfil")
        self.assertEqual(self.banco.listar("memorias_gerais")[0]["dados"]["texto"], "Memória geral")
        self.assertEqual(len(self.banco.listar("eventos")), 1)
        self.assertEqual(json.dumps(fontes), copia)
        self.assertEqual(self.legado.read_bytes(), antes)

    def test_migracao_invalida_reverte_todas_as_insercoes(self):
        fontes = {"bibou_pessoas_v1": {"pessoas": [
            {"id": "a", "nome": "Ana", "historico": [{"autor": "inválido", "texto": "Oi"}]}
        ]}}
        with self.assertRaises(ValueError):
            migrar(self.banco, fontes, autorizado=True)
        self.assertEqual(self.banco.listar("perfis"), [])
        self.assertEqual(self.banco.listar("eventos"), [])

    def test_conversa_central_recupera_perfil_e_historico_apos_reabrir(self):
        ana = self.criar("perfis", {"nome": "Ana", "cor": "azul"})["id"]
        bia = self.criar("perfis", {"nome": "Bia", "cor": "roxa"})["id"]
        rota = "/api/conversar"
        primeira = self.cliente.post(rota, json={"perfil_id": ana, "mensagem": "Passei na prova!",
                                                "navegador_offline": True})
        self.assertEqual(primeira.status_code, 200, primeira.json)
        with patch.object(api, "banco", ArmazenamentoBibo(self.caminho)):
            for id_perfil, origem in ((ana, "personalidade_local"), (bia, "contingencia")):
                dados = self.cliente.post(rota, json={"perfil_id": id_perfil, "mensagem": "Sim",
                                                     "navegador_offline": True})
                self.assertEqual(dados.json["origem"], origem)
            cor = self.cliente.post(rota, json={"perfil_id": bia, "mensagem": "Qual é minha cor favorita?"})
            self.assertIn("roxa", cor.json["texto"])
        self.assertEqual(len(self.banco.listar("historicos", ana)), 4)
        self.assertEqual(len(self.banco.listar("historicos", bia)), 4)
        self.assertEqual(self.cliente.post(rota, json={"perfil_id": ana, "historico": [], "mensagem": "Oi"}).status_code, 400)

    def test_banco_rejeita_acesso_remoto_e_origem_externa(self):
        rota = f"{self.base}/perfis"
        self.assertEqual(self.cliente.get(rota, headers={"Origin": "https://fora.example"}).status_code, 403)
        self.assertEqual(self.cliente.get(rota, environ_overrides={"REMOTE_ADDR": "192.0.2.1"}).status_code, 403)
        self.assertEqual(self.cliente.get(rota, headers={"Host": "fora.example"}).status_code, 403)
        desenvolvimento = {"Origin": "http://127.0.0.1:5500"}
        leitura = self.cliente.get(rota, headers=desenvolvimento)
        self.assertEqual(leitura.status_code, 403)
        self.assertNotIn("Access-Control-Allow-Origin", leitura.headers)
        self.assertEqual(self.cliente.post(f"{self.base}/migrar", json={"autorizado": True},
                                          headers=desenvolvimento).status_code, 403)
        self.assertEqual(self.cliente.get(rota, headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
        self.assertEqual(self.cliente.get(rota, headers={"X-Forwarded-For": "192.0.2.1"}).status_code, 403)
        self.assertEqual(self.cliente.post("/api/conversar", headers=desenvolvimento,
                                          json={"perfil_id": "teste", "mensagem": "Oi"}).status_code, 403)
        self.assertFalse(self.caminho.exists())

    def test_simulacao_nao_utiliza_banco_real_nem_json_existente(self):
        self.legado.write_bytes(b"JSON original propositalmente invalido")
        perfil = self.criar("perfis", {"nome": "Original"})
        antes = self.caminho.read_bytes()
        rota = f"{self.base}/testar-migracao"
        with patch.object(api, "PASTA_CEREBRO", self.legado.parent):
            self.assertEqual(self.cliente.post(rota, json={"navegador": {}}).status_code, 400)
            resposta = self.cliente.post(rota, json={}, headers={"Origin": "http://localhost"})
        self.assertEqual(resposta.status_code, 200, resposta.json)
        self.assertEqual(resposta.headers["Cache-Control"], "no-store")
        self.assertTrue(resposta.json["persistiu"])
        self.assertTrue(resposta.json["sem_duplicacao"])
        self.assertEqual(resposta.json["inseridos"]["perfis"], 1)
        self.assertEqual(self.banco.listar("perfis")[0]["id"], perfil["id"])
        self.assertEqual(self.caminho.read_bytes(), antes)
        self.assertEqual(self.legado.read_bytes(), b"JSON original propositalmente invalido")
        self.assertEqual(list(self.legado.parent.glob("bibou.sqlite3-teste-*")), [])

    def test_previa_python_mostra_apenas_contagem_e_nao_abre_banco(self):
        original = '{"identidade-privada":"conteudo-privado","cor":"verde"}'.encode()
        self.legado.write_bytes(original)
        rota = f"{self.base}/previa-migracao"
        with patch.object(api, "PASTA_CEREBRO", self.legado.parent):
            self.assertEqual(self.cliente.get(rota).json, {"memoria_python": 2})
            self.assertEqual(self.cliente.get(rota, headers={"Origin": "https://fora.example"}).status_code, 403)
        self.assertFalse(self.caminho.exists())
        self.assertEqual(self.legado.read_bytes(), original)

    def test_migracao_seletiva_respeita_dependencias_e_ignora_categorias_nao_autorizadas(self):
        self.legado.write_text('{"nome":"Não copiar"}', encoding="utf-8")
        fontes = {"bibou_pessoas_v1": {"ativa": "a", "pessoas": [
            {"id": "a", "nome": "Ana", "estilo": "calmo",
             "memorias": [{"texto": "Copiar"}], "historico": [{"autor": "user", "texto": "Não copiar"}]}
        ]}, "bibou_memoria_geral_v1": [{"texto": "Não copiar"}]}
        rota = f"{self.base}/migrar"
        pedido = {"autorizado": True, "navegador": fontes, "incluir_python": True}
        for invalida in ([], None, ["desconhecida"], ["memorias_individuais"]):
            self.assertEqual(self.cliente.post(rota, json={**pedido, "categorias": invalida}).status_code, 400)
        self.assertFalse(self.caminho.exists())
        with patch.object(api, "PASTA_CEREBRO", self.legado.parent):
            resposta = self.cliente.post(rota, json={**pedido, "categorias": ["perfis", "memorias_individuais"]})
        self.assertEqual(resposta.status_code, 200, resposta.json)
        perfil = self.banco.listar("perfis")[0]
        self.assertNotIn("estilo", perfil["dados"])
        self.assertEqual(len(self.banco.listar("memorias_individuais", perfil["id"])), 1)
        self.assertEqual(self.banco.listar("historicos", perfil["id"]), [])
        self.assertEqual(self.banco.listar("preferencias", perfil["id"]), [])
        self.assertEqual(self.banco.listar("preferencias"), [])
        self.assertEqual(self.banco.listar("memorias_gerais"), [])
