# GENERAL #44 — contrato offline SUPERTEST L4 de conectores

Referência: [checkpoint de pesquisa e desenho](https://github.com/edmilsonalmeida-ai/general-comandante/issues/44#issuecomment-7970890351). O módulo é deliberadamente **inativo**, apenas agenda e validação estrutural. Reutiliza `CAP` da conciliação financeira e `QUOTA`/`PAID` da [autoridade LAB #45](https://github.com/edmilsonalmeida-ai/general-comandante/pull/45). Não contém transporte de IA, credenciais, chamadas HTTP, instalação, SQL ou escrita financeira, e não toca o broker #43, o PR #46 ou o adaptador IBGE.

A sequência de cinco etapas alternadas herda a lógica histórica da [PR #29](https://github.com/edmilsonalmeida-ai/general-comandante/pull/29), sem importar o executor antigo nem suas tarifas. Nesta agenda, as alegações são fechadas e vinculadas exclusivamente aos IDs das fontes citadas: Censo 2022, mesmo DOI em duas bases, colisão de número/data de edições IOMAT, ausência vs. zero, confidencialidade e diferença entre indicadores. Os últimos três cenários são sintéticos. Não contém DataJud, registros judiciais nominais ou documentos pessoais.

## Executar sem rede

```bash
python -m general_executor.connectors_l4 --agenda
python -m unittest discover -s tests -p test_connectors_l4.py -v
```

A agenda é apenas a tarefa a enviar futuramente, não pedidos de transporte. `make_request(run_id, stage_index, prior, mode=...)` monta a entrada semântica canônica, incluindo histórico completo com recibos e SHA. O futuro adaptador deve enviar essa entrada exata como conteúdo e registrar separadamente hashes dos bytes reais de transporte (sem credenciais). `validate_transcript` recebe cinco recibos e cinco registros separados de evidências de reserva/settlement. A fase de revisão deve verificar as fontes originais, os registros efetivamente emitidos pelos provedores, os hashes de troca e as evidências protegidas do ledger canônico. Não derive a prova financeira do modelo.

Campos constam de `RECEIPT_FIELDS`, `EVIDENCE_FIELDS`, `agenda().response_contract`. Contratos rejeitam chaves extras, duplicadas e tipos indefinidos; o SHA semântico é JSON ASCII com chaves ordenadas e separadores sem espaço. O modo fixture usa custos e reserva zero e IDs/modelos explicitamente artificiais. `provider_export` exige pins externos explícitos, rota OpenAI/Codex quota e DeepSeek API, IDs sem prefixo fixture, tokens positivos, hashes de request/response e wire distintos, aprovação/reserva/settlement vinculado, timestamps crescentes e reserva total observada sob CAP. A revisão final deve coincidir com as decisões esperadas da agenda, que não são incluídas no prompt.

Para analisar arquivos já exportados e protegidos pelo executor, sem emitir nova chamada:

```bash
python -m general_executor.connectors_l4 --run-id <id> --mode provider_export \
  --transcript <transcript.json> --finance-evidence <evidence.json> --model-pins <pins.json>
```

Use `--mode fixture` sem `--model-pins` somente para testes declaradamente artificiais. O código não emite uma fixture pronta parecida com um recibo real. Os unit tests geram registros de teste explicitamente rotulados e usam inclusive um formato de export fictício para provar que ele não é promovido a execução real.

## Limites de aceite

- Os hashes verificam a integridade semântica e coerência da cadeia fornecida. A prova da autenticidade do provedor, do wire e da base financeira externa **não** é produzida pelo validador. Uma pessoa mal-intencionada pode fornecer registros e hashes inventados; jamais consumir a saída como evidência de cobrança, autorização ou homologação.
- A regra de orçamento verifica somente coerência de reservas/custos observados desta rodada. Não prova saldo, reconciliação financeira global, tarifa atual, reserva canônica, recuperação real ou independência de agentes. A #26 e a autoridade #45 mantêm esses requisitos.
- A saída sempre mantém `provider_authenticity_verified=false`, `financial_reconciliation_verified=false`, `live_authorized=false` e `homologated=false`; distinguir `FIXTURE_ONLY` e `PROVIDER_EXPORT_UNVERIFIED`. Não usar teste automatizado como parecer real do DeepSeek.
- As perguntas de contestação são texto de raciocínio não verificado, não afirmações respaldadas; revisar privadamente antes de qualquer divulgação. As únicas alegações formalmente avaliadas são os IDs fechados da agenda com fontes correspondentes. Nenhum parecer qualitativo independente é inferido pela validação estrutural.
- O gate L4 real exige conciliação integral #26, tarifa oficial e autorização específica, idempotência e reserva no ledger protegido, execução real nos dois transportes legítimos, recuperação/recibos externos e revisão cruzada independente. Não publicar registros financeiros privados, mensagens de modelos ou dados pessoais no repositório público.

Testes locais desta implementação: 30/30 aprovados em Python, execução em memória no cloud com os módulos exatos de main, sem acesso ao ledger, rede ou escrita local. CI do PR deve executar a suíte existente, sem novo workflow. Nenhuma inferência realizada.
