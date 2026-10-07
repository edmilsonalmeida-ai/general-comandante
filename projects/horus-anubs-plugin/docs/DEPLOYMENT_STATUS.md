# Deployment status — 2026-10-07

## Código
- Branch: `feat/horus-anubs-v0.1`
- PR: #1 (draft)
- MCP: implementado
- Tools: `horus.timeline`, `horus.host`, `horus.trials`, `horus.evidence`, `horus.ngs.status`
- Auditoria atual: `docs/AUDIT_2026-10-07.md`
- Handoff Sites: `docs/CHATGPT_SITES_HANDOFF.md`

## Railway
O projeto separado `horus-anubs-workbench` existe. O ambiente `production` não contém serviços.
A tentativa de provisionamento foi recusada pelo workspace Railway com:
`Free plan resource provision limit exceeded`.

Nenhum recurso CoorDIA foi alterado.

## ChatGPT Sites
A documentação oficial atual da OpenAI confirma que Sites pode hospedar um servidor MCP usado por um plugin.
A criação de Sites ocorre em Work no ChatGPT web, ou Work/Codex no aplicativo desktop.

### Bloqueio operacional atual
Esta conversa não expõe uma ação/ferramenta de ChatGPT Sites/Work capaz de criar e publicar o Site diretamente.
Portanto, a próxima intervenção obrigatória do usuário é abrir Work em uma superfície compatível e executar o handoff documentado em `docs/CHATGPT_SITES_HANDOFF.md`.

## Validação
Concluído:
- revisão estática de todos os arquivos do plugin
- correção de outputSchema nas 5 tools
- READ_ONLY / SANDBOX_ONLY preservado
- ausência de persistência e ferramentas destrutivas
- sintaxe JavaScript do pacote local original: PASS
- JSON do pacote local original: PASS

Pendente até o runtime do Site existir:
- URL/endpoint HTTPS
- `/health` público
- inicialização MCP real
- discovery das 5 tools
- 5 testes funcionais
- 2 testes negativos synthetic-only
- instalação do plugin no ChatGPT
- substituição de `mcp.json.template` por `mcp.json` definitivo
- marcação da v0.1 como funcional
