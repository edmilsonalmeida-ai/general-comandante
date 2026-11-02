# MISSÃO HÓRUS — origem ancestral dos dentes caninos
Data-base: 2026-11-02. Estado inicial: inventário integral ENA executado; análise genômica ainda NÃO concluída.

## Pergunta central P0
**Qual(is) alteração(ões) ancestral(is) no desenvolvimento, genoma ou regulação gênica contribuíram para a diferenciação dos dentes caninos e em qual ramo evolutivo isso pode ser inferido?**
A hipótese de um evento causal único é TESTÁVEL e NÃO é pressuposto. Separar:
- canino dentário homólogo de mamíferos versus dentes apenas caniniformes;
- origem de caninos versus redução dos caninos em hominíneos (outra pergunta);
- associação transcricional versus causalidade ancestral.

## Perguntas de teste (todas subordinadas a P0)
- P1 (integridade): Todos os registros públicos no conjunto fixado em data e escopo foram inventariados, descarregados e verificados sem amostragem?
- P2 (desenvolvimento): Na totalidade dos dados RNA-seq de PRJNA643853, quais genes/redes distinguem caninos de incisivos e pré-molares, controlando embrião e estágio?
- P3 (comparabilidade): Quais ortólogos e sequências regulatórias relevantes são comparáveis em genomas completos de táxons com estados dentários documentados?
- P4 (ancestralidade): Qual ramo e estado ancestral inferidos resistem a diferentes árvores, modelos e calibrações fósseis?
- P5 (causalidade): Existe evidência funcional independente ou experimento que sustente efeito causal, e hipóteses concorrentes foram rejeitadas?
- P6 (robustez): Auditoria independente reproduz o percurso dos dados aos resultados e evidencia limitações?

## Agentes autônomos: melhor ordem de execução
1. **Curador de Dados (A1)** — fixa escopo/data, enumera TODOS os arquivos e metadados, não escolhe amostras. Saída: manifesto com contagem e SHA-256. Porta P1.
2. **Executor de Aquisição (A2)** — baixa TODOS os FASTQ, confere tamanho/MD5, lê integralmente todos os registros, audita pares. Falha fechada se faltar 1 arquivo. Porta P1.
3. **Especialista Odontogênese (A3)** — interpreta classes de dentes, comparabilidade de embrião e desenho do RNA-seq; alinha e conta genes sem subsampling. Porta P2.
4. **Genômica Comparativa (A4)** — lista táxons e critérios de inclusão, recupera genomas completos elegíveis, infere ortologia, conserva regiões não codificantes. Porta P3.
5. **Filogenia e Paleontologia (A5)** — testa homologia, estados ancestrais, alternativas por ramo, registro fóssil e incerteza. Porta P4.
6. **Causalidade e Contraprovas (A6)** — compara hipóteses, distingue associação/causa, exige perturbação funcional ou convergência independente. Porta P5.
7. **Revisor Adversarial Independente (A7)** — reproduz checks, mede lacunas, tenta falsificar conclusões; proíbe afirmar origem causal sem A1–A6 aprovados. Porta P6.
8. **Relator (A8)** — responde P0 com grau de evidência, indicando o que permanece desconhecido. Nunca assinala conclusão integral por CI offline.

## Subagentes acionados por condição — não por decoração
- **Embriologia / desenho experimental:** se idade embrionária, tecido, dente ou identificador do embrião estiverem ambíguos em P2.
- **Estatística:** se houver lote/embrião confundido com classe dentária, baixa potência ou divergência na análise de expressão.
- **Ortologia/Paralogia:** se houver duplicações, regiões não alinháveis ou múltiplos ortólogos em P3.
- **Fósseis/Homologia:** se um dente caniniforme for confundido com canino homólogo em P4.
- **Auditor de Integridade:** se houver qualquer arquivo/contagem/hash incongruente ou alteração do universo de dados em P1.
- **Revisor independente adicional:** se P5 afirmar causalidade sem experimento ou se A7 apontar conflito.

Cada subagente retorna: pergunta atendida, fontes primárias, dados completos usados, comando/versionamento, artefatos com hashes, limitação e decisão PASS/FAIL/BLOCKED.

## Política operacional
- Autonomia máxima somente no laboratório, sem dados escolares, de pacientes ou credenciais clínicas.
- Preferir scripts determinísticos, softwares gratuitos e bibliotecas públicas, zero chamadas pagas de IA neste estágio.
- Não tocar Ômega, CoordIA, produção, main, serviço Windows ou dados pessoais.
- Se faltar fonte, abortar; não substituir FASTQ por geração sintética nem completar 100% a partir de subconjuntos.
- Limites do escopo: as 9 bibliotecas e 18 arquivos do PRJNA643853 são um estudo completo, não todos os genomas públicos e NÃO provam evento ancestral.
- Armazenamento local persistente do Windows em C:\\HORUS\\caninos_dentes\\PRJNA643853; sem upload de FASTQs grandes para GitHub. GitHub guarda apenas recibos de controle.
- Não criar novos gastos ou acionar DeepSeek pago; Codex apenas após necessidade técnica demonstrada.
- Execuções podem falhar por espaço, rede, tempo, metadata ou análise; falha é BLOCKED, nunca conclusão científica.

## Critério final de P0
Conclusão causal ancestral somente com genomas comparativos completos do universo declarado, reconstrução ancestral com alternativas, evidência funcional e avaliação independente; alternativamente declarar explicitamente **evento causal ancestral não identificável com dados disponíveis**. Não confundir resultado negativo fundamentado com ausência de execução.
