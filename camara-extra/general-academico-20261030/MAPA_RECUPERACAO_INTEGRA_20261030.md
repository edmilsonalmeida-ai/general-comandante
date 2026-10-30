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
- CI hosted: falhou antes dos testes; **quota esgotada foi relatada**, sem comprovante de billing disponível nesta sessão; data de renovação não confirmada
- Self-hosted `general-lab`: **a registrar** no Windows do titular

## Recuperação
1. Preservar PR #7 como origem imutável do núcleo audit/review
2. Preferir merge path: #7 → consolidado #11 → integra (após CI verde)
3. Não misturar HÓRUS (#1/#2) com academic_lab neste fluxo
4. Não usar runner coordia-lab

## Construído nesta integração
- Versão inicial usava matriz dual; corrigida nesta rodada para dois workflows manuais separados: Windows obrigatório no seu próprio run e Ubuntu opcional em run independente, sem continue-on-error.
- Quando `general-lab` Online: job self-hosted deve passar sem gastar minutos free
- Após confirmar quota/ciclo da conta, Ubuntu pode validar em execução manual separada.

## Pendências externas
- Quota hosted OU runner general-lab Online
- 2.º revisor (B8)
- Sem merge/deploy automático

## Correções verificadas nesta sessão
O workflow Windows inicial continha Bash (set -eux / if [ -f ]) no shell padrão Windows; corrigido para pwsh. Removido retry de toda a suíte com || python, que confundia falha de testes com ausência do interpretador. Removido fallback para suíte sem ci.py e artefatos ignorados. Checkout sem credenciais persistidas; Python 3.12+, nome GENERAL-LAB-WINDOWS e labels Windows/X64/general-lab exigidos. Saídas por run_id/attempt para não colidir no runner persistente.
Os dois workflows desta branch agora são manuais; não há ativação automática nem execução Windows atestada. workflow_dispatch pode não aparecer na UI se ausente na branch padrão; verificar antes de prometer disparo, sem merge automático. Se necessário, habilitar push estritamente nesta branch somente após confirmar runner Online.
Quota não renova por pressuposto amanhã. Fonte: https://docs.github.com/en/billing/concepts/billing-cycles (reinício conforme ciclo da conta). runner_id=0 não comprova quota sozinho.
A suíte ampliada de 20 testes foi reproduzida na candidata #11, como registrado no recibo. O relato de 15 casos refere-se à base anterior.
