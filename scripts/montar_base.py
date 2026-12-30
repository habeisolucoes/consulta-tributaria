"""Monta docs/dados.json a partir das fontes oficiais.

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
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FONTES = RAIZ / "fontes"
SAIDA = RAIZ / "docs" / "dados.json"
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
        ["curl", "-sSfL", "--retry", "2", "--retry-delay", "10", "--connect-timeout", "30", "-m", "180", "-A", "Mozilla/5.0", "-o", str(destino), url],
        check=True,
    )


def baixar_ncm(url, destino, tentativas=3, espera=60):
    """O Siscomex às vezes responde "sucesso" com uma página de manutenção ou vazia no lugar da tabela.
    Tenta de novo e, se continuar, trata como fonte fora do ar (a base mantém a tabela anterior)."""
    for i in range(1, tentativas + 1):
        baixar(url, destino)
        try:
            if len(json.loads(destino.read_text(encoding="utf-8"))["Nomenclaturas"]) > 14000:
                return
        except (ValueError, KeyError, TypeError):
            pass
        print(f"Aviso: o Siscomex não devolveu a tabela NCM (tentativa {i} de {tentativas})")
        if i < tentativas:
            time.sleep(espera)
    raise subprocess.CalledProcessError(1, url)


# fontes que bloqueiam acesso de fora do Brasil (o robô do GitHub roda nos EUA):
# cada download bem-sucedido renova uma cópia guardada no repositório, usada quando o site não responde
GUARDAR = {"cest.html": "cest", "l10485.htm": "mono"}
GUARDADAS = RAIZ / "fontes-guardadas"
SECAO = {"ncm.json": "ncm", "cest.html": "cest", "l10485.htm": "mono", **{f"mg{i}.html": "mg" for i in range(3, 8)}}


GUARDADAS_USADAS = {}


def baixar_tudo():
    """Baixa as fontes. Devolve as seções cuja fonte não respondeu (ex.: site que bloqueia acesso de fora do Brasil)."""
    FONTES.mkdir(exist_ok=True)
    falhas = set()
    datas_p = GUARDADAS / "datas.json"
    datas = json.loads(datas_p.read_text(encoding="utf-8")) if datas_p.exists() else {}
    for nome, url in URLS.items():
        if SECAO[nome] in falhas:
            continue
        try:
            (baixar_ncm if nome == "ncm.json" else baixar)(url, FONTES / nome)
            if nome in GUARDAR:
                GUARDADAS.mkdir(exist_ok=True)
                shutil.copyfile(FONTES / nome, GUARDADAS / nome)
                datas[nome] = HOJE.isoformat()
        except subprocess.CalledProcessError:
            if nome in GUARDAR and (GUARDADAS / nome).exists():
                print(f"Aviso: {url} não respondeu; usando a cópia guardada de {datas.get(nome, '?')}")
                shutil.copyfile(GUARDADAS / nome, FONTES / nome)
                GUARDADAS_USADAS[GUARDAR[nome]] = datas.get(nome, "")
                continue
            print(f"Aviso: não consegui baixar {url}")
            falhas.add(SECAO[nome])
    if datas:
        datas_p.write_text(json.dumps(datas, indent=1), encoding="utf-8")
    try:
        baixar(SPED, FONTES / "sped_versoes.xml")
        meta = html.unescape((FONTES / "sped_versoes.xml").read_text(encoding="utf-8"))
        for tid, arq in (("162", "t162.txt"), ("164", "t164.txt")):
            v = re.search(rf'<tabela id="{tid}"[^>]*versao="(\d+)"', meta).group(1)
            baixar(SPED_TAB.format(id=tid, v=v), FONTES / arq)
    except (subprocess.CalledProcessError, AttributeError):
        print("Aviso: não consegui baixar as tabelas do SPED")
        falhas.add("mono")
    return falhas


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
        # âmbitos de aplicação ("17.1 Interno e nas seguintes UF...", "17.4 Inaplicabilidade do regime...")
        plano = texto(t)
        for m in re.finditer(r"(?<![\d.,])(\d{1,2}\.\d{1,2}) (?=Interno|Inaplicabilidade|Nas |Operaç)", plano):
            fim = re.search(r"(?<![\d.,])\d{1,2}\.\d{1,2} (?:Interno|Inaplicabilidade|Nas |Operaç)|ITEM CEST|\d{1,2}\. [A-ZÀ-Ü]{4}", plano[m.end():])
            trecho = plano[m.start(): m.end() + (fim.start() if fim else 400)].strip()
            ambitos.setdefault(m.group(1), trecho[:600])
        k = re.search(r"PASS\S+VEIS\s+DE\s+SEREM\s+FABRICADAS", t)
        for m in re.finditer(r"<tr.*?</tr>", t, re.S | re.I):
            parte = 3 if (k and m.start() > k.start()) else 2
            tds = [texto(x) for x in re.findall(r"<td.*?</td>", m.group(0), re.S | re.I)]
            ne = [x for x in tds if x and not re.fullmatch(r"\(\s*\d+\s*\)", x)]
            if len(ne) == 1 and re.fullmatch(r"\d{1,2}\. \S.*", ne[0]) and ne[0].upper() == ne[0] and len(ne[0]) < 200:
                cap = ne[0]
                continue
            idx = [j for j, x in enumerate(tds) if re.fullmatch(r"\d{2}\.\d{3}\.\d{2}", x)]
            if idx and idx[0] >= 1 and len(tds) >= idx[0] + 3:
                j = idx[0]
                g = lambda n: tds[n] if n < len(tds) else ""
                linhas.append(dict(parte=parte, cap=cap, cest=g(j), ncm=g(j + 1), desc=g(j + 2), ambito=g(j + 3), mva=g(j + 4)))
    st, escala = {}, {}
    for r in linhas:
        if r["parte"] == 2 and r["cest"] not in st:
            codigos = re.findall(r"\d{1,2}\.\d{1,2}", r["ambito"])
            textos = [ambitos.get(a, "") for a in codigos]
            # "Interno..." = ST nas operações internas; "Inaplicabilidade..." = item listado, mas sem ST em MG
            if any(x.split(" ", 1)[-1].startswith("Interno") for x in textos):
                situacao = "st"
            elif textos and all("Inaplicabilidade" in x for x in textos):
                situacao = "inaplicavel"
            else:
                situacao = "verificar"
            st[r["cest"]] = [r["mva"], r["ambito"], situacao, r["desc"]]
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


# ---------- Reforma Tributária (IBS/CBS e Imposto Seletivo) ----------
# Banco oficial da Calculadora de Tributos da Receita Federal (SQLite gerado por migrações Flyway).
RTC_REPO = "receitafederal/calculadora-rtc-regime-regular"
RTC_RAW = f"https://raw.githubusercontent.com/{RTC_REPO}/main/flyway/sql"
# Tratamentos que dependem do produto e não de uma lista de NCM (texto vem do próprio banco)
RTC_POR_PRODUTO = {
    "3003": ["200032", "200009"], "3004": ["200032", "200009"], "3002": ["200053"], "9619": ["200013"],
    "4901": ["410008"], "4902": ["410008"], "4903": ["410008"], "4904": ["410008"],  # livros, jornais, periódicos (imunidade)
}


def baixar_reforma():
    pasta = FONTES / "rtc"
    (pasta / "manutencao").mkdir(parents=True, exist_ok=True)
    for f in ("beforeMigrate.sql", "B0001__sistema_tributario_completo.sql", "afterMigrate.sql"):
        baixar(f"{RTC_RAW}/criacao/{f}", pasta / f)
    lista = subprocess.run(
        ["curl", "-sSfL", "--retry", "3", "-m", "60", *(["-H", f"Authorization: Bearer {os.environ['GITHUB_TOKEN']}"] if os.environ.get("GITHUB_TOKEN") else []),
         f"https://api.github.com/repos/{RTC_REPO}/contents/flyway/sql/manutencao"],
        check=True, capture_output=True, text=True,
    ).stdout
    nomes = [x["name"] for x in json.loads(lista) if x["name"].endswith(".sql")]
    for n in nomes:
        destino = pasta / "manutencao" / n
        if not destino.exists():  # migrações antigas não mudam
            baixar(f"{RTC_RAW}/manutencao/{n}", destino)


def montar_reforma():
    import sqlite3
    import tempfile

    pasta = FONTES / "rtc"
    arq = Path(tempfile.gettempdir()) / "rtc_consulta.db"
    arq.unlink(missing_ok=True)
    db = sqlite3.connect(arq)
    migr = sorted((pasta / "manutencao").glob("V*.sql"), key=lambda f: int(re.search(r"V(\d+)", f.name).group(1)))
    for f in [pasta / "beforeMigrate.sql", pasta / "B0001__sistema_tributario_completo.sql", *migr, pasta / "afterMigrate.sql"]:
        db.executescript("PRAGMA foreign_keys=OFF;\n" + f.read_text(encoding="utf-8"))
    falhas = db.execute("PRAGMA foreign_key_check").fetchall()
    if falhas:
        sys.exit(f"Banco da Reforma inconsistente: {falhas[:5]}")
    versao = db.execute("select * from VERSAO_BASE_DADO order by 1 desc limit 1").fetchone()
    ref = max(HOJE, dt.date(2027, 1, 1)).isoformat()
    vig = lambda p: f"{p}_INICIO_VIGENCIA<='{ref}' and ({p}_FIM_VIGENCIA is null or {p}_FIM_VIGENCIA>='{ref}')"
    # classificação é de IBS/CBS quando tem percentual de redução para a CBS (TBTO_ID 2); as do IS não têm
    classes = {}
    for cid, cod, desc, cst, red, tipo in db.execute(f"""
        select ct.CLTR_ID, ct.CLTR_CD, ct.CLTR_DESCRICAO, st.SITR_CD, p.PERE_VALOR, ct.CLTR_TIPO_ALIQUOTA
        from CLASSIFICACAO_TRIBUTARIA ct join SITUACAO_TRIBUTARIA st on st.SITR_ID=ct.CLTR_SITR_ID
        join PERCENTUAL_REDUCAO p on p.PERE_CLTR_ID=ct.CLTR_ID and p.PERE_TBTO_ID=2 and {vig('p.PERE')}
        where {vig('ct.CLTR')}"""):
        lei = db.execute(f"""select fl.FDLG_TEXTO_CURTO from FUNDAMENTACAO_CLASSIFICACAO fc join FUNDAMENTACAO_LEGAL fl on fl.FDLG_ID=fc.FDCL_FDLG_ID
            where fc.FDCL_CLTR_ID=? and {vig('fc.FDCL')} limit 1""", (cid,)).fetchone()
        classes[cid] = dict(cod=cod, desc=desc.strip(), cst=cst, red=red, tipo=tipo, lei=lei[0] if lei else "")
    # classificações sem redução (imunidade, por exemplo) que a página usa por produto
    for cod in {c for v in RTC_POR_PRODUTO.values() for c in v} - {c["cod"] for c in classes.values()}:
        r = db.execute(f"""select ct.CLTR_ID, ct.CLTR_DESCRICAO, st.SITR_CD, ct.CLTR_TIPO_ALIQUOTA
            from CLASSIFICACAO_TRIBUTARIA ct join SITUACAO_TRIBUTARIA st on st.SITR_ID=ct.CLTR_SITR_ID
            join TRIBUTO_SITUACAO_TRIBUTARIA t on t.TRST_SITR_ID=st.SITR_ID and t.TRST_TBTO_ID=2
            where ct.CLTR_CD=? and {vig('ct.CLTR')}""", (cod,)).fetchone()
        if r:
            lei = db.execute(f"""select fl.FDLG_TEXTO_CURTO from FUNDAMENTACAO_CLASSIFICACAO fc join FUNDAMENTACAO_LEGAL fl on fl.FDLG_ID=fc.FDCL_FDLG_ID
                where fc.FDCL_CLTR_ID=? and {vig('fc.FDCL')} limit 1""", (r[0],)).fetchone()
            classes[r[0]] = dict(cod=cod, desc=r[1].strip(), cst=r[2], red=0.0, tipo=r[3], lei=lei[0] if lei else "")
    ncm = []
    for na_id, cod_ncm, cid, anexo, item, texto_item in db.execute(f"""
        select na.NCMA_ID, na.NCMA_NCM_CD, na.NCMA_CLTR_ID, a.ANXO_NUMERO, a.ANXO_NUMERO_ITEM, a.ANXO_TEXTO_ITEM
        from NCM_APLICAVEL na left join ANEXO a on a.ANXO_ID=na.NCMA_ANXO_ID where {vig('na.NCMA')}"""):
        if cid not in classes:
            continue
        exc = [r[0] for r in db.execute(f"select ENCM_NCM_CD from EXCECAO_NCM_APLICAVEL where ENCM_NCMA_ID=? and {vig('ENCM')}", (na_id,))]
        ncm.append([so_digitos(cod_ncm), classes[cid]["cod"], exc, anexo or "", item or "", (texto_item or "").strip()])
    usados = {r[1] for r in ncm} | {c for v in RTC_POR_PRODUTO.values() for c in v}
    tab = {c["cod"]: [c["desc"], c["cst"], c["red"], c["tipo"], c["lei"]] for c in classes.values() if c["cod"] in usados or c["cod"] == "000001"}
    falta = [c for v in RTC_POR_PRODUTO.values() for c in v if c not in tab]
    if falta:
        sys.exit(f"cClassTrib esperado não existe mais no banco da Reforma: {falta}")
    seletivo = []
    for tabela, col in (("ALIQUOTA_AD_VALOREM_PRODUTO", "AAVP"), ("ALIQUOTA_AD_REM_PRODUTO", "AARP")):
        for (c,) in db.execute(f"select distinct {col}_NCM_CD from {tabela} where {vig(col)}"):
            seletivo.append(so_digitos(c))
    db.close()
    arq.unlink(missing_ok=True)
    print("Reforma:", len(ncm), "vínculos NCM x cClassTrib,", len(tab), "classificações,", len(set(seletivo)), "NCMs no Imposto Seletivo; banco", versao[-1] if versao else "?")
    return dict(versao=str(versao[-1]) if versao else "", versaoDesc=str(versao[2]) if versao else "", referencia=ref, classes=tab, ncm=ncm,
                porProduto=RTC_POR_PRODUTO, seletivo=sorted(set(seletivo)))


def marcar_antigos(dados):
    """Listas oficiais às vezes citam NCMs que deixaram de existir (ex.: mudança da NCM em 2022).
    Para cada prefixo sem NCM vigente, guarda o maior prefixo ainda existente, para a página avisar."""
    folhas = [c for c in dados["ncm"] if len(c) == 8]
    prefixos = set()
    for c in folhas:
        for n in range(2, 9):
            prefixos.add(c[:n])
    todos = [p for r in dados["cest"] for p in r[1]]
    todos += [p for r in dados["mono"]["sped"] for p in r[3] if p]
    todos += [p for p, _ in dados["mono"]["autopecas1"]] + [p for p, _ in dados["mono"]["autopecas2"]]
    todos += [r[0] for r in dados["reforma"]["ncm"]] + dados["reforma"]["seletivo"]
    antigos, sem_par = {}, []
    for p in set(todos):
        if p in prefixos:
            continue
        base = next((p[:n] for n in range(len(p) - 1, 3, -1) if p[:n] in prefixos), None)
        if base:
            antigos[p] = base
        else:
            sem_par.append(p)
    print("Códigos antigos nas listas oficiais:", len(antigos), "com correspondência;", len(sem_par), "sem correspondência", sorted(sem_par))
    return antigos, sorted(sem_par)


def main():
    falhas = set()
    if "--baixar" in sys.argv:
        falhas = baixar_tudo()
        try:
            baixar_reforma()
        except (subprocess.CalledProcessError, ValueError, KeyError):
            print("Aviso: não consegui baixar o banco da Calculadora da Receita")
            falhas.add("reforma")
    anterior = json.loads(SAIDA.read_text(encoding="utf-8")) if falhas else {}
    if falhas and not anterior:
        sys.exit("Fonte fora do ar e não há base anterior para reaproveitar")
    for sec in sorted(falhas):
        print(f"Seção '{sec}': mantida a versão anterior (fonte fora do alcance)")
    if "ncm" in falhas:
        ncm, ncm_meta = anterior["ncm"], None
    else:
        ncm, ncm_meta = montar_ncm()
    cest = anterior["cest"] if "cest" in falhas else montar_cest()
    if "mg" in falhas:
        st, escala, ambitos = (anterior["mg"][k] for k in ("st", "escala", "ambitos"))
    else:
        st, escala, ambitos = montar_mg()
    if "mono" in falhas:
        mono, an1, an2 = (anterior["mono"][k] for k in ("sped", "autopecas1", "autopecas2"))
    else:
        mono, an1, an2 = montar_mono()
    reforma = anterior["reforma"] if "reforma" in falhas else montar_reforma()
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
            ncm=f"Tabela NCM do Siscomex – {ncm_meta['vigencia']} ({ncm_meta['ato']})" if ncm_meta else anterior["fontes"]["ncm"],
            cest="Convênio ICMS 142/2018 (CONFAZ), texto compilado",
            mg="RICMS/MG 2023, Anexo VII, Partes 2 e 3 (SEF/MG)",
            mono="EFD-Contribuições, tabelas 4.3.10 e 4.3.11 (SPED/Receita Federal) e Lei 10.485/2002, Anexos I e II",
        ),
        ncm=ncm,
        cest=cest,
        mg=dict(st=st, escala=escala, ambitos=ambitos),
        mono=dict(sped=mono, autopecas1=an1, autopecas2=an2),
        reforma=reforma,
    )
    dados["fontes"]["reforma"] = f"Calculadora de Tributos da Receita Federal (banco {reforma['versao']}), LC 214/2025"
    dados["antigos"], dados["semPar"] = marcar_antigos(dados)
    dados["mantidas"] = {sec: anterior.get("atualizadas", {}).get(sec, anterior.get("gerado")) for sec in sorted(falhas)}
    dados["mantidas"].update({sec: d for sec, d in GUARDADAS_USADAS.items() if sec not in falhas})
    dados["atualizadas"] = {sec: (dados["mantidas"][sec] if sec in falhas else HOJE.isoformat()) for sec in ("ncm", "cest", "mg", "mono", "reforma")}
    SAIDA.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("gravado", SAIDA, round(SAIDA.stat().st_size / 1024), "KB")


if __name__ == "__main__":
    main()
