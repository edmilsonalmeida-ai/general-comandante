# Deployment status — 2026-10-08 (America/Campo_Grande)

## ChatGPT Sites: publicado, validação final pendente
- Nome: HÓRUS ANUBS
- Site privado: https://horus-anubs.edmilsonpva.chatgpt.site
- MCP: https://horus-anubs.edmilsonpva.chatgpt.site/mcp
- Project ID: appgprj_6ac8461739f081919f584ad3549b4729
- Plugin provisionado: plugin_asdk_app_sites_ca043a36ef608191b196e88a32cbdd8a
- Deployment: appgdep_6ac846c03ec481918d56dfe8e0d3051f (succeeded; has_mcp=true)
- Source commit Sites: 5a8519587b8c2bea333094d2908b55363d8a7947
- Acesso: somente proprietário; sem visitantes ou editores adicionais.
- Versão runtime: 0.1.0.
- PR #1 permanece draft. Missão NÃO concluída.

## Adaptação reutilizando o código existente
sites-runtime/src/tools.js conserva os cinco handlers e schemas de server.js.
sites-runtime/src/worker.js usa o transporte oficial WebStandardStreamableHTTPServerTransport,
stateless, JSON, em POST /mcp, compatível com Cloudflare Workers.
Build ESM com esbuild; SDK instalado 1.32.1; zod 3.25.76; lockfile preservado.
O servidor Node original permanece disponível. Nenhuma infraestrutura CoorDIA foi alterada.
Sites gerencia OAuth e o plugin privado; nenhuma credencial incluída no código.

## Verificação local do Worker
PASS: health, initialize, discovery das cinco ferramentas, timeline sintética,
trials NCT06805656, trials busca HIV reservoir remission Brazil,
evidence busca HIV reservoir cure remission broadly neutralizing antibodies,
ngs status e os dois testes negativos synthetic-only.
FAIL: host — as duas variantes não satisfizeram ncbi_found/source_url.
É necessário verificar RefSNP pelo runtime conectado; não houve interpretação clínica.
Relatório: sites-runtime/tests/local-results.json.

## Verificação HTTPS
PASS: /health autenticado por acesso de serviço; versão 0.1.0, stored=false.
PASS: acesso não autenticado a /health recebe HTTP 401.
POST /mcp retorna HTTP 401 ao mecanismo de acesso de serviço:
o gateway MCP requer conexão OAuth. Esses erros não contam como execução dos handlers
nem como sucesso dos testes negativos. Não foi contornado o gateway.
Relatório: sites-runtime/tests/runtime-results.json.

## Próxima intervenção obrigatória
Instalar/conectar o plugin provisionado na conta ChatGPT através de Plugins > Personal > Created by you.
Após a conexão: executar as cinco ferramentas e dois testes negativos por OAuth;
corrigir horus.host se necessário; repetir testes afetados; gerar mcp.json definitivo;
atualizar documentação e PR. Não marcar funcional antes disso.

## Segurança
Somente os exemplos tests/synthetic_data.json e registros públicos.
Anexos clínicos e genômicos desta conversa não foram abertos ou transferidos.
READ_ONLY, SANDBOX_ONLY, sem D1/R2/banco/persistência, sem upload NGS.
synthetic é uma barreira contratual, não detector automático de dados reais.
Nenhum token, cookie, credencial ou segredo gravado no GitHub ou código do Site.

## Railway
Nenhuma operação Railway realizada nesta implantação.
O bloqueio anterior de limite de recursos é apenas histórico.
