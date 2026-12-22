# GENERAL-DADOS-PESQUISA-001 — bibliografia por DOI, LAB

**Estado:** candidato puro, inativo. Issue #44. Sem merge, operação externa, credenciais, busca tarifável, download de texto integral ou chamada a modelos. Não é plugin publicado, agente permanente, revisão científica ou homologação L4.

## G0 — Escopo e decisões

- Continuidade do parecer temporário Ciências/Micélio e da issue [#44](https://github.com/edmilsonalmeida-ai/general-comandante/issues/44). Não se confunde com a identidade permanente do Micélio.
- O PR [#47](https://github.com/edmilsonalmeida-ai/general-comandante/pull/47) é outro incremento, IBGE/SIDRA. Reusamos os invariantes: operações tipadas, URL exata, ausência distinta de zero, hashes do pedido/bytes/valor, status explícito e fixture separada de live. Não importamos nem alteramos esse candidato. A `main` em 52f66920b3680fe864bd02547b84413325554750 não tem transporte genérico aprovado. O PR [#46](https://github.com/edmilsonalmeida-ai/general-comandante/pull/46) é de Firecrawl, não de singleton DOI.
- Não duplicamos cliente de rede: `connectors_biblio44.py` é biblioteca pura, com callback explícito de fixture e **sem modo live**, sem HTTP client, API key, sessão de fornecedor, CLI, workflow ou integração com broker. Por padrão, uma consulta falha `live_disabled`. Não há auto retry nem deduplicação falsa de efeitos externos. O futuro transporte comum exige autorização e controle de host independentemente comprovados.

## Prova pública anterior (não executada pelo código deste PR)

Em 22/12/2026, uma consulta GET pública por DOI foi registrada por cada fonte, sem chave, sem busca e sem gasto. O registro de prova abaixo contém apenas metadados bibliográficos públicos e a integridade da resposta observada:

| Fonte / pedido | Horário UTC | Estado e bytes | SHA-256 do corpo original |
|---|---|---|---|
| [Crossref work](https://api.crossref.org/works/10.11606/issn.2179-0892.geousp.2025.232084) | 22:48:29.655411Z | HTTP 200, 4.278 | `a27cc1c2e80d4a254087f3568eb3014b1720bd6349127f17be864e06ce84f00c` |
| [OpenAlex work](https://api.openalex.org/works/https://doi.org/10.11606/issn.2179-0892.geousp.2025.232084) | 22:48:32.942260Z | HTTP 200, 13.662 | `9357deff9bd902e46a1f5fa470a2b66bf2e117b28cbdbca6177956cdb8b5ffc1` |

Ambos retornaram DOI `10.11606/issn.2179-0892.geousp.2025.232084` (GeoUSP, 2025; artigo Por uma Educação Geográfica Poderosa). Crossref indicou título em português, inglês e espanhol, data 2025-07-02 e tipo journal-article. OpenAlex indicou ID W7213534529, ano 2025 e OA diamond. Isso não atesta licença, texto lido, qualidade científica ou ausência de retratação. Os fixtures do PR são **projeções reconstruídas** dos campos verificados, não os bytes da prova anterior. Seus hashes são hashes dos fixtures, não extensões dos hashes HTTP acima. Não repetimos GET para implementar/testar o candidato.

## Contrato

```python
from general_executor.connectors_biblio44 import BiblioLab, RawResponse, CROSSREF, OPENALEX, combine_same_doi
# Em teste: injetar callback local que retorna RawResponse com JSON de fixture.
# Não usar callback para chamar rede: a etiqueta não comprovaria transporte ou custo.
lab = BiblioLab(fixture_transport=local_fixture)
a = lab.lookup(CROSSREF, "10.11606/issn.2179-0892.geousp.2025.232084")
b = lab.lookup(OPENALEX, a.value.doi)
group = combine_same_doi(a, b)
```

- DOI canônico ASCII conservador (até 256 caracteres; `10.` + prefixo de 4–9 dígitos + sufixo permitido). Aceita DOI nu, `doi:` e `https://doi.org/` com caixa normalizada. Rejeita URL genérica, query, fragmento, escapes percentuais de entrada, caracteres não permitidos, espaços/controle, segmentos vazios, `.` e `..`. DOIs válidos fora desse subconjunto exigem revisão explícita; nunca transformar silenciosamente em busca. A codificação de path é feita apenas após validação.
- Crossref: somente `https://api.crossref.org/works/{doi}`; OpenAlex: somente `https://api.openalex.org/works/https://doi.org/{doi}`. O DOI retornado deve coincidir exatamente após normalização. Nenhum endpoint de pesquisa, lista, conteúdo, rerank ou expansão.
- Envelope de fixture: URL final igual ao pedido e ausência explícita de redirecionamento; status 200 exato; `application/json` e UTF-8; encoding `identity`; limite de corpo de 256 KiB; rejeição de chaves duplicadas, números não finitos e campos inválidos. Não implementa nem reivindica prova HTTP, prevenção de redirect ou limite de I/O do futuro cliente; exige validação também no cliente, ANTES do download, com allowlist, redirects proibidos, timeout/watchdog, limite de bytes e credenciais ausentes. A indicação de fixture não pode autenticar callback externo.
- Resultado: DOI, ID da fonte, títulos, data/ano (com precisão real e ausência preservada), tipo e indicadores reportados de OA/retratação quando presentes. Não retorna autores, filiações, nomes de pessoas, abstracts, URLs de texto, PDF, licenças supostas ou dados privados. Títulos são metadados públicos, não instruções: tratar como dados não confiáveis. `evidence_level=metadata_only`; `fulltext_verified=False`; `license_verified=False`. `provider_retraction_flag=False` ou `update_notice_present=False` não são prova de ausência de retratação. O Crossref informa a presença de relações, não interpreta aviso como retratação do próprio registro.
- Dedup por DOI exato apenas: guarda os dois registros e seus recibos, com conflitos de data/ano/título/tipo reportado indicados, sem apagar divergências. Os tipos brutos pertencem a taxonomias distintas e o rótulo diferente não prova estudos diferentes nem semântica igual. Ausência não equivale a conflito. A distinção entre artigo, manifestação, tradução, pré-print e família de estudos não é resolvida automaticamente; DOIs distintos não são fundidos. `study_family_id=None` documenta lacuna.
- Evidência inclui operação, versão, URL, timestamp de processamento local, status, modo, tamanho, hashes de pedido, bytes e normalização. A junção revalida invariantes de WorkMetadata e Evidence, inclusive tipos, identificadores por origem, datas, UTC válido não futuro, hashes, evidência de metadados e flags de licença/texto integral obrigatoriamente falsas. Um hash recalculado pelo chamador não contorna essas restrições; ainda não é assinatura/atestado de origem. Contradições conhecidas entre `is_oa` e `oa_status` são recusadas antes de retornar ou combinar os dados. Ela não faz chamadas, e rótulo `fixture_no_charge` nunca autoriza live.

## Documentação primária e próximos gates

1. Crossref [REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/), [acesso e limites](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication): singleton público sem chave, 5/s DOI e 1/s busca, concorrência 1. Se houver autorização de consulta futura, usar cache, limites do fornecedor, 429/backoff e nenhuma repetição automática de despachos ambíguos.
2. OpenAlex [autenticação](https://help.openalex.org/api/authentication/) e [custos](https://help.openalex.org/access/example-costs/) atualizados em dezembro de 2026: singleton gratuito; list/search/content têm contabilização de franquia, por isso não estão presentes neste candidato. Não criar chave nem ativar consumo adicional. A licença CC0 dos metadados OpenAlex não licencia o artigo de terceiros.
3. [Crossref Retraction Watch](https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/) e [OpenAlex pulled works](https://help.openalex.org/data/works/pulled/) são necessários para revisão crítica futura. Ausência de flag é insuficiente. A consulta por DOI não equivale a revisão sistemática.
4. Futuro transporte único após integração/revisão do #47 e dos componentes de despacho: testar allowlist real, tamanho, encoding, redirects, proxy, timeouts e autenticação/autorização de agente; testar 429/404 sem promoção de resultado; persistir recibo sem duplicação e validar retomada. Nenhuma execução live deste candidato, nem teste pago.
5. SciELO/CAPES precisariam de conectores próprios e aceites específicos: SciELO OAI legado devolveu 404, ArticleMeta HTTPS dois timeouts no ensaio público; CAPES catálogo e esquema responderam 200, mas a visão DataStore retornou 2.000 registros, potencial prévia, e o CSV 2024 integral tem 506.649.988 bytes. Não confundir prévia com universo; carga streaming/snapshot integral exige recursos e autorização. [SciELO ArticleMeta](https://github.com/scieloorg/articles_meta/blob/master/docs/source/api/article.rst); [CAPES catálogo](https://dadosabertos.capes.gov.br/en/dataset/2021-a-2024-catalogo-de-teses-e-dissertacoes-brasil).
6. Revisão independente do candidato inicial: adição de seis conjuntos de regressão específicos para objetos/receipts forjados, inclusive hashes recalculados, e conflito OA/tipo. Não aprovação operacional.
7. Antes da operação: revisão independente, demonstração real da persistência no broker e do ciclo Micélio, validação de licenças, isolamento de domínios e políticas de custo. Aceite técnico deste incremento somente por suite de fixtures; homologação L4 permanece pendente.
