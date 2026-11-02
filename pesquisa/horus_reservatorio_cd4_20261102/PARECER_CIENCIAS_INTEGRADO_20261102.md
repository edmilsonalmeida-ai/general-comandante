# HÓRUS ANUBS / CIÊNCIAS — PARECER CIENTÍFICO INTEGRADO V1
**Emissão:** 02/11/2026 · **Escopo:** revisão crítica de literatura pública e metadados de conjuntos GEO · **Classificação:** investigação metodológica, não diagnóstico, tratamento ou validação biológica experimental.
**Regra nº 1:** isolamento absoluto GENERAL/HÓRUS × CoorDIA. Dados clínicos/genômicos do titular não necessários e não utilizados.
**Micélio:** issue #21, G0 obrigatório e G6 após execução. **CIÊNCIAS:** issue #22. **SUPERTEST:** run #41536733783 (87/87 PASS em LAB sintético). **PR:** #23, permanece draft, não autoriza merge/deploy.

## 1. Pergunta a ser respondida
Há uma assinatura molecular **específica, reproduzível entre estudos e suficientemente sensível** para reconhecer linfócitos T CD4 com provírus HIV **intacto, capaz de rebote e silencioso**, distinguindo-os de células com provírus defeituoso e de CD4 sem evidência de infecção? A analogia com mudanças regulatórias dos caninos hominíneos é apenas conceitual; não implica genes/mutações em comum.

## 2. Estudos primários examinados
| Estudo | Modelo/n amostral verificável | Variável realmente mensurada | Descoberta suportada | Limite |
|---|---|---|---|---|
| **Man et al., PLOS Pathogens 2025, DOI 10.1371/journal.ppat.1012822**, NCBI GEO [GSE260588](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE260588) | RNAseq inicialmente preparado com 7 participantes, **2 participantes excluídos por baixa profundidade após QC**, restando **5 participantes e 15 perfis de população** (três populações por participante) no conjunto GEO | RNA viral abortivo **TAR+Gag−**, alongado **TAR+Gag+** e população **TAR−Gag−**, seleção flow-FISH e RNA-seq **bulk** | Associação entre perfil de função mitocondrial e estado de transcrição HIV | Sem RNA detectável ≠ célula garantidamente sem provírus; RNA abortivo ≠ integridade proviral; tamanho amostral e seleção limitam generalização |
| **Ferreira et al., Nature 2026, DOI 10.1038/s41586-026-10298-w**, GEO [GSE303197](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE303197) | Expressão CITE-seq de **6 clones autênticos** de reservatório com controles correspondentes, e TCR de 4 clones, de **4 doadores** sob ART segundo registro GEO; artigo descreve clones adicionais em outras experiências | Clones com HIV competente, antígeno variável ao longo do tempo, susceptibilidade à resposta citotóxica em co-cultura | Alguns clones são vulneráveis à pressão sustentada CD8, outros resistem; expressão antigênica intermitente | Expansão/cultura clonal e pequenas amostras; presença de CITE-seq não implica identificação de todo reservatório; resistência varia; cocultura ≠ erradicação em pessoas |
| **Butta et al., Nature Communications 2026, DOI 10.1038/s41467-026-74551-6**, GEO [GSE309709](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE309709) | 4 doadores para RNA-seq TSCM em **16 amostras** (quatro estados por doador, conforme GEO descrito); validação em 5 doadores adicionais em total CD4 reportada no artigo | **Infecção experimental inicial não produtiva** com sistema repórter de ciclo único, contrastada com produtiva e controles | Assinatura de 118 genes aumentados, incluindo CCL22/CCL17, IDO1/KYNU e BASP1/TNFAIP2; coexpressão CCL22/IDO1 em subconjuntos | **Não** é prova de assinatura universal em reservatório intacto crônico de pessoas sob TARV; modelos e amostras não equivalem a células com HIV silencioso antigo |
| **Bachmann et al., JCI 29/10/2026, DOI 10.1172/JCI207260** | Publicação indexada PubMed PMID 42955088, sob o título 'HIV reservoir cells do not show general resistance to effector molecules secreted by cytolytic T lymphocytes' | Susceptibilidade à ação de moléculas efetoras de CTLs | Exige examinar métodos e contexto para interpretar heterogeneidade de resistência descrita por Ferreira | Revisão de metadados bibliográficos apenas neste ciclo; sem declarar concordância ou refutação sem leitura integral |

### Qualificação de dados
A fonte GEO GSE260588 apresenta 15 amostras listadas (três populações para cada um de cinco participantes) no registro bruto. **A amostra inicial de 7 foi reduzida a 5 participantes após QC; 15 perfis finais (três por participante) estão listados no GEO.** GSE303197 descreve clones expandidos a partir de quatro pessoas; não generalizá-los a quatro amostras representativas da população com HIV. GSE309709 descreve uma infecção repórter inicial, não reservatório latente clínico em supressão prolongada.

Os arquivos GEO foram **localizados por identificador e seus metadados/paper data availability conferidos**. **Não foi realizada reanálise numérica dos arquivos primários, nem download de matrizes brutas para reconstruir os resultados.** A tentativa de obtenção direta por rede no runtime não conseguiu alcançar o host; não transformar isso em resultado negativo.

