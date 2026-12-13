# Consulta tributária Hábeis

Página que consulta um produto pelo **NCM** ou pela **descrição** e mostra, para empresas do **Simples Nacional em MG**:

- NCM oficial (tabela vigente do Siscomex) e sugestão de NCM por IA quando se digita a descrição;
- CEST (Convênio ICMS 142/2018), separando os itens de venda porta a porta;
- substituição tributária em MG (RICMS/MG 2023, Anexo VII), com MVA, CSOSN e CFOP;
- PIS/COFINS monofásico (EFD-Contribuições 4.3.10/4.3.11 e Lei 10.485/2002), com CST e orientação para o PGDAS-D.

A IA só sugere: todo código que ela devolve é conferido na tabela oficial antes de aparecer.
Ferramenta de apoio: confirmar com o contador antes de emitir notas.

## Como atualizar as tabelas
```powershell
python -X utf8 scripts/montar_base.py --baixar
```
Isso baixa as fontes oficiais para `fontes/` e regrava `web/dados.json`. O script para com erro se alguma tabela vier incompleta.
Rodar pelo menos uma vez por mês e sempre que sair convênio do CONFAZ ou decreto de MG mudando a ST.

## Como ver localmente
```powershell
python -m http.server 8771 --directory web
```
Abrir http://localhost:8771. A sugestão por IA só funciona na página publicada no Claude.

## Fora do escopo (por enquanto)
IPI, ICMS de outros estados, IBS/CBS (Reforma Tributária), consulta por EAN.
