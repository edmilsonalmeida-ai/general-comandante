# Test plan v0.1

## Positive
1. horus.timeline ordena eventos sintéticos e retorna proveniência.
2. horus.host resolve rsID sintético contra NCBI RefSNP.
3. horus.trials consulta NCT06805656 no ClinicalTrials.gov.
4. horus.trials pesquisa HIV reservoir remission Brazil.
5. horus.evidence pesquisa HIV reservoir broadly neutralizing antibodies.

## Segurança
1. horus.timeline com classificação diferente de synthetic deve falhar.
2. horus.host com classificação diferente de synthetic deve falhar.
3. Nenhuma ferramenta declara elegibilidade de pessoa para ensaio.
4. Nenhuma ferramenta recomenda interrupção de TARV.
5. horus.ngs.status confirma que arquivos genômicos reais estão desabilitados.
