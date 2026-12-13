"""Monta web/dados.json a partir das fontes oficiais.

Uso:
    python scripts/montar_base.py            # usa o que já está em fontes/
    python scripts/montar_base.py --baixar   # baixa tudo de novo antes

Fontes (todas públicas e oficiais):
  - NCM: Siscomex (Portal Único) – tabela vigente em JSON
  - CEST: Convênio ICMS 142/2018 (CONFAZ), texto compilado
  - ST em MG: RICMS/MG 2023, Anexo VII, Partes 2 e 3 (SEF/MG)
  - Monofásico PIS/COFINS: tabelas 4.3.10 e 4.3.11 da EFD-Contribuições (SPED)
    e Anexos I e II da Lei 10.485/2002 (autopeças, Planalto)
"""

import datetime as dt
import html
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FONTES = RAIZ / "fontes"
SAIDA = RAIZ / "web" / "dados.json"
HOJE = dt.date.today()

URLS = {
    "ncm.json": "https://portalunico.siscomex.gov.br/classif/api/publico/nomenclatura/download/json",
    "cest.html": "https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18",
    **{
        f"mg{i}.html": f"https://www.fazenda.mg.gov.br/empresas/legislacao_tributaria/ricms_2023_seco/anexovii2023_{i}.html"
        for i in range(3, 8)
    },
    "l10485.htm": "https://www.planalto.gov.br/ccivil_03/leis/2002/l10485.htm",
}
SPED = "http://www.sped.fazenda.gov.br/spedtabelas/WsConsulta/WsConsulta.asmx/consultarVersoesTabelasExternas?codigoSistema=SpedPisCofins"
SPED_TAB = "http://www.sped.fazenda.gov.br/spedtabelas/wsconsulta/obterTabela.ashx?idTabela={id}&versao={v}"


def baixar(url, destino):
    print("baixando", destino.name)
    subprocess.run(
        ["curl", "-sSL", "-m", "120", "-A", "Mozilla/5.0", "-o", str(destino), url],
        check=True,
    )


def baixar_tudo():
    FONTES.mkdir(exist_ok=True)
    for nome, url in URLS.items():
        baixar(url, FONTES / nome)
    baixar(SPED, FONTES / "sped_versoes.xml")
    meta = html.unescape((FONTES / "sped_versoes.xml").read_text(encoding="utf-8"))
    for tid, arq in (("162", "t162.txt"), ("164", "t164.txt")):
        v = re.search(rf'<tabela id="{tid}"[^>]*versao="(\d+)"', meta).group(1)
        baixar(SPED_TAB.format(id=tid, v=v), FONTES / arq)


