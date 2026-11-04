# HÓRUS | SUPERTEST: reanálise exaustiva da Tabela 4 (Manthi et al., 2012)
**Data do expediente:** 03/11/2026. **Projeto:** GENERAL/HÓRUS (não CoorDIA). **Modo:** pesquisa pública, sem dados pessoais, sem gastos de API.

## Escopo comprovado
Foram transcritas e reanalisadas **todas as 19 alturas de coroas caninas** publicadas na **Tabela 4** de Manthi, Plavcan & Ward (2012), DOI [10.4102/sajs.v108i3/4.724](https://doi.org/10.4102/sajs.v108i3/4.724). Fonte original HTML/Tabela 4: https://www.scielo.org.za/scielo.php?pid=S0038-23532012000200012&script=sci_arttext. Não são todos os fósseis dos autores nem o total do registro paleontológico. Dados transcritos de imagem: **exigem segunda conferência independente** antes de publicação.

## Resultado quantitativo — todos os valores dessa tabela
| Táxon | Região canina | N | Média da altura de coroa | Amplitude |
|--|--|--:|--:|--|
| *A. afarensis* | maxila | 8 | 12,35 mm | 9,2–15,4 |
| *A. anamensis* | maxila | 1 | 15,20 mm | 15,2 |
| *A. afarensis* | mandíbula | 6 | 13,1167 mm | 10,9–17,0 |
| *A. anamensis* | mandíbula | 4 | 13,5750 mm | 10,0–15,7 |

Mandíbula: diferença simples de médias (anamensis – afarensis) = **+0,458333 mm**. Enumeração **exata** das 210 atribuições possíveis de rótulos com n=4 versus n=6 (sem Monte Carlo): 163 partições pelo menos tão extremas; p bilateral **0,776190** sob hipótese de permutabilidade. Dados observacionais fósseis não constituem amostra aleatória; sexo e desgaste são desiguais; p é EXPLORATÓRIO, não inferência filogenética válida nem refutação de seleção.

A análise local produziu **15/15 verificações PASS**, incluindo seis manipulações adversariais que devem ser recusadas (omissão/duplicação/proveniência falsa/ausência desgaste/mandíbula errada/altura inválida). Código `supertest_causal_publico.py`; arquivo `tabela4_manthi2012.csv`.

## Teste principal: o padrão evolutivo foi quebrado em etapas?
As alturas relativamente semelhantes nessas observações são **compatíveis** com a interpretação fóssil prévia de que coroa, raízes e morfologia do complexo de afiação não mudaram sincronizadamente. Comparações de raiz publicadas na Tabela 3 dos autores indicam raiz mandibular média de 26,7 mm (anamensis n=3) e 22,8 mm (afarensis n=3), mas **os valores brutos individuais correspondentes não foram recuperados e não podem ser pareados com as alturas da Tabela 4**. Não alegar teste novo das raízes.

**Contraprova filogenética obrigatória:** Haile-Selassie et al. *Nature* (2019), DOI 10.1038/s41586-019-1513-8, relata possível coexistência entre *A. anamensis* e *A. afarensis* por pelo menos 100 mil anos; não assumir anagênese linear direta.

## Pendências reais
1. Suwa et al. PNAS (2021), DOI 10.1073/pnas.2116630118, oferece quatro planilhas suplementares XLSX; acesso web encontrado, downloads diretos bloqueados nesta sessão. **Não analisadas.**
2. Modelo estratificado por desgaste, sexo, táxon, local, cronologia e filogenia não executado; n maxilar anamensis=1.
3. Variantes ancestrais, gatilho inicial e mecanismos de estabilização populacional: **não identificados**. HIV/SIV: **nenhuma ponte molecular demonstrada**.

**Decisão:** Testes de integridade e contraste de coroa PASS LOCAL; revisão científica e hipóteses rivais em investigação; `BIOLOGICAL_CAUSAL_PROOF=FALSE`; `WRITE_PRODUCTION=NO_GO`; CoorDIA permanece isolado.
