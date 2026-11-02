# HÓRUS ANUBS — G7 | Parecer FINAL após execução DeepSeek real
**Data:** 02/11/2026 · **Projeto exclusivo:** GENERAL/HÓRUS. Regra nº 1 de isolamento total do CoorDIA respeitada. **Sem dados clínicos nem genômicos pessoais.** Não indicar intervenções ou tratamentos.

## Pergunta da pesquisa
O processo evolutivo responsável pela transformação/redução dos caninos hominíneos usou um mesmo padrão de alteração biológica ou um mecanismo molecular compartilhado com o processo que permitiu a linhagens SIV atravessarem barreiras entre primatas não humanos e humanos?

## Provas técnicas verificáveis
- GitHub Actions **push run** [#41541707700](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41541707700), commit exato `c28cfdc87939dbf95a24608a055079a6bb281fcd`.
- `windows-lab` SUCCESS: suite **20+9+15+13+19 = 76 testes PASS** e preflight no runner `GENERAL-LAB-WINDOWS`, separado do CoorDIA.
- `g7_ubuntu_public_audit` SUCCESS: **19 testes PASS** (repetição independente em GitHub-hosted), consulta real pública ao Europe PMC.
- `g7_comparative_deepseek_once` SUCCESS: **2 chamadas REAIS** ao mesmo modelo `deepseek-v4-pro`, papéis A e B; primeira 3.614 tokens, segunda 5.322, total 8.936 tokens registrados. Uma tentativa válida por consulta; nenhum terceiro revisor independente.
- Reserva conservadora estimada pelo script: US$ 0,04819; **não confundir reserva com fatura efetivamente debitada**. Teto autorizado US$ 0,20.
- Artifact ORIGINAL [#13187291730](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41541707700/artifacts/13187291730): `horus-g7-comp-evolution-public-only`, ZIP de 4.700 bytes, SHA-256 `87e67d72bf68cf4126684f8b0f23f638059115b3a7b99da1f89e3a60ea8f5907`. Internos: `horus_g7_primary_sources.json` SHA `9862cb3c367e95a86c6ca55d0bfdb124979d713f13e785c7fc1a7e11835272f4`; `horus_g7_pareceres_publicos.json` SHA `c0ab873dda258e6dfcabe5b54b4d5eb13b0fa2aa81aa00845658313e0b22ce1c`. O arquivo original não foi editado.
- Registros corrigidos de observabilidade: o wrapper GitHub `fetch_commit_workflow_runs` lista apenas execuções **pull_request**, nas quais o job pago aparece SKIPPED. O mesmo commit teve um evento **push**, com job pago SUCCESS. Usar GET `/actions/runs?head_sha=<SHA>` e verificar o campo `event` evita o falso diagnóstico de ausência de execução.

## Protocolo de fontes / limites de acesso
Dentre seis artigos científicos selecionados, o executor obteve automaticamente `fullTextXML` com DOI, hash, **seções de métodos e resultados** de dois:
1. Nishihara et al., *PLoS Genetics* (2016), DOI `10.1371/journal.pgen.1006380`, PMCID PMC5065162 — três elementos transponíveis cooperam como enhancer de `wnt5a` no desenvolvimento do **palato** mamífero; **não demonstra origem retroviral do fenótipo canino**.
2. Warren et al., *eLife* versão de registro (2025), DOI `10.7554/eLife.93316`, PMCID PMC12077880 — reconstruções ancestrais/experimentação de variantes **CD4** na resistência de primatas à entrada de lentivírus; **não demonstra papel dental**.

**Pendências corretas de fonte original no executor**: Suwa et al. (2021, DOI `10.1073/pnas.2116630118`), Etienne et al. (2013, DOI `10.1016/j.chom.2013.06.002`), Sauter et al. (2009, DOI `10.1016/j.chom.2009.10.004`) e Sato et al. (2018, DOI `10.1128/JVI.01905-17`) retornaram HTTPError na API de XML Europe PMC. **Esses artigos podem ser lidos por PMC HTML/editor/PubMed, mas NÃO foram recuperados integralmente pelos agentes por esse caminho.** Nunca escrever "refutados" por falta de acesso. A revisão do GPT examinou conteúdo dos artigos pela via web separadamente. Figuras e suplementos não foram integralmente extraídos pelo G7.

## Resultados originais sem edição
- DeepSeek papel **A**: `ANALOGIA_APENAS`. Contrapôs cronologia, distinção genoma viral × hospedeiro, suporte de TEs apenas no palato e ausência de identificação de gene dental ancestral causal. Declarou ausência de dados primários de quatro artigos e genotipagem ancestral.
- DeepSeek papel **B**, após receber A: `ANALOGIA_APENAS`. Confirmou que Nishihara não trata redução de caninos e Warren não implica desenvolvimento dentário. Contestou explicitamente extrapolações do A a fontes não disponíveis no pacote automatizado.
- Ambos retornaram listas `evidence` vazias e contrapontos metodológicos: não tratar ausência de identificação de mutação comum como prova experimental de que compartilhamento seja impossível.

## Auditoria epistemológica FINAL feita pelo GPT, independente do rótulo da API
**O que os dados demonstram:**
- Uma transformação fóssil de caninos/dimorfismo ocorreu em hominíneos antigos (Suwa 2021). **Não foi identificado seu evento genético causal.**
- SIVcpz e HIV-1 têm história de adaptação viral, incluindo perda/reorganização de genes e modulação das barreiras antivirais em etapas diferentes (Etienne 2013; Sauter 2009; Sato 2018). Essas são **mudanças no genoma do vírus**, não no gene dental do hospedeiro.
- Hospedeiros primatas também acumularam variantes **CD4** sob pressão de SIV, modificando resistência celular (Warren 2025): este é um exemplo de **evolução do hospedeiro causada por pressão viral**, mas nada demonstra conexão com fenótipo dental.
- Elementos transponíveis foram cooptados em regulação craniofacial no palato (Nishihara 2016), mas transposons/SINEs não são automaticamente retrovírus endógenos e o fenótipo palatal não equivale a caninos.

**O que NÃO foi demonstrado:**
- Mesmo locus, alelo causal, inserção ERV, elemento regulatório ou mecanismo específico compartilhado entre desenvolvimento de caninos hominíneos e salto SIV→HIV.
- HIV-1 recente causando redução de caninos há milhões de anos; diferentes cronologias excluem essa identidade de **evento**, mas não excluem que uma **classe abstrata de mecanismo evolutivo** possa ser repetida em épocas diferentes.
- A hipótese de ERV específico na redução canina, que exige identificação genômica, datação e efeito causal próprio.

**Correções aos agentes:**
1. A separação temporal de ~4,4 milhões de anos e século XX refuta apenas uma interpretação de **evento temporal único**, não impossibilita reutilização de mecanismos gerais ou classes de mutações.
2. A ausência de gene dental ancestral conhecido não demonstra que não exista relação molecular; o estado é `NÃO DEMONSTRADO`, não `REFUTADO`.
3. "Canine cells" em estudos de CD4/SIV pode significar células **de cão**, não células de **dente canino**.
4. Enriquecimento da mesma família de TEs em regiões genéticas distintas, se observado, não constituiria prova causal sem controles filogenéticos, temporais e funcionais.
5. Não aceitar inferência específica de cromossomo/posição (p.ex., afirmação secundária B sobre AS3_9) sem verificar mapa original. O artigo de Nishihara sustenta enhancer de WNT5A do palato, sem prova de canino.

## Decisão, prioridade e destino
**`G7_EXECUCAO_TECNICA=PASS`**; **`DEEPSEEK_REAL=2_CALLS_COMPLETED`**; **`H0_ANALOGIA_GERAL=COMPATIVEL`**; **`IDENTIDADE_MOLECULAR_CAUSAL=NÃO_DEMONSTRADA`**; **`H3_ERV_CANINOS=NÃO_DEMONSTRADA`**; **`HOMOLOGACAO_CIENTIFICA=false`**; **`USO_CLINICO=NO_GO`**; **`ISOLAMENTO_GENERAL_COORDIA=PASS`**.

Não repetir chamadas pagas para obter consenso do mesmo modelo. Para próxima fase científica, priorizar acesso alternativo aos quatro textos originais, anotação comparativa **pública** de loci dentários e classificação de SINE/LINE/DNA-TE vs ERV, morfometria fóssil e controles de convergência. É **nova fase**, não execução pendente do G7. Preservar ZIP, síntese auditada e registro Micélio #21; nenhuma alteração clínica.
