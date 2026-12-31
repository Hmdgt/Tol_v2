from scraping_common import identidade, obter_chaves, obter_premios, formatar_premios, main

def extrair(soup):
    res = identidade(soup)
    _, _, numeros, especial = obter_chaves(soup, 5, 49, 1, 13)
    return {**res, "numeros": numeros, "especial": especial[0],
            "premios": obter_premios(soup, 6, totoloto=True)}

def formatar(r):
    return formatar_premios(r, [f"Concurso: {r['concurso']}", f"Data: {r['data']}",
        f"Números: {' '.join(map(str, r['numeros']))}", f"Especial: {r['especial']}"], totoloto=True)

if __name__ == "__main__":
    raise SystemExit(main("totoloto", "SCCartazResult/totolotoNew", "totoloto_sc",
        "totoloto_sc_log.txt", extrair, formatar))
