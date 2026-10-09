# HÓRUS — implantação atual
Data: 08/10/2026, America/Campo_Grande.
Estado: MCP v0.1 funcional + demonstração Android v0.2 alpha publicada;
homologação Android autenticada pelo usuário ainda pendente.

Site privado: https://horus-anubs.edmilsonpva.chatgpt.site
Cofre Android: https://horus-anubs.edmilsonpva.chatgpt.site/cofre
MCP: https://horus-anubs.edmilsonpva.chatgpt.site/mcp
Project ID: appgprj_6ac8461739f081919f584ad3549b4729
Plugin ID: plugin_asdk_app_sites_ca043a36ef608191b196e88a32cbdd8a
Deployment: appgdep_6ac84d7721388191b5676b8ddc921e46 — succeeded, has_mcp=true.
Source commit Sites: 4f546bc56b7d4d83d3bab4fd2fe05a52209f7523.
Acesso: proprietário único, sem outros editores, grupos ou visitantes externos.

## Implementado para Android
Interface responsiva /cofre com criação, desbloqueio, bloqueio automático,
troca de senha, exemplo sintético, cronologia local e backup/restauração cifrados.
Senha processada somente pelo WebCrypto local; não enviada ao servidor.
Registros e chave de dados cifrada persistem no localStorage do navegador.
AES-256-GCM; chave de envelopamento derivada via PBKDF2 SHA-256, 600.000 iterações,
salt 128 bits; nonce 96 bits; chave de dados 256 bits.
Owner derivado de SHA-256 do ID de usuário fornecido pelo gateway Sites.
Índice autenticado detecta alteração/remoção dos registros no backup.
Restaurar não sobrescreve um cofre existente.
Mudança de senha exige a senha anterior e mantém registros; é necessário exportar novo backup.
Limpar dados do navegador pode apagar o cofre. Sem senha/backup não há recuperação pelo servidor.
CSP self para scripts/conexões, sem dependências ou scripts de terceiros.
Apenas exemplos fictícios e backup cifrado do próprio formato são oferecidos;
nenhum campo de upload de exames ou DNA.

## Verificado
27/27 testes sintéticos Node (WebCrypto + storage adapter em memória): PASS.
Build Worker ESM: PASS.
Rotas /health, /cofre, /vault-core.js, /vault-ui.js: HTTPS 200.
Acesso anônimo /cofre: HTTP 401.
Acesso de serviço sem identidade a /api/session: HTTP 401, conforme desenho.
Contrato local /api/session: exige ID + email do gateway; não retorna email.
Cinco ferramentas MCP conectadas testadas novamente: PASS.
Timeline/host classification=real rejeitados: INVALID_ARGUMENT.

## Pendente real e limitação de conclusão
Não foi possível realizar browser QA nesta superfície; navegador Android pertence ao usuário.
Falta o usuário abrir /cofre autenticado, criar senha local na interface e testar exemplo/backup.
Não alegar que o adapter browser foi homologado com a sessão real ou duas contas.
Identidade no caminho MCP ainda não foi promovida a autorização de dados pessoais.
Não houve auditoria independente, validação Android keystore/hardware-backed ou análise NGS.
Esta é uma demonstração sintética publicada, não liberação de dados reais.
As cinco ferramentas MCP e restrições da v0.1 continuam intactas.
Nenhum anexo real foi aberto/transferido; nenhum banco ou segredo no servidor; CoorDIA intacto.
PR #2 permanece draft até homologação da v0.2.

## Próxima intervenção indispensável
No Android, abrir /cofre em navegador, entrar na conta proprietária,
aceitar o teste sintético e criar a senha no campo local da página.
Nunca fornecer senha no chat. Não enviar dados clínicos/genômicos reais.
