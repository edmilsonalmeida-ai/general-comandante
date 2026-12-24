# GENERAL-DADOS-PESQUISA-001 — MapBiomas e INPE (LAB)

## Escopo
Descoberta de metadados públicos, sem observações, mapas, polígonos, downloads, credenciais ou custos. A referência municipal identificada no catálogo é uma tabela de classes de cobertura, não dados de município consultado. Não usar como levantamento de árvores ou de infraestrutura escolar.

## Fontes primárias consultadas via busca web em 22/12/2026
- [MapBiomas Cobertura 30 m](https://brasil.mapbiomas.org/iniciativas-e-produtos/cobertura-e-uso-da-terra/cobertura-30m/cobertura/): coleção 11, série 1985–2025, tabela MAPBIOMAS_BRAZIL-COL.11-BIOME_STATE_MUNICIPALITY v1 publicada 12/08/2026, áreas em ha por classe/bioma/UF/município.
- [MapBiomas Uso de dados](https://brasil.mapbiomas.org/uso-de-dados/): referência de licença CC BY 4.0, confirmar licença específica do arquivo antes de reproduzir. [FAQ](https://brasil.mapbiomas.org/faq/?tema=dados) explica que as áreas podem divergir de áreas oficiais do IBGE; resolução espacial e acurácia não equivalem a exatidão cadastral.
- [INPE PRODES](https://data.inpe.br/biomasbr/prodes-monitoramento-anual-da-supressao-de-vegetacao-nativa/): supressão anual da vegetação nativa em todos os biomas; taxas e incrementos não são sinônimos.
- [INPE DETER](https://data.inpe.br/biomasbr/deter-monitoramento-diario-da-supressao-e-degradacao-de-vegetacao-nativa/): alertas de monitoramento diário, escopo Amazônia Legal/Cerrado/Pantanal/não-floresta amazônica. Alertas não são a taxa anual oficial.
- [INPE citações e licença](https://terrabrasilis.dpi.inpe.br/citacoes-e-licenca-de-uso/): referência do Programa BiomasBR CC BY-SA 4.0. Verificar versão/licença de cada camada; não há confirmação de licença de um arquivo efetivamente baixado.
- [TerraBrasilis WFS docs](https://terrabrasilis.dpi.inpe.br/download-de-dados/): documentação de GetCapabilities, WFS, versões e eixos. Não habilita chamadas WFS neste candidato. Ensaio anterior retornou HTTP 400, sem retry neste ciclo; não presumir disponibilidade ou acesso anônimo.

As consultas acima são leitura de páginas públicas renderizadas/indexadas via web search; **não constituem um recibo HTTP do parser nem validação live do adapter**. Não baixados XLSX, raster, shapefile, GeoPackage ou metadados WFS brutos. Sem prova de conexão ao serviço de dados.

## Candidato
Adaptador puro inativo por padrão, depende de callback injetado explicitamente. Apenas três URLs constantes para os catálogos documentais. Resposta HTTP 200 text/html UTF-8, identidade e teto de bytes; elementos explicitamente ocultos ignorados (não é renderizador CSS). Linha de tabela MapBiomas deve corresponder ao identificador e escopo da coleção. INPE exige conceitos no mesmo parágrafo. Sem requests automáticos, retries, URLs arbitrárias ou tratamento geoespacial. Recibos SHA-256 da resposta injetada e de metadados normalizados **não são prova de origem autenticada**.

Status de dados em todos os casos: dataset_not_fetched; valor e município nulos; unidade e ano de camada INPE nulos. Proibições: converter ausência em zero, somar alertas DETER como taxa anual PRODES, inferir legalidade, estimar árvores individuais a partir de pixels de 30 m, misturar coleções/versões.

## Portões posteriores
CI dos testes sintéticos; revisão independente; canário de documento bruto somente sob transporte autorizado limitado; validação de schema, licença, recorte e unidade do arquivo de estatística municipal; auditoria temporal e de qualidade; interface WFS somente após documentação, controle de credenciais e confirmação efetiva de acesso. Não homologado L4, não integrado à produção.
