# Ciclo 1 · Conferência complementar de 22/12/2026

O anexo usa o número 002. O [checkpoint 002 da missão](https://github.com/edmilsonalmeida-ai/general-comandante/issues/35#issuecomment-7946539312) já registra um piloto temporário de Forrageiras. Esta conferência preserva esse histórico e avalia separadamente a contribuição recebida.

## Origem

| Material conferido | SHA-256 |
|---|---|
| general-aprendizado-ciclo1.tar.gz | `eeb84c2bbc0f71472f700d5845c8cd1777317dc23f6c5dd4ac3df1ad4eca9190` |
| SQLite local | `3b110cbfca7bc9457a797214890ff51701b85001c6e7e0bc71be340940513cce` |

O teste de integridade SQLite retornou `ok`. A [tabela conferida](TABELA_HOMOLOGACAO_CONSELHO_CICLO1_20261222.md) registra as lacunas de proveniência. Nenhuma linha do anexo foi importada como recibo verificado.

## Decisões técnicas

| Verificação | Resultado e decisão |
|---|---|
| Pacote isolado e conjunto com B1 | 4/4 e 10/10 testes passaram antes da adaptação |
| Mesma entrega com novo conteúdo no pacote | O código devolveu um hash diferente daquele preservado pelo SQLite. O diário integrado rejeita o conflito |
| Prática sem avaliação da mesma lição | O pacote aceitou o registro. A integração exige a sequência por participante, lição e versão |
| PR #40 até `c3acf98a08fc28b1aa6d93c03e22aaea5c2cbccd` | Preservados verificador obrigatório, consulta de cobertura, controle de concorrência, tempo e reabertura |
| Descoberta da suíte na base | A leitura de PG_BINDIR na importação do ensaio nativo causava KeyError. A leitura passou para a execução do binário. O ensaio continua exigindo PostgreSQL quando invocado diretamente |
| CI | O arquivo recebido não continha o workflow nem as notas mencionadas. Os dois foram preparados na integração |

As quatro situações do pacote usam agora recibos de teste e o fluxo completo de revisão. Os resultados do comando `python -m unittest discover -s tests -v` em Python 3.12 foram 39/39 na integração local, incluindo seis testes B1, dez do diário anterior, doze do Micélio e onze de contratos do executor. A execução nativa do PostgreSQL fica fora da suíte unitária.

Consulte os [resultados do PR](https://github.com/edmilsonalmeida-ai/general-comandante/pull/40/checks) para o estado de cada revisão remota. Mantidos o limite de US$ 0 de custo adicional e a separação de projetos.
