"""Validador visual do chat. Execute com a API virtual ativa e Microsoft Edge instalado."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.request import urlopen

from websockets.sync.client import connect


RESOLUCOES = ((1920, 1080), (1366, 768), (1024, 768), (768, 1024), (390, 844))
ORIGEM = "http://127.0.0.1:5002"


def verificar(socket, pasta):
    sequencia = 0

    def chamar(metodo, **parametros):
        nonlocal sequencia
        sequencia += 1
        socket.send(json.dumps({"id": sequencia, "method": metodo, "params": parametros}))
        while True:
            resposta = json.loads(socket.recv(timeout=10))
            if resposta.get("id") == sequencia:
                assert "error" not in resposta, resposta
                return resposta["result"]

    def js(expressao):
        resultado = chamar("Runtime.evaluate", expression=expressao, awaitPromise=True, returnByValue=True)
        assert "exceptionDetails" not in resultado, resultado
        return resultado["result"].get("value")

    def esperar(expressao):
        for _ in range(70):
            if js(expressao):
                return
            time.sleep(.1)
        raise AssertionError(expressao)

    def abrir(arquivo):
        resposta = chamar("Page.navigate", url=f"{ORIGEM}/site/html/{arquivo}")
        assert "errorText" not in resposta, resposta
        esperar(f"location.pathname.endsWith('/{arquivo}') && document.readyState === 'complete'")

    def captura(nome):
        if pasta:
            from base64 import b64decode
            dados = chamar("Page.captureScreenshot", format="png", captureBeyondViewport=False)["data"]
            (pasta / f"{nome}.png").write_bytes(b64decode(dados))

    chamar("Page.enable")
    for largura, altura in RESOLUCOES:
        chamar("Emulation.setDeviceMetricsOverride", width=largura, height=altura,
               deviceScaleFactor=1, mobile=largura <= 768)
        abrir("conversar.html")
        dimensoes = js("""(() => {
          const area = document.querySelector('.conversation-panel').getBoundingClientRect();
          const campo = document.querySelector('#formConversa').getBoundingClientRect();
          const pessoa = document.querySelector('#pessoaAtiva');
          return { largura: innerWidth, altura: innerHeight, pagina: document.documentElement.scrollWidth,
            chat: area.bottom, campo: campo.bottom, campoX: campo.right,
            seletor: !!pessoa.closest('.conversation-header') && pessoa.getBoundingClientRect().width > 0,
            cadastro: Array.from(pessoa.options).some(opcao => opcao.value === 'cadastrar') };
        })()""")
        assert dimensoes["largura"] == largura and dimensoes["altura"] == altura, dimensoes
        assert dimensoes["pagina"] <= largura + 1, dimensoes
        assert dimensoes["campo"] <= dimensoes["chat"] <= altura, dimensoes
        assert dimensoes["campoX"] <= largura and dimensoes["seletor"] and dimensoes["cadastro"], dimensoes
        captura(f"chat-{largura}x{altura}")

        if largura <= 900:
            js("document.getElementById('menuToggle').click()")
            esperar("""(() => {
              const r = document.querySelector('.sidebar').getBoundingClientRect();
              return r.left >= -1 && r.right <= innerWidth && r.bottom <= innerHeight + 1;
            })()""")
            js("document.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape'}))")
            js("document.getElementById('abrirPainelConversa').click()")
            esperar("document.getElementById('abrirPainelConversa').getAttribute('aria-expanded') === 'true'")
            assert js("getComputedStyle(document.querySelector('.sidebar')).visibility === 'hidden'")
        assert js("Array.from(document.querySelectorAll('.voz-config details')).every(painel => !painel.open)")
        js("""(() => {
          document.querySelectorAll('.voz-config details').forEach(item => { item.open = true; });
          for (const id of ['vozBibou', 'entradaVoz', 'pessoaAtiva']) {
            const select = document.getElementById(id);
            select.append(new Option('Dispositivo ou nome longo '.repeat(20), 'teste', true, true));
          }
          const log = document.getElementById('mensagens');
          log.replaceChildren();
          Array.from({length: 40}, (_, i) => {
            const msg = document.createElement('p');
            msg.textContent = 'Mensagem ' + i + ' ' + 'a'.repeat(500);
            msg.style.overflowWrap = 'anywhere';
            log.append(msg);
          });
        })()""")
        resultado = js("""(() => {
          const painel = document.querySelector('.conversation-aside');
          const log = document.querySelector('.conversation-messages');
          const card = document.querySelector('.voz-config').getBoundingClientRect();
          const controles = Array.from(document.querySelectorAll('.voz-config button, .voz-config select, .voz-config input, .voz-config meter'));
          log.scrollTop = 80;
          const logAntes = log.scrollTop;
          painel.scrollTop = 140;
          return { pagina: document.documentElement.scrollWidth,
            painel: painel.scrollWidth <= painel.clientWidth + 1,
            controles: controles.every(item => {
              const r = item.getBoundingClientRect();
              return r.left >= card.left - 1 && r.right <= card.right + 1;
            }),
            historico: logAntes > 0 && log.scrollTop === logAntes && log.scrollWidth <= log.clientWidth + 1,
            painelRola: painel.scrollTop > 0 && window.scrollY === 0 };
        })()""")
        assert resultado["pagina"] <= largura + 1 and all(v for k, v in resultado.items() if k != "pagina"), resultado
        if largura in (1366, 390):
            js("""document.getElementById('tituloVoz').scrollIntoView({block:'start'});""")
            captura(f"voz-{largura}x{altura}")
        if largura <= 900:
            js("document.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape'}))")
            esperar("document.getElementById('abrirPainelConversa').getAttribute('aria-expanded') === 'false'")
        print(f"{largura}x{altura}: chat, menu, controles e rolagens OK", flush=True)

    assert js("""Promise.all(['dashboard','conversar','controle','expressoes','memoria','pessoas','sensores','configuracoes']
      .map(async pagina => {
        const html = await fetch(pagina + '.html').then(r => r.text());
        const doc = new DOMParser().parseFromString(html, 'text/html');
        const memoria = doc.querySelector('.sidebar nav a[href="memoria.html"]');
        return memoria?.nextElementSibling?.getAttribute('href') === 'pessoas.html';
      })).then(resultados => resultados.every(Boolean))""")
    js("""(() => {
      const pessoa = document.getElementById('pessoaAtiva');
      pessoa.value = 'cadastrar';
      pessoa.dispatchEvent(new Event('change'));
    })()""")
    esperar("location.pathname.endsWith('/pessoas.html') && location.search === '?novo=1' && document.activeElement.id === 'nomePessoa'")
    print("Menus laterais e atalho para cadastro OK", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capturas", type=Path)
    args = parser.parse_args()
    if args.capturas:
        args.capturas.mkdir(parents=True, exist_ok=True)
    with urlopen(f"{ORIGEM}/api/status", timeout=5) as resposta:
        assert json.load(resposta)["modo"] == "virtual"
    edge = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe"
    perfil = Path(tempfile.mkdtemp(prefix="bibou-edge-layout-"))
    navegador = subprocess.Popen([
        str(edge), "--headless=new", "--no-first-run", "--disable-gpu",
        "--disable-background-networking", "--no-proxy-server",
        "--remote-debugging-port=0", f"--user-data-dir={perfil}", "about:blank"
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        porta_arquivo = perfil / "DevToolsActivePort"
        for _ in range(100):
            if porta_arquivo.is_file():
                break
            if navegador.poll() is not None:
                raise RuntimeError(f"Edge finalizou com código {navegador.returncode}.")
            time.sleep(.1)
        porta = porta_arquivo.read_text().splitlines()[0]
        with urlopen(f"http://127.0.0.1:{porta}/json/list", timeout=5) as resposta:
            alvos = json.load(resposta)
        alvo = next(item for item in alvos if item["type"] == "page")
        with connect(alvo["webSocketDebuggerUrl"], open_timeout=5) as socket:
            verificar(socket, args.capturas)
    finally:
        if navegador.poll() is None:
            navegador.terminate()
            navegador.wait(timeout=5)


if __name__ == "__main__":
    main()
