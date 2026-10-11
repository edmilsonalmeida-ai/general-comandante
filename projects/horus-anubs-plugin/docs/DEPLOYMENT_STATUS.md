# Deployment status — HÓRUS ANUBS v0.1.0
Atualizado: 08/10/2026, America/Campo_Grande (testes em UTC no relatório).

## Estado: FUNCIONAL / HOMOLOGADO
- Site PRIVADO: https://horus-anubs.edmilsonpva.chatgpt.site
- MCP HTTPS: https://horus-anubs.edmilsonpva.chatgpt.site/mcp
- OAuth resource: https://horus-anubs.edmilsonpva.chatgpt.site/mcp
- Plugin: HÓRUS ANUBS
- Plugin ID: plugin_asdk_app_sites_ca043a36ef608191b196e88a32cbdd8a
- Plugin instalado/conectado: confirmado por chamadas reais das cinco ferramentas.
- Project ID: appgprj_6ac8461739f081919f584ad3549b4729
- Deployment final: appgdep_6ac8486054ec8191b796e018a2383d66 — succeeded; has_mcp=true.
- Version ID: appgprj_6ac8461739f081919f584ad3549b4729~appgver_04116eb07c848191adac389a5ce2cb9f
- Source commit Sites: 3df9599d13c25cee4acef9151dda8e059223afb3
- Runtime: 0.1.0; SDK 1.32.1; Zod 3.25.76.
- Acesso owner-only: custom, proprietário único, sem outros editores/visitantes.
- Configuração definitiva: mcp.json. OAuth/instalação são geridos por Sites.
- Branch: feat/horus-anubs-v0.1; PR #1.

## Validação final
PASS:
- Build ESM e export default.fetch.
- Health HTTPS autenticado HTTP 200; stored=false.
- Acesso anônimo HTTP 401.
- Discovery: cinco ferramentas disponíveis no ChatGPT.
- horus.timeline: exemplos sintéticos originais ordenados; fonte, confiança e stored=false.
- horus.host: rs429358 e rs7412 sintéticos resolvidos pelo NCBI RefSNP; stored=false; sem interpretação clínica.
- horus.trials: NCT06805656 e busca HIV reservoir remission Brazil via API oficial.
- horus.evidence: busca HIV reservoir cure remission broadly neutralizing antibodies; cinco registros com PMID, título, data e proveniência.
- horus.ngs.status: SCAFFOLDED_NOT_CONNECTED; accepted_real_files=false.
- Teste negativo timeline/classification=real: erro MCP -32602, INVALID_ARGUMENT.
- Teste negativo host/classification=real: erro MCP -32602, INVALID_ARGUMENT.
Relatório: sites-runtime/tests/connected-results-final.json.
Health final: sites-runtime/tests/health-results-final.json.

## Correção concreta
A rota antiga /variation/v0/beta/refsnp/ retornou HTTP 404 no runtime.
Corrigida para /variation/v0/refsnp/ no servidor Node e no Worker.
Após republicação, a consulta host conectada passou nas duas variantes.
Resultados anteriores local-results.json e runtime-results.json são históricos:
o primeiro registrou a falha RefSNP; o segundo registrou 401 por falta de OAuth
usando acesso de serviço, antes da instalação. Eles não descrevem o estado final.

## Arquitetura e segurança
Sites Worker usa o transporte oficial WebStandardStreamableHTTPServerTransport,
stateless e JSON; tools.js reutiliza os handlers/schemas de server.js.
Nenhuma ferramenta foi renomeada ou adicionada. Todas são READ_ONLY.
Sites gerencia autenticação e OAuth; nenhuma credencial em fonte, GitHub ou relatório.
Somente dados sintéticos de tests/synthetic_data.json e metadados públicos.
Sem banco, D1/R2, persistência intencional, upload ou arquivos genômicos reais.
Anexos clínicos/genômicos desta conversa não foram abertos ou transferidos.
Nenhum recurso CoorDIA ou Railway foi modificado ou reutilizado.

## Limitações v0.1
synthetic é uma barreira contratual, não detector automático de dados reais rotulados incorretamente.
NGS é apenas scaffold; nenhuma análise de arquivos.
Metadados PubMed não equivalem à avaliação integral de evidência.
Registro de ensaio não determina elegibilidade pessoal ou cura.
Sem diagnóstico ou recomendação para interrupção de TARV fora de protocolo aprovado e supervisionado.
OAuth já existe no Site; o recebimento de dados reais permanece proibido.
A validação de health usou acesso de serviço; ferramentas foram validadas pelo plugin/OAuth.

## v0.2 — proposta, não implantada
Definir autorização por usuário, modelo de ameaças, auditoria de dependências,
retenção/exclusão, cofre criptografado e bridge local antes de qualquer dado real.
Nenhum desses recursos foi ativado nesta missão.
