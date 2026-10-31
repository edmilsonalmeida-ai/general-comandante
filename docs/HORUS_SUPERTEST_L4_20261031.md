# GENERAL / HÓRUS ANUBS — SUPERTEST L4 (31/10/2026)
Status: LAB sintético, avaliação da operação REAL ainda NO-GO.

## Fronteiras constitucionais
- Somente GENERAL/HÓRUS; nenhum dado, memória, agente ou aprendizado cruza para CoorDIA.
- Câmaras do CoorDIA são exclusivas dele. GENERAL exige revisão própria independente.
- A regra de governança formal está em PR #12 (ainda não mesclada na data deste documento).
- Pipeline roda sem credenciais e com permissões apenas de leitura; nenhum dado do usuário entra no repositório.

## Agentes testados (subset sintético, determinístico)
1. Ciência: coerência das datas e unidades, proveniência e fontes, hipóteses alternativas; nenhum diagnóstico.
2. Engenharia: recibos SHA-256 estáveis.
3. Auditoria: NO-GO se fonte não validada ou evidência incompleta.
4. Micélio GENERAL: aprendizagem de comprovante técnico somente após PASS LAB; bloqueio de exportação.

## Evidência operacional da sessão (somente local, fora do GitHub)
- Inventário de 20 PDFs escaneados (165 páginas), DNA bruto com auditoria estrutural em ambiente local privado.
- Alegação anterior de 34/34 testes locais: não revalidada por esta execução remota. A evidência verificável deste registro são 17/17 testes de CI Windows; isso NÃO substitui a auditoria de infraestrutura.
- Subconjunto CI do repositório: **17/17 testes unitários PASS no Windows** em 31/10/2026, execução remota verificada #41198256421. Evidência em https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41198256421 .
- Plugin HÓRUS v0.1: NGS SCAFFOLDED_NOT_CONNECTED e accepted_real_files=false.
- Endpoints sintéticos timeline e evidência foram exercitados sem conteúdo pessoal.
- O CoorDIA e suas câmaras NÃO foram acionados.

## Exigências pendentes para GO REAL
1. Publicar testes de isolamento em infraestrutura REAL sem acesso a dados pessoais, checando stores, backups, filas, embeddings, tokens, runners e webhooks.
2. Implantar Micélio GENERAL em armazenamento próprio e demonstrar negativa de qualquer acesso ao CoorDIA.
3. Implementar processamento privado de exames e genotipagem, com confirmação humana de datas, unidades e linhagem de amostras.
4. Confirmar build genômica, cadeia de custódia, contaminação, concordância entre SNPs duplicados e limitações do teste TMB.
5. Validar apenas literatura revisada por pares/organismos oficiais e registrar estudos discordantes.
6. Obter aprovação independente da governança GENERAL, não das câmaras do CoorDIA.

## Fontes e limites
- Richards et al., Genetics in Medicine 2015, DOI 10.1038/gim.2015.30 — classificação clínica de variantes exige múltiplas evidências e especialista; genotipagem DTC não equivale a laudo diagnóstico.
- NIST AI RMF Generative AI Profile 2024, DOI 10.6028/NIST.AI.600-1 — gestão de riscos de IA.
- GA4GH Data Security Work Stream — privacidade e integridade de dados genômicos.
- Fontes web são referências externas, não dados clínicos do usuário.

## Decisão
**LAB:** 17/17 testes sintéticos no Windows PASS, com logs confirmados. O bloqueio anterior da ExecutionPolicy foi contornado no workflow via cmd sem mudar a política do Windows.
**PRODUÇÃO, COFRE REAL, DNA REAL E ISOLAMENTO EM INFRAESTRUTURA REAL:** NO-GO até comprovação.

## Recibo de execução independente do autor — Windows GENERAL
- Data/hora dos logs: 2026-10-31 11:46:47 a 11:46:57 UTC.
- Workflow: GENERAL-HORUS Supertest L4 (WINDOWS ISOLADO).
- Run: 41198256421 (conclusion=success); job 124528708113 (conclusion=success).
- HEAD da PR #13 testado: 641854e3f9945a6d173efb3c6d1f2217fa2871f3; checkout do merge efêmero 8e3bb04dee7f3164177f4eae9027b9d6aba005bb.
- Runner: GENERAL-LAB-WINDOWS, máquina DESKTOP-17H2JDJ, runner 2.338.0.
- Evidências nos logs: RUNNER_GENERAL_VALIDADO, Ran 17 tests in 0.002s, OK, PASS_LAB_WINDOWS, OPERATIONAL_GO=false.
- Primeiro run #41198200656 falhou por PSSecurityException de ExecutionPolicy; shell=cmd eliminou a falha, sem reconfigurar a política do host.
- Aviso não bloqueante: checkout@v4 em Node 20 forçado para 24; atualizar workflow futuramente.
- Este registro NÃO afirma isolamento físico de discos, usuários do sistema ou backups. É prova limitada ao comportamento do workflow e código testado.
