# GENERAL LAB — autonomia operacional ampla, com evidência

Diretriz do Comandante em 24/12/2026: maximizar autonomia dos integrantes e continuidade das missões. As autorizações não são credenciais transferíveis. Novos executores podem receber conhecimentos e recibos de terceiros com proveniência e permissões específicas, sem herdar autoria ou chaves antigas.

## Classes de ação

| Ação | Política para agentes autenticados, com grant vigente |
|---|---|
| Consultar fontes públicas, catalogar referências e analisar dados agregados | Autonomia dentro da whitelist, limites, escopo LAB e zero gasto adicional. |
| Organizar documentação, recuperar memória autorizada, propor análises e revisão | Autonomia com referências, conteúdo delimitado e recibos; não transferir dados privados entre projetos. |
| Distribuir missões aprovadas e diálogo bidirecional | Autonomia do broker; tarefa e executor atribuídos por autoridade confiável. |
| Reexecutar depois de interrupção | Recuperar recibo existente; tarefa PENDING sem resultado é indeterminada, não redispatch automático. |
| Criar escopo/permissões, alterar identidade, produção ou Ômega, liberar segredo ou dados privados | Não é ação autônoma; respeitar autorização e controles nativos. |
| Modelo externo pago | Desabilitado até conciliação e reserva do orçamento canônico, aprovação vigente; não repetir chamada incerta. |

## Executor público com recuperação

core/colony_fontes_result35.py adiciona um journal host-only ao broker existente ColonyTools. O host oferece uma atribuição confiável (task/expected_actor) e uma assinatura válida; a autorização por manifesto, sessão, grant, epoch e geração permanece no broker. O journal grava PENDING antes da chamada e completa com resultado e hash do registro em transação. COMPLETE significa recibo armazenado, não sucesso da operação: operation_succeeded preserva o retorno ok/erro conhecido. Reabertura recupera metadados e integridade, sem redispatch, e não entrega conteúdo a um agente sem nova autorização.

A implementação inicial limita operações reais aos dois GETs públicos locais já aprovados IBGE/SIDRA. As demais ferramentas de catálogo e protocolos mantêm os seus próprios controles; o plugin ChatGPT privado possui 21 ferramentas verificadas, o que não equivale a 21 grants no executor independente. Expandir as funções do journal após validar cada integração, não por assumir que um nome de função é autorizado. O journal exige um arquivo privado compartilhado por workers deste host; não é consenso distribuído, nem substitui ledger financeiro canônico. Nenhuma ativação, registro BOUND, grant ou fluxo recorrente novo é criado por esta alteração.