def texto(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def ler(nome, enc=None):
    b = (FONTES / nome).read_bytes()
    if enc:
        return b.decode(enc)
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp1252")


def so_digitos(s):
    return re.sub(r"\D", "", s)


def prefixos_ncm(campo):
    """'3815.12.10 3815.12.90' -> ['38151210', '38151290']; 'Capítulos 13 e 15 a 23' -> 13, 15..23"""
    if campo.lower().startswith("cap"):
        out = []
        for a, b in re.findall(r"(\d{2})(?:\s+a\s+(\d{2}))?", campo):
            out += [f"{n:02d}" for n in range(int(a), int(b or a) + 1)]
        return out
    return [so_digitos(x) for x in re.findall(r"\d{2,4}(?:\.\d+)*", campo) if len(so_digitos(x)) >= 2]


def data_br(s):
    d, m, a = s.split("/")
    return dt.date(int(a), int(m), int(d))


# ---------- NCM ----------
def montar_ncm():
    d = json.loads(ler("ncm.json", "utf-8"))
    nos = {}
    for n in d["Nomenclaturas"]:
        if data_br(n["Data_Fim"]) < HOJE or data_br(n["Data_Inicio"]) > HOJE:
            continue
        cod = so_digitos(n["Codigo"])
        desc = re.sub(r"<[^>]+>", "", n["Descricao"]).strip()
        nos[cod] = desc
    folhas = sum(1 for c in nos if len(c) == 8)
    print("NCM:", len(nos), "nós,", folhas, "códigos de 8 dígitos")
    return nos, {"ato": d.get("Ato"), "vigencia": d.get("Data_Ultima_Atualizacao_NCM")}


# ---------- CEST (Convênio 142/2018) ----------
def chave_item(it):
    n = [int(x) for x in re.findall(r"\d+", it)] or [0]
    return tuple(n + [0] * (3 - len(n)))


def montar_cest():
    t = ler("cest.html", "utf-8")
    tokens = re.findall(r'<p class="A6-1Subtitulo">.*?</p>|<tr.*?</tr>', t, re.S)
    anexo = seg = None
    estado, maxk, revogados = "vig", (0,), set()
    linhas, antigas = [], 0
    for tk in tokens:
        if tk.startswith("<p"):
            s = texto(tk)
            if s.startswith("ANEXO"):
                anexo, seg, maxk, estado = s, None, (0,), "vig"
            elif seg is None:
                seg = s
            continue
        tds = [texto(x) for x in re.findall(r"<td.*?</td>", tk, re.S)]
        if len(tds) >= 2 and re.fullmatch(r"[\d.]+", tds[0] or "x") and (
            "REVOGAD" in tds[1].upper() or (len(tds) >= 4 and tds[3].upper().startswith("REVOGAD"))
        ):
            k = chave_item(tds[0])
            if estado == "vig" or k > maxk:
                estado = "vig"
                revogados.add((anexo, k))
                maxk = max(maxk, k)
            continue
        dado = len(tds) >= 4 and re.fullmatch(r"\d{2}\.\d{3}\.\d{2}", tds[1])
        if not dado:
            s = " ".join(tds).strip()
            low = s.lower()
            if not s or s.startswith("ITEM"):
                continue
            # notas de redação: "Redação original/anterior..." precedem texto antigo
            estado = "antiga" if (low.startswith("redação") or "efeitos até" in low or "sem efeitos" in low) else "vig"
            continue
        k = chave_item(tds[0])
        if estado == "antiga" and k <= maxk:
            antigas += 1
            continue
        estado, maxk = "vig", max(maxk, k)
        if (anexo, k) in revogados:
            continue
        linhas.append(dict(anexo=anexo, seg=seg, item=tds[0], cest=tds[1], ncm=tds[2], desc=tds[3]))
    principais = [r for r in linhas if r["anexo"] not in ("ANEXO I", "ANEXO XXVII", "ANEXO XXIX")]
    vistos, cest = set(), []
    for r in principais:
        if r["cest"] in vistos:
            continue
        vistos.add(r["cest"])
        cest.append([r["cest"], prefixos_ncm(r["ncm"]), r["ncm"], r["desc"], r["seg"].title() if r["seg"] else "", r["anexo"]])
    print("CEST:", len(cest), "vigentes;", antigas, "redações antigas e", len(revogados), "revogados descartados")
    return cest


# ---------- ST em MG (RICMS/MG 2023, Anexo VII) ----------
def montar_mg():
    linhas, cap, ambitos = [], None, {}
    for i in range(3, 8):
        t = ler(f"mg{i}.html", "cp1252")
        k = re.search(r"PASS\S+VEIS\s+DE\s+SEREM\s+FABRICADAS", t)
        for m in re.finditer(r"<tr.*?</tr>", t, re.S | re.I):
            parte = 3 if (k and m.start() > k.start()) else 2
            tds = [texto(x) for x in re.findall(r"<td.*?</td>", m.group(0), re.S | re.I)]
            ne = [x for x in tds if x and not re.fullmatch(r"\(\s*\d+\s*\)", x)]
            if len(ne) == 1 and re.fullmatch(r"\d{1,2}\. \S.*", ne[0]) and ne[0].upper() == ne[0] and len(ne[0]) < 200:
                cap = ne[0]
                continue
            if len(ne) == 1 and cap and parte == 2 and re.match(r"\d{1,2}\.\d{1,2} ", ne[0]):
                ambitos[ne[0].split(" ")[0]] = ne[0]
            idx = [j for j, x in enumerate(tds) if re.fullmatch(r"\d{2}\.\d{3}\.\d{2}", x)]
            if idx and idx[0] >= 1 and len(tds) >= idx[0] + 3:
                j = idx[0]
                g = lambda n: tds[n] if n < len(tds) else ""
                linhas.append(dict(parte=parte, cap=cap, cest=g(j), ncm=g(j + 1), desc=g(j + 2), ambito=g(j + 3), mva=g(j + 4)))
    st, escala = {}, {}
    for r in linhas:
        if r["parte"] == 2 and r["cest"] not in st:
            st[r["cest"]] = [r["mva"], r["ambito"], re.sub(r"^\d+\.\s*", "", r["cap"] or "").capitalize(), r["desc"]]
        elif r["parte"] == 3:
            escala[r["cest"]] = 1
    print("ST MG:", len(st), "itens na Parte 2;", len(escala), "na Parte 3 (escala industrial não relevante)")
    return st, sorted(escala), ambitos


# ---------- Monofásico PIS/COFINS ----------
# Na tabela 4.3.10 as águas e demais bebidas frias (Lei 13.097/2015, art. 14) vêm sem NCM,
# só com o texto da TIPI: 415-418 é o texto da posição 22.01 e 419-422 o da posição 22.02.
BEBIDAS_SEM_NCM = {**{str(c): "2201" for c in range(415, 419)}, **{str(c): "2202" for c in range(419, 423)}}
NOTA_BEBIDAS = "Confira se o produto não está nas exceções (Ex da TIPI) do art. 14 da Lei 13.097/2015."
def montar_mono():
    out = []
    for arq, tab in (("t162.txt", "4.3.10"), ("t164.txt", "4.3.11")):
        linhas = ler(arq, "cp1252").splitlines()
        versao = re.search(r"versão=(\d+)", linhas[0]).group(1)
        for ln in linhas[1:]:
            c = ln.split("|")
            if len(c) < 7:
                continue
            if not c[4] and tab == "4.3.10" and c[0] in BEBIDAS_SEM_NCM:
                c[4] = BEBIDAS_SEM_NCM[c[0]]
            if not c[4]:
                continue
            ini = dt.datetime.strptime(c[2], "%d%m%Y").date()
            fim = dt.datetime.strptime(c[3], "%d%m%Y").date() if c[3] else None
            if ini > HOJE or (fim and fim < HOJE):
                continue
            nota = NOTA_BEBIDAS if c[0] in BEBIDAS_SEM_NCM else ""
            out.append(dict(tab=f"{tab} v{versao}", cod=c[0], desc=c[1], ncm=c[4].split(";"), exc=[x for x in c[5].split(";") if x], exipi=c[6], nota=nota))
    # tira duplicados (mesmo código, mesmos NCMs, mesma exceção)
    vistos, unicos = set(), []
    for m in out:
        k = (m["cod"], tuple(m["ncm"]), m["exipi"])
        if k not in vistos:
            vistos.add(k)
            unicos.append([m["tab"], m["cod"], m["desc"], m["ncm"], m["exc"], m["exipi"], m["nota"]])
    # autopeças (Lei 10.485/2002)
    t = ler("l10485.htm")
    s = texto(t)
    i = s.rfind("ANEXO I CÓDIGO")
    j = s.find("ANEXO II", i)
    k = s.find("* (function", j)
    k = k if k > 0 else len(s)
    a1 = re.sub(r"\([^)]*\)", "", s[i + len("ANEXO I CÓDIGO CÓDIGO") : j])
    an1, ex = [], False
    for tk in a1.split():
        if re.fullmatch(r"\d{2,4}(\.\d+)+", tk):
            an1.append([so_digitos(tk), ""])
            ex = False
        elif tk == "Ex":
            ex = True
            an1[-1][1] = "Ex"
        elif ex and (tk.isdigit() or tk == "e"):
            an1[-1][1] += " " + tk
    an2 = []
    for it in re.split(r"\s(?=\d{1,2}\. )", " " + s[j + len("ANEXO II") : k].strip()):
        it = it.strip()
        m = re.search(r"(?:código|posição)\s+(\d{2}\.?\d{2}(?:\.\d{1,2})?(?:\.\d{1,2})?)", it)
        if it and m:
            an2.append([so_digitos(m.group(1)), it.rstrip(";.")])
    print("Monofásico:", len(unicos), "linhas SPED vigentes;", len(an1), "códigos no Anexo I e", len(an2), "itens no Anexo II da Lei 10.485")
    if len(an1) < 40 or len(an2) < 10:
        sys.exit("Leitura da Lei 10.485 parece incompleta – conferir fontes/l10485.htm")
    return unicos, an1, an2


def main():
    if "--baixar" in sys.argv:
        baixar_tudo()
    ncm, ncm_meta = montar_ncm()
    cest = montar_cest()
    st, escala, ambitos = montar_mg()
    mono, an1, an2 = montar_mono()
    # conferências de segurança
    dup = [c for c, n in Counter(r[0] for r in cest).items() if n > 1]
    assert not dup, f"CEST duplicado: {dup}"
    sem_ncm = [c for c in st if c not in {r[0] for r in cest}]
    if sem_ncm:
        print("Aviso: CEST de MG fora do convênio:", sem_ncm)
    assert len(cest) > 900 and len(st) > 900 and len(ncm) > 14000, "fontes incompletas"
    dados = dict(
        gerado=HOJE.isoformat(),
        fontes=dict(
            ncm=f"Tabela NCM do Siscomex – {ncm_meta['vigencia']} ({ncm_meta['ato']})",
            cest="Convênio ICMS 142/2018 (CONFAZ), texto compilado",
            mg="RICMS/MG 2023, Anexo VII, Partes 2 e 3 (SEF/MG)",
            mono="EFD-Contribuições, tabelas 4.3.10 e 4.3.11 (SPED/Receita Federal) e Lei 10.485/2002, Anexos I e II",
        ),
        ncm=ncm,
        cest=cest,
        mg=dict(st=st, escala=escala, ambitos=ambitos),
        mono=dict(sped=mono, autopecas1=an1, autopecas2=an2),
    )
    SAIDA.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("gravado", SAIDA, round(SAIDA.stat().st_size / 1024), "KB")


if __name__ == "__main__":
    main()
