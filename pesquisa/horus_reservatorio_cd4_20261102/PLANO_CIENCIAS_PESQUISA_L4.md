# HÓRUS ANUBS — PLANO DE PESQUISA PARA CIÊNCIAS
**Versão:** 1.0 / 2026-11-02 · **Status:** proposta científica formatada, aguardando parecer independente de CIÊNCIAS.
**Responsável funcional:** CIÊNCIAS / GENERAL-HÓRUS · **Micélio G0:** issue #21 · **Missão CIÊNCIAS:** issue #22.
**REGRA Nº 1:** isolamento absoluto GENERAL/HÓRUS x CoorDIA. Nenhuma cópia/compartilhamento de dados, credenciais, runners, memórias, agentes e contextos.

## 1. Formulação da pergunta (PECO observacional)
- **P (população):** linfócitos T CD4, com especial atenção a populações de memória, em estudos publicados, sempre indicando espécie, tecido, ART e contexto experimental.
- **E (exposição/fenótipo):** evidência independente de infecção com HIV latente/não produtiva, com **nível de certeza explícito** sobre integridade do provírus.
- **C (comparação):** células não infectadas de população comparável, células com provírus defeituoso e/ou estados infectados produtivos. Quando dados não permitirem separar, usar INDETERMINADO, nunca completar por suposição.
- **O (resultado):** estabilidade e especificidade de assinaturas transcricionais, epigenéticas ou fenotípicas públicas; capacidade de diferenciar grupos com validação independente; ausência de falsos positivos em células sadias. **Não é desfecho clínico de cura.**
- **Tipo:** revisão crítica de fontes primárias + estudo retrospectivo de reprodutibilidade com dados públicos e, nesta etapa L4, somente fixtures sintéticos.

## 2. Hipóteses e refutações
- **H1:** subconjuntos de células CD4 com infecção pouco produtiva exibem padrões celulares observáveis. **Não** declarar universalidade nem integridade viral sem medida específica; refutação: assinatura desaparece sob controle de população/ativação/batch.
- **H2:** biomarcadores de estudo podem generalizar para outros doadores, coortes e tecidos. Refutação: falha na validação leave-one-donor/study-out ou alta taxa de falso positivo em controles.
- **H3:** expressão antigênica intermitente permite reconhecimento cumulativo por efetores CD8 em alguns contextos. Refutação: ausência de redução de clones viáveis ou efeitos restritos a cocultura, sem validade externa.
- **H4 (analogia evolutiva secundária):** a arquitetura de sinais regulatórios muda fenótipos biológicos, como no desenvolvimento dentário. Não supõe gene/molécula compartilhada entre caninos hominíneos e HIV. Refutação da ligação específica: nenhuma evidência comparativa causal.
- **H0:** nenhum painel molecular suficientemente específico e reproduzível distingue todas as células com provírus intacto silencioso das demais com base nos dados públicos disponíveis.

## 3. Estudos âncora com texto e fontes verificáveis
| Referência | Evidência/método | Dados públicos declarados | Limitação que CIÊNCIAS precisa auditar |
|---|---|---|---|
| Man et al., *PLOS Pathogens* (2025), DOI 10.1371/journal.ppat.1012822 | flow-FISH, transcritos HIV abortivos/alongados, transcriptômica em populações definidas | GEO **GSE260588** | RNA detectável != provírus intacto; completamente silenciosas podem não ser observadas; tamanho de amostra e batch |
| Ferreira et al., *Nature* (2026), DOI 10.1038/s41586-026-10298-w | clones autênticos de reservatório, expressão antigênica intermitente, pressão CD8 | GEO **GSE303197**, dados de fonte e suplemento | pressão citotóxica ex vivo != erradicação in vivo; dados restritos adicionais por solicitação |
| Butta et al., *Nature Communications* (2026), DOI 10.1038/s41467-026-74551-6 | assinaturas em T de memória tipo stem com infecção não produtiva | GEO **GSE309709**, Source Data e suplementos | modelo de infecção experimental != reservatório intacto duradouro em pessoas sob ART |
| Li et al., *Current Biology* (2025), DOI 10.1016/j.cub.2024.11.027 | GWAS e análise regulatória de morfologia dentária | suplemento/artigo aberto | analogia de controle da expressão != ancestral canino identificado != conexão HIV |

