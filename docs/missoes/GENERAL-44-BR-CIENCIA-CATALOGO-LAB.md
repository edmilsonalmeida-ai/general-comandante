# #44 — CAPES e SciELO (LAB inativo)

Incremento independente, sem transporte, credenciais, consultas automáticas, indexação
de pessoas ou acesso a texto integral. As projeções recebem dicionários; não certificam
origem nem integridade sem o futuro transportador comum. Nenhum recibo é fabricado.
Não reutiliza nem duplica o transporte de #47 ou #49.

## Fontes primárias
- [CAPES: catálogo 2021–2024](https://dadosabertos.capes.gov.br/en/dataset/2021-a-2024-catalogo-de-teses-e-dissertacoes-brasil)
- [CAPES: recurso 2024](https://dadosabertos.capes.gov.br/en/dataset/2021-a-2024-catalogo-de-teses-e-dissertacoes-brasil/resource/87133ba7-ac99-4d87-966e-8f580bc96231)
- [CAPES: dicionário DDI](https://dadosabertos.capes.gov.br/dataset/dbb9b83e-7779-4b99-89d2-1ff8099f36f6/resource/ffed0390-61b4-4823-99db-ea27e7cb8fad/download/metadados_btd_2021a2024.pdf)
- [CKAN DataStore](https://docs.ckan.org/en/latest/maintaining/datastore.html)
- [SciELO ArticleMeta: identifiers](https://github.com/scieloorg/articles_meta/blob/master/docs/source/api/article_identifiers.rst)
- [SciELO política de acesso aberto](https://www.scielo.org/en/about-scielo/open-access-statement/)
- [CAPES: Portal de Periódicos, perguntas frequentes](https://www.gov.br/capes/pt-br/acesso-a-informacao/perguntas-frequentes/portal-de-periodicos)

## Consultas públicas anteriores (22/12/2026 UTC)
Feitas separadamente do novo módulo; os hashes referem-se aos bytes obtidos na
consulta anterior, não aos fixtures abaixo. Nenhuma nova consulta efetuada.

| Operação CAPES | UTC | HTTP | Bytes | SHA-256 |
|---|---|---|---:|---|
| package_show | 22:48:41.881524 | 200 | 11975 | 378363b83e7a08fb3c3595e92bb9041377540647293d43eeffc5d7703d715aef |
| datastore_search, limit=0 | 22:49:31.465512 | 200 | 3296 | e462b6ed4e1ef029edeeb8acb014944dd3057a47ec1a5c850b68da2704bd462d |
| resource_show | 22:49:46.005049 | 200 | 847 | 073164f357a82b5cb9e00e59788884b12dd751df9b02f3dac80b55527947693e |
| CSV, leitura interrompida | 22:49:51.467965 | 200 (Range ignorado) | 4096 parciais | da656f4877e46163762d1c9abe2945c41a81daf478b14393ae68a8f2b1b85eea |

O catálogo respondeu 10 recursos; o recurso-alvo CSV 2024 declara 506649988 bytes.
A consulta DataStore retornou total=2000 e nenhuma linha (limit=0).
Esse total descreve a disponibilização pelo DataStore, não a população
do catálogo nacional. A leitura parcial confirma cabeçalho, não o conteúdo integral,
a licença individual, a cobertura temporal ou o número de teses. Nenhum nome/linha
foi persistido. Não há hash integral do CSV. AN_BASE não equivale automaticamente
à data de defesa. A licença do conjunto no portal não licencia o texto integral
das teses. O Portal de Periódicos não é uma API pública irrestrita.

SciELO: OAI legado HTTP 404; os dois pedidos HTTPS ArticleMeta (artigo por PID e
identificadores para GeoUSP, 2025) esgotaram o tempo. Não reexecutados, sem
alternativa HTTP insegura. A documentação da ArticleMeta sustenta o contrato
de identificadores, não a disponibilidade atual. O parser usa uma única página
restrita e permanece bloqueado para uso live; um PID cujo ISSN diverge é rejeitado
conservadoramente. A data de processamento não é data de publicação. DOI literal
opcional não é DOI resolvido/normalizado; nunca concatenar o DOI bruto em caminho\nde URL ou filesystem: uma futura resolução exigirá validação e codificação próprias.\nA deduplicação bibliográfica depende de
#49. Licença e texto integral não verificados. Não extrair título de periódico
como se fosse título de artigo.

## Teste e decisão
`python -B -m unittest discover -s tests -p test_br_science_catalog44.py -v`:
22 testes executados em memória, sem rede, OK (incluindo cinco regressões de auditoria). Dados CAPES nos testes são projeções parciais de campos
observados; o fixture SciELO é sintético e segue a forma documental. O contador
de recursos 1 no fixture não representa o catálogo real (10).
Critérios: identidade dos recursos, pacote explicitamente público, rejeição de\nrespostas CKAN contraditórias, contagem de preview limitada a 10^12, filtros SciELO\ncoerentes e operadores de período exatos, URL fixa, zero linhas, controle de metadados,
limites de página, datas, tipos estritos, isolamento de conteúdo não projetado,
negativa de cobertura, licença e fulltext. Não há ativação, merge, deploy,
efeito financeiro ou homologação L4 real. Próxima etapa: integração somente
após transportador central, revisão independente e verificação atual de fontes.
