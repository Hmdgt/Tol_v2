from scraping_common import identidade, obter_chaves, obter_premios, formatar_premios, main

def extrair(soup):
    res = identidade(soup)
    chave, saida, _, _ = obter_chaves(soup, 5, 50, 2, 12)
    return {**res, "chave": chave, "ordem_saida": saida, "premios": obter_premios(soup, 13)}

def formatar(r):
    return formatar_premios(r, [f"Concurso: {r['concurso']}", f"Data: {r['data']}",
        f"Chave: {r['chave']}", f"Ordem de saída: {r['ordem_saida']}"])

if __name__ == "__main__":
    raise SystemExit(main("euromilhoes", "SCCartazResult/euroMilhoes", "euromilhoes",
        "euromilhoes_log.txt", extrair, formatar))
