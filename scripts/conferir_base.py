"""Confere docs/dados.json antes de publicar. Sai com erro se algo estiver fora do esperado.

Uso: python -X utf8 scripts/conferir_base.py
Os casos abaixo são fatos conferidos nas fontes oficiais em 2026-12-13. Se uma lei mudar um deles,
o robô para de publicar e avisa: aí uma pessoa confere a mudança e ajusta o caso aqui.
"""

import json
import sys
from pathlib import Path

D = json.loads((Path(__file__).resolve().parent.parent / "docs" / "dados.json").read_text(encoding="utf-8"))
ANT = D["antigos"]
erros = []


def bate(n, p):
    return bool(p) and (n.startswith(p) or (p in ANT and n.startswith(ANT[p])))


def cests(n):
    return {r[0] for r in D["cest"] if any(bate(n, p) for p in r[1])}


def mono(n):
    s = any(any(bate(n, p) for p in r[3]) and not any(n.startswith(e) for e in r[4]) for r in D["mono"]["sped"])
    return s or any(bate(n, p) for p, _ in D["mono"]["autopecas1"]) or any(bate(n, p) for p, _ in D["mono"]["autopecas2"])


def reforma(n):
    return {r[1] for r in D["reforma"]["ncm"] if bate(n, r[0]) and not any(n.startswith(e) for e in r[2])}


def seletivo(n):
    return any(bate(n, p) for p in D["reforma"]["seletivo"])


def st(c):
    v = D["mg"]["st"].get(c)
    return v[2] if v else None


def checa(cond, msg):
    if not cond:
        erros.append(msg)


# tamanho mínimo das tabelas (uma fonte que vier vazia ou pela metade derruba a publicação)
checa(sum(1 for c in D["ncm"] if len(c) == 8) > 10000, "NCM: menos de 10 mil códigos")
checa(len(D["cest"]) > 1000, "CEST: menos de 1000 itens")
checa(len(D["mg"]["st"]) > 950, "ST MG: menos de 950 itens")
checa(len(D["mono"]["sped"]) > 50, "Monofásico: menos de 50 linhas")
checa(len(D["reforma"]["ncm"]) > 800, "Reforma: menos de 800 vínculos NCM")
checa(len(D["semPar"]) <= 5, f"Muitos NCMs das listas oficiais sem correspondência: {D['semPar']}")

# casos conhecidos
casos = [
    # ncm,      cest esperado, ST em MG,      monofásico, cClassTrib esperado, seletivo
    ("23091000", "22.001.00", "st", False, None, False),  # ração pet
    ("22030000", "03.021.00", "st", True, None, True),  # cerveja de malte
    ("33051000", "20.017.00", "st", True, None, False),  # xampu
    ("68138110", "01.014.00", "st", True, None, False),  # pastilha de freio
    ("10063021", None, None, False, "200003", False),  # arroz: cesta básica
    ("11010010", "17.044.00", "inaplicavel", False, "200003", False),  # farinha de trigo: sem ST em MG
    ("09012100", "17.096.00", "inaplicavel", False, "200003", False),  # café torrado: sem ST em MG
    ("30049099", "13.001.00", "st", True, None, False),  # medicamento
    ("22029900", None, None, True, None, None),  # energético (lista oficial usa código antigo 2202.90.00)
    ("40111000", "16.001.00", "st", True, None, False),  # pneu
    ("49019900", None, None, False, None, False),  # livro
    ("24022000", None, None, None, None, True),  # cigarro
]
for n, cest, situacao, mono_esp, cclass, sel in casos:
    cs = cests(n)
    if cest:
        checa(cest in cs, f"{n}: esperava CEST {cest}, veio {sorted(cs)}")
        checa(st(cest) == situacao, f"{n}: CEST {cest} esperava ST '{situacao}', veio '{st(cest)}'")
    elif cest is None and situacao is None and n in ("10063021", "49019900"):
        comuns = {c for c in cs if not c.startswith("28.")}  # 28.x = só venda porta a porta
        checa(not comuns, f"{n}: não esperava CEST, veio {sorted(comuns)}")
    if mono_esp is not None:
        checa(mono(n) == mono_esp, f"{n}: monofásico esperado {mono_esp}, veio {mono(n)}")
    if cclass:
        checa(cclass in reforma(n), f"{n}: esperava cClassTrib {cclass}, veio {sorted(reforma(n))}")
    if sel is not None:
        checa(seletivo(n) == sel, f"{n}: Imposto Seletivo esperado {sel}, veio {seletivo(n)}")

if erros:
    print("CONFERÊNCIA FALHOU:")
    for e in erros:
        print(" -", e)
    sys.exit(1)
print(f"Conferência ok: {len(casos)} casos conhecidos e tamanhos das tabelas.")
