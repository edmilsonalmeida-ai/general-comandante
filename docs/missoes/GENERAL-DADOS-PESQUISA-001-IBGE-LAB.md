# GENERAL #44 — conectores próprios IBGE / SIDRA v1 (LAB)

Status: **candidato inativo**. Sem credenciais, novos serviços, workflow, merge,
ativação em produção ou custo. Não é homologação dos agentes, persistência
distribuída, integração de outras fontes, nem SUPERTEST L4 real.

## Inventário e escopo

A issue #44 já registra as sete famílias de conectores; [checkpoint de pareceres e L4 7970890351](https://github.com/edmilsonalmeida-ai/general-comandante/issues/44#issuecomment-7970890351). A PR #46 separada
implementa o adaptador Firecrawl de fonte IBGE fixa, journal SQLite local e
ensaio entre runners efêmeros. O módulo desta PR não duplica seu journal:
consulta diretamente os serviços oficiais públicos sem Firecrawl. A main
contém #43 (broker), #45 (autoridade de despacho em LAB) e #42 (conciliação
somente leitura). Nenhum deles, por si, autoriza uma sessão/credencial real.

Primeiro incremento sem dependências novas, Python 3.12:
- `ibge.municipality.get`: código inteiro de 7 dígitos, prefixo de UF válido,
  nome e UF retornados pelo serviço Localidades; nenhuma inferência histórica
  sobre malhas; captura o instante da consulta, não inventa ano da geografia.
