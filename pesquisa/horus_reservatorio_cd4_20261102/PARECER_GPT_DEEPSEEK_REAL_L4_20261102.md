# HÓRUS ANUBS — PARECER INTEGRADO GPT × DEEPSEEK REAL / SUPERLAB L4
**Emissão:** 02/11/2026 · **Natureza:** auditoria científica de publicações públicas, sem intervenção biológica.
**Regra nº 1:** GENERAL/HÓRUS e CoorDIA absolutamente separados; nenhuma cópia de dados, agentes, runner, credenciais, DNA ou prontuários.
**Micélio:** issue #21 G0 já consultada antes de construir; CIÊNCIAS issue #22; PR #23 (LAB draft).

## 1. Prova de execução real, distinta de testes sintéticos
- **Run pago por evento PUSH:** https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41540250349
- HEAD do teste e dispatch: `eeb544c2ee793a1e3d6237bf7eb9998f4d27ba0a`; runner `GENERAL-LAB-WINDOWS`; job técnico Windows sucesso **99/99** (20+9+15+13+30+12).
- Job real `deepseek_public_science_once` #125603572128, **completed/success**.
- DeepSeek `deepseek-v4-pro` 3 chamadas efetivas A, B, C, cada uma de primeira tentativa, com retornos JSON estruturados; consumo: A 4.597, B 5.533, C 8.038, total **18.168 tokens**.
- Artefato bruto imutável com as três respostas: https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41540250349/artifacts/13186142106; ZIP SHA256 `4023867f30c9c14790c479b9980398bfdab7d56f6f1c7301a987bab906bb1570`. Arquivo dentro: `debate_publico_ds.json`. Preservar o bruto, não reescrever.
- Estimativa conservadora de custo usando tarifas de pico previamente revalidadas: `(prompt 4.231 × US$1,32/M) + (completion 13.937 × US$3,96/M) ≈ US$0,06078`, **sem descontar cache**; valor reservado por algoritmo = US$0,1668 (não a cobrança). **O valor faturado real não foi consultado**.
- O texto GPT foi **baseline documental estático**, não chamada paralela OpenAI API. A/B/C são papéis distintos do **mesmo** modelo DeepSeek, não três instituições/revisores independentes.
- Dados de entrada: apenas DOI e sínteses públicas, sem material genômico/clinico pessoal; não houve cultivo, construção de vírus, engenharia celular nem protocolo molecular; `clinical_validity=false`.

## 2. A hipótese do titular fielmente preservada
**H-EVOL (premissa a testar):** a redução dos caninos na linhagem humana resulta de uma mudança herdável do programa de desenvolvimento/regulação genética, com mecanismo exato e alelo causal ancestral ainda desconhecidos. Não confundir redução observada de dimorfismo, quebra do complexo de afiação e redução de tamanho absoluto; podem ter trajetórias parcialmente dissociadas. **Não afirmar que uma única mutação produziu a transição**, nem que houve comunicação de informação entre dentes e vírus.

**H-CD4 (hipótese científica principal):** o conjunto de assinaturas duráveis da célula, do estado de provírus e da pressão imune poderia distinguir **em coortes independentes** linfócitos T CD4 que abrigam HIV latente **intacto/capaz de rebote**, embora marcadores superficiais isolados sejam inespecíficos. O teste é **observacional e retrospectivo**, não intervenção terapêutica.

**H-ELIM (pergunta distinta):** células que recebem pressões imunes sustentadas são menos propensas à persistência de provírus intactos? Comparações observacionais e longitudinais podem apoiar associação, mas não demonstram que preparar linfócitos com substância antiviral elimina reservatórios; essa aplicação permanece sem prova experimental clínica.

**H-ANALOGIA:** redes de regulação podem produzir mudanças duradouras de fenótipos biológicos. O paralelo caninos / linfócitos é uma **heurística** e não demonstra mesma mutação, ancestralidade causal ou reutilização pelo HIV do mecanismo de odontogênese.

