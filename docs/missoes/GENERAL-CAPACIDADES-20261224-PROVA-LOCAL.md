# GENERAL #26/#35 — prova local de memória e recuperação

## Escopo

Base `1910327cb249486a18e18016125492e3eac331db`. Ensaios com código dessa revisão, bancos SQLite descartáveis, Python 3.12 e dados exclusivamente sintéticos. Nenhum provedor, pagamento, credencial, banco canônico ou escrita de produção. Os ensaios verificam processos locais separados, não duas máquinas, agente histórico BOUND ou efeito financeiro externo.

## Memória — `tests/test_memory35_process_restart.py`

- Cinco processos reais separados realizaram write, read, revoke, recheck e tampercheck, com o mesmo conteúdo endereçado por SHA-256.
- A retomada recupera os bytes e o checkpoint B1, preserva registros únicos e rejeita evidência conflitante.
- Negação antes de grant, ator/sessão/generation divergentes, revogação após processo encerrado e alteração de BLOB detectada em dois processos.
- O código revisto roda a partir de uma raiz fixa, sem ambiente de provedor e sem site Python. Um teste selecionado passou (0,257s nesta execução). O teste original revisado independente também passou.

## Recuperação — `tests/test_lab_dispatch_crash.py`

- Dois SIGKILL reais POSIX depois do commit de reserva ou depois do commit de settlement sintético, antes de resposta final do processo.
- Após a perda do processo, um novo processo verifica a linha persistida. Reserva incerta mantém hold, recusa redispatch e outra reserva indisponível; settlement sintético mantém recibo/hash, recusa reexecução e dupla liquidação.
- Dois testes selecionados passaram (0,572s nesta execução). Fixture de autoridade isolada, sem verificar cobrança real.

## Limites e próxima evidência

Neon LAB: guard ativo, tabelas de execução sem vínculos históricos. Host protegido provisionado; validação TLS `51579626809` aguarda aprovação do ambiente. O teste de polling inerte é separado (`51578433151`) e não abre canal de despacho. Sem homologação BOUND, cross-host ou financeira externa. A prova Ed25519 experimental de posse de chaves efêmeras não foi integrada: não é atestado independente, não é transporte real nem armazenamento persistente.

CI conjunta é a próxima evidência necessária; nenhum destes ensaios autoriza chamadas pagas ou alteração de proteção.
