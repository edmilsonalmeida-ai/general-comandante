# HÓRUS — implantação atual
Data: 09/10/2026, America/Campo_Grande.
Estado: MCP v0.1 funcional + demonstração Android v0.2 alpha publicada;
fluxo básico Android confirmado pelo proprietário; gates avançados pendentes.

Site privado: https://horus-anubs.edmilsonpva.chatgpt.site
Cofre Android: https://horus-anubs.edmilsonpva.chatgpt.site/cofre
MCP: https://horus-anubs.edmilsonpva.chatgpt.site/mcp
Project ID: appgprj_6ac8461739f081919f584ad3549b4729
Plugin ID: plugin_asdk_app_sites_ca043a36ef608191b196e88a32cbdd8a
Deployment: appgdep_6ac859502fe481919a468805a2d3617e — succeeded, has_mcp=true.
Source commit Sites: 3badac1dbb8befb082f8bb243bba9f5a9605d962.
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