## 3. Matriz de fatos auditados (fonte publicada, não opinião de agente)
| Estudo | Fato primário | Limitação para nossa pergunta |
|---|---|---|
| Suwa et al., PNAS 2021 DOI 10.1073/pnas.2116630118 | Caninos de Ardipithecus com dimorfismo sexual reduzido há ~4,4 milhões de anos | Não preserva genótipo causal ancestral; não há experimento direto de variante do fóssil |
| Li et al., Current Biology 2025 DOI 10.1016/j.cub.2024.11.027 | Variação regulatória e genética ligada a tamanho/formato de dentes humanos atuais | Não identifica mutação responsável pelo evento ancestral e não demonstra mecanismo HIV |
| Man et al., PLOS Pathogens 2025 DOI 10.1371/journal.ppat.1012822 | RNA abortivo/alongado e metabolismo podem diferir entre grupos CD4; RNAseq 7 inscritos, 2 excluídos, 5 doadores finais | RNA abortivo não equivale a provírus intacto; negativa de RNA não prova ausência de HIV |
| Butta et al., Nat Commun 2026 DOI 10.1038/s41467-026-74551-6 | Assinatura de 118 genes em TSCM não produtivas em modelo de infecção de ciclo único, 11,4% com provírus intacto (vs 28,1% produtivas) no ensaio do artigo | Modelo experimental ≠ reservatório humano sob TARV; não generalizar esses percentuais |
| Ferreira et al., Nature 2026 DOI 10.1038/s41586-026-10298-w | Clones autênticos expressam antígeno intermitentemente; heterogeneidade da suscetibilidade à pressão citotóxica | Não prova eliminação em humanos ou marcador universal |
| Delley et al., PNAS 2026 DOI 10.1073/pnas.2600891123 | Perfil de 526.755 CD4 de seis participantes em TARV por DAb-seq; heterogeneidade, sem imunofenótipo único de superfície | Não refuta por si um painel combinado de sinais intracelulares, provírus e imunidade |
| Hamann et al., PLOS Pathogens 2026 DOI 10.1371/journal.ppat.1014618 | Em modelos celulares, provírus **defeituosos** integrados em loci como BACH2 podem reprogramar a expressão e fenótipo de T CD4 | Confundidor essencial: mudança regulatória NÃO identifica automaticamente vírus intacto; não é mesma regulação ancestral dos caninos |
| Nature Immunology 2026 DOI 10.1038/s41590-026-02637-w | 6.077 amplicons de provírus de 104 pessoas em TARV prolongada; associação de características HLA/NK com frequência de provírus intactos | Associação genética/populacional não prova imunoterapia curativa individual |

## 4. Resultado dos agentes DeepSeek A, B e C
**A = REVISE**, 4.597 tokens: aceita redução canina documentada, contradiz extrapolação causal e exige análise independente para assinatura CD4; chama atenção à reprogramação de células por provírus defeituoso.
**B = REVISE**, 5.533 tokens: exige validação externa e controle de doador/subtipo CD4/tecido; ressalta ausência de marcador universal; documenta como contestação metodológica a distinção entre marcador de superfície e painel intracelular.
**C = REVISE**, 8.038 tokens: demanda critérios de refutação explícitos e desfechos observacionais longitudinais; não transforma correlação HLA/NK em clareamento viral causal.
**Todos** mantêm desconhecidos o alelo causal ancestral, a capacidade discriminativa de painel CD4 e a eficácia para eliminar células infectadas. Esses pareceres não são revisão humana nem análise laboratorial.

### Auditoria adversarial dos pareceres
- **Erro comum corrigido:** os modelos sugerem "testar variantes codificantes em linhagens fósseis" para inferir regulação. Não é possível testar diretamente o genótipo do ancestral *Ardipithecus* de ~4,4 Ma a partir dos fósseis disponíveis. A via correta é inferência **indireta** por filogenia, morfometria, comparação de regulação em espécies atuais e estudo de variação moderna, sem alegar recuperar DNA causal inexistente.
- **Outro risco:** inferir que ausência de marcador de superfície único em PNAS refuta todos os painéis multivariados. A publicação testa uma definição particular do fenótipo, não todo estado intracelular.
- **Outro risco:** supor que assinaturas obtidas de provírus defeituosos sejam específicas de reservatório competente. Hamann et al. mostra por que é imprescindível controle.
- **Regra de evidência:** os agentes receberam **resumos com DOI**, não texto completo; suas declarações sobre resultados precisam ser confrontadas às fontes primárias; contestação sem inspeção primária permanece `PENDENTE_VERIFICACAO_PRIMARIA`.

