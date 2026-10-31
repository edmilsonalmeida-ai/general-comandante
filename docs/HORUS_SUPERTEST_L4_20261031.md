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
- Suíte local completa: 34/34 testes PASS, NÃO substitui a auditoria de infraestrutura.
- Subconjunto CI do repositório: 17 testes unitários, sem rede; necessita comprovante de execução do GitHub Actions antes de reivindicar CI remoto PASS.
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
**LAB:** testes sintéticos locais PASS; funcionamento do CI remoto a verificar.
**PRODUÇÃO, COFRE REAL, DNA REAL E ISOLAMENTO EM INFRAESTRUTURA REAL:** NO-GO até comprovação.
