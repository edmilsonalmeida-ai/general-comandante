# HÓRUS/GENERAL — ENCERRAMENTO DA ETAPA SUPERTEST (03/11/2026, America/Cuiaba)

**Decisão:** `DATA_RETRIEVAL_PASS`, `SOURCE_INTEGRITY_PASS`, `FULL_SUPPLEMENT_SCAN_PASS`, `MORPHOMETRY_REANALYSIS_PASS`, `MOLECULAR_CAUSALITY_NOT_DEMONSTRATED`, `CLINICAL_NO_GO`. A investigação documental desta etapa está concluída, sem extrapolar a uma descoberta causal.

## Fonte primária definitiva
Suwa G et al., PNAS 2021, 10.1073/pnas.2116630118; BioStudies EMBL-EBI [S-EPMC8670482](https://www.ebi.ac.uk/biostudies/studies/S-EPMC8670482). Os antigos endpoints PMC e PNAS falharam; uma API independente descobriu `httpLink` oficial `https://ftp.ebi.ac.uk/pub/databases/biostudies/S-EPMC/482/S-EPMC8670482`, e a URL pública `https://www.ebi.ac.uk/biostudies/files/S-EPMC8670482/<arquivo>` recuperou **quatro de quatro** XLSX válidos.

| Original | Bytes | SHA-256 |
|---|---:|---|
| pnas.2116630118.sd01.xlsx | 24605 | c5374106f888fa350eec26fa0e3f19b24308132b463240e349218037c070f4ce |
| pnas.2116630118.sd02.xlsx | 72262 | d696529c5560260e3910b2563f24f4fabbaa51ed8b1e7841bf8dbf47f76f529d |
| pnas.2116630118.sd03.xlsx | 24318 | 9e7346e524dbdead0e8549bf32128bd4d842806f59fdbe01ec5df3e78001fb46 |
| pnas.2116630118.sd04.xlsx | 20042 | 37a5583acd2f7f7bfbe5553c7f841829d8f8814e7af976ea368c1fb872e0946a |

Log de download autenticado pelo GitHub (job `suwa-biostudies-independent-probe` SUCCESS): https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41753178542 . Prova da origem `HORUS_EBI_STATUS COMPLETE_4_OF_4` e artefato #13287480527. Os quatro arquivos originais foram entregues ao titular com manifestação de integridade e análise integral do conteúdo.

## Leitura integral reprodutível
Importação pelo `artifact_tool` das **4 planilhas**, inspeção de **20 abas** e de **4.936 células preenchidas**, sem limitar a leitura a amostragem. Arquivo local do titular `FULL_SCAN_ALL_CELLS.json` contém todas as células lidas; `INVENTARIO_COMPLETO.json` contabiliza cada aba; `REPRODUZIR_VERIFICACAO.py` reimporta todos os XLSX, valida hashes e confere valores-chave (PASS). O pacote de entrega permanece privado na conversa, não há cópia dos dados clínicos/DNA pessoal no GitHub.

**Resultados morfométricos:** `sd02/pdPeak_summary` para Ar. ramidus: dimorfismo diâmetro máximo canino superior 1,06 (IC95% 1,00–1,16, n=13), inferior mxob 1,13 (IC95% 1,00–1,20, n=11). `sd02/Ar.ramidus` comprova 13/11 medidas entre espécimes originais, inclusive as marcadas como estimadas/desgastadas. `sd03/Figure6_data` razão altura canino superior macho/fêmea: Ar. ramidus 1,10112, Pan paniscus 1,39156, Pan troglodytes 1,44136, Gorilla gorilla 1,77287, Homo sapiens 1,03701. Altura e diâmetro são fenótipos distintos; não misturar. `sd04/Figure7_data` inclui Sahelanthropus (~6,5–7 Ma), mas altura de canino superior está marcada `worn`, impedindo localizar evento inaugural por esse registro.

**Controle anterior:** a Tabela 4 completa de Manthi et al. 2012 tem 19 alturas; reanálise n=4 contra n=6 mandibulares, p permutação exploratória 0,77619; leave-one-out -0,25 a +1,65 mm, diferença sensível a um espécime. Não inferir continuidade linear obrigatória entre A. anamensis e A. afarensis devido coexistência reportada por Haile-Selassie et al. Nature 2019 DOI 10.1038/s41586-019-1513-8.

## Hipótese encerrada com veredito delimitado
1. **Observado e reproduzido:** perda precoce da grande diferença de tamanho canino entre sexos, já próxima de humanos modernos em Ar. ramidus.
2. **Suportado pelos estudos morfológicos:** alterações subsequentes de raiz, forma e complexo canino–P3 não são um único pacote simultâneo: Manthi et al. 2012 DOI 10.4102/sajs.v108i3/4.724; Ward et al. 2010 DOI 10.1098/rstb.2010.0039.
3. **Não identificável com o acervo:** qual mutação, célula, alteração ancestral única ou pressão seletiva específica iniciou a transformação; os quatro suplementos são morfometria fóssil, não genomas dos hominíneos extintos. Seleção sexual, ecologia, dieta, regulação dentária, deriva e processos em mosaico não podem ser discriminados como agentes únicos a partir destas tabelas.
4. **Não permitido inferir:** a transmissão de mecanismo para HIV/SIV ou efeitos clínicos. Analogia evolutiva não é identidade molecular.

**Fechamento:** não é aceitável perpetuar a etapa repetindo downloads já resolvidos ou afirmando que testes de software comprovam causalidade. `LAB_PHASE_COMPLETED=true`, `CAUSE_OF_INITIAL_CHANGE=UNRESOLVED_BY_AVAILABLE_EVIDENCE`, `SUPERTTEST_CAUSAL_CLAIM=REFUSE`.

### Governança
PR #24 mantém draft sem merge, nenhum contato com CoorDIA, nenhum dado pessoal, nenhuma despesa paga adicional; o caminho BioStudies passa a ser referência de coleta para futuras reproduções. O código agora exige validação `COMPLETE_4_OF_4` para sinalizar sucesso de download e não executa a rota AWS antiga que produziu erro 404.
