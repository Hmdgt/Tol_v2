"""Ajusta apenas crons com marcador explícito, preservando o restante YAML."""
import argparse
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode

WORKFLOWS_DIR = Path(__file__).resolve().parent.parent / ".github" / "workflows"
MARKER = re.compile(r"(?m)^[ \t]*# horario:[ \t]*(inverno|verao)[ \t]*(?=\r?$)")
MARKER_ANY = re.compile(r"(?mi)^[ \t]*# horario:")

def detectar_modo(agora=None):
    lisboa = ZoneInfo("Europe/Lisbon")
    agora = datetime.now(lisboa) if agora is None else agora.astimezone(lisboa)
    return "verao" if agora.dst().total_seconds() else "inverno"

def membro(node, nome):
    if not isinstance(node, MappingNode):
        raise ValueError(f"Esperava mapping YAML: {nome}")
    matches = [v for k, v in node.value if isinstance(k, ScalarNode) and k.value == nome]
    if len(matches) > 1:
        raise ValueError(f"Chave YAML duplicada: {nome}")
    return matches[0] if matches else None

def preparar(texto, modo):
    if modo not in ("inverno", "verao"):
        raise ValueError("Modo invalido")
    node = yaml.compose(texto, Loader=yaml.SafeLoader)
    on = membro(node, "on")
    schedule = membro(on, "schedule") if isinstance(on, MappingNode) else None
    markers = list(MARKER.finditer(texto))
    if not markers:
        if MARKER_ANY.search(texto):
            raise ValueError("Marcador horario invalido; nao alterar por suposicao")
        return texto, "sem marcador; ignorado"
    if len(markers) != 1 or len(MARKER_ANY.findall(texto)) != 1:
        raise ValueError("Marcadores horario duplicados")
    if not isinstance(schedule, SequenceNode) or not schedule.value:
        raise ValueError("Workflow marcado sem schedule valido")
    atual = markers[0].group(1)
    if atual == modo:
        return texto, "sem alteracao"
    delta = -1 if modo == "verao" else 1
    edicoes = []
    for item in schedule.value:
        if membro(item, "timezone") is not None:
            raise ValueError("Cron com timezone proprio; evitar ajuste duplo")
        cron = membro(item, "cron")
        if not isinstance(cron, ScalarNode) or cron.style not in (None, "'", '"'):
            raise ValueError("Cron ausente ou nao suportado")
        partes = cron.value.split()
        if len(partes) != 5 or not re.fullmatch(r"\d{1,2}", partes[1]):
            raise ValueError(f"Cron sem hora fixa: {cron.value}")
        hora = int(partes[1])
        nova = hora + delta
        if not (0 <= hora <= 23 and 0 <= nova <= 23):
            raise ValueError(f"Cron cruza meia-noite; rever dia/data: {cron.value}")
        a, b = cron.start_mark.index, cron.end_mark.index
        raw = texto[a:b]
        m = re.fullmatch(r"(?P<q>['\"]?)(?P<min>\S+?)(?P<sep>[ \t]+)(?P<hora>\d{1,2})(?P<rest>[ \t]+[^\r\n]+?)(?P=q)", raw)
        if not m or int(m.group("hora")) != hora:
            raise ValueError(f"Formato cron nao suportado: {raw}")
        ini, fim = a + m.start("hora"), a + m.end("hora")
        edicoes.append((ini, fim, str(nova)))
    edicoes.append((markers[0].start(1), markers[0].end(1), modo))
    novo = texto
    for a, b, val in sorted(edicoes, reverse=True):
        novo = novo[:a] + val + novo[b:]
    # Confirmar estrutura YAML e mudanças confinadas aos crons.
    orig = yaml.safe_load(texto)
    fim = yaml.safe_load(novo)
    def schedules(d):
        return d.get("on", d.get(True))["schedule"]
    for a, b in zip(schedules(orig), schedules(fim)):
        campos = a["cron"].split()
        campos[1] = str(int(campos[1]) + delta)
        if b["cron"].split() != campos:
            raise ValueError("Ajuste cron inesperado")
        a["cron"] = b["cron"]
    if orig != fim:
        raise ValueError("Alteracao YAML fora de schedule")
    return novo, f"{atual} -> {modo}"

def escrever(path, texto):
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(texto)
        os.chmod(temp, path.stat().st_mode & 0o777)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def atualizar(pasta, modo, diagnostico=False):
    planos = []
    for path in sorted(Path(pasta).iterdir()):
        if path.suffix not in (".yml", ".yaml") or path.name == "atualiza_horario.yml":
            continue
        with path.open(encoding="utf-8", newline="") as f:
            original = f.read()
        novo, estado = preparar(original, modo)
        print(f"{path.name}: {estado}")
        if novo != original:
            planos.append((path, novo))
    # Todos os ficheiros validados antes da escrita; erro dá exit != 0.
    if not diagnostico:
        for path, novo in planos:
            escrever(path, novo)
    print(f"{len(planos)} alteracoes {'previstas (sem escrita)' if diagnostico else 'aplicadas'}")
    return len(planos)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--diagnostico", action="store_true")
    parser.add_argument("--modo", choices=("inverno", "verao"))
    args = parser.parse_args()
    if args.modo and not args.diagnostico:
        parser.error("--modo so permitido com --diagnostico")
    atualizar(WORKFLOWS_DIR, args.modo or detectar_modo(), args.diagnostico)

if __name__ == "__main__":
    main()
