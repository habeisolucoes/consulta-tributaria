# Consulta tributária Hábeis

Página que consulta um produto pelo **NCM** ou pela **descrição** e mostra, para empresas do **Simples Nacional em MG**:

- NCM oficial (tabela vigente do Siscomex) e sugestão de NCM por IA quando se digita a descrição;
- CEST (Convênio ICMS 142/2018), separando os itens de venda porta a porta;
- substituição tributária em MG (RICMS/MG 2023, Anexo VII), com MVA, CSOSN e CFOP;
- PIS/COFINS monofásico (EFD-Contribuições 4.3.10/4.3.11 e Lei 10.485/2002), com CST e orientação para o PGDAS-D;
- Reforma Tributária: cClassTrib, redução/alíquota zero (LC 214/2025) e Imposto Seletivo, a partir do banco oficial da Calculadora de Tributos da Receita.

A IA só sugere: todo código que ela devolve é conferido na tabela oficial antes de aparecer.
Ferramenta de apoio: confirmar com o contador antes de emitir notas.

## Robô de atualização
O GitHub Actions (`.github/workflows/atualizar.yml`) roda todo dia às 06h40: baixa as fontes oficiais, monta a base, roda `scripts/conferir_base.py` (casos conhecidos e tamanhos) e só publica se tudo passar. O que mudou entra na própria página ("O que mudou nas últimas atualizações") e vira uma issue para conferência humana. Se algo falhar, nada é publicado e abre uma issue de falha.

Duas fontes (CONFAZ e Planalto) recusam acesso de fora do Brasil, e o GitHub roda nos EUA. Para elas o robô usa a cópia em `fontes-guardadas/`, renovada sempre que a atualização roda de um computador no Brasil (`python -X utf8 scripts/montar_base.py --baixar` e commit). A página avisa quando uma seção está com leitura antiga.

Página pública: https://habeisolucoes.github.io/consulta-tributaria/

## Como atualizar as tabelas à mão
```powershell
python -X utf8 scripts/montar_base.py --baixar
```
Isso baixa as fontes oficiais para `fontes/` e regrava `docs/dados.json`. O script para com erro se alguma tabela vier incompleta.
Rodar pelo menos uma vez por mês e sempre que sair convênio do CONFAZ ou decreto de MG mudando a ST.

## Como ver localmente
```powershell
python -m http.server 8771 --directory docs
```
Abrir http://localhost:8771. A sugestão por IA só funciona na versão publicada como artefato no Claude; no site a busca por descrição usa a tabela oficial.

## Fora do escopo (por enquanto)
IPI, ICMS de outros estados, isenções estaduais, consulta por EAN.
