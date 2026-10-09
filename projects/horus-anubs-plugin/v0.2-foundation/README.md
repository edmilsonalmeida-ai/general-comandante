# HÓRUS ANUBS v0.2 — fundação experimental
Versão: 0.2.0-alpha.1. Etapa: arquitetura e protótipo local SINTÉTICO; não publicado.
A v0.1.0 continua sendo a versão homologada do Site/plugin.

## Entregue
- Arquitetura por usuário, modelo de ameaças e critérios para dados reais.
- Protótipo local de autorização por identidade fornecida por adapter confiável.
- Primitivas AES-256-GCM em memória, sem persistência, chave exportada ou upload.
- Manifesto local SHA-256 de bytes explicitamente sintéticos; sem análise genômica.
- Expiração, revogação de acesso local e eventos de auditoria por lista permitida.
- 20 testes PASS usando só fixtures sintéticos.
- Auditoria npm do lockfile da v0.1: 0 vulnerabilidades conhecidas reportadas.

## Executar
```bash
cd projects/horus-anubs-plugin/v0.2-foundation
npm test
```
Node >=20; sem novas dependências externas.
Não há servidor HTTP, upload, banco, comando de ingestão ou conexão a arquivos reais.
resolveIdentity é uma fronteira de adapter; o protótipo não valida OAuth/JWT
e não está conectado ao Sites. A identidade dos testes é explicitamente fictícia.
Não promover o módulo a produção nem aceitar dados reais a partir desses testes.

## Decisões
O acervo pessoal e os arquivos NGS permanecerão preferencialmente locais.
O Site mantém as cinco ferramentas existentes e pesquisas públicas.
Toda transferência futura de resultados pessoais exige autorização explícita.
Chaves reais deverão ficar em armazenamento seguro do sistema operacional,
fora do envelope, GitHub, Site, logs e ChatGPT.
Nenhum recurso CoorDIA é reutilizado.

## Limites
Um rótulo synthetic não é um detector de dados reais.
A chave e a revogação são efêmeras; ao terminar o processo a sessão é perdida.
Revogar impede open na mesma instância; não destrói cópias ou envelopes exportados.
A execução não grava registros; o envelope é retornado ao chamador local.
Não garante apagamento completo de plaintext ou chaves da memória gerenciada de JavaScript.
Nenhuma análise de FASTQ/BAM/CRAM/VCF ou validade clínica foi implementada.
Os testes não certificam um cofre de produção nem segurança integral.

Documentos: docs/ARCHITECTURE.md, docs/THREAT_MODEL.md, docs/RELEASE_GATES.md,
docs/DEPENDENCY_AUDIT.md; resultados: tests/RESULTS.json.



Contrato do adapter Sites implementado e testado sinteticamente; ver docs/SITES_IDENTITY_STATUS.md.
Integração real no gateway MCP/OAuth continua pendente; nenhuma publicação da v0.2.
