# G6 · Como registrar a aprendizagem

## Limites do diário

O executor mantém identidades, material de origem, respostas, resultados, tentativas recusadas e recibos externos em armazenamento autorizado. O diário SQLite local registra apenas etapas aceitas. O banco contém identificadores, horários, hashes e métricas. A publicação de dados brutos ou da base local fica fora do escopo.

1. Catalogue a lição com fonte, revisão, conteúdo, critério e itens críticos. A API do ciclo aceita inteiros positivos ou revisões integrais como `"1.0"`. Uma mudança de conteúdo exige nova revisão. Versões fracionárias são rejeitadas.
2. Vincule o participante à sua identidade persistente e identifique cada execução. Forneça um `Receipt(runtime, issuer, evidence, event_time)` por evento. Use identificadores opacos e uma data com fuso horário. O identificador de evidência deve ser único entre emissores.
3. Configure `MicelioLedger(path, verify, retention_delay=86400)` para o piloto com janela proposta de 24 horas. O padrão da interface anterior é 3600 segundos. O verificador deve ser determinístico, sem efeitos externos e seguro para chamadas concorrentes.
4. Submeta cada evento conforme a tabela. O verificador recebe os identificadores, o horário em UTC, os recibos anteriores em `previous` e, na API detalhada, `details`. Deve validar a autenticidade, o vínculo dos campos com a prova, a rubrica e a independência. Só o retorno booleano `True` autoriza gravação. Um verificador simulado serve exclusivamente para testes.
5. Confira `coverage(agent_id)` contra o currículo e o inventário. A consulta mostra apenas etapas presentes por lição e versão. Consulte `receipts(agent_id, lesson_id, 1)` e `details(agent_id, lesson_id, 1)` para auditar a sequência. Publique apenas resultados sanitizados.

| Etapa | Chamada com recibo | Condição para avançar |
|---|---|---|
| Entrega | `deliver(..., source_ref=..., receipt=...)` | O executor confirma conteúdo, fonte e recepção individual |
| Compreensão | `assess(..., receipt=...)` | ID de avaliação, pelo menos 80 pontos em 100 e acerto de todos os itens críticos |
| Prática | `practice(..., lesson_id=..., version=..., receipt=...)` | Missão inédita por participante, ferramenta real e resultado verificável ligados à lição avaliada |
| Retenção | `assess(..., retention=True, receipt=...)` | Mesma identidade e revisão, outra execução, nova avaliação e intervalo decorrido desde a compreensão |
| Revisão | `review(..., receipt=...)` | Parecer PASS independente. O executor confere os pareceres de Vigia e Conselho antes de atestar a conclusão |

A prática pode anteceder a retenção, como no piloto inicial da #35. O avaliador precisa propor questões inéditas e separar recordação sem pistas da recuperação assistida. O código sozinho não comprova esses atos.

## Compatibilidade e retomada

A interface original `LearningJournal.record` continua a exigir verificação externa. Ela mantém os detalhes com o executor. Uma sequência iniciada por essa interface precisa continuar nela. A API detalhada usa a mesma tabela e impede alternância de formatos dentro da mesma sequência. Uma base anterior do PR recebe uma coluna de metadados vazia para as linhas anteriores. O SQLite declaratório do anexo permanece separado para revalidação.

Uma repetição idêntica preserva o primeiro evento. Conteúdo, nota, fonte ou recibo divergente bloqueiam a escrita. Após falha ou resultado incerto, preserve a tentativa no registro de origem e consulte os recibos antes de decidir sobre uma nova tentativa. Um resultado reprovado não ocupa uma etapa aprovada. Não há reteste automático, despacho de agentes ou promoção por contagem de linhas.
