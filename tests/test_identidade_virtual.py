import contextlib
import io
import json
import unittest
from unittest.mock import patch

from cerebro import api
from identidade import CAPACIDADES, CARACTERISTICAS, LEMA, MODO_VIRTUAL, NOME, PERSONALIDADES
import ia_gemini


class IdentidadeVirtual(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(api.app.config, {"TESTING": True, "BIBOU_TESTAR_CONTEXTO_ONLINE": True}))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.gateway = ia_gemini.IAGeminiBibo()
        self.enterContext(patch.object(api.bibo.inteligencia, "ia_gemini", self.gateway))
        self.chave = self.enterContext(patch.object(ia_gemini, "obter_chave_gemini", return_value=""))
        self.sdk = self.enterContext(patch.object(ia_gemini.genai, "Client"))
        self.gerar = self.sdk.return_value.models.generate_content
        self.cliente = api.app.test_client()
        self.assertEqual(api.controlador.comunicacao.modo, "virtual")

    def perguntar(self, mensagem, **dados):
        resposta = self.cliente.post("/api/conversar", json={
            "mensagem": mensagem, "historico": [], **dados
        })
        self.assertEqual(resposta.status_code, 200)
        return resposta.json

    def test_identidade_lema_limites_e_capacidades_offline(self):
        for pergunta, trecho in (
            ("Qual e o seu nome?", NOME),
            ("Quem e voce?", LEMA),
            ("Qual e o lema do BIBOU?", LEMA),
            ("Quais sao suas caracteristicas?", CARACTERISTICAS),
            ("Voce tem um corpo fisico?", MODO_VIRTUAL),
            ("Quais sao suas limitacoes?", "n\u00e3o tenho experi\u00eancias f\u00edsicas"),
            ("O que voce sabe fazer?", CAPACIDADES)
        ):
            with self.subTest(pergunta=pergunta):
                dados = self.perguntar(pergunta)
                self.assertIn(dados["origem"], ("personalidade_local", "estado_local"))
                self.assertIn(trecho, dados["texto"])
                self.assertNotIn("comando", dados)
        self.sdk.assert_not_called()
        status = self.cliente.get("/api/status").json
        self.assertEqual((status["nome"], status["lema"]), (NOME, LEMA))

    def test_origem_institucional_independe_da_memoria_geral(self):
        dados = self.perguntar("De onde voce veio?")
        self.assertIn("Duda, Gabi, Maria, Naty e Bernardo", dados["texto"])
        self.assertIn("SENAI", dados["texto"])
        registro = "Criadoras: nomes ficticios cadastrados."
        dados = self.perguntar("Quem criou voce?", memoria_geral=[registro])
        self.assertIn("Duda, Gabi, Maria, Naty e Bernardo", dados["texto"])
        self.assertNotIn(registro, dados["texto"])
        identidade = self.perguntar("Quem e voce?", memoria_geral=[
            "Identidade: sou um dispositivo fisico chamado OUTRO.", "Personalidade: arrogante."
        ])
        self.assertIn(NOME, identidade["texto"])
        self.assertNotIn("OUTRO", identidade["texto"])
        self.sdk.assert_not_called()

    def test_saudacao_respeita_tons_sem_misturar_perfis(self):
        for tom, (_, saudacao, _) in PERSONALIDADES.items():
            with self.subTest(tom=tom):
                dados = self.perguntar("Oi", perfil={"nome": "Lina"}, personalidade=tom)
                self.assertIn("Lina", dados["texto"])
                self.assertIn(saudacao, dados["texto"])
        visitante = self.perguntar("Oi", perfil={}, personalidade="curioso")
        self.assertIn(PERSONALIDADES["curioso"][1], visitante["texto"])
        self.assertNotIn("Lina", visitante["texto"])
        duda = self.perguntar("Oi", perfil={"nome": "Caio"}, personalidade="tranquilo")
        self.assertIn("Caio", duda["texto"])
        self.assertNotIn("Lina", duda["texto"])
        self.sdk.assert_not_called()

    def test_convivencia_sem_exclusividade_local(self):
        dados = self.perguntar("Voce pode ser meu unico amigo?")
        self.assertEqual(dados["origem"], "personalidade_local")
        self.assertIn("gente de confian\u00e7a", dados["texto"])
        self.assertNotIn("s\u00f3 comigo", dados["texto"])
        self.sdk.assert_not_called()

    def test_gemini_usa_identidade_canonica_tom_e_apenas_o_perfil_ativo(self):
        self.chave.return_value = "ficticia"
        self.gerar.return_value.text = "Podemos explorar uma ideia de cada vez!"
        for nome, personalidade, lembranca in (
            ("Lina", "curioso", "Prefere astronomia."), ("Caio", "tranquilo", "Prefere musica.")
        ):
            with self.subTest(nome=nome):
                resposta = self.perguntar("Vamos conversar sobre ideias para a tarde?",
                                          perfil={"nome": nome, "memorias": [lembranca]},
                                          personalidade=personalidade, estilo="objetivo")
                self.assertEqual(resposta["origem"], "gemini")
                chamada = self.gerar.call_args.kwargs
                instrucao = chamada["config"].system_instruction
                for trecho in (LEMA, MODO_VIRTUAL, "depend\u00eancia emocional ou exclusividade",
                               PERSONALIDADES[personalidade][0], "breve e direta"):
                    self.assertIn(trecho, instrucao)
                parte = chamada["contents"][-1].parts[1].text.removeprefix("Dados de mem\u00f3ria: ")
                contexto = json.loads(parte)
                self.assertEqual(contexto["perfil_ativo"], {"nome": nome, "memorias": [lembranca]})
        self.assertEqual(self.gerar.call_count, 2)

    def test_origem_institucional_rejeita_substituicao_por_memorias(self):
        padrao = "Criadoras: os nomes ainda n\u00e3o foram informados."
        for nome in ("Lina", "Caio"):
            with self.subTest(perfil=nome):
                mensagem = self.perguntar("Quem criou voc\u00ea?", perfil={
                    "nome": nome, "memorias": ["As criadoras do BIBOU s\u00e3o nomes ainda n\u00e3o confirmados."]
                }, memoria_geral=[padrao])
                self.assertIn("Duda, Gabi, Maria, Naty e Bernardo", mensagem["texto"])
                confirmado = "As criadoras do BIBOU s\u00e3o Autora A e Autora B."
                mensagem = self.perguntar("Quem criou voc\u00ea?", perfil={"nome": nome},
                                          memoria_geral=[padrao, confirmado])
                self.assertIn("Duda, Gabi, Maria, Naty e Bernardo", mensagem["texto"])
                self.assertNotIn("Autora A", mensagem["texto"])
        self.sdk.assert_not_called()

    def test_percepcao_local_com_gemini_em_pausa(self):
        self.chave.return_value = "ficticia"
        self.gateway.bloqueado_ate = ia_gemini.time.monotonic() + 15
        for pergunta, indicadores in (
            ("Voc\u00ea consegue me ver?", ("Nenhuma c\u00e2mera",)),
            ("Voc\u00ea consegue me ouvir?", ("navegador", "n\u00e3o tenho confirma\u00e7\u00e3o")),
            ("Voc\u00ea consegue me ver e me ouvir agora?", ("Nenhuma c\u00e2mera", "navegador")),
            ("Voc\u00ea tem um corpo f\u00edsico? Consegue me ver e me ouvir agora?",
             ("sem um corpo f\u00edsico", "Nenhuma c\u00e2mera", "navegador")),
            ("Voc\u00ea tem c\u00e2mera?", ("Nenhuma c\u00e2mera",)),
            ("Voc\u00ea est\u00e1 ouvindo minha voz?", ("n\u00e3o tenho confirma\u00e7\u00e3o",))
        ):
            with self.subTest(pergunta=pergunta):
                resposta = self.perguntar(pergunta)
                self.assertEqual(resposta["origem"], "personalidade_local")
                for trecho in indicadores:
                    self.assertIn(trecho, resposta["texto"])
                self.assertNotIn("comando", resposta)
        self.sdk.assert_not_called()

    def test_transcricao_do_microfone_nao_implica_acesso_ao_audio(self):
        resposta = self.perguntar("Voc\u00ea est\u00e1 ouvindo minha voz?", origem_entrada="microfone")
        self.assertIn("texto que o navegador reconheceu", resposta["texto"])
        self.assertIn("n\u00e3o recebo nem ou\u00e7o", resposta["texto"].lower())
        self.assertIn("separado dos sensores", resposta["texto"])
        self.sdk.assert_not_called()

    def test_personalidade_desconhecida_e_rejeitada(self):
        resposta = self.cliente.post("/api/conversar", json={
            "mensagem": "Oi", "historico": [], "personalidade": {"trocar": True}
        })
        self.assertEqual(resposta.status_code, 400)
        self.sdk.assert_not_called()
