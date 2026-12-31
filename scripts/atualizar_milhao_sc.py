import re
from scraping_common import identidade, linhas, exigir, contagem, obter_estatisticas, M1_CODIGO, M1_PREMIOS, main, valor_publicado

def extrair(soup):
    res = identidade(soup)
    codigos = linhas(soup, M1_CODIGO)
    premios = linhas(soup, M1_PREMIOS)
    exigir(len(codigos) == 1 and len(codigos[0]) == 3 and all(codigos[0]), "Tabela codigo/ordem incompleta")
    exigir(len(premios) == 1 and len(premios[0]) == 3 and all(premios[0]), "Tabela premios incompleta")
    nome, codigo, ordem = codigos[0]
    categoria, vencedores, valor = premios[0]
    exigir(nome == categoria and contagem(ordem) and contagem(vencedores), "Tabelas contraditorias")
    exigir(valor_publicado(valor) and "\ufffd" not in valor, "Valor do premio invalido")
    m = re.fullmatch(r"([A-Z]{3})\s*(\d{5})", codigo)
    exigir(m is not None, "Codigo vencedor invalido")
    estatisticas = obter_estatisticas(soup)
    nomes = {r["nome"] for r in estatisticas}
    exigir({"Receita ilíquida apostas", "Montante para prémios", "Nº de Registos", "Nº de Códigos atribuídos"} <= nomes,
           "Estatisticas obrigatorias incompletas")
    # Sem alterar o contrato: valor explícito conferido, mas não se inventa campo novo.
    print(f"M1lhao: ordem={ordem}; vencedores={vencedores}; valor publicado={valor}")
    return {**res, "codigo": f"{m.group(1)} {m.group(2)}", "premio_nome": nome,
            "vencedores": vencedores, "estatisticas": estatisticas}

def formatar(r):
    sep = "-" * 40
    out = [f"Concurso: {r['concurso']}", f"Data: {r['data']}", f"Código vencedor: {r['codigo']}",
           f"Vencedores: {r['vencedores']}", sep, "Estatísticas:"]
    out.extend(f"{e['nome']}: {e['valor']}" for e in r["estatisticas"])
    return "\n".join([*out, sep]) + "\n"

if __name__ == "__main__":
    raise SystemExit(main("milhao", "SCCartazResult/m1lhao", "milhao",
        "milhao_log.txt", extrair, formatar))
