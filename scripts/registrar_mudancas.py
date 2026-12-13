"""Compara docs/dados.json (novo) com a versão anterior e registra o que mudou.

Uso: python -X utf8 scripts/registrar_mudancas.py ANTERIOR.json
- Se nada mudou além da data, devolve o arquivo anterior (não há o que publicar) e sai com código 3.
- Se mudou, grava a lista "mudancas" (mais recentes primeiro, até 40) dentro de docs/dados.json
  e escreve um resumo em mudancas.md (usado na mensagem do commit e no aviso do robô).
"""

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOVO = RAIZ / "docs" / "dados.json"


def carregar(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def conjunto(lista, chave):
    return {chave(x): x for x in lista}


def comparar(a, b):
    m = []
    na = {c for c in a["ncm"] if len(c) == 8}
    nb = {c for c in b["ncm"] if len(c) == 8}
    if na != nb:
        m.append(f"Tabela NCM: {len(nb - na)} códigos novos e {len(na - nb)} encerrados ({b['fontes']['ncm']}).")
    ca, cb = conjunto(a["cest"], lambda r: r[0]), conjunto(b["cest"], lambda r: r[0])
    novos, saiu = sorted(set(cb) - set(ca)), sorted(set(ca) - set(cb))
    mud = sorted(c for c in set(ca) & set(cb) if (ca[c][2], ca[c][3]) != (cb[c][2], cb[c][3]))
    if novos or saiu or mud:
        partes = []
        if novos:
            partes.append(f"novos {', '.join(novos[:8])}{'…' if len(novos) > 8 else ''}")
        if saiu:
            partes.append(f"retirados {', '.join(saiu[:8])}{'…' if len(saiu) > 8 else ''}")
        if mud:
            partes.append(f"descrição ou NCM alterados em {', '.join(mud[:8])}{'…' if len(mud) > 8 else ''}")
        m.append("CEST (Convênio ICMS 142/2018): " + "; ".join(partes) + ".")
    sa, sb = a["mg"]["st"], b["mg"]["st"]
    entrou = sorted(c for c in sb if sb[c][2] == "st" and (c not in sa or sa[c][2] != "st"))
    saiu_st = sorted(c for c in sa if sa[c][2] == "st" and (c not in sb or sb[c][2] != "st"))
    mva = sorted(c for c in set(sa) & set(sb) if sa[c][0] != sb[c][0])
    if entrou:
        m.append(f"ST em MG passou a valer para os CEST {', '.join(entrou[:10])}{'…' if len(entrou) > 10 else ''}.")
    if saiu_st:
        m.append(f"ST em MG deixou de valer para os CEST {', '.join(saiu_st[:10])}{'…' if len(saiu_st) > 10 else ''}.")
    if mva:
        m.append(f"MVA alterada em MG para {len(mva)} itens ({', '.join(mva[:6])}{'…' if len(mva) > 6 else ''}).")
    if json.dumps(a["mono"], sort_keys=True) != json.dumps(b["mono"], sort_keys=True):
        m.append("Lista de produtos monofásicos de PIS/COFINS atualizada (tabelas da EFD-Contribuições ou Lei 10.485).")
    ra, rb = a.get("reforma", {}), b.get("reforma", {})
    if ra.get("versao") != rb.get("versao"):
        m.append(f"Reforma Tributária: banco da Calculadora da Receita atualizado para {rb.get('versao')} – {rb.get('versaoDesc', '')}".strip(" –") + ".")
    va = {(r[0], r[1]) for r in ra.get("ncm", [])}
    vb = {(r[0], r[1]) for r in rb.get("ncm", [])}
    if va != vb:
        cods = sorted({c for _, c in vb ^ va})
        m.append(f"Reforma Tributária: {len(vb - va)} vínculos NCM incluídos e {len(va - vb)} retirados (cClassTrib {', '.join(cods[:8])}).")
    if set(ra.get("seletivo", [])) != set(rb.get("seletivo", [])):
        m.append("Reforma Tributária: lista de produtos do Imposto Seletivo alterada.")
    return m


def main():
    antes = carregar(sys.argv[1]) if len(sys.argv) > 1 else None
    novo = carregar(NOVO)
    if novo is None:
        sys.exit("docs/dados.json não encontrado")
    historico = (antes or {}).get("mudancas", [])
    itens = comparar(antes, novo) if antes else ["Primeira versão da base."]
    if not itens:
        # nada mudou: mantém o arquivo anterior, com a data da última mudança real
        NOVO.write_text(json.dumps(antes, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("Sem mudanças nas tabelas.")
        sys.exit(3)
    novo["mudancas"] = [{"data": novo["gerado"], "texto": t} for t in itens] + historico
    novo["mudancas"] = novo["mudancas"][:40]
    NOVO.write_text(json.dumps(novo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (RAIZ / "mudancas.md").write_text("\n".join(f"- {t}" for t in itens) + "\n", encoding="utf-8")
    print("\n".join(itens))


if __name__ == "__main__":
    main()