**Diferenciação probatória obrigatória:** usar DOI e texto primário (métodos, dados e suplementos), não notoriedade editorial. Retratações, correções e estudos contrários precisam ser consultados. Se indisponíveis: `PENDENTE_VERIFICACAO_PRIMARIA`.

## 4. Workstreams / plano de trabalhos
**F0 — escopo/privacidade:** confirmar fonte pública, licença, consentimento original do repositório e política de acesso; nenhum exame/DNA pessoal do titular é necessário.
**F1 — revisão CIÊNCIAS:** PECO, matriz de extração de fontes, distinção entre experimentos originais, revisões e preprints. Objetivo: 4 artigos-âncora com avaliação de método, amostra e limites.
**F2 — harmonização conceitual:** manter rótulos distintos `confirmed_intact`, `confirmed_defective`, `no_evidence_detected`, `infection_unresolved`; separar ausência de sinal RNA de ausência de provírus e categoria de infecção. Não correlacionar tecidos/coortes incompatíveis como se fossem comparáveis.
**F3 — dados de pesquisa públicos (fase posterior):** avaliar termos/licença/risco de reidentificação antes de acesso; sem dados humanos individuais privados nesta fase. Analisar possíveis efeitos de idade, tratamento, subtipo T, tecido e lote somente se os dados originais sustentarem. Neste L4 **não baixar** GEO nem construir classificador biológico.
**F4 — robustez:** planejar validação por doador e por estudo, estratificar falsos positivos em células não infectadas, testar disponibilidade de rótulos de provírus intacto, comparar nulo e ausente; declarar SEM DADOS se falta referência.
**F5 — SUPERTEST L4:** execução sintética reprodutível no runner Windows GENERAL, sem rede e sem consumo de API; matriz de testes L0-L7, log e hash SHA do HEAD, recibo, registro Micélio.
**F6 — parecer final CIÊNCIAS:** FATO/PROVA/INFERÊNCIA/LACUNA/FALSIFICAÇÃO/DECISÃO, sem declarar cura, tratamento ou elegibilidade clínica. Registrar divergências/revisões sem editar fontes brutas.

## 5. Critérios de aceite
- Estudos originais recuperados e categorizados com DOI, ano, estado peer review; não inventar metodologias ausentes.
- Células não produtivas, latentes e provírus intactos **não** usados como sinônimos.
- Nenhum treinamento/predição com informações clínicas reais no LAB. Toda fixture rotulada SYN.
- Nenhum cruzamento de identificadores de doadores entre treino e avaliação em eventual estudo futuro; dividir antes do ajuste do modelo.
- Dados ausentes não tratados como zero, negativos não convertidos em ausência provada de infecção, e estudos sem acesso não rotulados como refutados.
- SuperLAB reporta **somente** qualidade do pipeline. Eficácia biológica/diagnóstica e cura permanecem NÃO COMPROVADAS.

## 6. Dados de saúde e risco
**Não utilizar exames pessoais nesta fase.** São cientificamente desnecessários para uma análise populacional de mecanismos/assinaturas e trazem riscos de privacidade e interpretação. Os PDFs clínicos e dados genômicos pessoais do HÓRUS ficam intocados e privados. Se uma pesquisa futura depender justificadamente desses dados, exigir novo protocolo científico, consentimento por finalidade e análise em ambiente privado, sem enviá-los a GitHub, agentes pagos ou mecanismos de pesquisa.

## 7. Entregáveis / portões
| Portão | Prova esperada | Sem prova |
|---|---|---|
| L0 | GENERAL-LAB-WINDOWS e repo correto, dados sintéticos | NO_GO |
| L1 | DOI e ensaio primário verificáveis | PENDENTE |
| L2 | estados de infecção biologicamente distintos | FAIL |
| L3 | proveniência e segregação por estudo/doador | FAIL |
| L4 | nenhum classificador ou conclusão clínica automática | NO_GO |
| L5 | testes adversariais sintéticos PASS | FAIL |
| L6 | GitHub Actions run/head e recibo registrado | PENDENTE |
| L7 | parecer CIÊNCIAS verificado + memória G6 Micélio | PENDENTE |
**Decisão prevista:** `GO_LAB_PIPELINE` apenas para testes; `CIENTIFICO_PENDENTE_REVISAO` até auditoria humana/independente. Nenhum merge/deploy/alteração clínica.
