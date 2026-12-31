from scraping_common import identidade, obter_chaves, obter_premios, formatar_premios, main

def extrair(soup):
    res = identidade(soup)
    chave, saida, numeros, dream = obter_chaves(soup, 6, 40, 1, 5)
    return {**res, "chave_ordenada": chave, "chave_saida": saida,
            "numeros": [f"{n:02d}" for n in numeros], "dream": chave.split("+")[1].strip(),
            "premios": obter_premios(soup, 6)}

def formatar(r):
    return formatar_premios(r, [f"Concurso: {r['concurso']}", f"Data: {r['data']}",
        f"Chave: {r['chave_ordenada']}", f"Ordem de saída: {r['chave_saida']}",
        f"Números: {' '.join(r['numeros'])}", f"Dream: {r['dream']}"])

if __name__ == "__main__":
    raise SystemExit(main("eurodreams", "ResultsBoard/EuroDreams", "eurodreams",
        "eurodreams_log.txt", extrair, formatar))
