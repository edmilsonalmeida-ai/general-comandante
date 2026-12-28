# RASTRO-01 · GENERAL LAB

Este conjunto não tem cliente HTTP nem cria uma autorização de execução. Recebe dados em memória e usa um banco SQLite descartável nos testes. Não abra o ledger real com este código. O bloqueio de custódia e a autoridade de despacho de #45 continuam intactos.

## Evidência de partida

O [run de leitura do Windows](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/52271775951/job/161650296477) encontrou dois excessos aplicáveis à raiz e um exclusivo de descendentes. Os testes de containment26 avaliam dois cenários fictícios com esses totais. Eles demonstram que um grupo pode ser essencial para a criação de arquivos. A separação da concessão explícita preserva a projeção ordinária de herança no modelo, mas a concessão herdada ainda viola o predicado de custódia. Não há plano de escrita na DACL.

## Trilha de evidência

1. Em ambiente descartável, valide a cópia autorizada das três linhas e cinco etapas com a função history de evidence26. O digest abrange os registros originais e as respostas. A projeção omite textos e IDs em claro. Todos os identificadores de correlação permanecem privados.
2. A ingestão aceita saldo USD único representável em nanodólares. A estimativa conservadora e o custo calculado com os acertos de cache ficam separados do débito declarado. O valor prior_held_micro mede reservas abertas no instantâneo. A dívida documental histórica não é liberada.
3. Uma transação BEGIN IMMEDIATE grava a única reserva sintética de 10.000 microdólares. O registro 1 consome a tentativa, inclusive depois de interrupção. O registro 2 guarda o recibo ou congela a incerteza. O registro 3 exige quatro referências únicas, projeto, conta, alias privado da chave, tokens, cache, valores de saldo por fonte, estabilidade do histórico e variação isolada do quarto recibo. Diferença de atribuição exige investigação externa. Nenhum erro autoriza reenvio.
4. A verificação da cadeia exige um checkpoint externo confiável. Um digest local sozinho não detecta substituição integral ou restauração do banco a um estado anterior. Uma reserva só teria efeito operacional sob a autoridade existente, com custódia, trava, lease vigente, identidade vinculada, saldo, extrato, prova do limite de entrada e aprovação vigente. Esses requisitos não podem ser satisfeitos com referências sintéticas.
5. MATCHED_CONTENT_ONLY indica que o conteúdo fornecido é coerente. Autenticidade, liquidação, quitação histórica e autorização continuam falsas. Uma chamada futura não prova a conta ou o financiamento das três anteriores.

## Verificação sem provedor

A partir da raiz do repositório, o primeiro comando testa apenas este candidato. O segundo verifica a agenda de cinco etapas de #44 e os oito corpos T2 já existentes, com hashes fixados. O retorno é um inventário de preparação e não libera o SUPERTEST L4.

```sh
python3 -B -m unittest -v experimentos.general26.rastro01.test_rastro01 experimentos.general26.rastro01.test_evidence26 experimentos.general26.rastro01.test_containment26
python3 -B -m experimentos.general26.rastro01.evidence26
```

Fontes de referência em 28/12/2026 • [saldo](https://api-docs.deepseek.com/api/get-user-balance/) • [tarifas e cache](https://api-docs.deepseek.com/quick_start/pricing/) • [herança no Windows](https://learn.microsoft.com/en-us/windows/win32/secauthz/ace-inheritance-rules) • [limites do L4](https://github.com/edmilsonalmeida-ai/general-comandante/issues/26#issuecomment-8096736425).