- `sidra.population_2022.get`: exclusivamente tabela 4714, território n6,
  variável 93, ano 2022, unidade Pessoas (MC=45), uma linha além do cabeçalho.
  Confirma município, variável, ano, unidade e UF. A legenda oficial de
  [Caracteres especiais da API SIDRA](https://apisidra.ibge.gov.br/home/ajuda)
  distingue `-` (zero exato) e `0` (zero calculado/arredondado), ambos count=0,
  `..` (não se aplica), `...` (indisponível) e `X` (inibido), estes count=null.
  A Ciência conferiu a documentação em 22:58:40.736416Z, HTTP200, SHA-256 bruto
  f4e3ebb74f63dfc7210c69ecba84f474afc4f85b7e657eb3cf16ce2cdc3ff691.
  As [convenções do Censo 2022](https://www.ibge.gov.br/biblioteca/visualizacao/livros/liv102161.pdf#page=5)
  também indicam `-0` (zero arredondado de dado negativo) e `x` (suprimido).
  Preservar os literais e estados distintos; não aceitar letras de faixa de
  valores sem metadados específicos. Ausência/supressão nunca vira zero.
  Contagens superiores a 203.080.756 (total nacional Censo 2022,
  [segunda apuração IBGE](https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Populacao_e_domicilios_Primeiros_resultados/Resultados_da_2a_apuracao_20231027/POP2022_Municipios_Primeiros_Resultados_20231222.pdf#page=1))
  são rejeitadas. Se o total nacional for oficialmente revisado, revisar a versão.
  O nome municipal SIDRA é rotulado upstream_only até comparação explícita
  com um valor fornecido pelo host (matched_supplied_reference). Divergência
  gera erro. Isso não autentica a referência fornecida: guardar os dois recibos
  de Localidades e SIDRA. O adaptador não faz uma segunda consulta implícita.
  Não confundir Censo 2022 com projeção
  presente ou outro indicador. Valor absoluto, sem denominador percentual.

Somente GET HTTPS em dois formatos exatos e fixos:
- https://servicodados.ibge.gov.br/api/v1/localidades/municipios/{codigo}
- https://apisidra.ibge.gov.br/values/t/4714/n6/{codigo}/v/93/p/2022
- [Tabela 4714](https://sidra.ibge.gov.br/tabela/4714)
- [Fonte metodológica IBGE Censo 2022](https://www.ibge.gov.br/estatisticas/sociais/populacao/22827-censo-demografico-2022.html)

`IbgeLab()` falha fechado sem transporte. O host autorizado pode instanciar
`IbgeLab(live=True)` para um GET público manual, sem autenticação de fornecedor.
Esse booleano não é prova de identidade, sessão ou autorização do agente.
Apenas para host LAB autorizado; nenhuma execução por agente nesta PR.
Fixtures explícitas ficam sempre marcadas como fixture mesmo quando usam
dados semelhantes aos observados. Não há CLI nem scheduler.

Guardas: operações/parâmetros tipados, sem URL arbitrária, sem credenciais,
sem redirecionamento (mesmo host), verificação URL final, status 200, JSON
UTF-8, encoding identity, limite 65.536 bytes, timeout de I/O de 15 s,
checagem de elapsed entre leituras delimitadas; no ambiente operacional,
um supervisor independente precisa impor deadline total. Rejeita campos
duplicados/NaN, tipos/estruturas malformados, excesso de linhas, dimensão/UF
divergente, valores inválidos, payload grande e erro de transporte; sem
retentativa automática ou fallback para números obsoletos.

Recibo tipado: adapter_version, operação, URL exata, captured_at_utc, HTTP
status, modo transporte, SHA-256 da solicitação canônica, hash dos bytes brutos,
hash normalizado, raw_bytes e classificação de custo (GET público sem contador
pago; infraestrutura local não auditada). Não inventa identificador de
provedor. O hash bruto não é hash de JSON reformatado. Sem banco/cache/ledger:
duas invocações explícitas podem fazer dois GETs. A camada de host deve
armazenar o resultado original e garantir deduplicação, lease/ACK e controles.

## Evidência de referência separada (não execução deste adaptador)

Pesquisa Ciências no ciclo 22/12/2026: GET direto do endpoint SIDRA
tabela 4714 para município 5107040, resposta HTTP 200 às
2026-12-22T22:48:36.383563Z, V=85146, D2C=93, D3C=2022, MN=Pessoas.
SHA-256 bytes brutos:
0939d44ae5e2338322aaa72b7f686939494302eae85a8924b809fc97cb76657e.
A referência de Localidades foi verificada no cache oficial web nesta rodada.
A prova de Localidades ao vivo por três runners na #44 anterior é
[run 51187059658](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/51187059658).
Os testes de CI exercitam fixtures e comportamento HTTP mock, não rede.
A evidência original de Primavera não foi repetida. Após revisão independente
por IA (GO só canário LAB) e [CI 131/131](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/51192872717/job/158116154550),
o próprio adaptador v1.1, código do head 50d684c4fea9c28cecf3393eaf309acd5893af18,
teve **uma única chamada por endpoint**, em Cuiabá, código 5103403.

| Operação própria | Resultado | Evidência |
|---|---|---|
| Localidades | PASS live | GET https://servicodados.ibge.gov.br/api/v1/localidades/municipios/5103403 ; HTTP 200; Cuiabá/MT; 442 bytes; 2026-12-22T23:02:25.171469Z |
| SIDRA população 2022 | BLOCKED live | Uma tentativa ao endpoint tipado de Cuiabá; `transport_failed`. Não houve retorno HTTP validado nem recibo/resultados do adaptador. Não repetir sem condição nova; a consulta independente anterior da Ciência não substitui o canário próprio. |

Localidades request SHA-256: 5ba021e8883a014bcffd133680443cd4d4645fa9fbf7f6854fdb110619184a52;
raw SHA-256: fbe7a429261af76427495e882c6371c0be528d1d4285a4b1b9728777add9b2e3;
normalized SHA-256: 8441c9bc015d278d8827be46498e4be904855d8bad9653a85986b49bc3597ce1.
Modo: live_http, GET público não metrado, nenhuma credencial/ID de provedor
necessários. Não reter corpo bruto na PR pública; o host ainda precisa
armazenar bytes e recibo de forma autorizada.

O código sanitiza URLError/TimeoutError/OSError/HTTPException para
`transport_failed`. O ensaio registrou apenas o código sanitizado e encerrou;
não há trace seguro recuperado, portanto não inferir DNS, TLS, timeout
ou indisponibilidade do site. Ajuste futuro: classificação por subtipo
observado (DNS/TLS/socket timeout/conexão/outro), sem expor texto bruto do
erro, URL privada ou segredo; testar em fixture, sem nova chamada para
diagnosticar um ensaio já encerrado.

## Plano leve para as sete famílias (propostas, não integrações)

1. G2/G3: este primeiro adaptador e testes adversariais.
2. OpenAlex/Crossref: metadados/DOIs, desduplicação, distinguir referência,
   resumo, acesso aberto e leitura de texto integral. Só habilitar serviços
   após validação das chaves, termos, limites e custo gratuito específicos.
3. INEP/FNDE: catálogo/datasets versionados, dicionário e unidade, ano de
   referência e cobertura; nunca publicar dados individuais ou usar chave
   da escola. Produzir indicadores agregados reproduzíveis.
4. SciELO/CAPES: descoberta bibliográfica por fonte legítima; autenticação
   institucional/contratos e acesso ao texto separados da metadata.
5. MapBiomas/INPE: catálogo e leituras com coleção/sensor/legenda/grade,
   resolução, geometrias e limites; não presumir área/escala nem converter
   raster sem método documentado; processamento grande em trabalho separado.
6. DataJud/Diários: validar termos de cada provedor, agregados sem dados
   pessoais, distinguir metadados de inteiro teor, publicação de validade
   normativa e jurisprudência da questão examinada. Nada de scraping que
   contorne restrições.
7. DeepSeek: revisão independente (IA, não revisão humana), sem execução
   antes de conciliar ledger + extrato da chave GENERAL e autorizações.
   Sem uso de credenciais CoorDIA/HÓRUS.

Arquitetura: catálogo versionado sem concessão de permissões; interface
tipada por operação, capability explícita e negação por padrão. Host deriva
identidade/runtime/manifesto/sessão verificada pelo broker #43, não pela
entrada do solicitante. Envelopes devem vincular missão/tarefa, escopo,
parâmetros estritos, intenção, classificação pública agregada/bibliográfica,
prazo/teto, versão, hash e autorização de preço no caso pago. Persistir bytes
brutos e normalização versionados por hash em storage autorizado, metadados
de fonte, período/unidade/recorte, status/limitações e recibo; cache isolado
por domínio/consulta/versão, TTL e revisão de dataset, jamais dado antigo
sem marcação. Compartilhar com Micélio só referências autorizadas e provas
sanitizadas. Journal/ledger único e fencing de leases em PostgreSQL (futuro):
transação atômica reserva/dispatch, commit resultado/recibo, ACK idempotente,
recuperação apenas em sessão elegível. Não duplicar #46 SQLite nem promover
#45 fixture a modalidade live. Retentativas GET somente sob contrato de
custo gratuito, idempotência e orçamento de tentativas; POST pago ambíguo
mantém reserva e bloqueia repetição até conciliação.

## SUPERTEST L4 (planejado; nenhuma chamada paga nesta PR)

A. Antes da rede: testes de schema, allowlist/SSRF, redirects, tipos estritos,
oversize/deadline, erro HTTP, dimension drift, ausência/supressão não é zero, zero simbólico preservado,
hash, fixtures explicitamente marcadas e isolamento. Comparar uma consulta
pública conhecida com seu comprovante, sem repetir só para obter um número.

B. Ensaio de cinco turnos, preservando o protocolo alternado GPT–DeepSeek
anterior: 1) GPT propõe transcrição de fatos/contrato com evidências públicas,
2) DeepSeek verifica fontes e formula objeções, 3) GPT resolve divergências
somente com evidência, 4) DeepSeek contesta método/risco de falso positivo e
privacidade, 5) GPT sintetiza decisão GO/NO-GO por capacidade. Cada turno
vinculado ao digest anterior + missão + request hash; voltar a ler evidências
em vez de aceitar afirmações do modelo. Se o titular desejar cinco
requisições DeepSeek distintas (mais que dois turnos pagos), é outra
configuração e precisa estar considerada no teto e na autorização.

C. Gate de pagamento: consultar termos e tarifas oficiais no momento
do despacho, [pricing](https://api-docs.deepseek.com/quick_start/pricing/) e
[balance](https://api-docs.deepseek.com/api/get-user-balance/);
não divulgar chave. Usar teto agregado existente e reconciliação da chave
efetiva; estimativa não equivale a saldo de fatura. Reservar custo máximo
antes do POST a preço peak/cache miss, limitar input comprovável e output,
desabilitar ferramentas/web e pensamento se a avaliação não exigir; capturar
ID de resposta/modelo, input-cache hit/miss, output, tariff revision, cost e
recibo. Sem reexecução quando outcome desconhecido. Rejeitar JSON inválido,
resposta truncada, tokens ausentes, ID repetido, custo não reconciliado e
resposta que instruir alteração de permissões ou gasto. Nenhum conteúdo de
documento privado no prompt.

D. Distribuição operacional: agente histórico autenticado A usa fonte
legítima; armazena raw e recibo, envia ref para B; outro runtime verifica e
ACK; interromper A antes/depois do commit, recuperar sem nova consulta
metrada, negar nonce/replay/escopo oposto/revogação; revisão independente
de evidências e aprendizados Micélio com avaliação de retenção. Laboratório
em runner efêmero não comprova identidades permanentes.

Sem execução real das camadas B-D e sem conciliação financeira, L4 permanece
NO-GO. Não encerrar #44, #35, #26 nem atribuir resultados a agentes históricos.
