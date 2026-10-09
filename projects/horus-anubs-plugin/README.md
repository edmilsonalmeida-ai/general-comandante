# HÓRUS ANUBS
Workbench privado de pesquisa, separado do CoorDIA.

## Publicado
- Site privado: https://horus-anubs.edmilsonpva.chatgpt.site
- MCP v0.1.0: https://horus-anubs.edmilsonpva.chatgpt.site/mcp
- Plugin: HÓRUS ANUBS, conectado e validado.
- Cofre Android v0.2 alpha sintético: https://horus-anubs.edmilsonpva.chatgpt.site/cofre
- Proprietário único; sem visitantes, grupos ou editores adicionais.

## Ferramentas MCP v0.1
horus.timeline, horus.host, horus.trials, horus.evidence e horus.ngs.status.
Todas READ_ONLY. timeline/host exigem classificação synthetic.
Trials usa ClinicalTrials.gov; evidence PubMed/NCBI; host RefSNP público.
NGS: SCAFFOLDED_NOT_CONNECTED, accepted_real_files=false.
Cinco testes funcionais e dois negativos passaram; regressão após interface Android PASS.

## Cofre Android v0.2 alpha
Cifra exemplos fictícios no navegador, com senha local, bloqueio, troca de senha,
cronologia sintética e backup/restauração cifrados. Nenhum conteúdo ou senha enviado ao servidor.
Persistência somente localStorage browser; nenhum banco/D1/R2 ou registro pessoal no servidor.
27 testes sintéticos PASS; build e rotas HTTPS validados.
Fluxo básico autenticado e restauração confirmados no Android por capturas e relato do proprietário (09/10/2026).
Dados clínicos/genômicos reais continuam proibidos.
Não confundir esta demonstração com um cofre hardware-backed ou análise NGS.

## Código e validação
Servidor Node original: npm install; npm run check; npm start.
Runtime Sites: cd sites-runtime; npm ci; npm run build; npm run validate.
Fundação v0.2: cd v0.2-foundation; npm test.
Output build usa Worker ESM. mcp.json registra endpoint definitivo sem credenciais.
Instalação/OAuth gerenciados por Sites; não criar conexão paralela.
Atualizações devem preservar owner-private e identidade .openai/hosting.json.

## Referências operacionais
docs/DEPLOYMENT_STATUS.md: estado atual e deployment.
v0.2-foundation/docs/ANDROID_STATUS.md: Android e limites da validação.
v0.2-foundation/docs/THREAT_MODEL.md e RELEASE_GATES.md: ameaças e gates.
sites-runtime/tests/connected-results-final.json: homologação original MCP.
sites-runtime/tests/android-http-results.json: rotas HTTPS atuais.
v0.2-foundation/tests/RESULTS.json: testes e regressão atuais.

Não enviar prontuários, exames pessoais, DNA real, arquivos genômicos, credenciais ou tokens.
Sem diagnóstico, elegibilidade definitiva, previsão individual de cura ou orientação
para interromper TARV fora de protocolo aprovado e supervisionado.

## Homologação Android — 09/10/2026
Criação, bloqueio/desbloqueio, leitura, exportação cifrada, proteção contra sobrescrita,
restauração em navegador sem cofre e leitura dos seis eventos: PASS.
Evidência: capturas fornecidas pelo proprietário e confirmação explícita de leitura após restauração.
Não foi QA por controle remoto do agente. Nenhuma senha, backup ou captura anexada ao GitHub.
Correção: seletor de arquivos separado da restauração; senha digitada após escolher arquivo;
botão Restaurar backup evita perda da senha ao ocultar a página no Android.
Deployment: appgdep_6ac859502fe481919a468805a2d3617e — succeeded, has_mcp=true.
Source commit Sites: 3badac1dbb8befb082f8bb243bba9f5a9605d962.
27 testes locais repetidos: PASS (09/10/2026). Build ESM validado antes da publicação.
Limites: isolamento com duas contas e auditoria independente pendentes. Dados reais bloqueados.
PR #2 permanece draft para os gates restantes; não representa liberação clínica/NGS.

## Confirmação manual adicional — 09/10/2026
O proprietário confirmou troca de senha, desbloqueio com a nova senha e preservação dos eventos às 09:45; confirmou bloqueio automático após o teste de inatividade e novo desbloqueio com eventos preservados às 12:13 (America/Campo_Grande).
Resultado: PASS_USER_CONFIRMED. Relato do usuário; sem controle remoto do Android ou captura específica do temporizador. Isolamento com duas contas e auditoria independente permanecem pendentes; dados reais continuam bloqueados.