## 3. Matriz de compatibilidade metodológica
| Comparação | É possível afirmar equivalência? | Decisão |
|---|---|---|
| TAR+Gag− (Man) e provírus intacto silencioso | **Não**; RNA abortivo não comprova integridade do provírus | EXCLUIR como mesmo rótulo |
| TAR−Gag− (Man) e CD4 HIV-negativa | **Não** sem ensaio independente de DNA proviral | NÃO PRESUMIR CONTROLE NEGATIVO ABSOLUTO |
| Clone competente (Ferreira) e célula latente não produtiva | Depende do estado e momento; clone competente pode expressar antígeno intermitentemente | MANTER ESTADO TEMPORAL |
| Repórter não produtivo (Butta) e reservatório crônico humano íntegro | **Não**; designs e antiguidade divergem | NÃO HARMONIZAR COMO UMA ÚNICA CLASSE |
| Convergência em metabolismo/estresse/estado imune e marcador universal | **Não**; vias são encontradas em inúmeras situações não relacionadas a HIV | APENAS HIPÓTESE |
| Testes sintéticos SUPERLAB e eficácia diagnóstica/terapêutica | **Não** | GO SOFTWARE / NO-GO CIÊNCIA CAUSAL |

## 4. FATO, PROVA, INFERÊNCIA, CONTRAPROVA, LACUNA
**FATO 1:** transcrição HIV pode ser abortiva, intermitente ou não detectável sem significar ausência de HIV. **PROVA:** Man et al. e Ferreira et al. **INFERÊNCIA:** é necessário método independente de integridade proviral para definir o reservatório competente.

**FATO 2:** o estado celular afeta reconhecimento e resposta à atividade viral. **PROVA:** diferenças metabólicas Man, programas em clones Ferreira, imunorregulação Butta. **INFERÊNCIA:** painéis multicamadas podem ajudar a compreender nichos, mas especificidade não está comprovada.

**FATO 3:** a exposição continuada a linfócitos citotóxicos pode reduzir determinados clones ex vivo, mas os efeitos não são universais. **PROVA:** Ferreira et al. **CONTRAPROVA:** clones resistentes e efeitos de cultura, sem demonstração clínica de erradicação.

**FATO 4:** mudança do desenvolvimento dentário envolve regulação genética. **PROVA:** Li et al. Current Biology 2025 DOI 10.1016/j.cub.2024.11.027. **LACUNA:** nenhuma variante ancestral causal ou mecanismo transposto para HIV demonstrado. Isso é **analogia evolutiva**, não prova de conexão molecular.

**LACUNA PRINCIPAL:** não há nos conjuntos comparados rótulos homogêneos, quantitativamente verificáveis, para **mesmo desfecho** (provírus intacto de longa duração com ausência de proteína/antígeno sob TARV) nas três coortes. Por isso nenhuma métrica de sensibilidade/especificidade externa válida pode ser calculada a partir desta revisão qualitativa.

## 5. Resposta ao objetivo original do titular
Os estudos sustentam que estados celulares de linfócitos associados ao HIV podem ter sinais moleculares mensuráveis; células com vírus latente podem exibir atividade transcricional mínima ou temporalmente variável; e alguns reservatórios são vulneráveis à ação CD8 sustentada. **Não sustentam** que elevar localmente uma substância ou preparar linfócitos garanta identificação e eliminação de toda célula com HIV silencioso. Tampouco permitem dizer que o HIV reutiliza a 'instrução' evolutiva responsável pela redução dos caninos.

## 6. Decisões
- **PESQUISA DOCUMENTAL:** concluída para este conjunto de artigos.
- **SOFTWARE/SUPERTEST:** `L4_LAB_PASS_87_87` em Windows, sem dados biológicos reais, log/recibo auditáveis.
- **ESTADO DA HIPÓTESE:** `BIOMARCADOR_UNIVERSAL_NAO_DEMONSTRADO`.
- **META-ANÁLISE/CLASSIFICADOR CLÍNICO:** `NO_GO_INSUFICIENCIA_DE_ROTULOS_COMPARAVEIS`.
- **REANÁLISE NUMÉRICA GEO:** `NOT_PERFORMED` — bases não foram baixadas/processadas neste ciclo.
- **PARECER INDEPENDENTE POR AGENTE DE PESQUISA:** solicitação ao Consensus está em andamento, não confundir este relatório GPT com parecer independente já emitido.
- **SAÚDE PESSOAL:** `NOT_NEEDED_NO_ACCESS`; não enviar exames, genótipos ou medicamentos ao GitHub/LLM externo.
- **INTERVENÇÃO BIOLÓGICA OU CLÍNICA:** `NO_GO`; não há prova de cura nem protocolo aplicável a pacientes.
- **CIÊNCIAS:** relatório estruturado entregue à issue #22 para revisão; nenhuma execução de agente CIÊNCIAS própria do GENERAL comprovada por logs.
- **REGRA Nº 1:** `GENERAL_HORUS_COORDIA_ISOLATED`.

## 7. Regras Micélio após este ciclo
Cientistas e agentes não podem concluir `REFUTE` sem examinar o trabalho original e contraprovas. Se não houver artigo ou suplemento, estado `PENDENTE_VERIFICACAO_PRIMARIA`. Preservar originais, relatórios por commit e resultados de testes; resultados sintéticos não equivalem a medição de dados externos.

**Referências primárias:** https://journals.plos.org/plospathogens/article?id=10.1371/journal.ppat.1012822 ; https://www.nature.com/articles/s41586-026-10298-w ; https://www.nature.com/articles/s41467-026-74551-6 ; https://pubmed.ncbi.nlm.nih.gov/42955088/ ; https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE260588 ; https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE303197 ; https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE309709 .
