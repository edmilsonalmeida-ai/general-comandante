# GENERAL #35 — materiais novos D/G4/E (candidato inativo)

LAB_ONLY · OPERATIONAL_GO=false · WRITE_ESCOLAR=NO_GO · paid_usd=0

Este pacote **não** executa modelo, plugin autenticado, T2, repair ACL nem holdout.
Não contém itens de B02/B03 holdout. Não promover a main operacional sem revisão.

## Conteúdo

| Arquivo | Função |
|---------|--------|
| `framing_fail_closed.py` | Separar enunciado vs fonte; hashes raw/derived; ancoragem = FAIL |
| `test_framing_fail_closed.py` | Testes sintéticos públicos (DEV framing) |
| `B03_SEAL_PROTOCOL.md` | Pré-selo metodológico — **sem** itens de holdout |
| `G4_PLUGIN_MATRIX.md` | Sete plugins: estado BLOCKED até sessão assinada |
| `E_RECEIPTS_LEDGER.md` | Modelo de conciliação dos 3 recibos históricos |

## O que isto prova / não prova

- Prova: disciplina de framing e inventário honesto.
- Não prova: `semantic_learning_proven`, G4 live, custody MATCH, L4.

Reprodução: `python -B -m unittest discover -s experimentos/general35/d3_b03_materials -q`
