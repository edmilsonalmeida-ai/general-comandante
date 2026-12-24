# Tabela de binding autenticado — Colônia GENERAL (#35)

**Uso:** só o host confiável preenche o registro privado após verificação. Linha vazia = UNBOUND.
**Não** preencher BOUND só porque houve chat ou agente temporário. A tabela pública permanece sanitizada, sem identificadores privados ou credenciais.

Política (role_inventory35.json):
- roles_are_not_agents: true
- historical_binding_required: true
- automatic_enrollment: false
- all_grants_default_denied: true
- production: false

| role | agent_id | runtime_binding | memory_ref | status | evidência (run/session/hash) | plugins efetivos | notas |
|------|----------|-----------------|------------|--------|------------------------------|------------------|-------|
| general | | | | UNBOUND | | | |
| micelio | | | | UNBOUND | | | |
| forrageiras | | | | UNBOUND | | | |
| engenharia | | | | UNBOUND | | | |
| ciencias | | | | UNBOUND | | | |
| operacoes | | | | UNBOUND | | | |
| governanca | | | | UNBOUND | | | |
| vigia | | | | UNBOUND | | | |
| conselho | | | | UNBOUND | | | |

## Critério para promover UNBOUND → BOUND

1. Identidade estável escolhida e registrada no host (não só no chat).
2. `runtime_binding` apontando para executor real (job, worker, runner) verificável.
3. Pelo menos um ciclo: mensagem ou recibo journal/broker com recuperação após reinício.
4. Plugin (se alegado) com grant explícito — default deny.
5. Selo de manifesto / generation / epoch conforme `GENERAL-35-SELO-DO-MANIFESTO.md` quando usar broker assinado.

## Estado desta rodada (ChatGPT / Grok)

Participação das câmaras = **agentes temporários**. Nenhuma linha acima deve ser marcada BOUND só por esta conversa.
