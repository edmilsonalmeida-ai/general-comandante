# IC-01 / Experimento 001 — Passaporte de Capacidades
Data: 2026-12-25 | TEMPORÁRIO — elaboração de Sereno em uma única sessão.
PE-01 blob: 425aeb1d86baffd46d6eb9b4405f4c08ea1c4c2f.
Não representa contribuições independentes, mensagens entregues, aprendizagem ou agentes BOUND. Nenhuma consulta à Colônia ou plugin atribuída a integrantes. GitHub usado por Sereno para versionamento. Nenhuma chamada paga ou despesa nova.

## Nove perspectivas analíticas (hipóteses de Sereno, não pareceres dos agentes)
| Perspectiva | Ideia candidata | Interlocutor sugerido, não escolhido por agente |
|---|---|---|
| General | Carteira de capacidades por OE e resultado concreto | Operações |
| Micélio | Lição portátil com origem, validade e teste de reutilização | Engenharia |
| Engenharia | Contrato de capacidade com teste, dependência e recuperação | Vigia |
| Ciências | Hipótese refutável e avaliação comparativa com controle | Conselho |
| Forrageiras | Catálogo de alternativas com lacunas de cobertura | General |
| Vigia | Bloqueio de promoção se evidência, custo ou identidade desconhecidos | Governança |
| Governança | Escopo explicitamente autorizado e transferência mínima entre domínios | Micélio |
| Operações | Fila de próximos testes priorizada por dependência e custo | Forrageiras |
| Conselho | Revisão crítica antes da promoção de capacidade | Ciências |

## Síntese candidata: passaporte de capacidades
Em vez de apenas registrar que uma ferramenta existe, criar um registro portátil por capacidade, com OE, escopo, evidência, identidade, custo, recuperação, regras de transferência, revisão e benefício mensurável. Quando falhar um requisito, gerar lista de lacunas em vez de promover; usar essa lista como backlog de experimentos, sem despachar operações. O passaporte deve expirar quando a versão, autorização ou evidência aplicável mudar (proposta futura, não implementada). O Micélio conserva lições e referências sanitizadas; Vigia confere origem e Conselho revisa; nenhuma transferência de dados ou permissões entre domínios. A síntese é uma hipótese de recombinação de perspectivas da mesma sessão, não descoberta emergente comprovada. OE-02,03,04,05,06,07,12,13,14,15,16.

## Protótipo e teste executado
passaporte_fixture.js e recibo_fixture.json: 16/16 casos sintéticos coincidiram com o resultado esperado, zero candidatos indevidos e zero retenções indevidas nessa matriz. Comparadores: sempre liberar 2/16; sempre reter 14/16; heurísticas de uma condição 5–6/16. O retorno CANDIDATE_REVIEW significa apenas candidato à revisão, nunca execução/autorização. Não interpreta recibos reais nem autentica identidades; não é gate operacional. Fixtures construídas junto às regras: resultado é teste de consistência ilustrativo, não estimativa de generalização ou superioridade coletiva. Não substituir gates existentes.

## Próximo experimento real
Após matrícula comprovada, cada integrante registra e sela proposta original antes da troca, escolhe interlocutor e usa até uma consulta opcional à Colônia e uma ao plugin. Não fornecer as hipóteses acima aos autores antes da primeira entrega, para reduzir ancoragem. Vigia/Conselho, em revisão separada, definem antes da abertura dos resultados uma matriz de tarefas inéditas e rubricam segurança como gate, novidade, utilidade, esforço, robustez e custo em condições comparáveis; avaliar PE-01 original, melhor proposta individual e síntese coletiva. Registrar divergências e SEM GANHO/INCONCLUSIVO quando aplicável. Resultado coletivo permanece BLOCKED enquanto não houver autoria e recebimento autenticados. Nenhuma emenda automática ao PE-01. Sem produção ou grants.
