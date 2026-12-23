# GENERAL #44 - Catálogos educacionais INEP / FNDE (LAB v1.1)

## Escopo

Candidato de catálogo somente leitura, inativo por padrão, independente de
PRs #46/#47 e do broker/ledger. Não calcula indicadores, não acessa microdados,
não baixa ZIPs, não consulta escolas nem executa repasses. Não fornece API
universal do FNDE. Não há transporte de rede implementado: o host autorizado
deve injetar uma função limitada à URL fixa e fornecer `CatalogueResponse`.
Todo recibo resultante é marcado `injected_unverified`; não é autenticação,
prova de acesso real, autorização de missão ou auditoria de custo. A leitura
controlada separada descrita abaixo fornece a evidência real de catálogo.
Sem credenciais, gastos adicionais, configuração de alguma infraestrutura,
gatilhos ou bibliotecas novas.

## Operações

| Operação | Fonte oficial | Entrega |
|---|---|---|
| `inep_tdi_2025` | [Publicação TDI 2025](https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/indicadores-educacionais/taxas-de-distorcao-idade-serie/2025) | Ano 2025, publicação 26/02/2026, unidade percentual, conceito de denominador, links exatos de arquivos Brasil/regiões/UFs e municípios. |
| `fnde_catalogue` | [O que se pode acessar](https://www.gov.br/fnde/pt-br/acesso-a-informacao/dados-abertos/o-que-se-pode-acessar) | Datas de publicação/atualização e três famílias de programas PNAE, FUNDEB e PDDE, com assuntos descritos e referência pública da [tabela de repasses](https://www.fnde.gov.br/plataforma-antonieta-de-barros/dados/tabela-de-repasses). |

O [dicionário metodológico do INEP](https://download.inep.gov.br/publicacoes/institucionais/estatisticas_e_indicadores/dicionario_de_indicadores_educacionais_formulas_de_calculo.pdf#page=18)
descreve a taxa de distorção idade-série como razão entre matrículas acima da
idade recomendada pelo critério e o total correspondente. O denominador
exato, filtros, estágio e dependência administrativa da edição 2025 devem ser
verificados no arquivo original recuperado: não deduzir porcentagens,
numeradores ou denominadores dos links. A taxa não é população municipal.
Não confundir recursos transferidos pelo FNDE com despesa executada ou
prestação de contas auditada.

Todos os resultados de dados estão explicitamente `dataset_not_fetched`;
INEP valor, numerador e denominador numéricos são nulos, nunca zero.
FNDE `machine_data_interface_verified=False`. O catálogo descreve fontes,
não comprova disponibilidade numérica.

## Evidência da fonte e validação

Consulta pública ao catálogo INEP (GET 200) em 2026-12-22 23:02:54.841363 UTC;
227822 bytes, SHA-256 bruto
`698355bc6045808cf96008ab780cf1847969135a10e43c93b7bb63ba20f8faa5`.
O parser v1, executado em memória, identificou os dois links de
agregados e excluiu o de escolas. SHA-256 normalizado
`0070e766ed9b8461cb9422bb2d6c63305abaebe332b4ced3709f3f13ed9e774f`.

- Município: https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/2025/TDI_2025_MUNICIPIOS.zip
- Brasil/regiões/UF: https://download.inep.gov.br/informacoes_estatisticas/indicadores_educacionais/2025/TDI_2025_BRASIL_REGIOES_UFS.zip

Durante a pesquisa, um HEAD ao arquivo municipal e um GET limitado a 2 MB ao
arquivo Brasil/regiões/UFs devolveu HTTP 503; nenhum arquivo foi ingerido.
Não declarar os dados inexistentes, nem interpretar o erro como zero. Não
insistir de modo automatizado. Dados bloqueados até obter o arquivo autorizado
e verificar dicionário/legenda, tamanho, formato, versão e licença.

Consulta FNDE de 2026-12-22 23:03:31.693735 UTC (GET 200), 381138 bytes,
SHA-256 bruto `4c712392be777a9b428ff982d4385db33b06bb6b974b0a121eca8845ffc84978`;
o parser v1 validou as datas, os três títulos e termos dos assuntos.
SHA-256 normalizado
`deaf4e94c70ec4738ef02165fe911867000e25a55b7d5f58f50d92f00e3cc1b6`.
A página de governança do FNDE apresenta tabela de repasses com pesquisa
pública de UF, período e filtros adicionais; nenhuma API de dados estável
foi comprovada nesta rodada. Não há consulta real de repasses.

As duas páginas exibem licença
[CC BY-ND 3.0](https://creativecommons.org/licenses/by-nd/3.0/deed.pt_BR).
O componente guarda apenas informações descritivas e links, sem reproduzir ou
redistribuir páginas/arquivos. A licença dos arquivos de dados específicos não
foi confirmada; não presumir que a licença de página se aplique ao ZIP.

## Revisão v1.1 (offline)

O head `5d4df7e33b8d1cc33dce005c45d5d114b9385141` passou no CI
[51194322405/job 158121099040](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/51194322405/job/158121099040): 126/126 testes da suíte (13/13 educação), incluindo regressões para elementos ocultos e descendentes, termos deslocados para `aside`/outro parágrafo e charset explícito incompatível ou ambíguo. Revisão independente por outro agente: GO LAB inativo, 13/13 e 12 contraensaios negativos rejeitados. A v1.1 não foi submetida a novas consultas HTTP. Recibos 200 acima são exclusivos da v1, não prova live da v1.1. A extração de visibilidade trata attributes hidden/aria-hidden e regras explícitas inline, não renderiza CSS externo nem garante equivalência ao DOM de um navegador. Assuntos FNDE limitados a parágrafo/item explícito fechado e não a elementos vizinhos.

## Controles e próximos gates

- Operações sem parâmetro livre; URLs fixas, comparação exata de URL
  retornada, HTTP 200, UTF-8, HTML, encoding identity, limite 512 KiB,
  verificação de edição, escopo, rótulo, URL e licença, sem extração de
  scripts, erro sanitizado e ausência de retentativas no componente.
- O transporte fornecido pelo host deve impor allowlist, HTTPS, rejeitar
  redirects, limitar tamanho de leitura antes de alocar, garantir deadline e
  conferir status. O ensaio usou `urllib` com redirecionamento negado, leitura
  máxima 512 KiB + 1 e timeout I/O de 15s; não é transporte entregue.
- Se a fonte alterar rótulo, edição, data ou estrutura, falhar até revisão.
  Comparação de página não autentica bytes injetados e não prova autorização.
  O host deve guardar recibo e bytes no armazenamento aprovado se permitido;
  o módulo não retém conteúdo nem administra custo ou persistência.
- 13/13 testes unitários offline reproduzíveis: default disabled, escopo,
  drift/duplicação de link, licença, tags de script, datas, assunto do FNDE,
  tipo/status/tamanho/charset, valores nulos, hashes e ausência de API alegada.
- Próximo incremento INEP: obter arquivo agregado autorizado, verificar
  formato/colunas/legenda, extrair apenas Município (código validado) e
  indicadores do recorte; preservar denominador desconhecido como nulo.
  Verificar alterações/versionamento, supressão, distinção zero/ausência e
  falhas antes de produzir indicadores.
- Próximo incremento FNDE: localizar um export oficial com contrato e
  licença verificáveis ou manter bloqueado. Nunca tratar export de programa
  ou interface de prestação de contas como API genérica do FNDE.
- Antes de liberar operação: auditoria independente, mecanismo de evidência
  persistente, credenciais e autorização de runtime, ensaio de recuperação
  idempotente, L4 real e conciliação financeira conforme #44. Nenhuma
  identidade permanente ou homologação L4 é demonstrada por este candidato.
