"""Gera site/consulta-ncm.html (versão para habeis.net) a partir de docs/index.html.

Uso: python -X utf8 scripts/gerar_pagina_site.py
A versão do site lê os dados do GitHub Pages, que o robô atualiza todo dia.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
s = (RAIZ / "docs" / "index.html").read_text(encoding="utf-8")
CAB = """<title>Consulta NCM, CEST e Reforma Tributária | Hábeis Soluções</title>
<meta name="description" content="Consulte grátis o NCM ou a descrição do produto e veja CEST, substituição tributária em MG, PIS/COFINS monofásico e o tratamento do IBS/CBS na Reforma Tributária. Tabelas oficiais atualizadas todo dia.">
<link rel="canonical" href="https://www.habeis.net/reforma-tributaria/consulta-ncm.html">
<script>window.DADOS_URL='https://habeisolucoes.github.io/consulta-tributaria/dados.json'</script>"""
assert "<title>Consulta tributária Hábeis</title>" in s
(RAIZ / "site").mkdir(exist_ok=True)
(RAIZ / "site" / "consulta-ncm.html").write_text(s.replace("<title>Consulta tributária Hábeis</title>", CAB, 1), encoding="utf-8")
print("gravado site/consulta-ncm.html")
