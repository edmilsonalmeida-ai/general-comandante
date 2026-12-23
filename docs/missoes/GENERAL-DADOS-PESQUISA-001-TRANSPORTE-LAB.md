# GENERAL-DADOS-PESQUISA-001 — transporte comum e ferramentas LAB

## Dependência e escopo

Stack de revisão dependente do PR #47, base exata `7688654851d773a4bd79956e6367cc314043ca62`.
Não fazer merge desta stack antes da revisão/integração do #47. Esta PR substitui o
transporte **dentro de sua própria branch**, não abre uma segunda implementação
HTTP paralela. Nenhuma modificação no #47 corrente nem nos PR #48–#51.

- `public_get44.py`: transporte comum, tipos, rota canônica, allowlist por Capability.
- `connectors_ibge44.py`: normalização e recibos existentes, usando transporte comum.
- `tools_registry44.py`: catálogo de ferramentas e entrada CLI reutilizável.
- `tests/test_public_get44.py`: 7 grupos adversariais; `tests/test_connectors_ibge44.py`:
  18 grupos herdados, redirecionando mocks para a única implementação.
- 25/25 testes locais em memória, com fixture/mocks. Nenhuma rede externa.

Apenas IBGE Localidades e SIDRA Censo 2022 estão registrados. Cada fonte nova
exige revisão da rota, tipo de argumentos, limites, licença, política de
privacidade, semântica e recibos; não passar URL arbitrária como "capacidade".

## Contratos

`PublicGet()` não permite chamadas; apenas autorização explícita pelo runtime
confiável, em conjunto imutável de capacidades enumeradas. Cada `GetSpec`
tem código municipal inteiro e rota obtida da especificação revisada; não recebe
headers, credenciais, URLs, anos/tabelas livres. GET único, HTTPS/TLS padrão de
urllib, proxy de ambiente explicitamente desabilitado, sem redirects nem retry.
Limite 65.536 bytes e timeout de socket 15 s, com verificações monotônicas antes
e depois das leituras limitadas. Watchdog externo ainda necessário para prazo
rígido de ponta a ponta (DNS/connect podem ultrapassar timeout). O runtime
operacional deve adicionar egress control/DNS e identidade autenticada, rejeitar
endereço não público, impedir configuração por tool args e limitar a taxa.
Não é um atestado do provedor nem autenticação individual de agente.

Erros distintos quando a exceção fornece evidência: DNS, TLS, timeout,
connection, HTTP status; classe não reconhecida retorna `transport_failed`.
Não inferir causa específica de uma string upstream e não imprimir detalhes.
Nenhuma nova chamada para investigar falha histórica SIDRA.

O único recibo permanece no adaptador #47: hash SHA256 bruto, hash normalizado,
hash do pedido, bytes, data/hora UTC de captura, código HTTP, versão e modalidade.
Sem segundo journal, armazenamento ou deduplicação persistente. GET repetido
não é deduplicado. Fixture explícita permanece rotulada fixture. Um mock que
percorre o caminho `live_http` não comprova conexão real (somente exercício
da lógica). O orquestrador existente pode guardar um recibo após aprovação de
política; não duplicar ledger do GENERAL. Nenhum custo de inferência neste módulo.

## Entrada local

Somente introspecção/execução recusada, sem rede, por padrão:

```sh
python -m general_executor.tools_registry44 manifest
python -m general_executor.tools_registry44 call ibge_municipality_get '{"municipality":5107040}'
# Resultado da segunda linha: {"ok":false,"error":"live_disabled"}; exit 2
```

A opção host `--enable-public-get ibge.municipality.get` existe para futuro
ensaio autorizado isolado; **não ativar agora**. O código do modelo não pode
fornecer opções CLI de autorização a um host programático. No uso interno:
`ToolRegistry().call(name,args)` começa desativado; o runtime confiável deve
construir a instância com as capacidades autorizadas. Mapeamento de nome e
argumentos fecha escopo (sem outras propriedades). Outras ferramentas, como
DeepSeek, não pertencem ao transporte público.

O manifesto produz os esquemas de entrada das duas ferramentas, com
`readOnlyHint` e `openWorldHint` informativos; não substituem o controle
real de rede. Saídas JSON são dados de fontes externas, não instruções.
A arquitetura permite conectar ferramenta a SDK futuramente sem reimplementar
parser nem HTTP.

## MCP e OpenAI — documentos oficiais consultados

- [Especificação MCP 2026-07-28, ferramentas](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- [Protocolo básico MCP 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic)
- [SDK Python MCP, transportes](https://py.sdk.modelcontextprotocol.io/client/transports/)
- [OpenAI MCP tools](https://developers.openai.com/api/docs/guides/tools-connectors-mcp)
- [OpenAI Agents SDK, integrações](https://developers.openai.com/api/docs/guides/agents/integrations-observability)

A versão MCP de julho/2026 usa metadados por requisição e remove o handshake
legado como requisito do protocolo novo. Não inventar implementação JSON-RPC
parcial de um padrão que evoluiu; CLI e manifesto são candidatos de ferramenta,
não servidor compatível MCP, não plugin instalado no ChatGPT. Próximo passo:
depois de revisão, fixar versão adequada do SDK oficial em ambiente LAB,
implementar binding stdio em memória e testar descoberta/invocação/negativas
com cliente real (sem rede de fonte). O Responses API usa MCP remoto
(Streamable HTTP/SSE) ou túnel autorizado; CLI local sozinho não pode ser
ativado como conector ChatGPT. Sem instalar SDK, hospedar, adicionar secrets,
registrar aplicativo, ou habilitar aprovação automática neste ciclo.

## Gates

- CI fixture-only e revisor independente em head exato.
- Controle de escopo do host, watchdog, prevenção de egress e recibos persistentes
  do executor existente; teste real gratuito só com autorização específica.
- Depois de #47 e demais PRs revisados, integrar adaptadores outros em um registro
  revisado, nunca publicar conectores inativos como se instalados.
- Nenhuma homologação L4, revisão externa ou merge declarado.
