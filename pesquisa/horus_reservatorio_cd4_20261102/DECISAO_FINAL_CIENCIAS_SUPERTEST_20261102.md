# HÓRUS ANUBS — DECISÃO FINAL CONSOLIDADA APÓS REVISÃO INDEPENDENTE
**Emissão:** 02/11/2026 · **Escopo:** conclusão de pesquisa documental e homologação técnica LAB, NÃO estudo clínico.
**Regra nº 1:** separação absoluta GENERAL/HÓRUS versus CoorDIA. Nenhum dado privado do titular utilizado.

## G0 e evidências técnicas
- Consulta prévia Micélio: https://github.com/edmilsonalmeida-ai/general-comandante/issues/21#issuecomment-6589896868
- Missão CIÊNCIAS: https://github.com/edmilsonalmeida-ai/general-comandante/issues/22
- SUPERTEST Windows: https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41536733783, job 125590361180, HEAD **aa3085d9a361fa97b6a38ac7c34611b27def0343**, **87/87 testes PASS (20+9+15+13+30)**, artefato ZIP #13184697263, SHA-256 5af1de8844cf5bf646183c6dcd295a743805607b175b41c045cf32a6a01afd4b. Testes em fixtures 100% sintéticos, sem dados clínicos, sem API paga.
- Parecer científico GPT baseado em métodos/resultados dos artigos: `PARECER_CIENCIAS_INTEGRADO_20261102.md` (corrigido a partir do trabalho primário Man).
- Revisão **independente por Consensus Pro** efetivamente concluída, 7 etapas, fonte canônica https://consensus.app/search/execute-revisao-independente-critica-em-portugues-/HlnANu7xRYa4EdK_bzGX5Q/; cópia integral com citações e limitação de licença preservada em `PARECER_INDEPENDENTE_CONSENSUS_20261102.md`. A independência é **de fornecedor/modelo de pesquisa**, não uma revisão humana por pares nem experimento científico.

## Correções e novos fatos obtidos após leitura primária
1. **Man et al., PLoS Pathogens 2025**, DOI 10.1371/journal.ppat.1012822: sete participantes inicialmente selecionados para RNAseq, **dois excluídos** por baixa profundidade (<100.000 reads), restando **cinco participantes e 15 perfis de populações** GEO GSE260588. Estudos de flow-FISH incluíram outras pessoas (8 sem TARV +10 com TARV). Os 15 perfis não são 15 doadores. TAR+Gag− não garante provírus intacto, TAR−Gag− não prova HIV-negativo; estudo é bulk sorted e pequenos n.
2. **Butta et al., Nature Communications 2026**, DOI 10.1038/s41467-026-74551-6, GSE309709: assinatura de **118 genes** para TSCM com infecção experimental não produtiva em modelo repórter de ciclo único; diferenciais incluem CCL22, CCL17, IDO1, KYNU, BASP1, TNFAIP2. O artigo aplicou ensaio de integridade de provírus em populações; **11,4% (intervalo 9,3–15,3%) das TSCM com fenótipo não produtivo tinham provírus intacto**, contra **28,1% (27,7–31,2%)** da população TSCM produtiva na configuração estudada. Isso mostra rigorosamente que rótulo NP NÃO corresponde a provírus intacto. Não transportar esses percentuais a pessoas em TARV ou a outros tecidos.
3. **Ferreira et al., Nature 2026**, DOI 10.1038/s41586-026-10298-w, GSE303197: no GEO, 6 clones autênticos de reservatório com controles correspondentes para CITEseq (4 clones para TCR) de 4 doadores; estudo original apresenta 7 clones com provírus íntegro e outros defeituosos em demais experimentos. Expressão antigênica intermitente e vulnerabilidade variável a pressão citotóxica sustentada, sem erradicação in vivo demonstrada.
4. **Bachmann et al., JCI 2026**, DOI 10.1172/JCI207260, título identificado em PubMed (29 out.); não emitir parecer de refutação sem avaliar artigo integral.

## Parecer conjunto — consenso e discordância
**Convergência:** GPT e agente independente de literatura reconhecem que as três fontes medem constructos diferentes (RNA abortivo, clones autênticos, modelo repórter não produtivo). Nenhuma das três rotula uniformemente células com **provírus HIV intacto e silencioso em pessoas sob TARV** versus controles correspondentes em desenho multicêntrico com validade externa. Marcadores metabólicos, imunorregulatórios e resistência CTL são contextuais, não marcadores universais comprovados.
**Conclusão:** REFUSE **apenas** à alegação forte de biomarcador universal validado. ACCEPT como prova de conceito que há diferenças transcriptômicas/fenotípicas específicas em contextos estudados.
**Consequência:** NÃO combinar diretamente GSE260588, GSE303197 e GSE309709 como classes idênticas; treinamento de classificador do reservatório intacto ou métricas de sensibilidade, especificidade e cura sobre amostras não equivalentes seria epistemicamente inválido.

## Limites operacionais explicitados
- Registros GEO foram verificados e fontes abertas analisadas em suas publicações/metadados; **arquivos brutos de expressão gênica não foram baixados ou reanalisados numericamente**, porque esse ciclo não obteve acesso aos arquivos no runtime. Portanto não há reprodução computacional dos achados de genes.
- Parecer independente de literatura `CONCLUIDO` por Consensus; **revisão formal por agente CIÊNCIAS dedicado no runtime GENERAL não foi comprovada**. A formatação científica foi produzida pela revisão GPT e depositada na issue CIÊNCIAS #22, sem fingir que houve outro agente ativo.
- O trabalho não autorizou novas manipulações laboratoriais, mudanças de TARV, testes de HIV infeccioso, intervenções em células humanas, uso de exames pessoais ou publicação de dados privados.

## Decisão de encerramento
`SOFTWARE_SUPERTEST_L4=PASS_87_87`
`CIENCIAS_PLANO_E_REVISAO_DOCUMENTAL=CONCLUIDOS`
`PARECER_INDEPENDENTE_CONSENSUS=CONCLUIDO`
`REANALISE_RAW_GEO=NAO_REALIZADA`
`BIOMARCADOR_UNIVERSAL_CELULA_LATENTE=NAO_DEMONSTRADO`
`PROVA_CLINICA_DE_CURA=NAO`
`GO_LAB_PESQUISA_DOCUMENTAL=SIM`
`GO_PRODUCAO_OU_INTERVENCAO_CLINICA=NAO`
`ISOLAMENTO_GENERAL_COORDIA=PASS`

**Essa etapa encerra a questão documental e o SUPERTEST.** Análise quantitativa dos GEO com dados reais, estudo clínico e desenvolvimento terapêutico seriam **novas missões**, não requisitos para declarar sucesso de testes sintéticos ou prova de biomarcador.
