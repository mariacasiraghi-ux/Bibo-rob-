
import json
from pathlib import Path
from uuid import uuid4


class MemoriaBibo:
    def __init__(self):
        pasta = Path(__file__).resolve().parent
        self.arquivo_legado = pasta / "dados_memoria.json"
        self.arquivo = pasta / ".privado" / "dados_memoria.json"
        self.dados = self.carregar()

    def carregar(self):
        origem = self.arquivo if self.arquivo.exists() else self.arquivo_legado
        if origem.exists():
            try:
                with origem.open(encoding="utf-8") as arquivo:
                    dados = json.load(arquivo)
                    if isinstance(dados, dict):
                        return dados
            except (json.JSONDecodeError, OSError):
                print("[MEMÓRIA] Não foi possível ler os dados.")

        return {}

    def salvar(self):
        self.arquivo.parent.mkdir(mode=0o700, exist_ok=True)
        provisoria = self.arquivo.with_name(f".memoria-{uuid4().hex}.tmp")
        try:
            with provisoria.open("x", encoding="utf-8") as arquivo:
                json.dump(self.dados, arquivo, indent=4, ensure_ascii=False)
            provisoria.replace(self.arquivo)
        finally:
            provisoria.unlink(missing_ok=True)

    def lembrar(self, chave):
        return self.dados.get(chave)

    def aprender(self, chave, valor):
        self.dados[chave] = valor
        self.salvar()

    def esquecer(self, chave):
        if chave in self.dados:
            del self.dados[chave]
            self.salvar()
            return True

        return False

    def apagar_tudo(self):
        self.dados.clear()
        self.salvar()
