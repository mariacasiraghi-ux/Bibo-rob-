
class SensoresVirtuais:
    def __init__(self):
        self.distancias = {"frente": 85, "esquerda": 120, "direita": 65}
        self.inclinacao = 0
        self.bateria = 78
        self.carregando = False
        self.velocidade = 0

    def ler_distancia(self):
        return min(self.distancias.values())

    def ler_movimento(self):
        return {
            "inclinacao": self.inclinacao,
            "velocidade": self.velocidade
        }

    def ler_bateria(self):
        return {
            "nivel": self.bateria,
            "carregando": self.carregando
        }

    def ler_todos(self):
        return {
            "distancia_cm": self.ler_distancia(),
            "distancias": self.distancias.copy(),
            "movimento": self.ler_movimento(),
            "bateria": self.ler_bateria()
        }