## 5. Proposta de teste científico reprodutível (não operacional, sem risco biológico)
**Teste T1 — Evolução do canino:** rejeitar hipótese de mutação única como fato; comparar modelos de evolução em mosaico e modularidade em dados morfométricos e de desenvolvimento **já publicados**. `NULL`: múltiplos mecanismos não distinguíveis por fósseis disponíveis; `ALT`: predição específica de regulação produz melhor descrição de padrão temporal/morfométrico do que hipóteses alternativas. Sem genoma fóssil, o teste é de compatibilidade de modelos e não identificação causal direta.
**Teste T2 — Identificação de CD4:** comparar em **dados públicos com autorização explícita de reutilização** painéis de assinatura celular frente a rótulos independentes de integridade proviral; `NULL`: capacidade discriminativa desaparece após validação entre doadores/tecidos/estudos; `ALT`: sinal generaliza, com intervalos de incerteza, sem perder especificidade em provírus defeituoso e CD4 não infectado. **Não realizar** essa validação juntando automaticamente GSE260588, GSE303197 e GSE309709, que têm construtos heterogêneos. Requer validação por integridade proviral real; dados disponíveis podem não ser suficientes.
**Teste T3 — Contexto imune:** avaliar longitudinalmente associações independentes entre estado imune e reservatório **intacto** em dados públicos já publicados, controlando doença, tempo de ART e fatores celulares; correlação não será chamada causalidade.
**Teste T4 — Analogia regulatória:** construir apenas uma matriz de conceitos de redes reguladoras em odontogênese versus regulação de latência, comparando predições **abstratas** com controles negativos; correspondência de vias celulares amplamente compartilhadas não confirma mecanismo homólogo nem terapia.

**Gate de encerramento da fase:** apenas publicação/registro de análise estatística com distribuição de amostras, separação por doador, desempenho fora da coorte e negativos apropriados poderia mudar `ASSINATURA_UNIVERSAL_NAO_DEMONSTRADA` para hipótese corroborada. **Nunca** declarar eficácia de eliminação celular sem experimento pré-clínico e clínico independente.

## 6. Decisão
- `SUPERTEST_L4_99_99=PASS_WINDOWS`
- `DEEPSEEK_LIVE_A_B_C=3_3_SUCCESS` / `TOKENS=18168` / `ESTIMATED_COST_PEAK_USD=0.06078` / `ACTUAL_INVOICE_UNKNOWN`
- `CIENCIAS_DEBATE_COMPLETED=YES` (GPT + DeepSeek real; três papéis mesmo modelo), `INDEPENDENT_CONSENSUS_PRO=ALREADY_COMPLETED` no ciclo anterior.
- `BIOLOGICAL_HYPOTHESIS=FORMULATED_FALSIFIABLE_NOT_EXPERIMENTALLY_VALIDATED`.
- `UNIVERSAL_CD4_LATENT_BIOMARKER=NOT_DEMONSTRATED`.
- `CANINE_TO_HIV_SAME_MOLECULAR_MUTATION=NOT_DEMONSTRATED`.
- `PATIENT_DATA=NONE` / `HIV_WET_LAB=NONE` / `CLINICAL_INTERVENTION=NO_GO`.
- `GO_LAB_RESEARCH_DOCUMENTAL=YES` / `GO_PRODUCAO=NO` / `COORDIA_DATA_CROSSING=NO`.

**Conclusão substantiva:** há precedentes experimentais para (i) mudanças regulatórias alterarem programas celulares e (ii) sinais e pressão imune se associarem à persistência do reservatório. A proposta do titular converge para uma pergunta científica sobre **identificação multimodal e persistência de CD4 com provírus intacto**, mas não demonstrou uma nova terapia, a destruição do reservatório ou a origem evolutiva comum com dentes.
