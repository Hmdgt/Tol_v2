"""Infra-estrutura de scraping. Sem dependências da app Flutter."""
import argparse
import datetime as dt
import json
import os
import re
import tempfile
from pathlib import Path

BASE = "https://www.jogossantacasa.pt/web/"
INFORMACAO = "span.dataInfo"
CHAVES = "div.betMiddle.twocol.regPad ul.colums"
PREMIOS_TL = "div.stripped.betMiddle ul.colums"
PREMIOS_EU = "div.stripped.betMiddle.customfiveCol.regPad ul.colums"
M1_CODIGO = "div.stripped.betMiddle3.threecol.regPad ul:not(.colums)"
M1_PREMIOS = "div.stripped.betMiddle3.threecol.regPad ul.colums"
ESTATISTICAS = "div.betMiddle.twocol ul.noLine"

class DadosInvalidos(ValueError):
    pass

def texto(tag):
    return " ".join(tag.get_text(" ", strip=True).split())

def linhas(soup, seletor):
    return [[texto(li) for li in ul.find_all("li")] for ul in soup.select(seletor)]

def exigir(condicao, mensagem):
    if not condicao:
        raise DadosInvalidos(mensagem)

def sem_caracteres_invalidos(value):
    if isinstance(value, str):
        exigir("\ufffd" not in value, "Texto com caracteres de substituicao U+FFFD")
    elif isinstance(value, dict):
        for v in value.values():
            sem_caracteres_invalidos(v)
    elif isinstance(value, list):
        for v in value:
            sem_caracteres_invalidos(v)

def identidade(soup):
    info = soup.select_one(INFORMACAO)
    exigir(info is not None, "Concurso/data ausentes")
    t = texto(info)
    c = re.search(r"\b\d{3}/\d{4}\b", t)
    d = re.search(r"\b\d{2}/\d{2}/\d{4}\b", t)
    exigir(c and d, "Concurso/data invalidos")
    concurso, data = c.group(), d.group()
    dia = dt.datetime.strptime(data, "%d/%m/%Y").date()
    exigir(int(concurso[:3]) > 0 and dia.year == int(concurso[-4:]), "Concurso/data contraditorios")
    return {"concurso": concurso, "data": data}

def validar_chave(chave, n, max_n, especiais, max_e):
    p = chave.split("+")
    exigir(len(p) == 2, "Chave sem separador unico")
    exigir(all(re.fullmatch(r"\d{1,2}", v) for parte in p for v in parte.split()), "Chave nao numerica")
    numeros, esp = ([int(x) for x in parte.split()] for parte in p)
    exigir(len(numeros) == n and len(set(numeros)) == n and all(1 <= x <= max_n for x in numeros), "Numeros invalidos")
    exigir(len(esp) == especiais and len(set(esp)) == especiais and all(1 <= x <= max_e for x in esp), "Numeros especiais invalidos")
    return numeros, esp

def obter_chaves(soup, n, max_n, especiais, max_e):
    rows = linhas(soup, CHAVES)
    exigir(len(rows) == 1 and len(rows[0]) == 2, "Chaves ordenada/saida em falta ou ambiguas")
    ordenada, saida = rows[0]
    numeros, esp = validar_chave(ordenada, n, max_n, especiais, max_e)
    ns, es = validar_chave(saida, n, max_n, especiais, max_e)
    exigir(sorted(numeros) == sorted(ns) and sorted(esp) == sorted(es), "Chaves contraditorias")
    return ordenada, saida, numeros, esp

def contagem(valor):
    return bool(re.fullmatch(r"(?:\d+|\d{1,3}(?:\.\d{3})+)", valor))

def valor_publicado(valor, totoloto=False):
    # Os formatos textuais são preservados; (1) é referência publicada, não zero.
    return (bool(re.search(r"€\s*[\d.]+(?:,\d{2})?", valor))
            or bool(re.fullmatch(r"\(\d+\)", valor))
            or (totoloto and "reembolso" in valor.casefold()))

