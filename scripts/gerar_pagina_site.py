"""Gera site/consulta-ncm.html (versão para habeis.net) a partir de docs/index.html.

Uso: python -X utf8 scripts/gerar_pagina_site.py
A versão do site lê os dados do GitHub Pages, que o robô atualiza todo dia.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
s = (RAIZ / "docs" / "index.html").read_text(encoding="utf-8")
CAB = """<title>Consulta NCM, CEST e Reforma Tributária | Hábeis Soluções</title>
<meta name="description" content="Consulte grátis o NCM ou o nome do produto e veja CEST, substituição tributária em MG, PIS/COFINS e IBS/CBS. Tabelas oficiais conferidas todo dia.">
<link rel="canonical" href="https://www.habeis.net/reforma-tributaria/consulta-ncm.html">
<meta property="og:title" content="Consulte a tributação do seu produto – Hábeis Soluções">
<meta property="og:description" content="Digite o NCM ou o nome do produto e veja CEST, ST em MG, PIS/COFINS monofásico e o IBS/CBS da Reforma. Grátis, com tabelas oficiais.">
<meta property="og:url" content="https://www.habeis.net/reforma-tributaria/consulta-ncm.html">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Hábeis Soluções">
<meta property="og:locale" content="pt_BR">
<meta property="og:image" content="https://www.habeis.net/previa-consulta-ncm.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Consulte a tributação do seu produto. Grátis, com tabelas oficiais.">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" type="image/png" href="https://static.wixstatic.com/media/9d3556_22119fc7c43745479830a93ba35707b9~mv2.png">
<script>window.DADOS_URL='https://habeisolucoes.github.io/consulta-tributaria/dados.json'</script>"""
assert "<title>Consulta tributária Hábeis</title>" in s
import re
s = re.sub(r'<meta name="claude:search"[^>]*>\n', "", s)  # só faz sentido no artefato (fala da IA)
(RAIZ / "site").mkdir(exist_ok=True)
(RAIZ / "site" / "consulta-ncm.html").write_text(s.replace("<title>Consulta tributária Hábeis</title>", CAB, 1), encoding="utf-8", newline="\n")
print("gravado site/consulta-ncm.html")
