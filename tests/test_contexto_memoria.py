import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from cerebro import api
from cerebro.armazenamento import ArmazenamentoBibo
from cerebro.contexto_memoria import historico_do_assunto
import ia_gemini


class ContextoMemoria(unittest.TestCase):
    def setUp(self):
        pasta = Path(__file__).resolve().parent / f".teste-contexto-{uuid4()}"
        pasta.mkdir()
        self.caminho = pasta / "teste.sqlite3"
        self.addCleanup(pasta.rmdir)
        self.addCleanup(self.caminho.unlink, missing_ok=True)
        self.banco = ArmazenamentoBibo(self.caminho)
        self.enterContext(patch.object(api, "banco", self.banco))
        self.cliente = api.app.test_client()
        self.gateway = ia_gemini.IAGeminiBibo()
        self.enterContext(patch.object(api.bibo.inteligencia, "ia_gemini", self.gateway))
        self.enterContext(patch.object(ia_gemini, "obter_chave_gemini", return_value="ficticia"))
        self.sdk = self.enterContext(patch.object(ia_gemini.genai, "Client"))
        self.gerar = self.sdk.return_value.models.generate_content
        self.gerar.return_value.text = "Resposta fictícia."

    def falar(self, mensagem, **dados):
        resposta = self.cliente.post("/api/conversar", json={
            "mensagem": mensagem, "navegador_offline": True, "contexto_local": True, **dados
        })
        self.assertEqual(resposta.status_code, 200, resposta.json)
        return resposta.json

    def publicar(self, texto, chave, **metadados):
        resposta = self.cliente.post("/api/armazenamento/memorias_gerais", json={"dados": {
            "texto": texto, "chave": chave, "contexto_publico": True, **metadados
        }})
        self.assertEqual(resposta.status_code, 201, resposta.json)

    def test_recupera_lembranca_autorizada_relevante_offline_apos_reabrir_sqlite(self):
        self.publicar("A maquete será exibida na sala verde.", "exposicao da maquete")
        self.publicar("O tabuleiro de xadrez está na gaveta.", "local do xadrez")
        with patch.object(api, "banco", ArmazenamentoBibo(self.caminho)):
            dados = self.falar("O que você lembra sobre a maquete?")
        self.assertEqual(dados["origem"], "memoria_local")
        self.assertIn("sala verde", dados["texto"])
        self.assertNotIn("xadrez", dados["texto"])
        self.assertNotEqual(self.falar("Como plantar hortelã?")["origem"], "memoria_local")
        self.sdk.assert_not_called()

    def test_correcao_validade_e_arquivamento_nao_ressuscitam_versao_anterior(self):
        self.publicar("A maquete está na sala azul.", "local da maquete")
        self.publicar("A maquete está na sala verde.", "LOCAL DA MAQUETE")
        resposta = self.falar("O que você lembra sobre a maquete?")["texto"]
        self.assertIn("verde", resposta)
        self.assertNotIn("azul", resposta)
        self.publicar("A maquete está na sala laranja.", "local da maquete", valido_ate="2000-01-01")
        self.assertNotEqual(self.falar("O que você lembra sobre a maquete?")["origem"], "memoria_local")
        self.publicar("A maquete está na sala roxa.", "local da maquete")
        self.publicar("O local da maquete foi arquivado.", "local da maquete", estado="arquivado")
        self.assertNotEqual(self.falar("O que você lembra sobre a maquete?")["origem"], "memoria_local")
        self.assertEqual(len(self.banco.listar("memorias_gerais")), 5)

    def test_historico_mantem_assunto_e_descarta_topico_anterior(self):
        historico = [
            {"role": "user", "texto": "Conte sobre uma maratona."},
            {"role": "model", "texto": "Vamos falar de corrida."},
            {"role": "user", "texto": "Agora quero montar uma maquete."},
            {"role": "model", "texto": "A maquete pode usar papel."}
        ]
        self.assertEqual(historico_do_assunto("Pode explicar essa ideia?", historico), historico[-2:])
        self.assertEqual(historico_do_assunto("Qual papel para a maquete?", historico), historico[-2:])
        self.assertEqual(historico_do_assunto("Mudando de assunto, como funciona uma lente?", historico), [])
        self.assertEqual(historico_do_assunto("Como cuidar de hortelã?", historico), [])
        self.assertEqual(historico_do_assunto("E depois?", [
            *historico, {"role": "user", "texto": "Mudando de assunto, quero montar um cartaz."}
        ]), [{"role": "user", "texto": "Mudando de assunto, quero montar um cartaz."}])
        resposta = self.falar("O que eu disse por último?", historico=historico)
        self.assertEqual(resposta["origem"], "memoria_local")
        self.assertIn("montar uma maquete", resposta["texto"])
        self.assertNotIn("maratona", resposta["texto"])
        self.assertIn("Ainda não tenho", self.falar("Qual foi o último assunto?")["texto"])

    def test_sem_autenticacao_a_api_bloqueia_dados_privados_e_migracao_de_conversas(self):
        perfil = self.banco.salvar("perfis", {"nome": "Pessoa fictícia"})
        privada = self.banco.salvar("memorias_gerais", {"texto": "Maquete privada"})
        self.banco.salvar("memorias_individuais", {"texto": "Maquete individual"}, perfil["id"])
        for url in ("/api/armazenamento/perfis", "/api/armazenamento/memorias_individuais",
                    "/api/armazenamento/historicos"):
            self.assertEqual(self.cliente.get(url).status_code, 403)
        self.assertEqual(self.cliente.get("/api/armazenamento/memorias_gerais").json["registros"], [])
        self.assertEqual(self.cliente.get(f"/api/armazenamento/memorias_gerais/{privada['id']}").status_code, 404)
        self.assertEqual(self.cliente.post("/api/conversar", json={
            "mensagem": "Qual é meu nome?", "perfil_id": perfil["id"]
        }).status_code, 403)
        self.assertEqual(self.cliente.post("/api/armazenamento/migrar", json={
            "autorizado": True, "categorias": ["historicos_sem_perfil"], "navegador": {
                "bibou_os_chat_premium_v1": [{"autor": "user", "texto": "Conversa fictícia"}]
            }
        }).status_code, 403)
        self.assertEqual(self.banco.listar("historicos"), [])

    def test_perfis_ficticios_isolam_busca_e_nova_sessao_ignora_historico_antigo(self):
        ana = self.banco.salvar("perfis", {"nome": "Ana"})["id"]
        bia = self.banco.salvar("perfis", {"nome": "Bia"})["id"]
        self.banco.salvar("memorias_individuais", {"texto": "A maquete de Ana tem uma ponte."}, ana)
        self.banco.salvar("memorias_individuais", {"texto": "A maquete de Bia tem uma torre."}, bia)
        with patch.dict(api.app.config, {"TESTING": True, "BIBOU_TESTAR_MEMORIAS_PRIVADAS": True}):
            resposta = self.falar("O que você lembra sobre a maquete?", perfil_id=ana)
            self.assertIn("ponte", resposta["texto"])
            self.assertNotIn("torre", resposta["texto"])
            self.falar("Passei na prova!", perfil_id=bia)
            with patch.object(api, "sessao_cerebro", uuid4().hex):
                self.assertEqual(self.falar("Sim", perfil_id=bia)["origem"], "contingencia")
                self.assertIn("torre", self.falar("O que você lembra sobre a maquete?", perfil_id=bia)["texto"])

    def test_conversa_online_nao_envia_historico_ou_memorias_privadas(self):
        self.falar("Explique a formação das dunas.", navegador_offline=False,
                   perfil={"nome": "Nome de teste", "memorias": ["Memória de teste"]},
                   historico=[{"role": "user", "texto": "Histórico de teste"}],
                   memoria_geral=["Memória geral do navegador"])
        conteudo = self.gerar.call_args.kwargs["contents"]
        self.assertEqual(len(conteudo), 1)
        self.assertEqual([parte.text for parte in conteudo[0].parts], ["Explique a formação das dunas."])

    def test_limites_em_bytes_do_contexto_gemini(self):
        self.gateway.responder("Pergunta atual", historico=[{"role": "user", "texto": "ç" * 4000}] * 12,
                               memoria={"geral": ["á" * 4000] * 20, "perfil_ativo": {"memorias": ["z" * 4000] * 12}})
        conteudo = self.gerar.call_args.kwargs["contents"]
        self.assertLessEqual(sum(len(item.parts[0].text.encode()) for item in conteudo[:-1]), 6000)
        memoria = conteudo[-1].parts[1].text.split(": ", 1)[1]
        self.assertLessEqual(len(memoria.encode()), 3500)
        self.assertIn("perfil_ativo", json.loads(memoria))

    def executar_fluxo_chat(self, *argumentos):
        fixture = Path(__file__).with_name("conversar-fluxo.fixture.cjs")
        pedidos = []
        respostas = []
        with subprocess.Popen(["node", str(fixture), *argumentos], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True, encoding="utf-8") as navegador:
            for linha in navegador.stdout:
                chamada = json.loads(linha)
                if chamada.get("concluido"):
                    break
                pedidos.append(chamada["dados"])
                resposta = self.cliente.post(chamada["rota"], json=chamada["dados"],
                                             headers={"Origin": "http://localhost"})
                respostas.append(resposta.json)
                navegador.stdin.write(json.dumps({"status": resposta.status_code, "resposta": resposta.json}) + "\n")
                navegador.stdin.flush()
            self.assertEqual(navegador.wait(timeout=5), 0)
        return pedidos, respostas

    def test_fluxo_do_chat_responde_referencias_recentes_com_isolamento_e_sem_gemini(self):
        self.gerar.return_value.text = "Aurora parece interessante."
        pedidos, respostas = self.executar_fluxo_chat()
        self.assertEqual(len(pedidos), 9)
        self.assertEqual(pedidos[1]["perfil"]["nome"], "Alfa")
        self.assertNotIn("perfil_id", pedidos[1])
        self.assertEqual(pedidos[1]["historico"][0]["texto"], pedidos[0]["mensagem"])
        self.assertEqual(pedidos[1]["historico"][1]["role"], "model")
        self.assertEqual(respostas[1]["origem"], "memoria_local")
        self.assertIn("Aurora", respostas[1]["texto"])
        self.assertEqual(pedidos[2]["perfil"]["nome"], "Beta")
        self.assertEqual(pedidos[2]["historico"], [])
        self.assertNotIn("Aurora", respostas[2]["texto"])
        self.assertEqual(respostas[4]["origem"], "memoria_local")
        self.assertIn("Estação Boreal", respostas[4]["texto"])
        self.assertEqual(respostas[6]["origem"], "memoria_local")
        self.assertIn("três estrelas", respostas[6]["texto"])
        self.assertEqual(pedidos[8]["historico"], [])
        self.assertNotIn("Brisa", respostas[8]["texto"])
        self.gerar.assert_called_once()
        self.assertFalse(self.caminho.exists())

    def test_chat_exige_clique_antes_de_salvar_e_invalida_proposta_ao_trocar_perfil(self):
        pedidos, respostas = self.executar_fluxo_chat("confirmar-memoria")
        self.assertEqual(len(pedidos), 3)
        self.assertTrue(all(resposta["origem"] == "memoria_local" for resposta in respostas))
        self.gerar.assert_not_called()

    def test_fluxo_real_lembra_pergunta_de_bateria_e_distingue_ultima_mensagem(self):
        with patch.object(ia_gemini, "obter_chave_gemini", side_effect=["", "ficticia"]) as chave:
            pedidos, respostas = self.executar_fluxo_chat("ultima-pergunta")
        chave.assert_called_once()
        self.assertEqual(len(pedidos), 11)
        self.assertEqual(respostas[0]["motivo_ia"], "sem_configuracao")
        self.assertEqual(respostas[1]["origem"], "estado_local")
        self.assertIn("bateria virtual", respostas[1]["texto"])
        self.assertEqual(pedidos[2]["historico"][-2]["texto"], pedidos[1]["mensagem"])
        self.assertEqual(respostas[2]["origem"], "memoria_local")
        self.assertIn("Qual é a sua bateria?", respostas[2]["texto"])
        self.assertNotIn("Aurora", respostas[2]["texto"])
        self.assertTrue(pedidos[5]["navegador_offline"])
        self.assertIn("Onde fica a base virtual", respostas[5]["texto"])
        self.assertNotIn("duas janelas", respostas[5]["texto"])
        self.assertIn("Qual foi minha última pergunta?", respostas[6]["texto"])
        for indice in (7, 9, 10):
            self.assertEqual(respostas[indice]["origem"], "memoria_local")
            self.assertIn("não encontrei uma pergunta anterior", respostas[indice]["texto"])
        self.assertEqual(pedidos[7]["historico"], [])
        self.assertEqual(pedidos[10]["historico"], [])
        self.sdk.assert_not_called()
        self.assertFalse(self.caminho.exists())

    def test_consulta_ultima_mensagem_preserva_afirmacao_e_nao_usa_resposta_do_bot(self):
        historico = [
            {"role": "user", "texto": "Qual é a cor da maquete?"},
            {"role": "user", "texto": "O cartaz terá três estrelas."},
            {"role": "model", "texto": "Onde será a exposição?"},
        ]
        resposta = self.falar("O que acabei de escrever?", historico=historico)
        self.assertIn("O cartaz terá três estrelas.", resposta["texto"])
        resposta = self.falar("BIBOU, pode me lembrar a pergunta anterior?", historico=historico,
                              navegador_offline=False)
        self.assertIn("Qual é a cor da maquete?", resposta["texto"])
        self.assertNotIn("exposição", resposta["texto"])
        self.sdk.assert_not_called()

    def test_consulta_recente_prefere_mensagem_da_pessoa_e_respeita_mudanca_de_assunto(self):
        historico = [
            {"role": "user", "texto": "O jogo se chama Labirinto."},
            {"role": "model", "texto": "Entendi, você chamou o jogo de Jardim."},
        ]
        pergunta = "Qual é o nome do jogo que acabei de contar?"
        resposta = self.falar(pergunta, historico=historico)
        self.assertIn("Labirinto", resposta["texto"])
        self.assertNotIn("Jardim", resposta["texto"])
        resposta = self.falar(pergunta, historico=[*historico,
            {"role": "user", "texto": "BIBOU, mudando de assunto, o cartaz terá fundo lilás."}])
        self.assertNotIn("Labirinto", resposta["texto"])
        self.sdk.assert_not_called()
