# Mapa de recuperação e integração — GENERAL acadêmico

**Data:** 2026-10-30 · Executor Grok · Sem L4 auto-homologado

## Inventário de PRs (linha acadêmica)

| PR | Branch | Papel |
|----|--------|--------|
| #7 | lab/general-academic-pilot-20261030 | Base: audit+review, 15 testes |
| #9 | lab/general-academico-20261030 | ci.py, report sem conclusão fixa, ~20 testes |
| #10 | lab/general-academico-ci-grok-20261030 | CI Grok + diagnóstico quota |
| #11 | lab/general-academico-consolidado-20261030 | Consolida 9+10 |
| integra | lab/general-academico-integra-grok-20261030 | CI dual self-hosted\|ubuntu |

## Estado técnico
- 15 testes base: **PASS local** (reproduzido)
- CI hosted: bloqueado por **quota minutos** (renova amanhã)
- Self-hosted `general-lab`: **a registrar** no Windows do titular

## Recuperação
1. Preservar PR #7 como origem imutável do núcleo audit/review
2. Preferir merge path: #7 → consolidado #11 → integra (após CI verde)
3. Não misturar HÓRUS (#1/#2) com academic_lab neste fluxo
4. Não usar runner coordia-lab

## Construído nesta integração
- Workflow dual: `self-hosted, general-lab` + `ubuntu-24.04` (continue-on-error no hosted)
- Quando `general-lab` Online: job self-hosted deve passar sem gastar minutos free
- Quando quota volta: ubuntu também pode validar

## Pendências externas
- Quota hosted OU runner general-lab Online
- 2.º revisor (B8)
- Sem merge/deploy automático
