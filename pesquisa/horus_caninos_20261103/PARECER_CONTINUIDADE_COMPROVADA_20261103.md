# HÓRUS | SUPERTEST continuação causal — execução comprovada (03/11/2026, GMT-4)
**Objeto:** verificar dados públicos relacionados à sequência de redução do complexo canino–P3 e confrontar evento inicial, morfogênese e consolidação evolutiva. Área de pesquisa GENERAL/HÓRUS; CoorDIA não acessado.

## Descoberta operacional
A NLM encerrou em agosto/2026 o serviço legado PMC FTP, PMC OA Web Service e arquivos antigos na AWS; a rota oficial é PMC Article Datasets on AWS. Fontes institucionais:
- https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/
- https://pmc-oa-opendata.s3.amazonaws.com/README.txt
- https://ncbiinsights.ncbi.nlm.nih.gov/2026/02/12/pmc-article-dataset-distribution-services/

O artigo Suwa et al. PNAS 2021, DOI 10.1073/pnas.2116630118, declara quatro suplementos XLSX: `pnas.2116630118.sd01.xlsx` ... `sd04.xlsx`. Confirmação na publicação https://pmc.ncbi.nlm.nih.gov/articles/PMC8670482/.

## O que realmente foi executado
- **Run GitHub #41749179729** https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41749179729 — os 15 checks anteriores passaram; novo gate da AWS falhou corretamente, código de saída 31. Manifesto original artifact #13285345742, conferido: listagem por prefixo `PMC8670482.` retornou 0 keys; metadados `PMC8670482.1` até `.3` retornaram 404; nenhum dos 4 XLSX teve retorno validável. Não declarar sucesso dos suplementos.
- **Run GitHub #41749553860** https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41749553860 — separação correta em **dois jobs**: `fossil-table4-reproducibility` SUCCESS (id 126310957522) e `suwa-supplements-aws-retrieval` FAILURE (id 126310957871). Artefatos #13285596822 (verificação fósseis, digest `sha256:b0c9a8708c8bdecbd94f3dbd246ffb6723ee2a05f861af1fb89be876a61c4225`) e #13284283688 (manifesto falha AWS).
- Tabela 4 publicada por Manthi, Plavcan & Ward (2012) DOI 10.4102/sajs.v108i3/4.724: https://www.scielo.org.za/img/revistas/sajs/v108n3-4/12t04.jpg . **Conferidas visualmente e por script todas as 19 medidas**, sem divergências; não são todos os fósseis existentes.
- Script `validar_tabela4_sensibilidade.py` conferiu 19 valores e sensibilidade de remoção de 1 espécime por vez (10 execuções). Diferença média mandibular anamensis - afarensis +0,458333 mm com todos; a remoção unitária produz intervalo de **-0,25 a +1,65 mm**, inclusive mudança de sinal. Isso limita conclusões baseadas em médias de 10 dentes. Não interpretar p exploratório anterior como inferência causal.

## Hipótese científica: o que os dados sustentam
A redução de altura/dimorfismo da coroa ocorreu muito cedo, antes de *Ardipithecus ramidus* (Suwa et al. 2021). Entre *A. anamensis* e *A. afarensis*, mudanças em raiz, formato basal e relação C/P3 não foram simultâneas à redução de altura da coroa, segundo Manthi et al. 2012 e Ward et al. 2010 (DOI 10.1098/rstb.2010.0039). Não identificar pressão seletiva como se fosse mutação; não extrapolar genes modernos ou mecanismos virais ao evento ancestral. Nenhuma variante molecular inicial nem teste de necessidade/suficiência foram demonstrados.

## Portões
- B0 Identidade de fonte/documentação: **PASS**.
- B1 19/19 medidas do estudo Manthi 2012 verificadas: **PASS**.
- B2 15/15 verificações de integridade: **PASS**.
- B3 Contraprova leave-one-out 10/10 calculada: **PASS**, indica **INSTABILIDADE** de estimativa média.
- B4 Suwa 2021 suplementos 4/4: **FAIL, 0/4**; canal novo NLM consultado, metadados ausentes, editora 403 em tentativa anterior. Não inventar dados.
- B5 Reanálise extensa por espécime/táxon/sexo/filogenia: **NÃO EXECUTADA**, dados insuficientes.
- B6 Identificação e validação de evento molecular ancestral: **NÃO DEMONSTRADA**.
- B7 Interface com HIV/SIV: **NÃO DEMONSTRADA**.
- B8 CI regional GENERAL: **job dados PASS / job download FAIL**. Estado total FAIL por design (fail closed).
- B9 Homologação causal: **NO-GO**. Continuidade investigativa LAB: **GO**.

## Próximo passo possível e limites
Recuperar os quatro arquivos via link oficial funcional da editora/autor com autorização para reutilizar; então validar SHA, estrutura XLSX, número de registros, colunas, táxon, cronologia, sexo, desgaste e preparar matriz comparável. Um procedimento analítico pode identificar sequências de mudanças e testar hipóteses sobre seleção, mas **não pode prometer recuperar o evento genético inaugural sem evidência genética ancestral adequada**.

**Integridade:** sem manipulação de dados clínicos, DNA pessoal, alunos, CoorDIA, nenhuma API paga e nenhum deploy. PR em rascunho; sem merge.
