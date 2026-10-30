> Registro histórico importado da PR #10, commit 65b41dc63ff495f413b2ba6f553fa15181292d45. Conteúdo original preservado abaixo; conclusões revisadas em CONSOLIDACAO_PR9_PR10_20261030.md. A afirmação de inexistência de checkout@v6 está incorreta. Billing/política permanecem hipóteses sem anotação administrativa lida.

# Diagnóstico CI GENERAL — runner_id=0

## Evidência
Jobs `academic-lab` nos runs 41051176987, 41051545871, 41051551689:
- `started_at` ≈ `completed_at` (~2s)
- `runner_id`: **0**
- `runner_name`: **vazio**
- Logs: HTTP 404

Significado: o job **não foi atribuído a um runner** GitHub-hosted. Não chegou a executar `unittest`.

## O que NÃO é
- Falha dos 15 testes (locais PASS)
- Erro de `grep` no YAML antigo

## Correção no titular
1. https://github.com/edmilsonalmeida-ai/general-comandante/settings/actions
2. **Actions permissions**: Allow all actions and reusable workflows
3. **Workflow permissions**: Read repository contents
4. Conta/org: billing e minutos Actions ativos
5. Re-run workflow após salvar

## Nota
O workflow `general-academic.yml` (PR #9) usa `actions/checkout@v6` (tag inexistente nas docs oficiais; atual é v4). Corrigir nessa branch separadamente.
