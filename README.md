# BIBOU OS

O BIBOU é um robô companheiro virtual. Este repositório executa o cérebro e o ESP32 simulado em um computador local. Rodas, gestos, obstáculos, bateria e recarga são estados do simulador.

## Iniciar no Windows

Instale Python e, para a suíte JavaScript, Node.js. Em um ambiente Python novo, as dependências do cérebro são `Flask`, `Flask-Cors`, `python-dotenv` e `google-genai`:

```powershell
python -m pip install Flask Flask-Cors python-dotenv google-genai
python -B -m cerebro.api
```

Para iniciar com recuperação automática, use `python -B -m cerebro` em vez do comando direto. O terminal mostra o endereço e **Ctrl+C** encerra a sessão. O supervisor só monitora e encerra o processo que iniciou. Uma porta ocupada é reportada sem interromper o processo existente. Depois da tolerância de inicialização, três verificações consecutivas malsucedidas provocam reinício, limitado a três em cinco minutos.

Abra [BIBOU OS](http://127.0.0.1:5002/). A API escuta apenas em loopback. Se definir `PORTA_API`, use a mesma porta para abrir o site, o rosto externo e o terminal. Para conversar pelo terminal depois de iniciar a API:

```powershell
python -B -m cerebro.main
```

Se a porta estiver ocupada, identifique o processo que a utiliza e encerre a instância antiga pelo terminal em que foi iniciada. As páginas autenticadas exigem a origem do servidor Flask, inclusive a porta, para reutilizar a sessão. Em `/api/status`, confira `versao`, `protocolo`, `instancia`, `iniciado_em` em UTC e `codigo_atual`. A inicialização também imprime a versão e o identificador. Se os arquivos do cérebro mudarem durante a execução, a API sinaliza a necessidade de reinício e o site avisa sobre o servidor desatualizado. A parada virtual e o logout continuam disponíveis.

### Operação diária e diagnóstico

Em **Configurações → Diagnóstico do BIBOU**, clique em **Atualizar diagnóstico**. A central mostra a versão, instância, tempo de inicialização, conexão do simulador, watchdog, SQLite e estado dos serviços opcionais. A indicação de configuração do Piper ou do Ollama ainda requer um teste de síntese ou geração para comprovar disponibilidade.

O modo padrão é **usuário**. Para exibir os eventos operacionais e liberar a verificação completa do SQLite em modo somente leitura, inicie com `BIBOU_MODO=desenvolvedor`. No PowerShell use `$env:BIBOU_MODO = 'desenvolvedor'`. Em bash use `BIBOU_MODO=desenvolvedor python -B -m cerebro`. O modo desenvolvedor mantém as verificações de sessão, origem e consentimento.

A API e o supervisor escrevem logs separados em `.privado` dentro da pasta de dados. Cada arquivo roda com limite de 512 KB e até três arquivos anteriores. Os registros operacionais incluem inicialização, encerramento, reinício e categorias de falha. Mensagens de conversa, chaves e valores de formulários ficam fora desses arquivos. Em Memória, a exportação, o backup e a restauração continuam limitados à conta autorizada.

Use `BIBOU_DADOS_DIR` para manter SQLite, backups e logs em uma pasta local gravável fora do código. Para testar uma instalação isolada, indique uma pasta nova e use perfis fictícios. Para mover dados existentes, encerre o BIBOU, preserve uma cópia e copie o SQLite e os backups para o destino antes de mudar a variável. O diretório padrão do SQLite continua `cerebro/`. A localização da memória JSON legada permanece a documentada abaixo.

## Arquitetura e uso

- `cerebro/` recebe mensagens, resolve intenções localmente, consulta memória autorizada e usa Gemini quando disponível e necessário. O SQLite mantém contas, sessões, perfis e registros por conta.
- `esp32/` mantém o estado virtual. Controle, Sensores e Energia exibem esse estado e permitem exercitar os comandos, a autonomia, a parada e a recarga.
- `bibo-os/site/` contém as páginas do BIBOU OS. Início e Dashboard mostram o estado. Pessoas e Memória gerenciam perfil, propostas, consentimento, registros e backup. Configurações inclui conexão virtual e voz.
- Em **Expressões**, visualize o rosto virtual interno. Abra **Rosto virtual externo** ou `/rosto/` em outra aba ou janela da mesma origem. As duas visualizações usam `/api/rosto` e compartilham o estado do mesmo ESP32 simulado. Quando a API cai, o rosto externo indica a prévia local e permite experimentar expressões até a conexão voltar.

## Gemini e funcionamento offline

Por padrão, o aplicativo usa `gemini-3.5-flash-lite`. Use `BIBOU_MODELO_GEMINI` para selecionar um modelo disponível no seu projeto. Uma chave do Gemini Developer API pode ser fornecida em `GEMINI_API_KEY` ou no arquivo `.env` local, ignorado pelo Git. Configure o projeto no plano gratuito antes de ativar a API. Limites e disponibilidade dependem do modelo, do projeto e da região. Consulte a [página de preços do Gemini](https://ai.google.dev/gemini-api/docs/pricing) e os [limites de uso](https://ai.google.dev/gemini-api/docs/rate-limits).

Para simular sem enviar consultas externas, inclusive quando já existe uma chave:

```powershell
$env:BIBOU_IA_ONLINE = '0'
python -B -m cerebro.api
```

O cérebro mantém conversa social, consultas a memórias, comandos e respostas operacionais locais. Em perguntas que o processamento local não consegue resolver, explica a limitação. A tela Conversar distingue timeout, conexão, cota, autenticação, modelo e indisponibilidade. O cérebro faz uma única nova tentativa após falha rápida de conexão, sem repetir timeouts ou requisições que tenham recebido uma resposta HTTP. A integração respeita a pausa informada pelo serviço. O endpoint `/api/status` informa o identificador da instância, a última classificação, o tempo da consulta e o total de tentativas. Esses campos permitem verificar se a página está ligada à versão atual e diagnosticar falhas sem imprimir a chave. `gemini.consultas_recentes` retém em memória até 12 resultados da instância atual com horário UTC, classificação, tempo e tentativas. Mensagens e credenciais ficam fora desse diagnóstico. O histórico e as memórias individuais ficam no BIBOU OS. Em Conversar, a opção de compartilhamento envia ao Gemini apenas o campo de preferências cadastrado, depois de filtrar dados sensíveis. A opção é desligada ao trocar de perfil ou conta.

Como redundância opcional, defina `BIBOU_OLLAMA_MODELO` com o nome de um modelo de texto já instalado no Ollama local. O BIBOU usa apenas `127.0.0.1:11434`, sem proxy, redirecionamento ou download automático de modelo. Quando a lógica local e o Gemini não respondem, perguntas de conhecimento geral elegíveis seguem para o modelo com limite de resposta e timeout de quatro segundos por operação de rede. O histórico, o perfil e a memória do SQLite ficam fora da requisição. Se o serviço falhar, a resposta de contingência continua disponível. A integração foi verificada com mocks. [API de geração do Ollama](https://docs.ollama.com/api/generate)

Voz usa a Web Speech API. O reconhecimento pode depender de internet. O microfone só é aberto por uma ação do usuário e o aplicativo não grava áudio em disco. A síntese automática prefere vozes locais em pt-BR. Se selecionar uma voz online, o texto poderá ser processado pelo serviço do navegador. As preferências ficam no navegador por conta ou perfil. A qualidade sonora, o timbre e a disponibilidade variam com o navegador, o sistema e as vozes instaladas. O chat digitado continua disponível sem serviços de voz.

### Comparar vozes

Em **Conversar → Configurações de Voz → Voz do BIBOU**, ou na página **Configurações**, escolha A, B ou C e clique em **Ouvir demonstração**. A frase é idêntica nos três perfis e a escolha fica salva para a conta ou perfil em uso. O seletor **Voz disponível** permite escolher um timbre específico em pt-BR.

| Perfil | Ponto de partida |
|---|---|
| A — Fofo e alegre | Ritmo mais vivo, leve elevação do tom e preferência por voz natural |
| B — Pequeno robô simpático | Ritmo moderado, tom ligeiramente mais agudo e preferência por voz masculina |
| C — Natural e expressivo | Ritmo próximo da fala comum, tom próximo ao original e preferência por voz natural |

O aplicativo usa as vozes disponíveis no navegador. Os três perfis são combinações de voz, ritmo e tom. Quando o dispositivo oferece uma única voz pt-BR, o timbre depende dessa voz. A API de voz remove marcações antes de sintetizar e oferece `configurarMotorSintese(motor)` para integrar um mecanismo futuro. O adaptador implementa `iniciar({ texto, ajustes, iniciou, terminou, falhou })` e `cancelar()`. Se falhar antes de iniciar a fala, o aplicativo tenta a Web Speech API.

**Alternativas neurais locais avaliadas**

| Motor | Windows e dependências | Armazenamento, licença e perfil de uso |
|---|---|---|
| Piper | Execução local em CPU com ONNX. O PyPI oferece pacote Windows x86-64 com ABI estável do CPython. A combinação de dependências com Python 3.14 ainda precisaria ser testada. | Faber pt-BR tem cerca de 63 MB. O motor atual usa GPL-3.0-or-later. A distribuição de uma voz deve seguir sua ficha e as obrigações da voz-base. É um candidato para testar menor custo de execução, com timbre fixo por modelo. |
| Kokoro ONNX | Execução em CPU com ONNX Runtime e fonemização eSpeak. O pacote `kokoro-onnx` consultado aceita Python anterior a 3.14, portanto requer ambiente separado nesta máquina. | A versão quantizada do modelo tem cerca de 88 MB, além dos vetores de voz e dependências. O wrapper é MIT e o modelo Kokoro-82M é Apache-2.0. Tem opções masculinas em pt-BR e permite comparar prosódias e timbres. |

As estimativas acima são de armazenamento do modelo. RAM, latência da primeira fala e tempo por frase precisam ser medidos nesta máquina. Nenhum modelo neural foi instalado durante a implementação. Para usar o adaptador Piper, o Python que inicia o BIBOU precisa ter `piper-tts` com o módulo `piper_tts` (versão 1.9 ou posterior) em um ambiente autorizado. Defina `BIBOU_PIPER_MODELO` com o caminho absoluto de um modelo pt-BR já instalado, com seu arquivo `.onnx.json` correspondente, e marque **Preferir Piper local, se configurado**. O BIBOU usa apenas modelos já disponíveis. A síntese usa a pronúncia Bibo e mantém a grafia BIBOU na interface. O WAV fica em memória e é entregue pela API local. Uma síntese indisponível, ocupada, extensa ou lenta recorre à voz do navegador. O Piper usa velocidade, volume e parâmetros de prosódia dos estilos A/B/C. O ajuste de tom e a lista de vozes do sistema são usados pela Web Speech API. [Pacote Windows do Piper](https://pypi.org/project/piper-tts/) · [Licença do motor Piper](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md) · [Modelo Faber](https://huggingface.co/rhasspy/piper-voices/tree/main/pt/pt_BR/faber/medium) · [Dependências do Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx/blob/main/pyproject.toml) · [Modelos Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx/releases)

## Memória legada e dados privados

O arquivo rastreado `cerebro/dados_memoria.json` contém memória legada. O leitor o usa como compatibilidade enquanto o arquivo privado não existir. Novas gravações do leitor legado vão para `cerebro/.privado/dados_memoria.json`, com substituição atômica. O SQLite, as cópias de segurança e a pasta privada são ignorados pelo Git. Em Windows, a proteção local depende das permissões do perfil e da pasta.

Para migrar explicitamente, faça uma cópia local protegida, feche os processos que possam gravar e copie o JSON legado para `cerebro/.privado/dados_memoria.json` somente se ainda não existir um arquivo nessa pasta. Valide a cópia localmente, sem imprimir valores nem sobrescrever um arquivo privado com registros mais recentes. A remoção do caminho rastreado deve ser decidida pelo responsável pelos dados em uma mudança separada. A remoção em uma revisão futura conserva as antigas no histórico do Git.

## Verificação

```powershell
python -B -m unittest discover -s tests
node --test --test-isolation=none (Get-ChildItem tests -Filter *.test.cjs).FullName
git diff --check
```

Para a validação manual final, use um banco de teste e contas fictícias.

1. Abra Dashboard, Conversar, Controle, Expressões, Pessoas, Memória, Sensores e Configurações. Confira a navegação e a origem da API.
2. Com Gemini desligado, experimente “estou bem e você?” e “tenho uma notícia”. Confirme uma memória de teste, corrija o fato e troque de conta. Limpe a conversa durante uma resposta.
3. Abra o rosto virtual externo ao lado do interno. Mude a expressão e a direção em cada um. Interrompa o simulador e verifique a indicação de desconexão.
4. Em Controle, teste movimentos, dança e parada. Em Sensores e Energia, simule obstáculo, bateria baixa, retorno, recarga e saída da base.
5. Para validar voz em uma sessão autorizada, teste permissão negada, palavra de ativação, reprodução, interrupção e troca de perfil. Avalie o som real separadamente dos testes com mocks.
6. Use uma pasta de dados descartável para validar recuperação. Inicie pelo supervisor, encerre apenas o processo filho fictício e confira o novo identificador em `/api/status`. Depois encerre com Ctrl+C e confira os logs e a liberação da porta.
7. Em modo desenvolvedor, rode a verificação completa, gere um backup de uma conta fictícia e valide a restauração. Preserve os arquivos reais.
8. Para validar Gemini ao vivo, confirme o plano gratuito e use apenas textos fictícios. Faça uma consulta por vez. Compare o resultado com o indicador de estado e respeite a pausa de contingência.

## Retomada da versão 7.1.0

- No Windows, instale Python e execute `python -m pip install Flask Flask-Cors python-dotenv google-genai` na raiz do projeto. Use uma versão recente do Node.js para a suíte JavaScript. Para o validador visual opcional, instale `websockets` no mesmo Python e tenha o Microsoft Edge disponível.
- Inicie com `python -B -m cerebro`, abra http://127.0.0.1:5002/ e encerre pelo terminal com Ctrl+C.
- Para usar o Piper aprovado no estilo B, instale `piper-tts==1.9.0` e `onnxruntime==1.32.0` no Python que inicia o BIBOU. Configure `BIBOU_PIPER_MODELO` para o caminho absoluto da cópia local de `pt_BR-faber-medium.onnx`, com a ficha `.onnx.json` correspondente. Ative o Piper nas configurações de voz. Esses arquivos de voz são dependências locais.
- Na última rodada concluída, passaram 168 testes Python, 64 JavaScript e a validação no Edge em cinco resoluções. O fluxo offline de preferências e memórias foi conferido com perfis fictícios, incluindo confirmação, correção e isolamento.
- **Pendente** — confirmar o plano gratuito e a cota de geração do projeto no Google AI Studio antes do teste ao vivo de uma resposta do Gemini. Os metadados do modelo e a contagem gratuita de tokens funcionaram. Verifique também a permissão do microfone no navegador do computador de destino. A voz estilo B e a pronúncia Bibo já foram aprovadas na validação manual.
- No computador de destino, configure a chave no ambiente ou em um `.env` local. Perfis do navegador, bancos privados e backups exigem uma cópia local autorizada caso precisem ser migrados. Mantenha esses dados fora do Git.