def obter_premios(soup, total, totoloto=False):
    campos = ("premio", "descricao", "vencedores", "valor") if totoloto else ("premio", "descricao", "vencedores_pt", "vencedores_eu", "valor")
    rows = linhas(soup, PREMIOS_TL if totoloto else PREMIOS_EU)
    exigir(len(rows) == total, f"Premios incompletos/ambiguos: {len(rows)}/{total}")
    for i, row in enumerate(rows, 1):
        exigir(len(row) == len(campos) and all(row), "Linha de premio incompleta")
        if totoloto and i == total:
            exigir("sorte" in row[0].casefold(), "Categoria Numero da Sorte ausente")
        else:
            exigir(bool(re.match(rf"^{i}\.", row[0])), f"Categoria de premio inesperada: {row[0]}")
        exigir(all(contagem(v) for v in row[2:-1]), "Contagem de vencedores invalida")
        exigir(valor_publicado(row[-1], totoloto), "Valor do premio ausente ou nao reconhecido")
    return [dict(zip(campos, row)) for row in rows]

def obter_estatisticas(soup):
    rows = linhas(soup, ESTATISTICAS)
    exigir(all(len(row) == 2 and all(row) for row in rows), "Linha de estatistica incompleta")
    exigir(len({row[0] for row in rows}) == len(rows), "Estatisticas duplicadas")
    return [{"nome": row[0], "valor": row[1]} for row in rows]

def parse_html(html, parser):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    data = parser(soup)
    sem_caracteres_invalidos(data)
    return data

def obter_http(url, parser):
    import requests
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}, timeout=(5, 20))
    r.raise_for_status()
    # Respeitar o charset HTTP (ISO-8859-1 observado); não impor UTF-8.
    if not r.encoding:
        r.encoding = r.apparent_encoding
    print(f"HTTP {r.status_code} | charset={r.encoding} | {r.elapsed.total_seconds():.3f}s")
    return parse_html(r.text, parser)

def obter_selenium(url, parser):
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.common.exceptions import TimeoutException
    options = Options()
    options.add_argument("--headless")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.page_load_strategy = "eager"
    chrome = os.environ.get("CHROME_PATH")
    chromedriver = os.environ.get("CHROMEDRIVER_PATH")
    if chrome:
        options.binary_location = chrome
    # CI fornece o par compatível; execução local sem caminhos usa Selenium Manager.
    driver = None
    try:
        driver = webdriver.Chrome(options=options, service=Service(executable_path=chromedriver) if chromedriver else Service())
        driver.set_page_load_timeout(30)
        driver.set_script_timeout(20)
        print("Browser:", driver.capabilities.get("browserVersion", "?"))
        driver.get(url)
        ultima = [None]
        def pronto(d):
            try:
                return parse_html(d.page_source, parser)
            except DadosInvalidos as exc:
                ultima[0] = str(exc)
                return False
        try:
            return WebDriverWait(driver, 20, poll_frequency=1).until(pronto)
        except TimeoutException as exc:
            raise DadosInvalidos(f"DOM incompleto: {ultima[0]}") from exc
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception as exc:
                print(f"Aviso cleanup Selenium: {type(exc).__name__}: {exc}")

def obter_resultado(url, parser, metodo):
    opcoes = {"http": obter_http, "selenium": obter_selenium}
    erros = []
    for nome in (("http", "selenium") if metodo == "auto" else (metodo,)):
        try:
            print(f"Tentativa: {nome}")
            dados = opcoes[nome](url, parser)
            print(f"Extraccao validada: {nome}")
            return dados, nome
        except Exception as exc:
            msg = f"{nome}: {type(exc).__name__}: {exc}"
            print(msg)
            erros.append(msg)
    raise DadosInvalidos("Falha total: " + " | ".join(erros))

def ler_json(path, default):
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as f:
        return json.load(f)

def escrita_atomica(path, conteudo):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(conteudo)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def json_text(dados):
    return json.dumps(dados, indent=2, ensure_ascii=False)

