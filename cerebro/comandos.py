import unicodedata


def interpretar_comando(texto):
    texto = unicodedata.normalize("NFKD", texto.lower().strip(" .!?"))
    texto = "".join(letra for letra in texto if not unicodedata.combining(letra))

    comandos = {
        "frente": {
            "sistema": "motores",
            "acao": "frente"
        },

        "tras": {
            "sistema": "motores",
            "acao": "tras"
        },

        "esquerda": {
            "sistema": "motores",
            "acao": "esquerda"
        },

        "direita": {
            "sistema": "motores",
            "acao": "direita"
        },

        "parar": {
            "sistema": "motores",
            "acao": "parar"
        },

        "acenar": {
            "sistema": "bracos",
            "acao": "acenar"
        },

        "dancar": {
            "sistema": "corpo",
            "acao": "dancar"
        },

        "feliz": {
            "sistema": "rosto",
            "acao": "feliz"
        },

        "triste": {
            "sistema": "rosto",
            "acao": "triste"
        },

        "falar": {
            "sistema": "audio",
            "acao": "falar",
            "texto": "Olá! Eu sou o BIBO!"
        },

        "carregar": {
            "sistema": "energia",
            "acao": "retornar_base"
        }
    }

    for gesto in ("bracos", "cabeca", "cumprimentar"):
        comandos[gesto] = {"sistema": "gestos", "acao": gesto}
    for expressao in ("bravo", "assustado", "curioso", "sonolento", "neutro"):
        comandos[expressao] = {"sistema": "rosto", "acao": expressao}
    aliases = {"mover os bracos": "bracos", "mover a cabeca": "cabeca", "pare": "parar"}
    return comandos.get(aliases.get(texto, texto))
