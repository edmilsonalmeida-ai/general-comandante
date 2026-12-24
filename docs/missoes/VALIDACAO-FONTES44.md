# Validação dos conectores de pesquisa

**Decisão de 24/12/2026** — aptos para testes locais em LAB. A integração contínua do repositório é verificada no PR. A ativação como serviço permanente, a chamada paga e a autenticação dos agentes históricos permanecem pendentes.

## O que foi executado

| Verificação | Resultado | Limite |
| --- | --- | --- |
| Consulta a fontes em 22/12 | 14 operações com resposta real, 14 recibos conferidos novamente em 24/12 | O conteúdo da origem pode mudar. Os recibos guardam consultas e resumos criptográficos. |
| Interpretação do lote em 22/12 | GPT 14/14, DeepSeek 14/14, DeepSeek após contestação 14/14 | Uma amostra de 14 casos, repetida na segunda rodada. Revisão anterior ao código. |
| Testes offline em 24/12 | 32 testes locais aprovados, incluindo oito do L4 e cinco casos da revisão independente | Sem consumo de API. Testes de despacho usam simulação. |
| Instalação local em 24/12 | Python 3.12, SDK MCP 1.29.0, sete processos iniciados, 16 ferramentas descobertas, uma chamada de contrato por plugin e consulta real ao SIDRA | Linux. Não comprova instalação no Windows, no celular ou em uma conta ChatGPT. |
| Retomada local em 24/12 | Dois processos CLI recuperaram a mesma consulta SIDRA e o mesmo recibo, sem nova consulta na segunda execução | SQLite de um único ambiente. Não comprova recuperação entre máquinas. |

O [arquivo de recibos](RECIBOS-FONTES44.json) conserva a origem, os argumentos públicos usados, o status HTTP, a hora UTC e os hashes. O recibo do SIDRA via MCP em 24/12 foi `9689f7ec07f8a47a5fb27c11d36ee1a3a5d772ac845db9b881daa0e6a3d40b1e`. A retomada local usou `4f80ca2a669cda21947df5bad985dc22d60da89609d12354c1d7f976277d9f7c`. Esses dois testes adicionais usaram entradas idênticas, em execuções distintas. Os recibos de dezembro não são atestados assinados.

## Demonstração em Primavera do Leste

[IBGE](https://www.ibge.gov.br/cidades-e-estados/mt/primavera-do-leste.html) e [SIDRA](https://sidra.ibge.gov.br/tabela/4714) coincidiram em 85.146 pessoas no Censo 2022, município 5107040. O exemplo mostra por que é importante conservar o ano de referência.

O [Censo Escolar 2025](https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-escolar) retornou 52 escolas em funcionamento, sem filtro de etapa. As colunas de infraestrutura contam as respostas afirmativas de cada rede. Não houve valores ausentes nos sete campos desse recorte.

| Rede | Escolas | Água potável | Biblioteca | Sala de leitura | Laboratório de ciências | Laboratório de informática | Quadra | Sala de atendimento especial |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Municipal | 24 | 24 | 8 | 1 | 1 | 8 | 10 | 8 |
| Estadual | 12 | 12 | 10 | 1 | 2 | 3 | 12 | 6 |
| Federal | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| Privada | 15 | 15 | 12 | 8 | 4 | 6 | 12 | 0 |

O indicador de biblioteca foi afirmativo em 19 das 37 escolas públicas, ou 51,35%. Na rede municipal foram 8 de 24, ou 33,33%. Usar o denominador correspondente à pergunta do plano municipal. A existência do ambiente não atesta sua qualidade, adequação ou uso pedagógico.

O [FNDE](https://www.gov.br/fnde/pt-br/acesso-a-informacao/acoes-e-programas/financiamento/fundeb/2026) publicou uma previsão de R$ 115.837.854,66 para o ente municipal na terceira publicação de 2026. Conferir futuras revisões antes de atualizar o diagnóstico. O CSV consultado não comprova pagamentos.

## Outras verificações

- [SciELO](https://articlemeta.scielo.org/api/v1/article/identifiers/?collection=scl&issn=1982-4513&limit=2) retornou identificadores e o documento `S1982-45132008000100002` foi recuperado individualmente. A [CAPES](https://dadosabertos.capes.gov.br/dataset/2021-a-2024-catalogo-de-teses-e-dissertacoes-brasil/resource/87133ba7-ac99-4d87-966e-8f580bc96231) respondeu à consulta por geografia no catálogo de 2024. A saída exclui nomes de discentes e orientadores.
- [OpenAlex](https://help.openalex.org/api/authentication/) e [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) responderam individualmente e na busca combinada por educação ambiental. As duas primeiras obras de cada provedor tinham quatro DOIs distintos. A fusão de DOI idêntico foi exercitada com dados sintéticos.
- O [WLTS do INPE](https://data.inpe.br/docs/wlts/) devolveu a classe Área Urbanizada em cada ano de 2020 a 2025 para o ponto público de teste. A coleção 10 do exemplo inicial estava indisponível. A leitura do catálogo confirmou a coleção 11. O [STAC](https://data.inpe.br/docs/stac/) respondeu com três metadados de cenas e nova página disponível.
- [DataJud](https://datajud-wiki.cnj.jus.br/api-publica/) teve dois testes preliminares com tempo esgotado. O intervalo ISO retornou zero indevidamente. O controle mensal do TJMT com o intervalo numérico compacto retornou 36.176 registros. Com a classe 7, a operação corrigida retornou 3.584 registros em janeiro de 2025. O teste cobre esse recorte do índice, sem pesquisa de pessoas. A [edição IOMAT de teste](https://www.iomat.mt.gov.br/portal/edicoes/download/19488) teve 36 páginas e 12 ocorrências por página distinta do termo Geografia. A existência de uma ocorrência não determina o efeito de um ato.
- O [ensaio de interpretação](RESULTADO-L4-FONTES44.json) usou a interface web gratuita do DeepSeek. As duas rodadas indicaram uso equivalente a US$ 0,000733872 na cota gratuita. Não foram emitidos recibos da API paga. O modelo web não foi identificado. Este ensaio não completa a cadeia de autoridade e auditoria do PR #48.

## Revisão técnica e reprodução

A revisão local de Engenharia encontrou cinco falhas. A versão revisada bloqueia números pessoais formatados em pesquisas temáticas, valida unidades SIDRA, verifica datas, janela e nuvens das cenas, preserva a última página vazia do PDF e rejeita títulos ou contagens bibliográficas inválidos. O teste MCP também revelou a necessidade de declarar saídas estruturadas e de respeitar a configuração de rede do ambiente. O SDK emitiu um aviso sobre a anotação interna de lifespan, sem falha na inicialização ou nas chamadas.

Execute na raiz após a [instalação](../../plugins/README.md).

```bash
python -m unittest discover -s tests -p "test_fontes44*.py" -v
python scripts/check_fontes44_mcp.py --ibge
```

**Exercício para o Micélio.** Repetir as consultas de município e Fundeb com o código 5107065. Conferir a mudança de ente e recusar a interpretação da receita prevista como paga. Em nova sessão, explicar a divergência entre os denominadores de bibliotecas municipais e públicas. Registrar entrega, compreensão, prática, retenção e revisão somente mediante confirmação do executor vinculado, conforme a missão #35.

A proposta acrescenta plugins locais instaláveis à #44. Os PRs #46 a #53 continuam separados. A revisão conjunta deve conciliar os contratos que se sobrepõem, em especial SIDRA, bibliografia e L4. Nenhum desses PRs foi alterado pelo conjunto de plugins.
