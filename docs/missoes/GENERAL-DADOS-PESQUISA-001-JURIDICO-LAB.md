# GENERAL #44 — catálogo jurídico IOMAT / STJ v1 (LAB)

Status: **adaptadores de metadados candidatos e inativos**. Não é um
buscador jurisprudencial, determinador de vigência, parecer jurídico,
conector ChatGPT instalado nem uma integração de executor autenticado.
Sem credenciais, banco, chamada paga, rede padrão, CLI, workflow novo ou
merge. [Pareceres da missão #44](https://github.com/edmilsonalmeida-ai/general-comandante/issues/44#issuecomment-7970890351).

## Escopo e fonte oficial

### IOMAT — Diário Oficial / Diário Justiça de Mato Grosso

[OpenAPI Transparência IOMAT v1](https://api.iomat.mt.gov.br/transparencia/swagger.json),
especificação oficial consultada no ciclo 22/12. O contrato GET para
diários e edições documenta os campos de catálogo e coleção. Implementação
aceita coleção em array ou envelope `data` + metadado `collection`;
não presume completude. Somente as operações abaixo:

- `iomat.diaries.catalog`: GET
  https://api.iomat.mt.gov.br/transparencia/v1/diarios.
  IDs revisados 1 e 5, nomes institucionais apenas. Novo diário/variação de
  catálogo deve passar revisão antes de ampliar allowlist.
- `iomat.editions.by_day`: GET
  https://api.iomat.mt.gov.br/transparencia/v1/diarios/{diario_id}/edicoes?data={YYYY-MM-DD}&limite={N}.
  ID inteiro revisado (1/5), dia canônico de 1900 a 2100 e limite 1–20
  (default 3). Apenas primeira página, sem paginação automática; nenhum
  link do servidor é seguido. Uma resposta curta não prova ausência de
  outras edições. Total upstream, quando presente, é informativo.

Edição: ID, número, dia informado, páginas se presentes e rótulo institucional
estreito de suplemento. Não divulgar nomes/processos/trechos. Sem páginas
PDF/HTML, capa, matérias, texto, URLs de conteúdo nem busca por pessoa.
Rótulos fora da gramática aprovada são bloqueados para revisão em vez de
extrair texto livre. A chave é `iomat:edition:diary_id:edition_id`;
**mesma data e número com IDs distintos são edições/cadernos distintos**.
A data de edição é metadado, nunca a data de julgamento, publicação
individual de ato ou vigência; esses campos permanecem nulos.

### STJ — Portal de Dados Abertos, Corte Especial

[Catálogo oficial Espelhos de acórdãos, Corte Especial](https://dadosabertos.web.stj.jus.br/dataset/espelhos-de-acordaos-corte-especial),
[API CKAN](https://docs.ckan.org/en/latest/api/index.html).
GET fixo autorizado para metadados de pacote somente:
https://dadosabertos.web.stj.jus.br/api/3/action/package_show?id=espelhos-de-acordaos-corte-especial.

Valida HTTP200 **e** success=true, sem objeto error, nome exato do pacote,
identificador CKAN UUID, title conhecido, private=false, estado ativo quando
informado e license_id cc-by (declaração do fornecedor; mudança exige revisão).
Até 200 recursos de catálogo, sem arquivos de acórdão, CSV/ZIP/JSON
baixados, inteiro teor, pesquisa nominativa, ementa ou download automático.
Projeção reduzida: resource UUID, filiação ao pacote se informada, arquivo
no padrão institucional AAAAMMDD.json/zip ou dicionário aprovado, formato,
tamanho/last_modified opcional, hash de metadado. Não expõe URL de download,
autor, mantenedor, e-mail, descrição livre ou textos de casos.

O STJ esclarece que os arquivos são extrações históricas/atualizações
mensais e podem conter o mesmo acórdão mais de uma vez. Data extraída do
nome do arquivo = **data de extração**, não data do julgamento/publicação;
metadata_modified/last_modified ficam como literal (não presumir fuso).
Nenhum ID de caso é coletado, nenhum acórdão é interpretado, nenhum
contador de recurso representa número de julgados. Deduplicação aqui
atinge apenas metadados de catálogo por fonte + pacote + resource ID e
hash da projeção, não acórdãos. Uma futura leitura de corpus exige política
de minimização, licença, versão, método, identidade própria, revisão legal
e tratamento de duplicações por ID de acórdão.

## Contrato leve e limites

`LegalCatalogLab()` nega dispatch por padrão. A classe só produz três GET
specs tipadas, pelo domínio e caminho fixos, sem hostname, URL, query de
busca, segredo, nome, ID de processo, SQL, comando ou arquivo arbitrário.
Não há import de urllib/requests, sockets ou browser. O callback deve ser
provisionado por host confiável; specs pedem GET, timeout de 15 s, 262.144
bytes máximos. O host precisa aplicar TLS, egress restrito, no redirects,
limite de leitura, deadline, política de sessão e custo. O parser verifica
claims de snapshot: URL final exata, zero redirects declarado, status 200,
JSON UTF-8, identity encoding, tamanho, timestamp UTC opcional do host;
recusa tipos inválidos, JSON duplicado, não finito, schema drift e
falhas. Não segue URLs ou repete chamadas após falha. Um snapshot fornecido
pelo host continua rotulado `host_supplied_unverified`, nunca prova de
rede/ator por si só; fixture continua fixture. Data de parsing e instante
UTC declarado de recebimento ficam separados. Sem cópia de transporte
genérico de #47, sem tocar #46, #48 ou #49; integração posterior deve
extrair um transporte compartilhado de contratos aprovados.

Recibo: operação/versão, URL, hashes da solicitação, bytes brutos e projeção,
UTC, modo/claim de HTTP, tamanho e classificação de custo. O hash por
linha `metadata_sha256` abrange apenas a projeção, não o conteúdo do
diário/acórdão. Duplicatas do mesmo source_key e versão projetada
colapsam, com contador; conflitos de versão dentro de snapshot rejeitam.
Versões entre snapshots devem ser preservadas pelo futuro journal.
Nenhum armazenamento distribuído, cache, deduplicação de despacho ou
agente vinculado implementado. Não usar catálogo para conclusões sobre
validade, prazo, voto, precedência, vigência ou jurisprudência.

## Evidências externas já obtidas (não são testes deste código)

Conforme [checkpoint 7970890351](https://github.com/edmilsonalmeida-ai/general-comandante/issues/44#issuecomment-7970890351)
e parecer do Cérebro:
- IOMAT catálogo HTTP200, 276 bytes, IDs 1 e 5; raw SHA256
  9a656d4ade7cb5981e028d18d8c7585b470d69cbc14c6128ee4d50953a25b847.
- IOMAT edições dia 18/12/2026, GET
  https://api.iomat.mt.gov.br/transparencia/v1/diarios/1/edicoes?data=2026-12-18&limite=3,
  HTTP200 22:49:34Z, 10.542 bytes, IDs 19500/19499/19498, todos número
  29380; raw SHA256 d15df12756f77095aaf785f792e5d1adb3ae1349f610cba3e944b48cf8a36c96.
- STJ CKAN pacote fixo HTTP200, 43.312 bytes, 57 recursos e atribuição
  CC-BY observados; SHA256 ce3351ce578872be2a47e3bdfc68468ecc861b515bce2570d9193518d1bba92b.
  A página institucional confirma metadados de extração e atualização,
  não cobertura de decisões.
- Os corpos brutos anteriores não foram retidos. Fixtures são projeções
  sintéticas de campos e identificadores selecionados da observação e da
  documentação, não replay byte exato. Não repetir os GETs só para criar
  fixtures, nem atribuir resultados ao adaptador ainda inativo.

DIOPRIMA: www.primaveradoleste.mt.gov.br/Publicacoes/Dioprima-71/ foi
observado HTTP200, edição 3444, mas sem contrato estruturado/estável
comprovado. Adiado, sem scraper/OCR/download. DataJud: **não implementado**
diante das restrições do [termo de uso CNJ](https://datajud-wiki.cnj.jus.br/api-publica/termo-uso/);
nenhuma coleta nominativa. Diários oficiais federais e outras Cortes
não são cobertos pelo contrato.

## Gate operacional e L4

15 testes locais de parser/fixtures, transporte injetado, schema, ausência,
limites, idempotência de identidade de catálogo, rótulos/datas, colisão,
CKAN success vs HTTP200 e não exposição de links/conteúdo. CI do draft
a verificar. Nenhuma prova própria de rede, host real, persistência, sessão,
Micélio, DataJud ou DeepSeek. Revisão independente e canário próprio por
capacidade somente quando houver novo contexto/autorizações e não duplicar
consultas. Sem fatura conciliada, L4 GPT–DeepSeek continua bloqueado.

## Revisão independente — v1.1

Correções solicitadas pelo Cérebro: rejeição de overflow de float JSON (1e400), media type com charset diferente de UTF-8, carimbo de recepção futuro, rótulo de suplemento com sequência arbitrária e metadata de paginação incompatível com a página retornada. Testes adversariais incluem HTTP 400/403. Mantidos 15 grupos de testes, com casos adicionais. Timestamp de fixture relativo ao relógio, sem introduzir HTTP ou rede. Rótulo desconhecido continua NO-GO para parser; nenhuma leitura jurídica ou validação de transporte ao vivo é reivindicada.
