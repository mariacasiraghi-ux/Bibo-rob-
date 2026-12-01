(() => {
  "use strict";

  // Cada expressão possui dois caminhos vetoriais.
  // Coordenadas projetadas para 320 x 240.

  const expressoes = {
    feliz: {
      nome: "Feliz",
      descricao: "Olhinhos alegres e acolhedores.",
      olhos: [
        "M57 139 Q92 78 127 139 Q117 157 107 137 Q92 112 77 137 Q67 157 57 139 Z",
        "M193 139 Q228 78 263 139 Q253 157 243 137 Q228 112 213 137 Q203 157 193 139 Z"
      ]
    },

    triste: {
      nome: "Triste",
      descricao: "Um olhar delicado e um pouco caído.",
      olhos: [
        "M57 112 Q88 130 127 116 Q125 157 96 160 Q65 158 57 112 Z",
        "M193 116 Q232 130 263 112 Q255 158 224 160 Q195 157 193 116 Z"
      ]
    },

    surpreso: {
      nome: "Surpreso",
      descricao: "Olhos grandes e atentos ao inesperado.",
      olhos: [
        "M92 69 C66 69 62 100 62 122 C62 155 75 177 92 177 C109 177 122 155 122 122 C122 100 118 69 92 69 Z",
        "M228 69 C202 69 198 100 198 122 C198 155 211 177 228 177 C245 177 258 155 258 122 C258 100 254 69 228 69 Z"
      ]
    },

    calmo: {
      nome: "Calmo",
      descricao: "Olhos relaxados e tranquilos.",
      olhos: [
        "M56 126 Q92 145 128 126 Q120 151 92 152 Q64 151 56 126 Z",
        "M192 126 Q228 145 264 126 Q256 151 228 152 Q200 151 192 126 Z"
      ]
    },

    carinho: {
      nome: "Carinho",
      descricao: "Um olhar doce, suave e acolhedor.",
      olhos: [
        "M55 143 Q92 72 129 143 Q121 160 111 143 Q92 115 73 143 Q63 160 55 143 Z",
        "M191 143 Q228 72 265 143 Q257 160 247 143 Q228 115 209 143 Q199 160 191 143 Z"
      ]
    },

    sono: {
      nome: "Sono",
      descricao: "Olhos quase fechados, em descanso.",
      olhos: [
        "M56 132 Q92 141 128 132 Q124 147 92 149 Q60 147 56 132 Z",
        "M192 132 Q228 141 264 132 Q260 147 228 149 Q196 147 192 132 Z"
      ]
    },

    curioso: {
      nome: "Curioso",
      descricao: "Olhos atentos, procurando novidades.",
      olhos: [
        "M100 78 C79 78 72 99 72 122 C72 147 80 161 100 161 C120 161 128 147 128 122 C128 99 121 78 100 78 Z",
        "M232 91 C214 91 208 108 208 127 C208 146 214 158 232 158 C250 158 256 146 256 127 C256 108 250 91 232 91 Z"
      ]
    },

    animado: {
      nome: "Animado",
      descricao: "Olhos vibrantes e cheios de energia.",
      olhos: [
        "M92 70 L105 105 L138 119 L108 134 L92 173 L76 134 L46 119 L79 105 Z",
        "M228 70 L241 105 L274 119 L244 134 L228 173 L212 134 L182 119 L215 105 Z"
      ]
    }
  };

  expressoes.neutro = {
    nome: "Neutro", descricao: "Olhar em repouso.",
    olhos: [
      "M65 88 Q92 68 119 88 V148 Q92 168 65 148 Z",
      "M201 88 Q228 68 255 88 V148 Q228 168 201 148 Z"
    ]
  };
  expressoes.bravo = {
    nome: "Bravo", descricao: "Olhos inclinados para o centro.",
    olhos: [
      "M60 91 L126 117 Q124 154 94 154 Q62 151 60 91 Z",
      "M194 117 L260 91 Q258 151 226 154 Q196 154 194 117 Z"
    ]
  };
  expressoes.assustado = {
    ...expressoes.surpreso, nome: "Assustado", descricao: "Olhos arregalados.",
    olhos: [
      "M92 66 C60 66 59 105 63 133 C66 155 77 169 92 169 C107 169 118 155 121 133 C125 105 124 66 92 66 Z",
      "M228 66 C196 66 195 105 199 133 C202 155 213 169 228 169 C243 169 254 155 257 133 C261 105 260 66 228 66 Z"
    ]
  };

  expressoes.confuso = {
    nome: "Confuso",
    olhos: [expressoes.curioso.olhos[0], expressoes.calmo.olhos[1]]
  };
  expressoes.rindo = {
    nome: "Rindo",
    olhos: expressoes.feliz.olhos
  };

  window.BibouExpressoes = expressoes;
})();