def data_ordem(registo):
    return dt.datetime.strptime(registo["data"], "%d/%m/%Y").date(), registo["concurso"]

def actualizar(raiz, prefixo, resultado, formatar_txt):
    ano = resultado["concurso"].split("/")[1]
    pasta = raiz / "dados"
    anual = pasta / f"{prefixo}_{ano}.json"
    atual = pasta / f"{prefixo}_atual.json"
    txt = pasta / f"{prefixo}_{ano}.txt"
    dados = ler_json(anual, {ano: []})
    exigir(isinstance(dados, dict), "Historico anual invalido")
    lista = dados.get(ano, [])
    exigir(isinstance(lista, list) and all(isinstance(r, dict) for r in lista), "Lista anual invalida")
    ids = [r["concurso"] for r in lista]
    exigir(len(ids) == len(set(ids)), "Concursos duplicados no historico")
    anterior = next((r for r in lista if r["concurso"] == resultado["concurso"]), None)
    if anterior is not None:
        # Não perder campos históricos alheios à extracção actual.
        if "estatisticas" in anterior and "estatisticas" in resultado:
            antigos = {x["nome"] for x in anterior["estatisticas"]}
            novos = {x["nome"] for x in resultado["estatisticas"]}
            exigir(antigos <= novos, "Estatisticas existentes ausentes na nova extraccao")
        candidato = {**anterior, **resultado}
        novo = [candidato if r["concurso"] == resultado["concurso"] else r for r in lista]
        estado = "sem alteracao" if candidato == anterior else "corrigido"
    else:
        novo = [*lista, resultado]
        estado = "adicionado"
    novo.sort(key=lambda r: r["concurso"])
    dados[ano] = novo
    mais_recente_ano = max(novo, key=data_ordem)
    atual_anterior = ler_json(atual, None)
    mais_recente = mais_recente_ano
    if atual_anterior is not None and data_ordem(atual_anterior) > data_ordem(mais_recente):
        mais_recente = atual_anterior
    # Preparar todos os conteúdos e validar antes de tocar nos ficheiros.
    conteudos = [(anual, json_text(dados)), (txt, formatar_txt(mais_recente_ano)), (atual, json_text(mais_recente))]
    for path, conteudo in conteudos:
        if not path.exists() or path.read_text(encoding="utf-8") != conteudo:
            escrita_atomica(path, conteudo)
    return estado

def formatar_premios(registo, linhas_iniciais, totoloto=False):
    sep = "-" * 40
    out = [*linhas_iniciais, sep, "Prémios:"]
    for p in registo["premios"]:
        v = f"Vencedores: {p['vencedores']}" if totoloto else f"PT: {p['vencedores_pt']} | EU: {p['vencedores_eu']}"
        out.append(f"{p['premio']} - {p['descricao']} | {v} | Valor: {p['valor']}")
    return "\n".join([*out, sep]) + "\n"

def main(jogo, caminho, prefixo, log_nome, parser, formatar_txt):
    ap = argparse.ArgumentParser()
    ap.add_argument("--diagnostico", action="store_true", help="So leitura: nao escreve dados nem logs")
    ap.add_argument("--metodo", choices=("auto", "http", "selenium"), default="auto")
    args = ap.parse_args()
    raiz = Path(__file__).resolve().parent.parent
    try:
        resultado, metodo = obter_resultado(BASE + caminho, parser, args.metodo)
        if args.diagnostico:
            print(json_text(resultado))
            return 0
        estado = actualizar(raiz, prefixo, resultado, formatar_txt)
        msg = f"Concurso {resultado['concurso']}: {estado} ({metodo})"
        print(msg)
        path = raiz / "logs" / log_nome
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(f"[{dt.datetime.now():%Y-%m-%d %H:%M:%S}] [{jogo}] {msg}\n")
        return 0
    except Exception as exc:
        print(f"ERRO: {type(exc).__name__}: {exc}")
        return 1
